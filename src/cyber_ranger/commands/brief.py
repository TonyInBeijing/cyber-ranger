"""Morning briefing commands."""

from datetime import date
from pathlib import Path

import typer
from rich.console import Console

from cyber_ranger.jobs.brief import run_brief
from cyber_ranger.paths import BRIEFINGS_DIR

app = typer.Typer(help="晨报管线：拉取资讯并按 Skill 生成简报。", no_args_is_help=False)
console = Console()


@app.callback(invoke_without_command=True)
def brief(
    ctx: typer.Context,
    day: str | None = typer.Option(
        None,
        "--date",
        "-d",
        help="简报日期 YYYY-MM-DD，默认今天。",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="只打印将要执行的步骤，不调外部 API / 模型。",
    ),
) -> None:
    """生成指定日期的晨报（默认今天）。"""
    if ctx.invoked_subcommand is not None:
        return

    target = date.fromisoformat(day) if day else date.today()
    out_path: Path = run_brief(target_date=target, dry_run=dry_run)
    if dry_run:
        console.print(f"[yellow]dry-run[/yellow] 目标产物: {BRIEFINGS_DIR / f'{target.isoformat()}.md'}")
    else:
        console.print(f"[green]已写入[/green] {out_path}")
