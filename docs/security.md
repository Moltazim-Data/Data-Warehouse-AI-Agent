# Guardrails

| Risk | Control | Where |
|---|---|---|
| Agent changes or deletes data | read-only: SELECT/WITH only, one statement, blocked keywords; write intents refused | `warehouse.run_sql`, `agent.WRITE_INTENT` |
| Agent reads files or the network through SQL | `enable_external_access = false`, `read_*`/`copy`/`attach` blocked | `warehouse.py` |
| Personal data in answers | e-mail and first name are **pseudonymised when the data is loaded** – no SQL trick (alias, concat) can reveal them | `governance/column_policy.yml` |
| Wrong or invented numbers | semantic layer with agreed metric definitions; every number traceable to a tool call; evaluation set with independent ground-truth SQL | `semantic/metrics.yml`, `eval/` |
| Runaway loops / cost | max. 8 tool steps, max. 200 rows per query | `agent.MAX_STEPS`, policy |
| Tool errors | returned to the model as text so it can correct itself – the loop never crashes | `tools.call` |
| EU AI Act | internal analytics assistant → minimal risk; users know they use AI (AI literacy, Art. 4) | – |
