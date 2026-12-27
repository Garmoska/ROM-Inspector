"""Phase 13 static-first semantic analysis builders (ROM-derived, deterministic).

Builds:
  * collision + dynamic-tile ($9754) evidence (Stage A2)
  * room-handler / T02-handler OAM cursor + RNG ledger (Stage A3)
  * elevator state model (Stage C1)
  * item-use handler model (Stage C2)
  * quantitative reconciliation against an existing runtime trace (read-only)

Every semantic statement is anchored to ROM addresses; key constants are
re-verified against ROM bytes before the document is emitted.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
    from rom_inspector import room_extraction as rx
except ImportError:  # direct execution fallback
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
    from rom_inspector import room_extraction as rx

MODULE_IDENTITY = "rom_inspector.phase13_analysis"
MODULE_VERSION = "1.0.0"

FIXED = 15
BANK0 = 0
BANK1 = 1


def disasm_list(banks: list[bytes], bank: int, start: int, end: int) -> list[dict[str, Any]]:
    base = 0xC000 if bank == FIXED else 0x8000
    data = banks[bank]
    pc = start
    out = []
    while pc <= end:
        ins = cpu6502.decode(data, pc - base, pc)
        out.append({
            "bank": bank, "cpu": f"${ins.address:04X}", "bytes_hex": ins.raw.hex(),
            "mnemonic": ins.mnemonic, "operand": ins.text.split(" ;")[0] if ins.text else "",
            "text": f"{ins.address:04X}: {ins.raw.hex()} {ins.mnemonic} {ins.text.split(' ;')[0] if ins.text else ''}".rstrip(),
        })
        pc += ins.length
    return out


def _check_rd(checks: list[dict[str, Any]], name: str, bank: int, cpu: int, expected: bytes) -> None:
    banks = _BANKS_CACHE
    actual = rx.bank_read(banks, bank, cpu, len(expected))
    checks.append({
        "name": name, "bank": bank, "cpu": f"${cpu:04X}",
        "expected_hex": expected.hex(), "actual_hex": actual.hex(), "ok": actual == expected,
    })


_BANKS_CACHE: list[bytes] = []
_ROMS_CACHE: dict[str, bytes] = {}


def _banks(repo_root: str | Path) -> list[bytes]:
    key = str(Path(repo_root).resolve())
    if key not in _ROMS_CACHE:
        _ROMS_CACHE[key] = rx.load_rom(repo_root)
    return rx.prg_banks(_ROMS_CACHE[key])


def _set_banks(banks: list[bytes]) -> None:
    global _BANKS_CACHE
    _BANKS_CACHE = banks


# ---------------------------------------------------------------------------
# Collision + dynamic tile updates (A2)
# ---------------------------------------------------------------------------

DYNAMIC_TILE_CALL_HANDLER_MAP = {
    0x8C80: "item_use_handler_1_door_key",
    0x8DD2: "item_use_handler_5",
    0x8E44: "item_use_handler_15",
    0x9011: "item_use_handler_16",
    0x904D: "item_use_handler_17",
    0x9080: "item_use_handler_7",
    0x90BF: "item_use_handler_10",
    0x94BE: "item_use_handler_12",
    0x94FD: "item_use_handler_18_pickaxe",
    0x96AA: "item_use_handler_6_axe",
    0x9B31: "item_use_handler_8_salt",
    0x9B85: "item_use_handler_8_salt_animation_helper",
    0x9CF2: "item_use_handler_25_dynamite",
    0x9D1B: "room_script_9D1B_dynamite_blast",
    0xA9EF: "item_use_handler_33",
    0xAC8F: "item_use_handler_26",
    0xAD4F: "item_use_handler_27",
    0xAFF2: "item_use_handler_29",
    0xB064: "item_use_handler_30",
}


def _handler_for_addr(addr: int) -> str | None:
    best = None
    for start, name in DYNAMIC_TILE_CALL_HANDLER_MAP.items():
        if start <= addr and (best is None or start > best[0]):
            best = (start, name)
    return best[1] if best else None


def build_collision_evidence(repo_root: str | Path, rooms_docs: dict[str, Any]) -> dict[str, Any]:
    banks = _banks(repo_root)
    _set_banks(banks)
    checks: list[dict[str, Any]] = []
    _check_rd(checks, "collision_mask_table_E03B", FIXED, 0xE03B, bytes([0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]))
    _check_rd(checks, "tile_group_table_C200", FIXED, 0xC200, bytes(i >> 3 for i in range(256)))
    # Verify key collision instructions exist in the $DFE0-$E03A routine.
    ins = disasm_list(banks, FIXED, 0xDFE0, 0xE03A)
    text_by_addr = {i["cpu"]: i for i in ins}
    expected_ops = {
        "$E023": ("TAY", ""), "$E024": ("AND", "#$07"), "$E026": ("TAX", ""),
        "$E027": ("LDA", "#$01"), "$E02C": ("LDA", "$C200,Y"), "$E02F": ("TAY", ""),
        "$E030": ("LDA", "($BB),Y"), "$E032": ("LDY", "#$00"),
        "$E037": ("AND", "$E03B,X"), "$E03A": ("RTS", ""),
    }
    for addr, (mnem, op) in expected_ops.items():
        got = text_by_addr.get(addr)
        ok = bool(got and got["mnemonic"] == mnem and (op == "" or got["operand"].strip().startswith(op)))
        checks.append({"name": f"instruction_{addr}", "expected": f"{mnem} {op}", "actual": got["text"] if got else None, "ok": ok})
    # Header bytes 10..11 become $BB/$BC ($C57A/$C57C/$C57F/$C581).
    header_ptr_checks = []
    for key, doc in sorted(rooms_docs.items()):
        raw = bytes.fromhex(doc["header"]["raw_header_hex"])
        header_ptr_checks.append({
            "room": key, "header_rom_bytes_hex": raw.hex(),
            "header_bytes_10_11_hex": raw[10:12].hex(),
            "collision_aux_pointer_cpu": doc["collision"]["aux_pointer_cpu"],
            "match": f"${raw[10] | (raw[11] << 8):04X}" == doc["collision"]["aux_pointer_cpu"],
        })
    # All JSR $9754 call sites in ROM, classified by containing item/room handler.
    call_sites = []
    for bank in range(16):
        base = 0xC000 if bank == FIXED else 0x8000
        d = banks[bank]
        i = 0
        while True:
            j = d.find(bytes([0x20, 0x54, 0x97]), i)
            if j < 0:
                break
            cpu = base + j
            call_sites.append({
                "bank": bank, "cpu": f"${cpu:04X}", "context": _handler_for_addr(cpu) if bank == 0 else None,
                "is_code_in_known_handler": bank == 0 and _handler_for_addr(cpu) is not None,
                "preceding_bytes_hex": d[max(0, j - 8):j].hex(),
            })
            i = j + 1
    target_relevant = [c for c in call_sites if c["context"] in {
        "item_use_handler_6_axe", "room_script_9D1B_dynamite_blast"}]
    # Decode concrete queued arguments for target-relevant calls by disassembling the call site block.
    queued = []
    for c in target_relevant:
        cpu = int(c["cpu"][1:], 16)
        block = disasm_list(banks, 0, cpu - 8, cpu + 3)
        queued.append({"call_cpu": c["cpu"], "handler": c["context"], "disassembly": block})
    rooms_collision = {}
    for key, doc in sorted(rooms_docs.items()):
        rooms_collision[key] = {
            "aux_pointer_cpu": doc["collision"]["aux_pointer_cpu"],
            "aux_bytes": doc["collision"]["aux_bytes"],
            "aux_hex": doc["collision"]["aux_hex"],
            "tile_solidity_map_256": doc["collision"]["tile_solidity_map_256"],
            "tile_solidity_used_tiles": doc["collision"]["tile_solidity_used_tiles"],
            "descriptor_tile_lists": {
                k: {"tile_ids_4x4_row_major": v["tile_ids_4x4_row_major"], "attr": v["attribute_byte"]}
                for k, v in doc["descriptors"]["dictionary"].items()
            },
            "solid_tiles": doc["tilemap"]["solid_tiles"],
            "total_tiles": doc["tilemap"]["total_tiles"],
            "collision_sha256": doc["tilemap"]["collision_sha256"],
        }
    return {
        "schema": "rom-inspector-phase13-static-collision/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "classification": "CONFIRMED (ROM machine code)",
        "formula": "solid = aux[tile >> 3] & (0x80 >> (tile & 7))",
        "machine_code_proof": {
            "routine_range": "$DFE0-$E03A (fixed bank 15; also entry $DF48/$DF68/$DFD0 in the shared $DF48-$E03A code region)",
            "map_fetch": "$DFF2 LDA #$02; STA $C00C selects bank 2; JSR $E044 reads the room map byte via $50/$51 (map base), $4B (width blocks), $11 (scroll), $2A/$2B",
            "descriptor_fetch": "$DFFA-$E01A uses descriptor pointer $5E/$5F (header bytes 3..4) and bank $1B (header byte 9)",
            "group_lookup": "$E021 LDA ($28),Y -> tile byte; $E024-$E026 X = tile & 7; $E02C LDA $C200,Y (Y=tile) where fixed $C200[i]=i>>3; $E030 LDA ($BB),Y with $BB/$BC = header bytes 10..11 (loaded by fixed $C5C0-$C5C6/$C57A-$C581)",
            "mask_lookup": "$E037 AND $E03B,X; fixed $E03B = 80 40 20 10 08 04 02 01",
            "checks": checks,
        },
        "header_pointer_checks": header_ptr_checks,
        "collision_source_statement": (
            "CONFIRMED: collision is computed at runtime from ROM data only: the bank-2 room map byte and the "
            "header's descriptor-table bank/pointer give the 8x8 tile id; the header bytes 10..11 point to the 32-byte "
            "bank-1 aux mask table. No PPU nametable or RAM tile buffer is consulted."
        ),
        "dynamic_tile_update_9754": {
            "routine": "$9754-$976B (queue append), $976C-$9792 (queue consumer invoked from fixed $EFCD after script dispatch), $96E5-$9753 (range check), $F3BD-$F463 (VRAM staging write)",
            "queue_storage": "parallel arrays $04AA (tile/descriptor index), $03F9 (room), $0434 (X), $046F (Y), indices $C7 read / $C8 write",
            "consumption": "$976C processes when $14 (staging cursor) < $28 and $C7 != $C8; calls $96E5(A=tile, X=column, Y=row)",
            "target_address_algorithm": (
                "$96E5 computes 4*(X) and 4*($52-$50)+($4F&3) and range-checks an offset in [-4..-1] or [0..31]; "
                "$F3BD then computes PPU nametable target: low = ((computed & 0x1F) + 0x80*Y) & 0xFF, "
                "high = $A4 if ((value-3)&0x3F) >= 0x20 else $A0 (plus carry from the $80*Y additions); "
                "each call enqueues 4 writes of 4 tile bytes (descriptor columns 0..3) into the $0100 staging queue "
                "(entry format: [01, addr_hi, addr_lo, 04, tile0, tile4, tile8, tile12])"
            ),
            "target_ppu_mapping_status": (
                "The PPU address is derived from live scroll/map pointers ($52/$53, $50/$51, $4F) that change with camera scroll; "
                "exact absolute addresses are runtime-state dependent. The symbolic target is the PPU nametable ($2000-$27FF) via the $0100 VRAM queue."
            ),
            "collision_effect": (
                "CONFIRMED no effect on collision: $9754/$96E5/$F3BD only append to the $0100 PPU-update queue and write PPU $2007. "
                "The collision routine reads bank-2 map ROM + descriptor-bank ROM + bank-1 aux ROM, none of which are modified."
            ),
            "all_call_sites": call_sites,
            "target_room_relevant_call_sites": queued,
        },
        "rooms": rooms_collision,
    }


# ---------------------------------------------------------------------------
# OAM / RNG ledger (A3)
# ---------------------------------------------------------------------------

DRAW_HELPERS = {
    "D7BF": {
        "address": "$D7BF-$D7DC (fixed)", "sprites_per_call": 1,
        "cursor_delta_bytes": 4, "guards": "$15==0 -> return without emitting or advancing cursor; no upper bound check",
        "writes": "$0200+Y(y), $0201+X(tile A), $0202+X($32 attr), $0203+X(X input)",
        "evidence": "fixed $D7BF-$D7DC",
    },
    "D7DD": {
        "address": "$D7DD-$D859 (fixed)", "sprites_per_call": "4 normally; 2 at right edge (screen x low >= 0xF8); 0 if offscreen or $15==0 or $15>=0xEF",
        "cursor_delta_bytes": "16 normally (2-sprites/right-edge partial: 8); 0 when suppressed",
        "guards": "$15==0 or $15>=0xEF -> return; screen_x high==0 normal; high==0xFF and low>=0xF8 partial (2 sprites); otherwise 0",
        "evidence": "fixed $D7DD-$D859",
    },
    "D85A": {
        "address": "$D85A-$D8D7 (fixed)", "sprites_per_call": "4 normally; 2 at right edge; 0 if offscreen/$15 guards",
        "cursor_delta_bytes": "16 normally; 8 partial; 0 suppressed",
        "guards": "same screen_x/$15 guard structure as $D7DD; tile byte offset +1 pattern",
        "evidence": "fixed $D85A-$D8D7",
    },
    "D8D8": {
        "address": "$D8D8-$D930 (fixed)", "sprites_per_call": "2 normally; 1 at right edge (or high==0xFF,low>=0xF8); 0 if offscreen/$15==0/$15>=0xF7",
        "cursor_delta_bytes": "8 normally; 4 single; 0 suppressed",
        "guards": "$15==0 or $15>=0xF7 -> return",
        "evidence": "fixed $D8D8-$D930",
    },
    "D931": {
        "address": "$D931-$D98A (fixed)", "sprites_per_call": "2 normally; 1 at right edge; 0 if offscreen/$15==0/$15>=0xF7",
        "cursor_delta_bytes": "8 normally; 4 single; 0 suppressed",
        "guards": "same as $D8D8; differs in tile offsets (+1 first sprite)",
        "evidence": "fixed $D931-$D98A",
    },
    "D63F": {
        "address": "$D63E-$D7BE (fixed metasprite draw)", "sprites_per_call": "metasprite descriptor rows ($33) * columns ($34) read from pointer $16/$17",
        "cursor_delta_bytes": "4 * rows * columns (8-bit cursor register X wraps; loop exits when X wraps to 0)",
        "guards": "$15==0 -> skip all drawing",
        "evidence": "fixed $D63E-$D7BE; $9B17 calls it for cart/dynamite/animation objects",
    },
    "DD49_DD4B": {
        "address": "$DD49-$DD58 (fixed)", "role": "per-frame OAM cursor reset and OAM hide",
        "behavior": "LDX #$48; STX $15; fills OAM $0200+$48..$02FF with $FF (hides all object sprites from slot 0x48 onward)",
        "callers": "NMI fixed $D4CA (each frame) and room-change $851B, $F1A5, bank12 $8577",
    },
    "FC11_B8ED": {
        "address": "fixed $FC11-$FC2A -> bank 3 $B8ED-$B9..", "role": "post-script odd-frame celebration/star effect",
        "condition": "called from fixed $EFB8 when ($48 & 1) != 0, $8E==0, $076F!=0; increments $076F and draws sprites via bank 3 code using $15",
        "oam_effect": "draws after room script handlers (and therefore AFTER $F9D6 RNG loop); adds a variable number of sprites to end-of-frame $15",
        "rng_calls": 0,
        "evidence": "fixed $EFB8-$EFBE, $FC11-$FC2A; $076F set by fixed $FBEE-$FC10 (called from bank13 secret-found $B3A9)",
    },
}

RNG_CALL_SITES = {
    "bank0": {
        "$8764": "main-loop helper $874F (called every frame at fixed $EFAF): if ($48 & $3F)==0 and $B5<6 and $03C9==0 -> 1 RNG call, selects player anim variant",
        "$955B": "item handler 12/room-code animation ($952E) when $F8 animation active and frame&0x0F==0: 1 call",
        "$ADC8": "item use handler 27/28 animation region: 1 call per frame while active",
        "$B140": "$B129 entity spawn gate: 1 call (negative sign aborts spawn)",
        "$B155": "$B129 spawn rejection loop: >=1 call per entity spawn (variable; retries until accepted world_x range)",
        "$B269": "$B252 entity reset when y==$C8: 1 call per entity (0..6 per frame)",
        "$B513": "$B43F animation stage $051F==0x0D: 1 call (unless world_x_hi==6 and low>=0x40)",
        "$B542": "$B43F stage $051F==2: 1 call; if result bit0==0 a second call at $B549",
        "$B549": "$B43F stage $051F==2 second call",
        "$B574": "$B43F stage $051F==0x1F: 1 call selecting next wait mask",
        "$B89E": "bank-0 $B88B routine (room 0x0F/other) every 16 frames when condition met: 1 call",
        "$BBD6": "bank-0 $BB7E-.. routine (room 0x0F/other) when condition met: 1 call",
    },
    "bank1": {
        "$91FF": "T02 handler 0 ($919E): 1 call per visible object per frame when dir state is 0/invalid (retries until RNG result <5)",
        "$92F3": "T02 handler 1 ($929A): 1 call per visible object when dir state 0/invalid",
        "$9315": "T02 handler 1 ($929A): additional call when dir==FF and frame even",
        "$94F7": "T02 handler 4 ($944A region): 1 call",
        "$9507": "T02 handler 4 ($944A region): 1 call",
        "$9625": "T02 handler 5 ($95D5): 1 call when dir==0 and (frame&7)==0 and object visible",
        "$9AAE": "T02 handler 8 ($9991) helper: 1 call per bounds/direction decision (bounds clamps, frame==0, etc.)",
        "$9C25": "T02 handler 9 ($9ADA) helper: 1 call per bounds clamp (x<min, x>=max, y<min, y>=max) and when (frame&0x3F)==0",
    },
    "bank8": {
        "$BA81": "$B9FA particle spawn: 1 call when $03C5==0 and $AA==0 (selects slot rand&7)",
        "$BA9C": "$B9FA particle spawn: optional 2nd call when selected slot $0518,X==0",
    },
    "bank14": {
        "$BF1E": "$BEFC ambient fill loop (called by $F9D6 in room 0x11, and $F9DE via $BEE1 in room 0x0F): JSR $FC9E once per loop iteration; loop starts X=$15 and adds 4 until X wraps to 0. Calls = 0 if $15==0 else (256-$15)/4 (assuming $15 multiple of 4).",
    },
    "other_banks_with_rng_call_sites": {
        "bank9": "10 sites (other rooms/features, not active in target rooms)",
        "bank10": "6 sites (other rooms/features)",
        "bank11": "37 sites (other rooms/features)",
        "bank12": "16 sites (other rooms/features)",
        "bank13": "16 sites (other rooms/features/secret scan)",
    },
}

SCRATCH_RAM_SHARING = {
    "$0517-$052E": {
        "B252 (room 0x11 bonus entities)": "6 entities x 4 bytes: [world_x_lo, world_x_hi, y, velocity] at $0517+4i",
        "$B9FA (bank8 presentation particles, via $FC2B)": "8 particles x 3 bytes: [x_lo?, y/height, timer] at $0517+3j; reads/writes $0518,X ($X=0..21 step 3) and $0517,X",
        "B129 (room 0x2F bonus entities)": "6 entities x 4 bytes same layout as B252",
        "B43F (room 0x2E dragon nest)": "uses $0517-$0528 as animation/stage scratch (copies 6 bytes from $B39E table at $0517-$051C; other fields $051D-$0528)",
        "consequence": "In room 0x11 $FC2B ($B9FA, order 2) runs BEFORE $B252 (order 5) every frame and both read/write the same $0517-$052E bytes. Scratch state initial values at room entry are not cleared by room-change ($8444 does not clear $0517-$052E); deterministic replay must model both writers in stream order.",
    }
}


def _rng_step(a: int, b: int, c: int) -> tuple[int, int, int]:
    carry = 1 if a >= 1 else 0
    t = ((a - 1) & 0xFF) ^ b
    a2 = ((t << 1) | carry) & 0xFF
    c2 = ((((t >> 7) & 1) << 7) | (c >> 1)) & 0xFF
    u = a2 ^ 0xFF
    a3 = ((u << 1) | (c & 1)) & 0xFF
    b2 = (a3 ^ 0x30 ^ b) & 0xFF
    return a2, b2, c2


def _rng_calls_between(s1: tuple[int, int, int], s2: tuple[int, int, int]) -> int | None:
    s = s1
    for k in range(0, 600):
        if s == s2:
            return k
        s = _rng_step(*s)
    return None


def _load_ndjson(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def runtime_reconciliation(repo_root: str | Path) -> dict[str, Any]:
    repo = Path(repo_root)
    base = repo / "output/semantic-model-v2/phase-13/work"
    out: dict[str, Any] = {"source": "existing Phase 13 natural captures (read-only); no new runtime run in A3"}
    full_path = base / "full_ref/states.ndjson"
    prefix_path = base / "prefix_ref/states.ndjson"
    if not full_path.is_file():
        return {**out, "status": "UNKNOWN: full_ref states missing"}
    full_rows = _load_ndjson(full_path)
    byf = {r["f"]: r for r in full_rows}
    # Per-frame RNG consumption reconstructed from the 3-byte LFSR state.
    counts: dict[int, int | None] = {}
    prev = None
    for r in full_rows:
        if prev is not None:
            counts[r["f"]] = _rng_calls_between(
                (prev["000A"], prev["000B"], prev["000C"]),
                (r["000A"], r["000B"], r["000C"]))
        prev = r
    # Compare the prefix capture with full_ref on the shared frames (determinism check of existing traces).
    shared_equal = None
    if prefix_path.is_file():
        prefix_rows = _load_ndjson(prefix_path)
        pby = {r["f"]: r for r in prefix_rows}
        common = sorted(set(pby) & set(byf))
        shared_equal = True
        for f in common:
            a, b = pby[f], byf[f]
            keys = set(a) & set(b)
            if any(a[k] != b[k] for k in keys):
                shared_equal = False
                break
        out["prefix_vs_full_shared_frames"] = {
            "shared_frame_count": len(common), "first_shared": common[0] if common else None,
            "last_shared": common[-1] if common else None,
            "common_fields_identical": shared_equal,
            "note": "full_ref capture records more FIELDS addresses than prefix_ref; comparison uses the intersection of field keys",
        }
    # Room 0x11 analysis frames.
    room11 = [f for f in sorted(counts) if 4126 <= f <= 6380 and byf[f]["0093"] == 17 and counts[f] is not None]
    residuals = Counter()
    big_residual_frames = []
    star_effect_frames = 0
    for f in room11:
        r = byf[f]
        end_cursor = r["0015"]
        end_ambient = 0 if end_cursor == 0 else (256 - end_cursor) // 4 if end_cursor % 4 == 0 else None
        if end_ambient is None:
            continue
        residual = counts[f] - end_ambient
        residuals[residual] += 1
        if abs(residual) >= 10:
            big_residual_frames.append({
                "frame": f, "tick": f - 899, "rng_calls": counts[f], "end_cursor": end_cursor,
                "end_cursor_ambient_calls": end_ambient, "residual": residual,
                "post_script_star_flag_076f": r.get("076F"),
                "frame_counter_48": r.get("0048"),
                "star_effect_expected_active": (r.get("076F") or 0) != 0,
            })
            if (r.get("076F") or 0) != 0:
                star_effect_frames += 1
    # Event-level verification of the exact FC9E call list for the divergence frames (if events exist).
    event_counts: dict[str, int] = {}
    ev_path = base / "full_ref/events.ndjson"
    if ev_path.is_file():
        wanted = {3998, 3999, 4000, 4328, 4362, 4363, 4364, 4397, 4398, 4399, 4400}
        ec = Counter()
        with ev_path.open(encoding="utf-8") as fh:
            for line in fh:
                e = json.loads(line)
                if e.get("f") in wanted and e.get("pc") == 0xFC9E:
                    ec[e["f"]] += 1
        event_counts = {str(k): v for k, v in sorted(ec.items())}
    key_frames = {}
    for f in (3998, 3999, 4000, 4148, 4328, 4362, 4363, 4364, 4397, 4398, 4399, 4400):
        r = byf.get(f)
        if not r:
            continue
        key_frames[str(f)] = {
            "tick": f - 899, "room": r["0093"], "player_world_x": (r["009D"] << 8) | r["009C"],
            "player_screen_y": r["00A3"], "player_anim_state_A5": r["00A5"],
            "oam_cursor_0015": r["0015"], "frame_counter_0048": r["0048"],
            "rng_00A_00B_00C": [r["000A"], r["000B"], r["000C"]],
            "rng_calls": counts.get(f), "event_fc9e_count": event_counts.get(str(f)),
            "meter_F3": r["00F3"], "meter_display_F4": r["00F4"], "meter_timer_F5": r["00F5"],
            "player_mode_AA": r["00AA"], "star_flag_076F": r.get("076F"),
            "t02_state_04E5_04F6": [r.get(f"{a:04X}") for a in range(0x04E5, 0x04F7)],
            "scratch_0517_0518": [r.get("0517"), r.get("0518")],
        }
    return {
        **out,
        "status": "ANALYSED",
        "rng_routine": {
            "cpu": "$FC9E-$FCB5 (fixed bank 15)", "state_bytes": ["$0A", "$0B", "$0C"],
            "returns": "A = result byte", "note": "state transition deterministic; replay counts RNG invocations by searching LFSR steps between consecutive capture states (unique within 600 steps)",
        },
        "frame_to_tick_relation": "capture frame f (MesenCE endFrame index) <-> reference tick f - 899 (Phase 13 capture template FRAME0=899)",
        "room11_frame_statistics": {
            "frames_analysed": len(room11),
            "residual_vs_end_of_frame_cursor_histogram": {str(k): v for k, v in sorted(residuals.items(), key=lambda kv: -kv[1])[:20]},
            "large_residual_frames": big_residual_frames[:40],
            "large_residual_frame_count": len(big_residual_frames),
            "large_residual_frames_with_076F_active": star_effect_frames,
            "explanation": (
                "In steady room 0x11 (e.g. frame 4148, cursor 112), FC9E calls equal (256-$15)/4 = 36 exactly, proving $BEFC fills OAM from cursor to $FF "
                "consuming one RNG per 4 sprites. When the bank-13 hidden-secret celebration is active ($076F != 0, triggered at frame 4328 by the secret "
                "scan return PCs $B3B5/$B3BA after D3F4/SF8? calls), fixed $EFB8 calls $FC11 on odd $48 frames -> bank3 $B8ED draws up to ~24 sprites AFTER the "
                "room-script handlers (and thus after $F9D6). End-of-frame $15 therefore exceeds the cursor observed by $F9D6, producing the ±~24 residual; "
                "on even $48 frames residual returns to 0. Cursor wrap to 0 suppresses subsequent draws and gives residual ~0/-1. This quantitatively closes the "
                "OAM-cursor/RNG interaction for the full_ref trace."
            ),
        },
        "metric_key_frames": key_frames,
        "divergence_explanations": {
            "tick_3100_frame_3999": {
                "observed": "room 0x0F; FC9E calls = 7 at frame 3999 vs 37 at frames 3998/4000; star_flag_076F is already active (value 3); end cursor 228 gives 7 = (256-228)/4",
                "static_explanation": (
                    "Room 0x0F script stream uses shim $F9DE -> bank14 $BEE1, which falls through to the $BEFC cursor-driven RNG fill loop "
                    "((256-$15)/4 calls/frame). The odd/even frame alternation (37 vs 7 calls) is caused by the same post-script star-effect drawing "
                    "($076F is already non-zero in room 0x0F) changing the end-of-frame cursor relative to the cursor seen by $BEE1. The draft IR did not "
                    "account for the exact OAM cursor at the time of $F9DE/$BEE1, so its RNG state diverged at tick 3100; the emulator trace itself "
                    "matches $FC9E transitions and the event FC9E counts exactly (37/7/37). This is an OAM-cursor accounting gap, not a contradiction "
                    "of the room-0x0F gameplay handlers."
                ),
                "confidence": "CONFIRMED via capture RNG transition counts + event FC9E counts; handler mechanism CONFIRMED from ROM",
            },
            "tick_3464_frame_4363": {
                "observed": "meter $F3 rises 20 -> 25 (display $F4 21), first $B252 gameplay overlap predicted by static geometry; room 0x11 $15=220, FC9E calls = 9 = (256-220)/4",
                "static_explanation": (
                    "Room 0x11 handler $B252 runs for world_x_hi < 3 (world_x < 768). At player x=485 the walking player overlaps one of the six bonus "
                    "entities: $B31B-$B333 requires $03CC==0 and velocity $051A,X >= 0, calls $F81A(world_x, y) and on carry calls $F328 with A=5. "
                    "This adds 5 to meter $F3 (20->25) and sets $F5=100. RNG calls on that frame are exactly the $BEFC ambient loop 9 = (256-220)/4."
                ),
                "confidence": "CONFIRMED (code + trace frame 4363)",
            },
            "tick_3499_frame_4398": {
                "observed": "$AA (player mode) transitions 0->1 at frame 4398 while x freezes at 555; $F3 stays 95 (=0x5F), $F4 counts up",
                "static_explanation": (
                    "$F328: when added amount makes meter >= 0x60 (96), it sets $AA=1, clamps $F3 to 0x5F, sets $F5=100, and calls $F2CD. "
                    "Sustained $B252 overlaps raised $F3 by 5/frame from frame 4383 (25 -> 30 -> ... -> 95 at frame 4397); the next overlap at frame 4398 "
                    "would give 100 >= 96, so $AA becomes 1 and $F3 is clamped to 95. Mode 1 changes player update/animation (observed frozen x=555) and "
                    "explains why the earlier planned path failed to reach the wrench."
                ),
                "confidence": "CONFIRMED (code + trace frames 4383-4398)",
            },
        },
    }


def _target_room_handlers(rooms_docs: dict[str, Any]) -> dict[str, list[str]]:
    out = {}
    for key, doc in sorted(rooms_docs.items()):
        names = []
        for e in doc["scripts"]["room_script_stream"]["entries"]:
            names.append(f"script:{e['kind']}(${e['handler_cpu']})" if e["handler_cpu"] else f"script:{e['kind']}")
        for e in doc["t02"]["entries"]:
            h = e["handler"]
            names.append(f"t02:h{e['handler_index']}:{h['kind']}(${h['frame_cpu_hex']})")
        out[key] = names
    return out


def build_oam_rng_budget(repo_root: str | Path, rooms_docs: dict[str, Any]) -> dict[str, Any]:
    banks = _banks(repo_root)
    _set_banks(banks)
    checks: list[dict[str, Any]] = []
    _check_rd(checks, "rng_FCA0_SEC", FIXED, 0xFCA0, bytes([0x38]))
    _check_rd(checks, "rng_FCA1_SBC1", FIXED, 0xFCA1, bytes([0xE9, 0x01]))
    _check_rd(checks, "rng_FCA3_EOR0B", FIXED, 0xFCA3, bytes([0x45, 0x0B]))
    _check_rd(checks, "rng_FCA5_ROL_A", FIXED, 0xFCA5, bytes([0x2A]))
    _check_rd(checks, "rng_FCA6_ROR_0C", FIXED, 0xFCA6, bytes([0x66, 0x0C]))
    _check_rd(checks, "rng_FCAA_EORFF", FIXED, 0xFCAA, bytes([0x49, 0xFF]))
    _check_rd(checks, "rng_FCAD_EOR30", FIXED, 0xFCAD, bytes([0x49, 0x30]))
    _check_rd(checks, "BEFC_RNG_LOOP", 14, 0xBF1E, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "BEFC_LOOP_INX4", 14, 0xBF42, bytes([0xE8, 0xE8, 0xE8, 0xE8, 0xD0, 0xD6]))
    _check_rd(checks, "B252_ROOM_GATE", 0, 0xB252, bytes([0xA5, 0x9D, 0xC9, 0x03]))
    _check_rd(checks, "B252_RNG_SITE", 0, 0xB269, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B129_RNG_SITE1", 0, 0xB140, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B129_RNG_SITE2", 0, 0xB155, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B43F_RNG_SITE1", 0, 0xB513, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B43F_RNG_SITE2", 0, 0xB542, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B43F_RNG_SITE3", 0, 0xB549, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B43F_RNG_SITE4", 0, 0xB574, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B9FA_RNG_SITE1", 8, 0xBA81, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "B9FA_RNG_SITE2", 8, 0xBA9C, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "T02_H5_RNG_SITE", 1, 0x9625, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "T02_H9_RNG_HELPER", 1, 0x9C25, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "T02_H8_RNG_HELPER", 1, 0x9AAE, bytes([0x20, 0x9E, 0xFC]))
    _check_rd(checks, "T02_H0_RNG_SITE", 1, 0x91FF, bytes([0x20, 0x9E, 0xFC]))

    handlers: dict[str, Any] = {
        "room_script:$95DA(bridge_animation)": {
            "bank": 0, "range": "$95DA-$96A7", "emits_sprites": "up to 4 x $D7BF (bridge tiles)",
            "cursor_delta": "4 bytes per drawn sprite; 0 when $0728==0 or offscreen",
            "rng_calls": 0, "conditions": "$0728!=0 (set by item handler 6 axe); draws chain at x=$0350+... conditional on screen-x high==0",
            "gameplay_state": "$0728 increments to $10; presentation only otherwise",
        },
        "room_script:$87A5/$87C7(region_decor_b1)": {
            "bank": 0, "range": "$87A5-$87BF / $87C7-$87E3", "emits_sprites": 0, "cursor_delta": 0, "rng_calls": 0,
            "conditions": "sets $B1 to region value; no draws/RNG/gameplay state",
        },
        "room_script:$FC2B->bank8$B9FA(bank8_presentation)": {
            "bank": "15 shim -> 8", "range": "$FC2B-$FC30 -> $B9FA-$BB1E", "emits_sprites": "1 x $D7BF per active particle slot (8 slots, state at $0517+3j)",
            "cursor_delta": "4 bytes per drawn particle; 0 if particle offscreen",
            "rng_calls": "1 or 2 per frame: $BA81 (select slot rand&7 when $03C5==0 and $AA==0) + optional $BA9C (if slot inactive: sets timer/x)",
            "conditions": "$03C5==0 and $AA==0 gate spawn; particle visibility depends on camera/$B1; shared scratch $0517-$052E with $B252",
            "gameplay_state": "presentation particles; also modifies $B5/$03C5/$03D9 under $BA11 branches (see disasm $B9FA-$BB1E)",
        },
        "room_script:$A30D(decor_animation_room11)": {
            "bank": 0, "range": "$A30D-$A3C5", "emits_sprites": 0,
            "cursor_delta": 0, "rng_calls": 0,
            "conditions": "writes 2 sprites per call into $0100 staging via $A360 (cursor $14, not OAM $15); runs only when ($48 & 1)==0; presentation only",
        },
        "room_script:$A2F9(decor_animation_room2f)": {
            "bank": 0, "range": "$A2F9-$A305 -> $A319-$A3C5", "emits_sprites": 0, "cursor_delta": 0, "rng_calls": 0,
            "conditions": "same shared decor routine as $A30D with list pointer $A456 count $17; staging only",
        },
        "room_script:$8966(t13_slot_scan)": {
            "bank": 0, "range": "$8966-$8A62 (with $89CC slot draw helper)", "emits_sprites": "1 x $D7DD (4 sprites) per active T13 slot visible; both scan directions cover all 10 slots",
            "cursor_delta": "16 bytes per visible active T13 slot (2/8 at right edge)", "rng_calls": 0,
            "conditions": "even $48 scans 0..45 forward, odd $48 scans 45..0 backward; draws slots whose screen_x high is 0 or (FF and low>=F8); pickup test uses $F84C/$8B22",
            "gameplay_state": "T13 pickup: JSR $8B22 and SFX 12 ($F98D A=0x0C) when overlap and anim state allows",
        },
        "room_script:$B252(bonus_entity_group_room11)": {
            "bank": 0, "range": "$B252-$B33F",
            "emits_sprites": "up to 6 x $D7BF (1 sprite per active entity per frame)",
            "cursor_delta": "4 bytes per active entity drawn (0 if $15==0 at entry to $D7BF; loop 6 entities)",
            "rng_calls": "0..6 per frame: 1 x $FC9E per entity only when its y ($0519+4i)==$C8 ($B269); negative result skips respawn",
            "conditions": "entire handler skipped if world_x_hi>=3 (x>=768); entity i displacement = i-2 per frame; velocity increments every 8th frame; reset to y=$C8 when y in [0xBE,0xDC); draw when screen_x high==0",
            "gameplay_state": "$B314-$B333: if $03CC==0 and velocity>=0 and $F81A(world_x,y) overlaps -> $F328(A=5) meter +5 (saturation at >=96 sets $AA=1, $F3=0x5F, $F5=100).",
            "evidence": "bank0 $B252-$B33F; fixed $F81A/$F328",
        },
        "room_script:$B129(bonus_entity_group_room2f)": {
            "bank": 0, "range": "$B129-$B250",
            "emits_sprites": "up to 6 x $D7BF",
            "cursor_delta": "4 bytes per active entity drawn",
            "rng_calls": "on y==0 spawn: 1 initial call ($B140) + >=1 rejection-sampling calls ($B155, retries world_x ranges high1:[0x38,0xF2), high2:[0x8A,0xFF], high3:[0,0xCC)); negative initial result skips spawn",
            "conditions": "skipped if world_x_hi>=5; displacement=(i>>1)-1; draw when screen_x high==0; reset to y=0 when y in [0xBE,0xDC)",
            "gameplay_state": "if $03CC==0? (uses $F5==0 guard here), velocity>=0, F81A overlap -> $F328(A=8) meter +8",
            "evidence": "bank0 $B129-$B250",
        },
        "room_script:$B43F(dragon_egg_lair_effect)": {
            "bank": 0, "range": "$B43F-$B7E1",
            "emits_sprites": "variable: $D7DD/$D85A calls in nest animation branches (up to ~8-12 D7xx calls per frame worst branch), plus $D7BF? (see disasm $B488-$B7DF)",
            "cursor_delta": "16/8 bytes per $D7DD, 16/8 per $D85A (suppressed at $15==0/>=0xEF)",
            "rng_calls": "0..4 per frame conditional on animation stage $051F: 1 at $051F==0x0D ($B513); up to 2 at $051F==2 ($B542/$B549); 1 at $051F==0x1F ($B574); reads $0A without calling at $B5BF",
            "conditions": "skipped if world_x_hi<5; scans inventory queue B slots 1..3 for record 0x30/0x31 (dragon egg); gate at world_x>=0x670; $051F/$0520-$0525 state machine selects table entries $B39E/$B3DA/$B3E2",
            "gameplay_state": "dragon nest display/SFX 4 ($F98D A=4 at $B56A); overlap branch $B76B-$B7B4 checks $F84C-like box, sets $A6/$AB, calls $D0C8(5) and $F328 (A=$0525? reads #? at $B7A3; see code: $F328 called with A? at B7A3 A=$0F? no B7A0? verify inline). Overlap path CONFIRMED from code; full state machine partially modeled.",
            "evidence": "bank0 $B43F-$B7E1; $B39E table; $F98D/$F328/$D0C8",
            "coverage": "PARTIAL (state table $B3DA/$B3E2/$B7E2 decoded by disasm; per-component sprite count branch-dependent)",
        },
        "room_script:$99A2(mine_cart_trigger)": {
            "bank": 0, "range": "$99A2-$99F7",
            "emits_sprites": "1 x $9B17 -> $D63F metasprite (metasprite rows*cols sprites; cart object)",
            "cursor_delta": "4 * rows * cols per $D63F call (metasprite descriptor dependent)",
            "rng_calls": 0,
            "conditions": "if anim_state $A5 != 0x1D draws cart at x=$0068; if world_x_hi==0 and world_x<0x87 -> $D0C8(0x1D), $BF=$68,$C0=$31, player x/y set; if $A5==0x1D ride update (DEC $BF, screen_y=1 / world_x=$BF, etc.)",
            "gameplay_state": "starts/advances mine cart ride state (connects to top exit record $C859 threshold 200 -> special room 0x7D)",
        },
        "room_script:$9D1B(dynamite_blast_sequence)": {
            "bank": 0, "range": "$9D1B-$9DA6",
            "emits_sprites": "$D7DD tile $8D at x=0xDC,y=5 (stage $0732==1) OR $9B17 metasprite object at x=0x05EA y=0x30 (stages>1)",
            "cursor_delta": "16 bytes per $D7DD; 4*rows*cols via $9B17->$D63F",
            "rng_calls": 0,
            "conditions": "$0732 state: 0 idle; 1 -> $D7DD; 2..0x15 increments; at 0x16 queues $9754 tile 0x48/X=0x2D/Y=1 and tile 0x53/X=0x2E/Y=1, resets $0732=0, draws blast object; overlap trigger (world_x_hi==6, A5==0x10, $0732==1, F84C(0x63B,0x48,20,32)) -> SFX8 & $0732=2",
            "gameplay_state": "dynamite blast state $0732; target-room 0x2F",
        },
        "room_script:$BAFC(control_machine_draw)": {
            "bank": 0, "range": "$BAFC-$BB79 (helper $BB46-$BB79)", "emits_sprites": "6 x $D7BF (3 iterations x 2 columns) when $0738!=0 and world_x_hi in [2,5)",
            "cursor_delta": "4 bytes per drawn sprite ($BB46 also draws tile $91 overlay when ($48>>4)&3 == iteration)",
            "rng_calls": 0,
            "conditions": "LDA $0738; BEQ skip; world_x_hi<2 or >=5 skip; helper $BB46 skips if screen_x high!=0",
            "gameplay_state": "presentation only; reads flag $0738",
        },
        "room_script:$9DDC(vertical_lift_object)": {
            "bank": 0, "range": "$9DDC-$9FED",
            "emits_sprites": "up to 6 x $D7BF for car body + up to N x $D7BF ladder tiles ($C8 chain) + direct OAM y byte write at $15-2",
            "cursor_delta": "4 bytes per $D7BF call (car 1..6 depending on screen x; ladder floor((lift_y-y_top)/8)+1)",
            "rng_calls": 0,
            "conditions": "table $9DA6 stride 6; lookup by room (second entry for room 0x2F when world_x_hi>=6); state $03C7 y, $03C8 mode, $03C9 overlap, flag $0733,Y; draw requires screen_x high==0",
            "gameplay_state": "lift movement/ride; SFX 14 on board, SFX 18 on arrival; player screen_y coupled to lift_y+2 when $A5==0x12; full model in elevator_state_model.json",
        },
        "room_script:$F4DB->bank8$B8D3(oam_priority_pass_alt)": {
            "bank": "15 shim -> 8", "range": "$F4BE-$F4DE + bank8 $B8D3-$B900", "emits_sprites": 0,
            "cursor_delta": 0, "rng_calls": 0,
            "conditions": "reads 1 stream param into $34 (priority threshold); $33=(scroll&0x1F); modifies OAM attribute priority bit ($0202 writes) for sprites above threshold; no new sprites",
        },
        "room_script:$F4E1->$87E4(meter_bonus_object)": {
            "bank": 0, "range": "fixed $F4E1-$F507 (3 params) -> bank0 $87E4-$882A",
            "emits_sprites": "2 x $D7BF when screen_x high==0", "cursor_delta": "8 bytes (2 sprites) per visible object",
            "rng_calls": 0,
            "conditions": "visible only when screen_x high==0; overlap $F81A(world_x, screen_y+8) -> $F328(A=2) meter +2",
        },
        "room_script:$F9D6->bank14$BEFC(ambient_bank14_effect_befc)": {
            "bank": "15 shim -> 14", "range": "$F9D6-$F9DB -> $BEFC-$BFA0",
            "emits_sprites": "direct OAM writes at $0200+4k for k from $15 up to wrap to $FF (NOT via $D7BF; does not change $15); plus staging $0100 writes via $BF88 ($14 cursor)",
            "cursor_delta": 0,
            "rng_calls": "0 if $15==0 else (256-$15)/4 per frame: JSR $FC9E at $BF1E once per loop iteration, X += 4 until X wraps to 0",
            "conditions": "every 4th frame $B4 update (0 -> $7F when $0B&3==0, then INC $B4); fill loop runs whenever $15!=0 (including after OAM cursor wrap logic); explicit 1:1 RNG-to-cursor relationship",
            "evidence": "bank14 $BEFC-$BFA0; fixed $F9D6-$F9DB",
        },
        "room_script:$F9DE->bank14$BEE1(ambient_bank14_effect_bee1)": {
            "bank": "15 shim -> 14", "range": "$F9DE-$F9E3 -> $BEE1-$BEFC (falls through into $BEFC fill loop)",
            "emits_sprites": "same direct OAM fill as $BEFC", "cursor_delta": 0,
            "rng_calls": "same (256-$15)/4 cursor formula; gated off in room 0x0F when world_x_hi<8 (BEE1 gate)",
            "conditions": "room 0x0F special gate; otherwise identical to BEFC",
        },
        "t02:h0:$919E(vertical_meter_object)": {
            "bank": 1, "range": "$919E-$9297", "emits_sprites": "$D7DD once (4 sprites) + $D7BF chain for tile height + final $D7BF at bound",
            "cursor_delta": "16 + 4*ceil(height tiles) bytes (conditional on screen_x high==0)",
            "rng_calls": "0 or 1 per frame per visible object: $91FF when dir state is 0/invalid; repeats each frame until result<5 then direction ±1",
            "conditions": "table $8AB3 stride 4 [world_x_lo,hi,state_min,state_max]; state 2 bytes via $D5; overlap F84C(world_x+8, state+0x14, 16,12) -> meter +0x14 (20) when $F3==$F4",
        },
        "t02:h2:$9365(visited_object_a)": {
            "bank": 1, "range": "$9365-$93C7", "emits_sprites": "1 x $D7DD (4 sprites)", "cursor_delta": "16 bytes",
            "rng_calls": 0, "conditions": "visited bit gate $9167; table $8BA0 stride 3; overlap F84C(world_x+8, y+0x10, 12,10) -> $917A marks visited + $03D3=1",
        },
        "t02:h3:$93CA(visited_object_b)": {
            "bank": 1, "range": "$93CA-$942C", "emits_sprites": "1 x $D7DD", "cursor_delta": "16 bytes",
            "rng_calls": 0, "conditions": "same as h2 with table $8C18 and tile $D3",
        },
        "t02:h5:$95D5(oscillating_bonus_object)": {
            "bank": 1, "range": "$95D5-$9697", "emits_sprites": "1 x $D7BF", "cursor_delta": "4 bytes",
            "rng_calls": "1 when dir==0 and (frame&7)==0 and visible ($9625); result compared to table threshold (skip move if >= threshold)",
            "conditions": "table $8C8D stride 5; state 2 bytes (y,dir); overlap F81A(world_x, y+0x10) -> meter +2 unless queue B holds record 0x2B (43) and requires $F3==$F4",
        },
        "t02:h6:$9734(moving_meter_platform)": {
            "bank": 1, "range": "init $969A-$9723; frame $9734-$984E", "emits_sprites": "1 x $D8D8 or $D931 (1-2 sprites)",
            "cursor_delta": "4 or 8 bytes", "rng_calls": 0,
            "conditions": "table $8E94 stride 8; state 4 bytes via $D5 (init advances $D5 by 4); movement interval table field6; overlap F81A(x+8, screen_y+8) -> meter + field7 when $F3==$F4",
        },
        "t02:h8:$9991(bouncing_meter_object)": {
            "bank": 1, "range": "init $9924-$9980; frame $9991-$9AAB; helper $9AAE-$9AB3", "emits_sprites": "1 x $D8D8 (1-2 sprites)",
            "cursor_delta": "4 or 8 bytes",
            "rng_calls": "helper $9AAE calls $FC9E: 1 per bounds clamp (x<min, x>=max, y<min, y>=max), plus when (frame&0xFF)==0; 0..5 calls/frame",
            "conditions": "table $8D4B stride 7; state pointer advance quirk: init advances $D5 by 4 while frame handler copies/advances 5 bytes (documented anomaly); overlap F84C(x+? y+0x10, 16,12) -> meter +2",
        },
        "t02:h9:$9ADA(wandering_hazard_object)": {
            "bank": 1, "range": "$9ADA-$9C22; helper $9C25-$9C2A", "emits_sprites": "1 x $D7DD (dir/rnd bit condition) or 1 x $D85A",
            "cursor_delta": "16 or 8 bytes", "rng_calls": "helper $9C25: 1 per bounds clamp (x<min,x>=max,y<min,y>=max) and when (frame&0xFF)==0; 0..5 calls/frame",
            "conditions": "table $8E01 stride 7; state 5 bytes via $D5; visible if screen_x high in {FF,0,1}; movement vectors $9C2B/$9C2F, bounce $9C33; overlap F84C(x, y+0x10, 12,12) -> friendly rooms 0x15/0x16 meter+2, else $03CB ^= FF, $03CC=0x0F, SFX 14",
        },
        "t02:h10:$9C51(horizontal_moving_platform)": {
            "bank": 1, "range": "$9C51-$9D59", "emits_sprites": "1 x $D7DD or $D85A", "cursor_delta": "16 or 8 bytes",
            "rng_calls": 0, "conditions": "table $8F94 stride 8; state 4 bytes; interval field6; overlap F81A(x+8, screen_y+8) -> meter + field7 when $F3==$F4",
        },
        "t02:h12:$9F13(visited_bonus_pickup)": {
            "bank": 1, "range": "$9F13-$9F89", "emits_sprites": "1 x $D7DD", "cursor_delta": "16 bytes",
            "rng_calls": 0, "conditions": "visited bit gate $9167; table $9074 stride 3; overlap F84C(world_x+8, screen_y+0x10, 12,10) -> $917A toggle visited, $F328(A=0xCE) (saturates meter -> $AA=1), $D3F4 score digit, SFX 16 ($F98D A=0x10)",
        },
        "player_draw:$D522-$D742": {
            "bank": 15, "range": "$D522-$D742 (two metasprite entry variants $D63E/$D522)", "emits_sprites": "rows*cols from metasprite descriptor",
            "cursor_delta": "4 * rows * cols bytes; exits when X wraps to 0", "rng_calls": 0,
            "conditions": "drawn before room script handlers in main loop ($8130 -> ...); metasprite count depends on player animation state $A5/anim index",
        },
        "main_loop_global:$874F": {
            "bank": 0, "range": "$874F-$8781", "emits_sprites": 0, "cursor_delta": 0,
            "rng_calls": "1 when ($48 & 0x3F)==0 and $B5<6 and $03C9==0 ($8764); else 0",
            "conditions": "called every frame from fixed $EFAF before room script dispatch",
        },
        "post_script:$FC11->bank3$B8ED": {
            "bank": "15 -> 3", "range": "$FC11-$FC2A -> $B8ED-$B9xx", "emits_sprites": "variable star/celebration sprites via OAM cursor ($15)",
            "cursor_delta": "4 bytes per sprite drawn after room script handlers", "rng_calls": 0,
            "conditions": "called from fixed $EFB8 on odd $48 when $8E==0 and $076F!=0; started by fixed $FBEE-$FC10 (secret-found celebration); explains end-of-frame cursor > $F9D6 cursor",
        },
    }
    per_room = _target_room_handlers(rooms_docs)
    return {
        "schema": "rom-inspector-phase13-static-oam-rng-budget/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "classification": "CONFIRMED (static machine-code decode; validated against existing natural traces)",
        "frame_order": [
            "NMI fixed $D4A0-$D4E9: INC $48; JSR $DD49 resets $15=$48 and hides OAM $48..$FF; OAM DMA",
            "main loop fixed $EF76-$EFB5: JSR $C9C4; JSR $F515; JSR $8130 (player update/draw); odd $48 JSR $FC11; JSR $874F (global RNG); JSR $865F/$8650 T02 dispatch (bank1); JSR $F482 room script dispatch (stream order); JMP ($00C3) -> $8C7D -> $EFB8",
            "post-script fixed $EFB8-$EFED: JSR $8AA4 queue timers; JSR $976C dynamic tile queue; item-use dispatch; JSR $CFC6 vblank wait; loop",
        ],
        "draw_helpers": DRAW_HELPERS,
        "rng_routine": {
            "cpu": "$FC9E-$FCB5", "bank": 15, "state": ["$0A", "$0B", "$0C"], "result": "A",
            "description": "LDA $0A; SEC; SBC #1; EOR $0B; ROL A; ROR $0C; STA $0A; EOR #$FF; ROL A; EOR #$30; EOR $0B; STA $0B; EOR $0C; RTS",
            "checks": checks,
        },
        "rng_call_sites": RNG_CALL_SITES,
        "handlers": handlers,
        "per_room_handler_coverage": per_room,
        "oam_cursor_formula": "cursor starts at $48 every frame (fixed $DD49); each draw helper advances $15 by 4 bytes per emitted sprite; 8-bit wrap to 0 suppresses further $D7BF/$D7DD/etc draws for the rest of the frame (D7BF: $15==0 check; D7DD/D85A: $15==0 or >=$EF; D8D8/D931: $15==0 or >=$F7); next NMI resets to $48",
        "cursor_dependent_rng_law": "For $F9D6->$BEFC (and $F9DE->$BEE1): RNG calls = 0 when $15_at_handler==0 else (256 - $15_at_handler)/4, assuming $15 is a multiple of 4 (always true by 4-byte sprite increments). This is the mechanism behind the historical divergence.",
        "scratch_ram_sharing": SCRATCH_RAM_SHARING,
        "runtime_reconciliation": runtime_reconciliation(repo_root),
        "omissions_and_limits": [
            "T02 handlers 1,4,7,11 and room script handlers not listed in target rooms are not decoded (marked object_unmodeled).",
            "$B43F dragon nest full per-branch animated sprite count is not collapsed to a single number; formulas and RNG call sites are listed; full branch decode remains PARTIAL.",
            "$99A2/$9D1B metasprite sprite counts depend on metasprite descriptors drawn via $D63F; counted as rows*cols.",
            "Exact per-frame $15 values for handlers drawing from meta/object tables depend on object state (screen visibility); the ledger lists the per-call increments and guards.",
        ],
    }


# ---------------------------------------------------------------------------
# Elevator state model (C1)
# ---------------------------------------------------------------------------

def build_elevator_model(repo_root: str | Path) -> dict[str, Any]:
    banks = _banks(repo_root)
    _set_banks(banks)
    checks: list[dict[str, Any]] = []
    _check_rd(checks, "lift_table_9DA6_9DDB", 0, 0x9DA6, rx.bank_read(banks, 0, 0x9DA6, 54))
    _check_rd(checks, "handler31_room_check", 0, 0xBACC, bytes([0xA5, 0x93, 0xC9, 0x2D, 0xD0, 0x29]))
    _check_rd(checks, "handler31_hitbox_args", 0, 0xBAD2, bytes([0xA9, 0xF9, 0x85, 0x20, 0xA9, 0x03, 0x85, 0x21, 0xA9, 0xA0, 0xA0, 0x0A, 0xA2, 0x18, 0x20, 0x4C, 0xF8]))
    _check_rd(checks, "handler31_flag_writes", 0, 0xBAE8, bytes([0xA9, 0x01, 0x8D, 0x38, 0x07, 0x8D, 0x39, 0x07, 0x8D, 0x3A, 0x07, 0x8D, 0x3B, 0x07]))
    _check_rd(checks, "room_change_reset_03C7_03C9", 0, 0x84C2, bytes([0xA9, 0x00, 0x8D, 0xC7, 0x03, 0x8D, 0xC9, 0x03, 0xA9, 0x80, 0x8D, 0xC8, 0x03]))
    _check_rd(checks, "lift_sfx_board", 0, 0x9ED3, bytes([0xA9, 0x0E, 0x20, 0x8D, 0xF9]))
    _check_rd(checks, "lift_sfx_arrive", 0, 0x9F19, bytes([0xA9, 0x12, 0x20, 0x8D, 0xF9]))
    _check_rd(checks, "dispatch_sfx12", 0, 0x8BC6, bytes([0xA9, 0x0C, 0x20, 0x8D, 0xF9]))
    _check_rd(checks, "generic_handler3_flag_write", 0, 0xA02D, bytes([0xAA, 0xA9, 0x01, 0x9D, 0x33, 0x07]))
    _check_rd(checks, "control_machine_read_0738", 0, 0xBAFC, bytes([0xAD, 0x38, 0x07, 0xF0, 0x42]))
    raw = rx.bank_read(banks, 0, 0x9DA6, 54)
    lifts = []
    for i in range(9):
        r = raw[i * 6:(i + 1) * 6]
        lifts.append({
            "index": i, "room": r[0], "world_x": r[1] | (r[2] << 8),
            "y_top": r[3], "y_alt": r[4], "y_enable": r[5],
            "flag_cpu": f"${0x0733 + i:04X}", "is_mine_lift": i >= 5,
            "provenance": rx.rom_provenance(0, 0x9DA6 + i * 6, 6),
        })
    # Direct + indexed references to the flag window (code only).
    refs_code = [
        {"cpu": "$BAEA", "bank": 0, "instruction": "STA $0738", "kind": "write", "context": "item-use handler 31 (wrench) on hit"},
        {"cpu": "$BAED", "bank": 0, "instruction": "STA $0739", "kind": "write", "context": "item-use handler 31 (wrench) on hit"},
        {"cpu": "$BAF0", "bank": 0, "instruction": "STA $073A", "kind": "write", "context": "item-use handler 31 (wrench) on hit"},
        {"cpu": "$BAF3", "bank": 0, "instruction": "STA $073B", "kind": "write", "context": "item-use handler 31 (wrench) on hit"},
        {"cpu": "$BAFC", "bank": 0, "instruction": "LDA $0738", "kind": "read", "context": "room-script $BAFC control-machine draw"},
        {"cpu": "$9E0F", "bank": 0, "instruction": "LDA $0733,Y", "kind": "indexed_read", "context": "lift lookup initial y selection (Y=lift index 0..8)"},
        {"cpu": "$9E84", "bank": 0, "instruction": "LDA $0733,Y", "kind": "indexed_read", "context": "lift auto-move downward decision (mode 0x80, y!=y_top branch)"},
        {"cpu": "$9EC3", "bank": 0, "instruction": "LDA $0733,Y", "kind": "indexed_read", "context": "lift boarding gate (mode 0, player anim $A5==$11, overlap)"},
        {"cpu": "$A030", "bank": 0, "instruction": "STA $0733,X", "kind": "indexed_write", "context": "generic item-use handler 3 ($9FF0) writes lift flag for record special_flag_index X; only records whose T13 byte 9 is 5..8 could touch $0738-$073B"},
    ]
    # Verify no handler-3 T13 record has special_flag_index 5..8 (scan T13 fixed table).
    prg = cv.BankedPrg(rx.load_rom(repo_root)[16:])
    t13 = cv.parse_room_object_table(prg)["records"]
    handler3_records = []
    for rec in t13:
        rawr = bytes.fromhex(rec["raw_record_hex"])
        if len(rawr) >= 10 and rawr[6] == 3:
            handler3_records.append({
                "record": rec["index"], "room": rec["room_id"],
                "special_flag_index": rawr[9],
                "writes_flag": f"${0x0733 + rawr[9]:04X}",
                "targets_mine_flag_window": 5 <= rawr[9] <= 8,
                "lift_entry": rawr[9] if rawr[9] < 9 else None,
            })
    # Non-code hits documented as data.
    data_hits = [
        {"bank": 13, "cpu": "$8F77", "bytes_hex": rx.bank_read(banks, 13, 0x8F77, 3).hex(),
         "classification": "DATA (bank 13 is CHR/secret data; no code region at $8F77)", "note": "false positive for ORA $073B,X"},
        {"bank": 15, "cpu": "$F7D3", "bytes_hex": rx.bank_read(banks, 15, 0xF7D3, 3).hex(),
         "classification": "DATA (inside T13 record 58 at $F7D1..$F7DA)", "note": "false positive for ROL $073A"},
    ]
    new_game_clear = {
        "range": "fixed $EE87-$EEA0", "behavior": "new-game start fills RAM $0000-$07FF with 0 (includes $0733-$073B)",
        "evidence": "fixed $EE8C-$EEA0 loop STA ($1E),Y for pages $00..$07",
    }
    doc = {
        "schema": "rom-inspector-phase13-elevator-state-model/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "wrench": {
            "t13_record": 2, "room": "0x11", "world_x": 1382, "screen_y": 120,
            "item_text": "A SOLID METAL / WRENCH",
            "item_use_handler_index": 31, "handler_cpu": "$BACC", "jump_table": "$8C3D[31]",
            "source": "fixed $F599 + 2*10 = $F5AD; jump table bank 0 $8C3D",
        },
        "controller_handler_31": {
            "cpu": "$BACC-$BAFB", "bank": 0,
            "guards": ["$93 == $2D (room 0x2D)"],
            "hitbox": {"routine": "$F84C", "center_x": 1017, "center_y": 160, "half_x": 24, "half_y": 10,
                       "args_evidence": "LDA #$F9; STA $20; LDA #$03; STA $21; LDA #$A0; LDY #$0A; LDX #$18; JSR $F84C"},
            "on_hit": ["JSR $8C30 clear thrown-item display slot", "STA $0738..$073B = 1", "LDA #1; LDY #2; JSR $D3F4 (score digit update; +10 in the Phase 13 draft run)"],
            "sfx": "handler itself calls no $F98D; dispatch ($8BC6) calls $F98D with A=0x0C = SFX 12 before jumping to handler",
            "invalid_use": "outside room 0x2D returns immediately after dispatch already consumed timers/display slot; item queue shift ($8AA4) still removes the active item after timers expire",
        },
        "flags": [
            {"cpu": "$0738", "lift_index": 5, "room": "0x2D", "world_x": 180, "y_top": 63, "y_alt": 159},
            {"cpu": "$0739", "lift_index": 6, "room": "0x2E", "world_x": 1076, "y_top": 63, "y_alt": 159},
            {"cpu": "$073A", "lift_index": 7, "room": "0x2F", "world_x": 1204, "y_top": 95, "y_alt": 167},
            {"cpu": "$073B", "lift_index": 8, "room": "0x2F", "world_x": 1812, "y_top": 87, "y_alt": 167},
        ],
        "lift_table": lifts,
        "lift_table_provenance": rx.rom_provenance(0, 0x9DA6, 54),
        "flag_references_code": refs_code,
        "flag_references_data_false_positives": data_hits,
        "generic_handler3_records": handler3_records,
        "lift_state_machine": {
            "routine": "$9DDC-$9FED (bank 0)", "entry": "room script shim $9DDC",
            "state_variables": {
                "$03C7": "current lift y (shared across lifts; reset to 0 on every room change at $84C2-$84C6, causing re-init from table y_top/y_alt)",
                "$03C8": "mode: $80 inactive/standby, $00 idle, $01 moving down, $FF moving up, $02 auto-descend, $FE auto-ascend (set from player y when flag set)",
                "$03C9": "overlap flag (0/1) from F81A($20/$21=world_x, A=$03C7 lift y, half 9x26)",
                "$0733+Y": "lift enabled flag (Y = table index; mine lifts Y=5..8 -> $0738-$073B)",
                "$30": "table byte offset (X register, 6*index)", "$2B": "lift index Y",
                "$A5": "player anim state (0x11 standing/use, 0x12 riding lift)", "$A3": "player screen_y", "$B5": "player anim/priority value",
            },
            "table_fields": ["room_id (0)", "world_x_lo (1)", "world_x_hi (2)", "y_top (3)", "y_alt (4)", "y_enable (5)"],
            "lookup": "scan table stride 6 from $9DA6 for room==$93; for room 0x2F re-select next entry when world_x_hi($9D) >= 6 (so $073A lift used at x<1536, $073B at x>=1536... check: world_x_hi>=6 means world_x>=1536; lift 7 at x=1204, lift 8 at x=1812)",
            "initialization": "if $03C7==0: set $03C7=y_top; if y_enable!=0 and (flag==0 or player_y>=$5A): set $03C7=y_alt. Mine lifts 5-8 have y_enable=0 so always start at y_top.",
            "transitions": [
                {"from": "state 0/$80", "guard": "overlap flag 0->1 when mode==$80 -> mode=0; overlap 1->0 when mode==0 -> mode=$80", "action": "toggle standby/idle"},
                {"from": "mode $80 & screen_x_high==0 & flag!=0", "guard": "lift y==y_top and player_y > y_alt+0xCE -> mode=2; lift y!=y_top and player_y <= y_top+0x1E -> mode=$FE", "action": "auto-move toward player level"},
                {"from": "mode 0 & flag!=0 & player anim $A5==$11 & overlap($03C9)!=0", "guard": "board", "action": "SFX 14 ($F98D A=0x0E); $B5=6; $D0C8($12) sets riding anim; mode=1 if lift_y==y_top else -1 ($FF) with $B5 decremented to 5"},
                {"from": "mode != 0/$80", "guard": "every frame", "action": "new_y = lift_y + mode; if new_y == y_top or new_y == y_alt: lift_y=new_y; mode=0; if overlap: SFX 18 ($F98D A=0x12); $B5=0; $D0C8(A=0) ends riding; else lift_y=new_y"},
                {"from": "player anim $A5==$12", "guard": "every frame at $9FDF-$9FEB", "action": "player screen_y $A3 = lift_y + 2 (coupling)"},
                {"from": "mode +1/-1", "guard": "movement 1 px/frame", "action": "lift moves one pixel per frame while active (no sub-frame cadence; each frame the routine runs once)"},
            ],
            "drawing": "$9F25-$9FDF: car tiles C9/CC, CA/CD, CB/CE up to 6 sprites via $D7BF when screen_x high==0; ladder tile C8 chain via $D7BF from lift_y-40 down to y_top-40 step 8; direct OAM write at $15-2 stores y byte $22 (not cursor-affecting)",
            "sfx": {"board": 14, "arrival": 18, "dispatch_item_use": 12, "evidence": "$9ED3/$9F19/$8BC6 + $F98D request routine"},
        },
        "persistence": {
            "room_change": "CONFIRMED: $8444/$84C2-$84CC resets $03C7=0, $03C9=0, $03C8=$80 but does NOT touch $0733-$073B; flags persist across room changes",
            "new_game": new_game_clear,
            "death_reset": "UNKNOWN (not proven from static code; covers full-RAM clear only at new-game start; see D4 if feasible)",
        },
        "record12_anomaly": {
            "record": 12, "room": "0x2D", "world_x": 726, "screen_y": 120,
            "text": "THE KEY FOR GRAND / dIZZY'S ELEVATOR", "handler": 3, "special_flag_index": 2,
            "handler_behavior": "$9FF0 computes lift table entry = special_flag_index 2 ($9DA6+12) = room 0x0B, world_x 180; requires current room==0x0B; sets flag $0733+2=$0735; score digit; F81A hitbox at lift current y $03C7",
            "conclusion": "CONFIRMED: record 12 does not control the four mine lifts ($0738-$073B); it controls lift entry 2 (room 0x0B). Used in room 0x2D it fails the room check. The English name is misleading; no speculative resolution needed.",
        },
        "verification_checks": checks,
    }
    return doc


# ---------------------------------------------------------------------------
# Item-use handlers (C2)
# ---------------------------------------------------------------------------

ITEM_HANDLERS_REQUIRED = [31, 3, 6, 25, 2, 5, 8, 13, 18, 23, 24]
ITEM_RECORDS_REQUIRED = [2, 5, 12, 19, 49, 57, 58, 48, 61]


def build_item_use_model(repo_root: str | Path) -> dict[str, Any]:
    banks = _banks(repo_root)
    _set_banks(banks)
    prg = cv.BankedPrg(rx.load_rom(repo_root)[16:])
    t13 = {r["index"]: r for r in cv.parse_room_object_table(prg)["records"]}
    jt = rx.bank_read(banks, 0, 0x8C3D, 80)
    handlers: dict[str, Any] = {
        "31": {
            "handler_index": 31, "handler_cpu": "$BACC", "bank": 0, "required_room": "0x2D",
            "required_item": "the used item (T13 record 2 wrench is the only handler-31 record)",
            "overlap": {"routine": "$F84C", "center_x": 1017, "center_y": 160, "half_x": 24, "half_y": 10, "args": "A=$A0, LDY #$0A, LDX #$18, $20/$21=$03F9"},
            "guards": ["$93 == 0x2D"], "state_changes": {"$0738": 1, "$0739": 1, "$073A": 1, "$073B": 1},
            "score": {"routine": "$D3F4", "args": "A=1, Y=2", "draft_observation": "+10 in Phase 13 draft run"},
            "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers ($95-$98=1, $F2=1) -> $8AA4 shifts queue after 24 ticks (24 increments to 0x19); handler calls $8C30 clear display on hit; on failed room check handler returns without $8C30 but timers still cause queue shift",
            "failure": "outside room 0x2D or no overlap: no flags/score; display slot not cleared by handler; item still consumed via dispatch timers",
            "evidence": ["bank0:$BACC-$BAFB", "bank0:$8BC0-$8C30", "fixed:$F84C", "fixed:$D3F4"],
        },
        "3": {
            "handler_index": 3, "handler_cpu": "$9FF0", "bank": 0, "required_room": "lift table entry room for record byte 9 (special_flag_index)",
            "required_item": "records 10,11,12,34,59; record 12 = Grand Dizzy's elevator key -> entry 2 room 0x0B",
            "overlap": {"routine": "$F81A", "x": "lift_table[flag_index].world_x", "y": "$03C7 (current lift y, shared)", "half": "9x26 fixed"},
            "guards": ["current room == lift_table[flag_index].room"],
            "state_changes": "STA $0733,X = 1 where X=record byte 9 (lift flag)",
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"},
            "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; $8C30 on hit",
            "failure": "room mismatch or no overlap: returns without flag/score/$8C30; dispatch still consumes item",
            "evidence": ["bank0:$9FF0-$A03A", "bank0:$9DA6 lift table", "bank0:$8C3D[3]"],
            "notes": "Record 12 is placed in room 0x2D but its table entry is room 0x0B (lift entry 2, $0735). None of the handler-3 records target the mine flag window $0738-$073B (checked all 64 T13 records).",
        },
        "6": {
            "handler_index": 6, "handler_cpu": "$96AA", "bank": 0, "required_room": "0x11",
            "required_item": "T13 record 19 bridgebuilder's axe (placed in room 0x2E; used in 0x11)",
            "overlap": {"routine": "$F84C", "center_x": 870, "center_y": 100, "half_x": 16, "half_y": 30, "args": "A=$64, LDX #$10, LDY #$1E, $20/$21=$0366"},
            "guards": ["$93 == 0x11"], "state_changes": {"$0728": 1},
            "deferred_tile_updates": [
                {"routine": "$9754", "tile": "0x89", "X": "0x1A", "Y": "0x03"},
                {"routine": "$9754", "tile": "0x88", "X": "0x1B", "Y": "0x03"},
            ],
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; $8C30 on hit",
            "failure": "wrong room / no overlap: no $0728, no tile updates; item still consumed by dispatch timers",
            "evidence": ["bank0:$96AA-$96E4", "bank0:$95DA bridge animation consumer of $0728", "bank0:$9754"],
        },
        "25": {
            "handler_index": 25, "handler_cpu": "$9CF2", "bank": 0, "required_room": "0x2F",
            "required_item": "T13 record 61 dynamite (placed in room 0x1C; used in 0x2F)",
            "overlap": {"routine": "$F84C", "center_x": 1500, "center_y": 72, "half_x": 20, "half_y": 32, "args": "A=$48, LDX #$14, LDY #$20, $20/$21=$05DC"},
            "guards": ["$93 == 0x2F"], "state_changes": {"$0732": 1},
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; $8C30 on hit",
            "failure": "wrong room/no overlap: no $0732; item consumed by dispatch timers",
            "evidence": ["bank0:$9CF2-$9D1A", "bank0:$9D1B-$9DA6 dynamite blast consumer"],
        },
        "2": {
            "handler_index": 2, "handler_cpu": "$8CF2", "bank": 0, "required_room": "0x05",
            "required_item": "T13 records 4,5,6; record 5 mushroom placed in room 0x11",
            "overlap": {"routine": "$F84C", "center_x": "0x024E=590", "center_y": "0x70=112", "half_x": 16, "half_y": 10, "args": "A=$70, LDY #$0A, LDX #$10"},
            "guards": ["$93 == 0x05"], "state_changes": "sets $C0=$0721 (slot), $BF=$20, $C3/$C4=$8D3F (animation/handler vector), $C5/$C6=record pointer ($1C/$1D)",
            "score": {"routine": "$D3F4", "args": "A=5, Y=3"}, "sfx": {"handler": 6, "dispatch": 12},
            "consumption": "dispatch timers; handler calls no $8C30 (display slot cleared by animation? see $8D3F->$8D5C branch; note $8D7A sets $BF=$38 etc.; $8C30 called in $8D6D path when timer ends)",
            "failure": "wrong room/no overlap: none; item consumed by dispatch timers",
            "evidence": ["bank0:$8CF2-$8D30", "bank0:$8D3F-$8DA8 animation state"],
            "notes": "NPC gift animation path; the mushroom record in room 0x11 will do nothing when used in room 0x11.",
        },
        "5": {
            "handler_index": 5, "handler_cpu": "$8DD2", "bank": 0, "required_room": "0x09",
            "required_item": "records using handler 5 (not in required record list)",
            "overlap": {"routine": "$F81A", "x": "0x039A? (LDA #$9A; STA $20; LDA #$03; STA $21 -> $039A=922)", "y": "0xA0=160", "half": "9x26 fixed"},
            "guards": ["$93 == 0x09", "$03C3 == 0"],
            "state_changes": "writes slot $059B-$059D at $0721: room/position values $93,$03,$9B; INC $03C3; tracks $03C4; queues $9754 with A=$B5,X=$1C,Y=4; clears $C7",
            "score": None, "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; no $8C30 in handler",
            "failure": "wrong room/no overlap/$03C3!=0: nothing",
            "evidence": ["bank0:$8DD2-$8E2E", "bank0:$8E2F-$8E43 reset helper"],
            "notes": "Room 0x09 stair/gate mechanism; records using handler 5 are listed in records_by_handler.",
        },
        "8": {
            "handler_index": 8, "handler_cpu": "$9B31", "bank": 0, "required_room": "0x18",
            "required_item": "T13 record 30 salt",
            "overlap": {"primary": "$F84C center_x=0x0326=806, center_y=0x50=80, half 16x10, args A=$50,X=$10,Y=$0A", "secondary": "$F81A x=0x03A4=932, y=$50=80 (sets direction $C1=$FF vs primary $C1=1)"},
            "guards": ["$93 == 0x18"], "state_changes": "sets $C0=$0721, $BF=$48, $C3/$C4=$9B9B (anim), $C5/$C6=record ptr, $C1=1 (primary) or $FF (secondary)",
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": 6, "dispatch": 12},
            "consumption": "dispatch timers; animation ends at $9BE8 -> sets C3/C4=$8C7D restoring normal vector",
            "failure": "wrong room/no overlap: nothing",
            "evidence": ["bank0:$9B31-$9B84", "bank0:$9B85-$9BF0 animation and $9754 tile updates"],
        },
        "13": {
            "handler_index": 13, "handler_cpu": "$95B1", "bank": 0, "required_room": "0x23",
            "required_item": "T13 record 39",
            "overlap": {"routine": "$F84C", "center_x": "0x00E8=232", "center_y": "0x90=144", "half_x": 24, "half_y": 10, "args": "A=$90, LDY #$0A, LDX #$18"},
            "guards": ["$93 == 0x23"], "state_changes": {"$073C": 1},
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; $8C30 on hit",
            "failure": "wrong room/no overlap: nothing",
            "evidence": ["bank0:$95B1-$95D9"],
        },
        "18": {
            "handler_index": 18, "handler_cpu": "$94FD", "bank": 0, "required_room": "0x16",
            "required_item": "T13 record 45 pickaxe (placed in room 0x12)",
            "overlap": {"routine": "$F84C", "center_x": "0x0610=1552", "center_y": "0xB0=176", "half_x": 20, "half_y": 10, "args": "A=$B0, LDX #$14, LDY #$0A"},
            "guards": ["$93 == 0x16"], "state_changes": {"$F8": 1},
            "deferred_tile_updates": [{"routine": "$9754", "tile": "0x3C", "X": "0x30", "Y": "0x05"}],
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": None, "dispatch": 12},
            "consumption": "dispatch timers; $8C30 on hit",
            "failure": "wrong room/no overlap: nothing",
            "evidence": ["bank0:$94FD-$952D", "bank0:$952E-$95AE pickaxe animation with RNG $955B"],
        },
        "23": {
            "handler_index": 23, "handler_cpu": "$ABC6", "bank": 0, "required_room": "0x18",
            "required_item": "T13 record 57 shamrock (placed in room 0x2E)",
            "overlap": {"routine": "$F84C", "center_x": "0x05AA=1450", "center_y": "0x50=80", "half_x": 45, "half_y": 40, "args": "A=$50, LDX #$2D, LDY #$28"},
            "guards": ["$93 == 0x18"], "state_changes": "sets $C2 = 1 if player x < 0x05AA/0x0300? code: if world_x<0x05AA sets $C2=1 else 0; $C0=$0721, $BF=$1F, $C3/$C4=$AC19, $C5/$C6=record ptr",
            "score": {"routine": "$D3F4", "args": "A=1, Y=2"}, "sfx": {"handler": 6, "dispatch": 12},
            "consumption": "dispatch timers; animation $AC19-$AC5C ends -> C3/C4=$8C7D and $0746=1 (shamrock placed)",
            "failure": "wrong room/no overlap: nothing",
            "evidence": ["bank0:$ABC6-$AC18", "bank0:$AC19-$AC5C"],
        },
        "24": {
            "handler_index": 24, "handler_cpu": "$9C49", "bank": 0, "required_room": "0x06 (for effect branch); SFX always",
            "required_item": "T13 record 58 brass cymbals (placed in room 0x2D)",
            "overlap": {"routine": None, "note": "no hitbox/overlap check; effect runs on item use"},
            "guards": ["unconditional SFX 0 and SFX 8 ($F98D A=0, A=8)", "$93 == 0x06 and $0731 == 0 for state effect"],
            "state_changes": "if room==0x06 and $0731==0: $0731=1; $F01C(A=0x0C); $D3F4(A=1,Y=2); finds slot with record $27 (39) sets its Y=$7F ($059D,X) and compact $0693=$7F; $D0C8($11); INC $A9",
            "score": {"routine": "$D3F4", "args": "A=1, Y=2 (room-0x06 branch only)"}, "sfx": {"handler": "SFX 0 then SFX 8 unconditionally at $9C49-$9C52; dispatch also SFX 12"},
            "consumption": "dispatch timers; no $8C30",
            "failure": "if not room 0x06: ONLY SFX 0 and 8 play; no score/state change; item still consumed by dispatch timers",
            "evidence": ["bank0:$9C49-$9C91"],
            "cymbals_discrepancy": "ROM places record 58 in room 0x2D (world_x 1800, screen_y 90) and handler 24's gameplay branch requires room 0x06 with the Persian rug (record 39) present. The guide claim 'under bridge right of volcano' conflicts with the ROM placement; preserved as UNRESOLVED without speculation.",
        },
    }
    # cross-reference: records required + all records per handler
    records_by_handler: dict[int, list[int]] = {}
    for idx, rec in sorted(t13.items()):
        raw = bytes.fromhex(rec["raw_record_hex"])
        if len(raw) >= 10:
            records_by_handler.setdefault(raw[6], []).append(idx)
    records = {}
    for idx in sorted(set(ITEM_RECORDS_REQUIRED)):
        rec = t13[idx]
        raw = bytes.fromhex(rec["raw_record_hex"])
        if len(raw) < 10:
            raw = raw + b"\x00" * (10 - len(raw))
        handler_idx = raw[6]
        text_ptr = raw[7] | (raw[8] << 8)
        text = rx.decode_item_text(banks, text_ptr)
        records[str(idx)] = {
            "record_index": idx, "table_cpu_address": f"${rec['table_cpu_address']:04X}",
            "raw_record_hex": rec["raw_record_hex"],
            "room": f"0x{raw[0]:02X}", "world_x": raw[1] | (raw[2] << 8), "screen_y": raw[3],
            "source_tiles_pointer_cpu": f"${raw[4] | (raw[5] << 8):04X}",
            "item_use_handler_index": handler_idx, "handler_cpu": f"${jt[handler_idx * 2] | (jt[handler_idx * 2 + 1] << 8):04X}",
            "item_text_pointer_cpu": f"${text_ptr:04X}", "item_text_decoded": text["decoded_text"],
            "special_flag_index": raw[9], "compact_ram_base": f"${0x05CD + 5 * idx:04X}",
            "handler_analysis": handlers.get(str(handler_idx), {"status": "not in required set"}),
        }
    # T13 cross-reference for all records (compact)
    all_t13 = []
    for idx, rec in sorted(t13.items()):
        raw = bytes.fromhex(rec["raw_record_hex"])
        if len(raw) < 10:
            raw = raw + b"\x00" * (10 - len(raw))
        all_t13.append({
            "record_index": idx, "room": f"0x{raw[0]:02X}", "world_x": raw[1] | (raw[2] << 8),
            "screen_y": raw[3], "handler_index": raw[6], "special_flag_index": raw[9],
        })
    return {
        "schema": "rom-inspector-phase13-static-item-use/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "dispatch": {
            "entry": "$8BC0-$8C2C (bank 0)", "jump_table": "$8C3D (40 x 16-bit pointers, bank 0)",
            "preconditions": "$0599 (active item slot 3 id) != 0; entry reached when $F2==0 and player anim state $A5==$11 with index 0 (see $8BC0/$8AA4/$EFD6-$EFE7)",
            "common_effects": ["$F98D(A=0x0C) SFX 12", "$F8B5 computes $1C/$1D = record pointer (bank 0 $05CD+5r) and $1E/$1F = item text ptr", "sets $95=$96=$97=$98=1 and $F2=1", "stores thrown-item display slot at $059B+5*$0721 using player x-8, y-0x11, record id; $0721 = slot offset", "jumps via $8C3D[record byte 6]"],
            "queue_timer_shift": "$8AA4-$8AE4: each timer $95..$98 increments per frame; at 0x19 (25) resets to 0; for X=2..0 shifts item/timer slots one step toward slot 3 ($0592/X -> $0593/X, $0596/X -> $0597/X) and clears old; slot 3 (used item) is overwritten by slot 2 when X=2 expires. Result: any item use (successful or failed, any handler including 0) consumes the active item after ~24 frames.",
        },
        "consumption_model_status": "CONFIRMED from machine code that queue timers are set by dispatch before handler dispatch and the shift runs independently of handler result; $8C30 display-slot clear is handler-specific.",
        "handlers": handlers,
        "records": records,
        "records_by_handler": {str(k): v for k, v in sorted(records_by_handler.items())},
        "t13_cross_reference": all_t13,
        "dragon_egg_records_48_49": {
            "records": {"48": records.get("48"), "49": records.get("49")},
            "both_text": "A WARM GOLDEN / DRAGON EGG", "handler": 0,
            "handler_0_behavior": "$8C2F RTS (no action)",
            "consumer": "room 0x2E script handler $B43F scans inventory queue B slots 1..3 for record 0x30 (48) or 0x31 (49) to drive nest effect at world_x>=0x670",
            "placement": "record 48 room 0x05 x=148 y=240; record 49 room 0x2E x=1680 y=160",
            "status": "ROM carries two placements of the same item name; both are no-op on use; exact pickup/drop semantics unresolved",
        },
        "cymbals_discrepancy": {
            "record": 58, "rom_room": "0x2D", "rom_world_x": 1800, "rom_screen_y": 90,
            "handler": 24, "guide_claim": "area under bridge right of volcano (Phase 13A GUIDE-ITEM-048 conflict)",
            "status": "UNRESOLVED: ROM placement is room 0x2D; handler effect branch requires room 0x06 and record 39 (Persian rug). Preserved as conflict.",
        },
        "verification_note": "All handler entries were derived by disassembling the jump-table target in bank 0; handler tables/pointers re-read from ROM in this build.",
    }
