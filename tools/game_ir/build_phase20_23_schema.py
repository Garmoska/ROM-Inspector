"""Build the additive Game IR v0.15.0 JSON Schema from the v0.14.0 schema.

The historical v0.13 shared schema and the v0.14 schema are left byte-identical.
The v0.15 schema accepts every v0.14 document plus the additive multi-room
presentation model (``game-ir-presentation/0.15.0``), the celebration popup
sprite source, the ``scene_load_ready`` presentation event fields and the
``provenance.phase20_23_evidence_index`` pointer.

Run from the repository root::

    python tools/game_ir/build_phase20_23_schema.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir-0.14.schema.json"
OUT_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir-0.15.schema.json"
PKG_SCHEMA = REPO_ROOT / "output/semantic-model-v2/phase-20-23/schema/game-ir-0.15.schema.json"

V15_ID = "https://rom-inspector.local/schemas/game-ir/0.15.0/game-ir.schema.json"


def _presentation_def() -> dict:
    int_pair = {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "integer"}}
    evidence = {"$ref": "#/$defs/evidence_list"}
    column_write = {
        "type": "object",
        "additionalProperties": False,
        "required": ["col", "values"],
        "properties": {
            "col": {"type": "integer", "minimum": 0, "maximum": 31},
            "values": {"type": "array", "minItems": 4, "maxItems": 4, "items": {"type": "integer", "minimum": 0, "maximum": 255}},
            "rom_stream": {"type": "string"},
            "bytes": {"type": "string"},
        },
    }
    room_def = {
        "type": "object",
        "additionalProperties": False,
        "required": ["room_id", "scene_id", "tilemap_ref", "playfield_palette_ref",
                     "playfield_backdrop_color", "sprite_palette_ref", "hud_restore_palette_ref", "evidence"],
        "properties": {
            "room_id": {"type": "integer", "minimum": 0, "maximum": 255},
            "scene_id": {"type": "string"},
            "tilemap_ref": {"type": "string"},
            "playfield_palette_ref": {"type": "string"},
            "playfield_backdrop_color": {"type": "integer", "minimum": 0, "maximum": 63},
            "sprite_palette_ref": {"type": "string"},
            "hud_restore_palette_ref": {"type": "string"},
            "block_map_ref": {"type": "string"},
            "width_blocks": {"type": "integer", "minimum": 1},
            "priority_pass": {
                "type": "object",
                "additionalProperties": False,
                "required": ["kind", "threshold", "stream_order"],
                "properties": {
                    "kind": {"enum": ["oam_priority_pass", "oam_priority_pass_alt"]},
                    "threshold": {"type": "integer", "minimum": 0, "maximum": 255},
                    "stream_order": {"type": "integer", "minimum": 0},
                    "rom_handler": {"type": "string"},
                    "note": {"type": "string"},
                },
            },
            "dynamic_background": {"type": "object"},
            "region_effect": {"type": "object"},
            "evidence": evidence,
            "notes": {"type": "string"},
        },
    }
    return {
        "type": "object",
        "required": ["schema", "scope", "canvas", "raster", "hud", "rooms", "evidence"],
        "properties": {
            "schema": {"const": "game-ir-presentation/0.15.0"},
            "scope": {"const": "multi_room"},
            "frame_counter": {
                "type": "object",
                "required": ["ir_var", "offset"],
                "properties": {
                    "ir_var": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "maximum": 255},
                    "evidence": evidence,
                    "note": {"type": "string"},
                },
            },
            "canvas": {
                "type": "object",
                "required": ["source_ppu_scanlines", "width", "height"],
                "properties": {
                    "source_ppu_scanlines": int_pair,
                    "width": {"type": "integer", "minimum": 1},
                    "height": {"type": "integer", "minimum": 1},
                    "note": {"type": "string"},
                },
            },
            "raster": {
                "type": "object",
                "required": ["playfield", "transition_scanline", "forced_blank", "hud_window",
                             "hud_sprite_window", "sprite0", "palette_state"],
                "properties": {
                    "loading_color_index": {"type": "integer", "minimum": 0, "maximum": 63},
                    "playfield": {"type": "object"},
                    "transition_scanline": {"type": "object"},
                    "forced_blank": {"type": "array", "items": {"type": "object"}},
                    "hud_window": {"type": "object"},
                    "hud_sprite_window": {"type": "object"},
                    "sprite0": {"type": "object"},
                    "palette_state": {"type": "object"},
                },
            },
            "hud": {
                "type": "object",
                "required": ["tilemap_ref", "palette_ref", "oam_overlay"],
                "properties": {
                    "tilemap_ref": {"type": "string"},
                    "visible_tilemap_rows": int_pair,
                    "palette_ref": {"type": "string"},
                    "overlay_source": {"type": "string"},
                    "oam_overlay": {"type": "object"},
                    "note": {"type": "string"},
                },
            },
            "meter_hud": {
                "type": "object",
                "required": ["state_vars", "events", "oam", "animation", "vram_updates"],
                "properties": {
                    "source": {"type": "string"},
                    "state_vars": {"type": "object"},
                    "events": {"type": "object"},
                    "oam": {"type": "object"},
                    "animation": {"type": "object"},
                    "vram_updates": {
                        "type": "object",
                        "required": ["active", "restore"],
                        "properties": {
                            "layout": {"type": "string"},
                            "active": {"type": "array", "items": column_write},
                            "restore": {"type": "array", "items": column_write},
                        },
                    },
                    "evidence": evidence,
                    "note": {"type": "string"},
                },
            },
            "rooms": {"type": "object", "additionalProperties": room_def},
            "auxiliary_objects": {"type": "object"},
            "evidence": evidence,
            "notes": {"type": "array", "items": {"type": "object"}},
        },
    }


def main() -> int:
    base = json.loads(SRC_SCHEMA.read_text(encoding="utf-8"))
    schema = copy.deepcopy(base)
    schema["$id"] = V15_ID
    schema["title"] = "Game IR v0.15.0 (additive multi-room presentation reconstruction)"
    schema["description"] = (
        "Additive Game IR schema: accepts every v0.14 document shape plus the "
        "v0.15 multi-room presentation model (game-ir-presentation/0.15.0), the "
        "celebration_popup sprite source and scene_load_ready presentation events."
    )
    props = schema["properties"]
    props["ir_version"]["pattern"] = "^0\\.(8|9|10|11|12|13|14|15)\\.[0-9]+$"
    schema["$defs"]["presentation"] = _presentation_def()
    # sprite source: celebration popup variant
    popup_variant = {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "kind", "pattern_table", "palette_ref"],
        "properties": {
            "id": {"type": "string"},
            "kind": {"const": "celebration_popup"},
            "pattern_table": {"enum": [0, 1]},
            "palette_ref": {"type": "string"},
            "scene_ref": {"type": "string"},
            "note": {"type": "string"},
        },
    }
    region_variant = {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "kind", "pattern_table", "palette_ref"],
        "properties": {
            "id": {"type": "string"},
            "kind": {"const": "region_effect_metasprite"},
            "pattern_table": {"enum": [0, 1]},
            "palette_ref": {"type": "string"},
            "scene_ref": {"type": "string"},
            "note": {"type": "string"},
        },
    }
    one_of = schema["$defs"]["sprite_source"]["oneOf"]
    if not any(o.get("properties", {}).get("kind", {}).get("const") == "celebration_popup" for o in one_of):
        one_of.append(popup_variant)
    if not any(o.get("properties", {}).get("kind", {}).get("const") == "region_effect_metasprite" for o in one_of):
        one_of.append(region_variant)
    # scene_load_ready presentation event fields
    slr = schema["$defs"]["instr_scene_load_ready"]["properties"]
    slr["emit_event"] = {"type": "string"}
    slr["room_id_var"] = {"type": "string"}
    slr["meter_timer_var"] = {"type": "string"}
    slr["meter_redraw_event"] = {"type": "string"}
    # provenance pointer
    schema["$defs"]["provenance"]["properties"]["phase20_23_evidence_index"] = {"type": "string"}
    txt = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    OUT_SCHEMA.write_text(txt, encoding="utf-8")
    PKG_SCHEMA.parent.mkdir(parents=True, exist_ok=True)
    PKG_SCHEMA.write_text(txt, encoding="utf-8")
    print(json.dumps({"schema_out": str(OUT_SCHEMA.relative_to(REPO_ROOT)).replace("\\", "/"),
                      "bytes": len(txt)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
