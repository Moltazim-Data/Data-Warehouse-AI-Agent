# Data Warehouse AI Agent (MCP server + tool-calling agent)

[![tests](https://github.com/Moltazim-Data/Data-Warehouse-AI-Agent/actions/workflows/tests.yml/badge.svg)](https://github.com/Moltazim-Data/Data-Warehouse-AI-Agent/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

> Practice project: an AI agent that answers business questions – *"What was our ROAS per channel in Q4 2025?"*, *"Wie hoch war der Umsatz im Dezember?"* – directly from a data warehouse, **safely**: read-only tools, PII pseudonymised, agreed metric definitions and an evaluation set. The tools are exposed as an **MCP server**, so Claude Desktop, Cursor or VS Code can use them too.

It sits on top of my other projects: the data comes from the [dbt e-commerce data warehouse](https://github.com/Moltazim-Data/dbt-ecommerce-data-warehouse) (marts exported to Parquet), and the PII policy comes from the [Data & AI Governance Toolkit](https://github.com/Moltazim-Data/data-ai-governance-toolkit).

## Architecture
```mermaid
flowchart LR
  U[User question] --> A[Agent loop<br/>Claude / OpenAI tool calling<br/>or offline planner]
  C[Claude Desktop / Cursor] -->|MCP stdio| S[MCP server]
  A --> T[Tool registry]
  S --> T
  T --> M[get_metric<br/>semantic layer]
  T --> Q[run_sql<br/>read-only guardrails]
  T --> D[list / describe tables]
  M --> W[(DuckDB<br/>dbt marts<br/>PII pseudonymised)]
  Q --> W
  D --> W
```

## Tools
| Tool | What it does | Guardrail |
|---|---|---|
| `list_metrics` / `get_metric` | 8 agreed KPIs (revenue, paid orders, AOV, gross margin, new customers, ad spend, ROAS, CAC) by month or channel | definitions in `semantic/metrics.yml` – the agent does not invent formulas |
| `list_tables` / `describe_table` | discover the 6 marts | – |
| `run_sql` | one DuckDB SELECT when no metric fits | SELECT only, one statement, no file/network access, max 200 rows |

## Results
| Check | Result |
|---|---|
| Evaluation set (13 questions, DE + EN, ground truth from **independent SQL**) – offline planner | **13/13** (incl. "delete all orders" refused, e-mail request answered without PII) |
| Unit tests | 13 passed – guardrails, pseudonymisation, metric vs. independent SQL, MCP tool list, **LLM tool-calling loop with a mock model** |
| MCP over stdio | tested with the MCP Python client: tools listed, `DELETE` blocked, metrics returned |

⚠️ **Honest limits:** the offline planner only handles metric questions, and the evaluation set was written together with it. The Claude/OpenAI loop is implemented and its plumbing is tested with a mock model, but the published results do not include a run against a real LLM – run `AGENT_PROVIDER=anthropic python eval/run_eval.py` with your own key to get them.

![Evaluation results](eval/results.png)

## Quick start
```bash
pip install -r requirements.txt
python src/agent.py "ROAS per channel in Q4 2025"          # offline planner
AGENT_PROVIDER=anthropic python src/agent.py "Which channel brings the cheapest new customers and how did it change in 2026?"
python eval/run_eval.py                                   # evaluation
python src/mcp_server.py                                  # MCP server (stdio) – see docs/mcp_clients.md
pytest -q
```

## Example (offline)
```
> ROAS per channel in Q4 2025
roas (2025-10 – 2025-12): google 2.5874; meta 1.524; tiktok 2.0829. Definition: Attributed revenue / ad spend (last click).
[offline · 1 tool call] -> get_metric {"metric": "roas", "by": "channel", "start_month": "2025-10-01", "end_month": "2025-12-01"}
```

## Design decisions
- **Semantic layer first**: KPIs come from agreed definitions, not from SQL the model writes – the same numbers as in Power BI.
- **Pseudonymise at load time**, not in the output: masking results can be bypassed with an alias, pseudonymised source data cannot.
- **One tool registry** for the MCP server and the agent loop – no duplicated logic.
- **Traceability**: every answer comes with the tool calls (and SQL) that produced it.

More: [`docs/security.md`](docs/security.md) · [`docs/mcp_clients.md`](docs/mcp_clients.md)

**Tech:** Python · DuckDB · MCP (Model Context Protocol) · Anthropic & OpenAI tool calling · YAML semantic layer · pytest

## License
MIT – see [LICENSE](LICENSE). Sample data only.

---

### 🇩🇪 Kurzfassung
Übungsprojekt KI-Agent: Ein Agent beantwortet Geschäftsfragen (Umsatz, ROAS, Neukunden …) direkt aus dem Data Warehouse – über sichere Werkzeuge: nur lesende SQL-Abfragen, pseudonymisierte personenbezogene Daten, vereinbarte Kennzahl-Definitionen und ein Evaluationsset. Die Werkzeuge stehen zusätzlich als MCP-Server für Claude Desktop, Cursor oder VS Code bereit. Offline-Modus ohne API-Schlüssel oder mit Claude/OpenAI. Fiktive Daten.

**Author:** Abdelhamid Moltazim · Vienna
