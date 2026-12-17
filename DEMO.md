# CatalogOps v3 — 90-second demo script

Run locally:

```bash
source .venv/bin/activate
streamlit run app.py
```

Leave the API key blank to show the deterministic fallback; add a key to show
the production provider badge. The demo works either way.

Before the clock starts: sign in as an administrator. On a fresh database,
create the first admin on the login screen, or set
`CATALOPS_BOOTSTRAP_ADMIN_EMAIL` / `CATALOPS_BOOTSTRAP_ADMIN_PASSWORD` before
starting the app. For separation-of-duties, create an operator and reviewer in
**Users**.

| Time | Screen | What to show / say |
|---|---|---|
| 0:00–0:08 | App header + **Overview** | "CatalogOps is a human-in-the-loop operations desk. Rules detect exceptions; agents explain and propose; humans decide; everything is audited." Point out the signed-in role, AI mode badge and the four workflow steps. |
| 0:08–0:20 | **Overview** → `Load demo catalog` | "9 supplier products, 9 deterministic exceptions, one case per exception. Sources are hashed and registered; reloading the same file creates no duplicates." |
| 0:20–0:30 | **Overview** → `Load demo invoices` | "The same pipeline handles invoices: 7 lines, 8 issues, including a duplicate invoice number and a total mismatch." |
| 0:30–0:45 | **Overview** → `Load demo knowledge` → open **Knowledge** → search `missing price` | "Slice 5 ships RAG: SQLite FTS5 with metadata filters and citable snippets. No vector database needed for this corpus." |
| 0:45–0:62 | **Case inbox** → select an invoice case → `Analyze with Invoice agent` | "The agent returns a diagnosis, confidence, impact, and 3–5 options. Retrieved policy snippets are shown as citations. Identical inputs are cached." Point out risk tiers on the proposals. |
| 0:62–0:75 | Same case → approve a **restricted** proposal | Edit the JSON payload, type a reason, click `Approve & apply`. "Restricted actions need explicit approval plus a reason. Code applies the action; the model never writes to the DB." Point to `IN_PROGRESS` and the audit trail. |
| 0:75–0:84 | Same case → `Generate supplier draft` | "Supplier drafts are copy/export only. The label says draft — not sent. There is no send path anywhere in the system." Show the download button. |
| 0:84–0:90 | **Metrics** | "The dashboard shows case counts, median time-to-close, approval/edit/rejection rates, fallback rate, skill hits, agent schema-valid rate, latency, cache hits, and rule precision/recall — currently 100% on the labelled demo set." Close with: "After 5 resolved cases with the same rule and action, Ops Analyst can propose a versioned skill for human approval." |

## Optional bonus (outside the 90 seconds)

- Use the **Overview** snapshot and shortcut buttons to show the workspace state
  before and after the demo.
- Open **Supplier drafts** to show the stored draft and export.
- Open **Skills** after resolving 5 cases with the same rule and action to
  propose, approve and version a skill. Then analyze and decide a later case to
  show the skill's accepted/edited/rejected feedback and health stats.
- Open **Metrics** after an execution with no API key to show the fallback
  rate, recent agent runs and schema-valid rate.

## Safety line to repeat

"Agents propose, code applies after approval, and nothing is sent or paid
automatically."
