MEMORY.md — living project memory (agent updates this itself)

Update rules (follow exactly)
Edit in place; keep this file under ~120 lines. Compress old entries into one line when needed.
Update at the END of every session and BEFORE credits run out.
Record facts only: what exists, what works, what is next. No chat summaries.
Never store secrets or API keys.
Sections 1–4 are overwritten each session; section 5–6 are appended; section 7 holds permanent facts.

1. Current state (overwrite)
Date: 2026-12-17
Version: CatalogOps v3 + S11 auth/RBAC + S12 migrations/idempotency + S13 observability/eval + S14 skill feedback loop + S15 UX/portfolio polish.
Active slice: S15 complete.
Done: DB models/session/audit; source registry; catalog + invoice ingestion; deterministic validation rules and v2 validator shim; case inbox/status/notes/audit; provider-agnostic LLM client; Catalog/Invoice/SupplierComms/OpsAnalyst agents with schemas, caching and fallback; risk router, approvals and code-applied actions; SQLite FTS5 retrieval with LIKE fallback and citations; invoice sample flow; supplier drafts (copy/export only); skill clustering/proposal/approval/versioning/hit counts; metrics + 9-label rule eval; S11 local scrypt auth/RBAC; S12 Alembic baseline, Postgres URL normalization/startup migrations, idempotent source ingestion, duplicate-upload warning; local password recovery CLI; S13 per-run `agent_observations`, cache-hit audit events, provider/failure metrics, recent-runs UI, 30-case labelled agent eval with deterministic fallback default and `--live` CLI; S14 `skill_matches` feedback table, idempotent match/proposal linking, ACCEPTED/EDITED/REJECTED outcomes on approvals, effectiveness/health stats, approved skills injected into future agent context, previous-version feedback to Ops Analyst, Skills/Metrics/case UI updates; S15 Overview landing page with workflow guide, workspace snapshot, idempotent demo-data shortcuts and navigation, friendlier fallback banner, Streamlit `width="stretch"` cleanup, refreshed docs/demo/deploy, GitHub Actions CI (pytest + deterministic eval).
Tests: 87 passed. AppTest smoke passed: login → Overview renders and quick-loads demo catalog/invoices/knowledge (including idempotent reload) → navigates to Case inbox; Skills, Metrics, Supplier drafts and Knowledge render. Deterministic agent eval still 30/30. No schema changes.

2. Next step (overwrite, must be concrete)
Andrew reviews/tests S15 (Overview landing, demo shortcuts, navigation, docs, CI workflow). If no issues, push as S15. Remaining production gaps: source replacement/versioning, OIDC/SSO, multi-tenancy, live Postgres integration test, live LLM eval.

3. Files touched last session (overwrite)
DECISIONS.md, SPEC.md, README.md, DEMO.md, DEPLOY.md, MEMORY.md
app.py
services/overview.py (new)
ui/pages/overview.py (new), admin.py, cases.py, drafts.py, intake.py, invoices.py, knowledge.py, metrics.py, skills.py
tests/test_overview.py (new)
.github/workflows/ci.yml (new)

4. Open problems / blockers (overwrite)
No code blockers; all 87 tests pass.
S15 complete locally; not yet pushed.
Live LLM eval (`--live`) has not been run against a real provider; deterministic eval and fake-generator schema tests pass.
No live Postgres server available; Postgres path is verified via Alembic offline DDL compilation and URL normalization.
Existing SQLite DBs created by create_all need `alembic stamp head` before future Alembic migrations; new tables are created by init_db/create_all.
Source replacement/versioning for changed files is still future work.
Local password auth is the baseline; OIDC/SSO and multi-tenant workspaces remain future work.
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
`AgentRun.observation` is a one-to-one `agent_observations` row; migration revision `9ba69fd4a7df` adds the table.
`AgentObservation.schema_valid` is True for valid model/contract output, False for LLMInvalidResponse, None when no schema output existed (e.g. provider unavailable or deterministic eval).
`BaseAgent` records provider `custom` for injected test generators and `fallback` when default client has no config; cache hits are `agent.cache_hit` audit events.
`agent_for_case` routes invoice source-level exceptions by `view.source.source_type == "invoice"`; entity_type alone was wrong for `invoice.missing_columns`.
Agent eval runs in an in-memory SQLite DB; deterministic mode passes an unavailable generator so no LLM spend. `--live` makes one LLM call per labelled case.
`evaluate_agents(session=...)` uses production session only for option acceptance/human edit rates; eval cases never write production DB.
`scripts/run_agent_eval.py --json` prints per-case results; default output prints summary + mismatches.
Metrics page runs deterministic eval on render; avoid replacing it with live mode.
`skill_matches` migration revision is `3ead8c2812d3`; unique `(skill_id, case_id)`.
`match_skills_for_case` is idempotent per skill+case; increments `hit_count` only on a new match and links the latest proposal with the skill action_type.
`record_approval` records skill outcomes via local import of `services.skills.feedback.record_skill_feedback`; EDITED only when `edited_payload_json` differs from `payload_json`; audits `skill.feedback_recorded`.
`SkillStats.health`: `new` when <3 decided, `healthy` when approval_rate >=0.75 and edit_rate <=0.25, otherwise `review`.
`BaseAgent` injects approved skills via local import of `skill_context`; approving a skill changes the context hash and invalidates the next analysis cache once.
`propose_skill` passes previous pattern stats to Ops Analyst as `previous_skill_feedback`; `SkillCandidate.active_skill_version` shows coverage.
Overview is the default page; sidebar radio key is `workspace_page`; pages navigate by setting that key via button callbacks.
Overview demo buttons reuse `ingest_catalog` (`filename="demo_catalog.csv"`), `ingest_invoices` (`filename="sample_invoices.csv"`) and `seed_demo_knowledge`, so duplicate reloads stay idempotent.
UI uses `width="stretch"` instead of deprecated `use_container_width=True` (Streamlit 1.68.0 installed).
CI runs `pytest -q` and deterministic `scripts/run_agent_eval.py` only; never `--live`.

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
2026-12-16 | S13 | complete | 79 passed
2026-12-17 | S13 | pushed | 79 passed
2026-12-17 | S14 | complete | 85 passed
2026-12-17 | S14 | pushed | 85 passed
2026-12-17 | S15 | complete | 87 passed

7. Permanent facts
Stack: Python 3.11, Pandas, Streamlit, SQLAlchemy 2.0, Alembic, Pydantic v2, Pytest. SQLite demo DB; optional Postgres via DATABASE_URL.
Hard rules: see AGENTS.md. Decisions: DECISIONS.md D-001..D-022.
Existing repo: github.com/brosq6168/-catalogops-ai (v2: app.py, services/ai_assistant.py, validation_rules.py, validator.py, tests/test_validator.py).
Goal: portfolio piece for AI Operations roles (Droppe-style: agents propose, humans close cases, repeated issues become skills).
Budget: DeepSeek free model credits on OpenCode; LLM calls on demand, cached, compact context.
