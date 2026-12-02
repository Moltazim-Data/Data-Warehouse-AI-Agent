"""One tool registry, used by both the MCP server and the agent loop (same names, descriptions, JSON schemas)."""
import json

from warehouse import GuardrailError, Warehouse

WH = Warehouse()

TOOLS = [
    {"name": "list_metrics", "description": "List the agreed business metrics (semantic layer). Prefer metrics over writing SQL.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_metric", "description": "Compute an agreed metric, optionally split by 'month' or 'channel' and filtered by month range (YYYY-MM-01) or channel.",
     "input_schema": {"type": "object", "properties": {
         "metric": {"type": "string"}, "by": {"type": "string", "enum": ["month", "channel"]},
         "start_month": {"type": "string"}, "end_month": {"type": "string"}, "channel": {"type": "string"}},
         "required": ["metric"]}},
    {"name": "list_tables", "description": "List warehouse tables (dbt marts) with row counts.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "describe_table", "description": "Columns and types of one table.",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string"}}, "required": ["table"]}},
    {"name": "run_sql", "description": "Run ONE read-only DuckDB SELECT on the marts (max 200 rows). Use only if no metric fits.",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}, "max_rows": {"type": "integer"}},
                      "required": ["sql"]}},
]
_FUNCS = {"list_metrics": WH.list_metrics, "get_metric": WH.get_metric, "list_tables": WH.list_tables,
          "describe_table": WH.describe_table, "run_sql": WH.run_sql}


def call(name: str, args: dict) -> str:
    """Execute a tool; errors are returned to the model as text so it can correct itself."""
    if name not in _FUNCS:
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        return json.dumps(_FUNCS[name](**(args or {})), ensure_ascii=False, default=str)
    except GuardrailError as e:
        return json.dumps({"error": f"blocked by guardrail: {e}"})
    except Exception as e:  # SQL errors etc.
        return json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"})
