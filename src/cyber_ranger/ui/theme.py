"""Visual tokens — warm accent like Claude Code, muted secondary text."""

from __future__ import annotations

# Claude-ish coral / warm accent
ACCENT = "#D97757"
ACCENT_DIM = "#B86A4F"
MUTED = "grey54"
OK = "#3DDC97"
WARN = "#E6B450"
ERR = "#F07178"
BORDER = "grey37"

DOT = {
    "running": f"[{OK}]●[/{OK}]",
    "ready": f"[{WARN}]◐[/{WARN}]",
    "degraded": f"[{WARN}]●[/{WARN}]",
    "stopped": f"[{MUTED}]○[/{MUTED}]",
    "missing": f"[{ERR}]○[/{ERR}]",
    "unknown": f"[{MUTED}]?[/{MUTED}]",
}
