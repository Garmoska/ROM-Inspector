"""Phase 28-31 runtime integration, transitions, persistence and deterministic gameplay tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_ir.presentation import Room0Session

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
IR17 = PKG / "game_ir.json"
EV = PKG / "evidence"


def controlled_entry(sess: Room0Session, rid: int, *, world_x: int = 128) -> None:
    """Controlled-entry state injection using the engine's own load path (not natural gameplay)."""
    e = sess.engine
    scene = next(s for s in sess.ir_data["scenes"] if int(s.get("room_id", -1)) == rid)
    e.scene = scene
    e.vars["scene.room_id"] = rid
    e.vars["scene.loading"] = 1
    e.vars["scene.room_ready"] = 0
    e.vars["scene.load_ticks_left"] = 14
    e.vars["loader.short_load"] = 0
    e.vars["loader.exit_load"] = 0
    e.vars["loader.exit_resume"] = 0
    e.vars["loader.spawn_adjust_flag"] = 1
    e.vars["player.world_x"] = world_x
    e.vars["player.screen_y"] = 176
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["player.lock"] = 0
    e.vars["queue.f2"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1


def _exit_to(sess: Room0Session, side: str, world_x: int, expect_room: int) -> None:
    e = sess.engine
    e.vars["scene.loading"] = 0
    e.vars["player.world_x"] = world_x
    e.vars["player.screen_y"] = 0x04 if side == "top" else 0xC4
    e.vars["player.anim_state"] = 0
    e.vars["player.grounded"] = 1
    e.vars["player.vel_y"] = 0
    e.vars["player.lock"] = 0
    for _ in range(8):
        e.step(set())
        if int(e.vars["scene.room_id"]) == expect_room and e.vars["scene.loading"] != 0:
            break
    assert int(e.vars["scene.room_id"]) == expect_room, (side, world_x, e.vars["scene.room_id"])
    for _ in range(25):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["player.lock"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1


def test_natural_regression_and_transition_evidence():
    nat = json.loads((EV / "natural_regression.json").read_text(encoding="utf-8"))
    assert nat["pass"] is True
    assert nat["state_mismatch_count"] == 0
    assert nat["event_count_mismatch_count"] == 0
    assert nat["events_hash_equal"] is True
    assert nat["presentation_mismatch_ticks"] == []
    assert nat["final_state"]["scene.room_id"] == 47 and nat["ticks"] == 7420
    tr = json.loads((EV / "transition_validation.json").read_text(encoding="utf-8"))
    assert tr["exit_list_total"] == tr["exit_list_pass"] == 67
    assert tr["scripted_total"] == tr["scripted_pass"] == 31
    assert "controlled_entry" in tr["classification"]
    play = json.loads((EV / "playability_validation.json").read_text(encoding="utf-8"))
    assert play["deterministic_rooms"] == 42
    assert all(r["error"] is None for r in play["rows"])


def test_multi_room_exit_chain_controlled_entry_and_restart():
    def run_chain() -> tuple[list[int], str]:
        s = Room0Session(str(IR17))
        controlled_entry(s, 0x0A)
        visited = [int(s.engine.vars["scene.room_id"])]
        _exit_to(s, "bottom", s.engine.vars["player.world_x"] or 64, 0x0B)
        visited.append(int(s.engine.vars["scene.room_id"]))
        _exit_to(s, "bottom", 64, 0x0C)
        visited.append(int(s.engine.vars["scene.room_id"]))
        _exit_to(s, "bottom", 64, 0x0D)
        visited.append(int(s.engine.vars["scene.room_id"]))
        _exit_to(s, "bottom", 64, 0x0E)
        visited.append(int(s.engine.vars["scene.room_id"]))
        return visited, s.state_hash()

    v1, h1 = run_chain()
    v2, h2 = run_chain()
    assert v1 == [0x0A, 0x0B, 0x0C, 0x0D, 0x0E]
    assert v2 == v1 and h1 == h2
    # room re-entry / restart: fresh session starts at room 0 deterministic tick-0 hash
    a = Room0Session(str(IR17)); b = Room0Session(str(IR17))
    assert a.state_hash() == b.state_hash() and a.presentation_state_hash() == b.presentation_state_hash()
    a.restart(); b.restart()
    assert a.engine.vars == b.engine.vars and a.engine.tick == 0


def test_item_pickup_persistence_route_controlled_entry():
    s = Room0Session(str(IR17))
    controlled_entry(s, 2)
    e = s.engine
    # load initialised display slots from compact records (record 13 placed at world_x 110, y 158)
    tagged = [e.vars[f"item_display.slot{k}.record"] for k in range(10)]
    assert 13 in tagged
    e.vars["player.world_x"] = 110
    e.vars["player.screen_y"] = 166
    e.vars["player.anim_state"] = 0x11
    e.vars["player.anim_index"] = 0
    for _ in range(30):
        e.step(set())
        if e.vars["t13.record_13_active"] == 0:
            break
    assert e.vars["t13.record_13_active"] == 0
    assert 13 in [e.vars[f"queue.b{i}"] for i in range(4)]
    # let the inventory queue animation settle
    for _ in range(200):
        if e.vars["queue.timer0"] == 0 and e.vars["queue.f2"] == 0:
            break
        e.step(set())
    assert e.vars["queue.timer0"] == 0 and e.vars["queue.f2"] == 0
    score_before = int(e.vars["score"])
    # scripted transition record 16: room 0x02 -> room 0x0D at trigger 238,176
    e.vars["player.world_x"] = 238
    e.vars["player.screen_y"] = 178
    e.vars["player.anim_state"] = 0x11
    e.vars["player.anim_index"] = 0
    for _ in range(8):
        e.step(set())
        if int(e.vars["scene.room_id"]) == 13:
            break
    assert int(e.vars["scene.room_id"]) == 13
    for _ in range(25):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    assert 13 in [e.vars[f"queue.b{i}"] for i in range(4)]
    assert e.vars["t13.record_13_active"] == 0
    assert int(e.vars["score"]) >= score_before
    # item use dispatch in room 0x0D (door record 13 -> handler 1, guarded in this room)
    e.vars["player.anim_state"] = 0x11
    e.vars["player.anim_index"] = 0
    used = False
    for t in range(1, 90):
        e.step({"b"} if t % 4 == 1 else set())
        if any(ev.get("tick") == e.tick and ev.get("event") == "item.used" for ev in e.events):
            used = True
            break
    assert used


def test_new_shared_mechanisms_runtime():
    # screen_y_clamp (room 0x22 = 34, $A970: world_x_hi==4 && world_x>=0x041A -> screen_y=0x0A)
    s = Room0Session(str(IR17))
    controlled_entry(s, 0x22, world_x=0x041A)
    e = s.engine
    e.vars["player.world_x"] = 0x041A
    e.vars["player.screen_y"] = 40
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1
    e.step(set())
    assert int(e.vars["player.screen_y"]) == 0x0A
    # screen_y_clamp_bottom (room 0x13 = 19, $AA0B: screen_y>=0xB0 -> screen_y=0xBD, vel_y=0)
    s2 = Room0Session(str(IR17))
    controlled_entry(s2, 0x13, world_x=128)
    e2 = s2.engine
    e2.vars["player.world_x"] = 128
    e2.vars["player.screen_y"] = 0xB8
    e2.vars["player.vel_y"] = 0
    e2.vars["player.grounded"] = 1
    e2.step(set())
    assert int(e2.vars["player.screen_y"]) == 0xBD
    assert int(e2.vars["player.vel_y"]) == 0
    # region_decor_b1 constant selector profiles ($8799=0x8A room 0x12, $8795=0x88 room 0x14, $87A0=0x04 room 0x15)
    for rid, val in ((0x12, 0x8A), (0x14, 0x88), (0x15, 0x04)):
        s3 = Room0Session(str(IR17))
        controlled_entry(s3, rid)
        s3.step(set())
        assert int(s3.engine.vars["script.decor_state_b1"]) == val, rid
    # unmodeled T02 handler kinds are ignored safely by the engine
    s4 = Room0Session(str(IR17))
    controlled_entry(s4, 0x25)  # room 0x25 has T02 handler 4 declared unmodeled
    s4.step(set())
    assert s4.engine.vars["scene.room_id"] == 0x25
