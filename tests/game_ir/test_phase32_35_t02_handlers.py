"""Phase 32-35 T02 handler 1/4/7/11 runtime tests (controlled-entry engine tests)."""
from __future__ import annotations
import json
from pathlib import Path
from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
IR = PKG / "game_ir.json"
IR_DATA = json.loads(IR.read_text(encoding="utf-8"))
SCENES = {s["room_id"]: s for s in IR_DATA["scenes"] if "room_id" in s}


def controlled_entry(rid: int, wx: int = 128, sy: int = 176) -> Room0Session:
    s = Room0Session(str(IR))
    e = s.engine
    scene = SCENES[rid]
    e.scene = scene
    e.vars["scene.room_id"] = rid
    e.vars["scene.loading"] = 1
    e.vars["scene.room_ready"] = 0
    e.vars["scene.load_ticks_left"] = 14
    e.vars["loader.short_load"] = 0
    e.vars["loader.exit_load"] = 0
    e.vars["loader.exit_resume"] = 0
    e.vars["loader.spawn_adjust_flag"] = 1
    e.vars["player.world_x"] = wx
    e.vars["player.screen_y"] = sy
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["player.lock"] = 0
    e.vars["queue.f2"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    return s


def set_left(e, left: int) -> None:
    fine = left % 8; x8 = left // 8; ring = x8 % 4; mapc = (x8 // 4) + 8
    e.vars["scroll.pending"] = 0
    e.vars["scroll.map_col"] = mapc & 0xFF
    e.vars["scroll.ring_col"] = ring
    e.vars["scroll.fine"] = fine
    e.vars["scroll.left_x"] = left & 0xFF
    e.vars["scroll.left_x_hi"] = (left >> 8) & 0xFF


def test_handler7_trigger_ride_and_determinism():
    def run():
        s = controlled_entry(0x0B, wx=1194, sy=184)
        e = s.engine
        h = next(h for h in SCENES[0x0B]["script_handlers"] if h["kind"] == "falling_object_h7")
        set_left(e, 1064)
        e.vars["player.world_x"] = 1194
        e.vars["player.world_x_prev"] = 1194
        e.vars["player.screen_y"] = 184
        e.vars["player.screen_y_prev"] = 184
        e.vars["player.anim_state"] = 0
        e.vars["player.anim_index"] = 0
        e.vars["t02.state_04ED"] = 0
        e.step(set())  # visible -> state initialises to table state_init=180
        assert int(e.vars["t02.state_04ED"]) == 180
        set_left(e, 1066)
        e.vars["player.world_x"] = 1196
        e.vars["player.world_x_prev"] = 1196
        e.vars["player.screen_y"] = 184
        e.vars["player.screen_y_prev"] = 184
        e.vars["player.anim_state"] = 0
        e.vars["player.anim_index"] = 0
        e.step(set())  # proximity + overlap -> trigger
        trig = {k: int(e.vars[k]) for k in ("player.world_x", "player.screen_y", "player.anim_state",
                                            "t02.state_04ED", "player.mode", "meter.value", "meter.display")}
        # Ride state for one tick (camera kept consistent so proximity remains true).
        set_left(e, 1068)
        e.step(set())
        ride = {k: int(e.vars[k]) for k in ("player.world_x", "player.screen_y", "player.anim_state",
                                            "t02.state_04ED", "player.mode", "meter.display")}
        return trig, ride, e.state_hash()
    t1, r1, h1 = run()
    t2, r2, h2 = run()
    assert t1 == t2 and r1 == r2 and h1 == h2
    assert t1 == {"player.world_x": 1196, "player.screen_y": 180, "player.anim_state": 9,
                  "t02.state_04ED": 160, "player.mode": 1, "meter.value": 95, "meter.display": 1}
    assert r1 == {"player.world_x": 1204, "player.screen_y": 179, "player.anim_state": 9,
                  "t02.state_04ED": 159, "player.mode": 2, "meter.display": 2}


def test_handler7_visibility_skip_when_far():
    s = controlled_entry(0x0B)
    e = s.engine
    h = next(h for h in SCENES[0x0B]["script_handlers"] if h["kind"] == "falling_object_h7")
    set_left(e, 0)
    e.vars["t02.state_04ED"] = 77
    e.step(set())
    assert int(e.vars["t02.state_04ED"]) == 77  # high byte of table wx-left != 0 -> skipped


def test_handler1_oscillating_object_state_and_movement():
    s = controlled_entry(0x1D)
    e = s.engine
    h = next(h for h in SCENES[0x1D]["script_handlers"] if h["kind"] == "oscillating_object_h1")
    yvar, dvar = h["state_y_var"], h["state_dir_var"]
    e.vars[yvar] = 45
    e.vars[dvar] = 0
    changed = False
    for _ in range(260):
        set_left(e, 425)
        e.step(set())
        if int(e.vars[yvar]) != 45 or int(e.vars[dvar]) != 0:
            changed = True
            break
    assert changed, "handler 1 never moved under deterministic RNG sequence"


def test_handler4_init_wander_clamps_and_determinism():
    def run():
        s = controlled_entry(0x25)
        e = s.engine
        h = next(h for h in SCENES[0x25]["script_handlers"] if h["kind"] == "wandering_object_h4")
        assert any(i.get("init_kind") == "wandering_object_h4_init" for i in SCENES[0x25]["load"]["t02_init_handlers"])
        e.vars[h["state_x_lo_var"]] = 0x29
        e.vars[h["state_x_hi_var"]] = 0
        e.vars[h["state_y_var"]] = 0x70
        e.vars[h["state_phase_var"]] = 0
        xs = []
        for _ in range(12):
            e.step(set())
            xs.append((int(e.vars[h["state_x_lo_var"]]) | (int(e.vars[h["state_x_hi_var"]]) << 8),
                       int(e.vars[h["state_y_var"]]), int(e.vars[h["state_phase_var"]])))
        return xs, e.state_hash()
    a, h1 = run(); b, h2 = run()
    assert a == b and h1 == h2
    assert len({x[0] for x in a}) > 1 or len({x[2] for x in a}) > 1
    assert all(0x29 <= x[0] <= 0x01D2 for x in a)


def test_handler11_movement_and_visibility():
    s = controlled_entry(0x1B)
    e = s.engine
    h = next(h for h in SCENES[0x1B]["script_handlers"] if h["kind"] == "moving_object_h11")
    set_left(e, 395 - 64)
    xlo, xhi, d, tmr = (h["state_x_lo_var"], h["state_x_hi_var"], h["state_dir_var"], h["state_timer_var"])
    e.vars[xlo] = int(e.vars[xlo]); e.vars[xhi] = int(e.vars[xhi])
    states = []
    for _ in range(8):
        set_left(e, 395 - 64)
        e.step(set())
        states.append((int(e.vars[xlo]) | (int(e.vars[xhi]) << 8), int(e.vars[d]), int(e.vars[tmr])))
    assert len({x[0] for x in states}) > 1 or len({x[2] for x in states}) > 1
    # far-away camera hides object: timer does not advance while player high byte is far.
    e.vars["player.world_x"] = 0x2000
    t0 = int(e.vars[tmr]); e.step(set()); assert int(e.vars[tmr]) == t0
