"""ROM-derived $D51E/$D521 metasprite and $D7BF single-sprite OAM compositor (v0.22.0).

All functions are pure/read-only: they take a caller-provided byte reader for the
metasprite descriptor table and produce shadow OAM ($0200-$02FF) records exactly
as the fixed-bank routines do.  No simulation state is mutated.

Descriptor format (fixed $D51E-$D63A, $D63E-$D7BE):
  table_ptr -> u16le pointer per metasprite index
  descriptor:
    byte 0: strip count ($41)
    each strip:
      byte k: flags/attr
        bit7: Y step -8 (else +8)
        bit6: X step -8 (else +8)
        bit5: explicit x/y offset bytes follow (x, y)
        bit4: inline 1x1/2x2 tile block (bit3 selects 2x2 sequential tiles)
              else external tile table pointer lo/hi; first byte = width_hi<<4|height_lo,
              followed by tile indices
        bit2: add $90 register to attribute
        bits1..0: palette, bits7..6: flip flags retained in attr base
"""
from __future__ import annotations
from typing import Any, Callable


class OAMShadow:
    def __init__(self, cursor: int = 0x48) -> None:
        self.data = bytearray(256)
        self.cursor = cursor & 0xFF
        self.writes: list[dict[str, int]] = []

    def record(self, y: int, tile: int, attr: int, x: int) -> None:
        c = self.cursor
        if c == 0:
            return
        if c + 3 < 256:
            self.data[c] = y & 0xFF
            self.data[c + 1] = tile & 0xFF
            self.data[c + 2] = attr & 0xFF
            self.data[c + 3] = x & 0xFF
            self.writes.append({"slot": c // 4, "y": y & 0xFF, "tile": tile & 0xFF,
                                "attr": attr & 0xFF, "x": x & 0xFF})
        # $D7BF: TXA; CLC; ADC #4; STA $15 (no wrap guard on advance)
        self.cursor = (c + 4) & 0xFF

    def draw_single(self, a: int, x: int, y: int, attr: int = 0) -> None:
        """$D7BF single 8x8 sprite: A=tile, X=x, Y=y, $32=attr."""
        self.record(y, a, attr, x)

    def draw_metasprite(self, index: int, x: int, y: int, table_ptr: int, read: Callable[[int], int],
                        *, flipped: bool = False, attr_offset_reg: int = 0) -> None:
        """$D521 (flipped=False) / $D51E (flipped=True) metasprite drawer."""
        idx = index & 0xFF
        p_lo = read(table_ptr + 2 * idx) & 0xFF
        p_hi = read(table_ptr + 2 * idx + 1) & 0xFF
        desc = (p_hi << 8) | p_lo
        strip_count = read(desc) & 0xFF
        yidx = 1  # descriptor cursor Y starts at 1 for first strip ($537 LDY #0; INC)
        # $3D = flipped flag (from D51E SEC path), base X/Y = $3E/$3F
        for _ in range(strip_count):
            flags = read(desc + yidx) & 0xFF
            yidx += 1
            # $3B attr = flags & $C3; bit2 adds $90
            attr = flags & 0xC3
            if flags & 0x04:
                attr = (attr + attr_offset_reg) & 0xFF
            # step values from bits 7,6 (tested by successive ASL $32)
            step_y = 0xF8 if (flags & 0x80) else 0x08
            step_x = 0xF8 if (flags & 0x40) else 0x08
            # bit5: explicit base x/y offsets
            if flags & 0x20:
                off_x = read(desc + yidx) & 0xFF
                yidx += 1
                off_y = read(desc + yidx) & 0xFF
                yidx += 1
            else:
                off_x = 0
                off_y = 0
            # tile table setup (bit4 inline)
            if flags & 0x10:
                base_tile = read(desc + yidx) & 0xFF
                yidx += 1
                if flags & 0x08:
                    tiles = [base_tile, (base_tile + 1) & 0xFF,
                             (base_tile + 2) & 0xFF, (base_tile + 3) & 0xFF]  # $23..$25 = orig+1..+3
                    width = height = 2
                else:
                    tiles = [base_tile]
                    width = height = 1
                tile_pos = 0
            else:
                lo = read(desc + yidx) & 0xFF
                yidx += 1
                hi = read(desc + yidx) & 0xFF
                yidx += 1
                tptr = (hi << 8) | lo
                dim = read(tptr) & 0xFF
                width = (dim >> 4) & 0x0F
                height = dim & 0x0F
                tiles = [read(tptr + 1 + k) & 0xFF for k in range(max(1, width * height))]
                tile_pos = 0
            # flip transformations
            if flipped:
                attr = (attr ^ 0x40) & 0xFF
                step_x = (-step_x) & 0xFF
            # negative step offsets (16-bit style)
            xoff = off_x
            yoff = off_y
            if step_x & 0x80:
                xoff = (step_x - xoff) & 0xFF
            if step_y & 0x80:
                yoff = (step_y - yoff) & 0xFF
            cur_x = (x + xoff) & 0xFF
            cur_y = (y + yoff) & 0xFF
            row_y = cur_y
            tpos = tile_pos
            for _ry in range(height):
                px = cur_x
                for _rx in range(width):
                    tile = tiles[tpos] if tpos < len(tiles) else 0
                    tpos += 1
                    self.record(row_y, tile, attr, px)
                    if self.cursor == 0:
                        return
                    px = (px + step_x) & 0xFF
                row_y = (row_y + step_y) & 0xFF
            # next strip begins immediately after this strip's payload
        return


def compose_f004_oam(vars_: dict[str, Any], read_bank10: Callable[[int], int], *,
                     cursor: int = 0x48) -> OAMShadow:
    """Replay the F004 continue-path frame draw ($A7C3-$A8A7) into shadow OAM."""
    oam = OAMShadow(cursor)
    table = 0xA8BA
    lives = int(vars_.get("player.life_count", 0)) & 0xFF
    c60 = int(vars_.get("mg.c60", 0)) & 0xFF
    anim_tick = int(vars_.get("secret.anim_tick", 0)) & 0xFF
    popup_value = int(vars_.get("secret.popup_value", 0)) & 0xFF

    def d521(a: int, x: int, y: int) -> None:
        oam.draw_metasprite(a, x, y, table, read_bank10)

    # $A7C3: first text/metasprite
    if lives == 1:
        d521(0x09, 0x63, c60)
    else:
        d521(0x0A, 0x60, c60)
    # $A7D9
    if lives == 1:
        d521(0x0B, 0x60, (c60 - 0x14) & 0xFF)
    else:
        d521(0x08, 0x61, (c60 - 0x14) & 0xFF)
    # $A7F2 (drawn only when lives != 1)
    if lives != 1:
        digit = lives if lives < 10 else 9
        d521((digit + 0x0A) & 0xFF, 0x78, (c60 - 0x28) & 0xFF)

    # $A82E: star + popup digits + tile 0x14
    star = read_bank10(0xFCB6 + (anim_tick >> 2)) & 0xFF
    oam.draw_single(star, 0x6A, 0x7A, 0)
    pos_x = 0x84
    seen_nonzero = False

    def draw_digit(d: int) -> None:
        nonlocal pos_x, seen_nonzero
        oam.draw_single((0x24 + d) & 0xFF, pos_x, 0x7A, 0)
        pos_x = (pos_x + 8) & 0xFF
        if d:
            seen_nonzero = True

    v = popup_value
    h = v // 100
    v %= 100
    if h != 0:
        draw_digit(h)
    if v >= 10 or seen_nonzero:
        draw_digit(v // 10)
    draw_digit(v % 10)
    d521(0x14, 0x70, 0x8C)
    return oam
