"""Phase 24-27 additive Game IR v0.16.0 schema, loader, preservation and asset tests."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
IR16 = PKG / "game_ir.json"
WG = PKG / "reconstructed/world_graph.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
V15 = REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json"
SHA = {
    "v0.13": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
    "v0.14": "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3",
    "v0.15": "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9",
}
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def v16_doc():
    return load_game_ir(IR16)


def test_historical_ir_and_schemas_unchanged_and_loadable():
    assert sha(V13) == SHA["v0.13"]
    assert sha(V14) == SHA["v0.14"]
    assert sha(V15) == SHA["v0.15"]
    for path, ver in ((V13, "0.13.0"), (V14, "0.14.0"), (V15, "0.15.0")):
        doc = load_game_ir(path)
        assert doc.data["ir_version"] == ver
        assert validate_game_ir(doc.data) == []
        assert validate_semantic_references(doc.data) == []
    # historical shared v0.13 schema source/docs identical
    assert (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes() == \
           (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()


def test_v16_schema_files_identical_and_shape(v16_doc):
    src = REPO_ROOT / "src/game_ir/schema/game-ir-0.16.schema.json"
    pkg = PKG / "schema/game-ir-0.16.schema.json"
    assert src.read_bytes() == pkg.read_bytes()
    sch = json.loads(src.read_text(encoding="utf-8"))
    assert sch["$id"].endswith("/0.16.0/game-ir.schema.json")
    assert "world_graph" in sch["properties"] and "world_graph" in sch["required"]
    assert sch["$defs"]["presentation"]["properties"]["schema"]["const"] == "game-ir-presentation/0.16.0"
    assert "t13_inventory_chr" in sch["$defs"]["presentation"]["properties"]
    kinds = {o.get("properties", {}).get("kind", {}).get("const")
             for o in sch["$defs"]["sprite_source"]["oneOf"]}
    for k in ("t02_oscillating_bonus_group", "t02_visited_bonus_group", "script_stream_draw",
              "t02_wandering_hazard_group", "t02_horizontal_moving_group"):
        assert k in kinds
    assert sch["$defs"]["instr_room_scripts_tick"]["properties"]["b129_bonus_group"]["properties"]["draw_event"] == {"type": "string"}


def test_v16_document_valid_and_embeds_world_graph(v16_doc):
    ir = v16_doc.data
    assert ir["ir_version"] == "0.16.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert "phase24_27" in ir["extensions"]
    assert ir["extensions"]["phase24_27"]["base_ir_version"] == "0.15.0"
    assert ir["extensions"]["phase24_27"]["base_ir_sha256"] == SHA["v0.15"]
    assert ir["world_graph"] == json.loads(WG.read_text(encoding="utf-8"))
    assert len(ir["world_graph"]["rooms"]) == 50
    assert len(ir["world_graph"]["transitions"]) == 127
    assert ir["extensions"]["phase24_27"]["world_graph_sha256"] == sha(WG)
    assert ir["provenance"]["phase24_27_evidence_index"].endswith("phase-24-27/evidence/presentation_evidence_index.json")


def test_v16_scenes_and_presentation_rooms(v16_doc):
    ir = v16_doc.data
    scenes = {s["id"]: s for s in ir["scenes"]}
    for sid, room in (("room_11", 17), ("room_2d", 45), ("room_2e", 46), ("room_2f", 47)):
        assert sid in scenes and int(scenes[sid]["room_id"]) == room
    rooms = ir["presentation"]["rooms"]
    assert set(rooms) == {"0", "13", "14", "15", "17", "45", "46", "47"}
    for key in ("17", "45", "46", "47"):
        rc = rooms[key]
        assert rc["playfield_backdrop_color"] in range(64)
        assert rc["block_map_ref"]
    for key in ("45", "46", "47"):
        assert rooms[key]["priority_pass"]["kind"] == "oam_priority_pass_alt"
    assert rooms["17"]["chr_animation"]["table_cpu"] == "$A3C6"
    assert rooms["47"]["chr_animation"]["table_cpu"] == "$A456"
    assert sorted(int(k) for k in rooms["17"]["dynamic_background"]["patches"]) == [136, 137]
    assert sorted(int(k) for k in rooms["47"]["dynamic_background"]["patches"]) == [72, 83]
    assert ir["presentation"]["t13_inventory_chr"]["resource_ref"] == "graphics.t13_tiles"
    assert ir["presentation"]["frame_counter"]["offset"] == 4  # FCEUX calibration preserved


def test_v16_new_sprite_sources_and_attributes(v16_doc):
    ir = v16_doc.data
    by_id = {s["id"]: s for s in ir["rendering"]["sprite_sources"]}
    for sid in ("sprite.room11.h9_wandering", "sprite.room11.script_draw",
                "sprite.room2d.h12_visited_bonus", "sprite.room2d.h5_oscillating_bonus",
                "sprite.room2d_h10_p23", "sprite.room2e.h12_visited_bonus",
                "sprite.room2e.h5_oscillating_bonus", "sprite.room2f.h12_visited_bonus",
                "sprite.room2f.script_draw"):
        assert sid in by_id, sid
    hidden = by_id.get("sprite.hidden_secret_star")
    assert hidden is not None and len(hidden["secret_flags"]) == 32
    ins = next(st for st in ir["behaviors"]["procedures"]["room_scripts"]["steps"]
               if st.get("op") == "room_scripts_tick")
    assert ins["b129_bonus_group"]["draw_event"] == "oam.b129_draw_attrs"
    assert ins["b252_bonus_group"]["draw_event"] == "oam.b252_draw_attrs"
    # NMI v0.16 load gate calibration present
    nmi = ir["behaviors"]["procedures"]["nmi_tick"]["steps"]
    assert len(nmi) == 4 and nmi[1]["op"] == "if"
    assert "oam.b129_draw_attrs" in ir["extensions"]["phase24_27"]["new_events"]


def test_v16_semantic_validation_rejects_old_or_missing_features(v16_doc):
    good = v16_doc.data
    bad = copy.deepcopy(good)
    del bad["extensions"]["phase24_27"]
    assert any("extensions.phase24_27" in e for e in validate_semantic_references(bad))
    bad2 = copy.deepcopy(good)
    del bad2["world_graph"]
    assert any("world_graph" in e for e in validate_semantic_references(bad2))
    # v0.15 label with v0.16 extras rejected
    p15 = copy.deepcopy(good)
    p15["ir_version"] = "0.15.0"
    p15["presentation"]["schema"] = "game-ir-presentation/0.15.0"
    assert any("phase24_27" in e for e in validate_semantic_references(p15))
    # old schema label with new room config rejected by schema
    p13 = copy.deepcopy(good)
    p13["ir_version"] = "0.13.0"
    assert validate_game_ir(p13)


def test_v16_assets_present_and_historical_assets_byte_identical(v16_doc):
    rm = ResourceManager(v16_doc.data, PKG)
    t13 = PKG / "assets/graphics/t13_object_tiles.bin"
    assert t13.is_file() and t13.stat().st_size == 4096
    assert sha(t13) == "ccf80d4e398cbc71992e8e68663f96c708f5f68003f1f1dc2fd7a716093da045"
    # every historical v0.15 asset is byte-identical in v0.16
    base = REPO_ROOT / "output/semantic-model-v2/phase-20-23/assets"
    for src in base.rglob("*"):
        if src.is_file():
            rel = src.relative_to(base)
            assert (PKG / "assets" / rel).read_bytes() == src.read_bytes(), rel
    # new resource loads through ResourceManager
    assert len(rm.file_bytes("graphics.t13_tiles")) == 4096
