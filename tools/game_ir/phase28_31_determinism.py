"""Phase 28-31 determinism / performance evidence generator (v0.17.0)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import FixedStepScheduler, Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
IR17 = PKG / "game_ir.json"
IR16 = REPO_ROOT / "output/semantic-model-v2/phase-24-27/game_ir.json"
SCEN = REPO_ROOT / "output/semantic-model-v2/phase-24-27/scenarios/n1_natural_route_0_to_0x2F.json"
OUT = PKG / "evidence/determinism_report.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: Path) -> str:
    return sha(Path(p).read_bytes())


def actions_from(doc: dict[str, Any], ticks: int) -> list[set[str]]:
    acts = [set() for _ in range(ticks + 1)]
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            if 1 <= t <= ticks:
                acts[t].update(w["actions"])
    return acts


def run_route(ir_path: Path, acts: list[set[str]], ticks: int, snap: set[int]) -> dict[str, Any]:
    s = Room0Session(str(ir_path), key_bindings={})
    s.restart()
    state_hashes = [s.state_hash()]
    pres: dict[int, str] = {}
    frames: dict[int, str] = {}
    t0 = time.time()
    for t in range(1, ticks + 1):
        s.step(acts[t])
        state_hashes.append(s.state_hash())
        if t in snap:
            pres[t] = s.presentation_state_hash()
            frames[t] = sha(s.render().rgb)
    elapsed = time.time() - t0
    return {"state_hashes": state_hashes, "pres": pres, "frames": frames,
            "final_vars": {k: s.engine.vars[k] for k in ("scene.room_id", "player.world_x",
                                                         "player.screen_y", "score", "frame")},
            "elapsed": elapsed,
            "state_chain_digest": sha("".join(state_hashes).encode())}


def main() -> int:
    scen = json.loads(SCEN.read_text(encoding="utf-8"))
    ticks = int(scen["ticks"])
    acts = actions_from(scen, ticks)
    snap = set(int(t) for t in (scen.get("snapshot_ticks") or scen.get("screenshot_ticks") or []))
    snap.update({1, 200, 2000, 4000, 6000, ticks})

    # two identical full runs + restart
    s = Room0Session(str(IR17), key_bindings={})
    s.restart()
    tick0_state = s.state_hash()
    tick0_pres = s.presentation_state_hash()
    tick0_frame = sha(s.render().rgb)
    tick0_vars = dict(s.engine.vars)
    run_a = run_route(IR17, acts, ticks, snap)
    s.restart()
    restart_ok = (s.state_hash() == tick0_state and s.presentation_state_hash() == tick0_pres
                  and sha(s.render().rgb) == tick0_frame and s.engine.vars == tick0_vars
                  and s.engine.tick == 0)
    run_b = run_route(IR17, acts, ticks, snap)

    # scheduler chunking (fixed-step advance produces identical tick sequence)
    chunk_limit = 700

    def chunk_run(hz: float) -> dict[str, Any]:
        sess = Room0Session(str(IR17), key_bindings={}, scheduler=FixedStepScheduler(hz=hz))
        sess.restart()
        frames = int(round(chunk_limit / 60.0 * hz))
        for _ in range(frames + 5):
            sess.advance(1.0 / hz, action_source=lambda: acts[min(sess.engine.tick + 1, ticks)])
            if sess.engine.tick >= chunk_limit:
                break
        return {"hz": hz, "ticks": sess.engine.tick, "state_hash": sess.state_hash(),
                "presentation_hash": sess.presentation_state_hash(),
                "frame_hash": sha(sess.render().rgb),
                "room": int(sess.engine.vars.get("scene.room_id", 0))}
    chunks = {str(int(hz)): chunk_run(hz) for hz in (60, 120, 240, 600)}
    ref = Room0Session(str(IR17), key_bindings={})
    ref.restart()
    for t in range(1, chunk_limit + 1):
        ref.step(acts[t])
    chunk_ref = ref.state_hash()
    chunk_ref_pres = ref.presentation_state_hash()
    chunk_ref_frame = sha(ref.render().rgb)
    chunk_results = {hz: v["state_hash"] for hz, v in chunks.items()}
    chunking_ok = (all(v["ticks"] == chunk_limit and v["state_hash"] == chunk_ref
                       and v["presentation_hash"] == chunk_ref_pres
                       and v["frame_hash"] == chunk_ref_frame
                       for v in chunks.values()))

    # v0.17 repeated controlled-entry room route (fresh sessions) determinism
    def controlled_hash() -> str:
        sess = Room0Session(str(IR17), key_bindings={})
        sess.engine.vars["scene.room_id"] = 2
        sess.engine.vars["scene.loading"] = 1
        sess.engine.vars["scene.load_ticks_left"] = 14
        sess.engine.vars["loader.spawn_adjust_flag"] = 1
        sess.engine.vars["player.world_x"] = 128
        for t in range(1, 81):
            sess.step({"right"} if 10 <= t < 30 else ({"left"} if 40 <= t < 60 else set()))
        return sess.state_hash()
    c1, c2 = controlled_hash(), controlled_hash()

    # performance: per-tick time v0.16 vs v0.17 on a 2000-tick prefix (informational)
    def time_prefix(ir_path: Path, n: int = 2000) -> float:
        sess = Room0Session(str(ir_path), key_bindings={})
        sess.restart()
        t0 = time.time()
        for t in range(1, n + 1):
            sess.step(acts[t])
        return (time.time() - t0) / n * 1000.0

    # v0.17 global build determinism (rebuild IR and compare hash)
    before = sha_file(IR17)
    subprocess.run([sys.executable, str(REPO_ROOT / "tools/game_ir/build_phase28_31_ir.py")],
                   cwd=str(REPO_ROOT), check=True, capture_output=True, text=True)
    after = sha_file(IR17)
    # note: rebuild rewrites assets/IR identically; determinism verified by hash equality
    perf = {"v0_16_ms_per_tick": round(time_prefix(IR16), 4),
            "v0_17_ms_per_tick": round(time_prefix(IR17), 4)}

    result = {
        "schema": "rom-inspector-phase28-31-determinism/1",
        "ir_path": str(IR17.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": after,
        "scenario": "n1_natural_route_0_to_0x2F", "ticks": ticks,
        "identical_runs": {
            "state_hashes_identical": run_a["state_hashes"] == run_b["state_hashes"],
            "state_chain_digest": run_a["state_chain_digest"],
            "presentation_hashes_identical": run_a["pres"] == run_b["pres"],
            "frame_hashes_identical": run_a["frames"] == run_b["frames"],
            "final_vars": run_a["final_vars"],
            "elapsed_seconds": round(run_a["elapsed"], 2),
        },
        "restart_restores_tick0": bool(restart_ok),
        "scheduler_chunking_identical": bool(chunking_ok),
        "scheduler_reference_hash": chunk_ref,
        "scheduler_chunk_hashes": chunk_results,
        "scheduler_chunks_full": chunks,
        "controlled_entry_repeat_identical": c1 == c2,
        "ir_rebuild_byte_identical": before == after,
        "ir_sha256_before": before,
        "performance": perf,
        "checks": {
            "identical_runs": run_a["state_hashes"] == run_b["state_hashes"] and run_a["frames"] == run_b["frames"],
            "restart": bool(restart_ok),
            "chunking": bool(chunking_ok),
            "controlled_repeat": c1 == c2,
            "ir_rebuild": before == after,
        },
    }
    result["all_checks_true"] = all(result["checks"].values())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"all_checks_true": result["all_checks_true"], "checks": result["checks"],
                      "perf": perf, "ir_sha256": after}, indent=2))
    return 0 if result["all_checks_true"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
