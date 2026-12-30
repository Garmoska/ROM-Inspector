"""Build the additive Game IR v0.19.0 (Phase 36-39).

Inputs (read-only):
  * output/semantic-model-v2/phase-32-35/game_ir.json (v0.18.0, immutable)
  * output/semantic-model-v2/phase-32-35/assets/** (byte-identical copy)
  * input ROM (minigame table extraction / evidence)

Writes additively under output/semantic-model-v2/phase-36-39/:
  * game_ir.json (v0.19.0)
  * assets/** (v0.18 copy + new minigame table)
  * schema/game-ir-0.19.schema.json
  * reconstructed/minigames.json
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import phase36_39_common as C  # noqa: E402

PKG = C.PKG


def jwrite(path: Path, obj: Any, *, sort_keys: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def make_var(vid: str, vtype: str, init: int, desc: str, evidence: list[str],
             ram: str | None = None, minigame_scratch: bool = False) -> dict[str, Any]:
    v: dict[str, Any] = {"id": vid, "type": vtype, "init": int(init), "description": desc,
                         "evidence": evidence}
    if ram is not None:
        v["ram_address"] = ram
    if minigame_scratch:
        v["minigame_scratch"] = True
    return v


def build_variables(rom: bytes) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    ev_core = ["fixed:$E11F-$E128", "fixed:$E129-$E141", "fixed:$E142-$E158",
               "bank9:$8001-$80E6", "bank10:$8001-$80D2", "bank11:$8001-$8119",
               "bank13:$8013-$80BA", "bank14:$8001-$8087"]
    out += [
        make_var("mg.active", "u8", 0, "Mini-game active flag (v0.19 engine state; 0=normal gameplay).", ev_core),
        make_var("mg.entry", "u8", 0, "Special-entry stub id that started the active mini-game ($7B-$7F).", ev_core),
        make_var("mg.bank", "u8", 0, "Active mini-game bank (9/10/11/13/14).", ev_core),
        make_var("mg.phase", "u8", 0, "Mini-game phase/state-machine phase (bank-specific).", ev_core),
        make_var("mg.result", "u8", 0, "Last mini-game result value returned in A to the special stub.", ev_core),
        make_var("mg.ticks", "u16", 0, "Ticks elapsed since mini-game start.", ev_core),
        make_var("mg.arg", "u8", 0, "Bank-11 entry argument A stored at $053F by stub 0x7C ($E2F6-$E31C).",
                 ["fixed:$E2F6-$E31C", "bank11:$8001"], ram="$053F", minigame_scratch=True),
        make_var("mg.res_9b", "u8", 0, "Mini-game resource counter $9B (bank9 damage accumulator initialized from meter<<1 at $8D33; bank10 health $C0; bank14 health meter<<1).",
                 ["bank9:$8D33-$8D3A", "bank10:$8001-$8013", "bank14:$805C-$805F"], ram="$009B", minigame_scratch=True),
    ]
    # RAM-mapped minigame scratch cells (addresses not otherwise mapped by v0.18).
    generic = [
        (0x000F, "mg.c0f", 0, "Mini-game scroll fine byte ($0F, used by $CDA4 streaming in banks 9/10/13/14)."),
        (0x002C, "mg.c2c", 0, "Mini-game scratch $2C (bank 10 ending offset)."),
        (0x0045, "mg.c45", 0, "Mini-game scratch $45 (bank 14 overlay/bonus flag)."),
        (0x0046, "mg.c46", 0, "Mini-game scratch $46 (bank 10 A-latch / bank 14 timer)."),
        (0x0049, "mg.c49", 0, "Mini-game scratch $49 (bank 10/11/14 flag)."),
        (0x004A, "mg.c4a", 0, "Mini-game scratch $4A (bank 10/11/13/14 constant)."),
        (0x004C, "mg.c4c", 0, "Mini-game scroll wrap limit $4C (bank 9/10/13/14)."),
        (0x0050, "mg.c50", 0, "Mini-game tilemap stream pointer low $50."),
        (0x0051, "mg.c51", 0, "Mini-game tilemap stream pointer high $51."),
        (0x0056, "mg.c56", 0, "Mini-game VRAM queue scratch $56."),
        (0x0057, "mg.c57", 0, "Mini-game VRAM queue scratch $57."),
        (0x0058, "mg.c58", 0, "Mini-game VRAM queue scratch $58."),
        (0x0059, "mg.c59", 0, "Mini-game VRAM queue scratch $59."),
        (0x005E, "mg.c5e", 0, "Mini-game descriptor aux pointer low $5E."),
        (0x005F, "mg.c5f", 0, "Mini-game descriptor aux pointer high $5F."),
        (0x03CA, "mg.c3ca", 0, "Mini-game scratch/argument gate $03CA (stub 0x7C)."),
        (0x03B8, "mg.c03b8", 0, "Column-draw counter $03B8 used by $CDA4 / special entry checks."),
    ]
    for addr, vid, init, desc in generic:
        out.append(make_var(vid, "u8", init, desc, [f"fixed:${addr:04X}", "minigame-scratch"],
                            ram=f"${addr:04X}", minigame_scratch=True))
    for addr in list(range(0x60, 0x88)) + [0x8A, 0x8B, 0x8C, 0x8D, 0x8F]:
        vid = f"mg.c{addr:02x}"
        out.append(make_var(vid, "u8", 0,
                            f"Mini-game zero-page scratch ${addr:04X} ($E11F clears $60-$8A on entry).",
                            ["fixed:$E11F-$E128", "minigame-scratch"],
                            ram=f"${addr:04X}", minigame_scratch=True))
    for addr in range(0x533, 0x547):
        if addr == 0x53F:
            continue
        vid = f"mg.s{addr:04X}"
        out.append(make_var(vid, "u8", 1 if addr == 0x53A else (2 if addr == 0x53B else 0),
                            f"Bank-11 mini-game scratch ${addr:04X}.",
                            ["bank11:$8001-$8119", "minigame-scratch"],
                            ram=f"${addr:04X}", minigame_scratch=True))
    return out


def minigame_definitions(rom: bytes) -> dict[str, Any]:
    motion = C.bank11_motion_table(rom)
    defs: dict[str, Any] = {}
    defs["9"] = {
        "bank": 9, "name": "bank9_side_scrolling_action", "special_entry": "0x7B",
        "entry_cpu": "$8001", "result_ignored": True,
        "prologue_ticks": 22,
        "classification": "core_rules_implemented_with_classified_residuals",
        "state_vars": ["mg.active", "mg.entry", "mg.bank", "mg.phase", "mg.result", "mg.ticks",
                       "mg.res_9b", "player.world_x", "player.screen_x", "player.screen_y",
                       "player.vel_y", "player.grounded", "player.air_frames", "player.anim_state",
                       "player.anim_desired", "player.anim_index", "player.mode", "scroll.map_col",
                       "scroll.ring_col", "scroll.fine", "scroll.pending", "mg.c65", "mg.c6f",
                       "mg.c87", "room.width_blocks", "mg.c4c", "mg.c50", "mg.c51", "mg.c5e", "mg.c5f"],
        "implemented_mechanics": [
            "entry initialization constants $4B/$4C/$50/$51/$5E/$5F/player position/$9B=meter<<1 ($8001-$80E6, $8D33-$8D3A)",
            "controller decode $8C2B-$8C64: bit0 right, bit1 left, bit7 A; input flags B6/B7/B8/B9",
            "horizontal movement $8C92-$8C65: world_x += right-left, screen_x = world_x low byte",
            "animation request / jump start $8A7D-$8AC4: desired=(A?3:0)+(left?1:right?2:0), vel_y=$F0 on jump",
            "vertical velocity integration $8AE2-$8B2A and $8BEA-$8BF0 (arithmetic shifts, air_frames, $0F clamp)",
            "hit timer $8420-$8445 ($65 countdown, $B5/$6F)",
            "goal outcome $8347-$835D: map_col==$96 and screen_x<$1E -> meter=$9B>>1; game over $83D6-$83DC",
        ],
        "unresolved_details": [
            "in-bank tilemap collision routine $8CE0 and hazard/object state machines $860C/$877B/$8710",
            "death/respawn block save-restore $83A0-$841A and mode $AA 0x80 sequence",
            "intro/title animation sequences $811C-$831A timing",
            "sprite drawing / CHR stream presentation ($8981/$8A56/$D521/$DA5A/$DA92)",
            "camera scroll stream $CDA4 updates of map_col/fine/ring columns",
        ],
        "result_values": {"0xFFFF_game_over_ignored": "A=$FF on lives=$FF; stub 0x7B ignores result",
                          "goal": "A=$9B>>1, stub 0x7B ignores result and commits room 0x22 (0x0416,0xB0)"},
        "evidence": ["bank9:$8001-$80E6", "bank9:$831D-$8D3A", "fixed:$E350-$E371"],
    }
    defs["10"] = {
        "bank": 10, "name": "bank10_scrolling_action", "special_entry": "0x7F",
        "entry_cpu": "$8001", "result_ignored": False,
        "prologue_ticks": 41,
        "classification": "core_rules_implemented_with_classified_residuals",
        "state_vars": ["mg.active", "mg.entry", "mg.bank", "mg.phase", "mg.result", "mg.ticks",
                       "mg.res_9b", "mg.arg", "player.screen_x", "player.screen_y",
                       "player.anim_state", "player.anim_desired", "player.life_count",
                       "scroll.map_col", "scroll.pending", "scroll.boundary", "mg.c60", "mg.c46",
                       "mg.c87", "mg.c2c", "mg.c0f", "mg.c4a", "mg.c4c", "mg.c50", "mg.c51",
                       "mg.c5e", "mg.c5f", "mg.c49", "mg.c61", "mg.c8b", "mg.c6f"],
        "implemented_mechanics": [
            "entry initialization constants $4A/$49/$4B/$4C/$50/$51/$5E/$5F/$8B/$9B=$C0/player position ($8001-$80D2)",
            "health drain $839B-$83AB: $48&$3F in {0,$14,$28} -> $9B--",
            "scroll speed ramp $83AE-$83BF: pending steps toward $60 every 16 frames",
            "input/anim requests $83E9-$847A: right/left map to D0C8(2)/(1), idle D0C8(0); map_col>=50 gates x<0xC0/x>=0x2C",
            "A-button acceleration $847C-$849D: pending>=0xC8 and frame&15==0 -> pending++, latch $46",
            "score tick $84F0/$85CA: pending in [2,$F7] and frame&3==0 -> +1 score",
            "death phase $822A-$8294: screen_y -> $8F, timer $B4 -> result 0 + life decrement",
            "ending phase $82AA-$8380: map_col==7 and screen_x>=$B4 -> timer $65, anim/scroll script, result 1",
        ],
        "unresolved_details": [
            "tile collision helpers $8E47/$8E54/$85CA when map_col<$32 (movement fall-through modeled without collision map)",
            "$CDA4 camera scroll streaming of map_col/fine",
            "intro sequence $80D2-$8186 and enemy/arena object scripts $8650-$8721",
            "sprite/CHR/palette presentation calls ($D521/$D7BF/$D8D8/$8598/$8E54/$8E5C)",
        ],
        "result_values": {"0": "death phase completion -> stub 0x7F room 0x1A (0x0474,0x50)",
                          "1": "ending timer completion -> stub 0x7F room 0x12 (0x0316,0x80)"},
        "evidence": ["bank10:$8001-$84FF", "bank10:$8A82-$8D4C", "fixed:$E1AE-$E1E6"],
    }
    defs["11"] = {
        "bank": 11, "name": "bank11_action_paddle", "special_entry": "0x7C",
        "entry_cpu": "$8001", "result_ignored": False,
        "prologue_ticks": 30,
        "classification": "core_rules_implemented_with_classified_residuals",
        "state_vars": ["mg.active", "mg.entry", "mg.bank", "mg.phase", "mg.result", "mg.ticks",
                       "mg.arg", "player.screen_x", "player.screen_y", "player.anim_desired",
                       "player.life_count", "mg.c60", "mg.c61", "mg.c62", "mg.c63", "mg.c64",
                       "mg.c78", "mg.c79", "mg.c7c", "mg.c7b", "mg.c7e", "mg.c7a", "mg.c0f",
                       "mg.c4a", "mg.c6c", "mg.c6d", "mg.c6e", "mg.c81", "mg.c83", "checkpoint.y_0089",
                       "mg.c49", "mg.c65", "mg.s0533", "mg.s0534", "mg.s0537", "mg.s0538",
                       "mg.s0539", "mg.s053A", "mg.s053B", "mg.s053C", "mg.s053D", "mg.s053E"],
        "implemented_mechanics": [
            "entry/store arg $053F and $8001-$8119 initialization constants ($A2=$98,$A3=$C4,$61=$80,$62=$D8,$0537=4,$60=$36,$053A=1,$053B=2...)",
            "entry argument A computed by stub 0x7C ($E2F6-$E31C: $03CA, world_x hi, queue $0597-$0599==$25)",
            "alternate mode arg==2 ($905B-$90DA): $60=$FF decrement; $60==$3C -> result 0",
            "intro phase $813D-$81C6: $60=$36 countdown, $62-=2, $A2/$A3 step to $80; A quits with result 0 when arg==0 ($8213-$8223)",
            "main motion $9227-$93C1: B rise (bit6, A3+=3 to $C4), idle descend to $AC, A latch $78, left/right/up/down velocity with $0C/$F4/$08/$AA clamps, friction, $93C4 acceleration table, bounce velocity reversal, positions $61/$62",
            "death countdown $84E5-$850E + $81DA-$81ED + $837B-$838A: $0537==8/$053E -> $0539=1, $9B path, $0539==$8C -> life dec + result 0",
            "success countdown cycle $841F-$84A7: $7C==0 && $79==$EC -> $7C=1; $7C grows to >=$A0; $79 decrements to $DC -> result 1",
        ],
        "unresolved_details": [
            "object/entity tables $8AB9/$8DD9/$8DB9-$8DD8 and collision/draw routines $8667-$89A2/$8BCD-$9011",
            "$0533/$0535/$0536 projectile/rope state machine $8597-$8657",
            "prelude sequence $81C6-$8224 before main loop",
            "sprite/CHR/palette presentation ($D521/$D51E/$DA5A/$D98B)",
        ],
        "result_values": {"0": "fail/alt/quit -> stub 0x7C room 0x1D (0x06F8,0x90)",
                          "1": "success countdown -> stub 0x7C room 0x2C (0x03E0,0xA0)"},
        "motion_table": "table.minigame_bank11_motion",
        "evidence": ["bank11:$8001-$8119", "bank11:$9227-$93C3", "bank11:$83C6-$850E",
                     "fixed:$E2F6-$E34F"],
    }
    defs["13"] = {
        "bank": 13, "name": "bank13_mine_cart_ride", "special_entry": "0x7D",
        "entry_cpu": "$8013", "result_ignored": False,
        "prologue_ticks": 48,
        "classification": "core_rules_implemented_with_classified_residuals",
        "state_vars": ["mg.active", "mg.entry", "mg.bank", "mg.phase", "mg.result", "mg.ticks",
                       "player.screen_x", "player.screen_y", "player.life_count",
                       "player.anim_desired", "scroll.map_col", "scroll.ring_col", "scroll.fine",
                       "scroll.pending", "scroll.boundary", "mg.c4a", "mg.c4c", "mg.c50",
                       "mg.c51", "mg.c5e", "mg.c5f", "mg.c6e", "mg.c6f", "mg.c70", "mg.c72",
                       "mg.c60", "mg.c63", "mg.c66", "mg.c6a", "mg.c75", "mg.c77", "mg.c81",
                       "mg.c87", "mg.c7f"],
        "implemented_mechanics": [
            "entry/gameplay initialization $8013-$80BA ($4B=8,$4C=$FE,$50=$88,$51=$9E,$5E=$C0,$5F=$9E,$4E=$FE,$5B=$F8,$A2=$82,$A3=$80,$63=1,$6E=0...)",
            "exit/outcome branch selection $82A3-$8345: cols $DC-$DF & x=$82 -> 1; cols $70/$71/$72/$74 & x=$62 -> 2 (y-=5); cols $19-$1C & x=$42 -> 3; cols<$08 -> 4; otherwise crash -> 0",
            "exit animation timing $8345-$83A5: $87=$0C + $7F=$0A frames then STA $81 result",
            "crash sequence $83AA-$83DF: $7F=$64 frames, life decrement, result 0",
            "state $6E progression $876D-$87D4 toward $28 and fall trigger y>=$C0 -> state $28 ($811C-$812E)",
            "vertical drop/scroll increment $885C-$88B9: y++, pending=1, score +1 every 16 frames, boundary clamp",
        ],
        "unresolved_details": [
            "track collision/tile-jump table $88BC-$8B4E and $8B4F-$8BC9 (track tile map at bank13 $9E88)",
            "track table $83E0-$8418 record loading and $8512-$85D8 track animation",
            "cart rendering/animation ($8693-$876C, $87D5 table, $D521 draws)",
            "$CDA4 camera scroll streaming of map_col/$0F/$4F",
            "rock/track object routines $8419-$85D8",
        ],
        "result_values": {"0": "crash/game over -> stub 0x7D default path (room 0x1E, wx16, y29)",
                          "1": "cols DC-DF/x=82 -> room 0x2E (1488,40) anim 3",
                          "2": "cols 70-74/x=62 -> room 0x12 (2832,96) item.flag_03D7=2",
                          "3": "cols 19-1C/x=42 -> room 0x18 (2028,120) accel/vel cleared",
                          "4": "cols <08 -> stub default branch * (room 0x1E, wx16, y29, accel=30)"},
        "evidence": ["bank13:$8013-$83DF", "bank13:$876D-$88B9", "fixed:$E25D-$E2F5"],
    }
    defs["14"] = {
        "bank": 14, "name": "bank14_exit_action", "special_entry": "0x7E",
        "entry_cpu": "$8001", "result_ignored": False,
        "prologue_ticks": 32,
        "classification": "core_rules_implemented_with_classified_residuals",
        "state_vars": ["mg.active", "mg.entry", "mg.bank", "mg.phase", "mg.result", "mg.ticks",
                       "player.screen_x", "player.screen_y", "player.anim_state",
                       "player.anim_desired", "player.life_count", "mg.res_9b", "mg.c63",
                       "mg.c60", "mg.c46", "mg.c45", "mg.c64", "checkpoint.y_0089", "mg.c8a", "mg.c03b8",
                       "mg.c4a", "mg.c4c", "mg.c50", "mg.c51", "mg.c5e", "mg.c5f", "mg.c49"],
        "implemented_mechanics": [
            "entry/init $8001-$8087: $A2=$10,$A3=$70,$4A=3,$4B=8,$4C=$8F,$50/$51,$5E/$5F,$49=1,$9B=meter<<1,$46=$FF,$63=0,$60=2",
            "input direction code $8E8D-$8ECE: right->1(+up->2), left->5(+up->4), up->3, down->0",
            "exit corridors $80AD-$8108: cols $36-$3B & left edge x in $0C..$EF -> result 2 with meter=min($9B>>1,$5A); cols $7E-$84 & right edge x-2 in {$F1,$F2} -> result 3 with same meter",
            "mode $8A start $8109-$8135 when health==$C0 and $8A==0 and $45==0",
            "mode $8A progression $813D/$9528-$95E1: $8A++ to $6E; $9B drains 4 on even frames in $81DC phase; $8A banded advance/decelerate $81F3-$8235",
            "completion/life-loss $8269-$8285: $8A==$C8 -> life--, lives==$FF -> result 0 else $8A=$64 countdown phase -> resume",
            "bonus/heal $9504-$9525: health +=$20 clamp $C0 when $89==0, $89=$28",
        ],
        "unresolved_details": [
            "tile collision/movement routines $8E65-$92FF/$931E-$949C (collision map at bank14 $AC53)",
            "mode $8A rendering/position script $9528-$95E1 (visual component)",
            "special completion path $9692 (reached at map_col $8D/x $B4 conditions) and bonus objects",
            "hidden-secret scan/draw call $91ED ($FC53/$FC74/$D7BF)",
            "sprite/CHR/palette presentation",
        ],
        "result_values": {"0": "lives exhausted in $8A completion -> stub 0x7E default room 0x13 (400,80)",
                          "2": "left corridor exit -> room 0x1F (50,1) c5/c6=50/0",
                          "3": "right corridor exit -> room 0x1D (20,1) c5/c6=229/255"},
        "evidence": ["bank14:$8001-$8285", "bank14:$8E0C-$8F7B", "bank14:$9504-$95E1",
                     "fixed:$E1E7-$E257"],
    }
    return defs


def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("authoritative v0.18.0 Game IR hash mismatch; refusing to build")
    rom = (C.REPO_ROOT / C.ROM_REL).read_bytes()
    if C.sha256_bytes(rom) != C.ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = C.load_json(C.BASE_IR)

    # assets: byte-identical copy of v0.18 package assets
    dst_assets = PKG / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(C.BASE_DIR / "assets", dst_assets)
    for src in (C.BASE_DIR / "assets").rglob("*"):
        if src.is_file():
            rel = src.relative_to(C.BASE_DIR / "assets")
            if C.sha256_file(src) != C.sha256_file(dst_assets / rel):
                raise SystemExit(f"asset copy mismatch: {rel}")

    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.19.0"
    pres = ir["presentation"]
    pres["schema"] = "game-ir-presentation/0.19.0"
    ir["provenance"]["phase36_39_evidence_index"] = "evidence/phase36_39_evidence_index.json"

    # new minigame motion table
    motion = C.bank11_motion_table(rom)
    tpath = dst_assets / "tables/minigame_bank11_motion.json"
    tpath.parent.mkdir(parents=True, exist_ok=True)
    tpath.write_text(json.dumps({
        "id": "table.minigame_bank11_motion",
        "values": motion, "length": len(motion),
        "evidence_refs": ["bank11:$93C4-$93F7", "bank11:$92E1-$93C1"],
        "description": "Bank-11 $93C4 acceleration table: 13 velocity magnitudes x 4 frame phases (52 bytes); used by $92E1-$93C1.",
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ir["resources"]["tables"].append({
        "id": "table.minigame_bank11_motion", "path": "assets/tables/minigame_bank11_motion.json",
        "format": "json_object_with_values_array", "element_type": "u8", "length": len(motion),
        "evidence": ["bank11:$93C4-$93F7"],
    })

    # new variables
    existing_ids = {v["id"] for v in ir["state"]["variables"]}
    new_vars = build_variables(rom)
    for v in new_vars:
        if v["id"] in existing_ids:
            raise SystemExit(f"variable id collision {v['id']}")
        ir["state"]["variables"].append(v)

    # hidden_secrets cooldown gating ($EF88-$EF9C) wired for v0.19: the
    # cooldown cell itself is gated exactly; the $CFC6 sprite-0 split trigger
    # remains a classified PPU-timing residual.
    hs = ir["behaviors"]["procedures"]["hidden_secrets"]
    for st in hs["steps"]:
        if st.get("op") == "hidden_secrets_tick":
            st["cooldown_var"] = "secret.cooldown"

    # tick integration: sample input + minigame_tick while a mini-game is active
    tick = ir["behaviors"]["tick"]
    assert len(tick) == 2 and tick[1].get("op") == "if"
    loading_cond = tick[1]["cond"]
    orig_else = tick[1]["else"]
    mg_branch = {
        "op": "if",
        "cond": {"kind": "compare", "left": {"var": "mg.active"}, "op": "ne",
                 "right": {"lit": 0}, "width": 8, "signed": False},
        "then": [{"op": "sample_input", "target": "input_raw"},
                 {"op": "minigame_tick"}],
        "else": orig_else,
    }
    tick[1] = {"op": "if", "cond": loading_cond, "then": tick[1]["then"], "else": [mg_branch]}

    # v0.19 additive input actions for mini-game controller bits 2/3
    # (bank 11/14 read up/down; historical versions keep their 5-action list).
    input_actions = ir["input"]["actions"]
    existing_actions = {a["id"] for a in input_actions}
    for aid, button in (("up", "up"), ("down", "down")):
        if aid not in existing_actions:
            input_actions.append({"id": aid, "buttons": [button], "semantics": "held"})

    # extension
    defs = minigame_definitions(rom)
    ext = {
        "base_ir_version": "0.18.0",
        "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.19.0",
        "minigames": defs,
        "special_entry_minigames": {"0x7B": "9", "0x7C": "11", "0x7D": "13",
                                     "0x7E": "14", "0x7F": "10"},
        "new_tables": ["table.minigame_bank11_motion"],
        "new_variable_count": len(new_vars),
        "residuals": {
            "hidden_star_cooldown": {
                "status": "root_cause_identified_ppu_split_timing_residual",
                "root_cause": "NMI main-loop $EF88 gates the bank-13 $B31F hidden-secret scan and $0773 animation tick while $0590 cooldown is nonzero. $0590 is set to $98 by $CFC6 when the PPU status sprite-0-hit flag (bit6) is set at end of frame and $076F popup != 0. Because $CFC6 also disables rendering and the sprite-0 split flow ($80E7/$90F9) consumes the flag mid-frame, the exact frame that observes bit6=1 depends on PPU raster/split timing not represented by the tick model.",
                "v0_19_change": "hidden_secrets_tick now gates scan+anim_tick on secret.cooldown exactly as $EF88-$EF9C; cooldown injection tests validate gating and the OAM cursor delta (2 secrets x +4) that explains the inherited oam.cursor residual.",
                "affects_core_gameplay": False,
            },
            "oam_cursor": {
                "status": "root_cause_linked_to_hidden_star_cooldown",
                "root_cause": "Natural-route oam.cursor mismatches (8 sampled ticks) occur only while secret.popup is active; the +4/+8 delta equals hidden-secret OAM draws in room 0x2E ($B31F) that the ROM skips during $0590 cooldown.",
                "affects_core_gameplay": False,
            },
            "chr_predecessor_path": {
                "status": "checkpoint_alignment_and_predecessor_room_residual",
                "note": "Dynamic F9F5/CFF9 CHR event replay validated exact on room 0x13 windows; static direct-image predecessor bytes outside replay windows remain classified.",
            },
        },
        "evidence_refs": [
            "bank9:$8001-$8D3A", "bank10:$8001-$8D4C", "bank11:$8001-$93C3",
            "bank13:$8013-$8BC9", "bank14:$8001-$95E1", "fixed:$E190-$E382",
            "fixed:$EFF0-$EFF3", "fixed:$CFC6-$CFDA", "fixed:$EF88-$EF9C",
        ],
    }
    ir["extensions"]["phase36_39"] = ext
    # Additive unresolved entries for the v0.19 mini-game reconstruction.
    unresolved = ir.setdefault("unresolved", [])
    existing_summaries = {str(u.get("summary", "")) for u in unresolved if isinstance(u, dict)}
    existing_ids = {u.get("id") for u in unresolved if isinstance(u, dict)}
    for bank in ("9", "10", "11", "13", "14"):
        c = defs[bank]
        uid = f"phase36_39.minigame_bank{bank}_unresolved_details"
        desc = (f"Mini-game bank {bank} ({c['name']}, entry {c['special_entry']}): internal bodies "
                f"partially reconstructed; unresolved details: " + "; ".join(c["unresolved_details"]))
        if uid not in existing_ids:
            unresolved.append({"id": uid, "description": desc,
                               "classification": "ACCEPTED_LIMITATION",
                               "impact": "Unmodeled subroutines may diverge from ROM after the reconstructed "
                                         "init/mechanics window; entry/init, timers, outcomes and result paths "
                                         "are implemented and tested."})
    extra = [
        ("phase36_39.hidden_star_cooldown_trigger",
         "Hidden-star $0590 cooldown trigger ($CFC6 sprite-0 split timing) remains a PPU-raster timing residual; "
         "$EF88 gating semantics implemented (cooldown_var) and root cause documented.",
         "Presentation/animation cadence only; no core gameplay effect.",
         "ACCEPTED_LIMITATION"),
        ("phase36_39.chr_predecessor_timeline",
         "Static CHR predecessor-room bytes outside validated dynamic replay windows remain classified; dynamic "
         "room 0x13 F9F5/CFF9 replay exact.",
         "Static predecessor CHR asset only; dynamic event replay validated exactly for room 0x13 windows.",
         "PRESENTATION_DIFFERENCE"),
        ("phase36_39.decompressor_scratch_0719",
         "$0719 is a shared $FA94-$FB56 decompressor temporary buffer also mapped as progress.visit_byte7; "
         "scratch writes during stream decoding are not modeled as gameplay state.",
         "Capture-only scratch mismatch during stream decoding; no gameplay state effect.",
         "ACCEPTED_LIMITATION"),
    ]
    for uid, desc, impact, cls in extra:
        if uid not in existing_ids:
            unresolved.append({"id": uid, "description": desc, "classification": cls, "impact": impact})

    C.write_json(PKG / "game_ir.json", ir)
    # package schema copy
    (PKG / "schema").mkdir(parents=True, exist_ok=True)
    src_schema = C.REPO_ROOT / "src/game_ir/schema/game-ir-0.19.schema.json"
    if src_schema.is_file():
        shutil.copy2(src_schema, PKG / "schema/game-ir-0.19.schema.json")
    (PKG / "reconstructed").mkdir(parents=True, exist_ok=True)
    C.write_json(PKG / "reconstructed/minigames.json", {
        "schema": "rom-inspector-phase36-39-minigames/1",
        "ir_version": "0.19.0",
        "minigames": defs,
    })
    print("built v0.19.0 IR:", C.sha256_file(PKG / "game_ir.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
