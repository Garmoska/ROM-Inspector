"""Phase 13 static-first tests (universal extraction, collision, OAM/RNG ledger, elevator, item-use, renderer).

These tests use only the original ROM and the new static-first modules; they do not
modify or depend on the accepted Game IR or on the preserved Phase 13 draft engine.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from rom_inspector import phase13_analysis as pa
from rom_inspector import room_extraction as rx
from rom_inspector import room_render_static as rr

REPO_ROOT = Path(__file__).resolve().parents[1]
TARGETS = [0x11, 0x2D, 0x2E, 0x2F]

# Independently verified expected values from the ROM (also equal to the preserved draft assets).
EXPECTED = {
    0x11: {
        "width_tiles": 224, "height_tiles": 24, "solid": 932,
        "chr_sha256": "01671cd1012675e77cec6e163b9c884c7d3a44e26ac01169c651213a5fd53d71",
    },
    0x2D: {"width_tiles": 240, "height_tiles": 24, "solid": 3226,
           "chr_sha256": "53e3516dcb5c4a38cdadb9742897685bf14a03e105b22926b16f1603e1f578fe"},
    0x2E: {"width_tiles": 240, "height_tiles": 24, "solid": 2911,
           "chr_sha256": "2d57700daa7dff7038592dcbcaa81cc909b46fd2de144a5227fe220a7be1a79e"},
    0x2F: {"width_tiles": 240, "height_tiles": 24, "solid": 3189,
           "chr_sha256": "00f1f56562071baa225a7a8ceafd29a12c0fc98b275f9bd76840647c24779502"},
}


@pytest.fixture(scope="module")
def extracted():
    result, images = rx.extract_rooms(TARGETS, REPO_ROOT)
    return result, images


def test_rom_identity():
    rom = rx.load_rom(REPO_ROOT)
    assert hashlib.sha256(rom).hexdigest() == rx.ROM_SHA256
    assert len(rom) == 262160


def test_extraction_dimensions_hashes_and_chr(extracted):
    result, images = extracted
    for rid in TARGETS:
        doc = result["rooms"][f"0x{rid:02X}"]
        exp = EXPECTED[rid]
        assert doc["dimensions"]["width_tiles"] == exp["width_tiles"]
        assert doc["dimensions"]["height_tiles"] == exp["height_tiles"]
        assert doc["dimensions"]["width_pixels"] == exp["width_tiles"] * 8
        assert doc["dimensions"]["height_pixels"] == 192
        assert doc["tilemap"]["solid_tiles"] == exp["solid"]
        assert doc["chr"]["chr_ram_sha256"] == exp["chr_sha256"]
        assert hashlib.sha256(images[rid]).hexdigest() == exp["chr_sha256"]
        assert doc["collision"]["formula"] == "solid = aux[tile >> 3] & (0x80 >> (tile & 7))"
        assert doc["header"]["provenance"]["bank"] == 1
        assert doc["map"]["provenance"]["bank"] == 2
        assert doc["collision"]["provenance"]["bank"] == 1


def test_extraction_determinism(extracted):
    first, _ = extracted
    second, _ = rx.extract_rooms(TARGETS, REPO_ROOT)
    assert first["manifest"]["room_sha256"] == second["manifest"]["room_sha256"]
    assert json.dumps(first["manifest"], sort_keys=True) == json.dumps(second["manifest"], sort_keys=True)


def test_palette_matches_runtime_static_room11(extracted):
    result, _ = extracted
    doc = result["rooms"]["0x11"]
    pal = REPO_ROOT / "output/semantic-model-v2/phase-13/work/prefix_ref/pal_4141.hex"
    if not pal.is_file():
        pytest.skip("runtime palette reference capture not present")
    raw = bytes.fromhex(pal.read_text().strip())
    assert list(raw[:16]) == doc["palettes"]["bg_palette_variant0_colors_16"]
    assert list(raw[16:32]) == doc["palettes"]["sprite_palette_final_16"]


def test_collision_evidence_and_dynamic_9754():
    result, _ = rx.extract_rooms(TARGETS, REPO_ROOT)
    ev = pa.build_collision_evidence(REPO_ROOT, result["rooms"])
    assert all(c["ok"] for c in ev["machine_code_proof"]["checks"])
    assert all(c["match"] for c in ev["header_pointer_checks"])
    assert "no effect on collision" in ev["dynamic_tile_update_9754"]["collision_effect"].lower()
    calls = {c["cpu"]: c["context"] for c in ev["dynamic_tile_update_9754"]["all_call_sites"]}
    assert calls.get("$96CC") == "item_use_handler_6_axe"
    assert calls.get("$96D5") == "item_use_handler_6_axe"
    assert calls.get("$9D65") == "room_script_9D1B_dynamite_blast"
    assert calls.get("$9D6E") == "room_script_9D1B_dynamite_blast"


def test_oam_rng_ledger_and_reconciliation(extracted):
    result, _ = extracted
    budget = pa.build_oam_rng_budget(REPO_ROOT, result["rooms"])
    assert all(c["ok"] for c in budget["rng_routine"]["checks"])
    handlers = budget["handlers"]
    for required in ("$B252", "$B129", "$B43F", "$99A2", "$9D1B", "$95DA", "$A2F9", "$A30D",
                     "$FC2B", "$F4DB", "$F9D6", "$BAFC", "$9DDC", "$F4E1"):
        assert any(required in name for name in handlers), required
    for h in (0, 2, 3, 5, 6, 8, 9, 10, 12):
        assert any(name.startswith(f"t02:h{h}:") for name in handlers), h
    rec = budget["runtime_reconciliation"]
    assert rec["metric_key_frames"]["4148"]["rng_calls"] == 36
    assert rec["metric_key_frames"]["4363"]["rng_calls"] == 9
    assert rec["metric_key_frames"]["4363"]["meter_F3"] == 25
    assert rec["metric_key_frames"]["4398"]["player_mode_AA"] == 1
    assert rec["metric_key_frames"]["4398"]["meter_F3"] == 95
    assert set(rec["divergence_explanations"]) == {"tick_3100_frame_3999", "tick_3464_frame_4363", "tick_3499_frame_4398"}


def test_elevator_model():
    model = pa.build_elevator_model(REPO_ROOT)
    assert all(c["ok"] for c in model["verification_checks"])
    assert model["wrench"]["t13_record"] == 2 and model["wrench"]["world_x"] == 1382
    assert model["controller_handler_31"]["hitbox"]["center_x"] == 1017
    assert model["controller_handler_31"]["hitbox"]["center_y"] == 160
    mine = [l for l in model["lift_table"] if l["is_mine_lift"]]
    assert [(l["room"], l["world_x"], l["flag_cpu"]) for l in mine] == [
        (0x2D, 180, "$0738"), (0x2E, 1076, "$0739"), (0x2F, 1204, "$073A"), (0x2F, 1812, "$073B")]
    assert all(l["y_enable"] == 0 for l in mine)
    assert all(not r["targets_mine_flag_window"] for r in model["generic_handler3_records"])
    assert model["record12_anomaly"]["special_flag_index"] == 2
    assert "persist" in model["persistence"]["room_change"]


def test_item_use_model():
    items = pa.build_item_use_model(REPO_ROOT)
    assert set(items["handlers"]) == {str(h) for h in (31, 3, 6, 25, 2, 5, 8, 13, 18, 23, 24)}
    for rec in ("2", "5", "12", "19", "49", "57", "58", "48", "61"):
        assert rec in items["records"]
    assert items["handlers"]["31"]["required_room"] == "0x2D"
    assert items["handlers"]["6"]["required_room"] == "0x11"
    assert items["handlers"]["25"]["required_room"] == "0x2F"
    assert items["records"]["48"]["item_use_handler_index"] == 0
    assert items["records"]["49"]["item_use_handler_index"] == 0
    assert items["records"]["58"]["room"] == "0x2D"
    assert "UNRESOLVED" in items["cymbals_discrepancy"]["status"]


def test_analysis_determinism():
    result, _ = rx.extract_rooms(TARGETS, REPO_ROOT)
    a = pa.build_oam_rng_budget(REPO_ROOT, result["rooms"])
    b = pa.build_oam_rng_budget(REPO_ROOT, result["rooms"])
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(pa.build_elevator_model(REPO_ROOT), sort_keys=True) == json.dumps(pa.build_elevator_model(REPO_ROOT), sort_keys=True)
    assert json.dumps(pa.build_item_use_model(REPO_ROOT), sort_keys=True) == json.dumps(pa.build_item_use_model(REPO_ROOT), sort_keys=True)


def test_renderer_determinism_and_dimensions(tmp_path):
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    ma = rr.render_all(TARGETS, REPO_ROOT, out_a)
    mb = rr.render_all(TARGETS, REPO_ROOT, out_b)
    assert ma["manifest_sha256"] == mb["manifest_sha256"]
    for f in sorted(out_a.iterdir()):
        assert f.read_bytes() == (out_b / f.name).read_bytes(), f.name
    dims = {0x11: (1792, 192), 0x2D: (1920, 192), 0x2E: (1920, 192), 0x2F: (1920, 192)}
    for rid, (w, h) in dims.items():
        key = f"0x{rid:02X}"
        imgs = ma["rooms"][key]["images"]
        assert imgs["full"]["width"] == w and imgs["full"]["height"] == h
        assert imgs["collision"]["width"] == w and imgs["t02"]["width"] == w and imgs["t13"]["width"] == w
        assert ma["rooms"][key]["t02_objects"] and (key != "0x2F" or True)
        assert ma["rooms"][key]["reproducibility"]["capture_bytes_used"] is False
    full2f = Path(ma["rooms"]["0x2F"]["images"]["full"]["file"]).name
    assert full2f == "room_2f_full.png"
