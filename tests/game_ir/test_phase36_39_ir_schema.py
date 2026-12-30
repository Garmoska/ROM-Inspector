"""Phase 36-39 (v0.19.0) Game IR schema, package and compatibility tests."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from game_ir.loader import (load_game_ir, schema_for_document, validate_game_ir,
                             validate_semantic_references)

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-36-39"
IR_PATH = PKG / "game_ir.json"
SRC_SCHEMA = REPO / "src/game_ir/schema/game-ir-0.19.schema.json"
PKG_SCHEMA = PKG / "schema/game-ir-0.19.schema.json"
V18 = REPO / "output/semantic-model-v2/phase-32-35/game_ir.json"
V18_SHA = "43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402"


def _ir():
    return json.loads(IR_PATH.read_text(encoding="utf-8"))


def test_v019_package_loads_and_validates():
    doc = load_game_ir(IR_PATH)
    ir = doc.data
    assert ir["ir_version"] == "0.19.0"
    assert ir["presentation"]["schema"] == "game-ir-presentation/0.19.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert schema_for_document(ir)["$id"].endswith("/0.19.0/game-ir.schema.json")


def test_v019_schema_copy_identical():
    assert SRC_SCHEMA.read_bytes() == PKG_SCHEMA.read_bytes()


def test_v019_requires_phase36_39_extension():
    ir = _ir()
    assert ir["extensions"]["phase36_39"]["base_ir_version"] == "0.18.0"
    bad = copy.deepcopy(ir)
    del bad["extensions"]["phase36_39"]
    assert any("phase36_39" in e for e in validate_semantic_references(bad))


def test_v019_minigame_definitions_complete():
    ir = _ir()
    mg = ir["extensions"]["phase36_39"]["minigames"]
    assert set(mg) == {"9", "10", "11", "13", "14"}
    expected_entry = {"9": "0x7B", "10": "0x7F", "11": "0x7C", "13": "0x7D", "14": "0x7E"}
    for bank, entry in expected_entry.items():
        c = mg[bank]
        assert c["special_entry"] == entry
        assert c["entry_cpu"].startswith("$")
        assert c["implemented_mechanics"] and c["unresolved_details"]
        assert c["evidence"]
        assert c.get("prologue_ticks", 0) > 0
        for vid in c["state_vars"]:
            assert any(v["id"] == vid for v in ir["state"]["variables"]), (bank, vid)


def test_v019_motion_table_present():
    ir = _ir()
    tables = {t["id"]: t for t in ir["resources"]["tables"]}
    assert tables["table.minigame_bank11_motion"]["length"] == 52
    vals = json.loads((PKG / tables["table.minigame_bank11_motion"]["path"]).read_text())["values"]
    assert len(vals) == 52 and vals[:8] == [0, 0, 0, 0, 0, 0, 1, 0]


def test_v019_tick_has_minigame_branch_and_provenance():
    ir = _ir()
    assert "phase36_39_evidence_index" in ir["provenance"]

    def has(steps):
        for ins in steps:
            if ins.get("op") == "minigame_tick":
                return True
            if ins.get("op") == "if" and (has(ins.get("then", [])) or has(ins.get("else", []))):
                return True
        return False

    assert has(ir["behaviors"]["tick"])
    hs = ir["behaviors"]["procedures"]["hidden_secrets"]["steps"][0]
    assert hs.get("cooldown_var") == "secret.cooldown"


def test_v019_additive_over_v018_core_unchanged():
    ir18 = json.loads(V18.read_text(encoding="utf-8"))
    ir19 = _ir()
    assert len(ir19["scenes"]) == len(ir18["scenes"]) == 50
    # Existing variables keep their ids/init/mapping; new variables are additive.
    v18 = {v["id"]: v for v in ir18["state"]["variables"]}
    v19 = {v["id"]: v for v in ir19["state"]["variables"]}
    for vid, vd in v18.items():
        assert vid in v19
        assert v19[vid]["init"] == vd["init"]
        assert v19[vid]["type"] == vd["type"]
        assert v19[vid].get("ram_address") == vd.get("ram_address")
    # Scenes unchanged.
    assert json.dumps(ir19["scenes"], sort_keys=True) == json.dumps(ir18["scenes"], sort_keys=True)
    # Historical v0.18 package untouched.
    import hashlib
    assert hashlib.sha256(V18.read_bytes()).hexdigest() == V18_SHA


@pytest.mark.parametrize("pkg", [
    "phase-9", "phase-10", "phase-11", "phase-12", "phase-14",
    "phase-15", "phase-16-19", "phase-20-23", "phase-24-27", "phase-28-31", "phase-32-35",
])
def test_historical_packages_remain_loadable(pkg):
    p = REPO / "output/semantic-model-v2" / pkg / "game_ir.json"
    if not p.is_file():
        pytest.skip(f"{pkg} has no game_ir.json")
    doc = load_game_ir(p)
    assert doc.schema_valid


def test_historical_schemas_unchanged_metadata():
    for v in ("0.14", "0.15", "0.16", "0.17", "0.18"):
        p = REPO / f"src/game_ir/schema/game-ir-{v}.schema.json"
        assert p.is_file()
        s = json.loads(p.read_text(encoding="utf-8"))
        assert f"/{v}.0/" in s["$id"]


def test_v019_rejects_v018_shape_features_under_old_label():
    ir18 = json.loads(V18.read_text(encoding="utf-8"))
    ir19 = _ir()
    # A v0.18 document carrying phase36_39 must be rejected.
    bad = copy.deepcopy(ir18)
    bad["extensions"]["phase36_39"] = ir19["extensions"]["phase36_39"]
    assert any("0.19.x" in e for e in validate_semantic_references(bad))
    # A v0.19 document missing phase36_39 must be rejected.
    bad2 = copy.deepcopy(ir19)
    bad2["ir_version"] = "0.18.0"
    del bad2["extensions"]["phase36_39"]
    bad2["presentation"]["schema"] = "game-ir-presentation/0.18.0"
    dedup = [v for v in bad2["state"]["variables"]
             if not v.get("minigame_scratch") and not v["id"].startswith("mg.")]
    bad2["state"]["variables"] = dedup
    assert validate_game_ir(bad2) != [] or validate_semantic_references(bad2) != []
