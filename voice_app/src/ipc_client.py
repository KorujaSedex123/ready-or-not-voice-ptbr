"""Direct atomic file-IPC client for sending commands straight to UE4SS Lua without keybinds."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

from .parser import ParsedCommand


def default_command_path() -> Path:
    tmp = os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir()
    return Path(tmp) / "ron_voice_cmd.txt"


def is_queued_command(parsed: ParsedCommand) -> bool:
    """Return True when ParsedCommand includes the queue-arming key ('F17') before the action."""
    if parsed.action in {"select_team", "hold", "execute_queued", "clear_queued", "yell_compliance"}:
        return False
    if parsed.team is not None:
        return len(parsed.keys) >= 3 and parsed.keys[1] == "F17"
    return len(parsed.keys) >= 2 and parsed.keys[0] == "F17"


def send_direct_command(
    team: Optional[str],
    action: str,
    queued: bool = False,
    cmd_path: Optional[Path | str] = None,
) -> Path:
    """Write '<team|none>|<1|0>|<action>' atomically, preserving any unconsumed lines."""
    target = Path(cmd_path) if cmd_path else default_command_path()
    tmp_path = target.with_suffix(".tmp")
    team_tok = team if team in ("gold", "blue", "red") else "none"
    q_tok = "1" if queued else "0"
    line = f"{team_tok}|{q_tok}|{action}\n"
    target.parent.mkdir(parents=True, exist_ok=True)

    existing_lines: list[str] = []
    if target.exists():
        try:
            raw = target.read_text(encoding="utf-8")
            existing_lines = [ln for ln in raw.splitlines() if ln.strip()]
        except OSError:
            existing_lines = []

    payload = "\n".join(existing_lines) + ("\n" if existing_lines else "") + line
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, target)
    return target
