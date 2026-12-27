"""Phase 16-19 HUD, raster, HUD OAM, door update and auxiliary object tests."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.presentation_model import Room0Presentation  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
V14 = PKG / "game_ir.json"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
S4 = PKG / "scenarios/s4_key_interaction.json"
S3 = PKG / "scenarios/s3_jump.json"
REF = PKG / "evidence/fceux_reference"


def _actions(doc):
    acts = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


@pytest.fixture(scope="module")
def replay_s4():
    session = Room0Session(V14, key_bindings={})
    doc = json.loads(S4.read_text(encoding="utf-8"))
    acts = _actions(doc)
    pres = session.renderer.presentation
    frames = {}
    vars_by_tick = {}
    shots = set(doc["screenshot_ticks"])
    snaps = set(doc["snapshot_ticks"])
    oam = {}
    nt = {}
    for t in range(0, doc["ticks"] + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        if t in shots:
            frames[t] = session.render()
        if t in snaps:
            vars_by_tick[t] = dict(session.engine.vars)
            p = REF / "s4_key_interaction" / f"snap_{899 + t:04d}_oam.bin"
            if p.is_file():
                oam[t] = p.read_bytes()
            p2 = REF / "s4_key_interaction" / f"snap_{899 + t:04d}_nt.bin"
            if p2.is_file():
                nt[t] = p2.read_bytes()
    return {"session": session, "frames": frames, "vars": vars_by_tick, "oam": oam, "nt": nt,
            "pres": pres, "events": list(session.engine.events)}


def _fceux_index(path: Path, rgb_table):
    im = Image.open(path).convert("RGB")
    assert im.size == (256, 224)
    px = im.load()
    cache = {}
    out = bytearray(256 * 224)
    for y in range(224):
        for x in range(256):
            c = px[x, y]
            if c not in cache:
                cache[c] = min(range(64), key=lambda i: sum((rgb_table[i][k] - c[k]) ** 2 for k in range(3)))
            out[y * 256 + x] = cache[c]
    return bytes(out)


def _mismatches(proto: bytes, ref: bytes):
    return [(i % 256, i // 256, proto[i], ref[i]) for i in range(len(proto)) if proto[i] != ref[i]]


def test_hud_tilemap_and_palette_reconstruction(replay_s4):
    pres: Room0Presentation = replay_s4["pres"]
    tm = pres.res.tilemap("tilemap.hud_raster")
    assert (tm.width, tm.height) == (32, 5)
    # row 0 solid $D2, rows 1..4 ROM fixed-bank HUD rows 25..28
    assert tm.tiles[:32] == bytes([0xD2] * 32)
    rom = (REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes").read_bytes()
    fixed = 16 + 15 * 16384
    assert tm.tiles[32:] == rom[fixed + 0x124F: fixed + 0x124F + 128]
    assert tm.attributes == rom[fixed + 0x12D3: fixed + 0x12D3 + 16]
    # visible rows 25..28 / attributes for rows with overlays from state tick 0
    s0 = Room0Session(V14, key_bindings={})
    hud = s0.renderer.presentation.hud_tiles(s0.engine.vars)
    assert hud["rows"] == 5
    assert hud["tiles"][3][5:9] == [0xD4, 0xD4, 0xD4, 0xD4]
    assert hud["tiles"][3][23:25] == [0xD3, 0xD3]
    assert hud["tiles"][4][1:31] == list(tm.tiles[4 * 32 + 1:4 * 32 + 31])
    # score overlay changes only row 3 cols 5..8
    v = dict(s0.engine.vars)
    v["score"] = 42
    hud2 = s0.renderer.presentation.hud_tiles(v)
    assert hud2["tiles"][3][5:9] == [0xD4, 0xD4, 0xD8, 0xD6]
    # attribute rows: row 4 uses second attribute row (16-byte attribute blob)
    assert hud["palette_indices"][4][0] == 0 and hud["palette_indices"][4][6] == 1
    assert pres.palette_colors("palette.hud_raster") == [13, 6, 22, 38, 13, 41, 25, 38, 13, 6, 22, 38, 13, 6, 29, 16]


def test_raster_presentation_data_and_sprite0_marker(replay_s4):
    pres: Room0Presentation = replay_s4["pres"]
    assert pres.canvas["source_ppu_scanlines"] == [8, 231]
    assert (pres.canvas["width"], pres.canvas["height"]) == (256, 224)
    r = pres.raster
    assert r["playfield"]["canvas_rows"] == [0, 183]
    assert r["playfield"]["ppu_scanlines"] == [8, 191]
    assert r["transition_scanline"]["ppu_scanline"] == 192
    assert r["transition_scanline"]["canvas_row"] == 184
    assert r["transition_scanline"]["background"]["color_index"] == 6
    assert r["transition_scanline"]["sprite0_pixel"] == {"x": 0, "color_index": 13}
    assert [fb["ppu_scanlines"] for fb in r["forced_blank"]] == [[193, 196], [229, 239]]
    hw = r["hud_window"]
    assert hw["ppu_scanlines"] == [197, 228]
    assert hw["canvas_rows"] == [189, 220]
    assert hw["tilemap_ref"] == "tilemap.hud_raster"
    assert hw["source_tilemap_rows"] == [1, 4]
    assert hw["palette_ref"] == "palette.hud_raster"
    assert hw["coarse_y_preset"] == 25
    assert r["sprite0"]["oam_record"] == [0xBF, 0x00, 0x00, 0x00]
    assert r["sprite0"]["hit_scanline"] == 192
    ps = r["palette_state"]
    assert ps["playfield_bg_ref"] == "palette.room0_bg"
    assert ps["playfield_sprites_ref"] == "palette.room0_sprites_nmi"
    assert ps["hud_bg_ref"] == "palette.hud_raster"
    writes = {w["ppu_addr"]: w["value"] for w in ps["hud_palette_writes"]}
    assert writes == {"$3F00": 0x0D, "$3F01": 0x06, "$3F02": 0x16, "$3F03": 0x26,
                      "$3F05": 0x29, "$3F06": 0x19, "$3F07": 0x26}
    assert ps["nmi_sprite_palette_write"]["values"] == [0x0D, 0x10, 0x15, 0x0D, 0x0D, 0x26, 0x36]
    assert pres.frame_counter["ir_var"] == "frame"
    assert pres.frame_counter["offset"] == 4


def test_hud_oam_overlay_generation_matches_fceux(replay_s4):
    pres: Room0Presentation = replay_s4["pres"]
    assert replay_s4["oam"], "reference OAM snapshots missing"
    for t, oam_bytes in sorted(replay_s4["oam"].items()):
        vars_now = replay_s4["vars"][t]
        slots = pres.hud_oam_slots(vars_now)
        assert set(slots) == set(range(2, 18)) | {0}
        for slot, rec in slots.items():
            assert rec == list(oam_bytes[slot * 4:slot * 4 + 4]), (t, slot, rec)
        # spot-check the key icon moves into group 2 at tick 400 and group 3 from tick 403
    s = Room0Session(V14, key_bindings={})
    v = s.engine.vars
    slots0 = pres.hud_oam_slots(v)
    assert slots0[0] == [0xBF, 0, 0, 0]
    assert [slots0[i][1] for i in (2, 3, 4, 5)] == [0xD7, 0xD8, 0xD9, 0xDA]
    assert slots0[2][3] == 0x14  # group 0 clamped from $48 to $14
    v2 = dict(v)
    v2["queue.a0"] = 4
    v2["queue.timer0"] = 0
    s2 = pres.hud_oam_slots(v2)
    assert [s2[i][1] for i in (2, 3, 4, 5)] == [0xE7, 0xE8, 0xE9, 0xEA]
    v3 = dict(v)
    v3["queue.a3"] = 4
    v3["queue.timer3"] = 0x20  # group 3 x = $90+$20 = $B0 >= $A0 -> 4 slots clamp to $14
    s3 = pres.hud_oam_slots(v3)
    assert all(s3[i][3] == 0x14 for i in (14, 15, 16, 17))
    v4 = dict(v)
    v4["queue.a3"] = 4
    v4["queue.timer3"] = 0x08  # base x=$98; right column x=$A0 clamps only right column
    s4 = pres.hud_oam_slots(v4)
    assert s4[14][3] == 0x98 and s4[15][3] == 0x14 and s4[16][3] == 0x98 and s4[17][3] == 0x14


def test_initial_frame_pixel_exact_against_fceux_reference(replay_s4):
    frame = replay_s4["frames"][0]
    assert (frame.width, frame.height) == (256, 224)
    rgb = json.loads((PKG / "assets/palettes/nes_rgb_fceux.json").read_text(encoding="utf-8"))["colors"]
    ref = _fceux_index(REF / "s0_initial/shot_0899.png", rgb)
    mism = _mismatches(frame.color_indices, ref)
    assert mism == []
    # region sanity: playfield, transition row, HUD content are present
    out = frame.color_indices
    assert all(out[185 * 256 + x] == 13 for x in range(256))  # forced blank
    assert out[184 * 256 + 7] == 6 and out[184 * 256 + 0] == 13
    assert all(out[221 * 256 + x] == 13 for x in range(256))  # forced blank lower
    assert any(out[y * 256 + x] == 44 for y in range(0, 184) for x in range(256))  # playfield cyan


def test_s4_checkpoint_pixels_match_fceux_with_classified_transition_variance(replay_s4):
    rgb = json.loads((PKG / "assets/palettes/nes_rgb_fceux.json").read_text(encoding="utf-8"))["colors"]
    doc = json.loads(S4.read_text(encoding="utf-8"))
    exact = []
    classified = {}
    for t in doc["screenshot_ticks"]:
        ref = _fceux_index(REF / f"s4_key_interaction/shot_{899 + t:04d}.png", rgb)
        mism = _mismatches(replay_s4["frames"][t].color_indices, ref)
        if t in (400, 403):
            assert 0 < len(mism) <= 7
            assert all(y == 184 and 1 <= x <= 7 and a == 6 and b == 13 for x, y, a, b in mism)
            classified[t] = len(mism)
        else:
            assert mism == [], (t, mism[:5])
            exact.append(t)
    assert exact == [0, 331, 332, 576, 577, 578, 600]
    assert set(classified) == {400, 403}


def test_jump_idle_composite_frame_phase_and_visual_exactness():
    session = Room0Session(V14, key_bindings={})
    doc = json.loads(S3.read_text(encoding="utf-8"))
    acts = _actions(doc)
    rgb = json.loads((PKG / "assets/palettes/nes_rgb_fceux.json").read_text(encoding="utf-8"))["colors"]
    for t in range(0, doc["ticks"] + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        if t == 35:
            frame = session.render()
            ref = _fceux_index(REF / "s3_jump/shot_0934.png", rgb)
            assert _mismatches(frame.color_indices, ref) == []
            # semantic OAM uses the presentation frame_counter offset 4 for $0048-driven animation
            pres = session.renderer.presentation
            oam_vars = pres.semantic_oam_vars(session.engine.vars)
            assert (oam_vars["frame"] - session.engine.vars["frame"]) & 0xFF == 4


def test_door_patch_descriptors_from_rom_and_application_timing(replay_s4):
    pres: Room0Presentation = replay_s4["pres"]
    patches = pres.door_cfg["patches"]
    assert patches["44"]["x_arg"] == 13 and patches["44"]["y_arg"] == 4
    assert patches["44"]["columns"] == [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [196, 197, 195, 197]]
    assert patches["44"]["attr_byte"] == 0x88
    assert patches["52"]["columns"] == [[0, 0, 93, 95], [0, 0, 94, 96], [0, 0, 94, 96], [195, 197, 94, 96]]
    assert patches["52"]["attr_byte"] == 0xA8
    events = replay_s4["events"]
    def applied_at(tick):
        return [p["patch"] for p in pres.applied_patches(events, tick)]
    assert applied_at(575) == []
    assert applied_at(576) == [44]
    assert applied_at(577) == [44, 52]
    assert applied_at(600) == [44, 52]
    # patched world tilemap matches the two 4x4 blocks and attribute bytes
    vars576 = replay_s4["vars"].get(576)
    events_at = events  # pres filters by current_tick internally for events
    bg575 = pres.patched_background(replay_s4["vars"][576], events=events_at, current_tick=575)
    assert bg575["applied_patches"] == []
    bg576 = pres.patched_background(replay_s4["vars"][576], events=events_at, current_tick=576)
    W = bg576["width"]
    t576 = bg576["tiles"]
    # patch 44 cleared top 3 columns of rows 16..19, kept right arch column
    for r in range(16, 20):
        assert [t576[r * W + c] for c in range(52, 56)] == [0, 0, 0, [0xC4, 0xC5, 0xC3, 0xC5][r - 16]]
    assert bg576["attributes"][4 * (W // 4) + 13] == 0x88
    assert bg576["attributes"][5 * (W // 4) + 13] == 0xAA
    bg577 = pres.patched_background(replay_s4["vars"][577], events=events_at, current_tick=577)
    t577 = bg577["tiles"]
    for r in range(20, 24):
        row = [t577[r * W + c] for c in range(52, 56)]
        expected = {
            20: [0, 0, 0, 0xC3],
            21: [0, 0, 0, 0xC5],
            22: [0x5D, 0x5E, 0x5E, 0x5E],
            23: [0x5F, 0x60, 0x60, 0x60],
        }[r]
        assert row == expected
    assert bg577["attributes"][5 * (W // 4) + 13] == 0xA8


def test_door_open_visual_matches_fceux_reference(replay_s4):
    rgb = json.loads((PKG / "assets/palettes/nes_rgb_fceux.json").read_text(encoding="utf-8"))["colors"]
    for t in (576, 577, 578, 600):
        ref = _fceux_index(REF / f"s4_key_interaction/shot_{899 + t:04d}.png", rgb)
        mism = _mismatches(replay_s4["frames"][t].color_indices, ref)
        assert mism == [], (t, mism[:5])
    # door changed between tick 575 (not rendered in refs) and 576: use model render with/without patch
    session = Room0Session(V14, key_bindings={})
    doc = json.loads(S4.read_text(encoding="utf-8"))
    acts = _actions(doc)
    for t in range(1, 577):
        session.step(acts.get(t, set()))
    open_frame = session.render()
    closed_frame = session.renderer.render(session.engine.vars, events=[], current_tick=576)
    diff = [(i % 256, i // 256) for i in range(256 * 224)
            if open_frame.color_indices[i] != closed_frame.color_indices[i]]
    assert diff
    # differences confined to the door block (world tiles 52..55 x rows 16..23 at scroll 224)
    for x, y in diff:
        assert 192 <= x < 224 and 120 <= y < 184, (x, y)


def test_auxiliary_meter_bonus_objects_presentation_and_semantics(replay_s4):
    pres: Room0Presentation = replay_s4["pres"]
    aux = pres.config["auxiliary_objects"]["meter_bonus_room0"]
    assert aux["world_x"] == [408, 440] and aux["screen_y"] == 88
    assert aux["sprite_source"] == "sprite.room0.meter_bonus"
    # OAM at tick 576 includes the two 2-sprite torch records (tiles 0x84/0x85, attr 1)
    session = Room0Session(V14, key_bindings={})
    doc = json.loads(S4.read_text(encoding="utf-8"))
    acts = _actions(doc)
    for t in range(1, 577):
        session.step(acts.get(t, set()))
    oam_vars = session.renderer.presentation.semantic_oam_vars(session.engine.vars)
    sem = session.renderer.build_semantic_oam(oam_vars, events=session.engine.events, current_tick=576)["sources"]
    recs = [list(r) for sid, rs in sem.items() if "meter_bonus" in sid for r in rs]
    assert sorted(recs) == sorted([
        [80, 0x84, 1, 184], [88, 0x85, 1, 184],
        [80, 0x84, 1, 216], [88, 0x85, 1, 216],
    ])
    # semantic overlap state was already handled by the engine (no state change in scenario)
    assert session.engine.vars["meter.value"] == 0


def test_v013_legacy_renderer_and_model_unaffected():
    s13 = Room0Session(V13, key_bindings={})
    assert s13.renderer.presentation.enabled is False
    assert s13.presentation_state() is None
    frame = s13.render()
    assert (frame.width, frame.height) == (256, 224)
    # v0.13 legacy HUD tilemap remains 32x4
    hud = s13.renderer.visible_hud_tiles(s13.engine.vars)
    assert hud["rows"] == 4


def test_render_is_read_only_and_byte_deterministic(replay_s4):
    session = Room0Session(V14, key_bindings={})
    for t in range(1, 400):
        session.step(_actions(json.loads(S4.read_text(encoding="utf-8"))).get(t, set()))
    before_vars = copy.deepcopy(session.engine.vars)
    before_events = copy.deepcopy(session.engine.events)
    before_hash = session.state_hash()
    a = session.render()
    b = session.render()
    assert a.rgb == b.rgb and a.color_indices == b.color_indices
    assert session.engine.vars == before_vars
    assert session.engine.events == before_events
    assert session.state_hash() == before_hash
