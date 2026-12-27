from __future__ import annotations

import hashlib

import pytest

from rom_inspector.rom_parser import (
    InvalidRomError,
    RomHeader,
    TruncatedRomError,
    parse_header,
    parse_rom,
    parse_rom_bytes,
    sha256_hex,
)

from conftest import make_ines_header, make_ines_rom, make_nes2_header, make_nes2_rom


def test_valid_ines_header_fields():
    header = parse_header(make_ines_header(prg_units=2, chr_units=1, mapper=3, vertical_mirroring=True, battery=True, trainer=True))
    assert header.header_format == "iNES"
    assert header.prg_units == 2
    assert header.chr_units == 1
    assert header.prg_size == 32768
    assert header.chr_size == 8192
    assert header.mapper == 3
    assert header.submapper is None
    assert header.mirroring == "vertical"
    assert header.battery is True
    assert header.trainer is True
    assert header.four_screen is False
    assert header.console_type == 0
    assert header.timing is None
    assert header.warnings == []


def test_ines_mapper_extraction_high_nibble():
    header = parse_header(make_ines_header(mapper=0x45))  # low=5, high=4 -> 0x45
    assert header.mapper == 0x45


def test_ines_horizontal_mirroring_and_four_screen():
    assert parse_header(make_ines_header(vertical_mirroring=False)).mirroring == "horizontal"
    assert parse_header(make_ines_header(four_screen=True)).mirroring == "four-screen"


def test_ines_console_type_bits():
    header_bytes = bytearray(make_ines_header())
    header_bytes[7] |= 0x01  # Vs. System
    assert parse_header(bytes(header_bytes)).console_type == 1
    assert parse_header(bytes(header_bytes)).console_type_name == "Vs. System"


def test_nes2_header_identification_and_fields():
    header_bytes = make_nes2_header(
        prg_units=16,
        chr_units=0,
        mapper=71,
        submapper=2,
        vertical_mirroring=True,
        timing=2,
        prg_ram_shift=0,
        chr_ram_shift=7,
        expansion=1,
    )
    header = parse_header(header_bytes)
    assert header.header_format == "NES 2.0"
    assert header.mapper == 71
    assert header.submapper == 2
    assert header.prg_size == 16 * 16384
    assert header.chr_size == 0
    assert header.chr_ram_size == 8192
    assert header.prg_ram_size == 0
    assert header.timing == 2
    assert header.timing_name == "Multiple timing regions"
    assert header.default_expansion_device == 1
    assert header.mirroring == "vertical"


def test_nes2_mapper_above_255_and_msb_sizes():
    # prg_units = 257 -> byte 4 = 0x01, byte 9 low nibble = 0x01
    header_bytes = make_nes2_header(prg_units=257, chr_units=0, mapper=0x123, submapper=1)
    header = parse_header(header_bytes)
    assert header.mapper == 0x123
    assert header.submapper == 1
    assert header.prg_units == 257
    assert header.prg_size == 257 * 16384


def test_invalid_magic_raises():
    with pytest.raises(InvalidRomError):
        parse_header(b"NOTNES" + bytes(10))
    with pytest.raises(InvalidRomError):
        parse_rom_bytes(b"this is not a rom file")


def test_too_small_file_raises():
    with pytest.raises(InvalidRomError):
        parse_rom_bytes(b"NES\x1a" + bytes(4))


def test_truncated_prg_rom_raises():
    data = make_ines_rom(prg=bytes(32768), chr_rom=bytes(8192))
    with pytest.raises(TruncatedRomError) as excinfo:
        parse_rom_bytes(data[:-100])
    assert "truncated" in str(excinfo.value).lower()


def test_truncated_chr_rom_raises():
    data = make_ines_rom(prg=bytes(16384), chr_rom=bytes(8192))
    with pytest.raises(TruncatedRomError):
        parse_rom_bytes(data[: 16 + 16384 + 100])


def test_truncated_trainer_raises():
    data = b"NES\x1a" + bytes([1, 0, 0x04, 0]) + bytes(8) + bytes(100)
    with pytest.raises(TruncatedRomError):
        parse_rom_bytes(data)


def test_rom_extraction_offsets_and_checksums(tmp_path):
    prg = bytes([0xAB]) * 16384
    chr_rom = bytes([0xCD]) * 8192
    data = make_ines_rom(prg, chr_rom, mapper=0)
    rom = parse_rom_bytes(data)
    assert rom.prg_rom == prg
    assert rom.chr_rom == chr_rom
    assert rom.prg_file_offset == 16
    assert rom.chr_file_offset == 16 + 16384
    assert len(rom.prg_rom) == 16384
    assert len(rom.chr_rom) == 8192
    assert rom.file_sha256 == hashlib.sha256(data).hexdigest()
    assert rom.prg_sha256 == hashlib.sha256(prg).hexdigest()
    assert rom.chr_sha256 == hashlib.sha256(chr_rom).hexdigest()


def test_trainer_extraction():
    trainer = bytes([0x55]) * 512
    prg = bytes([0xEA]) * 16384
    data = make_ines_rom(prg, bytes(8192), trainer=trainer)
    rom = parse_rom_bytes(data)
    assert rom.trainer == trainer
    assert rom.trainer_file_offset == 16
    assert rom.prg_file_offset == 16 + 512
    assert rom.prg_rom == prg


def test_trailing_data_is_reported_not_fatal():
    data = make_ines_rom(bytes(16384), bytes(8192), trailing=b"EXTRA!")
    rom = parse_rom_bytes(data)
    assert rom.trailing_data == b"EXTRA!"
    assert rom.trailing_file_offset == 16 + 16384 + 8192
    assert any("trailing" in w.lower() for w in rom.header.warnings)


def test_dirty_ines_header_warning():
    data = bytearray(make_ines_rom())
    data[7:16] = b"DiskDude!"
    header = parse_header(bytes(data))
    assert header.header_format == "iNES"
    assert any("dirty" in w.lower() or "ascii" in w.lower() for w in header.warnings)


def test_nes2_timing_warning():
    header = parse_header(make_nes2_header(16, 0, mapper=71, timing=2, chr_ram_shift=7))
    assert any("timing" in w.lower() for w in header.warnings)


def test_chr_ram_inferred_size_for_ines():
    header = parse_header(make_ines_header(prg_units=2, chr_units=0, mapper=2))
    assert header.chr_size == 0
    rom = parse_rom_bytes(bytes(header.raw_bytes) + bytes(32768))
    assert rom.inferred["chr_memory_kind"] == "CHR-RAM"
    assert rom.inferred["chr_ram_size"] == 8192


def test_mapper_spec_inferred_for_71():
    data = make_nes2_rom(bytes(16 * 16384), b"", mapper=71, vertical_mirroring=True, chr_ram_shift=7)
    rom = parse_rom_bytes(data)
    assert rom.mapper_spec.number == 71
    assert "Codemasters" in rom.mapper_spec.name
    assert rom.mapper_spec.uses_chr_ram is True
    assert rom.inferred["mapper_name"] == rom.mapper_spec.name
    assert rom.header.chr_ram_size == 8192


def test_unknown_mapper_is_reported():
    header = parse_header(make_nes2_header(1, 0, mapper=999, chr_ram_shift=7))
    assert header.mapper == 999
    rom = parse_rom_bytes(bytes(header.raw_bytes) + bytes(16384))
    assert "Unlisted" in rom.mapper_spec.name


def test_parse_rom_reads_file(tmp_path):
    path = tmp_path / "game.nes"
    path.write_bytes(make_ines_rom())
    rom = parse_rom(path)
    assert rom.file_name == "game.nes"
    assert rom.file_size == path.stat().st_size


def test_parse_rom_missing_file(tmp_path):
    with pytest.raises(InvalidRomError):
        parse_rom(tmp_path / "missing.nes")


def test_header_roundtrip_to_dict_is_serialisable():
    header = parse_header(make_nes2_header(16, 0, mapper=71))
    assert isinstance(header, RomHeader)
    doc = header.to_dict()
    assert doc["mapper"] == 71
    assert doc["header_format"] == "NES 2.0"
