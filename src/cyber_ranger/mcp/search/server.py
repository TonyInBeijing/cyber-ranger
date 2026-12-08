"""联网搜索 MCP 服务入口。Streamable HTTP（协议 2026-07-28）。"""

from __future__ import annotations

import logging
import sys

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from cyber_ranger.mcp.config import load_settings, require_tavily
from cyber_ranger.mcp.http_app import serve_http
from cyber_ranger.mcp.search.client import TavilyClient
from cyber_ranger.mcp.search.errors import TavilyError
from cyber_ranger.mcp.search.formatting import extract_result, web_search_result
from cyber_ranger.mcp.search.models import ExtractResult, WebSearchResult

mcp = MCPServer(
    "search",
    title="联网搜索",
    version="0.1.0",
    instructions=(
        "用这些工具在互联网上检索公开信息。web_search 适合先找来源与摘要；"
        "需要某篇页面的完整正文时再用 extract_urls。"
        "默认 search_depth=basic 以节省配额；只有需要更高精度时才用 advanced。"
        "向用户转述时请列出主要来源 URL，并说明信息可能滞后。"
    ),
)

_client: TavilyClient | None = None


def get_client() -> TavilyClient:
    global _client
    if _client is None:
        try:
            settings = load_settings()
            require_tavily(settings)
        except ValueError as exc:
            raise TavilyError(str(exc)) from exc
        _client = TavilyClient(settings.tavily_api_key)
    return _client


@mcp.tool()
async def web_search(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
    topic: str = "general",
    time_range: str | None = None,
    include_answer: bool = False,
    country: str | None = None,
    language: str | None = None,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
) -> WebSearchResult:
    """在互联网上搜索，返回相关网页标题、链接与摘要。

    Args:
        query: 搜索关键词或问题，建议与目标语言一致。
        max_results: 返回条数，1 到 20，默认 5。
        search_depth: basic（默认，1 额度）、advanced（2 额度）、fast 或 ultra-fast。
        topic: general、news 或 finance。查时事新闻用 news。
        time_range: 限制时效，可选 day、week、month、year。
        include_answer: 是否让 Tavily 附带一段简要回答，默认 false。
        country: 结果偏向的国家英文名，例如 china、united states。
        language: 结果语言偏好，例如 zh 或 zh-cn、en。
        include_domains: 只搜索这些域名，例如 ["wikipedia.org"]。
        exclude_domains: 排除这些域名。
    """
    try:
        payload = await get_client().search(
            query,
            max_results=max_results,
            search_depth=search_depth,
            topic=topic,
            time_range=time_range,
            include_answer=include_answer,
            country=country,
            language=language,
            include_domains=include_domains,
            exclude_domains=exclude_domains,
        )
        return web_search_result(payload, query=query.strip())
    except TavilyError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def extract_urls(
    urls: list[str],
    query: str | None = None,
    extract_depth: str = "basic",
) -> ExtractResult:
    """从给定网页提取正文，适合在 web_search 之后深入阅读。

    Args:
        urls: 要提取的 URL 列表，最多 20 个，须以 http:// 或 https:// 开头。
        query: 可选。按相关性重排正文片段时使用。
        extract_depth: basic（默认）或 advanced（更完整，额度更高）。
    """
    try:
        payload = await get_client().extract(
            urls,
            query=query,
            extract_depth=extract_depth,
        )
        return extract_result(payload)
    except TavilyError as exc:
        raise ToolError(str(exc)) from exc


@mcp.prompt()
def research_brief(topic: str) -> str:
    """生成一段联网检索并汇总某主题的提示。"""
    return (
        f"请使用搜索工具调研「{topic}」。先 web_search 收集来源，必要时对关键页面 "
        "extract_urls。用简短中文总结要点，并列出主要来源 URL；不确定处请标明。"
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        settings = load_settings()
        require_tavily(settings)
    except ValueError as exc:
        print(f"搜索 MCP 启动失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    serve_http(mcp, settings, label="search")


if __name__ == "__main__":
    main()
