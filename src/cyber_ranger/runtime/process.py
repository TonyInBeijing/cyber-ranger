"""PID-file based process supervisor for a single named service."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cyber_ranger.runtime.paths import log_path, pid_path, state_path


@dataclass
class ProcessInfo:
    name: str
    pid: int
    started_at: str
    command: list[str]
    meta: dict[str, Any]

    @property
    def running(self) -> bool:
        return pid_alive(self.pid)


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_state(name: str) -> ProcessInfo | None:
    path = state_path(name)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        info = ProcessInfo(
            name=data["name"],
            pid=int(data["pid"]),
            started_at=data.get("started_at", ""),
            command=list(data.get("command", [])),
            meta=dict(data.get("meta", {})),
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None
    if not info.running:
        return None
    return info


def write_state(info: ProcessInfo) -> None:
    state_path(info.name).write_text(
        json.dumps(asdict(info), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    pid_path(info.name).write_text(f"{info.pid}\n", encoding="utf-8")


def clear_state(name: str) -> None:
    for path in (state_path(name), pid_path(name)):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def start_process(
    name: str,
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    meta: dict[str, Any] | None = None,
) -> ProcessInfo:
    existing = read_state(name)
    if existing and existing.running:
        raise RuntimeError(f"{name} 已在运行 (pid {existing.pid})")

    log_file = log_path(name)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handle = log_file.open("a", encoding="utf-8")
    handle.write(f"\n--- start {datetime.now(timezone.utc).isoformat()} ---\n")
    handle.flush()

    popen_env = os.environ.copy()
    if env:
        popen_env.update(env)

    proc = subprocess.Popen(
        command,
        cwd=str(cwd) if cwd else None,
        env=popen_env,
        stdout=handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    handle.close()

    info = ProcessInfo(
        name=name,
        pid=proc.pid,
        started_at=datetime.now(timezone.utc).isoformat(),
        command=command,
        meta=meta or {},
    )
    write_state(info)
    return info


def stop_process(name: str, *, timeout: float = 8.0) -> bool:
    """Stop a managed process. Returns True if it was running."""
    info = read_state(name)
    pid: int | None = info.pid if info else None
    if pid is None:
        raw = pid_path(name)
        if raw.is_file():
            try:
                pid = int(raw.read_text(encoding="utf-8").strip())
            except ValueError:
                pid = None
    if pid is None or not pid_alive(pid):
        clear_state(name)
        return False

    try:
        os.killpg(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            clear_state(name)
            return False

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            clear_state(name)
            return True
        time.sleep(0.15)

    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    clear_state(name)
    return True


def restart_process(
    name: str,
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    meta: dict[str, Any] | None = None,
) -> ProcessInfo:
    stop_process(name)
    time.sleep(0.3)
    return start_process(name, command, cwd=cwd, env=env, meta=meta)


def python_module_command(*module_args: str) -> list[str]:
    """Build `python -m …` using the active interpreter (works under uv)."""
    return [sys.executable, "-m", *module_args]
