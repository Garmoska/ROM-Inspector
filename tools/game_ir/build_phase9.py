"""Deterministic builder for the Phase 9 Game IR v0.9.0 document.

Starts from the verified Phase 8 v0.8.0 Room-0 IR and applies explicit,
additive Phase 9 extensions: B-button interaction, T13 key pickup + inventory
queue, item/door use, scripted scene transition, multi-tick ordinary room-change
load, Room 0x0E resources/rendering and the corrected HUD life-icon semantics.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8_IR = REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/game_ir.json"
PHASE9 = REPO_ROOT / "output/semantic-model-v2/phase-9"
OUT_DIR = PHASE9 / "vertical_slice"
MANIFEST = OUT_DIR / "resource_manifest.json"
ASSET_BASE = OUT_DIR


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
def cmp(left, op, right, width=8, signed=False, left_lit=None, right_lit=None):
    l = lit(left_lit) if left_lit is not None else (var(left) if left is not None else None)
    r = lit(right_lit) if right_lit is not None else (var(right) if right is not None else None)
    return {"kind": "compare", "left": l, "op": op, "right": r, "width": width, "signed": signed}
def truthy(ref, width=8):
    return {"kind": "truthy", "value": ref if isinstance(ref, dict) else var(ref), "width": width}
def all_(conds): return {"kind": "all", "conditions": conds}
def any_(conds): return {"kind": "any", "conditions": conds}
def if_(cond, then, else_=None):
    d = {"op": "if", "cond": cond, "then": then}
    if else_ is not None: d["else"] = else_
    return d
def call(proc): return {"op": "call", "process": proc}
def emit(event, values=None):
    d = {"op": "emit", "event": event}
    if values: d["values"] = values
    return d
def vdef(vid, typ, init, desc, evidence, ram=None, ram_hi=None, ephemeral=False):
    d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": evidence}
    if ram: d["ram_address"] = ram
    if ram_hi: d["ram_address_high"] = ram_hi
    if ephemeral: d["ephemeral"] = True
    return d


def build() -> dict:
    ir = copy.deepcopy(json.loads(PHASE8_IR.read_text(encoding="utf-8")))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    res_by_id = {r["resource_id"]: r for r in manifest["resources"]}

    ir["ir_version"] = "0.9.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — Room 0 Key, Door and Room 0x0E Transition"
    ir["project"]["reconstruction"].update({
        "phase": 9,
        "slice_id": "room0_key_door_room0e",
        "name": "Room 0: acquire key, unlock door, transition to Room 0x0E",
        "generator": "tools/game_ir/build_phase9.py",
        "ir_status": "vertical_slice_verified",
    })
    ir["project"]["coordinate_system"]["room_size_px"] = [2496, 192]
    ir["project"]["timing"]["tick_order_note"] = (
        "One tick = one 60 Hz gameplay frame. Normal ticks mirror the original loop: sample input, frame counter + meter tick, "
        "$C9C4 scroll streamer, $8130 player update, $8650 room scripts, T13 world-object interaction, then $8AE4/$8AA4 inventory/action logic. "
        "During the blocking ordinary room-change load (14 ticks after transition) the original main loop is suspended in A54D->83F2->C500: "
        "input sampling, frame increment and normal gameplay do not run; only scene_load_step executes. Room 0 is 480x192, Room 0x0E is 2496x192."
    )

    # input: add B button action (bit 6 already in action_bit_positions)
    if not any(a["id"] == "b" for a in ir["input"]["actions"]):
        ir["input"]["actions"].append({"id": "b", "buttons": ["b"], "semantics": "held"})
    ir["input"]["tick_order"] = "sample_input runs first on normal ticks; loading ticks suspend input sampling as in the original blocking C500 room load."

    # ---- state variables ----------------------------------------------------
    vars_ = ir["state"]["variables"]
    vars_ = [v for v in vars_ if v["id"] != "lives"]
    new_vars = [
        vdef("hud.life_icons", "u8", 2,
             "Number of HUD life icons drawn in the static HUD overlay (2 in both verified rooms). Phase 9 correction: $0582 is NOT the live HUD life value; it is part of the bank-0 B8C5 decorative animation/timer state and changes 2->3 at frame 1252 while captured HUD tiles stay two $D3 icons. Not RAM-mapped.",
             ["validation:captured HUD row3 cols 23-24 unchanged across frames 899,1251,1252,1590", "phase8:HUD overlay retained; $0582 mapping corrected under U12"]),
        vdef("dialog.active", "u8", 0, "Dialog/message active guard ($BF); B action is ignored while nonzero. Stays 0 in this scenario.", ["bank0:$8AEA-$8AEC"], "$00BF"),
        vdef("scene.room_id", "u8", 0, "Current room/scene identifier ($93). Selects the active IR scene for collision, rendering, transitions and load.", ["bank0:$83E9/$A59B", "bank0:$C500-$C505"], "$0093"),
        vdef("scene.loading", "u8", 0, "Semantic loader-active flag. Set on transition commit; while nonzero the tick executes only scene_load_step (original main loop blocked inside A54D->83F2->C500). No direct RAM byte.", ["disasm:bank0:$A54D-$A5C5", "disasm:bank0:$83F2-$852C", "validation:frames 1572-1585"], ephemeral=False),
        vdef("scene.load_ticks_left", "u8", 0, "Remaining ticks of the multi-tick ordinary room-change load (14 for Room 0x0E). No direct RAM byte.", ["validation:probe capture frames 1572-1585"], ephemeral=False),
        vdef("scene.room_ready", "u8", 0, "Room-script/load-ready flag ($074B): cleared at transition, set at load completion (frame 1585).", ["bank0:$A5BE-$A5C1", "validation:frame 1585"], "$074B"),
        vdef("room.start_coord_lo", "u8", 0, "Header start_coord low byte ($91), loaded by C500 from header[1].", ["bank0:$C527-$C52A"], "$0091"),
        vdef("room.start_coord_hi", "u8", 0, "Header start_coord high byte ($92), loaded by C500 from header[2].", ["bank0:$C52B-$C52F"], "$0092"),
        vdef("loader.spawn_adjust_flag", "u8", 0, "Transition spawn-adjust flag ($03C6): set by A54D so C500 keeps absolute spawn world X; cleared by C500 header load.", ["bank0:$A5AA-$A5AD", "bank0:$C530-$C54F"], "$03C6"),
        vdef("room.script_start_index", "u8", 0, "T02 dispatch scan start index ($03D1) for current room; 0 for Room 0, 54 for Room 0x0E.", ["bank0:$F883/$868F dispatch scan", "validation:frame 1572"], "$03D1"),
        vdef("room.script_end_index", "u8", 2, "T02 dispatch scan end index ($03D2) after current room entries; 2 for Room 0, 63 for Room 0x0E.", ["bank0:$F883/$868F dispatch scan", "validation:frame 899/1572"], "$03D2"),
        vdef("progress.visited_flag0", "u8", 0, "First visited/transition-armed flag ($073D bit-array byte 0). Set when the key is used at the Room 0 door.", ["bank0:$8CC1", "bank0:$A56B-$A573"], "$073D"),
        vdef("progress.room0e_visit_bonus_paid", "u8", 0, "Semantic first-visit reward flag for Room 0x0E. Original F8E6 uses visited-room bitmask at $0712 / $C200 room-group table; bit semantics summarized as this scene flag for the verified path.", ["fixed:$F8E6-$F908", "validation:score +10 at frame 1571"]),
        vdef("saved.player_world_x_lo", "u8", 160, "Post-load saved player world X low ($03BF), copied at C500 completion.", ["bank0:$84EF-$84F3"], "$03BF"),
        vdef("saved.player_world_x_hi", "u8", 0, "Post-load saved player world X high ($03C0).", ["bank0:$84F4-$84F8"], "$03C0"),
        vdef("saved.player_screen_y", "u8", 176, "Post-load saved player screen Y ($03C1).", ["bank0:$84F9-$84FD"], "$03C1"),
        vdef("queue.timer0", "u8", 0, "Inventory/action queue slot 0 timer ($95).", ["bank0:$8AA4-$8AE2", "bank0:$F2B0-$F2CC"], "$0095"),
        vdef("queue.timer1", "u8", 0, "Inventory/action queue slot 1 timer ($96).", ["bank0:$8AA4-$8AE2"], "$0096"),
        vdef("queue.timer2", "u8", 0, "Inventory/action queue slot 2 timer ($97).", ["bank0:$8AA4-$8AE2"], "$0097"),
        vdef("queue.timer3", "u8", 0, "Inventory/action queue slot 3 timer ($98).", ["bank0:$8AA4-$8AE2"], "$0098"),
        vdef("queue.f2", "u8", 0, "Queue-busy aggregate ($F2 = timer0|timer1|timer2), gates B action and door use.", ["bank0:$8ADC-$8AE2"], "$00F2"),
        vdef("queue.guard", "u8", 255, "Queue shift guard byte ($059A), statically initialized to $FF by EEC0; prevents the slot-2 shift from restarting timer3.", ["fixed:$EEC0-$EEC6", "validation:frames 1499-1500"], "$059A"),
        vdef("queue.a0", "u8", 0, "Inventory queue slot 0 object index ($0592).", ["bank0:$8ABC-$8AD7", "bank0:$F2BC"], "$0592"),
        vdef("queue.a1", "u8", 1, "Inventory queue slot 1 object index ($0593), initialized by 888D.", ["bank0:$88B6-$88D5"], "$0593"),
        vdef("queue.a2", "u8", 2, "Inventory queue slot 2 object index ($0594).", ["bank0:$88B6-$88D5"], "$0594"),
        vdef("queue.a3", "u8", 3, "Inventory queue slot 3 object index ($0595).", ["bank0:$88B6-$88D5"], "$0595"),
        vdef("queue.b0", "u8", 0, "Inventory queue slot 0 T13 record index ($0596).", ["bank0:$F2BF-$F2C1"], "$0596"),
        vdef("queue.b1", "u8", 0, "Inventory queue slot 1 T13 record index ($0597).", ["bank0:$8ABC-$8AD7"], "$0597"),
        vdef("queue.b2", "u8", 0, "Inventory queue slot 2 T13 record index ($0598).", ["bank0:$8ABC-$8AD7"], "$0598"),
        vdef("queue.b3", "u8", 0, "Inventory queue slot 3 T13 record index ($0599); holds key record 9 during door use.", ["bank0:$8ABC-$8AD7", "bank0:$A199-$A1A8"], "$0599"),
        vdef("object.room0.key_active", "u8", 1, "Semantic presence flag for the Room 0 T13 key (record 9 at world X 100, screen Y 40). Original presence is nonzero Y in T13 object slot $059B+5*4=$05AF-$05B3; those raw slots are later reused by Room 0x0E T13 objects, so IR keeps a dedicated semantic flag.", ["phase7:t13_object_graphics.records[9]", "bank0:$89CC-$8A62", "validation:OAM frames 899..1231"]),
    ]
    vars_ += new_vars
    # ephemeral temporaries used by new procedures
    vars_ += [
        vdef("tmp.result", "u8", 0, "Ephemeral operation result flag.", ["tools/game_ir/build_phase9.py"], ephemeral=True),
        vdef("tmp.load_step", "u8", 0, "Ephemeral scene-load milestone step (1-based).", ["tools/game_ir/build_phase9.py"], ephemeral=True),
        vdef("tmp.target_room", "u8", 0, "Ephemeral transition target room id.", ["tools/game_ir/build_phase9.py"], ephemeral=True),
        vdef("tmp.spawn_x", "u16", 0, "Ephemeral transition spawn world X.", ["tools/game_ir/build_phase9.py"], ephemeral=True),
        vdef("tmp.spawn_y", "u8", 0, "Ephemeral transition spawn screen Y.", ["tools/game_ir/build_phase9.py"], ephemeral=True),
        vdef("tmp.transition_index", "u8", 0, "Ephemeral matched transition record index.", ["tools/game_ir/build_phase9.py"], ephemeral=True),
    ]
    ir["state"]["variables"] = vars_

    # ---- resources ---------------------------------------------------------
    res = ir["resources"]
    def add_file(rid, typ, path, fmt, evidence, notes=None):
        p = ASSET_BASE / path
        d = {"id": rid, "type": typ, "path": path, "format": fmt, "sha256": sha256_file(p), "byte_length": p.stat().st_size, "evidence": evidence}
        if notes: d["notes"] = notes
        res["files"].append(d)
    add_file("chr.room0e", "chr_ram_image", "assets/graphics/chr_room0e.bin", "nes_2bpp_chr_2_pattern_tables",
             ["phase7:chr_ram_reconstruction.room_0E.bin", "tools/game_ir/extract_phase9_assets.py"],
             "Phase-7 static ordinary room_change reconstruction from Room 0; equal to captured CHR at frames 1590-1700.")
    res["palettes"] += [
        {"id": "palette.room0e_bg", "path": "assets/palettes/bg_room0e.json", "format": "json_nes_color_indices", "role": "background", "evidence": ["bank1:$B9C4-$B9FA", "bank1:$BDD6-$BE6D"]},
        {"id": "palette.room0e_sprites", "path": "assets/palettes/sprite_room0e.json", "format": "json_nes_color_indices", "role": "sprites", "evidence": ["fixed:$C1D2-$C1E1", "fixed:$C19F-$C1D0"]},
    ]
    res["tilemaps"].append({
        "id": "tilemap.room0e", "kind": "background", "width_tiles": 312, "height_tiles": 24,
        "tiles_path": "assets/tilemaps/room0e_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
        "attributes_path": "assets/tilemaps/room0e_attributes.bin", "attributes_format": "u8_attribute_bytes",
        "collision_path": "assets/tilemaps/room0e_collision.bin", "collision_format": "u8_solid_flags_row_major",
        "tileset_ref": "chr.room0e", "pattern_table": 1, "palette_ref": "palette.room0e_bg",
        "evidence": ["phase7:room_descriptor_inventory.json#room_maps[room_id=14]", "bank2:$89C1", "bank5:$86A5 descriptors", "bank1:$BA18 aux"],
        "notes": "Room 0x0E 312x24 background + collision decoded generically from descriptors; verified visible 32x24 tiles at frames 1590/1700 using ring offset $4F&31=2.",
    })
    res["audio"] += [
        {"id": "audio.sfx_12", "kind": "sfx", "path": "assets/audio/sfx_12.json", "format": "json_sfx_descriptor", "evidence": ["fixed:$F98D-$F9AD", "fixed:$F9AE[12]", "bank0:$8A5D", "bank0:$8BC6"]},
        {"id": "audio.sfx_15", "kind": "sfx", "path": "assets/audio/sfx_15.json", "format": "json_sfx_descriptor", "evidence": ["fixed:$F98D-$F9AD", "fixed:$F9AE[15]", "bank0:$A5B1"]},
    ]

    # ---- scenes ------------------------------------------------------------
    room0 = ir["scenes"][0]
    room0.update({
        "room_id": 0,
        "sprite_palette_ref": "palette.room0_sprites",
        "world_objects": [{
            "id": "room0.key", "kind": "t13_object", "record_index": 9, "object_index": 4,
            "world_x": 100, "screen_y": 40, "source_tiles_cpu": "$8613", "source_tiles_bank": 3,
            "rendering": {"tiles": {"top_left": 231, "top_right": 232, "bottom_left": 233, "bottom_right": 234},
                          "attr": 0, "pattern_table": 0, "palette_ref": "palette.room0_sprites"},
            "interaction": {"kind": "collectible", "active_var": "object.room0.key_active",
                            "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
            "evidence": ["phase7:room_descriptor_inventory.json#t13_object_graphics.records[9]", "bank0:$888D-$8965 T13 object slot setup",
                         "bank0:$89CC-$8A62 object overlap interaction", "bank0:$8B22/$F2B0 key pickup path", "validation:frame 1231 OAM shows key on pickup tick, absent next tick"],
        }],
        "scene_transitions": [{
            "id": "room0_to_room0e", "transition_index": 0, "record_cpu": "$A5E1", "source_room": 0,
            "trigger_x": 430, "trigger_y": 170, "trigger_x_half_extent": 9, "trigger_y_extent": 26,
            "visited_flag_index": 0, "visited_flag_var": "progress.visited_flag0",
            "target_scene": "room_0e", "target_room": 14, "spawn_world_x": 720, "spawn_screen_y": 184,
            "first_visit_flag_var": "progress.room0e_visit_bonus_paid", "first_visit_score": 10,
            "sfx_id": 15, "sfx_resource": "audio.sfx_15",
            "evidence": ["phase7:room_descriptor_inventory.json#scripted_transitions[0]", "bank0:$A54D-$A5C5",
                         "bank0:$A56B-$A573 visited flag", "fixed:$F81A-$F84B overlap helper", "fixed:$F8E6-$F908 first-visit reward",
                         "validation:natural key/door capture transition frame 1571"],
        }],
        "item_use_rules": [{
            "id": "room0.key_opens_door", "source_room": 0, "required_record_index": 9,
            "inventory_record_var": "queue.b3", "transition_id": "room0_to_room0e",
            "visited_flag_var": "progress.visited_flag0", "visited_flag_value": 1,
            "timers_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
            "f2_var": "queue.f2", "clear_queue_vars": ["queue.a0", "queue.b0"],
            "score_var": "score", "score_add": 2, "score_digits": 4,
            "last_sfx_var": "last_sfx_id", "sfx_id": 12, "sfx_resource": "audio.sfx_12",
            "tail_spawns": [13, 4, 44, 13, 5, 52],
            "evidence": ["bank0:$8B0E-$8B1F item-use dispatch", "bank0:$8BC0-$8C2C key-use object handler entry",
                         "bank0:$8C80-$8CF1 flag set + two $9754 spawns + score +2", "fixed:$9754-$976B deferred event record",
                         "validation:natural key/door capture frames 1475-1571"],
        }],
        "out_of_scope": [
            "Room 0 low-screen exit ($7A special room) is not naturally reachable; not modeled",
            "Room-0 script object handler 3 high object remains unreachable in this scenario",
            "T13/decorative ambient animation state B8C5 (including $0581-$0589/$0582) is presentation-only and not state-mapped",
        ],
    })

    room0e_t02 = [e for e in json.loads((REPO_ROOT / "output/semantic-model-v2/phase-7/room_descriptor_inventory.json").read_text())["t02_script_table"]["entries"] if e["room_id"] == 14]
    room0e = {
        "id": "room_0e",
        "room_id": 14,
        "name": "Room 0x0E (house exit room)",
        "width_tiles": 312,
        "height_tiles": 24,
        "background_tilemap_ref": "tilemap.room0e",
        "collision_map_ref": "tilemap.room0e",
        "sprite_palette_ref": "palette.room0e_sprites",
        "camera": {
            "mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192,
            "follow_center_x": 128, "initial_left_x": 592, "max_left_x": 2240,
            "bounds_note": "Spawn world_x=720, screen_y=184; C500 scroll init yields left edge 592 (screen_x 128), map_col 26, ring_col 52, fine 16; max_left_x = 312*8-256 = 2240.",
        },
        "room_scripts": [],
        "unmodeled_room_scripts": [
            {"entry_index": e["table_index"], "handler_index": e["handler_index"], "handler_cpu": f"bank1 handler table index {e['handler_index']}",
             "parameter": e["parameter"], "evidence": ["phase7:t02_script_table.entries[room_id=14]", "bank1:$8650-$86CD"]}
            for e in room0e_t02
        ],
        "load": {
            "loader": "ordinary_room_change", "ticks": 14, "width_blocks": 78,
            "start_coord": 0x8080, "script_table_start_index": 54, "script_table_end_index": 63,
            "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
            "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
            "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
            "evidence": ["fixed:$C500-$C712 ordinary room enter", "bank0:$83F2/$845E/$84EC-$852C room change path",
                         "phase7:room_descriptor_inventory.json#room_headers[room_id=14]", "validation:natural capture frames 1571-1586"],
        },
        "world_objects": [],
        "scene_transitions": [],
        "item_use_rules": [],
        "out_of_scope": [
            "Room 0x0E per-frame T02 handlers (handler 0 params 25-29; handlers 2/3 params 8-9) are unmodeled; verified only during post-entry idle when none overlaps the player",
            "Room 0x0E five T13 objects are off-screen at spawn (world X 296/300/324/500/1320/2372/2380) and not rendered",
            "Room 0x0E collision layer is extracted but not exercised by the verified post-transition idle window",
            "Room 0x0E exits, special rooms and later gameplay are out of scope",
            "CHR/background streaming during the 14-tick blocking load is applied atomically by the runtime; stable frames 1590+ are verified",
        ],
    }
    ir["scenes"] = [room0, room0e]

    # ---- rendering ---------------------------------------------------------
    rd = ir["rendering"]
    for layer in rd["layers"]:
        if layer["id"] == "background":
            layer["scene_ref"] = "room_0"
        elif layer["id"] == "hud":
            layer["scene_ref"] = "room_0"
    rd["layers"] += [
        {"id": "background.room0e", "scene_ref": "room_0e", "kind": "background", "tilemap_ref": "tilemap.room0e",
         "tileset_ref": "chr.room0e", "pattern_table": 1, "palette_ref": "palette.room0e_bg", "camera_follow": True,
         "attributes_path": "assets/tilemaps/room0e_attributes.bin"},
        {"id": "hud.room0e", "scene_ref": "room_0e", "kind": "hud", "tilemap_ref": "tilemap.hud",
         "tileset_ref": "chr.room0e", "pattern_table": 1, "palette_ref": "palette.room0e_bg", "camera_follow": False, "y": 192,
         "attributes_path": "assets/tilemaps/hud_attributes.bin"},
    ]
    new_sources = []
    for src in rd["sprite_sources"]:
        if src["id"] == "sprite.player":
            src["palette_ref"] = "$scene.sprites"
            new_sources.append(src)
        elif src["id"] in ("sprite.script_object_0", "sprite.script_object_1"):
            src["scene_ref"] = "room_0"
            new_sources.append(src)
        elif src["id"] == "sprite.decor_key":
            # replaced by the generalized world-object rendering source
            continue
        else:
            new_sources.append(src)
    new_sources.append({
        "id": "sprite.world_object_key", "kind": "world_object_quad", "scene_ref": "room_0", "object_id": "room0.key",
        "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi", "palette_ref": "palette.room0_sprites",
    })
    rd["sprite_sources"] = new_sources
    for ov in rd["hud_overlays"]:
        if ov["id"] == "hud.lives_icons":
            ov["value_var"] = "hud.life_icons"
    rd["oam_comparison_note"] = (
        "Semantic OAM compares player metasprite blocks, Room-0 scripted pickup objects and the Room-0 world-object key "
        "(visible through its pickup tick, absent after), across Room 0 and Room 0x0E checkpoints. Original hidden HUD sprite groups, "
        "F2CD overlay sprites and the unidentified Room-0 animated decoration remain excluded; Room 0x0E T13 objects are off-screen in the verified window."
    )

    # ---- audio -------------------------------------------------------------
    ir["audio"]["sfx_events"] += [
        {"resource": "audio.sfx_12", "sfx_id": 12},
        {"resource": "audio.sfx_15", "sfx_id": 15},
    ]
    ir["audio"]["waveform_status"] = (
        "Sound/music request events are reconstructed exactly for SFX 9, 12 and 15 and initial music song 11. "
        "APU waveform synthesis is not reconstructed; the presentation adapter may emit a clearly-labelled approximate cue for SFX 9."
    )

    # ---- procedures --------------------------------------------------------
    procs = ir["behaviors"]["procedures"]

    # 1. sync_screen generalized to 16-bit camera left edge (Room 0x0E left=592)
    procs["sync_screen"] = {
        "description": "8624/$865F 16-bit variant: compute scroll offset ($03BB/$03BC) from $4E/$4F/$11 as a 16-bit value, derive screen X = low8(world_x - left_edge), and apply the $864E out-of-bounds revert.",
        "evidence": ["disasm:bank0:$8624-$8694", "disasm:bank0:$864E-$865E", "validation:Room 0 and Room 0x0E captures"],
        "steps": [
            set_("player.screen_x_prev", var("player.screen_x")),
            set_("tmp.d", var("scroll.map_col")),
            sub("tmp.d", lit(8), 16),
            shl("tmp.d", lit(2), 16),
            set_("tmp.b", var("scroll.ring_col")),
            and_("tmp.b", lit(3), 8),
            add("tmp.d", var("tmp.b"), 16),
            shl("tmp.d", lit(3), 16),
            set_("tmp.b", var("scroll.fine")),
            and_("tmp.b", lit(7), 8),
            add("tmp.d", var("tmp.b"), 16),
            set_("scroll.left_x", var("tmp.d")),
            set_("tmp.w", var("tmp.d")),
            shr("tmp.w", lit(8), 16),
            set_("scroll.left_x_hi", var("tmp.w")),
            set_("tmp.w", var("player.world_x")),
            sub("tmp.w", var("tmp.d"), 16),
            set_("player.screen_x", var("tmp.w")),
            if_(any_([cmp("player.screen_x", "lt", None, 8, False, right_lit=16),
                      cmp("player.screen_x", "ge", None, 8, False, right_lit=245)]),
                [set_("player.world_x", var("player.world_x_prev")),
                 set_("player.screen_x_prev", var("player.screen_x")),
                 set_("player.screen_y_prev", var("player.screen_y"))]),
        ],
    }

    # 2. room_scripts: Room-0 scripts only run in Room 0 (Room 0x0E scripts are unmodeled)
    rs_steps = [
        if_(cmp("scene.room_id", "ne", None, 8, False, right_lit=0), [{"op": "return"}]),
    ] + procs["room_scripts"]["steps"]
    procs["room_scripts"]["steps"] = rs_steps
    procs["room_scripts"]["description"] = "Room-0 T02 per-frame script handlers ($8650/$865F/$8684 -> $9365/$93CA); guarded to execute only in Room 0. Room 0x0E T02 handlers are listed as unmodeled and have no effect on mapped state during the verified idle window."

    # 2b. Phase 9 correction: original $8292 compares only the LOW BYTE of
    # world_x_prev ($9E) with world_x ($9C); when crossing 255->257 the low-byte
    # comparison reverses direction and selects the x-8 (left) collision probe.
    # Phase 8 used a 16-bit comparison because its slice never crossed 255.
    pu = procs["player_update"]["steps"]
    for idx, ins in enumerate(pu):
        if ins.get("op") == "if" and "world_x_prev" in json.dumps(ins.get("cond", {})):
            outer = ins
            inner = outer["then"][0]
            low_prev = set_("tmp.c", var("player.world_x_prev"))
            low_cur = set_("tmp.byte", var("player.world_x"))
            outer["cond"] = {"kind": "compare", "left": var("tmp.c"), "op": "ne", "right": var("tmp.byte"), "width": 8, "signed": False}
            inner["cond"] = {"kind": "compare", "left": var("tmp.c"), "op": "gt", "right": var("tmp.byte"), "width": 8, "signed": False}
            pu.insert(idx, low_cur)
            pu.insert(idx, low_prev)
            break
    else:
        raise SystemExit("player_update horizontal-collision block not found")

    # 3. replace hardcoded room0 collision map with current-scene sentinel in all existing procedures
    def replace_collision(steps):
        for ins in steps:
            if ins.get("op") == "collision_pixel" and ins.get("collision_map") == "tilemap.room0":
                ins["collision_map"] = "$scene.collision"
            if ins.get("op") == "if":
                replace_collision(ins.get("then", [])); replace_collision(ins.get("else", []))
            if ins.get("op") == "while":
                replace_collision(ins.get("body", []))
    for p in procs.values():
        replace_collision(p["steps"])

    # 4. new procedures
    procs["world_objects"] = {
        "description": "T13 world-object update ($89CC/$8A5A -> $8B22/$F2B0 for collectibles): overlap-gated pickup for the Room-0 key when state $11 index 0 or jump states 3..5 + B, timer0 clear.",
        "evidence": ["disasm:bank0:$8966-$8A62", "disasm:bank0:$8B22-$8BA8", "fixed:$F2B0-$F2CC"],
        "steps": [{
            "op": "world_objects_tick",
            "room_id_var": "scene.room_id", "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
            "anim_state_var": "player.anim_state", "anim_index_var": "player.anim_index", "input_raw_var": "input_raw",
            "timer0_var": "queue.timer0", "queue_a0_var": "queue.a0", "queue_b0_var": "queue.b0",
            "f2_var": "queue.f2", "last_sfx_var": "last_sfx_id", "result_var": "tmp.result",
        }],
    }
    procs["inventory_and_use"] = {
        "description": "$8AA4/$8AE4: inventory queue timers, B action-state request ($10), scripted transition attempt in state $11 index0, else key/door item-use path.",
        "evidence": ["disasm:bank0:$8AA4-$8B1F", "disasm:bank0:$8C80-$8CF1", "validation:natural capture frames 1207-1571"],
        "steps": [
            {"op": "inventory_queue_tick", "timers": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
             "slots_a": ["queue.a0", "queue.a1", "queue.a2", "queue.a3"],
             "slots_b": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
             "guard_var": "queue.guard", "f2_var": "queue.f2"},
            if_(cmp("player.anim_state", "eq", None, 8, False, right_lit=17), [
                if_(cmp("player.anim_index", "eq", None, 8, False, right_lit=0), [
                    if_(cmp("queue.f2", "eq", None, 8, False, right_lit=0), [
                        {"op": "scene_transition_check", "room_id_var": "scene.room_id",
                         "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
                         "result_var": "tmp.result", "out_target_room_var": "tmp.target_room",
                         "out_spawn_x_var": "tmp.spawn_x", "out_spawn_y_var": "tmp.spawn_y",
                         "out_transition_index_var": "tmp.transition_index"},
                        if_(cmp("tmp.result", "ne", None, 8, False, right_lit=0), [
                            call("start_scene_transition"),
                        ], [
                            {"op": "item_use_attempt", "room_id_var": "scene.room_id",
                             "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
                             "score_var": "score", "last_sfx_var": "last_sfx_id", "result_var": "tmp.result"},
                        ]),
                    ]),
                ]),
            ], [
                if_(all_([cmp("dialog.active", "eq", None, 8, False, right_lit=0),
                          cmp("player.anim_state", "eq", None, 8, False, right_lit=0),
                          cmp("queue.f2", "eq", None, 8, False, right_lit=0)]), [
                    set_("tmp.a", var("input_raw")),
                    and_("tmp.a", lit(64), 8),
                    if_(cmp("tmp.a", "ne", None, 8, False, right_lit=0), [
                        set_("tmp.arg_state", lit(16)),
                        call("request_animation_state"),
                    ]),
                ]),
            ]),
        ],
    }
    procs["start_scene_transition"] = {
        "description": "$A54D success commit: set room/spawn, animation state 0, fine scroll 0, spawn-adjust flag, transition SFX 15, first-visit +10 score, transition event, begin 14-tick room load.",
        "evidence": ["disasm:bank0:$A588-$A5C5", "fixed:$F8E6-$F908 first-visit reward", "bank0:$83F2/$845E/$C500"],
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
            set_("scene.room_ready", lit(0)),
            {"op": "play_sfx", "id": lit(15), "target": "last_sfx_id", "resource": "audio.sfx_15"},
            if_(cmp("progress.room0e_visit_bonus_paid", "eq", None, 8, False, right_lit=0), [
                {"op": "score_add", "target": "score", "amount": lit(10), "digits": 4},
                set_("progress.room0e_visit_bonus_paid", lit(1)),
            ]),
            emit("scene.transition", {"room": var("tmp.target_room"), "transition_index": var("tmp.transition_index"), "spawn_x": var("tmp.spawn_x")}),
            {"op": "scene_load_begin", "room_id_var": "scene.room_id", "loading_var": "scene.loading", "ticks_left_var": "scene.load_ticks_left"},
        ],
    }
    procs["scene_load_step"] = {
        "description": "Blocking ordinary room-change load milestones over 14 ticks: +1 header fields, +4 scroll stream/finalize, +13 save position/reset queue, +14 ready.",
        "evidence": ["fixed:$C500-$C712", "bank0:$84EC-$852C", "bank0:$8444-$84EA", "validation:natural capture frames 1572-1585"],
        "steps": [
            {"op": "scene_load_tick", "ticks_left_var": "scene.load_ticks_left", "result_var": "tmp.load_step"},
            if_(cmp("tmp.load_step", "eq", None, 8, False, right_lit=1), [
                {"op": "scene_load_apply_header", "room_id_var": "scene.room_id", "width_var": "room.width_blocks",
                 "start_lo_var": "room.start_coord_lo", "start_hi_var": "room.start_coord_hi",
                 "spawn_adjust_flag_var": "loader.spawn_adjust_flag",
                 "script_start_var": "room.script_start_index", "script_end_var": "room.script_end_index",
                 "ring_col_var": "scroll.ring_col", "fine_var": "scroll.fine"},
            ]),
            if_(cmp("tmp.load_step", "eq", None, 8, False, right_lit=4), [
                {"op": "scene_load_finalize_scroll", "room_id_var": "scene.room_id", "world_x_var": "player.world_x",
                 "width_blocks_var": "room.width_blocks", "pending_var": "scroll.pending",
                 "ring_col_var": "scroll.ring_col", "map_col_var": "scroll.map_col", "fine_var": "scroll.fine",
                 "boundary_var": "scroll.boundary", "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
                 "screen_x_var": "player.screen_x", "screen_x_prev_var": "player.screen_x_prev"},
            ]),
            if_(cmp("tmp.load_step", "eq", None, 8, False, right_lit=13), [
                {"op": "scene_load_save_reset", "room_id_var": "scene.room_id", "world_x_var": "player.world_x",
                 "screen_y_var": "player.screen_y", "saved_world_x_lo_var": "saved.player_world_x_lo",
                 "saved_world_x_hi_var": "saved.player_world_x_hi", "saved_screen_y_var": "saved.player_screen_y",
                 "queue_a_vars": ["queue.a0", "queue.a1", "queue.a2", "queue.a3"],
                 "queue_b_vars": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"]},
            ]),
            if_(cmp("tmp.load_step", "eq", None, 8, False, right_lit=14), [
                {"op": "scene_load_ready", "loading_var": "scene.loading", "ready_var": "scene.room_ready"},
            ]),
        ],
    }

    # ---- tick --------------------------------------------------------------
    ir["behaviors"]["tick"] = [
        if_(cmp("scene.loading", "ne", None, 8, False, right_lit=0), [
            call("scene_load_step"),
        ], [
            {"op": "sample_input", "target": "input_raw"},
            add("frame", lit(1), 8),
            call("meter_tick"),
            call("scroll_follow"),
            call("player_update"),
            call("room_scripts"),
            call("world_objects"),
            call("inventory_and_use"),
        ]),
    ]

    # ---- unresolved / corrections -----------------------------------------
    unresolved = [u for u in ir["unresolved"] if u["id"] != "U04"]
    unresolved.append({"id": "U04", "description": "Room 0x0E per-frame T02 handlers (handler 0 params 25-29; handlers 2/3 params 8-9) are not reconstructed; verified only during post-entry idle where none overlaps the player.", "classification": "OUT_OF_SCOPE", "impact": "No mapped state changes during the verified idle window; overlapping Room 0x0E gameplay remains future work."})
    unresolved += [
        {"id": "U12", "description": "Phase 8 correction: $0582 was labeled 'lives'; new natural evidence shows $0582 is high byte of B8C5 ambient decorative-animation/timer state and changes 2->3 at frame 1252 while HUD life icons remain two static $D3 tiles. HUD icons are modeled as constant 2 (hud.life_icons); $0581-$0589 ambient state is presentation-only and not state-mapped.", "classification": "PRESENTATION_DIFFERENCE", "impact": "HUD rendering matches; $0582 is excluded from mapped gameplay-state comparison. Phase 8 v0.8.0 artifact is preserved unchanged."},
        {"id": "U13", "description": "Room 0x0E CHR-RAM/nametable streaming across the 14-tick blocking load (frames 1572-1589) is applied atomically by the runtime at scene switch; CHR and background are verified at stable frames 1590, 1600 and 1700.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Intermediate load-graphics frames are not compared; final static assets match exactly."},
        {"id": "U14", "description": "Original C500 column streaming progresses scroll map_col unevenly across frames 1572-1574 (20, 22, 25, 26) with CPU/PPU cycle-dependent pacing; the IR computes the exact initial/final scroll state (frame 1572 header fields, frame 1575 final state) but holds the pre-stream initial map_col during loading.", "classification": "ACCEPTED_LIMITATION", "impact": "Only transient scroll.map_col during 3 loading ticks differs (classified TIMING_DIFFERENCE); all gameplay state and final scroll/camera state match every tick."},
        {"id": "U15", "description": "The two deferred $9754 records registered by key/door use (tail bytes 0D 04 2C 34) drive presentation-side door-opening animation/graphics; they are recorded as event metadata only.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Flag, score, SFX, inventory timers and all gameplay state match; door-opening visuals are not rendered."},
        {"id": "U16", "description": "Room 0x0E five T13 objects are off-screen at spawn and not modeled/rendered; the five Room 0x0E T02 handlers are listed as unmodeled.", "classification": "OUT_OF_SCOPE", "impact": "No visibility/OAM/state contribution in the verified window."},
        {"id": "U17", "description": "Room 0x0E collision tilemap is extracted but not exercised because the verified scenario stays idle after transition.", "classification": "ACCEPTED_LIMITATION", "impact": "Collision map is provided for future scenarios; current verification covers spawn/load/idle state and rendering."},
        {"id": "U18", "description": "APU waveform synthesis for SFX 12/15 is not reconstructed; only exact request events/ids are represented.", "classification": "ACCEPTED_LIMITATION", "impact": "Sound event ticks/ids match; no waveform presentation."},
    ]
    ir["unresolved"] = unresolved

    ir["provenance"]["evidence_index"] = "output/semantic-model-v2/phase-9/evidence/evidence_index.json"
    ir["provenance"]["reconstruction_method"] = "Phase 8 v0.8.0 IR extended with static ROM disassembly for T13 key/inventory/door/scene transition/load + Phase 7 Room 0x0E assets; calibrated against new natural-input MesenCE capture (validation only, never reconstruction input)."
    ir["provenance"]["evidence"] = [
        "phase7:room_descriptor_inventory.json", "phase7:chr_ram_reconstruction.room_0E.bin",
        "phase8:PHASE8_HOLISTIC_REPORT.md", "phase8:game_ir.json (v0.8.0 base)",
        "phase5:SEMANTIC_RECONSTRUCTION_REPORT.md", "phase4:SEMANTIC_RECONSTRUCTION_REPORT.md",
        "tools/game_ir/extract_assets.py", "tools/game_ir/extract_phase9_assets.py", "tools/game_ir/build_phase9.py",
        "validation:phase9 natural key-door-room0e capture (not a reconstruction input)",
    ]

    # extensions optional object documenting the schema delta
    ir["extensions"] = {
        "phase9": {
            "base_ir_version": "0.8.0",
            "new_constructs": ["world_objects", "scene_transitions", "item_use_rules", "scene_load", "scene.room_id/loading/load_ticks_left/room_ready",
                                "inventory_queue_tick", "world_objects_tick", "item_use_attempt", "scene_transition_check", "scene_load_* ops",
                                "world_object_quad rendering", "scene-scoped render layers/sprite sources", "current-scene collision map sentinel $scene.collision"],
            "compatibility": "v0.8.0 documents remain loadable and executable; v0.9.0 is additive.",
        }
    }
    return ir


def main() -> int:
    ir = build()
    out = OUT_DIR / "game_ir.json"
    jwrite(out, ir)
    print(f"wrote {out} sha256={sha256_file(out)} variables={len(ir['state']['variables'])} procedures={len(ir['behaviors']['procedures'])} scenes={len(ir['scenes'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
