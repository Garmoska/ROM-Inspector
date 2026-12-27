"""Build the additive Game IR v0.14.0 JSON Schema from the authoritative v0.13.0 schema.

The historical shared schema ``src/game_ir/schema/game-ir.schema.json`` is left
byte-identical so the Phase 11/12/14 schema preservation tests remain untouched.
This script emits a separate v0.14 schema that accepts every v0.13 document
shape plus the additive v0.14 presentation section and the
``ppu_patch_queue_tick`` behavior instruction.

Run from the repository root::

    python tools/game_ir/build_phase16_19_schema.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir.schema.json"
OUT_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir-0.14.schema.json"
PKG_SCHEMA = REPO_ROOT / "output/semantic-model-v2/phase-16-19/schema/game-ir-0.14.schema.json"

V14_ID = "https://rom-inspector.local/schemas/game-ir/0.14.0/game-ir.schema.json"


def _presentation_def() -> dict:
    """Machine-readable presentation model schema (Room 0 HUD, raster, dynamic PPU)."""
    int_pair = {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "integer"}}
    int_list = {"type": "array", "items": {"type": "integer"}}
    evidence = {"$ref": "#/$defs/evidence_list"}
    return {
        "type": "object",
        "required": ["schema", "scope", "canvas", "raster", "hud", "door_updates", "auxiliary_objects", "evidence"],
        "properties": {
            "schema": {"type": "string"},
            "scope": {"type": "string"},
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
                    "playfield": {
                        "type": "object",
                        "required": ["canvas_rows", "ppu_scanlines", "palette_ref", "sprite_palette_ref"],
                        "properties": {
                            "canvas_rows": int_pair,
                            "ppu_scanlines": int_pair,
                            "palette_ref": {"type": "string"},
                            "sprite_palette_ref": {"type": "string"},
                            "scroll": {"type": "string"},
                            "note": {"type": "string"},
                        },
                    },
                    "transition_scanline": {
                        "type": "object",
                        "required": ["ppu_scanline", "canvas_row", "background", "sprite0_pixel", "backdrop_color"],
                        "properties": {
                            "ppu_scanline": {"type": "integer"},
                            "canvas_row": {"type": "integer"},
                            "background": {
                                "type": "object",
                                "required": ["tile", "nametable_row", "coarse_x", "palette_index",
                                             "color_index", "x_start", "x_end"],
                                "properties": {
                                    "tile": {"type": "integer", "minimum": 0, "maximum": 255},
                                    "nametable_row": {"type": "integer", "minimum": 0, "maximum": 31},
                                    "coarse_x": {"type": "integer", "minimum": 0, "maximum": 31},
                                    "palette_index": {"type": "integer", "minimum": 0, "maximum": 3},
                                    "color_index": {"type": "integer", "minimum": 0, "maximum": 63},
                                    "x_start": {"type": "integer", "minimum": 0, "maximum": 255},
                                    "x_end": {"type": "integer", "minimum": 0, "maximum": 255},
                                },
                            },
                            "sprite0_pixel": {
                                "type": "object",
                                "required": ["x", "color_index"],
                                "properties": {
                                    "x": {"type": "integer", "minimum": 0, "maximum": 255},
                                    "color_index": {"type": "integer", "minimum": 0, "maximum": 63},
                                },
                            },
                            "backdrop_color": {"type": "integer", "minimum": 0, "maximum": 63},
                            "dot_timing_note": {"type": "string"},
                        },
                    },
                    "forced_blank": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["ppu_scanlines", "color_index"],
                            "properties": {
                                "ppu_scanlines": int_pair,
                                "color_index": {"type": "integer", "minimum": 0, "maximum": 63},
                                "note": {"type": "string"},
                            },
                        },
                    },
                    "hud_window": {
                        "type": "object",
                        "required": ["ppu_scanlines", "canvas_rows", "tilemap_ref", "source_tilemap_rows",
                                     "palette_ref", "nametable_base", "coarse_y_preset", "mirroring"],
                        "properties": {
                            "ppu_scanlines": int_pair,
                            "canvas_rows": int_pair,
                            "tilemap_ref": {"type": "string"},
                            "source_tilemap_rows": int_pair,
                            "palette_ref": {"type": "string"},
                            "nametable_base": {"type": "integer", "minimum": 0, "maximum": 3},
                            "coarse_y_preset": {"type": "integer", "minimum": 0, "maximum": 31},
                            "mirroring": {"type": "string"},
                            "ppu_ctrl": {"type": "integer", "minimum": 0, "maximum": 255},
                            "ppu_mask_bg_only": {"type": "integer", "minimum": 0, "maximum": 255},
                            "ppu_mask_full": {"type": "integer", "minimum": 0, "maximum": 255},
                            "ppu_mask_sprites_off": {"type": "integer", "minimum": 0, "maximum": 255},
                            "note": {"type": "string"},
                        },
                    },
                    "hud_sprite_window": {
                        "type": "object",
                        "required": ["ppu_scanlines", "ppu_mask", "behind_background"],
                        "properties": {
                            "ppu_scanlines": int_pair,
                            "ppu_mask": {"type": "integer", "minimum": 0, "maximum": 255},
                            "behind_background": {"type": "boolean"},
                            "left_column_clip_scanlines": int_pair,
                            "note": {"type": "string"},
                        },
                    },
                    "sprite0": {
                        "type": "object",
                        "required": ["oam_slot", "oam_record", "hit_scanline"],
                        "properties": {
                            "oam_slot": {"type": "integer", "minimum": 0, "maximum": 63},
                            "oam_record": {"type": "array", "minItems": 4, "maxItems": 4,
                                           "items": {"type": "integer", "minimum": 0, "maximum": 255}},
                            "hit_scanline": {"type": "integer", "minimum": 0, "maximum": 239},
                            "note": {"type": "string"},
                        },
                    },
                    "palette_state": {
                        "type": "object",
                        "required": ["playfield_bg_ref", "playfield_sprites_ref", "hud_bg_ref"],
                        "properties": {
                            "playfield_bg_ref": {"type": "string"},
                            "playfield_sprites_ref": {"type": "string"},
                            "hud_bg_ref": {"type": "string"},
                            "hud_palette_writes": {"type": "array", "items": {"type": "object"}},
                            "nmi_sprite_palette_write": {"type": "object"},
                            "restore_bg_palette_writes": {"type": "object"},
                            "ppu_write_timeline": {"type": "array", "items": {"type": "object"}},
                        },
                    },
                },
            },
            "hud": {
                "type": "object",
                "required": ["tilemap_ref", "visible_tilemap_rows", "palette_ref", "overlay_source", "oam_overlay"],
                "properties": {
                    "tilemap_ref": {"type": "string"},
                    "visible_tilemap_rows": int_pair,
                    "palette_ref": {"type": "string"},
                    "overlay_source": {"type": "string"},
                    "oam_overlay": {
                        "type": "object",
                        "required": ["slot0_marker", "inventory_groups"],
                        "properties": {
                            "slot0_marker": {
                                "type": "object",
                                "required": ["slot", "y", "tile", "attr", "x"],
                                "properties": {
                                    "slot": {"type": "integer"},
                                    "y": {"type": "integer"},
                                    "tile": {"type": "integer"},
                                    "attr": {"type": "integer"},
                                    "x": {"type": "integer"},
                                },
                            },
                            "inventory_groups": {
                                "type": "object",
                                "required": ["first_slot", "group_count", "slots_per_group", "y_rows",
                                             "tile_base", "tile_layout", "attr", "x_bases", "x_group_step",
                                             "item_vars", "x_offset_vars", "clamp_rules"],
                                "properties": {
                                    "first_slot": {"type": "integer", "minimum": 0, "maximum": 63},
                                    "group_count": {"type": "integer", "minimum": 1, "maximum": 16},
                                    "slots_per_group": {"type": "integer", "minimum": 1, "maximum": 8},
                                    "y_rows": int_pair,
                                    "tile_base": {"type": "integer", "minimum": 0, "maximum": 255},
                                    "tile_layout": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                                    "attr": {"type": "integer", "minimum": 0, "maximum": 255},
                                    "x_bases": int_list,
                                    "x_group_step": {"type": "integer"},
                                    "item_vars": {"type": "array", "items": {"type": "string"}},
                                    "x_offset_vars": {"type": "array", "items": {"type": "string"}},
                                    "clamp_rules": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "required": ["slots", "comparison", "threshold", "set_x"],
                                            "properties": {
                                                "slots": int_list,
                                                "comparison": {"enum": ["lt", "ge"]},
                                                "threshold": {"type": "integer"},
                                                "set_x": {"type": "integer"},
                                            },
                                        },
                                    },
                                    "note": {"type": "string"},
                                },
                            },
                        },
                    },
                },
            },
            "door_updates": {
                "type": "object",
                "required": ["queue", "patches", "evidence"],
                "properties": {
                    "queue": {
                        "type": "object",
                        "required": ["drain_op", "drain_rule", "initial_pending"],
                        "properties": {
                            "drain_op": {"type": "string"},
                            "drain_rule": {"type": "string"},
                            "initial_pending": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "required": ["patch", "x_arg", "y_arg"],
                                    "properties": {
                                        "patch": {"type": "integer", "minimum": 0, "maximum": 255},
                                        "x_arg": {"type": "integer"},
                                        "y_arg": {"type": "integer"},
                                    },
                                },
                            },
                            "note": {"type": "string"},
                        },
                    },
                    "patches": {
                        "type": "object",
                        "additionalProperties": {
                            "type": "object",
                            "required": ["patch_id", "x_arg", "y_arg", "world_tile_col", "world_tile_row",
                                         "columns", "attr_byte", "rom_source"],
                            "properties": {
                                "patch_id": {"type": "integer", "minimum": 0, "maximum": 255},
                                "x_arg": {"type": "integer"},
                                "y_arg": {"type": "integer"},
                                "world_tile_col": {"type": "integer"},
                                "world_tile_row": {"type": "integer"},
                                "columns": {"type": "array", "minItems": 4, "maxItems": 4,
                                            "items": {"type": "array", "minItems": 4, "maxItems": 4,
                                                      "items": {"type": "integer", "minimum": 0, "maximum": 255}}},
                                "attr_byte": {"type": "integer", "minimum": 0, "maximum": 255},
                                "rom_source": {"type": "object"},
                                "visible_effect": {"type": "string"},
                            },
                        },
                    },
                    "evidence": evidence,
                },
            },
            "auxiliary_objects": {
                "type": "object",
                "required": ["meter_bonus_room0"],
                "properties": {
                    "meter_bonus_room0": {
                        "type": "object",
                        "required": ["world_x", "screen_y", "sprite_source", "evidence"],
                        "properties": {
                            "world_x": int_list,
                            "screen_y": {"type": "integer"},
                            "sprite_source": {"type": "string"},
                            "overlap_semantics": {"type": "string"},
                            "evidence": evidence,
                        },
                    },
                },
            },
            "evidence": evidence,
            "notes": {"type": "array", "items": {"type": "string"}},
        },
    }


def build_schema() -> dict:
    base = json.loads(SRC_SCHEMA.read_text(encoding="utf-8"))
    sch = copy.deepcopy(base)
    sch["$id"] = V14_ID
    sch["title"] = "Game IR v0.14.0 (additive Room 0 presentation reconstruction)"
    sch["properties"]["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14)\.[0-9]+$"
    sch["properties"]["presentation"] = {"$ref": "#/$defs/presentation"}
    required = list(sch.get("required", []))
    if "presentation" not in required:
        required.append("presentation")
    sch["required"] = required
    # provenance gains additive phase16_19 pointer while preserving every v0.13 key
    prov = sch["$defs"]["provenance"]
    prov.setdefault("properties", {})["phase16_19_evidence_index"] = {
        "type": ["object", "string"]
    }
    sch["$defs"]["presentation"] = _presentation_def()
    instr = sch["$defs"]["instruction"]["oneOf"]
    if {"$ref": "#/$defs/instr_ppu_patch_queue_tick"} not in instr:
        instr.append({"$ref": "#/$defs/instr_ppu_patch_queue_tick"})
    sch["$defs"]["instr_ppu_patch_queue_tick"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["op", "queue_count_var", "consumed_count_var"],
        "properties": {
            "op": {"const": "ppu_patch_queue_tick"},
            "queue_count_var": {"type": "string"},
            "consumed_count_var": {"type": "string"},
            "emit_event": {"type": "string"},
            "patch_event": {"type": "string"},
        },
    }
    return sch


def main() -> int:
    sch = build_schema()
    text = json.dumps(sch, indent=2, ensure_ascii=False) + "\n"
    OUT_SCHEMA.write_text(text, encoding="utf-8")
    PKG_SCHEMA.parent.mkdir(parents=True, exist_ok=True)
    PKG_SCHEMA.write_text(text, encoding="utf-8")
    print(f"wrote {OUT_SCHEMA.relative_to(REPO_ROOT)} ({OUT_SCHEMA.stat().st_size} bytes)")
    print(f"wrote {PKG_SCHEMA.relative_to(REPO_ROOT)} ({PKG_SCHEMA.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
