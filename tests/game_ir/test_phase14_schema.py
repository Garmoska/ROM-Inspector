"""Phase 14 Game IR v0.13.0 schema/loader/document tests (additive; historical tests untouched)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.errors import GameIrValidationError  # noqa: E402
from game_ir.loader import load_game_ir, load_scenario, validate_game_ir, validate_semantic_references  # noqa: E402

P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"
IR_DIR = P14 / "vertical_slice"
SCEN_DIR = P14 / "scenarios"
PKG = P14 / "game_package"


@pytest.fixture(scope="module")
def ir_doc():
    return load_game_ir(IR_DIR / "game_ir.json")


def test_v13_ir_schema_and_semantics_valid(ir_doc):
    ir = ir_doc.data
    assert ir["ir_version"] == "0.13.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert "phase14" in ir["extensions"] and "phase13" in ir["extensions"]
    assert [s["id"] for s in ir["scenes"]] == ["room_0", "room_0e", "room_13", "room_15", "room_11", "room_2d", "room_2e", "room_2f"]
    assert sorted(s["room_id"] for s in ir["scenes"]) == [0, 13, 14, 15, 17, 45, 46, 47]
    assert len(ir["state"]["variables"]) == 799
    assert len(ir["resources"]["tables"]) == 71


def test_v13_schema_copies_identical_and_defs_present():
    src = (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    docs = (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()
    assert src == docs
    sch = json.loads(src.decode())
    assert sch["$id"] == "https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json"
    defs = sch["$defs"]
    for d in ("instr_room_entry_init", "instr_camera_sync", "instr_fc11_tick", "instr_metasprite_draw",
              "instr_ppu_tile_update_enqueue", "instr_ppu_tile_queue_tick", "instr_vblank_wait_tick",
              "instr_load_complete_slot_init", "instr_death_respawn_tick", "instr_song_update_pending",
              "metasprite_descriptors_resource", "item_use_handler_table_resource", "item_use_handler_resource",
              "reset_profile"):
        assert d in defs, d
    assert "reset_profiles" in sch["properties"]
    for key in ("metasprite_descriptors", "item_use_handler_table", "item_use_handlers"):
        assert key in defs["resources"]["properties"]
    assert "room_entry_init" in defs["instr_exit_transition_check"]["properties"]
    assert "song_pending_var" in defs["instr_exit_transition_check"]["properties"]
    assert "finalize_loading_var" in defs["instr_audio_deferred_song_tick"]["properties"]
    assert "scope" in defs["variable"]["properties"]
    assert "collision_rule" in defs["tilemap_resource"]["properties"]
    assert "undecoded_handler" not in json.dumps(defs["item_use_handler_resource"])


def test_v13_requires_phase14_extension_and_rejects_old_feature_shapes(ir_doc):
    good = ir_doc.data
    bad = copy.deepcopy(good)
    del bad["extensions"]["phase14"]
    errors = validate_semantic_references(bad)
    assert any("extensions.phase14" in e for e in errors)
    # 0.13 label with 0.12 feature set must be rejected by the v0.13 gate
    p12 = copy.deepcopy(good)
    p12["extensions"].pop("phase14", None)
    p12["extensions"].pop("phase13", None)
    errs = validate_semantic_references(p12)
    assert any("extensions.phase14" in e for e in errs)


def test_v08_to_v12_documents_remain_accepted():
    for ph, ver in ((8, "0.8.0"), (9, "0.9.0"), (10, "0.10.0"), (11, "0.11.0"), (12, "0.12.0")):
        doc = load_game_ir(REPO_ROOT / f"output/semantic-model-v2/phase-{ph}/vertical_slice/game_ir.json")
        assert doc.data["ir_version"] == ver
        assert validate_semantic_references(doc.data) == []


def test_reset_profiles_complete_and_unique(ir_doc):
    rps = ir_doc.data["reset_profiles"]
    kinds = [r["profile_kind"] for r in rps]
    assert kinds == ["cold_reset", "soft_reset", "death_respawn", "game_over_new_game", "room_change"]
    assert len({r["id"] for r in rps}) == 5
    dh = next(r for r in rps if r["profile_kind"] == "death_respawn")
    assert "elevator.room2d_lift_enabled" in dh["preserved_vars"]
    assert "secret.popup" in dh["cleared_vars"]
    rc = next(r for r in rps if r["profile_kind"] == "room_change")
    assert "scratch.0517" in rc["cleared_vars"]
    assert dh["runtime_verified"] is False and rc["runtime_verified"] is True


def test_t02_canonical_state_cells_and_scratch_mapping(ir_doc):
    ir = ir_doc.data
    cells = [v for v in ir["state"]["variables"] if v["id"].startswith("t02.state_")]
    assert [v["id"] for v in cells] == [f"t02.state_{a:04X}" for a in range(0x04E5, 0x04F7)]
    assert [int(v["ram_address"].replace("$", ""), 16) for v in cells] == list(range(0x04E5, 0x04F7))
    scratch = [v for v in ir["state"]["variables"] if v["id"].startswith("scratch.")]
    assert len(scratch) == 24
    assert [v["id"] for v in scratch] == [f"scratch.{a:04X}" for a in range(0x0517, 0x0517 + 24)]
    assert all(v.get("scope") == "room" for v in scratch)


def test_metasprite_descriptors_and_item_handlers(ir_doc):
    ir = ir_doc.data
    md = ir["resources"]["metasprite_descriptors"]
    assert len(md) == 1 and md[0]["descriptor_count"] == 121
    ht = ir["resources"]["item_use_handler_table"]
    assert len(ht) == 1 and ht[0]["entry_count"] == 32 and ht[0]["record_count"] == 64
    handlers = ir["resources"]["item_use_handlers"]
    assert len(handlers) == 32
    assert sorted(h["handler_index"] for h in handlers) == list(range(32))
    cls = [h["classification"] for h in handlers]
    assert cls.count("decoded") == 30 and cls.count("stub") == 2 and cls.count("unused") == 0
    h1 = next(h for h in handlers if h["handler_index"] == 1)
    assert h1["kind"] == "door_transition_handler"
    h31 = next(h for h in handlers if h["handler_index"] == 31)
    assert h31["kind"] == "hitbox_room_action" and h31["required_room"] == 45


def test_single_frame_writer_inside_nmi_tick(ir_doc):
    ir = ir_doc.data
    writes = []
    procs = ir["behaviors"]["procedures"]

    def walk(steps, prefix):
        for i, ins in enumerate(steps):
            if ins.get("op") in ("set", "add", "sub", "and", "or", "xor", "shl", "shr", "asr", "neg",
                                 "sample_input", "table_lookup", "rng_step") and ins.get("target") == "frame":
                writes.append(f"{prefix}[{i}]")
            for key in ("then", "else", "body"):
                if isinstance(ins.get(key), list):
                    walk(ins[key], f"{prefix}.{key}")

    walk(ir["behaviors"]["tick"], "tick")
    for name, p in procs.items():
        walk(p["steps"], f"proc:{name}")
    assert len(writes) == 1 and writes[0].startswith("proc:nmi_tick")


def test_phase14_scenario_files_load():
    for name in ("d1_prefix_4400_scenario.json", "d2_wrench_scenario.json", "d3_controller_lift_scenario.json"):
        scn = load_scenario(SCEN_DIR / name)
        assert scn["schema"] == "rom-inspector-phase14-scenario/1"
        assert scn["ticks"] > 3000 and scn["input_script"]["windows"]


def test_game_package_manifest_and_completeness():
    man = json.loads((PKG / "metadata/package_manifest.json").read_text(encoding="utf-8"))
    assert man["schema"] == "phase14-package-manifest/1"
    import hashlib
    for f in man["files"]:
        p = PKG / f["path"]
        assert p.is_file(), f["path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]
        assert p.stat().st_size == f["bytes"]
    comp = json.loads((PKG / "metadata/completeness.json").read_text(encoding="utf-8"))
    assert comp["scenes"] == 8 and comp["items"]["item_handlers"] == 32 and comp["objects"]["t13_records"] == 64
    assert comp["graphics"]["metasprite_descriptors"] == 121
    for d in ("world", "graphics", "objects", "items", "scripts", "physics", "audio", "metadata"):
        assert (PKG / d).is_dir()
