#!/usr/bin/env python
"""Launch the Phase 8 independent Game IR vertical-slice runtime.

Examples:
  python runtime/run_vertical_slice.py --headless
  python runtime/run_vertical_slice.py --headless --scenario output/semantic-model-v2/phase-8/vertical_slice/scenario.json
  python runtime/run_vertical_slice.py                       # interactive pygame window, live keyboard control
  python runtime/run_vertical_slice.py --demo               # interactive window replaying the deterministic slice input
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_IR = REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/game_ir.json"
DEFAULT_SCENARIO = REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/scenario.json"


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 8 independent Game IR runtime for the Dizzy room-0 vertical slice")
    ap.add_argument("--game-ir", default=str(DEFAULT_IR))
    ap.add_argument("--scenario", default=None, help="scenario JSON for deterministic replay")
    ap.add_argument("--headless", action="store_true", help="run deterministically without a GUI")
    ap.add_argument("--ticks", type=int, default=None, help="headless tick count (default: scenario ticks or 250)")
    ap.add_argument("--render-dir", default=None, help="write PNG renders at checkpoints (headless)")
    ap.add_argument("--trace-out", default=None, help="write headless runtime trace JSON")
    ap.add_argument("--scale", type=int, default=2, help="interactive display scale")
    ap.add_argument("--no-audio", action="store_true", help="disable approximate audio cue")
    ap.add_argument("--demo", action="store_true", help="interactive window replaying the recorded slice input")
    ap.add_argument("--frames", type=int, default=None, help="stop interactive demo after N frames (smoke testing)")
    args = ap.parse_args()

    if args.headless:
        from game_ir.adapters.headless import run_headless
        ir_path = Path(args.game_ir)
        scenario_path = args.scenario
        if scenario_path is None and DEFAULT_SCENARIO.is_file():
            scenario_path = str(DEFAULT_SCENARIO)
        scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8")) if scenario_path else None
        checkpoints = [int(x) for x in scenario["comparison"]["checkpoints"]] if scenario else []
        out = run_headless(ir_path, scenario_path, ticks=args.ticks, render_checkpoints=checkpoints, png_dir=args.render_dir)
        summary = {
            "ticks": out["ticks"],
            "final_state_sha256": out["final_state_sha256"],
            "final_state": out["final_state"],
            "events": out["events"],
            "state_hashes": out["state_hashes"],
            "png_paths": out["png_paths"],
        }
        if args.trace_out:
            Path(args.trace_out).write_text(json.dumps({
                "game_ir": out["game_ir"], "scenario": out["scenario"], "ticks": out["ticks"],
                "initial_state": out["initial_state"], "final_state": out["final_state"],
                "snapshots": out["snapshots"], "events": out["events"], "state_hashes": out["state_hashes"],
                "oam_snapshots": out["oam_snapshots"],
            }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({
            "ticks": out["ticks"], "final_state_sha256": out["final_state_sha256"],
            "score": out["final_state"].get("score"), "flag_word": out["final_state"].get("script.flag_word"),
            "player_world_x": out["final_state"].get("player.world_x"),
            "player_screen_x": out["final_state"].get("player.screen_x"),
            "player_screen_y": out["final_state"].get("player.screen_y"),
            "sounds": [(e["tick"], e["sfx_id"]) for e in out["events"] if e["type"] == "sound"],
            "score_events": [(e["tick"], e["score"]) for e in out["events"] if e["type"] == "score"],
            "emit_events": [(e["tick"], e["event"]) for e in out["events"] if e["type"] == "emit"],
        }, indent=2))
        return 0
    from game_ir.adapters.pygame_adapter import run_interactive
    scenario_path = args.scenario
    if args.demo and scenario_path is None:
        scenario_path = str(DEFAULT_SCENARIO)
    res = run_interactive(args.game_ir, scenario_path, scale=args.scale, max_frames=args.frames, use_audio=not args.no_audio, scripted_demo=args.demo)
    print(json.dumps({"frames_run": res["frames_run"], "final_state_sha256": res["final_state_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
