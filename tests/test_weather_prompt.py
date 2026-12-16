import json
import unittest
from datetime import date, datetime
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


class _FakeRawResponse:
    def __init__(self, body_bytes):
        self._body = body_bytes

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestNightSlotAndPlayback(unittest.TestCase):
    def test_resolve_schedule_night_slot_daily_and_cron_and_boundaries(self):
        # Weekday, weekend, and JP holiday all run at 21:00 JST
        for dt in [
            datetime(2026, 12, 16, 20, 45, tzinfo=generate.JST),  # Wed
            datetime(2026, 12, 19, 20, 45, tzinfo=generate.JST),  # Sat
            datetime(2026, 5, 4, 20, 45, tzinfo=generate.JST),    # Greenery Day
        ]:
            info = generate.resolve_schedule(now_jst=dt, forced_slot="night", scheduled_run=True)
            self.assertTrue(info["should_run"])
            self.assertEqual(info["slot"], "night")
            self.assertEqual(info["target_date"], dt.date())
            self.assertEqual(info["day_offset"], 0)
            self.assertEqual(info["scheduled_at"], f"{dt.date().isoformat()}T21:00:00+09:00")

        # Cron schedule "45 11 * * *" -> night
        cron_info = generate.resolve_schedule(
            now_jst=datetime(2026, 12, 16, 20, 45, tzinfo=generate.JST),
            event_name="schedule",
            triggered_cron="45 11 * * *",
            scheduled_run=True,
        )
        self.assertEqual(cron_info["slot"], "night")
        self.assertTrue(cron_info["should_run"])

        # Scheduled auto-inference boundaries
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 15, 59, tzinfo=generate.JST), scheduled_run=True)["slot"],
            "noon",
        )
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 16, 0, tzinfo=generate.JST), scheduled_run=True)["slot"],
            "night",
        )
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 21, 59, tzinfo=generate.JST), scheduled_run=True)["slot"],
            "night",
        )
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 22, 0, tzinfo=generate.JST), scheduled_run=True)["slot"],
            "midnight",
        )

        # Manual auto-inference boundaries & forced night
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 16, 59, tzinfo=generate.JST), scheduled_run=False)["slot"],
            "noon",
        )
        manual_night = generate.resolve_schedule(
            now_jst=datetime(2026, 12, 16, 17, 0, tzinfo=generate.JST),
            scheduled_run=False,
        )
        self.assertEqual(manual_night["slot"], "night")
        self.assertIsNone(manual_night["scheduled_at"])
        self.assertEqual(
            generate.resolve_schedule(now_jst=datetime(2026, 12, 16, 22, 0, tzinfo=generate.JST), scheduled_run=False)["slot"],
            "midnight",
        )
        forced_manual = generate.resolve_schedule(
            now_jst=datetime(2026, 12, 16, 9, 0, tzinfo=generate.JST),
            forced_slot="night",
            scheduled_run=False,
        )
        self.assertEqual(forced_manual["slot"], "night")
        self.assertIsNone(forced_manual["scheduled_at"])

    def test_resolve_weather_target_for_night_vs_other_slots(self):
        night_info = {"slot": "night", "target_date": date(2026, 12, 16), "day_offset": 0}
        self.assertEqual(generate.resolve_weather_target(night_info), (date(2026, 12, 17), 1))

        for slot_name in ("morning", "noon", "midnight"):
            info = {"slot": slot_name, "target_date": date(2026, 12, 16), "day_offset": 0}
            self.assertEqual(generate.resolve_weather_target(info), (date(2026, 12, 16), 0))

    def test_get_last_year_date_normal_and_leap_day(self):
        self.assertEqual(generate.get_last_year_date(date(2026, 12, 16)), (date(2025, 12, 16), False))
        self.assertEqual(generate.get_last_year_date(date(2028, 2, 29)), (date(2027, 2, 28), True))

    def test_extract_portal_current_events_from_html(self):
        html_doc = """
        <div class="mw-parser-output">
          <h2>2025年12月<span class="mw-editsection">[編集]</span></h2>
          <ul><li>※ 掲載例の注意書きです</li></ul>
          <h3>2025年12月20日</h3>
          <ul><li>遠すぎる日のイベントです。 - TBS</li></ul>
          <h3>2025年12月19日</h3>
          <ul><li>日銀が利上げを決定しました。<sup>[1]</sup> - テレ朝</li></ul>
          <h3>2025年12月16日</h3>
          <ul>
            <li>参議院本会議で補正予算が可決・成立しました。 - 日経新聞</li>
            <li>人気の展示イベントが開幕しました（英語版）。<sup>[要出典]</sup> - 共同</li>
          </ul>
          <h3>2025年12月15日</h3>
          <ul><li>上野動物園のパンダ返還が発表されました。 - テレ朝</li></ul>
          <h3>2025年12月1日</h3>
          <ul><li>新語・流行語大賞が発表されました。 - テレ朝</li></ul>
          <table class="navbox"><tr><td><ul><li>ナビゲーション項目です</li></ul></td></tr></table>
        </div>
        """
        exact, nearby = generate._extract_portal_current_events_from_html(html_doc, 2025, 12, 16)
        self.assertEqual(
            exact,
            [
                "参議院本会議で補正予算が可決・成立しました。",
                "人気の展示イベントが開幕しました。",
            ],
        )
        self.assertEqual(
            nearby,
            [
                {"date": date(2025, 12, 19), "text": "日銀が利上げを決定しました。"},
                {"date": date(2025, 12, 15), "text": "上野動物園のパンダ返還が発表されました。"},
            ],
        )

    def test_extract_year_month_events_from_html(self):
        html_doc = """
        <div class="mw-parser-output">
          <ul>
            <li>12月1日 - 月初の出来事テスト項目です。</li>
            <li>12月14日・15日 - 国際会議が都内で開催されました。</li>
            <li>12月14日 - 15日間の特別展が開幕しました。</li>
            <li>12月16日
              <dl><dd>→詳細は「補正予算」を参照</dd></dl>
              <ul>
                <li>2025年度補正予算が参院本会議で成立しました<sup>[12]</sup>。</li>
                <li>文化庁が伝統芸能の保存計画を公表しました。</li>
              </ul>
            </li>
            <li>12月17日 - 18日 - 年末の科学シンポジウムが行われました。</li>
            <li>12月22日 - 範囲外の日のイベントテストです。</li>
          </ul>
        </div>
        """
        exact, nearby = generate._extract_year_month_events_from_html(html_doc, 2025, 12, 16)
        self.assertEqual(
            exact,
            [
                "2025年度補正予算が参院本会議で成立しました。",
                "文化庁が伝統芸能の保存計画を公表しました。",
            ],
        )
        nearby_pairs = [(nb["date"], nb["text"]) for nb in nearby]
        self.assertIn((date(2025, 12, 14), "国際会議が都内で開催されました。"), nearby_pairs)
        self.assertIn((date(2025, 12, 15), "国際会議が都内で開催されました。"), nearby_pairs)
        self.assertIn((date(2025, 12, 14), "15日間の特別展が開幕しました。"), nearby_pairs)
        self.assertNotIn((date(2025, 12, 15), "15日間の特別展が開幕しました。"), nearby_pairs)
        self.assertIn((date(2025, 12, 17), "年末の科学シンポジウムが行われました。"), nearby_pairs)
        self.assertIn((date(2025, 12, 18), "年末の科学シンポジウムが行われました。"), nearby_pairs)
        self.assertTrue(all(nb["date"] not in (date(2025, 12, 1), date(2025, 12, 22)) for nb in nearby))

    def test_fetch_google_news_events_for_date_filters_jst_and_cleans(self):
        rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item><title>前日夜のニュース - 毎日新聞</title><pubDate>Mon, 15 Dec 2025 14:30:00 GMT</pubDate></item>
          <item><title>深夜0時台の国内ニュース - NHK</title><pubDate>Mon, 15 Dec 2025 15:30:00 GMT</pubDate></item>
          <item><title>【PR】広告記事タイトル - PR TIMES</title><pubDate>Tue, 16 Dec 2025 01:00:00 GMT</pubDate></item>
          <item><title>夕方の文化トピック発表 - 朝日新聞</title><pubDate>Tue, 16 Dec 2025 08:00:00 GMT</pubDate></item>
          <item><title>夕方の文化トピック発表 - 読売新聞</title><pubDate>Tue, 16 Dec 2025 09:00:00 GMT</pubDate></item>
          <item><title>翌日0時台のニュース - 時事通信</title><pubDate>Tue, 16 Dec 2025 15:30:00 GMT</pubDate></item>
        </channel></rss>
        """.encode("utf-8")

        captured = {}

        def fake_urlopen(req, timeout=10):
            captured["url"] = req.full_url
            return _FakeRawResponse(rss_xml)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            events = generate._fetch_google_news_events_for_date(date(2025, 12, 16), limit=5)

        self.assertIn("after%3A2025-12-15", captured["url"])
        self.assertIn("before%3A2025-12-17", captured["url"])
        self.assertEqual(events, ["深夜0時台の国内ニュース", "夕方の文化トピック発表"])

    def test_fetch_last_year_events_tiers_and_error_handling(self):
        requested_urls = []
        user_agents = []

        def fake_urlopen_sufficient(req, timeout=10):
            requested_urls.append(req.full_url)
            user_agents.append(req.headers.get("User-agent"))
            decoded_url = generate.urllib.parse.unquote(req.full_url)
            if "Portal:最近の出来事/2025年12月" in decoded_url:
                return _FakeHttpResponse({
                    "parse": {
                        "text": "<h3>2025年12月16日</h3><ul><li>ポータル出来事1件目です。 - TBS</li><li>ポータル出来事2件目です。 - テレ朝</li></ul>"
                    }
                })
            if "page=2025年の日本" in decoded_url and "prop=sections" in decoded_url:
                return _FakeHttpResponse({
                    "parse": {
                        "sections": [
                            {"line": "できごと", "number": "3", "index": "3"},
                            {"line": "12月", "number": "3.12", "index": "15"},
                        ]
                    }
                })
            if "page=2025年の日本" in decoded_url and "section=15" in decoded_url:
                return _FakeHttpResponse({
                    "parse": {
                        "text": "<ul><li>12月16日 - 日本記事3件目の出来事です。</li><li>12月15日 - 前日の日本記事です。</li></ul>"
                    }
                })
            raise AssertionError(f"Unexpected fallback fetch: {decoded_url}")

        with patch("urllib.request.urlopen", side_effect=fake_urlopen_sufficient):
            result = generate.fetch_last_year_events(date(2026, 12, 16))

        self.assertEqual(result["reference_date"], date(2025, 12, 16))
        self.assertFalse(result["is_leap_fallback"])
        self.assertEqual(
            result["exact_events"],
            ["ポータル出来事1件目です。", "ポータル出来事2件目です。", "日本記事3件目の出来事です。"],
        )
        self.assertEqual(len(result["nearby_events"]), 1)
        self.assertTrue(all(ua == generate.WIKIPEDIA_USER_AGENT for ua in user_agents))

        # Tier 3 & Tier 4 fallback when Tier 1 & 2 have < 3 exact events
        def fake_urlopen_sparse(req, timeout=10):
            decoded_url = generate.urllib.parse.unquote(req.full_url)
            if "Portal:最近の出来事/2025年12月" in decoded_url:
                return _FakeHttpResponse({"parse": {"text": "<h3>2025年12月16日</h3><ul><li>ポータル1件のみです。</li></ul>"}})
            if "page=2025年の日本" in decoded_url and "prop=sections" in decoded_url:
                return _FakeHttpResponse({"parse": {"sections": []}})
            if "page=2025年&" in decoded_url and "prop=sections" in decoded_url:
                return _FakeHttpResponse({
                    "parse": {"sections": [{"line": "できごと", "number": "2", "index": "2"}, {"line": "12月", "number": "2.12", "index": "14"}]}
                })
            if "page=2025年&" in decoded_url and "section=14" in decoded_url:
                return _FakeHttpResponse({"parse": {"text": "<ul><li>12月16日 - 世界の出来事2件目です。</li></ul>"}})
            if "news.google.com/rss/search" in decoded_url:
                rss = (
                    "<rss><channel><item><title>補完ニュース3件目 - 共同通信</title>"
                    "<pubDate>Tue, 16 Dec 2025 06:00:00 GMT</pubDate></item></channel></rss>"
                ).encode("utf-8")
                return _FakeRawResponse(rss)
            raise AssertionError(f"Unexpected URL: {decoded_url}")

        with patch("urllib.request.urlopen", side_effect=fake_urlopen_sparse):
            sparse_res = generate.fetch_last_year_events(date(2026, 12, 16))
        self.assertEqual(
            sparse_res["exact_events"],
            ["ポータル1件のみです。", "世界の出来事2件目です。", "補完ニュース3件目"],
        )

        # Total failure must not raise
        with patch("urllib.request.urlopen", side_effect=OSError("network down")):
            empty_res = generate.fetch_last_year_events(date(2026, 12, 16))
        self.assertEqual(empty_res["exact_events"], [])
        self.assertEqual(empty_res["nearby_events"], [])

    def test_build_prompt_night_slot_variants(self):
        weather_info = {"text": "晴れ", "icon": "☀️", "max": 13, "min": 4, "rain": 10}

        # 1. Exact events
        prompt_exact = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="night",
            target_date=date(2026, 12, 16),
            last_year_events={
                "reference_date": date(2025, 12, 16),
                "is_leap_fallback": False,
                "exact_events": ["2025年度補正予算が成立しました。", "文化イベントが開幕しました。"],
                "nearby_events": [],
            },
        )
        self.assertIn("夜9時のニュース番組", prompt_exact)
        self.assertIn("明日（12月17日）の天気予報:", prompt_exact)
        self.assertIn("去年の同じ日付（2025年12月16日）の出来事候補:", prompt_exact)
        self.assertIn("2025年度補正予算が成立しました。", prompt_exact)
        self.assertIn("去年の同じ日付の出来事を振り返るプレイバックコメント", prompt_exact)
        self.assertIn("一般の記念日トリビア（「今日は何の日」・祝日・歳時記の豆知識）や1日の天気の振り返りコメントは話さないこと", prompt_exact)

        # 2. Nearby-only fallback
        prompt_nearby = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="night",
            target_date=date(2026, 12, 16),
            last_year_events={
                "reference_date": date(2025, 12, 16),
                "is_leap_fallback": False,
                "exact_events": [],
                "nearby_events": [{"date": date(2025, 12, 15), "text": "上野のパンダ返還が発表されました。"}],
            },
        )
        self.assertIn("去年のこの時期（前後数日）の出来事候補:", prompt_nearby)
        self.assertIn("2025年12月15日: 上野のパンダ返還が発表されました。", prompt_nearby)
        self.assertIn("同じ日付とは断定せず実際の日付で振り返る表現", prompt_nearby)

        # 3. Empty fallback
        prompt_empty = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="night",
            target_date=date(2026, 12, 16),
            last_year_events=None,
        )
        self.assertIn("明日（12月17日）の天気予報:", prompt_empty)
        self.assertIn("特定のニュース・事件・出来事・日付を創作・推測せず", prompt_empty)

        # 4. Leap-day fallback (2028-02-29 -> 2027-02-28)
        prompt_leap = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="night",
            target_date=date(2028, 2, 29),
            last_year_events={
                "reference_date": date(2027, 2, 28),
                "is_leap_fallback": True,
                "exact_events": ["2月末の文化催事が開催されました。"],
                "nearby_events": [],
            },
        )
        self.assertIn("明日（3月1日）の天気予報:", prompt_leap)
        self.assertIn("去年の2月末（2027年2月28日・うるう日フォールバック）の出来事候補:", prompt_leap)
        self.assertIn("去年は2月29日がなかったことに軽く触れつつ", prompt_leap)

        # 5. Plain list input compatibility
        prompt_list = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="night",
            target_date=date(2026, 12, 16),
            last_year_events=["リスト形式の出来事です。"],
        )
        self.assertIn("去年の同じ日付（2025年12月16日）の出来事候補:", prompt_list)
        self.assertIn("リスト形式の出来事です。", prompt_list)


if __name__ == "__main__":
    unittest.main()
