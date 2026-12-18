import base64
import dataclasses
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import generate
import generate_time_signals


def _fake_wav_bytes():
    return b"RIFF" + b"\x00" * 40


class _FakeHttpResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestIrodoriTTS(unittest.TestCase):
    def test_resolve_irodori_batch_url(self):
        self.assertEqual(generate._resolve_irodori_batch_url(""), "")
        self.assertEqual(
            generate._resolve_irodori_batch_url("https://example.modal.run"),
            "https://example.modal.run/synthesize-batch",
        )
        self.assertEqual(
            generate._resolve_irodori_batch_url("https://example.modal.run/"),
            "https://example.modal.run/synthesize-batch",
        )
        self.assertEqual(
            generate._resolve_irodori_batch_url("https://example.modal.run/synthesize-batch"),
            "https://example.modal.run/synthesize-batch",
        )

    def test_synthesize_items_irodori_success(self):
        captured = {}
        wav_b64 = base64.b64encode(_fake_wav_bytes()).decode("ascii")

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _FakeHttpResponse({
                "results": [{"key": "00", "audio_b64": wav_b64}],
                "errors": [],
            })

        items = [{
            "speaker": "caster",
            "emotion": "happy",
            "text": "可決・成立した『AI』ニュースを#お伝えします100% 16℃",
            "reading": "かけつ、せいりつした、エーアイニュースを、お伝えします、ひゃくぱーせんと",
        }]

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                completed = generate.synthesize_items_irodori(
                    items,
                    tmpdir,
                    api_url="https://example.modal.run/",
                    api_token="secret-token",
                    timeout_sec=120,
                )

            self.assertEqual(completed, {"00"})
            self.assertEqual(captured["url"], "https://example.modal.run/synthesize-batch")
            self.assertEqual(captured["headers"].get("authorization"), "Bearer secret-token")
            self.assertEqual(captured["timeout"], 120)

            sent_item = captured["body"]["items"][0]
            self.assertEqual(sent_item["speaker"], "caster")
            self.assertEqual(sent_item["emotion"], "happy")
            self.assertEqual(sent_item["text"], "可決、成立したエーアイニュースをお伝えします100パーセント 16度")
            self.assertEqual(sent_item["style_caption"], generate.IRODORI_STYLE_CAPTIONS["happy"])

            out_wav = os.path.join(tmpdir, "00.wav")
            self.assertTrue(os.path.exists(out_wav))
            with open(out_wav, "rb") as f:
                self.assertEqual(f.read(4), b"RIFF")

    def test_synthesize_items_irodori_use_reading_true(self):
        captured = {}
        wav_b64 = base64.b64encode(_fake_wav_bytes()).decode("ascii")

        def fake_urlopen(req, timeout=None):
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeHttpResponse({"results": [{"key": "04", "audio_b64": wav_b64}], "errors": []})

        items = [{
            "speaker": "caster",
            "emotion": "happy",
            "text": "午前4時をお知らせします。",
            "reading": "ごぜんよじを、おしらせします。",
        }]
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                generate.synthesize_items_irodori(
                    items,
                    tmpdir,
                    api_url="https://example.modal.run",
                    key_fn=lambda idx, item: "04",
                    filename_fn=lambda idx, item: "04.wav",
                    use_reading=True,
                )
        self.assertEqual(captured["body"]["items"][0]["text"], "ごぜんよじを、おしらせします。")

    def test_make_audio_irodori_partial_fallback_to_gemini(self):
        lines = [
            {"speaker": "caster", "emotion": "happy", "text": "1行目", "reading": "1行目"},
            {"speaker": "commentator", "emotion": "neutral", "text": "2行目", "reading": "2行目"},
        ]
        fallback_calls = []

        def fake_gemini(client, item, out_path):
            fallback_calls.append((item["speaker"], out_path))
            with open(out_path, "wb") as f:
                f.write(_fake_wav_bytes())

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(generate, "OUT_DIR", tmpdir),
                patch.object(generate, "synthesize_items_irodori", return_value={"00"}),
                patch.object(generate, "synthesize_line_realtime", side_effect=fake_gemini),
            ):
                generate.make_audio(
                    client=object(),
                    lines=lines,
                    mode="realtime",
                    timeout_sec=60,
                    poll_sec=5,
                    min_interval_sec=0.0,
                    tts_provider="irodori",
                    irodori_api_url="https://example.modal.run",
                    fallback_gemini=True,
                )

        self.assertEqual(len(fallback_calls), 1)
        self.assertEqual(fallback_calls[0][0], "commentator")
        self.assertEqual(lines[0]["audio"], "data/00.wav")
        self.assertEqual(lines[1]["audio"], "data/01.wav")

    def test_make_audio_irodori_no_fallback_raises(self):
        lines = [{"speaker": "caster", "emotion": "neutral", "text": "テスト", "reading": "テスト"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(generate, "OUT_DIR", tmpdir),
                patch.object(generate, "synthesize_items_irodori", side_effect=RuntimeError("boom")),
            ):
                with self.assertRaises(RuntimeError):
                    generate.make_audio(
                        client=None,
                        lines=lines,
                        mode="realtime",
                        timeout_sec=60,
                        poll_sec=5,
                        tts_provider="irodori",
                        irodori_api_url="https://example.modal.run",
                        fallback_gemini=False,
                    )

    def test_time_signals_irodori_without_gemini_client(self):
        items = generate_time_signals.build_time_signal_items([9, 20], speaker="caster")
        factory_calls = []
        captured_kwargs = []

        def fake_irodori(pending, out_dir, **kwargs):
            captured_kwargs.append(kwargs)
            for item in pending:
                with open(os.path.join(out_dir, item["filename"]), "wb") as f:
                    f.write(_fake_wav_bytes())
            return {f"{item['hour']:02d}" for item in pending}

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(generate_time_signals, "synthesize_items_irodori", side_effect=fake_irodori):
                generate_time_signals.generate_audio_files(
                    client=None,
                    items=items,
                    out_dir=tmpdir,
                    mode="realtime",
                    timeout_sec=60,
                    poll_sec=5,
                    min_interval_sec=0.0,
                    tts_provider="irodori",
                    irodori_api_url="https://example.modal.run",
                    fallback_gemini=True,
                    client_factory=lambda: factory_calls.append(1) or object(),
                )
            self.assertTrue(os.path.exists(os.path.join(tmpdir, "09.wav")))
            self.assertTrue(os.path.exists(os.path.join(tmpdir, "20.wav")))
        self.assertEqual(factory_calls, [])
        self.assertEqual(captured_kwargs[0].get("use_reading"), False)

    def test_colab_notebook_valid_json_and_python(self):
        nb_path = Path(__file__).resolve().parent.parent / "notebooks" / "irodori_colab.ipynb"
        self.assertTrue(nb_path.exists())
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb.get("nbformat"), 4)
        code_cells = [c for c in nb.get("cells", []) if c.get("cell_type") == "code"]
        self.assertGreaterEqual(len(code_cells), 4)
        for idx, cell in enumerate(code_cells):
            lines = [
                ln for ln in cell.get("source", [])
                if not ln.lstrip().startswith(("!", "%"))
            ]
            compile("".join(lines), f"irodori_colab_cell_{idx}.py", "exec")

    def test_modal_build_sampling_request_uses_str_ref_wav(self):
        fake_modal = types.ModuleType("modal")

        class _DummyObj:
            def __init__(self, *args, **kwargs):
                pass

            def __getattr__(self, name):
                return lambda *a, **kw: self

        fake_modal.App = _DummyObj
        fake_modal.Volume = types.SimpleNamespace(from_name=lambda *a, **kw: _DummyObj())
        fake_modal.Secret = types.SimpleNamespace(from_name=lambda *a, **kw: _DummyObj())
        fake_modal.Image = types.SimpleNamespace(debian_slim=lambda *a, **kw: _DummyObj())
        fake_modal.enter = lambda *a, **kw: (lambda fn: fn)
        fake_modal.asgi_app = lambda *a, **kw: (lambda fn: fn)

        # Fake app.cls decorator
        class _FakeApp:
            def __init__(self, *a, **kw):
                pass

            def cls(self, *a, **kw):
                return lambda cls_obj: cls_obj

        fake_modal.App = _FakeApp

        @dataclasses.dataclass
        class _FakeSamplingRequest:
            text: str
            ref_wav: str | None = None
            style_caption: str | None = None
            cfg_scale_style: float | None = None

        with patch.dict(sys.modules, {"modal": fake_modal}):
            if "irodori_modal_app" in sys.modules:
                del sys.modules["irodori_modal_app"]
            import irodori_modal_app

            req = irodori_modal_app._build_sampling_request(
                _FakeSamplingRequest,
                text="テスト",
                ref_wav_path=Path("/voices/caster.wav"),
                style_caption="落ち着いたトーン",
                cfg_scale_style=2.5,
            )
            self.assertIsInstance(req.ref_wav, str)
            self.assertEqual(req.ref_wav.replace("\\", "/"), "/voices/caster.wav")
            self.assertEqual(req.style_caption, "落ち着いたトーン")
            self.assertEqual(req.cfg_scale_style, 2.5)


if __name__ == "__main__":
    unittest.main()
