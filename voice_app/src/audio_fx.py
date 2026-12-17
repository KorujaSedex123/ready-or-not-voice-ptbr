"""Tactical radio squelch/ack audio feedback using in-memory PCM WAV + winsound."""

from __future__ import annotations

import io
import math
import struct
import threading
import wave
from typing import Iterable

_SAMPLE_RATE = 22050


def build_tone_wav(
    segments: Iterable[tuple[float, int, float]],
    sample_rate: int = _SAMPLE_RATE,
) -> bytes:
    """Build an in-memory 16-bit mono PCM WAV from (freq_hz, duration_ms, volume) tuples.

    freq_hz <= 0 produces silence for duration_ms.
    """
    samples: list[int] = []
    fade_samples = max(1, int(sample_rate * 0.004))

    for freq_hz, duration_ms, volume in segments:
        count = max(1, int(sample_rate * (duration_ms / 1000.0)))
        amp = max(0.0, min(1.0, float(volume))) * 32767.0

        if freq_hz <= 0:
            samples.extend([0] * count)
            continue

        for i in range(count):
            env = 1.0
            if i < fade_samples:
                env = i / fade_samples
            elif i >= count - fade_samples:
                env = (count - 1 - i) / fade_samples
            val = math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)) * amp * env
            samples.append(max(-32767, min(32767, int(val))))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def build_radio_ack_wav() -> bytes:
    """Short tactical double-chirp radio acknowledgment."""
    return build_tone_wav(
        [
            (1050.0, 35, 0.28),
            (0.0, 15, 0.0),
            (1400.0, 45, 0.30),
        ]
    )


def build_radio_muted_wav() -> bytes:
    """Low descending tone for muted / unfocused / denied feedback."""
    return build_tone_wav(
        [
            (420.0, 55, 0.25),
            (0.0, 15, 0.0),
            (310.0, 70, 0.25),
        ]
    )


_ACK_WAV: bytes | None = None
_MUTED_WAV: bytes | None = None


def _get_ack_wav() -> bytes:
    global _ACK_WAV
    if _ACK_WAV is None:
        _ACK_WAV = build_radio_ack_wav()
    return _ACK_WAV


def _get_muted_wav() -> bytes:
    global _MUTED_WAV
    if _MUTED_WAV is None:
        _MUTED_WAV = build_radio_muted_wav()
    return _MUTED_WAV


def play_wav_async(wav_bytes: bytes, fallback_freq: int = 880, fallback_ms: int = 75) -> None:
    """Play in-memory WAV bytes asynchronously via winsound, with Beep fallback."""

    def _play() -> None:
        try:
            import winsound

            flags = getattr(winsound, "SND_MEMORY", 0) | getattr(winsound, "SND_ASYNC", 0)
            try:
                winsound.PlaySound(wav_bytes, flags)
            except Exception:
                winsound.Beep(fallback_freq, fallback_ms)
        except Exception:
            pass

    threading.Thread(target=_play, daemon=True).start()


def play_radio_ack() -> None:
    """Play non-blocking tactical radio confirmation chirp."""
    play_wav_async(_get_ack_wav(), fallback_freq=880, fallback_ms=75)


def play_radio_muted() -> None:
    """Play non-blocking low tone for muted or unfocused state."""
    play_wav_async(_get_muted_wav(), fallback_freq=440, fallback_ms=100)
