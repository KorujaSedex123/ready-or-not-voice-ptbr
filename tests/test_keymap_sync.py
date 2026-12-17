"""Cross-check tests ensuring Python keymap matches UE4SS Lua keybinds."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
COMMANDS_JSON = ROOT_DIR / "voice_app" / "commands_ptbr.json"
UE4SS_MOD_DIR = ROOT_DIR / "ue4ss" / "Mods" / "RoNVoicePTBR"
ENABLED_TXT = UE4SS_MOD_DIR / "enabled.txt"
MAIN_LUA = UE4SS_MOD_DIR / "Scripts" / "main.lua"
COMMANDS_LUA = UE4SS_MOD_DIR / "Scripts" / "commands.lua"

# Matches RegisterKeyBind(Key.F13, ...) with optional { ModifierKey.X, ModifierKey.Y } table
_LUA_KEYBIND_RE = re.compile(
    r"RegisterKeyBind\(\s*Key\.(F\d+)\s*,\s*(?:\{([^}]*)\}\s*,)?\s*function\(\)([^\n]*)"
)
_MOD_LABEL = {"CONTROL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt"}
_MOD_ORDER = {"Ctrl": 0, "Shift": 1, "Alt": 2}

_LUA_FUNC_DEF_RE = re.compile(r"function\s+M\.(\w+)\s*\(")
_LUA_FUNC_CALL_RE = re.compile(r"commands\.(\w+)")


def _normalize(combo: str) -> str:
    parts = [p.strip() for p in combo.split("+")]
    canon = {"control": "Ctrl", "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt"}
    mods = sorted((canon[p.lower()] for p in parts[:-1]), key=_MOD_ORDER.get)
    return "+".join(mods + [parts[-1].upper()])


def _load_json_entries() -> dict[str, str]:
    data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
    entries: dict[str, str] = {}
    for section in ("teams", "commands"):
        for entry_id, entry in data.get(section, {}).items():
            keys = entry.get("keys", [])
            assert len(keys) == 1, f"Expected single UE4SS keybind in {entry_id}, got {keys}"
            combo = _normalize(keys[0])
            assert combo not in entries, f"Duplicate key {combo} ({entry_id} / {entries[combo]})"
            entries[combo] = entry_id
    return entries


def _load_json_keybinds() -> set[str]:
    return set(_load_json_entries())


def _load_lua_binds() -> dict[str, str]:
    """combo -> handler name (commands.<name>) from main.lua."""
    text = MAIN_LUA.read_text(encoding="utf-8")
    binds: dict[str, str] = {}
    for key_name, mods, body in _LUA_KEYBIND_RE.findall(text):
        labels = [_MOD_LABEL[m] for m in re.findall(r"ModifierKey\.(\w+)", mods or "")]
        combo = _normalize("+".join(labels + [key_name]))
        assert combo not in binds, f"Duplicate RegisterKeyBind for {combo}"
        handler = next(
            (h for h in _LUA_FUNC_CALL_RE.findall(body) if h not in {"Team", "BreachType", "GrenadeType"}),
            None,
        )
        binds[combo] = handler
    return binds


def _load_lua_keybinds() -> set[str]:
    return set(_load_lua_binds())


def test_ue4ss_mod_files_exist() -> None:
    assert ENABLED_TXT.is_file(), "ue4ss/Mods/RoNVoicePTBR/enabled.txt is missing"
    assert MAIN_LUA.is_file(), "ue4ss/Mods/RoNVoicePTBR/Scripts/main.lua is missing"
    assert COMMANDS_LUA.is_file(), "ue4ss/Mods/RoNVoicePTBR/Scripts/commands.lua is missing"


def test_keymap_exact_sync_between_python_and_lua() -> None:
    json_entries = _load_json_entries()
    lua_binds = _load_lua_binds()
    assert len(json_entries) == 70
    assert set(json_entries) == set(lua_binds), (
        f"json-only={set(json_entries) - set(lua_binds)}, lua-only={set(lua_binds) - set(json_entries)}"
    )
    defined = set(_LUA_FUNC_DEF_RE.findall(COMMANDS_LUA.read_text(encoding="utf-8")))
    for combo, entry_id in json_entries.items():
        if entry_id in ("gold", "blue", "red"):
            assert lua_binds[combo] == "select_team"
        else:
            assert lua_binds[combo] == entry_id, f"{combo}: json={entry_id} lua={lua_binds[combo]}"
            assert entry_id in defined, f"commands.lua lacks handler {entry_id}"


def test_win_input_can_send_every_keybind() -> None:
    import sys
    sys.path.insert(0, str(ROOT_DIR / "voice_app"))
    from src import win_input

    for combo in _load_json_keybinds():
        mods, main_vk = win_input.parse_key_combo(combo)
        assert 0x7C <= main_vk <= 0x87, f"{combo}: not an F13-F24 key"
        assert set(mods) <= {0x10, 0x11, 0x12}
        assert len(mods) == len(combo.split("+")) - 1


def test_main_lua_references_defined_commands() -> None:
    commands_text = COMMANDS_LUA.read_text(encoding="utf-8")
    main_text = MAIN_LUA.read_text(encoding="utf-8")

    defined_funcs = set(_LUA_FUNC_DEF_RE.findall(commands_text))
    referenced_funcs = {
        fn
        for fn in _LUA_FUNC_CALL_RE.findall(main_text)
        if fn not in {"Team", "BreachType", "GrenadeType"}
    }

    missing = referenced_funcs - defined_funcs
    assert not missing, f"main.lua calls undefined commands.lua functions: {missing}"


def test_lua_block_structure_balanced() -> None:
    """Basic structural check that Lua files have balanced block openers and 'end'."""
    for lua_path in (MAIN_LUA, COMMANDS_LUA):
        raw = lua_path.read_text(encoding="utf-8")
        # Strip block comments --[[ ... ]] and line comments -- ...
        no_block_comments = re.sub(r"--\[\[.*?\]\]", "", raw, flags=re.DOTALL)
        no_comments = re.sub(r"--[^\n]*", "", no_block_comments)
        # Strip string literals
        no_strings = re.sub(r'"(?:\\.|[^"\\])*"', '""', no_comments)

        openers = len(re.findall(r"\b(?:function|if|for|while)\b", no_strings))
        # 'do' can appear standalone or after for/while; count standalone 'do' only
        closers = len(re.findall(r"\bend\b", no_strings))
        assert openers == closers, (
            f"{lua_path.name} has unbalanced Lua blocks: openers={openers}, end={closers}"
        )

