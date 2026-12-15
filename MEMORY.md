MEMORY.md — living project memory (agent updates this itself)

Update rules (follow exactly)
Edit in place; keep this file under ~120 lines. Compress old entries into one line when needed.
Update at the END of every session and BEFORE credits run out.
Record facts only: what exists, what works, what is next. No chat summaries.
Never store secrets or API keys.
Sections 1–4 are overwritten each session; section 5–6 are appended; section 7 holds permanent facts.

1. Current state (overwrite)
Date: 2026-12-15
Version: CatalogOps v3 + S11 auth/RBAC + S12 migrations/idempotent ingestion.
Active slice: S12 complete.
Done: DB models/session/audit; source registry; catalog + invoice ingestion; deterministic validation rules and v2 validator shim; case inbox/status/notes/audit; provider-agnostic LLM client; Catalog/Invoice/SupplierComms/OpsAnalyst agents with schemas, caching and fallback; risk router, approvals and code-applied actions; SQLite FTS5 retrieval with LIKE fallback and citations; invoice sample flow; supplier drafts (copy/export only); skill clustering/proposal/approval/versioning/hit counts; metrics + 9-label rule eval; S11 local scrypt auth, OPERATOR/REVIEWER/ADMIN roles, first-admin setup, login/logout, admin user management, service-layer permission checks, reviewer-only restricted/skill approvals; S12 Alembic baseline, Postgres URL normalization/startup migrations, idempotent source registration by content hash + type, duplicate-upload UI warning; local password recovery CLI (`scripts/reset_password.py`); docs/demo/deploy. S12 pushed to origin (`8d79583`).
Tests: 74 passed. AppTest smoke passed: first-admin setup, admin pages, operator login/sign-out, Users hidden for operator, restricted approval disabled for operator, duplicate catalog/invoice upload warning with no duplicate cases. CLI recovery tested on temp DB.

2. Next step (overwrite, must be concrete)
Andrew resets the local admin password with `.venv/bin/python scripts/reset_password.py andrewmponin@gmail.com`, then verifies login. After that start S13: agent observability + 30-case eval harness.

3. Files touched last session (overwrite)
DECISIONS.md, SPEC.md, README.md, DEPLOY.md, MEMORY.md, requirements.txt
alembic.ini, migrations/{env.py,script.py.mako,versions/ceb9dc40d68c_initial_schema.py} (new)
services/db/{session,migrations,__init__}.py, services/db/models.py (Source unique constraint)
services/ingestion/{source_registry,service,invoice_service,__init__}.py
services/auth/recovery.py (new), scripts/reset_password.py (new)
ui/pages/{intake,invoices}.py
tests/{test_migrations.py,test_password_recovery.py (new),test_case_workflow.py,test_invoices.py}

4. Open problems / blockers (overwrite)
No code blockers; all 74 tests pass.
Local `data/catalogops.db` has one admin: `andrewmponin@gmail.com` (active, last_login None); Andrew forgot the password. Recovery CLI added, not yet run on the real DB.
No live Postgres server available; Postgres path is verified via Alembic offline DDL compilation and URL normalization.
Existing SQLite DBs created by create_all need `alembic stamp head` before future migrations; current idempotency works without the new unique constraint.
Source replacement/versioning for changed files is still future work.
Local password auth is the baseline; OIDC/SSO and multi-tenant workspaces remain future work.
SPEC §10 30-case labelled agent eval is still future work.
Legacy v2 session-state exception review remains on Data intake for compatibility; v3 Case inbox is primary.

5. Gotchas learned (append, one line each)
SQLAlchemy models use integer PKs and SQLite JSON columns; tests use in-memory SQLite + StaticPool.
AuditEvent has before_update/before_delete listeners, so tests that modify one must roll back.
Demo catalog has 9 data rows and 9 deterministic exceptions.
Use `.venv/bin/python -m pytest -q`; system Python has no project dependencies installed.
Demo invoices: 7 lines and 8 exceptions.
Demo knowledge corpus: 10 docs; retrieval eval covers 10 queries.
Known action types map to enforced risk in `risk_router.py`; unknown actions are forbidden.
`record_approval` uses a savepoint so a failed action does not leave an approval row.
FTS5 is SQLite-only; other dialects (or missing FTS5) use the LIKE search fallback.
Catalog item actions update `catalog_items`; invoice actions update `invoices`.
Streamlit Cloud secrets are copied into `os.environ` at app startup.
Draft generation and agent analysis are cached by input hash.
No email/message/payment send path exists; supplier drafts are copy/export only.
First user must be ADMIN; bootstrap env only applies when the users table is empty.
`record_approval`, `approve_skill` and `reject_skill` require an actor User; OPERATOR cannot approve restricted actions or skills.
Local auth uses stdlib scrypt; no new dependency. Login page reruns after `session_scope` so the new user commits before session state changes.
`register_source` returns `SourceRegistration(source, created)`; duplicate content by `(content_hash, source_type)` reuses the source.
Duplicate ingestion returns `created=False` with empty exceptions/cases/items; UI shows an idempotency warning and skips duplicate metrics.
SQLite startup uses `create_all`; Postgres startup runs Alembic `upgrade head` from `migrations/`.
Alembic baseline revision is `ceb9dc40d68c`; existing create_all DBs should `alembic stamp head`.
The venv has no pip; install packages with `uv pip install --python .venv/bin/python ...`.
Local recovery is `scripts/reset_password.py <email>`; it prompts via getpass, updates scrypt hash, audits `auth.password_reset` as `local-recovery`. Run with the deployment's `DATABASE_URL`.
`scripts/reset_password.py` bootstraps repo root into sys.path so it works as a file from repo root.

6. Session log (append, one line each: date | slice | result | tests)
2026-12-13 | docs | created | n/a
2026-12-13 | S1 | complete | 11 passed
2026-12-14 | S2 | complete | 16 passed
2026-12-14 | S3 | complete | 21 passed
2026-12-14 | S4 | complete | 28 passed
2026-12-14 | S5 | complete | 42 passed
2026-12-14 | S6 | complete | 47 passed
2026-12-14 | S7 | complete | 51 passed
2026-12-14 | S8 | complete | 55 passed
2026-12-14 | S9 | complete | 58 passed
2026-12-14 | S10 | complete | 59 passed
2026-12-14 | S11 | complete | 67 passed
2026-12-15 | S12 | complete | 72 passed
2026-12-15 | S12 | pushed + password recovery CLI | 74 passed

7. Permanent facts
Stack: Python 3.11, Pandas, Streamlit, SQLAlchemy 2.0, Alembic, Pydantic v2, Pytest. SQLite demo DB; optional Postgres via DATABASE_URL.
Hard rules: see AGENTS.md. Decisions: DECISIONS.md D-001..D-019.
Existing repo: github.com/brosq6168/-catalogops-ai (v2: app.py, services/ai_assistant.py, validation_rules.py, validator.py, tests/test_validator.py).
Goal: portfolio piece for AI Operations roles (Droppe-style: agents propose, humans close cases, repeated issues become skills).
Budget: DeepSeek free model credits on OpenCode; LLM calls on demand, cached, compact context.
