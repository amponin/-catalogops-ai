# Deploying CatalogOps v3

## Local run

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

Open the URL Streamlit prints (usually `http://localhost:8501`). The app
creates `data/catalogops.db` on first start. On first login, create the first
administrator (or set the optional bootstrap variables below). No LLM key is
required; without one the UI shows the fallback badge and all agent flows use
deterministic templates.

## Streamlit Community Cloud

1. Push the repository to GitHub. Do not commit `.env` or `data/*.db`.
2. In Streamlit Community Cloud, create an app with:
   - Main file path: `app.py`
   - Python version: `3.11`
3. Add app secrets in the Streamlit Cloud UI (the app copies string secrets
   into the process environment at startup):

   ```toml
   LLM_PROVIDER = "deepseek"
   DEEPSEEK_API_KEY = "your-key"
   LLM_MODEL = "deepseek-chat"

   # Optional first-run admin; remove after first login.
   CATALOPS_BOOTSTRAP_ADMIN_EMAIL = "admin@example.com"
   CATALOPS_BOOTSTRAP_ADMIN_PASSWORD = "change-me-now"
   CATALOPS_BOOTSTRAP_ADMIN_NAME = "Administrator"
   ```

   Leave `DEEPSEEK_API_KEY` empty to run the deterministic fallback demo.
4. Deploy. Confirm the app header shows either `Production Mode` or
   `Rule-based fallback active`, and sign in as the bootstrap administrator.

### Persistent database on Streamlit Cloud

Streamlit Cloud's local filesystem is ephemeral. The default SQLite database is
fine for a demo, but it resets on restart/redeploy. For durable state, create a
Postgres database and set:

```toml
DATABASE_URL = "postgresql+psycopg://user:password@host:5432/catalogops"
```

`psycopg[binary]` is included in `requirements.txt`. On Postgres, `init_db()`
runs `alembic upgrade head`; the checked-in baseline lives in `migrations/`.
You can also run it explicitly before starting:

```bash
DATABASE_URL=postgresql+psycopg://user:password@host:5432/catalogops \
  .venv/bin/alembic upgrade head
```

For an older database created by `create_all`, recreate it or run
`alembic stamp head` before applying future migrations. Retrieval still falls
back from SQLite FTS5 to the LIKE search path on Postgres.

## Configuration reference

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PROVIDER` | `deepseek`, `openai`, or `generic` | `deepseek` |
| `DEEPSEEK_API_KEY` | DeepSeek key | unset |
| `OPENAI_API_KEY` | OpenAI key when provider is `openai` | unset |
| `LLM_API_KEY` | Generic provider key | unset |
| `LLM_BASE_URL` | OpenAI-compatible base URL | provider default |
| `LLM_MODEL` | Model name | `deepseek-chat` / `gpt-4o-mini` |
| `LLM_TEMPERATURE` | Sampling temperature | `0.1` |
| `LLM_MAX_TOKENS` | Output token cap | `1200` |
| `DATABASE_URL` | SQLAlchemy URL | `sqlite:///data/catalogops.db` |
| `CATALOPS_BOOTSTRAP_ADMIN_EMAIL` | First-run admin email | unset |
| `CATALOPS_BOOTSTRAP_ADMIN_PASSWORD` | First-run admin password | unset |
| `CATALOPS_BOOTSTRAP_ADMIN_NAME` | First-run admin display name | `Administrator` |

## Post-deploy smoke test

1. Open the app; sign in with the bootstrap administrator (or create the first
   admin), then confirm the **Overview** page renders the workflow guide,
   workspace snapshot and quick-start buttons with the AI mode badge.
2. **Overview** → `Load demo catalog` → open **Case inbox** and confirm
   cases exist.
3. **Case inbox** → `Analyze with Catalog agent` → confirm proposals and
   retrieved snippets render.
4. Approve a safe proposal and confirm the audit trail updates. As an operator,
   confirm restricted approval is disabled; as a reviewer/admin, confirm it is
   available.
5. Re-load the demo catalog and confirm the UI reports that the exact file was
   already ingested, with no duplicate cases.
6. **Metrics** → confirm the rule eval reads 100% precision and recall, the
   30-case deterministic agent eval reads 100% label match, and the agent
   observability section shows the analysis run latency/fallback details.
7. **Skills** → after a skill is approved and matched, confirm effectiveness
   counts and health render; approving/editing/rejecting the matched proposal
   updates accepted/edited/rejected feedback.

## Operational notes

- Local auth is a demo/deployment baseline; move to OIDC/SSO before real data.
  On ephemeral SQLite deployments, create the bootstrap admin again after each
  restart, or use Postgres for durable users.
- Locked-out administrator: run
  `.venv/bin/python scripts/reset_password.py <email>` with the deployment's
  `DATABASE_URL` set. It prompts for the new password and writes a
  `local-recovery` audit event.
- Source ingestion is idempotent for exact file content. Re-uploading the same
  file reuses the source and writes no duplicate rows or cases. Changed files
  create a new source; replacement/versioning is future work.
- No email, messaging or payment integration exists; there are no outbound
  credentials to configure.
- Audit events are append-only at the ORM layer; do not bypass the application
  with direct updates to `audit_events`.
- If a provider call fails or returns invalid JSON, the agent run is stored
  with `used_fallback = true` and the metrics fallback rate increases. Per-run
  latency, provider/model, token usage, schema validity and failure kind are in
  `agent_observations`.
- Deterministic agent eval is safe to run in deploys/CI:
  `.venv/bin/python scripts/run_agent_eval.py`. Only use `--live` when you
  intend to spend provider credits; it makes one LLM call per labelled case.
- GitHub Actions (`.github/workflows/ci.yml`) runs `pytest -q` and the
  deterministic 30-case eval on push and pull request. CI never runs `--live`.
