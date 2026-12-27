"""Independent, deterministic, read-only CHR-RAM reconstruction verifier (OBL-0001).

This module implements the Semantic Model v2 obligation OBL-0001: it reads the
original NES 2.0 ROM, validates required input hashes, extracts the PRG image
from the ROM, decodes the documented CHR blocks with an instruction-faithful
implementation of the fixed-bank ``$DEBF`` tile-RLE state machine, derives
block descriptors from ROM tables/headers, computes coverage/uncovered ranges
from the reconstructed destination intervals, compares covered bytes against
the frame-960 CHR-RAM capture, and records machine-readable verification
Evidence plus an updated v2 model in a separate output directory.

The verifier never writes ROM, PRG, capture or original model/schema/output
files.  It uses only the Python standard library, ``jsonschema`` (already a
runtime dependency) and the existing ``rom_inspector.semantic_model_v2``
helpers for dumping/validating the original model.

Documented CLI (from repository root)::

    $env:PYTHONPATH = "src"
    python -m rom_inspector.chr_ram_verifier verify \
        --model output/semantic-model-v2/phase-5/semantic_model.v2.json \
        --obligation OBL-0001 \
        --output-dir output/semantic-model-v2/phase-5/verification/

Exit codes: 0 = passed, 1 = failed or inconclusive, 2 = blocked, 3 = CLI/IO error.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator

try:  # package import (python -m, pytest pythonpath=src)
    from rom_inspector import semantic_model_v2 as sm
except ImportError:  # direct script execution fallback
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import semantic_model_v2 as sm


VERIFIER_IDENTITY = "rom_inspector.chr_ram_verifier"
VERIFIER_VERSION = "1.0.0"
VERIFIER_OPERATION = "chr_ram_reconstruction_verify"
RESULT_SCHEMA = "rom-inspector-chr-ram-verification-result/1"
BLOCK_RESULTS_SCHEMA = "rom-inspector-chr-ram-block-results/1"
COVERAGE_REPORT_SCHEMA = "rom-inspector-chr-ram-coverage-report/1"
EVIDENCE_WRAPPER_SCHEMA = "rom-inspector-chr-ram-verification-evidence/1"
VERIFIED_SCHEMA_ID = "urn:rom-inspector:semantic-model-v2-verified:2.0.0"

CHR_RAM_SIZE = 8192
NES2_HEADER_SIZE = 16
PRG_BANK_SIZE = 0x4000
PRG_BANK_COUNT = 16
FIXED_BANK = 15
ROOM_ID = 0
FRAME = 960

# Documented Phase 5 block table / runtime context (not reconstructed bytes).
DE1C_TABLE_CPU = 0xDD59
DE1C_TABLE_ENTRIES = 39
DE1C_TABLE_ENTRY_SIZE = 5
ROOM_TABLE_CPU = 0x8003
ROOM_HEADER_SIZE = 22
T13_TABLE_CPU = 0xF599
T13_ENTRY_STRIDE = 10
T13_SCANNED_ENTRIES = 64
T13_COPIED_RECORDS = 65
OBJECT_SOURCE_BANK = 3
FIRST_HUD_TILE_ADDRESS = 0xD7
ROOM_ENTRY_TILE_ADDRESS_BASE = 0xD7 + 4 * 4  # $E7 after four HUD slots
OBJECT_TILE_COUNT = 4

# Primary final-writer logical block schedule in documented observed/load order:
#   DE1C(6) frame 831 (later overwritten by final DE1C(4) frame 858),
#   DE1C(0..3) second C1E3 reload frames 848-852,
#   room inline entries 1..4 frames 852-856,
#   object slots 0..3 + room entry 9 frame 857,
#   DE1C(4) final patch frame 858.
DE1C_FINAL_INDEX_ORDER = ("DE1C(6)", "DE1C(0)", "DE1C(1)", "DE1C(2)", "DE1C(3)", "DE1C(4)")
DE1C_FINAL_INDICES = {6: None, 0: None, 1: None, 2: None, 3: None, 4: None}
DE1C_TRANSITION_CONTEXT_INDICES = (7, 8)

DE1C_CONTEXT = {
    6: {
        "call_context": "$882D tail (bank-0 $888A JMP $DE1C with A=6)",
        "runtime_note": "Room table init frame 831; later overwritten by final DE1C(4) at frame 858.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 6; MesenCE PPU_WRITE_ANALYSIS section 4.2",
    },
    0: {
        "call_context": "$C1E3 initial gameplay CHR loader (0..3) called from $EF43/$C6B7",
        "runtime_note": "Second reload frames 848-852; identical first pass frames 831-835 and frame 304 are not separately simulated.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 0",
    },
    1: {
        "call_context": "$C1E3 initial gameplay CHR loader (0..3) called from $EF43/$C6B7",
        "runtime_note": "Second reload frames 848-852; identical first pass frames 831-835 and frame 304 are not separately simulated.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 1",
    },
    2: {
        "call_context": "$C1E3 initial gameplay CHR loader (0..3) called from $EF43/$C6B7",
        "runtime_note": "Second reload frames 848-852; identical first pass frames 831-835 are not separately simulated.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 2",
    },
    3: {
        "call_context": "$C1E3 initial gameplay CHR loader (0..3) called from $EF43/$C6B7",
        "runtime_note": "Second reload frames 848-852; range later overwritten in two halves by room inline list entries 2 and 3 at frame 855; identical first pass frames 831-835 not separately simulated.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2 / D41; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 3",
    },
    4: {
        "call_context": "$EF5A final CHR patch (A=4); $8001 earlier call at frame 821 uses same table entry and identical content",
        "runtime_note": "Final patch frame 858; overwrites DE1C(6) and the earlier frame-821 DE1C(4) range $0800-$081F.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2 / D44; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1; T12 entry 4",
    },
    7: {
        "call_context": "$92AA transition loader DE1C(7) before $92AA zero-clear",
        "runtime_note": "Transition frame 639; documented as later overwritten by gameplay CHR blocks (DE1C(0) covers $1FF0-$1FFF). Excluded from the 15-row final-writer Phase 5 block model.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2 transition note; T12 entry 7; MesenCE PPU_WRITE_ANALYSIS section 4.2",
    },
    8: {
        "call_context": "$92AA transition loader DE1C(8)",
        "runtime_note": "Transition frame 641; documented as later overwritten by gameplay CHR blocks (DE1C(1) covers $0000-$001F). Excluded from the 15-row final-writer Phase 5 block model.",
        "provenance": "docs/phase-5/EVIDENCE_INDEX.md section 3.2 transition note; T12 entry 8; MesenCE PPU_WRITE_ANALYSIS section 4.2",
    },
}

DECODER_ALGORITHM = {
    "name": "DEBF byte-oriented 16-byte tile-row RLE",
    "source_definitions": [
        "docs/phase-5/EVIDENCE_INDEX.md section 3.2 (DEBF pseudocode and block table)",
        "docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md GF02 and section 8.1",
        "docs/phase-5/semantic_model.json graphics_formats[GF02]; docs/phase-5/EVIDENCE_INDEX.md GF06/GF08",
        "Fixed-bank ROM $DEBF-$DF1D read from the extracted PRG image (not a hardcoded output table)",
    ],
    "implementation": (
        "Instruction-faithful state machine: per tile read control byte; literal count = high nibble + 1; "
        "repeat count = low nibble; read literals to $2007; repeat the last literal until repeat count is "
        "exhausted or the 16-byte tile fills; repeat count 0 fills to 16 bytes; if repeats finish while the "
        "row is incomplete, continue reading subsequent bytes as literals with the literal counter wrapping "
        "0 -> 0xFF; advance source pointer past the consumed bytes (16-bit carry); each tile emits exactly "
        "16 bytes; $32 tile count controls loop termination."
    ),
    "destination_formula": (
        "PPU address = (((region << 4) | (addr_unit >> 4)) << 8) | ((addr_unit << 4) & 0xFF); "
        "region is the carry/region bit from T12 bank_region bit7, room list selector $36 bit0, or 0 for $DEA2."
    ),
    "traceability": (
        "Each block in block_results.json records its loader, table/header provenance, call context, source "
        "bank/CPU range, PRG offsets, destination PPU range, tile count and decoded size."
    ),
}


class VerifierError(Exception):
    """Base error for verifier failures."""


class VerificationInputError(VerifierError):
    """Required input missing/invalid -> status blocked."""


class SpecificationError(VerifierError):
    """Invalid block definition/source/destination -> status blocked."""


class AmbiguousSpecificationError(SpecificationError):
    """Documented source definition ambiguous -> status inconclusive."""


class DecodeError(SpecificationError):
    """Out-of-range read or malformed source stream."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dump_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def hex_addr(value: int, width: int = 4) -> str:
    return f"$%0{width}X" % value


def hex_u16(value: int) -> str:
    return f"0x{value:04X}"


def range_string(start: int, end: int) -> str:
    return f"{hex_addr(start)}-{hex_addr(end)}"


def ranges_from_offsets(offsets: Iterable[int]) -> list[dict[str, Any]]:
    ordered = sorted(offsets)
    if not ordered:
        return []
    ranges: list[dict[str, Any]] = []
    start = prev = ordered[0]
    for offset in ordered[1:]:
        if offset == prev + 1:
            prev = offset
            continue
        ranges.append({
            "start": start,
            "end": prev,
            "start_hex": hex_addr(start),
            "end_hex": hex_addr(prev),
            "range": range_string(start, prev),
            "bytes": prev - start + 1,
        })
        start = prev = offset
    ranges.append({
        "start": start,
        "end": prev,
        "start_hex": hex_addr(start),
        "end_hex": hex_addr(prev),
        "range": range_string(start, prev),
        "bytes": prev - start + 1,
    })
    return ranges


def range_strings(offsets: Iterable[int]) -> list[str]:
    return [item["range"] for item in ranges_from_offsets(offsets)]


# ---------------------------------------------------------------------------
# ROM / PRG handling
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RomInfo:
    file_size: int
    header_size: int
    prg_banks: int
    chr_banks: int
    mapper: int
    submapper: int
    mirroring: str
    prg_size_bytes: int
    chr_size_bytes: int
    prg_bytes: bytes


def parse_nes2_rom(rom_bytes: bytes) -> RomInfo:
    """Parse an NES 2.0 header and extract the PRG image from the original ROM."""

    if len(rom_bytes) < NES2_HEADER_SIZE:
        raise VerificationInputError("ROM is smaller than a 16-byte NES 2.0 header")
    if rom_bytes[:4] != b"NES\x1a":
        raise VerificationInputError("ROM does not start with NES\\x1a magic")
    flags6 = rom_bytes[6]
    flags7 = rom_bytes[7]
    flags8 = rom_bytes[8]
    flags9 = rom_bytes[9]
    if (flags7 & 0x0C) != 0x08:
        raise VerificationInputError("ROM header is not NES 2.0 (flags7 NES2 bits != 0b10)")
    if flags6 & 0x04:
        raise VerificationInputError("Trainer-bearing ROM is outside the documented target layout")
    mapper = (flags7 & 0xF0) | (flags6 >> 4) | ((flags8 & 0x0F) << 8)
    submapper = (flags8 >> 4) & 0x0F
    prg_banks = rom_bytes[4] | ((flags9 & 0x0F) << 8)
    chr_banks = rom_bytes[5] | (((flags9 >> 4) & 0x0F) << 8)
    prg_size = prg_banks * PRG_BANK_SIZE
    chr_size = chr_banks * 0x2000
    total_expected = NES2_HEADER_SIZE + prg_size + chr_size
    if len(rom_bytes) != total_expected:
        raise VerificationInputError(
            f"ROM size {len(rom_bytes)} does not match NES 2.0 header layout "
            f"16 + {prg_size} PRG + {chr_size} CHR = {total_expected}"
        )
    prg_bytes = rom_bytes[NES2_HEADER_SIZE:NES2_HEADER_SIZE + prg_size]
    mirroring = "vertical" if (flags6 & 0x01) else "horizontal"
    return RomInfo(
        file_size=len(rom_bytes),
        header_size=NES2_HEADER_SIZE,
        prg_banks=prg_banks,
        chr_banks=chr_banks,
        mapper=mapper,
        submapper=submapper,
        mirroring=mirroring,
        prg_size_bytes=prg_size,
        chr_size_bytes=chr_size,
        prg_bytes=prg_bytes,
    )


class BankedPrg:
    """Canonical five-field physical-bank view over the extracted PRG image."""

    def __init__(self, prg_bytes: bytes, bank_count: int = PRG_BANK_COUNT, bank_size: int = PRG_BANK_SIZE):
        if len(prg_bytes) != bank_count * bank_size:
            raise VerificationInputError(
                f"PRG size {len(prg_bytes)} != {bank_count} x {bank_size}"
            )
        self.prg = prg_bytes
        self.bank_count = bank_count
        self.bank_size = bank_size

    def bank_base(self, bank: int) -> int:
        if not isinstance(bank, int) or not 0 <= bank < self.bank_count:
            raise SpecificationError(f"physical bank {bank!r} out of range 0..{self.bank_count - 1}")
        return 0xC000 if bank == FIXED_BANK else 0x8000

    def bank_data(self, bank: int) -> bytes:
        base = self.bank_base(bank)
        _ = base
        return self.prg[bank * self.bank_size:(bank + 1) * self.bank_size]

    def cpu_to_prg_offset(self, bank: int, cpu_address: int) -> int:
        base = self.bank_base(bank)
        offset = cpu_address - base
        if not 0 <= offset < self.bank_size:
            raise SpecificationError(
                f"CPU address {hex_addr(cpu_address)} outside physical bank {bank} "
                f"window {hex_addr(base)}-{hex_addr(base + self.bank_size - 1)}"
            )
        return bank * self.bank_size + offset

    def prg_offset_to_cpu(self, bank: int, prg_offset: int) -> int:
        base = self.bank_base(bank)
        return base + (prg_offset - bank * self.bank_size)

    def read_range(self, bank: int, cpu_address: int, length: int) -> bytes:
        if length < 0:
            raise SpecificationError("negative read length")
        start = self.cpu_to_prg_offset(bank, cpu_address)
        data = self.bank_data(bank)
        offset = start - bank * self.bank_size
        if offset + length > self.bank_size:
            raise SpecificationError(
                f"read of {length} bytes at {hex_addr(cpu_address)} bank {bank} exceeds bank window"
            )
        return data[offset:offset + length]

    def read_u8(self, bank: int, cpu_address: int) -> int:
        return self.read_range(bank, cpu_address, 1)[0]

    def read_u16_le(self, bank: int, cpu_address: int) -> int:
        raw = self.read_range(bank, cpu_address, 2)
        return raw[0] | (raw[1] << 8)


# ---------------------------------------------------------------------------
# DEBF decoder (instruction-faithful state machine)
# ---------------------------------------------------------------------------

def debf_decode_bank(bank_data: bytes, start_offset: int, tile_count: int) -> tuple[bytes, int]:
    """Decode ``tile_count`` 16-byte tiles from one physical bank image.

    Returns ``(decoded_bytes, end_offset)`` where ``end_offset`` is one past the
    last consumed source byte.  Raises ``DecodeError`` on out-of-range reads or
    malformed output length.
    """

    if tile_count < 1:
        raise SpecificationError(f"tile_count must be >= 1, got {tile_count}")
    if not 0 <= start_offset < len(bank_data):
        raise DecodeError(
            f"source start offset {start_offset} outside bank data length {len(bank_data)}"
        )

    def read_at(position: int) -> int:
        if position < 0 or position >= len(bank_data):
            raise DecodeError(
                f"DEBF source read at offset {position} outside bank length {len(bank_data)}"
            )
        return bank_data[position]

    ptr = start_offset
    out = bytearray()

    for tile_index in range(tile_count):
        ctrl = read_at(ptr)
        r34 = ctrl & 0x0F
        r35 = (ctrl >> 4) + 1
        x_counter = 16
        a = 0
        mode = "lit"
        tile_start = len(out)

        while True:
            if mode == "lit":  # $DEF7 INC ptr; LDA (src),Y; STA $2007; DEC $35
                ptr += 1
                a = read_at(ptr)
                out.append(a)
                r35 = (r35 - 1) & 0xFF
                if r35 != 0:
                    mode = "back"  # BNE $DF10 (DEX; BNE $DEF7)
                    continue
                mode = "rep"      # fall through $DF06 (DEX; BEQ row_end; STA $2007)
                continue
            if mode == "rep":     # $DF06
                x_counter -= 1
                if x_counter == 0:
                    break
                out.append(a)
                r34 = (r34 - 1) & 0xFF
                if r34 != 0:
                    mode = "rep"
                    continue
                mode = "back"     # $DF10 DEX; BNE $DEF7
                continue
            # mode == "back" ($DF10)
            x_counter -= 1
            if x_counter != 0:
                mode = "lit"
                continue
            break

        tile_emitted = len(out) - tile_start
        if tile_emitted != 16:
            raise DecodeError(
                f"tile {tile_index} emitted {tile_emitted} bytes instead of 16 "
                f"(source offset {ptr})"
            )
        ptr += 1  # $DF13 INC ptr after row end

    expected_length = tile_count * 16
    if len(out) != expected_length:
        raise DecodeError(f"decoded length {len(out)} != expected {expected_length}")
    return bytes(out), ptr


def ppu_address(region: int, addr_unit: int) -> int:
    """DEBF destination address formula (GF05/GF06/GF08)."""

    if region not in (0, 1):
        raise SpecificationError(f"invalid PPU region bit {region!r}")
    if not 0 <= addr_unit <= 0xFF:
        raise SpecificationError(f"invalid address unit {addr_unit!r}")
    high = ((region << 4) | (addr_unit >> 4)) & 0xFF
    low = (addr_unit << 4) & 0xFF
    return (high << 8) | low


# ---------------------------------------------------------------------------
# Block descriptors derived from documented ROM tables/headers
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BlockSpec:
    block_id: str
    loader: str
    source_kind: str
    provenance: str
    call_context: str
    runtime_note: str
    source_bank: int
    source_cpu_start: int
    tile_count: int
    destination_ppu_start: int
    schedule_order: int = 0
    table_index: int | None = None
    included_in_final_schedule: bool = True


def parse_de1c_table(prg: BankedPrg) -> list[dict[str, Any]]:
    """Parse T12 ($DD59, 39 x 5-byte records) from fixed-bank PRG bytes."""

    raw = prg.read_range(FIXED_BANK, DE1C_TABLE_CPU, DE1C_TABLE_ENTRIES * DE1C_TABLE_ENTRY_SIZE)
    entries: list[dict[str, Any]] = []
    for index in range(DE1C_TABLE_ENTRIES):
        record = raw[index * 5:(index + 1) * 5]
        src_lo, src_hi, addr_unit, tile_count, bank_region = record
        bank = bank_region & 0x0F
        region = (bank_region >> 7) & 0x01
        source_cpu = src_lo | (src_hi << 8)
        destination = ppu_address(region, addr_unit)
        entries.append({
            "index": index,
            "bank": bank,
            "region": region,
            "addr_unit": addr_unit,
            "source_cpu": source_cpu,
            "tile_count": tile_count,
            "bank_region": bank_region,
            "destination_ppu": destination,
            "raw_record_hex": record.hex(),
            "table_cpu_address": DE1C_TABLE_CPU + index * 5,
        })
    return entries


def _de1c_block_spec(entry: dict[str, Any], *, included: bool = True) -> BlockSpec:
    index = entry["index"]
    context = DE1C_CONTEXT[index]
    return BlockSpec(
        block_id=f"DE1C({index})",
        loader="DE1C",
        source_kind="de1c_table",
        provenance=context["provenance"],
        call_context=context["call_context"],
        runtime_note=context["runtime_note"],
        source_bank=entry["bank"],
        source_cpu_start=entry["source_cpu"],
        tile_count=entry["tile_count"],
        destination_ppu_start=entry["destination_ppu"],
        table_index=index,
        included_in_final_schedule=included,
    )


def parse_room_inline_chr_list(prg: BankedPrg, room_id: int = ROOM_ID) -> dict[str, Any]:
    """Resolve room header via T01 and parse the inline CHR list (GF08)."""

    if not 0 <= room_id < 51:
        raise SpecificationError(f"room id {room_id} outside T01 table")
    header_pointer = prg.read_u16_le(1, ROOM_TABLE_CPU + room_id * 2)
    header = prg.read_range(1, header_pointer, ROOM_HEADER_SIZE)
    chr_list_pointer = header[14] | (header[15] << 8)
    header_fields = {
        "room_id": room_id,
        "header_pointer": header_pointer,
        "width_in_4tile_blocks": header[0],
        "chr_list_pointer": chr_list_pointer,
        "raw_header_hex": header.hex(),
    }

    addr = chr_list_pointer
    selector = 1  # $36 starts at 1 -> PPU $1000 region
    entries: list[dict[str, Any]] = []
    guard = 0
    while True:
        guard += 1
        if guard > 512:
            raise DecodeError("inline CHR list has no 0x00 terminator within 512 steps")
        first = prg.read_u8(1, addr)
        addr += 1
        if first == 0x00:
            break
        if first == 0xFF:
            selector -= 1
            if selector < 0:
                raise AmbiguousSpecificationError(
                    "room inline CHR list decremented region selector $36 below 0; "
                    "documented GF08 semantics do not define negative selectors"
                )
            continue
        rest = prg.read_range(1, addr, 4)
        addr += 4
        bank = first
        tile_count, addr_unit, src_lo, src_hi = rest
        region = selector & 0x01
        source_cpu = src_lo | (src_hi << 8)
        destination = ppu_address(region, addr_unit)
        entries.append({
            "entry_index": len(entries) + 1,
            "bank": bank,
            "tile_count": tile_count,
            "addr_unit": addr_unit,
            "region_selector": selector,
            "region": region,
            "source_cpu": source_cpu,
            "destination_ppu": destination,
            "list_cpu_address": addr - 5,
            "raw_entry_hex": bytes([bank, tile_count, addr_unit, src_lo, src_hi]).hex(),
        })
    return {
        "header": header_fields,
        "entries": entries,
        "list_terminator_cpu": addr - 1,
    }


def parse_room_object_table(prg: BankedPrg) -> dict[str, Any]:
    """Parse T13 copied records used by $882D/$888D/$8920."""

    span = prg.read_range(FIXED_BANK, T13_TABLE_CPU, T13_COPIED_RECORDS * T13_ENTRY_STRIDE - 5)
    records: list[dict[str, Any]] = []
    for index in range(T13_SCANNED_ENTRIES):
        record = span[index * T13_ENTRY_STRIDE:index * T13_ENTRY_STRIDE + T13_ENTRY_STRIDE]
        if len(record) < 6:
            raise DecodeError(f"T13 record {index} truncated")
        records.append({
            "index": index,
            "raw_record_hex": record.hex(),
            "room_id": record[0],
            "field3_spawnable": record[3],
            "source_cpu": record[4] | (record[5] << 8),
            "table_cpu_address": T13_TABLE_CPU + index * T13_ENTRY_STRIDE,
        })
    copied_65th = span[T13_SCANNED_ENTRIES * T13_ENTRY_STRIDE:
                       T13_SCANNED_ENTRIES * T13_ENTRY_STRIDE + 5]
    return {
        "records": records,
        "copied_record_64_first_5_bytes_hex": copied_65th.hex(),
        "source_table_cpu_start": T13_TABLE_CPU,
        "copied_records_declared": T13_COPIED_RECORDS,
        "scanned_entries": T13_SCANNED_ENTRIES,
        "scan_note": (
            "The $882D copy loop runs 65 times but $888D scans 64 entries ($46 = 0..0x3F); "
            "the 65th copied record overlaps fixed-bank code at $F81A and is not used for room-0 CHR block selection."
        ),
    }


def build_object_block_specs(prg: BankedPrg, room_id: int = ROOM_ID) -> tuple[list[BlockSpec], list[BlockSpec], dict[str, Any]]:
    table = parse_room_object_table(prg)
    records = table["records"]
    entry0 = records[0]
    slot_specs: list[BlockSpec] = []
    for slot in range(4):
        tile_address_unit = FIRST_HUD_TILE_ADDRESS + 4 * slot
        destination = ppu_address(0, tile_address_unit)
        slot_specs.append(BlockSpec(
            block_id=f"Object slot {slot}",
            loader="DEA2 -> DEBF",
            source_kind="room_object_table_entry0",
            provenance=(
                "docs/phase-5/EVIDENCE_INDEX.md section 3.2 / D46; T13 entry 0 at $F599; "
                "$888D/$8920; GF02/GF06"
            ),
            call_context=(
                f"$888D/$8920 HUD slot {slot}: entry 0 source pointer, bank $19=3, "
                f"tile address unit ${tile_address_unit:02X}"
            ),
            runtime_note="Frame 857; four HUD slots copy the same 4-tile bank-3 block to distinct destinations.",
            source_bank=OBJECT_SOURCE_BANK,
            source_cpu_start=entry0["source_cpu"],
            tile_count=OBJECT_TILE_COUNT,
            destination_ppu_start=destination,
            table_index=0,
        ))
    room_specs: list[BlockSpec] = []
    match_index = 0
    for record in records:
        if record["room_id"] == room_id and record["field3_spawnable"] != 0:
            tile_address_unit = ROOM_ENTRY_TILE_ADDRESS_BASE + 4 * match_index
            destination = ppu_address(0, tile_address_unit)
            room_specs.append(BlockSpec(
                block_id=f"Room entry {record['index']}",
                loader="DEA2 -> DEBF",
                source_kind="room_object_table_room_scan",
                provenance=(
                    "docs/phase-5/EVIDENCE_INDEX.md section 3.2 / D47; $888D scan of 64 T13 entries; "
                    "$8920; GF02/GF06"
                ),
                call_context=(
                    f"$888D/$8920 room scan match T13 entry {record['index']}: room id {record['room_id']}, "
                    f"field3=${record['field3_spawnable']:02X}, source pointer ${record['source_cpu']:04X}, "
                    f"tile address unit ${tile_address_unit:02X}"
                ),
                runtime_note="Frame 857; room-object CHR block from bank 3.",
                source_bank=OBJECT_SOURCE_BANK,
                source_cpu_start=record["source_cpu"],
                tile_count=OBJECT_TILE_COUNT,
                destination_ppu_start=destination,
                table_index=record["index"],
            ))
            match_index += 1
    table["selected_entry0"] = entry0
    table["room_scan_matches"] = [rec["index"] for rec in records if rec["room_id"] == room_id and rec["field3_spawnable"] != 0]
    return slot_specs, room_specs, table


def build_primary_block_schedule(prg: BankedPrg, room_id: int = ROOM_ID) -> tuple[list[BlockSpec], dict[str, Any]]:
    """Build the 15-logical-block final-writer schedule from ROM tables and headers."""

    t12 = parse_de1c_table(prg)
    inline = parse_room_inline_chr_list(prg, room_id)
    inline_specs = [
        BlockSpec(
            block_id=f"Room list {entry['entry_index']}",
            loader="C500 inline list -> DEBF",
            source_kind="room_inline_chr_list",
            provenance=(
                "docs/phase-5/EVIDENCE_INDEX.md section 3.2; room 0 header T05 inline CHR list; "
                "GF08; docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.1"
            ),
            call_context=(
                f"$C500/$C6BA-$C6FF inline CHR list entry {entry['entry_index']} "
                f"(bank {entry['bank']}, tile_count {entry['tile_count']}, "
                f"addr_unit ${entry['addr_unit']:02X}, region selector {entry['region_selector']})"
            ),
            runtime_note=(
                "Frames 852-856; entries 2/3 overwrite DE1C(3) range with re-decoded identical data."
                if entry["entry_index"] in (2, 3)
                else "Frames 852-856."
            ),
            source_bank=entry["bank"],
            source_cpu_start=entry["source_cpu"],
            tile_count=entry["tile_count"],
            destination_ppu_start=entry["destination_ppu"],
            table_index=entry["entry_index"],
        )
        for entry in inline["entries"]
    ]
    slot_specs, room_specs, t13 = build_object_block_specs(prg, room_id)

    def spec_for_index(index: int) -> BlockSpec:
        return _de1c_block_spec(t12[index])

    schedule: list[BlockSpec] = [spec_for_index(6)]
    schedule.extend(spec_for_index(index) for index in (0, 1, 2, 3))
    schedule.extend(inline_specs)
    schedule.extend(slot_specs)
    schedule.extend(room_specs)
    schedule.append(spec_for_index(4))
    ordered: list[BlockSpec] = []
    for order, spec in enumerate(schedule, start=1):
        ordered.append(BlockSpec(
            block_id=spec.block_id,
            loader=spec.loader,
            source_kind=spec.source_kind,
            provenance=spec.provenance,
            call_context=spec.call_context,
            runtime_note=spec.runtime_note,
            source_bank=spec.source_bank,
            source_cpu_start=spec.source_cpu_start,
            tile_count=spec.tile_count,
            destination_ppu_start=spec.destination_ppu_start,
            schedule_order=order,
            table_index=spec.table_index,
            included_in_final_schedule=True,
        ))
    ids = [spec.block_id for spec in ordered]
    if len(set(ids)) != len(ids):
        raise SpecificationError(f"duplicate block IDs in schedule: {ids}")
    context = {
        "room_id": room_id,
        "room_header": inline["header"],
        "t12_table_cpu_start": DE1C_TABLE_CPU,
        "t12_entries_parsed": len(t12),
        "t13_table": t13,
        "room_inline_list": {
            "entries": inline["entries"],
            "terminator_cpu": inline["list_terminator_cpu"],
        },
        "schedule_policy": (
            "Final-writer logical block schedule in documented observed/observed-load order: "
            "DE1C(6) frame 831, DE1C(0..3) second C1E3 reload frames 848-852, room inline entries "
            "1..4 frames 852-856, object slots 0..3 + room-entry frame 857, final DE1C(4) frame 858. "
            "Repeated identical loads (first C1E3 pass, earlier DE1C(4), title/transition passes) are "
            "not separately simulated; final content is unaffected."
        ),
    }
    return ordered, context


def build_transition_context_blocks(prg: BankedPrg) -> list[BlockSpec]:
    t12 = parse_de1c_table(prg)
    return [
        _de1c_block_spec(t12[index], included=False)
        for index in DE1C_TRANSITION_CONTEXT_INDICES
    ]


# ---------------------------------------------------------------------------
# Decode, apply, compare, account
# ---------------------------------------------------------------------------

def decode_block(prg: BankedPrg, spec: BlockSpec) -> dict[str, Any]:
    """Decode one block with source/destination validation."""

    if spec.source_bank not in range(PRG_BANK_COUNT):
        raise SpecificationError(f"{spec.block_id}: invalid source bank {spec.source_bank}")
    base = prg.bank_base(spec.source_bank)
    window_end = base + prg.bank_size - 1
    if not base <= spec.source_cpu_start <= window_end:
        raise SpecificationError(
            f"{spec.block_id}: source CPU {hex_addr(spec.source_cpu_start)} outside "
            f"bank {spec.source_bank} window {hex_addr(base)}-{hex_addr(window_end)}"
        )
    if spec.tile_count < 1:
        raise SpecificationError(f"{spec.block_id}: invalid tile count {spec.tile_count}")
    bank_data = prg.bank_data(spec.source_bank)
    start_offset = spec.source_cpu_start - base
    try:
        decoded, end_offset = debf_decode_bank(bank_data, start_offset, spec.tile_count)
    except DecodeError as exc:
        raise DecodeError(f"{spec.block_id}: {exc}") from exc
    source_bytes_consumed = end_offset - start_offset
    source_cpu_end = spec.source_cpu_start + source_bytes_consumed - 1
    if source_cpu_end > window_end:
        raise SpecificationError(
            f"{spec.block_id}: source range {hex_addr(spec.source_cpu_start)}-"
            f"{hex_addr(source_cpu_end)} exceeds bank {spec.source_bank} window"
        )
    source_prg_start = prg.cpu_to_prg_offset(spec.source_bank, spec.source_cpu_start)
    source_prg_end = source_prg_start + source_bytes_consumed - 1
    destination_start = spec.destination_ppu_start
    destination_size = len(decoded)
    destination_end = destination_start + destination_size - 1
    if destination_start < 0 or destination_size <= 0 or destination_end >= CHR_RAM_SIZE:
        raise SpecificationError(
            f"{spec.block_id}: destination {hex_addr(destination_start)} + {destination_size} bytes "
            f"overflows CHR-RAM $0000-{hex_addr(CHR_RAM_SIZE - 1)}"
        )
    if destination_size != spec.tile_count * 16:
        raise SpecificationError(
            f"{spec.block_id}: decoded size {destination_size} != tile_count*16 {spec.tile_count * 16}"
        )
    return {
        "spec": spec,
        "decoded": decoded,
        "source_bank": spec.source_bank,
        "source_cpu_start": spec.source_cpu_start,
        "source_cpu_end": source_cpu_end,
        "source_bytes_consumed": source_bytes_consumed,
        "source_prg_offset_start": source_prg_start,
        "source_prg_offset_end": source_prg_end,
        "source_range_valid": True,
        "destination_start": destination_start,
        "destination_end": destination_end,
        "destination_valid": True,
        "tile_count": spec.tile_count,
        "decoded_size": destination_size,
        "decoded_sha256": sha256_bytes(decoded),
    }


def _mismatch_entries(decoded: bytes, capture: bytes, destination_start: int) -> dict[str, Any]:
    mismatch_list: list[dict[str, Any]] = []
    matching = 0
    for index, reconstructed_byte in enumerate(decoded):
        offset = destination_start + index
        capture_byte = capture[offset]
        if reconstructed_byte == capture_byte:
            matching += 1
        else:
            mismatch_list.append({
                "offset": offset,
                "offset_hex": hex_u16(offset),
                "offset_chr": hex_addr(offset),
                "reconstructed": reconstructed_byte,
                "capture": capture_byte,
                "reconstructed_hex": f"0x{reconstructed_byte:02X}",
                "capture_hex": f"0x{capture_byte:02X}",
            })
    return {
        "compared_bytes": len(decoded),
        "matching_bytes": matching,
        "mismatching_bytes": len(mismatch_list),
        "mismatch_count": len(mismatch_list),
        "mismatches": mismatch_list,
    }


def apply_schedule(
    decoded_blocks: list[dict[str, Any]],
    capture_bytes: bytes,
) -> dict[str, Any]:
    """Apply decoded blocks in order, compute final image, coverage, overwrite and comparisons."""

    if len(capture_bytes) != CHR_RAM_SIZE:
        raise VerificationInputError(
            f"capture size {len(capture_bytes)} != {CHR_RAM_SIZE}"
        )
    buffer = bytearray(CHR_RAM_SIZE)  # uncovered bytes remain 0x00 and are marked not reconstructed
    covered_mask = [False] * CHR_RAM_SIZE
    write_counts = [0] * CHR_RAM_SIZE
    last_writer: list[str | None] = [None] * CHR_RAM_SIZE
    writers: dict[int, list[tuple[int, str, int]]] = {}

    block_maps: dict[str, dict[int, int]] = {}
    for block in sorted(decoded_blocks, key=lambda item: item["spec"].schedule_order):
        spec: BlockSpec = block["spec"]
        decoded: bytes = block["decoded"]
        start = block["destination_start"]
        block_map: dict[int, int] = {}
        for index, byte_value in enumerate(decoded):
            offset = start + index
            buffer[offset] = byte_value
            covered_mask[offset] = True
            write_counts[offset] += 1
            last_writer[offset] = spec.block_id
            writers.setdefault(offset, []).append((spec.schedule_order, spec.block_id, byte_value))
            block_map[offset] = byte_value
        block_maps[spec.block_id] = block_map
        block["buffer"] = block_map

    covered_offsets = [offset for offset in range(CHR_RAM_SIZE) if covered_mask[offset]]
    uncovered_offsets = [offset for offset in range(CHR_RAM_SIZE) if not covered_mask[offset]]
    covered_ranges = ranges_from_offsets(covered_offsets)
    uncovered_ranges = ranges_from_offsets(uncovered_offsets)

    for block in decoded_blocks:
        spec: BlockSpec = block["spec"]
        block_map = block_maps[spec.block_id]
        comparison = _mismatch_entries(block["decoded"], capture_bytes, block["destination_start"])
        final_owned = [offset for offset in block_map if last_writer[offset] == spec.block_id]
        overwritten = [offset for offset in block_map if last_writer[offset] != spec.block_id]
        by_later: dict[str, list[int]] = {}
        for offset in overwritten:
            for later_order, later_id, later_byte in writers[offset]:
                if later_order > spec.schedule_order:
                    by_later.setdefault(later_id, []).append(offset)
        overwritten_by: list[dict[str, Any]] = []
        for later_id in sorted(by_later, key=lambda bid: next(
            b["spec"].schedule_order for b in decoded_blocks if b["spec"].block_id == bid
        )):
            offsets = sorted(by_later[later_id])
            equal_to_reconstruction = sum(
                1 for offset in offsets if block_map[offset] == buffer[offset]
            )
            later_block = next(b for b in decoded_blocks if b["spec"].block_id == later_id)
            equal_to_later = sum(
                1 for offset in offsets if block_map[offset] == later_block["buffer"][offset]
            )
            overwritten_by.append({
                "block_id": later_id,
                "schedule_order": later_block["spec"].schedule_order,
                "range_start": hex_addr(offsets[0]),
                "range_end": hex_addr(offsets[-1]),
                "bytes": len(offsets),
                "bytes_equal_to_reconstruction": equal_to_reconstruction,
                "bytes_equal_to_later_block": equal_to_later,
                "byte_content_equal": equal_to_later == len(offsets),
            })
        block["result"] = {
            "order": spec.schedule_order,
            "id": spec.block_id,
            "loader": spec.loader,
            "source_kind": spec.source_kind,
            "table_index": spec.table_index,
            "provenance": spec.provenance,
            "call_context": spec.call_context,
            "runtime_note": spec.runtime_note,
            "included_in_final_schedule": spec.included_in_final_schedule,
            "source_bank": block["source_bank"],
            "source_cpu_start": hex_addr(block["source_cpu_start"]),
            "source_cpu_end": hex_addr(block["source_cpu_end"]),
            "source_prg_offset_start": f"0x{block['source_prg_offset_start']:05X}",
            "source_prg_offset_end": f"0x{block['source_prg_offset_end']:05X}",
            "source_bytes_consumed": block["source_bytes_consumed"],
            "source_range_valid": block["source_range_valid"],
            "tile_count": block["tile_count"],
            "decoded_bytes": block["decoded_size"],
            "decoded_size_matches_tile_count": block["decoded_size"] == block["tile_count"] * 16,
            "destination_ppu_start": hex_addr(block["destination_start"]),
            "destination_ppu_end": hex_addr(block["destination_end"]),
            "destination_size_bytes": block["decoded_size"],
            "destination_valid": block["destination_valid"],
            "decode_status": "ok",
            "decoded_sha256": block["decoded_sha256"],
            "capture_comparison": comparison,
            "matching_capture_bytes": comparison["matching_bytes"],
            "mismatching_capture_bytes": comparison["mismatching_bytes"],
            "counts_as_matching_block": comparison["mismatch_count"] == 0,
            "final_writer_bytes": len(final_owned),
            "is_final_writer": len(final_owned) > 0,
            "overwritten_bytes": len(overwritten),
            "overwritten_by": overwritten_by,
        }

    overlaps: list[dict[str, Any]] = []
    ordered_blocks = sorted(decoded_blocks, key=lambda item: item["spec"].schedule_order)
    for i, earlier in enumerate(ordered_blocks):
        e_start = earlier["destination_start"]
        e_end = earlier["destination_end"]
        for later in ordered_blocks[i + 1:]:
            l_start = later["destination_start"]
            l_end = later["destination_end"]
            overlap_start = max(e_start, l_start)
            overlap_end = min(e_end, l_end)
            if overlap_start > overlap_end:
                continue
            bytes_count = overlap_end - overlap_start + 1
            earlier_slice = earlier["decoded"][overlap_start - e_start:overlap_end - e_start + 1]
            later_slice = later["decoded"][overlap_start - l_start:overlap_end - l_start + 1]
            matching = sum(1 for a, b in zip(earlier_slice, later_slice) if a == b)
            overlaps.append({
                "earlier_block_id": earlier["spec"].block_id,
                "earlier_order": earlier["spec"].schedule_order,
                "later_block_id": later["spec"].block_id,
                "later_order": later["spec"].schedule_order,
                "overlap_start": hex_addr(overlap_start),
                "overlap_end": hex_addr(overlap_end),
                "overlap_range": range_string(overlap_start, overlap_end),
                "bytes": bytes_count,
                "matching_bytes": matching,
                "mismatching_bytes": bytes_count - matching,
                "byte_content_equal": matching == bytes_count,
            })

    final_mismatches: list[dict[str, Any]] = []
    matching_final = 0
    for offset in covered_offsets:
        reconstructed = buffer[offset]
        captured = capture_bytes[offset]
        if reconstructed == captured:
            matching_final += 1
        else:
            final_mismatches.append({
                "offset": offset,
                "offset_hex": hex_u16(offset),
                "offset_chr": hex_addr(offset),
                "reconstructed": reconstructed,
                "capture": captured,
                "reconstructed_hex": f"0x{reconstructed:02X}",
                "capture_hex": f"0x{captured:02X}",
            })
    final_comparison = {
        "covered_bytes_compared": len(covered_offsets),
        "matching_bytes": matching_final,
        "mismatching_bytes": len(final_mismatches),
        "mismatch_count": len(final_mismatches),
        "mismatches": final_mismatches,
    }

    bytes_written_total = sum(block["decoded_size"] for block in decoded_blocks)
    unique_written = len(covered_offsets)
    overwritten_occurrences = sum(max(0, count - 1) for count in write_counts if count > 0)
    overwritten_unique_offsets = sum(1 for count in write_counts if count > 1)
    final_writer_bytes_total = sum(block["result"]["final_writer_bytes"] for block in decoded_blocks)
    matching_blocks = sum(1 for block in decoded_blocks if block["result"]["counts_as_matching_block"])
    mismatching_blocks = len(decoded_blocks) - matching_blocks
    final_writer_blocks = sum(1 for block in decoded_blocks if block["result"]["is_final_writer"])

    uncovered_zero = sum(1 for offset in uncovered_offsets if capture_bytes[offset] == 0)
    uncovered_nonzero_offsets = [offset for offset in uncovered_offsets if capture_bytes[offset] != 0]
    uncovered_nonzero_ranges: list[dict[str, Any]] = []
    for item in ranges_from_offsets(uncovered_nonzero_offsets):
        sample = capture_bytes[item["start"]:item["end"] + 1]
        uncovered_nonzero_ranges.append({
            **item,
            "nonzero_bytes": item["bytes"],
            "zero_bytes": 0,
            "first_bytes_hex": " ".join(f"{b:02X}" for b in sample[:32]),
        })
    zero_ranges = []
    for item in uncovered_ranges:
        sample = capture_bytes[item["start"]:item["end"] + 1]
        nonzero = sum(1 for b in sample if b != 0)
        if nonzero == 0:
            zero_ranges.append({**item, "zero_bytes": item["bytes"], "nonzero_bytes": 0})
    uncovered_analysis = {
        "uncovered_bytes": len(uncovered_offsets),
        "compared": False,
        "zero_bytes_in_uncovered": uncovered_zero,
        "nonzero_bytes_in_uncovered": len(uncovered_offsets) - uncovered_zero,
        "all_zero_ranges": zero_ranges,
        "nonzero_offset_ranges": uncovered_nonzero_ranges,
        "zero_range_bytes_total": sum(item["bytes"] for item in zero_ranges),
        "transition_font_region_bytes": sum(
            item["bytes"] for item in uncovered_ranges
            if item["start"] <= 0x1D1F and item["end"] >= 0x1D00
        ),
        "note": (
            "Uncovered offsets are not reconstructed and are excluded from the byte comparison. "
            "Capture statistics are reported for context only. Companion Capture 01 describes "
            "544 bytes in all-zero clear-loop ranges plus a 32-byte transition-font region "
            "($1D00-$1D1F); MesenCE PPU_WRITE_ANALYSIS reports 24/32 nonzero bytes in that region. "
            "The verifier reports the observed capture values without using them as reconstruction input."
        ),
    }

    result = {
        "decoded_blocks": decoded_blocks,
        "reconstructed_bytes": bytes(buffer),
        "reconstructed_sha256": sha256_bytes(bytes(buffer)),
        "covered_offsets": covered_offsets,
        "uncovered_offsets": uncovered_offsets,
        "covered_ranges": covered_ranges,
        "uncovered_ranges": uncovered_ranges,
        "overlaps": overlaps,
        "final_comparison": final_comparison,
        "uncovered_analysis": uncovered_analysis,
        "accounting": {
            "chr_ram_size_bytes": CHR_RAM_SIZE,
            "block_count": len(decoded_blocks),
            "blocks_in_final_writer_schedule": len(decoded_blocks),
            "final_writer_block_count": final_writer_blocks,
            "matching_blocks": matching_blocks,
            "mismatching_blocks": mismatching_blocks,
            "mismatching_block_ids": [
                block["spec"].block_id for block in decoded_blocks
                if not block["result"]["counts_as_matching_block"]
            ],
            "bytes_written_total": bytes_written_total,
            "unique_bytes_written": unique_written,
            "covered_bytes": len(covered_offsets),
            "uncovered_bytes": len(uncovered_offsets),
            "overwritten_occurrences": overwritten_occurrences,
            "overwritten_unique_offsets": overwritten_unique_offsets,
            "final_writer_bytes_total": final_writer_bytes_total,
            "write_count_histogram": {
                str(count): sum(1 for value in write_counts if value == count)
                for count in sorted(set(write_counts))
            },
            "checks": {
                "bytes_written_total_minus_overwritten_equals_covered": (
                    bytes_written_total - overwritten_occurrences == len(covered_offsets)
                ),
                "covered_plus_uncovered_equals_chr_ram_size": (
                    len(covered_offsets) + len(uncovered_offsets) == CHR_RAM_SIZE
                ),
                "final_writer_bytes_sum_equals_covered": final_writer_bytes_total == len(covered_offsets),
                "covered_range_sizes_sum": sum(item["bytes"] for item in covered_ranges) == len(covered_offsets),
                "uncovered_range_sizes_sum": sum(item["bytes"] for item in uncovered_ranges) == len(uncovered_offsets),
                "write_count_histogram_sum": sum(write_counts) == bytes_written_total,
            },
        },
    }
    return result


# ---------------------------------------------------------------------------
# Input validation, verification execution and evidence/model update
# ---------------------------------------------------------------------------

def _find_obligation(model: dict[str, Any], obligation_id: str) -> dict[str, Any]:
    for obligation in model.get("reconstruction_obligations", []):
        if obligation.get("id") == obligation_id:
            return obligation
    raise VerificationInputError(f"obligation {obligation_id!r} not found in model")


def _required_inputs_by_role(obligation: dict[str, Any]) -> dict[str, dict[str, Any]]:
    artifacts = [
        item for item in obligation.get("required_inputs", [])
        if item.get("kind") == "evidence_artifact"
    ]

    def find(legacy_id: str, suffix: str, role_word: str) -> dict[str, Any] | None:
        for item in artifacts:
            ref = str(item.get("reference", ""))
            if item.get("legacy_evidence_id") == legacy_id:
                return item
            if ref.lower().endswith(suffix) and role_word.lower() in str(item.get("role", "")).lower():
                return item
        for item in artifacts:
            if str(item.get("reference", "")).lower().endswith(suffix):
                return item
        return None

    rom = find("EV01", ".nes", "rom")
    prg = find("EV07", ".prg", "prg")
    capture = find("EV13", ".bin", "capture")
    missing = [name for name, value in (("rom", rom), ("prg", prg), ("capture", capture)) if value is None]
    if missing:
        raise VerificationInputError(
            f"OBL required_inputs missing artifact role(s): {', '.join(missing)}"
        )
    return {"rom": rom, "prg": prg, "capture": capture}


def _read_input_artifact(
    *,
    role: str,
    required_input: dict[str, Any],
    path: Path,
    expected_role_key: str,
) -> tuple[bytes, dict[str, Any]]:
    reference = str(required_input.get("reference", ""))
    expected_sha = required_input.get("required_sha256")
    if not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise VerificationInputError(
            f"{role}: required_sha256 is missing or not 64 lowercase hex characters"
        )
    if not path.is_file():
        raise VerificationInputError(f"{role}: required input file not found: {reference}")
    data = path.read_bytes()
    actual_sha = sha256_bytes(data)
    info = {
        "role": role,
        "role_key": expected_role_key,
        "evidence_id": required_input.get("evidence_id"),
        "legacy_evidence_id": required_input.get("legacy_evidence_id"),
        "path": reference,
        "size_bytes": len(data),
        "expected_sha256": expected_sha,
        "actual_sha256": actual_sha,
        "valid": actual_sha == expected_sha,
    }
    if actual_sha != expected_sha:
        raise VerificationInputError(
            f"{role}: SHA-256 mismatch for {reference}: expected {expected_sha}, got {actual_sha}"
        )
    return data, info


def validate_capture_artifact(capture_bytes: bytes, expected_sha256: str) -> dict[str, Any]:
    """Validate capture size (8,192 B) and SHA-256 against the required source hash."""

    if len(capture_bytes) != CHR_RAM_SIZE:
        raise VerificationInputError(
            f"capture size {len(capture_bytes)} != required {CHR_RAM_SIZE} bytes"
        )
    actual = sha256_bytes(capture_bytes)
    if actual != expected_sha256:
        raise VerificationInputError(
            f"capture SHA-256 mismatch: expected {expected_sha256}, got {actual}"
        )
    return {
        "size_bytes": len(capture_bytes),
        "actual_sha256": actual,
        "expected_sha256": expected_sha256,
        "valid": True,
    }


def _build_block_results_document(
    blocks: list[dict[str, Any]],
    excluded_blocks: list[dict[str, Any]],
    overlaps: list[dict[str, Any]],
    accounting: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema": BLOCK_RESULTS_SCHEMA,
        "verifier": {
            "identity": VERIFIER_IDENTITY,
            "version": VERIFIER_VERSION,
            "operation": VERIFIER_OPERATION,
        },
        "obligation_id": "OBL-0001",
        "decoder": DECODER_ALGORITHM,
        "blocks": [block["result"] for block in blocks],
        "excluded_documented_blocks": excluded_blocks,
        "overlaps": overlaps,
        "overwrite_accounting": accounting,
    }


def _build_coverage_document(
    coverage: dict[str, Any],
    accounting: dict[str, Any],
    uncovered_analysis: dict[str, Any],
    context: dict[str, Any],
    input_info: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema": COVERAGE_REPORT_SCHEMA,
        "verifier": {
            "identity": VERIFIER_IDENTITY,
            "version": VERIFIER_VERSION,
            "operation": VERIFIER_OPERATION,
        },
        "obligation_id": "OBL-0001",
        "chr_ram_size_bytes": CHR_RAM_SIZE,
        "address_range": "$0000-$1FFF",
        "range_calculation": (
            "Covered offsets are the union of destination intervals of the 15 decoded logical "
            "block entries applied in documented order; uncovered offsets are the complement "
            "within $0000-$1FFF. Ranges are calculated from the intervals, not hardcoded."
        ),
        "block_definition_context": {
            "room_id": context["room_id"],
            "room_header": context["room_header"],
            "room_inline_list": context["room_inline_list"],
            "t12_table_cpu_start": context.get("t12_table_cpu_start"),
            "t12_entries_parsed": context.get("t12_entries_parsed"),
            "t13_room_scan_matches": context.get("t13_table", {}).get("room_scan_matches"),
            "schedule_policy": context.get("schedule_policy"),
        },
        "covered_bytes": accounting["covered_bytes"],
        "uncovered_bytes": accounting["uncovered_bytes"],
        "covered_ranges": coverage["covered_ranges"],
        "uncovered_ranges": coverage["uncovered_ranges"],
        "uncovered_range_strings": [item["range"] for item in coverage["uncovered_ranges"]],
        "covered_range_strings": [item["range"] for item in coverage["covered_ranges"]],
        "coverage_fraction": accounting["covered_bytes"] / CHR_RAM_SIZE,
        "overwrite_accounting": accounting,
        "uncovered_capture_analysis": uncovered_analysis,
        "input_hashes": input_info,
        "reconstruction_validation": {
            "all_source_ranges_valid": True,
            "all_destination_ranges_valid": True,
            "no_out_of_range_access": True,
            "all_decoded_sizes_match_tile_counts": True,
        },
    }


def _acceptance_criteria(
    *,
    input_info: list[dict[str, Any]],
    result: dict[str, Any],
    obligation: dict[str, Any],
    inputs_unchanged: bool,
) -> list[dict[str, Any]]:
    expected = obligation.get("expected_result", {})
    accounting = result["accounting"]
    comparison = result["final_comparison"]
    covered_ranges_hex = range_strings(result["covered_offsets"])
    uncovered_ranges_hex = range_strings(result["uncovered_offsets"])
    expected_uncovered = expected.get("expected_uncovered_ranges", [])

    criteria = [
        {
            "id": "AC-1",
            "criterion": "Required input SHA-256 values are verified before reconstruction.",
            "status": "passed" if all(item["valid"] for item in input_info) else "failed",
            "details": {
                "inputs": [
                    {
                        "role": item["role"],
                        "path": item["path"],
                        "expected_sha256": item["expected_sha256"],
                        "actual_sha256": item["actual_sha256"],
                        "valid": item["valid"],
                    }
                    for item in input_info
                ]
            },
        },
        {
            "id": "AC-2",
            "criterion": "Output buffer is exactly 8,192 bytes covering CHR-RAM $0000-$1FFF.",
            "status": "passed" if (
                len(result["reconstructed_bytes"]) == CHR_RAM_SIZE
                and all(block["result"]["destination_valid"] for block in result["decoded_blocks"])
            ) else "failed",
            "details": {
                "reconstructed_size_bytes": len(result["reconstructed_bytes"]),
                "chr_ram_size_bytes": CHR_RAM_SIZE,
                "all_destination_ranges_valid": all(
                    block["result"]["destination_valid"] for block in result["decoded_blocks"]
                ),
            },
        },
        {
            "id": "AC-3",
            "criterion": (
                "Zero mismatches over the 7,616 covered offsets against "
                "chr_pattern_frame_0960.bin."
            ),
            "status": "passed" if (
                accounting["covered_bytes"] == expected.get("expected_covered_bytes")
                and comparison["mismatch_count"] == expected.get("expected_mismatches")
            ) else "failed",
            "details": {
                "expected_covered_bytes": expected.get("expected_covered_bytes"),
                "actual_covered_bytes": accounting["covered_bytes"],
                "expected_mismatches": expected.get("expected_mismatches"),
                "actual_mismatches": comparison["mismatch_count"],
                "covered_matching_bytes": comparison["matching_bytes"],
                "expected_covered_byte_matches": expected.get("expected_covered_byte_matches"),
            },
        },
        {
            "id": "AC-4",
            "criterion": (
                "Uncovered ranges are accounted for exactly (576 bytes: $07F0-$07FF, "
                "$0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF, $1D00-$1D1F)."
            ),
            "status": "passed" if (
                accounting["uncovered_bytes"] == expected.get("expected_uncovered_bytes")
                and uncovered_ranges_hex == expected_uncovered
            ) else "failed",
            "details": {
                "expected_uncovered_bytes": expected.get("expected_uncovered_bytes"),
                "actual_uncovered_bytes": accounting["uncovered_bytes"],
                "expected_uncovered_ranges": expected_uncovered,
                "actual_uncovered_ranges": uncovered_ranges_hex,
                "actual_covered_ranges": covered_ranges_hex,
            },
        },
        {
            "id": "AC-5",
            "criterion": (
                "The verifier is deterministic and read-only over all inputs "
                "(no writes to ROM, PRG or captures)."
            ),
            "status": "passed" if inputs_unchanged else "failed",
            "details": {
                "inputs_unchanged_during_run": inputs_unchanged,
                "timestamps_included_in_outputs": False,
                "network_access": False,
                "emulator_dependency": False,
            },
        },
    ]
    return criteria


def _build_discrepancies(result: dict[str, Any], excluded_blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    blocks_by_id = {block["spec"].block_id: block for block in result["decoded_blocks"]}
    room4 = blocks_by_id.get("Room list 4")
    de1c6 = blocks_by_id.get("DE1C(6)")
    de1c4 = blocks_by_id.get("DE1C(4)")
    de1c3 = blocks_by_id.get("DE1C(3)")
    accounting = result["accounting"]
    uncovered = result["uncovered_analysis"]

    discrepancies: list[dict[str, Any]] = []
    if room4 is not None:
        start = room4["result"]["destination_ppu_start"]
        end = room4["result"]["destination_ppu_end"]
        size = room4["result"]["decoded_bytes"]
        printed_end = "$0B8F"
        discrepancies.append({
            "id": "DISC-ROOM-LIST-4-END",
            "topic": "Room-list-4 endpoint: $0B8F versus arithmetic endpoint $0C8F",
            "documented_statement": (
                "docs/phase-5/EVIDENCE_INDEX.md section 3.2 prints Room list 4 output "
                "as $0AF0-$0B8F with 26 tiles (416 bytes)."
            ),
            "computed_result": (
                f"Derived from ROM inline entry: destination start {start}, tile_count "
                f"{room4['result']['tile_count']}, decoded size {size} bytes -> computed end {end}. "
                f"The printed end {printed_end} is inconsistent with {size} bytes from {start}."
            ),
            "resolution": (
                "Verifier uses the computed destination interval from addr_unit and tile count; "
                "the printed source typo is recorded, not silently corrected in source artifacts."
            ),
            "status": "recorded_and_resolved_by_computed_destination_interval",
        })
    discrepancies.append({
        "id": "DISC-BLOCK-COUNT",
        "topic": "Fourteen decoded blocks versus fifteen block/table rows",
        "documented_statement": (
            "Phase 5 claim CL10 says '14 decoded CHR blocks'; EVIDENCE_INDEX.md section 3.2 "
            "describes 15 logical block rows when the Object slot 0..3 row is expanded to four "
            "destinations (4 DE1C + 4 inline + DE1C(4) + DE1C(6) + 4 object slots + room entry 9)."
        ),
        "computed_result": (
            f"Verifier decoded {accounting['block_count']} logical blocks; block-level comparison "
            f"against capture gives {accounting['matching_blocks']} matching blocks and "
            f"{accounting['mismatching_blocks']} mismatching block(s) "
            f"({', '.join(accounting['mismatching_block_ids']) or 'none'}); "
            f"{accounting['final_writer_block_count']} blocks own final bytes. "
            f"DE1C(3) matches capture at its destination but all 128 of its bytes are re-written "
            f"by inline entries 2/3 with identical content, so it is not a final writer; "
            f"DE1C(6) is overwritten by DE1C(4)."
        ),
        "resolution": (
            "Verifier reports both counts explicitly: 15 logical decoded block rows; 14 block-level "
            "matches to capture (15 minus overwritten DE1C(6)); 13 blocks contributing final bytes. "
            "Coverage (7,616) is computed from destination interval union, so no historical count is "
            "used as input to the reconstruction."
        ),
        "status": "recorded_both_representations",
    })
    if de1c6 is not None and de1c4 is not None:
        discrepancies.append({
            "id": "DISC-OVERWRITTEN-DE1C-6",
            "topic": "Overwritten DE1C(6) block",
            "documented_statement": (
                "EVIDENCE_INDEX.md lists DE1C(6) (bank 1 $9578-$9587, 16 source bytes -> 32 bytes "
                "at $0800-$081F) as 0/32 match, overwritten by DE1C(4)."
            ),
            "computed_result": (
                f"DE1C(6) decoded {de1c6['result']['decoded_bytes']} bytes from bank "
                f"{de1c6['result']['source_bank']} {de1c6['result']['source_cpu_start']}-"
                f"{de1c6['result']['source_cpu_end']} ({de1c6['result']['source_bytes_consumed']} "
                f"source bytes); block-vs-capture match {de1c6['result']['matching_capture_bytes']}/"
                f"{de1c6['result']['decoded_bytes']}; overwritten by {de1c6['result']['overwritten_by']}. "
                f"DE1C(4) decoded {de1c4['result']['decoded_bytes']} bytes; match "
                f"{de1c4['result']['matching_capture_bytes']}/{de1c4['result']['decoded_bytes']}."
            ),
            "resolution": (
                "DE1C(6) is independently decoded and compared; it is included in bytes_written_total "
                "and overwritten accounting but is not a final contributor. DE1C(4) is final."
            ),
            "status": "recorded_and_accounted",
        })
    discrepancies.append({
        "id": "DISC-BYTE-ACCOUNTING",
        "topic": "Bytes written, finally covered, overwritten and uncovered",
        "documented_statement": (
            "Phase 5/OBL-0001 expects 7,616 covered bytes and 576 uncovered bytes; Companion "
            "Capture 01 describes 544 clear-loop zero bytes plus 32 transition-font bytes in the "
            "uncovered set."
        ),
        "computed_result": (
            f"bytes_written_total={accounting['bytes_written_total']}; covered={accounting['covered_bytes']}; "
            f"overwritten_occurrences={accounting['overwritten_occurrences']}; "
            f"overwritten_unique_offsets={accounting['overwritten_unique_offsets']}; "
            f"uncovered={accounting['uncovered_bytes']}; uncovered zero bytes in capture="
            f"{uncovered['zero_bytes_in_uncovered']}; uncovered nonzero bytes="
            f"{uncovered['nonzero_bytes_in_uncovered']}; all-zero ranges total="
            f"{uncovered['zero_range_bytes_total']}; transition-font region bytes="
            f"{uncovered['transition_font_region_bytes']}."
        ),
        "resolution": (
            "Uncovered bytes are not reconstructed. Ranges are calculated from the destination "
            "interval union: four all-zero capture ranges total 544 bytes, and $1D00-$1D1F is 32 "
            "bytes of leftover transition-font region (24/32 nonzero per MesenCE analysis; actual "
            "observed counts are reported above). '544 zeros plus 32 transition-font bytes' is an "
            "origin/range split, not a count of nonzero bytes."
        ),
        "status": "recorded_and_calculated",
    })
    discrepancies.append({
        "id": "DISC-TRANSITION-BLOCKS",
        "topic": "Transition DE1C(7)/(8) blocks excluded from final-writer accounting",
        "documented_statement": (
            "EVIDENCE_INDEX.md section 3.2 notes DE1C(7) (bank 8 $892B, 1 tile -> $1FF0-$1FFF) "
            "and DE1C(8) (2 tiles -> $0000-$001F) as transition writes later overwritten by "
            "gameplay CHR blocks."
        ),
        "computed_result": (
            "Excluded context blocks independently decoded: "
            + "; ".join(
                f"{block['id']} -> {block['destination_ppu_start']}-{block['destination_ppu_end']} "
                f"({block['decoded_bytes']} bytes, source {block['source_cpu_start']}-"
                f"{block['source_cpu_end']} = {block['source_bytes_hex']}, unique decoded bytes "
                f"{block['decoded_unique_bytes_hex']}, sha256 {block['decoded_sha256'][:16]}...)"
                for block in excluded_blocks
            )
        ),
        "resolution": (
            "Transition blocks are not rows of the Phase 5 final block table and are excluded from "
            "the 15-logical-block final-writer schedule, coverage accounting and final image. Their "
            "decoded context is reported separately; they are overwritten by DE1C(0)/DE1C(1) in the "
            "primary schedule."
        ),
        "status": "recorded_and_excluded_from_final_schedule",
    })
    de1c8 = next((block for block in excluded_blocks if block["id"] == "DE1C(8)"), None)
    if de1c8 is not None and de1c8.get("decoded_unique_bytes_hex") not in (None, ["0x80"]):
        discrepancies.append({
            "id": "DISC-DE1C-8-CONTENT",
            "topic": "DE1C(8) decoded content differs from the Phase 5 prose summary ('both $80 bytes')",
            "documented_statement": (
                "docs/phase-5/EVIDENCE_INDEX.md section 3.2 and docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md "
                "section 8.3 describe DE1C(8) (4 source bytes -> 32 bytes at $0000-$001F) as "
                "32 bytes of $80 ('both $80 bytes')."
            ),
            "computed_result": (
                f"Verifier reads bank 8 source bytes {de1c8['source_cpu_start']}-{de1c8['source_cpu_end']} "
                f"= {de1c8['source_bytes_hex']} and decodes tile 1 = {de1c8['decoded_tiles_hex'][0]} "
                f"and tile 2 = {de1c8['decoded_tiles_hex'][1]} for tile count {de1c8['tile_count']}. "
                "Control byte 0x0F in each tile means one literal repeated 15 times: the first tile "
                "literal is 0x80 and the second tile literal is 0xFF, so the decoded bytes are "
                "16 x 0x80 followed by 16 x 0xFF (not 32 x 0x80)."
            ),
            "resolution": (
                "The verifier uses the independently decoded DE1C(8) bytes and does not copy the "
                "prose summary. DE1C(8) is an excluded transition-context block overwritten by "
                "DE1C(1) in the final-writer schedule, so the final covered reconstruction and "
                "comparison are unaffected. The discrepancy is recorded, not silently corrected in source docs."
            ),
            "status": "recorded_new_discrepancy_excluded_from_final_accounting",
        })
    return discrepancies


def _build_verification_result(
    *,
    model: dict[str, Any],
    obligation: dict[str, Any],
    input_info: list[dict[str, Any]],
    rom_info: RomInfo,
    extracted_prg_sha: str,
    prg_reference_sha: str,
    capture_sha: str,
    context: dict[str, Any],
    result: dict[str, Any],
    block_results_doc: dict[str, Any],
    criteria: list[dict[str, Any]],
    discrepancies: list[dict[str, Any]],
    inputs_unchanged: bool,
) -> dict[str, Any]:
    all_passed = all(item["status"] == "passed" for item in criteria)
    status = "passed" if all_passed else "failed"
    accounting = result["accounting"]
    comparison = result["final_comparison"]
    return {
        "schema": RESULT_SCHEMA,
        "verifier": {
            "identity": VERIFIER_IDENTITY,
            "version": VERIFIER_VERSION,
            "operation": VERIFIER_OPERATION,
        },
        "obligation_id": obligation["id"],
        "claim_id": obligation["claim_id"],
        "source_model": {
            "schema": model["schema"],
            "schema_version": model["schema_version"],
            "claim_confidence_observed": next(
                (item["confidence"] for item in model["claims"] if item["id"] == obligation["claim_id"]),
                None,
            ),
        },
        "status": status,
        "acceptance_criteria": criteria,
        "inputs": input_info,
        "source_rom": {
            "path": next(item["path"] for item in input_info if item["role_key"] == "rom"),
            "size_bytes": rom_info.file_size,
            "sha256": next(item["actual_sha256"] for item in input_info if item["role_key"] == "rom"),
            "header_format": "NES 2.0",
            "header_size_bytes": rom_info.header_size,
            "mapper": rom_info.mapper,
            "submapper": rom_info.submapper,
            "mirroring": rom_info.mirroring,
            "prg_banks": rom_info.prg_banks,
            "prg_size_bytes": rom_info.prg_size_bytes,
            "chr_rom_size_bytes": rom_info.chr_size_bytes,
        },
        "extracted_prg": {
            "extraction_method": "Strip 16-byte NES 2.0 header; PRG is the next prg_banks*16384 bytes.",
            "size_bytes": len(rom_info.prg_bytes),
            "sha256": extracted_prg_sha,
            "matches_reference_prg_artifact_sha": extracted_prg_sha == prg_reference_sha,
            "reference_prg_sha256": prg_reference_sha,
            "used_for_reconstruction": True,
        },
        "capture": {
            "path": next(item["path"] for item in input_info if item["role_key"] == "capture"),
            "size_bytes": CHR_RAM_SIZE,
            "sha256": capture_sha,
            "expected_sha256": next(item["expected_sha256"] for item in input_info if item["role_key"] == "capture"),
            "valid": True,
            "compared_offsets": accounting["covered_bytes"],
            "excluded_uncovered_offsets": accounting["uncovered_bytes"],
        },
        "decoder_algorithm": DECODER_ALGORITHM,
        "block_definition_context": {
            "room_id": context["room_id"],
            "room_header": context["room_header"],
            "room_inline_list_entries": context["room_inline_list"]["entries"],
            "t12_table_cpu_start": context.get("t12_table_cpu_start"),
            "t12_entries_parsed": context.get("t12_entries_parsed"),
            "t13_room_scan_matches": context.get("t13_table", {}).get("room_scan_matches"),
            "schedule_policy": context.get("schedule_policy"),
        },
        "reconstruction": {
            "chr_ram_size_bytes": CHR_RAM_SIZE,
            "block_count": accounting["block_count"],
            "bytes_written_total": accounting["bytes_written_total"],
            "unique_bytes_written": accounting["unique_bytes_written"],
            "covered_bytes": accounting["covered_bytes"],
            "uncovered_bytes": accounting["uncovered_bytes"],
            "overwritten_occurrences": accounting["overwritten_occurrences"],
            "overwritten_unique_offsets": accounting["overwritten_unique_offsets"],
            "final_writer_block_count": accounting["final_writer_block_count"],
            "matching_blocks": accounting["matching_blocks"],
            "mismatching_blocks": accounting["mismatching_blocks"],
            "mismatching_block_ids": accounting["mismatching_block_ids"],
            "covered_ranges": result["covered_ranges"],
            "uncovered_ranges": result["uncovered_ranges"],
            "covered_range_strings": range_strings(result["covered_offsets"]),
            "uncovered_range_strings": range_strings(result["uncovered_offsets"]),
            "comparison": comparison,
            "overlaps": result["overlaps"],
            "overwrite_accounting": accounting,
            "uncovered_capture_analysis": result["uncovered_analysis"],
            "reconstructed_artifact": "reconstructed_chr_ram.bin",
            "reconstructed_sha256": result["reconstructed_sha256"],
            "reconstructed_uncovered_fill_byte": 0,
            "uncovered_bytes_are_not_reconstructed": True,
        },
        "discrepancies": discrepancies,
        "limitations": [
            "Verification covers the documented Phase 5 final-writer block model for room 0 at frame 960 only.",
            "Uncovered 576 bytes are not reconstructed; the reconstructed binary fills them with 0x00 and excludes them from comparison.",
            "Earlier title/transition/clear-loop/repeated runtime writes are not simulated; the final-writer block schedule reflects documented final content.",
            "The frame-960 CHR capture is an emulator capture, not hardware proof.",
            "Claim CL10 confidence is not changed by this verification; verification Evidence authority remains unclassified.",
        ],
        "inputs_unchanged_during_run": inputs_unchanged,
        "deterministic": True,
        "artifacts": [
            "verification_result.json",
            "verification_report.md",
            "reconstructed_chr_ram.bin",
            "block_results.json",
            "coverage_report.json",
            "verification_evidence.json",
            "semantic_model.v2.verified.json",
            "semantic_model.v2.verified.schema.json",
        ],
        "block_results_summary": {
            "decoded_block_count": len(block_results_doc["blocks"]),
            "excluded_transition_context_count": len(block_results_doc["excluded_documented_blocks"]),
            "overlap_count": len(block_results_doc["overlaps"]),
        },
    }


def _next_evidence_id(model: dict[str, Any]) -> str:
    ids = [record["id"] for record in model.get("evidence", {}).get("records", [])]
    numbers = [int(match.group(1)) for eid in ids if (match := re.fullmatch(r"EVD-(\d{4})", eid))]
    return f"EVD-{max(numbers, default=0) + 1:04d}"


def _build_actual_result(result_doc: dict[str, Any]) -> dict[str, Any]:
    accounting = result_doc["reconstruction"]
    comparison = accounting["comparison"]
    return {
        "verification_result_file": "verification_result.json",
        "status": result_doc["status"],
        "chr_ram_size_bytes": CHR_RAM_SIZE,
        "blocks_decoded": accounting["block_count"],
        "bytes_written_total": accounting["bytes_written_total"],
        "covered_bytes": accounting["covered_bytes"],
        "uncovered_bytes": accounting["uncovered_bytes"],
        "overwritten_occurrences": accounting["overwritten_occurrences"],
        "matching_blocks": accounting["matching_blocks"],
        "mismatching_blocks": accounting["mismatching_blocks"],
        "covered_byte_mismatches": comparison["mismatch_count"],
        "covered_byte_matches": comparison["matching_bytes"],
        "covered_ranges": accounting["covered_range_strings"],
        "uncovered_ranges": accounting["uncovered_range_strings"],
        "reconstructed_sha256": accounting["reconstructed_sha256"],
        "reconstructed_artifact": "reconstructed_chr_ram.bin",
        "capture_sha256": next(
            item["actual_sha256"] for item in result_doc["inputs"] if item["role_key"] == "capture"
        ),
        "acceptance_criteria_met": all(
            item["status"] == "passed" for item in result_doc["acceptance_criteria"]
        ),
        "deterministic": True,
    }


def _build_native_evidence_record(
    *,
    model: dict[str, Any],
    obligation: dict[str, Any],
    result_doc: dict[str, Any],
    evidence_id: str,
) -> dict[str, Any]:
    target_rom = model["target_rom"]
    accounting = result_doc["reconstruction"]
    comparison = accounting["comparison"]
    input_hashes = [
        {
            "role": item["role_key"],
            "evidence_id": item["evidence_id"],
            "legacy_evidence_id": item["legacy_evidence_id"],
            "path": item["path"],
            "expected_sha256": item["expected_sha256"],
            "actual_sha256": item["actual_sha256"],
            "size_bytes": item["size_bytes"],
            "valid": item["valid"],
        }
        for item in result_doc["inputs"]
    ]
    record = {
        "id": evidence_id,
        "legacy_ids": [],
        "kind": "verification_execution",
        "source_class": "verification_execution",
        "source_class_assignment": {
            "basis": "native_v2_execution",
            "legacy_kind": "verification_execution",
            "policy": "semantic_model_v2_native_execution",
        },
        "subject_identity": {
            "path_declaration": "output/semantic-model-v2/phase-5/verification/verification_result.json",
            "description_declaration": (
                "Deterministic read-only CHR-RAM reconstruction verification execution for "
                f"{obligation['id']} / {obligation['claim_id']} (frame-960 room-0 capture)."
            ),
        },
        "rom_context": {
            "rom_sha256": target_rom["file_sha256"],
            "mapper": target_rom["mapper"],
            "submapper": target_rom["submapper"],
            "origin": "recorded_in_source",
        },
        "producer": {
            "tool": VERIFIER_IDENTITY,
            "version": VERIFIER_VERSION,
            "origin": "recorded_in_source",
        },
        "operation": {
            "description": (
                "Independent DEBF byte-RLE reconstruction from PRG extracted from the original ROM, "
                "destination interval coverage calculation, and byte-exact comparison against the "
                "frame-960 CHR-RAM capture for OBL-0001 / CL10."
            ),
            "parameters": (
                f"obligation={obligation['id']}; claim={obligation['claim_id']}; room_id={ROOM_ID}; "
                f"frame={FRAME}; decoder=DEBF; block_schedule={accounting['block_count']} logical "
                "final-writer entries; read_only_inputs=true; no_network=true"
            ),
            "origin": "recorded_in_source",
        },
        "source_artifacts": {
            "identity": "verification_execution_inputs_and_outputs",
            "hash_declaration_text": accounting["reconstructed_sha256"],
            "hash_declarations": [
                {
                    "label": "reconstructed_chr_ram",
                    "declared_value": accounting["reconstructed_sha256"],
                    "algorithm": "sha256",
                    "extraction": "verbatim_single",
                }
            ],
            "hash_declaration_origin": "verifier_recorded",
        },
        "authority_assessment": {
            "status": "unclassified",
            "classification": "unclassified",
            "claim_relative": True,
            "claim_id": None,
            "basis": None,
            "source_basis": [],
            "note": (
                "Verification execution authority is not asserted here; claim CL10 confidence is "
                "unchanged. Authority remains claim-relative and unclassified."
            ),
        },
        "confidence": "OBSERVED",
        "confidence_origin": "recorded_in_source",
        "coverage": {
            "completeness": "partial",
            "completeness_origin": "recorded_in_source",
            "scope_description": (
                f"Covered offsets of the final-writer reconstruction ({accounting['covered_bytes']} of "
                f"{CHR_RAM_SIZE} CHR-RAM bytes); {accounting['uncovered_bytes']} uncovered bytes are not reconstructed."
            ),
            "covered_ranges": accounting["covered_range_strings"],
            "uncovered_ranges": accounting["uncovered_range_strings"],
        },
        "limitations": [
            "Covers the documented Phase 5 final-writer block model for room 0 at frame 960 only.",
            "Uncovered 576 bytes are not reconstructed and are excluded from the byte comparison.",
            "Emulator capture, not hardware proof; repeated earlier runtime writes are not simulated.",
            "Claim CL10 confidence is unchanged; authority_assessment remains unclassified.",
        ],
        "limitations_origin": "recorded_in_source",
        "missing_metadata": [],
        "legacy_v1": None,
        "verification_execution": {
            "verifier": {"identity": VERIFIER_IDENTITY, "version": VERIFIER_VERSION},
            "operation": VERIFIER_OPERATION,
            "obligation_id": obligation["id"],
            "claim_id": obligation["claim_id"],
            "command": (
                "python -m rom_inspector.chr_ram_verifier verify "
                "--model output/semantic-model-v2/phase-5/semantic_model.v2.json "
                "--obligation OBL-0001 --output-dir output/semantic-model-v2/phase-5/verification/"
            ),
            "input_hashes": input_hashes,
            "output_hashes": [
                {
                    "role": "reconstructed_chr_ram",
                    "path": "reconstructed_chr_ram.bin",
                    "sha256": accounting["reconstructed_sha256"],
                    "size_bytes": CHR_RAM_SIZE,
                },
                {
                    "role": "verification_result",
                    "path": "verification_result.json",
                    "sha256": sha256_bytes(dump_json(result_doc).encode("utf-8")),
                    "size_bytes": len(dump_json(result_doc).encode("utf-8")),
                },
            ],
            "result_summary": {
                "status": result_doc["status"],
                "chr_ram_size_bytes": CHR_RAM_SIZE,
                "blocks_decoded": accounting["block_count"],
                "bytes_written_total": accounting["bytes_written_total"],
                "covered_bytes": accounting["covered_bytes"],
                "uncovered_bytes": accounting["uncovered_bytes"],
                "overwritten_occurrences": accounting["overwritten_occurrences"],
                "matching_blocks": accounting["matching_blocks"],
                "mismatching_blocks": accounting["mismatching_blocks"],
                "covered_byte_mismatches": comparison["mismatch_count"],
                "covered_byte_matches": comparison["matching_bytes"],
                "covered_ranges": accounting["covered_range_strings"],
                "uncovered_ranges": accounting["uncovered_range_strings"],
                "reconstructed_sha256": accounting["reconstructed_sha256"],
                "capture_sha256": next(
                    item["actual_sha256"] for item in result_doc["inputs"] if item["role_key"] == "capture"
                ),
            },
            "acceptance_criteria": [
                {
                    "id": item["id"],
                    "criterion": item["criterion"],
                    "status": item["status"],
                }
                for item in result_doc["acceptance_criteria"]
            ],
            "artifacts": list(result_doc["artifacts"]),
            "deterministic": True,
        },
    }
    record["missing_metadata"] = sm.expected_evidence_missing_metadata(record)
    return record


def _updated_limitations(original_limitations: list[str], result_doc: dict[str, Any]) -> list[str]:
    kept = [
        item for item in original_limitations
        if not item.startswith("Historical claim only:")
    ]
    kept.extend([
        (
            "Verification execution (rom_inspector.chr_ram_verifier 1.0.0) covers the documented "
            "Phase 5 final-writer block model for room 0 at frame 960; earlier repeated runtime writes "
            "(first C1E3 pass, earlier DE1C(4), title/transition/clear-loop passes) are not simulated."
        ),
        (
            "Uncovered 576 bytes are not reconstructed; reconstructed_chr_ram.bin fills uncovered "
            "offsets with 0x00 and excludes them from the byte comparison."
        ),
        (
            "The frame-960 CHR capture is an emulator capture, not hardware proof; only one "
            "frame/room is verified."
        ),
        (
            "Verification Evidence authority_assessment remains unclassified and claim CL10 "
            "confidence is unchanged by this verification."
        ),
    ])
    return kept


def _build_updated_model(
    *,
    original_model: dict[str, Any],
    obligation_id: str,
    result_doc: dict[str, Any],
    evidence_record: dict[str, Any],
) -> dict[str, Any]:
    updated = copy.deepcopy(original_model)
    updated["evidence"]["records"].append(evidence_record)
    obligation = _find_obligation(updated, obligation_id)
    original_obligation = _find_obligation(original_model, obligation_id)
    obligation["actual_result"] = _build_actual_result(result_doc)
    obligation["verification_status"] = result_doc["status"]
    obligation["verification_status_origin"] = "recorded_in_source"
    obligation["verifier"] = {
        "identity": VERIFIER_IDENTITY,
        "version": VERIFIER_VERSION,
        "origin": "recorded_in_source",
    }
    obligation["produced_evidence_ids"] = [evidence_record["id"]]
    obligation["limitations"] = _updated_limitations(original_obligation.get("limitations", []), result_doc)
    return updated


def build_verified_schema() -> dict[str, Any]:
    """Return a backward-compatible extension of the v2 schema for native verification Evidence.

    The original bundled schema file and delivered original schema copy are
    never modified.  This extension keeps every original requirement and adds
    the native ``verification_execution`` Evidence record shape plus a
    ``verification_execution`` detail object on evidence records.
    """

    schema = copy.deepcopy(sm.load_schema())
    schema["$id"] = VERIFIED_SCHEMA_ID
    defs = schema["$defs"]
    source_class = defs["source_class"]
    if "verification_execution" not in source_class["enum"]:
        source_class["enum"].append("verification_execution")

    defs["verification_input_hash"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["role", "evidence_id", "legacy_evidence_id", "path", "expected_sha256", "actual_sha256", "size_bytes", "valid"],
        "properties": {
            "role": {"type": "string"},
            "evidence_id": {"type": ["string", "null"]},
            "legacy_evidence_id": {"type": ["string", "null"]},
            "path": {"type": "string"},
            "expected_sha256": {"$ref": "#/$defs/sha256"},
            "actual_sha256": {"$ref": "#/$defs/sha256"},
            "size_bytes": {"type": "integer", "minimum": 0},
            "valid": {"const": True},
        },
    }
    defs["verified_output_hash"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["role", "path", "sha256", "size_bytes"],
        "properties": {
            "role": {"type": "string"},
            "path": {"type": "string"},
            "sha256": {"$ref": "#/$defs/sha256"},
            "size_bytes": {"type": "integer", "minimum": 0},
        },
    }
    defs["verification_execution_detail"] = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "verifier", "operation", "obligation_id", "claim_id", "command",
            "input_hashes", "output_hashes", "result_summary", "acceptance_criteria",
            "artifacts", "deterministic",
        ],
        "properties": {
            "verifier": {
                "type": "object",
                "additionalProperties": False,
                "required": ["identity", "version"],
                "properties": {
                    "identity": {"const": VERIFIER_IDENTITY},
                    "version": {"type": "string"},
                },
            },
            "operation": {"type": "string"},
            "obligation_id": {"type": "string", "pattern": "^OBL-[0-9]{4}$"},
            "claim_id": {"type": "string", "pattern": "^CL[0-9]{2}$"},
            "command": {"type": "string"},
            "input_hashes": {"type": "array", "items": {"$ref": "#/$defs/verification_input_hash"}},
            "output_hashes": {"type": "array", "items": {"$ref": "#/$defs/verified_output_hash"}},
            "result_summary": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "status", "chr_ram_size_bytes", "blocks_decoded", "bytes_written_total",
                    "covered_bytes", "uncovered_bytes", "overwritten_occurrences",
                    "matching_blocks", "mismatching_blocks", "covered_byte_mismatches",
                    "covered_byte_matches", "covered_ranges", "uncovered_ranges",
                    "reconstructed_sha256", "capture_sha256",
                ],
                "properties": {
                    "status": {"type": "string", "enum": ["passed", "failed", "inconclusive"]},
                    "chr_ram_size_bytes": {"const": CHR_RAM_SIZE},
                    "blocks_decoded": {"type": "integer", "minimum": 0},
                    "bytes_written_total": {"type": "integer", "minimum": 0},
                    "covered_bytes": {"type": "integer", "minimum": 0},
                    "uncovered_bytes": {"type": "integer", "minimum": 0},
                    "overwritten_occurrences": {"type": "integer", "minimum": 0},
                    "matching_blocks": {"type": "integer", "minimum": 0},
                    "mismatching_blocks": {"type": "integer", "minimum": 0},
                    "covered_byte_mismatches": {"type": "integer", "minimum": 0},
                    "covered_byte_matches": {"type": "integer", "minimum": 0},
                    "covered_ranges": {"$ref": "#/$defs/string_array"},
                    "uncovered_ranges": {"$ref": "#/$defs/string_array"},
                    "reconstructed_sha256": {"$ref": "#/$defs/sha256"},
                    "capture_sha256": {"$ref": "#/$defs/sha256"},
                },
            },
            "acceptance_criteria": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "criterion", "status"],
                    "properties": {
                        "id": {"type": "string"},
                        "criterion": {"type": "string"},
                        "status": {"type": "string", "enum": ["passed", "failed", "blocked"]},
                    },
                },
            },
            "artifacts": {"$ref": "#/$defs/string_array"},
            "deterministic": {"const": True},
        },
    }

    evidence = defs["evidence_record"]
    props = evidence["properties"]
    props["legacy_ids"]["minItems"] = 0
    props["source_class_assignment"]["properties"]["basis"] = {
        "type": "string",
        "enum": ["legacy_v1_kind", "native_v2_execution"],
    }
    props["source_class_assignment"]["properties"]["policy"] = {
        "type": "string",
        "enum": [
            "semantic_model_v2_legacy_kind_to_source_class",
            "semantic_model_v2_native_execution",
        ],
    }
    props["source_artifacts"]["properties"]["identity"] = {
        "type": "string",
        "enum": [
            "legacy_v1_path_and_description_verbatim",
            "verification_execution_inputs_and_outputs",
        ],
    }
    props["source_artifacts"]["properties"]["hash_declaration_origin"] = {
        "type": "string",
        "enum": [
            "legacy_v1_sha256_field",
            "missing_legacy_metadata",
            "verifier_recorded",
        ],
    }
    legacy_v1_schema = copy.deepcopy(props["legacy_v1"])
    props["legacy_v1"] = {"oneOf": [legacy_v1_schema, {"type": "null"}]}
    props["verification_execution"] = {"$ref": "#/$defs/verification_execution_detail"}
    return schema


def validate_verified_model(
    updated_model: dict[str, Any],
    original_model: dict[str, Any],
    *,
    original_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate the updated model (extended schema + delta semantic invariants)."""

    schema = build_verified_schema()
    schema_errors = sm._format_schema_errors(schema, updated_model)  # reuse deterministic formatting
    errors: list[str] = []

    # Original model must validate under the original schema + original semantic checks.
    original_report = sm.build_validation_report(
        original_model, schema=sm.load_schema(), mapping=original_mapping
    )
    if original_report["summary"]["status"] != "passed":
        errors.append("original model validation did not pass")

    # Unchanged sections must be deep-equal to the original model.
    if updated_model.get("schema") != original_model.get("schema"):
        errors.append("schema identifier changed")
    if updated_model.get("schema_version") != original_model.get("schema_version"):
        errors.append("schema_version changed")
    for key in original_model:
        if key in ("evidence", "reconstruction_obligations"):
            continue
        if updated_model.get(key) != original_model.get(key):
            errors.append(f"unchanged top-level section changed: {key}")
    if set(updated_model.keys()) != set(original_model.keys()):
        errors.append("top-level key set changed")

    original_records = original_model["evidence"]["records"]
    updated_records = updated_model["evidence"]["records"]
    if updated_records[:-1] != original_records:
        errors.append("existing evidence records changed")
    if len(updated_records) != len(original_records) + 1:
        errors.append("expected exactly one appended evidence record")
    if updated_model["evidence"]["relationships"] != original_model["evidence"]["relationships"]:
        errors.append("evidence relationships changed")

    evidence_id = f"EVD-{len(original_records) + 1:04d}"
    new_record = updated_records[-1] if updated_records else {}
    if new_record.get("id") != evidence_id:
        errors.append(f"new evidence id {new_record.get('id')!r} != {evidence_id!r}")
    if new_record.get("kind") != "verification_execution":
        errors.append("new evidence kind must be verification_execution")
    if new_record.get("source_class") != "verification_execution":
        errors.append("new evidence source_class must be verification_execution")
    if new_record.get("legacy_ids") != []:
        errors.append("native verification evidence legacy_ids must be empty")
    if new_record.get("legacy_v1") is not None:
        errors.append("native verification evidence legacy_v1 must be null")
    verification = new_record.get("verification_execution", {})
    if verification.get("verifier", {}).get("identity") != VERIFIER_IDENTITY:
        errors.append("verification evidence verifier identity mismatch")
    if verification.get("verifier", {}).get("version") != VERIFIER_VERSION:
        errors.append("verification evidence verifier version mismatch")
    if verification.get("obligation_id") != "OBL-0001":
        errors.append("verification evidence obligation_id mismatch")
    if verification.get("claim_id") != "CL10":
        errors.append("verification evidence claim_id mismatch")
    if verification.get("deterministic") is not True:
        errors.append("verification evidence deterministic must be true")
    expected_missing = sm.expected_evidence_missing_metadata(new_record)
    if new_record.get("missing_metadata") != expected_missing:
        errors.append(
            f"verification evidence missing_metadata {new_record.get('missing_metadata')!r} != {expected_missing!r}"
        )
    if new_record.get("authority_assessment", {}).get("status") != "unclassified":
        errors.append("verification evidence authority_assessment must remain unclassified")

    # Obligation delta checks.
    original_obligations = original_model["reconstruction_obligations"]
    updated_obligations = updated_model["reconstruction_obligations"]
    if len(updated_obligations) != len(original_obligations):
        errors.append("obligation count changed")
    else:
        for index, (before, after) in enumerate(zip(original_obligations, updated_obligations)):
            if before["id"] != after["id"]:
                errors.append("obligation ids changed")
                continue
            if before["id"] != "OBL-0001":
                if before != after:
                    errors.append(f"unrelated obligation changed: {before['id']}")
                continue
            allowed_changes = {
                "actual_result", "verification_status", "verification_status_origin",
                "verifier", "produced_evidence_ids", "limitations",
            }
            for field in before:
                if field in allowed_changes:
                    continue
                if before.get(field) != after.get(field):
                    errors.append(f"OBL-0001 field changed unexpectedly: {field}")
            if after.get("verification_status") not in ("passed", "failed", "inconclusive"):
                errors.append(f"unexpected OBL-0001 status {after.get('verification_status')!r}")
            if after.get("verification_status_origin") != "recorded_in_source":
                errors.append("OBL-0001 verification_status_origin must be recorded_in_source")
            if after.get("verifier", {}).get("identity") != VERIFIER_IDENTITY or after.get("verifier", {}).get("version") != VERIFIER_VERSION:
                errors.append("OBL-0001 verifier identity/version mismatch")
            if after.get("verifier", {}).get("origin") != "recorded_in_source":
                errors.append("OBL-0001 verifier origin must be recorded_in_source")
            if after.get("produced_evidence_ids") != [evidence_id]:
                errors.append(f"OBL-0001 produced_evidence_ids must be [{evidence_id!r}]")
            if not isinstance(after.get("actual_result"), dict) or not after["actual_result"]:
                errors.append("OBL-0001 actual_result must be a non-empty object")
            elif after["actual_result"].get("status") != after.get("verification_status"):
                errors.append("OBL-0001 actual_result.status differs from verification_status")
            if not after.get("limitations"):
                errors.append("OBL-0001 limitations must not be empty")

    # Claim confidence preservation (CL10).
    before_claims = {c["id"]: c for c in original_model["claims"]}
    after_claims = {c["id"]: c for c in updated_model["claims"]}
    if before_claims != after_claims:
        errors.append("claims changed")
    for claim_id in before_claims:
        if before_claims[claim_id].get("confidence") != after_claims.get(claim_id, {}).get("confidence"):
            errors.append(f"claim {claim_id} confidence changed")

    return {
        "schema": "rom-inspector-semantic-model-v2-verified-validation/1",
        "schema_extension": VERIFIED_SCHEMA_ID,
        "schema_valid": not schema_errors,
        "schema_error_count": len(schema_errors),
        "schema_errors": schema_errors,
        "semantic_valid": not errors,
        "semantic_error_count": len(errors),
        "semantic_errors": errors,
        "status": "passed" if not schema_errors and not errors else "failed",
        "original_model_validation_status": original_report["summary"]["status"],
        "claim_confidence_before": {k: v.get("confidence") for k, v in before_claims.items()},
        "claim_confidence_after": {k: v.get("confidence") for k, v in after_claims.items()},
    }


def execute_verification(
    model: dict[str, Any],
    obligation_id: str,
    *,
    repo_root: Path | str = ".",
    rom_path: Path | str | None = None,
    prg_path: Path | str | None = None,
    capture_path: Path | str | None = None,
    original_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute the verifier against a v2 model dict and return an outcome bundle."""

    root = Path(repo_root)
    outcome: dict[str, Any] = {
        "status": "blocked",
        "result": None,
        "reconstructed_bytes": None,
        "block_results": None,
        "coverage_report": None,
        "verification_evidence": None,
        "updated_model": None,
        "verified_schema": build_verified_schema(),
        "verified_model_validation": None,
        "errors": [],
    }

    try:
        original_report = sm.build_validation_report(
            model, schema=sm.load_schema(), mapping=original_mapping
        )
        if original_report["summary"]["status"] != "passed":
            raise VerificationInputError("source v2 model failed schema/semantic validation")
        obligation = _find_obligation(model, obligation_id)
        if obligation.get("verification_status") != "not_run":
            raise VerificationInputError(
                f"obligation {obligation_id} verification_status is "
                f"{obligation.get('verification_status')!r}; provide the original v2 model with status not_run"
            )
        claim_id = obligation.get("claim_id")
        if not any(claim.get("id") == claim_id for claim in model.get("claims", [])):
            raise VerificationInputError(f"claim {claim_id!r} not found for obligation {obligation_id}")

        required = _required_inputs_by_role(obligation)
        rom_required = required["rom"]
        prg_required = required["prg"]
        capture_required = required["capture"]

        rom_file = Path(rom_path) if rom_path is not None else root / str(rom_required["reference"])
        prg_file = Path(prg_path) if prg_path is not None else root / str(prg_required["reference"])
        capture_file = Path(capture_path) if capture_path is not None else root / str(capture_required["reference"])

        rom_bytes, rom_info_record = _read_input_artifact(
            role="target_rom", required_input=rom_required, path=rom_file, expected_role_key="rom"
        )
        prg_bytes, prg_info_record = _read_input_artifact(
            role="prg_image", required_input=prg_required, path=prg_file, expected_role_key="prg"
        )
        capture_bytes, capture_info_record = _read_input_artifact(
            role="ppu_chr_capture", required_input=capture_required, path=capture_file, expected_role_key="capture"
        )

        target_rom = model["target_rom"]
        if rom_info_record["actual_sha256"] != target_rom.get("file_sha256"):
            raise VerificationInputError(
                "target ROM SHA-256 differs from model target_rom.file_sha256"
            )
        if prg_info_record["actual_sha256"] != target_rom.get("prg_sha256"):
            raise VerificationInputError(
                "PRG SHA-256 differs from model target_rom.prg_sha256"
            )
        validate_capture_artifact(capture_bytes, capture_info_record["expected_sha256"])

        rom_info = parse_nes2_rom(rom_bytes)
        if rom_info.mapper != target_rom.get("mapper"):
            raise VerificationInputError(
                f"ROM header mapper {rom_info.mapper} != model mapper {target_rom.get('mapper')}"
            )
        if rom_info.submapper != target_rom.get("submapper"):
            raise VerificationInputError(
                f"ROM header submapper {rom_info.submapper} != model submapper {target_rom.get('submapper')}"
            )
        if rom_info.prg_size_bytes != target_rom.get("prg_size"):
            raise VerificationInputError(
                f"extracted PRG size {rom_info.prg_size_bytes} != model prg_size {target_rom.get('prg_size')}"
            )
        extracted_prg = rom_info.prg_bytes
        extracted_prg_sha = sha256_bytes(extracted_prg)
        if extracted_prg_sha != prg_info_record["expected_sha256"]:
            raise VerificationInputError(
                f"extracted PRG SHA-256 {extracted_prg_sha} != required EV07 hash "
                f"{prg_info_record['expected_sha256']}"
            )
        if extracted_prg != prg_bytes:
            raise VerificationInputError(
                "extracted PRG bytes differ from the required PRG reference artifact bytes"
            )
        if rom_info.chr_size_bytes != 0 or target_rom.get("chr_ram_size", CHR_RAM_SIZE) != CHR_RAM_SIZE:
            raise VerificationInputError(
                "target ROM CHR layout does not match 8 KiB CHR-RAM requirement"
            )

        prg = BankedPrg(extracted_prg, rom_info.prg_banks, PRG_BANK_SIZE)
        schedule, context = build_primary_block_schedule(prg, ROOM_ID)
        decoded_blocks = [decode_block(prg, spec) for spec in schedule]
        applied = apply_schedule(decoded_blocks, capture_bytes)

        transition_specs = build_transition_context_blocks(prg)
        excluded_decoded = [decode_block(prg, spec) for spec in transition_specs]
        excluded_blocks: list[dict[str, Any]] = []
        for block in excluded_decoded:
            spec: BlockSpec = block["spec"]
            overwritten_by = [
                primary["spec"].block_id
                for primary in decoded_blocks
                if not (
                    primary["destination_end"] < block["destination_start"]
                    or primary["destination_start"] > block["destination_end"]
                )
            ]
            source_bytes_hex = prg.read_range(
                block["source_bank"], block["source_cpu_start"], block["source_bytes_consumed"]
            ).hex()
            excluded_blocks.append({
                "id": spec.block_id,
                "loader": spec.loader,
                "provenance": spec.provenance,
                "call_context": spec.call_context,
                "runtime_note": spec.runtime_note,
                "included_in_final_schedule": False,
                "source_bank": block["source_bank"],
                "source_cpu_start": hex_addr(block["source_cpu_start"]),
                "source_cpu_end": hex_addr(block["source_cpu_end"]),
                "source_bytes_consumed": block["source_bytes_consumed"],
                "source_bytes_hex": source_bytes_hex,
                "source_prg_offset_start": f"0x{block['source_prg_offset_start']:05X}",
                "source_prg_offset_end": f"0x{block['source_prg_offset_end']:05X}",
                "tile_count": block["tile_count"],
                "decoded_bytes": block["decoded_size"],
                "destination_ppu_start": hex_addr(block["destination_start"]),
                "destination_ppu_end": hex_addr(block["destination_end"]),
                "decoded_sha256": block["decoded_sha256"],
                "decoded_preview_hex": " ".join(f"{b:02X}" for b in block["decoded"][:32]),
                "decoded_tiles_hex": [
                    block["decoded"][i * 16:(i + 1) * 16].hex()
                    for i in range(block["tile_count"])
                ],
                "decoded_unique_bytes_hex": [f"0x{b:02X}" for b in sorted(set(block["decoded"]))],
                "overwritten_by_primary_schedule_blocks": overwritten_by,
                "counted_in_final_coverage": False,
            })

        # Re-read input hashes to assert the run was read-only.
        inputs_unchanged = (
            sha256_file(rom_file) == rom_info_record["actual_sha256"]
            and sha256_file(prg_file) == prg_info_record["actual_sha256"]
            and sha256_file(capture_file) == capture_info_record["actual_sha256"]
        )
        input_info = [rom_info_record, prg_info_record, capture_info_record]
        criteria = _acceptance_criteria(
            input_info=input_info,
            result=applied,
            obligation=obligation,
            inputs_unchanged=inputs_unchanged,
        )
        status = "passed" if all(item["status"] == "passed" for item in criteria) else "failed"
        block_results_doc = _build_block_results_document(
            applied["decoded_blocks"], excluded_blocks, applied["overlaps"], applied["accounting"]
        )
        result_doc = _build_verification_result(
            model=model,
            obligation=obligation,
            input_info=input_info,
            rom_info=rom_info,
            extracted_prg_sha=extracted_prg_sha,
            prg_reference_sha=prg_info_record["actual_sha256"],
            capture_sha=capture_info_record["actual_sha256"],
            context=context,
            result=applied,
            block_results_doc=block_results_doc,
            criteria=criteria,
            discrepancies=_build_discrepancies(applied, excluded_blocks),
            inputs_unchanged=inputs_unchanged,
        )
        result_doc["status"] = status
        coverage_report = _build_coverage_document(
            {
                "covered_ranges": applied["covered_ranges"],
                "uncovered_ranges": applied["uncovered_ranges"],
            },
            applied["accounting"],
            applied["uncovered_analysis"],
            context,
            input_info,
        )
        evidence_id = _next_evidence_id(model)
        evidence_record = _build_native_evidence_record(
            model=model,
            obligation=obligation,
            result_doc=result_doc,
            evidence_id=evidence_id,
        )
        updated_model = _build_updated_model(
            original_model=model,
            obligation_id=obligation_id,
            result_doc=result_doc,
            evidence_record=evidence_record,
        )
        verified_validation = validate_verified_model(
            updated_model, model, original_mapping=original_mapping
        )
        if verified_validation["status"] != "passed":
            raise VerificationInputError(
                "updated verified model failed validation: "
                + "; ".join(
                    [f"schema: {e['path']}: {e['message']}" for e in verified_validation["schema_errors"][:5]]
                    + verified_validation["semantic_errors"][:5]
                )
            )
        updated_obligation = _find_obligation(updated_model, obligation_id)
        evidence_wrapper = {
            "schema": EVIDENCE_WRAPPER_SCHEMA,
            "obligation_id": obligation_id,
            "claim_id": obligation["claim_id"],
            "evidence_record_id": evidence_id,
            "evidence_record": evidence_record,
            "obligation_update": {
                "before": {
                    "verification_status": obligation.get("verification_status"),
                    "verification_status_origin": obligation.get("verification_status_origin"),
                    "verifier": obligation.get("verifier"),
                    "produced_evidence_ids": obligation.get("produced_evidence_ids"),
                    "actual_result": obligation.get("actual_result"),
                },
                "after": {
                    "verification_status": updated_obligation["verification_status"],
                    "verification_status_origin": updated_obligation["verification_status_origin"],
                    "verifier": updated_obligation["verifier"],
                    "produced_evidence_ids": updated_obligation["produced_evidence_ids"],
                    "actual_result": updated_obligation["actual_result"],
                },
            },
            "claim_confidence": {
                "claim_id": obligation["claim_id"],
                "before": next(c["confidence"] for c in model["claims"] if c["id"] == obligation["claim_id"]),
                "after": next(c["confidence"] for c in updated_model["claims"] if c["id"] == obligation["claim_id"]),
                "changed": False,
            },
            "updated_model_file": "semantic_model.v2.verified.json",
            "validation": verified_validation,
        }
        outcome.update({
            "status": status,
            "result": result_doc,
            "reconstructed_bytes": applied["reconstructed_bytes"],
            "block_results": block_results_doc,
            "coverage_report": coverage_report,
            "verification_evidence": evidence_wrapper,
            "updated_model": updated_model,
            "verified_model_validation": verified_validation,
            "errors": [],
        })
        return outcome
    except AmbiguousSpecificationError as exc:
        outcome["status"] = "inconclusive"
        outcome["errors"] = [str(exc)]
        outcome["result"] = _blocked_or_inconclusive_result(model, obligation_id, "inconclusive", [str(exc)])
        return outcome
    except VerificationInputError as exc:
        outcome["status"] = "blocked"
        outcome["errors"] = [str(exc)]
        outcome["result"] = _blocked_or_inconclusive_result(model, obligation_id, "blocked", [str(exc)])
        return outcome
    except SpecificationError as exc:
        outcome["status"] = "blocked"
        outcome["errors"] = [str(exc)]
        outcome["result"] = _blocked_or_inconclusive_result(model, obligation_id, "blocked", [str(exc)])
        return outcome


def _blocked_or_inconclusive_result(
    model: dict[str, Any], obligation_id: str, status: str, errors: list[str]
) -> dict[str, Any]:
    claim_id = None
    for obligation in model.get("reconstruction_obligations", []):
        if obligation.get("id") == obligation_id:
            claim_id = obligation.get("claim_id")
            break
    return {
        "schema": RESULT_SCHEMA,
        "verifier": {
            "identity": VERIFIER_IDENTITY,
            "version": VERIFIER_VERSION,
            "operation": VERIFIER_OPERATION,
        },
        "obligation_id": obligation_id,
        "claim_id": claim_id,
        "status": status,
        "errors": errors,
        "acceptance_criteria": [],
        "deterministic": True,
        "model_update": {"performed": False, "reason": "verification did not complete successfully"},
    }


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------

def build_markdown_report(
    result_doc: dict[str, Any],
    block_results: dict[str, Any] | None,
    coverage_report: dict[str, Any] | None,
    evidence_wrapper: dict[str, Any] | None,
) -> str:
    lines: list[str] = []
    add = lines.append
    add("# CHR-RAM Reconstruction Verification Report — OBL-0001 / CL10")
    add("")
    add(f"**Status:** `{result_doc.get('status')}`")
    add(f"**Verifier:** `{VERIFIER_IDENTITY}` version `{VERIFIER_VERSION}` (operation `{VERIFIER_OPERATION}`)")
    add(f"**Obligation:** `{result_doc.get('obligation_id')}` — claim `{result_doc.get('claim_id')}`")
    add("**Inputs:** original NES 2.0 ROM, extracted PRG, frame-960 CHR-RAM capture (read-only; no network/emulator)")
    add("")
    if result_doc.get("status") in ("blocked", "inconclusive"):
        add("## Errors")
        add("")
        for error in result_doc.get("errors", []):
            add(f"- {error}")
        add("")
        return "\n".join(lines) + "\n"

    add("## 1. Input hash validation")
    add("")
    add("| Role | Path | Size | Expected SHA-256 | Actual SHA-256 | Valid |")
    add("|---|---|---:|---|---|---|")
    for item in result_doc["inputs"]:
        add(f"| {item['role']} | `{item['path']}` | {item['size_bytes']:,} | `{item['expected_sha256']}` | "
            f"`{item['actual_sha256']}` | {str(item['valid']).lower()} |")
    add("")
    add(f"- ROM header: {result_doc['source_rom']['header_format']}, mapper {result_doc['source_rom']['mapper']} "
        f"submapper {result_doc['source_rom']['submapper']}, PRG banks {result_doc['source_rom']['prg_banks']} "
        f"({result_doc['source_rom']['prg_size_bytes']:,} bytes), CHR ROM {result_doc['source_rom']['chr_rom_size_bytes']} bytes.")
    add(f"- Extracted PRG: {result_doc['extracted_prg']['size_bytes']:,} bytes, SHA-256 "
        f"`{result_doc['extracted_prg']['sha256']}` (matches reference PRG artifact: "
        f"{str(result_doc['extracted_prg']['matches_reference_prg_artifact_sha']).lower()}).")
    add(f"- Capture: {result_doc['capture']['size_bytes']} bytes, SHA-256 `{result_doc['capture']['sha256']}`.")
    add("")
    add("## 2. Decoder algorithm traceability")
    add("")
    add(f"- **Algorithm:** {result_doc['decoder_algorithm']['name']}")
    add(f"- **Implementation:** {result_doc['decoder_algorithm']['implementation']}")
    add(f"- **Destination formula:** {result_doc['decoder_algorithm']['destination_formula']}")
    add("- **Source definitions:**")
    for source in result_doc["decoder_algorithm"]["source_definitions"]:
        add(f"  - {source}")
    add("")
    add("## 3. Block-level reconstruction results")
    add("")
    if block_results is not None:
        add("| # | Block | Loader | Source bank/CPU | Source bytes | Tiles | Dest | Decoded B | Capture match | Final bytes | Overwritten B |")
        add("|---:|---|---|---|---:|---:|---|---:|---|---:|---:|")
        for block in block_results["blocks"]:
            add(f"| {block['order']} | {block['id']} | {block['loader']} | "
                f"bank {block['source_bank']} {block['source_cpu_start']}–{block['source_cpu_end']} | "
                f"{block['source_bytes_consumed']} | {block['tile_count']} | "
                f"{block['destination_ppu_start']}–{block['destination_ppu_end']} | {block['decoded_bytes']} | "
                f"{block['matching_capture_bytes']}/{block['decoded_bytes']} | {block['final_writer_bytes']} | "
                f"{block['overwritten_bytes']} |")
        add("")
        add("### Excluded documented transition context")
        add("")
        add("| Block | Source bank/CPU | Tiles | Dest | Decoded B | Overwritten by primary blocks |")
        add("|---|---|---:|---|---:|---|")
        for block in block_results["excluded_documented_blocks"]:
            add(f"| {block['id']} | bank {block['source_bank']} {block['source_cpu_start']}–{block['source_cpu_end']} | "
                f"{block['tile_count']} | {block['destination_ppu_start']}–{block['destination_ppu_end']} | "
                f"{block['decoded_bytes']} | {', '.join(block['overwritten_by_primary_schedule_blocks']) or 'none'} |")
        add("")
        add("These transition blocks are not rows of the Phase 5 final-writer block table and are excluded from coverage accounting. "
            "Earlier repeated runtime loads (first $C1E3 pass, earlier $DE1C(4), title/transition/clear-loop writes) are likewise not re-simulated; "
            "the final-writer schedule reflects documented final content.")
        add("")
    add("## 4. Coverage and overwrite accounting")
    add("")
    recon = result_doc["reconstruction"]
    add(f"- CHR-RAM size: **{recon['chr_ram_size_bytes']:,}** bytes ($0000–$1FFF).")
    add(f"- Logical blocks decoded: **{recon['block_count']}**; bytes written total: **{recon['bytes_written_total']:,}**.")
    add(f"- Finally covered bytes: **{recon['covered_bytes']:,}**; uncovered bytes: **{recon['uncovered_bytes']:,}**.")
    add(f"- Overwritten occurrences: **{recon['overwritten_occurrences']}**; overwritten unique offsets: "
        f"**{recon['overwritten_unique_offsets']}**; final-writer blocks: **{recon['final_writer_block_count']}**.")
    add(f"- Block-level capture matches: **{recon['matching_blocks']}**; mismatches: **{recon['mismatching_blocks']}** "
        f"({', '.join(recon['mismatching_block_ids']) or 'none'}).")
    add(f"- Covered ranges: " + ", ".join(f"`{item['range']}` ({item['bytes']} B)" for item in recon["covered_ranges"]) + ".")
    add(f"- Uncovered ranges: " + ", ".join(f"`{item['range']}` ({item['bytes']} B)" for item in recon["uncovered_ranges"]) + ".")
    add("")
    if block_results is not None and block_results["overlaps"]:
        add("### Overlap / overwrite order")
        add("")
        add("| Earlier | Later | Overlap | Bytes | Content equal |")
        add("|---|---|---|---:|---|")
        for overlap in block_results["overlaps"]:
            add(f"| {overlap['earlier_block_id']} | {overlap['later_block_id']} | {overlap['overlap_range']} | "
                f"{overlap['bytes']} | {str(overlap['byte_content_equal']).lower()} |")
        add("")
    add("## 5. Byte-exact comparison")
    add("")
    comparison = recon["comparison"]
    add(f"- Covered offsets compared: **{comparison['covered_bytes_compared']:,}**.")
    add(f"- Matching bytes: **{comparison['matching_bytes']:,}**; mismatching bytes: **{comparison['mismatching_bytes']}**.")
    if comparison["mismatches"]:
        add("")
        add("### Mismatches (first 50)")
        add("")
        add("| Offset | Reconstructed | Capture |")
        add("|---|---|---|")
        for item in comparison["mismatches"][:50]:
            add(f"| {item['offset_hex']} | {item['reconstructed_hex']} | {item['capture_hex']} |")
        add("")
    else:
        add("- No mismatches over covered offsets.")
    add("")
    add(f"- Reconstructed binary artifact: `reconstructed_chr_ram.bin` (8,192 bytes; SHA-256 `{recon['reconstructed_sha256']}`). "
        "Uncovered offsets are filled with `0x00` and marked not reconstructed.")
    add("")
    add("### Uncovered capture analysis (context only; not reconstructed)")
    add("")
    ua = recon["uncovered_capture_analysis"]
    add(f"- Uncovered bytes: {ua['uncovered_bytes']}; zero bytes in capture: {ua['zero_bytes_in_uncovered']}; "
        f"nonzero bytes in capture: {ua['nonzero_bytes_in_uncovered']}.")
    add(f"- All-zero ranges in capture: " + (
        ", ".join(f"`{item['range']}` ({item['bytes']} B)" for item in ua["all_zero_ranges"]) or "none"
    ) + f" — total {ua['zero_range_bytes_total']} bytes.")
    add(f"- Transition-font region bytes ($1D00–$1D1F): {ua['transition_font_region_bytes']}; "
        "MesenCE PPU_WRITE_ANALYSIS reports 24/32 nonzero in this region.")
    add(f"- {ua['note']}")
    add("")
    add("## 6. Acceptance criteria")
    add("")
    add("| ID | Criterion | Status |")
    add("|---|---|---|")
    for item in result_doc["acceptance_criteria"]:
        add(f"| {item['id']} | {item['criterion']} | {item['status']} |")
    add("")
    add("## 7. Documented inconsistencies and resolution")
    add("")
    for item in result_doc["discrepancies"]:
        add(f"### {item['id']} — {item['topic']}")
        add("")
        add(f"- **Documented:** {item['documented_statement']}")
        add(f"- **Computed:** {item['computed_result']}")
        add(f"- **Resolution / verifier representation:** {item['resolution']}")
        add(f"- **Status:** `{item['status']}`")
        add("")
    add("## 8. Verification Evidence and OBL-0001 update")
    add("")
    if evidence_wrapper is not None:
        ev = evidence_wrapper["evidence_record"]
        add(f"- New first-class Evidence record: `{ev['id']}` (kind `{ev['kind']}`, source_class `{ev['source_class']}`).")
        add(f"- Verifier recorded in evidence: `{ev['producer']['tool']}` version `{ev['producer']['version']}`, operation `{ev['operation']['description']}`.")
        add("- Input hashes recorded in `verification_evidence.json` / evidence `verification_execution.input_hashes`.")
        add(f"- Evidence coverage: `{ev['coverage']['completeness']}` — {ev['coverage']['scope_description']}")
        add(f"- Evidence confidence: `{ev['confidence']}`; authority_assessment: `{ev['authority_assessment']['status']}` (claim-relative, unclassified).")
        add(f"- OBL-0001 status before: `{evidence_wrapper['obligation_update']['before']['verification_status']}` -> "
            f"after: `{evidence_wrapper['obligation_update']['after']['verification_status']}` "
            f"(origin `{evidence_wrapper['obligation_update']['after']['verification_status_origin']}`).")
        add(f"- OBL-0001 verifier: `{evidence_wrapper['obligation_update']['after']['verifier']['identity']}` "
            f"`{evidence_wrapper['obligation_update']['after']['verifier']['version']}`; produced evidence: "
            f"{evidence_wrapper['obligation_update']['after']['produced_evidence_ids']}.")
        add(f"- Claim CL10 confidence before: `{evidence_wrapper['claim_confidence']['before']}` -> "
            f"after: `{evidence_wrapper['claim_confidence']['after']}` (changed: `{str(evidence_wrapper['claim_confidence']['changed']).lower()}`).")
        add(f"- Updated model: `semantic_model.v2.verified.json`; validation status: "
            f"`{evidence_wrapper['validation']['status']}` "
            f"(schema valid: `{str(evidence_wrapper['validation']['schema_valid']).lower()}`, "
            f"semantic valid: `{str(evidence_wrapper['validation']['semantic_valid']).lower()}`).")
        add("- The original `semantic_model.v2.json` and original schema are unchanged. The verified model validates against "
            "the backward-compatible schema extension `semantic_model.v2.verified.schema.json` (native `verification_execution` evidence).")
    else:
        add("- No Evidence record or obligation update was created because verification did not complete successfully.")
    add("")
    add("## 9. Limitations")
    add("")
    for item in result_doc.get("limitations", []):
        add(f"- {item}")
    add("")
    add("## 10. Reproducibility")
    add("")
    add("```powershell")
    add('$env:PYTHONPATH = "src"')
    add("python -m rom_inspector.chr_ram_verifier verify \\")
    add("    --model output/semantic-model-v2/phase-5/semantic_model.v2.json \\")
    add("    --obligation OBL-0001 \\")
    add("    --output-dir output/semantic-model-v2/phase-5/verification/")
    add("```")
    add("")
    add("Deterministic outputs (no timestamps, no absolute paths, UTF-8/LF JSON, deterministic binary). "
        "Read-only over all inputs; no network access and no emulator dependency.")
    add("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# File outputs and CLI
# ---------------------------------------------------------------------------

def write_outputs(outcome: dict[str, Any], output_dir: Path | str) -> list[str]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    def write_bytes(name: str, data: bytes) -> None:
        (out / name).write_bytes(data)
        written.append(name)

    def write_text(name: str, text: str) -> None:
        write_bytes(name, text.encode("utf-8"))

    result_doc = outcome.get("result")
    if result_doc is not None:
        write_text("verification_result.json", dump_json(result_doc))
    if outcome.get("reconstructed_bytes") is not None:
        write_bytes("reconstructed_chr_ram.bin", outcome["reconstructed_bytes"])
    if outcome.get("block_results") is not None:
        write_text("block_results.json", dump_json(outcome["block_results"]))
    if outcome.get("coverage_report") is not None:
        write_text("coverage_report.json", dump_json(outcome["coverage_report"]))
    if outcome.get("verification_evidence") is not None:
        write_text("verification_evidence.json", dump_json(outcome["verification_evidence"]))
    if outcome.get("updated_model") is not None:
        write_text("semantic_model.v2.verified.json", dump_json(outcome["updated_model"]))
    if outcome.get("verified_schema") is not None:
        write_text("semantic_model.v2.verified.schema.json", dump_json(outcome["verified_schema"]))
    if result_doc is not None:
        write_text(
            "verification_report.md",
            build_markdown_report(
                result_doc,
                outcome.get("block_results"),
                outcome.get("coverage_report"),
                outcome.get("verification_evidence"),
            ),
        )
    return sorted(set(written))


def verify_cli(
    model_path: str | Path,
    obligation_id: str,
    output_dir: str | Path,
    *,
    repo_root: str | Path = ".",
) -> int:
    model_file = Path(model_path)
    try:
        model = json.loads(model_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read model: {exc}", file=sys.stderr)
        return 3
    mapping = None
    mapping_candidate = model_file.parent / "evidence_mapping.json"
    if mapping_candidate.is_file():
        try:
            mapping = json.loads(mapping_candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            mapping = None
    outcome = execute_verification(
        model, obligation_id, repo_root=repo_root, original_mapping=mapping
    )
    written = write_outputs(outcome, output_dir)
    status = outcome["status"]
    print(f"CHR-RAM verification {obligation_id}: {status}")
    if outcome["errors"]:
        for error in outcome["errors"]:
            print(f"  error: {error}", file=sys.stderr)
    print(f"Wrote {len(written)} files to {output_dir}")
    for name in written:
        print(f"  - {name}")
    if status == "passed":
        return 0
    if status in ("failed", "inconclusive"):
        return 1
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m rom_inspector.chr_ram_verifier",
        description="Independent deterministic CHR-RAM reconstruction verifier (OBL-0001).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    verify_parser = subparsers.add_parser("verify", help="Verify OBL-0001 CHR-RAM reconstruction.")
    verify_parser.add_argument("--model", required=True, help="Path to the original v2 semantic model JSON.")
    verify_parser.add_argument("--obligation", required=True, help="Obligation ID (OBL-0001).")
    verify_parser.add_argument("--output-dir", required=True, help="Directory for verification artifacts.")
    verify_parser.add_argument("--repo-root", default=".", help="Repository root for resolving required input paths.")
    verify_parser.set_defaults(func=lambda args: verify_cli(
        args.model, args.obligation, args.output_dir, repo_root=args.repo_root
    ))
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
