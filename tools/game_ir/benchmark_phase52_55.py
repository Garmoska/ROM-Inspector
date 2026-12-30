#!/usr/bin/env python
"""Benchmark the Phase 52-55 renderer and application loop (development tool)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


def main() -> int:
    from game_ir.presentation import Room0Session
    ir = REPO_ROOT / "release/game_ir/game_ir.json"
    s = Room0Session(ir, key_bindings={})
    for _ in range(30):
        s.step(set()); s.render()
    n = 300
    t0 = time.perf_counter()
    for _ in range(n):
        s.step(set()); s.render()
    t1 = time.perf_counter()
    steady = {"frames": n, "seconds": round(t1 - t0, 4), "fps": round(n / (t1 - t0), 2),
              "ms_per_frame": round((t1 - t0) / n * 1000, 3)}
    t0 = time.perf_counter()
    for _ in range(n):
        s.step(set())
    t1 = time.perf_counter()
    step = {"frames": n, "seconds": round(t1 - t0, 4), "ms_per_step": round((t1 - t0) / n * 1000, 4)}
    t0 = time.perf_counter()
    for _ in range(n):
        s.render()
    t1 = time.perf_counter()
    render = {"frames": n, "seconds": round(t1 - t0, 4), "fps": round(n / (t1 - t0), 2),
              "ms_per_frame": round((t1 - t0) / n * 1000, 3)}
    s2 = Room0Session(ir, key_bindings={})
    for _ in range(20):
        s2.step({"right"}); s2.render()
    t0 = time.perf_counter()
    for _ in range(120):
        s2.step({"right"}); s2.render()
    t1 = time.perf_counter()
    moving = {"frames": 120, "seconds": round(t1 - t0, 4), "fps": round(120 / (t1 - t0), 2),
              "ms_per_frame": round((t1 - t0) / 120 * 1000, 3)}
    import pygame
    from game_ir.presentation.game_app import GameApplication
    pygame.init()
    screen = pygame.display.set_mode((768, 672))
    app = GameApplication(data_dir=tempfile.mkdtemp(), audio_enabled=True, start_screen="game")
    for _ in range(20):
        app.update(1 / 60); app.render(screen)
    t0 = time.perf_counter()
    for _ in range(120):
        app.update(1 / 60); app.render(screen)
    t1 = time.perf_counter()
    with_audio = {"frames": 120, "seconds": round(t1 - t0, 4), "fps": round(120 / (t1 - t0), 2),
                  "ms_per_frame": round((t1 - t0) / 120 * 1000, 3),
                  "audio_chunks": app.audio.chunks_generated,
                  "audio_writes": app.audio.apu_writes_seen,
                  "audio_available": bool(app.audio.available),
                  "backend_note": "SDL dummy audio driver; queue drains immediately so chunk generation is upper-bounded"}
    app.close(); pygame.quit()
    ref_path = REPO_ROOT / "output/_phase5255_scratch/render_refs.json"
    before = {}
    if ref_path.is_file():
        refs = json.loads(ref_path.read_text())
        for key in ("timing_step_render_120", "timing_render_120", "timing_step_120"):
            if key in refs:
                before[key] = refs[key]
        if "timing_step_render_120" in before:
            before["fps_step_render_120"] = round(120.0 / before["timing_step_render_120"], 2)
        if "timing_render_120" in before:
            before["fps_render_120"] = round(120.0 / before["timing_render_120"], 2)
    out = {
        "schema": "phase-52-55-performance/1",
        "target_fps": 60,
        "before": {"audit_reported_fps": 32, "measured_120_frames": before,
                   "note": "historical per-pixel renderer measured in this workspace on v0.22 room 0 gameplay"},
        "after": {
            "steady_step_render": steady,
            "render_only": render,
            "step_only": step,
            "moving_scroll_step_render": moving,
            "app_update_render_with_audio_dummy": with_audio,
        },
        "achieved_60fps": steady["fps"] >= 60 and moving["fps"] >= 60 and with_audio["fps"] >= 60,
    }
    out_path = REPO_ROOT / "output/phase-52-55/performance.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
