"""Phase 7 generic, ROM-derived CHR write operation discovery.

Every operation is emitted as a Phase 6-compatible ``ChrWriteOperation`` so the
frozen ``rom_inspector.chr_ram_timeline`` engine can apply it unchanged.

Discovery is deterministic and uses only ROM-derived pointers, indices, banks
and loader arguments parsed from the PRG image.  No room-0 addresses are
hardcoded in generic discovery functions: room-0 results emerge from the same
generic code path as every other normal room.

Path operation sets modelled from static inspection of the ROM:

* ``intro_prelude``        - observed room-0 title/logo/intro graphics sequence
                             (FA45(0), DE1C(0..3), FA45(14), DE1C(23)).
* ``new_game_transition``  - the $EF14 transition path: $92AA (FA45(1),
                             DE1C(7), clear, DE1C(8)), $8001 game-init DE1C(4),
                             $882D DE1C(6), $C1E3 DE1C(0..3), then room enter
                             ($C500 -> $C1E3 DE1C(0..3) + inline list, then
                             $888D HUD + T13 object DEA2), then final $EF5A
                             DE1C(4).
* ``room_change``          - ordinary room-to-room transition via
                             $83E9 -> $845E -> $8444: room enter only.  No
                             $92AA, no $8001 init, no $882D/DE1C(6), no final
                             DE1C(4); unwritten bytes persist from prior state.

Runtime traces and emulator snapshots are never read here.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

try:  # package import
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import chr_ram_timeline as tl
except ImportError:  # direct script execution fallback
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import chr_ram_timeline as tl

ChrWriteOperation = tl.ChrWriteOperation

MODULE_IDENTITY = "rom_inspector.chr_operation_discovery"
MODULE_VERSION = "1.0.0"

NORMAL_ROOM_COUNT = 50
SPECIAL_ROOM_IDS = (0x32, 0x33)
OBJECT_SOURCE_BANK = cv.OBJECT_SOURCE_BANK
OBJECT_TILE_COUNT = cv.OBJECT_TILE_COUNT
FIRST_HUD_TILE_ADDRESS = cv.FIRST_HUD_TILE_ADDRESS
ROOM_ENTRY_TILE_ADDRESS_BASE = cv.ROOM_ENTRY_TILE_ADDRESS_BASE
NAMETABLE_TRANSITION_BANK = 8
NAMETABLE_TRANSITION_CPU = 0x82DC

DEA2_DWORKING = "DEBF byte-oriented 16-byte tile-row RLE decoder (fixed bank $DEBF-$DF1D; reused from chr_ram_verifier)"
FA94_DECODER_NAME = "FA94 bit-packed 16-byte-unit bitstream decoder (fixed bank $FA94-$FBDB)"
FA94_CLEAR_DECODER_NAME = "explicit zero fill ($92AA clear loop; 4,096 x $00)"

# Paths whose operation sets are established well enough to discover.
PATH_INTRO_PRELUDE = "intro_prelude"
PATH_NEW_GAME_TRANSITION = "new_game_transition"
PATH_ROOM_CHANGE = "room_change"
SUPPORTED_PATHS = (PATH_INTRO_PRELUDE, PATH_NEW_GAME_TRANSITION, PATH_ROOM_CHANGE)

# Documented loader semantics registry.  Each entry is metadata only; the
# actual ROM-derived arguments are read from the PRG on every discovery call.
LOADER_SEMANTICS: dict[str, dict[str, Any]] = {
    "DE1C": {
        "routine": "$DE1C -> $DEBF",
        "source_kind": "t12_de1c_table",
        "table": "T12 table at bank 15 $DD59-$DE1B, 39 x 5-byte entries",
        "decoder": DEA2_DWORKING,
        "arguments": "5-bit index A selects T12 entry; entry carries bank, tile_count, addr_unit and source pointer",
        "evidence": "STATIC: chr_ram_verifier.parse_de1c_table + Phase 6 decode_de1c_index",
    },
    "C1E3": {
        "routine": "$C1E3 -> $DE1C(0..3)",
        "source_kind": "c1e3_initial_graphics",
        "table": "T12 entries 0,1,2,3",
        "decoder": DEA2_DWORKING,
        "arguments": "no arguments; fixed sequential DE1C(0..3) loop",
        "call_sites": ("$EF43 (new-game/transition path)", "$C6B7 (inside $C500 on every normal room enter)"),
        "evidence": "STATIC: PHASE_7_INSPECTION_REPORT.md sections 2.5 and 3.1",
    },
    "INLINE": {
        "routine": "$C6C2-$C6FF room inline CHR list -> $DEBF",
        "source_kind": "room_inline_chr_list",
        "table": "per-room inline list pointer at room header offset 14-15 (bank 1)",
        "decoder": DEA2_DWORKING,
        "arguments": "5-byte entries [bank, tile_count, addr_unit, src_lo, src_hi]; $FF decrements region selector",
        "evidence": "STATIC: chr_ram_verifier.parse_room_inline_chr_list; PHASE_7_INSPECTION_REPORT.md section 2.3",
    },
    "DEA2_HUD": {
        "routine": "$888D -> $8920 -> $DEA2 -> $DEBF (4 HUD slots)",
        "source_kind": "room_object_table_entry0",
        "table": "T13 fixed bank $F599 entry 0",
        "decoder": DEA2_DWORKING,
        "arguments": "4 slots at tile addr units $D7,$DB,$DF,$E3; bank $19=3; 4 tiles each",
        "evidence": "STATIC: chr_ram_verifier.build_object_block_specs; PHASE_7_INSPECTION_REPORT.md section 2.4",
    },
    "DEA2_OBJECT": {
        "routine": "$888D scan of 64 T13 records -> $8920 -> $DEA2 -> $DEBF",
        "source_kind": "room_object_table_room_scan",
        "table": "T13 fixed bank $F599 64 x 10-byte records",
        "decoder": DEA2_DWORKING,
        "arguments": "records with record[0] == room_id and record[3] != 0; destination addr units from $E7 + 4*match",
        "evidence": "STATIC: chr_ram_verifier.build_object_block_specs; PHASE_7_INSPECTION_REPORT.md section 2.4",
    },
    "FA45": {
        "routine": "$FA45 -> $FA94",
        "source_kind": "t11_fa45_table",
        "table": "T11 fixed bank $F9FD-$FA44, 18 x 4-byte entries",
        "decoder": FA94_DECODER_NAME,
        "arguments": "index A selects T11 entry (bank, source pointer, addr unit, region bit)",
        "evidence": "STATIC: chr_ram_timeline.parse_t11_table + decode_fa45_index",
    },
    "CLEAR_92AA": {
        "routine": "$92AA clear loop",
        "source_kind": "rom_instruction_clear_loop",
        "table": "$92C1-$92D3 instructions in bank 8",
        "decoder": FA94_CLEAR_DECODER_NAME,
        "arguments": "fixed: 256 x 16 writes of $00 to PPU/CHR-RAM $0000-$0FFF",
        "evidence": "STATIC: Phase 6 explicit fill specification; PHASE_7_INSPECTION_REPORT.md section 2.5",
    },
}

BASE_LIMITATIONS = (
    "Phase 7 generic ROM-derived static discovery; static reconstruction is not runtime reachability.",
    "Operation ordering and execution frames are supplied by the scenario definition, not inferred here.",
    "Runtime trace/capture bytes are never inputs to static decoding.",
    "Path gating conditions (e.g. $8444 $94 != $FF, special rooms, script branches) are not runtime-validated for unobserved rooms.",
)


def _u16(lo: int, hi: int) -> int:
    return lo | (hi << 8)


def _decode_debf_block(prg: cv.BankedPrg, bank: int, source_cpu: int, tile_count: int) -> tuple[bytes, int]:
    base = prg.bank_base(bank)
    if not base <= source_cpu < base + prg.bank_size:
        raise cv.SpecificationError(
            f"source {source_cpu:#06x} outside physical bank {bank} window"
        )
    bank_data = prg.bank_data(bank)
    start_offset = source_cpu - base
    decoded, end_offset = cv.debf_decode_bank(bank_data, start_offset, tile_count)
    consumed = end_offset - start_offset
    if start_offset + consumed > len(bank_data):
        raise cv.SpecificationError("DEBF source crosses bank boundary")
    return decoded, consumed


def _source_offsets(prg: cv.BankedPrg, bank: int, start_cpu: int, end_cpu: int) -> dict[str, int]:
    prg_start = prg.cpu_to_prg_offset(bank, start_cpu)
    prg_end = prg.cpu_to_prg_offset(bank, end_cpu)
    return {
        "source_prg_offset": prg_start,
        "source_prg_end_offset": prg_end,
        "source_file_offset": cv.NES2_HEADER_SIZE + prg_start,
        "source_file_end_offset": cv.NES2_HEADER_SIZE + prg_end,
    }


def _make_decoded_op(
    *,
    operation_id: str,
    operation_type: str,
    label: str,
    loader: str,
    source_kind: str,
    source_function: str,
    prg: cv.BankedPrg,
    bank: int,
    source_cpu: int,
    source_cpu_range: tuple[int, int],
    destination_start: int,
    decoded: bytes,
    decoder: str,
    table_reference: str,
    table_index: int | None,
    call_context: str,
    runtime_note: str,
    provenance: str,
    units_count: int | None = None,
    extra_limitations: Sequence[str] = (),
    confidence: str = "STRONGLY INFERRED",
) -> ChrWriteOperation:
    offsets = _source_offsets(prg, bank, source_cpu_range[0], source_cpu_range[1])
    return ChrWriteOperation(
        operation_id=operation_id,
        sequence_number=None,
        operation_type=operation_type,
        label=label,
        loader=loader,
        source_kind=source_kind,
        source_function=source_function,
        source_cpu_address=source_cpu,
        physical_prg_bank=bank,
        source_cpu_range=source_cpu_range,
        destination_start=destination_start,
        decoded_size=len(decoded),
        decoder=decoder,
        data=bytes(decoded),
        runtime_frame_start=None,
        runtime_frame_end=None,
        runtime_call_frame=None,
        observed_writer_pc=(),
        observed_static_store_pcs=(),
        evidence_refs=("EVD-0001", "EVD-0007"),
        derivation_class="statically_reconstructed",
        runtime_observation="not_recorded",
        confidence=confidence,
        limitations=tuple(BASE_LIMITATIONS) + tuple(extra_limitations),
        table_reference=table_reference,
        table_index=table_index,
        call_context=call_context,
        runtime_note=runtime_note,
        provenance=provenance,
        units_count=units_count,
        source_bytes_consumed=source_cpu_range[1] - source_cpu_range[0] + 1,
        **offsets,
    )


KIND_CODES = {
    "fa45_bitstream_decode": "FA45",
    "de1c_tile_rle_decode": "DE1C",
    "explicit_fill": "CLEAR",
    "room_inline_tile_rle_decode": "INLINE",
    "dea2_tile_rle_decode": "DEA2",
}


def _kind_code(op: ChrWriteOperation) -> str:
    if op.operation_type == "dea2_tile_rle_decode":
        if op.source_kind == "room_object_table_entry0":
            return "HUD"
        if op.source_kind == "room_object_table_room_scan":
            return "OBJ"
    return KIND_CODES.get(op.operation_type, "OP")


def assign_unique_ids(operations: Sequence[ChrWriteOperation], prefix: str) -> list[ChrWriteOperation]:
    """Deterministically renumber operation IDs as prefix-KIND-nnn in order."""

    counters: dict[str, int] = {}
    renamed: list[ChrWriteOperation] = []
    for op in operations:
        code = _kind_code(op)
        counters[code] = counters.get(code, 0) + 1
        from dataclasses import replace as _replace

        renamed.append(_replace(op, operation_id=f"{prefix}-{code}-{counters[code]:03d}"))
    return renamed


def _validate_room_id(room_id: int) -> None:
    if not isinstance(room_id, int) or not 0 <= room_id < NORMAL_ROOM_COUNT:
        if room_id in SPECIAL_ROOM_IDS:
            raise cv.SpecificationError(
                f"room 0x{room_id:02X} is a special-room path without a standard 22-byte header; "
                "generic normal-room discovery does not cover it"
            )
        raise cv.SpecificationError(f"room id {room_id!r} is not a normal room 0x00-0x31")


# ---------------------------------------------------------------------------
# Individual loader discoveries
# ---------------------------------------------------------------------------

def discover_de1c_ops(
    prg: cv.BankedPrg,
    indices: Sequence[int],
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Discover DE1C operations for arbitrary T12 indices from ROM table values."""

    operations: list[ChrWriteOperation] = []
    for position, index in enumerate(indices, start=1):
        result = tl.decode_de1c_index(prg, index)
        entry = result["entry"]
        context = cv.DE1C_CONTEXT.get(index)
        call_context = (
            context["call_context"] if context
            else f"$DE1C table entry {index} (generic T12 entry; not in Phase 5 DE1C_CONTEXT subset)"
        )
        provenance = (
            f"T12 entry {index} at ${cv.DE1C_TABLE_CPU + index * 5:04X} (raw record "
            f"{entry.get('raw_record_hex', '')}); bank {result['source_bank']} "
            f"${result['source_cpu_start']:04X} -> {tl.hex_u16(result['destination_start'])}; "
            "$DE1C-$DEBF fixed-bank decoder reused from chr_ram_verifier."
        )
        operations.append(_make_decoded_op(
            operation_id=f"{prefix}-DE1C-{position:03d}",
            operation_type="de1c_tile_rle_decode",
            label=f"DE1C({index})",
            loader="$DE1C -> $DEBF",
            source_kind="t12_de1c_table",
            source_function="$DE1C -> $DEBF",
            prg=prg,
            bank=result["source_bank"],
            source_cpu=result["source_cpu_start"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder=DEA2_DWORKING,
            table_reference=f"T12 $DD59-$DE1B entry {index}",
            table_index=index,
            call_context=call_context,
            runtime_note=(
                f"Static discovery of T12 entry {index} ({result['tile_count']} tiles, "
                f"{result['decoded_size']} bytes); runtime frame not established by discovery."
            ),
            provenance=provenance,
            units_count=None,
        ))
    return operations


def discover_c1e3_ops(prg: cv.BankedPrg, *, prefix: str = "DISC") -> list[ChrWriteOperation]:
    """Discover the $C1E3 initial gameplay graphics sequence DE1C(0..3)."""

    ops = discover_de1c_ops(prg, (0, 1, 2, 3), prefix=f"{prefix}-C1E3")
    return [
        ChrWriteOperation(**{
            **op.__dict__,
            "call_context": (
                "$C1E3 initial gameplay CHR loader: sequential DE1C(0..3) from "
                f"T12 entry {op.table_index}"
            ),
            "provenance": (
                f"$C1E3 calls DE1C(0..3) (call sites $EF43 and $C6B7); {op.provenance}"
            ),
        })
        for op in ops
    ]


def discover_fa45_ops(
    prg: cv.BankedPrg,
    indices: Sequence[int],
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Discover FA45 operations for arbitrary T11 indices."""

    operations: list[ChrWriteOperation] = []
    for position, index in enumerate(indices, start=1):
        result = tl.decode_fa45_index(prg, index)
        entry = result["entry"]
        operations.append(_make_decoded_op(
            operation_id=f"{prefix}-FA45-{position:03d}",
            operation_type="fa45_bitstream_decode",
            label=f"FA45({index})",
            loader="$FA45 -> $FA94",
            source_kind="t11_fa45_table",
            source_function="$FA45 -> $FA94",
            prg=prg,
            bank=entry["bank"],
            source_cpu=entry["source_cpu"],
            source_cpu_range=(result["source_cpu_start"], result["source_cpu_end"]),
            destination_start=result["destination_start"],
            decoded=result["decoded"],
            decoder=FA94_DECODER_NAME,
            table_reference=f"T11 $F9FD-$FA44 entry {index}",
            table_index=index,
            call_context=(
                f"$FA45 JSR with A={index}; T11 entry {index} at "
                f"${entry['table_cpu_address']:04X}"
            ),
            runtime_note=(
                f"Static discovery of FA45({index}): {result['units_count']} units x 16 bytes = "
                f"{result['decoded_size']} bytes; stream consumed through "
                f"{tl.hex_u16(result['source_cpu_end'])}."
            ),
            provenance=(
                f"T11 entry {index} at ${entry['table_cpu_address']:04X} (raw "
                f"{entry['raw_record_hex']}); bank {entry['bank']} "
                f"${entry['source_cpu']:04X} -> {tl.hex_u16(entry['destination_ppu'])}; "
                "$FA45/$FA94 fixed-bank decoder."
            ),
            units_count=result["units_count"],
        ))
    return operations


def discover_inline_ops(
    prg: cv.BankedPrg,
    room_id: int,
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Discover every inline CHR list entry for a normal room."""

    _validate_room_id(room_id)
    parsed = cv.parse_room_inline_chr_list(prg, room_id)
    operations: list[ChrWriteOperation] = []
    for entry in parsed["entries"]:
        bank = entry["bank"]
        source_cpu = entry["source_cpu"]
        tile_count = entry["tile_count"]
        decoded, consumed = _decode_debf_block(prg, bank, source_cpu, tile_count)
        destination_start = entry["destination_ppu"]
        if destination_start + len(decoded) - 1 >= tl.CHR_RAM_SIZE:
            raise cv.SpecificationError(
                f"room 0x{room_id:02X} inline entry {entry['entry_index']} destination exceeds CHR-RAM"
            )
        operations.append(_make_decoded_op(
            operation_id=f"{prefix}-INLINE-{entry['entry_index']:03d}",
            operation_type="room_inline_tile_rle_decode",
            label=f"Room inline entry {entry['entry_index']}",
            loader="$C6C2 inline CHR list -> $DEBF",
            source_kind="room_inline_chr_list",
            source_function="$C6C2 inline CHR list -> $DEBF",
            prg=prg,
            bank=bank,
            source_cpu=source_cpu,
            source_cpu_range=(source_cpu, source_cpu + consumed - 1),
            destination_start=destination_start,
            decoded=decoded,
            decoder=DEA2_DWORKING,
            table_reference=(
                f"room {room_id} header inline CHR list entry {entry['entry_index']}"
            ),
            table_index=entry["entry_index"],
            call_context=(
                f"$C500/$C6BA-$C6FF room 0x{room_id:02X} inline CHR list entry "
                f"{entry['entry_index']} (bank {bank}, tiles {tile_count}, "
                f"addr unit ${entry['addr_unit']:02X}, region selector {entry['region_selector']})"
            ),
            runtime_note=(
                f"Static discovery of room 0x{room_id:02X} inline entry {entry['entry_index']}: "
                f"{tile_count} tiles, {len(decoded)} bytes; runtime frame not established."
            ),
            provenance=(
                f"Room 0x{room_id:02X} header inline CHR list entry {entry['entry_index']} at "
                f"${entry['list_cpu_address']:04X} (raw {entry['raw_entry_hex']}); "
                "$C6C2 -> $DEBF; slot list pointer "
                f"{parsed['header']['chr_list_pointer']:#06x}."
            ),
            units_count=None,
        ))
    return operations


def discover_dea2_hud_ops(prg: cv.BankedPrg, *, prefix: str = "DISC") -> list[ChrWriteOperation]:
    """Discover the four $888D HUD slots sourced from T13 entry 0."""

    table = cv.parse_room_object_table(prg)
    entry0 = table["records"][0]
    bank = OBJECT_SOURCE_BANK
    source_cpu = entry0["source_cpu"]
    decoded, consumed = _decode_debf_block(prg, bank, source_cpu, OBJECT_TILE_COUNT)
    operations: list[ChrWriteOperation] = []
    for slot in range(4):
        addr_unit = FIRST_HUD_TILE_ADDRESS + 4 * slot
        destination_start = cv.ppu_address(0, addr_unit)
        operations.append(_make_decoded_op(
            operation_id=f"{prefix}-DEA2-HUD-{slot:03d}",
            operation_type="dea2_tile_rle_decode",
            label=f"Object slot {slot}",
            loader="$DEA2 -> $DEBF",
            source_kind="room_object_table_entry0",
            source_function="$DEA2 -> $DEBF",
            prg=prg,
            bank=bank,
            source_cpu=source_cpu,
            source_cpu_range=(source_cpu, source_cpu + consumed - 1),
            destination_start=destination_start,
            decoded=decoded,
            decoder=DEA2_DWORKING,
            table_reference=f"T13 $F599 entry 0 / DEA2 addr unit ${addr_unit:02X}",
            table_index=0,
            call_context=(
                f"$888D/$8920 HUD slot {slot}: entry 0 source pointer, bank $19=3, "
                f"tile address unit ${addr_unit:02X}"
            ),
            runtime_note=(
                f"Static discovery of HUD slot {slot} from T13 entry 0 (raw "
                f"{entry0['raw_record_hex']}); runtime frame not established."
            ),
            provenance=(
                f"T13 entry 0 at ${entry0['table_cpu_address']:04X} (room byte "
                f"${entry0['room_id']:02X}); source bank {bank} ${source_cpu:04X} -> "
                f"{tl.hex_u16(destination_start)}; $888D/$8920 -> $DEA2 -> $DEBF."
            ),
            units_count=None,
        ))
    return operations


def discover_dea2_object_ops(
    prg: cv.BankedPrg,
    room_id: int,
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Discover room-specific T13 object graphics blocks for a normal room."""

    _validate_room_id(room_id)
    table = cv.parse_room_object_table(prg)
    records = table["records"]
    bank = OBJECT_SOURCE_BANK
    operations: list[ChrWriteOperation] = []
    match_index = 0
    for record in records:
        if record["room_id"] != room_id or record["field3_spawnable"] == 0:
            continue
        addr_unit = ROOM_ENTRY_TILE_ADDRESS_BASE + 4 * match_index
        destination_start = cv.ppu_address(0, addr_unit)
        source_cpu = record["source_cpu"]
        decoded, consumed = _decode_debf_block(prg, bank, source_cpu, OBJECT_TILE_COUNT)
        operations.append(_make_decoded_op(
            operation_id=f"{prefix}-DEA2-OBJ-{match_index:03d}",
            operation_type="dea2_tile_rle_decode",
            label=f"Room entry {record['index']}",
            loader="$DEA2 -> $DEBF",
            source_kind="room_object_table_room_scan",
            source_function="$DEA2 -> $DEBF",
            prg=prg,
            bank=bank,
            source_cpu=source_cpu,
            source_cpu_range=(source_cpu, source_cpu + consumed - 1),
            destination_start=destination_start,
            decoded=decoded,
            decoder=DEA2_DWORKING,
            table_reference=f"T13 $F599 entry {record['index']} / DEA2 addr unit ${addr_unit:02X}",
            table_index=record["index"],
            call_context=(
                f"$888D/$8920 room scan match T13 entry {record['index']}: room id "
                f"0x{record['room_id']:02X}, field3=${record['field3_spawnable']:02X}, "
                f"source pointer ${record['source_cpu']:04X}, tile address unit ${addr_unit:02X}"
            ),
            runtime_note=(
                f"Static discovery of room 0x{room_id:02X} object entry T13 #{record['index']} "
                f"(match {match_index}); runtime frame not established."
            ),
            provenance=(
                f"T13 entry {record['index']} at ${record['table_cpu_address']:04X} (raw "
                f"{record['raw_record_hex']}); source bank {bank} ${source_cpu:04X} -> "
                f"{tl.hex_u16(destination_start)}; $888D scan of 64 records -> $8920 -> $DEA2 -> $DEBF."
            ),
            units_count=None,
        ))
        match_index += 1
    return operations


def discover_transition_clear_op(prg: cv.BankedPrg, *, prefix: str = "DISC") -> ChrWriteOperation:
    """Discover the fixed $92AA clear-loop operation (4,096 x $00 at $0000-$0FFF)."""

    start = tl.CLEAR_DESTINATION_START
    end = tl.CLEAR_DESTINATION_END
    size = end - start + 1
    if size != tl.CLEAR_WRITE_COUNT:
        raise cv.SpecificationError("$92AA clear destination/write count mismatch")
    offsets = _source_offsets(prg, tl.CLEAR_BANK, tl.CLEAR_STORE_CPU, tl.CLEAR_CODE_END)
    offsets["source_prg_end_offset"] = prg.cpu_to_prg_offset(tl.CLEAR_BANK, tl.CLEAR_CODE_END)
    offsets["source_file_end_offset"] = cv.NES2_HEADER_SIZE + offsets["source_prg_end_offset"]
    return ChrWriteOperation(
        operation_id=f"{prefix}-CLEAR-001",
        sequence_number=None,
        operation_type="explicit_fill",
        label="$92AA clear loop",
        loader="$92AA clear loop",
        source_kind="rom_instruction_clear_loop",
        source_function="$92AA clear loop",
        source_cpu_address=tl.CLEAR_STORE_CPU,
        physical_prg_bank=tl.CLEAR_BANK,
        source_cpu_range=(tl.CLEAR_CODE_START, tl.CLEAR_CODE_END),
        destination_start=start,
        decoded_size=size,
        decoder=FA94_CLEAR_DECODER_NAME,
        data=None,
        fill_value=0x00,
        runtime_frame_start=None,
        runtime_frame_end=None,
        runtime_call_frame=None,
        observed_writer_pc=(),
        observed_static_store_pcs=(),
        evidence_refs=("EVD-0001", "EVD-0007"),
        derivation_class="statically_reconstructed",
        runtime_observation="not_recorded",
        confidence="STRONGLY INFERRED",
        limitations=tuple(BASE_LIMITATIONS) + (
            "The $92AA clear loop writes PPU/CHR-RAM $0000-$0FFF, not $2000-$2FFF; the Phase 5 prose target is corrected by I09.",
        ),
        table_reference="$92AA-$93A1; clear code $92C1-$92D3",
        table_index=0,
        call_context="$92AA transition loader: LDX #$00; LDY #$10; STA $2007 at $92CC, after DE1C(7) and before DE1C(8)",
        runtime_note="Static discovery of the fixed clear loop; runtime frame not established.",
        provenance=(
            "Bank 8 $92C1-$92D3 instruction disassembly ($92C1 LDA #$00; $92C3 STA $2006; "
            "$92C6 STA $2006; $92C9 TAX; $92CA LDY #$10; $92CC STA $2007; $92CF DEY; "
            "$92D0 BNE $92CC; $92D2 DEX; $92D3 BNE $92CA)."
        ),
        units_count=None,
        source_bytes_consumed=tl.CLEAR_CODE_END - tl.CLEAR_CODE_START + 1,
        **offsets,
    )


def decode_nametable_transition_stream(prg: cv.BankedPrg) -> dict[str, Any]:
    """Decode the $F9EE/$FA86 FA94 nametable stream at bank 8 $82DC (not CHR)."""

    result = tl.decode_fa94_stream(prg, NAMETABLE_TRANSITION_BANK, NAMETABLE_TRANSITION_CPU)
    decoded = result["decoded"]
    destination_start = 0x2000
    return {
        "stream_id": "nametable_82DC",
        "source_bank": NAMETABLE_TRANSITION_BANK,
        "source_cpu_start": tl.hex_u16(result["source_cpu_start"]),
        "source_cpu_end": tl.hex_u16(result["source_cpu_end"]),
        "decoded_size": len(decoded),
        "consumed_bytes": result["consumed_bytes"],
        "units_count": result["units_count"],
        "first_byte": f"0x{result['first_byte']:02X}",
        "destination_ppu_start": tl.hex_u16(destination_start),
        "destination_ppu_end": tl.hex_u16(destination_start + len(decoded) - 1),
        "decoded_sha256": tl.sha256_bytes(decoded),
        "destination_kind": "nametable",
        "excluded_from_chr_timeline": True,
        "decoded": decoded,
    }


# ---------------------------------------------------------------------------
# Room-enter and path operation sets
# ---------------------------------------------------------------------------

def discover_room_enter_ops(
    prg: cv.BankedPrg,
    room_id: int,
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Operations executed by $C500/$888D on every normal room enter."""

    _validate_room_id(room_id)
    operations: list[ChrWriteOperation] = []
    operations.extend(discover_c1e3_ops(prg, prefix=f"{prefix}-ROOM"))
    operations.extend(discover_inline_ops(prg, room_id, prefix=prefix))
    operations.extend(discover_dea2_hud_ops(prg, prefix=prefix))
    operations.extend(discover_dea2_object_ops(prg, room_id, prefix=prefix))
    return assign_unique_ids(operations, prefix)


def discover_intro_prelude_ops(prg: cv.BankedPrg, *, prefix: str = "DISC") -> list[ChrWriteOperation]:
    """Observed room-0 pre-transition title/logo/intro graphics sequence.

    Static callers of these loaders exist outside the normal room path; this
    sequence is the observed Companion Capture 01 order and is named as a
    separate scenario step rather than assumed for other scenarios.
    """

    operations: list[ChrWriteOperation] = []
    operations.extend(discover_fa45_ops(prg, (0,), prefix=prefix))
    operations.extend(discover_de1c_ops(prg, (0, 1, 2, 3), prefix=prefix))
    operations.extend(discover_fa45_ops(prg, (14,), prefix=prefix))
    operations.extend(discover_de1c_ops(prg, (23,), prefix=prefix))
    return assign_unique_ids(operations, prefix)


def discover_new_game_transition_ops(
    prg: cv.BankedPrg,
    room_id: int,
    *,
    prefix: str = "DISC",
    include_intro_prelude: bool = False,
) -> list[ChrWriteOperation]:
    """New-game/transition path ($EF14-$EF5C) followed by room enter for room_id."""

    _validate_room_id(room_id)
    operations: list[ChrWriteOperation] = []
    if include_intro_prelude:
        operations.extend(discover_intro_prelude_ops(prg, prefix=prefix))
    # $EF2B JSR $92AA: FA45(1), DE1C(7), clear, DE1C(8)
    operations.extend(discover_fa45_ops(prg, (1,), prefix=prefix))
    operations.extend(discover_de1c_ops(prg, (7,), prefix=prefix))
    operations.append(discover_transition_clear_op(prg, prefix=prefix))
    operations.extend(discover_de1c_ops(prg, (8,), prefix=prefix))
    # $EF3D JSR $8001 -> DE1C(4) game-init patch
    operations.extend(discover_de1c_ops(prg, (4,), prefix=prefix))
    # $EF40 JSR $882D -> DE1C(6)
    operations.extend(discover_de1c_ops(prg, (6,), prefix=prefix))
    # $EF43 JSR $C1E3 -> DE1C(0..3)
    operations.extend(discover_c1e3_ops(prg, prefix=f"{prefix}-EF43"))
    # $EF4B JSR $8444 -> $C500 (C1E3 + inline) + $888D (HUD + T13 objects)
    operations.extend(discover_room_enter_ops(prg, room_id, prefix=f"{prefix}-ENTER"))
    # $EF5A JSR $DE1C(4) final patch
    operations.extend(discover_de1c_ops(prg, (4,), prefix=f"{prefix}-FINAL"))
    return assign_unique_ids(operations, prefix)


def discover_room_change_ops(
    prg: cv.BankedPrg,
    room_id: int,
    *,
    prefix: str = "DISC",
) -> list[ChrWriteOperation]:
    """Ordinary room-to-room transition ($83E9 -> $845E -> $8444) for room_id."""

    _validate_room_id(room_id)
    return discover_room_enter_ops(prg, room_id, prefix=prefix)


def discover_path_ops(
    prg: cv.BankedPrg,
    path: str,
    room_id: int,
    *,
    prefix: str = "DISC",
    include_intro_prelude: bool = False,
) -> list[ChrWriteOperation]:
    """Dispatch operation discovery by scenario path name."""

    if path == PATH_INTRO_PRELUDE:
        if room_id != 0:
            raise cv.SpecificationError("intro_prelude is only defined for the room-0 observed prelude")
        return discover_intro_prelude_ops(prg, prefix=prefix)
    if path == PATH_NEW_GAME_TRANSITION:
        return discover_new_game_transition_ops(
            prg, room_id, prefix=prefix, include_intro_prelude=include_intro_prelude
        )
    if path == PATH_ROOM_CHANGE:
        return discover_room_change_ops(prg, room_id, prefix=prefix)
    raise cv.SpecificationError(
        f"unsupported scenario path {path!r}; supported paths: {', '.join(SUPPORTED_PATHS)}"
    )


def discovery_registry_summary() -> dict[str, Any]:
    """Deterministic summary of loader semantics and path eligibility."""

    return {
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "loader_semantics": {key: dict(value) for key, value in sorted(LOADER_SEMANTICS.items())},
        "paths": {
            PATH_INTRO_PRELUDE: {
                "operations": ["FA45(0)", "DE1C(0)", "DE1C(1)", "DE1C(2)", "DE1C(3)", "FA45(14)", "DE1C(23)"],
                "observed_in": "Companion Capture 01 frames 20-330 (room 0); static caller inventory incomplete",
                "limitations": "Only the observed room-0 title/logo/intro sequence is modelled; other screens' callers are UNKNOWN.",
            },
            PATH_NEW_GAME_TRANSITION: {
                "operations": [
                    "FA45(1)", "DE1C(7)", "$92AA clear", "DE1C(8)", "DE1C(4) [$8001 init]",
                    "DE1C(6) [$882D]", "C1E3 DE1C(0..3) [$EF43]", "room enter: C1E3 DE1C(0..3) [$C6B7]",
                    "room inline list", "DEA2 HUD x4", "DEA2 T13 room objects", "DE1C(4) [$EF5A final]",
                ],
                "observed_in": "Companion Capture 01 frames 620-858 (room 0)",
                "limitations": "Assumes normal $94 != $FF load path; script branches not fully modelled.",
            },
            PATH_ROOM_CHANGE: {
                "operations": [
                    "room enter: C1E3 DE1C(0..3) [$C6B7]", "room inline list",
                    "DEA2 HUD x4", "DEA2 T13 room objects",
                ],
                "omits": ["$92AA clear/transition loaders", "$8001 DE1C(4) init", "$882D DE1C(6)", "$EF5A DE1C(4) final"],
                "observed_in": "NOT runtime-observed in Companion Capture 01 ($83E9 hook count 0); static inspection only",
                "limitations": "Static path from $83E9/$845E/$8444; runtime unproven; $94 == $FF early return may skip loading.",
            },
        },
    }


__all__ = [
    "MODULE_IDENTITY",
    "MODULE_VERSION",
    "PATH_INTRO_PRELUDE",
    "PATH_NEW_GAME_TRANSITION",
    "PATH_ROOM_CHANGE",
    "SUPPORTED_PATHS",
    "LOADER_SEMANTICS",
    "discover_de1c_ops",
    "discover_c1e3_ops",
    "discover_fa45_ops",
    "discover_inline_ops",
    "discover_dea2_hud_ops",
    "discover_dea2_object_ops",
    "discover_transition_clear_op",
    "decode_nametable_transition_stream",
    "discover_room_enter_ops",
    "discover_intro_prelude_ops",
    "discover_new_game_transition_ops",
    "discover_room_change_ops",
    "discover_path_ops",
    "discovery_registry_summary",
]
