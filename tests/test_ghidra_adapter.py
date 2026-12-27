from __future__ import annotations

import json

from rom_inspector.binary_analyzer import analyze_binary
from rom_inspector.ghidra_adapter import (
    detect_ghidra,
    prepare_extracted_binaries,
    run_headless_import_export,
)
from rom_inspector.rom_parser import parse_rom


def _make_fake_ghidra(root):
    (root / "Ghidra" / "Processors" / "6502" / "data" / "languages").mkdir(parents=True)
    (root / "support").mkdir(parents=True)
    (root / "Ghidra" / "application.properties").write_text("application.version=12.1.4\n", encoding="utf-8")
    (root / "support" / "analyzeHeadless.bat").write_text("@echo off\n", encoding="utf-8")
    (root / "Ghidra" / "Processors" / "6502" / "data" / "languages" / "6502.ldefs").write_text(
        '<language_definitions><language processor="6502" id="6502:LE:16:default" slafile="6502.sla"/></language_definitions>',
        encoding="utf-8",
    )
    (root / "Ghidra" / "Processors" / "6502" / "data" / "languages" / "6502.sla").write_bytes(b"\x00")


def test_detect_ghidra_missing(tmp_path):
    info = detect_ghidra(tmp_path / "does_not_exist")
    assert info["present"] is False
    assert info["notes"]


def test_detect_ghidra_fake_install(tmp_path):
    root = tmp_path / "ghidra"
    _make_fake_ghidra(root)
    info = detect_ghidra(root, user_home=tmp_path / "home")
    assert info["present"] is True
    assert info["version"] == "12.1.4"
    assert info["language_supported"] is True
    assert info["language_id"] == "6502:LE:16:default"
    assert info["processor_2a03_definition"] is False
    assert info["analyze_headless"].endswith("analyzeHeadless.bat")
    assert any("2A03" in note for note in info["notes"])


def test_detect_ghidra_real_location_if_present():
    info = detect_ghidra(None)
    if info["present"]:
        assert info["version"] == "12.1.4"
        assert info["language_supported"] is True
        assert info["language_id"] == "6502:LE:16:default"


def test_prepare_extracted_binaries(synthetic_code_rom, tmp_path):
    rom = parse_rom(synthetic_code_rom)
    binary = analyze_binary(rom)
    ghidra_dir = tmp_path / "ghidra"
    result = prepare_extracted_binaries(rom, binary, ghidra_dir)
    assert (ghidra_dir / "extracted" / "synthetic_mapper71.prg").is_file()
    assert (ghidra_dir / "extracted" / "synthetic_mapper71_prg_flat32k.bin").is_file()
    mapping_path = ghidra_dir / "extracted" / "image_mapping.json"
    assert mapping_path.is_file()
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    assert mapping["bank_plan"]["bank_count"] == 16
    assert mapping["flat_image"]["regions"][0]["prg_bank"] == 0
    assert mapping["flat_image"]["regions"][1]["prg_bank"] == 15
    assert result["flat_image_size"] == 0x8000
    flat = (ghidra_dir / "extracted" / "synthetic_mapper71_prg_flat32k.bin").read_bytes()
    assert flat[:16384] == rom.prg_rom[:16384]
    assert flat[16384:] == rom.prg_rom[15 * 16384 :]


def test_run_headless_import_export_skips_without_ghidra(synthetic_code_rom, tmp_path):
    rom = parse_rom(synthetic_code_rom)
    binary = analyze_binary(rom)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    result = run_headless_import_export(rom, binary, run_dir, ghidra_install_dir=tmp_path / "missing_ghidra")
    assert result["status"] == "skipped"
    assert any("not found" in e.lower() for e in result["errors"])
    # Extracted binaries are still produced for reproducibility.
    assert (run_dir / "ghidra" / "extracted").is_dir()
