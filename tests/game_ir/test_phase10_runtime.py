from __future__ import annotations
from phase10_fixtures import *  # noqa: F401,F403
import json
import subprocess
import sys
import pytest

from game_ir.runtime.engine import Engine, s8


def _fresh(ir_doc, resources):
    return Engine(ir_doc.data, resources)


def _op(ir, proc_name, op_name):
    def walk(steps):
        for ins in steps:
            if ins.get("op") == op_name:
                return ins
            for k in ("then", "else", "body"):
                if isinstance(ins.get(k), list):
                    r = walk(ins[k])
                    if r is not None:
                        return r
        return None
    return walk(ir["behaviors"]["procedures"][proc_name]["steps"])


# Single-call $FC9E transitions observed in the natural reference capture (verification vectors).
RNG_VECTORS = [
    ((141, 170, 176), (77, 254, 88)),
    ((77, 254, 88), (101, 250, 172)),
    ((101, 250, 172), (61, 78, 214)),
    ((93, 63, 181), (199, 126, 90)),
    ((199, 126, 90), (113, 82, 173)),
    ((113, 82, 173), (69, 23, 86)),
    ((69, 23, 86), (167, 151, 43)),
    ((167, 151, 43), (99, 158, 21)),
]


def test_rng_step_matches_original_vectors(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    for (a, b, c), expected in RNG_VECTORS:
        eng.set("rng.a", a); eng.set("rng.b", b); eng.set("rng.c", c)
        eng._rng_step(["rng.a", "rng.b", "rng.c"], "tmp.rng")
        assert (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c")) == expected
        assert eng.get("tmp.rng") == (expected[1] ^ expected[2])


def test_t02_overlap_toggle_handlers(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = _op(ir_doc.data, "t02_dispatch", "t02_handlers_tick")
    eng.set("scene.room_id", 14)
    eng.set("script.flag_word7", 0xFF)
    eng.set("pickup.pending", 0)
    eng.set("scroll.left_x", 713 & 0xFF); eng.set("scroll.left_x_hi", 713 >> 8)
    eng.set("player.world_x", 841); eng.set("player.screen_y", 176)
    eng.exec_instruction(ins)
    assert eng.get("script.flag_word7") == 0xEF  # entry 60 bit4
    assert eng.get("pickup.pending") == 1
    assert eng.get("tmp.result") == 1
    trig = [e for e in eng.events if e.get("event") == "t02.object_triggered"]
    assert trig[-1]["values"] == {"entry_index": 60, "handler_index": 3, "parameter": 8, "flag_word": 0xEF}
    # bit cleared -> not drawn/triggered again
    eng.set("pickup.pending", 0)
    eng.exec_instruction(ins)
    assert eng.get("script.flag_word7") == 0xEF and eng.get("pickup.pending") == 0 and eng.get("tmp.result") == 0
    # entry 59 (handler 2, X=377): visible only in the $FF page margin; jump overlap at feet 140
    eng.set("pickup.pending", 0)
    eng.set("scroll.left_x", 384 & 0xFF); eng.set("scroll.left_x_hi", 384 >> 8)
    eng.set("player.world_x", 382); eng.set("player.screen_y", 140)
    eng.exec_instruction(ins)
    assert eng.get("script.flag_word7") == 0xE7  # bit3 cleared too
    assert eng.get("pickup.pending") == 1
    trig = [e for e in eng.events if e.get("event") == "t02.object_triggered"]
    assert trig[-1]["values"]["entry_index"] == 59 and trig[-1]["values"]["handler_index"] == 2
    # wrong position: no toggle
    eng.set("pickup.pending", 0)
    eng.set("player.world_x", 300); eng.set("player.screen_y", 140)
    eng.exec_instruction(ins)
    assert eng.get("script.flag_word7") == 0xE7 and eng.get("pickup.pending") == 0


def test_t02_oscillating_meter_object_semantics(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = _op(ir_doc.data, "t02_dispatch", "t02_handlers_tick")
    eng.set("scene.room_id", 14)
    eng.set("script.flag_word7", 0xFF)
    eng.set("scroll.left_x", 400 & 0xFF); eng.set("scroll.left_x_hi", 400 >> 8)  # object 25 at world X 400 visible
    eng.set("player.world_x", 100); eng.set("player.screen_y", 184)  # far from overlap
    rng0 = (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c"))
    eng.exec_instruction(ins)
    # initial state y=0 clamps to min_y (52), dir stays 0, RNG advances while idle
    assert eng.get("t02.room0e.param25.y") == 52
    assert eng.get("t02.room0e.param25.dir") == 0
    assert (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c")) != rng0
    # moving down 1 px/frame
    eng.set("t02.room0e.param25.y", 60); eng.set("t02.room0e.param25.dir", 1)
    eng.exec_instruction(ins)
    assert eng.get("t02.room0e.param25.y") == 61 and eng.get("t02.room0e.param25.dir") == 1
    # overshoot above max clamps to max and resets direction
    eng.set("t02.room0e.param25.y", 147); eng.set("t02.room0e.param25.dir", 1)
    eng.exec_instruction(ins)
    assert eng.get("t02.room0e.param25.y") == 146 and eng.get("t02.room0e.param25.dir") == 0
    # visibility margin: object skipped when off-screen by more than 8 px (state unchanged)
    eng.set("t02.room0e.param25.y", 100); eng.set("t02.room0e.param25.dir", 1)
    eng.set("scroll.left_x", 409 & 0xFF); eng.set("scroll.left_x_hi", 409 >> 8)
    eng.exec_instruction(ins)
    assert eng.get("t02.room0e.param25.y") == 100
    # overlap + value==display -> meter_add(+20) via $F328 with SFX 19 and B5=8
    eng.set("scroll.left_x", 400 & 0xFF); eng.set("scroll.left_x_hi", 400 >> 8)
    eng.set("t02.room0e.param25.y", 140); eng.set("t02.room0e.param25.dir", 1)  # cur becomes 141 -> center_y 161
    eng.set("player.world_x", 405); eng.set("player.screen_y", 160)
    eng.set("meter.value", 20); eng.set("meter.display", 20); eng.set("meter.timer", 0)
    eng.set("player.mode", 0); eng.set("player.b5", 0); eng.events.clear()
    eng.exec_instruction(ins)
    assert eng.get("t02.room0e.param25.y") == 141
    assert eng.get("meter.value") == 40 and eng.get("meter.display") == 21 and eng.get("meter.timer") == 100
    assert eng.get("player.b5") == 8 and eng.get("last_sfx_id") == 19
    sounds = [e for e in eng.events if e.get("type") == "sound"]
    assert len(sounds) == 1 and sounds[0]["sfx_id"] == 19
    # value != display -> no meter add
    eng.set("meter.value", 41); eng.set("meter.display", 20)
    eng.set("t02.room0e.param25.y", 140); eng.set("t02.room0e.param25.dir", 1)
    eng.events.clear()
    eng.exec_instruction(ins)
    assert eng.get("meter.value") == 41 and not [e for e in eng.events if e.get("type") == "sound"]


def test_t13_world_objects_room0e_and_room0(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = _op(ir_doc.data, "world_objects", "world_objects_tick")
    eng.set("scene.room_id", 14)
    eng.set("player.world_x", 512); eng.set("player.screen_y", 184)
    eng.set("player.anim_state", 0x11); eng.set("player.anim_index", 0)
    eng.set("queue.timer0", 0); eng.set("dialog.active", 0)
    eng.set("t13.record_60_active", 1); eng.set("t13.record_11_active", 1)
    eng.exec_instruction(ins)
    assert eng.get("t13.record_60_active") == 0 and eng.get("t13.record_11_active") == 1
    assert eng.get("t13.record_07_active") == 1
    assert (eng.get("queue.a0"), eng.get("queue.b0"), eng.get("queue.timer0"), eng.get("queue.f2")) == (8, 60, 1, 1)
    pick = [e for e in eng.events if e.get("event") == "object.picked_up"]
    assert pick[-1]["values"] == {"object_index": 8, "record_index": 60}
    assert [e for e in eng.events if e.get("type") == "sound"][-1]["sfx_id"] == 12
    # walking state (0) never triggers a T13 pickup
    eng.set("t13.record_11_active", 1); eng.set("player.world_x", 299); eng.set("player.screen_y", 152)
    eng.set("player.anim_state", 0); eng.set("queue.timer0", 0); eng.events.clear()
    eng.exec_instruction(ins)
    assert eng.get("t13.record_11_active") == 1 and not [e for e in eng.events if e.get("event") == "object.picked_up"]
    # jumping with B held (state 3..5) triggers pickup: record 11 at (300,136), feet 152
    eng.set("player.anim_state", 4); eng.set("input_raw", 0x40)
    eng.exec_instruction(ins)
    assert eng.get("t13.record_11_active") == 0 and (eng.get("queue.a0"), eng.get("queue.b0")) == (5, 11)
    # Room 0 key (record 9) still works in Room 0
    eng.set("scene.room_id", 0); eng.set("t13.record_09_active", 1)
    eng.set("player.world_x", 104); eng.set("player.screen_y", 44)
    eng.set("player.anim_state", 0x11); eng.set("player.anim_index", 0); eng.set("queue.timer0", 0); eng.events.clear()
    eng.exec_instruction(ins)
    assert eng.get("t13.record_09_active") == 0 and (eng.get("queue.a0"), eng.get("queue.b0")) == (4, 9)


def test_room_visit_reward(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = _op(ir_doc.data, "start_scene_transition", "room_visit_reward")
    eng.set("scene.room_id", 14)
    eng.set("progress.visit_byte1", 0); eng.set("score", 0)
    eng.exec_instruction(ins)
    assert eng.get("progress.visit_byte1") == 0x40 and eng.get("score") == 10
    assert [e for e in eng.events if e.get("type") == "score"][-1]["amount"] == 10
    eng.exec_instruction(ins)
    assert eng.get("score") == 10  # already visited
    eng.set("scene.room_id", 0); eng.set("score", 0)
    eng.exec_instruction(ins)
    assert eng.get("score") == 0 and eng.get("progress.visit_byte0") == 1  # Room 0 visited at boot


def test_deferred_song_request_and_loading_ticks(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    eng.events.clear(); eng.trace.events.clear()
    op = _op(ir_doc.data, "nmi_tick", "audio_deferred_song_tick")
    eng.set("audio.desired_song", 8); eng.set("audio.current_song", 11); eng.set("audio.song_countdown", 2)
    eng.exec_instruction(op)
    assert eng.get("audio.song_countdown") == 1 and not [e for e in eng.events if e.get("type") == "music"]
    eng.exec_instruction(op)
    assert eng.get("audio.song_countdown") == 0 and eng.get("audio.current_song") == 8
    mus = [e for e in eng.events if e.get("type") == "music"]
    assert len(mus) == 1 and mus[0]["music_id"] == 8 and mus[0]["resource"] is None
    eng.exec_instruction(op)
    assert len([e for e in eng.events if e.get("type") == "music"]) == 1  # countdown 0 -> idle
    # NMI work also executes on a loading tick; frame does not advance
    eng.set("scene.loading", 1); eng.set("scene.load_ticks_left", 3)
    eng.set("audio.desired_song", 8); eng.set("audio.current_song", 11); eng.set("audio.song_countdown", 1)
    eng.set("frame", 10); eng.events.clear()
    eng.step(set())
    assert eng.get("audio.current_song") == 8 and eng.get("frame") == 10
    assert eng.get("scene.loading") == 1 and eng.get("scene.load_ticks_left") == 2
    assert [e for e in eng.events if e.get("type") == "music"][0]["music_id"] == 8


def test_b8c5_ambient_state_machine(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    op = _op(ir_doc.data, "ambient_b8c5_tick", "b8c5_ambient_tick")

    def base():
        eng.set("ambient.lock", 0); eng.set("ambient.star_timer", 0); eng.set("ambient.seq", 0)
        eng.set("ambient.effect", 3); eng.set("ambient.timer", 0)
        eng.set("ambient.x_lo", 178); eng.set("ambient.x_hi", 2); eng.set("ambient.y", 38)
        eng.set("ambient.room", 14); eng.set("ambient.cooldown", 0)
        eng.set("rng.a", 0x8D); eng.set("rng.b", 0xAA); eng.set("rng.c", 0xB0)

    # timer 0 advances the sequence: ((0+1)<<1)=2 -> effect 2, duration table[3]=104; effect 2 moves +1 x on even frames
    base()
    eng.set("frame", 0)
    eng.exec_instruction(op)
    assert eng.get("ambient.effect") == 2 and eng.get("ambient.seq") == 1 and eng.get("ambient.timer") == 103
    assert eng.get("ambient.x_lo") == 179
    assert (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c")) != (0x8D, 0xAA, 0xB0)  # frame&15==0 RNG call
    # effect 3 (y-wrap effect): x++ every even frame; y++ every 4th frame; at y=$AA wraps to 9 and room++
    base()
    eng.set("ambient.effect", 3); eng.set("ambient.timer", 10); eng.set("ambient.seq", 1)
    eng.set("ambient.y", 0xA9)
    eng.set("frame", 4)  # even and &3==0
    eng.exec_instruction(op)
    assert eng.get("ambient.timer") == 9
    assert eng.get("ambient.y") == 9 and eng.get("ambient.room") == 15
    assert eng.get("ambient.x_lo") == 0x33 and eng.get("ambient.x_hi") == 3  # x+1 then +$80 with carry
    eng.set("ambient.timer", 10); eng.set("ambient.x_lo", 178); eng.set("ambient.y", 38)
    eng.set("frame", 6)  # even, &3==2 -> no y change
    eng.exec_instruction(op)
    assert eng.get("ambient.x_lo") == 179 and eng.get("ambient.y") == 38
    # odd frames skip the non-9/10/11/12 effect update entirely
    eng.set("ambient.timer", 10); eng.set("ambient.x_lo", 178)
    eng.set("frame", 7)
    eng.exec_instruction(op)
    assert eng.get("ambient.timer") == 10 and eng.get("ambient.x_lo") == 178
    # star timer nonzero pauses the state machine and decrements on even frames only
    eng.set("ambient.star_timer", 5); eng.set("ambient.timer", 10); eng.set("ambient.x_lo", 178)
    eng.set("frame", 8)
    eng.exec_instruction(op)
    assert eng.get("ambient.star_timer") == 4 and eng.get("ambient.timer") == 10
    eng.set("frame", 9)
    eng.exec_instruction(op)
    assert eng.get("ambient.star_timer") == 4
    # effect sequence terminator $FF resets position to $02F4/$47 and restarts at seq=0 -> effect 2
    base()
    eng.set("ambient.seq", 49); eng.set("ambient.timer", 0); eng.set("ambient.effect", 3)
    eng.set("ambient.x_lo", 10); eng.set("ambient.x_hi", 1); eng.set("ambient.y", 66)
    eng.set("frame", 2)
    eng.exec_instruction(op)
    assert eng.get("ambient.seq") == 1 and eng.get("ambient.effect") == 2 and eng.get("ambient.timer") == 103
    assert eng.get("ambient.x_lo") == 0xF5 and eng.get("ambient.x_hi") == 0x02 and eng.get("ambient.y") == 0x47


def test_scene_transition_flag_255(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = _op(ir_doc.data, "inventory_and_use", "scene_transition_check")
    eng.set("scene.room_id", 14); eng.set("player.world_x", 720); eng.set("player.screen_y", 184)
    eng.set("progress.visited_flag0", 0)
    eng.exec_instruction(ins)
    assert eng.get("tmp.result") == 1 and eng.get("tmp.target_room") == 0
    assert (eng.get("tmp.spawn_x"), eng.get("tmp.spawn_y"), eng.get("tmp.transition_index")) == (430, 176, 8)
    eng.set("player.world_x", 711)  # exclusive lower bound (720-9)
    eng.exec_instruction(ins); assert eng.get("tmp.result") == 0
    eng.set("player.world_x", 720); eng.set("player.screen_y", 183)  # below trigger_y
    eng.exec_instruction(ins); assert eng.get("tmp.result") == 0
    # Room 0 record still requires visited flag 0 and an armed flag
    eng.set("scene.room_id", 0); eng.set("player.world_x", 430); eng.set("player.screen_y", 176)
    eng.set("progress.visited_flag0", 0)
    eng.exec_instruction(ins); assert eng.get("tmp.result") == 0
    eng.set("progress.visited_flag0", 1)
    eng.exec_instruction(ins)
    assert eng.get("tmp.result") == 1 and eng.get("tmp.target_room") == 14 and eng.get("tmp.spawn_x") == 720


def test_scene_load_save_reset_queue_b_persistence(ir_doc, resources):
    eng = _fresh(ir_doc, resources)
    ins = dict(_op(ir_doc.data, "scene_load_step", "scene_load_save_reset"))
    eng.set("scene.room_id", 0)
    eng.set("queue.a0", 0); eng.set("queue.a1", 0); eng.set("queue.a2", 5); eng.set("queue.a3", 8)
    eng.set("queue.b0", 0); eng.set("queue.b1", 0); eng.set("queue.b2", 11); eng.set("queue.b3", 60)
    eng.exec_instruction(ins)
    assert [eng.get(f"queue.a{i}") for i in range(4)] == [0, 1, 2, 3]
    assert [eng.get(f"queue.b{i}") for i in range(4)] == [0, 0, 11, 60]  # B persists (v0.10)
    ins2 = dict(ins); ins2.pop("reset_queue_b")  # v0.9 default resets both
    eng.exec_instruction(ins2)
    assert [eng.get(f"queue.b{i}") for i in range(4)] == [0, 0, 0, 0]


def test_draw_time_player_capture_and_override(replay):
    snaps = replay["snapshots"]
    # tick 1251 (frame 2150): walking, B5=8 -> renderer adds +5 frames for tiles $13-$17; draw snapshot equals live state
    s = snaps[1251]
    assert (s["player.anim_state"], s["player.anim_tile"], s["player.b5"]) == (1, 21, 8)
    assert (s["player.draw_anim_state"], s["player.draw_anim_tile"], s["player.draw_b5"]) == (1, 21, 8)
    # tick 1293 (frame 2192): $874F resets B5 to 0 after the player was drawn with B5=8
    s = snaps[1293]
    assert s["player.b5"] == 0 and s["player.draw_b5"] == 8
    # tick 1301 (frame 2200): B action sets state $10 after the player draw; draw snapshot keeps idle state
    s = snaps[1301]
    assert s["player.anim_desired"] == 16 and s["player.draw_anim_state"] == 0
    assert s["player.draw_anim_tile"] == 1


def test_all_three_scenarios_execute_with_updated_runtime(replay, scenario):
    from game_ir.adapters.headless import run_headless
    out8 = run_headless(PHASE8_IR_PATH, REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/scenario.json")
    out9 = run_headless(PHASE9_IR_PATH, PHASE9_SCENARIO_PATH)
    assert out8["final_state_sha256"] == "33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140"
    assert out9["final_state_sha256"] == "659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358"
    final = replay["snapshots"][-1]
    exp = scenario["expected_semantics"]
    assert final["scene.room_id"] == exp["final_room"]
    assert final["player.world_x"] == exp["final_player_world_x"]
    assert final["player.screen_x"] == exp["final_player_screen_x"]
    assert final["player.screen_y"] == exp["final_player_screen_y"]
    assert final["score"] == exp["final_score"]
    assert final["script.flag_word"] == exp["final_flag_word_room0"]
    assert final["script.flag_word7"] == exp["final_flag_word7_room0e"]
    assert final["t13.record_09_active"] == 0 and final["t13.record_11_active"] == 0 and final["t13.record_60_active"] == 0
    assert final["t13.record_07_active"] == 1
    assert (final["scroll.left_x_hi"] << 8) | final["scroll.left_x"] == exp["final_scroll_left"]
    assert final["scene.room_ready"] == exp["final_room_ready"]
    assert final["progress.visit_byte1"] == 64


def test_runtime_is_deterministic(replay, ir_doc, resources, scenario):
    from game_ir.loader import scenario_actions_by_tick
    actions = scenario_actions_by_tick(scenario)
    eng2 = Engine(ir_doc.data, resources)
    for t in range(1, int(scenario["ticks"]) + 1):
        eng2.step(actions[t])
    assert eng2.state_hash() == replay["engine"].state_hash()
    assert eng2.trace.state_hashes == replay["engine"].trace.state_hashes
    assert eng2.events == replay["events"]
