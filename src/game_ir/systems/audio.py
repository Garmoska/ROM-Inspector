"""Audio event sinks. The engine always emits exact semantic sound events; sinks are presentation-only."""
from __future__ import annotations
from typing import Any


class AudioSink:
    def on_event(self, event: dict[str, Any]) -> None:
        raise NotImplementedError


class HeadlessAudioSink(AudioSink):
    """No output device; events are retained by the engine trace."""
    def on_event(self, event: dict[str, Any]) -> None:
        return None


class WaveApproxAudioSink(AudioSink):
    """Optional approximate cue generator for SFX 9 (presentation approximation, not waveform reconstruction)."""
    def __init__(self) -> None:
        self.enabled = True
        self._init_ok = False
        try:
            import pygame
            self._pygame = pygame
        except Exception:
            self._pygame = None

    def _ensure(self) -> bool:
        if self._init_ok:
            return True
        if self._pygame is None:
            return False
        try:
            import math, array
            pg = self._pygame
            if not pg.mixer.get_init():
                pg.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            sr = 22050
            dur = 0.08
            freq = 440.0
            n = int(sr * dur)
            buf = array.array("h")
            for i in range(n):
                # simple square-ish decaying tone; explicitly an approximation
                env = 1.0 - (i / n)
                v = 9000 * env * (1 if math.sin(2 * math.pi * freq * i / sr) >= 0 else -1)
                buf.append(int(v))
            self._sfx9 = pg.mixer.Sound(buffer=buf.tobytes())
            self._init_ok = True
            return True
        except Exception:
            return False

    def on_event(self, event: dict[str, Any]) -> None:
        if not self.enabled:
            return
        if event.get("type") == "sound" and event.get("sfx_id") == 9:
            if self._ensure():
                try:
                    self._sfx9.play()
                except Exception:
                    self.enabled = False
