"""Skill listing commands."""

import typer
from rich.console import Console
from rich.table import Table

from cyber_ranger.paths import SKILLS_DIR
from cyber_ranger.skills.loader import list_skills

app = typer.Typer(help="管理 / 查看本地 Skill 文本。", no_args_is_help=True)
console = Console()


@app.command("list")
def skills_list() -> None:
    """列出 skills/ 下的 Markdown 文件。"""
    items = list_skills()
    if not items:
        console.print(f"[dim]暂无 Skill。目录：{SKILLS_DIR}[/dim]")
        raise typer.Exit(0)

    table = Table(title="Skills")
    table.add_column("文件")
    table.add_column("大小", justify="right")
    for path in items:
        table.add_row(path.name, f"{path.stat().st_size} B")
    console.print(table)
