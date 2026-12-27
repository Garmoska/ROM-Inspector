from __future__ import annotations

import pytest

from rom_inspector.binary_analyzer import (
    analyze_binary,
    build_flat_prg_image,
    entropy,
    extract_vectors,
)
from rom_inspector.rom_parser import parse_rom, parse_rom_bytes

from conftest import build_mapper71_prg, make_ines_rom, make_nes2_rom


def test_entropy_bounds():
    assert entropy(b"") == 0.0
    assert entropy(bytes(1000)) == 0.0
    assert entropy(bytes(range(256))) == 8.0


def test_extract_vectors():
    prg = bytes(16384)
    prg = prg[:-6] + bytes([0x34, 0x12, 0x78, 0x56, 0xBC, 0x9A])
    vectors = extract_vectors(prg)
    assert vectors["available"] is True
    assert vectors["nmi"]["address"] == 0x1234
    assert vectors["reset"]["address"] == 0x5678
    assert vectors["irq_brk"]["address"] == 0x9ABC


def test_extract_vectors_too_small():
    vectors = extract_vectors(b"\x00\x01")
    assert vectors["available"] is False


def test_binary_sections_and_checksums(synthetic_code_rom):
    rom = parse_rom(synthetic_code_rom)
    analysis = analyze_binary(rom)
    names = [s["name"] for s in analysis["sections"]]
    assert names == ["Header", "PRG-ROM", "CHR-ROM"]
    prg_section = next(s for s in analysis["sections"] if s["name"] == "PRG-ROM")
    assert prg_section["file_offset"] == 16
    assert prg_section["size"] == 16 * 16384
    assert prg_section["sha256"] == rom.prg_sha256
    chr_section = next(s for s in analysis["sections"] if s["name"] == "CHR-ROM")
    assert chr_section["size"] == 0
    assert chr_section["sha256"] is None


def test_mapper71_bank_plan(synthetic_code_rom):
    rom = parse_rom(synthetic_code_rom)
    analysis = analyze_binary(rom)
    plan = analysis["bank_plan"]
    assert plan["bank_size"] == 16384
    assert plan["bank_count"] == 16
    assert plan["switchable_banks"] == list(range(15))
    assert plan["fixed_banks"] == [15]
    banks = analysis["banks"]
    assert len(banks) == 16
    assert banks[0]["role"] == "switchable"
    assert banks[15]["role"] == "fixed"
    assert banks[15]["file_offset"] == 16 + 15 * 16384
    assert banks[15]["cpu_windows"][0]["cpu_start"] == 0xC000
    assert banks[15]["cpu_windows"][0]["cpu_end"] == 0xFFFF
    assert banks[0]["cpu_windows"][0]["cpu_start"] == 0x8000
    # bank-ID signature: synthetic banks 0..14 start with their index
    assert banks[0]["first_byte_equals_index"] is True
    assert banks[7]["first_byte_equals_index"] is True


def test_vectors_and_peek_in_synthetic_rom(synthetic_code_rom):
    rom = parse_rom(synthetic_code_rom)
    analysis = analyze_binary(rom)
    vectors = analysis["vectors"]
    assert vectors["nmi"]["address"] == 0xC010
    assert vectors["reset"]["address"] == 0xC010
    assert vectors["irq_brk"]["address"] == 0xC010
    assert vectors["reset"]["prg_offset_in_fixed_bank"] == 15 * 16384 + 0x10
    assert vectors["reset"]["file_offset_in_fixed_bank"] == 16 + 15 * 16384 + 0x10
    assert "LDA #$1E" in analysis["vector_entry_disassembly"]["reset"][0]


def test_flat_image_layout(synthetic_code_rom):
    rom = parse_rom(synthetic_code_rom)
    image, mapping = build_flat_prg_image(rom, switchable_bank=0)
    assert len(image) == 0x8000  # 32 KiB: $8000-$FFFF
    assert image[:16384] == rom.prg_rom[:16384]
    assert image[16384:] == rom.prg_rom[15 * 16384 : 16 * 16384]
    assert mapping["base_address"] == "0x8000"
    assert mapping["regions"][0]["prg_bank"] == 0
    assert mapping["regions"][1]["prg_bank"] == 15
    assert mapping["regions"][1]["file_offset"] == f"0x{16 + 15 * 16384:06X}"
    assert len(mapping["other_banks"]) == 14


def test_flat_image_invalid_bank(synthetic_code_rom):
    rom = parse_rom(synthetic_code_rom)
    with pytest.raises(ValueError):
        build_flat_prg_image(rom, switchable_bank=15)


def test_trailing_data_anomaly():
    data = make_ines_rom(bytes(16384), bytes(8192), trailing=b"\x01\x02\x03")
    rom = parse_rom_bytes(data)
    analysis = analyze_binary(rom)
    assert any("Trailing data" in a for a in analysis["anomalies"])
    trailing = next(s for s in analysis["sections"] if s["kind"] == "trailing")
    assert trailing["size"] == 3


def test_vector_outside_range_flagged():
    prg = bytearray(16384)
    prg[-6:] = bytes([0x00, 0x10, 0x00, 0x00, 0x34, 0x12])  # NMI, RESET, IRQ invalid
    rom = parse_rom_bytes(make_ines_rom(bytes(prg), bytes(8192)))
    rom.prg_file_offset = 16
    analysis = analyze_binary(rom)
    assert any("outside the PRG address range" in note for note in analysis["vector_notes"])


def test_nrom_flat_banks():
    prg = bytes(32768)
    rom = parse_rom_bytes(make_ines_rom(prg, bytes(8192), mapper=0))
    analysis = analyze_binary(rom)
    plan = analysis["bank_plan"]
    assert plan["bank_count"] == 2
    assert plan["switchable_banks"] == []
    assert analysis["banks"][0]["cpu_windows"][0]["cpu_start"] == 0x8000
    assert analysis["banks"][1]["cpu_windows"][0]["cpu_start"] == 0xC000


def test_nes2_dizzy_like_header_analysis():
    data = make_nes2_rom(build_mapper71_prg(), b"", mapper=71, vertical_mirroring=True, timing=2, chr_ram_shift=7, expansion=1)
    rom = parse_rom_bytes(data)
    analysis = analyze_binary(rom)
    assert rom.header.header_format == "NES 2.0"
    assert any("CHR-ROM is absent" in o for o in analysis["observations"])
    assert any("0 bytes of cartridge PRG-RAM" in o for o in analysis["observations"])
