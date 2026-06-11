# 🗄️ Kiro DB Connections

> Query any database, any tenant, any environment — just by asking in plain English.

A cross-platform toolkit that connects [Kiro](https://kiro.dev) to your multi-environment Postgres databases via HashiCorp Vault dynamic credentials. No more copy-pasting usernames and passwords from Vault, no more switching between DB clients.

---

## ✨ What It Does

```
You say: "give me the latest 5 decisions for xyz tenant from dmx in preview"

Kiro does:
  1. Routes to the correct MCP server (postgres-preview-dmx)
  2. Runs: SELECT * FROM t1.decision ORDER BY created_on DESC LIMIT 5
  3. Returns summarized results in chat
```

**Multi-environment** — preview, UAT, production side by side  
**Multi-service** — dmx, servicing-account, platform-integrator, config-service, or any Postgres DB  
**Multi-tenant** — each tenant is a schema, query any of them  
**Cross-platform** — works on macOS and Windows  

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────┐
│                     Kiro Chat                             │
│  "query t1.application from servicing-account preview"  │
└────────────────────────┬─────────────────────────────────┘
                         │
                         ▼
┌──────────────────────────────────────────────────────────┐
│              MCP Server (postgres-preview-dmx)            │
│              MCP Server (postgres-preview-servicing-...)  │
│              MCP Server (postgres-uat-dmx)                │
│              ... (one per environment × service)          │
└────────────────────────┬─────────────────────────────────┘
                         │ reads DATABASE_URL_* from .env
                         ▼
┌──────────────────────────────────────────────────────────┐
│                     .env file                             │
│  DATABASE_URL_PREVIEW_DMX=postgresql://user:pass@host/db  │
│  DATABASE_URL_PREVIEW_SERVICING_ACCOUNT=...               │
│  DATABASE_URL_UAT_DMX=...                                 │
└────────────────────────┬─────────────────────────────────┘
                         │ populated by
                         ▼
┌──────────────────────────────────────────────────────────┐
│               fetch-credentials.py                        │
│  Vault OIDC (Okta SSO) → dynamic DB credentials          │
└──────────────────────────────────────────────────────────┘
```

---

## 📁 Project Structure

```
kiro-db-connections/
├── 📄 parameters.json              ← THE ONLY FILE YOU EDIT
├── 📂 scripts/
│   ├── 🐍 setup.py                 ← generates mcp.json + steering file
│   ├── 🐍 fetch-credentials.py     ← Vault login + credential fetch
│   ├── 🐍 start-postgres-mcp.py    ← MCP launcher (cross-platform)
│   ├── 🐍 generate-context.py      ← helper for steering file generation
│   ├── 🐚 setup.sh                 ← bash version (macOS only)
│   ├── 🐚 fetch-credentials.sh     ← bash version (macOS only)
│   └── 🐚 start-postgres-mcp.sh    ← bash launcher (macOS only)
├── 📂 .kiro/
│   ├── 📂 settings/
│   │   └── 🔧 mcp.json             ← auto-generated, MCP server registry
│   └── 📂 steering/
│       └── 📝 db-context.md         ← auto-generated, always-on AI context
├── 🔒 .env                          ← auto-generated, contains credentials (gitignored)
├── 📄 .env.example                  ← template reference
├── 📄 .gitignore
└── 📄 README.md
```

---

## 🚀 Quick Start

### Prerequisites

| Tool | Required | Install |
|------|----------|---------|
| Python 3.9+ | ✅ | [python.org](https://python.org) |
| Vault CLI | ✅ | `brew install hashicorp/tap/vault` (Mac) or [vaultproject.io](https://developer.hashicorp.com/vault/install) |
| Node.js 18+ | ✅ | [nodejs.org](https://nodejs.org) |
| npx | ✅ | comes with Node.js |

### 1️⃣ Initial Setup (one time)

```bash
python3 scripts/setup.py
```

This reads `parameters.json` and generates:
- `.kiro/settings/mcp.json` — all MCP server entries
- `.kiro/steering/db-context.md` — database context for Kiro AI

### 2️⃣ Fetch Credentials (start of each session)

```bash
# Single environment
python3 scripts/fetch-credentials.py preview

# Multiple environments at once
python3 scripts/fetch-credentials.py preview production
```

🌐 First run opens a browser for Okta SSO login. Subsequent runs in the same session reuse the token.

🔑 Fetches credentials for **all services** under each environment you specify.

### 3️⃣ Connect MCP Servers

Open the **Kiro MCP panel** (sidebar) and connect whichever servers you need.

### 4️⃣ Query in Chat

Just ask naturally:

```
show me the latest 3 records from t1.decision in preview dmx
```
```
query t1.application from servicing-account in preview where id = 'xyz-pqr-abc'
```
```
compare t1.decision counts between preview and production
```

---

## ⚙️ Configuration

### `parameters.json` — the single source of truth

```json
{
  "vault_role": "your-value",

  "environments": {
    "preview": {
      "vault_addr": "https://...",
      "db_host": "...",
      "db_port": "5432"
    }
  },

  "services": {
    "dmx": {
      "vault_db_role": "odx-dmx-db",
      "db_name": "dmx",
      "schema_description": "Each tenant is a schema..."
    }
  }
}
```

#### ➕ Adding a new environment

Add a block under `"environments"`:
```json
"staging": {
  "vault_addr": "https://staging-vault...",
  "db_host": "staging-db-host...",
  "db_port": "5432"
}
```

Then run `python3 scripts/setup.py`.

#### ➕ Adding a new microservice/database

Add a block under `"services"`:
```json
"service-name": {
  "vault_db_role": "your-value",
  "db_name": "your-value",
  "schema_description": "Sample description."
}
```

Then run `python3 scripts/setup.py`.

---

## 🌐 VPN & Multi-Environment Workflow

### Production VPN (allows preview + production)

```bash
python3 scripts/fetch-credentials.py preview production
```
→ Connect servers for both environments in Kiro, query across them freely.

### UAT VPN (allows UAT only)

```bash
python3 scripts/fetch-credentials.py uat
```
→ Connect UAT servers. Preview/production servers will be disconnected (VPN unreachable).

### Switching VPN mid-session

Just run `fetch-credentials.py` for the new environment after switching. Old credentials stay in `.env` but those servers won't connect until the VPN is back.

---

## 🔄 Credential Lifecycle

```
┌─────────────────────────────────────────────────┐
│  Credentials are dynamic (Vault-issued)          │
│  Typical TTL: ~60 minutes                        │
│                                                   │
│  When they expire:                                │
│  1. Query fails with auth error                   │
│  2. Re-run: python3 scripts/fetch-credentials.py  │
│  3. Reconnect the affected server in Kiro panel   │
└─────────────────────────────────────────────────┘
```

---

## 🗂️ Database Schema Pattern

All services follow the same tenant isolation pattern:

```
database: <db_name>         (e.g. dmx, servicing_account)
  └── schema: <tenant>      (e.g. t1, t2, t1)
        ├── table: decision
        ├── table: application
        └── table: ...
```

**Query syntax:** `SELECT * FROM <tenant>.<table>`  
**Example:** `SELECT * FROM t1.decision ORDER BY created_on DESC LIMIT 10`

---

## 💻 Cross-Platform Support

| | macOS | Windows |
|---|---|---|
| `setup.py` | ✅ | ✅ |
| `fetch-credentials.py` | ✅ | ✅ |
| `start-postgres-mcp.py` | ✅ | ✅ |
| `.sh` scripts (bash) | ✅ | ❌ (use .py) |

Windows users need:
- Python 3.9+ on PATH
- Vault CLI installed
- Node.js + npx on PATH
- WSL **not** required

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| `vault: command not found` | Install Vault CLI: `brew install hashicorp/tap/vault` |
| `bad substitution` error | Use `python3 scripts/fetch-credentials.py` instead of the `.sh` version |
| MCP server shows error in panel | Credentials expired — re-run `fetch-credentials.py` and reconnect |
| `DATABASE_URL_* not set in .env` | Run `fetch-credentials.py` for that environment first |
| Connection timeout | Check you're on the right VPN for that environment |
| Rate limit in Kiro chat | Wait ~1 min. Avoid `SELECT *` on tables with large JSON columns |

---

## 📋 Command Reference

| Command | What it does |
|---------|-------------|
| `python3 scripts/setup.py` | Regenerate `mcp.json` + `db-context.md` from `parameters.json` |
| `python3 scripts/fetch-credentials.py preview` | Fetch credentials for all preview services |
| `python3 scripts/fetch-credentials.py preview production` | Fetch for both environments |
| `python3 scripts/fetch-credentials.py` | Show available environments and services |

---

## 🔒 Security Notes

- Credentials are **never committed** — `.env` is gitignored
- Credentials are **short-lived** — Vault issues them with a TTL (~60 min)
- Vault token is cached at `~/.vault-token` — standard Vault behavior
- `parameters.json` contains no secrets — only hostnames and Vault role names
- All database connections are **read-only** (Vault role permissions)

---

## 📝 License

Internal tooling — not for public distribution.
