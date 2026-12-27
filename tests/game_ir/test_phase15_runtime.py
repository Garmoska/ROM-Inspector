"""Phase 15 runtime integration, app loop, overlay, restart and interaction tests."""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.errors import GameIrResourceError, GameIrValidationError  # noqa: E402
from game_ir.presentation import Room0Session, build_debug_lines  # noqa: E402
from game_ir.presentation.app import DEFAULT_GAME_IR, PrototypeApp, main  # noqa: E402

IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
SCEN_DIR = REPO_ROOT / "output/semantic-model-v2/phase-15/scenarios"


def _scenario_actions(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts = {}
    for w in doc["windows"]:
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc["ticks"], acts


def test_session_loads_v013_room0_and_initial_state():
    s = Room0Session(IR_PATH)
    assert s.ir_data["ir_version"] == "0.13.0"
    assert len(s.ir_data["state"]["variables"]) == 799
    assert len(s.ir_data["scenes"]) == 8
    assert s.renderer.scene["id"] == "room_0" and s.renderer.scene["room_id"] == 0
    assert s.engine.tick == 0
    v = s.engine.vars
    assert v["frame"] == 1
    assert v["player.world_x"] == 160
    assert v["player.screen_x"] == 128 and v["player.screen_y"] == 176
    assert v["player.anim_state"] == 0 and v["player.anim_index"] == 0 and v["player.anim_tile"] == 0
    assert v["player.grounded"] == 1 and v["player.vel_y"] == 15
    assert v["scroll.left_x"] == 32 and v["scroll.left_x_hi"] == 0
    assert v["scene.room_id"] == 0 and v["scene.loading"] == 0
    assert v["t13.record_09_active"] == 40
    assert v["script.flag_word"] == 255 and v["score"] == 0
    assert s.scheduler.step_seconds == pytest.approx(1.0 / 60.0)
    assert s.state_hash() == Room0Session(IR_PATH).state_hash()


def test_runtime_stepping_and_input_forwarding():
    s = Room0Session(IR_PATH)
    tr = s.step()
    assert tr.tick == 1 and s.engine.tick == 1
    assert tr.input_actions == []
    assert s.engine.vars["frame"] == 2
    # right arrow -> action right -> bit 0 at the next tick
    import pygame

    s.input_adapter.on_key_down(pygame.K_RIGHT)
    s.advance(s.scheduler.step_seconds)
    assert s.engine.tick == 2
    assert s.engine.vars["input_raw"] & 1
    assert s.last_actions == frozenset({"right"})
    # key release stops holding
    s.input_adapter.on_key_up(pygame.K_RIGHT)
    s.advance(s.scheduler.step_seconds)
    assert s.engine.vars["input_raw"] == 0
    # left arrow -> action left -> bit 1
    s.input_adapter.on_key_down(pygame.K_LEFT)
    s.advance(s.scheduler.step_seconds)
    assert s.engine.vars["input_raw"] & 2
    s.input_adapter.on_key_up(pygame.K_LEFT)


def test_left_right_movement_via_input_adapter():
    import pygame

    s = Room0Session(IR_PATH)
    x0 = s.engine.vars["player.world_x"]
    # right
    s.input_adapter.on_key_down(pygame.K_RIGHT)
    for _ in range(20):
        s.advance(s.scheduler.step_seconds)
    assert s.engine.vars["player.world_x"] > x0
    assert s.engine.vars["player.anim_state"] == 2
    # left
    s.restart()
    s.input_adapter.on_key_down(pygame.K_LEFT)
    for _ in range(20):
        s.advance(s.scheduler.step_seconds)
    assert s.engine.vars["player.world_x"] < x0
    assert s.engine.vars["player.anim_state"] == 1


def test_jump_uses_runtime_logic_and_lands():
    s = Room0Session(IR_PATH)
    s.step({"a"})
    assert s.engine.vars["player.vel_y"] == 241  # jump impulse 240 + same-tick gravity step
    assert s.engine.vars["player.grounded"] == 0
    assert s.engine.vars["player.anim_state"] == 3
    min_y = s.engine.vars["player.screen_y"]
    for _ in range(14):
        s.step()
        min_y = min(min_y, s.engine.vars["player.screen_y"])
    assert min_y == 140 and s.engine.vars["player.screen_y"] == 140  # apex at tick 15
    assert s.engine.vars["player.grounded"] == 0
    while s.engine.tick < 35:
        s.step()
    assert s.engine.vars["player.grounded"] == 0
    s.step()
    assert s.engine.tick == 36
    assert s.engine.vars["player.grounded"] == 1
    assert s.engine.vars["player.screen_y"] == 176
    while s.engine.tick < 40:
        s.step()
    assert s.engine.vars["player.anim_state"] == 0  # landing-invulnerability/stun cleared


def test_action_b_forwarded_to_runtime():
    import pygame

    s = Room0Session(IR_PATH)
    s.input_adapter.on_key_down(pygame.K_x)
    s.advance(s.scheduler.step_seconds)
    assert s.engine.vars["input_raw"] == 64  # B bit
    assert s.engine.vars["player.anim_state"] == 16
    assert s.engine.vars["player.anim_desired"] == 16


def test_restart_fully_resets_room0_scenario():
    import pygame

    s = Room0Session(IR_PATH)
    initial_vars = copy.deepcopy(s.engine.vars)
    initial_hash = s.state_hash()
    s.step({"right"})
    s.step({"a"})
    for _ in range(15):
        s.step({"right"})
    assert s.engine.tick > 0 and s.state_hash() != initial_hash
    s.input_adapter.on_key_down(pygame.K_RIGHT)  # hold right before restart
    s.scheduler.advance(0.05, lambda: s.step())
    s.restart()
    assert s.engine.tick == 0
    assert s.engine.vars == initial_vars
    assert s.state_hash() == initial_hash
    assert s.scheduler.simulation_ticks == 0 and s.scheduler.accumulator == 0.0
    assert s.last_actions == frozenset()
    assert s.input_adapter.sample_actions() == set()  # held key cleared by restart
    assert s.engine.events == [] or all(e.get("tick") == 0 for e in s.engine.events)


def test_supported_room0_pickup_and_key_use():
    ticks, acts = _scenario_actions(SCEN_DIR / "s4_key_interaction.json")
    s = Room0Session(IR_PATH)
    picked = []
    used = []
    score_events = []
    for t in range(1, ticks + 1):
        tr = s.step(acts.get(t, set()))
        for ev in tr.events:
            if ev.get("event") == "object.picked_up":
                picked.append((t, ev["values"]))
            if ev.get("event") == "item.used":
                used.append((t, ev))
                assert ev["values"]["handler_kind"] == "door_transition_handler"
            if ev.get("type") == "score":
                score_events.append((t, ev["score"]))
        if t == 332:
            assert s.engine.vars["t13.record_09_active"] == 0
            assert s.engine.vars["queue.a0"] == 4 and s.engine.vars["queue.b0"] == 9
            assert s.engine.vars["queue.timer0"] == 2  # set to 1 on pickup, ticked to 2 in the same tick
        if t == 500:
            assert s.engine.vars["queue.b3"] == 9  # key reached active inventory slot
    assert picked == [(332, {"object_index": 4, "record_index": 9})]
    assert len(used) == 1 and used[0][0] == 576
    assert score_events == [(576, 2)]
    assert s.engine.vars["score"] == 2
    assert s.engine.vars["progress.visited_flag0"] == 1
    assert s.engine.vars["queue.b3"] == 0
    assert s.engine.vars["scene.room_id"] == 0
    assert s.engine.vars["scene.loading"] == 0


def test_debug_overlay_reads_runtime_state_and_is_toggleable():
    s = Room0Session(IR_PATH)
    lines = build_debug_lines(s.engine)
    text = "\n".join(lines)
    assert "ROOM 00/room_0" in text and "TICK 0" in text and "FRAME 1" in text
    assert "world_x=160" in text and "score=0" in text and "INVENTORY" in text
    s.step({"right"})
    lines2 = build_debug_lines(s.engine)
    assert "TICK 1" in "\n".join(lines2) and "FRAME 2" in "\n".join(lines2)
    assert "input_raw=01" in "\n".join(lines2)
    s.engine.set("score", 1234)
    assert "score=1234" in "\n".join(build_debug_lines(s.engine))

    import pygame

    pygame.font.init()
    font = pygame.font.Font(None, 14)
    surface = pygame.Surface((768, 672))
    app = PrototypeApp(s, scale=3, show_overlay=False, font=font)
    assert app.show_overlay is False
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3, repeat=False))
    assert app.show_overlay is True
    app.render(surface)
    with_overlay = surface.copy()
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKQUOTE, repeat=False))
    assert app.show_overlay is False
    app.render(surface)
    without = surface.copy()
    assert pygame.image.tostring(with_overlay, "RGB") != pygame.image.tostring(without, "RGB")


def test_app_event_loop_input_focus_restart_and_quit():
    import pygame

    pygame.font.init()
    s = Room0Session(IR_PATH)
    app = PrototypeApp(s, scale=2, font=pygame.font.Font(None, 14), show_overlay=False)
    step = s.scheduler.step_seconds
    # key down -> held across ticks
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, repeat=False))
    app.update(step)
    assert s.engine.tick == 1 and s.engine.vars["input_raw"] == 1
    app.update(step)
    assert s.engine.tick == 2 and s.engine.vars["input_raw"] == 1
    # key up
    app.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT))
    app.update(step)
    assert s.engine.vars["input_raw"] == 0
    # quick tap between ticks (Z jump) is not lost
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, repeat=False))
    app.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_z))
    app.update(step)
    assert s.engine.vars["player.anim_state"] == 3
    assert s.engine.vars["player.grounded"] == 0
    # focus loss clears a held key
    s.restart()
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, repeat=False))
    app.update(step)
    assert s.engine.vars["input_raw"] == 1
    focus_lost = getattr(pygame, "WINDOWFOCUSLOST", None)
    if focus_lost is not None:
        app.handle_event(pygame.event.Event(focus_lost))
    else:  # pragma: no cover
        s.input_adapter.on_focus_lost()
    app.update(step)
    assert s.engine.vars["input_raw"] == 0
    assert s.input_adapter.held_actions() == set()
    # restart key resets the scenario and scheduler
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, repeat=False))
    assert s.engine.tick == 0 and app.restart_count == 1
    assert s.scheduler.simulation_ticks == 0
    # Esc quits
    assert app.running is True
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, repeat=False))
    assert app.running is False


def test_app_render_viewport_nearest_scaling_and_no_mutation():
    import pygame

    pygame.font.init()
    s = Room0Session(IR_PATH)
    app = PrototypeApp(s, scale=3, font=pygame.font.Font(None, 14))
    surface = pygame.Surface((768, 672))
    before = copy.deepcopy(s.engine.vars)
    tick_before = s.engine.tick
    frame = app.render(surface)
    assert (frame.width, frame.height) == (256, 224)
    assert surface.get_size() == (768, 672)
    # exact nearest-neighbour replication of frame pixels at sampled positions
    for x, y in ((0, 0), (10, 20), (127, 175), (255, 223), (64, 100)):
        r = frame.rgb[(y * 256 + x) * 3 : (y * 256 + x) * 3 + 3]
        for dx, dy in ((0, 0), (1, 2), (2, 2)):
            assert tuple(surface.get_at((x * 3 + dx, y * 3 + dy))[:3]) == tuple(r)
    assert s.engine.vars == before and s.engine.tick == tick_before


def test_error_messages_for_missing_ir_and_assets(tmp_path, capsys):
    missing = tmp_path / "does_not_exist.json"
    with pytest.raises(GameIrValidationError):
        Room0Session(missing)
    rc = main(["--game-ir", str(missing), "--max-frames", "1"])
    captured = capsys.readouterr()
    assert rc == 2 and "not found" in captured.err.lower()

    # Game IR present but assets missing relative to it
    shutil.copyfile(IR_PATH, tmp_path / "game_ir.json")
    with pytest.raises(GameIrResourceError) as exc:
        Room0Session(tmp_path / "game_ir.json")
    assert "missing resource" in str(exc.value).lower() or "missing" in str(exc.value).lower()


def test_default_game_ir_path_is_repository_relative_and_present():
    assert DEFAULT_GAME_IR.is_file()
    assert DEFAULT_GAME_IR == REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
    assert not DEFAULT_GAME_IR.is_absolute() or str(DEFAULT_GAME_IR).startswith(str(REPO_ROOT))
