# CatalogOps AI — v3

A human-in-the-loop operations desk for supplier catalog and invoice
exceptions. Deterministic rules detect problems, LLM agents explain them and
propose 3–5 resolution options with evidence, and a human approves, edits,
rejects or escalates every decision. Every state change is audited;
repeated resolutions can become approved, versioned skills.

RAG is enabled in v3: Slice 5 ships SQLite FTS5 retrieval with metadata
filters, and the retrieval eval checks 10 queries for expected-policy top-3
recall.

## What the app does

- **Overview:** the landing page explains the four-step workflow, shows a live
  workspace snapshot (open/closed cases, sources, knowledge, skills, drafts),
  and offers one-click idempotent demo-data loading plus page shortcuts.
- **Intake:** upload catalog or invoice CSVs (or load the bundled demo files).
  Sources are registered with filename, hash, row count and timestamp.
  Re-uploading identical content reuses the existing source and creates no
  duplicate rows or cases.
- **Auth & roles:** first-run administrator setup, local password login, and
  `OPERATOR` / `REVIEWER` / `ADMIN` roles. Restricted approvals and skill
  decisions are reviewer/admin-only; admins manage users.
- **Deterministic validation:** Pandas rules emit structured exceptions; every
  exception becomes a case in `OPEN` state.
- **Case inbox:** filter by status, severity and rule; inspect evidence,
  retrieved policy snippets, agent proposals, supplier drafts and the full
  audit trail.
- **Agent proposals:** Catalog and Invoice agents return schema-validated JSON
  with diagnosis, confidence, impact and 3–5 options. A rule-based fallback
  runs when the provider is unavailable or returns invalid JSON. Each run
  records latency, provider/model, token usage, schema validity and failure kind.
- **Agent evaluation:** 30 labelled cases cover catalog and invoice rules.
  Deterministic fallback runs by default; live LLM mode is explicit via
  `scripts/run_agent_eval.py --live`.
- **Governance:** a code-owned risk router enforces safe / review / restricted
  / forbidden tiers. Restricted actions need explicit approval plus a reason.
  Forbidden actions are not implemented.
- **Drafting:** the SupplierComms flow creates copy/export-only drafts. Nothing
  is sent automatically.
- **Knowledge:** policy/playbook/supplier notes are searched with FTS5 plus
  metadata filters, returning citable snippets.
- **Skills feedback loop:** resolved cases with the same rule and approved
  action are clustered. At 5 or more, Ops Analyst proposes a skill; approval
  versions it. Matching is idempotent per case, approval outcomes are recorded
  as accepted/edited/rejected, approved skills are injected into future agent
  context, and effectiveness/health stats feed new-version proposals.
- **Metrics:** cases opened/closed, median time-to-close, approval/edit/rejection
  rates, top exception types, fallback rate, skill hits/approval/edit rates and
  health flags, agent observability (schema-valid rate, latency, cache hits,
  recent runs), rule precision/recall and the 30-case agent eval.

## Safety invariants

- No automatic email/message sending, payment execution or external writes.
- The LLM never writes to the database. It proposes JSON; code validates and
  applies approved actions.
- Deterministic rules decide whether an exception exists.
- Every state change writes an append-only `audit_events` row.
- Every LLM call has a deterministic fallback.
- Unknown actions are treated as forbidden by the risk router.
- Roles and approval authority are enforced in the service layer, not only in
  the Streamlit UI.

## Architecture

```mermaid
flowchart TD
    A[Catalog or invoice CSV] --> B[Source registry]
    B --> C[Deterministic validation]
    C --> D[Exceptions -> cases]
    D --> E[Case inbox]
    E --> F[Retrieval: FTS5 top 3 snippets]
    F --> G[Agent run: schema-validated proposals]
    G --> H[Risk router: safe/review/restricted/forbidden]
    H --> I[Human approve/edit/reject/escalate]
    I --> J[Code applies approved action]
    J --> K[(SQLite / SQLAlchemy DB)]
    K --> L[Audit trail + metrics]
    D --> M[Repeated resolutions -> Ops Analyst]
    M --> N[Skill proposal -> human approval -> version]
```

## Tech stack

- Python 3.11, Streamlit, Pandas
- SQLAlchemy 2.0 + SQLite for the demo; `DATABASE_URL` supports Postgres
- Alembic migrations for the full schema; Postgres startups run `upgrade head`
- Pydantic v2 response contracts
- OpenAI-compatible client with configurable provider
- Pytest + GitHub Actions CI (tests and deterministic agent eval)

## Project structure

```text
catalogops-ai/
├── app.py
├── ui/pages/                 # Streamlit pages
├── services/
│   ├── ingestion/            # source registry, catalog + invoice pipelines
│   ├── validation/           # deterministic catalog + invoice rules
│   ├── cases/                # case repository, transitions, notes
│   ├── agents/               # LLM client, catalog/invoice/supplier/ops agents
│   ├── governance/           # risk router, approval service, action guard
│   ├── retrieval/            # knowledge docs, FTS5 + LIKE fallback
│   ├── audit/                # append-only audit writer
│   ├── drafts/               # supplier draft generation/cache
│   ├── skills/               # clustering, proposals, approval, hit counts
│   ├── metrics/              # dashboard metrics, rule eval + 30-case agent eval
│   ├── auth/                 # local login, roles, permission checks
│   ├── db/                   # SQLAlchemy models, engine/session helpers
│   ├── overview.py           # workspace snapshot for the Overview page
│   ├── ai_assistant.py       # legacy v2 compatibility path + generate_json
│   └── validator.py          # v2-compatible validation shim
├── data/
│   ├── sample_supplier_catalog.csv
│   ├── sample_invoices.csv
│   ├── knowledge_docs.csv
│   └── eval/
│       ├── catalog_rule_expectations.csv
│       └── agent_eval_cases.csv
├── migrations/               # Alembic baseline + future schema migrations
├── alembic.ini
├── scripts/                  # local recovery + agent eval CLI
├── tests/
├── .github/workflows/ci.yml  # pytest + deterministic agent eval
├── AGENTS.md  SPEC.md  DECISIONS.md  SKILLS.md  MEMORY.md
├── DEMO.md  DEPLOY.md  README.md
└── requirements.txt
```

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The app works without an API key: agents use the deterministic fallback and
the full demo flow remains available. On first start, create the first
administrator in the login screen, then add operator/reviewer accounts in
**Users**.

### Database migrations

SQLite local development uses `create_all` automatically. Postgres deployments
use the checked-in Alembic baseline; `init_db()` runs `upgrade head` on a
Postgres connection. To run it explicitly:

```bash
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/catalogops \
  .venv/bin/alembic upgrade head
```

For an existing database created by the older `create_all` path, either
recreate it or stamp the baseline before applying future migrations:

```bash
.venv/bin/alembic stamp head
```

### Authentication

Local password authentication is the demo/deployment baseline. Roles are
enforced in `services/auth`:

| Role | Can do |
|---|---|
| `OPERATOR` | Run analysis, approve safe/review actions, add notes, generate drafts, propose skills |
| `REVIEWER` | Everything an operator can do, plus approve restricted actions and approve/reject skills |
| `ADMIN` | Reviewer capabilities plus user management |

The first user must be an administrator. To bootstrap one from the environment
when the users table is empty:

```dotenv
CATALOPS_BOOTSTRAP_ADMIN_EMAIL=admin@example.com
CATALOPS_BOOTSTRAP_ADMIN_PASSWORD=change-me-now
CATALOPS_BOOTSTRAP_ADMIN_NAME=Administrator
```

Remove those variables after first login. Replace local auth with SSO/OIDC
before using real supplier data.

#### Forgot local password

If the only administrator is locked out, reset the password from the repo
root. The command prompts for the new password twice and never puts it in shell
history:

```bash
.venv/bin/python scripts/reset_password.py admin@example.com
```

It updates the scrypt hash and appends an `auth.password_reset` audit event
with actor `local-recovery`. This is a filesystem-level recovery command, not
an app feature.

### LLM configuration

Set provider values in `.env` or the process environment:

```dotenv
# DeepSeek (default provider)
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=your-key
LLM_MODEL=deepseek-chat

# OpenAI alternative
# LLM_PROVIDER=openai
# OPENAI_API_KEY=your-key
# LLM_MODEL=gpt-4o-mini

# Generic OpenAI-compatible endpoint
# LLM_PROVIDER=generic
# LLM_API_KEY=your-key
# LLM_BASE_URL=https://your-endpoint/v1
# LLM_MODEL=your-model
```

Optional: `DATABASE_URL` (default `sqlite:///data/catalogops.db`),
`LLM_TEMPERATURE`, `LLM_MAX_TOKENS`.

## Demo

See [`DEMO.md`](DEMO.md) for a 90-second walkthrough.

Quick path:

1. Sign in as an administrator; create operator/reviewer accounts in **Users**
   if you want to demonstrate separation of duties.
2. **Overview** → use the quick-start buttons to load the demo catalog
   (9 products, 9 cases), demo invoices (7 lines, 8 cases) and demo knowledge
   (10 policy/playbook/note docs). The same buttons are available on the intake
   and Knowledge pages.
3. **Case inbox** → select a case → `Analyze with ... agent`.
4. Review retrieved snippets and proposals; approve a restricted action after
   editing the payload and adding a reason.
5. **Generate supplier draft**; review/download in **Supplier drafts**.
6. **Metrics** → check counts, rates, agent observability, rule eval and the
   30-case agent eval.
7. **Skills** → after 5 resolved cases with the same rule + action, propose,
   approve and version a skill; later cases record matched outcomes and skill
   effectiveness.

## Tests and evaluation

```bash
.venv/bin/python -m pytest -q
```

Current suite: **87 tests passing**.

GitHub Actions runs the same test command plus the deterministic 30-case agent
eval on every push and pull request. CI never runs `--live`, so it cannot spend
provider credits.

Coverage includes:

- v2 compatibility validation tests
- local password auth, role permissions, bootstrap admin and user management
- local password recovery CLI service and audit event
- Alembic migrations, Postgres offline DDL compilation and URL normalization
- idempotent catalog/invoice ingestion (same content reuses the source)
- source registration, exception persistence and case creation
- legal/illegal case transitions, notes and audit trail
- agent schema validation, caching, invalid output, observability and fallback
- 30-case labelled agent evaluation with deterministic and custom generator modes
- risk routing, approval gating, edited payloads and code-applied actions
- FTS5 retrieval with metadata filters and 10-query top-3 retrieval eval
- invoice rules, Invoice agent, source-level routing and approved corrections
- supplier draft fallback, caching and no-send guarantee
- skill clustering, proposal, approval, versioning, idempotent matching and
  hit counts
- skill feedback outcomes, effectiveness/health stats and context injection
- metrics, observability and a labelled catalog rule eval (precision/recall/F1)

The rule eval currently scores **1.0 precision / 1.0 recall** on the 9 labelled
demo exceptions. The deterministic agent eval matches **30 / 30** labels.

Run the agent eval from the repo root:

```bash
.venv/bin/python scripts/run_agent_eval.py          # deterministic, no LLM calls
.venv/bin/python scripts/run_agent_eval.py --live   # explicit live LLM mode
```

## Deployment

See [`DEPLOY.md`](DEPLOY.md) for local and Streamlit Community Cloud steps.
The demo database is SQLite; Streamlit Cloud storage is ephemeral, so use a
Postgres `DATABASE_URL` for durable state. No credentials for email or payments
exist because those actions are intentionally not implemented.

## Current limitations

- Local password auth with roles; OIDC/SSO and multi-tenant workspaces are not
  implemented yet.
- Ingestion is idempotent for exact content; changed files create a new source,
  and there is no source replacement/supersession workflow yet.
- Postgres DDL is checked via Alembic offline compilation; no live Postgres
  integration test runs in this environment.
- SQLite FTS5 is SQLite-only; non-SQLite databases use LIKE retrieval.
- No real outbound messaging or payment execution, by design.
- Live agent eval is explicit and not run in CI; schema-valid rates depend on
  the configured provider and model.
- Skill proposals remain human-triggered; feedback flags a skill for review but
  never auto-creates a new version or applies an action.
- The **Data intake** page keeps the v2 session-state exception review for
  compatibility; the v3 **Case inbox** is the primary workflow.
