# Connect the MCP server to a client

## Claude Desktop – `claude_desktop_config.json`
```json
{
  "mcpServers": {
    "donaumarkt-warehouse": {
      "command": "python",
      "args": ["C:/path/to/Data-Warehouse-AI-Agent/src/mcp_server.py"]
    }
  }
}
```
Restart the app → the 5 tools appear → ask e.g. *"Which marketing channel has the best ROAS in Q4 2025?"*

## Cursor / VS Code
Same command in the MCP settings (`.cursor/mcp.json` or the VS Code MCP configuration).

## Test without a client
```bash
python -m pytest tests -q              # includes a check that the server exposes all tools
```
