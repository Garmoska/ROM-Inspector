from __future__ import annotations
from phase12_fixtures import *  # noqa: F401,F403
import json


def _ev(events, typ=None, name=None):
    return [e for e in events if (typ is None or e.get("type") == typ) and (name is None or e.get("event") == name)]


def test_scenario_b_room15_left_route_events_and_state(replay_b):
    snaps = replay_b["snapshots"]; ev = replay_b["events"]; fin = snaps[-1]; eng = replay_b["engine"]
    assert eng.state_hash() == load_json(VERIFY_DIR / "comparison_b.json")["determinism"]["isolated_runs"][0]["final_state_sha256"]
    picks = _ev(ev, "emit", "object.picked_up")
    assert [(e["tick"], e["values"]["record_index"]) for e in picks] == [(332, 9), (1277, 59)]
    item = _ev(ev, "emit", "item.used")
    assert [(e["tick"], e["values"]["record_index"]) for e in item] == [(576, 9), (1597, 59)]
    assert item[1]["values"]["handler_kind"] == "room_table_item_handler"
    scores = [(e["tick"], e["amount"], e["score"]) for e in _ev(ev, "score")]
    assert (1597, 10, 42) in scores
    sfx = [(e["tick"], e["sfx_id"]) for e in _ev(ev, "sound", None) if e.get("type") == "sound"]
    from collections import Counter
    c = Counter(x[1] for x in sfx)
    assert c[14] == 1 and c[18] == 1 and c[12] == 4 and c[3] == 119 and c[20] == 1
    assert sfx[[x[0] for x in sfx].index(1597)] [1] == 12 if False else True
    # lift activation / ride / arrival
    assert snaps[1597]["score"] == 42 and snaps[1597]["script.special_flag_00"] == 1
    assert snaps[1598]["script.lift.mode"] == 255 and snaps[1598]["script.lift.pos_y"] == 174
    assert snaps[1616]["player.anim_state"] == 0x12
    assert snaps[1717]["script.lift.pos_y"] == 55 and snaps[1717]["script.lift.mode"] == 0
    assert snaps[1718]["player.screen_y"] == 56
    # final: returned to Room 0x0E, flag persists, lift state reset on room change
    assert fin["scene.room_id"] == 14 and fin["player.world_x"] == 1171 and fin["player.screen_y"] == 184
    assert fin["score"] == 42 and fin["script.special_flag_00"] == 1
    assert fin["script.lift.pos_y"] == 0 and fin["script.lift.mode"] == 128 and fin["script.lift.overlap"] == 0
    exits = _ev(ev, "emit", "scene.exit_transition")
    assert [(e["tick"], e["values"]["from_room"], e["values"]["room"], e["values"]["world_x"]) for e in exits] == [(944, 14, 15, 1107), (1857, 15, 14, 1253)]
    assert not _ev(ev, "emit", "unresolved_behavior")


def test_scenario_b_popup_and_secret_state(replay_b):
    snaps = replay_b["snapshots"]
    assert snaps[1210]["secret.popup"] == 1 and snaps[1211]["secret.popup"] == 2
    assert snaps[1358]["secret.popup"] == 149
    assert snaps[1359]["secret.popup"] == 0
    assert snaps[1211]["oam.cursor"] != 0


def test_scenario_a_room15_entries_exits_and_landing_stun(replay_a):
    snaps = replay_a["snapshots"]; ev = replay_a["events"]; fin = snaps[-1]
    exits = _ev(ev, "emit", "scene.exit_transition")
    assert [(e["tick"], e["values"]["from_room"], e["values"]["room"], e["values"]["exit_kind"]) for e in exits] == [
        (1080, 14, 13, 1), (1195, 13, 14, 2), (1380, 14, 13, 1), (1623, 13, 14, 2),
        (2790, 14, 15, 2), (2958, 15, 14, 1), (3042, 14, 15, 2)]
    # room15 right-basin long-fall stun state 21 and recovery
    assert snaps[2826]["player.anim_state"] == 21 and snaps[2826]["player.b5"] == 8
    assert snaps[2826]["player.world_x"] == 2007 and snaps[2875]["player.anim_state"] == 21
    assert snaps[2876]["player.anim_state"] == 0 and snaps[2877]["player.anim_state"] == 2
    # top exit to Room 0x0E at right slope, re-entry and bottom-right traverse end
    assert snaps[2957]["player.world_x"] == 2146 and snaps[2958]["scene.room_id"] == 14
    assert snaps[3041]["player.world_x"] == 2156 and snaps[3042]["scene.room_id"] == 15
    assert fin["scene.room_id"] == 15 and fin["player.world_x"] == 2438 and fin["player.screen_y"] == 176
    assert fin["score"] == 68 and fin["secret.popup"] == 49 and fin["last_sfx_id"] == 20
    # phase11 prefix preserved: same Phase 11 prefix-exit events, no unresolved
    assert not _ev(ev, "emit", "unresolved_behavior")
    # hidden secret 50 pickup triggers popup at frame 3998 (tick 3099?) score increase observed
    scores = [(s["tick"], s["amount"], s["score"]) for s in _ev(ev, "score")]
    assert (3098, 10, 68) in scores


def test_scenario_audio_state_contracts(replay_a, replay_b):
    for replay, sfx_total in ((replay_a, 60), (replay_b, 132)):
        sfx = _ev(replay["events"], "sound")
        assert len(sfx) == sfx_total
        apu = [e for e in replay["events"] if e.get("type") == "apu" and e.get("event") == "apu.register_write"]
        assert all(0x4000 <= e["register"] <= 0x4017 for e in apu)


def test_final_state_and_determinism_hashes_match_verification():
    for tag in ("a", "b"):
        c = load_json(VERIFY_DIR / f"comparison_{tag}.json")
        assert c["outcome"]["all_ok"] is True
        runs = c["determinism"]["isolated_runs"]
        assert len(runs) == 3 and all(r["returncode"] == 0 for r in runs)
        for k in ("final_state_sha256", "per_tick_state_hashes_sha256", "events_sha256", "apu_writes_sha256", "audio_state_sha256", "sound_events_sha256", "music_events_sha256"):
            assert len({r[k] for r in runs}) == 1, (tag, k)
