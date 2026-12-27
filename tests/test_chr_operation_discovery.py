"""Phase 7 tests: generic ROM-derived CHR operation discovery."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from rom_inspector import chr_operation_discovery as od
from rom_inspector import chr_ram_scenarios as sc
from rom_inspector import chr_ram_timeline as tl
from rom_inspector import chr_ram_verifier as cv
from rom_inspector import room_architecture as ra

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def prg() -> cv.BankedPrg:
    return ra.load_prg(REPO_ROOT)


@pytest.fixture(scope="module")
def inventory() -> ra.RoomInventory:
    return ra.discover_room_inventory(REPO_ROOT)


def _apply_ops(ops):
    timeline = sc.ChrRamTimeline()
    for index, op in enumerate(ops, start=1):
        timeline.apply(replace(op, sequence_number=index, operation_id=f"T-{index:03d}"))
    return timeline


def test_room0_generic_all_ops(prg):
    ops = od.discover_room_change_ops(prg, 0, prefix="R0")
    assert len(ops) == 13
    assert [op.operation_type for op in ops].count("de1c_tile_rle_decode") == 4
    assert [op.operation_type for op in ops].count("room_inline_tile_rle_decode") == 4
    assert [op.source_kind for op in ops].count("room_object_table_entry0") == 4
    assert [op.source_kind for op in ops].count("room_object_table_room_scan") == 1
    timeline = _apply_ops(ops)
    coverage = timeline.coverage()
    assert coverage["known_bytes"] == 7584
    assert coverage["unknown_bytes"] == 608
    assert coverage["uncovered_ranges"] == [
        "$07F0-$081F", "$0A90-$0AEF", "$0C90-$0CEF", "$0EB0-$0FFF", "$1D00-$1D1F"
    ]


def test_room0_regression_equivalence_with_phase6(prg):
    phase6_ops = tl.build_phase6_operations(prg)
    generic_ops = (
        od.discover_intro_prelude_ops(prg, prefix="V01")
        + od.discover_new_game_transition_ops(prg, 0, prefix="V02")
    )
    assert len(phase6_ops) == len(generic_ops) == 31
    fields = [
        "operation_type", "destination_start", "decoded_size", "label", "loader",
        "source_kind", "source_function", "source_cpu_address", "physical_prg_bank",
        "source_cpu_range", "source_prg_offset", "source_prg_end_offset",
        "source_file_offset", "source_file_end_offset", "decoder", "table_reference",
        "table_index", "units_count", "source_bytes_consumed",
    ]
    for p6, gen in zip(phase6_ops, generic_ops):
        for field in fields:
            assert getattr(p6, field) == getattr(gen, field), (p6.operation_id, gen.operation_id, field)
        assert p6.resolved_bytes() == gen.resolved_bytes()
    p6_timeline = tl.ChrRamTimeline()
    for op in phase6_ops:
        p6_timeline.apply(op)
    assert p6_timeline.total_writes == 31648
    assert sum(op.decoded_size for op in generic_ops) == 31648
    generic_timeline = _apply_ops(generic_ops)
    assert p6_timeline.reconstruct_at(operation_index=31).reconstructed_bytes() == (
        generic_timeline.reconstruct_at(operation_index=31).reconstructed_bytes()
    )


def test_all_normal_rooms_discover(prg, inventory):
    total_ops = 0
    for room_id in range(50):
        ops = od.discover_room_change_ops(prg, room_id, prefix=f"R{room_id:02X}")
        assert ops, f"room {room_id:02X} produced no operations"
        total_ops += len(ops)
        ids = [op.operation_id for op in ops]
        assert len(ids) == len(set(ids))
        for op in ops:
            assert op.decoded_size > 0
            assert 0 <= op.destination_start
            assert op.destination_end < tl.CHR_RAM_SIZE
            assert op.provenance
            assert op.decoder
            assert op.table_reference
            assert op.source_kind
            assert op.limitations
            assert op.derivation_class == "statically_reconstructed"
            assert op.runtime_observation == "not_recorded"
    assert total_ops == 759


def test_room_0x0E_operations_and_overlap(prg, inventory):
    ops = od.discover_room_change_ops(prg, 0x0E, prefix="V")
    assert len(ops) == 19
    assert [o.operation_type for o in ops].count("de1c_tile_rle_decode") == 4
    inline = [o for o in ops if o.operation_type == "room_inline_tile_rle_decode"]
    assert len(inline) == 6
    assert sum(o.decoded_size for o in inline) == 3936
    assert inline[0].destination_start == 0x1000
    assert inline[0].decoded_size == 3328
    assert inline[1].destination_start == 0x1910
    obj = [o for o in ops if o.source_kind == "room_object_table_room_scan"]
    assert len(obj) == 5
    assert [o.destination_start for o in obj] == [0x0E70, 0x0EB0, 0x0EF0, 0x0F30, 0x0F70]
    assert [o.table_index for o in obj] == [7, 11, 26, 52, 60]
    assert [o.label for o in obj] == ["Room entry 7", "Room entry 11", "Room entry 26", "Room entry 52", "Room entry 60"]
    hud = [o for o in ops if o.source_kind == "room_object_table_entry0"]
    assert len(hud) == 4
    assert [o.destination_start for o in hud] == [0x0D70, 0x0DB0, 0x0DF0, 0x0E30]
    timeline = _apply_ops(ops)
    coverage = timeline.coverage()
    assert coverage["known_bytes"] == 7840
    assert coverage["unknown_bytes"] == 352
    assert coverage["uncovered_ranges"] == [
        "$07F0-$081F", "$0A90-$0ADF", "$0C80-$0CEF", "$0FB0-$0FFF", "$1D00-$1D1F"
    ]
    # Overlap between inline entry 1 ($1000-$1CFF) and entry 2 ($1910-$194F):
    # 64 bytes have write_count 2 and the later inline entry is the final writer.
    for offset in range(0x1910, 0x1950):
        assert timeline.write_count(offset) == 2
        writer = timeline.final_writer(offset)
        assert writer["operation_id"] == "T-006"  # inline entry 2 (6th operation overall)
        assert writer["provenance"]["operation_label"] == "Room inline entry 2"
    assert timeline.write_count(0x1000) == 1
    assert timeline.final_writer(0x1000)["provenance"]["operation_label"] == "Room inline entry 1"


def test_room_0x10_empty_inline_and_no_objects(prg, inventory):
    ops = od.discover_room_change_ops(prg, 0x10, prefix="R10")
    assert len(ops) == 8
    assert [o.operation_type for o in ops] == ["de1c_tile_rle_decode"] * 4 + ["dea2_tile_rle_decode"] * 4
    assert all(o.source_kind == "room_object_table_entry0" for o in ops[4:])
    assert inventory.inline_chr_lists[0x10] == ()
    timeline = _apply_ops(ops)
    assert timeline.coverage()["known_bytes"] == 3776
    assert timeline.coverage()["unknown_bytes"] == 4416


def test_room_specific_0x0F_and_shared_blocks(prg, inventory):
    ops = od.discover_room_change_ops(prg, 0x0F, prefix="R0F")
    obj = [o for o in ops if o.source_kind == "room_object_table_room_scan"]
    assert len(obj) == 5
    inline = [o for o in ops if o.operation_type == "room_inline_tile_rle_decode"]
    assert len(inline) == 8


def test_relocated_header_pointer_proves_rom_driven_discovery(prg):
    """Perturb room 0x0E's inline list pointer to room 0's: discovery must follow the pointer."""
    prg_bytes = bytearray(prg.prg)
    header0e_pointer = prg.read_u16_le(1, 0x8003 + 0x0E * 2)
    header0_pointer = prg.read_u16_le(1, 0x8003 + 0 * 2)
    # Header offset 14-15 is the inline CHR list pointer (bank 1).
    offset_0e = 1 * 0x4000 + (header0e_pointer - 0x8000) + 14
    offset_0 = 1 * 0x4000 + (header0_pointer - 0x8000) + 14
    prg_bytes[offset_0e:offset_0e + 2] = prg_bytes[offset_0:offset_0 + 2]
    mutated = cv.BankedPrg(bytes(prg_bytes))
    original_inline = od.discover_inline_ops(prg, 0x0E, prefix="X")
    relocated_inline = od.discover_inline_ops(mutated, 0x0E, prefix="X")
    room0_inline = od.discover_inline_ops(prg, 0x00, prefix="X")
    assert len(original_inline) == 6
    assert len(relocated_inline) == len(room0_inline) == 4
    assert [o.resolved_bytes() for o in relocated_inline] == [o.resolved_bytes() for o in room0_inline]
    assert [o.destination_start for o in relocated_inline] == [o.destination_start for o in room0_inline]


def test_relocated_t01_header_pointer(prg):
    """Perturb T01 entry 0x0E to point at room 0's header: discovery must follow T01/header."""
    prg_bytes = bytearray(prg.prg)
    offset_t01_0e = 1 * 0x4000 + (0x8003 + 0x0E * 2 - 0x8000)
    offset_t01_0 = 1 * 0x4000 + (0x8003 + 0 * 2 - 0x8000)
    prg_bytes[offset_t01_0e:offset_t01_0e + 2] = prg_bytes[offset_t01_0:offset_t01_0 + 2]
    mutated = cv.BankedPrg(bytes(prg_bytes))
    relocated = od.discover_room_change_ops(mutated, 0x0E, prefix="X")
    room0 = od.discover_room_change_ops(prg, 0, prefix="X")
    # Header/T01 data now follows room 0 (4 DE1C + 4 inline + 4 HUD = 12 ops),
    # while T13 room-id matching still uses logical room 0x0E (5 object blocks).
    assert len(relocated) == 17
    assert len(room0) == 13
    assert [o.resolved_bytes() for o in relocated[:12]] == [o.resolved_bytes() for o in room0[:12]]
    assert [o.destination_start for o in relocated[:12]] == [o.destination_start for o in room0[:12]]
    obj = [o for o in relocated if o.source_kind == "room_object_table_room_scan"]
    assert [o.table_index for o in obj] == [7, 11, 26, 52, 60]


def test_path_differences_new_game_vs_room_change_room0(prg):
    room_change = od.discover_room_change_ops(prg, 0, prefix="RC")
    new_game = od.discover_new_game_transition_ops(prg, 0, prefix="NG")
    full = od.discover_path_ops(prg, od.PATH_NEW_GAME_TRANSITION, 0, prefix="NG", include_intro_prelude=True)
    assert len(room_change) == 13
    assert len(new_game) == 24
    assert len(full) == 31
    ng_types = [o.label for o in new_game]
    assert "FA45(1)" in ng_types
    assert "$92AA clear loop" in ng_types
    assert ng_types.count("DE1C(4)") == 2
    assert "DE1C(6)" in ng_types
    assert "DE1C(7)" in ng_types and "DE1C(8)" in ng_types
    rc_types = [o.label for o in room_change]
    assert "DE1C(6)" not in rc_types
    assert "DE1C(4)" not in rc_types
    assert "$92AA clear loop" not in rc_types
    assert not any(o.operation_type == "fa45_bitstream_decode" for o in room_change)
    assert not any(o.operation_type == "explicit_fill" for o in room_change)
    # Shared prefix/order properties: final DE1C(4) last on new-game path.
    assert new_game[-1].label == "DE1C(4)"
    assert new_game[0].label == "FA45(1)"


def test_intro_prelude_only_room0(prg):
    ops = od.discover_path_ops(prg, od.PATH_INTRO_PRELUDE, 0, prefix="P")
    assert [o.label for o in ops] == [
        "FA45(0)", "DE1C(0)", "DE1C(1)", "DE1C(2)", "DE1C(3)", "FA45(14)", "DE1C(23)"
    ]
    with pytest.raises(cv.SpecificationError):
        od.discover_path_ops(prg, od.PATH_INTRO_PRELUDE, 0x0E, prefix="P")


def test_special_and_out_of_range_rooms_rejected(prg):
    for room_id in (0x32, 0x33, 0x50, -1):
        with pytest.raises(cv.SpecificationError):
            od.discover_room_change_ops(prg, room_id, prefix="X")


def test_discovery_determinism_and_unique_ids(prg):
    for room_id in (0, 0x0E, 0x10, 0x2E):
        first = od.discover_room_change_ops(prg, room_id, prefix="D")
        second = od.discover_room_change_ops(prg, room_id, prefix="D")
        assert [o.__dict__ for o in first] == [o.__dict__ for o in second]
        assert len({o.operation_id for o in first}) == len(first)
    ng1 = od.discover_new_game_transition_ops(prg, 0x0E, prefix="NG")
    ng2 = od.discover_new_game_transition_ops(prg, 0x0E, prefix="NG")
    assert len(ng1) == 30
    assert len({o.operation_id for o in ng1}) == len(ng1)
    assert [o.__dict__ for o in ng1] == [o.__dict__ for o in ng2]


def test_clear_operation_and_registry(prg):
    clear = od.discover_transition_clear_op(prg, prefix="C")
    assert clear.operation_type == "explicit_fill"
    assert clear.fill_value == 0x00
    assert clear.destination_start == 0x0000
    assert clear.decoded_size == 4096
    assert clear.label == "$92AA clear loop"
    assert clear.resolved_bytes() == bytes(4096)
    registry = od.discovery_registry_summary()
    assert set(registry["paths"]) == {"intro_prelude", "new_game_transition", "room_change"}
    assert registry["loader_semantics"]["DEA2_OBJECT"]["routine"].startswith("$888D scan")


def test_nametable_stream_decode(prg):
    nt = od.decode_nametable_transition_stream(prg)
    assert nt["stream_id"] == "nametable_82DC"
    assert nt["source_bank"] == 8
    assert nt["source_cpu_start"] == "$82DC"
    assert nt["decoded_size"] == 2048
    assert nt["consumed_bytes"] == 1615
    assert nt["destination_ppu_start"] == "$2000"
    assert nt["destination_ppu_end"] == "$27FF"
    assert nt["excluded_from_chr_timeline"] is True
    assert len(nt["decoded"]) == 2048


def test_source_offsets_match_prg(prg):
    for room_id in (0x00, 0x0E, 0x31):
        for op in od.discover_room_change_ops(prg, room_id, prefix="O"):
            if op.operation_type == "explicit_fill":
                continue
            bank = op.physical_prg_bank
            start, end = op.source_cpu_range
            assert op.source_prg_offset == prg.cpu_to_prg_offset(bank, start)
            assert op.source_prg_end_offset == prg.cpu_to_prg_offset(bank, end)
            assert op.source_file_offset == tl.NES2_HEADER_SIZE + op.source_prg_offset
            assert op.source_bytes_consumed == end - start + 1
