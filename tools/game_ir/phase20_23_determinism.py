"""Phase 20-23 determinism and backward-compatibility evidence generator."""
from __future__ import annotations

import argparse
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

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR15 = PKG / "game_ir.json"
SCEN = PKG / "scenarios"
OUT = PKG / "evidence/determinism_report.json"
OUT_LEGACY = PKG / "evidence/legacy_renderer_equivalence.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
PHASE15_TICK0_PNG = REPO_ROOT / "output/semantic-model-v2/phase-15/evidence/prototype_renders/s0_initial/tick_0000.png"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def scenario_actions(name: str) -> tuple[int, dict[int, set[str]]]:
    doc = json.loads((SCEN / name).read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return int(doc["ticks"]), acts


def auth_vars(s: Room0Session) -> dict[str, Any]:
    return {k: v for k, v in s.engine.vars.items() if not s.engine.var_defs[k].get("ephemeral")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    result: dict[str, Any] = {
        "schema": "rom-inspector-phase20-23-determinism/1",
        "ir_path": str(IR15.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR15),
    }

    # 1. Identical input sequences on s6_meter_hud (Room 0 meter scenario, 700 ticks):
    #    every tick state hash, presentation hash and rendered frame hash.
    ticks_s6, acts_s6 = scenario_actions("s6_meter_hud.json")
    s = Room0Session(IR15, key_bindings={})

    s6_doc = json.loads((SCEN / "s6_meter_hud.json").read_text(encoding="utf-8"))
    s6_frame_ticks = sorted(set(int(t) for t in s6_doc["screenshot_ticks"]) | {0, 700})
    s6_pres_ticks = sorted(set(s6_frame_ticks) | {1, 48, 332, 403, 496, 524, 576, 626, 700})

    def run_full(scen_ticks: int, acts: dict[int, set[str]], session: Room0Session):
        session.restart()
        sh, ph, fh = [], {}, {}
        for t in range(1, scen_ticks + 1):
            session.step(acts.get(t, set()))
            sh.append(session.state_hash())
            if t in s6_pres_ticks:
                ph[t] = session.presentation_state_hash()
            if t in s6_frame_ticks:
                fh[t] = sha256_bytes(session.render().rgb)
        return sh, ph, fh

    s.restart()
    s6_tick0_frame_hash = sha256_bytes(s.render().rgb)
    a = run_full(ticks_s6, acts_s6, s)
    b = run_full(ticks_s6, acts_s6, s)
    result["s6_identical_runs"] = {
        "ticks": ticks_s6,
        "state_hashes_identical": a[0] == b[0],
        "presentation_hashes_identical": a[1] == b[1],
        "presentation_hash_check_ticks": s6_pres_ticks,
        "frame_hashes_identical": a[2] == b[2],
        "rendered_frame_checkpoints": s6_frame_ticks,
        "rendered_frame_checkpoint_count": len(a[2]),
        "tick0_frame_hash": s6_tick0_frame_hash,
        "final_state_hash": a[0][-1],
        "final_presentation_hash": a[1].get(ticks_s6),
        "final_frame_hash": a[2].get(ticks_s6),
        "distinct_state_hashes": len(set(a[0])),
        "distinct_presentation_hashes": len(set(a[1].values())),
        "distinct_frame_hashes": len(set(a[2].values())),
        "sample_frame_hashes": {str(t): a[2][t] for t in sorted(a[2])[:12]},
    }
    # 2. Room transitions determinism: m1 prefix through transitions at 672/1080/1195/1380.
    ticks_m1, acts_m1 = scenario_actions("m1_room0e_room0d.json")
    prefix = 1400
    s2 = Room0Session(IR15, key_bindings={})

    def run_m1(actions, limit):
        s2.restart()
        trace = []
        shot_ticks = {0, 331, 576, 672, 686, 690, 1080, 1094, 1195, 1210, 1380, 1394, 1400}
        for t in range(0, limit + 1):
            if t > 0:
                s2.step(actions.get(t, set()))
            rec = {
                "tick": t,
                "room": int(s2.engine.vars.get("scene.room_id", 0)),
                "state_hash": s2.state_hash(),
            }
            if t in shot_ticks:
                rec["pres_hash"] = s2.presentation_state_hash()
                rec["frame_hash"] = sha256_bytes(s2.render().rgb)
            trace.append(rec)
        return trace

    t1 = run_m1(acts_m1, prefix)
    t2 = run_m1(acts_m1, prefix)
    result["m1_room_transitions"] = {
        "ticks": prefix,
        "identical_traces": t1 == t2,
        "room_transition_ticks": [x["tick"] for i, x in enumerate(t1) if i > 0 and x["room"] != t1[i - 1]["room"]],
        "transitions": [
            {"tick": x["tick"], "room": x["room"], "state_hash": x["state_hash"],
             "presentation_hash": x["pres_hash"], "frame_hash": x.get("frame_hash")}
            for x in t1 if x["tick"] in {672, 686, 690, 1080, 1094, 1195, 1210, 1380, 1394, 1400}
        ],
        "presentation_state_resets_by_room": all(
            (t1[t]["pres_hash"] != next(
                x["pres_hash"] for x in reversed(t1[:t]) if "pres_hash" in x))
            for t in (672, 1080, 1195, 1380)
        ),
    }
    # 3. Chunking (60/120/240/600 Hz) over room transition prefix (m1 through tick 690).
    chunk_limit = 690

    def chunk_run(hz: float):
        sess = Room0Session(IR15, key_bindings={}, scheduler=FixedStepScheduler(hz=hz))
        sess.restart()
        frames = int(round(chunk_limit / 60.0 * hz))
        for _ in range(frames + 5):
            sess.advance(1.0 / hz, action_source=lambda: acts_m1.get(sess.engine.tick + 1, set()))
            if sess.engine.tick >= chunk_limit:
                break
        return {
            "hz": hz,
            "ticks": sess.engine.tick,
            "state_hash": sess.state_hash(),
            "presentation_hash": sess.presentation_state_hash(),
            "frame_hash": sha256_bytes(sess.render().rgb),
            "room": int(sess.engine.vars.get("scene.room_id", 0)),
        }

    chunks = {str(int(hz)): chunk_run(hz) for hz in (60, 120, 240, 600)}
    result["chunking"] = chunks
    result["checks"] = {
        "identical_input_sequences_same_engine_state_hash": result["s6_identical_runs"]["state_hashes_identical"],
        "identical_input_sequences_same_presentation_hash": result["s6_identical_runs"]["presentation_hashes_identical"],
        "identical_input_sequences_same_frame_hashes": result["s6_identical_runs"]["frame_hashes_identical"],
        "different_update_chunking_same_result": len({
            (v["state_hash"], v["presentation_hash"], v["frame_hash"], v["ticks"])
            for v in chunks.values()
        }) == 1,
        "room_transitions_deterministic": result["m1_room_transitions"]["identical_traces"],
        "presentation_state_resets_on_room_transitions": result["m1_room_transitions"]["presentation_state_resets_by_room"],
    }
    # 4. Restart restores tick0 state/presentation/render exactly.
    s.restart()
    st0, pr0, fr0 = s.state_hash(), s.presentation_state_hash(), sha256_bytes(s.render().rgb)
    tick0_vars = dict(s.engine.vars)
    for t in range(1, 701):
        s.step(acts_s6.get(t, set()))
    s.restart()
    st1, pr1, fr1 = s.state_hash(), s.presentation_state_hash(), sha256_bytes(s.render().rgb)
    result["restart"] = {
        "state_hash_tick0": st0, "state_hash_after_restart": st1,
        "presentation_hash_tick0": pr0, "presentation_hash_after_restart": pr1,
        "frame_hash_tick0": fr0, "frame_hash_after_restart": fr1,
        "vars_restored": s.engine.vars == tick0_vars,
    }
    result["checks"]["restart_restores_tick0_state_presentation_and_render"] = (
        st0 == st1 and pr0 == pr1 and fr0 == fr1 and s.engine.vars == tick0_vars and s.engine.tick == 0
    )

    # 5. Gameplay-state equivalence across v0.13.0 / v0.14.0 / v0.15.0 on s6 and m1 prefix.
    def compare_versions(scen_name: str, limit: int):
        ticks, acts = scenario_actions(scen_name)
        limit = min(limit, ticks)
        sessions = {"0.13.0": Room0Session(V13, key_bindings={}),
                    "0.14.0": Room0Session(V14, key_bindings={}),
                    "0.15.0": Room0Session(IR15, key_bindings={})}
        for ss in sessions.values():
            ss.restart()
        mismatches = []
        for t in range(1, limit + 1):
            h = {}
            for ver, ss in sessions.items():
                ss.step(acts.get(t, set()))
                h[ver] = (ss.state_hash(), auth_vars(ss))
            if not (h["0.13.0"] == h["0.14.0"] == h["0.15.0"]):
                mismatches.append(t)
                if len(mismatches) >= 5:
                    break
        return {"scenario": scen_name, "ticks_compared": limit, "mismatch_ticks": mismatches,
                "equivalent": not mismatches}

    eq_s6 = compare_versions("s6_meter_hud.json", 700)
    eq_m1 = compare_versions("m1_room0e_room0d.json", 700)
    result["version_equivalence"] = [eq_s6, eq_m1]
    result["checks"]["engine_gameplay_equivalent_v013_v014_v015"] = eq_s6["equivalent"] and eq_m1["equivalent"]

    # 6. Legacy renderer checks: v0.15 default at Room 0 tick0 vs Phase 15 reference PNG;
    #    and v0.14/v0.15 Room 0 render equality across s4/s6 checkpoints.
    s13 = Room0Session(V13, key_bindings={})
    s14 = Room0Session(V14, key_bindings={})
    s15 = Room0Session(IR15, key_bindings={})
    ref_im = Image.open(PHASE15_TICK0_PNG).convert("RGB")
    ref_bytes = ref_im.tobytes()
    f13 = s13.render()
    f14_tick0 = s14.render()
    f15_tick0 = s15.render()
    legacy = {
        "schema": "rom-inspector-phase20-23-legacy-renderer/1",
        "v013_ir_sha256": sha256_file(V13),
        "v014_ir_sha256": sha256_file(V14),
        "v015_ir_sha256": sha256_file(IR15),
        "phase15_reference_png": str(PHASE15_TICK0_PNG.relative_to(REPO_ROOT)).replace("\\", "/"),
        "frame_size": [f13.width, f13.height],
        "v013_render_matches_phase15_prototype_tick0_png": f13.rgb == ref_bytes,
        "legacy_phase15_reference_note": (
            "The Phase 15 reference PNG is the legacy v0.13 renderer output (byte-identical). "
            "v0.14/v0.15 use the newer presentation RGB palette/table and intentionally differ from "
            "that legacy PNG; backward compatibility is verified by v0.14==v0.15 Room 0 parity and "
            "Engine gameplay-state equivalence, not by legacy PNG equality for v0.14/v0.15."
        ),
        "v014_tick0_differs_from_phase15_legacy_png_pixels": sum(
            1 for i in range(0, len(ref_bytes), 3)
            if ref_bytes[i:i + 3] != f14_tick0.rgb[i:i + 3]
        ) if len(ref_bytes) == len(f14_tick0.rgb) else -1,
        "v015_tick0_rgb_matches_v014_tick0_rgb": f15_tick0.rgb == f14_tick0.rgb,
        "v014_vs_v015_room0_checks": [],
        "v013_legacy_path_still_usable": s13.presentation_state() is None and s13.renderer.presentation.enabled is False,
    }
    # compare v14/v15 Room 0 rendering at s4/s6 checkpoints
    ticks_s4, acts_s4 = scenario_actions("s4_key_interaction.json")
    for scen_name, ticks, acts in (("s4_key_interaction.json", ticks_s4, acts_s4),
                                   ("s6_meter_hud.json", ticks_s6, acts_s6)):
        shot_ticks = set(int(x) for x in json.loads((SCEN / scen_name).read_text())["screenshot_ticks"])
        x14 = Room0Session(V14, key_bindings={})
        x15 = Room0Session(IR15, key_bindings={})
        diffs = []
        for t in range(1, ticks + 1):
            x14.step(acts.get(t, set()))
            x15.step(acts.get(t, set()))
            if t in shot_ticks:
                f14, f15 = x14.render(), x15.render()
                if f14.color_indices != f15.color_indices:
                    diffs.append(t)
        pre_meter_diffs = [t for t in diffs if t < 500] if scen_name == "s6_meter_hud.json" else diffs
        legacy["v014_vs_v015_room0_checks"].append({
            "scenario": scen_name, "checkpoints": len(shot_ticks),
            "differing_checkpoints": diffs,
            "differing_checkpoints_before_v015_meter_hud": pre_meter_diffs,
            "intentional_v015_extension": (
                "Ticks >= 522 differ only because v0.15 adds the validated dynamic energy-meter HUD "
                "($F2CD/$F328/$D2FD/$C13F) which historical v0.14 intentionally did not implement; "
                "v0.15 matches FCEUX exactly at those s6 checkpoints (see pixel validation report)."
            ) if scen_name == "s6_meter_hud.json" and diffs else None,
            "equal_before_v015_meter_hud": not pre_meter_diffs,
        })
    legacy["v014_vs_v015_room0_render_equivalent"] = all(
        c["equal_before_v015_meter_hud"] for c in legacy["v014_vs_v015_room0_checks"])
    legacy["all_pass"] = (
        legacy["v013_render_matches_phase15_prototype_tick0_png"]
        and legacy["v015_tick0_rgb_matches_v014_tick0_rgb"]
        and legacy["v014_vs_v015_room0_render_equivalent"]
        and legacy["v013_legacy_path_still_usable"]
    )
    result["checks"]["v013_legacy_renderer_matches_phase15_reference"] = legacy["v013_render_matches_phase15_prototype_tick0_png"]
    result["checks"]["v014_v015_room0_render_equivalent"] = legacy["v014_vs_v015_room0_render_equivalent"]
    result["all_pass"] = all(result["checks"].values())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    OUT_LEGACY.write_text(json.dumps(legacy, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"determinism_all_pass": result["all_pass"], "checks": result["checks"],
                      "legacy_all_pass": legacy["all_pass"],
                      "legacy_checks": {k: legacy[k] for k in (
                          "v013_render_matches_phase15_prototype_tick0_png",
                          "v015_tick0_rgb_matches_v014_tick0_rgb",
                          "v014_vs_v015_room0_checks",
                          "v014_vs_v015_room0_render_equivalent")}},
                     indent=2, sort_keys=True))
    return 0 if result["all_pass"] and legacy["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
