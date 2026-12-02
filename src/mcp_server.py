"""MCP server: exposes the warehouse tools to any MCP client (Claude Desktop, Cursor, VS Code, n8n ...).
Run:  python src/mcp_server.py          (stdio transport)
Works with the MCP Python SDK 1.x (FastMCP) and 2.x (MCPServer)."""
import json

import tools

try:                                           # MCP SDK 2.x
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:                            # MCP SDK 1.x
    from mcp.server.fastmcp import FastMCP as Server

mcp = Server("donaumarkt-warehouse", instructions="Read-only analytics on the Donaumarkt dbt marts. "
             "Use list_metrics/get_metric for business KPIs; run_sql only when no metric fits. PII is pseudonymised.")


@mcp.tool()
def list_metrics() -> str:
    """List the agreed business metrics (semantic layer)."""
    return tools.call("list_metrics", {})


@mcp.tool()
def get_metric(metric: str, by: str | None = None, start_month: str | None = None, end_month: str | None = None,
               channel: str | None = None) -> str:
    """Compute a metric, optionally by 'month' or 'channel', filtered by month range (YYYY-MM-01) or channel."""
    args = {k: v for k, v in dict(metric=metric, by=by, start_month=start_month, end_month=end_month, channel=channel).items() if v}
    return tools.call("get_metric", args)


@mcp.tool()
def list_tables() -> str:
    """List the warehouse tables with row counts."""
    return tools.call("list_tables", {})


@mcp.tool()
def describe_table(table: str) -> str:
    """Columns and types of one table."""
    return tools.call("describe_table", {"table": table})


@mcp.tool()
def run_sql(sql: str, max_rows: int = 50) -> str:
    """Run one read-only SELECT (DuckDB SQL) on the marts."""
    return tools.call("run_sql", {"sql": sql, "max_rows": max_rows})


if __name__ == "__main__":
    mcp.run()
