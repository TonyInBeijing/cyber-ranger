"""Foreground MCP worker for the process supervisor (`python -m cyber_ranger.mcp.worker`)."""

from __future__ import annotations

import logging
import sys


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    from cyber_ranger.mcp.config import load_settings
    from cyber_ranger.mcp.http_app import serve_project
    from cyber_ranger.mcp.registry import load_servers, resolve_server_names

    requested_raw = (sys.argv[1] if len(sys.argv) > 1 else "").strip()
    requested = [p for p in requested_raw.split(",") if p] or None

    try:
        settings = load_settings()
        names = resolve_server_names(settings, requested)
        servers = load_servers(names)
    except (ValueError, TypeError) as exc:
        print(f"MCP worker 启动失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    serve_project(servers, settings)


if __name__ == "__main__":
    main()
