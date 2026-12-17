"""Offline unit tests for app-only voice calibration and the mobile web panel."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src.calibration import (
    CALIBRATION_PHRASES,
    apply_calibration_to_config,
    apply_calibration_to_recognizer,
    compute_calibration_profile,
)
from src.main import MuteKeyWatcher
from src.recognizer import VadSegmenter
from src.web_panel import MobileWebPanelServer


def test_calibration_profile_quiet_and_loud_mic() -> None:
    assert len(CALIBRATION_PHRASES) >= 3
    rng = np.random.default_rng(7)
    noise = (rng.normal(0, 0.002, 16000) * 32767.0).astype(np.int16)

    quiet_speech = (rng.normal(0, 0.02, 16000) * 32767.0).astype(np.int16)
    res_quiet = compute_calibration_profile(noise, [quiet_speech])
    assert res_quiet.input_gain > 1.5
    assert 0.002 <= res_quiet.noise_floor_rms <= 0.035
    assert 0.004 <= res_quiet.min_rms_threshold <= 0.028

    loud_speech = (rng.normal(0, 0.25, 16000) * 32767.0).astype(np.int16)
    res_loud = compute_calibration_profile(noise, [loud_speech])
    assert 0.6 <= res_loud.input_gain <= 1.0


def test_apply_calibration_to_config_and_recognizer(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        json.dumps({"input_gain": 1.0, "vad": {"threshold": 0.5}}),
        encoding="utf-8",
    )
    noise = np.zeros(16000, dtype=np.int16)
    speech = (np.ones(16000, dtype=np.float32) * 0.1 * 32767.0).astype(np.int16)
    res = compute_calibration_profile(noise, [speech])

    updated = apply_calibration_to_config(cfg_path, res)
    assert updated["input_gain"] == res.input_gain
    assert updated["vad"]["min_rms_threshold"] == res.min_rms_threshold

    fake_rec = SimpleNamespace(
        input_gain=1.0,
        segmenter=SimpleNamespace(
            input_gain=1.0,
            noise_floor_rms=0.008,
            min_rms_threshold=0.007,
            threshold=0.5,
            snr_multiplier=2.2,
        ),
    )
    apply_calibration_to_recognizer(fake_rec, res)
    assert fake_rec.input_gain == res.input_gain
    assert fake_rec.segmenter.input_gain == res.input_gain
    assert fake_rec.segmenter.min_rms_threshold == res.min_rms_threshold


def test_vad_segmenter_applies_software_input_gain() -> None:
    seg = VadSegmenter(mode="energy", input_gain=2.5)
    raw = np.array([1000, -1000, 20000, -20000], dtype=np.int16).tobytes()
    scaled = seg._pcm_bytes_to_int16(raw)
    assert list(scaled) == [2500, -2500, 32767, -32768]


def test_mobile_web_panel_endpoints_and_trigger() -> None:
    commands_data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    state = {"muted": False, "last_command": "idle", "latency_ms": 88.0}
    triggered: list[str] = []

    def _toggle_mute() -> bool:
        state["muted"] = not state["muted"]
        return bool(state["muted"])

    def _trigger(entry_id: str) -> tuple[bool, str]:
        if entry_id == "breach_flash":
            triggered.append(entry_id)
            return True, "Enviado: breach_flash"
        return False, "Desconhecido"

    srv = MobileWebPanelServer(
        commands_data=commands_data,
        get_status=lambda: dict(state),
        on_toggle_mute=_toggle_mute,
        on_trigger_command=_trigger,
        host="127.0.0.1",
        port=0,
    )
    srv.start()
    base = f"http://127.0.0.1:{srv.actual_port}"
    try:
        with urllib.request.urlopen(f"{base}/") as resp:
            html = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "RoN Voice PT-BR" in html

        with urllib.request.urlopen(f"{base}/manifest.json") as resp:
            manifest = json.loads(resp.read().decode("utf-8"))
            assert manifest["display"] == "fullscreen"

        with urllib.request.urlopen(f"{base}/api/commands") as resp:
            cmds_payload = json.loads(resp.read().decode("utf-8"))
            assert len(cmds_payload["items"]) == 70

        req_mute = urllib.request.Request(f"{base}/api/mute", data=b"", method="POST")
        with urllib.request.urlopen(req_mute) as resp:
            status_payload = json.loads(resp.read().decode("utf-8"))
            assert status_payload["muted"] is True

        req_trig = urllib.request.Request(
            f"{base}/api/trigger",
            data=json.dumps({"id": "breach_flash"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_trig) as resp:
            trig_payload = json.loads(resp.read().decode("utf-8"))
            assert trig_payload["ok"] is True
            assert triggered == ["breach_flash"]
    finally:
        srv.stop()


def test_mute_key_watcher_rising_edge_only(monkeypatch) -> None:
    states = iter([False, True, True, False, True])
    monkeypatch.setattr("src.main.is_key_pressed", lambda _k: next(states))
    w = MuteKeyWatcher("MOUSE4")
    assert w.poll() is False
    assert w.poll() is True
    assert w.poll() is False  # held down -> does not re-trigger
    assert w.poll() is False
    assert w.poll() is True   # second press -> triggers
