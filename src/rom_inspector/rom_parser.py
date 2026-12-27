"""Stage A - NES ROM identification and header parsing.

The parser reads the original ROM file strictly read-only and separates:

* **header-derived** facts (decoded directly from the iNES / NES 2.0 header and
  the byte layout of the file), and
* **inferred** facts (for example the mapper family name, which comes from an
  external mapper database keyed by the header's mapper number).

Only standard-library code is used here.
"""

from __future__ import annotations

import hashlib
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .mappers import MapperSpec, mapper_spec

HEADER_SIZE = 16
TRAINER_SIZE = 512
PRG_UNIT = 16 * 1024
CHR_UNIT = 8 * 1024

NES2_IDENTIFIER = 0b10

CONSOLE_TYPES: dict[int, str] = {
    0: "NES / Famicom",
    1: "Vs. System",
    2: "PlayChoice-10",
    3: "Extended (NES 2.0 console type)",
}

TIMING_NAMES: dict[int, str] = {
    0: "RP2C02 (NTSC NES)",
    1: "RP2C07 (PAL NES)",
    2: "Multiple timing regions",
    3: "UMC 6527P + 2C07 (Dendy)",
}

EXPANSION_DEVICES: dict[int, str] = {
    0x00: "Unspecified",
    0x01: "Standard NES/Famicom controllers",
}


class RomParseError(ValueError):
    """Base class for ROM parsing problems."""


class InvalidRomError(RomParseError):
    """The file is not a recognisable iNES / NES 2.0 image."""


class TruncatedRomError(RomParseError):
    """The file is shorter than its header declares."""


def _hash_hex(data: bytes, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    digest.update(data)
    return digest.hexdigest()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def md5_hex(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def crc32_hex(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08x}"


def _nes2_sized_value(shift_nibble: int) -> int:
    """Decode an NES 2.0 RAM size nibble: 0 means absent, else 64 << shift."""

    if shift_nibble == 0:
        return 0
    return 64 << shift_nibble


@dataclass
class RomHeader:
    """Decoded iNES / NES 2.0 header. Every field is header-derived."""

    header_format: str
    raw_bytes: list[int]
    raw_hex: str
    prg_units: int
    chr_units: int
    prg_size: int
    chr_size: int
    mapper: int
    submapper: int | None
    mirroring: str
    four_screen: bool
    battery: bool
    trainer: bool
    console_type: int
    console_type_name: str
    timing: int | None
    timing_name: str | None
    prg_ram_size: int | None
    prg_nvram_size: int | None
    chr_ram_size: int | None
    chr_nvram_size: int | None
    default_expansion_device: int | None
    default_expansion_name: str | None
    misc_rom_count: int | None
    flags6: int
    flags7: int
    flags8: int
    flags9: int
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ParsedRom:
    """A parsed ROM image. Binary payloads stay in memory; ``to_dict`` omits them."""

    path: str
    file_name: str
    file_size: int
    file_sha256: str
    file_md5: str
    file_crc32: str
    header: RomHeader
    header_bytes: bytes
    trainer: bytes | None
    prg_rom: bytes
    chr_rom: bytes
    trailing_data: bytes
    prg_file_offset: int
    chr_file_offset: int | None
    trainer_file_offset: int | None
    trailing_file_offset: int | None
    mapper_spec: MapperSpec
    inferred: dict[str, Any]
    sections: list[dict[str, Any]]

    # -- derived checksums -------------------------------------------------
    @property
    def prg_sha256(self) -> str:
        return sha256_hex(self.prg_rom)

    @property
    def chr_sha256(self) -> str:
        return sha256_hex(self.chr_rom)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable metadata (no raw payload bytes)."""

        return {
            "path": self.path,
            "file_name": self.file_name,
            "file_size": self.file_size,
            "file_sha256": self.file_sha256,
            "file_md5": self.file_md5,
            "file_crc32": self.file_crc32,
            "header": self.header.to_dict(),
            "header_bytes_hex": self.header_bytes.hex(" "),
            "prg_file_offset": self.prg_file_offset,
            "prg_size": len(self.prg_rom),
            "prg_sha256": self.prg_sha256,
            "prg_md5": md5_hex(self.prg_rom),
            "prg_crc32": crc32_hex(self.prg_rom),
            "chr_file_offset": self.chr_file_offset,
            "chr_size": len(self.chr_rom),
            "chr_sha256": self.chr_sha256 if self.chr_rom else None,
            "chr_md5": md5_hex(self.chr_rom) if self.chr_rom else None,
            "chr_crc32": crc32_hex(self.chr_rom) if self.chr_rom else None,
            "trainer_present": self.trainer is not None,
            "trainer_file_offset": self.trainer_file_offset,
            "trainer_size": len(self.trainer) if self.trainer else 0,
            "trainer_sha256": sha256_hex(self.trainer) if self.trainer else None,
            "trailing_data_size": len(self.trailing_data),
            "trailing_file_offset": self.trailing_file_offset,
            "trailing_sha256": sha256_hex(self.trailing_data) if self.trailing_data else None,
            "mapper_spec": self.mapper_spec.to_dict(),
            "inferred": self.inferred,
            "sections": self.sections,
            "warnings": list(self.header.warnings),
        }


def _decode_mapper(flags6: int, flags7: int, flags8: int, is_nes2: bool) -> tuple[int, int | None]:
    low = (flags6 >> 4) & 0x0F
    high = flags7 & 0xF0
    mapper = low | high
    if is_nes2:
        mapper |= (flags8 & 0x0F) << 8
        submapper: int | None = (flags8 >> 4) & 0x0F
    else:
        submapper = None
    return mapper, submapper


def parse_header(data: bytes) -> RomHeader:
    """Decode the 16-byte iNES / NES 2.0 header.

    Raises :class:`InvalidRomError` if the magic bytes are missing or the data
    is too short to contain a header.
    """

    if len(data) < HEADER_SIZE:
        raise InvalidRomError(
            f"File is too small to be an iNES ROM ({len(data)} bytes, need at least 16)."
        )
    if data[:4] != b"NES\x1a":
        raise InvalidRomError(
            f"Missing iNES magic 'NES\\x1a' (found {data[:4]!r}); not an iNES/NES 2.0 ROM."
        )

    header = bytearray(data[:HEADER_SIZE])
    warnings: list[str] = []

    flags6, flags7, flags8, flags9 = header[6], header[7], header[8], header[9]
    flags10 = header[10]

    nes2_id = (flags7 >> 2) & 0x03
    is_nes2 = nes2_id == NES2_IDENTIFIER

    # Classic "dirty" iNES headers (e.g. "DiskDude!") put ASCII into bytes 7-15.
    tail = bytes(header[7:16])
    if not is_nes2 and any(0x20 <= b < 0x7F for b in tail):
        printable = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in tail)
        warnings.append(
            "Reserved header bytes 7-15 contain printable ASCII "
            f"('{printable}'); this looks like a dirty/archaic iNES header."
        )

    if is_nes2:
        header_format = "NES 2.0"
        prg_units = header[4] | ((header[9] & 0x0F) << 8)
        chr_units = header[5] | (((header[9] >> 4) & 0x0F) << 8)
        prg_size = prg_units * PRG_UNIT
        chr_size = chr_units * CHR_UNIT
        timing: int | None = header[12] & 0x03
        timing_name: str | None = TIMING_NAMES.get(timing, f"Unknown timing code {timing}")
        prg_ram_size: int | None = _nes2_sized_value(header[10] & 0x0F)
        prg_nvram_size: int | None = _nes2_sized_value((header[10] >> 4) & 0x0F)
        chr_ram_size: int | None = _nes2_sized_value(header[11] & 0x0F)
        chr_nvram_size: int | None = _nes2_sized_value((header[11] >> 4) & 0x0F)
        misc_rom_count: int | None = header[14] & 0x03
        expansion: int | None = header[15] & 0xFF
        expansion_name: str | None = EXPANSION_DEVICES.get(
            expansion, f"Other expansion device (${expansion:02X})"
        )
        if (header[12] & 0xFC) != 0:
            warnings.append(
                f"NES 2.0 byte 12 has reserved bits set (0x{header[12]:02X}); interpreted as timing only."
            )
        if header[13] != 0 and ((flags7 & 0x03) != 1):
            warnings.append(
                f"NES 2.0 byte 13 (Vs. System type) is 0x{header[13]:02X} but console type is not Vs. System."
            )
        if misc_rom_count:
            warnings.append(f"NES 2.0 header declares {misc_rom_count} misc ROM(s); they are not present in the file.")
        if header[12] == 0x02:
            warnings.append(
                "NES 2.0 timing nibble is 2 ('multiple timing regions'); no single NTSC/PAL region is declared."
            )
    else:
        header_format = "iNES"
        prg_units = header[4]
        chr_units = header[5]
        prg_size = prg_units * PRG_UNIT
        chr_size = chr_units * CHR_UNIT
        timing = None
        timing_name = None
        prg_ram_size = None
        prg_nvram_size = None
        chr_ram_size = None
        chr_nvram_size = None
        misc_rom_count = None
        expansion = None
        expansion_name = None
        if flags10 != 0:
            warnings.append(
                f"iNES byte 10 is 0x{flags10:02X} (unofficial flags or dirty header data)."
            )
        if any(header[11:16]):
            warnings.append(
                "iNES bytes 11-15 are non-zero (reserved in iNES 1.0; may be an archaic header)."
            )

    mapper, submapper = _decode_mapper(flags6, flags7, flags8, is_nes2)
    console_type = flags7 & 0x03

    # In iNES 1.0, flags6 bits 0/3 encode mirroring; four-screen overrides mirroring.
    vertical = bool(flags6 & 0x01)
    four_screen = bool(flags6 & 0x08)
    if four_screen:
        mirroring = "four-screen"
    else:
        mirroring = "vertical" if vertical else "horizontal"
    battery = bool(flags6 & 0x02)
    trainer = bool(flags6 & 0x04)

    if prg_size == 0:
        warnings.append("Header declares 0 bytes of PRG-ROM; the ROM cannot contain executable code.")
    if trainer and len(data) < HEADER_SIZE + TRAINER_SIZE:
        # Let the caller raise the truncation error with full context.
        pass

    if is_nes2 and (flags7 & 0x0C) == NES2_IDENTIFIER and (flags6 & 0x04) and prg_size == 0:
        warnings.append("Trainer flag set but PRG-ROM size is zero.")

    return RomHeader(
        header_format=header_format,
        raw_bytes=list(header),
        raw_hex=bytes(header).hex(" "),
        prg_units=prg_units,
        chr_units=chr_units,
        prg_size=prg_size,
        chr_size=chr_size,
        mapper=mapper,
        submapper=submapper,
        mirroring=mirroring,
        four_screen=four_screen,
        battery=battery,
        trainer=trainer,
        console_type=console_type,
        console_type_name=CONSOLE_TYPES.get(console_type, f"Unknown console type {console_type}"),
        timing=timing,
        timing_name=timing_name,
        prg_ram_size=prg_ram_size,
        prg_nvram_size=prg_nvram_size,
        chr_ram_size=chr_ram_size,
        chr_nvram_size=chr_nvram_size,
        default_expansion_device=expansion,
        default_expansion_name=expansion_name,
        misc_rom_count=misc_rom_count,
        flags6=flags6,
        flags7=flags7,
        flags8=flags8,
        flags9=flags9,
        warnings=warnings,
    )


def parse_rom_bytes(data: bytes, source_path: str | Path = "<memory>") -> ParsedRom:
    """Parse a complete ROM image held in memory."""

    header = parse_header(data)
    warnings = list(header.warnings)

    offset = HEADER_SIZE

    trainer: bytes | None = None
    trainer_offset: int | None = None
    if header.trainer:
        if len(data) < offset + TRAINER_SIZE:
            raise TruncatedRomError(
                "ROM is truncated inside the 512-byte trainer region "
                f"(file size {len(data)} bytes)."
            )
        trainer = bytes(data[offset : offset + TRAINER_SIZE])
        trainer_offset = offset
        offset += TRAINER_SIZE

    prg_offset = offset
    expected_total = offset + header.prg_size + header.chr_size
    if len(data) < expected_total:
        raise TruncatedRomError(
            "ROM is truncated: header declares "
            f"{header.prg_size} bytes PRG-ROM + {header.chr_size} bytes CHR-ROM "
            f"(expected file size {expected_total}), but the file is {len(data)} bytes "
            f"({expected_total - len(data)} bytes missing)."
        )

    prg_rom = bytes(data[offset : offset + header.prg_size])
    offset += header.prg_size

    chr_rom = b""
    chr_offset: int | None = None
    if header.chr_size:
        chr_offset = offset
        chr_rom = bytes(data[offset : offset + header.chr_size])
        offset += header.chr_size

    trailing = b""
    trailing_offset: int | None = None
    if len(data) > expected_total:
        trailing_offset = expected_total
        trailing = bytes(data[expected_total:])
        warnings.append(
            f"File contains {len(trailing)} trailing byte(s) after the declared PRG/CHR regions "
            f"(starting at file offset 0x{expected_total:X})."
        )

    spec = mapper_spec(header.mapper)
    chr_memory_kind = "CHR-RAM" if header.chr_size == 0 else "CHR-ROM"
    inferred: dict[str, Any] = {
        "mapper_name": spec.name,
        "mapper_family": spec.family,
        "mapper_description": spec.description,
        "mapper_register_notes": list(spec.register_notes),
        "mapper_confidence": spec.confidence,
        "chr_memory_kind": chr_memory_kind,
    }
    if header.chr_size == 0:
        if header.chr_ram_size:
            inferred["chr_ram_size"] = header.chr_ram_size
            inferred["chr_ram_size_basis"] = "NES 2.0 header byte 11"
        elif spec.uses_chr_ram:
            inferred["chr_ram_size"] = CHR_UNIT
            inferred["chr_ram_size_basis"] = (
                "Not stated by the header (iNES 1.0 or zero NES 2.0 size); "
                "8 KB assumed from the mapper database entry."
            )
        else:
            inferred["chr_ram_size"] = CHR_UNIT
            inferred["chr_ram_size_basis"] = (
                "Not stated by the header; 8 KB is the conventional NES CHR-RAM size (assumption)."
            )
    if header.prg_ram_size == 0:
        inferred["prg_ram_note"] = (
            "Header declares no PRG-RAM. NES games still have 2 KB of internal CPU work RAM "
            "($0000-$07FF); this field only describes cartridge PRG-RAM."
        )

    sections: list[dict[str, Any]] = [
        {
            "name": "Header",
            "kind": "header",
            "file_offset": 0,
            "size": HEADER_SIZE,
            "description": f"{header.header_format} header",
        }
    ]
    if trainer is not None and trainer_offset is not None:
        sections.append(
            {
                "name": "Trainer",
                "kind": "trainer",
                "file_offset": trainer_offset,
                "size": len(trainer),
                "description": "512-byte trainer data loaded at $7000-$71FF",
            }
        )
    sections.append(
        {
            "name": "PRG-ROM",
            "kind": "prg",
            "file_offset": prg_offset,
            "size": len(prg_rom),
            "description": f"{header.prg_units} x 16 KB PRG-ROM unit(s)",
        }
    )
    if chr_rom:
        sections.append(
            {
                "name": "CHR-ROM",
                "kind": "chr",
                "file_offset": chr_offset,
                "size": len(chr_rom),
                "description": f"{header.chr_units} x 8 KB CHR-ROM unit(s)",
            }
        )
    else:
        sections.append(
            {
                "name": "CHR-ROM",
                "kind": "chr",
                "file_offset": chr_offset if chr_offset is not None else prg_offset + len(prg_rom),
                "size": 0,
                "description": "Absent: header declares CHR-RAM (0 CHR-ROM bytes in file)",
            }
        )
    if trailing:
        assert trailing_offset is not None
        sections.append(
            {
                "name": "Trailing data",
                "kind": "trailing",
                "file_offset": trailing_offset,
                "size": len(trailing),
                "description": "Bytes after the declared PRG/CHR regions",
            }
        )
    header.warnings = warnings

    return ParsedRom(
        path=str(source_path),
        file_name=Path(source_path).name if source_path else "<memory>",
        file_size=len(data),
        file_sha256=sha256_hex(data),
        file_md5=md5_hex(data),
        file_crc32=crc32_hex(data),
        header=header,
        header_bytes=bytes(data[:HEADER_SIZE]),
        trainer=trainer,
        prg_rom=prg_rom,
        chr_rom=chr_rom,
        trailing_data=trailing,
        prg_file_offset=prg_offset,
        chr_file_offset=chr_offset,
        trainer_file_offset=trainer_offset,
        trailing_file_offset=trailing_offset,
        mapper_spec=spec,
        inferred=inferred,
        sections=sections,
    )


def parse_rom(path: str | Path) -> ParsedRom:
    """Read *path* (read-only) and parse it as an iNES / NES 2.0 ROM."""

    rom_path = Path(path)
    if not rom_path.is_file():
        raise InvalidRomError(f"ROM file not found: {rom_path}")
    data = rom_path.read_bytes()
    return parse_rom_bytes(data, source_path=rom_path)
