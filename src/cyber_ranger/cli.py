"""Cyber Ranger CLI entry."""

from __future__ import annotations

import typer
from rich.console import Console

from cyber_ranger import __version__
from cyber_ranger.commands import brief, control, mcp, skills
from cyber_ranger.ui.repl import run_repl

app = typer.Typer(
    name="cyber-ranger",
    help="个人兴趣助手 CLI。无参数进入交互主界面；也可直接 start/stop/status。",
    no_args_is_help=False,
    invoke_without_command=True,
)
console = Console()

app.add_typer(brief.app, name="brief")
app.add_typer(skills.app, name="skills")
app.add_typer(mcp.app, name="mcp")

app.command("start")(control.start)
app.command("stop")(control.stop)
app.command("restart")(control.restart)
app.command("status")(control.status)


@app.callback()
def main(ctx: typer.Context) -> None:
    """无子命令时进入 Claude 风格交互控制台。"""
    if ctx.invoked_subcommand is None:
        run_repl(console)


@app.command("version")
def version() -> None:
    """打印版本号。"""
    console.print(__version__)
