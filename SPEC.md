# CatalogOps v3 — Product & Flow Spec

Status: draft v0.1 | Owner: Andrew | Builds on CatalogOps v2 (Streamlit +
Pandas + rule validator + LLM drafting)

## 1. Purpose

An operations desk where deterministic rules detect catalog, supplier and
invoice exceptions; LLM agents explain them and propose 3–5 resolution options
with evidence; a human approves, edits, rejects or escalates; every decision is
logged; recurring decisions become reusable rules/skills.

Positioning: "Applied-AI, LLM agent operations system with a
retrieval-augmented knowledge layer." RAG is only claimed once Slice 5 ships.

## 2. Non-goals (v3)

- No real email sending, payment execution, or writes to external systems.
- No multi-tenant SaaS, no complex agent frameworks, no autonomous case closure.
- No vector DB until keyword/metadata retrieval proves insufficient (D-007).

## 3. Users

Operator (reviews/decides), Reviewer/lead (escalations, skill approval). Demo
may use one local user.

## 4. Core flow

1. Upload CSV (catalog or invoices) -> register source (filename, hash, row
   count, time).
2. Normalize + validate with deterministic rules -> exceptions (structured
   evidence).
3. Each exception -> case (status OPEN, severity, SLA).
4. Retrieval (Slice 5): fetch relevant policy, similar past cases, supplier
   notes.
5. Agent run -> structured proposal set (diagnosis, confidence, impact, 3–5
   options).
6. Risk router tags each option: safe / review / restricted / forbidden.
7. Operator picks option, edits payload, adds reason -> approve | reject |
   escalate.
8. Approved action is applied by code (e.g., mark SKU blocked, save draft).
   Never external send.
9. Case closed with resolution reason. Audit trail complete.
10. Ops Analyst clusters repeated resolutions -> proposes a skill/rule ->
    operator approves -> saved + versioned.

## 5. Case states

`OPEN -> AGENT_REVIEW -> WAITING_HUMAN -> IN_PROGRESS -> RESOLVED`; branches:
`ESCALATED`, `REJECTED`, `DUPLICATE`. Transitions are validated in
`case_service.py`; illegal transitions raise errors.

## 6. Data model

SQLite for demo, Postgres-ready via SQLAlchemy.

Tables: `sources`, `catalog_items`, `invoices`, `exceptions`, `cases`,
`agent_runs`, `proposals`, `approvals`, `audit_events`, `skills`,
`knowledge_docs`.

Key fields:

- exceptions: `rule_id`, `entity_type`, `entity_id`, `severity`, `evidence_json`
- cases: `exception_id`, `status`, `severity`, `assigned_to`, `sla_due_at`,
  `created/updated/closed_at`
- proposals: `case_id`, `option_id`, `action_type`, `risk_tier`,
  `requires_approval`, `payload_json`, `rationale`, `sources_json`
- approvals: `proposal_id`, `approver_id`, `decision`, `edited_payload_json`,
  `rationale`, `decided_at`
- audit_events: `case_id`, `actor_type`, `actor_id`, `event_type`,
  `payload_json`, `created_at` (append-only)
- skills: `name`, `trigger_json`, `action_json`, `risk_tier`, `version`,
  `status`, `examples`

## 7. Agent contract (all agents)

Input: case + evidence (+ retrieved context). Output: JSON validated by
Pydantic:

```json
{
  "agent": "catalog",
  "case_id": 1,
  "diagnosis": "short diagnosis",
  "confidence": 0.8,
  "impact": "business impact",
  "proposals": []
}
```

Rules: 3–5 options; at least one low-risk option; every claim cites evidence
field or retrieved source; invalid JSON -> one retry -> rule-based fallback.

Agents: Catalog, Invoice, SupplierComms (draft only), OpsAnalyst (skill
proposals).

## 8. Risk tiers

| Tier | Examples | Behaviour |
|---|---|---|
| safe | internal note, tag | auto-apply, logged |
| review | draft email, enrichment suggestion | human reviews before save |
| restricted | change price, block SKU, mark invoice duplicate | explicit approval + reason |
| forbidden | send email, pay, delete source | not implemented |

## 9. Build slices

One per session; each ends with tests + memory update.

- **S1 Foundation:** DB models, repository, source registry, move v2 validator
  in, cases created from exceptions.
- **S2 Case UI:** inbox, case detail, status changes, notes, audit view.
- **S3 Agent proposals:** Pydantic schemas, Catalog agent, LLM client with
  fallback, proposal UI + approve/edit/reject/escalate.
- **S4 Governance:** risk router, policy checks, approval records, audit
  completeness test.
- **S5 Retrieval (RAG):** knowledge_docs, SQLite FTS5 + metadata filters,
  prior-case retrieval, citations in proposals.
- **S6 Invoice agent + sample invoices.csv.**
- **S7 Supplier drafts (copy/export only) + SupplierComms agent.**
- **S8 Skills:** clustering of resolved cases, skill proposal,
  approve/version, effectiveness counter.
- **S9 Metrics page + small eval set (precision/recall of rules,
  approval/edit rates).**
- **S10 README rewrite, 90-second demo script, deploy.**

### Post-v3 extensions

- **S11 Auth & RBAC:** local login, `OPERATOR` / `REVIEWER` / `ADMIN` roles,
  admin user management, service-layer permission checks. Restricted proposal
  approvals and skill approvals are reviewer/admin-only. OIDC/SSO is a follow-up.
- **S12 Postgres + Alembic + idempotent ingestion:** Alembic baseline migration
  for the full schema, Postgres URL normalization, and source deduplication by
  content hash + source type so re-uploading a file creates no duplicate cases.
- **S13 Agent observability + 30-case eval harness:** per-run latency,
  provider/model, token usage, schema validity and failure kind; cache-hit
  audit events; a 30-case labelled agent eval in `data/eval/` with deterministic
  fallback by default and explicit live LLM mode.
- **S14 Skill feedback loop:** idempotent skill matches linked to proposals,
  human outcomes (`ACCEPTED` / `EDITED` / `REJECTED`), effectiveness and health
  stats, approved skills in future agent context, and previous-version feedback
  passed to Ops Analyst for new versions.
- **S15 UX & portfolio polish:** Overview landing page with workflow guide,
  read-only workspace snapshot, idempotent demo-data shortcuts and page
  navigation; clearer AI-mode banner; consistent Streamlit width API; refreshed
  README, DEMO and DEPLOY narrative; CI workflow running tests and the
  deterministic agent eval without live LLM calls.

## 10. Evaluation

- Unit tests per rule (pytest).
- Golden CSVs with known exceptions.
- Agent eval: 30 labelled cases in `data/eval/agent_eval_cases.csv`; track
  label match, schema-valid rate, fallback rate, option acceptance rate and
  human edit rate. Deterministic fallback runs by default; `--live` is explicit.
- Retrieval eval: for 10 queries, is the expected policy in top-3?

## 11. Metrics shown in UI

Cases opened/closed, median time-to-close, approval/edit/rejection rates, top
exception types, skill hit counts, skill approval/edit rates and health flags,
fallback rate, agent schema-valid rate, cache-hit rate, average agent latency,
recent agent runs and eval label match.

## 12. Repo layout

`app.py` | `services/{ingestion,validation,cases,agents,governance,retrieval,audit,skills}/`
| `data/` | `tests/` | `AGENTS.md` `SPEC.md` `DECISIONS.md` `SKILLS.md`
`MEMORY.md`

## 13. LLM budget design (DeepSeek free tier on OpenCode credits)

- Use LLM only for: diagnosis + options, supplier drafts, skill proposals.
- One agent call per case, batched on demand (operator clicks Analyze), never
  on upload.
- Cache by input hash (`agent_runs.input_hash`); reuse identical results.
- Send compact evidence JSON, not raw rows; cap retrieved context to top 3
  snippets.
- Temperature low; JSON-only output; max tokens capped.
