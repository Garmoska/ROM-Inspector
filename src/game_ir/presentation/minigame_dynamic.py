"""Dynamic per-frame ROM-derived rendering for the mini-game banks (v0.22).

Consumes the engine's read-only ``presentation_snapshot()`` (authoritative RAM
copy + queued/committed nametable shadow) and the Game IR v0.22 ROM windows.
All composition here is presentation-only: no simulation state is mutated.

Frame raster matches the shared bank-8 HUD raster used by the mini-games:
  * PPU scanlines 8..191  : playfield background + sprites (256x240 PPU crop)
  * scanline 192          : playfield backdrop
  * scanlines 193..195    : forced blank (0x0D)
  * scanlines 196..227    : HUD nametable rows 25..28 (bank-8 HUD palette)
  * scanlines 205..220    : HUD sprite window (behind-background icons)
  * scanlines 228..231    : forced blank (0x0D)
Canvas is 256x224 covering PPU scanlines 8..231.
"""
from __future__ import annotations

from typing import Any

from .minigame_presentation import PPUReplay, d98b
from .minigame_oam import OAMShadow
from .renderer_v15 import (
    _ZERO_PATTERN,
    _pattern_color_rows,
    _pattern_for,
    _sprite_pixels,
    _tile_render,
)
from ..systems.render import RenderedFrame
from ..runtime.rom_constants_mg import B10_ENTITY_ANIM_883B


HUD_PALETTE = (0x0D, 0x06, 0x16, 0x26, 0x0D, 0x29, 0x19, 0x26)

# Bank 9 sprite/animation small tables live in the unmapped loader-code window
# ($8000-$8F73, not part of the IR v0.22 ROM table).  Values are transcribed
# from the verified ROM disassembly (bank 9 $896C/$89FF/$8A0F).
BANK9_OBSTACLE_TILES = bytes([
    0x00, 0x01, 0x02, 0x02, 0x03, 0x00, 0x03, 0x02, 0x02, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
])
BANK9_SPIDER_Y = bytes([
    0x00, 0xFE, 0xFC, 0xFB, 0xFA, 0xF9, 0xF8, 0xF8,
    0xF8, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFE, 0x00,
])
BANK9_PROJECTILE_Y = bytes([
    0xFC, 0xFA, 0xF8, 0xF6, 0xF5, 0xF3, 0xF2, 0xF1, 0xF0, 0xEF, 0xEE,
    0xED, 0xED, 0xEC, 0xEC, 0xEC, 0xEB, 0xEB, 0xEB, 0xEC, 0xEC, 0xED,
    0xED, 0xEE, 0xEE, 0xEF, 0xF0, 0xF1, 0xF2, 0xF4, 0xF5, 0xF7, 0xF8,
    0xFA, 0xFC, 0xFE, 0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0D, 0x10,
])


class DynamicMinigamePresenter:
    def __init__(self, model: Any) -> None:
        self.model = model
        self.ir = model.ir
        self.res = model.res
        self._tables: dict[str, bytes] = {}
        self._base_cache: dict[int, PPUReplay] = {}
        self._base_nt_ready: dict[int, tuple[bytes, bytes]] = {}
        self._pattern_cache: dict = {}
        self._row_cache: dict = {}
        self._tile_cache: dict = {}
        self._sprite_cache: dict = {}
        self._chr_cache: dict = {}
        self._fixed = self._table("table.fixed_bank_romdata")
        self._bank_tables = self._load_bank_tables()

    # -- ROM tables -----------------------------------------------------
    def _table(self, tid: str) -> bytes:
        if tid not in self._tables:
            try:
                self._tables[tid] = bytes(self.res.table_values(tid))
            except Exception:
                self._tables[tid] = b""
        return self._tables[tid]

    def _load_bank_tables(self) -> dict[int, tuple[int, bytes, int, bytes]]:
        out: dict[int, tuple[int, bytes, int, bytes]] = {}

        def add(bank: int, tid: str, base: int) -> tuple[int, bytes]:
            data = self._table(tid)
            return base, data

        b9 = add(9, "table.mg_bank9_romdata", 0x8F74)
        out[9] = (b9[0], b9[1], 0, b"")
        b10 = add(10, "table.mg_bank10_romdata", 0x8F4D)
        out[10] = (b10[0], b10[1], 0, b"")
        b11 = add(11, "table.mg_bank11_romdata", 0x8000)
        out[11] = (b11[0], b11[1], 0, b"")
        l13 = add(13, "table.mg_bank13_low_romdata", 0x8000)
        h13 = add(13, "table.mg_bank13_romdata", 0x8D0F)
        out[13] = (l13[0], l13[1], h13[0], h13[1])
        l14 = add(14, "table.mg_bank14_low_romdata", 0x8000)
        h14 = add(14, "table.mg_bank14_romdata", 0x99A6)
        out[14] = (l14[0], l14[1], h14[0], h14[1])
        return out

    def fixed_read(self, addr: int) -> int:
        off = (addr & 0xFFFF) - 0xC000
        return self._fixed[off] if 0 <= off < len(self._fixed) else 0

    def bank_read(self, bank: int) -> Any:
        lb, ld, hb, hd = self._bank_tables.get(int(bank), (0, b"", 0, b""))

        def rd(addr: int) -> int:
            a = addr & 0xFFFF
            if ld:
                o = a - lb
                if 0 <= o < len(ld):
                    return ld[o]
            if hd:
                o = a - hb
                if 0 <= o < len(hd):
                    return hd[o]
            return 0
        return rd

    def combined_read(self, bank: int) -> Any:
        br = self.bank_read(bank)
        fr = self.fixed_read

        def rd(addr: int) -> int:
            a = addr & 0xFFFF
            return fr(a) if a >= 0xC000 else br(a)
        return rd

    def read16(self, rd: Any, addr: int) -> int:
        return (rd(addr) & 0xFF) | ((rd((addr + 1) & 0xFFFF) & 0xFF) << 8)

    # -- base entry PPU state -------------------------------------------
    def base_ppu(self, bank: int) -> PPUReplay:
        b = int(bank) & 0xFF
        base = self._base_cache.get(b)
        if base is not None:
            return base
        ppu = PPUReplay()
        # Shared persistent HUD nametable rows 24..28 + attributes (loaded at
        # game initialisation by fixed $C19F and inherited by all mini-games).
        d98b(ppu, self.fixed_read, 0xD245)
        self.model.replay_entry(b, ppu)
        self._base_cache[b] = ppu
        return ppu

    def _palette_stream_first(self, bank: int) -> int | None:
        rec = self.model._recipes.get(str(bank)) or []
        rd = self.model._bank_reader(bank)
        for op in rec:
            if op.startswith("DF2C:"):
                ptr = int(op.split(":")[1], 16)
                if rd(ptr) == 0xBF and rd((ptr + 1) & 0xFFFF) == 0x00:
                    return rd(ptr + 2) & 0xFF
        return None

    # -- OAM composition ------------------------------------------------
    def compose_oam(self, bank: int, snap: dict[str, Any], vars_: dict[str, int],
                    base: PPUReplay) -> bytes:
        ram = snap.get("ram") or {}
        frame = int(ram.get(0x0048, vars_.get("frame", 0))) & 0xFF
        oam = bytearray(b"\xFF" * 256)
        if bank == 10:
            self._hud_oam_bank10(oam, ram, frame)
            self._dynamic_oam_bank10(oam, ram, snap, frame)
        else:
            if bank == 9:
                self._hud_oam_bank9(oam, ram, frame)
            else:
                self._hud_oam_common(oam, ram, frame, bank)
            if bank == 9:
                self._dynamic_oam_bank9(oam, ram, snap, frame)
            elif bank == 11:
                self._dynamic_oam_bank11(oam, ram, snap, frame)
            elif bank == 13:
                self._dynamic_oam_bank13(oam, ram, snap, frame)
            elif bank == 14:
                self._dynamic_oam_bank14(oam, ram, snap, frame)
        return bytes(oam)

    # -- shared HUD OAM (fixed $F229/$F272) -----------------------------
    def _hud_oam_bank14(self, oam: bytearray, ram: dict[int, int], frame: int) -> None:
        def w(slot: int, y: int, tile: int, attr: int, x: int) -> None:
            o = (slot & 63) * 4
            oam[o] = y & 0xFF
            oam[o + 1] = tile & 0xFF
            oam[o + 2] = attr & 0xFF
            oam[o + 3] = x & 0xFF
        br = self.bank_read(14)
        # F229 base
        table = b"\x5b\x5c\x5d\x5e\x5f\x60\x61\x5b"
        x = 0x60
        for i in range(8):
            w(1 + i, 0xCC, table[i], 0x20, x)
            w(9 + i, 0xD4, 0x5A, 0x20, x)
            x = (x + 8) & 0xFF
        w(9, 0xD4, 0x5B, 0x20, 0x60)
        # Bank14 $910C custom HUD row: slots 1..8 tiles $9104..$910B, x 100...
        x = 0x64
        for i in range(8):
            w(1 + i, 0xCC, br(0x9104 + i), 0x20, x)
            x = (x + 8) & 0xFF
        w(0, 0xBE, 0x00, 0x02, 0x00)
        w(17, 0x00, 0x00, 0x20, 0x00)
        c9b = int(ram.get(0x009B, 0)) & 0xFF
        if c9b < 0x28 and (frame & 0x0F) == 0:
            for slot in range(2, 18):
                oam[slot * 4 + 2] ^= 0x01
        v = (c9b >> 2) & 0xFF
        for slot in range(10, 17):
            o = slot * 4 + 3
            if not (v & 0x80):
                v = (v - 8) & 0xFF
            oam[o] = (v + 0x68) & 0xFF

    def _hud_oam_bank13(self, oam: bytearray, ram: dict[int, int], frame: int) -> None:
        def w(slot: int, y: int, tile: int, attr: int, x: int) -> None:
            o = (slot & 63) * 4
            oam[o] = y & 0xFF
            oam[o + 1] = tile & 0xFF
            oam[o + 2] = attr & 0xFF
            oam[o + 3] = x & 0xFF
        # Bank13: fixed F229 layout (no F272 update in this bank), slot0 tile09.
        table = b"\x5b\x5c\x5d\x5e\x5f\x60\x61\x5b"
        x = 0x60
        for i in range(8):
            w(1 + i, 0xCC, table[i], 0x20, x)
            w(9 + i, 0xD4, 0x5A, 0x20, x)
            x = (x + 8) & 0xFF
        w(9, 0xD4, 0x5B, 0x20, 0x60)
        w(0, 0xBE, 0x09, 0x00, 0x00)
        w(17, 0x00, 0x00, 0x20, 0x00)

    def _hud_oam_bank11(self, oam: bytearray, ram: dict[int, int], frame: int) -> None:
        def w(slot: int, y: int, tile: int, attr: int, x: int) -> None:
            o = (slot & 63) * 4
            oam[o] = y & 0xFF
            oam[o + 1] = tile & 0xFF
            oam[o + 2] = attr & 0xFF
            oam[o + 3] = x & 0xFF
        br = self.bank_read(11)
        # Bank11 $8027 F229 + $802A-$8065 custom HUD slots 1..16.
        x = 0x64
        for i in range(8):
            tile1 = br(0x9053 + i)
            w(1 + i, 0xCC, tile1, 0x21, x)
            tile2 = 0x98 if i < 4 else 0xF6
            w(9 + i, 0xD4, tile2, 0x21, (x - 4) & 0xFF)
            x = (x + 8) & 0xFF
        w(0, 0xBF, 0x66, 0x20, 0x00)
        w(17, 0x00, 0x00, 0x20, 0x00)

    def _hud_oam_bank9(self, oam: bytearray, ram: dict[int, int], frame: int) -> None:
        def w(slot: int, y: int, tile: int, attr: int, x: int) -> None:
            o = (slot & 63) * 4
            oam[o] = y & 0xFF
            oam[o + 1] = tile & 0xFF
            oam[o + 2] = attr & 0xFF
            oam[o + 3] = x & 0xFF
        br = self.bank_read(9)
        # $F229 base: slots 1..8 tiles $F26A, slots 9..16 tile $5A.
        table = b"\x5b\x5c\x5d\x5e\x5f\x60\x61\x5b"
        x = 0x60
        for i in range(8):
            w(1 + i, 0xCC, table[i], 0x20, x)
            w(9 + i, 0xD4, 0x5A, 0x20, x)
            x = (x + 8) & 0xFF
        w(9, 0xD4, 0x5B, 0x20, 0x60)
        # $8D3B custom front row tiles from table $9502, x = $64 + 8*i.
        for i in range(8):
            w(1 + i, 0xCC, br(0x9502 + i), 0x20, (0x64 + 8 * i) & 0xFF)
        # fixed $F272 lower-row x update from $9B ($60.. when meter empty).
        c9b = int(ram.get(0x009B, 0)) & 0xFF
        v = (c9b >> 2) & 0xFF
        for slot in range(10, 17):
            if not (v & 0x80):
                v = (v - 8) & 0xFF
            oam[slot * 4 + 3] = (v + 0x68) & 0xFF
        # Bank9 play blink routine $8447: slots 2..16 attrs toggle on frame&$0F==0
        # unless meter is in the steady band $10..$A0.
        if (frame & 0x0F) == 0 and (c9b < 0x10 or c9b >= 0xA0):
            for slot in range(2, 17):
                oam[slot * 4 + 2] ^= 0x01
        w(0, 0xBE, 0x8B, 0x20, 0x00)
        # slot17 starts zero in bank9 captures
        oam[17 * 4:18 * 4] = b"\x00" * 4

    def _hud_oam_common(self, oam: bytearray, ram: dict[int, int], frame: int,
                        bank: int) -> None:
        if bank == 14:
            self._hud_oam_bank14(oam, ram, frame)
            return
        if bank == 13:
            self._hud_oam_bank13(oam, ram, frame)
            return
        if bank == 11:
            self._hud_oam_bank11(oam, ram, frame)
            return
        def w(slot: int, y: int, tile: int, attr: int, x: int) -> None:
            o = (slot & 63) * 4
            oam[o] = y & 0xFF
            oam[o + 1] = tile & 0xFF
            oam[o + 2] = attr & 0xFF
            oam[o + 3] = x & 0xFF

        # F229 initial top/bottom rows.
        table = b"\x5b\x5c\x5d\x5e\x5f\x60\x61\x5b"
        x = 0x60
        for i in range(8):
            w(1 + i, 0xCC, table[i], 0x20, x)
            w(9 + i, 0xD4, 0x5A, 0x20, x)
            x = (x + 8) & 0xFF
        w(9, 0xD4, 0x5B, 0x20, 0x60)
        # slot 0 marker sprite and slot 17 residue
        w(0, 0xBE, 0x00, 0x02, 0x00)
        w(17, 0x00, 0x00, 0x20, 0x00)
        # F272: health icon blink / lower row x positions from $9B
        c9b = int(ram.get(0x009B, 0)) & 0xFF
        if c9b < 0x28 and (frame & 0x0F) == 0:
            for slot in range(2, 18):
                oam[slot * 4 + 2] ^= 0x01
        v = (c9b >> 2) & 0xFF
        for slot in range(10, 17):
            o = slot * 4 + 3
            if not (v & 0x80):
                v = (v - 8) & 0xFF
            oam[o] = (v + 0x68) & 0xFF

    def _hud_oam_bank10(self, oam: bytearray, ram: dict[int, int], frame: int) -> None:
        self._hud_oam_common(oam, ram, frame, 10)

    # -- bank 10 dynamic OAM ($88BB/$88D5/$8926/$8997/$8A11 + stars) ----
    def _dynamic_oam_bank10(self, oam: bytearray, ram: dict[int, int],
                            snap: dict[str, Any], frame: int) -> None:
        br = self.bank_read(10)
        fr = self.fixed_read
        read = self.combined_read(10)
        sh = OAMShadow(0x48)

        # Hidden stars ($8E5C) are drawn at the top of even play frames and
        # at the bottom of odd frames; during intro phase 4 every frame.
        phase = (snap.get("bank_phases") or {}).get(10, "")
        even = (frame & 1) == 0
        # In play/death/ending: top scan on even frame, bottom on odd.
        def draw_stars() -> None:
            mc = ram.get(0x004E, 0) & 0xFF
            fine = ram.get(0x000F, 0) & 0xFF
            b8 = ram.get(0x03B8, 0) & 0xFF
            coord = (((((mc << 2) + (b8 & 3)) & 0xFFFF) << 3) + (fine & 7)) & 0xFFFF
            anim = ram.get(0x0773, 0) & 0xFF
            tile = fr(0xFCB6 + (anim >> 2))
            for i in range(10):
                idx = 0xD2 + i
                grp = fr(0xC200 + idx)
                mask = fr(0xF918 + (idx & 7))
                if (ram.get(0x074F + grp, 0) & mask) == 0:
                    continue
                rec = 0x8F4D + 3 * i
                coord_rec = (br(rec) | (br(rec + 1) << 8)) & 0xFFFF
                diff = coord_rec - coord
                if 0 <= diff <= 0xFF:
                    sh.draw_single(tile, br(rec + 2), diff & 0xFF, 0)

        def draw_player() -> None:
            if (ram.get(0x00A3, 0) & 0xFF) < 4:
                return
            a1 = ram.get(0x00A1, 0) & 0xFF
            a2 = ram.get(0x00A2, 0) & 0xFF
            a3 = ram.get(0x00A3, 0) & 0xFF
            a5 = ram.get(0x00A5, 0) & 0xFF
            b5 = ram.get(0x00B5, 0) & 0xFF
            cc = ram.get(0x03CC, 0) & 0xFF
            ba = int(snap.get("anim_flip", 0)) & 0xFF
            pt = 0xE383
            if cc != 0 and a5 >= 0x15:
                sh.draw_metasprite(0x2E + (fr(0xC200 + frame) & 3), a2, a3, pt, read)
            if a1 < 2:
                sh.draw_metasprite((frame >> 3) & 1, a2, a3, pt, read)
                y = (a3 + (1 if (fr(0xC200 + frame) & 1) else 0)) & 0xFF
                sh.draw_metasprite((2 + b5) & 0xFF, a2, y, pt, read)
            else:
                idx = a1
                if 0x13 <= a1 < 0x18 and b5 >= 4:
                    idx = (a1 + 5) & 0xFF
                sh.draw_metasprite(idx, a2, a3, pt, read, flipped=bool(ba & 0x80))
                if a1 == 0x33:
                    sh.draw_metasprite((2 + b5) & 0xFF, a2, (a3 + 4) & 0xFF, pt, read)

        et = 0xA350

        def edraw(a: int, x: int, y: int) -> None:
            sh.draw_metasprite(a, x, y, et, read)

        def draw_8a11() -> None:
            for i in range(5):
                rec = 0x0533 + 4 * i
                x = ram.get(rec, 0) & 0xFF
                y = ram.get(rec + 1, 0) & 0xFF
                st = ram.get(rec + 3, 0) & 0xFF
                if x == 0:
                    continue
                if y == 0 and st == 0:
                    continue
                if st == 0:
                    sh.draw_single(0x73, (x - 4) & 0xFF, (y - 8) & 0xFF, 0x23)
                else:
                    edraw((st + 6) & 0xFF, x, y)

        def draw_8997() -> None:
            for i in range(3):
                rec = 0x0527 + 4 * i
                x = ram.get(rec, 0) & 0xFF
                y = ram.get(rec + 1, 0) & 0xFF
                st = ram.get(rec + 3, 0) & 0xFF
                if x == 0:
                    continue
                if y == 0 and st == 0 and (frame & 7) == 0:
                    continue
                idx = ((frame & 7) >> 2) if st == 0 else (st + 5) & 0xFF
                edraw(idx, x, y)

        def draw_8926() -> None:
            for i in range(3):
                rec = 0x051B + 4 * i
                x = ram.get(rec, 0) & 0xFF
                y = ram.get(rec + 1, 0) & 0xFF
                st = ram.get(rec + 3, 0) & 0xFF
                if x == 0:
                    continue
                if y == 0 and st == 0 and (frame & 7) == 0:
                    continue
                idx = (2 + ((frame & 7) >> 2)) if st == 0 else (st + 5) & 0xFF
                edraw(idx, x, y)

        def draw_88d5() -> None:
            x = ram.get(0x0517, 0) & 0xFF
            if x == 0:
                return
            y = ram.get(0x0518, 0) & 0xFF
            st = ram.get(0x051A, 0) & 0xFF
            if st != 0:
                edraw((st + 5) & 0xFF, x, y)
            else:
                if y == 0 and (frame & 7) == 0:
                    return
                edraw((4 + ((frame & 7) >> 2)) & 0xFF, x, y)

        def draw_entities() -> None:
            if frame & 1:
                draw_88d5()
                draw_8926()
                draw_8997()
                draw_8a11()
            else:
                draw_8a11()
                draw_8997()
                draw_8926()
                draw_88d5()

        if phase in ("intro_scroll",):
            # phase4 loops: star scan, then $85CA (player/entities)
            draw_stars()
            draw_player()
            draw_entities()
        elif phase in ("ct_main", "ct_seq", "play", "death", "ending"):
            if even:
                draw_stars()
            draw_player()
            # 8D48 cutscene draws player only; play draws entity array too
            if phase in ("play", "death", "ending"):
                draw_entities()
            if phase in ("play",) and not even:
                draw_stars()
        else:
            draw_player()

        # $8750 attribute priority pass: when map_col < $30, set OAM attr bit5
        # from slot 26/27 onward to behind-background.
        mc = ram.get(0x004E, 0) & 0xFF
        if mc < 0x30:
            start = 0x6C if (ram.get(0x00A5, 0) & 0xFF) == 0 else 0x68
            for o in range(start, 0x100, 4):
                oam[o] = oam[o] | 0x20

        # commit dynamic shadow into full OAM (cursor area 0x48..)
        data = sh.data
        for i in range(0x48, 0x100):
            oam[i] = data[i]

    # -- bank 9 (mine cart / Spider) ------------------------------------
    def _dynamic_oam_bank9(self, oam, ram, snap, frame):
        br = self.bank_read(9)
        fr = self.fixed_read
        read = self.combined_read(9)
        sh = OAMShadow(0x48)
        T = 0x950A
        phase = (snap.get("bank_phases") or {}).get(9, "")
        A2 = int(ram.get(0x00A2, 0)) & 0xFF
        A3 = int(ram.get(0x00A3, 0)) & 0xFF

        # Read-only projection of $FC9E LFSR for entity animation selection.
        rs = snap.get("rng_state") or (0, 0, 0)
        rng_state = [int(rs[0]) & 0xFF, int(rs[1]) & 0xFF, int(rs[2]) & 0xFF]

        def rng_next() -> int:
            a, b, c = rng_state
            a1 = (a - 1) & 0xFF
            carry = 1 if a >= 1 else 0
            t = a1 ^ b
            a2 = ((t << 1) | carry) & 0xFF
            carry2 = (t >> 7) & 1
            c2 = ((carry2 << 7) | (c >> 1)) & 0xFF
            carry3 = c & 1
            u = a2 ^ 0xFF
            a3 = ((u << 1) | carry3) & 0xFF
            b2 = (a3 ^ 0x30 ^ b) & 0xFF
            rng_state[0], rng_state[1], rng_state[2] = a2, b2, c2
            return (b2 ^ c2) & 0xFF

        def d521(idx: int, x: int, y: int, *, flip: bool = False) -> None:
            sh.draw_metasprite(idx & 0xFF, x & 0xFF, y & 0xFF, T, read,
                               flipped=flip)

        def draw_player() -> None:
            if A3 < 4:
                return
            a1 = int(ram.get(0x00A1, 0)) & 0xFF
            a5 = int(ram.get(0x00A5, 0)) & 0xFF
            b5 = int(ram.get(0x00B5, 0)) & 0xFF
            cc = int(ram.get(0x03CC, 0)) & 0xFF
            ba = int(snap.get("anim_flip", 0)) & 0xFF
            pt = 0xE383
            if cc != 0 and a5 >= 0x15:
                sh.draw_metasprite((0x2E + (fr(0xC200 + frame) & 3)) & 0xFF,
                                   A2, A3, pt, read)
            if a1 < 2:
                sh.draw_metasprite((frame >> 3) & 1, A2, A3, pt, read)
                y = (A3 + (1 if (fr(0xC200 + frame) & 1) else 0)) & 0xFF
                sh.draw_metasprite((2 + b5) & 0xFF, A2, y, pt, read)
            else:
                idx = a1
                if 0x13 <= a1 < 0x18 and b5 >= 4:
                    idx = (a1 + 5) & 0xFF
                sh.draw_metasprite(idx, A2, A3, pt, read,
                                   flipped=bool(ba & 0x80))
                if a1 == 0x33:
                    sh.draw_metasprite((2 + b5) & 0xFF, A2, (A3 + 4) & 0xFF,
                                       pt, read)

        def draw_extra8() -> None:
            d521(8, int(ram.get(0x0073, 0)) & 0xFF,
                 int(ram.get(0x0072, 0)) & 0xFF)

        def draw_flame() -> None:
            if (int(ram.get(0x004E, 0)) & 0xFF) >= 0x70:
                return
            fine = int(ram.get(0x000F, 0)) & 0xFF
            y = ((-fine - 0x10) & 0xFF)
            idx = (0x0E + ((frame & 0x0F) >> 3)) & 0xFF
            d521(idx, 0x28, y)

        def draw_spider() -> None:
            if (int(ram.get(0x004E, 0)) & 0xFF) >= 0x72:
                return
            fine = int(ram.get(0x000F, 0)) & 0xFF
            if fine < 0x40:
                y = ((0x18 - fine) & 0xFF)
            else:
                y = ((0x08 - fine) & 0xFF)
            r = rng_next() & 0x07
            c68 = int(ram.get(0x0068, 0)) & 0x0F
            if c68 == 0:
                r1 = rng_next()
                if (r1 & 0x3F) == 0:
                    c68 = 1
            c77 = int(ram.get(0x0077, 0)) & 0xFF
            if c77 != 0:
                if c77 == 0x46:
                    return
                y = (y + BANK9_PROJECTILE_Y[min(c77, 43)]) & 0xFF
                idx = 2
            else:
                y = (y + BANK9_SPIDER_Y[c68 & 0x0F]) & 0xFF
                idx = 1 if r == 0 else 0
            d521(idx, 0x1E, y)

        def draw_projectile() -> None:
            st = int(ram.get(0x0074, 0)) & 0xFF
            if st == 0:
                return
            x = int(ram.get(0x0075, 0)) & 0xFF
            y = int(ram.get(0x0076, 0)) & 0xFF
            idx = (0x0C + ((frame & 0x07) >> 2)) & 0xFF
            d521(idx, x, y, flip=(st == 2))

        def draw_obstacle() -> None:
            # $877B: rolling boulder/object drawn when $69 != 0 via table $950A.
            if (int(ram.get(0x0069, 0)) & 0xFF) == 0:
                return
            widx = int(ram.get(0x006F, 0)) & 0xFF
            base_tile = BANK9_OBSTACLE_TILES[min(widx, 19)]
            sh.draw_metasprite((base_tile + 3) & 0xFF,
                               int(ram.get(0x006A, 0)) & 0xFF,
                               int(ram.get(0x006B, 0)) & 0xFF, T, read)

        if phase in ("prelude", "post_init", "title_walk", "title_transition",
                     "transition_burst", "ready", "pre_play", "play", ""):
            if phase in ("play", ""):
                draw_player()
                draw_flame()
                mc = int(ram.get(0x004E, 0)) & 0xFF
                if (int(ram.get(0x0074, 0)) & 0xFF) != 0 or mc in (0x6C, 0x6D):
                    draw_spider()
                    draw_projectile()
                elif frame & 1:
                    draw_spider()
                    draw_projectile()
                else:
                    draw_projectile()
                    draw_spider()
                draw_obstacle()
            else:
                draw_player()
                draw_extra8()
                draw_spider()
                draw_flame()

        data = sh.data
        for i in range(0x48, 0x100):
            oam[i] = data[i]

    def _dynamic_oam_bank11(self, oam, ram, snap, frame):
        br = self.bank_read(11)
        read = self.combined_read(11)
        sh = OAMShadow(0x48)
        T = 0x90DB
        phase = (snap.get("bank_phases") or {}).get(11, "play")
        A2 = int(ram.get(0x00A2, 0)) & 0xFF
        A3 = int(ram.get(0x00A3, 0)) & 0xFF

        def d521(a, x, y, *, flip=False, attr_off=0x90) -> None:
            sh.draw_metasprite(a & 0xFF, x & 0xFF, y & 0xFF, T, read,
                               flipped=flip, attr_offset_reg=ram.get(attr_off, 0) & 0xFF)

        def draw_crosshair() -> None:
            t = (((frame & 0x3F) >> 2) * 2) & 0xFF
            x = (int(ram.get(0x0061, 0)) + br(0x9033 + t)) & 0xFF
            y = (int(ram.get(0x0062, 0)) + br(0x9034 + t)) & 0xFF
            sh.draw_metasprite(8, x, y, T, read,
                               attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)

        def draw_player_aim() -> None:
            c61 = int(ram.get(0x0061, 0)) & 0xFF
            clamped = c61
            if clamped < 0x18:
                clamped = 0x18
            elif clamped >= 0xE8:
                clamped = 0xE8
            a = (0x80 - clamped) & 0xFF
            if a < 0x80:
                a = ((a >> 2) ^ 0xFF) + 1
                a = (a + 0x80) & 0xFF
            else:
                a = (((a ^ 0xFF) + 1) >> 2)
                a = (a + 0x80) & 0xFF
            x = a
            c62 = int(ram.get(0x0062, 0)) & 0xFF
            t = ((0xB4 - c62) & 0xFF) >> 5
            y = (A3 + ((-t) & 0xFF) + 3) & 0xFF
            idx = 6
            if c61 < 0x80:
                if c61 >= 0x30:
                    v = ((0x80 - c61) >> 3)
                    v = (-v) & 0xFF
                    x = (A2 + v) & 0xFF
                    t2 = (((v ^ 0xFF) + 1) >> 1) & 0xFF
                    y = (y - t2) & 0xFF
                    idx = 6
                else:
                    idx = 5
                    x = (A2 - 9) & 0xFF
                    y = (y + 3) & 0xFF
            else:
                if c61 >= 0xD0:
                    idx = 7
                    x = (A2 + 9) & 0xFF
                    y = (y + 3) & 0xFF
                else:
                    t2 = (c61 - 0x80) >> 3
                    x = (A2 + t2) & 0xFF
                    y = (y - (t2 >> 1)) & 0xFF
                    idx = 6
            sh.draw_metasprite(idx, x, y, T, read,
                               attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)

        def draw_hud_digits() -> None:
            a = int(ram.get(0x053A, 0)) & 0xFF
            b = int(ram.get(0x053B, 0)) & 0xFF
            c = int(ram.get(0x053C, 0)) & 0xFF
            if a != 0:
                sh.draw_metasprite((0x45 + a) & 0xFF, 0xDC, 0x18, T, read,
                                   attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)
            if b != 0 or a != 0:
                sh.draw_metasprite((0x45 + b) & 0xFF, 0xE4, 0x18, T, read,
                                   attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)
            sh.draw_metasprite((0x45 + c) & 0xFF, 0xEC, 0x18, T, read,
                               attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)

        def draw_player_84c4() -> None:
            v = (frame & 0x1F) >> 2
            if v >= 4:
                v = 8 - v
            y = (A3 + (v - 1) + (int(ram.get(0x0083, 0)) & 0xFF)) & 0xFF
            s537 = int(ram.get(0x0537, 0)) & 0xFF
            idx = 0 if s537 < 4 else (s537 - 4) & 0xFF
            sh.draw_metasprite(idx, A2, y, T, read,
                               attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)

        def draw_entities_8de9() -> None:
            slots = (
                (0x006C, 0x0066, 0x0067, 0x0075),
                (0x006D, 0x0068, 0x0069, 0x0076),
                (0x006E, 0x006A, 0x006B, 0x0077),
            )
            for sa, xa, ya, spa in slots:
                st = int(ram.get(sa, 0)) & 0xFF
                if st == 0:
                    continue
                x = int(ram.get(xa, 0)) & 0xFF
                y = int(ram.get(ya, 0)) & 0xFF
                spd = int(ram.get(spa, 0)) & 0xFF
                if st >= 0x64:
                    idx = spd
                else:
                    idx = (min(st >> 2, 4) + spd) & 0xFF
                sh.draw_metasprite(idx, x, y, T, read, flipped=(x >= 0x80),
                                   attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)

        def draw_projectile() -> None:
            st = int(ram.get(0x0533, 0)) & 0xFF
            if st == 0:
                return
            x = int(ram.get(0x0535, 0)) & 0xFF
            y = int(ram.get(0x0536, 0)) & 0xFF
            idx = (st + 0x26) & 0xFF
            flip = (int(ram.get(0x0534, 0)) & 1) != 0
            d521(idx, x, y, flip=flip)

        def draw_targets() -> None:
            slots = (
                (0x0517, 0x0518, 0x0519, 0x051B, 0x051C),
                (0x051E, 0x051F, 0x0520, 0x0522, 0x0523),
                (0x0525, 0x0526, 0x0527, 0x0529, 0x052A),
                (0x052C, 0x052D, 0x052E, 0x0530, 0x0531),
            )
            for act, xa, ya, aa, ta in slots:
                if (int(ram.get(act, 0)) & 0xFF) == 0:
                    continue
                start_slot = sh.cursor // 4
                sh.draw_metasprite(int(ram.get(ta, 0)) & 0xFF,
                                   int(ram.get(xa, 0)) & 0xFF,
                                   int(ram.get(ya, 0)) & 0xFF,
                                   T, read,
                                   attr_offset_reg=int(ram.get(aa, 0)) & 0xFF)
                end_slot = sh.cursor // 4
                for sl in range(start_slot, min(end_slot, 64)):
                    o = sl * 4 + 2
                    sh.data[o] = sh.data[o] | 0x20

        def intro_done() -> bool:
            return phase not in ("intro",)

        if not intro_done():
            # Intro walk-in ($8157-$81C3)
            v = (frame & 0x1F) >> 2
            if v >= 4:
                v = 8 - v
            v = (v - 1) & 0xFF
            y = (A3 + v) & 0xFF
            sh.draw_metasprite(0, A2, y, T, read,
                               attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)
            y2 = (A3 + 8) & 0xFF
            off = -(((0xD8 - (int(ram.get(0x0062, 0)) & 0xFF)) & 0xFF) >> 4)
            y2 = (y2 + off) & 0xFF
            if (int(ram.get(0x053F, 0)) & 0xFF) != 0:
                sh.draw_metasprite(6, A2, y2, T, read,
                                   attr_offset_reg=int(ram.get(0x0090, 0)) & 0xFF)
                draw_crosshair()
            draw_hud_digits()
        else:
            f53f = int(ram.get(0x053F, 0)) & 0xFF
            draw_player_84c4()
            if f53f != 0:
                draw_crosshair()
            draw_entities_8de9()
            if f53f != 0:
                draw_player_aim()
            draw_targets()
            draw_projectile()
            draw_hud_digits()

        data = sh.data
        for i in range(0x48, 0x100):
            oam[i] = data[i]

    def _dynamic_oam_bank13(self, oam, ram, snap, frame):
        br = self.bank_read(13)
        fr = self.fixed_read
        read = self.combined_read(13)
        sh = OAMShadow(0x48)
        T = 0x8D52
        phase = snap.get("bank_phases") or {}
        mg_phase = int(ram.get(0x0030, 0)) & 0xFF  # unused fallback

        def d521(idx, x, y, *, flip=False, attr_off=0):
            sh.draw_metasprite(idx, x, y, T, read, flipped=flip,
                               attr_offset_reg=attr_off & 0xFF)

        def draw_star13():
            mc = int(ram.get(0x004E, 0)) & 0xFF
            fine = int(ram.get(0x000F, 0)) & 0xFF
            b8 = int(ram.get(0x03B8, 0)) & 0xFF
            coord = (((((mc << 2) + (b8 & 3)) & 0xFFFF) << 3) + (fine & 7)) & 0xFFFF
            tile = br(0x8D4B + ((int(ram.get(0x0773, 0)) & 0xFF) >> 2))
            for i in range(20):
                idx = 0xDC + i
                grp = fr(0xC200 + idx)
                mask = fr(0xF918 + (idx & 7))
                if (int(ram.get(0x074F + grp, 0)) & mask) == 0:
                    continue
                rec = 0x8D0F + 3 * i
                rc = (br(rec) | (br(rec + 1) << 8)) & 0xFFFF
                diff = rc - coord
                if 0 <= diff <= 0xFF:
                    sh.draw_single(tile, br(rec + 2), diff & 0xFF, 0)

        def draw_player13():
            c6e = int(ram.get(0x006E, 0)) & 0xFF
            A2 = int(ram.get(0x00A2, 0)) & 0xFF
            A3 = int(ram.get(0x00A3, 0)) & 0xFF
            if c6e != 0:
                x = int(ram.get(0x006F, 0)) & 0xFF
                y = int(ram.get(0x0070, 0)) & 0xFF
                x1 = int(ram.get(0x0071, 0)) & 0xFF
                y1 = int(ram.get(0x0072, 0)) & 0xFF
                t = br(0x87D5 + ((c6e >> 2) & 0xFF))
                y_a = (y + ((-t) & 0xFF) + 0x10) & 0xFF
                d521(6, (x + 3) & 0xFF, y_a)
                t2 = br(0x87D5 + c6e)
                if c6e == 0x28:
                    idx1 = (3 + ((frame & 0x1F) >> 4)) & 0xFF
                else:
                    idx1 = ((c6e >> 3) + 0x11) & 0xFF
                d521(idx1, x1, (y1 + t2) & 0xFF)
                d521(8, x, (y + ((-t) & 0xFF)) & 0xFF)
                return
            c62 = int(ram.get(0x0062, 0)) & 0xFF
            dirv = int(ram.get(0x000D, 0)) & 0xFF
            if c62 == 0:
                d521(((frame & 0x0F) >> 3) + 2, A2, A3)
                d521(6 + ((frame & 7) >> 2), (A2 + 3) & 0xFF, (A3 + 0x10) & 0xFF)
            elif c62 == 1:
                x = (A2 + 3) & 0xFF
                if dirv & 0x02:
                    idx = 0x0B
                    x = (x - 1) & 0xFF
                elif dirv & 0x01:
                    idx = 0x0C
                else:
                    idx = (0x09 + ((frame & 0x0F) >> 3)) & 0xFF
                d521(idx, x, A3)
                d521((0x0D + ((frame & 7) >> 2)) & 0xFF, (A2 + 3) & 0xFF, (A3 + 0x10) & 0xFF)
            else:
                x = (A2 + 0x18) & 0xFF
                if dirv & 0x02:
                    idx = 0x0C
                    d521(idx, x, A3, flip=True)
                    x2 = x
                elif dirv & 0x01:
                    idx = 0x0B
                    x2 = (x + 1) & 0xFF
                    d521(idx, x2, A3, flip=True)
                else:
                    idx = (0x09 + ((frame & 0x0F) >> 3)) & 0xFF
                    x2 = x
                    d521(idx, x2, A3, flip=True)
                d521((0x0D + ((frame & 7) >> 2)) & 0xFF, x2, (A3 + 0x10) & 0xFF, flip=True)

        def draw_obstacle13():
            if (int(ram.get(0x0075, 0)) & 0xFF) == 0:
                return
            x = int(ram.get(0x0073, 0)) & 0xFF
            y = int(ram.get(0x0074, 0)) & 0xFF
            attr_off = int(ram.get(0x0076, 0)) & 0xFF
            d521((0x1B + ((frame & 0x0F) >> 3)) & 0xFF, x, y, attr_off=attr_off)
            d521((6 + ((frame & 7) >> 2)) & 0xFF, x, (y + 0x10) & 0xFF,
                 attr_off=attr_off)

        ph = int(ram.get(0x00A0, 0)) if False else int(ram.get(0x0000, 0))
        # Phase 0 main loop: star scan on even frame top; draws are executed
        # each tick by $8693/$85F4; odd frame star scan at bottom.
        phase0 = True
        if phase0:
            even = (frame & 1) == 0
            if even:
                draw_star13()
            draw_player13()
            draw_obstacle13()
            if not even:
                draw_star13()
        else:
            draw_player13()

        data = sh.data
        for i in range(0x48, 0x100):
            oam[i] = data[i]

    def _dynamic_oam_bank14(self, oam, ram, snap, frame):
        br = self.bank_read(14)
        fr = self.fixed_read
        read = self.combined_read(14)
        sh = OAMShadow(0x48)
        T = 0xB12C
        phase = (snap.get("bank_phases") or {}).get(14, "")
        A2 = int(ram.get(0x00A2, 0)) & 0xFF
        A3 = int(ram.get(0x00A3, 0)) & 0xFF

        def draw_star14() -> None:
            mc = int(ram.get(0x004E, 0)) & 0xFF
            fine = int(ram.get(0x000F, 0)) & 0xFF
            b8 = int(ram.get(0x03B8, 0)) & 0xFF
            coord = (((((mc << 2) + (b8 & 3)) & 0xFFFF) << 3) + (fine & 7)) & 0xFFFF
            tile = fr(0xFCB6 + ((int(ram.get(0x0773, 0)) & 0xFF) >> 2))
            for i in range(10):
                idx = 0xF0 + i
                grp = fr(0xC200 + idx)
                mask = fr(0xF918 + (idx & 7))
                if (int(ram.get(0x074F + grp, 0)) & mask) == 0:
                    continue
                rec = 0x9260 + 3 * i
                rc = (br(rec) | (br(rec + 1) << 8)) & 0xFFFF
                diff = rc - coord
                if 0 <= diff <= 0xFF:
                    sh.draw_single(tile, br(rec + 2), diff & 0xFF, 1)

        def draw_player86() -> None:
            if A2 >= 0xF0 or A2 < 0x16:
                return
            c45 = int(ram.get(0x0045, 0)) & 0xFF
            if 0 < c45 < 0x28:
                y = (A3 + (0x28 - c45)) & 0xFF
                sh.draw_metasprite(0x13, A2, y, T, read)
            else:
                idx = (0x11 + ((frame & 7) >> 2)) & 0xFF
                sh.draw_metasprite(idx, A2, A3, T, read)

        def draw_barrel85() -> None:
            c45 = int(ram.get(0x0045, 0)) & 0xFF
            if c45:
                if c45 < 0x14:
                    off = c45 >> 1
                    y = (A3 - off) & 0xFF
                elif c45 < 0x28:
                    off = (0x28 - c45) >> 1
                    y = (A3 - off) & 0xFF
                else:
                    v = (c45 - 0x28) >> 1
                    if v >= 5:
                        if v < 0x0A:
                            v = 0x0A - v
                        else:
                            v = 0
                        v = (-v) & 0xFF
                    y = (A3 - v) & 0xFF
            else:
                v = (frame & 0x1F) >> 2
                if v >= 4:
                    v = (7 - v) & 0xFF
                y = (A3 + v) & 0xFF
            idx = int(ram.get(0x0060, 0)) & 0xFF
            if A2 < 0x0E or A2 >= 0xF0:
                # $D63E extension / $43 corridor handling approximated by D521
                sh.draw_metasprite(idx, A2, y, T, read)
            else:
                sh.draw_metasprite(idx, A2, y, T, read)

        def bob_y_entity(base_y: int) -> int:
            y7e = int(ram.get(0x007E, 0)) & 0xFF
            if y7e:
                if y7e < 0x14:
                    off = y7e >> 1
                    return (base_y - off) & 0xFF
                if y7e < 0x28:
                    off = (0x28 - y7e) >> 1
                    return (base_y - off) & 0xFF
                v = (y7e - 0x28) >> 1
                if v >= 5:
                    if v < 0x0A:
                        v = 0x0A - v
                    else:
                        v = 0
                    v = (-v) & 0xFF
                return (base_y - v) & 0xFF
            v = (frame & 0x1F) >> 2
            if v >= 4:
                v = (7 - v) & 0xFF
            return (base_y + v) & 0xFF

        def draw_croc86() -> None:
            if (int(ram.get(0x0076, 0)) & 0xFF) == 0:
                return
            x = int(ram.get(0x0065, 0)) & 0xFF
            y66 = int(ram.get(0x0066, 0)) & 0xFF
            y7e = int(ram.get(0x007E, 0)) & 0xFF
            # $8990 rider metasprite
            if y7e != 0:
                ny = (y7e + 1) & 0xFF
                if ny == 0x46:
                    y7e = 0
                else:
                    y7e = ny
                if 0 < y7e < 0x28:
                    ry = (0x28 - y7e + y66) & 0xFF
                    sh.draw_metasprite(0x13, x, ry, T, read)
            sh.draw_metasprite((0x11 + ((frame & 7) >> 2)) & 0xFF, x, y66, T, read)
            # $86D6 croc metasprite
            cy = bob_y_entity(y66)
            idx = (0x0B + (int(ram.get(0x0074, 0)) & 0xFF)) & 0xFF
            sh.draw_metasprite(idx, x, cy, T, read)

        def draw_entity89ed() -> None:
            # Crocodile entities $81/$86 (state positions $67/$68, $83/$84)
            if (int(ram.get(0x0081, 0)) & 0xFF) != 0:
                x = int(ram.get(0x0067, 0)) & 0xFF
                y = int(ram.get(0x0068, 0)) & 0xFF
                st = int(ram.get(0x007F, 0)) & 0xFF
                idx = (0x14 + ((frame & 3) >> 1)) & 0xFF
                sh.draw_metasprite(idx, x, y, T, read)
            if (int(ram.get(0x0086, 0)) & 0xFF) != 0:
                x = int(ram.get(0x0083, 0)) & 0xFF
                y = int(ram.get(0x0084, 0)) & 0xFF
                idx = (0x14 + ((frame & 3) >> 1)) & 0xFF
                sh.draw_metasprite(idx, x, y, T, read)

        def draw_8bbe() -> None:
            if (int(ram.get(0x006C, 0)) & 0xFF) == 0:
                return
            # $8BD9 exit/obstacle croc-ish sprite; use exit animation indices
            x = int(ram.get(0x006D, 0)) & 0xFF
            y = int(ram.get(0x006E, 0)) & 0xFF
            st = int(ram.get(0x006C, 0)) & 0xFF
            if st < 0x28:
                idx = 0x14
            elif st < 0x32:
                idx = 0x17
            elif st >= 0x64:
                idx = 0x1C
            else:
                idx = 0x1C
            sh.draw_metasprite(idx, x, y, T, read)

        def play_draws() -> None:
            if phase not in ("play", "intro", "completion", "phase0", ""):
                # intro/completion have their own draw sequences later
                return
            even = (frame & 1) == 0
            if even:
                draw_star14()
            # 84C6 conditions
            c76 = int(ram.get(0x0076, 0)) & 0xFF
            c66 = int(ram.get(0x0066, 0)) & 0xFF
            c81 = int(ram.get(0x0081, 0)) & 0xFF
            c86 = int(ram.get(0x0086, 0)) & 0xFF
            c6c = int(ram.get(0x006C, 0)) & 0xFF
            c68 = int(ram.get(0x0068, 0)) & 0xFF
            c84 = int(ram.get(0x0084, 0)) & 0xFF
            c6a = int(ram.get(0x006A, 0)) & 0xFF
            skip_player = False
            if c76:
                if ((A3 - c66) & 0xFF) >= 0xE0:
                    skip_player = True
            elif c81:
                if ((A3 + 4 - c68) & 0xFF) < 0x18:
                    skip_player = True
            elif c86:
                if ((A3 + 4 - c84) & 0xFF) < 0x18:
                    skip_player = True
            elif c6c:
                if ((A3 + 4 - c6a) & 0xFF) < 0x24:
                    skip_player = True
            if not skip_player:
                draw_player86()
            draw_barrel85()
            if c76:
                draw_croc86()
            draw_entity89ed()
            if c6c:
                draw_8bbe()
            if skip_player:
                draw_player86()
            if not even:
                draw_star14()

        if phase in ("play", "intro", "phase0", "completion", "special_completion", "ct", ""):
            play_draws()
        else:
            draw_barrel85()

        # HUD icon attribute bit0 blink at $9B>=0x80, frame&0x0F==1
        c9b = int(ram.get(0x009B, 0)) & 0xFF
        if c9b >= 0x80 and (frame & 0x0F) == 1:
            for slot in range(2, 18):
                o = slot * 4 + 2
                oam[o] = (oam[o] & 0xFE) ^ 0x02

        data = sh.data
        for i in range(0x48, 0x100):
            oam[i] = data[i]

    # -- PPU build ------------------------------------------------------
    def build_ppu(self, bank: int, snap: dict[str, Any], vars_: dict[str, int],
                  inherited: dict[str, Any] | None = None) -> dict[str, Any]:
        base = self.base_ppu(bank)
        ram = snap.get("ram") or {}
        # NT pages
        nt = bytearray(base.nt)
        sh = (snap.get("pres_nt") or {}).get(bank)
        if bank == 11:
            # Bank 11 static background comes from recipe stream; no scroll shadow.
            pass
        elif sh:
            sn = sh.get("nt", b"")
            sm = sh.get("mask", b"")
            for i in range(min(0x400, len(sn), len(sm))):
                if sm[i]:
                    nt[i] = sn[i]
        # Bank 11 alternate-mode HUD stream $D2E4 ($053F == 2) draws the cyan
        # centre gauge into nametable rows 26-27.
        if bank == 11 and (ram.get(0x053F, 0) & 0xFF) == 2:
            tmp = PPUReplay()
            tmp.nt[:] = nt
            d98b(tmp, self.fixed_read, 0xD2E4)
            nt[:] = tmp.nt
        # Dynamic HUD score digits (fixed $D3F4 queue at PPU $2765..2768).
        score = int(vars_.get("score", 0)) & 0xFFFF
        digits = f"{score % 10000:04d}"
        for k, ch in enumerate(digits):
            nt[0x400 + 0x365 + k] = (0xD4 + int(ch)) & 0xFF
        # Lives icons ($D336/$D356/$D37C) for banks 9/11/13/14.
        if bank != 10:
            lives = int(vars_.get("player.life_count", ram.get(0x0094, 0))) & 0xFF
            for k in range(1, min(lives, 5) + 1):
                pos = 0x400 + 27 * 32 + 22 + k
                if pos < len(nt):
                    nt[pos] = 0xD3
        # Palette
        pal = bytearray(base.palette)
        inherited_pal = (inherited or {}).get("palette") if isinstance(inherited, dict) else None
        if bank == 9 and inherited_pal is not None and len(inherited_pal) >= 16:
            pal[0:16] = bytes(inherited_pal[:16])
            first = int(inherited_pal[0]) & 0xFF
        else:
            first = self._palette_stream_first(bank)
            if first is None:
                first = 0x0D
            if bank == 9:
                # No background palette stream in bank 9: use inherited palette
                # when available; otherwise fall back to the room 0x22 palace
                # palette asset if present in the IR palette list.
                try:
                    asset = self.res.palette_colors("palette.room22_bg")
                    pal[0:16] = bytes(int(c) & 0x3F for c in asset[:16])
                    first = int(pal[0])
                except Exception:
                    pass
            pal[0] = first
        # CHR: entry written regions override inherited CHR-RAM leftovers.
        chr_data = bytearray(base.chr)
        inherited_chr = (inherited or {}).get("chr") if isinstance(inherited, dict) else None
        if inherited_chr:
            for i in range(min(8192, 0x2000)):
                if not base.chr_written[i]:
                    chr_data[i] = inherited_chr[i]
        oam = self.compose_oam(bank, snap, vars_, base)
        return {
            "nt": nt, "palette": pal, "chr": bytes(chr_data),
            "oam": oam, "backdrop": pal[0] & 0x3F,
        }

    # -- raster ---------------------------------------------------------
    def _rgb3_table(self, rgb_table: Any) -> list[bytes]:
        table = getattr(self, "_rgb3_cache_src", None)
        if table is not rgb_table:
            self._rgb3_cache = [
                bytes((int(rgb[0]) & 0xFF, int(rgb[1]) & 0xFF, int(rgb[2]) & 0xFF))
                for rgb in rgb_table[:64]
            ]
            self._rgb3_cache_src = rgb_table
        return self._rgb3_cache

    def render(self, vars_: dict[str, int], events: list[dict[str, Any]] | None,
               current_tick: int | None, rgb_table: Any, width: int = 256,
               height: int = 224, snapshot: dict[str, Any] | None = None,
               inherited: dict[str, Any] | None = None,
               f004_state: dict[str, Any] | None = None) -> RenderedFrame:
        if snapshot is None:
            snapshot = {"ram": {k: int(v) & 0xFF for k, v in vars_.items()
                                if isinstance(v, int)},
                        "pres_nt": {}, "bank_phases": {}}
        bank = int(vars_.get("mg.bank", 0)) & 0xFF
        ppu = self.build_ppu(bank, snapshot, vars_, inherited)
        return self.raster(ppu, snapshot, rgb_table, width, height)

    def raster(self, ppu: dict[str, Any], snapshot: dict[str, Any],
               rgb_table: Any, width: int = 256, height: int = 224) -> RenderedFrame:
        ram = snapshot.get("ram") or {}
        nt = ppu["nt"]
        chr_data = ppu["chr"]
        pal = ppu["palette"]
        oam = ppu["oam"]
        backdrop = ppu["backdrop"] & 0x3F
        w, h = width, height
        y_off = 8  # canvas PPU scanline offset
        rgb3 = self._rgb3_table(rgb_table)
        idx_buf = bytearray((backdrop,)) * (w * h)
        op_buf = bytearray(w * h)
        rgb_buf = bytearray(rgb3[backdrop] * (w * h))

        pat_cache = self._pattern_cache
        row_cache = self._row_cache
        tile_cache = self._tile_cache
        spr_cache = self._sprite_cache

        def colors_for(pal_index: int, p: bytearray) -> bytes:
            base = pal_index * 4
            return bytes((
                int(p[0]) & 0x3F,
                int(p[base + 1]) & 0x3F,
                int(p[base + 2]) & 0x3F,
                int(p[base + 3]) & 0x3F,
            ))

        def draw_bg_row(canvas_y: int, page: int, row: int, fine: int, p: bytearray,
                        pattern_table: int) -> None:
            infos = []
            pgbase = page * 0x400
            at_row = pgbase + 0x3C0 + ((row >> 2) & 7) * 8
            rbase = pgbase + row * 32
            for tx in range(32):
                tile = nt[rbase + tx] if rbase + tx < len(nt) else 0
                at = nt[at_row + (tx >> 2)] if at_row + (tx >> 2) < len(nt) else 0
                shift = ((row & 2) << 1) | (tx & 2)
                pi = (at >> shift) & 3
                pattern = _pattern_for(chr_data, pattern_table, tile)
                infos.append(_tile_render(
                    pattern, colors_for(pi, p), pattern_cache=pat_cache,
                    row_cache=row_cache, render_cache=tile_cache, rgb3=rgb3))
            r_rgb = b"".join(info[0][fine] for info in infos)
            r_idx = b"".join(info[1][fine] for info in infos)
            r_op = b"".join(info[2][fine] for info in infos)
            base = canvas_y * w
            rgb_buf[base * 3:(base + w) * 3] = r_rgb[:w * 3]
            idx_buf[base:base + w] = r_idx[:w]
            op_buf[base:base + w] = r_op[:w]

        # Playfield rows: ppu_y 8..191 -> canvas 0..183
        scroll_x = int(ram.get(0x0011, 0)) & 0xFF
        if scroll_x != 0:
            scroll_x = 0
        scroll_y = int(ram.get(0x000F, 0)) & 0xFF
        pf_pal = pal
        for ppu_y in range(8, 192):
            cy = ppu_y - y_off
            if not (0 <= cy < h):
                continue
            sy = scroll_y + ppu_y
            row = (sy >> 3) % 30
            fine = sy & 7
            draw_bg_row(cy, 0, row, fine, pf_pal, 1)

        # transition / blank scanlines
        def fill_band(ppu0: int, ppu1: int, color: int) -> None:
            c = color & 0x3F
            idx_row = bytes((c,)) * w
            rgb_row = rgb3[c] * w
            op_row = bytes(w)
            for ppu_y in range(ppu0, ppu1 + 1):
                cy = ppu_y - y_off
                if 0 <= cy < h:
                    base = cy * w
                    idx_buf[base:base + w] = idx_row
                    rgb_buf[base * 3:(base + w) * 3] = rgb_row
                    op_buf[base:base + w] = op_row

        fill_band(192, 192, backdrop)
        fill_band(193, 195, 0x0D)

        # HUD window: ppu_y 196..227 -> NT page1 rows 25..28
        hud_pal = bytearray(pal)
        for i, v in enumerate(HUD_PALETTE):
            hud_pal[i] = v
        for ppu_y in range(196, 228):
            cy = ppu_y - y_off
            if not (0 <= cy < h):
                continue
            row = 25 + ((ppu_y - 196) >> 3)
            fine = (ppu_y - 196) & 7
            draw_bg_row(cy, 1, row, fine, hud_pal, 1)

        fill_band(228, 231, 0x0D)

        # -- sprites ----------------------------------------------------
        # active lines per OAM slot, restricted to NES 8-sprites/scanline.
        line_counts: dict[int, int] = {}
        allowed: list[set[int]] = []
        for slot in range(64):
            o = slot * 4
            oy = oam[o]
            y_disp = oy + 1
            ok: set[int] = set()
            for py in range(8):
                ppu_y = y_disp + py
                # playfield lines 0..191 (canvas 0..183), HUD sprite window
                # ppu 205..220 (canvas 197..212)
                if not (0 <= ppu_y <= 191 or 205 <= ppu_y <= 220):
                    continue
                if line_counts.get(ppu_y, 0) < 8:
                    line_counts[ppu_y] = line_counts.get(ppu_y, 0) + 1
                    ok.add(ppu_y)
            allowed.append(ok)

        decided: dict[int, bytearray] = {}
        spr_pal_base = 0x10
        for slot in range(64):
            o = slot * 4
            y = oam[o]
            tile = oam[o + 1]
            attr = oam[o + 2]
            x = oam[o + 3]
            ok = allowed[slot]
            if not ok or x >= 248:
                continue
            pal_idx = attr & 3
            hflip = bool(attr & 0x40)
            vflip = bool(attr & 0x80)
            behind_bg = bool(attr & 0x20)
            pixels = _sprite_pixels(chr_data, 0, tile, hflip, vflip, spr_cache)
            y_disp = y + 1
            for py in range(8):
                ppu_y = y_disp + py
                if ppu_y not in ok:
                    continue
                cy = ppu_y - y_off
                if not (0 <= cy < h):
                    continue
                row_dec = decided.get(cy)
                if row_dec is None:
                    row_dec = bytearray(w)
                    decided[cy] = row_dec
                base = cy * w
                poff = py * 8
                for px in range(8):
                    sx = x + px
                    if sx >= w:
                        continue
                    if row_dec[sx]:
                        continue
                    c = pixels[poff + px]
                    if c == 0:
                        continue
                    row_dec[sx] = 1
                    i = base + sx
                    if behind_bg and op_buf[i]:
                        continue
                    # sprite palette (HUD sprite window uses play palette)
                    color = int(pal[spr_pal_base + pal_idx * 4 + c]) & 0x3F
                    idx_buf[i] = color
                    rgb_buf[i * 3:i * 3 + 3] = rgb3[color]

        return RenderedFrame(w, h, bytes(rgb_buf), bytes(idx_buf))

    # -- F004 shared continue/game-over screen --------------------------
    def render_f004(self, vars_: dict[str, int], events: list[dict[str, Any]] | None,
                    current_tick: int | None, rgb_table: Any, width: int = 256,
                    height: int = 224) -> RenderedFrame:
        st = self.model.f004_state(vars_, events)
        return self.render_f004_state(st, rgb_table, width, height)

    def render_f004_state(self, st: dict[str, Any], rgb_table: Any,
                          width: int = 256, height: int = 224) -> RenderedFrame:
        chr_data = st.get("chr_snapshot") or b""
        nt = st.get("nt_snapshot") or b""
        pal = bytearray((st.get("palette") or bytes([0x0D] * 32))[:32])
        while len(pal) < 32:
            pal.append(0x0D)
        oam = st.get("oam")
        w, h = width, height
        rgb3 = self._rgb3_table(rgb_table)
        pat_cache = self._pattern_cache
        row_cache = self._row_cache
        tile_cache = self._tile_cache
        spr_cache = self._sprite_cache

        def palette4(pal_index: int) -> tuple[int, int, int, int]:
            base = pal_index * 4
            return (
                int(pal[0]) & 0x3F,
                int(pal[(base + 1) & 0x1F]) & 0x3F,
                int(pal[(base + 2) & 0x1F]) & 0x3F,
                int(pal[(base + 3) & 0x1F]) & 0x3F,
            )

        idx_buf = bytearray((int(pal[0]) & 0x3F,)) * (w * h)
        op_buf = bytearray(w * h)
        rgb_buf = bytearray(rgb3[int(pal[0]) & 0x3F] * (w * h))
        # F004 background uses pattern table 0 (ctrl bit4 clear in F004 setup).
        for ty in range(30):
            at_row = 0x3C0 + (ty >> 2) * 8
            tile_row = ty * 32
            for tx in range(32):
                tile = nt[tile_row + tx] if tile_row + tx < len(nt) else 0
                at = nt[at_row + (tx >> 2)] if at_row + (tx >> 2) < len(nt) else 0
                shift = ((ty & 2) << 1) | (tx & 2)
                pi = (at >> shift) & 3
                pattern = _pattern_for(chr_data, 0, tile)
                info = _tile_render(pattern, palette4(pi), pattern_cache=pat_cache,
                                    row_cache=row_cache, render_cache=tile_cache, rgb3=rgb3)
                rgb_rows, idx_rows, op_rows = info
                x0 = tx * 8
                if x0 >= w:
                    continue
                span = min(8, w - x0)
                for fine in range(8):
                    y = ty * 8 + fine
                    if y >= h:
                        break
                    base = y * w + x0
                    rgb_buf[base * 3:(base + span) * 3] = rgb_rows[fine][:span * 3]
                    idx_buf[base:base + span] = idx_rows[fine][:span]
                    op_buf[base:base + span] = op_rows[fine][:span]
        # Sprites (F004 continue path).  F004 uses pattern table 0 and the
        # captured OAM shadow composed by compose_f004_oam.
        if oam:
            line_counts: dict[int, int] = {}
            allowed: list[set[int]] = []
            for slot in range(min(64, len(oam) // 4)):
                o = slot * 4
                oy = int(oam[o])
                y_disp = oy + 1
                ok: set[int] = set()
                for py in range(8):
                    y = y_disp + py
                    if 0 <= y < h and line_counts.get(y, 0) < 8:
                        line_counts[y] = line_counts.get(y, 0) + 1
                        ok.add(y)
                allowed.append(ok)
            decided: dict[int, bytearray] = {}
            for slot in range(min(64, len(oam) // 4)):
                o = slot * 4
                sy = int(oam[o]); tile = int(oam[o + 1]); attr = int(oam[o + 2]); sx = int(oam[o + 3])
                if sy >= 0xEF or tile == 0:
                    continue
                ok = allowed[slot]
                if not ok:
                    continue
                pal_i = attr & 3
                hflip = bool(attr & 0x40)
                vflip = bool(attr & 0x80)
                behind = bool(attr & 0x20)
                pixels = _sprite_pixels(chr_data, 0, tile, hflip, vflip, spr_cache)
                y_disp = sy + 1
                for py in range(8):
                    y = y_disp + py
                    if y not in ok or not (0 <= y < h):
                        continue
                    row_dec = decided.get(y)
                    if row_dec is None:
                        row_dec = bytearray(w)
                        decided[y] = row_dec
                    base = y * w
                    poff = py * 8
                    for px in range(8):
                        x = (sx + px) & 0xFF
                        if x >= w or row_dec[x]:
                            continue
                        c = pixels[poff + px]
                        if c == 0:
                            continue
                        row_dec[x] = 1
                        i = base + x
                        if behind and op_buf[i]:
                            continue
                        col = int(pal[0x10 + pal_i * 4 + c]) & 0x3F
                        idx_buf[i] = col
                        rgb_buf[i * 3:i * 3 + 3] = rgb3[col]
        return RenderedFrame(w, h, bytes(rgb_buf), bytes(idx_buf))
