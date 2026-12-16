import types
import unittest
from datetime import date
from unittest.mock import patch

import generate


class TestSportsNews(unittest.TestCase):
    def test_fetch_nhk_sports_news_cleans_html_dedupes_and_limits(self):
        fake_feed = types.SimpleNamespace(
            entries=[
                {"title": "総合ニュースと重複見出し", "summary": "<p>重複記事です</p>"},
                {
                    "title": "  サッカー日本代表 &amp; W杯予選  ",
                    "summary": "<p>日本代表が<strong>快勝</strong>しました。\n詳細は次の通りです。</p>",
                },
                {
                    "title": "サッカー日本代表 & W杯予選",
                    "summary": "同一フィード内の重複見出し",
                },
                {
                    "title": "NBA八村が14得点",
                    "description": "延長戦で4連敗となりました。",
                },
                {
                    "title": "スキージャンプW杯で小林が初勝利",
                    "summary": "ドイツ大会で今シーズン初勝利をあげました。",
                },
            ]
        )

        with patch("feedparser.parse", return_value=fake_feed) as mock_parse:
            items = generate.fetch_nhk_sports_news(
                limit=2,
                exclude_titles=["総合ニュースと重複見出し"],
            )

        mock_parse.assert_called_once_with(generate.NHK_SPORTS_RSS_URL)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "サッカー日本代表 & W杯予選")
        self.assertEqual(items[0]["summary"], "日本代表が 快勝 しました。 詳細は次の通りです。")
        self.assertEqual(items[1]["title"], "NBA八村が14得点")
        self.assertEqual(items[1]["summary"], "延長戦で4連敗となりました。")

    def test_fetch_nhk_sports_news_handles_exception(self):
        with patch("feedparser.parse", side_effect=RuntimeError("network error")):
            items = generate.fetch_nhk_sports_news(limit=5, exclude_titles=[])
        self.assertEqual(items, [])

    def test_sports_abbreviations_normalization(self):
        sample = "サッカーW杯やNBA、MLB、NPB、WBC、MVP、FIFA、Jリーグ、Bリーグの話題"
        normalized = generate.normalize_reading(sample)
        self.assertIn("ワールドカップ", normalized)
        self.assertIn("エヌビーエー", normalized)
        self.assertIn("エムエルビー", normalized)
        self.assertIn("エヌピービー", normalized)
        self.assertIn("ダブリュービーシー", normalized)
        self.assertIn("エムブイピー", normalized)
        self.assertIn("フィファ", normalized)
        self.assertIn("ジェイリーグ", normalized)
        self.assertIn("ビーリーグ", normalized)

        irodori_text = generate.normalize_text_for_irodori("『W杯』・NBAでMVP")
        self.assertEqual(irodori_text, "ワールドカップ、エヌビーエーでエムブイピー")

    def test_build_prompt_with_sports_candidates(self):
        weather_info = {"text": "晴れ", "max": 16, "min": 7, "rain": 10}
        sports_news = [
            {"title": "Jリーグ開幕戦", "summary": "開幕節で熱戦が繰り広げられました。"},
            {"title": "NBA八村が14得点", "summary": "スパーズ戦で14得点を記録しました。"},
            {"title": "スキーW杯で初優勝", "summary": "ドイツ大会で優勝を飾りました。"},
        ]
        prompt = generate.build_prompt(
            ["総合ニュース1", "総合ニュース2", "総合ニュース3"],
            weather_info,
            [{"keyword": "朝活", "traffic": "10K+", "news": []}],
            slot="morning",
            target_date=date(2026, 12, 15),
            sports_news=sports_news,
        )

        self.assertIn("スポーツニュース候補（NHKスポーツ）", prompt)
        self.assertIn("Jリーグ開幕戦 / リード: 開幕節で熱戦が繰り広げられました。", prompt)
        self.assertIn('scene: "sports"', prompt)
        self.assertIn("キャスター単独パート", prompt)
        self.assertIn("コメンテーター注目パート", prompt)
        self.assertIn("私が今注目しているのは", prompt)
        self.assertIn("この試合で注目なのが", prompt)
        self.assertIn("〇〇選手に注目しているのですが", prompt)
        self.assertIn("勝敗・スコア・順位・選手名・チーム名", prompt)

    def test_build_prompt_without_sports_candidates(self):
        weather_info = {"text": "晴れ", "max": 16, "min": 7, "rain": 10}
        prompt = generate.build_prompt(
            ["総合ニュース1"],
            weather_info,
            [],
            slot="noon",
            target_date=date(2026, 12, 15),
            sports_news=[],
        )
        self.assertIn("今回は省略", prompt)
        self.assertIn('"sports" は空配列 []', prompt)

    def test_normalize_script_data_normalizes_indices_and_scenes(self):
        raw = {
            "sports": [
                {"category": "サッカー", "title": "記事1", "summary": "要約1", "presenter": "caster"},
                {"category": "NBA", "title": "記事2", "summary": "要約2", "presenter": "caster"},
                {"category": "スキー", "title": "記事3", "summary": "要約3", "presenter": "commentator"},
                {"category": "野球", "title": "記事4", "summary": "要約4", "presenter": "caster"},
            ],
            "sns_trend": {"keyword": "#トレンド", "summary": "話題のまとめ"},
            "lines": [
                {"speaker": "caster", "scene": "studio", "emotion": "happy", "sports_index": 0, "text": "挨拶", "reading": "あいさつ"},
                {"speaker": "caster", "scene": "sports", "emotion": "neutral", "sports_index": 0, "text": "記事1", "reading": "きじ1"},
                {"speaker": "caster", "scene": "sports", "emotion": "neutral", "sports_index": True, "text": "記事1続き", "reading": "きじ1つづき"},
                {"speaker": "caster", "scene": "sports", "emotion": "neutral", "sports_index": 99, "text": "記事1補足", "reading": "きじ1ほそく"},
                {"speaker": "commentator", "scene": "sports", "emotion": "happy", "text": "注目記事", "reading": "ちゅうもくきじ"},
                {"speaker": "commentator", "scene": "sns_trend", "emotion": "happy", "sports_index": 2, "text": "SNS締め", "reading": "しめ"},
            ],
        }

        sns_trend, lines, sports_articles, economy_articles = generate.normalize_script_data(
            raw, has_sports_source=True
        )
        self.assertEqual(sns_trend, {"keyword": "#トレンド", "summary": "話題のまとめ"})
        self.assertEqual(economy_articles, [])
        self.assertEqual(len(sports_articles), 3)
        self.assertTrue(all(a["source"] == "NHK スポーツ" for a in sports_articles))

        self.assertNotIn("sports_index", lines[0])
        self.assertEqual(lines[1]["sports_index"], 0)
        # bool True and out-of-range 99 should fall back to last_sports_idx (0), not 1
        self.assertEqual(lines[2]["sports_index"], 0)
        self.assertEqual(lines[3]["sports_index"], 0)
        # Commentator without sports_index resolves to commentator article (index 2)
        self.assertEqual(lines[4]["sports_index"], 2)
        # sns_trend forces caster and strips sports_index
        self.assertEqual(lines[5]["speaker"], "caster")
        self.assertNotIn("sports_index", lines[5])

    def test_normalize_script_data_drops_sports_when_unavailable(self):
        raw = {
            "sports": [{"category": "サッカー", "title": "記事1", "summary": "要約1", "presenter": "caster"}],
            "sns_trend": {"keyword": "#朝活", "summary": "まとめ"},
            "lines": [
                {"speaker": "caster", "scene": "studio", "emotion": "happy", "text": "挨拶", "reading": "あいさつ"},
                {"speaker": "caster", "scene": "sports", "emotion": "neutral", "sports_index": 0, "text": "スポーツ", "reading": "すぽーつ"},
                {"speaker": "caster", "scene": "sns_trend", "emotion": "happy", "text": "締め", "reading": "しめ"},
            ],
        }

        _, lines, sports_articles, economy_articles = generate.normalize_script_data(
            raw, has_sports_source=False
        )
        self.assertEqual(sports_articles, [])
        self.assertEqual(economy_articles, [])
        self.assertEqual([ln["scene"] for ln in lines], ["studio", "sns_trend"])


if __name__ == "__main__":
    unittest.main()
