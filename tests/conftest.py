"""Shared synthetic-fixture helpers. No copyrighted ROMs are used in tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest


def make_ines_header(
    prg_units: int = 2,
    chr_units: int = 1,
    *,
    mapper: int = 0,
    vertical_mirroring: bool = False,
    battery: bool = False,
    trainer: bool = False,
    four_screen: bool = False,
) -> bytes:
    flags6 = ((mapper & 0x0F) << 4)
    if vertical_mirroring:
        flags6 |= 0x01
    if battery:
        flags6 |= 0x02
    if trainer:
        flags6 |= 0x04
    if four_screen:
        flags6 |= 0x08
    flags7 = mapper & 0xF0
    return bytes([0x4E, 0x45, 0x53, 0x1A, prg_units & 0xFF, chr_units & 0xFF, flags6, flags7] + [0] * 8)


def make_ines_rom(
    prg: bytes | None = None,
    chr_rom: bytes | None = None,
    *,
    mapper: int = 0,
    vertical_mirroring: bool = False,
    battery: bool = False,
    four_screen: bool = False,
    trainer: bytes | None = None,
    trailing: bytes = b"",
) -> bytes:
    prg = prg if prg is not None else bytes([0xEA]) * 16384
    chr_rom = chr_rom if chr_rom is not None else bytes(8192)
    assert len(prg) % 16384 == 0
    assert len(chr_rom) % 8192 == 0
    header = make_ines_header(
        len(prg) // 16384,
        len(chr_rom) // 8192,
        mapper=mapper,
        vertical_mirroring=vertical_mirroring,
        battery=battery,
        trainer=trainer is not None,
        four_screen=four_screen,
    )
    return header + (trainer or b"") + prg + chr_rom + trailing


def make_nes2_header(
    prg_units: int,
    chr_units: int,
    *,
    mapper: int = 0,
    submapper: int = 0,
    vertical_mirroring: bool = False,
    battery: bool = False,
    trainer: bool = False,
    console_type: int = 0,
    timing: int = 0,
    prg_ram_shift: int = 0,
    prg_nvram_shift: int = 0,
    chr_ram_shift: int = 0,
    chr_nvram_shift: int = 0,
    misc_roms: int = 0,
    expansion: int = 0,
) -> bytes:
    flags6 = ((mapper & 0x0F) << 4)
    if vertical_mirroring:
        flags6 |= 0x01
    if battery:
        flags6 |= 0x02
    if trainer:
        flags6 |= 0x04
    flags7 = (mapper & 0xF0) | 0x08 | (console_type & 0x03)
    flags8 = ((submapper & 0x0F) << 4) | ((mapper >> 8) & 0x0F)
    flags9 = (((chr_units >> 8) & 0x0F) << 4) | ((prg_units >> 8) & 0x0F)
    flags10 = ((prg_nvram_shift & 0x0F) << 4) | (prg_ram_shift & 0x0F)
    flags11 = ((chr_nvram_shift & 0x0F) << 4) | (chr_ram_shift & 0x0F)
    return bytes(
        [0x4E, 0x45, 0x53, 0x1A, prg_units & 0xFF, chr_units & 0xFF, flags6, flags7, flags8, flags9,
         flags10, flags11, timing & 0x03, 0, misc_roms & 0x03, expansion & 0xFF]
    )


def make_nes2_rom(
    prg: bytes,
    chr_rom: bytes = b"",
    *,
    mapper: int = 0,
    submapper: int = 0,
    vertical_mirroring: bool = False,
    battery: bool = False,
    trainer: bytes | None = None,
    timing: int = 0,
    prg_ram_shift: int = 0,
    chr_ram_shift: int = 7,
    expansion: int = 0,
) -> bytes:
    assert len(prg) % 16384 == 0
    assert len(chr_rom) % 8192 == 0
    header = make_nes2_header(
        len(prg) // 16384,
        len(chr_rom) // 8192,
        mapper=mapper,
        submapper=submapper,
        vertical_mirroring=vertical_mirroring,
        battery=battery,
        trainer=trainer is not None,
        timing=timing,
        prg_ram_shift=prg_ram_shift,
        chr_ram_shift=chr_ram_shift if not chr_rom else 0,
        expansion=expansion,
    )
    return header + (trainer or b"") + prg + chr_rom


def build_mapper71_prg() -> bytes:
    """16 x 16 KiB PRG banks with a tiny synthetic program in the fixed bank."""

    banks = []
    for index in range(16):
        bank = bytearray(b"\xEA" * 16384)
        bank[0] = index & 0xFF  # bank-ID byte signature
        banks.append(bank)
    fixed = banks[15]
    # $C000-$C00F: header/table area (ten zero bytes, then 00 01 02 03 04 05)
    fixed[0:0x10] = bytes([0x00] * 0x0A) + bytes(range(6))
    # $C010: LDA #$1E ; STA $2001 (PPUMASK write)
    # $C015: LDA #$00 ; STA $4014 (OAM DMA)
    # $C01A: LDA $4016   (controller read)
    # $C01D: JSR $C040
    # $C020: JMP $C010   (self loop)
    program = bytes(
        [
            0xA9, 0x1E, 0x8D, 0x01, 0x20,
            0xA9, 0x00, 0x8D, 0x14, 0x40,
            0xAD, 0x16, 0x40,
            0x20, 0x40, 0xC0,
            0x4C, 0x10, 0xC0,
        ]
    )
    fixed[0x10 : 0x10 + len(program)] = program
    fixed[0x40] = 0x60  # RTS (JSR target $C040)
    # Vectors: NMI, RESET and IRQ all enter at $C010
    fixed[0x3FFA:0x4000] = bytes([0x10, 0xC0, 0x10, 0xC0, 0x10, 0xC0])
    return b"".join(bytes(b) for b in banks)


@pytest.fixture
def synthetic_code_rom(tmp_path: Path) -> Path:
    rom = make_nes2_rom(
        build_mapper71_prg(),
        b"",
        mapper=71,
        vertical_mirroring=True,
        timing=2,
        chr_ram_shift=7,
        expansion=1,
    )
    path = tmp_path / "synthetic_mapper71.nes"
    path.write_bytes(rom)
    return path


@pytest.fixture
def nrom_ines_rom(tmp_path: Path) -> Path:
    prg = bytearray(16384)
    prg[0] = 0x78  # SEI
    prg[1] = 0x4C
    prg[2] = 0x00
    prg[3] = 0xC0
    prg[0x3FFA:0x4000] = bytes([0x00, 0xC0, 0x00, 0xC0, 0x00, 0xC0])
    chr_rom = bytes(range(256)) * 32  # 8192 bytes, 512 distinct-ish tiles
    path = tmp_path / "synthetic_nrom.nes"
    path.write_bytes(make_ines_rom(bytes(prg), chr_rom, mapper=0))
    return path
