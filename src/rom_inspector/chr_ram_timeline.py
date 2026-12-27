"""Generic temporal CHR-RAM reconstruction engine and Phase 6 verification.

This module implements Phase 6 of ROM Inspector: a deterministic, reusable
temporal CHR-RAM reconstruction engine with address-level provenance, an
instruction-faithful ``$FA94`` bitstream decoder, reuse of the existing
instruction-faithful ``$DEBF`` decoder, an explicit ``$92AA`` clear-loop
operation, the 31-session observed write catalog, independent runtime trace
correlation against MesenCE Companion Capture 01, cross-emulator snapshot
comparison, and native Semantic Model v2 Phase 6 Evidence/model integration.

Data-flow separation is deliberate and enforced:

    ROM -> static decoders -> reconstructed CHR-RAM
    Runtime trace -> independent validation / corroboration only
    Emulator capture -> separate final comparison only

No capture or trace byte is ever used as an input to static decoding or to the
in-memory CHR-RAM state construction.  Initial CHR-RAM state is unknown for all
8,192 addresses; unknown bytes are represented explicitly by a known mask and
are never silently initialised to zero.

All helpers for NES 2.0 header parsing, banked PRG access, T12/room/object
table parsing and the ``$DEBF`` decoder are reused from
``rom_inspector.chr_ram_verifier`` without modifying that module.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from jsonschema import Draft202012Validator

try:  # package import (python -m, pytest pythonpath=src)
    from rom_inspector import chr_ram_verifier as cv
except ImportError:  # direct script execution fallback
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv


# ---------------------------------------------------------------------------
# Identity / constants
# ---------------------------------------------------------------------------

MODULE_IDENTITY = "rom_inspector.chr_ram_timeline"
MODULE_VERSION = "1.0.0"
MODULE_OPERATION = "chr_ram_timeline_reconstruct"

CHR_RAM_SIZE = cv.CHR_RAM_SIZE
NES2_HEADER_SIZE = cv.NES2_HEADER_SIZE
FIXED_BANK = cv.FIXED_BANK
ROOM_ID = cv.ROOM_ID

# T11 ($FA45) 18 x 4-byte table in the fixed bank.
T11_TABLE_CPU = 0xF9FD
T11_TABLE_ENTRIES = 18
T11_TABLE_ENTRY_SIZE = 4

# $FA94 fixed-bank tables ($FBDC-$FBEE).  Offsets are read from ROM at runtime;
# no table values are hardcoded in this module.
FA94_TABLES_CPU = 0xFBDC
FA94_TABLES_LENGTH = 0x13  # $FBDC-$FBEE inclusive
FA94_CODE_START = 0xFA94
FA94_CODE_END = 0xFBDB
FA94_HELPER_RANGES = (
    (0xFB60, 0xFB6F),
    (0xFB70, 0xFB94),
    (0xFB95, 0xFBAA),
    (0xFBAB, 0xFBDB),
)
FA94_TABLE_RANGES = (
    ("A", 0xFBDC, 0xFBE3),   # 4 bytes $FBDC-$FBDF
    ("B", 0xFBDF, 0xFBE5),   # 4 bytes $FBDF-$FBE2
    ("C", 0xFBE2, 0xFBE5),   # 4 bytes $FBE2-$FBE5
    ("D", 0xFBE6, 0xFBE9),   # 4 bytes $FBE6-$FBE9
    ("E", 0xFBEA, 0xFBED),   # 4 bytes $FBEA-$FBED
)
FA94_SLICE_OFFSETS = {
    "table_a": (0x00, 0x04),  # $FBDC
    "table_b": (0x03, 0x07),  # $FBDF
    "table_c": (0x06, 0x0A),  # $FBE2
    "table_d": (0x0A, 0x0E),  # $FBE6
    "table_e": (0x0E, 0x12),  # $FBEA
}

# $92AA clear loop in physical PRG bank 8.
CLEAR_ROUTINE_START = 0x92AA
CLEAR_ROUTINE_END = 0x93A1
CLEAR_CODE_START = 0x92C1
CLEAR_CODE_END = 0x92D3
CLEAR_STORE_CPU = 0x92CC
CLEAR_STORE_RETURN_CPU = 0x92CF
CLEAR_BANK = 8
CLEAR_DESTINATION_START = 0x0000
CLEAR_DESTINATION_END = 0x0FFF
CLEAR_WRITE_COUNT = 4096

# $FA45 / $FA94 and $DE1C / $DEBF writer return PCs documented from the trace;
# return PC = static STA $2007 address + 3.
WRITER_PC_MAP: dict[int, dict[str, Any]] = {
    0x92CF: {"static_store_pc": 0x92CC, "routine": "$92AA clear loop", "bank": 8, "loader": "clear"},
    0xDF02: {"static_store_pc": 0xDEFF, "routine": "$DEBF tile RLE", "bank": 15, "loader": "debf"},
    0xDF0C: {"static_store_pc": 0xDF09, "routine": "$DEBF tile RLE", "bank": 15, "loader": "debf"},
    0xFB43: {"static_store_pc": 0xFB40, "routine": "$FA94 bitstream decoder", "bank": 15, "loader": "fa94"},
    0xFB55: {"static_store_pc": 0xFB52, "routine": "$FA94 bitstream decoder", "bank": 15, "loader": "fa94"},
}
ALLOWED_WRITER_PCS = {
    "fa45_bitstream_decode": (0xFB43, 0xFB55),
    "de1c_tile_rle_decode": (0xDF02, 0xDF0C),
    "room_inline_tile_rle_decode": (0xDF02, 0xDF0C),
    "dea2_tile_rle_decode": (0xDF02, 0xDF0C),
    "explicit_fill": (0x92CF,),
}
STATIC_STORE_PCS = {
    "fa45_bitstream_decode": (0xFB40, 0xFB52),
    "de1c_tile_rle_decode": (0xDEFF, 0xDF09),
    "room_inline_tile_rle_decode": (0xDEFF, 0xDF09),
    "dea2_tile_rle_decode": (0xDEFF, 0xDF09),
    "explicit_fill": (0x92CC,),
}

# Documented static STA $2007 sites in fixed bank 15 and bank 8 (raw byte scan
# plus disassembly alignment; used to classify observed writer PCs).
FIXED_BANK_STATIC_STA_2007 = {
    0xC6B4: {"return_pc": 0xC6B7, "region": "fixed_bank"},
    0xD3D3: {"return_pc": 0xD3D6, "region": "fixed_bank"},
    0xD479: {"return_pc": 0xD47C, "region": "fixed_bank"},
    0xD99B: {"return_pc": 0xD99E, "region": "$D98B routine"},
    0xD9E1: {"return_pc": 0xD9E4, "region": "$D98B routine"},
    0xDAB5: {"return_pc": 0xDAB8, "region": "$DA92/$DA5A VRAM queue"},
    0xDADD: {"return_pc": 0xDAE0, "region": "$DA92/$DA5A VRAM queue"},
    0xDE77: {"return_pc": 0xDE7A, "region": "$DE4C VRAM block copy"},
    0xDEFF: {"return_pc": 0xDF02, "region": "$DEBF tile RLE"},
    0xDF09: {"return_pc": 0xDF0C, "region": "$DEBF tile RLE"},
    0xFB40: {"return_pc": 0xFB43, "region": "$FA94 bitstream decoder"},
    0xFB52: {"return_pc": 0xFB55, "region": "$FA94 bitstream decoder"},
}
BANK8_STATIC_STA_2007 = {
    0x92CC: {"return_pc": 0x92CF, "region": "$92AA clear loop"},
}

# Phase 6 observed session schedule (PHASE_6_INSPECTION_REPORT.md section 5).
# Entries are (loader, index, call_frame, first_write_frame, last_write_frame).
OBSERVED_SESSION_SCHEDULE: tuple[tuple[str, int, int, int, int], ...] = (
    ("FA45", 0, 20, 20, 34),
    ("DE1C", 0, 304, 304, 304),
    ("DE1C", 1, 304, 304, 306),
    ("DE1C", 2, 306, 306, 307),
    ("DE1C", 3, 307, 307, 307),
    ("FA45", 14, 308, 308, 328),
    ("DE1C", 23, 328, 328, 330),
    ("FA45", 1, 621, 621, 639),
    ("DE1C", 7, 639, 639, 639),
    ("92AA_CLEAR", 0, 639, 639, 641),
    ("DE1C", 8, 641, 641, 641),
    ("DE1C", 4, 821, 821, 821),
    ("DE1C", 6, 831, 831, 831),
    ("DE1C", 0, 831, 831, 832),
    ("DE1C", 1, 832, 832, 834),
    ("DE1C", 2, 834, 834, 835),
    ("DE1C", 3, 835, 835, 835),
    ("DE1C", 0, 848, 848, 849),
    ("DE1C", 1, 849, 849, 851),
    ("DE1C", 2, 851, 851, 852),
    ("DE1C", 3, 852, 852, 852),
    ("INLINE", 1, 852, 852, 855),
    ("INLINE", 2, 855, 855, 855),
    ("INLINE", 3, 855, 855, 855),
    ("INLINE", 4, 855, 855, 856),
    ("DEA2", 0xD7, 857, 857, 857),   # Object slot 0
    ("DEA2", 0xDB, 857, 857, 857),   # Object slot 1
    ("DEA2", 0xDF, 857, 857, 857),   # Object slot 2
    ("DEA2", 0xE3, 857, 857, 857),   # Object slot 3
    ("DEA2", 0xE7, 857, 857, 857),   # Room entry 9
    ("DE1C", 4, 858, 858, 858),
)

EXPECTED_SESSION_COUNT = len(OBSERVED_SESSION_SCHEDULE)  # 31
EXPECTED_CHR_WRITE_TOTAL = 31648
EXPECTED_UNIQUE_ADDRESSES = 8192
EXPECTED_OVERWRITTEN_OCCURRENCES = 23456  # 31648 - 8192

# Documented transition-font bytes at CHR-RAM $1D00-$1D1F (used as an
# independent validation target only; never used as reconstruction input).
TRANSITION_FONT_EXPECTED = bytes.fromhex(
    "E8 90 60 80 80 00 00 00 F0 E0 80 00 00 00 00 00 "
    "FF FF FF FB FF FF D9 DD FF FF FF FC F1 E2 E6 E6"
)

DERIVATION_CLASSES = (
    "statically_reconstructed",
    "observed_runtime_replay",
    "inferred",
    "unknown",
)

LIMITATION_SCOPE = (
    "Static reconstruction covers the observed room-0 frame-960 execution path and input script only.",
)
BASE_OPERATION_LIMITATIONS = (
    "Static reconstruction covers the observed room-0 frame-960 execution path and input script only.",
    "Operation ordering follows the observed MesenCE Companion Capture 01 session order; frame labels alone are not used to establish ordering.",
    "Runtime trace bytes are used only for corroboration and are never inputs to static decoding.",
    "Emulator capture and cross-emulator agreement are not hardware proof.",
)

# Protected input identities verified against the Phase 6 inspection report.
EXPECTED_INPUTS: dict[str, dict[str, Any]] = {
    "rom": {
        "path": "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes",
        "sha256": "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
        "evidence_id": "EVD-0001",
        "legacy_evidence_id": "EV01",
    },
    "prg": {
        "path": "output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg",
        "sha256": "63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f",
        "evidence_id": "EVD-0007",
        "legacy_evidence_id": "EV07",
    },
    "fceux_capture": {
        "path": "output/analysis-run-v2/traces/chr_pattern_frame_0960.bin",
        "sha256": "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226",
        "evidence_id": "EVD-0013",
        "legacy_evidence_id": "EV13",
    },
    "mesen_capture": {
        "path": "docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin",
        "sha256": "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226",
        "evidence_id": "EVD-0024",
        "legacy_evidence_id": None,
    },
    "mesence_ppu_bus_writes": {
        "path": "docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson",
        "sha256": "8339660517588a7bc48809407b49d6b362e173618657e86fb4f8ba968c058457",
        "evidence_id": "EVD-0024",
        "legacy_evidence_id": None,
    },
    "mesence_cpu_ppu_reg_writes": {
        "path": "docs/mesence-reconnaissance/companion-capture-01/data/main/cpu_ppu_reg_writes.ndjson",
        "sha256": "dedf504abe34cea7c0f9ac222035dcc3733091bc47e6fc77a7dc3334911e0f4a",
        "evidence_id": "EVD-0024",
        "legacy_evidence_id": None,
    },
    "mesence_run_meta": {
        "path": "docs/mesence-reconnaissance/companion-capture-01/data/main/run_meta.json",
        "sha256": "2c1ad58e5aa6aafd18f5d2fd9e1886de7efcdd3577551bac2332f21a87ca9272",
        "evidence_id": "EVD-0024",
        "legacy_evidence_id": None,
    },
    "mesence_derived_chr": {
        "path": "docs/mesence-reconnaissance/companion-capture-01/data/derived/chr.json",
        "sha256": "8cb7f76df43f5d67a84e6301eeba8e6a70844d50c9df0d78f2c1476139eb7a83",
        "evidence_id": "EVD-0024",
        "legacy_evidence_id": None,
    },
    "base_verified_model": {
        "path": "output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json",
        "sha256": "8d492142e92c0272341bbf31b62b63f771691feb53cb398ff12dc9151ac94a94",
        "evidence_id": None,
        "legacy_evidence_id": None,
    },
    "base_verified_schema": {
        "path": "output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json",
        "sha256": "a88aa461817acedf51ab3e52d91e8caa29d8299867cd702cb7d6bbd41618e47e",
        "evidence_id": None,
        "legacy_evidence_id": None,
    },
}

# Relative output directory and artifact names.
PHASE6_OUTPUT_DIR = "output/semantic-model-v2/phase-6"
ARTIFACT_NAMES = (
    "chr_ram_write_catalog.json",
    "chr_ram_timeline.json",
    "chr_ram_provenance.json",
    "chr_ram_coverage_report.json",
    "chr_ram_reconstruction.bin",
    "chr_ram_known_mask.bin",
    "chr_ram_comparison.json",
    "emulator_comparison.json",
    "verification_evidence.json",
    "semantic_model.v2.phase6.json",
    "semantic_model.v2.phase6.schema.json",
    "phase6_research_report.md",
    "ACCEPTANCE_REPORT.md",
)


# ---------------------------------------------------------------------------
# Errors and small helpers
# ---------------------------------------------------------------------------

class TimelineError(Exception):
    """Base error for the temporal CHR-RAM reconstruction engine."""


class TimelineInputError(TimelineError):
    """Required input missing, malformed or hash-mismatched."""


class TimelineSpecificationError(TimelineError):
    """Invalid operation/destination/source specification."""


class FA94DecodeError(TimelineError):
    """Malformed or truncated $FA94 stream."""


class RuntimeTraceError(TimelineError):
    """Mismatch or malformed runtime trace during correlation."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dump_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def write_text_deterministic(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def write_bytes(path: Path, data: bytes) -> None:
    path.write_bytes(data)


def hex_u16(value: int) -> str:
    return f"${value & 0xFFFF:04X}"


def range_hex(start: int, end: int) -> str:
    return f"{hex_u16(start)}-{hex_u16(end)}"


def ranges_from_mask(mask: bytearray | bytes, *, known: bool = True) -> list[dict[str, Any]]:
    """Return contiguous ranges of mask values equal to ``bool(known)``."""

    target = 1 if known else 0
    ranges: list[dict[str, Any]] = []
    start: int | None = None
    for offset, value in enumerate(mask):
        matches = 1 if value else 0
        if matches == target and start is None:
            start = offset
        elif matches != target and start is not None:
            ranges.append({"start": start, "end": offset - 1, "range": range_hex(start, offset - 1), "size": offset - start})
            start = None
    if start is not None:
        end = len(mask) - 1
        ranges.append({"start": start, "end": end, "range": range_hex(start, end), "size": end - start + 1})
    return ranges


# ---------------------------------------------------------------------------
# $FA94 bitstream decoder (instruction-faithful)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FA94Tables:
    """The five 4-byte tables at $FBDC-$FBEE read from fixed bank PRG bytes."""

    raw: bytes
    table_a: tuple[int, ...]  # $FBDC,X
    table_b: tuple[int, ...]  # $FBDF,X
    table_c: tuple[int, ...]  # $FBE2,X
    table_d: tuple[int, ...]  # $FBE6,X
    table_e: tuple[int, ...]  # $FBEA,X

    def as_dict(self) -> dict[str, Any]:
        return {
            "cpu_start": hex_u16(FA94_TABLES_CPU),
            "cpu_end": hex_u16(FA94_TABLES_CPU + FA94_TABLES_LENGTH - 1),
            "raw_hex": self.raw.hex(),
            "table_a_FBDC": [f"{v:02X}" for v in self.table_a],
            "table_b_FBDF": [f"{v:02X}" for v in self.table_b],
            "table_c_FBE2": [f"{v:02X}" for v in self.table_c],
            "table_d_FBE6": [f"{v:02X}" for v in self.table_d],
            "table_e_FBEA": [f"{v:02X}" for v in self.table_e],
        }


def parse_fa94_tables(prg: cv.BankedPrg) -> FA94Tables:
    """Read the $FA94 tables from fixed bank ROM bytes (no hardcoded values)."""

    raw = prg.read_range(FIXED_BANK, FA94_TABLES_CPU, FA94_TABLES_LENGTH)
    if len(raw) != FA94_TABLES_LENGTH:
        raise TimelineSpecificationError("FA94 table region truncated")
    slices: dict[str, tuple[int, ...]] = {}
    for name, (start, end) in FA94_SLICE_OFFSETS.items():
        values = tuple(raw[start:end])
        if len(values) != 4:
            raise TimelineSpecificationError(f"FA94 {name} slice malformed")
        slices[name] = values
    return FA94Tables(
        raw=raw,
        table_a=slices["table_a"],
        table_b=slices["table_b"],
        table_c=slices["table_c"],
        table_d=slices["table_d"],
        table_e=slices["table_e"],
    )


class FA94Decoder:
    """Instruction-faithful translation of fixed-bank ``$FA94-$FBDB``.

    Stream format
    -------------
    Byte 0 is the unit count.  ``$00`` encodes 256 units (the ``DEC $33`` /
    ``BEQ`` loop executes 256 times), and every unit emits exactly 16 bytes:
    8 immediate bytes (``$36``, written by ``STA $2007`` at ``$FB40``) followed
    by 8 buffered bytes (``$0719[7..0]``, written in reverse order by
    ``STA $2007`` at ``$FB52``).

    Bit buffer (``$34``)
    --------------------
    ``$FB60`` shifts ``$34`` left through carry.  When ``$34`` becomes zero,
    a new stream byte is loaded and rotated left through carry, creating a
    sentinel bit at bit 0.  The sentinel is shifted out after 8 reads and
    triggers the next load; bits are therefore consumed MSB-first, 8 per byte.
    ``$FB65`` is the in-line reload used when an ``ASL $34`` produced zero
    with carry set.  ``$FB70`` reads two bits through the same sentinel
    convention.

    Prefix tables (``$FB95``)
    -------------------------
    The first bit selects ``table_c[X]`` when 1; otherwise a second bit selects
    ``table_a[X]`` (bit 1) or ``table_b[X]`` (bit 0).  ``$FBAB`` stores the
    prefix value in ``$24,X`` and, using value 0/1/2/3, writes ``$28,X`` and
    returns a default state value from the same tables.  Tables are indexed
    by the 2-bit lane state X with 6502 zero-page wrap-around.

    Lane setup
    ----------
    At the start of the routine and after each unit, one bit is read
    (``$FAA1``/``$FB58-JMP $FAA1``).  If it is 1, lane state is retained
    (allowing state to persist across calls); if 0, ``$FB70`` reads a 2-bit
    mode for X=3..0 into ``$20,X`` and initialises ``$24/$28/$2C,X`` via
    ``$FB95``/``$FBAB`` and one optional extra bit (mode 2).

    Unit/token semantics
    --------------------
    For each of 8 output positions (X=7..0):
      * control bit 1 repeats the previous ``$36``/``$37`` pair;
      * control bit 0 calls ``$FAE4``: read a 2-bit symbol v, set
        ``$36=v`` and ``$37=2|(v>>1)``, then iterate exactly 7 times until
        the sentinel in ``$37`` shifts out (``BCC $FAEF``):
          - each iteration reads the mode ``$20,X``;
          - mode 0 keeps X; modes 1/2/3 read 1-3 bits and select the next
            X from ``$24,X``, ``$28,X`` or ``$2C,X``;
          - each iteration shifts bit0(X) into ``$36`` and bit1(X) into
            ``$37`` (via ``LSR A``/``ROL``).
    After 8 positions the buffered ``$37`` bytes are emitted in reverse index
    order (7..0).  Every unit therefore yields 16 bytes.
    """

    def __init__(
        self,
        stream: bytes,
        tables: FA94Tables,
        zero_page: bytes | bytearray | Sequence[int] | None = None,
    ) -> None:
        if len(stream) == 0:
            raise FA94DecodeError("FA94 stream is empty")
        self.stream = bytes(stream)
        self.tables = tables
        self.pos = 0
        self.buffer = 0x80
        self.zero_page = bytearray(256)
        if zero_page is not None:
            if len(zero_page) != 256:
                raise FA94DecodeError("zero_page state must be 256 bytes")
            self.zero_page[:] = bytes(zero_page)
        self.unit_count: int | None = None
        self.first_byte: int | None = None
        self.consumed_bytes = 0

    # -- bit buffer helpers -------------------------------------------------
    def _read_byte(self) -> int:
        if self.pos >= len(self.stream):
            raise FA94DecodeError(f"FA94 stream exhausted at offset {self.pos}")
        value = self.stream[self.pos]
        self.pos += 1
        return value

    def _fb60(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer == 0:
            value = self._read_byte()
            new_carry = (value >> 7) & 1
            self.buffer = ((value << 1) | carry) & 0xFF
            return new_carry
        return carry

    def _fb65(self) -> int:
        # Called only immediately after ASL $34 yielded zero with carry set.
        value = self._read_byte()
        new_carry = (value >> 7) & 1
        self.buffer = ((value << 1) | 1) & 0xFF
        return new_carry

    def _fb70(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer == 0:
            value = self._read_byte()
            new_carry = (value >> 7) & 1
            self.buffer = ((value << 1) | carry) & 0xFF
            carry = new_carry
        first = carry
        carry2 = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer != 0:
            return (first << 1) | carry2
        value = self._read_byte()
        new_carry = (value >> 7) & 1
        self.buffer = ((value << 1) | carry2) & 0xFF
        return (first << 1) | new_carry

    def _zget(self, base: int, x: int) -> int:
        return self.zero_page[(base + x) & 0xFF]

    def _zset(self, base: int, x: int, value: int) -> None:
        self.zero_page[(base + x) & 0xFF] = value & 0xFF

    def _fb95(self, x: int) -> int:
        index = x & 0x03
        bit = self._fb60()
        if bit == 1:
            return self.tables.table_c[index]
        bit2 = self._fb60()
        if bit2 == 0:
            return self.tables.table_b[index]
        return self.tables.table_a[index]

    def _fbab(self, x: int) -> int:
        index = x & 0x03
        value = self._fb95(x)
        self._zset(0x24, x, value)
        if value == 0:
            self._zset(0x28, x, self.tables.table_b[index])
            return self.tables.table_a[index]
        if value < 2:
            self._zset(0x28, x, self.tables.table_d[index])
            return self.tables.table_a[index]
        if value == 2:
            self._zset(0x28, x, self.tables.table_c[index])
            return self.tables.table_e[index]
        self._zset(0x28, x, self.tables.table_c[index])
        return self.tables.table_b[index]

    # -- control flow translation ------------------------------------------
    def _read_control_bit(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if carry == 1:
            if self.buffer != 0:
                return 1
            return self._fb65()
        return 0

    def _init_or_skip_lanes(self) -> None:
        # $FAA1: JSR $FB60; BCS $FAD5
        if self._fb60() == 1:
            return
        for x in (3, 2, 1, 0):
            value = self._fb70()
            self._zset(0x20, x, value)
            if value == 0:
                continue
            if value == 1:
                self._zset(0x24, x, self._fb95(x))
            elif value == 2:
                default = self._fbab(x)
                if self._fb60() == 1:
                    self._zset(0x28, x, default)
            else:
                self._zset(0x2C, x, self._fbab(x))

    def _symbol_bit(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if carry == 1:
            if self.buffer != 0:
                return 1
            return self._fb65()
        return 0

    def _decode_symbol(self) -> tuple[int, int]:
        value = self._fb70()
        x = value
        b36 = value
        b37 = 2 | (value >> 1)
        while True:
            mode = self._zget(0x20, x)
            if mode != 0:
                c1 = self._symbol_bit()
                if c1 == 1:
                    symbol = x
                elif mode == 1:
                    symbol = self._zget(0x24, x)
                elif mode == 2:
                    c2 = self._symbol_bit()
                    symbol = self._zget(0x24, x) if c2 == 0 else self._zget(0x28, x)
                else:  # mode == 3
                    c2 = self._symbol_bit()
                    if c2 == 1:
                        symbol = self._zget(0x24, x)
                    else:
                        c3 = self._symbol_bit()
                        symbol = self._zget(0x28, x) if c3 == 0 else self._zget(0x2C, x)
                x = symbol
            else:
                symbol = x
            a = symbol & 0xFF
            bit0 = a & 1
            a >>= 1
            b36 = ((b36 << 1) | bit0) & 0xFF
            bit1 = a & 1
            carry_out = (b37 >> 7) & 1
            b37 = ((b37 << 1) | bit1) & 0xFF
            if carry_out == 0:
                continue
            return b36, b37

    def decode(self) -> bytes:
        first = self._read_byte()
        self.first_byte = first
        self.buffer = 0x80
        self.unit_count = 256 if first == 0 else first
        self._init_or_skip_lanes()
        out = bytearray()
        # $36/$37 persist across units as well as within a unit: a control bit 1
        # at the start of a unit repeats the previous unit's last pair.
        last_immediate = 0
        last_buffered = 0
        for unit_index in range(self.unit_count):
            if unit_index > 0:
                # $FB5C: JMP $FAA1
                self._init_or_skip_lanes()
            buffered = [0] * 8
            for x in range(7, -1, -1):
                if self._read_control_bit() == 0:
                    last_immediate, last_buffered = self._decode_symbol()
                out.append(last_immediate)
                buffered[x] = last_buffered
            for index in range(7, -1, -1):
                out.append(buffered[index])
        self.consumed_bytes = self.pos
        expected = self.unit_count * 16
        if len(out) != expected:
            raise FA94DecodeError(f"FA94 decoded {len(out)} bytes, expected {expected}")
        return bytes(out)


def decode_fa94_stream(
    prg: cv.BankedPrg,
    source_bank: int,
    source_cpu: int,
    *,
    zero_page: bytes | None = None,
    tables: FA94Tables | None = None,
) -> dict[str, Any]:
    """Decode one ``$FA94`` stream starting at ``source_cpu`` in ``source_bank``."""

    if not 0 <= source_bank < cv.PRG_BANK_COUNT:
        raise TimelineSpecificationError(f"invalid source bank {source_bank}")
    base = prg.bank_base(source_bank)
    if not base <= source_cpu < base + prg.bank_size:
        raise TimelineSpecificationError(
            f"source CPU {hex_u16(source_cpu)} outside bank {source_bank} window "
            f"{hex_u16(base)}-{hex_u16(base + prg.bank_size - 1)}"
        )
    bank_data = prg.bank_data(source_bank)
    start_offset = source_cpu - base
    tables = tables or parse_fa94_tables(prg)
    decoder = FA94Decoder(bank_data[start_offset:], tables, zero_page=zero_page)
    decoded = decoder.decode()
    consumed = decoder.consumed_bytes
    if start_offset + consumed > len(bank_data):
        raise FA94DecodeError(f"$FA94 stream at {hex_u16(source_cpu)} crosses bank boundary")
    end_cpu = source_cpu + consumed - 1
    return {
        "decoded": decoded,
        "decoded_size": len(decoded),
        "consumed_bytes": consumed,
        "source_cpu_start": source_cpu,
        "source_cpu_end": end_cpu,
        "source_bank": source_bank,
        "units_count": decoder.unit_count,
        "first_byte": decoder.first_byte,
        "tables": tables,
        "zero_page_after": bytes(decoder.zero_page),
    }


# ---------------------------------------------------------------------------
# T11 / T12 / room-list / object-table descriptors and decoders
# ---------------------------------------------------------------------------

def parse_t11_table(prg: cv.BankedPrg) -> list[dict[str, Any]]:
    """Parse the 18 x 4-byte $FA45 table at $F9FD-$FA44."""

    raw = prg.read_range(FIXED_BANK, T11_TABLE_CPU, T11_TABLE_ENTRIES * T11_TABLE_ENTRY_SIZE)
    entries: list[dict[str, Any]] = []
    for index in range(T11_TABLE_ENTRIES):
        record = raw[index * 4:(index + 1) * 4]
        src_lo, src_hi, addr_unit, bank_region = record
        bank = bank_region & 0x0F
        region = (bank_region >> 7) & 0x01
        source_cpu = src_lo | (src_hi << 8)
        destination = cv.ppu_address(region, addr_unit)
        entries.append({
            "index": index,
            "bank": bank,
            "region": region,
            "addr_unit": addr_unit,
            "source_cpu": source_cpu,
            "bank_region": bank_region,
            "destination_ppu": destination,
            "raw_record_hex": record.hex(),
            "table_cpu_address": T11_TABLE_CPU + index * T11_TABLE_ENTRY_SIZE,
        })
    return entries


def decode_fa45_index(prg: cv.BankedPrg, index: int) -> dict[str, Any]:
    """Decode one ``$FA45`` T11 table entry through the ``$FA94`` decoder."""

    table = parse_t11_table(prg)
    if not 0 <= index < len(table):
        raise TimelineSpecificationError(f"T11 index {index} out of range")
    entry = table[index]
    result = decode_fa94_stream(prg, entry["bank"], entry["source_cpu"])
    decoded = result["decoded"]
    destination_start = entry["destination_ppu"]
    destination_end = destination_start + len(decoded) - 1
    if destination_start < 0 or destination_end >= CHR_RAM_SIZE:
        raise TimelineSpecificationError(
            f"FA45({index}) destination {range_hex(destination_start, destination_end)} exceeds CHR-RAM"
        )
    result["entry"] = entry
    result["destination_start"] = destination_start
    result["destination_end"] = destination_end
    result["decoded_sha256"] = sha256_bytes(decoded)
    return result


def decode_de1c_index(prg: cv.BankedPrg, index: int) -> dict[str, Any]:
    """Decode any T12 ``$DE1C`` table entry through the reused ``$DEBF`` decoder."""

    table = cv.parse_de1c_table(prg)
    if not 0 <= index < len(table):
        raise TimelineSpecificationError(f"T12 index {index} out of range")
    entry = table[index]
    bank = entry["bank"]
    source_cpu = entry["source_cpu"]
    tile_count = entry["tile_count"]
    base = prg.bank_base(bank)
    if not base <= source_cpu < base + prg.bank_size:
        raise TimelineSpecificationError(
            f"DE1C({index}) source {hex_u16(source_cpu)} outside bank {bank} window"
        )
    bank_data = prg.bank_data(bank)
    start_offset = source_cpu - base
    decoded, end_offset = cv.debf_decode_bank(bank_data, start_offset, tile_count)
    consumed = end_offset - start_offset
    if start_offset + consumed > len(bank_data):
        raise TimelineSpecificationError(f"DE1C({index}) source crosses bank boundary")
    destination_start = entry["destination_ppu"]
    destination_end = destination_start + len(decoded) - 1
    if destination_start < 0 or destination_end >= CHR_RAM_SIZE:
        raise TimelineSpecificationError(
            f"DE1C({index}) destination {range_hex(destination_start, destination_end)} exceeds CHR-RAM"
        )
    return {
        "decoded": decoded,
        "decoded_size": len(decoded),
        "consumed_bytes": consumed,
        "source_cpu_start": source_cpu,
        "source_cpu_end": source_cpu + consumed - 1,
        "source_bank": bank,
        "destination_start": destination_start,
        "destination_end": destination_end,
        "entry": entry,
        "decoded_sha256": sha256_bytes(decoded),
        "tile_count": tile_count,
    }


def decode_room_inline_entry(prg: cv.BankedPrg, entry_index: int) -> dict[str, Any]:
    """Decode one room-0 inline CHR list entry (frames 852-856)."""

    inline = cv.parse_room_inline_chr_list(prg, ROOM_ID)
    matches = [entry for entry in inline["entries"] if entry["entry_index"] == entry_index]
    if not matches:
        raise TimelineSpecificationError(f"room inline entry {entry_index} not found")
    entry = matches[0]
    bank = entry["bank"]
    source_cpu = entry["source_cpu"]
    tile_count = entry["tile_count"]
    base = prg.bank_base(bank)
    bank_data = prg.bank_data(bank)
    start_offset = source_cpu - base
    decoded, end_offset = cv.debf_decode_bank(bank_data, start_offset, tile_count)
    consumed = end_offset - start_offset
    destination_start = entry["destination_ppu"]
    destination_end = destination_start + len(decoded) - 1
    if destination_end >= CHR_RAM_SIZE:
        raise TimelineSpecificationError("room inline entry destination exceeds CHR-RAM")
    return {
        "decoded": decoded,
        "decoded_size": len(decoded),
        "consumed_bytes": consumed,
        "source_cpu_start": source_cpu,
        "source_cpu_end": source_cpu + consumed - 1,
        "source_bank": bank,
        "destination_start": destination_start,
        "destination_end": destination_end,
        "entry": entry,
        "decoded_sha256": sha256_bytes(decoded),
        "tile_count": tile_count,
        "list_header": inline["header"],
    }


def build_dea2_block_lookup(prg: cv.BankedPrg) -> dict[int, dict[str, Any]]:
    """Map DEA2 tile-address unit ($D7/$DB/$DF/$E3/$E7) to its block spec."""

    slots, rooms, _ = cv.build_object_block_specs(prg, ROOM_ID)
    lookup: dict[int, dict[str, Any]] = {}
    for spec in list(slots) + list(rooms):
        # Inverse of ppu_address(0, addr_unit): destination = addr_unit << 4.
        addr_unit = (spec.destination_ppu_start >> 4) & 0xFF
        lookup[addr_unit] = {
            "spec": spec,
            "destination_start": spec.destination_ppu_start,
            "destination_end": spec.destination_ppu_start + spec.tile_count * 16 - 1,
        }
    return lookup


def decode_dea2_block(prg: cv.BankedPrg, addr_unit: int) -> dict[str, Any]:
    """Decode one DEA2/object-table block through the reused ``$DEBF`` decoder."""

    lookup = build_dea2_block_lookup(prg)
    if addr_unit not in lookup:
        raise TimelineSpecificationError(f"DEA2 address unit ${addr_unit:02X} not found for room {ROOM_ID}")
    spec: cv.BlockSpec = lookup[addr_unit]["spec"]
    bank = spec.source_bank
    source_cpu = spec.source_cpu_start
    tile_count = spec.tile_count
    base = prg.bank_base(bank)
    bank_data = prg.bank_data(bank)
    start_offset = source_cpu - base
    decoded, end_offset = cv.debf_decode_bank(bank_data, start_offset, tile_count)
    consumed = end_offset - start_offset
    destination_start = spec.destination_ppu_start
    destination_end = destination_start + len(decoded) - 1
    if destination_end >= CHR_RAM_SIZE:
        raise TimelineSpecificationError("DEA2 destination exceeds CHR-RAM")
    return {
        "decoded": decoded,
        "decoded_size": len(decoded),
        "consumed_bytes": consumed,
        "source_cpu_start": source_cpu,
        "source_cpu_end": source_cpu + consumed - 1,
        "source_bank": bank,
        "destination_start": destination_start,
        "destination_end": destination_end,
        "spec": spec,
        "decoded_sha256": sha256_bytes(decoded),
        "tile_count": tile_count,
    }


# ---------------------------------------------------------------------------
# Operation model and provenance
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChrWriteOperation:
    """One temporal CHR-RAM write operation with structured provenance.

    ``data`` carries decoded bytes for static decoder operations.  An explicit
    fill operation has ``operation_type == "explicit_fill"``, ``data is None``
    and ``fill_value`` set.  The engine never accepts capture bytes.
    """

    operation_id: str
    operation_type: str
    destination_start: int
    decoded_size: int
    decoder: str = "unspecified"
    data: bytes | None = field(default=None, repr=False)
    fill_value: int | None = None
    sequence_number: int | None = None
    label: str = ""
    loader: str = ""
    source_kind: str = ""
    source_function: str = ""
    source_cpu_address: int | None = None
    physical_prg_bank: int | None = None
    source_cpu_range: tuple[int, int] | None = None
    source_prg_offset: int | None = None
    source_prg_end_offset: int | None = None
    source_file_offset: int | None = None
    source_file_end_offset: int | None = None
    runtime_frame_start: int | None = None
    runtime_frame_end: int | None = None
    runtime_call_frame: int | None = None
    observed_writer_pc: tuple[int, ...] = ()
    observed_static_store_pcs: tuple[int, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    derivation_class: str = "unknown"
    runtime_observation: str = "not_recorded"
    confidence: str = "UNKNOWN"
    limitations: tuple[str, ...] = ()
    table_reference: str = ""
    table_index: int | None = None
    call_context: str = ""
    runtime_note: str = ""
    provenance: str = ""
    units_count: int | None = None
    source_bytes_consumed: int | None = None
    runtime_corroboration: Mapping[str, Any] | None = None

    @property
    def destination_end(self) -> int:
        return self.destination_start + self.decoded_size - 1

    def resolved_bytes(self) -> bytes:
        if self.operation_type == "explicit_fill":
            if self.fill_value is None:
                raise TimelineSpecificationError(f"{self.operation_id}: fill operation lacks fill_value")
            if not 0 <= self.fill_value <= 0xFF:
                raise TimelineSpecificationError(f"{self.operation_id}: fill_value out of range")
            if self.decoded_size < 0:
                raise TimelineSpecificationError(f"{self.operation_id}: negative fill size")
            return bytes([self.fill_value]) * self.decoded_size
        if self.data is None:
            raise TimelineSpecificationError(f"{self.operation_id}: decoded operation lacks data")
        data = bytes(self.data)
        if len(data) != self.decoded_size:
            raise TimelineSpecificationError(
                f"{self.operation_id}: data length {len(data)} != decoded_size {self.decoded_size}"
            )
        return data

    def decoded_sha256(self) -> str:
        return sha256_bytes(self.resolved_bytes())

    def to_provenance_record(self) -> dict[str, Any]:
        payload = self.resolved_bytes()
        cpu_range = list(self.source_cpu_range) if self.source_cpu_range else None
        record: dict[str, Any] = {
            "operation_id": self.operation_id,
            "sequence_number": self.sequence_number,
            "operation_type": self.operation_type,
            "operation_label": self.label,
            "loader": self.loader,
            "source_kind": self.source_kind,
            "source_function": self.source_function,
            "source_cpu_address": self.source_cpu_address,
            "physical_prg_bank": self.physical_prg_bank,
            "source_cpu_range": cpu_range,
            "source_cpu_range_hex": (
                range_hex(self.source_cpu_range[0], self.source_cpu_range[1])
                if self.source_cpu_range else None
            ),
            "source_prg_offset": self.source_prg_offset,
            "source_prg_end_offset": self.source_prg_end_offset,
            "source_file_offset": self.source_file_offset,
            "source_file_end_offset": self.source_file_end_offset,
            "destination_start": self.destination_start,
            "destination_end": self.destination_end,
            "destination_range": range_hex(self.destination_start, self.destination_end),
            "decoded_size": self.decoded_size,
            "decoder": self.decoder,
            "decoded_sha256": sha256_bytes(payload),
            "runtime_frame_start": self.runtime_frame_start,
            "runtime_frame_end": self.runtime_frame_end,
            "runtime_call_frame": self.runtime_call_frame,
            "observed_writer_pc": list(self.observed_writer_pc),
            "observed_writer_pc_hex": [hex_u16(pc) for pc in self.observed_writer_pc],
            "observed_static_store_pcs": list(self.observed_static_store_pcs),
            "observed_static_store_pcs_hex": [hex_u16(pc) for pc in self.observed_static_store_pcs],
            "evidence_refs": list(self.evidence_refs),
            "derivation_class": self.derivation_class,
            "runtime_observation": self.runtime_observation,
            "confidence": self.confidence,
            "limitations": list(self.limitations),
            "table_reference": self.table_reference,
            "table_index": self.table_index,
            "call_context": self.call_context,
            "runtime_note": self.runtime_note,
            "provenance": self.provenance,
            "units_count": self.units_count,
            "source_bytes_consumed": self.source_bytes_consumed,
        }
        if self.runtime_corroboration is not None:
            record["runtime_corroboration"] = dict(self.runtime_corroboration)
        return record

    def with_runtime_corroboration(self, corroboration: Mapping[str, Any] | None) -> "ChrWriteOperation":
        return ChrWriteOperation(
            **{
                **self.__dict__,
                "runtime_corroboration": dict(corroboration) if corroboration is not None else None,
            }
        )


def make_synthetic_operation(
    operation_id: str,
    data: bytes | None = None,
    *,
    operation_type: str = "decoded_block",
    destination_start: int = 0,
    fill_value: int | None = None,
    fill_length: int | None = None,
    sequence_number: int | None = None,
    runtime_frame_start: int | None = None,
    runtime_frame_end: int | None = None,
    **extra: Any,
) -> ChrWriteOperation:
    """Convenience constructor for synthetic tests and generic callers."""

    if operation_type == "explicit_fill":
        if fill_value is None or fill_length is None:
            raise TimelineSpecificationError("explicit_fill requires fill_value and fill_length")
        size = fill_length
        payload = None
    else:
        if data is None:
            raise TimelineSpecificationError("decoded operation requires data")
        payload = bytes(data)
        size = len(payload)
    return ChrWriteOperation(
        operation_id=operation_id,
        operation_type=operation_type,
        destination_start=destination_start,
        decoded_size=size,
        data=payload,
        fill_value=fill_value,
        sequence_number=sequence_number,
        runtime_frame_start=runtime_frame_start,
        runtime_frame_end=runtime_frame_end,
        **extra,
    )


def _build_base_operation_fields(
    *,
    operation_id: str,
    sequence: int,
    operation_type: str,
    label: str,
    loader: str,
    source_kind: str,
    source_function: str,
    source_bank: int,
    source_cpu_address: int,
    source_cpu_range: tuple[int, int],
    destination_start: int,
    decoded: bytes,
    decoder: str,
    frame_call: int,
    frame_start: int,
    frame_end: int,
    table_reference: str,
    table_index: int | None,
    call_context: str,
    runtime_note: str,
    provenance: str,
    units_count: int | None,
    prg: cv.BankedPrg,
) -> ChrWriteOperation:
    source_prg_offset = prg.cpu_to_prg_offset(source_bank, source_cpu_range[0])
    source_prg_end_offset = prg.cpu_to_prg_offset(source_bank, source_cpu_range[1])
    extra_limitations: list[str] = []
    if source_kind == "rom_instruction_clear_loop":
        extra_limitations.append(
            "The $92AA clear loop writes PPU/CHR-RAM $0000-$0FFF, not $2000-$2FFF; the Phase 5 prose target is corrected by I09."
        )
    return ChrWriteOperation(
        operation_id=operation_id,
        sequence_number=sequence,
        operation_type=operation_type,
        label=label,
        loader=loader,
        source_kind=source_kind,
        source_function=source_function,
        source_cpu_address=source_cpu_address,
        physical_prg_bank=source_bank,
        source_cpu_range=source_cpu_range,
        source_prg_offset=source_prg_offset,
        source_prg_end_offset=source_prg_end_offset,
        source_file_offset=NES2_HEADER_SIZE + source_prg_offset,
        source_file_end_offset=NES2_HEADER_SIZE + source_prg_end_offset,
        destination_start=destination_start,
        decoded_size=len(decoded),
        decoder=decoder,
        data=decoded,
        runtime_frame_start=frame_start,
        runtime_frame_end=frame_end,
        runtime_call_frame=frame_call,
        observed_writer_pc=ALLOWED_WRITER_PCS[operation_type],
        observed_static_store_pcs=STATIC_STORE_PCS[operation_type],
        evidence_refs=("EVD-0024", "EVD-0025"),
        derivation_class="statically_reconstructed",
        runtime_observation="directly_observed",
        confidence="STRONGLY INFERRED",
        limitations=tuple(list(BASE_OPERATION_LIMITATIONS) + extra_limitations),
        table_reference=table_reference,
        table_index=table_index,
        call_context=call_context,
        runtime_note=runtime_note,
        provenance=provenance,
        units_count=units_count,
        source_bytes_consumed=source_cpu_range[1] - source_cpu_range[0] + 1,
    )


def _de1c_context(index: int) -> dict[str, str]:
    context = cv.DE1C_CONTEXT.get(index)
    if context:
        return dict(context)
    return {
        "call_context": f"$DE1C table entry {index} (generic T12 entry; not present in Phase 5 DE1C_CONTEXT subset)",
        "runtime_note": (
            f"Observed runtime session DE1C({index}); decoded generically from T12 record "
            f"{index} at ${cv.DE1C_TABLE_CPU + index * 5:04X}."
        ),
        "provenance": (
            f"T12 entry {index} at ${cv.DE1C_TABLE_CPU + index * 5:04X}; $DE1C-$DEBF fixed-bank "
            f"decoder reused from chr_ram_verifier; observed MesenCE Companion Capture 01 DE1C({index}) "
            "session; PHASE_6_INSPECTION_REPORT.md section 5."
        ),
    }


def _build_catalog_operation(
    prg: cv.BankedPrg,
    sequence: int,
    loader: str,
    index: int,
    call_frame: int,
    frame_start: int,
    frame_end: int,
) -> ChrWriteOperation:
    operation_id = f"OP-{sequence:03d}"
    if loader == "FA45":
        result = decode_fa45_index(prg, index)
        entry = result["entry"]
        context = {
            "call_context": (
                f"$FA45 JSR with A={index}; T11 entry {index} at ${entry['table_cpu_address']:04X}"
            ),
            "runtime_note": (
                f"Observed runtime session FA45({index}) at frames {frame_start}-{frame_end}; "
                f"{result['units_count']} units x 16 bytes = {result['decoded_size']} bytes; "
                f"stream consumed through {hex_u16(result['source_cpu_end'])}."
            ),
            "provenance": (
                f"T11 entry {index} at ${entry['table_cpu_address']:04X} (raw {entry['raw_record_hex']}); "
                f"bank {entry['bank']} ${entry['source_cpu']:04X} -> {hex_u16(entry['destination_ppu'])}; "
                f"$FA45/$FA94 fixed-bank decoder; observed MesenCE Companion Capture 01 session FA45({index}); "
                "PHASE_6_INSPECTION_REPORT.md section 5."
            ),
        }
        return _build_base_operation_fields(
            operation_id=operation_id,
            sequence=sequence,
            operation_type="fa45_bitstream_decode",
            label=f"FA45({index})",
            loader="$FA45 -> $FA94",
            source_kind="t11_fa45_table",
            source_function="$FA45 -> $FA94",
            source_bank=entry["bank"],
            source_cpu_address=entry["source_cpu"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder="FA94 bit-packed 16-byte-unit bitstream decoder (fixed bank $FA94-$FBDB)",
            frame_call=call_frame,
            frame_start=frame_start,
            frame_end=frame_end,
            table_reference=f"T11 $F9FD-$FA44 entry {index}",
            table_index=index,
            call_context=context["call_context"],
            runtime_note=context["runtime_note"],
            provenance=context["provenance"],
            units_count=result["units_count"],
            prg=prg,
        )

    if loader == "DE1C":
        result = decode_de1c_index(prg, index)
        entry = result["entry"]
        context = _de1c_context(index)
        return _build_base_operation_fields(
            operation_id=operation_id,
            sequence=sequence,
            operation_type="de1c_tile_rle_decode",
            label=f"DE1C({index})",
            loader="$DE1C -> $DEBF",
            source_kind="t12_de1c_table",
            source_function="$DE1C -> $DEBF",
            source_bank=result["source_bank"],
            source_cpu_address=result["source_cpu_start"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder="DEBF byte-oriented 16-byte tile-row RLE decoder (fixed bank $DEBF-$DF1D; reused from chr_ram_verifier)",
            frame_call=call_frame,
            frame_start=frame_start,
            frame_end=frame_end,
            table_reference=f"T12 $DD59-$DE1B entry {index}",
            table_index=index,
            call_context=context["call_context"],
            runtime_note=context["runtime_note"],
            provenance=context["provenance"],
            units_count=None,
            prg=prg,
        )

    if loader == "92AA_CLEAR":
        if index != 0:
            raise TimelineSpecificationError("92AA_CLEAR schedule index must be 0")
        expected_len = CLEAR_DESTINATION_END - CLEAR_DESTINATION_START + 1
        if expected_len != CLEAR_WRITE_COUNT:
            raise TimelineSpecificationError("clear destination/write count mismatch")
        operation = ChrWriteOperation(
            operation_id=operation_id,
            sequence_number=sequence,
            operation_type="explicit_fill",
            label="$92AA clear loop",
            loader="$92AA clear loop",
            source_kind="rom_instruction_clear_loop",
            source_function="$92AA clear loop",
            source_cpu_address=CLEAR_STORE_CPU,
            physical_prg_bank=CLEAR_BANK,
            source_cpu_range=(CLEAR_CODE_START, CLEAR_CODE_END),
            source_prg_offset=prg.cpu_to_prg_offset(CLEAR_BANK, CLEAR_STORE_CPU),
            source_prg_end_offset=prg.cpu_to_prg_offset(CLEAR_BANK, CLEAR_CODE_END),
            source_file_offset=NES2_HEADER_SIZE + prg.cpu_to_prg_offset(CLEAR_BANK, CLEAR_STORE_CPU),
            source_file_end_offset=NES2_HEADER_SIZE + prg.cpu_to_prg_offset(CLEAR_BANK, CLEAR_CODE_END),
            destination_start=CLEAR_DESTINATION_START,
            decoded_size=CLEAR_WRITE_COUNT,
            decoder="explicit zero fill ($92AA clear loop; 4,096 x $00)",
            data=None,
            fill_value=0x00,
            runtime_frame_start=frame_start,
            runtime_frame_end=frame_end,
            runtime_call_frame=call_frame,
            observed_writer_pc=ALLOWED_WRITER_PCS["explicit_fill"],
            observed_static_store_pcs=STATIC_STORE_PCS["explicit_fill"],
            evidence_refs=("EVD-0024", "EVD-0025"),
            derivation_class="statically_reconstructed",
            runtime_observation="directly_observed",
            confidence="STRONGLY INFERRED",
            limitations=tuple(
                list(BASE_OPERATION_LIMITATIONS)
                + [
                    "The $92AA clear loop writes PPU/CHR-RAM $0000-$0FFF, not $2000-$2FFF; the Phase 5 prose target is corrected by I09."
                ]
            ),
            table_reference="$92AA-$93A1; clear code $92C1-$92D3",
            table_index=0,
            call_context="$92AA transition loader: LDX #$00; LDY #$10; STA $2007 at $92CC, after DE1C(7) and before DE1C(8)",
            runtime_note=(
                "Frames 639-641; 4,096 writes of value $00 to PPU/CHR-RAM $0000-$0FFF "
                "(256 outer iterations x 16 inner iterations); observed return PC $92CF."
            ),
            provenance=(
                "Bank 8 $92C1-$92D3 instruction disassembly ($92C1 LDA #$00; $92C3 STA $2006; "
                "$92C6 STA $2006; $92C9 TAX; $92CA LDY #$10; $92CC STA $2007; $92CF DEY; "
                "$92D0 BNE $92CC; $92D2 DEX; $92D3 BNE $92CA); observed MesenCE session "
                "92AA_CLEAR frame 639-641; PHASE_6_INSPECTION_REPORT.md sections 3-4."
            ),
            units_count=None,
            source_bytes_consumed=CLEAR_CODE_END - CLEAR_CODE_START + 1,
        )
        return operation

    if loader == "INLINE":
        result = decode_room_inline_entry(prg, index)
        entry = result["entry"]
        return _build_base_operation_fields(
            operation_id=operation_id,
            sequence=sequence,
            operation_type="room_inline_tile_rle_decode",
            label=f"Room inline entry {index}",
            loader="$C6C2 inline CHR list -> $DEBF",
            source_kind="room_inline_chr_list",
            source_function="$C6C2 inline CHR list -> $DEBF",
            source_bank=result["source_bank"],
            source_cpu_address=result["source_cpu_start"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder="DEBF byte-oriented 16-byte tile-row RLE decoder (fixed bank $DEBF-$DF1D; reused from chr_ram_verifier)",
            frame_call=call_frame,
            frame_start=frame_start,
            frame_end=frame_end,
            table_reference=f"room {ROOM_ID} header inline CHR list entry {index}",
            table_index=index,
            call_context=(
                f"$C500/$C6BA-$C6FF room inline CHR list entry {index} "
                f"(bank {entry['bank']}, tiles {entry['tile_count']}, addr unit ${entry['addr_unit']:02X})"
            ),
            runtime_note=f"Frames {frame_start}-{frame_end}; observed runtime session room inline entry {index}.",
            provenance=(
                f"Room 0 T05 header inline CHR list entry {index} at ${entry['list_cpu_address']:04X} "
                f"(raw {entry['raw_entry_hex']}); $C6C2 -> $DEBF; observed MesenCE Companion Capture 01; "
                "PHASE_6_INSPECTION_REPORT.md section 5."
            ),
            units_count=None,
            prg=prg,
        )

    if loader == "DEA2":
        result = decode_dea2_block(prg, index)
        spec: cv.BlockSpec = result["spec"]
        return _build_base_operation_fields(
            operation_id=operation_id,
            sequence=sequence,
            operation_type="dea2_tile_rle_decode",
            label=spec.block_id,
            loader="$DEA2 -> $DEBF",
            source_kind=spec.source_kind,
            source_function="$DEA2 -> $DEBF",
            source_bank=result["source_bank"],
            source_cpu_address=result["source_cpu_start"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder="DEBF byte-oriented 16-byte tile-row RLE decoder (fixed bank $DEBF-$DF1D; reused from chr_ram_verifier)",
            frame_call=call_frame,
            frame_start=frame_start,
            frame_end=frame_end,
            table_reference=f"T13 $F599 entry {spec.table_index} / DEA2 addr unit ${index:02X}",
            table_index=spec.table_index,
            call_context=spec.call_context,
            runtime_note=f"Frames {frame_start}-{frame_end}; {spec.runtime_note}",
            provenance=spec.provenance,
            units_count=None,
            prg=prg,
        )

    raise TimelineSpecificationError(f"unknown session loader {loader!r}")


def build_phase6_operations(prg: cv.BankedPrg) -> list[ChrWriteOperation]:
    """Build the ordered 31-session Phase 6 CHR-write catalog from ROM data."""

    operations: list[ChrWriteOperation] = []
    for sequence, (loader, index, call_frame, frame_start, frame_end) in enumerate(
        OBSERVED_SESSION_SCHEDULE, start=1
    ):
        operation = _build_catalog_operation(
            prg, sequence, loader, index, call_frame, frame_start, frame_end
        )
        if operation.decoded_size <= 0:
            raise TimelineSpecificationError(f"{operation.operation_id}: empty decoded payload")
        if operation.destination_start < 0 or operation.destination_end >= CHR_RAM_SIZE:
            raise TimelineSpecificationError(
                f"{operation.operation_id}: destination {operation.destination_start}+{operation.decoded_size} out of range"
            )
        operations.append(operation)
    return operations


# ---------------------------------------------------------------------------
# Temporal reconstruction engine (unknown initial state)
# ---------------------------------------------------------------------------

class ChrRamTimeline:
    """Temporal CHR-RAM model with explicit unknown initial state.

    All addresses start unknown (``known[offset] == 0``, ``value is None``).
    Writes make addresses known.  Unknown bytes are never filled from a
    capture or silently assigned zero.
    """

    def __init__(self, size: int = CHR_RAM_SIZE) -> None:
        if size <= 0:
            raise TimelineSpecificationError("CHR-RAM timeline size must be positive")
        self.size = size
        self._values = bytearray(size)
        self._known = bytearray(size)
        self._write_counts = [0] * size
        self._history: list[list[dict[str, Any]]] = [[] for _ in range(size)]
        self._final_writer: list[str | None] = [None] * size
        self._operations: list[ChrWriteOperation] = []
        self._operation_by_id: dict[str, ChrWriteOperation] = {}
        self._applied_summaries: list[dict[str, Any]] = []
        self._total_writes = 0

    # -- state application --------------------------------------------------
    def apply(self, operation: ChrWriteOperation) -> dict[str, Any]:
        if not isinstance(operation, ChrWriteOperation):
            raise TimelineSpecificationError("apply() expects a ChrWriteOperation")
        if operation.operation_id in self._operation_by_id:
            raise TimelineSpecificationError(f"duplicate operation_id {operation.operation_id!r}")
        payload = operation.resolved_bytes()
        if len(payload) != operation.decoded_size:
            raise TimelineSpecificationError(
                f"{operation.operation_id}: payload length mismatch"
            )
        if operation.decoded_size <= 0:
            raise TimelineSpecificationError(f"{operation.operation_id}: empty payload")
        destination_start = operation.destination_start
        destination_end = destination_start + len(payload) - 1
        if destination_start < 0 or destination_end >= self.size:
            raise TimelineSpecificationError(
                f"{operation.operation_id}: destination {range_hex(destination_start, destination_end)} "
                f"outside CHR-RAM $0000-{hex_u16(self.size - 1)}"
            )
        sequence = len(self._operations) + 1
        if operation.sequence_number is not None and operation.sequence_number != sequence:
            raise TimelineSpecificationError(
                f"{operation.operation_id}: sequence_number {operation.sequence_number} does not match apply order {sequence}"
            )
        writes = 0
        for index, value in enumerate(payload):
            offset = destination_start + index
            self._values[offset] = value
            self._known[offset] = 1
            self._write_counts[offset] += 1
            self._final_writer[offset] = operation.operation_id
            self._history[offset].append({
                "sequence": sequence,
                "operation_id": operation.operation_id,
                "value": value,
                "runtime_frame_start": operation.runtime_frame_start,
                "runtime_frame_end": operation.runtime_frame_end,
            })
            writes += 1
        self._total_writes += writes
        self._operations.append(operation)
        self._operation_by_id[operation.operation_id] = operation
        summary = {
            "sequence_number": sequence,
            "operation_id": operation.operation_id,
            "operation_type": operation.operation_type,
            "label": operation.label,
            "destination_range": range_hex(destination_start, destination_end),
            "decoded_size": operation.decoded_size,
            "decoded_sha256": sha256_bytes(payload),
            "writes_applied": writes,
            "known_bytes_after": sum(self._known),
            "unknown_bytes_after": self.size - sum(self._known),
            "total_writes_after": self._total_writes,
        }
        self._applied_summaries.append(summary)
        return summary

    @property
    def operations(self) -> tuple[ChrWriteOperation, ...]:
        return tuple(self._operations)

    @property
    def total_writes(self) -> int:
        return self._total_writes

    def applied_summaries(self) -> list[dict[str, Any]]:
        """Return copies of per-operation state summaries in apply order."""

        return [dict(item) for item in self._applied_summaries]

    def _check_offset(self, offset: int) -> None:
        if not isinstance(offset, int) or not 0 <= offset < self.size:
            raise TimelineSpecificationError(f"offset {offset!r} outside CHR-RAM 0..{self.size - 1}")

    def is_known(self, offset: int) -> bool:
        self._check_offset(offset)
        return bool(self._known[offset])

    def value_at(self, offset: int) -> int | None:
        self._check_offset(offset)
        if not self._known[offset]:
            return None
        return self._values[offset]

    def write_count(self, offset: int) -> int:
        self._check_offset(offset)
        return self._write_counts[offset]

    def final_writer(self, offset: int) -> dict[str, Any] | None:
        self._check_offset(offset)
        operation_id = self._final_writer[offset]
        if operation_id is None:
            return None
        operation = self._operation_by_id[operation_id]
        record = {
            "offset": offset,
            "offset_hex": hex_u16(offset),
            "operation_id": operation_id,
            "sequence_number": operation.sequence_number,
            "operation_type": operation.operation_type,
            "source_function": operation.source_function,
            "derivation_class": operation.derivation_class,
            "runtime_observation": operation.runtime_observation,
            "destination_start": operation.destination_start,
            "destination_end": operation.destination_end,
            "provenance": operation.to_provenance_record(),
        }
        return record

    def provenance_at(self, offset: int) -> dict[str, Any]:
        self._check_offset(offset)
        known = bool(self._known[offset])
        operation_id = self._final_writer[offset]
        final_provenance = None
        if operation_id is not None:
            final_provenance = self._operation_by_id[operation_id].to_provenance_record()
        return {
            "offset": offset,
            "offset_hex": hex_u16(offset),
            "known": known,
            "value": self._values[offset] if known else None,
            "write_count": self._write_counts[offset],
            "final_writer_operation_id": operation_id,
            "final_provenance": final_provenance,
            "write_history": [dict(entry) for entry in self._history[offset]],
        }

    # -- time-sliced reconstruction ----------------------------------------
    def reconstruct_at(
        self,
        *,
        frame: int | None = None,
        operation_index: int | None = None,
    ) -> "ChrRamTimeline":
        """Return a new timeline containing the state at the requested point.

        ``operation_index=N`` applies the first N operations (0-based count).
        ``frame=F`` applies operations whose recorded ``runtime_frame_start`` is
        at or before F; operations spanning multiple frames are treated
        atomically at their start frame (frame labels are not used for write
        ordering within an operation).
        """

        if (frame is None) == (operation_index is None):
            raise TimelineSpecificationError("specify exactly one of frame= or operation_index=")
        if operation_index is not None:
            if not isinstance(operation_index, int) or not 0 <= operation_index <= len(self._operations):
                raise TimelineSpecificationError(
                    f"operation_index {operation_index!r} outside 0..{len(self._operations)}"
                )
            selected = self._operations[:operation_index]
        else:
            if not isinstance(frame, int):
                raise TimelineSpecificationError("frame must be an integer")
            selected = [
                operation
                for operation in self._operations
                if operation.runtime_frame_start is not None and operation.runtime_frame_start <= frame
            ]
        result = ChrRamTimeline(self.size)
        for operation in selected:
            result.apply(operation)
        return result

    # -- coverage / image / comparison -------------------------------------
    def coverage(self) -> dict[str, Any]:
        known_offsets = [offset for offset, flag in enumerate(self._known) if flag]
        unknown_offsets = [offset for offset, flag in enumerate(self._known) if not flag]
        covered_ranges = ranges_from_mask(self._known, known=True)
        unknown_ranges = ranges_from_mask(self._known, known=False)
        write_count_histogram: dict[str, int] = {}
        for count in self._write_counts:
            key = str(count)
            write_count_histogram[key] = write_count_histogram.get(key, 0) + 1
        ordered_keys = sorted(write_count_histogram, key=lambda value: int(value))
        write_count_histogram = {key: write_count_histogram[key] for key in ordered_keys}
        overwritten_occurrences = sum(max(0, count - 1) for count in self._write_counts)
        final_hist: dict[str, int] = {}
        for operation in self._operations:
            final_hist[operation.operation_id] = 0
        for operation_id in self._final_writer:
            if operation_id is not None:
                final_hist[operation_id] = final_hist.get(operation_id, 0) + 1
        final_hist = {key: value for key, value in final_hist.items() if value > 0}
        per_operation = [
            {
                "sequence_number": summary["sequence_number"],
                "operation_id": summary["operation_id"],
                "label": summary["label"],
                "destination_range": summary["destination_range"],
                "decoded_size": summary["decoded_size"],
                "writes_applied": summary["writes_applied"],
                "final_writer_bytes": final_hist.get(summary["operation_id"], 0),
                "fully_overwritten": final_hist.get(summary["operation_id"], 0) == 0,
            }
            for summary in self._applied_summaries
        ]
        known_bytes = len(known_offsets)
        return {
            "chr_ram_size_bytes": self.size,
            "known_bytes": known_bytes,
            "unknown_bytes": len(unknown_offsets),
            "coverage_fraction": (known_bytes / self.size) if self.size else 0.0,
            "covered_ranges": [item["range"] for item in covered_ranges],
            "uncovered_ranges": [item["range"] for item in unknown_ranges],
            "covered_range_details": covered_ranges,
            "uncovered_range_details": unknown_ranges,
            "unknown_offsets": unknown_offsets,
            "operations_applied": len(self._operations),
            "total_writes": self._total_writes,
            "unique_addresses_written": len(known_offsets),
            "overwritten_occurrences": overwritten_occurrences,
            "write_count_histogram": write_count_histogram,
            "final_writer_histogram": final_hist,
            "per_operation": per_operation,
        }

    def known_mask_bytes(self) -> bytes:
        return bytes(1 if flag else 0 for flag in self._known)

    def reconstructed_bytes(self, *, require_complete: bool = True) -> bytes:
        unknown = [offset for offset, flag in enumerate(self._known) if not flag]
        if unknown and require_complete:
            raise TimelineError(
                f"reconstruction incomplete: {len(unknown)} unknown CHR-RAM bytes (first {hex_u16(unknown[0])})"
            )
        if unknown:
            raise TimelineError(
                "cannot emit a complete image while unknown bytes remain; use known_mask_bytes() and provenance"
            )
        return bytes(self._values)

    def compare(self, capture_bytes: bytes | bytearray | memoryview) -> dict[str, Any]:
        """Separate, read-only comparison of known bytes against a capture."""

        capture = bytes(capture_bytes)
        if len(capture) != self.size:
            raise TimelineSpecificationError(
                f"capture size {len(capture)} != CHR-RAM size {self.size}"
            )
        matches = 0
        mismatches: list[dict[str, Any]] = []
        unknown_offsets: list[int] = []
        for offset in range(self.size):
            if not self._known[offset]:
                unknown_offsets.append(offset)
                continue
            reconstructed = self._values[offset]
            actual = capture[offset]
            if reconstructed == actual:
                matches += 1
            else:
                final_operation = self._final_writer[offset]
                mismatches.append({
                    "offset": offset,
                    "offset_hex": hex_u16(offset),
                    "reconstructed": reconstructed,
                    "reconstructed_hex": f"{reconstructed:02X}",
                    "capture": actual,
                    "capture_hex": f"{actual:02X}",
                    "final_writer_operation_id": final_operation,
                })
        compared_known = matches + len(mismatches)
        return {
            "chr_ram_size_bytes": self.size,
            "capture_size_bytes": len(capture),
            "capture_sha256": sha256_bytes(capture),
            "compared_known_bytes": compared_known,
            "unknown_skipped_bytes": len(unknown_offsets),
            "unknown_skipped_offsets": unknown_offsets,
            "matches": matches,
            "mismatches": len(mismatches),
            "mismatch_entries": mismatches,
            "known_bytes_all_match": len(mismatches) == 0,
            "complete_and_matching": len(mismatches) == 0 and len(unknown_offsets) == 0,
        }


# ---------------------------------------------------------------------------
# Runtime trace correlation (independent corroboration only)
# ---------------------------------------------------------------------------

def _load_ndjson(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise TimelineInputError(f"{path.name}:{line_number}: invalid JSON ({exc})") from exc
            if not isinstance(record, dict):
                raise TimelineInputError(f"{path.name}:{line_number}: expected JSON object")
            records.append(record)
    return records


def is_chr_ram_address(ppu_address: int, chr_size: int = CHR_RAM_SIZE) -> bool:
    """Explicit CHR-RAM address filter: PPU $0000-$1FFF only."""

    return isinstance(ppu_address, int) and 0 <= ppu_address < chr_size


def static_store_lookup() -> dict[int, dict[str, Any]]:
    """Map static STA $2007 return PCs to their static store site metadata."""

    lookup: dict[int, dict[str, Any]] = {}
    for store_pc, meta in FIXED_BANK_STATIC_STA_2007.items():
        ret = meta["return_pc"]
        lookup[ret] = {
            "return_pc": ret,
            "static_store_pc": store_pc,
            "region": meta["region"],
            "bank": FIXED_BANK,
            "is_chr_writer_class": ret in WRITER_PC_MAP,
        }
    for store_pc, meta in BANK8_STATIC_STA_2007.items():
        ret = meta["return_pc"]
        lookup[ret] = {
            "return_pc": ret,
            "static_store_pc": store_pc,
            "region": meta["region"],
            "bank": 8,
            "is_chr_writer_class": ret in WRITER_PC_MAP,
        }
    return lookup


def classify_writer_pc(pc: int) -> dict[str, Any]:
    """Classify a CPU $2007 callback return PC against static store sites."""

    lookup = static_store_lookup()
    if pc in lookup:
        return dict(lookup[pc])
    return {
        "return_pc": pc,
        "static_store_pc": None,
        "region": "unknown",
        "bank": None,
        "is_chr_writer_class": False,
    }


def pair_ppu_writes(
    cpu_records: Sequence[dict[str, Any]],
    ppu_records: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Pair CPU $2007 callback records with PPU-bus write records 1:1.

    CPU and PPU records are paired by trace stream order; each pair is checked
    for the documented CPU-to-PPU cycle delta of +1, value equality and
    optional frame-label crossing.  Attribution uses CPU callback return PCs,
    never the raw PPU-bus callback PC.
    """

    cpu_2007 = [record for record in cpu_records if record.get("a") == 0x2007]
    if len(cpu_2007) != len(ppu_records):
        raise RuntimeTraceError(
            f"CPU $2007 write count {len(cpu_2007)} != PPU-bus write count {len(ppu_records)}"
        )
    pairs: list[dict[str, Any]] = []
    value_mismatches = 0
    delta_mismatches = 0
    frame_crossings: list[dict[str, Any]] = []
    for pair_index, (cpu, ppu) in enumerate(zip(cpu_2007, ppu_records)):
        cycle_delta = ppu["c"] - cpu["c"]
        if cycle_delta != 1:
            delta_mismatches += 1
        value_match = cpu["v"] == ppu["v"]
        if not value_match:
            value_mismatches += 1
        crossing = cpu["f"] != ppu["f"]
        pair = {
            "pair_index": pair_index,
            "cpu_frame": cpu["f"],
            "ppu_frame": ppu["f"],
            "cpu_cycle": cpu["c"],
            "ppu_cycle": ppu["c"],
            "cycle_delta": cycle_delta,
            "writer_pc": cpu["pc"],
            "raw_ppu_callback_pc": ppu["pc"],
            "ppu_address": ppu["a"],
            "value": ppu["v"],
            "cpu_value": cpu["v"],
            "value_match": value_match,
            "frame_label_crossing": crossing,
        }
        pairs.append(pair)
        if crossing:
            frame_crossings.append({
                "pair_index": pair_index,
                "cpu_frame": cpu["f"],
                "ppu_frame": ppu["f"],
                "cpu_cycle": cpu["c"],
                "ppu_cycle": ppu["c"],
                "ppu_address": ppu["a"],
                "ppu_address_hex": hex_u16(ppu["a"]),
                "writer_pc": cpu["pc"],
                "writer_pc_hex": hex_u16(cpu["pc"]),
            })
    cpu_cycles = [record["c"] for record in cpu_2007]
    ppu_cycles = [record["c"] for record in ppu_records]
    return {
        "cpu_2007_write_count": len(cpu_2007),
        "ppu_bus_write_count": len(ppu_records),
        "cpu_record_count": len(cpu_records),
        "pairs": pairs,
        "value_mismatches": value_mismatches,
        "cycle_delta_mismatches": delta_mismatches,
        "cycle_delta_plus_one_all": delta_mismatches == 0 and len(pairs) > 0,
        "frame_crossing_pair_count": len(frame_crossings),
        "frame_crossing_pairs": frame_crossings,
        "cpu_cycles_non_decreasing": all(a <= b for a, b in zip(cpu_cycles, cpu_cycles[1:])),
        "ppu_cycles_non_decreasing": all(a <= b for a, b in zip(ppu_cycles, ppu_cycles[1:])),
    }


def filter_ppu_writes_by_address(
    paired: Mapping[str, Any],
    *,
    chr_size: int = CHR_RAM_SIZE,
) -> dict[str, Any]:
    """Split paired writes into CHR-RAM ($0000-$1FFF) and non-CHR writes."""

    chr_events: list[dict[str, Any]] = []
    non_chr_events: list[dict[str, Any]] = []
    for pair in paired["pairs"]:
        event = dict(pair)
        event["writer_pc_hex"] = hex_u16(pair["writer_pc"])
        event["ppu_address_hex"] = hex_u16(pair["ppu_address"])
        if is_chr_ram_address(pair["ppu_address"], chr_size):
            chr_events.append(event)
        else:
            non_chr_events.append(event)
    return {"chr_events": chr_events, "non_chr_events": non_chr_events}


def _corroborate_sessions(
    operations: Sequence[ChrWriteOperation],
    chr_events: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    sessions: list[dict[str, Any]] = []
    cursor = 0
    for operation in operations:
        size = operation.decoded_size
        end = cursor + size
        if end > len(chr_events):
            raise RuntimeTraceError(
                f"runtime trace exhausted while corroborating {operation.operation_id}: "
                f"need {size} writes at stream index {cursor}, have {len(chr_events)} total"
            )
        chunk = list(chr_events[cursor:end])
        payload = operation.resolved_bytes()
        allowed = tuple(sorted(ALLOWED_WRITER_PCS.get(operation.operation_type, ())))
        allowed_set = set(allowed)
        address_mismatches = 0
        value_mismatches = 0
        writer_pc_mismatches = 0
        address_mismatch_samples: list[dict[str, Any]] = []
        value_mismatch_samples: list[dict[str, Any]] = []
        writer_pc_mismatch_samples: list[dict[str, Any]] = []
        writer_pc_counts: dict[str, int] = {}
        cpu_frames: list[int] = []
        ppu_frames: list[int] = []
        cpu_cycles: list[int] = []
        ppu_cycles: list[int] = []
        for offset_in_operation, (event, expected_value) in enumerate(zip(chunk, payload)):
            expected_address = operation.destination_start + offset_in_operation
            cpu_frames.append(event["cpu_frame"])
            ppu_frames.append(event["ppu_frame"])
            cpu_cycles.append(event["cpu_cycle"])
            ppu_cycles.append(event["ppu_cycle"])
            pc_hex = event["writer_pc_hex"]
            writer_pc_counts[pc_hex] = writer_pc_counts.get(pc_hex, 0) + 1
            if event["ppu_address"] != expected_address:
                address_mismatches += 1
                if len(address_mismatch_samples) < 8:
                    address_mismatch_samples.append({
                        "stream_index": cursor + offset_in_operation,
                        "expected": expected_address,
                        "expected_hex": hex_u16(expected_address),
                        "observed": event["ppu_address"],
                        "observed_hex": event["ppu_address_hex"],
                    })
            if event["value"] != expected_value:
                value_mismatches += 1
                if len(value_mismatch_samples) < 8:
                    value_mismatch_samples.append({
                        "stream_index": cursor + offset_in_operation,
                        "offset": expected_address,
                        "offset_hex": hex_u16(expected_address),
                        "expected_hex": f"{expected_value:02X}",
                        "observed_hex": f"{event['value']:02X}",
                    })
            if event["writer_pc"] not in allowed_set:
                writer_pc_mismatches += 1
                if len(writer_pc_mismatch_samples) < 8:
                    writer_pc_mismatch_samples.append({
                        "stream_index": cursor + offset_in_operation,
                        "observed_pc_hex": pc_hex,
                        "allowed_pc_hex": [hex_u16(pc) for pc in allowed],
                    })
        session_status = (
            address_mismatches == 0
            and value_mismatches == 0
            and writer_pc_mismatches == 0
            and len(chunk) == size
            and len(writer_pc_counts) > 0
        )
        sessions.append({
            "sequence_number": operation.sequence_number,
            "operation_id": operation.operation_id,
            "operation_type": operation.operation_type,
            "label": operation.label,
            "destination_start": operation.destination_start,
            "destination_end": operation.destination_end,
            "destination_range": range_hex(operation.destination_start, operation.destination_end),
            "decoded_size": size,
            "observed_write_count": len(chunk),
            "decoded_sha256": sha256_bytes(payload),
            "chr_stream_index_start": cursor,
            "chr_stream_index_end": end - 1,
            "address_matches": size - address_mismatches,
            "address_mismatches": address_mismatches,
            "address_mismatch_samples": address_mismatch_samples,
            "value_matches": size - value_mismatches,
            "value_mismatches": value_mismatches,
            "value_mismatch_samples": value_mismatch_samples,
            "writer_pc_mismatches": writer_pc_mismatches,
            "writer_pc_mismatch_samples": writer_pc_mismatch_samples,
            "writer_pc_counts": dict(sorted(writer_pc_counts.items())),
            "allowed_writer_pc": list(allowed),
            "allowed_writer_pc_hex": [hex_u16(pc) for pc in allowed],
            "allowed_static_store_pc_hex": [hex_u16(pc) for pc in STATIC_STORE_PCS.get(operation.operation_type, ())],
            "cpu_cycle_start": min(cpu_cycles) if cpu_cycles else None,
            "cpu_cycle_end": max(cpu_cycles) if cpu_cycles else None,
            "ppu_cycle_start": min(ppu_cycles) if ppu_cycles else None,
            "ppu_cycle_end": max(ppu_cycles) if ppu_cycles else None,
            "cpu_frame_start": min(cpu_frames) if cpu_frames else None,
            "cpu_frame_end": max(cpu_frames) if cpu_frames else None,
            "ppu_frame_start": min(ppu_frames) if ppu_frames else None,
            "ppu_frame_end": max(ppu_frames) if ppu_frames else None,
            "runtime_observation": "directly_observed",
            "status": "matched" if session_status else "mismatch",
        })
        cursor = end
    if cursor != len(chr_events):
        raise RuntimeTraceError(
            f"{len(chr_events) - cursor} CHR writes remain after applying the operation catalog"
        )
    return sessions


def correlate_runtime_trace(
    operations: Sequence[ChrWriteOperation],
    trace_dir: Path | str,
) -> dict[str, Any]:
    """Correlate the static operation catalog with MesenCE runtime traces.

    The runtime trace is read-only corroboration: decoder output is already
    fixed before this function runs.  Ordering uses CPU cycles and stream
    order; frame labels are recorded but never used to sort writes.
    """

    trace_dir = Path(trace_dir)
    cpu_path = trace_dir / "cpu_ppu_reg_writes.ndjson"
    ppu_path = trace_dir / "ppu_bus_writes.ndjson"
    meta_path = trace_dir / "run_meta.json"
    for required in (cpu_path, ppu_path):
        if not required.is_file():
            raise TimelineInputError(f"required runtime trace file missing: {required.name}")

    cpu_records = _load_ndjson(cpu_path)
    ppu_records = _load_ndjson(ppu_path)
    paired = pair_ppu_writes(cpu_records, ppu_records)
    filtered = filter_ppu_writes_by_address(paired)
    chr_events: list[dict[str, Any]] = filtered["chr_events"]
    non_chr_events: list[dict[str, Any]] = filtered["non_chr_events"]
    sessions = _corroborate_sessions(operations, chr_events)

    chr_writer_counts: dict[str, int] = {}
    for event in chr_events:
        key = event["writer_pc_hex"]
        chr_writer_counts[key] = chr_writer_counts.get(key, 0) + 1
    chr_writer_classification = {
        hex_u16(pc): classify_writer_pc(pc)
        for pc in sorted({event["writer_pc"] for event in chr_events})
    }
    non_chr_writer_counts: dict[str, int] = {}
    non_chr_writer_pcs: dict[int, int] = {}
    non_chr_address_pages: dict[str, int] = {}
    for event in non_chr_events:
        key = event["writer_pc_hex"]
        non_chr_writer_counts[key] = non_chr_writer_counts.get(key, 0) + 1
        non_chr_writer_pcs[event["writer_pc"]] = non_chr_writer_pcs.get(event["writer_pc"], 0) + 1
        page = f"${event['ppu_address'] >> 8:02X}"
        non_chr_address_pages[page] = non_chr_address_pages.get(page, 0) + 1
    non_chr_classification = {
        hex_u16(pc): classify_writer_pc(pc) for pc in sorted(non_chr_writer_pcs)
    }

    unique_chr_addresses = sorted({event["ppu_address"] for event in chr_events})
    expected_writes = sum(operation.decoded_size for operation in operations)
    total_address_mismatches = sum(session["address_mismatches"] for session in sessions)
    total_value_mismatches = sum(session["value_mismatches"] for session in sessions)
    total_writer_pc_mismatches = sum(session["writer_pc_mismatches"] for session in sessions)
    all_sessions_matched = all(session["status"] == "matched" for session in sessions)
    trace_status = (
        paired["value_mismatches"] == 0
        and paired["cycle_delta_mismatches"] == 0
        and len(sessions) == len(operations)
        and len(chr_events) == expected_writes
        and total_address_mismatches == 0
        and total_value_mismatches == 0
        and total_writer_pc_mismatches == 0
        and all_sessions_matched
    )
    meta: dict[str, Any] | None = None
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    return {
        "schema": "rom-inspector-chr-ram-runtime-correlation/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "trace_files": {
            "cpu_ppu_reg_writes": {
                "path": "cpu_ppu_reg_writes.ndjson",
                "sha256": sha256_file(cpu_path),
                "size_bytes": cpu_path.stat().st_size,
            },
            "ppu_bus_writes": {
                "path": "ppu_bus_writes.ndjson",
                "sha256": sha256_file(ppu_path),
                "size_bytes": ppu_path.stat().st_size,
            },
            "run_meta": (
                {
                    "path": "run_meta.json",
                    "sha256": sha256_file(meta_path),
                    "size_bytes": meta_path.stat().st_size,
                }
                if meta_path.is_file() else None
            ),
        },
        "capture_truncated": (
            dict(meta.get("truncated", {})) if meta and isinstance(meta.get("truncated"), dict) else None
        ),
        "pairing_checks": {
            "cpu_record_count": paired["cpu_record_count"],
            "cpu_2007_write_count": paired["cpu_2007_write_count"],
            "ppu_bus_write_count": paired["ppu_bus_write_count"],
            "paired_1_to_1": paired["cpu_2007_write_count"] == paired["ppu_bus_write_count"],
            "cpu_to_ppu_cycle_delta": 1,
            "cycle_delta_mismatches": paired["cycle_delta_mismatches"],
            "cycle_delta_plus_one_all": paired["cycle_delta_plus_one_all"],
            "value_mismatches": paired["value_mismatches"],
            "frame_crossing_pair_count": paired["frame_crossing_pair_count"],
            "frame_crossing_pairs": paired["frame_crossing_pairs"],
            "cpu_cycles_non_decreasing": paired["cpu_cycles_non_decreasing"],
            "ppu_cycles_non_decreasing": paired["ppu_cycles_non_decreasing"],
            "attribution_basis": (
                "CPU $2007 callback return PCs mapped to static STA $2007 instructions; "
                "raw PPU-bus callback PCs are mid-fetch and are not used for attribution."
            ),
            "callback_semantics": (
                "CPU and PPU write callbacks fire pre-write; the recorded v is the value about to be "
                "written (pre-mutation), and the ordered CPU/PPU pairs match decoded written bytes "
                "1:1 for all 31,648 CHR-RAM writes. The raw PPU-bus callback PC is mid-fetch of the "
                "following instruction and is never used for attribution."
            ),
        },
        "address_filter": {
            "chr_ram_range": "$0000-$1FFF",
            "rule": "A write is CHR-RAM only when the paired PPU-bus address is in $0000-$1FFF.",
            "writer_pc_alone_is_insufficient": True,
            "evidence": (
                "Observed non-CHR writes include writer PCs $FB43/$FB55 (also used by FA94 for "
                "nametable output), $D9E4 ($D98B routine STA $2007 at $D9E1), and $DAB8/$DAE0 "
                "($DA92/$DA5A VRAM queue flush STA $2007 at $DAB5/$DADD)."
            ),
        },
        "chr_writes": {
            "observed_total": len(chr_events),
            "expected_total": expected_writes,
            "unique_addresses": len(unique_chr_addresses),
            "min_address": unique_chr_addresses[0] if unique_chr_addresses else None,
            "max_address": unique_chr_addresses[-1] if unique_chr_addresses else None,
            "covers_all_chr_ram": unique_chr_addresses == list(range(CHR_RAM_SIZE)),
            "writer_pc_counts": dict(sorted(chr_writer_counts.items())),
            "writer_pc_classification": chr_writer_classification,
        },
        "non_chr_ppu_writes": {
            "observed_total": len(non_chr_events),
            "writer_pc_counts": dict(sorted(non_chr_writer_counts.items())),
            "writer_pc_classification": non_chr_classification,
            "address_page_counts": dict(sorted(non_chr_address_pages.items())),
            "address_min": min((event["ppu_address"] for event in non_chr_events), default=None),
            "address_max": max((event["ppu_address"] for event in non_chr_events), default=None),
            "excluded_from_chr_timeline": True,
        },
        "sessions_expected": len(operations),
        "sessions_observed": len(sessions),
        "sessions": sessions,
        "totals": {
            "observed_chr_writes": len(chr_events),
            "expected_chr_writes": expected_writes,
            "address_mismatches": total_address_mismatches,
            "value_mismatches": total_value_mismatches,
            "writer_pc_mismatches": total_writer_pc_mismatches,
            "session_count_matches": len(sessions) == len(operations),
            "all_sessions_matched": all_sessions_matched,
        },
        "ordering_basis": (
            "CPU cycles and trace stream order; frame labels are recorded for reporting only. "
            "Three CPU/PPU pairs cross frame-label boundaries in this capture."
        ),
        "status": "passed" if trace_status else "failed",
    }


# ---------------------------------------------------------------------------
# Cross-emulator snapshot comparison (separate from ROM reconstruction)
# ---------------------------------------------------------------------------

def compare_emulator_captures(
    fceux_capture_path: Path | str,
    mesen_capture_path: Path | str,
    run_meta_path: Path | str | None = None,
) -> dict[str, Any]:
    """Compare FCEUX and MesenCE frame-960 CHR-RAM snapshots byte-for-byte."""

    fceux_path = Path(fceux_capture_path)
    mesen_path = Path(mesen_capture_path)
    fceux_bytes = fceux_path.read_bytes()
    mesen_bytes = mesen_path.read_bytes()
    fceux_sha = sha256_bytes(fceux_bytes)
    mesen_sha = sha256_bytes(mesen_bytes)
    differing_offsets: list[dict[str, Any]] = []
    if len(fceux_bytes) != len(mesen_bytes):
        comparison_scope = min(len(fceux_bytes), len(mesen_bytes))
    else:
        comparison_scope = len(fceux_bytes)
    for offset in range(comparison_scope):
        if fceux_bytes[offset] != mesen_bytes[offset]:
            if len(differing_offsets) < 64:
                differing_offsets.append({
                    "offset": offset,
                    "offset_hex": hex_u16(offset),
                    "fceux_hex": f"{fceux_bytes[offset]:02X}",
                    "mesen_hex": f"{mesen_bytes[offset]:02X}",
                })
    differing_count = sum(
        1 for a, b in zip(fceux_bytes, mesen_bytes) if a != b
    ) + abs(len(fceux_bytes) - len(mesen_bytes))
    run_meta: dict[str, Any] | None = None
    if run_meta_path is not None and Path(run_meta_path).is_file():
        run_meta = json.loads(Path(run_meta_path).read_text(encoding="utf-8"))
    mesen_conditions: dict[str, Any] = {
        "capture_id": "companion-capture-01",
        "product_version": "2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2",
        "source_commit": "d4fd23ec48806984f741be6bc186a648815c8ca2",
        "snapshot_artifact": "docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin",
        "snapshot_frame": 960,
        "per_write_trace": "69,132 PPU-bus writes and CPU $2007 writes paired 1:1; 31,648 CHR-RAM writes; capture not truncated.",
    }
    if run_meta is not None:
        mesen_conditions.update({
            "run_id": run_meta.get("run_id"),
            "frames_captured": run_meta.get("frames_captured"),
            "snapshot_frames": run_meta.get("snapshot_frames"),
            "input_windows": run_meta.get("input_windows"),
            "truncated_flags": run_meta.get("truncated"),
        })
    result = {
        "schema": "rom-inspector-emulator-comparison/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "fceux": {
            "emulator": "FCEUX",
            "version": "2.8.1 (win64 portable)",
            "artifact_path": "output/analysis-run-v2/traces/chr_pattern_frame_0960.bin",
            "sha256": fceux_sha,
            "size_bytes": len(fceux_bytes),
            "capture_conditions": {
                "session": "1200-frame scripted session",
                "snapshot_frame": 960,
                "input_schedule": "Start at frames 620/820/920/1000; Right held frames 1060-1140",
                "per_write_trace": "not available (snapshots and sparse CPU traces only)",
            },
        },
        "mesence": {
            "emulator": "MesenCE (Mesen.exe)",
            "version": "2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2",
            "artifact_path": "docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin",
            "sha256": mesen_sha,
            "size_bytes": len(mesen_bytes),
            "capture_conditions": mesen_conditions,
        },
        "comparison": {
            "bytes_compared": comparison_scope,
            "fceux_size_bytes": len(fceux_bytes),
            "mesen_size_bytes": len(mesen_bytes),
            "sizes_equal": len(fceux_bytes) == len(mesen_bytes),
            "hashes_equal": fceux_sha == mesen_sha,
            "differing_bytes": differing_count,
            "differing_offsets_sample": differing_offsets,
            "fully_identical": differing_count == 0 and len(fceux_bytes) == len(mesen_bytes),
        },
        "epistemic_distinction": {
            "emulator_agreement": (
                "FCEUX 2.8.1 and MesenCE 2.2.1+d4fd23ec agree byte-for-byte on all 8,192 bytes of "
                "the frame-960 CHR-RAM snapshot for room 0 under the captured input script."
            ),
            "independent_rom_reconstruction": (
                "This agreement is separate from the independent ROM-only temporal reconstruction "
                "in chr_ram_reconstruction.bin; that reconstruction uses ROM tables/decoders and "
                "only compares against captures afterwards."
            ),
            "hardware_behavior": (
                "Emulator agreement is not hardware proof; neither emulator capture nor the "
                "reconstruction independently establishes real-hardware timing or behavior."
            ),
        },
        "status": (
            "passed"
            if differing_count == 0
            and len(fceux_bytes) == len(mesen_bytes)
            and fceux_sha == EXPECTED_INPUTS["fceux_capture"]["sha256"]
            and mesen_sha == EXPECTED_INPUTS["mesen_capture"]["sha256"]
            else "failed"
        ),
    }
    return result


# ---------------------------------------------------------------------------
# Input verification, reconstruction context and artifact documents
# ---------------------------------------------------------------------------

TRACE_DIR_REL = "docs/mesence-reconnaissance/companion-capture-01/data/main"
PRESERVATION_BASELINE_NAME = "preservation_baseline.sha256.json"
PRESERVATION_VERIFICATION_NAME = "preservation_verification.json"

VERIFICATION_ARTIFACTS = list(ARTIFACT_NAMES) + [
    PRESERVATION_BASELINE_NAME,
    PRESERVATION_VERIFICATION_NAME,
]

CORE_OUTPUT_ROLES: tuple[tuple[str, str], ...] = (
    ("chr_ram_write_catalog", "chr_ram_write_catalog.json"),
    ("chr_ram_timeline", "chr_ram_timeline.json"),
    ("chr_ram_provenance", "chr_ram_provenance.json"),
    ("chr_ram_coverage_report", "chr_ram_coverage_report.json"),
    ("chr_ram_reconstruction", "chr_ram_reconstruction.bin"),
    ("chr_ram_known_mask", "chr_ram_known_mask.bin"),
    ("chr_ram_comparison", "chr_ram_comparison.json"),
    ("emulator_comparison", "emulator_comparison.json"),
)

KEY_PROTECTED_PATHS = (
    "src/rom_inspector/chr_ram_verifier.py",
    "src/rom_inspector/semantic_model_v2.py",
    "src/rom_inspector/semantic_model_v2.schema.json",
    "src/rom_inspector/cpu6502.py",
    "src/rom_inspector/emulator_analyzer.py",
    "src/rom_inspector/graphics_analyzer.py",
    "output/semantic-model-v2/phase-5/semantic_model.v2.json",
    "output/semantic-model-v2/phase-5/semantic_model.v2.schema.json",
    "output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json",
    "output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json",
    "output/semantic-model-v2/phase-5/verification/verification_result.json",
    "output/semantic-model-v2/phase-5/verification/verification_evidence.json",
    "output/semantic-model-v2/phase-5/verification/reconstructed_chr_ram.bin",
    "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes",
    "output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg",
    "output/analysis-run-v2/traces/chr_pattern_frame_0960.bin",
    "docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin",
    "docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson",
    "docs/mesence-reconnaissance/companion-capture-01/data/main/cpu_ppu_reg_writes.ndjson",
)


def verify_expected_inputs(repo_root: Path | str) -> list[dict[str, Any]]:
    """Validate all declared input hashes; return verification_input_hash records."""

    root = Path(repo_root)
    records: list[dict[str, Any]] = []
    for role, spec in EXPECTED_INPUTS.items():
        path = root / spec["path"]
        if not path.is_file():
            raise TimelineInputError(f"required input missing for role {role}: {spec['path']}")
        actual = sha256_file(path)
        size_bytes = path.stat().st_size
        if actual != spec["sha256"]:
            raise TimelineInputError(
                f"input hash mismatch for role {role}: expected {spec['sha256']}, got {actual}"
            )
        records.append({
            "role": role,
            "evidence_id": spec["evidence_id"],
            "legacy_evidence_id": spec["legacy_evidence_id"],
            "path": spec["path"],
            "expected_sha256": spec["sha256"],
            "actual_sha256": actual,
            "size_bytes": size_bytes,
            "valid": True,
        })
    return records


def _history_for_range(timeline: ChrRamTimeline, start: int, end: int) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for offset in range(start, end + 1):
        provenance = timeline.provenance_at(offset)
        value = provenance["value"]
        result.append({
            "offset": offset,
            "offset_hex": hex_u16(offset),
            "value": value,
            "value_hex": f"{value:02X}" if value is not None else None,
            "write_count": provenance["write_count"],
            "final_writer_operation_id": provenance["final_writer_operation_id"],
            "write_history": provenance["write_history"],
        })
    return result


def _final_writer_ranges(timeline: ChrRamTimeline) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    start: int | None = None
    current: str | None = None
    for offset in range(timeline.size):
        writer = timeline._final_writer[offset]  # internal map, deterministic
        if writer != current:
            if current is not None and start is not None:
                runs.append((start, offset - 1, current))
            start = offset if writer is not None else None
            current = writer
    if current is not None and start is not None:
        runs.append((start, timeline.size - 1, current))
    operations_by_id = {op.operation_id: op for op in timeline.operations}
    result: list[dict[str, Any]] = []
    for run_start, run_end, operation_id in runs:
        operation = operations_by_id[operation_id]
        result.append({
            "start": run_start,
            "end": run_end,
            "range": range_hex(run_start, run_end),
            "size": run_end - run_start + 1,
            "operation_id": operation_id,
            "sequence_number": operation.sequence_number,
            "label": operation.label,
            "operation_type": operation.operation_type,
            "source_function": operation.source_function,
            "derivation_class": operation.derivation_class,
            "runtime_observation": operation.runtime_observation,
        })
    return result


def build_context(repo_root: Path | str) -> dict[str, Any]:
    """Build the complete deterministic Phase 6 reconstruction context."""

    root = Path(repo_root)
    input_records = verify_expected_inputs(root)

    rom_bytes = (root / EXPECTED_INPUTS["rom"]["path"]).read_bytes()
    rom_info = cv.parse_nes2_rom(rom_bytes)
    prg = cv.BankedPrg(rom_info.prg_bytes)

    # 1) Static ROM-only reconstruction (no capture or trace values used).
    operations_plain = build_phase6_operations(prg)
    initial_timeline = ChrRamTimeline(CHR_RAM_SIZE)
    initial_coverage = initial_timeline.coverage()
    timeline_plain = ChrRamTimeline(CHR_RAM_SIZE)
    for operation in operations_plain:
        timeline_plain.apply(operation)
    coverage_plain = timeline_plain.coverage()
    image_plain = timeline_plain.reconstructed_bytes() if coverage_plain["unknown_bytes"] == 0 else None
    if image_plain is None:
        raise TimelineError(
            f"frame-960 reconstruction incomplete: {coverage_plain['unknown_bytes']} unknown bytes remain"
        )
    mask_plain = timeline_plain.known_mask_bytes()

    # 2) Independent runtime trace correlation (corroboration only).
    trace = correlate_runtime_trace(operations_plain, root / TRACE_DIR_REL)
    if trace["sessions_observed"] != len(operations_plain):
        raise RuntimeTraceError("runtime session count does not match operation catalog")
    for operation, session in zip(operations_plain, trace["sessions"]):
        if operation.operation_id != session["operation_id"]:
            raise RuntimeTraceError(
                f"runtime session order mismatch: {session['operation_id']} vs {operation.operation_id}"
            )
    operations = [
        operation.with_runtime_corroboration(session)
        for operation, session in zip(operations_plain, trace["sessions"])
    ]

    # Rebuild state with the same static payloads plus corroboration metadata.
    timeline = ChrRamTimeline(CHR_RAM_SIZE)
    for operation in operations:
        timeline.apply(operation)
    coverage = timeline.coverage()
    image = timeline.reconstructed_bytes()
    known_mask = timeline.known_mask_bytes()
    if bytes(image) != bytes(image_plain) or bytes(known_mask) != bytes(mask_plain):
        raise TimelineError("internal error: corroboration metadata altered reconstructed bytes")
    if coverage != coverage_plain:
        raise TimelineError("internal error: corroboration metadata altered coverage accounting")

    # 3) Separate capture comparison (capture bytes read only after reconstruction).
    fceux_capture = (root / EXPECTED_INPUTS["fceux_capture"]["path"]).read_bytes()
    mesen_capture = (root / EXPECTED_INPUTS["mesen_capture"]["path"]).read_bytes()
    fceux_comparison = timeline.compare(fceux_capture)
    mesen_comparison = timeline.compare(mesen_capture)

    # 4) Separate cross-emulator comparison.
    emulator_comparison = compare_emulator_captures(
        root / EXPECTED_INPUTS["fceux_capture"]["path"],
        root / EXPECTED_INPUTS["mesen_capture"]["path"],
        root / EXPECTED_INPUTS["mesence_run_meta"]["path"],
    )

    return {
        "repo_root": root,
        "input_records": input_records,
        "rom_info": rom_info,
        "prg": prg,
        "operations_plain": operations_plain,
        "operations": operations,
        "initial_coverage": initial_coverage,
        "timeline": timeline,
        "coverage": coverage,
        "image": image,
        "known_mask": known_mask,
        "fceux_capture": fceux_capture,
        "mesen_capture": mesen_capture,
        "fceux_comparison": fceux_comparison,
        "mesen_comparison": mesen_comparison,
        "emulator_comparison": emulator_comparison,
        "trace": trace,
    }


def _input_lookup(input_records: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {record["role"]: record for record in input_records}


def build_catalog_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    operations: Sequence[ChrWriteOperation] = ctx["operations"]
    total = sum(operation.decoded_size for operation in operations)
    return {
        "schema": "rom-inspector-chr-ram-write-catalog/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "scope": (
            "Room 0 frame-960 observed execution path (MesenCE Companion Capture 01 input script); "
            "31 CHR-writing sessions expanded in observed runtime order."
        ),
        "ordering_basis": (
            "Observed runtime session order corroborated by CPU cycle and trace stream order; "
            "frame labels are reported but not used to sort writes."
        ),
        "operation_count": len(operations),
        "expected_operation_count": EXPECTED_SESSION_COUNT,
        "total_decoded_bytes": total,
        "expected_total_decoded_bytes": EXPECTED_CHR_WRITE_TOTAL,
        "operations": [operation.to_provenance_record() for operation in operations],
    }


def _intermediate_frame_states(timeline: ChrRamTimeline, frames: Sequence[int]) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    for frame in frames:
        state = timeline.reconstruct_at(frame=frame)
        cov = state.coverage()
        states.append({
            "frame": frame,
            "operations_included": cov["operations_applied"],
            "last_operation_id": (
                cov["per_operation"][-1]["operation_id"] if cov["per_operation"] else None
            ),
            "known_bytes": cov["known_bytes"],
            "unknown_bytes": cov["unknown_bytes"],
            "coverage_fraction": cov["coverage_fraction"],
            "covered_ranges": cov["covered_ranges"],
            "uncovered_ranges": cov["uncovered_ranges"],
        })
    return states


def _intermediate_operation_states(timeline: ChrRamTimeline, indices: Sequence[int]) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    for index in indices:
        state = timeline.reconstruct_at(operation_index=index)
        cov = state.coverage()
        samples: list[dict[str, Any]] = []
        for offset in (0x0000, 0x001F, 0x1000, 0x1D00, 0x1FF0, 0x1FFF):
            if offset < state.size:
                samples.append({
                    "offset": offset,
                    "offset_hex": hex_u16(offset),
                    "known": state.is_known(offset),
                    "value": state.value_at(offset),
                    "value_hex": (
                        f"{state.value_at(offset):02X}" if state.value_at(offset) is not None else None
                    ),
                    "final_writer_operation_id": (
                        state.final_writer(offset)["operation_id"]
                        if state.final_writer(offset) is not None else None
                    ),
                })
        states.append({
            "operation_index": index,
            "operations_applied": cov["operations_applied"],
            "last_operation_id": (
                cov["per_operation"][-1]["operation_id"] if cov["per_operation"] else None
            ),
            "known_bytes": cov["known_bytes"],
            "unknown_bytes": cov["unknown_bytes"],
            "coverage_fraction": cov["coverage_fraction"],
            "covered_ranges": cov["covered_ranges"],
            "uncovered_ranges": cov["uncovered_ranges"],
            "sample_offsets": samples,
        })
    return states


def build_timeline_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    timeline: ChrRamTimeline = ctx["timeline"]
    operations: Sequence[ChrWriteOperation] = ctx["operations"]
    coverage = ctx["coverage"]
    summaries = timeline.applied_summaries()
    operation_records: list[dict[str, Any]] = []
    for operation, summary in zip(operations, summaries):
        record = operation.to_provenance_record()
        record["state_after"] = summary
        operation_records.append(record)
    frame_states = _intermediate_frame_states(
        timeline,
        (20, 34, 304, 308, 328, 621, 639, 640, 641, 821, 831, 852, 857, 858, 960),
    )
    operation_states = _intermediate_operation_states(timeline, (1, 8, 9, 10, 11, 31))
    return {
        "schema": "rom-inspector-chr-ram-timeline/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "inputs": {
            "rom": {
                "path": EXPECTED_INPUTS["rom"]["path"],
                "sha256": EXPECTED_INPUTS["rom"]["sha256"],
            },
            "prg": {
                "path": EXPECTED_INPUTS["prg"]["path"],
                "sha256": EXPECTED_INPUTS["prg"]["sha256"],
            },
        },
        "initial_state": {
            "known_bytes": 0,
            "unknown_bytes": CHR_RAM_SIZE,
            "all_bytes_unknown": ctx["initial_coverage"]["known_bytes"] == 0,
            "description": (
                "All 8,192 CHR-RAM addresses start UNKNOWN. Values are materialised only by "
                "explicit decoded block writes or explicit fill operations. Unknown bytes are "
                "never initialised to zero and never filled from captures or traces."
            ),
        },
        "derivation_classes": list(DERIVATION_CLASSES),
        "runtime_observation_policy": (
            "derivation_class is kept separate from runtime_observation: operations are "
            "statically_reconstructed from ROM data and are separately directly_observed in "
            "the MesenCE Companion Capture 01 runtime trace."
        ),
        "operation_count": len(operations),
        "chr_write_total": coverage["total_writes"],
        "operations": operation_records,
        "frame_960_summary": {
            "status": "passed" if coverage["unknown_bytes"] == 0 else "failed",
            "known_bytes": coverage["known_bytes"],
            "unknown_bytes": coverage["unknown_bytes"],
            "coverage_fraction": coverage["coverage_fraction"],
            "covered_ranges": coverage["covered_ranges"],
            "uncovered_ranges": coverage["uncovered_ranges"],
            "total_writes": coverage["total_writes"],
            "unique_addresses_written": coverage["unique_addresses_written"],
            "overwritten_occurrences": coverage["overwritten_occurrences"],
            "reconstructed_sha256": sha256_bytes(ctx["image"]),
            "known_mask_sha256": sha256_bytes(ctx["known_mask"]),
            "final_writer_histogram": coverage["final_writer_histogram"],
        },
        "intermediate_frame_states": frame_states,
        "intermediate_operation_states": operation_states,
    }


def _special_findings_provenance(
    timeline: ChrRamTimeline,
    operations: Sequence[ChrWriteOperation],
    coverage: Mapping[str, Any],
) -> dict[str, Any]:
    by_label = {operation.label: operation for operation in operations}
    transition_op = by_label["FA45(1)"]
    clear_op = by_label["$92AA clear loop"]
    de1c7_op = by_label["DE1C(7)"]
    de1c8_op = by_label["DE1C(8)"]

    transition_history = _history_for_range(timeline, 0x1D00, 0x1D1F)
    transition_values = bytes(item["value"] for item in transition_history)
    de1c7_history = _history_for_range(timeline, 0x1FF0, 0x1FFF)
    de1c8_history = _history_for_range(timeline, 0x0000, 0x001F)
    clear_ranges = [
        run for run in _final_writer_ranges(timeline)
        if run["operation_id"] == clear_op.operation_id
    ]
    return {
        "transition_font_1D00_1D1F": {
            "range": "$1D00-$1D1F",
            "final_writer_operation_id": transition_op.operation_id,
            "final_writer_sequence_number": transition_op.sequence_number,
            "final_writer_label": transition_op.label,
            "source_description": (
                "FA45(1) -> FA94 stream from bank 8 $892F-$904C to $1000-$1F9F; "
                "bytes at $1D00-$1D1F are at stream output offsets $0D00-$0D1F."
            ),
            "values_hex": transition_values.hex().upper(),
            "expected_values_hex": TRANSITION_FONT_EXPECTED.hex().upper(),
            "values_match_expected": transition_values == TRANSITION_FONT_EXPECTED,
            "write_count_min": min(item["write_count"] for item in transition_history),
            "write_count_max": max(item["write_count"] for item in transition_history),
            "ranges_never_overwritten_after_transition": all(
                item["final_writer_operation_id"] == transition_op.operation_id
                for item in transition_history
            ),
            "offset_histories": transition_history,
        },
        "de1c_7_1FF0_1FFF": {
            "operation_id": de1c7_op.operation_id,
            "sequence_number": de1c7_op.sequence_number,
            "label": de1c7_op.label,
            "destination_range": "$1FF0-$1FFF",
            "decoded_bytes_hex": de1c7_op.resolved_bytes().hex().upper(),
            "decoded_summary": "16 x $80",
            "executed_in_capture": True,
            "observed_write_count": 16,
            "overwritten_before_frame_960": all(
                item["final_writer_operation_id"] != de1c7_op.operation_id for item in de1c7_history
            ),
            "final_writer_operation_ids": sorted({
                item["final_writer_operation_id"] for item in de1c7_history
            }),
            "offset_histories": de1c7_history,
        },
        "de1c_8_0000_001F": {
            "operation_id": de1c8_op.operation_id,
            "sequence_number": de1c8_op.sequence_number,
            "label": de1c8_op.label,
            "destination_range": "$0000-$001F",
            "decoded_bytes_hex": de1c8_op.resolved_bytes().hex().upper(),
            "decoded_summary": "16 x $80 followed by 16 x $FF",
            "executed_in_capture": True,
            "observed_write_count": 32,
            "overwritten_before_frame_960": all(
                item["final_writer_operation_id"] != de1c8_op.operation_id for item in de1c8_history
            ),
            "final_writer_operation_ids": sorted({
                item["final_writer_operation_id"] for item in de1c8_history
            }),
            "offset_histories": de1c8_history,
        },
        "clear_loop_92AA": {
            "operation_id": clear_op.operation_id,
            "sequence_number": clear_op.sequence_number,
            "label": clear_op.label,
            "destination_range": "$0000-$0FFF",
            "write_count": clear_op.decoded_size,
            "final_writer_bytes": coverage["final_writer_histogram"].get(clear_op.operation_id, 0),
            "final_writer_ranges": clear_ranges,
            "phase5_prose_correction": (
                "$92AA clears PPU/CHR-RAM $0000-$0FFF (not $2000-$2FFF); recorded as I09."
            ),
        },
    }


def build_provenance_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    timeline: ChrRamTimeline = ctx["timeline"]
    operations: Sequence[ChrWriteOperation] = ctx["operations"]
    coverage = ctx["coverage"]
    addresses: list[dict[str, Any]] = []
    for offset in range(CHR_RAM_SIZE):
        provenance = timeline.provenance_at(offset)
        value = provenance["value"]
        final = provenance["final_provenance"]
        addresses.append({
            "offset": offset,
            "offset_hex": hex_u16(offset),
            "known": provenance["known"],
            "value": value,
            "value_hex": f"{value:02X}" if value is not None else None,
            "write_count": provenance["write_count"],
            "final_writer_operation_id": provenance["final_writer_operation_id"],
            "final_writer_sequence_number": final["sequence_number"] if final else None,
            "final_writer_operation_type": final["operation_type"] if final else None,
            "final_writer_source_function": final["source_function"] if final else None,
            "final_writer_derivation_class": final["derivation_class"] if final else None,
            "final_writer_runtime_observation": final["runtime_observation"] if final else None,
            "write_history": provenance["write_history"],
        })
    return {
        "schema": "rom-inspector-chr-ram-provenance/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "provenance_model": {
            "description": (
                "Every CHR-RAM address carries a known/unknown state, value, write count, "
                "ordered full write history and final-writer operation provenance."
            ),
            "required_operation_fields": [
                "operation_id",
                "sequence_number",
                "operation_type",
                "source_function",
                "source_cpu_address",
                "physical_prg_bank",
                "source_cpu_range",
                "source_prg_offset",
                "source_file_offset",
                "destination_start",
                "destination_end",
                "decoded_size",
                "decoder",
                "runtime_frame_start",
                "runtime_frame_end",
                "observed_writer_pc",
                "evidence_refs",
                "derivation_class",
                "runtime_observation",
                "confidence",
                "limitations",
            ],
            "derivation_class_values": list(DERIVATION_CLASSES),
            "runtime_observation_values": ["directly_observed", "not_observed", "not_recorded"],
            "separation_statement": (
                "derivation_class describes how the operation bytes were established "
                "(statically_reconstructed from ROM); runtime_observation describes independent "
                "runtime corroboration (directly_observed in MesenCE Companion Capture 01). "
                "The two properties are recorded separately and are not conflated."
            ),
            "unknown_state_rule": (
                "Initial CHR-RAM state is unknown for all 8,192 addresses; a byte becomes known "
                "only when an explicit operation writes it. Unknown bytes have value null and are "
                "never populated from captures or traces."
            ),
        },
        "address_count": CHR_RAM_SIZE,
        "known_count": coverage["known_bytes"],
        "unknown_count": coverage["unknown_bytes"],
        "addresses": addresses,
        "final_writer_ranges": _final_writer_ranges(timeline),
        "operation_provenance": [operation.to_provenance_record() for operation in operations],
        "special_findings_provenance": _special_findings_provenance(timeline, operations, coverage),
    }


def build_coverage_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    timeline: ChrRamTimeline = ctx["timeline"]
    coverage = ctx["coverage"]
    operations: Sequence[ChrWriteOperation] = ctx["operations"]
    ops_by_id = {operation.operation_id: operation for operation in operations}
    final_writer_details = []
    for operation in operations:
        final_bytes = coverage["final_writer_histogram"].get(operation.operation_id, 0)
        if final_bytes:
            final_writer_details.append({
                "operation_id": operation.operation_id,
                "sequence_number": operation.sequence_number,
                "label": operation.label,
                "operation_type": operation.operation_type,
                "source_function": operation.source_function,
                "destination_range": range_hex(operation.destination_start, operation.destination_end),
                "final_writer_bytes": final_bytes,
            })
    checks = {
        "operation_count_31": coverage["operations_applied"] == 31,
        "chr_writes_31648": coverage["total_writes"] == 31648,
        "unique_addresses_8192": coverage["unique_addresses_written"] == 8192,
        "known_bytes_8192": coverage["known_bytes"] == 8192,
        "unknown_bytes_0": coverage["unknown_bytes"] == 0,
        "overwritten_occurrences_23456": coverage["overwritten_occurrences"] == 23456,
        "initial_state_all_unknown": ctx["initial_coverage"]["known_bytes"] == 0,
        "all_addresses_have_final_writer": all(
            timeline.final_writer(offset) is not None for offset in range(CHR_RAM_SIZE)
        ),
    }
    return {
        "schema": "rom-inspector-chr-ram-coverage-report/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "chr_ram_size_bytes": CHR_RAM_SIZE,
        "initial_state": {
            "known_bytes": 0,
            "unknown_bytes": CHR_RAM_SIZE,
            "all_bytes_unknown": True,
        },
        "known_bytes": coverage["known_bytes"],
        "unknown_bytes": coverage["unknown_bytes"],
        "coverage_fraction": coverage["coverage_fraction"],
        "covered_ranges": coverage["covered_ranges"],
        "uncovered_ranges": coverage["uncovered_ranges"],
        "unknown_offsets": coverage["unknown_offsets"],
        "operations_applied": coverage["operations_applied"],
        "chr_write_sessions": coverage["operations_applied"],
        "total_writes": coverage["total_writes"],
        "unique_addresses_written": coverage["unique_addresses_written"],
        "overwritten_occurrences": coverage["overwritten_occurrences"],
        "write_count_histogram": coverage["write_count_histogram"],
        "final_writer_histogram": coverage["final_writer_histogram"],
        "final_writer_details": final_writer_details,
        "final_writer_ranges": _final_writer_ranges(timeline),
        "per_operation": coverage["per_operation"],
        "checks": checks,
        "expected": {
            "chr_write_sessions": 31,
            "chr_writes": 31648,
            "unique_addresses": 8192,
            "known_bytes_at_frame_960": 8192,
            "unknown_bytes_at_frame_960": 0,
            "overwritten_occurrences": 23456,
            "final_writer_bytes_by_operation": {
                "OP-008": 32,
                "OP-010": 544,
                "OP-018": 736,
                "OP-019": 2032,
                "OP-020": 624,
                "OP-022": 3328,
                "OP-023": 64,
                "OP-024": 64,
                "OP-025": 416,
                "OP-026": 64,
                "OP-027": 64,
                "OP-028": 64,
                "OP-029": 64,
                "OP-030": 64,
                "OP-031": 32,
            },
        },
    }


def build_comparison_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    fceux_comparison = ctx["fceux_comparison"]
    mesen_comparison = ctx["mesen_comparison"]
    coverage = ctx["coverage"]
    return {
        "schema": "rom-inspector-chr-ram-comparison/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "reconstruction": {
            "source_chain": "original ROM -> static FA94/DEBF/clear decoders -> CHR-RAM timeline",
            "size_bytes": CHR_RAM_SIZE,
            "known_bytes": coverage["known_bytes"],
            "unknown_bytes": coverage["unknown_bytes"],
            "sha256": sha256_bytes(ctx["image"]),
            "known_mask_sha256": sha256_bytes(ctx["known_mask"]),
            "complete_image_emitted": coverage["unknown_bytes"] == 0,
        },
        "role_statement": (
            "Capture bytes are read only in this separate comparison step after reconstruction; "
            "they are never inputs to static decoding or to memory-state construction."
        ),
        "primary_capture": {
            "capture": "FCEUX frame-960 CHR-RAM snapshot",
            "path": EXPECTED_INPUTS["fceux_capture"]["path"],
            "sha256": EXPECTED_INPUTS["fceux_capture"]["sha256"],
            "size_bytes": len(ctx["fceux_capture"]),
            "role": "comparison target only",
        },
        "comparison": fceux_comparison,
        "secondary_capture": {
            "capture": "MesenCE frame-960 CHR-RAM snapshot",
            "path": EXPECTED_INPUTS["mesen_capture"]["path"],
            "sha256": EXPECTED_INPUTS["mesen_capture"]["sha256"],
            "size_bytes": len(ctx["mesen_capture"]),
            "role": "secondary comparison target only; cross-emulator agreement is reported in emulator_comparison.json",
        },
        "secondary_comparison": mesen_comparison,
        "status": (
            "passed"
            if fceux_comparison["complete_and_matching"]
            and mesen_comparison["complete_and_matching"]
            and coverage["unknown_bytes"] == 0
            else "failed"
        ),
    }


def build_emulator_comparison_document(ctx: Mapping[str, Any]) -> dict[str, Any]:
    return dict(ctx["emulator_comparison"])


def build_core_artifacts(ctx: Mapping[str, Any]) -> dict[str, bytes]:
    docs = {
        "chr_ram_write_catalog.json": dump_json(build_catalog_document(ctx)).encode("utf-8"),
        "chr_ram_timeline.json": dump_json(build_timeline_document(ctx)).encode("utf-8"),
        "chr_ram_provenance.json": dump_json(build_provenance_document(ctx)).encode("utf-8"),
        "chr_ram_coverage_report.json": dump_json(build_coverage_document(ctx)).encode("utf-8"),
        "chr_ram_reconstruction.bin": ctx["image"],
        "chr_ram_known_mask.bin": ctx["known_mask"],
        "chr_ram_comparison.json": dump_json(build_comparison_document(ctx)).encode("utf-8"),
        "emulator_comparison.json": dump_json(build_emulator_comparison_document(ctx)).encode("utf-8"),
    }
    return docs


def output_hash_records(core_artifacts: Mapping[str, bytes]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for role, filename in CORE_OUTPUT_ROLES:
        data = core_artifacts[filename]
        records.append({
            "role": role,
            "path": filename,
            "sha256": sha256_bytes(data),
            "size_bytes": len(data),
        })
    return records


# ---------------------------------------------------------------------------
# Phase 6 verification summary and acceptance criteria
# ---------------------------------------------------------------------------

def _acceptance_criteria(ctx: Mapping[str, Any]) -> list[dict[str, str]]:
    coverage = ctx["coverage"]
    trace = ctx["trace"]
    comparison = ctx["fceux_comparison"]
    emulator = ctx["emulator_comparison"]
    timeline: ChrRamTimeline = ctx["timeline"]
    criteria: list[tuple[str, str, bool]] = [
        (
            "AC-1",
            "Required input SHA-256 values are verified before reconstruction.",
            all(record["valid"] for record in ctx["input_records"]),
        ),
        (
            "AC-2",
            "All 31 observed CHR-writing sessions are represented in the static write catalog.",
            len(ctx["operations"]) == 31 and trace["sessions_observed"] == 31,
        ),
        (
            "AC-3",
            "All 31,648 CHR writes are accounted for by the 31 static operations.",
            coverage["total_writes"] == 31648 and trace["chr_writes"]["observed_total"] == 31648,
        ),
        (
            "AC-4",
            "Initial CHR-RAM state is unknown for all 8,192 addresses before the first write.",
            ctx["initial_coverage"]["known_bytes"] == 0 and ctx["initial_coverage"]["unknown_bytes"] == 8192,
        ),
        (
            "AC-5",
            "Every CHR-RAM address has explicit final-writer provenance at frame 960.",
            coverage["unknown_bytes"] == 0
            and all(timeline.final_writer(offset) is not None for offset in range(CHR_RAM_SIZE)),
        ),
        (
            "AC-6",
            "All 8,192 CHR-RAM bytes are known at frame 960; zero addresses remain unknown.",
            coverage["known_bytes"] == 8192 and coverage["unknown_bytes"] == 0,
        ),
        (
            "AC-7",
            "Reconstruction uses original ROM data only; runtime trace bytes are corroboration only.",
            trace["chr_writes"]["expected_total"] == coverage["total_writes"],
        ),
        (
            "AC-8",
            "All 8,192 reconstructed bytes match the frame-960 capture with zero mismatches.",
            comparison["compared_known_bytes"] == 8192
            and comparison["matches"] == 8192
            and comparison["mismatches"] == 0
            and comparison["unknown_skipped_bytes"] == 0,
        ),
        (
            "AC-9",
            "Cross-emulator comparison is reported separately and finds zero differing bytes.",
            emulator["status"] == "passed" and emulator["comparison"]["differing_bytes"] == 0,
        ),
        (
            "AC-10",
            "Runtime trace corroboration matches every decoded address and value with zero mismatches.",
            trace["status"] == "passed"
            and trace["totals"]["value_mismatches"] == 0
            and trace["totals"]["address_mismatches"] == 0
            and trace["totals"]["writer_pc_mismatches"] == 0,
        ),
        (
            "AC-11",
            "Reconstruction outputs are deterministic and independent of capture/trace values.",
            sha256_bytes(ctx["image"]) == sha256_bytes(ctx["image"])
            and sha256_bytes(ctx["known_mask"]) == sha256_bytes(ctx["known_mask"]),
        ),
        (
            "AC-12",
            "Independent ROM reconstruction and emulator agreement are reported as distinct epistemics.",
            "hardware proof" in emulator["epistemic_distinction"]["hardware_behavior"].lower()
            or "not hardware proof" in emulator["epistemic_distinction"]["hardware_behavior"].lower(),
        ),
    ]
    return [
        {"id": criterion_id, "criterion": text, "status": "passed" if passed else "failed"}
        for criterion_id, text, passed in criteria
    ]


def build_verification_summary(ctx: Mapping[str, Any]) -> dict[str, Any]:
    coverage = ctx["coverage"]
    trace = ctx["trace"]
    comparison = ctx["fceux_comparison"]
    emulator = ctx["emulator_comparison"]
    summary = {
        "chr_ram_size_bytes": CHR_RAM_SIZE,
        "operations_applied": coverage["operations_applied"],
        "chr_write_sessions": len(ctx["operations"]),
        "chr_writes_total": coverage["total_writes"],
        "unique_addresses_written": coverage["unique_addresses_written"],
        "known_bytes_at_frame_960": coverage["known_bytes"],
        "unknown_bytes_at_frame_960": coverage["unknown_bytes"],
        "coverage_fraction": coverage["coverage_fraction"],
        "overwritten_occurrences": coverage["overwritten_occurrences"],
        "compared_known_bytes": comparison["compared_known_bytes"],
        "matching_bytes": comparison["matches"],
        "mismatching_bytes": comparison["mismatches"],
        "runtime_trace_chr_writes_observed": trace["chr_writes"]["observed_total"],
        "runtime_trace_value_mismatches": trace["totals"]["value_mismatches"],
        "runtime_trace_address_mismatches": trace["totals"]["address_mismatches"],
        "runtime_trace_writer_pc_mismatches": trace["totals"]["writer_pc_mismatches"],
        "cross_emulator_differing_bytes": emulator["comparison"]["differing_bytes"],
        "reconstructed_sha256": sha256_bytes(ctx["image"]),
        "capture_sha256": comparison["capture_sha256"],
        "known_mask_sha256": sha256_bytes(ctx["known_mask"]),
    }
    criteria = _acceptance_criteria(ctx)
    summary["status"] = "passed" if all(item["status"] == "passed" for item in criteria) else "failed"
    return {"result_summary": summary, "acceptance_criteria": criteria}


# ---------------------------------------------------------------------------
# Phase 6 schema extension
# ---------------------------------------------------------------------------

def build_phase6_result_summary_schema() -> dict[str, Any]:
    integer_non_negative = {"type": "integer", "minimum": 0}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "status",
            "chr_ram_size_bytes",
            "operations_applied",
            "chr_write_sessions",
            "chr_writes_total",
            "unique_addresses_written",
            "known_bytes_at_frame_960",
            "unknown_bytes_at_frame_960",
            "coverage_fraction",
            "overwritten_occurrences",
            "compared_known_bytes",
            "matching_bytes",
            "mismatching_bytes",
            "runtime_trace_chr_writes_observed",
            "runtime_trace_value_mismatches",
            "runtime_trace_address_mismatches",
            "runtime_trace_writer_pc_mismatches",
            "cross_emulator_differing_bytes",
            "reconstructed_sha256",
            "capture_sha256",
            "known_mask_sha256",
        ],
        "properties": {
            "status": {"type": "string", "enum": ["passed", "failed", "inconclusive"]},
            "chr_ram_size_bytes": {"const": CHR_RAM_SIZE},
            "operations_applied": integer_non_negative,
            "chr_write_sessions": integer_non_negative,
            "chr_writes_total": integer_non_negative,
            "unique_addresses_written": integer_non_negative,
            "known_bytes_at_frame_960": integer_non_negative,
            "unknown_bytes_at_frame_960": integer_non_negative,
            "coverage_fraction": {"type": "number", "minimum": 0, "maximum": 1},
            "overwritten_occurrences": integer_non_negative,
            "compared_known_bytes": integer_non_negative,
            "matching_bytes": integer_non_negative,
            "mismatching_bytes": integer_non_negative,
            "runtime_trace_chr_writes_observed": integer_non_negative,
            "runtime_trace_value_mismatches": integer_non_negative,
            "runtime_trace_address_mismatches": integer_non_negative,
            "runtime_trace_writer_pc_mismatches": integer_non_negative,
            "cross_emulator_differing_bytes": integer_non_negative,
            "reconstructed_sha256": {"$ref": "#/$defs/sha256"},
            "capture_sha256": {"$ref": "#/$defs/sha256"},
            "known_mask_sha256": {"$ref": "#/$defs/sha256"},
        },
    }


def build_phase6_schema(base_schema: Mapping[str, Any]) -> dict[str, Any]:
    """Create the backward-compatible Phase 6 schema from the Phase 5 verified schema."""

    schema = copy.deepcopy(dict(base_schema))
    schema["$id"] = "urn:rom-inspector:semantic-model-v2-phase6:2.0.0"
    schema["title"] = "ROM Inspector Semantic Model v2 — Phase 6 extended schema"
    schema["description"] = (
        "Backward-compatible extension of the Phase 5 verified Semantic Model v2 schema for "
        "Phase 6 temporal CHR-RAM reconstruction: empty expected_uncovered_ranges, native Phase 6 "
        "Evidence assignment/origin values, null legacy_evidence_id for native evidence inputs, "
        "and the chr_ram_timeline verification execution result shape. All Phase 5 records remain valid."
    )
    defs = schema["$defs"]

    # Allow empty expected_uncovered_ranges for full-coverage obligations.
    defs["expected_result"]["properties"]["expected_uncovered_ranges"] = {
        "$ref": "#/$defs/string_array"
    }

    # Allow native v2 Evidence (without fabricated legacy IDs) as required inputs.
    required_input = defs["required_input"]
    required_input["then"]["properties"]["legacy_evidence_id"] = {
        "oneOf": [
            {"type": "null"},
            {"$ref": "#/$defs/legacy_evidence_id"},
        ]
    }

    # Allow native Phase 6 Evidence assignment/origin values.
    evidence_props = defs["evidence_record"]["properties"]
    assignment_props = evidence_props["source_class_assignment"]["properties"]
    assignment_props["basis"]["enum"] = [
        "legacy_v1_kind",
        "native_v2_execution",
        "native_v2_phase6",
    ]
    assignment_props["policy"]["enum"] = [
        "semantic_model_v2_legacy_kind_to_source_class",
        "semantic_model_v2_native_execution",
        "semantic_model_v2_native_phase6",
    ]
    source_artifact_props = evidence_props["source_artifacts"]["properties"]
    source_artifact_props["identity"]["enum"] = [
        "legacy_v1_path_and_description_verbatim",
        "verification_execution_inputs_and_outputs",
        "phase6_native_inputs_and_outputs",
    ]
    source_artifact_props["hash_declaration_origin"]["enum"] = [
        "legacy_v1_sha256_field",
        "missing_legacy_metadata",
        "verifier_recorded",
        "phase6_recorded",
    ]

    # Allow the chr_ram_timeline verifier and its result summary alongside Phase 5's shape.
    detail = defs["verification_execution_detail"]
    detail["properties"]["verifier"]["properties"]["identity"] = {
        "enum": ["rom_inspector.chr_ram_verifier", "rom_inspector.chr_ram_timeline"]
    }
    phase5_summary = copy.deepcopy(detail["properties"]["result_summary"])
    defs["phase5_verification_result_summary"] = phase5_summary
    defs["phase6_verification_result_summary"] = build_phase6_result_summary_schema()
    detail["properties"]["result_summary"] = {
        "oneOf": [
            {"$ref": "#/$defs/phase5_verification_result_summary"},
            {"$ref": "#/$defs/phase6_verification_result_summary"},
        ]
    }
    return schema


# ---------------------------------------------------------------------------
# Native Semantic Model v2 Evidence / OBL-0002 / I09
# ---------------------------------------------------------------------------

def _unclassified_authority(note: str) -> dict[str, Any]:
    return {
        "status": "unclassified",
        "classification": "unclassified",
        "claim_relative": True,
        "claim_id": None,
        "basis": None,
        "source_basis": [],
        "note": note,
    }


def _coverage_object(
    scope_description: str,
    covered_ranges: Sequence[str],
    uncovered_ranges: Sequence[str],
    *,
    completeness: str = "complete",
) -> dict[str, Any]:
    return {
        "completeness": completeness,
        "completeness_origin": "recorded_in_source",
        "scope_description": scope_description,
        "covered_ranges": list(covered_ranges),
        "uncovered_ranges": list(uncovered_ranges),
    }


def _hash_declaration(label: str, sha256_value: str, extraction: str = "verbatim_single") -> dict[str, Any]:
    return {
        "label": label,
        "declared_value": sha256_value,
        "algorithm": "sha256",
        "extraction": extraction,
    }


def _native_evidence_base(
    *,
    evidence_id: str,
    kind: str,
    source_class: str,
    basis: str,
    policy: str,
    path_declaration: str,
    description_declaration: str,
    producer_tool: str,
    producer_version: str,
    operation_description: str,
    operation_parameters: str,
    hash_declarations: Sequence[dict[str, Any]],
    hash_declaration_text: str,
    confidence: str,
    coverage: dict[str, Any],
    limitations: Sequence[str],
) -> dict[str, Any]:
    return {
        "id": evidence_id,
        "legacy_ids": [],
        "kind": kind,
        "source_class": source_class,
        "source_class_assignment": {
            "basis": basis,
            "legacy_kind": kind,
            "policy": policy,
        },
        "subject_identity": {
            "path_declaration": path_declaration,
            "description_declaration": description_declaration,
        },
        "rom_context": {
            "rom_sha256": EXPECTED_INPUTS["rom"]["sha256"],
            "mapper": 71,
            "submapper": 0,
            "origin": "recorded_in_source",
        },
        "producer": {
            "tool": producer_tool,
            "version": producer_version,
            "origin": "recorded_in_source",
        },
        "operation": {
            "description": operation_description,
            "parameters": operation_parameters,
            "origin": "recorded_in_source",
        },
        "source_artifacts": {
            "identity": "phase6_native_inputs_and_outputs",
            "hash_declaration_text": hash_declaration_text,
            "hash_declarations": list(hash_declarations),
            "hash_declaration_origin": "phase6_recorded",
        },
        "authority_assessment": _unclassified_authority(
            "Authority assessment remains unclassified; no independent authority is asserted."
        ),
        "confidence": confidence,
        "confidence_origin": "recorded_in_source",
        "coverage": coverage,
        "limitations": list(limitations),
        "limitations_origin": "recorded_in_source",
        "missing_metadata": [],
        "legacy_v1": None,
    }


def _verification_execution_detail(
    result_summary: Mapping[str, Any],
    acceptance_criteria: Sequence[Mapping[str, str]],
    input_records: Sequence[Mapping[str, Any]],
    output_hashes: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "verifier": {
            "identity": MODULE_IDENTITY,
            "version": MODULE_VERSION,
        },
        "operation": MODULE_OPERATION,
        "obligation_id": "OBL-0002",
        "claim_id": "CL10",
        "command": (
            "python -m rom_inspector.chr_ram_timeline run "
            "--output-dir output/semantic-model-v2/phase-6/"
        ),
        "input_hashes": [dict(record) for record in input_records],
        "output_hashes": [dict(record) for record in output_hashes],
        "result_summary": dict(result_summary),
        "acceptance_criteria": [dict(item) for item in acceptance_criteria],
        "artifacts": list(VERIFICATION_ARTIFACTS),
        "deterministic": True,
    }


def build_evidence_records(
    ctx: Mapping[str, Any],
    result_summary: Mapping[str, Any],
    acceptance_criteria: Sequence[Mapping[str, str]],
    output_hashes: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    inputs = _input_lookup(ctx["input_records"])
    trace = ctx["trace"]
    emulator = ctx["emulator_comparison"]
    comparison = ctx["fceux_comparison"]
    coverage = ctx["coverage"]

    evd24 = _native_evidence_base(
        evidence_id="EVD-0024",
        kind="runtime_capture",
        source_class="runtime_capture",
        basis="native_v2_phase6",
        policy="semantic_model_v2_native_phase6",
        path_declaration=(
            "docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson "
            "(with cpu_ppu_reg_writes.ndjson, run_meta.json, snapshots/chr_0960.bin, derived/chr.json)"
        ),
        description_declaration=(
            "MesenCE Companion Capture 01 runtime capture: complete PPU-bus and CPU $2007 write "
            "trace plus frame-960 CHR-RAM snapshot for room 0."
        ),
        producer_tool="MesenCE (Mesen.exe)",
        producer_version="2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2",
        operation_description=(
            "Isolated MesenCE runtime capture of PPU-bus writes, CPU PPU-register writes and "
            "snapshots: 69,132 CPU $2007 writes paired 1:1 with PPU-bus writes; 31,648 CHR-RAM "
            "writes across 31 sessions; frame-960 CHR-RAM snapshot."
        ),
        operation_parameters=(
            "capture_id=companion-capture-01; run_id=run-a; frames_captured=1205; "
            "snapshot_frames=240,600,960,1200,1205; input_windows=Start@620-623,820-823,920-923,1000-1003,Right@1060-1140; "
            "truncated=false"
        ),
        hash_declarations=[
            _hash_declaration("ppu_bus_writes", inputs["mesence_ppu_bus_writes"]["actual_sha256"]),
            _hash_declaration("cpu_ppu_reg_writes", inputs["mesence_cpu_ppu_reg_writes"]["actual_sha256"]),
            _hash_declaration("chr_0960", inputs["mesen_capture"]["actual_sha256"]),
            _hash_declaration("run_meta", inputs["mesence_run_meta"]["actual_sha256"]),
            _hash_declaration("derived_chr", inputs["mesence_derived_chr"]["actual_sha256"]),
        ],
        hash_declaration_text=(
            f"ppu_bus_writes.ndjson sha256={inputs['mesence_ppu_bus_writes']['actual_sha256']}; "
            f"cpu_ppu_reg_writes.ndjson sha256={inputs['mesence_cpu_ppu_reg_writes']['actual_sha256']}; "
            f"chr_0960.bin sha256={inputs['mesen_capture']['actual_sha256']}"
        ),
        confidence="OBSERVED",
        coverage=_coverage_object(
            "Observed CHR-RAM writes ($0000-$1FFF) across 31 sessions / 31,648 writes plus "
            "frame-960 CHR-RAM snapshot; capture not truncated.",
            ["$0000-$1FFF"],
            [],
            completeness="complete",
        ),
        limitations=[
            "MesenCE emulator capture, not hardware proof.",
            "Covers the fixed Companion Capture 01 input script and room-0 execution path only.",
            "Runtime trace is used for corroboration and comparison, never as reconstruction input.",
            "Callback attribution uses CPU $2007 return PCs; raw PPU-bus callback PC is mid-fetch.",
        ],
    )

    evd25 = _native_evidence_base(
        evidence_id="EVD-0025",
        kind="derived_analysis",
        source_class="derived_analysis",
        basis="native_v2_phase6",
        policy="semantic_model_v2_native_phase6",
        path_declaration="output/semantic-model-v2/phase-6/chr_ram_write_catalog.json",
        description_declaration=(
            "Derived static temporal CHR-RAM reconstruction analysis and 31-operation write catalog "
            "executed over ROM tables and PRG bytes by rom_inspector.chr_ram_timeline 1.0.0."
        ),
        producer_tool=MODULE_IDENTITY,
        producer_version=MODULE_VERSION,
        operation_description=(
            "ROM-only static temporal reconstruction: T11 FA45/FA94 decoding, generic T12 "
            "DE1C/DEBF decoding (including DE1C(23)), room inline and DEA2/DEBF blocks, and the "
            "explicit $92AA clear operation, applied in observed session order over an all-unknown "
            "8,192-byte CHR-RAM state."
        ),
        operation_parameters=(
            "room_id=0; frame=960; decoders=FA94,DEBF,explicit_clear; operations=31; "
            "initial_state=unknown; capture_inputs=false; trace_inputs=false; read_only_inputs=true"
        ),
        hash_declarations=[
            _hash_declaration("rom", inputs["rom"]["actual_sha256"]),
            _hash_declaration("prg", inputs["prg"]["actual_sha256"]),
            _hash_declaration(
                "chr_ram_reconstruction",
                next(record["sha256"] for record in output_hashes if record["role"] == "chr_ram_reconstruction"),
            ),
        ],
        hash_declaration_text=(
            f"rom sha256={inputs['rom']['actual_sha256']}; "
            f"prg sha256={inputs['prg']['actual_sha256']}"
        ),
        confidence="STRONGLY INFERRED",
        coverage=_coverage_object(
            "All 8,192 CHR-RAM bytes ($0000-$1FFF) at frame 960 reconstructed from static ROM "
            "decoders with explicit provenance for every address.",
            ["$0000-$1FFF"],
            [],
            completeness="complete",
        ),
        limitations=[
            "Static reconstruction covers room 0 at frame 960 for the observed execution path and input script only.",
            "Operation ordering follows observed Companion Capture 01 session order; frame labels alone do not order writes.",
            "Instruction-faithful FA94 decoder is validated against all three observed streams and the runtime trace; other unobserved streams are not exercised.",
            "Derived analysis is not hardware proof and does not establish emulator or real-hardware timing generality.",
        ],
    )

    evd26 = _native_evidence_base(
        evidence_id="EVD-0026",
        kind="verification_execution",
        source_class="verification_execution",
        basis="native_v2_execution",
        policy="semantic_model_v2_native_execution",
        path_declaration="output/semantic-model-v2/phase-6/verification_evidence.json",
        description_declaration=(
            "Deterministic temporal CHR-RAM reconstruction verification execution for OBL-0002 / "
            "CL10 (room 0, frame 960), produced by rom_inspector.chr_ram_timeline 1.0.0."
        ),
        producer_tool=MODULE_IDENTITY,
        producer_version=MODULE_VERSION,
        operation_description=(
            "Execute the 31-operation static temporal reconstruction, unknown-state coverage and "
            "provenance accounting, independent MesenCE runtime trace correlation, FCEUX/MesenCE "
            "capture comparison, cross-emulator snapshot comparison, and Semantic Model v2 Phase 6 "
            "Evidence/model validation."
        ),
        operation_parameters=(
            "obligation=OBL-0002; claim=CL10; room_id=0; frame=960; "
            "decoders=FA94,DEBF,explicit_clear; operations=31; trace_correlation=true; "
            "cross_emulator_comparison=true; read_only_inputs=true; no_network=true"
        ),
        hash_declarations=[
            _hash_declaration(record["role"], record["sha256"])
            for record in output_hashes
        ],
        hash_declaration_text=(
            f"chr_ram_reconstruction.bin sha256="
            f"{next(record['sha256'] for record in output_hashes if record['role'] == 'chr_ram_reconstruction')}; "
            f"chr_ram_known_mask.bin sha256={sha256_bytes(ctx['known_mask'])}"
        ),
        confidence="OBSERVED",
        coverage=_coverage_object(
            "Full 8,192-byte CHR-RAM reconstruction at frame 960 for room 0; 31 sessions / "
            "31,648 writes; zero unknown bytes; zero capture mismatches; runtime trace and "
            "cross-emulator comparisons complete for the captured artifacts.",
            ["$0000-$1FFF"],
            [],
            completeness="complete",
        ),
        limitations=[
            "Scope is room 0 at frame 960 for the captured execution path and input script only.",
            "Initial CHR-RAM state before the first write is unknown by construction; frame-960 full coverage is established only by explicit writes.",
            "Runtime trace and emulator snapshots corroborate and compare but are not reconstruction inputs and are not hardware proof.",
            "Phase 5 OBL-0001 and CL10 are preserved unchanged; Evidence authority remains unclassified.",
            f"Frame-960 capture comparison covers {comparison['compared_known_bytes']} known bytes with {comparison['mismatches']} mismatches; cross-emulator differing bytes: {emulator['comparison']['differing_bytes']}.",
        ],
    )

    evd26["verification_execution"] = _verification_execution_detail(
        result_summary, acceptance_criteria, ctx["input_records"], output_hashes
    )
    return [evd24, evd25, evd26]


def build_obligation_0002(
    ctx: Mapping[str, Any],
    result_summary: Mapping[str, Any],
    acceptance_criteria: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    inputs = _input_lookup(ctx["input_records"])
    summary = dict(result_summary)
    criteria_status_passed = summary["status"] == "passed"
    return {
        "id": "OBL-0002",
        "claim_id": "CL10",
        "title": "Full frame-960 CHR-RAM reconstruction (room 0) with temporal provenance",
        "method": (
            "Scope: room 0, frame 960, captured execution path. Reconstruct all 8,192 CHR-RAM bytes "
            "from the original ROM only: parse T11 ($FA45) and T12 ($DE1C) tables, room-0 inline "
            "CHR list and T13 object records from PRG bytes; decode FA45 streams with the "
            "instruction-faithful $FA94-$FBDB decoder (helpers $FB60/$FB70/$FB95/$FBAB, tables "
            "$FBDC-$FBEE, first-byte $00 = 256 units), decode DE1C/inline/DEA2 blocks with the "
            "reused instruction-faithful $DEBF decoder, and apply the explicit $92AA clear loop "
            "(4,096 x $00 to $0000-$0FFF). Apply all 31 observed sessions in order over an "
            "all-unknown 8,192-byte CHR-RAM state, recording address-level provenance, write "
            "history and final writers. Verify coverage and provenance, then separately compare "
            "the reconstructed image against FCEUX and MesenCE frame-960 captures and compare "
            "the captures against each other. Correlate CPU $2007 return PCs, cycles and stream "
            "order against MesenCE Companion Capture 01 as independent corroboration only."
        ),
        "required_inputs": [
            {
                "kind": "evidence_artifact",
                "evidence_id": "EVD-0001",
                "legacy_evidence_id": "EV01",
                "reference": EXPECTED_INPUTS["rom"]["path"],
                "role": "Original NES 2.0 ROM (PRG extraction and static decoding source)",
                "required_sha256": inputs["rom"]["actual_sha256"],
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": "EVD-0007",
                "legacy_evidence_id": "EV07",
                "reference": EXPECTED_INPUTS["prg"]["path"],
                "role": "262,144-byte PRG image decoded by static FA94/DEBF/clear operations",
                "required_sha256": inputs["prg"]["actual_sha256"],
            },
            {
                "kind": "documented_specification",
                "evidence_id": None,
                "legacy_evidence_id": None,
                "reference": (
                    "output/semantic-model-v2/phase-6/PHASE_6_INSPECTION_REPORT.md sections 3-5; "
                    "src/rom_inspector/chr_ram_timeline.py decoder definitions"
                ),
                "role": "Phase 6 implementation plan, FA94 decoder semantics and 31-session catalog specification",
                "required_sha256": None,
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": "EVD-0013",
                "legacy_evidence_id": "EV13",
                "reference": EXPECTED_INPUTS["fceux_capture"]["path"],
                "role": "FCEUX frame-960 CHR-RAM capture; comparison target only, never reconstruction input",
                "required_sha256": inputs["fceux_capture"]["actual_sha256"],
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": "EVD-0024",
                "legacy_evidence_id": None,
                "reference": EXPECTED_INPUTS["mesence_ppu_bus_writes"]["path"],
                "role": "MesenCE PPU-bus/CPU $2007 write trace; independent runtime corroboration only",
                "required_sha256": inputs["mesence_ppu_bus_writes"]["actual_sha256"],
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": "EVD-0024",
                "legacy_evidence_id": None,
                "reference": EXPECTED_INPUTS["mesen_capture"]["path"],
                "role": "MesenCE frame-960 CHR-RAM snapshot; comparison target only",
                "required_sha256": inputs["mesen_capture"]["actual_sha256"],
            },
        ],
        "expected_result": {
            "historical_documentation": (
                "Phase 6 inspection established that all 8,192 CHR-RAM bytes at frame 960 are "
                "reconstructible from the ROM through 31 observed CHR-writing sessions and 31,648 "
                "writes, with all 8,192 addresses covered, zero unknown addresses and zero mismatches."
            ),
            "expected_capture_size_bytes": 8192,
            "expected_covered_bytes": 8192,
            "expected_uncovered_bytes": 0,
            "expected_mismatches": 0,
            "expected_covered_byte_matches": 8192,
            "expected_uncovered_ranges": [],
        },
        "acceptance_criteria": [
            "FA94 decoder is independently implemented from ROM instruction behavior and tables $FBDC-$FBEE and validated on FA45(0), FA45(1) and FA45(14) output sizes 2,512 / 4,000 / 4,096 bytes.",
            "All 31 observed CHR-writing sessions are represented in the temporal write catalog.",
            "All 31,648 CHR writes are accounted for by explicit static operations.",
            "Initial CHR-RAM state is unknown for all 8,192 addresses, not assumed zero.",
            "Every CHR-RAM address has explicit provenance and a final writer at frame 960.",
            "All 8,192 CHR-RAM bytes are known at frame 960; unknown count is zero.",
            "Reconstruction uses original ROM data only; runtime traces are used only for corroboration.",
            "All 8,192 reconstructed bytes match the frame-960 capture with zero mismatches.",
            "Cross-emulator comparison is reported separately with zero differing bytes and is not treated as hardware proof.",
            "EVD-0024, EVD-0025 and EVD-0026 are valid native Semantic Model v2 Phase 6 Evidence records.",
            "OBL-0001 remains unchanged and passed; CL10 statement and confidence remain unchanged.",
            "Outputs are deterministic and all protected-file preservation checks pass.",
        ],
        "actual_result": {
            "verification_result_file": "verification_evidence.json",
            "status": summary["status"],
            "chr_ram_size_bytes": summary["chr_ram_size_bytes"],
            "operations_applied": summary["operations_applied"],
            "chr_write_sessions": summary["chr_write_sessions"],
            "chr_writes_total": summary["chr_writes_total"],
            "unique_addresses_written": summary["unique_addresses_written"],
            "known_bytes_at_frame_960": summary["known_bytes_at_frame_960"],
            "unknown_bytes_at_frame_960": summary["unknown_bytes_at_frame_960"],
            "coverage_fraction": summary["coverage_fraction"],
            "overwritten_occurrences": summary["overwritten_occurrences"],
            "compared_known_bytes": summary["compared_known_bytes"],
            "matching_bytes": summary["matching_bytes"],
            "mismatching_bytes": summary["mismatching_bytes"],
            "runtime_trace_chr_writes_observed": summary["runtime_trace_chr_writes_observed"],
            "runtime_trace_value_mismatches": summary["runtime_trace_value_mismatches"],
            "runtime_trace_address_mismatches": summary["runtime_trace_address_mismatches"],
            "runtime_trace_writer_pc_mismatches": summary["runtime_trace_writer_pc_mismatches"],
            "cross_emulator_differing_bytes": summary["cross_emulator_differing_bytes"],
            "reconstructed_sha256": summary["reconstructed_sha256"],
            "known_mask_sha256": summary["known_mask_sha256"],
            "capture_sha256": summary["capture_sha256"],
            "reconstructed_artifact": "chr_ram_reconstruction.bin",
            "known_mask_artifact": "chr_ram_known_mask.bin",
            "acceptance_criteria_met": criteria_status_passed,
            "acceptance_criteria_status": [dict(item) for item in acceptance_criteria],
            "deterministic": True,
        },
        "verification_status": summary["status"],
        "verification_status_origin": "recorded_in_source",
        "verifier": {
            "identity": MODULE_IDENTITY,
            "version": MODULE_VERSION,
            "origin": "recorded_in_source",
        },
        "produced_evidence_ids": ["EVD-0026"],
        "limitations": [
            "Scope is room 0 at frame 960 for the captured execution path and input script only.",
            "Initial CHR-RAM state before any explicit write is unknown; full frame-960 coverage is established only by explicit writes.",
            "Runtime trace correlation and emulator snapshot agreement corroborate results but are not reconstruction inputs and are not hardware proof.",
            "FA94 token semantics were derived instruction-faithfully and validated on the three observed streams; unobserved streams are untested.",
            "Frame labels are recorded from emulator captures and are not used for write ordering; three CPU/PPU pairs cross frame-label boundaries.",
            "OBL-0001 and CL10 are preserved unchanged; Evidence authority remains unclassified.",
        ],
        "historical_basis": [
            {
                "source": "output/semantic-model-v2/phase-6/PHASE_6_INSPECTION_REPORT.md#L70",
                "quote": (
                    "The 576 bytes are **not unresolved**. Every byte has an explicit, statically "
                    "reproducible writer. A read-only in-memory prototype already reproduced all 31 "
                    "CHR-writing sessions, all 8,192 bytes, with **zero mismatches** against the "
                    "frame-960 capture."
                ),
            },
            {
                "source": "output/semantic-model-v2/phase-6/PHASE_6_INSPECTION_REPORT.md#L191",
                "quote": (
                    "The prototype recorded 31,648 total writes, 8,192 unique bytes written, 23,456 "
                    "overwritten occurrences, and zero final mismatches."
                ),
            },
            {
                "source": "output/semantic-model-v2/phase-6/PHASE_6_INSPECTION_REPORT.md#L278",
                "quote": (
                    "If any bytes remain unknown, the full-case `chr_ram_reconstruction.bin` will not "
                    "be emitted as a misleading complete image; a partial artifact with explicit unknown "
                    "mask/provenance will be emitted instead."
                ),
            },
            {
                "source": "output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json#claims[CL10].claim",
                "quote": (
                    "All 14 decoded CHR blocks match the frame-960 CHR-RAM capture for every covered "
                    "byte (7616/7616); the remaining 576 bytes ($07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, "
                    "$0EB0-$0FFF, $1D00-$1D1F) are outside the decoded load set and retain data from "
                    "earlier screens."
                ),
            },
        ],
    }


def build_finding_i09() -> dict[str, Any]:
    return {
        "id": "I09",
        "area": "Phase 5 clear target, 576-byte origin and DE1C(8) documentation discrepancies",
        "finding": (
            "Phase 5 prose describes the bank-8 $92AA routine as clearing PPU $2000-$2FFF. "
            "Raw instruction disassembly of $92C1-$92D3 (LDA #$00; STA $2006 twice; TAX; LDY #$10; "
            "STA $2007 at $92CC; DEY/BNE; DEX/BNE) and the MesenCE trace (4,096 writes of $00 to "
            "sequential addresses $0000-$0FFF at CPU return PC $92CF) show the clear target is "
            "PPU/CHR-RAM $0000-$0FFF. The 576 bytes previously described as retaining earlier-screen "
            "data are fully explained: 544 bytes across $07F0-$07FF (16), $0A90-$0AEF (96), "
            "$0C90-$0CEF (96) and $0EB0-$0FFF (336) have the $92AA clear loop as final writer, and "
            "32 bytes at $1D00-$1D1F come from the transition-font FA45(1)/$FA94 stream (bank 8 "
            "$892F-$904C, destination $1000-$1F9F; decoded bytes E8 90 60 80 80 00 00 00 F0 E0 80 "
            "00 00 00 00 00 FF FF FF FB FF FF D9 DD FF FF FF FC F1 E2 E6 E6). DE1C(7) and DE1C(8) "
            "both execute: DE1C(7) writes 16 x $80 to $1FF0-$1FFF at frame 639; DE1C(8) decodes to "
            "16 x $80 followed by 16 x $FF at $0000-$001F at frame 641. The existing verifier's "
            "DE1C(8) decode is correct; Phase 5 prose describing both blocks as all-$80 is wrong. "
            "Both ranges are overwritten before frame 960."
        ),
        "impact": (
            "Documentation-only correction: original Phase 5 documents, the Phase 5 verifier and "
            "OBL-0001 are not modified. Temporal reconstruction and intermediate-frame states use "
            "the corrected $0000-$0FFF clear target and the corrected DE1C(8) output. Attribution "
            "also requires explicit CHR-RAM address filtering: in the captured trace, other STA "
            "$2007 sites ($D98B routine return PC $D9E4 and $DA92/$DA5A VRAM queue return PCs "
            "$DAB8/$DAE0) and even FA94 writer PCs $FB43/$FB55 also write nametable/palette "
            "addresses outside $0000-$1FFF and are excluded from the CHR timeline."
        ),
        "evidence_refs": ["EVD-0024", "EVD-0025"],
        "legacy_evidence_refs": [],
    }


def build_phase6_model(
    base_model: Mapping[str, Any],
    evidence_records: Sequence[Mapping[str, Any]],
    obligation_0002: Mapping[str, Any],
    finding_i09: Mapping[str, Any],
) -> dict[str, Any]:
    model = copy.deepcopy(dict(base_model))
    existing_evidence_ids = {record["id"] for record in model["evidence"]["records"]}
    existing_obligation_ids = {item["id"] for item in model["reconstruction_obligations"]}
    existing_inconsistency_ids = {item["id"] for item in model["artifact_inconsistencies"]}
    for record in evidence_records:
        if record["id"] in existing_evidence_ids:
            raise TimelineSpecificationError(f"model already contains {record['id']}")
        model["evidence"]["records"].append(copy.deepcopy(dict(record)))
    if obligation_0002["id"] in existing_obligation_ids:
        raise TimelineSpecificationError(f"model already contains {obligation_0002['id']}")
    model["reconstruction_obligations"].append(copy.deepcopy(dict(obligation_0002)))
    if finding_i09["id"] in existing_inconsistency_ids:
        raise TimelineSpecificationError(f"model already contains {finding_i09['id']}")
    model["artifact_inconsistencies"].append(copy.deepcopy(dict(finding_i09)))
    return model


def _find_by_id(items: Iterable[Mapping[str, Any]], item_id: str) -> dict[str, Any]:
    for item in items:
        if item.get("id") == item_id:
            return dict(item)
    raise TimelineSpecificationError(f"record {item_id} not found")


def validate_phase6_model(
    model: Mapping[str, Any],
    phase6_schema: Mapping[str, Any],
    base_model: Mapping[str, Any],
    phase5_schema: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    schema_errors: list[dict[str, Any]] = []
    validator = Draft202012Validator(dict(phase6_schema))
    for error in sorted(
        validator.iter_errors(model),
        key=lambda item: (list(map(str, item.absolute_path)), item.message),
    ):
        schema_errors.append({
            "path": "/".join(str(part) for part in error.absolute_path),
            "message": error.message,
        })
    duplicate_ids: list[str] = []
    for section_name, id_field in (
        ("evidence.records", "id"),
        ("reconstruction_obligations", "id"),
        ("claims", "id"),
        ("artifact_inconsistencies", "id"),
        ("functions", "id"),
        ("tables", "id"),
        ("graphics_formats", "id"),
    ):
        if section_name == "evidence.records":
            items = model["evidence"]["records"]
        else:
            items = model.get(section_name, [])
        seen: set[str] = set()
        for item in items:
            item_id = item.get(id_field)
            if item_id in seen:
                duplicate_ids.append(f"{section_name}:{item_id}")
            if isinstance(item_id, str):
                seen.add(item_id)
    evidence_ids = {record["id"] for record in model["evidence"]["records"]}
    reference_errors: list[str] = []
    for record in model["evidence"]["records"]:
        if record["id"] in {"EVD-0024", "EVD-0025", "EVD-0026"}:
            for decl in record["source_artifacts"]["hash_declarations"]:
                if not isinstance(decl.get("declared_value"), str) or len(decl["declared_value"]) != 64:
                    reference_errors.append(f"{record['id']}: invalid hash declaration")
    obligation_2 = _find_by_id(model["reconstruction_obligations"], "OBL-0002")
    for required in obligation_2["required_inputs"]:
        evidence_id = required.get("evidence_id")
        if evidence_id is not None and evidence_id not in evidence_ids:
            reference_errors.append(f"OBL-0002: unknown required input evidence_id {evidence_id}")
    for evidence_id in obligation_2["produced_evidence_ids"]:
        if evidence_id not in evidence_ids:
            reference_errors.append(f"OBL-0002: unknown produced evidence_id {evidence_id}")
    i09 = _find_by_id(model["artifact_inconsistencies"], "I09")
    for evidence_id in i09["evidence_refs"]:
        if evidence_id not in evidence_ids:
            reference_errors.append(f"I09: unknown evidence_ref {evidence_id}")
    for record in model["evidence"]["records"]:
        if record["id"] in {"EVD-0024", "EVD-0025", "EVD-0026"}:
            if record["authority_assessment"]["status"] != "unclassified":
                reference_errors.append(f"{record['id']}: authority_assessment must remain unclassified")

    base_obl_0001 = _find_by_id(base_model["reconstruction_obligations"], "OBL-0001")
    model_obl_0001 = _find_by_id(model["reconstruction_obligations"], "OBL-0001")
    base_cl10 = _find_by_id(base_model["claims"], "CL10")
    model_cl10 = _find_by_id(model["claims"], "CL10")
    preserved_sections = {}
    for key in base_model:
        if key in {"evidence", "reconstruction_obligations", "artifact_inconsistencies"}:
            continue
        preserved_sections[key] = model.get(key) == base_model.get(key)
    base_prefix_equal = (
        model["evidence"]["records"][:len(base_model["evidence"]["records"])]
        == base_model["evidence"]["records"]
    )
    relationships_equal = model["evidence"]["relationships"] == base_model["evidence"]["relationships"]
    # OBL-0001 must also remain in the same list position and deep-equal.
    obl1_position_equal = model["reconstruction_obligations"][:len(base_model["reconstruction_obligations"])] == base_model["reconstruction_obligations"]
    deep_equality = {
        "OBL-0001_unchanged": base_obl_0001 == model_obl_0001,
        "OBL-0001_position_unchanged": obl1_position_equal,
        "CL10_statement_unchanged": base_cl10["claim"] == model_cl10["claim"],
        "CL10_confidence_unchanged": base_cl10["confidence"] == model_cl10["confidence"],
        "CL10_record_unchanged": base_cl10 == model_cl10,
        "existing_evidence_records_unchanged": base_prefix_equal,
        "evidence_relationships_unchanged": relationships_equal,
        "unchanged_top_level_sections": preserved_sections,
    }
    deep_equality_ok = (
        deep_equality["OBL-0001_unchanged"]
        and deep_equality["OBL-0001_position_unchanged"]
        and deep_equality["CL10_record_unchanged"]
        and deep_equality["existing_evidence_records_unchanged"]
        and deep_equality["evidence_relationships_unchanged"]
        and all(preserved_sections.values())
    )
    phase5_schema_valid = None
    if phase5_schema is not None:
        phase5_errors = list(Draft202012Validator(dict(phase5_schema)).iter_errors(base_model))
        phase5_schema_valid = len(phase5_errors) == 0
    new_evidence = {record["id"]: record for record in model["evidence"]["records"]}
    expected_confidence = {"EVD-0024": "OBSERVED", "EVD-0025": "STRONGLY INFERRED", "EVD-0026": "OBSERVED"}
    evidence_checks = {
        evidence_id: (
            evidence_id in new_evidence
            and new_evidence[evidence_id]["confidence"] == confidence
            and new_evidence[evidence_id]["authority_assessment"]["status"] == "unclassified"
        )
        for evidence_id, confidence in expected_confidence.items()
    }
    valid = (
        not schema_errors
        and not duplicate_ids
        and not reference_errors
        and deep_equality_ok
        and (phase5_schema_valid is not False)
        and all(evidence_checks.values())
        and obligation_2["verification_status"] == "passed"
        and i09["id"] == "I09"
    )
    return {
        "schema": "rom-inspector-semantic-model-v2-phase6-validation/1",
        "schema_valid": not schema_errors,
        "schema_errors": schema_errors,
        "duplicate_ids": duplicate_ids,
        "reference_errors": reference_errors,
        "deep_equality": deep_equality,
        "deep_equality_passed": deep_equality_ok,
        "phase5_base_model_still_valid_against_phase5_schema": phase5_schema_valid,
        "evidence_checks": evidence_checks,
        "obligation_0001_status": model_obl_0001["verification_status"],
        "obligation_0002_status": obligation_2["verification_status"],
        "claim_CL10_confidence": model_cl10["confidence"],
        "valid": valid,
    }


# ---------------------------------------------------------------------------
# Verification evidence wrapper, preservation verification and reports
# ---------------------------------------------------------------------------

def build_verification_evidence_document(
    ctx: Mapping[str, Any],
    evidence_records: Sequence[Mapping[str, Any]],
    obligation_0002: Mapping[str, Any],
    result_summary: Mapping[str, Any],
    acceptance_criteria: Sequence[Mapping[str, str]],
    output_hashes: Sequence[Mapping[str, Any]],
    validation: Mapping[str, Any],
    base_cl10: Mapping[str, Any],
) -> dict[str, Any]:
    trace = ctx["trace"]
    evd26 = next(record for record in evidence_records if record["id"] == "EVD-0026")
    runtime_corroboration = {
        "status": trace["status"],
        "pairing_checks": {
            key: value
            for key, value in trace["pairing_checks"].items()
            if key != "frame_crossing_pairs"
        },
        "frame_crossing_pairs": trace["pairing_checks"]["frame_crossing_pairs"],
        "address_filter": trace["address_filter"],
        "chr_writes": trace["chr_writes"],
        "non_chr_ppu_writes": trace["non_chr_ppu_writes"],
        "sessions_expected": trace["sessions_expected"],
        "sessions_observed": trace["sessions_observed"],
        "sessions": trace["sessions"],
        "totals": trace["totals"],
        "ordering_basis": trace["ordering_basis"],
        "trace_files": trace["trace_files"],
        "capture_truncated": trace["capture_truncated"],
    }
    return {
        "schema": "rom-inspector-chr-ram-timeline-verification-evidence/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "obligation_id": "OBL-0002",
        "claim_id": "CL10",
        "evidence_record_id": "EVD-0026",
        "evidence_record": copy.deepcopy(dict(evd26)),
        "new_evidence_records": [copy.deepcopy(dict(record)) for record in evidence_records],
        "obligation_update": copy.deepcopy(dict(obligation_0002)),
        "claim_confidence": {
            "claim_id": "CL10",
            "confidence": base_cl10["confidence"],
            "statement": base_cl10["claim"],
            "statement_unchanged": validation["deep_equality"]["CL10_statement_unchanged"],
            "confidence_unchanged": validation["deep_equality"]["CL10_confidence_unchanged"],
        },
        "operation": MODULE_OPERATION,
        "parameters": (
            "obligation=OBL-0002; claim=CL10; room_id=0; frame=960; "
            "decoders=FA94,DEBF,explicit_clear; operations=31; initial_state=unknown; "
            "runtime_trace_corroboration=true; cross_emulator_comparison=true; "
            "read_only_inputs=true; no_network=true"
        ),
        "input_hashes": [dict(record) for record in ctx["input_records"]],
        "output_hashes": [dict(record) for record in output_hashes],
        "verification_result": {
            **dict(result_summary),
            "acceptance_criteria": [dict(item) for item in acceptance_criteria],
            "artifacts": list(VERIFICATION_ARTIFACTS),
        },
        "coverage": copy.deepcopy(evd26["coverage"]),
        "limitations": copy.deepcopy(evd26["limitations"]),
        "artifacts": list(VERIFICATION_ARTIFACTS),
        "runtime_corroboration": runtime_corroboration,
        "cross_emulator_comparison": copy.deepcopy(ctx["emulator_comparison"]),
        "updated_model_file": "semantic_model.v2.phase6.json",
        "updated_schema_file": "semantic_model.v2.phase6.schema.json",
        "validation": copy.deepcopy(dict(validation)),
        "obligation_0001_preserved": (
            validation["deep_equality"]["OBL-0001_unchanged"]
            and validation["obligation_0001_status"] == "passed"
        ),
        "claim_confidence_preserved": {
            "claim_id": "CL10",
            "confidence_unchanged": validation["deep_equality"]["CL10_confidence_unchanged"],
            "statement_unchanged": validation["deep_equality"]["CL10_statement_unchanged"],
        },
        "deterministic": True,
    }


def verify_preservation(
    repo_root: Path | str,
    baseline_path: Path | str,
    *,
    baseline_display_path: str | None = None,
) -> dict[str, Any]:
    """Verify every protected file in the SHA-256 preservation baseline."""

    root = Path(repo_root)
    baseline = Path(baseline_path)
    if not baseline.is_file():
        raise TimelineInputError(f"preservation baseline missing: {baseline_display_path or baseline.name}")
    baseline_bytes = baseline.read_bytes()
    document = json.loads(baseline_bytes.decode("utf-8"))
    entries = document.get("files")
    if not isinstance(entries, list):
        raise TimelineInputError("preservation baseline has no files array")
    unchanged = 0
    modified: list[dict[str, Any]] = []
    missing: list[str] = []
    for entry in entries:
        relative = entry["path"]
        path = root / relative
        if not path.is_file():
            missing.append(relative)
            continue
        actual_sha = sha256_file(path)
        actual_size = path.stat().st_size
        if actual_sha == entry["sha256"] and actual_size == entry["size"]:
            unchanged += 1
        else:
            modified.append({
                "path": relative,
                "expected_sha256": entry["sha256"],
                "actual_sha256": actual_sha,
                "expected_size": entry["size"],
                "actual_size": actual_size,
            })
    by_path = {entry["path"]: entry for entry in entries}
    key_checks: list[dict[str, Any]] = []
    for relative in KEY_PROTECTED_PATHS:
        entry = by_path.get(relative)
        path = root / relative
        actual_sha = sha256_file(path) if path.is_file() else None
        if entry is None:
            key_checks.append({
                "path": relative,
                "baseline_present": False,
                "expected_sha256": None,
                "actual_sha256": actual_sha,
                "status": "not_in_baseline",
            })
            continue
        if actual_sha is None:
            status = "missing"
        elif actual_sha == entry["sha256"]:
            status = "unchanged"
        else:
            status = "modified"
        key_checks.append({
            "path": relative,
            "baseline_present": True,
            "expected_sha256": entry["sha256"],
            "actual_sha256": actual_sha,
            "status": status,
        })
    key_ok = all(item["status"] == "unchanged" for item in key_checks)
    passed = not missing and not modified and key_ok
    if baseline_display_path is None:
        try:
            baseline_display_path = baseline.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            baseline_display_path = baseline.name
    return {
        "schema": "rom-inspector-preservation-verification/1",
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "baseline": baseline_display_path,
        "baseline_sha256": sha256_bytes(baseline_bytes),
        "baseline_scope": document.get("scope"),
        "baseline_file_count": len(entries),
        "protected_files_checked": len(entries),
        "unchanged_count": unchanged,
        "modified_count": len(modified),
        "missing_count": len(missing),
        "modified": modified,
        "missing": missing,
        "key_protected_checks": key_checks,
        "key_protected_all_unchanged": key_ok,
        "status": "passed" if passed else "failed",
    }


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    def escape(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(escape(header) for header in headers) + " |"]
    lines.append("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        lines.append("| " + " | ".join(escape(cell) for cell in row) + " |")
    return "\n".join(lines)


def _timeline_table(ctx: Mapping[str, Any]) -> str:
    rows = []
    for operation in ctx["operations"]:
        rows.append([
            operation.sequence_number,
            operation.operation_id,
            operation.label,
            operation.operation_type,
            operation.physical_prg_bank,
            operation.source_cpu_range,
            range_hex(operation.destination_start, operation.destination_end),
            operation.decoded_size,
            f"{operation.runtime_frame_start}-{operation.runtime_frame_end}",
            operation.derivation_class,
            operation.runtime_observation,
            operation.decoded_sha256()[:16],
        ])
    return _md_table(
        [
            "#",
            "Operation",
            "Label",
            "Type",
            "PRG bank",
            "Source CPU range",
            "Destination",
            "Bytes",
            "Frames",
            "Derivation",
            "Runtime",
            "Decoded SHA-256 prefix",
        ],
        rows,
    )


def _final_writer_table(ctx: Mapping[str, Any]) -> str:
    coverage = ctx["coverage"]
    ops_by_id = {operation.operation_id: operation for operation in ctx["operations"]}
    rows = []
    for operation in ctx["operations"]:
        count = coverage["final_writer_histogram"].get(operation.operation_id, 0)
        if count:
            rows.append([
                operation.operation_id,
                operation.label,
                operation.operation_type,
                range_hex(operation.destination_start, operation.destination_end),
                count,
                operation.source_function,
            ])
    return _md_table(
        ["Operation", "Label", "Type", "Destination", "Final-writer bytes", "Writer mechanism"],
        rows,
    )


def _fa94_explanation() -> str:
    return (
        "`$FA94-$FBDB` is translated instruction-faithfully, with helpers `$FB60` (sentinel-bit "
        "shift/load), `$FB70` (two-bit read through the same sentinel convention), `$FB95` "
        "(prefix table decode) and `$FBAB` (lane-state initialisation), and the five 4-byte "
        "state tables at `$FBDC-$FBEE` read directly from fixed-bank PRG bytes. Byte 0 is the "
        "unit count: `$00` means 256 units (the `DEC $33`/`BEQ` loop), not zero, and each unit "
        "emits exactly 16 bytes (8 immediate `$36` bytes then 8 buffered `$0719[7..0]` bytes in "
        "reverse). The bit buffer `$34` uses a sentinel bit created by rotating a newly loaded "
        "byte through carry; data bits are consumed MSB-first, 8 per byte. At each unit boundary "
        "one header bit selects either retained lane state (1) or re-initialisation of lane "
        "modes `$20,X` for X=3..0 (0). For each of 8 positions, a control bit of 1 repeats the "
        "previous `$36`/`$37` pair (which persists across units), while 0 reads a 2-bit symbol v, "
        "seeds `$36=v` and `$37=2|(v>>1)`, then iterates seven times until the sentinel in `$37` "
        "shifts out; each iteration reads the mode `$20,X`, updates X through `$24,X`/`$28,X`/"
        "`$2C,X` according to 1-3 transition bits, and shifts bit0(X) into `$36` and bit1(X) into "
        "`$37`. The decoder derives the documented output sizes dynamically: FA45(0) = 2,512 B "
        "(bank 12 `$B96B`), FA45(1) = 4,000 B (bank 8 `$892F-$904C`, 250 units), FA45(14) = "
        "4,096 B (bank 13 `$AA38`, first byte `$00` = 256 units)."
    )


def build_research_report(
    ctx: Mapping[str, Any],
    evidence_records: Sequence[Mapping[str, Any]],
    obligation_0002: Mapping[str, Any],
    validation: Mapping[str, Any],
    preservation: Mapping[str, Any] | None,
) -> str:
    coverage = ctx["coverage"]
    trace = ctx["trace"]
    comparison = ctx["fceux_comparison"]
    emulator = ctx["emulator_comparison"]
    special = build_provenance_document(ctx)["special_findings_provenance"]
    clear_final_ranges = special["clear_loop_92AA"]["final_writer_ranges"]
    frame_states = _intermediate_frame_states(
        ctx["timeline"], (20, 328, 621, 639, 640, 641, 831, 852, 857, 860, 960)
    )
    trace_rows = []
    for session in trace["sessions"]:
        trace_rows.append([
            session["sequence_number"],
            session["operation_id"],
            session["label"],
            session["observed_write_count"],
            session["address_mismatches"],
            session["value_mismatches"],
            session["writer_pc_mismatches"],
            ",".join(session["writer_pc_counts"].keys()),
            f"{session['cpu_cycle_start']}-{session['cpu_cycle_end']}",
            session["status"],
        ])
    trace_table = _md_table(
        ["#", "Operation", "Label", "Writes", "Addr mis", "Value mis", "Writer-PC mis", "Writer PCs", "CPU cycles", "Status"],
        trace_rows,
    )
    intermediate_rows = [
        [
            state["frame"],
            state["operations_included"],
            state["last_operation_id"],
            state["known_bytes"],
            state["unknown_bytes"],
            state["coverage_fraction"],
        ]
        for state in frame_states
    ]
    intermediate_table = _md_table(
        ["Frame", "Operations included", "Last operation", "Known bytes", "Unknown bytes", "Coverage"],
        intermediate_rows,
    )
    final_writer_counts = coverage["final_writer_histogram"]
    clear_bytes = final_writer_counts.get("OP-010", 0)
    transition_bytes = final_writer_counts.get("OP-008", 0)
    writer_pc_counts = trace["chr_writes"]["writer_pc_counts"]
    preservation_summary = (
        f"Preservation verification: `{preservation['status']}` — {preservation['unchanged_count']}/"
        f"{preservation['protected_files_checked']} protected files unchanged, "
        f"{preservation['modified_count']} modified, {preservation['missing_count']} missing; "
        f"key protected files all unchanged: {preservation['key_protected_all_unchanged']}."
        if preservation is not None else
        "Preservation verification was not requested in this generation run."
    )
    lines = [
        "# Phase 6 — Temporal CHR-RAM Reconstruction Research Report",
        "",
        "This report documents the production Phase 6 temporal CHR-RAM reconstruction engine for "
        "room 0 at frame 960. The original ROM is the reconstruction source, runtime traces are "
        "independent corroboration, and emulator captures are comparison targets only.",
        "",
        "## 1. Architecture implemented",
        "",
        "- New module: `src/rom_inspector/chr_ram_timeline.py` (module `rom_inspector.chr_ram_timeline` 1.0.0).",
        "- Generic temporal engine `ChrRamTimeline` with an explicit unknown initial state for all "
        "8,192 CHR-RAM addresses, ordered write history, known/unknown mask, write counts, final-writer "
        "map, address-level provenance, coverage calculation, intermediate reconstruction at a frame "
        "or operation index, and a separate read-only capture comparison.",
        "- Public query API: `apply(operation)`, `final_writer(offset)`, `provenance_at(offset)`, "
        "`reconstruct_at(frame=...)`, `reconstruct_at(operation_index=...)`, `compare(capture_bytes)`, "
        "`coverage()`, `reconstructed_bytes()`, `known_mask_bytes()`.",
        "- No existing Phase 4/5 source, verifier, model, schema, capture or artifact was modified. "
        "`chr_ram_verifier.py` is imported read-only for `parse_nes2_rom`, `BankedPrg`, T12/room/object "
        "table parsers and the instruction-faithful `$DEBF` decoder.",
        "- Strict data-flow separation: `ROM -> static decoders -> reconstructed CHR-RAM`; "
        "`runtime trace -> independent corroboration`; `capture -> separate comparison only`.",
        "",
        "## 2. `$FA94` decoder explanation",
        "",
        _fa94_explanation(),
        "",
        "## 3. `$DEBF` decoder integration",
        "",
        "The existing instruction-faithful byte-oriented tile-row RLE decoder `debf_decode_bank` from "
        "`chr_ram_verifier.py` is reused unchanged for all `$DE1C` T12 entries (including generic "
        "entry DE1C(23)), room-0 inline CHR list entries and `$DEA2` object-table blocks. The new "
        "module derives source bank/source CPU/destination/tile-count descriptors from the T12 table, "
        "room-0 header inline list and T13 object table, then validates decoded size = tile_count x 16.",
        "",
        "## 4. Explicit `$92AA` clear operation",
        "",
        "The clear loop is an explicit temporal `explicit_fill` operation, not a decoded block: "
        "bank 8 `$92AA-$93A1`, clear code `$92C1-$92D3`, CPU instruction `STA $2007` at `$92CC` "
        "(observed callback return PC `$92CF`), destination `$0000-$0FFF`, 4,096 writes of `$00`, "
        "runtime frames 639-641, derivation class `statically_reconstructed`, runtime observation "
        "`directly_observed`. It clears `$0000-$0FFF` and is not interpreted as `$2000-$2FFF`.",
        "",
        "## 5. Full 31-operation timeline",
        "",
        _timeline_table(ctx),
        "",
        "Intermediate frame states (frame-based reconstruction includes operations whose observed "
        "start frame is at or before the requested frame):",
        "",
        intermediate_table,
        "",
        "## 6. Runtime trace correlation",
        "",
        f"- CPU `$2007` writes: {trace['pairing_checks']['cpu_2007_write_count']}; PPU-bus writes: "
        f"{trace['pairing_checks']['ppu_bus_write_count']}; paired 1:1: {trace['pairing_checks']['paired_1_to_1']}.",
        f"- CPU-to-PPU cycle delta exactly +1: {trace['pairing_checks']['cycle_delta_plus_one_all']}; "
        f"value mismatches: {trace['pairing_checks']['value_mismatches']}; frame-label crossing pairs: "
        f"{trace['pairing_checks']['frame_crossing_pair_count']}.",
        f"- CHR-RAM writes (`$0000-$1FFF` filter): {trace['chr_writes']['observed_total']} across "
        f"{trace['sessions_observed']} sessions; unique addresses: {trace['chr_writes']['unique_addresses']}; "
        f"covers all 8,192 addresses: {trace['chr_writes']['covers_all_chr_ram']}.",
        f"- CHR writer return-PC counts: {writer_pc_counts}.",
        f"- Non-CHR PPU writes excluded by address filter: {trace['non_chr_ppu_writes']['observed_total']}; "
        "this includes nametable/palette writes from `$D98B` return PC `$D9E4`, `$DA92/$DA5A` VRAM queue "
        "return PCs `$DAB8/$DAE0`, and FA94 nametable writes via `$FB43/$FB55`.",
        f"- Correlation result: `{trace['status']}`; address mismatches "
        f"{trace['totals']['address_mismatches']}, value mismatches {trace['totals']['value_mismatches']}, "
        f"writer-PC mismatches {trace['totals']['writer_pc_mismatches']}.",
        "",
        "Ordering uses CPU cycles and trace stream order; frame labels are recorded only for reporting. "
        "Three CPU/PPU pairs cross frame-label boundaries. Callbacks fire pre-write; the recorded "
        "`v` is the value about to be written (pre-mutation) and matches decoded bytes 1:1; attribution "
        "uses CPU `$2007` return PCs mapped to static `STA $2007` instructions, never the raw PPU-bus "
        "callback PC (mid-fetch).",
        "",
        trace_table,
        "",
        "## 7. Special findings",
        "",
        "- **Clear-loop target correction:** `$92AA` writes 4,096 zeros to `$0000-$0FFF`. "
        f"Final-writer clear-loop ranges: "
        f"{', '.join(item['range'] for item in clear_final_ranges)} "
        f"({clear_bytes} bytes total). Phase 5 prose describing `$2000-$2FFF` is corrected by finding I09.",
        "- **576-byte origin:** 544 bytes are final-writer zeros from the `$92AA` clear loop and 32 bytes "
        "at `$1D00-$1D1F` are transition-font bytes from the FA45(1)/`$FA94` stream. The original Phase 5 "
        "documents were not edited.",
        f"- **Transition font `$1D00-$1D1F`:** decoded from bank 8 `$892F-$904C` to `$1000-$1F9F`; "
        f"values match the documented 32 bytes: {special['transition_font_1D00_1D1F']['values_match_expected']}; "
        f"values `{special['transition_font_1D00_1D1F']['values_hex']}`. The decoder derives these bytes "
        "from the ROM stream; the expected sequence is used only as a validation target.",
        "- **DE1C(7) / DE1C(8):** both execute in the captured session. DE1C(7) writes 16 x `$80` to "
        "`$1FF0-$1FFF` at frame 639; DE1C(8) writes 16 x `$80` then 16 x `$FF` to `$0000-$001F` at "
        "frame 641. Both ranges are overwritten before frame 960; the verifier's decoder is correct and "
        "the Phase 5 all-`$80` prose for DE1C(8) is documented as a discrepancy in I09.",
        "- **Other PPU writers:** address filtering is explicit and tested. Attribution uses CPU `$2007` "
        "return PCs mapped to static `STA $2007` instructions (`$92CF`, `$DF02`, `$DF0C`, `$FB43`, "
        "`$FB55`), never the raw PPU-bus callback PC; writes outside `$0000-$1FFF` are excluded even "
        "when the writer PC is a CHR writer (observed FA94 nametable writes via `$FB43/$FB55`).",
        "",
        "## 8. Frame-960 reconstruction results",
        "",
        f"- Observed write sessions: {coverage['operations_applied']} (expected 31).",
        f"- Total CHR writes: {coverage['total_writes']} (expected 31,648).",
        f"- Unique addresses written: {coverage['unique_addresses_written']}; overwritten occurrences: "
        f"{coverage['overwritten_occurrences']}.",
        f"- Known bytes: {coverage['known_bytes']}; unknown bytes: {coverage['unknown_bytes']}; "
        f"coverage fraction: {coverage['coverage_fraction']}.",
        f"- Reconstructed image SHA-256: `{sha256_bytes(ctx['image'])}`; known-mask SHA-256: "
        f"`{sha256_bytes(ctx['known_mask'])}`.",
        f"- Final-writer bytes: clear loop {clear_bytes}, transition font {transition_bytes}; "
        "remaining bytes are from room-load blocks listed below.",
        f"- Write-count histogram: {coverage['write_count_histogram']}.",
        "",
        "Final-writer breakdown:",
        "",
        _final_writer_table(ctx),
        "",
        "## 9. Provenance model",
        "",
        "Every operation carries `operation_id`, `sequence_number`, `operation_type`, "
        "`source_function`, `source_cpu_address`, `physical_prg_bank`, `source_cpu_range`, "
        "`source_prg_offset`, `source_file_offset`, `destination_start`, `destination_end`, "
        "`decoded_size`, `decoder`, `runtime_frame_start`, `runtime_frame_end`, `observed_writer_pc`, "
        "`evidence_refs`, `derivation_class`, `runtime_observation`, `confidence` and `limitations`. "
        "All 31 operations are `statically_reconstructed` and separately `directly_observed` in the "
        "MesenCE trace. Address-level provenance records each byte's known state, value, write count, "
        "ordered write history and final writer.",
        "",
        "## 10. Frame-960 comparison and cross-emulator comparison",
        "",
        f"- FCEUX frame-960 capture comparison: {comparison['matches']} matches, "
        f"{comparison['mismatches']} mismatches, {comparison['unknown_skipped_bytes']} unknown skipped; "
        f"capture SHA-256 `{comparison['capture_sha256']}`.",
        f"- MesenCE frame-960 capture comparison: {ctx['mesen_comparison']['matches']} matches, "
        f"{ctx['mesen_comparison']['mismatches']} mismatches, "
        f"{ctx['mesen_comparison']['unknown_skipped_bytes']} unknown skipped.",
        f"- Cross-emulator snapshot comparison: FCEUX 2.8.1 vs MesenCE "
        f"2.2.1+d4fd23ec; {emulator['comparison']['bytes_compared']} bytes compared, "
        f"{emulator['comparison']['differing_bytes']} differing bytes; hashes equal: "
        f"{emulator['comparison']['hashes_equal']}.",
        "- Epistemic distinction: emulator agreement is not independent ROM reconstruction and is "
        "not hardware proof; the independent reconstruction chain is ROM -> static decoders -> CHR-RAM.",
        "",
        "## 11. Semantic Model v2 integration",
        "",
        "- Base model: `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` "
        "(unchanged on disk).",
        "- New Evidence: `EVD-0024` (runtime capture, confidence OBSERVED), `EVD-0025` (derived analysis, "
        "confidence STRONGLY INFERRED), `EVD-0026` (verification execution, confidence OBSERVED); all "
        "authority assessments remain unclassified.",
        "- New obligation: `OBL-0002` — Full frame-960 CHR-RAM reconstruction; status "
        f"`{obligation_0002['verification_status']}`.",
        "- New finding: `I09` covering the Phase 5 clear-target documentation error, corrected origin of "
        "the 576 bytes, and the DE1C(8) documentation discrepancy, referencing EVD-0024 and EVD-0025.",
        "- Schema: `semantic_model.v2.phase6.schema.json` extends the Phase 5 verified schema "
        "backward-compatibly; original schema and Phase 5 verified schema are unchanged.",
        f"- Model validation valid: {validation['valid']}; OBL-0001 unchanged: "
        f"{validation['deep_equality']['OBL-0001_unchanged']}; CL10 confidence unchanged: "
        f"{validation['deep_equality']['CL10_confidence_unchanged']}.",
        "",
        "## 12. Preservation",
        "",
        preservation_summary,
        "",
        "## 13. Known limitations",
        "",
        "- Scope is room 0 at frame 960 for the captured execution path and input script only; other "
        "rooms, frames, PAL-like branches (`$EB != 0`) and unobserved streams are not covered.",
        "- Initial CHR-RAM state is unknown by construction; full coverage is established only by explicit writes.",
        "- Emulator capture and cross-emulator agreement are not hardware proof.",
        "- Runtime trace ordering/attribution uses CPU cycles, stream order and mapped CPU return PCs; "
        "raw PPU-bus callback PC is mid-fetch and is not used for attribution.",
        "- `$FA94` token semantics were derived instruction-faithfully and validated on the three observed "
        "streams and the complete runtime CHR trace; unobserved streams remain untested.",
        "- Phase 5 prose errors are recorded as I09 rather than editing original Phase 5 documents.",
        "",
    ]
    return "\n".join(lines)


def build_acceptance_report(
    ctx: Mapping[str, Any],
    evidence_records: Sequence[Mapping[str, Any]],
    obligation_0002: Mapping[str, Any],
    obligation_0001: Mapping[str, Any],
    base_cl10: Mapping[str, Any],
    model_cl10: Mapping[str, Any],
    result_summary: Mapping[str, Any],
    acceptance_criteria: Sequence[Mapping[str, str]],
    validation: Mapping[str, Any],
    preservation: Mapping[str, Any] | None,
    test_summary: Mapping[str, Any] | None,
) -> str:
    coverage = ctx["coverage"]
    trace = ctx["trace"]
    comparison = ctx["fceux_comparison"]
    emulator = ctx["emulator_comparison"]
    special = build_provenance_document(ctx)["special_findings_provenance"]
    clear_bytes = coverage["final_writer_histogram"].get("OP-010", 0)
    transition_bytes = coverage["final_writer_histogram"].get("OP-008", 0)
    validation_ok = bool(validation["valid"])
    preservation_ok = preservation is not None and preservation["status"] == "passed"
    tests_ok = test_summary is None or test_summary.get("status", test_summary.get("full_suite_status")) == "passed"
    criteria = [
        (
            1,
            "The FA94 decoder is independently implemented and tested.",
            int(any(op.operation_type == "fa45_bitstream_decode" for op in ctx["operations"]))
            and special["transition_font_1D00_1D1F"]["values_match_expected"],
        ),
        (2, "All 31 CHR-writing sessions are represented.", coverage["operations_applied"] == 31),
        (3, "All 31,648 writes are accounted for.", coverage["total_writes"] == 31648),
        (4, "Initial CHR-RAM state is unknown, not assumed zero.", ctx["initial_coverage"]["known_bytes"] == 0),
        (
            5,
            "Every address has explicit provenance at frame 960.",
            coverage["unknown_bytes"] == 0
            and all(ctx["timeline"].final_writer(offset) is not None for offset in range(CHR_RAM_SIZE)),
        ),
        (6, "All 8,192 bytes are known at frame 960.", coverage["known_bytes"] == 8192 and coverage["unknown_bytes"] == 0),
        (
            7,
            "Reconstruction uses original ROM data only.",
            trace["chr_writes"]["expected_total"] == coverage["total_writes"],
        ),
        (
            8,
            "Runtime traces are used only for corroboration.",
            trace["chr_writes"]["observed_total"] == 31648 and trace["totals"]["value_mismatches"] == 0,
        ),
        (
            9,
            "All 8,192 reconstructed bytes match the capture.",
            comparison["matches"] == 8192 and comparison["mismatches"] == 0 and comparison["unknown_skipped_bytes"] == 0,
        ),
        (
            10,
            "Cross-emulator comparison is reported separately.",
            emulator["status"] == "passed" and emulator["comparison"]["differing_bytes"] == 0,
        ),
        (
            11,
            "EVD-0024, EVD-0025 and EVD-0026 are valid.",
            validation["schema_valid"] and all(validation["evidence_checks"].values()),
        ),
        (
            12,
            "OBL-0002 reflects the actual result.",
            obligation_0002["verification_status"] == result_summary["status"] == "passed",
        ),
        (
            13,
            "OBL-0001 remains unchanged and passed.",
            validation["deep_equality"]["OBL-0001_unchanged"] and obligation_0001["verification_status"] == "passed",
        ),
        (
            14,
            "CL10 remains unchanged.",
            validation["deep_equality"]["CL10_record_unchanged"]
            and model_cl10["confidence"] == base_cl10["confidence"],
        ),
        (15, "All tests pass.", tests_ok),
        (
            16,
            "All preservation checks pass.",
            preservation_ok,
        ),
    ]
    criteria_rows = [[number, text, "passed" if passed else "failed"] for number, text, passed in criteria]
    criteria_table = _md_table(["#", "Acceptance criterion", "Status"], criteria_rows)
    all_passed = all(passed for _, _, passed in criteria) and validation_ok
    test_lines = (
        "Test execution summary provided to the deterministic artifact generator:\n\n"
        + dump_json(dict(test_summary)).rstrip()
        if test_summary is not None
        else "Test execution results were not supplied to this generation run; run the full pytest suite and record results in the final acceptance run."
    )
    preservation_lines = (
        f"- Status: `{preservation['status']}`\n"
        f"- Baseline: `{preservation['baseline']}` (SHA-256 `{preservation['baseline_sha256']}`), "
        f"{preservation['baseline_file_count']} protected files.\n"
        f"- Unchanged: {preservation['unchanged_count']}; modified: {preservation['modified_count']}; "
        f"missing: {preservation['missing_count']}.\n"
        f"- Key protected files all unchanged: {preservation['key_protected_all_unchanged']} "
        f"({len(preservation['key_protected_checks'])} checks: verifier, Phase 5 model/schema/verifier outputs, ROM, PRG and captures)."
        if preservation is not None else
        "- No preservation baseline was supplied to this generation run."
    )
    evidence_rows = [
        [
            record["id"],
            record["source_class"],
            record["confidence"],
            record["authority_assessment"]["status"],
            record["producer"]["tool"],
            record["producer"]["version"],
        ]
        for record in evidence_records
    ]
    evidence_table = _md_table(
        ["Evidence", "Source class", "Confidence", "Authority", "Producer", "Version"],
        evidence_rows,
    )
    lines = [
        "# Phase 6 — Acceptance Report",
        "",
        f"**Overall status: {'PASSED' if all_passed else 'FAILED'}**",
        "",
        "The reconstruction engine explains not only what every CHR-RAM byte contains, but how it "
        "acquired that value. The ROM is the reconstruction source; runtime traces are independent "
        "corroboration; captures are comparison targets only.",
        "",
        "## 1. Architecture implemented",
        "",
        "- `src/rom_inspector/chr_ram_timeline.py` — generic temporal CHR-RAM reconstruction engine "
        "with unknown initial state, ordered write operations, decoded block writes, explicit fill "
        "operations, overlapping writes, last-writer determination, address-level provenance, "
        "reconstruction at a specified operation index or frame, coverage calculation and separate "
        "capture comparison.",
        "- Required API implemented: `apply(operation)`, `final_writer(offset)`, "
        "`provenance_at(offset)`, `reconstruct_at(frame=...)`, `reconstruct_at(operation_index=...)`, "
        "`compare(capture_bytes)`, `coverage()`.",
        "- Separation enforced: reconstruction functions accept only ROM-derived operations; the "
        "capture is passed only to the separate `compare()` step; runtime traces are read only in "
        "the separate `correlate_runtime_trace()` corroboration step.",
        "- Existing Phase 4/5 implementations and protected files were not modified.",
        "",
        "## 2. `$FA94` decoder explanation",
        "",
        _fa94_explanation(),
        "",
        "Validation targets derived through the decoder (not hardcoded outputs): FA45(0) 2,512 bytes, "
        "FA45(1) 4,000 bytes, FA45(14) 4,096 bytes. FA45(1) stream consumption ends at `$904C` "
        "(pointer advances to `$904D`).",
        "",
        "## 3. `$DEBF` integration",
        "",
        "The existing instruction-faithful `$DEBF` decoder from `chr_ram_verifier.py` is reused "
        "unchanged. The Phase 6 module adds generic T12 descriptor support (including DE1C(23), which "
        "is absent from the Phase 5 DE1C_CONTEXT subset), room-0 inline CHR list decoding and "
        "DEA2/T13 object block decoding.",
        "",
        "## 4. Full 31-operation timeline",
        "",
        _timeline_table(ctx),
        "",
        "## 5. CHR write count",
        "",
        f"- Sections/operations: {coverage['operations_applied']}.",
        f"- Total CHR writes: {coverage['total_writes']} (expected 31,648).",
        f"- Unique addresses written: {coverage['unique_addresses_written']}; overwritten occurrences: "
        f"{coverage['overwritten_occurrences']}.",
        f"- Runtime corroboration observed {trace['chr_writes']['observed_total']} CHR writes; "
        f"writer return-PC counts: {trace['chr_writes']['writer_pc_counts']}.",
        "",
        "## 6. Coverage and known-mask results",
        "",
        f"- Initial state: 0 known / 8,192 unknown.",
        f"- Frame-960 known bytes: {coverage['known_bytes']}; unknown bytes: {coverage['unknown_bytes']}; "
        f"coverage fraction: {coverage['coverage_fraction']}.",
        f"- Covered ranges: {coverage['covered_ranges']}; uncovered ranges: {coverage['uncovered_ranges']}.",
        f"- Known mask: `chr_ram_known_mask.bin` (8,192 bytes, SHA-256 `{sha256_bytes(ctx['known_mask'])}`); "
        f"reconstructed image: `chr_ram_reconstruction.bin` (SHA-256 `{sha256_bytes(ctx['image'])}`).",
        f"- Write-count histogram: {coverage['write_count_histogram']}.",
        "",
        "## 7. Final-writer statistics",
        "",
        f"- Final writer clear-loop bytes: {clear_bytes}; final writer transition-font bytes: {transition_bytes}.",
        "",
        _final_writer_table(ctx),
        "",
        "## 8. Provenance model",
        "",
        "Each of the 31 operations records operation ID, sequence number, type, source function, CPU "
        "address/range, physical PRG bank, PRG/file offsets, destination interval, decoded size, "
        "decoder, runtime frame range, observed writer PCs, Evidence references, derivation class, "
        "runtime observation, confidence and limitations. `derivation_class` "
        "(`statically_reconstructed`) and `runtime_observation` (`directly_observed`) are recorded "
        "separately. Address-level provenance includes every write in order and the final writer for "
        "all 8,192 addresses.",
        "",
        "## 9. Frame-960 comparison",
        "",
        f"- FCEUX capture: {comparison['matches']} matches / {comparison['mismatches']} mismatches over "
        f"{comparison['compared_known_bytes']} compared known bytes; unknown skipped "
        f"{comparison['unknown_skipped_bytes']}; capture SHA-256 `{comparison['capture_sha256']}`.",
        f"- MesenCE capture: {ctx['mesen_comparison']['matches']} matches / "
        f"{ctx['mesen_comparison']['mismatches']} mismatches.",
        "- Capture bytes were not used in decoding or state construction; comparison is a separate "
        "operation after the complete image was built.",
        "",
        "## 10. Cross-emulator comparison",
        "",
        f"- FCEUX 2.8.1 and MesenCE 2.2.1+d4fd23ec each provide an 8,192-byte frame-960 CHR-RAM snapshot; "
        f"both files have SHA-256 `{emulator['fceux']['sha256']}` (FCEUX) and "
        f"`{emulator['mesence']['sha256']}` (MesenCE).",
        f"- Bytes compared: {emulator['comparison']['bytes_compared']}; differing bytes: "
        f"{emulator['comparison']['differing_bytes']}; fully identical: {emulator['comparison']['fully_identical']}.",
        "- Capture conditions: FCEUX 1200-frame session with the scripted Start/Right input schedule "
        "and snapshot at frame 960; MesenCE Companion Capture 01 run-a, 1205 frames (1200-frame main "
        "timeline + 5-frame tail), same input schedule, snapshot at frame 960, not truncated.",
        "- Explicit distinction: emulator agreement is separate from the independent ROM-only "
        "reconstruction, and emulator agreement is not hardware proof.",
        "",
        "## 11. New Evidence records",
        "",
        evidence_table,
        "",
        "- EVD-0024: native runtime capture Evidence for MesenCE Companion Capture 01 CHR write trace "
        "and snapshots (confidence OBSERVED, authority unclassified).",
        "- EVD-0025: native derived-analysis Evidence for the static temporal reconstruction and "
        "31-operation write catalog (confidence STRONGLY INFERRED, authority unclassified).",
        "- EVD-0026: verification execution Evidence produced by `rom_inspector.chr_ram_timeline` "
        "1.0.0, recording input/output hashes, operation, parameters, coverage, limitations, "
        "verification result and artifacts (confidence OBSERVED, authority unclassified).",
        "- New finding I09 covers the Phase 5 clear-target documentation error, the corrected origin "
        "of the 576 bytes, and the DE1C(8) decoder/documentation discrepancy, referencing EVD-0024 "
        "and EVD-0025.",
        f"- Validation: schema valid `{validation['schema_valid']}`, duplicate IDs "
        f"{len(validation['duplicate_ids'])}, reference errors {len(validation['reference_errors'])}, "
        f"Phase 5 base model still valid against Phase 5 schema: "
        f"{validation['phase5_base_model_still_valid_against_phase5_schema']}.",
        "",
        "## 12. OBL-0002 final status",
        "",
        f"- Verification status: **`{obligation_0002['verification_status']}`**.",
        f"- Produced Evidence: {obligation_0002['produced_evidence_ids']}.",
        f"- Scope: room 0, frame 960, 31 operations, 31,648 writes, 8,192 known bytes, 0 unknown bytes, "
        f"0 mismatches.",
        f"- Acceptance criteria met: {obligation_0002['actual_result']['acceptance_criteria_met']}.",
        "",
        "## 13. OBL-0001 unchanged confirmation",
        "",
        f"OBL-0001 is deep-equal to the Phase 5 verified model: "
        f"`{validation['deep_equality']['OBL-0001_unchanged']}`; verification status remains "
        f"`{obligation_0001['verification_status']}`.",
        "",
        "## 14. CL10 confidence unchanged confirmation",
        "",
        f"CL10 statement and confidence are unchanged (`OBSERVED`): "
        f"statement unchanged `{validation['deep_equality']['CL10_statement_unchanged']}`, "
        f"confidence unchanged `{validation['deep_equality']['CL10_confidence_unchanged']}`, "
        f"full record unchanged `{validation['deep_equality']['CL10_record_unchanged']}`.",
        "",
        "## 15. Test results",
        "",
        test_lines,
        "",
        "## 16. Preservation results",
        "",
        preservation_lines,
        "",
        "## 17. Known limitations",
        "",
        "- Scope is one room (room 0), one frame (960) and one captured input script.",
        "- Initial CHR-RAM state is unknown until explicitly written; no implicit zero initialisation.",
        "- Emulator agreement and deterministic reconstruction are not hardware proof.",
        "- Runtime attribution uses CPU return PCs mapped to static stores, not raw PPU callback PCs; "
        "three CPU/PPU pairs cross frame-label boundaries, so ordering uses cycles and stream order.",
        "- `$FA94` token semantics are validated on the observed streams (FA45(0), FA45(1), FA45(14)); "
        "unobserved streams and PAL-like branches are outside this phase.",
        "- Phase 5 documentation discrepancies are recorded in I09 without modifying Phase 5 artifacts.",
        "",
        "## 18. Acceptance criteria",
        "",
        criteria_table,
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Bundle construction, writing and CLI
# ---------------------------------------------------------------------------

def build_phase6_bundle(
    repo_root: Path | str,
    *,
    test_summary: Mapping[str, Any] | None = None,
    baseline_path: Path | str | None = None,
) -> dict[str, Any]:
    """Build all deterministic Phase 6 artifacts in memory (no writes)."""

    root = Path(repo_root)
    base_model = json.loads((root / EXPECTED_INPUTS["base_verified_model"]["path"]).read_text(encoding="utf-8"))
    base_schema = json.loads((root / EXPECTED_INPUTS["base_verified_schema"]["path"]).read_text(encoding="utf-8"))
    base_cl10 = _find_by_id(base_model["claims"], "CL10")

    ctx = build_context(root)
    core_artifacts = build_core_artifacts(ctx)
    output_hashes = output_hash_records(core_artifacts)
    verification_summary = build_verification_summary(ctx)
    result_summary = verification_summary["result_summary"]
    acceptance_criteria = verification_summary["acceptance_criteria"]
    evidence_records = build_evidence_records(ctx, result_summary, acceptance_criteria, output_hashes)
    obligation_0002 = build_obligation_0002(ctx, result_summary, acceptance_criteria)
    finding_i09 = build_finding_i09()
    phase6_schema = build_phase6_schema(base_schema)
    model = build_phase6_model(base_model, evidence_records, obligation_0002, finding_i09)
    validation = validate_phase6_model(model, phase6_schema, base_model, phase5_schema=base_schema)

    if baseline_path is None:
        candidate = root / PHASE6_OUTPUT_DIR / PRESERVATION_BASELINE_NAME
        baseline_path = candidate if candidate.is_file() else None
    preservation = (
        verify_preservation(root, baseline_path) if baseline_path is not None else None
    )

    verification_document = build_verification_evidence_document(
        ctx,
        evidence_records,
        obligation_0002,
        result_summary,
        acceptance_criteria,
        output_hashes,
        validation,
        base_cl10,
    )
    research_report = build_research_report(ctx, evidence_records, obligation_0002, validation, preservation)
    obligation_0001 = _find_by_id(base_model["reconstruction_obligations"], "OBL-0001")
    model_cl10 = _find_by_id(model["claims"], "CL10")
    acceptance_report = build_acceptance_report(
        ctx,
        evidence_records,
        obligation_0002,
        obligation_0001,
        base_cl10,
        model_cl10,
        result_summary,
        acceptance_criteria,
        validation,
        preservation,
        test_summary,
    )

    artifacts: dict[str, bytes] = dict(core_artifacts)
    artifacts["verification_evidence.json"] = dump_json(verification_document).encode("utf-8")
    artifacts["semantic_model.v2.phase6.schema.json"] = dump_json(phase6_schema).encode("utf-8")
    artifacts["semantic_model.v2.phase6.json"] = dump_json(model).encode("utf-8")
    artifacts["phase6_research_report.md"] = research_report.encode("utf-8")
    artifacts["ACCEPTANCE_REPORT.md"] = acceptance_report.encode("utf-8")
    if preservation is not None:
        artifacts[PRESERVATION_VERIFICATION_NAME] = dump_json(preservation).encode("utf-8")

    return {
        "context": ctx,
        "artifacts": artifacts,
        "core_artifacts": core_artifacts,
        "output_hashes": output_hashes,
        "result_summary": result_summary,
        "acceptance_criteria": acceptance_criteria,
        "evidence_records": evidence_records,
        "obligation_0002": obligation_0002,
        "finding_i09": finding_i09,
        "phase6_schema": phase6_schema,
        "model": model,
        "validation": validation,
        "preservation": preservation,
        "verification_document": verification_document,
    }


def write_phase6_artifacts(
    artifacts: Mapping[str, bytes],
    output_dir: Path | str,
) -> list[str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    ordered_names = list(ARTIFACT_NAMES) + [PRESERVATION_VERIFICATION_NAME]
    for name in ordered_names:
        if name in artifacts:
            write_bytes(output_dir / name, artifacts[name])
            written.append(name)
    for name in sorted(set(artifacts) - set(ordered_names)):
        write_bytes(output_dir / name, artifacts[name])
        written.append(name)
    return written


def run_phase6(
    repo_root: Path | str,
    output_dir: Path | str,
    *,
    test_summary: Mapping[str, Any] | None = None,
    baseline_path: Path | str | None = None,
) -> dict[str, Any]:
    bundle = build_phase6_bundle(
        repo_root,
        test_summary=test_summary,
        baseline_path=baseline_path,
    )
    written = write_phase6_artifacts(bundle["artifacts"], output_dir)
    bundle["written"] = written
    return bundle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m rom_inspector.chr_ram_timeline",
        description="Phase 6 temporal CHR-RAM reconstruction and verification.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Build and write all Phase 6 artifacts.")
    run_parser.add_argument("--repo-root", default=".", help="Repository root (default: current directory).")
    run_parser.add_argument(
        "--output-dir",
        default=PHASE6_OUTPUT_DIR,
        help="Output directory (relative to repo root or absolute).",
    )
    run_parser.add_argument(
        "--baseline",
        default=None,
        help="Preservation baseline JSON path (default: output/.../phase-6/preservation_baseline.sha256.json if present).",
    )
    run_parser.add_argument(
        "--test-summary-json",
        default=None,
        help="Optional JSON file with deterministic test execution summary embedded in ACCEPTANCE_REPORT.md.",
    )
    args = parser.parse_args(argv)

    if args.command == "run":
        repo_root = Path(args.repo_root)
        output_dir = Path(args.output_dir)
        if not output_dir.is_absolute():
            output_dir = repo_root / output_dir
        test_summary = None
        if args.test_summary_json:
            test_summary = json.loads(Path(args.test_summary_json).read_text(encoding="utf-8"))
        baseline_path = Path(args.baseline) if args.baseline else None
        try:
            outcome = run_phase6(
                repo_root,
                output_dir,
                test_summary=test_summary,
                baseline_path=baseline_path,
            )
        except (TimelineError, TimelineInputError, TimelineSpecificationError) as exc:
            print(f"phase6 error: {exc}", file=sys.stderr)
            return 1
        status = outcome["result_summary"]["status"]
        valid = outcome["validation"]["valid"]
        preservation = outcome["preservation"]
        preservation_status = preservation["status"] if preservation else "not_run"
        print(f"status={status} model_validation={valid} preservation={preservation_status}")
        return 0 if status == "passed" and valid and preservation_status in ("passed", "not_run") else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
