from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import hashlib, json
from pathlib import Path

P11_SOURCE_ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_manifest_counts_provenance_and_hashes():
    manifest = load_json(VERTICAL / "resource_manifest.json")
    assert manifest["schema"] == "rom-inspector-phase11-resource-manifest/1"
    assert manifest["resource_count"] == 88 and len(manifest["resources"]) == 88
    assert len(manifest["files"]) == 89
    assert manifest["source_rom"]["sha256"] == P11_SOURCE_ROM_SHA
    assert manifest["capture_bytes_used_as_reconstruction_input"] is False
    by_id = {r["resource_id"]: r for r in manifest["resources"]}
    assert len(by_id) == 88
    # all resources carry provenance and matching payload hashes
    for r in manifest["resources"]:
        assert r["source_rom_sha256"] == P11_SOURCE_ROM_SHA
        assert r["destination_path"].startswith("assets/")
        assert r["sha256"] and r["evidence_refs"]
        assert r["source_cpu_address"]
        if r["source_cpu_address"] != "n/a":
            assert r["source_bank"] is not None
        # Resources with numeric PRG offsets must carry both bank-relative and file offsets (+16-byte header).
        if r["source_file_offset"] is not None or r["source_prg_offset"] is not None:
            assert isinstance(r["source_file_offset"], int) and isinstance(r["source_prg_offset"], int)
            assert r["source_file_offset"] == r["source_prg_offset"] + 16
        p = VERTICAL / r["destination_path"]
        assert p.is_file() and _sha(p) == r["sha256"]
    for rid in ("table.audio_pattern_region", "table.t02_handler6_meters", "table.secret_rooms",
                "table.audio_song_ch0_lo", "tilemap.room13.tiles", "table.aux_script_stream_room0e", "audio.sfx_6", "audio.sfx_19"):
        assert rid in by_id, rid
    # phase11 additions: 44 new resources relative to the protected Phase 10 manifest (44 -> 88)
    m10 = load_json(REPO_ROOT / "output/semantic-model-v2/phase-10/vertical_slice/resource_manifest.json")
    old_ids = {r["resource_id"] for r in m10["resources"]}
    p11_new = [r for r in manifest["resources"] if r["resource_id"] not in old_ids]
    assert len(p11_new) == 44 and old_ids <= set(by_id)


def test_clean_reextraction_identical():
    check = load_json(VERIFY_DIR / "reextraction_check.json")
    assert check["result"] == "PASS" and check["manifest_identical"] and check["all_assets_identical"]
    assert check["resource_count"] == 88 and check["files_count"] == 89
    assert check["capture_bytes_used_as_reconstruction_input"] is False
    assert check["manifest_sha256_shipped"] == _sha(VERTICAL / "resource_manifest.json")
    # reextract dataset still on disk and equal
    reex = VERIFY_DIR / "reextract" / "resource_manifest.json"
    assert reex.is_file() and _sha(reex) == check["manifest_sha256_reextract"]


def test_phase11_extractor_is_rom_only_and_manifest_declares_it():
    src = (REPO_ROOT / "tools/game_ir/extract_phase11_assets.py").read_text(encoding="utf-8")
    assert "capture_bytes_used_as_reconstruction_input" in src and "False" in src
    for forbidden in ("states.ndjson", "apu_writes.ndjson", "audio_state.ndjson", "ntphys_", "pal_"):
        assert forbidden not in src
