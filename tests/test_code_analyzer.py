from __future__ import annotations

import json

from rom_inspector.binary_analyzer import analyze_binary
from rom_inspector.code_analyzer import analyze_code, hardware_register, recursive_descent
from rom_inspector.rom_parser import parse_rom, parse_rom_bytes

from conftest import build_mapper71_prg, make_nes2_rom


def test_hardware_register_lookup():
    assert hardware_register(0x2000)[0] == "PPUCTRL"
    assert hardware_register(0x2007)[0] == "PPUDATA"
    assert hardware_register(0x2009)[0] == "PPUMASK"  # mirror of $2001
    assert hardware_register(0x4014)[0] == "OAMDMA"
    assert hardware_register(0x4016)[0] == "JOY1"
    assert hardware_register(0x4017)[0] == "JOY2"
    assert hardware_register(0x1234) is None


def test_recursive_descent_simple_program():
    bank = bytearray(b"\xEA" * 16384)
    program = bytes([
        0xA9, 0x1E, 0x8D, 0x01, 0x20,   # LDA #$1E; STA $2001
        0x20, 0x10, 0xC0,               # JSR $C010
        0x4C, 0x08, 0xC0,               # JMP $C008 (self loop at $C008)
    ])
    bank[0 : len(program)] = program
    bank[0x10] = 0x60  # RTS
    result = recursive_descent(bytes(bank), 0xC000, [0xC000])
    addrs = sorted(result["instructions"])
    assert 0xC000 in addrs and 0xC002 in addrs and 0xC005 in addrs and 0xC008 in addrs and 0xC010 in addrs
    assert result["instructions"][0xC010].mnemonic == "RTS"
    assert 0xC010 in result["candidate_entries"]
    assert result["candidate_entries"][0xC010]["kind"] == "JSR target"
    # Code beyond the loop target is never reached.
    assert 0xC020 not in result["instructions"]


def test_recursive_descent_switchable_targets():
    bank = bytearray(b"\xEA" * 16384)
    # JSR $8123 then JMP $C003
    bank[0:6] = bytes([0x20, 0x23, 0x81, 0x4C, 0x03, 0xC0])
    result = recursive_descent(bytes(bank), 0xC000, [0xC000])
    assert 0x8123 in result["switchable_targets"]
    assert result["instructions"][0xC003].mnemonic == "JMP"


def test_recursive_descent_illegal_stop():
    bank = bytearray(b"\xEA" * 16384)
    bank[0:3] = bytes([0xEA, 0x02, 0xEA])  # NOP, JAM, ...
    result = recursive_descent(bytes(bank), 0xC000, [0xC000])
    assert 0xC000 in result["instructions"]
    assert 0xC001 in result["illegal_stops"]
    assert 0xC002 not in result["instructions"]


def test_analyze_code_on_synthetic_rom(synthetic_code_rom, tmp_path):
    rom = parse_rom(synthetic_code_rom)
    binary = analyze_binary(rom)
    out = tmp_path / "out"
    out.mkdir()
    code = analyze_code(rom, binary, out)
    summary = code["summary"]
    assert summary["fixed_bank_index"] == 15
    # LDA, STA, LDA, STA, LDA, JSR, JMP, RTS = 8 decoded instructions
    assert summary["decoded_instructions"] == 8
    assert summary["jsr_sites"] == 1
    assert summary["candidate_routines"] >= 2  # vector entry $C010 + JSR target $C040

    hw = code["hardware_references"]
    names = {(row["register"], row["access"]): row["count"] for row in hw["summary"]}
    assert names[("PPUMASK", "write")] == 1
    assert names[("OAMDMA", "write")] == 1
    assert names[("JOY1", "read")] == 1

    assert (out / "disassembly" / "fixed_bank_recursive.asm").is_file()
    listing = (out / "disassembly" / "fixed_bank_recursive.asm").read_text(encoding="utf-8")
    assert "STA $2001" in listing
    assert "JSR $C040" in listing
    assert "PPUMASK" in listing
    assert (out / "disassembly" / "code_analysis.json").is_file()
    json.loads((out / "disassembly" / "code_analysis.json").read_text(encoding="utf-8"))
    assert (out / "disassembly" / "hardware_register_references.md").is_file()
    assert (out / "disassembly" / "bank_switch_candidates.md").is_file()
    assert (out / "disassembly" / "per_bank_entry_preview.md").is_file()

    banks = code["banks"]
    assert len(banks) == 16
    assert banks[0]["first_byte_equals_index"] is True


def test_printable_strings_scan(tmp_path):
    prg = bytearray(16384)
    text = b"HELLO WORLD FROM A SYNTHETIC TEST ROM"
    prg[0x100 : 0x100 + len(text)] = text
    rom = parse_rom_bytes(make_nes2_rom(bytes(prg), b"", mapper=0, chr_ram_shift=7))
    binary = analyze_binary(rom)
    code = analyze_code(rom, binary)
    strings = code["printable_strings"]
    assert any("HELLO WORLD" in s["text"] for s in strings)
    match = next(s for s in strings if "HELLO WORLD" in s["text"])
    assert match["likely_text"] is True
    assert match["bank"] == 0


def test_bank_switch_candidate_scan():
    from rom_inspector.code_analyzer import _candidate_bank_switches

    prg = bytearray(16384 * 2)
    # bank 0: LDA #$05 ; STA $C00B  (bus-conflict style write into $C000-$FFFF)
    prg[0x10:0x16] = bytes([0xA9, 0x05, 0x8D, 0x0B, 0xC0, 0xEA])
    results = _candidate_bank_switches(bytes(prg), 16384, 2)
    assert results
    hits = results[0]["candidates"]
    assert any(h["value"] == 0x05 and h["register_address"] == "$C00B" and h["derived_prg_bank"] == 5 for h in hits)
