import unittest

from cyber_ranger.mcp.weather.client import clamp_days, clamp_hours, parse_coordinates
from cyber_ranger.mcp.weather.errors import QWeatherError
from cyber_ranger.mcp.weather.formatting import coordinate_place, current_weather, daily_forecast, place_from_geo
from cyber_ranger.mcp.weather.models import Place


class CoordinateTests(unittest.TestCase):
    def test_longitude_latitude_order(self) -> None:
        self.assertEqual(parse_coordinates("116.41,39.92"), (39.92, 116.41))

    def test_latitude_longitude_when_unambiguous(self) -> None:
        self.assertEqual(parse_coordinates("39.92,116.41"), (39.92, 116.41))

    def test_city_name_is_not_coordinates(self) -> None:
        self.assertIsNone(parse_coordinates("北京"))

    def test_rejects_out_of_range(self) -> None:
        with self.assertRaises(QWeatherError):
            parse_coordinates("200,10")

    def test_clamps_forecast_windows(self) -> None:
        self.assertEqual(clamp_days(30), 10)
        self.assertEqual(clamp_hours(240), 48)


class FormattingTests(unittest.TestCase):
    def test_place_label_drops_duplicate_admin_names(self) -> None:
        place = place_from_geo(
            {
                "name": "北京",
                "id": "101010100",
                "lat": "39.90499",
                "lon": "116.40529",
                "adm2": "北京",
                "adm1": "北京市",
                "country": "中国",
                "tz": "Asia/Shanghai",
            }
        )
        self.assertEqual(place.label, "中国 北京市")
        self.assertEqual(place.latitude, 39.9)
        self.assertEqual(place.longitude, 116.41)

    def test_current_weather_summary(self) -> None:
        place = Place(name="北京", latitude=39.9, longitude=116.41, country="中国", adm1="北京市")
        weather = current_weather(
            place,
            {
                "metadata": {"attributions": ["https://developer.qweather.com/attribution.html"]},
                "condition": {"text": "晴", "code": "100"},
                "temperature": {"value": 19.5, "unit": "°C"},
                "feelsLike": {"value": 18, "unit": "°C"},
                "humidity": 0.42,
                "wind": {
                    "direction": {"degree": 226, "compass": "sw"},
                    "speed": {"value": 3.2, "unit": "m/s"},
                    "scale": 2,
                },
                "precipitation": {"amount": {"value": 0, "unit": "mm"}, "type": "none"},
                "pressure": {"value": 1012, "unit": "hPa"},
                "visibility": {"value": 16000, "unit": "m"},
                "cloudCover": 0.05,
                "uvIndex": 3,
            },
        )
        self.assertEqual(weather.condition, "晴")
        self.assertEqual(weather.humidity_percent, 42)
        self.assertEqual(weather.visibility_km, 16.0)
        self.assertIn("晴", weather.summary)
        self.assertIn("西南风", weather.summary)
        self.assertIn("无降水", weather.summary)

    def test_daily_forecast_uses_local_date(self) -> None:
        place = coordinate_place(39.9, 116.41)
        forecast = daily_forecast(
            place,
            {
                "metadata": {"attributions": ["和风天气"]},
                "days": [
                    {
                        "forecastStartTime": "2026-10-29T00:00+08:00",
                        "temperatureMax": {"value": 20, "unit": "°C"},
                        "temperatureMin": {"value": 11, "unit": "°C"},
                        "uvIndexMax": 4,
                        "astro": {"sunrise": "2026-10-29T06:30+08:00", "sunset": "2026-10-29T17:20+08:00"},
                        "daytime": {
                            "condition": {"text": "晴"},
                            "wind": {"direction": {"compass": "n"}, "speed": {"value": 2, "unit": "m/s"}, "scale": 2},
                            "precipitation": {"amount": {"value": 0, "unit": "mm"}, "probability": 0.1, "type": "none"},
                        },
                        "nighttime": {"condition": {"text": "多云"}},
                    }
                ],
            },
            days=7,
        )
        self.assertEqual(forecast.forecasts[0].date, "2026-10-29")
        self.assertEqual(forecast.forecasts[0].sunrise, "06:30")
        self.assertEqual(forecast.forecasts[0].precip_probability_percent, 10)
        self.assertIn("白天晴/夜间多云", forecast.summary)


if __name__ == "__main__":
    unittest.main()
