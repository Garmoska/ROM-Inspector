"""Phase 28-31 static/dynamic presentation validation tests (Game IR v0.17.0)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.presentation_model_v15 import MultiRoomPresentation  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
IR17 = PKG / "game_ir.json"
EV = PKG / "evidence"


@pytest.fixture(scope="module")
def ir():
    return json.loads(IR17.read_text(encoding="utf-8"))


def test_static_presentation_validation_report_all_50():
    rep = json.loads((EV / "static_presentation_validation.json").read_text(encoding="utf-8"))
    assert rep["rooms_total"] == 50
    assert rep["rooms_passed"] == 50
    assert rep["all_passed"] is True
    for row in rep["rows"]:
        assert row["pass"] is True, row
        assert row["pixel_mismatches"] == 0
        assert all(row["data_checks"].values()), row
        assert all(row["playfield_window_checks"])


def test_renderer_renders_every_room_deterministically(ir):
    session = Room0Session(str(IR17))
    renderer = session.renderer
    for rid in range(50):
        vars_ = {v["id"]: int(v["init"]) for v in ir["state"]["variables"]}
        vars_["scene.room_id"] = rid
        vars_["scene.loading"] = 1
        vars_["scene.load_ticks_left"] = 2
        vars_["tmp.load_step"] = 13
        vars_["scroll.left_x"] = 0
        vars_["scroll.left_x_hi"] = 0
        vars_["scroll.fine"] = 0
        vars_["scroll.map_col"] = 0
        f1 = renderer.render(vars_, events=[], current_tick=1)
        f2 = renderer.render(vars_, events=[], current_tick=1)
        assert f1.width == 256 and f1.height == 224
        assert hashlib.sha256(f1.rgb).digest() == hashlib.sha256(f2.rgb).digest()
        # normal gameplay frame (sprites enabled) renders without error for every room
        v2 = dict(vars_)
        v2["scene.loading"] = 0
        v2["scene.load_ticks_left"] = 0
        f3 = renderer.render(v2, events=[], current_tick=10)
        assert hashlib.sha256(f3.rgb).digest() == hashlib.sha256(
            renderer.render(v2, events=[], current_tick=10).rgb).digest()


def test_presentation_configs_complete_and_room_specific(ir):
    pres = ir["presentation"]
    rooms = pres["rooms"]
    assert len(rooms) == 50
    # backdrop matches palette variant[0] byte0 for every new room
    for rid in ir["extensions"]["phase28_31"]["added_room_ids"]:
        rc = rooms[str(rid)]
        tag = f"r{rid:02x}"
        pal = json.loads((PKG / f"assets/palettes/bg_{tag}.json").read_text(encoding="utf-8"))
        assert int(rc["playfield_backdrop_color"]) == int(pal["variants"][0][0])
    # priority pass configs match a stream entry and threshold
    idx = {s["id"]: s for s in ir["scenes"]}
    for key, rc in rooms.items():
        pp = rc.get("priority_pass")
        if pp is None:
            continue
        entries = idx[rc["scene_id"]]["room_script_stream"]["entries"]
        match = [e for e in entries if e["kind"] == pp["kind"] and int(e["order"]) == int(pp["stream_order"])]
        assert match, (key, pp)
        assert int(match[0]["parameters"]["priority_threshold"]) == int(pp["threshold"])
    # decor CHR animation configs for all rooms with decor_animation stream entries
    expected_decor = {17, 18, 20, 24, 27, 28, 29, 30, 31, 47}
    got_decor = {int(k) for k, v in rooms.items() if "chr_animation" in v}
    assert expected_decor <= got_decor
    for rid in expected_decor:
        ca = rooms[str(rid)]["chr_animation"]
        assert ca["kind"] == "decor_chr_patch" and ca["table_byte_length"] == 48
        assert len(bytes.fromhex(ca["table_hex"])) == 48
    # door dynamic background patches configured for new door rooms
    expected_dyn_new = {8, 9, 10, 11, 12, 32}
    got_dyn_new = {int(k) for k, v in rooms.items() if "dynamic_background" in v}
    assert expected_dyn_new <= got_dyn_new
    for rid in expected_dyn_new:
        patches = rooms[str(rid)]["dynamic_background"]["patches"]
        assert len(patches) == 2
        for p in patches.values():
            assert len(p["columns"]) == 4 and all(len(c) == 4 for c in p["columns"])


def test_dynamic_chr_overlay_runtime(ir):
    rm = ResourceManager(ir, PKG)
    pres = MultiRoomPresentation(ir, rm)
    assert pres.enabled and pres.is_v016 and pres.is_v017
    base_chr = rm.file_bytes("chr.r12")
    vars_ = {v["id"]: int(v["init"]) for v in ir["state"]["variables"]}
    vars_["frame"] = 4  # even frame phase -> decor animation writes apply
    rc = pres.room_config(0x12)
    out = pres.room_chr_image(base_chr, vars_, rc, events=[], current_tick=10)
    assert len(out) == 8192
    assert out != base_chr
    # v0.16 path remains unchanged (no overlay)
    ir16 = json.loads((REPO_ROOT / "output/semantic-model-v2/phase-24-27/game_ir.json").read_text(encoding="utf-8"))
    pres16 = MultiRoomPresentation(ir16, ResourceManager(ir16, REPO_ROOT / "output/semantic-model-v2/phase-24-27"))
    assert pres16.is_v016 and not getattr(pres16, "is_v017", False)
    rc16 = pres16.room_config(0)
    assert pres16.room_chr_image(rm.file_bytes("chr.room0"), vars_, rc16) == rm.file_bytes("chr.room0")
