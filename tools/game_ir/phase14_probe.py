"""Development probe: run the Phase 14 IR against a D1/D2/D3 capture and report mismatches."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.loader import load_game_ir  # noqa: E402
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

IR_DIR = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice"
RT = REPO_ROOT / "output/semantic-model-v2/phase-13-static/runtime"
CAPTURES = {
    "d1": ("d1_prefix_4400_scenario.json", "d1_run1"),
    "d2": ("d2_wrench_scenario.json", "d2_run1"),
    "d3": ("d3_controller_lift_scenario.json", "d3_run1"),
}


def actions_by_tick(scenario):
    ticks = int(scenario["ticks"])
    res = [set() for _ in range(ticks + 1)]
    for w in scenario["input_script"]["windows"]:
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            if 1 <= t <= ticks:
                res[t].update(w.get("actions", []))
    return res


def run(tag: str, max_ticks: int | None = None):
    ir_dir = IR_DIR
    ir = load_game_ir(ir_dir / "game_ir.json").data
    res = ResourceManager(ir, ir_dir)
    eng = Engine(ir, res)
    scn = json.loads((RT / CAPTURES[tag][0]).read_text(encoding="utf-8"))
    acts = actions_by_tick(scn)
    ref = {}
    with open(RT / CAPTURES[tag][1] / "states.ndjson", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                ref[r["f"]] = r
    direct = {}
    word = {}
    for vd in ir["state"]["variables"]:
        if vd.get("ephemeral"):
            continue
        ram = vd.get("ram_address")
        if ram and not vd.get("ram_mapping"):
            if vd["type"] == "u16":
                word[vd["id"]] = (ram.replace("$", "").upper(), vd["ram_address_high"].replace("$", "").upper())
            else:
                direct[vd["id"]] = ram.replace("$", "").upper()
    T = int(scn["ticks"]) if max_ticks is None else min(int(scn["ticks"]), max_ticks)
    snaps = [dict(eng.vars)]
    for t in range(1, T + 1):
        eng.step(acts[t])
        snaps.append(dict(eng.vars))
    cnt = Counter()
    first = {}
    for t in range(0, T + 1):
        r = ref[899 + t]
        v = snaps[t]
        for k, ram in direct.items():
            if ram in r and v[k] != r[ram]:
                cnt[k] += 1
                if k not in first:
                    first[k] = (t, 899 + t, v[k], r[ram])
        for k, (lo, hi) in word.items():
            if lo in r and hi in r:
                rv = r[lo] | (r[hi] << 8)
                if v[k] != rv:
                    cnt[k] += 1
                    if k not in first:
                        first[k] = (t, 899 + t, v[k], rv)
    return ir, eng, snaps, ref, acts, cnt, first, T


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tag", choices=["d1", "d2", "d3"])
    ap.add_argument("--max-ticks", type=int, default=None)
    ap.add_argument("--top", type=int, default=45)
    ap.add_argument("--detail", default=None, help="comma-separated var ids")
    ap.add_argument("--frames", default=None, help="start:end capture frames for detail")
    args = ap.parse_args()
    ir, eng, snaps, ref, acts, cnt, first, T = run(args.tag, args.max_ticks)
    print(f"{args.tag}: ticks {T}; mismatched fields {len(cnt)}")
    for k, c in cnt.most_common(args.top):
        print(f"  {k:32s} count={c:5d} first(t,f,rt,ref)={first[k]}")
    if args.detail and args.frames:
        a, b = [int(x) for x in args.frames.split(":")]
        names = [x.strip() for x in args.detail.split(",")]
        for f in range(a, b + 1):
            t = f - 899
            r = ref[f]
            v = snaps[t]
            row = {}
            for n in names:
                vv = v.get(n)
                ram = next((x.get("ram_address") for x in ir["state"]["variables"] if x["id"] == n), None)
                rv = r.get(ram.replace("$", "").upper()) if ram else None
                row[n] = (vv, rv)
            print(f, {k: f"{a}/{b}" for k, (a, b) in row.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
