"""Fixed-bank ``$FA45/$FA94`` bitstream CHR decoder (Phase 48-51, v0.22.0).

Self-contained, deterministic, dependency-free (stdlib only) implementation of
the fixed-bank T11/T12 bitstream loader established by ROM disassembly:

* ``$FA45`` reads the 18-entry 4-byte table at ``$F9FD-$FA44``
  (``[src_lo, src_hi, addr_unit, bank_region]``), selects PRG bank low nibble,
  programs ``$2006`` with the 14-bit PPU destination ``(region << 12) |
  (addr_unit << 4)`` (all T11 destinations are CHR-RAM ``$0000-$1FFF``), then
  calls ``$FA94``.
* ``$FA94-$FBDB`` consumes a bitstream of 16-byte units and writes bytes
  directly through ``$2007`` using tables ``$FBDC-$FBEE``.  This is a CHR-RAM
  loader, not a nametable compressor.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Sequence

DECODER_VERSION = "game_ir.presentation.fa45/1.0.0"
CHR_RAM_SIZE = 0x2000
FIXED_BANK = 15
T11_TABLE_CPU = 0xF9FD
T11_TABLE_ENTRIES = 18
T11_TABLE_ENTRY_SIZE = 4
FA94_TABLES_CPU = 0xFBDC
FA94_TABLES_LENGTH = 0x13
FA94_SLICE_OFFSETS = {
    "table_a": (0x00, 0x04),
    "table_b": (0x03, 0x07),
    "table_c": (0x06, 0x0A),
    "table_d": (0x0A, 0x0E),
    "table_e": (0x0E, 0x12),
}
SLICE_KEYS = ("table_a", "table_b", "table_c", "table_d", "table_e")


class FA45Error(Exception):
    """Raised for malformed/out-of-range FA45 tables or streams."""


def ppu_address(region: int, addr_unit: int) -> int:
    return (((int(region) & 1) << 12) | ((int(addr_unit) & 0xFF) << 4)) & 0x3FFF


@dataclass(frozen=True)
class FA94Tables:
    raw: bytes
    table_a: tuple[int, ...]
    table_b: tuple[int, ...]
    table_c: tuple[int, ...]
    table_d: tuple[int, ...]
    table_e: tuple[int, ...]


class FA94Decoder:
    """Instruction-faithful translation of fixed-bank ``$FA94-$FBDB``."""

    def __init__(self, stream: bytes, tables: FA94Tables,
                 zero_page: bytes | bytearray | Sequence[int] | None = None) -> None:
        if len(stream) == 0:
            raise FA45Error("FA94 stream is empty")
        self.stream = bytes(stream)
        self.tables = tables
        self.pos = 0
        self.buffer = 0x80
        self.zero_page = bytearray(256)
        if zero_page is not None:
            if len(zero_page) != 256:
                raise FA45Error("zero_page state must be 256 bytes")
            self.zero_page[:] = bytes(zero_page)
        self.unit_count: int | None = None
        self.first_byte: int | None = None
        self.consumed_bytes = 0

    def _read_byte(self) -> int:
        if self.pos >= len(self.stream):
            raise FA45Error(f"FA94 stream exhausted at offset {self.pos}")
        value = self.stream[self.pos]
        self.pos += 1
        return value

    def _fb60(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer == 0:
            value = self._read_byte()
            new_carry = (value >> 7) & 1
            self.buffer = ((value << 1) | carry) & 0xFF
            return new_carry
        return carry

    def _fb65(self) -> int:
        value = self._read_byte()
        new_carry = (value >> 7) & 1
        self.buffer = ((value << 1) | 1) & 0xFF
        return new_carry

    def _fb70(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer == 0:
            value = self._read_byte()
            new_carry = (value >> 7) & 1
            self.buffer = ((value << 1) | carry) & 0xFF
            carry = new_carry
        first = carry
        carry2 = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if self.buffer != 0:
            return (first << 1) | carry2
        value = self._read_byte()
        new_carry = (value >> 7) & 1
        self.buffer = ((value << 1) | carry2) & 0xFF
        return (first << 1) | new_carry

    def _zget(self, base: int, x: int) -> int:
        return self.zero_page[(base + x) & 0xFF]

    def _zset(self, base: int, x: int, value: int) -> None:
        self.zero_page[(base + x) & 0xFF] = value & 0xFF

    def _fb95(self, x: int) -> int:
        index = x & 0x03
        bit = self._fb60()
        if bit == 1:
            return self.tables.table_c[index]
        bit2 = self._fb60()
        return self.tables.table_b[index] if bit2 == 0 else self.tables.table_a[index]

    def _fbab(self, x: int) -> int:
        index = x & 0x03
        value = self._fb95(x)
        self._zset(0x24, x, value)
        if value == 0:
            self._zset(0x28, x, self.tables.table_b[index])
            return self.tables.table_a[index]
        if value < 2:
            self._zset(0x28, x, self.tables.table_d[index])
            return self.tables.table_a[index]
        if value == 2:
            self._zset(0x28, x, self.tables.table_c[index])
            return self.tables.table_e[index]
        self._zset(0x28, x, self.tables.table_c[index])
        return self.tables.table_b[index]

    def _fb95_read(self, x: int) -> int:
        return self._fb95(x)

    def _fbab_apply(self, x: int) -> int:
        return self._fbab(x)

    def _read_control_bit(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if carry == 1:
            if self.buffer != 0:
                return 1
            return self._fb65()
        return 0

    def _init_or_skip_lanes(self) -> None:
        if self._fb60() == 1:
            return
        for x in (3, 2, 1, 0):
            value = self._fb70()
            self._zset(0x20, x, value)
            if value == 0:
                continue
            if value == 1:
                self._zset(0x24, x, self._fb95(x))
            elif value == 2:
                default = self._fbab(x)
                if self._fb60() == 1:
                    self._zset(0x28, x, default)
            else:
                self._zset(0x2C, x, self._fbab(x))

    def _symbol_bit(self) -> int:
        carry = (self.buffer >> 7) & 1
        self.buffer = (self.buffer << 1) & 0xFF
        if carry == 1:
            if self.buffer != 0:
                return 1
            return self._fb65()
        return 0

    def _decode_symbol(self) -> tuple[int, int]:
        value = self._fb70()
        x = value
        b36 = value
        b37 = 2 | (value >> 1)
        while True:
            mode = self._zget(0x20, x)
            if mode != 0:
                c1 = self._symbol_bit()
                if c1 == 1:
                    symbol = x
                elif mode == 1:
                    symbol = self._zget(0x24, x)
                elif mode == 2:
                    c2 = self._symbol_bit()
                    symbol = self._zget(0x24, x) if c2 == 0 else self._zget(0x28, x)
                else:
                    c2 = self._symbol_bit()
                    if c2 == 1:
                        symbol = self._zget(0x24, x)
                    else:
                        c3 = self._symbol_bit()
                        symbol = self._zget(0x28, x) if c3 == 0 else self._zget(0x2C, x)
                x = symbol
            else:
                symbol = x
            a = symbol & 0xFF
            bit0 = a & 1
            a >>= 1
            b36 = ((b36 << 1) | bit0) & 0xFF
            bit1 = a & 1
            carry_out = (b37 >> 7) & 1
            b37 = ((b37 << 1) | bit1) & 0xFF
            if carry_out == 0:
                continue
            return b36, b37

    def decode(self) -> bytes:
        first = self._read_byte()
        self.first_byte = first
        self.buffer = 0x80
        self.unit_count = 256 if first == 0 else first
        self._init_or_skip_lanes()
        out = bytearray()
        last_immediate = 0
        last_buffered = 0
        for unit_index in range(self.unit_count):
            if unit_index > 0:
                self._init_or_skip_lanes()
            buffered = [0] * 8
            for x in range(7, -1, -1):
                if self._read_control_bit() == 0:
                    last_immediate, last_buffered = self._decode_symbol()
                out.append(last_immediate)
                buffered[x] = last_buffered
            for index in range(7, -1, -1):
                out.append(buffered[index])
        self.consumed_bytes = self.pos
        expected = self.unit_count * 16
        if len(out) != expected:
            raise FA45Error(f"FA94 decoded {len(out)} bytes, expected {expected}")
        return bytes(out)


@dataclass(frozen=True)
class FA45Record:
    index: int
    source_bank: int
    source_cpu: int
    addr_unit: int
    bank_region: int
    destination_ppu: int
    decoded: bytes
    consumed_bytes: int
    unit_count: int
    stream_bytes: bytes
    stream_sha256: str
    decoded_sha256: str
    destination_end: int
    source_cpu_end: int
    decoder_version: str = DECODER_VERSION

    def as_metadata(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "source_bank": self.source_bank,
            "source_cpu": f"${self.source_cpu:04X}",
            "source_cpu_end": f"${self.source_cpu_end:04X}",
            "addr_unit": self.addr_unit,
            "bank_region": self.bank_region,
            "destination_ppu": self.destination_ppu,
            "destination_ppu_hex": f"${self.destination_ppu:04X}",
            "destination_end": self.destination_end,
            "decoded_length": len(self.decoded),
            "consumed_bytes": self.consumed_bytes,
            "unit_count": self.unit_count,
            "stream_sha256": self.stream_sha256,
            "decoded_sha256": self.decoded_sha256,
            "decoder_version": self.decoder_version,
            "output_is_chr_ram": self.destination_ppu < CHR_RAM_SIZE,
        }


def parse_t11_table_from_reader(read_fixed: Callable[[int], int]) -> list[dict[str, int]]:
    entries: list[dict[str, int]] = []
    for index in range(T11_TABLE_ENTRIES):
        base = T11_TABLE_CPU + index * T11_TABLE_ENTRY_SIZE
        raw = [int(read_fixed(base + k)) & 0xFF for k in range(T11_TABLE_ENTRY_SIZE)]
        src_lo, src_hi, addr_unit, bank_region = raw
        region = (bank_region >> 7) & 0x01
        entries.append({
            "index": index, "source_cpu": src_lo | (src_hi << 8),
            "addr_unit": addr_unit, "bank_region": bank_region,
            "bank": bank_region & 0x0F, "region": region,
            "destination_ppu": ppu_address(region, addr_unit),
            "table_cpu_address": base,
        })
    return entries


def parse_fa94_tables_from_reader(read_fixed: Callable[[int], int]) -> FA94Tables:
    raw = bytes(int(read_fixed(FA94_TABLES_CPU + k)) & 0xFF for k in range(FA94_TABLES_LENGTH))
    slices = {name: tuple(raw[start:end]) for name, (start, end) in FA94_SLICE_OFFSETS.items()}
    if any(len(slices[name]) != 4 for name in SLICE_KEYS):
        raise FA45Error("FA94 prefix table slice malformed")
    return FA94Tables(raw=raw, table_a=slices["table_a"], table_b=slices["table_b"],
                      table_c=slices["table_c"], table_d=slices["table_d"],
                      table_e=slices["table_e"])


def decode_fa45(read_fixed: Callable[[int], int],
                read_bank: Callable[[int, int], int], index: int) -> FA45Record:
    table = parse_t11_table_from_reader(read_fixed)
    if not 0 <= index < len(table):
        raise FA45Error(f"FA45 index {index} out of range 0..{len(table) - 1}")
    entry = table[index]
    source_bank = entry["bank"]
    source_cpu = entry["source_cpu"]
    if not 0x8000 <= source_cpu < 0xC000:
        raise FA45Error(f"FA45({index}) source ${source_cpu:04X} outside switchable window")
    limit = 0xC000 - source_cpu
    stream = bytes(int(read_bank(source_bank, source_cpu + k)) & 0xFF for k in range(limit))
    try:
        tables = parse_fa94_tables_from_reader(read_fixed)
        decoder = FA94Decoder(stream, tables)
        decoded = decoder.decode()
    except FA45Error as exc:
        raise FA45Error(f"FA45({index}) decode failed: {exc}") from exc
    consumed = int(decoder.consumed_bytes)
    if consumed <= 0 or consumed > limit:
        raise FA45Error(f"FA45({index}) consumed {consumed} outside source bounds 1..{limit}")
    dst = int(entry["destination_ppu"])
    if dst < 0 or dst >= CHR_RAM_SIZE:
        raise FA45Error(f"FA45({index}) destination ${dst:04X} outside CHR-RAM")
    if dst + len(decoded) > CHR_RAM_SIZE:
        raise FA45Error(f"FA45({index}) output ${dst:04X}+{len(decoded)} exceeds CHR-RAM")
    if len(decoded) != int(decoder.unit_count) * 16:
        raise FA45Error(f"FA45({index}) output length invariant violated")
    return FA45Record(
        index=index, source_bank=source_bank, source_cpu=source_cpu,
        addr_unit=int(entry["addr_unit"]), bank_region=int(entry["bank_region"]),
        destination_ppu=dst, decoded=bytes(decoded), consumed_bytes=consumed,
        unit_count=int(decoder.unit_count), stream_bytes=stream[:consumed],
        stream_sha256=hashlib.sha256(stream[:consumed]).hexdigest(),
        decoded_sha256=hashlib.sha256(bytes(decoded)).hexdigest(),
        destination_end=dst + len(decoded) - 1, source_cpu_end=source_cpu + consumed - 1)
