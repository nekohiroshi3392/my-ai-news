import json
import os
import tempfile
import unittest
from datetime import datetime

from generate import JST
from generate_time_signals import (
    DEFAULT_TIME_SIGNAL_HOURS,
    build_time_signal_items,
    format_time_signal_reading,
    format_time_signal_text,
    parse_hours_arg,
    write_manifest,
)


class TestGenerateTimeSignals(unittest.TestCase):
    def test_default_hours_count_and_values(self):
        self.assertEqual(
            DEFAULT_TIME_SIGNAL_HOURS,
            [1, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23],
        )
        self.assertEqual(len(DEFAULT_TIME_SIGNAL_HOURS), 14)

    def test_12_hour_text_and_readings(self):
        self.assertEqual(format_time_signal_text(1), "午前1時をお知らせします。")
        self.assertEqual(format_time_signal_text(9), "午前9時をお知らせします。")
        self.assertEqual(format_time_signal_text(12), "午後12時をお知らせします。")
        self.assertEqual(format_time_signal_text(16), "午後4時をお知らせします。")
        self.assertEqual(format_time_signal_text(20), "午後8時をお知らせします。")

        # Verify natural kanji-kana readings preserve pitch accent for 午前/午後 and hours
        self.assertEqual(format_time_signal_reading(4), "午前4時をお知らせします。")
        self.assertEqual(format_time_signal_reading(7), "午前7時をお知らせします。")
        self.assertEqual(format_time_signal_reading(9), "午前9時をお知らせします。")
        self.assertEqual(format_time_signal_reading(16), "午後4時をお知らせします。")
        self.assertEqual(format_time_signal_reading(19), "午後7時をお知らせします。")
        self.assertEqual(format_time_signal_reading(21), "午後9時をお知らせします。")

    def test_parse_hours_arg(self):
        self.assertEqual(parse_hours_arg("scheduled"), DEFAULT_TIME_SIGNAL_HOURS)
        self.assertEqual(parse_hours_arg("all"), list(range(24)))
        self.assertEqual(parse_hours_arg("9, 20, 9, 1"), [9, 20, 1])
        with self.assertRaises(ValueError):
            parse_hours_arg("24")
        with self.assertRaises(ValueError):
            parse_hours_arg("-1")

    def test_write_manifest(self):
        items = build_time_signal_items([1, 9, 20], speaker="caster")
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest_path = write_manifest(
                tmpdir,
                items,
                speaker="caster",
                holiday_years=2,
                now_jst=datetime(2026, 12, 13, 16, 0, 0, tzinfo=JST),
            )
            self.assertTrue(os.path.exists(manifest_path))
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)

        self.assertEqual(data["speaker"], "caster")
        self.assertEqual(list(data["hours"].keys()), ["1", "9", "20"])
        self.assertEqual(data["hours"]["20"]["audio"], "audio/time/20.wav")
        self.assertEqual(data["hours"]["20"]["text"], "午後8時をお知らせします。")
        self.assertIsInstance(data["holidays"], list)


if __name__ == "__main__":
    unittest.main()
