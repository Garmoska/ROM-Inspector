from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import collections, json
from game_ir.loader import load_scenario
from game_ir.runtime.engine import Engine


def _events(events, typ=None, name=None):
    return [e for e in events if (typ is None or e.get("type") == typ) and (name is None or e.get("event") == name)]


def test_integrated_scenario_final_state(replay):
    fin = replay["snapshots"][-1]
    e = replay["engine"]
    assert e.state_hash() == "8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8"
    assert fin["scene.room_id"] == 14 and fin["scene.room_ready"] == 1
    assert fin["player.world_x"] == 1685 and fin["player.screen_y"] == 56
    assert fin["score"] == 48 and fin["meter.value"] == 20 and fin["meter.display"] == 20
    assert fin["script.flag_word7"] == 0x9F
    assert fin["t13.record_07_active"] == 0 and fin["t13.record_09_active"] == 0
    assert fin["t13.record_18_active"] == 30 and fin["t13.record_51_active"] == 240


def test_exit_list_transitions_and_load_timing(replay):
    snaps = replay["snapshots"]
    exits = _events(replay["events"], "emit", "scene.exit_transition")
    assert [(e["tick"], e["values"]["from_room"], e["values"]["room"], e["values"]["exit_kind"], e["values"]["world_x"]) for e in exits] == [
        (1080, 14, 13, 1, 452), (1195, 13, 14, 2, 526), (1380, 14, 13, 1, 996), (1623, 13, 14, 2, 1326)]
    assert exits[0]["values"]["screen_y"] == 187 and exits[1]["values"]["screen_y"] == 30
    # loading intervals: scripted load commit tick 672 runs 14 steps; exit loads run 13
    loading = [t for t, s in enumerate(snaps) if s["scene.loading"] != 0]
    starts = [t for t in loading if t == 0 or loading[loading.index(t) - 1] != t - 1]
    assert starts == [672, 1080, 1195, 1380, 1623]
    assert snaps[686]["scene.loading"] == 0 and snaps[686]["loader.exit_resume"] == 0
    for ready in (1093, 1208, 1393, 1636):
        assert snaps[ready]["scene.loading"] == 0 and snaps[ready]["loader.exit_resume"] == 1
        assert snaps[ready + 1]["loader.exit_resume"] == 0
        assert snaps[ready + 1]["player.world_x"] == snaps[ready]["player.world_x"]  # player_update skipped


def test_resume_input_hold_and_nmi_skip_rule(replay):
    snaps = replay["snapshots"]
    # no input sampling on resume tick: frame 2536 (tick 1637) holds raw=1, drops at tick 1638
    assert snaps[1636]["input_raw"] == 1 and snaps[1637]["input_raw"] == 1 and snaps[1638]["input_raw"] == 0
    # nmi skip only for first Room13->14 exit (commit world_x 526 < 1024) at resume tick 1209
    assert snaps[1208]["loader.exit_resume"] == 1 and snaps[1208]["loader.nmi_skip"] == 1
    assert snaps[1636]["loader.exit_resume"] == 1 and snaps[1636]["loader.nmi_skip"] == 0
    # audio state frozen over tick 1209 (frame 2108)
    assert snaps[1209]["audio.driver.tempo_counter"] == snaps[1208]["audio.driver.tempo_counter"]


def test_t13_t02_hidden_secret_and_score_events(replay):
    events = replay["events"]
    picks = _events(events, "emit", "object.picked_up")
    assert [(e["tick"], e["values"]["record_index"]) for e in picks] == [(332, 9), (1958, 7)]
    t02 = _events(events, "emit", "t02.object_triggered")
    assert [(e["tick"], e["values"]["entry_index"], e["values"]["handler_index"], e["values"]["parameter"]) for e in t02] == [
        (1989, 61, 2, 9), (2275, 62, 3, 9)]
    assert t02[0]["values"]["flag_word"] == 0xDF and t02[1]["values"]["flag_word"] == 0x9F
    scores = [(e["tick"], e["amount"], e["score"]) for e in _events(events, "score")]
    assert scores[:4] == [(576, 2, 2), (672, 10, 12), (913, 10, 22), (1080, 10, 32)]
    assert scores[-8:] == [(2030, 2, 34), (2031, 2, 36), (2032, 2, 38), (2033, 2, 40),
                           (2342, 2, 42), (2343, 2, 44), (2344, 2, 46), (2345, 2, 48)]
    # hidden secret at frame 1812 (tick 913): +10 and SFX20
    assert any(e["tick"] == 913 and e["sfx_id"] == 20 for e in _events(events, "sound"))


def test_handler6_meter_and_sfx19_chains(replay):
    snaps = replay["snapshots"]
    # Room13 handler6 adds +6 meter at ticks 1457,1462,1467 (frames 2356,2361,2366)
    assert [snaps[t]["meter.value"] for t in (1456, 1457, 1461, 1462, 1466, 1467)] == [0, 6, 6, 12, 12, 18]
    sfx19 = [e["tick"] for e in _events(replay["events"], "sound") if e["sfx_id"] == 19]
    assert len(sfx19) == 38
    assert sorted(set(sfx19)) == list(range(1457, 1473)) + list(range(2612, 2632))
    assert sfx19.count(1462) == 2 and sfx19.count(1467) == 2  # handler-6 meter add coincides with meter-display SFX19
    # handler6 state bytes $04EF-$04F2: shared-state initial values at Room 0x0D load and movement updates
    assert (snaps[1393]["t02.room13.h6_p3.x_lo"], snaps[1393]["t02.room13.h6_p3.x_hi"], snaps[1393]["t02.room13.h6_p3.dir"], snaps[1393]["t02.room13.h6_p3.timer"]) == (194, 3, 1, 1)
    assert (snaps[1456]["t02.room13.h6_p3.x_lo"], snaps[1457]["t02.room13.h6_p3.x_lo"], snaps[1457]["t02.room13.h6_p3.dir"], snaps[1457]["t02.room13.h6_p3.timer"]) == (226, 226, 1, 1)


def test_room_script_stream_state_effects(replay):
    snaps = replay["snapshots"]
    # ambient B8C5 script advances in Room 0 / 0x0E; cooldown remains zero (9390 trigger not observed)
    assert max(s["ambient.cooldown"] for s in snaps) == 0
    assert max(s["script.ae0b_timer"] for s in snaps) == 0
    assert not [t for t, s in enumerate(snaps) if s["player.mode"] == 1]
    # hidden-secret flags: availability bits are cleared at frame 1812 and exact values are checked in state comparison
    s = snaps[913]
    flags = [s[f"secret.flag_byte{i}"] for i in range(8)]
    assert any(v != 255 for v in flags)
    assert flags[5] == 223 and flags[0] == 255
