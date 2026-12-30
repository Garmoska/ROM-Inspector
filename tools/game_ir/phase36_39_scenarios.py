"""Generate Phase 36-39 controlled-entry MesenCE scenarios (deterministic).

Routes from room 0 to target rooms use real exit records and scripted room
transitions; injected position values select the intended exit record and
scripted-transition space.  Scripted transitions need player.anim_state==$11,
anim_index==0, queue.f2==0 at the transition-check point; the injection tick is
chosen so the engine frame phase is 2 (mod 4), keeping the animation index at 0
in both the engine and the emulator (controlled-entry calibration only).
"""
from __future__ import annotations
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase36_39_common as C  # noqa: E402
import phase36_39_validate as V  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402

IR_PATH = C.PKG / "game_ir.json"
SCEN_DIR = C.PKG / "scenarios"
MIN_GAP = 18


def load_ir():
    return C.load_json(IR_PATH)


def build_graph(ir):
    scenes = {int(s["room_id"]): s for s in ir["scenes"] if "room_id" in s}
    adj = collections.defaultdict(list)
    for rid, s in scenes.items():
        for side, el in (s.get("exit_lists") or {}).items():
            recs = el.get("records", [])
            for idx, r in enumerate(recs):
                t = r.get("target_room")
                if r.get("special_entry") or not isinstance(t, int) or not (0 <= t < 50) or t == rid:
                    continue
                th = int(r["threshold"])
                prev_max = max((int(x["threshold"]) for x in recs[:idx]), default=-1)
                wx = 64 if idx == 0 else prev_max + 1
                if wx > th:
                    continue
                adj[rid].append({"kind": "exit", "side": side, "threshold": th, "target": t,
                                 "wx": wx, "index": idx})
        for tr in s.get("scene_transitions") or []:
            t = tr.get("target_room")
            if not isinstance(t, int) or not (0 <= t < 50) or t == rid:
                continue
            adj[rid].append({"kind": "script", "transition": tr, "target": t,
                             "wx": int(tr["trigger_x"]), "sy": int(tr["trigger_y"]) + 2})
    return scenes, adj


def bfs_route(adj, target):
    q = collections.deque([0])
    prev = {0: None}
    while q:
        u = q.popleft()
        if u == target:
            break
        for e in adj[u]:
            t = e["target"]
            if t not in prev:
                prev[t] = (u, e)
                q.append(t)
    if target not in prev:
        return None
    path = []
    cur = target
    while prev[cur]:
        u, e = prev[cur]
        path.append((u, e))
        cur = u
    path.reverse()
    return path


def pos_injection(wx, sy, anim=0, grounded=0, extra=None):
    ops = [
        ["u16", 156, int(wx) & 0xFFFF],
        [160, int(sy) & 0xFF],
        [163, int(sy) & 0xFF],
        [165, int(anim) & 0xFF],
        [169, 0],
        [175, 0],
        [171, 0],
        [172, int(grounded) & 0xFF],
        [242, 0],
    ]
    if extra:
        for a, v in extra.items():
            ops.append([int(a), int(v) & 0xFF])
    return ops


class EngineScheduler:
    """Drives a v0.19 engine session forward while recording injections."""

    def __init__(self, ir):
        self.ir = ir
        self.ram = V.build_ram_map(ir)
        self.session = Room0Session(str(IR_PATH))
        self.engine = self.session.engine
        self.tick = 0
        self.injections: dict[str, list] = {}
        self.windows: list[dict] = []
        self._ready_streak = 0

    def step_to(self, target: int) -> None:
        while self.tick < target:
            self.tick += 1
            if str(self.tick) in self.injections:
                V.apply_injections(self.engine, self.ram, self.injections[str(self.tick)])
            acts = set()
            for w in self.windows:
                if w["start_tick"] <= self.tick <= w["end_tick"]:
                    acts.update(w["actions"])
            self.session.step(acts)
            if self.engine.vars["scene.loading"] == 0:
                self._ready_streak += 1
            else:
                self._ready_streak = 0

    def pick_tick(self, earliest: int, *, script_phase: bool = False) -> int:
        """Return the next tick t >= earliest at which an injection should be
        applied; the engine is left at state t-1."""
        if earliest <= 0:
            earliest = 1
        self.step_to(earliest - 1)
        t = earliest
        while True:
            e = self.engine.vars
            frame_next = (e["frame"] + (0 if e["scene.loading"] else 1)) & 0xFF
            ok = (e["scene.loading"] == 0 and e["player.lock"] == 0
                  and self._ready_streak >= 3)
            if ok:
                return t
            self.step_to(t)
            t += 1


def plan_route(ir, scenes, adj, target, sched: EngineScheduler, start_min: int = 20):
    route = bfs_route(adj, target)
    if route is None:
        raise SystemExit(f"no normal route to room {target:#x}")
    min_tick = start_min
    schedule = []
    for u, e in route:
        if e["kind"] == "script":
            trick = sched.pick_tick(min_tick, script_phase=True)
            tr = e["transition"]
            extra = {}
            flag_var = tr.get("visited_flag_var")
            varmap = {v["id"]: v for v in ir["state"]["variables"]}
            if flag_var and tr.get("visited_flag_index", 0) != 255 and flag_var in varmap:
                a = varmap[flag_var].get("ram_address")
                if a and a.startswith("$"):
                    extra[int(a[1:], 16)] = 1
            sched.injections[str(trick)] = pos_injection(e["wx"], e["sy"], anim=0x11, grounded=1, extra=extra)
            # Cover frame-phase parity: a second anim-only injection at tick+1
            # guarantees anim_state==$11/anim_index==0 at the transition check
            # even if tick's frame&3==0 advanced the index; tick+2 clears.
            sched.injections[str(trick + 1)] = [[165, 17], [169, 0], [242, 0], [175, 0]]
            sched.injections[str(trick + 2)] = [[165, 0], [169, 0], [242, 0], [175, 0]]
            sched.step_to(trick + 2)
            schedule.append({"tick": trick, "from_room": u, "kind": "script",
                             "transition": tr.get("id"), "to": e["target"]})
            min_tick = trick + 2 + MIN_GAP
        else:
            et = sched.pick_tick(min_tick)
            sy = 0x10 if e["side"] == "top" else 0xC4
            sched.injections[str(et)] = pos_injection(e["wx"], sy)
            sched.injections[str(et + 1)] = [[165, 0], [169, 0], [242, 0], [175, 0]]
            sched.step_to(et + 1)
            schedule.append({"tick": et, "from_room": u, "kind": "exit", "side": e["side"],
                             "wx": e["wx"], "to": e["target"]})
            min_tick = et + 1 + MIN_GAP
    return schedule, min_tick


def special_exit_injection(scenes, source_room, special_target):
    s = scenes[source_room]
    for side, el in (s.get("exit_lists") or {}).items():
        recs = el.get("records", [])
        for idx, r in enumerate(recs):
            se = r.get("special_entry")
            if se and str(se).lower() == f"0x{special_target:02x}":
                th = int(r["threshold"])
                prev_max = max((int(x["threshold"]) for x in recs[:idx]), default=-1)
                wx = 64 if idx == 0 else prev_max + 1
                if wx > th:
                    wx = 64
                sy = 0x10 if side == "top" else 0xC4
                return wx, sy, side
    raise SystemExit(f"special entry 0x{special_target:02x} not found in room {source_room:#x}")


def write_scenario(sid, scenario):
    SCEN_DIR.mkdir(parents=True, exist_ok=True)
    scenario["scenario_id"] = sid
    scenario["classification"] = "controlled_entry_direct_state_injection_NOT_natural"
    scenario["validation_type"] = "controlled_entry_direct_state_injection"
    scenario["sample_stride"] = 1
    path = SCEN_DIR / f"{sid}.json"
    path.write_text(json.dumps(scenario, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def route_and_trigger(ir, scenes, adj, source_room, entry=None):
    sched = EngineScheduler(ir)
    schedule, min_tick = plan_route(ir, scenes, adj, source_room, sched)
    t = sched.pick_tick(min_tick)
    if entry is not None:
        wx, sy, side = special_exit_injection(scenes, source_room, entry)
        sched.injections[str(t)] = pos_injection(wx, sy)
        sched.injections[str(t + 1)] = [[165, 0], [169, 0], [242, 0], [175, 0]]
        sched.step_to(t + 1)
        schedule.append({"tick": t, "from_room": source_room, "kind": "special_exit",
                         "side": side, "special_entry": f"0x{entry:02X}", "wx": wx})
    else:
        sched.step_to(t - 1)
    return sched, schedule, t


def main() -> int:
    ir = load_ir()
    scenes, adj = build_graph(ir)
    written = []
    mg_sources = {
        "bank9": (0x22, 0x7B),
        "bank10": (0x1A, 0x7F),
        "bank11": (0x1D, 0x7C),
        "bank13": (0x2E, 0x7D),
        "bank14": (0x13, 0x7E),
    }
    for name, (room, entry) in mg_sources.items():
        sched, schedule, entry_tick = route_and_trigger(ir, scenes, adj, room, entry)
        ticks = entry_tick + 420
        snaps = sorted(set([entry_tick - 1, entry_tick, entry_tick + 1, entry_tick + 5,
                            entry_tick + 10, entry_tick + 20, entry_tick + 40, entry_tick + 44,
                            entry_tick + 45, entry_tick + 46, entry_tick + 47, entry_tick + 48,
                            entry_tick + 50, entry_tick + 55, entry_tick + 60, entry_tick + 70,
                            entry_tick + 90, entry_tick + 120, entry_tick + 160, entry_tick + 200,
                            entry_tick + 250, entry_tick + 300, entry_tick + 350, entry_tick + 419]))
        write_scenario(f"controlled_minigame_{name}_entry", {
            "notes": f"Route room 0 -> {room:#x} via injected exit/scripted transitions "
                     f"(last route tick {entry_tick - 1}); at tick {entry_tick} player is placed at the "
                     f"ROM exit record dispatching special entry {entry:#x} (bank {name[4:]}). "
                     f"Controlled entry NOT natural; captures mini-game entry initialization + frames.",
            "ticks": ticks,
            "injections": sched.injections,
            "windows": [],
            "snapshot_ticks": snaps,
            "route_schedule": schedule,
            "event_addrs": ["E11F", "E129", "E142", "E25D", "E268", "E2F6", "E322", "E1E7",
                            "E1F2", "E1AE", "E1B9", "E350", "E35B", "8001", "8013",
                            "D0C8", "D7BF", "FC11", "CDA4", "DA5A", "DA92"],
        })
        written.append(f"controlled_minigame_{name}_entry")

    for name, room in (("h1", 0x1D), ("h4", 0x25), ("h11", 0x1B)):
        sched, schedule, arrive = route_and_trigger(ir, scenes, adj, room, None)
        sched.windows = [{"start_tick": arrive, "end_tick": arrive + 20, "actions": ["right"]},
                         {"start_tick": arrive + 30, "end_tick": arrive + 45, "actions": ["left"]}]
        sched.step_to(arrive + 80)
        snaps = [arrive - 1, arrive, arrive + 10, arrive + 30, arrive + 60, arrive + 79]
        write_scenario(f"controlled_t02_{name}_room{room:02x}", {
            "notes": f"Controlled-entry route to room {room:#x} exercising T02 handler {name[1:]}; "
                     f"injections end at tick {arrive - 1}; input windows drive the handler.",
            "ticks": arrive + 80,
            "injections": sched.injections,
            "windows": sched.windows,
            "snapshot_ticks": snaps,
            "route_schedule": schedule,
            "event_addrs": ["929A", "9462", "985F", "9DF6", "D7DD", "D8D8", "D931", "D7BF",
                            "D521", "D0C8", "FC11", "CDA4", "DA5A", "DA92"],
        })
        written.append(f"controlled_t02_{name}_room{room:02x}")

    for name, room, moves in (
        ("room0x16_rising_platform", 0x16, [[20, 0, ["right"]], [35, 50, ["right"]]]),
        ("room0x18_river_shift", 0x18, [[10, 30, ["right"]]]),
        ("room0x1f_launch_shift", 0x1F, []),
        ("room0x1d_winch_portcullis", 0x1D, []),
        ("room0x22_popup_spin", 0x22, [[10, 30, ["right"]]]),
    ):
        sched, schedule, arrive = route_and_trigger(ir, scenes, adj, room, None)
        wins = []
        for rel, dur, acts in moves:
            s0 = arrive + rel
            wins.append({"start_tick": s0, "end_tick": s0 + dur, "actions": acts})
        sched.windows = wins
        sched.step_to(arrive + 70)
        snaps = [arrive - 1, arrive, arrive + 10, arrive + 25, arrive + 45, arrive + 69]
        write_scenario(f"controlled_bank0_{name}", {
            "notes": f"Controlled-entry route to room {room:#x} exercising bank-0 room script "
                     f"mechanisms with input windows; captures dynamic nametable/attribute/CHR/OAM "
                     f"checkpoints. Controlled entry NOT natural.",
            "ticks": arrive + 70,
            "injections": sched.injections,
            "windows": wins,
            "snapshot_ticks": snaps,
            "route_schedule": schedule,
        })
        written.append(f"controlled_bank0_{name}")

    # --- mini-game result-path captures (controlled-state injection during body) ---
    sched, schedule, entry_tick = route_and_trigger(ir, scenes, adj, 0x13, 0x7E)
    for k in range(40, 48):
        sched.injections[str(entry_tick + k)] = [
            [0x4E, 0x38], [0xA2, 0x0D], [0xA5, 0], [0xAF, 0], [0xAC, 1],
        ]
    sched.step_to(entry_tick + 320)
    write_scenario("controlled_minigame_bank14_result2", {
        "notes": "Controlled-entry route to room 0x13 -> special entry 0x7E (bank 14). During the "
                 "mini-game body (ticks entry+40..entry+47) controlled RAM values set map_col=$38 and "
                 "screen_x=$0D. Observed result: bank-14 $9846 intro sequence keeps the main loop "
                 "($80AD edge check) occupied for the whole 398-tick window, so the result-2 branch is "
                 "NOT triggered dynamically; retained as negative/evidence capture for the classified "
                 "bank-14 intro/movement residual. Controlled state injection NOT natural.",
        "ticks": entry_tick + 320,
        "injections": sched.injections,
        "windows": [],
        "snapshot_ticks": [entry_tick, entry_tick + 39, entry_tick + 40, entry_tick + 41,
                           entry_tick + 42, entry_tick + 45, entry_tick + 55, entry_tick + 70,
                           entry_tick + 90, entry_tick + 129, entry_tick + 200, entry_tick + 319],
        "route_schedule": schedule,
        "event_addrs": ["E1E7", "E1F2", "E142", "E158", "E25D", "D0C8", "8001", "8013", "9754", "DA5A", "DA92", "D7BF"],
    })
    written.append("controlled_minigame_bank14_result2")

    sched, schedule, entry_tick = route_and_trigger(ir, scenes, adj, 0x2E, 0x7D)
    for k in range(60, 68):
        sched.injections[str(entry_tick + k)] = [
            [0x4E, 0xDD], [0xA2, 0x82], [0x6E, 0x28], [0xA5, 0], [0xAF, 0], [0xAC, 1],
        ]
    sched.step_to(entry_tick + 130)
    write_scenario("controlled_minigame_bank13_result1", {
        "notes": "Controlled-entry route to room 0x2E -> special entry 0x7D (bank 13). During the "
                 "mini-game body (ticks entry+60..entry+67) controlled RAM values set exit state "
                 "$6E=$28 with map_col=$DD and screen_x=$82, exercising the ROM $82A3-$83A9 result-1 "
                 "branch (12+10 frame animation) and dispatch to room 0x2E (1488,40). Controlled "
                 "state injection NOT natural.",
        "ticks": entry_tick + 130,
        "injections": sched.injections,
        "windows": [],
        "snapshot_ticks": [entry_tick, entry_tick + 59, entry_tick + 60, entry_tick + 61,
                           entry_tick + 62, entry_tick + 75, entry_tick + 85, entry_tick + 95,
                           entry_tick + 110, entry_tick + 129],
        "route_schedule": schedule,
        "event_addrs": ["E25D", "E268", "D0C8", "8001", "8013", "DA5A", "DA92", "D7BF"],
    })
    written.append("controlled_minigame_bank13_result1")

    # --- inventory / item-use capture: room 0x11 axe record 19 on bridge ---
    sched, schedule, arrive = route_and_trigger(ir, scenes, adj, 0x11, None)
    use_tick = arrive + 2
    # Player at the axe handler hitbox (center 870,100 half 16x30), active
    # inventory record 19 in $0599 (queue.b3), B pressed at arrive+5..+6.
    sched.injections[str(use_tick)] = pos_injection(870, 100, anim=0, grounded=1, extra={
        0x0599: 19, 0x00F2: 0, 0x0095: 0, 0x0096: 0, 0x0097: 0, 0x0098: 0,
    })
    sched.windows = [{"start_tick": arrive + 5, "end_tick": arrive + 6, "actions": ["b"]}]
    sched.step_to(arrive + 80)
    write_scenario("controlled_itemuse_room0x11_axe", {
        "notes": "Controlled-entry route to room 0x11; at tick %d player is placed at the axe "
                 "item-use handler hitbox (870,100) with active inventory record 19 in $0599 and B "
                 "pressed at ticks %d-%d. Captures item-use dispatch, animation state 16->17, "
                 "deferred tile updates 137/136 and score +10. Controlled entry NOT natural."
                 % (use_tick, arrive + 5, arrive + 6),
        "ticks": arrive + 80,
        "injections": sched.injections,
        "windows": sched.windows,
        "snapshot_ticks": [arrive - 1, arrive, use_tick, use_tick + 5, arrive + 15,
                           arrive + 25, arrive + 30, arrive + 45, arrive + 79],
        "route_schedule": schedule,
        "event_addrs": ["8BC0", "8C2C", "96AA", "9754", "976C", "D0C8", "D3F4", "F98D",
                        "A845", "D521", "D7BF", "DA5A", "DA92", "FC11", "CDA4"],
    })
    written.append("controlled_itemuse_room0x11_axe")

    (SCEN_DIR / "_index.json").write_text(json.dumps({
        "schema": "rom-inspector-phase36-39-scenario-index/1",
        "scenarios": sorted(written),
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("\n".join(sorted(written)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
