"""Phase 14 item-use handler descriptors (32 in-table indices, $8C3D-$8C7C).

Each descriptor is data-only and executed by the generic runtime instruction
`item_use_attempt` (use_handler_descriptors). Index classification follows the
Stage B Revision 2 exhaustive 40-index table:
  DECODED 30: 1, 2, 3, 5..31
  STUB 2:     0 ($8C2F RTS), 4 ($A1FC dispatch guard -> immediate RTS)
  UNUSED 8:   32..39 (not dispatch table entries; no descriptor)
"""
from __future__ import annotations

F84C = "f84c"
F81A = "f81a"


def _hb(kind, cx, cy, hx, hy):
    return {"kind": kind, "center_x": int(cx), "center_y": int(cy), "half_x": int(hx), "half_y": int(hy)}


def _tile(t, x, y):
    return {"tile": int(t), "x": int(x), "y": int(y)}


def _sv(var, val):
    return {"var": var, "value": int(val)}


def _anim(bf, lo, hi, c0_from_slot=True, rec_ptr=True, c1=None, c1_neg=False):
    d = {"c0_from_slot_offset": c0_from_slot, "bf_value": int(bf), "vector_cpu_lo": int(lo),
         "vector_cpu_hi": int(hi), "record_pointer": rec_ptr, "c1_value": c1}
    if c1_neg:
        d["c1_negate_world_x_check"] = True
    return d


EVID = "bank0:$8BC0-$8C2C dispatch; T13 records $F599 stride 10 byte6; jump table $8C3D (32 entries)"

HANDLER_SPECS = [
    # index, cpu, kind, classification, extra fields
    (0, "$8C2F", "noop", "stub", {"notes": "$8C2F RTS; dispatch common effects only; item still consumed by queue timers."}),
    (1, "$8C80", "door_transition_handler", "decoded",
     {"clear_display_slot": True, "table_tile_updates": "door_transition_table", "record_table_byte9": True,
      "visited_flag_index": 0, "score_add": 2, "score_digit_position": 3,
      "notes": "Room-guarded door/transition handler: entry=$A5D4+13*(record byte9+1); entry[3]==room; F81A(entry[0..1],entry[2]); $8C30; visited byte $073D+byte9=1; two $9754 (entry[11],X=entry[9],Y=entry[10]) and (entry[12],X=entry[9],Y=entry[10]+1); D3F4(2,3)=+2."}),
    (2, "$8CF2", "room_animation_effect", "decoded",
     {"required_room": 5, "hitbox": _hb(F84C, 590, 112, 16, 10), "score_add": 5, "score_digit_position": 3,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6",
      "animation_slot": _anim(0x20, 0x3F, 0x8D),
      "notes": "$C0=$0721,$BF=$20,$C3/$C4=$8D3F,$C5/$C6=record ptr,D3F4(5,3)=+5,SFX 6."}),
    (3, "$9FF0", "lift_table_handler", "decoded",
     {"clear_display_slot": True, "score_add": 10, "score_digit_position": 2,
      "notes": "Lift table $9DA6 entry = record byte9; entry[0]==room; F81A(entry[1..2], lift y $03C7); $8C30; $0733+byte9=1; D3F4(1,2)=+10."}),
    (4, "$A1FC", "dispatch_guard_stub", "stub",
     {"notes": "LDA $95; BEQ $A209; RTS. Dispatch $8BDB writes $95=1 before JMP ($0022), so every dispatch returns at $A208; table-driven body $A209-$A28A unreachable from dispatch."}),
    (5, "$8DD2", "scripted_room_gate", "decoded",
     {"required_room": 9, "guard_vars": [{"var": "item.flag_03C3", "op": "eq", "value": 0}],
      "hitbox": _hb(F81A, 922, 160, 9, 26), "inc_vars": ["item.flag_03C3"],
      "deferred_tile_updates": [_tile(0xB5, 0x1C, 4)],
      "notes": "$03C3==0; F81A($039A=922,$A0=160); sets display slot/compact record; INC $03C3; $03C4 select $9754 queue position; $9754(tile $B5,X $1C,Y 4); no score/SFX."}),
    (6, "$96AA", "hitbox_room_action", "decoded",
     {"required_room": 17, "hitbox": _hb(F84C, 870, 100, 16, 30), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0x89, 0x1A, 3), _tile(0x88, 0x1B, 3)],
      "set_vars": [_sv("mine.bridge_state", 1)], "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x11 axe; F84C(870,100,16,30); $8C30; $9754(0x89,0x1A,3),(0x88,0x1B,3); $0728=1; D3F4(1,2)=+10."}),
    (7, "$9080", "sliding_tile_effect", "decoded",
     {"required_room": 24, "hitbox": _hb(F84C, 1450, 80, 20, 16), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0x9C, 0x2D, 2), _tile(0x9A, 0x2D, 1), _tile(0x9B, 0x2D, 0)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x18 magic green bean; F84C(1450,80,20,16); $8C30; three $9754; D3F4(1,2)=+10."}),
    (8, "$9B31", "room_animation_effect", "decoded",
     {"required_room": 24, "hitbox": _hb(F84C, 806, 80, 16, 10), "alt_hitbox": _hb(F81A, 932, 80, 9, 26),
      "score_add": 10, "score_digit_position": 2, "sfx_id": 6, "sfx_resource": "audio.sfx_6",
      "animation_slot": _anim(0x48, 0x9B, 0x9B),
      "notes": "Room 0x18 salt; primary F84C(806,80,16,10) -> $C1=1 else F81A(932,80) -> $C1=$FF; $C0,$BF=$48,$C3/$C4=$9B9B,D3F4(1,2)=+10,SFX 6."}),
    (9, "$A774", "world_x_flag_handler", "decoded",
     {"required_room": 19, "world_x_range": {"min": 0x0375, "max_exclusive": 0x04CB},
      "guard_vars": [{"var": "item.flag_00F9", "op": "eq", "value": 0},
                     {"var": "item.flag_00FC", "op": "ne", "value": 0xFF}],
      "score_add": 10, "score_digit_position": 2, "sfx_id": 6, "sfx_resource": "audio.sfx_6",
      "inc_vars": ["item.flag_00F9"], "animation_slot": _anim(0xB9, 0xA7, 0xC8),
      "notes": "Room 0x13 chicken; $F9==0, $FC!=$FF, world_x in [885,1227); $C0=$0721,$BF=$B9,$C3/$C4=$C8A7,D3F4(1,2)=+10,INC $F9,$C1=$FC,SFX 6."}),
    (10, "$90BF", "hitbox_room_action", "decoded",
     {"required_room": 18, "hitbox": _hb(F84C, 2994, 80, 16, 10), "clear_display_slot": True,
      "set_vars": [_sv("item.flag_0727", 1)], "deferred_tile_updates": [_tile(0x5A, 0x5D, 2)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x12 chest; F84C(2994,80,16,10); $8C30; $0727=1; D3F4(1,2)=+10; $9754(0x5A,0x5D,2)."}),
    (11, "$90F0", "slot_scan_handler", "decoded",
     {"required_room": 15, "hitbox": _hb(F84C, 464, 176, 20, 10), "clear_display_slot": True,
      "set_vars": [_sv("item.flag_0724", 1)], "song_request": 2, "score_add": 10, "score_digit_position": 2,
      "slot_scan": {"record_filter": [0x25], "display_y_set": 0xA0}, "anim_request": 0x11, "inc_anim_index": True,
      "notes": "Room 0x0F frog; F84C(464,176,20,10); $8C30; $0724=1; $F01C(2); D3F4(1,2)=+10; slot scan rec $25 Y=$A0; D0C8($11); INC $A9."}),
    (12, "$94BE", "sliding_tile_effect", "decoded",
     {"required_room": 27, "hitbox": _hb(F84C, 712, 64, 28, 10), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0xB6, 0x16, 2), _tile(0xB5, 0x17, 1), _tile(0x01, 0x16, 1)],
      "notes": "Room 0x1B crowbar; F84C(712,64,28,10); $8C30; three $9754; no score/SFX."}),
    (13, "$95B1", "flag_room_action", "decoded",
     {"required_room": 35, "hitbox": _hb(F84C, 1000, 144, 24, 10), "clear_display_slot": True,
      "set_vars": [_sv("item.flag_073C", 1)], "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x23 rug; F84C(1000,144,24,10); $8C30; $073C=1; D3F4(1,2)=+10."}),
    (14, "$913F", "slot_scan_handler", "decoded",
     {"required_room": 5, "hitbox": _hb(F84C, 100, 176, 50, 10), "clear_display_slot": True,
      "set_vars": [_sv("item.flag_072E", 1)], "song_request": 7, "score_add": 10, "score_digit_position": 2,
      "slot_scan": {"record_filter": [0x30], "display_y_set": 0x9F}, "anim_request": 0x11, "inc_anim_index": True,
      "notes": "Room 0x05 medicine; F84C(100,176,50,10); $8C30; $072E=1; $F01C(7); D3F4(1,2)=+10; slot scan rec $30 Y=$9F; D0C8($11); INC $A9."}),
    (15, "$8E44", "flag_room_action", "decoded",
     {"required_room": 29, "guard_vars": [{"var": "item.flag_0722", "op": "eq", "value": 0}],
      "hitbox": _hb(F84C, 1730, 144, 16, 16), "clear_display_slot": True,
      "inc_vars": ["item.flag_0722"], "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x1D winch; $0722==0; F84C(1730,144,16,16); $8C30; $0723=$C8; INC $0722; D3F4(1,2)=+10."}),
    (16, "$9011", "sliding_tile_effect", "decoded",
     {"required_room": 23, "hitbox": _hb(F84C, 1172, 96, 16, 10), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0x4D, 0x25, 3), _tile(0x4E, 0x26, 3), _tile(0x4F, 0x27, 3)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x17 rope bridge kit; F84C(1172,96,16,10); $8C30; three $9754; D3F4(1,2)=+10."}),
    (17, "$904D", "sliding_tile_effect", "decoded",
     {"required_room": 23, "hitbox": _hb(F84C, 1220, 176, 20, 10), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0x07, 0x25, 5), _tile(0x08, 0x26, 5)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x17 spade; F84C(1220,176,20,10); $8C30; D3F4(1,2)=+10; $9754(0x07,0x25,5),(0x08,0x26,5)."}),
    (18, "$94FD", "flag_room_action", "decoded",
     {"required_room": 22, "hitbox": _hb(F84C, 1552, 176, 20, 10), "clear_display_slot": True,
      "set_vars": [_sv("item.flag_00F8", 1)], "deferred_tile_updates": [_tile(0x3C, 0x30, 5)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x16 pickaxe; F84C(1552,176,20,10); $8C30; $F8=1; $9754(0x3C,0x30,5); D3F4(1,2)=+10."}),
    (19, "$918F", "slot_scan_handler", "decoded",
     {"required_room": 29, "guard_vars": [{"var": "item.flag_0725", "op": "eq", "value": 0}],
      "hitbox": _hb(F84C, 946, 128, 30, 10), "clear_display_slot": True,
      "inc_vars": ["item.flag_0725"], "score_add": 10, "score_digit_position": 2,
      "slot_scan": {"record_filter": [0x1D], "display_y_set": 0x68}, "sfx_id": 6, "sfx_resource": "audio.sfx_6",
      "animation_slot": _anim(0x3C, 0x91, 0xF5),
      "notes": "Room 0x1D cow/coin; $0725==0; F84C(946,128,30,10); $8C30; $0725=1; D3F4(1,2)=+10; slot scan rec $1D Y=$68; $BF=$3C,$C0=X,$C3/$C4=$F591,SFX 6."}),
    (20, "$93DD", "slot_scan_handler", "decoded",
     {"required_rooms": [13, 14], "hitbox_source": "ambient_position",
      "hitbox": _hb(F84C, 0, 0, 10, 25), "clear_display_slot": True,
      "score_add": 10, "score_digit_position": 2, "sfx_id": 6, "sfx_resource": "audio.sfx_6",
      "slot_scan": {"record_filter": [0x33, 0x34], "display_y_set": 0x00},
      "execution": "descriptive",
      "notes": "Rooms 0x0D/0x0E cage; center = ambient position word $0581/$0582 + $0583, F84C(...,10x25); $8C30; $0585=1; D3F4(1,2)=+10; SFX 6; slot scan recs $33/$34; display record via $F8B5 (world_x, A3-0x10)."}),
    (21, "$921E", "slot_scan_handler", "decoded",
     {"required_room": None, "hitbox_source": "vars",
      "hitbox_vars": {"center_x_lo_var": "item.flag_06DC", "center_x_hi_var": "item.flag_06DD",
                      "center_y_var": "item.flag_06DE", "half_x": 20, "half_y": 20},
      "hitbox": _hb(F84C, 0, 0, 20, 20),
      "slot_scan": {"record_filter": [0x36], "display_y_set": 0x00},
      "execution": "descriptive",
      "notes": "Requires $06DB==room; F84C($06DC/$06DD,$06DE,20,20); slot scan rec $36; sets $C0=X,$0721=X,$C5/$C6,$C1=$059D,X,$BF=$FF,$C3/$C4=$9274; no score/SFX."}),
    (22, "$AAA3", "slot_scan_handler", "decoded",
     {"required_room": 1, "hitbox": _hb(F84C, 210, 176, 40, 40), "clear_display_slot": True,
      "song_request": 9, "set_vars": [_sv("item.flag_0745", 1)], "score_add": 10, "score_digit_position": 2,
      "slot_scan": {"record_filter": [0x2E], "display_y_set": 0x9F}, "anim_request": 0x11, "inc_anim_index": True,
      "notes": "Room 0x01 Pogie cage; F84C(210,176,40,40); $8C30; $F01C(9); $0745=1; D3F4(1,2)=+10; D0C8($11); INC $A9; slot scan rec $2E Y=$9F."}),
    (23, "$ABC6", "room_animation_effect", "decoded",
     {"required_room": 24, "hitbox": _hb(F84C, 1450, 80, 45, 40), "score_add": 10, "score_digit_position": 2,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6", "animation_slot": _anim(0x1F, 0x19, 0xAC),
      "notes": "Room 0x18 shamrock; F84C(1450,80,45,40); $C2=1 if world_x<1450 else 0; $C0=$0721,$BF=$1F,$C3/$C4=$AC19,D3F4(1,2)=+10,SFX 6."}),
    (24, "$9C49", "cymbals_handler", "decoded",
     {"required_room": 6, "guard_vars": [{"var": "item.flag_0731", "op": "eq", "value": 0}],
      "dispatch_sfx_chain": [0, 8], "set_vars": [_sv("item.flag_0731", 1)], "song_request": 0x0C,
      "score_add": 10, "score_digit_position": 2,
      "slot_scan": {"record_filter": [0x27], "display_y_set": 0x7F}, "anim_request": 0x11, "inc_anim_index": True,
      "execution": "descriptive",
      "notes": "Always SFX 0 then SFX 8; if room 0x06 and $0731==0: $0731=1,$F01C($0C),D3F4(1,2)=+10, slot scan rec $27 Y=$7F, D0C8($11), INC $A9."}),
    (25, "$9CF2", "hitbox_room_action", "decoded",
     {"required_room": 47, "hitbox": _hb(F84C, 1500, 72, 20, 32), "clear_display_slot": True,
      "set_vars": [_sv("mine.dynamite_state", 1)], "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x2F dynamite; F84C(1500,72,20,32); $8C30; $0732=1; D3F4(1,2)=+10."}),
    (26, "$AC8F", "room_animation_effect", "decoded",
     {"required_room": 43, "hitbox": _hb(F84C, 128, 128, 40, 50), "score_add": 10, "score_digit_position": 2,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6", "animation_slot": _anim(0x24, 0xCE, 0xAC),
      "notes": "Room 0x2B gold coins; F84C(128,128,40,50); $C0=$0721,$BF=$24,$C3/$C4=$ACCE,D3F4(1,2)=+10,SFX 6."}),
    (27, "$AF64", "room_animation_effect", "decoded",
     {"required_room": 31, "hitbox": _hb(F84C, 2884, 64, 80, 50), "score_add": 10, "score_digit_position": 2,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6", "animation_slot": _anim(0x1F, 0xAF, 0xA7),
      "notes": "Room 0x1F rum; F84C(2884,64,80,50); $C2=1,$C0=$0721,$BF=$1F,$C3/$C4=$A7AF,D3F4(1,2)=+10,SFX 6."}),
    (28, "$AD4F", "room_animation_effect", "decoded",
     {"required_room": 14, "hitbox": _hb(F84C, 1450, 80, 45, 40), "score_add": 10, "score_digit_position": 2,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6", "animation_slot": _anim(0x3F, 0xAD, 0xA7),
      "notes": "Unconditionally writes $BF=$3F,$C0=$0721,$C3/$C4=$A7AD,$C5/$C6; if room 0x0E F84C(1450,80,45,40): $C2=1 if world_x<1450 else 0,$C0=$0721,D3F4(1,2)=+10,SFX 6."}),
    (29, "$AFF2", "sliding_tile_effect", "decoded",
     {"required_room": 15, "hitbox": _hb(F84C, 1350, 144, 20, 20), "clear_display_slot": True,
      "deferred_tile_updates": [_tile(0xCF, 0x2A, 4), _tile(0xD4, 0x2B, 4), _tile(0xD0, 0x2C, 4), _tile(0xD1, 0x2D, 4)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x0F plank; F84C(1350,144,20,20); $8C30; D3F4(1,2)=+10; four $9754."}),
    (30, "$B064", "room_animation_effect", "decoded",
     {"required_room": 36, "hitbox": _hb(F84C, 787, 160, 80, 50), "score_add": 10, "score_digit_position": 2,
      "sfx_id": 6, "sfx_resource": "audio.sfx_6", "animation_slot": _anim(0x23, 0xB0, 0xA7),
      "notes": "Room 0x24 water bucket; F84C(787,160,80,50); $C2=1,$C0=$0721,$BF=$23,$C3/$C4=$A7B0,D3F4(1,2)=+10,SFX 6."}),
    (31, "$BACC", "hitbox_room_action", "decoded",
     {"required_room": 45, "hitbox": _hb(F84C, 1017, 160, 24, 10), "clear_display_slot": True,
      "set_vars": [_sv("elevator.room2d_lift_enabled", 1), _sv("elevator.room2e_lift_enabled", 1),
                   _sv("elevator.room2f_lift_enabled", 1), _sv("elevator.room2f_far_lift_enabled", 1)],
      "score_add": 10, "score_digit_position": 2,
      "notes": "Room 0x2D wrench; F84C(1017,160,24,10); $8C30; $0738-$073B=1; D3F4(1,2)=+10."}),
]


def build_handlers(t13_records: list[int]) -> list[dict]:
    by_index: dict[int, list[int]] = {}
    for r in range(64):
        h = t13_records[r * 10 + 6]
        by_index.setdefault(h, []).append(r)
    out = []
    for idx, cpu, kind, cls, extra in HANDLER_SPECS:
        d = {"id": f"itemhandler.{idx:02d}", "handler_index": idx, "handler_cpu": cpu,
             "classification": cls, "kind": kind,
             "item_records": by_index.get(idx, []),
             "execution": "full", "evidence": [EVID, f"bank0:{cpu}"]}
        d.update(extra)
        out.append(d)
    return out
