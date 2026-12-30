"""Phase 52-55 player-facing application shell, input, save/load and perf tests."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.errors import GameIrError, GameIrResourceError, GameIrValidationError  # noqa: E402
from game_ir.loader import load_game_ir  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.controller import ControllerManager  # noqa: E402
from game_ir.presentation.game_app import (  # noqa: E402
    GameApplication, STATE_GAME_OVER, STATE_OPTIONS, STATE_PAUSED, STATE_PLAYING,
    STATE_TITLE, default_release_game_ir_path, diagnostics_for_path, main,
    resolve_game_ir_path,
)
from game_ir.presentation.input_adapter import (  # noqa: E402
    InputAdapter, LOGICAL_ACTIONS, default_key_bindings,
)
from game_ir.presentation.savegame import (  # noqa: E402
    SaveGameError, SaveManager, build_save_payload, is_safe_save_state,
    restore_engine_from_save, validate_save_payload,
)
from game_ir.presentation.settings import SettingsStore, settings_from_dict  # noqa: E402

RELEASE_IR = REPO / "release/game_ir/game_ir.json"
V022_SHA = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
CURRENT_RELEASE_IR = REPO / "release/game_ir_0_22_2/game_ir.json"
CURRENT_SHA = "998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde"
V0221_RELEASE_IR = REPO / "release/game_ir_0_22_1/game_ir.json"
V0221_SHA = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"
M1_SCENARIO = REPO / "output/semantic-model-v2/phase-20-23/scenarios/m1_room0e_room0d.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scenario_actions(path: Path) -> dict[int, set[str]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w.get("actions", []))
    return acts


def _app(tmp_path: Path, **kwargs):
    return GameApplication(data_dir=tmp_path / "data", audio_enabled=False, **kwargs)


def _key(app: GameApplication, key: int) -> None:
    import pygame
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, repeat=False))
    app.handle_event(pygame.event.Event(pygame.KEYUP, key=key))


def test_release_layout_and_default_launcher_is_v022(capsys):
    assert RELEASE_IR.is_file()
    assert _sha(RELEASE_IR) == V022_SHA
    assert _sha(REPO / "output/semantic-model-v2/phase-48-51/game_ir.json") == V022_SHA
    assets = list((REPO / "release/game_ir/assets").rglob("*"))
    assert sum(1 for p in assets if p.is_file()) >= 800
    assert resolve_game_ir_path(None) == default_release_game_ir_path()
    assert default_release_game_ir_path().name == "game_ir.json"
    assert "phase-" not in str(default_release_game_ir_path())
    # Phase 64-67 additive release Game IR v0.22.2 is the current default;
    # the historical v0.22.0 and v0.22.1 release copies stay byte-preserved.
    assert default_release_game_ir_path() == CURRENT_RELEASE_IR
    assert _sha(CURRENT_RELEASE_IR) == CURRENT_SHA
    assert _sha(V0221_RELEASE_IR) == V0221_SHA
    doc = load_game_ir(default_release_game_ir_path()).data
    assert doc["ir_version"] == "0.22.2"
    assert len(doc["scenes"]) == 50
    assert sorted(int(s["room_id"]) for s in doc["scenes"]) == list(range(50))
    info = diagnostics_for_path(None, tmp_path := Path(tempfile.mkdtemp()))
    assert info["game_ir_version"] == "0.22.2"
    assert info["room_count"] == 50 and info["scenes"] == 50
    assert info["game_ir_sha256"] == CURRENT_SHA
    assert info["resources_validated"] is True
    rc = main(["--diagnostics", "--data-dir", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["game_ir_version"] == "0.22.2" and out["room_count"] == 50
    # Launcher works regardless of current working directory.
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, str(REPO / "runtime/run_game.py"), "--diagnostics"],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    info = json.loads(proc.stdout)
    assert info["game_ir_version"] == "0.22.2" and info["room_count"] == 50


def test_historical_ir_explicit_diagnostics_and_missing_ir_error(capsys, tmp_path):
    v15 = REPO / "output/semantic-model-v2/phase-20-23/game_ir.json"
    rc = main(["--diagnostics", "--game-ir", str(v15), "--data-dir", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["game_ir_version"] == "0.15.0"
    assert out["room_count"] == 8
    missing = tmp_path / "nope.json"
    rc = main(["--game-ir", str(missing), "--max-frames", "1"])
    assert rc == 2
    assert "not found" in capsys.readouterr().err.lower()


def test_missing_release_assets_fail_with_user_facing_error(tmp_path):
    # Copy only the IR without its assets: startup must fail clearly.
    ir_copy = tmp_path / "game_ir.json"
    shutil.copyfile(RELEASE_IR, ir_copy)
    with pytest.raises(GameIrResourceError):
        GameApplication(ir_copy, data_dir=tmp_path / "data", audio_enabled=False)
    assert main(["--diagnostics", "--game-ir", str(ir_copy)]) == 2


def test_new_game_starts_clean_and_second_new_game_has_no_state_leak(tmp_path):
    app = _app(tmp_path)
    try:
        assert app.state == STATE_TITLE
        app.new_game()
        assert app.state == STATE_PLAYING
        s1 = app.session
        assert s1 is not None
        assert s1.engine.tick == 0
        assert s1.ir_data["ir_version"] == "0.22.2"
        assert len(s1.ir_data["scenes"]) == 50
        v0 = s1.engine.vars
        assert v0["scene.room_id"] == 0
        assert v0["score"] == 0
        assert v0["player.life_count"] == 2
        assert v0["scene.loading"] == 0
        assert all(v0[f"queue.b{i}"] == 0 for i in range(4))
        fresh = Room0Session(app.ir_path, key_bindings={})
        assert v0 == fresh.engine.vars
        initial_hash = fresh.state_hash()

        # Play part of the natural room-0 key pickup scenario (mutates inventory,
        # score, flags, dungeon state, audio driver state, etc.).
        acts = _scenario_actions(M1_SCENARIO)
        for t in range(1, 601):
            app.session.step(acts.get(t, set()))
        assert app.session.engine.vars["score"] == 2
        assert app.session.engine.vars["progress.visited_flag0"] == 1
        ev_names = [e.get("event") for e in app.session.engine.events]
        assert "object.picked_up" in ev_names and "item.used" in ev_names
        assert app.session.state_hash() != initial_hash

        # Start a second new game: must be byte-for-byte the clean initial state.
        app.new_game()
        v1 = app.session.engine.vars
        assert app.session.engine.tick == 0
        assert app.session.scheduler.simulation_ticks == 0
        assert v1 == fresh.engine.vars
        assert app.session.state_hash() == initial_hash
        assert all(v1[f"queue.b{i}"] == 0 for i in range(4))
        assert v1["progress.visited_flag0"] == 0
        # Engine event log and presentation caches do not leak old room patches.
        non_apu = [e for e in app.session.engine.events if e.get("type") != "apu"]
        assert len(non_apu) == 1 and non_apu[0].get("event") == "music.start"
    finally:
        app.close()


def test_title_menu_navigation_options_exit_and_continue_visibility(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        assert app._title_items() == [("new", "New Game"), ("options", "Options"), ("exit", "Exit")]
        _key(app, pg.K_DOWN)
        app.update(0.016)
        assert app.title_index == 1
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.state == STATE_OPTIONS
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_TITLE
        # Exit item quits.
        app.title_index = 0
        _key(app, pg.K_DOWN)
        app.update(0.016)
        _key(app, pg.K_DOWN)
        app.update(0.016)
        assert app.title_index == 2
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.running is False

        # Make a valid save -> Continue appears.
        app.running = True
        app.new_game()
        for _ in range(20):
            app.update(1 / 60)
        app.pause()
        ok, msg = app.save_game()
        assert ok and "saved" in msg.lower()
        app.return_to_title()
        assert app.state == STATE_TITLE
        assert ("continue", "Continue") in app._title_items()

        # Corrupt the save -> Continue disappears and no crash; message shown.
        app.save_manager.path.write_text("{not json", encoding="utf-8")
        app.return_to_title()
        assert app.state == STATE_TITLE
        assert ("continue", "Continue") not in app._title_items()
        assert "unavailable" in app.title_message.lower()
        assert app.continue_game() is False
        assert app.state == STATE_TITLE
    finally:
        app.close()


def test_pause_freezes_simulation_audio_and_resumes(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.new_game()
        app.input_adapter.on_key_down(pg.K_RIGHT)
        for _ in range(10):
            app.update(1 / 60)
        app.input_adapter.on_key_up(pg.K_RIGHT)
        assert app.session.engine.tick > 0
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_PAUSED
        assert app.audio.paused is True
        tick_before = app.session.engine.tick
        vars_before = copy.deepcopy(app.session.engine.vars)
        hash_before = app.session.state_hash()
        chunks_before = app.audio.chunks_generated
        for _ in range(30):
            app.update(1 / 60)
        assert app.state == STATE_PAUSED
        assert app.session.engine.tick == tick_before
        assert app.session.engine.vars == vars_before
        assert app.session.state_hash() == hash_before
        assert app.audio.chunks_generated == chunks_before
        assert app.audio.paused is True
        surf = pg.Surface((768, 672))
        app.render(surf)  # pause overlay renders
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        assert app.audio.paused is False
        for _ in range(5):
            app.update(1 / 60)
        assert app.session.engine.tick > tick_before
    finally:
        app.close()


def test_pause_restart_and_return_to_title(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.new_game()
        fresh_hash = Room0Session(app.ir_path, key_bindings={}).state_hash()
        app.input_adapter.on_key_down(pg.K_RIGHT)
        for _ in range(30):
            app.update(1 / 60)
        app.input_adapter.on_key_up(pg.K_RIGHT)
        assert app.session.engine.tick > 0
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_PAUSED
        # Down -> Restart (index 1), Enter activates.
        _key(app, pg.K_DOWN)
        app.update(0.016)
        assert app.pause_index == 1
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        assert app.session.engine.tick == 0
        assert app.session.state_hash() == fresh_hash
        assert app.restart_count == 1

        for _ in range(10):
            app.update(1 / 60)
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        # Down x3 -> Return to Title (index 3)
        for _ in range(3):
            _key(app, pg.K_DOWN)
            app.update(0.016)
        assert app.pause_index == 3
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.state == STATE_TITLE
        assert app.session is None
    finally:
        app.close()


def test_game_over_event_flow_restart_and_title(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.new_game()
        for _ in range(5):
            app.update(1 / 60)
        # Engine-originated game.over event triggers the application flow.
        app._on_tick(SimpleNamespace(events=[{
            "type": "emit", "event": "game.over", "values": {"lives": 0xFF}, "tick": 5,
        }]))
        assert app.state == STATE_GAME_OVER
        assert app.audio.paused is True
        frozen_tick = app.session.engine.tick
        for _ in range(10):
            app.update(1 / 60)
        assert app.session.engine.tick == frozen_tick
        surf = pg.Surface((768, 672))
        app.render(surf)
        # Default selection is Restart.
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        assert app.session.engine.tick == 0
        assert app.session.engine.vars["player.life_count"] == 2

        # Fallback when life_count reaches the $FF game-over value.
        app.session.engine.vars["player.life_count"] = 0xFF
        app.update(1 / 60)
        assert app.state == STATE_GAME_OVER
        # Escape on game-over returns to title (never trapped).
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_TITLE
    finally:
        app.close()


def test_save_load_roundtrip_deterministic_and_render_equal(tmp_path):
    s = Room0Session(RELEASE_IR, key_bindings={})
    acts = _scenario_actions(M1_SCENARIO)
    for t in range(1, 701):
        s.step(acts.get(t, set()))
    assert s.engine.vars["scene.room_id"] == 14 and s.engine.vars["scene.loading"] == 0
    frame_before = s.render()
    sm = SaveManager(data_dir=tmp_path)
    payload = sm.save(s.engine, RELEASE_IR)
    assert payload["format"] == "dizzy-save" and payload["version"] == 1
    assert payload["game_ir_version"] == "0.22.0"
    assert payload["game_ir_sha256"] == V022_SHA
    assert all(ev.get("type") != "apu" for ev in payload["events"])
    # Atomic write leaves no temp file.
    assert not list(tmp_path.glob("*.tmp"))

    s2 = Room0Session(RELEASE_IR, key_bindings={})
    loaded_payload = sm.load(s2.ir_data, RELEASE_IR)
    e2 = restore_engine_from_save(loaded_payload, s2.ir_data, s2.resources)
    assert e2.vars == s.engine.vars
    assert e2.tick == s.engine.tick
    assert e2.state_hash() == s.engine.state_hash()
    s2.engine = e2
    frame_after = s2.render()
    assert frame_before.rgb == frame_after.rgb
    assert frame_before.color_indices == frame_after.color_indices

    # Deterministic continuation: identical states for 120 further ticks.
    actions = [
        {"right"} if i % 7 < 3 else ({"a"} if i % 23 == 0 else ({"left"} if i % 11 == 0 else set()))
        for i in range(120)
    ]
    for act in actions:
        s.step(act)
        e2.step(act)
        assert e2.vars == s.engine.vars
        assert e2.tick == s.engine.tick
        assert e2.state_hash() == s.engine.state_hash()


def test_save_rejects_unsafe_corrupted_and_incompatible_data(tmp_path):
    s = Room0Session(RELEASE_IR, key_bindings={})
    for _ in range(10):
        s.step({"right"})
    sm = SaveManager(data_dir=tmp_path)
    payload = sm.save(s.engine, RELEASE_IR)
    assert is_safe_save_state(s.engine.vars)
    # Unsafe states are rejected.
    v_load = dict(s.engine.vars)
    v_load["scene.loading"] = 1
    assert not is_safe_save_state(v_load)
    orig = copy.deepcopy(s.engine.vars)
    s.engine.vars["scene.loading"] = 1
    with pytest.raises(SaveGameError):
        build_save_payload(s.engine, RELEASE_IR)
    s.engine.vars = orig
    s.engine.vars["mg.active"] = 1
    with pytest.raises(SaveGameError):
        build_save_payload(s.engine, RELEASE_IR)
    s.engine.vars = orig

    # Missing / corrupt file.
    bad = tmp_path / "bad.json"
    bad.write_text("{broken", encoding="utf-8")
    bad_sm = SaveManager(bad)
    with pytest.raises(SaveGameError):
        bad_sm.load(s.ir_data, RELEASE_IR)
    with pytest.raises(SaveGameError):
        SaveManager(tmp_path / "none.json").load(s.ir_data, RELEASE_IR)

    # Version / IR identity / structure validation.
    p = copy.deepcopy(payload)
    p["version"] = 99
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    p["game_ir_version"] = "0.15.0"
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    p["game_ir_sha256"] = "0" * 64
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    del p["vars"]["score"]
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    p["vars"]["score"] = "12"
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    p["vars"]["unknown.variable"] = 1
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)
    p = copy.deepcopy(payload)
    p["room_id"] = 3
    with pytest.raises(SaveGameError):
        validate_save_payload(p, s.ir_data, RELEASE_IR)


def test_room_boundary_autosave_writes_safe_continue_point(tmp_path):
    app = _app(tmp_path)
    try:
        app.new_game()
        acts = _scenario_actions(M1_SCENARIO)
        for t in range(1, 691):
            trace = app.session.step(acts.get(t, set()))
            app._on_tick(trace)
        assert app.save_manager.exists()
        payload = app.save_manager.load(app.ir_data, app.ir_path)
        assert payload["room_id"] == 14
        assert payload["vars"]["scene.loading"] == 0
        assert payload["tick"] >= 685
        assert is_safe_save_state(payload["vars"])
    finally:
        app.close()


def test_pause_menu_save_and_title_continue_roundtrip(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.new_game()
        app.input_adapter.on_key_down(pg.K_RIGHT)
        for _ in range(35):
            app.update(1 / 60)
        app.input_adapter.on_key_up(pg.K_RIGHT)
        saved_tick = app.session.engine.tick
        saved_hash = app.session.state_hash()
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        # Down x2 -> Save Game
        for _ in range(2):
            _key(app, pg.K_DOWN)
            app.update(0.016)
        assert app.pause_index == 2
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert "saved" in app.pause_message.lower()
        assert app.save_manager.exists()
        app.return_to_title()
        assert ("continue", "Continue") in app._title_items()
        app.title_index = app._title_items().index(("continue", "Continue"))
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        assert app.session.engine.tick == saved_tick
        assert app.session.state_hash() == saved_hash
        # Unsafe state refuses to save without crashing.
        app.session.engine.vars["mg.active"] = 1
        ok, msg = app.save_game()
        assert not ok and "mini-game" in msg.lower()
    finally:
        app.close()


def test_options_screen_persists_settings_separately(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.state = STATE_OPTIONS
        app.options_index = 0
        # Music volume up one step, SFX down one step, toggle mute/fullscreen/scale.
        _key(app, pg.K_RIGHT)
        app.update(0.016)
        assert app.settings.music_volume == pytest.approx(0.9)
        _key(app, pg.K_DOWN)
        app.update(0.016)
        _key(app, pg.K_LEFT)
        app.update(0.016)
        assert app.settings.sfx_volume == pytest.approx(0.7)
        _key(app, pg.K_DOWN)
        app.update(0.016)
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.settings.muted is True
        _key(app, pg.K_DOWN)
        app.update(0.016)
        _key(app, pg.K_RETURN)
        app.update(0.016)
        assert app.settings.fullscreen is True
        _key(app, pg.K_DOWN)
        app.update(0.016)
        _key(app, pg.K_RIGHT)
        app.update(0.016)
        assert app.settings.scale == 4
        assert app.settings_store.path.is_file()
        saved = json.loads(app.settings_store.path.read_text(encoding="utf-8"))
        assert saved["format"] == "dizzy-settings" and saved["version"] == 1
        assert saved["music_volume"] == pytest.approx(0.9)
        assert saved["sfx_volume"] == pytest.approx(0.7)
        assert saved["muted"] is True and saved["fullscreen"] is True and saved["scale"] == 4
        # Settings and gameplay saves are distinct files.
        assert app.settings_store.path != app.save_manager.path
        assert not app.save_manager.exists()
        # Back via Esc returns to title.
        _key(app, pg.K_ESCAPE)
        app.update(0.016)
        assert app.state == STATE_TITLE
        # New app instance loads persisted settings.
        app2 = _app(tmp_path)
        try:
            assert app2.settings.music_volume == pytest.approx(0.9)
            assert app2.settings.sfx_volume == pytest.approx(0.7)
            assert app2.settings.muted is True and app2.settings.scale == 4
        finally:
            app2.close()
        # Corrupt settings fall back gracefully to defaults.
        app.settings_store.path.write_text("not json", encoding="utf-8")
        loaded = SettingsStore(data_dir=tmp_path / "data").load()
        assert loaded.music_volume == pytest.approx(0.8)
        parsed, err = settings_from_dict({"format": "other", "version": 1})
        assert err and parsed.scale == 3
    finally:
        app.close()


def test_controller_menu_navigation_confirms_new_game(tmp_path):
    app = _app(tmp_path)
    try:
        # Hat down -> Options item (Continue hidden); hat up -> New Game; A confirms.
        app.controller.process_hat(0, 0, 0, 1, app.input_adapter)
        app.update(0.016)
        assert app.title_index == 1
        app.controller.process_hat(0, 0, 0, -1, app.input_adapter)
        app.update(0.016)
        assert app.title_index == 0
        app.controller.process_button(0, 0, True, app.input_adapter)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        assert app.session.engine.tick == 0
        app.controller.process_button(0, 0, False, app.input_adapter)
        # Controller Start (button 7 emits start + pause) confirms menus too.
        app.return_to_title()
        app.controller.process_button(0, 7, True, app.input_adapter)
        app.update(0.016)
        assert app.state == STATE_PLAYING
        app.controller.process_button(0, 7, False, app.input_adapter)
    finally:
        app.close()


def test_input_all_eight_actions_keyboard_controller_disconnect_focus(tmp_path):
    import pygame
    bindings = default_key_bindings()
    action_to_keys: dict[str, set[int]] = {}
    for key, action in bindings.items():
        action_to_keys.setdefault(action, set()).add(key)
    for action in LOGICAL_ACTIONS:
        assert action_to_keys.get(action), action
    assert pygame.K_UP in action_to_keys["up"]
    assert pygame.K_DOWN in action_to_keys["down"]
    assert pygame.K_RSHIFT in action_to_keys["select"]
    assert pygame.K_ESCAPE in action_to_keys["pause"]

    adapter = InputAdapter.from_ir_input(
        load_game_ir(RELEASE_IR).data["input"], key_bindings=bindings,
    )
    key_for = {
        "left": pygame.K_LEFT, "right": pygame.K_RIGHT, "up": pygame.K_UP,
        "down": pygame.K_DOWN, "a": pygame.K_z, "b": pygame.K_x,
        "start": pygame.K_RETURN, "select": pygame.K_RSHIFT,
    }
    for action, key in key_for.items():
        adapter.on_key_down(key)
        got = adapter.sample_actions()
        assert action in got, (action, got)
        adapter.on_key_up(key)
        adapter.sample_actions()
    # Pause is a UI edge and is selectively consumable.
    adapter.on_key_down(pygame.K_ESCAPE)
    adapter.on_key_down(pygame.K_z)
    assert adapter.consume_presses({"pause"}) == {"pause"}
    assert "a" in adapter.sample_actions()

    # Controller mapping: buttons, hat, axis, pause edge.
    ctrl = ControllerManager()
    events: list[tuple[str, Any, bool]] = []
    class RecordingAdapter(InputAdapter):
        def on_action_down(self, action, *, source="controller", repeated=False):
            events.append((action, source, True))
            super().on_action_down(action, source=source, repeated=repeated)
        def on_action_up(self, action, *, source="controller"):
            events.append((action, source, False))
            super().on_action_up(action, source=source)
    rec = RecordingAdapter(bindings, valid_actions=list(LOGICAL_ACTIONS) + ["pause"])
    ctrl.process_button(5, 0, True, rec)
    assert "a" in rec.sample_actions()
    ctrl.process_button(5, 0, False, rec)
    ctrl.process_button(5, 1, True, rec)
    assert "b" in rec.sample_actions()
    ctrl.process_button(5, 1, False, rec)
    ctrl.process_button(5, 6, True, rec)
    assert "select" in rec.sample_actions()
    ctrl.process_button(5, 6, False, rec)
    ctrl.process_button(5, 7, True, rec)
    assert "pause" in rec.consume_presses({"pause"})
    acts = rec.sample_actions()
    assert "start" in acts
    ctrl.process_button(5, 7, False, rec)
    ctrl.process_hat(5, 0, 1, 0, rec)
    assert rec.sample_actions() == {"right"}
    ctrl.process_hat(5, 0, -1, -1, rec)
    assert rec.sample_actions() == {"left", "up"}
    ctrl.process_hat(5, 0, 0, 0, rec)
    assert rec.sample_actions() == set()
    ctrl.process_axis(5, 0, 0.9, rec)
    assert rec.sample_actions() == {"right"}
    ctrl.process_axis(5, 0, 0.1, rec)
    assert rec.sample_actions() == set()

    # Disconnect releases only that controller's actions; keyboard stays held.
    rec.on_key_down(pygame.K_LEFT)
    ctrl.process_button(5, 0, True, rec)
    assert rec.sample_actions() == {"left", "a"}
    ctrl.remove_joystick(5, rec)
    assert rec.sample_actions() == {"left"}
    # Focus loss clears keyboard + controller.
    rec.on_key_down(pygame.K_RIGHT)
    ctrl.process_button(6, 0, True, rec)
    rec.on_focus_lost()
    ctrl.reset_state()
    assert rec.sample_actions() == set()
    assert rec.held_actions() == set()

    # Engine accepts all eight logical actions (including legacy bit-only select).
    s = Room0Session(RELEASE_IR, key_bindings={})
    tr = s.step({"up", "down", "select", "a"})
    assert tr.input_raw == 0xAC


def test_app_keyboard_input_and_focus_loss_no_stuck_keys(tmp_path):
    pg = pytest.importorskip("pygame")
    app = _app(tmp_path)
    try:
        app.new_game()
        app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT, repeat=False))
        for _ in range(4):
            app.update(1 / 60)
        assert app.session.engine.vars["input_raw"] & 1
        # Window focus loss clears held keys.
        focus_lost = getattr(pg, "WINDOWFOCUSLOST", None)
        if focus_lost is not None:
            app.handle_event(pg.event.Event(focus_lost))
        else:
            app.input_adapter.on_focus_lost()
        app.update(1 / 60)
        assert app.session.engine.vars["input_raw"] == 0
        assert app.input_adapter.held_actions() == set()
        # Debug overlay toggle does not touch gameplay state.
        tick = app.session.engine.tick
        app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_F3, repeat=False))
        assert app.show_overlay is True
        assert app.session.engine.tick == tick
    finally:
        app.close()


def test_renderer_performance_60fps_target_and_determinism():
    import time
    s = Room0Session(RELEASE_IR, key_bindings={})
    for _ in range(30):
        s.step(set())
        s.render()
    t0 = time.perf_counter()
    frames = 120
    for _ in range(frames):
        s.step(set())
        s.render()
    elapsed = time.perf_counter() - t0
    fps = frames / elapsed
    assert fps >= 60.0, f"step+render only {fps:.1f} fps ({elapsed:.3f}s / {frames} frames)"
    f1 = s.render()
    f2 = s.render()
    assert f1.rgb == f2.rgb and f1.color_indices == f2.color_indices


def test_core_simulation_headless_without_pygame():
    code = (
        "import sys; sys.path.insert(0, 'src');"
        "from pathlib import Path;"
        "from game_ir.loader import load_game_ir;"
        "from game_ir.systems.resources import ResourceManager;"
        "from game_ir.runtime.engine import Engine;"
        "p=Path('release/game_ir/game_ir.json');"
        "d=load_game_ir(p); e=Engine(d.data, ResourceManager(d.data, p.resolve().parent));"
        "[e.step({'right'} if i % 3 == 0 else set()) for i in range(30)];"
        "assert 'pygame' not in sys.modules, sorted(m for m in sys.modules if 'pygame' in m);"
        "print(e.tick, e.state_hash())"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=str(REPO), capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = proc.stdout.strip().split()
    assert out[0] == "30"
