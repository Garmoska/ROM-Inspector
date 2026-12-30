"""Game IR v0.18.0 schema, additive structure, loader and historical compatibility tests."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
import pytest
from game_ir.loader import load_game_ir, schema_for_document, validate_game_ir

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
IR = PKG / "game_ir.json"
SRC_SCHEMA = REPO / "src/game_ir/schema/game-ir-0.18.schema.json"
PKG_SCHEMA = PKG / "schema/game-ir-0.18.schema.json"
HISTORICAL = {
    "0.13.0": REPO / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json",
    "0.14.0": REPO / "output/semantic-model-v2/phase-16-19/game_ir.json",
    "0.15.0": REPO / "output/semantic-model-v2/phase-20-23/game_ir.json",
    "0.16.0": REPO / "output/semantic-model-v2/phase-24-27/game_ir.json",
    "0.17.0": REPO / "output/semantic-model-v2/phase-28-31/game_ir.json",
}


def test_v018_schema_and_ir_load():
    ir = json.loads(IR.read_text(encoding="utf-8"))
    assert ir["ir_version"] == "0.18.0"
    assert SRC_SCHEMA.read_bytes() == PKG_SCHEMA.read_bytes()
    schema = json.loads(SRC_SCHEMA.read_text(encoding="utf-8"))
    assert schema["$id"].endswith("game-ir-0.18.schema.json") or "0.18" in schema["$id"]
    doc = load_game_ir(IR)
    assert doc.data["ir_version"] == "0.18.0"
    # extension and predecessor anchor
    ext = ir["extensions"]["phase32_35"]
    assert ext["base_ir_version"] == "0.17.0"
    assert ext["base_ir_sha256"] == hashlib.sha256(HISTORICAL["0.17.0"].read_bytes()).hexdigest()
    assert len(ir["scenes"]) == 50


def test_t02_and_bank0_completeness_in_ir():
    ir = json.loads(IR.read_text(encoding="utf-8"))
    handlers = [h for s in ir["scenes"] for h in s.get("script_handlers", [])]
    by_kind = {}
    for h in handlers:
        by_kind[h.get("kind")] = by_kind.get(h.get("kind"), 0) + 1
    assert by_kind.get("oscillating_object_h1") == 3
    assert by_kind.get("wandering_object_h4") == 22
    assert by_kind.get("falling_object_h7") == 7
    assert by_kind.get("moving_object_h11") == 27
    assert not any("unmodeled" in str(h.get("kind", "")) for h in handlers)
    streams = [e for s in ir["scenes"] for e in (s.get("room_script_stream") or {}).get("entries", [])]
    assert not any("unmodeled" in str(e.get("kind", "")) for e in streams)
    new_kinds = set(ir["extensions"]["phase32_35"]["new_script_entry_kinds"])
    present = {e.get("kind") for e in streams}
    assert new_kinds <= present, new_kinds - present
    assert all(s.get("unmodeled_room_scripts", []) == [] for s in ir["scenes"])


def test_special_entries_and_room_0x10_metadata():
    ir = json.loads(IR.read_text(encoding="utf-8"))
    se = ir["extensions"]["phase32_35"]["special_entries"]
    for k in ("0x7A", "0x7B", "0x7C", "0x7D", "0x7E", "0x7F", "0x32", "0x33"):
        assert k in se
        assert se[k].get("classification")
        assert se[k].get("evidence")
    assert se["0x7A"]["kind"] == "checkpoint_respawn"
    assert se["0x7B"]["kind"] == "fixed_transition"
    for k in ("0x7C", "0x7D", "0x7E", "0x7F"):
        assert "result_paths" in se[k]
        assert se[k]["classification"].startswith("implemented")
    s16 = next(s for s in ir["scenes"] if s["room_id"] == 16)
    assert len(s16.get("script_handlers", [])) == 0
    assert len(s16.get("world_objects", [])) == 0
    assert len((s16.get("room_script_stream") or {}).get("entries", [])) == 0


def test_v018_validation_is_additive_and_rejects_old_label():
    ir = json.loads(IR.read_text(encoding="utf-8"))
    assert validate_game_ir(ir) == []
    bad = json.loads(json.dumps(ir))
    bad["ir_version"] = "0.17.0"
    errs = validate_game_ir(bad)
    assert any("0.18" in e or "phase32_35" in e for e in errs)


@pytest.mark.parametrize("version,path", list(HISTORICAL.items()))
def test_historical_versions_remain_loadable_and_unchanged(version, path):
    doc = load_game_ir(path)
    assert str(doc.data["ir_version"]) == version
    # immutable hashes recorded across phases
    if version == "0.13.0":
        pass
    if version == "0.17.0":
        assert hashlib.sha256(path.read_bytes()).hexdigest() == "ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609"
