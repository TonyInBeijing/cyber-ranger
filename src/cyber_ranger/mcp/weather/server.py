"""天气 MCP 服务入口。Streamable HTTP（协议 2026-07-28），供本地和远程客户端连接。"""

from __future__ import annotations

import logging
import sys

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from cyber_ranger.mcp.config import load_settings, require_qweather
from cyber_ranger.mcp.http_app import serve_http
from cyber_ranger.mcp.weather.client import QWeatherClient, clamp_days, clamp_hours
from cyber_ranger.mcp.weather.errors import QWeatherError
from cyber_ranger.mcp.weather.formatting import current_weather, daily_forecast, hourly_forecast
from cyber_ranger.mcp.weather.models import (
    CurrentWeather,
    DailyForecast,
    HourlyForecast,
    LocationSearchResult,
    Place,
    WeatherBundle,
)

mcp = MCPServer(
    "weather",
    title="和风天气",
    version="0.1.0",
    instructions=(
        "用这些工具查询城市和天气。location 可以是中文地名，也可以是「经度,纬度」，"
        "例如 116.41,39.92。重名城市请同时提供 adm（上级行政区，如省份或城市）。"
        "默认只在中国范围内搜索；查询海外城市时把 range_code 设为 all。"
        "向用户转述结果时保留数据来源。"
    ),
)

_client: QWeatherClient | None = None


def get_client() -> QWeatherClient:
    global _client
    if _client is None:
        try:
            settings = load_settings()
            require_qweather(settings)
        except ValueError as exc:
            raise QWeatherError(str(exc)) from exc
        _client = QWeatherClient(
            settings.qweather_api_key,
            settings.qweather_api_host,
            settings.qweather_lang,
        )
    return _client


def _note_alternatives(summary: str, alternatives: list[str]) -> str:
    if not alternatives:
        return summary
    shown = "、".join(alternatives[:3])
    return f"{summary} 其他可能的地点：{shown}。"


async def _place(location: str, adm: str | None, range_code: str) -> tuple[Place, list[str]]:
    try:
        return await get_client().resolve_place(location, adm=adm, range_code=range_code)
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def search_locations(
    location: str,
    adm: str | None = None,
    range_code: str = "cn",
    limit: int = 5,
) -> LocationSearchResult:
    """按名称或经纬度搜索地点，返回和风天气的 LocationID 与坐标。

    Args:
        location: 城市、区县名称，或「经度,纬度」。
        adm: 上级行政区，用来区分重名，例如「浙江」。
        range_code: 国家代码，默认 cn。传 all 搜索全球。
        limit: 返回数量，1 到 10。
    """
    try:
        places = await get_client().search_cities(
            location,
            adm=adm,
            range_code=range_code,
            limit=min(max(limit, 1), 10),
        )
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc
    if not places:
        raise ToolError(f"没有找到与「{location}」匹配的地点。")
    labels = "、".join(place.label for place in places)
    return LocationSearchResult(
        query=location.strip(),
        places=places,
        summary=f"找到 {len(places)} 个地点：{labels}。",
    )


@mcp.tool()
async def get_current_weather(
    location: str,
    adm: str | None = None,
    range_code: str = "cn",
) -> CurrentWeather:
    """查询某地的实时天气，包括天气现象、气温、体感、湿度、风和降水。

    Args:
        location: 城市、区县名称，或「经度,纬度」。
        adm: 上级行政区，用来区分重名。
        range_code: 国家代码，默认 cn。传 all 搜索全球。
    """
    place, alternatives = await _place(location, adm, range_code)
    try:
        payload = await get_client().current(place)
        weather = current_weather(place, payload)
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc
    weather.summary = _note_alternatives(weather.summary, alternatives)
    return weather


@mcp.tool()
async def get_daily_forecast(
    location: str,
    days: int = 7,
    adm: str | None = None,
    range_code: str = "cn",
) -> DailyForecast:
    """查询某地未来最多 10 天的每日天气预报。

    Args:
        location: 城市、区县名称，或「经度,纬度」。
        days: 预报天数，1 到 10，默认 7。
        adm: 上级行政区，用来区分重名。
        range_code: 国家代码，默认 cn。传 all 搜索全球。
    """
    place, alternatives = await _place(location, adm, range_code)
    try:
        requested = clamp_days(days)
        payload = await get_client().daily(place, requested)
        forecast = daily_forecast(place, payload, requested)
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc
    forecast.alternatives = alternatives
    forecast.summary = _note_alternatives(forecast.summary, alternatives)
    return forecast


@mcp.tool()
async def get_hourly_forecast(
    location: str,
    hours: int = 12,
    adm: str | None = None,
    range_code: str = "cn",
) -> HourlyForecast:
    """查询某地未来最多 48 小时的逐小时天气预报。

    Args:
        location: 城市、区县名称，或「经度,纬度」。
        hours: 预报小时数，1 到 48，默认 12。
        adm: 上级行政区，用来区分重名。
        range_code: 国家代码，默认 cn。传 all 搜索全球。
    """
    place, alternatives = await _place(location, adm, range_code)
    try:
        requested = clamp_hours(hours)
        payload = await get_client().hourly(place, requested)
        forecast = hourly_forecast(place, payload, requested)
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc
    forecast.alternatives = alternatives
    forecast.summary = _note_alternatives(forecast.summary, alternatives)
    return forecast


@mcp.tool()
async def get_weather(
    location: str,
    days: int = 3,
    adm: str | None = None,
    range_code: str = "cn",
) -> WeatherBundle:
    """一次查询某地的实时天气和未来几天预报。用户问「天气怎么样」时优先用这个。

    Args:
        location: 城市、区县名称，或「经度,纬度」。
        days: 每日预报天数，1 到 10，默认 3。
        adm: 上级行政区，用来区分重名。
        range_code: 国家代码，默认 cn。传 all 搜索全球。
    """
    place, alternatives = await _place(location, adm, range_code)
    try:
        requested = clamp_days(days)
        client = get_client()
        current_payload = await client.current(place)
        daily_payload = await client.daily(place, requested)
        current = current_weather(place, current_payload)
        daily = daily_forecast(place, daily_payload, requested)
    except QWeatherError as exc:
        raise ToolError(str(exc)) from exc
    summary = _note_alternatives(f"{current.summary} {daily.summary}", alternatives)
    return WeatherBundle(
        place=place,
        current=current,
        daily=daily,
        summary=summary,
        alternatives=alternatives,
    )


@mcp.prompt()
def weather_briefing(location: str) -> str:
    """生成一段查询并讲解某地天气的提示。"""
    return (
        f"请使用天气工具查询「{location}」的实时天气和未来 3 天预报，"
        "用简短中文说明气温、天气现象、是否需要带伞，并给出穿衣建议。"
        "回答末尾保留数据来源。"
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        settings = load_settings()
        require_qweather(settings)
    except ValueError as exc:
        print(f"天气 MCP 启动失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    serve_http(mcp, settings, label="weather")


if __name__ == "__main__":
    main()
