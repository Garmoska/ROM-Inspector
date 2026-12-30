"""Phase 32-35 determinism, restart, re-entry and RNG tests."""
from __future__ import annotations
import hashlib, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import phase32_35_validate as V

PKG = V.PKG
IR = PKG / "game_ir.json"
EV = PKG / "evidence"


def sha_json(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def run_natural(ticks: int = 7420):
    scen = json.loads((PKG / "scenarios/natural_route_n1_0_to_0x2F.json").read_text(encoding="utf-8"))
    acts = [set() for _ in range(ticks + 1)]
    for w in scen["windows"]:
        for t in range(int(w["start_tick"]), min(int(w["end_tick"]), ticks) + 1):
            acts[t].update(w["actions"])
    s = V.Room0Session(str(IR)); e = s.engine
    hashes = []
    for t in range(1, ticks + 1):
        e.step(acts[t])
        if t % 500 == 0 or t == ticks:
            sn = s.presentation.state_snapshot(e.vars, e.events, e.tick)
            hashes.append([t, e.state_hash(), sha_json({k: v for k, v in sn.items()
                                                         if k not in ("ir_version", "source_vars_sha256")})])
    return hashes, s


def run_scenario(file: str, ticks: int):
    scen = json.loads((PKG / "scenarios" / file).read_text(encoding="utf-8"))
    ir = json.loads(IR.read_text(encoding="utf-8"))
    ram = V.build_ram_map(ir)
    inj = {int(k): v for k, v in scen["injections"].items()}
    s = V.Room0Session(str(IR)); e = s.engine
    hashes = []
    for t in range(1, ticks + 1):
        if t in inj:
            V.apply_injections(e, ram, inj[t])
        e.step(set())
        if t % 50 == 0 or t == ticks or t in (20, 38, 56, 553, 554):
            hashes.append([t, e.state_hash()])
    return hashes, s


def main() -> int:
    t0 = time.time()
    h1, s1 = run_natural()
    h2, s2 = run_natural()
    natural_equal = h1 == h2 and s1.state_hash() == s2.state_hash() and s1.presentation_state_hash() == s2.presentation_state_hash()
    a1, sa1 = run_scenario("controlled_room0x0B_h7_drag.json", 640)
    a2, sa2 = run_scenario("controlled_room0x0B_h7_drag.json", 640)
    h7_equal = a1 == a2 and sa1.state_hash() == sa2.state_hash() and sa1.presentation_state_hash() == sa2.presentation_state_hash()
    b1, sb1 = run_scenario("controlled_chain_room0x13.json", 420)
    b2, sb2 = run_scenario("controlled_chain_room0x13.json", 420)
    chain_equal = b1 == b2 and sb1.state_hash() == sb2.state_hash() and sb1.presentation_state_hash() == sb2.presentation_state_hash()
    # Restart behaviour: after a run, restart must equal fresh session hashes.
    fresh = V.Room0Session(str(IR)); fresh.restart()
    s1.restart()
    restart_equal = (s1.engine.vars == fresh.engine.vars and s1.engine.tick == fresh.engine.tick == 0
                     and s1.state_hash() == fresh.state_hash()
                     and s1.presentation_state_hash() == fresh.presentation_state_hash())
    # Room re-entry: controlled entry room 0x0B twice from fresh sessions yields identical initial state.
    def ctrl_entry(rid):
        s = V.Room0Session(str(IR)); V.V17.controlled_entry(s, rid)
        return s.state_hash(), s.presentation_state_hash()
    reentry_equal = ctrl_entry(0x0B) == ctrl_entry(0x0B) and ctrl_entry(0x13) == ctrl_entry(0x13)
    # RNG/handler determinism: handler 1 and handler 4 trajectories repeat exactly.
    def rng_run(rid, kind, ticks, setup):
        s = V.Room0Session(str(IR)); V.V17.controlled_entry(s, rid)
        e = s.engine
        hs = []
        for t in range(1, ticks + 1):
            setup(e)
            e.step(set())
            hs.append(e.state_hash())
        return hs
    def set_left(e, left):
        fine = left % 8; x8 = left // 8; ring = x8 % 4; mapc = (x8 // 4) + 8
        e.vars["scroll.pending"] = 0; e.vars["scroll.map_col"] = mapc & 0xFF
        e.vars["scroll.ring_col"] = ring; e.vars["scroll.fine"] = fine
        e.vars["scroll.left_x"] = left & 0xFF; e.vars["scroll.left_x_hi"] = (left >> 8) & 0xFF
    h1_det = rng_run(0x1D, "h1", 220, lambda e: set_left(e, 425)) == rng_run(0x1D, "h1", 220, lambda e: set_left(e, 425))
    h4_det = rng_run(0x25, "h4", 80, lambda e: None) == rng_run(0x25, "h4", 80, lambda e: None)
    # Special entry result paths deterministic.
    def spec_run():
        s = V.Room0Session(str(IR)); e = s.engine
        out = []
        for entry, res in ((0x7C, 0), (0x7C, 1), (0x7D, 0), (0x7D, 1), (0x7D, 2), (0x7D, 3),
                           (0x7E, 2), (0x7E, 3), (0x7F, 0), (0x7F, 1)):
            e.vars["scene.room_id"] = 0
            e.vars["scene.loading"] = 0
            e._invoke_special_entry(entry, result=res)
            out.append([entry, res, int(e.vars["scene.room_id"]), int(e.vars["player.world_x"]),
                        int(e.vars["player.screen_y"])])
        return out
    spec_equal = spec_run() == spec_run()
    checks = {"natural_route_repeat": natural_equal, "controlled_h7_repeat": h7_equal,
              "controlled_room13_repeat": chain_equal, "restart": restart_equal,
              "room_reentry": reentry_equal, "rng_handler1_repeat": h1_det,
              "rng_handler4_repeat": h4_det, "special_entries_repeat": spec_equal}
    report = {
        "schema": "rom-inspector-phase32-35-determinism/1",
        "checks": checks, "pass": all(checks.values()),
        "details": {"natural_checkpoints": h1, "h7_checkpoints": a1, "room13_checkpoints": b1,
                    "restart_initial_state_hash": fresh.state_hash(),
                    "restart_initial_presentation_hash": fresh.presentation_state_hash()},
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    (EV / "determinism_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("determinism:", report["pass"], checks, "elapsed", report["elapsed_seconds"])
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
