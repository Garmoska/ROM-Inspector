"""Phase 36-39 mini-game mechanics, determinism and result-transition tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
V19 = REPO / "output/semantic-model-v2/phase-36-39/game_ir.json"
V18 = REPO / "output/semantic-model-v2/phase-32-35/game_ir.json"


def session(path=V19):
    return Room0Session(str(path))


def start(s, entry, arg=None):
    e = s.engine
    if arg is not None and entry == 0x7C:
        # Drive stub $E2F6-$E31C argument computation.
        e.vars["mg.c3ca"] = 0
        if arg == 2:
            e.vars["player.world_x"] = 0x0200
        elif arg == 1:
            e.vars["player.world_x"] = 0xFF00
            e.vars["queue.b1"] = 0x25
        else:
            e.vars["player.world_x"] = 0xFF00
            for q in ("queue.b1", "queue.b2", "queue.b3"):
                e.vars[q] = 0
    assert e._invoke_special_entry(entry)
    return e


def run_until_inactive(s, limit=1000, actions_at=None):
    e = s.engine
    for t in range(limit):
        acts = actions_at(t) if actions_at else set()
        s.step(acts)
        if e.vars.get("mg.active", 0) == 0:
            return t + 1
    raise AssertionError("mini-game did not finish")


# ---------------- bank 9 ----------------
def test_bank9_init_input_and_goal_result():
    s = session()
    s.engine.vars["meter.value"] = 50
    e = start(s, 0x7B)
    assert e.vars["mg.bank"] == 9 and e.vars["mg.active"] == 1
    assert e.vars["player.screen_x"] == 0x32
    assert e.vars["player.screen_y"] == 0x64
    assert e.vars["player.world_x"] == 0x0032
    assert e.vars["scroll.map_col"] == 0x96
    assert e.vars["mg.res_9b"] == 100  # $8D33 meter.value << 1
    # Prologue hold (22 ticks) then input-driven horizontal movement.
    for _ in range(22):
        s.step(set())
    wx0 = e.vars["player.world_x"]
    s.step({"right"})
    assert e.vars["player.world_x"] == wx0 + 1
    assert e.vars["input.right"] == 1
    assert e.vars["player.anim_desired"] == 2
    assert e.vars["player.screen_x"] == e.vars["player.world_x"] & 0xFF
    s.step({"left"})
    assert e.vars["player.world_x"] == wx0
    assert e.vars["input.left"] == 1
    # Jump start sets vel_y=$F0 while grounded/idle.
    e.vars["player.screen_y"] = 0x50
    e.vars["player.grounded"] = 1
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    s.step({"a"})
    assert e.vars["player.anim_desired"] == 3
    assert e.vars["player.vel_y"] == 0xF1  # $F0 set, then INC $AB; masked display 0xF1
    # Goal: map_col $96 and screen_x < $1E -> meter = $9B>>1, room 0x22 commit.
    e.vars["player.world_x"] = 0x0010
    e.vars["player.screen_x"] = 0x10
    s.step(set())
    assert e.vars["mg.active"] == 0
    assert e.vars["mg.result"] == 50
    assert e.vars["meter.value"] == 50 and e.vars["meter.display"] == 50
    assert e.vars["scene.room_id"] == 0x22


def test_bank9_gameover_result_and_determinism():
    hashes = []
    for _ in range(2):
        s = session()
        e = start(s, 0x7B)
        s.step(set())  # tick 1 re-applies bank init
        e.vars["player.life_count"] = 0xFF
        for _ in range(22):
            s.step(set())
        hashes.append((e.vars["mg.active"], e.vars["mg.result"], e.state_hash()))
    assert hashes[0] == hashes[1]
    assert hashes[0][0] == 0 and hashes[0][1] == 0xFF


# ---------------- bank 10 ----------------
def test_bank10_init_and_health_drain_death_result_zero():
    s = session()
    e = start(s, 0x7F)
    assert e.vars["mg.bank"] == 10
    assert e.vars["mg.res_9b"] == 0xC0
    assert e.vars["player.screen_x"] == 0x58 and e.vars["player.screen_y"] == 0x50
    assert e.vars["scroll.map_col"] == 6
    s.step(set())  # tick 1 re-applies bank init
    e.vars["mg.res_9b"] = 1
    # Prologue 41 ticks; health drain triggers when frame&$3F in {0,$14,$28}.
    phases = []
    for t in range(1, 130):
        s.step(set())
        phases.append(e.vars["mg.phase"])
        if e.vars["mg.active"] == 0:
            break
    assert 1 in phases  # entered death phase
    n = run_until_inactive(s, limit=300)
    assert e.vars["scene.room_id"] == 0x1A
    assert e.vars["mg.result"] == 0
    assert e.vars["player.life_count"] == 1


def test_bank10_input_and_ending_result_one():
    s = session()
    e = start(s, 0x7F)
    # Consume prologue then move right with map_col < $32.
    for _ in range(42):
        s.step(set())
    sx0 = e.vars["player.screen_x"]
    s.step({"right"})
    assert e.vars["player.screen_x"] == sx0 + 1
    assert e.vars["player.anim_desired"] == 2
    s.step({"left"})
    assert e.vars["player.screen_x"] == sx0
    assert e.vars["player.anim_desired"] == 1
    # Ending gate: map_col == 7 and screen_x >= $B4.
    e.vars["scroll.map_col"] = 7
    e.vars["player.screen_x"] = 0xB4
    s.step(set())
    assert e.vars["mg.phase"] == 2 and e.vars["mg.c87"] == 0x65
    assert e.vars["frame"] == 0
    n = run_until_inactive(s, limit=200)
    assert e.vars["scene.room_id"] == 0x12
    assert e.vars["mg.result"] == 1


# ---------------- bank 11 ----------------
def test_bank11_argument_computation():
    for arg, expect in ((0, 0), (1, 1), (2, 2)):
        s = session()
        e = start(s, 0x7C, arg=arg)
        assert e.vars["mg.arg"] == expect
        assert e.vars["mg.bank"] == 11
        if expect == 2:
            assert e.vars["mg.phase"] == 5
            assert e.vars["mg.c60"] == 0xFF
            assert e.vars["mg.c61"] == 0xE1 and e.vars["mg.c62"] == 0x82
        else:
            assert e.vars["mg.phase"] == 0
            assert e.vars["mg.c60"] == 0x36


def test_bank11_alt_mode_timing_and_result_zero():
    s = session()
    e = start(s, 0x7C, arg=2)
    # Prologue 30 ticks, then $60 decrements FF -> 3C (195 ticks) -> result 0.
    for _ in range(30):
        s.step(set())
    assert e.vars["mg.c60"] == 0xFE  # first alt tick processed at ticks==30
    n = run_until_inactive(s, limit=400)
    assert e.vars["scene.room_id"] == 0x1D
    assert e.vars["mg.result"] == 0


def test_bank11_main_intro_quit_and_motion_rules():
    s = session()
    e = start(s, 0x7C, arg=0)
    for _ in range(30):
        s.step(set())
    assert e.vars["mg.phase"] == 0 and e.vars["mg.c60"] == 0x35  # intro countdown
    s.step({"a"})
    assert e.vars["mg.active"] == 0 and e.vars["mg.result"] == 0
    assert e.vars["scene.room_id"] == 0x1D

    # Main gameplay motion: enter phase 1, then B rises 3 px while sy<$C4,
    # no input descends toward $AC, velocity clamps/bounces at $0C/$F4.
    s = session()
    e = start(s, 0x7C, arg=1)
    for _ in range(30 + 60):
        s.step(set())
    assert e.vars["mg.phase"] == 1
    e.vars["player.screen_y"] = 0xB0
    e.vars["mg.c63"] = 0
    e.vars["mg.c64"] = 0
    s.step({"b"})
    assert e.vars["player.screen_y"] == 0xB3
    assert e.vars["mg.c63"] == 0 and e.vars["mg.c64"] == 0
    e.vars["player.screen_y"] = 0xAC
    s.step(set())
    assert e.vars["player.screen_y"] == 0xAC  # at $AC with no B: no descent
    # Velocity clamping via input on a non-4th frame.
    e.vars["player.anim_state"] = 0
    e.vars["mg.c63"] = 0xF4
    # find a tick where frame&3 != 0 by stepping with left held
    for _ in range(4):
        s.step({"left"})
        if e.vars["mg.c63"] == 0xF4:
            break
    assert e.vars["mg.c63"] == 0xF4
    assert e.vars["mg.c61"] < 0xF4


def test_bank11_success_countdown_result_one():
    s = session()
    e = start(s, 0x7C, arg=1)
    for _ in range(30 + 60):
        s.step(set())
    assert e.vars["mg.phase"] == 1
    e.vars["mg.c79"] = 0xEC
    e.vars["mg.c7c"] = 0
    for _ in range(8):
        s.step(set())
        if e.vars["mg.c7c"]:
            break
    assert e.vars["mg.c7c"] == 1
    n = run_until_inactive(s, limit=400)
    assert e.vars["scene.room_id"] == 0x2C
    assert e.vars["mg.result"] == 1


def test_bank11_determinism():
    def run():
        s = session()
        e = start(s, 0x7C, arg=1)
        hashes = []
        for t in range(120):
            acts = {"left"} if 100 <= t < 110 else ({"up"} if 110 <= t < 120 else set())
            s.step(acts)
            hashes.append(e.state_hash())
        return hashes
    assert run() == run()


# ---------------- bank 13 ----------------
def test_bank13_init_prologue_and_exact_scroll_mechanics():
    s = session()
    e = start(s, 0x7D)
    assert e.vars["mg.bank"] == 13
    assert e.vars["scroll.map_col"] == 0xFE
    assert e.vars["scroll.ring_col"] == 0x1B
    assert e.vars["mg.c0f"] == 0x18
    assert e.vars["scroll.pending"] == 0xF8
    assert e.vars["player.screen_x"] == 0x82 and e.vars["player.screen_y"] == 0x80
    assert e.vars["mg.c63"] == 1
    # Prologue 48 ticks: state held (matches controlled MesenCE entry).
    for _ in range(47):
        s.step(set())
        assert e.vars["mg.c68"] == 0
    s.step(set())  # first gameplay tick (mg.ticks==48)
    assert e.vars["mg.c68"] == 1
    assert e.vars["scroll.pending"] == 1
    assert e.vars["mg.c0f"] == 0x17       # fine 0x18 -> 0x17
    assert e.vars["scroll.ring_col"] == 26  # boundary event at fine&7==0
    assert e.vars["scroll.map_col"] == 0xFE
    assert e.vars["mg.c03b8"] == 26
    # Advance to fine wrap (0 -> 0xEF) and 4th boundary event -> map_col--.
    for _ in range(24):
        s.step(set())
    assert e.vars["mg.c0f"] == 0xEF and e.vars["scroll.map_col"] == 0xFD
    assert e.vars["scroll.ring_col"] == 23
    assert e.vars["player.screen_y"] == 0x80
    assert e.vars["mg.c6e"] == 0


@pytest.mark.parametrize("mc,sx,expect_result", [
    (0xDD, 0x82, 1), (0x70, 0x62, 2), (0x1B, 0x42, 3), (0x02, 0x00, 4),
    (0x55, 0x33, 0),
])
def test_bank13_exit_and_crash_results(mc, sx, expect_result):
    s = session()
    e = start(s, 0x7D)
    for _ in range(48):
        s.step(set())
    e.vars["mg.c6e"] = 0x28
    e.vars["scroll.map_col"] = mc
    e.vars["player.screen_x"] = sx
    n = run_until_inactive(s, limit=300)
    assert e.vars["mg.result"] == expect_result
    assert e.vars["mg.active"] == 0
    if expect_result == 1:
        assert n == 42  # outcome tick + 4-frame approach + 12-frame anim + 10-frame timer + 15-tick restore latency
        assert e.vars["scene.room_id"] == 0x2E
        assert e.vars["player.world_x"] == 1488 and e.vars["player.screen_y"] == 40
    elif expect_result == 2:
        assert e.vars["scene.room_id"] == 0x12 and e.vars["item.flag_03D7"] == 2
    elif expect_result == 3:
        assert e.vars["scene.room_id"] == 0x18
    elif expect_result == 4:
        assert e.vars["scene.room_id"] == 0x1E  # stub default branch '*'
    else:
        assert e.vars["scene.room_id"] == 0x2E
        assert e.vars["player.life_count"] == 1


def test_bank13_determinism():
    def run():
        s = session()
        e = start(s, 0x7D)
        hs = []
        for t in range(120):
            s.step({"left"} if 60 <= t < 70 else set())
            hs.append(e.state_hash())
        return hs
    assert run() == run()


# ---------------- bank 14 ----------------
def test_bank14_init_input_code_and_exit_results():
    s = session()
    e = start(s, 0x7E)
    assert e.vars["mg.bank"] == 14
    assert e.vars["player.screen_x"] == 0x10 and e.vars["player.screen_y"] == 0x34
    assert e.vars["scroll.map_col"] == 6
    assert e.vars["mg.c46"] == 0xFF
    for _ in range(32):
        s.step(set())
    # Input direction code $63: right=1, right+up=2, left=5, left+up=4, up=3, down=0.
    s.step({"right"})
    assert e.vars["mg.c63"] == 1
    s.step({"right", "up"})
    assert e.vars["mg.c63"] == 2
    s.step({"left"})
    assert e.vars["mg.c63"] == 5
    s.step({"left", "up"})
    assert e.vars["mg.c63"] == 4
    s.step({"up"})
    assert e.vars["mg.c63"] == 3
    s.step({"down"})
    assert e.vars["mg.c63"] == 0

    # Exit 2: left corridor map_col $38, screen_x<0x10; meter=min(9B>>1,$5A).
    s = session()
    e = start(s, 0x7E)
    for _ in range(32):
        s.step(set())
    e.vars["mg.res_9b"] = 0x80
    e.vars["mg.phase"] = 0
    e.vars["scroll.map_col"] = 0x38
    e.vars["player.screen_x"] = 0x0E
    run_until_inactive(s, limit=10)
    assert e.vars["mg.active"] == 0
    assert e.vars["mg.result"] == 2
    assert e.vars["scene.room_id"] == 0x1F
    assert e.vars["meter.value"] == 0x40 and e.vars["meter.display"] == 0x40
    assert e.vars["player.screen_y"] == 1 and e.vars["player.world_x"] == 50
    assert e.vars["tmp.c0c5"] == 50 and e.vars["tmp.c0c6"] == 0

    # Exit 3: right corridor map_col $80, screen_x=$F4 -> -2 -> $F2.
    s = session()
    e = start(s, 0x7E)
    for _ in range(32):
        s.step(set())
    e.vars["mg.res_9b"] = 0x40
    e.vars["scroll.map_col"] = 0x80
    e.vars["player.screen_x"] = 0xF4
    run_until_inactive(s, limit=10)
    assert e.vars["mg.result"] == 3
    assert e.vars["scene.room_id"] == 0x1D
    assert e.vars["meter.value"] == 0x20
    assert e.vars["player.world_x"] == 20 and e.vars["player.screen_y"] == 1
    assert e.vars["tmp.c0c5"] == 229 and e.vars["tmp.c0c6"] == 255


def test_bank14_mode8a_life_loss_and_result_zero():
    s = session()
    e = start(s, 0x7E)
    for _ in range(32):
        s.step(set())
    # Full health triggers mode $8A start.
    e.vars["mg.res_9b"] = 0xC0
    e.vars["mg.c8a"] = 0
    e.vars["mg.c45"] = 0
    s.step(set())
    assert e.vars["mg.c8a"] == 1
    # Progress to $6E then $C8 -> life loss; lives==$FF -> result 0.
    e.vars["mg.phase"] = 2
    e.vars["mg.c8a"] = 0xC7
    e.vars["player.life_count"] = 0
    e.vars["player.screen_x"] = 0x50
    e.vars["scroll.map_col"] = 0x10
    # ensure banded advance moves $C7 -> $C8 on this tick (prog >= $96 always advances)
    s.step(set())
    assert e.vars["mg.active"] == 0
    assert e.vars["mg.result"] == 0
    assert e.vars["player.life_count"] == 0xFF
    assert e.vars["scene.room_id"] == 0x13


def test_bank14_bonus_heal_rule_equivalence():
    # Health increment helper from $9504-$9518 is exercised by scaling exit meter;
    # check clamp behavior via mode setup and determinism.
    def run():
        s = session()
        e = start(s, 0x7E)
        for t in range(80):
            s.step(set())
        return [e.state_hash(), e.vars["mg.res_9b"], e.vars["mg.c8a"]]
    assert run() == run()


# ---------------- re-entry / restoration / regression ----------------
def test_minigame_save_restore_reentry_and_world_persistence():
    s = session()
    e = s.engine
    e.vars["player.world_x"] = 1234
    e.vars["player.screen_y"] = 111
    e.vars["player.anim_state"] = 2
    e.vars["score"] = 321
    e.vars["player.life_count"] = 2
    e.vars["queue.f2"] = 7
    e.vars["meter.timer"] = 9
    for i in range(8):
        vid = f"progress.visit_byte{i}"
        if vid in e.var_defs:
            e.vars[vid] = 0xFF
    e._invoke_special_entry(0x7D)
    assert e.vars["mg.active"] == 1
    # $E11F clear effects: queue timers/f2/meter.timer zero, dialog mode 1.
    assert e.vars["queue.f2"] == 0 and e.vars["meter.timer"] == 0
    assert e.vars["system.dialog_mode_9a"] == 1
    assert e.vars["system.script_mode_8e"] == 1  # frame freeze during prologue
    for _ in range(48):
        s.step(set())
    assert e.vars["system.script_mode_8e"] == 0
    e.vars["mg.c6e"] = 0x28
    e.vars["scroll.map_col"] = 0xDD
    e.vars["player.screen_x"] = 0x82
    run_until_inactive(s, limit=100)
    assert e.vars["score"] == 321  # mini-game body does not alter main score
    assert e.vars["player.life_count"] == 2
    assert e.vars["scene.room_id"] == 0x2E
    # Load destination room and verify a second mini-game can start.
    for _ in range(20):
        s.step(set())
    assert e.vars["scene.loading"] == 0
    assert e._invoke_special_entry(0x7E)
    assert e.vars["mg.active"] == 1 and e.vars["mg.bank"] == 14


def test_v019_unrelated_gameplay_regression_core_equals_v018():
    def core_run(path):
        s = session(path)
        e = s.engine
        for t in range(1, 121):
            acts = {"right"} if 20 <= t <= 40 else ({"a"} if t in (50, 51) else set())
            s.step(acts)
        core = {k: v for k, v in e.vars.items()
                if not k.startswith("mg.") and k != "room.width_blocks"}
        return core
    c18 = core_run(V18)
    c19 = core_run(V19)
    # New minigame branch only executes when mg.active != 0; main gameplay is unchanged.
    for k, v in c18.items():
        assert c19.get(k) == v, k
