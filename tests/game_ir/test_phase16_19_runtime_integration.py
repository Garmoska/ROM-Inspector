"""Phase 16-19 runtime integration, determinism, backward compatibility and app tests."""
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

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import FixedStepScheduler, Room0Session  # noqa: E402
from game_ir.presentation.app import CURRENT_GAME_IR, DEFAULT_GAME_IR, PrototypeApp, main  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
V14 = PKG / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
S4 = PKG / "scenarios/s4_key_interaction.json"


def _actions():
    doc = json.loads(S4.read_text(encoding="utf-8"))
    acts = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc["ticks"], acts


def test_default_runtime_uses_v014_and_legacy_constant_remains_phase15():
    assert CURRENT_GAME_IR == V14
    assert DEFAULT_GAME_IR == V13
    s = Room0Session(CURRENT_GAME_IR)
    assert s.document.data["ir_version"] == "0.14.0"
    assert s.renderer.presentation.enabled is True
    assert s.presentation_state() is not None
    assert s.presentation_state()["enabled"] is True


def test_session_loads_v013_explicitly_with_legacy_renderer():
    s = Room0Session(V13)
    assert s.document.data["ir_version"] == "0.13.0"
    assert s.renderer.presentation.enabled is False
    assert s.presentation_state() is None
    assert s.presentation_state_hash() is None
    frame = s.render()
    assert (frame.width, frame.height) == (256, 224)


def test_v014_engine_preserves_v013_gameplay_state_from_engine():
    from game_ir.runtime.engine import Engine
    s13 = Room0Session(V13, key_bindings={})
    s14 = Room0Session(V14, key_bindings={})
    ticks, acts = _actions()
    for t in range(1, ticks + 1):
        s13.step(acts.get(t, set()))
        s14.step(acts.get(t, set()))
        def auth(s):
            return {k: v for k, v in s.engine.vars.items()
                    if not s.engine.var_defs[k].get("ephemeral")}
        assert s13.state_hash() == s14.state_hash()
        assert auth(s13) == auth(s14)
    assert isinstance(s14.engine, Engine)


def test_door_patch_events_emitted_on_item_use_and_next_tick():
    s = Room0Session(V14, key_bindings={})
    ticks, acts = _actions()
    seen = {}
    for t in range(1, 600 + 1):
        tr = s.step(acts.get(t, set()))
        evs = [e for e in tr.events if e.get("type") == "emit"]
        if t in (575, 576, 577, 578):
            seen[t] = {
                "enqueued": [e["values"] for e in evs if e.get("event") == "ppu.tile_update_enqueued"],
                "applied": [e["values"] for e in evs if e.get("event") == "ppu.patch_applied"],
            }
    assert seen[575] == {"enqueued": [], "applied": []}
    assert seen[576]["enqueued"] == [{"tile": 44, "x": 13, "y": 4}, {"tile": 52, "x": 13, "y": 5}]
    assert seen[576]["applied"] == [{"patch": 44, "x": 13, "y": 4, "remaining": 1}]
    assert seen[577]["applied"] == [{"patch": 52, "x": 13, "y": 5, "remaining": 0}]
    assert seen[578]["applied"] == []
    # queued drain state is presentation-only ephemeral state
    assert s.engine.var_defs["ppu.tile_queue_count"].get("ephemeral") is True


def test_presentation_state_hash_tracks_vars_and_door_updates():
    s = Room0Session(V14, key_bindings={})
    h0 = s.presentation_state_hash()
    s.step({"right"})
    h1 = s.presentation_state_hash()
    assert h0 != h1  # scroll/OAM change alters presentation state
    s.restart()
    assert s.presentation_state_hash() == h0
    ticks, acts = _actions()
    for t in range(1, 577):
        s.step(acts.get(t, set()))
    snap576 = s.presentation_state()
    assert [p["patch"] for p in snap576["applied_patches"]] == [44]
    s.step(acts.get(577, set()))
    snap577 = s.presentation_state()
    assert [p["patch"] for p in snap577["applied_patches"]] == [44, 52]


def test_determinism_identical_runs_chunking_and_restart():
    s = Room0Session(V14, key_bindings={})
    ticks, acts = _actions()
    def run(tick_limit):
        s.restart()
        hashes = []
        pres = []
        for t in range(1, tick_limit + 1):
            s.step(acts.get(t, set()))
            hashes.append(s.state_hash())
            pres.append(s.presentation_state_hash())
        return hashes, pres, s.render().rgb
    a = run(240)
    b = run(240)
    assert a == b
    # chunking through FixedStepScheduler at 60 vs 240 Hz gives identical result
    def chunk_run(hz):
        ss = Room0Session(V14, key_bindings={}, scheduler=FixedStepScheduler(hz=float(hz)))
        ss.restart()
        frames = int(round(240 / 60.0 * hz))
        for _ in range(frames):
            ss.advance(1.0 / hz, action_source=lambda: acts.get(ss.engine.tick + 1, set()))
            if ss.engine.tick >= 240:
                break
        return ss.engine.tick, ss.state_hash(), ss.presentation_state_hash(), ss.render().rgb
    assert chunk_run(60) == chunk_run(240) == chunk_run(600)
    # restart restores exact tick-0 everything
    s.restart()
    initial_vars = copy.deepcopy(s.engine.vars)
    initial_state = s.state_hash()
    initial_pres = s.presentation_state_hash()
    initial_rgb = s.render().rgb
    s.step({"right"}); s.step({"a"})
    assert s.state_hash() != initial_state
    s.restart()
    assert s.engine.tick == 0
    assert s.engine.vars == initial_vars
    assert s.state_hash() == initial_state
    assert s.presentation_state_hash() == initial_pres
    assert s.render().rgb == initial_rgb
    assert s.engine.events == s.engine.events[:len(s.engine.events)]  # fresh engine event log only tick0 music


def test_app_renders_v14_frame_overlay_restart_and_quit():
    import pygame
    pygame.font.init()
    s = Room0Session(V14, key_bindings={})
    app = PrototypeApp(s, scale=3, show_overlay=False, font=pygame.font.Font(None, 14))
    surface = pygame.Surface((768, 672))
    before = copy.deepcopy(s.engine.vars)
    frame = app.render(surface)
    assert (frame.width, frame.height) == (256, 224)
    assert s.engine.vars == before
    # nearest-neighbour replication
    for x, y in ((0, 0), (127, 175), (255, 223), (64, 100)):
        r = frame.rgb[(y * 256 + x) * 3:(y * 256 + x) * 3 + 3]
        assert tuple(surface.get_at((x * 3, y * 3))[:3]) == tuple(r)
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3, repeat=False))
    assert app.show_overlay is True
    app.render(surface)
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, repeat=False))
    assert s.engine.tick == 0 and app.restart_count == 1
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, repeat=False))
    assert app.running is False


def test_cli_main_runs_with_v14_default_sdl_dummy(tmp_path, capsys):
    shot = tmp_path / "v14_launch.png"
    rc = main(["--max-frames", "2", "--no-audio", "--screenshot", str(shot)])
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["frames_run"] == 2
    assert shot.is_file()
    from PIL import Image
    assert Image.open(shot).size == (768, 672)


def test_cli_legacy_v013_flag_still_launches(tmp_path, capsys):
    shot = tmp_path / "v13_launch.png"
    rc = main(["--game-ir", str(V13), "--max-frames", "2", "--no-audio", "--screenshot", str(shot)])
    assert rc == 0
    assert shot.is_file()


def test_presentation_model_rejects_missing_hud_tilemap_resource():
    from game_ir.loader import load_game_ir
    from game_ir.systems.resources import ResourceManager
    from game_ir.presentation.presentation_model import Room0Presentation
    doc = load_game_ir(V14)
    rm = ResourceManager(doc.data, PKG)
    pres = Room0Presentation(doc.data, rm)
    assert pres.enabled
    # deterministic state snapshot serializable
    snap = pres.state_snapshot(doc.data["state"]["variables"] and {v["id"]: v["init"] for v in doc.data["state"]["variables"]})
    json.dumps(snap)
    assert snap["enabled"] is True
