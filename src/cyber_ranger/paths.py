"""Project paths (repo root relative to the installed package)."""

from pathlib import Path

# src/cyber_ranger/paths.py → repo root
REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = REPO_ROOT / "skills"
OUT_DIR = REPO_ROOT / "out"
RAW_DIR = OUT_DIR / "raw"
BRIEFINGS_DIR = OUT_DIR / "briefings"
