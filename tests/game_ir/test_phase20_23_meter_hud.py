"""Phase 20-23 dynamic energy-meter HUD tests (Game IR v0.15.0)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR15 = PKG / "game_ir.json"
S6 = PKG / "scenarios/s6_meter_hud.json"


def _actions(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc, acts


@pytest.fixture(scope="module")
def s6_session():
    doc, acts = _actions(S6)
    s = Room0Session(IR15, key_bindings={})
    checkpoints = {}
    for t in range(0, int(doc["ticks"]) + 1):
        if t > 0:
            s.step(acts.get(t, set()))
        if t in (0, 331, 400, 522, 523, 524, 525, 526, 576, 577, 625, 626, 627, 628, 700):
            checkpoints[t] = {
                "vars": dict(s.engine.vars),
                "events": copy.deepcopy(s.engine.events),
                "hud_slots": s.presentation.hud_oam_slots(s.engine.vars, events=s.engine.events, current_tick=t),
                "inv_slots": s.presentation.inventory_oam_slots(s.engine.vars),
                "meter_active": s.presentation.meter_active(s.engine.events, t),
            }
    return s, checkpoints


def test_meter_config_and_event_replay():
    s = Room0Session(IR15, key_bindings={})
    pres = s.presentation
    mh = pres.meter_cfg
    assert mh["events"]["redraw_event"] == "meter.hud_redraw"
    assert mh["events"]["restore_event"] == "hud.refresh"
    evs = [{"type": "emit", "event": "meter.hud_redraw", "tick": 5, "values": {}}]
    assert pres.meter_active(evs, 4) is False
    assert pres.meter_active(evs, 5) is True
    evs.append({"type": "emit", "event": "hud.refresh", "tick": 9, "values": {}})
    assert pres.meter_active(evs, 8) is True
    assert pres.meter_active(evs, 9) is False
    evs.append({"type": "emit", "event": "meter.hud_redraw", "tick": 12, "values": {}})
    assert pres.meter_active(evs, 12) is True


def test_meter_oam_layout_animation_and_inventory_restore():
    s = Room0Session(IR15, key_bindings={})
    pres = s.presentation
    base_vars = {v["id"]: int(v["init"]) for v in s.ir_data["state"]["variables"]}
    # baseline inventory OAM is active without meter events
    inv = pres.inventory_oam_slots(base_vars)
    assert set(inv) >= {0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17}
    assert inv[0] == [191, 0, 0, 0]
    # meter OAM layout: top slots 2-9 at y=204, bottom 10-17 at y=212 with
    # animated slots 11-16 x = base + display>>1 and attr flash rule.
    v = dict(base_vars)
    v["meter.value"] = 3
    v["meter.display"] = 1
    v["meter.timer"] = 100
    m0 = pres.meter_oam_slots(v)
    assert [m0[i][0] for i in range(2, 10)] == [204] * 8
    assert [m0[i][0] for i in range(10, 18)] == [212] * 8
    assert [m0[i][3] for i in range(2, 10)] == [92, 100, 108, 116, 124, 132, 140, 148]
    assert [m0[i][1] for i in range(2, 10)] == [87, 87, 88, 89, 90, 91, 92, 87]
    assert m0[10][1] == 93 and all(m0[i][1] == 86 for i in range(11, 18))
    # $C13F sequential x accumulation: start = display>>1; each slot s=(s-8)&FF; x=(s+104)&FF
    low_x = [m0[i][3] for i in range(11, 17)]
    v2 = dict(v)
    v2["meter.display"] = 32
    v2["frame"] = 0
    m_hi = pres.meter_oam_slots(v2)
    hi_x = [m_hi[i][3] for i in range(11, 17)]
    assert hi_x != low_x
    assert all(m_hi[i][2] == 0 for i in range(2, 18))
    # attr flash on top slots 3..8 and bottom animation slots 11..16 when
    # display>=64 and presentation frame phase & 0x10 != 0 (IR frame + 4).
    v3 = dict(v)
    v3["meter.display"] = 64
    v3["frame"] = 16
    m_flash = pres.meter_oam_slots(v3)
    for i in list(range(3, 9)) + list(range(11, 17)):
        assert m_flash[i][2] == 1
    v4 = dict(v3)
    v4["frame"] = 0  # frame phase 4 -> no flash bit
    assert all(pres.meter_oam_slots(v4)[i][2] == 0 for i in range(3, 9))
    # inventory clamp rules $C100
    vc = dict(base_vars)
    # group0 base x=72 < 84 clamps to 20; group1 base x=96 stays 96
    vc["queue.timer0"] = 0
    inv_c = pres.inventory_oam_slots(vc)
    assert inv_c[2][3] == 20 and inv_c[6][3] == 96
    # group3 base 144 + timer offset 20 = 164 >= 160 clamps to 20
    vc["queue.timer3"] = 20
    inv_c2 = pres.inventory_oam_slots(vc)
    assert inv_c2[14][3] == 20
    # disabling clamp keeps raw base+offset (used during load step>=13)
    inv_raw = pres.inventory_oam_slots(vc, apply_clamp=False)
    assert inv_raw[2][3] == 72 and inv_raw[14][3] == 164


def test_meter_vram_columns_and_hud_tiles_event_state():
    s = Room0Session(IR15, key_bindings={})
    pres = s.presentation
    v = {vd["id"]: int(vd["init"]) for vd in s.ir_data["state"]["variables"]}
    base = pres.hud_tiles(v, events=[], current_tick=0)
    evs = [{"type": "emit", "event": "meter.hud_redraw", "tick": 10, "values": {}}]
    active = pres.hud_tiles(v, events=evs, current_tick=10)
    for upd in pres.meter_cfg["vram_updates"]["active"]:
        col = int(upd["col"])
        vals = [int(x) for x in upd["values"]]
        for i, val in enumerate(vals):
            assert active["tiles"][1 + i][col] == val
    evs.append({"type": "emit", "event": "hud.refresh", "tick": 20, "values": {}})
    restored = pres.hud_tiles(v, events=evs, current_tick=20)
    assert restored["tiles"] == base["tiles"]


def test_natural_room0_meter_trigger_and_restore_s6(s6_session):
    s, cps = s6_session
    # baseline: no meter HUD, inventory active
    assert cps[0]["meter_active"] is False
    assert cps[0]["hud_slots"] == cps[0]["inv_slots"]
    # tick 524 natural jump near world_x=408 object triggers meter (+2)
    v524 = cps[524]["vars"]
    assert v524["meter.value"] == 2 and v524["meter.display"] == 1 and v524["meter.timer"] == 100
    assert any(e.get("event") == "meter.hud_redraw" and e.get("tick") == 524 for e in cps[524]["events"])
    assert cps[524]["meter_active"] is True
    assert cps[524]["hud_slots"] != cps[524]["inv_slots"]
    assert cps[526]["vars"]["meter.display"] == 4
    # slots 2-17 replaced by meter layout while active
    assert [cps[524]["hud_slots"][i][0] for i in range(2, 10)] == [204] * 8
    # expiry restore event returns inventory HUD
    restore_ticks = [t for t in cps if t >= 524 and not cps[t]["meter_active"]]
    assert restore_ticks
    rt = min(restore_ticks)
    assert any(e.get("event") == "hud.refresh" and e.get("tick") == rt for e in cps[rt]["events"])
    assert cps[rt]["hud_slots"] == cps[rt]["inv_slots"]


def test_meter_presentation_validated_against_fceux():
    rep = json.loads((PKG / "evidence/comparison/s6_meter_hud.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "PASS"
    assert rep["state_comparison"]["mandatory_mismatch_count"] == 0
    assert rep["unclassified_pixel_mismatch_total"] == 0
    assert all(o["match_modulo_classified"] for o in rep["oam_snapshots"])
    assert all(n["match_modulo_classified"] for n in rep["nametable_snapshots"])
    summary = json.loads((PKG / "evidence/comparison/meter_hud_summary.json").read_text(encoding="utf-8"))
    s6 = summary["scenarios"]["s6_meter_hud"]
    assert s6["active_phases"]
    assert any(r["tick"] == 524 for r in s6["redraw_events"])
    assert any(r["tick"] >= 626 for r in s6["restore_events"])
    assert len(s6["oam_slots2_17_diff_sample"]["changed_slots"]) > 0


def test_scene_load_ready_emits_meter_redraw_when_timer_nonzero():
    """Exercise the v0.15 Engine scene_load_ready hook (room-load $8515 meter warning)."""
    s = Room0Session(IR15, key_bindings={})

    def find_hook(o):
        if isinstance(o, dict):
            if o.get("op") == "scene_load_ready":
                return o
            for v in o.values():
                r = find_hook(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = find_hook(v)
                if r:
                    return r
        return None

    hook = find_hook(s.ir_data)
    assert hook is not None and hook.get("meter_redraw_event") == "meter.hud_redraw"
    e = s.engine
    e.events.clear()
    e.vars["meter.timer"] = 55
    e.vars["meter.value"] = 12
    e.vars["meter.display"] = 7
    e.vars[hook["loading_var"]] = 1
    e.vars[hook["ready_var"]] = 0
    for k in ("short_load_var", "exit_load_var", "exit_resume_var", "audio_pause_var"):
        if hook.get(k) in e.vars:
            e.vars[hook[k]] = 0
    e._op_scene_load_ready(hook)
    assert e.vars[hook["loading_var"]] == 0 and e.vars[hook["ready_var"]] == 1
    redraw = [ev for ev in e.events if ev.get("event") == "meter.hud_redraw"]
    assert redraw and redraw[-1]["values"] == {"source": "room_load", "room": int(e.vars[hook["room_id_var"]])}
    loaded = [ev for ev in e.events if ev.get("event") == "scene.room_loaded"]
    assert loaded and loaded[-1]["values"] == {"room": int(e.vars[hook["room_id_var"]])}
    assert s.presentation.meter_active(e.events, e.tick) is True
    # With timer == 1 (nonzero) event fires; timer == 0 must not emit meter redraw
    e.events.clear()
    e.vars["meter.timer"] = 0
    e.vars[hook["loading_var"]] = 1
    e._op_scene_load_ready(hook)
    assert not [ev for ev in e.events if ev.get("event") == "meter.hud_redraw"]
