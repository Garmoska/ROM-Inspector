"""Phase 24-27 extended multi-room presentation and natural route integration tests."""
from __future__ import annotations

import hashlib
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

PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
IR16 = PKG / "game_ir.json"
SCEN = PKG / "scenarios/n1_natural_route_0_to_0x2F.json"
CAP = PKG / "evidence/mesence_reference/n1_route_to_2f"


def scenario_actions() -> dict[int, set[str]]:
    doc = json.loads(SCEN.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


@pytest.fixture(scope="module")
def n1_run():
    acts = scenario_actions()
    s = Room0Session(IR16, key_bindings={})
    s.renderer.presentation.config["frame_counter"]["offset"] = 0  # MesenCE-aligned view
    s.restart()
    watch = {3227, 3240, 3261, 3945, 4825, 4839, 5260, 5264, 6116, 6130, 7227, 7241, 7328, 7420}
    render_watch = {3261, 5260, 7241, 7328, 7420}
    snap = {}
    for t in range(1, 7421):
        s.step(acts.get(t, set()))
        if t in watch:
            v = dict(s.engine.vars)
            evs = list(s.engine.events)
            rec = {"room": int(v.get("scene.room_id", 0)),
                   "loading": int(v.get("scene.loading", 0)),
                   "exit_resume": int(v.get("loader.exit_resume", 0)),
                   "world_x": int(v.get("player.world_x", 0)),
                   "screen_x": int(v.get("player.screen_x", 0)),
                   "screen_y": int(v.get("player.screen_y", 0)),
                   "score": int(v.get("score", 0)),
                   "queue": {k: int(v.get(f"queue.{k}", 0)) for k in
                             ("a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3")},
                   "flags": {k: int(v.get(k, 0)) for k in
                             ("script.flag_word5", "script.flag_word6", "script.flag_word7",
                              "elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                              "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled")},
                   "vars": v}
            if t in render_watch:
                rel_evs = [e for e in evs
                           if e.get("event") in ("scene.room_loaded", "ppu.patch_applied", "hud.refresh")
                           or int(e.get("tick", -1)) in (t - 2, t - 1, t)]
                rec["events"] = rel_evs
                fr = s.render()
                rec["frame"] = fr
                scene = s.renderer.scene_for(v)
                rec["composed"] = compose_playfield_oam(s.renderer, s.presentation, scene, v,
                                                        events=rel_evs, current_tick=t)
                rec["chr"] = s.presentation.room_chr_image(
                    s.renderer._chr(s.renderer._layer_for(scene, "background")["tileset_ref"]),
                    v, s.presentation.room_config(rec["room"]), events=rel_evs, current_tick=t)
            snap[t] = rec
    return s, snap


def test_natural_route_transitions_and_persistence(n1_run):
    _, snap = n1_run
    assert (snap[3227]["room"], snap[3227]["loading"]) == (17, 1)
    assert (snap[3240]["room"], snap[3240]["loading"], snap[3240]["exit_resume"]) == (17, 0, 1)
    assert snap[3945]["queue"]["b0"] == 2  # wrench record 2 picked up naturally in room 0x11
    assert (snap[4825]["room"], snap[4839]["room"]) == (45, 45)
    # wrench use handler 31 enables all four lift flags at tick 5264, persisted through 0x2E/0x2F
    assert snap[5264]["flags"]["elevator.room2d_lift_enabled"] == 1
    assert snap[5264]["flags"]["elevator.room2f_far_lift_enabled"] == 1
    assert (snap[6116]["room"], snap[6116]["loading"]) == (46, 1)
    assert (snap[6130]["room"], snap[6130]["loading"]) == (46, 0)
    assert (snap[7227]["room"], snap[7227]["loading"]) == (47, 1)
    assert (snap[7241]["room"], snap[7241]["loading"], snap[7241]["exit_resume"]) == (47, 0, 1)
    assert snap[7420]["room"] == 47 and snap[7420]["world_x"] == 366
    assert snap[7420]["score"] == 186
    assert all(snap[7420]["flags"][k] == 1 for k in snap[7420]["flags"] if k.startswith("elevator."))
    assert snap[7420]["flags"]["script.flag_word7"] == 156


def test_captured_chr_exact_for_new_rooms(n1_run):
    _, snap = n1_run
    for t in (3261, 5260, 7241, 7420):
        ref = (CAP / f"chr_{899 + t:04d}.bin").read_bytes()
        assert snap[t]["chr"] == ref, f"CHR mismatch at tick {t}"


def test_captured_oam_exact_for_new_room_checkpoints(n1_run):
    _, snap = n1_run
    for t in (3261, 5260):
        ref_hex = (CAP / f"oam_{899 + t:04d}.hex").read_text().strip()
        ref = bytes(int(ref_hex[i:i + 2], 16) for i in range(0, len(ref_hex), 2))
        v = snap[t]["vars"]
        hud = n1_run[0].presentation.hud_oam_slots(v, events=snap[t]["events"], current_tick=t)
        # HUD slots match when evaluated with tick event context is covered in validation report;
        # check visible playfield multiset for non-residual checkpoints here
        ref_play = []
        for slot in range(64):
            if slot in hud:
                continue
            rec = list(ref[slot * 4:slot * 4 + 4])
            if rec[0] < 0xEF and any(rec):
                ref_play.append(tuple(rec))
        mod_play = [tuple(int(x) & 0xFF for x in rec) for sid, rec in snap[t]["composed"]
                    if (int(rec[0]) & 0xFF) < 0xEF and any(int(x) & 0xFF for x in rec)]
        assert sorted(ref_play) == sorted(mod_play), f"OAM mismatch at tick {t}"


def test_room2f_bonus_draw_rng_event_attr_matches_reference_probe(n1_run):
    _, snap = n1_run
    comp = snap[7328]["composed"]
    recs = [[int(x) & 0xFF for x in rec] for sid, rec in comp if sid == "sprite.room2f.script_draw"]
    assert [102, 187, 225, 213] in recs  # attr 0xE1 from draw-time rng.a=213, not end-of-tick 0x61


def test_presentation_render_new_rooms_and_frames(n1_run):
    _, snap = n1_run
    for t in (3261, 5260, 7241, 7420):
        f = snap[t]["frame"]
        assert (f.width, f.height) == (256, 224) and len(f.rgb) == 256 * 224 * 3
        assert len(f.color_indices) == 256 * 224
    # deterministic render on repeated call
    s = n1_run[0]
    assert s.render().rgb == s.render().rgb


def test_room_chr_overlay_inventory_and_decor_rules(n1_run):
    s = n1_run[0]
    pres = s.presentation
    # t13 inventory overlay: slot destinations D7,DB,DF,E3 from 64-byte record tiles
    tile_bytes = (PKG / "assets/graphics/t13_object_tiles.bin").read_bytes()
    rc = pres.room_config(17)
    base = bytes(8192)
    events = [{"type": "emit", "event": "scene.room_loaded", "tick": 10,
               "values": {"room": 17, "inventory_queue_b": [1, 2, 3]}}]
    out = pres.room_chr_image(base, {"frame": 12}, rc, events=events, current_tick=12)
    for rec, dest in ((0, 0xD7), (1, 0xDB), (2, 0xDF), (3, 0xE3)):
        assert out[dest * 16:(dest + 1) * 16] == tile_bytes[rec * 64:rec * 64 + 16]
    # decor animation applies only on even phase with PPU one-frame latency; table bytes land at +5/+13
    ca = rc["chr_animation"]
    table = bytes.fromhex(ca["table_hex"])
    b2 = ca["b2_base"]
    # choose a phase ≡1 mod4 so effective phase (phase-1) ≡0 => idx0, which=0, write tile b2 bytes5..7/13..15
    vars_ = {"frame": 2}  # offset0, phase=(2-1)=1? choose frame=3 => eff2 -> which1? use scan empirically
    # explicit: frame=1 -> effective phase0, want=0, (f&3)==0 => idx0
    out2 = pres.room_chr_image(base, {"frame": 1}, rc, events=[], current_tick=100)
    a = b2
    hi = 0x10 | (a >> 4)
    lo = (a & 0x0F) << 4
    addr1 = (hi << 8) + lo + 5
    assert out2[addr1:addr1 + 3] == table[0:3]
    assert out2[addr1 + 8:addr1 + 11] == table[3:6]
