"""Phase 44-47 reproducible performance protocol (v0.20.0 vs v0.21.0).

Same methodology as Phase 40-43: warm-up, S samples, median + min/max recorded.
Operations: main engine tick, room loads, per-mini-game ticks, mini-game entry,
F004 life-lost screen processing, per-bank render, end-to-end frame, state
hashing, presentation state / PPU snapshot comparison.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase44_47_common as C  # noqa: E402

sys.path.insert(0, str(C.SRC))
from game_ir.presentation import Room0Session  # noqa: E402

PKG = C.PKG
EV = PKG / "evidence"
IR20 = C.BASE_IR
IR21 = PKG / "game_ir.json"
ENTRIES = {9: 0x7B, 10: 0x7F, 11: 0x7C, 13: 0x7D, 14: 0x7E}
SAMPLES = 3


def median_disp(fn: Callable[[], float], samples: int = SAMPLES) -> dict[str, Any]:
    vals = [fn() for _ in range(samples)]
    vs = sorted(vals)
    return {"median": round(statistics.median(vals), 6),
            "min": round(vs[0], 6), "max": round(vs[-1], 6),
            "samples": [round(v, 6) for v in vals]}


def controlled_entry(session: Room0Session, rid: int) -> None:
    ir = session.ir_data
    scene = next(s for s in ir["scenes"] if int(s.get("room_id", -1)) == rid)
    e = session.engine
    e.scene = scene
    e.vars["scene.room_id"] = rid
    e.vars["scene.loading"] = 1
    e.vars["scene.room_ready"] = 0
    e.vars["scene.load_ticks_left"] = 14
    e.vars["loader.spawn_adjust_flag"] = 1
    e.vars["player.world_x"] = 128
    e.vars["player.screen_y"] = 176
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    e.vars["player.grounded"] = 1


def bench(path: Path, label: str) -> dict[str, Any]:
    s = Room0Session(str(path))
    e = s.engine
    for _ in range(20):
        e.step(set())

    def tick_300():
        t0 = time.perf_counter()
        for _ in range(300):
            e.step(set())
        return time.perf_counter() - t0
    res: dict[str, Any] = {
        "label": label, "ir_version": str(e.ir.get("ir_version", "")),
        "sha256": C.sha256_file(path),
        "tick_300_seconds": median_disp(tick_300),
    }
    loads = {}
    for rid in (0, 0x11, 0x13, 0x2F):
        def load_one(rid=rid):
            t0 = time.perf_counter()
            s2 = Room0Session(str(path))
            controlled_entry(s2, rid)
            return time.perf_counter() - t0
        loads[f"0x{rid:02X}"] = median_disp(load_one, 2)
    res["room_load_seconds"] = loads
    s2 = Room0Session(str(path))
    res["render_10_frames_seconds"] = median_disp(lambda: _timed(lambda: [s2.render() for _ in range(10)]), 2)
    s3 = Room0Session(str(path))
    res["end_to_end_10_frames_seconds"] = median_disp(
        lambda: _timed(lambda: [(s3.engine.step(set()), s3.render()) for _ in range(10)]), 2)
    s5 = Room0Session(str(path))
    for _ in range(20):
        s5.engine.step(set())
    res["state_hash_500_seconds"] = median_disp(lambda: _timed(lambda: [s5.engine.state_hash() for _ in range(500)]))
    # mini-game per-bank tick 120 + entry + render + state snapshot
    mg: dict[str, Any] = {}
    for bank, entry in ENTRIES.items():
        def init_one(entry=entry):
            sx = Room0Session(str(path))
            return _timed(lambda: sx.engine._invoke_special_entry(entry), 1)
        def tick_mg(entry=entry):
            sx = Room0Session(str(path))
            sx.engine._invoke_special_entry(entry)
            return _timed(lambda: [sx.engine.step(set()) for _ in range(120)])
        def render_mg(entry=entry):
            sx = Room0Session(str(path))
            sx.engine._invoke_special_entry(entry)
            for _ in range(5):
                sx.engine.step(set())
            try:
                return _timed(lambda: [sx.render() for _ in range(10)])
            except Exception:
                return -1.0  # v0.20 renderer has no mini-game scene path
        def snapshot_mg(entry=entry):
            sx = Room0Session(str(path))
            sx.engine._invoke_special_entry(entry)
            for _ in range(5):
                sx.engine.step(set())
            mp = getattr(sx.renderer, "minigame_presentation", None)
            if mp is None:
                return _timed(lambda: None, 1)
            return _timed(lambda: [mp.presentation_state(sx.engine.vars, sx.engine.events) for _ in range(20)])
        mg[str(bank)] = {
            "entry": f"0x{entry:02X}",
            "init_seconds": median_disp(init_one, 2),
            "tick_120_seconds": median_disp(tick_mg, 2),
            "render_10_seconds": (lambda d: d if d["median"] >= 0 else {"median": None, "note": "not supported by this IR renderer"})(median_disp(render_mg, 2)),
            "presentation_state_20_seconds": median_disp(snapshot_mg, 2),
        }
    # F004 life-lost screen processing (bank13 crash path through F004)
    def f004_run():
        sx = Room0Session(str(path))
        se = sx.engine
        ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(sx.ir_data)
        scen = C.load_json(C.BASE_DIR / "scenarios/controlled_bank13_crash.json")
        inj = {int(k): v for k, v in scen.get("injections", {}).items()}
        t0 = time.perf_counter()
        for t in range(1, 600):
            if t in inj:
                __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections(se, ram, inj[t])
            sx.step(set())
        return time.perf_counter() - t0
    res["minigame"] = mg
    res["f004_bank13_crash_600_ticks_seconds"] = median_disp(f004_run, 2)
    return res


def _timed(fn: Callable, repeat: int = 1) -> float:
    t0 = time.perf_counter()
    for _ in range(repeat):
        fn()
    return time.perf_counter() - t0


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {
        "schema": "rom-inspector-phase44-47-performance/1",
        "environment": {"python": sys.version.split()[0], "samples": SAMPLES,
                        "warmup_ticks": 20, "protocol": "median/min/max; identical operations per IR"},
        "results": {},
    }
    for label, p in (("v0.20.0", IR20), ("v0.21.0", IR21)):
        print("benchmarking", label)
        out["results"][label] = bench(p, label)
    r20 = out["results"]["v0.20.0"]
    r21 = out["results"]["v0.21.0"]
    ratios: dict[str, Any] = {
        "tick_300_median": round(r21["tick_300_seconds"]["median"] / r20["tick_300_seconds"]["median"], 4),
        "render_10_median": round(r21["render_10_frames_seconds"]["median"] / r20["render_10_frames_seconds"]["median"], 4),
        "end_to_end_10_median": round(r21["end_to_end_10_frames_seconds"]["median"] / r20["end_to_end_10_frames_seconds"]["median"], 4),
        "state_hash_500_median": round(r21["state_hash_500_seconds"]["median"] / r20["state_hash_500_seconds"]["median"], 4),
        "room_load_median": {
            k: round(r21["room_load_seconds"][k]["median"] / r20["room_load_seconds"][k]["median"], 4)
            for k in r20["room_load_seconds"]
        },
        "minigame_tick_120_median": {
            b: round(r21["minigame"][b]["tick_120_seconds"]["median"] / r20["minigame"][b]["tick_120_seconds"]["median"], 4)
            for b in r20["minigame"]
        },
        "minigame_render_10_median": {
            b: (round(r21["minigame"][b]["render_10_seconds"]["median"] / r20["minigame"][b]["render_10_seconds"]["median"], 4)
                if r20["minigame"][b]["render_10_seconds"].get("median") else "v0.20 renderer unsupported")
            for b in r20["minigame"]
        },
    }
    out["ratios"] = {"v0.21_over_v0.20": ratios}
    C.write_json(EV / "performance_report.json", out)
    print("ratios", ratios)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
