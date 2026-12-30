"""Phase 36-39 special-entry (0x32/0x33/0x7A-0x7F) integration tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
V19 = REPO / "output/semantic-model-v2/phase-36-39/game_ir.json"
IR = json.loads(V19.read_text(encoding="utf-8"))
SE = IR["extensions"]["phase32_35"]["special_entries"]
MG = IR["extensions"]["phase36_39"]["minigames"]
SPECIAL_TO_BANK = {"0x7B": 9, "0x7C": 11, "0x7D": 13, "0x7E": 14, "0x7F": 10}


def session():
    return Room0Session(str(V19))


def test_all_eight_special_entries_declared_and_dispatched():
    assert set(SE) >= {"0x32", "0x33", "0x7A", "0x7B", "0x7C", "0x7D", "0x7E", "0x7F"}
    assert set(SPECIAL_TO_BANK) == {"0x7B", "0x7C", "0x7D", "0x7E", "0x7F"}
    for e in (0x7B, 0x7C, 0x7D, 0x7E, 0x7F):
        cfg = MG[str(SPECIAL_TO_BANK[f"0x{e:02X}"])]
        assert cfg["special_entry"] == f"0x{e:02X}"


def test_special_32_and_33_and_7a_behaviour():
    # 0x32 rewrite: sy<$32, wx hi=0, wx lo<$C0 -> lo=$C0, room 0x18.
    s = session(); e = s.engine
    e.vars["player.world_x"] = 0x0010
    e.vars["player.screen_y"] = 0x20
    assert e._invoke_special_entry(0x32)
    assert e.vars["scene.room_id"] == 0x18
    assert e.vars["player.world_x"] == 0x00C0
    # 0x33: sets flag_03D7=0, wx=$00A2, sy=$40, spawn adjust 1, room 0x2E.
    s = session(); e = s.engine
    e.vars["item.flag_03D7"] = 9
    assert e._invoke_special_entry(0x33)
    assert (e.vars["scene.room_id"], e.vars["player.world_x"], e.vars["player.screen_y"]) == (0x2E, 0xA2, 0x40)
    assert e.vars["item.flag_03D7"] == 0
    assert e.vars["loader.spawn_adjust_flag"] == 1
    # 0x7A checkpoint respawn restores room/$88 and screen_y/$89.
    s = session(); e = s.engine
    e.vars["checkpoint.room_0088"] = 0x0E
    e.vars["checkpoint.y_0089"] = 0x44
    e.vars["player.world_x"] = 777
    assert e._invoke_special_entry(0x7A)
    assert e.vars["scene.room_id"] == 0x0E
    assert e.vars["player.screen_y"] == 0x44
    assert e.vars["player.world_x"] == 777
    assert e.vars["loader.spawn_adjust_flag"] == 1


@pytest.mark.parametrize("entry,expect_bank", sorted(SPECIAL_TO_BANK.items()))
def test_minigame_special_entries_start_body_not_default_branch(entry, expect_bank):
    s = session(); e = s.engine
    assert e._invoke_special_entry(int(entry, 16))
    assert e.vars["mg.active"] == 1
    assert e.vars["mg.bank"] == expect_bank
    assert e.vars["mg.entry"] == int(entry, 16)
    assert all(ev.get("event") != "special_entry.unresolved_minigame" for ev in e.events)
    # No room commit until the body finishes: room id follows the special target id
    # only from the first body tick.
    for _ in range(1):
        s.step(set())
    assert e.vars["scene.room_id"] == int(entry, 16)


def test_result_paths_all_entries_and_effects():
    # 0x7B fixed target (result ignored)
    s = session(); e = s.engine
    e._invoke_special_entry(0x7B)
    e._mg_finish(0)
    assert e.vars["scene.room_id"] == 0x22
    assert (e.vars["player.world_x"], e.vars["player.screen_y"]) == (1046, 176)

    # 0x7C result 0 -> 0x1D, nonzero -> 0x2C
    for res, room, wx, sy in ((0, 0x1D, 1784, 144), (1, 0x2C, 992, 160), (2, 0x2C, 992, 160)):
        s = session(); e = s.engine
        e._invoke_special_entry(0x7C)
        e._mg_finish(res)
        assert (e.vars["scene.room_id"], e.vars["player.world_x"], e.vars["player.screen_y"]) == (room, wx, sy)

    # 0x7D results 0/1/2/3/4 (4 uses default '*')
    paths = {0: (0x2E, 162, 64), 1: (0x2E, 1488, 40), 2: (0x12, 2832, 96),
             3: (0x18, 2028, 120), 4: (0x1E, 16, 29)}
    for res, (room, wx, sy) in paths.items():
        s = session(); e = s.engine
        e._invoke_special_entry(0x7D)
        e._mg_finish(res)
        assert (e.vars["scene.room_id"], e.vars["player.world_x"], e.vars["player.screen_y"]) == (room, wx, sy)
        if res == 2:
            assert e.vars["item.flag_03D7"] == 2
        if res == 1:
            assert e.vars["player.anim_desired"] == 3
        if res == 4:
            assert e.vars["accel"] == 30 and e.vars["dir.request"] == 1 and e.vars["dir.active"] == 1
            assert e.vars["player.grounded"] == 0 and e.vars["player.anim_desired"] == 5

    # 0x7E results 2/3/* effects
    for res, room, wx, sy, c5, c6 in (
        (2, 0x1F, 50, 1, 50, 0), (3, 0x1D, 20, 1, 229, 255), (0, 0x13, 400, 80, None, None),
        (1, 0x13, 400, 80, None, None),
    ):
        s = session(); e = s.engine
        e._invoke_special_entry(0x7E)
        e._mg_finish(res)
        assert (e.vars["scene.room_id"], e.vars["player.world_x"], e.vars["player.screen_y"]) == (room, wx, sy)
        if c5 is not None:
            assert e.vars["tmp.c0c5"] == c5 and e.vars["tmp.c0c6"] == c6

    # 0x7F result 0 -> 0x1A; nonzero -> 0x12
    for res, room, wx, sy in ((0, 0x1A, 1140, 80), (1, 0x12, 790, 128), (2, 0x12, 790, 128)):
        s = session(); e = s.engine
        e._invoke_special_entry(0x7F)
        e._mg_finish(res)
        assert (e.vars["scene.room_id"], e.vars["player.world_x"], e.vars["player.screen_y"]) == (room, wx, sy)


def test_result_dispatch_emits_resolved_event_and_loads_destination():
    s = session(); e = s.engine
    e._invoke_special_entry(0x7D)
    e._mg_finish(1)
    evs = [ev for ev in e.events if ev.get("event") in ("scene.special_entry", "special_entry.unresolved_minigame")]
    assert evs and evs[-1]["event"] == "scene.special_entry"
    assert evs[-1]["values"]["entry"] == 0x7D and evs[-1]["values"]["result"] == 1
    assert evs[-1]["values"]["result_unresolved"] == 0
    for _ in range(30):
        s.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    assert e.vars["scene.room_id"] == 0x2E


def test_world_state_preserved_across_minigame_and_restart():
    s = session(); e = s.engine
    # Populate world inventory/score/flags before entering a mini-game.
    e.vars["score"] = 250
    e.vars["player.life_count"] = 2
    e.vars["item.flag_03D7"] = 1
    for i in range(8):
        vid = f"progress.visit_byte{i}"
        if vid in e.var_defs:
            e.vars[vid] = 0xFF
    e.vars["player.world_x"] = 500
    e.vars["player.screen_y"] = 120
    e.vars["player.anim_state"] = 0
    e._invoke_special_entry(0x7F)
    for _ in range(42):
        s.step(set())
    # Health drain path to result 0 via injected health.
    e.vars["mg.res_9b"] = 1
    for _ in range(200):
        s.step(set())
        if e.vars["mg.active"] == 0:
            break
    assert e.vars["mg.active"] == 0 and e.vars["mg.result"] == 0
    assert e.vars["item.flag_03D7"] == 1
    # ROM bank-10 death sequence calls $D365 (life decrement) before returning result 0.
    assert e.vars["player.life_count"] == 1
    # Score preserved apart from deterministic first-visit/meter rules: no minigame body writes.
    assert e.vars["score"] == 250
    # Restart/re-entry: load destination and start another mini-game.
    for _ in range(30):
        s.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    assert e.vars["scene.room_id"] == 0x1A
    assert e._invoke_special_entry(0x7E)
    assert e.vars["mg.active"] == 1 and e.vars["mg.bank"] == 14
