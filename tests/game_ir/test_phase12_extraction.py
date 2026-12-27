from __future__ import annotations
from phase12_fixtures import *  # noqa: F401,F403
import hashlib, json
from pathlib import Path


def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_manifest_counts_provenance_and_hashes():
    manifest = load_json(VERTICAL / "resource_manifest.json")
    assert manifest["schema"] == "rom-inspector-phase12-resource-manifest/1"
    assert manifest["resource_count"] == 112 and len(manifest["resources"]) == 112
    assert len(manifest["files"]) == 113
    assert manifest["source_rom"]["sha256"] == ROM_SHA
    assert manifest["capture_bytes_used_as_reconstruction_input"] is False
    by_id = {r["resource_id"]: r for r in manifest["resources"]}
    for r in manifest["resources"]:
        assert r["source_rom_sha256"] == ROM_SHA
        assert r["destination_path"].startswith("assets/")
        assert r["sha256"] and r["evidence_refs"]
        assert r["source_cpu_address"]
        if r["source_cpu_address"] != "n/a":
            assert r["source_bank"] is not None
        if r["source_file_offset"] is not None or r["source_prg_offset"] is not None:
            assert isinstance(r["source_file_offset"], int) and isinstance(r["source_prg_offset"], int)
            assert r["source_file_offset"] == r["source_prg_offset"] + 16
        assert _sha(VERTICAL / r["destination_path"]) == r["sha256"], r["resource_id"]
    m11 = load_json(PHASE11 / "vertical_slice/resource_manifest.json")
    old_ids = {r["resource_id"] for r in m11["resources"]}
    new = [r for r in manifest["resources"] if r["resource_id"] not in old_ids]
    assert len(new) == 24 and old_ids <= set(by_id)
    for rid in ("chr.room13", "chr.room15", "table.t02_handler8_bouncing", "table.t02_handler8_vectors",
                "table.script_lift_rooms", "table.aux_script_stream_room15", "table.secret_tile_sequence",
                "table.b8c5_cooldown_y_offsets", "palette.room15_bg", "palette.room15_sprites",
                "tilemap.room15.tiles", "tilemap.room15.attrs", "collision.room15", "audio.sfx_14", "audio.sfx_18", "audio.sfx_3"):
        assert rid in by_id, rid
    # ROM-only CHR reconstruction hashes
    assert by_id["chr.room15"]["sha256"] == "72c1ac4a8b37efb413401e897d947680f976d9c5d3d01e962681bd626ef8617e"
    assert len(load_json(VERTICAL / "assets/palettes/sprite_room15.json")["colors"]) == 16
    assert load_json(VERTICAL / "assets/palettes/sprite_room15.json")["colors"] == [13, 13, 16, 32, 13, 13, 21, 38, 13, 6, 22, 38, 13, 13, 38, 32]


def test_clean_reextraction_identical():
    check = load_json(VERIFY_DIR / "reextraction_check.json")
    assert check["result"] == "PASS" and check["manifest_identical"] and check["all_assets_identical"]
    assert check["resource_count"] == 112 and check["files_count"] == 113
    assert check["capture_bytes_used_as_reconstruction_input"] is False
    assert check["manifest_sha256_shipped"] == _sha(VERTICAL / "resource_manifest.json")
    reex = VERIFY_DIR / "reextract" / "resource_manifest.json"
    assert reex.is_file() and _sha(reex) == check["manifest_sha256_reextract"]


def test_phase12_extractor_is_rom_only_and_no_capture_inputs():
    src = (REPO_ROOT / "tools/game_ir/extract_phase12_assets.py").read_text(encoding="utf-8")
    assert "capture_bytes_used_as_reconstruction_input" in src and "False" in src
    for forbidden in ("states.ndjson", "apu_writes.ndjson", "audio_state.ndjson", "ntphys_", "pal_0", "pal_2", "oam_0", "oam_2", "oam_3", "oam_4"):
        assert forbidden not in src


def test_ir_assets_present_and_validated_by_loader(ir_doc):
    ir = ir_doc.data
    scene_ids = {s["id"] for s in ir["scenes"]}
    assert {"room_0", "room_0e", "room_13", "room_15"} <= scene_ids
    # every resource ref in rendering resolves through the manifest
    ids = {r["resource_id"] for r in load_json(VERTICAL / "resource_manifest.json")["resources"]}
    for src in ir["rendering"]["sprite_sources"]:
        for k in ("metasprite_table_ref", "palette_ref", "room_table", "x_lo_table", "x_hi_table", "y_table", "group_table", "mask_table", "tile_sequence_table", "y_offset_table"):
            if k in src and not str(src[k]).startswith("$"):
                assert src[k] in ids, (src["id"], k, src[k])
