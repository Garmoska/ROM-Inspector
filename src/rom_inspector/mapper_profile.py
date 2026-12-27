"""Mapper hardware profiles for bank-aware analysis (Phase 2).

Only mapper 71, submapper 0 is implemented in this phase.  Mapper facts are
split into measured facts, external documentation and hypotheses so that
callers can keep provenance visible.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .rom_parser import PRG_UNIT, RomHeader


class UnsupportedMapperProfileError(ValueError):
    """Raised when no mapper profile is implemented for the ROM's header."""


@dataclass(frozen=True)
class MonitoredRegion:
    start: int
    end: int
    name: str
    affects_prg_bank: bool
    affects_mirroring: bool
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["start"] = f"0x{self.start:04X}"
        data["end"] = f"0x{self.end:04X}"
        return data


@dataclass(frozen=True)
class MapperProfile:
    """Immutable hardware-profile description used by all bank-aware modules."""

    mapper_number: int
    submapper: int
    name: str
    prg_bank_size: int
    prg_bank_count: int
    fixed_bank: int
    switchable_window: tuple[int, int]
    fixed_window: tuple[int, int]
    bank_register_range: tuple[int, int]
    bank_value_mask: int
    bus_conflict_model: str
    mirroring_mode: str
    mirroring_register_range: tuple[int, int] | None
    outer_bank_register_range: tuple[int, int] | None
    cic_region: tuple[int, int] | None
    prg_file_offset: int
    initial_bank: int
    initial_bank_source: str
    monitored_regions: tuple[MonitoredRegion, ...]
    measured_facts: dict[str, Any] = field(default_factory=dict)
    external_documentation: tuple[str, ...] = field(default_factory=tuple)
    hypotheses: tuple[str, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = field(default_factory=tuple)
    sources: tuple[str, ...] = field(default_factory=tuple)

    @property
    def switchable_bank_count(self) -> int:
        return max(self.prg_bank_count - 1, 0)

    @property
    def switchable_banks(self) -> tuple[int, ...]:
        return tuple(range(self.switchable_bank_count))

    def bank_window(self, bank: int) -> tuple[int, int, str]:
        """Return ``(cpu_start, cpu_end, window_kind)`` for *bank*."""

        if bank == self.fixed_bank:
            return (self.fixed_window[0], self.fixed_window[1], "fixed")
        if 0 <= bank < self.switchable_bank_count:
            return (self.switchable_window[0], self.switchable_window[1], "switchable")
        raise ValueError(f"bank {bank} is outside 0..{self.prg_bank_count - 1}")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["switchable_window"] = [f"0x{self.switchable_window[0]:04X}", f"0x{self.switchable_window[1]:04X}"]
        data["fixed_window"] = [f"0x{self.fixed_window[0]:04X}", f"0x{self.fixed_window[1]:04X}"]
        data["bank_register_range"] = [
            f"0x{self.bank_register_range[0]:04X}",
            f"0x{self.bank_register_range[1]:04X}",
        ]
        data["mirroring_register_range"] = (
            [f"0x{self.mirroring_register_range[0]:04X}", f"0x{self.mirroring_register_range[1]:04X}"]
            if self.mirroring_register_range
            else None
        )
        data["outer_bank_register_range"] = (
            [f"0x{self.outer_bank_register_range[0]:04X}", f"0x{self.outer_bank_register_range[1]:04X}"]
            if self.outer_bank_register_range
            else None
        )
        data["cic_region"] = (
            [f"0x{self.cic_region[0]:04X}", f"0x{self.cic_region[1]:04X}"] if self.cic_region else None
        )
        data["monitored_regions"] = [region.to_dict() for region in self.monitored_regions]
        return data


def build_mapper_profile(
    header: RomHeader,
    *,
    prg_size: int | None = None,
    prg_file_offset: int | None = None,
) -> MapperProfile:
    """Build the mapper profile for this ROM header.

    Phase 2 intentionally implements only mapper 71 / submapper 0 (Camerica /
    Codemasters BF9093-style inner 4-bit bank select, as used by the Aladdin
    ALGNV11 single-game cartridges).  Anything else raises explicitly rather
    than being silently generalised.
    """

    if header.mapper != 71 or header.submapper not in (0, None):
        raise UnsupportedMapperProfileError(
            "Phase 2 bank-aware analysis implements only mapper 71, submapper 0; "
            f"got mapper {header.mapper}, submapper {header.submapper}."
        )

    size = int(prg_size if prg_size is not None else header.prg_size)
    if size <= 0 or size % PRG_UNIT != 0:
        raise UnsupportedMapperProfileError(
            f"Mapper 71 profile requires PRG size divisible by {PRG_UNIT} bytes; got {size}."
        )
    bank_count = size // PRG_UNIT
    if bank_count < 2 or bank_count > 16:
        raise UnsupportedMapperProfileError(
            f"Mapper 71 profile supports 2..16 PRG banks (32..256 KiB); got {bank_count}."
        )
    effective_prg_offset = 0x10 + (512 if header.trainer else 0) if prg_file_offset is None else int(prg_file_offset)

    monitored = (
        MonitoredRegion(0x8000, 0xBFFF, "outer_bank_window", affects_prg_bank=False, affects_mirroring=False,
                        notes="Mapper-232/Quattro outer register or Fire Hawk mirroring register region; "
                              "not used by the ALGNV11 single-game profile (logged only)."),
        MonitoredRegion(0x9000, 0x9FFF, "firehawk_mirror_window", affects_prg_bank=False, affects_mirroring=False,
                        notes="Fire Hawk (submapper 1) single-screen mirroring register; inactive for submapper 0 (logged only)."),
        MonitoredRegion(0xC000, 0xDFFF, "bank_select_window", affects_prg_bank=True, affects_mirroring=False,
                        notes="Bank-select register low nibble selects the 16 KiB bank at $8000-$BFFF."),
        MonitoredRegion(0xE000, 0xFFFF, "bank_select_cic_window", affects_prg_bank=True, affects_mirroring=False,
                        notes="Same bank-select register alias plus CIC stun latch controlled by address line A0."),
    )

    measured = {
        "header_format": header.header_format,
        "mapper": header.mapper,
        "submapper": header.submapper if header.submapper is not None else 0,
        "mirroring_header": header.mirroring,
        "prg_size": size,
        "prg_bank_count": bank_count,
        "chr_rom_size": header.chr_size,
        "chr_ram_size": header.chr_ram_size,
    }

    external = (
        "NESdev Wiki INES Mapper 071: PRG 16 KiB switchable bank at $8000-$BFFF, last bank fixed at $C000-$FFFF, "
        "8 KiB CHR-RAM, no PRG-RAM, no bus conflicts; bank register at $C000-$FFFF with low bank bits.",
        "NESdev Wiki NES 2.0 submappers: mapper 071 submapper 0 = hardwired horizontal/vertical mirroring; "
        "submapper 1 = Fire Hawk mapper-controlled single-screen mirroring via $8000-$9FFF register bit 4.",
        "NESdev Wiki INES Mapper 071: $E000-$FFFF carries CIC stun control (address line A0 controls latch).",
        "NESdev Wiki INES Mapper 071 / Mapper 232 and MAME Camerica source: outer bank register at $8000-$BFFF "
        "belongs to Quattro/mapper 232 and the Aladdin CCU; single-game Aladdin mini-carts (ALGNV11) wire the "
        "4-bit inner register at $C000-$FFFF.",
        "NESdev Wiki INES Mapper 071: hardware power-on bank state not specified; MAME resets prg16_89ab(0) (bank 0).",
        "FCEU-lineage mapper 71 source: writes at $C000-$FFFF call ROM_BANK16(0x8000, V); $9000 writes set "
        "one-screen mirroring (Fire Hawk compatibility).",
    )

    hypotheses = (
        "The $C00A-$C019 byte table (observed values 00..0F) is used as a bank-number lookup table; its exact "
        "purpose (convenience, anti-tamper or CIC-era design) is not confirmed.",
        "The boot loop writing $FFF0/$FFF1 with value $04 and delays (PC $EE31-$EE59) is a CIC-stun/reset-delay "
        "sequence; this is consistent with A0 controlling the CIC stun latch but not directly confirmed on hardware.",
    )

    notes = (
        "Bank value is taken from the stored register value (A/X/Y), masked with 0x0F; the write address index does "
        "not select the bank on mapper 71 (no bus conflicts documented).",
        "No mirroring control bit exists in the $C000-$FFFF bank register for submapper 0.",
        "Upper bits of bank-register writes are ignored for bank selection; out-of-range low nibbles are reduced modulo "
        "the configured bank count by the emulator/board (logged explicitly in tracing).",
    )

    sources = (
        "https://www.nesdev.org/wiki/INES_Mapper_071",
        "https://www.nesdev.org/wiki/NES_2.0_submappers",
        "https://www.nesdev.org/wiki/INES_Mapper_232",
        "https://raw.githubusercontent.com/mamedev/mame/master/src/devices/bus/nes/camerica.cpp",
        "https://sourceforge.net/p/tom7misc/svn/HEAD/tree/trunk/fceulib/mappers/71.cc",
    )

    return MapperProfile(
        mapper_number=71,
        submapper=0,
        name="Codemasters/Camerica mapper 71 (submapper 0, inner 4-bit bank select)",
        prg_bank_size=PRG_UNIT,
        prg_bank_count=bank_count,
        fixed_bank=bank_count - 1,
        switchable_window=(0x8000, 0xBFFF),
        fixed_window=(0xC000, 0xFFFF),
        bank_register_range=(0xC000, 0xFFFF),
        bank_value_mask=0x0F,
        bus_conflict_model="none",
        mirroring_mode="hardwired_header",
        mirroring_register_range=None,
        outer_bank_register_range=None,
        cic_region=(0xE000, 0xFFFF),
        prg_file_offset=effective_prg_offset,
        initial_bank=0,
        initial_bank_source="reset_assumption(bank0; MAME reset convention, hardware power-on not specified by NESdev)",
        monitored_regions=monitored,
        measured_facts=measured,
        external_documentation=external,
        hypotheses=hypotheses,
        notes=notes,
        sources=sources,
    )
