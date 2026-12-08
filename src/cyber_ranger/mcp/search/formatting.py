"""把 Tavily 响应整理成供 Agent 阅读的结构化结果。"""

from __future__ import annotations

from typing import Any

from cyber_ranger.mcp.search.models import (
    ExtractedPage,
    ExtractResult,
    FailedExtract,
    SearchHit,
    WebSearchResult,
)

_CONTENT_LIMIT = 8_000
_EXTRACT_LIMIT = 20_000


def _clip(text: str, limit: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def web_search_result(payload: dict[str, Any], *, query: str) -> WebSearchResult:
    raw_results = payload.get("results") or []
    hits: list[SearchHit] = []
    if isinstance(raw_results, list):
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip() or "(无标题)"
            url = str(item.get("url") or "").strip()
            if not url:
                continue
            content = _clip(str(item.get("content") or ""), _CONTENT_LIMIT)
            score = item.get("score")
            hits.append(
                SearchHit(
                    title=title,
                    url=url,
                    content=content,
                    score=float(score) if isinstance(score, (int, float)) else None,
                    published_date=_optional_str(item.get("published_date")),
                )
            )

    answer = _optional_str(payload.get("answer"))
    response_time = payload.get("response_time")
    summary = _search_summary(query, hits, answer)
    return WebSearchResult(
        query=query,
        answer=answer,
        results=hits,
        summary=summary,
        response_time_seconds=float(response_time) if isinstance(response_time, (int, float)) else None,
    )


def extract_result(payload: dict[str, Any]) -> ExtractResult:
    pages: list[ExtractedPage] = []
    failed: list[FailedExtract] = []

    raw_results = payload.get("results") or []
    if isinstance(raw_results, list):
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            content = _clip(str(item.get("raw_content") or ""), _EXTRACT_LIMIT)
            if not url or not content:
                continue
            pages.append(ExtractedPage(url=url, content=content))

    raw_failed = payload.get("failed_results") or []
    if isinstance(raw_failed, list):
        for item in raw_failed:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip() or "(未知 URL)"
            error = str(item.get("error") or "提取失败").strip()
            failed.append(FailedExtract(url=url, error=error))

    response_time = payload.get("response_time")
    if pages and not failed:
        summary = f"成功提取 {len(pages)} 个页面的正文。"
    elif pages and failed:
        summary = f"成功提取 {len(pages)} 个页面，失败 {len(failed)} 个。"
    elif failed:
        summary = f"全部 {len(failed)} 个 URL 提取失败。"
    else:
        summary = "没有提取到可用正文。"

    return ExtractResult(
        pages=pages,
        failed=failed,
        summary=summary,
        response_time_seconds=float(response_time) if isinstance(response_time, (int, float)) else None,
    )


def _search_summary(query: str, hits: list[SearchHit], answer: str | None) -> str:
    if not hits and not answer:
        return f"没有找到与「{query}」相关的结果。"
    parts = [f"关于「{query}」找到 {len(hits)} 条结果。"]
    if answer:
        parts.append(f"简要回答：{_clip(answer, 280)}")
    if hits:
        top = "；".join(f"{hit.title} ({hit.url})" for hit in hits[:3])
        parts.append(f"主要来源：{top}。")
    return " ".join(parts)


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
