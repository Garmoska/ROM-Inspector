"""Tests for Phase 6 temporal CHR-RAM reconstruction and provenance."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from rom_inspector import chr_ram_timeline as tl
from rom_inspector import chr_ram_verifier as cv

REPO_ROOT = Path(__file__).resolve().parents[1]
ROM_PATH = REPO_ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
PRG_PATH = REPO_ROOT / "output" / "analysis-run-v2" / "ghidra" / "extracted" / "fantastic_adventures_of_dizzy_the_usa_al.prg"
FCEUX_CAPTURE_PATH = REPO_ROOT / "output" / "analysis-run-v2" / "traces" / "chr_pattern_frame_0960.bin"
MESEN_CAPTURE_PATH = REPO_ROOT / "docs" / "mesence-reconnaissance" / "companion-capture-01" / "data" / "main" / "snapshots" / "chr_0960.bin"
TRACE_DIR = REPO_ROOT / "docs" / "mesence-reconnaissance" / "companion-capture-01" / "data" / "main"
PHASE5_DIR = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "verification"
BASE_MODEL_PATH = PHASE5_DIR / "semantic_model.v2.verified.json"
BASE_SCHEMA_PATH = PHASE5_DIR / "semantic_model.v2.verified.schema.json"
PHASE6_DIR = REPO_ROOT / "output" / "semantic-model-v2" / "phase-6"
BASELINE_PATH = PHASE6_DIR / "preservation_baseline.sha256.json"

SYNTHETIC_TABLE_RAW = bytes(range(0x13))


def _write_bank_bytes(prg: bytearray, bank: int, cpu_address: int, data: bytes) -> None:
    if bank == 15:
        offset = 15 * 0x4000 + (cpu_address - 0xC000)
    else:
        offset = bank * 0x4000 + (cpu_address - 0x8000)
    prg[offset:offset + len(data)] = data


def _synthetic_prg_with_tables() -> cv.BankedPrg:
    prg = bytearray(16 * 0x4000)
    _write_bank_bytes(prg, 15, tl.FA94_TABLES_CPU, SYNTHETIC_TABLE_RAW)
    return cv.BankedPrg(bytes(prg))


def _tables_from_synthetic_prg() -> tl.FA94Tables:
    return tl.parse_fa94_tables(_synthetic_prg_with_tables())


@pytest.fixture(scope="module")
def real_rom_info() -> cv.RomInfo:
    return cv.parse_nes2_rom(ROM_PATH.read_bytes())


@pytest.fixture(scope="module")
def real_prg(real_rom_info: cv.RomInfo) -> cv.BankedPrg:
    return cv.BankedPrg(real_rom_info.prg_bytes)


@pytest.fixture(scope="module")
def real_operations(real_prg: cv.BankedPrg) -> list[tl.ChrWriteOperation]:
    return tl.build_phase6_operations(real_prg)


@pytest.fixture(scope="module")
def real_timeline(real_operations) -> tl.ChrRamTimeline:
    timeline = tl.ChrRamTimeline(tl.CHR_RAM_SIZE)
    for operation in real_operations:
        timeline.apply(operation)
    return timeline


@pytest.fixture(scope="module")
def phase6_bundle() -> dict:
    return tl.build_phase6_bundle(REPO_ROOT)


# ---------------------------------------------------------------- FA94 decoder

def test_parse_fa94_tables_reads_fixed_bank_bytes(real_prg):
    tables = tl.parse_fa94_tables(real_prg)
    expected_raw = real_prg.read_range(15, tl.FA94_TABLES_CPU, tl.FA94_TABLES_LENGTH)
    assert tables.raw == expected_raw
    assert tables.raw.hex() == "0303030202010100000002ff00000303ff01a9"
    assert tables.table_a == tuple(expected_raw[0:4])
    assert tables.table_b == tuple(expected_raw[3:7])
    assert tables.table_c == tuple(expected_raw[6:10])
    assert tables.table_d == tuple(expected_raw[10:14])
    assert tables.table_e == tuple(expected_raw[14:18])
    synthetic = _tables_from_synthetic_prg()
    assert synthetic.raw == SYNTHETIC_TABLE_RAW
    assert synthetic.table_a == tuple(SYNTHETIC_TABLE_RAW[0:4])


def test_fa94_bit_buffer_reads_msb_first():
    tables = _tables_from_synthetic_prg()
    stream = bytes([0b10110010, 0b01001101])
    decoder = tl.FA94Decoder(stream, tables)
    bits = [decoder._fb60() for _ in range(16)]
    expected = []
    for byte in stream:
        expected.extend((byte >> shift) & 1 for shift in range(7, -1, -1))
    assert bits == expected
    assert decoder.consumed_bytes == 0  # consumed_bytes set by decode()
    assert decoder.pos == 2


def test_fa94_two_bit_helper_matches_bitstream():
    tables = _tables_from_synthetic_prg()
    decoder = tl.FA94Decoder(bytes([0b10110010, 0b01001101]), tables)
    values = [decoder._fb70() for _ in range(8)]
    assert values == [0b10, 0b11, 0b00, 0b10, 0b01, 0b00, 0b11, 0b01]


def test_fa94_zero_count_means_256_units_and_repeat_tokens():
    tables = _tables_from_synthetic_prg()
    one_unit = tl.FA94Decoder(bytes([0x01, 0xFF, 0xFF]), tables)
    assert one_unit.decode() == bytes(16)
    assert one_unit.unit_count == 1
    assert one_unit.consumed_bytes == 3

    zero_count_stream = bytes([0x00]) + bytes([0xFF]) * 288
    decoder = tl.FA94Decoder(zero_count_stream, tables)
    decoded = decoder.decode()
    assert decoder.first_byte == 0x00
    assert decoder.unit_count == 256
    assert len(decoded) == 4096
    assert decoded == bytes(4096)
    assert decoder.consumed_bytes == 289


def test_fa94_declared_stream_lengths_derived_from_decoder(real_prg):
    fa0 = tl.decode_fa45_index(real_prg, 0)
    fa1 = tl.decode_fa45_index(real_prg, 1)
    fa14 = tl.decode_fa45_index(real_prg, 14)
    assert len(fa0["decoded"]) == 2512 and fa0["units_count"] == 0x9D
    assert len(fa1["decoded"]) == 4000 and fa1["units_count"] == 0xFA
    assert len(fa14["decoded"]) == 4096 and fa14["units_count"] == 256
    assert fa1["source_cpu_end"] == 0x904C  # pointer advances to $904D
    assert fa1["consumed_bytes"] == 1822
    assert fa14["source_cpu_end"] == 0xB1B6
    assert fa0["destination_start"] == 0x0000
    assert fa1["destination_start"] == 0x1000
    assert fa14["destination_start"] == 0x1000


def test_transition_font_bytes_derived_by_decoder(real_prg):
    decoded = tl.decode_fa45_index(real_prg, 1)["decoded"]
    transition = decoded[0x0D00:0x0D20]
    assert transition == tl.TRANSITION_FONT_EXPECTED
    assert transition.hex().upper() == (
        "E890608080000000F0E0800000000000"
        "FFFFFFFBFFFFD9DDFFFFFFFCF1E2E6E6"
    )
    assert decoded.index(transition) == 0x0D00


# ---------------------------------------------------------------- decoders / catalog

def test_debf_decoder_integration_with_existing_verifier(real_prg):
    result = tl.decode_de1c_index(real_prg, 4)
    entry = result["entry"]
    bank_data = real_prg.bank_data(entry["bank"])
    start = entry["source_cpu"] - real_prg.bank_base(entry["bank"])
    expected, end_offset = cv.debf_decode_bank(bank_data, start, entry["tile_count"])
    assert result["decoded"] == expected
    assert result["consumed_bytes"] == end_offset - start
    op = next(op for op in tl.build_phase6_operations(real_prg) if op.label == "DE1C(4)")
    assert op.decoded_size == 32
    assert op.resolved_bytes() == expected
    assert op.source_function == "$DE1C -> $DEBF"
    assert "reused from chr_ram_verifier" in op.decoder


def test_de1c_7_and_8_decoding(real_prg):
    result7 = tl.decode_de1c_index(real_prg, 7)
    result8 = tl.decode_de1c_index(real_prg, 8)
    assert result7["destination_start"] == 0x1FF0
    assert result7["destination_end"] == 0x1FFF
    assert result7["decoded"] == b"\x80" * 16
    assert result8["destination_start"] == 0x0000
    assert result8["destination_end"] == 0x001F
    assert result8["decoded"] == b"\x80" * 16 + b"\xFF" * 16


def test_de1c_generic_entry_23_supported(real_prg):
    assert 23 not in cv.DE1C_CONTEXT
    result = tl.decode_de1c_index(real_prg, 23)
    assert result["decoded_size"] == 2048
    assert result["source_bank"] == 9
    assert result["source_cpu_start"] == 0xB595
    assert result["destination_start"] == 0x0800
    assert result["destination_end"] == 0x0FFF
    operations = tl.build_phase6_operations(real_prg)
    op23 = operations[6]
    assert op23.label == "DE1C(23)"
    assert op23.operation_type == "de1c_tile_rle_decode"
    assert op23.decoded_size == 2048
    assert "not present in Phase 5 DE1C_CONTEXT" in op23.call_context


def test_clear_operation_metadata_and_destination(real_prg, real_operations):
    clear = next(op for op in real_operations if op.label == "$92AA clear loop")
    assert clear.operation_type == "explicit_fill"
    assert clear.fill_value == 0x00
    assert clear.decoded_size == 4096
    assert (clear.destination_start, clear.destination_end) == (0x0000, 0x0FFF)
    assert clear.physical_prg_bank == 8
    assert clear.source_cpu_address == 0x92CC
    assert clear.source_cpu_range == (0x92C1, 0x92D3)
    assert (clear.runtime_frame_start, clear.runtime_frame_end) == (639, 641)
    assert clear.observed_writer_pc == (0x92CF,)
    assert clear.evidence_refs == ("EVD-0024", "EVD-0025")
    assert clear.derivation_class == "statically_reconstructed"
    assert clear.runtime_observation == "directly_observed"
    payload = clear.resolved_bytes()
    assert payload == bytes(4096)
    assert clear.decoded_sha256() == tl.sha256_bytes(bytes(4096))
    assert any("$0000-$0FFF" in text for text in clear.limitations)


def test_catalog_has_31_sessions_and_expected_sequence(real_operations):
    assert len(real_operations) == 31
    assert sum(op.decoded_size for op in real_operations) == 31648
    labels = [op.label for op in real_operations]
    assert labels[0] == "FA45(0)"
    assert labels[1:5] == ["DE1C(0)", "DE1C(1)", "DE1C(2)", "DE1C(3)"]
    assert labels[5] == "FA45(14)"
    assert labels[6] == "DE1C(23)"
    assert labels[7] == "FA45(1)"
    assert labels[8] == "DE1C(7)"
    assert labels[9] == "$92AA clear loop"
    assert labels[10] == "DE1C(8)"
    assert labels[11] == "DE1C(4)"
    assert labels[12] == "DE1C(6)"
    assert labels[21:25] == [
        "Room inline entry 1",
        "Room inline entry 2",
        "Room inline entry 3",
        "Room inline entry 4",
    ]
    assert labels[25:30] == [
        "Object slot 0",
        "Object slot 1",
        "Object slot 2",
        "Object slot 3",
        "Room entry 9",
    ]
    assert labels[30] == "DE1C(4)"
    for index, operation in enumerate(real_operations, start=1):
        record = operation.to_provenance_record()
        assert record["sequence_number"] == index
        assert record["operation_id"] == f"OP-{index:03d}"
        assert record["derivation_class"] == "statically_reconstructed"
        assert record["runtime_observation"] == "directly_observed"
        for field in (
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
            "confidence",
            "limitations",
        ):
            assert record[field] is not None, (operation.operation_id, field)


# ---------------------------------------------------------------- engine / unknown state

def test_initial_memory_is_unknown_not_zero():
    timeline = tl.ChrRamTimeline(16)
    coverage = timeline.coverage()
    assert coverage["known_bytes"] == 0
    assert coverage["unknown_bytes"] == 16
    assert coverage["covered_ranges"] == []
    assert coverage["uncovered_ranges"] == ["$0000-$000F"]
    assert coverage["unknown_offsets"] == list(range(16))
    assert timeline.provenance_at(0)["known"] is False
    assert timeline.provenance_at(0)["value"] is None
    assert timeline.provenance_at(0)["write_history"] == []
    assert timeline.final_writer(0) is None
    with pytest.raises(tl.TimelineError):
        timeline.reconstructed_bytes()
    assert timeline.known_mask_bytes() == bytes(16)


def test_explicit_fill_and_clear_operation_synthetic():
    op = tl.make_synthetic_operation(
        "CLR-1",
        operation_type="explicit_fill",
        destination_start=0x0000,
        fill_value=0x00,
        fill_length=4096,
        label="$92AA clear loop",
    )
    timeline = tl.ChrRamTimeline(8192)
    summary = timeline.apply(op)
    assert summary["writes_applied"] == 4096
    assert timeline.value_at(0) == 0
    assert timeline.value_at(4095) == 0
    assert timeline.is_known(4095) is True
    assert timeline.is_known(4096) is False
    assert timeline.final_writer(4095)["operation_type"] == "explicit_fill"
    assert timeline.provenance_at(4095)["write_history"][0]["value"] == 0


def test_write_ordering_overlapping_writes_and_final_writer():
    timeline = tl.ChrRamTimeline(64)
    op_a = tl.make_synthetic_operation("A", bytes(range(1, 9)), destination_start=0x10)
    op_b = tl.make_synthetic_operation("B", bytes([0x22] * 8), destination_start=0x14)
    op_c = tl.make_synthetic_operation("C", bytes([0x33] * 2), destination_start=0x16)
    timeline.apply(op_a)
    timeline.apply(op_b)
    timeline.apply(op_c)

    assert timeline.final_writer(0x10)["operation_id"] == "A"
    assert timeline.final_writer(0x14)["operation_id"] == "B"
    assert timeline.final_writer(0x16)["operation_id"] == "C"
    assert timeline.final_writer(0x17)["operation_id"] == "C"
    assert timeline.final_writer(0x18)["operation_id"] == "B"
    assert timeline.final_writer(0x1B)["operation_id"] == "B"
    assert timeline.final_writer(0x1C) is None

    provenance = timeline.provenance_at(0x16)
    assert provenance["known"] is True
    assert provenance["value"] == 0x33
    assert provenance["write_count"] == 3
    assert [entry["operation_id"] for entry in provenance["write_history"]] == ["A", "B", "C"]
    assert [entry["value"] for entry in provenance["write_history"]] == [0x07, 0x22, 0x33]
    assert [entry["sequence"] for entry in provenance["write_history"]] == [1, 2, 3]

    coverage = timeline.coverage()
    assert coverage["known_bytes"] == 12
    assert coverage["unique_addresses_written"] == 12
    assert coverage["total_writes"] == 18
    assert coverage["overwritten_occurrences"] == 6
    assert coverage["write_count_histogram"] == {"0": 52, "1": 8, "2": 2, "3": 2}
    assert coverage["covered_ranges"] == ["$0010-$001B"]
    assert coverage["uncovered_ranges"] == ["$0000-$000F", "$001C-$003F"]


def test_engine_rejects_invalid_operations():
    timeline = tl.ChrRamTimeline(16)
    bad_size = tl.make_synthetic_operation("BAD", b"\x01\x02", destination_start=0x0F)
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.apply(bad_size)
    good = tl.make_synthetic_operation("OK", b"\x01", destination_start=0x00, sequence_number=2)
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.apply(good)
    timeline.apply(tl.make_synthetic_operation("OK1", b"\x01", destination_start=0x00))
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.apply(tl.make_synthetic_operation("OK1", b"\x02", destination_start=0x01))
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.final_writer(16)


def test_intermediate_reconstruction_frame_and_operation_index():
    timeline = tl.ChrRamTimeline(16)
    timeline.apply(tl.make_synthetic_operation(
        "F10", bytes([1, 2, 3, 4]), destination_start=0, runtime_frame_start=10, runtime_frame_end=12
    ))
    timeline.apply(tl.make_synthetic_operation(
        "F20", bytes([5, 6, 7, 8]), destination_start=4, runtime_frame_start=20, runtime_frame_end=20
    ))
    timeline.apply(tl.make_synthetic_operation(
        "F30", operation_type="explicit_fill", destination_start=8, fill_value=9, fill_length=4,
        runtime_frame_start=30, runtime_frame_end=30,
    ))
    at_9 = timeline.reconstruct_at(frame=9)
    assert at_9.coverage()["known_bytes"] == 0
    at_10 = timeline.reconstruct_at(frame=10)
    assert at_10.coverage()["known_bytes"] == 4
    assert at_10.value_at(0) == 1
    assert at_10.value_at(4) is None
    at_20 = timeline.reconstruct_at(frame=20)
    assert at_20.coverage()["known_bytes"] == 8
    assert at_20.value_at(4) == 5
    assert at_20.value_at(8) is None
    at_30 = timeline.reconstruct_at(frame=30)
    assert at_30.coverage()["known_bytes"] == 12
    assert at_30.value_at(8) == 9
    by_index = timeline.reconstruct_at(operation_index=2)
    assert by_index.coverage()["known_bytes"] == 8
    assert by_index.final_writer(4)["operation_id"] == "F20"
    assert timeline.reconstruct_at(operation_index=0).coverage()["known_bytes"] == 0
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.reconstruct_at()
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.reconstruct_at(frame=10, operation_index=1)
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.reconstruct_at(operation_index=4)


def test_unknown_bytes_are_preserved_during_comparison():
    timeline = tl.ChrRamTimeline(8)
    timeline.apply(tl.make_synthetic_operation("HALF", bytes([0xAA, 0xBB, 0xCC, 0xDD]), destination_start=0))
    capture = bytes([0xAA, 0xBB, 0xCC, 0xDD, 0x11, 0x22, 0x33, 0x44])
    result = timeline.compare(capture)
    assert result["compared_known_bytes"] == 4
    assert result["matches"] == 4
    assert result["mismatches"] == 0
    assert result["unknown_skipped_bytes"] == 4
    assert result["unknown_skipped_offsets"] == [4, 5, 6, 7]
    assert result["complete_and_matching"] is False
    # Comparison must not fill unknown bytes from the capture.
    assert timeline.value_at(4) is None
    assert timeline.provenance_at(4)["known"] is False
    with pytest.raises(tl.TimelineError):
        timeline.reconstructed_bytes()


def test_synthetic_mismatch_detection():
    timeline = tl.ChrRamTimeline(4)
    timeline.apply(tl.make_synthetic_operation("W", bytes([0x01, 0x02, 0x03, 0x04]), destination_start=0))
    result = timeline.compare(bytes([0x01, 0xFF, 0x03, 0x04]))
    assert result["matches"] == 3
    assert result["mismatches"] == 1
    assert result["complete_and_matching"] is False
    assert result["mismatch_entries"] == [{
        "offset": 1,
        "offset_hex": "$0001",
        "reconstructed": 0x02,
        "reconstructed_hex": "02",
        "capture": 0xFF,
        "capture_hex": "FF",
        "final_writer_operation_id": "W",
    }]
    with pytest.raises(tl.TimelineSpecificationError):
        timeline.compare(bytes(3))


def test_reconstruction_api_does_not_accept_capture_arguments():
    import inspect

    init_params = set(inspect.signature(tl.ChrRamTimeline.__init__).parameters)
    apply_params = set(inspect.signature(tl.ChrRamTimeline.apply).parameters)
    reconstruct_params = set(inspect.signature(tl.ChrRamTimeline.reconstruct_at).parameters)
    compare_params = set(inspect.signature(tl.ChrRamTimeline.compare).parameters)
    assert init_params == {"self", "size"}
    assert apply_params == {"self", "operation"}
    assert reconstruct_params == {"self", "frame", "operation_index"}
    assert "capture_bytes" in compare_params
    assert "capture" not in " ".join(reconstruct_params)


# ---------------------------------------------------------------- real timeline

def test_real_initial_state_and_frame_960_coverage(real_operations, real_timeline):
    empty = tl.ChrRamTimeline(tl.CHR_RAM_SIZE)
    assert empty.coverage()["known_bytes"] == 0
    assert empty.coverage()["unknown_bytes"] == 8192

    coverage = real_timeline.coverage()
    assert coverage["operations_applied"] == 31
    assert coverage["known_bytes"] == 8192
    assert coverage["unknown_bytes"] == 0
    assert coverage["coverage_fraction"] == 1.0
    assert coverage["covered_ranges"] == ["$0000-$1FFF"]
    assert coverage["uncovered_ranges"] == []
    assert coverage["unknown_offsets"] == []
    assert coverage["total_writes"] == 31648
    assert coverage["unique_addresses_written"] == 8192
    assert coverage["overwritten_occurrences"] == 23456
    assert coverage["write_count_histogram"] == {
        "2": 576, "3": 4064, "4": 80, "5": 2848, "6": 624,
    }
    assert all(real_timeline.final_writer(offset) is not None for offset in range(8192))
    assert all(real_timeline.provenance_at(offset)["known"] for offset in range(8192))


def test_real_final_writer_statistics(real_timeline):
    histogram = real_timeline.coverage()["final_writer_histogram"]
    assert histogram["OP-010"] == 544  # $92AA clear loop
    assert histogram["OP-008"] == 32   # transition font $1D00-$1D1F
    assert histogram["OP-018"] == 736  # second room pass DE1C(0)
    assert histogram["OP-019"] == 2032
    assert histogram["OP-020"] == 624
    assert histogram["OP-022"] == 3328
    assert histogram["OP-023"] == 64
    assert histogram["OP-024"] == 64
    assert histogram["OP-025"] == 416
    assert sum(histogram.values()) == 8192
    # Clear-loop final-writer ranges derived directly from the timeline.
    offsets = [
        offset for offset in range(8192)
        if real_timeline.final_writer(offset)["operation_id"] == "OP-010"
    ]
    assert len(offsets) == 544
    assert set(offsets) == (
        set(range(0x07F0, 0x0800))
        | set(range(0x0A90, 0x0AF0))
        | set(range(0x0C90, 0x0CF0))
        | set(range(0x0EB0, 0x1000))
    )


def test_real_transition_font_and_de1c_special_provenance(real_timeline, real_operations):
    # Transition font final values.
    for offset, expected in zip(range(0x1D00, 0x1D20), tl.TRANSITION_FONT_EXPECTED):
        assert real_timeline.value_at(offset) == expected
        final = real_timeline.final_writer(offset)
        assert final["operation_id"] == "OP-008"
        assert final["operation_type"] == "fa45_bitstream_decode"
        history = real_timeline.provenance_at(offset)["write_history"]
        assert len(history) == 2
        assert [entry["operation_id"] for entry in history] == ["OP-006", "OP-008"]

    # DE1C(7) execution and overwrite history (initial DE1C(0) pass and FA45(14) wrote $1FF0 first).
    for offset in range(0x1FF0, 0x2000):
        provenance = real_timeline.provenance_at(offset)
        assert provenance["write_count"] == 5
        assert [entry["operation_id"] for entry in provenance["write_history"]] == [
            "OP-002", "OP-006", "OP-009", "OP-014", "OP-018",
        ]
        assert provenance["write_history"][2]["value"] == 0x80
        assert provenance["final_writer_operation_id"] == "OP-018"

    # DE1C(8) execution and overwrite history.
    for index, offset in enumerate(range(0x0000, 0x0020)):
        provenance = real_timeline.provenance_at(offset)
        assert provenance["write_count"] == 6
        assert [entry["operation_id"] for entry in provenance["write_history"]] == [
            "OP-001", "OP-003", "OP-010", "OP-011", "OP-015", "OP-019",
        ]
        expected_de1c8 = 0x80 if index < 16 else 0xFF
        assert provenance["write_history"][3]["value"] == expected_de1c8
        assert provenance["final_writer_operation_id"] == "OP-019"

    decoded7 = next(op for op in real_operations if op.label == "DE1C(7)").resolved_bytes()
    decoded8 = next(op for op in real_operations if op.label == "DE1C(8)").resolved_bytes()
    assert decoded7 == b"\x80" * 16
    assert decoded8 == b"\x80" * 16 + b"\xFF" * 16


def test_real_frame_960_reconstruction_matches_captures(real_timeline):
    image = real_timeline.reconstructed_bytes()
    assert len(image) == 8192
    assert image == FCEUX_CAPTURE_PATH.read_bytes()
    assert image == MESEN_CAPTURE_PATH.read_bytes()
    mask = real_timeline.known_mask_bytes()
    assert mask == b"\x01" * 8192
    primary = real_timeline.compare(FCEUX_CAPTURE_PATH.read_bytes())
    assert primary["matches"] == 8192
    assert primary["mismatches"] == 0
    assert primary["unknown_skipped_bytes"] == 0
    assert primary["complete_and_matching"] is True
    assert primary["mismatch_entries"] == []


def test_real_intermediate_frame_and_operation_states(real_timeline):
    at_20 = real_timeline.reconstruct_at(frame=20)
    cov20 = at_20.coverage()
    assert cov20["known_bytes"] == 2512
    assert cov20["covered_ranges"] == ["$0000-$09CF"]
    assert cov20["operations_applied"] == 1
    assert at_20.final_writer(0)["operation_id"] == "OP-001"

    at_639 = real_timeline.reconstruct_at(frame=639)
    assert at_639.value_at(0x1FF0) == 0x80
    assert at_639.final_writer(0x1FF0)["operation_id"] == "OP-009"

    after_clear = real_timeline.reconstruct_at(operation_index=10)
    assert after_clear.value_at(0x0000) == 0x00
    assert after_clear.final_writer(0x0000)["operation_id"] == "OP-010"
    assert after_clear.value_at(0x1FF0) == 0x80
    after_de1c8 = real_timeline.reconstruct_at(operation_index=11)
    assert after_de1c8.value_at(0x0000) == 0x80
    assert after_de1c8.value_at(0x001F) == 0xFF
    assert after_de1c8.final_writer(0x0000)["operation_id"] == "OP-011"
    assert real_timeline.reconstruct_at(frame=960).coverage()["known_bytes"] == 8192


# ---------------------------------------------------------------- runtime trace / filtering

def test_address_filter_is_explicit():
    assert tl.is_chr_ram_address(0x0000)
    assert tl.is_chr_ram_address(0x1FFF)
    assert not tl.is_chr_ram_address(0x2000)
    assert not tl.is_chr_ram_address(0x3F1F)
    assert not tl.is_chr_ram_address(-1)
    assert not tl.is_chr_ram_address(0x2000, chr_size=0x2000)
    assert tl.is_chr_ram_address(0x1FFF, chr_size=0x2000)


def test_writer_pc_classification_and_d98b_da92_exclusion():
    d98b = tl.classify_writer_pc(0xD9E4)
    assert d98b["static_store_pc"] == 0xD9E1
    assert d98b["region"] == "$D98B routine"
    assert d98b["is_chr_writer_class"] is False
    da92_a = tl.classify_writer_pc(0xDAB8)
    da92_b = tl.classify_writer_pc(0xDAE0)
    assert da92_a["static_store_pc"] == 0xDAB5
    assert da92_b["static_store_pc"] == 0xDADD
    assert "$DA92/$DA5A VRAM queue" in da92_a["region"]
    assert tl.classify_writer_pc(0x92CF)["is_chr_writer_class"] is True
    assert tl.classify_writer_pc(0xDEAD)["region"] == "unknown"

    # Synthetic paired records: address filtering, not writer-PC filtering, decides CHR writes.
    cpu_records = [
        {"f": 1, "c": 100, "pc": 0xD9E4, "a": 0x2007, "v": 0x11},
        {"f": 1, "c": 110, "pc": 0xFB43, "a": 0x2007, "v": 0x22},
        {"f": 1, "c": 120, "pc": 0x92CF, "a": 0x2007, "v": 0x33},
        {"f": 1, "c": 130, "pc": 0xDAB8, "a": 0x2007, "v": 0x44},
    ]
    ppu_records = [
        {"f": 1, "c": 101, "pc": 1, "a": 0x2000, "v": 0x11},
        {"f": 1, "c": 111, "pc": 1, "a": 0x0010, "v": 0x22},
        {"f": 1, "c": 121, "pc": 1, "a": 0x1FFF, "v": 0x33},
        {"f": 1, "c": 131, "pc": 1, "a": 0x3F00, "v": 0x44},
    ]
    paired = tl.pair_ppu_writes(cpu_records, ppu_records)
    assert paired["value_mismatches"] == 0
    assert paired["cycle_delta_plus_one_all"] is True
    filtered = tl.filter_ppu_writes_by_address(paired)
    assert [event["ppu_address"] for event in filtered["chr_events"]] == [0x0010, 0x1FFF]
    assert [event["ppu_address"] for event in filtered["non_chr_events"]] == [0x2000, 0x3F00]
    assert [event["writer_pc"] for event in filtered["chr_events"]] == [0xFB43, 0x92CF]


def test_runtime_trace_correlation_real(phase6_bundle):
    trace = phase6_bundle["context"]["trace"]
    assert trace["status"] == "passed"
    assert trace["pairing_checks"]["cpu_record_count"] == 113478
    assert trace["pairing_checks"]["cpu_2007_write_count"] == 69132
    assert trace["pairing_checks"]["ppu_bus_write_count"] == 69132
    assert trace["pairing_checks"]["paired_1_to_1"] is True
    assert trace["pairing_checks"]["cycle_delta_plus_one_all"] is True
    assert trace["pairing_checks"]["cycle_delta_mismatches"] == 0
    assert trace["pairing_checks"]["value_mismatches"] == 0
    assert trace["pairing_checks"]["frame_crossing_pair_count"] == 3
    assert trace["chr_writes"]["observed_total"] == 31648
    assert trace["chr_writes"]["unique_addresses"] == 8192
    assert trace["chr_writes"]["covers_all_chr_ram"] is True
    assert trace["chr_writes"]["writer_pc_counts"] == {
        "$92CF": 4096, "$DF02": 13219, "$DF0C": 3725, "$FB43": 5304, "$FB55": 5304,
    }
    assert trace["sessions_observed"] == 31
    assert trace["sessions_expected"] == 31
    assert trace["totals"] == {
        "observed_chr_writes": 31648,
        "expected_chr_writes": 31648,
        "address_mismatches": 0,
        "value_mismatches": 0,
        "writer_pc_mismatches": 0,
        "session_count_matches": True,
        "all_sessions_matched": True,
    }
    assert all(session["status"] == "matched" for session in trace["sessions"])
    assert trace["non_chr_ppu_writes"]["observed_total"] == 37484
    non_chr_pcs = trace["non_chr_ppu_writes"]["writer_pc_counts"]
    assert non_chr_pcs["$D9E4"] == 9136
    assert non_chr_pcs["$DAB8"] == 2781
    assert non_chr_pcs["$DAE0"] == 1298
    assert non_chr_pcs["$FB43"] == 1024  # FA94 nametable writes excluded
    assert non_chr_pcs["$FB55"] == 1024
    assert all(
        int(page[1:], 16) >= 0x20
        for page in trace["non_chr_ppu_writes"]["address_page_counts"]
    )
    for session in trace["sessions"]:
        assert session["cpu_cycle_start"] <= session["cpu_cycle_end"]
        assert session["chr_stream_index_end"] - session["chr_stream_index_start"] + 1 == session["decoded_size"]


# ---------------------------------------------------------------- emulator comparison

def test_cross_emulator_comparison_real(phase6_bundle):
    emulator = phase6_bundle["artifacts"]["emulator_comparison.json"].decode("utf-8")
    data = json.loads(emulator)
    assert data["status"] == "passed"
    assert data["fceux"]["emulator"] == "FCEUX"
    assert data["fceux"]["version"] == "2.8.1 (win64 portable)"
    assert data["mesence"]["version"] == "2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2"
    assert data["fceux"]["sha256"] == tl.EXPECTED_INPUTS["fceux_capture"]["sha256"]
    assert data["mesence"]["sha256"] == tl.EXPECTED_INPUTS["mesen_capture"]["sha256"]
    assert data["comparison"]["bytes_compared"] == 8192
    assert data["comparison"]["differing_bytes"] == 0
    assert data["comparison"]["fully_identical"] is True
    assert data["comparison"]["hashes_equal"] is True
    assert "not hardware proof" in data["epistemic_distinction"]["hardware_behavior"]
    assert "separate" in data["epistemic_distinction"]["independent_rom_reconstruction"].lower()


def test_cross_emulator_comparison_detects_synthetic_difference(tmp_path):
    left = tmp_path / "left.bin"
    right = tmp_path / "right.bin"
    left.write_bytes(bytes([0x00] * 16))
    right_bytes = bytearray([0x00] * 16)
    right_bytes[3] = 0xFF
    right.write_bytes(bytes(right_bytes))
    result = tl.compare_emulator_captures(left, right)
    assert result["comparison"]["bytes_compared"] == 16
    assert result["comparison"]["differing_bytes"] == 1
    assert result["comparison"]["fully_identical"] is False
    assert result["comparison"]["differing_offsets_sample"][0]["offset"] == 3
    assert result["status"] == "failed"


# ---------------------------------------------------------------- artifacts / evidence / model

def test_artifact_set_complete_and_comparison_artifact(phase6_bundle):
    artifacts = phase6_bundle["artifacts"]
    for name in (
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
        "preservation_verification.json",
    ):
        assert name in artifacts, name
    comparison = json.loads(artifacts["chr_ram_comparison.json"])
    assert comparison["status"] == "passed"
    assert comparison["comparison"]["matches"] == 8192
    assert comparison["comparison"]["mismatches"] == 0
    assert comparison["comparison"]["unknown_skipped_bytes"] == 0
    assert comparison["secondary_comparison"]["matches"] == 8192
    assert "never inputs" in comparison["role_statement"]
    assert artifacts["chr_ram_reconstruction.bin"] == FCEUX_CAPTURE_PATH.read_bytes()
    assert artifacts["chr_ram_known_mask.bin"] == b"\x01" * 8192

    provenance = json.loads(artifacts["chr_ram_provenance.json"])
    assert provenance["known_count"] == 8192
    assert provenance["unknown_count"] == 0
    assert len(provenance["addresses"]) == 8192
    assert all(item["known"] for item in provenance["addresses"])
    special = provenance["special_findings_provenance"]
    assert special["transition_font_1D00_1D1F"]["values_match_expected"] is True
    assert special["de1c_7_1FF0_1FFF"]["decoded_summary"] == "16 x $80"
    assert special["de1c_8_0000_001F"]["decoded_bytes_hex"] == ("80" * 16 + "FF" * 16).upper()
    assert special["clear_loop_92AA"]["final_writer_bytes"] == 544
    assert special["clear_loop_92AA"]["destination_range"] == "$0000-$0FFF"

    coverage_doc = json.loads(artifacts["chr_ram_coverage_report.json"])
    assert all(coverage_doc["checks"].values())
    assert coverage_doc["final_writer_histogram"]["OP-010"] == 544
    assert coverage_doc["final_writer_histogram"]["OP-008"] == 32


def test_evidence_records_generated(phase6_bundle):
    artifacts = phase6_bundle["artifacts"]
    evidence_doc = json.loads(artifacts["verification_evidence.json"])
    records = {record["id"]: record for record in evidence_doc["new_evidence_records"]}
    assert set(records) == {"EVD-0024", "EVD-0025", "EVD-0026"}
    assert records["EVD-0024"]["source_class"] == "runtime_capture"
    assert records["EVD-0024"]["confidence"] == "OBSERVED"
    assert records["EVD-0024"]["producer"]["tool"] == "MesenCE (Mesen.exe)"
    assert records["EVD-0025"]["source_class"] == "derived_analysis"
    assert records["EVD-0025"]["confidence"] == "STRONGLY INFERRED"
    assert records["EVD-0026"]["source_class"] == "verification_execution"
    assert records["EVD-0026"]["confidence"] == "OBSERVED"
    assert records["EVD-0026"]["producer"] == {
        "tool": "rom_inspector.chr_ram_timeline",
        "version": "1.0.0",
        "origin": "recorded_in_source",
    }
    for evidence_id, record in records.items():
        assert record["legacy_ids"] == []
        assert record["authority_assessment"]["status"] == "unclassified"
        assert record["missing_metadata"] == []
        assert record["legacy_v1"] is None
    execution = records["EVD-0026"]["verification_execution"]
    assert execution["verifier"] == {
        "identity": "rom_inspector.chr_ram_timeline",
        "version": "1.0.0",
    }
    assert execution["operation"] == "chr_ram_timeline_reconstruct"
    assert execution["obligation_id"] == "OBL-0002"
    assert execution["claim_id"] == "CL10"
    assert execution["deterministic"] is True
    assert execution["result_summary"]["status"] == "passed"
    assert execution["result_summary"]["known_bytes_at_frame_960"] == 8192
    assert execution["result_summary"]["unknown_bytes_at_frame_960"] == 0
    assert execution["result_summary"]["mismatching_bytes"] == 0
    assert execution["input_hashes"]
    assert all(item["valid"] is True for item in execution["input_hashes"])
    assert execution["output_hashes"]
    core_artifacts = phase6_bundle["core_artifacts"]
    for item in execution["output_hashes"]:
        assert tl.sha256_bytes(core_artifacts[item["path"]]) == item["sha256"]
        assert item["size_bytes"] == len(core_artifacts[item["path"]])
    assert evidence_doc["evidence_record"]["id"] == "EVD-0026"
    assert evidence_doc["obligation_0001_preserved"] is True
    assert evidence_doc["claim_confidence"]["confidence"] == "OBSERVED"
    assert evidence_doc["claim_confidence"]["confidence_unchanged"] is True
    assert evidence_doc["verification_result"]["status"] == "passed"


def test_obligation_0002_update_and_i09(phase6_bundle):
    model = phase6_bundle["model"]
    obligations = {item["id"]: item for item in model["reconstruction_obligations"]}
    assert set(obligations) == {"OBL-0001", "OBL-0002"}
    obl2 = obligations["OBL-0002"]
    assert obl2["claim_id"] == "CL10"
    assert obl2["verification_status"] == "passed"
    assert obl2["verification_status_origin"] == "recorded_in_source"
    assert obl2["verifier"] == {
        "identity": "rom_inspector.chr_ram_timeline",
        "version": "1.0.0",
        "origin": "recorded_in_source",
    }
    assert obl2["produced_evidence_ids"] == ["EVD-0026"]
    assert obl2["expected_result"]["expected_covered_bytes"] == 8192
    assert obl2["expected_result"]["expected_uncovered_bytes"] == 0
    assert obl2["expected_result"]["expected_uncovered_ranges"] == []
    assert obl2["expected_result"]["expected_mismatches"] == 0
    assert obl2["actual_result"]["status"] == "passed"
    assert obl2["actual_result"]["known_bytes_at_frame_960"] == 8192
    assert obl2["actual_result"]["unknown_bytes_at_frame_960"] == 0
    assert obl2["actual_result"]["mismatching_bytes"] == 0
    assert obl2["actual_result"]["acceptance_criteria_met"] is True
    required_by_id = [item["evidence_id"] for item in obl2["required_inputs"]]
    assert "EVD-0001" in required_by_id and "EVD-0007" in required_by_id
    assert "EVD-0013" in required_by_id and "EVD-0024" in required_by_id
    assert any(item["legacy_evidence_id"] is None for item in obl2["required_inputs"])
    assert obl2["historical_basis"]

    inconsistencies = {item["id"]: item for item in model["artifact_inconsistencies"]}
    assert "I09" in inconsistencies
    i09 = inconsistencies["I09"]
    assert "EVD-0024" in i09["evidence_refs"]
    assert "EVD-0025" in i09["evidence_refs"]
    assert i09["legacy_evidence_refs"] == []
    assert "$0000-$0FFF" in i09["finding"]
    assert "DE1C(8)" in i09["finding"]
    assert "576" in i09["finding"]


def test_obligation_0001_and_cl10_preserved(phase6_bundle):
    base = json.loads(BASE_MODEL_PATH.read_text(encoding="utf-8"))
    model = phase6_bundle["model"]
    base_obl1 = next(item for item in base["reconstruction_obligations"] if item["id"] == "OBL-0001")
    model_obl1 = next(item for item in model["reconstruction_obligations"] if item["id"] == "OBL-0001")
    assert model_obl1 == base_obl1
    assert model_obl1["verification_status"] == "passed"
    base_cl10 = next(item for item in base["claims"] if item["id"] == "CL10")
    model_cl10 = next(item for item in model["claims"] if item["id"] == "CL10")
    assert model_cl10 == base_cl10
    assert model_cl10["confidence"] == "OBSERVED"
    assert model["evidence"]["records"][:len(base["evidence"]["records"])] == base["evidence"]["records"]
    assert model["evidence"]["relationships"] == base["evidence"]["relationships"]
    assert phase6_bundle["validation"]["deep_equality"]["OBL-0001_unchanged"] is True
    assert phase6_bundle["validation"]["deep_equality"]["CL10_confidence_unchanged"] is True
    assert phase6_bundle["validation"]["deep_equality_passed"] is True


def test_phase6_schema_validation_and_backward_compatibility(phase6_bundle):
    base_model = json.loads(BASE_MODEL_PATH.read_text(encoding="utf-8"))
    base_schema = json.loads(BASE_SCHEMA_PATH.read_text(encoding="utf-8"))
    phase6_schema = phase6_bundle["phase6_schema"]
    model = phase6_bundle["model"]
    assert phase6_schema["$id"] == "urn:rom-inspector:semantic-model-v2-phase6:2.0.0"
    assert base_schema["$id"] == "urn:rom-inspector:semantic-model-v2-verified:2.0.0"
    # Original Phase 5 verified schema must still validate the original verified model.
    assert list(Draft202012Validator(base_schema).iter_errors(base_model)) == []
    # Phase 6 schema must validate both the Phase 5 model and the Phase 6 model.
    assert list(Draft202012Validator(phase6_schema).iter_errors(base_model)) == []
    assert list(Draft202012Validator(phase6_schema).iter_errors(model)) == []
    assert phase6_bundle["validation"]["valid"] is True
    assert phase6_bundle["validation"]["schema_valid"] is True
    # Phase 5 EVD-0023 remains valid under the extended schema.
    evd23 = next(record for record in model["evidence"]["records"] if record["id"] == "EVD-0023")
    assert evd23["verification_execution"]["verifier"]["identity"] == "rom_inspector.chr_ram_verifier"
    # Schema rejects a mutated new record.
    mutated = copy.deepcopy(model)
    evd26 = next(record for record in mutated["evidence"]["records"] if record["id"] == "EVD-0026")
    evd26["confidence"] = "OBSERVED"
    evd26["verification_execution"]["result_summary"]["status"] = "invalid-status"
    assert list(Draft202012Validator(phase6_schema).iter_errors(mutated)) != []
    # Original schema and verified schema files are unchanged on disk.
    assert tl.sha256_file(REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "semantic_model.v2.schema.json") == "18643bab2a1716133113d3e6897ac2d256ab6414949414adf350f35d317f1c10"
    assert tl.sha256_file(BASE_SCHEMA_PATH) == "a88aa461817acedf51ab3e52d91e8caa29d8299867cd702cb7d6bbd41618e47e"
    assert tl.sha256_file(BASE_MODEL_PATH) == "8d492142e92c0272341bbf31b62b63f771691feb53cb398ff12dc9151ac94a94"


def test_preservation_verification_real_and_synthetic(phase6_bundle):
    preservation = phase6_bundle["preservation"]
    assert preservation is not None
    assert preservation["status"] == "passed"
    assert preservation["modified_count"] == 0
    assert preservation["missing_count"] == 0
    assert preservation["unchanged_count"] == preservation["protected_files_checked"]
    assert preservation["key_protected_all_unchanged"] is True
    assert tl.sha256_file(REPO_ROOT / "src" / "rom_inspector" / "chr_ram_verifier.py") == (
        "de9bb226244a783729895df261b751dd51cc238aaa9311a306a2fa14c82a3cc6"
    )
    assert tl.sha256_file(ROM_PATH) == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    assert tl.sha256_file(FCEUX_CAPTURE_PATH) == "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"
    key_statuses = {item["path"]: item["status"] for item in preservation["key_protected_checks"]}
    assert key_statuses["output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json"] == "unchanged"
    assert key_statuses["output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json"] == "unchanged"

    # Synthetic preservation: unchanged, modified, missing.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a.txt").write_text("alpha", encoding="utf-8")
        (root / "b.txt").write_text("beta", encoding="utf-8")
        baseline = root / "baseline.json"
        baseline.write_text(json.dumps({
            "scope": "synthetic",
            "files": [
                {"path": "a.txt", "size": 5, "sha256": tl.sha256_bytes(b"alpha")},
                {"path": "b.txt", "size": 4, "sha256": tl.sha256_bytes(b"beta")},
                {"path": "c.txt", "size": 5, "sha256": tl.sha256_bytes(b"gamma")},
            ],
        }), encoding="utf-8")
        verify = tl.verify_preservation(root, baseline)
        assert verify["modified_count"] == 0
        assert verify["missing_count"] == 1
        assert verify["missing"] == ["c.txt"]
        assert verify["status"] == "failed"
        (root / "a.txt").write_text("ALPHA", encoding="utf-8")
        verify_mod = tl.verify_preservation(root, baseline)
        assert verify_mod["modified_count"] == 1
        assert verify_mod["modified"][0]["path"] == "a.txt"
        assert verify_mod["status"] == "failed"


def test_outputs_are_deterministic(phase6_bundle):
    second = tl.build_phase6_bundle(REPO_ROOT)
    assert set(second["artifacts"]) == set(phase6_bundle["artifacts"])
    for name, data in phase6_bundle["artifacts"].items():
        assert second["artifacts"][name] == data, name
    # No timestamps or machine-specific absolute paths in deterministic JSON artifacts.
    for name in (
        "chr_ram_write_catalog.json",
        "chr_ram_timeline.json",
        "chr_ram_coverage_report.json",
        "chr_ram_comparison.json",
        "emulator_comparison.json",
        "verification_evidence.json",
        "semantic_model.v2.phase6.json",
        "semantic_model.v2.phase6.schema.json",
    ):
        text = phase6_bundle["artifacts"][name].decode("utf-8")
        assert "C:\\" not in text and "C:/Leonov" not in text
        assert "timestamp" not in text.lower() or "timestamps_included" in text.lower()
        assert "generated_at" not in text.lower()


def test_end_to_end_run_writes_artifacts(tmp_path):
    test_summary = {
        "status": "passed",
        "baseline_tests_passed": 164,
        "phase6_tests_passed": 1,
        "full_suite_status": "passed",
    }
    outcome = tl.run_phase6(REPO_ROOT, tmp_path, test_summary=test_summary)
    assert outcome["result_summary"]["status"] == "passed"
    assert outcome["validation"]["valid"] is True
    assert outcome["preservation"]["status"] == "passed"
    for name in (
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
        "preservation_verification.json",
    ):
        assert (tmp_path / name).is_file(), name
    assert (tmp_path / "ACCEPTANCE_REPORT.md").read_text(encoding="utf-8").count("**Overall status: PASSED**") == 1
    # Baseline is preserved and not overwritten by run_phase6.
    assert not (tmp_path / "preservation_baseline.sha256.json").exists()
    # Generated model validates independently.
    schema = json.loads((tmp_path / "semantic_model.v2.phase6.schema.json").read_text(encoding="utf-8"))
    model = json.loads((tmp_path / "semantic_model.v2.phase6.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(model)) == []
    # Outputs are deterministic when regenerated.
    second = tl.build_phase6_bundle(REPO_ROOT, test_summary=test_summary)
    for name in tl.ARTIFACT_NAMES:
        assert (tmp_path / name).read_bytes() == second["artifacts"][name], name


def test_cli_run_subcommand(tmp_path):
    import os

    output_dir = tmp_path / "out"
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "rom_inspector.chr_ram_timeline",
            "run",
            "--repo-root",
            str(REPO_ROOT),
            "--output-dir",
            str(output_dir),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )
    assert result.returncode == 0, result.stderr
    assert "status=passed" in result.stdout
    assert "model_validation=True" in result.stdout
    assert (output_dir / "semantic_model.v2.phase6.json").is_file()


def test_delivered_phase6_artifacts_exist_and_match_generated(phase6_bundle):
    required = list(tl.ARTIFACT_NAMES) + ["preservation_verification.json", "preservation_baseline.sha256.json"]
    for name in required:
        assert (PHASE6_DIR / name).is_file(), name
    for name in tl.ARTIFACT_NAMES:
        if name in ("ACCEPTANCE_REPORT.md", "phase6_research_report.md", "verification_evidence.json", "semantic_model.v2.phase6.json"):
            # These include the final test summary/validation context; core fields must still match.
            continue
        assert (PHASE6_DIR / name).read_bytes() == phase6_bundle["artifacts"][name], name
    delivered_model = json.loads((PHASE6_DIR / "semantic_model.v2.phase6.json").read_text(encoding="utf-8"))
    assert next(item for item in delivered_model["reconstruction_obligations"] if item["id"] == "OBL-0002")["verification_status"] == "passed"
    delivered_schema = json.loads((PHASE6_DIR / "semantic_model.v2.phase6.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(delivered_schema).iter_errors(delivered_model)) == []
    delivered_verification = json.loads((PHASE6_DIR / "verification_evidence.json").read_text(encoding="utf-8"))
    assert delivered_verification["evidence_record"]["id"] == "EVD-0026"
    assert delivered_verification["obligation_update"]["id"] == "OBL-0002"
