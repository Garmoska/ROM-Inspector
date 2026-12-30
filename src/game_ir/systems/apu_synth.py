"""Deterministic NES APU register-stream synthesizer.

This module is pure Python and has no audio-backend or pygame dependency.  It
consumes the ``$4000-$4017`` register writes produced by the reconstructed
bank-8 APU driver (:mod:`game_ir.systems.audio_driver`) and renders signed
16-bit mono PCM samples.

Implemented channels:
  * Pulse 1 and Pulse 2 (duty, timer, length, envelope, sweep)
  * Triangle (timer, 32-step waveform, linear counter, length)
  * Noise (15-bit LFSR, period table, mode, envelope, length)
  * $4015 channel enable/status semantics

DPCM is intentionally not implemented: the reconstructed driver only writes
``$4011`` delta level 0 and never plays DMC samples, so there is no audible
DPCM content to synthesize.

The synthesizer is an approximation aimed at recognizable original music and
sound effects; exact electrical/cycle-level hardware parity is not a goal.
"""
from __future__ import annotations

import array
import sys
from typing import Iterable, Sequence

CPU_CLOCK_NTSC = 1789773.0

LENGTH_TABLE = (
    10, 254, 20, 2, 40, 4, 80, 6,
    160, 8, 60, 10, 120, 12, 48, 14,
    20, 2, 40, 4, 80, 6, 160, 8,
    60, 10, 120, 12, 48, 14, 24, 15,
)

DUTY_TABLES = (
    (0, 1, 0, 0, 0, 0, 0, 0),  # 12.5%
    (0, 1, 1, 0, 0, 0, 0, 0),  # 25%
    (0, 1, 1, 1, 1, 0, 0, 0),  # 50%
    (1, 0, 0, 1, 1, 1, 1, 1),  # 25% negated
)

TRIANGLE_SEQUENCE = (
    15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
)

NOISE_PERIOD_TABLE = (
    4, 8, 16, 32, 64, 96, 128, 160,
    202, 254, 380, 508, 762, 1016, 2034, 4068,
)

# NES frame counter step durations (CPU cycles) for 4-step and 5-step modes.
_FRAME_STEPS_4 = (7457, 14913, 22371, 29829, 29830)
_FRAME_STEPS_5 = (7457, 14913, 22371, 29829, 37281, 37282)


class PulseChannel:
    __slots__ = (
        "index", "enabled", "duty", "halt", "constant", "volume",
        "sweep_enabled", "sweep_period", "sweep_negate", "sweep_shift",
        "sweep_reload", "sweep_divider", "timer", "timer_counter",
        "duty_step", "length", "env_start", "env_divider", "env_decay",
        "output",
    )

    def __init__(self, index: int) -> None:
        self.index = index
        self.enabled = False
        self.duty = 0
        self.halt = False
        self.constant = False
        self.volume = 0
        self.sweep_enabled = False
        self.sweep_period = 0
        self.sweep_negate = False
        self.sweep_shift = 0
        self.sweep_reload = False
        self.sweep_divider = 0
        self.timer = 0
        self.timer_counter = 0
        self.duty_step = 0
        self.length = 0
        self.env_start = False
        self.env_divider = 0
        self.env_decay = 0
        self.output = 0

    def write_control(self, value: int) -> None:
        self.duty = (value >> 6) & 3
        self.halt = bool(value & 0x20)
        self.constant = bool(value & 0x10)
        self.volume = value & 0x0F

    def write_sweep(self, value: int) -> None:
        self.sweep_enabled = bool(value & 0x80)
        self.sweep_period = (value >> 4) & 7
        self.sweep_negate = bool(value & 0x08)
        self.sweep_shift = value & 7
        self.sweep_reload = True

    def write_timer_low(self, value: int) -> None:
        self.timer = (self.timer & 0x700) | (value & 0xFF)

    def write_timer_high(self, value: int, length_table: Sequence[int]) -> None:
        self.timer = (self.timer & 0x0FF) | ((value & 7) << 8)
        self.length = length_table[(value >> 3) & 0x1F]
        self.env_start = True
        self.duty_step = 0

    def sweep_target(self) -> int:
        change = self.timer >> self.sweep_shift
        if self.sweep_negate:
            # Pulse 1 uses one's-complement negation; pulse 2 two's complement.
            return self.timer - change - (1 if self.index == 0 else 0)
        return self.timer + change

    def sweep_muted(self) -> bool:
        return self.timer < 8 or self.sweep_target() > 0x7FF

    def clock_envelope(self) -> None:
        if self.env_start:
            self.env_start = False
            self.env_decay = 15
            self.env_divider = self.volume
            return
        if self.env_divider == 0:
            self.env_divider = self.volume
            if self.env_decay > 0:
                self.env_decay -= 1
            elif self.halt:
                self.env_decay = 15
        else:
            self.env_divider -= 1

    def clock_length(self) -> None:
        if not self.halt and self.length > 0:
            self.length -= 1

    def clock_sweep(self) -> None:
        if self.sweep_divider == 0 and self.sweep_enabled and self.sweep_shift > 0:
            if not self.sweep_muted():
                target = self.sweep_target()
                if 0 <= target <= 0x7FF:
                    self.timer = target
        if self.sweep_divider == 0 or self.sweep_reload:
            self.sweep_divider = self.sweep_period
            self.sweep_reload = False
        else:
            self.sweep_divider -= 1

    def effective_volume(self) -> int:
        return self.volume if self.constant else self.env_decay


class TriangleChannel:
    __slots__ = (
        "enabled", "control", "linear_reload_value", "linear_counter",
        "linear_reload", "timer", "timer_counter", "seq_pos", "length",
        "output",
    )

    def __init__(self) -> None:
        self.enabled = False
        self.control = False
        self.linear_reload_value = 0
        self.linear_counter = 0
        self.linear_reload = False
        self.timer = 0
        self.timer_counter = 0
        self.seq_pos = 0
        self.length = 0
        self.output = 0

    def write_linear(self, value: int) -> None:
        self.control = bool(value & 0x80)
        self.linear_reload_value = value & 0x7F

    def write_timer_low(self, value: int) -> None:
        self.timer = (self.timer & 0x700) | (value & 0xFF)

    def write_timer_high(self, value: int, length_table: Sequence[int]) -> None:
        self.timer = (self.timer & 0x0FF) | ((value & 7) << 8)
        self.length = length_table[(value >> 3) & 0x1F]
        self.linear_reload = True

    def clock_linear(self) -> None:
        if self.linear_reload or self.control:
            self.linear_counter = self.linear_reload_value
        elif self.linear_counter > 0:
            self.linear_counter -= 1
        if not self.control:
            self.linear_reload = False

    def clock_length(self) -> None:
        if not self.control and self.length > 0:
            self.length -= 1


class NoiseChannel:
    __slots__ = (
        "enabled", "halt", "constant", "volume", "mode", "period_index",
        "timer", "timer_counter", "lfsr", "length", "env_start",
        "env_divider", "env_decay", "output",
    )

    def __init__(self) -> None:
        self.enabled = False
        self.halt = False
        self.constant = False
        self.volume = 0
        self.mode = False
        self.period_index = 0
        self.timer = 0
        self.timer_counter = 0
        self.lfsr = 1
        self.length = 0
        self.env_start = False
        self.env_divider = 0
        self.env_decay = 0
        self.output = 0

    def write_control(self, value: int) -> None:
        self.halt = bool(value & 0x20)
        self.constant = bool(value & 0x10)
        self.volume = value & 0x0F

    def write_period(self, value: int) -> None:
        self.mode = bool(value & 0x80)
        self.period_index = value & 0x0F
        self.timer = NOISE_PERIOD_TABLE[self.period_index]

    def write_length(self, value: int, length_table: Sequence[int]) -> None:
        self.length = length_table[(value >> 3) & 0x1F]
        self.env_start = True

    def clock_envelope(self) -> None:
        if self.env_start:
            self.env_start = False
            self.env_decay = 15
            self.env_divider = self.volume
            return
        if self.env_divider == 0:
            self.env_divider = self.volume
            if self.env_decay > 0:
                self.env_decay -= 1
            elif self.halt:
                self.env_decay = 15
        else:
            self.env_divider -= 1

    def clock_length(self) -> None:
        if not self.halt and self.length > 0:
            self.length -= 1

    def clock_lfsr(self) -> None:
        lfsr = self.lfsr
        tap = 6 if self.mode else 1
        bit = (lfsr & 1) ^ ((lfsr >> tap) & 1)
        self.lfsr = (lfsr >> 1) | (bit << 14)

    def effective_volume(self) -> int:
        return self.volume if self.constant else self.env_decay


class ApuSynthesizer:
    """Software NES APU fed by ``$4000-$4017`` register writes."""

    def __init__(self, sample_rate: int = 44100, *, cpu_clock: float = CPU_CLOCK_NTSC):
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        self.sample_rate = int(sample_rate)
        self.cpu_clock = float(cpu_clock)
        self._cycles_per_sample = self.cpu_clock / float(self.sample_rate)
        self.pulse1 = PulseChannel(0)
        self.pulse2 = PulseChannel(1)
        self.triangle = TriangleChannel()
        self.noise = NoiseChannel()
        # Per-channel presentation gains, applied at mix time.  They are set by
        # the audio output layer for independent music/SFX volume; the default
        # of 1.0 preserves the pure register-stream output.
        self.channel_gains = [1.0, 1.0, 1.0, 1.0]
        # Hardware envelope / length / sweep frame counter.
        self._frame_mode_5step = False
        self._frame_cycles = 0.0
        self._frame_step = 0
        self._frame_inhibit = False
        # Output DC blocker state (NES audio output is AC coupled).
        self._dc_prev_x = 0.0
        self._dc_prev_y = 0.0
        self._dc_r = 0.996
        # Nonlinear NES DAC maximum for normalization (pulse=30, tri=15, noise=15).
        denom = 1.0 / (15.0 / 8227.0 + 15.0 / 12241.0) + 100.0
        max_out = 95.88 / (8128.0 / 30.0 + 100.0) + 159.79 / denom
        self._mix_scale = (0.90 * 32767.0) / max_out
        self.writes_applied = 0

    # -- register interface ---------------------------------------------
    def write(self, register: int, value: int) -> None:
        reg = int(register) & 0xFFFF
        val = int(value) & 0xFF
        self.writes_applied += 1
        if 0x4000 <= reg <= 0x4017:
            if reg == 0x4000:
                self.pulse1.write_control(val)
            elif reg == 0x4001:
                self.pulse1.write_sweep(val)
            elif reg == 0x4002:
                self.pulse1.write_timer_low(val)
            elif reg == 0x4003:
                self.pulse1.write_timer_high(val, LENGTH_TABLE)
            elif reg == 0x4004:
                self.pulse2.write_control(val)
            elif reg == 0x4005:
                self.pulse2.write_sweep(val)
            elif reg == 0x4006:
                self.pulse2.write_timer_low(val)
            elif reg == 0x4007:
                self.pulse2.write_timer_high(val, LENGTH_TABLE)
            elif reg == 0x4008:
                self.triangle.write_linear(val)
            elif reg == 0x400A:
                self.triangle.write_timer_low(val)
            elif reg == 0x400B:
                self.triangle.write_timer_high(val, LENGTH_TABLE)
            elif reg == 0x400C:
                self.noise.write_control(val)
            elif reg == 0x400E:
                self.noise.write_period(val)
            elif reg == 0x400F:
                self.noise.write_length(val, LENGTH_TABLE)
            elif reg == 0x4015:
                self._write_status(val)
            elif reg == 0x4017:
                self._write_frame_counter(val)
            # $4009/$400D unused, $4010-$4013 DPCM ignored, $4011 delta ignored.

    def write_many(self, writes: Iterable[Sequence[int]]) -> None:
        for item in writes:
            if len(item) >= 2:
                self.write(int(item[0]), int(item[1]))

    def _write_status(self, value: int) -> None:
        channels = (
            (self.pulse1, bool(value & 0x01)),
            (self.pulse2, bool(value & 0x02)),
            (self.triangle, bool(value & 0x04)),
            (self.noise, bool(value & 0x08)),
        )
        for ch, on in channels:
            ch.enabled = on
            if not on:
                ch.length = 0
                ch.output = 0

    def _write_frame_counter(self, value: int) -> None:
        self._frame_mode_5step = bool(value & 0x80)
        self._frame_inhibit = bool(value & 0x40)
        self._frame_cycles = 0.0
        self._frame_step = 0
        if self._frame_mode_5step and not self._frame_inhibit:
            # 5-step mode clocks both quarter and half frames immediately.
            self._clock_quarter_frame()
            self._clock_half_frame()

    # -- frame counter / clocks -----------------------------------------
    def _clock_quarter_frame(self) -> None:
        self.pulse1.clock_envelope()
        self.pulse2.clock_envelope()
        self.triangle.clock_linear()
        self.noise.clock_envelope()

    def _clock_half_frame(self) -> None:
        self.pulse1.clock_length()
        self.pulse2.clock_length()
        self.triangle.clock_length()
        self.noise.clock_length()
        self.pulse1.clock_sweep()
        self.pulse2.clock_sweep()

    def _advance_frame_counter(self, cycles: float) -> None:
        if self._frame_inhibit:
            return
        if self._frame_mode_5step:
            steps = _FRAME_STEPS_5
            clocks = (1, 3, 1, 0, 3)  # bit0 quarter, bit1 half
        else:
            steps = _FRAME_STEPS_4
            clocks = (1, 3, 1, 3)
        self._frame_cycles += cycles
        guard = 0
        while guard < 64:
            guard += 1
            limit = steps[min(self._frame_step, len(steps) - 1)]
            if self._frame_cycles < limit:
                break
            step = self._frame_step
            if step < len(clocks):
                flags = clocks[step]
                if flags & 1:
                    self._clock_quarter_frame()
                if flags & 2:
                    self._clock_half_frame()
            if step >= len(steps) - 1:
                self._frame_cycles -= steps[len(steps) - 1]
                self._frame_step = 0
            else:
                self._frame_step += 1

    # -- rendering ------------------------------------------------------
    def render(self, num_samples: int) -> array.array:
        """Render *num_samples* mono signed 16-bit samples and return them.

        The returned :class:`array.array` has type code ``'h'``.  Call
        :meth:`render_bytes` for raw little-endian PCM.
        """
        if num_samples < 0:
            raise ValueError("num_samples must be non-negative")
        if num_samples == 0:
            return array.array("h")
        out = array.array("h", [0]) * num_samples
        p1 = self.pulse1
        p2 = self.pulse2
        tri = self.triangle
        noi = self.noise
        duty_tables = DUTY_TABLES
        tri_seq = TRIANGLE_SEQUENCE
        noise_periods = NOISE_PERIOD_TABLE
        cps = self._cycles_per_sample
        g0, g1, g2, g3 = self.channel_gains
        mix_scale = self._mix_scale / 32767.0
        dc_r = self._dc_r
        prev_x = self._dc_prev_x
        prev_y = self._dc_prev_y
        p1_tc = p1.timer_counter
        p2_tc = p2.timer_counter
        tri_tc = tri.timer_counter
        noi_tc = noi.timer_counter
        advance = self._advance_frame_counter
        clock_lfsr = noi.clock_lfsr
        for i in range(num_samples):
            advance(cps)
            # --- pulse 1 ---
            if p1.enabled and p1.length > 0 and not p1.sweep_muted():
                p1_vol = p1.effective_volume()
                p1_out = p1_vol * g0 if duty_tables[p1.duty][p1.duty_step] else 0.0
            else:
                p1_out = 0.0
            p1_tc -= cps
            if p1_tc <= 0.0:
                period = (p1.timer + 1) * 2.0
                while p1_tc <= 0.0:
                    p1_tc += period
                    p1.duty_step = (p1.duty_step + 1) & 7
            # --- pulse 2 ---
            if p2.enabled and p2.length > 0 and not p2.sweep_muted():
                p2_vol = p2.effective_volume()
                p2_out = p2_vol * g1 if duty_tables[p2.duty][p2.duty_step] else 0.0
            else:
                p2_out = 0.0
            p2_tc -= cps
            if p2_tc <= 0.0:
                period = (p2.timer + 1) * 2.0
                while p2_tc <= 0.0:
                    p2_tc += period
                    p2.duty_step = (p2.duty_step + 1) & 7
            # --- triangle ---
            if tri.enabled and tri.length > 0 and tri.linear_counter > 0:
                tri_out = tri_seq[tri.seq_pos] * g2
            else:
                tri_out = 0.0
            tri_tc -= cps
            if tri_tc <= 0.0:
                period = float(tri.timer + 1)
                while tri_tc <= 0.0:
                    tri_tc += period
                    tri.seq_pos = (tri.seq_pos + 1) & 31
            # --- noise ---
            if noi.enabled and noi.length > 0:
                if (noi.lfsr & 1) == 0:
                    noi_out = noi.effective_volume() * g3
                else:
                    noi_out = 0.0
            else:
                noi_out = 0.0
            noi_tc -= cps
            if noi_tc <= 0.0:
                period = float(noise_periods[noi.period_index])
                while noi_tc <= 0.0:
                    noi_tc += period
                    if noi.enabled:
                        clock_lfsr()
            # --- nonlinear NES DAC mix ---
            ps = p1_out + p2_out
            if ps > 0.0:
                pulse_mix = 95.88 / (8128.0 / ps + 100.0)
            else:
                pulse_mix = 0.0
            tnd = tri_out / 8227.0 + noi_out / 12241.0
            if tnd > 0.0:
                tnd_mix = 159.79 / (1.0 / tnd + 100.0)
            else:
                tnd_mix = 0.0
            x = (pulse_mix + tnd_mix) * mix_scale
            # One-pole DC blocker (removes unipolar DAC bias).
            y = x - prev_x + dc_r * prev_y
            prev_x = x
            prev_y = y
            sample = int(y * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32768:
                sample = -32768
            out[i] = sample
        p1.timer_counter = p1_tc
        p2.timer_counter = p2_tc
        tri.timer_counter = tri_tc
        noi.timer_counter = noi_tc
        self._dc_prev_x = prev_x
        self._dc_prev_y = prev_y
        return out

    def render_bytes(self, num_samples: int) -> bytes:
        """Render *num_samples* and return little-endian signed 16-bit PCM."""
        pcm = self.render(num_samples)
        if sys.byteorder != "little":
            pcm.byteswap()
        return pcm.tobytes()

    def reset(self) -> None:
        """Reset all synthesizer state to power-up defaults."""
        self.__init__(self.sample_rate, cpu_clock=self.cpu_clock)
