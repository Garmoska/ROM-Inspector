"""Build the additive Game IR v0.21.0 (Phase 44-47).

Inputs (read-only):
  * output/semantic-model-v2/phase-40-43/game_ir.json (v0.20.0, immutable)
  * output/semantic-model-v2/phase-40-43/assets/** (byte-identical copy)
  * input ROM (new ROM-derived tables: animation scripts, bank 11 window, F004 data)

Writes additively under output/semantic-model-v2/phase-44-47/:
  * game_ir.json (v0.21.0)
  * assets/** (v0.20 copy + new tables)
  * schema/game-ir-0.21.schema.json
  * reconstructed/minigames.json, reconstructed/f004.json, reconstructed/presentation.json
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

import phase44_47_common as C  # noqa: E402

PKG = C.PKG


def json_dumps(obj: Any, *, sort_keys: bool = True) -> str:
    return json.dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n"


def make_var(vid: str, vtype: str, init: int, desc: str, evidence: list[str],
             ram: str | None = None, minigame_scratch: bool = True) -> dict[str, Any]:
    v: dict[str, Any] = {"id": vid, "type": vtype, "init": int(init), "description": desc,
                         "evidence": evidence}
    if ram is not None:
        v["ram_address"] = ram
    if minigame_scratch:
        v["minigame_scratch"] = True
    return v


def build_variables() -> list[dict[str, Any]]:
    ev = ["fixed:$F200-$F228", "fixed:$D0C8-$D14E", "bank9:$8001-$8F73",
          "bank10:$A5C2-$A8B9", "bank11:$8001-$93C3", "bank14:$8001-$99A5"]
    return [
        make_var("mg.c3d6", "u8", 0,
                 "Bank 9 intro/skip flag $03D6 (set at $8119; first pass 0 runs title, later returns skip to main loop).",
                 ev + ["bank9:$810F-$8119", "bank9:$811C"], ram="$03D6"),
        make_var("mg.c771", "u8", 0,
                 "Secret star counter $0771 used by $FC53/$FC74 star collectible bit mask (hidden-secret state).",
                 ev + ["fixed:$FC53-$FC8C"], ram="$0771"),
        make_var("mg.c3cd", "u8", 0,
                 "Mini-game alternate-mode selector $03CD (bank10 $80A1, bank11 $8089, $DF2C variant selection).",
                 ev + ["bank10:$809D-$80B2", "bank11:$8085-$809A"], ram="$03CD"),
    ]


def build_tables(rom: bytes) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    tables: list[dict[str, Any]] = []

    def add_table(tid: str, values: list[int], desc: str, evidence: list[str],
                  meta: dict[str, Any] | None = None) -> None:
        p = PKG / "assets" / "tables" / f"{tid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        doc: dict[str, Any] = {
            "id": tid, "values": values, "length": len(values),
            "evidence_refs": evidence, "description": desc,
        }
        if meta:
            doc.update(meta)
        p.write_text(json_dumps(doc, sort_keys=True), encoding="utf-8")
        tables.append({
            "id": tid, "path": f"assets/tables/{tid}.json",
            "format": "json_object_with_values_array", "element_type": "u8",
            "length": len(values), "evidence": evidence,
        })

    # Fixed-bank player animation state script pointer table ($D151, 31 entries u16 LE)
    # and flat script byte pool ($D191-$D246).  Script bytes <0x80 select sprite tile
    # ($A1=tile, $BA=flip from bit6); byte >=0x80 is the transition marker (state = byte&0x7F).
    anim = C.extract_anim_tables(rom)
    ptr_blob: list[int] = []
    for p in anim["ptrs"]:
        ptr_blob.extend([p & 0xFF, (p >> 8) & 0xFF])
    add_table("table.player_anim_state_ptrs", ptr_blob,
              "Fixed $D151 player animation state script pointer table (31 entries, u16 little-endian).",
              ["fixed:$D151-$D18F", "fixed:$D0C8-$D14E"],
              {"format_kind": "u16le_array", "entry_count": C.ANIM_STATE_COUNT})
    add_table("table.player_anim_scripts", anim["scripts"],
              "Fixed $D191-$D246 player animation script byte pool referenced by table.player_anim_state_ptrs "
              "(bytes <0x80 are sprite pattern indices; >=0x80 are next-state transition markers).",
              ["fixed:$D191-$D246", "fixed:$D12E-$D14E"],
              {"base_cpu": C.ANIM_SCRIPT_BYTES})

    # Whole bank 11 window (tables interleaved with code below $93C4).
    rd = C.ROMDATA_WINDOWS[11]
    vals = list(C.bank_bytes(rom, 11, rd["base"], rd["end"] - rd["base"]))
    add_table("table.mg_bank11_romdata", vals,
              "Bank 11 whole-window ROM data ($8000-$BFFF) used by target/AI tables $8AB9/$8BBB/$8DB9-$8DD8, "
              "OAM init table $9053, projectile/motion routines $8597-$93C3.",
              ["bank11:$8000-$BFFF", rd["evidence"]],
              {"bank": 11, "base_address": rd["base"]})

    # Fixed bank $C000-$FFFF window (D98B stream writer data D2E4/D315, D98B code,
    # DD59 DE1C table, F9FD FA45 table) and bank 13 low code/stream region.
    add_table("table.fixed_bank_romdata", list(rom[16 + 15 * 16384:16 + 16 * 16384]),
              "Fixed PRG bank ($C000-$FFFF) ROM window for presentation loader streams "
              "($D2E4/$D315), $DD59 DE1C loader table and shared helpers.",
              ["fixed:$C000-$FFFF"], {"bank": 15, "base_address": 0xC000})
    add_table("table.mg_bank13_low_romdata", list(C.bank_bytes(rom, 13, 0x8000, 0x8D0F - 0x8000)),
              "Bank 13 low window $8000-$8D0E holding the initial $8001 D98B stream and code/loader "
              "streams referenced during entry/exit.",
              ["bank13:$8000-$8D0E"], {"bank": 13, "base_address": 0x8000})

    # Pre-decoded DE1C/DEBF CHR blocks used by mini-game init/restore paths.
    def rb_bank(bank: int, cpu: int) -> int:
        if cpu >= 0xC000:
            return rom[16 + 15 * 16384 + (cpu - 0xC000)]
        return rom[16 + bank * 16384 + (cpu - 0x8000)]

    def dec_debf(bank: int, src: int, a_orig: int, count: int, carry: int):
        A = a_orig & 0xFF
        s33 = carry & 1
        for _ in range(4):
            c = (A >> 7) & 1
            A = (A << 1) & 0xFF
            s33 = ((s33 << 1) | c) & 0xFF
        lo = (a_orig & 0x0F) << 4
        hi = ((carry & 1) << 4) | (a_orig >> 4)
        addr = (hi << 8) | lo
        out = []
        ptr = src & 0xFFFF
        X = 0x10
        z34 = z35 = 0
        z32 = count & 0xFF
        while True:
            A = rb_bank(bank, ptr)
            z34 = A & 0x0F
            z35 = ((A >> 4) + 1) & 0xFF
            X = 0x10
            while True:
                ptr = (ptr + 1) & 0xFFFF
                A = rb_bank(bank, ptr)
                out.append(A)
                z35 = (z35 - 1) & 0xFF
                if z35 == 0:
                    while True:
                        X = (X - 1) & 0xFF
                        if X == 0:
                            break
                        out.append(A)
                        z34 = (z34 - 1) & 0xFF
                        if z34 == 0:
                            break
                    if X == 0:
                        break
                X = (X - 1) & 0xFF
                if X == 0:
                    break
            ptr = (ptr + 1) & 0xFFFF
            z32 = (z32 - 1) & 0xFF
            if z32 == 0:
                break
        return addr, out

    chr_ids = [0x00, 0x01, 0x02, 0x03, 0x04, 0x0C, 0x0D, 0x10, 0x18, 0x19, 0x1A, 0x1B,
               0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25]
    flat_blocks: list[int] = []
    block_meta: list[dict[str, Any]] = []
    for gid in chr_ids:
        y = gid * 5
        vals = [C.bank_byte(rom, 15, 0xDD59 + y + k) for k in range(5)]
        src_lo, src_hi, a_byte, cnt, attr = vals
        bank = attr & 0x0F
        carry = (attr >> 7) & 1
        dst, data = dec_debf(bank, (src_hi << 8) | src_lo, a_byte, cnt, carry)
        block_meta.append({"id": gid, "bank": bank, "source": (src_hi << 8) | src_lo,
                           "dst": dst & 0x1FFF, "length": len(data),
                           "offset": len(flat_blocks)})
        flat_blocks.extend(data)
    add_table("table.mg_chr_blocks", flat_blocks,
              "Pre-decoded DE1C/DEBF CHR block payloads (fixed $DD59 table entries used by mini-game "
              "implementations and stubs); offsets/destinations in extensions.phase44_47.presentation.loader_replay.chr_blocks.",
              ["fixed:$DD59-$DE4B", "fixed:$DEBF-$DF1C", "fixed:$DD5B table"], {"block_count": len(block_meta)})

    # F004 data tables (bank 10 $A58F-$A8BA).
    add_table("table.mg_f004_oam_init", list(C.bank_bytes(rom, 10, 0xA59F, 0x24)),
              "Bank 10 $A59F 36-byte OAM/sprite init block copied to $0517 at F004 entry ($A5CD-$A5D6).",
              ["bank10:$A59F-$A5C2", "bank10:$A5CB-$A5D6"], {"bank": 10, "cpu_address": 0xA59F})
    add_table("table.mg_f004_oam_alt", list(C.bank_bytes(rom, 10, 0xA58F, 0x10)),
              "Bank 10 $A58F 16-byte OAM block copied to $0517 by the lives>0 continue path ($A61A-$A625).",
              ["bank10:$A58F-$A59E", "bank10:$A61A-$A625"], {"bank": 10, "cpu_address": 0xA58F})
    add_table("table.mg_f004_text_ptrs", list(C.bank_bytes(rom, 10, 0xA8BA, 64)),
              "Bank 10 $A8BA pointer table used by $D521 text drawing during F004 (pointers to string/metasprite "
              "descriptors: lives count, 'CONTINUE', star digits).",
              ["bank10:$A8BA-$A8F9", "fixed:$D521-$D63A"], {"bank": 10, "cpu_address": 0xA8BA})

    return tables, {"chr_blocks": block_meta}


def build_minigames(base_defs: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base_defs)
    updates = {
        "9": {
            "implemented_mechanics": base_defs["9"]["implemented_mechanics"] + [
                "v0.21 literal main-loop port: fixed $D0C8/$D12E animation state machine with ROM script tables; "
                "bank9 intro/title sequence ($8001-$831A phases: 60-iteration prelude, title walk, scripted "
                "transition scroll, ready overlay) and gameplay loop ($831D-$835D/$8420-$85D8) with collision-gated "
                "horizontal movement ($8C92/$8C65/$8CB5 vs $8CE0/$E08A/$DFE0 solidity), vertical physics/jump/"
                "landing ($8A7D-$8C28), enemy spawn/motion/damage ($860C/$8710/$877B/$8732), hit timers ($8420), "
                "death counter/respawn ($83A0-$841A) through shared F004, and goal check ($8347-$835D)",
                "v0.21 ROM-derived animation script tables table.player_anim_state_ptrs/scripts",
            ],
            "unresolved_details": [
                "bank9 drawing/text/metasprite call side effects beyond animation state ($8981/$8A56/$86CE/$D521/$D7BF)",
                "unsynchronized 60-iteration prelude loop is executed on a calibrated CPU-time approximation "
                "(60 loop iterations at ~6 iterations/frame; classified CPU_TIMING_APPROX)",
                "sprite/CHR presentation streams ($D521/$DA5A/$DA92) rendered via ROM loader presentation model "
                "only where validated",
            ],
        },
        "10": {
            "implemented_mechanics": base_defs["10"]["implemented_mechanics"] + [
                "v0.21 literal death sequence ($822A-$82A7) through shared F004 ($A5C2) + $D365 life decrement, "
                "and literal ending state machine ($82BC-$8398: $A5 states 0/2/5, $87 timers, $2C scroll steps, "
                "A5->5/A5->0 transitions); normalized-state ending state machine reproduces emulator destination "
                "commit tick 1802 exactly; death destination room matches with -4 tick offset from inherited +4 "
                "engine frame phase",
                "v0.21 shared result commit latency modeling ($E142 restore path) and F004 integration",
            ],
            "unresolved_details": [
                "bank10 intro/cutscene $8A82-$8C35 and intro scroll/ready overlay $80D2-$8224 still not ported; "
                "pre-injection screen_y differs (80 vs 111) which delays/prevents unnormalized ending completion "
                "from divergent the pre-state (normalized state-machine test exact)",
                "bank10 gameplay arena entity scripts $8650-$8A7B ($877B/$88BB scroll/entity state) and tile "
                "collision drawing side effects remain partially modeled",
                "full per-frame minigame pixel replay reconstructed only for validated CHR/NT/palette regions",
            ],
        },
        "11": {
            "implemented_mechanics": base_defs["11"]["implemented_mechanics"] + [
                "v0.21 failure path routed through shared F004 ($8382-$838A) with $D365 life decrement and "
                "deferred $E142 destination commit validated against extended controlled_bank11_fail_f004_long "
                "capture (F004 entry/room commit within frame-phase +3 ticks)",
                "v0.21 control mapping preserved (A=shoot $9189-$9227, B=duck $9227-$926E)",
            ],
            "unresolved_details": [
                "target entity subsystem $8667-$88B3/$8977 (three target slots, RNG spawn, type trajectories "
                "$8AB9 records, hit detection $8BCD-$9018) NOT ported in v0.21; remains classified residual",
                "projectile $8597-$8657 spawn/timer still only partially modeled in inherited v0.19 core",
                "bank11 alternate mode $905B-$90DA draw state remains partially modeled",
                "F004 game-over input-wait path validated structurally; no dedicated capture yet for lives=0",
            ],
        },
        "13": {
            "implemented_mechanics": base_defs["13"]["implemented_mechanics"] + [
                "v0.21 shared F004 life-lost screen inserted after the 100-frame crash countdown ($83AA-$83DF), "
                "life decrement at F004 exit ($D365), and 15-tick $E142 restore/commit latency verified against "
                "extended 900-tick MesenCE capture (F004 entered tick 300, loop 359-558, life-- 559, room 0x2E 574)",
                "v0.21 deferred destination commit restructured so body return/result occurs at $E142 tick and room "
                "commit occurs after restore latency (same total tick as v0.20 for exits)",
            ],
            "unresolved_details": [
                "mg.c74 frame-phase residual ($48 pre-entry sampling offset +2) investigated: engine $48 phase "
                "offset comes from controlled-entry injection/loader sampling; classified CAPTURE_ALIGNMENT and "
                "not compensated in mechanics",
                "hidden-secret $FC53/$FC74/$D7BF collection remains unmodeled (animation tick $0773 tracked)",
                "presentation drawing calls beyond validated ROM loader replay",
            ],
        },
        "14": {
            "implemented_mechanics": base_defs["14"]["implemented_mechanics"] + [
                "v0.21 $8A==$C8 life-lost path routed through shared F004 ($826C/$D365); $FF exhausts to result 0 "
                "else restarts $8A=$64 respawn countdown",
                "v0.21 exit destination commit latency aligned via shared $E142 restore/commit model: exit2/exit3 "
                "room commits now occur at emulator tick 1016 exactly (previously 15 ticks early)",
            ],
            "unresolved_details": [
                "bank14 barrel movement/collision physics $8E0C-$92FF/$931E-$949C, current/momentum, mode $8A "
                "script $9528-$95E1, bonus/heal $9504, hidden-secret $916F, special completion $9692 and intro "
                "$9846 remain NOT ported in v0.21 (inherited v0.19 behavior only); baseline capture diverges "
                "from tick ~120/190 onward",
                "entity routines ($76/$6C/$65-$73) and presentation side effects remain residual",
            ],
        },
    }
    for b, upd in updates.items():
        out[b]["implemented_mechanics"] = upd["implemented_mechanics"]
        out[b]["unresolved_details"] = upd["unresolved_details"]
        out[b]["v021_mechanics_status"] = {"9": "IMPLEMENTED_AND_VALIDATED", "13": "IMPLEMENTED_AND_VALIDATED", "10": "PARTIAL_VALIDATED_STATE_MACHINES", "11": "PARTIAL_LIFECYCLE_ONLY", "14": "PARTIAL_LIFECYCLE_AND_TIMING_ONLY"}[b]
    return out


def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("authoritative v0.20.0 Game IR hash mismatch; refusing to build")
    rom = (C.REPO_ROOT / C.ROM_REL).read_bytes()
    if C.sha256_bytes(rom) != C.ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = C.load_json(C.BASE_IR)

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
    ir["ir_version"] = "0.21.0"
    ir["presentation"]["schema"] = "game-ir-presentation/0.21.0"
    ir["provenance"]["phase44_47_evidence_index"] = "evidence/phase44_47_evidence_index.json"

    tables, table_extra = build_tables(rom)
    block_meta = table_extra["chr_blocks"]
    existing_table_ids = {t["id"] for t in ir["resources"]["tables"]}
    for t in tables:
        if t["id"] not in existing_table_ids:
            ir["resources"]["tables"].append(t)

    existing_ids = {v["id"] for v in ir["state"]["variables"]}
    new_vars = build_variables()
    for v in new_vars:
        if v["id"] in existing_ids:
            raise SystemExit(f"variable id collision {v['id']}")
        ir["state"]["variables"].append(v)

    base_mg = C.load_json(C.BASE_DIR / "reconstructed/minigames.json")["minigames"]
    mg = build_minigames(base_mg)

    f004 = {
        "entry_fixed_cpu": f"${C.F004_ENTRY_FIXED:04X}",
        "body_bank": C.F004_BODY_BANK,
        "body_cpu": f"${C.F004_BODY_CPU:04X}",
        "call_sites": {
            "main_world_bank0": "$8175 (mode 0x80 death respawn, $8162-$8189)",
            "bank9": "$83B5 (death counter $AA==$80; respawn vs lives $FF early return)",
            "bank10": "$8289 (death phase $87 timer completion, result 0)",
            "bank11": "$8382 (failure countdown $0539==0x8C, result 0)",
            "bank13": "$83D7 (crash 100-frame countdown completion, result 0)",
            "bank14": "$826C (mode $8A life-lost at $8A==$C8 through $D365)",
        },
        "life_decrement": "$D365 called after F004 returns (lives 0 wraps to $FF; $FF early-return paths)",
        "phases": {
            "lives_gt_zero": {
                "setup_ticks": C.F004_SETUP_LIVES_TICKS,
                "setup_breakdown": "35 rows A70E ($AAA4 rows $10/$0A..) + 19 rows A6E5 ($AEC4 rows + FC66 bank7) + 5 fixed vblank/flush waits",
                "loop_ticks": C.F004_LOOP_TICKS,
                "loop_breakdown": "$A7A7 - $A828: $61 200->0, $60 0xE8->0x60 (+4 clamp), $0773 wrap 0x1C, text/lives/star draw, $03CF=0xFF on exit",
                "current_song": "$EFF0(0x0E) set at setup end ($A790-$A79A)",
                "exit_song_request": "$03CF=$FF at $A828-$A82A",
            },
            "lives_zero_gameover": {
                "setup_ticks": C.F004_GAMEOVER_SETUP_TICKS,
                "loop": "$A6B8-$A6D6 waits for any controller input ($0D != 0) to set $03CF=$FF and return; "
                        "$A6E5/$A70E draw game-over screen; no auto-exit without input",
            },
        },
        "rom_data": {
            "rows_lives": "$AAA4 (35 rows x 32 bytes, PPU $8A10+ dest via DA5A/DA92)",
            "rows_gameover_a": "$A8E4 (14 rows x 32 bytes, PPU $80xx)",
            "rows_common": "$AEC4 (19 rows x 32 bytes, PPU $8200)",
            "oam_init_lives": "$A58F (16 bytes -> $0517)",
            "oam_init_gameover": "$A59F (36 bytes -> $0517)",
            "text_pointer_table": "$A8BA",
            "text_strings": "$A8BA+; $D521 renderer",
        },
        "presentation_state": {
            "vars": ["mg.c60", "mg.c61", "mg.c73", "mg.c74", "mg.c75", "mg.c76", "mg.c77",
                     "secret.anim_tick", "secret.popup_value", "audio.current_song", "audio.desired_song",
                     "player.life_count"],
            "shared_screen": True,
            "entry_peek": "$94 (lives) selects lives>0 continue path vs lives==0 game-over path",
        },
        "evidence_capture": "evidence/emulator/controlled_bank13_crash_f004_long (900 ticks; F004 entry tick 300, "
                            "loop 359-558, life decrement 559, destination commit 574)",
        "validation": {
            "lives_gt_zero_timing": "VALIDATED against extended MesenCE capture",
            "gameover_input_wait": "ROM_STATIC_VALIDATED; no dedicated emulator capture (blocked: needs natural "
                                   "lives=0 entry)",
            "main_world_call_site": "state model shared; engine death_respawn_tick routes through F004 in v0.21",
        },
    }

    timing = {
        "restore_sequence": "fixed $E142 -> $E158 (D3BD palette clear, bank 0 restore, wait vblank, restore $9C-$A5, "
                            "C1E3 4x DE1C CHR load, C19F DD39/D98B/D336/wait vblank/D98B/D3E5, DE1C(4), D0=0/AB=0/$03CB=0/"
                            "$B5=0, D0C8) then destination room load",
        "destination_commit_delay_ticks": {str(k): v for k, v in C.RESTORE_LATENCY.items()},
        "destination_commit_delay_ending": {str(k): v for k, v in C.RESTORE_LATENCY_ENDING.items()},
        "measured_emulator": {
            "bank9_goal_E142_tick": 1600, "bank9_goal_room_tick": 1616,
            "bank14_exit2_E142_tick": 1001, "bank14_exit2_room_tick": 1016,
            "bank10_death_E142_tick": 2057, "bank10_death_room_tick": 2073,
            "bank10_ending_E142_tick": 1787, "bank10_ending_room_tick": 1802,
            "bank13_exit2_E142_tick": 222, "bank13_exit2_room_tick": 237,
            "bank13_crash_F004_finish_tick": 559, "bank13_crash_room_tick": 574,
        },
        "note": "Delays are the measured length of the ROM $E142 restore sequence + room load before $93 commit; "
                "15 vs 16 tick difference is a 1-tick frame-phase alignment of the blocking vblank waits "
                "(classified TIMING_FRAME_PHASE, not padded).",
        "bank13_frame_phase_investigation": {
            "variable": "mg.c74 ($74 obstacle motion counter)",
            "cause": "engine $48 frame counter carries a +2 sampling offset inherited from controlled-entry "
                     "injection/loader sampling; $74 increments once per main-loop tick and gating uses $48&3 in "
                     "$85F4/$8419; mechanics use the engine-authoritative frame counter unchanged",
            "classification": "CAPTURE_ALIGNMENT",
            "action": "not distorted; harness documents sampling offset and reports residual",
        },
    }

    presentation = {
        "schema": "game-ir-presentation/0.21.0",
        "module": "game_ir.presentation.minigame_presentation",
        "chr_blocks": list(block_meta),
        "loader_replay": {
            "D98B": "fixed $D98B-$DA58 PPU stream writer (literal bytes <$80, $80-$EF address set, $FD repeat, "
                    "$FE increment toggle, $FC/$FB repeat blocks, $FF call, $F0-$F7/$F9 tail jump, $FA +$20, $F8 +$8)",
            "DE1C": "fixed $DE1C-$DE4B table $DD59 5-byte entries (bank, src, A, count, attr bit7 carry) -> "
                    "$DEBF nibble-RLE 16-byte CHR block writer (table $DD59 entries 0x1F-0x23 etc)",
            "DF2C": "fixed $DF2C-$DF45 header copy + D98B stream call",
            "D3BD": "fixed $D3BD-$D3E4 palette fill $0D / PPU disable",
            "F229/F272/D3E5/D521/DA5A": "HUD/OAM/text/metasprite init routines (OAM $0200 shadow, $0100 flush buffer)",
            "FA45": "fixed $FA45-$FA94 compressed nametable loader (table $F9FD) - parser declared, validation "
                    "region-selective where not byte-exact",
        },
        "bank_recipes": {
            "9": ["D3BD", "D98B_FIXED:D315", "DE1C:1F", "DE1C:20", "DE1C:21", "DE1C:22", "DE1C:23",
                  "D98B_BANK:9C6C"],
            "10": ["D3BD", "FA45:0F", "DE1C:18", "DE1C:1A", "DE1C:19", "DE1C:1B", "D98B_FIXED:D315",
                   "DF2C:9DE1"],
            "11": ["D3BD", "D98B_FIXED:D315", "DE1C:1D", "DE1C:1C", "DE1C:1E", "FA45:11",
                   "DF2C:A0BE", "D98B_BANK:9AB6"],
            "13": ["D3BD", "D98B_BANK:8001", "FA45:0C", "DE1C:24", "FA45:0D", "D98B_FIXED:D2E4",
                   "DF2C:8C1C"],
            "14": ["D3BD", "DE1C:0C", "D98B_FIXED:D315", "DF2C:B0C3", "DE1C:10", "FA45:25", "DE1C:25"],
        },
        "engine_state_bindings": {
            "scroll": ["scroll.map_col", "scroll.ring_col", "mg.c0f", "scroll.pending", "scroll.boundary"],
            "player": ["player.screen_x", "player.screen_y", "player.world_x", "player.anim_state",
                       "player.anim_index", "player.life_count"],
            "minigame": ["mg.active", "mg.bank", "mg.phase", "mg.ticks", "mg.res_9b"],
            "f004": ["mg.c60", "mg.c61", "secret.anim_tick", "player.life_count", "audio.current_song",
                     "audio.desired_song"],
        },
        "dynamic_updates": {
            "CHR": "DE1C/DEBF bank blocks per mini-game entry; F004 rows via DA5A/DA92 into CHR $0A10/$0200; "
                   "bank9 $8E17 ending streams",
            "NT": "D98B streams ($D315 shared HUD strip, bank-specific $9C6C/$9DE1/$9E04/$9E27/$A0BE/$A0E1/$A104/"
                  "$B0C3/$B0E6/$B109, bank13 $8010/$D2E4/$8C1C, bank9 $9C6C, bank11 $9AB6/$9A...); CDA4 columns",
            "palette": "D3BD fill + D98B stream writes to $3F10-$3F1F and $3F00-$3F0F; capture retains predecessor "
                       "background palette bytes (prehistory, not replayed as reconstruction input)",
            "OAM": "F229/F272/D3E5/$8D33/$8032 bank OAM init tables ($9053 bank11, $9502 bank9, $A59F F004) plus "
                   "engine state sprite composition",
        },
        "validation_scope": "Written CHR regions for DE1C loads validated byte-exact against MesenCE checkpoints; "
                            "palette/NT written-stream regions compared bytewise; dynamic per-frame pixel/NT replay "
                            "beyond reconstructed snapshots quantified and classified.",
    }

    ext = {
        "base_ir_version": "0.20.0",
        "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.21.0",
        "minigames": mg,
        "f004": f004,
        "timing": timing,
        "presentation": presentation,
        "new_tables": [t["id"] for t in tables],
        "new_variable_count": len(new_vars),
        "new_variables": [v["id"] for v in new_vars],
        "evidence_refs": [
            "bank9:$8001-$8F73", "bank10:$8001-$8F4C", "bank11:$8001-$93C3",
            "bank13:$8013-$8D0E", "bank14:$8001-$99A5", "fixed:$D0C8-$D14E",
            "fixed:$D98B-$DA58", "fixed:$DD59-$DF2B", "fixed:$E142-$E382", "fixed:$F004-$F01B",
            "fixed:$F200-$F269",
        ],
    }
    ir["extensions"]["phase44_47"] = ext

    unresolved = ir.setdefault("unresolved", [])
    existing_uids = {u.get("id") for u in unresolved if isinstance(u, dict)}
    for uid, desc, impact, cls in [
        ("phase44_47.bank9_unsynced_prelude",
         "Bank 9's 60-iteration prelude loop ($80DB-$80E4) has no vblank wait; its frame duration depends on CPU "
         "cycle cost of $8A7D/$CDA4. Engine models it with a calibrated iteration rate (CPU_TIMING_APPROX).",
         "Prelude duration within ~1 tick of MesenCE; not cycle-exact.", "ACCEPTED_LIMITATION"),
        ("phase44_47.minigame_pixel_replay",
         "ROM-derived CHR/NT/palette/OAM snapshots and F004 screen replay are integrated; exact per-frame pixel "
         "replay for all dynamic mini-game scenes remains partially quantified.",
         "Pixel comparisons report exact vs quantal residual per capture.", "ACCEPTED_LIMITATION"),
        ("phase44_47.f004_gameover_input_wait",
         "F004 lives==0 game-over path waits for controller input ($0D != 0); no dedicated emulator capture was "
         "produced in this phase for the lives==0 entry.",
         "State machine implemented from ROM static analysis; live-input path classified STATIC_VALIDATED.",
         "ACCEPTED_LIMITATION"),
    ]:
        if uid not in existing_uids:
            unresolved.append({"id": uid, "description": desc, "classification": cls, "impact": impact})

    C.write_json(PKG / "game_ir.json", ir)
    (PKG / "schema").mkdir(parents=True, exist_ok=True)
    src_schema = C.REPO_ROOT / "src/game_ir/schema/game-ir-0.21.schema.json"
    if src_schema.is_file():
        shutil.copy2(src_schema, PKG / "schema/game-ir-0.21.schema.json")
    (PKG / "reconstructed").mkdir(parents=True, exist_ok=True)
    C.write_json(PKG / "reconstructed/minigames.json", {
        "schema": "rom-inspector-phase44-47-minigames/1", "ir_version": "0.21.0", "minigames": mg,
    })
    C.write_json(PKG / "reconstructed/f004.json", {
        "schema": "rom-inspector-phase44-47-f004/1", "ir_version": "0.21.0", "f004": f004,
    })
    C.write_json(PKG / "reconstructed/presentation.json", {
        "schema": "rom-inspector-phase44-47-presentation/1", "ir_version": "0.21.0", "presentation": presentation,
    })
    print("built v0.21.0 IR:", C.sha256_file(PKG / "game_ir.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
