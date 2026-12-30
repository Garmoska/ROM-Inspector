"""Phase 20-23 Game IR v0.15.0 schema, loader, presentation data and preservation tests."""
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

from game_ir.loader import load_game_ir  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR15 = PKG / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_ir() -> dict:
    return json.loads(IR15.read_text(encoding="utf-8"))


def write_temp_ir(tmp_path: Path, data: dict, name: str = "game_ir.json") -> Path:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_v015_document_loads_schema_and_rooms():
    doc = load_game_ir(IR15)
    assert doc.data["ir_version"] == "0.15.0"
    pres = doc.data["presentation"]
    assert pres["schema"] == "game-ir-presentation/0.15.0"
    assert pres["scope"] == "multi_room"
    assert set(pres["rooms"]) == {"0", "13", "14", "15"}
    assert sorted(int(c["room_id"]) for c in pres["rooms"].values()) == [0, 13, 14, 15]
    assert pres["canvas"]["width"] == 256 and pres["canvas"]["height"] == 224
    assert pres["hud"]["tilemap_ref"] == "tilemap.hud_raster"
    mh = pres["meter_hud"]
    assert mh["state_vars"] == {"value_var": "meter.value", "display_var": "meter.display",
                                "timer_var": "meter.timer", "mode_var": "player.mode"}
    assert mh["events"]["redraw_event"] == "meter.hud_redraw"
    assert mh["events"]["restore_event"] == "hud.refresh"
    assert len(mh["oam"]["top_row"]["tiles"]) == 8
    assert len(mh["oam"]["bottom_row"]["slots"]) == 8
    assert [u["col"] for u in mh["vram_updates"]["active"]] == [14, 17]
    assert [u["col"] for u in mh["vram_updates"]["restore"]] == [14, 17]


def test_v015_schema_file_and_loader_reject_version_confusion(tmp_path):
    doc = load_ir()
    assert doc["ir_version"] == "0.15.0"
    sch = json.loads((REPO_ROOT / "src/game_ir/schema/game-ir-0.15.schema.json").read_text(encoding="utf-8"))
    assert "0.15.0" in sch["$id"] and sch["$id"].endswith("game-ir.schema.json")
    # package schema copy is identical to source schema
    assert (PKG / "schema/game-ir-0.15.schema.json").read_bytes() == \
        (REPO_ROOT / "src/game_ir/schema/game-ir-0.15.schema.json").read_bytes()
    # v0.15 document labelled v0.14 must be rejected by version gates
    bad = copy.deepcopy(doc)
    bad["ir_version"] = "0.14.0"
    with pytest.raises(Exception):
        load_game_ir(write_temp_ir(tmp_path, bad))
    # v0.15 presentation missing rooms must be rejected
    bad2 = copy.deepcopy(doc)
    bad2["presentation"]["rooms"] = {}
    with pytest.raises(Exception):
        load_game_ir(write_temp_ir(tmp_path, bad2))
    # meter events must reference defined variables / scene_load_ready hooks
    bad3 = copy.deepcopy(doc)
    bad3["presentation"]["meter_hud"]["state_vars"]["value_var"] = "no.such.var"
    with pytest.raises(Exception):
        load_game_ir(write_temp_ir(tmp_path, bad3))


def test_room_declarative_config_matches_scenes_and_assets():
    ir = load_ir()
    scenes = {int(s["room_id"]): s for s in ir["scenes"] if "room_id" in s}
    pres = ir["presentation"]
    for key, cfg in pres["rooms"].items():
        rid = int(cfg["room_id"])
        scene = scenes[rid]
        assert scene["id"] == cfg["scene_id"]
        assert scene["background_tilemap_ref"] == cfg["tilemap_ref"]
        assert cfg["playfield_palette_ref"] in {p["id"] for p in ir["resources"]["palettes"]}
        assert cfg["sprite_palette_ref"] in {p["id"] for p in ir["resources"]["palettes"]}
        assert cfg["hud_restore_palette_ref"] in {p["id"] for p in ir["resources"]["palettes"]}
        assert 0 <= int(cfg["playfield_backdrop_color"]) <= 0x3F
        if rid != 0:
            assert cfg["block_map_ref"]
            assert int(cfg["width_blocks"]) == int(scene["width_tiles"]) // 4
            pp = cfg["priority_pass"]
            stream = scene["room_script_stream"]["entries"]
            assert any(e["kind"] == pp["kind"] and int(e["order"]) == int(pp["stream_order"]) for e in stream)
            # block map asset byte length = width_blocks * 6 (24 tile rows / 4)
            asset_path = next(f["path"] for f in ir["resources"]["files"] if f["id"] == cfg["block_map_ref"])
            assert (PKG / asset_path).stat().st_size == int(cfg["width_blocks"]) * 6
    assert ir["presentation"]["rooms"]["0"]["dynamic_background"]["patches"]
    assert ir["presentation"]["rooms"]["14"]["region_effect"]["descriptor_ref"]


def test_v015_new_rendering_sources_and_scene_hooks_present():
    ir = load_ir()
    sources = {s["id"]: s for s in ir["rendering"]["sprite_sources"]}
    assert sources["sprite.fc11_popup"]["kind"] == "celebration_popup"
    assert sources["sprite.room0e.region_effect"]["kind"] == "region_effect_metasprite"
    # scene_load_ready hooks emit scene.room_loaded + meter redraw on room load
    def walk(o):
        if isinstance(o, dict):
            if o.get("op") == "scene_load_ready":
                return o
            for v in o.values():
                r = walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = walk(v)
                if r:
                    return r
        return None
    hook = walk(ir)
    assert hook is not None
    assert hook["emit_event"] == "scene.room_loaded"
    assert hook["room_id_var"] == "scene.room_id"
    assert hook["meter_timer_var"] == "meter.timer"
    assert hook["meter_redraw_event"] == "meter.hud_redraw"
    prov = ir["provenance"]
    assert prov["phase20_23_evidence_index"].endswith("phase-20-23/evidence/presentation_evidence_index.json")
    # v0.15 evidence index exists on disk
    assert (REPO_ROOT / prov["phase20_23_evidence_index"]).is_file()


def test_historical_artifacts_and_manifest_unchanged():
    assert sha256(ROM) == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    assert sha256(V13) == "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"
    assert sha256(V14) == "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"
    check = json.loads((PKG / "evidence/preservation_check.json").read_text(encoding="utf-8"))
    assert check["all_checks_pass"] is True
    assert check["phase15_package_intact"] is True
    assert check["phase16_19_package_intact"] is True


def test_v013_v014_v015_independently_loadable():
    for path, ver, enabled in ((V13, "0.13.0", False), (V14, "0.14.0", True), (IR15, "0.15.0", True)):
        s = Room0Session(path, key_bindings={})
        assert s.ir_data["ir_version"] == ver
        assert s.renderer.presentation.enabled is enabled
        frame = s.render()
        assert (frame.width, frame.height) == (256, 224)
