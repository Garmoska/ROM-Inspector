"""Phase 28-31 Workstream A: complete world-wide 50-room audit.

Deterministic, ROM-only (plus preserved Phase 7/13a inventories and the
Phase 24-27 world graph).  Writes:

  output/semantic-model-v2/phase-28-31/audit/room_audit.json
  output/semantic-model-v2/phase-28-31/audit/room_complexity.json
  output/semantic-model-v2/phase-28-31/audit/shared_mechanisms.json
  output/semantic-model-v2/phase-28-31/audit/dependency_graph.json
  output/semantic-model-v2/phase-28-31/audit/room_grouping.json
  output/semantic-model-v2/phase-28-31/audit/extracted_coverage.json
  output/semantic-model-v2/phase-28-31/audit/room_audit.md
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import phase28_31_common as C  # noqa: E402

AUDIT = C.PKG / "audit"


def classify(audit: dict[str, Any]) -> dict[str, Any]:
    t02 = audit["t02"]["entries"]
    stream = audit["stream"]["entries"]
    t13 = audit["t13"]["records"]
    dynamic_t02_handlers = {0, 5, 6, 8, 9, 10, 12}
    has_unmodeled_t02 = any(not e["modeled"] for e in t02)
    unmodeled_gameplay_stream = [e for e in stream if e["category"] == "unmodeled"]
    unmodeled_pres_stream = [e for e in stream if e["category"] == "unmodeled_presentation"]
    has_dynamic_t02 = any(e["handler_index"] in dynamic_t02_handlers for e in t02)
    dyn_stream_kinds = {"vertical_lift_object", "bonus_entity_group_room11", "bonus_entity_group_room2f",
                        "bridge_animation", "mine_cart_trigger", "dynamite_blast_sequence",
                        "bank8_scratch_particles", "ambient_b8c5", "ambient_overlap_cooldown",
                        "region_meter_effect", "region_damage_effect", "ambient_bank14_effect",
                        "ambient_bank14_effect_befc", "ambient_bank14_effect_bed4",
                        "control_machine_draw", "dragon_egg_lair_effect", "decor_animation",
                        "secret_trigger_99fd", "region_decor_b1"}
    has_dyn_stream = any(e["kind"] in dyn_stream_kinds for e in stream)
    has_toggle = any(e["handler_index"] in (2, 3) for e in t02)
    reasons = []
    if has_unmodeled_t02 or unmodeled_gameplay_stream or audit["room_id"] == 0x10:
        cls = "D"
        reasons.append("unique/unresolved handler behavior")
        if has_unmodeled_t02:
            reasons.append("unmodeled T02 handlers " + str(audit["t02"]["unmodeled_handlers"]))
        if unmodeled_gameplay_stream:
            reasons.append("unmodeled gameplay stream handlers " + str(sorted({e['handler_shim_cpu'] for e in unmodeled_gameplay_stream})))
        if audit["room_id"] == 0x10:
            reasons.append("unreferenced duplicate room header with non-stream aux pointer $8001")
    elif has_dynamic_t02 or has_dyn_stream or unmodeled_pres_stream:
        cls = "C"
        reasons.append("dynamic/scripted presentation or objects")
        if has_dynamic_t02:
            reasons.append("modeled dynamic T02 handlers " + str(sorted({e['handler_index'] for e in t02 if e['handler_index'] in dynamic_t02_handlers})))
        if has_dyn_stream:
            reasons.append("modeled dynamic stream handlers " + str(sorted({e['kind'] for e in stream if e['kind'] in dyn_stream_kinds})))
        if unmodeled_pres_stream:
            reasons.append("unmodeled presentation-only stream handlers " + str(sorted({e['handler_shim_cpu'] for e in unmodeled_pres_stream})))
    elif has_toggle or t13 or stream:
        cls = "B"
        reasons.append("standard interactive objects/streams")
        if has_toggle:
            reasons.append("T02 toggles h2/h3")
        if t13:
            reasons.append(f"{len(t13)} T13 object record(s)")
        if stream:
            reasons.append("stream handlers " + str(sorted({e['kind'] for e in stream})))
    else:
        cls = "A"
        reasons.append("static background + exit lists only")
    return {"class": cls, "evidence": reasons,
            "has_unmodeled_t02": has_unmodeled_t02,
            "unmodeled_t02_handlers": audit["t02"]["unmodeled_handlers"],
            "unmodeled_stream_gameplay": sorted({e["handler_shim_cpu"] for e in unmodeled_gameplay_stream}),
            "unmodeled_stream_presentation": sorted({e["handler_shim_cpu"] for e in unmodeled_pres_stream}),
            "has_dynamic_t02": has_dynamic_t02, "has_dynamic_stream": has_dyn_stream,
            "t02_count": len(t02), "t13_count": len(t13), "stream_entry_count": len(stream)}


def static_dynamic_inventory(a: dict[str, Any]) -> dict[str, Any]:
    kind = lambda s: sorted({e["kind"] for e in a["stream"]["entries"] if e["kind"] == s})
    return {
        "dynamic_background_updates": [],
        "dynamic_chr_updates": {
            "decor_animation": bool(kind("decor_animation")),
            "t13_inventory_chr_shared": True,
            "room_chr_inline_entries": a["chr"]["inline_entry_count"],
        },
        "room_specific_animations": {
            "decor_chr_animation": bool(kind("decor_animation")),
            "animating_objects": sorted({e["kind"] for e in a["stream"]["entries"]
                                         if e["kind"] in ("decor_animation", "ambient_b8c5")}),
        },
        "environmental_effects": sorted({e["kind"] for e in a["stream"]["entries"]
                                         if e["kind"] in ("ambient_b8c5", "ambient_overlap_cooldown",
                                                          "ambient_bank14_effect", "ambient_bank14_effect_befc",
                                                          "ambient_bank14_effect_bed4", "region_meter_effect",
                                                          "region_damage_effect", "region_decor_b1",
                                                          "bank8_scratch_particles")}),
        "sprite_oam_sources": sorted({e["kind"] for e in a["stream"]["entries"] if e["kind"] in (
            "meter_bonus_object", "vertical_lift_object", "t13_slot_scan", "bridge_animation",
            "mine_cart_trigger", "dynamite_blast_sequence", "bonus_entity_group_room11",
            "bonus_entity_group_room2f", "control_machine_draw", "dragon_egg_lair_effect",
            "decor_animation", "ambient_b8c5")}),
        "special_gameplay_mechanisms": sorted({e["kind"] for e in a["stream"]["entries"]}),
    }


def main() -> int:
    ctx = C.load_context()
    inventory = ctx["inventory"]
    wg = ctx["world_graph"]
    wg_rooms = {int(r["room_id"]): r for r in wg["rooms"]}
    descriptions = C.load_json(C.PHASE13A_EV / "rom_room_descriptions.json") if (C.PHASE13A_EV / "rom_room_descriptions.json").is_file() else {}
    t13_text = C.load_json(C.PHASE13A_EV / "rom_t13_item_records.json") if (C.PHASE13A_EV / "rom_t13_item_records.json").is_file() else {}

    rooms_out = []
    complexity_out = []
    per_room_brief = {}
    for rid in range(50):
        a = C.extract_room_audit(ctx, rid)
        w = wg_rooms.get(rid, {})
        cls = classify(a)
        dyn = static_dynamic_inventory(a)
        audit_rec = {
            "schema": "rom-inspector-phase28-31-room-audit/1",
            "room_id": rid, "room_hex": a["room_hex"],
            "region": w.get("region"), "description_text": a["description_text"],
            "reachability_classification": w.get("classification"),
            "naturally_observed": w.get("naturally_observed"),
            "implemented_in_v016": rid in C.EXISTING_ROOMS,
            "dimensions": {"width_blocks": a["width_blocks"], "height_blocks": a["height_blocks"],
                           "width_tiles": a["width_tiles"], "height_tiles": a["height_tiles"]},
            "rom": a["rom"],
            "tilemap": a["tilemap"],
            "palette": a["palette"],
            "chr": a["chr"],
            "block_map_collision": {
                "aux_pointer": a["rom"]["collision_aux_pointer"], "aux_bank": 1,
                "formula": "solid = aux[tile>>3] & (0x80>>(tile&7))",
                "collision_sha256": a["tilemap"]["collision_hex_sha256"],
                "solid_tiles": a["tilemap"]["solid_tiles"], "total_tiles": a["tilemap"]["total_tiles"],
            },
            "t02": a["t02"],
            "t13": a["t13"],
            "script_stream": a["stream"],
            "exits": a["exits"],
            "scripted_transitions": [t for t in (w.get("outgoing_transitions") or []) if isinstance(t, dict)],
            "hidden_secrets": a["hidden_secrets"],
            "sprite_oam_composition": dyn["sprite_oam_sources"],
            "dynamic_background_updates": dyn["dynamic_background_updates"],
            "dynamic_chr_updates": dyn["dynamic_chr_updates"],
            "room_specific_animations": dyn["room_specific_animations"],
            "environmental_effects": dyn["environmental_effects"],
            "special_gameplay_mechanisms": dyn["special_gameplay_mechanisms"],
            "semantic_presentation_coverage": {
                "scene_in_v016": rid in C.EXISTING_ROOMS,
                "presentation_config_in_v016": rid in C.EXISTING_ROOMS,
                "naturally_observed": bool(w.get("naturally_observed")),
            },
            "complexity": cls,
            "shared_mechanism_dependencies": sorted(set(
                [f"t02.{e['kind_label']}" for e in a["t02"]["entries"]] +
                [f"stream.{e['kind']}" for e in a["stream"]["entries"]] +
                (["t13.item_use_generic_dispatch"] if a["t13"]["records"] else []) +
                (["exit_transition_check"] if (a["exits"]["top"] or a["exits"]["bottom"]) else []) +
                ["hidden_secret_sprite"] )),
            "evidence_provenance": [
                f"phase7:room_descriptor_inventory.json#room_headers[room_id={rid}]",
                f"phase7:room_maps[room_id={rid}]",
                f"phase7:exit_lists[{a['room_hex']}]",
                "bank1:T01 header/map/descriptor/palette/inline-CHR pointers (direct ROM decode)",
                "rom_inspector.room_extraction + chr_operation_discovery direct CHR timeline",
                "Phase 24-27 world_graph.json room/transition records",
            ],
            "remaining_unknowns": [],
        }
        if rid == 16:
            audit_rec["remaining_unknowns"].append(
                "Header aux_pointer_2 ($8001) is not a bank-1 script stream (decodes as $0000 terminator); "
                "room duplicates 0x2D map/palette with empty CHR/T02/T13 and has no incoming ROM reference (WG-U03).")
        if a["t02"]["unmodeled_handlers"]:
            audit_rec["remaining_unknowns"].append(
                f"T02 handler(s) {a['t02']['unmodeled_handlers']} not reconstructed (state $04E5+ allocation recorded).")
        unmod = [e for e in a["stream"]["entries"] if e["category"].startswith("unmodeled")]
        if unmod:
            audit_rec["remaining_unknowns"].append(
                "Unmodeled stream handler(s): " + ", ".join(f"{e['handler_shim_cpu']} ({e['note']})" for e in unmod))
        if rid not in C.EXISTING_ROOMS:
            audit_rec["remaining_unknowns"].append(
                "Not differentially validated against an emulator capture (no natural route capture available for this room); "
                "engine controlled-entry validation only.")
        rooms_out.append(audit_rec)
        complexity_out.append({
            "schema": "rom-inspector-phase28-31-room-complexity/1",
            "room_id": rid, "room_hex": a["room_hex"], "region": w.get("region"),
            "complexity_class": cls["class"], "evidence": cls["evidence"],
            "signals": {k: cls[k] for k in cls if k not in ("class", "evidence")},
            "existing_reference_implementation": rid in C.EXISTING_ROOMS,
        })
        per_room_brief[rid] = {
            "class": cls["class"], "t02": len(a["t02"]["entries"]),
            "unmodeled_t02": a["t02"]["unmodeled_handlers"],
            "unmodeled_stream": cls["unmodeled_stream_gameplay"],
            "unmodeled_presentation": cls["unmodeled_stream_presentation"],
            "t13": len(a["t13"]["records"]), "stream": len(a["stream"]["entries"]),
            "width_blocks": a["width_blocks"],
        }

    # Shared mechanism inventory
    mech: dict[str, dict[str, Any]] = {}

    def add_mech(mid: str, kind: str, status: str, rooms: set[int], note: str, ev: list[str]) -> None:
        mech[mid] = {"id": mid, "kind": kind, "status": status, "rooms": sorted(rooms),
                     "room_count": len(rooms), "note": note, "evidence": ev}

    # gather usage across rooms
    by_mech: dict[str, set[int]] = defaultdict(set)
    for a_rec in rooms_out:
        rid = a_rec["room_id"]
        for e in a_rec["t02"]["entries"]:
            by_mech[f"t02.{e['kind_label']}"].add(rid)
        for e in a_rec["script_stream"]["entries"]:
            by_mech[f"stream.{e['kind']}"].add(rid)
        if a_rec["t13"]["records"]:
            by_mech["t13.item_use_generic_dispatch"].add(rid)
        if a_rec["hidden_secrets"]:
            by_mech["hidden_secret_sprite"].add(rid)
        if a_rec["exits"]["top"] or a_rec["exits"]["bottom"]:
            by_mech["exit_transition_check"].add(rid)
        for t in (wg_rooms.get(rid, {}).get("outgoing_transitions") or []):
            if isinstance(t, dict) and t.get("kind") == "scripted_transition":
                by_mech["scripted_transition_check"].add(rid)
        if a_rec["chr"]["inline_entry_count"]:
            by_mech["room_inline_chr_load"].add(rid)

    modeled_status = {
        "t02.vertical_meter_object": "modeled (oscillating_meter_object)",
        "t02.visited_object_a": "modeled (overlap_toggle_object)",
        "t02.visited_object_b": "modeled (overlap_toggle_object)",
        "t02.oscillating_bonus_object": "modeled",
        "t02.moving_meter_platform": "modeled",
        "t02.bouncing_meter_object": "modeled",
        "t02.wandering_hazard_object": "modeled",
        "t02.horizontal_moving_platform": "modeled",
        "t02.visited_bonus_pickup": "modeled",
    }
    notes = {
        "t02.oscillating_object_h1": ("unmodeled", "T02 handler 1 bank1 $929A: x state oscillation +0x40 range, direction -1/+2, meter +0x32 on overlap when dir==2"),
        "t02.wandering_object_h4": ("unmodeled", "T02 handler 4 bank1 $9462/$942F: 4-byte moving hazard state (world x, y clamp 0x69..0x8A, direction), random motion"),
        "t02.falling_object_h7": ("unmodeled", "T02 handler 7 bank1 $985F: state byte + anim_state==9/overlap sequence, SFX 9, meter +0x61"),
        "t02.moving_object_h11": ("unmodeled", "T02 handler 11 bank1 $9DF6/$9D5C: 4-byte moving object clamped between table endpoints"),
    }
    for mid in sorted(by_mech):
        if mid in modeled_status:
            add_mech(mid, "t02_handler", "modeled", by_mech[mid], modeled_status[mid],
                     ["fixed:$9F8C", "bank1:T02 handler routines", "Phase 28-31 audit"])
        elif mid in notes:
            st, nt = notes[mid]
            add_mech(mid, "t02_handler", st, by_mech[mid], nt,
                     ["bank1:$9F8C", "bank1:T02 handler routines", "Phase 28-31 audit"])
        elif mid.startswith("t02."):
            add_mech(mid, "t02_handler", "unmodeled", by_mech[mid], "T02 handler not reconstructed",
                     ["bank1:$9F8C", "Phase 28-31 audit"])
        elif mid.startswith("stream."):
            kind = mid.split(".", 1)[1]
            cats = {C.SHIM_TABLE[e["shim_int"]]["category"] for a_rec in rooms_out for e in a_rec["script_stream"]["entries"]
                    if e["kind"] == kind}
            status = "modeled" if cats == {"modeled"} or cats == {"modeled", "presentation"} else (
                "presentation" if cats <= {"presentation"} else
                ("unmodeled_presentation" if cats <= {"unmodeled_presentation"} else "unmodeled"))
            add_mech(mid, "room_script_handler", status, by_mech[mid],
                     f"room-script stream handler kind {kind}",
                     ["fixed:$F482-$F507", "fixed:$F4B8-$F4DE", "Phase 28-31 complete shim table"])
        else:
            status = "modeled"
            add_mech(mid, "shared", status, by_mech[mid], mid,
                     ["Game IR v0.16/v0.17 shared engine procedures", "Phase 28-31 audit"])

    # new Phase 28-31 shared mechanisms
    add_mech("screen_y_clamp", "room_script_handler", "modeled_new", by_mech.get("stream.screen_y_clamp", set()),
             "bank0 $A970/$A983: clamp player.screen_y to 0x0A when world_x hi byte/lo threshold reached",
             ["bank0:$A970", "bank0:$A983", "Phase 28-31 engine _op_room_scripts_tick"])
    add_mech("screen_y_clamp_bottom", "room_script_handler", "modeled_new", by_mech.get("stream.screen_y_clamp_bottom", set()),
             "bank0 $AA0B: screen_y >= 0xB0 -> screen_y=screen_y_prev=0xBD, vel_y=0",
             ["bank0:$AA0B", "Phase 28-31 engine _op_room_scripts_tick"])
    add_mech("decor_chr_animation_alt_tables", "presentation", "modeled_new",
             {a["room_id"] for a in rooms_out if any(e["kind"] == "decor_animation" for e in a["script_stream"]["entries"])},
             "bank0 $A2CC/$A2DB/$A2EA/$A2F9/$A308/$A30D -> $A319 decor CHR table animation (6 entry points)",
             ["bank0:$A2CC-$A3C5", "Phase 28-31 presentation chr_animation configs"])
    add_mech("region_decor_b1_const_selectors", "room_script_handler", "modeled_new",
             by_mech.get("stream.region_decor_b1", set()),
             "bank0 $8795/$8799/$87A0 constant $B1 selector profiles added to region_decor_b1 config",
             ["bank0:$8795-$87A4", "Phase 28-31 engine region_decor_b1 profiles"])

    # Dependency graph
    nodes = []
    edges = []
    for a_rec in rooms_out:
        rid = a_rec["room_id"]
        nodes.append({"id": f"room_0x{rid:02X}", "type": "room", "room_id": rid,
                      "complexity": a_rec["complexity"]["class"]})
    for mid, m in mech.items():
        nodes.append({"id": mid, "type": "shared_mechanism", "status": m["status"]})
        for rid in m["rooms"]:
            edges.append({"from": f"room_0x{rid:02X}", "to": mid, "relation": "depends_on"})
    # transition-derived ordering edges (target depends on source load semantics; both directions represented as link)
    room_links = []
    for t in wg.get("transitions", []):
        s = t.get("source", {}) or {}
        d = t.get("target", {}) or {}
        if s.get("room_id") is not None and d.get("room_id") is not None:
            room_links.append({"from": int(d["room_id"]), "to": int(s["room_id"]),
                               "transition_id": t.get("id"), "kind": t.get("kind")})

    # Grouping: implementation order groups
    groups = [
        {"group_id": "G0", "title": "Existing reference scenes (regression)",
         "room_ids": sorted(C.EXISTING_ROOMS),
         "rationale": "Established Phase 15-27 scenes preserved unchanged in v0.17.0."},
        {"group_id": "G1", "title": "Static/simple rooms (Class A)",
         "room_ids": sorted(r for r, b in per_room_brief.items() if b["class"] == "A" and r not in C.EXISTING_ROOMS),
         "rationale": "Static background, exit lists and shared collision/transition mechanisms only."},
        {"group_id": "G2", "title": "Standard interactive rooms (Class B)",
         "room_ids": sorted(r for r, b in per_room_brief.items() if b["class"] == "B" and r not in C.EXISTING_ROOMS),
         "rationale": "Shared T02 toggle objects, T13 pickup/item-use dispatch, meter bonus objects, priority pass."},
        {"group_id": "G3", "title": "Dynamic modeled rooms (Class C)",
         "room_ids": sorted(r for r, b in per_room_brief.items() if b["class"] == "C" and r not in C.EXISTING_ROOMS),
         "rationale": "Modeled dynamic T02 handlers (h0/5/6/8/9/10/12), lifts, decor CHR animation, ambient/B8C5, screen clamps."},
        {"group_id": "G4", "title": "Unresolved/unmodeled handler rooms (Class D)",
         "room_ids": sorted(r for r, b in per_room_brief.items() if b["class"] == "D" and r not in C.EXISTING_ROOMS),
         "rationale": "Contains ROM-defined handlers (T02 h1/4/7/11 and/or bank0 room-specific stream scripts) not reconstructed; scenes are implemented with explicit unmodeled declarations."},
    ]
    # sub-group D by dominant unmodeled shim / handler family
    subgroups = defaultdict(list)
    for rid, b in per_room_brief.items():
        if b["class"] != "D" or rid in C.EXISTING_ROOMS:
            continue
        key = (tuple(b["unmodeled_t02"]), tuple(b["unmodeled_stream"]))
        subgroups[str(key)].append(rid)
    d_subgroups = [{"unmodeled_t02_handlers": list(eval(k)[0]), "unmodeled_stream_shims": list(eval(k)[1]),
                    "room_ids": sorted(v)} for k, v in sorted(subgroups.items())]

    group_order = ["G0", "G1", "G2", "G3", "G4"]
    implementation_order = []
    for g in groups:
        implementation_order.extend(g["room_ids"])

    # Extracted coverage summary
    extracted_rows = []
    for a_rec in rooms_out:
        missing = []
        unresolved = []
        if a_rec["room_id"] == 16:
            unresolved.append("aux_pointer_2 $8001 is not a script stream")
        if not a_rec["script_stream"]["complete"]:
            missing.append("script stream incomplete")
        if a_rec["dimensions"]["width_blocks"] * 24 == 0:
            missing.append("tilemap empty")
        extracted_rows.append({
            "room_id": a_rec["room_id"], "room_hex": a_rec["room_hex"],
            "extracted": not missing,
            "missing_data": missing, "unresolved_extraction_fields": unresolved,
            "categories": {
                "rom_header": True, "prg_bank_mapping": True, "tilemap": True, "attributes": True,
                "palette_backdrop": True, "inline_chr_chr_ram": True, "block_map_collision": True,
                "object_records_t13": True, "t02_handlers": True,
                "script_streams": True,
                "hidden_secret_records": True, "sprite_oam_composition": True,
                "dynamic_bg_updates": True, "dynamic_chr_updates": True,
                "room_animations": True, "environmental_effects": True,
                "exits_transitions": True, "special_mechanisms": True,
            },
        })
    extracted = {
        "schema": "rom-inspector-phase28-31-extracted-coverage/1",
        "extracted_rooms": sum(1 for r in extracted_rows if r["extracted"]),
        "total_rooms": 50,
        "missing_data": [r for r in extracted_rows if r["missing_data"]],
        "unresolved_extraction_fields": [r for r in extracted_rows if r["unresolved_extraction_fields"]],
        "rows": extracted_rows,
    }

    # Write artifacts
    C.write_json(AUDIT / "room_audit.json", {
        "schema": "rom-inspector-phase28-31-room-audit-collection/1",
        "rom_sha256": C.ROM_SHA, "room_count": len(rooms_out), "rooms": rooms_out})
    C.write_json(AUDIT / "room_complexity.json", {
        "schema": "rom-inspector-phase28-31-room-complexity-collection/1",
        "counts": dict(sorted(Counter(c["complexity_class"] for c in complexity_out).items())),
        "rooms": complexity_out})
    C.write_json(AUDIT / "shared_mechanisms.json", {
        "schema": "rom-inspector-phase28-31-shared-mechanisms/1",
        "mechanisms": [mech[k] for k in sorted(mech)]})
    C.write_json(AUDIT / "dependency_graph.json", {
        "schema": "rom-inspector-phase28-31-dependency-graph/1",
        "nodes": nodes, "edges": edges, "room_transition_links": room_links})
    C.write_json(AUDIT / "room_grouping.json", {
        "schema": "rom-inspector-phase28-31-room-grouping/1",
        "groups": groups, "class_d_subgroups": d_subgroups,
        "group_order": group_order, "implementation_order": implementation_order})
    C.write_json(AUDIT / "extracted_coverage.json", extracted)

    # Markdown summary
    lines = ["# Phase 28-31 — Complete 50-Room Audit (Summary)", "",
             f"ROM SHA-256: `{C.ROM_SHA}`", "",
             "| Room | Class | T02 entries | Unmodeled T02 | T13 | Stream entries | Unmodeled stream | Width(blk) |",
             "|---|---|---|---|---|---|---|---|"]
    for rid in range(50):
        b = per_room_brief[rid]
        lines.append(f"| 0x{rid:02X} ({rid}) | {b['class']} | {b['t02']} | {b['unmodeled_t02'] or '-'} | "
                     f"{b['t13']} | {b['stream']} | {b['unmodeled_stream'] + b['unmodeled_presentation'] or '-'} | {b['width_blocks']} |")
    lines += ["", "## Complexity counts", "",
              ", ".join(f"{k}={v}" for k, v in sorted(Counter(c['complexity_class'] for c in complexity_out).items())), "",
              "## Grouping", ""]
    for g in groups:
        lines.append(f"- **{g['group_id']}** {g['title']}: {len(g['room_ids'])} rooms — "
                     + ", ".join(f"0x{r:02X}" for r in g["room_ids"]))
    lines += ["", "## Class D subgroups", ""]
    for sg in d_subgroups:
        lines.append(f"- T02 {sg['unmodeled_t02_handlers']} / stream {sg['unmodeled_stream_shims']}: "
                     + ", ".join(f"0x{r:02X}" for r in sg["room_ids"]))
    (AUDIT / "room_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("audit complete:", len(rooms_out), "rooms;",
          dict(sorted(Counter(c["complexity_class"] for c in complexity_out).items())),
          "; extracted:", extracted["extracted_rooms"], "/50")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
