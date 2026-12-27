from __future__ import annotations

import pytest

from rom_inspector.address_model import (
    MODEL_SCHEMA,
    AddressModelError,
    AddressRecord,
    AddressTranslator,
    build_bank_map,
)
from rom_inspector.mapper_profile import build_mapper_profile
from rom_inspector.rom_parser import parse_header

from conftest import make_nes2_header


def _translator():
    header = parse_header(make_nes2_header(16, 0, mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    profile = build_mapper_profile(header, prg_size=16 * 16384, prg_file_offset=0x10)
    return profile, AddressTranslator(profile)


def test_mapper71_translation_examples():
    _profile, tr = _translator()
    rec = tr.cpu_to_record(11, 0xBBB6)
    assert (rec.physical_bank, rec.cpu_address, rec.bank_offset, rec.prg_offset, rec.file_offset, rec.window) == (
        11, 0xBBB6, 0x3BB6, 0x2FBB6, 0x2FBC6, "switchable"
    )
    assert rec.to_dict() == {
        "physical_bank": 11,
        "cpu_address": "0xBBB6",
        "bank_offset": "0x3BB6",
        "prg_offset": "0x2FBB6",
        "file_offset": "0x02FBC6",
        "window": "switchable",
    }
    fixed = tr.cpu_to_record(15, 0xEE73)
    assert (fixed.bank_offset, fixed.prg_offset, fixed.file_offset, fixed.window) == (0x2E73, 0x3EE73, 0x3EE83, "fixed")
    b8 = tr.cpu_to_record(8, 0x92B2)
    assert (b8.bank_offset, b8.prg_offset, b8.file_offset) == (0x12B2, 0x212B2, 0x212C2)
    b0 = tr.cpu_to_record(0, 0xBBB6)
    assert (b0.prg_offset, b0.file_offset) == (0x3BB6, 0x3BC6)


def test_vector_slots_and_targets():
    _profile, tr = _translator()
    slots = tr.vector_slots()
    assert slots["nmi"].cpu_address == 0xFFFA
    assert slots["reset"].cpu_address == 0xFFFC
    assert slots["irq_brk"].cpu_address == 0xFFFE
    assert (slots["nmi"].bank_offset, slots["nmi"].prg_offset, slots["nmi"].file_offset) == (0x3FFA, 0x3FFFA, 0x4000A)
    offsets = tr.vector_slot_file_offsets()
    assert offsets == {"nmi": 0x4000A, "reset": 0x4000C, "irq_brk": 0x4000E}
    target = tr.vector_target("reset", 0xEE20)
    assert (target.physical_bank, target.prg_offset, target.file_offset) == (15, 0x3EE20, 0x3EE30)
    with pytest.raises(AddressModelError):
        tr.vector_target("reset", 0x8123)  # outside fixed bank
    with pytest.raises(AddressModelError):
        tr.vector_target("bogus", 0xC000)


def test_round_trips_all_banks():
    _profile, tr = _translator()
    for bank in range(16):
        for offset in (0x0000, 0x0001, 0x1234, 0x3FFF):
            rec = tr.bank_offset_to_record(bank, offset)
            assert tr.prg_offset_to_record(rec.prg_offset) == rec
            assert tr.file_offset_to_record(rec.file_offset) == rec
            assert AddressRecord.from_dict(rec.to_dict()) == rec
            assert tr.cpu_to_record(rec.physical_bank, rec.cpu_address) == rec


def test_invalid_inputs_raise():
    _profile, tr = _translator()
    with pytest.raises(AddressModelError):
        tr.cpu_to_record(16, 0xC000)
    with pytest.raises(AddressModelError):
        tr.cpu_to_record(11, 0xC000)  # bank 11 is not mapped at fixed window
    with pytest.raises(AddressModelError):
        tr.cpu_to_record(15, 0xBFFF)
    with pytest.raises(AddressModelError):
        tr.bank_offset_to_record(0, 0x4000)
    with pytest.raises(AddressModelError):
        tr.prg_offset_to_record(16 * 16384)
    with pytest.raises(AddressModelError):
        tr.file_offset_to_record(0x0F)  # header is not PRG
    with pytest.raises(AddressModelError):
        tr.file_offset_to_record(0x40010)


def test_ghidra_address_conversion():
    _profile, tr = _translator()
    rec = tr.cpu_to_record(11, 0xBBB6)
    assert tr.ghidra_address(rec) == "bank11:bbb6"
    assert tr.record_from_ghidra("bank11", 0xBBB6) == rec
    fixed = tr.cpu_to_record(15, 0xEE73)
    assert tr.ghidra_address(fixed) == "ee73"
    assert tr.record_from_ghidra("RAM", 0xEE73) == fixed
    with pytest.raises(AddressModelError):
        tr.record_from_ghidra("bank15", 0x9000)
    with pytest.raises(AddressModelError):
        tr.record_from_ghidra("RAM", 0x8000)
    with pytest.raises(AddressModelError):
        tr.record_from_ghidra("OTHER", 0x1234)


def test_build_bank_map_document():
    profile, tr = _translator()
    doc = build_bank_map({"file_name": "x.nes"}, profile, tr)
    assert doc["schema"] == MODEL_SCHEMA
    assert len(doc["banks"]) == 16
    assert doc["banks"][0]["role"] == "switchable"
    assert doc["banks"][0]["overlay_space"] == "bank00"
    assert doc["banks"][15]["role"] == "fixed"
    assert doc["banks"][15]["cpu_window"] == ["0xC000", "0xFFFF"]
    assert [v["vector"] for v in doc["vector_slots"]] == ["nmi", "reset", "irq_brk"]
    assert doc["vector_slots"][0]["slot"]["cpu_address"] == "0xFFFA"
    assert doc["ghidra_overlay_names"][0] == "bank00"
    assert len(doc["ghidra_overlay_names"]) == 15
