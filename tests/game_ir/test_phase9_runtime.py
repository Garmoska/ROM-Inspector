from __future__ import annotations
from phase9_fixtures import *  # noqa: F401,F403
import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

from game_ir.adapters.headless import run_headless
from game_ir.loader import scenario_actions_by_tick, validate_semantic_references
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
from game_ir.systems.render import Renderer
from phase9_fixtures import mutated_ir

EXPECTED_FINAL_HASH = "659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358"


def replay(ir_doc_or_data, resources, scenario, actions=None):
    data = ir_doc_or_data.data if hasattr(ir_doc_or_data, "data") else ir_doc_or_data
    eng = Engine(data, resources)
    acts = actions if actions is not None else scenario_actions_by_tick(scenario)
    states = [dict(eng.vars)]
    for t in range(1, int(scenario["ticks"]) + 1):
        eng.step(acts[t])
        states.append(dict(eng.vars))
    return eng, states


def test_initial_state_matches_phase8_baseline_plus_new_fields(ir_doc, resources):
    eng = Engine(ir_doc.data, resources)
    v = eng.vars
    assert ir_doc.data["ir_version"] == "0.9.0"
    assert v["frame"] == 1 and v["player.world_x"] == 160 and v["player.screen_x"] == 128 and v["player.screen_y"] == 176
    assert v["scene.room_id"] == 0 and v["scene.loading"] == 0 and v["scene.room_ready"] == 0
    assert v["object.room0.key_active"] == 1 and v["hud.life_icons"] == 2 and "lives" not in v
    assert v["queue.guard"] == 255 and v["progress.visited_flag0"] == 0
    assert [v[f"queue.a{i}"] for i in range(4)] == [0, 1, 2, 3]
    assert [v[f"queue.b{i}"] for i in range(4)] == [0, 0, 0, 0]
    assert v["room.script_start_index"] == 0 and v["room.script_end_index"] == 2


def test_key_acquisition_timeline(ir_doc, resources, scenario):
    eng, s = replay(ir_doc, resources, scenario)
    # B press at tick 308 enters action/use animation state 0x10
    assert s[308]["player.anim_state"] == 16 and s[308]["player.anim_index"] == 0
    assert s[331]["object.room0.key_active"] == 1 and s[331]["player.anim_state"] == 16
    # tick 332: state reaches 0x11 index 0, key overlay picked up, SFX 12, queue slot 0 loaded
    k = s[332]
    assert k["player.anim_state"] == 17 and k["player.anim_index"] == 0
    assert k["object.room0.key_active"] == 0
    assert (k["queue.a0"], k["queue.b0"], k["queue.timer0"], k["queue.f2"], k["last_sfx_id"]) == (4, 9, 2, 2, 12)
    assert [v for t, v in [(e["tick"], e["sfx_id"]) for e in eng.events if e["type"] == "sound"] if t == 332] == [12]
    assert [e for e in eng.events if e["type"] == "emit" and e["event"] == "object.picked_up"][0]["values"] == {"object_index": 4, "record_index": 9}
    # queue shifts every 25 frames
    assert (s[355]["queue.a1"], s[355]["queue.b1"], s[355]["queue.timer1"]) == (4, 9, 1)
    assert (s[379]["queue.a2"], s[379]["queue.b2"], s[379]["queue.timer2"]) == (4, 9, 1)
    assert (s[403]["queue.a3"], s[403]["queue.b3"]) == (4, 9)
    # after the pickup completes, player falls/walks right and reaches the door
    assert s[576]["player.world_x"] == 431 and s[576]["player.screen_y"] == 176 and s[576]["player.grounded"] == 1


def test_key_use_arms_door_and_scores(ir_doc, resources, scenario):
    eng, s = replay(ir_doc, resources, scenario)
    assert s[575]["progress.visited_flag0"] == 0 and s[575]["score"] == 0
    u = s[576]
    assert u["progress.visited_flag0"] == 1 and u["score"] == 2
    assert (u["queue.timer0"], u["queue.timer1"], u["queue.timer2"], u["queue.timer3"], u["queue.f2"]) == (1, 1, 1, 1, 1)
    assert u["queue.a0"] == 0 and u["queue.b0"] == 0 and u["queue.b3"] == 9
    assert u["last_sfx_id"] == 12
    assert [(e["tick"], e["sfx_id"]) for e in eng.events if e["type"] == "sound" and e["tick"] == 576] == [(576, 12)]
    assert [(e["tick"], e["amount"], e["score"]) for e in eng.events if e["type"] == "score" and e["tick"] == 576] == [(576, 2, 2)]
    assert [e for e in eng.events if e["type"] == "emit" and e["event"] == "item.used"][0]["values"] == {"rule_room": 0, "record_index": 9, "flag_index": 0}
    # at tick 600 the 25-frame queue shift clears slot 3, then F2 falls to 0 at tick 648
    assert (s[600]["queue.a3"], s[600]["queue.b3"]) == (0, 0)
    assert s[648]["queue.f2"] == 0
    # second B press (ticks 650-651) starts the door-entry animation state 0x10
    assert s[650]["player.anim_state"] == 16 and s[671]["player.anim_state"] == 16 and s[671]["player.anim_index"] == 6


def test_scene_transition_and_multi_tick_load(ir_doc, resources, scenario):
    eng, s = replay(ir_doc, resources, scenario)
    tr = s[672]
    assert tr["scene.room_id"] == 14 and tr["scene.loading"] == 1 and tr["scene.load_ticks_left"] == 14
    assert tr["player.world_x"] == 720 and tr["player.screen_y"] == 184 and tr["player.world_x_prev"] == 431
    assert tr["player.anim_state"] == 0 and tr["player.anim_index"] == 0 and tr["player.anim_tile"] == 0
    assert tr["score"] == 12 and tr["progress.visited_flag0"] == 1
    assert tr["loader.spawn_adjust_flag"] == 1 and tr["last_sfx_id"] == 15 and tr["scroll.fine"] == 0
    assert tr["scene.room_ready"] == 0 and tr["frame"] == 161
    evs = {(e["tick"], e["type"], e.get("event") or e.get("sfx_id")) for e in eng.events}
    assert (672, "sound", 15) in evs and (672, "score", None) in evs or any(e["type"] == "score" and e["tick"] == 672 and e["amount"] == 10 for e in eng.events)
    assert [e for e in eng.events if e["type"] == "emit" and e["event"] == "scene.transition"][0]["values"] == {"room": 14, "transition_index": 0, "spawn_x": 720}
    # tick 673: header + ring/fine initialization; frame counter frozen as the original main loop blocks in C500
    h = s[673]
    assert h["frame"] == 161 and h["room.width_blocks"] == 78 and h["loader.spawn_adjust_flag"] == 0
    assert (h["room.start_coord_lo"], h["room.start_coord_hi"], h["room.script_start_index"], h["room.script_end_index"]) == (128, 128, 54, 63)
    assert h["scroll.ring_col"] == 32 and h["scroll.fine"] == 0
    # tick 676: final scroll state computed by the C500 32-column + 32-iteration algorithm
    f = s[676]
    assert (f["scroll.map_col"], f["scroll.ring_col"], f["scroll.fine"]) == (26, 34, 16)
    assert (f["scroll.left_x"], f["scroll.left_x_hi"]) == (80, 2)
    assert f["player.screen_x"] == 128 and f["player.screen_x_prev"] == 128 and f["scroll.pending"] == 0 and f["scroll.boundary"] == 0
    # tick 685 completion: saved position + queue reset; tick 686 ready; tick 687 normal loop resumes
    c = s[685]
    assert (c["saved.player_world_x_lo"], c["saved.player_world_x_hi"], c["saved.player_screen_y"]) == (208, 2, 184)
    assert [c[f"queue.a{i}"] for i in range(4)] == [0, 1, 2, 3] and [c[f"queue.b{i}"] for i in range(4)] == [0, 0, 0, 0]
    assert c["scene.loading"] == 1 and c["scene.room_ready"] == 0 and c["frame"] == 161
    assert s[686]["scene.loading"] == 0 and s[686]["scene.room_ready"] == 1 and s[686]["frame"] == 161
    assert s[687]["frame"] == 162 and s[687]["scene.room_id"] == 14 and s[687]["player.screen_x"] == 128 and s[687]["player.screen_y"] == 184
    # score, flags, room state persist across the transition; room change resets transient key/queue only
    fin = s[850]
    assert fin["score"] == 12 and fin["progress.visited_flag0"] == 1 and fin["scene.room_ready"] == 1
    assert fin["object.room0.key_active"] == 0 and fin["player.world_x"] == 720 and fin["player.screen_x"] == 128 and fin["player.screen_y"] == 184
    assert eng.state_hash() == EXPECTED_FINAL_HASH
    assert not [e for e in eng.events if e["type"] == "emit" and e["event"].startswith("unresolved")]


def test_renderer_scenes_oam_and_hud(ir_doc, resources, scenario):
    renderer = Renderer(ir_doc.data, resources)
    eng = Engine(ir_doc.data, resources)
    acts = scenario_actions_by_tick(scenario)
    for t in range(1, 333):
        eng.step(acts[t])
    oam_pick = renderer.build_semantic_oam(eng.vars, events=eng.events, current_tick=332)["sources"]
    assert len(oam_pick["sprite.world_object_key"]) == 4 and oam_pick["sprite.world_object_key"][0][1] == 231
    eng.step(acts[333])
    oam_after = renderer.build_semantic_oam(eng.vars, events=eng.events, current_tick=333)["sources"]
    assert oam_after["sprite.world_object_key"] == []
    # replay to final room0e state
    eng2, s = replay(ir_doc, resources, scenario)
    fin = s[850]
    assert renderer.scene_for(fin)["id"] == "room_0e"
    bg = renderer.visible_background_tiles(fin)
    assert bg["left_x"] == 592 and bg["col0"] == 74
    assert bg["tiles"][0][:10] == [0x6A, 0x6B, 0x67, 0x68, 0x26, 0x27, 0x00, 0x00, 0x00, 0x00]
    hud = renderer.visible_hud_tiles(fin)
    assert hud["tiles"][3][5:9] == [0xD4, 0xD4, 0xD5, 0xD6]  # score 0012
    assert hud["tiles"][3][23:25] == [0xD3, 0xD3]  # static two life icons
    oam_fin = renderer.build_semantic_oam(fin, events=eng2.events, current_tick=850)["sources"]
    assert "sprite.world_object_key" not in oam_fin and "sprite.script_object_0" not in oam_fin
    assert len(oam_fin["sprite.player"]) == 10
    frame = renderer.render(fin, events=eng2.events, current_tick=850)
    assert frame.width == 256 and frame.height == 224 and len(frame.rgb) == 256 * 224 * 3


def test_runtime_determinism_and_headless_cli(tmp_path):
    out1 = run_headless(IR_PATH, SCENARIO_PATH)
    out2 = run_headless(IR_PATH, SCENARIO_PATH)
    assert out1["final_state_sha256"] == out2["final_state_sha256"] == EXPECTED_FINAL_HASH
    assert out1["state_hashes"] == out2["state_hashes"]
    assert out1["events"] == out2["events"]
    env = os.environ.copy(); env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, str(REPO_ROOT / "runtime/run_phase9.py"), "--headless", "--validate-only"],
                       cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 0 and json.loads(p.stdout)["valid"] is True


def test_phase8_regression_through_updated_runtime():
    out = run_headless(PHASE8_IR_PATH, PHASE8_SCENARIO_PATH)
    assert out["final_state_sha256"] == "33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140"
    assert out["final_state"]["score"] == 8 and out["final_state"]["script.flag_word"] == 254
    assert out["final_state"]["player.world_x"] == 32 and out["final_state"]["player.screen_x"] == 34 and out["final_state"]["player.screen_y"] == 144


# ---- synthetic edge cases on generalized constructs -------------------------
def test_transition_check_condition_edges(ir_doc, resources):
    eng = Engine(ir_doc.data, resources)
    op = {"op": "scene_transition_check", "room_id_var": "scene.room_id", "player_world_x_var": "player.world_x",
          "player_screen_y_var": "player.screen_y", "result_var": "tmp.result", "out_target_room_var": "tmp.target_room",
          "out_spawn_x_var": "tmp.spawn_x", "out_spawn_y_var": "tmp.spawn_y", "out_transition_index_var": "tmp.transition_index"}
    def check(x, y, flag):
        eng.set("progress.visited_flag0", flag); eng.set("player.world_x", x); eng.set("player.screen_y", y); eng.set("tmp.result", 0)
        eng.exec_instruction(op); return eng.get("tmp.result"), eng.get("tmp.target_room"), eng.get("tmp.spawn_x"), eng.get("tmp.spawn_y")
    assert check(430, 176, 0)[0] == 0          # requires armed visited flag
    assert check(421, 176, 1)[0] == 0          # F81A exclusive lower X bound (trigger_x-9 < x)
    assert check(422, 170, 1) == (1, 14, 720, 184)
    assert check(439, 196, 1)[0] == 1          # inclusive upper X and Y+extent bounds
    assert check(440, 176, 1)[0] == 0
    assert check(430, 169, 1)[0] == 0
    assert check(430, 197, 1)[0] == 0
    assert check(720, 176, 1)[0] == 0          # wrong position even when flag set


def test_inventory_queue_guard_synthetic(ir_doc, resources):
    eng = Engine(ir_doc.data, resources)
    op = {"op": "inventory_queue_tick", "timers": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
          "slots_a": ["queue.a0", "queue.a1", "queue.a2", "queue.a3"],
          "slots_b": ["queue.b0", "queue.b1", "queue.b2", "queue.b3"],
          "guard_var": "queue.guard", "f2_var": "queue.f2"}
    def run(guard):
        for i in range(4): eng.set(f"queue.timer{i}", 0); eng.set(f"queue.a{i}", 0); eng.set(f"queue.b{i}", 0)
        eng.set("queue.guard", guard); eng.set("queue.timer2", 24); eng.set("queue.timer1", 24); eng.set("queue.timer0", 24)
        eng.exec_instruction(op)
        return [eng.get(f"queue.timer{i}") for i in range(4)]
    # static guard $FF prevents slot-2 shift from restarting timer3; a zero guard restarts all timers
    assert run(0xFF) == [0, 1, 1, 0]
    assert run(0x00) == [0, 1, 1, 1]


def test_wrong_transition_position_prevents_transition(ir_doc, resources, scenario):
    data = mutated_ir(ir_doc, lambda d: d["scenes"][0]["scene_transitions"][0].__setitem__("trigger_x", 1000))
    eng, s = replay(data, resources, scenario)
    # The item-use rule shares the transition trigger geometry; with the trigger moved both
    # transition and item-use overlap fail, so flag/score stay 0.
    assert s[576]["progress.visited_flag0"] == 0 and s[576]["score"] == 0
    assert s[850]["scene.room_id"] == 0 and s[850]["object.room0.key_active"] == 0
    assert not [e for e in eng.events if e["type"] == "emit" and e["event"] in ("item.used", "scene.transition")]


def test_item_use_rule_requires_matching_inventory_record(ir_doc, resources, scenario):
    data = mutated_ir(ir_doc, lambda d: d["scenes"][0]["item_use_rules"][0].__setitem__("required_record_index", 8))
    eng, s = replay(data, resources, scenario)
    assert s[332]["object.room0.key_active"] == 0 and s[576]["progress.visited_flag0"] == 0 and s[576]["score"] == 0
    assert s[850]["scene.room_id"] == 0 and not [e for e in eng.events if e["type"] == "emit" and e["event"] == "scene.transition"]


def test_no_key_pickup_means_no_door_use_or_transition(ir_doc, resources, scenario):
    acts = scenario_actions_by_tick(scenario)
    for t in list(range(308, 310)):
        acts[t] = set(acts[t]) - {"b"}
    eng, s = replay(ir_doc, resources, scenario, actions=acts)
    assert s[332]["object.room0.key_active"] == 1
    assert s[576]["progress.visited_flag0"] == 0 and s[576]["score"] == 0
    assert s[850]["scene.room_id"] == 0 and s[850]["object.room0.key_active"] == 1
    assert not [e for e in eng.events if e["type"] == "emit" and e["event"] in ("object.picked_up", "item.used", "scene.transition")]
