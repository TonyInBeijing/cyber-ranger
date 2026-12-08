"""按 MCP 2026-07-28 提供 Streamable HTTP 端点。

每个 JSON-RPC 请求是一次独立的 POST，服务端不维护协议会话，也不提供 GET 流。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections.abc import Iterable

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from cyber_ranger.mcp.config import Settings, split_csv

logger = logging.getLogger(__name__)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
LOCAL_ORIGINS = (
    "http://127.0.0.1:*",
    "http://localhost:*",
    "http://[::1]:*",
    "https://127.0.0.1:*",
    "https://localhost:*",
    "https://[::1]:*",
)
LOCAL_HOSTS = ("127.0.0.1:*", "localhost:*", "[::1]:*")


def origin_allowlist(settings: Settings) -> list[str]:
    return [*LOCAL_ORIGINS, *split_csv(settings.mcp_allowed_origins)]


def transport_security_for(settings: Settings) -> TransportSecuritySettings | None:
    """非回环且配置了 Host 允许列表时，启用 SDK 的 DNS rebinding 检查。

    只监听本机时把检查交给 SDK：它会自动限制 Host 和 Origin。
    监听所有网卡但没有 Host 允许列表时，Host 不限制，Origin 仍由外层中间件检查。
    """
    extra_hosts = split_csv(settings.mcp_allowed_hosts)
    if settings.mcp_host in LOOPBACK_HOSTS and not extra_hosts:
        return None
    if not extra_hosts:
        return None
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[*LOCAL_HOSTS, *extra_hosts],
        allowed_origins=origin_allowlist(settings),
    )


def header_value(scope: Scope, name: str) -> str:
    target = name.lower().encode("latin-1")
    for key, value in scope.get("headers", []):
        if key.lower() == target:
            return value.decode("latin-1")
    return ""


def pattern_match(value: str, patterns: Iterable[str]) -> bool:
    for pattern in patterns:
        if value == pattern:
            return True
        if pattern.endswith(":*"):
            base = pattern[:-2]
            if value == base or value.startswith(base + ":"):
                return True
    return False


def _token_matches(provided: str, expected: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(provided.encode()).digest(),
        hashlib.sha256(expected.encode()).digest(),
    )


async def _jsonrpc_error(scope: Scope, receive: Receive, send: Send, status: int, message: str) -> None:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": message}},
        ensure_ascii=False,
    ).encode()
    await Response(content=body, status_code=status, media_type="application/json")(scope, receive, send)


class OriginGuard:
    """浏览器请求若带了 Origin，必须落在允许列表里，否则返回 403。

    规范要求校验 Origin 以阻止 DNS rebinding。普通 MCP 客户端不发送 Origin，这类请求放行。
    """

    def __init__(self, app: ASGIApp, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed_origins = tuple(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        origin = header_value(scope, "origin")
        if origin and not pattern_match(origin, self.allowed_origins):
            await _jsonrpc_error(scope, receive, send, 403, "Origin 不被允许")
            return
        await self.app(scope, receive, send)


class BearerAuth:
    """用共享密钥保护端点。客户端在 Authorization 里携带 Bearer token。"""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        provided = _bearer(header_value(scope, "authorization"))
        if provided is None or not _token_matches(provided, self._token):
            response = Response(
                content=json.dumps(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "未授权"}},
                    ensure_ascii=False,
                ).encode(),
                status_code=401,
                media_type="application/json",
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _bearer(header: str) -> str | None:
    scheme, _, rest = header.partition(" ")
    token = rest.strip()
    if scheme.lower() != "bearer" or not token:
        return None
    return token


def _streamable_app(server: MCPServer, settings: Settings, path: str) -> ASGIApp:
    return server.streamable_http_app(
        streamable_http_path=path,
        stateless_http=True,
        transport_security=transport_security_for(settings),
        host=settings.mcp_host,
    )


def _wrap_security(app: ASGIApp, settings: Settings) -> ASGIApp:
    app = OriginGuard(app, origin_allowlist(settings))
    token = settings.mcp_auth_token.strip()
    if token:
        app = BearerAuth(app, token)
    return app


def build_http_app(server: MCPServer, settings: Settings) -> ASGIApp:
    """组装单个 MCP 的 2026-07-28 Streamable HTTP 应用。

    `stateless_http` 只影响仍走 initialize 握手的旧客户端，让它们也不必粘住会话。
    带 `MCP-Protocol-Version: 2026-07-28` 的请求由 SDK 直接走无会话的单次 POST。
    """
    return _wrap_security(_streamable_app(server, settings, settings.mcp_path), settings)


def build_project_app(servers: dict[str, MCPServer], settings: Settings) -> ASGIApp:
    """把已注册的 MCP 服务挂到同一个 HTTP 进程。

    只有一个服务时，端点就是 `MCP_PATH`（默认 `/mcp`）。
    多个服务时，各自挂在 `/{name}{MCP_PATH}`，例如 `/weather/mcp`。
    Starlette 不会自动进入挂载子应用的 lifespan，所以这里手动合并，
    否则 Streamable HTTP 的 session manager 不会启动。
    """
    if not servers:
        raise ValueError("没有可启动的 MCP 服务")
    if len(servers) == 1:
        return build_http_app(next(iter(servers.values())), settings)

    from contextlib import AsyncExitStack, asynccontextmanager

    from starlette.applications import Starlette
    from starlette.routing import Mount

    children = {
        name: _streamable_app(server, settings, settings.mcp_path)
        for name, server in sorted(servers.items())
    }

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        async with AsyncExitStack() as stack:
            for child in children.values():
                await stack.enter_async_context(child.router.lifespan_context(child))
            yield

    routes = [Mount(f"/{name}", app=child) for name, child in children.items()]
    return _wrap_security(Starlette(routes=routes, lifespan=lifespan), settings)


def endpoint_paths(servers: dict[str, MCPServer], settings: Settings) -> list[str]:
    if len(servers) == 1:
        return [settings.mcp_path]
    return [f"/{name}{settings.mcp_path}" for name in sorted(servers)]


def serve_http(server: MCPServer, settings: Settings, *, label: str = "MCP") -> None:
    serve_project({label: server}, settings)


def serve_project(servers: dict[str, MCPServer], settings: Settings) -> None:
    import uvicorn

    app = build_project_app(servers, settings)
    if settings.mcp_host not in LOOPBACK_HOSTS and not settings.mcp_auth_token.strip():
        logger.warning(
            "监听地址是 %s，且未设置 MCP_AUTH_TOKEN。能访问该端口的客户端都可以调用 MCP 工具。",
            settings.mcp_host,
        )
    paths = ", ".join(endpoint_paths(servers, settings))
    logger.info(
        "MCP Streamable HTTP 已监听 %s:%s，端点 %s（协议 2026-07-28），服务：%s",
        settings.mcp_host,
        settings.mcp_port,
        paths,
        ", ".join(sorted(servers)),
    )
    uvicorn.run(app, host=settings.mcp_host, port=settings.mcp_port, log_level="info")
