"""Phase 36-39 reproducible performance benchmark, profiling and evidence.

Measures v0.17.0, v0.18.0 and v0.19.0 on the same machine:
  * engine tick cost (room 0, 1000 ticks, 50 warm-up);
  * room load / controlled entry (rooms 0, 0x11, 0x13, 0x2F);
  * dynamic T02 scenario (controlled entry room 0x1D, 200 ticks);
  * dynamic bank-0 scenario (controlled entry room 0x18, 200 ticks);
  * mini-game scenario (bank 13 start + 200 ticks, tick and render);
  * presentation replay / OAM composition (presentation_state), rendering
    (20 frames), end-to-end frame (step + render), event counts.
Also profiles v0.18 hot paths for the report.
"""
from __future__ import annotations
import cProfile
import hashlib
import io
import json
import pstats
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase36_39_common as C  # noqa: E402
import phase36_39_validate as V  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402

PKG = C.PKG
EV = PKG / "evidence"
IR17 = C.PREV17_DIR / "game_ir.json"
IR18 = C.BASE_IR
IR19 = PKG / "game_ir.json"


def controlled_entry(session: Room0Session, rid: int) -> None:
    ir = session.ir_data
    scene = next(s for s in ir["scenes"] if int(s.get("room_id", -1)) == rid)
    e = session.engine
    e.scene = scene
    e.vars["scene.room_id"] = rid
    e.vars["scene.loading"] = 1
    e.vars["scene.room_ready"] = 0
    e.vars["scene.load_ticks_left"] = 14
    e.vars["loader.short_load"] = 0
    e.vars["loader.exit_load"] = 0
    e.vars["loader.exit_resume"] = 0
    e.vars["loader.spawn_adjust_flag"] = 1
    e.vars["player.world_x"] = 128
    e.vars["player.screen_y"] = 176
    e.vars["player.lock"] = 0
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["queue.f2"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1


def bench_one(path: Path, label: str, *, warm: int = 50, iters: int = 1000) -> dict:
    # Tick benchmark room 0
    s = Room0Session(str(path))
    e = s.engine
    for _ in range(warm):
        e.step(set())
    t0 = time.perf_counter()
    for _ in range(iters):
        e.step(set())
    tick_s = time.perf_counter() - t0
    # Room loads (validation cache warm after first load)
    loads = {}
    for rid, count in ((0, 8), (0x11, 4), (0x13, 4), (0x2F, 4)):
        t1 = time.perf_counter()
        for _ in range(count):
            s2 = Room0Session(str(path))
            controlled_entry(s2, rid)
        loads[f"0x{rid:02X}"] = round((time.perf_counter() - t1) / count, 5)
    # Dynamic T02 scenario: controlled entry room 0x1D, 200 ticks
    s3 = Room0Session(str(path)); controlled_entry(s3, 0x1D)
    t1 = time.perf_counter()
    ev0 = len(s3.engine.events)
    for t in range(200):
        s3.engine.step({"right"} if 20 <= t < 50 else set())
    t02_s = time.perf_counter() - t1
    t02_events = len(s3.engine.events) - ev0
    # Dynamic bank-0 scenario: room 0x18, 200 ticks
    s4 = Room0Session(str(path)); controlled_entry(s4, 0x18)
    t1 = time.perf_counter()
    ev0 = len(s4.engine.events)
    for t in range(200):
        s4.engine.step({"right"} if 20 <= t < 50 else set())
    bank0_s = time.perf_counter() - t1
    bank0_events = len(s4.engine.events) - ev0
    # Mini-game scenario (bank 13) when IR supports v0.19 mini-games
    mg = None
    if str(s.engine.ir.get("ir_version", "")).startswith("0.19."):
        s5 = Room0Session(str(path))
        started = s5.engine._invoke_special_entry(0x7D)
        t1 = time.perf_counter()
        ev0 = len(s5.engine.events)
        t_mg_snap = None
        for t in range(200):
            s5.engine.step(set())
        mg_tick_s = time.perf_counter() - t1
        mg_events = len(s5.engine.events) - ev0
        render_ok = True
        render_note = None
        try:
            t1 = time.perf_counter()
            for _ in range(10):
                s5.render()
            mg_render_s = (time.perf_counter() - t1) / 10
        except Exception as ex:
            render_ok = False
            mg_render_s = None
            render_note = f"minigame presentation not implemented (classified residual): {type(ex).__name__}: {ex}"
        mg = {"started": bool(started), "tick_200_seconds": round(mg_tick_s, 5),
              "events": mg_events, "render_supported": render_ok,
              "render_frame_seconds": round(mg_render_s, 5) if mg_render_s is not None else None,
              "render_note": render_note}
    # Presentation replay / OAM composition and rendering (20 frames room 0)
    s6 = Room0Session(str(path))
    t1 = time.perf_counter()
    for t in range(20):
        s6.engine.step(set())
    step20 = time.perf_counter() - t1
    t1 = time.perf_counter()
    pres_times = []
    for t in range(20):
        t0p = time.perf_counter()
        s6.presentation_state()
        pres_times.append(time.perf_counter() - t0p)
    pres20 = sum(pres_times)
    t1 = time.perf_counter()
    for t in range(20):
        s6.render()
    render20 = time.perf_counter() - t1
    t1 = time.perf_counter()
    for t in range(20):
        s6.engine.step(set())
        s6.render()
    e2e20 = time.perf_counter() - t1
    return {
        "label": label,
        "path": str(path.resolve().relative_to(C.REPO_ROOT)).replace("\\", "/"),
        "sha256": C.sha256_file(path),
        "tick_1000_seconds": round(tick_s, 4),
        "ms_per_tick": round(tick_s * 1000.0 / iters, 4),
        "room_load_seconds": loads,
        "dynamic_t02_200_ticks_seconds": round(t02_s, 4),
        "dynamic_t02_events": t02_events,
        "dynamic_bank0_200_ticks_seconds": round(bank0_s, 4),
        "dynamic_bank0_events": bank0_events,
        "minigame_bank13": mg,
        "render_20_frames_seconds": round(render20, 4),
        "presentation_state_20_seconds": round(pres20, 4),
        "step_20_seconds": round(step20, 4),
        "end_to_end_20_frames_seconds": round(e2e20, 4),
        "room_load_first_load_validation_cached": True,
    }


def profile_v18() -> dict:
    s = Room0Session(str(IR18))
    pr = cProfile.Profile()
    pr.enable()
    for _ in range(1000):
        s.engine.step(set())
    pr.disable()
    stats = io.StringIO()
    pstats.Stats(pr, stream=stats).sort_stats("cumulative").print_stats(18)
    lines = stats.getvalue().splitlines()
    top = [ln for ln in lines if "engine.py" in ln or "audio_driver" in ln or "json" in ln][:12]
    return {"profile": "cProfile 1000 ticks Room0 engine.step (v0.18.0)", "top_functions": top}


def main() -> int:
    results = {
        "v0.17.0": bench_one(IR17, "v0.17.0"),
        "v0.18.0": bench_one(IR18, "v0.18.0"),
        "v0.19.0": bench_one(IR19, "v0.19.0"),
    }
    b17, b18, b19 = results["v0.17.0"], results["v0.18.0"], results["v0.19.0"]

    def ratio(a, b):
        return round(a / b, 3) if b else None

    report = {
        "schema": "rom-inspector-phase36-39-performance/1",
        "environment": {
            "python": sys.version.split()[0],
            "platform": sys.platform,
            "methodology": "wall-clock perf_counter; warm-up 50 ticks for 1000-tick run; room loads include "
                           "Room0Session construction with loader validation cached per path/stat; 20-frame "
                           "render loop; presentation_state measures presentation replay/OAM state snapshot; "
                           "end_to_end = engine.step + render per frame.",
            "iterations": {"tick": 1000, "render_frames": 20, "room_loads": {"0x00": 8, "0x11": 4, "0x13": 4, "0x2F": 4}},
        },
        "results": results,
        "ratios_v19_over_v18": {
            "tick_ms": ratio(b19["ms_per_tick"], b18["ms_per_tick"]),
            "room_load": {k: ratio(b19["room_load_seconds"][k], b18["room_load_seconds"][k])
                          for k in b18["room_load_seconds"]},
            "render_20_frames": ratio(b19["render_20_frames_seconds"], b18["render_20_frames_seconds"]),
            "end_to_end_20_frames": ratio(b19["end_to_end_20_frames_seconds"], b18["end_to_end_20_frames_seconds"]),
        },
        "ratios_v19_over_v17": {
            "tick_ms": ratio(b19["ms_per_tick"], b17["ms_per_tick"]),
            "room_load": {k: ratio(b19["room_load_seconds"][k], b17["room_load_seconds"][k])
                          for k in b17["room_load_seconds"]},
            "render_20_frames": ratio(b19["render_20_frames_seconds"], b17["render_20_frames_seconds"]),
        },
        "historical_reported_v0_17_v0_18": {
            "tick_ms_v0_17": 0.3746, "tick_ms_v0_18": 0.4376, "tick_ratio_v18_v17": 1.168,
            "render_ratio_v18_v17": 1.375, "room_load_ratio_v18_v17": {"0": 1.285, "11": 1.275},
        },
        "optimizations": [
            {"id": "OPT-36-01", "change": "loader: validation cache keyed by resolved path + mtime_ns + size (pure function of file bytes; self-invalidating on edit)",
             "scope": "Room0Session / load_game_ir", "correctness": "same validation result; tests cover schema/semantic validation and loader cache; historical tests unchanged"},
            {"id": "OPT-36-02", "change": "engine: state_hash builds canonical JSON string directly instead of json.dumps; byte-identical output",
             "scope": "every tick", "correctness": "test_state_hash_matches_json_dumps_reference and all pinned historical hashes"},
            {"id": "OPT-36-03", "change": "engine: precomputed variable masks + direct dict access in get/set with unchanged undefined-variable error path; precomputed input action tables in sample_input",
             "scope": "instruction dispatch per tick", "correctness": "full regression suite; v0.19 core-equals-v0.18 test"},
            {"id": "OPT-36-04", "change": "engine: _audio_load_state/_audio_store_state direct vars dict access with precomputed masks",
             "scope": "audio driver tick", "correctness": "historical audio state hashes pinned in tests pass"},
        ],
        "profile_v018": profile_v18(),
        "regression_attribution": (
            "v0.18 vs v0.17 regression was dominated by per-load jsonschema validation in load_game_ir "
            "(profile: ~60s/20 loads under cProfile) and per-tick state_hash json.dumps; v0.18 additionally "
            "executes reconstructed T02/bank-0 logic. Optimizations remove repeated file validation and "
            "hash/accessor overhead without changing semantics."
        ),
    }
    C.write_json(EV / "performance_report.json", report)
    print(json.dumps({"ratios_v19_over_v18": report["ratios_v19_over_v18"],
                      "ratios_v19_over_v17": report["ratios_v19_over_v17"],
                      "tick": {k: v["tick_1000_seconds"] for k, v in results.items()},
                      "loads": {k: v["room_load_seconds"] for k, v in results.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
