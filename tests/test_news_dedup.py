import json
import os
import tempfile
import types
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from unittest.mock import patch

import generate


class _FakeRawResponse:
    def __init__(self, body_bytes):
        self._body = body_bytes

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestNormalizationAndDuplicateMatching(unittest.TestCase):
    def test_normalize_url_strips_tracking_trailing_slash_and_fragment(self):
        u1 = generate._normalize_url(
            "HTTPS://Example.COM/news/article-1/?utm_source=rss&b=2&fbclid=xyz&a=1#section"
        )
        u2 = generate._normalize_url("https://example.com/news/article-1?a=1&b=2&gclid=999")
        self.assertEqual(u1, "https://example.com/news/article-1?a=1&b=2")
        self.assertEqual(u1, u2)
        self.assertEqual(generate._normalize_url("https://example.com/"), "https://example.com")
        self.assertEqual(generate._normalize_url("ftp://example.com/a"), "")
        self.assertEqual(generate._normalize_url("not a url"), "")

    def test_normalize_title_and_keyword_and_duplicate_matching(self):
        t1 = "【警察会見速報中】“私的訓練”死亡事件 5人を傷害容疑で逮捕"
        t2 = "陸自“私的訓練”死亡事件 元隊員と隊員 傷害容疑で5人逮捕"
        t3 = "【速報】東京と地方の税収格差是正 再配分する割合 約52％に引き上げへ"
        t4 = "東京と地方の税収格差是正　再配分する割合、約５２％に引き上げへ！"

        # Prefix tag + NFKC + punctuation normalization matches even with fuzzy=False
        self.assertTrue(generate._is_duplicate_title(t3, [t4], fuzzy=False))

        # Rewritten NHK title matches with fuzzy=True, while unrelated title does not
        self.assertTrue(generate._is_duplicate_title(t1, [t2], fuzzy=True))
        self.assertFalse(
            generate._is_duplicate_title(
                t3, ["安保3文書改定 自民と維新の作業チームが合意 あす閣議決定へ"], fuzzy=True
            )
        )

        # Default fuzzy=False must NOT falsely deduplicate Wikipedia numbered items
        self.assertFalse(
            generate._is_duplicate_title("ポータル出来事1件目です。", ["ポータル出来事2件目です。"])
        )

        self.assertEqual(generate._normalize_keyword_for_match("＃ＡＩ 規制 "), "ai規制")
        self.assertEqual(generate._normalize_keyword_for_match("#ai規制"), "ai規制")


class TestBroadcastHistoryLifecycle(unittest.TestCase):
    def test_filter_active_broadcasts_day_and_window_boundaries(self):
        now_jst = datetime(2026, 12, 17, 20, 45, tzinfo=generate.JST)
        target_today = date(2026, 12, 17)
        broadcasts = [
            {
                "id": "20261216-0745",
                "slot": "morning",
                "target_date": "2026-12-16",
                "generated_at": "2026-12-16T07:45:00+09:00",  # 37h ago, yesterday -> expired
                "headlines": [{"title": "昨日の朝ニュース", "link": ""}],
            },
            {
                "id": "20261216-2045",
                "slot": "night",
                "target_date": "2026-12-16",
                "generated_at": "2026-12-16T20:45:00+09:00",  # exactly 24h ago -> active
                "headlines": [{"title": "昨夜のニュース", "link": ""}],
            },
            {
                "id": "20261216-2345",
                "slot": "midnight",
                "target_date": "2026-12-17",
                "generated_at": "2026-12-16T23:45:00+09:00",  # 21h ago + same target_date -> active
                "headlines": [{"title": "深夜0時のニュース", "link": ""}],
            },
            {
                "id": "20261217-0745",
                "slot": "morning",
                "target_date": "2026-12-17",
                "generated_at": "2026-12-17T07:45:00+09:00",  # 13h ago -> active
                "headlines": [{"title": "今朝のニュース", "link": ""}],
            },
        ]

        active = generate.filter_active_broadcasts(
            broadcasts, now_jst=now_jst, target_date=target_today, window_hours=24
        )
        self.assertEqual(
            [b["id"] for b in active],
            ["20261216-2045", "20261216-2345", "20261217-0745"],
        )

        # Midnight run (2026-12-17 23:45 -> target_date 2026-12-18) still sees same-day night (3h) & morning (16h)
        midnight_now = datetime(2026, 12, 17, 23, 45, tzinfo=generate.JST)
        active_midnight = generate.filter_active_broadcasts(
            broadcasts, now_jst=midnight_now, target_date=date(2026, 12, 18), window_hours=24
        )
        self.assertEqual(
            [b["id"] for b in active_midnight],
            ["20261216-2345", "20261217-0745"],
        )

        # Disabled when window_hours <= 0
        self.assertEqual(
            generate.filter_active_broadcasts(
                broadcasts, now_jst=now_jst, target_date=target_today, window_hours=0
            ),
            [],
        )

    def test_load_broadcast_history_merges_remote_and_local_and_falls_back_to_script(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            local_hist_path = os.path.join(tmpdir, "history.json")
            local_script_path = os.path.join(tmpdir, "script.json")

            # 1. Merge local + remote, preferring richer entry on matching id
            with open(local_hist_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "version": 1,
                        "broadcasts": [
                            {
                                "id": "20261217-0745",
                                "slot": "morning",
                                "target_date": "2026-12-17",
                                "generated_at": "2026-12-17T07:45:00+09:00",
                                "headlines": [{"title": "ローカル見出し", "link": ""}],
                            }
                        ],
                    },
                    f,
                    ensure_ascii=False,
                )

            remote_payload = {
                "version": 1,
                "broadcasts": [
                    {
                        "id": "20261217-0745",
                        "slot": "morning",
                        "target_date": "2026-12-17",
                        "generated_at": "2026-12-17T07:45:00+09:00",
                        "headlines": [
                            {"title": "リモート見出し", "link": "https://news.web.nhk/a1"}
                        ],
                    },
                    {
                        "id": "20261216-2045",
                        "slot": "night",
                        "target_date": "2026-12-16",
                        "generated_at": "2026-12-16T20:45:00+09:00",
                        "headlines": [{"title": "昨夜見出し", "link": "https://news.web.nhk/a0"}],
                    },
                ],
            }

            requested_urls = []

            def fake_urlopen(req, timeout=10):
                requested_urls.append(req.full_url)
                return _FakeRawResponse(json.dumps(remote_payload).encode("utf-8"))

            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                loaded = generate.load_broadcast_history(
                    local_path=local_hist_path,
                    remote_url="https://nekohiroshi3392.github.io/my-ai-news/data/history.json",
                    local_script_path=local_script_path,
                )

            self.assertTrue(requested_urls[0].startswith(
                "https://nekohiroshi3392.github.io/my-ai-news/data/history.json?t="
            ))
            self.assertEqual([e["id"] for e in loaded], ["20261216-2045", "20261217-0745"])
            self.assertEqual(loaded[1]["headlines"][0]["link"], "https://news.web.nhk/a1")

            # 2. Remote history.json 404 -> falls back to remote script.json
            os.remove(local_hist_path)
            fallback_script = {
                "id": "20261216-2348",
                "slot": "midnight",
                "scheduled_at": "2026-12-17T00:00:00+09:00",
                "headlines": ["深夜ニュースA"],
                "economy": [{"title": "経済A", "source": "ITmedia AI+"}],
                "sports": [{"title": "スポーツA", "source": "NHK スポーツ"}],
                "sns_trend": {"keyword": "トレンドA"},
            }
            fb_urls = []

            def fake_urlopen_404(req, timeout=10):
                fb_urls.append(req.full_url)
                if "/history.json" in req.full_url:
                    raise urllib.error.HTTPError(
                        req.full_url, 404, "Not Found", hdrs=None, fp=None
                    )
                return _FakeRawResponse(json.dumps(fallback_script).encode("utf-8"))

            with patch("urllib.request.urlopen", side_effect=fake_urlopen_404):
                fb_loaded = generate.load_broadcast_history(
                    local_path=local_hist_path,
                    remote_url="https://nekohiroshi3392.github.io/my-ai-news/data/history.json",
                    local_script_path=local_script_path,
                )

            self.assertEqual(len(fb_urls), 2)
            self.assertIn("/script.json", fb_urls[1])
            self.assertEqual(len(fb_loaded), 1)
            self.assertEqual(fb_loaded[0]["target_date"], "2026-12-17")
            self.assertEqual(fb_loaded[0]["headlines"][0]["title"], "深夜ニュースA")
            self.assertEqual(fb_loaded[0]["sns_trend"]["keyword"], "トレンドA")

            # 3. Total network failure returns [] safely
            with patch("urllib.request.urlopen", side_effect=OSError("offline")):
                empty = generate.load_broadcast_history(
                    local_path=local_hist_path,
                    remote_url="https://nekohiroshi3392.github.io/my-ai-news/data/history.json",
                    local_script_path=local_script_path,
                )
            self.assertEqual(empty, [])

    def test_save_broadcast_history_prunes_old_and_replaces_same_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hist_path = os.path.join(tmpdir, "sub", "history.json")
            now_jst = datetime(2026, 12, 17, 21, 0, tzinfo=generate.JST)
            existing = [
                {
                    "id": "20261215-0800",
                    "slot": "morning",
                    "target_date": "2026-12-15",
                    "generated_at": "2026-12-15T08:00:00+09:00",  # 61h old -> pruned
                    "headlines": [{"title": "古いニュース", "link": ""}],
                },
                {
                    "id": "20261217-0745",
                    "slot": "morning",
                    "target_date": "2026-12-17",
                    "generated_at": "2026-12-17T07:45:00+09:00",
                    "headlines": [{"title": "朝の古い版", "link": ""}],
                },
            ]
            new_entry = {
                "id": "20261217-0745",
                "slot": "morning",
                "target_date": "2026-12-17",
                "generated_at": "2026-12-17T07:45:00+09:00",
                "headlines": [{"title": "朝の更新版", "link": "https://news.web.nhk/new"}],
            }

            saved = generate.save_broadcast_history(
                hist_path,
                existing,
                new_entry,
                now_jst=now_jst,
                retention_hours=48,
                max_broadcasts=24,
            )
            self.assertTrue(os.path.exists(hist_path))
            self.assertEqual(len(saved["broadcasts"]), 1)
            self.assertEqual(saved["broadcasts"][0]["headlines"][0]["title"], "朝の更新版")


class TestRssFetchersDeduplication(unittest.TestCase):
    def test_fetch_nhk_headline_items_uses_primary_when_sufficient_and_falls_back_when_depleted(self):
        primary_url = "https://nhk.example/cat0.xml"
        fb_urls = ["https://nhk.example/cat1.xml", "https://nhk.example/cat5.xml"]

        # 1. Primary has 3 fresh items -> fallback URLs are NOT fetched
        feed_sufficient = {
            primary_url: types.SimpleNamespace(
                entries=[
                    {"title": "既放送URLニュース", "link": "https://news.web.nhk/old1?utm_source=rss"},
                    {"title": "未放送ニュース1", "link": "https://news.web.nhk/n1"},
                    {"title": "未放送ニュース2", "link": "https://news.web.nhk/n2"},
                    {"title": "未放送ニュース3", "link": "https://news.web.nhk/n3"},
                ]
            )
        }
        called_urls = []

        def fake_parse_sufficient(url):
            called_urls.append(url)
            return feed_sufficient[url]

        with patch("feedparser.parse", side_effect=fake_parse_sufficient):
            items = generate.fetch_nhk_headline_items(
                limit=3,
                exclude_links={"https://news.web.nhk/old1"},
                primary_url=primary_url,
                fallback_urls=fb_urls,
            )
        self.assertEqual(called_urls, [primary_url])
        self.assertEqual([x["title"] for x in items], ["未放送ニュース1", "未放送ニュース2", "未放送ニュース3"])

        # 2. Primary has only 1 fresh item -> supplements round-robin from cat1 / cat5 and skips duplicates
        feed_depleted = {
            primary_url: types.SimpleNamespace(
                entries=[
                    {"title": "【速報】朝の事件続報", "link": "https://news.web.nhk/old_a"},
                    {"title": "主要ニュースA", "link": "https://news.web.nhk/main_a"},
                ]
            ),
            fb_urls[0]: types.SimpleNamespace(
                entries=[
                    {"title": "主要ニュースA", "link": "https://news.web.nhk/main_a"},  # dup of primary
                    {"title": "社会ニュースB", "link": "https://news.web.nhk/soc_b"},
                    {"title": "社会ニュースC", "link": "https://news.web.nhk/soc_c"},
                ]
            ),
            fb_urls[1]: types.SimpleNamespace(
                entries=[
                    {"title": "経済ニュースD", "link": "https://news.web.nhk/eco_d"},
                ]
            ),
        }
        with patch("feedparser.parse", side_effect=lambda u: feed_depleted[u]):
            items2 = generate.fetch_nhk_headline_items(
                limit=3,
                exclude_titles=["朝の事件続報"],
                primary_url=primary_url,
                fallback_urls=fb_urls,
            )
        self.assertEqual([x["title"] for x in items2], ["主要ニュースA", "社会ニュースB", "経済ニュースD"])

        # 3. Total exhaustion -> falls back to skipped items up to limit
        feed_all_old = {
            primary_url: types.SimpleNamespace(
                entries=[
                    {"title": "過去ニュース1", "link": "https://news.web.nhk/p1"},
                    {"title": "過去ニュース2", "link": "https://news.web.nhk/p2"},
                    {"title": "過去ニュース3", "link": "https://news.web.nhk/p3"},
                ]
            ),
            fb_urls[0]: types.SimpleNamespace(entries=[]),
            fb_urls[1]: types.SimpleNamespace(entries=[]),
        }
        with patch("feedparser.parse", side_effect=lambda u: feed_all_old[u]):
            items3 = generate.fetch_nhk_headline_items(
                limit=3,
                exclude_links={
                    "https://news.web.nhk/p1",
                    "https://news.web.nhk/p2",
                    "https://news.web.nhk/p3",
                },
                primary_url=primary_url,
                fallback_urls=fb_urls,
            )
        self.assertEqual([x["title"] for x in items3], ["過去ニュース1", "過去ニュース2", "過去ニュース3"])

    def test_fetch_economy_and_sports_exclude_history_and_never_restore_hard_excludes(self):
        eco_feeds = [
            ("ITmedia AI+", "https://eco1.example/rss"),
            ("CNET Japan", "https://eco2.example/rss"),
        ]
        eco_map = {
            "https://eco1.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "[PR] 広告", "link": "https://eco1.example/pr", "summary": "pr"},
                    {"title": "総合ニュースと重複記事", "link": "https://eco1.example/main", "summary": "dup"},
                    {"title": "前回のAI発表記事", "link": "https://eco1.example/old1", "summary": "old"},
                    {"title": "新しい生成AI記事1", "link": "https://eco1.example/new1", "summary": "new1"},
                ]
            ),
            "https://eco2.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "前回のロボット記事", "link": "https://eco2.example/old2", "summary": "old2"},
                    {"title": "新しいロボット記事2", "link": "https://eco2.example/new2", "summary": "new2"},
                    {"title": "新しいガジェット記事3", "link": "https://eco2.example/new3", "summary": "new3"},
                ]
            ),
        }

        with patch("feedparser.parse", side_effect=lambda u: eco_map[u]):
            eco_items = generate.fetch_economy_news(
                limit=10,
                per_feed_limit=5,
                exclude_titles=["総合ニュースと重複記事"],
                feeds=eco_feeds,
                history_titles=["前回のロボット記事"],
                history_links={"https://eco1.example/old1"},
                min_items=3,
            )
        # Sufficient (>= 3) fresh items -> zero history items restored
        self.assertEqual(
            [x["title"] for x in eco_items],
            ["新しい生成AI記事1", "新しいロボット記事2", "新しいガジェット記事3"],
        )

        # Depleted fresh (< min_items=3) -> supplements from history, NEVER from PR or hard exclude
        eco_sparse = {
            "https://eco1.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "[PR] 広告", "link": "https://eco1.example/pr", "summary": "pr"},
                    {"title": "総合と重複", "link": "https://eco1.example/hard", "summary": "hard"},
                    {"title": "過去経済A", "link": "https://eco1.example/old_a", "summary": "old"},
                    {"title": "新規経済1", "link": "https://eco1.example/new_1", "summary": "new"},
                ]
            ),
            "https://eco2.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "過去経済B", "link": "https://eco2.example/old_b", "summary": "old"},
                ]
            ),
        }
        with patch("feedparser.parse", side_effect=lambda u: eco_sparse[u]):
            eco_fb = generate.fetch_economy_news(
                limit=10,
                per_feed_limit=5,
                exclude_links={"https://eco1.example/hard"},
                feeds=eco_feeds,
                history_titles=["過去経済A", "過去経済B"],
                min_items=3,
            )
        self.assertEqual([x["title"] for x in eco_fb], ["新規経済1", "過去経済A", "過去経済B"])

        # Sports test: excludes history, falls back to min_items=3 only when < 3 fresh
        sports_feed = types.SimpleNamespace(
            entries=[
                {"title": "総合と重複スポーツ", "link": "https://nhk.jp/s_hard", "summary": "h"},
                {"title": "前回スポーツ1", "link": "https://nhk.jp/s_old1", "summary": "o1"},
                {"title": "前回スポーツ2", "link": "https://nhk.jp/s_old2", "summary": "o2"},
                {"title": "新規スポーツ1", "link": "https://nhk.jp/s_new1", "summary": "n1"},
            ]
        )
        with patch("feedparser.parse", return_value=sports_feed):
            sports_items = generate.fetch_nhk_sports_news(
                limit=8,
                exclude_links={"https://nhk.jp/s_hard"},
                history_links={"https://nhk.jp/s_old1", "https://nhk.jp/s_old2"},
                min_items=3,
            )
        self.assertEqual(
            [x["title"] for x in sports_items],
            ["新規スポーツ1", "前回スポーツ1", "前回スポーツ2"],
        )

    def test_fetch_sns_trends_scans_all_items_and_dedupes_keywords(self):
        rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0" xmlns:ht="https://trends.google.com/trending/rss">
          <channel>
            <item><title>朝活トレンド</title><ht:approx_traffic>50K+</ht:approx_traffic></item>
            <item><title>＃ＡＩ新機能</title><ht:approx_traffic>20K+</ht:approx_traffic></item>
            <item><title>昼の新トレンド</title><ht:approx_traffic>10K+</ht:approx_traffic></item>
          </channel>
        </rss>
        """.encode("utf-8")

        with patch("urllib.request.urlopen", return_value=_FakeRawResponse(rss_xml)):
            trends = generate.fetch_sns_trends(
                limit=2,
                history_keywords=["朝活トレンド", "#ai新機能"],
                min_items=1,
            )
        self.assertEqual([t["keyword"] for t in trends], ["昼の新トレンド"])

        # When all trends are in history, falls back to min_items=1
        with patch("urllib.request.urlopen", return_value=_FakeRawResponse(rss_xml)):
            trends_fb = generate.fetch_sns_trends(
                limit=2,
                history_keywords=["朝活トレンド", "#ai新機能", "昼の新トレンド"],
                min_items=1,
            )
        self.assertEqual([t["keyword"] for t in trends_fb], ["朝活トレンド"])


class TestSourceResolutionPromptAndDailySimulation(unittest.TestCase):
    def test_resolve_selected_source_items_uses_candidate_index_and_similarity_fallback(self):
        candidates = [
            {
                "title": "OpenAIが新しい推論モデルを発表、開発者向けAPIを提供",
                "summary": "詳細1",
                "source": "ITmedia AI+",
                "link": "https://itmedia.example/1",
            },
            {
                "title": "自律型ヒューマノイドロボットが物流倉庫で稼働開始",
                "summary": "詳細2",
                "source": "CNET Japan",
                "link": "https://cnet.example/2",
            },
        ]
        normalized_articles = [
            {"title": "画期的な推論AIが登場", "source": "ITmedia AI+", "summary": "要約", "category": "AI"},
            {"title": "物流倉庫で自律ロボットが稼働へ", "source": "CNET Japan", "summary": "要約", "category": "ロボット"},
        ]
        raw_items = [
            {"candidate_index": 0, "title": "画期的な推論AIが登場"},  # completely rewritten, resolved by index
            {"candidate_index": 99, "title": "物流倉庫で自律ロボットが稼働へ"},  # out of range -> similarity fallback
        ]

        resolved = generate.resolve_selected_source_items(raw_items, normalized_articles, candidates)
        self.assertEqual(resolved[0]["source_title"], candidates[0]["title"])
        self.assertEqual(resolved[0]["link"], "https://itmedia.example/1")
        self.assertEqual(resolved[1]["source_title"], candidates[1]["title"])
        self.assertEqual(resolved[1]["link"], "https://cnet.example/2")

    def test_build_prompt_includes_ids_and_conditional_recent_topics(self):
        weather_info = {"text": "晴れ", "max": 15, "min": 6, "rain": 10}
        eco = [{"title": "経済1", "summary": "概要1", "source": "ITmedia AI+"}]
        spo = [{"title": "スポーツ1", "summary": "概要S1"}]
        trends = [{"keyword": "話題1", "traffic": "10K+", "news": []}]

        prompt_no_hist = generate.build_prompt(
            ["総合1"],
            weather_info,
            trends,
            slot="morning",
            target_date=date(2026, 12, 17),
            sports_news=spo,
            economy_news=eco,
            recent_topics=[],
        )
        self.assertIn("- [ID:0] [ITmedia AI+] 見出し: 経済1 / リード: 概要1", prompt_no_hist)
        self.assertIn("- [ID:0] 見出し: スポーツ1 / リード: 概要S1", prompt_no_hist)
        self.assertIn('"candidate_index"', prompt_no_hist)
        self.assertNotIn("本日これまでの放送で既に取り上げた話題（重複禁止）:", prompt_no_hist)

        prompt_with_hist = generate.build_prompt(
            ["総合1"],
            weather_info,
            trends,
            slot="night",
            target_date=date(2026, 12, 17),
            sports_news=spo,
            economy_news=eco,
            recent_topics=["朝の総合ニュースA", "朝のAIニュースB"],
        )
        self.assertIn("本日これまでの放送で既に取り上げた話題（重複禁止）:", prompt_with_hist)
        self.assertIn("- 朝の総合ニュースA", prompt_with_hist)
        self.assertIn("別メディアの記事であっても重複して選ばないこと", prompt_with_hist)

    def test_end_to_end_three_slots_same_day_zero_duplicates(self):
        nhk_cat0 = [
            {"title": f"総合記事{i}", "link": f"https://news.web.nhk/cat0_{i}"}
            for i in range(1, 8)
        ]
        nhk_cat1 = [
            {"title": f"社会補完{i}", "link": f"https://news.web.nhk/cat1_{i}"}
            for i in range(1, 6)
        ]
        nhk_cat5 = [
            {"title": f"経済補完{i}", "link": f"https://news.web.nhk/cat5_{i}"}
            for i in range(1, 6)
        ]
        eco_entries = [
            {
                "title": f"テック経済ニュース{i}",
                "link": f"https://eco.example/art_{i}",
                "summary": f"概要{i}",
            }
            for i in range(1, 13)
        ]
        sports_entries = [
            {
                "title": f"スポーツ話題{i}",
                "link": f"https://sports.example/sp_{i}",
                "summary": f"試合概要{i}",
            }
            for i in range(1, 13)
        ]
        trend_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<rss version="2.0" xmlns:ht="https://trends.google.com/trending/rss"><channel>'
            + "".join(
                f"<item><title>トレンド{i}</title><ht:approx_traffic>10K+</ht:approx_traffic></item>"
                for i in range(1, 10)
            )
            + "</channel></rss>"
        ).encode("utf-8")

        def fake_feedparser(url):
            if url == generate.NHK_RSS_URL:
                return types.SimpleNamespace(entries=nhk_cat0)
            if url == generate.NHK_FALLBACK_RSS_URLS[0]:
                return types.SimpleNamespace(entries=nhk_cat1)
            if url == generate.NHK_FALLBACK_RSS_URLS[1]:
                return types.SimpleNamespace(entries=nhk_cat5)
            if url == generate.NHK_SPORTS_RSS_URL:
                return types.SimpleNamespace(entries=sports_entries)
            if url == generate.ECONOMY_RSS_FEEDS[0][1]:
                return types.SimpleNamespace(entries=eco_entries)
            return types.SimpleNamespace(entries=[])

        with tempfile.TemporaryDirectory() as tmpdir:
            hist_path = os.path.join(tmpdir, "history.json")
            existing_history = []
            seen_headline_links = []
            seen_economy_links = []
            seen_sports_links = []
            seen_trends = []

            slots_schedule = [
                ("morning", date(2026, 12, 17), datetime(2026, 12, 17, 7, 45, tzinfo=generate.JST)),
                ("night", date(2026, 12, 17), datetime(2026, 12, 17, 20, 45, tzinfo=generate.JST)),
                ("midnight", date(2026, 12, 18), datetime(2026, 12, 17, 23, 45, tzinfo=generate.JST)),
            ]

            for slot_name, t_date, now_dt in slots_schedule:
                active = generate.filter_active_broadcasts(
                    existing_history, now_jst=now_dt, target_date=t_date, window_hours=24
                )
                excl = generate.extract_history_exclusions(active)

                with patch("feedparser.parse", side_effect=fake_feedparser), patch(
                    "urllib.request.urlopen", return_value=_FakeRawResponse(trend_xml)
                ):
                    h_items = generate.fetch_nhk_headline_items(
                        limit=3,
                        exclude_titles=excl["titles"],
                        exclude_links=excl["links"],
                    )
                    h_titles = [h["title"] for h in h_items]
                    h_links = {h["link"] for h in h_items if h.get("link")}
                    eco_cands = generate.fetch_economy_news(
                        limit=16,
                        per_feed_limit=12,
                        exclude_titles=h_titles,
                        exclude_links=h_links,
                        feeds=[generate.ECONOMY_RSS_FEEDS[0]],
                        history_titles=excl["titles"],
                        history_links=excl["links"],
                    )
                    spo_cands = generate.fetch_nhk_sports_news(
                        limit=8,
                        exclude_titles=h_titles,
                        exclude_links=h_links,
                        history_titles=excl["titles"],
                        history_links=excl["links"],
                    )
                    trend_cands = generate.fetch_sns_trends(
                        limit=8, history_keywords=excl["trend_keywords"]
                    )

                raw_script = {
                    "economy": [
                        {
                            "candidate_index": i,
                            "category": "テック",
                            "title": f"{slot_name}用リライト経済{i}",
                            "summary": "要約",
                            "source": eco_cands[i]["source"],
                        }
                        for i in range(3)
                    ],
                    "sports": [
                        {
                            "candidate_index": i,
                            "category": "スポーツ",
                            "title": f"{slot_name}用リライトスポーツ{i}",
                            "summary": "要約",
                            "presenter": "commentator" if i == 2 else "caster",
                        }
                        for i in range(3)
                    ],
                    "sns_trend": {"keyword": trend_cands[0]["keyword"], "summary": "要約"},
                    "lines": [],
                }
                sns_trend, _, sports_art, economy_art = generate.normalize_script_data(raw_script)

                new_entry = generate.build_broadcast_history_entry(
                    program_id=now_dt.strftime("%Y%m%d-%H%M"),
                    slot=slot_name,
                    target_date=t_date,
                    generated_at=now_dt,
                    headline_items=h_items,
                    economy_articles=economy_art,
                    economy_candidates=eco_cands,
                    sports_articles=sports_art,
                    sports_candidates=spo_cands,
                    sns_trend=sns_trend,
                    trend_candidates=trend_cands,
                    raw_script_data=raw_script,
                )
                saved = generate.save_broadcast_history(
                    hist_path, existing_history, new_entry, now_jst=now_dt
                )
                existing_history = saved["broadcasts"]

                seen_headline_links.extend(h["link"] for h in new_entry["headlines"])
                seen_economy_links.extend(e["link"] for e in new_entry["economy"])
                seen_sports_links.extend(s["link"] for s in new_entry["sports"])
                seen_trends.append(new_entry["sns_trend"]["keyword"])

            self.assertEqual(len(seen_headline_links), 9)
            self.assertEqual(len(set(seen_headline_links)), 9)
            self.assertEqual(len(seen_economy_links), 9)
            self.assertEqual(len(set(seen_economy_links)), 9)
            self.assertEqual(len(seen_sports_links), 9)
            self.assertEqual(len(set(seen_sports_links)), 9)
            self.assertEqual(seen_trends, ["トレンド1", "トレンド2", "トレンド3"])


if __name__ == "__main__":
    unittest.main()
