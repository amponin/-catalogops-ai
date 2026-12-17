# DECISIONS.md — architecture & engineering log

Format: `ID | Date | Decision | Why | Status`. Append new entries; never delete
(mark Superseded).

## v3 decisions

### D-001 No automatic external actions | 2026-12-13 | Accepted
Decision: the system never sends email, payments or writes to external systems.
Why: accountability stays with the operator; reduces risk; matches the pitch.

### D-002 LLM proposes, code applies | 2026-12-13 | Accepted
Decision: agents return JSON proposals validated by Pydantic. Only the approval
service applies changes. Why: prevents prompt-driven side effects; testable.

### D-003 Rules detect, LLM explains | 2026-12-13 | Accepted
Decision: detection is deterministic (`validation_rules`). The LLM never
decides whether an exception exists. Why: predictable, cheap, testable. Saves
credits.

### D-004 Append-only audit log | 2026-12-13 | Accepted
Decision: every state change/agent run/decision writes an `audit_events` row;
no updates or deletes. Why: reconstructability and trust.

### D-005 Fallback for every LLM call | 2026-12-13 | Accepted
Decision: on API error, rate limit or invalid JSON (after 1 retry), generate
template-based proposals from rules. Why: uptime during free-tier limits.

### D-006 SQLite first, Postgres-ready | 2026-12-13 | Accepted
Decision: SQLAlchemy 2.0 with SQLite for demo/Streamlit Cloud; schema compatible
with Postgres. Why: zero-infra deploy; honest migration path.

### D-007 Retrieval: FTS5 + metadata before embeddings | 2026-12-13 | Accepted
Decision: Slice 5 uses SQLite FTS5 and filters (doc type, category, supplier).
Add embeddings only if eval shows top-3 recall is poor. Why: small corpus,
explainable, free, no extra service.

### D-008 Streamlit UI, services as plain modules | 2026-12-13 | Accepted
Decision: keep Streamlit; services have no Streamlit imports. FastAPI wrapper is
optional later. Why: speed; keeps logic testable and portable.

### D-009 LLM provider abstraction | 2026-12-13 | Accepted
Decision: `ai_assistant.py` exposes `generate_json(prompt, schema)`; provider
(DeepSeek, others) is configured by env var. Why: free model may change; avoid
lock-in.

### D-010 Calls on demand + cached | 2026-12-13 | Accepted
Decision: agent analysis runs when the operator opens/analyzes a case; results
cached by input hash. Why: credit efficiency.

### D-011 Claim RAG only when shipped | 2026-12-13 | Accepted
Decision: README says "RAG-enabled" only after Slice 5 passes retrieval eval.
Why: honesty; avoid overclaiming.

### D-012 Cases are the operator unit | 2026-12-14 | Accepted
Decision: one case per exception; notes and status changes are audit events,
not mutable case fields. Why: stable work queue and append-only timeline.

### D-013 Code owns enforced risk | 2026-12-14 | Accepted
Decision: `risk_router.py` maps action types to enforced tiers; unknown actions
are forbidden. `action_guard.py` validates approval and applies actions. The
model's declared risk is never trusted to lower a tier. Why: prevents
prompt-driven side effects and tier understatement.

### D-014 Drafts are stored, never sent | 2026-12-14 | Accepted
Decision: supplier drafts live in `supplier_drafts`, are cached by input hash,
and are copy/export only. No outbound integration exists. Why: reinforces
D-001.

### D-015 Retrieval falls back outside FTS5 | 2026-12-14 | Accepted
Decision: SQLite uses FTS5; non-SQLite databases or SQLite builds without FTS5
use LIKE search with the same metadata filters. Why: keeps the Postgres path
and local demo working without adding a service or vector DB.

### D-016 Skills are versioned at approval | 2026-12-14 | Accepted
Decision: Ops Analyst proposals are stored as `PROPOSED`; approval marks the
new version `APPROVED` and prior approved versions `SUPERSEDED`; matching cases
increment `hit_count`. Why: reuse without autonomous application.

### D-017 Keep v2 compatibility shims | 2026-12-14 | Accepted
Decision: `services/validator.py` and the legacy v2 intake draft path remain as
compatibility shims while the v3 case/agent flow is primary. Why: preserve v2
tests and existing behavior during the revamp.

### D-018 Local auth + RBAC for S11 | 2026-12-14 | Accepted
Decision: add local password authentication with three roles (`OPERATOR`,
`REVIEWER`, `ADMIN`). The first user becomes an administrator; admins manage
users. Restricted proposal approvals and skill approvals require `REVIEWER` or
`ADMIN`. Permissions are enforced in the service layer, not only in the UI.
Local auth is the demo/deployment baseline; OIDC/SSO remains the production
follow-up. Why: prevent anonymous access and enforce separation of duties
without blocking the demo on an external identity provider.

### D-019 Alembic baseline + idempotent ingestion for S12 | 2026-12-15 | Accepted
Decision: add Alembic baseline migrations for the full schema. Keep
`init_db()`/`create_all` as the local test/demo shortcut; production/Postgres
deployments use `alembic upgrade head`. Source ingestion is idempotent by
`(content_hash, source_type)`: re-uploading the same content returns the
existing source and creates no duplicate catalog/invoice rows or cases.
File replacement/versioning is explicitly out of scope for this slice. Why:
prevent duplicate cases and provide a real schema-upgrade path.

### D-020 Agent observability + eval harness for S13 | 2026-12-16 | Accepted
Decision: store per-run observability in a one-to-one `agent_observations`
table linked to `agent_runs`: latency, provider/model, token counts, schema
validity, and failure kind. Record cache hits as `agent.cache_hit` audit
events. Add a 30-case labelled agent eval harness (`data/eval/
agent_eval_cases.csv`) that runs deterministic fallback by default and only
calls the LLM in explicit live mode. Human option acceptance and edit rates
continue to come from approvals. Why: keep the run table lean, avoid accidental
LLM spend on page render, and make routing/schema/fallback quality measurable.

### D-021 Skill feedback loop for S14 | 2026-12-17 | Accepted
Decision: record each approved-skill match in `skill_matches`, idempotent per
skill + case and linked to the matching proposal. Capture the human outcome on
that proposal as `ACCEPTED`, `EDITED`, or `REJECTED`. Approved skills are
injected into future agent context; effectiveness and a `review` health flag
are shown in Skills and Metrics. Previous-version stats are passed to Ops
Analyst when proposing a new version. Why: close the learning loop from human
decisions back into future analysis without allowing autonomous application.

### D-022 UX & portfolio polish for S15 | 2026-12-17 | Accepted
Decision: make Overview the default landing page with a read-only workspace
snapshot, a four-step workflow guide, explicit demo-data loading buttons and
role-aware navigation shortcuts. Demo shortcuts reuse idempotent ingestion and
knowledge-seeding services; they never bypass approvals or write proposals.
Refresh docs and add CI that runs pytest plus the deterministic 30-case agent
eval only (never `--live`). Why: improve first-run and demo clarity and make
portfolio quality checks visible without changing schema or safety boundaries.

## Superseded v2 decisions (kept for history)

### v2-1 Domain focus | Status: Superseded by SPEC v3 positioning
Human-in-the-loop catalog operations desk instead of a generalized e-commerce
mock platform.

### v2-2 Decoupled multi-mode AI gateway | Status: Superseded by D-005, D-009
v2 sniffed `OPENAI_API_KEY` and used `instructor` for structured extraction
with a deterministic fallback. v3 uses a provider-agnostic `generate_json`
boundary and keeps the v2 helper only for the legacy intake path.

### v2-3 Deterministic vs heuristic separation | Status: Superseded by D-003
Validation belongs in Pandas/code; LLM handles explanation and drafting.

### v2-4 Pydantic data contract | Status: Superseded by D-002, D-005
Model output is schema-validated before it can reach the UI or database.
