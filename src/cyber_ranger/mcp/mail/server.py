"""邮件发送 MCP 服务入口。Streamable HTTP（协议 2026-07-28）。"""

from __future__ import annotations

import logging
import sys
from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field
from mcp.server.mcpserver.exceptions import ToolError

from cyber_ranger.mcp.config import load_settings, require_resend
from cyber_ranger.mcp.http_app import serve_http
from cyber_ranger.mcp.mail.client import RESEND_ONBOARDING_FROM, ResendClient
from cyber_ranger.mcp.mail.errors import ResendError
from cyber_ranger.mcp.mail.formatting import send_email_result
from cyber_ranger.mcp.mail.models import SendEmailResult

_ADDRESS_POLICY = (
    "收件人和发件人只在用户明确说出邮箱时才传入，并以用户给出的地址为准，不要改成默认值。"
    "用户没有指定收件人时，不要追问、不要猜测，调用 send_email 时省略 to，"
    "服务端使用 .env 中的 RESEND_DEFAULT_TO。"
    "用户没有指定发件人时，不要追问、不要猜测，调用 send_email 时省略 from_address，"
    f"服务端使用 Resend 默认发件人 {RESEND_ONBOARDING_FROM}"
    "（若 .env 配置了 RESEND_DEFAULT_FROM，则改用该地址）。"
)

mcp = MCPServer(
    "mail",
    title="邮件发送",
    description=(
        "通过 Resend 发送电子邮件。"
        "用户未指定收件人时使用 RESEND_DEFAULT_TO，未指定发件人时使用 Resend 默认发件人 "
        f"{RESEND_ONBOARDING_FROM}；用户明确指定的地址优先。"
    ),
    version="0.1.0",
    instructions=(
        "用这些工具通过 Resend 发送电子邮件。"
        + _ADDRESS_POLICY
        + "发送前向用户确认主题与正文；不要擅自群发或发送敏感内容。"
        "至少提供 text 或 html 其一作为正文。"
    ),
)

_client: ResendClient | None = None


def get_client() -> ResendClient:
    global _client
    if _client is None:
        try:
            settings = load_settings()
            require_resend(settings)
        except ValueError as exc:
            raise ResendError(str(exc)) from exc
        _client = ResendClient(
            settings.resend_api_key,
            default_from=settings.resend_default_from,
            default_to=settings.resend_default_to,
        )
    return _client


@mcp.tool()
async def send_email(
    subject: str,
    to: Annotated[
        list[str] | None,
        Field(
            description=(
                "仅当用户明确指定收件人时传入其邮箱。用户未指定时省略本参数，"
                "不要猜测；服务端使用 .env 的 RESEND_DEFAULT_TO。"
            )
        ),
    ] = None,
    text: str | None = None,
    html: str | None = None,
    from_address: Annotated[
        str | None,
        Field(
            description=(
                "仅当用户明确指定发件人时传入，支持 Name <addr@domain>。"
                "用户未指定时省略本参数，不要猜测；服务端使用 Resend 默认发件人 "
                f"{RESEND_ONBOARDING_FROM}，若配置了 RESEND_DEFAULT_FROM 则用该地址。"
            )
        ),
    ] = None,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    reply_to: list[str] | None = None,
) -> SendEmailResult:
    """通过 Resend 发送一封电子邮件。

    用户明确指定了收件人或发件人时，必须传入用户给出的地址。
    用户没有指定时省略对应参数，不要追问、不要猜测、不要填默认地址：
    省略 to 时服务端使用 .env 的 RESEND_DEFAULT_TO；
    省略 from_address 时服务端使用 Resend 默认发件人 onboarding@resend.dev
    （若配置了 RESEND_DEFAULT_FROM 则用该地址）。

    Args:
        subject: 邮件主题。
        to: 收件人邮箱列表。仅当用户明确指定收件人时传入；省略则使用 RESEND_DEFAULT_TO。
        text: 纯文本正文；与 html 至少填一个。
        html: HTML 正文；与 text 至少填一个。
        from_address: 发件人，支持 "Name <addr@domain>"。仅当用户明确指定发件人时传入；省略则使用 Resend 默认发件人。
        cc: 抄送列表。仅当用户明确要求抄送时传入。
        bcc: 密送列表。仅当用户明确要求密送时传入。
        reply_to: 回复地址列表。仅当用户明确指定回复地址时传入。
    """
    try:
        payload, sender, recipients, subject_text = await get_client().send_email(
            to=to,
            subject=subject,
            text=text,
            html=html,
            from_address=from_address,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
        )
        return send_email_result(
            payload,
            from_address=sender,
            to=recipients,
            subject=subject_text,
        )
    except ResendError as exc:
        raise ToolError(str(exc)) from exc


@mcp.prompt()
def compose_email(purpose: str, recipient: str = "") -> str:
    """生成一段撰写并发送邮件的提示。

    用户明确指定收件人时传入 recipient，发送时把该地址作为 to。
    用户未指定收件人时留空 recipient，调用 send_email 省略 to，使用 RESEND_DEFAULT_TO。
    发件人同理：用户未指定则不要传 from_address，使用 Resend 默认发件人。
    """
    if recipient.strip():
        who = f"收件人使用用户指定的 {recipient.strip()}，调用 send_email 时传入该 to。"
    else:
        who = "用户未指定收件人，调用 send_email 时省略 to，使用服务端默认收件人 RESEND_DEFAULT_TO。"
    return (
        f"请协助撰写并发送邮件。目的：{purpose}。{who}"
        "用户未指定发件人时，调用 send_email 不要传 from_address，使用 Resend 默认发件人；"
        "用户明确指定了发件人或收件人时，以用户给出的地址为准，不要改用默认值。"
        "先起草主题与正文给用户确认，确认后再调用 send_email；"
        "不要发送用户未同意的内容。"
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        settings = load_settings()
        require_resend(settings)
    except ValueError as exc:
        print(f"邮件 MCP 启动失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    serve_http(mcp, settings, label="mail")


if __name__ == "__main__":
    main()
