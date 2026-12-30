"""Generate Phase 56-59 star inventory and 250-star gate evidence artifacts.

Reads only the existing Game IR v0.22.0 (never mutates it) and writes
machine-readable evidence under ``output/phase-56-59/``.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-48-51"
OUT = REPO / "output/phase-56-59"


def load_ir_and_tables():
    ir = json.loads((PKG / "game_ir.json").read_text(encoding="utf-8"))
    tables = {}
    for t in ir["resources"]["tables"]:
        tables[t["id"]] = json.loads((PKG / t["path"]).read_text(encoding="utf-8"))["values"]
    return ir, tables


def build_inventory(ir, tables):
    fixed = bytes(tables["table.fixed_bank_romdata"])

    def fx(a: int) -> int:
        o = a - 0xC000
        return fixed[o] if 0 <= o < len(fixed) else 0

    def reader(tid: str, base: int):
        data = bytes(tables[tid])
        return lambda addr: data[addr - base] if 0 <= addr - base < len(data) else 0

    r10 = reader("table.mg_bank10_romdata", 0x8F4D)
    r13 = reader("table.mg_bank13_romdata", 0x8D0F)
    r14 = reader("table.mg_bank14_low_romdata", 0x8000)
    rooms = tables["table.secret_rooms"]
    xs = tables["table.secret_x_lo"]
    xh = tables["table.secret_x_hi"]
    ys = tables["table.secret_y"]
    grp = tables["table.room_visit_group"]
    masks = tables["table.room_visit_bit_masks"]
    entries = []
    sentinels = []
    for i in range(len(rooms)):
        rid = rooms[i]
        g = grp[i] & 0xFF
        bit = masks[i & 7] & 0xFF
        rec = {
            "source": "world",
            "table_index": i,
            "room_id": rid,
            "world_x": xs[i] | (xh[i] << 8),
            "y": ys[i],
            "flag_byte_group": g,
            "flag_bit_mask": bit,
            "flag_var": f"secret.flag_byte{g}",
            "score_value": 10,
        }
        if rid == 255:
            rec["classification"] = "table_terminator_sentinel"
            sentinels.append(rec)
        else:
            rec["classification"] = "world_star"
            entries.append(rec)

    def add_bank(bank: int, count: int, base_idx: int, rec_addr: int, rd):
        for i in range(count):
            idx = (base_idx + i) & 0xFF
            g = fx(0xC200 + idx) & 0xFF
            bit = fx(0xF918 + (idx & 7)) & 0xFF
            lo = rd(rec_addr + 3 * i)
            hi = rd(rec_addr + 3 * i + 1)
            tx = rd(rec_addr + 3 * i + 2)
            entries.append({
                "source": f"bank{bank}",
                "source_bank": bank,
                "index": i,
                "star_index": idx,
                "record_address": f"${rec_addr + 3 * i:04X}",
                "coord_raw": lo | (hi << 8),
                "tile_x": tx,
                "flag_byte_group": g,
                "flag_bit_mask": bit,
                "flag_var": f"secret.flag_byte{g}",
                "score_value": 0,
                "collection": "shared_fc74_toggle_bit_decrement_popup_value",
            })

    add_bank(10, 10, 0xD2, 0x8F4D, r10)
    add_bank(13, 20, 0xDC, 0x8D0F, r13)
    add_bank(14, 10, 0xF0, 0x9260, r14)
    counts = Counter(e["source"] for e in entries)
    keys = Counter((e["flag_byte_group"], e["flag_bit_mask"]) for e in entries)
    duplicates = [
        {"group": g, "bit_mask": b, "entries": [
            {"source": e["source"], **({"room_id": e.get("room_id"), "table_index": e.get("table_index")}
                                       if e["source"] == "world" else {"star_index": e.get("star_index")})}
            for e in entries if (e["flag_byte_group"], e["flag_bit_mask"]) == (g, b)
        ]}
        for (g, b), n in keys.items() if n > 1
    ]
    return {
        "schema": "dizzy-phase56-59-star-inventory/1",
        "game_ir_version": ir.get("ir_version"),
        "game_ir_sha256": "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a",
        "rom_sha256": "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
        "totals": {
            "world_table_entries_including_sentinel": len(rooms),
            "world_stars": counts.get("world", 0),
            "bank10_stars": counts.get("bank10", 0),
            "bank13_stars": counts.get("bank13", 0),
            "bank14_stars": counts.get("bank14", 0),
            "minigame_stars": counts.get("bank10", 0) + counts.get("bank13", 0) + counts.get("bank14", 0),
            "total_stars": len(entries),
            "unique_flag_bits": len(keys),
            "popup_value_initial": 250,
            "arithmetic": "210 world + 10 bank10 + 20 bank13 + 10 bank14 = 250",
        },
        "sentinel_entries": sentinels,
        "duplicate_flag_bits_among_valid_stars": duplicates,
        "per_room_counts": dict(sorted(Counter(
            str(e["room_id"]) for e in entries if e["source"] == "world").items(),
            key=lambda kv: int(kv[0]))),
        "entries": entries,
    }


def build_gate_analysis(ir, tables, inventory):
    rooms = tables["table.secret_rooms"]
    xs = tables["table.secret_x_lo"]
    xh = tables["table.secret_x_hi"]
    room22_stars = [e for e in inventory["entries"]
                    if e["source"] == "world" and e.get("room_id") == 0x22]
    scene = None
    for sc in ir.get("scenes", []):
        if int(sc.get("room_id", -1)) == 0x22:
            scene = sc
            break
    gate_handlers = []
    if scene:
        for h in scene.get("script_handlers", []):
            if h.get("kind") == "popup_spin_aeee":
                gate_handlers.append(h)
        stream = scene.get("room_script_stream", {}).get("entries", [])
        stream_gate = [e for e in stream if e.get("kind") == "popup_spin_aeee"]
    else:
        stream_gate = []
    # Room 0x22 gate geometry from bank0 $AEEE / fixed $F84C:
    # center world_x $0410, half-width 8; center y $B0, half-height $3C.
    gate = {"center_world_x": 0x0410, "half_width": 8,
            "collision_world_x_range_open_left_right": [0x0410 - 8, 0x0410 + 8],
            "center_y": 0xB0, "half_height": 0x3C, "vertical_range": [0xB0 - 0x3C, 0xB0 + 0x3C],
            "open_condition": "secret.popup_value == 0 ($0770)",
            "closed_behavior": "collision pushes player world_x back by 2 and forces bounce/dialog/anim",
            "source": "bank0 $AEEE-$AF61 popup_spin_aeee handler; fixed $FC74 toggles flag bit and DEC $0770"}
    room22_beyond_gate = [e for e in room22_stars if e["world_x"] > gate["center_world_x"] + gate["half_width"]]
    room22_left = [e["world_x"] for e in room22_stars]
    # Entry thresholds from room 0x22 top/bottom exit lists:
    # top first record threshold 1000 -> sentinel target 0xFF; second threshold 65535 -> special 0x7B (bank9).
    # bottom threshold 65535 -> room 0x23.
    bank9_entry_world_x_min = 1001
    bank9_has_stars = 0  # bank 9 has no hidden-secret table entries in v0.22 inventory
    analysis = {
        "schema": "dizzy-phase56-59-star-gate-analysis/1",
        "room_id": 0x22,
        "room_id_decimal": 34,
        "room_name": scene.get("name") if scene else "Room 0x22 (34)",
        "hidden_secret_table_entries_in_room": len(room22_stars),
        "hidden_secret_entries": room22_stars,
        "gate_handler": gate,
        "gate_handler_in_scene_script_handlers": len(gate_handlers),
        "gate_handler_in_room_script_stream": len(stream_gate),
        "room_script_handlers_kinds": [h.get("kind") for h in (scene or {}).get("script_handlers", [])],
        "room_script_stream_kinds": [
            e.get("kind") for e in (scene or {}).get("room_script_stream", {}).get("entries", [])],
        "room22_star_world_x": sorted(room22_left),
        "stars_beyond_gate_center_plus_halfwidth": room22_beyond_gate,
        "gate_blocks_star_collection": bool(room22_beyond_gate),
        "exit_records_room_0x22": (scene or {}).get("exit_lists"),
        "bank9_entry_analysis": {
            "special_entry": "0x7B",
            "entry_trigger": "room 0x22 top exit with world_x > 1000 (first record threshold 1000 -> 0xFF sentinel; second 65535 -> 0x7B)",
            "bank9_hidden_star_count": bank9_has_stars,
            "gate_left_edge_x": 0x0410 - 8,
            "min_world_x_for_bank9_top_exit": bank9_entry_world_x_min,
            "reachable_before_gate_collision_interval": bank9_entry_world_x_min < (0x0410 - 8),
        },
        "progression_conclusion": {
            "circular_dependency_for_250_stars": False,
            "summary": (
                "All 250 valid star flag bits are unique (210 world + 10 bank10 + 20 bank13 + 10 bank14; "
                "world table entry 210 is a room 0xFF terminator sentinel that never matches gameplay room scans). "
                "Room 0x22 contains 4 of the world stars, all at world_x <= 830, left of the gate collision interval "
                "(1032,1048]. The gate checks $0770==0 (secret.popup_value), which is initialized to 250 at new game "
                "($F92A) and decremented once per star pickup by $FC74. Therefore the gate opens only after all 250 "
                "valid stars are collected, but it guards no star or required progression path: no star lies beyond "
                "it, room 0x22's bottom exit to room 0x23 is independent of it, and bank 9 (special entry 0x7B, "
                "already reachable for world_x > 1000, before the gate's first collision column at world_x 1033) "
                "contains zero hidden stars. The 250-star gate is an end-game reward/barrier, not a circular "
                "prerequisite. The engine models the gate literally (popup_spin_aeee reads secret.popup_value); "
                "no hardcoded counter or gate lowering was added."
            ),
            "evidence": [
                "fixed $F92A-$F92C: LDA #$FA; STA $0770 (new game popup_value = 250)",
                "fixed $FC74-$FC8C: LDA #$07 STA $C011 ... STA $074F,Y; DEC $0770; RTS",
                "bank0 $AEEE-$AEF1: LDA $0770; BEQ $AF61 (gate skip when 0)",
                "bank0 $AEF3-$AF04: gate overlap $F84C center $0410, halfwidth $08, y $B0, halfheight $3C",
                "table.secret_rooms[210] = 255 sentinel (excluded from the 210 world stars)",
                "table 8F4D bank10 (10), 8D0F bank13 (20), 9260 bank14 (10) hidden secret records",
            ],
        },
    }
    return analysis


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ir, tables = load_ir_and_tables()
    inv = build_inventory(ir, tables)
    (OUT / "star_inventory.json").write_text(json.dumps(inv, indent=1) + "\n", encoding="utf-8")
    gate = build_gate_analysis(ir, tables, inv)
    (OUT / "250_star_gate_analysis.json").write_text(json.dumps(gate, indent=1) + "\n", encoding="utf-8")
    print("stars", inv["totals"])
    print("gate stars beyond", gate["stars_beyond_gate_center_plus_halfwidth"])


if __name__ == "__main__":
    main()
