"""Phase 64-67: final gameplay/acceptance corrections and natural playthrough tests."""
from __future__ import annotations

import copy
import hashlib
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
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

IR_PATH = REPO / "release/game_ir_0_22_2/game_ir.json"
V0221_PATH = REPO / "release/game_ir_0_22_1/game_ir.json"
V0220_PATH = REPO / "release/game_ir/game_ir.json"
V0221_SHA = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"
V0220_SHA = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
IR_DATA = load_game_ir(IR_PATH).data
SCENES = {s["room_id"]: s for s in IR_DATA["scenes"] if "room_id" in s}


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _engine():
    return Engine(copy.deepcopy(IR_DATA), ResourceManager(IR_DATA, IR_PATH.parent))


def _controlled(rid, wx, sy):
    e = _engine()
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


def _s8(v):
    return v - 256 if v >= 128 else v


def test_additive_ir_v0222_preserves_history_and_corrects_animation_procedures():
    assert _sha(V0220_PATH) == V0220_SHA
    assert _sha(V0221_PATH) == V0221_SHA
    assert IR_DATA["ir_version"] == "0.22.2"
    ext = IR_DATA["extensions"]["phase64_67"]
    assert [c["id"] for c in ext["corrections"]] == ["CORR-64-01"]
    procs = IR_DATA["behaviors"]["procedures"]
    assert "player.mode" in json.dumps(procs["set_animation_state"]["steps"])
    # request_animation_state still filters arg 0/10 under nonzero mode
    assert "lit" in json.dumps(procs["request_animation_state"]["steps"])


def test_room0e_meter_trigger_collapses_and_respawns_like_rom():
    """ROM $AE0B trigger: $AA=1 -> animation finish remap to state 6 -> 7 ->
    death countdown -> shared F004 -> real world respawn (checkpoint/life/room)."""
    e = _controlled(0x0E, 1296, 184)
    e.set("scroll.pending", 0)
    triggered = None
    for t in range(60):
        e.step({"right"})
        if e.get("player.mode") != 0:
            triggered = t
            break
    assert triggered is not None and e.get("player.mode") == 1
    # advance ~20 ticks: animation_end transition remaps state 2 to state 6
    saw_state6 = False
    f004_started = False
    respawn = None
    for t in range(650):
        tr = e.step(set())
        if e.get("player.anim_state") == 6:
            saw_state6 = True
        for ev in tr.events:
            if ev.get("type") == "emit":
                if ev.get("event") == "f004.start":
                    f004_started = True
                elif ev.get("event") == "player.respawn":
                    respawn = ev.get("values")
        if respawn is not None:
            break
    assert saw_state6
    assert f004_started
    assert respawn is not None and respawn["lives_after"] == 1 and respawn["room_id"] == 0x0E
    for _ in range(20):
        e.step(set())
    assert e.get("scene.room_id") == 0x0E and e.get("player.life_count") == 1
    assert e.get("player.mode") == 0 and e.get("scene.loading") == 0


def test_room1d_archery_doorway_trigger_natural_input():
    """Room 0x1D $944A doorway: portcullis flag $82 + overlap + B-use scan sets
    world_x hi $FF / screen_y $0A -> top exit 0x7C; crossbow in inventory queue
    selects bank-11 arg 1 (real archery gameplay)."""
    e = _controlled(0x1D, 1784, 144)
    e.set("item.flag_0722", 0x82)
    e.set("queue.b1", 37)  # crossbow record 0x25
    fired = False
    for t in range(45):
        tr = e.step({"b"} if t < 4 else set())
        if any(ev.get("event") == "script.room1d_archery_doorway" for ev in tr.events if ev.get("type") == "emit"):
            fired = True
        if e.get("mg.active") != 0:
            break
    assert fired
    assert e.get("mg.active") == 1 and e.get("mg.bank") == 11 and e.get("mg.arg") == 1
    # Without the crossbow the same doorway passes arg 0 (non-scoring branch).
    e2 = _controlled(0x1D, 1784, 144)
    e2.set("item.flag_0722", 0x82)
    for t in range(45):
        e2.step({"b"} if t < 4 else set())
        if e2.get("mg.active") != 0:
            break
    assert e2.get("mg.active") == 1 and e2.get("mg.bank") == 11 and e2.get("mg.arg") == 0


def test_room1d_archery_doorway_requires_winch_flag():
    e = _controlled(0x1D, 1784, 144)
    e.set("item.flag_0722", 0x01)
    fired = False
    for t in range(45):
        tr = e.step({"b"} if t < 4 else set())
        if any(ev.get("event") == "script.room1d_archery_doorway" for ev in tr.events if ev.get("type") == "emit"):
            fired = True
        if e.get("mg.active") != 0:
            break
    assert not fired and e.get("mg.active") == 0


def test_bank11_archery_playable_to_success_with_ordinary_controller_input():
    e = _controlled(0x1D, 1784, 144)
    e.set("item.flag_0722", 0x82)
    e.set("queue.b1", 37)
    for t in range(45):
        e.step({"b"} if t < 4 else set())
        if e.get("mg.active") != 0:
            break
    assert e.get("mg.bank") == 11 and e.get("mg.arg") == 1
    st = e._mg21_state()
    meta = [(0x517, 0x51D, 0x518, 0x519), (0x51E, 0x524, 0x51F, 0x520),
            (0x525, 0x52B, 0x526, 0x527), (0x52C, 0x532, 0x52D, 0x52E)]
    shoot_wait = 0
    success = False
    for t in range(6000):
        if e.get("mg.active") == 0:
            break
        if st.get("bank11", {}).get("phase") in ("success", "f004"):
            success = st["bank11"]["phase"] == "success"
            break
        if st.get("bank11", {}).get("phase") != "play":
            e.step(set())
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
        e.step(acts)
    assert success
    assert any(ev.get("event") == "minigame.bank11.success" for ev in e.events
               if ev.get("type") == "emit") or st.get("bank11", {}).get("phase") == "success"


def test_existing_natural_route_still_replays_under_v0222():
    scen = json.loads((REPO / "output/semantic-model-v2/phase-32-35/scenarios/"
                       "natural_route_n1_0_to_0x2F.json").read_text(encoding="utf-8"))
    acts = {}
    for w in scen["windows"]:
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w.get("actions", []))
    session = Room0Session(str(IR_PATH), key_bindings={})
    ad = session.input_adapter
    rooms = [0]
    for t in range(1, 7421):
        for a in list(ad.held_actions()):
            ad.on_action_up(a, source="route")
        for a in acts.get(t, set()):
            ad.on_action_down(a, source="route")
        tr = session.step(ad.sample_actions())
        for ev in tr.events:
            if ev.get("type") == "emit" and ev.get("event") == "scene.room_loaded":
                rooms.append(int((ev.get("values") or {}).get("room", -1)))
    assert session.engine.get("scene.room_id") == 0x2F
    assert session.engine.get("score") == 186
    assert {0x00, 0x0E, 0x0D, 0x0F, 0x11, 0x2D, 0x2E, 0x2F} <= set(rooms)
