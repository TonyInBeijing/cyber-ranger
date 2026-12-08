"""Interactive control plane — Claude Code–like prompt loop."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from rich.console import Console

from cyber_ranger.agent.chat import ChatSession
from cyber_ranger.jobs.brief import run_brief
from cyber_ranger.llm.provider import ActiveLLM, resolve_llm
from cyber_ranger.runtime.modules import (
    restart_all,
    start_all,
    status_of,
    stop_all,
)
from cyber_ranger.runtime.paths import log_path
from cyber_ranger.runtime.process import read_state
from cyber_ranger.skills.loader import list_skills
from cyber_ranger.ui.render import (
    footer_hints,
    help_panel,
    render_status,
    welcome_banner,
)
from cyber_ranger.ui.theme import ACCENT, ERR, MUTED, OK, WARN

CONTROL_COMMANDS = {
    "q",
    "quit",
    "exit",
    "bye",
    "help",
    "h",
    "?",
    "clear",
    "cls",
    "c",
    "status",
    "st",
    "s",
    "start",
    "up",
    "run",
    "stop",
    "down",
    "kill",
    "restart",
    "reboot",
    "reload",
    "log",
    "logs",
    "tail",
    "brief",
    "skills",
    "model",
    "llm",
}


def _clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _show_board(console: Console, llm: ActiveLLM | None = None) -> None:
    welcome_banner(console)
    if llm is not None:
        console.print(f"  [{ACCENT}]LLM[/{ACCENT}]  [{MUTED}]{llm.note}[/{MUTED}]\n")
    try:
        rows = status_of()
    except Exception as exc:  # noqa: BLE001 — surface config errors in UI
        console.print(f"  [{ERR}]status error:[/{ERR}] {exc}\n")
        return
    render_status(console, rows)
    footer_hints(console)


def _print_log(console: Console, name: str = "mcp", lines: int = 40) -> None:
    path = log_path(name)
    if not path.is_file():
        console.print(f"  [{MUTED}]no log yet:[/{MUTED}] {path}\n")
        return
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    tail = content[-lines:]
    console.print(f"  [{ACCENT}]─ {path.name} (last {len(tail)} lines) ─[/{ACCENT}]")
    for line in tail:
        console.print(f"  [{MUTED}]{line}[/{MUTED}]")
    console.print()


def _bootstrap(console: Console) -> tuple[ActiveLLM, ChatSession]:
    console.print(f"  [{MUTED}]starting modules…[/{MUTED}]")
    if read_state("mcp") is None:
        try:
            for msg in start_all():
                console.print(f"  [{OK}]✓[/{OK}] {msg}")
        except Exception as exc:  # noqa: BLE001
            console.print(f"  [{WARN}]modules:[/{WARN}] {exc}")
    else:
        console.print(f"  [{OK}]✓[/{OK}] mcp already running")

    console.print(f"  [{MUTED}]checking LLM (Strata → DeepSeek)…[/{MUTED}]")
    try:
        llm = resolve_llm()
    except Exception as exc:  # noqa: BLE001
        console.print(f"  [{ERR}]LLM unavailable:[/{ERR}] {exc}\n")
        raise

    if llm.name != "strata":
        console.print(f"  [{WARN}]![/{WARN}] {llm.note}")
    else:
        console.print(f"  [{OK}]✓[/{OK}] {llm.note}")

    holder: dict[str, ActiveLLM] = {"llm": llm}

    def _on_switch(next_llm: ActiveLLM) -> None:
        holder["llm"] = next_llm
        console.print(f"  [{WARN}]![/{WARN}] {next_llm.note}")

    session = ChatSession(
        llm,
        on_status=lambda text: console.print(f"  [{MUTED}]{text}[/{MUTED}]"),
        on_provider_switch=_on_switch,
    )
    # stash holder on session for dispatch to read current llm
    session._llm_holder = holder  # type: ignore[attr-defined]
    return llm, session


def _chat(console: Console, session: ChatSession, text: str) -> None:
    try:
        answer = session.ask(text)
    except Exception as exc:  # noqa: BLE001
        console.print(f"  [{ERR}]chat failed:[/{ERR}] {exc}\n")
        return
    console.print()
    console.print(f"  [{ACCENT}]Ranger[/{ACCENT}]  {answer}\n")


def _current_llm(session: ChatSession, fallback: ActiveLLM) -> ActiveLLM:
    holder = getattr(session, "_llm_holder", None)
    if isinstance(holder, dict) and "llm" in holder:
        return holder["llm"]
    return session.llm


def _dispatch(
    console: Console,
    raw: str,
    *,
    llm: ActiveLLM,
    session: ChatSession,
) -> bool:
    """Handle one command. Return False to exit the REPL."""
    line = raw.strip()
    if not line:
        return True

    # slash commands like Claude
    if line.startswith("/"):
        line = line[1:].strip()
        if not line:
            return True

    parts = line.split()
    cmd = parts[0].lower()
    args = parts[1:]

    # natural language → chat (unless first token is a control command)
    if cmd not in CONTROL_COMMANDS:
        _chat(console, session, raw.strip())
        return True

    if cmd in {"q", "quit", "exit", "bye"}:
        console.print(f"  [{MUTED}]bye[/{MUTED}]\n")
        return False

    if cmd in {"help", "h", "?"}:
        console.print(help_panel())
        console.print()
        return True

    if cmd in {"clear", "cls", "c"}:
        _clear()
        _show_board(console, _current_llm(session, llm))
        return True

    if cmd in {"model", "llm"}:
        console.print(f"  [{ACCENT}]LLM[/{ACCENT}]  {_current_llm(session, llm).note}\n")
        return True

    if cmd in {"status", "st", "s"}:
        name = args[0] if args else None
        try:
            rows = status_of(name)
        except ValueError as exc:
            console.print(f"  [{ERR}]{exc}[/{ERR}]\n")
            return True
        render_status(console, rows)
        return True

    if cmd in {"start", "up", "run"}:
        try:
            messages = start_all()
        except Exception as exc:  # noqa: BLE001
            console.print(f"  [{ERR}]start failed:[/{ERR}] {exc}\n")
            return True
        for msg in messages:
            console.print(f"  [{OK}]✓[/{OK}] {msg}")
        console.print()
        render_status(console, status_of())
        return True

    if cmd in {"stop", "down", "kill"}:
        try:
            messages = stop_all()
        except Exception as exc:  # noqa: BLE001
            console.print(f"  [{ERR}]stop failed:[/{ERR}] {exc}\n")
            return True
        for msg in messages:
            console.print(f"  [{OK}]✓[/{OK}] {msg}")
        console.print()
        render_status(console, status_of())
        return True

    if cmd in {"restart", "reboot", "reload"}:
        try:
            messages = restart_all()
        except Exception as exc:  # noqa: BLE001
            console.print(f"  [{ERR}]restart failed:[/{ERR}] {exc}\n")
            return True
        for msg in messages:
            console.print(f"  [{OK}]✓[/{OK}] {msg}")
        console.print()
        render_status(console, status_of())
        return True

    if cmd in {"log", "logs", "tail"}:
        _print_log(console, args[0] if args else "mcp")
        return True

    if cmd == "brief":
        path: Path = run_brief(target_date=date.today(), dry_run=False)
        console.print(f"  [{OK}]✓[/{OK}] wrote {path}\n")
        return True

    if cmd == "skills":
        items = list_skills()
        if not items:
            console.print(f"  [{MUTED}]no skills[/{MUTED}]\n")
            return True
        for path in items:
            console.print(f"  [{ACCENT}]·[/{ACCENT}] {path.name}")
        console.print()
        return True

    console.print(f"  [{ERR}]unknown:[/{ERR}] {cmd}  ·  try [bold]help[/bold]\n")
    return True


def run_repl(console: Console | None = None) -> None:
    console = console or Console()
    _clear()
    try:
        llm, session = _bootstrap(console)
    except Exception:
        console.print(f"  [{MUTED}]仍可使用 status/start/stop；修好 LLM 后重启即可对话。[/{MUTED}]\n")
        llm = ActiveLLM(
            name="none",
            base_url="",
            api_key="",
            model="",
            native_tools=False,
            note="unavailable",
        )
        session = ChatSession(llm)

    console.print()
    _show_board(console, None if llm.name == "none" else llm)

    while True:
        try:
            raw = console.input(f"[{ACCENT}]❯[/{ACCENT}] ")
        except (EOFError, KeyboardInterrupt):
            console.print(f"\n  [{MUTED}]bye[/{MUTED}]\n")
            break
        if llm.name == "none" and raw.strip() and raw.strip().split()[0].lower() not in CONTROL_COMMANDS:
            console.print(f"  [{ERR}]LLM 未就绪，无法对话。请检查 Strata / DeepSeek 配置。[/{ERR}]\n")
            continue
        if not _dispatch(console, raw, llm=llm, session=session):
            break
