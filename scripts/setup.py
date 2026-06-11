#!/usr/bin/env python3
"""
setup.py
Reads parameters.json and regenerates:
  - .kiro/settings/mcp.json       (MCP server entries for Kiro)
  - .kiro/steering/db-context.md  (DB structure context for Kiro chat)

Run once, and again whenever you add environments or services to parameters.json.

Usage:
    python3 scripts/setup.py
"""

import json
import platform
import sys
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR    = Path(__file__).parent.resolve()
PROJECT_DIR   = SCRIPT_DIR.parent
PARAMS_FILE   = PROJECT_DIR / "parameters.json"
MCP_FILE      = PROJECT_DIR / ".kiro" / "settings" / "mcp.json"
STEERING_FILE = PROJECT_DIR / ".kiro" / "steering" / "db-context.md"

IS_WINDOWS    = platform.system() == "Windows"


def launcher_path() -> str:
    """
    Returns the MCP launcher script path appropriate for the OS.
    On Windows: start-postgres-mcp.py (Python launcher)
    On macOS/Linux: start-postgres-mcp.sh (bash launcher)
    """
    if IS_WINDOWS:
        return str(SCRIPT_DIR / "start-postgres-mcp.py")
    return str(SCRIPT_DIR / "start-postgres-mcp.sh")


def launcher_command() -> list[str]:
    """
    Returns the command Kiro uses to start the MCP server.
    On Windows: ["python3", "<path>"]   (no shebang support)
    On macOS/Linux: ["<path>"]          (executable script)
    """
    path = launcher_path()
    if IS_WINDOWS:
        return ["python3", path]
    return [path]


def generate_mcp_json(params: dict):
    """Generate .kiro/settings/mcp.json preserving existing disabled states."""
    envs     = params["environments"]
    services = params["services"]
    cmd      = launcher_command()

    # Load existing to preserve disabled states
    existing = {}
    try:
        existing = json.loads(MCP_FILE.read_text()).get("mcpServers", {})
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    servers = {}
    for env_name in envs:
        for svc_name in services:
            key     = f"postgres-{env_name}-{svc_name}"
            url_var = f"DATABASE_URL_{env_name.upper()}_{svc_name.upper().replace('-', '_')}"

            # Build command: single string on Unix, list on Windows
            if IS_WINDOWS:
                entry_command = cmd[0]   # "python3"
                entry_args    = [cmd[1], url_var]
            else:
                entry_command = cmd[0]   # path to .sh
                entry_args    = [url_var]

            servers[key] = {
                "command": entry_command,
                "args": entry_args,
                "disabled": False,        # default: visible in panel
                "autoApprove": ["query"],
            }

    # Preserve existing disabled states — don't reset what user manually toggled
    for key in servers:
        if key in existing:
            servers[key]["disabled"] = existing[key].get("disabled", False)

    MCP_FILE.parent.mkdir(parents=True, exist_ok=True)
    MCP_FILE.write_text(json.dumps({"mcpServers": servers}, indent=2) + "\n")

    print(f"✅ Generated mcp.json with {len(servers)} server entries:")
    for name, cfg in servers.items():
        status = "enabled " if not cfg["disabled"] else "disabled"
        print(f"   [{status}] {name}")


def generate_steering(params: dict):
    """Generate .kiro/steering/db-context.md."""
    envs     = params["environments"]
    services = params["services"]

    lines = [
        "---",
        "inclusion: always",
        "---",
        "",
        "# Database Query Context",
        "",
        "## How to Query",
        "",
        "When asked to query data, use the correct MCP server based on environment and service.",
        "MCP server naming: `postgres-<environment>-<service>`",
        "",
        'Example: "query decision table from dmx for gdn tenant in preview"',
        "→ use MCP server `postgres-preview-dmx`, run `SELECT * FROM gdn.decision ...`",
        "",
        "## Environments",
        "",
    ]

    for env_name, env_cfg in envs.items():
        lines += [
            f"### {env_name.capitalize()}",
            f"- DB Host: `{env_cfg['db_host']}`",
            f"- Port: `{env_cfg['db_port']}`",
            "",
        ]

    lines += [
        "## Services (Databases)",
        "",
        "| Service | Database Name | MCP Server | Schema Structure |",
        "|---------|--------------|------------|-----------------|",
    ]

    for svc_name, svc_cfg in services.items():
        db   = svc_cfg["db_name"]
        mcp  = f"postgres-{{env}}-{svc_name}"
        desc = svc_cfg["schema_description"].replace("|", "/")
        lines.append(f"| {svc_name} | `{db}` | `{mcp}` | {desc} |")

    lines += [
        "",
        "## Tenant Schema Pattern",
        "",
        "All services use the same tenant isolation pattern:",
        "```",
        "database: <db_name>",
        "  schema: <tenant_name>   (e.g. gdn, acme)",
        "    table: <table_name>",
        "```",
        "",
        "Query syntax: `SELECT * FROM <tenant>.<table>`",
        "Example: `SELECT * FROM gdn.decision ORDER BY created_on DESC LIMIT 10`",
        "",
        "## Credentials",
        "",
        "Credentials are short-lived (Vault-issued). Before querying, run:",
        "```",
        "python3 scripts/fetch-credentials.py <environment> [<environment2> ...]",
        "# Then connect the relevant MCP servers in the Kiro MCP panel",
        "```",
    ]

    STEERING_FILE.parent.mkdir(parents=True, exist_ok=True)
    STEERING_FILE.write_text("\n".join(lines) + "\n")
    print(f"✅ Generated db-context.md with {len(envs)} environments and {len(services)} services")


def main():
    if not PARAMS_FILE.exists():
        print(f"❌ parameters.json not found at {PARAMS_FILE}")
        sys.exit(1)

    params = json.loads(PARAMS_FILE.read_text())

    print("📖 Reading parameters.json...")
    print()

    generate_mcp_json(params)
    print()
    generate_steering(params)

    print()
    print("🎉 Setup complete. Changes applied:")
    print("   - .kiro/settings/mcp.json")
    print("   - .kiro/steering/db-context.md")
    print()
    print("Next: reconnect MCP servers in the Kiro MCP panel to pick up changes.")


if __name__ == "__main__":
    main()
