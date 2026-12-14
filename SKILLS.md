# SKILLS.md — reusable procedures for the coding agent

Load a skill only when its trigger matches. Each skill is short on purpose
(credit saving). Distinct from in-app "skills" (business rules stored in the
DB); those are described in `SPEC.md` §4 step 10.

## SK-1 add-validation-rule

Trigger: new data check requested.

Steps:
1. Add a function in `services/validation/rules_*.py` returning exception
   dicts (`rule_id`, `severity`, `entity_id`, `field`, `observed`, `evidence`).
2. Register it in the rule registry.
3. Add pytest coverage with one passing and one failing row.
4. Add the rule to the golden CSV.
5. Done when `pytest -q` passes.

## SK-2 add-agent

Trigger: new agent (catalog, invoice, comms, analyst).

Steps:
1. Define a Pydantic output schema in `response_schemas.py` (reuse the base).
2. Add a prompt file in `agents/prompts/<agent>.md` under 400 words,
   JSON-only.
3. Subclass `BaseAgent`: build compact context, call `generate_json`, validate,
   retry once, else fallback.
4. Write a fallback that builds options from `rule_id` templates.
5. Test with a mocked LLM (valid, invalid, error). Never call the real API in
   tests.

## SK-3 add-case-transition

Trigger: new status or action.

Steps: update the allowed transitions map in `case_service.py`; write an audit
event; test legal and illegal transitions.

## SK-4 approval-flow

Trigger: any action that changes data.

Steps: the action goes through `action_guard.apply(proposal, approval)`; check
the risk tier; forbidden -> raise; restricted -> require approval + reason;
write approval and audit rows in one DB transaction.

## SK-5 retrieval-query

Trigger: Slice 5 or context lookup.

Steps: build the query from `rule_id` + category + supplier; filter by doc
type; FTS5 top 3; truncate each snippet to 300 chars; return with ids for
citation. Test: expected doc in top 3.

## SK-6 skill-proposal (in-app)

Trigger: >= 5 resolved cases with the same `rule_id` and same `action_type`.

Steps: Ops Analyst receives counts + 3 example cases (not all); returns trigger
condition, action, risk tier; operator approves; store versioned in skills;
increment hit counter when matched.

## SK-7 write-supplier-draft

Trigger: operator requests a message.

Rules: use only case facts; list the exact SKUs/fields; polite, short, one
clear ask, deadline placeholder; output draft only; label "Not sent".

## SK-8 low-credit-mode

Trigger: credits low or rate limits.

Steps: stop exploring; update `MEMORY.md` with the exact next step and files
touched; commit; finish the smallest testable unit; avoid refactors.

## SK-9 session-wrap-up

Steps: run `pytest -q`; update `MEMORY.md` (state, next step, gotchas); log
decisions; git commit with slice id.
