# AGENTS.md — read this first (OpenCode entry point)

Project: CatalogOps v3 — human-in-the-loop agent operations console for
supplier catalog and order-to-cash exceptions.

## Credit-saving protocol (mandatory)

- Read ONLY: `MEMORY.md` (always), then the `SPEC.md` section for the current
  slice. Do not read the whole repo.
- Load a skill from `SKILLS.md` only if the task matches its trigger. Do not
  load all skills.
- Work in ONE slice at a time (see `SPEC.md` §9). Finish, test, update memory,
  stop.
- Prefer editing small files. Never rewrite a file to change a few lines.
- Do not paste large files or CSVs into the prompt. Use `head`, `grep`, and
  targeted line ranges.
- Run `pytest -q` (not verbose). Fix only failing tests.
- End every session by updating `MEMORY.md` (see its update rules). If credits
  are low, update memory FIRST, then continue.
- If a decision is non-trivial and not in `DECISIONS.md`, add an entry before
  coding it.

## Hard rules

- No automatic sending of email/messages/payments. Ever. (D-001)
- The LLM never writes to the DB directly. It returns schema-validated
  proposals; code applies them after approval. (D-002)
- Deterministic rules detect issues; the LLM explains and proposes. (D-003)
- Every state change writes an audit event. (D-004)
- Every LLM call must have a rule-based fallback. (D-005)

## Current repo entry points

- `README.md` — setup, architecture and demo overview.
- `SPEC.md` — product flow, data model, slices and evaluation.
- `DECISIONS.md` — architecture decisions D-001 onward.
- `SKILLS.md` — reusable coding procedures.
- `MEMORY.md` — current state, next step, gotchas.
- `DEMO.md` — 90-second demo script.
- `DEPLOY.md` — local and Streamlit Cloud deployment notes.
