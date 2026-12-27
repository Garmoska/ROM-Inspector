"""Small iNES mapper knowledge base.

Everything in this module is *inferred* knowledge: it maps a mapper number taken
from the ROM header to a human readable name and to the documented bank layout
of that mapper.  The knowledge is external to the ROM file itself and is always
reported separately from header-derived facts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class MapperSpec:
    """Documented behaviour of an iNES mapper (external knowledge, inferred)."""

    number: int
    name: str
    family: str
    prg_bank_size: int | None = None
    chr_bank_size: int | None = None
    switchable_prg_window: tuple[int, int] | None = None  # (start, end) CPU inclusive
    fixed_prg_window: tuple[int, int] | None = None
    uses_chr_ram: bool = False
    description: str = ""
    register_notes: tuple[str, ...] = field(default_factory=tuple)
    confidence: str = "mapper database (external knowledge)"

    def to_dict(self) -> dict:
        return asdict(self)


# Common NES mappers.  Only the entries needed for identification and layout
# reasoning are listed; unknown mapper numbers fall back to a generic entry.
_KNOWN_MAPPERS: dict[int, MapperSpec] = {
    0: MapperSpec(
        number=0,
        name="NROM",
        family="Nintendo discrete logic",
        prg_bank_size=16384,
        chr_bank_size=8192,
        description=(
            "No bank switching. PRG-ROM (16 or 32 KB) is mapped contiguously at "
            "$8000-$FFFF (32 KB) or $C000-$FFFF (16 KB)."
        ),
    ),
    1: MapperSpec(
        number=1,
        name="MMC1",
        family="Nintendo MMC1",
        prg_bank_size=16384,
        chr_bank_size=4096,
        switchable_prg_window=(0x8000, 0xBFFF),
        fixed_prg_window=(0xC000, 0xFFFF),
        description=(
            "Serial shift-register mapper. PRG banking mode is configurable "
            "(32 KB, fix-first 16 KB, fix-last 16 KB); CHR banking is 8 KB or 4 KB."
        ),
        register_notes=(
            "Register is written serially (5 writes) to any address in $8000-$FFFF.",
            "Bit 4 of the control register selects mirroring.",
        ),
    ),
    2: MapperSpec(
        number=2,
        name="UxROM",
        family="Nintendo UNROM/UOROM",
        prg_bank_size=16384,
        chr_bank_size=8192,
        switchable_prg_window=(0x8000, 0xBFFF),
        fixed_prg_window=(0xC000, 0xFFFF),
        uses_chr_ram=True,
        description=(
            "16 KB switchable PRG bank at $8000-$BFFF, last 16 KB bank fixed at "
            "$C000-$FFFF. CHR-RAM is used instead of CHR-ROM."
        ),
        register_notes=("Write to $8000-$FFFF selects the PRG bank (bus conflicts common).",),
    ),
    3: MapperSpec(
        number=3,
        name="CNROM",
        family="Nintendo discrete logic",
        prg_bank_size=16384,
        chr_bank_size=8192,
        description="PRG-ROM not bank switched; 8 KB CHR-ROM bank selected by write to $8000-$FFFF.",
    ),
    4: MapperSpec(
        number=4,
        name="MMC3 / MMC6",
        family="Nintendo MMC3",
        prg_bank_size=8192,
        chr_bank_size=1024,
        switchable_prg_window=(0x8000, 0xDFFF),
        fixed_prg_window=(0xE000, 0xFFFF),
        description=(
            "8 KB PRG banks; two 8 KB windows ($8000-$9FFF and $A000-$BFFF) switchable, "
            "$C000-$DFFF fixed to second-last or last bank, $E000-$FFFF fixed to last bank. "
            "CHR banking in 1 KB units and a scanline IRQ counter."
        ),
    ),
    7: MapperSpec(
        number=7,
        name="AxROM",
        family="Nintendo ANROM",
        prg_bank_size=32768,
        chr_bank_size=8192,
        switchable_prg_window=(0x8000, 0xFFFF),
        uses_chr_ram=True,
        description="32 KB switchable PRG bank mapped at $8000-$FFFF; 8 KB CHR-RAM; single-screen mirroring.",
    ),
    9: MapperSpec(
        number=9,
        name="MMC2",
        family="Nintendo MMC2",
        prg_bank_size=8192,
        chr_bank_size=4096,
        switchable_prg_window=(0x8000, 0xBFFF),
        fixed_prg_window=(0xC000, 0xFFFF),
        description="8 KB switchable PRG banks at $8000-$9FFF and $A000-$BFFF; last bank fixed at $C000-$FFFF.",
    ),
    10: MapperSpec(
        number=10,
        name="MMC4",
        family="Nintendo MMC4",
        prg_bank_size=16384,
        chr_bank_size=4096,
        switchable_prg_window=(0x8000, 0xBFFF),
        fixed_prg_window=(0xC000, 0xFFFF),
        description="16 KB switchable PRG bank at $8000-$BFFF; last bank fixed at $C000-$FFFF.",
    ),
    66: MapperSpec(
        number=66,
        name="GxROM (GNROM / MHROM)",
        family="Nintendo discrete logic",
        prg_bank_size=32768,
        chr_bank_size=8192,
        switchable_prg_window=(0x8000, 0xFFFF),
        description="32 KB PRG banks and 8 KB CHR banks selected by a single write to $8000-$FFFF.",
    ),
    71: MapperSpec(
        number=71,
        name="Codemasters / Camerica (mapper 71)",
        family="Codemasters (unlicensed)",
        prg_bank_size=16384,
        chr_bank_size=8192,
        switchable_prg_window=(0x8000, 0xBFFF),
        fixed_prg_window=(0xC000, 0xFFFF),
        uses_chr_ram=True,
        description=(
            "Unlicensed Codemasters/Camerica mapper (validated against NESdev docs). 16 KiB switchable "
            "PRG bank at $8000-$BFFF; last 16 KiB PRG bank fixed at $C000-$FFFF; 8 KiB CHR-RAM; no PRG-RAM; "
            "no bus conflicts. Submapper 0 uses hardwired horizontal/vertical mirroring; submapper 1 "
            "(Fire Hawk) uses a separate single-screen mirroring register at $8000-$9FFF."
        ),
        register_notes=(
            "Bank-select register is written to $C000-$FFFF; low bits (4 bits on BF9093 / Aladdin CCU inner "
            "register) select the 16 KiB PRG bank at $8000-$BFFF; upper bits are ignored for bank selection.",
            "No bus conflicts are documented for mapper 71. The value written is the stored register value "
            "(A/X/Y), not the address index.",
            "Mirroring for submapper 0 (this header) is hardwired per header flags (vertical here); there is no "
            "bit-4 mirroring control in the $C000-$FFFF bank register. Fire Hawk (submapper 1) uses a separate "
            "$8000-$9FFF register bit 4.",
            "$E000-$FFFF is also the CIC stun control region (address line A0 controls the latch) and aliases the "
            "bank-select register in emulator decode.",
            "Power-on bank state is not specified by NESdev mapper documentation; MAME resets to bank 0; the ROM "
            "writes bank 0 ($C00A) before the first switchable-window call.",
            "$8000-$BFFF writes belong to the mapper-232/Quattro outer register or Fire Hawk mirroring register; "
            "single-game Aladdin ALGNV11 carts wire the 4-bit inner register at $C000-$FFFF (external PCB docs).",
            "External documentation: NESdev INES Mapper 071, NES 2.0 submappers, INES Mapper 232; MAME Camerica "
            "board source; FCEU-lineage mapper 71 source.",
        ),
    ),
    206: MapperSpec(
        number=206,
        name="DxROM / Namcot 118 / Tengen 800037",
        family="Nintendo MMC3 variant",
        prg_bank_size=8192,
        chr_bank_size=1024,
        description="MMC3-like banking without the scanline IRQ counter.",
    ),
}


def mapper_spec(mapper_number: int) -> MapperSpec:
    """Return a :class:`MapperSpec` for *mapper_number* (generic if unknown)."""

    spec = _KNOWN_MAPPERS.get(mapper_number)
    if spec is not None:
        return spec
    return MapperSpec(
        number=mapper_number,
        name=f"Unlisted mapper {mapper_number}",
        family="unknown",
        description=(
            "Mapper number is not in the bundled mapper database. Bank layout is "
            "unknown and must be researched before interpreting addresses."
        ),
        confidence="none (mapper not in database)",
    )
