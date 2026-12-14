"""Modal Serverless GPU app for Irodori-TTS batch synthesis.

Deploy with:
    modal deploy irodori_modal_app.py
"""

import base64
import dataclasses
import hmac
import io
import os
import wave
from pathlib import Path
from typing import Any

import modal

APP_NAME = os.environ.get("IRODORI_MODAL_APP_NAME", "my-ai-news-irodori-tts")
HF_CHECKPOINT = os.environ.get("IRODORI_HF_CHECKPOINT", "Aratako/Irodori-TTS-v5-Small")
GPU_TYPE = os.environ.get("IRODORI_MODAL_GPU", "L4")
HF_CACHE_VOLUME_NAME = "my-ai-news-hf-cache"
VOICES_VOLUME_NAME = "my-ai-news-voices"
AUTH_SECRET_NAME = "irodori-tts-auth"
DEFAULT_CFG_SCALE_STYLE = float(os.environ.get("IRODORI_CFG_SCALE_STYLE", "2.5"))

VOICES_DIR = Path("/voices")
HF_CACHE_DIR = "/hf-cache"

app = modal.App(APP_NAME)
hf_cache_vol = modal.Volume.from_name(HF_CACHE_VOLUME_NAME, create_if_missing=True)
voices_vol = modal.Volume.from_name(VOICES_VOLUME_NAME, create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git", "ffmpeg", "libsndfile1")
    .pip_install("uv", "fastapi[standard]", "pydantic")
    .run_commands(
        "git clone --depth 1 https://github.com/Aratako/Irodori-TTS.git /opt/Irodori-TTS",
        "uv pip install --system --extra-index-url https://download.pytorch.org/whl/cu128 torch torchaudio",
        "uv pip install --system /opt/Irodori-TTS",
        "uv pip install --system --upgrade 'protobuf>=4.25,<6'",
        "PYTHONPATH=/opt/Irodori-TTS python -c \"from google.protobuf.internal import builder; import irodori_tts; print('image-ok')\"",
    )
    .env({
        "HF_HOME": HF_CACHE_DIR,
        "PYTHONPATH": "/opt/Irodori-TTS",
    })
)


def _tensor_to_wav_bytes(audio: Any, sample_rate: int, target_sample_rate: int = 24000) -> tuple[bytes, int, float]:
    """Convert waveform tensor/ndarray into 16-bit mono PCM WAV bytes."""
    import numpy as np
    import torch
    import torchaudio

    if isinstance(audio, torch.Tensor):
        wav = audio.detach().cpu().float()
    else:
        wav = torch.as_tensor(np.asarray(audio), dtype=torch.float32)

    if wav.ndim == 2:
        if wav.shape[0] <= 8 and wav.shape[0] < wav.shape[1]:
            wav = wav.mean(dim=0)
        else:
            wav = wav.mean(dim=-1)
    elif wav.ndim > 2:
        wav = wav.reshape(-1)

    out_sr = int(sample_rate)
    if target_sample_rate and out_sr != int(target_sample_rate):
        wav = torchaudio.functional.resample(wav.unsqueeze(0), orig_freq=out_sr, new_freq=int(target_sample_rate)).squeeze(0)
        out_sr = int(target_sample_rate)

    wav = wav.clamp(-1.0, 1.0)
    pcm = (wav.numpy() * 32767.0).astype("<i2")

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(out_sr)
        wf.writeframes(pcm.tobytes())

    duration_sec = len(pcm) / float(out_sr) if out_sr > 0 else 0.0
    return buf.getvalue(), out_sr, duration_sec


def _build_sampling_request(
    SamplingRequestCls: Any,
    text: str,
    ref_wav_path: Path,
    style_caption: str,
    cfg_scale_style: float | None = None,
) -> Any:
    """Build SamplingRequest while adapting to minor upstream field differences."""
    field_names = {f.name for f in dataclasses.fields(SamplingRequestCls)}
    kwargs: dict[str, Any] = {"text": text}
    ref_wav_str = str(ref_wav_path)

    if "ref_wav" in field_names:
        kwargs["ref_wav"] = ref_wav_str
    elif "ref_wavs" in field_names:
        kwargs["ref_wavs"] = [ref_wav_str]

    if style_caption and "style_caption" in field_names:
        kwargs["style_caption"] = style_caption
    if cfg_scale_style is not None and "cfg_scale_style" in field_names:
        kwargs["cfg_scale_style"] = float(cfg_scale_style)

    return SamplingRequestCls(**kwargs)


@app.cls(
    image=image,
    gpu=GPU_TYPE,
    volumes={HF_CACHE_DIR: hf_cache_vol, str(VOICES_DIR): voices_vol},
    secrets=[modal.Secret.from_name(AUTH_SECRET_NAME)],
    scaledown_window=60,
    timeout=600,
)
class IrodoriTTSService:
    @modal.enter()
    def load_model(self) -> None:
        import torch
        from irodori_tts.inference_runtime import (
            InferenceRuntime,
            RuntimeKey,
            SamplingRequest,
            download_hf_checkpoint,
        )

        self.SamplingRequest = SamplingRequest
        checkpoint_path = download_hf_checkpoint(HF_CHECKPOINT)
        hf_cache_vol.commit()

        key_fields = {f.name for f in dataclasses.fields(RuntimeKey)}
        key_kwargs: dict[str, Any] = {
            "checkpoint": checkpoint_path,
            "model_device": "cuda",
        }
        if "codec_device" in key_fields:
            key_kwargs["codec_device"] = "cuda"
        if "model_precision" in key_fields:
            key_kwargs["model_precision"] = "bf16" if torch.cuda.is_bf16_supported() else "fp32"

        print(f"[INFO] Loading Irodori-TTS runtime: checkpoint={HF_CHECKPOINT}, key={key_kwargs}")
        self.runtime = InferenceRuntime.from_key(RuntimeKey(**key_kwargs))
        try:
            hf_cache_vol.commit()
        except Exception as exc:
            print(f"[WARN] hf_cache_vol.commit() after runtime init failed: {exc}")
        available = sorted(p.stem for p in VOICES_DIR.glob("*.wav")) if VOICES_DIR.exists() else []
        print(f"[INFO] Available reference voices in {VOICES_DIR}: {available}")

    def _resolve_voice_path(self, speaker: str) -> Path:
        safe_speaker = Path(speaker).name
        candidate = VOICES_DIR / f"{safe_speaker}.wav"
        if not candidate.exists():
            voices_vol.reload()
        if not candidate.exists():
            raise FileNotFoundError(
                f"Reference WAV not found for speaker '{safe_speaker}' at {candidate}. "
                f"Upload with: modal volume put {VOICES_VOLUME_NAME} ./voices/{safe_speaker}.wav /{safe_speaker}.wav"
            )
        return candidate

    def _verify_auth(self, authorization: str | None) -> None:
        expected = os.environ.get("IRODORI_API_TOKEN", "").strip()
        if not expected:
            raise RuntimeError("IRODORI_API_TOKEN is not set in Modal secret")
        if not authorization or not authorization.startswith("Bearer "):
            raise PermissionError("Missing Bearer token")
        provided = authorization[len("Bearer "):].strip()
        if not hmac.compare_digest(provided, expected):
            raise PermissionError("Invalid Bearer token")

    @modal.asgi_app()
    def web(self) -> Any:
        from fastapi import FastAPI, Header, HTTPException
        from pydantic import BaseModel, Field

        web_app = FastAPI(title="my-ai-news Irodori-TTS API")

        class SynthesizeItem(BaseModel):
            key: str
            speaker: str
            text: str
            emotion: str = "neutral"
            style_caption: str = ""

        class SynthesizeBatchRequest(BaseModel):
            items: list[SynthesizeItem] = Field(default_factory=list)
            sample_rate: int = 24000
            cfg_scale_style: float | None = None

        @web_app.get("/health")
        def health() -> dict[str, Any]:
            voices = sorted(p.stem for p in VOICES_DIR.glob("*.wav")) if VOICES_DIR.exists() else []
            return {
                "status": "ok",
                "model": HF_CHECKPOINT,
                "gpu": GPU_TYPE,
                "voices": voices,
            }

        @web_app.post("/synthesize-batch")
        def synthesize_batch(
            payload: SynthesizeBatchRequest,
            authorization: str | None = Header(default=None),
        ) -> dict[str, Any]:
            try:
                self._verify_auth(authorization)
            except PermissionError as exc:
                raise HTTPException(status_code=401, detail=str(exc)) from exc
            except RuntimeError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc

            results: list[dict[str, Any]] = []
            errors: list[dict[str, str]] = []

            for item in payload.items:
                try:
                    ref_wav_path = self._resolve_voice_path(item.speaker)
                    req = _build_sampling_request(
                        self.SamplingRequest,
                        text=item.text,
                        ref_wav_path=ref_wav_path,
                        style_caption=item.style_caption,
                        cfg_scale_style=(
                            payload.cfg_scale_style
                            if payload.cfg_scale_style is not None
                            else DEFAULT_CFG_SCALE_STYLE
                        ),
                    )
                    out = self.runtime.synthesize(req)
                    wav_bytes, out_sr, duration_sec = _tensor_to_wav_bytes(
                        out.audio,
                        out.sample_rate,
                        target_sample_rate=payload.sample_rate,
                    )
                    results.append({
                        "key": item.key,
                        "sample_rate": out_sr,
                        "duration_sec": round(duration_sec, 3),
                        "audio_b64": base64.b64encode(wav_bytes).decode("ascii"),
                    })
                except Exception as exc:
                    print(f"[ERROR] synthesize item key={item.key} speaker={item.speaker}: {exc}")
                    errors.append({
                        "key": item.key,
                        "speaker": item.speaker,
                        "error": str(exc),
                    })

            return {
                "model": HF_CHECKPOINT,
                "results": results,
                "errors": errors,
            }

        return web_app
