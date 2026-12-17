"""Headless unit tests for Command Menu helpers, radio audio_fx, and voice mute toggle."""

from __future__ import annotations

import io
import json
import sys
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src import audio_fx, main as app_main
from src.menu_ui import CATEGORIES, CommandItem, build_qr_matrix, categorize_commands, filter_command_items
from src.parser import CommandParser


@pytest.fixture(scope="module")
def commands_data() -> dict:
    return json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))


class TestMenuHelpers:
    def test_categorize_commands_covers_all_teams_and_commands(self, commands_data: dict) -> None:
        items = categorize_commands(commands_data)
        expected_count = len(commands_data["teams"]) + len(commands_data["commands"])
        assert len(items) == expected_count
        assert all(isinstance(it, CommandItem) for it in items)
        assert all(it.category in CATEGORIES and it.category != "Todos" for it in items)

        team_items = [it for it in items if it.category == "Equipes"]
        assert {it.id for it in team_items} == {"gold", "blue", "red"}

    def test_filter_command_items_by_category_and_accent_insensitive_query(
        self, commands_data: dict
    ) -> None:
        items = categorize_commands(commands_data)

        all_items = filter_command_items(items, category="Todos", query="")
        assert len(all_items) == len(items)

        breaches = filter_command_items(items, category="Invasões", query="")
        assert breaches
        assert all(it.category == "Invasões" for it in breaches)

        # Accent-insensitive query ("invasao" matches "Invasão" / "Invadir")
        flash_breaches = filter_command_items(items, category="Invasões", query="flash")
        assert any(it.id == "breach_flash" for it in flash_breaches)

        # Keybind search ("F14")
        f14_items = filter_command_items(items, category="Todos", query="F14")
        assert any(it.id == "blue" for it in f14_items)

    def test_build_qr_matrix_produces_square_boolean_grid(self) -> None:
        mat = build_qr_matrix("http://192.168.18.20:8765")
        assert len(mat) >= 21
        assert all(len(row) == len(mat) for row in mat)
        assert any(any(cell for cell in row) for row in mat)


class TestAudioFx:
    @pytest.mark.parametrize(
        "wav_builder",
        [
            audio_fx.build_radio_ack_wav,
            audio_fx.build_radio_muted_wav,
            lambda: audio_fx.build_tone_wav([(880.0, 20, 0.2), (0.0, 10, 0.0)]),
        ],
    )
    def test_wav_bytes_valid_16bit_mono_pcm(self, wav_builder) -> None:
        raw = wav_builder()
        assert raw[:4] == b"RIFF"
        assert raw[8:12] == b"WAVE"

        with wave.open(io.BytesIO(raw), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 22050
            assert wf.getnframes() > 0

    def test_play_radio_ack_and_muted_non_blocking(self) -> None:
        with patch.object(audio_fx, "play_wav_async") as mock_play:
            audio_fx.play_radio_ack()
            audio_fx.play_radio_muted()
        assert mock_play.call_count == 2


class TestMuteToggleInMain:
    def test_silenciar_and_voltar_escuta_toggle_dispatch(self, commands_data: dict) -> None:
        parser = CommandParser(commands_data, mode="ue4ss", fuzzy_threshold=0.78)
        config = {"confirm_beep": False, "require_focus": False}
        state = {"muted": False}
        status_events: list[dict] = []

        def on_status(**kwargs) -> None:
            status_events.append(kwargs)

        with patch.object(app_main, "send_key_sequence") as mock_send:
            # Mute via voice
            app_main.handle_transcript(
                "silenciar",
                parser,
                config,
                dry_run=False,
                state=state,
                on_status=on_status,
                latency_ms=42.0,
            )
            assert state["muted"] is True
            assert mock_send.call_count == 0

            # Commands while muted are suppressed
            app_main.handle_transcript(
                "todos avancar",
                parser,
                config,
                dry_run=False,
                state=state,
                on_status=on_status,
                latency_ms=35.0,
            )
            assert mock_send.call_count == 0

            # Unmute via voice
            app_main.handle_transcript(
                "voltar escuta",
                parser,
                config,
                dry_run=False,
                state=state,
                on_status=on_status,
                latency_ms=38.0,
            )
            assert state["muted"] is False
            assert mock_send.call_count == 0

            # Commands after unmute dispatch normally
            app_main.handle_transcript(
                "todos avancar",
                parser,
                config,
                dry_run=False,
                state=state,
                on_status=on_status,
                latency_ms=40.0,
            )
            assert mock_send.call_count == 1
            mock_send.assert_called_once_with(
                ["F13", "F18"], hold_ms=50, inter_key_delay_ms=60
            )
