"""Build the Phase 14 extracted game package from the final Game IR and extracted assets.

Deterministic, ROM-independent output: reads only the declarative Game IR directory
(output/semantic-model-v2/phase-14/vertical_slice) and Phase 13 static extracted JSON
(no ROM bytes are read here; CHR/tilemap/audio bytes already extracted are copied verbatim).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"
IR_DIR = P14 / "vertical_slice"
P13S = REPO_ROOT / "output/semantic-model-v2/phase-13-static"
OUT = P14 / "game_package"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def build() -> dict:
    ir = json.loads((IR_DIR / "game_ir.json").read_text(encoding="utf-8"))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    res = ir["resources"]
    tables = {t["id"]: t for t in res["tables"]}
    table_vals = {t["id"]: json.loads((IR_DIR / t["path"]).read_text(encoding="utf-8")) for t in res["tables"]}

    files_written: list[tuple[str, str]] = []  # (category, relpath)

    # ------------------------------------------------------------ world
    rooms = []
    nodes = []
    edges = []
    exits_out = []
    streams_out = {}
    for sc in ir["scenes"]:
        rid = sc.get("room_id")
        nodes.append({"scene_id": sc["id"], "room_id": rid, "name": sc.get("name"),
                      "width_tiles": sc.get("width_tiles"), "height_tiles": sc.get("height_tiles"),
                      "background_tilemap_ref": sc.get("background_tilemap_ref"),
                      "collision_map_ref": sc.get("collision_map_ref")})
        exits = []
        el = sc.get("exit_lists") or {}
        for side in ("top", "bottom"):
            spec = el.get(side)
            if not spec:
                continue
            for idx, rec in enumerate(spec.get("records", [])):
                r = dict(rec)
                exits.append({"side": side, "index": idx, **r})
                if rec.get("modeled"):
                    edges.append({
                        "edge_id": f"{sc['id']}:{side}:{idx}", "kind": "exit_list", "from_scene": sc["id"],
                        "from_room": rid, "side": side, "threshold": rec.get("threshold"),
                        "record_cpu": rec.get("record_cpu"), "target_room": rec.get("target_room"),
                        "target_scene": rec.get("target_scene"), "load_ticks": rec.get("load_ticks"),
                        "audio_pause_step": rec.get("audio_pause_step"),
                        "resume_nmi_skip_world_x_lt": rec.get("resume_nmi_skip_world_x_lt"),
                    })
        exits_out.append({"scene_id": sc["id"], "room_id": rid, "exit_lists": exits})
        for tr in sc.get("scene_transitions", []):
            edges.append({
                "edge_id": f"{sc['id']}:transition:{tr['id']}", "kind": "scripted_scene_transition",
                "from_scene": sc["id"], "from_room": rid, "transition_id": tr["id"],
                "trigger_x": tr.get("trigger_x"), "trigger_y": tr.get("trigger_y"),
                "target_room": tr.get("target_room"), "target_scene": tr.get("target_scene"),
                "spawn_world_x": tr.get("spawn_world_x"), "spawn_screen_y": tr.get("spawn_screen_y"),
                "sfx_id": tr.get("sfx_id"), "visited_flag_index": tr.get("visited_flag_index"),
            })
        stream = sc.get("room_script_stream") or {}
        streams_out[sc["id"]] = {
            "scene_id": sc["id"], "room_id": rid,
            "entries": stream.get("entries", []),
            "entry_count": len(stream.get("entries", [])),
        }
        rooms.append({
            "scene_id": sc["id"], "room_id": rid, "name": sc.get("name"),
            "width_tiles": sc.get("width_tiles"), "height_tiles": sc.get("height_tiles"),
            "background_tilemap_ref": sc.get("background_tilemap_ref"),
            "collision_map_ref": sc.get("collision_map_ref"),
            "sprite_palette_ref": sc.get("sprite_palette_ref"),
            "load": {k: v for k, v in (sc.get("load") or {}).items() if k not in ("t02_init_handlers",)},
            "t02_init_handler_count": len((sc.get("load") or {}).get("t02_init_handlers", [])),
            "exit_list_counts": {side: len((el.get(side) or {}).get("records", [])) for side in ("top", "bottom")},
            "scene_transition_count": len(sc.get("scene_transitions", [])),
            "world_object_count": len(sc.get("world_objects", [])),
            "item_use_rule_count": len(sc.get("item_use_rules", [])),
            "script_handlers": [{"id": h["id"], "kind": h["kind"]} for h in sc.get("script_handlers", [])],
            "room_script_entry_count": len(stream.get("entries", [])),
            "room_script_kinds": sorted({e["kind"] for e in stream.get("entries", [])}),
            "out_of_scope": sc.get("out_of_scope"),
        })
        # full scene record per room (actual extracted data incl. behaviors metadata)
        write_json(OUT / "world" / "scenes" / f"{sc['id']}.json", sc)
        files_written.append(("world", f"world/scenes/{sc['id']}.json"))
    # item-handler door/room edges from decoded handler descriptors
    for h in res.get("item_use_handlers", []):
        if h.get("kind") in ("door_transition_handler", "hitbox_room_action", "scripted_room_gate",
                             "slot_scan_handler", "room_animation_effect", "lift_table_handler",
                             "flag_room_action", "sliding_tile_effect", "world_x_flag_handler",
                             "cymbals_handler"):
            rec = h.get("required_room", h.get("required_rooms"))
            if rec is not None:
                edges.append({
                    "edge_id": f"itemhandler:{h['handler_index']:02d}", "kind": "item_handler_room_action",
                    "handler_index": h["handler_index"], "handler_kind": h["kind"],
                    "required_room": rec, "item_records": h.get("item_records", []),
                    "execution": h.get("execution"),
                })
    write_json(OUT / "world" / "rooms.json", {"schema": "phase14-package-rooms/1", "room_count": len(rooms), "rooms": rooms})
    write_json(OUT / "world" / "exits.json", {"schema": "phase14-package-exits/1", "scenes": exits_out})
    write_json(OUT / "world" / "room_scripts.json", {"schema": "phase14-package-room-scripts/1", "streams": streams_out})
    write_json(OUT / "world" / "world_graph.json", {"schema": "phase14-package-world-graph/1",
                                                    "nodes": nodes, "edges": edges,
                                                    "node_count": len(nodes), "edge_count": len(edges)})
    files_written += [("world", "world/rooms.json"), ("world", "world/exits.json"),
                      ("world", "world/room_scripts.json"), ("world", "world/world_graph.json")]

    # ------------------------------------------------------------ graphics
    graphics_index = {"chr": [], "tilemaps": [], "palettes": [], "sprite_tables": [], "animations": [],
                      "decor": [], "metasprites": []}
    for r in res["files"]:
        src = IR_DIR / r["path"]
        dst = OUT / "graphics" / "chr" / Path(r["path"]).name
        copy_file(src, dst)
        graphics_index["chr"].append({"id": r["id"], "path": f"graphics/chr/{dst.name}", "format": r.get("format"),
                                      "byte_length": dst.stat().st_size, "sha256": sha256_file(dst),
                                      "ir_sha256": r.get("sha256"), "evidence": r.get("evidence", [])})
        files_written.append(("graphics", f"graphics/chr/{dst.name}"))
    for r in res["tilemaps"]:
        tdir = OUT / "graphics" / "tilemaps" / r["id"]
        meta = dict(r)
        for key in ("tiles_path", "attributes_path", "collision_path"):
            if r.get(key):
                src = IR_DIR / r[key]
                name = Path(r[key]).name
                copy_file(src, tdir / name)
                meta[key.replace("_path", "_package_path")] = f"graphics/tilemaps/{r['id']}/{name}"
                files_written.append(("graphics", f"graphics/tilemaps/{r['id']}/{name}"))
        write_json(tdir / "meta.json", meta)
        files_written.append(("graphics", f"graphics/tilemaps/{r['id']}/meta.json"))
        graphics_index["tilemaps"].append({"id": r["id"], "kind": r.get("kind"),
                                           "width_tiles": r.get("width_tiles"), "height_tiles": r.get("height_tiles"),
                                           "tileset_ref": r.get("tileset_ref"), "palette_ref": r.get("palette_ref"),
                                           "pattern_table": r.get("pattern_table"),
                                           "collision_rule": r.get("collision_rule"),
                                           "collision_formula": r.get("collision_formula"),
                                           "meta_path": f"graphics/tilemaps/{r['id']}/meta.json"})
    for r in res["palettes"]:
        doc = json.loads((IR_DIR / r["path"]).read_text(encoding="utf-8"))
        graphics_index["palettes"].append({"id": r["id"], "role": r.get("role"), "format": r.get("format"),
                                           "colors": doc.get("colors"), "data": doc, "evidence": r.get("evidence", [])})
    write_json(OUT / "graphics" / "palettes.json", {"schema": "phase14-package-palettes/1",
                                                    "palette_count": len(graphics_index["palettes"]),
                                                    "palettes": graphics_index["palettes"]})
    files_written.append(("graphics", "graphics/palettes.json"))
    for r in res["sprite_tables"]:
        src = IR_DIR / r["path"]
        dst = OUT / "graphics" / "sprites" / src.name
        copy_file(src, dst)
        graphics_index["sprite_tables"].append({"id": r["id"], "format": r.get("format"),
                                                "path": f"graphics/sprites/{dst.name}", "sha256": sha256_file(dst),
                                                "evidence": r.get("evidence", [])})
        files_written.append(("graphics", f"graphics/sprites/{dst.name}"))
    for r in res["animations"]:
        src = IR_DIR / r["path"]
        dst = OUT / "graphics" / "sprites" / src.name
        copy_file(src, dst)
        graphics_index["animations"].append({"id": r["id"], "format": r.get("format"),
                                             "step_interval": r.get("step_interval"),
                                             "path": f"graphics/sprites/{dst.name}", "sha256": sha256_file(dst),
                                             "evidence": r.get("evidence", [])})
        files_written.append(("graphics", f"graphics/sprites/{dst.name}"))
    for r in res["decor"]:
        src = IR_DIR / r["path"]
        dst = OUT / "graphics" / "decor" / src.name
        copy_file(src, dst)
        graphics_index["decor"].append({"id": r["id"], "path": f"graphics/decor/{dst.name}",
                                        "sha256": sha256_file(dst), "evidence": r.get("evidence", [])})
        files_written.append(("graphics", f"graphics/decor/{dst.name}"))
    for r in res.get("metasprite_descriptors", []):
        src = IR_DIR / r["path"]
        dst = OUT / "graphics" / "metasprites" / src.name
        copy_file(src, dst)
        doc = json.loads(src.read_text(encoding="utf-8"))
        graphics_index["metasprites"].append({
            "id": r["id"], "format": r.get("format"), "table_cpu": r.get("table_cpu"),
            "descriptor_count": r.get("descriptor_count"), "sub_descriptor_count": sum(
                len(d.get("sub_descriptors", [])) for d in doc.get("descriptors", []) if isinstance(d, dict)),
            "expanded_sprite_count": len(doc.get("sprites", [])) if isinstance(doc.get("sprites"), list) else None,
            "path": f"graphics/metasprites/{dst.name}", "byte_length": dst.stat().st_size,
            "sha256": sha256_file(dst), "evidence": r.get("evidence", []), "notes": r.get("notes"),
        })
        files_written.append(("graphics", f"graphics/metasprites/{dst.name}"))
    write_json(OUT / "graphics" / "graphics_index.json", {"schema": "phase14-package-graphics-index/1",
                                                          "counts": {k: len(v) for k, v in graphics_index.items()},
                                                          **graphics_index})
    files_written.append(("graphics", "graphics/graphics_index.json"))

    # ------------------------------------------------------------ scripts + tables
    for t in res["tables"]:
        src = IR_DIR / t["path"]
        dst = OUT / "scripts" / "tables" / f"{t['id'].replace('.', '_')}.json"
        copy_file(src, dst)
        files_written.append(("scripts", f"scripts/tables/{dst.name}"))
    write_json(OUT / "scripts" / "tick.json", {"schema": "phase14-package-behavior-tick/1",
                                               "steps": ir["behaviors"]["tick"]})
    write_json(OUT / "scripts" / "procedures.json", {"schema": "phase14-package-procedures/1",
                                                     "procedure_count": len(ir["behaviors"]["procedures"]),
                                                     "procedures": ir["behaviors"]["procedures"]})
    write_json(OUT / "scripts" / "script_index.json", {
        "schema": "phase14-package-script-index/1",
        "tick_step_count": len(ir["behaviors"]["tick"]),
        "procedures": sorted(ir["behaviors"]["procedures"].keys()),
        "tables": [{"id": t["id"], "path": f"scripts/tables/{t['id'].replace('.', '_')}.json",
                    "format": t.get("format"), "element_type": t.get("element_type"),
                    "length": t.get("length"), "evidence": t.get("evidence", [])} for t in res["tables"]],
    })
    files_written += [("scripts", "scripts/tick.json"), ("scripts", "scripts/procedures.json"),
                      ("scripts", "scripts/script_index.json")]

    # ------------------------------------------------------------ objects
    world_objects = []
    handlers = []
    for sc in ir["scenes"]:
        for o in sc.get("world_objects", []):
            world_objects.append({"scene_id": sc["id"], "room_id": sc.get("room_id"), **o})
        for h in sc.get("script_handlers", []):
            handlers.append({"scene_id": sc["id"], "room_id": sc.get("room_id"), **h})
    t13_raw = table_vals["table.t13_records"]
    handler_map_doc = json.loads((IR_DIR / res["item_use_handler_table"][0]["path"]).read_text(encoding="utf-8"))
    record_handler_map = handler_map_doc["record_handler_map"]
    t13_decoded = []
    try:
        dec = json.loads((P13S / "objects" / "t13_all_records.json").read_text(encoding="utf-8"))
        dec_by_idx = {r["record_index"]: r for r in dec}
    except Exception:
        dec_by_idx = {}
    for i in range(64):
        base = i * 10
        raw = t13_raw["values"][base:base + 10]
        t13_decoded.append({"record_index": i, "raw_bytes": raw,
                            "record_handler_map": record_handler_map[i],
                            **{k: v for k, v in dec_by_idx.get(i, {}).items() if k != "record_index"}})
    write_json(OUT / "objects" / "world_objects.json", {"schema": "phase14-package-world-objects/1",
                                                         "object_count": len(world_objects),
                                                         "objects": world_objects})
    write_json(OUT / "objects" / "script_handlers.json", {"schema": "phase14-package-script-handlers/1",
                                                          "handler_count": len(handlers), "handlers": handlers})
    write_json(OUT / "objects" / "t13_records.json", {
        "schema": "phase14-package-t13-records/1", "record_count": 64, "record_stride": 10,
        "source_table": "table.t13_records", "table_metadata": {k: v for k, v in t13_raw.items() if k != "values"},
        "records": t13_decoded,
    })
    t02_state_vars = [v for v in ir["state"]["variables"] if v["id"].startswith("t02.state_")]
    handlers_out = [{"id": "T02.state_cells", "kind": "canonical_t02_state",
                     "variables": t02_state_vars}]
    write_json(OUT / "objects" / "t02_state.json", {"schema": "phase14-package-t02-state/1",
                                                    "state_cells": t02_state_vars,
                                                    "per_room_init_handlers": {
                                                        sc["id"]: (sc.get("load") or {}).get("t02_init_handlers", [])
                                                        for sc in ir["scenes"]}})
    files_written += [("objects", "objects/world_objects.json"), ("objects", "objects/script_handlers.json"),
                      ("objects", "objects/t13_records.json"), ("objects", "objects/t02_state.json")]

    # ------------------------------------------------------------ items
    copy_file(IR_DIR / "assets" / "items" / "t13_handler_map.json", OUT / "items" / "handler_table.json")
    write_json(OUT / "items" / "item_handlers.json", {
        "schema": "phase14-package-item-handlers/1",
        "handler_count": len(res.get("item_use_handlers", [])),
        "classification_counts": {
            "decoded": sum(1 for h in res.get("item_use_handlers", []) if h.get("classification") == "decoded"),
            "stub": sum(1 for h in res.get("item_use_handlers", []) if h.get("classification") == "stub"),
            "unused": sum(1 for h in res.get("item_use_handlers", []) if h.get("classification") == "unused"),
        },
        "handlers": res.get("item_use_handlers", []),
    })
    write_json(OUT / "items" / "item_use_rules.json", {
        "schema": "phase14-package-item-use-rules/1",
        "rules": [{"scene_id": sc["id"], "room_id": sc.get("room_id"), **r}
                  for sc in ir["scenes"] for r in sc.get("item_use_rules", [])],
    })
    write_json(OUT / "items" / "item_records.json", {
        "schema": "phase14-package-item-records/1",
        "record_count": 64,
        "handler_table_ref": "items/handler_table.json",
        "records": t13_decoded,
    })
    files_written += [("items", "items/handler_table.json"), ("items", "items/item_handlers.json"),
                      ("items", "items/item_use_rules.json"), ("items", "items/item_records.json")]

    # ------------------------------------------------------------ physics
    def tvals(tid: str):
        return table_vals[tid]["values"]

    phys = {
        "schema": "phase14-package-physics/1",
        "collision": {
            "tile_group_table": {"id": "table.collision_group_c200", "values": tvals("table.collision_group_c200")},
            "collision_mask_table": {"id": "table.collision_mask_e03b", "values": tvals("table.collision_mask_e03b")},
            "formula": "aux[tile >> 3] & (0x80 >> (tile & 7))",
            "room_aux_tables": {},
            "tilemap_collision_provenance": [
                {"id": tm["id"], "collision_rule": tm.get("collision_rule"),
                 "collision_formula": tm.get("collision_formula"), "aux_table_ref": tm.get("aux_table_ref"),
                 "tile_group_table_ref": tm.get("tile_group_table_ref"),
                 "collision_mask_table_ref": tm.get("collision_mask_table_ref")}
                for tm in res["tilemaps"] if tm.get("collision_rule")
            ],
        },
        "rng": {
            "algorithm": "3-byte LFSR at $0A-$0C, routine $FC9E; result = $0B ^ $0C (A register)",
            "state_vars": [v for v in ir["state"]["variables"] if v["id"] in ("rng.a", "rng.b", "rng.c")],
            "engine_reference": "game_ir.runtime.engine.Engine._rng_step / instruction rng_step",
            "evidence": ["fixed:$FC9E-$FCD5"],
        },
        "movement": {
            "move_speed_table": {"id": "table.move_speed", "values": tvals("table.move_speed")},
            "player_variables": [v for v in ir["state"]["variables"]
                                 if v["id"].startswith(("player.", "accel", "fall.", "dir.", "jump."))],
        },
        "camera": {
            "scroll_variables": [v for v in ir["state"]["variables"]
                                 if v["id"].startswith(("scroll.", "camera."))],
            "load_camera_configs": {sc["id"]: {k: (sc.get("load") or {}).get(k) for k in (
                "stream_columns", "adjust_iterations", "ring_init", "column_fine_mask",
                "left_boundary_fine_mask", "left_limit_map_col", "width_blocks")} for sc in ir["scenes"]},
            "camera_op": "camera_sync ($865F-$8694)",
        },
    }
    for sc in ir["scenes"]:
        tag = sc["id"].replace("room_", "room")
        aux_id = f"table.{tag}_aux"
        if aux_id in table_vals:
            phys["collision"]["room_aux_tables"][aux_id] = {"scene_id": sc["id"], "room_id": sc.get("room_id"),
                                                            "values": tvals(aux_id)}
    write_json(OUT / "physics" / "collision.json", {"schema": "phase14-package-collision/1", **phys["collision"]})
    write_json(OUT / "physics" / "rng.json", {"schema": "phase14-package-rng/1", **phys["rng"]})
    write_json(OUT / "physics" / "movement.json", {"schema": "phase14-package-movement/1", **phys["movement"]})
    write_json(OUT / "physics" / "camera.json", {"schema": "phase14-package-camera/1", **phys["camera"]})
    files_written += [("physics", f"physics/{n}.json") for n in ("collision", "rng", "movement", "camera")]

    # ------------------------------------------------------------ audio
    audio_index = []
    for r in res["audio"]:
        src = IR_DIR / r["path"]
        dst = OUT / "audio" / "assets" / src.name
        copy_file(src, dst)
        doc = json.loads(src.read_text(encoding="utf-8"))
        audio_index.append({"id": r["id"], "kind": r.get("kind"), "format": r.get("format"),
                            "path": f"audio/assets/{dst.name}", "sha256": sha256_file(dst),
                            "byte_length": dst.stat().st_size, "evidence": r.get("evidence", []),
                            "descriptor_keys": sorted(doc.keys()) if isinstance(doc, dict) else None})
        files_written.append(("audio", f"audio/assets/{dst.name}"))
    write_json(OUT / "audio" / "audio_index.json", {
        "schema": "phase14-package-audio-index/1",
        "sound_resources": audio_index,
        "initial_music_event": ir["audio"].get("initial_music_event"),
        "sfx_events": ir["audio"].get("sfx_events"),
        "waveform_status": ir["audio"].get("waveform_status"),
        "driver": ir["audio"].get("driver"),
    })
    files_written.append(("audio", "audio/audio_index.json"))

    # ------------------------------------------------------------ metadata
    resource_index = []
    for cat, lst in (("graphics.chr", graphics_index["chr"]), ("graphics.tilemaps", graphics_index["tilemaps"]),
                     ("graphics.palettes", graphics_index["palettes"]),
                     ("graphics.sprite_tables", graphics_index["sprite_tables"]),
                     ("graphics.animations", graphics_index["animations"]), ("graphics.decor", graphics_index["decor"]),
                     ("graphics.metasprites", graphics_index["metasprites"]), ("audio", audio_index)):
        for item in lst:
            resource_index.append({"category": cat, **{k: item.get(k) for k in (
                "id", "kind", "role", "path", "format", "sha256", "byte_length", "length", "width_tiles",
                "height_tiles", "descriptor_count", "evidence") if item.get(k) is not None}})
    for t in res["tables"]:
        resource_index.append({"category": "table", "id": t["id"], "format": t.get("format"),
                               "length": t.get("length"), "path": f"scripts/tables/{t['id'].replace('.', '_')}.json",
                               "sha256": sha256_file(OUT / "scripts" / "tables" / f"{t['id'].replace('.', '_')}.json"),
                               "evidence": t.get("evidence", [])})
    for h in res.get("item_use_handlers", []):
        resource_index.append({"category": "item_handler", "id": h["id"], "kind": h["kind"],
                               "handler_cpu": h.get("handler_cpu"), "classification": h.get("classification"),
                               "path": "items/item_handlers.json"})
    write_json(OUT / "metadata" / "resource_index.json", {"schema": "phase14-package-resource-index/1",
                                                          "resource_count": len(resource_index),
                                                          "resources": resource_index})
    # world index (compact cross-reference)
    write_json(OUT / "metadata" / "world_index.json", {
        "schema": "phase14-package-world-index/1",
        "scenes": [{"scene_id": r["scene_id"], "room_id": r["room_id"], "name": r["name"],
                    "scene_path": f"world/scenes/{r['scene_id']}.json",
                    "width_tiles": r["width_tiles"], "height_tiles": r["height_tiles"]} for r in rooms],
        "world_graph_path": "world/world_graph.json",
        "rooms_path": "world/rooms.json",
        "exits_path": "world/exits.json",
        "room_scripts_path": "world/room_scripts.json",
    })
    write_json(OUT / "metadata" / "provenance.json", {
        "schema": "phase14-package-provenance/1",
        "source_ir_version": ir["ir_version"],
        "source_ir_sha256": sha256_file(IR_DIR / "game_ir.json"),
        "rom_sha256": ir["provenance"].get("source_rom_sha256"),
        "ir_provenance": ir["provenance"],
        "package_builder": "tools/game_ir/build_phase14_package.py",
        "input_directories": ["output/semantic-model-v2/phase-14/vertical_slice",
                              "output/semantic-model-v2/phase-13-static/objects/t13_all_records.json"],
        "note": "Package data is extracted from the declarative Game IR and extracted assets only; no ROM/emulator is needed to read it.",
    })
    write_json(OUT / "metadata" / "unresolved_registry.json", {
        "schema": "phase14-package-unresolved-registry/1",
        "unresolved_count": len(ir.get("unresolved", [])),
        "by_classification": {c: sum(1 for u in ir.get("unresolved", []) if u.get("classification") == c)
                              for c in sorted({u.get("classification") for u in ir.get("unresolved", [])})},
        "items": ir.get("unresolved", []),
    })
    ext_phase14 = ir.get("extensions", {}).get("phase14", {})
    write_json(OUT / "metadata" / "completeness.json", {
        "schema": "phase14-package-completeness/1",
        "scenes": len(ir["scenes"]),
        "room_ids": sorted(sc.get("room_id") for sc in ir["scenes"] if sc.get("room_id") is not None),
        "variables": len(ir["state"]["variables"]),
        "tables": len(res["tables"]),
        "graphics": {"chr_files": len(graphics_index["chr"]), "tilemaps": len(graphics_index["tilemaps"]),
                     "palettes": len(graphics_index["palettes"]),
                     "sprite_tables": len(graphics_index["sprite_tables"]),
                     "animations": len(graphics_index["animations"]),
                     "metasprite_descriptors": sum(m.get("descriptor_count") or 0 for m in graphics_index["metasprites"])},
        "objects": {"world_objects": len(world_objects), "script_handlers": len(handlers),
                    "t13_records": 64},
        "items": {"item_handlers": len(res.get("item_use_handlers", [])),
                  "item_use_rules": sum(len(sc.get("item_use_rules", [])) for sc in ir["scenes"]),
                  "t13_records": 64},
        "audio": {"resources": len(audio_index),
                  "has_driver_model": isinstance(ir["audio"].get("driver"), dict)},
        "procedures": len(ir["behaviors"]["procedures"]),
        "reset_profiles": [p["profile_kind"] for p in ir.get("reset_profiles", [])],
        "unresolved_items": len(ir.get("unresolved", [])),
        "phase14_extension_keys": sorted(ext_phase14.keys()),
        "runtime_verification_summary_ref": "metadata/provenance.json#ir_provenance.runtime_verification_summary",
    })
    for name in ("resource_index.json", "world_index.json", "provenance.json", "unresolved_registry.json",
                 "completeness.json"):
        files_written.append(("metadata", f"metadata/{name}"))

    # docs
    docs = {
        "docs/PACKAGE_FORMAT.md": """# Phase 14 Extracted Game Package — Format

Top-level directories:

- `world/` — room catalog (`rooms.json`), full scene descriptors (`scenes/<scene>.json`), exit records (`exits.json`),
  auxiliary room script streams (`room_scripts.json`) and the world graph (`world_graph.json`).
- `graphics/` — CHR binaries (`chr/*.bin`), tilemaps (`tilemaps/<id>/` with tiles/attributes/collision bytes and `meta.json`),
  palettes (`palettes.json`), player sprite tables/animations (`sprites/`), decoration tables (`decor/`),
  metasprite descriptors (`metasprites/metasprite_descriptors.json`) and `graphics_index.json`.
- `objects/` — world objects, per-room script handlers, decoded T13 records (`t13_records.json`) and T02 state cells.
- `items/` — T13 handler record map (`handler_table.json`), 32 item-handler descriptors (`item_handlers.json`),
  per-room item-use rules (`item_use_rules.json`) and decoded item records (`item_records.json`).
- `scripts/` — declarative tick program (`tick.json`), procedures (`procedures.json`), lookup table payloads
  (`tables/*.json`) and `script_index.json`.
- `physics/` — collision tables/formula (`collision.json`), RNG definition (`rng.json`), movement/animation
  data (`movement.json`) and camera parameters (`camera.json`).
- `audio/` — sound/music descriptor files (`assets/*.json`) and `audio_index.json` with the APU driver model.
- `metadata/` — resource index, world index, provenance, unresolved registry, completeness summary and the
  package manifest (`package_manifest.json`, written last; self-hash excluded).

All JSON documents carry a `schema` string of the form `phase14-package-*/1`; `metadata/package_schema.json` is a JSON Schema (Draft 2020-12) for `metadata/package_manifest.json`. Binary payloads are copied
byte-identically from the extracted Game IR assets. `metadata/package_manifest.json` lists every package file
with its SHA-256 and size.
""",
        "docs/RESOURCE_FORMATS.md": """# Resource Formats

- **CHR (`graphics/chr/*.bin`)**: 8192-byte NES pattern-table CHR payloads, 2 bits per pixel planar tiles
  (16 bytes per tile), as referenced by Game IR `resources.files` (`chr_room*`).
- **Tilemaps (`graphics/tilemaps/<id>/`)**: a raw tile-index byte per cell (`*_tiles.bin`, row-major, length =
  width_tiles * height_tiles), optional attribute byte per cell (`*_attributes.bin`) and optional collision
  aux mask byte per cell; tile semantics are defined by `meta.json` (`tileset_ref`, `palette_ref`,
  `pattern_table`, collision metadata).
- **Palettes (`graphics/palettes.json`)**: Game IR palette records with 16-entry NES color index arrays and
  presentation RGB mapping.
- **Metasprite descriptors (`graphics/metasprites/metasprite_descriptors.json`)**: format
  `game_ir_metasprite_descriptors_v1`, 121 descriptors for ROM table `$E383`; each descriptor expands to
  sub-descriptors and OAM sprite entries (x/y offsets, tile, attributes, flips) as emitted by `$D63F-$D7BE`.
- **Player sprites/animations (`graphics/sprites/`)**: expanded metasprite frames for the player and
  per-state animation script byte arrays.
- **Tables (`scripts/tables/*.json`)**: each table file contains `table_id`, `values` (byte array),
  `source`, `complement`/`fields` metadata where present. Table IDs are canonical Game IR resource ids.
- **Audio (`audio/assets/*.json`)**: extracted sound/music descriptors (note streams, instruments, channel
  programs) plus `audio_index.json` containing the bank-8 APU driver state model and tables.
- **Item handlers (`items/item_handlers.json`)**: 32 descriptors (`handler_index` 0..31) corresponding to the
  ROM jump table `$8C3D`; kinds: `noop_stub`, `door_transition_handler`, `room_animation_effect`,
  `lift_table_handler`, `dispatch_guard_stub`, `scripted_room_gate`, `hitbox_room_action`,
  `sliding_tile_effect`, `world_x_flag_handler`, `slot_scan_handler`, `flag_room_action`, `cymbals_handler`.
- **T13 records (`objects/t13_records.json`, `items/item_records.json`)**: 64 records × 10 raw bytes
  (`raw_bytes`) plus decoded fields (room, world_x, screen_y, special_flag_index, handler_index) and the
  record→handler map (`record_handler_map`).
""",
        "docs/PROVENANCE.md": """# Provenance

Every extracted component originates from the ROM (SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`)
via the Phase 13 static extractions and the Phase 14 Game IR v0.13.0 build. The package is derived
deterministically from `output/semantic-model-v2/phase-14/vertical_slice` by
`tools/game_ir/build_phase14_package.py`; reading or running the package requires no ROM or emulator.

`metadata/provenance.json` embeds the Game IR provenance object (evidence index, reconstruction method,
capture policy, resource manifest, world graph, Phase 11/12/13/13-static/14 evidence references, runtime
verification summary and reset profile references) together with the source IR hash. Per-resource evidence
lists remain on every entry in `graphics_index.json`, `audio_index.json`, `scripts/script_index.json` and
`metadata/resource_index.json`. `metadata/unresolved_registry.json` reproduces the full Game IR unresolved
list with classifications and impacts.
""",
        "docs/COMPLETENESS.md": """# Completeness

`metadata/completeness.json` records machine-readable counts: 8 scenes (rooms 0x00, 0x0D, 0x0E, 0x0F, 0x11,
0x2D, 0x2E, 0x2F), 799 state variables, 71 lookup tables, 8 CHR files, 9 tilemaps, 17 palettes, 1 player
sprite table/animation set, 121 metasprite descriptors, 64 T13 records, 32 item-handler descriptors,
5 reset profiles and the full unresolved registry (U01–U62 as present in the final IR).

Runtime validation coverage is stated explicitly rather than assumed: D1/D2/D3 captures validate mandatory
gameplay state and item-use/lift/room-script behaviour; `$B43F`/`$B129` active animation branches and on-screen
`$D63F` usage remain STATIC_ONLY (no natural-input capture reached the active branch). Those items appear in
`metadata/unresolved_registry.json` and in the Phase 14 quality gate register.
""",
    }
    for rel, text in docs.items():
        p = OUT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        files_written.append(("docs", rel))

    # machine-readable format schema for the package manifest
    write_json(OUT / "metadata" / "package_schema.json", {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://rom-inspector.local/schemas/phase14/package_manifest.schema.json",
        "title": "Phase 14 extracted game package manifest",
        "type": "object",
        "required": ["schema", "file_count", "total_bytes", "files"],
        "properties": {
            "schema": {"const": "phase14-package-manifest/1"},
            "file_count": {"type": "integer", "minimum": 0},
            "total_bytes": {"type": "integer", "minimum": 0},
            "files": {"type": "array", "items": {
                "type": "object", "required": ["path", "bytes", "sha256"],
                "properties": {"path": {"type": "string"}, "bytes": {"type": "integer", "minimum": 0},
                               "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
                "additionalProperties": False}},
        },
        "additionalProperties": False,
    })
    files_written.append(("metadata", "metadata/package_schema.json"))

    # package manifest & README
    all_files = sorted(p for p in OUT.rglob("*") if p.is_file())
    manifest_files = []
    for p in all_files:
        rel = p.relative_to(OUT).as_posix()
        if rel in ("metadata/package_manifest.json", "README.md"):
            continue
        manifest_files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    write_json(OUT / "metadata" / "package_manifest.json", {
        "schema": "phase14-package-manifest/1",
        "file_count": len(manifest_files),
        "total_bytes": sum(f["bytes"] for f in manifest_files),
        "files": manifest_files,
    })
    (OUT / "README.md").write_text(
        "# Phase 14 Extracted Game Package\n\n"
        "ROM-independent component package extracted from The Fantastic Adventures of Dizzy (USA) ROM via Game IR v0.13.0.\n\n"
        "- `world/` rooms, exits, transitions, world graph, room script streams\n"
        "- `graphics/` CHR, tilemaps, palettes, sprites, animations, metasprites\n"
        "- `objects/` world objects, script handlers, T13/T02 data\n"
        "- `items/` item records, 32 handler descriptors, handler table, item-use rules\n"
        "- `scripts/` tick/procedures programs and lookup tables\n"
        "- `physics/` collision, RNG, movement, camera\n"
        "- `audio/` extracted sound/music data and APU driver model\n"
        "- `metadata/` provenance, completeness, resource/world indexes, unresolved registry, package manifest\n"
        "- `docs/` format, provenance and completeness documentation\n\n"
        "Start with `docs/PACKAGE_FORMAT.md` and `metadata/package_manifest.json`.\n",
        encoding="utf-8",
    )
    return {"files": len(manifest_files) + 2, "bytes": sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())}


def main() -> int:
    info = build()
    print(f"built game package: {info['files']} files, {info['bytes']} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
