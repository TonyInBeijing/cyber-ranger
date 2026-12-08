"""Non-interactive start / stop / restart / status."""

from __future__ import annotations

import typer
from rich.console import Console

from cyber_ranger.runtime.modules import (
    MODULE_NAMES,
    restart_all,
    start_all,
    status_of,
    stop_all,
)
from cyber_ranger.ui.render import render_status
from cyber_ranger.ui.theme import ERR, OK

console = Console()


def start() -> None:
    """拉起全部模块。"""
    try:
        for msg in start_all():
            console.print(f"[{OK}]✓[/{OK}] {msg}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[{ERR}]start failed:[/{ERR}] {exc}")
        raise typer.Exit(1) from exc
    render_status(console, status_of())


def stop() -> None:
    """终止全部模块。"""
    try:
        for msg in stop_all():
            console.print(f"[{OK}]✓[/{OK}] {msg}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[{ERR}]stop failed:[/{ERR}] {exc}")
        raise typer.Exit(1) from exc


def restart() -> None:
    """重启全部模块。"""
    try:
        for msg in restart_all():
            console.print(f"[{OK}]✓[/{OK}] {msg}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[{ERR}]restart failed:[/{ERR}] {exc}")
        raise typer.Exit(1) from exc
    render_status(console, status_of())


def status(
    module: str | None = typer.Argument(
        None,
        help=f"模块名：{', '.join(MODULE_NAMES)}。省略则显示全部。",
    ),
) -> None:
    """检查模块状态。"""
    try:
        rows = status_of(module)
    except ValueError as exc:
        console.print(f"[{ERR}]{exc}[/{ERR}]")
        raise typer.Exit(1) from exc
    render_status(console, rows)
