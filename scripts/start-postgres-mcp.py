#!/usr/bin/env python3
"""
start-postgres-mcp.py
Cross-platform MCP launcher (macOS + Windows).
Reads the named DATABASE_URL_* variable from .env and starts the Postgres MCP server.

Called by Kiro via mcp.json. Never run manually.

Usage (set by mcp.json):
    python3 start-postgres-mcp.py DATABASE_URL_PREVIEW_DMX
"""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR  = Path(__file__).parent.resolve()
PROJECT_DIR = SCRIPT_DIR.parent
ENV_FILE    = PROJECT_DIR / ".env"
IS_WINDOWS  = platform.system() == "Windows"


def load_env_file(path: Path) -> dict[str, str]:
    """Parse a .env file into a dict, ignoring comments and blanks."""
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


def main():
    url_var = sys.argv[1] if len(sys.argv) > 1 else "DATABASE_URL"

    if not ENV_FILE.exists():
        print(
            f"❌ No .env file found at {ENV_FILE}\n"
            f"   Run: python3 scripts/fetch-credentials.py <environment>",
            file=sys.stderr,
        )
        sys.exit(1)

    env_vars = load_env_file(ENV_FILE)
    db_url   = env_vars.get(url_var, "")

    if not db_url:
        print(
            f"❌ {url_var} not set in .env\n"
            f"   Run: python3 scripts/fetch-credentials.py <environment>",
            file=sys.stderr,
        )
        sys.exit(1)

    # Redact password for log output
    try:
        from urllib.parse import urlparse
        parsed   = urlparse(db_url)
        redacted = db_url.replace(parsed.password or "", "<redacted>")
    except Exception:
        redacted = "<connection string>"

    print(f"🚀 Starting Postgres MCP server ({url_var})...", file=sys.stderr)
    print(f"   Connecting to: {redacted}", file=sys.stderr)

    # npx on Windows is npx.cmd
    npx = "npx.cmd" if IS_WINDOWS else "npx"

    cmd = [npx, "-y", "@modelcontextprotocol/server-postgres", db_url]

    # Replace current process with npx (exec-style)
    if IS_WINDOWS:
        # Windows doesn't support os.execvpe cleanly; use subprocess instead
        result = subprocess.run(cmd, env={**os.environ})
        sys.exit(result.returncode)
    else:
        os.execvpe(npx, cmd, {**os.environ})


if __name__ == "__main__":
    main()
