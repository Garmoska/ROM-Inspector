"""Semantic model of the Dizzy NES bank-8 APU music/SFX driver ($93A2-$9961).

The driver operates on a 256-byte state page mirroring original RAM $0300-$03FF
(offsets relative to $0300). Table data is supplied by the Game IR resource
manager; the pure functions here contain no ROM or emulator dependency.

Confirmed against natural-input original-game captures: exact driver RAM state and
APU register-write sequences for the full Phase 10 scenario (2,002 frames,
31,540 captured APU-register writes of which the driver/queue writes are
compared exactly).
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

FIELD_OFFSETS: dict[str, int] = {
    "vibrato_active": 0x02, "arp_active": 0x03, "bend_mode": 0x04, "cmd_offset": 0x05,
    "bend_rate": 0x12, "duration_reload": 0x13, "arp_index": 0x14, "track_lo": 0x15,
    "track_hi": 0x22, "pattern_pos": 0x23, "duration_counter": 0x24, "instrument": 0x25,
    "note_low_cur": 0x34, "note_low_base": 0x35, "note_high_base": 0x36, "note_high_cur": 0x37,
    "note": 0x44, "arp_length": 0x45, "arp_step": 0x46, "vib_phase": 0x47,
    "vib_step": 0x54, "vib_phase_len": 0x55, "vib_phase_counter": 0x56,
    "last_note": 0x65, "slide_delay": 0x66, "slide_delay_counter": 0x67,
    "fade_in_interval": 0x75, "fade_in_counter": 0x76, "fade_out_interval": 0x77,
    "fade_out_counter": 0x84, "release_rate": 0x85, "envelope_target": 0x86, "envelope_current": 0x87,
    "saved_arp_active": 0x94, "saved_slide_delay": 0x95, "saved_instrument": 0x96, "sfx_id": 0x97,
    "sfx_duration": 0xA4, "sfx_active": 0xA7,
}
CHANNEL_OFFSETS = (0, 4, 8, 12)
GLOBAL_OFFSETS = {
    "song_request": 0x00, "tempo_reload": 0x32, "tempo_counter": 0x33,
    "song_current": 0xCE, "song_pending": 0xCF, "song_countdown": 0xD0, "last_sfx_id": 0xD5,
}


class ApuDriverCore:
    """Pure deterministic bank-8 APU driver over a 256-byte state page."""

    def __init__(self, tables: Mapping[str, Sequence[int]], state: bytearray | None = None):
        self.t = dict(tables)
        self.state = bytearray(0x100) if state is None else state
        self.writes: list[tuple[int, int]] = []
        self.force_audio = 0
        self.pause = 0
        self.region = 0
        self.pal_div = 0

    # -- state access ---------------------------------------------------
    def r(self, addr: int) -> int:
        return self.state[addr - 0x0300]

    def w(self, addr: int, value: int) -> None:
        self.state[addr - 0x0300] = value & 0xFF

    def apu(self, addr: int, value: int) -> None:
        self.writes.append((addr, value & 0xFF))

    def tab(self, name: str, index: int) -> int:
        arr = self.t[name]
        if index < 0 or index >= len(arr):
            raise IndexError(f"audio table {name} index {index} out of range ({len(arr)})")
        return arr[index] & 0xFF

    def mem(self, addr: int) -> int:
        """Read the song/pattern data regions addressed through driver pointers."""
        for name in ("pattern_region", "arp_sequences", "arp_pointers", "music_instruments",
                     "sfx_instruments", "sfx_fixed_table"):
            b = int(self.t[name + "_base_cpu"])
            arr = self.t[name]
            if b <= addr < b + len(arr):
                return arr[addr - b] & 0xFF
        raise IndexError(f"driver data address ${addr:04X} outside declared regions")

    def path(self, path: Sequence[int]) -> int:
        """F9AE/F9C3-style indirect table/index helper used by loop code."""
        idx = path[0]
        return self.tab(path[1], idx)

    # -- song request / SFX trigger APIs --------------------------------
    def eff0(self, song: int) -> None:
        """Fixed-bank $EFF0 song request API (also emits its APU writes)."""
        song &= 0xFF
        self.w(0x0300, song)
        self.w(0x03CE, song)
        self.w(0x03D0, 0)
        self.apu(0x4011, 0)
        self.apu(0x4015, 0x0F)

    def sfx_trigger(self, sfx_id: int) -> None:
        """Fixed-bank $F98D SFX trigger: choose slot ($0397+Y) and write slot/last id ($03D5)."""
        sfx_id &= 0xFF
        offset = self.tab("sfx_channel_fixed", sfx_id)
        if offset == 0:
            offset = self.tab("sfx_channel_by_song", self.r(0x03CE))
        self.w(0x03D5, sfx_id)
        self.w(0x0397 + offset, sfx_id)

    # -- per-frame driver entry -----------------------------------------
    def tick(self) -> list[tuple[int, int]]:
        self.writes = []
        if self.force_audio == 0 and self.pause != 0:
            self.apu(0x4015, 0)
            return self.writes
        if self.region != 0:
            self.pal_div = (self.pal_div + 1) & 0xFF
            if self.pal_div >= 5:
                self.pal_div = 0
                self.channel_loop()
        self.channel_loop()
        return self.writes

    def channel_loop(self) -> None:
        self.apu(0x4015, 0x0F)
        for x in CHANNEL_OFFSETS:
            self.channel_tick(x)

    def channel_tick(self, x: int) -> None:
        if self.r(0x0300) == 0:
            self.apu(0x4015, 0)
            return
        if self.r(0x0300) != 0xAB:
            self.new_song_init(self.r(0x0300))
            return
        self.channel_body(x)

    def new_song_init(self, song: int) -> None:
        for ch, x in enumerate(CHANNEL_OFFSETS):
            self.w(0x0315 + x, self.tab(f"song_ch{ch}_lo", song))
            self.w(0x0322 + x, self.tab(f"song_ch{ch}_hi", song))
        self.w(0x0332, self.tab("tempo", song))
        for addr in range(0x400F, 0x3FFF, -1):
            self.apu(addr, 0)
        self.apu(0x400C, 0x10)
        self.apu(0x4015, 0x0F)
        for addr in (0x0323, 0x0327, 0x032B, 0x032F, 0x0324, 0x0328, 0x032C, 0x0330,
                     0x0305, 0x0309, 0x030D, 0x0311, 0x0397, 0x039B, 0x039F, 0x03A3):
            self.w(addr, 0)
        self.w(0x0333, 1)
        self.tail(0)

    def channel_body(self, x: int) -> None:
        sfx = self.r(0x0397 + x)
        if sfx != 0 and sfx != 0xAB:
            self.sfx_play(x, sfx)
            return
        self.after_sfx_dispatch(x)

    def after_sfx_dispatch(self, x: int) -> None:
        if self.r(0x0333) == 0:
            self.w(0x0324 + x, (self.r(0x0324 + x) - 1) & 0xFF)
            if self.r(0x0324 + x) & 0x80:
                self.duration_expired(x)
                return
        self.env_path(x)

    def duration_expired(self, x: int) -> None:
        sfx = self.r(0x0397 + x)
        if sfx == 0 or sfx != 0xAB:
            self.fetch_command(x)
            return
        if self.r(0x03A4 + x) != 0:
            self.fetch_command(x)
            return
        self.w(0x0397 + x, 0)
        self.sfx_restore(x)
        self.fetch_command(x)

    def fetch_command(self, x: int) -> None:
        ptr = self.r(0x0315 + x) | (self.r(0x0322 + x) << 8)
        pos = self.r(0x0323 + x)
        pat_id = self.mem(ptr + pos)
        stream = self.tab("pattern_ptr_lo", pat_id) | (self.tab("pattern_ptr_hi", pat_id) << 8)
        if self.r(0x0397 + x) == 0:
            self.w(0x0304 + x, 0)
        while True:
            y = self.r(0x0305 + x)
            a = self.mem(stream + y)
            if a == 0:
                self.note_setup(x, stream, 0)
                return
            if a >= 0xFE:
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                y = self.r(0x0305 + x)
                self.w(0x0332, self.mem(stream + y))
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            if a >= 0xFD:
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                y = self.r(0x0305 + x)
                self._arp_setup_ch(x, self.mem(stream + y))
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            if a >= 0xFB:
                if self.r(0x0397 + x) != 0:
                    # Unreachable in verified data/SFX paths; advance instead of spinning.
                    self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                    continue
                self.w(0x0304 + x, 1 if a == 0xFB else 2)
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                y = self.r(0x0305 + x)
                self.w(0x0312 + x, self.mem(stream + y))
                self.w(0x0303 + x, 0)
                self.w(0x0302 + x, 0)
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            if a >= 0xFA:
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                y = self.r(0x0305 + x)
                v = (self.mem(stream + y) << 3) & 0xFF
                self.w(0x0396 + x, v)
                if self.r(0x0397 + x) == 0:
                    self.w(0x0325 + x, v)
                    self.w(0x0366 + x, 0)
                    self.w(0x0302 + x, 0)
                    self.w(0x0303 + x, 0)
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            if a >= 0xF9:
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                y = self.r(0x0305 + x)
                v = self.mem(stream + y)
                self.w(0x0395 + x, v)
                if self.r(0x0397 + x) == 0:
                    self.w(0x0366 + x, v)
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            if a >= 0x70:
                self.w(0x0313 + x, a - 0x70)
                self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
                continue
            self.note_setup(x, stream, a)
            return

    def note_setup(self, x: int, stream: int, note: int) -> None:
        self.w(0x0344 + x, note)
        self.w(0x0324 + x, self.r(0x0313 + x))
        if self.r(0x0397 + x) != 0:
            self.after_note_tail(x, stream)
            return
        if note == 0:
            self.w(0x0344 + x, self.r(0x0365 + x))
            v = self.r(0x0385 + x)
            self.w(0x0377 + x, v)
            self.w(0x0384 + x, v)
            self.after_note_tail(x, stream)
            return
        self.w(0x0365 + x, note)
        hi = self.tab("period_high", note)
        lo = self.tab("period_low", note)
        self.apu(0x4003 + x, hi)
        self.w(0x0336 + x, hi)
        self.w(0x0337 + x, hi)
        self.apu(0x4002 + x, lo)
        self.w(0x0335 + x, lo)
        self.w(0x0334 + x, lo)
        self.apu(0x4001 + x, 0)
        self.w(0x0387 + x, 0)
        self.instrument_loader(x)
        if self.r(0x0375 + x) == 0:
            self.w(0x0387 + x, self.r(0x0386 + x))
        y = self.r(0x0325 + x)
        self.apu(0x4000 + x, self.mem(0xADB3 + y) | self.r(0x0387 + x))
        self.w(0x0367 + x, self.r(0x0366 + x))
        self.after_note_tail(x, stream)

    def after_note_tail(self, x: int, stream: int) -> None:
        self.w(0x0305 + x, (self.r(0x0305 + x) + 1) & 0xFF)
        y = self.r(0x0305 + x)
        if self.mem(stream + y) == 0xFF:
            self.w(0x0305 + x, 0)
            self.w(0x0323 + x, (self.r(0x0323 + x) + 1) & 0xFF)
            lst = self.r(0x0315 + x) | (self.r(0x0322 + x) << 8)
            if self.mem(lst + self.r(0x0323 + x)) == 0xFF:
                self.w(0x0323 + x, 0)
        if self.r(0x0397 + x) != 0 or self.r(0x0365 + x) == 0:
            self.env_path(x)
            return
        y = self.r(0x0325 + x)
        if self.r(0x0304 + x) != 0:
            self.bend_section(x)
            return
        v = self.mem(0xADB7 + y)
        if v != 0:
            self.w(0x0304 + x, v)
            self.w(0x0312 + x, self.mem(0xADB6 + y))
            self.bend_section(x)
            return
        v = self.mem(0xADB4 + y)
        if v != 0:
            self.vibrato_setup(x, v, is_sfx=False)
            return
        self.w(0x0302 + x, 0)
        self.tail(x)

    def instrument_loader(self, x: int) -> None:
        y = self.r(0x0325 + x)
        sfx = self.r(0x0397 + x) != 0
        b0 = self.mem((0x9C32 if sfx else 0xADB1) + y)
        self.w(0x0377 + x, b0 & 0x0F)
        self.w(0x0384 + x, b0 & 0x0F)
        self.w(0x0375 + x, b0 >> 4)
        self.w(0x0376 + x, b0 >> 4)
        b1 = self.mem((0x9C33 if sfx else 0xADB2) + y)
        self.w(0x0385 + x, b1 & 0x0F)
        self.w(0x0386 + x, b1 >> 4)

    def _arp_setup_ch(self, x: int, operand: int) -> None:
        self.w(0x0314 + x, operand & 0x0F)
        self.w(0x0345 + x, operand >> 4)
        self.w(0x0346 + x, 0)
        self.w(0x0302 + x, 0)
        self.w(0x0303 + x, 1)

    def vibrato_setup(self, x: int, step: int, is_sfx: bool) -> None:
        self.w(0x0354 + x, step)
        y = self.r(0x0325 + x)
        plen = self.mem((0x9C36 if is_sfx else 0xADB5) + y)
        self.w(0x0355 + x, plen)
        self.w(0x0356 + x, plen)
        self.w(0x0347 + x, 0)
        self.w(0x0302 + x, 1)
        if is_sfx:
            self.after_sfx_dispatch(x)
        else:
            self.tail(x)

    def env_path(self, x: int) -> None:
        if self.r(0x0375 + x) != 0:
            self.w(0x0376 + x, (self.r(0x0376 + x) - 1) & 0xFF)
            if self.r(0x0376 + x) == 0:
                self.w(0x0376 + x, self.r(0x0375 + x))
                self.w(0x0387 + x, (self.r(0x0387 + x) + 1) & 0xFF)
                if self.r(0x0387 + x) == self.r(0x0386 + x):
                    self.w(0x0375 + x, 0)
        if self.r(0x0377 + x) != 0:
            self.w(0x0384 + x, (self.r(0x0384 + x) - 1) & 0xFF)
            if self.r(0x0384 + x) == 0:
                self.w(0x0384 + x, self.r(0x0377 + x))
                self.w(0x0387 + x, (self.r(0x0387 + x) - 1) & 0xFF)
                if self.r(0x0387 + x) == 0:
                    self.w(0x0377 + x, 0)
        y = self.r(0x0325 + x)
        base = self.mem((0x9C34 if self.r(0x0397 + x) != 0 else 0xADB3) + y)
        self.apu(0x4000 + x, base | self.r(0x0387 + x))
        self.arp_section(x)

    def arp_section(self, x: int) -> None:
        if self.r(0x0303 + x) == 0:
            self.vibrato_section(x)
            return
        idx = self.r(0x0314 + x) * 2
        ptr = self.mem(0x997A + idx) | (self.mem(0x997B + idx) << 8)
        if self.r(0x0346 + x) == self.r(0x0345 + x):
            self.w(0x0346 + x, 0)
        y = self.r(0x0346 + x)
        note = (self.r(0x0344 + x) + self.mem(ptr + y)) & 0xFF
        self.apu(0x4002 + x, self.tab("period_low", note))
        self.apu(0x4003 + x, self.tab("period_high", note))
        self.w(0x0346 + x, (self.r(0x0346 + x) + 1) & 0xFF)
        self.tail(x)

    def vibrato_section(self, x: int) -> None:
        if self.r(0x0302 + x) == 0:
            self.bend_section(x)
            return
        if self.r(0x0367 + x) != 0:
            self.w(0x0367 + x, (self.r(0x0367 + x) - 1) & 0xFF)
            self.bend_section(x)
            return
        phase = self.r(0x0347 + x)
        if phase in (0, 3):
            total = self.r(0x0334 + x) + self.r(0x0354 + x)
            self.w(0x0334 + x, total & 0xFF)
            self.apu(0x4002 + x, total & 0xFF)
            if total > 0xFF:
                self.w(0x0337 + x, (self.r(0x0337 + x) + 1) & 0xFF)
                self.apu(0x4003 + x, self.r(0x0337 + x))
            self.phase_tick_add(x)
        else:
            lo = self.r(0x0334 + x)
            step = self.r(0x0354 + x)
            total = (lo - step) & 0xFF
            self.w(0x0334 + x, total)
            self.apu(0x4002 + x, total)
            if lo < step:
                # Original $973F increments the high byte on borrow (confirmed by captures).
                self.w(0x0337 + x, (self.r(0x0337 + x) + 1) & 0xFF)
                self.apu(0x4003 + x, self.r(0x0337 + x))
            self.phase_tick_sub(x)

    def phase_tick_add(self, x: int) -> None:
        self.w(0x0356 + x, (self.r(0x0356 + x) - 1) & 0xFF)
        if self.r(0x0356 + x) == 0:
            self.w(0x0356 + x, self.r(0x0355 + x))
            self.w(0x0347 + x, (self.r(0x0347 + x) + 1) & 0xFF)
            if self.r(0x0347 + x) >= 4:
                self.w(0x0347 + x, 0)
        self.tail(x)

    def phase_tick_sub(self, x: int) -> None:
        self.w(0x0356 + x, (self.r(0x0356 + x) - 1) & 0xFF)
        if self.r(0x0356 + x) == 0:
            self.w(0x0356 + x, self.r(0x0355 + x))
            self.w(0x0347 + x, (self.r(0x0347 + x) + 1) & 0xFF)
            if self.r(0x0347 + x) != 0:
                self.bend_section(x)
                return
            self.tail(x)
            return
        self.bend_section(x)

    def bend_section(self, x: int) -> None:
        mode = self.r(0x0304 + x)
        if mode != 0:
            rate = self.r(0x0312 + x)
            if mode == 1:
                lo = self.r(0x0334 + x)
                total = (lo - rate) & 0xFF
                self.w(0x0334 + x, total)
                self.apu(0x4002 + x, total)
                if lo < rate:
                    self.w(0x0337 + x, (self.r(0x0337 + x) - 1) & 0xFF)
                    self.apu(0x4003 + x, self.r(0x0337 + x))
            elif mode == 2:
                total = self.r(0x0334 + x) + rate
                self.w(0x0334 + x, total & 0xFF)
                self.apu(0x4002 + x, total & 0xFF)
                if total > 0xFF:
                    self.w(0x0337 + x, (self.r(0x0337 + x) + 1) & 0xFF)
                    self.apu(0x4003 + x, self.r(0x0337 + x))
            elif mode == 3:
                total = (self.r(0x0337 + x) - rate) & 0xFF
                self.w(0x0337 + x, total)
                self.apu(0x4003 + x, total)
            else:
                total = (self.r(0x0337 + x) + rate) & 0xFF
                self.w(0x0337 + x, total)
                self.apu(0x4003 + x, total)
        self.special_tail(x)

    def special_tail(self, x: int) -> None:
        if self.r(0x0397 + x) != 0:
            y = self.r(0x0325 + x)
            sp = self.mem(0x9C39 + y)
            if sp == 1:
                self.w(0x0337 + x, self.r(0x0337 + x) ^ self.mem(0xADB5 + y))
                self.apu(0x4003 + x, self.r(0x0337 + x))
            elif sp == 2:
                lo = self.r(0x0334 + x)
                hi = self.r(0x0337 + x)
                self.w(0x0337 + x, lo)
                self.w(0x0334 + x, hi)
        self.tail(x)

    def tail(self, x: int) -> None:
        if self.r(0x03A4 + x) != 0:
            self.w(0x03A4 + x, (self.r(0x03A4 + x) - 1) & 0xFF)
        if x == 12:
            self.w(0x0333, (self.r(0x0333) - 1) & 0xFF)
            if self.r(0x0333) & 0x80:
                self.w(0x0333, self.r(0x0332))
        self.w(0x0300, 0xAB)

    def sfx_play(self, x: int, sfx_id: int) -> None:
        if self.r(0x03A7 + x) == 0:
            self.apu(0x4000 + x, 0)
            self.w(0x0396 + x, self.r(0x0325 + x))
            self.w(0x0395 + x, self.r(0x0366 + x))
            self.w(0x0394 + x, self.r(0x0303 + x))
        self.w(0x0325 + x, (sfx_id << 3) & 0xFF)
        self.w(0x0366 + x, 0)
        self.w(0x0302 + x, 0)
        self.w(0x0303 + x, 0)
        y = sfx_id * 2
        self.w(0x03A4 + x, self.tab("sfx_fixed_table", y + 1))
        note = self.tab("sfx_fixed_table", y)
        self.w(0x0344 + x, note)
        hi = self.tab("period_high", note)
        lo = self.tab("period_low", note)
        self.apu(0x4003 + x, hi)
        self.w(0x0336 + x, hi)
        self.w(0x0337 + x, hi)
        self.apu(0x4002 + x, lo)
        self.w(0x0335 + x, lo)
        self.w(0x0334 + x, lo)
        self.apu(0x4001 + x, 0)
        self.w(0x0387 + x, 0)
        self.instrument_loader(x)
        if self.r(0x0375 + x) == 0:
            self.w(0x0387 + x, self.r(0x0386 + x))
        y = self.r(0x0325 + x)
        self.apu(0x4000 + x, self.mem(0x9C34 + y) | self.r(0x0387 + x))
        self.w(0x0367 + x, 0)
        self.w(0x03A7 + x, 0xAB)
        self.w(0x0397 + x, 0xAB)
        if self.r(0x0304 + x) != 0:
            self.after_sfx_dispatch(x)
            return
        bm = self.mem(0x9C38 + y)
        if bm != 0:
            self.w(0x0304 + x, bm)
            self.w(0x0312 + x, self.mem(0x9C37 + y))
            self.after_sfx_dispatch(x)
            return
        step = self.mem(0x9C35 + y)
        if step != 0:
            self.vibrato_setup(x, step, is_sfx=True)
            return
        self.w(0x0302 + x, 0)
        self.after_sfx_dispatch(x)

    def sfx_restore(self, x: int) -> None:
        self.w(0x0325 + x, self.r(0x0396 + x))
        self.w(0x0366 + x, self.r(0x0395 + x))
        self.w(0x0303 + x, self.r(0x0394 + x))
        self.w(0x0346 + x, 0)
        self.w(0x03A7 + x, 0)
        self.apu(0x4000 + x, 0)
        self.w(0x0386 + x, 0)
        self.w(0x0387 + x, 0)

