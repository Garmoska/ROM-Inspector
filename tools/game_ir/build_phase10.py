"""Deterministic builder for the Phase 10 Game IR v0.10.0 document.

Starts from the verified Phase 9 v0.9.0 document and applies explicit, additive
Phase 10 extensions justified by the Room 0x0E natural-input exploration:
  - declarative T02 script handler records (room 0 and Room 0x0E) replacing the
    hand-expanded per-room script procedure;
  - generic T02 handler execution op (overlap-toggle objects $9365/$93CA and
    oscillating meter objects $919E);
  - T13 world objects for Room 0x0E (record 60/11 picked up naturally; 7/26/52 present);
  - RNG ($FC9E) state and the two ambient RNG consumers ($874F, $B898) plus the
    complete B8C5 ambient state machine ($B88B-$BA4B) state variables;
  - NMI clock semantics (meter tick and deferred song request also run while the
    main loop is blocked in the 14-tick room load);
  - generic room-visit bitmap reward ($F8E6) and Room 0 return transition record 8
    (flag index $FF) with a Room 0 load configuration;
  - declarative T02 sprite sources for rendering.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE9_IR = REPO_ROOT / "output/semantic-model-v2/phase-9/vertical_slice/game_ir.json"
PHASE10 = REPO_ROOT / "output/semantic-model-v2/phase-10"
OUT_DIR = PHASE10 / "vertical_slice"
MANIFEST = OUT_DIR / "resource_manifest.json"
ASSETS = OUT_DIR / "assets"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


# ---- IR construction helpers ------------------------------------------------
def lit(v): return {"lit": int(v)}
def var(v): return {"var": v}
def set_(target, value): return {"op": "set", "target": target, "value": value}
def add(target, value, width=8): return {"op": "add", "target": target, "value": value, "width": width}
def sub(target, value, width=8): return {"op": "sub", "target": target, "value": value, "width": width}
def and_(target, value, width=8): return {"op": "and", "target": target, "value": value, "width": width}
def shr(target, value, width=8): return {"op": "shr", "target": target, "value": value, "width": width}
def shl(target, value, width=8): return {"op": "shl", "target": target, "value": value, "width": width}
def cmp(left, op, right=None, width=8, signed=False, left_lit=None, right_lit=None):
    if left_lit is not None:
        l = lit(left_lit)
    elif isinstance(left, dict):
        l = left
    else:
        l = var(left) if left is not None else None
    if right_lit is not None:
        r = lit(right_lit)
    elif isinstance(right, dict):
        r = right
    else:
        r = var(right) if right is not None else None
    return {"kind": "compare", "left": l, "op": op, "right": r, "width": width, "signed": signed}
def all_(conds): return {"kind": "all", "conditions": conds}
def if_(cond, then, else_=None):
    d = {"op": "if", "cond": cond, "then": then}
    if else_ is not None:
        d["else"] = else_
    return d
def call(proc): return {"op": "call", "process": proc}
def emit(event, values=None):
    d = {"op": "emit", "event": event}
    if values:
        d["values"] = values
    return d
def vdef(vid, typ, init, desc, evidence, ram=None, ram_hi=None, ephemeral=False):
    d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": evidence}
    if ram:
        d["ram_address"] = ram
    if ram_hi:
        d["ram_address_high"] = ram_hi
    if ephemeral:
        d["ephemeral"] = True
    return d


def build() -> dict:
    ir = copy.deepcopy(json.loads(PHASE9_IR.read_text(encoding="utf-8")))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tables_meta = {t["resource_id"]: t for t in manifest["resources"] if t["type"] == "lookup_table"}
    t02_meta = json.loads((ASSETS / "metadata/room0e_t02_handlers.json").read_text(encoding="utf-8"))
    t13_meta = json.loads((ASSETS / "metadata/room0e_t13_objects.json").read_text(encoding="utf-8"))
    room0_load_meta = json.loads((ASSETS / "metadata/room0_load.json").read_text(encoding="utf-8"))
    t0_tab = json.loads((ASSETS / "tables/t02_handler0_oscillating.json").read_text(encoding="utf-8"))["values"]
    t2_tab = json.loads((ASSETS / "tables/t02_handler2_toggle.json").read_text(encoding="utf-8"))["values"]
    t3_tab = json.loads((ASSETS / "tables/t02_handler3_toggle.json").read_text(encoding="utf-8"))["values"]

    ir["ir_version"] = "0.10.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — Room 0 to Room 0x0E Exploration (T02/T13) and Return"
    ir["project"]["reconstruction"].update({
        "phase": 10,
        "slice_id": "room0e_exploration_t02_t13",
        "name": "Room 0x0E natural gameplay: T02 handlers, T13 objects, meter, return transition",
        "generator": "tools/game_ir/build_phase10.py",
        "ir_status": "vertical_slice_verified",
    })
    ir["project"]["timing"]["tick_order_note"] = (
        "One tick = one 60 Hz gameplay frame. Every tick begins with the NMI-equivalent work that also runs while the main loop "
        "is blocked in a room load: meter_tick ($F374) and the deferred song countdown ($03D0/$03CF -> $EFF0). On normal ticks the "
        "original loop follows: sample input, frame++ ($48), $C9C4 scroll streamer, $8130 player update, $8650 T02 room-script "
        "handler dispatch, $874F decorative-state RNG tick, $B88B B8C5 ambient script (state machine + RNG), $8966 T13 world-object "
        "tick, then $8AA4/$8AE4 inventory queue and B action. During the 14-tick blocking ordinary room-change load only the NMI work "
        "and scene_load_step execute; input sampling, frame increment and gameplay are suspended."
    )

    # ---- resources ---------------------------------------------------------
    res = ir["resources"]
    new_tables = [
        ("table.t02_handler0_oscillating", 57 * 4, ["bank1:$919E-$9220", "bank1:$8AB3-$8B96", "phase7:t02_script_table"]),
        ("table.t02_handler2_toggle", 40 * 3, ["bank1:$9365-$93C9", "bank1:$8BA0-$8C17", "phase7:t02_script_table"]),
        ("table.t02_handler3_toggle", 12 * 3, ["bank1:$93CA-$942E", "bank1:$8C18-$8C3B", "phase7:t02_script_table"]),
        ("table.song_request_by_room", 50, ["bank0:$8456-$845C", "bank0:$84D7-$84E6", "fixed:$D4F6-$D508"]),
        ("table.room_visit_group", 256, ["fixed:$F8E6-$F908", "bank1:$9167-$918F"]),
        ("table.room_visit_bit_masks", 8, ["fixed:$F918-$F91F", "fixed:$F8E6-$F908"]),
        ("table.b8c5_effects", 102, ["bank0:$B8C5-$B8F9", "bank0:$B7EA-$B84F"]),
        ("table.b8c5_moves", 32, ["bank0:$B948-$B975", "bank0:$B84F-$B86E"]),
    ]
    existing_table_ids = {t["id"] for t in res["tables"]}
    for rid, length, ev in new_tables:
        path = f"assets/tables/{tables_meta[rid]['destination_path'].split('assets/tables/')[1]}"
        if rid not in existing_table_ids:
            res["tables"].append({
                "id": rid, "path": path, "format": "json_object_with_values_array",
                "element_type": "u8", "length": length, "evidence": ev,
            })

    # ---- state variables ---------------------------------------------------
    vars_ = [v for v in ir["state"]["variables"] if v["id"] not in (
        "progress.room0e_visit_bonus_paid", "object.room0.key_active")]
    new_vars = [
        vdef("rng.a", "u8", 0x8D, "LFSR state byte 0 ($0A) of the original $FC9E 3-byte random generator; initial value is the documented frame-899 state.", ["fixed:$FC9E-$FCB5", "validation:frame 899 RAM $0A-$0C = 8D AA B0"], "$000A"),
        vdef("rng.b", "u8", 0xAA, "LFSR state byte 1 ($0B) of $FC9E; also returned as part of the result ($0B ^ $0C).", ["fixed:$FC9E-$FCB5"], "$000B"),
        vdef("rng.c", "u8", 0xB0, "LFSR state byte 2 ($0C) of $FC9E.", ["fixed:$FC9E-$FCB5"], "$000C"),
        vdef("ambient.x_lo", "u8", 178, "B8C5 ambient effect world X low byte ($0581); decremented/incremented by the effect state machine.", ["bank0:$B8C5-$BA4B", "validation:frame 899"], "$0581"),
        vdef("ambient.x_hi", "u8", 2, "B8C5 ambient effect world X high byte ($0582).", ["bank0:$B8C5-$BA4B", "validation:frame 899"], "$0582"),
        vdef("ambient.y", "u8", 38, "B8C5 ambient effect screen Y ($0583).", ["bank0:$B8C5-$BA4B", "validation:frame 899"], "$0583"),
        vdef("ambient.room", "u8", 14, "B8C5 ambient effect room byte ($0584); effect sprites are drawn only when equal to $93.", ["bank0:$B8C5-$BA4B", "validation:frame 899"], "$0584"),
        vdef("ambient.lock", "u8", 0, "B8C5 ambient lock flag ($0585): skips the whole script entry when nonzero.", ["bank0:$B88B-$B892"], "$0585"),
        vdef("ambient.seq", "u8", 0, "B8C5 effect sequence index ($0586).", ["bank0:$B8C5-$B8F9"], "$0586"),
        vdef("ambient.effect", "u8", 3, "B8C5 current effect id ($0587).", ["bank0:$B8C5-$B8F9"], "$0587"),
        vdef("ambient.timer", "u8", 66, "B8C5 effect duration timer ($0588).", ["bank0:$B8C5-$B8F9"], "$0588"),
        vdef("ambient.star_timer", "u8", 0, "B8C5 special RNG-triggered timer ($0589): pauses the state machine and RNG calls while nonzero; decremented on even frames.", ["bank0:$B893-$B8B9", "bank0:$B9B4-$B9BD"], "$0589"),
        vdef("ambient.cooldown", "u8", 0, "B8C5 cooldown ($058A) set to $1C by the Room 0x0E $9390 script and decremented every frame.", ["bank0:$BA4B-$BA50"], "$058A"),
        vdef("audio.desired_song", "u8", 11, "Deferred song id ($03CF) set at room enter from bank0 $899A[room_id].", ["bank0:$84D7-$84E6", "fixed:$D4F6-$D508"], "$03CF"),
        vdef("audio.current_song", "u8", 11, "Current song id ($03CE / $0300) written by $EFF0; the NMI requests the desired song only when it differs.", ["fixed:$EFF0-$F003", "fixed:$D500-$D508"], "$03CE"),
        vdef("audio.song_countdown", "u8", 66, "Deferred song countdown ($03D0); set to $78 at room enter when the desired song differs, decremented every frame including loading ticks; on reaching 0 $EFF0 is called with $03CF.", ["bank0:$84E1-$84E6", "fixed:$D4F6-$D4FE"], "$03D0"),
        vdef("loader.column_block", "u8", 0, "$03C9 column-stream/auto-move block flag tested by $874F; cleared at room enter and 0 throughout the verified scenario.", ["bank0:$84C7", "bank0:$875F"], "$03C9"),
        vdef("script.flag_word7", "u8", 255, "Room-script T02 visited-flag byte 7 ($077B); $C200[T02 index] selects byte 7 for Room 0x0E entries 59-62 and $F918[index&7] selects bits 3..6.", ["fixed:$C200+59..62 = 7", "fixed:$F918", "bank1:$9167-$918F", "validation:natural capture frames 1673/2364"], "$077B"),
    ]
    for i in range(8):
        new_vars.append(vdef(f"progress.visit_byte{i}", "u8", 1 if i == 0 else 0,
                             f"Visited-room bitmap byte {i} ($07{0x12 + i:02X}); $F8E6/$9167 select byte via $C200[X] and bit via $F918[X&7]. Byte 0 bit 0 is set at boot (Room 0 visited).",
                             ["fixed:$F8E6-$F908", "bank0:$8865", "validation:frame 899 $0712=1; frame 1571 $0713=$40"], f"${0x0712 + i:04X}"))
    h0_params = [25, 26, 27, 28, 29]
    for k, p in enumerate(h0_params):
        base = 0x04E5 + 2 * k
        new_vars.append(vdef(f"t02.room0e.param{p}.y", "u8", 0,
                             f"T02 handler-0 (param {p}, entry {54 + k}) current Y state byte ($04E5+2*{k}); 0 before first visibility, clamped to the table min_y when first visible.",
                             ["bank1:$919E-$9220", "bank1:$8AB3+param*4", f"validation:natural capture $04E5-$04EE"], f"${base:04X}"))
        new_vars.append(vdef(f"t02.room0e.param{p}.dir", "u8", 0,
                             f"T02 handler-0 (param {p}) movement direction ($04E5+2*{k}+1): 0 idle, 1 down, $FF up.",
                             ["bank1:$919E-$9220"], f"${base + 1:04X}"))
    t13_active_records = [7, 9, 11, 26, 52, 60]
    for rec in t13_active_records:
        where = "Room 0 key (record 9 at world 100,40) picked up at tick 332" if rec == 9 else f"Room 0x0E T13 record {rec}"
        new_vars.append(vdef(f"t13.record_{rec:02d}_active", "u8", 1,
                             f"Persistent presence flag for T13 record {rec} ({where}). Original state is the compact RAM copy byte 3 at $05{0xCD + 5 * rec + 3:04X} (the screen-Y byte): nonzero = active; cleared to 0 by $F2B0 on pickup and never restored by $888D, so collected objects stay gone across room changes.",
                             [f"phase7:t13_object_graphics.records[{rec}]", "bank0:$888D-$8965", "fixed:$F2B0-$F2CC",
                              f"validation:compact record byte3 ${0x05CD + 5 * rec + 3:04X}"]))
    vars_ += new_vars
    vars_ += [
        vdef("player.draw_b5", "u8", 0, "Value of $B5 captured at the point the original calls $D02C (player metasprite draw, inside $8130 player_update before $8650 T02, $874F and $8AE4 B action can change state). The player renderer uses it for the idle composite frame_b ($02+$B5) and the $B5>=4 alternate-frame rule ($D07D-$D088).", ["fixed:$D02C-$D0C5", "bank0:$8382", "validation:capture OAM frames 2150/2192"]),
        vdef("player.draw_anim_state", "u8", 0, "Player anim_state ($A5) captured at the $D02C player-draw point inside player_update (before the end-of-tick B action $8AE4 can request a new animation state).", ["fixed:$D02C", "bank0:$8382", "validation:capture OAM frame 2200 idle composite while end-of-tick state is $10"]),
        vdef("player.draw_anim_tile", "u8", 0, "Player anim_tile ($A1) captured at the $D02C player-draw point; selects the metasprite frame (idle composite when < 2; alternate +5 frames for $13-$17 when $B5>=4).", ["fixed:$D02C-$D075", "bank0:$8382"]),
        vdef("player.draw_anim_flip", "u8", 0, "Player anim_flip ($BA) captured at the $D02C player-draw point.", ["fixed:$D08D", "bank0:$8382"]),
        vdef("tmp.rng", "u8", 0, "Ephemeral RNG result / handler-0 result scratch ($FC9E A register).", ["tools/game_ir/build_phase10.py"], ephemeral=True),
        vdef("tmp.song", "u8", 0, "Ephemeral room song table lookup result.", ["tools/game_ir/build_phase10.py"], ephemeral=True),
    ]
    ir["state"]["variables"] = vars_

    # ---- T02 handler records ----------------------------------------------
    def overlap_handler(hid, entry, hi, hcpu, param, ttable, tstride, tile_base, flag_var, flag_bit, evidence):
        return {
            "id": hid, "kind": "overlap_toggle_object", "entry_index": entry,
            "handler_index": hi, "handler_cpu": hcpu, "parameter": param,
            "table_cpu": "$8BA0" if hi == 2 else "$8C18", "table_entry_index": param,
            "table_resource": ttable, "table_stride": tstride,
            "tile_base": tile_base, "sprite_attr": 1, "pattern_table": 0, "draw_y_offset": -8,
            "overlap_y_offset": 16, "overlap_y_extent": 10, "overlap_x_offset": 8, "overlap_x_extent": 12,
            "flag_word_var": flag_var, "flag_bit": flag_bit, "flag_mask": 1 << flag_bit,
            "trigger_pending_var": "pickup.pending", "evidence": evidence,
        }

    def oscillating_handler(hid, entry, param):
        k = param - 25
        return {
            "id": hid, "kind": "oscillating_meter_object", "entry_index": entry,
            "handler_index": 0, "handler_cpu": "$919E", "parameter": param,
            "table_cpu": "$8AB3", "table_entry_index": param,
            "table_resource": "table.t02_handler0_oscillating", "table_stride": 4,
            "state_y_var": f"t02.room0e.param{param}.y", "state_dir_var": f"t02.room0e.param{param}.dir",
            "tile_base_low": 0x93, "tile_base_high": 0x97, "tile_base_switch_mask": 4,
            "chain_tile": 0x9B, "sprite_attr": 2, "pattern_table": 0,
            "draw_chain_y_offset": -8, "overlap_y_offset": 20, "overlap_y_half_height": 12,
            "overlap_x_offset": 8, "overlap_x_half_width": 16, "meter_add": 20,
            "meter_value_var": "meter.value", "meter_display_var": "meter.display",
            "rng_trigger_max": 5, "visibility_margin": 8,
            "evidence": ["bank1:$919E-$9220", "bank1:$8AB3+param*4", "fixed:$F84C-$F882",
                         "fixed:$F328-$F373", "fixed:$FC9E-$FCB5", "validation:natural capture frame 2136 meter +20"],
        }

    room0_handlers = [
        overlap_handler("room0.h2.p11", 0, 2, "$9365", 11, "table.t02_handler2_toggle", 3, 0xCF,
                        "script.flag_word", 0,
                        ["phase7:t02_script_table.entries[0]", "bank1:$9365-$93C9", "bank1:$8BA0+11*3=$8BC1",
                         "fixed:$F84C-$F882", "fixed:$C200[0]=0", "fixed:$F918[0]=1"]),
        overlap_handler("room0.h3.p11", 1, 3, "$93CA", 11, "table.t02_handler3_toggle", 3, 0xD3,
                        "script.flag_word", 1,
                        ["phase7:t02_script_table.entries[1]", "bank1:$93CA-$942E", "bank1:$8C18+11*3=$8C39",
                         "fixed:$F84C-$F882", "fixed:$C200[1]=0", "fixed:$F918[1]=2"]),
    ]
    room0e_handlers = []
    for e in t02_meta["handlers"]:
        idx = e["entry_index"]
        if e["kind"] == "oscillating_meter_object":
            room0e_handlers.append(oscillating_handler(f"room0e.h0.p{e['parameter']}", idx, e["parameter"]))
        elif e["kind"] == "overlap_toggle_object":
            hi = e["handler_index"]
            room0e_handlers.append(overlap_handler(
                f"room0e.h{hi}.p{e['parameter']}", idx, hi, e["handler_cpu"], e["parameter"],
                "table.t02_handler2_toggle" if hi == 2 else "table.t02_handler3_toggle", 3,
                0xCF if hi == 2 else 0xD3, "script.flag_word7", e["flag_bit_index"],
                ["phase7:t02_script_table.entries[room_id=14,handler=%d,param=%d]" % (hi, e["parameter"]),
                 f"bank1:{e['handler_cpu']}", "fixed:$C200[%d]=%d" % (idx, e["flag_group_byte"]),
                 "fixed:$F918[%d]=%d" % (idx & 7, e["flag_mask"]), "fixed:$C200[%d]=%d" % (idx, e["flag_group_byte"])]))

    # ---- T13 world objects -------------------------------------------------
    def t13_object(scene_prefix, o):
        rec = o["record_index"]
        return {
            "id": f"{scene_prefix}.t13_record_{rec:02d}", "kind": "t13_object",
            "record_index": rec, "object_index": o["object_index"],
            "world_x": o["world_x"], "screen_y": o["screen_y"],
            "source_tiles_cpu": o["source_tiles_cpu"], "source_tiles_bank": o["source_tiles_bank"],
            "rendering": {
                "tiles": {"top_left": o["tiles"]["top_left"], "top_right": o["tiles"]["top_right"],
                          "bottom_left": o["tiles"]["bottom_left"], "bottom_right": o["tiles"]["bottom_right"]},
                "attr": 0, "pattern_table": 0,
                "palette_ref": "palette.room0e_sprites" if scene_prefix == "room0e" else "palette.room0_sprites",
            },
            "interaction": {"kind": "collectible", "active_var": f"t13.record_{rec:02d}_active",
                            "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
            "evidence": o["evidence"] + ["bank0:$888D-$8965 T13 slot/tile setup", "bank0:$89CC-$8A62 T13 interaction -> $F2B0 pickup/SFX 12"],
        }

    room0e_objects = [t13_object("room0e", o) for o in t13_meta["objects"]]
    room0_objects = [{
        "id": "room0.t13_record_09", "kind": "t13_object", "record_index": 9, "object_index": 4,
        "world_x": 100, "screen_y": 40, "source_tiles_cpu": "$8613", "source_tiles_bank": 3,
        "rendering": {"tiles": {"top_left": 231, "top_right": 232, "bottom_left": 233, "bottom_right": 234},
                      "attr": 0, "pattern_table": 0, "palette_ref": "palette.room0_sprites"},
        "interaction": {"kind": "collectible", "active_var": "t13.record_09_active",
                        "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
        "evidence": ["phase7:room_descriptor_inventory.json#t13_object_graphics.records[9]", "bank0:$888D-$8965 T13 object slot setup",
                     "bank0:$89CC-$8A62 object overlap interaction", "bank0:$8B22/$F2B0 key pickup path",
                     "validation:frame 1231 OAM shows key on pickup tick, absent next tick",
                     "validation:return to Room 0 key stays collected (compact record byte3 $05FD cleared, no respawn)"],
    }]

    # ---- scenes ------------------------------------------------------------
    room0 = next(s for s in ir["scenes"] if s["id"] == "room_0")
    room0e = next(s for s in ir["scenes"] if s["id"] == "room_0e")

    room0["room_scripts"] = []
    room0["script_handlers"] = room0_handlers
    room0["world_objects"] = room0_objects
    room0["load"] = room0_load_meta["load"] | {
        "evidence": ["phase7:room_descriptor_inventory.json#room_headers[room_id=0]",
                     "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C",
                     "validation:natural return Room 0x0E->Room 0 frames 2702-2718 (Phase 10 capture)"],
    }
    tr0 = next(t for t in room0["scene_transitions"] if t["id"] == "room0_to_room0e")
    tr0.pop("first_visit_flag_var", None)
    tr0.pop("first_visit_score", None)
    tr0["evidence"] = tr0["evidence"] + ["superceded in v0.10: first visit reward now modeled generically by room_visit_reward ($F8E6)"]
    room0["scene_transitions"] = [tr0]
    return_transition = {
        "id": "room0e_to_room0", "transition_index": 8, "record_cpu": "$A649", "source_room": 14,
        "trigger_x": 720, "trigger_y": 184, "trigger_x_half_extent": 9, "trigger_y_extent": 26,
        "visited_flag_index": 255, "visited_flag_var": None,
        "target_scene": "room_0", "target_room": 0, "spawn_world_x": 430, "spawn_screen_y": 176,
        "sfx_id": 15, "sfx_resource": "audio.sfx_15",
        "evidence": ["phase7:room_descriptor_inventory.json#scripted_transitions[8]",
                     "bank0:$A54D-$A5C5 (flag index $FF skips the $073D check)",
                     "bank0:$A5A2-$A5B4 transition commit + SFX 15 + $83F2",
                     "bank0:$845E-$852C Room 0 re-entry path",
                     "validation:natural return capture frame 2701 (A54D->A59B, room 0, spawn 430,176)"],
    }
    room0["out_of_scope"] = [
        "Room 0 low-screen exit ($7A special room) is not naturally reachable; not modeled",
        "Room-0 script object handler 3 high object is rendered but not naturally reachable in this scenario",
        "Room 0 per-frame auxiliary script stream entries $F4E1 (two $87E4 meter +2 objects at (408,88)/(440,88)), $BDE3 room-ready banner and $F4B8 bank-8 OAM priority pass are presentation/unreachable and not modeled; verified no mapped-state effect in the scenario",
        "$9754 deferred door-opening nametable overlay remains presentation-only (Phase 9 U15)",
    ]

    room0e["room_scripts"] = []
    room0e["script_handlers"] = room0e_handlers
    room0e["unmodeled_room_scripts"] = []
    room0e["world_objects"] = room0e_objects
    room0e["scene_transitions"] = [return_transition]
    room0e["out_of_scope"] = [
        "Room 0x0E auxiliary per-frame script stream entries after $B88B are not modeled as data: $F4E1 x4 ($87E4 two-sprite meter +2 objects at (486,120)/(946,88)/(1222,24)/(2022,56)), $9390 (ambient overlap -> cooldown $058A=$1C + SFX 6), $AE0B (room-0x0E meter effect near world X 1300) and $F4B8 (bank-8 OAM priority pass / text VM). None changes mapped state in the verified scenario ($058A stays 0, SFX 6 never requested, $9390/$AE0B overlaps never occur).",
        "B8C5 ambient effect sprite drawing ($BA4B-$BAC9) is presentation-only; the ambient state machine itself ($0581-$058A) is fully modeled and verified.",
        "T13 item-use jump table at bank0 $8C3D (triggered only from $8BC0 when queue slots 1-3 are all filled at a pickup) is not reached in the scenario and is not modeled.",
        "T02 handler-3 parameter values >= 12 read beyond the $8C18 table extent into the $8C3D jump table area; only params 0..11 are extracted/validated and Room 0/Room 0x0E use 11 and 8/9.",
        "Room 0x0E exit lists ($FFFF thresholds to rooms 13/15) are unreachable and not modeled.",
        "Room 0x0E collision is exercised by walking/jumping; the original $DF48 9-column screen-map window is represented by direct full-tilemap lookup.",
        "Room 0x0E b8c5 ambient sprites, $87E4/ambient decorative OAM groups remain excluded from semantic OAM comparison.",
        "CHR-RAM T13 object tile slots ($E7-$FA) persist across room changes in the original (Room 0 re-entry keeps Room 0x0E record-7 tiles in $E7-$EA); the runtime uses static per-scene CHR images and classifies this 64-byte post-return difference as presentation.",
    ]

    # ---- rendering ---------------------------------------------------------
    rd = ir["rendering"]
    sources = [s for s in rd["sprite_sources"] if s["id"] not in ("sprite.script_object_0", "sprite.script_object_1")]
    for s in sources:
        if s["id"] == "sprite.world_object_key":
            s["object_id"] = "room0.t13_record_09"
            s["palette_ref"] = "palette.room0_sprites"
        if s["id"] == "sprite.player":
            s["frame_var"] = "player.draw_anim_tile"
            s["flip_var"] = "player.draw_anim_flip"
            s["idle_composite"]["frame_b_add_var"] = "player.draw_b5"
            s["variant_rule"] = {"var": "player.draw_b5", "min": 4, "add": 5, "tile_range": [19, 23]}
    sources.append({
        "id": "sprite.t02.room0.h2p11", "kind": "t02_object_quad", "scene_ref": "room_0",
        "handler_id": "room0.h2.p11", "pattern_table": 0, "palette_ref": "palette.room0_sprites",
        "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
    })
    sources.append({
        "id": "sprite.t02.room0.h3p11", "kind": "t02_object_quad", "scene_ref": "room_0",
        "handler_id": "room0.h3.p11", "pattern_table": 0, "palette_ref": "palette.room0_sprites",
        "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
    })
    for o in room0e_objects:
        sources.append({
            "id": f"sprite.world_object_r{o['record_index']:02d}", "kind": "world_object_quad",
            "scene_ref": "room_0e", "object_id": o["id"], "palette_ref": "palette.room0e_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
        })
    for h in room0e_handlers:
        if h["kind"] == "overlap_toggle_object":
            sources.append({
                "id": f"sprite.t02.room0e.h{h['handler_index']}p{h['parameter']}", "kind": "t02_object_quad",
                "scene_ref": "room_0e", "handler_id": h["id"], "pattern_table": 0,
                "palette_ref": "palette.room0e_sprites",
                "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
            })
    sources.append({
        "id": "sprite.t02.room0e.oscillating", "kind": "t02_oscillating_group", "scene_ref": "room_0e",
        "pattern_table": 0, "palette_ref": "palette.room0e_sprites",
        "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
    })
    rd["sprite_sources"] = sources
    rd["oam_comparison_note"] = (
        "Semantic OAM compares player metasprite blocks, declarative T02 overlap objects (Room 0 handlers and Room 0x0E entries 59-62) "
        "and T13 world objects (Room 0 key; Room 0x0E records 60/11/7 visible during exploration) with the original D7DD/D7BF draw order "
        "and 8-bit wrap rules, plus handler-0 oscillating heads and chains. OAM attribute bit 5 (behind-background priority) is set by the "
        "original bank-8 $B8A3 pass for Room 0x0E and normalized out; ambient/B8C5 and $87E4 decorative sprites, HUD overlay sprite groups "
        "and F2CD meter sprites remain excluded (same scope as Phase 8/9)."
    )

    # ---- audio -------------------------------------------------------------
    ir["audio"]["waveform_status"] = (
        "Sound/music request events are reconstructed exactly: SFX 9, 12, 15 and meter display SFX 19 are emitted as events; "
        "music requests are the initial song 11 and the deferred NMI requests ($03CF/$03D0 -> $EFF0: song 8 at Room 0x0E entry and song 11 "
        "on return to Room 0). APU waveform synthesis is not reconstructed."
    )

    # ---- procedures --------------------------------------------------------
    procs = ir["behaviors"]["procedures"]

    def _add_hud_refresh(steps):
        for ins in steps:
            if ins.get("op") == "meter_add" and "hud_refresh_event" not in ins:
                ins["hud_refresh_event"] = "hud.refresh"
            for k in ("then", "else", "body"):
                if isinstance(ins.get(k), list):
                    _add_hud_refresh(ins[k])
    for p_ in procs.values():
        _add_hud_refresh(p_["steps"])

    # remove legacy hand-expanded room script procedure; replaced by declarative dispatch
    procs.pop("room_scripts", None)
    procs["t02_dispatch"] = {
        "description": "Generic $8650 T02 room-script dispatch over the active scene's declarative script_handlers in T02 table order (overlap-toggle objects $9365/$93CA and oscillating meter objects $919E).",
        "evidence": ["bank1:$8650-$86CD", "bank1:$9167-$918F", "bank1:$919E-$9220", "bank1:$9365-$942E", "fixed:$F84C-$F882", "fixed:$FC9E-$FCB5"],
        "steps": [{
            "op": "t02_handlers_tick", "room_id_var": "scene.room_id",
            "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
            "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
            "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng", "result_var": "tmp.result",
            "meter_timer_var": "meter.timer", "meter_mode_var": "player.mode",
            "meter_sound_id": 19, "meter_hud_refresh_event": "hud.refresh",
            "meter_clear_vars": ["accel", "dir.request", "input.left", "input.right"],
            "decor_state_var": "player.b5", "decor_state_on_increment": 8,
            "sound_target_var": "last_sfx_id",
        }],
    }
    procs["rng_step"] = {
        "description": "Original $FC9E 3-byte LFSR step; returns the A register result and updates rng.a/rng.b/rng.c.",
        "evidence": ["fixed:$FC9E-$FCB5", "validation:373 captured calls frames 899-2900 reproduced bit-exactly"],
        "steps": [{"op": "rng_step", "state_vars": ["rng.a", "rng.b", "rng.c"], "result_var": "tmp.rng"}],
    }
    procs["meter_tick"] = {
        "description": "Original $F374 meter tick (NMI, every frame including loading ticks): display steps toward value emitting sound 19 and setting $B5=8 on increments; timer holds. No decor_state in v0.9; v0.10 adds the $B5 side effect.",
        "evidence": ["fixed:$F374-$F3AB", "fixed:$D4CD"],
        "steps": [{
            "op": "meter_tick", "value": "meter.value", "display": "meter.display", "timer": "meter.timer",
            "mode": "player.mode", "hud_refresh_event": "hud.refresh", "sound_id": 19,
            "sound_target_var": "last_sfx_id",
            "decor_state_var": "player.b5", "decor_state_on_increment": 8,
        }],
    }
    procs["nmi_tick"] = {
        "description": "NMI-equivalent work executed at the start of every tick, including ticks where the main loop is blocked in the room load: $F374 meter tick then the $03D0 deferred song countdown/request ($D508 -> $EFF0).",
        "evidence": ["fixed:$D4CD", "fixed:$D4F6-$D50A", "fixed:$EFF0-$F003", "validation:song 8 request frame 1691 (tick 792), song 11 request frame 2821 (tick 1922)"],
        "steps": [
            call("meter_tick"),
            {"op": "audio_deferred_song_tick", "desired_var": "audio.desired_song", "current_var": "audio.current_song",
             "countdown_var": "audio.song_countdown", "song_resources": {"8": None, "11": "audio.music_song_11"}},
        ],
    }
    procs["ambient_decor_tick"] = {
        "description": "Original $874F decorative animation/RNG tick: every 64 frames when $B5 is in 0..5 it draws a new $B5 value (2/1/0) from $FC9E; when $B5==8 (set by meter display increments) it resets $B5 to 0 if meter timer $F5 is nonzero, otherwise leaves it.",
        "evidence": ["bank0:$874F-$877B", "bank0:$F3A0-$F3A3", "validation:captured RNG call schedule frames 899-2900"],
        "steps": [
        set_("tmp.a", var("frame")),
        and_("tmp.a", lit(0x3F), 8),
        if_(cmp("tmp.a", "eq", right_lit=0, width=8), [
            if_(cmp("player.b5", "eq", right_lit=8, width=8), [
                if_(cmp("meter.timer", "ne", right_lit=0, width=8), [set_("player.b5", lit(0))]),
            ], [
                if_(cmp("player.b5", "lt", right_lit=6, width=8), [
                    if_(cmp("loader.column_block", "eq", right_lit=0, width=8), [
                        {"op": "rng_step", "state_vars": ["rng.a", "rng.b", "rng.c"], "result_var": "tmp.rng"},
                        if_(cmp("tmp.rng", "lt", right_lit=3, width=8), [set_("player.b5", lit(2))], [
                            if_(cmp("tmp.rng", "lt", right_lit=6, width=8), [set_("player.b5", lit(1))], [set_("player.b5", lit(0))]),
                        ]),
                    ]),
                ]),
            ]),
        ]),
        ],
    }
    procs["ambient_b8c5_tick"] = {
        "description": "Original bank-0 $B88B-$BA4B B8C5 ambient decorative script entry: $0585 lock check, $0589 star-timer countdown, $B898 RNG call gate (frame&15==0, $0589==0, RNG>=250 and effect<8 sets $0589=(rng.a&0x3F)+$32), effect sequence advance ($B7EA), effect-specific movement state machine ($0581-$0588), and $058A cooldown decrement. Drawing at $BA4B-$BAC9 is presentation-only.",
        "evidence": ["bank0:$B88B-$BA50", "bank0:$B7EA-$B84F effect table", "bank0:$B84F-$B86E move table", "validation:captured 373 RNG calls and $0581-$058A states frames 899-2900"],
        "steps": [{
            "op": "b8c5_ambient_tick", "frame_var": "frame",
            "pos_x_lo_var": "ambient.x_lo", "pos_x_hi_var": "ambient.x_hi", "pos_y_var": "ambient.y",
            "room_var": "ambient.room", "lock_var": "ambient.lock", "seq_var": "ambient.seq",
            "effect_var": "ambient.effect", "timer_var": "ambient.timer", "star_timer_var": "ambient.star_timer",
            "cooldown_var": "ambient.cooldown", "rng_vars": ["rng.a", "rng.b", "rng.c"],
            "rng_result_var": "tmp.rng", "effect_table": "table.b8c5_effects", "move_table": "table.b8c5_moves",
            "reset_x": 0x02F4, "reset_y": 0x47, "y_wrap_max": 0xAA, "y_wrap_min": 9,
            "effect1_y_min": 8, "effect1_y_wrap": 0xA9,
            "rng_result_threshold": 0xFA, "rng_result_mask": 0x3F, "star_timer_base": 0x32, "star_effect_limit": 8,
        }],
    }
    # Capture $B5 at the original player-draw point ($D02C inside $8130, before $874F)
    pu_steps = procs["player_update"]["steps"]
    for i, ins in enumerate(pu_steps):
        if ins.get("op") == "call" and ins.get("process") == "fine_scroll_correction":
            pu_steps[i + 1:i + 1] = [
                set_("player.draw_b5", var("player.b5")),
                set_("player.draw_anim_state", var("player.anim_state")),
                set_("player.draw_anim_tile", var("player.anim_tile")),
                set_("player.draw_anim_flip", var("player.anim_flip")),
            ]
            break
    else:
        raise RuntimeError("fine_scroll_correction call not found in player_update")
    procs["start_scene_transition"] = {
        "description": "A54D/A59B transition commit plus $845E room-enter work: room/spawn, animation reset, fine=0, spawn-adjust, SFX 15, $F8E6 generic room-visit bitmap reward (room_visit_reward), $899A song table deferred-request setup, event emit and $C500 load begin. Does not clear room_ready (original $074B is only set, never cleared, by later transitions).",
        "evidence": ["bank0:$A59B-$A5C5", "bank0:$845E-$84E9", "fixed:$F8E6-$F908", "bank0:$899A", "fixed:$C500-$C712"],
        "steps": [
            set_("scene.room_id", var("tmp.target_room")),
            set_("player.world_x", var("tmp.spawn_x")),
            set_("player.screen_y", var("tmp.spawn_y")),
            set_("room.start_coord_lo", lit(0)),
            set_("room.start_coord_hi", lit(0)),
            set_("tmp.arg_state", lit(0)),
            call("set_animation_state"),
            set_("scroll.fine", lit(0)),
            set_("loader.spawn_adjust_flag", lit(1)),
            {"op": "play_sfx", "id": lit(15), "target": "last_sfx_id", "resource": "audio.sfx_15"},
            {"op": "room_visit_reward", "room_id_var": "scene.room_id",
             "visited_vars": [f"progress.visit_byte{i}" for i in range(8)],
             "group_table": "table.room_visit_group", "mask_table": "table.room_visit_bit_masks",
             "score_var": "score", "score_add": 10, "score_digits": 4},
            {"op": "table_lookup", "table": "table.song_request_by_room", "index": var("scene.room_id"),
             "result": "tmp.song", "width": 8},
            if_(cmp("tmp.song", "ne", var("audio.desired_song"), width=8), [
                set_("audio.desired_song", var("tmp.song")),
                set_("audio.song_countdown", lit(120)),
            ]),
            emit("scene.transition", {"room": var("tmp.target_room"), "transition_index": var("tmp.transition_index"),
                                      "spawn_x": var("tmp.spawn_x")}),
            {"op": "scene_load_begin", "room_id_var": "scene.room_id", "loading_var": "scene.loading",
             "ticks_left_var": "scene.load_ticks_left"},
        ],
    }
    # $888D room setup resets only queue A slots to [0,1,2,3]; queue B persists
    # across room changes (natural capture frame 2714: B=[0,0,11,60]).
    for p_ in procs.values():
        def _fix_reset(steps):
            for ins in steps:
                if ins.get("op") == "scene_load_save_reset":
                    ins["reset_queue_b"] = False
                for k in ("then", "else", "body"):
                    if isinstance(ins.get(k), list):
                        _fix_reset(ins[k])
        _fix_reset(p_["steps"])
    # tick restructure
    ir["behaviors"]["tick"] = [
        call("nmi_tick"),
        if_(cmp("scene.loading", "ne", right_lit=0, width=8), [
            call("scene_load_step"),
        ], [
            {"op": "sample_input", "target": "input_raw"},
            add("frame", lit(1), 8),
            call("scroll_follow"),
            call("player_update"),
            call("t02_dispatch"),
            call("ambient_decor_tick"),
            call("ambient_b8c5_tick"),
            call("world_objects"),
            call("inventory_and_use"),
        ]),
    ]

    # ---- unresolved / extensions / provenance ------------------------------
    keep = [u for u in ir["unresolved"] if u["id"] not in ("U16", "U17")]
    keep = [u for u in keep if "room0e_visit_bonus" not in json.dumps(u)]
    keep += [
        {"id": "U19", "description": "Room 0x0E auxiliary per-frame script stream entries $F4E1 x4 ($87E4 meter +2 objects), $9390 (ambient overlap cooldown + SFX 6), $AE0B (meter effect near world X 1300) and $F4B8 (bank-8 OAM priority pass / text VM) are not modeled.", "classification": "OUT_OF_SCOPE", "impact": "Verified scenario: none of these modifies mapped state or triggers SFX 6; $058A stays 0; $87E4/$AE0B overlaps never occur. OAM priority bit 5 added by $F4B8 is normalized out of semantic OAM."},
        {"id": "U20", "description": "B8C5 ambient effect sprite drawing ($BA4B-$BAC9) and T13/decorative OAM groups are presentation-only and excluded from semantic OAM.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Ambient state variables $0581-$058A are fully modeled and verified; drawn ambient sprites are not compared."},
        {"id": "U21", "description": "T13 item-use jump table at bank0 $8C3D ($8BC0/$8C80 path when a pickup lands while queue slots 1-3 are all nonzero) is not modeled; not reached in the verified scenario.", "classification": "OUT_OF_SCOPE", "impact": "Queue state verified exact; no $8BC0 event occurs in Room 0x0E during the scenario."},
        {"id": "U22", "description": "T02 handler-3 table extent is validated only for params 0..11 ($8C18-$8C3B); params >= 12 used by other rooms read into the $8C3D jump table and are not extracted.", "classification": "ACCEPTED_LIMITATION", "impact": "None for Room 0 (param 11) and Room 0x0E (params 8, 9)."},
        {"id": "U23", "description": "CHR-RAM T13 object tile slots ($E7-$FA) persist in original hardware across room changes; the runtime uses static per-scene CHR images (chr.room0 / chr.room0e).", "classification": "PRESENTATION_DIFFERENCE", "impact": "After return to Room 0 the 64 bytes at tiles $E7-$EA reflect Room 0x0E record-7 tiles instead of the Room 0 key tiles; background and all other CHR bytes match."},
        {"id": "U24", "description": "Original C500 32-column nametable streaming pace during the two blocking loads (frames 1572-1574 and 1614-1616) is CPU/PPU-cycle-dependent; IR holds the pre-stream map_col until the step-4 finalization, and the F883 script-index scan of the return transition is committed at load step 1 rather than mid-frame.", "classification": "ACCEPTED_LIMITATION", "impact": "Transient scroll.map_col (3 ticks per load) and scroll/script index (1 tick) differences only; all final and subsequent values exact."},
    ]
    ir["unresolved"] = keep
    ir["extensions"] = ir.get("extensions", {})
    ir["extensions"]["phase10"] = {
        "base_ir_version": "0.9.0",
        "new_constructs": [
            "scene.script_handlers (declarative T02 handler records: overlap_toggle_object, oscillating_meter_object)",
            "t02_handlers_tick", "rng_step", "room_visit_reward", "audio_deferred_song_tick", "b8c5_ambient_tick",
            "meter_tick.decor_state_var (B5=8 on display increment)",
            "scene_transitions flag_index 255 (no flag variable)",
            "t02_object_quad / t02_oscillating_group rendering sources",
            "scene_load for Room 0 (return transition)",
        ],
        "compatibility": "v0.8.0 and v0.9.0 documents remain loadable and executable; v0.10.0 is additive.",
    }
    ir["provenance"]["evidence_index"] = "output/semantic-model-v2/phase-10/evidence/evidence_index.json"
    ir["provenance"]["reconstruction_method"] = (
        "Phase 9 v0.9.0 IR extended with static ROM disassembly for T02 handlers ($8650/$919E/$9365/$93CA), T13 object setup "
        "($89CC/$F2B0), RNG ($FC9E), B8C5 ambient state machine ($B88B-$BA4B), NMI meter/song clocks ($D4CD/$D4F6/$EFF0), room visit "
        "bitmap ($F8E6) and Room 0 return load; calibrated against the Phase 10 natural-input MesenCE capture (validation only, never "
        "a reconstruction input)."
    )
    ir["provenance"]["evidence"] = sorted(set(ir["provenance"].get("evidence", []) + [
        "tools/game_ir/extract_phase10_assets.py", "tools/game_ir/build_phase10.py",
        "output/semantic-model-v2/phase-10/evidence/evidence_index.json",
        "phase10:capture natural-input frames 899-2900 (validation only)",
    ]))
    return ir


def main() -> int:
    ir = build()
    jwrite(OUT_DIR / "game_ir.json", ir)
    print("built", OUT_DIR / "game_ir.json", sha256_file(OUT_DIR / "game_ir.json")[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
