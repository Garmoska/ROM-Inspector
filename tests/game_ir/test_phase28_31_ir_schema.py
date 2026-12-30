"""Phase 28-31 Game IR v0.17.0 schema / loader / asset / preservation tests."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from game_ir.loader import (
    load_game_ir,
    schema_for_document,
    validate_game_ir,
    validate_semantic_references,
)
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
PKG24 = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
IR17 = PKG / "game_ir.json"
IR16 = PKG24 / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
V15 = REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def v17():
    return load_game_ir(IR17)


def test_v17_schema_copy_identical_and_shape():
    src = REPO_ROOT / "src/game_ir/schema/game-ir-0.17.schema.json"
    pkg = PKG / "schema/game-ir-0.17.schema.json"
    assert src.read_bytes() == pkg.read_bytes()
    sch = json.loads(src.read_text(encoding="utf-8"))
    assert sch["$id"].endswith("/0.17.0/game-ir.schema.json")
    assert sch["$defs"]["presentation"]["properties"]["schema"]["const"] == "game-ir-presentation/0.17.0"
    kinds = sch["$defs"]["room_script_entry"]["properties"]["kind"]["enum"]
    assert "screen_y_clamp" in kinds and "screen_y_clamp_bottom" in kinds
    t02_kinds = [v.get("properties", {}).get("kind", {}).get("const")
                 for v in sch["$defs"]["t02_handler"]["oneOf"]]
    assert "unmodeled_t02_handler" in t02_kinds
    assert "phase28_31_evidence_index" in sch["$defs"]["provenance"]["properties"]


def test_v17_ir_loading_and_coverage(v17):
    ir = v17.data
    assert ir["ir_version"] == "0.17.0"
    assert ir["presentation"]["schema"] == "game-ir-presentation/0.17.0"
    assert len(ir["scenes"]) == 50
    assert sorted(int(s["room_id"]) for s in ir["scenes"]) == list(range(50))
    assert len(ir["presentation"]["rooms"]) == 50
    assert ir["extensions"]["phase28_31"]["base_ir_version"] == "0.16.0"
    assert ir["extensions"]["phase28_31"]["base_ir_sha256"] == sha(IR16)
    assert len(ir["extensions"]["phase28_31"]["added_room_ids"]) == 42
    assert "phase28_31_evidence_index" in ir["provenance"]
    # world graph identical to v0.16
    assert ir["world_graph"] == json.loads(IR16.read_text(encoding="utf-8"))["world_graph"]
    # all new rooms have scenes/presentation configs with valid tilemaps
    scene_ids = {s["id"]: s for s in ir["scenes"]}
    for rid in range(50):
        rc = ir["presentation"]["rooms"][str(rid)]
        sc = scene_ids[rc["scene_id"]]
        assert int(sc["room_id"]) == rid
        assert rc["tilemap_ref"] == sc["background_tilemap_ref"]
        assert isinstance(sc.get("load"), dict)


def test_v17_existing_scenes_and_presentation_preserved():
    ir16 = json.loads(IR16.read_text(encoding="utf-8"))
    ir17 = json.loads(IR17.read_text(encoding="utf-8"))
    s16 = {s["id"]: s for s in ir16["scenes"]}
    s17 = {s["id"]: s for s in ir17["scenes"]}
    for sid in ("room_0", "room_13", "room_0e", "room_15", "room_11", "room_2d", "room_2e", "room_2f"):
        a, b = s16[sid], s17[sid]
        for key in ("width_tiles", "height_tiles", "background_tilemap_ref", "collision_map_ref",
                    "sprite_palette_ref", "script_handlers", "world_objects", "room_script_stream",
                    "item_use_rules", "load"):
            assert a.get(key) == b.get(key), (sid, key)
    # preserved scripted transitions for room_0 / room_0e; room_13 gains its ROM scripted transitions
    assert s17["room_0"]["scene_transitions"] == s16["room_0"]["scene_transitions"]
    assert s17["room_0e"]["scene_transitions"] == s16["room_0e"]["scene_transitions"]
    assert len(s17["room_13"]["scene_transitions"]) == 2
    # existing presentation configs byte-equivalent
    for key in ("0", "13", "14", "15", "17", "45", "46", "47"):
        assert ir17["presentation"]["rooms"][key] == ir16["presentation"]["rooms"][key]
    # existing exit lists: previously unmodeled targets now modeled
    rec_0F = [r for r in s17["room_15"]["exit_lists"]["bottom"]["records"] if r["target_room"] == 19]
    assert rec_0F and rec_0F[0]["modeled"] is True
    assert rec_0F[0]["target_scene"] == "r13"


def test_v17_historical_versions_load_and_gates():
    for path, ver in ((V13, "0.13.0"), (V14, "0.14.0"), (V15, "0.15.0"), (IR16, "0.16.0")):
        doc = load_game_ir(path)
        assert doc.data["ir_version"] == ver
    v16 = load_game_ir(IR16).data
    # v0.16-shaped doc with phase28_31 extension rejected
    bad = copy.deepcopy(v16)
    bad["extensions"]["phase28_31"] = {"base_ir_version": "0.16.0"}
    errs = validate_semantic_references(bad)
    assert any("phase28_31" in e for e in errs)
    # v0.17 without phase28_31 rejected
    v17 = copy.deepcopy(load_game_ir(IR17).data)
    del v17["extensions"]["phase28_31"]
    assert any("extensions.phase28_31" in e for e in validate_semantic_references(v17))
    # schema rejects 0.17 label on v0.16 document
    p16 = copy.deepcopy(v16)
    p16["ir_version"] = "0.17.0"
    assert validate_game_ir(p16)


def test_v17_assets_and_full_tables(v17):
    ir = v17.data
    rm = ResourceManager(ir, PKG)
    # v0.16 assets byte-identical in v0.17
    for src in (PKG24 / "assets").rglob("*"):
        if src.is_file():
            rel = src.relative_to(PKG24 / "assets")
            assert (PKG / "assets" / rel).read_bytes() == src.read_bytes(), rel
    # new room assets count: 42 rooms * 9 assets + 9 full tables
    new_files = [p for p in (PKG / "assets").rglob("*") if p.is_file()]
    assert len(new_files) >= 197 + 42 * 9
    # full T02 tables
    for hi, count, stride in ((0, 57, 4), (2, 40, 3), (3, 39, 3), (5, 30, 5),
                              (6, 32, 8), (8, 26, 7), (9, 21, 7), (10, 28, 8), (12, 9, 3)):
        vals = rm.table_values(f"table.t02_handler{hi}_full")
        assert len(vals) == count * stride
    # new state variables exist with expected RAM mappings
    vars_ = {v["id"]: v for v in ir["state"]["variables"]}
    for idx in list(range(1, 5)) + list(range(10, 32)):
        assert vars_[f"script.flag_word{idx}"]["init"] == 255
        assert vars_[f"script.flag_word{idx}"]["ram_address"] == f"${0x0774 + idx:04X}"
    assert vars_["t02.state_0516"]["ram_address"] == "$0516"
    # engine constructs without error
    Engine(ir, rm)


def test_v17_handler_and_stream_kinds_consistent(v17):
    ir = v17.data
    scenes_by_id = {s["id"]: s for s in ir["scenes"]}
    for rid in range(50):
        sc = scenes_by_id[ir["presentation"]["rooms"][str(rid)]["scene_id"]]
        for h in sc["script_handlers"]:
            if h["kind"] == "unmodeled_t02_handler":
                assert h["handler_index"] in (1, 4, 7, 11)
            else:
                assert h["handler_index"] in (0, 2, 3, 5, 6, 8, 9, 10, 12)
        for e in (sc.get("room_script_stream") or {}).get("entries", []):
            if e["kind"] in ("screen_y_clamp", "screen_y_clamp_bottom"):
                assert "screen_y" in e["parameters"]
        for tr in sc.get("scene_transitions", []):
            assert tr["target_scene"] in scenes_by_id
