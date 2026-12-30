"""Literal fixed-bank $CC16/$CC70 scroll-row tile/attribute builder.

Pure presentation-support helper used by the engine to maintain a read-only
nametable shadow derived from the same ROM data writes the hardware performs.
It never mutates simulation state and has no pygame dependency.
"""
from __future__ import annotations

from typing import Callable


def _read16(read: Callable[[int], int], addr: int) -> int:
    return (read(addr) & 0xFF) | ((read((addr + 1) & 0xFFFF) & 0xFF) << 8)


def _cell_record(read: Callable[[int], int], table: int, ptr: int) -> tuple[int, int]:
    """Map cell byte -> (record pointer, attribute byte rec[16])."""
    m = read(ptr & 0xFFFF) & 0xFF
    rec = _read16(read, (table + 2 * m) & 0xFFFF)
    attr = read((rec + 16) & 0xFFFF) & 0xFF
    return rec, attr


def build_scroll_row(read: Callable[[int], int], *, table: int, ptr: int, ring: int,
                     quad: int, b9: int, ba: int, width: int) -> tuple[bytes, bytes]:
    """Return (32 tile bytes, 8 attribute bytes) for one $CC16 column write.

    Mirrors $CC16-$CD67:
      * 8 cells, each reading map byte at ptr+cell and 16-bit record pointer
        from table + 2*map_byte
      * tile bytes rec[quad*4 + 0..3]
      * attribute byte from $CC70-$CD31 using record byte 16, current row's
        $4F & 3, direction $03B9, mirror $03BA and neighbor map row
        ($22 +/- $4B) when required.
    """
    width &= 0xFF
    ring &= 0xFF
    b9 &= 1
    ba &= 1
    q = quad & 3
    tiles = bytearray(32)
    attrs = bytearray(8)
    cell_ptr = ptr & 0xFFFF
    r3 = ring & 3
    for cell in range(8):
        rec, own = _cell_record(read, table, cell_ptr)
        # Attribute byte ($CC70-$CD31)
        if ba == b9:
            attr = own
        elif b9 == 0:
            if r3 < 2:
                attr = (own >> 4) & 0xFF
            else:
                nb_ptr = (cell_ptr - width) & 0xFFFF
                _, nb = _cell_record(read, table, nb_ptr)
                attr = (((own << 4) & 0xFF) | ((nb >> 4) & 0xFF)) & 0xFF
        else:
            if r3 < 2:
                nb_ptr = (cell_ptr + width) & 0xFFFF
                _, nb = _cell_record(read, table, nb_ptr)
                attr = (((own >> 4) & 0xFF) | ((nb << 4) & 0xFF)) & 0xFF
            else:
                nb_ptr = (cell_ptr - width) & 0xFFFF
                _, nb = _cell_record(read, table, nb_ptr)
                attr = (((own << 4) & 0xFF) | ((nb >> 4) & 0xFF)) & 0xFF
        attrs[cell] = attr
        # Tile bytes rec + quad*4
        base = (rec + q * 4) & 0xFFFF
        o = cell * 4
        tiles[o] = read(base) & 0xFF
        tiles[o + 1] = read((base + 1) & 0xFFFF) & 0xFF
        tiles[o + 2] = read((base + 2) & 0xFFFF) & 0xFF
        tiles[o + 3] = read((base + 3) & 0xFFFF) & 0xFF
        cell_ptr = (cell_ptr + 1) & 0xFFFF
    return bytes(tiles), bytes(attrs)


def apply_row_to_shadow(nt: bytearray, mask: bytearray, ring: int,
                        tiles: bytes, attrs: bytes) -> None:
    """Write one streamed row + attribute row into a 1KB nametable shadow."""
    r = ring & 0x1F
    if r >= 30:
        r %= 30
    off = (r * 32) & 0x3FF
    n = min(32, len(tiles), 0x400 - off)
    nt[off:off + n] = tiles[:n]
    mask[off:off + n] = b"\x01" * n
    aoff = (0x3C0 + (r >> 2) * 8) & 0x3FF
    m = min(8, len(attrs))
    if aoff + m <= 0x400:
        nt[aoff:aoff + m] = attrs[:m]
        mask[aoff:aoff + m] = b"\x01" * m
