"""Patch the canonical Game IR schema to 0.13.0 (additive Phase 13 definitions).

Adds new declarative kinds for the mine/elevator rooms:
  t02_handler variants: oscillating_bonus_object, wandering_hazard_object,
    horizontal_moving_platform, visited_bonus_pickup
  item_use_rule variant: hitbox_room_action
  room_script_entry kinds: region_decor_b1, bridge_animation, mine_cart_trigger,
    dynamite_blast_sequence, ambient_bank14_effect_befc, presentation_only,
    oam_priority_pass_alt, bank8_presentation, decor_animation, unmodeled_script_handler
  optional room_scripts_tick sub-configs and optional ambient_bee1 gate fields
  optional t02_handlers_tick score/last_sfx fields

Run from the repository root:
    python tools/game_ir/patch_schema_13.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "src/game_ir/schema/game-ir.schema.json"
DOCS_SCHEMA = ROOT / "docs/game-ir/game-ir.schema.json"


def _u8():
    return {"type": "integer", "minimum": 0, "maximum": 255}


def _u16():
    return {"type": "integer", "minimum": 0, "maximum": 65535}


def _str():
    return {"type": "string"}


def _t02_base(kind: str, required_extra: list[str], props_extra: dict, stride=None, handler_index=None):
    req = ["id", "kind", "entry_index", "handler_index", "handler_cpu", "parameter", "table_cpu",
           "table_entry_index", "table_resource", "table_stride"] + required_extra + ["evidence"]
    props = {
        "id": _str(), "kind": {"const": kind},
        "entry_index": _u8(), "handler_index": _u8(), "handler_cpu": _str(), "parameter": _u8(),
        "table_cpu": _str(), "table_entry_index": _u8(), "table_resource": _str(),
        "table_stride": {"const": stride} if stride is not None else _u8(),
        **props_extra,
        "evidence": {"$ref": "#/$defs/evidence_list"},
    }
    return {"type": "object", "additionalProperties": False, "required": req, "properties": props}


def main() -> None:
    sch = json.loads(SCHEMA.read_text(encoding="utf-8"))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json"
    defs = sch["$defs"]

    # ---- t02_handler new variants -------------------------------------
    t02 = defs["t02_handler"]["oneOf"]
    existing_kinds = {v["properties"]["kind"].get("const") for v in t02}
    if "oscillating_bonus_object" not in existing_kinds:
        t02.append(_t02_base(
            "oscillating_bonus_object",
            ["state_y_var", "state_dir_var", "meter_value_var", "meter_display_var", "umbrella_skip_vars", "umbrella_record_index"],
            {"state_y_var": _str(), "state_dir_var": _str(), "meter_value_var": _str(), "meter_display_var": _str(),
             "umbrella_skip_vars": {"type": "array", "items": _str()}, "umbrella_record_index": _u8()},
            stride=5))
        t02.append(_t02_base(
            "wandering_hazard_object",
            ["state_x_lo_var", "state_x_hi_var", "state_y_var", "state_rnd_var", "state_counter_var",
             "vectors_table", "fall_counter_var", "control_invert_var", "meter_value_var", "meter_display_var",
             "friendly_rooms", "hit_sfx_id", "hit_sfx_resource"],
            {"state_x_lo_var": _str(), "state_x_hi_var": _str(), "state_y_var": _str(), "state_rnd_var": _str(),
             "state_counter_var": _str(), "vectors_table": _str(), "fall_counter_var": _str(),
             "control_invert_var": _str(), "meter_value_var": _str(), "meter_display_var": _str(),
             "friendly_rooms": {"type": "array", "items": _u8()}, "hit_sfx_id": _u8(), "hit_sfx_resource": _str()},
            stride=7))
        t02.append(_t02_base(
            "horizontal_moving_platform",
            ["state_x_lo_var", "state_x_hi_var", "state_dir_var", "state_timer_var", "meter_value_var", "meter_display_var"],
            {"state_x_lo_var": _str(), "state_x_hi_var": _str(), "state_dir_var": _str(), "state_timer_var": _str(),
             "meter_value_var": _str(), "meter_display_var": _str()},
            stride=8))
        t02.append(_t02_base(
            "visited_bonus_pickup",
            ["flag_word_var", "flag_mask", "meter_value_var", "meter_display_var", "pickup_sfx_id", "pickup_sfx_resource"],
            {"flag_word_var": _str(), "flag_mask": _u8(), "meter_value_var": _str(), "meter_display_var": _str(),
             "pickup_sfx_id": _u8(), "pickup_sfx_resource": _str(), "meter_add": _u8(), "score_add": _u16()},
            stride=3))

    # ---- item_use_rule new variant ------------------------------------
    rules = defs["item_use_rule"]["oneOf"]
    if not any(v.get("properties", {}).get("handler_kind", {}).get("const") == "hitbox_room_action" for v in rules):
        rules.append({
            "type": "object", "additionalProperties": False,
            "required": ["id", "handler_kind", "source_room", "required_record_index", "inventory_record_var",
                         "trigger_x", "center_y", "half_x", "half_y", "set_vars", "timers_vars", "f2_var",
                         "score_var", "score_add", "score_digits", "last_sfx_var", "sfx_id", "sfx_resource", "evidence"],
            "properties": {
                "id": _str(), "handler_kind": {"const": "hitbox_room_action"},
                "source_room": _u8(), "required_record_index": {"type": "integer", "minimum": 0, "maximum": 63},
                "inventory_record_var": _str(), "trigger_x": _u16(), "center_y": _u8(), "half_x": _u8(), "half_y": _u8(),
                "set_vars": {"type": "array", "minItems": 1, "items": {
                    "type": "object", "additionalProperties": False, "required": ["var", "value"],
                    "properties": {"var": _str(), "value": _u8()}}},
                "timers_vars": {"type": "array", "minItems": 4, "maxItems": 4, "items": _str()},
                "f2_var": _str(), "score_var": _str(), "score_add": {"type": "integer", "minimum": 0},
                "score_digits": {"type": "integer", "minimum": 1, "maximum": 9}, "last_sfx_var": _str(),
                "sfx_id": _u8(), "sfx_resource": _str(), "evidence": {"$ref": "#/$defs/evidence_list"},
            },
        })

    # ---- room_script_entry kinds --------------------------------------
    kinds = defs["room_script_entry"]["properties"]["kind"]["enum"]
    for k in ("region_decor_b1", "bridge_animation", "mine_cart_trigger", "dynamite_blast_sequence",
              "ambient_bank14_effect_befc", "ambient_bank14_effect_bed4", "presentation_only",
              "oam_priority_pass_alt", "bank8_presentation", "decor_animation", "unmodeled_script_handler"):
        if k not in kinds:
            kinds.append(k)

    # ---- room_scripts_tick optional sub-configs ------------------------
    rs = defs["instr_room_scripts_tick"]["properties"]
    rs["region_decor_b1"] = {
        "type": "object", "additionalProperties": False, "required": ["target_var", "rules"],
        "properties": {
            "target_var": _str(),
            "rules": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["min_x", "value"],
                "properties": {"min_x": _u16(), "max_x": {"type": ["integer", "null"], "minimum": 0, "maximum": 65535}, "value": _u8()}}},
            "default": _u8(),
        },
    }
    rs["bridge_animation"] = {
        "type": "object", "additionalProperties": False, "required": ["state_var"],
        "properties": {"state_var": _str()},
    }
    rs["mine_cart_trigger"] = {
        "type": "object", "additionalProperties": False,
        "required": ["trigger_world_x_lt", "counter_var", "cart_y_var", "anim_arg_var", "anim_proc",
                     "start_counter", "start_screen_y", "release_counter"],
        "properties": {
            "trigger_world_x_lt": _u8(), "counter_var": _str(), "cart_y_var": _str(),
            "anim_arg_var": _str(), "anim_proc": _str(), "start_counter": _u8(),
            "start_screen_y": _u8(), "release_counter": _u8(),
        },
    }
    rs["dynamite_blast_sequence"] = {
        "type": "object", "additionalProperties": False,
        "required": ["state_var", "room_world_x_hi", "overlap_x", "overlap_y", "overlap_half_x", "overlap_half_y",
                     "trigger_sfx_id", "trigger_sfx_resource", "blast_counter"],
        "properties": {
            "state_var": _str(), "room_world_x_hi": _u8(), "overlap_x": _u16(), "overlap_y": _u8(),
            "overlap_half_x": _u8(), "overlap_half_y": _u8(), "trigger_sfx_id": _u8(),
            "trigger_sfx_resource": {"type": ["string", "null"]}, "blast_counter": _u8(),
        },
    }
    ab = rs["ambient_bee1"]
    ab["properties"]["gate_room_id"] = {"type": ["integer", "null"], "minimum": 0, "maximum": 255}
    ab["properties"]["gate_world_x_hi_lt"] = {"type": "integer", "minimum": 0, "maximum": 255}
    ab["properties"]["gate_world_x_hi_range"] = {"type": "array", "minItems": 2, "maxItems": 2, "items": _u8()}
    ab["properties"]["skip_negative_clamp"] = {"type": "boolean"}
    ab["required"] = ["b4_var", "b5_var", "rng_vars", "rng_result_var", "rng_b_var"]

    # ---- t02_handlers_tick optional fields ----------------------------
    t02i = defs["instr_t02_handlers_tick"]["properties"]
    t02i["score_var"] = _str()
    t02i["score_digits"] = {"type": "integer", "minimum": 1, "maximum": 9}
    t02i["last_sfx_var"] = _str()

    text = json.dumps(sch, indent=2) + "\n"
    SCHEMA.write_text(text, encoding="utf-8")
    DOCS_SCHEMA.write_text(text, encoding="utf-8")
    print("schema patched to 0.13.0; identical copies:", SCHEMA.read_bytes() == DOCS_SCHEMA.read_bytes())


if __name__ == "__main__":
    main()
