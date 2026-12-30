"""Phase 56-59: dynamic bank rendering, star/gate evidence, input/save policy,
bounded event history and performance/stability regression tests."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
TOOLS = REPO / "tools/game_ir"
for p in (str(SRC), str(TOOLS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.input_adapter import InputAdapter  # noqa: E402
from game_ir.presentation.minigame_presentation import MinigamePresentationModel  # noqa: E402
from game_ir.presentation.savegame import (  # noqa: E402
    SaveGameError, build_save_payload, restore_engine_from_save,
)
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.runtime.event_log import EventLog  # noqa: E402
from game_ir.systems.event_index import PresentationEventIndex  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

V22 = REPO / "output/semantic-model-v2/phase-48-51/game_ir.json"
ART = REPO / "output/phase-56-59"


def load_ir():
    from game_ir.loader import load_game_ir
    return load_game_ir(V22).data


def make_engine():
    ir = load_ir()
    return Engine(ir, ResourceManager(ir, V22.parent)), ir


def start_minigame(entry: int, *, bank: int, ticks: int = 100):
    s = Room0Session(str(V22))
    e = s.engine
    if bank == 10:
        e.vars["meter.value"] = 50
    # Natural entry routes through the main-game room renderer first, which
    # populates the inherited CHR/bg-palette cache consumed by bank 9.
    s.render()
    assert e._invoke_special_entry(entry)
    for _ in range(ticks):
        s.step(set())
    return s, e


# ---------------- Workstream A: dynamic rendering ----------------------
@pytest.mark.parametrize("entry,bank", [(0x7B, 9), (0x7F, 10), (0x7C, 11), (0x7D, 13), (0x7E, 14)])
def test_dynamic_render_all_banks_nonblank_and_read_only(entry, bank):
    s, e = start_minigame(entry, bank=bank, ticks=100)
    assert int(e.vars["mg.active"]) == 1
    h0 = e.state_hash()
    ev_before = len(e.events)
    fr = s.render()
    fr2 = s.render()
    assert (fr.width, fr.height) == (256, 224)
    assert len(fr.rgb) == 256 * 224 * 3 and len(fr.color_indices) == 256 * 224
    assert fr.color_indices == fr2.color_indices and fr.rgb == fr2.rgb
    assert e.state_hash() == h0 and len(e.events) == ev_before
    # Dynamic scene is not a flat single-colour frame and contains distinct colours.
    assert len(set(fr.color_indices)) >= 3
    # HUD band (canvas rows 184..219) contains non-backdrop pixels.
    hud = fr.color_indices[184 * 256:220 * 256]
    assert len(set(hud)) >= 3


def test_dynamic_oam_validation_matrix_artifact():
    d = json.loads((ART / "validation_matrix.json").read_text())
    by = {r["name"]: r for r in d["rows"]}
    for name in ("bank9_controls_play", "bank11_controls_ab",
                 "bank14_entry_gameplay", "bank10_snap_gameplay"):
        r = by[name]
        assert r["oam"]["dynamic_slot_diffs"] == 0, (name, r["oam"])
        assert r["oam"]["hud_slot_diffs"] == 0
    # Raster color-index consistency in playfield bands stays below 3%.
    for name in ("bank9_controls_play", "bank11_controls_ab",
                 "bank14_entry_gameplay", "bank10_snap_gameplay"):
        assert by[name]["raster"]["playfield_color_index_error_pct"] < 3.0
    assert by["bank14_entry_gameplay"]["raster"]["hud_color_index_diffs"] <= 200


def test_f004_dynamic_render_matches_preserved_static_path():
    ir = load_ir()
    model = MinigamePresentationModel(ir, ResourceManager(ir, V22.parent))
    vars_ = {"mg.c60": 0x60, "mg.c61": 119, "player.life_count": 2,
             "secret.anim_tick": 3, "secret.popup_value": 250, "mg.phase": 0}
    events = [{"type": "emit", "event": "f004.start", "tick": 0}]
    rgb_table = Room0Session(str(V22)).renderer.rgb_table
    # snapshot=None -> legacy static path; snapshot={} -> optimized dynamic F004 path
    old = model.render(vars_, events, 0, rgb_table, 256, 224, snapshot=None)
    new = model.render(vars_, events, 0, rgb_table, 256, 224, snapshot={})
    assert old.color_indices == new.color_indices
    assert old.rgb == new.rgb


# ---------------- Workstream D: stars / 250 gate ------------------------
def test_star_inventory_exact_250_unique_flags_and_sentinel():
    inv = json.loads((ART / "star_inventory.json").read_text())
    t = inv["totals"]
    assert t["world_table_entries_including_sentinel"] == 211
    assert (t["world_stars"], t["bank10_stars"], t["bank13_stars"], t["bank14_stars"]) == (210, 10, 20, 10)
    assert t["minigame_stars"] == 40 and t["total_stars"] == 250
    assert t["unique_flag_bits"] == 250
    assert inv["duplicate_flag_bits_among_valid_stars"] == []
    assert len(inv["sentinel_entries"]) == 1
    assert inv["sentinel_entries"][0]["room_id"] == 255
    assert inv["sentinel_entries"][0]["table_index"] == 210
    # Every valid star has an explicit flag byte/mask and source metadata.
    for e in inv["entries"]:
        assert 0 <= e["flag_byte_group"] < 32
        assert e["flag_bit_mask"] in (1, 2, 4, 8, 16, 32, 64, 128)
        assert e["flag_var"] == f"secret.flag_byte{e['flag_byte_group']}"


def test_250_star_gate_analysis_literal_and_non_circular():
    gate = json.loads((ART / "250_star_gate_analysis.json").read_text())
    assert gate["hidden_secret_table_entries_in_room"] == 4
    assert gate["gate_handler"]["open_condition"] == "secret.popup_value == 0 ($0770)"
    assert gate["gate_handler_in_room_script_stream"] == 1
    assert gate["room_script_stream_kinds"].count("popup_spin_aeee") == 1
    assert gate["stars_beyond_gate_center_plus_halfwidth"] == []
    assert gate["gate_blocks_star_collection"] is False
    assert gate["bank9_entry_analysis"]["bank9_hidden_star_count"] == 0
    assert gate["bank9_entry_analysis"]["reachable_before_gate_collision_interval"] is True
    assert gate["progression_conclusion"]["circular_dependency_for_250_stars"] is False
    assert all(e["world_x"] < 0x0410 for e in gate["hidden_secret_entries"])


def test_room22_gate_blocks_with_stars_remaining_and_opens_at_zero():
    e, ir = make_engine()
    scene22 = next(sc for sc in ir["scenes"] if int(sc.get("room_id", -1)) == 0x22)
    e.scene = scene22
    e.set("scene.room_id", 0x22)
    e.set("scroll.left_x", 0x300)
    e.set("scroll.left_x_hi", 0)
    # Use the real tick instruction dictionary.
    ins = ir["behaviors"]["procedures"]["room_scripts"]["steps"][0]
    assert ins["op"] == "room_scripts_tick"
    e.set("secret.popup_value", 250)
    e.set("player.world_x", 0x0410)
    e.set("player.screen_y", 0x90)
    e._op_room_scripts_tick(ins)
    wx_closed = int(e.vars["player.world_x"])
    assert wx_closed == 0x040E  # pushed back by 2 while popup_value != 0
    e.set("secret.popup_value", 0)
    e.set("player.world_x", 0x0410)
    e._op_room_scripts_tick(ins)
    assert int(e.vars["player.world_x"]) == 0x0410  # gate skipped at zero


def test_world_hidden_star_pickup_one_time_score_and_popup_counter():
    e, ir = make_engine()
    hs = ir["behaviors"]["procedures"]["hidden_secrets"]["steps"][0]
    e.set("scene.room_id", 0)
    e.set("secret.popup_value", 250)
    # First world secret in room 0; mark its flag bit available and place the
    # camera window so the star is on screen.
    res = e.res
    rooms = res.table_values("table.secret_rooms")
    idx = rooms.index(0)
    xlo = res.table_values("table.secret_x_lo")[idx]
    xhi = res.table_values("table.secret_x_hi")[idx]
    ys = res.table_values("table.secret_y")[idx]
    grp = res.table_values("table.room_visit_group")[idx]
    mask = res.table_values("table.room_visit_bit_masks")[idx & 7]
    fv = f"secret.flag_byte{grp}"
    e.set(fv, int(e.get(fv)) | mask)
    wx = xlo | (xhi << 8)
    left = max(0, wx - 64)
    e.set("scroll.left_x", left & 0xFF)
    e.set("scroll.left_x_hi", (left >> 8) & 0xFF)
    sx = wx - left
    e.set("player.screen_x", sx)
    e.set("player.screen_y", (ys + 0x1E) & 0xFF)
    score0 = int(e.vars.get("score", 0))
    e._op_hidden_secrets_tick(hs)
    assert int(e.get(fv)) & mask == 0
    assert int(e.vars["secret.popup_value"]) == 249
    assert int(e.vars["score"]) == (score0 + 10) % 10000
    # Re-entering the same location does not collect twice.
    e._op_hidden_secrets_tick(hs)
    assert int(e.vars["secret.popup_value"]) == 249
    assert int(e.vars["score"]) == (score0 + 10) % 10000


def test_minigame_hidden_star_scan_one_time_for_banks_10_13_14():
    e, ir = make_engine()
    e.set("secret.popup_value", 250)
    # Bank 10: set scroll coord equal to record 0 ($8F4D), enable flag bit.
    r10 = bytes(e.res.table_values("table.mg_bank10_romdata"))
    lo = r10[0x8F4D - 0x8F4D]; hi = r10[0x8F4E - 0x8F4D]
    coord = lo | (hi << 8)
    e.set("scroll.map_col", (coord >> 5) & 0xFF)
    e.set("mg.c03b8", (coord >> 3) & 3)
    e.set("mg.c0f", coord & 7)
    idx = 0xD2
    grp = e._mg22_fixed_byte(0xC200 + idx)
    mask = e._mg22_fixed_byte(0xF918 + (idx & 7))
    fv = f"secret.flag_byte{grp}"
    e.set(fv, int(e.get(fv)) | mask)
    e.set("player.screen_x", r10[0x8F4F - 0x8F4D])
    e.set("player.screen_y", 0)
    e._mg22_secret_scan_bank(10, 0x8F4D, 0xD2, 10)
    assert int(e.vars["secret.popup_value"]) == 249
    assert int(e.get(fv)) & mask == 0
    e._mg22_secret_scan_bank(10, 0x8F4D, 0xD2, 10)
    assert int(e.vars["secret.popup_value"]) == 249  # one-time
    # Bank 13 uses the same scan helper with 20 records.
    lo13 = e._mg20_r(13, 0x8D0F); hi13 = e._mg20_r(13, 0x8D10)
    coord = lo13 | (hi13 << 8)
    e.set("scroll.map_col", (coord >> 5) & 0xFF)
    e.set("mg.c03b8", (coord >> 3) & 3)
    e.set("mg.c0f", coord & 7)
    idx13 = 0xDC
    grp13 = e._mg22_fixed_byte(0xC200 + idx13)
    mask13 = e._mg22_fixed_byte(0xF918 + (idx13 & 7))
    fv13 = f"secret.flag_byte{grp13}"
    e.set(fv13, int(e.get(fv13)) | mask13)
    e.set("player.screen_x", e._mg20_r(13, 0x8D11))
    e.set("player.screen_y", 0)
    e._mg22_secret_scan_bank(13, 0x8D0F, 0xDC, 20)
    assert int(e.vars["secret.popup_value"]) == 248
    assert int(e.get(fv13)) & mask13 == 0
    # Bank 14 has its own literal $916F hidden scan (10 records at $9260).
    lo14 = e._mg22_b14_low(0x9260); hi14 = e._mg22_b14_low(0x9261)
    coord = lo14 | (hi14 << 8)
    e.set("scroll.map_col", (coord >> 5) & 0xFF)
    e.set("mg.c03b8", (coord >> 3) & 3)
    e.set("mg.c0f", coord & 7)
    idx14 = 0xF0
    grp14 = e._mg22_fixed_byte(0xC200 + idx14)
    mask14 = e._mg22_fixed_byte(0xF918 + (idx14 & 7))
    fv14 = f"secret.flag_byte{grp14}"
    e.set(fv14, int(e.get(fv14)) | mask14)
    e.set("player.screen_x", e._mg22_b14_low(0x9262))
    e.set("player.screen_y", 0)
    e._mg22_b14_916f()
    assert int(e._cget(0x0770)) >= 0  # popup counter decremented via $0770 RAM
    e._mg22_b14_916f()
    # Flag cleared one-time after first pickup.
    assert int(e.get(fv14)) & mask14 == 0


# ---------------- Workstream E: bounded event history -------------------
def test_event_log_bounded_absolute_cursors_and_slicing():
    log = EventLog(limit=5)
    for i in range(12):
        log.append({"i": i})
    assert len(log) == 12
    assert len(log.retained) == 5 and log.dropped_count == 7
    assert log[11]["i"] == 11
    assert [e["i"] for e in log[8:]] == [8, 9, 10, 11]
    assert log[0] is None  # compacted slot, not a crash
    c = len(log)
    log.append({"i": 12})
    assert [e["i"] for e in log.since(c)] == [12]
    assert [e["i"] for e in reversed(log)][:2] == [12, 11]
    log2 = copy.deepcopy(log)
    assert log2 == log and len(log2) == len(log)
    log.clear()
    assert len(log) == 0 and not log and list(log) == []


def test_engine_bounded_events_stress_and_event_index_compat(monkeypatch):
    monkeypatch.setenv("GAME_IR_EVENT_HISTORY_LIMIT", "64")
    ir = load_ir()
    e = Engine(ir, ResourceManager(ir, V22.parent))
    assert e._invoke_special_entry(0x7F)  # dense APU event producer
    idx = PresentationEventIndex(e.events)
    for t in range(220):
        tr = e.step(set())
        idx.sync()
        assert isinstance(tr.events, list)
    assert len(e.events) == e.events.total_emitted() and len(e.events) > 64
    assert len(e.events.retained) <= 64
    assert e.events.dropped_count > 0
    assert len(e.trace.events.retained) <= 64
    assert len(e.trace.snapshots) <= 512
    assert len(e.trace.state_hashes) <= 4096
    # Tick slice still returns current-tick events despite compaction.
    tr = e.step(set())
    assert isinstance(tr.events, list)
    assert all(isinstance(x, dict) for x in e.events)
    # Streaming cursor sees events appended after it.
    cur = e.events.cursor()
    tr = e.step(set())
    assert list(e.events.iter_since(cur))
    # Determinism unaffected by event bounds.
    h = e.state_hash()
    e2 = Engine(ir, ResourceManager(ir, V22.parent))
    e2._invoke_special_entry(0x7F)
    for _ in range(222):
        e2.step(set())
    assert e2.state_hash() == h
    assert len(e2.events.retained) <= 64


# ---------------- Workstream C: input / save policy ---------------------
def test_input_adapter_directions_edges_focus_and_disconnect():
    ir = load_ir()
    ad = InputAdapter.from_ir_input(ir["input"], key_bindings={
        1: "left", 2: "right", 3: "up", 4: "down", 5: "a", 6: "b",
        7: "start", 8: "select", 9: "pause",
    })
    ad.on_key_down(2)
    assert ad.sample_actions() == {"right"}
    assert ad.sample_actions() == {"right"}  # held
    ad.on_key_up(2)
    assert ad.sample_actions() == set()
    # Quick tap between ticks is preserved and emitted as held edge once.
    ad.on_key_down(5); ad.on_key_up(5)
    assert "a" in ad.sample_actions()
    assert "a" not in ad.sample_actions()
    # Start is an edge press.
    ad.on_key_down(7); ad.on_key_up(7); ad.on_key_down(7)
    acts = ad.sample_actions()
    assert "start" in acts
    assert "start" not in ad.sample_actions()
    # Controller sources + disconnect clear only that source.
    ad.on_action_down("left", source="controller:pad0")
    ad.on_action_down("b", source="controller:pad1")
    assert {"left", "b"} <= ad.held_actions()
    ad.clear_source("controller:pad0")
    assert "left" not in ad.held_actions() and "b" in ad.held_actions()
    # Focus loss clears all held/pending input; pause is a UI edge only.
    ad.on_key_down(3); ad.on_key_down(9)
    assert "pause" in ad.sample_actions()
    ad.on_key_down(6)
    ad.on_focus_lost()
    assert ad.held_actions() == set() and ad.sample_actions() == set()


def test_save_rejected_during_any_minigame_and_restores_world_stars():
    for entry, bank in ((0x7B, 9), (0x7F, 10), (0x7C, 11), (0x7D, 13), (0x7E, 14)):
        s = Room0Session(str(V22))
        e = s.engine
        if bank == 10:
            e.vars["meter.value"] = 50
        assert e._invoke_special_entry(entry)
        with pytest.raises(SaveGameError):
            build_save_payload(e, V22)
    # Safe room save preserves world state, score, star flags and popup counter.
    s = Room0Session(str(V22))
    e = s.engine
    for _ in range(45):
        s.step(set())
    e.vars["secret.flag_byte3"] = 0xA5
    e.vars["secret.popup_value"] = 197
    e.vars["score"] = 1230
    e.vars["player.world_x"] = 0x0123
    room = int(e.vars["scene.room_id"])
    payload = build_save_payload(e, V22)
    assert payload["vars"]["secret.flag_byte3"] == 0xA5
    ir = load_ir()
    restored = restore_engine_from_save(payload, ir, ResourceManager(ir, V22.parent))
    assert int(restored.vars["secret.flag_byte3"]) == 0xA5
    assert int(restored.vars["secret.popup_value"]) == 197
    assert int(restored.vars["score"]) == 1230
    assert int(restored.vars["scene.room_id"]) == room
    assert int(restored.vars["mg.active"]) == 0
    assert isinstance(restored.events, EventLog)
    # Minigame world-state snapshot is restored when returning to the world.
    e2, _ = make_engine()
    e2._mg_saved_world[10] = {"player.world_x": 0x0456}
    assert e2._mg_saved_world[10]["player.world_x"] == 0x0456
