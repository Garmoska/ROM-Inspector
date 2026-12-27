from __future__ import annotations
from phase10_fixtures import *  # noqa: F401,F403
import copy
import json
from pathlib import Path
import pytest

from game_ir.errors import GameIrValidationError
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references


def test_v10_ir_and_schema_valid(ir_doc):
    ir = ir_doc.data
    assert ir["ir_version"] == "0.10.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert len(ir["scenes"]) == 2
    r0 = next(s for s in ir["scenes"] if s["id"] == "room_0")
    r0e = next(s for s in ir["scenes"] if s["id"] == "room_0e")
    assert len(r0["script_handlers"]) == 2 and r0["room_scripts"] == []
    assert len(r0e["script_handlers"]) == 9 and r0e["room_scripts"] == []
    assert len(r0e["world_objects"]) == 5 and len(r0["world_objects"]) == 1
    assert [h["kind"] for h in r0e["script_handlers"]].count("oscillating_meter_object") == 5
    assert r0e["scene_transitions"][0]["visited_flag_index"] == 255
    assert r0e["load"]["loader"] == "ordinary_room_change" and r0["load"]["width_blocks"] == 15
    # no host-language code in the normative document
    text = json.dumps(ir)
    for forbidden in ("def ", "lambda", "function(", "eval(", "exec(", "import "):
        assert forbidden not in text


def test_schema_copies_identical():
    docs = (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()
    src = (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    assert docs == src
    schema = json.loads(docs.decode())
    assert "instr_t02_handlers_tick" in schema["$defs"]
    assert "instr_b8c5_ambient_tick" in schema["$defs"]
    assert "t02_handler" in schema["$defs"]


def test_historical_documents_still_valid():
    for path, ver in ((PHASE8_IR_PATH, "0.8.0"), (PHASE9_IR_PATH, "0.9.0")):
        doc = load_game_ir(path)
        assert doc.data["ir_version"] == ver
        assert validate_game_ir(doc.data) == []
        assert validate_semantic_references(doc.data) == []


def test_version_gate_accepts_08_09_10_rejects_others(ir_doc, tmp_path):
    for version in ("0.8.0", "0.9.0", "0.10.0", "0.10.7"):
        bad = copy.deepcopy(ir_doc.data)
        bad["ir_version"] = version
        p = tmp_path / "v.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        assert load_game_ir(p).data["ir_version"] == version
    # 0.9-shaped document with 0.10 version is schema-invalid only if it breaks 0.10 shape;
    # the v0.10 document itself is accepted above.
    for version in ("0.7.0", "1.0.0", "0.11.0", "0.10.x", ""):
        bad = copy.deepcopy(ir_doc.data)
        bad["ir_version"] = version
        p = tmp_path / "bad.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(GameIrValidationError):
            load_game_ir(p)


def test_schema_rejects_unknown_ops_and_malformed_handlers(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    bad["behaviors"]["tick"].append({"op": "run_python", "code": "x"})
    assert validate_game_ir(bad)

    bad = copy.deepcopy(ir_doc.data)
    h = bad["scenes"][1]["script_handlers"][5]
    h["kind"] = "teleporter"
    assert validate_game_ir(bad)

    bad = copy.deepcopy(ir_doc.data)
    h = bad["scenes"][1]["script_handlers"][5]
    h["flag_mask"] = 4  # does not match flag_bit 3
    errs = validate_semantic_references(bad)
    assert any("flag_mask does not match flag_bit" in e for e in errs)

    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][1]["scene_transitions"][0]["visited_flag_var"] = "script.flag_word"
    errs = validate_semantic_references(bad)
    assert any("flag_index 255 must not name" in e for e in errs)

    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][1]["script_handlers"][5]["table_resource"] = "table.not_real"
    errs = validate_semantic_references(bad)
    assert any("unknown table_resource" in e for e in errs)

    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][1]["script_handlers"][5]["table_entry_index"] = 39
    bad["scenes"][1]["script_handlers"][5]["table_resource"] = "table.t02_handler3_toggle"
    errs = validate_semantic_references(bad)
    assert any("too short for entry" in e for e in errs)


def test_schema_and_semantics_reject_invalid_references(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    steps = bad["behaviors"]["procedures"]["t02_dispatch"]["steps"]
    steps[0]["rng_vars"] = ["rng.a", "rng.b", "rng.ghost"]
    assert any("undefined variable rng.ghost" in e for e in validate_semantic_references(bad))

    bad = copy.deepcopy(ir_doc.data)
    src = next(s for s in bad["rendering"]["sprite_sources"] if s["kind"] == "t02_object_quad")
    src["handler_id"] = "room0e.h9.p9"
    assert any("unknown handler_id" in e for e in validate_semantic_references(bad))

    bad = copy.deepcopy(ir_doc.data)
    src = next(s for s in bad["rendering"]["sprite_sources"] if s["kind"] == "t02_oscillating_group")
    src.pop("scene_ref")
    assert validate_game_ir(bad)

    bad = copy.deepcopy(ir_doc.data)
    src = next(s for s in bad["rendering"]["sprite_sources"] if s["id"] == "sprite.player")
    src["variant_rule"]["var"] = "player.nope"
    assert any("undefined variant_rule var" in e for e in validate_semantic_references(bad))

    bad = copy.deepcopy(ir_doc.data)
    op = bad["behaviors"]["procedures"]["start_scene_transition"]["steps"]
    vr = next(x for x in op if x.get("op") == "room_visit_reward")
    vr["group_table"] = "table.missing_group"
    assert any("undefined table resource table.missing_group" in e for e in validate_semantic_references(bad))


def test_loader_accepts_phase10_scenario_schema(scenario_path):
    from game_ir.loader import load_scenario
    sc = load_scenario(scenario_path)
    assert sc["schema"] == "rom-inspector-phase10-scenario/1"
    assert sc["ticks"] == 2001
