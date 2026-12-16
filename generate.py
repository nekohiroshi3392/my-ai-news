import argparse
import base64
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import wave
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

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
NHK_SPORTS_RSS_URL = "https://www.nhk.or.jp/rss/news/cat7.xml"
ECONOMY_RSS_FEEDS = [
    ("ITmedia AI+", "https://rss.itmedia.co.jp/rss/2.0/aiplus.xml"),
    ("CNET Japan", "https://feeds.japan.cnet.com/rss/cnet/all.rdf"),
    ("PC Watch", "https://pc.watch.impress.co.jp/data/rss/1.0/pcw/feed.rdf"),
    ("GIZMODO JP", "https://www.gizmodo.jp/index.xml"),
]
GOOGLE_TRENDS_RSS_URL = "https://trends.google.co.jp/trending/rss?geo=JP"
HT_NS = "https://trends.google.com/trending/rss"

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
                    "category": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "summary": {"type": "STRING"},
                    "source": {"type": "STRING"},
                },
                "required": ["category", "title", "summary", "source"],
            },
        },
        "sports": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "category": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "summary": {"type": "STRING"},
                    "presenter": {
                        "type": "STRING",
                        "enum": ["caster", "commentator"],
                    },
                },
                "required": ["category", "title", "summary", "presenter"],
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
        }
        if event_name == "schedule" and cron in cron_slots:
            slot = cron_slots[cron]
        elif forced_slot in ("morning", "noon", "midnight"):
            slot = forced_slot
        elif 5 <= now_jst.hour < 10:
            slot = "morning"
        elif 10 <= now_jst.hour < 16:
            slot = "noon"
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
    if forced_slot in ("morning", "noon", "midnight"):
        slot = forced_slot
    elif 5 <= now_jst.hour < 11:
        slot = "morning"
    elif 11 <= now_jst.hour < 17:
        slot = "noon"
    else:
        slot = "midnight"

    return {
        "should_run": True,
        "slot": slot,
        "target_date": target_date,
        "scheduled_at": None,
        "day_offset": 0,
    }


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


def _clean_rss_text(text):
    if not text:
        return ""
    cleaned = html.unescape(str(text))
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _is_duplicate_title(title, seen_titles):
    for other in seen_titles:
        if title == other:
            return True
        if len(title) >= 8 and len(other) >= 8 and (title.startswith(other) or other.startswith(title)):
            return True
    return False


def fetch_nhk_headlines(limit=3):
    import feedparser

    feed = feedparser.parse(NHK_RSS_URL)
    return [e.title for e in feed.entries[:limit]]


def fetch_nhk_sports_news(limit=8, exclude_titles=None):
    """NHKスポーツRSSから見出しとリード文を取得する（失敗時は空リストを返す）"""
    try:
        import feedparser

        feed = feedparser.parse(NHK_SPORTS_RSS_URL)
        excluded = [_clean_rss_text(t) for t in (exclude_titles or []) if _clean_rss_text(t)]
        seen = list(excluded)
        items = []
        for entry in getattr(feed, "entries", []) or []:
            raw_title = (
                entry.get("title", "")
                if isinstance(entry, dict)
                else getattr(entry, "title", "")
            )
            title = _clean_rss_text(raw_title)
            if not title or _is_duplicate_title(title, seen):
                continue
            raw_summary = (
                entry.get("summary") or entry.get("description") or ""
                if isinstance(entry, dict)
                else getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
            )
            summary = _clean_rss_text(raw_summary)
            items.append({
                "title": title,
                "summary": summary,
            })
            seen.append(title)
            if len(items) >= limit:
                break
        return items
    except Exception as exc:
        print(f"[WARN] Failed to fetch NHK sports RSS: {exc}")
        return []


def _is_pr_title(title):
    return bool(re.match(r"^(?:[\[【]\s*PR\s*[\]】]|PR[:：])", title or "", re.IGNORECASE))


def fetch_economy_news(limit=16, per_feed_limit=5, exclude_titles=None, feeds=None):
    """テック・経済系RSSからAI・ロボット・ガジェット記事候補を均等に取得する（失敗時は空リストを返す）"""
    import feedparser

    excluded = [_clean_rss_text(t) for t in (exclude_titles or []) if _clean_rss_text(t)]
    seen = list(excluded)
    buckets = []

    for source_name, feed_url in (feeds if feeds is not None else ECONOMY_RSS_FEEDS):
        bucket = []
        try:
            feed = feedparser.parse(feed_url)
            for entry in getattr(feed, "entries", []) or []:
                raw_title = (
                    entry.get("title", "")
                    if isinstance(entry, dict)
                    else getattr(entry, "title", "")
                )
                title = _clean_rss_text(raw_title)
                if not title or _is_pr_title(title) or _is_duplicate_title(title, seen):
                    continue
                raw_summary = (
                    entry.get("summary") or entry.get("description") or ""
                    if isinstance(entry, dict)
                    else getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
                )
                summary = _clean_rss_text(raw_summary)
                if len(summary) > 220:
                    summary = summary[:219] + "…"
                bucket.append({
                    "title": title,
                    "summary": summary,
                    "source": source_name,
                })
                seen.append(title)
                if len(bucket) >= per_feed_limit:
                    break
        except Exception as exc:
            print(f"[WARN] Failed to fetch economy RSS ({source_name}): {exc}")
        if bucket:
            buckets.append(bucket)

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


def fetch_sns_trends(limit=8):
    """Google Trends 日本版RSSから急上昇トレンドを取得する（失敗時は空リストを返す）"""
    try:
        req = urllib.request.Request(
            GOOGLE_TRENDS_RSS_URL,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            xml_bytes = res.read()
        root = ET.fromstring(xml_bytes)
        trends = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            if not title:
                continue
            traffic = (item.findtext(f"{{{HT_NS}}}approx_traffic") or "").strip()
            news_titles = []
            for ni in item.findall(f"{{{HT_NS}}}news_item")[:2]:
                nt = (ni.findtext(f"{{{HT_NS}}}news_item_title") or "").strip()
                if nt:
                    news_titles.append(nt)
            trends.append({
                "keyword": title,
                "traffic": traffic,
                "news": news_titles,
            })
        return trends
    except Exception as exc:
        print(f"[WARN] Failed to fetch Google Trends RSS: {exc}")
        return []


def build_prompt(
    headlines_list,
    weather_info,
    trends,
    slot="morning",
    target_date=None,
    sports_news=None,
    economy_news=None,
    previous_weather_info=None,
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
        for e in economy_items:
            src_tag = f"[{e['source']}] " if e.get("source") else ""
            lead = f" / リード: {e['summary']}" if e.get("summary") else ""
            economy_lines.append(f"- {src_tag}見出し: {e['title']}{lead}")
        economy_block = "\n".join(economy_lines)
        economy_flow_guide = """3. 【経済・テックニュースコーナー（scene: "economy"）】
   - 下記の「経済・テックニュース候補」から**AI・ロボット／ドローン・ガジェット・最新テックの経済／ビジネス話題**を中心に、同一の発表・製品が重複しないよう最大3本（通常3本、候補が少ない場合は取得件数分）を選ぶ。特定分野に偏りすぎないようジャンルバランスも意識すること。
   - 選んだ記事を出力JSONの "economy" 配列に格納する。各要素の "category" には短いジャンル名（例: 生成AI、ロボット、ガジェット、テック経済 等）、"title" には画面用の見出し（20〜36文字程度）、"summary" には画面カード用の2〜3行の簡潔な記事要約（55〜95文字程度）、"source" には候補のメディア名（例: ITmedia AI+、CNET Japan 等）を入れること。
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
        for s in sports_items:
            lead = f" / リード: {s['summary']}" if s.get("summary") else ""
            sports_lines.append(f"- 見出し: {s['title']}{lead}")
        sports_block = "\n".join(sports_lines)
    else:
        sports_block = "- （取得できなかったため、スポーツニュースコーナーは省略し sports は [] にしてください）"

    if len(sports_items) >= 3:
        sports_flow_guide = """4. 【スポーツニュースコーナー（scene: "sports"）】
   - 下記の「スポーツニュース候補」から重複のない3件を選び、出力JSONの "sports" 配列に格納する（index 0・1は presenter: "caster"、index 2は presenter: "commentator"）。
   - 各記事の "category" には短い競技・リーグ名（例: サッカー、プロ野球、NBA、スキー 等）、"title" には画面用の見出し（20〜36文字程度）、"summary" には画面カード用の2〜3行の簡潔な記事要約（55〜95文字程度）を入れること。
   - **キャスター単独パート（sports_index: 0, 1）**: casterが単独で2件を順番に記事としてテンポよく読み上げる（各記事1〜2セリフ、emotion は明るい話題なら "happy" または "neutral"、commentatorとの掛け合いは行わない）。
   - **コメンテーター注目パート（sports_index: 2）**: 続いてcommentatorが、casterが読んだ2件以外の候補から別の1件を選んで紹介・コメントする（1〜2セリフ、speaker は "commentator" のみ）。
   - **コメンテーターの語り口ルール**: 単なる原稿読みではなく、解説者自身の目線で自然に切り込むこと。毎回同じ大袈裟な言い回しにならないよう、記事の主題に合わせて自然な導入（例：「私が今注目しているのは〜」「個人的に気になっているのが〜」「この試合で注目なのが〜」「勝負のポイントとして見たいのが〜」「〇〇選手に注目しているのですが〜」など）を使い分け、見どころ・勝負の鍵・背景への視点を1つ添えること。
   - **事実厳守**: 勝敗・スコア・順位・選手名・チーム名は必ず下記の見出し・リード文に記載された事実のみを用い、記載のない数値や結果を創作しないこと。"""
    elif sports_items:
        sports_flow_guide = """4. 【スポーツニュースコーナー（scene: "sports"）】
   - 下記の「スポーツニュース候補」から最大2件を "sports" 配列に格納し（presenter はすべて "caster"）、casterが単独で記事としてテンポよく読み上げる（各記事1〜2セリフ、sports_index は 0 から順に設定、commentatorパートは省略）。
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
    {{"category": "ジャンル名", "title": "画面カード用の記事見出し", "summary": "画面カード用の2〜3行要約（55〜95文字程度）", "source": "メディア名"}}
  ],
  "sports": [
    {{"category": "競技・リーグ名", "title": "画面カード用の記事見出し", "summary": "画面カード用の2〜3行要約（55〜95文字程度）", "presenter": "caster"|"commentator"}}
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
- text は画面テロップ用の自然な表記（漢字・英字・記号可）、reading は音声合成（TTS）専用の表記にすること。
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
{trends_block}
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

    return normalize_script_data(
        data,
        has_sports_source=has_sports_source,
        has_economy_source=has_economy_source,
    )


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
        choices=["auto", "morning", "noon", "midnight"],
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
    schedule_info = resolve_schedule(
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
    weather_info, previous_weather_info = fetch_weather(
        day_offset=schedule_info["day_offset"],
        target_date=schedule_info["target_date"],
        include_previous=True,
    )
    headline_list = fetch_nhk_headlines(limit=3)
    economy_news = fetch_economy_news(limit=16, per_feed_limit=5, exclude_titles=headline_list)
    sports_news = fetch_nhk_sports_news(limit=8, exclude_titles=headline_list)
    trends = fetch_sns_trends(limit=8)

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
    )
    sns_trend, lines, sports_articles, economy_articles = generate_script(
        client,
        prompt,
        args.mode,
        args.batch_timeout,
        args.batch_poll,
        has_sports_source=bool(sports_news),
        has_economy_source=bool(economy_news),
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

    target_date = schedule_info["target_date"]
    program = {
        "id": datetime.now(JST).strftime("%Y%m%d-%H%M"),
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

    with open(os.path.join(OUT_DIR, "script.json"), "w", encoding="utf-8") as f:
        json.dump(program, f, ensure_ascii=False, indent=2)
    print(f"[INFO] Generated {len(lines)} lines -> {OUT_DIR}/script.json")


if __name__ == "__main__":
    main()
