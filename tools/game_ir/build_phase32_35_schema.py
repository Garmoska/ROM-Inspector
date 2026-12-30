"""Build the additive Game IR v0.18.0 schema from v0.17.0 (deterministic).

Adds:
  * ir_version 0.18.x pattern and presentation schema const 0.18.0;
  * T02 handler variants oscillating_object_h1, wandering_object_h4,
    falling_object_h7, moving_object_h11;
  * T02 init kinds wandering_object_h4_init, moving_object_h11_init;
  * sprite-source kinds for the four new T02 handler renderers;
  * provenance phase32_35_evidence_index.
Historical v0.13-v0.17 schemas are left byte-identical.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema"
V17 = SRC_SCHEMA / "game-ir-0.17.schema.json"
V18 = SRC_SCHEMA / "game-ir-0.18.schema.json"

_STR = {"type": "string"}
_INT = {"type": "integer", "minimum": 0, "maximum": 255}
_INT_WIDE = {"type": "integer", "minimum": 0, "maximum": 65535}
_STR_LIST = {"type": "array", "items": {"type": "string"}}


def _obj(props: dict, required: list[str]) -> dict:
    return {"additionalProperties": False, "properties": props, "required": required, "type": "object"}


def _base_t02(kind: str) -> dict:
    return {
        "id": _STR, "kind": {"const": kind}, "entry_index": {"type": "integer", "minimum": 0, "maximum": 1023},
        "handler_index": {"type": "integer", "minimum": 0, "maximum": 255}, "handler_cpu": _STR,
        "parameter": _INT, "evidence": {"$ref": "#/$defs/evidence_list"},
    }


def _with_table(props: dict, stride: int) -> dict:
    props.update({
        "table_cpu": _STR, "table_entry_index": _INT, "table_resource": _STR,
        "table_stride": {"const": stride},
    })
    return props


def main() -> int:
    sch = copy.deepcopy(json.loads(V17.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.18.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.18.0 (additive complete gameplay mechanics and dynamic world)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.18.0 additive: T02 handlers 1/4/7/11 modeled descriptors and init kinds, "
                          "special-entry dispatch, bank-0 script handlers and dynamic presentation.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17|18)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.18.0"
    prov_props = defs["provenance"]["properties"]
    prov_props.setdefault("phase32_35_evidence_index", {"type": "string"})

    # init kinds
    ik = defs["t02_init_handler"]["properties"]["init_kind"]["enum"]
    for k in ("wandering_object_h4_init", "moving_object_h11_init"):
        if k not in ik:
            ik.append(k)

    # T02 handler variants
    t02 = defs["t02_handler"]
    existing = {v.get("properties", {}).get("kind", {}).get("const") for v in t02["oneOf"]}

    def add_t02(var: dict) -> None:
        k = var["properties"]["kind"]["const"]
        if k in existing:
            return
        t02["oneOf"].append(var)
        existing.add(k)

    p = _base_t02("oscillating_object_h1")
    p = _with_table(p, 3)
    p.update({
        "state_y_var": _STR, "state_dir_var": _STR, "tile_base": _INT, "sprite_attr": _INT,
        "pattern_table": {"enum": [0, 1]}, "visibility_margin": _INT, "overlap_x_offset": _INT,
        "overlap_y_offset": _INT, "overlap_x_half_width": _INT, "overlap_y_extent": _INT,
        "meter_add": _INT, "meter_value_var": _STR, "meter_display_var": _STR,
        "rng_trigger_max": _INT, "rng_even_trigger_max": _INT,
    })
    add_t02(_obj(p, list(p.keys())))

    p = _base_t02("wandering_object_h4")
    p.update({
        "state_x_lo_var": _STR, "state_x_hi_var": _STR, "state_y_var": _STR, "state_phase_var": _STR,
        "vectors_table": _STR, "room_limit_table": _STR, "room_id_var": _STR, "room_table_offset": _INT,
        "x_min_threshold": _INT, "x_min_clamp": _INT, "x_max_threshold": _INT, "x_max_clamp": _INT,
        "y_min_threshold": _INT, "y_min_clamp": _INT, "y_max_threshold": _INT, "y_max_clamp": _INT,
        "tile_base_add": _INT, "tile_alt_add": _INT, "tile_phase_scale": _INT,
        "tile_phase_flip_threshold": _INT, "sprite_attr_low": _INT, "sprite_attr_flip": _INT,
        "overlap_y_min": _INT, "overlap_y_max_exclusive": _INT, "overlap_player_y_min": _INT,
        "overlap_x_half_width": _INT, "meter_add": _INT, "meter_value_var": _STR, "meter_display_var": _STR,
    })
    add_t02(_obj(p, list(p.keys())))

    p = _base_t02("falling_object_h7")
    p = _with_table(p, 5)
    p.update({
        "state_len_var": _STR, "player_anim_state_var": _STR, "player_screen_y_var": _STR,
        "player_world_x_var": _STR, "tile_chain": _INT, "tile_cap": _INT,
        "y_base_field": _INT, "state_init_field": _INT, "attr_field": _INT,
        "proximity_add": _INT, "proximity_limit": _INT, "overlap_x_half_width": _INT,
        "overlap_y_extent": _INT, "trigger_anim_state": _INT, "trigger_state_sub": _INT,
        "trigger_world_x_sub": _INT, "ride_anim_state": _INT, "ride_y_offset": _INT,
        "ride_world_x_offset": _INT, "meter_add": _INT, "meter_value_var": _STR,
        "meter_display_var": _STR, "anim_arg_var": _STR, "anim_proc": _STR,
    })
    add_t02(_obj(p, list(p.keys())))

    p = _base_t02("moving_object_h11")
    p = _with_table(p, 8)
    p.update({
        "state_x_lo_var": _STR, "state_x_hi_var": _STR, "state_dir_var": _STR, "state_timer_var": _STR,
        "tile_base_add": _INT, "sprite_attr_add": _INT, "overlap_x_half_width": _INT,
        "overlap_y_extent": _INT, "meter_value_var": _STR, "meter_display_var": _STR,
    })
    add_t02(_obj(p, list(p.keys())))

    # special-entry exit records (optional string field on exit_record)
    defs["exit_record"]["properties"].setdefault("special_entry", {"type": "string"})

    # bank-0 room-script kinds (Phase 32-35) and per-entry script_config/parameters
    entry = defs["room_script_entry"]
    rk = entry["properties"]["kind"]["enum"]
    new_kinds = [
        "special_warp_bb7e", "region_screen_shift", "ppu_chr_packet_animation", "chest_draw_949c",
        "floor_drift_9afe", "state_draw_9c0c", "rising_platform_952e", "launch_9793", "ride_9850",
        "bounce_9906", "rug_launch_a845", "spring_a996", "crumble_a4b6", "burn_b0f2",
        "popup_spin_aeee", "river_aaf2", "winch_8e75", "portcullis_draw_8fef", "overlay_bbc8",
        "pogie_trigger_aa2b", "medicine_use_9a7d", "cymbals_use_9c92", "rope_use_9311",
    ]
    for k in new_kinds:
        if k not in rk:
            rk.append(k)
    entry["properties"].setdefault("script_config", {"type": "object"})
    pdefs = defs["room_script_parameters"]["properties"]
    for k in ("x_min", "x_max"):
        pdefs.setdefault(k, {"type": "integer", "minimum": 0, "maximum": 65535})
    pdefs.setdefault("threshold", {"type": "integer", "minimum": 0, "maximum": 255})

    # sprite source variants
    ss = defs["sprite_source"]
    ss_existing = {v.get("properties", {}).get("kind", {}).get("const") for v in ss["oneOf"]}

    def add_src(kind: str, *, handler_id: bool) -> None:
        if kind in ss_existing:
            return
        props = {
            "id": _STR, "kind": {"const": kind}, "scene_ref": _STR, "pattern_table": {"enum": [0, 1]},
            "palette_ref": _STR, "scroll_left_var": _STR, "scroll_left_hi_var": _STR, "note": _STR,
        }
        req = ["id", "kind", "scene_ref", "pattern_table", "palette_ref", "scroll_left_var", "scroll_left_hi_var"]
        if handler_id:
            props["handler_id"] = _STR
            req.insert(3, "handler_id")
        ss["oneOf"].append(_obj(props, req))
        ss_existing.add(kind)

    add_src("t02_h1_group", handler_id=False)
    add_src("t02_h4_group", handler_id=True)
    add_src("t02_h7_group", handler_id=True)
    add_src("t02_h11_group", handler_id=True)
    add_src("bank0_draw_group", handler_id=False)

    text = json.dumps(sch, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    V18.write_text(text, encoding="utf-8")
    pkg_schema = REPO_ROOT / "output/semantic-model-v2/phase-32-35/schema"
    pkg_schema.mkdir(parents=True, exist_ok=True)
    (pkg_schema / "game-ir-0.18.schema.json").write_text(text, encoding="utf-8")
    print("wrote", V18, len(text), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
