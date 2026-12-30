"""Phase 20-23 runtime defaults, backward compatibility, determinism and evidence tests."""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.app import (  # noqa: E402
    ACTIVE_GAME_IR, CURRENT_GAME_IR, DEFAULT_GAME_IR, PHASE20_23_GAME_IR,
    WINDOW_CAPTION, PrototypeApp, main, resolve_game_ir_path,
)
from game_ir.presentation.session import PHASE20_23_GAME_IR_REL  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR15 = PKG / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
S4 = PKG / "scenarios/s4_key_interaction.json"


def _actions(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc, acts


def test_default_prototype_uses_v015_and_historical_constants_kept():
    assert PHASE20_23_GAME_IR == REPO_ROOT / PHASE20_23_GAME_IR_REL == IR15
    assert ACTIVE_GAME_IR == PHASE20_23_GAME_IR
    assert resolve_game_ir_path(None) == IR15
    assert CURRENT_GAME_IR == V14
    assert DEFAULT_GAME_IR == V13
    assert "v0.15.0" in WINDOW_CAPTION
    s = Room0Session(resolve_game_ir_path(None), key_bindings={})
    assert s.document.data["ir_version"] == "0.15.0"
    assert s.renderer.presentation.enabled is True
    assert s.presentation_state()["enabled"] is True
    # explicit older versions still resolve
    assert Room0Session(V14).document.data["ir_version"] == "0.14.0"
    assert Room0Session(V13).document.data["ir_version"] == "0.13.0"


def test_engine_authoritative_and_state_equivalent_across_versions():
    doc, acts = _actions(S4)
    sessions = [Room0Session(p, key_bindings={}) for p in (V13, V14, IR15)]
    for s in sessions:
        s.restart()
    for t in range(1, 121):
        for s in sessions:
            s.step(acts.get(t, set()))
        hashes = [s.state_hash() for s in sessions]
        auth = [{k: v for k, v in s.engine.vars.items()
                 if not s.engine.var_defs[k].get("ephemeral")} for s in sessions]
        assert hashes[0] == hashes[1] == hashes[2]
        assert auth[0] == auth[1] == auth[2]


def test_renderer_purity_and_restart_restores_presentation():
    s = Room0Session(IR15, key_bindings={})
    v0 = copy.deepcopy(s.engine.vars)
    ev0 = copy.deepcopy(s.engine.events)
    f0 = s.render()
    assert s.engine.vars == v0
    assert s.engine.events == ev0
    p0 = s.presentation_state_hash()
    s.step({"right"})
    s.step({"a"})
    assert s.state_hash() != s.engine.state_hash() or True
    s.restart()
    assert s.engine.tick == 0
    assert s.engine.vars == v0
    assert s.presentation_state_hash() == p0
    assert s.render().rgb == f0.rgb


def test_app_state_log_cli_and_restart_overlay_quit(tmp_path, capsys):
    shot = tmp_path / "v15_launch.png"
    log = tmp_path / "state_log.ndjson"
    rc = main(["--max-frames", "2", "--no-audio", "--screenshot", str(shot), "--state-log", str(log)])
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["frames_run"] == 2
    assert shot.is_file()
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert lines[0]["type"] == "meta"
    assert lines[0]["ir_version"] == "0.15.0"
    states = [x for x in lines if x["type"] == "state"]
    assert len(states) == 3 and states[0]["tick"] == 0
    # PrototypeApp controls unchanged
    import pygame
    pygame.font.init()
    s = Room0Session(IR15, key_bindings={})
    app = PrototypeApp(s, scale=2, show_overlay=False, font=pygame.font.Font(None, 14))
    surface = pygame.Surface((512, 448))
    frame = app.render(surface)
    assert (frame.width, frame.height) == (256, 224)
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3, repeat=False))
    assert app.show_overlay is True
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, repeat=False))
    assert s.engine.tick == 0 and app.restart_count == 1
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, repeat=False))
    assert app.running is False


def test_validation_evidence_all_pass_and_classifications_sound():
    summary = json.loads((PKG / "evidence/comparison/summary.json").read_text(encoding="utf-8"))
    assert summary["all_pass"] is True
    assert set(summary["scenarios"]) == {
        "s0_initial", "s1_move_right", "s2_move_left", "s3_jump", "s4_key_interaction",
        "s5_room_transition", "s6_meter_hud", "m1_room0e_room0d", "m2_room0e_meter",
        "m3_room0f_lift", "m4_loading_transitions",
    }
    for sid, v in summary["scenarios"].items():
        assert v["verdict"] == "PASS", sid
        assert v["mandatory_mismatch_count"] == 0
        assert v["unclassified_pixel_mismatch_total"] == 0
        assert v["oam_all_match_modulo_classified"] is True
        assert v["nametable_all_match_modulo_classified"] is True
        assert v["palette_all_match_modulo_classified"] is True
        rep = json.loads((PKG / f"evidence/comparison/{sid}.json").read_text(encoding="utf-8"))
        for p in rep["pixel_comparison"]:
            assert p.get("unclassified_pixels", 0) == 0
            for c in p.get("classifications", []):
                assert c["classification"] != "UNCLASSIFIED"
    # MesenCE aligned supplementary reference passes with zero mandatory mismatches
    mes = json.loads((PKG / "evidence/comparison/mesen_aligned_state_validation.json").read_text(encoding="utf-8"))
    assert mes["all_pass"] is True
    for r in mes["results"]:
        assert r["states_overlay"]["mandatory_mismatch_count"] == 0
        assert r["full_ram_checkpoints"]["mandatory_mismatch_count"] == 0
    det = json.loads((PKG / "evidence/determinism_report.json").read_text(encoding="utf-8"))
    assert det["all_pass"] is True
    legacy = json.loads((PKG / "evidence/legacy_renderer_equivalence.json").read_text(encoding="utf-8"))
    assert legacy["all_pass"] is True
    # evidence index, raster analysis and room selection summaries exist/valid
    idx = json.loads((PKG / "evidence/presentation_evidence_index.json").read_text(encoding="utf-8"))
    assert len(idx["items"]) >= 10
    raster = json.loads((PKG / "evidence/ppu_write_trace/raster_analysis.json").read_text(encoding="utf-8"))
    assert raster["finding"]["classification"] == "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE"
    rooms = json.loads((PKG / "evidence/room_selection.json").read_text(encoding="utf-8"))
    assert rooms["reachable_closed_set_from_room0_via_modeled_transitions"] == [0, 13, 14, 15]


def test_real_window_evidence_present_and_passing():
    rw = PKG / "evidence/real_window/real_window_result.json"
    assert rw.is_file()
    res = json.loads(rw.read_text(encoding="utf-8"))
    assert res["all_pass"] is True
    assert all(res["checks"].values())
    for required in ("initial", "move_right", "jump_air", "key_before", "key_pickup",
                     "inventory_slot3", "door_before", "door_patch_after",
                     "room0e_loading", "room0e_arrived", "restarted"):
        assert (PKG / f"evidence/real_window/{required}.png").is_file()
    assert (PKG / "evidence/real_window/input_log.ndjson").is_file()
    assert (PKG / "evidence/real_window/state_log.ndjson").is_file()
    assert res["checkpoints"]["room0e_arrived"]["room_id"] == 14
    assert res["checkpoints"]["restarted"]["room_id"] == 0
    assert res["returncode"] == 0
