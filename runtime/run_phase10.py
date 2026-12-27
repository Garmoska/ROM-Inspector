#!/usr/bin/env python
"""Launch the Phase 10 independent Game IR v0.10 runtime (Room 0 -> Room 0x0E T02/T13 -> return).

Examples:
  python runtime/run_phase10.py --headless
  python runtime/run_phase10.py --headless --render-dir output/semantic-model-v2/phase-10/vertical_slice/renders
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

DEFAULT_IR = REPO_ROOT / "output/semantic-model-v2/phase-10/vertical_slice/game_ir.json"
DEFAULT_SCENARIO = REPO_ROOT / "output/semantic-model-v2/phase-10/vertical_slice/scenario.json"


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 10 independent Game IR runtime (Room 0x0E T02/T13 exploration and return)")
    ap.add_argument("--game-ir", default=str(DEFAULT_IR))
    ap.add_argument("--scenario", default=str(DEFAULT_SCENARIO))
    ap.add_argument("--headless", action="store_true", help="run deterministically without a GUI (default path)")
    ap.add_argument("--ticks", type=int, default=None, help="override scenario tick count")
    ap.add_argument("--render-dir", default=None, help="write PNG renders at scenario checkpoints")
    ap.add_argument("--trace-out", default=None, help="write full runtime trace JSON")
    ap.add_argument("--validate-only", action="store_true", help="validate IR and scenario resources only")
    args = ap.parse_args()

    from game_ir.loader import load_game_ir, load_scenario
    ir_path = Path(args.game_ir)
    scenario_path = Path(args.scenario) if args.scenario else None
    doc = load_game_ir(ir_path)
    scenario = load_scenario(scenario_path) if scenario_path else None

    if args.validate_only:
        print(json.dumps({"valid": True, "ir_version": doc.data["ir_version"], "scenes": [s["id"] for s in doc.data["scenes"]]}, indent=2))
        return 0

    from game_ir.adapters.headless import run_headless
    checkpoints = [int(x) for x in scenario["comparison"]["checkpoints"]] if scenario else []
    out = run_headless(ir_path, scenario_path, ticks=args.ticks, render_checkpoints=checkpoints, png_dir=args.render_dir)
    final = out["final_state"]
    if args.trace_out:
        Path(args.trace_out).write_text(json.dumps({
            "game_ir": out["game_ir"], "scenario": out["scenario"], "ticks": out["ticks"],
            "initial_state": out["initial_state"], "final_state": final,
            "snapshots": out["snapshots"], "events": out["events"], "state_hashes": out["state_hashes"],
            "oam_snapshots": out["oam_snapshots"], "render_snapshots": out["render_snapshots"],
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "ir_version": doc.data["ir_version"],
        "ticks": out["ticks"],
        "final_state_sha256": out["final_state_sha256"],
        "room": final.get("scene.room_id"),
        "player_world_x": final.get("player.world_x"),
        "player_screen_x": final.get("player.screen_x"),
        "player_screen_y": final.get("player.screen_y"),
        "score": final.get("score"),
        "flag_word_room0": final.get("script.flag_word"),
        "flag_word7_room0e": final.get("script.flag_word7"),
        "visited_flag0": final.get("progress.visited_flag0"),
        "room_ready": final.get("scene.room_ready"),
        "t13_record09_active": final.get("t13.record_09_active"),
        "t13_record11_active": final.get("t13.record_11_active"),
        "t13_record60_active": final.get("t13.record_60_active"),
        "meter": [final.get("meter.value"), final.get("meter.display"), final.get("meter.timer")],
        "scroll_left": (final.get("scroll.left_x_hi", 0) << 8) | final.get("scroll.left_x", 0),
        "scroll_map_col": final.get("scroll.map_col"),
        "scroll_ring_col": final.get("scroll.ring_col"),
        "scroll_fine": final.get("scroll.fine"),
        "sounds": [(e["tick"], e["sfx_id"]) for e in out["events"] if e["type"] == "sound"],
        "score_events": [(e["tick"], e["amount"], e["score"]) for e in out["events"] if e["type"] == "score"],
        "music_events": [(e["tick"], e.get("music_id"), e.get("resource")) for e in out["events"] if e["type"] == "music"],
        "emit_events": [(e["tick"], e["event"]) for e in out["events"] if e["type"] == "emit"],
        "png_paths": out["png_paths"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
