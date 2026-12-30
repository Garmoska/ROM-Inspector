"""Runtime audio output layer for the Game IR APU register stream.

The deterministic :class:`game_ir.systems.apu_synth.ApuSynthesizer` produces
PCM samples from the engine's existing ``apu.register_write`` events.  This
module only handles presentation: a pygame mixer channel fed from a bounded
chunk queue, plus music/SFX volume, mute, pause and resume.

The simulation engine never depends on this module; it can be absent or
unavailable (headless tests / no audio device) without affecting determinism.
"""
from __future__ import annotations

import array
import os
from typing import Any, Iterable, Sequence

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from ..systems.apu_synth import ApuSynthesizer

# Logical APU channel order: pulse 1, pulse 2, triangle, noise.
SFX_ID_SENTINEL = 0xAB


class AudioOutput:
    """Pygame-mixer backed continuous APU output."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        sample_rate: int = 44100,
        music_volume: float = 0.8,
        sfx_volume: float = 0.8,
        muted: bool = False,
        chunk_frames: int = 512,
        target_chunks: int = 6,
        mixer_buffer: int = 512,
    ) -> None:
        self.requested_rate = int(sample_rate)
        self.sample_rate = int(sample_rate)
        self.music_volume = max(0.0, min(1.0, float(music_volume)))
        self.sfx_volume = max(0.0, min(1.0, float(sfx_volume)))
        self.muted = bool(muted)
        self.chunk_frames = max(64, int(chunk_frames))
        self.target_chunks = max(1, int(target_chunks))
        self.mixer_buffer = int(mixer_buffer)
        self.synth = ApuSynthesizer(self.sample_rate)
        self.available = False
        self.error: str | None = None
        self.paused = False
        self.current_music_id: int | None = None
        self.last_sfx_id: int | None = None
        self.music_events_seen = 0
        self.sfx_events_seen = 0
        self.apu_writes_seen = 0
        self.chunks_generated = 0
        self.sfx_channels_active = [False, False, False, False]
        # Phase 60-63 consumer-safety accounting.
        self.events_lost = 0
        self.overflow_events: list[dict[str, int]] = []
        self._consumer_name = f"audio_{id(self)}"
        self._consumer_log: Any = None
        self._pygame: Any = None
        self._channel: Any = None
        self._mixer_channels = 2
        if enabled:
            self._init_mixer()

    # -- mixer lifecycle ------------------------------------------------
    def _init_mixer(self) -> None:
        try:
            import pygame  # local import: headless/core paths never import it
            self._pygame = pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(
                    frequency=self.requested_rate,
                    size=-16,
                    channels=2,
                    buffer=self.mixer_buffer,
                )
            init = pygame.mixer.get_init()
            if not init:
                raise RuntimeError("pygame mixer did not initialise")
            freq, size, channels = init
            if int(size) != -16 or int(channels) not in (1, 2):
                raise RuntimeError(f"unsupported mixer format freq={freq} size={size} channels={channels}")
            self.sample_rate = int(freq)
            self._mixer_channels = int(channels)
            if self.sample_rate != self.synth.sample_rate:
                # Keep synth pitch aligned with the actual device rate.
                self.synth = ApuSynthesizer(self.sample_rate)
            if pygame.mixer.get_num_channels() < 2:
                pygame.mixer.set_num_channels(4)
            self._channel = pygame.mixer.Channel(0)
            self._channel.set_volume(0.0 if self.muted else 1.0)
            self.available = True
            self.error = None
        except Exception as exc:  # pragma: no cover - depends on host audio stack
            self.available = False
            self.error = str(exc)
            self._channel = None
            self._pygame = None

    def close(self) -> None:
        if self.available and self._channel is not None:
            try:
                self._channel.stop()
            except Exception:
                pass
        self.available = False
        self._channel = None

    # -- queue helpers --------------------------------------------------
    def _queued_chunks(self) -> int:
        if not self.available or self._channel is None:
            return 0
        try:
            q = self._channel.get_queue()
            return len(q) + (1 if self._channel.get_busy() else 0)
        except Exception:
            return 0

    def queued_chunks(self) -> int:
        """Number of chunks currently playing/queued (diagnostics/tests)."""
        return self._queued_chunks()

    def _make_sound(self, mono: array.array) -> Any:
        pg = self._pygame
        assert pg is not None
        if self._mixer_channels == 1:
            buf = mono.tobytes()
        else:
            n = len(mono)
            stereo = array.array("h", [0]) * (n * 2)
            stereo[0::2] = mono
            stereo[1::2] = mono
            buf = stereo.tobytes()
        return pg.mixer.Sound(buffer=buf)

    def _render_chunk(self) -> Any:
        mono = self.synth.render(self.chunk_frames)
        self.chunks_generated += 1
        return self._make_sound(mono)

    def _enqueue_chunk(self) -> None:
        if not self.available or self._channel is None:
            return
        sound = self._render_chunk()
        try:
            if self._channel.get_busy():
                self._channel.queue(sound)
            else:
                self._channel.play(sound)
        except Exception as exc:  # pragma: no cover - host mixer failure
            self.error = str(exc)
            self.available = False

    def update(self, max_new_chunks: int | None = None) -> None:
        """Top up the playback queue.  Safe to call every frame.

        ``max_new_chunks`` bounds per-call synthesis work so a frame cannot
        stall on audio rendering; ``None`` fills to the target queue depth
        (used for initial prefill and resume).
        """
        if not self.available or self.paused:
            return
        generated = 0
        limit = self.target_chunks if max_new_chunks is None else max(0, int(max_new_chunks))
        while self._queued_chunks() < self.target_chunks and generated < limit:
            self._enqueue_chunk()
            generated += 1
            if not self.available:
                break

    # -- register / event feeding --------------------------------------
    def _channel_gains(self, vars: dict[str, int] | None) -> tuple[float, float, float, float]:
        mv = 0.0 if self.muted else self.music_volume
        sv = 0.0 if self.muted else self.sfx_volume
        if vars is None:
            return (mv, mv, mv, mv)
        active: list[bool] = []
        gains: list[float] = []
        for i in range(4):
            sfx_id = int(vars.get(f"audio.ch{i}.sfx_id", 0)) & 0xFF
            sfx_active = int(vars.get(f"audio.ch{i}.sfx_active", 0)) & 0xFF
            is_sfx = (sfx_active == SFX_ID_SENTINEL) or (
                sfx_id not in (0, SFX_ID_SENTINEL)
            )
            active.append(is_sfx)
            gains.append(sv if is_sfx else mv)
        self.sfx_channels_active = active
        return (gains[0], gains[1], gains[2], gains[3])

    def apply_gains(self, vars: dict[str, int] | None = None) -> None:
        self.synth.channel_gains = list(self._channel_gains(vars))
        if self._channel is not None:
            try:
                self._channel.set_volume(0.0 if self.muted else 1.0)
            except Exception:
                pass

    def feed_writes(self, writes: Sequence[Sequence[int]], vars: dict[str, int] | None = None) -> int:
        """Apply a tick's APU register writes and top up the mixer queue."""
        count = 0
        for item in writes:
            if len(item) >= 2:
                self.synth.write(int(item[0]), int(item[1]))
                count += 1
        self.apu_writes_seen += count
        self.apply_gains(vars)
        if not self.paused:
            self.update(max_new_chunks=2)
        return count

    def process_engine_events(
        self,
        events: Iterable[dict[str, Any]],
        start_index: int = 0,
        vars: dict[str, int] | None = None,
    ) -> int:
        """Consume new engine events from *start_index*; returns new cursor.

        With an ``EventLog`` the audio consumer registers its cursor so
        compaction never drops unprocessed APU/music/sound events.  If the
        cursor is nevertheless older than the retained window (e.g. an
        unrelated caller forced compaction), the loss is recorded in
        ``events_lost``/``overflow_events`` and the cursor resynchronizes to
        ``base_index`` deterministically without duplicating events.
        """
        idx = int(start_index)
        log = events if hasattr(events, "register_consumer") else None
        n = len(events)  # type: ignore[arg-type]
        if idx > n:
            idx = 0
        if log is not None:
            if self._consumer_log is not log:
                self._consumer_log = log
                self._consumer_name = f"audio_{id(self)}_{id(log)}"
            base = int(getattr(log, "base_index", 0))
            if idx < base:
                lost = base - idx
                self.events_lost += lost
                self.overflow_events.append({"start_index": int(start_index),
                                             "base_index": base, "lost": lost,
                                             "total": int(n)})
                idx = base
            log.register_consumer(self._consumer_name, idx)
        writes: list[tuple[int, int]] = []
        while idx < n:
            ev = events[idx]  # type: ignore[index]
            idx += 1
            if not isinstance(ev, dict):
                continue
            etype = ev.get("type")
            if etype == "apu" and ev.get("event") == "apu.register_write":
                try:
                    writes.append((int(ev["register"]), int(ev["value"])))
                except Exception:
                    continue
            elif etype == "music":
                self.music_events_seen += 1
                mid = ev.get("music_id")
                if mid is not None:
                    self.current_music_id = int(mid) & 0xFF
            elif etype == "sound":
                self.sfx_events_seen += 1
                sid = ev.get("sfx_id")
                if sid is not None:
                    self.last_sfx_id = int(sid) & 0xFF
        if writes:
            self.feed_writes(writes, vars)
        else:
            # Still apply volume/gain settings and keep the stream alive.
            self.apply_gains(vars)
            if not self.paused:
                self.update(max_new_chunks=2)
        if log is not None:
            try:
                log.ack_consumer(self._consumer_name, idx)
            except Exception:
                pass
        return idx

    # -- transport / volume --------------------------------------------
    def pause(self) -> None:
        self.paused = True
        if self.available and self._channel is not None:
            try:
                self._channel.stop()
            except Exception:
                pass
        # Queue is intentionally discarded so resume cannot accumulate a
        # timing backlog of old samples.

    def resume(self) -> None:
        if not self.paused:
            return
        self.paused = False
        if self.available and self._channel is not None:
            try:
                self._channel.stop()
            except Exception:
                pass
        self.update(max_new_chunks=None)

    def reset_stream(self) -> None:
        """Discard queued audio and reset the synthesizer (song/load restart)."""
        if self.available and self._channel is not None:
            try:
                self._channel.stop()
            except Exception:
                pass
        self.synth = ApuSynthesizer(self.sample_rate)
        self.synth.channel_gains = list(self._channel_gains(None))
        self.current_music_id = None
        self.sfx_channels_active = [False, False, False, False]
        if not self.paused and self.available:
            self.update(max_new_chunks=None)

    def set_music_volume(self, value: float) -> None:
        self.music_volume = max(0.0, min(1.0, float(value)))
        self.apply_gains()

    def set_sfx_volume(self, value: float) -> None:
        self.sfx_volume = max(0.0, min(1.0, float(value)))
        self.apply_gains()

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self.apply_gains()

    def set_volumes(self, music: float, sfx: float, muted: bool | None = None) -> None:
        self.music_volume = max(0.0, min(1.0, float(music)))
        self.sfx_volume = max(0.0, min(1.0, float(sfx)))
        if muted is not None:
            self.muted = bool(muted)
        self.apply_gains()


class NullAudioOutput(AudioOutput):
    """AudioOutput that never opens a device (used by --no-audio/headless)."""

    def __init__(self, **kwargs: Any) -> None:
        kwargs["enabled"] = False
        super().__init__(**kwargs)
