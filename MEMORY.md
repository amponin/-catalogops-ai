MEMORY.md — living project memory (agent updates this itself)

Update rules (follow exactly)
Edit in place; keep this file under ~120 lines. Compress old entries into one line when needed.
Update at the END of every session and BEFORE credits run out.
Record facts only: what exists, what works, what is next. No chat summaries.
Never store secrets or API keys.
Sections 1–4 are overwritten each session; section 5–6 are appended; section 7 holds permanent facts.

1. Current state (overwrite)
Date: 2026-12-14
Version: CatalogOps v3 (S1–S10 complete).
Active slice: none — all slices complete.
Done: DB models/session/audit; source registry; catalog + invoice ingestion; deterministic validation rules and v2 validator shim; case inbox/status/notes/audit; provider-agnostic LLM client; Catalog/Invoice/SupplierComms/OpsAnalyst agents with schemas, caching and fallback; risk router, approvals and code-applied actions; SQLite FTS5 retrieval with LIKE fallback and citations; invoice sample flow; supplier drafts (copy/export only); skill clustering/proposal/approval/versioning/hit counts; metrics + 9-label rule eval; README, AGENTS/SPEC/SKILLS/DECISIONS docs, 90-second demo and deploy docs.
Tests: 59 passed. Full app smoke test passed across all pages.

2. Next step (overwrite, must be concrete)
Andrew manually reviews/tests the working tree (uncommitted, unpushed). If no issues, commit and push as the final v3 push. If a defect appears, fix it in the matching slice, rerun `.venv/bin/python -m pytest -q`, update this file.

3. Files touched last session (overwrite)
AGENTS.md, SPEC.md, SKILLS.md, DECISIONS.md, README.md, DEMO.md, DEPLOY.md, MEMORY.md
.env.example, .streamlit/config.toml, requirements.txt
app.py (dotenv + Streamlit secrets bridge)
services/ai_assistant.py (re-export generate_json/get_llm_mode)
services/retrieval/knowledge_repository.py (dialect-safe FTS5 fallback)

4. Open problems / blockers (overwrite)
No code blockers; all tests and final smoke pass.
External Streamlit Cloud deploy not performed from this environment (deploy guide added; needs GitHub push/account).
SPEC §10 30-case labelled agent eval is still future work; current eval is 9 catalog labels + 10 retrieval queries + mocked agent tests.
Legacy v2 session-state exception review remains on Data intake for compatibility; v3 Case inbox is primary.
Changes are uncommitted and unpushed per user instruction.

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

7. Permanent facts
Stack: Python 3.11, Pandas, Streamlit, SQLAlchemy 2.0, Pydantic v2, Pytest. SQLite demo DB; optional Postgres via DATABASE_URL.
Hard rules: see AGENTS.md. Decisions: DECISIONS.md D-001..D-017.
Existing repo: github.com/brosq6168/-catalogops-ai (v2: app.py, services/ai_assistant.py, validation_rules.py, validator.py, tests/test_validator.py).
Goal: portfolio piece for AI Operations roles (Droppe-style: agents propose, humans close cases, repeated issues become skills).
Budget: DeepSeek free model credits on OpenCode; LLM calls on demand, cached, compact context.
