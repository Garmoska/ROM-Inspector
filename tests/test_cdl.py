from __future__ import annotations

import json

import pytest

from rom_inspector.address_model import AddressTranslator
from rom_inspector.cdl import (
    CDL_PRG_BELOW_8000,
    CDL_PRG_CODE,
    CDL_PRG_DATA,
    CDL_PRG_INDIRECT_CODE,
    CDL_PRG_INDIRECT_DATA,
    CdlError,
    analyze_cdl,
    iter_trace_events,
    join_with_trace,
    load_cdl,
    parse_cdl,
    summarize_prg,
)
from rom_inspector.cli import main
from rom_inspector.mapper_profile import build_mapper_profile
from rom_inspector.rom_parser import parse_header

from conftest import make_nes2_header, make_nes2_rom


def _profile_translator():
    header = parse_header(make_nes2_header(16, 0, mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    profile = build_mapper_profile(header, prg_size=16 * 16384, prg_file_offset=0x10)
    return profile, AddressTranslator(profile)


def _cdl_bytes(size: int = 16 * 16384) -> bytearray:
    return bytearray(size)


def test_parse_cdl_validates_size_and_splits_prg_chr():
    image = parse_cdl(bytes([0x01, 0x02, 0x00]), prg_size=2, chr_size=1, source="x.cdl")
    assert image.prg == bytes([0x01, 0x02])
    assert image.chr == bytes([0x00])
    assert image.prg_size == 2 and image.chr_size == 1
    assert image.sources == ("x.cdl",)
    assert image.file_sha256
    assert image.prg_byte(0) == 0x01
    with pytest.raises(CdlError):
        image.prg_byte(2)


def test_parse_cdl_rejects_wrong_lengths_and_bad_arguments():
    with pytest.raises(CdlError):
        parse_cdl(b"\x00" * 10, prg_size=16, chr_size=0)
    with pytest.raises(CdlError):
        parse_cdl(b"\x00" * 17, prg_size=16, chr_size=0)
    with pytest.raises(CdlError):
        parse_cdl(b"\x00" * 16, prg_size=0, chr_size=0)
    with pytest.raises(CdlError):
        parse_cdl(b"\x00" * 16, prg_size=16, chr_size=-1)
    with pytest.raises(CdlError):
        parse_cdl("not bytes", prg_size=16, chr_size=0)  # type: ignore[arg-type]


def test_load_cdl_missing_file(tmp_path):
    with pytest.raises(CdlError):
        load_cdl(tmp_path / "missing.cdl", prg_size=16, chr_size=0)


def test_flag_helpers_classification_and_counts():
    image = parse_cdl(
        bytes([
            CDL_PRG_CODE,
            CDL_PRG_DATA,
            CDL_PRG_CODE | CDL_PRG_DATA,
            CDL_PRG_CODE | CDL_PRG_INDIRECT_CODE | 0x04,
            CDL_PRG_INDIRECT_DATA | CDL_PRG_BELOW_8000 | CDL_PRG_DATA,
            0x00,
        ]),
        prg_size=6,
        chr_size=0,
    )
    assert image.is_code(0) and not image.is_data(0)
    assert image.classification(0) == "code"
    assert image.classification(1) == "data"
    assert image.classification(2) == "code_and_data"
    assert image.classification(5) == "unlogged"
    assert image.is_indirect_code(3)
    assert image.cpu_area_bits(3) == 0x04
    assert image.is_indirect_data(4) and image.accessed_below_8000(4)
    counts = image.prg_flag_counts()
    assert counts["code_bytes"] == 3
    assert counts["data_bytes"] == 3
    assert counts["both_bytes"] == 1
    assert counts["unlogged_bytes"] == 1
    assert counts["indirect_code_bytes"] == 1
    assert counts["indirect_data_bytes"] == 1
    assert counts["below_8000_bytes"] == 1


def test_chr_flag_counts():
    image = parse_cdl(bytes([0x00, 0x00]) + bytes([0x01, 0x02, 0x03, 0x00]), prg_size=2, chr_size=4)
    counts = image.chr_flag_counts()
    assert counts == {"chr_size": 4, "drawn_bytes": 2, "read_2007_bytes": 2, "unlogged_bytes": 1}


def test_merge_is_bitwise_or_and_keeps_sources():
    a = parse_cdl(bytes([0x01, 0x00, 0x04]), prg_size=3, chr_size=0, source="a.cdl")
    b = parse_cdl(bytes([0x02, 0x01, 0x08]), prg_size=3, chr_size=0, source="b.cdl")
    merged = a.merged_with(b)
    assert merged.prg == bytes([0x03, 0x01, 0x0C])
    assert merged.sources == ("a.cdl", "b.cdl")
    with pytest.raises(CdlError):
        a.merged_with(parse_cdl(b"\x00" * 4, prg_size=4, chr_size=0))


def test_mapper71_physical_bank_mapping_and_per_bank_summary():
    profile, translator = _profile_translator()
    cdl = _cdl_bytes()
    cdl[0] = CDL_PRG_CODE  # bank 0 $8000
    cdl[8 * 0x4000 + 0x12B2] = CDL_PRG_CODE | 0x00  # bank 8 $92B2 (area $8000-$9FFF)
    cdl[11 * 0x4000 + 0x3BB6] = CDL_PRG_CODE | 0x04  # bank 11 $BBB6 (area $A000-$BFFF)
    cdl[12 * 0x4000 + 0x3500] = CDL_PRG_CODE | 0x04  # bank 12 $B500
    cdl[15 * 0x4000 + 0x2E73] = CDL_PRG_CODE | 0x0C  # fixed bank 15 $EE73 (area $E000-$FFFF)
    cdl[15 * 0x4000 + 0x2E80] = CDL_PRG_DATA | 0x0C | CDL_PRG_INDIRECT_DATA
    image = parse_cdl(bytes(cdl), prg_size=16 * 0x4000, chr_size=0, source="session.cdl")

    rec_11 = image.record_for_prg_offset(translator, 0x2FBB6)
    assert (rec_11.physical_bank, rec_11.cpu_address, rec_11.bank_offset) == (11, 0xBBB6, 0x3BB6)
    assert (rec_11.prg_offset, rec_11.file_offset, rec_11.window) == (0x2FBB6, 0x02FBC6, "switchable")
    rec_15 = image.record_for_prg_offset(translator, 0x3EE73)
    assert (rec_15.physical_bank, rec_15.cpu_address, rec_15.bank_offset) == (15, 0xEE73, 0x2E73)
    assert (rec_15.prg_offset, rec_15.file_offset, rec_15.window) == (0x3EE73, 0x03EE83, "fixed")

    summary = summarize_prg(image, translator)
    banks = {b["physical_bank"]: b for b in summary["banks"]}
    assert len(banks) == 16
    assert banks[11]["code_bytes"] == 1 and banks[11]["cpu_window"] == ["0x8000", "0xBFFF"]
    assert banks[11]["prg_offset_base"] == "0x2C000" and banks[11]["file_offset_base"] == "0x02C010"
    assert banks[11]["first_access_cpu_area_counts"] == {"$A000-$BFFF": 1}
    assert banks[15]["role"] == "fixed" and banks[15]["cpu_window"] == ["0xC000", "0xFFFF"]
    assert banks[15]["code_bytes"] == 1 and banks[15]["data_bytes"] == 1
    assert banks[15]["indirect_data_bytes"] == 1
    assert banks[15]["first_access_cpu_area_counts"] == {"$E000-$FFFF": 2}
    assert summary["totals"]["code_bytes"] == 5
    assert summary["totals"]["data_bytes"] == 1
    assert summary["totals"]["unlogged_bytes"] == 16 * 0x4000 - 6
    assert summary["chr_size"] == 0 and summary["prg_file_offset"] == "0x10"
    assert any("CIC stun latch" in note for note in summary["limitations"])


def test_summarize_rejects_prg_size_mismatch():
    _, translator = _profile_translator()
    image = parse_cdl(b"\x00" * 0x4000, prg_size=0x4000, chr_size=0)
    with pytest.raises(CdlError):
        summarize_prg(image, translator)


def test_join_with_trace_detects_mismatch_and_maps_canonical_record():
    _, translator = _profile_translator()
    cdl = _cdl_bytes()
    cdl[11 * 0x4000 + 0x3BB6] = CDL_PRG_CODE  # code
    cdl[8 * 0x4000 + 0x12B2] = CDL_PRG_CODE
    image = parse_cdl(bytes(cdl), prg_size=16 * 0x4000, chr_size=0)
    events = [
        {
            "event": "exec",
            "address": {"physical_bank": 11, "prg_offset": "0x2FBB6", "cpu_address": "0xBBB6"},
        },
        {
            "event": "exec",
            "address": {"physical_bank": 11, "prg_offset": "0x2FBB6", "cpu_address": "0xBBB6"},
        },
        {
            "event": "exec",
            "address": {"physical_bank": 8, "prg_offset": "0x212B2", "cpu_address": "0x92B2"},
        },
        {
            "event": "exec",
            "address": {"physical_bank": 15, "prg_offset": "0x3EE73", "cpu_address": "0xEE73"},
        },
        {"event": "mapper_write", "address": {"prg_offset": "0x3CFE8"}},
        {"event": "exec", "address": {}},
    ]
    join = join_with_trace(image, translator, events)
    assert join["trace_events_total"] == 6
    assert join["trace_exec_events"] == 4
    assert join["trace_invalid_exec_events"] == 1
    assert join["trace_unique_prg_offsets"] == 3
    assert join["trace_offsets_marked_code"] == 2
    assert join["trace_offsets_not_marked_code"] == 1
    assert join["mismatch_total"] == 1
    sample = join["mismatch_samples"][0]
    assert sample["physical_bank"] == 15
    assert sample["prg_offset"] == "0x3EE73"
    assert sample["file_offset"] == "0x03EE83"
    assert sample["cpu_address"] == "0xEE73"
    assert sample["window"] == "fixed"
    assert sample["cdl_byte"] == "0x00"
    assert sample["cdl_classification"] == "unlogged"
    assert join["cdl_code_bytes"] == 2
    assert join["cdl_code_offsets_observed_in_trace_windows"] == 2
    assert join["cdl_code_bytes_not_observed_in_trace_windows"] == 0
    by_bank = {b["physical_bank"]: b for b in join["trace_by_bank"]}
    assert by_bank[11]["exec_events"] == 2 and by_bank[11]["unique_prg_offsets"] == 1
    assert by_bank[15]["not_marked_code_in_cdl"] == 1


def test_join_with_empty_trace_and_analyze_cdl():
    _, translator = _profile_translator()
    image = parse_cdl(bytes(16 * 0x4000), prg_size=16 * 0x4000, chr_size=0)
    join = join_with_trace(image, translator, [])
    assert join["trace_unique_prg_offsets"] == 0
    assert join["agreement_ratio"] is None
    doc = analyze_cdl(image, translator, trace_events=None)
    assert doc["schema"] == "rom-inspector-cdl-analysis/1"
    assert doc["status"] == "ok" and doc["trace_join"] is None
    doc2 = analyze_cdl(image, translator, trace_events=iter([]), trace_file="traces/bank_trace_events.ndjson")
    assert doc2["trace_join"]["trace_file"] == "traces/bank_trace_events.ndjson"


def test_iter_trace_events_reads_ndjson_and_rejects_bad_json(tmp_path):
    good = tmp_path / "events.ndjson"
    good.write_text('{"event": "exec", "address": {"prg_offset": "0x0"}}\n\n{"event": "mapper_write"}\n', encoding="utf-8")
    events = list(iter_trace_events(good))
    assert [e["event"] for e in events] == ["exec", "mapper_write"]
    bad = tmp_path / "bad.ndjson"
    bad.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(CdlError):
        list(iter_trace_events(bad))
    with pytest.raises(CdlError):
        list(iter_trace_events(tmp_path / "missing.ndjson"))


def test_cli_cdl_optional_and_requires_bank_aware(tmp_path):
    prg = bytearray(16 * 0x4000)
    fixed = bytearray(b"\xEA" * 0x4000)
    fixed[0:3] = bytes([0xA9, 0x0B, 0x60])
    fixed[0x3FFA:0x4000] = bytes([0x00, 0xC0, 0x00, 0xC0, 0x00, 0xC0])
    prg[15 * 0x4000 : 16 * 0x4000] = fixed
    rom = tmp_path / "bankrom.nes"
    rom.write_bytes(make_nes2_rom(bytes(prg), b"", mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    cdl = tmp_path / "session.cdl"
    cdl_bytes = bytearray(16 * 0x4000)
    cdl_bytes[15 * 0x4000 : 15 * 0x4000 + 3] = bytes([0x0D, 0x0D, 0x0D])  # fixed bank code $C000-$C002
    cdl.write_bytes(bytes(cdl_bytes))

    out = tmp_path / "run_cdl"
    assert main(["analyze", "--rom", str(rom), "--output", str(out), "--bank-aware", "--cdl", str(cdl)]) == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["bank_model"]["status"] == "ok"
    assert metadata["stage_status"]["cdl"]["status"] == "ok"
    assert metadata["cdl"]["status"] == "ok"
    analysis = json.loads((out / "cdl_analysis.json").read_text(encoding="utf-8"))
    assert analysis["summary"]["totals"]["code_bytes"] == 3
    assert analysis["summary"]["file_sha256"]
    assert analysis["trace_join"] is None  # no --emulator run
    report = (out / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")
    assert "### FCEUX Code/Data Logger coverage (Phase 3A)" in report
    assert "Emulator-model limitations recorded" in report
    assert "No bank-aware trace file was available" in report

    # Default run without --cdl remains unchanged (no artifact, skipped stage).
    out_plain = tmp_path / "run_plain"
    assert main(["analyze", "--rom", str(rom), "--output", str(out_plain), "--bank-aware"]) == 0
    plain = json.loads((out_plain / "metadata.json").read_text(encoding="utf-8"))
    assert plain["stage_status"]["cdl"]["status"] == "skipped"
    assert not (out_plain / "cdl_analysis.json").exists()
    assert "FCEUX Code/Data Logger coverage" not in (out_plain / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")

    # Wrong-size CDL fails gracefully without aborting the run.
    bad_cdl = tmp_path / "bad.cdl"
    bad_cdl.write_bytes(b"\x00" * 10)
    out_bad = tmp_path / "run_bad"
    assert main(["analyze", "--rom", str(rom), "--output", str(out_bad), "--bank-aware", "--cdl", str(bad_cdl)]) == 0
    bad = json.loads((out_bad / "metadata.json").read_text(encoding="utf-8"))
    assert bad["stage_status"]["cdl"]["status"] == "failed"
    assert "does not match expected" in bad["stage_status"]["cdl"]["reason"]


def test_cli_cdl_without_bank_aware_skips(tmp_path):
    prg = bytes([0xEA]) * 0x4000
    rom = tmp_path / "nrom.nes"
    rom.write_bytes(make_nes2_rom(prg, b"", mapper=0, submapper=0, timing=0, chr_ram_shift=7))
    cdl = tmp_path / "nrom.cdl"
    cdl.write_bytes(bytes(0x4000))
    out = tmp_path / "run"
    assert main(["analyze", "--rom", str(rom), "--output", str(out), "--cdl", str(cdl)]) == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["cdl"]["status"] == "skipped"
    assert "requires --bank-aware" in metadata["stage_status"]["cdl"]["reason"]
    assert not (out / "cdl_analysis.json").exists()
