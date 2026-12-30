"""Diagnostic-only playability self-test for the five mini-games.

This module is separate from normal gameplay.  It is only invoked by the
explicit ``--playability-selftest`` command-line diagnostic flag and by the
release validator.  Every scenario drives the real engine through ordinary
button inputs (D-pad / A / B) and reports the result, return room, collected
stars and tick counts as JSON.
"""
from __future__ import annotations

import copy
import heapq
from pathlib import Path
from typing import Any

from ..loader import load_game_ir
from ..runtime.engine import Engine, RunTrace
from ..runtime.event_log import EventLog
from ..systems.resources import ResourceManager
from .session import Room0Session

BIT = {"right": 1, "left": 2, "down": 4, "up": 8, "start": 16, "select": 32,
       "b": 64, "a": 128}
ACTIONS_9 = [set(), {"right"}, {"left"}, {"up"}, {"down"}, {"right", "up"},
              {"right", "down"}, {"left", "up"}, {"left", "down"}]
_B14_STARS = [(96, 288), (176, 576), (80, 880), (106, 1424), (80, 1792),
              (42, 2040), (106, 2416), (120, 3008), (128, 3512), (128, 4160)]


def _new_engine(ir_data: dict[str, Any], base_dir: Path) -> Engine:
    return Engine(copy.deepcopy(ir_data), ResourceManager(ir_data, base_dir))


def _controlled(ir_data: dict[str, Any], base_dir: Path, scenes: dict[int, dict],
                rid: int, wx: int, sy: int) -> Engine:
    e = _new_engine(ir_data, base_dir)
    sc = scenes[rid]
    for k, v in [("scene.room_id", rid), ("scene.loading", 1), ("scene.room_ready", 0),
                 ("scene.load_ticks_left", 14), ("loader.short_load", 0), ("loader.exit_load", 0),
                 ("loader.exit_resume", 0), ("loader.spawn_adjust_flag", 1),
                 ("player.world_x", wx), ("player.screen_y", sy)]:
        e.set(k, v)
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    for k, v in [("player.anim_state", 0), ("player.anim_index", 0), ("player.lock", 0),
                 ("queue.f2", 0), ("player.vel_y", 0), ("player.grounded", 1),
                 ("room.width_blocks", int(sc["load"]["width_blocks"]))]:
        e.set(k, v)
    return e


def _clone_engine(e: Engine) -> Engine:
    n = Engine.__new__(Engine)
    n.__dict__.update(e.__dict__)
    n.vars = dict(e.vars)
    n._mg21_hidden = copy.deepcopy(e._mg21_hidden)
    if hasattr(e, "_mg20_hid_state"):
        n._mg20_hid_state = copy.deepcopy(e._mg20_hid_state)
    n._current_actions = set()
    n._proc_stack = []
    n.ppu_queue = list(getattr(e, "ppu_queue", []))
    n.events = EventLog()
    n.trace = RunTrace()
    return n


def _mg_step(eng: Engine, actions: set[str]) -> None:
    raw = 0
    for a in actions:
        raw |= BIT[a]
    eng.set("input_raw", raw)
    if (eng.get("system.script_mode_8e") == 0 and eng.get("scene.loading") == 0
            and eng.get("loader.exit_resume") == 0):
        eng.set("frame", (eng.get("frame") + 1) & 0xFF)
    eng._op_minigame_tick({"op": "minigame_tick"})
    eng.tick += 1


def _session(ir_path: Path) -> Room0Session:
    return Room0Session(str(ir_path), key_bindings={})


def _step(session: Room0Session, actions: set[str]):
    ad = session.input_adapter
    held = set(ad.held_actions())
    for a in held - set(actions):
        ad.on_action_up(a, source="ctl")
    for a in set(actions) - held:
        ad.on_action_down(a, source="ctl")
    return session.step(ad.sample_actions())


# ---------------------------------------------------------------------------
# Bank 9 — Showdown in Zaks' Tower
# ---------------------------------------------------------------------------
def run_bank9(ir_path: Path) -> dict[str, Any]:
    s = _session(ir_path)
    s.engine._invoke_special_entry(0x7B)
    s.engine.set("secret.popup_value", 0)
    t = 0
    while s.engine.get("mg.active") != 0 and t < 4000:
        st = s.engine._mg21_state().get("bank9", {})
        _step(s, {"left"} if st.get("phase") == "play" else set())
        t += 1
    e = s.engine
    return {"ok": int(e.get("mg.active")) == 0 and int(e.get("scene.room_id")) == 0x22,
            "ticks": t, "result": int(e.get("mg.result")),
            "room": int(e.get("scene.room_id")), "ending_ready": int(e.get("ending.ready"))}


# ---------------------------------------------------------------------------
# Bank 10 — Bubble Dizzy
# ---------------------------------------------------------------------------
def _b10_star_available(e: Engine, i: int) -> bool:
    group = 26 if i < 6 else 27
    bit = (4 << i) if i < 6 else (1 << (i - 6))
    return bool(int(e.get(f"secret.flag_byte{group}")) & bit)


def _b10_bubbles(e: Engine):
    out = []
    for i in range(12):
        a = 0x0517 + 4 * i
        x = e._cget(a)
        if x:
            out.append((i, x, e._cget(a + 1)))
    return out


def _b10_policy(e: Engine) -> set[str]:
    mc = int(e.get("scroll.map_col")) & 0xFF
    sx = int(e.get("player.screen_x")) & 0xFF
    sy = int(e.get("player.screen_y")) & 0xFF
    if mc <= 0x08:
        return {"right", "a"}
    bubbles = _b10_bubbles(e)
    acts: set[str] = set()
    if bubbles:
        def key(b):
            dy = (b[2] - sy) & 0xFF
            return dy if dy < 0x40 else 1000 + dy
        b = min(bubbles, key=key)
        if b[1] > sx + 1:
            acts.add("right")
        elif b[1] < sx - 1:
            acts.add("left")
    else:
        acts.add("left")
    acts.add("a")
    return acts


def run_bank10(ir_path: Path) -> dict[str, Any]:
    s = _session(ir_path)
    s.engine._invoke_special_entry(0x7F)
    t = 0
    ending_t = None
    ending_done_t = None
    while s.engine.get("mg.active") != 0 and t < 12000:
        phase = s.engine._mg21_state().get("bank10", {}).get("phase")
        if phase == "ending" and ending_t is None:
            ending_t = t
        if phase == "ending":
            _step(s, set())
        else:
            _step(s, _b10_policy(s.engine) if phase == "play" else set())
        t += 1
        if ending_t is not None and s.engine.get("mg.active") == 0 and ending_done_t is None:
            ending_done_t = t
    e = s.engine
    collected = sum(1 for i in range(10) if not _b10_star_available(e, i))
    ending_dur = (ending_done_t - ending_t) if ending_t is not None and ending_done_t is not None else None
    return {"ok": (int(e.get("mg.active")) == 0 and int(e.get("mg.result")) == 1
                   and int(e.get("scene.room_id")) == 0x12 and ending_dur is not None and ending_dur <= 400),
            "ticks": t, "ending_ticks": ending_dur, "result": int(e.get("mg.result")),
            "room": int(e.get("scene.room_id")), "stars_collected": collected,
            "stars_total": 10, "lives": int(e.get("player.life_count"))}


# ---------------------------------------------------------------------------
# Bank 11 — Archery Game
# ---------------------------------------------------------------------------
def run_bank11(ir_path: Path) -> dict[str, Any]:
    ir = load_game_ir(ir_path)
    data = ir.data
    scenes = {s["room_id"]: s for s in data["scenes"] if "room_id" in s}
    e = _controlled(data, ir_path.parent, scenes, 0x1D, 1784, 144)
    e.set("item.flag_0722", 0x82)
    e.set("queue.b1", 37)
    for t in range(45):
        e.step({"b"} if t < 4 else set())
        if e.get("mg.active") != 0:
            break
    entry_ok = e.get("mg.bank") == 11 and e.get("mg.arg") == 1
    s = _session(ir_path)
    s.engine = e
    st = e._mg21_state()
    meta = [(0x517, 0x51D, 0x518, 0x519), (0x51E, 0x524, 0x51F, 0x520),
            (0x525, 0x52B, 0x526, 0x527), (0x52C, 0x532, 0x52D, 0x52E)]
    shoot_wait = 0
    success = False
    t = 0
    for t in range(1, 7000):
        if e.get("mg.active") == 0:
            break
        if st.get("bank11", {}).get("phase") in ("success", "f004"):
            success = st["bank11"]["phase"] == "success"
            _step(s, set())
            continue
        if st.get("bank11", {}).get("phase") != "play":
            _step(s, set())
            continue
        cx, cy = e._cget(0x61), e._cget(0x62)
        targets = []
        for actd, dirx, xa, ya in meta:
            av, dv = e._cget(actd), e._cget(dirx)
            if 0 < av < 0xC8 and dv == 9:
                targets.append((e._cget(xa), e._cget(ya)))
        danger = any(e._cget(tmr) != 0 and e._cget(yv) >= 0x70
                     for tmr, yv in ((0x81, 0x80), (0x89, 0x88)))
        acts: set[str] = set()
        if danger:
            acts = {"b"}
            shoot_wait = 0
        elif shoot_wait > 0:
            shoot_wait -= 1
        elif e._cget(0x537) > 0 and targets and e._cget(0x6C) == 0:
            tx, ty = targets[0]
            dx, dy = tx - cx, ty - cy
            if abs(dx) <= 2 and abs(dy) <= 2:
                acts = {"a"}
                shoot_wait = 3
            else:
                if dx > 0:
                    acts.add("right")
                elif dx < 0:
                    acts.add("left")
                if dy > 0:
                    acts.add("down")
                elif dy < 0:
                    acts.add("up")
        _step(s, acts)
    for _ in range(900):
        if e.get("mg.active") == 0:
            break
        _step(s, set())
        t += 1
    return {"ok": bool(entry_ok and success and int(e.get("mg.active")) == 0
                       and int(e.get("mg.result")) == 1 and int(e.get("scene.room_id")) == 0x2C),
            "entry_ok": bool(entry_ok), "success_phase": bool(success), "ticks": t,
            "result": int(e.get("mg.result")), "room": int(e.get("scene.room_id")),
            "world_x": int(e.get("player.world_x")), "screen_y": int(e.get("player.screen_y"))}


# ---------------------------------------------------------------------------
# Bank 13 — Mine Cart Ride
# ---------------------------------------------------------------------------
_B13_SUCCESS_INPUTS = (
    [set()] * 256 + [{"left"}] * 4 + [set()] * 172 + [{"right"}] * 4
    + [set()] * 628 + [{"up"}] * 16 + [set()] * 40
)


def run_bank13(ir_path: Path) -> dict[str, Any]:
    s = _session(ir_path)
    s.engine._invoke_special_entry(0x7D)
    t = 0
    for acts in _B13_SUCCESS_INPUTS:
        if s.engine.get("mg.active") == 0:
            break
        _step(s, acts)
        t += 1
    for _ in range(300):
        if s.engine.get("mg.active") == 0:
            break
        _step(s, set())
        t += 1
    e = s.engine
    ok = (int(e.get("mg.active")) == 0 and int(e.get("mg.result")) == 1
          and int(e.get("scene.room_id")) == 0x2E and int(e.get("player.life_count")) == 2)
    # failure path (idle)
    f = _session(ir_path)
    f.engine._invoke_special_entry(0x7D)
    for t2 in range(1, 3000):
        if f.engine.get("mg.active") == 0:
            break
        _step(f, set())
    fe = f.engine
    failure_ok = (int(fe.get("mg.active")) == 0 and int(fe.get("mg.result")) == 0
                  and int(fe.get("player.life_count")) == 1)
    return {"ok": bool(ok and failure_ok), "ticks": t, "result": int(e.get("mg.result")),
            "room": int(e.get("scene.room_id")), "lives": int(e.get("player.life_count")),
            "failure_result": int(fe.get("mg.result")),
            "failure_lives": int(fe.get("player.life_count"))}


# ---------------------------------------------------------------------------
# Bank 14 — Dizzy Down the Rapids
# ---------------------------------------------------------------------------
def _b14_star_available(e: Engine, i: int) -> bool:
    group = 30 if i < 8 else 31
    bit = (1 << i) if i < 8 else (1 << (i - 8))
    return bool(int(e.get(f"secret.flag_byte{group}")) & bit)


def _b14_col_at(map_engine: Engine, x: int, wy: int) -> int:
    if wy < 0 or wy >= 5000:
        return 0
    row = wy // 32
    mb = map_engine._mg20_r(14, 0xAC53 + 8 * row + ((x >> 5) & 7))
    taddr = (0x99B1 + 2 * mb) & 0xFFFF
    rec = map_engine._mg20_r(14, taddr) | (map_engine._mg20_r(14, (taddr + 1) & 0xFFFF) << 8)
    off = ((wy & 31) // 8) * 4 + ((x & 31) // 8)
    return map_engine._mg20_r(14, (rec + off) & 0xFFFF)


def _b14_route(ir_data: dict[str, Any], base_dir: Path) -> list[tuple[int, int]]:
    STEP = 4
    W = 256 // STEP
    YMAX = 4500
    map_engine = _new_engine(ir_data, base_dir)

    def passable_val(v: int) -> bool:
        return (0x90 <= v < 0xA2) or (v >= 0xC3)

    def ok(x: int, y: int, clear: int = 8) -> bool:
        if x < 6 or x > 249 or y < 0 or y >= YMAX:
            return False
        for dx, dy in ((0, 0), (clear, 0), (-clear, 0), (0, clear), (0, -clear)):
            if not passable_val(_b14_col_at(map_engine, x + dx, y + dy)):
                return False
        return True

    cache: dict[tuple[int, int], bool] = {}

    def okc(x: int, y: int) -> bool:
        k = (x, y)
        if k not in cache:
            cache[k] = ok(x, y)
        return cache[k]

    def bfs(sx: int, sy: int, tx: int, ty: int):
        start = (sx // STEP, sy // STEP)
        parent = {start: None}
        g = {start: 0}
        pq = [(abs(sx - tx) + abs(sy - ty), 0, start)]
        while pq:
            f, c, cur = heapq.heappop(pq)
            cx, cy = cur
            if abs(cx * STEP - tx) <= 16 and abs(cy * STEP - ty) <= 16:
                path = []
                while cur is not None:
                    path.append((cur[0] * STEP, cur[1] * STEP))
                    cur = parent[cur]
                return path[::-1]
            if g.get(cur, 10 ** 9) < c:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1),
                           (1, 1), (-1, 1), (1, -1), (-1, -1)):
                nx, ny = cx + dx, cy + dy
                if nx < 0 or nx >= W or ny < 0 or ny >= YMAX // STEP:
                    continue
                px, py = nx * STEP, ny * STEP
                if not okc(px, py):
                    continue
                nc = c + (14 if dx and dy else 10)
                if nc < g.get((nx, ny), 10 ** 9):
                    g[(nx, ny)] = nc
                    parent[(nx, ny)] = cur
                    heapq.heappush(pq, (nc + abs(px - tx) + abs(py - ty), nc, (nx, ny)))
        raise RuntimeError(f"no river route leg {sx},{sy} -> {tx},{ty}")

    pts = [(96, 112)] + list(_B14_STARS) + [(180, 4340)]
    full: list[tuple[int, int]] = []
    for i in range(len(pts) - 1):
        leg = bfs(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        full += leg[1:] if full else leg
    return full


def _b14_wpos(e: Engine):
    mc = e._cget(0x4E)
    b8 = e._cget(0x3B8)
    fine = e._cget(0x0F) & 7
    a2 = e._cget(0xA2)
    a3 = e._cget(0xA3)
    y0 = 32 * (mc - 6) + 8 * (b8 & 3) + fine
    return a2, y0 + a3, y0


def _b14_mpc_action(e: Engine, tx: int, ty: int, horizon: int = 12) -> int:
    best_ai, best = 0, -1e18
    for ai, acts in enumerate(ACTIONS_9):
        c = _clone_engine(e)
        ok = True
        for _ in range(horizon):
            _mg_step(c, acts)
            if c.get("mg.active") == 0 or c._mg21_state().get("bank14", {}).get("phase") in ("f004_wait", "mode_done"):
                ok = False
                break
        if not ok:
            continue
        x, wy, _ = _b14_wpos(c)
        d2 = (tx - x) ** 2 + (ty - wy) ** 2
        pen = (5000 if c._cget(0x8A) else 0) + (c.get("player.life_count") or 0) * 200
        sc = -d2 - pen
        if sc > best:
            best, best_ai = sc, ai
    return best_ai


def run_bank14(ir_path: Path) -> dict[str, Any]:
    ir = load_game_ir(ir_path)
    route = _b14_route(ir.data, ir_path.parent)
    star_pos = {(sx, sy) for sx, sy in _B14_STARS}
    wps = [(p[0], p[1], (p[0], p[1]) in star_pos)
           for idx, p in enumerate(route) if idx % 4 == 0 or (p[0], p[1]) in star_pos]
    s = _session(ir_path)
    s.engine._invoke_special_entry(0x7E)
    t = 0
    wi = 0
    while t < 9000:
        e = s.engine
        phase = e._mg21_state().get("bank14", {}).get("phase")
        if phase == "completion" or e.get("mg.active") == 0:
            break
        x, wy, _ = _b14_wpos(e)
        if e._cget(0x4E) >= 0x8B:
            acts = {"down"}
        else:
            while wi < len(wps) - 1:
                tx, ty, isstar = wps[wi]
                if (tx - x) ** 2 + (ty - wy) ** 2 <= 144:
                    if isstar:
                        si = [i for i in range(10)
                              if abs(_B14_STARS[i][0] - tx) < 2 and abs(_B14_STARS[i][1] - ty) < 2]
                        if si and _b14_star_available(e, si[0]):
                            break
                    wi += 1
                else:
                    break
            tx, ty, isstar = wps[wi]
            if isstar:
                si = [i for i in range(10)
                      if abs(_B14_STARS[i][0] - tx) < 2 and abs(_B14_STARS[i][1] - ty) < 2]
                if si and _b14_star_available(e, si[0]):
                    tx, ty = _B14_STARS[si[0]]
            acts = ACTIONS_9[_b14_mpc_action(e, tx, ty)]
        for _ in range(3):
            _step(s, acts)
            t += 1
            if (s.engine.get("mg.active") == 0
                    or s.engine._mg21_state().get("bank14", {}).get("phase")
                    in ("f004_wait", "mode_done", "completion")):
                break
    completion_phase = s.engine._mg21_state().get("bank14", {}).get("phase") == "completion"
    stars = sum(1 for i in range(10) if not _b14_star_available(s.engine, i))
    for _ in range(600):
        if s.engine.get("mg.active") == 0:
            break
        _step(s, set())
        t += 1
    e = s.engine
    return {"ok": bool(completion_phase and int(e.get("mg.active")) == 0
                       and int(e.get("mg.result")) == 1 and int(e.get("scene.room_id")) == 0x13
                       and stars == 10),
            "ticks": t, "result": int(e.get("mg.result")),
            "room": int(e.get("scene.room_id")), "stars_collected": stars, "stars_total": 10}


def run_world_death_recovery(ir_path: Path) -> dict[str, Any]:
    """Phase 64-67 CORR-64-03: room 0x0E meter trigger -> F004 -> respawn."""
    ir = load_game_ir(ir_path)
    data = ir.data
    scenes = {s["room_id"]: s for s in data["scenes"] if "room_id" in s}
    e = _controlled(data, ir_path.parent, scenes, 0x0E, 1296, 184)
    e.set("scroll.pending", 0)
    triggered = None
    for t in range(60):
        e.step({"right"})
        if e.get("player.mode") != 0:
            triggered = t
            break
    f004 = False
    respawn = None
    for _ in range(700):
        tr = e.step(set())
        for ev in tr.events:
            if ev.get("type") == "emit":
                if ev.get("event") == "f004.start":
                    f004 = True
                elif ev.get("event") == "player.respawn":
                    respawn = ev.get("values")
        if respawn is not None:
            break
    for _ in range(20):
        e.step(set())
    ok = (triggered is not None and f004 and respawn is not None
          and int(respawn.get("lives_after", -1)) == 1
          and int(respawn.get("room_id", -1)) == 0x0E
          and int(e.get("scene.room_id")) == 0x0E
          and int(e.get("player.life_count")) == 1
          and int(e.get("player.mode")) == 0
          and int(e.get("scene.loading")) == 0)
    return {"ok": bool(ok), "triggered_tick": triggered, "f004_started": f004,
            "respawn": respawn, "room": int(e.get("scene.room_id")),
            "lives": int(e.get("player.life_count"))}


def run_playability_selftest(game_ir_path: str | Path) -> dict[str, Any]:
    """Run all five mini-game ordinary-input scenarios on *game_ir_path*."""
    ir_path = Path(game_ir_path).resolve()
    if not ir_path.is_file():
        raise FileNotFoundError(str(ir_path))
    results: dict[str, Any] = {"game_ir": str(ir_path), "minigames": {},
                               "all_five_ok": False, "world_death_recovery": None,
                               "all_ok": False}
    fns = [("bank9", run_bank9), ("bank10", run_bank10), ("bank11", run_bank11),
           ("bank13", run_bank13), ("bank14", run_bank14)]
    for name, fn in fns:
        try:
            results["minigames"][name] = fn(ir_path)
        except Exception as exc:  # diagnostic must report failures, not crash
            results["minigames"][name] = {"ok": False, "error": repr(exc)}
    results["all_five_ok"] = all(bool(r.get("ok")) for r in results["minigames"].values())
    try:
        results["world_death_recovery"] = run_world_death_recovery(ir_path)
    except Exception as exc:
        results["world_death_recovery"] = {"ok": False, "error": repr(exc)}
    results["all_ok"] = bool(results["all_five_ok"]
                             and results["world_death_recovery"].get("ok"))
    return results
