import json
import os
import time
import urllib.request
import wave
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai
from google.genai import types

OUT_DIR = "public/data"
os.makedirs(OUT_DIR, exist_ok=True)

# 1. Open-Meteoから今日の天気を取得（高松市の緯度経度・必要に応じて変更）
WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=34.3401&longitude=134.0434"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    "&timezone=Asia%2FTokyo&forecast_days=1"
)
with urllib.request.urlopen(WEATHER_URL) as res:
    w_data = json.loads(res.read().decode("utf-8"))["daily"]

def code_to_weather(code):
    if code == 0: return ("快晴", "☀️")
    if code in (1, 2, 3): return ("晴れ時々曇り", "⛅")
    if code in (45, 48): return ("霧", "🌫️")
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82): return ("雨", "☔")
    if code in (71, 73, 75, 85, 86): return ("雪", "⛄")
    if code in (95, 96, 99): return ("雷雨", "⛈️")
    return ("曇り", "☁️")

w_text, w_icon = code_to_weather(w_data["weather_code"][0])
weather_info = {
    "text": w_text,
    "icon": w_icon,
    "max": round(w_data["temperature_2m_max"][0]),
    "min": round(w_data["temperature_2m_min"][0]),
    "rain": w_data["precipitation_probability_max"][0],
}

# 2. RSSから最新ニュースを3件取得
feed = feedparser.parse("https://www.nhk.or.jp/rss/news/cat0.xml")
headlines = "\n".join([f"- {e.title}" for e in feed.entries[:3]])

# 3. Geminiで「ニュース → 討論 → お天気 → 締め」の台本JSONを生成
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
以下のニュース見出しと天気情報から、朝の短い情報番組の台本をJSON配列で作成してください。

【出演者】
- caster（女性メインキャスター）：明るく進行役。生活者目線で疑問を投げかける。
- commentator（男性コメンテーター）：落ち着いたトーン。背景や課題を少し鋭い視点で解説・意見する。
- weather（お天気お姉さん）：元気で親しみやすい。

【番組の流れ】
1. casterの朝の挨拶（scene: "studio"）
2. 3件のニュースを順番に紹介。各ニュースをcasterが読み上げた直後に、casterとcommentatorで2〜3往復の短い討論・意見交換を行う（討論中は scene: "discussion"）。
3. casterからお天気コーナーへバトンタッチし、weatherが今日の天気と服装アドバイスを伝える（scene: "weather_map"）。
4. casterの締めの挨拶（scene: "studio"）。

【出力形式（JSON配列のみ・余計な説明不要）】
{{"speaker": "caster"|"commentator"|"weather", "scene": "studio"|"discussion"|"weather_map", "emotion": "neutral"|"happy"|"serious", "text": "読み上げ文"}}

【ルール】
- 1セリフはテンポよく1〜2文（40〜80文字程度）に収めること。
- 単なる相槌ではなく、討論では異なる視点や具体的な論点を1つ入れること。
- 事件・事故・暗い話題は必ず emotion を "serious" にすること。

ニュース:
{headlines}

今日の天気:
天気={weather_info['text']}, 最高気温={weather_info['max']}℃, 最低気温={weather_info['min']}℃, 降水確率={weather_info['rain']}%
"""

res = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=prompt,
    config={"response_mime_type": "application/json"},
)
lines = json.loads(res.text)

# 4. Gemini 3.8 Flash-Lite TTSで各セリフをWAVに変換
VOICE_NAMES = {
    "caster": "voice_u7yy7mlhbplw",        # 落ち着いた女性ボイス
    "commentator": "Charon", # 落ち着いた男性ボイス
    "weather": "Aoede",      # 明るめの女性ボイス
}

TONE_GUIDE = {
    "neutral": "ニュースキャスターのように聞き取りやすく落ち着いたトーンで読んでください:",
    "happy": "朝の番組らしく明るく親しみやすいトーンで読んでください:",
    "serious": "真剣で落ち着いたトーンで丁寧に読んでください:",
}

def save_wav(filepath, pcm_bytes, sample_rate=24000):
    with wave.open(filepath, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)

def make_audio():
    for i, item in enumerate(lines):
        filename = f"{i:02d}.wav"
        voice_name = VOICE_NAMES.get(item["speaker"], "Kore")
        tone = TONE_GUIDE.get(item["emotion"], TONE_GUIDE["neutral"])

        tts_res = client.models.generate_content(
            model="gemini-3.8-flash-lite-tts",
            contents=f"{tone}\n{item['text']}",
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name
                        )
                    )
                ),
            ),
        )

        # 音声データ（PCM）を取り出してWAV保存
        pcm_data = tts_res.candidates[0].content.parts[0].inline_data.data
        save_wav(f"{OUT_DIR}/{filename}", pcm_data)
        item["audio"] = f"data/{filename}"

        # 無料枠のレート制限（RPM）回避のため少し待機
        time.sleep(1.0)

make_audio()

# 5. script.json に保存
jst = timezone(timedelta(hours=9))
program = {
    "id": datetime.now(jst).strftime("%Y%m%d-%H%M"),
    "weather": weather_info,
    "lines": lines,
}
with open(f"{OUT_DIR}/script.json", "w", encoding="utf-8") as f:
    json.dump(program, f, ensure_ascii=False, indent=2)
