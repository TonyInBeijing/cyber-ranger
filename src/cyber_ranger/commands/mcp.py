"""启动内嵌 MCP Streamable HTTP 服务。"""

from __future__ import annotations

import logging
import sys

import typer
from rich.console import Console

from cyber_ranger.mcp.config import load_settings
from cyber_ranger.mcp.http_app import endpoint_paths, serve_project
from cyber_ranger.mcp.registry import (
    known_server_names,
    load_servers,
    resolve_server_names,
)

app = typer.Typer(help="启动天气 / 搜索 / 邮件 MCP（Streamable HTTP）。", no_args_is_help=False)
console = Console()


@app.callback(invoke_without_command=True)
def mcp(
    ctx: typer.Context,
    servers: str | None = typer.Option(
        None,
        "--servers",
        "-s",
        help=f"逗号分隔的服务名。可选：{', '.join(known_server_names())}。省略则启动已配置凭据的服务。",
    ),
) -> None:
    """一个进程挂载多个 MCP 端点，例如 /weather/mcp、/search/mcp、/mail/mcp。"""
    if ctx.invoked_subcommand is not None:
        return

    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    requested = [part.strip() for part in servers.split(",")] if servers else None
    if requested is not None:
        requested = [name for name in requested if name]

    try:
        settings = load_settings()
        names = resolve_server_names(settings, requested)
        loaded = load_servers(names)
    except (ValueError, TypeError) as exc:
        console.print(f"[red]MCP 启动失败：[/red]{exc}")
        raise typer.Exit(1) from exc

    paths = ", ".join(endpoint_paths(loaded, settings))
    console.print(
        f"[green]即将启动[/green] {', '.join(sorted(loaded))} "
        f"@ {settings.mcp_host}:{settings.mcp_port} → {paths}"
    )
    serve_project(loaded, settings)
