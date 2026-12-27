from __future__ import annotations

from rom_inspector.address_model import AddressTranslator
from rom_inspector.bank_resolver import (
    STATUS_AMBIGUOUS,
    STATUS_CONFIRMED,
    STATUS_INFERRED,
    STATUS_UNRESOLVED,
    resolve_cross_bank_calls,
)
from rom_inspector.binary_analyzer import analyze_binary
from rom_inspector.code_analyzer import analyze_code
from rom_inspector.mapper_profile import build_mapper_profile
from rom_inspector.rom_parser import parse_rom_bytes

from conftest import make_nes2_rom


def _build_rom(fixed: bytes) -> bytes:
    prg = bytearray(16 * 16384)
    for bank in range(15):
        prg[bank * 16384] = bank
    fixed_bank = bytearray(b"\xEA" * 16384)
    fixed_bank[0 : len(fixed)] = fixed
    fixed_bank[0x3FFA:0x4000] = bytes([0x00, 0xC0, 0x00, 0xC0, 0x00, 0xC0])  # NMI, RESET, IRQ -> $C000
    prg[15 * 16384 : 16 * 16384] = fixed_bank
    return make_nes2_rom(bytes(prg), b"", mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7)


def _resolve(fixed: bytes):
    rom = parse_rom_bytes(_build_rom(fixed))
    binary = analyze_binary(rom)
    code = analyze_code(rom, binary)
    profile = build_mapper_profile(rom.header, prg_size=len(rom.prg_rom), prg_file_offset=rom.prg_file_offset)
    tr = AddressTranslator(profile)
    return resolve_cross_bank_calls(rom, binary, code, profile, tr)


def _site_by_caller(resolution, cpu: int):
    key = f"0x{cpu:04X}"
    for site in resolution["sites"]:
        if site["instruction"]["cpu_address"] == key:
            return site
    return None


def test_direct_bank_switching_indexed_and_cic_regions():
    code = bytearray(
        [
            0xA9, 0x0B, 0x8D, 0x15, 0xC0, 0x20, 0xB6, 0xBB,   # C000 LDA #$0B; STA $C015; JSR $BBB6
            0xA9, 0x0C, 0x8D, 0x16, 0xC0, 0x20, 0x00, 0xB5,   # C008 LDA #$0C; STA $C016; JSR $B500
            0xA9, 0x0A, 0xA2, 0x05, 0x9D, 0x0A, 0xC0, 0x20, 0x23, 0x81,  # LDA #$0A; LDX #$05; STA $C00A,X; JSR $8123
            0x20, 0x30, 0xC0,                                   # C01A JSR $C030 (fixed bank)
            0xA9, 0x04, 0x8D, 0xF0, 0xFF, 0x20, 0x30, 0x90,   # LDA #$04; STA $FFF0; JSR $9030
            0x4C, 0x25, 0xC0,                                   # JMP $C025
        ]
    )
    while len(code) < 0x30:
        code.append(0xEA)
    code.append(0x60)  # C030 RTS
    res = _resolve(bytes(code))
    sites = res["sites"]
    assert len(sites) == 4  # fixed-bank JSR $C030 is not a cross-bank site
    s11 = _site_by_caller(res, 0xC005)
    assert s11["status"] == STATUS_CONFIRMED and s11["selected_bank"] == 11
    assert s11["target"]["cpu_address"] == "0xBBB6"
    assert s11["target"]["prg_offset"] == "0x2FBB6" and s11["target"]["file_offset"] == "0x02FBC6"
    assert s11["evidence"][0]["source"] == "static_immediate"
    assert s11["evidence"][0]["write_address"] == "0xC015"
    s12 = _site_by_caller(res, 0xC00D)
    assert s12["status"] == STATUS_CONFIRMED and s12["selected_bank"] == 12
    assert s12["target"]["cpu_address"] == "0xB500"
    # Indexed store: STA $C00A,X with A=0x0A selects bank 10 from value A, not index X
    s10 = _site_by_caller(res, 0xC017)
    assert s10["status"] == STATUS_CONFIRMED and s10["selected_bank"] == 10
    assert s10["target"]["cpu_address"] == "0x8123"
    ev = s10["evidence"][0]
    assert ev["write_address"] == "0xC00F" and ev["stored_value"] == 0x0A
    assert "indexed by X=$05" in ev["notes"]
    # CIC region write $FFF0 <- 4: bank selected, flagged cic_region
    s4 = _site_by_caller(res, 0xC022)
    assert s4["status"] == STATUS_CONFIRMED and s4["selected_bank"] == 4
    assert s4["target"]["cpu_address"] == "0x9030"
    assert "cic_region" in s4["evidence"][0]["flags"]
    assert s4["evidence"][0]["region"] == "E000-FFFF"


def test_ambiguous_branch_merge_preserved():
    code = bytes(
        [
            0xAD, 0x10, 0x00,        # LDA $0010 (unknown)
            0xF0, 0x08,              # BEQ $C00D
            0xA9, 0x03, 0x8D, 0x15, 0xC0, 0x4C, 0x15, 0xC0,   # bank 3 -> JMP $C015
            0xA9, 0x07, 0x8D, 0x15, 0xC0, 0x4C, 0x15, 0xC0,   # C00D bank 7 -> JMP $C015
            0x20, 0x00, 0x90,        # C015 JSR $9000
            0x4C, 0x18, 0xC0,        # JMP $C018
        ]
    )
    res = _resolve(code)
    site = _site_by_caller(res, 0xC015)
    assert site is not None
    assert site["status"] == STATUS_AMBIGUOUS
    assert site["selected_bank"] is None and site["target"] is None
    assert sorted(c["bank"] for c in site["candidates"]) == [3, 7]
    assert all(c["status"] == STATUS_AMBIGUOUS for c in site["candidates"])
    assert res["summary"]["by_status"][STATUS_AMBIGUOUS] == 1


def test_unresolved_indirect_jump_and_unknown_bank_write():
    res = _resolve(bytes([0x6C, 0xC3, 0x00]))  # JMP ($00C3)
    site = _site_by_caller(res, 0xC000)
    assert site is not None
    assert site["call_kind"] == "JMP_INDIRECT"
    assert site["status"] == STATUS_UNRESOLVED
    assert site["target_cpu_address"] is None and site["target"] is None and site["selected_bank"] is None
    assert "zero page" in site["notes"]

    code = bytes([0xA5, 0x10, 0x8D, 0x15, 0xC0, 0x20, 0x00, 0x90, 0x4C, 0x08, 0xC0])
    res2 = _resolve(code)
    site2 = _site_by_caller(res2, 0xC005)
    assert site2 is not None
    assert site2["status"] == STATUS_UNRESOLVED
    assert site2["selected_bank"] is None and site2["target"] is None
    assert site2["evidence"][0]["source"] == "unknown_write"


def test_reset_state_assumption_is_inferred():
    res = _resolve(bytes([0x20, 0x00, 0x90, 0x4C, 0x03, 0xC0]))  # JSR $9000 at reset entry
    site = _site_by_caller(res, 0xC000)
    assert site is not None
    assert site["status"] == STATUS_INFERRED
    assert site["selected_bank"] == 0
    assert site["target"]["cpu_address"] == "0x9000"
    assert any("reset" in a.lower() for a in site["assumptions"])


def test_table_loaded_bank_value_is_inferred():
    code = bytearray(
        [
            0xA2, 0x02,              # LDX #$02
            0xBD, 0x00, 0xC1,        # LDA $C100,X -> $C102 = $0B
            0x8D, 0x15, 0xC0,        # STA $C015
            0x20, 0x00, 0x90,        # JSR $9000
            0x4C, 0x0B, 0xC0,        # JMP $C00B
        ]
    )
    while len(code) < 0x100:
        code.append(0xEA)
    code[0x100:0x103] = bytes([0x01, 0x02, 0x0B])
    res = _resolve(bytes(code))
    site = _site_by_caller(res, 0xC008)
    assert site is not None
    assert site["status"] == STATUS_INFERRED
    assert site["selected_bank"] == 11
    assert site["evidence"][0]["source"] == "static_table"
    assert any("static_table" in a for a in site["assumptions"])


def test_outer_window_write_does_not_change_bank():
    code = bytes(
        [
            0xA9, 0x0B, 0x8D, 0x15, 0xC0,   # bank 11
            0xA9, 0x03, 0x8D, 0x00, 0x80,   # write $8000 (outer/mirror window) -> not bank-changing
            0x20, 0x00, 0x90,               # JSR $9000
            0x4C, 0x0E, 0xC0,
        ]
    )
    res = _resolve(code)
    site = _site_by_caller(res, 0xC00A)
    assert site is not None
    assert site["status"] == STATUS_CONFIRMED
    assert site["selected_bank"] == 11


def test_resolution_json_schema_fields():
    code = bytes([0xA9, 0x0B, 0x8D, 0x15, 0xC0, 0x20, 0xB6, 0xBB, 0x4C, 0x08, 0xC0])
    res = _resolve(code)
    assert res["schema"] == "rom-inspector-cross-bank-resolution/1"
    site = _site_by_caller(res, 0xC005)
    for rec in (site["caller"], site["target"]):
        assert set(rec) >= {"physical_bank", "cpu_address", "bank_offset", "prg_offset", "file_offset", "window"}
    assert site["status"] in {"CONFIRMED", "INFERRED", "AMBIGUOUS", "UNRESOLVED"}
    assert site["evidence_sources"] and isinstance(site["assumptions"], list)
