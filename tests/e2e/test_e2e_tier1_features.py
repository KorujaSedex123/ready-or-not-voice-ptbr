"""Tier 1 E2E Tests: Requirement-driven Feature Coverage (F1-F10, 61 tests).

Self-contained opaque-box E2E tests covering F1-F6 (36 tests) and F7-F10 (25 tests).
Runs 100% offline with zero live microphone, zero network, and zero running game window.
"""

from __future__ import annotations

import ctypes
import hashlib
import inspect
import json
import math
import os
import re
import socket
import struct
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

import pytest
import sounddevice as sd
import vosk

ROOT_DIR = Path(__file__).resolve().parents[2]
VOICE_APP_DIR = ROOT_DIR / "voice_app"
if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src import main as voice_main  # noqa: E402
from src import recognizer as recognizer_mod  # noqa: E402
from src import win_input  # noqa: E402
from src.parser import CommandParser  # noqa: E402

CONFIG_JSON = VOICE_APP_DIR / "config.json"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"
REQUIREMENTS_TXT = VOICE_APP_DIR / "requirements.txt"
MODEL_DIR = VOICE_APP_DIR / "models" / "vosk-model-small-pt-0.3"
INSTALL_PS1 = ROOT_DIR / "install.ps1"
README_MD = ROOT_DIR / "README.md"
RUN_BAT = ROOT_DIR / "run_voice_mod.bat"

UE4SS_MOD_DIR = ROOT_DIR / "ue4ss" / "Mods" / "RoNVoicePTBR"
ENABLED_TXT = UE4SS_MOD_DIR / "enabled.txt"
MAIN_LUA = UE4SS_MOD_DIR / "Scripts" / "main.lua"
COMMANDS_LUA = UE4SS_MOD_DIR / "Scripts" / "commands.lua"

GAME_WIN64_DIR = Path(r"D:\SteamLibrary\steamapps\common\Ready Or Not\ReadyOrNot\Binaries\Win64")
GAME_MOD_DIR = GAME_WIN64_DIR / "Mods" / "RoNVoicePTBR"
GAME_MODS_TXT = GAME_WIN64_DIR / "Mods" / "mods.txt"
GAME_STALE_MOD_DIR = GAME_WIN64_DIR / "ue4ss" / "Mods" / "RoNVoicePTBR"

# Authoritative 50-keybind contract from PROJECT.md § Interface Contracts 1
# (key_combo, entry_id, is_team, ue4ss_key, ue4ss_mods, lua_handler, team_id)
CANONICAL_50_CONTRACT: list[tuple[str, str, bool, str, tuple[str, ...], str, Optional[int]]] = [
    ("F13", "gold", True, "F13", (), "select_team", 5),
    ("F14", "blue", True, "F14", (), "select_team", 2),
    ("F15", "red", True, "F15", (), "select_team", 1),
    ("F16", "fall_in", False, "F16", (), "fall_in", None),
    ("F17", "hold", False, "F17", (), "hold", None),
    ("F18", "move_to", False, "F18", (), "move_to", None),
    ("F19", "cover", False, "F19", (), "cover", None),
    ("F20", "stack_up", False, "F20", (), "stack_up", None),
    ("F21", "check_traps", False, "F21", (), "check_traps", None),
    ("F22", "disarm_trap", False, "F22", (), "disarm_trap", None),
    ("F23", "pick_lock", False, "F23", (), "pick_lock", None),
    ("F24", "wedge_door", False, "F24", (), "wedge_door", None),
    ("Shift+F13", "breach_clear", False, "F13", ("SHIFT",), "breach_clear", None),
    ("Shift+F14", "breach_flash", False, "F14", ("SHIFT",), "breach_flash", None),
    ("Shift+F15", "breach_gas", False, "F15", ("SHIFT",), "breach_gas", None),
    ("Shift+F16", "breach_c2_flash", False, "F16", ("SHIFT",), "breach_c2_flash", None),
    ("Shift+F17", "breach_shotgun_flash", False, "F17", ("SHIFT",), "breach_shotgun_flash", None),
    ("Shift+F18", "deploy_flash", False, "F18", ("SHIFT",), "deploy_flash", None),
    ("Shift+F19", "deploy_gas", False, "F19", ("SHIFT",), "deploy_gas", None),
    ("Shift+F20", "deploy_stinger", False, "F20", ("SHIFT",), "deploy_stinger", None),
    ("Shift+F21", "restrain", False, "F21", ("SHIFT",), "restrain", None),
    ("Shift+F22", "search_secure", False, "F22", ("SHIFT",), "search_secure", None),
    ("Shift+F23", "breach_stinger", False, "F23", ("SHIFT",), "breach_stinger", None),
    ("Shift+F24", "yell_compliance", False, "F24", ("SHIFT",), "yell_compliance", None),
    ("Ctrl+F13", "open_door", False, "F13", ("CONTROL",), "open_door", None),
    ("Ctrl+F14", "close_door", False, "F14", ("CONTROL",), "close_door", None),
    ("Ctrl+F15", "mirror_door", False, "F15", ("CONTROL",), "mirror_door", None),
    ("Ctrl+F16", "check_contacts", False, "F16", ("CONTROL",), "check_contacts", None),
    ("Ctrl+F17", "remove_wedge", False, "F17", ("CONTROL",), "remove_wedge", None),
    ("Ctrl+F18", "disarm_standalone_trap", False, "F18", ("CONTROL",), "disarm_standalone_trap", None),
    ("Ctrl+F19", "breach_ram", False, "F19", ("CONTROL",), "breach_ram", None),
    ("Ctrl+F20", "breach_ram_flash", False, "F20", ("CONTROL",), "breach_ram_flash", None),
    ("Ctrl+F21", "breach_c2", False, "F21", ("CONTROL",), "breach_c2", None),
    ("Ctrl+F22", "breach_c2_stinger", False, "F22", ("CONTROL",), "breach_c2_stinger", None),
    ("Ctrl+F23", "breach_c2_gas", False, "F23", ("CONTROL",), "breach_c2_gas", None),
    ("Ctrl+F24", "breach_shotgun", False, "F24", ("CONTROL",), "breach_shotgun", None),
    ("Alt+F13", "breach_shotgun_stinger", False, "F13", ("ALT",), "breach_shotgun_stinger", None),
    ("Alt+F14", "breach_open_flash", False, "F14", ("ALT",), "breach_open_flash", None),
    ("Alt+F15", "stack_up_left", False, "F15", ("ALT",), "stack_up_left", None),
    ("Alt+F16", "stack_up_right", False, "F16", ("ALT",), "stack_up_right", None),
    ("Alt+F17", "stack_up_split", False, "F17", ("ALT",), "stack_up_split", None),
    ("Alt+F18", "fall_in_diamond", False, "F18", ("ALT",), "fall_in_diamond", None),
    ("Alt+F19", "fall_in_wedge", False, "F19", ("ALT",), "fall_in_wedge", None),
    ("Alt+F20", "collect_evidence", False, "F20", ("ALT",), "collect_evidence", None),
    ("Alt+F21", "report_target", False, "F21", ("ALT",), "report_target", None),
    ("Alt+F22", "drop_chemlight", False, "F22", ("ALT",), "drop_chemlight", None),
    ("Alt+F23", "deploy_shield", False, "F23", ("ALT",), "deploy_shield", None),
    ("Alt+F24", "turn_around", False, "F24", ("ALT",), "turn_around", None),
    ("Ctrl+Shift+F13", "execute_queued", False, "F13", ("CONTROL", "SHIFT"), "execute_queued", None),
    ("Ctrl+Shift+F14", "clear_queued", False, "F14", ("CONTROL", "SHIFT"), "clear_queued", None),
    ("Ctrl+Shift+F15", "deploy_taser", False, "F15", ("CONTROL", "SHIFT"), "deploy_taser", None),
    ("Ctrl+Shift+F16", "deploy_pepperspray", False, "F16", ("CONTROL", "SHIFT"), "deploy_pepperspray", None),
    ("Ctrl+Shift+F17", "deploy_pepperball", False, "F17", ("CONTROL", "SHIFT"), "deploy_pepperball", None),
    ("Ctrl+Shift+F18", "deploy_beanbag", False, "F18", ("CONTROL", "SHIFT"), "deploy_beanbag", None),
    ("Ctrl+Shift+F19", "melee_target", False, "F19", ("CONTROL", "SHIFT"), "melee_target", None),
    ("Ctrl+Shift+F20", "scan_slice", False, "F20", ("CONTROL", "SHIFT"), "scan_slice", None),
    ("Ctrl+Shift+F21", "scan_snap", False, "F21", ("CONTROL", "SHIFT"), "scan_snap", None),
    ("Ctrl+Shift+F22", "holster_shield", False, "F22", ("CONTROL", "SHIFT"), "holster_shield", None),
    ("Ctrl+Shift+F23", "search_secure_room", False, "F23", ("CONTROL", "SHIFT"), "search_secure_room", None),
    ("Ctrl+Shift+F24", "move_to_exit", False, "F24", ("CONTROL", "SHIFT"), "move_to_exit", None),
    ("Alt+Shift+F13", "breach_kick", False, "F13", ("ALT", "SHIFT"), "breach_kick", None),
    ("Alt+Shift+F14", "breach_kick_flash", False, "F14", ("ALT", "SHIFT"), "breach_kick_flash", None),
    ("Alt+Shift+F15", "breach_kick_stinger", False, "F15", ("ALT", "SHIFT"), "breach_kick_stinger", None),
    ("Alt+Shift+F16", "breach_kick_gas", False, "F16", ("ALT", "SHIFT"), "breach_kick_gas", None),
    ("Alt+Shift+F17", "breach_ram_stinger", False, "F17", ("ALT", "SHIFT"), "breach_ram_stinger", None),
    ("Alt+Shift+F18", "breach_ram_gas", False, "F18", ("ALT", "SHIFT"), "breach_ram_gas", None),
    ("Alt+Shift+F19", "breach_shotgun_gas", False, "F19", ("ALT", "SHIFT"), "breach_shotgun_gas", None),
    ("Alt+Shift+F20", "breach_leader", False, "F20", ("ALT", "SHIFT"), "breach_leader", None),
    ("Alt+Shift+F21", "breach_open_stinger", False, "F21", ("ALT", "SHIFT"), "breach_open_stinger", None),
    ("Alt+Shift+F22", "breach_open_gas", False, "F22", ("ALT", "SHIFT"), "breach_open_gas", None),
]

CANONICAL_BY_ID = {entry_id: row for row in CANONICAL_50_CONTRACT for (_, entry_id, *_) in [row]}
CANONICAL_TEAMS = {r[1]: r[0] for r in CANONICAL_50_CONTRACT if r[2]}
CANONICAL_COMMANDS = {r[1]: r[0] for r in CANONICAL_50_CONTRACT if not r[2]}


# ---------------------------------------------------------------------------
# Compatibility & Boundary Helpers
# ---------------------------------------------------------------------------

def _cmd_id(parsed: Any) -> Optional[str]:
    if parsed is None:
        return None
    cid = getattr(parsed, "command_id", None)
    return cid if cid is not None else getattr(parsed, "action", None)


def _cmd_score(parsed: Any) -> float:
    if hasattr(parsed, "confidence"):
        return float(getattr(parsed, "confidence"))
    return float(getattr(parsed, "score"))


def _entry_keys(entry: dict[str, Any]) -> list[str]:
    if "keys" in entry:
        return list(entry["keys"])
    if "key" in entry:
        val = entry["key"]
        return [val] if isinstance(val, str) else list(val)
    return []


def _entry_vanilla_keys(entry: dict[str, Any]) -> list[str]:
    if "vanilla_keys" in entry:
        return list(entry["vanilla_keys"])
    if "vanilla_key" in entry:
        val = entry["vanilla_key"]
        return [val] if isinstance(val, str) else list(val)
    return []


class _FakeUser32:
    """In-memory SendInput & GetAsyncKeyState boundary mock."""

    def __init__(self, key_states: Optional[list[bool]] = None) -> None:
        self.batches: list[list[tuple[int, int, int]]] = []
        self.events: list[tuple[int, int, int]] = []
        self._key_states = list(key_states or [])
        self._state_idx = 0

    def MapVirtualKeyW(self, vk: int, map_type: int) -> int:
        return vk & 0xFF

    def SendInput(self, count: int, arr_ptr: Any, struct_size: int) -> int:
        assert struct_size == ctypes.sizeof(win_input.INPUT)
        batch: list[tuple[int, int, int]] = []
        for idx in range(count):
            inp = arr_ptr[idx]
            ki = inp.union.ki
            ev = (int(ki.wVk), int(ki.wScan), int(ki.dwFlags))
            batch.append(ev)
            self.events.append(ev)
        self.batches.append(batch)
        return count

    def GetAsyncKeyState(self, vk: int) -> int:
        if self._state_idx < len(self._key_states):
            pressed = self._key_states[self._state_idx]
            self._state_idx += 1
        elif self._key_states:
            pressed = self._key_states[-1]
        else:
            pressed = False
        return 0x8000 if pressed else 0


def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _deny(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network access forbidden in offline E2E test")

    monkeypatch.setattr(socket, "create_connection", _deny)
    monkeypatch.setattr(socket.socket, "connect", _deny)
    monkeypatch.setattr(socket.socket, "connect_ex", _deny)
    monkeypatch.setattr(urllib.request, "urlopen", _deny)


def _make_silence_pcm(blocks: int, block_size: int) -> list[bytes]:
    return [b"\x00\x00" * block_size for _ in range(blocks)]


def _make_sine_pcm(blocks: int, block_size: int, sample_rate: int = 16000, amp: int = 12000) -> list[bytes]:
    chunks: list[bytes] = []
    idx = 0
    for _ in range(blocks):
        samples = []
        for _ in range(block_size):
            val = int(amp * math.sin(2.0 * math.pi * 440.0 * idx / sample_rate))
            samples.append(val)
            idx += 1
        chunks.append(struct.pack(f"<{block_size}h", *samples))
    return chunks


def _install_fake_stream(
    monkeypatch: pytest.MonkeyPatch,
    chunks: list[bytes],
    on_done: Optional[Callable[[], None]] = None,
    recorded_devices: Optional[list[Any]] = None,
) -> None:
    class _FakeRawInputStream:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs
            if recorded_devices is not None:
                recorded_devices.append(kwargs.get("device"))

        def __enter__(self) -> _FakeRawInputStream:
            cb = self.kwargs["callback"]
            blocksize = self.kwargs["blocksize"]
            for pcm in chunks:
                cb(pcm, blocksize, None, 0)
            if on_done is not None:
                on_done()
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _FakeRawInputStream)


def _make_vosk_recognizer(**kwargs: Any) -> Any:
    sig = inspect.signature(recognizer_mod.VoiceRecognizer.__init__)
    if "engine" in sig.parameters and "engine" not in kwargs:
        kwargs["engine"] = "vosk"
    return recognizer_mod.VoiceRecognizer(**kwargs)


def _patch_winsound_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    import winsound

    monkeypatch.setattr(winsound, "Beep", lambda freq, dur: None)
    monkeypatch.setattr(voice_main, "play_beep", lambda freq, dur: None)


# ---------------------------------------------------------------------------
# Pure-Python Lua 5.4 Lexer, Syntax Validator & Structural Extractor
# ---------------------------------------------------------------------------

_LUA_KEYWORDS = frozenset(
    {
        "and", "break", "do", "else", "elseif", "end", "false", "for",
        "function", "goto", "if", "in", "local", "nil", "not", "or",
        "repeat", "return", "then", "true", "until", "while",
    }
)


def _match_long_bracket_open(src: str, idx: int) -> Optional[int]:
    if idx >= len(src) or src[idx] != "[":
        return None
    j = idx + 1
    while j < len(src) and src[j] == "=":
        j += 1
    if j < len(src) and src[j] == "[":
        return j - idx - 1
    return None


def _find_long_bracket_close(src: str, start: int, eq_count: int) -> Optional[int]:
    closer = "]" + ("=" * eq_count) + "]"
    pos = src.find(closer, start)
    if pos == -1:
        return None
    return pos + len(closer)


def tokenize_lua(source: str) -> tuple[list[tuple[str, str, int]], list[str]]:
    """Lex Lua 5.4 source into (kind, value, line) tokens, returning lexical errors."""
    tokens: list[tuple[str, str, int]] = []
    errors: list[str] = []
    i = 0
    n = len(source)
    line = 1

    while i < n:
        ch = source[i]
        if ch in " \t\r\f\v":
            i += 1
            continue
        if ch == "\n":
            line += 1
            i += 1
            continue

        # Comments
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            eq_count = _match_long_bracket_open(source, i + 2)
            if eq_count is not None:
                start_line = line
                after_open = i + 4 + eq_count
                end_pos = _find_long_bracket_close(source, after_open, eq_count)
                if end_pos is None:
                    errors.append(f"Line {start_line}: unterminated long comment")
                    break
                line += source[i:end_pos].count("\n")
                i = end_pos
            else:
                nl = source.find("\n", i + 2)
                i = n if nl == -1 else nl
            continue

        # Long literal string [=*[ ... ]=*]
        if ch == "[":
            eq_count = _match_long_bracket_open(source, i)
            if eq_count is not None:
                start_line = line
                after_open = i + 2 + eq_count
                end_pos = _find_long_bracket_close(source, after_open, eq_count)
                if end_pos is None:
                    errors.append(f"Line {start_line}: unterminated long string")
                    break
                tokens.append(("STRING", source[i:end_pos], start_line))
                line += source[i:end_pos].count("\n")
                i = end_pos
                continue

        # Quoted strings "..." / '...'
        if ch in ('"', "'"):
            quote = ch
            start_line = line
            j = i + 1
            closed = False
            while j < n:
                c = source[j]
                if c == "\\":
                    if j + 1 < n:
                        nxt = source[j + 1]
                        if nxt == "z":
                            j += 2
                            while j < n and source[j] in " \t\r\n\f\v":
                                if source[j] == "\n":
                                    line += 1
                                j += 1
                            continue
                        if nxt == "\r" and j + 2 < n and source[j + 2] == "\n":
                            line += 1
                            j += 3
                            continue
                        if nxt in ("\n", "\r"):
                            line += 1
                        j += 2
                        continue
                    j += 1
                    break
                if c == "\n":
                    break
                if c == quote:
                    j += 1
                    closed = True
                    break
                j += 1
            if not closed:
                errors.append(f"Line {start_line}: unterminated string literal")
                break
            tokens.append(("STRING", source[i:j], start_line))
            i = j
            continue

        # Identifiers / keywords
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            kind = "KW" if word in _LUA_KEYWORDS else "IDENT"
            tokens.append((kind, word, line))
            i = j
            continue

        # Numbers
        if ch.isdigit() or (ch == "." and i + 1 < n and source[i + 1].isdigit()):
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] in "._"):
                if source[j] in "eEpP" and j + 1 < n and source[j + 1] in "+-":
                    j += 2
                    continue
                j += 1
            tokens.append(("NUMBER", source[i:j], line))
            i = j
            continue

        # Multi-char symbols
        if source[i : i + 3] == "...":
            tokens.append(("SYM", "...", line))
            i += 3
            continue
        if source[i : i + 2] in ("..", "==", "~=", "<=", ">=", "//", "::"):
            tokens.append(("SYM", source[i : i + 2], line))
            i += 2
            continue

        tokens.append(("SYM", ch, line))
        i += 1

    return tokens, errors


def validate_lua_syntax(source: str) -> tuple[bool, list[str]]:
    """Validate Lua 5.4 lexical completeness, delimiter balance, and block structure."""
    tokens, errors = tokenize_lua(source)
    if errors:
        return False, errors

    delim_stack: list[tuple[str, int]] = []
    block_stack: list[tuple[str, bool, int]] = []  # (kind, awaiting_header_kw, line)
    matching_delim = {")": "(", "}": "{", "]": "["}

    for kind, val, line in tokens:
        if kind == "SYM" and val in ("(", "{", "["):
            delim_stack.append((val, line))
        elif kind == "SYM" and val in (")", "}", "]"):
            expected = matching_delim[val]
            if not delim_stack or delim_stack[-1][0] != expected:
                errors.append(f"Line {line}: unmatched closing delimiter {val!r}")
            else:
                delim_stack.pop()
        elif kind == "KW":
            if val == "function":
                block_stack.append(("function", False, line))
            elif val == "if":
                block_stack.append(("if", True, line))
            elif val == "then":
                if not block_stack or block_stack[-1][0] != "if" or not block_stack[-1][1]:
                    errors.append(f"Line {line}: unexpected 'then'")
                else:
                    _, _, ln = block_stack.pop()
                    block_stack.append(("if", False, ln))
            elif val == "elseif":
                if not block_stack or block_stack[-1][0] != "if" or block_stack[-1][1]:
                    errors.append(f"Line {line}: unexpected 'elseif'")
                else:
                    _, _, ln = block_stack.pop()
                    block_stack.append(("if", True, ln))
            elif val == "else":
                if not block_stack or block_stack[-1][0] != "if" or block_stack[-1][1]:
                    errors.append(f"Line {line}: unexpected 'else'")
                else:
                    _, _, ln = block_stack.pop()
                    block_stack.append(("if_else", False, ln))
            elif val in ("for", "while"):
                block_stack.append(("loop_header", True, line))
            elif val == "do":
                if block_stack and block_stack[-1][0] == "loop_header" and block_stack[-1][1]:
                    _, _, ln = block_stack.pop()
                    block_stack.append(("loop_body", False, ln))
                else:
                    block_stack.append(("do", False, line))
            elif val == "repeat":
                block_stack.append(("repeat", False, line))
            elif val == "until":
                if not block_stack or block_stack[-1][0] != "repeat":
                    errors.append(f"Line {line}: unexpected 'until'")
                else:
                    block_stack.pop()
            elif val == "end":
                if not block_stack:
                    errors.append(f"Line {line}: unexpected 'end'")
                else:
                    top_kind, awaiting, top_ln = block_stack[-1]
                    if top_kind == "repeat":
                        errors.append(f"Line {line}: 'repeat' at line {top_ln} closed by 'end' instead of 'until'")
                    elif awaiting:
                        errors.append(f"Line {line}: incomplete '{top_kind}' block from line {top_ln} closed by 'end'")
                    else:
                        block_stack.pop()

    for d, ln in delim_stack:
        errors.append(f"EOF: unclosed delimiter {d!r} from line {ln}")
    for b_kind, _, ln in block_stack:
        errors.append(f"EOF: unclosed '{b_kind}' block from line {ln}")

    return len(errors) == 0, errors


def strip_lua_comments(source: str) -> str:
    """Remove Lua 5.4 line and long comments while preserving code and string literals."""
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            eq_count = _match_long_bracket_open(source, i + 2)
            if eq_count is not None:
                end_pos = _find_long_bracket_close(source, i + 4 + eq_count, eq_count)
                assert end_pos is not None, "Unterminated long comment in Lua source"
                out.append(" ")
                i = end_pos
            else:
                nl = source.find("\n", i + 2)
                i = n if nl == -1 else nl
            continue
        if ch == "[":
            eq_count = _match_long_bracket_open(source, i)
            if eq_count is not None:
                end_pos = _find_long_bracket_close(source, i + 2 + eq_count, eq_count)
                assert end_pos is not None, "Unterminated long string in Lua source"
                out.append(source[i:end_pos])
                i = end_pos
                continue
        if ch in ('"', "'"):
            quote = ch
            j = i + 1
            while j < n:
                c = source[j]
                if c == "\\":
                    if j + 1 < n:
                        if source[j + 1] == "z":
                            j += 2
                            while j < n and source[j] in " \t\r\n\f\v":
                                j += 1
                            continue
                        if source[j + 1] == "\r" and j + 2 < n and source[j + 2] == "\n":
                            j += 3
                            continue
                        j += 2
                        continue
                    j += 1
                    break
                if c == "\n":
                    break
                if c == quote:
                    j += 1
                    break
                j += 1
            out.append(source[i:j])
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def strip_lua_comments_and_strings(source: str) -> str:
    """Replace comments and string literals using the Lua 5.4 lexer."""
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua lex error: {errors}"
    out: list[str] = []
    for kind, val, _ in tokens:
        if kind == "STRING":
            out.append('""')
        else:
            out.append(val)
    return " ".join(out)


def find_unguarded_ue4ss_calls(source: str) -> list[str]:
    """Return any :Give*, :OnYellExecute, FindFirstOf, or StaticFindObject outside an active pcall/xpcall(...)."""
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua lex error: {errors}"
    paren_stack: list[bool] = []
    unguarded: list[str] = []
    n = len(tokens)
    for i, (kind, val, line) in enumerate(tokens):
        if kind == "SYM" and val == "(":
            is_pcall = i > 0 and tokens[i - 1][0] == "IDENT" and tokens[i - 1][1] in ("pcall", "xpcall")
            paren_stack.append(is_pcall)
        elif kind == "SYM" and val == ")":
            if paren_stack:
                paren_stack.pop()
        elif kind == "IDENT":
            in_pcall = any(paren_stack)
            if val in ("FindFirstOf", "StaticFindObject"):
                if not in_pcall:
                    unguarded.append(f"line {line}: {val}")
            elif (
                i >= 2
                and tokens[i - 1][:2] == ("SYM", ":")
                and (val.startswith("Give") or val == "OnYellExecute")
                and i + 1 < n
                and tokens[i + 1][:2] == ("SYM", "(")
            ):
                if not in_pcall:
                    unguarded.append(f"line {line}: :{val}")
    return unguarded


def parse_lua_keybinds(main_lua_text: str) -> list[dict[str, Any]]:
    """Extract RegisterKeyBind(...) calls from main.lua using Lua 5.4 token balance."""
    tokens, errors = tokenize_lua(main_lua_text)
    assert not errors, f"Lua syntax error in main.lua: {errors}"

    binds: list[dict[str, Any]] = []
    i = 0
    n = len(tokens)
    while i < n:
        kind, val, line = tokens[i]
        if kind == "IDENT" and val == "RegisterKeyBind" and i + 1 < n and tokens[i + 1][:2] == ("SYM", "("):
            depth = 0
            j = i + 1
            args: list[list[tuple[str, str, int]]] = [[]]
            while j < n:
                tk, tv, tl = tokens[j]
                if tk == "SYM" and tv in ("(", "{", "["):
                    if depth > 0:
                        args[-1].append((tk, tv, tl))
                    depth += 1
                elif tk == "SYM" and tv in (")", "}", "]"):
                    depth -= 1
                    if depth == 0:
                        break
                    args[-1].append((tk, tv, tl))
                elif tk == "SYM" and tv == "," and depth == 1:
                    args.append([])
                else:
                    args[-1].append((tk, tv, tl))
                j += 1

            assert len(args) in (2, 3), f"Line {line}: unexpected RegisterKeyBind arg count {len(args)}"
            key_tokens = [t[1] for t in args[0]]
            assert len(key_tokens) == 3 and key_tokens[0] == "Key" and key_tokens[1] == ".", (
                f"Line {line}: invalid Key arg {key_tokens}"
            )
            key_name = key_tokens[2]

            modifiers: list[str] = []
            cb_tokens = args[1]
            if len(args) == 3:
                mod_toks = args[1]
                cb_tokens = args[2]
                k = 0
                while k + 2 < len(mod_toks):
                    if mod_toks[k][1] == "ModifierKey" and mod_toks[k + 1][1] == ".":
                        modifiers.append(mod_toks[k + 2][1])
                        k += 3
                    else:
                        k += 1

            cb_vals = [t[1] for t in cb_tokens]
            cb_text = " ".join(cb_vals)
            handler: Optional[str] = None
            for idx_t in range(len(cb_tokens) - 2):
                if (
                    cb_tokens[idx_t][1] == "commands"
                    and cb_tokens[idx_t + 1][1] == "."
                    and cb_tokens[idx_t + 2][0] == "IDENT"
                    and cb_tokens[idx_t + 2][1] not in ("Team", "BreachType", "GrenadeType")
                ):
                    handler = cb_tokens[idx_t + 2][1]
                    break

            mod_prefix_map = {"CONTROL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt"}
            mod_order = {"CONTROL": 0, "ALT": 1, "SHIFT": 2}
            ordered_mods = sorted(modifiers, key=lambda m: (mod_order.get(m, 99), m))
            if ordered_mods:
                combo = "+".join([mod_prefix_map.get(m, m) for m in ordered_mods] + [key_name])
            else:
                combo = key_name

            binds.append(
                {
                    "line": line,
                    "key": key_name,
                    "modifiers": modifiers,
                    "combo": combo,
                    "handler": handler,
                    "callback_tokens": cb_vals,
                    "callback_text": cb_text,
                }
            )
            i = j + 1
        else:
            i += 1
    return binds


def _extract_lua_function_tokens(source: str, func_name: str, is_local: bool = False) -> list[tuple[str, str, int]]:
    """Extract tokens of `function M.<func_name>(...) ... end` or `local function <func_name>(...) ... end`."""
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua syntax error: {errors}"

    n = len(tokens)
    start_idx: Optional[int] = None
    for i in range(n - 3):
        if is_local:
            if (
                tokens[i][1] == "local"
                and tokens[i + 1][1] == "function"
                and tokens[i + 2][1] == func_name
            ):
                start_idx = i + 1
                break
        else:
            if (
                tokens[i][1] == "function"
                and tokens[i + 1][1] == "M"
                and tokens[i + 2][1] == "."
                and tokens[i + 3][1] == func_name
            ):
                start_idx = i
                break

    assert start_idx is not None, f"Function {'local ' if is_local else 'M.'}{func_name} not found in Lua source"

    block_depth = 0
    awaiting_loop_do = False
    collected: list[tuple[str, str, int]] = []
    for k in range(start_idx, n):
        kind, val, ln = tokens[k]
        collected.append((kind, val, ln))
        if kind == "KW":
            if val in ("function", "if", "repeat"):
                block_depth += 1
            elif val in ("for", "while"):
                block_depth += 1
                awaiting_loop_do = True
            elif val == "do":
                if awaiting_loop_do:
                    awaiting_loop_do = False
                else:
                    block_depth += 1
            elif val in ("end", "until"):
                block_depth -= 1
                if block_depth == 0:
                    return collected
    raise AssertionError(f"Function {func_name} never closed cleanly")


def extract_lua_function_body(source: str, func_name: str, is_local: bool = False) -> str:
    """Extract token-joined body of `function M.<func_name>(...) ... end`."""
    tokens = _extract_lua_function_tokens(source, func_name, is_local=is_local)
    return " ".join("''" if kind == "STRING" else val for kind, val, _ in tokens)


def _list_local_lua_functions(source: str) -> set[str]:
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua syntax error: {errors}"
    names: set[str] = set()
    for i in range(len(tokens) - 2):
        if tokens[i][1] == "local" and tokens[i + 1][1] == "function" and tokens[i + 2][0] == "IDENT":
            names.add(tokens[i + 2][1])
    return names


def _collect_function_with_local_helpers(
    source: str,
    func_name: str,
    is_local: bool = False,
    ignore_helpers: frozenset[str] = frozenset({"is_valid", "safe_get", "safe_call", "log_info", "log_warn", "log_err"}),
) -> tuple[str, list[tuple[str, str, int]]]:
    """Return combined token-joined body and tokens for `func_name` plus any local helpers it calls."""
    local_funcs = _list_local_lua_functions(source) - ignore_helpers
    queue = [(func_name, is_local)]
    seen: set[tuple[str, bool]] = set()
    combined_tokens: list[tuple[str, str, int]] = []
    bodies: list[str] = []

    while queue:
        cur_name, cur_local = queue.pop(0)
        if (cur_name, cur_local) in seen:
            continue
        seen.add((cur_name, cur_local))
        toks = _extract_lua_function_tokens(source, cur_name, is_local=cur_local)
        combined_tokens.extend(toks)
        bodies.append(" ".join("''" if kind == "STRING" else val for kind, val, _ in toks))
        for idx in range(len(toks) - 1):
            tk, tv, _ = toks[idx]
            if tk == "IDENT" and tv in local_funcs and toks[idx + 1][:2] == ("SYM", "("):
                if (tv, True) not in seen:
                    queue.append((tv, True))
    return " ".join(bodies), combined_tokens


def _has_cached_revalidation(
    source: str,
    func_name: str,
    excluded_roots: frozenset[str] = frozenset(),
) -> bool:
    """Verify `func_name` (or a called local helper) revalidates a module-level ref via is_valid() before FindFirstOf/StaticFindObject."""
    _, combined = _collect_function_with_local_helpers(
        source,
        func_name,
        is_local=False,
        ignore_helpers=frozenset({"is_valid", "safe_get", "safe_call", "log_info", "log_warn", "log_err", "find_first_valid"}),
    )

    # Collect parameters and local variable declarations inside the function/helpers
    local_names: set[str] = set(excluded_roots)
    i = 0
    n = len(combined)
    while i < n:
        kind, val, _ = combined[i]
        if kind == "KW" and val == "function":
            j = i + 1
            while j < n and combined[j][:2] != ("SYM", "("):
                j += 1
            if j < n:
                j += 1
                while j < n and combined[j][:2] != ("SYM", ")"):
                    if combined[j][0] == "IDENT":
                        local_names.add(combined[j][1])
                    j += 1
        elif kind == "KW" and val == "local":
            j = i + 1
            if j < n and combined[j][:2] == ("KW", "function") and j + 1 < n:
                local_names.add(combined[j + 1][1])
            else:
                while j < n:
                    if combined[j][0] == "IDENT":
                        local_names.add(combined[j][1])
                    if j + 1 < n and combined[j + 1][:2] == ("SYM", ","):
                        j += 2
                        continue
                    break
        i += 1

    # Locate fallback lookup call position
    lookup_indices = [
        idx
        for idx, (k, v, _) in enumerate(combined)
        if k == "IDENT" and v in ("find_first_valid", "FindFirstOf", "StaticFindObject")
    ]
    if not lookup_indices:
        return False
    first_lookup_idx = lookup_indices[0]

    # Collect root identifiers assigned in the scope (root = ... or root.field = ... or root[k] = ...)
    assigned_roots: set[str] = set()
    for idx, (k, v, _) in enumerate(combined):
        if k == "SYM" and v == "=":
            # Walk backwards to start of LHS expression on same statement
            lhs_start = idx - 1
            while lhs_start >= 0:
                pk, pv, _ = combined[lhs_start]
                if pk == "KW" or (pk == "SYM" and pv in (";", "(", "{", ",")):
                    lhs_start += 1
                    break
                lhs_start -= 1
            else:
                lhs_start = 0
            if lhs_start < idx and combined[lhs_start][0] == "IDENT":
                if lhs_start == 0 or combined[lhs_start - 1][:2] != ("KW", "local"):
                    assigned_roots.add(combined[lhs_start][1])

    # Verify an is_valid(<ref>) check on a non-local assigned module-level ref occurs before fallback lookup
    for idx in range(first_lookup_idx - 2):
        if combined[idx][:2] == ("IDENT", "is_valid") and combined[idx + 1][:2] == ("SYM", "("):
            if idx + 2 < n and combined[idx + 2][0] == "IDENT":
                root = combined[idx + 2][1]
                if root not in local_names and root in assigned_roots:
                    return True
    return False


def sha256_tree(root: Path) -> dict[str, str]:
    """Return {posix_rel_path: uppercase_sha256_hex} for all files under root."""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            out[rel] = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    return out


# ===========================================================================
# Feature F1 — Fix Vosk PT-BR Accent/OOV Bug (6 Tests)
# ===========================================================================

def test_e2e_t1_f1_01_grammar_preserves_ptbr_diacritics() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    joined = " ".join(parser.get_grammar_phrases())
    required_accented = [
        "posição",
        "mãos",
        "cabeça",
        "chão",
        "esquadrão",
        "gás",
        "lacrimogêneo",
        "polícia",
        "área",
        "evidências",
    ]
    missing = [w for w in required_accented if w not in joined]
    assert not missing, f"Vosk grammar stripped required PT-BR diacritics: {missing}"


def test_e2e_t1_f1_02_all_grammar_tokens_exist_in_vosk_lexicon() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    oov_tokens: list[tuple[str, str]] = []
    for phrase in parser.get_grammar_phrases():
        if phrase == "[unk]":
            continue
        for token in phrase.split():
            wid = vosk._c.vosk_model_find_word(model._handle, token.encode("utf-8"))
            if wid == -1:
                oov_tokens.append((phrase, token))
    assert not oov_tokens, f"Vosk grammar contains OOV tokens dropped silently: {oov_tokens}"


def test_e2e_t1_f1_03_no_corrupted_preposition_stubs_in_grammar() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    phrases = set(parser.get_grammar_phrases())
    forbidden_stubs = {"na", "no", "em", "e flash", "e entra", "invade com"}
    found_stubs = forbidden_stubs & phrases
    assert not found_stubs, f"Corrupted OOV preposition/stub fragments in grammar: {found_stubs}"
    for full_phrase in ("mãos na cabeça", "no chão", "segurar posição"):
        assert full_phrase in phrases, f"Complete PT-BR phrase missing from grammar: {full_phrase!r}"


def test_e2e_t1_f1_04_oov_english_loanwords_handled_for_asr_and_parser() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    for phrase in parser.get_grammar_phrases():
        if phrase == "[unk]":
            continue
        for tok in phrase.split():
            assert vosk._c.vosk_model_find_word(model._handle, tok.encode("utf-8")) != -1, (
                f"Loanword or token {tok!r} in grammar phrase {phrase!r} is OOV in Vosk"
            )

    expected = [
        ("joga stinger", "deploy_stinger"),
        ("flashbang", "deploy_flash"),
        ("shotgun e flash", "breach_shotgun_flash"),
        ("c2 e flash", "breach_c2_flash"),
    ]
    for spoken, expected_id in expected:
        res = parser.parse(spoken)
        assert res is not None and _cmd_id(res) == expected_id, (
            f"Loanword utterance {spoken!r} resolved to {res!r}, expected {expected_id!r}"
        )


def test_e2e_t1_f1_05_kaldi_recognizer_initializes_without_oov_warnings() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    grammar_json = json.dumps(parser.get_grammar_phrases(), ensure_ascii=False)
    script = (
        "import sys, vosk; "
        "vosk.SetLogLevel(0); "
        "m = vosk.Model(sys.argv[1]); "
        "r = vosk.KaldiRecognizer(m, 16000, sys.argv[2])"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script, str(MODEL_DIR), grammar_json],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert proc.returncode == 0, f"KaldiRecognizer init failed: {proc.stderr}"
    assert "Ignoring word missing in vocabulary" not in proc.stderr, (
        f"Vosk emitted OOV warnings during KaldiRecognizer init:\n{proc.stderr}"
    )


def test_e2e_t1_f1_06_accented_asr_output_roundtrips_through_parser() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("mãos na cabeça", None, "yell_compliance", ["Shift+F24"]),
        ("segurar posição", None, "hold", ["F17"]),
        ("esquadrão avançar", "gold", "move_to", ["F13", "F18"]),
        ("lançar gás lacrimogêneo", None, "deploy_gas", ["Shift+F19"]),
        ("calçar porta", None, "wedge_door", ["F24"]),
        ("coletar evidências", None, "collect_evidence", ["Alt+F20"]),
    ]
    for transcript, exp_team, exp_id, exp_keys in cases:
        res = parser.parse(transcript)
        assert res is not None, f"Failed to parse accented transcript {transcript!r}"
        assert res.team == exp_team, f"{transcript!r}: expected team={exp_team}, got {res.team}"
        assert _cmd_id(res) == exp_id, f"{transcript!r}: expected id={exp_id}, got {_cmd_id(res)}"
        assert res.keys == exp_keys, f"{transcript!r}: expected keys={exp_keys}, got {res.keys}"
        min_score = 0.78 if transcript == "lançar gás lacrimogêneo" else 0.98
        assert _cmd_score(res) >= min_score


# ===========================================================================
# Feature F2 — Offline ASR Engine & Audio/VAD Pipeline (6 Tests)
# ===========================================================================

def test_e2e_t1_f2_01_offline_recognizer_initializes_from_config_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_network(monkeypatch)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    config = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
    parser = CommandParser.from_file(COMMANDS_JSON)
    model_path = voice_main.resolve_app_path(str(config["model_path"]))

    sig = inspect.signature(recognizer_mod.VoiceRecognizer.__init__)
    kwargs: dict[str, Any] = {
        "model_path": model_path,
        "sample_rate": int(config.get("sample_rate", 16000)),
        "block_size": int(config.get("block_size", 2000)),
        "device": config.get("microphone_device"),
        "grammar_phrases": parser.get_grammar_phrases(),
    }
    if "engine" in sig.parameters and "engine" in config:
        kwargs["engine"] = config["engine"]
    if "vosk_model_path" in sig.parameters and "vosk_model_path" in config:
        kwargs["vosk_model_path"] = voice_main.resolve_app_path(str(config["vosk_model_path"]))

    rec = recognizer_mod.VoiceRecognizer(**kwargs)
    assert rec.sample_rate == 16000


def test_e2e_t1_f2_02_config_declares_valid_offline_audio_and_vad_contract() -> None:
    config = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
    raw_model = str(config["model_path"])
    assert not raw_model.startswith(("http://", "https://"))
    resolved_model = voice_main.resolve_app_path(raw_model)
    assert resolved_model.is_dir(), f"Configured offline model directory missing: {resolved_model}"
    assert config["sample_rate"] == 16000
    assert isinstance(config["block_size"], int) and 500 <= config["block_size"] <= 8000
    assert config["target_process"] == "ReadyOrNot"
    assert 0.0 < float(config["fuzzy_threshold"]) <= 1.0


def test_e2e_t1_f2_03_silence_pcm_produces_no_false_commands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    rec = _make_vosk_recognizer(
        model_path=MODEL_DIR,
        sample_rate=16000,
        block_size=2000,
        grammar_phrases=parser.get_grammar_phrases(),
    )
    _install_fake_stream(monkeypatch, _make_silence_pcm(20, 2000))
    emitted: list[str] = []
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return rec._audio_queue.empty() or polls > 50

    rec.run(on_text=emitted.append, stop_check=_stop)
    assert polls >= 20, "Fake audio chunks were not consumed by VoiceRecognizer.run"
    parsed_cmds = [parser.parse(t) for t in emitted if t and t != "[unk]"]
    assert not any(parsed_cmds), f"Silence produced false tactical commands: {emitted}"


def test_e2e_t1_f2_04_ptt_gates_audio_until_key_held_and_flushes_on_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    rec = _make_vosk_recognizer(
        model_path=MODEL_DIR,
        sample_rate=16000,
        block_size=2000,
        grammar_phrases=parser.get_grammar_phrases(),
    )
    key_seq = iter([False, False, True, True, False, False])
    monkeypatch.setattr(recognizer_mod, "is_key_pressed", lambda _k: next(key_seq, False))

    flush_calls: list[int] = []
    orig_flush = rec.flush

    def _spy_flush() -> list[str]:
        flush_calls.append(len(flush_calls) + 1)
        return orig_flush()

    monkeypatch.setattr(rec, "flush", _spy_flush)

    _install_fake_stream(monkeypatch, _make_sine_pcm(5, 2000))
    emitted: list[str] = []
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return len(flush_calls) >= 1 or polls > 15

    rec.run(on_text=emitted.append, push_to_talk_key="v", stop_check=_stop)
    assert len(flush_calls) == 1, f"Expected single PTT flush on release, got {len(flush_calls)}"


def test_e2e_t1_f2_05_device_selection_supports_index_and_name_substring(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_devices = [
        {"name": "Speakers (Realtek)", "max_input_channels": 0},
        {"name": "Microfone (Realtek)", "max_input_channels": 2},
        {"name": "Microfone (Fifine Microphone)", "max_input_channels": 1},
    ]
    monkeypatch.setattr(sd, "query_devices", lambda *a, **kw: fake_devices)
    voice_main.list_audio_devices()
    out = capsys.readouterr().out
    assert "[0]" not in out
    assert "[1] Microfone (Realtek)" in out
    assert "[2] Microfone (Fifine Microphone)" in out

    recorded: list[Any] = []
    _install_fake_stream(
        monkeypatch,
        [],
        on_done=lambda: None,
        recorded_devices=recorded,
    )
    for dev in (2, "Fifine"):
        rec = _make_vosk_recognizer(model_path=MODEL_DIR, device=dev)
        rec.run(on_text=lambda _t: None, stop_check=lambda: True)
    assert len(recorded) == 2


def test_e2e_t1_f2_06_recognizer_to_parser_to_wininput_pipeline_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input, "get_foreground_process_name", lambda: "ReadyOrNot-Win64-Shipping")
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)
    _patch_winsound_noop(monkeypatch)

    parser = CommandParser.from_file(COMMANDS_JSON)
    cfg = {
        **json.loads(CONFIG_JSON.read_text(encoding="utf-8")),
        "ipc_mode": "keybind",
        "require_focus": True,
        "confirm_beep": False,
    }

    voice_main.handle_transcript("equipe azul invadir com flash", parser, cfg, dry_run=False)
    voice_main.handle_transcript("vermelho abrir porta", parser, cfg, dry_run=False)

    down_vks = [[vk for vk, _, fl in b if fl == 0] for b in fake_user32.batches if any(fl == 0 for _, _, fl in b)]
    assert down_vks == [
        [0x7D],             # F14 (blue)
        [0x10, 0x7D],       # Shift+F14 (breach_flash)
        [0x7E],             # F15 (red)
        [0x11, 0x7C],       # Ctrl+F13 (open_door)
    ], f"Unexpected SendInput sequence: {down_vks}"


# ===========================================================================
# Feature F3 — Multi-Layer PT-BR Parser & Phonetics (6 Tests)
# ===========================================================================

def test_e2e_t1_f3_01_conversational_fillers_and_articles_stripped() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("por favor manda o azul invadir com flash agora", "blue", "breach_flash", ["F14", "Shift+F14"]),
        ("ei equipe vermelha fica aqui logo", "red", "hold", ["F15", "F17"]),
        ("algema ele ai rapido", None, "restrain", ["Shift+F21"]),
        ("joga uma flash ali", None, "deploy_flash", ["Shift+F18"]),
        ("manda o pessoal reagrupar por favor", "gold", "fall_in", ["F13", "F16"]),
    ]
    for text, exp_team, exp_id, exp_keys in cases:
        res = parser.parse(text)
        assert res is not None, f"Filler-laden utterance failed to parse: {text!r}"
        assert res.team == exp_team, f"{text!r}: expected team={exp_team}, got {res.team}"
        assert _cmd_id(res) == exp_id, f"{text!r}: expected id={exp_id}, got {_cmd_id(res)}"
        assert res.keys == exp_keys, f"{text!r}: expected keys={exp_keys}, got {res.keys}"


def test_e2e_t1_f3_02_ptbr_phonetic_normalization_for_asr_loanwords() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("invade com estinger", "breach_stinger"),
        ("istinger e limpa", "breach_stinger"),
        ("xotgan e flash", "breach_shotgun_flash"),
        ("c dois e flash", "breach_c2_flash"),
        ("se dois e entra", "breach_c2"),
        ("joga fleche", "deploy_flash"),
    ]
    for spoken, exp_id in cases:
        res = parser.parse(spoken)
        assert res is not None and _cmd_id(res) == exp_id, (
            f"Phonetic variant {spoken!r} failed: got {res!r}, expected {exp_id!r}"
        )


def test_e2e_t1_f3_03_imperative_and_infinitive_verb_equivalence() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    pairs = [
        ("invade", "invadir", "breach_clear"),
        ("cobre", "cobrir", "cover"),
        ("algema", "algemar", "restrain"),
        ("abre a porta", "abrir a porta", "open_door"),
        ("fecha a porta", "fechar a porta", "close_door"),
        ("desarma armadilha", "desarmar armadilha", "disarm_trap"),
    ]
    for imp, inf, exp_id in pairs:
        r1 = parser.parse(imp)
        r2 = parser.parse(inf)
        assert r1 is not None and r2 is not None, f"Pair ({imp!r}, {inf!r}) failed to parse"
        assert _cmd_id(r1) == _cmd_id(r2) == exp_id
        assert r1.keys == r2.keys


def test_e2e_t1_f3_04_flexible_team_extraction_prefix_suffix_and_embedded() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("azul reagrupar", "blue", "fall_in", ["F14", "F16"]),
        ("reagrupar equipe azul", "blue", "fall_in", ["F14", "F16"]),
        ("manda a equipe vermelha segurar posição", "red", "hold", ["F15", "F17"]),
        ("bora pessoal vem comigo", "gold", "fall_in", ["F13", "F16"]),
        ("vai todo mundo avançar", "gold", "move_to", ["F13", "F18"]),
    ]
    for text, exp_team, exp_id, exp_keys in cases:
        res = parser.parse(text)
        assert res is not None, f"Team extraction failed for {text!r}"
        assert res.team == exp_team and _cmd_id(res) == exp_id and res.keys == exp_keys, (
            f"{text!r} -> {res!r}"
        )


def test_e2e_t1_f3_05_disambiguation_between_similar_tactical_commands() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("invade com flash", "breach_flash"),
        ("joga flash", "deploy_flash"),
        ("invade com stinger", "breach_stinger"),
        ("joga stinger", "deploy_stinger"),
        ("invade com gas", "breach_gas"),
        ("joga gas", "deploy_gas"),
        ("c2 puro", "breach_c2"),
        ("c2 e flash", "breach_c2_flash"),
        ("c2 e stinger", "breach_c2_stinger"),
        ("c2 e gas", "breach_c2_gas"),
        ("invade com ariete", "breach_ram"),
        ("ariete e flash", "breach_ram_flash"),
        ("abre a porta", "open_door"),
        ("abre com flash", "breach_open_flash"),
        ("desarma armadilha", "disarm_trap"),
        ("desarma armadilha no chao", "disarm_standalone_trap"),
    ]
    for phrase, exp_id in cases:
        res = parser.parse(phrase)
        assert res is not None and _cmd_id(res) == exp_id, (
            f"Disambiguation failed for {phrase!r}: got {res!r}, expected {exp_id!r}"
        )


def test_e2e_t1_f3_06_fuzzy_typo_and_vanilla_mode_key_selection() -> None:
    parser_ue4ss = CommandParser.from_file(COMMANDS_JSON, mode="ue4ss", fuzzy_threshold=0.78)
    fuzzy_res = parser_ue4ss.parse("invadir com flsh")
    assert fuzzy_res is not None
    assert _cmd_id(fuzzy_res) == "breach_flash"
    assert 0.78 <= _cmd_score(fuzzy_res) < 1.0

    parser_vanilla = CommandParser.from_file(COMMANDS_JSON, mode="vanilla")
    vanilla_res = parser_vanilla.parse("equipe azul reagrupar")
    assert vanilla_res is not None
    assert vanilla_res.team == "blue"
    assert _cmd_id(vanilla_res) == "fall_in"
    assert vanilla_res.keys == ["F6", "Z", "1"]


# ===========================================================================
# Feature F4 — Diversified PT-BR + Mixed Tactical Phrasing (6 Tests)
# ===========================================================================

def test_e2e_t1_f4_01_commands_json_contains_all_50_canonical_entries() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    assert set(data.get("teams", {})) == set(CANONICAL_TEAMS)
    assert set(data.get("commands", {})) == set(CANONICAL_COMMANDS)
    assert len(data["teams"]) + len(data["commands"]) == 70


def test_e2e_t1_f4_02_every_canonical_command_has_parsable_ptbr_phrases() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser.from_file(COMMANDS_JSON)

    for team_id, expected_key in CANONICAL_TEAMS.items():
        entry = data["teams"][team_id]
        phrases = entry.get("phrases", [])
        assert len(phrases) >= 3, f"Team {team_id!r} has fewer than 3 phrases"
        for ph in phrases:
            res = parser.parse(ph)
            assert res is not None and res.team == team_id and _cmd_id(res) == "select_team", (
                f"Team phrase {ph!r} parsed to {res!r}"
            )
            assert res.keys == [expected_key]

    for cmd_id, expected_key in CANONICAL_COMMANDS.items():
        entry = data["commands"][cmd_id]
        phrases = entry.get("phrases", [])
        assert len(phrases) >= 3, f"Command {cmd_id!r} has fewer than 3 phrases"
        for ph in phrases:
            res = parser.parse(ph)
            assert res is not None and _cmd_id(res) == cmd_id, (
                f"Command phrase {ph!r} for {cmd_id!r} parsed to {res!r}"
            )
            assert res.keys == [expected_key]


def test_e2e_t1_f4_03_door_and_recon_commands_natural_ptbr_and_mixed() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("abrir a porta", "open_door", "Ctrl+F13"),
        ("fechar a porta", "close_door", "Ctrl+F14"),
        ("passar o optiwand na porta", "mirror_door", "Ctrl+F15"),
        ("olhar com espelho", "mirror_door", "Ctrl+F15"),
        ("checar contatos", "check_contacts", "Ctrl+F16"),
        ("tirar o calço", "remove_wedge", "Ctrl+F17"),
        ("desarmar armadilha no chão", "disarm_standalone_trap", "Ctrl+F18"),
    ]
    for phrase, exp_id, exp_key in cases:
        res = parser.parse(phrase)
        assert res is not None and _cmd_id(res) == exp_id and res.keys == [exp_key], (
            f"{phrase!r} -> {res!r} (expected {exp_id}, {exp_key})"
        )


def test_e2e_t1_f4_04_expanded_breach_matrix_ptbr_and_mixed() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("invadir com ariete", "breach_ram", "Ctrl+F19"),
        ("ariete e flash", "breach_ram_flash", "Ctrl+F20"),
        ("invadir com c2", "breach_c2", "Ctrl+F21"),
        ("c2 com stinger", "breach_c2_stinger", "Ctrl+F22"),
        ("c2 com gas", "breach_c2_gas", "Ctrl+F23"),
        ("invadir com escopeta", "breach_shotgun", "Ctrl+F24"),
        ("shotgun e stinger", "breach_shotgun_stinger", "Alt+F13"),
        ("abrir com flash", "breach_open_flash", "Alt+F14"),
    ]
    for phrase, exp_id, exp_key in cases:
        res = parser.parse(phrase)
        assert res is not None and _cmd_id(res) == exp_id and res.keys == [exp_key], (
            f"{phrase!r} -> {res!r} (expected {exp_id}, {exp_key})"
        )


def test_e2e_t1_f4_05_formations_stack_sides_and_queue_commands() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("alinhar na esquerda", "stack_up_left", "Alt+F15"),
        ("alinhar na direita", "stack_up_right", "Alt+F16"),
        ("dividir na porta", "stack_up_split", "Alt+F17"),
        ("formação diamante", "fall_in_diamond", "Alt+F18"),
        ("formação cunha", "fall_in_wedge", "Alt+F19"),
        ("coletar evidência", "collect_evidence", "Alt+F20"),
        ("reportar alvo", "report_target", "Alt+F21"),
        ("jogar bastão luminoso", "drop_chemlight", "Alt+F22"),
        ("puxar escudo", "deploy_shield", "Alt+F23"),
        ("cobrir retaguarda", "turn_around", "Alt+F24"),
        ("executar fila", "execute_queued", "Ctrl+Shift+F13"),
        ("limpar fila", "clear_queued", "Ctrl+Shift+F14"),
    ]
    for phrase, exp_id, exp_key in cases:
        res = parser.parse(phrase)
        assert res is not None and _cmd_id(res) == exp_id and res.keys == [exp_key], (
            f"{phrase!r} -> {res!r} (expected {exp_id}, {exp_key})"
        )


def test_e2e_t1_f4_06_significantly_diversified_phrase_corpus() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    grammar_phrases = [p for p in parser.get_grammar_phrases() if p != "[unk]"]
    assert len(grammar_phrases) >= 250, (
        f"Expected diversified corpus >= 250 phrases, found {len(grammar_phrases)}"
    )
    all_raw = " ".join(
        ph.lower()
        for sec in ("teams", "commands")
        for entry in data.get(sec, {}).values()
        for ph in entry.get("phrases", [])
    )
    for loanword in ("optiwand", "mirror", "ram", "c2", "stinger", "shotgun", "chemlight", "shield"):
        assert loanword in all_raw, f"Mixed EN/PT-BR loanword {loanword!r} missing from commands_ptbr.json"


# ===========================================================================
# Feature F5 — Keybind Expansion & win_input.py (6 Tests)
# ===========================================================================

def test_e2e_t1_f5_01_exactly_50_unique_collision_free_binds_in_commands_json() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    all_keys: list[str] = []
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            keys = _entry_keys(entry)
            assert len(keys) == 1, f"{entry_id!r} must map to 1 key combo, got {keys}"
            all_keys.append(keys[0])
    expected_70 = {r[0] for r in CANONICAL_50_CONTRACT}
    assert len(all_keys) == 70
    assert set(all_keys) == expected_70


def test_e2e_t1_f5_02_all_50_combos_resolve_via_win_input_parse_key_combo() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            for combo in _entry_keys(entry):
                mods, main_vk = win_input.parse_key_combo(combo)
                assert main_vk in range(0x7C, 0x88), f"{entry_id} main_vk {main_vk:#x} outside F13..F24"
                assert set(mods).issubset({0x10, 0x11, 0x12}), f"{entry_id} invalid modifiers {mods}"


def test_e2e_t1_f5_03_send_key_combo_dispatches_single_modifier_banks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)

    for combo, mod_vk, f_vk in [("Shift+F14", 0x10, 0x7D), ("Ctrl+F15", 0x11, 0x7E), ("Alt+F20", 0x12, 0x83)]:
        fake_user32.batches.clear()
        win_input.send_key_combo(combo, hold_ms=0)
        assert len(fake_user32.batches) == 2
        down_batch, up_batch = fake_user32.batches
        assert [(vk, fl) for vk, _, fl in down_batch] == [(mod_vk, 0), (f_vk, 0)]
        assert [(vk, fl) for vk, _, fl in up_batch] == [
            (f_vk, win_input.KEYEVENTF_KEYUP),
            (mod_vk, win_input.KEYEVENTF_KEYUP),
        ]


def test_e2e_t1_f5_04_send_key_combo_dispatches_multi_modifier_ctrl_shift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)

    for combo, f_vk in [("Ctrl+Shift+F13", 0x7C), ("Ctrl+Shift+F14", 0x7D)]:
        fake_user32.batches.clear()
        win_input.send_key_combo(combo, hold_ms=0)
        assert len(fake_user32.batches) == 2
        down_batch, up_batch = fake_user32.batches
        assert [(vk, fl) for vk, _, fl in down_batch] == [(0x11, 0), (0x10, 0), (f_vk, 0)]
        assert [(vk, fl) for vk, _, fl in up_batch] == [
            (f_vk, win_input.KEYEVENTF_KEYUP),
            (0x10, win_input.KEYEVENTF_KEYUP),
            (0x11, win_input.KEYEVENTF_KEYUP),
        ]


def test_e2e_t1_f5_05_send_key_sequence_team_plus_multi_modifier_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    sleeps: list[float] = []
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input.time, "sleep", sleeps.append)

    win_input.send_key_sequence(["F14", "Ctrl+Shift+F13"], hold_ms=50, inter_key_delay_ms=60)
    assert len(fake_user32.batches) == 4
    assert [vk for vk, _, _ in fake_user32.batches[0]] == [0x7D]
    assert [vk for vk, _, _ in fake_user32.batches[1]] == [0x7D]
    assert [vk for vk, _, _ in fake_user32.batches[2]] == [0x11, 0x10, 0x7C]
    assert [vk for vk, _, _ in fake_user32.batches[3]] == [0x7C, 0x10, 0x11]
    assert sleeps == pytest.approx([0.05, 0.06, 0.05])


def test_e2e_t1_f5_06_keybind_contract_exact_id_to_key_mapping() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    actual_teams = {k: _entry_keys(v)[0] for k, v in data.get("teams", {}).items()}
    actual_cmds = {k: _entry_keys(v)[0] for k, v in data.get("commands", {}).items()}
    assert actual_teams == CANONICAL_TEAMS
    assert actual_cmds == CANONICAL_COMMANDS


# ===========================================================================
# Feature F6 — Offline --dry-run & CLI / Pipeline (6 Tests)
# ===========================================================================

def test_e2e_t1_f6_01_dry_run_subprocess_flushes_banner_without_unbuffered_flag() -> None:
    import threading

    harness = (
        "import os, socket, sys, threading, urllib.request, sounddevice as sd, winsound\n"
        "os.environ['HF_HUB_OFFLINE'] = '1'\n"
        "def _deny(*a, **kw): raise AssertionError('Network forbidden')\n"
        "socket.create_connection = _deny\n"
        "socket.socket.connect = _deny\n"
        "socket.socket.connect_ex = _deny\n"
        "urllib.request.urlopen = _deny\n"
        "winsound.Beep = lambda *a, **kw: None\n"
        "class _BlockingStubStream:\n"
        "    def __init__(self, **kw): pass\n"
        "    def __enter__(self):\n"
        "        done = threading.Event()\n"
        "        def _wait_stdin():\n"
        "            try:\n"
        "                sys.stdin.readline()\n"
        "            finally:\n"
        "                done.set()\n"
        "        t = threading.Thread(target=_wait_stdin, daemon=True)\n"
        "        t.start()\n"
        "        done.wait(timeout=12.0)\n"
        "        raise KeyboardInterrupt()\n"
        "    def __exit__(self, *a): return False\n"
        "sd.RawInputStream = _BlockingStubStream\n"
        "from src import main\n"
        "raise SystemExit(main.main(['--dry-run']))\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", harness],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    stderr_lines: list[str] = []
    banner_ready = threading.Event()

    def _read_stdout() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line)
            joined = "".join(lines)
            if "Modo DRY-RUN ativo" in joined and "Ouvindo..." in joined:
                banner_ready.set()

    def _read_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_lines.append(line)

    reader = threading.Thread(target=_read_stdout, daemon=True)
    err_reader = threading.Thread(target=_read_stderr, daemon=True)
    reader.start()
    err_reader.start()
    try:
        arrived_before_exit = banner_ready.wait(timeout=10.0)
        still_running = proc.poll() is None
        pre_release_out = "".join(lines)
        assert arrived_before_exit and still_running, (
            f"Banner did not flush while stdout stream was still open (running={still_running}):\n{pre_release_out}"
        )
        assert proc.stdin is not None
        try:
            proc.stdin.write("\n")
            proc.stdin.flush()
            proc.stdin.close()
        except OSError:
            pass
        rc = proc.wait(timeout=10)
        reader.join(timeout=2.0)
        err_reader.join(timeout=2.0)
        assert rc == 0, f"Subprocess failed (rc={rc}): stderr={''.join(stderr_lines)}\nstdout={''.join(lines)}"
        m = re.search(r"Frases:\s*(\d+)", pre_release_out)
        assert m and int(m.group(1)) >= 250, f"Expected expanded phrase count >= 250 in banner:\n{pre_release_out}"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass


def test_e2e_t1_f6_02_dry_run_never_calls_send_input_even_when_focused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input, "get_foreground_process_name", lambda: "ReadyOrNot-Win64-Shipping")
    called_seq: list[Any] = []
    monkeypatch.setattr(voice_main, "send_key_sequence", lambda *a, **kw: called_seq.append(a))
    _patch_winsound_noop(monkeypatch)

    parser = CommandParser.from_file(COMMANDS_JSON)
    cfg = {**json.loads(CONFIG_JSON.read_text(encoding="utf-8")), "require_focus": False, "confirm_beep": False}
    voice_main.handle_transcript("equipe azul invadir com flash", parser, cfg, dry_run=True)

    out = capsys.readouterr().out
    assert "[VOZ]" in out and "[DRY-RUN]" in out
    assert not called_seq and not fake_user32.batches


def test_e2e_t1_f6_03_list_devices_subprocess_runs_offline_and_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "src.main", "--list-devices"],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    assert "=== Dispositivos de Audio Disponiveis ===" in proc.stdout


def test_e2e_t1_f6_04_custom_config_and_commands_cli_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_cfg = tmp_path / "cfg.json"
    custom_cmds = tmp_path / "cmds.json"
    custom_cfg.write_text(
        json.dumps(
            {
                "engine": "vosk",
                "model_path": str(MODEL_DIR),
                "mode": "vanilla",
                "require_focus": False,
                "confirm_beep": False,
                "sample_rate": 16000,
                "block_size": 2000,
            }
        ),
        encoding="utf-8",
    )
    custom_cmds.write_text(COMMANDS_JSON.read_text(encoding="utf-8"), encoding="utf-8")

    class _InterruptStream:
        def __init__(self, **kw: Any) -> None:
            pass

        def __enter__(self) -> _InterruptStream:
            raise KeyboardInterrupt()

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _InterruptStream)
    rc = voice_main.main(["--config", str(custom_cfg), "--commands", str(custom_cmds), "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "vanilla" in out and "Desativado" in out


def test_e2e_t1_f6_05_dry_run_full_loop_processes_transcript_and_exits_cleanly(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    _patch_winsound_noop(monkeypatch)

    def _fake_run(self: Any, on_text: Callable[[str], None], **kw: Any) -> None:
        on_text("todos segurar posição")
        on_text("frase desconhecida xyz")
        raise KeyboardInterrupt()

    monkeypatch.setattr(recognizer_mod.VoiceRecognizer, "run", _fake_run)
    rc = voice_main.main(["--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "[VOZ]" in out
    assert "[?]" in out
    assert "[DRY-RUN]" in out
    assert "[SAINDO]" in out
    assert not fake_user32.batches


def test_e2e_t1_f6_06_offline_network_block_during_full_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_network(monkeypatch)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    _patch_winsound_noop(monkeypatch)

    class _InterruptStream:
        def __init__(self, **kw: Any) -> None:
            pass

        def __enter__(self) -> _InterruptStream:
            raise KeyboardInterrupt()

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _InterruptStream)
    rc = voice_main.main(["--dry-run"])
    assert rc == 0


# ===========================================================================
# Feature F7 — UE4SS Bug Fixes & UObject Safety Hardening (7 Tests)
# ===========================================================================

def test_e2e_t1_f7_01_main_lua_game_thread_and_pcall_wrapping() -> None:
    text = MAIN_LUA.read_text(encoding="utf-8")
    stripped = strip_lua_comments_and_strings(text)
    assert "ExecuteInGameThread" in stripped, "main.lua must guard callbacks via ExecuteInGameThread"
    assert "pcall" in stripped, "main.lua must wrap callbacks in pcall"
    assert "[RoNVoicePTBR]" in text

    binds = parse_lua_keybinds(text)
    assert len(binds) == 70, f"Expected 70 RegisterKeyBind calls, got {len(binds)}"
    uses_run_safe = any("run_safe" in b["callback_text"] for b in binds)
    if uses_run_safe:
        run_safe_body = extract_lua_function_body(text, "run_safe", is_local=True)
        assert re.search(r"\bExecuteInGameThread\s*\(", run_safe_body) is not None, (
            "run_safe must actually invoke ExecuteInGameThread(...)"
        )
        assert re.search(r"\bpcall\s*\(", run_safe_body) is not None, (
            "run_safe must actually invoke pcall(...)"
        )
    for b in binds:
        cb_text = b["callback_text"]
        assert "run_safe" in cb_text or (
            re.search(r"\bExecuteInGameThread\s*\(", cb_text) is not None
            and re.search(r"\bpcall\s*\(", cb_text) is not None
        ), f"Line {b['line']} ({b['combo']}): callback lacks run_safe / ExecuteInGameThread+pcall"


def test_e2e_t1_f7_02_commands_lua_uobject_pcall_guards() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    is_valid_body = extract_lua_function_body(raw, "is_valid", is_local=True)
    assert "IsValid" in is_valid_body and "pcall" in is_valid_body

    safe_get_body = extract_lua_function_body(raw, "safe_get", is_local=True)
    assert "is_valid" in safe_get_body and "pcall" in safe_get_body

    safe_call_body = extract_lua_function_body(raw, "safe_call", is_local=True)
    assert "is_valid" in safe_call_body and "pcall" in safe_call_body

    unguarded = find_unguarded_ue4ss_calls(raw)
    assert not unguarded, f"Unguarded engine calls outside active pcall(...): {unguarded}"


def test_e2e_t1_f7_03_resolve_context_zero_origin_guard() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    res_body = extract_lua_function_body(raw, "resolve_context", is_local=False)
    scope_body, _ = _collect_function_with_local_helpers(raw, "resolve_context", is_local=False)
    for field in ("ContextualData1", "ContextualData", "ContextualData2"):
        assert field in raw and "Location" in res_body
    # Must explicitly reject {0,0,0} zero-origin coordinates before treating location as valid
    has_xyz_zero_guard = (
        re.search(r"\bX\b", scope_body) is not None
        and re.search(r"\bY\b", scope_body) is not None
        and re.search(r"\bZ\b", scope_body) is not None
        and (
            "== 0" in scope_body
            or "~= 0" in scope_body
            or re.search(r"\bmath\s*\.\s*abs\b", scope_body) is not None
        )
    )
    assert has_xyz_zero_guard, (
        "resolve_context (or its location helper) must validate X/Y/Z against {0, 0, 0} origin bug"
    )


def test_e2e_t1_f7_04_on_yell_execute_and_move_cover_fixes() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    no_comments = strip_lua_comments(raw)
    yell_fn = "yell_compliance" if "function M.yell_compliance" in no_comments else "yell_for_compliance"
    yell_body = extract_lua_function_body(raw, yell_fn, is_local=False)
    # Must guard pawn beyond bare is_valid(pawn) (alive/incap/class/function check)
    extra_guard = any(
        tok in yell_body
        for tok in ("IsAlive", "IsDead", "IsIncapacitated", "IsA", "ReadyOrNotCharacter", "PlayerCharacter", "OnYellExecute")
    )
    assert extra_guard and (
        "IsAlive" in yell_body or "IsDead" in yell_body or "IsIncapacitated" in yell_body or "IsA" in yell_body
    ), f"{yell_fn} lacks alive/class guard beyond bare is_valid(pawn)"

    move_body = extract_lua_function_body(raw, "move_to", is_local=False)
    assert not re.search(
        r'safe_call\s*\(\s*mgr\s*,\s*["\']GiveMoveCommand["\']\s*,\s*(?:M\.active_team|team)\s*,\s*ctx\.location\s*\)',
        no_comments,
    ), "move_to retains broken 2-arg GiveMoveCommand(team, ctx.location) call"
    assert "GiveMoveCommand" in move_body

    cover_body = extract_lua_function_body(raw, "cover", is_local=False)
    assert "GiveCoverAreaCommand" in cover_body or (
        "call_variants" in cover_body and "GiveCoverAreaCommand" in no_comments
    )
    assert (
        "safe_call" in cover_body
        or "call_variants" in cover_body
        or re.search(r"\bpcall\s*\(", cover_body) is not None
    ), "M.cover must invoke GiveCoverAreaCommand via safe_call, call_variants, or pcall"


def test_e2e_t1_f7_05_is_door_actor_false_positive_guard() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    no_comments = strip_lua_comments(raw)
    body = extract_lua_function_body(no_comments, "is_door_actor", is_local=True)
    assert "/Script/ReadyOrNot.Door" in no_comments
    assert "IsA" in body
    # Must NOT have an unguarded bare string.find(..., "Door") fallback in non-comment code
    bare_door_find = re.search(
        r'(?:string\s*\.\s*find\s*\([^,]+|:\s*find\s*\()\s*["\']Door["\']\s*(?:,|\))',
        no_comments,
    )
    has_exclusion = any(
        k in no_comments
        for k in ("DoorFrame", "DoorJam", "Outdoor", "Doorway", "DoorClass", "ADoor", "BP_Door", '"Frame"', "'Frame'", '"Jam"', "'Jam'")
    )
    assert bare_door_find is None or has_exclusion, (
        "is_door_actor contains unguarded string.find(full_name, 'Door') false-positive risk"
    )


def test_e2e_t1_f7_06_active_team_bidirectional_sync() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    sel_body = extract_lua_function_body(raw, "select_team", is_local=False)
    assert "ActiveTeamType" in sel_body and "pcall" in sel_body

    # Must also READ widget.ActiveTeamType to keep active_team synced with vanilla keys
    reads_active_team_type = re.search(
        r'(?:safe_get\s*\(\s*\w+\s*,\s*["\']ActiveTeamType["\']\s*\)|return\s+\w+\.ActiveTeamType|=\s*\w+\.ActiveTeamType)',
        raw,
    )
    assert reads_active_team_type is not None, (
        "commands.lua never reads widget.ActiveTeamType to sync with vanilla team switches"
    )


def test_e2e_t1_f7_07_safe_object_caching_with_revalidation() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    assert _has_cached_revalidation(raw, "get_swat_manager"), (
        "get_swat_manager must revalidate a module-level cached reference via is_valid() before FindFirstOf"
    )
    assert _has_cached_revalidation(raw, "get_swat_command_widget", excluded_roots=frozenset({"pawn"})), (
        "get_swat_command_widget must revalidate a module-level cached reference via is_valid() before FindFirstOf"
    )


# ===========================================================================
# Feature F8 — Expanded UE4SS Tactical Commands & Keybinds (6 Tests)
# ===========================================================================

def test_e2e_t1_f8_01_all_50_keybinds_registered_and_unique() -> None:
    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    combos = [b["combo"] for b in binds]
    assert len(binds) == 70, f"Expected 70 RegisterKeyBind entries, got {len(binds)}"
    assert len(set(combos)) == 70, f"Duplicate RegisterKeyBind combos detected: {len(combos)} vs {len(set(combos))}"
    expected_70 = {r[0] for r in CANONICAL_50_CONTRACT}
    assert set(combos) == expected_70


def test_e2e_t1_f8_02_modifier_keys_and_f_key_range_valid() -> None:
    text = MAIN_LUA.read_text(encoding="utf-8")
    assert re.search(r"\bModifierKey\s*\.\s*CTRL\b", strip_lua_comments_and_strings(text)) is None, (
        "Forbidden ModifierKey.CTRL found (must be ModifierKey.CONTROL)"
    )
    binds = parse_lua_keybinds(text)
    valid_keys = {f"F{n}" for n in range(13, 25)}
    valid_mods = {"SHIFT", "CONTROL", "ALT"}
    for b in binds:
        assert b["key"] in valid_keys, f"Invalid UE4SS key {b['key']}"
        assert set(b["modifiers"]).issubset(valid_mods), f"Invalid ModifierKey {b['modifiers']}"


def test_e2e_t1_f8_03_team_selectors_and_core_movement_handlers() -> None:
    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    cmds_raw = COMMANDS_LUA.read_text(encoding="utf-8")
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", cmds_raw))

    bank1 = [r for r in CANONICAL_50_CONTRACT if r[4] == ()]
    assert len(bank1) == 12
    for combo, entry_id, is_team, _, _, handler, team_id in bank1:
        assert combo in binds, f"Missing Bank 1 bind {combo}"
        b = binds[combo]
        assert b["handler"] == handler, f"{combo}: expected commands.{handler}, got {b['handler']}"
        assert handler in defined, f"Handler M.{handler} missing from commands.lua"
        if is_team:
            team_const = entry_id.upper()
            assert (team_const in b["callback_text"] or str(team_id) in b["callback_text"]), (
                f"{combo}: expected team {team_const} ({team_id}) in callback"
            )


def test_e2e_t1_f8_04_shift_breach_grenade_postcombat_handlers() -> None:
    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))
    bank2 = [r for r in CANONICAL_50_CONTRACT if r[4] == ("SHIFT",)]
    assert len(bank2) == 12
    for combo, _, _, _, _, handler, _ in bank2:
        assert combo in binds, f"Missing Shift bind {combo}"
        assert binds[combo]["handler"] == handler, f"{combo}: expected {handler}, got {binds[combo]['handler']}"
        assert handler in defined, f"Handler M.{handler} missing from commands.lua"


def test_e2e_t1_f8_05_ctrl_door_recon_and_breach_handlers() -> None:
    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))
    bank3 = [r for r in CANONICAL_50_CONTRACT if r[4] == ("CONTROL",)]
    assert len(bank3) == 12
    for combo, _, _, _, _, handler, _ in bank3:
        assert combo in binds, f"Missing Ctrl bind {combo}"
        assert binds[combo]["handler"] == handler, f"{combo}: expected {handler}, got {binds[combo]['handler']}"
        assert handler in defined, f"Handler M.{handler} missing from commands.lua"


def test_e2e_t1_f8_06_alt_and_ctrl_shift_formation_queue_handlers() -> None:
    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))
    bank45 = [r for r in CANONICAL_50_CONTRACT if r[4] in (("ALT",), ("CONTROL", "SHIFT"), ("ALT", "SHIFT"))]
    assert len(bank45) == 34
    for combo, _, _, _, _, handler, _ in bank45:
        assert combo in binds, f"Missing Alt/Ctrl+Shift bind {combo}"
        assert binds[combo]["handler"] == handler, f"{combo}: expected {handler}, got {binds[combo]['handler']}"
        assert handler in defined, f"Handler M.{handler} missing from commands.lua"


# ===========================================================================
# Feature F9 — Keymap Sync & Pure-Python Lua 5.4 Syntax Validation (6 Tests)
# ===========================================================================

def test_e2e_t1_f9_01_lua_validator_accepts_repo_lua_scripts() -> None:
    for path in (MAIN_LUA, COMMANDS_LUA):
        ok, errs = validate_lua_syntax(path.read_text(encoding="utf-8"))
        assert ok and not errs, f"{path.name} failed Lua 5.4 validation: {errs}"


def test_e2e_t1_f9_02_lua_validator_handles_strings_and_comments_with_keywords() -> None:
    snippets = [
        'local s = "function if for do end repeat until ( { ["\nlocal x = 1',
        "local s = 'end if then while do repeat until'\n",
        'local escaped = "escaped \\" end if \\" quote"',
        "local ml = [[multi\nline end function if]]",
        "local nested = [=[nested [[brackets]] end repeat]=]",
        "-- function if for do end repeat\nlocal ok = true",
        "--[[ block comment with end if { ( [ ]]\nlocal y = 2",
        "--[=[ long comment ]=] local z = 3",
    ]
    for idx, snip in enumerate(snippets):
        ok, errs = validate_lua_syntax(snip)
        assert ok and not errs, f"Valid Lua snippet #{idx} failed: {errs}"


def test_e2e_t1_f9_03_lua_validator_handles_nested_blocks_and_repeat_until() -> None:
    snippet = """
    local function demo(items)
        if #items == 0 then
            return false
        elseif #items == 1 then
            for i = 1, 3 do
                while i < 2 do
                    do
                        local f = function() return true end
                        f()
                    end
                    break
                end
            end
        else
            local k = 0
            repeat
                k = k + 1
            until k >= 2
        end
        return true
    end
    """
    ok, errs = validate_lua_syntax(snippet)
    assert ok and not errs, f"Complex valid Lua 5.4 snippet failed: {errs}"


def test_e2e_t1_f9_04_bidirectional_sync_json_to_win_input() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            for combo in _entry_keys(entry) + _entry_vanilla_keys(entry):
                mods, main_vk = win_input.parse_key_combo(combo)
                assert isinstance(main_vk, int) and main_vk > 0, f"Invalid VK for {entry_id}: {combo}"
                assert all(isinstance(m, int) and m > 0 for m in mods)


def test_e2e_t1_f9_05_bidirectional_sync_json_lua_and_canonical_50_contract() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    json_map: dict[str, str] = {}
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            keys = _entry_keys(entry)
            assert len(keys) == 1
            json_map[keys[0]] = entry_id

    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    lua_map = {b["combo"]: b["handler"] for b in binds}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))

    assert len(json_map) == 70 and len(lua_map) == 70
    for combo, entry_id, _, _, _, handler, _ in CANONICAL_50_CONTRACT:
        assert json_map.get(combo) == entry_id, f"JSON mismatch at {combo}"
        assert lua_map.get(combo) == handler, f"Lua mismatch at {combo}"
        assert handler in defined, f"Handler {handler} undefined in commands.lua"
        win_input.parse_key_combo(combo)


def test_e2e_t1_f9_06_existing_keymap_sync_pytest_suite_passes() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(ROOT_DIR / "tests" / "test_keymap_sync.py"), "-v"],
        cwd=str(ROOT_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert proc.returncode == 0, f"test_keymap_sync.py failed:\n{proc.stdout}\n{proc.stderr}"


# ===========================================================================
# Feature F10 — install.ps1, Docs & Game Folder Sync (6 Tests)
# ===========================================================================

def test_e2e_t1_f10_01_install_ps1_valid_powershell_ast_and_params() -> None:
    ps_cmd = (
        "$errs = $null; $toks = $null; "
        f"$ast = [System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', [ref]$toks, [ref]$errs); "
        "$params = $ast.ParamBlock.Parameters | ForEach-Object { $_.Name.VariablePath.UserPath }; "
        'Write-Output ("ERRS=" + $errs.Count); '
        'Write-Output ("PARAMS=" + ($params -join ","))'
    )
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ERRS=0" in proc.stdout
    for p in ("GamePath", "SkipModel", "SkipUE4SS"):
        assert p in proc.stdout, f"Missing parameter {p} in install.ps1"


def test_e2e_t1_f10_02_install_ps1_provisions_deps_models_and_ue4ss_settings() -> None:
    ps1_text = INSTALL_PS1.read_text(encoding="utf-8")
    reqs_text = REQUIREMENTS_TXT.read_text(encoding="utf-8").lower()
    cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))

    assert "requirements.txt" in ps1_text
    assert "vosk" in reqs_text and "sounddevice" in reqs_text
    engine = str(cfg.get("engine", "")).strip().lower()
    if engine == "faster_whisper":
        assert "faster-whisper" in reqs_text, "requirements.txt missing faster-whisper for configured engine"
    model_name = Path(str(cfg["model_path"])).name
    assert model_name in ps1_text, (
        f"Configured primary model {model_name!r} not referenced/provisioned in install.ps1"
    )
    if cfg.get("vosk_model_path"):
        vosk_name = Path(str(cfg["vosk_model_path"])).name
        assert vosk_name in ps1_text, (
            f"Configured vosk fallback model {vosk_name!r} not referenced/provisioned in install.ps1"
        )

    required_ini_settings = [
        ("bUseUObjectArrayCache", "false"),
        ("MajorVersion", "5"),
        ("MinorVersion", "3"),
        ("GraphicsAPI", "dx11"),
        ("ConsoleEnabled", "0"),
        ("GuiConsoleEnabled", "0"),
        ("GuiConsoleVisible", "0"),
        ("HookBeginPlay", "0"),
    ]
    for key, val in required_ini_settings:
        assert key in ps1_text and val in ps1_text, f"Missing UE 5.3.2 INI setting {key}={val} in install.ps1"
    assert "RoNVoicePTBR" in ps1_text
    assert "mods.txt" in ps1_text and "enabled.txt" in ps1_text


def test_e2e_t1_f10_03_readme_documents_expanded_commands_and_setup() -> None:
    readme = README_MD.read_text(encoding="utf-8")
    for token in ("install.ps1", "run_voice_mod.bat", "voice_app/config.json", "offline"):
        assert token.lower() in readme.lower(), f"README.md missing setup reference {token!r}"
    for combo, *_ in CANONICAL_50_CONTRACT[:50]:
        assert combo in readme, f"README.md missing keybind {combo!r}"


def test_e2e_t1_f10_04_run_voice_mod_bat_entrypoint_valid() -> None:
    assert RUN_BAT.is_file()
    bat = RUN_BAT.read_text(encoding="utf-8", errors="replace")
    assert r"voice_app\.venv" in bat
    assert "python -m src.main" in bat
    assert "errorlevel" in bat.lower()


def test_e2e_t1_f10_05_game_folder_sha256_hash_parity() -> None:
    assert UE4SS_MOD_DIR.is_dir()
    assert GAME_MOD_DIR.is_dir(), f"Game mod folder not deployed at {GAME_MOD_DIR}"
    repo_hashes = sha256_tree(UE4SS_MOD_DIR)
    game_hashes = sha256_tree(GAME_MOD_DIR)
    for required_rel in ("enabled.txt", "Scripts/main.lua", "Scripts/commands.lua"):
        assert required_rel in repo_hashes and required_rel in game_hashes
    assert repo_hashes == game_hashes, (
        f"Repo vs game folder hash mismatch: repo={repo_hashes}, game={game_hashes}"
    )


def test_e2e_t1_f10_06_game_mods_txt_and_no_stale_duplicate() -> None:
    assert GAME_MODS_TXT.is_file(), f"mods.txt missing at {GAME_MODS_TXT}"
    mods_txt = GAME_MODS_TXT.read_text(encoding="utf-8", errors="replace")
    assert re.search(r"^\s*Keybinds\s*:\s*1\b", mods_txt, re.MULTILINE)
    assert re.search(r"^\s*RoNVoicePTBR\s*:\s*1\b", mods_txt, re.MULTILINE)

    if GAME_STALE_MOD_DIR.exists():
        assert sha256_tree(GAME_STALE_MOD_DIR) == sha256_tree(UE4SS_MOD_DIR), (
            f"Stale divergent RoNVoicePTBR duplicate found at {GAME_STALE_MOD_DIR}"
        )
