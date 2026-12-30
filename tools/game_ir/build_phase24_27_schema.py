"""Build the additive Game IR v0.16.0 JSON Schema from the immutable v0.15.0 schema.

Additions are additive; historical v0.13/v0.14/v0.15 schemas remain byte-identical:
  * ir_version pattern accepts 0.16.x
  * presentation schema game-ir-presentation/0.16.0 (same multi-room model extended to
    Rooms 0x11/0x2D/0x2E/0x2F)
  * new declarative sprite source kinds for the new T02/room-script handlers
  * top-level world_graph object (Phase 24-27 complete world graph)
  * provenance.phase24_27_evidence_index pointer
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir-0.15.schema.json"
OUT_SCHEMA = REPO_ROOT / "src/game_ir/schema/game-ir-0.16.schema.json"
PKG_SCHEMA = REPO_ROOT / "output/semantic-model-v2/phase-24-27/schema/game-ir-0.16.schema.json"
V16_ID = "https://rom-inspector.local/schemas/game-ir/0.16.0/game-ir.schema.json"


def _new_variants() -> list[dict]:
    common = {
        "id": {"type": "string"},
        "kind": {"type": "string"},
        "pattern_table": {"enum": [0, 1]},
        "palette_ref": {"type": "string"},
        "scene_ref": {"type": "string"},
        "scroll_left_var": {"type": "string"},
        "scroll_left_hi_var": {"type": "string"},
        "note": {"type": "string"},
    }
    variants = []
    for kind in ("t02_oscillating_bonus_group", "t02_visited_bonus_group", "script_stream_draw"):
        props = copy.deepcopy(common)
        props["kind"] = {"const": kind}
        variants.append({
            "type": "object", "additionalProperties": False,
            "required": ["id", "kind", "pattern_table", "palette_ref", "scene_ref",
                         "scroll_left_var", "scroll_left_hi_var"],
            "properties": props,
        })
    for kind in ("t02_wandering_hazard_group", "t02_horizontal_moving_group"):
        props = copy.deepcopy(common)
        props["kind"] = {"const": kind}
        props["handler_id"] = {"type": "string"}
        variants.append({
            "type": "object", "additionalProperties": False,
            "required": ["id", "kind", "handler_id", "pattern_table", "palette_ref", "scene_ref",
                         "scroll_left_var", "scroll_left_hi_var"],
            "properties": props,
        })
    return variants


def main() -> int:
    base = json.loads(SRC_SCHEMA.read_text(encoding="utf-8"))
    schema = copy.deepcopy(base)
    schema["$id"] = V16_ID
    schema["title"] = "Game IR v0.16.0 (additive complete world graph + extended multi-room presentation)"
    schema["description"] = (
        "Additive Game IR schema: accepts every v0.15 document shape plus the v0.16 complete "
        "world graph (all 50 ordinary rooms + special entries) and the extended multi-room "
        "presentation model (game-ir-presentation/0.16.0, Rooms 0x00/0x0D/0x0E/0x0F/0x11/0x2D/0x2E/0x2F)."
    )
    props = schema["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16)\.[0-9]+$"
    # presentation schema const
    pdef = schema["$defs"]["presentation"]
    pdef["properties"]["schema"]["const"] = "game-ir-presentation/0.16.0"
    # room config extension: dynamic CHR-RAM animation (decor tiles)
    rdef = pdef["properties"]["rooms"]["additionalProperties"]
    if isinstance(rdef, dict) and isinstance(rdef.get("properties"), dict):
        rdef["properties"]["chr_animation"] = {"type": "object"}
    pdef["properties"]["t13_inventory_chr"] = {"type": "object"}
    # new sprite source variants
    oneof = schema["$defs"]["sprite_source"]["oneOf"]
    existing = {o.get("properties", {}).get("kind", {}).get("const") for o in oneof}
    for var in _new_variants():
        if var["properties"]["kind"]["const"] not in existing:
            oneof.append(var)
    # allow additive note on every sprite source variant (Phase 24-27 provenance notes)
    for o in oneof:
        pr = o.get("properties")
        if isinstance(pr, dict) and "note" not in pr:
            pr["note"] = {"type": "string"}
        if isinstance(pr, dict) and pr.get("kind", {}).get("const") == "hidden_secret_sprite":
            if isinstance(pr.get("secret_flags"), dict):
                pr["secret_flags"]["maxItems"] = 32
    # v0.16 bonus-entity draw metadata events (per-entity RNG attr state at draw time)
    rsc = schema["$defs"]["instr_room_scripts_tick"]["properties"]
    for key in ("b129_bonus_group", "b252_bonus_group"):
        node = rsc.get(key)
        if isinstance(node, dict) and isinstance(node.get("properties"), dict):
            node["properties"]["draw_event"] = {"type": "string"}
    # scene_load_ready inventory CHR record snapshot vars (v0.16 additive event payload)
    slr = schema["$defs"]["instr_scene_load_ready"]["properties"]
    slr["inventory_chr_vars"] = {"type": "array", "items": {"type": "string"}}
    slr["note"] = {"type": "string"}
    # world_graph top-level object
    props["world_graph"] = {
        "type": "object",
        "required": ["schema", "rooms", "special_entries", "transitions",
                     "reachability_analysis", "counts"],
        "properties": {
            "schema": {"const": "rom-inspector-phase24-27-world-graph/1"},
            "rom_sha256": {"type": "string"},
            "rooms": {"type": "array", "items": {"type": "object"}},
            "special_entries": {"type": "object"},
            "transitions": {"type": "array", "items": {"type": "object"}},
            "item_use_gates": {"type": "array", "items": {"type": "object"}},
            "reachability_analysis": {"type": "object"},
            "counts": {"type": "object"},
        },
        "additionalProperties": True,
    }
    if "world_graph" not in schema["required"]:
        schema["required"].append("world_graph")
    # provenance pointer
    schema["$defs"]["provenance"]["properties"]["phase24_27_evidence_index"] = {"type": "string"}
    txt = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    OUT_SCHEMA.write_text(txt, encoding="utf-8")
    PKG_SCHEMA.parent.mkdir(parents=True, exist_ok=True)
    PKG_SCHEMA.write_text(txt, encoding="utf-8")
    print(json.dumps({
        "schema_out": str(OUT_SCHEMA.relative_to(REPO_ROOT)).replace("\\", "/"),
        "bytes": len(txt),
        "schema_id": V16_ID,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
