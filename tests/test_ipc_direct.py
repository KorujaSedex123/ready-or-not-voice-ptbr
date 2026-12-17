"""Unit tests for direct UE4SS file-IPC command dispatch."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src import main as app_main
from src.ipc_client import is_queued_command, send_direct_command
from src.parser import CommandParser


def test_send_direct_command_writes_atomic_line(tmp_path: Path) -> None:
    cmd_file = tmp_path / "ron_voice_cmd.txt"
    out = send_direct_command("red", "breach_c2_flash", queued=True, cmd_path=cmd_file)
    assert out == cmd_file
    assert cmd_file.read_text(encoding="utf-8") == "red|1|breach_c2_flash\n"
    assert not cmd_file.with_suffix(".tmp").exists()


def test_is_queued_command_detection() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser(data, mode="ue4ss")

    p_direct = parser.parse("azul invade com flash")
    assert p_direct is not None
    assert is_queued_command(p_direct) is False

    p_queued = parser.parse("vermelho ao meu comando arrombar com c4 e bang")
    assert p_queued is not None
    assert is_queued_command(p_queued) is True


def test_handle_transcript_uses_direct_ipc_when_enabled() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser(data, mode="ue4ss")
    cfg = {
        "mode": "ue4ss",
        "ipc_mode": "direct",
        "require_focus": False,
        "confirm_beep": False,
    }

    with patch.object(app_main, "send_direct_command") as mock_ipc, patch.object(
        app_main, "send_key_sequence"
    ) as mock_keys:
        app_main.handle_transcript("azul ao meu comando invade com flash", parser, cfg)
        assert mock_keys.call_count == 0
        mock_ipc.assert_called_once_with(
            team="blue", action="breach_flash", queued=True
        )
