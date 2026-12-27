from __future__ import annotations

import pytest

from rom_inspector.mapper_profile import UnsupportedMapperProfileError, build_mapper_profile
from rom_inspector.rom_parser import parse_header

from conftest import make_ines_header, make_nes2_header


def test_mapper71_submapper0_profile():
    header = parse_header(make_nes2_header(16, 0, mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    profile = build_mapper_profile(header, prg_size=256 * 1024, prg_file_offset=0x10)
    assert profile.mapper_number == 71
    assert profile.submapper == 0
    assert profile.prg_bank_size == 16384
    assert profile.prg_bank_count == 16
    assert profile.fixed_bank == 15
    assert profile.switchable_window == (0x8000, 0xBFFF)
    assert profile.fixed_window == (0xC000, 0xFFFF)
    assert profile.bank_register_range == (0xC000, 0xFFFF)
    assert profile.bank_value_mask == 0x0F
    assert profile.bus_conflict_model == "none"
    assert profile.mirroring_mode == "hardwired_header"
    assert profile.mirroring_register_range is None
    assert profile.outer_bank_register_range is None
    assert profile.cic_region == (0xE000, 0xFFFF)
    assert profile.initial_bank == 0
    assert "reset_assumption" in profile.initial_bank_source
    # Provenance classes stay separated
    assert profile.measured_facts["mapper"] == 71
    assert profile.measured_facts["mirroring_header"] == "vertical"
    assert any("no bus conflicts" in s.lower() for s in profile.external_documentation)
    assert any("CIC" in s for s in profile.external_documentation)
    assert profile.hypotheses
    assert profile.sources
    doc = profile.to_dict()
    assert doc["bank_value_mask"] == 15
    assert doc["mapper_number"] == 71


def test_ines_mapper71_without_submapper_accepted_as_zero():
    header = parse_header(make_ines_header(prg_units=16, chr_units=0, mapper=71, vertical_mirroring=True))
    assert header.submapper is None
    profile = build_mapper_profile(header, prg_size=256 * 1024, prg_file_offset=0x10)
    assert profile.submapper == 0


def test_unsupported_mapper_and_submapper_raise():
    header = parse_header(make_ines_header(prg_units=2, chr_units=1, mapper=0))
    with pytest.raises(UnsupportedMapperProfileError):
        build_mapper_profile(header)
    header_fh = parse_header(make_nes2_header(16, 0, mapper=71, submapper=1, chr_ram_shift=7))
    with pytest.raises(UnsupportedMapperProfileError):
        build_mapper_profile(header_fh, prg_size=256 * 1024)


def test_prg_size_validation():
    header = parse_header(make_nes2_header(16, 0, mapper=71, submapper=0, chr_ram_shift=7))
    with pytest.raises(UnsupportedMapperProfileError):
        build_mapper_profile(header, prg_size=1000)
    with pytest.raises(UnsupportedMapperProfileError):
        build_mapper_profile(header, prg_size=17 * 16384)
    # 128 KiB (8 banks) is valid for mapper 71
    p8 = build_mapper_profile(header, prg_size=8 * 16384, prg_file_offset=0x10)
    assert p8.prg_bank_count == 8
    assert p8.fixed_bank == 7
