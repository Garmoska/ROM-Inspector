"""Canonical five-field mapper-aware address model (Phase 2).

Every analysed code location is represented as an :class:`AddressRecord` with:

* physical PRG bank number,
* CPU address (16-bit 6502 address),
* bank-relative offset,
* PRG-ROM offset (offset inside the extracted PRG payload),
* original ROM file offset (offset inside the ``.nes`` file, header included).

This module is the single implementation of address conversion rules; other
modules must use :class:`AddressTranslator` instead of duplicating arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .mapper_profile import MapperProfile

MODEL_SCHEMA = "rom-inspector-address-model/1"

VECTOR_SLOTS: dict[str, int] = {"nmi": 0xFFFA, "reset": 0xFFFC, "irq_brk": 0xFFFE}


class AddressModelError(ValueError):
    """Invalid bank/address combination or out-of-range offset."""


def _hex(value: int, width: int = 4) -> str:
    return f"0x{value:0{width}X}"


def _parse_int(value: Any) -> int:
    if isinstance(value, bool):
        raise AddressModelError(f"Boolean is not a valid address value: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip(), 0)
    raise AddressModelError(f"Unsupported address value: {value!r}")


@dataclass(frozen=True)
class AddressRecord:
    """Canonical five-field address representation."""

    physical_bank: int
    cpu_address: int
    bank_offset: int
    prg_offset: int
    file_offset: int
    window: str  # "switchable" | "fixed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "physical_bank": self.physical_bank,
            "cpu_address": _hex(self.cpu_address),
            "bank_offset": _hex(self.bank_offset),
            "prg_offset": _hex(self.prg_offset, 5),
            "file_offset": _hex(self.file_offset, 6),
            "window": self.window,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AddressRecord":
        return cls(
            physical_bank=int(data["physical_bank"]),
            cpu_address=_parse_int(data["cpu_address"]),
            bank_offset=_parse_int(data["bank_offset"]),
            prg_offset=_parse_int(data["prg_offset"]),
            file_offset=_parse_int(data["file_offset"]),
            window=str(data["window"]),
        )

    @property
    def cpu_hex(self) -> str:
        return f"{self.cpu_address:04X}"

    @property
    def bank_offset_hex(self) -> str:
        return f"{self.bank_offset:04X}"

    @property
    def prg_offset_hex(self) -> str:
        return f"{self.prg_offset:05X}"

    @property
    def file_offset_hex(self) -> str:
        return f"{self.file_offset:06X}"


class AddressTranslator:
    """Converts between banks, CPU addresses, PRG offsets and ROM file offsets."""

    def __init__(self, profile: MapperProfile, prg_file_offset: int | None = None) -> None:
        self.profile = profile
        self.prg_file_offset = int(profile.prg_file_offset if prg_file_offset is None else prg_file_offset)
        if self.prg_file_offset < 0:
            raise AddressModelError("prg_file_offset must be non-negative")
        self.prg_size = profile.prg_bank_size * profile.prg_bank_count
        self._bank_size = profile.prg_bank_size

    # -- validation --------------------------------------------------------
    def _validate_bank(self, bank: int) -> None:
        if not isinstance(bank, int) or isinstance(bank, bool) or not (0 <= bank < self.profile.prg_bank_count):
            raise AddressModelError(
                f"physical bank {bank!r} is outside 0..{self.profile.prg_bank_count - 1}"
            )

    def _validate_record(self, record: AddressRecord) -> None:
        self._validate_bank(record.physical_bank)
        start, end, window = self.profile.bank_window(record.physical_bank)
        if record.window != window:
            raise AddressModelError(
                f"record window {record.window!r} does not match bank {record.physical_bank} window {window!r}"
            )
        if not (start <= record.cpu_address <= end):
            raise AddressModelError(
                f"CPU address ${record.cpu_address:04X} outside bank {record.physical_bank} window "
                f"${start:04X}-${end:04X}"
            )
        if record.bank_offset != record.cpu_address - start:
            raise AddressModelError("bank_offset does not match CPU address minus window base")
        if not (0 <= record.bank_offset < self._bank_size):
            raise AddressModelError("bank_offset outside bank size")
        expected_prg = record.physical_bank * self._bank_size + record.bank_offset
        if record.prg_offset != expected_prg:
            raise AddressModelError("prg_offset does not match bank * bank_size + bank_offset")
        if record.file_offset != self.prg_file_offset + record.prg_offset:
            raise AddressModelError("file_offset does not match prg_file_offset + prg_offset")

    # -- conversions -------------------------------------------------------
    def cpu_to_record(self, bank: int, cpu_address: int) -> AddressRecord:
        self._validate_bank(bank)
        if not (0 <= int(cpu_address) <= 0xFFFF):
            raise AddressModelError(f"CPU address ${cpu_address:X} outside 16-bit range")
        start, end, window = self.profile.bank_window(bank)
        if not (start <= cpu_address <= end):
            raise AddressModelError(
                f"CPU address ${cpu_address:04X} is not mapped to PRG bank {bank} "
                f"(window ${start:04X}-${end:04X})"
            )
        bank_offset = cpu_address - start
        prg_offset = bank * self._bank_size + bank_offset
        record = AddressRecord(
            physical_bank=bank,
            cpu_address=int(cpu_address),
            bank_offset=bank_offset,
            prg_offset=prg_offset,
            file_offset=self.prg_file_offset + prg_offset,
            window=window,
        )
        self._validate_record(record)
        return record

    def bank_offset_to_record(self, bank: int, bank_offset: int) -> AddressRecord:
        self._validate_bank(bank)
        if not (0 <= bank_offset < self._bank_size):
            raise AddressModelError(f"bank offset 0x{bank_offset:X} outside bank size 0x{self._bank_size:X}")
        start, _end, _window = self.profile.bank_window(bank)
        return self.cpu_to_record(bank, start + bank_offset)

    def prg_offset_to_record(self, prg_offset: int) -> AddressRecord:
        if not (0 <= prg_offset < self.prg_size):
            raise AddressModelError(f"PRG offset 0x{prg_offset:X} outside PRG size 0x{self.prg_size:X}")
        bank = prg_offset // self._bank_size
        offset = prg_offset % self._bank_size
        return self.bank_offset_to_record(bank, offset)

    def file_offset_to_record(self, file_offset: int) -> AddressRecord:
        prg_offset = file_offset - self.prg_file_offset
        if not (0 <= prg_offset < self.prg_size):
            raise AddressModelError(
                f"file offset 0x{file_offset:X} is not inside the PRG-ROM region "
                f"(0x{self.prg_file_offset:X}-0x{self.prg_file_offset + self.prg_size - 1:X})"
            )
        return self.prg_offset_to_record(prg_offset)

    def record_from_ghidra(self, space_name: str, offset: int) -> AddressRecord:
        """Convert a Ghidra space-qualified location to a canonical record."""

        name = space_name
        if name.upper() == "RAM":
            if not (self.profile.fixed_window[0] <= offset <= self.profile.fixed_window[1]):
                raise AddressModelError(
                    f"RAM address 0x{offset:04X} is outside the fixed PRG window"
                )
            return self.cpu_to_record(self.profile.fixed_bank, offset)
        if name.lower().startswith("bank"):
            try:
                bank = int(name[4:])
            except ValueError as exc:
                raise AddressModelError(f"Unrecognised overlay space {space_name!r}") from exc
            if bank == self.profile.fixed_bank or not (0 <= bank < self.profile.switchable_bank_count):
                raise AddressModelError(f"Overlay space {name!r} is not a switchable PRG bank overlay")
            return self.cpu_to_record(bank, offset)
        raise AddressModelError(f"Unrecognised Ghidra space {space_name!r}")

    def ghidra_address(self, record: AddressRecord) -> str:
        self._validate_record(record)
        if record.window == "switchable":
            return f"bank{record.physical_bank:02d}:{record.cpu_address:04x}"
        return f"{record.cpu_address:04x}"

    # -- vectors -----------------------------------------------------------
    def vector_slots(self) -> dict[str, AddressRecord]:
        return {
            name: self.cpu_to_record(self.profile.fixed_bank, slot)
            for name, slot in VECTOR_SLOTS.items()
        }

    def vector_slot_file_offsets(self) -> dict[str, int]:
        return {
            name: self.prg_file_offset + (self.profile.fixed_bank * self._bank_size)
            + (slot - self.profile.fixed_window[0])
            for name, slot in VECTOR_SLOTS.items()
        }

    def vector_target(self, name: str, stored_target: int) -> AddressRecord:
        if name not in VECTOR_SLOTS:
            raise AddressModelError(f"Unknown vector {name!r}")
        return self.cpu_to_record(self.profile.fixed_bank, stored_target)

    def prg_bytes(self, prg_rom: bytes, record: AddressRecord, length: int) -> bytes:
        self._validate_record(record)
        start = record.prg_offset
        end = start + length
        if end > len(prg_rom):
            raise AddressModelError("PRG read extends beyond PRG-ROM payload")
        return bytes(prg_rom[start:end])


def build_bank_map(
    rom_meta: dict[str, Any],
    profile: MapperProfile,
    translator: AddressTranslator,
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the ``bank_map.json`` sidecar document."""

    banks = []
    for bank in range(profile.prg_bank_count):
        start, end, window = profile.bank_window(bank)
        bank_file_offset = profile.prg_file_offset + bank * profile.prg_bank_size
        banks.append(
            {
                "physical_bank": bank,
                "role": "fixed" if bank == profile.fixed_bank else "switchable",
                "window": window,
                "cpu_window": [f"0x{start:04X}", f"0x{end:04X}"],
                "bank_size": profile.prg_bank_size,
                "prg_offset": _hex(bank * profile.prg_bank_size, 5),
                "file_offset": _hex(bank_file_offset, 6),
                "overlay_space": f"bank{bank:02d}" if bank != profile.fixed_bank else "RAM (physical fixed bank)",
            }
        )
    slots = translator.vector_slots()
    slot_files = translator.vector_slot_file_offsets()
    vector_slots = []
    for name, record in slots.items():
        entry = {"vector": name, "slot": record.to_dict(), "slot_file_offset": _hex(slot_files[name], 6)}
        vector_slots.append(entry)

    doc: dict[str, Any] = {
        "schema": MODEL_SCHEMA,
        "description": (
            "Canonical mapper-aware address model: every analysed code location retains physical PRG bank, "
            "CPU address, bank-relative offset, PRG-ROM offset and original ROM file offset."
        ),
        "rom": rom_meta,
        "mapper_profile": profile.to_dict(),
        "translation_rules": {
            "switchable_window": (
                "bank_offset = cpu - 0x8000; prg_offset = bank * bank_size + bank_offset; "
                "file_offset = prg_file_offset + prg_offset"
            ),
            "fixed_window": (
                "bank_offset = cpu - 0xC000; prg_offset = fixed_bank * bank_size + bank_offset; "
                "file_offset = prg_file_offset + prg_offset"
            ),
            "prg_offset_to_bank": "bank = prg_offset // bank_size; bank_offset = prg_offset % bank_size",
            "ghidra_overlay_address": "bankNN:xxxx (CPU xxxx); fixed bank remains physical RAM address xxxx",
        },
        "bank_size": profile.prg_bank_size,
        "prg_file_offset": _hex(profile.prg_file_offset, 2),
        "prg_size": profile.prg_bank_size * profile.prg_bank_count,
        "banks": banks,
        "vector_slots": vector_slots,
        "ghidra_overlay_names": [f"bank{b:02d}" for b in profile.switchable_banks],
    }
    if extra:
        doc.update(extra)
    return doc
