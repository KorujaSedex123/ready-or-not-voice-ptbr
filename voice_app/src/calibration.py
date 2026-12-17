"""App-only voice & microphone calibration (software gain + VAD tuning, never touches Windows volume)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np

CALIBRATION_PHRASES: tuple[str, ...] = (
    "Todos, vem comigo",
    "Azul, invade com flash",
    "Vermelho, ao meu comando, arrombar com c4 e bang",
)


@dataclass(frozen=True)
class CalibrationResult:
    """Computed app-only audio gain and VAD thresholds."""

    noise_rms: float
    speech_avg_rms: float
    speech_peak_rms: float
    input_gain: float
    noise_floor_rms: float
    min_rms_threshold: float
    vad_threshold: float
    snr_multiplier: float

    def summary_ptbr(self) -> str:
        return (
            f"Ruído ambiente: {self.noise_rms:.4f} | Pico de fala: {self.speech_peak_rms:.3f}\n"
            f"Ganho interno do app: {self.input_gain:.2f}x | "
            f"Limiar mínimo VAD: {self.min_rms_threshold:.4f}"
        )


def _to_float32(samples: np.ndarray) -> np.ndarray:
    if samples.size == 0:
        return np.empty(0, dtype=np.float32)
    if samples.dtype == np.int16:
        return samples.astype(np.float32) / 32768.0
    return samples.astype(np.float32, copy=False)


def compute_rms(samples: np.ndarray) -> float:
    f32 = _to_float32(samples)
    if f32.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(f32 * f32)))


def compute_peak(samples: np.ndarray) -> float:
    f32 = _to_float32(samples)
    if f32.size == 0:
        return 0.0
    return float(np.max(np.abs(f32)))


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def compute_calibration_profile(
    noise_samples: np.ndarray,
    speech_samples_list: Sequence[np.ndarray],
) -> CalibrationResult:
    """Compute app-only input_gain and VAD thresholds from silence + speech samples."""
    noise_rms = compute_rms(noise_samples)

    speech_peaks = [compute_peak(s) for s in speech_samples_list if s.size > 0]
    speech_rmss: list[float] = []
    for s in speech_samples_list:
        f32 = _to_float32(s)
        if f32.size == 0:
            continue
        # Active speech frames (top 40% energy) so trailing silence doesn't dilute speech RMS
        frame_len = 512
        n_frames = f32.size // frame_len
        if n_frames > 0:
            frames = f32[: n_frames * frame_len].reshape(n_frames, frame_len)
            frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
            top_k = max(1, int(np.ceil(n_frames * 0.4)))
            active_rms = float(np.mean(np.sort(frame_rms)[-top_k:]))
            speech_rmss.append(active_rms)
        else:
            speech_rmss.append(compute_rms(f32))

    speech_peak_rms = max(speech_peaks) if speech_peaks else 0.15
    speech_avg_rms = float(np.mean(speech_rmss)) if speech_rmss else 0.05

    # Target peak ~0.35 in normalized float32 inside the app (safe headroom below 1.0)
    raw_gain = 0.35 / max(speech_peak_rms, 0.015)
    input_gain = round(_clamp(raw_gain, 0.6, 4.0), 2)

    scaled_noise = noise_rms * input_gain
    scaled_speech_avg = speech_avg_rms * input_gain

    noise_floor_rms = round(_clamp(max(scaled_noise * 1.15, 0.002), 0.002, 0.035), 4)
    min_rms_threshold = round(
        _clamp(
            max(scaled_noise * 2.0, min(scaled_speech_avg * 0.25, 0.025)),
            0.004,
            0.028,
        ),
        4,
    )
    snr_multiplier = 2.0 if scaled_noise <= 0.015 else 2.2
    vad_threshold = 0.45 if scaled_noise <= 0.012 else 0.52

    return CalibrationResult(
        noise_rms=round(noise_rms, 5),
        speech_avg_rms=round(speech_avg_rms, 5),
        speech_peak_rms=round(speech_peak_rms, 5),
        input_gain=input_gain,
        noise_floor_rms=noise_floor_rms,
        min_rms_threshold=min_rms_threshold,
        vad_threshold=vad_threshold,
        snr_multiplier=snr_multiplier,
    )


def apply_calibration_to_config(
    config_path: Path | str,
    result: CalibrationResult,
) -> dict[str, Any]:
    """Persist app-only calibration settings into config.json."""
    path = Path(config_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["input_gain"] = result.input_gain
    vad = dict(data.get("vad") or {})
    vad["noise_floor_rms"] = result.noise_floor_rms
    vad["min_rms_threshold"] = result.min_rms_threshold
    vad["threshold"] = result.vad_threshold
    vad["snr_multiplier"] = result.snr_multiplier
    data["vad"] = vad
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


def apply_calibration_to_recognizer(recognizer: Any, result: CalibrationResult) -> None:
    """Hot-apply calibration settings to a running VoiceRecognizer instance."""
    if recognizer is None:
        return
    recognizer.input_gain = result.input_gain
    seg = getattr(recognizer, "segmenter", None)
    if seg is not None:
        seg.input_gain = result.input_gain
        seg.noise_floor_rms = result.noise_floor_rms
        seg.min_rms_threshold = result.min_rms_threshold
        seg.threshold = result.vad_threshold
        seg.snr_multiplier = result.snr_multiplier


def record_audio_window(
    device: Optional[int],
    duration_s: float,
    sample_rate: int = 16000,
) -> np.ndarray:
    """Record a mono int16 window from the configured microphone via sounddevice."""
    import sounddevice as sd

    frames = max(1, int(round(duration_s * sample_rate)))
    rec = sd.rec(
        frames,
        samplerate=sample_rate,
        channels=1,
        dtype="int16",
        device=device,
    )
    sd.wait()
    return rec.reshape(-1).copy()
