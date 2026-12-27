"""Run a Phase 12 Game IR v0.12 scenario in the independent Python runtime.

Reads only the declarative Game IR directory (game_ir.json, scenario, assets/**);
no ROM, emulator, Ghidra or ROM Inspector dependency.  Emits deterministic JSON
summary hashes for state, events, APU writes, audio driver state and graphics.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
from game_ir.loader import load_game_ir, load_scenario, scenario_actions_by_tick  # noqa: E402
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

P12 = REPO_ROOT / "output/semantic-model-v2/phase-12"


def sha256_text_lines(lines) -> str:
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode("utf-8")); h.update(b"\n")
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir-dir", default=str(P12 / "vertical_slice"))
    ap.add_argument("--scenario", default=str(P12 / "scenarios/scenario_a_integrated.json"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ir_dir = Path(args.ir_dir).resolve()
    doc = load_game_ir(ir_dir / "game_ir.json"); ir = doc.data
    scenario = load_scenario(args.scenario)
    actions = scenario_actions_by_tick(scenario); ticks = int(scenario["ticks"])
    resources = ResourceManager(ir, ir_dir)
    engine = Engine(ir, resources)
    tick_hashes = []; apu_lines = []; audio_state_lines = []
    audio_vars = sorted(k for k in engine.vars if k.startswith(("audio.", "last_sfx_id")))
    for t in range(1, ticks + 1):
        tr = engine.step(actions[t])
        tick_hashes.append(tr.state_sha256)
        for ev in tr.events:
            if ev.get("type") == "apu" and ev.get("event") == "apu.register_write":
                apu_lines.append(f"{t}:{ev['register']}:{ev['value']}")
        audio_state_lines.append("|".join(str(engine.vars[k]) for k in audio_vars))
    event_lines = [json.dumps(e, sort_keys=True) for e in engine.events]
    selected = ("scene.room_id", "scene.room_ready", "player.world_x", "player.screen_y", "player.anim_state",
                "score", "meter.value", "meter.display", "script.flag_word", "script.flag_word6", "script.flag_word7",
                "script.flag_word8", "script.lift.pos_y", "script.lift.mode", "script.lift.overlap", "script.special_flag_00",
                "script.room15_secret_flag", "script.ambient_b4", "secret.popup", "secret.anim_tick", "oam.cursor",
                "t13.record_17_active", "t13.record_33_active", "t13.record_37_active", "t13.record_56_active", "t13.record_59_active",
                "t13.record_07_active", "t13.record_09_active", "t13.record_18_active", "t13.record_51_active",
                "audio.current_song", "audio.desired_song", "audio.song_countdown", "last_sfx_id", "queue.b3", "queue.f2")
    summary = {
        "schema": "rom-inspector-phase12-runtime-run/1", "ir_version": ir["ir_version"],
        "scenario_id": scenario.get("scenario_id"), "ticks": ticks,
        "final_state_sha256": engine.state_hash(),
        "per_tick_state_hashes_sha256": sha256_text_lines(tick_hashes),
        "event_count": len(engine.events), "events_sha256": sha256_text_lines(event_lines),
        "apu_write_count": len(apu_lines), "apu_writes_sha256": sha256_text_lines(apu_lines),
        "audio_state_variables": len(audio_vars), "audio_state_sha256": sha256_text_lines(audio_state_lines),
        "sound_events_sha256": sha256_text_lines(json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "sound"),
        "music_events_sha256": sha256_text_lines(json.dumps(e, sort_keys=True) for e in engine.events if e.get("type") == "music"),
        "final_selected_state": {k: engine.vars[k] for k in selected if k in engine.vars},
    }
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ran ticks={ticks} final={summary['final_state_sha256']} events={summary['event_count']} apu={summary['apu_write_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
