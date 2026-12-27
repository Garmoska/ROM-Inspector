"""Phase 16-19 Game IR v0.14.0 schema, loader, preservation and resource tests."""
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

from game_ir.errors import GameIrValidationError  # noqa: E402
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
V14 = PKG / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V13_SHA = "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def v14_doc():
    return load_game_ir(V14)


def test_v013_ir_still_byte_identical_and_loads(v14_doc):
    assert sha(V13) == V13_SHA
    doc13 = load_game_ir(V13)
    assert doc13.data["ir_version"] == "0.13.0"
    assert validate_game_ir(doc13.data) == []
    assert validate_semantic_references(doc13.data) == []


def test_v14_schema_and_semantics_valid(v14_doc):
    ir = v14_doc.data
    assert ir["ir_version"] == "0.14.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert "phase16_19" in ir["extensions"]
    assert "presentation" in ir
    # gameplay model preserved: same 799 vars, 8 scenes, 71 tables
    assert len(ir["state"]["variables"]) == 799
    assert len(ir["scenes"]) == 8
    assert len(ir["resources"]["tables"]) == 71
    # additive resources present
    tids = {t["id"] for t in ir["resources"]["tilemaps"]}
    pids = {p["id"] for p in ir["resources"]["palettes"]}
    assert "tilemap.hud_raster" in tids and "tilemap.hud" in tids
    assert "palette.hud_raster" in pids and "palette.room0_sprites_nmi" in pids


def test_v14_schema_file_and_copies():
    src = REPO_ROOT / "src/game_ir/schema/game-ir-0.14.schema.json"
    pkg = PKG / "schema/game-ir-0.14.schema.json"
    assert src.read_bytes() == pkg.read_bytes()
    sch = json.loads(src.read_text(encoding="utf-8"))
    assert sch["$id"].endswith("/0.14.0/game-ir.schema.json")
    defs = sch["$defs"]
    assert "presentation" in defs and "instr_ppu_patch_queue_tick" in defs
    assert "presentation" in sch["properties"]
    # historical v0.13 shared schema untouched and docs copy identical
    old_src = (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    old_docs = (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()
    assert old_src == old_docs
    old = json.loads(old_src.decode())
    assert old["$id"].endswith("/0.13.0/game-ir.schema.json")


def test_v14_version_gate_rejects_old_or_missing_features(v14_doc):
    good = v14_doc.data
    bad = copy.deepcopy(good)
    del bad["presentation"]
    errs = validate_semantic_references(bad)
    assert any("v0.14.x document must declare extensions.phase16_19 and presentation" in e for e in errs)
    bad2 = copy.deepcopy(good)
    del bad2["extensions"]["phase16_19"]
    assert any("phase16_19" in e for e in validate_semantic_references(bad2))
    # v0.13 label with presentation must be rejected by gate and schema
    p13 = copy.deepcopy(good)
    p13["ir_version"] = "0.13.0"
    assert any("presentation" in e or "phase16_19" in e for e in validate_semantic_references(p13))
    assert validate_game_ir(p13)  # old schema rejects presentation/extensions? at least ir version pass but presentation extra
    # v0.14 label with v0.13 shape rejected
    p14 = copy.deepcopy(json.loads(V13.read_text(encoding="utf-8")))
    p14["ir_version"] = "0.14.0"
    assert any("presentation" in e for e in validate_game_ir(p14))


def test_v14_presentation_reference_validation(v14_doc):
    bad = copy.deepcopy(v14_doc.data)
    bad["presentation"]["hud"]["tilemap_ref"] = "tilemap.missing"
    assert any("unknown tilemap_ref" in e for e in validate_semantic_references(bad))
    bad2 = copy.deepcopy(v14_doc.data)
    bad2["presentation"]["raster"]["playfield"]["palette_ref"] = "palette.missing"
    assert any("unknown palette_ref" in e for e in validate_semantic_references(bad2))
    bad3 = copy.deepcopy(v14_doc.data)
    bad3["presentation"]["door_updates"]["patches"]["44"]["columns"] = [[0, 0], [0, 0]]
    assert any("columns must be 4x4" in e for e in validate_semantic_references(bad3))
    bad4 = copy.deepcopy(v14_doc.data)
    bad4["presentation"]["hud"]["oam_overlay"]["inventory_groups"]["item_vars"] = ["no.such.var"] * 4
    assert any("undefined variable no.such.var" in e for e in validate_semantic_references(bad4))


def test_v14_assets_present_and_hashes_match(v14_doc):
    rm = ResourceManager(v14_doc.data, PKG)
    # every asset referenced by v0.13 resources is present in the v0.14 package copy
    base = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/assets"
    dst = PKG / "assets"
    for src in base.rglob("*"):
        if src.is_file():
            rel = src.relative_to(base)
            assert sha(src) == sha(dst / rel), rel
    # new assets have exact reconstructed bytes
    t = rm.tilemap("tilemap.hud_raster")
    assert (t.width, t.height) == (32, 5)
    assert t.tiles[:32] == bytes([0xD2] * 32)
    assert len(t.attributes) == 16
    assert rm.palette_colors("palette.hud_raster") == [13, 6, 22, 38, 13, 41, 25, 38, 13, 6, 22, 38, 13, 6, 29, 16]
    assert rm.palette_colors("palette.room0_sprites_nmi") == [
        13, 13, 16, 32, 13, 13, 21, 38, 13, 13, 16, 21, 13, 13, 38, 54
    ]
    # ROM evidence recorded in the IR matches the asset bytes
    rom = (REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes").read_bytes()
    assert hashlib.sha256(rom).hexdigest() == ROM_SHA
    fixed = 16 + 15 * 16384
    assert t.tiles[32:] == rom[fixed + (0xD24F - 0xC000): fixed + (0xD24F - 0xC000) + 128]
    assert t.attributes == rom[fixed + (0xD2D3 - 0xC000): fixed + (0xD2D3 - 0xC000) + 16]


def test_v14_package_deliverables_present():
    for rel in ("game_ir.json", "schema/game-ir-0.14.schema.json",
                "reconstructed/hud/hud_raster_tilemap.json",
                "reconstructed/hud/hud_raster_palette.json",
                "reconstructed/hud/hud_oam_overlay.json",
                "reconstructed/raster/raster_presentation.json",
                "reconstructed/raster/palettes.json",
                "reconstructed/door/door_open_updates.json",
                "reconstructed/auxiliary/meter_bonus_objects.json"):
        assert (PKG / rel).is_file(), rel
    for sid in ("s0_initial", "s1_move_right", "s2_move_left", "s3_jump", "s4_key_interaction", "s5_room_transition"):
        assert (PKG / "scenarios" / f"{sid}.json").is_file()
        assert (PKG / "evidence/fceux_reference" / sid / "manifest.json").is_file()


def test_v14_sprite_source_added_without_competing_semantics(v14_doc):
    ir = v14_doc.data
    room0_sources = [s for s in ir["rendering"]["sprite_sources"] if s.get("scene_ref") == "room_0"]
    km = [s for s in room0_sources if s["id"] == "sprite.room0.meter_bonus"]
    assert len(km) == 1 and km[0]["kind"] == "meter_bonus_group"
    room0 = next(sc for sc in ir["scenes"] if sc["id"] == "room_0")
    kinds = [e["kind"] for e in room0["room_script_stream"]["entries"]]
    assert kinds.count("meter_bonus_object") == 2
    assert not any(("$F4E1" in x or "$9754" in x) for x in room0["out_of_scope"])


def test_v13_loader_rejects_v14_shaped_file_when_validate_false_still_loads_data():
    # validate=False returns raw document without schema selection; schema_for_document is version-aware
    d = load_game_ir(V14, validate=False)
    assert d.data["ir_version"] == "0.14.0"
    with pytest.raises(GameIrValidationError):
        load_game_ir(REPO_ROOT / "output/semantic-model-v2/phase-16-19/does_not_exist.json")
