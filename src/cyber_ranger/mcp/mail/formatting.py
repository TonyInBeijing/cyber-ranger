"""把 Resend 响应整理成供 Agent 阅读的结构化结果。"""

from __future__ import annotations

from typing import Any

from cyber_ranger.mcp.mail.errors import ResendError
from cyber_ranger.mcp.mail.models import SendEmailResult


def send_email_result(
    payload: dict[str, Any],
    *,
    from_address: str,
    to: list[str],
    subject: str,
) -> SendEmailResult:
    email_id = str(payload.get("id") or "").strip()
    if not email_id:
        raise ResendError("Resend 未返回邮件 ID。")
    recipients = "、".join(to)
    summary = f"邮件已提交发送（id={email_id}）：「{subject}」→ {recipients}。"
    return SendEmailResult(
        id=email_id,
        from_address=from_address,
        to=to,
        subject=subject,
        summary=summary,
    )
