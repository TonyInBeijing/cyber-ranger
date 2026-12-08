"""Morning briefing pipeline (P0 skeleton)."""

from datetime import date
from pathlib import Path

from cyber_ranger.paths import BRIEFINGS_DIR, RAW_DIR
from cyber_ranger.skills.loader import load_skills_text


def run_brief(*, target_date: date, dry_run: bool = False) -> Path:
    """
    P0 骨架：写入占位简报。

    后续步骤（按 README）：
    1. 调天气 / GitHub 工具，结果落 RAW_DIR
    2. 注入 skills 文本
    3. 调模型按 briefing-format 生成成品
    """
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    out_path = BRIEFINGS_DIR / f"{target_date.isoformat()}.md"
    if dry_run:
        return out_path

    skills_blob = load_skills_text(["persona", "briefing-format"])
    body = "\n".join(
        [
            f"# Cyber Ranger 晨报 · {target_date.isoformat()}",
            "",
            "> 骨架输出：尚未接入天气 / GitHub / 模型。用 `cyber-ranger brief --dry-run` 可预览路径。",
            "",
            "## 已加载 Skill",
            "",
            skills_blob or "_（未找到 persona / briefing-format）_",
            "",
        ]
    )
    out_path.write_text(body, encoding="utf-8")
    return out_path
