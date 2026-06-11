#!/usr/bin/env bash
# =============================================================================
# fetch-credentials.sh
# Logs into Vault once via OIDC (Okta SSO), then fetches credentials for
# all services under each environment you provide.
#
# Usage:
#   ./scripts/fetch-credentials.sh <env> [<env2> ...]
#
# Examples:
#   ./scripts/fetch-credentials.sh preview
#   ./scripts/fetch-credentials.sh preview production
#   ./scripts/fetch-credentials.sh uat
#
# No arguments → shows available environments and services.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PARAMS="$PROJECT_DIR/parameters.json"
ENV_FILE="$PROJECT_DIR/.env"
MCP_FILE="$PROJECT_DIR/.kiro/settings/mcp.json"

# ── Validate parameters.json exists ──────────────────────────────────────────
if [[ ! -f "$PARAMS" ]]; then
  echo "❌ parameters.json not found at $PARAMS"
  exit 1
fi

# ── Show usage if no arguments ────────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
  echo "Usage: ./scripts/fetch-credentials.sh <environment> [<environment2> ...]"
  echo ""
  echo "Available environments:"
  python3 -c "import json; d=json.load(open('$PARAMS')); [print('  -', e) for e in d['environments']]"
  echo ""
  echo "Available services (all will be fetched per environment):"
  python3 -c "import json; d=json.load(open('$PARAMS')); [print('  -', s) for s in d['services']]"
  exit 1
fi

ENVIRONMENTS=("$@")

# ── Validate all provided environment names upfront ──────────────────────────
for ENVIRONMENT in "${ENVIRONMENTS[@]}"; do
  VALID=$(python3 -c "
import json, sys
d = json.load(open('$PARAMS'))
if '$ENVIRONMENT' not in d['environments']:
    print('ERROR')
    print(f\"  Unknown environment: '$ENVIRONMENT'\", file=sys.stderr)
    print(f\"  Available: {', '.join(d['environments'].keys())}\", file=sys.stderr)
    sys.exit(1)
print('OK')
")
  if [[ "$VALID" != "OK" ]]; then exit 1; fi
done

# ── Vault login (once for the whole session) ──────────────────────────────────
# Use the Vault address from the first environment
FIRST_ENV="${ENVIRONMENTS[0]}"
VAULT_ADDR=$(python3 -c "import json; d=json.load(open('$PARAMS')); print(d['environments']['$FIRST_ENV']['vault_addr'])")
VAULT_ROLE=$(python3 -c "import json; d=json.load(open('$PARAMS')); print(d['vault_role'])")
export VAULT_ADDR

echo "🏠 Vault: $VAULT_ADDR"
echo ""

TOKEN_VALID=false
if [[ -f "$HOME/.vault-token" ]]; then
  echo "🔍 Checking existing Vault token..."
  if vault token lookup --format=json > /dev/null 2>&1; then
    echo "✅ Existing token is valid — skipping login"
    TOKEN_VALID=true
  else
    echo "⚠️  Token expired — re-authenticating"
    rm -f "$HOME/.vault-token"
  fi
fi

if [[ "$TOKEN_VALID" == "false" ]]; then
  echo "🌐 Opening browser for Okta SSO login..."
  vault login -method=oidc role="$VAULT_ROLE"
  echo ""
  echo "✅ Vault login successful"
fi

echo ""

# ── Fetch credentials for every environment × service ────────────────────────
ENABLED_SERVERS=()

for ENVIRONMENT in "${ENVIRONMENTS[@]}"; do

  # Read environment config
  ENV_CONFIG=$(python3 -c "
import json
d = json.load(open('$PARAMS'))
e = d['environments']['$ENVIRONMENT']
print(e['vault_addr'])
print(e['db_host'])
print(e['db_port'])
")
  VAULT_ADDR=$(echo "$ENV_CONFIG" | sed -n '1p')
  DB_HOST=$(echo "$ENV_CONFIG"    | sed -n '2p')
  DB_PORT=$(echo "$ENV_CONFIG"    | sed -n '3p')
  export VAULT_ADDR

  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "🔐 Environment: $ENVIRONMENT  ($DB_HOST:$DB_PORT)"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

  # Read all services from parameters.json
  SERVICES=$(python3 -c "import json; d=json.load(open('$PARAMS')); [print(s) for s in d['services']]")

  while IFS= read -r SERVICE; do

    # Read service config
    SVC_CONFIG=$(python3 -c "
import json
d = json.load(open('$PARAMS'))
s = d['services']['$SERVICE']
print(s['vault_db_role'])
print(s['db_name'])
")
    VAULT_DB_ROLE=$(echo "$SVC_CONFIG" | sed -n '1p')
    DB_NAME=$(echo "$SVC_CONFIG"       | sed -n '2p')

    # Derived variable names
    ENV_KEY="${ENVIRONMENT}_${SERVICE}"
    ENV_PREFIX=$(echo "${ENVIRONMENT}_${SERVICE}" | tr '[:lower:]' '[:upper:]' | tr '-' '_')
    DB_URL_VAR="DATABASE_URL_${ENV_PREFIX}"
    MCP_KEY="postgres-${ENVIRONMENT}-${SERVICE}"

    echo ""
    echo "  🗃️  $SERVICE → $DB_NAME"
    echo "      Vault role : $VAULT_DB_ROLE"

    # Fetch credentials from Vault
    CREDS_JSON=$(vault read -format=json "database/creds/$VAULT_DB_ROLE" 2>&1) || {
      echo "      ❌ Failed to fetch credentials (check Vault role name in parameters.json)"
      continue
    }

    DB_USER=$(echo "$CREDS_JSON"        | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['data']['username'])")
    DB_PASSWORD=$(echo "$CREDS_JSON"    | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['data']['password'])")
    LEASE_DURATION=$(echo "$CREDS_JSON" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['lease_duration'])")

    echo "      Username   : $DB_USER"
    echo "      Expires in : ~$((LEASE_DURATION / 60)) min"

    # Update .env in place
    if [[ -f "$ENV_FILE" ]]; then
      grep -v "^${DB_URL_VAR}="    "$ENV_FILE" > "${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "$ENV_FILE" || true
      grep -v "^${ENV_PREFIX}_DB_" "$ENV_FILE" > "${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "$ENV_FILE" || true
      grep -v "^# --- ${ENV_KEY} " "$ENV_FILE" > "${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "$ENV_FILE" || true
    fi

    cat >> "$ENV_FILE" <<ENVEOF

# --- ${ENV_KEY} (refreshed: $(date -u +"%Y-%m-%dT%H:%M:%SZ"), expires: ${LEASE_DURATION}s) ---
${ENV_PREFIX}_DB_HOST=$DB_HOST
${ENV_PREFIX}_DB_PORT=$DB_PORT
${ENV_PREFIX}_DB_NAME=$DB_NAME
${ENV_PREFIX}_DB_USER=$DB_USER
${ENV_PREFIX}_DB_PASSWORD=$DB_PASSWORD
${DB_URL_VAR}=postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT}/${DB_NAME}
ENVEOF

    ENABLED_SERVERS+=("$MCP_KEY")

  done <<< "$SERVICES"

  echo ""

done

# ── Enable fetched servers in mcp.json ───────────────────────────────────────
# Credentials are written to .env — connect servers manually from the Kiro MCP panel.
echo "✅ Credentials written for:"
for key in "${ENABLED_SERVERS[@]}"; do
  echo "   - $key"
done

echo ""
echo "🚀 Go to the Kiro MCP panel and connect whichever servers you need."
