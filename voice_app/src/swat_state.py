"""Reads and translates live SWAT bot loadout snapshots exported by UE4SS Lua."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

_ITEM_LABEL_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("flashbang", "ninebang"), "Flashbang"),
    (("csgas", "cs_gas", "gas"), "Gás CS"),
    (("stinger", "stingball"), "Stinger"),
    (("c2", "explosive"), "Explosivo C2"),
    (("doorjam", "wedge"), "Calço (Wedge)"),
    (("ram", "battering"), "Aríete"),
    (("breachingshotgun", "breach_shotgun"), "Escopeta de Invasão"),
    (("optiwand", "mirrorgun"), "Optiwand (Espelho)"),
    (("shield",), "Escudo Balístico"),
    (("taser",), "Taser"),
    (("ocspray", "pepperspray"), "Spray de Pimenta"),
    (("pepperball",), "Pepperball"),
    (("beanbag",), "Beanbag"),
    (("lockpick", "multitool"), "Gazua"),
    (("chemlight",), "Bastão Luminoso"),
    (("zipcuff",), "Algemas"),
)


_LONG_TACTICAL_LABELS: frozenset[str] = frozenset(
    {
        "Escopeta de Invasão",
        "Optiwand (Espelho)",
        "Aríete",
        "Escudo Balístico",
    }
)


def default_swat_status_path() -> Path:
    tmp = os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir()
    return Path(tmp) / "ron_swat_status.json"


def translate_item_name(raw_name: str) -> Optional[str]:
    """Map an internal UE5 item FullName/class to a concise PT-BR tactical label."""
    low = (raw_name or "").lower()
    if not low:
        return None
    for patterns, label in _ITEM_LABEL_RULES:
        if any(p in low for p in patterns):
            return label
    return None


def _clean_weapon_name(raw_name: str) -> str:
    low = (raw_name or "").strip()
    if not low:
        return ""
    # Extract short class/object token from UE FullName (e.g. "Weapon_ARN18_C /Game/..." -> "ARN18")
    token = low.split()[0].split(".")[-1]
    for prefix in ("Primary_", "Secondary_", "Weapon_", "Rifle_", "SMG_", "Shotgun_"):
        if token.startswith(prefix):
            token = token[len(prefix):]
    if token.endswith("_C"):
        token = token[:-2]
    return token.replace("_", " ").strip()


def load_squad_state(
    status_path: Optional[Path | str] = None,
    max_age_seconds: float = 30.0,
) -> dict[str, Any]:
    """Load live SWAT bot loadout from %TEMP%/ron_swat_status.json."""
    path = Path(status_path) if status_path else default_swat_status_path()
    if not path.is_file():
        return {
            "available": False,
            "message": "Entre em uma missão Single Player para ver o equipamento dos bots.",
            "officers": [],
            "totals": {},
            "queued": [],
            "objectives": [],
        }

    try:
        age = time.time() - path.stat().st_mtime
        if max_age_seconds > 0 and age > max_age_seconds:
            return {
                "available": False,
                "message": "Aguardando missão ativa no Ready or Not...",
                "officers": [],
                "totals": {},
                "queued": [],
                "objectives": [],
            }
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {
            "available": False,
            "message": "Lendo dados do esquadrão...",
            "officers": [],
            "totals": {},
            "queued": [],
            "objectives": [],
        }

    officers_out: list[dict[str, Any]] = []
    totals: dict[str, int] = {}

    for off in raw.get("officers", []):
        grouped: dict[str, int] = {}
        for item in off.get("items", []):
            label = translate_item_name(str(item.get("name", "")))
            if not label:
                continue
            qty = max(1, int(item.get("qty", 1)))
            grouped[label] = grouped.get(label, 0) + qty
            totals[label] = totals.get(label, 0) + qty

        sorted_items = [{"label": lbl, "qty": q} for lbl, q in sorted(grouped.items())]
        long_tactical = next(
            (lbl for lbl in sorted(grouped.keys()) if lbl in _LONG_TACTICAL_LABELS),
            "NENHUM",
        )
        officers_out.append(
            {
                "callsign": str(off.get("callsign", "Bot")),
                "name": str(off.get("name", "")).strip(),
                "trait": str(off.get("trait", "")).strip(),
                "primary_weapon": _clean_weapon_name(str(off.get("primary", ""))),
                "team": str(off.get("team", "Blue")),
                "dead": bool(off.get("dead", False)),
                "long_tactical": long_tactical,
                "items": sorted_items,
            }
        )

    queued_out = [
        {"team": str(q.get("team", "")), "label": str(q.get("label", ""))}
        for q in raw.get("queued", [])
        if q.get("label")
    ]
    objectives_out = [
        {"name": str(o.get("name", "")), "completed": bool(o.get("completed", False))}
        for o in raw.get("objectives", [])
        if o.get("name")
    ]

    return {
        "available": True,
        "active_team": str(raw.get("active_team", "Gold")),
        "officers": officers_out,
        "totals": dict(sorted(totals.items())),
        "queued": queued_out,
        "objectives": objectives_out,
    }
