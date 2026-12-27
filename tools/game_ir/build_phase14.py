"""Deterministic builder for the final Phase 14 Game IR v0.13.0 document.

Starts from the verified Phase 12 v0.12.0 document, applies the Phase 13 mine
room extension (`build_phase13.build`) and then applies the approved Phase 14
(Revision 2) integration on top:
  * canonical t02.state_04E5..04F6 variables
  * shared scratch $0517-$052E + companion variables, screen/item/compact state
  * frame-counter ownership (single write inside nmi_tick), NMI gates, $FC11 parity
  * camera_sync, fc11_tick, metasprite_draw, PPU tile queue, vblank_wait_tick,
    load_complete_slot_init, death_respawn_tick
  * refined room-script handlers (bridge/cart/dynamite/control machine/B9FA/B252/B129/B43F)
  * item-use record->handler dispatch table + 32 handler descriptors
  * reset_profiles, provenance, extensions.phase14

Run from the repository root:
    PYTHONPATH=src python tools/game_ir/build_phase14.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
for p in (str(SRC), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

from rom_inspector import room_extraction as rx  # noqa: E402
import build_phase13  # noqa: E402
from phase14_handlers import build_handlers  # noqa: E402

PHASE12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
PHASE13 = REPO_ROOT / "output/semantic-model-v2/phase-13"
PHASE14 = REPO_ROOT / "output/semantic-model-v2/phase-14"
OUT_DIR = PHASE14 / "vertical_slice"
ASSETS = OUT_DIR / "assets"
SRC_ASSETS = PHASE13 / "vertical_slice/assets"
INVENTORY = PHASE14 / "evidence/metasprite_descriptor_inventory.json"
B43F_LEDGER = PHASE14 / "evidence/b43f_branch_ledger.json"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def lit(v): return {"lit": int(v)}
def var(v): return {"var": v}
def cmp8(l, op, r): return {"kind": "compare", "left": l, "op": op, "right": r, "width": 8, "signed": False}
def cmp16(l, op, r): return {"kind": "compare", "left": l, "op": op, "right": r, "width": 16, "signed": False}
def c_all(*cs): return {"kind": "all", "conditions": list(cs)}
def c_any(*cs): return {"kind": "any", "conditions": list(cs)}
def c_not(c): return {"kind": "not", "condition": c}
def vdef(vid, typ, init, desc, evidence, ram=None, ram_hi=None, ephemeral=False, **extra):
    d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": evidence}
    if ram: d["ram_address"] = ram
    if ram_hi: d["ram_address_high"] = ram_hi
    if ephemeral: d["ephemeral"] = True
    d.update(extra)
    return d


def walk_instructions(steps):
    for ins in steps:
        yield ins
        if ins.get("op") == "if":
            yield from walk_instructions(ins.get("then", []))
            yield from walk_instructions(ins.get("else", []))
        elif ins.get("op") == "while":
            yield from walk_instructions(ins.get("body", []))


def replace_exact_strings(obj, mapping):
    if isinstance(obj, dict):
        return {k: replace_exact_strings(v, mapping) for k, v in obj.items()}
    if isinstance(obj, list):
        return [replace_exact_strings(v, mapping) for v in obj]
    if isinstance(obj, str) and obj in mapping:
        return mapping[obj]
    return obj


def table_doc(table_id: str, values, source: str, evidence_refs, fields=None, notes=None):
    d = {
        "table_id": table_id, "element_type": "u8", "completeness": "complete",
        "length": len(values), "values": [int(v) & 0xFF for v in values],
        "source": source, "evidence_refs": list(evidence_refs),
    }
    if fields:
        d["fields"] = fields
        d["record_count"] = len(values) // len(fields)
        d["record_stride"] = len(fields)
    if notes:
        d["semantics"] = notes
    return d


def add_table(ir, tables_dir: Path, table_id: str, values, source: str, evidence, fields=None, notes=None):
    doc = table_doc(table_id, values, source, evidence, fields=fields, notes=notes)
    fname = table_id.replace("table.", "") + ".json"
    jwrite(tables_dir / fname, doc)
    entry = {"id": table_id, "path": f"assets/tables/{fname}", "format": "json_object_with_values_array",
             "element_type": "u8", "length": len(doc["values"]), "evidence": list(evidence)}
    ir["resources"]["tables"] = [t for t in ir["resources"]["tables"] if t["id"] != table_id]
    ir["resources"]["tables"].append(entry)
    return doc["values"]


def build_new_assets(ir, banks):
    tables_dir = ASSETS / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    t13_records = list(rx.bank_read(banks, 15, 0xF599, 640))
    add_table(ir, tables_dir, "table.t13_records", t13_records, "ROM fixed bank $F599 (64 records x 10 bytes)",
              ["fixed:$F599-$F81E", "bank0:$8BC0-$8C2C byte6 handler index", "bank0:$882D-$888A new-game compact copy"],
              fields=["room", "world_x_lo", "world_x_hi", "screen_y", "b4", "b5", "handler_index", "b7", "b8", "flag_index"])
    door = list(rx.bank_read(banks, 0, 0xA5D4, 31 * 13))
    add_table(ir, tables_dir, "table.t13_door_transitions", door, "ROM bank 0 $A5D4 (31 x 13-byte door table)",
              ["bank0:$8C80-$8CF1 item handler 1", "bank0:$A54D-$A5D3 scripted transition scan"],
              fields=["trigger_x_lo", "trigger_x_hi", "trigger_y", "room", "spawn_x_lo", "spawn_x_hi", "spawn_y",
                      "spawn_room", "flag_index", "tile_x", "tile_y", "tile1", "tile2"])
    nest = list(rx.bank_read(banks, 0, 0xB344, 90))
    add_table(ir, tables_dir, "table.b43f_nest_descriptors", nest, "ROM bank 0 $B344 (15 x 6-byte nest descriptors)",
              ["bank0:$B344-$B39D", "bank0:$B39E-$B3D9 pointer table (palindromic 1..15/16..30)",
               "evidence:phase14/evidence/b43f_branch_ledger.json#tables"],
              fields=["x_offset", "y1", "dx1", "y2", "dx2", "y3"])
    masks = list(rx.bank_read(banks, 0, 0xB3DA, 8))
    add_table(ir, tables_dir, "table.b43f_stage_masks", masks, "ROM bank 0 $B3DA (8 stage masks)",
              ["bank0:$B3DA-$B3E1", "evidence:phase14/evidence/b43f_branch_ledger.json#tables"])
    egg_motion = list(rx.bank_read(banks, 0, 0xB7E2, 8))
    add_table(ir, tables_dir, "table.b43f_egg_motion", egg_motion, "ROM bank 0 $B7E2 (4 reachable motion pairs)",
              ["bank0:$B7E2-$B7E9", "evidence:phase14/evidence/b43f_branch_ledger.json#tables"],
              fields=["dx_byte", "dy_byte"])
    fc11 = list(rx.bank_read(banks, 3, 0xBA32, 30))
    add_table(ir, tables_dir, "table.fc11_digit_masks", fc11, "ROM bank 3 $BA32 (10 digits x 3 row masks)",
              ["bank3:$BA32-$BA4F", "bank3:$B9D8-$BA31 digit draw routine"],
              fields=["row0_mask", "row1_mask", "row2_mask"])
    cm_attr = list(rx.bank_read(banks, 0, 0xBB7A, 4))
    add_table(ir, tables_dir, "table.control_machine_attrs", cm_attr, "ROM bank 0 $BB7A (4 cyclic attributes)",
              ["bank0:$BAFC-$BB79", "bank0:$BB7A-$BB7D"])
    e03b = list(rx.bank_read(banks, 15, 0xE03B, 8))
    add_table(ir, tables_dir, "table.collision_mask_e03b", e03b, "ROM fixed bank $E03B (bit mask table)",
              ["fixed:$E03B-$E042", "evidence:phase13-static/evidence/collision_evidence.json"])
    c200 = list(rx.bank_read(banks, 15, 0xC200, 256))
    add_table(ir, tables_dir, "table.collision_group_c200", c200, "ROM fixed bank $C200 ($C200[i] = i >> 3)",
              ["fixed:$C200-$C2FF", "evidence:phase13-static/evidence/collision_evidence.json"])
    for tag, meta, rid in (("room11", "room11_metadata.json", 17), ("room2d", "room2d_metadata.json", 45),
                           ("room2e", "room2e_metadata.json", 46), ("room2f", "room2f_metadata.json", 47)):
        m = json.loads((SRC_ASSETS / "metadata" / meta).read_text(encoding="utf-8"))
        aux_ptr = int(m["header"]["aux_pointer_1"].replace("$", ""), 16)
        aux = list(rx.bank_read(banks, 1, aux_ptr, 32))
        add_table(ir, tables_dir, f"table.{tag}_aux", aux,
                  f"ROM bank 1 {m['header']['aux_pointer_1']} (room 0x{rid:02X} collision aux, 32 bytes)",
                  [f"phase13:{tag} collision", "fixed:$DFE0-$E03A"],
                  notes="solid = aux[tile >> 3] & (0x80 >> (tile & 7))")

    # stage draw table: 30 stages x 25 bytes from the Stage A ledger
    ledger = json.loads(B43F_LEDGER.read_text(encoding="utf-8"))
    stage_draws = []
    for st in ledger["stage_table"]:
        for d in st["nest_draws"]:
            wx = int(d["world_x"])
            stage_draws += [wx & 0xFF, (wx >> 8) & 0xFF, int(d["y"]) & 0xFF]
        for key in ("egg_cluster_draws_timer_nonzero", "egg_cluster_draws_timer_zero"):
            for d in st[key]:
                wx = int(d["world_x"])
                tile = int(str(d["tile"]), 16) if isinstance(d["tile"], str) else int(d["tile"])
                stage_draws += [tile & 0xFF, wx & 0xFF, (wx >> 8) & 0xFF, int(d["y"]) & 0xFF]
    assert len(stage_draws) == 750
    add_table(ir, tables_dir, "table.b43f_stage_draws", stage_draws,
              "ROM bank 0 $B3E2 stage table + $B344 nest descriptors; per-stage draw list from ledger",
              ["bank0:$B3E2-$B417", "bank0:$B5D8-$B721", "evidence:phase14/evidence/b43f_branch_ledger.json#stage_table"],
              fields=["nest3_xyz(9)", "egg_nz_tile_xy_xy(8)", "egg_z_tile_xy_xy(8)"])

    # metasprite descriptors asset (121 descriptors, 431 sub-descriptors, 1047 sprites)
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    descs = []
    for d in inv["descriptors"]:
        subs = []
        for s in d["subdescriptors"]:
            subs.append({
                "flags": int(s["flags"]),
                "attr": int(s.get("attr_bits_7_6_1_0", int(s["flags"]) & 0xC3)),
                "columns": int(s["columns"]),
                "rows": int(s["rows"]),
                "tiles_row_major": [int(t) for t in s["tiles_row_major"]],
                "x_offset": int(s["x_offset"]),
                "y_offset": int(s["y_offset"]),
                "x_step": int(s["x_step"]),
                "y_step": int(s["y_step"]),
                "v_flip": bool(s.get("v_flip_bit7", False)),
                "h_flip": bool(s.get("h_flip_bit6", False)),
                "tile_source": s.get("tile_source"),
                "shape_pointer": s.get("shape_pointer"),
            })
        descs.append({
            "index": int(d["index"]), "index_hex": d["index_hex"], "pointer": d["pointer"],
            "total_sprites": int(d.get("total_sprites", sum(len(x["tiles_row_major"]) for x in subs))),
            "stream_bytes": int(d.get("stream_bytes", 0)),
            "subdescriptors": subs,
        })
    ms_doc = {
        "format": "game_ir_metasprite_descriptors_v1",
        "table_cpu": inv["pointer_table"].get("cpu", "$E383"),
        "descriptor_count": len(descs),
        "total_subdescriptors": sum(len(d["subdescriptors"]) for d in descs),
        "total_sprites": sum(d["total_sprites"] for d in descs),
        "source_evidence": "evidence/phase14/evidence/metasprite_descriptor_inventory.json",
        "source_rom_sha256": ROM_SHA,
        "descriptors": descs,
    }
    ms_path = ASSETS / "metasprite/metasprite_descriptors.json"
    jwrite(ms_path, ms_doc)
    ms_entry = {
        "id": "metasprite.descriptors_E383", "path": "assets/metasprite/metasprite_descriptors.json",
        "format": "game_ir_metasprite_descriptors_v1", "table_cpu": "$E383",
        "descriptor_count": len(descs), "sha256": sha256_file(ms_path), "byte_length": ms_path.stat().st_size,
        "evidence": ["fixed:$E383-$E474 pointer table", "fixed:$D63F-$D7BE draw routine",
                     "evidence:phase14/evidence/metasprite_descriptor_inventory.json",
                     "evidence:phase14/reports/METASPRITE_ANALYSIS.md"],
        "notes": "121 descriptors / 431 sub-descriptors / 1047 sprites expanded from ROM stream decoding; gameplay table $E383.",
    }
    ir["resources"]["metasprite_descriptors"] = [ms_entry]

    # item-use handler table asset ($8C3D 32-entry jump table + 64-byte record->handler map)
    jump_raw = rx.bank_read(banks, 0, 0x8C3D, 64)
    jump = [jump_raw[i] | (jump_raw[i + 1] << 8) for i in range(0, 64, 2)]
    rec_handler = [t13_records[r * 10 + 6] for r in range(64)]
    assert all(0 <= h <= 31 for h in rec_handler)
    ht_doc = {
        "format": "game_ir_t13_handler_map_v1",
        "record_pointer_cpu": "$F599", "record_count": 64, "record_stride": 10,
        "handler_byte_offset": 6, "handler_table_cpu": "$8C3D", "entry_count": 32,
        "handler_jump_table": [f"${a:04X}" for a in jump],
        "record_handler_map": rec_handler,
        "handler_use_counts": {str(i): rec_handler.count(i) for i in range(32)},
        "table_end_check": {"bytes_after_table_hex": rx.bank_read(banks, 0, 0x8C7D, 4).hex(),
                            "note": "$8C7D = 4C B8 EF (JMP $EFB8 room-script return trampoline); $8C80 = handler 1 prologue"},
        "evidence": ["fixed:$F599-$F81E T13 records stride 10", "bank0:$8BC0-$8C2C dispatch",
                     "bank0:$8C3D-$8C7C 32-entry jump table"],
    }
    ht_path = ASSETS / "items/t13_handler_map.json"
    jwrite(ht_path, ht_doc)
    ir["resources"]["item_use_handler_table"] = [{
        "id": "item_use_handler_table.t13", "path": "assets/items/t13_handler_map.json",
        "format": "game_ir_t13_handler_map_v1", "record_count": 64, "record_pointer_cpu": "$F599",
        "handler_table_cpu": "$8C3D", "handler_record_stride": 10, "handler_byte_offset": 6,
        "handler_jump_table_cpu": "$8C3D", "entry_count": 32, "sha256": sha256_file(ht_path),
        "byte_length": ht_path.stat().st_size,
        "evidence": ht_doc["evidence"],
    }]
    ir["resources"]["item_use_handlers"] = build_handlers(t13_records)
    return t13_records


def canonical_t02_vars(ir):
    """Replace per-room T02 state variable names with t02.state_04E5..04F6."""
    rename = {}
    new_vars = []
    canonical_desc = {
        0x04E5: "T02 RAM state $04E5 (cell 0; frame/init state pointer base)",
        0x04E6: "T02 RAM state $04E6 (cell 1)",
        0x04E7: "T02 RAM state $04E7 (cell 2)",
        0x04E8: "T02 RAM state $04E8 (cell 3)",
        0x04E9: "T02 RAM state $04E9 (cell 4; room 0x11 h6 p5 frame state / init pass target)",
        0x04EA: "T02 RAM state $04EA (cell 5)",
        0x04EB: "T02 RAM state $04EB (cell 6)",
        0x04EC: "T02 RAM state $04EC (cell 7)",
        0x04ED: "T02 RAM state $04ED (cell 8)",
        0x04EE: "T02 RAM state $04EE (cell 9)",
        0x04EF: "T02 RAM state $04EF (cell 10)",
        0x04F0: "T02 RAM state $04F0 (cell 11)",
        0x04F1: "T02 RAM state $04F1 (cell 12)",
        0x04F2: "T02 RAM state $04F2 (cell 13)",
        0x04F3: "T02 RAM state $04F3 (cell 14)",
        0x04F4: "T02 RAM state $04F4 (cell 15)",
        0x04F5: "T02 RAM state $04F5 (cell 16)",
        0x04F6: "T02 RAM state $04F6 (cell 17)",
    }
    for v in ir["state"]["variables"]:
        ram = v.get("ram_address")
        if ram and ram.startswith("$04") and 0x04E5 <= int(ram[1:], 16) <= 0x04F6:
            addr = int(ram[1:], 16)
            new_id = f"t02.state_{addr:04X}"
            rename[v["id"]] = new_id
            new_vars.append(vdef(new_id, "u8", int(v["init"]), canonical_desc[addr] + " (canonical v0.13 cell)",
                                 ["bank1:$8650-$86CD T02 shared state pointer $D5/$D6 = $04E5",
                                  "bank1:$919E/$95D5/$9734/$9991/$9ADA/$9C51/$9F13 handlers",
                                  "bank1:$9FA9+4 init pass (ptr advances for h6/h8)"], ram, scope="scene"))
        else:
            new_vars.append(v)
    ir["state"]["variables"] = new_vars
    # scrub reversed rename in case an old id equals a new id (cannot happen)
    ir["scenes"] = replace_exact_strings(ir["scenes"], rename)
    ir["behaviors"] = replace_exact_strings(ir["behaviors"], rename)
    ir["rendering"] = replace_exact_strings(ir["rendering"], rename)
    return rename


def boot_room0_slot_state(t13_records):
    """$888D load-completion effect for the initial room 0 at boot (capture frame 899 state)."""
    recs = [[t13_records[r * 10 + k] for k in range(5)] for r in range(64)]
    slots = [[0] * 5 for _ in range(10)]
    state = {"tile_base": 0xD7, "slot_counter": 0}

    def place(rec, slot, copy_slot):
        if state["tile_base"] >= 0xFD:
            return
        recs[rec][4] = slot & 0xFF
        if copy_slot and rec != 0 and slot < 10:
            for k in range(1, 5):
                slots[slot][k - 1] = recs[rec][k]
            slots[slot][4] = rec
        state["slot_counter"] = (slot + 1) & 0xFF
        state["tile_base"] = (state["tile_base"] + 4) & 0xFF

    recs[0][3] = 0
    place(0, 0, False)
    for x in (1, 2, 3):
        recs[0][3] = 0
        place(0, x, False)
    for r in range(64):
        if state["slot_counter"] >= 10 or state["tile_base"] >= 0xFD:
            break
        if recs[r][0] == 0 and recs[r][3] != 0:
            place(r, state["slot_counter"], True)
    return recs, slots


def build() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if ASSETS.exists():
        # rewrite the asset tree from the preserved phase-13 assets (additive new files added below)
        shutil.copytree(SRC_ASSETS, ASSETS, dirs_exist_ok=True)
    else:
        shutil.copytree(SRC_ASSETS, ASSETS)

    rom = rx.load_rom(REPO_ROOT)
    banks = rx.prg_banks(rom)

    ir = build_phase13.build()
    ir["ir_version"] = "0.13.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — Complete Game Reconstruction (Phase 14)"
    ir["project"]["reconstruction"].update({
        "phase": 14,
        "slice_id": "phase14_complete_reconstruction",
        "name": ("Game IR v0.13.0 final integration: rooms 0/0x0E/0x0D/0x0F/0x11/0x2D/0x2E/0x2F, exact frame order, "
                 "shared scratch, collision vs PPU separation, $B43F, $D63F, meter/death, mine lifts, item-use table"),
        "generator": "tools/game_ir/build_phase14.py",
        "ir_status": "verified_extension",
    })

    # ------------------------------------------------------------------ assets/tables
    t13_records = build_new_assets(ir, banks)
    boot_compact, boot_slots = boot_room0_slot_state(t13_records)

    # ------------------------------------------------------------------ canonical T02 vars
    canonical_t02_vars(ir)

    # ------------------------------------------------------------------ variables
    vars_ = ir["state"]["variables"]
    have = {v["id"]: v for v in vars_}

    def add_var(d):
        if d["id"] in have:
            return False
        vars_.append(d)
        have[d["id"]] = d
        return True

    # new secret.popup_value init = capture frame 899 value ($FA = 250 from $F920)
    scratch_ids = []
    for a in range(0x0517, 0x0517 + 24):
        vid = f"scratch.{a:04X}"
        scratch_ids.append(vid)
        add_var(vdef(vid, "u8", 0, f"Shared room scratch byte ${a:04X} (cleared at every room entry by bank-0 $8782).",
                     ["bank0:$8782-$87A0", "evidence:phase14/evidence/shared_scratch_analysis.json"], f"${a:04X}",
                     scope="room", persistence="reset_cleared"))
    add_var(vdef("script.flag_03c5", "u8", 0,
                 "Gate/spawn flag ($03C5) read by bank-8 $B9FA and $F328 saturation ($03C5==$80 increments $03D9).",
                 ["bank8:$B9FA-$BA78", "fixed:$F328-$F373"], "$03C5", persistence="reset_cleared"))
    add_var(vdef("player.life_count", "u8", 2,
                 "Lives/death counter ($94). $8001 sets 2 (or 3 when ($0D&$EF)==$22); $D365 DEC; $FF -> game over.",
                 ["bank0:$8001-$801E", "bank0:$D365-$D3A0", "bank0:$8162-$8189", "evidence:phase14/evidence/death_reset_analysis.json"],
                 "$0094", persistence="reset_preserved"))
    add_var(vdef("system.script_mode_8e", "u8", 0,
                 "Pause/runtime-script flag ($8E): gates NMI $48 increment, $DD49 cursor reset, $F374 meter tick and $FC11.",
                 ["fixed:$D49D-$D4A1", "fixed:$F209-$F20F", "fixed:$FC11-$FC13"], "$008E"))
    add_var(vdef("system.dialog_mode_9a", "u8", 0,
                 "Dialog/menu flag ($9A): gates $F374 meter tick ($F374 returns when nonzero); set $E129/$EEC0, cleared $E184/$804A.",
                 ["fixed:$F374-$F378", "bank0:$8001-$804A"], "$009A"))
    add_var(vdef("secret.cooldown", "u8", 0,
                 "Hidden-secret scan cooldown ($0590) gating the $EF88 scan; conditional $98 write in $CFC6 is STATIC_ONLY.",
                 ["fixed:$EF88-$EF9C", "fixed:$CFC6-$CFDA"], "$0590"))
    add_var(vdef("secret.popup_tile", "u8", 0,
                 "Celebration popup tile ($058B) = $4F set at hidden-secret pickup ($FBEE).",
                 ["fixed:$FBEE-$FBF0", "bank3:$BA01-$BA04"], "$058B"))
    add_var(vdef("secret.popup_x", "u8", 0,
                 "Celebration popup X anchor ($EF): pickup sets (A2+$F8); bank-3 $B907-$B913 drifts +/-1 toward $80.",
                 ["fixed:$FBFA-$FBFF", "bank3:$B907-$B913"], "$00EF"))
    add_var(vdef("secret.popup_y", "u8", 0,
                 "Celebration popup Y anchor ($F0): pickup sets (A3+$EE); bank-3 $B915-$B92B steps by $F1.",
                 ["fixed:$FBF3-$FBF8", "bank3:$B915-$B92B"], "$00F0"))
    add_var(vdef("secret.popup_step", "u8", 0,
                 "Celebration popup Y step ($F1): $FF when A3<$50 else 1.",
                 ["fixed:$FC06-$FC0F", "bank3:$B915-$B92B"], "$00F1"))
    add_var(vdef("secret.popup_value", "u8", 250,
                 "Celebration popup digit source ($0770); new-game $F92A writes $FA (250).",
                 ["fixed:$F92A-$F92C", "fixed:$F20B-$F20D", "bank3:$B93A-$B959"], "$0770"))
    add_var(vdef("progress.retry_counter_03d9", "u8", 0,
                 "Saturation retry counter ($03D9): incremented & 7 in $F353 when $03C5==$80; read by $B9FA odd-frame meter gate.",
                 ["fixed:$F34C-$F35B", "bank8:$BA38-$BA69"], "$03D9"))
    add_var(vdef("queue.display_slot_offset", "u8", 0,
                 "Thrown-item display slot offset ($0721) = 5*queue slot index; written at $8C19; used by $8C30.",
                 ["bank0:$8BD1-$8BDA", "bank0:$8C19", "bank0:$8C30-$8C3C"], "$0721"))
    add_var(vdef("ppu.tile_queue_count", "u8", 0,
                 "Abstract pending $9754 dynamic tile update queue count (presentation-only, ephemeral).",
                 ["fixed:$9754-$976B", "fixed:$976C-$97F2", "evidence:phase13-static/evidence/collision_evidence.json"],
                 None, ephemeral=True))
    add_var(vdef("ppu.tile_queue_consumed", "u8", 0,
                 "Per-tick $976C consumed dynamic tile update count (presentation-only, ephemeral).",
                 ["fixed:$976C-$97F2"], None, ephemeral=True))
    add_var(vdef("tmp.hi", "u8", 0, "Ephemeral high-byte temp for Phase 14 ops.", ["tools/game_ir/build_phase14.py"], None, ephemeral=True))
    add_var(vdef("tmp.lo", "u8", 0, "Ephemeral low-byte temp for Phase 14 ops.", ["tools/game_ir/build_phase14.py"], None, ephemeral=True))
    for i in range(1, 8):
        add_var(vdef(f"progress.visited_flag{i}", "u8", 0,
                     f"Scripted door visited flag byte {i} (${0x073D + i:04X}); set by item handler 1 with record byte9={i}.",
                     ["bank0:$8C80-$8CF1", "fixed:$A5D4-$A5E0"], f"${0x073D + i:04X}"))
    # persistent item-use effect flag variables (non-target rooms; used by handler descriptors)
    for vid, addr, desc in [
        ("item.flag_03C3", 0x03C3, "Handler 5 one-ton weight guard/counter ($03C3)."),
        ("item.flag_03D7", 0x03D7, "Respawn special-path gate ($03D7) read by $818D."),
        ("item.flag_00F8", 0x00F8, "Handler 18 pickaxe flag ($F8)."),
        ("item.flag_00F9", 0x00F9, "Handler 9 chicken flag ($F9)."),
        ("item.flag_00FC", 0x00FC, "Handler 9 chicken gate ($FC != $FF)."),
        ("item.flag_0722", 0x0722, "Handler 15 portcullis winch flag ($0722)."),
        ("item.flag_0724", 0x0724, "Handler 11 frog flag ($0724)."),
        ("item.flag_0725", 0x0725, "Handler 19 cow/coin flag ($0725)."),
        ("item.flag_0727", 0x0727, "Handler 10 chest flag ($0727)."),
        ("item.flag_072E", 0x072E, "Handler 14 medicine flag ($072E)."),
        ("item.flag_0731", 0x0731, "Handler 24 cymbals flag ($0731)."),
        ("item.flag_073C", 0x073C, "Handler 13 rug flag ($073C)."),
        ("item.flag_0745", 0x0745, "Handler 22 Pogie flag ($0745)."),
    ]:
        add_var(vdef(vid, "u8", 0, desc, ["bank0:item-use handler bodies ($8C80-$BACC)", "evidence:phase13-static/evidence/item_use_handlers.json"],
                     f"${addr:04X}"))

    # display slots (10 x 5 bytes at $059B-$05CC) and compact T13 records (64 x 5 bytes at $05CD-$070C)
    display_slot_vars = []
    for k in range(10):
        for j, fld in enumerate(("x_lo", "x_hi", "y", "aux", "record")):
            vid = f"item_display.slot{k}.{fld}"
            display_slot_vars.append(vid)
            add_var(vdef(vid, "u8", int(boot_slots[k][j]),
                         f"Thrown-item/T13 display slot {k} field {fld} (${0x059B + 5 * k + j:04X}).",
                         ["bank0:$888D-$8965", "bank0:$8920-$8965", "bank0:$89CC-$8A62", "bank0:$8BC0-$8C2C"],
                         f"${0x059B + 5 * k + j:04X}"))
    compact_vars = []
    for r in range(64):
        b = boot_compact[r]
        for j in range(5):
            vid = f"t13.record_{r:02d}_active" if j == 3 else f"t13.compact_{r:02d}_b{j}"
            compact_vars.append(vid)
            ram = f"${0x05CD + 5 * r + j:04X}"
            desc = (f"Compact T13 record {r} byte {j} (${0x05CD + 5 * r + j:04X}); new-game copy of ROM record bytes 0..4 via $882D.")
            ev = ["bank0:$882D-$8864", "bank0:$F8B5-$F8E5", "bank0:$8BC0-$8C2C", "fixed:$F599-$F81E"]
            if vid in have:
                # keep existing id/ram, refresh init and metadata
                v = have[vid]
                v["init"] = int(b[j]) if j < 5 else 0
                v["description"] = desc
                v["evidence"] = ev
                if "ram_address" not in v:
                    v["ram_address"] = ram
            else:
                add_var(vdef(vid, "u8", int(b[j]) if j < 5 else 0, desc, ev, ram))

    # ------------------------------------------------------------------ procedures: tick / NMI
    procs = ir["behaviors"]["procedures"]
    fc11_ins = {
        "op": "fc11_tick", "script_mode_var": "system.script_mode_8e", "popup_var": "secret.popup",
        "frame_var": "frame", "cursor_var": "oam.cursor", "popup_tile_var": "secret.popup_tile",
        "popup_x_var": "secret.popup_x", "popup_y_var": "secret.popup_y",
        "popup_step_var": "secret.popup_step", "popup_value_var": "secret.popup_value",
        "mask_table": "table.fc11_digit_masks", "wrap_value": 0x96, "max_stride": 7,
        "digit_thresholds": [100, 10, 1], "row_count": 3, "col_count": 5, "attr_base": 0x10,
        "cursor_limit_rule": "wrap_to_zero_stops", "emit_event": "oam.fc11_draw",
    }
    camera_sync_ins = {
        "op": "camera_sync", "ring_col_var": "scroll.ring_col", "map_col_var": "scroll.map_col",
        "fine_var": "scroll.fine", "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
    }
    ppu_consume_ins = {
        "op": "ppu_tile_queue_tick", "queue_count_var": "ppu.tile_queue_count",
        "consumed_count_var": "ppu.tile_queue_consumed", "emit_event": "ppu.tile_update_consumed",
    }
    vblank_ins = {
        "op": "vblank_wait_tick", "popup_var": "secret.popup", "cooldown_var": "secret.cooldown",
        "cooldown_value": 0x98, "enable_cooldown_write": False,
    }
    room_entry_cfg = {
        "scratch_vars": list(scratch_ids), "decor_state_var": "script.decor_state_b1",
        "decor_state_value": 0xFA, "submode_var": "player.submode", "popup_var": "secret.popup",
    }
    dead_emit = lambda: {"op": "emit", "event": "oam.cursor_reset", "values": {}}
    nmi_steps = [
        {"op": "if",
         "cond": c_all(cmp8(var("system.script_mode_8e"), "eq", lit(0)),
                       cmp8(var("scene.loading"), "eq", lit(0)),
                       cmp8(var("loader.exit_resume"), "eq", lit(0))),
         "then": [{"op": "add", "target": "frame", "value": lit(1), "width": 8}]},
        {"op": "if", "cond": cmp8(var("system.script_mode_8e"), "eq", lit(0)),
         "then": [
             {"op": "set", "target": "oam.cursor", "value": lit(72)},
             {"op": "set", "target": "player.sprite_count", "value": lit(0)},
             {"op": "if", "cond": cmp8(var("system.dialog_mode_9a"), "eq", lit(0)),
              "then": [{"op": "call", "process": "meter_tick"}]},
         ]},
    ]
    old_nmi = procs["nmi_tick"]["steps"]
    # keep the two audio ticks from the previous nmi_tick
    nmi_steps += [copy.deepcopy(st) for st in old_nmi if st.get("op") in ("audio_deferred_song_tick", "audio_driver_tick")]
    procs["nmi_tick"] = {
        "description": ("NMI tick (fixed $D427-$D4E9): sole owner of the gameplay frame counter 'frame' ($0048), incremented "
                        "once when system.script_mode_8e==0 and scene.loading==0 and loader.exit_resume==0; when $8E==0 "
                        "resets oam.cursor to literal 72 ($DD49), clears player.sprite_count, runs meter_tick gated by "
                        "system.dialog_mode_9a==0 ($F374), audio deferred song tick and audio driver tick."),
        "steps": nmi_steps,
        "evidence": ["fixed:$D427-$D4E9", "fixed:$DD49-$DD5B", "fixed:$F374-$F378", "design:GAME_IR_V0_13_DESIGN.md#3.1.1"],
    }
    skip_cond = c_any(
        c_all(cmp8(var("loader.exit_resume"), "ne", lit(0)), cmp8(var("loader.nmi_skip"), "ne", lit(0))),
        c_all(cmp8(var("scene.loading"), "ne", lit(0)), cmp8(var("loader.audio_pause_left"), "ne", lit(0)),
              cmp8(var("scene.load_ticks_left"), "eq", var("loader.audio_pause_left"))),
    )
    tick_steps = [
        {"op": "if", "cond": skip_cond, "then": [], "else": [{"op": "call", "process": "nmi_tick"}]},
        {"op": "if", "cond": cmp8(var("scene.loading"), "ne", lit(0)),
         "then": [{"op": "call", "process": "scene_load_step"}],
         "else": [
             {"op": "if", "cond": cmp8(var("loader.exit_resume"), "ne", lit(0)),
              "then": [{"op": "set", "target": "loader.exit_resume", "value": lit(0)},
                       {"op": "set", "target": "loader.nmi_skip", "value": lit(0)}],
              "else": [
                  {"op": "sample_input", "target": "input_raw"},
                  {"op": "call", "process": "scroll_follow"},
                  {"op": "call", "process": "player_update"},
                  {"op": "if", "cond": cmp8(var("scene.loading"), "ne", lit(0)), "then": [{"op": "return"}]},
              ]},
             {"op": "set", "target": "tmp.a", "value": var("frame")},
             {"op": "and", "target": "tmp.a", "value": lit(1), "width": 8},
             {"op": "if", "cond": cmp8(var("tmp.a"), "eq", lit(0)), "then": [copy.deepcopy(fc11_ins)]},
             {"op": "call", "process": "hidden_secrets"},
             copy.deepcopy(camera_sync_ins),
             {"op": "call", "process": "t02_dispatch"},
             {"op": "call", "process": "ambient_decor_tick"},
             {"op": "call", "process": "room_scripts"},
             {"op": "set", "target": "tmp.a", "value": var("frame")},
             {"op": "and", "target": "tmp.a", "value": lit(1), "width": 8},
             {"op": "if", "cond": cmp8(var("tmp.a"), "ne", lit(0)), "then": [copy.deepcopy(fc11_ins)]},
             {"op": "if", "cond": cmp8(var("player.life_count"), "eq", lit(0xFF)),
              "then": [{"op": "emit", "event": "game.over", "values": {"lives": var("player.life_count")}},
                       {"op": "return"}]},
             {"op": "call", "process": "inventory_and_use"},
             copy.deepcopy(ppu_consume_ins),
             copy.deepcopy(vblank_ins),
         ]},
    ]
    ir["behaviors"]["tick"] = tick_steps

    # ------------------------------------------------------------------ player_update / animation state
    def_ins = {
        "op": "death_respawn_tick", "mode_var": "player.mode", "grounded_var": "player.grounded",
        "anim_state_var": "player.anim_state", "anim_desired_var": "player.anim_desired",
        "anim_index_var": "player.anim_index", "submode_var": "player.submode", "accel_var": "accel",
        "dir_request_var": "dir.request", "fall_counter_var": "fall.counter",
        "pickup_pending_var": "pickup.pending", "world_x_var": "player.world_x",
        "screen_y_var": "player.screen_y", "checkpoint_world_x_lo_var": "saved.player_world_x_lo",
        "checkpoint_world_x_hi_var": "saved.player_world_x_hi", "checkpoint_screen_y_var": "saved.player_screen_y",
        "meter_value_var": "meter.value", "meter_display_var": "meter.display", "meter_timer_var": "meter.timer",
        "life_count_var": "player.life_count", "room_id_var": "scene.room_id",
        "song_table": "table.song_request_by_room", "song_request_var": "audio.driver.song_request",
        "desired_song_var": "audio.desired_song", "countdown_var": "audio.song_countdown",
        "reset_vars": ["player.control_invert", "script.flag_03c5", "player.mode", "meter.value",
                       "meter.display", "meter.timer", "player.lock", "player.b5", "player.submode",
                       "player.grounded", "player.anim_index", "player.anim_state", "player.air_frames",
                       "fall.counter"],
        "preserve_vars": ["elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                          "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled",
                          "script.lift.pos_y", "script.lift.mode", "script.lift.overlap"],
        "anim_request_proc": "request_animation_state", "loading_var": "scene.loading",
        "ticks_left_var": "scene.load_ticks_left", "emit_mode_event": "player.mode_changed",
        "emit_respawn_event": "player.respawn", "emit_game_over_event": "game.over",
        "room_entry_init": copy.deepcopy(room_entry_cfg),
    }
    pu_steps = procs["player_update"]["steps"]
    assert pu_steps[0].get("op") == "if" and pu_steps[0].get("cond", {}).get("left") == {"var": "player.mode"}
    pu_steps[0] = def_ins
    procs["player_update"]["description"] = (
        "Player update ($8130/$81F5-$8624): death_respawn_tick first ($8130 mode axis, $8162 respawn), then "
        "animation_step, control conditions, input/movement/collision/lift, sync, stun, player OAM, exit check. "
        "v0.13: mode != 0 is modelled (no unresolved early return); input reading gated by player.mode==0 as in $85D2.")

    procs["request_animation_state"] = {
        "description": ("$D0C8 animation state request: early return when A == $A6; when $AA != 0 blocks 0/$0A, "
                        "maps non-7/9 requests to 8 (submode) or 6 (grounded, $B5=6) or keeps the request when airborne; "
                        "pickup-pending override ($AC!=0 && $03D3!=0 && $03CC==0 -> $D0=$CF=$03D3=$B6=$B7=0, A=$1C); "
                        "stores $A5=$A6=A, $A9=0 and steps the animation ($D12E)."),
        "steps": [
            {"op": "if", "cond": cmp8(var("tmp.arg_state"), "eq", var("player.anim_desired")), "then": [{"op": "return"}]},
            {"op": "if", "cond": cmp8(var("player.mode"), "ne", lit(0)),
             "then": [
                 {"op": "if", "cond": c_any(cmp8(var("tmp.arg_state"), "eq", lit(0)),
                                            cmp8(var("tmp.arg_state"), "eq", lit(0x0A))),
                  "then": [{"op": "return"}]},
                 {"op": "if", "cond": c_not(c_any(cmp8(var("tmp.arg_state"), "eq", lit(7)),
                                                 cmp8(var("tmp.arg_state"), "eq", lit(9)))),
                  "then": [
                      {"op": "if", "cond": cmp8(var("player.submode"), "ne", lit(0)),
                       "then": [{"op": "set", "target": "tmp.arg_state", "value": lit(8)}],
                       "else": [
                           {"op": "if", "cond": cmp8(var("player.grounded"), "ne", lit(0)),
                            "then": [{"op": "set", "target": "player.b5", "value": lit(6)},
                                     {"op": "set", "target": "tmp.arg_state", "value": lit(6)}]},
                       ]},
                  ]},
             ]},
            {"op": "call", "process": "set_animation_state"},
        ],
        "evidence": ["fixed:$D0C8-$D14E", "fixed:$D151-$D200 animation script pointer table",
                     "design:GAME_IR_V0_13_DESIGN.md#6.5"],
    }
    procs["set_animation_state"] = {
        "description": ("Shared $D0DA tail: pickup-pending override ($AC!=0 && $03D3!=0 && $03CC==0 -> "
                        "$D0=$CF=$03D3=$B6=$B7=0, A=$1C), stores $A5=$A6=A, $A9=0 and executes $D12E animation_step. "
                        "Called by $D0C8 and by animation scripts ($D12E)."),
        "steps": [
            {"op": "if", "cond": c_all(cmp8(var("player.grounded"), "ne", lit(0)),
                                       cmp8(var("pickup.pending"), "ne", lit(0)),
                                       cmp8(var("fall.counter"), "eq", lit(0))),
             "then": [
                 {"op": "set", "target": "dir.request", "value": lit(0)},
                 {"op": "set", "target": "accel", "value": lit(0)},
                 {"op": "set", "target": "pickup.pending", "value": lit(0)},
                 {"op": "set", "target": "input.left", "value": lit(0)},
                 {"op": "set", "target": "input.right", "value": lit(0)},
                 {"op": "set", "target": "tmp.arg_state", "value": lit(0x1C)},
             ]},
            {"op": "set", "target": "player.anim_state", "value": var("tmp.arg_state")},
            {"op": "set", "target": "player.anim_desired", "value": var("tmp.arg_state")},
            {"op": "set", "target": "player.anim_index", "value": lit(0)},
            {"op": "call", "process": "animation_step"},
        ],
        "evidence": ["fixed:$D0FA-$D117", "fixed:$D12E-$D14E"],
    }

    # oam_player_sprites stun draw ($D02C: extra metasprite 0x2E+((frame>>3)&3) when 03CC!=0 & A5>=21 & A3>=4)
    for st in walk_instructions(procs["player_update"]["steps"]):
        if st.get("op") == "oam_player_sprites":
            st["stun_draw"] = {"frame_base": 0x2E, "frame_shift": 3, "frame_mask": 3, "min_anim_state": 21,
                               "screen_y_min": 4, "screen_y_var": "player.screen_y",
                               "anim_state_var": "player.anim_state", "fall_counter_var": "fall.counter"}

    # ------------------------------------------------------------------ meter_tick gate
    mt = procs["meter_tick"]["steps"][0]
    mt["dialog_mode_var"] = "system.dialog_mode_9a"

    # ------------------------------------------------------------------ t02_dispatch
    t02_ins = procs["t02_dispatch"]["steps"][0]
    t02_ins.update({"dialog_mode_var": "system.dialog_mode_9a",
                    "retry_counter_var": "progress.retry_counter_03d9",
                    "retry_gate_var": "script.flag_03c5", "retry_gate_value": 0x80})

    # ------------------------------------------------------------------ room_scripts configs
    rs_ins = procs["room_scripts"]["steps"][0]
    rs_ins["display_slot_offset_var"] = "queue.display_slot_offset"
    rs_ins["display_slot_vars"] = list(display_slot_vars)
    rs_ins["compact_vars"] = list(compact_vars)
    rs_ins["t13_dialog_guard_var"] = "dialog.active"
    rs_ins["meter"].update({"dialog_mode_var": "system.dialog_mode_9a",
                            "retry_counter_var": "progress.retry_counter_03d9",
                            "retry_gate_var": "script.flag_03c5", "retry_gate_value": 0x80})
    rs_ins["bridge_animation"] = {
        "state_var": "mine.bridge_state", "cursor_var": "oam.cursor",
        "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
        "tile": 0x8D, "world_x_base": 0x0350, "attr": 2, "draw_enabled": True,
    }
    rs_ins["mine_cart_trigger"] = {
        "trigger_world_x_lt": 0x87, "counter_var": "mine.cart_counter", "cart_y_var": "mine.cart_screen_y",
        "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
        "start_counter": 0x68, "start_screen_y": 0x31, "release_counter": 4,
        "player_anim_state_var": "player.anim_state", "cursor_var": "oam.cursor",
        "metasprite_descriptor_table": "metasprite.descriptors_E383", "metasprite_descriptor_index": 0x36,
        "metasprite_world_x": 0x0068, "metasprite_y": 0x32,
        "grounded_var": "player.grounded", "air_frames_var": "player.air_frames",
    }
    rs_ins["dynamite_blast_sequence"] = {
        "state_var": "mine.dynamite_state", "room_world_x_hi": 6, "overlap_x": 0x063B, "overlap_y": 0x48,
        "overlap_half_x": 0x14, "overlap_half_y": 0x20, "trigger_sfx_id": 8,
        "trigger_sfx_resource": "audio.sfx_8", "blast_counter": 0x16,
        "player_anim_state_var": "player.anim_state", "cursor_var": "oam.cursor", "frame_var": "frame",
        "metasprite_descriptor_table": "metasprite.descriptors_E383", "metasprite_descriptor_index": 0x6A,
        "metasprite_world_x": 0x05EA, "metasprite_y": 0x30,
        "held_tile": 0x8D, "held_world_x": 0x05DC, "held_y": 0x2F, "held_attr": 1,
        "deferred_tile_updates": [{"tile": 0x48, "x": 0x2D, "y": 1}, {"tile": 0x53, "x": 0x2E, "y": 1}],
        "ppu_queue_count_var": "ppu.tile_queue_count", "deferred_emit_event": "ppu.tile_update_enqueued",
    }
    rs_ins["control_machine_draw"] = {
        "flag_var": "elevator.room2d_lift_enabled", "world_x": 0x03E8, "y": 0x88, "y_overlay": 0x7B,
        "tile_main": 0x92, "tile_overlay": 0x91, "attr_table": "table.control_machine_attrs",
        "cursor_var": "oam.cursor", "columns": 4,
    }
    rs_ins["b9fa_scratch_particles"] = {
        "scratch_vars": list(scratch_ids), "decor_state_var": "script.decor_state_b1",
        "flag_03c5_var": "script.flag_03c5", "player_screen_x_var": "player.screen_x",
        "player_screen_y_var": "player.screen_y", "player_mode_var": "player.mode",
        "submode_var": "player.submode", "player_world_x_var": "player.world_x",
        "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
        "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng",
        "cursor_var": "oam.cursor", "frame_var": "frame",
        "queue_b_vars": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
        "retry_counter_var": "progress.retry_counter_03d9", "b5_var": "player.b5",
        "meter": copy.deepcopy(rs_ins["meter"]),
    }
    rs_ins["b252_bonus_group"] = {
        "scratch_vars": list(scratch_ids), "player_world_x_var": "player.world_x",
        "player_screen_y_var": "player.screen_y", "left_x_var": "scroll.left_x",
        "left_x_hi_var": "scroll.left_x_hi", "frame_var": "frame",
        "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng",
        "cursor_var": "oam.cursor", "meter": copy.deepcopy(rs_ins["meter"]),
        "fall_counter_var": "fall.counter",
    }
    rs_ins["b129_bonus_group"] = {
        "scratch_vars": list(scratch_ids), "player_world_x_var": "player.world_x",
        "player_screen_y_var": "player.screen_y", "left_x_var": "scroll.left_x",
        "left_x_hi_var": "scroll.left_x_hi", "frame_var": "frame",
        "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng",
        "cursor_var": "oam.cursor", "meter": copy.deepcopy(rs_ins["meter"]),
        "meter_timer_var": "meter.timer", "fall_counter_var": "fall.counter",
    }
    rs_ins["dragon_egg_lair"] = {
        "scratch_vars": scratch_ids[:18], "stage_var": "scratch.051F", "mask_var": "scratch.0520",
        "egg_x": "scratch.0521", "egg_y": "scratch.0522", "egg_state": "scratch.0523",
        "flash_timer": "scratch.0524", "stun_var": "scratch.0525", "completion_latch": "scratch.0526",
        "completion_effective": "scratch.0527", "nest_screen_y": "scratch.0528",
        "player_world_x_var": "player.world_x", "player_screen_x_var": "player.screen_x",
        "player_screen_y_var": "player.screen_y", "player_anim_state_var": "player.anim_state",
        "player_anim_desired_var": "player.anim_desired", "player_grounded_var": "player.grounded",
        "player_vel_y_var": "player.vel_y", "player_air_frames_var": "player.air_frames",
        "player_mode_var": "player.mode", "pickup_pending_var": "pickup.pending",
        "fall_counter_var": "fall.counter", "dir_request_var": "dir.request",
        "dir_active_var": "dir.active", "accel_var": "accel", "frame_var": "frame",
        "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi", "cursor_var": "oam.cursor",
        "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng",
        "queue_b_vars": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
        "nest_descriptors_table": "table.b43f_nest_descriptors",
        "stage_draws_table": "table.b43f_stage_draws",
        "stage_masks_table": "table.b43f_stage_masks",
        "egg_motion_table": "table.b43f_egg_motion",
        "meter": copy.deepcopy(rs_ins["meter"]), "anim_request_proc": "request_animation_state",
        "entry_world_x_hi_min": 5, "cave_world_x_hi": 6, "cave_y_threshold": 0x10,
        "cave_y_mask_threshold": 0x40, "cave_latch_y_threshold": 0x70, "cave_mask_y_threshold": 0x20,
        "completion_world_x": 0x0670, "egg_records": [0x30, 0x31], "sfx_id": 4,
        "nest_world_x_base": 0x065C, "egg_screen_world_base": 0x055C,
        "egg_trigger_x_13": 0xF0, "egg_trigger_x_02": 0xF8,
        "egg_trigger_y_13": 0x64, "egg_trigger_y_02": 0x3C,
        "completion_draws": [
            {"helper": "D7DD", "tile": 0x60, "world_x": 1650, "y": 66, "attr": 3},
            {"helper": "D85A", "tile": 0x7C, "world_x": 1652, "y": 80, "attr": 0x43},
            {"helper": "D85A", "tile": 0xCF, "world_x": 1656, "y": 96, "attr": 0x43},
        ],
        "falling_egg_tile": 0x93, "stage_draw_bytes": 25,
    }
    procs["room_scripts"]["description"] += (" v0.13 Phase 14: exact bridge_animation/cart/dynamite draws, control_machine_draw, "
                                              "bank8_scratch_particles ($B9FA), bonus_entity_group_room11 ($B252), "
                                              "bonus_entity_group_room2f ($B129), dragon_egg_lair_effect ($B43F), shared scratch.")

    # ------------------------------------------------------------------ hidden_secrets
    hs_steps = procs["hidden_secrets"]["steps"]
    hs_ins = hs_steps[0]
    hs_ins.update({
        "increment_popup": False, "popup_tile_var": "secret.popup_tile", "popup_x_var": "secret.popup_x",
        "popup_y_var": "secret.popup_y", "popup_step_var": "secret.popup_step",
        "popup_value_var": "secret.popup_value", "popup_tile_value": 0x4F,
        "popup_x_offset": 0xF8, "popup_y_offset": 0xEE, "popup_clear_scratch_value": 1,
        "scratch_vars": list(scratch_ids), "song_request": 0x10,
    })
    procs["hidden_secrets"]["description"] = (
        "Bank-13 $B31F hidden-secret scan/draw (gameplay side): $0773 anim tick, per-room table scan, $FC53 "
        "availability check, $D7BF cursor +4 per visible secret, overlap + flag toggle, +10 score, SFX 20, popup "
        "start via $FBEE (tile $4F, x/y/step, popup=1, clear scratch when $0770==1, song request 16). Popup "
        "increment/wrap and celebration draw are now performed by fc11_tick ($FC11).")

    # ------------------------------------------------------------------ inventory_and_use: handler-table dispatch
    iu_steps = procs["inventory_and_use"]["steps"]
    found_item = [False]

    def patch_item_use(steps):
        for st in steps:
            if st.get("op") == "item_use_attempt":
                st.update({
                    "handler_table": "item_use_handler_table.t13",
                    "use_handler_descriptors": True,
                    "record_table": "table.t13_records",
                    "door_table": "table.t13_door_transitions",
                    "lift_table": "table.script_lift_rooms",
                    "compact_vars": list(compact_vars),
                    "display_slot_vars": list(display_slot_vars),
                    "display_slot_offset_var": "queue.display_slot_offset",
                    "queue_a3_var": "queue.a3",
                    "visited_flag_vars": [f"progress.visited_flag{i}" for i in range(8)],
                    "lift_flag_vars": ["script.special_flag_00", "script.special_flag_01", "script.special_flag_02",
                                       "script.special_flag_03", "script.special_flag_04",
                                       "elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                                       "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled"],
                    "trigger_y_var": "script.lift.pos_y",
                    "rope_record_index": 7,
                    "ppu_queue_count_var": "ppu.tile_queue_count",
                    "queue_b_vars": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
                    "queue_timer_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
                })
                found_item[0] = True
            for key in ("then", "else"):
                if isinstance(st.get(key), list):
                    patch_item_use(st[key])

    patch_item_use(iu_steps)
    assert found_item[0]
    procs["inventory_and_use"]["description"] = (
        "Post-script step $8AA4/$8BC0: inventory queue timers/shift ($8AA4) then, when player state $11/$A9==0/$F2==0, "
        "scripted door transition check ($A54D/$944A/$A199) or the generic record->handler dispatch "
        "($8BC0: SFX 12, timers=1, F2=1, display slot 5*$0595, compact record copy, ROM record byte6 -> 32-entry jump "
        "table $8C3D -> handler descriptors).")

    # ------------------------------------------------------------------ scene_load_step
    sls = procs["scene_load_step"]["steps"]
    for st in sls:
        if st.get("op") == "if":
            for sub in st.get("then", []):
                if sub.get("op") == "scene_load_save_reset":
                    sub["reset_queue_b"] = False
                if sub.get("op") == "load_complete_slot_init":
                    pass
    # insert load_complete_slot_init right after scene_load_save_reset inside the same then-list
    lci_ins = {
        "op": "load_complete_slot_init", "room_id_var": "scene.room_id",
        "queue_a_vars": ["queue.a0", "queue.a1", "queue.a2", "queue.a3"],
        "queue_b_vars": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
        "compact_vars": list(compact_vars), "display_slot_vars": list(display_slot_vars),
        "max_objects": 10, "emit_event": "scene.slot_init",
    }
    inserted = [False]

    def insert_after_save_reset(steps):
        for idx, st in enumerate(steps):
            if st.get("op") == "scene_load_save_reset":
                steps.insert(idx + 1, copy.deepcopy(lci_ins))
                inserted[0] = True
                return True
            for key in ("then", "else"):
                if isinstance(st.get(key), list) and insert_after_save_reset(st[key]):
                    return True
        return False

    insert_after_save_reset(sls)
    assert inserted[0]
    for st in sls:
        if st.get("op") == "if":
            for sub in st.get("then", []):
                if sub.get("op") == "t02_init_handlers":
                    sub["state_byte_vars"] = [f"t02.state_{a:04X}" for a in range(0x04E5, 0x04F7)]
    procs["scene_load_step"]["description"] += (" v0.13: canonical 18-cell T02 state list; load_complete_slot_init "
                                                "($888D display slot rebuild, queue a=[0,1,2,3], compact active clear); "
                                                "queue b preserved (reset_queue_b=false).")

    # ------------------------------------------------------------------ transitions: room_entry_init at commit
    sc_tr = procs["start_scene_transition"]["steps"]
    ins_idx = next(i for i, st in enumerate(sc_tr) if st.get("op") == "set" and st.get("target") == "secret.popup")
    sc_tr.insert(ins_idx + 1, {"op": "room_entry_init", **copy.deepcopy(room_entry_cfg)})
    procs["start_scene_transition"]["description"] += (" v0.13: room_entry_init ($8782 scratch clear, $B1=$FA, $AE=0, $076F=0) "
                                                        "at room change commit.")

    # ------------------------------------------------------------------ scenes: stream kinds, exit load ticks, rules, load config
    kind_remap = {
        "room11": {"bank8_presentation": "bank8_scratch_particles", "unmodeled_script_handler": "bonus_entity_group_room11",
                   "presentation_only": "control_machine_draw"},
        "room2d": {"bank8_presentation": "bank8_scratch_particles", "presentation_only": "control_machine_draw"},
        "room2e": {"unmodeled_script_handler": "dragon_egg_lair_effect"},
        "room2f": {"unmodeled_script_handler": "bonus_entity_group_room2f"},
    }
    room_tag = {17: "room11", 45: "room2d", 46: "room2e", 47: "room2f"}
    for sc in ir["scenes"]:
        rid = sc.get("room_id")
        tag = room_tag.get(rid)
        if tag:
            for e in sc.get("room_script_stream", {}).get("entries", []):
                if e["kind"] in kind_remap[tag]:
                    e["kind"] = kind_remap[tag][e["kind"]]
                if e["kind"] == "dragon_egg_lair_effect":
                    e["semantics"] = ("$B43F-$B7E1 dragon egg lair: entry skip $9D<5; completion scan/XOR; latch at world_x>=$0670; "
                                      "stage machine 1..$1E/RNG max 2 per frame; nest/egg cluster/falling egg draws; hit F328(15).")
                    e["presentation_only"] = False
                elif e["kind"] == "bonus_entity_group_room11":
                    e["semantics"] = ("$B252-$B33F six bonus entities in shared scratch ($0517-$052E 6x4 B): spawn RNG, displacement i-2, "
                                      "y bob, F81A overlap -> F328(5), $D7BF draw (+4 cursor).")
                    e["presentation_only"] = False
                elif e["kind"] == "bonus_entity_group_room2f":
                    e["semantics"] = ("$B129-$B24F six bonus entities in shared scratch: RNG spawn with rejection sampling, displacement, "
                                      "despawn, F81A overlap -> F328(8), $D7BF draw (+4 cursor).")
                    e["presentation_only"] = False
                elif e["kind"] == "control_machine_draw":
                    e["semantics"] = ("$BAFC-$BB79 control-machine draw: reads $0738; 2<=world_x_hi<5 draws 4 columns x $D7BF "
                                      "tile $92/$91, cursor +4 per drawn sprite.")
                    e["presentation_only"] = False
                elif e["kind"] == "bank8_scratch_particles":
                    e["semantics"] = ("$FC2B -> bank 8 $B9FA: $B9BF submode update + gate; scratch 8x3 particle slots; "
                                      "spawn 2 RNG calls when $03C5==0 && $AA==0; $D7BF draw; F328(1) retry branch.")
                    e["presentation_only"] = False
            # load config extras
            ld = sc.get("load")
            if isinstance(ld, dict):
                ld["room_entry_init"] = copy.deepcopy(room_entry_cfg)
                ld["skip_room_change_reset"] = False
            # item rules refinement
            for rule in sc.get("item_use_rules", []):
                if rule.get("handler_kind") == "hitbox_room_action":
                    if rule.get("required_record_index") == 19:
                        rule.update({"handler_index": 6, "handler_cpu": "$96AA", "clear_display_slot": True,
                                     "deferred_tile_updates": [{"tile": 0x89, "x": 0x1A, "y": 3},
                                                               {"tile": 0x88, "x": 0x1B, "y": 3}],
                                     "room_guard": 17})
                    elif rule.get("required_record_index") == 2:
                        rule.update({"handler_index": 31, "handler_cpu": "$BACC", "clear_display_slot": True,
                                     "deferred_tile_updates": [], "room_guard": 45})
                    elif rule.get("required_record_index") == 61:
                        rule.update({"handler_index": 25, "handler_cpu": "$9CF2", "clear_display_slot": True,
                                     "deferred_tile_updates": [], "room_guard": 47})
                elif rule.get("handler_kind") == "room_table_item_handler" and rid == 15:
                    rule.update({"handler_index": 3, "handler_cpu": "$9FF0", "clear_display_slot": True,
                                 "deferred_tile_updates": [], "room_guard": 15})
    # exit load ticks (capture-verified 14-tick loads into rooms 0x2D/0x2E; 0x2F by same CHR class; 0x0F = 14, 0x11 = 13)
    load_tick_fix = {
        ("room_11", "bottom", "$C77B"): 14, ("room_11", "top", "$C778"): 14,
        ("room_2d", "bottom", "$C856"): 14,
        ("room_2e", "top", "$C85C"): 14, ("room_2e", "bottom", "$C85F"): 14,
        ("room_2f", "top", "$C862"): 14, ("room_2f", "bottom", "$C865"): 14,
    }
    for sc in ir["scenes"]:
        el = sc.get("exit_lists")
        if not isinstance(el, dict):
            continue
        for side in ("top", "bottom"):
            for rec in el[side]["records"]:
                key = (sc["id"], side, rec.get("record_cpu"))
                if key in load_tick_fix and rec.get("modeled"):
                    rec["load_ticks"] = load_tick_fix[key]
                    rec.setdefault("evidence", []).append(
                        "v0.13 load_ticks=14: capture-verified 14-tick load (D3 0x11->0x2D frames 5725-5738, 0x2D->0x2E 7016-7029; "
                        "D1 0x0E->0x0F 14 ticks); other mine-room records by same CHR class (STATIC_ONLY)")
    # collision provenance on target room tilemaps
    tm_by_id = {t["id"]: t for t in ir["resources"]["tilemaps"]}
    for rid, tag in room_tag.items():
        tm = tm_by_id.get(f"tilemap.{tag}")
        if tm:
            tm.update({
                "collision_rule": "tile_group_aux_mask",
                "collision_formula": "aux[tile>>3] & (0x80 >> (tile&7))",
                "aux_table_ref": f"table.{tag}_aux",
                "tile_group_table_ref": "table.collision_group_c200",
                "collision_mask_table_ref": "table.collision_mask_e03b",
                "evidence": list(tm.get("evidence", [])) + [
                    "evidence:phase13-static/evidence/collision_evidence.json",
                    "fixed:$DFE0-$E03A", "fixed:$C200-$C2FF", "fixed:$E03B-$E042"],
            })
    # exit_transition_check room_entry_init
    for st in walk_instructions(ir["behaviors"]["tick"]):
        pass
    for pname, p in procs.items():
        for st in walk_instructions(p["steps"]):
            if st.get("op") == "exit_transition_check":
                st["room_entry_init"] = copy.deepcopy(room_entry_cfg)
    # player_update's earliest phase-12 'meter_add' (anim 0x1C) also gets dialog/retry fields
    for st in walk_instructions(procs["player_update"]["steps"]):
        if st.get("op") == "meter_add":
            st.setdefault("dialog_mode_var", "system.dialog_mode_9a")

    # ------------------------------------------------------------------ reset profiles
    all_non_ephemeral = [v["id"] for v in ir["state"]["variables"] if not v.get("ephemeral")]
    elev = ["elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
            "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled"]
    death_cleared = (list(scratch_ids) + ["secret.popup", "script.decor_state_b1", "player.control_invert",
                      "script.flag_03c5", "player.mode", "meter.value", "meter.display", "meter.timer",
                      "player.lock", "player.b5", "player.submode", "player.grounded", "player.anim_index",
                      "player.anim_state", "player.air_frames", "fall.counter"])
    death_cleared = [v for v in dict.fromkeys(death_cleared) if v in have]
    preserved_death = [v for v in elev + ["script.lift.pos_y", "script.lift.mode", "script.lift.overlap"] if v in have]
    room_change_cleared = [v for v in dict.fromkeys(list(scratch_ids) + [
        "secret.popup", "script.lift.pos_y", "script.lift.overlap"]) if v in have]
    ir["reset_profiles"] = [
        {"id": "reset.cold_reset", "profile_kind": "cold_reset",
         "cleared_vars": list(all_non_ephemeral), "preserved_vars": [],
         "cleared_memory_notes": "Reset vector $FFFC->$EE20; $EE87-$EEA0 clears RAM pages 0 and 2..7 (page 1 skipped; $07FE/$07FF saved/restored).",
         "evidence": ["reset:$FFFC/$EE20/$EE87-$EEA0", "evidence:phase14/evidence/death_reset_analysis.json#P1"],
         "runtime_verified": False, "runtime_evidence_refs": []},
        {"id": "reset.soft_reset", "profile_kind": "soft_reset",
         "cleared_vars": list(all_non_ephemeral), "preserved_vars": [],
         "cleared_memory_notes": "NMI $D4D8: $0D==$F0 -> JMP $EE20 -> cold reset path; combo button mapping unresolved (U6).",
         "evidence": ["fixed:$D4D8-$D4DC", "evidence:phase14/evidence/death_reset_analysis.json#P2"],
         "runtime_verified": False, "runtime_evidence_refs": []},
        {"id": "reset.death_respawn", "profile_kind": "death_respawn",
         "cleared_vars": list(death_cleared), "preserved_vars": list(preserved_death),
         "cleared_memory_notes": ("$8162 restores checkpoint $03BF-$03C1, $F3=0, DEC $94, $80F8 clears player state, "
                                  "JMP $84CF -> $8782 scratch clear/$B1=$FA/$AE=0/$076F=0; skips $84C2-$84CC lift-state reset. "
                                  "$0738-$073B preserved statically."),
         "evidence": ["bank0:$8162-$81B7", "bank0:$80F8-$812F", "bank0:$8782-$87A0", "evidence:phase14/evidence/death_reset_analysis.json#P3"],
         "runtime_verified": False, "runtime_evidence_refs": []},
        {"id": "reset.game_over_new_game", "profile_kind": "game_over_new_game",
         "cleared_vars": [v for v in all_non_ephemeral if v not in elev], "preserved_vars": list(elev),
         "cleared_memory_notes": ("$94 underflow $FF -> $EFC1 -> $EEC0 title/menu -> $8001 new-game init; $882D re-copies "
                                  "compact T13 records from ROM $F599 and clears $073D-$0744/$0733-$073B; $F908/$F920 reset "
                                  "batch counters, secret bitmap $074F-$076E=$FF and $0770=$FA. $0738-$073B preserved statically."),
         "evidence": ["bank0:$8001-$80F7", "bank0:$882D-$888C", "fixed:$F908-$F92F", "evidence:phase14/evidence/death_reset_analysis.json#P4"],
         "runtime_verified": False, "runtime_evidence_refs": []},
        {"id": "reset.room_change", "profile_kind": "room_change",
         "cleared_vars": list(room_change_cleared), "preserved_vars": list(elev),
         "cleared_memory_notes": ("$8444: $84C2-$84CC resets $03C7=0,$03C9=0,$03C8=$80 (lift mode $80) and $00FB/$00FC; "
                                  "$84CF->$8782 clears scratch/$B1=$FA/$AE=0; $84D4 $076F=0; $0738-$073B preserved."),
         "evidence": ["bank0:$8444-$84D6", "bank0:$8782-$87A0", "capture:D3@frame:5724", "capture:D3@frame:7015",
                      "evidence:phase14/evidence/death_reset_analysis.json#P5"],
         "runtime_verified": True,
         "runtime_evidence_refs": ["capture:D3@frame:5724", "capture:D3@frame:7015", "capture:D3@frame:7299"]},
    ]

    # ------------------------------------------------------------------ extensions / provenance / unresolved
    ir["extensions"]["phase13"] = make_phase13_lineage(ir)
    ir["extensions"]["phase14"] = make_phase14_extension(ir)
    prov = ir["provenance"]
    prov["phase14_evidence_index"] = phase14_evidence_index()
    prov["runtime_verification_summary"] = runtime_verification_summary()
    prov["reset_profiles"] = ["reset.cold_reset", "reset.soft_reset", "reset.death_respawn",
                              "reset.game_over_new_game", "reset.room_change"]
    add_phase14_unresolved(ir)
    # refresh world graph? referenced evidence/world_graph.json lives in phase-13/evidence; copy/reference remains
    return ir


def make_phase13_lineage(ir):
    return {
        "scenes_added": ["room_11", "room_2d", "room_2e", "room_2f"],
        "new_t02_handler_kinds": ["oscillating_bonus_object (handler 5 $95D5)",
                                  "wandering_hazard_object (handler 9 $9ADA)",
                                  "horizontal_moving_platform (handler 10 $9C51)",
                                  "visited_bonus_pickup (handler 12 $9F13)"],
        "new_script_handler_kinds": ["region_decor_b1", "bridge_animation", "mine_cart_trigger",
                                     "dynamite_blast_sequence", "ambient_bank14_effect_befc",
                                     "control_machine_draw", "bank8_scratch_particles",
                                     "bonus_entity_group_room11", "bonus_entity_group_room2f",
                                     "dragon_egg_lair_effect", "presentation_only",
                                     "oam_priority_pass_alt", "decor_animation"],
        "elevator_state_model": {
            "flags": {"elevator.room2d_lift_enabled": "$0738", "elevator.room2e_lift_enabled": "$0739",
                      "elevator.room2f_lift_enabled": "$073A", "elevator.room2f_far_lift_enabled": "$073B"},
            "writer": "room_2d item_use_handler 31 ($BACC) + item_use_rules[room2d.record02_wrench_control_machine]",
            "readers": "room_scripts vertical_lift_object $9DDC flag_vars entries 5..8; control_machine_draw $BAFC ($0738)",
            "semantic_rename": "Phase 12 script.special_flag_05..08 renamed to elevator.* (same RAM addresses).",
        },
        "item_use_rules_added": ["room11.record19_axe_bridge (handler 6 $96AA)",
                                 "room2d.record02_wrench_control_machine (handler 31 $BACC)",
                                 "room2f.record61_dynamite (handler 25 $9CF2)"],
        "world_graph_ref": "phase-13/evidence/world_graph.json",
        "chr_timeline_ref": "assets/metadata/chr_timeline_phase13.json",
        "preserved_versions": ["0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0"],
    }


def make_phase14_extension(ir):
    return {
        "approved_v0_13_generation": "phase14",
        "scenes_added": ["room_11", "room_2d", "room_2e", "room_2f"],
        "target_room_ids": [17, 45, 46, 47],
        "new_handler_kinds": ["control_machine_draw", "bank8_scratch_particles", "bonus_entity_group_room11",
                              "bonus_entity_group_room2f", "dragon_egg_lair_effect"],
        "new_instructions": ["room_entry_init", "camera_sync", "fc11_tick", "metasprite_draw",
                             "ppu_tile_update_enqueue", "ppu_tile_queue_tick", "vblank_wait_tick",
                             "load_complete_slot_init", "death_respawn_tick"],
        "elevator_state_model": {
            "flags": {"elevator.room2d_lift_enabled": "$0738", "elevator.room2e_lift_enabled": "$0739",
                      "elevator.room2f_lift_enabled": "$073A", "elevator.room2f_far_lift_enabled": "$073B"},
            "lift_table": "table.script_lift_rooms (entries 5..8 mine lifts)",
            "reset_profiles": ["reset.cold_reset", "reset.soft_reset", "reset.death_respawn",
                               "reset.game_over_new_game", "reset.room_change"],
        },
        "item_use_handlers_added": [f"itemhandler.{i:02d}" for i in range(32)],
        "item_use_handler_table_ref": "item_use_handler_table.t13",
        "item_use_classification": {"decoded": 30, "stub": 2, "unused": 8, "alias": 0, "unresolved": 0},
        "metasprite_descriptors_ref": "metasprite.descriptors_E383",
        "shared_scratch_vars": [f"scratch.{a:04X}" for a in range(0x0517, 0x052F)],
        "frame_counter_owner": "nmi_tick",
        "persistence_summary": {
            "P1_cold_reset": "clears $0738-$073B (reset.cold_reset)",
            "P2_soft_reset": "clears $0738-$073B (reset.soft_reset)",
            "P3_death_respawn": "preserves $0738-$073B statically; runtime_verified=false",
            "P4_game_over_new_game": "preserves $0738-$073B statically; runtime_verified=false",
            "P5_room_change": "preserves $0738-$073B; CAPTURE_CONFIRMED D3",
        },
        "runtime_verification_summary": runtime_verification_summary(),
        "world_graph_ref": "phase-13-static/evidence/world_graph.json (Phase 13 static-first; copied to game_package/world)",
        "chr_timeline_ref": "assets/metadata/chr_timeline_phase13.json",
        "phase13_static_evidence_refs": [
            "output/semantic-model-v2/phase-13-static/evidence/collision_evidence.json",
            "output/semantic-model-v2/phase-13-static/evidence/oam_rng_budget.json",
            "output/semantic-model-v2/phase-13-static/elevator/elevator_state_model.json",
            "output/semantic-model-v2/phase-13-static/evidence/item_use_handlers.json",
            "output/semantic-model-v2/phase-13-static/runtime/verification_summary.json",
        ],
        "phase14_evidence_refs": [
            "evidence:phase14/evidence/b43f_branch_ledger.json",
            "evidence:phase14/evidence/metasprite_descriptor_inventory.json",
            "evidence:phase14/evidence/shared_scratch_analysis.json",
            "evidence:phase14/evidence/death_reset_analysis.json",
            "evidence:phase14/reports/B43F_OAM_RNG_ANALYSIS.md",
            "evidence:phase14/reports/METASPRITE_ANALYSIS.md",
            "evidence:phase14/reports/STATIC_COMPLETION_REPORT.md",
        ],
        "preserved_versions": ["0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0"],
    }


def phase14_evidence_index():
    files = [
        "output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json",
        "output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json",
        "output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json",
        "output/semantic-model-v2/phase-14/evidence/death_reset_analysis.json",
        "output/semantic-model-v2/phase-14/reports/B43F_OAM_RNG_ANALYSIS.md",
        "output/semantic-model-v2/phase-14/reports/METASPRITE_ANALYSIS.md",
        "output/semantic-model-v2/phase-14/reports/STATIC_COMPLETION_REPORT.md",
        "output/semantic-model-v2/phase-13-static/evidence/collision_evidence.json",
        "output/semantic-model-v2/phase-13-static/evidence/oam_rng_budget.json",
        "output/semantic-model-v2/phase-13-static/elevator/elevator_state_model.json",
        "output/semantic-model-v2/phase-13-static/evidence/item_use_handlers.json",
        "output/semantic-model-v2/phase-13-static/runtime/verification_summary.json",
    ]
    out = {}
    for rel in files:
        p = REPO_ROOT / rel
        out[rel] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size} if p.is_file() else {"missing": True}
    return out


def runtime_verification_summary():
    return {
        "scratch_cleared_room_entry": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@4126", "D3@5724", "D3@7015"]},
        "b252_room11_entity_overlap_meter": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@4363", "D1@4398"]},
        "befc_cursor_coupled_rng": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@4148", "D1@4363"]},
        "fc11_popup_counter_increment": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@4328", "D1@4363", "D1@4398"]},
        "fc11_draw_cursor_law": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@3998", "D1@3999", "D1@4000", "D1@4362"]},
        "frame_counter_freeze_on_load": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@4127-4140", "D3@7016-7030"]},
        "item_handler_1_door_key": {"status": "CAPTURE_CONFIRMED", "captures": ["D1@1302", "D1@1475", "D1@1499"]},
        "item_handler_31_wrench": {"status": "CAPTURE_CONFIRMED", "captures": ["D2@4844", "D3@6163", "D3@6187"]},
        "item_handler_4_rope_noop": {"status": "CAPTURE_CONFIRMED", "captures": ["D3@4944", "D3@4968"]},
        "lift_ride_room2d_to_2e": {"status": "CAPTURE_CONFIRMED", "captures": ["D3@6720-7030"]},
        "b43f_active_branches": {"status": "STATIC_ONLY", "note": "D3 room 0x2E all $9D<5 -> entry skip only (U1)"},
        "d63f_onscreen_draw": {"status": "STATIC_ONLY", "note": "offscreen in D3 (U2); descriptor decode complete"},
        "b9fa_active_path": {"status": "STATIC_ONLY", "note": "gate early-return in D1-D3; full path modelled"},
        "b129_room2f_active_path": {"status": "STATIC_ONLY", "note": "room 0x2F not captured"},
        "death_respawn_game_over": {"status": "STATIC_ONLY", "note": "no capture exercises death/reset (U5/U11)"},
        "item_handlers_other_than_1_4_31": {"status": "STATIC_ONLY", "note": "decoded handler descriptors; non-target rooms (U18)"},
    }


def add_phase14_unresolved(ir):
    new_items = [
        ("U45", "$B43F active branches in room 0x2E ($9D>=5): stages/RNG/cursor/egg/hit path modelled from the Stage A ledger; active branches not exercised by D1-D3.", "STATIC_ONLY", "Model complete from ledger; D4 natural capture required for runtime claim (design U1)."),
        ("U46", "$B9FA active particle path (room 0x11/0x2D) gate early-returns in all captures; spawn/collision/scroll-adjust path modelled statically.", "STATIC_ONLY", "No gameplay divergence in D1-D3 (U3/U4)."),
        ("U47", "$B129 room 0x2F bonus group modelled; room 0x2F not visited by natural captures.", "STATIC_ONLY", "Synthetic tests only (U4)."),
        ("U48", "Death/respawn ($8162/$80F8) and game-over/new-game reset implemented (death_respawn_tick + reset_profiles); no capture exercises death; runtime_verified=false.", "STATIC_ONLY", "D1 4398-4400 exercises $AA=1 freeze only (U5/U11)."),
        ("U49", "Metasprite drawing ($D63F) implemented with 121-descriptor inventory; target call sites clipped offscreen in D3.", "STATIC_ONLY", "Synthetic draw tests; D4 capture room 0x2E (U2/U22)."),
        ("U50", "Handlers $87A5/$87C7/$A30D/$A2F9/$B8D3 identity/presentation; control_machine_draw cursor modelled.", "STATIC_ONLY", "Presentation-only (U10)."),
        ("U51", "Item-use handlers other than 1/4/31 (27 decoded + handler 0 stub) are declarative descriptors with static semantics; non-target-room animation slots remain descriptive.", "STATIC_ONLY", "Full handler descriptors + synthetic tests; capture-confirmed only 1 and 31 (U18/U24)."),
        ("U52", "Record 61 dynamite acquisition path is in unmodeled room 0x1C; handler 25 rule encoded for room 0x2F.", "STATIC_ONLY", "U12."),
        ("U53", "Record 58 cymbals placement conflict (ROM room 0x2D vs guide) remains unresolved.", "UNRESOLVED", "U13."),
        ("U54", "SFX 3 during lift ride ($82CF) supplement not modelled in events.", "UNRESOLVED", "U14."),
        ("U55", "$9754/$976C dynamic tile updates modelled as symbolic PPU queue (tile,X,Y); absolute nametable addresses depend on live scroll.", "STATIC_ONLY", "Presentation-only; no collision effect proven (U15)."),
        ("U56", "$9A/$8E pause/dialog gates modelled as variables init 0; soft-reset combo mapping and $CFC6 $0590=$98 write unresolved.", "STATIC_ONLY", "U6/U8/U16."),
        ("U57", "Room 0x2E top exit threshold 200 -> special stub 0x7D and room 0x11 bottom fallback 0x12 remain unmodeled exits.", "OUT_OF_SCOPE", "U20."),
        ("U58", "Select-menu path ($F056/$E129, $0D&0x20) and title/menu/game-over rendering unmodeled.", "OUT_OF_SCOPE", "U21."),
        ("U59", "Metasprite visual appearance / tile semantics not claimed.", "OUT_OF_SCOPE", "U22."),
        ("U60", "$03D4/$03CD periodic NMI update, $FF97 call and PPU pipeline details unmodeled.", "UNRESOLVED", "U23."),
        ("U61", "Exact ROM mechanism suppressing the $48 increment during blocking load frames is INFERENCE (gated in nmi_tick by loading/exit_resume/script_mode).", "INFERENCE", "U25."),
        ("U62", "B43F cave-region extra trigger semantics beyond the ledger ($9D==6/$9C thresholds) implemented from ledger; not capture-exercised.", "STATIC_ONLY", "Design §6.3."),
    ]
    have = {u["id"] for u in ir["unresolved"]}
    for uid, desc, cls, impact in new_items:
        if uid not in have:
            ir["unresolved"].append({"id": uid, "description": desc, "classification": cls, "impact": impact,
                                     "runtime_verified": False})
    # update previously stale entries now modelled
    for u in ir["unresolved"]:
        if u["id"] == "U01":
            u["description"] = ("player.mode ($AA) != 0 axis modelled in v0.13 via death_respawn_tick ($8130/$D0C8/$8162) "
                                "and mode-gated input ($85D2); $AA=1 freeze verified on D1 frames 4398-4400.")
            u["impact"] = "No unresolved_behavior early return on mode!=0 in v0.13."
        if u["id"] == "U39":
            u["description"] = ("Room 0x11 $B252, room 0x2F $B129 and room 0x2E $B43F are reconstructed as explicit handlers "
                                "with shared scratch $0517-$052E (superseded Phase 13 unmodeled_script_handler).")
            u["impact"] = "B252 capture-validated on D1; B129/B43F active paths STATIC_ONLY."
        if u["id"] == "U41":
            u["description"] = ("OAM cursor accounting implemented for $B43F/$D63F/$B252/$B129/$B9FA/$BAFC/$95DA/$99A2/$9D1B/$FC11 "
                                "and thrown-item display slot; residual cursor differences only during blocking-load frames (TIMING_DIFFERENCE).")
            u["impact"] = "Cursor-coupled RNG ($BEFC) reconciled on D1 frames 3998-4000/4362-4364."
        if u["id"] == "U42":
            u["description"] = ("Death/reset persistence of $0738-$073B statically resolved (P1/P2 clear, P3/P4/P5 preserve); "
                                "runtime_verified=false for P3/P4.")
            u["impact"] = "reset_profiles encode the matrix; no capture exercises death."


def main() -> int:
    ir = build()
    jwrite(OUT_DIR / "game_ir.json", ir)
    from game_ir.loader import load_game_ir
    doc = load_game_ir(OUT_DIR / "game_ir.json")
    print("built Game IR v0.13.0 (Phase 14);", len(ir["state"]["variables"]), "variables;",
          len(ir["scenes"]), "scenes;", len(ir["resources"]["tables"]), "tables;",
          len(ir["resources"].get("item_use_handlers", [])), "item handlers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
