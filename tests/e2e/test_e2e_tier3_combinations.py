"""Tier 3 E2E Tests: Pairwise Cross-Feature Combinations (14 tests).

Self-contained combinatorial E2E tests bridging F1-F10 pairwise contracts
100% offline with zero live mic, zero network, and zero running game window.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import re
import socket
import struct
import sys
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
MAIN_LUA = UE4SS_MOD_DIR / "Scripts" / "main.lua"
COMMANDS_LUA = UE4SS_MOD_DIR / "Scripts" / "commands.lua"

GAME_WIN64_DIR = Path(r"D:\SteamLibrary\steamapps\common\Ready Or Not\ReadyOrNot\Binaries\Win64")
GAME_MOD_DIR = GAME_WIN64_DIR / "Mods" / "RoNVoicePTBR"
GAME_MODS_TXT = GAME_WIN64_DIR / "Mods" / "mods.txt"
GAME_STALE_MOD_DIR = GAME_WIN64_DIR / "ue4ss" / "Mods" / "RoNVoicePTBR"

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


# ---------------------------------------------------------------------------
# Inline Helpers & Boundary Mocks
# ---------------------------------------------------------------------------

def _cmd_id(parsed: Any) -> Optional[str]:
    if parsed is None:
        return None
    cid = getattr(parsed, "command_id", None)
    return cid if cid is not None else getattr(parsed, "action", None)


def _entry_keys(entry: dict[str, Any]) -> list[str]:
    if "keys" in entry:
        return list(entry["keys"])
    if "key" in entry:
        val = entry["key"]
        return [val] if isinstance(val, str) else list(val)
    return []


class _FakeUser32:
    def __init__(self) -> None:
        self.batches: list[list[tuple[int, int, int]]] = []

    def MapVirtualKeyW(self, vk: int, map_type: int) -> int:
        return vk & 0xFF

    def SendInput(self, count: int, arr_ptr: Any, struct_size: int) -> int:
        assert struct_size == ctypes.sizeof(win_input.INPUT)
        batch: list[tuple[int, int, int]] = []
        for idx in range(count):
            ki = arr_ptr[idx].union.ki
            batch.append((int(ki.wVk), int(ki.wScan), int(ki.dwFlags)))
        self.batches.append(batch)
        return count

    def GetAsyncKeyState(self, vk: int) -> int:
        return 0


def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _deny(*a: Any, **kw: Any) -> Any:
        raise AssertionError("Network access forbidden")

    monkeypatch.setattr(socket, "create_connection", _deny)
    monkeypatch.setattr(socket.socket, "connect", _deny)
    monkeypatch.setattr(socket.socket, "connect_ex", _deny)
    monkeypatch.setattr(urllib.request, "urlopen", _deny)


def _make_vosk_recognizer(**kwargs: Any) -> Any:
    import inspect

    sig = inspect.signature(recognizer_mod.VoiceRecognizer.__init__)
    if "engine" in sig.parameters and "engine" not in kwargs:
        kwargs["engine"] = "vosk"
    return recognizer_mod.VoiceRecognizer(**kwargs)


def _patch_winsound_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    import winsound

    monkeypatch.setattr(winsound, "Beep", lambda f, d: None)
    monkeypatch.setattr(voice_main, "play_beep", lambda f, d: None)


# Pure-Python Lua 5.4 Lexer & Structural Validator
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
    return (j - idx - 1) if (j < len(src) and src[j] == "[") else None


def _find_long_bracket_close(src: str, start: int, eq_count: int) -> Optional[int]:
    closer = "]" + ("=" * eq_count) + "]"
    pos = src.find(closer, start)
    return None if pos == -1 else pos + len(closer)


def tokenize_lua(source: str) -> tuple[list[tuple[str, str, int]], list[str]]:
    tokens: list[tuple[str, str, int]] = []
    errors: list[str] = []
    i, n, line = 0, len(source), 1
    while i < n:
        ch = source[i]
        if ch in " \t\r\f\v":
            i += 1
            continue
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            eq_count = _match_long_bracket_open(source, i + 2)
            if eq_count is not None:
                end_pos = _find_long_bracket_close(source, i + 4 + eq_count, eq_count)
                if end_pos is None:
                    errors.append(f"Line {line}: unterminated long comment")
                    break
                line += source[i:end_pos].count("\n")
                i = end_pos
            else:
                nl = source.find("\n", i + 2)
                i = n if nl == -1 else nl
            continue
        if ch == "[":
            eq_count = _match_long_bracket_open(source, i)
            if eq_count is not None:
                end_pos = _find_long_bracket_close(source, i + 2 + eq_count, eq_count)
                if end_pos is None:
                    errors.append(f"Line {line}: unterminated long string")
                    break
                tokens.append(("STRING", source[i:end_pos], line))
                line += source[i:end_pos].count("\n")
                i = end_pos
                continue
        if ch in ('"', "'"):
            quote, j, closed = ch, i + 1, False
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
                errors.append(f"Line {line}: unterminated string")
                break
            tokens.append(("STRING", source[i:j], line))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            tokens.append(("KW" if word in _LUA_KEYWORDS else "IDENT", word, line))
            i = j
            continue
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
    tokens, errors = tokenize_lua(source)
    if errors:
        return False, errors
    delim_stack: list[tuple[str, int]] = []
    block_stack: list[tuple[str, bool, int]] = []
    matching = {")": "(", "}": "{", "]": "["}
    for kind, val, line in tokens:
        if kind == "SYM" and val in ("(", "{", "["):
            delim_stack.append((val, line))
        elif kind == "SYM" and val in (")", "}", "]"):
            if not delim_stack or delim_stack[-1][0] != matching[val]:
                errors.append(f"Line {line}: unmatched {val!r}")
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
                if not block_stack or block_stack[-1][0] == "repeat" or block_stack[-1][1]:
                    errors.append(f"Line {line}: unexpected 'end'")
                else:
                    block_stack.pop()
    for d, ln in delim_stack:
        errors.append(f"EOF: unclosed {d!r} from line {ln}")
    for bk, _, ln in block_stack:
        errors.append(f"EOF: unclosed {bk!r} from line {ln}")
    return len(errors) == 0, errors


def strip_lua_comments(source: str) -> str:
    """Remove Lua 5.4 line and long comments while preserving code and string literals."""
    out: list[str] = []
    i, n = 0, len(source)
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
            quote, j = ch, i + 1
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
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua lex error: {errors}"
    return " ".join('""' if k == "STRING" else v for k, v, _ in tokens)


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
    tokens, errors = tokenize_lua(main_lua_text)
    assert not errors, f"Lua syntax error: {errors}"
    binds: list[dict[str, Any]] = []
    i, n = 0, len(tokens)
    while i < n:
        kind, val, line = tokens[i]
        if kind == "IDENT" and val == "RegisterKeyBind" and i + 1 < n and tokens[i + 1][:2] == ("SYM", "("):
            depth, j = 0, i + 1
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
            key_tokens = [t[1] for t in args[0]]
            key_name = key_tokens[2] if len(key_tokens) >= 3 else ""
            modifiers: list[str] = []
            if len(args) == 3:
                mod_toks = args[1]
                k = 0
                while k + 2 < len(mod_toks):
                    if mod_toks[k][1] == "ModifierKey" and mod_toks[k + 1][1] == ".":
                        modifiers.append(mod_toks[k + 2][1])
                        k += 3
                    else:
                        k += 1
            cb_tokens = args[-1]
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
            ordered = sorted(modifiers, key=lambda m: (mod_order.get(m, 99), m))
            combo = "+".join([mod_prefix_map.get(m, m) for m in ordered] + [key_name]) if ordered else key_name
            binds.append(
                {
                    "line": line,
                    "key": key_name,
                    "modifiers": modifiers,
                    "combo": combo,
                    "handler": handler,
                    "callback_text": " ".join(t[1] for t in cb_tokens),
                }
            )
            i = j + 1
        else:
            i += 1
    return binds


def _extract_lua_function_tokens(source: str, func_name: str, is_local: bool = False) -> list[tuple[str, str, int]]:
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua syntax error: {errors}"
    n = len(tokens)
    start_idx: Optional[int] = None
    for i in range(n - 3):
        if is_local:
            if tokens[i][1] == "local" and tokens[i + 1][1] == "function" and tokens[i + 2][1] == func_name:
                start_idx = i + 1
                break
        else:
            if tokens[i][1] == "function" and tokens[i + 1][1] == "M" and tokens[i + 2][1] == "." and tokens[i + 3][1] == func_name:
                start_idx = i
                break
    assert start_idx is not None, f"Function {func_name} not found"
    depth, awaiting_do, out = 0, False, []
    for k in range(start_idx, n):
        kind, val, ln = tokens[k]
        out.append((kind, val, ln))
        if kind == "KW":
            if val in ("function", "if", "repeat"):
                depth += 1
            elif val in ("for", "while"):
                depth += 1
                awaiting_do = True
            elif val == "do":
                if awaiting_do:
                    awaiting_do = False
                else:
                    depth += 1
            elif val in ("end", "until"):
                depth -= 1
                if depth == 0:
                    return out
    raise AssertionError(f"Function {func_name} unclosed")


def extract_lua_function_body(source: str, func_name: str, is_local: bool = False) -> str:
    tokens = _extract_lua_function_tokens(source, func_name, is_local=is_local)
    return " ".join("''" if k == "STRING" else v for k, v, _ in tokens)


def _collect_function_with_local_helpers(
    source: str,
    func_name: str,
    is_local: bool = False,
    ignore_helpers: frozenset[str] = frozenset({"is_valid", "safe_get", "safe_call", "log_info", "log_warn", "log_err"}),
) -> str:
    tokens, errors = tokenize_lua(source)
    assert not errors, f"Lua syntax error: {errors}"
    local_funcs = {
        tokens[i + 2][1]
        for i in range(len(tokens) - 2)
        if tokens[i][1] == "local" and tokens[i + 1][1] == "function" and tokens[i + 2][0] == "IDENT"
    } - ignore_helpers
    queue = [(func_name, is_local)]
    seen: set[tuple[str, bool]] = set()
    bodies: list[str] = []
    while queue:
        cur_name, cur_local = queue.pop(0)
        if (cur_name, cur_local) in seen:
            continue
        seen.add((cur_name, cur_local))
        toks = _extract_lua_function_tokens(source, cur_name, is_local=cur_local)
        bodies.append(" ".join("''" if k == "STRING" else v for k, v, _ in toks))
        for idx in range(len(toks) - 1):
            tk, tv, _ = toks[idx]
            if tk == "IDENT" and tv in local_funcs and toks[idx + 1][:2] == ("SYM", "("):
                if (tv, True) not in seen:
                    queue.append((tv, True))
    return " ".join(bodies)


def sha256_tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest().upper()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


# ===========================================================================
# 14 Pairwise Cross-Feature Combinatorial Tests (Tier 3)
# ===========================================================================

def test_t3_01_f1_f3_vosk_accent_grammar_and_parser_equivalence() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))

    oov = [
        (ph, tok)
        for ph in parser.get_grammar_phrases()
        if ph != "[unk]"
        for tok in ph.split()
        if vosk._c.vosk_model_find_word(model._handle, tok.encode("utf-8")) == -1
    ]
    assert not oov, f"Vosk OOV words found in grammar: {oov}"

    pairs = [
        ("mãos na cabeça", "maos na cabeca", "yell_compliance"),
        ("segurar posição", "segurar posicao", "hold"),
        ("calçar porta", "calcar porta", "wedge_door"),
        ("lançar gás lacrimogêneo", "lancar gas lacrimogeneo", "deploy_gas"),
        ("avançar", "avancar", "move_to"),
    ]
    for acc, unacc, exp_id in pairs:
        r1 = parser.parse(acc)
        r2 = parser.parse(unacc)
        assert r1 is not None and r2 is not None
        assert r1.team == r2.team
        assert _cmd_id(r1) == _cmd_id(r2) == exp_id
        assert r1.keys == r2.keys


def test_t3_02_f1_f4_asr_lexicon_coverage_for_all_50_entries() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser(data)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))

    grammar = [p for p in parser.get_grammar_phrases() if p != "[unk]"]
    assert all(p not in {"", "na", "no", "em"} for p in grammar)
    for ph in grammar:
        for tok in ph.split():
            assert vosk._c.vosk_model_find_word(model._handle, tok.encode("utf-8")) != -1, (
                f"OOV token {tok!r} in grammar phrase {ph!r}"
            )

    for combo, entry_id, is_team, *_ in CANONICAL_50_CONTRACT:
        section = "teams" if is_team else "commands"
        entry = data[section][entry_id]
        phrases = entry.get("phrases", [])
        assert len(phrases) >= 3, f"{entry_id} has < 3 phrases"
        res = parser.parse(phrases[0])
        assert res is not None and res.keys == [combo]
        if is_team:
            assert res.team == entry_id and _cmd_id(res) == "select_team"
        else:
            assert _cmd_id(res) == entry_id


def test_t3_03_f2_f3_vad_noise_gate_and_parser_filler_phonetics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    rec = _make_vosk_recognizer(
        model_path=MODEL_DIR,
        sample_rate=16000,
        block_size=2000,
        grammar_phrases=parser.get_grammar_phrases(),
    )
    low_noise = struct.pack("<2000h", *([40, -40] * 1000))
    silence = b"\x00\x00" * 2000

    class _MixedNoiseStream:
        def __init__(self, **kw: Any) -> None:
            self.kw = kw

        def __enter__(self) -> _MixedNoiseStream:
            for _ in range(4):
                self.kw["callback"](low_noise, 2000, None, 0)
            for _ in range(4):
                self.kw["callback"](silence, 2000, None, 0)
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _MixedNoiseStream)
    emitted: list[str] = []
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return rec._audio_queue.empty() or polls > 30

    rec.run(on_text=emitted.append, stop_check=_stop)
    assert polls >= 8
    assert not any(parser.parse(t) for t in emitted if t and t != "[unk]")

    res = parser.parse("ei por favor azul bota xotgan com fleche agora")
    assert res is not None
    assert res.team == "blue"
    assert _cmd_id(res) == "breach_shotgun_flash"
    assert res.keys == ["F14", "Shift+F17"]


def test_t3_04_f2_f6_offline_asr_dry_run_no_network_no_mic(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_network(monkeypatch)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    _patch_winsound_noop(monkeypatch)

    class _DryRunFakeStream:
        def __init__(self, **kw: Any) -> None:
            pass

        def __enter__(self) -> _DryRunFakeStream:
            raise KeyboardInterrupt()

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _DryRunFakeStream)
    rc = voice_main.main(["--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "DRY-RUN" in out
    m = re.search(r"Frases:\s*(\d+)", out)
    assert m and int(m.group(1)) >= 250
    assert not fake_user32.batches


def test_t3_05_f3_f4_phonetics_and_mixed_en_ptbr_disambiguation() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("time azul optiwand na porta", "blue", "mirror_door"),
        ("vermelho usa o ram e flash", "red", "breach_ram_flash"),
        ("todos c2 com stinger", "gold", "breach_c2_stinger"),
        ("equipe ouro stack up esquerda", "gold", "stack_up_left"),
        ("azul invade com gas", "blue", "breach_gas"),
        ("vermelha algema ele", "red", "restrain"),
        ("joga uma flash ali", None, "deploy_flash"),
        ("invade com flash", None, "breach_flash"),
        ("c2 puro", None, "breach_c2"),
        ("c2 e gas", None, "breach_c2_gas"),
        ("tira o calço", None, "remove_wedge"),
        ("reporta o suspeito", None, "report_target"),
    ]
    for phrase, exp_team, exp_id in cases:
        res = parser.parse(phrase)
        assert res is not None, f"Failed to parse {phrase!r}"
        assert res.team == exp_team, f"{phrase!r}: expected team={exp_team}, got {res.team}"
        assert _cmd_id(res) == exp_id, f"{phrase!r}: expected id={exp_id}, got {_cmd_id(res)}"


def test_t3_06_f4_f5_all_50_entries_parse_to_win_input_vk_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser(data)
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)

    for combo, entry_id, is_team, *_ in CANONICAL_50_CONTRACT:
        sec = "teams" if is_team else "commands"
        phrase = data[sec][entry_id]["phrases"][0]
        res = parser.parse(phrase)
        assert res is not None and res.keys == [combo], f"Parse mismatch for {entry_id} ({phrase!r}): {res}"
        fake_user32.batches.clear()
        win_input.send_key_sequence(res.keys, hold_ms=0, inter_key_delay_ms=0)
        assert len(fake_user32.batches) == 2
        mods, main_vk = win_input.parse_key_combo(combo)
        down_vks = [vk for vk, _, fl in fake_user32.batches[0] if fl == 0]
        up_vks = [vk for vk, _, fl in fake_user32.batches[1] if fl == win_input.KEYEVENTF_KEYUP]
        assert down_vks == [*mods, main_vk]
        assert up_vks == [main_vk, *reversed(mods)]


def test_t3_07_f5_f8_win_input_combos_match_main_lua_register_keybind() -> None:
    main_text = MAIN_LUA.read_text(encoding="utf-8")
    assert re.search(r"\bModifierKey\s*\.\s*CTRL\b", strip_lua_comments_and_strings(main_text)) is None, (
        "Forbidden ModifierKey.CTRL found (must be ModifierKey.CONTROL)"
    )
    binds = parse_lua_keybinds(main_text)
    for b in binds:
        assert set(b["modifiers"]).issubset({"SHIFT", "CONTROL", "ALT"}), (
            f"Invalid ModifierKey {b['modifiers']} at line {b['line']}"
        )
    assert len(binds) == 70
    combos = [b["combo"] for b in binds]
    assert len(set(combos)) == 70
    expected_70 = {r[0] for r in CANONICAL_50_CONTRACT}
    assert set(combos) == expected_70
    for c in combos:
        mods, main_vk = win_input.parse_key_combo(c)
        assert main_vk in range(0x7C, 0x88)
        assert set(mods).issubset({0x10, 0x11, 0x12})


def test_t3_08_f7_f8_ue4ss_safety_guards_on_all_boiling_point_handlers() -> None:
    main_text = MAIN_LUA.read_text(encoding="utf-8")
    cmds_raw = COMMANDS_LUA.read_text(encoding="utf-8")
    binds = parse_lua_keybinds(main_text)
    assert len(binds) == 70
    for b in binds:
        assert "run_safe" in b["callback_text"] or (
            re.search(r"\bExecuteInGameThread\s*\(", b["callback_text"]) is not None
            and re.search(r"\bpcall\s*\(", b["callback_text"]) is not None
        ), f"Bind {b['combo']} missing run_safe/pcall"

    unguarded = find_unguarded_ue4ss_calls(cmds_raw)
    assert not unguarded, f"Unguarded engine calls outside active pcall(...): {unguarded}"

    scope_body = _collect_function_with_local_helpers(cmds_raw, "resolve_context", is_local=False)
    assert all(re.search(rf"\b{ax}\b", scope_body) for ax in ("X", "Y", "Z"))
    assert (
        "== 0" in scope_body
        or "~= 0" in scope_body
        or re.search(r"\bmath\s*\.\s*abs\b", scope_body) is not None
    )

    no_comments = strip_lua_comments(cmds_raw)
    door_body = extract_lua_function_body(no_comments, "is_door_actor", is_local=True)
    assert "IsA" in door_body
    bare_find = re.search(
        r'(?:string\s*\.\s*find\s*\([^,]+|:\s*find\s*\()\s*["\']Door["\']\s*(?:,|\))',
        no_comments,
    )
    assert bare_find is None or any(
        k in no_comments
        for k in ("DoorFrame", "DoorJam", "Outdoor", "Doorway", "DoorClass", "ADoor", "BP_Door", '"Frame"', "'Frame'", '"Jam"', "'Jam'")
    )


def test_t3_09_f8_f9_main_lua_handlers_and_lua54_syntax_sync() -> None:
    for p in (MAIN_LUA, COMMANDS_LUA):
        ok, errs = validate_lua_syntax(p.read_text(encoding="utf-8"))
        assert ok and not errs, f"{p.name} Lua 5.4 syntax errors: {errs}"

    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    referenced = {b["handler"] for b in binds if b["handler"]}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))
    assert referenced - defined == set()
    expected_handlers = {r[5] for r in CANONICAL_50_CONTRACT}
    assert expected_handlers - defined == set()


def test_t3_10_f4_f9_commands_json_vs_lua_bidirectional_parity() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    json_map: dict[str, str] = {}
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            json_map[_entry_keys(entry)[0]] = entry_id

    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    lua_map = {b["combo"]: b["handler"] for b in binds}
    assert set(json_map) == set(lua_map) == {r[0] for r in CANONICAL_50_CONTRACT}
    for combo, entry_id, _, _, _, handler, _ in CANONICAL_50_CONTRACT:
        assert json_map[combo] == entry_id
        assert lua_map[combo] == handler


def test_t3_11_f2_f5_ptt_and_cooldown_prevent_duplicate_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input, "get_foreground_process_name", lambda: "ReadyOrNot-Win64-Shipping")
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)
    _patch_winsound_noop(monkeypatch)

    cfg_path = tmp_path / "cfg_cooldown.json"
    cfg_data = {
        **json.loads(CONFIG_JSON.read_text(encoding="utf-8")),
        "engine": "vosk",
        "ipc_mode": "keybind",
        "model_path": str(MODEL_DIR),
        "require_focus": True,
        "confirm_beep": False,
        "command_cooldown_ms": 1500,
        "cooldown_ms": 1500,
    }
    cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")

    # (a) Duplicate identical command transcripts inside cooldown window via main() loop
    def _emit_dup_run(self: Any, on_text: Callable[[str], None], **kw: Any) -> None:
        on_text("equipe azul invadir com flash")
        on_text("equipe azul invadir com flash")
        raise KeyboardInterrupt()

    monkeypatch.setattr(recognizer_mod.VoiceRecognizer, "run", _emit_dup_run)
    rc = voice_main.main(["--config", str(cfg_path)])
    assert rc == 0
    assert len(fake_user32.batches) == 4, (
        f"Expected cooldown to suppress duplicate dispatch (4 batches), got {len(fake_user32.batches)}"
    )

    # (b) PTT release cycle via real VoiceRecognizer.run
    monkeypatch.undo()
    rec = _make_vosk_recognizer(model_path=MODEL_DIR, sample_rate=16000, block_size=2000)
    states = iter([False, True, True, False])
    monkeypatch.setattr(recognizer_mod, "is_key_pressed", lambda _k: next(states, False))
    ptt_events: list[str] = []
    orig_flush = rec.flush

    def _spy_flush() -> list[str]:
        ptt_events.append("final")
        return orig_flush()

    monkeypatch.setattr(rec, "flush", _spy_flush)

    class _PttStream:
        def __init__(self, **kw: Any) -> None:
            self.kw = kw

        def __enter__(self) -> _PttStream:
            for _ in range(4):
                self.kw["callback"](b"\x00\x00" * 2000, 2000, None, 0)
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _PttStream)
    polls = 0

    def _stop_ptt() -> bool:
        nonlocal polls
        polls += 1
        return "final" in ptt_events or polls > 15

    rec.run(on_text=lambda _t: None, push_to_talk_key="v", stop_check=_stop_ptt)
    assert ptt_events == ["final"], f"Expected single PTT final flush, got {ptt_events}"


def test_t3_12_f3_f5_vanilla_fallback_vs_ue4ss_mode_dispatch() -> None:
    p_ue4ss = CommandParser.from_file(COMMANDS_JSON, mode="ue4ss")
    p_van = CommandParser.from_file(COMMANDS_JSON, mode="vanilla")

    for phrase in ("equipe azul reagrupar", "vermelho invadir com flash", "todos algemar", "reportar alvo"):
        r_u = p_ue4ss.parse(phrase)
        r_v = p_van.parse(phrase)
        assert r_u is not None and r_v is not None
        assert any("F1" in k or "F2" in k for k in r_u.keys)
        for k in r_u.keys + r_v.keys:
            win_input.parse_key_combo(k)


def test_t3_13_f8_f10_lua_files_and_game_directory_sha256_parity() -> None:
    assert GAME_MOD_DIR.is_dir(), f"Game mod folder missing: {GAME_MOD_DIR}"
    assert sha256_tree(UE4SS_MOD_DIR) == sha256_tree(GAME_MOD_DIR)
    mods_txt = GAME_MODS_TXT.read_text(encoding="utf-8", errors="replace")
    assert re.search(r"^\s*RoNVoicePTBR\s*:\s*1\b", mods_txt, re.MULTILINE)
    if GAME_STALE_MOD_DIR.exists():
        assert sha256_tree(GAME_STALE_MOD_DIR) == sha256_tree(UE4SS_MOD_DIR)


def test_t3_14_f2_f10_config_requirements_install_ps1_readme_sync() -> None:
    cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
    reqs = REQUIREMENTS_TXT.read_text(encoding="utf-8").lower()
    ps1 = INSTALL_PS1.read_text(encoding="utf-8")
    readme = README_MD.read_text(encoding="utf-8")

    assert "vosk" in reqs and "sounddevice" in reqs
    engine = str(cfg.get("engine", "")).strip().lower()
    if engine == "faster_whisper":
        assert "faster-whisper" in reqs, "requirements.txt missing faster-whisper for configured engine"
    assert "requirements.txt" in ps1
    assert "MajorVersion" in ps1 and "MinorVersion" in ps1 and "bUseUObjectArrayCache" in ps1
    assert "RoNVoicePTBR" in ps1
    model_name = Path(str(cfg["model_path"])).name
    assert model_name in ps1, (
        f"Configured primary model {model_name!r} not referenced/provisioned in install.ps1"
    )
    if cfg.get("vosk_model_path"):
        vosk_name = Path(str(cfg["vosk_model_path"])).name
        assert vosk_name in ps1, (
            f"Configured vosk fallback model {vosk_name!r} not referenced/provisioned in install.ps1"
        )
    for bank in ("Ctrl+F13", "Alt+F13", "Ctrl+Shift+F13"):
        assert bank in readme, f"README.md missing expanded modifier bank {bank}"
