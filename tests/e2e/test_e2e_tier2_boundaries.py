"""Tier 2 E2E Tests: Boundary & Corner Cases (F1-F10, 60 tests).

Self-contained Boundary Value Analysis (BVA) and negative tests covering
F1-F6 (36 tests) and F7-F10 (24 tests), 100% offline.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import re
import struct
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional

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
from src.parser import CommandParser, normalize_text  # noqa: E402

CONFIG_JSON = VOICE_APP_DIR / "config.json"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"
MODEL_DIR = VOICE_APP_DIR / "models" / "vosk-model-small-pt-0.3"
INSTALL_PS1 = ROOT_DIR / "install.ps1"
README_MD = ROOT_DIR / "README.md"

UE4SS_MOD_DIR = ROOT_DIR / "ue4ss" / "Mods" / "RoNVoicePTBR"
ENABLED_TXT = UE4SS_MOD_DIR / "enabled.txt"
MAIN_LUA = UE4SS_MOD_DIR / "Scripts" / "main.lua"
COMMANDS_LUA = UE4SS_MOD_DIR / "Scripts" / "commands.lua"

GAME_WIN64_DIR = Path(r"D:\SteamLibrary\steamapps\common\Ready Or Not\ReadyOrNot\Binaries\Win64")
GAME_MOD_DIR = GAME_WIN64_DIR / "Mods" / "RoNVoicePTBR"
GAME_MODS_TXT = GAME_WIN64_DIR / "Mods" / "mods.txt"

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
]


# ---------------------------------------------------------------------------
# Inline Compatibility & Boundary Helpers
# ---------------------------------------------------------------------------

def _cmd_id(parsed: Any) -> Optional[str]:
    if parsed is None:
        return None
    cid = getattr(parsed, "command_id", None)
    return cid if cid is not None else getattr(parsed, "action", None)


def _cmd_score(parsed: Any) -> float:
    return float(parsed.confidence) if hasattr(parsed, "confidence") else float(parsed.score)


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
    def __init__(self, fail_send: bool = False) -> None:
        self.batches: list[list[tuple[int, int, int]]] = []
        self.fail_send = fail_send

    def MapVirtualKeyW(self, vk: int, map_type: int) -> int:
        return vk & 0xFF

    def SendInput(self, count: int, arr_ptr: Any, struct_size: int) -> int:
        assert struct_size == ctypes.sizeof(win_input.INPUT)
        if self.fail_send:
            return 1 if count > 1 else 0
        batch: list[tuple[int, int, int]] = []
        for idx in range(count):
            ki = arr_ptr[idx].union.ki
            batch.append((int(ki.wVk), int(ki.wScan), int(ki.dwFlags)))
        self.batches.append(batch)
        return count

    def GetAsyncKeyState(self, vk: int) -> int:
        return 0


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


# ---------------------------------------------------------------------------
# Pure-Python Lua 5.4 Lexer, Syntax Validator & Extractor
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
    return None if pos == -1 else pos + len(closer)


def tokenize_lua(source: str) -> tuple[list[tuple[str, str, int]], list[str]]:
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
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            eq_count = _match_long_bracket_open(source, i + 2)
            if eq_count is not None:
                start_line = line
                end_pos = _find_long_bracket_close(source, i + 4 + eq_count, eq_count)
                if end_pos is None:
                    errors.append(f"Line {start_line}: unterminated long comment")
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
                start_line = line
                end_pos = _find_long_bracket_close(source, i + 2 + eq_count, eq_count)
                if end_pos is None:
                    errors.append(f"Line {start_line}: unterminated long string")
                    break
                tokens.append(("STRING", source[i:end_pos], start_line))
                line += source[i:end_pos].count("\n")
                i = end_pos
                continue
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
    matching_delim = {")": "(", "}": "{", "]": "["}
    for kind, val, line in tokens:
        if kind == "SYM" and val in ("(", "{", "["):
            delim_stack.append((val, line))
        elif kind == "SYM" and val in (")", "}", "]"):
            if not delim_stack or delim_stack[-1][0] != matching_delim[val]:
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
                if not block_stack:
                    errors.append(f"Line {line}: unexpected 'end'")
                else:
                    top_kind, awaiting, top_ln = block_stack[-1]
                    if top_kind == "repeat" or awaiting:
                        errors.append(f"Line {line}: invalid 'end' for {top_kind} at line {top_ln}")
                    else:
                        block_stack.pop()
    for d, ln in delim_stack:
        errors.append(f"EOF: unclosed {d!r} at line {ln}")
    for bk, _, ln in block_stack:
        errors.append(f"EOF: unclosed {bk!r} at line {ln}")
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
            mod_order = {"CONTROL": 0, "SHIFT": 1, "ALT": 2}
            ordered_mods = sorted(modifiers, key=lambda m: (mod_order.get(m, 99), m))
            combo = "+".join([mod_prefix_map.get(m, m) for m in ordered_mods] + [key_name]) if ordered_mods else key_name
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
    depth = 0
    awaiting_do = False
    out: list[tuple[str, str, int]] = []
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
# Feature F1 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f1_01_minimal_contrasting_accent_pairs_disambiguated() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    grammar_joined = " ".join(parser.get_grammar_phrases())

    for accented_word in ("calçar", "gás", "área", "polícia", "mãos"):
        assert accented_word in grammar_joined, f"Expected accented {accented_word!r} in Vosk grammar"
        assert vosk._c.vosk_model_find_word(model._handle, accented_word.encode("utf-8")) != -1

    pairs = [
        ("calçar porta", "calcar porta", "wedge_door"),
        ("joga gás", "joga gas", "deploy_gas"),
        ("polícia", "policia", "yell_compliance"),
        ("mãos na cabeça", "maos na cabeca", "yell_compliance"),
    ]
    for acc, unacc, exp_id in pairs:
        r_acc = parser.parse(acc)
        r_unacc = parser.parse(unacc)
        assert r_acc is not None and r_unacc is not None
        assert _cmd_id(r_acc) == _cmd_id(r_unacc) == exp_id
        assert r_acc.keys == r_unacc.keys


def test_e2e_t2_f1_02_hyphenated_clitics_not_oov() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    grammar_phrases = parser.get_grammar_phrases()
    assert not any("-" in ph for ph in grammar_phrases), (
        f"Hyphenated OOV tokens present in grammar: {[p for p in grammar_phrases if '-' in p]}"
    )
    for clitic, exp_id in [("rendam-se", "yell_compliance"), ("sigam-me", "fall_in"), ("movam-se", "move_to")]:
        res = parser.parse(clitic)
        assert res is not None and _cmd_id(res) == exp_id


def test_e2e_t2_f1_03_empty_and_unk_only_grammar_boundary() -> None:
    parser = CommandParser({"teams": {}, "commands": {}})
    phrases = parser.get_grammar_phrases()
    assert phrases == ["[unk]"]
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    rec = vosk.KaldiRecognizer(model, 16000, json.dumps(phrases))
    assert rec is not None


def test_e2e_t2_f1_04_uppercase_and_mixed_case_unicode_nfd_nfc() -> None:
    nfc = "mãos na cabeça"
    nfd = unicodedata.normalize("NFD", nfc)
    mixed = "MÃOS na CaBeÇa"
    synthetic_data = {
        "teams": {},
        "commands": {
            "yell_compliance": {"keys": ["Shift+F24"], "vanilla_keys": ["F"], "phrases": [nfd, mixed]}
        },
    }
    parser = CommandParser(synthetic_data)
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    for ph in parser.get_grammar_phrases():
        if ph == "[unk]":
            continue
        assert unicodedata.is_normalized("NFC", ph), f"Grammar phrase not NFC: {ph!r}"
        for tok in ph.split():
            assert vosk._c.vosk_model_find_word(model._handle, tok.encode("utf-8")) != -1, (
                f"Token {tok!r} OOV after case/NFD normalization"
            )
    r_nfc = parser.parse(nfc)
    r_nfd = parser.parse(nfd)
    r_mix = parser.parse(mixed)
    assert r_nfc is not None and _cmd_id(r_nfc) == _cmd_id(r_nfd) == _cmd_id(r_mix) == "yell_compliance"


def test_e2e_t2_f1_05_no_empty_or_whitespace_stubs_in_grammar() -> None:
    phrases = CommandParser.from_file(COMMANDS_JSON).get_grammar_phrases()
    assert all(isinstance(p, str) and p.strip() != "" for p in phrases)
    assert phrases.count("[unk]") == 1


def test_e2e_t2_f1_06_punctuation_inside_phrases_does_not_corrupt_vosk_grammar() -> None:
    parser = CommandParser(
        {
            "teams": {},
            "commands": {
                "yell_compliance": {
                    "keys": ["Shift+F24"],
                    "vanilla_keys": ["F"],
                    "phrases": ["Mãos na cabeça, polícia!"],
                },
                "wedge_door": {
                    "keys": ["F24"],
                    "vanilla_keys": ["Z", "8"],
                    "phrases": ["Calçar porta; rápido!"],
                },
            },
        }
    )
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(MODEL_DIR))
    for ph in parser.get_grammar_phrases():
        if ph == "[unk]":
            continue
        assert not re.search(r"[,;!?.\-]", ph), f"Punctuation leaked into grammar: {ph!r}"
        for tok in ph.split():
            assert vosk._c.vosk_model_find_word(model._handle, tok.encode("utf-8")) != -1


# ===========================================================================
# Feature F2 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f2_01_missing_model_path_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        recognizer_mod.VoiceRecognizer(model_path=tmp_path / "does_not_exist")


def test_e2e_t2_f2_02_low_amplitude_background_noise_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    rec = _make_vosk_recognizer(
        model_path=MODEL_DIR,
        sample_rate=16000,
        block_size=2000,
        grammar_phrases=parser.get_grammar_phrases(),
    )
    noise_block = struct.pack("<2000h", *([25, -25] * 1000))

    class _NoiseStream:
        def __init__(self, **kw: Any) -> None:
            self.kw = kw

        def __enter__(self) -> _NoiseStream:
            for _ in range(15):
                self.kw["callback"](noise_block, 2000, None, 0)
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _NoiseStream)
    emitted: list[str] = []
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return rec._audio_queue.empty() or polls > 50

    rec.run(on_text=emitted.append, stop_check=_stop)
    assert polls >= 15
    assert not any(parser.parse(t) for t in emitted if t and t != "[unk]")


def test_e2e_t2_f2_03_audio_callback_overflow_status_does_not_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rec = _make_vosk_recognizer(model_path=MODEL_DIR, sample_rate=16000, block_size=2000)

    class _OverflowStream:
        def __init__(self, **kw: Any) -> None:
            self.kw = kw

        def __enter__(self) -> _OverflowStream:
            self.kw["callback"](b"\x00\x00" * 2000, 2000, None, "input overflow")
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _OverflowStream)
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return rec._audio_queue.empty() or polls > 10

    rec.run(on_text=lambda _t: None, stop_check=_stop)
    assert polls >= 1, "VoiceRecognizer.run did not enter polling loop"


def test_e2e_t2_f2_04_ptt_immediate_release_within_single_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rec = _make_vosk_recognizer(model_path=MODEL_DIR, sample_rate=16000, block_size=2000)
    states = iter([True, False])
    monkeypatch.setattr(recognizer_mod, "is_key_pressed", lambda _k: next(states, False))

    class _SingleBlockStream:
        def __init__(self, **kw: Any) -> None:
            self.kw = kw

        def __enter__(self) -> _SingleBlockStream:
            self.kw["callback"](b"\x00\x00" * 2000, 2000, None, 0)
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _SingleBlockStream)
    polls = 0

    def _stop() -> bool:
        nonlocal polls
        polls += 1
        return polls > 4

    rec.run(on_text=lambda _t: None, push_to_talk_key="v", stop_check=_stop)
    assert polls >= 1, "VoiceRecognizer.run did not enter polling loop"


def test_e2e_t2_f2_05_nonexistent_device_name_or_out_of_range_index_handled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sd,
        "query_devices",
        lambda *a, **kw: [{"name": "Mic Real", "max_input_channels": 1}],
    )

    for bad_dev in ("NonExistentMicXYZ", 999):
        with pytest.raises(ValueError):
            recognizer_mod.resolve_input_device(bad_dev, sample_rate=16000)

    class _ErrStream:
        def __init__(self, **kw: Any) -> None:
            raise sd.PortAudioError(f"Invalid device: {kw.get('device')}")

        def __enter__(self) -> _ErrStream:
            return self

        def __exit__(self, *a: Any) -> bool:
            return False

    monkeypatch.setattr(sd, "RawInputStream", _ErrStream)
    for bad_dev in ("NonExistentMicXYZ", 999):
        with pytest.raises(sd.PortAudioError):
            rec = _make_vosk_recognizer(model_path=MODEL_DIR, device=bad_dev)
            rec.run(on_text=lambda _t: None, stop_check=lambda: True)


def test_e2e_t2_f2_06_focus_gate_blocks_sendinput_when_game_unfocused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    _patch_winsound_noop(monkeypatch)
    parser = CommandParser.from_file(COMMANDS_JSON)
    cfg = {**json.loads(CONFIG_JSON.read_text(encoding="utf-8")), "require_focus": True, "confirm_beep": False}

    for fg in ("notepad", None):
        monkeypatch.setattr(win_input, "get_foreground_process_name", lambda f=fg: f)
        voice_main.handle_transcript("equipe azul reagrupar", parser, cfg, dry_run=False)
        out = capsys.readouterr().out
        assert "[IGNORADO]" in out
        assert not fake_user32.batches


# ===========================================================================
# Feature F3 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f3_01_empty_whitespace_punctuation_and_unk_only_inputs() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    for bad in ("", "   ", "\t\n", "...!?", "[unk]", "[unk] [unk]"):
        assert parser.parse(bad) is None, f"Expected None for {bad!r}"


def test_e2e_t2_f3_02_filler_only_utterance_returns_none() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    for filler in ("por favor agora", "ei oi ah entao", "manda o ele ali"):
        assert parser.parse(filler) is None, f"Filler-only {filler!r} false-matched!"


def test_e2e_t2_f3_03_unrelated_ptbr_speech_rejected_without_false_positive() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    for noise in (
        "quero pedir uma pizza",
        "bom dia tudo bem",
        "banana voadora",
        "que horas sao",
        "vou tomar agua",
    ):
        assert parser.parse(noise) is None, f"Unrelated speech {noise!r} false-matched!"


def test_e2e_t2_f3_04_unk_tokens_mixed_with_valid_command() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    cases = [
        ("[unk] equipe azul reagrupar [unk]", "blue", "fall_in"),
        ("[unk] invadir com flash", None, "breach_flash"),
        ("algemar [unk]", None, "restrain"),
    ]
    for text, exp_team, exp_id in cases:
        res = parser.parse(text)
        assert res is not None and res.team == exp_team and _cmd_id(res) == exp_id


def test_e2e_t2_f3_05_fuzzy_threshold_exact_boundary() -> None:
    low = CommandParser.from_file(COMMANDS_JSON, fuzzy_threshold=0.78)
    high = CommandParser.from_file(COMMANDS_JSON, fuzzy_threshold=0.96)
    res_low = low.parse("invadir com flsh")
    res_high = high.parse("invadir com flsh")
    assert res_low is not None and _cmd_id(res_low) == "breach_flash"
    assert res_high is None


def test_e2e_t2_f3_06_overlong_and_adversarial_symbol_input() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    gibberish = " ".join(["xptoqwert"] * 100)
    symbols = "@@@ ### $$$ " * 50
    t0 = time.perf_counter()
    assert parser.parse(gibberish) is None
    assert parser.parse(symbols) is None
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.1, f"Parser took too long ({elapsed:.3f}s) on adversarial long input"


# ===========================================================================
# Feature F4 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f4_01_zero_duplicate_phrases_across_different_commands() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    seen: dict[str, str] = {}
    dups: list[tuple[str, str, str]] = []
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            for ph in entry.get("phrases", []):
                norm = normalize_text(ph)
                owner = f"{sec}:{entry_id}"
                if norm in seen and seen[norm] != owner:
                    dups.append((norm, seen[norm], owner))
                else:
                    seen[norm] = owner
    assert not dups, f"Cross-command duplicate phrases detected: {dups}"


def test_e2e_t2_f4_02_no_empty_or_whitespace_only_phrases_in_json() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            phrases = entry.get("phrases", [])
            assert isinstance(phrases, list) and len(phrases) > 0
            for ph in phrases:
                assert isinstance(ph, str) and normalize_text(ph) != "", (
                    f"Empty/blank phrase in {sec}.{entry_id}: {ph!r}"
                )


def test_e2e_t2_f4_03_schema_backward_compatibility_preserved() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            assert len(_entry_keys(entry)) >= 1, f"Missing keys in {sec}.{entry_id}"
            assert len(_entry_vanilla_keys(entry)) >= 1, f"Missing vanilla_keys in {sec}.{entry_id}"
            assert isinstance(entry.get("phrases"), list) and len(entry["phrases"]) >= 1


def test_e2e_t2_f4_04_short_single_word_phrases_do_not_cross_collide() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    parser = CommandParser(data)
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            for ph in entry.get("phrases", []):
                if len(normalize_text(ph).split()) == 1:
                    res = parser.parse(ph)
                    assert res is not None, f"1-word phrase {ph!r} failed to parse"
                    if sec == "teams":
                        assert res.team == entry_id and _cmd_id(res) == "select_team"
                    else:
                        assert _cmd_id(res) == entry_id
                    assert _cmd_score(res) >= 0.98


def test_e2e_t2_f4_05_utf8_encoding_and_no_mojibake() -> None:
    text = COMMANDS_JSON.read_text(encoding="utf-8", errors="strict")
    assert "\ufffd" not in text
    for bad in ("Ã£", "Ã§", "Ã©", "Ãª", "Ã³"):
        assert bad not in text, f"Mojibake marker {bad!r} found in commands_ptbr.json"


def test_e2e_t2_f4_06_team_plus_new_command_combinations_across_all_banks() -> None:
    parser = CommandParser.from_file(COMMANDS_JSON)
    teams = [("equipe ouro", "gold", "F13"), ("equipe azul", "blue", "F14"), ("equipe vermelha", "red", "F15")]
    cmds = [
        ("mover", "move_to", "F18"),
        ("invadir com flash", "breach_flash", "Shift+F14"),
        ("abrir a porta", "open_door", "Ctrl+F13"),
        ("alinhar na esquerda", "stack_up_left", "Alt+F15"),
        ("executar fila", "execute_queued", "Ctrl+Shift+F13"),
    ]
    for t_ph, t_id, t_key in teams:
        for c_ph, c_id, c_key in cmds:
            res = parser.parse(f"{t_ph} {c_ph}")
            assert res is not None
            assert res.team == t_id and _cmd_id(res) == c_id and res.keys == [t_key, c_key]


# ===========================================================================
# Feature F5 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f5_01_invalid_and_empty_key_combos_raise_value_error() -> None:
    for bad in ("", "   ", "+", "F0", "F25", "Ctrl+UNKNOWN_KEY"):
        with pytest.raises(ValueError):
            win_input.parse_key_combo(bad)


def test_e2e_t2_f5_02_case_insensitivity_and_whitespace_in_combos() -> None:
    assert win_input.parse_key_combo(" ctrl + shift + f13 ") == ([0x11, 0x10], 0x7C)
    assert win_input.parse_key_combo("CONTROL+F15") == ([0x11], 0x7E)
    assert win_input.parse_key_combo("alt+f24") == ([0x12], 0x87)


def test_e2e_t2_f5_03_zero_hold_and_zero_inter_key_delay_skip_sleep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    sleeps: list[float] = []
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input.time, "sleep", sleeps.append)

    win_input.send_key_sequence(["F13", "Ctrl+F13"], hold_ms=0, inter_key_delay_ms=0)
    assert sleeps == []
    assert len(fake_user32.batches) == 4


def test_e2e_t2_f5_04_empty_key_sequence_is_safe_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    win_input.send_key_sequence([])
    assert fake_user32.batches == []


def test_e2e_t2_f5_05_partial_sendinput_failure_raises_oserror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_user32 = _FakeUser32(fail_send=True)
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    with pytest.raises(OSError, match=r"SendInput sent 1/3 events"):
        win_input.send_key_combo("Ctrl+Shift+F13", hold_ms=0)


def test_e2e_t2_f5_06_non_windows_user32_none_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(win_input, "_user32", None)
    with pytest.raises(RuntimeError):
        win_input.send_key_combo("F13")
    assert win_input.get_foreground_process_name() is None
    assert win_input.is_target_focused("ReadyOrNot") is False
    assert win_input.is_key_pressed("V") is False


# ===========================================================================
# Feature F6 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f6_01_missing_config_file_fails_cleanly(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "src.main", "--dry-run", "--config", str(tmp_path / "missing.json")],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0


def test_e2e_t2_f6_02_missing_commands_file_fails_cleanly(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "src.main", "--dry-run", "--commands", str(tmp_path / "missing_cmds.json")],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0


def test_e2e_t2_f6_03_malformed_json_config_fails_cleanly(tmp_path: Path) -> None:
    bad_cfg = tmp_path / "bad.json"
    bad_cfg.write_text("{not valid json", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "src.main", "--dry-run", "--config", str(bad_cfg)],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0
    assert "JSONDecodeError" in proc.stderr


def test_e2e_t2_f6_04_missing_model_path_returns_exit_code_1_with_erro_stderr(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg_bad_model.json"
    cfg.write_text(json.dumps({"model_path": str(tmp_path / "no_such_model")}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "src.main", "--dry-run", "--config", str(cfg)],
        cwd=str(VOICE_APP_DIR),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 1
    assert "[ERRO]" in proc.stderr


def test_e2e_t2_f6_05_handle_transcript_ignores_empty_and_unk_silently(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    parser = CommandParser.from_file(COMMANDS_JSON)
    cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
    for text in ("", "[unk]"):
        voice_main.handle_transcript(text, parser, cfg, dry_run=False)
    assert capsys.readouterr().out == ""
    assert fake_user32.batches == []


def test_e2e_t2_f6_06_confirm_beep_disabled_and_keyboard_interrupt_exit_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    beep_calls: list[Any] = []
    monkeypatch.setattr(voice_main, "play_beep", lambda f, d: beep_calls.append((f, d)))
    fake_user32 = _FakeUser32()
    monkeypatch.setattr(win_input, "_user32", fake_user32)
    monkeypatch.setattr(win_input, "get_foreground_process_name", lambda: "ReadyOrNot-Win64-Shipping")
    monkeypatch.setattr(win_input.time, "sleep", lambda _s: None)

    parser = CommandParser.from_file(COMMANDS_JSON)
    cfg = {**json.loads(CONFIG_JSON.read_text(encoding="utf-8")), "confirm_beep": False, "require_focus": True}
    voice_main.handle_transcript("azul reagrupar", parser, cfg, dry_run=False)
    assert beep_calls == []

    monkeypatch.setattr(
        recognizer_mod.VoiceRecognizer,
        "run",
        lambda self, **kw: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    rc = voice_main.main(["--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0 and "[SAINDO]" in out


# ===========================================================================
# Feature F7 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f7_01_zero_and_near_zero_location_boundary() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    scope_body = _collect_function_with_local_helpers(raw, "resolve_context", is_local=False)
    has_xyz = all(re.search(rf"\b{ax}\b", scope_body) for ax in ("X", "Y", "Z"))
    has_zero_check = (
        "== 0" in scope_body
        or "~= 0" in scope_body
        or re.search(r"\bmath\s*\.\s*abs\b", scope_body) is not None
    )
    assert has_xyz and has_zero_check, "resolve_context (or its location helper) must check all 3 axes X, Y, Z for zero origin"
    # Must not reject valid axis-aligned coordinates like {0, 0, 150}
    assert re.search(r"\bnot\s*\([^)]*\bX\b[^)]*\bor\b[^)]*\bY\b", scope_body) is None, (
        "resolve_context must not reject valid locations where only one or two axes are 0"
    )
    assert re.search(r"\bX\b[^;]*?(?:==\s*0|<\s*[0-9.e-]+)[^;]*?\bor\b[^;]*?\bY\b", scope_body) is None, (
        "resolve_context must not use OR on zero-equality checks across X/Y/Z"
    )
    assert re.search(r"\band\b", scope_body) or re.search(
        r"(?:~=\s*0|>\s*[0-9.e-]+)[^;]*\bor\b[^;]*\bY\b", scope_body
    ), "Expected AND conjunction (or De Morgan ~= / > OR) across X, Y, Z zero-origin check"


def test_e2e_t2_f7_02_non_door_actor_name_boundaries() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    no_comments = strip_lua_comments(raw)
    body = extract_lua_function_body(no_comments, "is_door_actor", is_local=True)
    assert "/Script/ReadyOrNot.Door" in no_comments and "IsA" in body
    bare_find = re.search(
        r'(?:string\s*\.\s*find\s*\([^,]+|:\s*find\s*\()\s*["\']Door["\']\s*(?:,|\))',
        no_comments,
    )
    has_non_door_guard = any(
        k in no_comments
        for k in ("DoorFrame", "DoorJam", "Outdoor", "Doorway", "DoorClass", "ADoor", "BP_Door", '"Frame"', "'Frame'", '"Jam"', "'Jam'")
    )
    assert bare_find is None or has_non_door_guard, (
        "is_door_actor must exclude non-door substrings like DoorFrame/DoorJam/Outdoor"
    )


def test_e2e_t2_f7_03_invalid_or_unknown_team_id_boundary() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    sel_body = extract_lua_function_body(raw, "select_team", is_local=False)
    assert "TeamNames" in sel_body and "== nil" in sel_body
    # Sync helper must also validate against TeamNames before updating active_team
    assert re.search(r"M\.TeamNames\s*\[\s*\w+\s*\]\s*~=\s*nil|TeamNames\s*\[\s*team", raw)


def test_e2e_t2_f7_04_missing_optional_ue4ss_globals_boundary() -> None:
    main_text = MAIN_LUA.read_text(encoding="utf-8")
    cmds_text = COMMANDS_LUA.read_text(encoding="utf-8")
    assert 'type(ExecuteInGameThread) == "function"' in main_text or "type ( ExecuteInGameThread ) ==" in strip_lua_comments_and_strings(main_text)
    assert "pcall(require" in cmds_text or "pcall ( require" in strip_lua_comments_and_strings(cmds_text)
    assert 'type(CreateInvalidObject) == "function"' in cmds_text


def test_e2e_t2_f7_05_zero_raw_unguarded_uobject_calls() -> None:
    unguarded = find_unguarded_ue4ss_calls(COMMANDS_LUA.read_text(encoding="utf-8"))
    assert not unguarded, f"Unguarded engine calls outside active pcall(...): {unguarded}"


def test_e2e_t2_f7_06_pcall_error_diagnostic_non_empty() -> None:
    raw = COMMANDS_LUA.read_text(encoding="utf-8")
    safe_call_body = extract_lua_function_body(raw, "safe_call", is_local=True)
    assert "log_err" in safe_call_body and "fn_name" in safe_call_body and "tostring" in safe_call_body
    assert "[RoNVoicePTBR] [ERROR]" in raw


# ===========================================================================
# Feature F8 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f8_01_no_forbidden_modifier_aliases_or_out_of_range_keys() -> None:
    text = MAIN_LUA.read_text(encoding="utf-8")
    assert re.search(r"\bModifierKey\s*\.\s*CTRL\b", strip_lua_comments_and_strings(text)) is None, (
        "Forbidden ModifierKey.CTRL found (must be ModifierKey.CONTROL)"
    )
    binds = parse_lua_keybinds(text)
    valid_keys = {f"F{n}" for n in range(13, 25)}
    valid_mods = {"SHIFT", "CONTROL", "ALT"}
    for b in binds:
        assert b["key"] in valid_keys, f"Out-of-range key {b['key']} at line {b['line']}"
        assert set(b["modifiers"]).issubset(valid_mods), (
            f"Invalid ModifierKey {b['modifiers']} at line {b['line']}"
        )


def test_e2e_t2_f8_02_ctrl_shift_boundary_no_extra_multi_mod_collisions() -> None:
    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    two_mod = [b for b in binds if len(b["modifiers"]) == 2]
    three_plus = [b for b in binds if len(b["modifiers"]) >= 3]
    expected_two_mod = {f"Ctrl+Shift+F{n}" for n in range(13, 25)} | {
        f"Shift+Alt+F{n}" for n in range(13, 23)
    }
    assert {b["combo"] for b in two_mod} == expected_two_mod
    assert three_plus == []


def test_e2e_t2_f8_03_no_orphan_handlers_or_undefined_references() -> None:
    binds = parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))
    referenced = {b["handler"] for b in binds if b["handler"]}
    defined = set(re.findall(r"function\s+M\.(\w+)\s*\(", COMMANDS_LUA.read_text(encoding="utf-8")))
    assert referenced - defined == set(), f"Undefined handlers in main.lua: {referenced - defined}"
    expected_handlers = {r[5] for r in CANONICAL_50_CONTRACT}
    assert expected_handlers - defined == set(), f"Missing canonical handlers in commands.lua: {expected_handlers - defined}"


def test_e2e_t2_f8_04_team_id_mapping_boundary_values() -> None:
    cmds_raw = COMMANDS_LUA.read_text(encoding="utf-8")
    assert re.search(r"GOLD\s*=\s*5\b", cmds_raw)
    assert re.search(r"BLUE\s*=\s*2\b", cmds_raw)
    assert re.search(r"RED\s*=\s*1\b", cmds_raw)
    assert re.search(r"GOLD\s*=\s*0\b", cmds_raw) is None

    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    for combo, team_const, team_num in [("F13", "GOLD", "5"), ("F14", "BLUE", "2"), ("F15", "RED", "1")]:
        cb = binds[combo]["callback_text"]
        assert team_const in cb or team_num in cb


def test_e2e_t2_f8_05_non_empty_handler_implementations() -> None:
    cmds_raw = COMMANDS_LUA.read_text(encoding="utf-8")
    tactical_handlers = sorted({r[5] for r in CANONICAL_50_CONTRACT if not r[2]})
    assert len(tactical_handlers) == 47
    for fn in tactical_handlers:
        body = extract_lua_function_body(cmds_raw, fn, is_local=False)
        assert any(
            kw in body
            for kw in ("safe_call", "call_variants", "pcall", "breach_and_clear", "deploy_grenade", "stack_up", "fall_in")
        ), f"Handler M.{fn} appears to be an empty stub: {body}"


def test_e2e_t2_f8_06_enabled_txt_and_startup_banner_consistency() -> None:
    assert ENABLED_TXT.is_file() and ENABLED_TXT.stat().st_size == 0
    main_text = MAIN_LUA.read_text(encoding="utf-8")
    assert "Loaded 24" not in main_text
    assert "50" in main_text or "keybind" in main_text.lower()


# ===========================================================================
# Feature F9 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f9_01_lua_validator_rejects_unbalanced_blocks() -> None:
    bad_snippets = [
        "function f() if true then",
        "function f() end end",
        "repeat local x = 1",
        "local x = 1 until true",
        "if a then local x = 1 else",
    ]
    for snip in bad_snippets:
        ok, errs = validate_lua_syntax(snip)
        assert not ok and errs, f"Validator failed to reject unbalanced Lua: {snip!r}"


def test_e2e_t2_f9_02_lua_validator_rejects_unbalanced_delimiters() -> None:
    bad_snippets = [
        "local t = {1, 2",
        "call(a, b))",
        "local x = a[1}",
        "RegisterKeyBind(Key.F13, { ModifierKey.SHIFT, function() end)",
    ]
    for snip in bad_snippets:
        ok, errs = validate_lua_syntax(snip)
        assert not ok and errs, f"Validator failed to reject delimiter error: {snip!r}"


def test_e2e_t2_f9_03_lua_validator_rejects_unterminated_strings_and_long_brackets() -> None:
    bad_snippets = [
        'local s = "abc\\"',
        "local s = 'abc",
        "local s = [[unclosed",
        "--[[ unclosed comment",
        "local s = [=[ mismatch ]]",
    ]
    for snip in bad_snippets:
        ok, errs = validate_lua_syntax(snip)
        assert not ok and errs, f"Validator failed to reject unterminated literal/comment: {snip!r}"


def test_e2e_t2_f9_04_lua_validator_handles_empty_and_comment_only_boundary() -> None:
    for snip in ("", "   \n\t  ", "-- only comment\n--[[ block ]]"):
        ok, errs = validate_lua_syntax(snip)
        assert ok and errs == [], f"Valid empty/comment Lua failed: {errs}"


def test_e2e_t2_f9_05_sync_modifier_order_and_alias_normalization() -> None:
    assert set(win_input.parse_key_combo("Shift+Ctrl+F13")[0]) == set(
        win_input.parse_key_combo("Ctrl+Shift+F13")[0]
    )
    binds = {b["combo"]: b for b in parse_lua_keybinds(MAIN_LUA.read_text(encoding="utf-8"))}
    assert "Ctrl+Shift+F13" in binds and "Ctrl+Shift+F14" in binds


def test_e2e_t2_f9_06_commands_ptbr_json_no_duplicate_keys_or_empty_keys() -> None:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    all_keys: list[str] = []
    for sec in ("teams", "commands"):
        for entry_id, entry in data.get(sec, {}).items():
            keys = _entry_keys(entry)
            assert len(keys) == 1 and keys[0].strip() != "", f"Invalid keys in {sec}.{entry_id}: {keys}"
            all_keys.append(keys[0])
    assert len(all_keys) == len(set(all_keys)) == 70


# ===========================================================================
# Feature F10 Boundaries (6 Tests)
# ===========================================================================

def test_e2e_t2_f10_01_install_ps1_set_ini_setting_sandbox_execution(tmp_path: Path) -> None:
    ini_path = tmp_path / "UE4SS-settings.ini"
    ini_path.write_text("buseuobjectarraycache = true\r\nMajorVersion = 4", encoding="utf-8")

    ps_script = f"""
    $errs = $null; $toks = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', [ref]$toks, [ref]$errs)
    $fnAst = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Set-IniSetting' }}, $true) | Select-Object -First 1
    if (-not $fnAst) {{ throw "Set-IniSetting not found" }}
    Invoke-Expression $fnAst.Extent.Text
    Set-IniSetting -FilePath '{ini_path}' -Key 'bUseUObjectArrayCache' -Value 'false'
    Set-IniSetting -FilePath '{ini_path}' -Key 'MinorVersion' -Value '3'
    """
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps_script],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    updated = ini_path.read_text(encoding="utf-8-sig")
    assert "bUseUObjectArrayCache = false" in updated
    assert "MinorVersion = 3" in updated
    assert "MajorVersion = 4\r\nMinorVersion = 3" in updated or "MajorVersion = 4\nMinorVersion = 3" in updated


def test_e2e_t2_f10_02_game_folder_no_extra_or_orphaned_files() -> None:
    assert GAME_MOD_DIR.is_dir(), f"Game mod folder missing: {GAME_MOD_DIR}"
    repo_files = set(sha256_tree(UE4SS_MOD_DIR).keys())
    game_files = set(sha256_tree(GAME_MOD_DIR).keys())
    assert repo_files == game_files, (
        f"File mismatch: missing_in_game={repo_files - game_files}, extra_in_game={game_files - repo_files}"
    )


def test_e2e_t2_f10_03_enabled_txt_zero_byte_marker_parity() -> None:
    empty_sha256 = "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855"
    game_enabled = GAME_MOD_DIR / "enabled.txt"
    for p in (ENABLED_TXT, game_enabled):
        assert p.is_file(), f"Missing {p}"
        assert p.stat().st_size == 0, f"{p} is not 0 bytes (BOM or content injected)"
        assert hashlib.sha256(p.read_bytes()).hexdigest().upper() == empty_sha256


def test_e2e_t2_f10_04_readme_no_stale_24_key_restriction_or_missing_combos() -> None:
    readme = README_MD.read_text(encoding="utf-8")
    assert "Loaded 24" not in readme
    assert "24 comandos" not in readme.lower()
    for combo, *_ in CANONICAL_50_CONTRACT:
        assert combo in readme, f"README.md missing canonical combo {combo!r}"


def test_e2e_t2_f10_05_install_ps1_quoted_and_win64_direct_game_path_boundary(tmp_path: Path) -> None:
    game_root = tmp_path / "Ready Or Not"
    win64 = game_root / "ReadyOrNot" / "Binaries" / "Win64"
    win64.mkdir(parents=True)

    ps1_text = INSTALL_PS1.read_text(encoding="utf-8")
    assert "Win64Candidates" in ps1_text and "Trim('\"')" in ps1_text

    # Extract and execute the actual $GamePath normalization + $Win64Candidates + foreach block from install.ps1
    variants = [f'"{game_root}\\"', str(game_root / "ReadyOrNot"), str(win64)]
    for raw_input in variants:
        ps_cmd = f"""
        $errs = $null; $toks = $null
        $ast = [System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', [ref]$toks, [ref]$errs)
        if ($errs.Count -ne 0) {{ throw "Parse errors in install.ps1" }}
        $trimAst = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.AssignmentStatementAst] -and $n.Left.Extent.Text -eq '$GamePath' -and $n.Right.Extent.Text -match '\\.Trim\\(' }}, $true) | Select-Object -First 1
        $candAst = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.AssignmentStatementAst] -and $n.Left.Extent.Text -eq '$Win64Candidates' }}, $true) | Select-Object -First 1
        $dirAst = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.AssignmentStatementAst] -and $n.Left.Extent.Text -eq '$Win64Dir' -and $n.Right.Extent.Text -eq '$null' }}, $true) | Select-Object -First 1
        $loopAst = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.ForEachStatementAst] -and $n.Condition.Extent.Text -eq '$Win64Candidates' }}, $true) | Select-Object -First 1
        if (-not ($trimAst -and $candAst -and $dirAst -and $loopAst)) {{ throw "Failed to extract Win64Candidates logic from install.ps1" }}
        $GamePath = '{raw_input}'
        $snippet = @($trimAst.Extent.Text, $candAst.Extent.Text, $dirAst.Extent.Text, $loopAst.Extent.Text) -join "`n"
        Invoke-Expression $snippet
        Write-Output $Win64Dir
        """
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0, proc.stderr
        assert proc.stdout.strip().lower() == str(win64).lower(), (
            f"Path boundary {raw_input!r} resolved to {proc.stdout.strip()!r}, expected {str(win64)!r}"
        )


def test_e2e_t2_f10_06_mods_txt_no_duplicate_or_disabled_ronvoiceptbr() -> None:
    assert GAME_MODS_TXT.is_file(), f"Missing {GAME_MODS_TXT}"
    lines = GAME_MODS_TXT.read_text(encoding="utf-8", errors="replace").splitlines()
    matches = []
    for ln in lines:
        stripped = ln.strip()
        if not stripped or stripped.startswith(";"):
            continue
        m = re.match(r"^RoNVoicePTBR\s*:\s*(\d+)\s*$", stripped, re.IGNORECASE)
        if m:
            matches.append(m.group(1))
    assert matches == ["1"], f"Expected single enabled 'RoNVoicePTBR : 1' entry in mods.txt, got {matches}"
