"""Run the Phase 11 Game IR scenario in the independent Python runtime.

Reads only the declarative Game IR directory (game_ir.json, scenario.json, assets/**);
no ROM, emulator, Ghidra or ROM Inspector dependency.  Produces a deterministic JSON
summary of state hashes, event stream hashes, audio driver state and APU register writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.loader import load_game_ir, load_scenario, scenario_actions_by_tick  # noqa: E402
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402


def sha256_text_lines(lines) -> str:
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir-dir", default=str(REPO_ROOT / "output/semantic-model-v2/phase-11/vertical_slice"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ir_dir = Path(args.ir_dir).resolve()
    doc = load_game_ir(ir_dir / "game_ir.json")
    ir = doc.data
    scenario = load_scenario(ir_dir / "scenario.json")
    actions = scenario_actions_by_tick(scenario)
    ticks = int(scenario["ticks"])
    resources = ResourceManager(ir, ir_dir)
    engine = Engine(ir, resources)
    tick_hashes = []
    apu_lines = []
    audio_state_lines = []
    audio_vars = sorted(k for k in engine.vars if k.startswith(("audio.", "last_sfx_id")))
    for t in range(1, ticks + 1):
        tr = engine.step(actions[t])
        tick_hashes.append(tr.state_sha256)
        for ev in tr.events:
            if ev.get("type") == "apu" and ev.get("event") == "apu.register_write":
                apu_lines.append(f"{t}:{ev['register']}:{ev['value']}")
        audio_state_lines.append("|".join(str(engine.vars[k]) for k in audio_vars))
    event_lines = [json.dumps(e, sort_keys=True) for e in engine.events]
    summary = {
        "schema": "rom-inspector-phase11-runtime-run/1",
        "ir_version": ir["ir_version"],
        "ticks": ticks,
        "final_state_sha256": engine.state_hash(),
        "per_tick_state_hashes_sha256": sha256_text_lines(tick_hashes),
        "event_count": len(engine.events),
        "events_sha256": sha256_text_lines(event_lines),
        "apu_write_count": len(apu_lines),
        "apu_writes_sha256": sha256_text_lines(apu_lines),
        "audio_state_variables": len(audio_vars),
        "audio_state_sha256": sha256_text_lines(audio_state_lines),
        "sound_events_sha256": sha256_text_lines(json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "sound"),
        "music_events_sha256": sha256_text_lines(json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "music"),
        "final_selected_state": {k: engine.vars[k] for k in (
            "scene.room_id", "scene.room_ready", "player.world_x", "player.screen_y", "player.anim_state",
            "score", "meter.value", "meter.display", "script.flag_word", "script.flag_word6", "script.flag_word7",
            "t13.record_07_active", "t13.record_09_active", "t13.record_18_active", "t13.record_51_active",
            "audio.current_song", "audio.desired_song", "audio.song_countdown", "last_sfx_id") if k in engine.vars},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ran ticks={ticks} final={summary['final_state_sha256']} events={summary['event_count']} apu={summary['apu_write_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
