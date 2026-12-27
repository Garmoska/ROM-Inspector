"""Phase 16-19 determinism and v0.13/v0.14 compatibility evidence.

Outputs:
  output/semantic-model-v2/phase-16-19/evidence/determinism_report.json
  output/semantic-model-v2/phase-16-19/evidence/v013_v014_engine_equivalence.json
  output/semantic-model-v2/phase-16-19/evidence/legacy_renderer_equivalence.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image  # noqa: E402

from game_ir.presentation import FixedStepScheduler, Room0Session  # noqa: E402
from game_ir.presentation.presentation_model import Room0Presentation  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
IR_V14 = PKG / "game_ir.json"
IR_V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V013_SHA = "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"
EV = PKG / "evidence"


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def actions_for_scenario(path: Path) -> tuple[int, dict[int, set[str]]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return int(doc["ticks"]), acts


def run_script(session: Room0Session, ticks: int, acts: dict[int, set[str]],
               render_ticks: set[int] | None = None) -> dict[str, Any]:
    session.restart()
    state_hashes = [session.state_hash()]
    pres_hashes = [session.presentation_state_hash()]
    frame_hashes: dict[int, str] = {}
    for t in range(1, ticks + 1):
        session.step(acts.get(t, set()))
        state_hashes.append(session.state_hash())
        pres_hashes.append(session.presentation_state_hash())
        if render_ticks and t in render_ticks:
            frame_hashes[t] = sha_bytes(session.render().rgb)
    return {
        "state_hashes": state_hashes,
        "presentation_hashes": pres_hashes,
        "frame_hashes": frame_hashes,
        "final_state_hash": session.state_hash(),
        "final_presentation_hash": session.presentation_state_hash(),
    }


def determinism() -> dict[str, Any]:
    s4 = PKG / "scenarios/s4_key_interaction.json"
    ticks, acts = actions_for_scenario(s4)
    render_ticks = {0, 332, 400, 576, 577, 600}
    session = Room0Session(IR_V14, key_bindings={})
    # repeated identical runs
    run_a = run_script(session, ticks, acts, render_ticks)
    run_b = run_script(session, ticks, acts, render_ticks)
    repeat_identical = (
        run_a["state_hashes"] == run_b["state_hashes"]
        and run_a["presentation_hashes"] == run_b["presentation_hashes"]
        and run_a["frame_hashes"] == run_b["frame_hashes"]
    )
    # render tick0 hash for restart comparison
    session.restart()
    fresh_frame0 = sha_bytes(session.render().rgb)
    fresh_pres0 = session.presentation_state_hash()
    fresh_state0 = session.state_hash()
    # chunking: drive the same 240-tick script through FixedStepScheduler at 4 rates
    chunking: dict[str, Any] = {}
    chunk_ticks = 240
    for hz in (60, 120, 240, 600):
        s = Room0Session(IR_V14, key_bindings={}, scheduler=FixedStepScheduler(hz=float(hz)))
        s.restart()

        def next_actions() -> set[str]:
            return acts.get(s.engine.tick + 1, set())

        frames = int(round(chunk_ticks / 60.0 * hz))
        for _ in range(frames):
            s.advance(1.0 / hz, action_source=next_actions)
            if s.engine.tick >= chunk_ticks:
                break
        chunking[str(hz)] = {
            "ticks": s.engine.tick,
            "final_state_hash": s.state_hash(),
            "final_presentation_hash": s.presentation_state_hash(),
            "final_frame_hash": sha_bytes(s.render().rgb),
        }
    chunk_ref = chunking["60"]
    chunking_identical = all(
        v["ticks"] == chunk_ref["ticks"]
        and v["final_state_hash"] == chunk_ref["final_state_hash"]
        and v["final_presentation_hash"] == chunk_ref["final_presentation_hash"]
        and v["final_frame_hash"] == chunk_ref["final_frame_hash"]
        for v in chunking.values()
    )
    # restart restores exact tick-0 state/presentation/render
    session.restart()
    restart_state = session.state_hash()
    restart_pres = session.presentation_state_hash()
    restart_frame = sha_bytes(session.render().rgb)
    restart_ok = (
        restart_state == fresh_state0
        and restart_pres == fresh_pres0
        and restart_frame == fresh_frame0
    )
    # dynamic door patch determinism and ordering
    session.restart()
    patch_ticks: dict[str, Any] = {}
    for t in range(1, 601):
        session.step(acts.get(t, set()))
        if t in (575, 576, 577, 578, 600):
            snap = session.presentation_state()
            patch_ticks[str(t)] = {
                "applied_patches": snap["applied_patches"],
                "presentation_hash": session.presentation_state_hash(),
                "frame_hash": sha_bytes(session.render().rgb),
            }
    door_ok = (
        patch_ticks["575"]["applied_patches"] == []
        and [p["patch"] for p in patch_ticks["576"]["applied_patches"]] == [44]
        and [p["patch"] for p in patch_ticks["577"]["applied_patches"]] == [44, 52]
        and [p["patch"] for p in patch_ticks["578"]["applied_patches"]] == [44, 52]
    )
    # every tick presentation hash equal across repeat run is already in repeat_identical
    return {
        "schema": "rom-inspector-phase16-19-determinism/1",
        "ir_path": str(IR_V14.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha_file(IR_V14),
        "scenario": "s4_key_interaction",
        "ticks": ticks,
        "checks": {
            "identical_input_sequences_same_engine_state_hash": run_a["state_hashes"] == run_b["state_hashes"],
            "identical_input_sequences_same_presentation_hash_per_tick": run_a["presentation_hashes"] == run_b["presentation_hashes"],
            "identical_input_sequences_same_frame_hashes": run_a["frame_hashes"] == run_b["frame_hashes"],
            "different_update_chunking_same_result": chunking_identical,
            "restart_restores_tick0_state_presentation_and_render": restart_ok,
            "door_patch_queue_order_and_timing_deterministic": door_ok,
        },
        "chunking": chunking,
        "final_state_hash": run_a["final_state_hash"],
        "final_presentation_hash": run_a["final_presentation_hash"],
        "frame_hashes": run_a["frame_hashes"],
        "patch_ticks": patch_ticks,
        "tick0_state_hash": fresh_state0,
        "tick0_presentation_hash": fresh_pres0,
        "tick0_frame_hash": fresh_frame0,
    }


def engine_equivalence() -> dict[str, Any]:
    """Verify v0.13.0 and v0.14.0 engines produce identical gameplay state hashes."""
    s13 = Room0Session(IR_V13, key_bindings={})
    s14 = Room0Session(IR_V14, key_bindings={})
    per_scenario = {}
    all_equal = True
    for sp in sorted((PKG / "scenarios").glob("s*.json")):
        ticks, acts = actions_for_scenario(sp)
        s13.restart(); s14.restart()
        mismatch_ticks = []
        ephemeral_diff_ticks = []
        def authoritative(s):
            return {k: v for k, v in s.engine.vars.items()
                    if not s.engine.var_defs[k].get("ephemeral")}
        for t in range(1, ticks + 1):
            s13.step(acts.get(t, set()))
            s14.step(acts.get(t, set()))
            if s13.state_hash() != s14.state_hash() or authoritative(s13) != authoritative(s14):
                mismatch_ticks.append(t)
                all_equal = False
            if s13.engine.vars != s14.engine.vars:
                eph = {k: [s13.engine.vars[k], s14.engine.vars[k]] for k in s13.engine.vars
                       if s13.engine.vars[k] != s14.engine.vars[k]
                       and s13.engine.var_defs[k].get("ephemeral")}
                ephemeral_diff_ticks.append({"tick": t, "ephemeral_vars": eph})
        per_scenario[sp.stem] = {
            "ticks": ticks,
            "state_hash_mismatches": len(mismatch_ticks),
            "authoritative_vars_equal_every_tick": not mismatch_ticks,
            "final_vars_equal": s13.engine.vars == s14.engine.vars,
            "final_state_hash_equal": s13.state_hash() == s14.state_hash(),
            "expected_presentation_queue_ephemeral_differences": ephemeral_diff_ticks,
        }
    return {
        "schema": "rom-inspector-phase16-19-engine-equivalence/1",
        "base_ir": str(IR_V13.relative_to(REPO_ROOT)).replace("\\", "/"),
        "base_ir_sha256": sha_file(IR_V13),
        "base_sha_expected": V013_SHA,
        "new_ir": str(IR_V14.relative_to(REPO_ROOT)).replace("\\", "/"),
        "new_ir_sha256": sha_file(IR_V14),
        "all_vars_hashes_identical_every_tick": all_equal,
        "scenarios": per_scenario,
    }


def legacy_renderer_equivalence() -> dict[str, Any]:
    """Confirm the v0.13 rendering path is unchanged vs the Phase 15 prototype renders."""
    s13 = Room0Session(IR_V13, key_bindings={})
    # compare tick0 render against Phase 15 saved prototype PNG (RGB bytes)
    png = REPO_ROOT / "output/semantic-model-v2/phase-15/evidence/prototype_renders/s0_initial/tick_0000.png"
    frame = s13.render()
    im = Image.open(png).convert("RGB")
    png_rgb = im.tobytes()
    return {
        "schema": "rom-inspector-phase16-19-legacy-renderer/1",
        "v013_render_matches_phase15_prototype_tick0_png": png_rgb == frame.rgb,
        "compared_png": str(png.relative_to(REPO_ROOT)).replace("\\", "/"),
        "frame_size": [frame.width, frame.height],
        "v013_ir_sha256": sha_file(IR_V13),
    }


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    det = determinism()
    (EV / "determinism_report.json").write_text(json.dumps(det, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    eq = engine_equivalence()
    (EV / "v013_v014_engine_equivalence.json").write_text(json.dumps(eq, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    leg = legacy_renderer_equivalence()
    (EV / "legacy_renderer_equivalence.json").write_text(json.dumps(leg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "determinism_all_pass": all(det["checks"].values()),
        "determinism_checks": det["checks"],
        "engine_equivalence": eq["all_vars_hashes_identical_every_tick"],
        "scenarios": eq["scenarios"],
        "legacy_renderer": leg["v013_render_matches_phase15_prototype_tick0_png"],
    }, indent=2))
    return 0 if all(det["checks"].values()) and eq["all_vars_hashes_identical_every_tick"] and leg["v013_render_matches_phase15_prototype_tick0_png"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
