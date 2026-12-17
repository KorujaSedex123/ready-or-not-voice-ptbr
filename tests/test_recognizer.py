"""100% offline unit tests for VAD segmentation, audio queue, Vosk OOV guard, and Faster-Whisper init."""

from __future__ import annotations

import json
import logging
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"
CONFIG_JSON = VOICE_APP_DIR / "config.json"
VOSK_MODEL_DIR = VOICE_APP_DIR / "models" / "vosk-model-small-pt-0.3"
WHISPER_MODEL_DIR = VOICE_APP_DIR / "models" / "faster-whisper-small"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src import main as app_main
from src.parser import CommandParser
from src.recognizer import (
    FasterWhisperBackend,
    VadSegmenter,
    VoskBackend,
    VoiceRecognizer,
    resolve_input_device,
    validate_vosk_grammar,
)


def _make_silence_pcm(duration_ms: int, sample_rate: int = 16000) -> bytes:
    n = int(sample_rate * duration_ms / 1000)
    return np.zeros(n, dtype=np.int16).tobytes()


def _make_speech_like_pcm(
    duration_ms: int, sample_rate: int = 16000, amplitude: float = 0.25
) -> bytes:
    """Synthesize a glottal harmonic series modulated at syllabic rate (triggers Silero VAD v6)."""
    n = int(sample_rate * duration_ms / 1000)
    t = np.arange(n, dtype=np.float32) / sample_rate
    f0 = 140.0
    harmonic = sum((1.0 / k) * np.sin(2.0 * np.pi * f0 * k * t) for k in range(1, 8))
    harmonic /= np.max(np.abs(harmonic))
    envelope = 0.5 + 0.5 * np.sin(2.0 * np.pi * 4.0 * t)
    sig = np.clip(amplitude * harmonic * envelope * 32767.0, -32768, 32767).astype(np.int16)
    return sig.tobytes()


class _FakeUtteranceBackend:
    is_streaming = False

    def __init__(self, reply: str = "equipe azul invadir com flash") -> None:
        self.reply = reply
        self.captured_audios: list[np.ndarray] = []

    def transcribe_utterance(self, audio: np.ndarray, sample_rate: int) -> str:
        self.captured_audios.append(audio.copy())
        return self.reply

    def accept_pcm(self, pcm_bytes: bytes) -> str | None:
        return None

    def flush(self) -> str:
        return ""

    def reset(self) -> None:
        return None


class TestVadSegmentationAndCooldown:
    def test_pure_silence_emits_nothing(self) -> None:
        backend = _FakeUtteranceBackend()
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={"mode": "hybrid"},
        )
        for _ in range(12):
            assert rec.process_pcm_chunk(_make_silence_pcm(125)) == []
        assert rec.flush() == []
        assert backend.captured_audios == []
        assert rec.stats.utterances_emitted == 0

    def test_preroll_speech_and_silence_segmentation_hybrid_silero(self) -> None:
        backend = _FakeUtteranceBackend("equipe azul invadir")
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={
                "mode": "hybrid",
                "pre_roll_ms": 300,
                "end_silence_ms": 320,
                "min_speech_ms": 180,
                "auto_calibrate_ms": 200,
            },
        )

        # Feed 400 ms idle noise (populates pre-roll ring buffer)
        rng = np.random.default_rng(42)
        idle_noise = (rng.normal(0, 0.002, 16000 * 400 // 1000) * 32767.0).astype(np.int16)
        assert rec.process_pcm_chunk(idle_noise.tobytes()) == []

        # Feed 700 ms speech-like glottal signal + 450 ms trailing silence
        speech = _make_speech_like_pcm(700)
        trailing_silence = _make_silence_pcm(450)
        emitted = []
        for offset in range(0, len(speech), 4000):
            emitted.extend(rec.process_pcm_chunk(speech[offset : offset + 4000]))
        for offset in range(0, len(trailing_silence), 4000):
            emitted.extend(rec.process_pcm_chunk(trailing_silence[offset : offset + 4000]))

        assert emitted == ["equipe azul invadir"]
        assert len(backend.captured_audios) == 1
        # Captured utterance must include ~300 ms pre-roll + speech + trailing silence frames (> 700 ms)
        captured_ms = len(backend.captured_audios[0]) / 16000.0 * 1000.0
        assert captured_ms >= 900.0

    def test_ptt_idle_preroll_preserves_onset(self) -> None:
        backend = _FakeUtteranceBackend("policia")
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={"mode": "energy", "pre_roll_ms": 300, "min_speech_ms": 150},
        )
        # Simulate pre-PTT audio buffered before PTT key press
        rec.segmenter.feed_idle_preroll(_make_silence_pcm(320))
        # On PTT press, immediately feed speech without draining pre-roll
        rec.process_pcm_chunk(_make_speech_like_pcm(300))
        emitted = rec.flush()
        assert emitted == ["policia"]
        captured_ms = len(backend.captured_audios[0]) / 16000.0 * 1000.0
        assert captured_ms >= 550.0

    def test_cooldown_suppresses_rapid_duplicate_transcripts(self) -> None:
        now = [10.0]
        backend = _FakeUtteranceBackend("invadir e limpar")
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={"mode": "energy", "end_silence_ms": 160, "min_speech_ms": 120},
            cooldown_ms=450,
            clock=lambda: now[0],
        )

        def feed_burst() -> list[str]:
            out: list[str] = []
            out.extend(rec.process_pcm_chunk(_make_speech_like_pcm(300)))
            out.extend(rec.process_pcm_chunk(_make_silence_pcm(260)))
            return out

        assert feed_burst() == ["invadir e limpar"]
        # Within 450 ms -> suppressed
        now[0] += 0.20
        assert feed_burst() == []
        # Past 450 ms -> emitted again
        now[0] += 0.50
        assert feed_burst() == ["invadir e limpar"]


class TestAudioCallbackAndDeviceResolution:
    def test_audio_callback_tracks_overflow_and_caps_queue_at_64(self) -> None:
        backend = _FakeUtteranceBackend()
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={"mode": "energy"},
        )
        fake_status = SimpleNamespace(input_overflow=True, input_underflow=True)
        for i in range(70):
            rec._audio_callback(b"\x01\x00" * 16, 16, None, fake_status if i < 2 else None)

        assert rec.stats.input_overflows == 2
        assert rec.stats.input_underflows == 2
        assert rec._audio_queue.qsize() == 64
        assert rec.stats.queue_drops == 6

    def test_resolve_input_device_by_name_index_and_error(self) -> None:
        fake_devices = [
            {"name": "Speakers (Realtek)", "max_input_channels": 0, "hostapi": 0},
            {"name": "Microfone (Fifine Microphone)", "max_input_channels": 1, "hostapi": 1},
            {"name": "Microfone (Fifine Microphone)", "max_input_channels": 1, "hostapi": 0},
        ]
        with patch("src.recognizer.sd.query_devices", return_value=fake_devices), patch(
            "src.recognizer.sd.default", SimpleNamespace(hostapi=0)
        ), patch("src.recognizer.sd.check_input_settings", return_value=None):
            assert resolve_input_device(None) is None
            assert resolve_input_device(1) == 1
            assert resolve_input_device("2") == 2
            # Prefers default hostapi (0 -> index 2)
            assert resolve_input_device("Fifine") == 2
            with pytest.raises(ValueError, match="Microfone 'MissingMic' nao encontrado"):
                resolve_input_device("MissingMic")


class TestOfflineBackendsAndModels:
    def test_missing_model_raises_file_not_found(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist"
        with pytest.raises(FileNotFoundError, match="install.ps1"):
            FasterWhisperBackend(model_path=missing)
        with pytest.raises(FileNotFoundError, match="install.ps1"):
            VoskBackend(model_path=missing)

    def test_vosk_grammar_zero_oov_and_explicit_warning_on_oov(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        assert VOSK_MODEL_DIR.is_dir(), "vosk-model-small-pt-0.3 missing"
        parser = CommandParser.from_file(COMMANDS_JSON)
        backend = VoskBackend(
            model_path=VOSK_MODEL_DIR,
            sample_rate=16000,
            grammar_phrases=parser.get_grammar_phrases(),
        )
        assert backend.dropped_oov == {}

        _, dropped_combo = validate_vosk_grammar(
            backend._model, parser.get_asr_grammar_phrases()
        )
        assert dropped_combo == {}

        # Verify explicit warning (never silent drop) when an OOV token is passed
        with caplog.at_level(logging.WARNING, logger="src.recognizer"):
            backend_oov = VoskBackend(
                model_path=VOSK_MODEL_DIR,
                sample_rate=16000,
                grammar_phrases=["equipe azul", "xyzfoobar_oov_token", "[unk]"],
            )
        assert "xyzfoobar_oov_token" in backend_oov.dropped_oov
        assert any("OOV" in rec.message for rec in caplog.records)

    def test_faster_whisper_offline_init_and_synthetic_inference_no_network(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert WHISPER_MODEL_DIR.is_dir() and (WHISPER_MODEL_DIR / "model.bin").is_file()

        # Block any network socket connections or HF Hub downloads
        def _deny_network(*args, **kwargs):
            raise AssertionError("Network access attempted during offline execution!")

        monkeypatch.setattr(socket, "create_connection", _deny_network)
        import huggingface_hub

        monkeypatch.setattr(huggingface_hub, "snapshot_download", _deny_network)
        monkeypatch.setattr(huggingface_hub, "hf_hub_download", _deny_network)

        cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
        backend = FasterWhisperBackend(
            model_path=WHISPER_MODEL_DIR,
            device=cfg["device"],
            compute_type=cfg["compute_type"],
            cpu_threads=cfg["cpu_threads"],
            language=cfg["language"],
            beam_size=cfg["beam_size"],
            initial_prompt=CommandParser.from_file(COMMANDS_JSON).get_asr_hints(),
        )
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config=cfg["vad"],
        )
        # Feed synthetic audio through real FasterWhisperBackend offline
        speech = _make_speech_like_pcm(500)
        silence = _make_silence_pcm(400)
        rec.process_pcm_chunk(speech)
        rec.process_pcm_chunk(silence)
        rec.flush()
        # Synthetic non-human audio should complete cleanly without error or network
        assert isinstance(rec.stats.noise_floor_rms, float)


class TestMainIntegrationDryRun:
    def test_main_dry_run_banner_offline_mocked_stream(
        self, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _deny_network(*args, **kwargs):
            raise AssertionError("Network access attempted during --dry-run!")

        monkeypatch.setattr(socket, "create_connection", _deny_network)

        class _ImmediateStopRecognizer:
            engine_name = "faster_whisper"

            def __init__(self, *args, **kwargs) -> None:
                self.kwargs = kwargs

            def run(self, on_text, push_to_talk_key=None, stop_check=None) -> None:
                on_text("equipe azul invadir com flash")

        with patch("src.main.VoiceRecognizer", _ImmediateStopRecognizer), patch(
            "src.main.resolve_input_device", return_value=0
        ):
            rc = app_main.main(["--dry-run"])

        assert rc == 0
        out = capsys.readouterr().out
        assert "Motor:      faster_whisper" in out
        assert "Equipes:    3" in out
        assert "Comandos:   67" in out
        assert "[DRY-RUN]" in out
        assert "breach_flash" in out


class TestIteration2RecognizerAndMainHardening:
    def test_vad_noise_floor_not_poisoned_by_cough_clipped_or_breath_onset(self) -> None:
        cfg = dict(json.loads(CONFIG_JSON.read_text(encoding="utf-8"))["vad"])
        cfg.pop("cooldown_ms", None)

        # 1. Post-calibration cough/desk bump followed by normal speech
        seg = VadSegmenter(**cfg)
        rng = np.random.default_rng(123)
        cough = (rng.normal(0, 0.25, 512 * 10) * 32767.0).astype(np.int16).tobytes()
        normal_speech = _make_speech_like_pcm(700, amplitude=0.15)
        silence = _make_silence_pcm(1000)
        seg.process_pcm(silence)
        seg.process_pcm(cough)
        emitted = seg.process_pcm(normal_speech) + seg.process_pcm(silence)
        assert len(emitted) == 1
        assert seg.noise_floor_rms < 0.02

        # 2. Clipped speech onset at t=0
        seg_clip = VadSegmenter(**cfg)
        clipped = _make_speech_like_pcm(800, amplitude=4.0)
        emitted_clip = seg_clip.process_pcm(clipped) + seg_clip.process_pcm(silence)
        assert len(emitted_clip) == 1
        assert seg_clip.noise_floor_rms < 0.02

        # 3. Breath/fricative onset at t=0 followed by normal speech
        seg_breath = VadSegmenter(**cfg)
        breath = (rng.normal(0, 0.18, int(16000 * 0.128)) * 32767.0).astype(np.int16).tobytes()
        emitted_breath = (
            seg_breath.process_pcm(breath)
            + seg_breath.process_pcm(_make_speech_like_pcm(700, amplitude=0.12))
            + seg_breath.process_pcm(silence)
        )
        assert len(emitted_breath) == 1

    def test_vad_odd_byte_pcm_safe_and_flush_resets_silero(self) -> None:
        seg = VadSegmenter(mode="hybrid")
        assert seg.process_pcm(b"\x00\x01\x02") == []
        seg.feed_idle_preroll(b"\x00\x01\x02")
        # Non-zero Silero state gets zeroed on flush
        seg._h.fill(1.0)
        seg._c.fill(1.0)
        seg._ctx.fill(1.0)
        assert seg.flush() is None
        assert float(np.max(np.abs(seg._h))) == 0.0
        assert float(np.max(np.abs(seg._c))) == 0.0
        assert float(np.max(np.abs(seg._ctx))) == 0.0

    def test_legacy_positional_voice_recognizer_auto_detects_vosk(self) -> None:
        parser = CommandParser.from_file(COMMANDS_JSON)
        rec = VoiceRecognizer(
            VOSK_MODEL_DIR,
            16000,
            2000,
            None,
            parser.get_grammar_phrases(),
        )
        assert rec.engine_name == "vosk"

    def test_faster_whisper_auto_device_cuda_runtime_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        class _FakeCudaFailWhisperModel:
            def __init__(self, model_dir, device="cpu", compute_type="int8", **kwargs):
                calls.append(f"{device}:{compute_type}")
                self.device = device

            def transcribe(self, audio, **kwargs):
                if self.device == "cuda":
                    raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                return [SimpleNamespace(text="equipe azul")], None

        import ctranslate2
        import faster_whisper

        monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)
        monkeypatch.setattr(faster_whisper, "WhisperModel", _FakeCudaFailWhisperModel)

        backend = FasterWhisperBackend(
            model_path=WHISPER_MODEL_DIR,
            device="auto",
            compute_type="int8",
            warmup_vad=False,
        )
        assert backend.device == "cpu"
        assert backend.compute_type == "int8"
        assert calls == ["cuda:float16", "cpu:int8"]
        assert backend.transcribe_utterance(np.ones(1600, dtype=np.int16)) == "equipe azul"

        # Also verify runtime transcribe fallback if CUDA only fails later
        backend.device = "cuda"
        backend._model = _FakeCudaFailWhisperModel(WHISPER_MODEL_DIR, device="cuda")
        assert backend.transcribe_utterance(np.ones(1600, dtype=np.int16)) == "equipe azul"
        assert backend.device == "cpu"

    def test_ptt_stop_check_flushes_buffered_speech(self) -> None:
        backend = _FakeUtteranceBackend("equipe azul")
        rec = VoiceRecognizer(
            model_path=WHISPER_MODEL_DIR,
            backend=backend,
            vad_config={"mode": "energy", "min_speech_ms": 120},
        )
        speech_chunk = _make_speech_like_pcm(300)
        rec._audio_queue.put_nowait(speech_chunk)
        checks = iter([False, False, True])
        emitted: list[str] = []

        class _DummyStream:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch("src.recognizer.sd.RawInputStream", _DummyStream), patch(
            "src.recognizer.resolve_input_device", return_value=None
        ), patch("src.recognizer.is_key_pressed", return_value=True):
            rec.run(
                on_text=emitted.append,
                push_to_talk_key="V",
                stop_check=lambda: next(checks, True),
            )

        assert emitted == ["equipe azul"]

    def test_handle_transcript_unfocused_does_not_suppress_focused_retry(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        parser = CommandParser.from_file(COMMANDS_JSON)
        cfg = {
            "require_focus": True,
            "target_process": "ReadyOrNot",
            "confirm_beep": False,
            "cooldown_ms": 450,
            "global_cooldown_ms": 150,
        }
        dedup_state: dict[str, object] = {}

        with patch("src.main.send_key_sequence") as mock_send, patch(
            "src.main.is_target_focused", side_effect=[False, True]
        ):
            app_main.handle_transcript(
                "equipe azul", parser, cfg, dry_run=False, dedup_state=dedup_state
            )
            assert mock_send.call_count == 0
            assert dedup_state == {}

            app_main.handle_transcript(
                "equipe azul", parser, cfg, dry_run=False, dedup_state=dedup_state
            )
            assert mock_send.call_count == 1
            assert dedup_state["last_sig"] == ("blue", "select_team")

        out = capsys.readouterr().out
        assert "[IGNORADO]" in out
