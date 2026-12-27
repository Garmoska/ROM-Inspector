"""Phase 7 ROM-derived room architecture discovery.

This module is additive to Phase 5/6.  It reads only ROM/PRG bytes and never
reads runtime captures as inputs.  It discovers, for the Dizzy NES ROM:

* the T01 room pointer table (51 entries) and 22-byte room headers,
* the 13 tile-block descriptor tables referenced by room headers,
* room maps (bank 2), inline CHR lists (bank 1), T02 script entries (bank 1),
* T13 object graphics records (fixed bank),
* exit lists (fixed bank, 3-byte records),
* A5E1 scripted transitions (bank 0, 13-byte records),
* static special-room stubs (fixed bank ``$E190-$E382``),
* the static transition graph and per-structure epistemic classification.

Epistemic labels used in the inventory records:

* ``[STATIC]``  - read or derived directly from ROM bytes / disassembly.
* ``[DERIVED]`` - computed from static structures (e.g. reachability).
* ``[OBSERVED]`` - observed in an existing runtime artifact (room 0 only).
* ``[UNKNOWN]`` - not established.

Static reachability is never presented as runtime reachability.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # package import
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
except ImportError:  # direct script execution fallback
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502

MODULE_IDENTITY = "rom_inspector.room_architecture"
MODULE_VERSION = "1.0.0"

ROM_RELATIVE_PATH = (
    "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
)
PRG_RELATIVE_PATH = (
    "output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg"
)

# T01 room pointer table: bank 1, $8003-$8068, 51 little-endian pointers.
T01_TABLE_BANK = 1
T01_TABLE_CPU = 0x8003
T01_ENTRIES = 51
ROOM_HEADER_BANK = 1
ROOM_HEADER_SIZE = 22
NORMAL_ROOM_COUNT = 50
SPECIAL_T01_INDEX = 0x32

# T02 script table: bank 1, $86CE, 3-byte records, sentinel FF 33 04.
T02_TABLE_BANK = 1
T02_TABLE_CPU = 0x86CE
T02_RECORD_SIZE = 3
T02_SENTINEL = bytes((0xFF, 0x33, 0x04))
T02_MAX_RECORDS = 400

# T08 tile-block descriptor record size.
T08_DESCRIPTOR_SIZE = 17
ROOM_MAP_BANK = 2

# T13 object graphics records (fixed bank).
T13_TABLE_CPU = cv.T13_TABLE_CPU
T13_SCANNED_ENTRIES = cv.T13_SCANNED_ENTRIES
T13_ENTRY_STRIDE = cv.T13_ENTRY_STRIDE
T13_COPIED_RECORDS = cv.T13_COPIED_RECORDS

# Exit lists live in the fixed bank; records are [x_lo, x_hi, target_room] and
# the list terminates (inclusive) with threshold $FFFF.
EXIT_LIST_BANK = cv.FIXED_BANK
EXIT_RECORD_SIZE = 3
EXIT_MAX_RECORDS = 8
EXIT_TERMINATOR_THRESHOLD = 0xFFFF

# Scripted transition table: bank 0, $A5E1, 31 x 13-byte records.
SCRIPTED_TRANSITION_BANK = 0
SCRIPTED_TRANSITION_CPU = 0xA5E1
SCRIPTED_TRANSITION_COUNT = 31
SCRIPTED_TRANSITION_SIZE = 13
SCRIPTED_TRANSITION_TAIL_SIZE = 4

# Special-room stubs ($7A-$7F) in the fixed bank.
SPECIAL_STUB_START = 0xE190
SPECIAL_STUB_END = 0xE382
SPECIAL_STUB_ROOM_MIN = 0x7A
SPECIAL_STUB_ROOM_MAX = 0x7F
SPECIAL_SPECIAL_ROOMS = (0x32, 0x33)
ROOM_32_REWRITE_TARGET = 0x18  # $8444 at $8485 conditionally rewrites $93 to $18
ROOM_33_STUB_TARGET = 0x2E  # $84A5 -> $81C2 path writes $93 = $2E
SPECIAL_STUB_TARGETS_NOTE = (
    "Static targets extracted from LDA #imm / STA $93 instruction pairs in the "
    "bank-0/fixed-bank stubs $E190-$E382; branch conditions and dynamic $88/$89 "
    "room selection are not resolved."
)

# Runtime evidence: only room 0 was observed in Companion Capture 01.
OBSERVED_RUNTIME_ROOMS: dict[int, dict[str, Any]] = {
    0: {
        "evidence_ref": "EVD-0024",
        "source": "docs/mesence-reconnaissance/companion-capture-01/data/main/per_frame_state.ndjson",
        "room_id_observed": 0,
        "frames": "35-1205",
        "note": "$93=0 observed across frames 35-1205; frame 20-34 show $93=0xEA (logo, not a normal room).",
    },
}

# Ambiguous/unresolved header fields retained explicitly.
HEADER_UNRESOLVED_FIELDS = (
    "header[10..11] -> $BB/$BC auxiliary pointer 1 (semantic role UNKNOWN; Phase 5 U01)",
    "header[18..19] -> $C9/$CA auxiliary pointer 2 (semantic role UNKNOWN; Phase 5 U01)",
)
DESCRIPTOR_TAIL_NOTE = (
    "Declared table lengths and unreferenced tail records beyond each map's maximum "
    "referenced index are UNKNOWN; extents recorded here are required lower bounds "
    "derived from map maxima."
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hex_u16(value: int) -> str:
    return f"${value & 0xFFFF:04X}"


def load_prg(repo_root: Path | str) -> cv.BankedPrg:
    """Load the extracted PRG image from the repository-relative path."""

    path = Path(repo_root) / PRG_RELATIVE_PATH
    if not path.is_file():
        raise cv.VerificationInputError(f"PRG image missing: {PRG_RELATIVE_PATH}")
    data = path.read_bytes()
    return cv.BankedPrg(data)


def load_rom_bytes(repo_root: Path | str) -> bytes:
    path = Path(repo_root) / ROM_RELATIVE_PATH
    if not path.is_file():
        raise cv.VerificationInputError(f"ROM image missing: {ROM_RELATIVE_PATH}")
    return path.read_bytes()


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExitTrigger:
    list_index: int
    pointer_cpu: int
    record_cpu: int
    threshold: int
    target_room: int
    raw_record_hex: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "list_index": self.list_index,
            "pointer_cpu": hex_u16(self.pointer_cpu),
            "record_cpu": hex_u16(self.record_cpu),
            "threshold": self.threshold,
            "threshold_hex": hex_u16(self.threshold),
            "target_room": self.target_room,
            "target_room_hex": f"0x{self.target_room:02X}",
            "raw_record_hex": self.raw_record_hex,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class RoomHeader:
    room_id: int
    header_pointer: int
    raw_bytes: bytes
    is_standard_header: bool
    width_in_4tile_blocks: int | None
    start_coord_word: int | None
    descriptor_table_pointer: int | None
    descriptor_table_bank: int | None
    exit_list_pointer_1: int | None
    exit_list_pointer_2: int | None
    palette_block_pointer: int | None
    inline_chr_list_pointer: int | None
    description_text_pointer: int | None
    map_pointer: int | None
    aux_pointer_1: int | None
    aux_pointer_2: int | None
    anomalies: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "header_pointer": hex_u16(self.header_pointer),
            "raw_header_hex": self.raw_bytes.hex(),
            "is_standard_header": self.is_standard_header,
            "width_in_4tile_blocks": self.width_in_4tile_blocks,
            "start_coord_word": self.start_coord_word,
            "start_coord_word_hex": (
                hex_u16(self.start_coord_word) if self.start_coord_word is not None else None
            ),
            "descriptor_table_pointer": (
                hex_u16(self.descriptor_table_pointer)
                if self.descriptor_table_pointer is not None else None
            ),
            "descriptor_table_bank": self.descriptor_table_bank,
            "exit_list_pointer_1": (
                hex_u16(self.exit_list_pointer_1) if self.exit_list_pointer_1 is not None else None
            ),
            "exit_list_pointer_2": (
                hex_u16(self.exit_list_pointer_2) if self.exit_list_pointer_2 is not None else None
            ),
            "aux_pointer_1": hex_u16(self.aux_pointer_1) if self.aux_pointer_1 is not None else None,
            "palette_block_pointer": (
                hex_u16(self.palette_block_pointer) if self.palette_block_pointer is not None else None
            ),
            "inline_chr_list_pointer": (
                hex_u16(self.inline_chr_list_pointer)
                if self.inline_chr_list_pointer is not None else None
            ),
            "description_text_pointer": (
                hex_u16(self.description_text_pointer)
                if self.description_text_pointer is not None else None
            ),
            "aux_pointer_2": hex_u16(self.aux_pointer_2) if self.aux_pointer_2 is not None else None,
            "map_pointer": hex_u16(self.map_pointer) if self.map_pointer is not None else None,
            "anomalies": list(self.anomalies),
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class RoomMap:
    room_id: int
    pointer_cpu: int
    bank: int
    width_in_4tile_blocks: int
    byte_count: int
    raw_hex: str
    unique_descriptor_count: int
    max_descriptor_index: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "pointer_cpu": hex_u16(self.pointer_cpu),
            "bank": self.bank,
            "width_in_4tile_blocks": self.width_in_4tile_blocks,
            "byte_count": self.byte_count,
            "raw_map_hex": self.raw_hex,
            "unique_descriptor_count": self.unique_descriptor_count,
            "max_descriptor_index": self.max_descriptor_index,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class InlineChrEntry:
    room_id: int
    entry_index: int
    bank: int
    tile_count: int
    addr_unit: int
    region_selector: int
    region: int
    source_cpu: int
    destination_ppu: int
    list_cpu_address: int
    raw_entry_hex: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "entry_index": self.entry_index,
            "bank": self.bank,
            "tile_count": self.tile_count,
            "addr_unit": self.addr_unit,
            "addr_unit_hex": f"0x{self.addr_unit:02X}",
            "region_selector": self.region_selector,
            "region": self.region,
            "source_cpu": hex_u16(self.source_cpu),
            "destination_ppu_start": hex_u16(self.destination_ppu),
            "destination_ppu_end": hex_u16(self.destination_ppu + self.tile_count * 16 - 1),
            "list_cpu_address": hex_u16(self.list_cpu_address),
            "raw_entry_hex": self.raw_entry_hex,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class ScriptEntry:
    table_index: int
    cpu_address: int
    room_id: int
    handler_index: int
    parameter: int
    raw_record_hex: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "table_index": self.table_index,
            "cpu_address": hex_u16(self.cpu_address),
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "handler_index": self.handler_index,
            "parameter": self.parameter,
            "parameter_hex": f"0x{self.parameter:02X}",
            "raw_record_hex": self.raw_record_hex,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class ObjectGraphicsRecord:
    record_index: int
    table_cpu_address: int
    room_id: int
    field3_spawnable: int
    source_cpu: int
    raw_record_hex: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_index": self.record_index,
            "table_cpu_address": hex_u16(self.table_cpu_address),
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "field3_spawnable": self.field3_spawnable,
            "field3_spawnable_hex": f"0x{self.field3_spawnable:02X}",
            "source_cpu": hex_u16(self.source_cpu),
            "raw_record_hex": self.raw_record_hex,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class ScriptedTransition:
    record_index: int
    cpu_address: int
    trigger_x: int
    trigger_y: int
    source_room: int
    dest_camera: int
    dest_a3: int
    dest_room: int
    flag_index: int
    raw_tail_hex: str
    raw_record_hex: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_index": self.record_index,
            "cpu_address": hex_u16(self.cpu_address),
            "trigger_x": self.trigger_x,
            "trigger_x_hex": hex_u16(self.trigger_x),
            "trigger_y": self.trigger_y,
            "trigger_y_hex": f"${self.trigger_y:02X}",
            "source_room": self.source_room,
            "source_room_hex": f"0x{self.source_room:02X}",
            "dest_camera": self.dest_camera,
            "dest_camera_hex": hex_u16(self.dest_camera),
            "dest_a3": self.dest_a3,
            "dest_a3_hex": f"${self.dest_a3:02X}",
            "dest_room": self.dest_room,
            "dest_room_hex": f"0x{self.dest_room:02X}",
            "flag_index": self.flag_index,
            "flag_index_hex": f"0x{self.flag_index:02X}",
            "raw_tail_hex": self.raw_tail_hex,
            "tail_semantics": (
                "UNKNOWN: 4 trailing bytes preserved verbatim; nonzero for records 0-7."
                if self.raw_tail_hex != "00000000" else "zero"
            ),
            "raw_record_hex": self.raw_record_hex,
            "classification": "STATIC",
        }


@dataclass(frozen=True)
class DescriptorTableRef:
    bank: int
    pointer_cpu: int
    rooms: tuple[int, ...]
    map_bytes_read: int
    referenced_indices: tuple[int, ...]
    max_index: int
    required_records: int
    required_bytes: int
    required_end_cpu: int
    within_bank_window: bool
    unreferenced_indices_in_required_extent: tuple[int, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "bank": self.bank,
            "pointer_cpu": hex_u16(self.pointer_cpu),
            "rooms": list(self.rooms),
            "rooms_hex": [f"0x{r:02X}" for r in self.rooms],
            "map_bytes_read": self.map_bytes_read,
            "unique_referenced_indices": len(self.referenced_indices),
            "referenced_indices": list(self.referenced_indices),
            "max_index": self.max_index,
            "required_records": self.required_records,
            "required_bytes": self.required_bytes,
            "required_end_cpu": hex_u16(self.required_end_cpu),
            "within_bank_window": self.within_bank_window,
            "unreferenced_indices_in_required_extent": list(
                self.unreferenced_indices_in_required_extent
            ),
            "declared_length_status": "UNKNOWN",
            "tail_note": DESCRIPTOR_TAIL_NOTE,
            "classification": "STATIC / DERIVED",
        }


@dataclass(frozen=True)
class RoomInventory:
    prg_sha256: str
    rom_sha256: str
    t01_pointers: tuple[dict[str, Any], ...]
    room_headers: tuple[RoomHeader, ...]
    descriptor_tables: tuple[DescriptorTableRef, ...]
    room_maps: tuple[RoomMap, ...]
    inline_chr_lists: dict[int, tuple[InlineChrEntry, ...]]
    inline_list_pointers: dict[int, int | None]
    t02_script_entries: tuple[ScriptEntry, ...]
    t02_sentinel: dict[str, Any]
    t13_records: tuple[ObjectGraphicsRecord, ...]
    t13_standard_room_matches: dict[int, tuple[int, ...]]
    exits: dict[int, tuple[ExitTrigger, ...]]
    scripted_transitions: tuple[ScriptedTransition, ...]
    special_stubs: dict[str, Any]
    reachability: dict[str, Any]
    classifications: dict[str, Any]
    anomalies: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "rom-inspector-phase7-room-descriptor-inventory/1",
            "module": MODULE_IDENTITY,
            "module_version": MODULE_VERSION,
            "inputs": {
                "rom_path": ROM_RELATIVE_PATH,
                "rom_sha256": self.rom_sha256,
                "prg_path": PRG_RELATIVE_PATH,
                "prg_sha256": self.prg_sha256,
            },
            "epistemic_legend": {
                "STATIC": "read or derived directly from ROM bytes / static disassembly",
                "DERIVED": "computed from static structures (not runtime-observed)",
                "OBSERVED": "observed in an existing runtime artifact",
                "UNKNOWN": "not established",
                "rule": "static reachability is not runtime reachability",
            },
            "summaries": {
                "t01_pointer_count": len(self.t01_pointers),
                "normal_room_header_count": sum(1 for h in self.room_headers if h.is_standard_header),
                "descriptor_table_count": len(self.descriptor_tables),
                "room_map_count": len(self.room_maps),
                "inline_entry_count": sum(len(v) for v in self.inline_chr_lists.values()),
                "inline_unique_source_block_count": self.classifications["inline_unique_source_block_count"],
                "t02_script_entry_count": len(self.t02_script_entries),
                "t02_room_count": len({e.room_id for e in self.t02_script_entries}),
                "t13_record_count": len(self.t13_records),
                "t13_standard_room_match_count": len(self.t13_standard_room_matches),
                "exit_list_count": len(self.exits),
                "scripted_transition_count": len(self.scripted_transitions),
                "statically_reachable_normal_room_count": len(
                    self.reachability["statically_reachable_normal_rooms"]
                ),
                "runtime_observed_normal_rooms": list(self.reachability["runtime_observed_normal_rooms"]),
            },
            "t01_pointers": list(self.t01_pointers),
            "room_headers": [h.to_dict() for h in self.room_headers],
            "descriptor_tables": [t.to_dict() for t in self.descriptor_tables],
            "room_maps": [m.to_dict() for m in self.room_maps],
            "inline_chr_lists": {
                f"0x{room_id:02X}": {
                    "list_pointer": (
                        hex_u16(self.inline_list_pointers[room_id])
                        if self.inline_list_pointers.get(room_id) is not None else None
                    ),
                    "entries": [e.to_dict() for e in entries],
                    "entry_count": len(entries),
                }
                for room_id, entries in sorted(self.inline_chr_lists.items())
            },
            "t02_script_table": {
                "entries": [e.to_dict() for e in self.t02_script_entries],
                "sentinel": self.t02_sentinel,
                "missing_standard_rooms": list(self.classifications["t02_missing_standard_rooms"]),
            },
            "t13_object_graphics": {
                "records": [r.to_dict() for r in self.t13_records],
                "standard_room_matches": {
                    f"0x{room_id:02X}": list(matches)
                    for room_id, matches in sorted(self.t13_standard_room_matches.items())
                },
                "zero_match_standard_rooms": list(self.classifications["t13_zero_match_rooms"]),
            },
            "exit_lists": {
                f"0x{room_id:02X}": [e.to_dict() for e in triggers]
                for room_id, triggers in sorted(self.exits.items())
            },
            "scripted_transitions": [t.to_dict() for t in self.scripted_transitions],
            "special_stubs": self.special_stubs,
            "reachability": self.reachability,
            "classifications": self.classifications,
            "anomalies": list(self.anomalies),
            "unresolved_items": {
                "header_fields": list(HEADER_UNRESOLVED_FIELDS),
                "descriptor_table_tails": DESCRIPTOR_TAIL_NOTE,
                "special_stub_conditions": SPECIAL_STUB_TARGETS_NOTE,
            },
        }


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_t01_pointers(prg: cv.BankedPrg) -> list[dict[str, Any]]:
    raw = prg.read_range(T01_TABLE_BANK, T01_TABLE_CPU, T01_ENTRIES * 2)
    pointers: list[dict[str, Any]] = []
    for index in range(T01_ENTRIES):
        value = raw[index * 2] | (raw[index * 2 + 1] << 8)
        pointers.append({
            "room_id": index,
            "room_id_hex": f"0x{index:02X}",
            "pointer": value,
            "pointer_hex": hex_u16(value),
            "table_cpu_address": hex_u16(T01_TABLE_CPU + index * 2),
            "raw_pointer_hex": raw[index * 2:index * 2 + 2].hex(),
            "classification": "STATIC",
        })
    return pointers


def parse_t01_headers(prg: cv.BankedPrg) -> list[RoomHeader]:
    """Parse all 51 T01 entries; index ``0x32`` is kept as a non-header anomaly."""

    headers: list[RoomHeader] = []
    for index in range(T01_ENTRIES):
        pointer = prg.read_u16_le(T01_TABLE_BANK, T01_TABLE_CPU + index * 2)
        if index == SPECIAL_T01_INDEX:
            raw = prg.read_range(ROOM_HEADER_BANK, pointer, ROOM_HEADER_SIZE)
            headers.append(RoomHeader(
                room_id=index,
                header_pointer=pointer,
                raw_bytes=raw,
                is_standard_header=False,
                width_in_4tile_blocks=None,
                start_coord_word=None,
                descriptor_table_pointer=None,
                descriptor_table_bank=None,
                exit_list_pointer_1=None,
                exit_list_pointer_2=None,
                palette_block_pointer=None,
                inline_chr_list_pointer=None,
                description_text_pointer=None,
                map_pointer=None,
                aux_pointer_1=None,
                aux_pointer_2=None,
                anomalies=(
                    "T01 entry 0x32 points to $8FD6, which is not a valid 22-byte room header; "
                    "handled by the special case at bank 0 $8485 (room ID conditionally rewritten "
                    "to $18). Raw header bytes are preserved verbatim and fields are not interpreted.",
                ),
            ))
            continue
        raw = prg.read_range(ROOM_HEADER_BANK, pointer, ROOM_HEADER_SIZE)
        def u16(offset: int) -> int:
            return raw[offset] | (raw[offset + 1] << 8)
        anomalies: list[str] = []
        if raw[9] not in (3, 4, 5, 9):
            anomalies.append(f"descriptor table bank {raw[9]} outside documented set 3/4/5/9")
        headers.append(RoomHeader(
            room_id=index,
            header_pointer=pointer,
            raw_bytes=raw,
            is_standard_header=True,
            width_in_4tile_blocks=raw[0],
            start_coord_word=u16(1),
            descriptor_table_pointer=u16(3),
            descriptor_table_bank=raw[9],
            exit_list_pointer_1=u16(5),
            exit_list_pointer_2=u16(7),
            aux_pointer_1=u16(10),
            palette_block_pointer=u16(12),
            inline_chr_list_pointer=u16(14),
            description_text_pointer=u16(16),
            aux_pointer_2=u16(18),
            map_pointer=u16(20),
            anomalies=tuple(anomalies),
        ))
    return headers


def parse_room_maps(prg: cv.BankedPrg, headers: list[RoomHeader]) -> list[RoomMap]:
    maps: list[RoomMap] = []
    for header in headers:
        if not header.is_standard_header:
            continue
        assert header.map_pointer is not None and header.width_in_4tile_blocks is not None
        byte_count = header.width_in_4tile_blocks * 6
        raw = prg.read_range(ROOM_MAP_BANK, header.map_pointer, byte_count)
        unique = sorted(set(raw))
        maps.append(RoomMap(
            room_id=header.room_id,
            pointer_cpu=header.map_pointer,
            bank=ROOM_MAP_BANK,
            width_in_4tile_blocks=header.width_in_4tile_blocks,
            byte_count=byte_count,
            raw_hex=raw.hex(),
            unique_descriptor_count=len(unique),
            max_descriptor_index=max(raw) if raw else 0,
        ))
    return maps


def parse_descriptor_tables(
    prg: cv.BankedPrg,
    headers: list[RoomHeader],
    maps: list[RoomMap],
) -> list[DescriptorTableRef]:
    map_by_room = {room_map.room_id: room_map for room_map in maps}
    grouped: dict[tuple[int, int], list[int]] = {}
    for header in headers:
        if not header.is_standard_header:
            continue
        assert header.descriptor_table_bank is not None and header.descriptor_table_pointer is not None
        grouped.setdefault(
            (header.descriptor_table_bank, header.descriptor_table_pointer), []
        ).append(header.room_id)
    tables: list[DescriptorTableRef] = []
    for (bank, pointer), room_ids in sorted(grouped.items()):
        indices: set[int] = set()
        map_bytes_read = 0
        for room_id in room_ids:
            room_map = map_by_room[room_id]
            map_bytes_read += room_map.byte_count
            table_raw = prg.read_range(ROOM_MAP_BANK, room_map.pointer_cpu, room_map.byte_count)
            indices.update(table_raw)
        max_index = max(indices) if indices else 0
        required_records = max_index + 1
        required_bytes = required_records * T08_DESCRIPTOR_SIZE
        required_end = pointer + required_bytes - 1
        base = prg.bank_base(bank)
        within = pointer >= base and required_end < base + prg.bank_size
        if not within:
            raise cv.SpecificationError(
                f"descriptor table bank {bank} {hex_u16(pointer)} extent ends at "
                f"{hex_u16(required_end)} outside bank window"
            )
        unreferenced = tuple(i for i in range(required_records) if i not in indices)
        tables.append(DescriptorTableRef(
            bank=bank,
            pointer_cpu=pointer,
            rooms=tuple(sorted(room_ids)),
            map_bytes_read=map_bytes_read,
            referenced_indices=tuple(sorted(indices)),
            max_index=max_index,
            required_records=required_records,
            required_bytes=required_bytes,
            required_end_cpu=required_end,
            within_bank_window=within,
            unreferenced_indices_in_required_extent=unreferenced,
        ))
    return tables


def parse_inline_chr_lists(
    prg: cv.BankedPrg,
    headers: list[RoomHeader],
) -> tuple[dict[int, tuple[InlineChrEntry, ...]], dict[int, int | None]]:
    lists: dict[int, tuple[InlineChrEntry, ...]] = {}
    pointers: dict[int, int | None] = {}
    for header in headers:
        if not header.is_standard_header:
            lists[header.room_id] = ()
            pointers[header.room_id] = None
            continue
        pointers[header.room_id] = header.inline_chr_list_pointer
        parsed = cv.parse_room_inline_chr_list(prg, header.room_id)
        entries = tuple(
            InlineChrEntry(
                room_id=header.room_id,
                entry_index=entry["entry_index"],
                bank=entry["bank"],
                tile_count=entry["tile_count"],
                addr_unit=entry["addr_unit"],
                region_selector=entry["region_selector"],
                region=entry["region"],
                source_cpu=entry["source_cpu"],
                destination_ppu=entry["destination_ppu"],
                list_cpu_address=entry["list_cpu_address"],
                raw_entry_hex=entry["raw_entry_hex"],
            )
            for entry in parsed["entries"]
        )
        lists[header.room_id] = entries
    return lists, pointers


def parse_script_table(prg: cv.BankedPrg) -> tuple[list[ScriptEntry], dict[str, Any]]:
    entries: list[ScriptEntry] = []
    sentinel: dict[str, Any] | None = None
    for index in range(T02_MAX_RECORDS):
        address = T02_TABLE_CPU + index * T02_RECORD_SIZE
        raw = prg.read_range(T02_TABLE_BANK, address, T02_RECORD_SIZE)
        if raw == T02_SENTINEL:
            sentinel = {
                "sentinel_index": index,
                "cpu_address": hex_u16(address),
                "raw_hex": raw.hex(),
                "classification": "STATIC",
            }
            break
        entries.append(ScriptEntry(
            table_index=index,
            cpu_address=address,
            room_id=raw[0],
            handler_index=raw[1],
            parameter=raw[2],
            raw_record_hex=raw.hex(),
        ))
    if sentinel is None:
        raise cv.DecodeError("T02 script table sentinel FF 33 04 not found within scan bound")
    info = {
        "table_bank": T02_TABLE_BANK,
        "table_cpu": hex_u16(T02_TABLE_CPU),
        "entry_count": len(entries),
        "room_count": len({entry.room_id for entry in entries}),
        "handler_index_min": min(entry.handler_index for entry in entries),
        "handler_index_max": max(entry.handler_index for entry in entries),
        "sentinel": sentinel,
        "missing_standard_rooms": sorted(
            set(range(NORMAL_ROOM_COUNT)) - {entry.room_id for entry in entries}
        ),
        "classification": "STATIC",
    }
    return entries, info


def parse_t13_objects(prg: cv.BankedPrg) -> tuple[list[ObjectGraphicsRecord], dict[int, tuple[int, ...]], list[int], dict[str, Any]]:
    parsed = cv.parse_room_object_table(prg)
    records = [
        ObjectGraphicsRecord(
            record_index=rec["index"],
            table_cpu_address=rec["table_cpu_address"],
            room_id=rec["room_id"],
            field3_spawnable=rec["field3_spawnable"],
            source_cpu=rec["source_cpu"],
            raw_record_hex=rec["raw_record_hex"],
        )
        for rec in parsed["records"]
    ]
    matches: dict[int, list[int]] = {}
    for rec in records:
        if rec.room_id < NORMAL_ROOM_COUNT and rec.field3_spawnable != 0:
            matches.setdefault(rec.room_id, []).append(rec.record_index)
    match_map = {room_id: tuple(indices) for room_id, indices in sorted(matches.items())}
    zero_match = sorted(set(range(NORMAL_ROOM_COUNT)) - set(match_map))
    meta = {
        "table_cpu_start": hex_u16(parsed["source_table_cpu_start"]),
        "scanned_entries": parsed["scanned_entries"],
        "copied_records_declared": parsed["copied_records_declared"],
        "copied_record_64_first_5_bytes_hex": parsed["copied_record_64_first_5_bytes_hex"],
        "scan_note": parsed["scan_note"],
        "classification": "STATIC",
    }
    return records, match_map, zero_match, meta


def parse_exit_lists(
    prg: cv.BankedPrg,
    headers: list[RoomHeader],
) -> dict[int, tuple[ExitTrigger, ...]]:
    exits: dict[int, tuple[ExitTrigger, ...]] = {}

    def parse_one(pointer: int, list_index: int) -> list[ExitTrigger]:
        triggers: list[ExitTrigger] = []
        for record_index in range(EXIT_MAX_RECORDS):
            address = pointer + record_index * EXIT_RECORD_SIZE
            raw = prg.read_range(EXIT_LIST_BANK, address, EXIT_RECORD_SIZE)
            threshold = raw[0] | (raw[1] << 8)
            triggers.append(ExitTrigger(
                list_index=list_index,
                pointer_cpu=pointer,
                record_cpu=address,
                threshold=threshold,
                target_room=raw[2],
                raw_record_hex=raw.hex(),
            ))
            if threshold == EXIT_TERMINATOR_THRESHOLD:
                return triggers
        raise cv.DecodeError(
            f"exit list at {hex_u16(pointer)} did not terminate within {EXIT_MAX_RECORDS} records"
        )

    for header in headers:
        if not header.is_standard_header:
            continue
        assert header.exit_list_pointer_1 is not None and header.exit_list_pointer_2 is not None
        exits[header.room_id] = tuple(
            parse_one(header.exit_list_pointer_1, 1)
            + parse_one(header.exit_list_pointer_2, 2)
        )
    return exits


def parse_scripted_transitions(prg: cv.BankedPrg) -> list[ScriptedTransition]:
    raw_table = prg.read_range(
        SCRIPTED_TRANSITION_BANK,
        SCRIPTED_TRANSITION_CPU,
        SCRIPTED_TRANSITION_COUNT * SCRIPTED_TRANSITION_SIZE,
    )
    transitions: list[ScriptedTransition] = []
    for index in range(SCRIPTED_TRANSITION_COUNT):
        rec = raw_table[index * SCRIPTED_TRANSITION_SIZE:(index + 1) * SCRIPTED_TRANSITION_SIZE]
        transitions.append(ScriptedTransition(
            record_index=index,
            cpu_address=SCRIPTED_TRANSITION_CPU + index * SCRIPTED_TRANSITION_SIZE,
            trigger_x=rec[0] | (rec[1] << 8),
            trigger_y=rec[2],
            source_room=rec[3],
            dest_camera=rec[4] | (rec[5] << 8),
            dest_a3=rec[6],
            dest_room=rec[7],
            flag_index=rec[8],
            raw_tail_hex=rec[9:].hex(),
            raw_record_hex=rec.hex(),
        ))
    return transitions


def parse_special_room_stubs(prg: cv.BankedPrg) -> dict[str, Any]:
    """Statically extract LDA #imm / STA $93 target pairs from the $E190-$E382 stubs."""

    bank_data = prg.bank_data(cv.FIXED_BANK)
    base = prg.bank_base(cv.FIXED_BANK)
    pc = SPECIAL_STUB_START
    instructions: list[cpu6502.DecodedInstruction] = []
    while pc <= SPECIAL_STUB_END:
        ins = cpu6502.decode(bank_data, pc - base, pc)
        instructions.append(ins)
        pc += ins.length
    targets: list[dict[str, Any]] = []
    for first, second in zip(instructions, instructions[1:]):
        if (
            first.mnemonic == "LDA"
            and first.mode == cpu6502.IMM
            and second.mnemonic == "STA"
            and second.mode in (cpu6502.ZP, cpu6502.ABS)
            and second.value == 0x93
        ):
            targets.append({
                "lda_cpu": hex_u16(first.address),
                "sta_cpu": hex_u16(second.address),
                "target_room": first.value,
                "target_room_hex": f"0x{first.value:02X}",
            })
    unique_targets = sorted({item["target_room"] for item in targets})
    return {
        "stub_range": f"{hex_u16(SPECIAL_STUB_START)}-{hex_u16(SPECIAL_STUB_END)}",
        "room_id_range": "0x7A-0x7F",
        "static_target_pairs": targets,
        "static_target_rooms": unique_targets,
        "static_target_rooms_hex": [f"0x{t:02X}" for t in unique_targets],
        "dynamic_room_selection": (
            "UNKNOWN: stub $E190 writes $93 from $88 (dynamic); $E25D uses JSR $8013/$D0CC "
            "results and branch-dependent targets; conditions not runtime-validated."
        ),
        "classification": "STATIC / UNKNOWN",
    }


def build_static_transition_graph(
    exits: dict[int, tuple[ExitTrigger, ...]],
    transitions: list[ScriptedTransition],
    special_stubs: dict[str, Any],
) -> dict[str, set[int]]:
    edges: dict[int, set[int]] = {room_id: set() for room_id in range(T01_ENTRIES)}
    for room_id, triggers in exits.items():
        for trigger in triggers:
            if trigger.target_room != 0xFF:
                edges[room_id].add(trigger.target_room)
    for transition in transitions:
        edges.setdefault(transition.source_room, set()).add(transition.dest_room)
    stub_targets = set(special_stubs["static_target_rooms"])
    for special_room in range(SPECIAL_STUB_ROOM_MIN, SPECIAL_STUB_ROOM_MAX + 1):
        edges[special_room] = set(stub_targets)
    edges[0x32] = {ROOM_32_REWRITE_TARGET}
    edges[0x33] = {ROOM_33_STUB_TARGET}
    return edges


def compute_static_reachability(
    exits: dict[int, tuple[ExitTrigger, ...]],
    transitions: list[ScriptedTransition],
    special_stubs: dict[str, Any],
) -> dict[str, Any]:
    edges = build_static_transition_graph(exits, transitions, special_stubs)
    seen: set[int] = {0}
    stack: list[int] = [0]
    predecessor: dict[int, int | None] = {0: None}
    while stack:
        current = stack.pop()
        for target in sorted(edges.get(current, ())):
            if target not in seen:
                seen.add(target)
                predecessor[target] = current
                stack.append(target)
    normal_reached = sorted(room for room in seen if room < NORMAL_ROOM_COUNT)
    normal_unreached = sorted(set(range(NORMAL_ROOM_COUNT)) - set(normal_reached))
    special_reached = sorted(room for room in seen if room >= NORMAL_ROOM_COUNT)
    observed = sorted(room for room in OBSERVED_RUNTIME_ROOMS if room < NORMAL_ROOM_COUNT)
    return {
        "edges": {
            f"0x{room_id:02X}": sorted(f"0x{target:02X}" for target in targets)
            for room_id, targets in sorted(edges.items())
        },
        "statically_reachable_normal_rooms": [f"0x{room:02X}" for room in normal_reached],
        "statically_unreachable_normal_rooms": [f"0x{room:02X}" for room in normal_unreached],
        "statically_reachable_special_ids": [f"0x{room:02X}" for room in special_reached],
        "runtime_observed_normal_rooms": [f"0x{room:02X}" for room in observed],
        "runtime_observed_evidence": {
            f"0x{room:02X}": OBSERVED_RUNTIME_ROOMS[room] for room in observed
        },
        "classification": "DERIVED",
        "static_only_warning": (
            "Static graph reachability from room 0 uses exit lists, $A5E1 scripted transitions, "
            "and static special-room stub targets with conditions unresolved. It is NOT runtime "
            "reachability. Runtime observation exists for room 0 only; all other rooms have "
            "runtime reachability UNKNOWN."
        ),
    }


def build_room_inventory(prg: cv.BankedPrg, *, rom_sha256: str | None = None) -> RoomInventory:
    t01_pointers = parse_t01_pointers(prg)
    headers = parse_t01_headers(prg)
    maps = parse_room_maps(prg, headers)
    descriptor_tables = parse_descriptor_tables(prg, headers, maps)
    inline_lists, inline_pointers = parse_inline_chr_lists(prg, headers)
    script_entries, script_info = parse_script_table(prg)
    t13_records, t13_matches, t13_zero_match, t13_meta = parse_t13_objects(prg)
    exits = parse_exit_lists(prg, headers)
    transitions = parse_scripted_transitions(prg)
    stubs = parse_special_room_stubs(prg)
    reachability = compute_static_reachability(exits, transitions, stubs)

    source_blocks: dict[tuple[int, int, int], list[int]] = {}
    list_pointer_rooms: dict[int, list[int]] = {}
    destination_overlap_rooms: list[str] = []
    for room_id, entries in inline_lists.items():
        if inline_pointers.get(room_id) is not None:
            list_pointer_rooms.setdefault(inline_pointers[room_id], []).append(room_id)
        for entry in entries:
            source_blocks.setdefault(
                (entry.bank, entry.source_cpu, entry.tile_count), []
            ).append(room_id)
        ranges = sorted(
            (entry.destination_ppu, entry.destination_ppu + entry.tile_count * 16 - 1)
            for entry in entries
        )
        overlaps = any(
            later[0] <= earlier[1] for earlier, later in zip(ranges, ranges[1:])
        )
        if overlaps:
            destination_overlap_rooms.append(f"0x{room_id:02X}")

    shared_list_pointers = {
        hex_u16(pointer): sorted(f"0x{r:02X}" for r in rooms)
        for pointer, rooms in sorted(list_pointer_rooms.items()) if len(rooms) > 1
    }
    shared_source_blocks = {
        f"bank{block[0]}:{hex_u16(block[1])}:{block[2]}": sorted(f"0x{r:02X}" for r in set(rooms))
        for block, rooms in sorted(source_blocks.items()) if len(set(rooms)) > 1
    }

    # Per-structure classifications.
    room_refs: dict[int, dict[str, Any]] = {}
    for room_id in range(NORMAL_ROOM_COUNT):
        refs: list[str] = ["t01_pointer"]
        if any(entry.room_id == room_id for entry in script_entries):
            refs.append("t02_script_table")
        if room_id in t13_matches:
            refs.append("t13_room_scan")
        if any(t.source_room == room_id for t in transitions):
            refs.append("scripted_transition_source")
        if any(t.dest_room == room_id for t in transitions):
            refs.append("scripted_transition_destination")
        if any(
            trigger.target_room == room_id
            for triggers in exits.values() for trigger in triggers
        ):
            refs.append("exit_target")
        observed = room_id in OBSERVED_RUNTIME_ROOMS
        room_refs[f"0x{room_id:02X}"] = {
            "exists_in_rom": True,
            "referenced_by_structures": refs,
            "referenced_by_room_map": False,
            "referenced_by_room_map_note": (
                "room maps contain descriptor indices, not room IDs"
            ),
            "statically_reachable_from_room_0": (
                f"0x{room_id:02X}" in reachability["statically_reachable_normal_rooms"]
            ),
            "runtime_observed": observed,
            "runtime_reachability": "observed" if observed else "unknown",
        }
    room_refs["0x32"] = {
        "exists_in_rom": True,
        "referenced_by_structures": [
            "t01_pointer", "exit_target", "special_case_$8485"
        ],
        "referenced_by_room_map": False,
        "referenced_by_room_map_note": "room maps contain descriptor indices, not room IDs",
        "is_standard_header": False,
        "statically_reachable_from_room_0": "0x32" in reachability["statically_reachable_special_ids"],
        "runtime_observed": False,
        "runtime_reachability": "unknown",
        "note": "special-case room ID; T01 target $8FD6 is not a 22-byte room header",
    }

    # Descriptor reference classification across all 13 tables for every table
    # record that exists in ROM within the required extent.
    descriptor_classification: dict[str, Any] = {}
    for table in descriptor_tables:
        key = f"bank{table.bank}:{hex_u16(table.pointer_cpu)}"
        descriptor_classification[key] = {
            "rooms_using_table": [f"0x{r:02X}" for r in table.rooms],
            "referenced_indices": list(table.referenced_indices),
            "unreferenced_indices_within_required_extent": list(
                table.unreferenced_indices_in_required_extent
            ),
            "required_records": table.required_records,
            "exists_in_rom_within_required_extent": True,
            "declared_tail_status": "UNKNOWN",
        }

    anomalies: list[dict[str, Any]] = [
        {
            "id": "ANOMALY-ROOM-32",
            "structure": "T01 entry 0x32",
            "detail": (
                "T01 pointer $8FD6 does not describe a valid 22-byte header (first byte 0xDC, "
                "descriptor pointer $0201 bank 2, map $0402). The room is dispatched via a special "
                "case at $8485; fields are not interpreted as a normal header."
            ),
            "classification": "STATIC",
        },
        {
            "id": "ANOMALY-ROOM-10",
            "structure": "room 0x10",
            "detail": (
                "Only normal room absent from T02 script table (0 entries), has an empty inline "
                "CHR list ($B92F starts with $00), 0 T13 matches, and is the only normal room not "
                "statically reachable from room 0 in the static transition graph. Runtime "
                "reachability is UNKNOWN (unreachable is NOT claimed)."
            ),
            "classification": "STATIC / DERIVED",
        },
        {
            "id": "ANOMALY-EXIT-TARGET-SPECIAL-IDS",
            "structure": "exit targets",
            "detail": (
                "Exit targets include special IDs 0x7A-0x7F, 0x32, 0x33 and sentinel 0xFF; these "
                "are not normal room headers. Static stub targets for 0x7A-0x7F are branch- and "
                "state-dependent (UNKNOWN at runtime)."
            ),
            "classification": "STATIC / UNKNOWN",
        },
        {
            "id": "ANOMALY-SCRIPTED-TRANSITION-TAIL",
            "structure": "$A5E1 records 0-7",
            "detail": (
                "Records 0-7 carry nonzero 4-byte tails (e.g. record 0 tail '0d042c34'); semantics "
                "UNKNOWN. Records 8-30 carry zero tails."
            ),
            "classification": "UNKNOWN",
        },
        {
            "id": "ANOMALY-ROOM-33",
            "structure": "special ID 0x33",
            "detail": (
                "Special path $84A5 -> $81C2 sets room $2E and invokes DE1C(5); no normal T01 "
                "header is used for ID 0x33."
            ),
            "classification": "STATIC",
        },
    ]

    classifications = {
        "t02_missing_standard_rooms": [f"0x{r:02X}" for r in script_info["missing_standard_rooms"]],
        "t13_zero_match_rooms": [f"0x{r:02X}" for r in t13_zero_match],
        "inline_unique_source_block_count": len(source_blocks),
        "inline_shared_list_pointers": shared_list_pointers,
        "inline_shared_source_blocks": shared_source_blocks,
        "inline_destination_overlap_rooms": destination_overlap_rooms,
        "rooms": room_refs,
        "descriptor_tables": descriptor_classification,
        "t13_meta": t13_meta,
        "special_stub_static_targets": stubs["static_target_rooms"],
    }

    return RoomInventory(
        prg_sha256=sha256_bytes(prg.prg),
        rom_sha256=rom_sha256 or "",
        t01_pointers=tuple(t01_pointers),
        room_headers=tuple(headers),
        descriptor_tables=tuple(descriptor_tables),
        room_maps=tuple(maps),
        inline_chr_lists=inline_lists,
        inline_list_pointers=inline_pointers,
        t02_script_entries=tuple(script_entries),
        t02_sentinel=script_info,
        t13_records=tuple(t13_records),
        t13_standard_room_matches=t13_matches,
        exits=exits,
        scripted_transitions=tuple(transitions),
        special_stubs=stubs,
        reachability=reachability,
        classifications=classifications,
        anomalies=tuple(anomalies),
    )


def discover_room_inventory(repo_root: Path | str) -> RoomInventory:
    prg = load_prg(repo_root)
    rom_sha = sha256_bytes(load_rom_bytes(repo_root))
    return build_room_inventory(prg, rom_sha256=rom_sha)


__all__ = [
    "MODULE_IDENTITY",
    "MODULE_VERSION",
    "ROM_RELATIVE_PATH",
    "PRG_RELATIVE_PATH",
    "RoomHeader",
    "RoomMap",
    "InlineChrEntry",
    "ScriptEntry",
    "ObjectGraphicsRecord",
    "ScriptedTransition",
    "DescriptorTableRef",
    "ExitTrigger",
    "RoomInventory",
    "load_prg",
    "load_rom_bytes",
    "parse_t01_pointers",
    "parse_t01_headers",
    "parse_descriptor_tables",
    "parse_room_maps",
    "parse_inline_chr_lists",
    "parse_script_table",
    "parse_t13_objects",
    "parse_exit_lists",
    "parse_scripted_transitions",
    "parse_special_room_stubs",
    "compute_static_reachability",
    "build_room_inventory",
    "discover_room_inventory",
]
