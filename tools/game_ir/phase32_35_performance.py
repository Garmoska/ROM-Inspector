"""Phase 32-35 performance comparison vs Game IR v0.17.0 baseline."""
from __future__ import annotations
import json, sys, time, tracemalloc
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import phase32_35_validate as V

PKG = V.PKG; EV = PKG / "evidence"
IR17 = V.C.REPO_ROOT / "output/semantic-model-v2/phase-28-31/game_ir.json"
IR18 = PKG / "game_ir.json"


def bench_ir(path: Path, label: str) -> dict:
    s = V.Room0Session(str(path)); e = s.engine
    for _ in range(50):
        e.step(set())
    t0 = time.perf_counter()
    for _ in range(1000):
        e.step(set())
    tick_s = time.perf_counter() - t0
    # Room loading benchmark: room 0 (10 loads) and room 0x0B (5 loads, handler-7 room).
    load_times = {}
    for rid, count in ((0, 10), (0x0B, 5)):
        t1 = time.perf_counter()
        for _ in range(count):
            s2 = V.Room0Session(str(path)); V.V17.controlled_entry(s2, rid)
        load_times[str(rid)] = round((time.perf_counter() - t1) / count, 5)
    # All-rooms best-effort controlled load + 60 idle ticks (v0.17 may fail on v0.18-only special exits; counted).
    t1 = time.perf_counter(); ok = 0; errors = 0
    for rid in range(50):
        try:
            s2 = V.Room0Session(str(path)); V.V17.controlled_entry(s2, rid)
            for t in range(1, 61):
                s2.engine.step(set())
            ok += 1
        except Exception:
            errors += 1
    rooms_s = time.perf_counter() - t1
    # Rendering: 20 Room 0 frames.
    s3 = V.Room0Session(str(path))
    t2 = time.perf_counter()
    for t in range(1, 21):
        s3.engine.step(set())
        s3.render()
    render_s = time.perf_counter() - t2
    tracemalloc.start()
    s4 = V.Room0Session(str(path)); e4 = s4.engine
    for _ in range(300):
        e4.step(set())
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"label": label, "path": str(path.relative_to(V.C.REPO_ROOT)).replace("\\", "/"),
            "tick_1000_seconds": round(tick_s, 4), "ms_per_tick": round(tick_s, 4),
            "room_load_seconds": load_times,
            "all_rooms_load_plus_60_idle_ticks_seconds": round(rooms_s, 4),
            "all_rooms_completed": ok, "all_rooms_errors": errors,
            "render_20_frames_seconds": round(render_s, 4),
            "python_tracemalloc_peak_bytes_300_ticks": int(peak),
            "python_tracemalloc_current_bytes": int(cur)}


def main() -> int:
    b17 = bench_ir(IR17, "v0.17.0")
    b18 = bench_ir(IR18, "v0.18.0")
    ratios = {
        "tick_ms_ratio_v18_over_v17": round(b18["ms_per_tick"] / max(b17["ms_per_tick"], 1e-9), 3),
        "room_load_ratio_v18_over_v17": {k: round(b18["room_load_seconds"][k] / max(b17["room_load_seconds"][k], 1e-9), 3)
                                         for k in b17["room_load_seconds"]},
        "render_ratio_v18_over_v17": round(b18["render_20_frames_seconds"] / max(b17["render_20_frames_seconds"], 1e-9), 3),
    }
    report = {"schema": "rom-inspector-phase32-35-performance/1",
              "baseline_v0_17": b17, "new_v0_18": b18, "ratios": ratios,
              "reasonable": (ratios["tick_ms_ratio_v18_over_v17"] < 2.0 and ratios["render_ratio_v18_over_v17"] < 2.0
                             and all(v < 2.0 for v in ratios["room_load_ratio_v18_over_v17"].values())),
              "note": "Python wall-clock measurements on the same machine; v0.18 executes additional handler/script logic in rooms that v0.17 left unmodeled. All-rooms best-effort benchmark counts v0.17 errors on v0.18-only special-exit dispatch; ratios use tick/room-load/render benchmarks."}
    (EV / "performance_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
