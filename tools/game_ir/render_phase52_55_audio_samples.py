#!/usr/bin/env python
"""Generate short development-only WAV samples from the reconstructed APU stream.

Uses only the deterministic Game IR v0.22 engine and the pure APU synthesizer
(no ROM, emulator or audio device needed).  Output goes to
``output/phase-52-55/audio_samples/`` and is not part of the release bundle.
"""
from __future__ import annotations

import array
import hashlib
import json
import math
import sys
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.systems.apu_synth import ApuSynthesizer  # noqa: E402

IR = REPO_ROOT / "release/game_ir/game_ir.json"
M1 = REPO_ROOT / "output/semantic-model-v2/phase-20-23/scenarios/m1_room0e_room0d.json"
OUT = REPO_ROOT / "output/phase-52-55/audio_samples"
SR = 44100


def stats(pcm: array.array) -> dict:
    n = len(pcm)
    peak = max(max(pcm), -min(pcm)) if n else 0
    rms = math.sqrt(sum(int(x) * int(x) for x in pcm) / max(1, n))
    mean = sum(pcm) / max(1, n) if n else 0.0
    clips = sum(1 for x in pcm if x >= 32767 or x <= -32768)
    nonzero = sum(1 for x in pcm if x) / max(1, n)
    return {
        "samples": n,
        "duration_seconds": round(n / SR, 3),
        "peak": peak,
        "rms": round(rms, 2),
        "mean": round(mean, 3),
        "clipping_samples": clips,
        "nonzero_fraction": round(nonzero, 4),
    }


def write_wav(path: Path, pcm: array.array) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def scenario_actions(path: Path) -> dict[int, set[str]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w.get("actions", []))
    return acts


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    acts = scenario_actions(M1)
    sess = Room0Session(IR, key_bindings={})
    synth = ApuSynthesizer(SR)
    captures: dict[str, array.array] = {
        "song11_room0": array.array("h"),
        "song8_room14": array.array("h"),
        "song16_room0d": array.array("h"),
        "sfx12_key_pickup_full_mix": array.array("h"),
    }
    windows: dict[str, tuple[int, int]] = {}
    pending_song_capture: list[tuple[str, int]] = []
    captured_songs = 0
    meta_song_events: list[dict] = []
    for t in range(1, 1120):
        i0 = len(sess.engine.events)
        sess.step(acts.get(t, set()))
        new_events = sess.engine.events[i0:]
        for ev in new_events:
            if ev.get("type") == "apu":
                synth.write(int(ev["register"]), int(ev["value"]))
            elif ev.get("type") == "music":
                meta_song_events.append({
                    "tick": t, "event": ev.get("event"), "music_id": ev.get("music_id"),
                })
                if ev.get("event") == "music.request" and captured_songs < 2:
                    key = "song8_room14" if captured_songs == 0 else "song16_room0d"
                    windows[key] = (t + 8, t + 8 + 180)
                    captured_songs += 1
        pcm = synth.render(735)
        if t <= 180:
            captures["song11_room0"].extend(pcm)
        if 325 <= t <= 385:
            captures["sfx12_key_pickup_full_mix"].extend(pcm)
        for key, (start, end) in list(windows.items()):
            if start <= t < end:
                captures[key].extend(pcm)
    report = {
        "schema": "dizzy-audio-samples/1",
        "source_game_ir": str(IR.relative_to(REPO_ROOT)),
        "game_ir_version": sess.engine.ir.get("ir_version"),
        "sample_rate": SR,
        "music_events": meta_song_events,
        "windows": {k: list(v) for k, v in windows.items()},
        "samples": [],
    }
    for name, pcm in captures.items():
        if not len(pcm):
            continue
        path = OUT / f"{name}.wav"
        write_wav(path, pcm)
        info = stats(pcm)
        info.update({
            "name": name,
            "file": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
        report["samples"].append(info)
    (OUT / "analysis.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
