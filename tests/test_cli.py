from __future__ import annotations

import json
from pathlib import Path

from rom_inspector.cli import main


def test_cli_base_run(synthetic_code_rom, tmp_path):
    out = tmp_path / "analysis"
    code = main(["analyze", "--rom", str(synthetic_code_rom), "--output", str(out)])
    assert code == 0
    report = out / "ROM_ANALYSIS_REPORT.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert "## 1. Executive Summary" in text
    assert "## 12. Technical Limitations and Open Questions" in text
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    statuses = metadata["stage_status"]
    assert statuses["rom_identification"]["status"] == "ok"
    assert statuses["binary_structure"]["status"] == "ok"
    assert statuses["code_analysis"]["status"] == "ok"
    assert statuses["graphics"]["status"] == "skipped"
    assert statuses["ghidra"]["status"] == "skipped"
    assert statuses["emulator"]["status"] == "skipped"
    assert metadata["run"]["rom_hash_unchanged"] is True
    assert (out / "logs" / "rom_inspector.log").is_file()
    assert (out / "disassembly" / "fixed_bank_recursive.asm").is_file()
    # original rom untouched
    assert metadata["run"]["rom_sha256_before"] == metadata["run"]["rom_sha256_after"]


def test_cli_graphics_flag(nrom_ines_rom, tmp_path):
    out = tmp_path / "analysis_graphics"
    code = main(["analyze", "--rom", str(nrom_ines_rom), "--output", str(out), "--graphics"])
    assert code == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["graphics"]["status"] == "ok"
    assert metadata["graphics"]["static_chr_available"] is True
    assert (out / "graphics" / "chr_rom" / "pattern_table_0_contact_sheet.png").is_file()
    text = (out / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")
    assert "Static CHR-ROM pattern tables" in text


def test_cli_invalid_rom(tmp_path, capsys):
    bad = tmp_path / "bad.nes"
    bad.write_bytes(b"not a rom at all")
    out = tmp_path / "analysis_bad"
    code = main(["analyze", "--rom", str(bad), "--output", str(out)])
    assert code == 2
    captured = capsys.readouterr()
    assert "error:" in captured.err.lower()


def test_cli_truncated_rom(tmp_path, capsys):
    from conftest import make_ines_rom

    rom = tmp_path / "trunc.nes"
    rom.write_bytes(make_ines_rom(bytes(32768), bytes(8192))[:-50])
    code = main(["analyze", "--rom", str(rom), "--output", str(tmp_path / "out_trunc")])
    assert code == 2
    assert "truncated" in capsys.readouterr().err.lower()


def test_cli_missing_file(tmp_path, capsys):
    code = main(["analyze", "--rom", str(tmp_path / "nope.nes"), "--output", str(tmp_path / "out_missing")])
    assert code == 2
    assert "not found" in capsys.readouterr().err.lower()


def test_cli_static_skipped_when_ghidra_missing(synthetic_code_rom, tmp_path):
    out = tmp_path / "analysis_no_ghidra"
    code = main([
        "analyze", "--rom", str(synthetic_code_rom), "--output", str(out),
        "--static", "--ghidra-dir", str(tmp_path / "no_ghidra_here"),
    ])
    assert code == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["ghidra"]["status"] == "skipped"
    assert "not found" in metadata["stage_status"]["ghidra"]["reason"].lower()
    assert metadata["ghidra"]["status"] == "skipped"
    text = (out / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")
    assert "Ghidra installation not found" in text or "Ghidra stage not run" in text


def test_cli_emulator_skipped_when_missing(synthetic_code_rom, tmp_path):
    out = tmp_path / "analysis_no_emu"
    code = main([
        "analyze", "--rom", str(synthetic_code_rom), "--output", str(out),
        "--emulator", "--emulator-path", str(tmp_path / "missing_emulator.exe"),
        "--graphics",
    ])
    assert code == 0
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["stage_status"]["emulator"]["status"] == "skipped"
    assert metadata["stage_status"]["graphics"]["status"] == "ok"
    assert metadata["graphics"]["runtime_capture"] is None
    text = (out / "ROM_ANALYSIS_REPORT.md").read_text(encoding="utf-8")
    assert "does not exist" in text or "not found" in text
