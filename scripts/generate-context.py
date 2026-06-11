#!/usr/bin/env python3
"""
generate-context.py
Generates .kiro/steering/db-context.md from parameters.json.
Called by setup.sh.

Usage: python3 generate-context.py <parameters.json> <output.md>
"""

import json
import sys

params_path = sys.argv[1]
output_path = sys.argv[2]

with open(params_path) as f:
    params = json.load(f)

envs = params["environments"]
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
    db = svc_cfg["db_name"]
    mcp = f"postgres-{{env}}-{svc_name}"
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
    "```bash",
    "./scripts/fetch-credentials.sh <environment> <service>",
    "# Then reconnect the MCP server in the Kiro MCP panel",
    "```",
]

with open(output_path, "w") as f:
    f.write("\n".join(lines) + "\n")

print(f"✅ Generated db-context.md with {len(envs)} environments and {len(services)} services")
