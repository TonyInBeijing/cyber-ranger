"""Resend HTTP 客户端。"""

from __future__ import annotations

import re
from typing import Any

import httpx

from cyber_ranger.mcp.mail.errors import ResendError

_BASE_URL = "https://api.resend.com"
# Resend 沙箱默认发件人。用户未指定发件人、且未配置 RESEND_DEFAULT_FROM 时使用。
# 该地址通常只能发给 Resend 账号自己的邮箱。
RESEND_ONBOARDING_FROM = "onboarding@resend.dev"
_MAX_RECIPIENTS = 50
_MAX_SUBJECT_LEN = 998
_MAX_BODY_CHARS = 200_000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_NAMED_EMAIL_RE = re.compile(r"^(.+?)\s*<([^<>@\s]+@[^<>@\s]+\.[^<>@\s]+)>$")


def normalize_email(value: str, *, field: str) -> str:
    text = value.strip()
    if not text:
        raise ResendError(f"请提供 {field}。")
    named = _NAMED_EMAIL_RE.match(text)
    if named:
        name, addr = named.group(1).strip(), named.group(2).strip()
        if not name:
            raise ResendError(f"{field} 显示名不能为空。")
        return f"{name} <{addr}>"
    if _EMAIL_RE.match(text):
        return text
    raise ResendError(f"{field} 不是有效邮箱：{text}")


def recipients_omitted(values: list[str] | str | None) -> bool:
    """没有传入任何非空地址时，视为用户未指定收件人。"""
    if values is None:
        return True
    if isinstance(values, str):
        return not values.strip()
    return not any(isinstance(item, str) and item.strip() for item in values)


def split_address_list(value: str) -> list[str]:
    parts: list[str] = []
    for chunk in value.replace("，", ",").split(","):
        text = chunk.strip()
        if text:
            parts.append(text)
    return parts


def resolve_sender(from_address: str | None, *, default_from: str = "") -> str:
    """用户指定的发件人优先；否则用 RESEND_DEFAULT_FROM；再否则用 Resend 默认发件人。"""
    sender_raw = (from_address or "").strip() or default_from.strip() or RESEND_ONBOARDING_FROM
    return normalize_email(sender_raw, field="from_address")


def resolve_to(to: list[str] | str | None, *, default_to: str = "") -> list[str]:
    """用户指定的收件人优先；未指定时用 RESEND_DEFAULT_TO。"""
    if not recipients_omitted(to):
        return normalize_recipients(to, field="to")
    fallback = split_address_list(default_to)
    if not fallback:
        raise ResendError("请提供收件人 to，或在 .env 中设置 RESEND_DEFAULT_TO。")
    return normalize_recipients(fallback, field="to")


def normalize_recipients(values: list[str] | str | None, *, field: str) -> list[str]:
    if values is None:
        raise ResendError(f"请至少提供一个 {field}。")
    raw = [values] if isinstance(values, str) else list(values)
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        addr = normalize_email(item, field=field)
        key = addr.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(addr)
        if len(cleaned) >= _MAX_RECIPIENTS:
            break
    if not cleaned:
        raise ResendError(f"请至少提供一个 {field}。")
    return cleaned


class ResendClient:
    def __init__(self, api_key: str, *, default_from: str = "", default_to: str = "") -> None:
        key = api_key.strip()
        if not key:
            raise ResendError("未配置 Resend API Key。")
        self._api_key = key
        self._default_from = default_from.strip()
        self._default_to = default_to.strip()

    async def send_email(
        self,
        *,
        to: list[str] | str | None = None,
        subject: str,
        text: str | None = None,
        html: str | None = None,
        from_address: str | None = None,
        cc: list[str] | str | None = None,
        bcc: list[str] | str | None = None,
        reply_to: list[str] | str | None = None,
    ) -> tuple[dict[str, Any], str, list[str], str]:
        sender = resolve_sender(from_address, default_from=self._default_from)
        recipients = resolve_to(to, default_to=self._default_to)

        subject_text = subject.strip()
        if not subject_text:
            raise ResendError("请提供邮件主题 subject。")
        if len(subject_text) > _MAX_SUBJECT_LEN:
            raise ResendError(f"主题过长，最多 {_MAX_SUBJECT_LEN} 个字符。")

        text_body = text.strip() if text and text.strip() else None
        html_body = html.strip() if html and html.strip() else None
        if not text_body and not html_body:
            raise ResendError("请至少提供 text 或 html 正文之一。")
        if text_body and len(text_body) > _MAX_BODY_CHARS:
            raise ResendError(f"text 正文过长，最多 {_MAX_BODY_CHARS} 个字符。")
        if html_body and len(html_body) > _MAX_BODY_CHARS:
            raise ResendError(f"html 正文过长，最多 {_MAX_BODY_CHARS} 个字符。")

        body: dict[str, Any] = {
            "from": sender,
            "to": recipients,
            "subject": subject_text,
        }
        if text_body:
            body["text"] = text_body
        if html_body:
            body["html"] = html_body
        if cc is not None:
            body["cc"] = normalize_recipients(cc, field="cc")
        if bcc is not None:
            body["bcc"] = normalize_recipients(bcc, field="bcc")
        if reply_to is not None:
            body["reply_to"] = normalize_recipients(reply_to, field="reply_to")

        payload = await self._post("/emails", body)
        return payload, sender, recipients, subject_text

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                base_url=_BASE_URL,
                headers=headers,
                timeout=60.0,
                follow_redirects=True,
            ) as client:
                response = await client.post(path, json=body)
        except httpx.HTTPError as exc:
            raise ResendError(f"无法连接 Resend：{exc.__class__.__name__}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise ResendError(
                f"Resend 返回了非 JSON 响应（HTTP {response.status_code}）。"
            ) from exc
        if not isinstance(payload, dict):
            raise ResendError("Resend 返回了无法识别的数据。")
        if response.status_code >= 400:
            raise ResendError(
                f"Resend 请求失败：{_error_detail(payload, response.status_code)}"
            )
        return payload


def _error_detail(payload: dict[str, Any], status_code: int) -> str:
    message = payload.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()
    error = payload.get("error")
    if isinstance(error, str) and error.strip():
        return error.strip()
    if isinstance(error, dict):
        nested = error.get("message") or error.get("name")
        if nested:
            return str(nested)
    name = payload.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return f"HTTP {status_code}"
