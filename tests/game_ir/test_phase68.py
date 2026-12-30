"""Phase 68: human-playability, mini-game completion and progression fixes.

Evidence levels used here:
* Ordinary-input scenarios drive :class:`Room0Session` + :class:`InputAdapter`.
* Mini-game entry uses the engine's special-entry routine (controlled entry,
  explicitly NOT natural world traversal) except where noted.
* Bank 10 / 13 / 14 / 9 / 11 completion is reproduced with deterministic
  controller input (no position, counter, flag or result writes during play).
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.loader import load_game_ir  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.runtime.engine import Engine, RunTrace  # noqa: E402
from game_ir.runtime.event_log import EventLog  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

IR_PATH = REPO / "release/game_ir_0_22_2/game_ir.json"
IR_DATA = load_game_ir(IR_PATH).data
SCENES = {s["room_id"]: s for s in IR_DATA["scenes"] if "room_id" in s}
BIT = {"right": 1, "left": 2, "down": 4, "up": 8, "start": 16, "select": 32,
       "b": 64, "a": 128}
ACTIONS_9 = [set(), {"right"}, {"left"}, {"up"}, {"down"}, {"right", "up"},
              {"right", "down"}, {"left", "up"}, {"left", "down"}]


# ---------------------------------------------------------------------------
# Input / engine helpers
# ---------------------------------------------------------------------------
def _session():
    return Room0Session(str(IR_PATH), key_bindings={})


def _step(session: Room0Session, actions: set[str]):
    ad = session.input_adapter
    held = set(ad.held_actions())
    for a in held - set(actions):
        ad.on_action_up(a, source="ctl")
    for a in set(actions) - held:
        ad.on_action_down(a, source="ctl")
    return session.step(ad.sample_actions())


def _new_engine():
    return Engine(copy.deepcopy(IR_DATA), ResourceManager(IR_DATA, IR_PATH.parent))


def _controlled(rid, wx, sy):
    e = _new_engine()
    sc = SCENES[rid]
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


def _mg_step(eng: Engine, actions: set[str]):
    raw = 0
    for a in actions:
        raw |= BIT[a]
    eng.set("input_raw", raw)
    if (eng.get("system.script_mode_8e") == 0 and eng.get("scene.loading") == 0
            and eng.get("loader.exit_resume") == 0):
        eng.set("frame", (eng.get("frame") + 1) & 0xFF)
    eng._op_minigame_tick({"op": "minigame_tick"})
    eng.tick += 1


# ---------------------------------------------------------------------------
# Bank 10 — Bubble Dizzy: ordinary-input completion + ending softlock fix
# ---------------------------------------------------------------------------
_B10_STARS = [(448, 176), (448, 80), (520, 42), (768, 176), (896, 100),
              (1072, 80), (1216, 160), (1344, 74), (1544, 160), (1648, 74)]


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
    """Ordinary D-pad + A controller: ride bubbles to the left end, then exit right."""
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


def test_bank10_bubble_dizzy_completes_with_ordinary_input_and_ending_returns():
    """Bank 10: bubble-riding controller reaches the exit and the fixed ending
    sequence completes to result 1 -> room 0x12 within a short cutscene."""
    s = _session()
    s.engine._invoke_special_entry(0x7F)  # controlled entry
    t = 0
    ending_t = None
    ending_done_t = None
    while s.engine.get("mg.active") != 0 and t < 12000:
        phase = s.engine._mg21_state().get("bank10", {}).get("phase")
        if phase == "ending" and ending_t is None:
            ending_t = t
        if phase == "ending" and ending_t is not None:
            # release inputs during the ending cutscene
            _step(s, set())
        else:
            _step(s, _b10_policy(s.engine) if phase == "play" else set())
        t += 1
        if ending_t is not None and s.engine.get("mg.active") == 0 and ending_done_t is None:
            ending_done_t = t
    assert ending_t is not None, "bank10 never reached the ending phase"
    assert ending_done_t is not None, "bank10 ending stalled (softlock)"
    assert ending_done_t - ending_t <= 400, "bank10 ending took too long"
    assert int(s.engine.get("mg.result")) == 1
    assert int(s.engine.get("scene.room_id")) == 0x12
    assert int(s.engine.get("player.life_count")) == 2
    collected = sum(1 for i in range(10) if not _b10_star_available(s.engine, i))
    assert collected >= 5, f"expected at least 5 naturally collected bank10 stars, got {collected}"


def test_bank10_ending_scroll_sign_matches_rom_and_retries_alignment():
    """Regression for CORR-68-01: fine<0x30 drives fine up (pending $FF) and
    fine>0x30 drives fine down (pending $01); a missed $2C==$FE alignment
    retries instead of stalling for a 6144-frame wrap."""
    s = _session()
    s.engine._invoke_special_entry(0x7F)
    # advance to play start
    for _ in range(2000):
        _step(s, set())
        if s.engine._mg21_state().get("bank10", {}).get("phase") == "play":
            break
    e = s.engine
    e._cset(0x00A5, 2)       # ending approach state
    e._cset(0x002C, 0)
    e._cset(0x005B, 0x1)
    e._cset(0x000F, 0x2D)    # fine < 0x30
    e._cset(0x004E, 0x07)
    e._cset(0x00A2, 0xB5)
    st = e._mg21_state()
    st.setdefault("bank10", {})["phase"] = "ending"
    _step(s, set())
    # after one tick, pending should be $FF (scroll fine toward 0x30) not $01
    assert int(e.get("scroll.pending")) == 0xFF
    # run to completion; without the retry this would take > 6000 ticks
    ticks = 0
    while e.get("mg.active") != 0 and ticks < 1200:
        _step(s, set())
        ticks += 1
    assert e.get("mg.active") == 0
    assert int(e.get("mg.result")) == 1
    assert int(e.get("scene.room_id")) == 0x12
    assert ticks <= 600


# ---------------------------------------------------------------------------
# Bank 13 — Mine Cart Ride
# ---------------------------------------------------------------------------
_B13_SUCCESS_INPUTS = (
    [set()] * 256 + [{"left"}] * 4 + [set()] * 172 + [{"right"}] * 4
    + [set()] * 628 + [{"up"}] * 16 + [set()] * 40
)


def test_bank13_mine_cart_completes_with_ordinary_input_and_failure_path():
    s = _session()
    s.engine._invoke_special_entry(0x7D)  # controlled entry
    for acts in _B13_SUCCESS_INPUTS:
        if s.engine.get("mg.active") == 0:
            break
        _step(s, acts)
    for _ in range(300):
        if s.engine.get("mg.active") == 0:
            break
        _step(s, set())
    assert int(s.engine.get("mg.active")) == 0
    assert int(s.engine.get("mg.result")) == 1, "mine cart did not reach the exit"
    assert int(s.engine.get("scene.room_id")) == 0x2E
    assert int(s.engine.get("player.life_count")) == 2
    # Failure path: no steering crashes and costs a life, returning via result 0.
    f = _session()
    f.engine._invoke_special_entry(0x7D)
    for _ in range(3000):
        if f.engine.get("mg.active") == 0:
            break
        _step(f, set())
    assert int(f.engine.get("mg.active")) == 0
    assert int(f.engine.get("mg.result")) == 0
    assert int(f.engine.get("player.life_count")) == 1
    assert int(f.engine.get("scene.room_id")) == 0x2E


# ---------------------------------------------------------------------------
# Bank 14 — Dizzy Down the Rapids: route-guided controller, 10/10 stars
# ---------------------------------------------------------------------------
_B14_STARS = [(96, 288), (176, 576), (80, 880), (106, 1424), (80, 1792),
              (42, 2040), (106, 2416), (120, 3008), (128, 3512), (128, 4160)]
_B14_ROUTE_CACHE: list | None = None


def _b14_route() -> list:
    global _B14_ROUTE_CACHE
    if _B14_ROUTE_CACHE is not None:
        return _B14_ROUTE_CACHE
    import heapq

    STEP = 4
    W = 256 // STEP
    YMAX = 4500
    map_engine = _new_engine()

    def col_at(x, wy):
        if wy < 0 or wy >= 5000:
            return 0
        row = wy // 32
        mb = map_engine._mg20_r(14, 0xAC53 + 8 * row + ((x >> 5) & 7))
        taddr = (0x99B1 + 2 * mb) & 0xFFFF
        rec = map_engine._mg20_r(14, taddr) | (map_engine._mg20_r(14, (taddr + 1) & 0xFFFF) << 8)
        off = ((wy & 31) // 8) * 4 + ((x & 31) // 8)
        return map_engine._mg20_r(14, (rec + off) & 0xFFFF)

    def passable_val(v):
        return (0x90 <= v < 0xA2) or (v >= 0xC3)

    def ok(x, y, clear=8):
        if x < 6 or x > 249 or y < 0 or y >= YMAX:
            return False
        for dx, dy in ((0, 0), (clear, 0), (-clear, 0), (0, clear), (0, -clear)):
            xx, yy = x + dx, y + dy
            if xx < 0 or xx >= 256 or yy < 0 or yy >= YMAX:
                return False
            if not passable_val(col_at(xx, yy)):
                return False
        return True

    cache = {}

    def okc(x, y):
        k = (x, y)
        if k not in cache:
            cache[k] = ok(x, y)
        return cache[k]

    def bfs(sx, sy, tx, ty):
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
        raise AssertionError(f"no river route leg {sx},{sy} -> {tx},{ty}")

    pts = [(96, 112)] + list(_B14_STARS) + [(180, 4340)]
    full = []
    for i in range(len(pts) - 1):
        leg = bfs(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        full += leg[1:] if full else leg
    _B14_ROUTE_CACHE = full
    return full


def _b14_wpos(e: Engine):
    mc = e._cget(0x4E)
    b8 = e._cget(0x3B8)
    fine = e._cget(0x0F) & 7
    a2 = e._cget(0xA2)
    a3 = e._cget(0xA3)
    y0 = 32 * (mc - 6) + 8 * (b8 & 3) + fine
    return a2, y0 + a3, y0


def _b14_star_available(e: Engine, i: int) -> bool:
    group = 30 if i < 8 else 31
    bit = (1 << i) if i < 8 else (1 << (i - 8))
    return bool(int(e.get(f"secret.flag_byte{group}")) & bit)


def _b14_waypoints():
    route = _b14_route()
    star_pos = {(sx, sy) for sx, sy in _B14_STARS}
    wps = []
    for idx, p in enumerate(route):
        if idx % 4 == 0 or (p[0], p[1]) in star_pos:
            wps.append((p[0], p[1], (p[0], p[1]) in star_pos))
    return wps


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


def test_bank14_rapids_route_controller_completes_with_10_of_10_stars():
    """Bank 14: ordinary D-pad controller follows the river route, collects all
    10 hidden stars and completes the special ending (result 1 -> room 0x13)."""
    wps = _b14_waypoints()
    s = _session()
    s.engine._invoke_special_entry(0x7E)  # controlled entry
    t = 0
    wi = 0
    while t < 9000:
        e = s.engine
        phase = e._mg21_state().get("bank14", {}).get("phase")
        if phase == "completion":
            break
        if e.get("mg.active") == 0:
            break
        x, wy, _ = _b14_wpos(e)
        mc = e._cget(0x4E)
        if mc >= 0x8B:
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
    assert s.engine._mg21_state().get("bank14", {}).get("phase") == "completion"
    assert all(not _b14_star_available(s.engine, i) for i in range(10)), "not all 10 stars collected"
    for _ in range(600):
        if s.engine.get("mg.active") == 0:
            break
        _step(s, set())
    assert int(s.engine.get("mg.active")) == 0
    assert int(s.engine.get("mg.result")) == 1
    assert int(s.engine.get("scene.room_id")) == 0x13
    assert int(s.engine.get("player.life_count")) == 2


# ---------------------------------------------------------------------------
# Bank 9 — Showdown: ordinary-input completion path & ending prerequisite
# ---------------------------------------------------------------------------
def test_bank9_showdown_completes_with_ordinary_input_and_ending_gate():
    s = _session()
    s.engine._invoke_special_entry(0x7B)  # controlled entry
    s.engine.set("secret.popup_value", 0)  # controlled 250-star condition
    t = 0
    while s.engine.get("mg.active") != 0 and t < 4000:
        st = s.engine._mg21_state().get("bank9", {})
        acts = {"left"} if st.get("phase") == "play" else set()
        _step(s, acts)
        t += 1
    assert int(s.engine.get("mg.active")) == 0
    assert int(s.engine.get("scene.room_id")) == 0x22
    assert int(s.engine.get("ending.ready")) == 1
    assert int(s.engine.get("player.world_x")) == 0x0416
    # Without the all-stars condition the fixed stub still returns to 0x22
    # but does not arm the ending.
    g = _session()
    g.engine._invoke_special_entry(0x7B)
    g.engine.set("secret.popup_value", 5)
    t = 0
    while g.engine.get("mg.active") != 0 and t < 4000:
        st = g.engine._mg21_state().get("bank9", {})
        _step(g, {"left"} if st.get("phase") == "play" else set())
        t += 1
    assert int(g.engine.get("ending.ready")) == 0
    assert int(g.engine.get("scene.room_id")) == 0x22


# ---------------------------------------------------------------------------
# Bank 11 — Archery (session-level ordinary controller)
# ---------------------------------------------------------------------------
def test_bank11_archery_completes_with_ordinary_controller_via_session():
    e = _controlled(0x1D, 1784, 144)
    e.set("item.flag_0722", 0x82)
    e.set("queue.b1", 37)
    for t in range(45):
        e.step({"b"} if t < 4 else set())
        if e.get("mg.active") != 0:
            break
    assert e.get("mg.bank") == 11 and e.get("mg.arg") == 1
    # Continue through the session input path from this controlled-entry state.
    s = _session()
    s.engine = e
    st = e._mg21_state()
    meta = [(0x517, 0x51D, 0x518, 0x519), (0x51E, 0x524, 0x51F, 0x520),
            (0x525, 0x52B, 0x526, 0x527), (0x52C, 0x532, 0x52D, 0x52E)]
    shoot_wait = 0
    success = False
    for _ in range(6000):
        if e.get("mg.active") == 0:
            break
        if st.get("bank11", {}).get("phase") in ("success", "f004"):
            success = st["bank11"]["phase"] == "success"
            break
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
        acts = set()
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
    assert success
    for _ in range(900):
        if e.get("mg.active") == 0:
            break
        _step(s, set())
    assert int(e.get("mg.active")) == 0
    assert int(e.get("mg.result")) == 1
    assert int(e.get("scene.room_id")) == 0x2C
    assert int(e.get("player.world_x")) == 992
    assert int(e.get("player.screen_y")) == 160
    assert int(e.get("player.life_count")) == 2
