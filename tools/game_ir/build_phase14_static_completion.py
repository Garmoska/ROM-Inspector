"""Phase 14 Stage A -- static completion builders (ROM-only, deterministic).

Builds:
  * output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json
  * output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json
  * output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json

All semantic statements are decoded from the original ROM (SHA-256 verified) or
read-only cross-checked against preserved Phase 13 natural-input captures.
No file outside output/semantic-model-v2/phase-14/ is written.

Run from the repository root:
    python tools/game_ir/build_phase14_static_completion.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from rom_inspector import phase13_analysis as pa  # noqa: E402
from rom_inspector import room_extraction as rx  # noqa: E402

MODULE_IDENTITY = "tools/game_ir/build_phase14_static_completion.py"
MODULE_VERSION = "1.0.0"
OUT_DIR = ROOT / "output/semantic-model-v2/phase-14/evidence"
P13_STATIC = ROOT / "output/semantic-model-v2/phase-13-static"
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
FIXED = 15

_BANKS: list[bytes] = []


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def rb(bank: int, cpu: int, n: int = 1) -> bytes:
    return rx.bank_read(_BANKS, bank, cpu, n)


def rb_int(bank: int, cpu: int, n: int = 1) -> int:
    return int.from_bytes(rb(bank, cpu, n), "little")


def prov(bank: int, cpu: int, length: int = 1) -> dict[str, Any]:
    if bank == FIXED:
        prg = 15 * 0x4000 + (cpu - 0xC000)
        bank_window = "$C000-$FFFF (fixed)"
    else:
        prg = bank * 0x4000 + (cpu - 0x8000)
        bank_window = "$8000-$BFFF (switchable, mapped via $C00A/$C00B/$C00C-$C018)"
    return {
        "bank": bank,
        "cpu_address": f"${cpu:04X}",
        "cpu_address_int": cpu,
        "window": bank_window,
        "prg_offset": prg,
        "prg_offset_hex": f"0x{prg:05X}",
        "rom_file_offset": prg + 16,
        "rom_file_offset_hex": f"0x{prg + 16:05X}",
        "length": length,
    }


def disasm(bank: int, start: int, end: int) -> list[dict[str, Any]]:
    return pa.disasm_list(_BANKS, bank, start, end)


def s8(v: int) -> int:
    return v - 256 if v >= 128 else v


def check(checks: list[dict[str, Any]], name: str, ok: bool, detail: Any = None) -> None:
    checks.append({"name": name, "ok": bool(ok), **({"detail": detail} if detail is not None else {})})


def scan_call_sites(pattern: bytes) -> list[tuple[int, int]]:
    out = []
    for bank in range(16):
        data = _BANKS[bank]
        base = 0xC000 if bank == FIXED else 0x8000
        idx = 0
        while True:
            j = data.find(pattern, idx)
            if j < 0:
                break
            out.append((bank, base + j))
            idx = j + 1
    return out


def load_ndjson(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# 1. $B43F branch-level OAM/RNG ledger
# ---------------------------------------------------------------------------

B43F_DRAW_GUARDS = {
    "D7DD": {
        "entry_guard": "$15 == 0 or $15 >= 0xEF -> return (0 sprites, 0 cursor change)",
        "screen_clip": "$1E/$1F = 16-bit screen x; high==0 normal; high==0xFF and low>=0xF8 right-edge partial; otherwise return",
        "emitted_sprites": "4 normal; 2 partial (high==0 & low>=0xF8, or high==0xFF & low>=0xF8)",
        "cursor_bytes": "16 normal; 8 partial; 0 suppressed",
        "tiles": "column 0: A (top), A+2 (bottom); column 1: A+1 (top), A+3 (bottom); attr=$32 on all 4",
    },
    "D85A": {
        "entry_guard": "$15 == 0 or $15 >= 0xEF -> return (0 sprites, 0 cursor change)",
        "screen_clip": "identical to $D7DD",
        "emitted_sprites": "4 normal; 2 partial",
        "cursor_bytes": "16 normal; 8 partial; 0 suppressed",
        "tiles": "column 0: A+1 (top), A+3 (bottom); column 1: A (top), A+2 (bottom); attr=$32 on all 4",
    },
}


def build_b43f_ledger(checks: list[dict[str, Any]]) -> dict[str, Any]:
    start, end = 0xB43F, 0xB7E1
    ins = disasm(0, start, end)
    # Verify call-site inventory inside the routine range.
    jsr_targets = sorted({i["operand"] for i in ins if i["mnemonic"] == "JSR"})
    check(checks, "b43f_jsr_target_set",
          jsr_targets == sorted(["$D7DD", "$D85A", "$FC9E", "$F98D", "$D0C8", "$F328"]),
          jsr_targets)
    rng_sites = [i["cpu"] for i in ins if i["mnemonic"] == "JSR" and i["operand"] == "$FC9E"]
    check(checks, "b43f_rng_sites", rng_sites == ["$B513", "$B542", "$B549", "$B574"], rng_sites)
    for site in ("$B513", "$B542", "$B549", "$B574"):
        addr = int(site[1:], 16)
        check(checks, f"b43f_rng_bytes_{site}", rb(0, addr, 3) == bytes([0x20, 0x9E, 0xFC]), rb(0, addr, 3).hex())
    # Tables.
    b39e = [rb_int(0, 0xB39E + 2 * i, 2) for i in range(30)]
    check(checks, "b39e_30_pointers", len(b39e) == 30 and b39e[0] == 0xB344 and b39e[14] == 0xB398
          and b39e[15] == 0xB398 and b39e[29] == 0xB344, [hex(x) for x in b39e])
    nest_descs = []
    for d in range(15):
        addr = 0xB344 + 6 * d
        b = list(rb(0, addr, 6))
        nest_descs.append({"index": d, "cpu": f"${addr:04X}", "bytes": b, "x_offset": b[0],
                           "draws": [
                               {"tile": "0x60", "world_x": 0x065C + b[0], "y": b[1]},
                               {"tile": "0x60", "world_x": 0x065C + b[0] + b[2], "y": b[3]},
                               {"tile": "0x60", "world_x": 0x065C + b[0] + b[2] + b[4], "y": b[5]},
                           ]})
    b3da = list(rb(0, 0xB3DA, 8))
    check(checks, "b3da_8_bytes", b3da == [1, 3, 1, 3, 7, 1, 7, 3], b3da)
    stage_rows = []
    for s in range(1, 31):
        addr = 0xB3E2 + 3 * s
        mode, xb, yb = rb(0, addr, 3)
        if mode == 0:
            flash0 = [{"helper": "D7DD", "tile": "0x68", "world_x": 0x064C + xb, "y": yb},
                      {"helper": "D7DD", "tile": "0x64", "world_x": 0x064C + xb - 16, "y": yb}]
            flash1 = [{"helper": "D7DD", "tile": "0x70", "world_x": 0x064C + xb, "y": yb},
                      {"helper": "D7DD", "tile": "0x6C", "world_x": 0x064C + xb - 16, "y": yb + 4}]
        elif mode == 1:
            flash0 = flash1 = [{"helper": "D7DD", "tile": "0x78", "world_x": 0x064C + xb, "y": yb},
                               {"helper": "D7DD", "tile": "0x74", "world_x": 0x064C + xb - 15, "y": yb + 6}]
        else:
            flash0 = [{"helper": "D7DD", "tile": "0x7C", "world_x": 0x064C + xb, "y": yb},
                      {"helper": "D7DD", "tile": "0xCF", "world_x": 0x064C + xb - 3, "y": yb + 0x10}]
            flash1 = [{"helper": "D7DD", "tile": "0x8E", "world_x": 0x064C + xb, "y": yb},
                      {"helper": "D7DD", "tile": "0xD3", "world_x": 0x064C + xb - 3, "y": yb + 0x10}]
        didx = (s - 1) if s <= 15 else (30 - s)
        assert b39e[s - 1] == 0xB344 + 6 * didx
        stage_rows.append({
            "stage": s,
            "stage_hex": f"0x{s:02X}",
            "table_entry_cpu": f"${addr:04X}",
            "table_entry_bytes": [mode, xb, yb],
            "mode": mode,
            "egg_cluster_x_world_base": 0x064C + xb,
            "egg_cluster_y": yb,
            "egg_cluster_draws_timer_nonzero": flash1,
            "egg_cluster_draws_timer_zero": flash0,
            "nest_descriptor_index": didx,
            "nest_descriptor_cpu": f"${0xB344 + 6 * didx:04X}",
            "nest_draws": nest_descs[didx]["draws"],
            "nominal_draw_calls": 5,
            "nominal_sprites": 20,
            "nominal_cursor_bytes": 80,
        })
    check(checks, "b3e2_stage1_and_30", rb(0, 0xB3E2 + 3, 3) == bytes([2, 0x0D, 0x34])
          and rb(0, 0xB3E2 + 90, 3) == bytes([2, 0x0D, 0x34]), "symmetric stage table")
    b7e2_pairs = []
    for idx in range(4):
        dxb, dyb = rb(0, 0xB7E2 + 2 * idx, 2)
        b7e2_pairs.append({
            "index_0523": idx + 1, "cpu": f"${0xB7E2 + 2 * idx:04X}", "raw": [dxb, dyb],
            "dx": (dxb << 1) & 0xFF if dxb < 128 else ((dxb << 1) & 0xFF) - 256,
            "dx_byte": (dxb << 1) & 0xFF, "dy_byte": (dyb << 1) & 0xFF,
        })
    check(checks, "b7e2_reachable_pairs",
          [(p["dx_byte"], p["dy_byte"]) for p in b7e2_pairs] == [(0xFA, 4), (0xFC, 4), (0xFE, 6), (0, 8)],
          b7e2_pairs)

    branch_nodes = [
        {
            "id": "B43F-N01", "range": "$B43F-$B445", "condition": "$9D >= 5 (world_x_hi >= 5)",
            "taken": "$B448", "not_taken": "JMP $F4AF (handler returns immediately; no OAM/RNG/state/scratch effect)",
            "effects": [], "draw_calls": [], "rng_calls": [],
            "provenance": [prov(0, 0xB43F, 7)],
        },
        {
            "id": "B43F-N02", "range": "$B448-$B45F",
            "condition": "inventory scan Y=3..1 over $0596,Y = $0599,$0598,$0597 for value 0x30 or 0x31 (dragon egg records 48/49); X=1 if found else 0; $0527 = X EOR $0526",
            "effects": ["$0527 = (egg present ? 1 : 0) XOR $0526"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB448, 0x18)],
        },
        {
            "id": "B43F-N03", "range": "$B462-$B473",
            "condition": "gate: ($9D > 6) OR ($9D == 6 AND $9C >= 0x70)  [world_x >= 0x0670]",
            "taken": "$0526 = 1; $0527 = 1 (latch: nest permanently complete)",
            "not_taken": "keep $0527 computed in N02",
            "effects": ["$0526 = 1", "$0527 = 1"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB462, 0x12)],
        },
        {
            "id": "B43F-N04", "range": "$B476-$B480",
            "condition": "$0517 == 0 (descriptor not yet copied / first active frame)",
            "effects": ["$051F = 1", "$0520 = 1"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB476, 0x0B)],
        },
        {
            "id": "B43F-N05", "range": "$B483-$B4D2",
            "condition": "$0527 != 0 (static / completed branch)",
            "effects": ["draws static 3-call display at world x $0672, $0674, $0678; no stage/trigger/RNG/state updates; returns via $B7DF -> $F4AF"],
            "draw_calls": [
                {"helper": "D7DD", "tile": "0x60", "world_x": 0x0672, "y": 0x42, "attr": "0x03"},
                {"helper": "D85A", "tile": "0x7C", "world_x": 0x0674, "y": 0x50, "attr": "0x43"},
                {"helper": "D85A", "tile": "0xCF", "world_x": 0x0678, "y": 0x60, "attr": "0x43"},
            ],
            "rng_calls": [],
            "nominal_sprites": 12, "nominal_cursor_bytes": 48,
            "provenance": [prov(0, 0xB483, 0x50)],
        },
        {
            "id": "B43F-N06", "range": "$B4D5-$B4EB",
            "condition": "$0527 == 0 AND $9D == 6 AND $9C >= 0x10 (cave region)",
            "taken": "if $051F == 2 -> $B4FB (stage held at 2); else INC $051F -> $B4FB",
            "effects": ["$051F increment (no frame-mask gating, no clamp)"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB4D5, 0x17)],
        },
        {
            "id": "B43F-N07", "range": "$B4EE-$B4F8",
            "condition": "$0527 == 0 AND NOT cave: ($48 AND $0520) == 0 ?",
            "taken_true": "INC $051F -> $B4FB (trigger block runs)",
            "taken_false": "JMP $B585 directly (render only; skips trigger block incl. RNG)",
            "effects": ["$051F increment when ($48 & $0520)==0"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB4EE, 0x0E)],
        },
        {
            "id": "B43F-N08", "range": "$B4FB-$B4FE",
            "condition": "$0523 != 0 -> JMP $B56D (skips stage 0x0D and 0x02 triggers; still checks stage 0x1F at $B56D)",
            "effects": [], "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB4FB, 4)],
        },
        {
            "id": "B43F-N09", "range": "$B500-$B527",
            "condition": "$0523 == 0 AND $051F == 0x0D AND NOT ($9D == 6 AND $9C >= 0x40)",
            "effects": ["1 RNG call JSR $FC9E; $0523 = 1 + (A & 1) (1 or 2); $0524 = 4; $0521 = $F0; $0522 = $64; JSR $F98D(4) (SFX 4)"],
            "note": "if $051F == 0x0D and ($9D == 6 AND $9C >= 0x40): jumps to $B52A (stage != 2 -> $B56D -> render); no RNG/SFX/state",
            "draw_calls": [], "rng_calls": [{"site": "$B513", "calls": 1, "consumed_result": "bit0 selects $0523 = 1 or 2"}],
            "provenance": [prov(0, 0xB500, 0x28)],
        },
        {
            "id": "B43F-N10", "range": "$B52A-$B56A",
            "condition": "$0523 == 0 AND $051F == 0x02",
            "cave_gate": "($9D == 6 AND $9C >= 0x40): NO RNG; $0523 = 4; $051F = 0x1E; $0524 = 4; $0521 = $F8; $0522 = $3C; JSR $F98D(4)",
            "rng_retry": "otherwise: RNG#1 ($B542); if (A & 1) == 1 -> $B56D (stage stays 2; $0523 unchanged; no second call); if (A & 1) == 0 -> RNG#2 ($B549); $0523 = 3 + (A & 1) (3 or 4); $051F = 0x1E; $0524 = 4; $0521 = $F8; $0522 = $3C; JSR $F98D(4)",
            "effects": ["$0523", "$051F", "$0524", "$0521", "$0522", "SFX 4"],
            "draw_calls": [],
            "rng_calls": [
                {"site": "$B542", "calls": "1..2 (first always; second only if first low bit == 0)", "second_site": "$B549"},
            ],
            "provenance": [prov(0, 0xB52A, 0x41)],
        },
        {
            "id": "B43F-N11", "range": "$B56D-$B583",
            "condition": "$051F == 0x1F",
            "effects": ["1 RNG call JSR $FC9E; Y = A & 7; $0520 = $B3DA[Y]; $051F = 1"],
            "draw_calls": [], "rng_calls": [{"site": "$B574", "calls": 1, "consumed_result": "A & 7 indexes $B3DA (masks 1,3,7)"}],
            "provenance": [prov(0, 0xB56D, 0x17)],
        },
        {
            "id": "B43F-N12", "range": "$B585-$B5D7",
            "condition": "render prefix (reached from normal flow; skipped when $0527 != 0)",
            "effects": [
                "descriptor = $B39E[$051F-1] -> copy 6 bytes to $0517-$051C (Y=5..0 loop)",
                "if $9D == 6: $0520 = ($9C >= 0x20) ? 1 : $B3DA[$0A & 1] (reads RNG state byte $0A without consuming)",
                "if $0524 != 0 AND ($48 & 3) == 0: DEC $0524",
            ],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB585, 0x53)],
        },
        {
            "id": "B43F-N13", "range": "$B5D8-$B6C4",
            "condition": "render egg cluster for stage $051F (mode from $B3E2[$051F*3]); depends on $0524 != 0",
            "effects": ["screen x base = $064C + table_byte1 - camera($03BC:$03BB); $0528 = table_byte2; 2 x JSR $D7DD with tile/y pairs from stage table"],
            "draw_calls": "2 calls per frame (tiles depend on mode and $0524); each $D7DD nominal 4 sprites / 16 bytes (2/+8 right-edge partial, 0/+0 suppressed)",
            "rng_calls": [], "provenance": [prov(0, 0xB5D8, 0xED)],
        },
        {
            "id": "B43F-N14", "range": "$B6C7-$B721",
            "condition": "always in render path",
            "effects": ["$60/$61 = $065C - camera; $051D/$051E = $60/$61 + $0517; 3 x JSR $D7DD tile $60 at world x $065C+desc[0], +desc[2], +desc[2]+desc[4] and y desc[1], desc[3], desc[5]"],
            "draw_calls": "3 calls per frame; each nominal 4 sprites / 16 bytes",
            "rng_calls": [], "provenance": [prov(0, 0xB6C7, 0x5B)],
        },
        {
            "id": "B43F-N15", "range": "$B724-$B729",
            "condition": "$0523 == 0 -> JMP $B7DF -> $F4AF (return)",
            "effects": [], "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB724, 6)],
        },
        {
            "id": "B43F-N16", "range": "$B72C-$B766",
            "condition": "$0523 != 0 (falling egg active)",
            "effects": [
                "attr $32 = 1 or $41 when ($48 & 2) != 0",
                "screen x = ($065C - camera - 0x100) + $0521 (16-bit); world x = $055C + $0521",
                "Y = $0522",
                "($48 & 2) != 0 ? JSR $D85A : JSR $D7DD with A=$93",
            ],
            "draw_calls": "1 call per frame; nominal 4 sprites / 16 bytes (2/+8 partial, 0/+0 suppressed)",
            "rng_calls": [], "provenance": [prov(0, 0xB72C, 0x3B)],
        },
        {
            "id": "B43F-N17", "range": "$B766, $B7A6-$B7B6",
            "condition": "$0525 != 0 (hit-stun active; skips overlap test)",
            "effects": ["JSR $D0C8(5); DEC $0525; $D0=$FF; $D1=$FF; $CF=$1E"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB766, 5), prov(0, 0xB7A6, 0x11)],
        },
        {
            "id": "B43F-N18", "range": "$B76B-$B78C",
            "condition": "$0525 == 0 AND $1F == 0 AND dx in [-20..11] AND dy in [-44..-1] AND $AA == 0",
            "dx": "dx = $1E - $A2 (egg screen x low - player screen x low); pass iff (dx < 0x0C) or (dx >= 0xEC)",
            "dy": "dy = $0522 - $A3; pass iff (dy >= 0xD4) and (dy < 0xF8)",
            "effects": ["overlap test only"], "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB76B, 0x22)],
        },
        {
            "id": "B43F-N19", "range": "$B78E-$B7A3",
            "condition": "overlap hit (N18 passed)",
            "effects": ["$A6 = $FF", "JSR $D0C8(5) (may set $A5/$A6 = $1C when $AC!=0 and $03D3!=0 and $03CC==0; else 5)", "$AB = $F0", "$0525 = $0F", "$03CC = $0F", "JSR $F328(0x0F) -> meter $F3 += 15 (saturates at >=0x60 -> $AA=1, $F3=0x5F, $F5=0x64)"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB78E, 0x16)],
            "then": "falls through to $B7A6 (N17): JSR $D0C8(5), DEC $0525 (0x0F -> 0x0E), $D0=$D1=$FF, $CF=$1E",
        },
        {
            "id": "B43F-N20", "range": "$B7B8-$B7DC",
            "condition": "$0523 != 0 (after optional hit handling)",
            "effects": ["Y = ($0523-1)*2; $0521 += 2*$B7E2[Y]; $0522 += 2*$B7E2[Y+1]; if $0522 >= 0xC0 -> $0523 = 0"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB7B8, 0x25)],
        },
        {
            "id": "B43F-N21", "range": "$B7DF", "condition": "end of handler",
            "effects": ["JMP $F4AF (return to script dispatcher $F48A)"],
            "draw_calls": [], "rng_calls": [], "provenance": [prov(0, 0xB7DF, 3)],
        },
    ]
    # Guard/flag checks against ROM bytes.
    check(checks, "b43f_skip_gate_bytes", rb(0, 0xB43F, 7) == bytes([0xA5, 0x9D, 0xC9, 0x05, 0xB0, 0x03, 0x4C]))
    check(checks, "b43f_0526_gate_bytes", rb(0, 0xB46E, 6) == bytes([0xA9, 0x01, 0x8D, 0x27, 0x05, 0x8D]))
    check(checks, "b43f_sfx4_bytes", rb(0, 0xB568, 5) == bytes([0xA9, 0x04, 0x20, 0x8D, 0xF9]), rb(0, 0xB568, 5).hex())
    check(checks, "b43f_f328_bytes", rb(0, 0xB7A0, 6) == bytes([0x8D, 0xCC, 0x03, 0x20, 0x28, 0xF3]))

    runtime_evidence = {
        "available_captures": ["output/semantic-model-v2/phase-13-static/runtime/d3_run1..3 (room 0x2E frames 7015-7299)"],
        "d3_room_2e_frames": 285,
        "d3_room_2e_9D_values": {"1": 30, "2": 255},
        "observation": "In all captured room 0x2E frames $9D < 5, so $B43F takes the entry skip ($B445 JMP $F4AF). Captured $0517-$052E stayed 0 for all 285 frames, consistent with the room-entry clear ($8782) and zero handler writes.",
        "active_branch_runtime_status": "NOT_EXERCISED in existing captures; static-only. Dedicated natural-input D4 capture (walk right in room 0x2E to $9D >= 5) planned for Stage D.",
    }
    return {
        "schema": "rom-inspector-phase14-b43f-branch-ledger/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_REL, "sha256": ROM_SHA, "size": 262160},
        "routine": {
            "bank": 0, "entry_cpu": "$B43F", "range": "$B43F-$B7E1",
            "role": "room-script handler dragon_egg_lair_effect (room 0x2E stream order 15, last)",
            "dispatcher": "fixed $F482/$F48A room-script stream; room 0x2E header stream $B6C1 (bank 1)",
            "entry_skip": "$9D < 5 -> JMP $F4AF",
        },
        "field_definitions": {
            "$0517_$051C": "6-byte nest descriptor copied each render frame from $B39E[$051F-1]; $0517 also gates first-frame init (zero -> stage 1, mask 1)",
            "$0518_$051C_layout": "byte0 x offset, byte1 y1, byte2 dx1, byte3 y2, byte4 dx2, byte5 y3 ($0517=$0517+0 ...)",
            "$051D_$051E": "16-bit screen x = ($065C - camera) + $0517 (world x base of nest)",
            "$051F": "animation stage 1..0x1E (30 values); transient 0x1F resets to 1 same frame",
            "$0520": "frame mask for stage increment ($48 & $0520 == 0 advances stage); values 1,3,7",
            "$0521": "falling egg x offset (from $064C-equivalent base; screen x = $065C - camera - 0x100 + $0521)",
            "$0522": "falling egg screen y; >= 0xC0 deactivates ($0523=0)",
            "$0523": "falling egg state: 0 inactive; 1..4 active (RNG-selected, selects $B7E2 pair index 0..3)",
            "$0524": "flash/alternate timer: counts down every 4th frame ($48 & 3 == 0); selects alternate tile set when nonzero",
            "$0525": "hit-stun counter: 0 = overlap enabled; loaded 0x0F on hit; decremented each frame with D0C8(5) and velocity force",
            "$0526": "nest completion latch: set to 1 by gate (world_x >= 0x0670); never cleared by $B43F",
            "$0527": "effective completion flag = (egg in inventory ? 1 : 0) XOR $0526; nonzero -> static completion branch",
            "$0528": "egg-cluster screen y from $B3E2 table byte2",
        },
        "tables": {
            "$B39E": {"provenance": prov(0, 0xB39E, 60), "count": 30, "format": "16-bit LE pointers to $B344+6*d (palindromic: stages 1..15 -> d=0..14; stages 16..30 -> d=14..0)", "pointers": [f"${p:04X}" for p in b39e], "unique_descriptors": 15},
            "$B344_descriptors": {"provenance": prov(0, 0xB344, 90), "stride": 6, "fields": ["x_offset", "y1", "dx1", "y2", "dx2", "y3"], "entries": nest_descs},
            "$B3DA": {"provenance": prov(0, 0xB3DA, 8), "bytes": b3da, "semantics": "stage-increment mask selected by RNG result & 7 at stage 0x1F; also selected by RNG-state byte $0A & 1 in cave region x<0x20"},
            "$B3E2": {"provenance": prov(0, 0xB3E2, 93), "entry_format": "[mode, x_offset, y]", "index": "stage * 3 (entry 0 unused = ff ff ff)", "reachable_entries": 30, "entries": [{"stage": s, "bytes": rb(0, 0xB3E2 + 3 * s, 3).hex(" ")} for s in range(1, 31)]},
            "$B7E2": {"provenance": prov(0, 0xB7E2, 32), "reachable_pairs": 4, "note": "only pairs 0..3 are reachable because $0523 is only ever 1..4; remaining bytes belong to adjacent data/other routine", "pairs": b7e2_pairs},
        },
        "draw_helpers": B43F_DRAW_GUARDS,
        "rng_law": {
            "routine": "$FC9E (fixed bank 15): 24-bit LFSR over $0A/$0B/$0C, returns A = new $0B EOR $0C",
            "max_calls_per_frame_from_B43F": 2,
            "ordering": "trigger RNG calls run inside the handler BEFORE that frame's rendering; changed $0523/$051F/$0520/$0524 affect the same frame's draw sequence",
            "cases": [
                {"stage": "0x0D entered", "calls": 1, "site": "$B513", "gated_by": "not ($9D==6 and $9C>=0x40)"},
                {"stage": "0x02 held/entered", "calls": "1 (first result odd) or 2 (first result even)", "sites": ["$B542", "$B549"], "gated_by": "not ($9D==6 and $9C>=0x40); cave case 0 calls"},
                {"stage": "0x1F", "calls": 1, "site": "$B574"},
            ],
            "non_consuming_rng_state_reads": ["$0A at $B5BF (cave $9C<0x20: $0520 = $B3DA[$0A & 1])"],
            "non_rng_frame_parity": ["($48 & $0520) gate at $B4EE controls stage advance in non-cave region", "($48 & 2) selects D85A vs D7DD and attr for falling egg", "($48 & 3)==0 decrements $0524"],
        },
        "state_machine": {
            "stage_transitions": [
                "non-cave: on frames with ($48 & $0520)==0 -> INC $051F, then trigger block; on other frames stage unchanged and trigger block skipped",
                "cave ($9D==6 and $9C>=0x10): every frame -> if $051F != 2 INC $051F; then trigger block (no $48 mask)",
                "stage 0x0D trigger -> stage unchanged; sets $0523=1..2, $0524=4, $0521=$F0, $0522=$64, SFX4 (unless cave x>=0x40)",
                "stage 0x02 trigger -> RNG retry loop while odd; on even -> stage=0x1E, $0523=3..4, $0524=4, $0521=$F8, $0522=$3C, SFX4 (or deterministic $0523=4/stage=0x1E in cave x>=0x40)",
                "stage 0x1F -> 1 RNG, $0520=$B3DA[r&7], stage=1",
                "$0523 moves: starts at 0; set by stage 0x0D/0x02/cave triggers; cleared to 0 when $0522 >= 0xC0",
                "$0525: 0 -> 0x0F on hit, decremented each frame while nonzero; decrements occur in the same frame after the hit test",
            ],
            "reachable_stage_values": "1..0x1F (0x1F exists only transiently within a frame and is reset to 1 by $B56D before rendering)",
        },
        "branch_nodes": branch_nodes,
        "stage_table": stage_rows,
        "cursor_accounting": {
            "D7DD_D85A": {"nominal_sprites_per_call": 4, "nominal_cursor_bytes_per_call": 16, "partial_right_edge_sprites": 2, "partial_cursor_bytes": 8, "suppressed_cursor_bytes": 0,
                          "suppression_preconditions": "$15 == 0 or $15 >= 0xEF; or screen x high not in {0, 0xFF} ; or high==0xFF and low < 0xF8"},
            "normal_path_calls": "5 (2 egg cluster + 3 nest) + optional 1 falling egg when $0523 != 0",
            "normal_path_nominal": {"draw_calls": 5, "sprites": 20, "cursor_bytes": 80, "with_falling_egg": {"draw_calls": 6, "sprites": 24, "cursor_bytes": 96}},
            "completion_path": {"draw_calls": 3, "nominal_sprites": 12, "nominal_cursor_bytes": 48},
            "formula": "cursor_delta = sum over calls of f(helper, screen_x_16, cursor_before_call), where f returns 16/8/0 bytes as above",
        },
        "effects": {
            "scratch_writes": ["$0517-$051C (descriptor copy)", "$051D-$051E", "$051F", "$0520", "$0521", "$0522", "$0523", "$0524", "$0525", "$0526", "$0527", "$0528"],
            "zero_page_scratch": ["$0A (read only)", "$1C/$1D (table pointer)", "$1E/$1F (screen x)", "$32 (attr)", "$48 (frame counter read)", "$60/$61 (camera-relative base)", "$A2/$A3 (player screen x/y read)", "$AA (player mode read)"],
            "player_effects": ["on hit only: $A6=$FF; JSR D0C8(5) possibly sets $A5/$A6=$1C or 5; $AB=$F0; $0525=$0F; $03CC=$0F; JSR F328(+15) -> $F3 increment/saturation ($AA=1, $F3=$5F, $F5=$64 when reaching 0x60); second D0C8(5); $D0=$D1=$FF; $CF=$1E"],
            "audio_effects": ["SFX 4 via JSR $F98D(A=4) at $B56A on stage 0x0D/0x02 triggers (outside cave-gated cases)"],
            "room_script_position": "room 0x2E stream order 15 (last handler); no later script handler in the same frame",
            "next_frame_effects": "RNG calls advance $0A-$0C; next frame's T02 handlers in room 0x2E that call $FC9E (h5 $9625, h8 helper $9AAE) and any other RNG consumers observe the advanced state",
            "same_frame_post_script": "cursor $15 after B43F affects subsequent same-frame draws: odd-frame $FC11->bank3 $B8ED (when $076F!=0 and $8E==0); item-use/queue processing $8AA4 may draw/consume RNG via item-use handlers; next frame NMI resets $15=$48",
            "shared_scratch_overlap": "B43F uses $0517-$0528; $0529-$052E untouched; room 0x2E stream has no other $0517-$052E writer; room entry clears $0517-$052E ($8782)",
        },
        "verification_checks": [],
        "runtime_evidence": runtime_evidence,
        "unresolved_or_bounded": [
            "Active animation branches of $B43F are not exercised by any existing natural capture (D3 room 0x2E frames all have $9D<5); runtime confirmation requires a new natural-input D4 capture (Stage D). Static accounting is complete and anchored to every ROM call site.",
            "Exact screen-x preconditions for partial/suppressed D7DD/D85A during B43F depend on camera $03BB/$03BC and world coordinates; the per-call rule is fully specified.",
        ],
    }


# ---------------------------------------------------------------------------
# 2. $D63F metasprite descriptor inventory
# ---------------------------------------------------------------------------

def decode_metasprite(ptr: int) -> dict[str, Any]:
    p = ptr
    count = rb(FIXED, p)[0]
    p += 1
    subs = []
    for _ in range(count):
        flags = rb(FIXED, p)[0]
        p += 1
        if flags & 0x20:
            xo, yo = rb(FIXED, p, 2)
            p += 2
            xoff, yoff = s8(xo), s8(yo)
        else:
            xoff, yoff = 0, 0
        if flags & 0x10:
            base_tile = rb(FIXED, p)[0]
            p += 1
            if flags & 0x08:
                tiles = [(base_tile + k) & 0xFF for k in range(4)]
                cols, rows = 2, 2
            else:
                tiles = [base_tile]
                cols, rows = 1, 1
            shape_ptr = None
        else:
            shape_ptr = rb_int(FIXED, p, 2)
            p += 2
            hdr = rb(FIXED, shape_ptr)[0]
            cols, rows = hdr >> 4, hdr & 0x0F
            tiles = list(rb(FIXED, shape_ptr + 1, cols * rows)) if cols and rows else []
        x_step = -8 if flags & 0x40 else 8
        y_step = -8 if flags & 0x80 else 8
        first_x = xoff if x_step > 0 else (-xoff - 8)
        first_y = yoff if y_step > 0 else (-yoff - 8)
        subs.append({
            "flags": flags,
            "flags_hex": f"0x{flags:02X}",
            "v_flip_bit7": bool(flags & 0x80),
            "h_flip_bit6": bool(flags & 0x40),
            "has_xy_offset_bit5": bool(flags & 0x20),
            "compact_tiles_bit4": bool(flags & 0x10),
            "compact_2x2_bit3": bool(flags & 0x08),
            "add_90_to_attr_bit2": bool(flags & 0x04),
            "palette_bits1_0": flags & 0x03,
            "attr_bits_7_6_1_0": flags & 0xC3,
            "attr_hex": f"0x{flags & 0xC3:02X}",
            "x_offset": xoff,
            "y_offset": yoff,
            "x_step": x_step,
            "y_step": y_step,
            "first_sprite_offset_px": {"x": first_x, "y": first_y,
                                       "note": "relative to entry X,Y; steps: next column x += x_step, next row y += y_step; H-flip draws rightmost column first, V-flip bottom row first"},
            "columns": cols,
            "rows": rows,
            "tile_source": "inline" if flags & 0x10 else "shape_pointer",
            "shape_pointer": f"${shape_ptr:04X}" if shape_ptr is not None else None,
            "tiles_row_major": tiles,
            "tiles_hex": [f"0x{t:02X}" for t in tiles],
            "sprites": cols * rows,
        })
    return {"subdescriptor_count": count, "subdescriptors": subs,
            "total_sprites": sum(s["sprites"] for s in subs), "stream_bytes": p - ptr,
            "max_column_offset_px": max((s["first_sprite_offset_px"]["x"] + (s["columns"] - 1) * s["x_step"] for s in subs), default=0),
            "max_row_offset_px": max((s["first_sprite_offset_px"]["y"] + (s["rows"] - 1) * s["y_step"] for s in subs), default=0),
            "min_column_offset_px": min((s["first_sprite_offset_px"]["x"] for s in subs), default=0),
            "min_row_offset_px": min((s["first_sprite_offset_px"]["y"] for s in subs), default=0)}


def build_metasprite_inventory(checks: list[dict[str, Any]]) -> dict[str, Any]:
    table_cpu = 0xE383
    ptrs = [rb_int(FIXED, table_cpu + 2 * i, 2) for i in range(121)]
    check(checks, "d63f_table_121_entries", len(ptrs) == 121 and ptrs[0] == 0xE475 and all(0xC000 <= p <= 0xFFFF for p in ptrs),
          {"first": hex(ptrs[0]), "min": hex(min(ptrs)), "max": hex(max(ptrs))})
    check(checks, "d63f_table_bytes_before_first_descriptor", table_cpu + 2 * 121 == 0xE475)
    descriptors = []
    total_subs = 0
    total_sprites = 0
    max_idx, max_sp = None, -1
    for i, ptr in enumerate(ptrs):
        d = decode_metasprite(ptr)
        total_subs += d["subdescriptor_count"]
        total_sprites += d["total_sprites"]
        if d["total_sprites"] > max_sp:
            max_sp, max_idx = d["total_sprites"], i
        descriptors.append({"index": i, "index_hex": f"0x{i:02X}", "pointer": f"${ptr:04X}", **d})
    by_sprites: dict[str, int] = {}
    for d in descriptors:
        by_sprites[str(d["total_sprites"])] = by_sprites.get(str(d["total_sprites"]), 0) + 1
    bit2_used = [d["index_hex"] for d in descriptors if any(s["add_90_to_attr_bit2"] for s in d["subdescriptors"])]
    flip_used = [d["index_hex"] for d in descriptors if any(s["v_flip_bit7"] or s["h_flip_bit6"] for s in d["subdescriptors"])]
    offset_used = [d["index_hex"] for d in descriptors if any(s["has_xy_offset_bit5"] for s in d["subdescriptors"])]
    shape_src = [d["index_hex"] for d in descriptors if any(s["tile_source"] == "shape_pointer" for s in d["subdescriptors"])]
    # Target descriptors.
    d36 = descriptors[0x36]
    d6a = descriptors[0x6A]
    check(checks, "d63f_desc_0x36", d36["pointer"] == "$E915" and d36["total_sprites"] == 16
          and d36["subdescriptors"][0]["columns"] == 4 and d36["subdescriptors"][0]["rows"] == 4
          and d36["subdescriptors"][0]["tiles_row_major"] == list(range(184, 200)))
    check(checks, "d63f_desc_0x6A", d6a["pointer"] == "$EC8A" and d6a["total_sprites"] == 9
          and d6a["subdescriptors"][0]["columns"] == 3 and d6a["subdescriptors"][0]["rows"] == 3
          and d6a["subdescriptors"][0]["x_offset"] == -16 and d6a["subdescriptors"][0]["y_offset"] == -16
          and d6a["subdescriptors"][0]["tiles_row_major"] == list(range(188, 197)))
    # Call sites.
    call_sites = []
    handler_hint = {
        (0, 0x9588): "bank0 $952E-$95AE animation helper (item handler 12 region; not in target-room streams)",
        (0, 0x9A1D): "bank0 $99FD secret_trigger_99fd",
        (0, 0x9A77): "bank0 $99FD secret_trigger_99fd",
        (0, 0x9AE5): "bank0 $9A7D-$9AEA room-script handler (not in target-room streams)",
        (0, 0xAEBA): "bank0 routine at $AEBA (not in target-room streams)",
        (12, 0x8899): "bank12 routine (not in target rooms)",
        (12, 0x8B11): "bank12 routine (not in target rooms)",
        (12, 0xA22F): "bank12 routine (not in target rooms)",
        (14, 0x85B8): "bank14 routine (not in target rooms)",
    }
    for bank, cpu in scan_call_sites(b"\x20\x3e\xd6"):
        call_sites.append({"bank": bank, "cpu": f"${cpu:04X}", "form": "JSR $D63E (carry forced 0)", "handler": handler_hint.get((bank, cpu), "unknown")})
    for bank, cpu in scan_call_sites(b"\x4c\x3f\xd6"):
        call_sites.append({"bank": bank, "cpu": f"${cpu:04X}", "form": "JMP $D63F (carry from caller)", "handler": "$9B17 wrapper" if (bank, cpu) == (0, 0x9B2E) else "bank12 $8AFC wrapper"})
    for bank, cpu in scan_call_sites(b"\x20\x17\x9b"):
        role = "not in target rooms"
        if (bank, cpu) == (0, 0x99DD):
            role = "room 0x2E handler $99A2 mine_cart_trigger (descriptor 0x36)"
        elif (bank, cpu) == (0, 0x9D83):
            role = "room 0x2F handler $9D1B dynamite_blast_sequence (descriptor 0x6A)"
        elif (bank, cpu) == (0, 0x9AF8):
            role = "bank0 $9AEB-$9AFB room-script handler (descriptor 0x4A; not in target-room streams)"
        call_sites.append({"bank": bank, "cpu": f"${cpu:04X}", "form": "JSR $9B17 wrapper (PHP/preserve carry; world x $42/$43 - camera -> X/$43; A=index; Y=y; JMP $D63F)",
                           "handler": role})
    check(checks, "d63f_wrapper_bytes", rb(0, 0x9B17, 0x18) == bytes([0x08, 0x85, 0x18, 0xA5, 0x42, 0x38, 0xED, 0xBB, 0x03, 0x85, 0x42, 0xA5, 0x43, 0xED, 0xBC, 0x03, 0x85, 0x43, 0xA6, 0x42, 0xA5, 0x18, 0x28, 0x4C]),
          rb(0, 0x9B17, 0x18).hex())
    check(checks, "d63f_entry_bytes", rb(FIXED, 0xD63E, 8) == bytes([0x18, 0x08, 0x86, 0x3E, 0xA6, 0x43, 0xE8, 0xE0]), rb(FIXED, 0xD63E, 8).hex())
    target_calls = {
        "room_0x2E": [{
            "handler": "$99A2", "handler_range": "$99A2-$99FA", "stream_order": 0,
            "call_site": "$99DD (JSR $9B17)", "wrapper": "bank0 $9B17", "descriptor_index": "0x36",
            "setup": "$42=0x68, $43=0x00, Y=0x32, A=0x36, CLC -> $9B17 subtracts camera; entry X=screen_x_low, $43=screen_x_high, Y=0x32",
            "condition": "$A5 != 0x1D (cart is drawn every frame unless riding state $A5==0x1D)",
            "world_position": {"world_x": 0x0068, "world_y": 0x32},
            "screen_x_formula": "0x0068 - ($03BC:$03BB); high byte $FF when camera > 0x68",
            "descriptor": {"index": "0x36", "pointer": "$E915", "sprites": 16, "columns": 4, "rows": 4, "tiles": "0xB8..0xC7", "flags": "0x02 (palette 2, no flips/offsets)"},
            "nominal_cursor_bytes": 64, "clipping": "per-sprite x high byte must be 0x00; full 16-sprite output only when 0x0068..0x0068+0x27 all lie in 0..255; right-edge sprites clipped individually without cursor advance",
        }],
        "room_0x2F": [{
            "handler": "$9D1B", "handler_range": "$9D1B-$9DA6", "stream_order": 9,
            "call_site": "$9D83 (JSR $9B17)", "wrapper": "bank0 $9B17", "descriptor_index": "0x6A",
            "setup": "$42=0xEA, $43=0x05, Y=0x30, A=0x6A, CLC; reached when $0732 state is 2..0x15 (after increment; not 0, 1, 0x16)",
            "condition": "$0732 in [2..0x15]",
            "world_position": {"world_x": 0x05EA, "world_y": 0x30},
            "screen_x_formula": "0x05EA - ($03BC:$03BB)",
            "descriptor": {"index": "0x6A", "pointer": "$EC8A", "sprites": 9, "columns": 3, "rows": 3, "offsets_px": [-16, -16], "tiles": "0xBC..0xC4", "flags": "0x21 (bit5 offset + palette 1)"},
            "nominal_cursor_bytes": 36, "clipping": "per-sprite x high byte must be 0x00; with x_offset -16 the first column is at screen_x-16",
            "other_draw_in_same_handler": {"state": "$0732 == 1", "call": "$D7DD tile $8D at world_x 0x05DC, y=0x2F, attr 1", "nominal_sprites": 4, "nominal_cursor_bytes": 16},
        }],
    }
    runtime_cross_check = {
        "source": "output/semantic-model-v2/phase-13-static/runtime/d3_run1/states.ndjson room 0x2E frames 7015-7299",
        "observed": "player state $A5 in {0,2} (never 0x1D) for all 285 frames -> $99A2 executes the $99DD D63F call every frame; camera $03BB/$03BC in 0x0160..0x0219 -> cart screen x = 0x0068 - camera is negative (0xFF08..0xFE4F); static clipping predicts 0 emitted sprites and 0 cursor change from this call in every captured frame",
        "D63F_cursor_contribution_observed": "not isolated in capture (end-of-frame $15 only); bounded prediction: 0 sprites / 0 bytes",
    }
    return {
        "schema": "rom-inspector-phase14-metasprite-inventory/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_REL, "sha256": ROM_SHA, "size": 262160},
        "routine": {
            "bank": FIXED, "range": "$D63E-$D7BE", "entrys": {"JSR $D63E": "CLC; PHP then falls into $D63F", "JSR/JMP $D63F": "carry flag = $3D mirror-X flag"},
            "call_convention": {
                "A": "descriptor index (0..120)",
                "X": "screen x low byte (stored $3E)",
                "$43": "screen x high byte; allowed only 0xFF, 0x00, 0x01 (code $D642-$D64A increments and compares with 3; other values return immediately)",
                "Y": "screen y byte (stored $3F)",
                "carry": "mirror-X flag ($3D): toggles attr bit6 and negates x step ($39); does not negate x_offset",
                "$16/$17": "pointer to descriptor-pointer table; gameplay value $E383 set at bank0 $817B-$8181 (room entry) and fixed $C1E3-$C1E9; $16/$17 unchanged by target-room handlers",
                "$90": "attribute offset added when flags bit2 set (global zero-page; not written by target-room handlers)",
            },
            "cursor": {
                "register": "$15",
                "increment_bytes_per_sprite": 4,
                "wrap_rule": "after 4 INC X steps, X==0 -> stop emission for the rest of the call and all remaining chained subdescriptors; $15 remains 0",
                "entry_zero_rule": "if $15 == 0 at $D759 -> no sprites emitted; descriptor stream still parsed; cursor stays 0",
                "clipping": "per sprite: computed 16-bit x ($42:$37) high byte $44 must be 0x00; if nonzero, OAM bytes are not written and $15 is NOT advanced; y is 8-bit wrap with no clipping check",
            },
            "descriptor_format": {
                "stream": "byte0 = $41 = number of chained sub-descriptors; each sub-descriptor consumes flags, optional x/y offset bytes, optional compact tile bytes or 2-byte shape pointer; next sub-descriptor starts immediately (inline) or after the 2 pointer bytes",
                "flags_byte": "bit7 V-flip (attr bit7; y_step -8), bit6 H-flip (attr bit6; x_step -8), bit5 has signed x_offset/y_offset bytes, bit4 compact tile base byte B, bit3 (with bit4) 2x2 tiles [B,B+1,B+2,B+3] else 1x1 tile [B], bit2 add $90 to attr, bits1-0 palette (attr bits1-0)",
                "attr_byte": "flags & 0xC3 (+ $90 if bit2 set); written to $0202,X",
                "shape_pointer_format": "first byte: high nibble = columns (x count), low nibble = rows (y count); followed by columns*rows tile bytes in row-major order (columns advance within a row by x_step; rows advance y by y_step)",
                "placement": "first sprite offset = (x_offset, y_offset) when corresponding step positive; when H-flip: x_first = -x_offset - 8 (rightmost column drawn first, then x += -8); when V-flip: y_first = -y_offset - 8 (bottom row drawn first, then y += -8)",
                "oam_layout_per_sprite": {"$0200+X": "y", "$0201+X": "tile", "$0202+X": "attr", "$0203+X": "x low byte"},
            },
        },
        "pointer_table": {"provenance": prov(FIXED, 0xE383, 242), "entry_count": 121, "range": "$E383-$E474", "first_descriptor": "$E475"},
        "descriptors": descriptors,
        "summary": {
            "descriptor_count": 121,
            "subdescriptor_total": total_subs,
            "total_sprites_all_descriptors": total_sprites,
            "sprites_histogram": dict(sorted(by_sprites.items(), key=lambda kv: int(kv[0]))),
            "max_sprites_descriptor": {"index": f"0x{max_idx:02X}", "sprites": max_sp},
            "indices_using_bit2_attr_offset_90": bit2_used,
            "indices_using_flip_bits": flip_used,
            "indices_using_xy_offsets": offset_used,
            "indices_using_out_of_line_shape_pointer": shape_src,
        },
        "call_sites": call_sites,
        "target_room_call_sites": target_calls,
        "interactions": {
            "$99A2": {"calls_D63F": True, "via": "$9B17", "index": "0x36", "when": "$A5 != 0x1D; every frame not riding the mine cart; the call happens BEFORE the cart-ride trigger test ($9C/$9D < 0x87) in the same handler", "shared_zp_read_by_D63F": ["$15", "$16/$17", "$43", "$90", "$3D"], "zp_clobbered_by_D63F": ["$1E/$1F", "$20-$25", "$30", "$32", "$37-$44"]},
            "$9D1B": {"calls_D63F": True, "via": "$9B17", "index": "0x6A", "when": "$0732 in [2..0x15]; draws blast object at world x 0x05EA y 0x30 after the $9754 dynamic-tile updates at $0732 transition to 0x16", "other_draw": "$0732==1: D7DD tile $8D at world x 0x05DC y 0x2F"},
            "$9B17": {"role": "wrapper at bank0 $9B17-$9B2E: PHP; $18=A; $42/$43 -= camera($03BC:$03BB); X=$42; A=$18; PLP; JMP $D63F", "carry_source": "callers execute CLC (target-room callers) or SEC to request mirror-X"},
            "$16/$17": "set to $E383 at bank0 $817B-$8181 (during player/respawn init) and fixed $C1E3-$C1E9 (CHR load); not modified by $99A2/$9D1B",
            "$90": "only read by $D63F when a descriptor flags bit2 is set; target-room descriptors 0x36 and 0x6A do not set bit2",
        },
        "runtime_cross_checks": runtime_cross_check,
        "verification_checks": [],
        "unresolved_or_bounded": [
            "Metasprite appearance (which tiles depict what) is not asserted beyond descriptor structure and tile bytes; sprite counts, cursor increments, clipping and drawing order are fully decoded.",
            "Callers outside the target rooms are inventoried by address only; their room/handler semantics are out of scope for Phase 14.",
            "Runtime cursor attribution for D63F in target rooms remains bounded (cart offscreen in existing captures); dedicated D4 natural capture planned for Stage D.",
        ],
    }


# ---------------------------------------------------------------------------
# 3. Shared scratch memory analysis ($0517-$052E)
# ---------------------------------------------------------------------------

def b9fa_gate(a3: int, b1: int) -> dict[str, Any]:
    a = (a3 + 0xE4) & 0xFF
    reset_03c5 = (a < b1) and (a3 >= 0x24)
    a2 = (a + 0x0A) & 0xFF
    cont = a2 >= b1
    return {"a_after_E4": a, "reset_03C5": reset_03c5, "a_after_0A": a2, "continue_past_BA16": cont}


def build_shared_scratch_analysis(checks: list[dict[str, Any]]) -> dict[str, Any]:
    # Verify room-entry clear routine $8782 bytes and loop range semantics.
    clear_bytes = rb(0, 0x8782, 0x13)
    check(checks, "scratch_clear_8782_bytes",
          clear_bytes[:10] == bytes([0xA2, 0x18, 0xA9, 0x00, 0x9D, 0x16, 0x05, 0xCA, 0xD0, 0xFA]), clear_bytes.hex())
    check(checks, "scratch_clear_8782_clears_0517_052E", 0x0516 + 0x18 == 0x052E and 0x0516 + 0x01 == 0x0517)
    check(checks, "room_load_calls_8782", rb(0, 0x84CF, 3) == bytes([0x20, 0x82, 0x87]))
    check(checks, "respawn_jumps_84CF", rb(0, 0x81B5, 5) == bytes([0xA5, 0x93, 0x4C, 0xCF, 0x84]))
    # Cold-reset RAM clear loop bytes.
    check(checks, "cold_reset_clear_loop_bytes", rb(FIXED, 0xEE87, 0x1A) == bytes(
        [0xAE, 0xFF, 0x07, 0xA0, 0x00, 0x84, 0x1E, 0x84, 0x1F, 0x98, 0x91, 0x1E, 0xC8, 0xD0, 0xFB,
         0xE6, 0x1F, 0xA5, 0x1F, 0xC9, 0x01, 0xF0, 0xF8, 0xC9, 0x08, 0xD0]), rb(FIXED, 0xEE87, 0x1A).hex())
    # Death/respawn path bytes.
    check(checks, "respawn_path_8162", rb(0, 0x8162, 8) == bytes([0xAD, 0xBF, 0x03, 0x85, 0x9C, 0xAD, 0xC0, 0x03]))
    check(checks, "lives_decrement_D365", rb(FIXED, 0xD365, 4) == bytes([0xC6, 0x94, 0xA5, 0x94]))
    check(checks, "game_over_jump_EFC7", rb(FIXED, 0xEFC1, 9) == bytes([0xA5, 0x94, 0xC9, 0xFF, 0xD0, 0x03, 0x4C, 0xC0, 0xEE]))
    check(checks, "nmi_reset_combo_D4D8", rb(FIXED, 0xD4D8, 15) == bytes(
        [0xA5, 0x0D, 0xC9, 0xF0, 0xD0, 0x0B, 0xA9, 0x00, 0x8D, 0x01, 0x20, 0x8D, 0x00, 0x20, 0x4C]))
    init_bytes = rb(0, 0x8001, 0x8130 - 0x8001)
    check(checks, "gate_0738_073B_no_clear_in_8001",
          not any(bytes([0x8D, lo, 0x07]) in init_bytes for lo in (0x38, 0x39, 0x3A, 0x3B)), "no STA $0738-$073B in bank0 $8001-$812F")
    # Verify handler table identities inside target-room handlers.
    check(checks, "B9FA_entry_bytes", rb(8, 0xB9FA, 3) == bytes([0x20, 0xBF, 0xB9]))
    check(checks, "B252_entry_bytes", rb(0, 0xB252, 3) == bytes([0xA5, 0x9D, 0xC9]))
    check(checks, "B129_entry_bytes", rb(0, 0xB129, 3) == bytes([0xA5, 0x9D, 0xC9]))

    # Target room stream usage (read-only from preserved dossiers).
    room_streams = {}
    for name, room in (("room_11.json", "0x11"), ("room_2d.json", "0x2D"), ("room_2e.json", "0x2E"), ("room_2f.json", "0x2F")):
        p = P13_STATIC / "rooms" / name
        d = json.loads(p.read_text(encoding="utf-8"))
        es = d["scripts"]["room_script_stream"]["entries"]
        room_streams[room] = [
            {"order": e["order"], "kind": e["kind"], "handler_cpu": e["handler_cpu"], "handler_bank": e["handler_bank"],
             "parameters": e.get("parameters", {})}
            for e in es
        ]

    # Read-only capture cross-checks.
    capture_checks = []
    def cap_path(run: str) -> Path:
        return P13_STATIC / "runtime" / run / "states.ndjson"
    for run, rooms in (("d1_run1", [0x11]), ("d2_run1", [0x11]), ("d3_run1", [0x11, 0x2D, 0x2E])):
        rows = load_ndjson(cap_path(run))
        for room in rooms:
            sub = [r for r in rows if r.get("0093") == room]
            if not sub:
                continue
            cont = sum(1 for r in sub if b9fa_gate(r.get("00A3", 0), r.get("00B1", 250))["continue_past_BA16"])
            resets = sum(1 for r in sub if b9fa_gate(r.get("00A3", 0), r.get("00B1", 250))["reset_03C5"])
            zero_frames = sum(1 for r in sub if all(r.get(f"{a:04X}", 0) == 0 for a in range(0x0517, 0x052F)))
            capture_checks.append({
                "run": run, "room": f"0x{room:02X}", "frame_range": [sub[0]["f"], sub[-1]["f"]], "frames": len(sub),
                "B9FA_continue_past_gate_frames": cont, "B9FA_03C5_reset_condition_frames": resets,
                "scratch_all_zero_frames": zero_frames,
                "A3_range": [min(r["00A3"] for r in sub), max(r["00A3"] for r in sub)],
                "B1_values_observed": sorted({r.get("00B1") for r in sub}),
            })
    # B252 field decode from D1 capture frames.
    d1 = load_ndjson(cap_path("d1_run1"))
    d1_11 = [r for r in d1 if r.get("0093") == 0x11]
    b252_samples = {}
    for f in (4126, 4140, 4200, 4328, 4363, 4398, 4400):
        r = next((x for x in d1_11 if x["f"] == f), None)
        if not r:
            continue
        slots = []
        for i in range(6):
            b = 0x0517 + 4 * i
            slots.append({
                "slot": i,
                "world_x": r[f"{b:04X}"] | (r[f"{b+1:04X}"] << 8),
                "y": r[f"{b+2:04X}"],
                "anim": r[f"{b+3:04X}"],
            })
        b252_samples[str(f)] = {"slots": slots, "A3": r.get("00A3"), "AA": r.get("00AA"), "F3": r.get("00F3"), "B1": r.get("00B1")}
    check(checks, "d1_room11_entry_scratch_zero", b252_samples["4126"]["slots"] == [{"slot": i, "world_x": 0, "y": 0, "anim": 0} for i in range(6)])
    check(checks, "d1_4140_first_b252_step", [s["world_x"] for s in b252_samples["4140"]["slots"]] == [0x1FE, 0x1FF, 0x200, 0x201, 0x202, 0x203])
    s4363 = b252_samples["4363"]["slots"]
    check(checks, "d1_4363_slot1_matches_phase13_entity1", s4363[1]["world_x"] == 490 and s4363[1]["y"] == 88)
    # D3 room 0x2E: scratch zero & B43F skipped.
    d3 = load_ndjson(cap_path("d3_run1"))
    d3_2e = [r for r in d3 if r.get("0093") == 0x2E]
    check(checks, "d3_room2e_scratch_zero", all(all(r.get(f"{a:04X}", 0) == 0 for a in range(0x0517, 0x052F)) for r in d3_2e))
    check(checks, "d3_room2e_9d_below_5", all(r.get("009D", 0) < 5 for r in d3_2e))
    # D3 room 0x2E $99A2 draw condition and camera.
    cams = [r.get("03BB", 0) | (r.get("03BC", 0) << 8) for r in d3_2e]
    check(checks, "d3_room2e_A5_not_riding", all(r.get("00A5") in (0, 2) for r in d3_2e))

    result = {
        "schema": "rom-inspector-phase14-shared-scratch-analysis/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_REL, "sha256": ROM_SHA, "size": 262160},
        "region": {"start": "$0517", "end": "$052E", "length": 24},
        "summary": {
            "initialization": "Cleared to 0 at every room entry by bank0 $8782 (called from $84CF); also cleared by cold reset ($EE87 loop, pages 0 and 2-7, skipping page 1).",
            "history_dependence": "None across rooms: $8782 zeroes $0517-$052E on every room load (including respawn path $81B7 JMP $84CF and room change $8444 fall-through). Within a room all state evolves deterministically from zero + frame order + RNG.",
            "shared_writers_in_target_rooms": ["$B9FA (bank 8, rooms 0x11 order 2 and 0x2D order 13)", "$B252 (bank 0, room 0x11 order 5)", "$B43F (bank 0, room 0x2E order 15)", "$B129 (bank 0, room 0x2F order 0)"],
            "conflict": "Room 0x11 has two writers with incompatible layouts: $B9FA 3-byte particle slots vs $B252 4-byte entity slots, both over $0517-$052E; $B9FA runs first in stream order each frame. In observed natural captures $B9FA's gate always returns before touching scratch.",
            "phase13_correction": "Phase 13 stated room-change $8444 does not clear $0517-$052E. Static disassembly of bank0 $8782 (called at $84CF, reached by every room load) proves $0517-$052E is zeroed at room entry. D1/D3 captures confirm zeros at room-entry frames.",
        },
        "initialization": {
            "room_entry_clear": {
                "routine_cpu": "$8782", "provenance": prov(0, 0x8782, 0x13),
                "caller": "$84CF (first instruction of room-entry continuation, reached from $8444 room change and from respawn $81B7 JMP $84CF)",
                "code": "LDX #$18; LDA #$00; loop: STA $0516,X; DEX; BNE loop (X = 0x18..0x01 -> addresses $052E..$0517)",
                "clears": "$0517-$052E (24 bytes), exactly",
                "also_writes": {"$B1": "$FA", "$AE": "$00"},
                "not_cleared": "$0516 and below; $03C7/$03C8/$03C9 are reset at $84C2-$84CC only on $8444 path, NOT on respawn JMP $84CF",
            },
            "cold_reset_clear": {
                "routine": "fixed $EE87-$EEA0 (entered via reset vector $EE20 or NMI reset combo $D4D8-$D4E6 JMP $EE20)",
                "behavior": "clears pages 0 and 2..7 (skips page 1); saves/restores $07FE/$07FF",
                "effect_on_scratch": "zeroes $0517-$052E",
                "effect_on_0738_073B": "zeroes (page 7)",
            },
            "new_game_init_8001": {"range": "bank0 $8001-$812F", "clears_scratch": False, "note": "explicit zero list does not include $0517-$052E or $0738-$073B; room load $8444 -> $84CF -> $8782 zeroes scratch afterwards"},
            "respawn_path": {"entry": "$8162 (player mode $AA reaches 0x80)", "scratch": "immediately jumps to $84CF -> $8782 clears $0517-$052E", "flags_0738_073B": "not touched -> preserved"},
            "game_over_path": {"trigger": "fixed $EFC1: if $94 == $FF -> JMP $EEC0", "scratch": "cleared by later room load $8782", "flags_0738_073B": "not touched (no RAM clear on $EEC0 path) -> preserved statically; runtime unverified"},
        },
        "writers_and_readers": {
            "$B9FA": {
                "bank": 8, "range": "$B9FA-$BB1E", "entry_shim": "fixed $FC2B -> bank8 $B9FA (JSR $B9BF first)",
                "role": "water/particle effect (bank8_presentation in Phase 13); gameplay-relevant branches call $F328(1) when $03C5 >= 0x80; $B9BF writes $0582/$0581/$0583/$0584/$0585",
                "layout": [
                    {"field": "slot[i].x", "addr": "$0517+3*i", "i": "0..7", "bytes": 1, "role": "screen x"},
                    {"field": "slot[i].y", "addr": "$0518+3*i", "i": "0..7", "bytes": 1, "role": "screen y; 0 means inactive"},
                    {"field": "slot[i].speed", "addr": "$0519+3*i", "i": "0..7", "bytes": 1, "role": "1 or 2 (from RNG state byte $0C bit1)"},
                ],
                "bytes_used": "$0517-$052E (8 x 3 bytes)",
                "gate": {
                    "code": "$B9FD-$BA16: A=(A3+$E4)&0xFF; if A<$B1 and A3>=$24 -> $03C5=0; A2=(A+$0A)&0xFF; if A2<$B1 -> JMP $F4AF (return before any scratch access)",
                    "uses": ["$A3 (player y)", "$B1 (region value set by $87A5/$87C7; initialized to $FA at room entry; 200/152/78/4 by region)"],
                    "continue_condition": "((($A3+$E4)&0xFF)+$0A)&0xFF >= $B1",
                },
                "writes_scratch_only_when": "gate continues; then: if inventory slots $0599/$0598/$0597 contain 0x14 -> $03C5=0 else INC $03C5; if $03C5==0 and $AA==0 spawn via 2 RNG calls and write selected slot (3-byte layout); active slots update/draw each frame",
                "rng_calls": "0 when gate returns; otherwise up to 2 per frame when $03C5==0 and $AA==0 (slot select $BA81 + spawn params $BA9C); reads RNG state $0C at $BAAA (speed bit) without consuming",
                "uses_rng_state_without_call": ["$0C at $BAAA"],
                "room_presence": {"0x11": "order 2 (before $B252 order 5 and $F9D6 order 6)", "0x2D": "order 13 (last)"},
                "capture_status": "gate continues in 0 of 275 (d1_run1 0x11), 0 of 734 (d2_run1 0x11), 0 of 1598 (d3_run1 0x11), 0 of 1291 (d3_run1 0x2D) frames; $03C5 reset condition true in most frames. Scratch never written by B9FA in these captures.",
            },
            "$B252": {
                "bank": 0, "range": "$B252-$B341", "stream": "room 0x11 order 5",
                "role": "bonus entity group: 6 entities, overlaps add meter +5 via $F328(5); creates the frame-4363/4398 meter events",
                "layout": [
                    {"field": "entity[i].world_x_lo", "addr": "$0517+4*i", "i": "0..5"},
                    {"field": "entity[i].world_x_hi", "addr": "$0518+4*i", "i": "0..5"},
                    {"field": "entity[i].y", "addr": "$0519+4*i", "i": "0..5", "note": "$C8 marker = waiting for RNG respawn; 0 in fresh room is treated as active with special high-byte bump (+2 when hi==0 and lo<0x40)"},
                    {"field": "entity[i].anim", "addr": "$051A+4*i", "i": "0..5", "note": "tile animation counter; bit7 set suppresses overlap test ($B31B BMI skip); set to 0xFB..0xFE on RNG respawn"},
                ],
                "bytes_used": "$0517-$052E (6 x 4 bytes)",
                "initial_state": "at room entry zeros: each entity gets $0518=2 then x += (i-2) -> x = 0x01FE..0x0203, y=0, anim=0 on first processed frame (matches D1 frame 4140 capture exactly)",
                "per_frame_updates": [
                    "if $0519 == 0xC8: JSR $FC9E; if A>=0x80 skip entity this frame (retry next frame); else $051A=0xFB+(A&3), $0517=$F3, $0518=1, $0519=$60",
                    "if $0518==0 and $0517<0x40: INC $0518 twice",
                    "world_x += (i-2) (16-bit)",
                    "y ($0519) += anim ($051A); anim incremented every 8th frame (($48 & 7)==0)",
                    "if y in [0xBE..0xDB]: $0519 = 0xC8, skip rest of entity",
                    "if y high byte (world_x_hi) == 0: draw via $D7BF tile = 0xB8 + (($051A+5)>>2), attr = ($0A & 0xC0) | 1, Y = $0519, X = screen x low",
                    "overlap when $03CC == 0 and $051A >= 0 (bit7 clear): $20/$21 = world_x; A = $0519; JSR $F81A; on hit JSR $F328(5)",
                ],
                "rng_calls": "1 per entity with $0519 == 0xC8 per frame (retry until result bit7 == 0); 0 otherwise",
                "uses_rng_state_without_call": ["$0A at $B2F6 (attr palette bits: $0A & 0xC0 | 1)"],
                "capture_validation": {"d1_run1_0x11": b252_samples},
            },
            "$B129": {
                "bank": 0, "range": "$B129-$B24F", "stream": "room 0x2F order 0",
                "role": "bonus entity group room 0x2F: 6 entities; overlap adds meter +8 (JSR $F328 with A=$08 at $B23F) when $F5==0 and $03CC==0",
                "layout": [
                    {"field": "entity[i].world_x_lo", "addr": "$0517+4*i", "i": "0..5"},
                    {"field": "entity[i].world_x_hi", "addr": "$0518+4*i", "i": "0..5"},
                    {"field": "entity[i].y", "addr": "$0519+4*i", "i": "0..5", "note": "0 = waiting RNG spawn; set to 0x96 on spawn"},
                    {"field": "entity[i].velocity", "addr": "$051A+4*i", "i": "0..5", "note": "0xFB/0xFC initial; incremented every 8th frame; added to y each frame"},
                ],
                "bytes_used": "$0517-$052E (6 x 4 bytes)",
                "spawn": "when $0519==0: RNG#1; if bit7 set skip; else velocity=(A&1)+0xFB, y=0x96; loop: RNG; world_x_lo=A; world_x_hi=(($0C & 3)+1); retry while ranges fail (hi==1 and lo<0x38; hi==1 and lo>=0xF2; hi==2 and lo<0x8A; hi==3 and lo<0xCC); accepted -> active",
                "rng_calls": "1 + attempts per entity with $0519==0 per frame (attempt loop calls $FC9E once per try)",
                "uses_rng_state_without_call": ["$0C at $B15D (world_x high byte source)", "$0A at $B1FB (attr palette bits)"],
                "update": "if $0518 (world_x_hi) == 0 skip all update/draw for that entity; else world_x += (($2D)>>1)-1 with index-dependent carry; y += velocity; despawn when y in [0xBE,0xDB] -> $0519=0; draw via $D7BF tile $B9/$BA (index parity), attr based on $0A and bit7/CPY",
                "room_presence": {"0x2F": "order 0"},
            },
            "$B43F": {
                "bank": 0, "range": "$B43F-$B7E1", "stream": "room 0x2E order 15 (last)",
                "layout": {"$0517-$051C": "nest descriptor copy", "$051D-$051E": "derived screen x", "$051F": "stage", "$0520": "frame mask", "$0521": "egg x", "$0522": "egg y", "$0523": "egg state 0..4", "$0524": "flash timer", "$0525": "hit stun", "$0526": "completion latch", "$0527": "effective completion flag", "$0528": "egg cluster y"},
                "bytes_used": "$0517-$0528 (18 bytes); $0529-$052E untouched",
                "room_presence": {"0x2E": "order 15"},
                "detail_ref": "output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json",
            },
        },
        "room_stream_usage": room_streams,
        "shared_use_B9FA_and_B252_room_0x11": {
            "stream_order": ["$95DA", "$87A5", "$FC2B($B9FA)", "$A30D", "$8966", "$B252", "$F9D6"],
            "order_note": "$87A5 (order 1) sets $B1 before $B9FA (order 2); $B9FA runs before $B252 (order 5) every frame",
            "incompatible_layouts": "$B9FA uses 8 x 3-byte slots [$0517+3j=x, $0518+3j=y, $0519+3j=speed]; $B252 uses 6 x 4-byte slots [$0517+4i=x_lo, $0518+4i=x_hi, $0519+4i=y, $051A+4i=anim]",
            "cross_corruption_if_both_active": "if $B9FA's gate continues, the same bytes are reinterpreted by $B252 in the same frame; deterministic simulation must execute $B9FA (order 2) then $B252 (order 5) on the same byte array without isolating them",
            "observed_natural_behaviour": "in all captured room 0x11 frames $B9FA returns before any scratch access (gate formula evaluated against captured $A3/$B1 gives continue=0); captured scratch matches the $B252 4-byte layout exactly (e.g., frame 4363 slot1 = x=490, y=88, anim=0 -> Phase 13 entity 1 match)",
            "gate_formula": "continue_past_BA16 iff (((($A3 + 0xE4) & 0xFF) + 0x0A) & 0xFF) >= $B1; $B1 set by $87A5 (152 for world_x 0x30E..0x3AD else 200) / $87C7 (4 for >=0x490, 78 for 0x430..0x48F, else 200)",
        },
        "other_shared_users_outside_target_rooms": {
            "note": "Heuristic ROM scan for absolute/indexed operands in $0517-$052E across all banks shows additional users in other rooms' handlers (banks 0,7,9,10,11,12); they cannot leak state into a target room because every room load clears the region at $8782. Listed addresses are evidence of the region's global scratch role.",
            "banks_with_references": {
                "bank0": ["$BBD1", "$BBE1", "$BBFD", "$BC02 (room 0x0F/other handler)"],
                "bank7": ["$BCED", "$BCF2", "$BCF7", "$BD1D", "$BD22", "$BD3D"],
                "bank9": ["$8EC7", "$8ECE", "$8EE4", "$8F17", "$8F1A", "$8F4A", "$8F54"],
                "bank10": ["$84DE", "$84E7", "$84ED", "$8606", "$8614", "$862E", "$8631", "$873E", "$8747", "$874D", "$88D5", "$88DB", "$88DE", "$88E9", "$88EF", "$88FB", "$88FE", "$890A", "$8910", "$A5D0", "$A61F", "$A660", "$A687", "$A692", "$A6A1", "$A6A7", "$A726", "$A72B", "$A732", "$A73A"],
                "bank11": ["$80E5", "$80E8", "$80EB", "$80EE", "$8396", "$839B", "$83A0", "$83A5", "$8667", "$868D", "$8692", "$8699", "$869E", "$86AA", "$86B1", "$86B6", "$86C2", "$86C5", "$86D8", "$86DE", "$86F0", "$86F3", "$86F8", "$86FD", "$8702", "$8707", "$870C", "$8716", "$871B", "$8720", "$8725", "$8729", "$8753", "$8758", "$875F", "$8764", "$8770", "$8777", "$877C", "$8788", "$878B", "$879E", "$87A4", "$87B6", "$87B9", "$87BE", "$87C3", "$87C8", "$87CD", "$87D2", "$87DC", "$87E1", "$87E6", "$87EB", "$87EF", "$8817", "$881C", "$8823", "$8828", "$8834", "$883B", "$8840", "$884C", "$884F", "$8862", "$8868", "$887A", "$887D", "$8882", "$8887", "$888C", "$8891", "$8896", "$88A0", "$88A5", "$88AA", "$88AF", "$88B3", "$88DB", "$88E0", "$88E7", "$88EC", "$88F3", "$88F8", "$8904", "$8926", "$892C", "$8941", "$8955", "$895A", "$8964", "$896E", "$8973", "$8F26", "$8F2F", "$8F39", "$8F47", "$8F54", "$8F6B", "$8F74", "$8F7E", "$8F8C", "$8F99", "$8FA2", "$8FAB", "$8FB5", "$8FC3", "$8FD0", "$8FDA", "$8FED", "$8FFB", "$9008", "$AEB3", "$AEB8"],
                "bank12": ["$8089", "$808E", "$8091", "$80DF", "$8121", "$8126", "$812B", "$8130", "$8135", "$813A", "$8553", "$855A", "$86D4", "$86D9", "$8700", "$8703", "$871B", "$871E", "$8721", "$8745", "$8748", "$875C", "$8761", "$8766", "$876B", "$8770", "$8775", "$877A", "$877F", "$879D", "$87A0", "$87AB", "$87B9", "$87C8", "$87D8", "$87E9", "$87EF", "$87F2", "$87F8", "$87FB", "$8801", "$8804", "$880A", "$8839", "$883C", "$8871", "$8877", "$8891", "$8894", "$88CF", "$88D2", "$88D5", "$88DE", "$88E3", "$8903", "$890E", "$8927", "$892D", "$8933", "$894D", "$8959", "$896D", "$8983", "$8988", "$8997", "$899C", "$89AA", "$89AD", "$89B6", "$89BF", "$89C2", "$89F0", "$8A02", "$8A23", "$8A28", "$8A37", "$8A3C", "$8A4E", "$8A51", "$8A5A", "$8A5D", "$8A64", "$8A67", "$8A6E", "$8A77", "$8A7E", "$907F", "$9088", "$9091", "$909A", "$909D", "$90A0", "$90A3", "$90A6", "$90A9", "$90AC", "$90AF", "$90B2", "$90C1", "$90C4", "$90D4", "$90D7", "$90E7", "$90EA", "$90F7", "$90FA", "$90FD", "$910A", "$910D", "$9110", "$911D", "$9120", "$9123", "$9130"],
            },
            "heuristic_caveat": "address hits were filtered by preceding operand opcode but not all were individually disassembled; target-room handlers above were individually disassembled and verified.",
        },
        "capture_cross_checks": capture_checks,
        "game_ir_representation": {
            "recommended": "Model $0517-$052E as explicit room-scoped scratch bytes (24 u8 cells) that are zeroed at room load; implement $B9FA, $B252, $B129, $B43F as procedures operating on the same byte array in room-script stream order; represent $B1 and $03C5 as explicit variables.",
            "rationale": "The region is written with different layouts by different handlers and is read/written by current-frame stream order; a shared byte-array state cell preserves exact cross-writer behavior without inventing separate variables that cannot alias.",
            "history_dependence": "No prior-room dependence (room entry clears). Deterministic within room given stream order and RNG.",
        },
        "verification_checks": [],
        "unresolved_or_bounded": [
            "Cross-writer corruption path (room 0x11 when $B9FA gate continues) is statically decoded in both writers but not exercised by any existing natural capture; runtime validation requires a natural route that triggers $B9FA's gate while in room 0x11 (Stage D optional/bounded).",
            "Other-room handlers using $0517-$052E are listed by address only; they cannot influence target rooms because of the room-entry clear.",
        ],
    }
    return result


def build_death_reset_analysis(checks: list[dict[str, Any]]) -> dict[str, Any]:
    check(checks, "reset_vector_fixed", rb(FIXED, 0xFFFC, 2) == bytes([0x20, 0xEE]), rb(FIXED, 0xFFFC, 2).hex())
    check(checks, "reset_entry_bytes_EE20", rb(FIXED, 0xEE20, 4) == bytes([0x78, 0xD8, 0xA2, 0xFF]), rb(FIXED, 0xEE20, 4).hex())
    check(checks, "aa_mode_handling_8130",
          rb(0, 0x8130, 0x32) == bytes([0xA5, 0xAA, 0xD0, 0x03, 0x4C, 0xF5, 0x81, 0xA5, 0xAC, 0xF0, 0x06,
                                        0xA9, 0x00, 0x85, 0xCF, 0x85, 0xD0, 0xA5, 0xA5, 0xC9, 0x07, 0xF0, 0x04,
                                        0xC9, 0x09, 0xD0, 0xE9, 0xE6, 0xAA, 0xAD, 0xCE, 0x03, 0xC9, 0x0E,
                                        0xF0, 0x05, 0xA9, 0x0E, 0x20, 0xF0, 0xEF, 0xA5, 0xAA, 0xC9, 0x80,
                                        0xF0, 0x03, 0x4C, 0xF5, 0x81]),
          rb(0, 0x8130, 0x32).hex())
    check(checks, "aa_0x80_respawn_8162", rb(0, 0x8159, 26) == bytes(
        [0xA5, 0xAA, 0xC9, 0x80, 0xF0, 0x03, 0x4C, 0xF5, 0x81, 0xAD, 0xBF, 0x03, 0x85, 0x9C,
         0xAD, 0xC0, 0x03, 0x85, 0x9D, 0xAD, 0xC1, 0x03, 0x85, 0xA3, 0xA9, 0x00]), rb(0, 0x8159, 26).hex())
    # State 6 -> 7 and 8 -> 9 animation transitions (from D151 pointer table decode).
    ptr_raw = rb(FIXED, 0xD151, 0x40)
    transitions = {}
    for s in range(0x20):
        ptr = ptr_raw[2 * s] | (ptr_raw[2 * s + 1] << 8)
        seq = rb(FIXED, ptr, 24)
        for b in seq:
            if b >= 0x80:
                transitions[s] = b - 0x80
                break
    check(checks, "player_state_6_to_7", transitions.get(0x06) == 0x07, transitions)
    check(checks, "player_state_8_to_9", transitions.get(0x08) == 0x09, transitions)
    check(checks, "d0c8_forces_6_or_8_when_aa_nonzero",
          rb(FIXED, 0xD0E6, 0x14)[:14] == bytes([0xA6, 0xAE, 0xD0, 0x08, 0xA6, 0xAC, 0xF0, 0x0C, 0xA2, 0x06, 0x86, 0xB5, 0xA9, 0x06]),
          rb(FIXED, 0xD0E6, 0x14).hex())
    check(checks, "f328_saturation_sets_aa", rb(FIXED, 0xF344, 12) == bytes(
        [0xC9, 0x60, 0x90, 0x22, 0xA9, 0x01, 0x85, 0xAA, 0xAD, 0xC5, 0x03, 0xC9]), rb(FIXED, 0xF344, 12).hex())
    check(checks, "efc1_game_over_check", rb(FIXED, 0xEFC1, 9) == bytes([0xA5, 0x94, 0xC9, 0xFF, 0xD0, 0x03, 0x4C, 0xC0, 0xEE]))
    check(checks, "eec0_no_ram_clear", rb(FIXED, 0xEEC0, 4) == bytes([0xA9, 0x01, 0x85, 0x9A]))
    check(checks, "room_entry_8782_clears_scratch", rb(0, 0x8782, 10) == bytes([0xA2, 0x18, 0xA9, 0x00, 0x9D, 0x16, 0x05, 0xCA, 0xD0, 0xFA]))
    return {
        "schema": "rom-inspector-phase14-death-reset-analysis/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_REL, "sha256": ROM_SHA, "size": 262160},
        "question": "Do death/reset paths preserve or clear mine elevator flags $0738-$073B?",
        "answer_static": {
            "cold_reset_or_reset_combo": "CLEARS $0738-$073B via RAM clear loop $EE87-$EEA0 (pages 0 and 2-7; page 1 skipped; $07FE/$07FF saved/restored).",
            "in_game_death_respawn_AA_mode": "PRESERVES $0738-$073B. Path: meter saturation / hazard sets $AA=1; states 6->7 / 8->9 increment $AA; $AA==0x80 runs $8162 (restore checkpoint $03BF-$03C1, $F3=0, DEC $94 at $D365, JMP $84CF). No write/clear of $0738-$073B; $84CF clears scratch $0517-$052E via $8782 but skips $84C2-$84CC lift-state reset.",
            "game_over_after_last_life": "PRESERVES $0738-$073B statically. When $94 underflows to $FF, main loop $EFC1 jumps $EEC0 (title/menu -> $EF14 -> bank0 $8001 new-game init -> $8444 room load). This path does NOT execute $EE87 RAM clear; $8001 explicit zero list does not include $0738-$073B; only $EE87 clears page 7 (no other page-7 bulk clear found).",
            "room_change": "PRESERVES (Phase 13 verified; $84C2-$84CC touches only $03C7/$03C8/$03C9 and $00FB/$00FC).",
        },
        "paths": [
            {"id": "P1_cold_reset", "trigger": "reset vector $FFFC -> $EE20 (SEI/CLD/LDX #$FF/TXS)", "ram_clear": "fixed $EE87-$EEA0 loop: clears pages 0 and 2..7, skips page 1, saves/restores $07FE/$07FF", "effect_on_0738_073B": "cleared (page 7)", "provenance": [prov(FIXED, 0xEE20, 0x80), prov(FIXED, 0xEE87, 0x1A)]},
            {"id": "P2_soft_reset_combo", "trigger": "NMI $D4D8: LDA $0D; CMP #$F0; BNE normal; disable PPU ($2001/$2000); JMP $EE20", "effect_on_0738_073B": "cleared via P1", "provenance": [prov(FIXED, 0xD4D8, 0x11)]},
            {"id": "P3_death_respawn", "trigger": "player mode $AA non-zero (F328 saturation at $F344-$F34A sets $AA=1,$F3=0x5F,$F5=0x64; hazard T02 h7 also calls F328(+0x61)); $8130 increments $AA while $A5 in {7,9}; $A5 set to 6/8 by D0C8 when $AA!=0 and animation scripts transition 6->7 / 8->9; at $AA==0x80 $8162 restores player checkpoint $03BF-$03C1, resets $F3=0, calls $D365 (DEC $94 lives), JMP $84CF", "effect_on_0738_073B": "preserved (no write; room entry $84CF->$8782 clears only $0517-$052E)", "provenance": [prov(FIXED, 0xF328, 0x4C), prov(0, 0x8130, 0x4A), prov(0, 0x8162, 0x56), prov(FIXED, 0xD0C8, 0x50), prov(FIXED, 0xD151, 0x10), prov(FIXED, 0xD365, 0x11)]},
            {"id": "P4_game_over_to_title_new_game", "trigger": "last life lost: $D365 DEC $94 -> $FF; $EFC1 LDA $94; CMP #$FF; BNE; JMP $EEC0 (title/menu loop: bank12 $9EDB, bank11 $A127; nonzero -> $EF14 -> bank0 $8001 new-game init -> $8444 room load)", "effect_on_0738_073B": "preserved (no RAM clear; $8001 init does not clear $0738-$073B; $F908 clears $0712-$0719; $F920 fills $074F-$076E with $FF)", "provenance": [prov(FIXED, 0xEFC1, 9), prov(FIXED, 0xEEC0, 0x56), prov(0, 0x8001, 0x12F), prov(FIXED, 0xF908, 0x23)]},
            {"id": "P5_room_change", "trigger": "exit/script transition -> $8444 -> $84C2-$84CC reset -> $84CF room entry", "effect_on_0738_073B": "preserved", "provenance": [prov(0, 0x8444, 0x8B)]},
        ],
        "flag_write_scan": {
            "direct_absolute_refs": "Phase 13 static evidence (elevator_state_model.json) + re-scan: writes only $BAEA/$BAED/$BAF0/$BAF3 (handler 31), indexed STA $0733,X at $A030 (handler 3; no record targets 5..8), reads at $9E0F/$9E84/$9EC3/$BAFC; all other hits are data false positives.",
            "bulk_page7_clears": "only fixed $EE87-$EEA0; no other page-7 fill loop found (scan for LDA #$07; STA zp pointer setups shows none feeding ($ptr),Y stores to page 7).",
        },
        "runtime_status": {
            "status": "STATIC_CONFIRMED; runtime UNVERIFIED",
            "existing_captures": "D1/D2/D3 do not exercise death/respawn or game over. No state injection was used or is planned for acceptance.",
            "mesence_experiment_needed": False,
            "rationale": "Behavior is established statically for all paths; a natural D4 death capture is optional and would only confirm the static inference.",
        },
        "caveats": [
            "The exact player inputs producing controller state $0D == $F0 (soft reset combo) were not decoded; the branch and its RAM-clear effect are proven from bytes at $D4D8-$D4E6.",
            "Title/menu routines ($9EDB bank12, $A127 bank11) were spot-checked and the ROM-wide scan found no page-7 clear; they were not fully line-by-line audited beyond the clear-loop scan.",
        ],
        "verification_checks": [],
    }


def main() -> None:
    global _BANKS
    rom = rx.load_rom(ROOT)
    assert sha_bytes(rom) == ROM_SHA, "ROM SHA-256 mismatch"
    _BANKS = rx.prg_banks(rom)
    pa._set_banks(_BANKS)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    checks: list[dict[str, Any]] = []
    ledger = build_b43f_ledger(checks)
    n_ledger = len(checks)
    inv = build_metasprite_inventory(checks)
    n_inv = len(checks)
    scratch = build_shared_scratch_analysis(checks)
    n_scratch = len(checks)
    death = build_death_reset_analysis(checks)
    ledger["verification_checks"] = checks[:n_ledger]
    inv["verification_checks"] = checks[n_ledger:n_inv]
    scratch["verification_checks"] = checks[n_inv:n_scratch]
    death["verification_checks"] = checks[n_scratch:]
    failed = [c for c in checks if not c["ok"]]
    assert not failed, [c["name"] for c in failed]

    outputs = {
        "b43f_branch_ledger.json": ledger,
        "metasprite_descriptor_inventory.json": inv,
        "shared_scratch_analysis.json": scratch,
        "death_reset_analysis.json": death,
    }
    hashes = {}
    for name, doc in outputs.items():
        path = OUT_DIR / name
        text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
        path.write_text(text, encoding="utf-8")
        hashes[name] = sha_file(path)
        # Determinism: second build in memory must be byte-identical (excluding the
        # verification_checks list attached by main()).
        builders = {"b43f_branch_ledger.json": build_b43f_ledger,
                    "metasprite_descriptor_inventory.json": build_metasprite_inventory,
                    "shared_scratch_analysis.json": build_shared_scratch_analysis,
                    "death_reset_analysis.json": build_death_reset_analysis}
        doc2 = builders[name]([])
        a = json.dumps({k: v for k, v in doc.items() if k != "verification_checks"}, indent=2, sort_keys=True)
        b = json.dumps({k: v for k, v in doc2.items() if k != "verification_checks"}, indent=2, sort_keys=True)
        assert a == b, f"non-deterministic {name}"
        print(f"wrote {path.relative_to(ROOT).as_posix()} ({len(text)} bytes) sha256={hashes[name]}")
    print("checks passed:", len(checks))


if __name__ == "__main__":
    main()
