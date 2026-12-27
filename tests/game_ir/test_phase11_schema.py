from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import copy, json
import pytest
from game_ir.errors import GameIrValidationError
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references


def test_v11_ir_strict_schema_and_semantics_valid(ir_doc):
    ir = ir_doc.data
    assert ir["ir_version"] == "0.11.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert [s["id"] for s in ir["scenes"]] == ["room_0", "room_0e", "room_13"]
    assert len(ir["state"]["variables"]) == 320
    assert ir["audio"]["driver"]["model"] == "bank8_apu_driver_register_model"
    assert len(ir["audio"]["driver"]["channels"]) == 4
    assert all(len(c["fields"]) == len(ir["audio"]["driver"]["channels"][0]["fields"]) for c in ir["audio"]["driver"]["channels"])
    for sc in ir["scenes"]:
        assert "room_script_stream" in sc and isinstance(sc["room_script_stream"]["entries"], list)
        assert "exit_lists" in sc


def test_v11_schema_copies_identical_and_new_defs_present():
    docs = (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()
    src = (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    assert docs == src
    sch = json.loads(docs.decode())
    # Phase 12 shared-schema evolution: the current schema $id tracks the latest IR version (0.12.0);
    # the Phase 11 v0.11.0 document remains accepted via the version-feature gate.
    assert sch["$id"] == "https://rom-inspector.local/schemas/game-ir/0.12.0/game-ir.schema.json"
    for d in ("instr_audio_driver_tick", "instr_room_scripts_tick", "instr_exit_transition_check", "instr_hidden_secrets_tick", "instr_t02_init_handlers"):
        assert d in sch["$defs"]
    assert "audio_driver" in sch["$defs"] and "room_script_stream" in sch["$defs"] and "exit_lists" in sch["$defs"]
    assert "resume_nmi_skip_world_x_lt" in sch["$defs"]["exit_record"]["properties"]


def test_v11_document_has_no_host_language_callbacks(ir_doc):
    text = json.dumps(ir_doc.data)
    for forbidden in ("def ", "lambda", "function(", "eval(", "exec(", "import ", "subprocess", "__import__"):
        assert forbidden not in text
    ops = set()
    def walk(steps):
        for ins in steps:
            ops.add(ins["op"])
            if ins.get("op") == "if": walk(ins.get("then", [])); walk(ins.get("else", []))
            if ins.get("op") == "while": walk(ins.get("body", []))
    walk(ir_doc.data["behaviors"]["tick"])
    for p in ir_doc.data["behaviors"]["procedures"].values(): walk(p["steps"])
    sch = json.loads((REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_text())
    allowed = set()
    for k, d in sch["$defs"].items():
        if k.startswith("instr_") and isinstance(d.get("properties", {}).get("op"), dict) and "const" in d["properties"]["op"]:
            allowed.add(d["properties"]["op"]["const"])
    assert ops <= allowed | {"add", "sub", "and", "or", "xor", "shl", "shr", "asr"} and {"audio_driver_tick", "room_scripts_tick", "exit_transition_check", "hidden_secrets_tick", "t02_init_handlers"} <= ops


def test_v11_version_gate_requires_v11_constructs(ir_doc, tmp_path):
    for version in ("0.8.0", "0.9.0", "0.10.0", "0.10.7", "0.11.0", "0.11.3"):
        bad = copy.deepcopy(ir_doc.data)
        bad["ir_version"] = version
        p = tmp_path / "v.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        assert load_game_ir(p).data["ir_version"] == version
    # A v0.10-shaped document mislabelled 0.11.0 is rejected by the v0.11 feature gate.
    p10 = load_game_ir(PHASE10_IR_PATH).data
    bad = copy.deepcopy(p10); bad["ir_version"] = "0.11.0"
    q = tmp_path / "bad.json"; q.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(GameIrValidationError):
        load_game_ir(q)
    for version in ("0.7.0", "1.0.0", "0.11.x", "0.12.0", ""):
        bad = copy.deepcopy(ir_doc.data); bad["ir_version"] = version
        q.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(GameIrValidationError):
            load_game_ir(q)


def test_v11_schema_rejects_unknown_new_fields_and_bad_handlers(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    bad["behaviors"]["procedures"]["nmi_tick"]["steps"].append({"op": "run_sound_callback", "callback": "python"})
    assert validate_game_ir(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["audio"]["driver"]["channels"][0]["fields"]["mystery_voice"] = "audio.ch0.note"
    assert validate_game_ir(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][2]["exit_lists"]["bottom"]["records"][0]["unexpected_field"] = 1
    assert validate_game_ir(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][1]["room_script_stream"]["entries"].append({"handler_cpu": "$87E4"})
    assert validate_game_ir(bad)


def test_v08_v09_v10_historical_documents_remain_valid():
    for path, ver in ((PHASE8_IR_PATH, "0.8.0"), (PHASE9_IR_PATH, "0.9.0"), (PHASE10_IR_PATH, "0.10.0")):
        doc = load_game_ir(path)
        assert doc.data["ir_version"] == ver
        assert validate_game_ir(doc.data) == []
        assert validate_semantic_references(doc.data) == []
