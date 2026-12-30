"""Phase 56-59 mini-game gameplay engine mixin (Game IR v0.22.0 release).

Contains the literal v0.22 ROM port of Bank 10 (Bubble Dizzy) including its
intro cutscene, arena entity/collision system and hidden-secret scan, plus the
shared bank 10/13 hidden-star scan helpers.  Historical Game IR versions
(v0.19/v0.20/v0.21) keep their original implementations in ``engine.py``.
"""
from __future__ import annotations

from typing import Any

from .rom_constants_mg import (
    B10_BUBBLE_LEN_9E4A,
    B10_INTRO_B5_TABLE,
    B10_VRAM_STREAMS,
)


class MinigameV22Mixin:
    # ------------------------------------------------------------------
    # shared hidden-secret (star) scanning for minigame banks
    # ------------------------------------------------------------------
    def _mg22_cell_reset(self) -> None:
        st = self._mg21_state()
        st["cell_scratch"] = {}

    def _mg22_secret_available(self, idx: int) -> bool:
        idx &= 0xFF
        groups = self._mg20_tab("table.room_visit_group")
        masks = self._mg20_tab("table.room_visit_bit_masks")
        if idx >= len(groups) or (idx & 7) >= len(masks):
            return False
        grp = groups[idx] & 0xFF
        bit = masks[idx & 7] & 0xFF
        vid = f"secret.flag_byte{grp}"
        if grp >= 32 or vid not in self.var_defs:
            return False
        return (self.get(vid) & bit) != 0

    def _mg22_secret_toggle(self, idx: int) -> None:
        idx &= 0xFF
        groups = self._mg20_tab("table.room_visit_group")
        masks = self._mg20_tab("table.room_visit_bit_masks")
        grp = groups[idx] & 0xFF
        bit = masks[idx & 7] & 0xFF
        vid = f"secret.flag_byte{grp}"
        self.set(vid, self.get(vid) ^ bit)
        pv = (self._mgv("secret.popup_value", 0) - 1) & 0xFF
        self._mgs("secret.popup_value", pv)

    def _mg22_secret_scan_bank(self, bank: int, table_addr: int, base_index: int,
                               count: int, *, increment_anim: bool = True,
                               popup_tile: int = 0x4F) -> None:
        """Literal $FC53/$FC74/$D7BF hidden-star scan for bank 10/13."""
        if increment_anim:
            at = (self._mgv("secret.anim_tick", 0) + 1) & 0xFF
            if at == 0x1C:
                at = 0
            self._mgs("secret.anim_tick", at)
        mc = self._mgv("scroll.map_col", 0) & 0xFF
        fine = self._mgv("mg.c0f", 0) & 0xFF
        b8 = self._mgv("mg.c03b8", 0) & 0xFF
        # ((map_col*4 + (03B8&3)) * 8) + (0F&7)
        coord = (((mc << 2) + (b8 & 3)) & 0xFFFF)
        coord = ((coord << 3) + (fine & 7)) & 0xFFFF
        self._mgs("secret.popup_x", 0) if False else None
        self._cset(0x058C, coord & 0xFF)
        self._cset(0x058D, (coord >> 8) & 0xFF)
        for i in range(count):
            idx = (base_index + i) & 0xFF
            self._cset(0x058E, i)
            self._mgs("mg.c771", idx)
            if not self._mg22_secret_available(idx):
                continue
            rec = table_addr + 3 * i
            lo = self._mg20_r(bank, rec)
            hi = self._mg20_r(bank, (rec + 1) & 0xFFFF)
            tile_x = self._mg20_r(bank, (rec + 2) & 0xFFFF)
            diff = ((hi << 8) | lo) - coord
            if diff < 0 or diff > 0xFF:
                continue
            y = diff & 0xFF
            px = self._mgv("player.screen_x", 0) & 0xFF
            py = self._mgv("player.screen_y", 0) & 0xFF
            dx = (tile_x - px) & 0xFF
            dy = (y - py) & 0xFF
            if not (dx < 0x0A or dx >= 0xE4):
                continue
            if not (dy < 0x14 or dy >= 0xEC):
                continue
            # FC74 + popup setup
            self._mg22_secret_toggle(idx)
            self._mgs("secret.popup_tile", popup_tile & 0xFF)
            self._cset(0x00F0, py)
            self._cset(0x00EF, px)
            self._mgs("secret.popup", 1)
            self._cset(0x00F1, 0xFF if py < 0x50 else 0x01)
            self._emit({"type": "emit", "event": f"minigame.bank{bank}.hidden_secret",
                        "values": {"index": i, "x": tile_x, "y": y,
                                   "popup_value": self._mgv("secret.popup_value", 0)}})

    # ------------------------------------------------------------------
    # Bank 10: Bubble Dizzy (special entry 0x7F), full v0.22 ROM flow
    # ------------------------------------------------------------------
    def _mg22_init_bank10(self, cfg: dict[str, Any]) -> None:
        self._mg22_cell_reset()
        st = self._mg21_state()
        st["bank10"] = {"phase": "prologue", "seq": None}
        self._mgs("mg.phase", 0)
        # $8001-$80B2 entry constants + $CB94 map initialization result.
        init = {
            0x004A: 0x0A, 0x009B: 0xC0, 0x008B: 0x01, 0x00A5: 0x00, 0x00A9: 0x00,
            0x0061: 0x00, 0x004B: 0x08, 0x004C: 0x34, 0x0050: 0xBB, 0x0051: 0x9B,
            0x005E: 0x53, 0x005F: 0x9D, 0x0049: 0x01, 0x004D: 0x01,
            0x0052: 0xEB, 0x0053: 0x9B, 0x004E: 0x06, 0x004F: 0x18,
            0x000F: 0x00, 0x03B8: 0x18, 0x03BA: 0x00, 0x03B9: 0x00, 0x03B5: 0x00,
            0x0054: 0x00, 0x0055: 0x20, 0x0056: 0xC0, 0x0057: 0x23,
            0x0058: 0xE0, 0x0059: 0x22, 0x005B: 0x00, 0x0060: 0x00,
            0x0062: 0x00, 0x0046: 0x00, 0x002C: 0x00, 0x002D: 0x00,
            0x002A: 0x00, 0x002B: 0x00, 0x0032: 0x00, 0x0034: 0x00,
            0x0035: 0x00, 0x0045: 0x00, 0x008E: 0x00, 0x008B: 0x01,
            0x000A: self._mgv("rng.a", 0), 0x000B: self._mgv("rng.b", 0),
            0x000C: self._mgv("rng.c", 0), 0x03CC: 0x00, 0x03CD: 0x00,
        }
        for a, v in init.items():
            self._cset(a, v)
        # clear entity records $0516-$0546
        for a in range(0x0516, 0x0547):
            self._cset(a, 0)
        self._mgs("player.anim_state", 0)
        self._mgs("player.anim_desired", 0)
        self._mgs("player.anim_index", 0)
        self._mgs("player.screen_x", 0x58)
        self._mgs("player.screen_y", 0x50)
        st["anim_ptr"] = self._mg21_anim_ptr_for(0)
        st["anim_flip"] = 0
        st["cda4_49"] = 0x01
        st["cda4_58"] = 0x00
        st["cda4_59"] = 0x23
        # Read-only nametable shadow from $CB94 (base $9BBB, table $9D53).
        self._mg_pres_seed_cb94(10, 0x9BBB, 0x9D53, 24)

    # -- helpers -------------------------------------------------------
    def _b10_rand(self) -> int:
        return self._mg20_rng() & 0xFF

    def _b10_f(self) -> int:
        st = self._mg21_state()
        b10 = st.get("bank10") or {}
        f = b10.get("frame")
        if f is None:
            return self._mgv("frame", 0) & 0xFF
        return int(f) & 0xFF

    def _b10_set_frame(self, value: int) -> None:
        st = self._mg21_state()
        b10 = st.setdefault("bank10", {})
        b10["frame"] = int(value) & 0xFF

    def _b10_stream(self, ptr: int) -> None:
        rec = B10_VRAM_STREAMS.get(ptr)
        if rec is None:
            return
        addr, data = rec
        self._emit({"type": "emit", "event": "ppu.vram_write",
                    "values": {"addr": addr, "data": list(data), "source": "bank10",
                               "ptr": ptr}})

    def _b10_d02c(self) -> None:
        """Fixed $D02C logic side effects (player draw/flash timer)."""
        if (self._cget(0x00A3) & 0xFF) < 4:
            return
        x8 = 8
        if (self._cget(0x03CC) & 0xFF) != 0:
            if (self._cget(0x00A5) & 0xFF) >= 0x15:
                if (self._b10_f() & 7) == 0:
                    self._cset(0x00D0, 0)
                    self._cset(0x00CF, 0)
                    v = (self._cget(0x03CC) - 1) & 0xFF
                    self._cset(0x03CC, v)
                    if v == 0:
                        self._mg21_anim_request(0)
                        x8 = 0
                self._cset(0x00B5, x8)

    def _b10_8DD5(self) -> None:
        """$8DD5-$8E46 entity activation + animated water column stream."""
        if (self._cget(0x004E) & 0xFF) < 0x0A:
            ring7 = (self._cget(0x004F) + 7) & 0xFF
            if ring7 >= 0x1E:
                ring7 = (ring7 - 0x1E) & 0xFF
            v = (((0x11 - ring7) & 0xFF) << 3) & 0xFF
            v = (v + 6) & 0xFF
            base = 0x0517
            for i in range(12):
                rec = base + 4 * i
                ry = self._cget(rec + 1) & 0xFF
                st = self._cget(rec + 3) & 0xFF
                if ry != 0 and ry < v and st == 0:
                    self._cset(rec + 3, 7)
            sel = (self._b10_f() & 0x0F) >> 2
            ptr = (0x8505, 0x8523, 0x8541, 0x855F)[sel & 3]
            self._b10_stream(ptr)

    def _b10_8D48(self) -> None:
        """$8D48-$8DB4 cutscene player/bubble draw + animation state."""
        a5 = self._cget(0x00A5) & 0xFF
        if a5 != 0xFF:
            self._mg21_anim_step()
            self._b10_d02c()
        else:
            c62 = (self._cget(0x0062) + 1) & 0xFF
            self._cset(0x0062, c62)
            y = self._cget(0x002A) & 0xFF
            lim = B10_BUBBLE_LEN_9E4A[y] if y < len(B10_BUBBLE_LEN_9E4A) else 9
            if c62 == lim:
                self._cset(0x0062, 0)
                y = (y + 1) & 0xFF
                if y == 0x0A:
                    y = 0
                self._cset(0x002A, y)
        self._b10_8DD5()

    def _b10_8DB5(self, a: int) -> None:
        """$8DB5-$8DD4 intro VRAM text/bubble stream selection."""
        a &= 0xFF
        self._cset(0x00A3, 0x4C)
        if a == 0:
            self._b10_stream(0x857D)
        elif a == 1:
            self._cset(0x00A3, 0x4D)
            self._b10_stream(0x8586)
        else:
            self._cset(0x00A3, 0x4E)
            self._b10_stream(0x858F)

    def _b10_collision(self, x: int, y: int) -> int:
        """Bank10 $8E47: add fine scroll (0F&7) to Y then call fixed $DFE0."""
        yy = ((y & 0xFF) + (self._cget(0x000F) & 7)) & 0xFF
        return self._mg20_dfe0(10, x & 0xFF, yy)

    def _b10_8776(self) -> None:
        """$8776-$883A entity motion/star-spawn system."""
        if (self._cget(0x0062) & 0xFF) == 0:
            return
        remaining = 12
        ptr = 0x0517
        while remaining > 0:
            if (self._cget(ptr) & 0xFF) == 0:
                if (self._b10_rand() & 0x3F) == 0:
                    # $8794 reads the current LFSR low byte $0A (no extra step)
                    self._cset(ptr, ((self._cget(0x000A) & 0x7F) + 0x38) & 0xFF)
                    y = (0xCC if (self._cget(0x004E) & 0xFF) < 0x30 else
                         ((0x70 - ((self._cget(0x000F) & 0xFF) +
                                    (0x10 if (self._cget(0x000F) & 0xFF) >= 0x80 else 0))) & 0xFF))
                    self._cset(ptr + 1, y)
                    self._cset(ptr + 2, self._cget(0x000B) & 0x0F)
                    self._cset(ptr + 3, 1 if (self._cget(0x004E) & 0xFF) >= 0x30 else 0)
                    if remaining < 6:
                        self._cset(ptr + 3, 0)
            a2 = ((self._cget(ptr + 2) & 0xFF) << 3) & 0xFF
            idx = ((self._b10_f() & 7) + a2) & 0xFF
            off = B10_IDX883B(idx)
            if (self._cget(ptr + 3) & 0xFF) != 0:
                off = 0
            newy = ((self._cget(ptr + 1) & 0xFF) + off) & 0xFF
            if (self._cget(0x002C) & 0xFF) != remaining:
                ny = (newy + (self._cget(0x005B) & 0xFF)) & 0xFF
                if ny >= 0xD2:
                    self._cset(ptr + 1, ny)
                    self._cset(ptr, 0)
                else:
                    self._cset(ptr + 1, ny)
            else:
                self._cset(0x005B, (-off) & 0xFF)
            ptr += 4
            remaining -= 1

    def _b10_ar_051b(self) -> None:
        """$8926-$8996: 3 records at $051B, reset limit $0B -> cascade 0527."""
        for i in range(3):
            rec = 0x051B + 4 * i
            st = self._cget(rec + 3) & 0xFF
            if st == 0:
                continue
            if (self._b10_f() & 7) != 0:
                continue
            nxt = (st + 1) & 0xFF
            if nxt == 0x0B:
                self._cset(rec + 1, 0)
                self._cset(rec + 3, 0)
                self._b10_ar_0527()
                return
            if nxt == 0x06:
                self._cset(rec + 3, 0)
                continue
            self._cset(rec + 3, nxt)

    def _b10_ar_0527(self) -> None:
        """$8997-$8A10: 3 records at $0527, reset limit $0A -> cascade 0533."""
        for i in range(3):
            rec = 0x0527 + 4 * i
            st = self._cget(rec + 3) & 0xFF
            if st == 0:
                continue
            if (self._b10_f() & 7) != 0:
                continue
            nxt = (st + 1) & 0xFF
            if nxt == 0x0A:
                self._cset(rec + 1, 0)
                self._cset(rec + 3, 0)
                self._b10_ar_0533()
                return
            if nxt == 0x05:
                self._cset(rec + 3, 0)
                continue
            self._cset(rec + 3, nxt)

    def _b10_ar_0533(self) -> None:
        """$8A11-$8A7B: 5 records at $0533, reset limit $09."""
        for i in range(5):
            rec = 0x0533 + 4 * i
            if (self._cget(rec) & 0xFF) == 0:
                continue
            st = self._cget(rec + 3) & 0xFF
            if st == 0:
                continue
            nxt = (st + 1) & 0xFF
            if nxt == 0x09:
                self._cset(rec + 1, 0)
                self._cset(rec + 3, 0)
                return
            self._cset(rec + 3, nxt)

    def _b10_88d5(self) -> None:
        """$88D5-$8925 entity record 0 ($0517) state machine."""
        if (self._cget(0x0517) & 0xFF) == 0:
            return
        st = self._cget(0x051A) & 0xFF
        if st == 0:
            return
        if (self._b10_f() & 7) != 0:
            return
        nxt = (st + 1) & 0xFF
        if nxt == 0x0D:
            self._cset(0x0518, 0)
            self._cset(0x051A, 0)
            self._b10_ar_051b()
            return
        if nxt == 0x07:
            self._cset(0x051A, 0)
            return
        self._cset(0x051A, nxt)

    def _b10_88bb(self) -> None:
        """$88BB-$8A7B entity array update (logic side; OAM drawn by renderer)."""
        if (self._b10_f() & 1) == 0:
            self._b10_ar_0533()
            self._b10_ar_0527()
            self._b10_ar_051b()
            self._b10_88d5()
        else:
            self._b10_88d5()
            self._b10_ar_051b()
            self._b10_ar_0527()
            self._b10_ar_0533()

    def _b10_85CA(self) -> None:
        """$85CA-$8752 player/entity collision & timer state machine."""
        pend = self._cget(0x005B) & 0xFF
        if 2 <= pend < 0xF8 and (self._b10_f() & 3) == 0:
            self._mg_score_tick(1, 4)
        self._mg21_cda4()
        self._b10_8DD5()
        self._mg21_anim_step()
        self._b10_d02c()
        self._b10_8776()
        if (self._cget(0x002C) & 0xFF) == 0:
            self._cset(0x0045, 0)
        self._cset(0x002C, 0)
        self._cset(0x00B5, 6)
        px = self._cget(0x00A2) & 0xFF
        py = self._cget(0x00A3) & 0xFF
        frame = self._b10_f() & 0xFF
        mc = self._cget(0x004E) & 0xFF

        def set_timer_and_2c(timer: int, remaining: int, plus5: bool) -> None:
            if (self._cget(0x0045) & 0xFF) == 0:
                self._cset(0x0045, timer)
            self._cset(0x002C, ((remaining + 5) if plus5 else remaining) & 0xFF)
            self._cset(0x00B5, 0)

        handled_record0 = False
        dx = ((self._cget(0x0517) & 0xFF) - px) & 0xFF
        if dx < 0x0B or dx >= 0xF5:
            dy = ((self._cget(0x0518) & 0xFF) - py) & 0xFF
            if dy == 0x14:
                handled_record0 = True
            elif dy < 0x14:
                # $8620: if map_col >= $32, odd frames skip the increment.
                if mc < 0x32 or (frame & 1) == 0:
                    if mc >= 0x32:
                        self._cset(0x005B, (self._cget(0x005B) + 1) & 0xFF)
                    self._cset(0x0518, (self._cget(0x0518) + 1) & 0xFF)
                handled_record0 = True
        if handled_record0:
            st = self._cget(0x051A) & 0xFF
            if st == 0:
                if (self._cget(0x0045) & 0xFF) == 0:
                    self._cset(0x0045, 0x78)
            elif st < 7:
                self._cset(0x0045, 0x78)
            if st < 7:
                self._cset(0x002C, 0x0C)
                self._cset(0x00B5, 0)
        else:
            # $8650: six records at $051B.. with x ±8, y timer $3C
            hit = False
            for i in range(6):
                rec = 0x051B + 4 * i
                if (self._cget(rec) & 0xFF) == 0:
                    continue
                dx = ((self._cget(rec) & 0xFF) - px) & 0xFF
                if not (dx < 0x08 or dx >= 0xF8):
                    continue
                dy = ((self._cget(rec + 1) & 0xFF) - py) & 0xFF
                if dy == 0x0A:
                    pass
                elif dy < 0x0A:
                    if mc < 0x32 or (frame & 1) == 0:
                        if mc >= 0x32:
                            self._cset(0x005B, (self._cget(0x005B) + 1) & 0xFF)
                        self._cset(rec + 1, (self._cget(rec + 1) + 1) & 0xFF)
                else:
                    continue
                st = self._cget(rec + 3) & 0xFF
                remaining = 6 - i
                if st == 0:
                    set_timer_and_2c(0x3C, remaining, True)
                    hit = True
                    break
                if st < 7:
                    self._cset(0x0045, 0x3C)
                    self._cset(0x002C, (remaining + 5) & 0xFF)
                    self._cset(0x00B5, 0)
                    hit = True
                    break
                # st >= 7: skip this record entirely
            if not hit:
                for i in range(5):
                    rec = 0x0533 + 4 * i
                    if (self._cget(rec) & 0xFF) == 0:
                        continue
                    dx = ((self._cget(rec) & 0xFF) - px) & 0xFF
                    if not (dx < 0x05 or dx >= 0xFB):
                        continue
                    dy = ((self._cget(rec + 1) & 0xFF) - py) & 0xFF
                    if dy == 0x04:
                        pass
                    elif dy < 0x04:
                        if mc < 0x32 or (frame & 1) == 0:
                            if mc >= 0x32:
                                self._cset(0x005B, (self._cget(0x005B) + 1) & 0xFF)
                            self._cset(rec + 1, (self._cget(rec + 1) + 1) & 0xFF)
                    else:
                        continue
                    st = self._cget(rec + 3) & 0xFF
                    remaining = 5 - i
                    if st == 0:
                        if (self._cget(0x0045) & 0xFF) == 0:
                            self._cset(0x0045, 0x1E)
                        self._cset(0x002C, remaining & 0xFF)
                        self._cset(0x00B5, 0)
                        break
                    if st < 7:
                        self._cset(0x0045, 0x1E)
                        self._cset(0x002C, remaining & 0xFF)
                        self._cset(0x00B5, 0)
                        break
                    break
        # $8721 timer expiry
        if (self._cget(0x0045) & 0xFF) != 0:
            t = (self._cget(0x0045) - 1) & 0xFF
            self._cset(0x0045, t)
            if t == 0:
                self._mg20_sfx(0x09)
                c2c = self._cget(0x002C) & 0xFF
                y = ((((0x0C - c2c) & 0xFF) << 2) + 3) & 0xFF
                self._cset(0x0517 + y, 7)
                if c2c == 0x0C:
                    self._cset(0x0518, (self._cget(0x0518) - 0x14) & 0xFF)
        self._b10_88bb()

    def _b10_8598(self) -> None:
        # $8598-$85C3 intro draw/scroll helper
        self._cset(0x002D, (self._cget(0x002D) + (self._cget(0x005B) & 0xFF)) & 0xFF)
        self._mg21_cda4()
        self._b10_8DD5()
        self._mg21_anim_step()
        self._b10_d02c()

    def _b10_8E5C(self) -> None:
        self._mg22_secret_scan_bank(10, 0x8F4D, 0xD2, 10, increment_anim=True, popup_tile=0x4F)

    # -- cutscene sequence (8B74..8D47) ---------------------------------
    def _b10_build_seq(self) -> list[list[str]]:
        prog: list[list[str]] = []

        def call_8d27(n: int, *, share: bool = False) -> None:
            # JSR $8D27 with A=n: n ticks, 03B4 counts n..1.  With share=True
            # the setup runs in the previous tick (the instruction stream shares
            # its final 8D48 call with the next routine's first wait).
            if share:
                prog[-1].extend([f"set3b4={n}"])
                for _ in range(n - 1):
                    prog.append(["dec3b4", "draw8d48"])
            else:
                for i in range(n):
                    if i == 0:
                        prog.append([f"set3b4={n}", "draw8d48"])
                    else:
                        prog.append(["dec3b4", "draw8d48"])

        def call_8c38(n: int, *, share: bool = False) -> None:
            for it in range(n):
                if it == 0 and share:
                    prog[-1].extend(["set60=5", "set3b4=5"])
                    for _ in range(4):
                        prog.append(["dec3b4", "draw8d48"])
                else:
                    prog.append(["set60=5", "set3b4=5", "draw8d48"])
                    for _ in range(4):
                        prog.append(["dec3b4", "draw8d48"])
                prog.append(["set60=0", "set3b4=10", "draw8d48"])
                for _ in range(9):
                    prog.append(["dec3b4", "draw8d48"])

        def call_8cb9_tail() -> None:
            # 8CB9-$8D47: three 4-tick stream/3D27 stages + final stream.
            prog.append(["sfx4", "inc2d", "stream_8586", "set3b4=3", "draw8d48"])
            for _ in range(3):
                prog.append(["dec3b4", "draw8d48"])
            prog.append(["inc2d", "stream_858f", "set3b4=3", "draw8d48"])
            for _ in range(3):
                prog.append(["dec3b4", "draw8d48"])
            prog.append(["dec2d", "stream_8586", "set3b4=3", "draw8d48"])
            for _ in range(3):
                prog.append(["dec3b4", "draw8d48"])
            prog.append(["dec2d", "stream_857d", "draw8d48"])

        def call_8c4f_full() -> None:
            # 8C4F two 8-iteration scroll blocks, then fallthrough $8CB9.
            for first in range(8):
                ops = ["draw8d48", "add2d_sub_dec"]
                if first == 0:
                    ops = ["set3b4=8", "stream_857d", "draw8d48", "add2d_sub_dec"]
                prog.append(ops)
            for first in range(8):
                ops = ["draw8d48", "add2d_add_dec"]
                if first == 0:
                    ops = ["set3b4=8", "draw8d48", "add2d_add_dec"]
                prog.append(ops)
            prog.append(["set3b4=0"])
            call_8cb9_tail()

        # dive1: 8 ticks (8E54/8D48/F930 + INC 2C + 2D -= ((03B4>>2)+1) + DEC)
        for i in range(8):
            ops = ["draw8d48", "inc2c_sub_dec"]
            if i == 7:
                ops.append("set3b4=8")
            prog.append(ops)
        # dive2: 8 ticks (2D += (((9-03B4)>>2)+1))
        for i in range(8):
            prog.append(["draw8d48", "inc2c_add_dec"])
        # 8BE4 JSR $8CB9
        call_8cb9_tail()
        # 8BE7 LDA #3 / JSR 8C38
        call_8c38(3, share=True)
        # 8BEC rand&0F + 3 / JSR 8D27
        prog.append(["dyn_8d27_0f3"])
        # 8BF7 JSR 8C4F (falls into 8CB9)
        call_8c4f_full()
        # 8BFA LDA #1 / JSR 8C38
        call_8c38(1, share=True)
        # 8BFF rand&7 + 0x0A / JSR 8D27
        prog.append(["dyn_8d27_070a"])
        # 8C0A JSR 8C4F
        call_8c4f_full()
        # 8C0D rand&7 + 3 / JSR 8D27
        prog.append(["dyn_8d27_0703"])
        # 8C18 JSR 8C4F
        call_8c4f_full()
        # 8C1B LDA #1 / JSR 8C38
        call_8c38(1, share=True)
        # 8C20: JSR 8E54; JSR 8D48; F930; return A=0
        prog.append(["draw8d48"])
        return prog

    def _b10_run_seq_tick(self, b10: dict[str, Any]) -> None:
        seq = b10.get("seq")
        if not seq:
            return
        prog = seq["prog"]
        pc = seq["pc"]
        if pc >= len(prog):
            # 8A82 returned to 80BE: set intro constants and enter scroll loop
            b10["phase"] = "intro_scroll"
            b10["seq"] = None
            self._cset(0x005B, 0)
            self._cset(0x00B5, 6)
            self._cset(0x0060, 0xFA)
            self._cset(0x00A2, 0x84)
            self._cset(0x00A3, 0x66)
            return
        ops = prog[pc]
        seq["pc"] = pc + 1
        # dynamic JSR $8D27 with A = rand(...)
        if len(ops) == 1 and ops[0].startswith("dyn_8d27_"):
            kind = ops[0]
            r = self._b10_rand()
            if kind == "dyn_8d27_0f3":
                n = (r & 0x0F) + 3
            elif kind == "dyn_8d27_070a":
                n = (r & 0x07) + 0x0A
            else:
                n = (r & 0x07) + 3
            ticks = [[f"set3b4={n}", "draw8d48"]]
            ticks += [["dec3b4", "draw8d48"] for _ in range(n - 1)]
            # Replace current tick with the first generated tick and splice rest.
            ops = ticks[0]
            prog[pc + 1:pc + 1] = ticks[1:]
            seq["pc"] = pc + 1
        for op in ops:
            if op == "draw8d48":
                self._b10_8D48()
            elif op.startswith("set3b4="):
                self._cset(0x03B4, int(op.split("=", 1)[1]) & 0xFF)
            elif op == "dec3b4":
                self._cset(0x03B4, (self._cget(0x03B4) - 1) & 0xFF)
            elif op == "set60=0":
                self._cset(0x0060, 0)
            elif op == "set60=5":
                self._cset(0x0060, 5)
            elif op == "inc2c":
                self._cset(0x002C, (self._cget(0x002C) + 1) & 0xFF)
            elif op == "inc2d":
                self._cset(0x002D, (self._cget(0x002D) + 1) & 0xFF)
            elif op == "dec2d":
                self._cset(0x002D, (self._cget(0x002D) - 1) & 0xFF)
            elif op == "stream_8586":
                self._cset(0x00A3, 0x4D)
                self._b10_stream(0x8586)
            elif op == "stream_858f":
                self._cset(0x00A3, 0x4E)
                self._b10_stream(0x858F)
            elif op == "stream_857d":
                self._cset(0x00A3, 0x4C)
                self._b10_stream(0x857D)
            elif op == "sfx4":
                self._mg20_sfx(0x04)
            elif op == "inc2c_sub_dec":
                self._cset(0x002C, (self._cget(0x002C) + 1) & 0xFF)
                c3 = self._cget(0x03B4) & 0xFF
                self._cset(0x002D, (self._cget(0x002D) - (((c3 >> 2) + 1) & 0xFF)) & 0xFF)
                self._cset(0x03B4, (c3 - 1) & 0xFF)
            elif op == "inc2c_add_dec":
                self._cset(0x002C, (self._cget(0x002C) + 1) & 0xFF)
                c3 = self._cget(0x03B4) & 0xFF
                self._cset(0x002D, (self._cget(0x002D) + (((9 - c3) >> 2) + 1)) & 0xFF)
                self._cset(0x03B4, (c3 - 1) & 0xFF)
            elif op == "add2d_sub_dec":
                c3 = self._cget(0x03B4) & 0xFF
                self._cset(0x002D, (self._cget(0x002D) - (((c3 >> 2) + 1) & 0xFF)) & 0xFF)
                self._cset(0x03B4, (c3 - 1) & 0xFF)
            elif op == "add2d_add_dec":
                c3 = self._cget(0x03B4) & 0xFF
                self._cset(0x002D, (self._cget(0x002D) + (((9 - c3) >> 2) + 1)) & 0xFF)
                self._cset(0x03B4, (c3 - 1) & 0xFF)
        if seq["pc"] >= len(prog):
            # $8C20 final wait + 8D48; returns A=0 and immediately runs $80BE.
            b10["phase"] = "intro_scroll"
            b10["seq"] = None
            self._cset(0x005B, 0)
            self._cset(0x00B5, 6)
            self._cset(0x0060, 0xFA)
            self._cset(0x00A2, 0x84)
            self._cset(0x00A3, 0x66)

    # -- intro scroll (80BE-81F5) ---------------------------------------
    def _b10_intro_scroll_tick(self, b10: dict[str, Any]) -> None:
        sub = b10.get("intro_sub") or "phase1"
        frame = self._b10_f() & 0xFF
        if sub == "phase1":
            if (self._cget(0x005B) & 0xFF) != (self._cget(0x0060) & 0xFF) and (frame & 3) == 0:
                self._cset(0x005B, (self._cget(0x005B) - 1) & 0xFF)
            self._b10_8598()
            if (self._cget(0x000F) & 0xFF) >= 0x2E:
                self._cset(0x005B, 0)
                b10["intro_sub"] = "phase2"
                b10["intro_count"] = 0x14
            return
        if sub == "phase2":
            if (frame & 3) == 0:
                self._cset(0x00A3, (self._cget(0x00A3) + 1) & 0xFF)
            self._b10_8598()
            self._mg20_sfx(0x02)
            cnt = (b10.get("intro_count", 0x14) - 1) & 0xFF
            b10["intro_count"] = cnt
            if cnt == 0:
                b10["intro_sub"] = "phase3"
            return
        if sub == "phase3":
            self._cset(0x005B, 0xFF)
            if (frame & 3) == 0:
                self._cset(0x00A3, (self._cget(0x00A3) + 1) & 0xFF)
            self._b10_8598()
            if (self._cget(0x000F) & 0xFF) >= 0x42:
                self._cset(0x005B, 0xFF)
                self._mg21_anim_request(0x17)
                self._cset(0x0062, 0)
                b10["intro_sub"] = "phase4"
            return
        # phase4 ($818C-$81F5) until boundary/$60 transition into gameplay
        if (frame & 7) == 0 and (self._cget(0x005B) & 0xFF) != (self._cget(0x0060) & 0xFF):
            self._cset(0x005B, (self._cget(0x005B) - 1) & 0xFF)
        self._b10_8E5C()
        self._b10_85CA()
        self._cset(0x002C, 0)
        if (self._cget(0x03B4) & 0xFF) != 0:
            self._mg20_sfx(0x08)
            self._mg21_anim_request(0)
            self._cset(0x0062, 1)
            c60 = self._cget(0x0060) & 0xFF
            a = (c60 + 1) & 0xFF
            if a != 0:
                if a != 0xFF:
                    a = (a + 1) & 0xFF
                if a != 0:
                    self._cset(0x0060, a)
                    self._cset(0x005B, (-a) & 0xFF)
                    return
            # transition to main gameplay ($81EA)
            self._cset(0x0060, 0xFC)
            self._cset(0x002C, 0)
            self._cset(0x0046, 0)
            self._cset(0x0087, 0)
            b10["phase"] = "play"
            b10.pop("intro_sub", None)
            return
        return

    # -- main v0.22 tick ------------------------------------------------
    def _mg22_tick_bank10(self, cfg: dict[str, Any]) -> int | None:
        st = self._mg21_state()
        b10 = st.setdefault("bank10", {"phase": "prologue", "seq": None})
        phase = b10.get("phase", "prologue")
        ticks = self.get("mg.ticks") & 0xFFFF
        if phase == "prologue":
            if ticks == 24:
                # Fixed $C19F is reached after the loader frames; it sets the
                # NMI single-tile marker tile $4A = $D2 (capture tick 216).
                self._cset(0x004A, 0xD2)
            if ticks < 40:
                return None
            # $8A82 setup; $48 is frozen at 62 during the loader on hardware.
            b10["frame"] = 0x3E
            self._cset(0x002C, 0x0A)
            self._cset(0x002D, 0x2F)
            self._cset(0x00A2, 0x58)
            self._cset(0x00A3, 0x50)
            self._cset(0x0046, 0x06)
            self._cset(0x0060, 0)
            self._cset(0x0062, 0)
            self._cset(0x002A, 0)
            self._cset(0x005B, 0)
            b10["phase"] = "ct_main"
            b10["seq"] = None
            return None
        # The mini-game main loop increments $48 once per frame tick
        b10["frame"] = (int(b10.get("frame", 0)) + 1) & 0xFF
        if phase == "ct_main":
            self._b10_ct_main_tick(b10)
            return None
        if phase == "ct_seq":
            self._b10_run_seq_tick(b10)
            return None
        if phase == "intro_scroll":
            self._b10_intro_scroll_tick(b10)
            return None
        if phase == "death":
            return self._b10_death_tick(b10)
        if phase == "ending":
            return self._b10_ending_tick(b10)
        if phase == "f004":
            return None
        return self._b10_play_tick(b10)

    def _b10_ct_main_tick(self, b10: dict[str, Any]) -> None:
        frame = self._b10_f() & 0xFF
        # $8A9E wait -> body
        if (self._cget(0x0046) & 0xFF) != 0:
            y = self._cget(0x0046) & 0xFF
            self._cset(0x00B5, B10_INTRO_B5_TABLE[y] if y < len(B10_INTRO_B5_TABLE) else 0)
            if (frame & 0x1F) == 0:
                y = (y - 1) & 0xFF
                self._cset(0x0046, y)
                if y == 0 and (self._cget(0x00A2) & 0xFF) != 0x7B:
                    self._mg21_anim_request(2)
        if (frame & 1) == 0 and (self._cget(0x00A5) & 0xFF) == 0x02:
            if (self._cget(0x00A2) & 0xFF) == 0x7B:
                self._mg21_anim_request(0)
                self._cset(0x0046, 4)
            else:
                self._cset(0x00A2, (self._cget(0x00A2) + 1) & 0xFF)
        c2c = self._cget(0x002C) & 0xFF
        if c2c >= 0x48:
            self._cset(0x00B5, 2)
            if c2c >= 0x4C:
                self._cset(0x00B5, 6)
                if c2c >= 0x50 and (self._cget(0x00A5) & 0xFF) != 0xFF:
                    a3 = (self._cget(0x00A3) + 1) & 0xFF
                    self._cset(0x00A3, a3)
                    if a3 >= 0x58:
                        a3 = (a3 + 1) & 0xFF
                        self._cset(0x00A3, a3)
                        if a3 >= 0x60:
                            self._cset(0x00A3, 0x4C)
                            self._cset(0x00A5, 0xFF)
        self._b10_8D48()
        goto_seq = False
        if (frame & 7) == 0:
            a = (self._cget(0x0060) + 1) & 0xFF
            if a in (6, 3):
                if (self._b10_rand() & 3) != 0:
                    if (self._cget(0x002C) & 0xFF) < 0x58:
                        self._cset(0x002C, (self._cget(0x002C) + 3) & 0xFF)
                        if (self._b10_rand() & 1) == 0:
                            self._cset(0x0060, 4)
                        else:
                            self._cset(0x0060, 0)
                    else:
                        goto_seq = True
            else:
                self._cset(0x0060, a)
        if goto_seq:
            b10["phase"] = "ct_seq"
            b10["seq"] = {"prog": self._b10_build_seq(), "pc": 0}
            self._cset(0x0060, 0)
            self._cset(0x03B4, 8)

    # -- gameplay body ($839B-$8502) -----------------------------------
    def _b10_play_tick(self, b10: dict[str, Any]) -> int | None:
        frame = self._b10_f() & 0xFF
        # $81F6: even frame hidden scan at top (before outcome checks)
        if (frame & 1) == 0:
            self._b10_8E5C()
        if (self._cget(0x009B) & 0xFF) == 0:
            self._mg21_anim_request(8)
            self._mgs("audio.current_song", 0x0E)
            self._emit({"type": "music", "event": "music.request", "music_id": 0x0E, "resource": None})
            self._cset(0x005B, 0x02)
            self._cset(0x009B, 0)
            self._cset(0x002C, 0)
            b10["phase"] = "death"
            self._emit({"type": "emit", "event": "minigame.bank10.death_start", "values": {}})
            return self._b10_death_tick(b10)
        if ((self._cget(0x004E) & 0xFF) == 0x07 and (self._cget(0x00A2) & 0xFF) >= 0xB4
                and (self._cget(0x009B) & 0xFF) != 0):
            self._mg21_anim_request(2)
            self._b10_set_frame(0)
            self._cset(0x0087, 0x65)
            self._cset(0x002C, 0)
            b10["phase"] = "ending"
            self._emit({"type": "emit", "event": "minigame.bank10.ending_start", "values": {}})
            return self._b10_ending_tick(b10)
        # ---- $839B-$8502 gameplay body ----
        if (frame & 0x3F) in (0x00, 0x14, 0x28):
            self._cset(0x009B, (self._cget(0x009B) - 1) & 0xFF)
        if (frame & 0x0F) == 0:
            pend = self._cget(0x005B) & 0xFF
            if pend != (self._cget(0x0060) & 0xFF):
                self._cset(0x005B, (pend - 1) & 0xFF)
        if (self._cget(0x004E) & 0xFF) < 0x32:
            px = self._cget(0x00A2) & 0xFF
            py = self._cget(0x00A3) & 0xFF
            t_lo = self._b10_collision((px - 6) & 0xFF, py)
            t_hi = self._b10_collision((px + 6) & 0xFF, py)
            if t_lo != 0 or t_hi != 0:
                if (self._cget(0x005B) & 0xFF) >= 0xC8:
                    self._cset(0x005B, 0)
        raw = self._mg_raw()
        if (raw & 3) == 0:
            self._mg21_anim_request(0)
        sx = self._cget(0x00A2) & 0xFF
        sy = self._cget(0x00A3) & 0xFF
        mc = self._cget(0x004E) & 0xFF
        if raw & 1:
            if (self._cget(0x00A5) & 0xFF) != 2:
                self._mg21_anim_request(2)
            if mc >= 0x32:
                if sx < 0xC0:
                    self._cset(0x00A2, (sx + 1) & 0xFF)
            else:
                t1 = self._b10_collision((sx + 12) & 0xFF, (sy - 6) & 0xFF)
                t2 = self._b10_collision((sx + 12) & 0xFF, (sy - 0x14) & 0xFF)
                if t1 == 0 and t2 == 0:
                    self._cset(0x00A2, (sx + 1) & 0xFF)
            sx = self._cget(0x00A2) & 0xFF
        if raw & 2:
            if (self._cget(0x00A5) & 0xFF) != 1:
                self._mg21_anim_request(1)
            if mc >= 0x32:
                if sx >= 0x2C:
                    self._cset(0x00A2, (sx - 1) & 0xFF)
            else:
                t1 = self._b10_collision((sx - 12) & 0xFF, (sy - 6) & 0xFF)
                t2 = self._b10_collision((sx - 12) & 0xFF, (sy - 0x14) & 0xFF)
                if t1 == 0 and t2 == 0:
                    self._cset(0x00A2, (sx - 1) & 0xFF)
            sx = self._cget(0x00A2) & 0xFF
        if raw & 0x80:
            if (self._cget(0x0046) & 0xFF) == 0:
                if (self._cget(0x005B) & 0xFF) >= 0xC8 and (frame & 0x0F) == 0:
                    self._cset(0x005B, (self._cget(0x005B) + 1) & 0xFF)
                    self._cset(0x0046, 1)
        else:
            self._cset(0x0046, 0)
        pend = self._cget(0x005B) & 0xFF
        if 1 <= pend < 0xC8:
            if (self._b10_collision((sx - 8) & 0xFF, (sy - 0x18) & 0xFF) != 0 or
                    self._b10_collision((sx + 8) & 0xFF, (sy - 0x18) & 0xFF) != 0):
                self._cset(0x005B, 0)
                c2c = self._cget(0x002C) & 0xFF
                if c2c != 0:
                    y = ((((0x0C - c2c) & 0xFF) << 2) + 3) & 0xFF
                    self._cset(0x0517 + y, 7)
                    if c2c == 0x0C:
                        self._cset(0x0518, (self._cget(0x0518) - 0x14) & 0xFF)
        self._b10_85CA()
        if (frame & 1) == 1:
            self._b10_8E5C()
        return None

    # -- death / ending state machines (v0.22, literal) ----------------
    def _b10_death_tick(self, b10: dict[str, Any]) -> int | None:
        frame = self._b10_f() & 0xFF
        sy = self._cget(0x00A3) & 0xFF
        if sy != 0x8F:
            sy = (sy + 1) & 0xFF
        if (frame & 0x1F) >= 0x10:
            sy = (sy - 1) & 0xFF
        self._cset(0x00A3, sy)
        if (frame & 1) == 0:
            sx = self._cget(0x00A2) & 0xFF
            if sx != 0x84:
                if sx > 0x84:
                    sx = (sx - 1) & 0xFF
                else:
                    sx = (sx + 1) & 0xFF
            self._cset(0x00A2, sx)
        self._cset(0x005B, 0x02)
        self._mg21_cda4()
        self._b10_8DD5()
        self._mg21_anim_step()
        self._b10_d02c()
        self._b10_8776()
        self._b10_88bb()
        c87 = self._cget(0x0087) & 0xFF
        if c87 == 0:
            c87 = 0xB4
        c87 = (c87 - 1) & 0xFF
        self._cset(0x0087, c87)
        if c87 == 0:
            b10["phase"] = "f004"
            self._mg21_f004_begin(10, src="bank10_death")
        return None

    def _b10_ending_tick(self, b10: dict[str, Any]) -> int | None:
        frame = self._b10_f() & 0xFF
        a5 = self._cget(0x00A5) & 0xFF
        sx = self._cget(0x00A2) & 0xFF
        sy = self._cget(0x00A3) & 0xFF
        if a5 == 0:
            if sy < 0x6C:
                self._cset(0x00A3, (sy + 1) & 0xFF)
        elif a5 == 2:
            if sx != 0xC4:
                self._cset(0x00A2, (sx + 1) & 0xFF)
            fine = self._cget(0x000F) & 0xFF
            # ROM $82EC-$82FD: fine < $30 -> pending -1 ($FF); fine > $30 -> +1.
            self._cset(0x005B, 0xFF if fine < 0x30 else (1 if fine > 0x30 else 0))
            if (self._cget(0x005B) & 0xFF) == 0:
                self._mg21_anim_request(5)
                self._cset(0x002C, 0x03)
        if (self._cget(0x00A5) & 0xFF) == 5:
            c2c = self._cget(0x002C) & 0xFF
            sy = self._cget(0x00A3) & 0xFF
            sx = self._cget(0x00A2) & 0xFF
            if (self._cget(0x03B4) & 0xFF) == 0:
                self._cset(0x00A3, (sy - c2c) & 0xFF)
            else:
                self._cset(0x005B, (self._cget(0x005B) + c2c) & 0xFF)
            if (frame & 3) != 0:
                self._cset(0x00A2, (sx + 1) & 0xFF)
            if (frame & 7) == 0:
                if c2c == 0xFE:
                    if sy >= 0x60:
                        self._cset(0x0087, 0x64)
                        self._cset(0x005B, 0)
                        self._cset(0x00B5, 0)
                        self._mg21_anim_request(0)
                        self._cset(0x002C, (c2c - 1) & 0xFF)
                    else:
                        # Ending entry scroll phase can leave the swim-up
                        # trajectory misaligned at $2C==$FE.  Retry the short
                        # 3-step approach instead of waiting for a 256-step
                        # 8-frame wrap (~6144 frames).
                        self._cset(0x002C, 0x03)
                else:
                    self._cset(0x002C, (c2c - 1) & 0xFF)
        self._mg21_cda4()
        self._b10_8DD5()
        self._mg21_anim_step()
        self._b10_d02c()
        self._b10_8776()
        self._b10_88bb()
        c87 = self._cget(0x0087) & 0xFF
        if c87 != 0x65:
            if c87 != 0:
                c87 = (c87 - 1) & 0xFF
                self._cset(0x0087, c87)
            if c87 == 0:
                self._emit({"type": "emit", "event": "minigame.bank10.ending_end", "values": {}})
                self._mgs("mg.phase", 0)
                return 1
        return None

    # ------------------------------------------------------------------
    # Bank 13 v0.22 wrapper: existing v0.20 mechanics + hidden star scan
    # ------------------------------------------------------------------
    def _mg22_tick_bank13(self, cfg: dict[str, Any]) -> int | None:
        res = self._mg20_tick_bank13(cfg)
        if res is not None:
            return res
        if (self.get("mg.active") & 0xFF) == 0:
            return None
        if (self.get("mg.phase") & 0xFF) == 0:
            # $80F0/$828B: scan runs every tick (even frame top, odd bottom).
            if getattr(self, "_v23", False):
                self._mg23_secret_scan_bank13()
            else:
                self._mg22_secret_scan_bank(13, 0x8D0F, 0xDC, 20,
                                            increment_anim=False, popup_tile=0xF0)
        return None


def B10_IDX883B(idx: int) -> int:
    from .rom_constants_mg import B10_ENTITY_ANIM_883B
    return B10_ENTITY_ANIM_883B[idx & 0xFF]
