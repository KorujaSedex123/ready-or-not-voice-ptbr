"""Pure-Python Windows ctypes SendInput dispatcher and focus/PTT helpers."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional, Sequence

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

VK_CODES: dict[str, int] = {
    "BACKSPACE": 0x08,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "SHIFT": 0x10,
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "ALT": 0x12,
    "MENU": 0x12,
    "CAPS": 0x14,
    "CAPSLOCK": 0x14,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "SPACE": 0x20,
    "LSHIFT": 0xA0,
    "RSHIFT": 0xA1,
    "LCTRL": 0xA2,
    "RCTRL": 0xA3,
    "LALT": 0xA4,
    "RALT": 0xA5,
    "XBUTTON1": 0x05,
    "XBUTTON2": 0x06,
    "MOUSE4": 0x05,
    "MOUSE5": 0x06,
}

# Digits 0-9 (0x30-0x39)
for _d in range(10):
    VK_CODES[str(_d)] = 0x30 + _d

# Letters A-Z (0x41-0x5A)
for _c in range(ord("A"), ord("Z") + 1):
    VK_CODES[chr(_c)] = _c

# Function keys F1-F24 (0x70-0x87)
for _f in range(1, 25):
    VK_CODES[f"F{_f}"] = 0x70 + (_f - 1)


if sys.platform == "win32":
    ULONG_PTR = wintypes.WPARAM

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.SendInput.argtypes = (
        wintypes.UINT,
        ctypes.POINTER(INPUT),
        ctypes.c_int,
    )
    _user32.SendInput.restype = wintypes.UINT
    _user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
    _user32.MapVirtualKeyW.restype = wintypes.UINT
    _user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
    _user32.GetAsyncKeyState.restype = wintypes.SHORT
    _user32.GetForegroundWindow.argtypes = ()
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    )
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    _kernel32.OpenProcess.argtypes = (
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    )
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:  # pragma: no cover - non-Windows fallback for static/unit checks
    _user32 = None
    _kernel32 = None


def resolve_vk(key_name: str) -> int:
    """Resolve a key name (e.g. 'F13', 'Shift', 'v') to its Windows VK code."""
    normalized = key_name.strip().upper()
    if normalized not in VK_CODES:
        raise ValueError(f"Unsupported key name: {key_name!r}")
    return VK_CODES[normalized]


def parse_key_combo(combo: str) -> tuple[list[int], int]:
    """Parse a key combo like 'Shift+F14' into (modifier_vks, main_vk)."""
    if not combo or not combo.strip():
        raise ValueError(f"Empty key combo: {combo!r}")
    parts = [p.strip() for p in combo.split("+")]
    if any(not p for p in parts):
        raise ValueError(f"Invalid key combo: {combo!r}")
    modifiers = [resolve_vk(p) for p in parts[:-1]]
    main_vk = resolve_vk(parts[-1])
    return modifiers, main_vk


def _make_key_input(vk: int, key_up: bool = False) -> INPUT:
    scan = _user32.MapVirtualKeyW(vk, 0) if _user32 is not None else 0
    flags = KEYEVENTF_KEYUP if key_up else 0
    ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=ki))


def _send_inputs(inputs: list[INPUT]) -> int:
    if _user32 is None:
        raise RuntimeError("SendInput is only supported on Windows.")
    arr = (INPUT * len(inputs))(*inputs)
    sent = _user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        err = ctypes.get_last_error()
        raise OSError(err, f"SendInput sent {sent}/{len(inputs)} events")
    return sent


def send_key_combo(combo: str, hold_ms: int = 50) -> None:
    """Press and release a key or modifier+key combo (e.g. 'Shift+F14')."""
    modifiers, main_vk = parse_key_combo(combo)

    down_events = [_make_key_input(vk, key_up=False) for vk in modifiers]
    down_events.append(_make_key_input(main_vk, key_up=False))
    _send_inputs(down_events)

    if hold_ms > 0:
        time.sleep(hold_ms / 1000.0)

    up_events = [_make_key_input(main_vk, key_up=True)]
    up_events.extend(_make_key_input(vk, key_up=True) for vk in reversed(modifiers))
    _send_inputs(up_events)


def send_key_sequence(
    combos: Sequence[str],
    hold_ms: int = 50,
    inter_key_delay_ms: int = 60,
) -> None:
    """Dispatch a sequence of key combos in order with a short delay between them."""
    for idx, combo in enumerate(combos):
        if idx > 0 and inter_key_delay_ms > 0:
            time.sleep(inter_key_delay_ms / 1000.0)
        send_key_combo(combo, hold_ms=hold_ms)


def get_foreground_process_name() -> Optional[str]:
    """Return the stem name of the foreground window's executable, or None."""
    if _user32 is None or _kernel32 is None:
        return None
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return None

    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None

    handle = _kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value
    )
    if not handle:
        return None

    try:
        buf_len = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(buf_len.value)
        if _kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(buf_len)
        ):
            return Path(buf.value).stem
        return None
    finally:
        _kernel32.CloseHandle(handle)


def is_target_focused(target_process: Optional[str]) -> bool:
    """Check whether the foreground window belongs to target_process."""
    if not target_process:
        return True
    proc_name = get_foreground_process_name()
    if not proc_name:
        return False
    return target_process.lower() in proc_name.lower()


def is_key_pressed(key_name: str) -> bool:
    """Return True if the specified key is currently held down."""
    if _user32 is None:
        return False
    vk = resolve_vk(key_name)
    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)
