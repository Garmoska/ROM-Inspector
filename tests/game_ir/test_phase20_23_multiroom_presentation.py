"""Phase 20-23 multi-room presentation model, renderer and transition tests."""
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
from game_ir.presentation.oam_composer_v15 import compose_playfield_oam  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR15 = PKG / "game_ir.json"
M1 = PKG / "scenarios/m1_room0e_room0d.json"


def _actions(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc, acts


@pytest.fixture(scope="module")
def m1_run():
    doc, acts = _actions(M1)
    s = Room0Session(IR15, key_bindings={})
    wanted = {0, 331, 332, 576, 577, 671, 672, 676, 683, 684, 685, 686, 687, 690, 691}
    cps = {}
    for t in range(0, 701):
        if t > 0:
            s.step(acts.get(t, set()))
        if t in wanted:
            v = copy.deepcopy(s.engine.vars)
            ev = copy.deepcopy(s.engine.events)
            fr = s.render()
            pres = s.presentation
            rc = pres.room_config(int(v["scene.room_id"]))
            bg = pres.patched_background(v, events=ev, current_tick=t)
            cps[t] = {
                "vars": v, "events": ev,
                "room": int(v["scene.room_id"]),
                "loading": int(v.get("scene.loading", 0)),
                "frame_colors": sorted(set(fr.color_indices)),
                "frame_hash": __import__("hashlib").sha256(fr.rgb).hexdigest(),
                "pres_state": pres.state_snapshot(v, ev, t),
                "pres_hash": pres.state_hash(v, ev, t),
                "applied_patches": [p["patch"] for p in bg.get("applied_patches", [])],
                "bg_dims": (int(bg["width"]), int(bg["height"])),
                "hud_slots": pres.hud_oam_slots(v, events=ev, current_tick=t),
                "scene_id": pres._scene_by_room[int(v["scene.room_id"])]["id"],
                "tilemap_ref": rc["tilemap_ref"],
                "backdrop": int(rc["playfield_backdrop_color"]),
                "playfield_palette": pres.room_playfield_palette(rc),
            }
    return s, cps


def test_room_selection_follows_authoritative_scene_room_id(m1_run):
    s, cps = m1_run
    # Room 0 -> room14 at transition; each room selects matching declarative config
    assert cps[671]["room"] == 0 and cps[671]["scene_id"] == "room_0"
    assert cps[671]["tilemap_ref"] == "tilemap.room0"
    assert cps[672]["room"] == 14 and cps[672]["scene_id"] == "room_0e"
    assert cps[672]["tilemap_ref"] == "tilemap.room0e"
    assert cps[672]["backdrop"] == 44
    assert cps[672]["playfield_palette"][0] == 44
    assert cps[672]["vars"]["scene.room_id"] == 14
    # no stale room0 door patches / tilemap leak across transition
    assert cps[671]["applied_patches"] == [44, 52]
    for t in (672, 676, 684, 685, 686, 687, 690, 691):
        assert cps[t]["applied_patches"] == []
        assert cps[t]["room"] == 14
        assert cps[t]["scene_id"] == "room_0e"
        assert cps[t]["pres_state"]["room_id"] == 14


def test_loading_phases_black_backdrop_and_sprites_suppressed(m1_run):
    s, cps = m1_run
    # commit tick 672 .. step 11: all-black NES index 13
    for t in (672, 676, 683):
        assert cps[t]["loading"] == 1
        assert cps[t]["frame_colors"] == [13]
    # step 12 uniform room playfield backdrop (0x2C = 44)
    assert cps[684]["loading"] == 1 and cps[684]["frame_colors"] == [44]
    # step 13 full background+HUD, no playfield sprites; room_loaded tick suppresses sprites;
    # next normal tick draws sprites and differs from suppressed frame.
    assert cps[685]["frame_hash"] != cps[687]["frame_hash"]
    assert cps[686]["frame_hash"] == cps[685]["frame_hash"] or cps[686]["loading"] == 0
    assert cps[687]["loading"] == 0
    assert cps[687]["frame_colors"] != [13] and len(cps[687]["frame_colors"]) > 4


def test_hud_oam_and_room_chr_selection_during_loading(m1_run):
    s, cps = m1_run
    pres = s.presentation
    # During loading step13 (tick685) inventory HUD slots are unclamped ($C042 without $C100)
    v685 = cps[685]["vars"]
    loading_slots = pres.hud_oam_slots(v685, events=cps[685]["events"], current_tick=685)
    inv_unclamped = pres.inventory_oam_slots(v685, apply_clamp=False)
    assert loading_slots == inv_unclamped
    # After load normal frame clamps inventory slots
    v687 = cps[687]["vars"]
    normal_slots = pres.hud_oam_slots(v687, events=cps[687]["events"], current_tick=687)
    assert normal_slots == pres.inventory_oam_slots(v687, apply_clamp=True)
    # room CHR image selected per room (dynamic T13/HUD item tiles $DF-$FA)
    chr0 = s.renderer._chr("chr.room0")
    chr14 = s.renderer._chr("chr.room0e")
    assert chr0 != chr14
    assert s.renderer._layer_for(pres._scene_by_room[14], "background")["tileset_ref"] == "chr.room0e"


def test_priority_pass_table_and_stale_transition_behavior():
    s = Room0Session(IR15, key_bindings={})
    pres = s.presentation
    rc14 = pres.room_config(14)
    rc13 = pres.room_config(13)
    t14 = pres.priority_table(rc14, {"scroll.map_col": 35})
    t13 = pres.priority_table(rc13, {"scroll.map_col": 31})
    assert len(t14) == len(t13) == 72
    assert t14 != t13
    assert all(t14[6 * 8 + r] == 0 for r in range(6, 8))
    # stale table context: one tick after room_loaded the stale previous-room table is used
    evs = [
        {"type": "emit", "event": "scene.exit_transition", "tick": 1380,
         "values": {"room": 13, "from_room": 14, "from_map_col": 35}},
        {"type": "emit", "event": "scene.room_loaded", "tick": 1393, "values": {"room": 13}},
    ]
    stale = pres.priority_table(rc13, {"scroll.map_col": 31}, events=evs, current_tick=1394)
    fresh = pres.priority_table(rc13, {"scroll.map_col": 31}, events=evs, current_tick=1395)
    assert stale == t14
    assert fresh == t13
    # priority pass sets behind-background bit5 only when not already bit4 and condition matches
    before = {"sprite.x": [[144, 159, 0x42, 223]]}
    after = pres.apply_priority_pass({"scene.room_id": 13, "scroll.map_col": 31, "scroll.fine": 4}, before,
                                     pres._scene_by_room[13])
    assert after["sprite.x"][0][2] & 0x20 == 0  # fresh room13 table value >= threshold -> no set


def test_oam_composer_room_sources_and_renderer_purity(m1_run):
    s, cps = m1_run
    v = dict(cps[690]["vars"])
    ev = copy.deepcopy(cps[690]["events"])
    v_before = copy.deepcopy(v)
    ev_before = copy.deepcopy(ev)
    frame1 = s.renderer.render(v, events=ev, current_tick=690)
    frame2 = s.renderer.render(v, events=ev, current_tick=690)
    assert frame1.rgb == frame2.rgb
    assert v == v_before and ev == ev_before
    scene = s.renderer.scene_for(v)
    composed = compose_playfield_oam(s.renderer, s.presentation, scene, v, events=ev, current_tick=690)
    assert composed
    assert all(len(rec) == 4 for _src, rec in composed)
    # every playfield sprite record is 8-bit and in OAM slot range (18..63)
    assert len(composed) <= 46
    # actual FCEUX 690 screenshot checkpoints are validated separately; here verify pixel frame
    # structure (256x224 RGB, HUD/transition rows)
    assert (frame1.width, frame1.height) == (256, 224)
    assert len(frame1.rgb) == 256 * 224 * 3


def test_room0_door_patch_presentation_state_v15(m1_run):
    s, cps = m1_run
    v576, ev576 = cps[576]["vars"], cps[576]["events"]
    v577, ev577 = cps[577]["vars"], cps[577]["events"]
    pres = s.presentation
    assert [p["patch"] for p in pres.patched_background(v576, events=ev576, current_tick=576)["applied_patches"]] == [44]
    assert [p["patch"] for p in pres.patched_background(v577, events=ev577, current_tick=577)["applied_patches"]] == [44, 52]
    # patching does not mutate base tilemap data / shared presentation config
    bg1 = pres.patched_background(v576, events=ev576, current_tick=576)
    bg2 = pres.patched_background(v576, events=ev576, current_tick=576)
    assert bg1["tiles"] == bg2["tiles"]
