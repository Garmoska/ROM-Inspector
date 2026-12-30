"""Phase 24-27 determinism and reproducibility evidence generator.

Verifies:
  1. identical natural-input scenario runs produce identical per-tick state
     hashes, presentation hashes and rendered frame hashes (v0.16.0);
  2. restart restores tick-0 state/presentation/frame exactly;
  3. scheduler chunking (60/120/240/600 Hz) converges to identical results;
  4. world graph analysis and artifact serialization are byte-deterministic
     across independent rebuilds, with all 17 integrity checks passing;
  5. historical v0.13/v0.14/v0.15 documents remain loadable and the v0.13
     legacy renderer / Phase 15 tick-0 PNG reference remains byte-identical;
  6. the natural capture prefix matches the preserved Phase 13 D3 states
     frame-for-frame (7299/7299 frames).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image  # noqa: E402

from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references  # noqa: E402
from game_ir.presentation import FixedStepScheduler, Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
IR16 = PKG / "game_ir.json"
SCEN = PKG / "scenarios/n1_natural_route_0_to_0x2F.json"
WG_TOOL = REPO_ROOT / "tools/game_ir/build_phase24_27_world_graph.py"
WG_FILES = [
    PKG / "reconstructed/world_graph.json",
    PKG / "reconstructed/world_graph/room_inventory.json",
    PKG / "reconstructed/world_graph/transitions.json",
    PKG / "reconstructed/world_graph/room_coverage_matrix.json",
    PKG / "reconstructed/world_graph/reachability_analysis.json",
    PKG / "evidence/world_graph_validation.json",
]
OUT = PKG / "evidence/determinism_report.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
V15 = REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json"
PHASE15_TICK0_PNG = REPO_ROOT / "output/semantic-model-v2/phase-15/evidence/prototype_renders/s0_initial/tick_0000.png"
PRESERVED_D3 = REPO_ROOT / "output/semantic-model-v2/phase-13-static/runtime/d3_run1/states.ndjson"
N1_STATES = PKG / "evidence/mesence_reference/n1_route_to_2f/states.ndjson"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def scenario_actions(doc: dict[str, Any]) -> dict[int, set[str]]:
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    scen = json.loads(SCEN.read_text(encoding="utf-8"))
    ticks = int(scen["ticks"])
    acts = scenario_actions(scen)
    snap_ticks = sorted(set(int(t) for t in scen.get("snapshot_ticks", [])))
    snap_set = set(snap_ticks)
    result: dict[str, Any] = {
        "schema": "rom-inspector-phase24-27-determinism/1",
        "ir_path": str(IR16.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR16),
        "scenario_path": str(SCEN.relative_to(REPO_ROOT)).replace("\\", "/"),
        "scenario_sha256": sha256_file(SCEN),
        "ticks": ticks,
    }

    # ---- 1 & 2: identical runs + restart ------------------------------------
    def run_full(session: Room0Session) -> dict[str, Any]:
        session.restart()
        state_hashes = []
        pres_hashes: dict[int, str] = {}
        frame_hashes: dict[int, str] = {}
        for t in range(0, ticks + 1):
            if t > 0:
                session.step(acts.get(t, set()))
            state_hashes.append(session.state_hash())
            if t in snap_set:
                pres_hashes[t] = session.presentation_state_hash()
                frame_hashes[t] = sha256_bytes(session.render().rgb)
        return {
            "state_hashes": state_hashes,
            "presentation_hashes": pres_hashes,
            "frame_hashes": frame_hashes,
            "final_room": int(session.engine.vars.get("scene.room_id", 0)),
            "final_world_x": int(session.engine.vars.get("player.world_x", 0)),
            "final_score": int(session.engine.vars.get("score", 0)),
            "state_chain_digest": sha256_bytes("".join(state_hashes).encode("ascii")),
        }

    s = Room0Session(IR16, key_bindings={})
    s.restart()
    tick0_state = s.state_hash()
    tick0_pres = s.presentation_state_hash()
    tick0_frame = sha256_bytes(s.render().rgb)
    tick0_vars = dict(s.engine.vars)
    run_a = run_full(s)
    # restart from fully-run state and compare tick 0
    s.restart()
    st0b, pr0b, fr0b = s.state_hash(), s.presentation_state_hash(), sha256_bytes(s.render().rgb)
    restart_vars_ok = s.engine.vars == tick0_vars and s.engine.tick == 0
    run_b = run_full(s)

    result["identical_runs"] = {
        "state_hashes_identical": run_a["state_hashes"] == run_b["state_hashes"],
        "state_chain_digest": run_a["state_chain_digest"],
        "distinct_state_hashes": len(set(run_a["state_hashes"])),
        "presentation_hashes_identical": run_a["presentation_hashes"] == run_b["presentation_hashes"],
        "presentation_check_ticks": snap_ticks,
        "presentation_hashes": {str(k): v for k, v in sorted(run_a["presentation_hashes"].items())},
        "frame_hashes_identical": run_a["frame_hashes"] == run_b["frame_hashes"],
        "frame_hashes": {str(k): v for k, v in sorted(run_a["frame_hashes"].items())},
        "distinct_frame_hashes": len(set(run_a["frame_hashes"].values())),
        "final_tick_state_hash": run_a["state_hashes"][-1],
        "final_tick_presentation_hash": run_a["presentation_hashes"].get(ticks),
        "final_tick_frame_hash": run_a["frame_hashes"].get(ticks),
        "final_room": run_a["final_room"],
        "final_world_x": run_a["final_world_x"],
        "final_score": run_a["final_score"],
    }
    result["restart"] = {
        "state_hash_tick0": tick0_state,
        "state_hash_after_full_run_restart": st0b,
        "presentation_hash_tick0": tick0_pres,
        "presentation_hash_after_full_run_restart": pr0b,
        "frame_hash_tick0": tick0_frame,
        "frame_hash_after_full_run_restart": fr0b,
        "vars_restored": restart_vars_ok,
        "matches": (tick0_state == st0b and tick0_pres == pr0b and tick0_frame == fr0b
                    and restart_vars_ok),
    }

    # ---- 3: chunking ---------------------------------------------------------
    chunk_limit = 700

    def chunk_run(hz: float) -> dict[str, Any]:
        sess = Room0Session(IR16, key_bindings={}, scheduler=FixedStepScheduler(hz=hz))
        sess.restart()
        frames = int(round(chunk_limit / 60.0 * hz))
        for _ in range(frames + 5):
            sess.advance(1.0 / hz, action_source=lambda: acts.get(sess.engine.tick + 1, set()))
            if sess.engine.tick >= chunk_limit:
                break
        return {"hz": hz, "ticks": sess.engine.tick, "state_hash": sess.state_hash(),
                "presentation_hash": sess.presentation_state_hash(),
                "frame_hash": sha256_bytes(sess.render().rgb),
                "room": int(sess.engine.vars.get("scene.room_id", 0))}

    chunks = {str(int(hz)): chunk_run(hz) for hz in (60, 120, 240, 600)}
    result["chunking"] = chunks

    # ---- 4: world graph rebuild determinism ---------------------------------
    def wg_hashes() -> dict[str, str]:
        return {str(p.relative_to(REPO_ROOT)).replace("\\", "/"): sha256_file(p) for p in WG_FILES}

    h0 = wg_hashes()
    ok_builds = True
    build_errors = []
    for i in range(2):
        proc = subprocess.run([sys.executable, str(WG_TOOL)], cwd=str(REPO_ROOT),
                              capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            ok_builds = False
            build_errors.append(proc.stderr[-1000:] or proc.stdout[-1000:])
    h2 = wg_hashes()
    wg_val = json.loads((PKG / "evidence/world_graph_validation.json").read_text(encoding="utf-8"))
    result["world_graph_determinism"] = {
        "tool": str(WG_TOOL.relative_to(REPO_ROOT)).replace("\\", "/"),
        "rebuild_runs": 2,
        "rebuild_success": ok_builds,
        "build_errors": build_errors,
        "hashes_before": h0,
        "hashes_after_two_rebuilds": h2,
        "identical_across_rebuilds": h0 == h2 and ok_builds,
        "validation_all_pass": bool(wg_val.get("all_checks_pass")),
        "validation_checks": len(wg_val.get("checks", [])),
        "world_graph_sha256": sha256_file(PKG / "reconstructed/world_graph.json"),
    }

    # ---- 5: historical compatibility ----------------------------------------
    hist = {}
    for ver, path in (("0.13.0", V13), ("0.14.0", V14), ("0.15.0", V15), ("0.16.0", IR16)):
        doc = load_game_ir(path)
        hist[ver] = {
            "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "sha256": sha256_file(path),
            "schema_errors": len(validate_game_ir(doc.data)),
            "semantic_errors": len(validate_semantic_references(doc.data)),
        }
    s13 = Room0Session(V13, key_bindings={})
    s14 = Room0Session(V14, key_bindings={})
    s15 = Room0Session(V15, key_bindings={})
    ref_im = Image.open(PHASE15_TICK0_PNG).convert("RGB")
    ref_bytes = ref_im.tobytes()
    f13, f14, f15 = s13.render(), s14.render(), s15.render()
    legacy = {
        "phase15_tick0_png": str(PHASE15_TICK0_PNG.relative_to(REPO_ROOT)).replace("\\", "/"),
        "v013_legacy_path_enabled": s13.renderer.presentation.enabled is False,
        "v013_render_matches_phase15_png": f13.rgb == ref_bytes,
        "v014_tick0_rgb_matches_v015_tick0_rgb": f14.rgb == f15.rgb,
        "v013_semantic_errors": hist["0.13.0"]["semantic_errors"],
        "v014_semantic_errors": hist["0.14.0"]["semantic_errors"],
    }
    result["historical_compatibility"] = {"versions": hist, "legacy_renderer": legacy}

    # ---- 6: natural capture vs preserved Phase 13 D3 ------------------------
    def read_lines(p: Path) -> list[str]:
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    d3 = {int(r["f"]): r for r in read_lines(PRESERVED_D3)}
    n1 = {int(r["f"]): r for r in read_lines(N1_STATES) if int(r["f"]) <= max(d3)}
    common = sorted(set(d3) & set(n1))
    diff_frames = [f for f in common if d3[f] != n1[f]]
    result["preserved_reference_reproducibility"] = {
        "preserved": str(PRESERVED_D3.relative_to(REPO_ROOT)).replace("\\", "/"),
        "preserved_sha256": sha256_file(PRESERVED_D3),
        "new_capture_states": str(N1_STATES.relative_to(REPO_ROOT)).replace("\\", "/"),
        "new_capture_states_sha256": sha256_file(N1_STATES),
        "frames_compared": len(common),
        "identical_frames": len(common) - len(diff_frames),
        "identical": not diff_frames,
        "diff_frames": diff_frames[:10],
    }

    checks = {
        "identical_runs_state_hashes_identical": result["identical_runs"]["state_hashes_identical"],
        "identical_runs_presentation_hashes_identical": result["identical_runs"]["presentation_hashes_identical"],
        "identical_runs_frame_hashes_identical": result["identical_runs"]["frame_hashes_identical"],
        "restart_restores_tick0": result["restart"]["matches"],
        "chunking_identical": len({(v["state_hash"], v["presentation_hash"], v["frame_hash"], v["ticks"])
                                   for v in chunks.values()}) == 1,
        "world_graph_deterministic": result["world_graph_determinism"]["identical_across_rebuilds"],
        "world_graph_validation_all_pass": result["world_graph_determinism"]["validation_all_pass"],
        "historical_documents_all_load": all(v["schema_errors"] == 0 and v["semantic_errors"] == 0
                                             for v in hist.values()),
        "legacy_v013_render_matches_phase15_png": legacy["v013_render_matches_phase15_png"],
        "v014_v015_room0_render_identical": legacy["v014_tick0_rgb_matches_v015_tick0_rgb"],
        "natural_capture_matches_preserved_d3": result["preserved_reference_reproducibility"]["identical"],
    }
    result["checks"] = checks
    result["all_pass"] = all(checks.values())
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "determinism_all_pass": result["all_pass"],
        "checks": checks,
        "state_chain_digest": result["identical_runs"]["state_chain_digest"],
        "final_room": result["identical_runs"]["final_room"],
        "final_world_x": result["identical_runs"]["final_world_x"],
        "final_score": result["identical_runs"]["final_score"],
        "world_graph_sha256": result["world_graph_determinism"]["world_graph_sha256"],
        "d3_frames_identical": f"{result['preserved_reference_reproducibility']['identical_frames']}/{result['preserved_reference_reproducibility']['frames_compared']}",
    }, indent=2, sort_keys=True))
    return 0 if result["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
