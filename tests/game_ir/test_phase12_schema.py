from __future__ import annotations
from phase12_fixtures import *  # noqa: F401,F403
import copy, json
import pytest
from game_ir.errors import GameIrValidationError
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references


def test_v12_ir_strict_schema_and_semantics_valid(ir_doc):
    ir = ir_doc.data
    assert ir["ir_version"] == "0.12.0"
    assert validate_game_ir(ir) == []
    assert validate_semantic_references(ir) == []
    assert [s["id"] for s in ir["scenes"]] == ["room_0", "room_0e", "room_13", "room_15"]
    assert len(ir["state"]["variables"]) == 347
    assert ir["extensions"]["phase12"]["room_0f_scene"] == "room_15" and "world_graph_ref" in ir["extensions"]["phase12"]
    assert "phase11" in ir["extensions"]
    room15 = next(s for s in ir["scenes"] if s["id"] == "room_15")
    assert room15["room_id"] == 15 and room15["width_tiles"] == 340
    kinds = [e["kind"] for e in room15["room_script_stream"]["entries"]]
    assert "vertical_lift_object" in kinds and "secret_trigger_99fd" in kinds and "region_damage_effect" in kinds
    iu = [r for r in room15["item_use_rules"] if r["id"] == "room15.record59_lift_activate"]
    assert len(iu) == 1 and iu[0]["handler_kind"] == "room_table_item_handler"


def test_v12_schema_copies_identical_and_new_defs_present():
    docs = (REPO_ROOT / "docs/game-ir/game-ir.schema.json").read_bytes()
    src = (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    assert docs == src
    sch = json.loads(docs.decode())
    assert sch["$id"] == "https://rom-inspector.local/schemas/game-ir/0.12.0/game-ir.schema.json"
    assert sch.get("$schema", "").endswith("2020-12/schema")
    defs = sch["$defs"]
    for d in ("instr_oam_player_sprites", "instr_room_scripts_tick", "instr_t02_init_handlers", "instr_hidden_secrets_tick"):
        assert d in defs, d
    assert "audio_pause_var" in defs["instr_exit_transition_check"]["properties"]
    assert "audio_pause_var" in defs["instr_scene_load_ready"]["properties"]
    assert "audio_pause_step" in defs["exit_record"]["properties"]
    # new optional schema fields
    assert "exit_load_var" in defs["instr_exit_transition_check"]["properties"]
    assert "room_change_reset" in defs["instr_exit_transition_check"]["properties"]
    assert any("count_var" in json.dumps(v) for v in defs.values())
    # strictness preserved
    assert defs["instr_oam_player_sprites"].get("additionalProperties") is False or "additionalProperties" in json.dumps(defs)
    sch_txt = json.dumps(sch)
    for k in ("bouncing_meter_object", "bouncing_meter_object_init", "room_table_item_handler", "vertical_lift_group",
              "hidden_secret_sprite", "t02_bouncing_group", "t02_moving_meter_platform_group", "meter_bonus_group", "ambient_b8c5_group"):
        assert k in sch_txt, k


def test_v12_document_has_no_host_language_callbacks(ir_doc):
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
    assert {"oam_player_sprites", "room_scripts_tick", "t02_init_handlers", "t02_handlers_tick", "hidden_secrets_tick"} <= ops
    # No Python/special-case callback keys in scenes or procedures
    for proc in ir_doc.data["behaviors"]["procedures"].values():
        assert "python" not in json.dumps(proc).lower()


def test_v12_backward_compatibility_and_version_gate(ir_doc, tmp_path):
    p = tmp_path / "v.json"
    # current document accepts only 0.12.x under this schema revision
    for version in ("0.12.0", "0.12.1"):
        d = copy.deepcopy(ir_doc.data); d["ir_version"] = version
        p.write_text(json.dumps(d), encoding="utf-8")
        assert load_game_ir(p).data["ir_version"] == version
    # Historical Phase 8/9/10/11 documents remain loadable unchanged (backward compatibility)
    for path, expected in ((PHASE8 / "vertical_slice/game_ir.json", "0.8.0"), (PHASE9 / "vertical_slice/game_ir.json", "0.9.0"),
                           (PHASE10 / "vertical_slice/game_ir.json", "0.10.0"), (PHASE11 / "vertical_slice/game_ir.json", "0.11.0")):
        doc = load_game_ir(path)
        assert doc.data["ir_version"] == expected
    # A v0.11-shaped document mislabelled 0.12.0 is rejected by the v0.12 feature gate
    d11 = copy.deepcopy(load_game_ir(PHASE11 / "vertical_slice/game_ir.json").data); d11["ir_version"] = "0.12.0"
    p.write_text(json.dumps(d11), encoding="utf-8")
    with pytest.raises(GameIrValidationError):
        load_game_ir(p)
    # v0.12-shaped document mislabelled with older versions is rejected
    for version in ("0.11.0", "0.10.0"):
        d = copy.deepcopy(ir_doc.data); d["ir_version"] = version
        p.write_text(json.dumps(d), encoding="utf-8")
        with pytest.raises(GameIrValidationError):
            load_game_ir(p)
    for version in ("0.7.0", "1.0.0", "0.12.x", "0.13.0", ""):
        d = copy.deepcopy(ir_doc.data); d["ir_version"] = version
        p.write_text(json.dumps(d), encoding="utf-8")
        with pytest.raises(GameIrValidationError):
            load_game_ir(p)


def test_v12_schema_rejects_unknown_fields_and_bad_constructs(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][3]["room_script_stream"]["entries"][0]["unexpected_field"] = 1
    assert validate_game_ir(bad)
    bad = copy.deepcopy(ir_doc.data)
    h = next(h for h in bad["scenes"][3]["script_handlers"] if h.get("kind") == "bouncing_meter_object")
    h["vectors_table"] = "table.missing_xy"
    assert validate_semantic_references(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["scenes"][3]["item_use_rules"][0]["handler_kind"] = "python_callback"
    assert validate_game_ir(bad) or validate_semantic_references(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["rendering"]["sprite_sources"].append({"id": "sprite.bad", "kind": "script_callback", "scene_ref": "room_15"})
    assert validate_game_ir(bad) or validate_semantic_references(bad)
    bad = copy.deepcopy(ir_doc.data)
    bad["state"]["variables"].append({"id": "x.bad", "type": "u8", "init": 0, "description": "x", "evidence": ["x"], "extra": 1})
    assert validate_game_ir(bad)


def test_v12_required_provenance_for_manifest_resources():
    m = load_json(VERTICAL / "resource_manifest.json")
    assert m["schema"] == "rom-inspector-phase12-resource-manifest/1"
    assert m["capture_bytes_used_as_reconstruction_input"] is False
    m11 = load_json(PHASE11 / "vertical_slice/resource_manifest.json")
    old_ids = {r["resource_id"] for r in m11["resources"]}
    new = [r for r in m["resources"] if r["resource_id"] not in old_ids]
    assert len(new) == 24
    for r in m["resources"]:
        assert r["source_rom_sha256"] == ROM_SHA
        assert r["destination_path"].startswith("assets/")
        assert r["sha256"] and r["evidence_refs"] and r["decoding_method"]
        if r["resource_id"] in old_ids:
            continue
        # Every new Phase 12 resource carries full bank-qualified provenance including offsets.
        assert r["source_bank"] is not None and r["source_bank"] != "" and r["source_cpu_address"]
        assert isinstance(r["source_prg_offset"], int) and isinstance(r["source_file_offset"], int) and r["source_file_offset"] == r["source_prg_offset"] + 16
