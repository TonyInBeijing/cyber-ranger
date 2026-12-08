"""把和风天气 v1 响应整理成给模型看的结构。"""

from __future__ import annotations

from typing import Any

from cyber_ranger.mcp.weather.errors import QWeatherError
from cyber_ranger.mcp.weather.models import (
    CurrentWeather,
    DailyForecast,
    DailyForecastDay,
    HourlyForecast,
    HourlyForecastHour,
    Place,
)

_COMPASS = {
    "n": "北风",
    "nne": "东北风",
    "ne": "东北风",
    "ene": "东北风",
    "e": "东风",
    "ese": "东南风",
    "se": "东南风",
    "sse": "东南风",
    "s": "南风",
    "ssw": "西南风",
    "sw": "西南风",
    "wsw": "西南风",
    "w": "西风",
    "wnw": "西北风",
    "nw": "西北风",
    "nnw": "西北风",
    "none": "无风",
    "vrb": "风向不定",
}

_PRECIP = {
    "none": "无降水",
    "rain": "雨",
    "snow": "雪",
    "sleet": "雨夹雪",
    "freezing-rain": "冻雨",
    "ice": "冰粒",
    "hail": "冰雹",
}


def place_from_geo(item: dict[str, Any]) -> Place:
    try:
        latitude = round(float(item["lat"]), 2)
        longitude = round(float(item["lon"]), 2)
    except (KeyError, TypeError, ValueError) as exc:
        raise QWeatherError("城市搜索结果缺少经纬度。") from exc
    return Place(
        name=str(item.get("name") or ""),
        location_id=str(item.get("id") or ""),
        latitude=latitude,
        longitude=longitude,
        country=str(item.get("country") or ""),
        adm1=str(item.get("adm1") or ""),
        adm2=str(item.get("adm2") or ""),
        timezone=str(item.get("tz") or ""),
    )


def coordinate_place(latitude: float, longitude: float) -> Place:
    return Place(
        name=f"{longitude:.2f},{latitude:.2f}",
        latitude=round(latitude, 2),
        longitude=round(longitude, 2),
    )


def current_weather(place: Place, payload: dict[str, Any]) -> CurrentWeather:
    condition = _text((payload.get("condition") or {}).get("text"), "未知")
    temperature = _measure_value(payload.get("temperature"))
    feels_like = _measure_value(payload.get("feelsLike"))
    if temperature is None or feels_like is None:
        raise QWeatherError("实时天气缺少温度数据。")
    humidity = _percent(payload.get("humidity"))
    wind = _wind_text(payload.get("wind"))
    precipitation = _precip_text(payload.get("precipitation"))
    summary = (
        f"{place.label}当前{condition}，气温 {_num(temperature)}°C，"
        f"体感 {_num(feels_like)}°C，湿度 {humidity}%，{wind}，{precipitation}。"
    )
    return CurrentWeather(
        place=place,
        summary=summary,
        condition=condition,
        temperature_c=temperature,
        feels_like_c=feels_like,
        humidity_percent=humidity,
        wind=wind,
        precipitation=precipitation,
        pressure_hpa=_measure_value(payload.get("pressure")),
        visibility_km=_visibility_km(payload.get("visibility")),
        uv_index=_optional_int(payload.get("uvIndex")),
        cloud_cover_percent=_percent(payload.get("cloudCover")) if payload.get("cloudCover") is not None else None,
        attributions=_attributions(payload),
    )


def daily_forecast(place: Place, payload: dict[str, Any], days: int) -> DailyForecast:
    raw_days = payload.get("days")
    if not isinstance(raw_days, list) or not raw_days:
        raise QWeatherError("每日预报没有返回数据。")
    forecasts = [_daily_day(item) for item in raw_days[:days]]
    lines = "；".join(item.summary for item in forecasts)
    return DailyForecast(
        place=place,
        days=len(forecasts),
        summary=f"{place.label}未来 {len(forecasts)} 天：{lines}。",
        forecasts=forecasts,
        attributions=_attributions(payload),
    )


def hourly_forecast(place: Place, payload: dict[str, Any], hours: int) -> HourlyForecast:
    raw_hours = payload.get("hours")
    if not isinstance(raw_hours, list) or not raw_hours:
        raise QWeatherError("小时预报没有返回数据。")
    forecasts = [_hourly_hour(item) for item in raw_hours[:hours]]
    lines = "；".join(item.summary for item in forecasts)
    return HourlyForecast(
        place=place,
        hours=len(forecasts),
        summary=f"{place.label}未来 {len(forecasts)} 小时：{lines}。",
        forecasts=forecasts,
        attributions=_attributions(payload),
    )


def _daily_day(item: dict[str, Any]) -> DailyForecastDay:
    daytime = item.get("daytime") or {}
    nighttime = item.get("nighttime") or {}
    temp_max = _measure_value(item.get("temperatureMax"))
    temp_min = _measure_value(item.get("temperatureMin"))
    if temp_max is None or temp_min is None:
        raise QWeatherError("每日预报缺少温度数据。")
    date = _date(item.get("forecastStartTime"))
    day_condition = _text((daytime.get("condition") or {}).get("text"), "未知")
    night_condition = _text((nighttime.get("condition") or {}).get("text"), "未知")
    precip = daytime.get("precipitation") or {}
    probability = _percent(precip.get("probability")) if precip.get("probability") is not None else None
    amount = _measure_value(precip.get("amount"))
    sunrise = _clock((item.get("astro") or {}).get("sunrise"))
    sunset = _clock((item.get("astro") or {}).get("sunset"))
    rain = f"，白天降水概率 {probability}%" if probability else ""
    summary = f"{date} 白天{day_condition}/夜间{night_condition} {_num(temp_min)}~{_num(temp_max)}°C{rain}"
    return DailyForecastDay(
        date=date,
        condition_day=day_condition,
        condition_night=night_condition,
        temp_min_c=temp_min,
        temp_max_c=temp_max,
        precip_probability_percent=probability,
        precip_mm=amount,
        wind=_wind_text(daytime.get("wind")),
        sunrise=sunrise,
        sunset=sunset,
        uv_index_max=_optional_int(item.get("uvIndexMax")),
        summary=summary,
    )


def _hourly_hour(item: dict[str, Any]) -> HourlyForecastHour:
    temperature = _measure_value(item.get("temperature"))
    if temperature is None:
        raise QWeatherError("小时预报缺少温度数据。")
    when = _clock(item.get("forecastTime")) or _text(item.get("forecastTime"), "")
    condition = _text((item.get("condition") or {}).get("text"), "未知")
    precip = item.get("precipitation") or {}
    probability = _percent(precip.get("probability")) if precip.get("probability") is not None else None
    rain = f"，降水概率 {probability}%" if probability else ""
    summary = f"{when} {condition} {_num(temperature)}°C{rain}"
    return HourlyForecastHour(
        time=when,
        condition=condition,
        temperature_c=temperature,
        feels_like_c=_measure_value(item.get("feelsLike")),
        precip_probability_percent=probability,
        precip_mm=_measure_value(precip.get("amount")),
        wind=_wind_text(item.get("wind")),
        summary=summary,
    )


def _wind_text(wind: Any) -> str:
    if not isinstance(wind, dict):
        return "风力未知"
    direction = wind.get("direction") or {}
    compass = _COMPASS.get(str(direction.get("compass") or "").lower(), "")
    degree = direction.get("degree")
    heading = compass or (f"{degree}°" if degree is not None else "风向未知")
    scale = wind.get("scale")
    speed = _measure_value((wind.get("speed") or {}))
    unit = ((wind.get("speed") or {}).get("unit")) or "m/s"
    parts = [heading]
    if scale is not None:
        parts.append(f"{scale} 级")
    if speed is not None:
        parts.append(f"{_num(speed)} {unit}")
    return " ".join(parts)


def _precip_text(precip: Any) -> str:
    if not isinstance(precip, dict):
        return "降水未知"
    kind = _PRECIP.get(str(precip.get("type") or "none"), str(precip.get("type") or "降水"))
    amount = _measure_value(precip.get("amount"))
    if str(precip.get("type") or "none") == "none" or not amount:
        return "无降水"
    unit = ((precip.get("amount") or {}).get("unit")) or "mm"
    return f"{kind} {_num(amount)} {unit}"


def _attributions(payload: dict[str, Any]) -> list[str]:
    metadata = payload.get("metadata") or {}
    values = metadata.get("attributions") or []
    if not isinstance(values, list):
        return ["和风天气"]
    items = [str(item) for item in values if item]
    return items or ["和风天气"]


def _measure_value(node: Any) -> float | None:
    if isinstance(node, dict):
        node = node.get("value")
    if node is None or node == "":
        return None
    try:
        return round(float(node), 2)
    except (TypeError, ValueError):
        return None


def _percent(value: Any) -> int:
    number = _measure_value(value)
    if number is None:
        return 0
    if 0 <= number <= 1:
        return round(number * 100)
    return round(number)


def _visibility_km(node: Any) -> float | None:
    meters = _measure_value(node)
    if meters is None:
        return None
    unit = node.get("unit") if isinstance(node, dict) else "m"
    if unit == "km":
        return meters
    return round(meters / 1000, 1)


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any, default: str) -> str:
    text = "" if value is None else str(value).strip()
    return text or default


def _date(value: Any) -> str:
    text = _text(value, "")
    return text[:10] if len(text) >= 10 else text


def _clock(value: Any) -> str | None:
    text = _text(value, "")
    if not text:
        return None
    if "T" in text:
        return text.split("T", 1)[1][:5]
    return text[:5]


def _num(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")
