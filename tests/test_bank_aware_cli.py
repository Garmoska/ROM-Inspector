from __future__ import annotations

import json

from rom_inspector.cli import main
from rom_inspector.report_generator import generate_report

from conftest import make_nes2_rom


def _synthetic_bank_rom(tmp_path):
    prg = bytearray(16 * 16384)
    for bank in range(15):
        prg[bank * 16384] = bank
    fixed = bytearray(b"\xEA" * 16384)
    # C000: LDA #$0B ; STA $C015 ; JSR $BBB6 ; LDA #$0C ; STA $C016 ; JSR $B500 ; JMP $C010
    program = bytes([
        0xA9, 0x0B, 0x8D, 0x15, 0xC0, 0x20, 0xB6, 0xBB,
        0xA9, 0x0C, 0x8D, 0x16, 0xC0, 0x20, 0x00, 0xB5,
        0x4C, 0x10, 0xC0,
    ])
    fixed[0:len(program)] = program
    fixed[0x3FFA:0x4000] = bytes([0x00, 0xC0, 0x00, 0xC0, 0x00, 0xC0])
    prg[15 * 16384:16 * 16384] = fixed
    path = tmp_path / "bankrom.nes"
    path.write_bytes(make_nes2_rom(bytes(prg), b"", mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    return path


def test_cli_bank_aware_static_outputs_and_report(tmp_path):
    rom = _synthetic_bank_rom(tmp_path)
    out = tmp_path / "analysis-v2"
    code = main(["analyze", "--rom", str(rom), "--output", str(out), "--bank-aware"])
    assert code == 0
    bank_map = json.loads((out / "bank_map.json").read_text(encoding="utf-8"))
    assert bank_map["mapper_profile"]["mapper_number"] == 71
    assert len(bank_map["banks"]) == 16
    resolution = json.loads((out / "cross_bank_resolution.json").read_text(encoding="utf-8"))
    assert resolution["summary"]["total_sites"] == 2
    assert resolution["summary"]["by_status"]["CONFIRMED"] == 2
    sites = {s["instruction"]["cpu_address"]: s for s in resolution["sites"]}
    assert sites["0xC005"]["selected_bank"] == 11
    assert sites["0xC005"]["target"]["cpu_address"] == "0xBBB6"
    assert sites["0xC005"]["target"]["prg_offset"] == "0x2FBB6"
    assert sites["0xC005"]["target"]["file_offset"] == "0x02FBC6"
    assert sites["0xC00D"]["selected_bank"] == 12
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    statuses = metadata["stage_status"]
    assert statuses["bank_model"]["status"] == "ok"
    assert statuses["bank_resolution"]["status"] == "ok"
    assert statuses["ghidra"]["status"] == "skipped"
    assert statuses["emulator"]["status"] == "skipped"
    assert metadata["run"]["rom_hash_unchanged"] is True
    report = (out / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")
    assert "## 12. Technical Limitations and Open Questions" in report
    assert "Canonical five-field address model and bank map (Phase 2)" in report
    assert "Static bank-state propagation and cross-bank call resolution (Phase 2)" in report
    assert "bank 11 @ 0xBBB6" in report
    # Errata reflected in report generation
    assert "Bit 4 (mirroring control)" not in report
    assert "bus conflicts are typical" not in report
    assert "bus-conflict-safe bank-select table" not in report
    assert "no documented bus conflicts" in report or "no bus conflicts" in report.lower()
    assert "$FFFA" in report  # vector storage slot shown


def test_cli_bank_aware_unsupported_mapper_skips_gracefully(nrom_ines_rom, tmp_path):
    out = tmp_path / "analysis-nrom"
    code = main(["analyze", "--rom", str(nrom_ines_rom), "--output", str(out), "--bank-aware"])
    assert code == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["bank_model"]["status"] == "skipped"
    assert "mapper 71" in metadata["stage_status"]["bank_model"]["reason"]
    assert metadata["stage_status"]["bank_resolution"]["status"] == "skipped"
    assert not (out / "bank_map.json").exists()
    assert (out / "ROM_ANALYSIS_REPORT.md").is_file()


def test_cli_bank_aware_report_no_side_artifacts(tmp_path):
    rom = _synthetic_bank_rom(tmp_path)
    out = tmp_path / "analysis-v2-report"
    assert main(["analyze", "--rom", str(rom), "--output", str(out), "--bank-aware"]) == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    # Re-render report from metadata to exercise report_generator standalone
    report = generate_report(metadata)
    assert "Phase 2 bank-aware analysis" in report
    assert "Static cross-bank call sites: **2**" in report
