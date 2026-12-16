import types
import unittest
from datetime import date
from unittest.mock import patch

import generate


class TestEconomyNews(unittest.TestCase):
    def test_fetch_economy_news_round_robin_cleans_filters_and_dedupes(self):
        long_summary = "あ" * 240
        feed_map = {
            "https://feed1.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "[PR] お得なキャンペーン", "summary": "広告"},
                    {"title": "【PR】クラウド導入ウェビナー", "summary": "広告2"},
                    {"title": "総合ニュースと重複", "summary": "除外される記事"},
                    {"title": "  生成AI新モデル &amp; 企業活用  ", "summary": f"<p>{long_summary}</p>"},
                    {"title": "AI半導体投資が拡大", "summary": "2本目の記事です。"},
                ]
            ),
            "https://feed2.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "自律型ロボットが工場に導入", "description": "省人化に貢献します。"},
                    {"title": "生成AI新モデル & 企業活用", "summary": "重複見出しなので除外"},
                    {"title": "PR: 特別企画", "summary": "広告3"},
                    {"title": "次世代ドローン実証開始", "summary": "物流向けテストです。"},
                ]
            ),
            "https://feed3.example/rss": types.SimpleNamespace(
                entries=[
                    {"title": "新型モバイルPCが発表", "summary": "AIチップ搭載モデル。"},
                ]
            ),
        }

        feeds = [
            ("ITmedia AI+", "https://feed1.example/rss"),
            ("CNET Japan", "https://feed2.example/rss"),
            ("PC Watch", "https://feed3.example/rss"),
        ]

        with patch("feedparser.parse", side_effect=lambda url: feed_map[url]):
            items = generate.fetch_economy_news(
                limit=5,
                per_feed_limit=2,
                exclude_titles=["総合ニュースと重複"],
                feeds=feeds,
            )

        self.assertEqual(len(items), 5)
        self.assertEqual(
            [(x["source"], x["title"]) for x in items],
            [
                ("ITmedia AI+", "生成AI新モデル & 企業活用"),
                ("CNET Japan", "自律型ロボットが工場に導入"),
                ("PC Watch", "新型モバイルPCが発表"),
                ("ITmedia AI+", "AI半導体投資が拡大"),
                ("CNET Japan", "次世代ドローン実証開始"),
            ],
        )
        self.assertEqual(len(items[0]["summary"]), 220)
        self.assertTrue(items[0]["summary"].endswith("…"))

    def test_fetch_economy_news_partial_and_total_failure(self):
        feeds = [
            ("Broken Feed", "https://broken.example/rss"),
            ("Healthy Feed", "https://healthy.example/rss"),
        ]

        def fake_parse(url):
            if "broken" in url:
                raise RuntimeError("timeout")
            return types.SimpleNamespace(
                entries=[{"title": "新型ロボット登場", "summary": "解説リード"}]
            )

        with patch("feedparser.parse", side_effect=fake_parse):
            items = generate.fetch_economy_news(limit=8, feeds=feeds)
        self.assertEqual(
            items,
            [{"title": "新型ロボット登場", "summary": "解説リード", "source": "Healthy Feed"}],
        )

        with patch("feedparser.parse", side_effect=RuntimeError("all down")):
            empty_items = generate.fetch_economy_news(limit=8, feeds=feeds)
        self.assertEqual(empty_items, [])

    def test_economy_abbreviations_normalization(self):
        sample = "DX・EV・PC・OS・GPU・CPU・API・LLM・CES・VR・AR・IoT・5G・6GとiOSやmacOS・25GB"
        normalized = generate.normalize_reading(sample)
        self.assertIn("ディーエックス", normalized)
        self.assertIn("イーブイ", normalized)
        self.assertIn("ピーシー", normalized)
        self.assertIn("オーエス", normalized)
        self.assertIn("ジーピーユー", normalized)
        self.assertIn("シーピーユー", normalized)
        self.assertIn("エーピーアイ", normalized)
        self.assertIn("エルエルエム", normalized)
        self.assertIn("シーイーエス", normalized)
        self.assertIn("ブイアール", normalized)
        self.assertIn("エーアール", normalized)
        self.assertIn("アイオーティー", normalized)
        self.assertIn("ファイブジー", normalized)
        self.assertIn("シックスジー", normalized)
        # Ensure compound words/units with adjacent letters or digits are preserved
        self.assertIn("iOS", normalized)
        self.assertIn("macOS", normalized)
        self.assertIn("25GB", normalized)

        irodori = generate.normalize_text_for_irodori("『LLM』・GPU・5G対応PC")
        self.assertEqual(irodori, "エルエルエム、ジーピーユー、ファイブジー対応ピーシー")

    def test_build_prompt_with_economy_candidates_and_order(self):
        weather_info = {"text": "晴れ", "max": 14, "min": 5, "rain": 10}
        economy_news = [
            {"title": "Googleが音楽生成AI発表", "summary": "部分編集に対応しました。", "source": "ITmedia AI+"},
            {"title": "自律型ドローン開発へ", "summary": "AIで群れを制御します。", "source": "CNET Japan"},
            {"title": "2027年もPC価格高止まりか", "summary": "AIサーバー需要が背景です。", "source": "GIZMODO JP"},
        ]
        sports_news = [
            {"title": "Jリーグ開幕", "summary": "熱戦。"},
            {"title": "NBA八村14得点", "summary": "延長惜敗。"},
            {"title": "スキーW杯初勝利", "summary": "ドイツ大会。"},
        ]
        prompt = generate.build_prompt(
            ["総合1", "総合2", "総合3"],
            weather_info,
            [{"keyword": "朝活", "traffic": "10K+", "news": []}],
            slot="morning",
            target_date=date(2026, 12, 16),
            sports_news=sports_news,
            economy_news=economy_news,
        )

        self.assertIn("経済・テックニュース候補:", prompt)
        self.assertIn("[ITmedia AI+] 見出し: Googleが音楽生成AI発表 / リード: 部分編集に対応しました。", prompt)
        self.assertIn('scene: "economy"', prompt)
        self.assertIn("economy_index", prompt)
        self.assertIn("2往復程度の短い討論・意見交換", prompt)
        self.assertIn("製品名・価格・スペック・企業名・数値", prompt)

        idx_general = prompt.index("2. 3件の総合ニュース")
        idx_economy = prompt.index("3. 【経済・テックニュースコーナー")
        idx_sports = prompt.index("4. 【スポーツニュースコーナー")
        idx_weather = prompt.index("5. casterからお天気コーナー")
        idx_sns = prompt.index("6. 【SNSトレンド")
        self.assertTrue(idx_general < idx_economy < idx_sports < idx_weather < idx_sns)

    def test_build_prompt_without_economy_candidates(self):
        weather_info = {"text": "晴れ", "max": 14, "min": 5, "rain": 10}
        prompt = generate.build_prompt(
            ["総合1"],
            weather_info,
            [],
            slot="morning",
            target_date=date(2026, 12, 16),
            sports_news=[],
            economy_news=[],
        )
        self.assertIn("経済・テックニュースコーナー（今回は省略）", prompt)
        self.assertIn('"economy" は空配列 []', prompt)

    def test_normalize_script_data_economy_articles_and_indices(self):
        raw = {
            "economy": [
                {"category": "生成AI", "title": "記事A", "summary": "要約A", "source": "ITmedia AI+"},
                {"category": "", "title": "記事B", "summary": "要約B", "source": ""},
                {"category": "ガジェット", "title": "記事C", "summary": "要約C", "source": "PC Watch"},
                {"category": "ロボット", "title": "記事D", "summary": "要約D", "source": "CNET Japan"},
            ],
            "sports": [
                {"category": "サッカー", "title": "スポーツ1", "summary": "S要約", "presenter": "caster"},
            ],
            "sns_trend": {"keyword": "#トレンド", "summary": "まとめ"},
            "lines": [
                {
                    "speaker": "caster",
                    "scene": "studio",
                    "emotion": "neutral",
                    "economy_index": 0,
                    "sports_index": 0,
                    "text": "挨拶",
                    "reading": "あいさつ",
                },
                {
                    "speaker": "caster",
                    "scene": "economy",
                    "emotion": "happy",
                    "economy_index": 1,
                    "sports_index": 0,
                    "text": "記事B",
                    "reading": "きじB",
                },
                {
                    "speaker": "weather",
                    "scene": "economy",
                    "emotion": "neutral",
                    "economy_index": True,
                    "text": "討論1",
                    "reading": "とうろん1",
                },
                {
                    "speaker": "commentator",
                    "scene": "economy",
                    "emotion": "neutral",
                    "economy_index": 99,
                    "text": "討論2",
                    "reading": "とうろん2",
                },
                {
                    "speaker": "caster",
                    "scene": "sports",
                    "emotion": "neutral",
                    "economy_index": 2,
                    "sports_index": 0,
                    "text": "スポーツ",
                    "reading": "すぽーつ",
                },
            ],
        }

        _, lines, sports_articles, economy_articles = generate.normalize_script_data(
            raw, has_sports_source=True, has_economy_source=True
        )
        self.assertEqual(len(economy_articles), 3)
        self.assertEqual(economy_articles[1]["category"], "AI・テック")
        self.assertEqual(economy_articles[1]["source"], "テック経済ニュース")
        self.assertEqual(len(sports_articles), 1)

        self.assertNotIn("economy_index", lines[0])
        self.assertNotIn("sports_index", lines[0])

        self.assertEqual(lines[1]["economy_index"], 1)
        self.assertNotIn("sports_index", lines[1])

        # Invalid speaker -> caster; bool True and out-of-range 99 -> last_economy_idx (1)
        self.assertEqual(lines[2]["speaker"], "caster")
        self.assertEqual(lines[2]["economy_index"], 1)
        self.assertEqual(lines[3]["economy_index"], 1)

        # Sports scene strips stray economy_index
        self.assertEqual(lines[4]["sports_index"], 0)
        self.assertNotIn("economy_index", lines[4])

    def test_normalize_script_data_drops_economy_when_unavailable(self):
        raw = {
            "economy": [
                {"category": "生成AI", "title": "記事A", "summary": "要約A", "source": "ITmedia AI+"},
            ],
            "sports": [
                {"category": "サッカー", "title": "S1", "summary": "S要約", "presenter": "caster"},
            ],
            "sns_trend": {"keyword": "#朝活", "summary": "まとめ"},
            "lines": [
                {"speaker": "caster", "scene": "studio", "emotion": "happy", "text": "挨拶", "reading": "あいさつ"},
                {"speaker": "caster", "scene": "economy", "emotion": "neutral", "economy_index": 0, "text": "経済", "reading": "けいざい"},
                {"speaker": "caster", "scene": "sports", "emotion": "neutral", "sports_index": 0, "text": "スポーツ", "reading": "すぽーつ"},
                {"speaker": "caster", "scene": "sns_trend", "emotion": "happy", "text": "締め", "reading": "しめ"},
            ],
        }

        _, lines, sports_articles, economy_articles = generate.normalize_script_data(
            raw, has_sports_source=True, has_economy_source=False
        )
        self.assertEqual(economy_articles, [])
        self.assertEqual(len(sports_articles), 1)
        self.assertEqual([ln["scene"] for ln in lines], ["studio", "sports", "sns_trend"])


if __name__ == "__main__":
    unittest.main()
