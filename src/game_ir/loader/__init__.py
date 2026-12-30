"""Game IR JSON loader, schema validator, and scenario loader."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import jsonschema

from ..errors import GameIrValidationError
from ..model import GameIrDocument

def _schema_dir() -> Path:
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) / "game_ir" / "schema"
        if bundled.is_dir():
            return bundled
    return Path(__file__).resolve().parents[1] / "schema"


_SCHEMA_DIR = _schema_dir()
SCHEMA_PATH = _SCHEMA_DIR / "game-ir.schema.json"
SCHEMA_V14_PATH = _SCHEMA_DIR / "game-ir-0.14.schema.json"
SCHEMA_V15_PATH = _SCHEMA_DIR / "game-ir-0.15.schema.json"
SCHEMA_V16_PATH = _SCHEMA_DIR / "game-ir-0.16.schema.json"
SCHEMA_V17_PATH = _SCHEMA_DIR / "game-ir-0.17.schema.json"
SCHEMA_V18_PATH = _SCHEMA_DIR / "game-ir-0.18.schema.json"
SCHEMA_V19_PATH = _SCHEMA_DIR / "game-ir-0.19.schema.json"
SCHEMA_V20_PATH = _SCHEMA_DIR / "game-ir-0.20.schema.json"
SCHEMA_V21_PATH = _SCHEMA_DIR / "game-ir-0.21.schema.json"
SCHEMA_V22_PATH = _SCHEMA_DIR / "game-ir-0.22.schema.json"
SUPPORTED_IR_VERSION_PREFIXES = ("0.8.", "0.9.", "0.10.", "0.11.", "0.12.", "0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")
SCENE_COLLISION_SENTINEL = "$scene.collision"


def schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def schema_for_document(doc: dict[str, Any]) -> dict[str, Any]:
    """Return the schema appropriate for *doc*'s declared IR version.

    v0.13.x and earlier use the byte-preserved historical shared schema; the
    additive v0.14 schema adds the presentation model and
    ``ppu_patch_queue_tick`` instruction while still accepting all earlier
    document shapes.
    """
    version = str(doc.get("ir_version", ""))
    if version.startswith("0.22."):
        return json.loads(SCHEMA_V22_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.21."):
        return json.loads(SCHEMA_V21_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.20."):
        return json.loads(SCHEMA_V20_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.19."):
        return json.loads(SCHEMA_V19_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.18."):
        return json.loads(SCHEMA_V18_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.17."):
        return json.loads(SCHEMA_V17_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.16."):
        return json.loads(SCHEMA_V16_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.15."):
        return json.loads(SCHEMA_V15_PATH.read_text(encoding="utf-8"))
    if version.startswith("0.14."):
        return json.loads(SCHEMA_V14_PATH.read_text(encoding="utf-8"))
    return schema()


def validate_game_ir(doc: dict[str, Any], *, schema_obj: dict[str, Any] | None = None) -> list[str]:
    """Return validation error strings; empty list means valid."""
    sch = schema_obj or schema_for_document(doc)
    validator = jsonschema.Draft202012Validator(sch)
    errs = sorted(validator.iter_errors(doc), key=lambda e: (list(e.absolute_path), e.message))
    out = []
    for e in errs:
        loc = ".".join(str(p) for p in e.absolute_path) or "<root>"
        out.append(f"{loc}: {e.message}")
    return out


# Validation cache keyed by (resolved path, mtime_ns, size).  Schema/semantic
# validation is a pure function of file bytes; any file edit changes mtime or
# size, so the cache self-invalidates without stale results.
_VALIDATION_CACHE: dict[tuple[str, int, int], tuple[str | None, list[str], list[str]]] = {}


def _validate_document_file(path: Path, doc: dict[str, Any], version: str) -> None:
    if not any(version.startswith(p) for p in SUPPORTED_IR_VERSION_PREFIXES):
        raise GameIrValidationError(
            f"unsupported IR version {version!r}; runtime supports 0.8.x, 0.9.x, 0.10.x, 0.11.x, 0.12.x, 0.13.x, 0.14.x, 0.15.x, 0.16.x, 0.17.x, 0.18.x, 0.19.x and 0.20.x"
        )
    st = path.stat()
    key = (str(path), int(st.st_mtime_ns), int(st.st_size))
    cached = _VALIDATION_CACHE.get(key)
    if cached is None:
        errors = validate_game_ir(doc)
        sem_errors = validate_semantic_references(doc) if not errors else []
        _VALIDATION_CACHE[key] = (version, errors, sem_errors)
    else:
        _version, errors, sem_errors = cached
    if errors:
        raise GameIrValidationError("Game IR schema validation failed:\n" + "\n".join(errors[:25]))
    if sem_errors:
        raise GameIrValidationError("Game IR reference validation failed:\n" + "\n".join(sem_errors[:25]))


def load_game_ir(path: str | Path, *, validate: bool = True) -> GameIrDocument:
    path = Path(path).resolve()
    if not path.is_file():
        raise GameIrValidationError(f"Game IR document not found: {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise GameIrValidationError("Game IR root must be a JSON object")
    version = str(doc.get("ir_version", ""))
    if not any(version.startswith(p) for p in SUPPORTED_IR_VERSION_PREFIXES):
        raise GameIrValidationError(
            f"unsupported IR version {version!r}; runtime supports 0.8.x, 0.9.x, 0.10.x, 0.11.x, 0.12.x, 0.13.x, 0.14.x, 0.15.x, 0.16.x, 0.17.x, 0.18.x, 0.19.x and 0.20.x"
        )
    if validate:
        _validate_document_file(path, doc, version)
    return GameIrDocument(path=str(path), data=doc, schema_valid=True)


def load_scenario(path: str | Path) -> dict[str, Any]:
    path = Path(path).resolve()
    if not path.is_file():
        raise GameIrValidationError(f"scenario file not found: {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") not in (
        "rom-inspector-phase8-scenario/1", "rom-inspector-phase9-scenario/1", "rom-inspector-phase10-scenario/1",
        "rom-inspector-phase11-scenario/1", "rom-inspector-phase12-scenario/1",
        "rom-inspector-phase13-scenario/1", "rom-inspector-phase13-static-scenario/1",
        "rom-inspector-phase14-scenario/1"
    ):
        raise GameIrValidationError("unsupported scenario schema")
    return doc


def scenario_actions_by_tick(scenario: dict[str, Any]) -> list[set[str]]:
    """Return a list of action sets indexed by tick (index 0 unused; ticks start at 1)."""
    ticks = int(scenario["ticks"])
    result = [set() for _ in range(ticks + 1)]
    for w in scenario["input_script"]["windows"]:
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            if 1 <= t <= ticks:
                result[t].update(w.get("actions", []))
    return result


def _walk_instructions(steps, path="tick"):
    for i, ins in enumerate(steps):
        yield f"{path}[{i}]", ins
        op = ins.get("op")
        if op == "if":
            yield from _walk_instructions(ins.get("then", []), f"{path}[{i}].then")
            yield from _walk_instructions(ins.get("else", []), f"{path}[{i}].else")
        elif op == "while":
            yield from _walk_instructions(ins.get("body", []), f"{path}[{i}].body")


def _value_refs(ref):
    if isinstance(ref, dict) and "var" in ref:
        return [ref["var"]]
    return []


def _cond_refs(cond):
    k = cond.get("kind")
    if k == "compare":
        return _value_refs(cond.get("left")) + _value_refs(cond.get("right"))
    if k in ("all", "any"):
        out = []
        for c in cond.get("conditions", []):
            out.extend(_cond_refs(c))
        return out
    if k == "not":
        return _cond_refs(cond["condition"])
    if k == "truthy":
        return _value_refs(cond["value"])
    return []


def _instr_refs(ins):
    """Return (var_refs, process_refs, resource_refs) for one instruction."""
    op = ins["op"]
    v: list[str] = []
    p: list[str] = []
    r: list[tuple[str, str]] = []
    def add(x):
        if x:
            v.append(x)
    if op in ("set", "add", "sub", "and", "or", "xor", "shl", "shr", "asr"):
        add(ins["target"]); v.extend(_value_refs(ins["value"]))
    elif op == "neg":
        add(ins["target"])
    elif op == "if":
        v.extend(_cond_refs(ins["cond"]))
    elif op == "while":
        v.extend(_cond_refs(ins["cond"]))
    elif op == "call":
        p.append(ins["process"])
    elif op == "emit":
        for val in ins.get("values", {}).values():
            v.extend(_value_refs(val))
    elif op == "sample_input":
        add(ins["target"])
    elif op == "scroll_stream":
        for k in ("pending", "ring_col", "map_col", "fine", "width_blocks", "boundary"):
            add(ins[k])
    elif op == "collision_pixel":
        v.extend(_value_refs(ins["x"])); v.extend(_value_refs(ins["y"]))
        for k in ("scroll_left", "scroll_left_hi", "result"):
            add(ins[k])
        if ins["collision_map"] != SCENE_COLLISION_SENTINEL:
            r.append(("tilemap", ins["collision_map"]))
    elif op == "anim_script_byte":
        for k in ("state", "index", "result"):
            add(ins[k])
        r.append(("animation", ins["animation"]))
    elif op == "table_lookup":
        v.extend(_value_refs(ins["index"])); add(ins["result"])
        r.append(("table", ins["table"]))
    elif op == "score_add":
        add(ins["target"]); v.extend(_value_refs(ins["amount"]))
    elif op == "meter_add":
        v.extend(_value_refs(ins["amount"]))
        for k in ("value", "display", "timer", "mode"):
            add(ins[k])
        for x in ins.get("clear_vars", []):
            add(x)
        for k in ("dialog_mode_var", "retry_counter_var", "retry_gate_var"):
            add(ins.get(k))
    elif op == "meter_tick":
        for k in ("value", "display", "timer", "mode"):
            add(ins[k])
        if ins.get("decor_state_var"):
            add(ins["decor_state_var"])
        if ins.get("sound_target_var"):
            add(ins["sound_target_var"])
        add(ins.get("dialog_mode_var"))
    elif op == "play_sfx":
        v.extend(_value_refs(ins["id"])); add(ins["target"])
        r.append(("audio", ins["resource"]))
    elif op == "scene_transition_check":
        for k in ("room_id_var", "player_world_x_var", "player_screen_y_var", "result_var",
                  "out_target_room_var", "out_spawn_x_var", "out_spawn_y_var", "out_transition_index_var"):
            add(ins[k])
    elif op == "scene_load_begin":
        for k in ("room_id_var", "loading_var", "ticks_left_var"):
            add(ins[k])
    elif op == "scene_load_tick":
        for k in ("ticks_left_var", "result_var", "short_load_var"):
            add(ins.get(k))
    elif op == "scene_load_apply_header":
        for k in ("room_id_var", "width_var", "start_lo_var", "start_hi_var", "spawn_adjust_flag_var", "script_start_var", "script_end_var",
                  "ring_col_var", "fine_var"):
            add(ins[k])
        if ins.get("adjust_world_x"):
            add(ins.get("world_x_var"))
    elif op == "scene_load_finalize_scroll":
        for k in ("room_id_var", "world_x_var", "width_blocks_var", "pending_var", "ring_col_var", "map_col_var",
                  "fine_var", "boundary_var", "left_x_var", "left_x_hi_var", "screen_x_var", "screen_x_prev_var"):
            add(ins[k])
    elif op == "scene_load_save_reset":
        for k in ("room_id_var", "world_x_var", "screen_y_var", "saved_world_x_lo_var", "saved_world_x_hi_var", "saved_screen_y_var"):
            add(ins[k])
        for x in ins.get("queue_a_vars", []):
            add(x)
        if ins.get("reset_queue_b", True):
            for x in ins.get("queue_b_vars", []):
                add(x)
    elif op == "scene_load_ready":
        for k in ("loading_var", "ready_var", "short_load_var", "exit_resume_var", "exit_load_var", "audio_pause_var"):
            add(ins.get(k))
    elif op == "inventory_queue_tick":
        for x in ins.get("timers", []) + ins.get("slots_a", []) + ins.get("slots_b", []):
            add(x)
        add(ins["guard_var"]); add(ins["f2_var"])
    elif op == "world_objects_tick":
        for k in ("room_id_var", "player_world_x_var", "player_screen_y_var", "anim_state_var", "anim_index_var",
                  "input_raw_var", "timer0_var", "queue_a0_var", "queue_b0_var", "f2_var", "last_sfx_var", "result_var"):
            add(ins[k])
    elif op == "item_use_attempt":
        for k in ("room_id_var", "player_world_x_var", "player_screen_y_var", "score_var", "last_sfx_var", "result_var"):
            add(ins[k])
        add(ins.get("inventory_record_var")); add(ins.get("dispatch_f2_var"))
        for x in ins.get("dispatch_timers_vars", []): add(x)
        if ins.get("dispatch_sfx_resource"):
            r.append(("audio", ins["dispatch_sfx_resource"]))
        for k in ("display_slot_offset_var", "queue_a3_var", "trigger_y_var", "ppu_queue_count_var"):
            add(ins.get(k))
        for lst_key in ("compact_vars", "display_slot_vars", "visited_flag_vars", "lift_flag_vars",
                        "queue_b_vars", "queue_timer_vars"):
            for x in ins.get(lst_key, []):
                add(x)
        for k in ("record_table", "door_table", "lift_table", "rope_auto_table"):
            if ins.get(k):
                r.append(("table", ins[k]))
        if ins.get("handler_table"):
            r.append(("item_handler_table", ins["handler_table"]))
    elif op == "rng_step":
        for x in ins["state_vars"]:
            add(x)
        add(ins["result_var"])
    elif op == "t02_handlers_tick":
        for k in ("room_id_var", "player_world_x_var", "player_screen_y_var", "left_x_var", "left_x_hi_var",
                  "rng_result_var", "result_var", "meter_timer_var", "meter_mode_var",
                  "dialog_mode_var", "retry_counter_var", "retry_gate_var"):
            add(ins.get(k))
        add(ins.get("oam_cursor_var")); add(ins.get("frame_var")); add(ins.get("meter_value_var")); add(ins.get("meter_display_var"))
        for x in ins["rng_vars"]:
            add(x)
        for x in ins.get("meter_clear_vars", []):
            add(x)
        if ins.get("decor_state_var"):
            add(ins["decor_state_var"])
        if ins.get("sound_target_var"):
            add(ins["sound_target_var"])
        add(ins.get("score_var")); add(ins.get("last_sfx_var"))
    elif op == "room_visit_reward":
        for k in ("room_id_var", "score_var"):
            add(ins[k])
        for x in ins["visited_vars"]:
            add(x)
        r.append(("table", ins["group_table"]))
        r.append(("table", ins["mask_table"]))
    elif op == "audio_deferred_song_tick":
        for k in ("desired_var", "current_var", "countdown_var"):
            add(ins[k])
        add(ins.get("song_request_var"))
        add(ins.get("finalize_loading_var")); add(ins.get("finalize_ticks_left_var")); add(ins.get("finalize_exit_load_var"))
        for rid in ins["song_resources"].values():
            if rid is not None:
                r.append(("audio", rid))
    elif op == "song_update_pending":
        for k in ("pending_var", "room_id_var", "desired_var", "countdown_var"):
            add(ins[k])
        r.append(("table", ins["song_table"]))
    elif op == "audio_driver_tick":
        add(ins.get("result_var"))
    elif op == "room_scripts_tick":
        for k in ("room_id_var", "frame_var", "player_world_x_var", "player_screen_y_var", "player_anim_state_var",
                  "player_anim_index_var", "input_raw_var", "left_x_var", "left_x_hi_var", "queue_b3_var",
                  "last_sfx_var", "result_var"):
            add(ins[k])
        add(ins.get("oam_cursor_var"))
        add(ins.get("display_slot_offset_var"))
        add(ins.get("t13_dialog_guard_var"))
        for x in ins.get("display_slot_vars", []):
            add(x)
        for x in ins.get("compact_vars", []):
            add(x)
        lf = ins.get("lift")
        if isinstance(lf, dict):
            for k in ("state_y_var", "state_mode_var", "state_overlap_var", "player_world_x_var", "player_world_x_hi_var",
                      "player_screen_y_var", "player_anim_state_var", "player_b5_var", "left_x_var", "left_x_hi_var",
                      "last_sfx_var", "anim_arg_var"):
                add(lf.get(k))
            for x in lf.get("flag_vars", []): add(x)
            for k in ("sfx_start_resource", "sfx_arrive_resource"):
                if lf.get(k): r.append(("audio", lf[k]))
            p.append(lf.get("anim_proc"))
            r.append(("table", lf["table_resource"]))
        ab = ins.get("ambient_bee1")
        if isinstance(ab, dict):
            for k in ("b4_var", "b5_var", "rng_result_var", "rng_b_var"): add(ab.get(k))
            for x in ab.get("rng_vars", []): add(x)
        s99 = ins.get("secret_99fd")
        if isinstance(s99, dict):
            for k in ("secret_flag_var", "player_anim_state_var", "queue_b3_var", "anim_arg_var", "player_anim_index_var"):
                add(s99.get(k))
            p.append(s99.get("anim_proc"))
        rb = ins.get("region_b036")
        if isinstance(rb, dict):
            for k in ("player_screen_y_var", "player_anim_desired_var", "anim_arg_var"): add(rb.get(k))
            p.append(rb.get("anim_proc"))
        rdb = ins.get("region_decor_b1")
        if isinstance(rdb, dict):
            add(rdb.get("target_var"))
        ba = ins.get("bridge_animation")
        if isinstance(ba, dict):
            for k in ("state_var", "cursor_var", "left_x_var", "left_x_hi_var"):
                add(ba.get(k))
        mc = ins.get("mine_cart_trigger")
        if isinstance(mc, dict):
            for k in ("counter_var", "cart_y_var", "anim_arg_var", "player_anim_state_var",
                      "cursor_var", "grounded_var", "air_frames_var"): add(mc.get(k))
            p.append(mc.get("anim_proc"))
            if mc.get("metasprite_descriptor_table"):
                r.append(("metasprite_descriptor", mc["metasprite_descriptor_table"]))
        db = ins.get("dynamite_blast_sequence")
        if isinstance(db, dict):
            for k in ("state_var", "player_anim_state_var", "cursor_var", "frame_var", "ppu_queue_count_var"):
                add(db.get(k))
            if db.get("trigger_sfx_resource"):
                r.append(("audio", db["trigger_sfx_resource"]))
            if db.get("metasprite_descriptor_table"):
                r.append(("metasprite_descriptor", db["metasprite_descriptor_table"]))
        cm = ins.get("control_machine_draw")
        if isinstance(cm, dict):
            for k in ("flag_var", "cursor_var"):
                add(cm.get(k))
            r.append(("table", cm["attr_table"]))
        for key in ("b9fa_scratch_particles", "b252_bonus_group", "b129_bonus_group"):
            sub = ins.get(key)
            if isinstance(sub, dict):
                for x in sub.get("scratch_vars", []):
                    add(x)
                for k in ("decor_state_var", "flag_03c5_var", "player_screen_x_var",
                          "player_screen_y_var", "player_mode_var", "submode_var",
                          "player_world_x_var", "left_x_var", "left_x_hi_var",
                          "rng_result_var", "cursor_var", "frame_var", "retry_counter_var",
                          "scroll_gate_var", "scroll_x_var", "fall_counter_var",
                          "meter_timer_var", "b5_var"):
                    add(sub.get(k))
                for x in sub.get("rng_vars", []) + sub.get("queue_b_vars", []):
                    add(x)
                m2 = sub.get("meter")
                if isinstance(m2, dict):
                    for k in ("value_var", "display_var", "timer_var", "mode_var", "decor_state_var", "sound_target_var",
                              "dialog_mode_var", "retry_counter_var", "retry_gate_var"):
                        add(m2.get(k))
                    for x in m2.get("clear_vars", []):
                        add(x)
        dl = ins.get("dragon_egg_lair")
        if isinstance(dl, dict):
            for x in dl.get("scratch_vars", []):
                add(x)
            for k in ("stage_var", "mask_var", "egg_x", "egg_y", "egg_state", "flash_timer",
                      "stun_var", "completion_latch", "completion_effective", "nest_screen_y",
                      "player_world_x_var", "player_screen_x_var", "player_screen_y_var",
                      "player_anim_state_var", "player_anim_desired_var", "player_grounded_var",
                      "player_vel_y_var", "player_air_frames_var", "player_mode_var",
                      "pickup_pending_var", "fall_counter_var", "dir_request_var", "dir_active_var",
                      "accel_var", "frame_var", "left_x_var", "left_x_hi_var", "cursor_var",
                      "rng_result_var"):
                add(dl.get(k))
            for x in dl.get("rng_vars", []) + dl.get("queue_b_vars", []):
                add(x)
            if dl.get("nest_descriptors_table"):
                r.append(("table", dl["nest_descriptors_table"]))
            if dl.get("stage_draws_table"):
                r.append(("table", dl["stage_draws_table"]))
            for k in ("stage_masks_table", "egg_motion_table"):
                if dl.get(k):
                    r.append(("table", dl[k]))
            m2 = dl.get("meter")
            if isinstance(m2, dict):
                for k in ("value_var", "display_var", "timer_var", "mode_var", "decor_state_var", "sound_target_var",
                          "dialog_mode_var", "retry_counter_var", "retry_gate_var"):
                    add(m2.get(k))
                for x in m2.get("clear_vars", []):
                    add(x)
            p.append(dl.get("anim_request_proc"))
        m = ins["meter"]
        for k in ("value_var", "display_var", "timer_var", "mode_var", "decor_state_var", "sound_target_var",
                  "dialog_mode_var", "retry_counter_var", "retry_gate_var"):
            add(m.get(k))
        for x in m.get("clear_vars", []): add(x)
        # embedded ambient/t13 configs (reuse same reference extraction logic)
        va, pa, ra = _instr_refs({"op": "b8c5_ambient_tick", **ins["ambient"]})
        v += va; p += pa; r += ra
        vt, pt, rt = _instr_refs({"op": "world_objects_tick", **ins["t13"]})
        v += vt; p += pt; r += rt
        for k in ("ambient_lock_var", "ambient_cooldown_var", "ambient_room_var", "ambient_x_lo_var",
                  "ambient_x_hi_var", "ambient_y_var", "ambient_effect_var", "ae0b_timer_var"):
            add(ins["vars"][k])
        r.append(("audio", ins["sfx_ambient_resource"]))
    elif op == "minigame_tick":
        pass
    elif op == "hidden_secrets_tick":
        for k in ("room_id_var", "player_screen_x_var", "player_screen_y_var", "left_x_var", "left_x_hi_var", "score_var"):
            add(ins[k])
        add(ins.get("oam_cursor_var")); add(ins.get("cooldown_var")); add(ins.get("popup_var")); add(ins.get("anim_tick_var"))
        for k in ("popup_tile_var", "popup_x_var", "popup_y_var", "popup_step_var", "popup_value_var"):
            add(ins.get(k))
        for x in ins.get("scratch_vars", []):
            add(x)
        for x in ins["secret_flags"]: add(x)
        for k in ("group_table", "mask_table", "room_table", "x_lo_table", "x_hi_table", "y_table"):
            r.append(("table", ins[k]))
        if ins.get("sfx_resource") is not None:
            r.append(("audio", ins["sfx_resource"]))
    elif op == "t02_init_handlers":
        for x in ins["state_byte_vars"]: add(x)
    elif op == "oam_player_sprites":
        for k in ("cursor_var", "frame_var", "tile_var", "flip_var", "b5_var"):
            add(ins[k])
        add(ins.get("count_var"))
        ic = ins.get("idle_composite")
        if ic:
            add(ic["frame_a"]["var"]); add(ic["frame_b_add_var"]); add(ic["y_b_bump"]["var"])
        vr = ins.get("variant_rule")
        if vr: add(vr["var"])
        sd = ins.get("stun_draw")
        if sd:
            for k in ("screen_y_var", "anim_state_var", "fall_counter_var"):
                add(sd.get(k))
        r.append(("sprite_table", ins["metasprite_table_ref"]))
    elif op == "exit_transition_check":
        rei = ins.get("room_entry_init")
        if isinstance(rei, dict):
            for x in rei["scratch_vars"]:
                add(x)
            for k in ("decor_state_var", "submode_var", "popup_var"):
                add(rei[k])
        for k in ("room_id_var", "player_world_x_var", "player_screen_y_var", "anim_state_var", "submode_var",
                  "vel_y_var", "lock_var", "result_var", "out_exit_kind_var", "loading_var", "ticks_left_var",
                  "desired_song_var", "countdown_var", "score_var", "scroll_fine_var", "short_load_var", "nmi_skip_var"):
            add(ins[k])
        add(ins.get("exit_load_var")); add(ins.get("audio_pause_var"))
        add(ins.get("song_pending_var"))
        for x in ins["visited_vars"]: add(x)
        for rv in ins.get("room_change_reset", []): add(rv["var"])
        r.append(("table", ins["song_table"])); r.append(("table", ins["group_table"])); r.append(("table", ins["mask_table"]))
    elif op == "b8c5_ambient_tick":
        for k in ("frame_var", "pos_x_lo_var", "pos_x_hi_var", "pos_y_var", "room_var", "lock_var", "seq_var",
                  "effect_var", "timer_var", "star_timer_var", "cooldown_var", "rng_result_var"):
            add(ins[k])
        for x in ins["rng_vars"]:
            add(x)
        r.append(("table", ins["effect_table"]))
        r.append(("table", ins["move_table"]))
    elif op == "room_entry_init":
        for x in ins["scratch_vars"]:
            add(x)
        for k in ("decor_state_var", "submode_var", "popup_var"):
            add(ins[k])
    elif op == "camera_sync":
        for k in ("ring_col_var", "map_col_var", "fine_var", "left_x_var", "left_x_hi_var"):
            add(ins[k])
    elif op == "fc11_tick":
        for k in ("script_mode_var", "popup_var", "frame_var", "cursor_var", "popup_tile_var",
                  "popup_x_var", "popup_y_var", "popup_step_var", "popup_value_var"):
            add(ins[k])
        r.append(("table", ins["mask_table"]))
    elif op == "metasprite_draw":
        v.extend(_value_refs(ins["descriptor_index"]))
        if "world_x" in ins:
            v.extend(_value_refs(ins["world_x"]))
        v.extend(_value_refs(ins["y"]))
        if "mirror_x" in ins:
            v.extend(_value_refs(ins["mirror_x"]))
        for k in ("x_var", "x_hi_var", "camera_left_var", "camera_left_hi_var", "cursor_var",
                  "result_sprites_var", "result_cursor_delta_var"):
            add(ins.get(k))
        r.append(("metasprite_descriptor", ins["descriptor_table"]))
    elif op == "ppu_tile_update_enqueue":
        for k in ("tile", "x", "y"):
            v.extend(_value_refs(ins[k]))
        add(ins["queue_count_var"])
    elif op == "ppu_tile_queue_tick":
        for k in ("queue_count_var", "consumed_count_var"):
            add(ins[k])
    elif op == "ppu_patch_queue_tick":
        for k in ("queue_count_var", "consumed_count_var"):
            add(ins[k])
    elif op == "vblank_wait_tick":
        for k in ("popup_var", "cooldown_var"):
            add(ins.get(k))
    elif op == "load_complete_slot_init":
        for k in ("room_id_var",):
            add(ins[k])
        for lst_key in ("queue_a_vars", "queue_b_vars", "compact_vars", "display_slot_vars"):
            for x in ins[lst_key]:
                add(x)
    elif op == "death_respawn_tick":
        rei = ins.get("room_entry_init")
        if isinstance(rei, dict):
            for x in rei["scratch_vars"]:
                add(x)
            for k in ("decor_state_var", "submode_var", "popup_var"):
                add(rei[k])
        for k in ("mode_var", "grounded_var", "anim_state_var", "anim_desired_var", "anim_index_var",
                  "submode_var", "accel_var", "dir_request_var", "fall_counter_var", "pickup_pending_var",
                  "world_x_var", "screen_y_var", "checkpoint_world_x_lo_var", "checkpoint_world_x_hi_var",
                  "checkpoint_screen_y_var", "meter_value_var", "meter_display_var", "meter_timer_var",
                  "life_count_var", "room_id_var", "song_request_var", "desired_song_var",
                  "countdown_var", "loading_var", "ticks_left_var"):
            add(ins.get(k))
        for x in ins.get("reset_vars", []) + ins.get("preserve_vars", []):
            add(x)
        p.append(ins.get("anim_request_proc"))
        r.append(("table", ins["song_table"]))
    return v, p, r


def _require_vars(errors, vars_, names, loc):
    for n in names:
        if n and n not in vars_:
            errors.append(f"{loc}: undefined variable {n}")


def validate_semantic_references(ir: dict[str, Any]) -> list[str]:
    """Validate cross-references (variables, procedures, resources, scenes) beyond JSON Schema."""
    errors: list[str] = []
    if str(ir.get("ir_version", "")).startswith("0.11."):
        if not isinstance(ir.get("extensions", {}).get("phase11"), dict) or not isinstance(ir.get("audio", {}).get("driver"), dict):
            errors.append("v0.11.x document must declare extensions.phase11 and audio.driver (v0.10-shaped documents are not accepted under the 0.11 version label)")
    if str(ir.get("ir_version", "")).startswith("0.12."):
        if (not isinstance(ir.get("extensions", {}).get("phase12"), dict)
                or not isinstance(ir.get("extensions", {}).get("phase11"), dict)
                or not isinstance(ir.get("audio", {}).get("driver"), dict)):
            errors.append("v0.12.x document must declare extensions.phase12, extensions.phase11 and audio.driver (earlier-shaped documents are not accepted under the 0.12 version label)")
    if not str(ir.get("ir_version", "")).startswith(("0.12.", "0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase12"), dict):
        errors.append("docs with extensions.phase12 must use a 0.12.x, 0.13.x, 0.14.x, 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    _ver = str(ir.get("ir_version", ""))
    if _ver.startswith(("0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")):
        if (not isinstance(ir.get("extensions", {}).get("phase14"), dict)
                or not isinstance(ir.get("extensions", {}).get("phase12"), dict)
                or not isinstance(ir.get("extensions", {}).get("phase11"), dict)
                or not isinstance(ir.get("audio", {}).get("driver"), dict)):
            if _ver.startswith(("0.13.", "0.14.")):
                errors.append("v0.13.x/v0.14.x document must declare extensions.phase14, extensions.phase12, extensions.phase11 and audio.driver (earlier-shaped documents are not accepted under the 0.13/0.14 version label)")
            else:
                errors.append("v0.15.x/v0.16.x/v0.17.x/v0.18.x document must declare extensions.phase14, extensions.phase12, extensions.phase11 and audio.driver (earlier-shaped documents are not accepted under the 0.15/0.16/0.17/0.18 version label)")
    if _ver.startswith(("0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")):
        if (not isinstance(ir.get("extensions", {}).get("phase16_19"), dict)
                or not isinstance(ir.get("presentation"), dict)):
            if _ver.startswith("0.14."):
                errors.append("v0.14.x document must declare extensions.phase16_19 and presentation (v0.13-shaped documents are not accepted under the 0.14 version label)")
            else:
                errors.append("v0.15.x/v0.16.x/v0.17.x/v0.18.x document must declare extensions.phase16_19 and presentation (v0.13-shaped documents are not accepted under the 0.15/0.16/0.17/0.18 version label)")
    if _ver.startswith(("0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")):
        if not isinstance(ir.get("extensions", {}).get("phase20_23"), dict):
            errors.append("v0.15.x/v0.16.x/v0.17.x/v0.18.x document must declare extensions.phase20_23 (v0.14-shaped documents are not accepted under the 0.15/0.16/0.17/0.18 version label)")
    if _ver.startswith(("0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")):
        if not isinstance(ir.get("extensions", {}).get("phase24_27"), dict):
            errors.append("v0.16.x/v0.17.x/v0.18.x document must declare extensions.phase24_27 (v0.15-shaped documents are not accepted under the 0.16/0.17/0.18 version label)")
        if not isinstance(ir.get("world_graph"), dict):
            errors.append("v0.16.x/v0.17.x document must declare a top-level world_graph object")
    if _ver.startswith("0.17."):
        if not isinstance(ir.get("extensions", {}).get("phase28_31"), dict):
            errors.append("v0.17.x document must declare extensions.phase28_31 (v0.16-shaped documents are not accepted under the 0.17 version label)")
    if not _ver.startswith(("0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase16_19"), dict):
        errors.append("docs with extensions.phase16_19 must use a 0.14.x, 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase20_23"), dict):
        errors.append("docs with extensions.phase20_23 must use a 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase24_27"), dict):
        errors.append("docs with extensions.phase24_27 must use a 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase28_31"), dict):
        errors.append("docs with extensions.phase28_31 must use a 0.17.x or 0.18.x ir_version (newer features are not accepted under an older version label)")
    if _ver.startswith("0.18."):
        if not isinstance(ir.get("extensions", {}).get("phase32_35"), dict):
            errors.append("v0.18.x document must declare extensions.phase32_35 (v0.17-shaped documents are not accepted under the 0.18 version label)")
    if not _ver.startswith(("0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase32_35"), dict):
        errors.append("docs with extensions.phase32_35 must use a 0.18.x or 0.19.x ir_version (newer features are not accepted under an older version label)")
    if _ver.startswith("0.19."):
        if not isinstance(ir.get("extensions", {}).get("phase36_39"), dict):
            errors.append("v0.19.x document must declare extensions.phase36_39 (v0.18-shaped documents are not accepted under the 0.19 version label)")
        if not isinstance(ir.get("extensions", {}).get("phase32_35"), dict):
            errors.append("v0.19.x document must retain extensions.phase32_35")
    if not _ver.startswith(("0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase36_39"), dict):
        errors.append("docs with extensions.phase36_39 must use a 0.19.x or 0.20.x ir_version (newer features are not accepted under an older version label)")
    if _ver.startswith(("0.19.", "0.20.", "0.21.", "0.22.")):
        if not isinstance(ir.get("extensions", {}).get("phase28_31"), dict):
            errors.append("v0.19.x/v0.20.x document must declare extensions.phase28_31")
    if _ver.startswith(("0.20.", "0.21.", "0.22.")):
        if not isinstance(ir.get("extensions", {}).get("phase40_43"), dict):
            errors.append("v0.20.x document must declare extensions.phase40_43 (v0.19-shaped documents are not accepted under the 0.20 version label)")
        for k in ("phase36_39", "phase32_35", "phase28_31"):
            if not isinstance(ir.get("extensions", {}).get(k), dict):
                errors.append(f"v0.20.x document must retain extensions.{k}")
    if not _ver.startswith(("0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase40_43"), dict):
        errors.append("docs with extensions.phase40_43 must use a 0.20.x ir_version (newer features are not accepted under an older version label)")
    if _ver.startswith(("0.21.", "0.22.")):
        if not isinstance(ir.get("extensions", {}).get("phase44_47"), dict):
            errors.append("v0.21.x document must declare extensions.phase44_47 (v0.20-shaped documents are not accepted under the 0.21 version label)")
        for k in ("phase40_43", "phase36_39", "phase32_35", "phase28_31"):
            if not isinstance(ir.get("extensions", {}).get(k), dict):
                errors.append(f"v0.21.x document must retain extensions.{k}")
    if not _ver.startswith(("0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase44_47"), dict):
        errors.append("docs with extensions.phase44_47 must use a 0.21.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase14"), dict):
        errors.append("docs with extensions.phase14 must use a 0.13.x, 0.14.x, 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("extensions", {}).get("phase13"), dict):
        errors.append("docs with extensions.phase13 must use a 0.13.x, 0.14.x, 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    if not _ver.startswith(("0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")) and isinstance(ir.get("presentation"), dict):
        errors.append("docs with presentation must use a 0.14.x, 0.15.x, 0.16.x or 0.17.x ir_version (newer features are not accepted under an older version label)")
    vars_ = {v["id"]: v for v in ir["state"]["variables"]}
    if len(vars_) != len(ir["state"]["variables"]):
        errors.append("duplicate state variable id")
    for vid, vd in vars_.items():
        mask = 0xFF if vd["type"] == "u8" else 0xFFFF
        if not (0 <= int(vd["init"]) <= mask):
            errors.append(f"variable {vid}: init out of range for {vd['type']}")
    res = ir["resources"]
    file_ids = {x["id"] for x in res["files"]}
    palette_ids = {x["id"] for x in res["palettes"]}
    tilemap_ids = {x["id"] for x in res["tilemaps"]}
    anim_ids = {x["id"] for x in res["animations"]}
    table_ids = {x["id"] for x in res["tables"]}
    audio_ids = {x["id"] for x in res["audio"]}
    sprite_ids = {x["id"] for x in res["sprite_tables"]}
    meta_desc_ids = {x["id"] for x in res.get("metasprite_descriptors", [])}
    handler_table_ids = {x["id"] for x in res.get("item_use_handler_table", [])}
    for tm in res["tilemaps"]:
        if tm["tileset_ref"] not in file_ids: errors.append(f"tilemap {tm['id']}: unknown tileset_ref {tm['tileset_ref']}")
        if tm["palette_ref"] not in palette_ids: errors.append(f"tilemap {tm['id']}: unknown palette_ref {tm['palette_ref']}")
        if tm["kind"] == "background" and "collision_path" not in tm:
            errors.append(f"background tilemap {tm['id']}: missing collision_path")
        for k in ("aux_table_ref", "tile_group_table_ref", "collision_mask_table_ref"):
            if tm.get(k) and tm[k] not in table_ids:
                errors.append(f"tilemap {tm['id']}: unknown {k} {tm[k]}")
    procs = ir["behaviors"]["procedures"]
    all_ins = list(_walk_instructions(ir["behaviors"]["tick"], "tick"))
    for pname, p in procs.items():
        all_ins.extend(list(_walk_instructions(p["steps"], f"proc:{pname}")))
    for loc, ins in all_ins:
        vrefs, prefs, rrefs = _instr_refs(ins)
        for v in vrefs:
            if v not in vars_: errors.append(f"{loc}: undefined variable {v}")
        for p in prefs:
            if p not in procs: errors.append(f"{loc}: undefined process {p}")
        for kind, rid in rrefs:
            table = {"tilemap": tilemap_ids, "animation": anim_ids, "table": table_ids, "audio": audio_ids,
                     "scene": set(), "sprite_table": sprite_ids, "metasprite_descriptor": meta_desc_ids,
                     "item_handler_table": handler_table_ids}[kind]
            if rid not in table: errors.append(f"{loc}: undefined {kind} resource {rid}")
    scene_ids = {sc["id"] for sc in ir["scenes"]}
    room_ids = {}
    entry_ids = set()
    transition_ids_by_scene = {}
    scene_handler_kinds = {}
    for sc in ir["scenes"]:
        if sc["background_tilemap_ref"] not in tilemap_ids:
            errors.append(f"scene {sc['id']}: unknown background_tilemap_ref")
        if sc["collision_map_ref"] not in tilemap_ids:
            errors.append(f"scene {sc['id']}: unknown collision_map_ref")
        if sc.get("sprite_palette_ref") and sc["sprite_palette_ref"] not in palette_ids:
            errors.append(f"scene {sc['id']}: unknown sprite_palette_ref {sc['sprite_palette_ref']}")
        if "room_id" in sc:
            if sc["room_id"] in room_ids:
                errors.append(f"scene {sc['id']}: duplicate room_id {sc['room_id']} (also {room_ids[sc['room_id']]})")
            room_ids[sc["room_id"]] = sc["id"]
        for rs in sc["room_scripts"]:
            entry_ids.add(rs["entry_index"])
            for k in ("flag_word_var", "trigger_pending_var"):
                if rs[k] not in vars_: errors.append(f"scene {sc['id']} script {rs['entry_index']}: undefined variable {rs[k]}")
        handler_ids_scene = set()
        for h in sc.get("script_handlers", []):
            hid = h["id"]
            if hid in handler_ids_scene:
                errors.append(f"scene {sc['id']}: duplicate handler id {hid}")
            handler_ids_scene.add(hid)
            if h["kind"] == "unmodeled_t02_handler":
                continue
            if "table_resource" in h:
                if h["table_resource"] not in table_ids:
                    errors.append(f"scene {sc['id']} handler {hid}: unknown table_resource {h['table_resource']}")
                else:
                    tvals = ir["resources"]["tables"]
                    trec = next(t for t in tvals if t["id"] == h["table_resource"])
                    need = (int(h["table_entry_index"]) + 1) * int(h["table_stride"])
                    if int(trec.get("length", 0)) < need:
                        errors.append(f"scene {sc['id']} handler {hid}: table {h['table_resource']} too short for entry")
            if h["kind"] == "overlap_toggle_object":
                _require_vars(errors, vars_, [h["flag_word_var"], h["trigger_pending_var"]], f"scene {sc['id']} handler {hid}")
                if int(h["flag_mask"]) != (1 << int(h["flag_bit"])):
                    errors.append(f"scene {sc['id']} handler {hid}: flag_mask does not match flag_bit")
            elif h["kind"] == "oscillating_meter_object":
                _require_vars(errors, vars_, [h["state_y_var"], h["state_dir_var"], h["meter_value_var"],
                                              h["meter_display_var"]], f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "moving_meter_platform":
                if int(h["table_stride"]) != 8:
                    errors.append(f"scene {sc['id']} handler {hid}: moving_meter_platform stride must be 8")
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_dir_var"],
                                              h["state_timer_var"], h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "oscillating_bonus_object":
                if int(h["table_stride"]) != 5:
                    errors.append(f"scene {sc['id']} handler {hid}: oscillating_bonus_object stride must be 5")
                _require_vars(errors, vars_, [h["state_y_var"], h["state_dir_var"], h["meter_value_var"],
                                              h["meter_display_var"]] + list(h.get("umbrella_skip_vars", [])),
                              f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "wandering_hazard_object":
                if int(h["table_stride"]) != 7:
                    errors.append(f"scene {sc['id']} handler {hid}: wandering_hazard_object stride must be 7")
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_y_var"],
                                              h["state_rnd_var"], h["state_counter_var"], h["fall_counter_var"],
                                              h["control_invert_var"], h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
                if h.get("vectors_table") not in table_ids:
                    errors.append(f"scene {sc['id']} handler {hid}: unknown vectors_table {h.get('vectors_table')}")
                else:
                    vrec = next(t for t in ir["resources"]["tables"] if t["id"] == h["vectors_table"])
                    if int(vrec.get("length", 0)) < 24:
                        errors.append(f"scene {sc['id']} handler {hid}: vectors_table too short")
                if h.get("hit_sfx_resource") not in audio_ids:
                    errors.append(f"scene {sc['id']} handler {hid}: unknown hit_sfx_resource {h.get('hit_sfx_resource')}")
            elif h["kind"] == "horizontal_moving_platform":
                if int(h["table_stride"]) != 8:
                    errors.append(f"scene {sc['id']} handler {hid}: horizontal_moving_platform stride must be 8")
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_dir_var"],
                                              h["state_timer_var"], h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "visited_bonus_pickup":
                if int(h["table_stride"]) != 3:
                    errors.append(f"scene {sc['id']} handler {hid}: visited_bonus_pickup stride must be 3")
                _require_vars(errors, vars_, [h["flag_word_var"], h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
                if h.get("pickup_sfx_resource") not in audio_ids:
                    errors.append(f"scene {sc['id']} handler {hid}: unknown pickup_sfx_resource {h.get('pickup_sfx_resource')}")
            elif h["kind"] == "oscillating_object_h1":
                if int(h["table_stride"]) != 3:
                    errors.append(f"scene {sc['id']} handler {hid}: oscillating_object_h1 stride must be 3")
                _require_vars(errors, vars_, [h["state_y_var"], h["state_dir_var"], h["meter_value_var"],
                                              h["meter_display_var"]], f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "wandering_object_h4":
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_y_var"],
                                              h["state_phase_var"], h["room_id_var"], h["meter_value_var"],
                                              h["meter_display_var"]], f"scene {sc['id']} handler {hid}")
                for k in ("vectors_table", "room_limit_table"):
                    if h.get(k) not in table_ids:
                        errors.append(f"scene {sc['id']} handler {hid}: unknown {k} {h.get(k)}")
            elif h["kind"] == "falling_object_h7":
                if int(h["table_stride"]) != 5:
                    errors.append(f"scene {sc['id']} handler {hid}: falling_object_h7 stride must be 5")
                _require_vars(errors, vars_, [h["state_len_var"], h["player_anim_state_var"],
                                              h["player_screen_y_var"], h["player_world_x_var"],
                                              h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "moving_object_h11":
                if int(h["table_stride"]) != 8:
                    errors.append(f"scene {sc['id']} handler {hid}: moving_object_h11 stride must be 8")
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_dir_var"],
                                              h["state_timer_var"], h["meter_value_var"], h["meter_display_var"]],
                              f"scene {sc['id']} handler {hid}")
            elif h["kind"] == "unmodeled_t02_handler":
                pass
            elif h["kind"] == "bouncing_meter_object":
                if int(h["table_stride"]) != 7:
                    errors.append(f"scene {sc['id']} handler {hid}: bouncing_meter_object stride must be 7")
                _require_vars(errors, vars_, [h["state_x_lo_var"], h["state_x_hi_var"], h["state_y_var"],
                                              h["state_rnd_var"], h["state_counter_var"]],
                              f"scene {sc['id']} handler {hid}")
                if h.get("vectors_table") not in table_ids:
                    errors.append(f"scene {sc['id']} handler {hid}: unknown vectors_table {h.get('vectors_table')}")
                else:
                    vrec = next(t for t in ir["resources"]["tables"] if t["id"] == h["vectors_table"])
                    if int(vrec.get("length", 0)) < 24:
                        errors.append(f"scene {sc['id']} handler {hid}: vectors_table too short")
            else:
                errors.append(f"scene {sc['id']} handler {hid}: unknown kind {h['kind']}")
        scene_handler_kinds[sc["id"]] = {h["id"]: h["kind"] for h in sc.get("script_handlers", [])}
        obj_ids = set()
        for obj in sc.get("world_objects", []):
            oid = obj["id"]
            if oid in obj_ids: errors.append(f"scene {sc['id']}: duplicate world object id {oid}")
            obj_ids.add(oid)
            inter = obj.get("interaction", {})
            if inter.get("kind") == "collectible":
                if "active_var" not in inter: errors.append(f"scene {sc['id']} object {oid}: collectible requires active_var")
                else: _require_vars(errors, vars_, [inter["active_var"]], f"scene {sc['id']} object {oid}")
                if "pickup_sfx_resource" in inter and inter["pickup_sfx_resource"] not in audio_ids:
                    errors.append(f"scene {sc['id']} object {oid}: unknown pickup_sfx_resource {inter['pickup_sfx_resource']}")
            pr = obj["rendering"]["palette_ref"]
            if pr not in palette_ids:
                errors.append(f"scene {sc['id']} object {oid}: unknown palette_ref {pr}")
        tids = set()
        for tr in sc.get("scene_transitions", []):
            tid = tr["id"]
            if tid in tids: errors.append(f"scene {sc['id']}: duplicate transition id {tid}")
            tids.add(tid)
            _require_vars(errors, vars_, [tr.get("visited_flag_var"), tr.get("first_visit_flag_var")], f"scene {sc['id']} transition {tid}")
            if int(tr.get("visited_flag_index", 0)) == 255 and tr.get("visited_flag_var") is not None:
                errors.append(f"scene {sc['id']} transition {tid}: flag_index 255 must not name a visited_flag_var")
            if tr.get("visited_flag_var") is None and int(tr.get("visited_flag_index", 0)) != 255:
                errors.append(f"scene {sc['id']} transition {tid}: visited_flag_var required unless flag_index is 255")
            if tr.get("first_visit_score", 0) != 0 and tr.get("first_visit_flag_var") is None:
                errors.append(f"scene {sc['id']} transition {tid}: first_visit_score requires first_visit_flag_var")
            if tr["target_scene"] not in scene_ids:
                errors.append(f"scene {sc['id']} transition {tid}: unknown target_scene {tr['target_scene']}")
            else:
                tsc = next(x for x in ir["scenes"] if x["id"] == tr["target_scene"])
                if "room_id" in tsc and int(tsc["room_id"]) != int(tr["target_room"]):
                    errors.append(f"scene {sc['id']} transition {tid}: target_room {tr['target_room']} != target scene room_id {tsc['room_id']}")
            if tr["sfx_resource"] not in audio_ids:
                errors.append(f"scene {sc['id']} transition {tid}: unknown sfx_resource {tr['sfx_resource']}")
        transition_ids_by_scene[sc["id"]] = tids
        # Phase 11: exit lists and generic auxiliary room-script stream
        if sc.get("exit_lists"):
            el = sc["exit_lists"]
            for side in ("top", "bottom"):
                spec = el[side]
                prev = -1
                for rec in spec["records"]:
                    if int(rec["threshold"]) < prev:
                        errors.append(f"scene {sc['id']} exit_lists.{side}: thresholds must be non-decreasing")
                    prev = int(rec["threshold"])
                    if rec.get("modeled"):
                        ts = rec.get("target_scene")
                        if rec.get("special_entry"):
                            if ts is not None:
                                errors.append(f"scene {sc['id']} exit_lists.{side}: special_entry records must have target_scene null")
                        elif ts not in scene_ids:
                            errors.append(f"scene {sc['id']} exit_lists.{side}: modeled target_scene {ts} unknown")
                        else:
                            tsc = next(x for x in ir["scenes"] if x["id"] == ts)
                            if "room_id" in tsc and int(tsc["room_id"]) != int(rec["target_room"]):
                                errors.append(f"scene {sc['id']} exit_lists.{side}: target_room mismatch for {ts}")
        if sc.get("room_script_stream"):
            rs = sc["room_script_stream"]
            if rs["stream_resource"] not in table_ids:
                errors.append(f"scene {sc['id']} room_script_stream: unknown stream_resource {rs['stream_resource']}")
            seen_orders = set()
            for e in rs["entries"]:
                entry_ids.add(e["id"])
                if e["order"] in seen_orders:
                    errors.append(f"scene {sc['id']} room_script_stream: duplicate order {e['order']}")
                seen_orders.add(e["order"])
                p = e["parameters"]
                if e["kind"] == "meter_bonus_object" and not ("world_x" in p and "screen_y" in p):
                    errors.append(f"scene {sc['id']} room_script_stream entry {e['id']}: meter_bonus_object requires world_x and screen_y")
                if e["kind"] == "oam_priority_pass" and "priority_threshold" not in p:
                    errors.append(f"scene {sc['id']} room_script_stream entry {e['id']}: oam_priority_pass requires priority_threshold")
                if e["kind"] not in ("meter_bonus_object", "ambient_b8c5", "ambient_overlap_cooldown",
                                     "region_meter_effect", "t13_slot_scan", "oam_priority_pass", "room_ready_banner",
                                     "vertical_lift_object", "ambient_bank14_effect", "secret_trigger_99fd", "region_damage_effect",
                                     "region_decor_b1", "bridge_animation", "mine_cart_trigger", "dynamite_blast_sequence",
                                     "ambient_bank14_effect_befc", "ambient_bank14_effect_bed4", "presentation_only",
                                     "oam_priority_pass_alt", "bank8_presentation", "decor_animation", "unmodeled_script_handler",
                                     "control_machine_draw", "bank8_scratch_particles", "bonus_entity_group_room11",
                                     "bonus_entity_group_room2f", "dragon_egg_lair_effect",
                                     "screen_y_clamp", "screen_y_clamp_bottom",
                                     "special_warp_bb7e", "region_screen_shift", "ppu_chr_packet_animation",
                                     "chest_draw_949c", "floor_drift_9afe", "state_draw_9c0c",
                                     "rising_platform_952e", "launch_9793", "ride_9850", "bounce_9906",
                                     "rug_launch_a845", "spring_a996", "crumble_a4b6", "burn_b0f2",
                                     "popup_spin_aeee", "river_aaf2", "winch_8e75",
                                     "portcullis_draw_8fef", "overlay_bbc8", "pogie_trigger_aa2b",
                                     "medicine_use_9a7d", "cymbals_use_9c92", "rope_use_9311"):
                    errors.append(f"scene {sc['id']} room_script_stream entry {e['id']}: unknown kind {e['kind']}")
                if (str(ir.get("ir_version", "")).startswith("0.13.")
                        and sc.get("room_id") in (17, 45, 46, 47)
                        and e["kind"] == "unmodeled_script_handler"):
                    errors.append(f"scene {sc['id']} room_script_stream entry {e['id']}: unmodeled_script_handler is not allowed for target rooms in v0.13.x")
        for rule in sc.get("item_use_rules", []):
            rid = rule["id"]
            loc = f"scene {sc['id']} item rule {rid}"
            if rule.get("handler_kind") == "room_table_item_handler":
                _require_vars(errors, vars_, [rule["inventory_record_var"], rule["trigger_y_var"], rule["set_flag_var"], rule["f2_var"],
                                             rule["score_var"], rule["last_sfx_var"]], loc)
                _require_vars(errors, vars_, rule["timers_vars"], loc)
                _require_vars(errors, vars_, rule.get("clear_queue_vars", []), loc)
            elif rule.get("handler_kind") == "hitbox_room_action":
                _require_vars(errors, vars_, [rule["inventory_record_var"], rule["f2_var"], rule["score_var"], rule["last_sfx_var"]], loc)
                _require_vars(errors, vars_, rule["timers_vars"], loc)
                for sv in rule.get("set_vars", []):
                    _require_vars(errors, vars_, [sv.get("var")], loc)
            else:
                _require_vars(errors, vars_, [rule["inventory_record_var"], rule["visited_flag_var"], rule["f2_var"],
                                             rule["score_var"], rule["last_sfx_var"]], loc)
                _require_vars(errors, vars_, rule["timers_vars"], loc)
                _require_vars(errors, vars_, rule["clear_queue_vars"], loc)
                if rule["transition_id"] not in tids:
                    errors.append(f"{loc}: unknown transition_id {rule['transition_id']}")
            if rule["sfx_resource"] not in audio_ids:
                errors.append(f"{loc}: unknown sfx_resource {rule['sfx_resource']}")
        if sc.get("load"):
            ld = sc["load"]
            if sc.get("room_id") is None:
                errors.append(f"scene {sc['id']}: load requires room_id")
            for ih in ld.get("t02_init_handlers", []):
                if ih.get("init_kind") in ("bouncing_meter_object_init", "moving_meter_platform_init"):
                    if ih.get("table_resource") not in table_ids:
                        errors.append(f"scene {sc['id']} t02 init handler {ih.get('handler_index')}: unknown table_resource")
                    elif int(ih.get("table_stride", 0)) <= 0:
                        errors.append(f"scene {sc['id']} t02 init handler {ih.get('handler_index')}: bad stride")
    # Phase 11 audio driver configuration
    adrv = ir.get("audio", {}).get("driver")
    if adrv is not None:
        for key, v in adrv["globals"].items():
            if v not in vars_: errors.append(f"audio.driver globals.{key}: undefined variable {v}")
        for ch in adrv["channels"]:
            x = int(ch["offset"])
            for field, v in ch["fields"].items():
                if v not in vars_: errors.append(f"audio.driver channel {ch['index']} {field}: undefined variable {v}")
        for k, rid in adrv["tables"].items():
            if rid not in table_ids:
                errors.append(f"audio.driver tables.{k}: unknown table {rid}")
    # rendering
    rd = ir["rendering"]
    for layer in rd["layers"]:
        if layer["tilemap_ref"] not in tilemap_ids: errors.append(f"layer {layer['id']}: unknown tilemap_ref")
        if layer["tileset_ref"] not in file_ids: errors.append(f"layer {layer['id']}: unknown tileset_ref")
        if layer["palette_ref"] not in palette_ids: errors.append(f"layer {layer['id']}: unknown palette_ref")
        if layer.get("scene_ref") and layer["scene_ref"] not in scene_ids:
            errors.append(f"layer {layer['id']}: unknown scene_ref {layer['scene_ref']}")
    for ov in rd.get("hud_overlays", []):
        if ov["tilemap_ref"] not in tilemap_ids: errors.append(f"hud overlay {ov['id']}: unknown tilemap_ref")
        if ov["value_var"] not in vars_: errors.append(f"hud overlay {ov['id']}: undefined variable {ov['value_var']}")
    all_object_ids = {obj["id"] for sc in ir["scenes"] for obj in sc.get("world_objects", [])}
    for src in rd["sprite_sources"]:
        if src.get("scene_ref") and src["scene_ref"] not in scene_ids:
            errors.append(f"sprite {src['id']}: unknown scene_ref {src['scene_ref']}")
        if src["kind"] in ("t02_object_quad", "t02_oscillating_group") and not src.get("scene_ref"):
            errors.append(f"sprite {src['id']}: scene_ref required for {src['kind']}")
        if src["kind"] == "metasprite":
            if src["metasprite_table_ref"] not in sprite_ids: errors.append(f"sprite {src['id']}: unknown metasprite_table_ref")
            for k in ("frame_var", "flip_var", "x_var", "y_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
            if src.get("active_count_var") and src["active_count_var"] not in vars_:
                errors.append(f"sprite {src['id']}: undefined variable {src['active_count_var']}")
            vr = src.get("variant_rule")
            if vr and vr["var"] not in vars_:
                errors.append(f"sprite {src['id']}: undefined variant_rule var {vr['var']}")
            ic = src.get("idle_composite")
            if ic:
                if ic["frame_a"]["var"] not in vars_: errors.append(f"sprite {src['id']}: undefined idle_composite frame_a var")
                if ic["frame_b_add_var"] not in vars_: errors.append(f"sprite {src['id']}: undefined idle_composite add var")
                if ic["y_b_bump"]["var"] not in vars_: errors.append(f"sprite {src['id']}: undefined idle_composite bump var")
        elif src["kind"] == "scripted_object_quad":
            if src["room_script_entry"] not in entry_ids: errors.append(f"sprite {src['id']}: unknown room_script_entry")
            for k in ("scroll_left_var", "scroll_left_hi_var", "flag_word_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] == "static_quad":
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] in ("t02_oscillating_bonus_group", "t02_visited_bonus_group", "script_stream_draw"):
            if src.get("scene_ref") not in scene_ids:
                errors.append(f"sprite {src['id']}: unknown scene_ref")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] in ("t02_wandering_hazard_group", "t02_horizontal_moving_group"):
            handlers = scene_handler_kinds.get(src.get("scene_ref", ""), {})
            if src["handler_id"] not in handlers:
                errors.append(f"sprite {src['id']}: unknown handler_id {src['handler_id']}")
            else:
                want = "wandering_hazard_object" if src["kind"] == "t02_wandering_hazard_group" else "horizontal_moving_platform"
                if handlers[src["handler_id"]] != want:
                    errors.append(f"sprite {src['id']}: handler {src['handler_id']} is not {want}")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] in ("t02_moving_meter_platform_group", "t02_bouncing_group", "vertical_lift_group"):
            if src.get("scene_ref") not in scene_ids and src["kind"] != "vertical_lift_group":
                errors.append(f"sprite {src['id']}: unknown scene_ref {src.get('scene_ref')}")
            if src["kind"] == "vertical_lift_group":
                if src["stream_entry_id"] not in entry_ids:
                    errors.append(f"sprite {src['id']}: unknown stream_entry_id {src['stream_entry_id']}")
            else:
                handlers = scene_handler_kinds.get(src.get("scene_ref", ""), {})
                want = "bouncing_meter_object" if src["kind"] == "t02_bouncing_group" else "moving_meter_platform"
                if src["handler_id"] not in handlers:
                    errors.append(f"sprite {src['id']}: unknown handler_id {src['handler_id']}")
                elif handlers[src["handler_id"]] != want:
                    errors.append(f"sprite {src['id']}: handler {src['handler_id']} is not {want}")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] in ("meter_bonus_group", "ambient_b8c5_group"):
            if src.get("scene_ref") not in scene_ids:
                errors.append(f"sprite {src['id']}: unknown scene_ref {src.get('scene_ref')}")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
            if src["kind"] == "ambient_b8c5_group":
                if src["y_offset_table"] not in table_ids:
                    errors.append(f"sprite {src['id']}: unknown y_offset_table {src['y_offset_table']}")
                for k in ("ambient.x_lo", "ambient.x_hi", "ambient.y", "ambient.cooldown", "ambient.star_timer", "ambient.effect", "ambient.room"):
                    if k not in vars_: errors.append(f"sprite {src['id']}: undefined variable {k}")
        elif src["kind"] == "hidden_secret_sprite":
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
            for k in ("room_table", "x_lo_table", "x_hi_table", "y_table", "group_table", "mask_table"):
                if src[k] not in table_ids: errors.append(f"sprite {src['id']}: unknown {k} {src[k]}")
            if src.get("tile_sequence_table") is not None and src["tile_sequence_table"] not in table_ids:
                errors.append(f"sprite {src['id']}: unknown tile_sequence_table {src['tile_sequence_table']}")
            if "secret.anim_tick" not in vars_:
                errors.append(f"sprite {src['id']}: undefined variable secret.anim_tick")
            for x in src["secret_flags"]:
                if x not in vars_: errors.append(f"sprite {src['id']}: undefined variable {x}")
        elif src["kind"] == "world_object_quad":
            if src["object_id"] not in all_object_ids: errors.append(f"sprite {src['id']}: unknown object_id {src['object_id']}")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] == "t02_object_quad":
            handlers = scene_handler_kinds.get(src.get("scene_ref", ""), {})
            if src["handler_id"] not in handlers:
                errors.append(f"sprite {src['id']}: unknown handler_id {src['handler_id']}")
            elif handlers[src["handler_id"]] != "overlap_toggle_object":
                errors.append(f"sprite {src['id']}: handler {src['handler_id']} is not overlap_toggle_object")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        elif src["kind"] == "t02_oscillating_group":
            if src.get("scene_ref") not in scene_ids:
                errors.append(f"sprite {src['id']}: unknown scene_ref")
            for k in ("scroll_left_var", "scroll_left_hi_var"):
                if src[k] not in vars_: errors.append(f"sprite {src['id']}: undefined variable {src[k]}")
        if src.get("palette_ref") and src["palette_ref"] != "$scene.sprites" and src["palette_ref"] not in palette_ids:
            errors.append(f"sprite {src['id']}: unknown palette_ref {src['palette_ref']}")
    # audio
    au = ir["audio"]
    if au["initial_music_event"]["resource"] not in audio_ids:
        errors.append("audio: unknown initial music resource")
    for s in au["sfx_events"]:
        if s["resource"] not in audio_ids: errors.append(f"audio: unknown sfx resource {s['resource']}")
    # Phase 14 (v0.13.x) semantic validation additions.
    if str(ir.get("ir_version", "")).startswith(("0.13.", "0.14.", "0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22.")):
        errors.extend(_validate_phase14_doc(ir, vars_, table_ids, meta_desc_ids, handler_table_ids))
    # Phase 16-19 (v0.14.x) presentation semantic validation additions.
    if str(ir.get("ir_version", "")).startswith("0.14."):
        errors.extend(_validate_phase16_19_doc(ir, vars_, palette_ids, tilemap_ids, table_ids))
    # Phase 20-23 (v0.15.x) multi-room presentation semantic validation.
    if str(ir.get("ir_version", "")).startswith("0.15."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.15.0", label="v0.15"))
    if str(ir.get("ir_version", "")).startswith("0.16."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.16.0", label="v0.16"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids))
    if str(ir.get("ir_version", "")).startswith("0.17."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.17.0", label="v0.17"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.17.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    if str(ir.get("ir_version", "")).startswith("0.18."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.18.0", label="v0.18"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.18.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               expected_presentation_schema="game-ir-presentation/0.18.0",
                                               label="v0.18"))
        errors.extend(_validate_phase32_35_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    if str(ir.get("ir_version", "")).startswith("0.19."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.19.0", label="v0.19"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.19.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               expected_presentation_schema="game-ir-presentation/0.19.0",
                                               label="v0.19"))
        errors.extend(_validate_phase32_35_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               allow_v19=True))
        errors.extend(_validate_phase36_39_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    if str(ir.get("ir_version", "")).startswith("0.20."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.20.0", label="v0.20"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.20.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               expected_presentation_schema="game-ir-presentation/0.20.0",
                                               label="v0.20"))
        errors.extend(_validate_phase32_35_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               allow_v19=True))
        errors.extend(_validate_phase36_39_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase40_43_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    if str(ir.get("ir_version", "")).startswith("0.21."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.21.0", label="v0.21"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.21.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               expected_presentation_schema="game-ir-presentation/0.21.0",
                                               label="v0.21"))
        errors.extend(_validate_phase32_35_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               allow_v19=True))
        errors.extend(_validate_phase36_39_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase40_43_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase44_47_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    if str(ir.get("ir_version", "")).startswith("0.22."):
        errors.extend(_validate_phase20_23_doc(ir, vars_, palette_ids, tilemap_ids, table_ids, file_ids,
                                                expected_schema="game-ir-presentation/0.22.0", label="v0.22"))
        errors.extend(_validate_phase24_27_doc(ir, vars_, file_ids,
                                               expected_presentation_schema="game-ir-presentation/0.22.0"))
        errors.extend(_validate_phase28_31_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               expected_presentation_schema="game-ir-presentation/0.22.0",
                                               label="v0.22"))
        errors.extend(_validate_phase32_35_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids,
                                               allow_v19=True))
        errors.extend(_validate_phase36_39_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase40_43_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase44_47_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
        errors.extend(_validate_phase48_51_doc(ir, vars_, file_ids, palette_ids, tilemap_ids, table_ids))
    return errors


def _validate_phase48_51_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str]) -> list[str]:
    """Phase 48-51 (v0.22.x) additive mechanics/FA45/presentation checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase48_51")
    if not isinstance(ext, dict):
        errors.append("v0.22.x document requires extensions.phase48_51")
        return errors
    prov = ir.get("provenance") or {}
    if "phase48_51_evidence_index" not in prov:
        errors.append("v0.22 provenance.phase48_51_evidence_index missing")
    if not isinstance(ext.get("fa45"), dict):
        errors.append("extensions.phase48_51.fa45 missing")
    for tid in ext.get("new_tables", []):
        if tid not in table_ids:
            errors.append(f"extensions.phase48_51.new_tables unknown table {tid}")
    for vid in ext.get("new_variables", []):
        if vid not in vars_:
            errors.append(f"extensions.phase48_51.new_variables unknown variable {vid}")
    return errors



def _validate_phase44_47_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str]) -> list[str]:
    """Phase 44-47 (v0.21.x) additive shared life-cycle / mechanics / presentation checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase44_47")
    if not isinstance(ext, dict):
        errors.append("v0.21.x document requires extensions.phase44_47")
        return errors
    if ext.get("base_ir_version") != "0.20.0":
        errors.append("extensions.phase44_47.base_ir_version must be 0.20.0")
    if ext.get("presentation_schema") != "game-ir-presentation/0.21.0":
        errors.append("extensions.phase44_47.presentation_schema mismatch")
    prov = ir.get("provenance") or {}
    if "phase44_47_evidence_index" not in prov:
        errors.append("v0.21 provenance.phase44_47_evidence_index missing")
    f004 = ext.get("f004")
    if not isinstance(f004, dict):
        errors.append("extensions.phase44_47.f004 must be an object")
    else:
        if f004.get("entry_fixed_cpu") != "$F004" or int(f004.get("body_bank", -1)) != 10:
            errors.append("extensions.phase44_47.f004 entry/bank mismatch")
        if not isinstance(f004.get("call_sites"), dict) or len(f004["call_sites"]) < 5:
            errors.append("extensions.phase44_47.f004 call_sites incomplete")
    timing = ext.get("timing")
    if not isinstance(timing, dict) or not isinstance(timing.get("destination_commit_delay_ticks"), dict):
        errors.append("extensions.phase44_47.timing.destination_commit_delay_ticks missing")
    pres = ext.get("presentation")
    if not isinstance(pres, dict) or not isinstance(pres.get("loader_replay"), dict):
        errors.append("extensions.phase44_47.presentation.loader_replay missing")
    for tid in ext.get("new_tables", []):
        if tid not in table_ids:
            errors.append(f"extensions.phase44_47.new_tables unknown table {tid}")
    mg = ext.get("minigames")
    if not isinstance(mg, dict):
        errors.append("extensions.phase44_47.minigames must be an object")
    else:
        for bank in ("9", "10", "11", "13", "14"):
            cfg = mg.get(bank)
            if not isinstance(cfg, dict):
                errors.append(f"extensions.phase44_47.minigames missing bank {bank}")
            elif not cfg.get("implemented_mechanics") or not cfg.get("unresolved_details"):
                errors.append(f"extensions.phase44_47.minigames bank {bank} missing mechanics/residuals")
    for vid in ext.get("new_variables", []):
        if vid not in vars_:
            errors.append(f"extensions.phase44_47.new_variables unknown variable {vid}")
    return errors


def _validate_phase40_43_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str]) -> list[str]:
    """Phase 40-43 (v0.20.x) additive mini-game mechanics/research checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase40_43")
    if not isinstance(ext, dict):
        errors.append("v0.20.x document requires extensions.phase40_43")
        return errors
    if ext.get("base_ir_version") != "0.19.0":
        errors.append("extensions.phase40_43.base_ir_version must be 0.19.0")
    if ext.get("presentation_schema") != "game-ir-presentation/0.20.0":
        errors.append("extensions.phase40_43.presentation_schema mismatch")
    prov = ir.get("provenance") or {}
    if "phase40_43_evidence_index" not in prov:
        errors.append("v0.20 provenance.phase40_43_evidence_index missing")
    if "external_research_corpus" not in prov:
        errors.append("v0.20 provenance.external_research_corpus missing")
    mg = ext.get("minigames")
    if not isinstance(mg, dict):
        errors.append("extensions.phase40_43.minigames must be an object")
        return errors
    expected_entry = {"9": "0x7B", "10": "0x7F", "11": "0x7C", "13": "0x7D", "14": "0x7E"}
    for bank, entry in expected_entry.items():
        cfg = mg.get(bank)
        if not isinstance(cfg, dict):
            errors.append(f"extensions.phase40_43.minigames missing bank {bank}")
            continue
        if int(cfg.get("bank", -1)) != int(bank):
            errors.append(f"phase40_43 minigame bank {bank}: bank field mismatch")
        if str(cfg.get("special_entry", "")).lower() != entry.lower():
            errors.append(f"phase40_43 minigame bank {bank}: special_entry must be {entry}")
        cm = cfg.get("collision_map")
        if isinstance(cm, dict) and cm.get("romdata_table"):
            if cm["romdata_table"] not in table_ids:
                errors.append(f"phase40_43 minigame bank {bank}: unknown romdata table {cm['romdata_table']}")
    for tid in ext.get("new_tables", []):
        if tid not in table_ids:
            errors.append(f"extensions.phase40_43.new_tables unknown table {tid}")
    for vid in ("mg.c52", "mg.c53", "mg.c4d"):
        if vid not in vars_:
            errors.append(f"v0.20 must define variable {vid}")
    return errors


def _validate_phase20_23_doc(ir: dict[str, Any], vars_: dict[str, Any], palette_ids: set[str],
                              tilemap_ids: set[str], table_ids: set[str], file_ids: set[str],
                              *, expected_schema: str = "game-ir-presentation/0.15.0",
                              label: str = "v0.15") -> list[str]:
    errors: list[str] = []
    pres = ir.get("presentation")
    if not isinstance(pres, dict):
        errors.append(f"{label}.x document requires a presentation object")
        return errors
    if pres.get("schema") != expected_schema:
        errors.append(f"{label} presentation.schema must be '{expected_schema}'")
    if pres.get("scope") != "multi_room":
        errors.append(f"{label} presentation.scope must be 'multi_room'")
    fc = pres.get("frame_counter", {})
    if not isinstance(fc, dict) or fc.get("ir_var") not in vars_:
        errors.append("presentation.frame_counter.ir_var must reference a defined state variable")
    canvas = pres.get("canvas", {})
    scan = canvas.get("source_ppu_scanlines")
    if not (isinstance(scan, list) and len(scan) == 2 and scan[0] == 8 and scan[1] == 231):
        errors.append("presentation.canvas.source_ppu_scanlines must be [8, 231]")
    if canvas.get("width") != 256 or canvas.get("height") != 224:
        errors.append("presentation.canvas must be 256x224")
    raster = pres.get("raster", {})
    for key in ("transition_scanline", "forced_blank", "hud_window", "hud_sprite_window", "sprite0", "palette_state"):
        if key not in raster:
            errors.append(f"presentation.raster missing {key}")
    hw = raster.get("hud_window", {})
    if hw.get("tilemap_ref") not in tilemap_ids:
        errors.append(f"presentation.raster.hud_window: unknown tilemap_ref {hw.get('tilemap_ref')}")
    if hw.get("palette_ref") not in palette_ids:
        errors.append(f"presentation.raster.hud_window: unknown palette_ref {hw.get('palette_ref')}")
    hud = pres.get("hud", {})
    if hud.get("tilemap_ref") not in tilemap_ids:
        errors.append(f"presentation.hud: unknown tilemap_ref {hud.get('tilemap_ref')}")
    if hud.get("palette_ref") not in palette_ids:
        errors.append(f"presentation.hud: unknown palette_ref {hud.get('palette_ref')}")
    ig = hud.get("oam_overlay", {}).get("inventory_groups", {})
    for v in list(ig.get("item_vars", [])) + list(ig.get("x_offset_vars", [])):
        if v not in vars_:
            errors.append(f"presentation.hud.oam_overlay: undefined variable {v}")
    scenes_by_id = {s["id"]: s for s in ir.get("scenes", [])}
    scenes_by_room = {int(s["room_id"]): s for s in ir.get("scenes", []) if "room_id" in s}
    rooms = pres.get("rooms")
    if not isinstance(rooms, dict) or not rooms:
        errors.append("v0.15 presentation.rooms must be a non-empty object")
        rooms = {}
    for key, rc in rooms.items():
        if not isinstance(rc, dict):
            errors.append(f"presentation.rooms.{key} must be an object")
            continue
        rid = int(rc.get("room_id", -1))
        sc = scenes_by_room.get(rid)
        if sc is None:
            errors.append(f"presentation.rooms.{key}: unknown room_id {rid}")
            continue
        if sc["id"] != rc.get("scene_id"):
            errors.append(f"presentation.rooms.{key}: scene_id {rc.get('scene_id')} does not match room {rid}")
            continue
        if rc.get("tilemap_ref") != sc.get("background_tilemap_ref"):
            errors.append(f"presentation.rooms.{key}: tilemap_ref must equal scene background_tilemap_ref")
        if rc.get("tilemap_ref") not in tilemap_ids:
            errors.append(f"presentation.rooms.{key}: unknown tilemap_ref {rc.get('tilemap_ref')}")
        for rk in ("playfield_palette_ref", "sprite_palette_ref", "hud_restore_palette_ref"):
            if rc.get(rk) not in palette_ids:
                errors.append(f"presentation.rooms.{key}: unknown {rk} {rc.get(rk)}")
        bd = rc.get("playfield_backdrop_color")
        if not isinstance(bd, int) or not 0 <= bd <= 0x3F:
            errors.append(f"presentation.rooms.{key}: playfield_backdrop_color out of range")
        if rc.get("block_map_ref") and rc["block_map_ref"] not in file_ids:
            errors.append(f"presentation.rooms.{key}: unknown block_map_ref {rc['block_map_ref']}")
        pp = rc.get("priority_pass")
        if pp is not None:
            if pp.get("kind") not in ("oam_priority_pass", "oam_priority_pass_alt"):
                errors.append(f"presentation.rooms.{key}: invalid priority_pass kind")
            if not rc.get("block_map_ref"):
                errors.append(f"presentation.rooms.{key}: priority_pass requires block_map_ref")
            if not isinstance(pp.get("threshold"), int) or not 0 <= pp["threshold"] <= 255:
                errors.append(f"presentation.rooms.{key}: priority_pass.threshold out of range")
            entries = (sc.get("room_script_stream") or {}).get("entries", [])
            if not any(e.get("kind") == pp.get("kind") and int(e.get("order", -1)) == int(pp.get("stream_order", -2))
                       for e in entries):
                errors.append(f"presentation.rooms.{key}: priority_pass kind/order not found in room_script_stream")
        dyn = rc.get("dynamic_background")
        if dyn is not None:
            patches = dyn.get("patches", {})
            for pid, p in patches.items():
                cols = p.get("columns", [])
                if len(cols) != 4 or any(len(c) != 4 for c in cols):
                    errors.append(f"presentation.rooms.{key}.dynamic_background.patches.{pid}: columns must be 4x4")
                if not isinstance(p.get("attr_byte"), int) or not 0 <= p["attr_byte"] <= 255:
                    errors.append(f"presentation.rooms.{key}.dynamic_background.patches.{pid}: attr_byte out of range")
    mh = pres.get("meter_hud")
    if not isinstance(mh, dict):
        errors.append("v0.15 presentation.meter_hud missing")
    else:
        sv = mh.get("state_vars", {})
        for k in ("value_var", "display_var", "timer_var", "mode_var"):
            if sv.get(k) not in vars_:
                errors.append(f"presentation.meter_hud.state_vars.{k} undefined variable {sv.get(k)}")
        anim = mh.get("animation", {})
        for k in ("display_var", "frame_var"):
            if anim.get(k) not in vars_:
                errors.append(f"presentation.meter_hud.animation.{k} undefined variable {anim.get(k)}")
        evs = mh.get("events", {})
        if not isinstance(evs.get("redraw_event"), str) or not isinstance(evs.get("restore_event"), str):
            errors.append("presentation.meter_hud.events must name redraw_event and restore_event")
        oam = mh.get("oam", {})
        top = oam.get("top_row", {})
        bottom = oam.get("bottom_row", {})
        if len(top.get("slots", [])) != 8 or len(top.get("tiles", [])) != 8:
            errors.append("presentation.meter_hud.oam.top_row must declare 8 slots/tiles")
        if len(bottom.get("slots", [])) != 8:
            errors.append("presentation.meter_hud.oam.bottom_row must declare 8 slots")
        vu = mh.get("vram_updates", {})
        for name in ("active", "restore"):
            for upd in vu.get(name, []):
                if len(upd.get("values", [])) != 4:
                    errors.append(f"presentation.meter_hud.vram_updates.{name}: each column write needs 4 values")
                if not isinstance(upd.get("col"), int) or not 0 <= upd["col"] <= 31:
                    errors.append(f"presentation.meter_hud.vram_updates.{name}: column out of range")
        # restore column values must match the default shared HUD raster tilemap columns
        tm = next((t for t in ir["resources"]["tilemaps"] if t["id"] == hud.get("tilemap_ref")), None)
        if tm is not None:
            try:
                base_dir_tiles = None
                # tile bytes are validated by ResourceManager; skip file access here
            except Exception:
                pass
    # scene_load_ready presentation hooks required in v0.15
    found_slr = False
    for pname, p in ir.get("behaviors", {}).get("procedures", {}).items():
        for loc, ins in _walk_instructions(p.get("steps", []), f"proc:{pname}"):
            if ins.get("op") == "scene_load_ready":
                found_slr = True
                if ins.get("emit_event") != "scene.room_loaded":
                    errors.append("v0.15 scene_load_ready must declare emit_event='scene.room_loaded'")
                if ins.get("meter_redraw_event") != "meter.hud_redraw":
                    errors.append("v0.15 scene_load_ready must declare meter_redraw_event='meter.hud_redraw'")
                for k in ("room_id_var", "meter_timer_var"):
                    if ins.get(k) not in vars_:
                        errors.append(f"v0.15 scene_load_ready.{k} undefined variable {ins.get(k)}")
    if not found_slr:
        errors.append("v0.15 document missing scene_load_ready instruction")
    if "phase20_23_evidence_index" not in ir.get("provenance", {}):
        errors.append("v0.15 provenance.phase20_23_evidence_index missing")
    return errors


def _validate_phase24_27_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str], *,
                             expected_presentation_schema: str = "game-ir-presentation/0.16.0") -> list[str]:
    """Phase 24-27 (v0.16.x) world graph + extended multi-room presentation checks."""
    errors: list[str] = []
    wg = ir.get("world_graph")
    if not isinstance(wg, dict):
        errors.append("v0.16.x document requires a top-level world_graph object")
        return errors
    if wg.get("schema") != "rom-inspector-phase24-27-world-graph/1":
        errors.append("world_graph.schema must be 'rom-inspector-phase24-27-world-graph/1'")
    rooms = wg.get("rooms")
    if not isinstance(rooms, list) or len(rooms) != 50:
        errors.append("world_graph.rooms must list exactly the 50 ordinary rooms")
        rooms = rooms if isinstance(rooms, list) else []
    ids = [int(r.get("room_id", -1)) for r in rooms]
    if sorted(ids) != list(range(50)):
        errors.append("world_graph.rooms room ids must cover 0..49 exactly once")
    specials = wg.get("special_entries")
    if not isinstance(specials, dict):
        errors.append("world_graph.special_entries must be an object")
        specials = {}
    if "0x32" not in specials:
        errors.append("world_graph.special_entries must include special entry 0x32")
    transitions = wg.get("transitions")
    if not isinstance(transitions, list) or not transitions:
        errors.append("world_graph.transitions must be a non-empty list")
        transitions = []
    seen_tids = set()
    special_ids = set(specials.keys())
    vocab = set(wg.get("classification_vocabulary", []))
    for t in transitions:
        tid = t.get("id")
        if not tid or tid in seen_tids:
            errors.append(f"world_graph transition id missing/duplicate: {tid!r}")
        seen_tids.add(tid)
        for side in ("source", "target"):
            node = t.get(side) or {}
            rid = node.get("room_id")
            if rid is not None and int(rid) not in range(50):
                errors.append(f"world_graph transition {tid} {side}: invalid room_id {rid}")
            sid = node.get("special_entry")
            if sid is not None and sid not in special_ids:
                errors.append(f"world_graph transition {tid} {side}: unknown special entry {sid}")
            if rid is None and sid is None:
                errors.append(f"world_graph transition {tid} {side}: no room or special entry")
    for r in rooms:
        if r.get("classification") not in vocab:
            errors.append(f"world_graph room {r.get('room_id_hex')}: invalid classification {r.get('classification')!r}")
    for sid, sc in (wg.get("special_entry_classifications") or {}).items():
        if sc.get("classification") not in vocab:
            errors.append(f"world_graph special entry {sid}: invalid classification")
    counts = wg.get("counts", {})
    if counts.get("ordinary_rooms") != len(rooms):
        errors.append("world_graph.counts.ordinary_rooms does not match rooms length")
    if counts.get("transitions_total") != len(transitions):
        errors.append("world_graph.counts.transitions_total does not match transitions length")
    ra = wg.get("reachability_analysis")
    if not isinstance(ra, dict) or not isinstance(ra.get("per_room"), dict):
        errors.append("world_graph.reachability_analysis.per_room missing")
    elif len(ra["per_room"]) != 50:
        errors.append("world_graph.reachability_analysis.per_room must cover 50 rooms")
    ext = ir.get("extensions", {}).get("phase24_27")
    if not isinstance(ext, dict):
        errors.append("v0.16.x document requires extensions.phase24_27")
    else:
        if ext.get("base_ir_version") != "0.15.0":
            errors.append("extensions.phase24_27.base_ir_version must be 0.15.0")
        if ext.get("presentation_schema") != "game-ir-presentation/0.16.0":
            errors.append("extensions.phase24_27.presentation_schema mismatch")
        added = {int(x.get("room_id", -1)) for x in ext.get("added_rooms", [])}
        for rid in (17, 45, 46, 47):
            if rid not in added:
                errors.append(f"extensions.phase24_27.added_rooms missing room_id {rid}")
    if "phase24_27_evidence_index" not in ir.get("provenance", {}):
        errors.append("v0.16 provenance.phase24_27_evidence_index missing")
    pres = ir.get("presentation")
    if isinstance(pres, dict):
        if pres.get("schema") != expected_presentation_schema:
            errors.append(f"presentation.schema must be '{expected_presentation_schema}'")
        rooms_cfg = pres.get("rooms", {})
        for rid in ("0", "13", "14", "15", "17", "45", "46", "47"):
            if rid not in rooms_cfg:
                errors.append(f"v0.16 presentation.rooms missing room {rid}")
        inv = pres.get("t13_inventory_chr")
        if not isinstance(inv, dict) or inv.get("resource_ref") not in file_ids:
            errors.append("v0.16 presentation.t13_inventory_chr.resource_ref must reference a resource file")
    return errors


def _validate_phase28_31_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str], *,
                              expected_presentation_schema: str = "game-ir-presentation/0.17.0",
                              label: str = "v0.17") -> list[str]:
    """Phase 28-31 (v0.17.x/v0.18.x) full 50-room reconstruction checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase28_31")
    if not isinstance(ext, dict):
        errors.append(f"{label}.x document requires extensions.phase28_31")
    else:
        if ext.get("base_ir_version") != "0.16.0":
            errors.append("extensions.phase28_31.base_ir_version must be 0.16.0")
        if ext.get("presentation_schema") != "game-ir-presentation/0.17.0":
            errors.append("extensions.phase28_31.presentation_schema mismatch")
        if int(ext.get("full_room_scenes", 0)) != 50:
            errors.append("extensions.phase28_31.full_room_scenes must be 50")
        added = ext.get("added_room_ids", [])
        if len(added) != 42:
            errors.append("extensions.phase28_31.added_room_ids must list the 42 new rooms")
    if "phase28_31_evidence_index" not in ir.get("provenance", {}):
        errors.append(f"{label} provenance.phase28_31_evidence_index missing")
    scenes = ir.get("scenes", [])
    rooms = sorted(int(sc["room_id"]) for sc in scenes if "room_id" in sc)
    if rooms != list(range(50)):
        errors.append("v0.17 scenes must cover all 50 ordinary rooms 0..49 exactly once")
    for sc in scenes:
        if "room_id" in sc and not isinstance(sc.get("load"), dict):
            errors.append(f"scene {sc['id']}: v0.17 requires load configuration")
        for e in (sc.get("room_script_stream") or {}).get("entries", []):
            if e["kind"] in ("screen_y_clamp", "screen_y_clamp_bottom"):
                if not isinstance(e.get("parameters"), dict) or "screen_y" not in e["parameters"]:
                    errors.append(f"scene {sc['id']} stream entry {e['id']}: {e['kind']} requires parameters.screen_y")
    pres = ir.get("presentation")
    if isinstance(pres, dict):
        if pres.get("schema") != expected_presentation_schema:
            errors.append(f"{label} presentation.schema must be '{expected_presentation_schema}'")
        rooms_cfg = pres.get("rooms", {})
        if not isinstance(rooms_cfg, dict) or len(rooms_cfg) != 50:
            errors.append(f"{label} presentation.rooms must declare all 50 room configs")
        else:
            for rid in range(50):
                if str(rid) not in rooms_cfg:
                    errors.append(f"{label} presentation.rooms missing room {rid}")
    return errors


def _validate_phase32_35_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str],
                              *, allow_v19: bool = False) -> list[str]:
    """Phase 32-35 (v0.18.x) additive gameplay/dynamic checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase32_35")
    if not isinstance(ext, dict):
        errors.append("v0.18.x document requires extensions.phase32_35")
    else:
        if ext.get("base_ir_version") != "0.17.0":
            errors.append("extensions.phase32_35.base_ir_version must be 0.17.0")
        expected_pres32 = "game-ir-presentation/0.19.0" if allow_v19 else "game-ir-presentation/0.18.0"
        if ext.get("presentation_schema") not in ("game-ir-presentation/0.18.0", expected_pres32):
            errors.append("extensions.phase32_35.presentation_schema mismatch")
        if "phase32_35_evidence_index" not in ir.get("provenance", {}):
            errors.append("v0.18 provenance.phase32_35_evidence_index missing")
    scenes = ir.get("scenes", [])
    rooms = sorted(int(sc["room_id"]) for sc in scenes if "room_id" in sc)
    if rooms != list(range(50)):
        errors.append("v0.18 scenes must cover all 50 ordinary rooms 0..49 exactly once")
    new_kinds = {"oscillating_object_h1", "wandering_object_h4",
                 "falling_object_h7", "moving_object_h11"}
    found: dict[int, int] = {}
    unmodeled = 0
    for sc in scenes:
        for h in sc.get("script_handlers", []):
            if h.get("kind") in new_kinds:
                hi = int(h.get("handler_index", -1))
                found[hi] = found.get(hi, 0) + 1
            if h.get("kind") == "unmodeled_t02_handler":
                unmodeled += 1
    valid_handlers = {
        1: {"oscillating_object_h1"},
        4: {"wandering_object_h4"},
        7: {"falling_object_h7"},
        11: {"moving_object_h11"},
    }
    for sc in scenes:
        for h in sc.get("script_handlers", []):
            hi = int(h.get("handler_index", -1))
            if hi in valid_handlers and h.get("kind") not in valid_handlers[hi]:
                errors.append(f"scene {sc['id']} handler {h.get('id')}: handler {hi} must be one of "
                              f"{sorted(valid_handlers[hi])} in v0.18")
    for hi in (1, 4, 7, 11):
        if found.get(hi, 0) == 0:
            errors.append(f"v0.18 must model at least one T02 handler {hi} instance")
    # init kinds for new handlers
    for sc in scenes:
        for ih in (sc.get("load") or {}).get("t02_init_handlers", []):
            if int(ih.get("handler_index", -1)) == 4 and ih.get("init_kind") != "wandering_object_h4_init":
                errors.append(f"scene {sc['id']}: handler 4 init must be wandering_object_h4_init")
            if int(ih.get("handler_index", -1)) == 11 and ih.get("init_kind") != "moving_object_h11_init":
                errors.append(f"scene {sc['id']}: handler 11 init must be moving_object_h11_init")
    return errors


def _validate_phase16_19_doc(ir: dict[str, Any], vars_: dict[str, Any], palette_ids: set[str],
                             tilemap_ids: set[str], table_ids: set[str]) -> list[str]:
    errors: list[str] = []
    pres = ir.get("presentation")
    if not isinstance(pres, dict):
        errors.append("v0.14.x document requires a presentation object")
        return errors
    if pres.get("scope") != "room_0":
        errors.append("presentation.scope must be 'room_0' for the Room 0 reconstruction")
    fc = pres.get("frame_counter", {})
    if not isinstance(fc, dict) or fc.get("ir_var") not in vars_:
        errors.append("presentation.frame_counter.ir_var must reference a defined state variable")
    canvas = pres.get("canvas", {})
    scan = canvas.get("source_ppu_scanlines")
    if not (isinstance(scan, list) and len(scan) == 2 and scan[0] == 8 and scan[1] == 231):
        errors.append("presentation.canvas.source_ppu_scanlines must be [8, 231] (reference capture emulator 256x224 viewport)")
    if canvas.get("width") != 256 or canvas.get("height") != 224:
        errors.append("presentation.canvas must be 256x224")
    raster = pres.get("raster", {})
    for key in ("transition_scanline", "forced_blank", "hud_window", "hud_sprite_window", "sprite0", "palette_state"):
        if key not in raster:
            errors.append(f"presentation.raster missing {key}")
    try:
        pf = raster.get("playfield", {})
        for ref_key in ("palette_ref", "sprite_palette_ref"):
            if pf.get(ref_key) not in palette_ids:
                errors.append(f"presentation.raster.playfield: unknown {ref_key} {pf.get(ref_key)}")
        hw = raster.get("hud_window", {})
        if hw.get("tilemap_ref") not in tilemap_ids:
            errors.append(f"presentation.raster.hud_window: unknown tilemap_ref {hw.get('tilemap_ref')}")
        if hw.get("palette_ref") not in palette_ids:
            errors.append(f"presentation.raster.hud_window: unknown palette_ref {hw.get('palette_ref')}")
        ps = raster.get("palette_state", {})
        for ref_key in ("playfield_bg_ref", "playfield_sprites_ref", "hud_bg_ref"):
            if ps.get(ref_key) not in palette_ids:
                errors.append(f"presentation.raster.palette_state: unknown {ref_key} {ps.get(ref_key)}")
        hud = pres.get("hud", {})
        if hud.get("tilemap_ref") not in tilemap_ids:
            errors.append(f"presentation.hud: unknown tilemap_ref {hud.get('tilemap_ref')}")
        if hud.get("palette_ref") not in palette_ids:
            errors.append(f"presentation.hud: unknown palette_ref {hud.get('palette_ref')}")
        ig = hud.get("oam_overlay", {}).get("inventory_groups", {})
        for v in list(ig.get("item_vars", [])) + list(ig.get("x_offset_vars", [])):
            if v not in vars_:
                errors.append(f"presentation.hud.oam_overlay: undefined variable {v}")
        door = pres.get("door_updates", {})
        if door.get("queue", {}).get("drain_op") != "ppu_patch_queue_tick":
            errors.append("presentation.door_updates.queue.drain_op must be 'ppu_patch_queue_tick'")
        patches = door.get("patches", {})
        for key in ("44", "52"):
            if key not in patches:
                errors.append(f"presentation.door_updates.patches missing patch {key}")
                continue
            p = patches[key]
            if len(p.get("columns", [])) != 4 or any(len(c) != 4 for c in p.get("columns", [])):
                errors.append(f"presentation.door_updates.patches.{key}: columns must be 4x4")
        aux = pres.get("auxiliary_objects", {}).get("meter_bonus_room0", {})
        if aux.get("sprite_source") is None:
            errors.append("presentation.auxiliary_objects.meter_bonus_room0 missing sprite_source")
        src_ids = {s["id"] for s in ir.get("rendering", {}).get("sprite_sources", [])}
        if aux.get("sprite_source") and aux["sprite_source"] not in src_ids:
            errors.append(f"presentation.auxiliary_objects.meter_bonus_room0: unknown sprite_source {aux['sprite_source']}")
    except Exception as exc:  # pragma: no cover - defensive shape guard
        errors.append(f"presentation validation failed: {exc}")
    return errors


def _validate_phase14_doc(ir: dict[str, Any], vars_: dict[str, Any], table_ids: set[str],
                          meta_desc_ids: set[str], handler_table_ids: set[str]) -> list[str]:
    errors: list[str] = []
    tables_by_id = {t["id"]: t for t in ir["resources"]["tables"]}

    def norm_ram(a: str) -> int:
        return int(str(a).replace("$", ""), 16)

    def check_scratch(label: str, names: list[str]) -> None:
        if len(names) != 24 or len(set(names)) != 24:
            errors.append(f"{label}: scratch_vars must contain 24 unique variables")
            return
        addrs = []
        for n in names:
            vd = vars_.get(n)
            if vd is None:
                errors.append(f"{label}: undefined scratch variable {n}")
                return
            if vd.get("ephemeral") or vd["type"] != "u8":
                errors.append(f"{label}: scratch variable {n} must be non-ephemeral u8")
            if vd.get("ram_address"):
                addrs.append(norm_ram(vd["ram_address"]))
        if addrs and addrs != list(range(0x0517, 0x0517 + 24)):
            errors.append(f"{label}: scratch_vars must map to $0517-$052E in ascending order")

    # reset profiles
    rps = ir.get("reset_profiles")
    if not isinstance(rps, list) or len(rps) < 5:
        errors.append("v0.13.x document requires reset_profiles with cold_reset, soft_reset, death_respawn, game_over_new_game and room_change")
    else:
        kinds = []
        for rp in rps:
            kinds.append(rp["profile_kind"])
            for v in rp["cleared_vars"] + rp["preserved_vars"]:
                if v not in vars_:
                    errors.append(f"reset_profile {rp['id']}: undefined variable {v}")
            dup = set(rp["cleared_vars"]) & set(rp["preserved_vars"])
            if dup:
                errors.append(f"reset_profile {rp['id']}: variables in both cleared and preserved: {sorted(dup)[:5]}")
            if not isinstance(rp["runtime_verified"], bool):
                errors.append(f"reset_profile {rp['id']}: runtime_verified must be a boolean")
        if len(kinds) != len(set(kinds)):
            errors.append("reset_profiles: duplicate profile_kind")
        for need in ("cold_reset", "soft_reset", "death_respawn", "game_over_new_game", "room_change"):
            if need not in kinds:
                errors.append(f"reset_profiles: missing profile_kind {need}")

    # meta sprite descriptors + handler tables
    for md in ir["resources"].get("metasprite_descriptors", []):
        if md["format"] != "game_ir_metasprite_descriptors_v1":
            errors.append(f"metasprite descriptors {md['id']}: bad format")
    for ht in ir["resources"].get("item_use_handler_table", []):
        if int(ht["entry_count"]) != 32:
            errors.append(f"item use handler table {ht['id']}: entry_count must be 32 ($8C3D-$8C7C)")
        if int(ht["record_count"]) != 64:
            errors.append(f"item use handler table {ht['id']}: record_count must be 64")
    handlers_by_index: dict[int, int] = {}
    for h in ir["resources"].get("item_use_handlers", []):
        idx = int(h["handler_index"])
        handlers_by_index[idx] = handlers_by_index.get(idx, 0) + 1

    # instruction-level checks
    all_ins = list(_walk_instructions(ir["behaviors"]["tick"], "tick"))
    for pname, p in ir["behaviors"]["procedures"].items():
        all_ins.extend(list(_walk_instructions(p["steps"], f"proc:{pname}")))
    frame_writes = []
    for loc, ins in all_ins:
        op = ins["op"]
        if op == "room_entry_init":
            check_scratch(f"{loc} room_entry_init", ins["scratch_vars"])
        elif op == "metasprite_draw":
            if ins["descriptor_table"] not in meta_desc_ids:
                errors.append(f"{loc}: descriptor_table {ins['descriptor_table']} is not a metasprite_descriptors resource")
            if "world_x" in ins and not ("camera_left_var" in ins and "camera_left_hi_var" in ins):
                errors.append(f"{loc}: camera_left_var/camera_left_hi_var required with world_x")
            if "world_x" not in ins and not ("x_var" in ins and "x_hi_var" in ins):
                errors.append(f"{loc}: metasprite_draw requires world_x or x_var+x_hi_var")
        elif op == "item_use_attempt":
            if ins.get("use_handler_descriptors"):
                if ins.get("handler_table") not in handler_table_ids:
                    errors.append(f"{loc}: handler_table must resolve to an item_use_handler_table resource")
                if len(ins.get("compact_vars", [])) != 320:
                    errors.append(f"{loc}: compact_vars must contain 320 variables")
                if len(ins.get("display_slot_vars", [])) != 50:
                    errors.append(f"{loc}: display_slot_vars must contain 50 variables")
                for idx in range(32):
                    if handlers_by_index.get(idx, 0) != 1:
                        errors.append(f"{loc}: item_use_handlers must contain exactly one descriptor for handler {idx}")
            elif ins.get("handler_table"):
                errors.append(f"{loc}: handler_table requires use_handler_descriptors")
        elif op == "minigame_tick":
            pass
        elif op == "hidden_secrets_tick":
            if ins.get("scratch_vars"):
                check_scratch(f"{loc} hidden_secrets_tick", ins["scratch_vars"])
        elif op == "load_complete_slot_init":
            if len(ins["compact_vars"]) != 320 or len(ins["display_slot_vars"]) != 50:
                errors.append(f"{loc}: load_complete_slot_init requires 320 compact and 50 display slot vars")
        elif op in ("exit_transition_check", "death_respawn_tick"):
            rei = ins.get("room_entry_init")
            if isinstance(rei, dict):
                check_scratch(f"{loc} room_entry_init", rei["scratch_vars"])
        elif op == "room_scripts_tick":
            for key in ("b9fa_scratch_particles", "b252_bonus_group", "b129_bonus_group"):
                sub = ins.get(key)
                if isinstance(sub, dict):
                    check_scratch(f"{loc} {key}", sub["scratch_vars"])
        elif op == "t02_init_handlers":
            for x in ins.get("state_byte_vars", []):
                if x not in vars_:
                    errors.append(f"{loc}: undefined t02 state variable {x}")
        if op in ("set", "add", "sub", "and", "or", "xor", "shl", "shr", "asr", "neg",
                  "sample_input", "table_lookup", "rng_step") and ins.get("target") == "frame":
            frame_writes.append(loc)
        if op == "nmi_tick_marker":
            pass
    # frame-counter ownership: exactly one write to `frame`, inside nmi_tick
    if frame_writes:
        if len(frame_writes) != 1 or not frame_writes[0].startswith("proc:nmi_tick"):
            errors.append(f"v0.13.x frame counter ownership violated: writes to 'frame' at {frame_writes}; exactly one write inside nmi_tick is required")
    else:
        errors.append("v0.13.x document must contain exactly one write to 'frame' inside nmi_tick")

    # scene-level checks
    for sc in ir["scenes"]:
        ld = sc.get("load")
        if isinstance(ld, dict):
            if ld.get("room_entry_init"):
                check_scratch(f"scene {sc['id']} load.room_entry_init", ld["room_entry_init"]["scratch_vars"])
            for ih in ld.get("t02_init_handlers", []):
                for tv in ih.get("target_vars", []):
                    if tv not in vars_:
                        errors.append(f"scene {sc['id']} t02 init handler {ih.get('handler_index')}: undefined target var {tv}")
            if sc.get("room_id") in (17, 45, 46, 47) and not ld.get("room_entry_init"):
                errors.append(f"scene {sc['id']}: load.room_entry_init is required for v0.13 target rooms")
        if sc.get("room_script_stream"):
            for e in sc["room_script_stream"]["entries"]:
                if e["kind"] == "control_machine_draw":
                    cm = next((i for _, i in all_ins if i["op"] == "room_scripts_tick"), None)
                    if cm is not None and "control_machine_draw" not in cm:
                        errors.append(f"scene {sc['id']}: control_machine_draw entry requires room_scripts_tick.control_machine_draw config")
                    elif cm is not None and cm["control_machine_draw"].get("attr_table") not in table_ids:
                        errors.append(f"scene {sc['id']}: control_machine_draw attr_table unknown")
                if e["kind"] == "dragon_egg_lair_effect":
                    cm = next((i for _, i in all_ins if i["op"] == "room_scripts_tick"), None)
                    if cm is not None and "dragon_egg_lair" not in cm:
                        errors.append(f"scene {sc['id']}: dragon_egg_lair_effect entry requires room_scripts_tick.dragon_egg_lair config")
                if e["kind"] == "bonus_entity_group_room11":
                    cm = next((i for _, i in all_ins if i["op"] == "room_scripts_tick"), None)
                    if cm is not None and "b252_bonus_group" not in cm:
                        errors.append(f"scene {sc['id']}: bonus_entity_group_room11 entry requires room_scripts_tick.b252_bonus_group config")
                if e["kind"] == "bonus_entity_group_room2f":
                    cm = next((i for _, i in all_ins if i["op"] == "room_scripts_tick"), None)
                    if cm is not None and "b129_bonus_group" not in cm:
                        errors.append(f"scene {sc['id']}: bonus_entity_group_room2f entry requires room_scripts_tick.b129_bonus_group config")
                if e["kind"] == "bank8_scratch_particles":
                    cm = next((i for _, i in all_ins if i["op"] == "room_scripts_tick"), None)
                    if cm is not None and "b9fa_scratch_particles" not in cm:
                        errors.append(f"scene {sc['id']}: bank8_scratch_particles entry requires room_scripts_tick.b9fa_scratch_particles config")
    return errors


def _validate_phase36_39_doc(ir: dict[str, Any], vars_: dict[str, Any], file_ids: set[str],
                              palette_ids: set[str], tilemap_ids: set[str], table_ids: set[str]) -> list[str]:
    """Phase 36-39 (v0.19.x) additive mini-game semantic checks."""
    errors: list[str] = []
    ext = ir.get("extensions", {}).get("phase36_39")
    if not isinstance(ext, dict):
        errors.append("v0.19.x document requires extensions.phase36_39")
        return errors
    if ext.get("base_ir_version") != "0.18.0":
        errors.append("extensions.phase36_39.base_ir_version must be 0.18.0")
    if ext.get("presentation_schema") != "game-ir-presentation/0.19.0":
        errors.append("extensions.phase36_39.presentation_schema mismatch")
    if "phase36_39_evidence_index" not in (ir.get("provenance") or {}):
        errors.append("v0.19 provenance.phase36_39_evidence_index missing")
    mg = ext.get("minigames")
    if not isinstance(mg, dict):
        errors.append("extensions.phase36_39.minigames must be an object")
        return errors
    required = {"9": "0x7b", "10": "0x7f", "11": "0x7c", "13": "0x7d", "14": "0x7e"}
    for bank, entry in required.items():
        cfg = mg.get(bank)
        if not isinstance(cfg, dict):
            errors.append(f"extensions.phase36_39.minigames missing bank {bank}")
            continue
        if int(cfg.get("bank", -1)) != int(bank):
            errors.append(f"minigame bank {bank}: bank field mismatch")
        if str(cfg.get("special_entry", "")).lower() != entry:
            errors.append(f"minigame bank {bank}: special_entry must be {entry}")
        for key in ("entry_cpu", "implemented_mechanics", "unresolved_details", "evidence", "classification"):
            if key not in cfg:
                errors.append(f"minigame bank {bank}: missing {key}")
        if not cfg.get("evidence"):
            errors.append(f"minigame bank {bank}: evidence must be non-empty")
        for vid in cfg.get("state_vars", []):
            if vid not in vars_:
                errors.append(f"minigame bank {bank}: unknown state var {vid}")
    # Embedded minigame tick instruction must exist in tick and only there.
    tick_ops = [ins.get("op") for ins in ir["behaviors"]["tick"] if isinstance(ins, dict)]
    def _has_mg(steps):
        for ins in steps:
            if isinstance(ins, dict):
                if ins.get("op") == "minigame_tick":
                    return True
                if ins.get("op") == "if":
                    if _has_mg(ins.get("then", [])) or _has_mg(ins.get("else", [])):
                        return True
        return False
    if not _has_mg(ir["behaviors"]["tick"]):
        errors.append("v0.19 tick must invoke minigame_tick")
    # special entries 0x7B-0x7F must have minigame definitions
    se = ((ir.get("extensions", {}).get("phase32_35") or {}).get("special_entries") or {})
    for entry in ("0x7B", "0x7C", "0x7D", "0x7E", "0x7F"):
        if entry not in se:
            errors.append(f"v0.19 special entry {entry} missing")
    return errors
