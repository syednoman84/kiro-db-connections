#!/usr/bin/env bash
# =============================================================================
# setup.sh
# Reads parameters.json and regenerates:
#   - .kiro/settings/mcp.json       (MCP server entries for Kiro)
#   - .kiro/steering/db-context.md  (DB structure context for Kiro chat)
#
# Run this once, and again whenever you add environments or services to
# parameters.json.
#
# Usage:
#   ./scripts/setup.sh
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PARAMS="$PROJECT_DIR/parameters.json"
MCP_FILE="$PROJECT_DIR/.kiro/settings/mcp.json"
STEERING_FILE="$PROJECT_DIR/.kiro/steering/db-context.md"
LAUNCHER="$PROJECT_DIR/scripts/start-postgres-mcp.sh"

if [[ ! -f "$PARAMS" ]]; then
  echo "❌ parameters.json not found"
  exit 1
fi

echo "📖 Reading parameters.json..."
echo ""

# ── Generate mcp.json ─────────────────────────────────────────────────────────
python3 - <<EOF
import json

params = json.load(open('$PARAMS'))
envs = params['environments']
services = params['services']
launcher = '$LAUNCHER'
mcp_file = '$MCP_FILE'

# Load existing mcp.json to preserve disabled states if it exists
existing = {}
try:
    with open(mcp_file) as f:
        existing = json.load(f).get('mcpServers', {})
except (FileNotFoundError, json.JSONDecodeError):
    pass

servers = {}
for env_name in envs:
    for svc_name in services:
        key = f"postgres-{env_name}-{svc_name}"
        url_var = f"DATABASE_URL_{env_name.upper()}_{svc_name.upper().replace('-', '_')}"
        # All servers enabled so they appear in Kiro MCP panel — connect manually as needed
        servers[key] = {
            "command": launcher,
            "args": [url_var],
            "disabled": False,
            "autoApprove": ["query"]
        }

# Preserve existing disabled states for known servers; new ones default to enabled
for key in servers:
    if key in existing:
        servers[key]['disabled'] = existing[key].get('disabled', False)

output = {"mcpServers": servers}
with open('$MCP_FILE', 'w') as f:
    json.dump(output, f, indent=2)
    f.write('\n')

print(f"✅ Generated mcp.json with {len(servers)} server entries:")
for name, cfg in servers.items():
    status = "enabled " if not cfg['disabled'] else "disabled"
    print(f"   [{status}] {name}")
EOF

echo ""

# ── Generate db-context.md ────────────────────────────────────────────────────
python3 "$SCRIPT_DIR/generate-context.py" "$PARAMS" "$STEERING_FILE"

echo ""
echo "🎉 Setup complete. Changes applied:"
echo "   - .kiro/settings/mcp.json"
echo "   - .kiro/steering/db-context.md"
echo ""
echo "Next: reconnect MCP servers in the Kiro MCP panel to pick up changes."
