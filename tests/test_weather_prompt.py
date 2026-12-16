import json
import unittest
from datetime import date
from unittest.mock import patch

import generate


class _FakeHttpResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestWeatherPromptAndFetch(unittest.TestCase):
    def test_morning_slot_includes_trivia_and_ignores_previous_weather(self):
        weather_info = {"text": "晴れ", "icon": "☀️", "max": 14, "min": 5, "rain": 10}
        prev_weather = {"text": "雨", "icon": "☔", "max": 11, "min": 7, "rain": 80}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="morning",
            target_date=date(2026, 12, 16),
            previous_weather_info=prev_weather,
        )

        self.assertIn("5. casterからお天気コーナー", prompt)
        self.assertIn("短いトリビア（豆知識）", prompt)
        self.assertIn("12月16日", prompt)
        self.assertNotIn("先ほど終えた1日", prompt)
        self.assertNotIn("振り返り用", prompt)
        self.assertIn("今日の天気:\n天気=晴れ, 最高気温=14℃, 最低気温=5℃, 降水確率=10%", prompt)

    def test_noon_slot_includes_trivia(self):
        weather_info = {"text": "曇り", "icon": "☁️", "max": 15, "min": 8, "rain": 30}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="noon",
            target_date=date(2026, 12, 20),
        )

        self.assertIn("5. casterからお天気コーナー", prompt)
        self.assertIn("短いトリビア（豆知識）", prompt)
        self.assertIn("12月20日", prompt)
        self.assertNotIn("先ほど終えた1日", prompt)

    def test_midnight_slot_with_previous_weather_reflects_day_and_forbids_trivia(self):
        weather_info = {"text": "晴れ時々曇り", "icon": "⛅", "max": 12, "min": 4, "rain": 20}
        prev_weather = {"text": "雨", "icon": "☔", "max": 10, "min": 6, "rain": 75}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="midnight",
            target_date=date(2026, 12, 16),
            previous_weather_info=prev_weather,
        )

        self.assertIn("5. casterからお天気コーナー", prompt)
        self.assertIn("これから迎える1日（12月16日）の天気予報:", prompt)
        self.assertIn("天気=晴れ時々曇り, 最高気温=12℃, 最低気温=4℃, 降水確率=20%", prompt)
        self.assertIn("先ほど終えた1日（12月15日）の天気（振り返り用）:", prompt)
        self.assertIn("天気=雨, 最高気温=10℃, 最低気温=6℃, 降水確率=75%", prompt)
        self.assertIn("1日の天気を振り返りながら、お天気お姉さんらしいほっこりした話題のコメント", prompt)
        self.assertIn("日付にまつわるトリビア（今日は何の日・記念日・祝日・歳時記の豆知識）は話さないこと", prompt)
        self.assertNotIn("短いトリビア（豆知識）", prompt)

    def test_midnight_slot_without_previous_weather_fallback(self):
        weather_info = {"text": "快晴", "icon": "☀️", "max": 13, "min": 3, "rain": 0}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="midnight",
            target_date=date(2026, 12, 16),
            previous_weather_info=None,
        )

        self.assertIn("5. casterからお天気コーナー", prompt)
        self.assertIn("今日の天気:\n天気=快晴, 最高気温=13℃, 最低気温=3℃, 降水確率=0%", prompt)
        self.assertNotIn("先ほど終えた1日", prompt)
        self.assertIn("お天気お姉さんらしいほっこりした話題のコメント", prompt)
        self.assertIn("日付にまつわるトリビア（今日は何の日・記念日・祝日・歳時記の豆知識）は話さないこと", prompt)
        self.assertNotIn("短いトリビア（豆知識）", prompt)

    def test_midnight_slot_with_previous_weather_none_rain(self):
        weather_info = {"text": "晴れ", "icon": "☀️", "max": 12, "min": 4, "rain": 10}
        prev_weather = {"text": "曇り", "icon": "☁️", "max": 11, "min": 5, "rain": None}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="midnight",
            target_date=date(2026, 12, 16),
            previous_weather_info=prev_weather,
        )

        self.assertIn("先ほど終えた1日（12月15日）の天気（振り返り用）:", prompt)
        self.assertIn("天気=曇り, 最高気温=11℃, 最低気温=5℃", prompt)
        self.assertNotIn("None%", prompt)
        prev_section = prompt.split("先ほど終えた1日（12月15日）の天気（振り返り用）:")[1].split("\n\n")[0]
        self.assertNotIn("降水確率", prev_section)

    def test_fetch_weather_3day_with_time_2345_and_0005(self):
        payload = {
            "daily": {
                "time": ["2026-12-15", "2026-12-16", "2026-12-17"],
                "weather_code": [3, 61, 0],
                "temperature_2m_max": [11.4, 12.6, 15.2],
                "temperature_2m_min": [5.2, 6.8, 4.1],
                "precipitation_probability_max": [20, 80, 10],
            }
        }

        # 23:45 run on 2026-12-16 -> day_offset=1, target_date=2026-12-17
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload)):
            current, previous = generate.fetch_weather(
                day_offset=1,
                target_date=date(2026, 12, 17),
                include_previous=True,
            )
        self.assertEqual(current, {"text": "快晴", "icon": "☀️", "max": 15, "min": 4, "rain": 10})
        self.assertEqual(previous, {"text": "雨", "icon": "☔", "max": 13, "min": 7, "rain": 80})

        # 00:05 run on 2026-12-16 -> day_offset=0, target_date=2026-12-16
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload)):
            current, previous = generate.fetch_weather(
                day_offset=0,
                target_date=date(2026, 12, 16),
                include_previous=True,
            )
        self.assertEqual(current, {"text": "雨", "icon": "☔", "max": 13, "min": 7, "rain": 80})
        self.assertEqual(previous, {"text": "晴れ時々曇り", "icon": "⛅", "max": 11, "min": 5, "rain": 20})

    def test_fetch_weather_legacy_single_dict_and_2day_without_time(self):
        payload_3day = {
            "daily": {
                "time": ["2026-12-15", "2026-12-16", "2026-12-17"],
                "weather_code": [3, 0, 61],
                "temperature_2m_max": [11.0, 14.2, 12.0],
                "temperature_2m_min": [4.0, 5.1, 6.0],
                "precipitation_probability_max": [20, 10, 70],
            }
        }
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload_3day)):
            current = generate.fetch_weather(day_offset=0)
        self.assertEqual(current, {"text": "快晴", "icon": "☀️", "max": 14, "min": 5, "rain": 10})

        payload_2day_no_time = {
            "daily": {
                "weather_code": [0, 61],
                "temperature_2m_max": [14.4, 12.1],
                "temperature_2m_min": [5.0, 6.9],
                "precipitation_probability_max": [10, 75],
            }
        }
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload_2day_no_time)):
            day0 = generate.fetch_weather(day_offset=0)
        self.assertEqual(day0, {"text": "快晴", "icon": "☀️", "max": 14, "min": 5, "rain": 10})

        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload_2day_no_time)):
            day1, prev1 = generate.fetch_weather(day_offset=1, include_previous=True)
        self.assertEqual(day1, {"text": "雨", "icon": "☔", "max": 12, "min": 7, "rain": 75})
        self.assertEqual(prev1, {"text": "快晴", "icon": "☀️", "max": 14, "min": 5, "rain": 10})

    def test_fetch_weather_handles_none_fields_in_previous_day(self):
        payload_none_rain = {
            "daily": {
                "time": ["2026-12-15", "2026-12-16", "2026-12-17"],
                "weather_code": [1, 0, 3],
                "temperature_2m_max": [12.0, 14.0, 13.0],
                "temperature_2m_min": [4.0, 5.0, 6.0],
                "precipitation_probability_max": [None, 10, 30],
            }
        }
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload_none_rain)):
            current, previous = generate.fetch_weather(
                day_offset=0,
                target_date=date(2026, 12, 16),
                include_previous=True,
            )
        self.assertEqual(current["rain"], 10)
        self.assertIsNotNone(previous)
        self.assertIsNone(previous["rain"])
        self.assertEqual(previous["text"], "晴れ時々曇り")

        payload_none_temp = {
            "daily": {
                "time": ["2026-12-15", "2026-12-16", "2026-12-17"],
                "weather_code": [1, 0, 3],
                "temperature_2m_max": [None, 14.0, 13.0],
                "temperature_2m_min": [4.0, 5.0, 6.0],
                "precipitation_probability_max": [20, 10, 30],
            }
        }
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(payload_none_temp)):
            current, previous = generate.fetch_weather(
                day_offset=0,
                target_date=date(2026, 12, 16),
                include_previous=True,
            )
        self.assertEqual(current["max"], 14)
        self.assertIsNone(previous)


if __name__ == "__main__":
    unittest.main()
