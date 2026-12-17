"""Unit tests for live SWAT bot loadout parsing and UE4SS sync."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src.swat_state import load_squad_state, translate_item_name


def test_translate_item_name_maps_ue5_blueprints() -> None:
    assert translate_item_name("Grenade_Flashbang_V2_C /Game/...") == "Flashbang"
    assert translate_item_name("Grenade_CSGas_V2_C") == "Gás CS"
    assert translate_item_name("C2Explosive_C") == "Explosivo C2"
    assert translate_item_name("DoorJam_C") == "Calço (Wedge)"
    assert translate_item_name("Optiwand_C") == "Optiwand (Espelho)"
    assert translate_item_name("Taser_X26_C") == "Taser"
    assert translate_item_name("UnknownMesh_C") is None


def test_load_squad_state_missing_and_valid(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    res_missing = load_squad_state(missing)
    assert res_missing["available"] is False
    assert res_missing["officers"] == []

    snap = tmp_path / "ron_swat_status.json"
    snap.write_text(
        json.dumps(
            {
                "active_team": "Blue",
                "officers": [
                    {
                        "callsign": "Alpha",
                        "name": "LOPEZ, ANDRES",
                        "trait": "Intimidator",
                        "primary": "Weapon_ARN18_C /Game/...",
                        "team": "Blue",
                        "dead": False,
                        "items": [
                            {"name": "Grenade_Flashbang_V2_C", "qty": 3},
                            {"name": "Optiwand_C", "qty": 1},
                        ],
                    },
                    {
                        "callsign": "Charlie",
                        "team": "Red",
                        "dead": False,
                        "items": [
                            {"name": "C2Explosive_C", "qty": 2},
                            {"name": "DoorJam_C", "qty": 2},
                        ],
                    },
                ],
                "queued": [{"team": "Red", "label": "Breach C2"}],
                "objectives": [{"name": "Bring Order to Chaos", "completed": False}],
            }
        ),
        encoding="utf-8",
    )

    res = load_squad_state(snap, max_age_seconds=60.0)
    assert res["available"] is True
    assert res["active_team"] == "Blue"
    assert len(res["officers"]) == 2
    assert res["officers"][0]["callsign"] == "Alpha"
    assert res["officers"][0]["name"] == "LOPEZ, ANDRES"
    assert res["officers"][0]["trait"] == "Intimidator"
    assert res["officers"][0]["primary_weapon"] == "ARN18"
    assert res["officers"][0]["long_tactical"] == "Optiwand (Espelho)"
    assert res["totals"]["Flashbang"] == 3
    assert res["totals"]["Explosivo C2"] == 2
    assert res["totals"]["Calço (Wedge)"] == 2
    assert res["queued"] == [{"team": "Red", "label": "Breach C2"}]
    assert res["objectives"] == [{"name": "Bring Order to Chaos", "completed": False}]
