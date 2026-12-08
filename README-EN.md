# Cyber Ranger

A **CLI-first** personal interest agent with embedded MCP tools (weather / web search / mail), migrated from `my-mcp` on the rog host.

Chinese README (source of truth): [README.md](README.md). MCP client notes: [docs/mcp-client.md](docs/mcp-client.md).

```bash
uv sync
uv run cyber-ranger                # interactive console (Claude Code–style)
uv run cyber-ranger start|stop|restart|status [module]
uv run cyber-ranger skills list
uv run cyber-ranger brief --dry-run
```
