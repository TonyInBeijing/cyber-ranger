"""注册并按需加载 MCP 服务。"""

from __future__ import annotations

import importlib

from mcp.server.mcpserver import MCPServer

from cyber_ranger.mcp.config import (
    Settings,
    require_qweather,
    require_resend,
    require_tavily,
)

# 名称 → (模块, MCPServer 属性名)
SERVERS: dict[str, tuple[str, str]] = {
    "mail": ("cyber_ranger.mcp.mail.server", "mcp"),
    "search": ("cyber_ranger.mcp.search.server", "mcp"),
    "weather": ("cyber_ranger.mcp.weather.server", "mcp"),
}

_CREDENTIAL_CHECKS = {
    "mail": require_resend,
    "search": require_tavily,
    "weather": require_qweather,
}


def _load_server(module_name: str, attr: str) -> MCPServer:
    module = importlib.import_module(module_name)
    server = getattr(module, attr)
    if not isinstance(server, MCPServer):
        raise TypeError(f"{module_name}.{attr} 不是 MCPServer")
    return server


def known_server_names() -> list[str]:
    return sorted(SERVERS)


def has_credentials(name: str, settings: Settings) -> bool:
    check = _CREDENTIAL_CHECKS.get(name)
    if check is None:
        return True
    try:
        check(settings)
        return True
    except ValueError:
        return False


def load_servers(names: list[str]) -> dict[str, MCPServer]:
    unknown = [n for n in names if n not in SERVERS]
    if unknown:
        raise ValueError(
            f"未知 MCP 服务：{', '.join(unknown)}。可选：{', '.join(known_server_names())}"
        )
    return {name: _load_server(*SERVERS[name]) for name in names}


def require_credentials(names: list[str], settings: Settings) -> None:
    for name in names:
        check = _CREDENTIAL_CHECKS.get(name)
        if check is not None:
            check(settings)


def resolve_server_names(settings: Settings, requested: list[str] | None) -> list[str]:
    """显式指定则严格校验凭据；未指定则只启动已配置凭据的服务。"""
    if requested:
        unknown = [n for n in requested if n not in SERVERS]
        if unknown:
            raise ValueError(
                f"未知 MCP 服务：{', '.join(unknown)}。可选：{', '.join(known_server_names())}"
            )
        require_credentials(requested, settings)
        return requested

    available = [name for name in known_server_names() if has_credentials(name, settings)]
    if not available:
        raise ValueError(
            "没有任何已配置凭据的 MCP 服务。请在 .env 中配置 "
            "QWEATHER_* / TAVILY_API_KEY / RESEND_API_KEY，或用 --servers 显式指定。"
        )
    return available
