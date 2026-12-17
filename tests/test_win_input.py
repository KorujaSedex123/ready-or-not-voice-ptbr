"""Unit tests for Windows SendInput key mapping and dispatch (mocked ctypes)."""

from __future__ import annotations

import ctypes
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src import win_input

ALL_50_CANONICAL_COMBOS = (
    [f"F{n}" for n in range(13, 25)]
    + [f"Shift+F{n}" for n in range(13, 25)]
    + [f"Ctrl+F{n}" for n in range(13, 25)]
    + [f"Alt+F{n}" for n in range(13, 25)]
    + [f"Ctrl+Shift+F{n}" for n in range(13, 25)]
    + [f"Alt+Shift+F{n}" for n in range(13, 23)]
)


class TestVirtualKeyMapping:
    def test_f13_through_f24_codes(self) -> None:
        for idx, f_num in enumerate(range(13, 25)):
            assert win_input.resolve_vk(f"F{f_num}") == 0x7C + idx
            assert win_input.resolve_vk(f"f{f_num}") == 0x7C + idx

    def test_modifiers_mouse_and_letters(self) -> None:
        assert win_input.resolve_vk("Shift") == 0x10
        assert win_input.resolve_vk("Ctrl") == 0x11
        assert win_input.resolve_vk("Alt") == 0x12
        assert win_input.resolve_vk("XBUTTON1") == 0x05
        assert win_input.resolve_vk("XBUTTON2") == 0x06
        assert win_input.resolve_vk("v") == 0x56
        assert win_input.resolve_vk("Z") == 0x5A
        assert win_input.resolve_vk("1") == 0x31

    def test_unsupported_key_raises(self) -> None:
        with pytest.raises(ValueError, match="Unsupported key name"):
            win_input.resolve_vk("NON_EXISTENT_KEY")

    def test_parse_key_combo(self) -> None:
        assert win_input.parse_key_combo("F13") == ([], 0x7C)
        assert win_input.parse_key_combo("Shift+F14") == ([0x10], 0x7D)
        assert win_input.parse_key_combo("Ctrl+Shift+A") == ([0x11, 0x10], 0x41)

    @pytest.mark.parametrize("combo", ALL_50_CANONICAL_COMBOS)
    def test_parse_all_50_canonical_combos(self, combo: str) -> None:
        mods, main_vk = win_input.parse_key_combo(combo)
        assert 0x7C <= main_vk <= 0x87
        for mod in mods:
            assert mod in {0x10, 0x11, 0x12}

    def test_all_commands_ptbr_keys_parse_cleanly(self) -> None:
        data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
        seen_ue4ss: list[str] = []
        for section in ("teams", "commands"):
            for entry in data[section].values():
                for k in entry["keys"]:
                    win_input.parse_key_combo(k)
                    seen_ue4ss.append(k)
                for vk in entry.get("vanilla_keys", []):
                    win_input.parse_key_combo(vk)
        assert len(seen_ue4ss) == 70
        assert len(set(seen_ue4ss)) == 70
        assert set(seen_ue4ss) == set(ALL_50_CANONICAL_COMBOS)

    def test_parse_empty_and_malformed_combo_raises(self) -> None:
        with pytest.raises(ValueError, match="Empty key combo"):
            win_input.parse_key_combo("   ")
        with pytest.raises(ValueError, match="Invalid key combo"):
            win_input.parse_key_combo("Ctrl+")
        with pytest.raises(ValueError, match="Invalid key combo"):
            win_input.parse_key_combo("+F13")


class TestSendInputDispatch:
    def _run_mocked_combo(self, combo: str, hold_ms: int = 40) -> tuple[list[list[tuple[int, int, int]]], MagicMock]:
        recorded_batches: list[list[tuple[int, int, int]]] = []

        def fake_send_input(count: int, arr_ptr: object, struct_size: int) -> int:
            assert struct_size == ctypes.sizeof(win_input.INPUT)
            batch = []
            for i in range(count):
                ki = arr_ptr[i].union.ki
                batch.append((ki.wVk, ki.wScan, ki.dwFlags))
            recorded_batches.append(batch)
            return count

        mock_user32 = MagicMock()
        mock_user32.MapVirtualKeyW.side_effect = lambda vk, _: vk + 100
        mock_user32.SendInput.side_effect = fake_send_input

        with patch.object(win_input, "_user32", mock_user32), patch.object(
            win_input.time, "sleep"
        ) as mock_sleep:
            win_input.send_key_combo(combo, hold_ms=hold_ms)
        return recorded_batches, mock_sleep

    def test_send_key_combo_shift_f14(self) -> None:
        recorded_batches, mock_sleep = self._run_mocked_combo("Shift+F14", hold_ms=40)
        assert len(recorded_batches) == 2
        assert recorded_batches[0] == [
            (0x10, 0x10 + 100, 0),
            (0x7D, 0x7D + 100, 0),
        ]
        assert recorded_batches[1] == [
            (0x7D, 0x7D + 100, win_input.KEYEVENTF_KEYUP),
            (0x10, 0x10 + 100, win_input.KEYEVENTF_KEYUP),
        ]
        mock_sleep.assert_called_once_with(0.04)

    def test_send_key_combo_ctrl_shift_f13_and_ctrl_alt(self) -> None:
        batches, _ = self._run_mocked_combo("Ctrl+Shift+F13", hold_ms=0)
        assert batches[0] == [
            (0x11, 0x11 + 100, 0),
            (0x10, 0x10 + 100, 0),
            (0x7C, 0x7C + 100, 0),
        ]
        assert batches[1] == [
            (0x7C, 0x7C + 100, win_input.KEYEVENTF_KEYUP),
            (0x10, 0x10 + 100, win_input.KEYEVENTF_KEYUP),
            (0x11, 0x11 + 100, win_input.KEYEVENTF_KEYUP),
        ]

        ctrl_batches, _ = self._run_mocked_combo("Ctrl+F15", hold_ms=0)
        assert ctrl_batches[0][0][0] == 0x11 and ctrl_batches[0][1][0] == 0x7E

        alt_batches, _ = self._run_mocked_combo("Alt+F20", hold_ms=0)
        assert alt_batches[0][0][0] == 0x12 and alt_batches[0][1][0] == 0x83

    def test_send_key_combo_raises_on_partial_send(self) -> None:
        mock_user32 = MagicMock()
        mock_user32.MapVirtualKeyW.return_value = 0
        mock_user32.SendInput.return_value = 0

        with patch.object(win_input, "_user32", mock_user32):
            with pytest.raises(OSError, match="SendInput sent 0/1 events"):
                win_input.send_key_combo("F16", hold_ms=0)

    def test_send_key_sequence_order_and_zero_delay(self) -> None:
        with patch.object(win_input, "send_key_combo") as mock_combo, patch.object(
            win_input.time, "sleep"
        ) as mock_sleep:
            win_input.send_key_sequence(["F14", "Shift+F14"], hold_ms=50, inter_key_delay_ms=60)
            assert mock_combo.call_count == 2
            mock_sleep.assert_called_once_with(0.06)

        with patch.object(win_input, "send_key_combo") as mock_combo, patch.object(
            win_input.time, "sleep"
        ) as mock_sleep:
            win_input.send_key_sequence(["F14", "Ctrl+F13"], hold_ms=0, inter_key_delay_ms=0)
            assert mock_combo.call_count == 2
            mock_sleep.assert_not_called()

    def test_non_windows_user32_none_fallbacks(self) -> None:
        with patch.object(win_input, "_user32", None):
            with pytest.raises(RuntimeError, match="Windows"):
                win_input.send_key_combo("F13", hold_ms=0)
            assert win_input.is_key_pressed("V") is False


class TestFocusAndKeyState:
    def test_is_target_focused(self) -> None:
        with patch.object(
            win_input, "get_foreground_process_name", return_value="ReadyOrNot-Win64-Shipping"
        ):
            assert win_input.is_target_focused("ReadyOrNot") is True
            assert win_input.is_target_focused("Notepad") is False

        with patch.object(win_input, "get_foreground_process_name", return_value=None):
            assert win_input.is_target_focused("ReadyOrNot") is False
            assert win_input.is_target_focused(None) is True

    def test_is_key_pressed(self) -> None:
        mock_user32 = MagicMock()
        mock_user32.GetAsyncKeyState.side_effect = [0x8000, 0x0000]

        with patch.object(win_input, "_user32", mock_user32):
            assert win_input.is_key_pressed("V") is True
            assert win_input.is_key_pressed("V") is False

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows-only ctypes kernel32 check")
    def test_kernel32_handle_prototypes_configured(self) -> None:
        from ctypes import wintypes

        assert win_input._kernel32 is not None
        assert win_input._kernel32.OpenProcess.restype == wintypes.HANDLE
        assert win_input._kernel32.OpenProcess.argtypes == (
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        )
        assert win_input._kernel32.QueryFullProcessImageNameW.restype == wintypes.BOOL
        assert win_input._kernel32.CloseHandle.argtypes == (wintypes.HANDLE,)
        assert win_input._kernel32.CloseHandle.restype == wintypes.BOOL
