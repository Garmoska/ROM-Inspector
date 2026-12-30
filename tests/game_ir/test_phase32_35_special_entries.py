"""Phase 32-35 special-entry and mini-game result-path engine tests."""
from __future__ import annotations
import json
from pathlib import Path
from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
IR = PKG / "game_ir.json"
IR_DATA = json.loads(IR.read_text(encoding="utf-8"))
SE = IR_DATA["extensions"]["phase32_35"]["special_entries"]


def invoke(entry_hex: str, result=None, **vars_):
    s = Room0Session(str(IR)); e = s.engine
    if "checkpoint.room_0088" in e.var_defs:
        e.vars["checkpoint.room_0088"] = 0x0E
        e.vars["checkpoint.y_0089"] = 0x40
    for k, v in vars_.items():
        if k in e.var_defs:
            e.vars[k] = v
    ok = e._invoke_special_entry(int(entry_hex, 16), result=result)
    evs = [ev for ev in e.events if ev.get("event") in ("scene.special_entry", "special_entry.unresolved_minigame")]
    return s, e, ok, evs


def test_all_special_entries_classified_and_dispatchable():
    for key in ("0x7A", "0x7B", "0x7C", "0x7D", "0x7E", "0x7F", "0x32", "0x33"):
        assert key in SE
        cfg = SE[key]
        assert cfg["classification"]
        assert cfg["semantics"]
        assert cfg["evidence"]
        if "result_paths" in cfg:
            tests = []
            for key_res, path in cfg["result_paths"].items():
                if key_res == "*":
                    wildcard_res = [r for r in range(8) if str(r) not in cfg["result_paths"]]
                    tests.append((wildcard_res[0] if wildcard_res else 9, path))
                else:
                    tests.append((int(key_res), path))
            tests.append((None, None))
            for res, path in tests:
                s, e, ok, evs = invoke(key, result=res)
                assert ok is True
                if path is not None:
                    assert int(e.vars["scene.room_id"]) == path["room_id"]
                assert any(ev["event"] == "scene.special_entry" for ev in evs)
                if res is None:
                    assert any(ev["event"] == "special_entry.unresolved_minigame" for ev in evs)
                # Engine must load the destination without raising.
                for _ in range(25):
                    e.step(set())
                    if e.vars["scene.loading"] == 0:
                        break
        else:
            s, e, ok, evs = invoke(key, result=None)
            assert ok is True and any(ev["event"] == "scene.special_entry" for ev in evs)


def test_checkpoint_respawn_special_0x7a():
    s, e, ok, evs = invoke("0x7A")
    assert ok
    assert int(e.vars["scene.room_id"]) == 0x0E
    assert int(e.vars["player.screen_y"]) == 0x40
    assert any(ev["event"] == "scene.special_entry" and ev["values"]["kind"] == "checkpoint_respawn" for ev in evs)


def test_fixed_transition_special_0x7b():
    s, e, ok, evs = invoke("0x7B")
    assert ok
    assert int(e.vars["scene.room_id"]) == 34
    assert int(e.vars["player.world_x"]) == 1046
    assert int(e.vars["player.screen_y"]) == 176


def test_result_paths_exact_rom_targets():
    expected = {
        "0x7C": {"0": (29, 1784, 144), "1": (44, 992, 160)},
        "0x7E": {"2": (31, 50, 1), "3": (29, 20, 1), "0": (19, 400, 80)},
        "0x7F": {"0": (26, 1140, 80), "1": (18, 790, 128)},
    }
    for key, paths in expected.items():
        for res, (room, wx, sy) in paths.items():
            s, e, ok, evs = invoke(key, result=int(res))
            assert (int(e.vars["scene.room_id"]), int(e.vars["player.world_x"]), int(e.vars["player.screen_y"])) == (room, wx, sy), (key, res)
            assert evs[0]["values"]["result_unresolved"] == 0


def test_special_32_rewrite_and_33():
    s, e, ok, evs = invoke("0x32", **{"player.world_x": 0x0010, "player.screen_y": 0x20})
    assert int(e.vars["scene.room_id"]) == 0x18
    assert int(e.vars["player.world_x"]) == 0x00C0
    s, e, ok, evs = invoke("0x32", **{"player.world_x": 0x0150, "player.screen_y": 0x40})
    assert int(e.vars["scene.room_id"]) == 0x18 and int(e.vars["player.world_x"]) == 0x0150
    if "item.flag_03D7" in e.var_defs:
        e.vars["item.flag_03D7"] = 5
    s, e, ok, evs = invoke("0x33")
    assert int(e.vars["scene.room_id"]) == 0x2E
    assert int(e.vars["player.world_x"]) == 0xA2 and int(e.vars["player.screen_y"]) == 0x40
    if "item.flag_03D7" in e.var_defs:
        assert int(e.vars["item.flag_03D7"]) == 0


def test_special_exit_records_trigger_without_failure():
    # Room 0 bottom exit target 0x7A is a special entry, not a normal scene.
    s = Room0Session(str(IR)); e = s.engine
    sc = next(x for x in IR_DATA["scenes"] if x["room_id"] == 0)
    e.scene = sc
    e.vars["scene.room_id"] = 0
    e.vars["scene.loading"] = 0
    e.vars["checkpoint.room_0088"] = 0x0E
    e.vars["checkpoint.y_0089"] = 0x40
    e.vars["player.world_x"] = 64
    e.vars["player.screen_y"] = 0xC4
    e.vars["player.anim_state"] = 0
    e.vars["player.lock"] = 0
    for _ in range(4):
        e.step(set())
        if int(e.vars["scene.room_id"]) == 0x0E:
            break
    assert int(e.vars["scene.room_id"]) == 0x0E
