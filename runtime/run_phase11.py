#!/usr/bin/env python
"""Launch the Phase 11 independent Game IR v0.11 runtime (Room 0 -> 0x0E -> 0x0D -> 0x0E right side, scripts, audio).

Examples:
  python runtime/run_phase11.py --headless
  python runtime/run_phase11.py --headless --render-dir output/semantic-model-v2/phase-11/vertical_slice/renders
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

DEFAULT_IR = REPO_ROOT / "output/semantic-model-v2/phase-11/vertical_slice/game_ir.json"
DEFAULT_SCENARIO = REPO_ROOT / "output/semantic-model-v2/phase-11/vertical_slice/scenario.json"


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 11 independent Game IR runtime (world graph, room scripts, audio register model)")
    ap.add_argument("--game-ir", default=str(DEFAULT_IR))
    ap.add_argument("--scenario", default=str(DEFAULT_SCENARIO))
    ap.add_argument("--headless", action="store_true", help="run deterministically without a GUI (default path)")
    ap.add_argument("--ticks", type=int, default=None, help="override scenario tick count")
    ap.add_argument("--render-dir", default=None, help="write PNG renders at scenario render checkpoints")
    ap.add_argument("--trace-out", default=None, help="write full runtime trace JSON")
    ap.add_argument("--validate-only", action="store_true", help="validate IR and scenario resources only")
    args = ap.parse_args()

    from game_ir.loader import load_game_ir, load_scenario
    ir_path = Path(args.game_ir)
    scenario_path = Path(args.scenario) if args.scenario else None
    doc = load_game_ir(ir_path)
    scenario = load_scenario(scenario_path) if scenario_path else None
    if args.validate_only:
        print(json.dumps({"valid": True, "ir_version": doc.data["ir_version"], "scenes": [s["id"] for s in doc.data["scenes"]],
                          "variables": len(doc.data["state"]["variables"])}, indent=2))
        return 0

    from game_ir.loader import scenario_actions_by_tick
    from game_ir.runtime.engine import Engine
    from game_ir.systems.resources import ResourceManager
    resources = ResourceManager(doc.data, ir_path.parent)
    actions = scenario_actions_by_tick(scenario) if scenario else None
    ticks = args.ticks if args.ticks is not None else int(scenario["ticks"])
    engine = Engine(doc.data, resources)
    initial = dict(engine.vars)
    snapshots = [initial]
    state_hashes = [engine.state_hash()]
    oam_snapshots = {}
    render_snapshots = {}
    render_at = set(int(x) for x in (scenario.get("comparison", {}).get("render_checkpoints", []) if scenario else [])) if args.render_dir else set()
    from game_ir.systems.render import Renderer
    renderer = Renderer(doc.data, resources) if args.render_dir else None
    png_dir = Path(args.render_dir) if args.render_dir else None
    if png_dir is not None:
        png_dir.mkdir(parents=True, exist_ok=True)
    for t in range(1, ticks + 1):
        engine.step(actions[t] if actions else set())
        snapshots.append(dict(engine.vars))
        state_hashes.append(engine.state_hash())
        frame = 899 + t
        if renderer is not None and frame in render_at:
            scene = renderer.scene_for(engine.vars)
            try:
                oam_snapshots[t] = renderer.build_semantic_oam(engine.vars, events=engine.events, current_tick=t)
                render_snapshots[t] = renderer.render(engine.vars, events=engine.events, current_tick=t).save_png(png_dir / f"runtime_frame_{frame:04d}.png", scale=2)
            except Exception as exc:
                # Room 0x0D rendering is intentionally excluded (U27); record the classified exclusion.
                render_snapshots[t] = {"excluded": True, "scene": scene["id"], "reason": str(exc)}
    out = {"game_ir": str(ir_path), "scenario": str(scenario_path), "ticks": ticks, "initial_state": initial, "final_state": snapshots[-1],
           "snapshots": snapshots, "events": engine.events, "state_hashes": state_hashes, "oam_snapshots": oam_snapshots, "render_snapshots": render_snapshots,
           "final_state_sha256": engine.state_hash()}
    final = out["final_state"]
    events = out["events"]
    if args.trace_out:
        Path(args.trace_out).write_text(json.dumps({
            "game_ir": out["game_ir"], "scenario": out["scenario"], "ticks": out["ticks"],
            "initial_state": out["initial_state"], "final_state": final,
            "snapshots": out["snapshots"], "events": events, "state_hashes": out["state_hashes"],
            "oam_snapshots": out["oam_snapshots"], "render_snapshots": out["render_snapshots"],
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    apu = [e for e in events if e.get("type") == "apu"]
    print(json.dumps({
        "ir_version": doc.data["ir_version"],
        "ticks": out["ticks"],
        "final_state_sha256": out["final_state_sha256"],
        "room": final.get("scene.room_id"),
        "player_world_x": final.get("player.world_x"),
        "player_screen_x": final.get("player.screen_x"),
        "player_screen_y": final.get("player.screen_y"),
        "score": final.get("score"),
        "meter": [final.get("meter.value"), final.get("meter.display"), final.get("meter.timer")],
        "flag_word_room0": final.get("script.flag_word"),
        "flag_word6_room0d": final.get("script.flag_word6"),
        "flag_word7_room0e": final.get("script.flag_word7"),
        "t13_record07_active": final.get("t13.record_07_active"),
        "t13_record09_active": final.get("t13.record_09_active"),
        "t13_record18_active": final.get("t13.record_18_active"),
        "t13_record51_active": final.get("t13.record_51_active"),
        "audio_current_song": final.get("audio.current_song"),
        "audio_desired_song": final.get("audio.desired_song"),
        "apu_register_writes": len(apu),
        "sounds": [(e["tick"], e["sfx_id"]) for e in events if e["type"] == "sound"],
        "score_events": [(e["tick"], e["amount"], e["score"]) for e in events if e["type"] == "score"],
        "music_events": [(e["tick"], e.get("music_id"), e.get("resource")) for e in events if e["type"] == "music"],
        "emit_events": [(e["tick"], e["event"]) for e in events if e["type"] == "emit"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
