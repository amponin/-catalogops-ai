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
creates `data/catalogops.db` on first start. No LLM key is required; without
one the UI shows the fallback badge and all agent flows use deterministic
templates.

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
   ```

   Leave `DEEPSEEK_API_KEY` empty to run the deterministic fallback demo.
4. Deploy. Confirm the app header shows either `Production Mode` or
   `Failover Activated`.

### Persistent database on Streamlit Cloud

Streamlit Cloud's local filesystem is ephemeral. The default SQLite database is
fine for a demo, but it resets on restart/redeploy. For durable state, create a
Postgres database and set:

```toml
DATABASE_URL = "postgresql+psycopg://user:password@host:5432/catalogops"
```

`psycopg[binary]` is included in `requirements.txt`. Tables are created by
`init_db()` on startup. Retrieval automatically falls back from SQLite FTS5 to
the LIKE search path on Postgres.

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

## Post-deploy smoke test

1. Open the app; confirm no exception banner and the AI mode badge.
2. **Data intake** → `Load demo catalog` → open **Case inbox** and confirm
   cases exist.
3. **Case inbox** → `Analyze with Catalog agent` → confirm proposals and
   retrieved snippets render.
4. Approve a safe proposal and confirm the audit trail updates.
5. **Metrics** → confirm the rule eval reads 100% precision and recall.

## Operational notes

- No email, messaging or payment integration exists; there are no outbound
  credentials to configure.
- Audit events are append-only at the ORM layer; do not bypass the application
  with direct updates to `audit_events`.
- If a provider call fails or returns invalid JSON, the agent run is stored
  with `used_fallback = true` and the metrics fallback rate increases.
