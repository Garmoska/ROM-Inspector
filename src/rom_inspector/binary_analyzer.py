"""Stage B - binary structure analysis.

Builds a section layout with checksums/entropy, validates the interrupt
vectors, derives the PRG bank map from the mapper database and keeps the four
address concepts explicitly apart:

* file offset        - byte offset inside the ``.nes`` file
* PRG offset         - byte offset inside the raw PRG-ROM payload
* bank-relative      - offset inside a PRG bank (``0x0000``..bank_size-1)
* CPU address        - address seen by the 6502 at runtime (``$0000``-$FFFF)
"""

from __future__ import annotations

import math
from typing import Any

from .cpu6502 import decode, format_instruction
from .rom_parser import ParsedRom, crc32_hex, md5_hex, sha256_hex

CPU_ADDRESS_SPACE_SIZE = 0x10000
PRG_CPU_START = 0x8000
FIXED_BANK_CPU_START = 0xC000
SWITCHABLE_BANK_CPU_END = 0xBFFF
VECTOR_NMI_ADDR = 0xFFFA
VECTOR_RESET_ADDR = 0xFFFC
VECTOR_IRQ_ADDR = 0xFFFE


def entropy(data: bytes) -> float:
    """Shannon entropy in bits per byte (0.0 for empty input)."""

    if not data:
        return 0.0
    counts = [0] * 256
    for byte in data:
        counts[byte] += 1
    total = len(data)
    result = 0.0
    for count in counts:
        if count:
            p = count / total
            result -= p * math.log2(p)
    return round(result, 4)


def _zero_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    return round(data.count(0) / len(data), 4)


def extract_vectors(prg_rom: bytes) -> dict[str, Any]:
    """Read the 6502 interrupt vectors from the last 6 bytes of PRG-ROM."""

    if len(prg_rom) < 6:
        return {
            "available": False,
            "reason": "PRG-ROM is smaller than 6 bytes; vector table cannot be read.",
        }
    tail = prg_rom[-6:]
    nmi = tail[0] | (tail[1] << 8)
    reset = tail[2] | (tail[3] << 8)
    irq = tail[4] | (tail[5] << 8)
    return {
        "available": True,
        "table_file_offset_suffix": "last 6 bytes of PRG-ROM",
        "nmi": {"address": nmi, "hex": f"${nmi:04X}", "file_offset": None, "prg_offset": len(prg_rom) - 6},
        "reset": {"address": reset, "hex": f"${reset:04X}", "file_offset": None, "prg_offset": len(prg_rom) - 4},
        "irq_brk": {"address": irq, "hex": f"${irq:04X}", "file_offset": None, "prg_offset": len(prg_rom) - 2},
    }


def _bank_plan(rom: ParsedRom) -> dict[str, Any]:
    """Derive a PRG bank plan from the mapper database entry (inferred layout)."""

    spec = rom.mapper_spec
    prg_size = len(rom.prg_rom)
    bank_size = spec.prg_bank_size or 16384
    divisible = prg_size > 0 and prg_size % bank_size == 0
    bank_count = prg_size // bank_size if divisible else 0

    if spec.number == 71:
        # Documented Codemasters layout: banks 0..n-2 switchable at $8000-$BFFF,
        # last bank fixed at $C000-$FFFF.
        switchable = list(range(max(bank_count - 1, 0)))
        fixed = [bank_count - 1] if bank_count else []
        mode = "fixed-last-bank (16 KB switchable window + 16 KB fixed window)"
    elif spec.number == 0:
        switchable = []
        fixed = list(range(bank_count))
        mode = "no bank switching (flat mapping)"
    elif spec.switchable_prg_window and spec.fixed_prg_window:
        switchable = list(range(max(bank_count - 1, 0)))
        fixed = [bank_count - 1] if bank_count else []
        mode = "fixed-last-bank (mapper-database description)"
    elif spec.switchable_prg_window:
        switchable = list(range(bank_count))
        fixed = []
        mode = "fully switchable window (mapper-database description)"
    else:
        switchable = []
        fixed = list(range(bank_count))
        mode = "unknown (mapper not described; flat bank indexing only)"

    return {
        "bank_size": bank_size,
        "bank_count": bank_count,
        "divisible": divisible,
        "switchable_banks": switchable,
        "fixed_banks": fixed,
        "mode": mode,
        "basis": "inferred from mapper number via mapper database",
    }


def _cpu_windows_for_bank(index: int, plan: dict[str, Any], bank_count: int) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    if index in plan["switchable_banks"]:
        windows.append(
            {
                "cpu_start": 0x8000,
                "cpu_end": 0x8000 + plan["bank_size"] - 1,
                "mapping": "switchable ($8000-$BFFF): visible only while the bank register selects this bank",
            }
        )
    if index in plan["fixed_banks"] and index == bank_count - 1 and plan["switchable_banks"]:
        windows.append(
            {
                "cpu_start": 0xC000,
                "cpu_end": 0xC000 + plan["bank_size"] - 1,
                "mapping": "fixed ($C000-$FFFF): always visible",
            }
        )
    elif index in plan["fixed_banks"]:
        if bank_count == 1:
            start = 0xC000  # 16 KB NROM image is mirrored at both $8000 and $C000; $C000 is canonical
        else:
            start = PRG_CPU_START + index * plan["bank_size"]
        windows.append(
            {
                "cpu_start": start,
                "cpu_end": start + plan["bank_size"] - 1,
                "mapping": "flat mapping (no switchable window)",
            }
        )
    return windows


def _section_bytes(rom: ParsedRom, kind: str) -> bytes:
    if kind == "header":
        return rom.header_bytes
    if kind == "trainer":
        return rom.trainer or b""
    if kind == "prg":
        return rom.prg_rom
    if kind == "chr":
        return rom.chr_rom
    if kind == "trailing":
        return rom.trailing_data
    return b""


def _peek_code(prg_rom: bytes, prg_offset: int, cpu_addr: int, count: int = 6) -> list[str]:
    """Decode the first few instructions at a vector target inside PRG-ROM."""

    lines: list[str] = []
    if not (0 <= cpu_addr <= 0xFFFF):
        return lines
    # For the flat 256 KB PRG layout, only the last bank is CPU-addressable here.
    if prg_offset < 0 or prg_offset >= len(prg_rom):
        return lines
    data = prg_rom[prg_offset:]
    off = 0
    addr = cpu_addr
    for _ in range(count):
        if off >= len(data):
            break
        ins = decode(data, off, addr)
        lines.append(format_instruction(ins).strip())
        if ins.length <= 0:
            break
        off += ins.length
        addr = (addr + ins.length) & 0xFFFF
        if ins.mnemonic in {"JMP", "RTS", "RTI", "BRK", "JAM"}:
            break
    return lines


def analyze_binary(rom: ParsedRom) -> dict[str, Any]:
    """Run Stage B on a parsed ROM."""

    prg = rom.prg_rom
    plan = _bank_plan(rom)
    bank_size = plan["bank_size"]
    bank_count = plan["bank_count"]
    prg_start = rom.prg_file_offset

    # ---- sections with checksums ----------------------------------------
    sections: list[dict[str, Any]] = []
    for section in rom.sections:
        payload = _section_bytes(rom, section["kind"])
        entry = {
            "name": section["name"],
            "kind": section["kind"],
            "file_offset": section["file_offset"],
            "file_offset_hex": f"0x{section['file_offset']:06X}",
            "size": section["size"],
            "description": section["description"],
            "sha256": sha256_hex(payload) if payload else None,
            "md5": md5_hex(payload) if payload else None,
            "crc32": crc32_hex(payload) if payload else None,
            "entropy": entropy(payload) if payload else None,
            "zero_ratio": _zero_ratio(payload) if payload else None,
        }
        sections.append(entry)

    # ---- banks -----------------------------------------------------------
    banks: list[dict[str, Any]] = []
    for index in range(bank_count):
        prg_offset = index * bank_size
        payload = prg[prg_offset : prg_offset + bank_size]
        windows = _cpu_windows_for_bank(index, plan, bank_count)
        first_byte = payload[0] if payload else None
        banks.append(
            {
                "index": index,
                "file_offset": prg_start + prg_offset,
                "file_offset_hex": f"0x{prg_start + prg_offset:06X}",
                "prg_offset": prg_offset,
                "prg_offset_hex": f"0x{prg_offset:05X}",
                "size": len(payload),
                "sha256": sha256_hex(payload),
                "crc32": crc32_hex(payload),
                "entropy": entropy(payload),
                "zero_ratio": _zero_ratio(payload),
                "first_bytes_hex": payload[:16].hex(" "),
                "first_byte": first_byte,
                "first_byte_equals_index": first_byte == (index & 0xFF),
                "role": "switchable" if index in plan["switchable_banks"] else (
                    "fixed" if index in plan["fixed_banks"] else "unknown"
                ),
                "cpu_windows": windows,
            }
        )

    # ---- vectors ---------------------------------------------------------
    vectors = extract_vectors(prg)
    vector_notes: list[str] = []
    vector_peek: dict[str, list[str]] = {}
    if vectors.get("available"):
        for key in ("nmi", "reset", "irq_brk"):
            vec = vectors[key]
            addr = vec["address"]
            # file/prg offset assuming the vector target is in the fixed last bank
            prg_offset = (bank_count - 1) * bank_size + (addr - 0xC000) if bank_count and 0xC000 <= addr <= 0xFFFF else None
            vec["prg_offset_in_fixed_bank"] = prg_offset
            vec["file_offset_in_fixed_bank"] = prg_start + prg_offset if prg_offset is not None else None
            if not (0x8000 <= addr <= 0xFFFF):
                vector_notes.append(
                    f"{key.upper()} vector ${addr:04X} points outside the PRG address range ($8000-$FFFF)."
                )
            elif addr >= 0xFFFA:
                vector_notes.append(
                    f"{key.upper()} vector ${addr:04X} points into the vector table itself ($FFFA-$FFFF)."
                )
            elif prg_offset is not None:
                vector_peek[key] = _peek_code(prg, prg_offset, addr)
        if 0xFFF0 <= vectors["irq_brk"]["address"] < 0xFFFA:
            vector_notes.append(
                f"IRQ/BRK vector ${vectors['irq_brk']['address']:04X} points into the last 16 bytes "
                "of the fixed bank, immediately before the vector table."
            )

    # ---- anomalies / observations ---------------------------------------
    anomalies: list[str] = []
    observations: list[str] = []

    for warning in rom.header.warnings:
        anomalies.append(f"Header: {warning}")
    if rom.trailing_data:
        anomalies.append(
            f"Trailing data: {len(rom.trailing_data)} byte(s) after declared regions "
            f"(file offset 0x{rom.trailing_file_offset:X})."
        )
    if bank_count == 0:
        anomalies.append("PRG-ROM size does not divide into whole banks of the mapper's bank size.")
    if plan["divisible"] and bank_count:
        id_matches = sum(1 for b in banks if b["first_byte_equals_index"])
        if id_matches >= max(2, bank_count // 2):
            observations.append(
                f"{id_matches} of {bank_count} PRG banks start with a byte equal to their bank index "
                "(bank-ID signature pattern; inferred from byte layout)."
            )
        low_entropy = [b["index"] for b in banks if b["entropy"] < 1.0]
        if low_entropy:
            observations.append(
                "Low-entropy banks (< 1.0 bits/byte, likely padding or repetitive data): "
                + ", ".join(str(i) for i in low_entropy)
            )
        all_zero = [b["index"] for b in banks if b["zero_ratio"] > 0.98]
        if all_zero:
            anomalies.append("Banks that are almost entirely zero: " + ", ".join(str(i) for i in all_zero))
    if vectors.get("available") and vectors["reset"]["address"] in (0x0000, 0xFFFF):
        anomalies.append(
            f"RESET vector ${vectors['reset']['address']:04X} is a common signature of a corrupted or non-executable image."
        )
    if rom.header.chr_size == 0:
        observations.append(
            "CHR-ROM is absent (0 bytes in file). Graphics are stored in CHR-RAM and written by code at runtime; "
            "static tile extraction from the ROM file is not possible."
        )
    if rom.header.prg_ram_size == 0 and rom.header.header_format == "NES 2.0":
        observations.append(
            "NES 2.0 header declares 0 bytes of cartridge PRG-RAM; CPU work RAM ($0000-$07FF) still exists inside the console."
        )

    # ---- address space reference ----------------------------------------
    address_spaces = [
        {
            "space": "File offset",
            "range": f"0x000000 - 0x{rom.file_size - 1:06X}",
            "example": f"PRG-ROM starts at 0x{rom.prg_file_offset:06X}",
            "notes": "Byte position inside the .nes file (includes the 16-byte header).",
        },
        {
            "space": "PRG-ROM offset",
            "range": f"0x00000 - 0x{max(len(prg) - 1, 0):05X}",
            "example": f"bank 15 starts at PRG offset 0x{(bank_count - 1) * bank_size:05X}",
            "notes": "Offset inside the extracted PRG-ROM payload (header and trainer removed).",
        },
        {
            "space": "Bank-relative offset",
            "range": f"0x0000 - 0x{bank_size - 1:04X}",
            "example": "offset 0x3FFA inside bank 15 holds the NMI vector low byte",
            "notes": "Offset inside one PRG bank; file offset = PRG start + bank * bank_size + offset.",
        },
        {
            "space": "CPU address (PRG window)",
            "range": "$8000 - $FFFF",
            "example": "$8000-$BFFF = switchable 16 KB bank; $C000-$FFFF = fixed last bank",
            "notes": "16-bit address seen by the 6502. $8000-$BFFF depends on the bank register at runtime.",
        },
        {
            "space": "Runtime RAM / I/O",
            "range": "$0000 - $7FFF",
            "example": "$0000-$07FF CPU RAM, $2000-$2007 PPU registers, $4014 OAM DMA, $4016-$4017 controllers",
            "notes": "Not present in the ROM file; mirrored and accessed through the CPU bus at runtime.",
        },
    ]

    return {
        "sections": sections,
        "banks": banks,
        "bank_plan": plan,
        "vectors": vectors,
        "vector_notes": vector_notes,
        "vector_entry_disassembly": vector_peek,
        "anomalies": anomalies,
        "observations": observations,
        "address_spaces": address_spaces,
    }


def build_flat_prg_image(rom: ParsedRom, switchable_bank: int = 0) -> tuple[bytes, dict[str, Any]]:
    """Build the 32 KiB flat PRG image used for Ghidra import.

    Layout (matching Ghidra's 6502 16-bit address space loaded at base ``$8000``):

    * ``$8000-$BFFF`` (16 KiB) <- PRG bank ``switchable_bank`` (default 0, the
      documented power-on bank for mapper 71)
    * ``$C000-$FFFF`` (16 KiB) <- fixed last PRG bank (contains the interrupt vectors)

    The NES CPU can address 32 KiB of cartridge PRG at $8000-$FFFF, so the flat
    image is 32 KiB (0x8000 bytes), not the full 256 KiB PRG-ROM payload.
    """

    prg = rom.prg_rom
    plan = _bank_plan(rom)
    bank_size = plan["bank_size"]
    bank_count = plan["bank_count"]
    if bank_count < 2 or bank_size != 0x4000:
        raise ValueError(
            "The flat 32 KiB image requires at least two 16 KB PRG banks "
            f"(found {bank_count} bank(s) of {bank_size} bytes)."
        )
    if not (0 <= switchable_bank < bank_count - 1):
        raise ValueError(f"switchable_bank must be in 0..{bank_count - 2}")

    fixed_bank = bank_count - 1
    low = prg[switchable_bank * bank_size : (switchable_bank + 1) * bank_size]
    high = prg[fixed_bank * bank_size : (fixed_bank + 1) * bank_size]
    image = low + high
    mapping = {
        "image_size": len(image),
        "base_address": f"0x{PRG_CPU_START:04X}",
        "regions": [
            {
                "image_offset": 0,
                "image_offset_hex": "0x0000",
                "size": bank_size,
                "cpu_start": f"0x{PRG_CPU_START:04X}",
                "cpu_end": f"0x{SWITCHABLE_BANK_CPU_END:04X}",
                "prg_bank": switchable_bank,
                "prg_offset": f"0x{switchable_bank * bank_size:05X}",
                "file_offset": f"0x{rom.prg_file_offset + switchable_bank * bank_size:06X}",
                "note": "switchable window, power-on bank selected",
            },
            {
                "image_offset": bank_size,
                "image_offset_hex": f"0x{bank_size:04X}",
                "size": bank_size,
                "cpu_start": f"0x{FIXED_BANK_CPU_START:04X}",
                "cpu_end": "0xFFFF",
                "prg_bank": fixed_bank,
                "prg_offset": f"0x{fixed_bank * bank_size:05X}",
                "file_offset": f"0x{rom.prg_file_offset + fixed_bank * bank_size:06X}",
                "note": "fixed last bank (interrupt vectors at $FFFA-$FFFF)",
            },
        ],
        "other_banks": [
            {
                "prg_bank": b,
                "prg_offset": f"0x{b * bank_size:05X}",
                "file_offset": f"0x{rom.prg_file_offset + b * bank_size:06X}",
                "cpu_window": f"$8000-$BFFF when bank register selects {b}",
            }
            for b in range(bank_count)
            if b not in (switchable_bank, fixed_bank)
        ],
        "formula": "file_offset = rom.prg_file_offset + bank * bank_size + (cpu_address & 0x3FFF) for $C000-$FFFF; "
                   "for $8000-$BFFF the bank number depends on the mapper register at runtime.",
    }
    return image, mapping
