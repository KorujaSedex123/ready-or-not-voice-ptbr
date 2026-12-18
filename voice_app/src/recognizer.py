"""Offline PT-BR speech recognizer with Faster-Whisper (default), Vosk fallback, and 2-stage VAD."""

from __future__ import annotations

import inspect
import json
import logging
import math
import os
import queue
import sys
import time
import unicodedata
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Protocol

import numpy as np
import sounddevice as sd

from .win_input import is_key_pressed

logger = logging.getLogger(__name__)
_DLL_HANDLES: list[Any] = []


def _register_nvidia_cuda_dlls() -> None:
    """Register pip-installed nvidia/*/bin DLL folders on Windows so CTranslate2 finds cublas64_12.dll."""
    if os.name != "nt":
        return
    candidates: list[Path] = []
    for sp in sys.path:
        if not sp:
            continue
        nv_root = Path(sp) / "nvidia"
        if nv_root.is_dir():
            for bin_dir in nv_root.glob("*/bin"):
                if bin_dir.is_dir():
                    candidates.append(bin_dir)
    if not candidates:
        return
    current_path = os.environ.get("PATH", "")
    added_paths: list[str] = []
    add_dll_dir = getattr(os, "add_dll_directory", None)
    for bin_dir in candidates:
        b_str = str(bin_dir)
        if b_str not in current_path:
            added_paths.append(b_str)
        if callable(add_dll_dir):
            try:
                _DLL_HANDLES.append(add_dll_dir(b_str))
            except OSError:
                pass
    if added_paths:
        os.environ["PATH"] = os.pathsep.join(added_paths + [current_path])


_register_nvidia_cuda_dlls()

_FRAME_SAMPLES = 512  # 32 ms at 16 kHz (required by Silero VAD v6)
_SILERO_CONTEXT_SAMPLES = 64
_QUEUE_MAXSIZE = 64


@dataclass
class AudioStats:
    """Runtime statistics for audio capture and VAD segmentation."""

    input_overflows: int = 0
    input_underflows: int = 0
    queue_drops: int = 0
    utterances_emitted: int = 0
    noise_floor_rms: float = 0.0


class ASRBackend(Protocol):
    """Protocol for pluggable offline ASR backends."""

    is_streaming: bool

    def transcribe_utterance(self, audio: np.ndarray, sample_rate: int) -> str:
        ...

    def accept_pcm(self, pcm_bytes: bytes) -> Optional[str]:
        ...

    def flush(self) -> str:
        ...

    def reset(self) -> None:
        ...


def _normalize_for_cooldown(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.split())


class InputDeviceError(ValueError, getattr(sd, "PortAudioError", Exception)):
    """Invalid/missing microphone: both a ValueError (config) and a PortAudioError (device)."""


def resolve_input_device(
    device: Optional[int | str],
    sample_rate: int = 16000,
) -> Optional[int]:
    """Resolve an audio input device from None, index/int-string, or name substring."""
    if device is None:
        return None

    devices = list(sd.query_devices())
    input_devices = [
        (idx, dev)
        for idx, dev in enumerate(devices)
        if int(dev.get("max_input_channels", 0)) > 0
    ]

    # Numeric index or numeric string
    if isinstance(device, int) or (isinstance(device, str) and device.strip().isdigit()):
        idx = int(device)
        if 0 <= idx < len(devices) and int(devices[idx].get("max_input_channels", 0)) > 0:
            return idx
        available = ", ".join(f"[{i}] {d['name']}" for i, d in input_devices) or "nenhum"
        raise InputDeviceError(
            f"Dispositivo de entrada invalido: {device!r}. Disponiveis: {available}"
        )

    query = str(device).strip().lower()
    if not query:
        return None

    matches = [(idx, dev) for idx, dev in input_devices if query in str(dev["name"]).lower()]
    if not matches:
        available = ", ".join(f"[{i}] {d['name']}" for i, d in input_devices) or "nenhum"
        raise InputDeviceError(
            f"Microfone '{device}' nao encontrado. Dispositivos disponiveis: {available}"
        )

    default_hostapi = getattr(getattr(sd, "default", None), "hostapi", None)
    matches.sort(
        key=lambda item: (
            0 if default_hostapi is not None and item[1].get("hostapi") == default_hostapi else 1,
            item[0],
        )
    )

    check_settings = getattr(sd, "check_input_settings", None)
    if callable(check_settings):
        for idx, _ in matches:
            try:
                check_settings(device=idx, samplerate=sample_rate, channels=1)
                return idx
            except Exception:
                continue

    return matches[0][0]


def validate_vosk_grammar(
    model: Any,
    phrases: list[str],
) -> tuple[list[str], dict[str, list[str]]]:
    """Filter out Vosk grammar phrases containing OOV words using vosk_model_find_word."""
    import vosk

    find_word = getattr(getattr(vosk, "_c", None), "vosk_model_find_word", None)
    handle = getattr(model, "_handle", None)
    if find_word is None or handle is None:
        return list(phrases), {}

    valid: list[str] = []
    dropped: dict[str, list[str]] = {}
    for phrase in phrases:
        if phrase == "[unk]":
            valid.append(phrase)
            continue
        oov_tokens = [
            tok
            for tok in phrase.split()
            if find_word(handle, tok.encode("utf-8")) == -1
        ]
        if oov_tokens:
            dropped[phrase] = oov_tokens
        else:
            valid.append(phrase)
    return valid, dropped


class FasterWhisperBackend:
    """Offline CTranslate2 faster-whisper ASR backend with strict local_files_only=True."""

    is_streaming = False

    _DEFAULT_HOTWORDS = (
        "todos azul vermelho ouro ao meu comando executa cancelar invade arromba chuta "
        "flash bang flashbang c2 c4 stinger gas ariete escopeta doze espelho "
        "optiwand wedge calco algema policia taser spray pimenta pepperball beanbag "
        "coronhada fatiar escudo saida lidero"
    )

    def __init__(
        self,
        model_path: Path | str,
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        language: str = "pt",
        beam_size: int = 1,
        initial_prompt: Optional[str] = None,
        hotwords: Optional[str] = None,
        warmup_vad: bool = True,
    ) -> None:
        _register_nvidia_cuda_dlls()
        resolved = Path(model_path)
        if not resolved.is_dir() or not (resolved / "model.bin").is_file():
            raise FileNotFoundError(
                f"Modelo Faster-Whisper nao encontrado em: {resolved}. "
                "Execute install.ps1 ou baixe Systran/faster-whisper-small."
            )

        from faster_whisper import WhisperModel

        self.model_path = resolved
        self.language = language
        self.beam_size = max(1, int(beam_size))
        self.initial_prompt = initial_prompt
        self.hotwords = self._DEFAULT_HOTWORDS if hotwords is None else hotwords
        self._whisper_cls = WhisperModel
        self._requested_device = (device or "cpu").lower()
        self._cpu_threads = int(cpu_threads)
        self.device, self.compute_type, self._model = self._load_model(
            WhisperModel,
            resolved,
            device=device,
            compute_type=compute_type,
            cpu_threads=cpu_threads,
        )

        if warmup_vad:
            try:
                from faster_whisper.vad import get_vad_model

                get_vad_model()
            except Exception as exc:  # pragma: no cover - optional fallback
                logger.warning("Silero VAD warmup falhou: %s", exc)

    @staticmethod
    def _load_model(
        whisper_cls: Any,
        model_dir: Path,
        device: str,
        compute_type: str,
        cpu_threads: int,
    ) -> tuple[str, str, Any]:
        req_device = (device or "cpu").lower()
        req_compute = compute_type or "int8"

        if req_device == "auto":
            has_cuda = False
            try:
                import ctranslate2

                has_cuda = ctranslate2.get_cuda_device_count() > 0
            except Exception:
                has_cuda = False

            if has_cuda:
                cuda_compute = (
                    "float16" if req_compute in ("default", "auto", "int8") else req_compute
                )
                try:
                    model = whisper_cls(
                        str(model_dir),
                        device="cuda",
                        compute_type=cuda_compute,
                        local_files_only=True,
                    )
                    # Exercise a tiny inference to catch lazy CUDA DLL errors (e.g. cublas64_12.dll).
                    segments, _ = model.transcribe(
                        np.zeros(1600, dtype=np.float32),
                        language="pt",
                        beam_size=1,
                        vad_filter=False,
                    )
                    list(segments)
                    return "cuda", cuda_compute, model
                except (RuntimeError, OSError, ValueError) as exc:
                    logger.warning(
                        "CUDA indisponivel (%s); usando fallback CPU int8.", exc
                    )

            cpu_model = whisper_cls(
                str(model_dir),
                device="cpu",
                compute_type="int8",
                cpu_threads=cpu_threads,
                local_files_only=True,
            )
            return "cpu", "int8", cpu_model

        model = whisper_cls(
            str(model_dir),
            device=req_device,
            compute_type=req_compute,
            cpu_threads=cpu_threads if req_device == "cpu" else 0,
            local_files_only=True,
        )
        return req_device, req_compute, model

    def _run_transcribe(self, audio_f32: np.ndarray) -> str:
        kwargs: dict[str, Any] = {
            "language": self.language,
            "task": "transcribe",
            "beam_size": self.beam_size,
            "temperature": 0.0,
            "condition_on_previous_text": False,
            "without_timestamps": True,
            "no_speech_threshold": 0.6,
            "log_prob_threshold": -1.0,
            "vad_filter": False,
            "initial_prompt": self.initial_prompt,
        }
        optional_fast = {
            "best_of": 1,
            "word_timestamps": False,
            "suppress_blank": True,
            "max_new_tokens": 32,
        }
        if self.hotwords:
            kwargs["hotwords"] = self.hotwords
        supported = self._supported_transcribe_params()
        for key, val in optional_fast.items():
            if supported is None or key in supported:
                kwargs[key] = val
        segments, _ = self._model.transcribe(audio_f32, **kwargs)
        parts = [seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()]
        return " ".join(parts).strip()

    def _supported_transcribe_params(self) -> Optional[set[str]]:
        try:
            params = inspect.signature(self._model.transcribe).parameters
        except (ValueError, TypeError):
            return set()
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return None
        return set(params.keys())

    @staticmethod
    def _trim_silence(audio_f32: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
        """Trim leading/trailing silence while keeping a ~48ms safety pad."""
        if audio_f32.size == 0:
            return audio_f32
        peak = float(np.max(np.abs(audio_f32)))
        thresh = max(0.012, peak * 0.06)
        active = np.flatnonzero(np.abs(audio_f32) >= thresh)
        if active.size == 0:
            return audio_f32
        pad = int(sample_rate * 0.048)
        start = max(0, int(active[0]) - pad)
        end = min(audio_f32.size, int(active[-1]) + 1 + pad)
        return audio_f32[start:end]

    @staticmethod
    def _normalize_gain(audio_f32: np.ndarray) -> np.ndarray:
        """Automatic peak normalization (AGC) for quiet utterances (up to 6x boost)."""
        if audio_f32.size == 0:
            return audio_f32
        peak = float(np.max(np.abs(audio_f32)))
        if 0.015 <= peak < 0.70:
            gain = min(0.85 / peak, 6.0)
            return np.clip(audio_f32 * gain, -1.0, 1.0).astype(np.float32, copy=False)
        return audio_f32

    def transcribe_utterance(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        if audio.size == 0:
            return ""
        if audio.dtype == np.int16:
            audio_f32 = audio.astype(np.float32) / 32768.0
        else:
            audio_f32 = audio.astype(np.float32, copy=False)
        audio_f32 = self._trim_silence(audio_f32, sample_rate=sample_rate)
        audio_f32 = self._normalize_gain(audio_f32)

        try:
            return self._run_transcribe(audio_f32)
        except (RuntimeError, OSError) as exc:
            if self._requested_device == "auto" and self.device == "cuda":
                logger.warning(
                    "Falha CUDA em execucao (%s); alternando para CPU int8.", exc
                )
                self._model = self._whisper_cls(
                    str(self.model_path),
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=self._cpu_threads,
                    local_files_only=True,
                )
                self.device = "cpu"
                self.compute_type = "int8"
                return self._run_transcribe(audio_f32)
            raise

    def accept_pcm(self, pcm_bytes: bytes) -> Optional[str]:
        return None

    def flush(self) -> str:
        return ""

    def reset(self) -> None:
        return None


class VoskBackend:
    """Offline Vosk ASR backend with explicit OOV grammar validation."""

    is_streaming = True

    def __init__(
        self,
        model_path: Path | str,
        sample_rate: int = 16000,
        grammar_phrases: Optional[list[str]] = None,
        log_level: int = -1,
    ) -> None:
        resolved = Path(model_path)
        if not resolved.exists():
            raise FileNotFoundError(
                f"Modelo Vosk nao encontrado em: {resolved}. "
                "Execute install.ps1 ou baixe o modelo vosk-model-small-pt-0.3."
            )

        import vosk

        vosk.SetLogLevel(log_level)
        self.sample_rate = sample_rate
        self._model = vosk.Model(str(resolved))
        self.dropped_oov: dict[str, list[str]] = {}

        if grammar_phrases:
            valid_phrases, dropped = validate_vosk_grammar(self._model, grammar_phrases)
            self.dropped_oov = dropped
            if dropped:
                logger.warning(
                    "Vosk grammar descartou %d frases com tokens OOV: %s",
                    len(dropped),
                    dict(list(dropped.items())[:10]),
                )
            if valid_phrases and valid_phrases != ["[unk]"]:
                grammar_json = json.dumps(valid_phrases, ensure_ascii=False)
                self._rec = vosk.KaldiRecognizer(self._model, sample_rate, grammar_json)
            else:
                self._rec = vosk.KaldiRecognizer(self._model, sample_rate)
        else:
            self._rec = vosk.KaldiRecognizer(self._model, sample_rate)

        if hasattr(self._rec, "SetWords"):
            self._rec.SetWords(True)

    @staticmethod
    def _extract_text(result_json: str) -> str:
        if not result_json:
            return ""
        try:
            payload = json.loads(result_json)
        except json.JSONDecodeError:
            return ""
        return str(payload.get("text", "")).strip()

    def accept_pcm(self, pcm_bytes: bytes) -> Optional[str]:
        if not pcm_bytes:
            return None
        if self._rec.AcceptWaveform(pcm_bytes):
            text = self._extract_text(self._rec.Result())
            return text or None
        return None

    def flush(self) -> str:
        return self._extract_text(self._rec.FinalResult())

    def reset(self) -> None:
        self._rec.Reset()

    def transcribe_utterance(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        if audio.size == 0:
            return ""
        if audio.dtype != np.int16:
            pcm_i16 = np.clip(audio * 32768.0, -32768, 32767).astype(np.int16)
        else:
            pcm_i16 = audio
        self.reset()
        self._rec.AcceptWaveform(pcm_i16.tobytes())
        return self.flush()


class VadSegmenter:
    """2-stage noise-floor + Silero/energy VAD segmenter with pre-roll ring buffer."""

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_samples: int = _FRAME_SAMPLES,
        mode: str = "hybrid",
        threshold: float = 0.5,
        neg_threshold: float = 0.35,
        pre_roll_ms: int = 300,
        end_silence_ms: int = 320,
        min_speech_ms: int = 180,
        max_speech_ms: int = 5000,
        noise_floor_rms: float = 0.008,
        snr_multiplier: float = 2.2,
        min_rms_threshold: float = 0.007,
        auto_calibrate_ms: int = 300,
        input_gain: float = 1.0,
        vad_model: Any = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_samples = frame_samples
        self.frame_ms = (frame_samples / float(sample_rate)) * 1000.0
        self.mode = mode.lower()
        self.threshold = float(threshold)
        self.neg_threshold = float(neg_threshold)
        self.noise_floor_rms = float(noise_floor_rms)
        self.snr_multiplier = float(snr_multiplier)
        self.min_rms_threshold = float(min_rms_threshold)
        self.input_gain = max(0.1, float(input_gain))

        self.pre_roll_frames = max(1, math.ceil(pre_roll_ms / self.frame_ms))
        self.end_silence_frames = max(1, math.ceil(end_silence_ms / self.frame_ms))
        self.min_speech_frames = max(1, math.ceil(min_speech_ms / self.frame_ms))
        self.max_speech_frames = max(2, math.ceil(max_speech_ms / self.frame_ms))
        self.calibrate_frames = max(0, math.ceil(auto_calibrate_ms / self.frame_ms))
        self.speech_start_frames = 2

        self._vad_model = vad_model
        if self._vad_model is None and self.mode in ("hybrid", "silero"):
            try:
                from faster_whisper.vad import get_vad_model

                self._vad_model = get_vad_model()
            except Exception:
                if self.mode == "silero":
                    logger.warning("Silero VAD indisponivel; usando modo energy.")
                self._vad_model = None

        self._odd_byte: bytes = b""
        self._remainder = np.empty(0, dtype=np.int16)
        self._preroll: deque[np.ndarray] = deque(maxlen=self.pre_roll_frames)
        self._active_frames: list[np.ndarray] = []
        self._in_speech = False
        self._speech_streak = 0
        self._silence_streak = 0
        self._speech_frames_count = 0
        self._frames_seen = 0
        self.last_rms: float = 0.0
        self.last_is_speech: bool = False

        # Silero streaming state
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._ctx = np.zeros((1, _SILERO_CONTEXT_SAMPLES), dtype=np.float32)

    def _reset_silero_state(self) -> None:
        self._h.fill(0.0)
        self._c.fill(0.0)
        self._ctx.fill(0.0)

    def reset(self) -> None:
        self._odd_byte = b""
        self._remainder = np.empty(0, dtype=np.int16)
        self._preroll.clear()
        self._active_frames.clear()
        self._in_speech = False
        self._speech_streak = 0
        self._silence_streak = 0
        self._speech_frames_count = 0
        self._reset_silero_state()

    def _frame_features(self, frame_f32: np.ndarray) -> tuple[float, float]:
        rms = float(np.sqrt(np.mean(frame_f32 * frame_f32)))
        signs = np.signbit(frame_f32)
        zcr = float(np.mean(signs[1:] != signs[:-1])) if frame_f32.size > 1 else 0.0
        return rms, zcr

    def _silero_prob(self, frame_f32: np.ndarray) -> Optional[float]:
        if self._vad_model is None:
            return None
        inp = np.concatenate([self._ctx, frame_f32.reshape(1, self.frame_samples)], axis=1)
        out, self._h, self._c = self._vad_model.session.run(
            None,
            {"input": inp, "h": self._h, "c": self._c},
        )
        self._ctx = frame_f32[-_SILERO_CONTEXT_SAMPLES:].reshape(1, _SILERO_CONTEXT_SAMPLES)
        return float(out.reshape(-1)[0])

    def _is_speech_frame(self, frame_i16: np.ndarray) -> bool:
        frame_f32 = frame_i16.astype(np.float32) / 32768.0
        rms, zcr = self._frame_features(frame_f32)
        self._frames_seen += 1

        # Stage 1: RMS + ZCR energy gate
        gate_thresh = max(
            self.noise_floor_rms * self.snr_multiplier,
            self.min_rms_threshold,
        )
        energy_pass = rms >= gate_thresh and (0.005 <= zcr <= 0.55)

        if self.mode == "energy" or self._vad_model is None:
            is_speech = energy_pass
        elif self.mode == "silero":
            prob = self._silero_prob(frame_f32)
            thresh = self.neg_threshold if self._in_speech else self.threshold
            is_speech = (prob is not None and prob >= thresh)
        else:
            # Hybrid: Stage 1 energy pre-gate (still advance Silero state for continuity)
            prob = self._silero_prob(frame_f32)
            thresh = self.neg_threshold if self._in_speech else self.threshold
            is_speech = bool(energy_pass and prob is not None and prob >= thresh)

        # Update adaptive noise floor only during genuinely quiet non-speech frames
        # so loud speech onsets, fricatives, coughs, or desk bumps never poison noise_floor_rms.
        if not self._in_speech and not is_speech and rms < gate_thresh:
            alpha = 0.2 if self._frames_seen <= self.calibrate_frames else 0.05
            self.noise_floor_rms = (1.0 - alpha) * self.noise_floor_rms + alpha * rms

        self.last_rms = rms
        self.last_is_speech = is_speech
        return is_speech

    def _pcm_bytes_to_int16(self, pcm_bytes: bytes) -> np.ndarray:
        """Convert raw bytes to int16 samples safely, buffering any trailing odd byte."""
        if not pcm_bytes:
            return np.empty(0, dtype=np.int16)
        if self._odd_byte:
            pcm_bytes = self._odd_byte + pcm_bytes
            self._odd_byte = b""
        if len(pcm_bytes) % 2 == 1:
            self._odd_byte = pcm_bytes[-1:]
            pcm_bytes = pcm_bytes[:-1]
        if not pcm_bytes:
            return np.empty(0, dtype=np.int16)
        samples = np.frombuffer(pcm_bytes, dtype=np.int16)
        if abs(self.input_gain - 1.0) > 1e-3 and samples.size > 0:
            scaled = np.clip(samples.astype(np.float32) * self.input_gain, -32768.0, 32767.0)
            return scaled.astype(np.int16)
        return samples

    def feed_idle_preroll(self, pcm_bytes: bytes) -> None:
        """Buffer pre-roll frames while PTT is idle without triggering speech."""
        if not pcm_bytes:
            return
        samples = self._pcm_bytes_to_int16(pcm_bytes)
        if samples.size == 0:
            return
        if self._remainder.size > 0:
            samples = np.concatenate([self._remainder, samples])
        n_full = (samples.size // self.frame_samples) * self.frame_samples
        self._remainder = samples[n_full:].copy()
        for idx in range(0, n_full, self.frame_samples):
            frame = samples[idx : idx + self.frame_samples].copy()
            frame_f32 = frame.astype(np.float32) / 32768.0
            rms, _ = self._frame_features(frame_f32)
            self._frames_seen += 1
            if rms < max(self.noise_floor_rms * self.snr_multiplier, self.min_rms_threshold):
                self.noise_floor_rms = 0.95 * self.noise_floor_rms + 0.05 * rms
            self._preroll.append(frame)

    def process_pcm(self, pcm_bytes: bytes) -> list[np.ndarray]:
        """Feed raw int16 mono PCM bytes and return completed utterance arrays."""
        if not pcm_bytes:
            return []
        samples = self._pcm_bytes_to_int16(pcm_bytes)
        if samples.size == 0:
            return []

        if self._remainder.size > 0:
            samples = np.concatenate([self._remainder, samples])

        n_full = (samples.size // self.frame_samples) * self.frame_samples
        self._remainder = samples[n_full:].copy()

        utterances: list[np.ndarray] = []
        for idx in range(0, n_full, self.frame_samples):
            frame = samples[idx : idx + self.frame_samples].copy()
            is_speech = self._is_speech_frame(frame)

            if not self._in_speech:
                self._preroll.append(frame)
                if is_speech:
                    self._speech_streak += 1
                    if self._speech_streak >= self.speech_start_frames:
                        self._in_speech = True
                        self._silence_streak = 0
                        self._active_frames = list(self._preroll)
                        self._speech_frames_count = self._speech_streak
                        self._preroll.clear()
                else:
                    self._speech_streak = 0
            else:
                self._active_frames.append(frame)
                if is_speech:
                    self._silence_streak = 0
                    self._speech_frames_count += 1
                else:
                    self._silence_streak += 1

                if (
                    self._silence_streak >= self.end_silence_frames
                    or len(self._active_frames) >= self.max_speech_frames
                ):
                    if self._speech_frames_count >= self.min_speech_frames:
                        utterances.append(np.concatenate(self._active_frames))
                    self._active_frames.clear()
                    self._in_speech = False
                    self._speech_streak = 0
                    self._silence_streak = 0
                    self._speech_frames_count = 0

        return utterances

    def flush(self) -> Optional[np.ndarray]:
        """Flush any active utterance (e.g. on PTT release or end-of-stream)."""
        if self._remainder.size > 0 and self._in_speech:
            padded = np.pad(
                self._remainder,
                (0, max(0, self.frame_samples - self._remainder.size)),
            )
            self._active_frames.append(padded)
        self._odd_byte = b""
        self._remainder = np.empty(0, dtype=np.int16)

        if self._in_speech and self._speech_frames_count >= self.min_speech_frames:
            utt = np.concatenate(self._active_frames)
            self._active_frames.clear()
            self._in_speech = False
            self._speech_streak = 0
            self._silence_streak = 0
            self._speech_frames_count = 0
            self._reset_silero_state()
            return utt

        self._active_frames.clear()
        self._in_speech = False
        self._speech_streak = 0
        self._silence_streak = 0
        self._speech_frames_count = 0
        self._reset_silero_state()
        return None


class VoiceRecognizer:
    """Streams microphone audio through VAD + pluggable offline ASR backend."""

    def __init__(
        self,
        model_path: Path | str,
        sample_rate: int = 16000,
        block_size: int = 2000,
        device: Optional[int | str] = None,
        grammar_phrases: Optional[list[str]] = None,
        *,
        engine: str = "auto",
        vosk_model_path: Optional[Path | str] = None,
        whisper_device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        language: str = "pt",
        beam_size: int = 1,
        initial_prompt: Optional[str] = None,
        vad_config: Optional[dict[str, Any]] = None,
        cooldown_ms: Optional[int] = None,
        input_gain: float = 1.0,
        backend: Optional[ASRBackend] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.sample_rate = int(sample_rate)
        self.block_size = int(block_size)
        self.device = device
        self.input_gain = max(0.1, float(input_gain))
        self.stats = AudioStats()
        self.last_latency_ms: Optional[float] = None
        self._clock = clock
        self._audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=_QUEUE_MAXSIZE)

        vad_cfg = dict(vad_config or {})
        self.cooldown_ms = int(
            cooldown_ms if cooldown_ms is not None else vad_cfg.get("cooldown_ms", 450)
        )
        self._last_norm_text: str = ""
        self._last_emit_time: float = -1e9

        if backend is not None:
            self._backend: ASRBackend = backend
            self.engine_name = getattr(backend, "engine_name", "custom")
        else:
            req_engine = (engine or "auto").lower()
            model_dir = Path(model_path)
            if req_engine == "auto":
                if model_dir.is_dir() and (model_dir / "model.bin").is_file():
                    req_engine = "faster_whisper"
                elif vosk_model_path and Path(vosk_model_path).exists():
                    req_engine = "vosk"
                    model_dir = Path(vosk_model_path)
                elif model_dir.exists() and not (model_dir / "model.bin").is_file():
                    req_engine = "vosk"
                else:
                    req_engine = "faster_whisper"

            if req_engine == "vosk":
                self._backend = VoskBackend(
                    model_path=model_dir,
                    sample_rate=self.sample_rate,
                    grammar_phrases=grammar_phrases,
                )
                self.engine_name = "vosk"
            elif req_engine == "faster_whisper":
                self._backend = FasterWhisperBackend(
                    model_path=model_dir,
                    device=whisper_device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    language=language,
                    beam_size=beam_size,
                    initial_prompt=initial_prompt,
                )
                self.engine_name = "faster_whisper"
            else:
                raise ValueError(f"Motor ASR desconhecido: {engine!r}")

        self.segmenter = VadSegmenter(
            sample_rate=self.sample_rate,
            mode=str(vad_cfg.get("mode", "hybrid")),
            threshold=float(vad_cfg.get("threshold", 0.5)),
            neg_threshold=float(vad_cfg.get("neg_threshold", 0.35)),
            pre_roll_ms=int(vad_cfg.get("pre_roll_ms", 300)),
            end_silence_ms=int(vad_cfg.get("end_silence_ms", 320)),
            min_speech_ms=int(vad_cfg.get("min_speech_ms", 180)),
            max_speech_ms=int(vad_cfg.get("max_speech_ms", 5000)),
            noise_floor_rms=float(vad_cfg.get("noise_floor_rms", 0.008)),
            snr_multiplier=float(vad_cfg.get("snr_multiplier", 2.2)),
            min_rms_threshold=float(vad_cfg.get("min_rms_threshold", 0.007)),
            auto_calibrate_ms=int(vad_cfg.get("auto_calibrate_ms", 300)),
            input_gain=self.input_gain,
        )

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        if status:
            if getattr(status, "input_overflow", False):
                self.stats.input_overflows += 1
            if getattr(status, "input_underflow", False):
                self.stats.input_underflows += 1

        chunk = bytes(indata)
        if self._audio_queue.full():
            try:
                self._audio_queue.get_nowait()
                self.stats.queue_drops += 1
            except queue.Empty:
                pass
        try:
            self._audio_queue.put_nowait(chunk)
        except queue.Full:  # pragma: no cover - concurrent race guard
            self.stats.queue_drops += 1

    def _drain_queue(self) -> None:
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

    def _passes_cooldown(self, text: str) -> bool:
        cleaned = text.strip()
        if not cleaned or cleaned == "[unk]":
            return False
        now = self._clock()
        norm = _normalize_for_cooldown(cleaned)
        if (
            self.cooldown_ms > 0
            and norm == self._last_norm_text
            and (now - self._last_emit_time) * 1000.0 < self.cooldown_ms
        ):
            return False
        self._last_norm_text = norm
        self._last_emit_time = now
        return True

    def process_pcm_chunk(self, pcm_bytes: bytes) -> list[str]:
        """Process raw int16 mono PCM bytes offline and return emitted transcripts."""
        emitted: list[str] = []
        if self._backend.is_streaming:
            # Run VAD gate for noise floor tracking; also feed streaming recognizer
            self.segmenter.process_pcm(pcm_bytes)
            self.stats.noise_floor_rms = self.segmenter.noise_floor_rms
            t0 = time.perf_counter()
            text = self._backend.accept_pcm(pcm_bytes)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if text and self._passes_cooldown(text):
                self.last_latency_ms = elapsed_ms
                self.stats.utterances_emitted += 1
                emitted.append(text)
            return emitted

        utterances = self.segmenter.process_pcm(pcm_bytes)
        self.stats.noise_floor_rms = self.segmenter.noise_floor_rms
        for utt in utterances:
            t0 = time.perf_counter()
            text = self._backend.transcribe_utterance(utt, self.sample_rate)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if text and self._passes_cooldown(text):
                self.last_latency_ms = elapsed_ms
                self.stats.utterances_emitted += 1
                emitted.append(text)
        return emitted

    def flush(self) -> list[str]:
        """Flush any pending utterance in the VAD segmenter or streaming backend."""
        emitted: list[str] = []
        if self._backend.is_streaming:
            self.segmenter.flush()
            t0 = time.perf_counter()
            text = self._backend.flush()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if text and self._passes_cooldown(text):
                self.last_latency_ms = elapsed_ms
                self.stats.utterances_emitted += 1
                emitted.append(text)
            return emitted

        utt = self.segmenter.flush()
        if utt is not None:
            t0 = time.perf_counter()
            text = self._backend.transcribe_utterance(utt, self.sample_rate)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if text and self._passes_cooldown(text):
                self.last_latency_ms = elapsed_ms
                self.stats.utterances_emitted += 1
                emitted.append(text)
        return emitted

    def run(
        self,
        on_text: Callable[[str], None],
        push_to_talk_key: Optional[str] = None,
        stop_check: Optional[Callable[[], bool]] = None,
        on_level: Optional[Callable[[float, bool], None]] = None,
    ) -> None:
        """Start the blocking recognition loop until interrupted or stop_check() is True."""
        ptt_active = False
        resolved_device = resolve_input_device(self.device, sample_rate=self.sample_rate)
        last_overflow_warn = -1e9
        last_seen_overflows = 0

        with sd.RawInputStream(
            samplerate=self.sample_rate,
            blocksize=self.block_size,
            device=resolved_device,
            dtype="int16",
            channels=1,
            callback=self._audio_callback,
        ):
            while stop_check is None or not stop_check():
                now = self._clock()
                if (
                    self.stats.input_overflows > last_seen_overflows
                    and (now - last_overflow_warn) >= 5.0
                ):
                    last_seen_overflows = self.stats.input_overflows
                    last_overflow_warn = now
                    logger.warning(
                        "Audio overflow detectado (%d eventos, %d drops).",
                        self.stats.input_overflows,
                        self.stats.queue_drops,
                    )

                try:
                    data = self._audio_queue.get(timeout=0.1)
                except queue.Empty:
                    if (
                        push_to_talk_key
                        and ptt_active
                        and not is_key_pressed(push_to_talk_key)
                    ):
                        ptt_active = False
                        for text in self.flush():
                            on_text(text)
                    continue

                if push_to_talk_key:
                    pressed = is_key_pressed(push_to_talk_key)
                    if pressed and not ptt_active:
                        ptt_active = True
                        self._backend.reset()
                    elif not pressed:
                        if ptt_active:
                            ptt_active = False
                            for text in self.flush():
                                on_text(text)
                        else:
                            self.segmenter.feed_idle_preroll(data)
                        continue

                for text in self.process_pcm_chunk(data):
                    on_text(text)
                if on_level is not None:
                    on_level(self.segmenter.last_rms, self.segmenter.last_is_speech)

            if ptt_active:
                ptt_active = False
                for text in self.flush():
                    on_text(text)
