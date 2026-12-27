"""Deterministic builder for the Phase 13 Game IR v0.13.0 document.

Starts from the verified Phase 12 v0.12.0 document and applies additive Phase 13
extensions: mine elevator rooms 0x11, 0x2D, 0x2E and 0x2F as declarative scenes
with their geometry, collision, T02 handlers (5/9/10/12 newly modeled), T13
objects, room script streams, vertical lifts gated by the four elevator flags
$0738-$073B, the wrench item-use rule (handler 31 $BACC), the axe (handler 6)
and dynamite (handler 25) item-use rules, and supporting resources.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PHASE12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
PHASE13 = REPO_ROOT / "output/semantic-model-v2/phase-13"
OUT_DIR = PHASE13 / "vertical_slice"
MANIFEST = OUT_DIR / "resource_manifest.json"
BASE_IR = PHASE12 / "vertical_slice/game_ir.json"


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def lit(v): return {"lit": int(v)}
def var(v): return {"var": v}


def vdef(vid, typ, init, desc, evidence, ram=None, ram_hi=None, ephemeral=False):
    d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": evidence}
    if ram: d["ram_address"] = ram
    if ram_hi: d["ram_address_high"] = ram_hi
    if ephemeral: d["ephemeral"] = True
    return d


ROOMS = [
    {"room_id": 17, "hex": "0x11", "tag": "room11", "scene_id": "room_11", "width_tiles": 224,
     "name": "Room 0x11: countryside near the old wooden bridge over Silver Stream (wrench pickup, axe bridge)",
     "exit_load_ticks": 13},
    {"room_id": 45, "hex": "0x2D", "tag": "room2d", "scene_id": "room_2d", "width_tiles": 240,
     "name": "Room 0x2D: diamond mines near the elevator control machines (wrench controller, lifts)",
     "exit_load_ticks": 13},
    {"room_id": 46, "hex": "0x2E", "tag": "room2e", "scene_id": "room_2e", "width_tiles": 240,
     "name": "Room 0x2E: underground mines near the disused railway track (mine cart trigger, dragon egg)",
     "exit_load_ticks": 13},
    {"room_id": 47, "hex": "0x2F", "tag": "room2f", "scene_id": "room_2f", "width_tiles": 240,
     "name": "Room 0x2F: deepest and least charted tunnels of the diamond mines (dynamite blast, lifts)",
     "exit_load_ticks": 13},
]

STATE_ADDR_TO_VAR = {
    0x04E5: "t02.room0e.param25.y", 0x04E6: "t02.room0e.param25.dir",
    0x04E7: "t02.room0e.param26.y", 0x04E8: "t02.room0e.param26.dir",
    0x04E9: "t02.room0e.param27.y", 0x04EA: "t02.room0e.param27.dir",
    0x04EB: "t02.room0e.param28.y", 0x04EC: "t02.room0e.param28.dir",
    0x04ED: "t02.room0e.param29.y", 0x04EE: "t02.room0e.param29.dir",
    0x04EF: "t02.room13.h6_p3.x_lo", 0x04F0: "t02.room13.h6_p3.x_hi",
    0x04F1: "t02.room13.h6_p3.dir", 0x04F2: "t02.room13.h6_p3.timer",
    0x04F3: "t02.room15.h8.p1.counter",
    0x04F4: "t02.state_04f4", 0x04F5: "t02.state_04f5", 0x04F6: "t02.state_04f6",
}
FLAG_ADDR_TO_VAR = {
    0x0774: "script.flag_word", 0x0779: "script.flag_word5", 0x077A: "script.flag_word6",
    0x077B: "script.flag_word7", 0x077C: "script.flag_word8", 0x077D: "script.flag_word9",
}
HANDLER_STRIDE = {0: 2, 2: 0, 3: 0, 5: 2, 6: 4, 8: 5, 9: 5, 10: 4, 12: 0}
HANDLER_CPU = {0: "$919E", 2: "$9365", 3: "$93CA", 5: "$95D5", 6: "$9734", 8: "$9991", 9: "$9ADA", 10: "$9C51", 12: "$9F13"}
HANDLER_TABLE = {0: ("$8AB3", 4, "table.t02_handler0_oscillating"),
                 2: ("$8BA0", 3, "table.t02_handler2_toggle"), 3: ("$8C18", 3, "table.t02_handler3_toggle"),
                 5: ("$8C8D", 5, "table.t02_handler5_oscillating"), 6: ("$8E94", 8, "table.t02_handler6_meters"),
                 8: ("$8D4B", 7, "table.t02_handler8_bouncing_26"), 9: ("$8E01", 7, "table.t02_handler9_wander"),
                 10: ("$8F94", 8, "table.t02_handler10_moving"), 12: ("$9074", 3, "table.t02_handler12_visited_bonus")}

EV = ["bank1:$8650-$86CD", "fixed:$C200-$C2FF", "fixed:$F918-$F91F"]


def build() -> dict:
    ir = copy.deepcopy(json.loads(BASE_IR.read_text(encoding="utf-8")))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    res_by_id = {r["resource_id"]: r for r in manifest["resources"]}
    assets = OUT_DIR / "assets"

    ir["ir_version"] = "0.13.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — Mine & Elevator Reconstruction"
    ir["project"]["reconstruction"].update({
        "phase": 13,
        "slice_id": "mine_elevator_rooms_11_2d_2e_2f",
        "name": "Rooms 0x11/0x2D/0x2E/0x2F with elevator state model ($0738-$073B), wrench controller handler 31, T02 handlers 5/9/10/12, axe/dynamite item-use rules and mine script streams",
        "generator": "tools/game_ir/build_phase13.py",
        "ir_status": "verified_extension",
    })

    # ------------------------------------------------------------ variables
    vars_ = [v for v in ir["state"]["variables"] if v["id"] not in
             ("script.special_flag_05", "script.special_flag_06", "script.special_flag_07", "script.special_flag_08")]
    existing = {v["id"]: v for v in vars_}
    # clarify the renamed phase-12 variables' replacement
    def add_var(d):
        if d["id"] not in existing:
            vars_.append(d); existing[d["id"]] = d
            return True
        return False

    for vid, ram, desc, ev in [
        ("elevator.room2d_lift_enabled", "$0738",
         "Room 0x2D vertical lift enable flag ($0738 = $0733+5, lift table entry 5). Set to 1 by the wrench item-use handler 31 ($BACC) in room 0x2D; read by the $9DDC vertical lift ($9E0F/$9E84/$9EC3 via $0733,Y). Replaces Phase 12 script.special_flag_05.",
         ["bank0:$BAEA-$BAEC", "bank0:$9E0F/$9E84/$9EC3 lift table entry 5", "bank0:$9DA6+5*6"]),
        ("elevator.room2e_lift_enabled", "$0739",
         "Room 0x2E vertical lift enable flag ($0739 = $0733+6, lift table entry 6). Set to 1 by the wrench handler 31 in room 0x2D; read by the $9DDC lift (entry 6). Replaces Phase 12 script.special_flag_06.",
         ["bank0:$BAED-$BAEF", "bank0:$9E0F/$9E84/$9EC3 lift table entry 6", "bank0:$9DA6+6*6"]),
        ("elevator.room2f_lift_enabled", "$073A",
         "Room 0x2F first vertical lift enable flag ($073A = $0733+7, lift table entry 7, selected when world_x high byte < 6). Set to 1 by wrench handler 31; read by $9DDC. Replaces Phase 12 script.special_flag_07.",
         ["bank0:$BAF0-$BAF2", "bank0:$9E0F/$9E84/$9EC3 lift table entry 7", "bank0:$9DA6+7*6"]),
        ("elevator.room2f_far_lift_enabled", "$073B",
         "Room 0x2F second (far) vertical lift enable flag ($073B = $0733+8, lift table entry 8, selected when world_x high byte >= 6). Set to 1 by wrench handler 31; read by $9DDC. Replaces Phase 12 script.special_flag_08.",
         ["bank0:$BAF3-$BAF5", "bank0:$9E0F/$9E84/$9EC3 lift table entry 8", "bank0:$9DA6+8*6"]),
    ]:
        add_var(vdef(vid, "u8", 0, desc, ev, ram))

    add_var(vdef("player.control_invert", "u8", 0,
                 "Horizontal control inversion flag ($03CB). Toggled by the T02 handler 9 wandering hazard overlap ($9C13 EOR #$FF); horizontal_move uses it to swap acceleration/deceleration ($86BF-$86C8). 0 in earlier phases.",
                 ["bank0:$86BF-$86C8", "bank1:$9C10-$9C1C"], "$03CB"))
    add_var(vdef("script.flag_word5", "u8", 255,
                 "T02/visited flag byte 5 ($0779 = $0774+5). Used by Room 0x2D T02 entries via $03D2=40..47 ($C200[40..47]=5); entries 296/297 (handler 12) use bits 0/1. Holds the screen-Y while active for handler 12.",
                 ["fixed:$C200-$C2FF", "fixed:$F918-$F91F", "bank1:$9167-$918F"], "$0779"))
    add_var(vdef("script.flag_word9", "u8", 255,
                 "T02/visited flag byte 9 ($077D = $0774+9). Used by Room 0x11 T02 entries 72..78 ($03D2=72..78, $C200=9). Entries 73/74/75 (handlers 2/3) use bits 1,2,3.",
                 ["fixed:$C200-$C2FF", "fixed:$F918-$F91F", "bank1:$9167-$918F"], "$077D"))
    add_var(vdef("script.decor_state_b1", "u8", 250,
                 "Room presentation selector ($00B1), written by region scripts $87A5/$87C7 and read by bank-8 presentation code; initial value 250 ($FA) at frame 899.",
                 ["bank0:$87A5-$87C4", "bank0:$87C7-$87E1", "bank0:$8795-$879D", "bank8:$B9C1"], "$00B1"))
    add_var(vdef("mine.bridge_state", "u8", 0,
                 "Room 0x11 wooden-bridge state ($0728): set to 1 by the axe item handler 6 ($96D8) and incremented up to $10 by room script entry $95DA while drawing the bridge tiles.",
                 ["bank0:$96AA-$96E4", "bank0:$95DA-$96A7"], "$0728"))
    add_var(vdef("mine.dynamite_state", "u8", 0,
                 "Room 0x2F dynamite blast state ($0732): 1 set by dynamite item handler 25 ($9D0E); $9D1B triggers (2) then counts to $16 and resets 0 after queuing tile updates.",
                 ["bank0:$9CF2-$9D1A", "bank0:$9D1B-$9D86"], "$0732"))
    add_var(vdef("mine.cart_counter", "u8", 0,
                 "Room 0x2E mine-cart ride counter ($00BF): set to $68 on cart trigger ($99EA-$99F1) and decremented each frame while anim_state==$1D ($99A8).",
                 ["bank0:$99A2-$99FD"], "$00BF"))
    add_var(vdef("mine.cart_screen_y", "u8", 0,
                 "Room 0x2E mine-cart screen Y ($00C0): set to $31 on cart trigger; used as screen_y while riding ($99BF-$99C5).",
                 ["bank0:$99A2-$99FD"], "$00C0"))
    for addr, desc in [
        (0x04F4, "T02 shared state byte $04F4: Room 0x11 handler 9 (entry 78) rnd byte; Room 0x2E handler 8 entry 314 rnd byte."),
        (0x04F5, "T02 shared state byte $04F5: Room 0x11 handler 9 (entry 78) frame counter; Room 0x2E handler 8 entry 314 counter byte."),
        (0x04F6, "T02 shared state byte $04F6: Room 0x2D handler 10 entry 303 timer byte."),
    ]:
        add_var(vdef(f"t02.state_{addr:04x}", "u8", 0, desc, ["bank1:$8650-$86CD T02 shared state $04E5+", "bank1:$95D5/$9991/$9C51 handlers"], f"${addr:04X}"))

    # hidden-secret availability bitmap extended to the full 32 bytes $074F-$076E
    for i in range(8, 32):
        add_var(vdef(f"secret.flag_byte{i}", "u8", 255,
                     f"Hidden-secret availability bitmap byte {i} ($074F+{i}=${0x074F+i:04X}); cleared bit = secret consumed; $F920 initialises $074F-$076E to $FF.",
                     ["fixed:$F920-$F92F", "fixed:$FC53-$FC8C", "bank13:$B31F-$B3CC"], f"${0x074F+i:04X}"))
    # T13 persistent active vars for the new room records
    t13_inits = {2: 120, 5: 126, 12: 120, 19: 144, 49: 160, 57: 120, 58: 90}
    for rec, sy in t13_inits.items():
        addr = 0x05CD + 5 * rec + 3
        add_var(vdef(f"t13.record_{rec:02d}_active", "u8", sy,
                     f"Persistent T13 record {rec} compact RAM byte at ${addr:04X} ($05CD+5*{rec}+3): holds screen-Y {sy} while active, cleared to 0 by the $F2B0 pickup path.",
                     [f"phase7:t13_object_graphics.records[{rec}]", "fixed:$F2B0-$F2CC", "bank0:$888D-$8965"], f"${addr:04X}"))
    ir["state"]["variables"] = vars_

    # ------------------------------------------------------------ procedures
    procs = ir["behaviors"]["procedures"]
    # room_scripts: lift flag_vars semantic names + new configs
    rs_steps = procs["room_scripts"]["steps"]
    rs_ins = rs_steps[0]
    lift_cfg = rs_ins["lift"]
    lift_cfg["flag_vars"] = ["script.special_flag_00", "script.special_flag_01", "script.special_flag_02",
                             "script.special_flag_03", "script.special_flag_04",
                             "elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                             "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled"]
    rs_ins["region_decor_b1"] = {
        "target_var": "script.decor_state_b1",
        "profiles": {
            "$87A5": {"rules": [{"min_x": 0x30E, "max_x": 0x3AE, "value": 0x98}], "default": 0xC8},
            "$87C7": {"rules": [{"min_x": 0x490, "max_x": None, "value": 0x04},
                                {"min_x": 0x430, "max_x": None, "value": 0x4E}], "default": 0xC8},
        },
    }
    rs_ins["bridge_animation"] = {"state_var": "mine.bridge_state"}
    rs_ins["mine_cart_trigger"] = {
        "trigger_world_x_lt": 0x87, "counter_var": "mine.cart_counter", "cart_y_var": "mine.cart_screen_y",
        "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
        "start_counter": 0x68, "start_screen_y": 0x31, "release_counter": 4,
    }
    rs_ins["dynamite_blast_sequence"] = {
        "state_var": "mine.dynamite_state", "room_world_x_hi": 6, "overlap_x": 0x063B, "overlap_y": 0x48,
        "overlap_half_x": 0x14, "overlap_half_y": 0x20, "trigger_sfx_id": 8,
        "trigger_sfx_resource": "audio.sfx_8", "blast_counter": 0x16,
    }
    procs["room_scripts"]["description"] += (" v0.13: region_decor_b1 ($87A5/$87C7), bridge_animation ($95DA), "
        "mine_cart_trigger ($99A2), dynamite_blast_sequence ($9D1B), ambient_bank14_effect_befc ($F9D6->$BEFC) and explicit "
        "presentation_only/unmodeled_script_handler entries; vertical lift flag_vars renamed to semantic elevator state.")
    procs["room_scripts"]["evidence"] = list(procs["room_scripts"].get("evidence", [])) + [
        "bank0:$87A5/$87C7/$95DA/$99A2/$9D1B", "bank14:$BEFC", "bank1:$9C51/$9F13/$95D5/$9ADA"]

    # t02_dispatch: pass score/last_sfx for handler 12 / handler 9
    t02_ins = procs["t02_dispatch"]["steps"][0]
    t02_ins["score_var"] = "score"
    t02_ins["score_digits"] = 4
    t02_ins["last_sfx_var"] = "last_sfx_id"
    procs["t02_dispatch"]["description"] += (" v0.13: oscillating_bonus_object (handler 5), wandering_hazard_object (handler 9), "
        "horizontal_moving_platform (handler 10) and visited_bonus_pickup (handler 12).")
    # inventory_and_use: enable generic $8BC0 dispatch for unmatched items (v0.13)
    iu_steps = procs["inventory_and_use"]["steps"]
    found = [False]
    def walk_set_use(steps):
        for st in steps:
            if st.get("op") == "item_use_attempt":
                st.update({"inventory_record_var": "queue.b3", "dispatch_unmatched": True,
                           "dispatch_sfx_id": 12, "dispatch_sfx_resource": "audio.sfx_12",
                           "dispatch_timers_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
                           "dispatch_f2_var": "queue.f2"})
                found[0] = True
            for key in ("then", "else"):
                if isinstance(st.get(key), list):
                    walk_set_use(st[key])
    walk_set_use(iu_steps)
    if not found[0]:
        raise SystemExit("item_use_attempt not found in inventory_and_use")
    procs["inventory_and_use"]["description"] += (" v0.13: dispatch_unmatched enables the generic $8BC0 dispatch (SFX 12, timers=1, F2=1) "
        "for any item in the active slot, followed by the matched room rule's handler effects; unmatched items consume via the queue shift with no room effect.")

    # hidden_secrets: full 32-byte bitmap ($074F-$076E)
    hs_ins = procs["hidden_secrets"]["steps"][0]
    hs_ins["secret_flags"] = [f"secret.flag_byte{i}" for i in range(32)]
    procs["hidden_secrets"]["description"] = procs["hidden_secrets"]["description"].replace("$074F-$0756", "$074F-$076E (32 bytes)")
    # horizontal_move: $03CB control inversion ($86BF-$86C8)
    hm_steps = procs["horizontal_move"]["steps"]
    accel_if_idx = None
    for i, s in enumerate(hm_steps):
        if s.get("op") == "if" and isinstance(s.get("then"), list) and s["then"]:
            cond = s.get("cond", {})
            if cond.get("kind") == "compare" and cond.get("left") == {"var": "tmp.a"} and s.get("else"):
                accel_if_idx = i; break
    if accel_if_idx is None:
        raise SystemExit("horizontal_move accel branch not found")
    accel_if = hm_steps[accel_if_idx]
    swapped = copy.deepcopy(accel_if)
    swapped["then"], swapped["else"] = copy.deepcopy(accel_if["else"]), copy.deepcopy(accel_if["then"])
    hm_steps[accel_if_idx] = {
        "op": "if",
        "cond": {"kind": "compare", "left": {"var": "player.control_invert"}, "op": "eq", "right": {"lit": 0},
                 "width": 8, "signed": False},
        "then": [accel_if],
        "else": [swapped],
    }
    procs["horizontal_move"]["description"] += (" v0.13: player.control_invert ($03CB) swaps the acceleration/deceleration branch "
        "($86BF-$86C8): when nonzero, left (dir.active high bit) accelerates and right decelerates.")
    procs["horizontal_move"]["evidence"] = list(procs["horizontal_move"].get("evidence", [])) + ["bank0:$86BF-$86C8", "bank1:$9C10-$9C1C"]

    # ------------------------------------------------------------ resources
    rt = ir["resources"]
    def add_file_entry(fid, ftype, path, fmt, sha, blen, evidence, notes):
        rt["files"] = [x for x in rt["files"] if x["id"] != fid]
        rt["files"].append({"id": fid, "type": ftype, "path": path, "format": fmt, "sha256": sha,
                            "byte_length": blen, "evidence": evidence, "notes": notes})
    for r in ROOMS:
        tag = r["tag"]
        m = res_by_id[f"chr.{tag}"]
        add_file_entry(f"chr.{tag}", "chr_ram_image", f"assets/graphics/chr_{tag}.bin", "nes_2bpp_chr_2_pattern_tables",
                       m["sha256"], 8192, [f"phase13:metadata/chr_timeline_phase13.json", "phase7:room_chr_catalog_static.json"],
                       f"{r['hex']} CHR-RAM reconstructed ROM-only along visit order 0->0x0E->0x0F->0x11->0x2D->0x2E->0x2F; SHA-256 {m['sha256']}")
        for role, suffix in (("background", "bg"), ("sprites", "sprites")):
            pid = f"palette.{tag}_{suffix}"
            rt["palettes"] = [x for x in rt["palettes"] if x["id"] != pid]
            rt["palettes"].append({"id": pid, "path": f"assets/palettes/{('sprite' if suffix == 'sprites' else suffix)}_{tag}.json", "format": "json_nes_color_indices",
                                   "role": role, "evidence": [f"phase13:palette.{tag}_{suffix}", f"bank1:{res_by_id[pid]['source_cpu_address']}"]})
        rt["tilemaps"] = [x for x in rt["tilemaps"] if x["id"] != f"tilemap.{tag}"]
        rt["tilemaps"].append({
            "id": f"tilemap.{tag}", "kind": "background", "width_tiles": r["width_tiles"], "height_tiles": 24,
            "tiles_path": f"assets/tilemaps/{tag}_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
            "attributes_path": f"assets/tilemaps/{tag}_attributes.bin", "attributes_format": "u8_attribute_bytes",
            "collision_path": f"assets/tilemaps/{tag}_collision.bin", "collision_format": "u8_solid_flags_row_major",
            "tileset_ref": f"chr.{tag}", "pattern_table": 1, "palette_ref": f"palette.{tag}_bg",
            "evidence": [f"phase7:room_descriptor_inventory.json#room_maps[room_id={r['room_id']}]", f"phase13:{r['hex']} collision"],
            "notes": f"{r['hex']} {r['width_tiles']}x24 background/attributes/collision decoded generically from ROM map/descriptors/aux tables.",
        })
        for side, name in (("top", "exit_load_ticks"),):
            pass
    table_ids = list(rt["tables"])
    existing_table_ids = {t["id"] for t in table_ids}
    new_tables = []
    for rid in sorted(res_by_id):
        rec = res_by_id[rid]
        if rec["type"] == "lookup_table" and rid not in existing_table_ids:
            doc = json.loads((assets / rec["destination_path"].replace("assets/", "")).read_text(encoding="utf-8"))
            new_tables.append({"id": rid, "path": rec["destination_path"],
                               "format": "json_object_with_values_array", "element_type": "u8",
                               "length": int(doc["length"]), "evidence": list(rec.get("evidence_refs", []))[:6]})
    rt["tables"] = rt["tables"] + new_tables
    for sfx_id in (16, 8):
        aid = f"audio.sfx_{sfx_id}"
        if not any(a["id"] == aid for a in rt["audio"]):
            rt["audio"].append({"id": aid, "kind": "sfx", "path": f"assets/audio/sfx_{sfx_id}.json",
                                "format": "json_sfx_descriptor", "evidence": [f"fixed:$F98D/$F9AE[{sfx_id}]"]})

    # rendering layers
    rd = ir["rendering"]
    for r in ROOMS:
        tag = r["tag"]; sid = r["scene_id"]
        rd["layers"] = [l for l in rd["layers"] if l["id"] not in (f"background.{tag}", f"hud.{tag}")]
        rd["layers"].append({"id": f"background.{tag}", "scene_ref": sid, "kind": "background",
                             "tilemap_ref": f"tilemap.{tag}", "tileset_ref": f"chr.{tag}", "pattern_table": 1,
                             "palette_ref": f"palette.{tag}_bg", "camera_follow": True,
                             "attributes_path": f"assets/tilemaps/{tag}_attributes.bin"})
        rd["layers"].append({"id": f"hud.{tag}", "scene_ref": sid, "kind": "hud", "tilemap_ref": "tilemap.hud",
                             "tileset_ref": f"chr.{tag}", "pattern_table": 1, "palette_ref": f"palette.{tag}_bg",
                             "camera_follow": False, "y": 192, "attributes_path": "assets/tilemaps/hud_attributes.bin"})

    # ------------------------------------------------------------ scenes
    scenes = [s for s in ir["scenes"] if s["id"] not in {r["scene_id"] for r in ROOMS}]
    for r in ROOMS:
        tag = r["tag"]; sid = r["scene_id"]; rid = r["room_id"]; hex_id = r["hex"]
        meta = json.loads((assets / f"metadata/{tag}_metadata.json").read_text(encoding="utf-8"))
        stream = json.loads((assets / f"metadata/{tag}_stream.json").read_text(encoding="utf-8"))
        hdr = meta["header"]
        t02_entries = meta["room_scripts_t02"]
        # ---- T02 handlers
        state_off = 0
        handlers = []
        for e in t02_entries:
            hi = e["handler_index"]; p = e["parameter"]; idx = e["table_index"]
            stride = HANDLER_STRIDE[hi]
            start = 0x04E5 + state_off
            state_off += stride
            hid = f"{tag}.h{hi}.p{p}"
            d2 = idx & 0xFF
            flag_addr = 0x0774 + (d2 >> 3)
            flag_mask = 1 << (d2 & 7)
            base = {"id": hid, "entry_index": idx, "handler_index": hi, "handler_cpu": HANDLER_CPU[hi],
                    "parameter": p, "table_cpu": HANDLER_TABLE[hi][0], "table_entry_index": p,
                    "table_resource": HANDLER_TABLE[hi][2], "table_stride": HANDLER_TABLE[hi][1]}
            ev = [f"phase7:t02_script_table.entries[room_id={rid},handler={hi},param={p}]",
                  f"fixed:$C200[{d2}]=${d2 >> 3:02X} -> ${flag_addr:04X}; fixed:$F918[{d2 & 7}]=${flag_mask:02X}"]
            if hi == 0:
                h = {**base, "kind": "oscillating_meter_object",
                     "state_y_var": STATE_ADDR_TO_VAR[start], "state_dir_var": STATE_ADDR_TO_VAR[start + 1],
                     "tile_base_low": 147, "tile_base_high": 151, "tile_base_switch_mask": 4, "chain_tile": 155,
                     "sprite_attr": 2, "pattern_table": 0, "draw_chain_y_offset": -8, "overlap_y_offset": 20,
                     "overlap_y_half_height": 12, "overlap_x_offset": 8, "overlap_x_half_width": 16,
                     "meter_add": 20, "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "rng_trigger_max": 5, "visibility_margin": 8,
                     "evidence": ev + ["bank1:$919E-$9220", "bank1:$8AB3+param*4", "fixed:$F84C-$F882", "fixed:$F328-$F373"]}
            elif hi in (2, 3):
                h = {**base, "kind": "overlap_toggle_object", "tile_base": 207 if hi == 2 else 211,
                     "sprite_attr": 1, "pattern_table": 0, "draw_y_offset": -8, "overlap_y_offset": 16,
                     "overlap_y_extent": 10, "overlap_x_offset": 8, "overlap_x_extent": 12,
                     "flag_word_var": FLAG_ADDR_TO_VAR[flag_addr], "flag_bit": d2 & 7, "flag_mask": flag_mask,
                     "trigger_pending_var": "pickup.pending",
                     "evidence": ev + ["bank1:$9365/$93CA", "bank1:$9167-$918F"]}
            elif hi == 5:
                h = {**base, "kind": "oscillating_bonus_object",
                     "state_y_var": STATE_ADDR_TO_VAR[start], "state_dir_var": STATE_ADDR_TO_VAR[start + 1],
                     "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "umbrella_skip_vars": ["queue.b1", "queue.b2", "queue.b3"], "umbrella_record_index": 43,
                     "evidence": ev + ["bank1:$95D5-$9697", "bank1:$8C8D+param*5", "fixed:$F81A-$F84B"]}
            elif hi == 6:
                h = {**base, "kind": "moving_meter_platform",
                     "state_x_lo_var": STATE_ADDR_TO_VAR[start], "state_x_hi_var": STATE_ADDR_TO_VAR[start + 1],
                     "state_dir_var": STATE_ADDR_TO_VAR[start + 2], "state_timer_var": STATE_ADDR_TO_VAR[start + 3],
                     "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "evidence": ev + ["bank1:$9734-$985F", "bank1:$969A-$9734 init", "bank1:$8E94+param*8"]}
            elif hi == 8:
                h = {**base, "kind": "bouncing_meter_object",
                     "vectors_table": "table.t02_handler8_vectors",
                     "state_x_lo_var": STATE_ADDR_TO_VAR[start], "state_x_hi_var": STATE_ADDR_TO_VAR[start + 1],
                     "state_y_var": STATE_ADDR_TO_VAR[start + 2], "state_rnd_var": STATE_ADDR_TO_VAR[start + 3],
                     "state_counter_var": STATE_ADDR_TO_VAR[start + 4],
                     "tile_base": 160, "pattern_table": 0,
                     "evidence": ev + ["bank1:$9991-$9AAB", "bank1:$9924-$9980 init", "bank1:$8D4B+param*7 (26-entry table)"]}
            elif hi == 9:
                h = {**base, "kind": "wandering_hazard_object",
                     "state_x_lo_var": STATE_ADDR_TO_VAR[start], "state_x_hi_var": STATE_ADDR_TO_VAR[start + 1],
                     "state_y_var": STATE_ADDR_TO_VAR[start + 2], "state_rnd_var": STATE_ADDR_TO_VAR[start + 3],
                     "state_counter_var": STATE_ADDR_TO_VAR[start + 4],
                     "vectors_table": "table.t02_handler9_vectors", "fall_counter_var": "fall.counter",
                     "control_invert_var": "player.control_invert",
                     "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "friendly_rooms": [0x15, 0x16], "hit_sfx_id": 14, "hit_sfx_resource": "audio.sfx_14",
                     "evidence": ev + ["bank1:$9ADA-$9C2A", "bank1:$8E01+param*7", "bank1:$9C2B-$9C42", "fixed:$F84C-$F882"]}
            elif hi == 10:
                h = {**base, "kind": "horizontal_moving_platform",
                     "state_x_lo_var": STATE_ADDR_TO_VAR[start], "state_x_hi_var": STATE_ADDR_TO_VAR[start + 1],
                     "state_dir_var": STATE_ADDR_TO_VAR[start + 2], "state_timer_var": STATE_ADDR_TO_VAR[start + 3],
                     "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "evidence": ev + ["bank1:$9C51-$9D59", "bank1:$8F94+param*8", "fixed:$F81A-$F84B"]}
            elif hi == 12:
                h = {**base, "kind": "visited_bonus_pickup",
                     "flag_word_var": FLAG_ADDR_TO_VAR[flag_addr], "flag_mask": flag_mask,
                     "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                     "pickup_sfx_id": 16, "pickup_sfx_resource": "audio.sfx_16", "meter_add": 206, "score_add": 10,
                     "evidence": ev + ["bank1:$9F13-$9F89", "bank1:$9074+param*3", "bank1:$9167-$918F", "fixed:$F328-$F373", "fixed:$D3F4-$D413"]}
            else:
                raise SystemExit(f"unhandled handler {hi}")
            handlers.append(h)

        # ---- init handlers
        init_handlers = []
        for e in t02_entries:
            hi = e["handler_index"]; p = e["parameter"]
            if hi in (6, 8):
                init_handlers.append({"handler_index": hi,
                                      "init_kind": "moving_meter_platform_init" if hi == 6 else "bouncing_meter_object_init",
                                      "table_resource": HANDLER_TABLE[hi][2], "table_entry_index": p,
                                      "table_stride": HANDLER_TABLE[hi][1],
                                      "evidence": [f"bank1:$9FA9[{hi}]", "bank1:$969A-$9734" if hi == 6 else "bank1:$9924-$9980"]})
            else:
                init_handlers.append({"handler_index": hi, "init_kind": "noop_no_advance",
                                      "evidence": [f"bank1:$9FA9[{hi}]=$9FC3 stub"]})
        # coalesce noops not required; keep table order for exact documentation
        # ---- world objects
        world_objects = []
        for o in meta["t13_objects"]:
            rec = o["record_index"]; slot = o["object_index"]
            base_tile = 0xD7 + 4 * slot
            world_objects.append({
                "id": f"{tag}.t13_record_{rec:02d}", "kind": "t13_object", "record_index": rec,
                "object_index": slot, "world_x": o["world_x"], "screen_y": o["screen_y"],
                "source_tiles_cpu": o["source_tiles_cpu"], "source_tiles_bank": 3,
                "rendering": {"tiles": {"top_left": base_tile, "top_right": base_tile + 1,
                                        "bottom_left": base_tile + 2, "bottom_right": base_tile + 3},
                              "attr": 0, "pattern_table": 0, "palette_ref": f"palette.{tag}_sprites"},
                "interaction": {"kind": "collectible", "active_var": f"t13.record_{rec:02d}_active",
                                "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
                "evidence": [f"phase7:t13_object_graphics.records[{rec}]", "bank0:$888D-$8965", "bank0:$8966-$8A62",
                             "fixed:$F2B0-$F2CC", f"phase13:{hex_id} T13 record"],
            })

        # ---- room script stream entries
        stream_entries = []
        stream_semantics = {
            "t13_slot_scan": ("$8966 T13 slot setup/scan (scans 10 slots by $89CC; collectibles handled by world_objects_tick).", False, "bank0:$8966-$8A62"),
            "meter_bonus_object": ("$F4E1 shim reads 3 parameter bytes (world_x lo/hi, screen_y) then switches to bank 0 and calls $87E4; visible when (world_x-left) high byte is 0; F81A overlap trigger_y=screen_y+8, half_x=9, y_extent=26; on overlap $F328(+2) meter add.", False, "bank0:$87E4-$882C"),
            "oam_priority_pass_alt": ("$F4DB shim reads one byte and jumps to bank 8 $B8D3 (OAM priority pass variant); presentation-only.", True, "fixed:$F4DB-$F4DE"),
            "vertical_lift_object": ("$9DDC-$9FED room table ($9DA6 stride 6) vertical lift object; overlap F81A(x,state_y,9,26), proximity/armed/ride state machine, SFX 14/18, player anim 0x12 ride, flag-gated by $0733+entry index (the four mine lifts use $0738-$073B).", False, "bank0:$9DDC-$9FED"),
            "ambient_bank14_effect_befc": ("fixed $F9D6 selects bank 14 and jumps $BEFC (variant of the ambient effect that skips the $B4 negative clamp): every 4th frame $B4 update, $B5=4 in [$81,$C7], RNG OAM fill loop from cursor $15, presentation sprites.", False, "bank14:$BEFC-$BF30"),
            "control_machine_draw": ("$BAFC-$BB79 control-machine draw: reads $0738; when nonzero and 2<=world_x_hi<5 draws the enabled control-machine tiles at x=$03E8 via $D7BF (presentation-only; modeled as presentation_only).", True, "bank0:$BAFC-$BB79"),
            "region_decor_b1_room2d": ("$87C7-$87E3 sets presentation selector $B1 by world_x thresholds ($490 -> $04, $430 -> $4E, else $C8); modeled as region_decor_b1.", False, "bank0:$87C7-$87E3"),
            "region_decor_b1_room11": ("$87A5-$87C4 sets presentation selector $B1 = $98 when $30E<=world_x<$3AE else $C8; modeled as region_decor_b1.", False, "bank0:$87A5-$87C4"),
            "bank8_presentation": ("$FC2B selects bank 8 and jumps $B9FA (presentation-only).", True, "fixed:$FC2B-$FC32"),
            "decor_animation_room11": ("$A30D/$A319 animated decor list ($A3C6, count $1F), state $B2 only; presentation-only.", True, "bank0:$A30D-$A3C5"),
            "decor_animation_room2f": ("$A2F9/$A319 animated decor list ($A456, count $17), state $B2 only; presentation-only.", True, "bank0:$A2F9-$A3C5"),
            "bridge_animation": ("$95DA-$96A7: if $0728==0 no-op; else increments $0728 up to $10 and draws the opened-bridge tile chain via $D7BF (presentation); $0728 set by axe handler 6.", False, "bank0:$95DA-$96A7"),
            "bonus_entity_group_room11": ("$B252-$B33F six bonus entities ($0517-$051E state per entity), RNG spawn/reset, F81A overlap meter +5 (only when queue B does not hold record $2B): NOT reconstructed in Phase 13 (documented dependency).", False, "bank0:$B252-$B33F"),
            "bonus_entity_group_room2f": ("$B129-$B24F six bonus entities (RNG spawn), F81A overlap meter +8: NOT reconstructed in Phase 13 (documented dependency).", False, "bank0:$B129-$B24F"),
            "mine_cart_trigger": ("$99A2-$99F7: when anim_state != $1D draws the cart object and at world_x<0x87 (hi byte 0) requests anim state $1D, sets $BF=$68/$C0=$31; while anim_state==$1D decrements $BF and moves the player (screen_y=1 at release counter<4, else world_x=$BF, screen_y=$C0) until the top exit record $C859 (threshold 200) routes to special stub 0x7D.", False, "bank0:$99A2-$99F7"),
            "dragon_egg_lair_effect": ("$B43F-$B684: scans inventory queue B slots 1..3 for dragon egg records $30/$31; drives the dragon nest effect/state at x>=$0670 (state $0517-$0528, RNG/SFX4): NOT reconstructed in Phase 13 (documented dependency).", False, "bank0:$B43F-$B684"),
            "dynamite_blast_sequence": ("$9D1B-$9D86: when room 0x2F, world_x_hi==6, anim_state==$10, $0732==1 and F84C(center 1595,72 half 20x32) overlap -> SFX 8, $0732=2; state 1 draws held object; states 2..$16 count and at $16 queue two $9754 tile updates and reset $0732=0.", False, "bank0:$9D1B-$9D86"),
        }
        kind_map = {"t13_slot_scan": "t13_slot_scan", "meter_bonus_object": "meter_bonus_object",
                    "oam_priority_pass_alt": "oam_priority_pass_alt", "vertical_lift_object": "vertical_lift_object",
                    "ambient_bank14_effect_befc": "ambient_bank14_effect_befc",
                    "control_machine_draw": "presentation_only",
                    "region_decor_b1_room2d": "region_decor_b1", "region_decor_b1_room11": "region_decor_b1",
                    "bank8_presentation": "bank8_presentation",
                    "decor_animation_room11": "decor_animation", "decor_animation_room2f": "decor_animation",
                    "bridge_animation": "bridge_animation",
                    "bonus_entity_group_room11": "unmodeled_script_handler",
                    "bonus_entity_group_room2f": "unmodeled_script_handler",
                    "mine_cart_trigger": "mine_cart_trigger",
                    "dragon_egg_lair_effect": "unmodeled_script_handler",
                    "dynamite_blast_sequence": "dynamite_blast_sequence"}
        room15_lift_rc = next(e for e in next(s for s in ir["scenes"] if s["id"] == "room_15")["room_script_stream"]["entries"]
                              if e["kind"] == "vertical_lift_object")["render_config"]
        for se in stream["entries"]:
            ex_kind = se["kind"]
            sem, pres, ev_ref = stream_semantics[ex_kind]
            params = se.get("parameters", {})
            ir_kind = kind_map[ex_kind]
            entry = {"id": f"{tag}.script.{se['order']:02d}", "order": se["order"], "stream_offset": se["stream_offset"],
                     "handler_shim_cpu": se["handler_shim_cpu"], "handler_cpu": se["handler_cpu"],
                     "handler_bank": se["handler_bank"], "kind": ir_kind, "parameters": params,
                     "parameter_bytes_hex": se["parameter_bytes_hex"], "trigger": "every_normal_frame",
                     "presentation_only": pres, "semantics": sem,
                     "evidence": [f"bank1:{stream['stream_cpu']}", "fixed:$F482-$F4B7", ev_ref]}
            if ir_kind == "vertical_lift_object":
                entry["render_config"] = copy.deepcopy(room15_lift_rc)
            stream_entries.append(entry)

        # ---- exit lists
        def rec(threshold, target, cpu, scene, modeled, **extra):
            d = {"threshold": threshold, "target_room": target, "record_cpu": cpu, "target_scene": scene, "modeled": modeled}
            if modeled:
                d["load_ticks"] = r["exit_load_ticks"]
            d.update(extra)
            return d
        if rid == 17:
            exit_lists = {
                "top": {"list_pointer_cpu": "$C778", "records": [
                    rec(65535, 15, "$C778", "room_15", True,
                        evidence=["phase7:exit_lists[0x11][0]", "fixed:$C778", "validation:Phase 12 probe_room15_right_exit frames 4126-4140 (13-tick load)"])],
                    "evidence": ["phase7:exit_lists[0x11]", "fixed:$C778-$C77A"]},
                "bottom": {"list_pointer_cpu": "$C77B", "records": [
                    rec(1000, 45, "$C77B", "room_2d", True, evidence=["phase7:exit_lists[0x11][1]", "fixed:$C77B", "threshold 1000 selects room 0x2D"]),
                    rec(65535, 18, "$C77E", None, False, evidence=["phase7:exit_lists[0x11][2]", "fixed:$C77E", "target Room 0x12 not reconstructed"])],
                    "evidence": ["phase7:exit_lists[0x11]", "fixed:$C77B-$C780"]},
            }
        elif rid == 45:
            exit_lists = {
                "top": {"list_pointer_cpu": "$C853", "records": [
                    rec(65535, 17, "$C853", "room_11", True, evidence=["phase7:exit_lists[0x2D][0]", "fixed:$C853"])],
                    "evidence": ["phase7:exit_lists[0x2D]", "fixed:$C853-$C855"]},
                "bottom": {"list_pointer_cpu": "$C856", "records": [
                    rec(65535, 46, "$C856", "room_2e", True, evidence=["phase7:exit_lists[0x2D][1]", "fixed:$C856"])],
                    "evidence": ["phase7:exit_lists[0x2D]", "fixed:$C856-$C858"]},
            }
        elif rid == 46:
            exit_lists = {
                "top": {"list_pointer_cpu": "$C859", "records": [
                    rec(200, 125, "$C859", None, False, evidence=["phase7:exit_lists[0x2E][0]", "fixed:$C859", "target 0x7D = mine-cart special stub (static stub $E25D) not reconstructed"]),
                    rec(65535, 45, "$C85C", "room_2d", True, evidence=["phase7:exit_lists[0x2E][1]", "fixed:$C85C"])],
                    "evidence": ["phase7:exit_lists[0x2E]", "fixed:$C859-$C85E"]},
                "bottom": {"list_pointer_cpu": "$C85F", "records": [
                    rec(65535, 47, "$C85F", "room_2f", True, evidence=["phase7:exit_lists[0x2E][2]", "fixed:$C85F"])],
                    "evidence": ["phase7:exit_lists[0x2E]", "fixed:$C85F-$C861"]},
            }
        else:
            exit_lists = {
                "top": {"list_pointer_cpu": "$C862", "records": [
                    rec(65535, 46, "$C862", "room_2e", True, evidence=["phase7:exit_lists[0x2F][0]", "fixed:$C862"])],
                    "evidence": ["phase7:exit_lists[0x2F]", "fixed:$C862-$C864"]},
                "bottom": {"list_pointer_cpu": "$C865", "records": [
                    rec(65535, 47, "$C865", "room_2f", True, evidence=["phase7:exit_lists[0x2F][1]", "fixed:$C865", "self-loop default record"])],
                    "evidence": ["phase7:exit_lists[0x2F]", "fixed:$C865-$C867"]},
            }

        # ---- item use rules
        def hitbox_rule(rule_id, record, tx, cy, hx, hy, set_vars, evidence, handler_kind_note):
            return {"id": rule_id, "handler_kind": "hitbox_room_action", "source_room": rid,
                    "required_record_index": record, "inventory_record_var": "queue.b3",
                    "trigger_x": tx, "center_y": cy, "half_x": hx, "half_y": hy,
                    "set_vars": [{"var": v, "value": val} for v, val in set_vars],
                    "timers_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
                    "f2_var": "queue.f2", "score_var": "score", "score_add": 10, "score_digits": 4,
                    "last_sfx_var": "last_sfx_id", "sfx_id": 12, "sfx_resource": "audio.sfx_12",
                    "evidence": evidence}
        item_rules = []
        if rid == 17:
            item_rules.append(hitbox_rule(
                "room11.record19_axe_bridge", 19, 870, 100, 16, 30, [("mine.bridge_state", 1)],
                ["bank0:$96AA-$96E4 item-use handler 6 (axe) room 0x11 F84C(center 870,100 half 16x30): $8C30, $9754 tile updates, $0728=1, score +10",
                 "bank0:$8BC0-$8C2C dispatch SFX 12/timers", "roundtrip: record 19 is picked in room 0x2E"], "handler 6"))
        if rid == 45:
            item_rules.append(hitbox_rule(
                "room2d.record02_wrench_control_machine", 2, 1017, 160, 24, 10,
                [("elevator.room2d_lift_enabled", 1), ("elevator.room2e_lift_enabled", 1),
                 ("elevator.room2f_lift_enabled", 1), ("elevator.room2f_far_lift_enabled", 1)],
                ["bank0:$BACC-$BAFB item-use handler 31 (wrench): room==$2D, $20/$21=$03F9, A=$A0, X=$18, Y=$0A, $F84C overlap, $8C30, $0738-$073B=1, score +10",
                 "bank0:$8BC0-$8C2C dispatch SFX 12/timers", "fixed:$F84C-$F882 overlap"], "handler 31"))
        if rid == 47:
            item_rules.append(hitbox_rule(
                "room2f.record61_dynamite", 61, 1500, 72, 20, 32, [("mine.dynamite_state", 1)],
                ["bank0:$9CF2-$9D1A item-use handler 25 (dynamite) room 0x2F F84C(center 1500,72 half 20x32): $8C30, $0732=1, score +10",
                 "bank0:$8BC0-$8C2C dispatch SFX 12/timers"], "handler 25"))
        # ---- scene object
        max_left = r["width_tiles"] * 8 - 256
        scene = {
            "id": sid, "name": r["name"], "room_id": rid,
            "width_tiles": r["width_tiles"], "height_tiles": 24,
            "background_tilemap_ref": f"tilemap.{tag}", "collision_map_ref": f"tilemap.{tag}",
            "sprite_palette_ref": f"palette.{tag}_sprites",
            "room_scripts": [], "unmodeled_room_scripts": [],
            "load": {
                "loader": "ordinary_room_change", "ticks": 14,
                "width_blocks": hdr["width_in_4tile_blocks"],
                "start_coord": int(hdr["start_coord_word_hex"].replace("$", ""), 16),
                "script_table_start_index": t02_entries[0]["table_index"],
                "script_table_end_index": t02_entries[-1]["table_index"] + 1,
                "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
                "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
                "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
                "t02_init_handlers": init_handlers,
                "evidence": [f"phase7:room_descriptor_inventory.json#room_headers[room_id={rid}]",
                             "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C",
                             f"phase13:{hex_id} load metadata"],
            },
            "camera": {"mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192,
                       "follow_center_x": 128, "initial_left_x": 0, "max_left_x": max_left,
                       "bounds_note": f"{hex_id} exit-list entry adjusts world_x by start-coord delta (start_coord ${int(hdr['start_coord_word_hex'][1:], 16):04X}); 32-iteration centering yields left=world_x-128; max_left_x={max_left}."},
            "out_of_scope": [
                f"{hex_id} save/checkpoint state outside CPU RAM is not modeled (no battery RAM).",
                "OAM sprite cursor accounting for the new mine drawings (T13 objects, T02 handlers 5/9/10/12, meter bonus groups, control machine, bridge, bonus entity groups, ambient fill) is not modeled; oam.cursor differs are classified PRESENTATION_DIFFERENCE in differential verification.",
                "Bonus entity groups ($B252 room 0x11, $B129 room 0x2F) and the dragon egg lair effect ($B43F room 0x2E) are declared as unmodeled_script_handler entries with static semantics; their RAM state is not mapped or compared.",
                "Tile updates queued by $9754 (axe bridge, dynamite blast) are presentation-only nametable writes in this model; dynamic background changes are not reflected in the static tilemap resources.",
                "Special stub 0x7D (mine cart ride) target scene is not reconstructed; the 0x2E top exit record threshold 200 is declared unmodeled.",
            ],
            "script_handlers": handlers,
            "world_objects": world_objects,
            "scene_transitions": [],
            "item_use_rules": item_rules,
            "exit_lists": exit_lists,
            "room_script_stream": {
                "stream_cpu": stream["stream_cpu"], "stream_bank": 1,
                "stream_resource": stream["stream_resource"], "dispatch_cpu": "$F48A", "dispatch_bank": "fixed",
                "terminator_hex": stream["terminator_hex"], "entries": stream_entries,
                "evidence": ["fixed:$F482-$F4B7", f"bank1:{stream['stream_cpu']}", "phase13:evidence/room_script_handlers.json"],
            },
        }
        scenes.append(scene)
    ir["scenes"] = scenes

    # ------------------------------------------------------------ rendering sprite sources
    srcs = [s for s in rd["sprite_sources"] if not s["id"].startswith(("sprite.room11.", "sprite.room2d.", "sprite.room2e.", "sprite.room2f.", "sprite.t02.room11.", "sprite.t02.room2d.", "sprite.t02.room2e.", "sprite.t02.room2f."))]
    for r in ROOMS:
        tag = r["tag"]; sid = r["scene_id"]
        pal = f"palette.{tag}_sprites"
        scene = next(s for s in ir["scenes"] if s["id"] == sid)
        for obj in scene["world_objects"]:
            srcs.append({"id": f"sprite.{tag}.{obj['id'].split('.')[-1]}", "kind": "world_object_quad", "scene_ref": sid,
                         "object_id": obj["id"], "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
                         "palette_ref": pal})
        for h in scene["script_handlers"]:
            if h["kind"] == "overlap_toggle_object":
                srcs.append({"id": f"sprite.t02.{tag}.h{h['handler_index']}p{h['parameter']}", "kind": "t02_object_quad",
                             "scene_ref": sid, "handler_id": h["id"], "pattern_table": 0, "palette_ref": pal,
                             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
            elif h["kind"] in ("oscillating_meter_object",) and not any(
                    s["id"] == f"sprite.{tag}.oscillating" for s in srcs):
                srcs.append({"id": f"sprite.{tag}.oscillating", "kind": "t02_oscillating_group", "scene_ref": sid,
                             "pattern_table": 0, "palette_ref": pal,
                             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
            elif h["kind"] == "moving_meter_platform":
                srcs.append({"id": f"sprite.{tag}.h6_p{h['parameter']}_platform", "kind": "t02_moving_meter_platform_group",
                             "scene_ref": sid, "handler_id": h["id"], "pattern_table": 0, "palette_ref": pal,
                             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
            elif h["kind"] == "bouncing_meter_object":
                srcs.append({"id": f"sprite.{tag}.h8_bouncing", "kind": "t02_bouncing_group", "scene_ref": sid,
                             "handler_id": h["id"], "pattern_table": 0, "palette_ref": pal,
                             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
        if any(e["kind"] == "meter_bonus_object" for e in scene["room_script_stream"]["entries"]):
            srcs.append({"id": f"sprite.{tag}.meter_bonus", "kind": "meter_bonus_group", "scene_ref": sid,
                         "pattern_table": 0, "palette_ref": pal,
                         "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
        for e in scene["room_script_stream"]["entries"]:
            if e["kind"] == "vertical_lift_object":
                srcs.append({"id": f"sprite.{tag}.vertical_lift", "kind": "vertical_lift_group", "scene_ref": sid,
                             "stream_entry_id": e["id"], "pattern_table": 0, "palette_ref": pal,
                             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    rd["sprite_sources"] = srcs

    # ------------------------------------------------------------ provenance / extensions / unresolved
    prov = ir["provenance"]
    prov["phase13_evidence_index"] = "evidence/rom_evidence_manifest.json"
    prov["phase13_static_evidence"] = [
        "evidence/room_dossiers.json", "evidence/elevator_state_provenance.json", "evidence/wrench_handler_31.json",
        "evidence/item_use_handlers.json", "evidence/t02_handlers.json", "evidence/room_script_handlers.json",
        "evidence/special_stubs.json", "evidence/t13_mine_records.json",
    ]
    ir["extensions"]["phase13"] = {
        "scenes_added": [r["scene_id"] for r in ROOMS],
        "new_t02_handler_kinds": ["oscillating_bonus_object (handler 5 $95D5)", "wandering_hazard_object (handler 9 $9ADA)",
                                  "horizontal_moving_platform (handler 10 $9C51)", "visited_bonus_pickup (handler 12 $9F13)"],
        "new_script_handler_kinds": ["region_decor_b1", "bridge_animation", "mine_cart_trigger", "dynamite_blast_sequence",
                                     "ambient_bank14_effect_befc", "presentation_only", "oam_priority_pass_alt",
                                     "bank8_presentation", "decor_animation", "unmodeled_script_handler"],
        "elevator_state_model": {
            "flags": {"elevator.room2d_lift_enabled": "$0738", "elevator.room2e_lift_enabled": "$0739",
                      "elevator.room2f_lift_enabled": "$073A", "elevator.room2f_far_lift_enabled": "$073B"},
            "writer": "room_2d item_use_rules[room2d.record02_wrench_control_machine] (handler 31 $BACC, room 0x2D only, hitbox center 1017,160 half 24x10)",
            "readers": "room_scripts vertical_lift_object $9DDC flag_vars entries 5..8; control machine draw $BAFC reads $0738 (presentation_only)",
            "semantic_rename": "Phase 12 script.special_flag_05..08 renamed to elevator.* (same RAM addresses; lift flag_vars updated).",
        },
        "item_use_rules_added": ["room11.record19_axe_bridge (handler 6 $96AA)",
                                 "room2d.record02_wrench_control_machine (handler 31 $BACC)",
                                 "room2f.record61_dynamite (handler 25 $9CF2)"],
        "world_graph_ref": "evidence/world_graph.json",
        "chr_timeline_ref": "metadata/chr_timeline_phase13.json",
        "preserved_versions": ["0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0"],
    }

    # unresolved updates
    unresolved = ir["unresolved"]
    for u in unresolved:
        if u["id"] == "U03":
            u["description"] = ("$03C9 auto-movement branch is not modeled; $03CB inverted-control branch (player.control_invert) IS modeled "
                                "since v0.13 via horizontal_move ($86BF-$86C8); both are zero in the earlier slices.")
            u["impact"] = "None for verified Phase 8-12 scenarios; Phase 13 models $03CB for T02 handler 9 overlaps and keeps $03C9 unmodeled."
    new_u = [
        ("U39", "Room 0x11 bonus entity group ($B252), Room 0x2F bonus entity group ($B129) and Room 0x2E dragon egg lair effect ($B43F): gameplay semantics partially decoded, state $0517-$0528 not reconstructed in IR (unmodeled_script_handler).", "ACCEPTED_LIMITATION", "Meter bonus interactions in 0x11/0x2F and the dragon nest sequence are not reproduced; scenarios avoid relying on them."),
        ("U40", "Special stub 0x7D (mine cart ride) target of room 0x2E top exit record $C859 threshold 200 is not reconstructed; in-room cart trigger ($99A2) state $1D is modeled.", "OUT_OF_SCOPE", "Mine-cart minigame is reached by natural play only via the 0x2E top exit; not differentially verified."),
        ("U41", "OAM sprite cursor accounting for new mine drawings and item-use thrown-item display slot are not modeled; presentation-only.", "PRESENTATION_DIFFERENCE", "oam.cursor differences in Phase 13 rooms are classified PRESENTATION_DIFFERENCE; semantic OAM source checks cover only player, world objects, and modeled T02/script groups."),
        ("U42", "Death/reset behaviour of the elevator flags ($0738-$073B) not observed; no room-change or load path clears them in static analysis.", "UNKNOWN", "Persistence across room transitions verified; session-death reset remains unverified."),
        ("U43", "Cymbals conflict: T13 record 58 placed in room 0x2D by ROM; handler 24 room branch requires room 0x06; guide claims under-bridge area. Not resolved by Phase 13.", "UNKNOWN", "Record 58 preserved as static world object in room_2d; handler 24 not modeled as item-use rule."),
        ("U44", "Room 0x2D/0x2E/0x2F exits and lifts beyond the naturally captured route are statically modeled but only partially runtime-observed.", "ACCEPTED_LIMITATION", "See PHASE13_OPEN_QUESTIONS.md for the observed subset."),
    ]
    have = {u["id"] for u in unresolved}
    for uid, desc, cls, impact in new_u:
        if uid not in have:
            unresolved.append({"id": uid, "description": desc, "classification": cls, "impact": impact})

    return ir


def main() -> int:
    ir = build()
    jwrite(OUT_DIR / "game_ir.json", ir)
    from game_ir.loader import load_game_ir
    doc = load_game_ir(OUT_DIR / "game_ir.json")
    print("built Game IR v0.13.0;", len(ir["state"]["variables"]), "variables;", [s["id"] for s in ir["scenes"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
