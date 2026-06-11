#!/usr/bin/env python3
"""
fetch-credentials.py
Logs into Vault once via OIDC (Okta SSO), then fetches credentials for
all services under each environment you provide.

Usage:
    python3 scripts/fetch-credentials.py <env> [<env2> ...]

Examples:
    python3 scripts/fetch-credentials.py preview
    python3 scripts/fetch-credentials.py preview production
    python3 scripts/fetch-credentials.py uat

No arguments → shows available environments and services.
"""

import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR  = Path(__file__).parent.resolve()
PROJECT_DIR = SCRIPT_DIR.parent
PARAMS_FILE = PROJECT_DIR / "parameters.json"
ENV_FILE    = PROJECT_DIR / ".env"
MCP_FILE    = PROJECT_DIR / ".kiro" / "settings" / "mcp.json"

IS_WINDOWS  = platform.system() == "Windows"

# ── Helpers ───────────────────────────────────────────────────────────────────
def load_params() -> dict:
    if not PARAMS_FILE.exists():
        print(f"❌ parameters.json not found at {PARAMS_FILE}")
        sys.exit(1)
    return json.loads(PARAMS_FILE.read_text())


def env_var_prefix(environment: str, service: str) -> str:
    """e.g. preview + dmx → PREVIEW_DMX"""
    return f"{environment}_{service}".upper().replace("-", "_")


def url_var(environment: str, service: str) -> str:
    return f"DATABASE_URL_{env_var_prefix(environment, service)}"


def run(cmd: list[str], env: dict | None = None, capture: bool = False):
    """Run a subprocess, inheriting stdout/stderr unless capture=True."""
    merged_env = {**os.environ, **(env or {})}
    if capture:
        result = subprocess.run(cmd, capture_output=True, text=True, env=merged_env)
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, cmd, result.stdout, result.stderr)
        return result.stdout.strip()
    else:
        result = subprocess.run(cmd, env=merged_env)
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, cmd)


def vault_cmd() -> str:
    """Return 'vault.exe' on Windows, 'vault' elsewhere."""
    return "vault.exe" if IS_WINDOWS else "vault"


def check_vault_token(vault_addr: str) -> bool:
    """Return True if the cached Vault token is still valid."""
    token_file = Path.home() / ".vault-token"
    if not token_file.exists():
        return False
    try:
        run(
            [vault_cmd(), "token", "lookup", "--format=json"],
            env={"VAULT_ADDR": vault_addr},
            capture=True,
        )
        return True
    except subprocess.CalledProcessError:
        token_file.unlink(missing_ok=True)
        return False


def vault_login(vault_addr: str, vault_role: str):
    """Trigger OIDC browser login."""
    print("🌐 Opening browser for Okta SSO login...")
    run(
        [vault_cmd(), "login", "-method=oidc", f"role={vault_role}"],
        env={"VAULT_ADDR": vault_addr},
    )
    print()
    print("✅ Vault login successful")


def vault_read_creds(vault_addr: str, db_role: str) -> dict:
    """Read dynamic DB credentials from Vault."""
    output = run(
        [vault_cmd(), "read", "-format=json", f"database/creds/{db_role}"],
        env={"VAULT_ADDR": vault_addr},
        capture=True,
    )
    return json.loads(output)


def update_env_file(env_key: str, prefix: str, db_url_var: str,
                    db_host: str, db_port: str, db_name: str,
                    db_user: str, db_password: str, lease_duration: int):
    """Write/update a single service's credentials in .env, preserving others."""
    lines = []
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            # Strip old entries for this env+service
            if (line.startswith(f"{db_url_var}=") or
                    line.startswith(f"{prefix}_DB_") or
                    line.startswith(f"# --- {env_key} ")):
                continue
            lines.append(line)

    # Remove trailing blank lines before appending
    while lines and lines[-1].strip() == "":
        lines.pop()

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines += [
        "",
        f"# --- {env_key} (refreshed: {timestamp}, expires: {lease_duration}s) ---",
        f"{prefix}_DB_HOST={db_host}",
        f"{prefix}_DB_PORT={db_port}",
        f"{prefix}_DB_NAME={db_name}",
        f"{prefix}_DB_USER={db_user}",
        f"{prefix}_DB_PASSWORD={db_password}",
        f"{db_url_var}=postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}",
    ]

    ENV_FILE.write_text("\n".join(lines) + "\n")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    params = load_params()

    # Show usage if no args
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/fetch-credentials.py <environment> [<environment2> ...]")
        print()
        print("Available environments:")
        for e in params["environments"]:
            print(f"  - {e}")
        print()
        print("Available services (all fetched per environment):")
        for s in params["services"]:
            print(f"  - {s}")
        sys.exit(1)

    requested_envs = sys.argv[1:]

    # Validate all env names upfront
    for env_name in requested_envs:
        if env_name not in params["environments"]:
            available = ", ".join(params["environments"].keys())
            print(f"❌ Unknown environment: '{env_name}'")
            print(f"   Available: {available}")
            sys.exit(1)

    # ── Single Vault login using first environment's Vault address ────────────
    first_env     = params["environments"][requested_envs[0]]
    vault_addr    = first_env["vault_addr"]
    vault_role    = params["vault_role"]

    print(f"🏠 Vault: {vault_addr}")
    print()

    if check_vault_token(vault_addr):
        print("🔍 Checking existing Vault token...")
        print("✅ Existing token is valid — skipping login")
    else:
        vault_login(vault_addr, vault_role)

    print()

    # ── Fetch credentials for every environment × service ────────────────────
    fetched = []

    for env_name in requested_envs:
        env_cfg  = params["environments"][env_name]
        env_vault_addr = env_cfg["vault_addr"]
        db_host  = env_cfg["db_host"]
        db_port  = env_cfg["db_port"]

        print("━" * 50)
        print(f"🔐 Environment: {env_name}  ({db_host}:{db_port})")
        print("━" * 50)

        for svc_name, svc_cfg in params["services"].items():
            db_role   = svc_cfg["vault_db_role"]
            db_name   = svc_cfg["db_name"]
            prefix    = env_var_prefix(env_name, svc_name)
            db_url    = url_var(env_name, svc_name)
            env_key   = f"{env_name}_{svc_name}"
            mcp_key   = f"postgres-{env_name}-{svc_name}"

            print()
            print(f"  🗃️  {svc_name} → {db_name}")
            print(f"      Vault role : {db_role}")

            try:
                creds         = vault_read_creds(env_vault_addr, db_role)
                db_user       = creds["data"]["username"]
                db_password   = creds["data"]["password"]
                lease_duration = int(creds["lease_duration"])

                print(f"      Username   : {db_user}")
                print(f"      Expires in : ~{lease_duration // 60} min")

                update_env_file(
                    env_key, prefix, db_url,
                    db_host, db_port, db_name,
                    db_user, db_password, lease_duration,
                )
                fetched.append(mcp_key)

            except subprocess.CalledProcessError:
                print(f"      ❌ Failed to fetch credentials — check vault_db_role in parameters.json")

        print()

    # ── Summary ───────────────────────────────────────────────────────────────
    if fetched:
        print("✅ Credentials written for:")
        for key in fetched:
            print(f"   - {key}")
        print()
        print("🚀 Go to the Kiro MCP panel and connect whichever servers you need.")
    else:
        print("⚠️  No credentials were successfully fetched.")
        sys.exit(1)


if __name__ == "__main__":
    main()
