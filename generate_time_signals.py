import argparse
import base64
import json
import os
import time
from datetime import datetime

from generate import (
    IRODORI_API_TOKEN,
    IRODORI_API_URL,
    IRODORI_FALLBACK_GEMINI,
    IRODORI_TIMEOUT_SEC,
    JST,
    TONE_GUIDE,
    TTS_MODEL,
    TTS_PROVIDER,
    VOICE_NAMES,
    _extract_audio_b64_from_batch_record,
    _wait_batch_job,
    _write_audio_bytes,
    get_jp_holidays_for_years,
    normalize_reading,
    synthesize_items_irodori,
    synthesize_line_realtime,
)

DEFAULT_OUT_DIR = "public/audio/time"
DEFAULT_TIME_SIGNAL_HOURS = [1, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23]

HOUR_READINGS = {
    0: "ごぜんれいじ",
    1: "ごぜんいちじ",
    2: "ごぜんにじ",
    3: "ごぜんさんじ",
    4: "ごぜんよじ",
    5: "ごぜんごじ",
    6: "ごぜんろくじ",
    7: "ごぜんしちじ",
    8: "ごぜんはちじ",
    9: "ごぜんくじ",
    10: "ごぜんじゅうじ",
    11: "ごぜんじゅういちじ",
    12: "ごごじゅうにじ",
    13: "ごごいちじ",
    14: "ごごにじ",
    15: "ごごさんじ",
    16: "ごごよじ",
    17: "ごごごじ",
    18: "ごごろくじ",
    19: "ごごしちじ",
    20: "ごごはちじ",
    21: "ごごくじ",
    22: "ごごじゅうじ",
    23: "ごごじゅういちじ",
}


def format_time_signal_text(hour):
    if not 0 <= hour <= 23:
        raise ValueError(f"hour must be 0..23, got {hour}")
    if hour < 12:
        return f"午前{hour}時をお知らせします。"
    if hour == 12:
        return "午後12時をお知らせします。"
    return f"午後{hour - 12}時をお知らせします。"


def format_time_signal_reading(hour):
    if hour not in HOUR_READINGS:
        raise ValueError(f"hour must be 0..23, got {hour}")
    return f"{HOUR_READINGS[hour]}を、おしらせします。"


def parse_hours_arg(raw):
    value = (raw or "scheduled").strip().lower()
    if value == "scheduled":
        return list(DEFAULT_TIME_SIGNAL_HOURS)
    if value == "all":
        return list(range(24))

    hours = []
    seen = set()
    for part in value.split(","):
        token = part.strip()
        if not token:
            continue
        hour = int(token)
        if not 0 <= hour <= 23:
            raise ValueError(f"Invalid hour '{token}': must be between 0 and 23")
        if hour not in seen:
            seen.add(hour)
            hours.append(hour)

    if not hours:
        raise ValueError("No valid hours specified")
    return hours


def build_time_signal_items(hours, speaker="caster", emotion="happy"):
    items = []
    for hour in hours:
        filename = f"{hour:02d}.wav"
        items.append({
            "hour": hour,
            "speaker": speaker,
            "emotion": emotion,
            "text": format_time_signal_text(hour),
            "reading": format_time_signal_reading(hour),
            "filename": filename,
            "audio": f"audio/time/{filename}",
        })
    return items


def synthesize_time_signals_batch(client, items, out_dir, timeout_sec, poll_sec):
    jsonl_path = os.path.join(out_dir, "_time_signal_batch_input.jsonl")
    completed = set()
    try:
        with open(jsonl_path, "w", encoding="utf-8") as f:
            for item in items:
                voice_name = VOICE_NAMES.get(item["speaker"], "Kore")
                style = TONE_GUIDE.get(item["emotion"], TONE_GUIDE["neutral"])
                spoken_text = normalize_reading(item["reading"])
                entry = {
                    "key": f"{item['hour']:02d}",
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

        ts = datetime.now(JST).strftime("%Y%m%d-%H%M%S")
        job = client.batches.create(
            model=TTS_MODEL,
            src=uploaded.name,
            config={"display_name": f"time-signal-tts-{ts}"},
        )
        print(f"[BATCH] Time signal TTS job created: {job.name} (model={TTS_MODEL}, count={len(items)})")
        done_job = _wait_batch_job(client, job.name, timeout_sec, poll_sec)

        dest = getattr(done_job, "dest", None)
        file_name = getattr(dest, "file_name", None) if dest else None
        if not file_name:
            raise RuntimeError("Time signal TTS batch job completed without dest.file_name")

        raw_bytes = client.files.download(file=file_name)
        raw_text = raw_bytes.decode("utf-8") if isinstance(raw_bytes, (bytes, bytearray)) else str(raw_bytes)
        for line_str in raw_text.splitlines():
            if not line_str.strip():
                continue
            rec = json.loads(line_str)
            key = rec.get("key")
            b64 = _extract_audio_b64_from_batch_record(rec)
            if key is not None and b64:
                hour = int(key)
                out_path = os.path.join(out_dir, f"{hour:02d}.wav")
                _write_audio_bytes(base64.b64decode(b64), out_path)
                completed.add(hour)
    except Exception as exc:
        print(f"[WARN] Batch time signal TTS failed ({exc}); remaining hours will fall back to realtime.")
    finally:
        if os.path.exists(jsonl_path):
            os.remove(jsonl_path)
    return completed


def generate_audio_files(
    client,
    items,
    out_dir,
    mode,
    timeout_sec,
    poll_sec,
    min_interval_sec=6.5,
    force=False,
    tts_provider=None,
    irodori_api_url=None,
    irodori_api_token=None,
    irodori_timeout_sec=None,
    fallback_gemini=None,
    client_factory=None,
):
    pending = []
    for item in items:
        out_path = os.path.join(out_dir, item["filename"])
        if not force and os.path.exists(out_path) and os.path.getsize(out_path) > 44:
            print(f"[SKIP] {out_path} already exists")
            continue
        pending.append(item)

    if not pending:
        print("[INFO] All requested time signal WAV files already exist.")
        return

    provider = (tts_provider or TTS_PROVIDER or "gemini").strip().lower()
    completed = set()

    if provider == "irodori":
        api_url = IRODORI_API_URL if irodori_api_url is None else irodori_api_url
        api_token = IRODORI_API_TOKEN if irodori_api_token is None else irodori_api_token
        req_timeout = IRODORI_TIMEOUT_SEC if irodori_timeout_sec is None else irodori_timeout_sec
        allow_fallback = IRODORI_FALLBACK_GEMINI if fallback_gemini is None else fallback_gemini
        try:
            done_keys = synthesize_items_irodori(
                pending,
                out_dir,
                api_url=api_url,
                api_token=api_token,
                timeout_sec=req_timeout,
                key_fn=lambda idx, item: f"{item['hour']:02d}",
                filename_fn=lambda idx, item: item["filename"],
                use_reading=True,
            )
            for k in done_keys:
                completed.add(int(k))
        except Exception as exc:
            if not allow_fallback:
                raise
            print(f"[WARN] Irodori time signal TTS failed ({exc}); falling back to Gemini TTS.")

        remaining = [item for item in pending if item["hour"] not in completed]
        if not remaining:
            return
        if not allow_fallback:
            missing = [f"{item['hour']:02d}" for item in remaining]
            raise RuntimeError(f"Irodori time signal TTS did not complete all hours: missing={missing}")
        pending = remaining
        if client is None:
            if client_factory is not None:
                client = client_factory()
            else:
                from google import genai

                client = genai.Client(
                    api_key=os.environ["GEMINI_API_KEY"],
                    http_options={"api_version": "v1beta"},
                )

    if mode == "batch":
        completed.update(synthesize_time_signals_batch(client, pending, out_dir, timeout_sec, poll_sec))

    last_call_ts = 0.0
    for item in pending:
        if item["hour"] in completed:
            continue
        out_path = os.path.join(out_dir, item["filename"])
        if last_call_ts > 0.0:
            wait = min_interval_sec - (time.monotonic() - last_call_ts)
            if wait > 0:
                time.sleep(wait)
        last_call_ts = time.monotonic()
        synthesize_line_realtime(client, item, out_path)
        last_call_ts = time.monotonic()


def write_manifest(out_dir, items, speaker="caster", holiday_years=5, now_jst=None):
    now_jst = now_jst or datetime.now(JST)
    manifest_path = os.path.join(out_dir, "manifest.json")

    existing_hours = {}
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if isinstance(existing.get("hours"), dict):
                existing_hours = existing["hours"]
        except Exception:
            existing_hours = {}

    for item in items:
        existing_hours[str(item["hour"])] = {
            "audio": item["audio"],
            "text": item["text"],
        }

    end_year = now_jst.year + max(1, holiday_years) - 1
    manifest = {
        "speaker": speaker,
        "generated_at": now_jst.isoformat(),
        "hours": dict(sorted(existing_hours.items(), key=lambda kv: int(kv[0]))),
        "holidays": get_jp_holidays_for_years(now_jst.year, end_year),
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[INFO] Wrote {manifest_path} ({len(manifest['hours'])} hours, {len(manifest['holidays'])} holidays)")
    return manifest_path


def parse_args():
    parser = argparse.ArgumentParser(description="Pre-generate hourly time signal WAV files and manifest.")
    parser.add_argument(
        "--mode",
        choices=["batch", "realtime"],
        default=os.environ.get("EXECUTION_MODE", "batch"),
        help="batch for 50%%-off Gemini Batch API, realtime for sequential synthesis",
    )
    parser.add_argument(
        "--hours",
        default="scheduled",
        help="scheduled (default 15 hours), all (0-23), or comma-separated hours (e.g. 9,20,1)",
    )
    parser.add_argument(
        "--speaker",
        default="caster",
        choices=list(VOICE_NAMES.keys()),
        help="Speaker voice to use for time signals",
    )
    parser.add_argument(
        "--out-dir",
        default=DEFAULT_OUT_DIR,
        help="Output directory for WAV files and manifest.json",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing WAV files instead of skipping them",
    )
    parser.add_argument(
        "--manifest-only",
        action="store_true",
        help="Only write manifest.json (skip TTS API calls)",
    )
    parser.add_argument(
        "--holiday-years",
        type=int,
        default=5,
        help="Number of years of JP holidays to embed in manifest.json",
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
        "--tts-interval",
        type=float,
        default=float(os.environ.get("TTS_MIN_INTERVAL_SEC", "6.5")),
        help="Minimum interval in seconds between realtime TTS API requests",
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


def _create_gemini_client():
    from google import genai

    return genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options={"api_version": "v1beta"},
    )


def main():
    args = parse_args()
    hours = parse_hours_arg(args.hours)
    items = build_time_signal_items(hours, speaker=args.speaker)
    os.makedirs(args.out_dir, exist_ok=True)

    if not args.manifest_only:
        client = _create_gemini_client() if args.tts_provider == "gemini" else None
        print(
            f"[INFO] Generating time signals: hours={hours}, speaker={args.speaker}, "
            f"mode={args.mode}, tts_provider={args.tts_provider}, tts_model={TTS_MODEL}, out_dir={args.out_dir}"
        )
        generate_audio_files(
            client=client,
            items=items,
            out_dir=args.out_dir,
            mode=args.mode,
            timeout_sec=args.batch_timeout,
            poll_sec=args.batch_poll,
            min_interval_sec=args.tts_interval,
            force=args.force,
            tts_provider=args.tts_provider,
            irodori_api_url=args.irodori_url,
            irodori_timeout_sec=args.irodori_timeout,
            fallback_gemini=False if args.no_irodori_fallback else IRODORI_FALLBACK_GEMINI,
            client_factory=_create_gemini_client,
        )

    write_manifest(
        out_dir=args.out_dir,
        items=items,
        speaker=args.speaker,
        holiday_years=args.holiday_years,
    )


if __name__ == "__main__":
    main()
