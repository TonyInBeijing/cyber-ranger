from __future__ import annotations

from pydantic import BaseModel, Field


class Place(BaseModel):
    name: str
    location_id: str = ""
    latitude: float
    longitude: float
    country: str = ""
    adm1: str = ""
    adm2: str = ""
    timezone: str = ""

    @property
    def label(self) -> str:
        parts: list[str] = []
        for item in (self.country, self.adm1, self.adm2, self.name):
            text = item.strip()
            if not text:
                continue
            if parts and (text in parts[-1] or parts[-1] in text):
                if len(text) > len(parts[-1]):
                    parts[-1] = text
                continue
            parts.append(text)
        return " ".join(parts) or f"{self.latitude:.2f}, {self.longitude:.2f}"


class LocationSearchResult(BaseModel):
    query: str
    places: list[Place]
    summary: str


class CurrentWeather(BaseModel):
    place: Place
    summary: str
    condition: str
    temperature_c: float
    feels_like_c: float
    humidity_percent: int
    wind: str
    precipitation: str
    pressure_hpa: float | None = None
    visibility_km: float | None = None
    uv_index: int | None = None
    cloud_cover_percent: int | None = None
    attributions: list[str] = Field(default_factory=list)


class DailyForecastDay(BaseModel):
    date: str
    condition_day: str
    condition_night: str
    temp_min_c: float
    temp_max_c: float
    precip_probability_percent: int | None = None
    precip_mm: float | None = None
    wind: str = ""
    sunrise: str | None = None
    sunset: str | None = None
    uv_index_max: int | None = None
    summary: str


class DailyForecast(BaseModel):
    place: Place
    days: int
    summary: str
    forecasts: list[DailyForecastDay]
    alternatives: list[str] = Field(default_factory=list)
    attributions: list[str] = Field(default_factory=list)


class HourlyForecastHour(BaseModel):
    time: str
    condition: str
    temperature_c: float
    feels_like_c: float | None = None
    precip_probability_percent: int | None = None
    precip_mm: float | None = None
    wind: str = ""
    summary: str


class HourlyForecast(BaseModel):
    place: Place
    hours: int
    summary: str
    forecasts: list[HourlyForecastHour]
    alternatives: list[str] = Field(default_factory=list)
    attributions: list[str] = Field(default_factory=list)


class WeatherBundle(BaseModel):
    """一次返回实况和未来几天，方便直接回答「某地天气怎么样」。"""

    place: Place
    current: CurrentWeather
    daily: DailyForecast
    summary: str
    alternatives: list[str] = Field(default_factory=list)
