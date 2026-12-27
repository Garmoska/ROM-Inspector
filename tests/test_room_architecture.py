"""Phase 7 tests: ROM-derived room architecture inventory."""

from __future__ import annotations

from pathlib import Path

import pytest

from rom_inspector import room_architecture as ra

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def inventory() -> ra.RoomInventory:
    return ra.discover_room_inventory(REPO_ROOT)


@pytest.fixture(scope="module")
def prg():
    return ra.load_prg(REPO_ROOT)


def test_inspection_invariants(inventory):
    d = inventory.to_dict()
    s = d["summaries"]
    assert s["t01_pointer_count"] == 51
    assert s["normal_room_header_count"] == 50
    assert s["descriptor_table_count"] == 13
    assert s["room_map_count"] == 50
    assert s["inline_entry_count"] == 297
    assert s["inline_unique_source_block_count"] == 92
    assert s["t02_script_entry_count"] == 332
    assert s["t02_room_count"] == 49
    assert s["t13_record_count"] == 64
    assert s["exit_list_count"] == 50
    assert s["scripted_transition_count"] == 31
    assert s["statically_reachable_normal_room_count"] == 49
    assert s["runtime_observed_normal_rooms"] == ["0x00"]


def test_t01_headers_and_special_room_0x32(inventory, prg):
    assert len(inventory.t01_pointers) == 51
    assert len(inventory.room_headers) == 51
    normal = [h for h in inventory.room_headers if h.is_standard_header]
    assert len(normal) == 50
    special = [h for h in inventory.room_headers if h.room_id == 0x32][0]
    assert special.is_standard_header is False
    assert special.header_pointer == 0x8FD6
    assert len(special.raw_bytes) == 22
    assert special.raw_bytes[0] == 0xDC  # not a valid room width
    assert special.anomalies
    room0 = inventory.room_headers[0]
    assert room0.header_pointer == 0x9FC6
    assert room0.width_in_4tile_blocks == 15
    assert room0.descriptor_table_pointer == 0x8001
    assert room0.descriptor_table_bank == 5
    assert room0.map_pointer == 0x8001
    assert room0.inline_chr_list_pointer == 0x9FEE


def test_descriptor_tables_extents_and_reference_classification(inventory):
    tables = inventory.descriptor_tables
    assert len(tables) == 13
    keys = {(t.bank, t.pointer_cpu) for t in tables}
    assert (5, 0x8001) in keys
    assert (5, 0x86A5) in keys
    assert (3, 0xAADB) in keys
    assert (4, 0x8001) in keys
    assert (9, 0xAA6D) in keys
    total_unique = 0
    for table in tables:
        assert table.within_bank_window
        assert table.required_bytes == table.required_records * 17
        assert table.required_end_cpu == table.pointer_cpu + table.required_bytes - 1
        base = 0xC000 if table.bank == 15 else 0x8000
        assert base <= table.pointer_cpu
        assert table.required_end_cpu < base + 0x4000
        assert set(table.referenced_indices) <= set(range(table.required_records))
        total_unique += len(table.referenced_indices)
    assert total_unique == 1613
    # Bank-5 $8001 table: exactly 100 records required, 93 referenced, exact unreferenced set.
    bank5 = next(t for t in tables if t.bank == 5 and t.pointer_cpu == 0x8001)
    assert bank5.required_records == 100
    assert bank5.required_bytes == 1700
    assert len(bank5.referenced_indices) == 93
    assert list(bank5.unreferenced_indices_in_required_extent) == [32, 62, 80, 84, 88, 89, 90]
    assert sorted(bank5.rooms) == list(range(0x00, 0x08))


def test_room_maps_all_50_and_offsets(inventory, prg):
    assert len(inventory.room_maps) == 50
    for room_map in inventory.room_maps:
        header = next(h for h in inventory.room_headers if h.room_id == room_map.room_id)
        assert room_map.byte_count == header.width_in_4tile_blocks * 6
        assert room_map.bank == 2
        assert room_map.pointer_cpu == header.map_pointer
        assert len(room_map.raw_hex) == room_map.byte_count * 2
        assert room_map.max_descriptor_index == int(room_map.raw_hex[2 * room_map.byte_count - 2:2 * room_map.byte_count], 16) or room_map.max_descriptor_index == max(
            int(room_map.raw_hex[i * 2:i * 2 + 2], 16) for i in range(room_map.byte_count)
        )
    room0e = next(m for m in inventory.room_maps if m.room_id == 0x0E)
    assert room0e.byte_count == 468
    assert room0e.unique_descriptor_count == 130
    assert room0e.max_descriptor_index == 250


def test_inline_chr_lists_counts_sharing_and_overlaps(inventory):
    assert len(inventory.inline_chr_lists) == 51  # includes non-standard 0x32 as empty
    total = sum(len(v) for v in inventory.inline_chr_lists.values())
    assert total == 297
    assert len(inventory.inline_chr_lists[0x10]) == 0
    assert len(inventory.inline_chr_lists[0x0E]) == 6
    assert len(inventory.inline_chr_lists[0]) == 4
    shared = inventory.classifications["inline_shared_list_pointers"]
    assert shared["$AAE2"] == ["0x15", "0x31"]
    assert shared["$B7B6"] == ["0x14", "0x2F"]
    assert shared["$B191"] == ["0x22", "0x23", "0x24", "0x2C", "0x30"]
    # 208-tile block rooms.
    rooms_208 = [
        room_id for room_id, entries in inventory.inline_chr_lists.items()
        if any(entry.tile_count == 208 for entry in entries)
    ]
    assert len(rooms_208) == 42
    # 21 rooms with inline destination overlaps.
    assert len(inventory.classifications["inline_destination_overlap_rooms"]) == 21
    # Room 0x0E inline entries: 208-tile $1000-$1CFF + overlap entry at $1910-$194F.
    entries = inventory.inline_chr_lists[0x0E]
    first = entries[0]
    assert (first.bank, first.source_cpu, first.tile_count) == (2, 0xADA3, 208)
    assert (first.destination_ppu, first.destination_ppu + first.tile_count * 16 - 1) == (0x1000, 0x1CFF)
    second = entries[1]
    assert (second.destination_ppu, second.tile_count) == (0x1910, 4)
    # Shared source block appears across multiple rooms.
    shared_blocks = inventory.classifications["inline_shared_source_blocks"]
    assert shared_blocks["bank2:$ADA3:208"] == [
        "0x08", "0x09", "0x0A", "0x0B", "0x0C", "0x0D", "0x0E", "0x0F"
    ]


def test_t02_script_table(inventory):
    entries = inventory.t02_script_entries
    assert len(entries) == 332
    assert len({entry.room_id for entry in entries}) == 49
    assert 0x10 not in {entry.room_id for entry in entries}
    sentinel = inventory.t02_sentinel["sentinel"]
    assert sentinel["cpu_address"] == "$8AB2"
    assert sentinel["raw_hex"] == "ff3304"
    assert inventory.t02_sentinel["handler_index_min"] == 0
    assert inventory.t02_sentinel["handler_index_max"] == 12
    room0_entries = [entry for entry in entries if entry.room_id == 0]
    assert [(e.handler_index, e.parameter) for e in room0_entries] == [(0x02, 0x0B), (0x03, 0x0B)]
    assert inventory.classifications["t02_missing_standard_rooms"] == ["0x10"]


def test_t13_object_records_and_matches(inventory):
    assert len(inventory.t13_records) == 64
    assert inventory.t13_records[0].room_id == 0xFF
    assert inventory.t13_records[1].room_id == 0xFF
    assert len(inventory.t13_standard_room_matches) == 32
    assert inventory.t13_standard_room_matches[0x0E] == (7, 11, 26, 52, 60)
    assert inventory.t13_standard_room_matches[0x0F] == (17, 33, 37, 56, 59)
    assert "0x10" in inventory.classifications["t13_zero_match_rooms"]
    assert not inventory.t13_standard_room_matches.get(0x10)
    assert inventory.classifications["t13_zero_match_rooms"] == [
        "0x08", "0x09", "0x10", "0x15", "0x1A", "0x20", "0x21", "0x23",
        "0x24", "0x25", "0x26", "0x27", "0x28", "0x29", "0x2A", "0x2B",
        "0x2C", "0x2F",
    ]


def test_exit_lists_and_parsing(inventory):
    def fmt(room_id):
        return [
            (f"0x{t.threshold:04X}", f"0x{t.target_room:02X}")
            for t in inventory.exits[room_id]
        ]
    assert fmt(0) == [("0xFFFF", "0xFF"), ("0xFFFF", "0x7A")]
    assert fmt(0x0E) == [("0xFFFF", "0x0D"), ("0xFFFF", "0x0F")]
    assert fmt(0x0F) == [
        ("0xFFFF", "0x0E"),
        ("0x01F4", "0x13"),
        ("0xFFFF", "0x11"),
    ]
    assert fmt(0x12)[0] == ("0x012C", "0x11")
    for triggers in inventory.exits.values():
        assert triggers[-1].threshold == 0xFFFF


def test_scripted_transitions_record0_record8_and_tails(inventory):
    transitions = inventory.scripted_transitions
    assert len(transitions) == 31
    rec0 = transitions[0]
    assert (rec0.record_index, rec0.source_room, rec0.dest_room) == (0, 0x00, 0x0E)
    assert (rec0.trigger_x, rec0.trigger_y) == (0x01AE, 0xAA)
    assert (rec0.dest_camera, rec0.dest_a3) == (0x02D0, 0xB8)
    assert rec0.flag_index == 0x00
    assert rec0.raw_tail_hex == "0d042c34"
    rec8 = transitions[8]
    assert (rec8.source_room, rec8.dest_room) == (0x0E, 0x00)
    assert (rec8.trigger_x, rec8.trigger_y) == (0x02D0, 0xB8)
    assert (rec8.dest_camera, rec8.dest_a3) == (0x01AE, 0xB0)
    assert rec8.flag_index == 0xFF
    assert rec8.raw_tail_hex == "00000000"
    assert all(t.raw_tail_hex != "00000000" for t in transitions[:8])
    assert all(t.raw_tail_hex == "00000000" for t in transitions[8:])


def test_special_stubs_and_static_reachability(inventory):
    stubs = inventory.special_stubs
    assert stubs["static_target_rooms_hex"] == [
        "0x12", "0x13", "0x18", "0x1A", "0x1D", "0x1E", "0x1F", "0x22", "0x2C", "0x2E"
    ]
    reach = inventory.reachability
    assert len(reach["statically_reachable_normal_rooms"]) == 49
    assert reach["statically_unreachable_normal_rooms"] == ["0x10"]
    assert reach["runtime_observed_normal_rooms"] == ["0x00"]
    assert "not runtime reachability" in reach["static_only_warning"].lower()
    assert reach["classification"] == "DERIVED"
    assert "0x7A" in reach["statically_reachable_special_ids"]


def test_special_room_handling_and_anomalies(inventory):
    room_refs = inventory.classifications["rooms"]
    assert room_refs["0x32"]["is_standard_header"] is False
    assert room_refs["0x32"]["runtime_reachability"] == "unknown"
    assert room_refs["0x00"]["runtime_observed"] is True
    assert room_refs["0x00"]["runtime_reachability"] == "observed"
    assert room_refs["0x10"]["statically_reachable_from_room_0"] is False
    assert room_refs["0x10"]["runtime_reachability"] == "unknown"
    for room_ref in room_refs.values():
        assert room_ref["referenced_by_room_map"] is False
    anomaly_ids = [a["id"] for a in inventory.anomalies]
    assert "ANOMALY-ROOM-32" in anomaly_ids
    assert "ANOMALY-ROOM-10" in anomaly_ids
    assert inventory.to_dict()["unresolved_items"]["header_fields"]
    assert "UNKNOWN" in inventory.to_dict()["unresolved_items"]["descriptor_table_tails"]


def test_inventory_is_deterministic():
    first = ra.discover_room_inventory(REPO_ROOT).to_dict()
    second = ra.discover_room_inventory(REPO_ROOT).to_dict()
    assert first == second
