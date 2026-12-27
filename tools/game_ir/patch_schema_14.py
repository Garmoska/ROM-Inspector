"""Evolve the canonical Game IR schema to the approved v0.13.0 Revision 2 shape.

Phase 14 (Stage C) schema additions over the pre-existing draft v0.13.0:
  * top-level optional `reset_profiles` array + `reset_profile` def
  * optional collision provenance metadata on `tilemap_resource`
  * optional `scope` / `persistence` / `runtime_verified` on `variable`
  * optional `resources.metasprite_descriptors`, `resources.item_use_handler_table`,
    `resources.item_use_handlers`
  * new instructions: room_entry_init, camera_sync, fc11_tick, metasprite_draw,
    ppu_tile_update_enqueue, ppu_tile_queue_tick, vblank_wait_tick,
    death_respawn_tick, load_complete_slot_init
  * extended instr_item_use_attempt (handler-table dispatch), instr_t02_handlers_tick
    handler variants, instr_room_scripts_tick new sub-configs, instr_hidden_secrets_tick
    popup configuration, instr_scene_load_save_reset display/compact handling,
    instr_meter_add / instr_meter_tick optional dialog-mode gate + retry counter
  * room_script_entry kind enum additions

Both schema copies are written with identical bytes.  Idempotent: running twice
produces the same schema.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "src/game_ir/schema/game-ir.schema.json"
DOCS_SCHEMA = ROOT / "docs/game-ir/game-ir.schema.json"


def _u8():
    return {"type": "integer", "minimum": 0, "maximum": 255}


def _u16():
    return {"type": "integer", "minimum": 0, "maximum": 65535}


def _int(lo=0, hi=65535):
    return {"type": "integer", "minimum": lo, "maximum": hi}


def _str():
    return {"type": "string"}


def _b():
    return {"type": "boolean"}


def _arr(item, min_items=None, max_items=None):
    d = {"type": "array", "items": item}
    if min_items is not None:
        d["minItems"] = min_items
    if max_items is not None:
        d["maxItems"] = max_items
    return d


def _obj(required, props):
    return {"type": "object", "additionalProperties": False, "required": required, "properties": props}


def _table_name_list():
    return _arr(_str())


def build_new_defs():
    defs = {}

    defs["reset_profile"] = _obj(
        ["id", "profile_kind", "cleared_vars", "preserved_vars", "evidence", "runtime_verified"],
        {
            "id": _str(),
            "profile_kind": {"enum": ["cold_reset", "soft_reset", "death_respawn",
                                       "game_over_new_game", "room_change"]},
            "cleared_vars": _table_name_list(),
            "preserved_vars": _table_name_list(),
            "cleared_memory_notes": _str(),
            "evidence": {"$ref": "#/$defs/evidence_list"},
            "runtime_verified": _b(),
            "runtime_evidence_refs": _arr(_str()),
        },
    )

    defs["metasprite_descriptors_resource"] = _obj(
        ["id", "path", "format", "table_cpu", "descriptor_count", "sha256", "byte_length", "evidence"],
        {
            "id": _str(),
            "path": _str(),
            "format": {"const": "game_ir_metasprite_descriptors_v1"},
            "table_cpu": _str(),
            "descriptor_count": _int(1, 256),
            "sha256": _str(),
            "byte_length": _int(0),
            "evidence": {"$ref": "#/$defs/evidence_list"},
            "notes": _str(),
        },
    )

    defs["item_use_handler_table_resource"] = _obj(
        ["id", "path", "format", "record_count", "handler_table_cpu", "handler_record_stride",
         "handler_byte_offset", "handler_jump_table_cpu", "entry_count", "sha256", "byte_length",
         "record_pointer_cpu", "evidence"],
        {
            "id": _str(),
            "path": _str(),
            "format": {"const": "game_ir_t13_handler_map_v1"},
            "record_count": _int(1, 255),
            "record_pointer_cpu": _str(),
            "handler_table_cpu": _str(),
            "handler_record_stride": _int(1, 255),
            "handler_byte_offset": _int(0, 255),
            "handler_jump_table_cpu": _str(),
            "entry_count": _int(1, 64),
            "sha256": _str(),
            "byte_length": _int(0),
            "evidence": {"$ref": "#/$defs/evidence_list"},
        },
    )

    defs["item_use_handler_resource"] = _obj(
        ["id", "handler_index", "handler_cpu", "classification", "kind", "evidence"],
        {
            "id": _str(),
            "handler_index": _int(0, 31),
            "handler_cpu": _str(),
            "classification": {"enum": ["decoded", "stub"]},
            "kind": {"enum": ["noop", "dispatch_guard_stub", "door_transition_handler",
                              "lift_table_handler", "hitbox_room_action", "sliding_tile_effect",
                              "flag_room_action", "room_animation_effect", "scripted_room_gate",
                              "world_x_flag_handler", "slot_scan_handler", "cymbals_handler"]},
            "item_records": _arr(_u8()),
            "item_names": _arr(_str()),
            "required_room": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
            "required_rooms": _arr(_u8()),
            "guard_vars": _arr(_obj(
                ["var", "op", "value"],
                {"var": _str(), "op": {"enum": ["eq", "ne", "lt", "ge"]}, "value": _int(0, 255)},
            )),
            "world_x_range": _obj(["min", "max_exclusive"], {"min": _u16(), "max_exclusive": _u16()}),
            "hitbox": _obj(
                ["kind", "center_x", "center_y", "half_x", "half_y"],
                {"kind": {"enum": ["f84c", "f81a"]}, "center_x": _u16(), "center_y": _u8(),
                 "half_x": _u8(), "half_y": _u8()},
            ),
            "alt_hitbox": _obj(
                ["kind", "center_x", "center_y", "half_x", "half_y"],
                {"kind": {"enum": ["f84c", "f81a"]}, "center_x": _u16(), "center_y": _u8(),
                 "half_x": _u8(), "half_y": _u8()},
            ),
            "hitbox_source": {"enum": ["static", "ambient_position", "vars"]},
            "hitbox_vars": _obj(
                ["center_x_lo_var", "center_x_hi_var", "center_y_var", "half_x", "half_y"],
                {"center_x_lo_var": _str(), "center_x_hi_var": _str(), "center_y_var": _str(),
                 "half_x": _u8(), "half_y": _u8()},
            ),
            "clear_display_slot": _b(),
            "set_vars": _arr(_obj(["var", "value"], {"var": _str(), "value": _u8()})),
            "inc_vars": _arr(_str()),
            "deferred_tile_updates": _arr(_obj(["tile", "x", "y"], {"tile": _u8(), "x": _u8(), "y": _u8()})),
            "table_tile_updates": {"enum": ["door_transition_table"]},
            "score_add": _int(0, 9999),
            "score_digit_position": {"type": ["integer", "null"], "minimum": 0, "maximum": 3},
            "sfx_id": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
            "sfx_resource": {"type": ["string", "null"]},
            "dispatch_sfx_chain": _arr(_u8()),
            "animation_slot": _obj(
                ["c0_from_slot_offset", "bf_value", "vector_cpu_lo", "vector_cpu_hi", "record_pointer",
                 "c1_value"],
                {"c0_from_slot_offset": _b(), "bf_value": _u8(), "vector_cpu_lo": _u8(),
                 "vector_cpu_hi": _u8(), "record_pointer": _b(), "c1_value": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
                 "c1_negate_world_x_check": _b()},
            ),
            "slot_scan": _obj(["record_filter", "display_y_set"], {"record_filter": _arr(_u8()), "display_y_set": _u8()}),
            "anim_request": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
            "inc_anim_index": _b(),
            "song_request": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
            "visited_flag_index": _u8(),
            "record_table_byte9": _b(),
            "execution": {"enum": ["full", "descriptive"]},
            "notes": _str(),
            "evidence": {"$ref": "#/$defs/evidence_list"},
        },
    )

    defs["instr_room_entry_init"] = _obj(
        ["op", "scratch_vars", "decor_state_var", "decor_state_value", "submode_var", "popup_var"],
        {
            "op": {"const": "room_entry_init"},
            "scratch_vars": _arr(_str(), 24, 24),
            "decor_state_var": _str(),
            "decor_state_value": _u8(),
            "submode_var": _str(),
            "popup_var": _str(),
            "emit_event": _str(),
        },
    )

    defs["instr_camera_sync"] = _obj(
        ["op", "ring_col_var", "map_col_var", "fine_var", "left_x_var", "left_x_hi_var"],
        {
            "op": {"const": "camera_sync"},
            "ring_col_var": _str(),
            "map_col_var": _str(),
            "fine_var": _str(),
            "left_x_var": _str(),
            "left_x_hi_var": _str(),
        },
    )

    defs["instr_fc11_tick"] = _obj(
        ["op", "script_mode_var", "popup_var", "frame_var", "cursor_var", "popup_tile_var",
         "popup_x_var", "popup_y_var", "popup_step_var", "popup_value_var", "mask_table",
         "wrap_value", "max_stride", "digit_thresholds", "row_count", "col_count", "attr_base",
         "cursor_limit_rule"],
        {
            "op": {"const": "fc11_tick"},
            "script_mode_var": _str(),
            "popup_var": _str(),
            "frame_var": _str(),
            "cursor_var": _str(),
            "popup_tile_var": _str(),
            "popup_x_var": _str(),
            "popup_y_var": _str(),
            "popup_step_var": _str(),
            "popup_value_var": _str(),
            "mask_table": _str(),
            "wrap_value": _u8(),
            "max_stride": _u8(),
            "digit_thresholds": _arr(_u16(), 3, 3),
            "row_count": _u8(),
            "col_count": _u8(),
            "attr_base": _u8(),
            "cursor_limit_rule": {"const": "wrap_to_zero_stops"},
            "emit_event": _str(),
        },
    )

    defs["instr_metasprite_draw"] = _obj(
        ["op", "descriptor_table", "descriptor_index", "y", "cursor_var"],
        {
            "op": {"const": "metasprite_draw"},
            "descriptor_table": _str(),
            "descriptor_index": {"$ref": "#/$defs/value"},
            "world_x": {"$ref": "#/$defs/value"},
            "x_var": _str(),
            "x_hi_var": _str(),
            "camera_left_var": _str(),
            "camera_left_hi_var": _str(),
            "y": {"$ref": "#/$defs/value"},
            "mirror_x": {"$ref": "#/$defs/value"},
            "cursor_var": _str(),
            "pattern_table": _u8(),
            "result_sprites_var": _str(),
            "result_cursor_delta_var": _str(),
            "emit_event": _str(),
        },
    )

    defs["instr_ppu_tile_update_enqueue"] = _obj(
        ["op", "tile", "x", "y", "queue_count_var"],
        {
            "op": {"const": "ppu_tile_update_enqueue"},
            "tile": {"$ref": "#/$defs/value"},
            "x": {"$ref": "#/$defs/value"},
            "y": {"$ref": "#/$defs/value"},
            "queue_count_var": _str(),
            "emit_event": _str(),
        },
    )

    defs["instr_ppu_tile_queue_tick"] = _obj(
        ["op", "queue_count_var", "consumed_count_var"],
        {
            "op": {"const": "ppu_tile_queue_tick"},
            "queue_count_var": _str(),
            "consumed_count_var": _str(),
            "emit_event": _str(),
        },
    )

    defs["instr_vblank_wait_tick"] = _obj(
        ["op", "enable_cooldown_write"],
        {
            "op": {"const": "vblank_wait_tick"},
            "popup_var": _str(),
            "cooldown_var": _str(),
            "cooldown_value": _u8(),
            "enable_cooldown_write": _b(),
            "emit_event": _str(),
        },
    )

    defs["instr_load_complete_slot_init"] = _obj(
        ["op", "room_id_var", "queue_a_vars", "queue_b_vars", "compact_vars", "display_slot_vars",
         "max_objects"],
        {
            "op": {"const": "load_complete_slot_init"},
            "room_id_var": _str(),
            "queue_a_vars": _arr(_str(), 4, 4),
            "queue_b_vars": _arr(_str(), 4, 4),
            "compact_vars": _arr(_str(), 320, 320),
            "display_slot_vars": _arr(_str(), 50, 50),
            "max_objects": _u8(),
            "emit_event": _str(),
        },
    )

    defs["instr_death_respawn_tick"] = _obj(
        ["op", "mode_var", "grounded_var", "anim_state_var", "submode_var", "accel_var",
         "dir_request_var", "fall_counter_var", "pickup_pending_var", "world_x_var",
         "screen_y_var", "checkpoint_world_x_lo_var", "checkpoint_world_x_hi_var",
         "checkpoint_screen_y_var", "meter_value_var", "meter_display_var", "meter_timer_var",
         "life_count_var", "room_id_var", "song_table", "desired_song_var", "countdown_var",
         "reset_vars", "preserve_vars", "anim_request_proc", "loading_var", "ticks_left_var",
         "emit_mode_event", "emit_respawn_event"],
        {
            "op": {"const": "death_respawn_tick"},
            "mode_var": _str(),
            "grounded_var": _str(),
            "anim_state_var": _str(),
            "anim_desired_var": _str(),
            "anim_index_var": _str(),
            "submode_var": _str(),
            "accel_var": _str(),
            "dir_request_var": _str(),
            "fall_counter_var": _str(),
            "pickup_pending_var": _str(),
            "world_x_var": _str(),
            "screen_y_var": _str(),
            "checkpoint_world_x_lo_var": _str(),
            "checkpoint_world_x_hi_var": _str(),
            "checkpoint_screen_y_var": _str(),
            "meter_value_var": _str(),
            "meter_display_var": _str(),
            "meter_timer_var": _str(),
            "life_count_var": _str(),
            "room_id_var": _str(),
            "song_table": _str(),
            "song_request_var": _str(),
            "desired_song_var": _str(),
            "countdown_var": _str(),
            "reset_vars": _arr(_str()),
            "preserve_vars": _arr(_str()),
            "anim_request_proc": _str(),
            "loading_var": _str(),
            "ticks_left_var": _str(),
            "emit_mode_event": _str(),
            "emit_respawn_event": _str(),
            "emit_game_over_event": _str(),
        },
    )

    return defs


def main() -> None:
    sch = json.loads(SCHEMA.read_text(encoding="utf-8"))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json"
    defs = sch["$defs"]

    # ---- top-level reset_profiles -------------------------------------
    sch["properties"]["reset_profiles"] = _arr({"$ref": "#/$defs/reset_profile"})

    # ---- new defs ------------------------------------------------------
    defs.update(build_new_defs())

    # ---- variable extensions -------------------------------------------
    vp = defs["variable"]["properties"]
    vp["scope"] = {"enum": ["room", "scene", "global"]}
    vp["persistence"] = {"enum": ["session", "room", "reset_cleared", "reset_preserved"]}
    vp["runtime_verified"] = _b()

    # ---- tilemap collision provenance ----------------------------------
    tp = defs["tilemap_resource"]["properties"]
    tp["collision_rule"] = {"enum": ["tile_group_aux_mask"]}
    tp["collision_formula"] = _str()
    tp["aux_table_ref"] = _str()
    tp["tile_group_table_ref"] = _str()
    tp["collision_mask_table_ref"] = _str()

    # ---- resources extensions ------------------------------------------
    rp = defs["resources"]["properties"]
    rp["metasprite_descriptors"] = _arr({"$ref": "#/$defs/metasprite_descriptors_resource"})
    rp["item_use_handler_table"] = _arr({"$ref": "#/$defs/item_use_handler_table_resource"})
    rp["item_use_handlers"] = _arr({"$ref": "#/$defs/item_use_handler_resource"})

    # ---- instruction oneOf additions ------------------------------------
    instr_oneof = defs["instruction"]["oneOf"]
    existing_refs = {r.get("$ref") for r in instr_oneof if isinstance(r, dict)}
    for name in ("instr_room_entry_init", "instr_camera_sync", "instr_fc11_tick",
                 "instr_metasprite_draw", "instr_ppu_tile_update_enqueue", "instr_ppu_tile_queue_tick",
                 "instr_vblank_wait_tick", "instr_load_complete_slot_init", "instr_death_respawn_tick"):
        ref = f"#/$defs/{name}"
        if ref not in existing_refs:
            instr_oneof.append({"$ref": ref})

    # ---- instr_item_use_attempt extensions ------------------------------
    ip = defs["instr_item_use_attempt"]["properties"]
    ip.update({
        "handler_table": _str(),
        "use_handler_descriptors": _b(),
        "record_table": _str(),
        "door_table": _str(),
        "lift_table": _str(),
        "compact_vars": _arr(_str(), 320, 320),
        "display_slot_vars": _arr(_str(), 50, 50),
        "display_slot_offset_var": _str(),
        "queue_a3_var": _str(),
        "visited_flag_vars": _arr(_str(), 8, 8),
        "lift_flag_vars": _arr(_str(), 9, 9),
        "trigger_y_var": _str(),
        "rope_record_index": _u8(),
        "rope_auto_table": _str(),
        "ppu_queue_count_var": _str(),
        "queue_b_vars": _arr(_str(), 4, 4),
        "queue_timer_vars": _arr(_str(), 4, 4),
        "legacy_unmatched_semantics": _b(),
    })

    # ---- instr_meter_add / instr_meter_tick extensions -------------------
    mp = defs["instr_meter_add"]["properties"]
    mp["dialog_mode_var"] = _str()
    mp["retry_counter_var"] = _str()
    mp["retry_gate_var"] = _str()
    mp["retry_gate_value"] = _u8()
    mt = defs["instr_meter_tick"]["properties"]
    mt["dialog_mode_var"] = _str()

    # ---- instr_t02_init_handler.target_vars ------------------------------
    defs["t02_init_handler"]["properties"]["target_vars"] = _arr(_str())

    # ---- scene_load optional room_entry_init / skip_room_change_reset -----
    sl = defs["scene_load"]["properties"]
    sl["room_entry_init"] = _obj(
        ["scratch_vars", "decor_state_var", "decor_state_value", "submode_var", "popup_var"],
        {
            "scratch_vars": _arr(_str(), 24, 24),
            "decor_state_var": _str(),
            "decor_state_value": _u8(),
            "submode_var": _str(),
            "popup_var": _str(),
        },
    )
    sl["skip_room_change_reset"] = _b()

    # ---- instr_scene_load_save_reset optional extras ----------------------
    sr = defs["instr_scene_load_save_reset"]["properties"]
    sr["clear_display_slots"] = _b()

    # ---- room_entry_init bindings on exit commit / respawn / death tick ----
    _rei = _obj(
        ["scratch_vars", "decor_state_var", "decor_state_value", "submode_var", "popup_var"],
        {
            "scratch_vars": _arr(_str(), 24, 24),
            "decor_state_var": _str(),
            "decor_state_value": _u8(),
            "submode_var": _str(),
            "popup_var": _str(),
        },
    )
    defs["instr_exit_transition_check"]["properties"]["room_entry_init"] = _rei
    defs["instr_death_respawn_tick"]["properties"]["room_entry_init"] = _rei

    # ---- deferred room-change song compare/update ($84D7-$84E6) ------------
    defs["instr_exit_transition_check"]["properties"]["song_pending_var"] = _str()
    defs["instr_audio_deferred_song_tick"]["properties"]["finalize_loading_var"] = _str()
    defs["instr_audio_deferred_song_tick"]["properties"]["finalize_ticks_left_var"] = _str()
    defs["instr_audio_deferred_song_tick"]["properties"]["finalize_exit_load_var"] = _str()
    defs["instr_song_update_pending"] = _obj(
        ["op", "pending_var", "room_id_var", "desired_var", "countdown_var", "song_table"],
        {
            "op": {"const": "song_update_pending"},
            "pending_var": _str(),
            "room_id_var": _str(),
            "desired_var": _str(),
            "countdown_var": _str(),
            "countdown_value": _u8(),
            "song_table": _str(),
        },
    )
    instr_oneof = defs["instruction"]["oneOf"]
    if {"$ref": "#/$defs/instr_song_update_pending"} not in instr_oneof:
        instr_oneof.append({"$ref": "#/$defs/instr_song_update_pending"})

    # ---- hidden_secrets_tick popup configuration --------------------------
    hp = defs["instr_hidden_secrets_tick"]["properties"]
    hp.update({
        "increment_popup": _b(),
        "popup_tile_var": _str(),
        "popup_x_var": _str(),
        "popup_y_var": _str(),
        "popup_step_var": _str(),
        "popup_value_var": _str(),
        "popup_tile_value": _u8(),
        "popup_x_offset": _u8(),
        "popup_y_offset": _u8(),
        "popup_clear_scratch_value": _u8(),
        "scratch_vars": _arr(_str(), 24, 24),
        "song_request": {"type": ["integer", "null"], "minimum": 0, "maximum": 255},
    })

    # ---- item_use_rule hitbox_room_action refinements ---------------------
    for v in defs["item_use_rule"]["oneOf"]:
        if v.get("properties", {}).get("handler_kind", {}).get("const") == "hitbox_room_action":
            p = v["properties"]
            p["handler_index"] = _u8()
            p["handler_cpu"] = _str()
            p["clear_display_slot"] = _b()
            p["deferred_tile_updates"] = _arr(
                _obj(["tile", "x", "y"], {"tile": _u8(), "x": _u8(), "y": _u8()}))
            p["room_guard"] = {"type": ["integer", "null"], "minimum": 0, "maximum": 255}

    # ---- meter sub-config extras (dialog gate + retry counter) --------------
    mp2 = defs["instr_room_scripts_tick"]["properties"]["meter"]["properties"]
    mp2["dialog_mode_var"] = _str()
    mp2["retry_counter_var"] = _str()
    mp2["retry_gate_var"] = _str()
    mp2["retry_gate_value"] = _u8()

    # ---- instr_t02_handlers_tick meter extras ------------------------------
    t02i = defs["instr_t02_handlers_tick"]["properties"]
    t02i["dialog_mode_var"] = _str()
    t02i["retry_counter_var"] = _str()
    t02i["retry_gate_var"] = _str()
    t02i["retry_gate_value"] = _u8()

    # ---- provenance, unresolved item and byte_length refinements -----------
    prov_p = defs["provenance"]["properties"]
    prov_p["phase14_evidence_index"] = {"type": ["object", "string"]}
    prov_p["runtime_verification_summary"] = {"type": "object"}
    prov_p["reset_profiles"] = _arr(_str())
    ui = defs["unresolved_item"]["properties"]
    ui["runtime_verified"] = _b()
    for tok in ("STATIC_ONLY", "UNRESOLVED", "INFERENCE"):
        if tok not in ui["classification"]["enum"]:
            ui["classification"]["enum"].append(tok)
    defs["metasprite_descriptors_resource"]["properties"]["byte_length"] = {"type": "integer", "minimum": 0}
    defs["item_use_handler_table_resource"]["properties"]["byte_length"] = {"type": "integer", "minimum": 0}

    sp = defs["instr_oam_player_sprites"]["properties"]
    sp["stun_draw"] = _obj(
        ["frame_base", "frame_shift", "frame_mask", "min_anim_state", "screen_y_min",
         "screen_y_var", "anim_state_var", "fall_counter_var"],
        {"frame_base": _u8(), "frame_shift": _u8(), "frame_mask": _u8(), "min_anim_state": _u8(),
         "screen_y_min": _u8(), "screen_y_var": _str(), "anim_state_var": _str(),
         "fall_counter_var": _str()},
    )

    # ---- room_script_entry kinds -------------------------------------------
    kinds = defs["room_script_entry"]["properties"]["kind"]["enum"]
    for k in ("control_machine_draw", "bank8_scratch_particles", "bonus_entity_group_room11",
              "bonus_entity_group_room2f", "dragon_egg_lair_effect"):
        if k not in kinds:
            kinds.append(k)

    # ---- instr_room_scripts_tick extensions --------------------------------
    rs = defs["instr_room_scripts_tick"]["properties"]
    rs["display_slot_offset_var"] = _str()
    rs["display_slot_vars"] = _arr(_str(), 50, 50)
    rs["compact_vars"] = _arr(_str(), 320, 320)
    rs["t13_dialog_guard_var"] = _str()

    rs["bridge_animation"]["properties"].update({
        "cursor_var": _str(),
        "left_x_var": _str(),
        "left_x_hi_var": _str(),
        "tile": _u8(),
        "world_x_base": _u16(),
        "attr": _u8(),
        "draw_enabled": _b(),
    })
    rs["mine_cart_trigger"]["properties"].update({
        "player_anim_state_var": _str(),
        "cursor_var": _str(),
        "metasprite_descriptor_table": _str(),
        "metasprite_descriptor_index": _u8(),
        "metasprite_world_x": _u16(),
        "metasprite_y": _u8(),
        "grounded_var": _str(),
        "air_frames_var": _str(),
    })
    rs["dynamite_blast_sequence"]["properties"].update({
        "player_anim_state_var": _str(),
        "cursor_var": _str(),
        "frame_var": _str(),
        "metasprite_descriptor_table": _str(),
        "metasprite_descriptor_index": _u8(),
        "metasprite_world_x": _u16(),
        "metasprite_y": _u8(),
        "held_tile": _u8(),
        "held_world_x": _u16(),
        "held_y": _u8(),
        "held_attr": _u8(),
        "deferred_tile_updates": _arr(
            _obj(["tile", "x", "y"], {"tile": _u8(), "x": _u8(), "y": _u8()})),
        "ppu_queue_count_var": _str(),
        "deferred_emit_event": _str(),
    })

    rs["control_machine_draw"] = _obj(
        ["flag_var", "world_x", "y", "y_overlay", "tile_main", "tile_overlay", "attr_table"],
        {
            "flag_var": _str(), "world_x": _u16(), "y": _u8(), "y_overlay": _u8(),
            "tile_main": _u8(), "tile_overlay": _u8(), "attr_table": _str(),
            "cursor_var": _str(), "columns": _u8(),
        },
    )
    rs["b9fa_scratch_particles"] = _obj(
        ["scratch_vars", "decor_state_var", "flag_03c5_var", "player_screen_x_var",
         "player_screen_y_var", "player_mode_var", "submode_var", "rng_vars", "rng_result_var",
         "cursor_var", "frame_var", "queue_b_vars", "retry_counter_var"],
        {
            "scratch_vars": _arr(_str(), 24, 24),
            "decor_state_var": _str(), "flag_03c5_var": _str(),
            "player_screen_x_var": _str(), "player_screen_y_var": _str(),
            "player_mode_var": _str(), "submode_var": _str(),
            "player_world_x_var": _str(), "left_x_var": _str(), "left_x_hi_var": _str(),
            "rng_vars": _arr(_str(), 3, 3), "rng_result_var": _str(),
            "cursor_var": _str(), "frame_var": _str(),
            "queue_b_vars": _arr(_str(), 4, 4),
            "retry_counter_var": _str(),
            "scroll_gate_var": _str(), "scroll_x_var": _str(),
            "spawn_record_words": _arr(_u8()),
            "submode_records": _arr(_u8()),
            "submode_trigger_record": _u8(),
            "submode_trigger_replacement": _u8(),
            "b5_var": _str(),
            "meter": rs["meter"],
        },
    )
    rs["b252_bonus_group"] = _obj(
        ["scratch_vars", "player_world_x_var", "player_screen_y_var", "left_x_var", "left_x_hi_var",
         "frame_var", "rng_vars", "rng_result_var", "cursor_var", "meter"],
        {
            "scratch_vars": _arr(_str(), 24, 24),
            "player_world_x_var": _str(), "player_screen_y_var": _str(),
            "left_x_var": _str(), "left_x_hi_var": _str(),
            "frame_var": _str(), "rng_vars": _arr(_str(), 3, 3), "rng_result_var": _str(),
            "cursor_var": _str(), "meter": rs["meter"],
            "fall_counter_var": _str(),
        },
    )
    rs["b129_bonus_group"] = _obj(
        ["scratch_vars", "player_world_x_var", "player_screen_y_var", "left_x_var", "left_x_hi_var",
         "frame_var", "rng_vars", "rng_result_var", "cursor_var", "meter", "meter_timer_var"],
        {
            "scratch_vars": _arr(_str(), 24, 24),
            "player_world_x_var": _str(), "player_screen_y_var": _str(),
            "left_x_var": _str(), "left_x_hi_var": _str(),
            "frame_var": _str(), "rng_vars": _arr(_str(), 3, 3), "rng_result_var": _str(),
            "cursor_var": _str(), "meter": rs["meter"], "meter_timer_var": _str(),
            "fall_counter_var": _str(),
        },
    )
    rs["dragon_egg_lair"] = _obj(
        ["scratch_vars", "stage_var", "mask_var", "egg_x", "egg_y", "egg_state", "flash_timer",
         "stun_var", "completion_latch", "completion_effective", "nest_screen_y",
         "player_world_x_var", "player_screen_x_var", "player_screen_y_var",
         "player_anim_state_var", "player_anim_desired_var", "player_grounded_var",
         "player_vel_y_var", "player_air_frames_var", "player_mode_var", "pickup_pending_var",
         "fall_counter_var", "dir_request_var", "dir_active_var", "accel_var", "frame_var",
         "left_x_var", "left_x_hi_var", "cursor_var", "rng_vars", "rng_result_var",
         "queue_b_vars", "nest_descriptors_table", "stage_draws_table", "meter",
         "anim_request_proc"],
        {
            "scratch_vars": _arr(_str(), 18, 18),
            "stage_var": _str(), "mask_var": _str(), "egg_x": _str(), "egg_y": _str(),
            "egg_state": _str(), "flash_timer": _str(), "stun_var": _str(),
            "completion_latch": _str(), "completion_effective": _str(), "nest_screen_y": _str(),
            "player_world_x_var": _str(), "player_screen_x_var": _str(),
            "player_screen_y_var": _str(), "player_anim_state_var": _str(),
            "player_anim_desired_var": _str(), "player_grounded_var": _str(),
            "player_vel_y_var": _str(), "player_air_frames_var": _str(),
            "player_mode_var": _str(), "pickup_pending_var": _str(), "fall_counter_var": _str(),
            "dir_request_var": _str(), "dir_active_var": _str(), "accel_var": _str(),
            "frame_var": _str(), "left_x_var": _str(), "left_x_hi_var": _str(),
            "cursor_var": _str(), "rng_vars": _arr(_str(), 3, 3), "rng_result_var": _str(),
            "queue_b_vars": _arr(_str(), 4, 4),
            "nest_descriptors_table": _str(), "stage_draws_table": _str(),
            "stage_masks_table": _str(), "egg_motion_table": _str(),
            "meter": rs["meter"], "anim_request_proc": _str(),
            "entry_world_x_hi_min": _u8(),
            "cave_world_x_hi": _u8(),
            "cave_y_threshold": _u8(), "cave_y_mask_threshold": _u8(),
            "cave_latch_y_threshold": _u8(), "cave_mask_y_threshold": _u8(),
            "completion_world_x": _u16(),
            "egg_records": _arr(_u8()),
            "sfx_id": _u8(), "nest_world_x_base": _u16(), "egg_screen_world_base": _u16(),
            "egg_trigger_x_13": _u8(), "egg_trigger_x_02": _u8(),
            "egg_trigger_y_13": _u8(), "egg_trigger_y_02": _u8(),
            "completion_draws": _arr(_obj(
                ["helper", "tile", "world_x", "y", "attr"],
                {"helper": {"enum": ["D7DD", "D85A"]}, "tile": _u8(), "world_x": _u16(),
                 "y": _u8(), "attr": _u8()})),
            "falling_egg_tile": _u8(),
            "stage_draw_bytes": _u8(),
        },
    )

    text = json.dumps(sch, indent=2) + "\n"
    SCHEMA.write_text(text, encoding="utf-8")
    DOCS_SCHEMA.write_text(text, encoding="utf-8")
    print("schema patched to v0.13.0 Revision 2; copies identical:",
          SCHEMA.read_bytes() == DOCS_SCHEMA.read_bytes(),
          "bytes:", SCHEMA.stat().st_size)


if __name__ == "__main__":
    main()
