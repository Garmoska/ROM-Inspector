"""Phase 40-43 reproducible performance protocol (v0.18 / v0.19 / v0.20).

Single protocol executed identically for every Game IR version on the same
machine/Python interpreter:
  * warm-up, S samples, median + min/max (dispersion) reported;
  * engine-only ticks (room 0), room loads (0, 0x11, 0x13, 0x2F);
  * mini-game initialization + 120-tick execution per bank (9/10/11/13/14);
  * rendering 10 frames, end-to-end step+render 10 frames;
  * state hashing (500 calls);
  * differential replay overhead (300-tick scenario replay with per-tick state
    hash + RAM row extraction vs plain replay).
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
import phase40_43_common as C  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402

PKG = C.PKG
EV = PKG / "evidence"
IR18 = C.PREV32_IR
IR19 = C.BASE_IR
IR20 = PKG / "game_ir.json"
SAMPLES = 5
ENTRIES = {9: 0x7B, 10: 0x7F, 11: 0x7C, 13: 0x7D, 14: 0x7E}


def median_disp(fn: Callable[[], float], samples: int = SAMPLES) -> dict[str, Any]:
    vals = [fn() for _ in range(samples)]
    vals_sorted = sorted(vals)
    return {
        "median": round(statistics.median(vals), 6),
        "min": round(vals_sorted[0], 6),
        "max": round(vals_sorted[-1], 6),
        "samples": [round(v, 6) for v in vals],
    }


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


def bench_version(path: Path, label: str) -> dict[str, Any]:
    s = Room0Session(str(path))
    e = s.engine
    ver = str(e.ir.get("ir_version", ""))
    supports_mg = ver.startswith(("0.19.", "0.20."))
    # warm-up
    for _ in range(50):
        e.step(set())

    def tick_300():
        t0 = time.perf_counter()
        for _ in range(300):
            e.step(set())
        return time.perf_counter() - t0

    res: dict[str, Any] = {
        "label": label, "ir_version": ver, "sha256": C.sha256_file(path),
        "tick_300_seconds": median_disp(tick_300),
    }
    # room loads
    loads = {}
    for rid in (0, 0x11, 0x13, 0x2F):
        def load_one(rid=rid):
            t0 = time.perf_counter()
            s2 = Room0Session(str(path))
            controlled_entry(s2, rid)
            return time.perf_counter() - t0
        loads[f"0x{rid:02X}"] = median_disp(load_one, samples=3)
    res["room_load_seconds"] = loads
    # rendering / end-to-end / presentation state
    s2 = Room0Session(str(path))
    def render_10():
        t0 = time.perf_counter()
        for _ in range(10):
            s2.render()
        return time.perf_counter() - t0
    res["render_10_frames_seconds"] = median_disp(render_10, samples=3)
    s3 = Room0Session(str(path))
    def e2e_10():
        t0 = time.perf_counter()
        for _ in range(10):
            s3.engine.step(set())
            s3.render()
        return time.perf_counter() - t0
    res["end_to_end_10_frames_seconds"] = median_disp(e2e_10, samples=3)
    s4 = Room0Session(str(path))
    def pres_10():
        t0 = time.perf_counter()
        for _ in range(10):
            s4.presentation_state()
        return time.perf_counter() - t0
    res["presentation_state_10_seconds"] = median_disp(pres_10, samples=3)
    # state hashing
    s5 = Room0Session(str(path))
    for _ in range(50):
        s5.engine.step(set())
    def hash_500():
        t0 = time.perf_counter()
        for _ in range(500):
            s5.engine.state_hash()
        return time.perf_counter() - t0
    res["state_hash_500_seconds"] = median_disp(hash_500, samples=5)
    # minigame init per bank
    mg: dict[str, Any] = {}
    if supports_mg:
        for bank, entry in ENTRIES.items():
            def init_one(bank=bank, entry=entry):
                sx = Room0Session(str(path))
                t0 = time.perf_counter()
                ok = sx.engine._invoke_special_entry(entry)
                dt = time.perf_counter() - t0
                if not ok:
                    raise RuntimeError(f"special entry 0x{entry:02X} not started")
                return dt
            def tick_mg(bank=bank, entry=entry):
                sx = Room0Session(str(path))
                sx.engine._invoke_special_entry(entry)
                t0 = time.perf_counter()
                for _ in range(120):
                    sx.engine.step(set())
                return time.perf_counter() - t0
            mg[str(bank)] = {
                "entry": f"0x{entry:02X}",
                "init_seconds": median_disp(init_one, samples=3),
                "tick_120_seconds": median_disp(tick_mg, samples=3),
            }
    res["minigame"] = mg
    # differential replay overhead: replay 300 ticks with and without per-tick hash
    def plain_replay():
        sx = Room0Session(str(path))
        t0 = time.perf_counter()
        for t in range(300):
            sx.engine.step({"right"} if 20 <= t < 50 else set())
        return time.perf_counter() - t0
    def hash_replay():
        sx = Room0Session(str(path))
        t0 = time.perf_counter()
        for t in range(300):
            sx.engine.step({"right"} if 20 <= t < 50 else set())
            sx.engine.state_hash()
        return time.perf_counter() - t0
    plain = median_disp(plain_replay, samples=3)
    hashed = median_disp(hash_replay, samples=3)
    res["differential_replay"] = {
        "plain_replay_300_ticks": plain,
        "replay_with_per_tick_state_hash_300_ticks": hashed,
        "overhead_ratio_median": round(hashed["median"] / plain["median"], 4) if plain["median"] else None,
    }
    return res


def main() -> int:
    results = {
        "v0.18.0": bench_version(IR18, "v0.18.0"),
        "v0.19.0": bench_version(IR19, "v0.19.0"),
        "v0.20.0": bench_version(IR20, "v0.20.0"),
    }
    def ratio(a, b):
        return round(a / b, 4) if b else None
    b18, b19, b20 = results["v0.18.0"], results["v0.19.0"], results["v0.20.0"]
    report = {
        "schema": "rom-inspector-phase40-43-performance/1",
        "environment": {
            "python": sys.version.split()[0], "platform": sys.platform,
            "samples": SAMPLES,
            "methodology": "identical protocol across v0.18/v0.19/v0.20: 50-tick warm-up before tick benchmark; "
                           "per metric S samples with median and min/max (dispersion) reported; durations as listed "
                           "in each metric key; room loads construct Room0Session with cached loader validation then "
                           "controlled entry; minigame init = _invoke_special_entry(entry), minigame tick = 120 engine "
                           "steps after controlled entry with no input; render/end-to-end use Room0Session.render().",
        },
        "results": results,
        "ratios": {
            "v0.20_over_v0.19": {
                "tick_300_median": ratio(b20["tick_300_seconds"]["median"], b19["tick_300_seconds"]["median"]),
                "room_load_median": {k: ratio(b20["room_load_seconds"][k]["median"], b19["room_load_seconds"][k]["median"])
                                     for k in b19["room_load_seconds"]},
                "render_10_median": ratio(b20["render_10_frames_seconds"]["median"], b19["render_10_frames_seconds"]["median"]),
                "end_to_end_10_median": ratio(b20["end_to_end_10_frames_seconds"]["median"], b19["end_to_end_10_frames_seconds"]["median"]),
                "state_hash_500_median": ratio(b20["state_hash_500_seconds"]["median"], b19["state_hash_500_seconds"]["median"]),
                "minigame_tick_120_median": {k: ratio(b20["minigame"][k]["tick_120_seconds"]["median"],
                                                      b19["minigame"][k]["tick_120_seconds"]["median"])
                                             for k in b19["minigame"]} if b19.get("minigame") else {},
            },
            "v0.20_over_v0.18": {
                "tick_300_median": ratio(b20["tick_300_seconds"]["median"], b18["tick_300_seconds"]["median"]),
                "room_load_median": {k: ratio(b20["room_load_seconds"][k]["median"], b18["room_load_seconds"][k]["median"])
                                     for k in b18["room_load_seconds"]},
                "render_10_median": ratio(b20["render_10_frames_seconds"]["median"], b18["render_10_frames_seconds"]["median"]),
                "end_to_end_10_median": ratio(b20["end_to_end_10_frames_seconds"]["median"], b18["end_to_end_10_frames_seconds"]["median"]),
                "state_hash_500_median": ratio(b20["state_hash_500_seconds"]["median"], b18["state_hash_500_seconds"]["median"]),
            },
        },
        "notes": [
            "v0.20 adds literal mini-game bank13 state machine and v0.20 bank9 ordering check; main-game code path unchanged.",
            "Room0Session loads v0.20 IR (~50 KB larger due to ROM data window tables); expected small JSON load delta.",
            "Minigame presentation remains main-game renderer only; render metrics are room 0.",
        ],
    }
    C.write_json(EV / "performance_report.json", report)
    print("performance medians (s):")
    for k, v in results.items():
        print(" ", k, "tick300", v["tick_300_seconds"]["median"], "load0", v["room_load_seconds"]["0x00"]["median"],
              "render10", v["render_10_frames_seconds"]["median"], "hash500", v["state_hash_500_seconds"]["median"])
        if v.get("minigame"):
            print("    mg tick120", {b: m["tick_120_seconds"]["median"] for b, m in v["minigame"].items()})
    print("ratios", report["ratios"]["v0.20_over_v0.19"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
