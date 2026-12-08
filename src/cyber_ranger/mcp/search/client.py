"""Tavily HTTP 客户端。"""

from __future__ import annotations

from typing import Any

import httpx

from cyber_ranger.mcp.search.errors import TavilyError

_BASE_URL = "https://api.tavily.com"
_SEARCH_DEPTHS = frozenset({"basic", "advanced", "fast", "ultra-fast"})
_TOPICS = frozenset({"general", "news", "finance"})
_TIME_RANGES = frozenset({"day", "week", "month", "year", "d", "w", "m", "y"})
_MAX_RESULTS_LIMIT = 20
_MAX_EXTRACT_URLS = 20
_MAX_DOMAINS = 50


def clamp_max_results(count: int) -> int:
    if count < 1:
        raise TavilyError("返回条数至少为 1。")
    return min(count, _MAX_RESULTS_LIMIT)


def normalize_domains(domains: list[str] | None) -> list[str]:
    if not domains:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in domains:
        domain = item.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
        if not domain or domain in seen:
            continue
        seen.add(domain)
        cleaned.append(domain)
        if len(cleaned) >= _MAX_DOMAINS:
            break
    return cleaned


class TavilyClient:
    def __init__(self, api_key: str) -> None:
        key = api_key.strip()
        if not key:
            raise TavilyError("未配置 Tavily API Key。")
        self._api_key = key

    async def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        search_depth: str = "basic",
        topic: str = "general",
        time_range: str | None = None,
        include_answer: bool = False,
        include_raw_content: bool = False,
        country: str | None = None,
        language: str | None = None,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> dict[str, Any]:
        text = query.strip()
        if not text:
            raise TavilyError("请提供搜索关键词。")

        depth = search_depth.strip().lower() or "basic"
        if depth not in _SEARCH_DEPTHS:
            raise TavilyError(
                "search_depth 只能是 basic、advanced、fast 或 ultra-fast。"
            )
        topic_value = topic.strip().lower() or "general"
        if topic_value not in _TOPICS:
            raise TavilyError("topic 只能是 general、news 或 finance。")

        body: dict[str, Any] = {
            "query": text,
            "max_results": clamp_max_results(max_results),
            "search_depth": depth,
            "topic": topic_value,
            "include_answer": include_answer,
            "include_raw_content": include_raw_content,
            "include_usage": False,
        }

        if time_range and time_range.strip():
            value = time_range.strip().lower()
            if value not in _TIME_RANGES:
                raise TavilyError("time_range 只能是 day、week、month 或 year。")
            body["time_range"] = value
            body["include_published_date"] = True

        if country and country.strip():
            body["country"] = country.strip().lower()
        if language and language.strip():
            body["language"] = language.strip()

        included = normalize_domains(include_domains)
        excluded = normalize_domains(exclude_domains)
        if included:
            body["include_domains"] = included
        if excluded:
            body["exclude_domains"] = excluded

        return await self._post("/search", body)

    async def extract(
        self,
        urls: list[str],
        *,
        query: str | None = None,
        extract_depth: str = "basic",
    ) -> dict[str, Any]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in urls:
            url = item.strip()
            if not url or url in seen:
                continue
            if not (url.startswith("http://") or url.startswith("https://")):
                raise TavilyError(f"无效 URL：{url}。请使用 http:// 或 https:// 开头的地址。")
            seen.add(url)
            cleaned.append(url)
            if len(cleaned) >= _MAX_EXTRACT_URLS:
                break
        if not cleaned:
            raise TavilyError("请至少提供一个 URL。")

        depth = extract_depth.strip().lower() or "basic"
        if depth not in {"basic", "advanced"}:
            raise TavilyError("extract_depth 只能是 basic 或 advanced。")

        body: dict[str, Any] = {
            "urls": cleaned,
            "extract_depth": depth,
            "format": "markdown",
            "include_usage": False,
        }
        if query and query.strip():
            body["query"] = query.strip()
        return await self._post("/extract", body)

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
            raise TavilyError(f"无法连接 Tavily：{exc.__class__.__name__}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise TavilyError(f"Tavily 返回了非 JSON 响应（HTTP {response.status_code}）。") from exc
        if not isinstance(payload, dict):
            raise TavilyError("Tavily 返回了无法识别的数据。")
        if response.status_code >= 400:
            raise TavilyError(f"Tavily 请求失败：{_error_detail(payload, response.status_code)}")
        return payload


def _error_detail(payload: dict[str, Any], status_code: int) -> str:
    detail = payload.get("detail")
    if isinstance(detail, dict):
        error = detail.get("error")
        if error:
            return str(error)
    if isinstance(detail, str) and detail.strip():
        return detail.strip()
    error = payload.get("error")
    if isinstance(error, str) and error.strip():
        return error.strip()
    if isinstance(error, dict):
        message = error.get("message") or error.get("title")
        if message:
            return str(message)
    return f"HTTP {status_code}"
