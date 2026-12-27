"""Build the Phase 8 vertical-slice Game IR, scenario, and standalone assets directory.

Deterministic: reads only ROM-extracted assets (phase-8/assets) and static metadata.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8_REL = "output/semantic-model-v2/phase-8"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
SRC_ASSET_DIR = REPO_ROOT / PHASE8_REL / "assets"


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def lit(n: int) -> dict:
    return {"lit": int(n)}


def V(name: str) -> dict:
    return {"var": name}


def cmp_(left, op, right, width=8, signed=False) -> dict:
    return {"kind": "compare", "left": left, "op": op, "right": right, "width": width, "signed": signed}


def all_(*conds) -> dict:
    return {"kind": "all", "conditions": list(conds)}


def any_(*conds) -> dict:
    return {"kind": "any", "conditions": list(conds)}


def IF(cond, then, els=None) -> dict:
    out = {"op": "if", "cond": cond, "then": then}
    if els is not None:
        out["else"] = els
    return out


def WHILE(cond, body) -> dict:
    return {"op": "while", "cond": cond, "body": body}


def SET(target, value) -> dict:
    return {"op": "set", "target": target, "value": value}


def ARITH(op, target, value, width=8) -> dict:
    return {"op": op, "target": target, "value": value, "width": width}


def SETL(target, n) -> dict:
    return SET(target, lit(n))


def ADD(target, value, width=8): return ARITH("add", target, value, width)
def SUB(target, value, width=8): return ARITH("sub", target, value, width)
def AND(target, value, width=8): return ARITH("and", target, value, width)
def XOR(target, value, width=8): return ARITH("xor", target, value, width)
def SHL(target, value, width=8): return ARITH("shl", target, value, width)
def SHR(target, value, width=8): return ARITH("shr", target, value, width)
def ASR(target, value, width=8): return ARITH("asr", target, value, width)
def CALL(proc) -> dict: return {"op": "call", "process": proc}
def EMIT(event, values=None) -> dict:
    d = {"op": "emit", "event": event}
    if values:
        d["values"] = values
    return d
def RET() -> dict: return {"op": "return"}
def BREAK() -> dict: return {"op": "break"}


def make_variables() -> list[dict]:
    EV = ["rom:6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"]
    def var(vid, typ, init, desc, ram=None, ram_hi=None, mapping=None, ephem=False, ev=None):
        d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": ev or ["disasm:bank0:$8130-$8725", "validation:natural capture ref-explore-06"]}
        if ram: d["ram_address"] = ram
        if ram_hi: d["ram_address_high"] = ram_hi
        if mapping: d["ram_mapping"] = mapping
        if ephem: d["ephemeral"] = True
        return d
    return [
        var("frame", "u8", 1, "NMI frame counter incremented once per tick before gameplay ($48).", "$0048"),
        var("input_raw", "u8", 0, "Controller port-1 bit pattern sampled before the tick ($0D).", "$000D"),
        var("input.left", "u8", 0, "Decoded Left held flag this tick ($B6).", "$00B6"),
        var("input.right", "u8", 0, "Decoded Right held flag this tick ($B7).", "$00B7"),
        var("input.a", "u8", 0, "Decoded A held flag this tick ($B8).", "$00B8"),
        var("input.a_press", "u8", 0, "A pressed while idle ($B9); computed but not consumed by the slice path.", "$00B9"),
        var("input.a_prev", "u8", 0, "Previous-frame A flag ($B0).", "$00B0"),
        var("dir.request", "u8", 0, "Requested horizontal direction as signed byte: 0 none, 1 right, 0xFF left ($D0).", "$00D0"),
        var("dir.active", "u8", 0, "Active horizontal direction used for acceleration ($D1).", "$00D1"),
        var("accel", "u8", 0, "Horizontal acceleration index 0..0x30, 0xFF restart sentinel ($CF).", "$00CF"),
        var("player.frac_x", "u8", 0, "Horizontal fractional accumulator in 1/256 pixel ($D2).", "$00D2"),
        var("player.world_x", "u16", 0x00A0, "Player horizontal world position / camera-follow anchor ($9C low, $9D high).", "$009C", "$009D"),
        var("player.world_x_prev", "u16", 0x00A0, "Previous-frame player world X ($9E low, $9F high).", "$009E", "$009F"),
        var("player.screen_x", "u8", 0x80, "Player screen X pixel ($A2).", "$00A2"),
        var("player.screen_y", "u8", 0xB0, "Player screen Y pixel ($A3).", "$00A3"),
        var("player.screen_x_prev", "u8", 0x80, "Previous screen X scratch ($A4).", "$00A4"),
        var("player.screen_y_prev", "u8", 0xB0, "Previous screen Y ($A0).", "$00A0"),
        var("player.anim_state", "u8", 0, "Player animation/action state ($A5).", "$00A5", ev=["disasm:fixed:$D0C8-$D12E", "fixed:$D151"]),
        var("player.anim_desired", "u8", 0, "Last requested animation/action state ($A6).", "$00A6", ev=["disasm:fixed:$D0C8-$D12E"]),
        var("player.anim_index", "u8", 0, "Current index into the animation state script ($A9).", "$00A9", ev=["disasm:fixed:$D12E", "fixed:$D151"]),
        var("player.anim_tile", "u8", 0, "Metasprite frame selector selected by animation byte & 0x3F ($A1).", "$00A1", ev=["disasm:fixed:$D12E", "fixed:$E383"]),
        var("player.anim_flip", "u8", 0, "Render horizontal-flip semantic flag: bit6 of animation byte shifted left 1 (0 or 0x80). Original scratch $BA is consumed/cleared by the renderer.", None, None, "no direct RAM mapping; original $00BA is render scratch and ends at 0 after D02C ASL $BA", ev=["disasm:fixed:$D12E", "disasm:fixed:$D02C"]),
        var("player.mode", "u8", 0, "Gameplay mode ($AA); 0 is normal. Non-zero mode paths are outside the slice.", "$00AA"),
        var("player.submode", "u8", 0, "Movement sub-mode ($AE); 0 is normal walking/jumping.", "$00AE"),
        var("player.vel_y", "u8", 0x0F, "Vertical velocity accumulator ($AB): signed byte, displacement = vel_y >> 2 (arithmetic).", "$00AB", ev=["disasm:bank0:$82E7-$8338", "bank0:$8598"]),
        var("player.grounded", "u8", 1, "Grounded flag ($AC): 1 when standing on solid tile.", "$00AC", ev=["disasm:bank0:$8338-$835C"]),
        var("player.air_frames", "u8", 0, "Air-time counter ($AD).", "$00AD", ev=["disasm:bank0:$82F3-$8335"]),
        var("player.lock", "u8", 0, "Exit-trigger rearm/lock scratch ($AF); 0 in the slice.", "$00AF"),
        var("player.b5", "u8", 0, "Animation/HUD scratch ($B5); 0 in the slice.", "$00B5"),
        var("scroll.pending", "u8", 0, "Pending fine scroll delta in pixels, signed byte ($5B).", "$005B", ev=["disasm:bank0:$8726-$874E", "fixed:$C9C4"]),
        var("scroll.ring_col", "u8", 0x20, "Nametable ring column ($4F).", "$004F", ev=["disasm:fixed:$C9C4-$CB59"]),
        var("scroll.map_col", "u8", 9, "Room map column at ring position ($4E).", "$004E", ev=["disasm:fixed:$C9C4-$CB59"]),
        var("scroll.fine", "u8", 0, "Fine scroll countdown/position byte ($11).", "$0011", ev=["disasm:fixed:$C9C4-$CB59"]),
        var("scroll.boundary", "u8", 0, "Scroll boundary clamp status ($03B4): 0 none, 1 right, 2 left.", "$03B4", ev=["disasm:fixed:$C9C4"]),
        var("scroll.left_x", "u8", 0x20, "Left edge of the visible playfield in world X, low byte ($03BB).", "$03BB", ev=["disasm:bank0:$865F-$8694"]),
        var("scroll.left_x_hi", "u8", 0, "Left edge world X, high byte ($03BC); 0 for room 0.", "$03BC", ev=["disasm:bank0:$865F-$8694"]),
        var("room.width_blocks", "u8", 15, "Room width in 4-tile map blocks ($4B); room 0 = 15.", "$004B", ev=["bank1:room0 header"]),
        var("script.flag_word", "u8", 0xFF, "Room-script object presence bitfield word 0 ($0774): bit0 handler 2 object (X $50), bit1 handler 3 object (X $164).", "$0774", ev=["disasm:bank0:$882D-$8887", "disasm:bank1:$9167/$917A"]),
        var("pickup.pending", "u8", 0, "Pending grounded-state change flag set by scripted object overlap ($03D3).", "$03D3", ev=["disasm:bank1:$93C2-$93C4", "fixed:$D0FA-$D119"]),
        var("fall.counter", "u8", 0, "Long-fall counter ($03CC); remains 0 in the slice.", "$03CC", ev=["disasm:bank0:$831E-$8335"]),
        var("score", "u16", 0, "Semantic decimal score 0..9999; original stores four BCD-like digit tile bytes $D4+digit at $03E2-$03E5 via $D3F4.", None, None, "original $03E2-$03E5 tiles = 0xD4 + decimal digit (most significant first); $03DF-$03E1 VRAM command header A7 65 04", ev=["disasm:fixed:$D3F4-$D412", "validation:score tile bytes in ref-explore-06"]),
        var("last_sfx_id", "u8", 0, "Last requested SFX id written by $F98D ($03D5).", "$03D5", ev=["disasm:fixed:$F98D-$F9AD"]),
        var("meter.value", "u8", 0, "Meter/energy target value ($F3).", "$00F3", ev=["disasm:fixed:$F328-$F373"]),
        var("meter.display", "u8", 0, "Meter display value stepping toward value ($F4).", "$00F4", ev=["disasm:fixed:$F374-$F3AB"]),
        var("meter.timer", "u8", 0, "Meter hold timer ($F5) set by $F328 and decremented by $F374.", "$00F5", ev=["disasm:fixed:$F328-$F3AB"]),
        var("lives", "u8", 2, "Player lives count used for HUD life icons ($0582), initialized to 2 by $8001.", "$0582", ev=["disasm:bank0:$80C2-$80C4", "fixed:$8001 lives setup"]),
        # scratch/ephemeral vars
        var("tmp.a", "u8", 0, "Ephemeral behavior scratch.", ephem=True),
        var("tmp.b", "u8", 0, "Ephemeral behavior scratch.", ephem=True),
        var("tmp.c", "u8", 0, "Ephemeral behavior scratch.", ephem=True),
        var("tmp.byte", "u8", 0, "Animation script byte scratch.", ephem=True),
        var("tmp.arg_state", "u8", 0, "Requested animation state argument variable (D0C8/D0DA convention).", ephem=True),
        var("tmp.solid", "u8", 0, "Collision query result scratch.", ephem=True),
        var("tmp.solid2", "u8", 0, "Second collision query result scratch.", ephem=True),
        var("tmp.dir", "u8", 0, "Computed movement direction (0 none, 1 left, 2 right).", ephem=True),
        var("tmp.step", "u8", 0, "Integer pixel step.", ephem=True),
        var("tmp.speed", "u8", 0, "Looked-up fractional speed.", ephem=True),
        var("tmp.cond", "u8", 0, "Boolean scratch.", ephem=True),
        var("tmp.w", "u16", 0, "16-bit arithmetic scratch.", ephem=True),
        var("tmp.d", "u16", 0, "16-bit arithmetic scratch.", ephem=True),
    ]


def build_behaviors() -> dict:
    procs = {}

    procs["set_animation_state"] = {
        "description": "D0DA state assignment: optional grounded pickup interception then animation script start; runs nested animation_step.",
        "args": ["tmp.arg_state"],
        "evidence": ["disasm:fixed:$D0DA-$D12B", "disasm:fixed:$D0FA-$D119"],
        "steps": [
            IF(cmp_(V("player.mode"), "ne", lit(0), 8), [
                EMIT("unresolved_behavior", {"code": lit(1)}),  # AA!=0 path
                RET(),
            ]),
            IF(cmp_(V("player.grounded"), "ne", lit(0), 8), [
                IF(cmp_(V("pickup.pending"), "ne", lit(0), 8), [
                    IF(cmp_(V("fall.counter"), "eq", lit(0), 8), [
                        SETL("dir.request", 0), SETL("accel", 0), SETL("pickup.pending", 0),
                        SETL("input.left", 0), SETL("input.right", 0), SETL("tmp.arg_state", 0x1C),
                    ]),
                ]),
            ]),
            SET("player.anim_state", V("tmp.arg_state")),
            SET("player.anim_desired", V("tmp.arg_state")),
            SETL("player.anim_index", 0),
            CALL("animation_step"),
        ],
    }
    procs["animation_step"] = {"description": "D12E animation byte reader/stepper with D12E/D0DA recursive transition semantics.", "evidence": ["disasm:fixed:$D12E-$D150", "disasm:fixed:$D0DA-$D12E"], "steps": []}
    # Fix the animation-step condition: use frame & 3 == 0 directly via temporary.
    procs["animation_step"]["steps"] = [
        WHILE({"kind": "truthy", "value": lit(1), "width": 8}, [
            {"op": "anim_script_byte", "animation": "animations.player", "state": "player.anim_state", "index": "player.anim_index", "result": "tmp.byte"},
            IF(cmp_(V("tmp.byte"), "ge", lit(0x80), 8), [
                SET("tmp.arg_state", V("tmp.byte")),
                SUB("tmp.arg_state", lit(0x80), 8),
                CALL("set_animation_state"),
            ], [
                SET("tmp.a", V("tmp.byte")),
                AND("tmp.a", lit(0x40), 8),
                SHL("tmp.a", lit(1), 8),
                SET("player.anim_flip", V("tmp.a")),
                SET("player.anim_tile", V("tmp.byte")),
                AND("player.anim_tile", lit(0x3F), 8),
                SET("tmp.b", V("frame")),
                AND("tmp.b", lit(3), 8),
                IF(cmp_(V("tmp.b"), "eq", lit(0), 8), [
                    ADD("player.anim_index", lit(1), 8),
                ]),
                BREAK(),
            ]),
        ]),
    ]
    procs["request_animation_state"] = {
        "description": "D0C8 requested animation/action state change with early-equality return and slice mode guard.",
        "args": ["tmp.arg_state"],
        "evidence": ["disasm:fixed:$D0C8-$D119"],
        "steps": [
            IF(cmp_(V("tmp.arg_state"), "eq", V("player.anim_desired"), 8), [RET()]),
            IF(cmp_(V("player.mode"), "ne", lit(0), 8), [
                IF(any_(cmp_(V("tmp.arg_state"), "eq", lit(0), 8), cmp_(V("tmp.arg_state"), "eq", lit(0x0A), 8)), [RET()]),
                EMIT("unresolved_behavior", {"code": lit(2)}),
                RET(),
            ]),
            CALL("set_animation_state"),
        ],
    }
    procs["scroll_follow"] = {
        "description": "C9C4 scroll streamer: apply pending fine scroll delta to the ring/map/fine scroll state with left/right clamps. Nametable column rendering side effects and map-cursor $52 bookkeeping are handled by the renderer, not gameplay state.",
        "evidence": ["disasm:fixed:$C9C4-$CB59"],
        "steps": [
            {"op": "scroll_stream", "pending": "scroll.pending", "ring_col": "scroll.ring_col", "map_col": "scroll.map_col", "fine": "scroll.fine", "width_blocks": "room.width_blocks", "boundary": "scroll.boundary", "left_limit_map_col": 8, "column_fine_mask": 7, "left_boundary_fine_mask": 31, "notes": "Render-column side effects (C88D/$54-$59/$52) omitted; they do not affect player state."},
        ],
    }
    procs["fine_scroll_correction"] = {
        "description": "8726: convert screen X error from centre (0x80) into signed pending scroll delta and fold it into screen X. Called at 837F.",
        "evidence": ["disasm:bank0:$8726-$874E"],
        "steps": [
            IF(cmp_(V("player.screen_x"), "eq", lit(0x80), 8), [
                SETL("scroll.pending", 0),
            ], [
                IF(cmp_(V("player.screen_x"), "lt", lit(0x80), 8), [
                    IF(cmp_(V("player.screen_x"), "eq", lit(0x7F), 8), [SETL("scroll.pending", 0xFF)], [SETL("scroll.pending", 0xFE)]),
                ], [
                    IF(cmp_(V("player.screen_x"), "eq", lit(0x81), 8), [SETL("scroll.pending", 0x01)], [SETL("scroll.pending", 0x02)]),
                ]),
            ]),
            SUB("player.screen_x", V("scroll.pending"), 8),
        ],
    }
    procs["horizontal_move"] = {
        "description": "8695 horizontal acceleration, fractional speed table integration, and 16-bit world X update from direction/accel state.",
        "evidence": ["disasm:bank0:$8695-$8725", "bank0:$86F5 speed table"],
        "steps": [
            SET("player.world_x_prev", V("player.world_x")),
            IF(any_(cmp_(V("dir.request"), "eq", lit(0), 8), cmp_(V("dir.request"), "ne", V("dir.active"), 8)), [
                SHR("accel", lit(1), 8),
            ], [
                IF(cmp_(V("accel"), "ne", lit(0x30), 8), [ADD("accel", lit(1), 8)]),
            ]),
            IF(cmp_(V("accel"), "eq", lit(0), 8), [SETL("tmp.step", 0)], [
                IF(cmp_(V("accel"), "eq", lit(0x30), 8), [SETL("tmp.step", 2)], [SETL("tmp.step", 1)]),
            ]),
            {"op": "table_lookup", "table": "table.move_speed", "index": V("accel"), "result": "tmp.speed", "width": 8},
            SET("tmp.a", V("dir.active")),
            AND("tmp.a", lit(0x80), 8),
            IF(cmp_(V("tmp.a"), "eq", lit(0), 8), [
                # D1 >= 0 signed: add
                SET("tmp.w", V("player.frac_x")),
                ADD("tmp.w", V("tmp.speed"), 16),
                SET("player.frac_x", V("tmp.w")),
                SHR("tmp.w", lit(8), 16),
                SET("tmp.a", V("tmp.w")),
                SET("tmp.b", V("tmp.step")),
                ADD("tmp.b", V("tmp.a"), 8),
                SET("tmp.w", V("player.world_x")),
                ADD("tmp.w", V("tmp.b"), 16),
                SET("player.world_x", V("tmp.w")),
            ], [
                # D1 < 0 signed: subtract fraction and borrow
                SET("tmp.w", V("player.frac_x")),
                ADD("tmp.w", lit(0x100), 16),
                SUB("tmp.w", V("tmp.speed"), 16),
                SET("player.frac_x", V("tmp.w")),
                IF(cmp_(V("tmp.w"), "lt", lit(0x100), 16), [SETL("tmp.a", 1)], [SETL("tmp.a", 0)]),
                SET("tmp.b", V("tmp.step")),
                ADD("tmp.b", V("tmp.a"), 8),
                SET("tmp.w", V("player.world_x")),
                SUB("tmp.w", V("tmp.b"), 16),
                SET("player.world_x", V("tmp.w")),
            ]),
        ],
    }
    procs["sync_screen"] = {
        "description": "8624/$865F: compute scroll offset ($03BB/$03BC) from $4E/$4F/$11, derive screen X from world_x - left_edge, and apply the $864E out-of-bounds revert.",
        "evidence": ["disasm:bank0:$8624-$8694", "disasm:bank0:$864E-$865E"],
        "steps": [
            SET("player.screen_x_prev", V("player.screen_x")),
            SET("tmp.a", V("scroll.map_col")),
            SUB("tmp.a", lit(8), 8),
            SHL("tmp.a", lit(2), 8),
            SET("tmp.b", V("scroll.ring_col")),
            AND("tmp.b", lit(3), 8),
            ADD("tmp.a", V("tmp.b"), 8),
            SHL("tmp.a", lit(3), 8),
            SET("tmp.b", V("scroll.fine")),
            AND("tmp.b", lit(7), 8),
            ADD("tmp.a", V("tmp.b"), 8),
            SET("scroll.left_x", V("tmp.a")),
            SETL("scroll.left_x_hi", 0),
            SET("tmp.w", V("player.world_x")),
            SUB("tmp.w", V("scroll.left_x"), 16),
            SET("player.screen_x", V("tmp.w")),
            IF(any_(cmp_(V("player.screen_x"), "lt", lit(0x10), 8), cmp_(V("player.screen_x"), "ge", lit(0xF5), 8)), [
                SET("player.world_x", V("player.world_x_prev")),
                SET("player.screen_x_prev", V("player.screen_x")),
                SET("player.screen_y_prev", V("player.screen_y")),
            ]),
        ],
    }
    procs["apply_vertical"] = {
        "description": "82F3/$8335 vertical displacement (vel_y signed >> 2, halved while state<3 and air_frames<8) and air-time counter update.",
        "evidence": ["disasm:bank0:$82F3-$8335"],
        "steps": [
            IF(cmp_(V("player.vel_y"), "lt", lit(0x80), 8), [
                SET("tmp.a", V("player.vel_y")),
                SHR("tmp.a", lit(2), 8),
                IF(cmp_(V("player.anim_state"), "lt", lit(3), 8), [
                    IF(cmp_(V("player.air_frames"), "lt", lit(8), 8), [SHR("tmp.a", lit(1), 8)]),
                ]),
            ], [
                SET("tmp.a", V("player.vel_y")),
                ASR("tmp.a", lit(2), 8),
            ]),
            ADD("player.screen_y", V("tmp.a"), 8),
            IF(cmp_(V("player.submode"), "ne", lit(0), 8), [
                SETL("player.air_frames", 1),
            ], [
                IF(cmp_(V("player.air_frames"), "lt", lit(0x3F), 8), [
                    ADD("player.air_frames", lit(1), 8),
                ], [
                    ADD("fall.counter", lit(1), 8),
                    IF(cmp_(V("fall.counter"), "lt", lit(0x48), 8), [
                        SET("player.air_frames", V("fall.counter")),
                    ], [
                        SETL("fall.counter", 0x46),
                        SETL("player.air_frames", 0x46),
                    ]),
                ]),
            ]),
        ],
    }
    procs["land"] = {
        "description": "8338 landing: snap up 1px if solid just below feet, set grounded/air_frames, and fire the long-fall landing state D0C8(0x15) when applicable.",
        "evidence": ["disasm:bank0:$8338-$835C"],
        "steps": [
            SET("tmp.a", V("player.screen_x")), SUB("tmp.a", lit(4), 8),
            SET("tmp.b", V("player.screen_y")), SUB("tmp.b", lit(1), 8),
            {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid"},
            IF(cmp_(V("tmp.solid"), "ne", lit(0), 8), [SETL("tmp.cond", 1)], [
                SET("tmp.a", V("player.screen_x")), ADD("tmp.a", lit(4), 8),
                SET("tmp.b", V("player.screen_y")), SUB("tmp.b", lit(1), 8),
                {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid2"},
                IF(cmp_(V("tmp.solid2"), "ne", lit(0), 8), [SETL("tmp.cond", 1)], [SETL("tmp.cond", 0)]),
            ]),
            IF(cmp_(V("tmp.cond"), "ne", lit(0), 8), [SUB("player.screen_y", lit(1), 8)]),
            SETL("player.grounded", 1),
            SETL("player.air_frames", 0),
            IF(all_(cmp_(V("fall.counter"), "ne", lit(0), 8), cmp_(V("player.anim_state"), "lt", lit(0x15), 8), cmp_(V("player.mode"), "eq", lit(0), 8)), [
                SETL("tmp.arg_state", 0x15),
                CALL("request_animation_state"),
                SETL("input.left", 0), SETL("input.right", 0),
            ]),
        ],
    }
    procs["player_update"] = {
        "description": "8130 normal-mode gameplay update for room 0: pickup hooks, animation step, input decode, jump, horizontal motion/collision, vertical integration/landing, fine-scroll correction.",
        "evidence": ["disasm:bank0:$8130-$8725", "disasm:bank0:$81F5-$837F", "disasm:bank0:$8598-$85D2"],
        "steps": [
            IF(cmp_(V("player.mode"), "ne", lit(0), 8), [EMIT("unresolved_behavior", {"code": lit(3)}), RET()]),
            IF(cmp_(V("player.anim_state"), "eq", lit(0x1C), 8), [
                SET("tmp.a", V("frame")), AND("tmp.a", lit(7), 8),
                IF(cmp_(V("tmp.a"), "eq", lit(0), 8), [
                    {"op": "play_sfx", "id": lit(9), "target": "last_sfx_id", "resource": "audio.sfx_9"},
                ]),
                IF(cmp_(V("player.anim_index"), "eq", lit(1), 8), [
                    {"op": "score_add", "target": "score", "amount": lit(2), "digits": 4},
                    {"op": "meter_add", "amount": lit(0xF1), "width": 8, "signed": True, "value": "meter.value", "display": "meter.display", "timer": "meter.timer", "mode": "player.mode", "clear_vars": ["dir.request", "accel", "input.left", "input.right"], "sound_id": 19},
                ]),
            ]),
            CALL("animation_step"),
            # Decide whether the input/movement block is entered (8224-823C)
            SETL("tmp.cond", 0),
            IF(cmp_(V("player.anim_state"), "lt", lit(0x10), 8), [
                IF(cmp_(V("player.anim_state"), "lt", lit(3), 8), [
                    IF(any_(cmp_(V("player.submode"), "eq", lit(2), 8), cmp_(V("player.grounded"), "ne", lit(0), 8)), [SETL("tmp.cond", 1)]),
                ], [
                    IF(cmp_(V("player.anim_index"), "eq", lit(0), 8), [
                        IF(any_(cmp_(V("player.submode"), "eq", lit(2), 8), cmp_(V("player.grounded"), "ne", lit(0), 8)), [SETL("tmp.cond", 1)]),
                    ]),
                ]),
            ]),
            IF(cmp_(V("tmp.cond"), "ne", lit(0), 8), [
                # 85D2 input decode
                SET("input.a_prev", V("input.a")),
                SETL("input.left", 0), SETL("input.right", 0), SETL("input.a", 0), SETL("input.a_press", 0),
                IF(cmp_(V("player.mode"), "eq", lit(0), 8), [
                    IF(cmp_(V("player.anim_state"), "eq", lit(0), 8), [
                        SET("tmp.a", V("input_raw")), AND("tmp.a", lit(0x80), 8),
                        IF(cmp_(V("tmp.a"), "ne", lit(0), 8), [SETL("input.a_press", 1)]),
                    ]),
                    SETL("dir.request", 0),
                    SET("tmp.a", V("input_raw")), AND("tmp.a", lit(0x02), 8),
                    IF(cmp_(V("tmp.a"), "ne", lit(0), 8), [
                        SETL("input.left", 1), SETL("dir.request", 0xFF),
                        IF(cmp_(V("dir.request"), "ne", V("dir.active"), 8), [SETL("dir.active", 0xFF), SETL("accel", 0xFF)]),
                    ], [
                        SET("tmp.a", V("input_raw")), AND("tmp.a", lit(0x01), 8),
                        IF(cmp_(V("tmp.a"), "ne", lit(0), 8), [
                            SETL("input.right", 1), SETL("dir.request", 1),
                            IF(cmp_(V("dir.request"), "ne", V("dir.active"), 8), [SETL("dir.active", 1), SETL("accel", 0xFF)]),
                        ]),
                    ]),
                    SET("tmp.a", V("input_raw")), AND("tmp.a", lit(0x80), 8),
                    IF(cmp_(V("tmp.a"), "ne", lit(0), 8), [SETL("input.a", 1)]),
                ]),
                # direction 0x32
                IF(cmp_(V("input.left"), "ne", lit(0), 8), [SETL("tmp.dir", 1)], [
                    IF(cmp_(V("input.right"), "ne", lit(0), 8), [SETL("tmp.dir", 2)], [SETL("tmp.dir", 0)]),
                ]),
                IF(cmp_(V("player.submode"), "ne", lit(0), 8), [
                    EMIT("unresolved_behavior", {"code": lit(4)}),
                    SETL("tmp.a", 0),
                ], [
                    IF(cmp_(V("input.a"), "ne", lit(0), 8), [
                        SETL("player.vel_y", 0xF0),
                        SETL("tmp.a", 3),
                    ], [SETL("tmp.a", 0)]),
                ]),
                ADD("tmp.a", V("tmp.dir"), 8),
                SET("tmp.arg_state", V("tmp.a")),
                CALL("request_animation_state"),
            ]),
            # 828C
            CALL("horizontal_move"),
            CALL("sync_screen"),
            IF(cmp_(V("player.world_x_prev"), "ne", V("player.world_x"), 16), [
                IF(cmp_(V("player.world_x_prev"), "gt", V("player.world_x"), 16), [
                    SET("tmp.a", V("player.screen_x")), SUB("tmp.a", lit(8), 8),
                ], [
                    SET("tmp.a", V("player.screen_x")), ADD("tmp.a", lit(8), 8),
                ]),
                SET("tmp.b", V("player.screen_y")), SUB("tmp.b", lit(12), 8),
                {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid"},
                IF(cmp_(V("tmp.solid"), "ne", lit(0), 8), [
                    SET("player.world_x", V("player.world_x_prev")),
                    SET("player.screen_x_prev", V("player.screen_x")),
                    SET("player.screen_y_prev", V("player.screen_y")),
                    CALL("sync_screen"),
                ]),
            ]),
            # 82A6
            SET("player.screen_y_prev", V("player.screen_y")),
            # 82E7
            ADD("player.vel_y", lit(1), 8),
            IF(cmp_(V("player.vel_y"), "lt", lit(0x80), 8), [
                IF(cmp_(V("player.submode"), "eq", lit(2), 8), [
                    IF(cmp_(V("player.vel_y"), "ge", lit(5), 8), [SETL("player.vel_y", 4)]),
                ], [
                    IF(cmp_(V("player.vel_y"), "ge", lit(0x10), 8), [SETL("player.vel_y", 0x0F)]),
                ]),
                SET("tmp.a", V("player.screen_x")), SUB("tmp.a", lit(4), 8),
                SET("tmp.b", V("player.screen_y")),
                {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid"},
                SET("tmp.a", V("player.screen_x")), ADD("tmp.a", lit(4), 8),
                {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid2"},
                IF(any_(cmp_(V("tmp.solid"), "ne", lit(0), 8), cmp_(V("tmp.solid2"), "ne", lit(0), 8)), [
                    CALL("land"),
                ], [
                    SETL("player.grounded", 0),
                    CALL("apply_vertical"),
                ]),
            ], [
                SETL("player.grounded", 0),
                SETL("tmp.cond", 0),
                IF(cmp_(V("player.screen_y"), "lt", lit(0x38), 8), [
                    SET("tmp.a", V("player.screen_x")), SUB("tmp.a", lit(4), 8),
                    SET("tmp.b", V("player.screen_y")), SUB("tmp.b", lit(26), 8),
                    {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid"},
                    IF(cmp_(V("tmp.solid"), "ne", lit(0), 8), [
                        SET("player.screen_y", V("player.screen_y_prev")), SETL("tmp.cond", 1),
                    ], [
                        SET("tmp.a", V("player.screen_x")), ADD("tmp.a", lit(4), 8),
                        {"op": "collision_pixel", "x": V("tmp.a"), "y": V("tmp.b"), "scroll_left": "scroll.left_x", "scroll_left_hi": "scroll.left_x_hi", "collision_map": "tilemap.room0", "result": "tmp.solid2"},
                        IF(cmp_(V("tmp.solid2"), "ne", lit(0), 8), [
                            SET("player.screen_y", V("player.screen_y_prev")), SETL("tmp.cond", 1),
                        ]),
                    ]),
                ]),
                IF(cmp_(V("tmp.cond"), "eq", lit(0), 8), [CALL("apply_vertical")]),
            ]),
            # 837F
            CALL("fine_scroll_correction"),
            IF(any_(cmp_(V("player.screen_y"), "ge", lit(0xBE), 8), cmp_(V("player.screen_y"), "lt", lit(0x1C), 8)), [
                EMIT("unresolved_behavior", {"code": lit(5)}),
            ]),
            SETL("player.lock", 0),
        ],
    }
    procs["meter_tick"] = {
        "description": "F374 meter hold-timer decrement and display step (called once per frame before gameplay and at the end of $F328).",
        "evidence": ["disasm:fixed:$F374-$F3AB"],
        "steps": [
            {"op": "meter_tick", "value": "meter.value", "display": "meter.display", "timer": "meter.timer", "mode": "player.mode", "hud_refresh_event": "hud.refresh", "sound_id": 19},
        ],
    }
    procs["animation_step"]["description"] = "D12E animation byte reader/stepper with D12E/D0DA recursive transition semantics."
    procs["animation_step"]["evidence"] = ["disasm:fixed:$D12E-$D150", "disasm:fixed:$D0DA-$D12E"]
    # room_scripts is generated by build_ir with scene entries
    return {"tick": [
        {"op": "sample_input", "target": "input_raw"},
        ADD("frame", lit(1), 8),
        CALL("meter_tick"),
        CALL("scroll_follow"),
        CALL("player_update"),
        CALL("room_scripts"),
    ], "procedures": procs}


def build_room_scripts_proc(room_scripts: list[dict]) -> dict:
    steps = []
    for idx, rs in enumerate(room_scripts):
        mask = rs["flag_mask"]
        y_a = rs["overlap_y_a"]
        y_ext = rs["overlap_y_extent"]
        lo_y = (y_a - y_ext) & 0xFF
        hi_y = (y_a + y_ext) & 0xFF
        x_center = rs["overlap_x_center"]
        x_ext = rs["overlap_x_extent"]
        lo_x = (x_center - x_ext) & 0xFFFF
        hi_x = (x_center + x_ext) & 0xFFFF
        body = [
            # flag test
            SET("tmp.a", V("script.flag_word")),
            AND("tmp.a", lit(mask), 8),
            IF(cmp_(V("tmp.a"), "ne", lit(0), 8), [
                # visibility: sx = world_x - scroll_left_u16
                SET("tmp.d", V("scroll.left_x_hi")), SHL("tmp.d", lit(8), 16),
                SET("tmp.w", lit(rs["world_x"])), SUB("tmp.w", V("scroll.left_x"), 16), SUB("tmp.w", V("tmp.d"), 16),
                SET("tmp.a", V("tmp.w")), SHR("tmp.a", lit(8), 16),
                SETL("tmp.cond", 0),
                IF(cmp_(V("tmp.a"), "eq", lit(0), 8), [
                    SETL("tmp.cond", 1),
                ], [
                    IF(cmp_(V("tmp.a"), "eq", lit(0xFF), 8), [
                        SET("tmp.b", V("tmp.w")),
                        IF(cmp_(V("tmp.b"), "ge", lit(0xF8), 8), [SETL("tmp.cond", 1)]),
                    ]),
                ]),
                IF(cmp_(V("tmp.cond"), "ne", lit(0), 8), [
                    # vertical overlap: lo_y < screen_y <= hi_y
                    IF(all_(cmp_(V("player.screen_y"), "gt", lit(lo_y), 8), cmp_(V("player.screen_y"), "le", lit(hi_y), 8)), [
                        # horizontal overlap: lo_x < world_x <= hi_x
                        IF(all_(cmp_(V("player.world_x"), "gt", lit(lo_x), 16), cmp_(V("player.world_x"), "le", lit(hi_x), 16)), [
                            XOR("script.flag_word", lit(mask), 8),
                            SETL(rs["trigger_pending_var"], 1),
                            EMIT("script_object.triggered", {"entry": lit(idx), "world_x": V("player.world_x"), "flag_word": V("script.flag_word")}),
                        ]),
                    ]),
                ]),
            ]),
        ]
        steps.extend(body)
    return {
        "description": "Room-0 per-frame script handlers ($8650/$865F/$8684 -> handlers $9365/$93CA). Expands the two T02 room-0 entries at parameter 0x0B: flag test, screen visibility, F84C overlap box, flag toggle, pending pickup flag.",
        "evidence": ["disasm:bank1:$8650-$86CD", "disasm:bank1:$9167-$919B", "disasm:bank1:$9365-$942E", "disasm:fixed:$F84C-$F882", "phase7:room_descriptor_inventory.json#t02_script_table"],
        "steps": steps,
    }


def build_ir(metadata: dict) -> dict:
    hdr = metadata["header"]
    scripts_meta = metadata["script_object_tables"]
    t02 = metadata["room_scripts_t02"]
    handler_map = {2: "handler_2", 3: "handler_3"}
    room_scripts = []
    for e in t02:
        hm = handler_map[e["handler_index"]]
        sm = scripts_meta[hm]
        bit = e["table_index"]
        room_scripts.append({
            "entry_index": bit,
            "handler_index": e["handler_index"],
            "handler_cpu": sm["handler_cpu"],
            "parameter": e["parameter"],
            "table_cpu": sm["table_cpu"],
            "table_entry_index": sm["entry_index"],
            "world_x": sm["world_x"],
            "object_y": sm["y"],
            "draw_y_offset": sm["draw_y_offset"],
            "overlap_y_a": sm["overlap"]["y_a"],
            "overlap_y_extent": sm["overlap"]["y_extent"],
            "overlap_x_center": sm["overlap"]["x_center"],
            "overlap_x_extent": sm["overlap"]["x_extent"],
            "flag_word_var": "script.flag_word",
            "flag_bit": bit,
            "flag_mask": 1 << bit,
            "tile_base": sm["tile_base"],
            "sprite_attr": sm["attr"],
            "pattern_table": 0,
            "trigger_pending_var": "pickup.pending",
            "evidence": sm["evidence"] + ["phase7:room_descriptor_inventory.json#t02_script_table"],
        })
    behaviors = build_behaviors()
    behaviors["procedures"]["room_scripts"] = build_room_scripts_proc(room_scripts)

    resources = {
        "files": [
            {"id": "chr.room0", "type": "chr_ram_image", "path": "assets/graphics/chr_room0.bin", "format": "nes_2bpp_chr_2_pattern_tables",
             "sha256": "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226", "byte_length": 8192,
             "evidence": ["phase7:chr_ram_reconstruction.room0_regression.bin", "tools/game_ir/extract_assets.py"]},
        ],
        "palettes": [
            {"id": "palette.room0_bg", "path": "assets/palettes/bg_room0.json", "format": "json_nes_color_indices", "role": "background", "evidence": ["bank1:$B983-$B9A9", "fixed:$BDD6-$BE6D"]},
            {"id": "palette.room0_sprites", "path": "assets/palettes/sprite_room0.json", "format": "json_nes_color_indices", "role": "sprites", "evidence": ["bank1:$B980-$B982", "fixed:$C19F/$C1D0"]},
            {"id": "presentation.nes_rgb_fceux", "path": "assets/palettes/nes_rgb_fceux.json", "format": "json_64x3_rgb", "role": "presentation_rgb", "evidence": ["tools/fceux/palettes/FCEUX.pal"]},
        ],
        "tilemaps": [
            {"id": "tilemap.room0", "kind": "background", "width_tiles": 60, "height_tiles": 24,
             "tiles_path": "assets/tilemaps/room0_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
             "attributes_path": "assets/tilemaps/room0_attributes.bin", "attributes_format": "u8_attribute_bytes",
             "collision_path": "assets/tilemaps/room0_collision.bin", "collision_format": "u8_solid_flags_row_major",
             "tileset_ref": "chr.room0", "pattern_table": 1, "palette_ref": "palette.room0_bg",
             "evidence": ["phase7:room_descriptor_inventory.json#room_maps[room_id=0]", "bank2:$8001", "bank5:$8001 descriptors"],
             "notes": "Room-0 60x24 background tilemap; collision tilemap decoded from the same descriptors + bank1 aux table $B9AA per $DF48."},
            {"id": "tilemap.hud", "kind": "hud", "width_tiles": 32, "height_tiles": 4,
             "tiles_path": "assets/tilemaps/hud_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
             "attributes_path": "assets/tilemaps/hud_attributes.bin", "attributes_format": "u8_attribute_bytes",
             "tileset_ref": "chr.room0", "pattern_table": 1, "palette_ref": "palette.room0_bg",
             "evidence": ["fixed:$D24F-$D2AE HUD tile data", "fixed:$D2D3-$D2DA HUD attributes", "fixed:$C6AC row marker"],
             "notes": "4 HUD rows (24..27) at y=192..223; score digit cells row 3 cols 5..8 are overlaid from semantic score at runtime."},
        ],
        "sprite_tables": [
            {"id": "sprites.player_metasprites", "path": "assets/sprites/player_metasprites.json", "format": "expanded_metasprite_parts", "evidence": ["fixed:$E383 table", "fixed:$D522-$D63A engine"]},
        ],
        "animations": [
            {"id": "animations.player", "path": "assets/sprites/animations.json", "format": "animation_state_scripts", "step_interval": 4, "evidence": ["fixed:$D151-$D18F", "fixed:$D191-$D24x", "fixed:$D12E-$D150"]},
        ],
        "tables": [
            {"id": "table.move_speed", "path": "assets/metadata/move_speed_table.json", "format": "json_object_with_values_array", "element_type": "u8", "length": 49, "evidence": ["bank0:$86F5-$8725"]},
        ],
        "decor": [
            {"id": "decor.room0", "path": "assets/metadata/room0_decor.json", "format": "json_decor_sprites", "evidence": ["phase7:t13_object_graphics.records[9]", "bank3:$8613", "validation:OAM $84-$90"]},
        ],
        "audio": [
            {"id": "audio.sfx_9", "kind": "sfx", "path": "assets/audio/sfx_9.json", "format": "json_sfx_descriptor", "evidence": ["fixed:$F98D/$F9AE", "bank8:$9C32", "fixed:$FF12"]},
            {"id": "audio.music_song_11", "kind": "music", "path": "assets/audio/music_song_11.json", "format": "json_music_descriptor", "evidence": ["bank0:$899A[0]=$0B", "fixed:$EFF0"]},
        ],
    }

    scene = {
        "id": "room_0",
        "name": "Dizzy's house (starting room)",
        "width_tiles": 60,
        "height_tiles": 24,
        "background_tilemap_ref": "tilemap.room0",
        "collision_map_ref": "tilemap.room0",
        "camera": {
            "mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192,
            "follow_center_x": 128, "initial_left_x": 32, "max_left_x": 224,
            "bounds_note": "initial left edge 32 = world_x(160) - screen_x(128); right limit = 480-256 = 224; left clamp at 0 implemented by scroll_stream.",
        },
        "room_scripts": room_scripts,
        "out_of_scope": [
            "room exits and special rooms",
            "room-transfer/transition logic",
            "T13 and other decorative animated sprites beyond the static key decoration",
        ],
    }

    rendering = {
        "layers": [
            {"id": "background", "kind": "background", "tilemap_ref": "tilemap.room0", "tileset_ref": "chr.room0", "pattern_table": 1, "palette_ref": "palette.room0_bg", "camera_follow": True, "attributes_path": "assets/tilemaps/room0_attributes.bin"},
            {"id": "hud", "kind": "hud", "tilemap_ref": "tilemap.hud", "tileset_ref": "chr.room0", "pattern_table": 1, "palette_ref": "palette.room0_bg", "camera_follow": False, "y": 192, "attributes_path": "assets/tilemaps/hud_attributes.bin"},
        ],
        "hud_overlays": [
            {"id": "hud.score_digits", "kind": "score_digits", "tilemap_ref": "tilemap.hud", "row": 3, "col": 5, "digits": 4, "tile_base": 212, "value_var": "score", "attribute_source": "hud_attribute_row_0"},
            {"id": "hud.lives_icons", "kind": "repeated_tile", "tilemap_ref": "tilemap.hud", "row": 3, "col": 23, "tile": 211, "count": 2, "value_var": "lives", "attribute_source": "hud_attribute_row_0"}
        ],
        "sprite_sources": [
            {"id": "sprite.player", "kind": "metasprite", "metasprite_table_ref": "sprites.player_metasprites", "frame_var": "player.anim_tile", "flip_var": "player.anim_flip", "x_var": "player.screen_x", "y_var": "player.screen_y", "pattern_table": 0, "palette_ref": "palette.room0_sprites",
             "idle_composite": {"threshold": 2, "frame_a": {"var": "frame", "shift": 3, "mask": 1}, "frame_b_base": 2, "frame_b_add_var": "player.b5", "y_b_bump": {"var": "frame", "shift": 3, "mask": 1}}},
            {"id": "sprite.script_object_0", "kind": "scripted_object_quad", "room_script_entry": 0, "tile_base": 207, "tile_layout": {"top_left": 0, "top_right": 1, "bottom_left": 2, "bottom_right": 3}, "pattern_table": 0, "palette_ref": "palette.room0_sprites", "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi", "flag_word_var": "script.flag_word", "flag_mask": 1, "attr": 1},
            {"id": "sprite.script_object_1", "kind": "scripted_object_quad", "room_script_entry": 1, "tile_base": 211, "tile_layout": {"top_left": 0, "top_right": 1, "bottom_left": 2, "bottom_right": 3}, "pattern_table": 0, "palette_ref": "palette.room0_sprites", "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi", "flag_word_var": "script.flag_word", "flag_mask": 2, "attr": 1},
            {"id": "sprite.decor_key", "kind": "static_quad", "world_x": 100, "screen_y": 40, "tiles": {"top_left": 231, "top_right": 232, "bottom_left": 233, "bottom_right": 234}, "attr": 0, "pattern_table": 0, "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"},
        ],
        "oam_comparison_note": "Semantic OAM records are emitted per sprite source (player, scripted objects, key decor). Original handler draws a scripted object before its overlap test, so the object remains visible on the trigger tick and disappears on the next tick. The original OAM also contains hidden HUD sprite groups, F2CD-generated HUD overlay sprites, and an unidentified animated decorative sprite; these are not reconstructed and are excluded from OAM equality (see unresolved).",
    }

    audio = {
        "initial_music_event": {"event": "music.start", "music_id": 11, "resource": "audio.music_song_11", "tick": 0},
        "sfx_events": [{"resource": "audio.sfx_9", "sfx_id": 9}],
        "waveform_status": "Sound/music events are reconstructed exactly. APU waveform synthesis is not reconstructed; the presentation audio adapter may emit a clearly-labelled approximate cue for SFX 9.",
    }

    unresolved = [
        {"id": "U01", "description": "player.mode ($AA) != 0 alternate gameplay state machine is not reconstructed; the slice never enters it.", "classification": "OUT_OF_SCOPE", "impact": "Mode stays 0 for all verified inputs; non-zero mode emits unresolved_behavior and returns."},
        {"id": "U02", "description": "player.submode ($AE) == 2 branch and its jump logic are not reconstructed; slice never enters it.", "classification": "OUT_OF_SCOPE", "impact": "Submode stays 0; non-zero emits unresolved_behavior."},
        {"id": "U03", "description": "$03C9 auto-movement and $03CB reversed-scroll branches are not modeled; both are zero throughout the slice.", "classification": "OUT_OF_SCOPE", "impact": "None for verified scenario."},
        {"id": "U04", "description": "Room exit scanning ($C713) and room transitions/special rooms are not reconstructed.", "classification": "OUT_OF_SCOPE", "impact": "Outside the slice; screen_y outside [0x1C,0xBE) emits unresolved_behavior."},
        {"id": "U05", "description": "APU waveform synthesis for SFX 9 and music song 11 is not reconstructed; only exact event timing/IDs are represented.", "classification": "ACCEPTED_LIMITATION", "impact": "Audio events verify exactly; presentation audio is silent or an explicitly labelled approximation."},
        {"id": "U06", "description": "F2CD/$F328 HUD sprite and nametable side effects (OAM $0208-$0247, VRAM streams $D2F5/$D2FD) are not reconstructed. Background HUD score digits are updated from semantic score.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Gameplay state and HUD score digits match; some original HUD sprite/NT overlay effects are omitted."},
        {"id": "U07", "description": "Per-frame raster palette writes in bank-8 playfield renderer (e.g., $811E/$DAB9 at checkpoint palettes) are not reproduced; renderer uses the static room/sprite palettes.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Colour-index palette resource matches frame-858 static palette; mid-frame raster colour changes are not reproduced."},
        {"id": "U08", "description": "An animated decorative OAM sprite at X=12,Y=109 with cycling tiles 0x4F-0x52 is unidentified and omitted.", "classification": "UNKNOWN", "impact": "Visual decoration only; not part of player/scripted-object/key-decor semantic OAM comparison."},
        {"id": "U09", "description": "Original player metasprite renderer scratch $BA shift and OAM clipping/carry edge behaviour are not modeled; semantic anim_flip and relative part offsets are used.", "classification": "ACCEPTED_LIMITATION", "impact": "Validated OAM blocks match at all scenario checkpoints where player is on-screen."},
        {"id": "U10", "description": "Scroll map-cursor $52/$53, VRAM queue pointer $03E7/$03E8 and nametable ring rendering state are not modeled; gameplay scroll state $4E/$4F/$11/$03BB/$03BC is modeled exactly.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Background is rendered directly from the static world tilemap + camera; semantic tile identity matches validated captures."},
        {"id": "U11", "description": "Room-0 script object handler 3 (world X $0164, Y $2E) is encoded for completeness but is unreachable by normal jump height in room 0.", "classification": "ACCEPTED_LIMITATION", "impact": "Never triggers in verified scenario; retained for architectural completeness."},
    ]

    return {
        "ir_version": "0.8.0",
        "kind": "game-ir",
        "project": {
            "title": "The Fantastic Adventures of Dizzy (NES) — Room 0 Vertical Slice",
            "source_rom": {"file_name": "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes", "sha256": ROM_SHA256, "mapper": 71, "prg_size_bytes": 262144, "chr_ram_size_bytes": 8192},
            "reconstruction": {"phase": 8, "slice_id": "room0_walk_jump_pickup", "name": "Room 0: walk left, jump, collect scripted wall object, land on table", "generator": "tools/game_ir/build_vertical_slice.py", "ir_status": "vertical_slice_verified"},
            "coordinate_system": {"unit": "pixel", "origin": "top-left", "x_axis": "right", "y_axis": "down", "playfield_size": [256, 192], "hud_height": 32, "display_size": [256, 224], "room_size_px": [480, 192]},
            "timing": {"fps": 60, "mode": "fixed_step_one_frame_per_tick", "tick_order_note": "One tick = one 60 Hz gameplay frame. Input for tick k is sampled before tick k; tick order mirrors the original main loop: sample input, advance frame counter + meter tick (NMI-equivalent), C9C4 scroll streamer, $8130 player update, $8650 room scripts."},
            "display": {"width": 256, "height": 224, "playfield_height": 192, "hud_top": 192, "tile_size": 8},
            "asset_base_dir": ".",
        },
        "input": {
            "actions": [
                {"id": "left", "buttons": ["left"], "semantics": "held"},
                {"id": "right", "buttons": ["right"], "semantics": "held"},
                {"id": "a", "buttons": ["a"], "semantics": "held"},
                {"id": "start", "buttons": ["start"], "semantics": "edge_press"},
            ],
            "action_bit_positions": {"right": 0, "left": 1, "down": 2, "up": 3, "start": 4, "select": 5, "b": 6, "a": 7},
            "sampling": "level_held_before_tick",
            "tick_order": "sample_input runs as the first tick instruction; action bits are latched for the whole tick.",
        },
        "state": {"variables": make_variables()},
        "resources": resources,
        "scenes": [scene],
        "behaviors": behaviors,
        "audio": audio,
        "rendering": rendering,
        "provenance": {
            "source_rom_sha256": ROM_SHA256,
            "evidence_index": "evidence/evidence_index.json",
            "reconstruction_method": "Static ROM disassembly + new semantic simulator calibrated 0-mismatch frame-by-frame against natural-input MesenCE reference capture; CHR-RAM from frozen Phase 7 static scenario; assets from tools/game_ir/extract_assets.py.",
            "capture_policy": "runtime_capture_bytes_not_used_as_reconstruction_input",
            "evidence": [
                "phase7:room_descriptor_inventory.json", "phase7:chr_ram_reconstruction.room0_regression.bin",
                "phase5:SEMANTIC_RECONSTRUCTION_REPORT.md", "phase4:SEMANTIC_RECONSTRUCTION_REPORT.md",
                "capture:reference/ (MesenCE natural-input validation only)", "tools/game_ir/extract_assets.py",
            ],
        },
        "unresolved": unresolved,
    }


def build_scenario() -> dict:
    return {
        "schema": "rom-inspector-phase8-scenario/1",
        "scenario_id": "room0_walk_jump_pickup",
        "description": "Deterministic 250-tick slice: from the statically derived room-0 initial state, hold Left, press A at tick 49 while moving left, collect the scripted wall object at tick 53, land on the table, complete the pickup animation (score +8, SFX 9 x8).",
        "initial_state": {
            "kind": "documented_original_room0_interactive_state",
            "tick_0_equivalence": "Original emulator endFrame 899 after natural boot input (Start 620-623, Start 820-823), immediately before Left begins at frame 900.",
            "runtime_source": "game_ir.json state.variables init values (statically derived; not copied from capture RAM).",
            "evidence": ["IR state.variables", "reference capture states.ndjson frame 899", "disasm:bank0:$8001 init + $C500 render completion"],
        },
        "ticks": 250,
        "input_script": {
            "timing": "tick indices 1..250; input listed for a tick is sampled before that tick's behavior execution",
            "windows": [
                {"start_tick": 1, "end_tick": 53, "actions": ["left"]},
                {"start_tick": 49, "end_tick": 53, "actions": ["a"]},
            ],
        },
        "expected_semantics": {
            "pickup_trigger_tick": 53,
            "landing_tick": 72,
            "pickup_animation_start_tick": 88,
            "score_events_ticks": [92, 93, 94, 95],
            "score_final": 8,
            "sfx_9_ticks": [95, 103, 111, 119, 127, 135, 143, 151],
            "final_anim_state_tick_250": 0,
            "final_score": 8,
            "final_flag_word": 254,
            "final_player_world_x": 32,
            "final_player_screen_x": 34,
            "final_player_screen_y": 144,
        },
        "comparison": {
            "reference_end_frame_mapping": "tick k <-> original emulator endFrame 899 + k",
            "checkpoints": [0, 1, 2, 49, 53, 72, 88, 92, 95, 120, 160, 202, 250],
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(REPO_ROOT / PHASE8_REL / "vertical_slice"))
    ap.add_argument("--copy-assets", action="store_true", default=True)
    args = ap.parse_args()
    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # standalone assets copy
    dst_assets = out / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(SRC_ASSET_DIR, dst_assets)
    meta = json.loads((SRC_ASSET_DIR / "metadata/room0_metadata.json").read_text(encoding="utf-8"))
    ir = build_ir(meta)
    jwrite(out / "game_ir.json", ir)
    jwrite(out / "scenario.json", build_scenario())
    # copy resource manifest with paths relative to vertical_slice
    shutil.copyfile(REPO_ROOT / PHASE8_REL / "resource_manifest.json", out / "resource_manifest.json")
    print("wrote", out / "game_ir.json", out / "scenario.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
