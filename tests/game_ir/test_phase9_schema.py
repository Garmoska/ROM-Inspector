from __future__ import annotations
from phase9_fixtures import *  # noqa: F401,F403
import copy
import json
from pathlib import Path
import pytest

from game_ir.errors import GameIrValidationError
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references


def test_v09_ir_and_schema_copies_valid(ir_doc, game_ir_path):
    assert ir_doc.data["ir_version"] == "0.9.0"
    assert len(ir_doc.data["scenes"]) == 2
    assert validate_game_ir(ir_doc.data) == []
    assert validate_semantic_references(ir_doc.data) == []
    docs_schema = REPO_ROOT / "docs/game-ir/game-ir.schema.json"
    src_schema = REPO_ROOT / "src/game_ir/schema/game-ir.schema.json"
    assert docs_schema.read_bytes() == src_schema.read_bytes()


def test_v08_ir_still_valid_and_executable():
    doc = load_game_ir(PHASE8_IR_PATH)
    assert doc.data["ir_version"] == "0.8.0"
    assert validate_game_ir(doc.data) == []
    assert validate_semantic_references(doc.data) == []


def test_version_gate_accepts_08_09_rejects_others(ir_doc, tmp_path):
    for version in ("0.8.0", "0.9.0"):
        bad = copy.deepcopy(ir_doc.data); bad["ir_version"] = version
        p = tmp_path / f"v{version}.json"; p.write_text(json.dumps(bad), encoding="utf-8")
        assert load_game_ir(p).data["ir_version"] == version
    for version in ("0.7.0", "1.0.0", "0.9.x", ""):
        bad = copy.deepcopy(ir_doc.data); bad["ir_version"] = version
        p = tmp_path / "bad.json"; p.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(GameIrValidationError):
            load_game_ir(p)


def test_invalid_constructs_rejected(ir_doc):
    # unknown op
    d = copy.deepcopy(ir_doc.data); d["behaviors"]["tick"].append({"op": "no_such_op"})
    assert validate_game_ir(d)
    # unknown scene ref on layer
    d = copy.deepcopy(ir_doc.data); d["rendering"]["layers"][0]["scene_ref"] = "room_zzz"
    errs = validate_game_ir(d) + validate_semantic_references(d)
    assert any("scene_ref" in e for e in errs)
    # unknown target scene in transition
    d = copy.deepcopy(ir_doc.data); d["scenes"][0]["scene_transitions"][0]["target_scene"] = "missing_scene"
    assert any("target_scene" in e for e in validate_semantic_references(d))
    # target_room mismatches target scene room_id
    d = copy.deepcopy(ir_doc.data); d["scenes"][0]["scene_transitions"][0]["target_room"] = 15
    assert any("target_room" in e for e in validate_semantic_references(d))
    # collectible object missing active_var
    d = copy.deepcopy(ir_doc.data); del d["scenes"][0]["world_objects"][0]["interaction"]["active_var"]
    errs = validate_game_ir(d) + validate_semantic_references(d)
    assert any("active_var" in e for e in errs)
    # undefined variable in new instruction (nested in scene_load_step)
    d = copy.deepcopy(ir_doc.data)
    def find_op(steps, name):
        for ins in steps:
            if ins.get("op") == name: return ins
            if ins.get("op") == "if":
                r = find_op(ins.get("then", []), name) or find_op(ins.get("else", []), name)
                if r: return r
            if ins.get("op") == "while":
                r = find_op(ins.get("body", []), name)
                if r: return r
        return None
    op = find_op(d["behaviors"]["procedures"]["scene_load_step"]["steps"], "scene_load_apply_header")
    assert op is not None
    op["width_var"] = "no.such.var"
    assert any("undefined variable" in e for e in validate_semantic_references(d))
    # unknown scene for load
    d = copy.deepcopy(ir_doc.data); d["scenes"][1]["load"]["loader"] = "other"
    assert validate_game_ir(d)


def test_normative_ir_language_independent(ir_doc, game_ir_path):
    text = game_ir_path.read_text(encoding="utf-8")
    data = ir_doc.data
    # no executable source code or host-language expression fields
    forbidden_keys = {"python", "py", "javascript", "js", "eval", "exec", "lambda", "source_code", "code_block", "expression"}
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                assert k not in forbidden_keys, k
                walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(data)
    for token in ("import ", "def ", "lambda ", "function(", "eval("):
        assert token not in text, token
    # every behavior instruction is a declared schema instruction and every resource resolves
    assert validate_game_ir(data) == []
