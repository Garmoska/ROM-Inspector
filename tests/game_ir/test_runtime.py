from __future__ import annotations
from game_ir_fixtures import *  # noqa: F401,F403 (fixtures + sys.path setup)
import copy
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

from game_ir.adapters.headless import run_headless
from game_ir.errors import GameIrRuntimeError
from game_ir.loader import load_scenario, scenario_actions_by_tick
from game_ir.runtime.engine import Engine
from game_ir.systems.audio import HeadlessAudioSink
from game_ir.systems.render import Renderer
from game_ir.systems.resources import ResourceManager

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
VERTICAL = PHASE8 / "vertical_slice"
IR_PATH = VERTICAL / "game_ir.json"
SCENARIO_PATH = VERTICAL / "scenario.json"
EXPECTED_FINAL_HASH = "33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140"


def make_engine(ir_doc, resources):
    return Engine(ir_doc.data, resources, audio_sink=HeadlessAudioSink())


def replay(ir_doc, resources, scenario):
    eng = make_engine(ir_doc, resources)
    acts = scenario_actions_by_tick(scenario)
    states = [dict(eng.vars)]
    for t in range(1, int(scenario["ticks"]) + 1):
        eng.step(acts[t])
        states.append(dict(eng.vars))
    return eng, states


def test_initial_state_and_entity_setup(ir_doc, resources):
    eng = make_engine(ir_doc, resources)
    v = eng.vars
    assert v["frame"] == 1 and v["input_raw"] == 0
    assert v["player.world_x"] == 0x00A0 and v["player.screen_x"] == 0x80 and v["player.screen_y"] == 0xB0
    assert v["scroll.left_x"] == 0x20 and v["scroll.map_col"] == 9 and v["scroll.ring_col"] == 0x20
    assert v["player.anim_state"] == 0 and v["player.anim_tile"] == 0
    assert v["player.grounded"] == 1 and v["player.vel_y"] == 0x0F
    assert v["script.flag_word"] == 0xFF and v["pickup.pending"] == 0
    assert v["score"] == 0 and v["lives"] == 2 and v["last_sfx_id"] == 0
    # initial events include the room-0 music start from static room data
    assert [e["event"] for e in eng.events if e["type"] == "music"] == ["music.start"]


def test_input_sampling_and_decoding(ir_doc, resources):
    eng = make_engine(ir_doc, resources)
    eng.step(["left"])
    assert eng.vars["input_raw"] == 0x02
    assert eng.vars["input.left"] == 1 and eng.vars["input.right"] == 0
    assert eng.vars["dir.request"] == 0xFF and eng.vars["dir.active"] == 0xFF
    eng2 = make_engine(ir_doc, resources)
    eng2.step(["left", "a"])
    assert eng2.vars["input_raw"] == 0x82
    assert eng2.vars["input.a"] == 1 and eng2.vars["input.left"] == 1
    # both directions: Left wins in $85D2
    eng3 = make_engine(ir_doc, resources)
    eng3.step(["left", "right"])
    assert eng3.vars["input_raw"] == 0x03 and eng3.vars["input.left"] == 1 and eng3.vars["input.right"] == 0


def test_movement_jump_collision_interaction_timeline(ir_doc, resources, scenario):
    eng, states = replay(ir_doc, resources, scenario)
    s = states
    # horizontal acceleration and camera-follow scroll
    assert s[1]["player.world_x"] == 160 and s[1]["accel"] == 0
    assert s[2]["player.world_x"] == 159 and s[2]["accel"] == 1 and s[2]["scroll.pending"] == 0xFF
    assert s[10]["player.world_x"] == 150 and s[10]["accel"] == 9
    assert s[48]["player.world_x"] == 92 and s[48]["player.screen_x"] == 94
    # jump
    assert s[49]["player.anim_state"] == 4 and s[49]["player.vel_y"] == 241 and s[49]["player.grounded"] == 0
    assert s[49]["player.screen_y"] == 172 and s[49]["player.screen_x"] == 92
    # pickup trigger at tick 53
    assert s[53]["script.flag_word"] == 0xFE and s[53]["pickup.pending"] == 1
    trig = [e for e in eng.events if e["type"] == "emit" and e["event"] == "script_object.triggered"]
    assert len(trig) == 1 and trig[0]["tick"] == 53 and trig[0]["values"]["entry"] == 0
    # landing on the table at y=144
    assert s[72]["player.grounded"] == 1 and s[72]["player.screen_y"] == 144
    assert s[72]["player.anim_state"] == 4  # jump animation still completing
    # pickup animation state after jump script completes
    assert s[88]["player.anim_state"] == 0x1C and s[88]["player.anim_index"] == 0
    assert s[88]["pickup.pending"] == 0
    # score +2 x4 and SFX 9
    score_events = [e for e in eng.events if e["type"] == "score"]
    assert [(e["tick"], e["amount"], e["score"]) for e in score_events] == [(92, 2, 2), (93, 2, 4), (94, 2, 6), (95, 2, 8)]
    sounds = [(e["tick"], e["sfx_id"]) for e in eng.events if e["type"] == "sound"]
    assert sounds == [(95, 9), (103, 9), (111, 9), (119, 9), (127, 9), (135, 9), (143, 9), (151, 9)]
    assert s[95]["score"] == 8 and s[95]["last_sfx_id"] == 9
    # final state
    f = s[250]
    assert f["player.world_x"] == 32 and f["player.screen_x"] == 34 and f["player.screen_y"] == 144
    assert f["player.anim_state"] == 0 and f["score"] == 8 and f["script.flag_word"] == 0xFE
    assert f["scroll.left_x"] == 0 and f["scroll.boundary"] == 2
    assert f["pickup.pending"] == 0 and f["player.grounded"] == 1
    assert not [e for e in eng.events if e["type"] == "emit" and e["event"].startswith("unresolved")]
    assert eng.state_hash() == EXPECTED_FINAL_HASH


def test_collision_wall_and_table_constraints(ir_doc, resources, scenario):
    tm = resources.collision_map("tilemap.room0")
    assert tm.width == 60 and tm.height == 24
    assert tm.collision[22 * 60 + 3] == 1  # floor
    assert tm.collision[18 * 60 + 6] == 1  # table top
    assert tm.collision[15 * 60 + 6] == 0  # air
    eng, s = replay(ir_doc, resources, scenario)
    # horizontal collision at the table edge during the jump (camera cannot advance past row 18 table face)
    assert s[52]["player.world_x"] == 84 and s[53]["player.world_x"] == 84  # blocked on trigger tick
    # left room boundary clamp: scroll left edge stops at 0 and screen X shifts left
    assert s[250]["scroll.left_x"] == 0 and s[250]["scroll.boundary"] == 2
    assert s[250]["player.screen_x"] == 34 and s[250]["player.world_x"] == 32
    # vertical collision: land on table at y=144 instead of floor y=176
    assert s[72]["player.screen_y"] == 144 and s[250]["player.screen_y"] == 144


def test_animation_stepping_and_semantic_oam(ir_doc, resources, scenario):
    renderer = Renderer(ir_doc.data, resources)
    eng = make_engine(ir_doc, resources)
    acts = scenario_actions_by_tick(scenario)
    for t in range(1, 54):
        eng.step(acts[t])
    # on trigger tick the object is still drawn (draw-before-overlap rule)
    oam53 = renderer.build_semantic_oam(eng.vars, events=eng.events, current_tick=53)["sources"]
    assert len(oam53["sprite.script_object_0"]) == 4
    assert oam53["sprite.script_object_0"][0][1] == 0xCF and oam53["sprite.script_object_0"][1][1] == 0xD1
    assert oam53["sprite.script_object_0"][2][1] == 0xD0 and oam53["sprite.script_object_0"][3][1] == 0xD2
    assert len(oam53["sprite.player"]) == 7
    eng.step(acts[54])
    oam54 = renderer.build_semantic_oam(eng.vars, events=eng.events, current_tick=54)["sources"]
    assert oam54["sprite.script_object_0"] == []
    # idle composite player (frames 0/1 + frame 2) produces 10 sprites
    eng0 = make_engine(ir_doc, resources)
    oam0 = renderer.build_semantic_oam(eng0.vars, events=eng0.events, current_tick=0)["sources"]
    assert len(oam0["sprite.player"]) == 10
    assert len(oam0["sprite.decor_key"]) == 4
    # animation step interval 4 controlled by frame counter
    assert eng.tick == 54


def test_renderer_hud_score_and_pixels(ir_doc, resources, scenario):
    renderer = Renderer(ir_doc.data, resources)
    eng = make_engine(ir_doc, resources)
    acts = scenario_actions_by_tick(scenario)
    for t in range(1, 96):
        eng.step(acts[t])
    hud = renderer.visible_hud_tiles(eng.vars)
    assert hud["tiles"][3][5:9] == [0xD4 + 0, 0xD4 + 0, 0xD4 + 0, 0xD4 + 8]
    assert hud["tiles"][3][23:25] == [0xD3, 0xD3]
    frame = renderer.render(eng.vars, events=eng.events, current_tick=95)
    assert frame.width == 256 and frame.height == 224
    assert len(frame.rgb) == 256 * 224 * 3 and len(frame.color_indices) == 256 * 224
    # background is non-empty and HUD backdrop differs from playfield content
    assert len(set(frame.color_indices)) > 3
    out = run_headless(IR_PATH, SCENARIO_PATH, ticks=95, render_checkpoints=[95])
    assert out["final_state"]["score"] == 8


def test_deterministic_execution_and_headless_cli(tmp_path):
    out1 = run_headless(IR_PATH, SCENARIO_PATH, ticks=40)
    out2 = run_headless(IR_PATH, SCENARIO_PATH, ticks=40)
    assert out1["state_hashes"] == out2["state_hashes"]
    assert out1["events"] == out2["events"]
    assert out1["final_state_sha256"] == out2["final_state_sha256"]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    p = subprocess.run([sys.executable, str(REPO_ROOT / "runtime/run_vertical_slice.py"), "--headless", "--ticks", "250"],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    res = json.loads(p.stdout)
    assert res["final_state_sha256"] == EXPECTED_FINAL_HASH
    assert res["score"] == 8 and res["flag_word"] == 254
    assert res["sounds"][0] == [95, 9] and len(res["sounds"]) == 8


def test_runtime_errors_on_invalid_variable(ir_doc, resources):
    bad = copy.deepcopy(ir_doc.data)
    proc = bad["behaviors"]["procedures"]["fine_scroll_correction"]
    proc["steps"][0]["then"][0]["target"] = "ghost.var"
    eng = Engine(bad, resources)
    with pytest.raises(GameIrRuntimeError):
        eng.step([])
