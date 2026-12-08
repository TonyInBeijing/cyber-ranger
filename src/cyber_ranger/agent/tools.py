"""Local tools the chat agent can call (weather / search)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from cyber_ranger.mcp.config import load_settings, require_qweather, require_tavily
from cyber_ranger.mcp.search.client import TavilyClient
from cyber_ranger.mcp.search.formatting import web_search_result
from cyber_ranger.mcp.weather.client import QWeatherClient, clamp_days
from cyber_ranger.mcp.weather.formatting import current_weather, daily_forecast
from cyber_ranger.mcp.weather.errors import QWeatherError


def _run(coro):  # noqa: ANN001
    return asyncio.run(coro)


async def _get_weather_async(location: str, days: int = 3) -> str:
    settings = load_settings()
    require_qweather(settings)
    client = QWeatherClient(
        settings.qweather_api_key,
        settings.qweather_api_host,
        settings.qweather_lang,
    )
    place, alternatives = await client.resolve_place(location)
    requested = clamp_days(int(days))
    current_payload = await client.current(place)
    daily_payload = await client.daily(place, requested)
    current = current_weather(place, current_payload)
    daily = daily_forecast(place, daily_payload, requested)
    parts = [current.summary, daily.summary]
    if alternatives:
        parts.append("其他可能地点：" + "、".join(alternatives[:3]))
    parts.append("数据来源：和风天气")
    return " ".join(parts)


async def _web_search_async(query: str, max_results: int = 5) -> str:
    settings = load_settings()
    require_tavily(settings)
    client = TavilyClient(settings.tavily_api_key)
    payload = await client.search(query, max_results=max_results)
    result = web_search_result(payload, query=query)
    return result.summary


def get_weather(location: str, days: int = 3) -> str:
    try:
        return _run(_get_weather_async(location, days))
    except (QWeatherError, ValueError) as exc:
        return f"天气查询失败：{exc}"


def web_search(query: str, max_results: int = 5) -> str:
    try:
        return _run(_web_search_async(query, max_results))
    except Exception as exc:  # noqa: BLE001
        return f"搜索失败：{exc}"


TOOL_HANDLERS: dict[str, Callable[..., str]] = {
    "get_weather": get_weather,
    "web_search": web_search,
}

OPENAI_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询城市实时天气与未来几天预报。用户问天气、穿衣、是否带伞时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "城市名，如北京、杭州"},
                    "days": {
                        "type": "integer",
                        "description": "预报天数 1-10，默认 3；问明天可传 2 或 3",
                    },
                },
                "required": ["location"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "联网搜索网页，获取最新资讯摘要。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "max_results": {"type": "integer", "description": "条数，默认 5"},
                },
                "required": ["query"],
            },
        },
    },
]


def run_tool(name: str, arguments: dict[str, Any] | str) -> str:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return f"工具参数不是合法 JSON：{arguments}"
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return f"未知工具：{name}"
    try:
        return handler(**arguments)
    except TypeError as exc:
        return f"工具参数错误：{exc}"
