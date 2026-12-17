import argparse
import base64
import difflib
import email.utils
import html
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import wave
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

try:
    import jpholiday
except ImportError:
    jpholiday = None

JST = timezone(timedelta(hours=9))
WEEKDAYS_JA = ["月", "火", "水", "木", "金", "土", "日"]

OUT_DIR = "public/data"
WEATHER_PAST_DAYS = 1
WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=34.3401&longitude=134.0434"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    f"&timezone=Asia%2FTokyo&past_days={WEATHER_PAST_DAYS}&forecast_days=2"
)
NHK_RSS_URL = "https://www.nhk.or.jp/rss/news/cat0.xml"
NHK_FALLBACK_RSS_URLS = [
    "https://www.nhk.or.jp/rss/news/cat1.xml",  # 社会
    "https://www.nhk.or.jp/rss/news/cat5.xml",  # 経済
    "https://www.nhk.or.jp/rss/news/cat4.xml",  # 政治
    "https://www.nhk.or.jp/rss/news/cat6.xml",  # 国際
    "https://www.nhk.or.jp/rss/news/cat3.xml",  # 科学・文化
    "https://www.nhk.or.jp/rss/news/cat2.xml",  # 暮らし
]
NHK_SPORTS_RSS_URL = "https://www.nhk.or.jp/rss/news/cat7.xml"
ECONOMY_RSS_FEEDS = [
    ("ITmedia AI+", "https://rss.itmedia.co.jp/rss/2.0/aiplus.xml"),
    ("CNET Japan", "https://feeds.japan.cnet.com/rss/cnet/all.rdf"),
    ("PC Watch", "https://pc.watch.impress.co.jp/data/rss/1.0/pcw/feed.rdf"),
    ("GIZMODO JP", "https://www.gizmodo.jp/index.xml"),
]
GOOGLE_TRENDS_RSS_URL = "https://trends.google.co.jp/trending/rss?geo=JP"
HT_NS = "https://trends.google.com/trending/rss"
WIKIPEDIA_API_URL = "https://ja.wikipedia.org/w/api.php"
WIKIPEDIA_USER_AGENT = "my-ai-news/1.0 (https://github.com/nekohiroshi3392/my-ai-news)"
GOOGLE_NEWS_SEARCH_RSS_URL = "https://news.google.com/rss/search"

def _parse_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ("1", "true", "yes", "on")


SCRIPT_MODEL = os.environ.get("SCRIPT_MODEL", "gemini-flash-latest")
TTS_MODEL = os.environ.get("TTS_MODEL", "gemini-3.8-flash-lite-tts")
TTS_PROVIDER = os.environ.get("TTS_PROVIDER", "gemini").strip().lower()
IRODORI_API_URL = os.environ.get("IRODORI_API_URL", "").strip()
IRODORI_API_TOKEN = os.environ.get("IRODORI_API_TOKEN", "").strip()
IRODORI_TIMEOUT_SEC = int(os.environ.get("IRODORI_TIMEOUT_SEC", "420"))
IRODORI_FALLBACK_GEMINI = _parse_bool(os.environ.get("IRODORI_FALLBACK_GEMINI", "true"))
HISTORY_URL = os.environ.get("HISTORY_URL", "").strip()
HISTORY_WINDOW_HOURS = float(os.environ.get("HISTORY_WINDOW_HOURS", "24"))
HISTORY_RETENTION_HOURS = 48
HISTORY_MAX_BROADCASTS = 24

IRODORI_STYLE_CAPTIONS = {
    "neutral": "落ち着いたニュース読み上げの話し方。",
    "happy": "明るく親しみやすい自然な話し方。",
    "serious": "真剣で落ち着いた丁寧な話し方。",
}

VOICE_NAMES = {
    "caster": "voice_jz7hd1spvmud",       # ご指定のカスタムボイスID
    "commentator": "voice_flflhzy6ratd",  # 落ち着いた男性ボイス
    "weather": "voice_9jpwfgsxmhih",      # 明るめの女性ボイス
}

TONE_GUIDE = {
    "neutral": "ニュースキャスターのように聞き取りやすく落ち着いたトーンで",
    "happy": "朝の番組らしく明るく親しみやすいトーンで",
    "serious": "真剣で落ち着いたトーンで丁寧に",
}

# TTS読み間違い防止用の固定読み替え辞書（必要に応じて追記可能）
# ※「上方」単体は「上方修正（じょうほうしゅうせい）」があるため熟語単位で登録
PRONUNCIATION_DICT = {
    "上方演芸": "かみがたえんげい",
    "上方落語": "かみがたらくご",
    "上方漫才": "かみがたまんざい",
}

PRONUNCIATION_REGEX_RULES = [
    (re.compile(r"(?<![A-Za-z])AI(?![A-Za-z])"), "エーアイ"),
    (re.compile(r"(?<![A-Za-z])SNS(?![A-Za-z])"), "エスエヌエス"),
    (re.compile(r"(?<![A-Za-z])NHK(?![A-Za-z])"), "エヌエイチケー"),
    (re.compile(r"(?<![A-Za-z])GDP(?![A-Za-z])"), "ジーディーピー"),
    (re.compile(r"(?<![A-Za-z])IT(?![A-Za-z])"), "アイティー"),
    (re.compile(r"(?<![A-Za-z])DX(?![A-Za-z])"), "ディーエックス"),
    (re.compile(r"(?<![A-Za-z])EV(?![A-Za-z])"), "イーブイ"),
    (re.compile(r"(?<![A-Za-z])PC(?![A-Za-z])"), "ピーシー"),
    (re.compile(r"(?<![A-Za-z])OS(?![A-Za-z])"), "オーエス"),
    (re.compile(r"(?<![A-Za-z])GPU(?![A-Za-z])"), "ジーピーユー"),
    (re.compile(r"(?<![A-Za-z])CPU(?![A-Za-z])"), "シーピーユー"),
    (re.compile(r"(?<![A-Za-z])API(?![A-Za-z])"), "エーピーアイ"),
    (re.compile(r"(?<![A-Za-z])LLM(?![A-Za-z])"), "エルエルエム"),
    (re.compile(r"(?<![A-Za-z])CES(?![A-Za-z])"), "シーイーエス"),
    (re.compile(r"(?<![A-Za-z])VR(?![A-Za-z])"), "ブイアール"),
    (re.compile(r"(?<![A-Za-z])AR(?![A-Za-z])"), "エーアール"),
    (re.compile(r"(?<![A-Za-z])IoT(?![A-Za-z])"), "アイオーティー"),
    (re.compile(r"(?<![A-Za-z0-9])5G(?![A-Za-z0-9])"), "ファイブジー"),
    (re.compile(r"(?<![A-Za-z0-9])6G(?![A-Za-z0-9])"), "シックスジー"),
    (re.compile(r"(?<![A-Za-z])W杯"), "ワールドカップ"),
    (re.compile(r"(?<![A-Za-z])MLB(?![A-Za-z])"), "エムエルビー"),
    (re.compile(r"(?<![A-Za-z])NBA(?![A-Za-z])"), "エヌビーエー"),
    (re.compile(r"(?<![A-Za-z])NPB(?![A-Za-z])"), "エヌピービー"),
    (re.compile(r"(?<![A-Za-z])WBC(?![A-Za-z])"), "ダブリュービーシー"),
    (re.compile(r"(?<![A-Za-z])MVP(?![A-Za-z])"), "エムブイピー"),
    (re.compile(r"(?<![A-Za-z])FIFA(?![A-Za-z])"), "フィファ"),
    (re.compile(r"(?<![A-Za-z])Jリーグ"), "ジェイリーグ"),
    (re.compile(r"(?<![A-Za-z])Bリーグ"), "ビーリーグ"),
    (re.compile(r"℃"), "度"),
    (re.compile(r"[%％]"), "パーセント"),
    (re.compile(r"[#＃]"), ""),
]


def normalize_reading(text):
    """TTS送信前に固有名詞・略語・記号を安全な読みへ正規化する"""
    if not text:
        return ""
    result = text
    for src in sorted(PRONUNCIATION_DICT, key=len, reverse=True):
        result = result.replace(src, PRONUNCIATION_DICT[src])
    for pattern, repl in PRONUNCIATION_REGEX_RULES:
        result = pattern.sub(repl, result)
    return result.strip()


def normalize_text_for_irodori(text):
    """Irodori-TTS v5 向けに漢字混じりの自然文を保ちつつ略語・記号のみ正規化する"""
    result = normalize_reading(text)
    if not result:
        return ""
    result = result.replace("・", "、")
    result = result.replace("『", "").replace("』", "")
    return result.strip()


SCRIPT_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "economy": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "candidate_index": {"type": "INTEGER"},
                    "category": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "summary": {"type": "STRING"},
                    "source": {"type": "STRING"},
                },
                "required": ["candidate_index", "category", "title", "summary", "source"],
            },
        },
        "sports": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "candidate_index": {"type": "INTEGER"},
                    "category": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "summary": {"type": "STRING"},
                    "presenter": {
                        "type": "STRING",
                        "enum": ["caster", "commentator"],
                    },
                },
                "required": ["candidate_index", "category", "title", "summary", "presenter"],
            },
        },
        "sns_trend": {
            "type": "OBJECT",
            "properties": {
                "keyword": {"type": "STRING"},
                "summary": {"type": "STRING"},
            },
            "required": ["keyword", "summary"],
        },
        "lines": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "speaker": {
                        "type": "STRING",
                        "enum": ["caster", "commentator", "weather"],
                    },
                    "scene": {
                        "type": "STRING",
                        "enum": ["studio", "discussion", "economy", "sports", "weather_map", "sns_trend"],
                    },
                    "emotion": {
                        "type": "STRING",
                        "enum": ["neutral", "happy", "serious"],
                    },
                    "economy_index": {"type": "INTEGER"},
                    "sports_index": {"type": "INTEGER"},
                    "text": {"type": "STRING"},
                    "reading": {"type": "STRING"},
                },
                "required": ["speaker", "scene", "emotion", "text", "reading"],
            },
        },
    },
    "required": ["economy", "sports", "sns_trend", "lines"],
}


def code_to_weather(code):
    if code == 0:
        return ("快晴", "☀️")
    if code in (1, 2, 3):
        return ("晴れ時々曇り", "⛅")
    if code in (45, 48):
        return ("霧", "🌫️")
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return ("雨", "☔")
    if code in (71, 73, 75, 85, 86):
        return ("雪", "⛄")
    if code in (95, 96, 99):
        return ("雷雨", "⛈️")
    return ("曇り", "☁️")


def is_jp_holiday(target_date):
    return bool(jpholiday and jpholiday.is_holiday(target_date))


def get_jp_holiday_name(target_date):
    if not jpholiday:
        return ""
    return jpholiday.is_holiday_name(target_date) or ""


def is_weekend_or_holiday(target_date):
    return target_date.weekday() >= 5 or is_jp_holiday(target_date)


def get_jp_holidays_for_years(start_year, end_year):
    """指定年範囲の日本の祝日・振替休日をYYYY-MM-DD形式で返す"""
    if not jpholiday:
        return []
    dates = set()
    for year in range(start_year, end_year + 1):
        for dt, _ in jpholiday.year_holidays(year):
            dates.add(dt.isoformat())
    return sorted(dates)


def resolve_schedule(now_jst=None, event_name="", triggered_cron="", forced_slot="auto", scheduled_run=False):
    """放送枠・祝日スキップ・予約配信時刻(scheduled_at)を解決する"""
    now_jst = now_jst or datetime.now(JST)
    is_scheduled = (event_name == "schedule") or _parse_bool(scheduled_run)

    if is_scheduled:
        cron = (triggered_cron or "").strip()
        cron_slots = {
            "45 14 * * *": "midnight",
            "45 22 * * *": "morning",
            "45 2 * * *": "noon",
            "45 11 * * *": "night",
        }
        if event_name == "schedule" and cron in cron_slots:
            slot = cron_slots[cron]
        elif forced_slot in ("morning", "noon", "night", "midnight"):
            slot = forced_slot
        elif 5 <= now_jst.hour < 10:
            slot = "morning"
        elif 10 <= now_jst.hour < 16:
            slot = "noon"
        elif 16 <= now_jst.hour < 22:
            slot = "night"
        else:
            slot = "midnight"

        if slot == "midnight":
            # 23:45 JST run -> 00:00 JST next-day broadcast (runs every day)
            target_date = (now_jst + timedelta(days=1)).date() if now_jst.hour >= 22 else now_jst.date()
            scheduled_dt = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=JST)
            return {
                "should_run": True,
                "slot": "midnight",
                "target_date": target_date,
                "scheduled_at": scheduled_dt.isoformat(),
                "day_offset": 1 if target_date > now_jst.date() else 0,
            }
        if slot == "morning":
            # 07:45 JST run -> 08:00 JST weekday-only broadcast (skip weekends & JP holidays)
            target_date = now_jst.date()
            should_run = not is_weekend_or_holiday(target_date)
            scheduled_dt = datetime(target_date.year, target_date.month, target_date.day, 8, 0, 0, tzinfo=JST)
            return {
                "should_run": should_run,
                "slot": "morning",
                "target_date": target_date,
                "scheduled_at": scheduled_dt.isoformat(),
                "day_offset": 0,
            }
        if slot == "night":
            # 20:45 JST run -> 21:00 JST daily broadcast (runs every day)
            target_date = now_jst.date()
            scheduled_dt = datetime(target_date.year, target_date.month, target_date.day, 21, 0, 0, tzinfo=JST)
            return {
                "should_run": True,
                "slot": "night",
                "target_date": target_date,
                "scheduled_at": scheduled_dt.isoformat(),
                "day_offset": 0,
            }
        # slot == "noon": 11:45 JST run -> 12:00 JST weekend/holiday-only broadcast (skip non-holiday weekdays)
        target_date = now_jst.date()
        should_run = is_weekend_or_holiday(target_date)
        scheduled_dt = datetime(target_date.year, target_date.month, target_date.day, 12, 0, 0, tzinfo=JST)
        return {
            "should_run": should_run,
            "slot": "noon",
            "target_date": target_date,
            "scheduled_at": scheduled_dt.isoformat(),
            "day_offset": 0,
        }

    # Manual dispatch (scheduled=false) or local CLI run -> play immediately
    target_date = now_jst.date()
    if forced_slot in ("morning", "noon", "night", "midnight"):
        slot = forced_slot
    elif 5 <= now_jst.hour < 11:
        slot = "morning"
    elif 11 <= now_jst.hour < 17:
        slot = "noon"
    elif 17 <= now_jst.hour < 22:
        slot = "night"
    else:
        slot = "midnight"

    return {
        "should_run": True,
        "slot": slot,
        "target_date": target_date,
        "scheduled_at": None,
        "day_offset": 0,
    }


def resolve_weather_target(schedule_info):
    """放送枠に応じた天気予報の対象日とday_offsetを返す（night枠は翌日予報）"""
    target_date = schedule_info["target_date"]
    day_offset = schedule_info.get("day_offset", 0)
    if schedule_info.get("slot") == "night":
        return target_date + timedelta(days=1), day_offset + 1
    return target_date, day_offset


def _extract_weather_entry(w_data, idx, default_rain=0):
    codes = w_data.get("weather_code") or []
    max_temps = w_data.get("temperature_2m_max") or []
    min_temps = w_data.get("temperature_2m_min") or []
    rains = w_data.get("precipitation_probability_max") or []

    if idx is None or idx < 0:
        return None
    if idx >= len(codes) or idx >= len(max_temps) or idx >= len(min_temps):
        return None

    code = codes[idx]
    max_t = max_temps[idx]
    min_t = min_temps[idx]
    if code is None or max_t is None or min_t is None:
        return None

    rain = rains[idx] if idx < len(rains) and rains[idx] is not None else default_rain
    w_text, w_icon = code_to_weather(code)
    return {
        "text": w_text,
        "icon": w_icon,
        "max": round(max_t),
        "min": round(min_t),
        "rain": rain,
    }


def fetch_weather(day_offset=0, target_date=None, include_previous=False):
    with urllib.request.urlopen(WEATHER_URL, timeout=15) as res:
        w_data = json.loads(res.read().decode("utf-8"))["daily"]

    codes = w_data.get("weather_code") or []
    times = w_data.get("time") or []

    if target_date is not None and target_date.isoformat() in times:
        idx = times.index(target_date.isoformat())
    else:
        past_offset = WEATHER_PAST_DAYS if len(codes) > WEATHER_PAST_DAYS + 1 else 0
        idx = min(max(0, past_offset + day_offset), len(codes) - 1) if codes else -1

    current = _extract_weather_entry(w_data, idx, default_rain=0)
    if current is None:
        raise RuntimeError(f"Weather data missing for index {idx}")

    if not include_previous:
        return current

    prev_idx = None
    if target_date is not None:
        prev_date_str = (target_date - timedelta(days=1)).isoformat()
        if prev_date_str in times:
            prev_idx = times.index(prev_date_str)
        elif idx > 0:
            prev_idx = idx - 1
    elif idx > 0:
        prev_idx = idx - 1

    previous = _extract_weather_entry(w_data, prev_idx, default_rain=None) if prev_idx is not None else None
    return current, previous


_TRACKING_QUERY_PARAMS = {"fbclid", "gclid", "ref", "from"}
_TITLE_PREFIX_TAG_RE = re.compile(r"^(?:【[^】]{1,24}】|\[[^\]]{1,24}\])\s*")
_TITLE_STRIP_CHARS_RE = re.compile(r"[\s「」『』“”\"'‘’()（）・、。,:：!！?？\-－—–〜～]+")


def _clean_rss_text(text):
    if not text:
        return ""
    cleaned = html.unescape(str(text))
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _normalize_url(url):
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError:
        return ""
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    if scheme not in ("http", "https") or not netloc:
        return ""
    path = parts.path.rstrip("/")
    query_pairs = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_QUERY_PARAMS
    ]
    query_pairs.sort()
    query = urllib.parse.urlencode(query_pairs)
    return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))


def _normalize_title_for_match(title):
    cleaned = _clean_rss_text(title)
    if not cleaned:
        return ""
    norm = unicodedata.normalize("NFKC", cleaned).strip()
    while True:
        stripped = _TITLE_PREFIX_TAG_RE.sub("", norm)
        if stripped == norm:
            break
        norm = stripped
    norm = _TITLE_STRIP_CHARS_RE.sub("", norm)
    return norm.lower()


def _normalize_keyword_for_match(keyword):
    cleaned = _clean_rss_text(keyword)
    if not cleaned:
        return ""
    norm = unicodedata.normalize("NFKC", cleaned).strip()
    norm = re.sub(r"^[#＃]+", "", norm)
    norm = re.sub(r"\s+", "", norm)
    return norm.lower()


def _extract_entry_link(entry):
    raw_link = (
        entry.get("link", "")
        if isinstance(entry, dict)
        else getattr(entry, "link", "")
    )
    return _normalize_url(raw_link)


def _is_duplicate_title(title, seen_titles, fuzzy=False):
    title_norm = _normalize_title_for_match(title)
    for other in seen_titles:
        if not other:
            continue
        if title == other:
            return True
        if len(title) >= 8 and len(other) >= 8 and (title.startswith(other) or other.startswith(title)):
            return True
        other_norm = _normalize_title_for_match(other)
        if not title_norm or not other_norm:
            continue
        if title_norm == other_norm:
            return True
        if len(title_norm) >= 8 and len(other_norm) >= 8 and (
            title_norm.startswith(other_norm) or other_norm.startswith(title_norm)
        ):
            return True
        if fuzzy and len(title_norm) >= 14 and len(other_norm) >= 14:
            if difflib.SequenceMatcher(None, title_norm, other_norm).ratio() >= 0.68:
                return True
    return False


def _is_excluded_news_item(title, link="", excluded_titles=None, excluded_links=None, fuzzy=False):
    norm_link = _normalize_url(link)
    if norm_link and excluded_links:
        norm_excluded = {_normalize_url(u) or str(u).strip() for u in excluded_links if u}
        if norm_link in norm_excluded:
            return True
    if excluded_titles and _is_duplicate_title(title, excluded_titles, fuzzy=fuzzy):
        return True
    return False


def _append_cache_buster(url, now_ts=None):
    parts = urllib.parse.urlsplit(str(url or "").strip())
    ts_val = str(int(time.time() if now_ts is None else now_ts))
    query_pairs = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if k != "t"
    ]
    query_pairs.append(("t", ts_val))
    return urllib.parse.urlunsplit((
        parts.scheme,
        parts.netloc,
        parts.path,
        urllib.parse.urlencode(query_pairs),
        parts.fragment,
    ))


def _derive_script_fallback_url(history_url):
    raw = str(history_url or "").strip()
    if not raw:
        return ""
    parts = urllib.parse.urlsplit(raw)
    if parts.path.endswith("/history.json"):
        new_path = parts.path[:-len("/history.json")] + "/script.json"
        return urllib.parse.urlunsplit((
            parts.scheme,
            parts.netloc,
            new_path,
            parts.query,
            parts.fragment,
        ))
    return ""


def _parse_broadcast_datetime(ts_str, broadcast_id=""):
    if ts_str:
        try:
            dt = datetime.fromisoformat(str(ts_str).strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=JST)
            else:
                dt = dt.astimezone(JST)
            return dt
        except ValueError:
            pass
    if broadcast_id:
        m = re.match(r"^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})$", str(broadcast_id).strip())
        if m:
            try:
                return datetime(
                    int(m.group(1)),
                    int(m.group(2)),
                    int(m.group(3)),
                    int(m.group(4)),
                    int(m.group(5)),
                    tzinfo=JST,
                )
            except ValueError:
                pass
    return None


def _normalize_history_entry(raw_entry):
    if not isinstance(raw_entry, dict):
        return None
    entry_id = str(raw_entry.get("id") or "").strip()
    slot = str(raw_entry.get("slot") or "").strip()
    generated_at = str(raw_entry.get("generated_at") or "").strip()
    target_date = str(raw_entry.get("target_date") or "").strip()

    parsed_dt = _parse_broadcast_datetime(generated_at, entry_id)
    if not generated_at and parsed_dt is not None:
        generated_at = parsed_dt.isoformat()
    if not target_date and parsed_dt is not None:
        target_date = parsed_dt.date().isoformat()

    headlines = []
    for item in raw_entry.get("headlines") or []:
        if isinstance(item, dict):
            title = _clean_rss_text(item.get("title", ""))
            link = _normalize_url(item.get("link", ""))
        else:
            title = _clean_rss_text(item)
            link = ""
        if title:
            headlines.append({"title": title, "link": link})

    economy = []
    for item in raw_entry.get("economy") or []:
        if not isinstance(item, dict):
            continue
        title = _clean_rss_text(item.get("title", ""))
        source_title = _clean_rss_text(item.get("source_title", "")) or title
        if not title and not source_title:
            continue
        economy.append({
            "title": title or source_title,
            "source_title": source_title or title,
            "link": _normalize_url(item.get("link", "")),
            "source": _clean_rss_text(item.get("source", "")),
        })

    sports = []
    for item in raw_entry.get("sports") or []:
        if not isinstance(item, dict):
            continue
        title = _clean_rss_text(item.get("title", ""))
        source_title = _clean_rss_text(item.get("source_title", "")) or title
        if not title and not source_title:
            continue
        sports.append({
            "title": title or source_title,
            "source_title": source_title or title,
            "link": _normalize_url(item.get("link", "")),
            "source": _clean_rss_text(item.get("source", "")) or "NHK スポーツ",
        })

    raw_sns = raw_entry.get("sns_trend")
    if isinstance(raw_sns, dict):
        kw = _clean_rss_text(raw_sns.get("keyword", ""))
        src_kw = _clean_rss_text(raw_sns.get("source_keyword", "")) or kw
        sns_trend = {"keyword": kw, "source_keyword": src_kw}
    else:
        sns_trend = {"keyword": "", "source_keyword": ""}

    return {
        "id": entry_id,
        "slot": slot,
        "target_date": target_date,
        "generated_at": generated_at,
        "headlines": headlines,
        "economy": economy,
        "sports": sports,
        "sns_trend": sns_trend,
    }


def _broadcast_entry_from_script(script_data):
    if not isinstance(script_data, dict):
        return None
    program_id = str(script_data.get("id") or "").strip()
    slot = str(script_data.get("slot") or "").strip()
    scheduled_at = str(script_data.get("scheduled_at") or "").strip()

    gen_dt = _parse_broadcast_datetime("", program_id)
    sched_dt = _parse_broadcast_datetime(scheduled_at, "")
    if gen_dt is not None:
        generated_at = gen_dt.isoformat()
    elif sched_dt is not None:
        generated_at = sched_dt.isoformat()
    else:
        generated_at = ""

    if sched_dt is not None:
        target_date = sched_dt.date().isoformat()
    elif gen_dt is not None:
        target_date = gen_dt.date().isoformat()
    else:
        target_date = ""

    raw_sns = script_data.get("sns_trend")
    sns_kw = _clean_rss_text(raw_sns.get("keyword", "")) if isinstance(raw_sns, dict) else ""

    entry = _normalize_history_entry({
        "id": program_id,
        "slot": slot,
        "target_date": target_date,
        "generated_at": generated_at,
        "headlines": script_data.get("headlines") or [],
        "economy": script_data.get("economy") or [],
        "sports": script_data.get("sports") or [],
        "sns_trend": {"keyword": sns_kw, "source_keyword": sns_kw},
    })
    if not entry:
        return None
    if not (
        entry["headlines"]
        or entry["economy"]
        or entry["sports"]
        or entry["sns_trend"].get("keyword")
    ):
        return None
    return entry


def _entry_richness_score(entry):
    if not isinstance(entry, dict):
        return -1
    score = 0
    for h in entry.get("headlines") or []:
        score += 2
        if h.get("link"):
            score += 2
    for art in (entry.get("economy") or []) + (entry.get("sports") or []):
        score += 2
        if art.get("link"):
            score += 2
        if art.get("source_title") and art.get("source_title") != art.get("title"):
            score += 1
    sns = entry.get("sns_trend") or {}
    if sns.get("keyword"):
        score += 1
    if sns.get("source_keyword") and sns.get("source_keyword") != sns.get("keyword"):
        score += 1
    return score


def _merge_history_entries(*entry_lists):
    merged = {}
    order_fallback = 0
    for entries in entry_lists:
        for raw in entries or []:
            entry = _normalize_history_entry(raw)
            if not entry:
                continue
            key = entry["id"] or (
                f"{entry['generated_at']}|{entry['slot']}"
                if (entry["generated_at"] or entry["slot"])
                else f"anon-{order_fallback}"
            )
            order_fallback += 1
            if key not in merged or _entry_richness_score(entry) >= _entry_richness_score(merged[key]):
                merged[key] = entry

    result = list(merged.values())
    result.sort(
        key=lambda e: (
            _parse_broadcast_datetime(e.get("generated_at"), e.get("id"))
            or datetime.min.replace(tzinfo=JST),
            e.get("id") or "",
        )
    )
    return result


def _fetch_json_url(url, timeout=10):
    req_url = _append_cache_buster(url)
    req = urllib.request.Request(
        req_url,
        headers={
            "User-Agent": "my-ai-news/1.0",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def load_broadcast_history(local_path=None, remote_url=None, local_script_path=None):
    """ローカルおよびリモート（GitHub Pages）から直近の放送履歴を読み込む"""
    local_path = local_path or os.path.join(OUT_DIR, "history.json")
    local_script_path = local_script_path or os.path.join(OUT_DIR, "script.json")

    local_entries = []
    if local_path and os.path.exists(local_path):
        try:
            with open(local_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            raw_list = data.get("broadcasts") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            for item in raw_list or []:
                norm = _normalize_history_entry(item)
                if norm:
                    local_entries.append(norm)
        except Exception as exc:
            print(f"[WARN] Failed to load local history ({local_path}): {exc}")
    elif local_script_path and os.path.exists(local_script_path):
        try:
            with open(local_script_path, "r", encoding="utf-8") as f:
                script_data = json.load(f)
            fb_entry = _broadcast_entry_from_script(script_data)
            if fb_entry:
                local_entries.append(fb_entry)
        except Exception as exc:
            print(f"[WARN] Failed to load local script history ({local_script_path}): {exc}")

    remote_entries = []
    remote_url = str(remote_url or "").strip()
    if remote_url:
        try:
            data = _fetch_json_url(remote_url)
            raw_list = data.get("broadcasts") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            for item in raw_list or []:
                norm = _normalize_history_entry(item)
                if norm:
                    remote_entries.append(norm)
        except Exception as exc:
            print(f"[WARN] Failed to fetch remote history ({remote_url}): {exc}")
            fallback_url = _derive_script_fallback_url(remote_url)
            if fallback_url:
                try:
                    script_data = _fetch_json_url(fallback_url)
                    fb_entry = _broadcast_entry_from_script(script_data)
                    if fb_entry:
                        remote_entries.append(fb_entry)
                except Exception as fb_exc:
                    print(f"[WARN] Failed to fetch fallback script history ({fallback_url}): {fb_exc}")

    return _merge_history_entries(remote_entries, local_entries)


def filter_active_broadcasts(broadcasts, now_jst, target_date, window_hours=24):
    """指定ウィンドウ（デフォルト24時間）または同一target_dateの放送履歴を抽出する"""
    if window_hours is None or window_hours <= 0:
        return []
    now_jst = now_jst or datetime.now(JST)
    target_date_str = (
        target_date.isoformat()
        if isinstance(target_date, date)
        else str(target_date or "").strip()
    )

    active = []
    max_age = timedelta(hours=window_hours)
    max_future = timedelta(minutes=-10)
    for raw in broadcasts or []:
        entry = _normalize_history_entry(raw)
        if not entry:
            continue
        same_target_date = bool(target_date_str and entry.get("target_date") == target_date_str)
        entry_dt = _parse_broadcast_datetime(entry.get("generated_at"), entry.get("id"))
        within_window = False
        if entry_dt is not None:
            delta = now_jst - entry_dt
            if max_future <= delta <= max_age:
                within_window = True
        if same_target_date or within_window:
            active.append(entry)
    return active


def extract_history_exclusions(broadcasts):
    """有効な過去放送履歴からRSS除外用タイトル・URL・トレンド・プロンプト用トピックを抽出する"""
    titles = []
    seen_titles = set()
    links = set()
    trend_keywords = []
    seen_trends = set()

    def _add_title(val):
        cleaned = _clean_rss_text(val)
        if not cleaned or cleaned in seen_titles:
            return
        seen_titles.add(cleaned)
        titles.append(cleaned)

    def _add_trend(val):
        cleaned = _clean_rss_text(val)
        norm = _normalize_keyword_for_match(cleaned)
        if not cleaned or not norm or norm in seen_trends:
            return
        seen_trends.add(norm)
        trend_keywords.append(cleaned)

    for entry in broadcasts or []:
        for h in entry.get("headlines") or []:
            _add_title(h.get("title"))
            link = _normalize_url(h.get("link"))
            if link:
                links.add(link)
        for art in (entry.get("economy") or []) + (entry.get("sports") or []):
            _add_title(art.get("source_title"))
            _add_title(art.get("title"))
            link = _normalize_url(art.get("link"))
            if link:
                links.add(link)
        sns = entry.get("sns_trend") or {}
        _add_trend(sns.get("source_keyword"))
        _add_trend(sns.get("keyword"))

    prompt_topics = []
    seen_prompt_norm = set()
    for entry in reversed(list(broadcasts or [])):
        for h in entry.get("headlines") or []:
            topic = _clean_rss_text(h.get("title"))
            norm = _normalize_title_for_match(topic)
            if topic and norm and norm not in seen_prompt_norm:
                seen_prompt_norm.add(norm)
                prompt_topics.append(topic)
        for art in (entry.get("economy") or []) + (entry.get("sports") or []):
            topic = _clean_rss_text(art.get("title")) or _clean_rss_text(art.get("source_title"))
            norm = _normalize_title_for_match(topic)
            if topic and norm and norm not in seen_prompt_norm:
                seen_prompt_norm.add(norm)
                prompt_topics.append(topic)
        sns = entry.get("sns_trend") or {}
        trend_topic = _clean_rss_text(sns.get("keyword")) or _clean_rss_text(sns.get("source_keyword"))
        trend_norm = _normalize_keyword_for_match(trend_topic)
        if trend_topic and trend_norm and trend_norm not in seen_prompt_norm:
            seen_prompt_norm.add(trend_norm)
            prompt_topics.append(trend_topic)
        if len(prompt_topics) >= 24:
            break

    return {
        "titles": titles,
        "links": links,
        "trend_keywords": trend_keywords,
        "prompt_topics": prompt_topics[:24],
    }


def resolve_selected_source_items(raw_items, normalized_articles, candidates):
    """AIが生成・選択した記事をcandidate_indexまたは見出し類似度から元RSS候補へ紐付ける"""
    articles = [a for a in (normalized_articles or []) if isinstance(a, dict)]
    if not articles:
        return []

    valid_raw = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            if not str(item.get("title") or "").strip():
                continue
            valid_raw.append(item)
            if len(valid_raw) >= len(articles):
                break

    cand_list = [c for c in (candidates or []) if isinstance(c, dict)]
    resolved = []
    for idx, art in enumerate(articles):
        raw_item = valid_raw[idx] if idx < len(valid_raw) else {}
        matched = None
        cand_idx = raw_item.get("candidate_index")
        if isinstance(cand_idx, int) and not isinstance(cand_idx, bool) and 0 <= cand_idx < len(cand_list):
            matched = cand_list[cand_idx]
        else:
            art_norm = _normalize_title_for_match(art.get("title", ""))
            art_src = _clean_rss_text(art.get("source", "")).lower()
            best_score = 0.0
            best_cand = None
            art_bigrams = {art_norm[j:j + 2] for j in range(len(art_norm) - 1)} if len(art_norm) >= 2 else set()
            for cand in cand_list:
                cand_norm = _normalize_title_for_match(cand.get("title", ""))
                if not art_norm or not cand_norm:
                    continue
                seq_score = difflib.SequenceMatcher(None, art_norm, cand_norm).ratio()
                dice_score = 0.0
                if art_bigrams and len(cand_norm) >= 2:
                    cand_bigrams = {cand_norm[j:j + 2] for j in range(len(cand_norm) - 1)}
                    dice_score = (2.0 * len(art_bigrams & cand_bigrams)) / (
                        len(art_bigrams) + len(cand_bigrams)
                    )
                score = max(seq_score, dice_score)
                cand_src = _clean_rss_text(cand.get("source", "")).lower()
                if art_src and cand_src and art_src == cand_src:
                    score += 0.05
                if score > best_score:
                    best_score = score
                    best_cand = cand
            if best_cand is not None and best_score >= 0.45:
                matched = best_cand

        display_title = _clean_rss_text(art.get("title", ""))
        source_title = _clean_rss_text(matched.get("title", "")) if matched else display_title
        link = _normalize_url(matched.get("link", "")) if matched else ""
        source = _clean_rss_text(art.get("source", "")) or (
            _clean_rss_text(matched.get("source", "")) if matched else ""
        )
        resolved.append({
            "title": display_title,
            "source_title": source_title or display_title,
            "link": link,
            "source": source,
        })
    return resolved


def resolve_selected_trend_record(sns_trend, trend_candidates):
    """選択されたSNSトレンドを候補の元キーワードへ紐付ける"""
    kw = _clean_rss_text((sns_trend or {}).get("keyword", "") if isinstance(sns_trend, dict) else "")
    kw_norm = _normalize_keyword_for_match(kw)
    source_kw = kw
    if kw_norm and trend_candidates:
        exact_match = None
        partial_match = None
        for cand in trend_candidates:
            if not isinstance(cand, dict):
                continue
            cand_kw = _clean_rss_text(cand.get("keyword", ""))
            cand_norm = _normalize_keyword_for_match(cand_kw)
            if not cand_norm:
                continue
            if cand_norm == kw_norm:
                exact_match = cand_kw
                break
            if partial_match is None and len(cand_norm) >= 2 and len(kw_norm) >= 2 and (
                cand_norm in kw_norm or kw_norm in cand_norm
            ):
                partial_match = cand_kw
        if exact_match:
            source_kw = exact_match
        elif partial_match:
            source_kw = partial_match
    return {"keyword": kw, "source_keyword": source_kw}


def build_broadcast_history_entry(
    program_id,
    slot,
    target_date,
    generated_at,
    headline_items,
    economy_articles,
    economy_candidates,
    sports_articles,
    sports_candidates,
    sns_trend,
    trend_candidates,
    raw_script_data=None,
):
    """今回放送分の履歴エントリ辞書を構築する"""
    raw_data = raw_script_data if isinstance(raw_script_data, dict) else {}
    target_date_str = (
        target_date.isoformat()
        if isinstance(target_date, date)
        else str(target_date or "").strip()
    )
    generated_at_str = (
        generated_at.isoformat()
        if isinstance(generated_at, datetime)
        else str(generated_at or "").strip()
    )

    headlines = []
    for item in headline_items or []:
        if isinstance(item, dict):
            title = _clean_rss_text(item.get("title", ""))
            link = _normalize_url(item.get("link", ""))
        else:
            title = _clean_rss_text(item)
            link = ""
        if title:
            headlines.append({"title": title, "link": link})

    economy = resolve_selected_source_items(
        raw_data.get("economy"), economy_articles, economy_candidates
    )
    sports = resolve_selected_source_items(
        raw_data.get("sports"), sports_articles, sports_candidates
    )
    trend_record = resolve_selected_trend_record(sns_trend, trend_candidates)

    return {
        "id": str(program_id or "").strip(),
        "slot": str(slot or "").strip(),
        "target_date": target_date_str,
        "generated_at": generated_at_str,
        "headlines": headlines,
        "economy": economy,
        "sports": sports,
        "sns_trend": trend_record,
    }


def save_broadcast_history(
    local_path,
    existing_broadcasts,
    new_entry,
    now_jst,
    retention_hours=HISTORY_RETENTION_HOURS,
    max_broadcasts=HISTORY_MAX_BROADCASTS,
):
    """放送履歴を更新し、保持期間外の古い履歴を削除してJSONへ保存する"""
    now_jst = now_jst or datetime.now(JST)
    merged = _merge_history_entries(existing_broadcasts, [new_entry] if new_entry else [])

    cutoff_delta = timedelta(hours=retention_hours)
    today_str = now_jst.date().isoformat()
    retained = []
    for entry in merged:
        entry_dt = _parse_broadcast_datetime(entry.get("generated_at"), entry.get("id"))
        within_retention = entry_dt is not None and (now_jst - entry_dt) <= cutoff_delta
        future_or_today = bool(entry.get("target_date") and entry["target_date"] >= today_str)
        if within_retention or future_or_today:
            retained.append(entry)

    if max_broadcasts and max_broadcasts > 0:
        retained = retained[-max_broadcasts:]

    payload = {
        "version": 1,
        "updated_at": now_jst.isoformat(),
        "broadcasts": retained,
    }
    parent_dir = os.path.dirname(local_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def fetch_nhk_headline_items(
    limit=3,
    exclude_titles=None,
    exclude_links=None,
    primary_url=None,
    fallback_urls=None,
):
    """NHK主要RSSから未放送の見出し・URLを取得し、不足時はカテゴリ別NHK RSSで補完する"""
    if limit is None or limit <= 0:
        return []
    import feedparser

    primary = NHK_RSS_URL if primary_url is None else primary_url
    fallbacks = list(NHK_FALLBACK_RSS_URLS if fallback_urls is None else fallback_urls)

    hist_titles = [_clean_rss_text(t) for t in (exclude_titles or []) if _clean_rss_text(t)]
    hist_links = {_normalize_url(u) for u in (exclude_links or []) if _normalize_url(u)}
    seen_titles = []
    seen_links = set()
    fresh = []
    skipped = []

    def _collect_from_feed(feed_url, max_collect=None):
        collected = []
        feed = feedparser.parse(feed_url)
        for entry in getattr(feed, "entries", []) or []:
            raw_title = (
                entry.get("title", "")
                if isinstance(entry, dict)
                else getattr(entry, "title", "")
            )
            title = _clean_rss_text(raw_title)
            if not title or _is_pr_title(title):
                continue
            link = _extract_entry_link(entry)
            if _is_excluded_news_item(
                title,
                link,
                excluded_titles=seen_titles,
                excluded_links=seen_links,
                fuzzy=False,
            ):
                continue
            seen_titles.append(title)
            if link:
                seen_links.add(link)
            item = {"title": title, "link": link}
            if _is_excluded_news_item(
                title,
                link,
                excluded_titles=hist_titles,
                excluded_links=hist_links,
                fuzzy=True,
            ):
                skipped.append(item)
                continue
            collected.append(item)
            if max_collect is not None and len(collected) >= max_collect:
                break
        return collected

    try:
        fresh.extend(_collect_from_feed(primary, max_collect=limit))
    except Exception as exc:
        print(f"[WARN] Failed to fetch NHK headlines RSS: {exc}")

    if len(fresh) < limit and fallbacks:
        fb_buckets = []
        for fb_url in fallbacks:
            try:
                bucket = _collect_from_feed(fb_url, max_collect=limit)
                if bucket:
                    fb_buckets.append(bucket)
            except Exception as exc:
                print(f"[WARN] Failed to fetch NHK fallback RSS ({fb_url}): {exc}")

        idx = 0
        while len(fresh) < limit:
            added_in_round = False
            for bucket in fb_buckets:
                if idx < len(bucket):
                    fresh.append(bucket[idx])
                    added_in_round = True
                    if len(fresh) >= limit:
                        break
            if not added_in_round:
                break
            idx += 1

    if len(fresh) < limit and skipped:
        fresh.extend(skipped[:limit - len(fresh)])

    return fresh[:limit]


def fetch_nhk_headlines(limit=3, exclude_titles=None, exclude_links=None):
    return [
        item["title"]
        for item in fetch_nhk_headline_items(
            limit=limit,
            exclude_titles=exclude_titles,
            exclude_links=exclude_links,
        )
    ]


def fetch_nhk_sports_news(
    limit=8,
    exclude_titles=None,
    exclude_links=None,
    history_titles=None,
    history_links=None,
    min_items=3,
):
    """NHKスポーツRSSから見出しとリード文を取得する（失敗時は空リストを返す）"""
    try:
        import feedparser

        feed = feedparser.parse(NHK_SPORTS_RSS_URL)
        hard_titles = [_clean_rss_text(t) for t in (exclude_titles or []) if _clean_rss_text(t)]
        hard_links = {_normalize_url(u) for u in (exclude_links or []) if _normalize_url(u)}
        hist_titles = [_clean_rss_text(t) for t in (history_titles or []) if _clean_rss_text(t)]
        hist_links = {_normalize_url(u) for u in (history_links or []) if _normalize_url(u)}

        seen_titles = list(hard_titles)
        seen_links = set(hard_links)
        items = []
        fallback = []
        for entry in getattr(feed, "entries", []) or []:
            raw_title = (
                entry.get("title", "")
                if isinstance(entry, dict)
                else getattr(entry, "title", "")
            )
            title = _clean_rss_text(raw_title)
            link = _extract_entry_link(entry)
            if not title or _is_excluded_news_item(
                title,
                link,
                excluded_titles=seen_titles,
                excluded_links=seen_links,
                fuzzy=False,
            ):
                continue
            seen_titles.append(title)
            if link:
                seen_links.add(link)
            raw_summary = (
                entry.get("summary") or entry.get("description") or ""
                if isinstance(entry, dict)
                else getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
            )
            summary = _clean_rss_text(raw_summary)
            item = {
                "title": title,
                "summary": summary,
            }
            if link:
                item["link"] = link
            if _is_excluded_news_item(
                title,
                link,
                excluded_titles=hist_titles,
                excluded_links=hist_links,
                fuzzy=True,
            ):
                if len(fallback) < limit:
                    fallback.append(item)
                continue
            items.append(item)
            if len(items) >= limit:
                break

        target_min = min(limit, max(0, min_items or 0))
        if len(items) < target_min and fallback:
            items.extend(fallback[:target_min - len(items)])
        return items
    except Exception as exc:
        print(f"[WARN] Failed to fetch NHK sports RSS: {exc}")
        return []


def _is_pr_title(title):
    return bool(re.match(r"^(?:[\[【]\s*PR\s*[\]】]|PR[:：])", title or "", re.IGNORECASE))


def _round_robin_merge(buckets, limit):
    merged = []
    idx = 0
    while len(merged) < limit:
        added_in_round = False
        for bucket in buckets:
            if idx < len(bucket):
                merged.append(bucket[idx])
                added_in_round = True
                if len(merged) >= limit:
                    break
        if not added_in_round:
            break
        idx += 1
    return merged


def fetch_economy_news(
    limit=16,
    per_feed_limit=5,
    exclude_titles=None,
    feeds=None,
    exclude_links=None,
    history_titles=None,
    history_links=None,
    min_items=3,
):
    """テック・経済系RSSからAI・ロボット・ガジェット記事候補を均等に取得する（失敗時は空リストを返す）"""
    import feedparser

    hard_titles = [_clean_rss_text(t) for t in (exclude_titles or []) if _clean_rss_text(t)]
    hard_links = {_normalize_url(u) for u in (exclude_links or []) if _normalize_url(u)}
    hist_titles = [_clean_rss_text(t) for t in (history_titles or []) if _clean_rss_text(t)]
    hist_links = {_normalize_url(u) for u in (history_links or []) if _normalize_url(u)}

    seen_titles = list(hard_titles)
    seen_links = set(hard_links)
    buckets = []
    fallback_buckets = []

    for source_name, feed_url in (feeds if feeds is not None else ECONOMY_RSS_FEEDS):
        bucket = []
        fb_bucket = []
        try:
            feed = feedparser.parse(feed_url)
            for entry in getattr(feed, "entries", []) or []:
                raw_title = (
                    entry.get("title", "")
                    if isinstance(entry, dict)
                    else getattr(entry, "title", "")
                )
                title = _clean_rss_text(raw_title)
                if not title or _is_pr_title(title):
                    continue
                link = _extract_entry_link(entry)
                if _is_excluded_news_item(
                    title,
                    link,
                    excluded_titles=seen_titles,
                    excluded_links=seen_links,
                    fuzzy=False,
                ):
                    continue
                seen_titles.append(title)
                if link:
                    seen_links.add(link)
                raw_summary = (
                    entry.get("summary") or entry.get("description") or ""
                    if isinstance(entry, dict)
                    else getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
                )
                summary = _clean_rss_text(raw_summary)
                if len(summary) > 220:
                    summary = summary[:219] + "…"
                item = {
                    "title": title,
                    "summary": summary,
                    "source": source_name,
                }
                if link:
                    item["link"] = link
                if _is_excluded_news_item(
                    title,
                    link,
                    excluded_titles=hist_titles,
                    excluded_links=hist_links,
                    fuzzy=True,
                ):
                    if len(fb_bucket) < per_feed_limit:
                        fb_bucket.append(item)
                    continue
                bucket.append(item)
                if len(bucket) >= per_feed_limit:
                    break
        except Exception as exc:
            print(f"[WARN] Failed to fetch economy RSS ({source_name}): {exc}")
        if bucket:
            buckets.append(bucket)
        if fb_bucket:
            fallback_buckets.append(fb_bucket)

    merged = _round_robin_merge(buckets, limit)
    target_min = min(limit, max(0, min_items or 0))
    if len(merged) < target_min and fallback_buckets:
        merged.extend(_round_robin_merge(fallback_buckets, target_min - len(merged)))
    return merged


def fetch_sns_trends(limit=8, history_keywords=None, min_items=1):
    """Google Trends 日本版RSSから急上昇トレンドを取得する（失敗時は空リストを返す）"""
    try:
        req = urllib.request.Request(
            GOOGLE_TRENDS_RSS_URL,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            xml_bytes = res.read()
        root = ET.fromstring(xml_bytes)

        hist_kw_norm = {
            _normalize_keyword_for_match(k)
            for k in (history_keywords or [])
            if _normalize_keyword_for_match(k)
        }
        seen_kw_norm = set()
        trends = []
        fallback = []
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            kw_norm = _normalize_keyword_for_match(title)
            if not title or not kw_norm or kw_norm in seen_kw_norm:
                continue
            seen_kw_norm.add(kw_norm)
            traffic = (item.findtext(f"{{{HT_NS}}}approx_traffic") or "").strip()
            news_titles = []
            for ni in item.findall(f"{{{HT_NS}}}news_item")[:2]:
                nt = (ni.findtext(f"{{{HT_NS}}}news_item_title") or "").strip()
                if nt:
                    news_titles.append(nt)
            entry = {
                "keyword": title,
                "traffic": traffic,
                "news": news_titles,
            }
            if kw_norm in hist_kw_norm:
                if len(fallback) < limit:
                    fallback.append(entry)
                continue
            trends.append(entry)
            if len(trends) >= limit:
                break

        target_min = min(limit, max(0, min_items or 0))
        if len(trends) < target_min and fallback:
            trends.extend(fallback[:target_min - len(trends)])
        return trends
    except Exception as exc:
        print(f"[WARN] Failed to fetch Google Trends RSS: {exc}")
        return []


def get_last_year_date(target_date):
    """去年の同じ日付を返す（うるう年2月29日の場合は前年2月28日へフォールバック）"""
    try:
        return date(target_date.year - 1, target_date.month, target_date.day), False
    except ValueError:
        return date(target_date.year - 1, 2, 28), True


def _clean_playback_event_text(text):
    cleaned = _clean_rss_text(text)
    if not cleaned:
        return ""
    cleaned = re.sub(r"\[(?:\d+|注\s*\d+|要出典|リンク切れ|編\s*\d+)\]", "", cleaned)
    cleaned = re.sub(r"（[^）]{1,12}語版）", "", cleaned)
    cleaned = re.sub(r"（en:[^）]+）", "", cleaned)
    cleaned = re.sub(r"(?:(?<=。)|(?<=\s))\s*[-－—–]\s*[^\s。]{1,14}\.?$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > 180:
        cleaned = cleaned[:179] + "…"
    return cleaned


def _fetch_wikipedia_parse_json(params, timeout=10):
    query = urllib.parse.urlencode(params)
    url = f"{WIKIPEDIA_API_URL}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": WIKIPEDIA_USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        data = json.loads(res.read().decode("utf-8"))
    if not isinstance(data, dict) or "error" in data:
        return None
    return data.get("parse")


class _PortalCurrentEventsHTMLParser(HTMLParser):
    def __init__(self, year, month):
        super().__init__(convert_charrefs=True)
        self.day_heading_re = re.compile(
            rf"^(?:{year}年)?\s*{month}月\s*(\d{{1,2}})日(?:\s*[（(][^）)]+[）)])?$"
        )
        self.skip_stack = []
        self.in_heading = False
        self.heading_parts = []
        self.current_day = None
        self.li_depth = 0
        self.li_parts = []
        self.events_by_day = {}

    def _is_skipping(self):
        return bool(self.skip_stack)

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        cls = attr_map.get("class", "")
        if tag in ("sup", "style", "script", "table") or (tag == "span" and "mw-editsection" in cls):
            self.skip_stack.append(tag)
            return
        if self._is_skipping():
            return

        if tag in ("h2", "h3", "h4"):
            self.in_heading = True
            self.heading_parts = []
        elif tag == "li" and self.current_day is not None:
            self.li_depth += 1
            if self.li_depth == 1:
                self.li_parts = []
            else:
                self.li_parts.append(" ")

    def handle_endtag(self, tag):
        if self.skip_stack:
            if self.skip_stack[-1] == tag:
                self.skip_stack.pop()
            return

        if tag in ("h2", "h3", "h4") and self.in_heading:
            self.in_heading = False
            heading_text = re.sub(r"\s+", " ", "".join(self.heading_parts)).strip()
            m = self.day_heading_re.match(heading_text)
            self.current_day = int(m.group(1)) if m else None
        elif tag == "li" and self.li_depth > 0:
            if self.li_depth == 1 and self.current_day is not None:
                raw_text = "".join(self.li_parts)
                cleaned = _clean_playback_event_text(raw_text)
                if cleaned and not cleaned.startswith(("※", "掲載例")) and len(cleaned) >= 8:
                    self.events_by_day.setdefault(self.current_day, []).append(cleaned)
                self.li_parts = []
            self.li_depth -= 1

    def handle_data(self, data):
        if self._is_skipping():
            return
        if self.in_heading:
            self.heading_parts.append(data)
        elif self.li_depth >= 1 and self.current_day is not None:
            self.li_parts.append(data)


def _extract_portal_current_events_from_html(html_text, year, month, day):
    parser = _PortalCurrentEventsHTMLParser(year, month)
    parser.feed(html_text or "")
    parser.close()

    exact_events = list(parser.events_by_day.get(day, []))
    nearby_events = []
    for d, items in parser.events_by_day.items():
        if d == day or not (1 <= abs(d - day) <= 3):
            continue
        try:
            ev_date = date(year, month, d)
        except ValueError:
            continue
        for item in items:
            nearby_events.append({"date": ev_date, "text": item})
    return exact_events, nearby_events


def _find_wikipedia_month_section_index(page_title, month):
    parse_data = _fetch_wikipedia_parse_json({
        "action": "parse",
        "page": page_title,
        "prop": "sections",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
    })
    if not parse_data:
        return None

    sections = parse_data.get("sections") or []
    events_parent_num = None
    for sec in sections:
        line = _clean_rss_text(sec.get("line", ""))
        if "できごと" in line or "出来事" in line:
            events_parent_num = str(sec.get("number") or "").strip()
            break

    target_label = f"{month}月"
    fallback_idx = None
    for sec in sections:
        line = _clean_rss_text(sec.get("line", ""))
        if line == target_label:
            idx = str(sec.get("index") or "").strip()
            if not idx:
                continue
            num = str(sec.get("number") or "").strip()
            if events_parent_num and num.startswith(f"{events_parent_num}."):
                return idx
            if fallback_idx is None:
                fallback_idx = idx
    return fallback_idx


class _YearMonthEventsHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip_stack = []
        self.li_depth = 0
        self.header_parts = []
        self.sub_parts = []
        self.sub_items = []
        self.entries = []

    def _is_skipping(self):
        return bool(self.skip_stack)

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        cls = attr_map.get("class", "")
        if tag in ("sup", "style", "script", "dl", "table") or (tag == "span" and "mw-editsection" in cls):
            self.skip_stack.append(tag)
            return
        if self._is_skipping():
            return

        if tag == "li":
            self.li_depth += 1
            if self.li_depth == 1:
                self.header_parts = []
                self.sub_items = []
            elif self.li_depth == 2:
                self.sub_parts = []
            else:
                self.sub_parts.append(" ")

    def handle_endtag(self, tag):
        if self.skip_stack:
            if self.skip_stack[-1] == tag:
                self.skip_stack.pop()
            return

        if tag == "li" and self.li_depth > 0:
            if self.li_depth == 2:
                sub_text = "".join(self.sub_parts).strip()
                if sub_text:
                    self.sub_items.append(sub_text)
                self.sub_parts = []
            elif self.li_depth == 1:
                header_text = "".join(self.header_parts).strip()
                if header_text or self.sub_items:
                    self.entries.append((header_text, list(self.sub_items)))
                self.header_parts = []
                self.sub_items = []
            self.li_depth -= 1

    def handle_data(self, data):
        if self._is_skipping():
            return
        if self.li_depth == 1:
            self.header_parts.append(data)
        elif self.li_depth >= 2:
            self.sub_parts.append(data)


def _extract_year_month_events_from_html(html_text, year, month, day):
    parser = _YearMonthEventsHTMLParser()
    parser.feed(html_text or "")
    parser.close()

    range_re = re.compile(
        rf"^{month}月\s*(\d{{1,2}})日\s*[-－—–〜～]\s*(?:{month}月\s*)?(\d{{1,2}})日"
        r"(?=$|\s|[-－—–:：])(?:\s*[-－—–:：]?\s*(.*))?$"
    )
    single_pair_re = re.compile(
        rf"^{month}月\s*(\d{{1,2}})日(?:\s*[・、]\s*(?:{month}月\s*)?(\d{{1,2}})日(?=$|\s|[-－—–:：]))?"
        r"\s*(?:[-－—–:：]\s*)?(.*)$"
    )

    events_by_day = {}
    for raw_header, raw_subs in parser.entries:
        header = re.sub(r"\s+", " ", raw_header).strip()
        days = []
        rest = ""

        m_range = range_re.match(header)
        if m_range:
            d1, d2 = int(m_range.group(1)), int(m_range.group(2))
            rest = m_range.group(3) or ""
            if d1 <= d2 <= d1 + 5:
                days = list(range(d1, d2 + 1))
        else:
            m_single = single_pair_re.match(header)
            if m_single:
                d1 = int(m_single.group(1))
                d2 = int(m_single.group(2)) if m_single.group(2) else None
                rest = m_single.group(3) or ""
                days = [d1] + ([d2] if d2 and d2 != d1 else [])

        if not days:
            continue

        collected = []
        if raw_subs:
            cleaned_rest = _clean_playback_event_text(rest)
            if cleaned_rest and len(cleaned_rest) >= 10:
                collected.append(cleaned_rest)
            for sub in raw_subs:
                cleaned_sub = _clean_playback_event_text(sub)
                if cleaned_sub and len(cleaned_sub) >= 8:
                    collected.append(cleaned_sub)
        else:
            cleaned_rest = _clean_playback_event_text(rest)
            if cleaned_rest and len(cleaned_rest) >= 8:
                collected.append(cleaned_rest)

        if not collected:
            continue
        for d in days:
            events_by_day.setdefault(d, []).extend(collected)

    exact_events = list(events_by_day.get(day, []))
    nearby_events = []
    for d, items in events_by_day.items():
        if d == day or not (1 <= abs(d - day) <= 3):
            continue
        try:
            ev_date = date(year, month, d)
        except ValueError:
            continue
        for item in items:
            nearby_events.append({"date": ev_date, "text": item})
    return exact_events, nearby_events


def _fetch_google_news_events_for_date(target_date, limit=5):
    prev_day = (target_date - timedelta(days=1)).isoformat()
    next_day = (target_date + timedelta(days=1)).isoformat()
    q = f"(日本 OR 国内 OR 社会 OR 文化 OR スポーツ) after:{prev_day} before:{next_day}"
    params = urllib.parse.urlencode({
        "q": q,
        "hl": "ja",
        "gl": "JP",
        "ceid": "JP:ja",
    })
    url = f"{GOOGLE_NEWS_SEARCH_RSS_URL}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as res:
        xml_bytes = res.read()

    root = ET.fromstring(xml_bytes)
    results = []
    seen = []
    for item in root.findall(".//item"):
        pub_raw = (item.findtext("pubDate") or "").strip()
        if not pub_raw:
            continue
        try:
            pub_dt = email.utils.parsedate_to_datetime(pub_raw)
        except (TypeError, ValueError):
            continue
        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=timezone.utc)
        if pub_dt.astimezone(JST).date() != target_date:
            continue

        raw_title = _clean_rss_text(item.findtext("title") or "")
        title = re.sub(r"\s+-\s+[^-]{1,40}$", "", raw_title).strip()
        if not title or _is_pr_title(title) or _is_duplicate_title(title, seen):
            continue
        seen.append(title)
        results.append(title)
        if len(results) >= limit:
            break
    return results


def fetch_last_year_events(target_date, limit=8):
    """去年の同じ日付の出来事候補をWikipedia APIおよびGoogleニュースRSSから取得する"""
    ref_date, is_leap_fallback = get_last_year_date(target_date)
    year, month, day = ref_date.year, ref_date.month, ref_date.day

    exact_events = []
    nearby_events = []
    nearby_seen = []

    def _merge_results(new_exact, new_nearby):
        for ev in new_exact:
            if not _is_duplicate_title(ev, exact_events):
                exact_events.append(ev)
        for nb in new_nearby:
            text = nb.get("text") if isinstance(nb, dict) else ""
            if text and not _is_duplicate_title(text, exact_events) and not _is_duplicate_title(text, nearby_seen):
                nearby_seen.append(text)
                nearby_events.append(nb)

    # Tier 1: Wikipedia Portal:最近の出来事/{year}年{month}月
    try:
        portal_page = f"Portal:最近の出来事/{year}年{month}月"
        parse_data = _fetch_wikipedia_parse_json({
            "action": "parse",
            "page": portal_page,
            "prop": "text",
            "disableeditsection": "1",
            "disabletoc": "1",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
        })
        if parse_data and parse_data.get("text"):
            ex, nb = _extract_portal_current_events_from_html(parse_data["text"], year, month, day)
            _merge_results(ex, nb)
    except Exception as exc:
        print(f"[WARN] Failed to fetch Wikipedia Portal events for {ref_date}: {exc}")

    # Tier 2: Wikipedia {year}年の日本 ({month}月 section)
    try:
        japan_page = f"{year}年の日本"
        section_idx = _find_wikipedia_month_section_index(japan_page, month)
        if section_idx:
            parse_data = _fetch_wikipedia_parse_json({
                "action": "parse",
                "page": japan_page,
                "section": section_idx,
                "prop": "text",
                "disableeditsection": "1",
                "disabletoc": "1",
                "format": "json",
                "formatversion": "2",
                "redirects": "1",
            })
            if parse_data and parse_data.get("text"):
                ex, nb = _extract_year_month_events_from_html(parse_data["text"], year, month, day)
                _merge_results(ex, nb)
    except Exception as exc:
        print(f"[WARN] Failed to fetch Wikipedia {year}年の日本 events for {ref_date}: {exc}")

    # Tier 3: Wikipedia {year}年 ({month}月 section) when exact events are sparse
    if len(exact_events) < 3:
        try:
            year_page = f"{year}年"
            section_idx = _find_wikipedia_month_section_index(year_page, month)
            if section_idx:
                parse_data = _fetch_wikipedia_parse_json({
                    "action": "parse",
                    "page": year_page,
                    "section": section_idx,
                    "prop": "text",
                    "disableeditsection": "1",
                    "disabletoc": "1",
                    "format": "json",
                    "formatversion": "2",
                    "redirects": "1",
                })
                if parse_data and parse_data.get("text"):
                    ex, nb = _extract_year_month_events_from_html(parse_data["text"], year, month, day)
                    _merge_results(ex, nb)
        except Exception as exc:
            print(f"[WARN] Failed to fetch Wikipedia {year}年 events for {ref_date}: {exc}")

    # Tier 4: Google News RSS date-range supplement when exact events remain sparse
    if len(exact_events) < 3:
        try:
            gnews_events = _fetch_google_news_events_for_date(ref_date, limit=limit - len(exact_events))
            _merge_results(gnews_events, [])
        except Exception as exc:
            print(f"[WARN] Failed to fetch Google News historical events for {ref_date}: {exc}")

    nearby_events.sort(key=lambda item: (abs((item["date"] - ref_date).days), item["date"]))
    return {
        "reference_date": ref_date,
        "is_leap_fallback": is_leap_fallback,
        "exact_events": exact_events[:limit],
        "nearby_events": nearby_events[:5],
    }


def build_prompt(
    headlines_list,
    weather_info,
    trends,
    slot="morning",
    target_date=None,
    sports_news=None,
    economy_news=None,
    previous_weather_info=None,
    last_year_events=None,
    recent_topics=None,
):
    target_date = target_date or datetime.now(JST).date()
    weekday_str = WEEKDAYS_JA[target_date.weekday()]
    holiday_name = get_jp_holiday_name(target_date)
    holiday_note = f"（{holiday_name}）" if holiday_name else ""
    date_label = f"{target_date.year}年{target_date.month}月{target_date.day}日（{weekday_str}）{holiday_note}"

    slot_guides = {
        "morning": (
            "朝8時の情報番組",
            "朝の挨拶（「おはようございます！」）で始める",
            "「今日も良い一日をお過ごしください」等の朝の締めの挨拶で番組を終える",
        ),
        "noon": (
            "土日祝のお昼12時の情報番組",
            "お昼の挨拶（「こんにちは！」）と休日の穏やかなトーンで始める",
            "「それでは素敵な午後をお過ごしください」等の休日の締めの挨拶で番組を終える",
        ),
        "night": (
            "夜9時のニュース番組",
            "夜の挨拶（「こんばんは！」）で落ち着いた親しみやすいトーンで始める",
            "「それでは素敵な夜をお過ごしください。今日も一日お疲れさまでした」等の夜の締めの挨拶で番組を終える",
        ),
        "midnight": (
            "深夜0時のニュース番組",
            "夜の挨拶（「こんばんは！」）で落ち着いたトーンで始める",
            "「それではゆっくりお休みください。明日も良い一日になりますように」等の夜の締めの挨拶で番組を終える",
        ),
    }
    program_label, opening_guide, closing_guide = slot_guides.get(slot, slot_guides["morning"])

    headlines = "\n".join([f"- {t}" for t in headlines_list])

    economy_items = [e for e in (economy_news or []) if isinstance(e, dict) and e.get("title")]
    if economy_items:
        economy_lines = []
        for idx, e in enumerate(economy_items):
            src_tag = f"[{e['source']}] " if e.get("source") else ""
            lead = f" / リード: {e['summary']}" if e.get("summary") else ""
            economy_lines.append(f"- [ID:{idx}] {src_tag}見出し: {e['title']}{lead}")
        economy_block = "\n".join(economy_lines)
        economy_flow_guide = """3. 【経済・テックニュースコーナー（scene: "economy"）】
   - 下記の「経済・テックニュース候補」から**AI・ロボット／ドローン・ガジェット・最新テックの経済／ビジネス話題**を中心に、同一の発表・製品が重複しないよう最大3本（通常3本、候補が少ない場合は取得件数分）を選ぶ。特定分野に偏りすぎないようジャンルバランスも意識すること。
   - 選んだ記事を出力JSONの "economy" 配列に格納する。各要素の "candidate_index" には選んだ候補の [ID:N] の整数 N、"category" には短いジャンル名（例: 生成AI、ロボット、ガジェット、テック経済 等）、"title" には画面用の見出し（20〜36文字程度）、"summary" には画面カード用の2〜3行の簡潔な記事要約（55〜95文字程度）、"source" には候補のメディア名（例: ITmedia AI+、CNET Japan 等）を入れること。
   - **進行・掛け合いルール**: 総合ニュースと同じように、各記事（economy_index: 0, 1, 2）について、まず caster が記事を分かりやすく紹介し、直後に caster（生活者・ユーザー目線）と commentator（ビジネス・市場・技術動向の視点）で **2往復程度の短い討論・意見交換** を行う。
   - **シーン指定**: このコーナーのセリフ（casterの紹介も討論も含めすべて）は **scene: "economy"** とし、対応する記事の 0 始まりインデックスを **economy_index** に設定すること（議論中も scene: "discussion" へ切り替えず "economy" のままにする）。
   - **事実厳守**: 製品名・価格・スペック・企業名・数値は必ず下記の見出し・リード文に記載された事実のみを用い、記載のない数値や仕様を創作しないこと。"""
    else:
        economy_block = "- （取得できなかったため、経済・テックニュースコーナーは省略し economy は [] にしてください）"
        economy_flow_guide = """3. 【経済・テックニュースコーナー（今回は省略）】
   - 経済・テックニュース候補が取得できなかったため、出力JSONの "economy" は空配列 [] とし、scene: "economy" のセリフは出力しないこと。"""

    sports_items = [s for s in (sports_news or []) if isinstance(s, dict) and s.get("title")]
    if sports_items:
        sports_lines = []
        for idx, s in enumerate(sports_items):
            lead = f" / リード: {s['summary']}" if s.get("summary") else ""
            sports_lines.append(f"- [ID:{idx}] 見出し: {s['title']}{lead}")
        sports_block = "\n".join(sports_lines)
    else:
        sports_block = "- （取得できなかったため、スポーツニュースコーナーは省略し sports は [] にしてください）"

    if len(sports_items) >= 3:
        sports_flow_guide = """4. 【スポーツニュースコーナー（scene: "sports"）】
   - 下記の「スポーツニュース候補」から重複のない3件を選び、出力JSONの "sports" 配列に格納する（index 0・1は presenter: "caster"、index 2は presenter: "commentator"）。
   - 各記事の "candidate_index" には選んだ候補の [ID:N] の整数 N、"category" には短い競技・リーグ名（例: サッカー、プロ野球、NBA、スキー 等）、"title" には画面用の見出し（20〜36文字程度）、"summary" には画面カード用の2〜3行の簡潔な記事要約（55〜95文字程度）を入れること。
   - **キャスター単独パート（sports_index: 0, 1）**: casterが単独で2件を順番に記事としてテンポよく読み上げる（各記事1〜2セリフ、emotion は明るい話題なら "happy" または "neutral"、commentatorとの掛け合いは行わない）。
   - **コメンテーター注目パート（sports_index: 2）**: 続いてcommentatorが、casterが読んだ2件以外の候補から別の1件を選んで紹介・コメントする（1〜2セリフ、speaker は "commentator" のみ）。
   - **コメンテーターの語り口ルール**: 単なる原稿読みではなく、解説者自身の目線で自然に切り込むこと。毎回同じ大袈裟な言い回しにならないよう、記事の主題に合わせて自然な導入（例：「私が今注目しているのは〜」「個人的に気になっているのが〜」「この試合で注目なのが〜」「勝負のポイントとして見たいのが〜」「〇〇選手に注目しているのですが〜」など）を使い分け、見どころ・勝負の鍵・背景への視点を1つ添えること。
   - **事実厳守**: 勝敗・スコア・順位・選手名・チーム名は必ず下記の見出し・リード文に記載された事実のみを用い、記載のない数値や結果を創作しないこと。"""
    elif sports_items:
        sports_flow_guide = """4. 【スポーツニュースコーナー（scene: "sports"）】
   - 下記の「スポーツニュース候補」から最大2件を "sports" 配列に格納し（各要素に選んだ候補の [ID:N] の整数 N を "candidate_index" として設定、presenter はすべて "caster"）、casterが単独で記事としてテンポよく読み上げる（各記事1〜2セリフ、sports_index は 0 から順に設定、commentatorパートは省略）。
   - **事実厳守**: 勝敗・スコア・順位・選手名・チーム名は必ず下記の見出し・リード文に記載された事実のみを用い、記載のない数値や結果を創作しないこと。"""
    else:
        sports_flow_guide = """4. 【スポーツニュースコーナー（今回は省略）】
   - スポーツニュース候補が取得できなかったため、出力JSONの "sports" は空配列 [] とし、scene: "sports" のセリフは出力しないこと。"""

    has_prev_weather = (
        isinstance(previous_weather_info, dict)
        and previous_weather_info.get("text") is not None
        and previous_weather_info.get("max") is not None
        and previous_weather_info.get("min") is not None
    )

    if slot == "midnight":
        if has_prev_weather:
            prev_date = target_date - timedelta(days=1)
            prev_rain = previous_weather_info.get("rain")
            prev_rain_part = f", 降水確率={prev_rain}%" if prev_rain is not None else ""
            weather_block = (
                f"これから迎える1日（{target_date.month}月{target_date.day}日）の天気予報:\n"
                f"天気={weather_info['text']}, 最高気温={weather_info['max']}℃, "
                f"最低気温={weather_info['min']}℃, 降水確率={weather_info['rain']}%\n"
                f"先ほど終えた1日（{prev_date.month}月{prev_date.day}日）の天気（振り返り用）:\n"
                f"天気={previous_weather_info['text']}, 最高気温={previous_weather_info['max']}℃, "
                f"最低気温={previous_weather_info['min']}℃{prev_rain_part}"
            )
            weather_flow_guide = """5. casterからお天気コーナーへバトンタッチし、weatherがこれから迎える1日（日付が変わって今日）の天気と服装アドバイスを伝える（scene: "weather_map"）。
   - さらにweatherのお天気コーナーの最後に、下記の「先ほど終えた1日の天気（振り返り用）」を踏まえて**1日の天気を振り返りながら、お天気お姉さんらしいほっこりした話題のコメント**（日差し・雨・冷え込みなどを振り返って視聴者を優しく労いつつ、温かい飲み物・お風呂・お布団・季節のちょっとした楽しみなど心が和むひとこと）を1〜2文で親しみやすく添えてコーナーを締める（セリフは「天気と服装」と「振り返りコメント」の2セリフに分けても可）。
   - ※ 深夜0時の放送では**日付にまつわるトリビア（今日は何の日・記念日・祝日・歳時記の豆知識）は話さないこと**（朝8時・昼12時の放送と内容が重複しないようにするため）。また、記載のない天候や気温を捏造しないこと。"""
        else:
            weather_block = (
                "今日の天気:\n"
                f"天気={weather_info['text']}, 最高気温={weather_info['max']}℃, "
                f"最低気温={weather_info['min']}℃, 降水確率={weather_info['rain']}%"
            )
            weather_flow_guide = """5. casterからお天気コーナーへバトンタッチし、weatherがこれから迎える1日（日付が変わって今日）の天気と服装アドバイスを伝える（scene: "weather_map"）。
   - さらにweatherのお天気コーナーの最後に、**1日の天気や気温・季節感を振り返りながら、お天気お姉さんらしいほっこりした話題のコメント**（視聴者を優しく労いつつ、温かい飲み物・お風呂・お布団・季節のちょっとした楽しみなど心が和むひとこと）を1〜2文で親しみやすく添えてコーナーを締める（セリフは「天気と服装」と「振り返りコメント」の2セリフに分けても可）。
   - ※ 深夜0時の放送では**日付にまつわるトリビア（今日は何の日・記念日・祝日・歳時記の豆知識）は話さないこと**（朝8時・昼12時の放送と内容が重複しないようにするため）。また、記載のない天候や気温を断定・捏造しないこと。"""
    elif slot == "night":
        tomorrow_date = target_date + timedelta(days=1)
        default_ref_date, default_leap = get_last_year_date(target_date)
        if isinstance(last_year_events, dict):
            ref_date = last_year_events.get("reference_date") or default_ref_date
            is_leap_fallback = bool(last_year_events.get("is_leap_fallback", default_leap))
            exact_events = [str(ev).strip() for ev in (last_year_events.get("exact_events") or []) if str(ev).strip()]
            nearby_events = [
                nb for nb in (last_year_events.get("nearby_events") or [])
                if isinstance(nb, dict) and nb.get("date") and str(nb.get("text") or "").strip()
            ]
        elif isinstance(last_year_events, list):
            ref_date = default_ref_date
            is_leap_fallback = default_leap
            exact_events = [str(ev).strip() for ev in last_year_events if str(ev).strip()]
            nearby_events = []
        else:
            ref_date = default_ref_date
            is_leap_fallback = default_leap
            exact_events = []
            nearby_events = []

        tomorrow_weather_block = (
            f"明日（{tomorrow_date.month}月{tomorrow_date.day}日）の天気予報:\n"
            f"天気={weather_info['text']}, 最高気温={weather_info['max']}℃, "
            f"最低気温={weather_info['min']}℃, 降水確率={weather_info['rain']}%"
        )
        if exact_events:
            if is_leap_fallback:
                events_heading = f"去年の2月末（{ref_date.year}年2月28日・うるう日フォールバック）の出来事候補:"
            else:
                events_heading = f"去年の同じ日付（{ref_date.year}年{ref_date.month}月{ref_date.day}日）の出来事候補:"
            events_lines = "\n".join([f"- {ev}" for ev in exact_events])
            weather_block = f"{tomorrow_weather_block}\n{events_heading}\n{events_lines}"
            if is_leap_fallback:
                playback_instruction = (
                    f"今年はうるう年で去年は2月29日がなかったことに軽く触れつつ、下記の「去年の2月末（{ref_date.year}年2月28日・うるう日フォールバック）の出来事候補」から1つを選んで、"
                    f"**去年のこの時期を振り返るプレイバックコメント**（「去年の今日はうるう年ではなかったので2月28日の出来事ですが、〜がありましたね」等）を1〜2文で親しみやすく添えてコーナーを締める（セリフは「明日の天気と服装」と「プレイバックコメント」の2セリフに分けても可）。"
                )
            else:
                playback_instruction = (
                    f"下記の「去年の同じ日付（{ref_date.year}年{ref_date.month}月{ref_date.day}日）の出来事候補」から1つを選んで、"
                    f"**去年の同じ日付の出来事を振り返るプレイバックコメント**（「去年の今日、{ref_date.year}年{ref_date.month}月{ref_date.day}日には〜がありましたね」等）を1〜2文で親しみやすく添えてコーナーを締める（セリフは「明日の天気と服装」と「プレイバックコメント」の2セリフに分けても可）。"
                )
        elif nearby_events:
            events_lines = "\n".join([
                f"- {nb['date'].year}年{nb['date'].month}月{nb['date'].day}日: {str(nb['text']).strip()}"
                for nb in nearby_events
            ])
            weather_block = f"{tomorrow_weather_block}\n去年のこの時期（前後数日）の出来事候補:\n{events_lines}"
            playback_instruction = (
                "下記の「去年のこの時期（前後数日）の出来事候補」から1つを選び、候補に記載された実際の日付を明示したうえで"
                "**去年のこの時期を振り返るプレイバックコメント**（「去年のちょうどこの時期、〇月〇日には〜がありましたね」等、同じ日付とは断定せず実際の日付で振り返る表現）を1〜2文で親しみやすく添えてコーナーを締める（セリフは「明日の天気と服装」と「プレイバックコメント」の2セリフに分けても可）。"
            )
        else:
            weather_block = (
                f"{tomorrow_weather_block}\n"
                f"去年の同じ日付（{ref_date.year}年{ref_date.month}月{ref_date.day}日）の出来事候補:\n"
                "- （取得できなかったため、具体的な去年のニュースや出来事は創作せず、1年前の同じ季節感を振り返る一言で締めてください）"
            )
            playback_instruction = (
                "去年の出来事候補が取得できなかったため、**特定のニュース・事件・出来事・日付を創作・推測せず**、"
                "「早いもので去年の今頃からもう1年が経ちましたね」といった1年前の同じ季節感を温かく振り返るプレイバックコメントを1〜2文で添えてコーナーを締める（セリフは「明日の天気と服装」と「プレイバックコメント」の2セリフに分けても可）。"
            )

        weather_flow_guide = f"""5. casterからお天気コーナーへバトンタッチし、weatherが明日（{tomorrow_date.month}月{tomorrow_date.day}日）の天気と服装アドバイスを伝える（scene: "weather_map"）。
   - さらにweatherのお天気コーナーの最後に、{playback_instruction}
   - 話題選びの配慮: 候補が複数ある場合は、視聴者が振り返りやすい文化・スポーツ・科学・社会・暮らしの話題を優先し、凄惨な事件・事故だけの話題はなるべく避けること。やむを得ず訃報や災害・重い話題を選ぶ場合は落ち着いた丁寧な語り口とし、emotion は "serious" にすること。
   - ※ 夜9時の放送では**一般の記念日トリビア（「今日は何の日」・祝日・歳時記の豆知識）や1日の天気の振り返りコメントは話さないこと**（朝8時・昼12時・深夜0時の放送と内容が重複しないようにするため）。また、記載のない出来事・天候・気温を捏造しないこと。"""
    else:
        weather_block = (
            "今日の天気:\n"
            f"天気={weather_info['text']}, 最高気温={weather_info['max']}℃, "
            f"最低気温={weather_info['min']}℃, 降水確率={weather_info['rain']}%"
        )
        weather_flow_guide = f"""5. casterからお天気コーナーへバトンタッチし、weatherが今日の天気と服装アドバイスを伝える（scene: "weather_map"）。
   - さらにweatherのお天気コーナーの最後に、**今日の天気（天候・気温・季節感など）または今日の日付（{target_date.month}月{target_date.day}日・祝日や広く知られた記念日・歳時記）にまつわる短いトリビア（豆知識）**を1〜2文で親しみやすく紹介してコーナーを締める（セリフは「天気と服装」と「トリビア」の2セリフに分けても可）。
   - ※ 存在があいまいなマイナー記念日は捏造せず、広く知られた記念日・祝日・季節や天気の確かな豆知識を選ぶこと。"""

    if trends:
        trend_lines = []
        for t in trends:
            news_note = f"（関連: {' / '.join(t['news'])}）" if t["news"] else ""
            traffic_note = f" [検索規模: {t['traffic']}]" if t["traffic"] else ""
            trend_lines.append(f"- {t['keyword']}{traffic_note}{news_note}")
        trends_block = "\n".join(trend_lines)
    else:
        trends_block = "- （取得できなかったため、季節や生活にまつわる身近でポジティブな話題を1つ選んでください）"

    clean_recent_topics = [_clean_rss_text(t) for t in (recent_topics or []) if _clean_rss_text(t)]
    if clean_recent_topics:
        dedup_rule_line = "\n- 「本日これまでの放送で既に取り上げた話題（重複禁止）」と同じニュース・同じ発表・同じ試合・同じトレンドは、別メディアの記事であっても重複して選ばないこと。"
        recent_topics_block = "\n".join([f"- {t}" for t in clean_recent_topics])
        recent_topics_section = f"\n\n本日これまでの放送で既に取り上げた話題（重複禁止）:\n{recent_topics_block}"
    else:
        dedup_rule_line = ""
        recent_topics_section = ""

    return f"""
以下のニュース見出し・経済・テックニュース候補・スポーツニュース候補・天気情報・SNS急上昇トレンド候補から、{program_label}の短い台本をJSONで作成してください。
本日の放送日: {date_label}

【出演者】
- caster（女性メインキャスター）：明るく進行役。生活者目線で疑問を投げかける。
- commentator（男性コメンテーター）：落ち着いたトーン。背景や課題を少し鋭い視点で解説・意見する。
- weather（お天気お姉さん）：元気で親しみやすい。

【番組の流れ】
1. casterの挨拶（scene: "studio"、{opening_guide}）
2. 3件の総合ニュースを順番に紹介。各ニュースをcasterが読み上げた直後に、casterとcommentatorで2往復程度の短い討論・意見交換を行う（討論中は scene: "discussion"）。
{economy_flow_guide}
{sports_flow_guide}
{weather_flow_guide}
6. 【SNSトレンド＆番組の締め（scene: "sns_trend"）】
   - casterが1人で、下記の「SNSトレンド候補」から直前の総合ニュース3件・経済・テックニュースおよびスポーツニュースと重複せず、締めにふさわしい明るめ・興味深い話題を1つ選んで紹介する（暗い事件・事故は避ける）。
   - トピックの簡単な紹介と、caster自身のちょっとした感想を述べ、そのまま{closing_guide}。
   - ※ このコーナー（scene: "sns_trend"）ではcommentatorとの掛け合いは行わず、speakerは必ず "caster" のみにすること。

【出力形式（JSONのみ・余計な説明不要）】
{{
  "economy": [
    {{"candidate_index": 0, "category": "ジャンル名", "title": "画面カード用の記事見出し", "summary": "画面カード用の2〜3行要約（55〜95文字程度）", "source": "メディア名"}}
  ],
  "sports": [
    {{"candidate_index": 0, "category": "競技・リーグ名", "title": "画面カード用の記事見出し", "summary": "画面カード用の2〜3行要約（55〜95文字程度）", "presenter": "caster"|"commentator"}}
  ],
  "sns_trend": {{
    "keyword": "選んだSNSトレンドキーワード（短く）",
    "summary": "画面パネル用の1文要約（30〜50文字程度）"
  }},
  "lines": [
    {{"speaker": "caster"|"commentator"|"weather", "scene": "studio"|"discussion"|"economy"|"sports"|"weather_map"|"sns_trend", "emotion": "neutral"|"happy"|"serious", "economy_index": 0, "sports_index": 0, "text": "画面字幕用の自然な日本語文", "reading": "音声合成用の読み上げ文"}}
  ]
}}

【ルール】
- 1セリフはテンポよく1〜2文（40〜80文字程度）に収めること。
- 単なる相槌ではなく、討論では異なる視点や具体的な論点を1つ入れること。
- 事件・事故・暗い話題は必ず emotion を "serious" にすること。
- economy_index は scene: "economy" のセリフにのみ 0 始まりで設定し、他の scene には付けないこと。
- sports_index は scene: "sports" のセリフにのみ 0 始まりで設定し、他の scene には付けないこと。
- scene: "sns_trend" のセリフは1〜2個にまとめ、speaker は必ず "caster" にすること。
- text は画面テロップ用の自然な表記（漢字・英字・記号可）、reading は音声合成（TTS）専用の表記にすること。{dedup_rule_line}
- reading 作成ルール（全文をひらがなにするとイントネーションが崩れるため、誤読されやすい部分だけ開くこと）：
  1. 固有名詞・人名・地名・選手名・企業名・製品名で誤読されやすい漢字はひらがな・カタカナにする（例：上方演芸→かみがたえんげい、高松市→たかまつし）。
  2. 読みが複数ある同形異音語は文脈に合わせてひらがなにする（例：今日→きょう、行う→おこなう、市場→しじょう、人気→にんき、1日→ついたち/いちにち、日本→にほん、〜中→ちゅう/じゅう、風→かぜ/ふう、勝敗・得点など）。
  3. 英略語・テック／スポーツ略称・数値と単位は読み仮名にし、ハッシュタグ「#」等の記号は除く（例：AI→エーアイ、SNS→エスエヌエス、DX→ディーエックス、EV→イーブイ、PC→ピーシー、GPU→ジーピーユー、LLM→エルエルエム、IoT→アイオーティー、5G→ファイブジー、W杯→ワールドカップ、NBA→エヌビーエー、MLB→エムエルビー、Jリーグ→ジェイリーグ、14℃→じゅうよんど、20%→にじゅっぱーせんと）。
  4. 息継ぎ・文節の切れ目に自然な読点「、」を入れること。

総合ニュース:
{headlines}

経済・テックニュース候補:
{economy_block}

スポーツニュース候補（NHKスポーツ）:
{sports_block}

{weather_block}

SNSトレンド候補（Google Trends JP）:
{trends_block}{recent_topics_section}
"""


def _job_state_name(job):
    state = getattr(job, "state", "")
    return str(state).split(".")[-1].upper()


def _wait_batch_job(client, job_name, timeout_sec, poll_sec):
    deadline = time.monotonic() + timeout_sec
    while True:
        job = client.batches.get(name=job_name)
        state = _job_state_name(job)
        print(f"[BATCH] {job_name} state={state}")
        if state == "SUCCEEDED":
            return job
        if state in ("FAILED", "CANCELLED", "EXPIRED"):
            err = getattr(job, "error", None)
            raise RuntimeError(f"Batch job {job_name} ended with {state}: {err}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Batch job {job_name} timed out after {timeout_sec}s")
        time.sleep(poll_sec)


def _extract_script_from_batch_job(job):
    dest = getattr(job, "dest", None)
    inlined = getattr(dest, "inlined_responses", None) if dest else None
    if inlined:
        first = inlined[0]
        resp = getattr(first, "response", None) or (first.get("response") if isinstance(first, dict) else None)
        if resp is not None:
            text = getattr(resp, "text", None)
            if text:
                return json.loads(text)
            candidates = getattr(resp, "candidates", None) or (resp.get("candidates") if isinstance(resp, dict) else None)
            if candidates:
                parts = getattr(candidates[0].content, "parts", None) or candidates[0]["content"]["parts"]
                part_text = getattr(parts[0], "text", None) or parts[0].get("text")
                if part_text:
                    return json.loads(part_text)
    raise RuntimeError("Could not extract script JSON from batch job response")


def generate_script_realtime(client, prompt):
    res = client.models.generate_content(
        model=SCRIPT_MODEL,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": SCRIPT_RESPONSE_SCHEMA,
        },
    )
    return json.loads(res.text)


def normalize_script_data(data, has_sports_source=True, has_economy_source=True):
    data = data if isinstance(data, dict) else {}

    raw_economy = data.get("economy") if has_economy_source else []
    economy_articles = []
    if isinstance(raw_economy, list):
        for item in raw_economy:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            summary = str(item.get("summary") or "").strip()
            category = str(item.get("category") or "").strip() or "AI・テック"
            source = str(item.get("source") or "").strip() or "テック経済ニュース"
            economy_articles.append({
                "category": category,
                "title": title,
                "summary": summary,
                "source": source,
            })
            if len(economy_articles) >= 3:
                break

    raw_sports = data.get("sports") if has_sports_source else []
    sports_articles = []
    if isinstance(raw_sports, list):
        for item in raw_sports:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            summary = str(item.get("summary") or "").strip()
            category = str(item.get("category") or "").strip() or "スポーツ"
            presenter = str(item.get("presenter") or "").strip()
            if presenter not in ("caster", "commentator"):
                presenter = "commentator" if len(sports_articles) == 2 else "caster"
            sports_articles.append({
                "category": category,
                "title": title,
                "summary": summary,
                "presenter": presenter,
                "source": "NHK スポーツ",
            })
            if len(sports_articles) >= 3:
                break

    commentator_indices = [
        i for i, art in enumerate(sports_articles) if art["presenter"] == "commentator"
    ]
    default_commentator_idx = (
        commentator_indices[0]
        if commentator_indices
        else (len(sports_articles) - 1 if sports_articles else 0)
    )

    last_economy_idx = 0
    last_sports_idx = 0
    normalized_lines = []
    for raw_line in data.get("lines") or []:
        if not isinstance(raw_line, dict):
            continue
        item = dict(raw_line)
        scene = item.get("scene")
        if scene == "economy":
            if not economy_articles:
                continue
            item.pop("sports_index", None)
            if item.get("speaker") not in ("caster", "commentator"):
                item["speaker"] = "caster"
            raw_idx = item.get("economy_index")
            if isinstance(raw_idx, int) and not isinstance(raw_idx, bool) and 0 <= raw_idx < len(economy_articles):
                resolved_idx = raw_idx
            else:
                resolved_idx = min(max(0, last_economy_idx), len(economy_articles) - 1)
            item["economy_index"] = resolved_idx
            last_economy_idx = resolved_idx
        elif scene == "sports":
            if not sports_articles:
                continue
            item.pop("economy_index", None)
            if item.get("speaker") not in ("caster", "commentator"):
                item["speaker"] = "caster"
            raw_idx = item.get("sports_index")
            if isinstance(raw_idx, int) and not isinstance(raw_idx, bool) and 0 <= raw_idx < len(sports_articles):
                resolved_idx = raw_idx
            elif item["speaker"] == "commentator":
                resolved_idx = default_commentator_idx
            else:
                resolved_idx = min(max(0, last_sports_idx), len(sports_articles) - 1)
            item["sports_index"] = resolved_idx
            last_sports_idx = resolved_idx
        else:
            item.pop("economy_index", None)
            item.pop("sports_index", None)
            if scene == "sns_trend":
                item["speaker"] = "caster"
        normalized_lines.append(item)

    raw_sns = data.get("sns_trend")
    if isinstance(raw_sns, dict):
        sns_trend = {
            "keyword": str(raw_sns.get("keyword") or ""),
            "summary": str(raw_sns.get("summary") or ""),
        }
    else:
        sns_trend = {"keyword": "", "summary": ""}

    return sns_trend, normalized_lines, sports_articles, economy_articles


def generate_script(
    client,
    prompt,
    mode,
    timeout_sec,
    poll_sec,
    has_sports_source=True,
    has_economy_source=True,
    return_raw=False,
):
    if mode == "batch":
        try:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            job = client.batches.create(
                model=SCRIPT_MODEL,
                src=[{
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "config": {
                        "response_mime_type": "application/json",
                        "response_schema": SCRIPT_RESPONSE_SCHEMA,
                    },
                }],
                config={"display_name": f"news-script-{ts}"},
            )
            print(f"[BATCH] Script job created: {job.name} (model={SCRIPT_MODEL})")
            done_job = _wait_batch_job(client, job.name, timeout_sec, poll_sec)
            data = _extract_script_from_batch_job(done_job)
        except Exception as exc:
            print(f"[WARN] Batch script generation failed ({exc}); falling back to realtime.")
            data = generate_script_realtime(client, prompt)
    else:
        data = generate_script_realtime(client, prompt)

    normalized = normalize_script_data(
        data,
        has_sports_source=has_sports_source,
        has_economy_source=has_economy_source,
    )
    if return_raw:
        return (*normalized, data)
    return normalized


def _write_audio_bytes(audio_bytes, out_path):
    if audio_bytes[:4] == b"RIFF":
        with open(out_path, "wb") as f:
            f.write(audio_bytes)
        return
    # Raw PCM fallback (Gemini TTS default: 16-bit mono 24kHz)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(audio_bytes)


def _is_retryable_tts_error(exc):
    msg = str(exc).lower()
    markers = ("429", "resource_exhausted", "rate", "quota", "too many requests", "503", "500", "temporarily unavailable")
    return any(m in msg for m in markers)


def _extract_retry_delay_sec(exc, default_sec):
    m = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s", str(exc), re.IGNORECASE)
    if m:
        return max(default_sec, int(float(m.group(1))) + 2)
    return default_sec


def synthesize_line_realtime(client, item, out_path):
    voice_name = VOICE_NAMES.get(item["speaker"], "Kore")
    style = TONE_GUIDE.get(item["emotion"], TONE_GUIDE["neutral"])
    spoken_text = normalize_reading(item.get("reading") or item["text"])
    print(f"[TTS] speaker={item['speaker']} voice={voice_name} -> {out_path}")

    backoffs = [15, 30, 60, 90, 120]
    for attempt in range(len(backoffs) + 1):
        try:
            interaction = client.interactions.create(
                model=TTS_MODEL,
                input=[{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": spoken_text,
                        "annotations": [{
                            "type": "speech_metadata",
                            "style": style,
                        }],
                    }],
                }],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [
                        {"voice": voice_name},
                    ]
                },
            )
            audio_bytes = base64.b64decode(interaction.output_audio.data)
            _write_audio_bytes(audio_bytes, out_path)
            return
        except Exception as exc:
            if attempt < len(backoffs) and _is_retryable_tts_error(exc):
                delay = _extract_retry_delay_sec(exc, backoffs[attempt])
                print(f"[WARN] TTS rate limit/transient error (attempt {attempt + 1}/{len(backoffs)}), sleeping {delay}s: {exc}")
                time.sleep(delay)
                continue
            raise


def _extract_audio_b64_from_batch_record(record):
    resp = record.get("response") or {}
    candidates = resp.get("candidates") or []
    if not candidates:
        return None
    parts = (candidates[0].get("content") or {}).get("parts") or []
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data") or {}
        if inline.get("data"):
            return inline["data"]
    return None


def synthesize_lines_batch(client, lines, timeout_sec, poll_sec):
    jsonl_path = os.path.join(OUT_DIR, "_tts_batch_input.jsonl")
    completed = set()
    try:
        with open(jsonl_path, "w", encoding="utf-8") as f:
            for i, item in enumerate(lines):
                voice_name = VOICE_NAMES.get(item["speaker"], "Kore")
                style = TONE_GUIDE.get(item["emotion"], TONE_GUIDE["neutral"])
                spoken_text = normalize_reading(item.get("reading") or item["text"])
                entry = {
                    "key": f"{i:02d}",
                    "request": {
                        "contents": [{
                            "role": "user",
                            "parts": [{"text": f"{style}読み上げてください: {spoken_text}"}],
                        }],
                        "generation_config": {
                            "response_modalities": ["AUDIO"],
                            "speech_config": {
                                "voice_config": {
                                    "prebuilt_voice_config": {"voice_name": voice_name}
                                }
                            },
                        },
                    },
                }
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        try:
            uploaded = client.files.upload(file=jsonl_path, config={"mime_type": "jsonl"})
        except Exception:
            uploaded = client.files.upload(file=jsonl_path, config={"mime_type": "text/plain"})

        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        job = client.batches.create(
            model=TTS_MODEL,
            src=uploaded.name,
            config={"display_name": f"news-tts-{ts}"},
        )
        print(f"[BATCH] TTS job created: {job.name} (model={TTS_MODEL}, lines={len(lines)})")
        done_job = _wait_batch_job(client, job.name, timeout_sec, poll_sec)

        dest = getattr(done_job, "dest", None)
        file_name = getattr(dest, "file_name", None) if dest else None
        if not file_name:
            raise RuntimeError("TTS batch job completed without dest.file_name")

        raw_bytes = client.files.download(file=file_name)
        raw_text = raw_bytes.decode("utf-8") if isinstance(raw_bytes, (bytes, bytearray)) else str(raw_bytes)
        for line_str in raw_text.splitlines():
            if not line_str.strip():
                continue
            rec = json.loads(line_str)
            key = rec.get("key")
            b64 = _extract_audio_b64_from_batch_record(rec)
            if key is not None and b64:
                idx = int(key)
                out_path = os.path.join(OUT_DIR, f"{idx:02d}.wav")
                _write_audio_bytes(base64.b64decode(b64), out_path)
                completed.add(idx)
    except Exception as exc:
        print(f"[WARN] Batch TTS failed ({exc}); remaining lines will fall back to realtime.")
    finally:
        if os.path.exists(jsonl_path):
            os.remove(jsonl_path)
    return completed


def _resolve_irodori_batch_url(api_url):
    base = (api_url or "").strip().rstrip("/")
    if not base:
        return ""
    if base.endswith("/synthesize-batch"):
        return base
    return f"{base}/synthesize-batch"


def synthesize_items_irodori(
    items,
    out_dir,
    api_url,
    api_token="",
    timeout_sec=420,
    key_fn=None,
    filename_fn=None,
    max_retries=2,
    use_reading=False,
):
    endpoint = _resolve_irodori_batch_url(api_url)
    if not endpoint:
        raise RuntimeError("IRODORI_API_URL is not configured")

    key_fn = key_fn or (lambda idx, item: f"{idx:02d}")
    filename_fn = filename_fn or (lambda idx, item: f"{idx:02d}.wav")

    payload_items = []
    key_to_filename = {}
    for idx, item in enumerate(items):
        key = str(key_fn(idx, item))
        filename = filename_fn(idx, item)
        emotion = item.get("emotion", "neutral")
        if use_reading:
            spoken_text = normalize_reading(item.get("reading") or item["text"])
        else:
            spoken_text = normalize_text_for_irodori(item.get("text") or item.get("reading") or "")
        payload_items.append({
            "key": key,
            "speaker": item["speaker"],
            "emotion": emotion,
            "text": spoken_text,
            "style_caption": IRODORI_STYLE_CAPTIONS.get(emotion, IRODORI_STYLE_CAPTIONS["neutral"]),
        })
        key_to_filename[key] = filename

    body = json.dumps({"items": payload_items, "sample_rate": 24000}, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "my-ai-news/1.0",
    }
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    backoffs = [10, 20]
    resp_data = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as res:
                resp_data = json.loads(res.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            if attempt < max_retries and exc.code in (500, 502, 503, 504):
                delay = backoffs[min(attempt, len(backoffs) - 1)]
                print(f"[WARN] Irodori TTS HTTP {exc.code} (attempt {attempt + 1}/{max_retries + 1}), retrying in {delay}s: {err_body}")
                time.sleep(delay)
                continue
            raise RuntimeError(f"Irodori TTS HTTP {exc.code}: {err_body or exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < max_retries:
                delay = backoffs[min(attempt, len(backoffs) - 1)]
                print(f"[WARN] Irodori TTS connection/timeout error (attempt {attempt + 1}/{max_retries + 1}), retrying in {delay}s: {exc}")
                time.sleep(delay)
                continue
            raise RuntimeError(f"Irodori TTS request failed: {exc}") from exc

    if not isinstance(resp_data, dict):
        raise RuntimeError("Irodori TTS returned unexpected non-object JSON response")

    for err in resp_data.get("errors") or []:
        print(f"[WARN] Irodori TTS item error: {err}")

    completed = set()
    for rec in resp_data.get("results") or []:
        key = str(rec.get("key", ""))
        b64 = rec.get("audio_b64")
        if key in key_to_filename and b64:
            out_path = os.path.join(out_dir, key_to_filename[key])
            _write_audio_bytes(base64.b64decode(b64), out_path)
            completed.add(key)

    return completed


def make_audio(
    client,
    lines,
    mode,
    timeout_sec,
    poll_sec,
    min_interval_sec=6.5,
    tts_provider=None,
    irodori_api_url=None,
    irodori_api_token=None,
    irodori_timeout_sec=None,
    fallback_gemini=None,
):
    provider = (tts_provider or TTS_PROVIDER or "gemini").strip().lower()
    completed = set()

    if provider == "irodori":
        api_url = IRODORI_API_URL if irodori_api_url is None else irodori_api_url
        api_token = IRODORI_API_TOKEN if irodori_api_token is None else irodori_api_token
        req_timeout = IRODORI_TIMEOUT_SEC if irodori_timeout_sec is None else irodori_timeout_sec
        allow_fallback = IRODORI_FALLBACK_GEMINI if fallback_gemini is None else fallback_gemini
        try:
            done_keys = synthesize_items_irodori(
                lines,
                OUT_DIR,
                api_url=api_url,
                api_token=api_token,
                timeout_sec=req_timeout,
            )
            for k in done_keys:
                completed.add(int(k))
        except Exception as exc:
            if not allow_fallback:
                raise
            print(f"[WARN] Irodori TTS failed ({exc}); falling back to Gemini TTS.")

        remaining = [(i, item) for i, item in enumerate(lines) if i not in completed]
        if remaining and not allow_fallback:
            missing_keys = [f"{i:02d}" for i, _ in remaining]
            raise RuntimeError(f"Irodori TTS did not complete all lines: missing={missing_keys}")
        if remaining:
            print(f"[WARN] Falling back to Gemini TTS for {len(remaining)} remaining line(s).")
            if mode == "batch":
                # Remap remaining items so batch keys match original line indices
                # Note: synthesize_lines_batch keys by enumerate(lines); run realtime for partial fallback
                pass
    elif mode == "batch":
        completed = synthesize_lines_batch(client, lines, timeout_sec, poll_sec)

    last_call_ts = 0.0
    for i, item in enumerate(lines):
        filename = f"{i:02d}.wav"
        out_path = os.path.join(OUT_DIR, filename)
        if i not in completed:
            if last_call_ts > 0.0:
                wait = min_interval_sec - (time.monotonic() - last_call_ts)
                if wait > 0:
                    time.sleep(wait)
            last_call_ts = time.monotonic()
            synthesize_line_realtime(client, item, out_path)
            last_call_ts = time.monotonic()
        item["audio"] = f"data/{filename}"


def parse_args():
    parser = argparse.ArgumentParser(description="Generate daily AI news script and WAV audio.")
    parser.add_argument(
        "--mode",
        choices=["realtime", "batch"],
        default=os.environ.get("EXECUTION_MODE", "realtime"),
        help="realtime for immediate dev execution, batch for 50%%-off Gemini Batch API",
    )
    parser.add_argument(
        "--batch-timeout",
        type=int,
        default=int(os.environ.get("BATCH_TIMEOUT_SEC", "2700")),
        help="Max seconds to wait for a batch job before falling back to realtime",
    )
    parser.add_argument(
        "--batch-poll",
        type=int,
        default=int(os.environ.get("BATCH_POLL_SEC", "15")),
        help="Polling interval in seconds for batch jobs",
    )
    parser.add_argument(
        "--slot",
        choices=["auto", "morning", "noon", "night", "midnight"],
        default=os.environ.get("BROADCAST_SLOT", "auto"),
        help="Broadcast slot override (auto resolves from cron or JST hour)",
    )
    parser.add_argument(
        "--tts-interval",
        type=float,
        default=float(os.environ.get("TTS_MIN_INTERVAL_SEC", "6.5")),
        help="Minimum interval in seconds between realtime TTS API requests to avoid RPM limits",
    )
    parser.add_argument(
        "--scheduled",
        action="store_true",
        default=_parse_bool(os.environ.get("SCHEDULED_RUN", "")),
        help="Enable scheduled broadcast mode (holiday skip and scheduled_at output)",
    )
    parser.add_argument(
        "--check-schedule",
        action="store_true",
        help="Evaluate whether this scheduled run should execute, emit GITHUB_OUTPUT, and exit",
    )
    parser.add_argument(
        "--tts-provider",
        choices=["gemini", "irodori"],
        default=TTS_PROVIDER if TTS_PROVIDER in ("gemini", "irodori") else "gemini",
        help="TTS backend provider (gemini or irodori)",
    )
    parser.add_argument(
        "--irodori-url",
        default=IRODORI_API_URL,
        help="Irodori-TTS HTTP endpoint URL (e.g. Modal app URL)",
    )
    parser.add_argument(
        "--irodori-timeout",
        type=int,
        default=IRODORI_TIMEOUT_SEC,
        help="Timeout in seconds for Irodori-TTS batch HTTP request",
    )
    parser.add_argument(
        "--no-irodori-fallback",
        action="store_true",
        help="Disable automatic fallback to Gemini TTS when Irodori-TTS fails",
    )
    parser.add_argument(
        "--history-url",
        default=HISTORY_URL,
        help="URL of published history.json to avoid duplicate news across broadcasts",
    )
    parser.add_argument(
        "--history-hours",
        type=float,
        default=HISTORY_WINDOW_HOURS,
        help="Lookback window in hours for duplicate news filtering (0 disables)",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Disable broadcast history deduplication for this run",
    )
    return parser.parse_args()


def _write_github_outputs(schedule_info):
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if not gh_out:
        return
    with open(gh_out, "a", encoding="utf-8") as f:
        f.write(f"should_run={'true' if schedule_info['should_run'] else 'false'}\n")
        f.write(f"slot={schedule_info['slot']}\n")
        f.write(f"target_date={schedule_info['target_date'].isoformat()}\n")
        f.write(f"scheduled_at={schedule_info['scheduled_at'] or ''}\n")


def main():
    args = parse_args()
    now_jst = datetime.now(JST)
    schedule_info = resolve_schedule(
        now_jst=now_jst,
        event_name=os.environ.get("GITHUB_EVENT_NAME", ""),
        triggered_cron=os.environ.get("GITHUB_EVENT_SCHEDULE", ""),
        forced_slot=args.slot,
        scheduled_run=args.scheduled,
    )
    print(
        f"[SCHEDULE] should_run={schedule_info['should_run']} slot={schedule_info['slot']} "
        f"target_date={schedule_info['target_date']} scheduled_at={schedule_info['scheduled_at']}"
    )
    _write_github_outputs(schedule_info)
    if args.check_schedule or not schedule_info["should_run"]:
        return

    os.makedirs(OUT_DIR, exist_ok=True)
    print(
        f"[INFO] mode={args.mode}, tts_provider={args.tts_provider}, script_model={SCRIPT_MODEL}, "
        f"tts_model={TTS_MODEL}, tts_interval={args.tts_interval}s"
    )

    effective_history_hours = 0 if args.no_history else args.history_hours
    history_path = os.path.join(OUT_DIR, "history.json")
    script_path = os.path.join(OUT_DIR, "script.json")
    existing_history = load_broadcast_history(
        local_path=history_path,
        remote_url=args.history_url,
        local_script_path=script_path,
    )
    active_history = filter_active_broadcasts(
        existing_history,
        now_jst=now_jst,
        target_date=schedule_info["target_date"],
        window_hours=effective_history_hours,
    )
    history_excl = extract_history_exclusions(active_history)
    print(
        f"[HISTORY] loaded={len(existing_history)} active={len(active_history)} "
        f"exclude_titles={len(history_excl['titles'])} exclude_links={len(history_excl['links'])} "
        f"exclude_trends={len(history_excl['trend_keywords'])}"
    )

    weather_target_date, weather_day_offset = resolve_weather_target(schedule_info)
    weather_info, previous_weather_info = fetch_weather(
        day_offset=weather_day_offset,
        target_date=weather_target_date,
        include_previous=True,
    )
    headline_items = fetch_nhk_headline_items(
        limit=3,
        exclude_titles=history_excl["titles"],
        exclude_links=history_excl["links"],
    )
    headline_list = [h["title"] for h in headline_items]
    headline_links = {h["link"] for h in headline_items if h.get("link")}
    economy_news = fetch_economy_news(
        limit=16,
        per_feed_limit=5,
        exclude_titles=headline_list,
        exclude_links=headline_links,
        history_titles=history_excl["titles"],
        history_links=history_excl["links"],
    )
    sports_news = fetch_nhk_sports_news(
        limit=8,
        exclude_titles=headline_list,
        exclude_links=headline_links,
        history_titles=history_excl["titles"],
        history_links=history_excl["links"],
    )
    trends = fetch_sns_trends(limit=8, history_keywords=history_excl["trend_keywords"])
    last_year_events = None
    if schedule_info["slot"] == "night":
        last_year_events = fetch_last_year_events(schedule_info["target_date"])
        print(
            f"[INFO] Fetched last-year playback events ({last_year_events['reference_date']}): "
            f"exact={len(last_year_events['exact_events'])}, nearby={len(last_year_events['nearby_events'])}"
        )

    from google import genai

    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options={"api_version": "v1beta"},
    )

    prompt = build_prompt(
        headline_list,
        weather_info,
        trends,
        slot=schedule_info["slot"],
        target_date=schedule_info["target_date"],
        sports_news=sports_news,
        economy_news=economy_news,
        previous_weather_info=previous_weather_info,
        last_year_events=last_year_events,
        recent_topics=history_excl["prompt_topics"],
    )
    sns_trend, lines, sports_articles, economy_articles, raw_script_data = generate_script(
        client,
        prompt,
        args.mode,
        args.batch_timeout,
        args.batch_poll,
        has_sports_source=bool(sports_news),
        has_economy_source=bool(economy_news),
        return_raw=True,
    )
    make_audio(
        client,
        lines,
        args.mode,
        args.batch_timeout,
        args.batch_poll,
        min_interval_sec=args.tts_interval,
        tts_provider=args.tts_provider,
        irodori_api_url=args.irodori_url,
        irodori_timeout_sec=args.irodori_timeout,
        fallback_gemini=False if args.no_irodori_fallback else IRODORI_FALLBACK_GEMINI,
    )

    generated_at = datetime.now(JST)
    program_id = generated_at.strftime("%Y%m%d-%H%M")
    target_date = schedule_info["target_date"]
    program = {
        "id": program_id,
        "slot": schedule_info["slot"],
        "weather": weather_info,
        "headlines": headline_list,
        "economy": economy_articles,
        "sports": sports_articles,
        "holidays": get_jp_holidays_for_years(target_date.year, target_date.year + 1),
        "sns_trend": {
            "keyword": sns_trend.get("keyword", ""),
            "summary": sns_trend.get("summary", ""),
            "source": "Google Trends JP",
        },
        "lines": lines,
    }
    if schedule_info["scheduled_at"]:
        program["scheduled_at"] = schedule_info["scheduled_at"]

    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(program, f, ensure_ascii=False, indent=2)
    print(f"[INFO] Generated {len(lines)} lines -> {script_path}")

    history_entry = build_broadcast_history_entry(
        program_id=program_id,
        slot=schedule_info["slot"],
        target_date=target_date,
        generated_at=generated_at,
        headline_items=headline_items,
        economy_articles=economy_articles,
        economy_candidates=economy_news,
        sports_articles=sports_articles,
        sports_candidates=sports_news,
        sns_trend=sns_trend,
        trend_candidates=trends,
        raw_script_data=raw_script_data,
    )
    saved_history = save_broadcast_history(
        history_path,
        existing_history,
        history_entry,
        now_jst=generated_at,
    )
    print(f"[HISTORY] Saved {len(saved_history['broadcasts'])} broadcast(s) -> {history_path}")


if __name__ == "__main__":
    main()
