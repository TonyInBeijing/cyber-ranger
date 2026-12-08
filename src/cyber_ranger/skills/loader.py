"""Load Skill markdown files from the repo skills/ directory."""

from pathlib import Path

from cyber_ranger.paths import SKILLS_DIR


def list_skills() -> list[Path]:
    if not SKILLS_DIR.is_dir():
        return []
    return sorted(SKILLS_DIR.glob("*.md"))


def load_skills_text(names: list[str] | None = None) -> str:
    """Concatenate enabled skill files for prompt injection."""
    files = list_skills()
    if names is not None:
        wanted = {n if n.endswith(".md") else f"{n}.md" for n in names}
        files = [p for p in files if p.name in wanted]

    parts: list[str] = []
    for path in files:
        parts.append(f"<!-- skill: {path.name} -->\n{path.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(parts)
