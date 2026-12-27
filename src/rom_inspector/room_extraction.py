"""Phase 13 static-first universal room extraction (ROM-only, deterministic).

Reads only the original ROM image.  Every extracted structure carries explicit
bank/CPU/PRG/file-offset provenance.  No emulator capture is read.

Canonical structures (verified against ROM bytes in this module):
  * T01 room pointer table        bank 1, $8003-$8068, 51 little-endian pointers
  * Room headers                  bank 1, 22 bytes per header
      [0] width in 4-tile blocks, [1..2] start coord word,
      [3..4] descriptor table pointer, [5..8] exit list pointers 1/2,
      [9] descriptor table bank, [10..11] collision aux pointer,
      [12..13] palette block pointer, [14..15] inline CHR list pointer,
      [16..17] description pointer, [18..19] aux pointer 2 (room script stream),
      [20..21] room map pointer (bank 2)
  * Room maps                     bank 2, width_blocks * 6 bytes
  * Tile descriptors              header descriptor bank, 17 bytes each
      (16 tile ids row-major 4x4 + 1 attribute byte)
  * Collision aux table           bank 1, 32 bytes; solid = aux[tile>>3] & (0x80>>(tile&7))
      (routine fixed $DFE0-$E03A; $E02C proves the tile>>3 lookup via fixed $C200)
  * Palette block                 bank 1, 42 bytes = 3-byte sprite override + 3x13 variants
  * Fixed sprite palette stream   fixed $C1D2-$C1E1, room override at indices 13..15
  * T02 script table              bank 1, $86CE, 3-byte records, sentinel FF 33 04
  * T02 frame handler table       bank 1, $9F8C (13 x 16-bit pointers)
  * T02 init handler table        bank 1, $9FA9 (13 x 16-bit pointers)
  * T13 object table              fixed $F599, 64 x 10-byte records
  * Item-use jump table           bank 0, $8C3D (40 x 16-bit pointers)
  * Room script stream            bank 1 at header aux_pointer_2, 2-byte shim pointers
      + parameters terminated by 00 00; dispatcher fixed $F48A (selects bank 0)
  * Exit lists                    fixed bank, 3-byte records [threshold LE, target],
      terminated inclusively by threshold $FFFF
  * Scripted transitions          bank 0, $A5E1, 31 x 13-byte records

CLI:
    python -m rom_inspector.room_extraction --out output/semantic-model-v2/phase-13-static/rooms \
        --rooms 0x11,0x2D,0x2E,0x2F
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

try:  # package import
    from rom_inspector import chr_operation_discovery as od
    from rom_inspector import chr_ram_scenarios as sc
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
    from rom_inspector import room_architecture as ra
except ImportError:  # direct execution fallback
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_operation_discovery as od
    from rom_inspector import chr_ram_scenarios as sc
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
    from rom_inspector import room_architecture as ra

MODULE_IDENTITY = "rom_inspector.room_extraction"
MODULE_VERSION = "1.0.0"
SCHEMA = "rom-inspector-phase13-static-room/1"

ROM_RELATIVE_PATH = (
    "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
)
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
TARGET_ROOMS = (0x11, 0x2D, 0x2E, 0x2F)

# Natural visit order documented in the Phase 12/13 reference path:
# Room 0 (new game) -> 0x0E -> 0x0F -> 0x11 -> 0x2D -> 0x2E -> 0x2F.
NATURAL_VISIT_ROOMS = (0x0E, 0x0F, 0x11, 0x2D, 0x2E, 0x2F)

FIXED_BANK = 15
FIXED_BASE = 0xC000
SWITCH_BASE = 0x8000
BANK_SIZE = 0x4000

# Fixed bank tables/routines used as evidence anchors.
MAP_BANK = 2
COLLISION_MASK_TABLE_CPU = 0xE03B  # 80 40 20 10 08 04 02 01
COLLISION_ROUTINE = (0xDFE0, 0xE03A)
TILE_GROUP_TABLE_CPU = 0xC200  # fixed ROM: i>>3 for i in 0..255
T02_FRAME_TABLE_CPU = 0x9F8C
T02_INIT_TABLE_CPU = 0x9FA9
T02_HANDLER_COUNT = 13
ITEM_USE_JUMP_TABLE_CPU = 0x8C3D
ITEM_USE_JUMP_TABLE_COUNT = 40
T13_TABLE_CPU = 0xF599
T13_RECORD_SIZE = 10
T13_RECORD_COUNT = 64
SPRITE_PALETTE_BASE_CPU = 0xC1D2
SPRITE_PALETTE_BASE_LEN = 16

# Room-script shim table (fixed $F482-$F507 dispatcher + fixed/bank shims).
# param_count is derived from each shim's machine code:
#   $F4E1 (fixed): reads 3 stream bytes into $20/$21/$22 (world_x LE, screen_y)
#   $F4DB (fixed): $F4BE reads 1 stream byte into $34 (priority threshold)
#   all other target shims read 0 parameter bytes.
ROOM_SCRIPT_SHIMS: dict[int, dict[str, Any]] = {
    0x95DA: {"kind": "bridge_animation", "handler_cpu": 0x95DA, "handler_bank": 0, "param_count": 0,
             "evidence": "fixed:$F48A jumps to bank-0 handler; stream shim $95DA"},
    0x87A5: {"kind": "region_decor_b1_room11", "handler_cpu": 0x87A5, "handler_bank": 0, "param_count": 0},
    0x87C7: {"kind": "region_decor_b1_room2d", "handler_cpu": 0x87C7, "handler_bank": 0, "param_count": 0},
    0xFC2B: {"kind": "bank8_presentation", "handler_cpu": 0xB9FA, "handler_bank": 8, "param_count": 0,
             "shim_bank": 15, "evidence": "fixed $FC2B: LDA #$08; STA $C012; JMP $B9FA"},
    0xA30D: {"kind": "decor_animation_room11", "handler_cpu": 0xA30D, "handler_bank": 0, "param_count": 0},
    0xA2F9: {"kind": "decor_animation_room2f", "handler_cpu": 0xA2F9, "handler_bank": 0, "param_count": 0},
    0x8966: {"kind": "t13_slot_scan", "handler_cpu": 0x8966, "handler_bank": 0, "param_count": 0},
    0xB252: {"kind": "bonus_entity_group_room11", "handler_cpu": 0xB252, "handler_bank": 0, "param_count": 0},
    0xB129: {"kind": "bonus_entity_group_room2f", "handler_cpu": 0xB129, "handler_bank": 0, "param_count": 0},
    0xF9D6: {"kind": "ambient_bank14_effect_befc", "handler_cpu": 0xBEFC, "handler_bank": 14, "param_count": 0,
             "shim_bank": 15, "evidence": "fixed $F9D6: LDA #$0E; STA $C018; JMP $BEFC"},
    0xF9DE: {"kind": "ambient_bank14_effect_bee1", "handler_cpu": 0xBEE1, "handler_bank": 14, "param_count": 0,
             "shim_bank": 15, "evidence": "fixed $F9DE: LDA #$0E; STA $C018; JMP $BEE1"},
    0xF9E6: {"kind": "ambient_bank14_effect_bed4", "handler_cpu": 0xBED4, "handler_bank": 14, "param_count": 0,
             "shim_bank": 15, "evidence": "fixed $F9E6: LDA #$0E; STA $C018; JMP $BED4"},
    0xBAFC: {"kind": "control_machine_draw", "handler_cpu": 0xBAFC, "handler_bank": 0, "param_count": 0},
    0xF4DB: {"kind": "oam_priority_pass_alt", "handler_cpu": 0xB8D3, "handler_bank": 8, "param_count": 1,
             "shim_bank": 15, "evidence": "fixed $F4DB: JSR $F4BE (reads 1 stream byte -> $34); JMP $B8D3"},
    0xF4B8: {"kind": "oam_priority_pass", "handler_cpu": 0xB8A3, "handler_bank": 8, "param_count": 1,
             "shim_bank": 15, "evidence": "fixed $F4DB: JSR $F4BE (reads 1 stream byte -> $34); JMP $B8D3"},
    0xF4E1: {"kind": "meter_bonus_object", "handler_cpu": 0x87E4, "handler_bank": 0, "param_count": 3,
             "shim_bank": 15, "evidence": "fixed $F4E1: reads 3 stream bytes -> $20/$21 (world_x LE), $22 (screen_y); JSR $87E4"},
    0x9DDC: {"kind": "vertical_lift_object", "handler_cpu": 0x9DDC, "handler_bank": 0, "param_count": 0},
    0x99A2: {"kind": "mine_cart_trigger", "handler_cpu": 0x99A2, "handler_bank": 0, "param_count": 0},
    0xB43F: {"kind": "dragon_egg_lair_effect", "handler_cpu": 0xB43F, "handler_bank": 0, "param_count": 0},
    0x9D1B: {"kind": "dynamite_blast_sequence", "handler_cpu": 0x9D1B, "handler_bank": 0, "param_count": 0},
}

# T02 handler metadata (bank 1 code; tables in bank 1).
T02_HANDLERS: dict[int, dict[str, Any]] = {
    0: {"kind": "vertical_meter_object", "frame_cpu": 0x919E, "init_cpu": 0x9FC3, "state_bytes": 2,
        "table_cpu": 0x8AB3, "table_stride": 4, "fields": ["world_x_lo", "world_x_hi", "state_min", "state_max"]},
    1: {"kind": "object_unmodeled", "frame_cpu": 0x929A, "init_cpu": 0x9FC3, "state_bytes": 2,
        "table_cpu": 0x8B97, "table_stride": 3, "fields": ["world_x_lo", "world_x_hi", "state_min"]},
    2: {"kind": "visited_object_a", "frame_cpu": 0x9365, "init_cpu": 0x9FC3, "state_bytes": 0,
        "table_cpu": 0x8BA0, "table_stride": 3, "fields": ["world_x_lo", "world_x_hi", "screen_y"]},
    3: {"kind": "visited_object_b", "frame_cpu": 0x93CA, "init_cpu": 0x9FC3, "state_bytes": 0,
        "table_cpu": 0x8C18, "table_stride": 3, "fields": ["world_x_lo", "world_x_hi", "screen_y"]},
    4: {"kind": "object_unmodeled", "frame_cpu": 0x9462, "init_cpu": 0x942F, "state_bytes": 4,
        "table_cpu": None, "table_stride": None, "fields": []},
    5: {"kind": "oscillating_bonus_object", "frame_cpu": 0x95D5, "init_cpu": 0x9FC3, "state_bytes": 2,
        "table_cpu": 0x8C8D, "table_stride": 5,
        "fields": ["world_x_lo", "world_x_hi", "y_min", "y_max", "rng_threshold"]},
    6: {"kind": "moving_meter_platform", "frame_cpu": 0x9734, "init_cpu": 0x969A, "state_bytes": 4,
        "table_cpu": 0x8E94, "table_stride": 8,
        "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "screen_y", "attr_or_tile", "interval", "meter_add"]},
    7: {"kind": "object_unmodeled", "frame_cpu": 0x985F, "init_cpu": 0x9FC3, "state_bytes": 1,
        "table_cpu": 0x8D23, "table_stride": 5, "fields": []},
    8: {"kind": "bouncing_meter_object", "frame_cpu": 0x9991, "init_cpu": 0x9924, "state_bytes": 5,
        "table_cpu": 0x8D4B, "table_stride": 7,
        "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"]},
    9: {"kind": "wandering_hazard_object", "frame_cpu": 0x9ADA, "init_cpu": 0x9FC3, "state_bytes": 5,
        "table_cpu": 0x8E01, "table_stride": 7,
        "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"]},
    10: {"kind": "horizontal_moving_platform", "frame_cpu": 0x9C51, "init_cpu": 0x9FC3, "state_bytes": 4,
         "table_cpu": 0x8F94, "table_stride": 8,
         "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "screen_y", "attr_or_tile", "interval", "meter_add"]},
    11: {"kind": "object_unmodeled", "frame_cpu": 0x9DF6, "init_cpu": 0x9D5C, "state_bytes": 4,
         "table_cpu": 0x908F, "table_stride": 8, "fields": []},
    12: {"kind": "visited_bonus_pickup", "frame_cpu": 0x9F13, "init_cpu": 0x9FC3, "state_bytes": 0,
         "table_cpu": 0x9074, "table_stride": 3, "fields": ["world_x_lo", "world_x_hi", "screen_y"]},
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rom_provenance(bank: int, cpu: int, length: int, base: int | None = None) -> dict[str, Any]:
    if base is None:
        base = FIXED_BASE if bank == FIXED_BANK else SWITCH_BASE
    prg_offset = bank * BANK_SIZE + (cpu - base)
    return {
        "bank": bank,
        "cpu_address": f"${cpu:04X}",
        "cpu_address_int": cpu,
        "length": length,
        "prg_offset": prg_offset,
        "prg_offset_hex": f"0x{prg_offset:05X}",
        "rom_file_offset": prg_offset + 16,
        "rom_file_offset_hex": f"0x{prg_offset + 16:05X}",
    }


def load_rom(repo_root: str | Path) -> bytes:
    path = Path(repo_root) / ROM_RELATIVE_PATH
    data = path.read_bytes()
    digest = sha256_bytes(data)
    if digest != ROM_SHA256:
        raise SystemExit(f"ROM SHA-256 mismatch: {digest} != {ROM_SHA256}")
    if len(data) != 16 + 16 * BANK_SIZE:
        raise SystemExit(f"unexpected ROM size {len(data)}")
    return data


def prg_banks(rom: bytes) -> list[bytes]:
    prg = rom[16:]
    return [prg[i * BANK_SIZE:(i + 1) * BANK_SIZE] for i in range(16)]


def bank_read(banks: list[bytes], bank: int, cpu: int, length: int) -> bytes:
    base = FIXED_BASE if bank == FIXED_BANK else SWITCH_BASE
    off = cpu - base
    if off < 0 or off + length > BANK_SIZE:
        raise SystemExit(f"read ${cpu:04X}+{length} outside bank {bank} window")
    return banks[bank][off:off + length]


def decode_item_text(banks: list[bytes], cpu_ptr: int) -> dict[str, Any]:
    """Decode a bank-1 item text record: 2 prefix bytes, ASCII-ish text, $FF terminator,
    $FE line break.  Font digraphs (uppercase+lowercase duplicate, e.g. Mm/Ww) are collapsed."""
    raw = bank_read(banks, 1, cpu_ptr, 96)
    end = raw.find(0xFF)
    if end < 0:
        raise SystemExit(f"item text at ${cpu_ptr:04X} not terminated")
    record = raw[:end + 1]
    body = record[2:end]
    chars: list[str] = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == 0xFE:
            chars.append(" / ")
            i += 1
            continue
        if i + 1 < len(body) and 0x41 <= ch <= 0x5A and body[i + 1] == ch + 0x20:
            chars.append(chr(ch))
            i += 2
            continue
        chars.append(chr(ch))
        i += 1
    return {
        "item_text_pointer_cpu": f"${cpu_ptr:04X}",
        "prefix_hex": record[:2].hex(),
        "raw_bytes_hex": record.hex(),
        "decoded_text": "".join(chars),
        "provenance": rom_provenance(1, cpu_ptr, len(record)),
    }


def _chr_timeline_cache(prg: cv.BankedPrg) -> dict[str, Any]:
    """ROM-only CHR-RAM reconstruction along the documented natural visit path."""
    visits: list[tuple[str, int | None, list[Any], str]] = [
        ("room_0_full", 0,
         od.discover_intro_prelude_ops(prg, prefix="R0P") + od.discover_new_game_transition_ops(prg, 0, prefix="R0N"),
         "intro prelude + new-game transition ($EF2B/$92AA) + room-0 enter"),
    ]
    for rid in NATURAL_VISIT_ROOMS:
        visits.append((f"room_{rid:02x}_visit1", rid,
                       od.discover_room_change_ops(prg, rid, prefix=f"RC{rid:02X}"),
                       f"ordinary room_change into room 0x{rid:02X}"))
    ops_acc: list[Any] = []
    states: dict[int, dict[str, Any]] = {}
    state_list: list[dict[str, Any]] = []
    for state_id, rid, ops, desc in visits:
        ops_acc = ops_acc + list(ops)
        tl = sc.ChrRamTimeline()
        for i, op in enumerate(ops_acc, start=1):
            tl.apply(replace(op, sequence_number=i))
        cov = tl.coverage()
        if cov["unknown_bytes"] != 0:
            raise SystemExit(f"CHR timeline state {state_id} has {cov['unknown_bytes']} unknown bytes")
        img = bytes(tl.reconstructed_bytes())
        record = {
            "state_id": state_id,
            "room_id": rid,
            "description": desc,
            "operations_applied": len(ops_acc),
            "known_bytes": cov["known_bytes"],
            "unknown_bytes": cov["unknown_bytes"],
            "chr_sha256": sha256_bytes(img),
            "chr_bytes": img,
        }
        if rid is not None:
            states[rid] = record
        state_list.append({k: v for k, v in record.items() if k != "chr_bytes"})
    catalog = [
        {
            "sequence_number": i,
            "operation_id": op.operation_id,
            "operation_type": op.operation_type,
            "label": op.label,
            "loader": op.loader,
            "physical_prg_bank": op.physical_prg_bank,
            "source_cpu": f"${op.source_cpu_address:04X}" if op.source_cpu_address is not None else None,
            "destination_ppu": f"${op.destination_start:04X}-${op.destination_end:04X}",
            "decoded_size": op.decoded_size,
            "decoded_sha256": op.decoded_sha256(),
            "table_index": op.table_index,
            "table_reference": op.table_reference,
        }
        for i, op in enumerate(ops_acc, start=1)
    ]
    return {"states": states, "state_list": state_list, "operations": catalog}


def _t02_handler_table(banks: list[bytes]) -> dict[int, dict[str, Any]]:
    frame_raw = bank_read(banks, 1, T02_FRAME_TABLE_CPU, T02_HANDLER_COUNT * 2)
    init_raw = bank_read(banks, 1, T02_INIT_TABLE_CPU, T02_HANDLER_COUNT * 2)
    out: dict[int, dict[str, Any]] = {}
    for idx in range(T02_HANDLER_COUNT):
        frame = frame_raw[idx * 2] | (frame_raw[idx * 2 + 1] << 8)
        init = init_raw[idx * 2] | (init_raw[idx * 2 + 1] << 8)
        meta = dict(T02_HANDLERS.get(idx, {}))
        meta.setdefault("kind", "unknown")
        out[idx] = {
            "handler_index": idx,
            "frame_cpu": frame,
            "frame_cpu_hex": f"${frame:04X}",
            "init_cpu": init,
            "init_cpu_hex": f"${init:04X}",
            "handler_bank": 1,
            "kind": meta.get("kind"),
            "state_bytes": meta.get("state_bytes"),
            "table_cpu": meta.get("table_cpu"),
            "table_stride": meta.get("table_stride"),
            "fields": meta.get("fields", []),
            "frame_table_entry": rom_provenance(1, T02_FRAME_TABLE_CPU + idx * 2, 2),
            "init_table_entry": rom_provenance(1, T02_INIT_TABLE_CPU + idx * 2, 2),
        }
    return out


def _decode_t02_placement(banks: list[bytes], handler_index: int, parameter: int) -> dict[str, Any] | None:
    meta = T02_HANDLERS.get(handler_index)
    if not meta or meta.get("table_cpu") is None:
        return None
    stride = int(meta["table_stride"])
    table_cpu = int(meta["table_cpu"])
    entry_cpu = table_cpu + parameter * stride
    raw = bank_read(banks, 1, entry_cpu, stride)
    fields = list(meta["fields"])
    vals = {fields[i]: raw[i] for i in range(min(len(fields), len(raw)))}
    placement: dict[str, Any] = {
        "table_cpu": f"${table_cpu:04X}",
        "table_entry_cpu": f"${entry_cpu:04X}",
        "table_stride": stride,
        "raw_bytes_hex": raw.hex(),
        "fields": vals,
        "provenance": rom_provenance(1, entry_cpu, stride),
    }
    kind = meta["kind"]
    if kind in ("vertical_meter_object", "visited_object_a", "visited_object_b", "oscillating_bonus_object",
                "visited_bonus_pickup", "object_unmodeled") and "world_x_lo" in vals:
        placement["world_x"] = vals["world_x_lo"] | (vals["world_x_hi"] << 8)
        if "screen_y" in vals:
            placement["screen_y"] = vals["screen_y"]
        elif "state_min" in vals:
            placement["state_range"] = [vals["state_min"], vals.get("state_max", vals["state_min"])]
        elif "y_min" in vals:
            placement["y_range"] = [vals["y_min"], vals["y_max"]]
    elif kind in ("moving_meter_platform", "horizontal_moving_platform", "bouncing_meter_object",
                  "wandering_hazard_object"):
        placement["x_min"] = vals["x_min_lo"] | (vals["x_min_hi"] << 8)
        placement["x_max"] = vals["x_max_lo"] | (vals["x_max_hi"] << 8)
        if "screen_y" in vals:
            placement["screen_y"] = vals["screen_y"]
        else:
            placement["y_range"] = [vals["y_min"], vals["y_max"]]
    return placement


def _decode_script_stream(banks: list[bytes], stream_ptr: int) -> dict[str, Any]:
    data = bank_read(banks, 1, stream_ptr, 128)
    off = 0
    entries: list[dict[str, Any]] = []
    while True:
        if off + 2 > len(data):
            raise SystemExit(f"room script stream ${stream_ptr:04X} unterminated")
        lo = data[off]
        hi = data[off + 1]
        if hi == 0:
            raw = data[:off + 2]
            break
        shim = lo | (hi << 8)
        if shim not in ROOM_SCRIPT_SHIMS:
            entries.append({
                "order": len(entries),
                "stream_offset": off,
                "shim_cpu": f"${shim:04X}",
                "handler_cpu": None,
                "handler_bank": None,
                "kind": "unresolved_unknown_shim",
                "parameter_bytes_hex": "",
                "parameters": {},
                "provenance": rom_provenance(1, stream_ptr + off, 2),
            })
            raw = data[:off + 2]
            return {
                "stream_pointer_cpu": f"${stream_ptr:04X}",
                "stream_bank": 1,
                "stream_bytes_hex": raw.hex(),
                "stream_length": len(raw),
                "terminator_hex": None,
                "entry_count": len(entries),
                "complete": False,
                "unresolved_note": f"unknown shim ${shim:04X} at stream offset {off}; decoding stopped",
                "entries": entries,
                "dispatcher": {"cpu": "$F482-$F4B7", "note": "reads shim pointer from bank-1 stream then LDA #0; STA $C00A selects bank 0 before JMP ($001C)"},
                "provenance": rom_provenance(1, stream_ptr, len(raw)),
            }
        spec = ROOM_SCRIPT_SHIMS[shim]
        n = int(spec["param_count"])
        params_raw = data[off + 2:off + 2 + n]
        params: dict[str, Any] = {}
        if spec["kind"] == "meter_bonus_object" and n == 3:
            params = {"world_x": params_raw[0] | (params_raw[1] << 8), "screen_y": params_raw[2]}
        elif spec["kind"] == "oam_priority_pass_alt" and n == 1:
            params = {"priority_threshold": params_raw[0]}
        entries.append({
            "order": len(entries),
            "stream_offset": off,
            "shim_cpu": f"${shim:04X}",
            "handler_cpu": f"${spec['handler_cpu']:04X}",
            "handler_bank": spec["handler_bank"],
            "shim_bank": spec.get("shim_bank", 0),
            "kind": spec["kind"],
            "parameter_bytes_hex": params_raw.hex(),
            "parameters": params,
            "provenance": rom_provenance(1, stream_ptr + off, 2 + n),
        })
        off += 2 + n
    return {
        "stream_pointer_cpu": f"${stream_ptr:04X}",
        "stream_bank": 1,
        "stream_bytes_hex": raw.hex(),
        "stream_length": len(raw),
        "terminator_hex": raw[-2:].hex(),
        "complete": True,
        "entry_count": len(entries),
        "entries": entries,
        "dispatcher": {"cpu": "$F482-$F4B7", "note": "reads shim pointer from bank-1 stream then LDA #0; STA $C00A selects bank 0 before JMP ($001C)"},
        "provenance": rom_provenance(1, stream_ptr, len(raw)),
    }


def extract_room(room_id: int, repo_root: str | Path = ".", *,
                 rom: bytes | None = None, chr_cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract the complete static representation of one room from the ROM."""
    if rom is None:
        rom = load_rom(repo_root)
    banks = prg_banks(rom)
    prg_bytes = rom[16:]
    prg = cv.BankedPrg(prg_bytes)
    headers = ra.parse_t01_headers(prg)
    header = next(h for h in headers if h.room_id == room_id)
    if not header.is_standard_header:
        raise SystemExit(f"room 0x{room_id:02X} is not a standard 22-byte header room")
    hdr_dict = header.to_dict()
    width_blocks = int(header.width_in_4tile_blocks)
    height_blocks = 6
    width_tiles = width_blocks * 4
    height_tiles = height_blocks * 4

    # Map and descriptors.
    map_cpu = int(header.map_pointer)
    map_raw = bank_read(banks, MAP_BANK, map_cpu, width_blocks * height_blocks)
    desc_bank = int(header.descriptor_table_bank)
    desc_cpu = int(header.descriptor_table_pointer)
    used_indices = sorted(set(map_raw))
    max_idx = max(used_indices)
    desc_span = bank_read(banks, desc_bank, desc_cpu, (max_idx + 1) * 17)

    # Collision aux (bank 1, 32 bytes at header aux_pointer_1).
    aux_cpu = int(header.aux_pointer_1)
    aux_raw = bank_read(banks, 1, aux_cpu, 32)
    masks = [0x80 >> (i) for i in range(8)]

    def solid(tile: int) -> bool:
        return bool(aux_raw[tile >> 3] & (0x80 >> (tile & 7)))

    descriptors: dict[str, Any] = {}
    for idx in used_indices:
        raw = desc_span[idx * 17:(idx + 1) * 17]
        tile_ids = list(raw[:16])
        descriptors[str(idx)] = {
            "descriptor_index": idx,
            "tile_ids_4x4_row_major": tile_ids,
            "tile_ids_hex": raw[:16].hex(),
            "attribute_byte": raw[16],
            "attribute_byte_hex": f"0x{raw[16]:02X}",
            "attribute_quadrants_palette": {
                "top_left": raw[16] & 0x03,
                "top_right": (raw[16] >> 2) & 0x03,
                "bottom_left": (raw[16] >> 4) & 0x03,
                "bottom_right": (raw[16] >> 6) & 0x03,
            },
            "tile_solidity": [solid(t) for t in tile_ids],
            "provenance": rom_provenance(desc_bank, desc_cpu + idx * 17, 17),
        }

    tiles = bytearray(width_tiles * height_tiles)
    tile_palette = bytearray(width_tiles * height_tiles)
    collision = bytearray(width_tiles * height_tiles)
    attrs = bytearray(width_blocks * height_blocks)
    for by in range(height_blocks):
        for bx in range(width_blocks):
            idx = map_raw[by * width_blocks + bx]
            raw = desc_span[idx * 17:(idx + 1) * 17]
            attr = raw[16]
            attrs[by * width_blocks + bx] = attr
            for ty in range(4):
                for tx in range(4):
                    tile = raw[ty * 4 + tx]
                    pos = (by * 4 + ty) * width_tiles + (bx * 4 + tx)
                    tiles[pos] = tile
                    collision[pos] = 1 if solid(tile) else 0
                    qx = tx // 2
                    qy = ty // 2
                    shift = (qy * 2 + qx) * 2
                    tile_palette[pos] = (attr >> shift) & 0x03

    # Palettes.
    pal_cpu = int(header.palette_block_pointer)
    pal_block = bank_read(banks, 1, pal_cpu, 3 + 3 * 13)
    sprite_override = list(pal_block[0:3])
    variants = [list(pal_block[3 + i * 13:3 + (i + 1) * 13]) for i in range(3)]
    v0 = variants[0]
    bg_colors = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6],
                 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
    sprite_base = list(bank_read(banks, FIXED_BANK, SPRITE_PALETTE_BASE_CPU, SPRITE_PALETTE_BASE_LEN))
    sprite_colors = list(sprite_base)
    sprite_colors[13:16] = sprite_override

    # CHR-RAM timeline (ROM-only) + inline list detail.
    if chr_cache is None:
        chr_cache = _chr_timeline_cache(prg)
    if room_id in chr_cache["states"]:
        state = chr_cache["states"][room_id]
        chr_image = state["chr_bytes"]
        chr_info = {k: v for k, v in state.items() if k != "chr_bytes"}
        chr_info["method"] = "natural visit order room_0 -> " + " -> ".join(f"0x{r:02X}" for r in NATURAL_VISIT_ROOMS)
    else:
        base_state = chr_cache["states"][0]["chr_bytes"]
        tl = sc.ChrRamTimeline()
        ops = od.discover_intro_prelude_ops(prg, prefix="R0P") + od.discover_new_game_transition_ops(prg, 0, prefix="R0N") \
            + od.discover_room_change_ops(prg, room_id, prefix=f"RC{room_id:02X}")
        for i, op in enumerate(ops, start=1):
            tl.apply(replace(op, sequence_number=i))
        cov = tl.coverage()
        chr_image = None if cov["unknown_bytes"] else bytes(tl.reconstructed_bytes())
        chr_info = {
            "state_id": f"room_{room_id:02x}_direct",
            "room_id": room_id,
            "operations_applied": len(ops),
            "known_bytes": cov["known_bytes"],
            "unknown_bytes": cov["unknown_bytes"],
            "chr_sha256": sha256_bytes(chr_image) if chr_image is not None else None,
            "method": "room-0 new-game base + direct room_change ops; incomplete coverage reported honestly",
        }
    inline = cv.parse_room_inline_chr_list(prg, room_id)
    inline_ops = od.discover_inline_ops(prg, room_id, prefix=f"INL{room_id:02X}")
    inline_entries = []
    for entry, op in zip(inline["entries"], inline_ops):
        inline_entries.append({
            "entry_index": entry["entry_index"],
            "bank": entry["bank"],
            "tile_count": entry["tile_count"],
            "addr_unit": entry["addr_unit"],
            "region_selector": entry["region_selector"],
            "region": entry["region"],
            "source_cpu": f"${entry['source_cpu']:04X}",
            "source_cpu_int": entry["source_cpu"],
            "destination_ppu": f"${entry['destination_ppu']:04X}",
            "destination_ppu_int": entry["destination_ppu"],
            "list_cpu_address": f"${entry['list_cpu_address']:04X}",
            "raw_entry_hex": entry["raw_entry_hex"],
            "decoded_size": op.decoded_size,
            "decoded_sha256": op.decoded_sha256(),
            "provenance": rom_provenance(1, entry["list_cpu_address"], 5),
        })

    # T02 entries + handlers.
    t02_entries_all, t02_info = ra.parse_script_table(prg)
    handler_table = _t02_handler_table(banks)
    t02_entries = []
    for e in t02_entries_all:
        if e.room_id != room_id:
            continue
        h = handler_table.get(e.handler_index)
        rec = {
            "table_index": e.table_index,
            "cpu_address": f"${e.cpu_address:04X}",
            "raw_record_hex": e.raw_record_hex,
            "room_id": e.room_id,
            "handler_index": e.handler_index,
            "parameter": e.parameter,
            "handler": h,
            "placement": _decode_t02_placement(banks, e.handler_index, e.parameter),
            "dispatch_index_03d2": e.table_index & 0xFF,
            "visited_flag": {
                "group_byte_offset": bank_read(banks, FIXED_BANK, TILE_GROUP_TABLE_CPU + (e.table_index & 0xFF), 1)[0],
                "bit_mask": [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80][(e.table_index & 0xFF) & 7],
                "group_table_cpu": "$C200",
                "mask_table_cpu": "$F918",
            },
            "provenance": rom_provenance(1, e.cpu_address, 3),
        }
        t02_entries.append(rec)

    # T13 object records (fixed bank) for this room.
    t13_all = cv.parse_room_object_table(prg)
    t13_records = []
    for rec in t13_all["records"]:
        raw = bytes.fromhex(rec["raw_record_hex"])
        if rec["room_id"] != room_id:
            continue
        if len(raw) < 10:
            raw = raw + b"\x00" * (10 - len(raw))
        world_x = raw[1] | (raw[2] << 8)
        screen_y = raw[3]
        source_tiles = raw[4] | (raw[5] << 8)
        handler_idx = raw[6]
        text_ptr = raw[7] | (raw[8] << 8)
        special = raw[9]
        handler_cpu = cv.BankedPrg(b"") if False else None  # placeholder to keep import use explicit
        jt = bank_read(banks, 0, ITEM_USE_JUMP_TABLE_CPU + handler_idx * 2, 2)
        handler_cpu = jt[0] | (jt[1] << 8)
        t13_records.append({
            "record_index": rec["index"],
            "table_cpu_address": rec["table_cpu_address"],
            "raw_record_hex": rec["raw_record_hex"],
            "room_id": rec["room_id"],
            "world_x": world_x,
            "screen_y": screen_y,
            "source_tiles_pointer_cpu": f"${source_tiles:04X}",
            "item_use_handler_index": handler_idx,
            "item_use_handler_cpu": f"${handler_cpu:04X}",
            "item_text_pointer_cpu": f"${text_ptr:04X}",
            "item_text": decode_item_text(banks, text_ptr),
            "special_flag_index": special,
            "compact_ram_base": f"${0x05CD + 5 * rec['index']:04X}",
            "provenance": rom_provenance(FIXED_BANK, rec["table_cpu_address"], 10),
        })

    # Room script stream.
    stream_cpu = int(header.aux_pointer_2)
    stream = _decode_script_stream(banks, stream_cpu)

    # Exits / transitions / reachability.
    exits = ra.parse_exit_lists(prg, headers)
    room_exits = {
        "top": [t.to_dict() for t in exits.get(room_id, ()) if t.list_index == 1],
        "bottom": [t.to_dict() for t in exits.get(room_id, ()) if t.list_index == 2],
    }
    transitions = ra.parse_scripted_transitions(prg)
    stubs = ra.parse_special_room_stubs(prg)
    reach = ra.compute_static_reachability(exits, transitions, stubs)
    edges = reach["edges"]
    hex_id = f"0x{room_id:02X}"
    outgoing = [t for t in edges.get(hex_id, [])]
    incoming = sorted(r for r, targets in edges.items() if hex_id in targets)
    scripted_for_room = [
        {**t.to_dict(), "role": "source" if t.source_room == room_id else "destination"}
        for t in transitions if t.source_room == room_id or t.dest_room == room_id
    ]

    doc: dict[str, Any] = {
        "schema": SCHEMA,
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_RELATIVE_PATH, "sha256": ROM_SHA256},
        "room_id": room_id,
        "room_hex": hex_id,
        "header": {
            **hdr_dict,
            "fields": {
                "width_in_4tile_blocks": width_blocks,
                "start_coord_word": header.start_coord_word,
                "descriptor_table_pointer": f"${desc_cpu:04X}",
                "descriptor_table_bank": desc_bank,
                "exit_list_pointer_1": f"${int(header.exit_list_pointer_1):04X}",
                "exit_list_pointer_2": f"${int(header.exit_list_pointer_2):04X}",
                "aux_pointer_1_collision": f"${aux_cpu:04X}",
                "palette_block_pointer": f"${pal_cpu:04X}",
                "inline_chr_list_pointer": f"${int(header.inline_chr_list_pointer):04X}",
                "description_text_pointer": f"${int(header.description_text_pointer):04X}",
                "aux_pointer_2_room_script": f"${stream_cpu:04X}",
                "map_pointer": f"${map_cpu:04X}",
            },
            "provenance": rom_provenance(1, header.header_pointer, 22),
        },
        "dimensions": {
            "width_blocks": width_blocks,
            "height_blocks": height_blocks,
            "width_tiles": width_tiles,
            "height_tiles": height_tiles,
            "width_pixels": width_tiles * 8,
            "height_pixels": height_tiles * 8,
        },
        "map": {
            "raw_bytes_hex": map_raw.hex(),
            "raw_bytes_count": len(map_raw),
            "width_blocks": width_blocks,
            "height_blocks": height_blocks,
            "unique_descriptor_indices": used_indices,
            "max_descriptor_index": max_idx,
            "provenance": rom_provenance(MAP_BANK, map_cpu, len(map_raw)),
        },
        "descriptors": {
            "descriptor_bank": desc_bank,
            "descriptor_table_cpu": f"${desc_cpu:04X}",
            "descriptor_size_bytes": 17,
            "used_indices": used_indices,
            "dictionary": descriptors,
            "provenance": rom_provenance(desc_bank, desc_cpu, len(desc_span)),
        },
        "tilemap": {
            "width_tiles": width_tiles,
            "height_tiles": height_tiles,
            "tiles_row_major": list(tiles),
            "tiles_sha256": sha256_bytes(bytes(tiles)),
            "attributes_per_32x32_block_row_major": list(attrs),
            "tile_palette_index_row_major": list(tile_palette),
            "attribute_mapping": "NES attribute byte: bits0-1 TL 16x16, 2-3 TR, 4-5 BL, 6-7 BR; one byte per 32x32 block (descriptor attr byte)",
            "collision_solid_row_major": list(collision),
            "collision_sha256": sha256_bytes(bytes(collision)),
            "solid_tiles": sum(collision),
            "total_tiles": len(collision),
        },
        "collision": {
            "aux_pointer_cpu": f"${aux_cpu:04X}",
            "aux_bank": 1,
            "aux_hex": aux_raw.hex(),
            "aux_bytes": list(aux_raw),
            "formula": "solid = aux[tile >> 3] & (0x80 >> (tile & 7))",
            "formula_machine_code_proof": {
                "routine": "$DFE0-$E03A (fixed bank 15); entry $DFF2 selects bank 2, JSR $E044 fetches the map/descriptor byte from ROM",
                "tile_group_lookup": "fixed $E02C LDA $C200,Y (fixed ROM table = i>>3) then $E030 LDA ($BB),Y with $BB/$BC = room header bytes 10..11 (copied by fixed $C57A-$C581)",
                "bit_mask": "fixed $E024-$E037: AND #$07; TAX; AND $E03B,X where $E03B = 80 40 20 10 08 04 02 01",
                "aux_pointer_origin": "fixed $C57A-$C581 copies header bytes 10..11 into $BB/$BC",
                "evidence_ranges": ["fixed:$C54D-$C5C6", "fixed:$DFE0-$E03A", "fixed:$E03B-$E042"],
            },
            "tile_solidity_map_256": [bool(aux_raw[t >> 3] & (0x80 >> (t & 7))) if (t >> 3) < 32 else False for t in range(256)],
            "tile_solidity_used_tiles": {str(t): solid(t) for t in sorted({t for t in tiles})},
            "provenance": rom_provenance(1, aux_cpu, 32),
        },
        "palettes": {
            "palette_block_pointer_cpu": f"${pal_cpu:04X}",
            "palette_block_raw_hex": pal_block.hex(),
            "sprite_override_3bytes": sprite_override,
            "variants_13bytes": variants,
            "bg_palette_variant0_colors_16": bg_colors,
            "sprite_palette_base_fixed_c1d2_16": sprite_base,
            "sprite_palette_final_16": sprite_colors,
            "decoding_note": "BG variant 0 expanded [0D, v[1..3], 0D, v[4..6], 0D, v[7..9], 0D, v[10..12]]; sprite = fixed $C1D2 16 bytes with indices 13..15 replaced by block bytes 0..2",
            "provenance": {
                "palette_block": rom_provenance(1, pal_cpu, 42),
                "sprite_base": rom_provenance(FIXED_BANK, SPRITE_PALETTE_BASE_CPU, SPRITE_PALETTE_BASE_LEN),
            },
        },
        "chr": {
            "inline_list_pointer_cpu": f"${int(header.inline_chr_list_pointer):04X}",
            "inline_list_terminator_cpu": f"${inline['list_terminator_cpu']:04X}",
            "inline_entries": inline_entries,
            "reconstructed_state": chr_info,
            "chr_ram_sha256": chr_info.get("chr_sha256"),
        },
        "t02": {
            "table_info": {
                "table_bank": 1, "table_cpu": "$86CE", "entry_count": t02_info["entry_count"],
                "sentinel": t02_info["sentinel"],
                "frame_handler_table": {"bank": 1, "cpu": f"${T02_FRAME_TABLE_CPU:04X}", "entries": T02_HANDLER_COUNT},
                "init_handler_table": {"bank": 1, "cpu": f"${T02_INIT_TABLE_CPU:04X}", "entries": T02_HANDLER_COUNT},
            },
            "handler_table": {str(k): v for k, v in sorted(handler_table.items())},
            "entries": t02_entries,
        },
        "t13": {
            "table_cpu": f"${T13_TABLE_CPU:04X}",
            "table_bank": FIXED_BANK,
            "record_size": T13_RECORD_SIZE,
            "records_in_room": t13_records,
            "item_use_jump_table": {"bank": 0, "cpu": f"${ITEM_USE_JUMP_TABLE_CPU:04X}", "entries": ITEM_USE_JUMP_TABLE_COUNT},
        },
        "scripts": {
            "room_script_stream": stream,
        },
        "exits": {
            "top": room_exits["top"],
            "bottom": room_exits["bottom"],
            "scripted_transitions": scripted_for_room,
            "static_reachability": {
                "outgoing_rooms": outgoing,
                "incoming_rooms": incoming,
                "reachable_from_room0": hex_id in reach["statically_reachable_normal_rooms"],
                "room0_static_edges": reach["edges"].get("0x00"),
                "classification": "DERIVED (static transition graph; NOT runtime reachability)",
                "warning": reach["static_only_warning"],
            },
            "header_pointer_role": {
                "exit_list_pointer_1": "top exit list (fixed bank $C778/$C853/$C859/$C862 for targets)",
                "exit_list_pointer_2": "bottom exit list (fixed bank $C77B/$C856/$C85F/$C865 for targets)",
            },
        },
        "provenance_index": {
            "t01_pointer": rom_provenance(1, ra.T01_TABLE_CPU + room_id * 2, 2),
            "header": rom_provenance(1, header.header_pointer, 22),
            "map": rom_provenance(MAP_BANK, map_cpu, len(map_raw)),
            "descriptors": rom_provenance(desc_bank, desc_cpu, len(desc_span)),
            "collision_aux": rom_provenance(1, aux_cpu, 32),
            "palette_block": rom_provenance(1, pal_cpu, 42),
            "sprite_palette_base": rom_provenance(FIXED_BANK, SPRITE_PALETTE_BASE_CPU, 16),
            "inline_chr_list": rom_provenance(1, int(header.inline_chr_list_pointer), 1),
            "room_script_stream": rom_provenance(1, stream_cpu, stream["stream_length"]),
            "t13_table": rom_provenance(FIXED_BANK, T13_TABLE_CPU, T13_RECORD_COUNT * T13_RECORD_SIZE),
            "t02_table": rom_provenance(1, ra.T02_TABLE_CPU, 3),
            "item_use_jump_table": rom_provenance(0, ITEM_USE_JUMP_TABLE_CPU, ITEM_USE_JUMP_TABLE_COUNT * 2),
        },
    }
    doc["_chr_image"] = chr_image
    return doc


def extract_rooms(room_ids: list[int], repo_root: str | Path = ".") -> tuple[dict[str, Any], dict[int, bytes | None]]:
    rom = load_rom(repo_root)
    banks = prg_banks(rom)
    prg = cv.BankedPrg(rom[16:])
    chr_cache = _chr_timeline_cache(prg)
    docs: dict[str, Any] = {}
    images: dict[int, bytes | None] = {}
    for rid in room_ids:
        doc = extract_room(rid, repo_root, rom=rom, chr_cache=chr_cache)
        images[rid] = doc.pop("_chr_image")
        docs[f"0x{rid:02X}"] = doc
    manifest = {
        "schema": "rom-inspector-phase13-static-extraction-manifest/1",
        "module": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION},
        "source_rom": {"path": ROM_RELATIVE_PATH, "sha256": ROM_SHA256},
        "rooms": [f"0x{r:02X}" for r in room_ids],
        "chr_timeline": {
            "visit_order": ["0x00"] + [f"0x{r:02X}" for r in NATURAL_VISIT_ROOMS],
            "states": chr_cache["state_list"],
            "operation_count": len(chr_cache["operations"]),
            "operations": chr_cache["operations"],
        },
        "deterministic": True,
        "capture_bytes_used": False,
        "room_sha256": {k: sha256_bytes(json.dumps(v, sort_keys=True, separators=(",", ":")).encode()) for k, v in docs.items()},
    }
    return {"manifest": manifest, "rooms": docs}, images


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Universal deterministic ROM room extraction")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--out", default="output/semantic-model-v2/phase-13-static/rooms")
    ap.add_argument("--rooms", default="0x11,0x2D,0x2E,0x2F")
    args = ap.parse_args(argv)
    room_ids = [int(x.strip(), 0) for x in args.rooms.split(",") if x.strip()]
    out = Path(args.repo_root) / args.out
    out.mkdir(parents=True, exist_ok=True)
    result, images = extract_rooms(room_ids, args.repo_root)
    for key, doc in result["rooms"].items():
        rid = doc["room_id"]
        p = out / f"room_{key[2:].lower()}.json"
        p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result["manifest"].setdefault("files", {})[p.name] = {
            "sha256": sha256_bytes(p.read_bytes()), "size": p.stat().st_size}
        img = images.get(rid)
        if img is not None:
            cp = out / f"chr_ram_{key[2:].lower()}.bin"
            cp.write_bytes(img)
            result["manifest"]["files"][cp.name] = {
                "sha256": sha256_bytes(img), "size": len(img)}
    mp = out / "extraction_manifest.json"
    mp.write_text(json.dumps(result["manifest"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"extracted {len(room_ids)} room(s) -> {out} (manifest sha256 {sha256_bytes(mp.read_bytes())})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
