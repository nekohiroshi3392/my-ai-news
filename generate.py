import asyncio
import json
import os
from datetime import datetime, timezone, timedelta
import feedparser
import edge_tts
from google import genai

# 保存先フォルダ作成
OUT_DIR = "public/data"
os.makedirs(OUT_DIR, exist_ok=True)

# 1. RSSから最新ニュースを3件取得（例: NHKニュース）
feed = feedparser.parse("https://www.nhk.or.jp/rss/news/cat0.xml")
headlines = "\n".join([f"- {e.title}" for e in feed.entries[:3]])

# 2. Geminiで感情・話者タグ付きJSON台本を生成
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
以下のニュース見出しから、朝の短いニュース番組の台本をJSON配列で作成してください。
各要素は {{"speaker": "caster"または"weather", "emotion": "neutral"|"happy"|"serious", "text": "読み上げ文"}} にしてください。
事件・事故は必ず serious にしてください。余計な説明は不要でJSONのみ出力してください。

ニュース:
{headlines}
"""

res = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=prompt,
    config={"response_mime_type": "application/json"},
)
lines = json.loads(res.text)

# 3. 各セリフをMP3に変換
VOICES = {
    "caster": {"voice": "ja-JP-NanamiNeural", "rate": "+0%", "pitch": "+0Hz"},
    "weather": {"voice": "ja-JP-NanamiNeural", "rate": "+5%", "pitch": "+20Hz"},
}
# ※男性キャスターにしたい場合は "ja-JP-KeitaNeural" を指定

async def make_audio():
    for i, item in enumerate(lines):
        filename = f"{i:02d}.mp3"
        cfg = VOICES.get(item["speaker"], VOICES["caster"])
        communicate = edge_tts.Communicate(
            item["text"],
            cfg["voice"],
            rate=cfg["rate"],
            pitch=cfg["pitch"],
        )
        await communicate.save(f"{OUT_DIR}/{filename}")
        item["audio"] = f"data/{filename}"

asyncio.run(make_audio())

# 4. 番組ID（日時）を付けて script.json に保存
jst = timezone(timedelta(hours=9))
program = {
    "id": datetime.now(jst).strftime("%Y%m%d-%H%M"),
    "lines": lines,
}
with open(f"{OUT_DIR}/script.json", "w", encoding="utf-8") as f:
    json.dump(program, f, ensure_ascii=False, indent=2)
