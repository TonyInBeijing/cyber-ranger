"""Dashboard rendering."""

from __future__ import annotations

from rich.console import Console, Group
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from cyber_ranger import __version__
from cyber_ranger.runtime.modules import Health, ModuleStatus
from cyber_ranger.ui.theme import ACCENT, BORDER, DOT, MUTED


def welcome_banner(console: Console) -> None:
    title = Text()
    title.append("Welcome to Cyber Ranger", style=f"bold {ACCENT}")
    title.append(f"  v{__version__}", style=MUTED)

    dots = Text("·" * min(56, console.width - 4), style=MUTED)
    hint = Text()
    hint.append("  personal interest agent", style=MUTED)
    hint.append("  ·  ", style=MUTED)
    hint.append("MCP · Skills · Brief", style=MUTED)

    console.print()
    console.print(Padding(Group(title, dots, hint), (0, 1)))
    console.print()


def status_table(rows: list[ModuleStatus], *, title: str = "Modules") -> Table:
    table = Table(
        title=title,
        title_style=f"bold {ACCENT}",
        show_header=True,
        header_style=MUTED,
        box=None,
        pad_edge=False,
        expand=False,
        padding=(0, 2, 0, 0),
    )
    table.add_column("", width=2, justify="center")
    table.add_column("module", style="bold", min_width=10)
    table.add_column("state", min_width=10)
    table.add_column("detail", overflow="fold")

    for row in rows:
        health = row.health.value if isinstance(row.health, Health) else str(row.health)
        dot = DOT.get(health, DOT["unknown"])
        state = Text(health, style=MUTED)
        detail = row.detail
        if row.pid:
            detail = f"{detail}  pid {row.pid}"
        if row.endpoint and row.name == "mcp":
            detail = f"{detail}\n{row.endpoint}"
        table.add_row(Text.from_markup(dot), row.name, state, detail)
    return table


def render_status(console: Console, rows: list[ModuleStatus]) -> None:
    console.print(Padding(status_table(rows), (0, 1)))
    console.print()


def help_panel() -> Panel:
    body = Text()
    lines = [
        ("<自然语言>", "直接提问，例如：北京明天天气如何"),
        ("start / up", "拉起全部模块（当前为 MCP）"),
        ("stop / down", "终止全部模块"),
        ("restart", "重启全部模块"),
        ("status [name]", "查看状态：mcp / weather / search / mail"),
        ("model / llm", "显示当前 LLM（Strata / DeepSeek）"),
        ("log [name]", "打印最近日志（默认 mcp）"),
        ("brief", "跑一轮晨报骨架"),
        ("skills", "列出 Skill"),
        ("clear", "清屏并重绘看板"),
        ("help", "显示本帮助"),
        ("quit / exit", "离开交互界面"),
    ]
    for cmd, desc in lines:
        body.append(f"  {cmd:<16}", style=ACCENT)
        body.append(f"{desc}\n", style=MUTED)
    return Panel(
        body,
        title=f"[{ACCENT}]commands[/{ACCENT}]",
        border_style=BORDER,
        padding=(0, 1),
    )


def footer_hints(console: Console) -> None:
    text = Text(justify="left")
    text.append("  ❯ ", style=ACCENT)
    text.append("ask anything", style=MUTED)
    text.append("  ·  ", style=MUTED)
    text.append("status", style=ACCENT)
    text.append("  help  quit", style=MUTED)
    console.print(text)
    console.print()
