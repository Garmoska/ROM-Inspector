"""Run a Phase 14 Game IR v0.13.0 scenario in the independent Python runtime.

Reads only the declarative Game IR directory (game_ir.json, scenario, assets/**);
no ROM, emulator, Ghidra or ROM Inspector dependency.  Emits deterministic JSON
summary hashes for state, events, APU writes, audio driver state and graphics.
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

P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"

SELECTED_VARS = (
    "scene.room_id", "scene.room_ready", "player.world_x", "player.screen_y", "player.anim_state",
    "player.anim_desired", "player.mode", "player.submode", "player.life_count",
    "score", "meter.value", "meter.display", "meter.timer", "secret.popup", "secret.popup_value",
    "secret.anim_tick", "secret.cooldown", "oam.cursor", "frame", "script.lift.pos_y",
    "script.lift.mode", "script.lift.overlap", "audio.current_song", "audio.desired_song",
    "audio.song_countdown", "last_sfx_id", "queue.f2", "script.decor_state_b1",
    "elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
    "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled",
    "script.special_flag_00", "script.special_flag_01", "script.special_flag_02",
    "script.special_flag_03", "script.special_flag_04",
    "progress.visited_flag0", "progress.visited_flag1", "progress.visited_flag2",
    "progress.visited_flag3", "progress.visited_flag4", "progress.visited_flag5",
    "progress.visited_flag6", "progress.visited_flag7",
)


def sha256_text_lines(lines) -> str:
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_scenario(ir_dir: Path, scenario_path: Path, trace_checkpoints: list[int] | None = None) -> tuple[dict, list[dict]]:
    ir_dir = Path(ir_dir).resolve()
    doc = load_game_ir(ir_dir / "game_ir.json")
    ir = doc.data
    scenario = load_scenario(scenario_path)
    actions = scenario_actions_by_tick(scenario)
    ticks = int(scenario["ticks"])
    resources = ResourceManager(ir, ir_dir)
    engine = Engine(ir, resources)
    tick_hashes: list[str] = []
    apu_lines: list[str] = []
    audio_state_lines: list[str] = []
    audio_vars = sorted(k for k in engine.vars if k.startswith(("audio.", "last_sfx_id")))
    checkpoints = sorted(set(trace_checkpoints or []))
    traces: list[dict] = []
    if 0 in checkpoints:
        traces.append({"tick": 0, "frame": 899, "state_sha256": engine.state_hash(),
                       "selected": {k: engine.vars[k] for k in SELECTED_VARS if k in engine.vars}})
    for t in range(1, ticks + 1):
        tr = engine.step(actions[t])
        tick_hashes.append(tr.state_sha256)
        for ev in tr.events:
            if ev.get("type") == "apu" and ev.get("event") == "apu.register_write":
                apu_lines.append(f"{t}:{ev['register']}:{ev['value']}")
        audio_state_lines.append("|".join(str(engine.vars[k]) for k in audio_vars))
        if t in checkpoints:
            traces.append({"tick": t, "frame": 899 + t, "state_sha256": tr.state_sha256,
                           "selected": {k: engine.vars[k] for k in SELECTED_VARS if k in engine.vars}})
    event_lines = [json.dumps(e, sort_keys=True) for e in engine.events]
    summary = {
        "schema": "rom-inspector-phase14-runtime-run/1",
        "ir_version": ir["ir_version"],
        "ir_sha256": sha256_file(ir_dir / "game_ir.json"),
        "scenario_id": scenario.get("scenario_id"),
        "scenario_sha256": sha256_file(scenario_path),
        "ticks": ticks,
        "final_state_sha256": engine.state_hash(),
        "per_tick_state_hashes_sha256": sha256_text_lines(tick_hashes),
        "event_count": len(engine.events),
        "events_sha256": sha256_text_lines(event_lines),
        "apu_write_count": len(apu_lines),
        "apu_writes_sha256": sha256_text_lines(apu_lines),
        "audio_state_variables": len(audio_vars),
        "audio_state_sha256": sha256_text_lines(audio_state_lines),
        "sound_events_sha256": sha256_text_lines(
            json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "sound"),
        "music_events_sha256": sha256_text_lines(
            json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "music"),
        "final_selected_state": {k: engine.vars[k] for k in SELECTED_VARS if k in engine.vars},
    }
    return summary, traces


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir-dir", default=str(P14 / "vertical_slice"))
    ap.add_argument("--scenario", default=str(P14 / "scenarios/d1_prefix_4400_scenario.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--trace-out", default=None)
    ap.add_argument("--checkpoints", default="")
    args = ap.parse_args()
    checkpoints = [int(x) for x in args.checkpoints.split(",") if x.strip()]
    summary, traces = run_scenario(Path(args.ir_dir), Path(args.scenario), checkpoints)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.trace_out:
        tp = Path(args.trace_out)
        tp.parent.mkdir(parents=True, exist_ok=True)
        tp.write_text(json.dumps({"schema": "rom-inspector-phase14-runtime-trace/1",
                                  "scenario_id": summary["scenario_id"], "checkpoints": traces},
                                 indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ran ticks={summary['ticks']} final={summary['final_state_sha256']} "
          f"events={summary['event_count']} apu={summary['apu_write_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
