#!/usr/bin/env bash
# =============================================================================
# start-postgres-mcp.sh
# Reads the current .env credentials and starts the Postgres MCP server.
# Usage: start-postgres-mcp.sh [ENV_VAR_NAME]
# Default reads DATABASE_URL, pass a custom var name for other services.
# Called by the MCP config in .kiro/settings/mcp.json
# =============================================================================

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$PROJECT_DIR/.env"
URL_VAR="${1:-DATABASE_URL}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "❌ No .env file found at $ENV_FILE" >&2
  echo "   Run: ./scripts/fetch-credentials.sh <environment>" >&2
  exit 1
fi

# Load .env variables
set -a
source "$ENV_FILE"
set +a

DB_URL="${!URL_VAR:-}"

if [[ -z "$DB_URL" ]]; then
  echo "❌ $URL_VAR not set in .env" >&2
  echo "   Run: ./scripts/fetch-credentials.sh <environment>" >&2
  exit 1
fi

echo "🚀 Starting Postgres MCP server ($URL_VAR)..." >&2
echo "   Connecting to: ${DB_URL//:*@/://<redacted>@}" >&2

exec npx -y @modelcontextprotocol/server-postgres "$DB_URL"
