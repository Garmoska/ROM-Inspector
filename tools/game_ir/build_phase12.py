"""Deterministic builder for the Phase 12 Game IR v0.12.0 document.

Starts from the verified Phase 11 v0.11.0 document and applies additive Phase 12
extensions: Room 0x0F scene (T02 handler 8 bouncing object, vertical lift object,
bank-14 ambient effect, secret trigger and region hazard script handlers), OAM
cursor accounting, and Room 0x0D/0x0F generic visual resources/sources.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PHASE11_IR = REPO_ROOT / "output/semantic-model-v2/phase-11/vertical_slice/game_ir.json"
PHASE12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
OUT_DIR = PHASE12 / "vertical_slice"
MANIFEST = OUT_DIR / "resource_manifest.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"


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


def build() -> dict:
    ir = copy.deepcopy(json.loads(PHASE11_IR.read_text(encoding="utf-8")))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assets = OUT_DIR / "assets"
    res_recs = {r["resource_id"]: r for r in manifest["resources"]}

    ir["ir_version"] = "0.12.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — Room 0x0F, Visual Reconstruction and World Graph Expansion"
    ir["project"]["reconstruction"].update({
        "phase": 12,
        "slice_id": "room0f_scene_room0d_visual_world_graph",
        "name": "Room 0x0F natural scene with T02 handler 8/lift/ambient/secret/hazard scripts, Room 0x0D CHR/background/OAM presentation, OAM cursor model",
        "generator": "tools/game_ir/build_phase12.py",
        "ir_status": "verified_extension",
    })

    # ------------------------------------------------------------ variables
    vars_ = list(ir["state"]["variables"])
    existing = {v["id"]: v for v in vars_}
    def add_var(d):
        if d["id"] not in existing:
            vars_.append(d); existing[d["id"]] = d

    add_var(vdef("loader.exit_load", "u8", 0,
                 "Semantic flag set by exit_transition_check for every exit-list room load (13 or 14 ticks); scene_load_ready uses it to arm the post-load resume tick (input/frame/scroll/player_update skipped) independent of the tick-count short_load flag.",
                 ["bank0:$83E9-$83F2", "validation:Room 0x0E bottom exit 14-tick load resume frame 1858"], ephemeral=False))
    add_var(vdef("loader.audio_pause_left", "u8", 0,
                 "Exit-load audio/NMI pause marker: set at exit commit from the selected record's audio_pause_step as (total load steps - pause_step + 1) (remaining ticks value at that step); when loading and scene.load_ticks_left equals this nonzero value, nmi_tick (including the bank-8 audio driver tick) is skipped for that blocking frame; cleared by scene_load_ready.",
                 ["validation:Reference frame 2769 (Scenario B) / 3870 (Scenario A) has zero APU driver writes on step 13 of the Room 0x0F -> Room 0x0E 14-tick exit load; Room 0x0E -> Room 0x0F loads do not skip"], ephemeral=False))
    add_var(vdef("tmp.lift_coupled", "u8", 0,
                 "Ephemeral per-frame temp: set by player_update $82C1-$82E4 lift coupling when riding; suppresses vel_y increment and vertical collision/gravity for that frame (original JMP $837F).",
                 ["bank0:$82C1-$82E4"], ephemeral=True))
    add_var(vdef("script.flag_word8", "u8", 255,
                 "Room-script T02 visited-flag byte 8 ($077C); $C200[T02 index] selects byte 8 for Room 0x0F entries 63-70 and $F918[index&7] selects bits (entries 68/69 use bits 4/5).",
                 ["fixed:$C200+63..70 = 7/8", "fixed:$F918", "bank1:$9167-$918F", "validation:Room 0x0F entries 68/69"], "$077C"))
    add_var(vdef("script.room15_secret_flag", "u8", 0,
                 "Room 0x0F special secret collected flag ($0724); set by bank-0 $910E on the special pickup, checked by script handler $99FD. Init 0 at boot.",
                 ["bank0:$910E", "bank0:$99FD-$9A7A"], "$0724"))
    add_var(vdef("script.ambient_b4", "u8", 0,
                 "Bank-14 $BEE1 ambient counter/state byte ($B4); init 0, updated every 4th frame and read for the $B5=4 lean write and ambient drawing.",
                 ["bank14:$BEE1-$BFB1", "validation:Room 0x0F probe frames 1858+"], "$00B4"))
    add_var(vdef("player.sprite_count", "u8", 1, "Ephemeral per-tick count of player metasprite sprites drawn by $D5F3 (0 on the post-exit-load resume tick when player_update is skipped; used for semantic OAM and $15 accounting).", ["fixed:$D5F3-$D98A", "bank0:$9971 JSR $D522"], ephemeral=True))
    add_var(vdef("secret.popup", "u8", 0,
                 "Hidden-secret popup frame counter ($076F): set to 1 by $FBEE on pickup, incremented every normal frame while nonzero, reset to 0 at $96 (bank3 $B8ED), cleared by $84D2 on room change. ($0590 cooldown was observed to remain 0 in natural gameplay and is not modeled.)",
                 ["fixed:$FBEE-$FC10", "bank0:$84D2", "validation:phase11 natural capture frame 1812 (1) .. 1829 (18)"], "$076F"))
    add_var(vdef("secret.anim_tick", "u8", 13,
                 "Hidden-secret star animation tick ($0773): incremented once per $B31F scan, wrapped at $1C; tile = table.secret_tile_sequence[($0773>>2)]; initial value is the documented frame-899 state 13.",
                 ["bank13:$B31F-$B32E", "bank13:$B360-$B36B", "fixed:$FCB6-$FCBC", "validation:frame 899 RAM $0773=13"], "$0773"))
    add_var(vdef("script.lift.pos_y", "u8", 0,
                 "Bank-0 $9DDC vertical lift object Y position ($03C7); initialised from table.t02_lift_rooms on first execution and stepped by the overlap/direction state machine.",
                 ["bank0:$9DDC-$9FED", "bank0:$9DA6 room table", "validation:Room 0x0F frame 1858 (175)"], "$03C7"))
    add_var(vdef("script.lift.mode", "u8", 128,
                 "Bank-0 $9DDC vertical lift mode ($03C8): $80 idle, 0 armed, 1/$FF ride start direction, 2/$FE proximity search; init $80 at boot.",
                 ["bank0:$9DDC-$9FED", "validation:boot RAM $03C8=$80"], "$03C8"))
    add_var(vdef("script.lift.overlap", "u8", 0,
                 "Bank-0 $9DDC vertical lift overlap flag ($03C9) computed by $F81A each frame (also gates $874F anim-lean RNG).",
                 ["bank0:$9DDC-$9FED", "bank0:$874F-$8778"], "$03C9"))
    for i in range(9):
        add_var(vdef(f"script.special_flag_{i:02d}", "u8", 0,
                     f"Special object/secret visited-flag byte {i} ($0733+{i}), set by bank-0 $A030 for T13 item-use transitions and read by $9DDC/$9FF0. Init 0 at boot.",
                     ["bank0:$A030", "bank0:$9E0F/$9E84/$9EC3", "validation:boot RAM $0733-$073B = 0"], f"${0x0733 + i:04X}"))
    add_var(vdef("oam.cursor", "u8", 148,
                 "OAM sprite cursor ($15): reset to $48 by $DD49 (fixed $D4CA NMI) every frame; advanced by 4 per sprite drawn by player/T02/script draw routines. Used by bank-14 $BEE1 RNG loop count.",
                 ["fixed:$D4CA JSR $DD49", "fixed:$DD49-$DD58", "fixed:$D7BF/$D7DD/$D8D8/$D931/$D5F3", "bank14:$BF1A-$BF46"], "$0015"))
    add_var(vdef("t02.room15.h8.p1.counter", "u8", 0,
                 "T02 handler-8 entry 70 param 1 counter byte ($04F3), incremented every frame and used for the bounce offset table ($9ABC).",
                 ["bank1:$9991-$9AAB", "validation:Room 0x0F probe $04F3"], "$04F3"))
    t13_meta = json.loads((assets / "metadata/room15_metadata.json").read_text(encoding="utf-8"))["t13_objects"]
    for o in t13_meta:
        rid = o["record_index"]
        addr = f"${0x05CD + 5 * rid + 3:04X}"
        add_var(vdef(f"t13.record_{rid:02d}_active", "u8", int(o["screen_y"]),
                     f"Persistent T13 record {rid} compact RAM byte at {addr} ($05CD+5*{rid}+3): holds screen-Y {o['screen_y']} while active, cleared to 0 by $F2B0 pickup.",
                     [f"phase7:t13_object_graphics.records[{rid}]", "fixed:$F2B0-$F2CC", "bank0:$888D-$8965"], addr))
    vars_ = [v for v in vars_ if v["id"] != "loader.column_block"]
    existing.pop("loader.column_block", None)
    ir["state"]["variables"] = vars_

    # ------------------------------------------------------------ resources
    res = ir["resources"]
    def add_table(rid):
        rec = res_recs[rid]
        doc = json.loads((OUT_DIR / rec["destination_path"]).read_text(encoding="utf-8"))
        res["tables"].append({
            "id": rid, "path": rec["destination_path"], "format": "json_object_with_values_array",
            "element_type": "u8", "length": doc["length"],
            "evidence": rec["evidence_refs"][:4],
        })
    for rid in ("table.t02_handler8_bouncing", "table.t02_handler8_vectors", "table.script_lift_rooms",
                "table.aux_script_stream_room15", "table.b8c5_cooldown_y_offsets", "table.secret_tile_sequence"):
        add_table(rid)
    for rid in ("audio.sfx_14", "audio.sfx_18", "audio.sfx_3"):
        rec = res_recs[rid]
        res["audio"].append({"id": rid, "kind": "sfx", "path": rec["destination_path"],
                             "format": "json_sfx_descriptor", "evidence": rec["evidence_refs"]})
    for item in ({"resource": "audio.sfx_14", "sfx_id": 14}, {"resource": "audio.sfx_18", "sfx_id": 18},
                 {"resource": "audio.sfx_3", "sfx_id": 3}):
        if item not in ir["audio"]["sfx_events"]:
            ir["audio"]["sfx_events"].append(item)
    # files: replace placeholder with reconstructed chr.room13, add chr.room15
    res["files"] = [f for f in res["files"] if f["id"] != "chr.room13_placeholder"]
    for rid, rel in (("chr.room13", "assets/graphics/chr_room13.bin"), ("chr.room15", "assets/graphics/chr_room15.bin")):
        rec = res_recs[rid]
        res["files"].append({
            "id": rid, "type": "chr_ram_image", "path": rel, "format": "nes_2bpp_chr_2_pattern_tables",
            "sha256": rec["sha256"], "byte_length": 8192, "evidence": rec["evidence_refs"],
            "notes": rec.get("notes", ""),
        })
    # tilemaps, palettes
    res["tilemaps"].append({
        "id": "tilemap.room15", "kind": "background", "width_tiles": 340, "height_tiles": 24,
        "tiles_path": "assets/tilemaps/room15_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
        "attributes_path": "assets/tilemaps/room15_attributes.bin", "attributes_format": "u8_attribute_bytes",
        "collision_path": "assets/tilemaps/room15_collision.bin", "collision_format": "u8_solid_flags_row_major",
        "tileset_ref": "chr.room15", "pattern_table": 1, "palette_ref": "palette.room15_bg",
        "evidence": res_recs["tilemap.room15.tiles"]["evidence_refs"] + ["phase12:Room 0x0F collision"],
        "notes": "Room 0x0F 340x24 background/attributes/collision decoded generically from map $8B95 bank 2 + descriptors bank 5 $86A5 + aux $BA18.",
    })
    for tm in res["tilemaps"]:
        if tm["id"] == "tilemap.room13":
            tm["tileset_ref"] = "chr.room13"
            tm["notes"] = "Room 0x0D 276x24 background/collision decoded generically; CHR-RAM reconstructed ROM-only from the room-change operation timeline (chr.room13)."
    for rel, pid in [("palettes/bg_room15.json", "palette.room15_bg"),
                     ("palettes/sprite_room15.json", "palette.room15_sprites")]:
        doc = json.loads((OUT_DIR / "assets" / rel).read_text(encoding="utf-8"))
        res["palettes"].append({"id": pid, "path": f"assets/{rel}", "format": doc["format"], "evidence": doc["evidence_refs"]})

    # ------------------------------------------------------------ procedures
    procs = ir["behaviors"]["procedures"]
    # v0.12 correction of apply_vertical $8312-$8335: when air_frames reaches $3F, INC $03CC runs with
    # A still holding the loaded $AD ($3F), so STA $AD leaves air_frames saturated at 63; clamp >$48 sets $03CC=$46.
    av = procs["apply_vertical"]["steps"]
    def _fix_av(node):
        if isinstance(node, dict) and node.get("op") == "if":
            c = json.dumps(node.get("cond", {}))
            if '"player.air_frames"' in c and '"lit": 63' in c and '"op": "lt"' in c:
                node["else"] = [
                    {"op": "add", "target": "fall.counter", "value": {"lit": 1}, "width": 8},
                    {"op": "if", "cond": {"kind": "compare", "left": {"var": "fall.counter"}, "op": "ge", "right": {"lit": 72}, "width": 8, "signed": False},
                     "then": [{"op": "set", "target": "fall.counter", "value": {"lit": 70}}]},
                    {"op": "set", "target": "player.air_frames", "value": {"lit": 63}},
                ]
                return True
        if isinstance(node, dict):
            for k in ("then", "else", "steps", "body"):
                for ch in node.get(k, []) or []:
                    if _fix_av(ch): return True
        return False
    fixed_av = False
    for st in av:
        if _fix_av(st): fixed_av = True; break
    if not fixed_av:
        raise SystemExit("apply_vertical counter branch not found")
    procs["apply_vertical"]["description"] += " v0.12 correction: air_frames saturates at 63 while fall.counter increments ($8312-$8335); clamp sets $03CC=$46 only."
    # v0.12 addition: fixed-bank $D02C-$D0C8 long-fall landing stun tick (called at $8382 after $8726).
    # If screen_y>=4 and $03CC!=0 and anim_state>=21: every frame&7==0 zero dir.request/accel and DEC $03CC;
    # when the counter reaches 0 request state 0 (D0C8(0)) and set b5=0, else b5=8.
    procs["landing_stun_tick"] = {
        "description": "fixed $D02C long-fall landing stun: while fall.counter($03CC)!=0 and anim_state>=21, every 8th frame clears dir.request/accel and decrements the counter; at 0 requests state 0 and clears b5; otherwise b5=8. The player D521 draw at $D05A-$D0C5 is presentation (classified in verification).",
        "evidence": ["disasm:fixed:$D02C-$D0C8", "validation:Scenario A reference frames 3725-3776"],
        "steps": [
            {"op": "if", "cond": {"kind": "all", "conditions": [
                {"kind": "compare", "left": {"var": "player.screen_y"}, "op": "ge", "right": {"lit": 4}, "width": 8, "signed": False},
                {"kind": "compare", "left": {"var": "fall.counter"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
                {"kind": "compare", "left": {"var": "player.anim_state"}, "op": "ge", "right": {"lit": 21}, "width": 8, "signed": False},
            ]}, "then": [
                {"op": "set", "target": "tmp.b", "value": {"lit": 8}},
                {"op": "set", "target": "tmp.c", "value": {"var": "frame"}},
                {"op": "and", "target": "tmp.c", "value": {"lit": 7}, "width": 8},
                {"op": "if", "cond": {"kind": "compare", "left": {"var": "tmp.c"}, "op": "eq", "right": {"lit": 0}, "width": 8, "signed": False},
                 "then": [
                     {"op": "set", "target": "dir.request", "value": {"lit": 0}},
                     {"op": "set", "target": "accel", "value": {"lit": 0}},
                     {"op": "sub", "target": "fall.counter", "value": {"lit": 1}, "width": 8},
                     {"op": "if", "cond": {"kind": "compare", "left": {"var": "fall.counter"}, "op": "eq", "right": {"lit": 0}, "width": 8, "signed": False},
                      "then": [
                          {"op": "set", "target": "tmp.arg_state", "value": {"lit": 0}},
                          {"op": "call", "process": "request_animation_state"},
                          {"op": "set", "target": "tmp.b", "value": {"lit": 0}},
                      ]},
                 ]},
                {"op": "set", "target": "player.b5", "value": {"var": "tmp.b"}},
            ]},
        ],
    }
    i_fsc = next(i for i, ins in enumerate(procs["player_update"]["steps"]) if ins.get("op") == "call" and ins.get("process") == "fine_scroll_correction")
    procs["player_update"]["steps"].insert(i_fsc + 1, {"op": "call", "process": "landing_stun_tick"})
    procs["player_update"]["description"] += " v0.12: adds landing_stun_tick (fixed $D02C) after fine_scroll_correction."
    # nmi_tick: OAM clear resets cursor to 0x48 before meter tick ($D4CA JSR $DD49)
    procs["nmi_tick"]["steps"].insert(0, {"op": "set", "target": "oam.cursor", "value": {"lit": 72}})
    procs["nmi_tick"]["steps"].insert(1, {"op": "set", "target": "player.sprite_count", "value": {"lit": 0}})
    procs["nmi_tick"]["description"] += " v0.12: fixed $D4CA JSR $DD49 OAM clear resets the sprite cursor $15 to $48."
    # player_update: count player metasprite sprites for the OAM cursor before exit check
    pu = procs["player_update"]["steps"]
    # v0.12: exit-load audio/NMI pause step and save-reset final-step timing
    for ins in pu:
        if ins.get("op") == "exit_transition_check":
            ins["audio_pause_var"] = "loader.audio_pause_left"
    for ins in procs["scene_load_step"]["steps"]:
        if ins.get("op") == "if":
            for sub in ins.get("then", []):
                if isinstance(sub, dict) and sub.get("op") == "scene_load_ready":
                    sub["audio_pause_var"] = "loader.audio_pause_left"
    # save_reset: step 13 for short/scripted loads, step 14 for full 14-tick exit loads (888D frame)
    sls = procs["scene_load_step"]["steps"]
    sr = next(x for x in sls if x.get("op") == "if" and json.dumps(x.get("then", []))[:200].find("scene_load_save_reset") >= 0)
    sr["cond"] = {"kind": "any", "conditions": [
        {"kind": "all", "conditions": [
            {"kind": "compare", "left": {"var": "tmp.load_step"}, "op": "eq", "right": {"lit": 13}, "width": 8, "signed": False},
            {"kind": "any", "conditions": [
                {"kind": "compare", "left": {"var": "loader.short_load"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
                {"kind": "compare", "left": {"var": "loader.exit_load"}, "op": "eq", "right": {"lit": 0}, "width": 8, "signed": False},
            ]},
        ]},
        {"kind": "all", "conditions": [
            {"kind": "compare", "left": {"var": "tmp.load_step"}, "op": "eq", "right": {"lit": 14}, "width": 8, "signed": False},
            {"kind": "compare", "left": {"var": "loader.exit_load"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
            {"kind": "compare", "left": {"var": "loader.short_load"}, "op": "eq", "right": {"lit": 0}, "width": 8, "signed": False},
        ]},
    ]}
    procs["scene_load_step"]["description"] += " v0.12: save_reset occurs at step 14 (888D frame) for full 14-tick exit loads and step 13 for 13-tick short/scripted loads; audio_pause_left cleared on ready."
    tk = ir["behaviors"]["tick"]
    old_cond = tk[0]["cond"]
    tk[0]["cond"] = {"kind": "any", "conditions": [old_cond, {"kind": "all", "conditions": [
        {"kind": "compare", "left": {"var": "scene.loading"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
        {"kind": "compare", "left": {"var": "loader.audio_pause_left"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
        {"kind": "compare", "left": {"var": "scene.load_ticks_left"}, "op": "eq", "right": {"var": "loader.audio_pause_left"}, "width": 8, "signed": False},
    ]}]}
    reset_sets = [{"var": "script.lift.pos_y", "value": 0}, {"var": "script.lift.mode", "value": 128},
                  {"var": "script.lift.overlap", "value": 0}, {"var": "secret.popup", "value": 0}]
    for ins in pu:
        if ins.get("op") == "exit_transition_check":
            ins["room_change_reset"] = copy.deepcopy(reset_sets)
            ins["exit_load_var"] = "loader.exit_load"
    for ins in procs["scene_load_step"]["steps"]:
        stack = [ins]
        while stack:
            x = stack.pop()
            if x.get("op") == "scene_load_ready":
                x["exit_load_var"] = "loader.exit_load"
            if x.get("op") == "if": stack += x.get("then", []) + x.get("else", [])
    sst = procs["start_scene_transition"]["steps"]
    sst[0:0] = [{"op": "set", "target": rv["var"], "value": {"lit": rv["value"]}} for rv in reset_sets]
    sst.insert(0, {"op": "set", "target": "loader.audio_pause_left", "value": {"lit": 0}})
    procs["start_scene_transition"]["description"] += " v0.12: resets lift state bytes $03C7/$03C8/$03C9 ($84C2-$84CC) on every room change."
    p_src = next(s for s in ir["rendering"]["sprite_sources"] if s["id"] == "sprite.player")
    oam_player_ins = {
        "op": "oam_player_sprites", "cursor_var": "oam.cursor", "frame_var": "frame",
        "tile_var": "player.draw_anim_tile", "flip_var": "player.draw_anim_flip", "b5_var": "player.draw_b5",
        "metasprite_table_ref": p_src["metasprite_table_ref"], "pattern_table": int(p_src["pattern_table"]),
        "count_var": "player.sprite_count",
    }
    if "idle_composite" in p_src: oam_player_ins["idle_composite"] = copy.deepcopy(p_src["idle_composite"])
    if "variant_rule" in p_src: oam_player_ins["variant_rule"] = copy.deepcopy(p_src["variant_rule"])
    inserted = False
    for i, ins in enumerate(pu):
        if ins.get("op") == "exit_transition_check":
            pu.insert(i, oam_player_ins); inserted = True; break
    if not inserted:
        raise SystemExit("player_update exit_transition_check not found")
    # hidden secrets: cursor accounting for drawn secret star sprites
    hs_ins = procs["hidden_secrets"]["steps"][0]
    hs_ins["oam_cursor_var"] = "oam.cursor"
    hs_ins["popup_var"] = "secret.popup"
    hs_ins["anim_tick_var"] = "secret.anim_tick"
    procs["hidden_secrets"]["description"] += " v0.12: counts visible available secret star sprites ($D7BF, 1 sprite each) into $15."
    # t02 dispatch: cursor + frame
    t02_ins = procs["t02_dispatch"]["steps"][0]
    t02_ins["oam_cursor_var"] = "oam.cursor"
    t02_ins["frame_var"] = "frame"
    t02_ins["meter_value_var"] = "meter.value"
    t02_ins["meter_display_var"] = "meter.display"
    procs["t02_dispatch"]["description"] += " v0.12: adds bouncing_meter_object (handler 8 $9991) and OAM cursor accounting for drawn handler sprites."
    # $03C9 misidentified in v0.10/v0.11 as loader.column_block; it is the Room 0x0F lift overlap byte.
    ad_json = json.dumps(procs["ambient_decor_tick"])
    if "loader.column_block" in ad_json:
        procs["ambient_decor_tick"] = json.loads(ad_json.replace('"loader.column_block"', '"script.lift.overlap"'))
        procs["ambient_decor_tick"]["description"] += " v0.12: corrected byte $03C9 reference from misidentified loader.column_block to script.lift.overlap ($9DDC F81A overlap)."
    # lift/player coupling block inside player_update ($82C1-$82E0)
    lift_coupling = [
        {"op": "if", "cond": {"kind": "compare", "left": {"var": "script.lift.overlap"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
         "then": [
             {"op": "if", "cond": {"kind": "compare", "left": {"var": "script.lift.mode"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
              "then": [{"op": "play_sfx", "id": {"lit": 3}, "target": "last_sfx_id", "resource": "audio.sfx_3"}]},
             {"op": "if", "cond": {"kind": "compare", "left": {"var": "script.lift.pos_y"}, "op": "lt", "right": {"var": "player.screen_y"}, "width": 8, "signed": False},
              "then": [{"op": "set", "target": "tmp.a", "value": {"var": "script.lift.pos_y"}},
                       {"op": "add", "target": "tmp.a", "value": {"lit": 1}, "width": 8},
                       {"op": "set", "target": "player.screen_y", "value": {"var": "tmp.a"}},
                       {"op": "set", "target": "player.grounded", "value": {"lit": 1}}]},
         ]},
    ]
    # v0.12 correction: original order is $82A6 save screen_y_prev, $82C1-$82E4 lift coupling (JMP $837F
    # skips vel_y INC and all vertical collision/gravity for the frame), then $82E7 INC $AB / vertical.
    lift_coupling = [
        {"op": "set", "target": "tmp.lift_coupled", "value": {"lit": 0}},
    ] + lift_coupling
    # extend inner then with vel_y=0 and coupled flag
    inner = lift_coupling[1]["then"][1]["then"]
    inner.extend([
        {"op": "set", "target": "player.vel_y", "value": {"lit": 0}},
        {"op": "set", "target": "tmp.lift_coupled", "value": {"lit": 1}},
    ])
    idx_syp = next(i for i, ins in enumerate(pu) if ins.get("op") == "set" and ins.get("target") == "player.screen_y_prev")
    idx_add = next(i for i, ins in enumerate(pu) if ins.get("op") == "add" and ins.get("target") == "player.vel_y")
    idx_vert = next(i for i, ins in enumerate(pu) if i > idx_add and ins.get("op") == "if" and "collision_pixel" in json.dumps(ins) and "player.screen_y" in json.dumps(ins))
    not_coupled = {"kind": "compare", "left": {"var": "tmp.lift_coupled"}, "op": "eq", "right": {"lit": 0}, "width": 8, "signed": False}
    add_step = pu[idx_add]
    pu[idx_add] = {"op": "if", "cond": not_coupled, "then": [add_step]}
    pu[idx_vert] = {"op": "if", "cond": not_coupled, "then": [pu[idx_vert]]}
    pu[idx_syp + 1:idx_syp + 1] = lift_coupling
    procs["player_update"]["description"] += " v0.12: lift/player coupling block ($82C1-$82E0) placed before vel_y increment/vertical step: SFX 3 while riding (overlap && mode!=0); when overlap && lift.pos_y < screen_y sets screen_y = lift.pos_y+1, grounded=1, vel_y=0 and skips vel_y increment and vertical collision/apply_vertical this frame (JMP $837F)."
    # room scripts config
    rs_ins = procs["room_scripts"]["steps"][0]
    rs_ins["oam_cursor_var"] = "oam.cursor"
    rs_ins["meter"]["decor_state_var"] = "player.b5"
    rs_ins["meter"]["decor_state_on_increment"] = 8
    rs_ins["meter"]["sound_target_var"] = "last_sfx_id"
    rs_ins["lift"] = {
        "table_resource": "table.script_lift_rooms", "table_stride": 6,
        "state_y_var": "script.lift.pos_y", "state_mode_var": "script.lift.mode", "state_overlap_var": "script.lift.overlap",
        "flag_vars": [f"script.special_flag_{i:02d}" for i in range(9)],
        "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
        "player_anim_state_var": "player.anim_state", "player_b5_var": "player.b5",
        "last_sfx_var": "last_sfx_id",
        "sfx_start_id": 14, "sfx_start_resource": "audio.sfx_14",
        "sfx_arrive_id": 18, "sfx_arrive_resource": "audio.sfx_18",
        "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
    }
    rs_ins["ambient_bee1"] = {
        "gate_room_id": 15, "gate_world_x_hi_lt": 8,
        "b4_var": "script.ambient_b4", "b5_var": "player.b5",
        "rng_vars": ["rng.a", "rng.b", "rng.c"], "rng_result_var": "tmp.rng", "rng_b_var": "rng.b",
    }
    rs_ins["secret_99fd"] = {
        "gate_world_x_hi_lt": 3, "secret_flag_var": "script.room15_secret_flag",
        "player_anim_state_var": "player.anim_state", "queue_b3_var": "queue.b3",
        "overlap_x": 0x01D0, "overlap_half_x": 0x14, "overlap_half_y": 0x0A,
        "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
        "player_anim_index_var": "player.anim_index",
    }
    rs_ins["region_b036"] = {
        "center_x": 0x05A0, "half_width": 0x7F, "center_y": 0xC0, "half_height": 0x08,
        "screen_y_set": 0xBA, "player_screen_y_var": "player.screen_y", "meter_add": 0x60,
        "player_anim_desired_var": "player.anim_desired", "anim_forbidden": [6, 7],
        "anim_request": 6, "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
    }
    procs["room_scripts"]["description"] += (
        " v0.12: vertical_lift_object ($9DDC), ambient_bank14_effect ($F9DE->$BEE1), secret_trigger_99fd ($99FD), "
        "region_damage_effect ($B036) and sprite-cursor accounting for drawn meter/lift/ambient/hidden-secret sprites.")

    # ------------------------------------------------------------ scenes
    scenes = {sc["id"]: sc for sc in ir["scenes"]}
    room0e = scenes["room_0e"]; room13 = scenes["room_13"]
    # Room 0x0E bottom exit -> Room 0x0F becomes modeled (14-tick load observed)
    room0e["exit_lists"]["bottom"] = {
        "list_pointer_cpu": "$C766", "records": [
            {"threshold": 65535, "target_room": 15, "target_scene": "room_15", "modeled": True, "load_ticks": 14,
             "record_cpu": "$C766",
             "evidence": ["phase7:exit_lists[0x0E][1]", "fixed:$C766-$C768",
                          "validation:Room 0x0E bottom exit commit frame 1843, C500 frame 1844, 888D frame 1857 (14-tick load)"]}],
        "evidence": ["phase7:exit_lists[0x0E]", "fixed:$03DD/$03DE header load", "bank0:$83CA-$83F0", "validation:frames 1843-1858"],
    }
    room0e["out_of_scope"] = [x for x in room0e.get("out_of_scope", [])
                              if "Room 0x0F is not reconstructed" not in x]
    # room 0x0D bottom exit keeps 13-tick load; top exit stays unmodeled
    for rec in room13["exit_lists"]["bottom"]["records"]:
        rec.setdefault("load_ticks", 13)

    # ---- room 0x0D additions (rendering metadata unchanged scene semantics)
    room13["name"] = "Room 0x0D: forest, top exit from Room 0x0E (visual reconstruction)"
    room13["out_of_scope"] = [
        "T02 handler 6 platform drawing and Room 0x0D CHR-RAM/background/OAM are reconstructed in v0.12; any residual rendered-pixel differences are classified in verification.",
        "A5E1 scripted transitions 6 (source room 13 -> room 2, trigger 1904,136, flag index 6) and 14 (source room 13 -> room 3, trigger 1136,152, flag $FF) and Room 0x0D top exit ($C75D -> room 12) remain statically defined and are investigated in Phase 12; target scenes are not reconstructed.",
        "Room 0x0D T13 records 18 (x1610,y30) and 51 (x2380,y240) are represented generically; natural pickup not observed.",
    ]
    # room13 exit_lists evidence note update (behavior unchanged pending NMI reassessment)

    # ---- room 0x0F scene
    meta15 = json.loads((assets / "metadata/room15_metadata.json").read_text(encoding="utf-8"))
    stream15 = json.loads((assets / "metadata/room15_stream.json").read_text(encoding="utf-8"))
    # script_handlers (T02)
    h0_table = json.loads((assets / "tables/t02_handler0_oscillating.json").read_text(encoding="utf-8"))["values"]
    h2_table = json.loads((assets / "tables/t02_handler2_toggle.json").read_text(encoding="utf-8"))["values"]
    h3_table = json.loads((assets / "tables/t02_handler3_toggle.json").read_text(encoding="utf-8"))["values"]
    groups = json.loads((assets / "tables/room_visit_group.json").read_text(encoding="utf-8"))["values"]
    masks = json.loads((assets / "tables/room_visit_bit_masks.json").read_text(encoding="utf-8"))["values"]
    handlers15 = []
    h0_state = ["t02.room0e.param25", "t02.room0e.param26", "t02.room0e.param27", "t02.room0e.param28", "t02.room0e.param29"]
    h0_idx = 0
    for e in meta15["room_scripts_t02"]:
        idx = e["table_index"]; hi = e["handler_index"]; p = e["parameter"]
        if hi == 0:
            base = p * 4
            rec = {
                "id": f"room15.h0.p{p}", "kind": "oscillating_meter_object", "entry_index": idx, "handler_index": 0,
                "handler_cpu": "$919E", "parameter": p, "table_cpu": "$8AB3", "table_entry_index": p,
                "table_resource": "table.t02_handler0_oscillating", "table_stride": 4,
                "state_y_var": h0_state[h0_idx] + ".y", "state_dir_var": h0_state[h0_idx] + ".dir",
                "tile_base_low": 147, "tile_base_high": 151, "tile_base_switch_mask": 4, "chain_tile": 155,
                "sprite_attr": 2, "pattern_table": 0, "draw_chain_y_offset": -8,
                "overlap_y_offset": 20, "overlap_y_half_height": 12, "overlap_x_offset": 8, "overlap_x_half_width": 16,
                "meter_add": 20, "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                "rng_trigger_max": 5, "visibility_margin": 8,
                "evidence": ["phase7:t02_script_table.entries[room_id=15]", "bank1:$919E-$9220", f"bank1:$8AB3+{p}*4",
                             f"shared handler-0 state slot {h0_idx} -> ${0x04E5 + 2 * h0_idx:04X}",
                             "validation:Room 0x0F probe frame 1858+"],
            }
            handlers15.append(rec); h0_idx += 1
        elif hi in (2, 3):
            group = groups[idx]; mask = masks[idx & 7]; bit = idx & 7
            handlers15.append({
                "id": f"room15.h{hi}.p{p}", "kind": "overlap_toggle_object", "entry_index": idx,
                "handler_index": hi, "handler_cpu": "$9365" if hi == 2 else "$93CA", "parameter": p,
                "table_cpu": "$8BA0" if hi == 2 else "$8C18", "table_entry_index": p,
                "table_resource": "table.t02_handler2_toggle" if hi == 2 else "table.t02_handler3_toggle",
                "table_stride": 3, "tile_base": 0xCF if hi == 2 else 0xD3, "sprite_attr": 1,
                "pattern_table": 0, "draw_y_offset": -8, "overlap_y_offset": 16, "overlap_y_extent": 10,
                "overlap_x_offset": 8, "overlap_x_extent": 12,
                "flag_word_var": "script.flag_word8", "flag_bit": bit, "flag_mask": mask,
                "trigger_pending_var": "pickup.pending",
                "evidence": ["phase7:t02_script_table.entries[room_id=15]", f"fixed:$C200[{idx}]={group}", f"fixed:$F918[{bit}]={mask}",
                             "bank1:$9365-$93C9" if hi == 2 else "bank1:$93CA-$942E", "validation:Room 0x0F probe"],
            })
        elif hi == 8 and p == 1:
            handlers15.append({
                "id": "room15.h8.p1", "kind": "bouncing_meter_object", "entry_index": idx, "handler_index": 8,
                "handler_cpu": "$9991", "parameter": p, "table_cpu": "$8D4B", "table_entry_index": p,
                "table_resource": "table.t02_handler8_bouncing", "table_stride": 7,
                "vectors_table": "table.t02_handler8_vectors",
                "state_x_lo_var": "t02.room13.h6_p3.x_lo", "state_x_hi_var": "t02.room13.h6_p3.x_hi",
                "state_y_var": "t02.room13.h6_p3.dir", "state_rnd_var": "t02.room13.h6_p3.timer",
                "state_counter_var": "t02.room15.h8.p1.counter",
                "tile_base": 160, "pattern_table": 0,
                "evidence": ["phase7:t02_script_table.entries[room_id=15,handler=8,param=1]", "bank1:$9991-$9AAB",
                             "bank1:$9924-$9980 init", "bank1:$8D4B+1*7", "$04EF-$04F3 shared state bytes",
                             "validation:Room 0x0F probe frame 1858 ($04EF=$64,$04F1=$1E,$04F2=$DA,$04F3=$01)"],
            })
        else:
            raise SystemExit(f"unmodelled Room 15 T02 handler {hi} param {p}")
    # world objects
    wobj15 = []
    for o in meta15["t13_objects"]:
        rec = o["record_index"]; slot = o["object_index"]; tb = o["tile_base"]
        wobj15.append({
            "id": f"room15.t13_record_{rec:02d}", "kind": "t13_object", "record_index": rec, "object_index": slot,
            "world_x": o["world_x"], "screen_y": o["screen_y"], "source_tiles_cpu": o["source_tiles_cpu"],
            "source_tiles_bank": o["source_tiles_bank"],
            "rendering": {"tiles": {"top_left": tb, "top_right": tb + 1, "bottom_left": tb + 2, "bottom_right": tb + 3},
                          "attr": 0, "pattern_table": 0, "palette_ref": "palette.room15_sprites"},
            "interaction": {"kind": "collectible", "active_var": f"t13.record_{rec:02d}_active",
                            "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
            "evidence": o["evidence"] + ["bank0:$89CC-$8A62", "fixed:$F2B0-$F2CC", "phase12:Room 0x0F metadata"],
        })
    # room script stream entries
    stream_entries = []
    for e in stream15["entries"]:
        kind = e["kind"]
        params = dict(e["parameters"])
        ent = {
            "id": f"room15.script.{e['order']:02d}", "order": e["order"], "stream_offset": e["stream_offset"],
            "handler_shim_cpu": e["handler_shim_cpu"], "handler_cpu": e["handler_cpu"], "handler_bank": e["handler_bank"],
            "kind": kind, "parameters": params, "parameter_bytes_hex": e["parameter_bytes_hex"],
            "trigger": "every_normal_frame", "presentation_only": kind == "oam_priority_pass",
            "evidence": ["bank1:$A8A4", "fixed:$F482-$F4B7", "bank0:%s" % e["handler_cpu"]],
        }
        if kind == "meter_bonus_object":
            ent["semantics"] = "$F4E1 shim reads 3 parameter bytes (world_x lo/hi, screen_y) then switches to bank 0 and calls $87E4; visible when (world_x-left) high byte is 0; F81A overlap trigger_y=screen_y+8, half_x=9, y_extent=26; on overlap $F328(+2) meter add."
        elif kind == "t13_slot_scan":
            ent["semantics"] = "$8966 T13 slot setup/scan (scans 10 slots by $89CC; collectibles handled by world_objects_tick)."
        elif kind == "oam_priority_pass":
            ent["semantics"] = "$F4B8 shim reads one priority threshold byte ($D6) into $34, selects bank 8, runs $B8A3 OAM attribute bit-5 pass; presentation-only."
        elif kind == "vertical_lift_object":
            ent["semantics"] = "$9DDC-$9FED room table ($9DA6 stride 6) vertical lift object at world_x 1044, y 55..175: overlap F81A(x,state_y,9,26), proximity/armed/ride state machine, SFX 14/18, player anim 0x12 ride, player.screen_y=state_y+2 while anim_state==0x12, b5=5/6/0, D7BF tile C8-CE drawing."
            ent["render_config"] = {
                "table_resource": "table.script_lift_rooms", "table_stride": 6, "state_y_var": "script.lift.pos_y",
                "tiles": {"chain": 200, "left_top": 201, "left_bottom": 204, "mid_top": 202, "mid_bottom": 205,
                          "right_top": 203, "right_bottom": 206},
                "sprite_attr": 2, "chain_attr_override": 34,
            }
        elif kind == "ambient_bank14_effect":
            ent["semantics"] = "fixed $F9DE selects bank 14 and jumps $BEE1: skipped when room==15 and camera high byte ($9D) < 8; otherwise $B4 update, $B5=4 in [$81,$C7], RNG OAM fill loop from cursor $15 (count (256-$15)/4), VRAM queue tile animation, OAM snow sprites."
        elif kind == "secret_trigger_99fd":
            ent["semantics"] = "$99FD-$9A7A: returns when world_x>=768; when $0724==0 and player.anim_state==$10 and queue B3 != $24 tests (buggy A=queue.b3) F84C box center (464, queue.b3) half (20,10); on hit requests anim state $11 and increments anim_index. Tile drawing via $D63E is presentation."
        elif kind == "region_damage_effect":
            ent["semantics"] = "$B036-$B061: F84C box center (1440,192) half (127,8); on overlap sets player.screen_y=$BA, meter +$60 via $F328, and requests anim state 6 when anim_desired not in {6,7}."
        stream_entries.append(ent)
    room15 = {
        "id": "room_15", "name": "Room 0x0F: long hillside room reached from Room 0x0E bottom exit", "room_id": 15,
        "width_tiles": 340, "height_tiles": 24,
        "background_tilemap_ref": "tilemap.room15", "collision_map_ref": "tilemap.room15",
        "sprite_palette_ref": "palette.room15_sprites",
        "room_scripts": [], "unmodeled_room_scripts": [],
        "load": {
            "loader": "ordinary_room_change", "ticks": 14, "width_blocks": 85, "start_coord": 0x8000,
            "script_table_start_index": meta15["load"]["script_table_start_index"],
            "script_table_end_index": meta15["load"]["script_table_end_index"],
            "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
            "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
            "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
            "t02_init_handlers": [
                {"handler_index": 0, "init_kind": "noop_no_advance", "enumeration_count": 5,
                 "evidence": ["bank1:$9FA9[0]=$9FC3 stub", "bank1:$868F-$86CD", "phase7:t02_script_table entries 63-67"]},
                {"handler_index": 2, "init_kind": "noop_no_advance", "enumeration_count": 1,
                 "evidence": ["bank1:$9FA9[2]=$9FC3 stub", "phase7:t02_script_table entry 68"]},
                {"handler_index": 3, "init_kind": "noop_no_advance", "enumeration_count": 1,
                 "evidence": ["bank1:$9FA9[3]=$9FC3 stub", "phase7:t02_script_table entry 69"]},
                {"handler_index": 8, "init_kind": "bouncing_meter_object_init",
                 "table_resource": "table.t02_handler8_bouncing", "table_entry_index": 1, "table_stride": 7,
                 "evidence": ["bank1:$9FA9[8]=$9924", "bank1:$9924-$9980", "validation:Room 0x0F load frame 1844 $04E5=$2C,$04E6=$01 (x_max=300)"]},
            ],
            "evidence": ["phase7:room_descriptor_inventory.json#room_headers[room_id=15]", "fixed:$C500-$C712",
                         "bank0:$83F2/$845E/$84EC-$852C", "bank12:$A821 room header", "validation:natural Room 0x0E bottom exit frame 1843 (probe) and Room 0x0F scene capture"],
        },
        "camera": {"mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192, "follow_center_x": 128,
                   "initial_left_x": 0, "max_left_x": 2464,
                   "bounds_note": "Entry from Room 0x0E bottom exit yields commit world_x and +128 start-coord delta; 32-iteration centering yields left = world_x-128; max_left_x = 340*8-256 = 2464."},
        "out_of_scope": [
            "Bottom exit records ($C76C threshold 500 -> Room 0x13; $C76F threshold 65535 -> Room 0x11) are declared as unmodeled exit records; target scenes are not reconstructed in Phase 12.",
            "Room 0x0F bottom exits are not claimed reachable; investigation status is recorded in evidence/world_graph.json.",
            "Room 0x0F special secret pickup state machine $910E (sets $0724, queues item, score) is only reachable through the $99FD trigger; not observed in natural gameplay in Phase 12 and remains partially modeled.",
            "Ambient bank-14 OAM snow sprites are presentation-only; their RNG consumption and $B4/$B5 state effects are modeled, OAM records are not mapped semantically.",
            "Room 0x0F T13 records 17/33/37/56/59 and T02 entries 63-70 are statically represented; natural reachability is recorded per object in evidence/world_graph.json.",
        ],
        "script_handlers": handlers15,
        "world_objects": wobj15,
        "scene_transitions": [],
        "item_use_rules": [{
            "id": "room15.record59_lift_activate", "handler_kind": "room_table_item_handler",
            "source_room": 15, "required_record_index": 59, "inventory_record_var": "queue.b3",
            "trigger_x": 1044, "trigger_y_var": "script.lift.pos_y", "half_x": 9, "y_extent": 26,
            "set_flag_var": "script.special_flag_00", "set_flag_value": 1,
            "timers_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
            "f2_var": "queue.f2", "clear_queue_vars": [],
            "score_var": "score", "score_add": 10, "score_digits": 4,
            "last_sfx_var": "last_sfx_id", "sfx_id": 12, "sfx_resource": "audio.sfx_12",
            "evidence": ["bank0:$8BC0-$8C2C item-use dispatch (SFX 12, timers=1, F2=1, jump table $8C3D[record.byte6])",
                         "bank0:$9FF0-$A03A record-59 handler: room table $9DA6, F81A(x=1044, y=$03C7, half 9, extent 26), $8C30, $0733[record.byte9]=1, $D3F4(A=1,Y=2) => +10 score",
                         "bank0:$8C30-$8C3C queue/slot clear tail",
                         "validation:natural probe_lift item use frame 2496 (tick 1597), score 32->42, $0733 0->1, SFX 12, lift activation frame 2497"],
        }],
        "exit_lists": {
            "top": {"list_pointer_cpu": "$C769", "records": [
                {"threshold": 65535, "target_room": 14, "record_cpu": "$C769", "target_scene": "room_0e", "modeled": True, "load_ticks": 14, "audio_pause_step": 13, "resume_nmi_skip_world_x_lt": 2048,
                 "evidence": ["phase7:exit_lists[0x0F][0]", "fixed:$C769", "validation:Scenario B reference frames 2756-2771 (84EC 2757, 888D 2770, 14-frame load, first move 2771)", "validation:Scenario A reference frames 3857-3872 (84EC 3858, 888D 3871, first move 3872)",
                 "validation:Scenario B resume tick frame 2771 zero APU/NMI writes at commit world_x 1253 (skip); Scenario A resume tick frame 3872 NMI present at commit world_x 2147 (no skip); threshold 2048 inferred within (1253, 2147]"]}],
                "evidence": ["phase7:exit_lists[0x0F]", "fixed:$C713-$C73B", "fixed:$C769-$C76B"]},
            "bottom": {"list_pointer_cpu": "$C76C", "records": [
                {"threshold": 500, "target_room": 19, "record_cpu": "$C76C", "target_scene": None, "modeled": False,
                 "evidence": ["phase7:exit_lists[0x0F][1]", "fixed:$C76C-$C76E", "target Room 0x13 not reconstructed"]},
                {"threshold": 65535, "target_room": 17, "record_cpu": "$C76F", "target_scene": None, "modeled": False,
                 "evidence": ["phase7:exit_lists[0x0F][2]", "fixed:$C76F-$C771", "target Room 0x11 not reconstructed"]}],
                "evidence": ["phase7:exit_lists[0x0F]", "fixed:$C713-$C73B", "fixed:$C76C-$C771"]},
        },
        "room_script_stream": {
            "stream_cpu": stream15["stream_cpu"], "stream_bank": 1,
            "stream_resource": "table.aux_script_stream_room15",
            "dispatch_cpu": "$F48A", "dispatch_bank": "fixed", "terminator_hex": "0000",
            "entries": stream_entries,
            "evidence": ["fixed:$F482-$F4B7", "bank1:$A8A4", "phase12:room15_stream metadata"],
        },
    }
    ir["scenes"].append(room15)

    # ------------------------------------------------------------ rendering
    rd = ir["rendering"]
    rd["layers"] += [
        {"id": "background.room13", "scene_ref": "room_13", "kind": "background", "tilemap_ref": "tilemap.room13",
         "tileset_ref": "chr.room13", "pattern_table": 1, "palette_ref": "palette.room13_bg", "camera_follow": True,
         "attributes_path": "assets/tilemaps/room13_attributes.bin"},
        {"id": "hud.room13", "scene_ref": "room_13", "kind": "hud", "tilemap_ref": "tilemap.hud",
         "tileset_ref": "chr.room13", "pattern_table": 1, "palette_ref": "palette.room13_bg", "camera_follow": False,
         "y": 192, "attributes_path": "assets/tilemaps/hud_attributes.bin"},
        {"id": "background.room15", "scene_ref": "room_15", "kind": "background", "tilemap_ref": "tilemap.room15",
         "tileset_ref": "chr.room15", "pattern_table": 1, "palette_ref": "palette.room15_bg", "camera_follow": True,
         "attributes_path": "assets/tilemaps/room15_attributes.bin"},
        {"id": "hud.room15", "scene_ref": "room_15", "kind": "hud", "tilemap_ref": "tilemap.hud",
         "tileset_ref": "chr.room15", "pattern_table": 1, "palette_ref": "palette.room15_bg", "camera_follow": False,
         "y": 192, "attributes_path": "assets/tilemaps/hud_attributes.bin"},
    ]
    ss = rd["sprite_sources"]
    def add_ss(src):
        if not any(s["id"] == src["id"] for s in ss):
            ss.append(src)
    # generic hidden secret star sprite source (all scenes with room_id)
    add_ss({
        "id": "sprite.hidden_secret_star", "kind": "hidden_secret_sprite", "pattern_table": 0, "palette_ref": "$scene.sprites",
        "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
        "room_table": "table.secret_rooms", "x_lo_table": "table.secret_x_lo", "x_hi_table": "table.secret_x_hi",
        "y_table": "table.secret_y", "group_table": "table.room_visit_group", "mask_table": "table.room_visit_bit_masks",
        "secret_flags": [f"secret.flag_byte{i}" for i in range(8)],
        "tile_sequence_table": "table.secret_tile_sequence",
    })
    for s in ss:
        if s["id"] == "sprite.player":
            s["active_count_var"] = "player.sprite_count"
    # room 0x0E ambient/meter output for later checkpoints
    add_ss({"id": "sprite.room0e.meter_bonus", "kind": "meter_bonus_group", "scene_ref": "room_0e",
            "pattern_table": 0, "palette_ref": "palette.room0e_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room0e.ambient_b8c5", "kind": "ambient_b8c5_group", "scene_ref": "room_0e",
            "pattern_table": 0, "palette_ref": "palette.room0e_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
            "y_offset_table": "table.b8c5_cooldown_y_offsets"})
    # room 0x0D sources
    for o in room13["world_objects"]:
        add_ss({"id": f"sprite.room13.world_record_{o['record_index']:02d}", "kind": "world_object_quad", "scene_ref": "room_13",
                "object_id": o["id"], "palette_ref": "palette.room13_sprites",
                "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    for h in room13["script_handlers"]:
        if h["kind"] == "overlap_toggle_object":
            add_ss({"id": f"sprite.room13.{h['id'].split('.',1)[1].replace('.','')}", "kind": "t02_object_quad",
                    "scene_ref": "room_13", "handler_id": h["id"], "pattern_table": 0,
                    "palette_ref": "palette.room13_sprites",
                    "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room13.oscillating", "kind": "t02_oscillating_group", "scene_ref": "room_13",
            "pattern_table": 0, "palette_ref": "palette.room13_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room13.h6_platform", "kind": "t02_moving_meter_platform_group", "scene_ref": "room_13",
            "handler_id": "room13.h6.p3", "pattern_table": 0, "palette_ref": "palette.room13_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room13.meter_bonus", "kind": "meter_bonus_group", "scene_ref": "room_13",
            "pattern_table": 0, "palette_ref": "palette.room13_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room13.ambient_b8c5", "kind": "ambient_b8c5_group", "scene_ref": "room_13",
            "pattern_table": 0, "palette_ref": "palette.room13_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi",
            "y_offset_table": "table.b8c5_cooldown_y_offsets"})
    # room 0x0F sources
    for o in wobj15:
        add_ss({"id": f"sprite.room15.world_record_{o['record_index']:02d}", "kind": "world_object_quad", "scene_ref": "room_15",
                "object_id": o["id"], "palette_ref": "palette.room15_sprites",
                "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    for h in handlers15:
        if h["kind"] == "overlap_toggle_object":
            add_ss({"id": f"sprite.room15.{h['id'].split('.',1)[1].replace('.','')}", "kind": "t02_object_quad",
                    "scene_ref": "room_15", "handler_id": h["id"], "pattern_table": 0,
                    "palette_ref": "palette.room15_sprites",
                    "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room15.oscillating", "kind": "t02_oscillating_group", "scene_ref": "room_15",
            "pattern_table": 0, "palette_ref": "palette.room15_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room15.h8_bouncing", "kind": "t02_bouncing_group", "scene_ref": "room_15",
            "handler_id": "room15.h8.p1", "pattern_table": 0, "palette_ref": "palette.room15_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room15.meter_bonus", "kind": "meter_bonus_group", "scene_ref": "room_15",
            "pattern_table": 0, "palette_ref": "palette.room15_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})
    add_ss({"id": "sprite.room15.vertical_lift", "kind": "vertical_lift_group", "scene_ref": "room_15",
            "stream_entry_id": "room15.script.05", "pattern_table": 0, "palette_ref": "palette.room15_sprites",
            "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"})

    # ------------------------------------------------------------ provenance / unresolved / extensions
    ir["provenance"]["phase12_evidence_index"] = "output/semantic-model-v2/phase-12/evidence/evidence_index.json"
    ir["provenance"]["resource_manifest"] = "output/semantic-model-v2/phase-12/vertical_slice/resource_manifest.json"
    ir["provenance"]["world_graph"] = "output/semantic-model-v2/phase-12/evidence/world_graph.json"
    ir["provenance"]["reconstruction_method"] += (
        " Phase 12: additive Room 0x0F scene (collision/CHR/palette/T02 handler 8/T13/script handlers), "
        "Room 0x0D CHR-RAM/background/OAM visual reconstruction, OAM cursor accounting; no capture byte used as reconstruction input.")
    unresolved = []
    for u in ir["unresolved"]:
        if u["id"] in ("U26", "U27"):
            continue  # resolved in Phase 12 (Room 0x0F scene reconstructed; Room 0x0D rendering reconstructed)
        unresolved.append(u)
    unresolved += [
        {"id": "U33", "description": "Room 0x0F bottom exit records: $C76C threshold 500 -> Room 0x13 (target room 19), $C76F threshold 65535 -> Room 0x11 (target room 17). Target scenes are not reconstructed; natural reachability investigated in Phase 12 and recorded in world_graph.json.", "classification": "OUT_OF_SCOPE", "impact": "Exit records declared unmodeled; runtime raises if a bottom exit is triggered in a modeled scenario."},
        {"id": "U34", "description": "Room 0x0F special secret routine $910E (sets $0724, queues item, score) and the $99FD trigger branch (which contains an original `LDX #$B0` overwritten by `LDX #$14` leaving A=queue.b3) are modeled to the extent supported by static and dynamic evidence; natural pickup has not been observed.", "classification": "UNKNOWN", "impact": "Secret pickup effects beyond the modeled trigger path are not claimed."},
        {"id": "U35", "description": "Bank-14 $BEE1 ambient snow OAM sprites (random via $FC9E into remaining OAM slots) are not represented in semantic OAM; their RNG consumption, $B4/$B5 state effects and gate are modeled.", "classification": "PRESENTATION_DIFFERENCE", "impact": "OAM comparisons in Room 0x0F with camera high byte >= 8 classify snow sprites as ambient presentation (not compared as gameplay sprites)."},
        {"id": "U36", "description": "Exit-resume NMI suppression is modeled by the inferred record field resume_nmi_skip_world_x_lt (Room 0x0D bottom exit: 1024 from Phase 11; Room 0x0F top exit: 2048 inferred in Phase 12 from Scenario B commit world_x 1253 skipped vs Scenario A commit world_x 2147 not skipped; exact mechanism/cycle alignment not established and no cycle-exact PPU alignment model is implemented).", "classification": "HYPOTHESIS", "impact": "Exit-resume tick NMI work is either run or skipped according to the observed threshold; classified as timing approximation."},
        {"id": "U37", "description": "CHR-RAM carrying after Room 0x0F -> Room 0x0E leaves room-0x0E bytes not overwritten by the 0x0F visit; a static per-scene tileset cannot represent both pre- and post-Room-0x0F states.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Render checkpoints after returning from Room 0x0F are either excluded or classified as temporal CHR carry differences."},
        {"id": "U38", "description": "T02 handlers 1, 4, 5, 7, 9-12 and additional rooms remain out of scope; only handlers 0, 2, 3, 6, 8 used by modeled rooms are reconstructed.", "classification": "OUT_OF_SCOPE", "impact": "None for modeled rooms."},
    ]
    ir["unresolved"] = unresolved
    ir["extensions"] = dict(ir.get("extensions", {}))
    ir["extensions"]["phase12"] = {
        "room_0f_scene": "room_15",
        "world_graph_ref": "evidence/world_graph.json",
        "new_t02_handler_kind": "bouncing_meter_object (handler 8 $9991 / init $9924)",
        "new_script_handler_kinds": ["vertical_lift_object ($9DDC)", "ambient_bank14_effect ($F9DE->$BEE1)",
                                     "secret_trigger_99fd ($99FD)", "region_damage_effect ($B036)"],
        "oam_cursor_model": "oam.cursor ($15) reset to $48 in nmi_tick; advanced by player/T02/script draw counts",
        "room_0d_visual": {"chr": "chr.room13", "background": "tilemap.room13 + palette.room13_bg", "oam_sources": "room13 world/t02/oscillating/h6 platform/meter bonus/ambient/hidden secret"},
        "room_0f_visual": {"chr": "chr.room15", "background": "tilemap.room15 + palette.room15_bg", "oam_sources": "room15 world/t02/oscillating/h8 bouncing/meter bonus/vertical lift/hidden secret"},
        "nmi_timing_status": "Threshold preserved as inferred; additional capture evidence recorded in evidence/nmi_timing_report.json",
        "preserved_versions": ["0.8.0", "0.9.0", "0.10.0", "0.11.0"],
    }
    ir["extensions"]["phase12"]["chr_timeline_ref"] = "metadata/chr_timeline_phase12.json"
    return ir


def main() -> int:
    ir = build()
    jwrite(OUT_DIR / "game_ir.json", ir)
    h = hashlib.sha256((OUT_DIR / "game_ir.json").read_bytes()).hexdigest()
    print(f"wrote {OUT_DIR / 'game_ir.json'} sha256={h} vars={len(ir['state']['variables'])} scenes={[s['id'] for s in ir['scenes']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
