"""和风天气 HTTP 客户端。天气数据使用当前的 v1 接口，城市搜索使用 GeoAPI。"""

from __future__ import annotations

import re
from typing import Any

import httpx

from cyber_ranger.mcp.weather.errors import QWeatherError
from cyber_ranger.mcp.weather.formatting import coordinate_place, place_from_geo
from cyber_ranger.mcp.weather.models import Place

_COORDINATES = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
_DAILY_LIMIT = 10
_HOURLY_LIMIT = 48


def parse_coordinates(text: str) -> tuple[float, float] | None:
    """解析「经度,纬度」。若明显写成「纬度,经度」（后者绝对值大于 90），则自动对调。"""
    match = _COORDINATES.match(text.strip())
    if match is None:
        return None
    first = float(match.group(1))
    second = float(match.group(2))
    if abs(first) <= 90 and abs(second) > 90:
        latitude, longitude = first, second
    else:
        longitude, latitude = first, second
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise QWeatherError("坐标超出范围。请使用「经度,纬度」，例如 116.41,39.92。")
    return round(latitude, 2), round(longitude, 2)


def clamp_days(days: int) -> int:
    if days < 1:
        raise QWeatherError("预报天数至少为 1。")
    return min(days, _DAILY_LIMIT)


def clamp_hours(hours: int) -> int:
    if hours < 1:
        raise QWeatherError("预报小时数至少为 1。")
    return min(hours, _HOURLY_LIMIT)


class QWeatherClient:
    def __init__(self, api_key: str, api_host: str, lang: str = "zh") -> None:
        host = api_host.strip().removeprefix("https://").removeprefix("http://").strip("/")
        if not api_key.strip() or not host:
            raise QWeatherError("未配置和风天气的 API Key 或 API Host。")
        self._api_key = api_key.strip()
        self._base_url = f"https://{host}"
        self._lang = lang.strip() or "zh"

    async def search_cities(
        self,
        location: str,
        *,
        adm: str | None = None,
        range_code: str | None = "cn",
        limit: int = 5,
    ) -> list[Place]:
        query = location.strip()
        if not query:
            raise QWeatherError("请提供城市名或「经度,纬度」。")
        count = min(max(limit, 1), 20)
        params: dict[str, Any] = {"location": query, "number": count}
        if adm and adm.strip():
            params["adm"] = adm.strip()
        if range_code and range_code.lower() not in {"all", "world", "global", "*"}:
            params["range"] = range_code
        payload = await self._get("/geo/v2/city/lookup", params)
        code = str(payload.get("code") or "")
        if code == "404":
            return []
        if code and code != "200":
            raise QWeatherError(f"城市搜索失败，和风天气状态码 {code}。")
        locations = payload.get("location") or []
        if not isinstance(locations, list):
            raise QWeatherError("城市搜索返回了无法识别的数据。")
        return [place_from_geo(item) for item in locations if isinstance(item, dict)]

    async def resolve_place(
        self,
        location: str,
        *,
        adm: str | None = None,
        range_code: str | None = "cn",
    ) -> tuple[Place, list[str]]:
        coordinates = parse_coordinates(location)
        if coordinates is not None:
            latitude, longitude = coordinates
            return coordinate_place(latitude, longitude), []

        places = await self.search_cities(location, adm=adm, range_code=range_code, limit=5)
        if not places:
            hint = f"（行政区：{adm}）" if adm else ""
            raise QWeatherError(f"没有找到地点「{location.strip()}」{hint}。可以换一个更具体的名称，或直接传经纬度。")
        chosen = places[0]
        alternatives = [place.label for place in places[1:] if place.label != chosen.label]
        return chosen, alternatives

    async def current(self, place: Place) -> dict[str, Any]:
        return await self._get(
            f"/weather/v1/current/{place.latitude:.2f}/{place.longitude:.2f}",
            {"localTime": "true"},
        )

    async def daily(self, place: Place, days: int) -> dict[str, Any]:
        return await self._get(
            f"/weather/v1/daily/{place.latitude:.2f}/{place.longitude:.2f}",
            {"days": clamp_days(days), "localTime": "true"},
        )

    async def hourly(self, place: Place, hours: int) -> dict[str, Any]:
        return await self._get(
            f"/weather/v1/hourly/{place.latitude:.2f}/{place.longitude:.2f}",
            {"hours": clamp_hours(hours), "localTime": "true"},
        )

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        query = {key: value for key, value in params.items() if value is not None}
        query["lang"] = self._lang
        headers = {"X-QW-Api-Key": self._api_key}
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                headers=headers,
                timeout=20.0,
                follow_redirects=True,
            ) as client:
                response = await client.get(path, params=query)
        except httpx.HTTPError as exc:
            raise QWeatherError(f"无法连接和风天气：{exc.__class__.__name__}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise QWeatherError(f"和风天气返回了非 JSON 响应（HTTP {response.status_code}）。") from exc
        if not isinstance(payload, dict):
            raise QWeatherError("和风天气返回了无法识别的数据。")
        if response.status_code >= 400:
            detail = _error_detail(payload) or f"HTTP {response.status_code}"
            raise QWeatherError(f"和风天气请求失败：{detail}")
        error = payload.get("error")
        if isinstance(error, dict) and "condition" not in payload and "days" not in payload:
            raise QWeatherError(f"和风天气请求失败：{_error_detail(payload)}")
        return payload


def _error_detail(payload: dict[str, Any]) -> str:
    error = payload.get("error")
    if isinstance(error, dict):
        title = error.get("title") or error.get("detail") or error.get("status")
        if title:
            return str(title)
    code = payload.get("code")
    if code:
        return f"状态码 {code}"
    return "未知错误"
