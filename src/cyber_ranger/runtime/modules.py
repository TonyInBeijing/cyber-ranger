"""Module registry: start/stop/status for project services."""

from __future__ import annotations

import json
import socket
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from cyber_ranger.mcp.config import load_settings
from cyber_ranger.mcp.registry import (
    has_credentials,
    known_server_names,
    resolve_server_names,
)
from cyber_ranger.paths import REPO_ROOT
from cyber_ranger.runtime.process import (
    ProcessInfo,
    python_module_command,
    read_state,
    restart_process,
    start_process,
    stop_process,
)

MCP_NAME = "mcp"
MODULE_NAMES = (MCP_NAME, "weather", "search", "mail")


class Health(str, Enum):
    RUNNING = "running"
    STOPPED = "stopped"
    DEGRADED = "degraded"
    READY = "ready"  # credentials ok, parent not required to be up
    MISSING = "missing"  # no credentials
    UNKNOWN = "unknown"


@dataclass
class ModuleStatus:
    name: str
    health: Health
    detail: str
    pid: int | None = None
    endpoint: str | None = None
    meta: dict[str, Any] | None = None


def _probe_mcp(url: str, timeout: float = 2.0) -> tuple[bool, str]:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientInfo": {"name": "cyber-ranger", "version": "0"},
                "io.modelcontextprotocol/clientCapabilities": {},
            }
        },
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": "tools/list",
    }
    settings = load_settings()
    token = settings.mcp_auth_token.strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            tools = data.get("result", {}).get("tools", [])
            names = [t.get("name", "?") for t in tools]
            return True, f"{len(names)} tools"
    except HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return False, str(exc) or exc.__class__.__name__


def _public_base(host: str, port: int) -> str:
    bind = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    return f"http://{bind}:{port}"


def mcp_status() -> ModuleStatus:
    settings = load_settings()
    info = read_state(MCP_NAME)
    base = _public_base(settings.mcp_host, settings.mcp_port)

    if info is None:
        return ModuleStatus(
            name=MCP_NAME,
            health=Health.STOPPED,
            detail="未运行",
            endpoint=base,
        )

    servers = list(info.meta.get("servers") or [])
    if len(servers) <= 1:
        paths = [settings.mcp_path]
    else:
        paths = [f"/{name}{settings.mcp_path}" for name in sorted(servers)]

    probe_url = f"{base}{paths[0]}"
    ok, msg = _probe_mcp(probe_url)
    endpoint = base if len(paths) > 1 else f"{base}{paths[0]}"
    if len(paths) > 1:
        endpoint = f"{base}  (" + ", ".join(paths) + ")"
    if ok:
        label = ", ".join(servers) if servers else "mcp"
        return ModuleStatus(
            name=MCP_NAME,
            health=Health.RUNNING,
            detail=f"{label} · healthy",
            pid=info.pid,
            endpoint=endpoint,
            meta={"servers": servers, "paths": paths},
        )
    return ModuleStatus(
        name=MCP_NAME,
        health=Health.DEGRADED,
        detail=f"进程在 (pid {info.pid})，探针失败：{msg}",
        pid=info.pid,
        endpoint=endpoint,
        meta={"servers": servers},
    )


def child_mcp_status(name: str) -> ModuleStatus:
    settings = load_settings()
    cred_ok = has_credentials(name, settings)
    parent = read_state(MCP_NAME)
    servers = (parent.meta.get("servers") if parent else None) or []

    if not cred_ok:
        return ModuleStatus(
            name=name,
            health=Health.MISSING,
            detail="未配置凭据（见 .env）",
        )

    if parent is None:
        return ModuleStatus(
            name=name,
            health=Health.READY,
            detail="凭据就绪 · 等待 mcp 进程",
        )

    if name not in servers:
        return ModuleStatus(
            name=name,
            health=Health.READY,
            detail="凭据就绪 · 本次未挂载到 mcp",
            pid=parent.pid,
        )

    base = _public_base(settings.mcp_host, settings.mcp_port)
    path = settings.mcp_path if len(servers) == 1 else f"/{name}{settings.mcp_path}"
    url = f"{base}{path}"
    ok, msg = _probe_mcp(url)
    if ok:
        return ModuleStatus(
            name=name,
            health=Health.RUNNING,
            detail=msg,
            pid=parent.pid,
            endpoint=url,
        )
    return ModuleStatus(
        name=name,
        health=Health.DEGRADED,
        detail=f"已挂载但探针失败：{msg}",
        pid=parent.pid,
        endpoint=url,
    )


def status_of(name: str | None = None) -> list[ModuleStatus]:
    if name is None or name in {"all", "*"}:
        rows = [mcp_status()]
        rows.extend(child_mcp_status(n) for n in known_server_names())
        return rows
    key = name.strip().lower()
    if key == MCP_NAME:
        return [mcp_status()]
    if key in known_server_names():
        return [child_mcp_status(key)]
    raise ValueError(f"未知模块：{name}。可选：{', '.join(MODULE_NAMES)}")


def _port_in_use(host: str, port: int) -> bool:
    bind_host = "0.0.0.0" if host in {"0.0.0.0", "::"} else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((bind_host if bind_host != "0.0.0.0" else "0.0.0.0", port))
        except OSError:
            return True
    return False


def _wait_mcp_ready(info: ProcessInfo, *, timeout: float = 8.0) -> ModuleStatus:
    deadline = time.monotonic() + timeout
    last = mcp_status()
    while time.monotonic() < deadline:
        if not info.running:
            raise RuntimeError(
                "mcp 进程已退出，请查看 .cyber-ranger/mcp.log（常见原因：端口被占用）"
            )
        last = mcp_status()
        if last.health == Health.RUNNING:
            return last
        time.sleep(0.25)
    if last.health == Health.DEGRADED:
        raise RuntimeError(f"mcp 已启动但健康检查失败：{last.detail}")
    return last


def start_mcp(servers: list[str] | None = None) -> ProcessInfo:
    settings = load_settings()
    if _port_in_use(settings.mcp_host, settings.mcp_port):
        raise RuntimeError(
            f"端口 {settings.mcp_port} 已被占用。请改 MCP_PORT，或先停掉占用进程。"
        )
    names = resolve_server_names(settings, servers)
    arg = ",".join(names)
    command = python_module_command("cyber_ranger.mcp.worker", arg)
    info = start_process(
        MCP_NAME,
        command,
        cwd=REPO_ROOT,
        meta={
            "servers": names,
            "host": settings.mcp_host,
            "port": settings.mcp_port,
        },
    )
    _wait_mcp_ready(info)
    return info


def stop_mcp() -> bool:
    return stop_process(MCP_NAME)


def restart_mcp(servers: list[str] | None = None) -> ProcessInfo:
    stop_mcp()
    time.sleep(0.35)
    return start_mcp(servers)


def start_all() -> list[str]:
    info = start_mcp()
    return [
        f"mcp pid={info.pid} servers={','.join(info.meta.get('servers', []))} "
        f"@ :{info.meta.get('port')}"
    ]


def stop_all() -> list[str]:
    stopped = stop_mcp()
    return ["mcp stopped" if stopped else "mcp already stopped"]


def restart_all() -> list[str]:
    info = restart_mcp()
    return [
        f"mcp pid={info.pid} servers={','.join(info.meta.get('servers', []))} "
        f"@ :{info.meta.get('port')}"
    ]
