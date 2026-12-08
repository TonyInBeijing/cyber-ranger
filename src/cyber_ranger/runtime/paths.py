"""Runtime state directory under the repo (or CYBER_RANGER_HOME)."""

from __future__ import annotations

import os
from pathlib import Path

from cyber_ranger.paths import REPO_ROOT


def runtime_dir() -> Path:
    override = os.environ.get("CYBER_RANGER_HOME")
    if override:
        path = Path(override).expanduser()
    else:
        path = REPO_ROOT / ".cyber-ranger"
    path.mkdir(parents=True, exist_ok=True)
    return path


def pid_path(name: str) -> Path:
    return runtime_dir() / f"{name}.pid"


def log_path(name: str) -> Path:
    return runtime_dir() / f"{name}.log"


def state_path(name: str) -> Path:
    return runtime_dir() / f"{name}.json"
