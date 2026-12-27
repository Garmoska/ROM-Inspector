from __future__ import annotations
from phase9_fixtures import *  # noqa: F401,F403
import hashlib, json, os, subprocess, sys
from pathlib import Path

from game_ir.loader import load_game_ir
from game_ir.systems.resources import ResourceManager


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_phase9_manifest_hashes_and_provenance(vertical_dir):
    m = json.loads((vertical_dir / "resource_manifest.json").read_text())
    assert m["schema"] == "rom-inspector-phase9-resource-manifest/1"
    assert m["capture_bytes_used_as_reconstruction_input"] is False
    assert m["resource_count"] == len(m["resources"]) == 33
    assert len(m["files"]) == 33
    for r in m["resources"]:
        p = vertical_dir / r["destination_path"]
        assert p.is_file(), r["resource_id"]
        assert sha(p) == r["sha256"], r["resource_id"]
        assert p.stat().st_size == r["decoded_size_bytes"], r["resource_id"]
        assert r["source_rom_sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
        assert r.get("evidence_refs") and r.get("completeness") and r.get("confidence")
        assert r.get("decoding_method")


def test_phase9_room0e_assets_match_verified_sources(vertical_dir, repo_root):
    m = {r["resource_id"]: r for r in json.loads((vertical_dir / "resource_manifest.json").read_text())["resources"]}
    assert m["chr.room0"]["sha256"] == "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"
    assert m["chr.room0e"]["sha256"] == "71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa"
    p7 = repo_root / "output/semantic-model-v2/phase-7/chr_ram_reconstruction.room_0E.bin"
    assert (vertical_dir / "assets/graphics/chr_room0e.bin").read_bytes() == p7.read_bytes()
    assert m["tilemap.room0e.tiles"]["decoded_size_bytes"] == 7488
    assert m["tilemap.room0e.attrs"]["decoded_size_bytes"] == 468
    assert m["collision.room0e"]["decoded_size_bytes"] == 7488
    assert m["metadata.room0e"]["decoded_size_bytes"] > 500
    bg = json.loads((vertical_dir / "assets/palettes/bg_room0e.json").read_text())
    sp = json.loads((vertical_dir / "assets/palettes/sprite_room0e.json").read_text())
    assert bg["colors"] == [0x0D, 0x19, 0x29, 0x0D, 0x0D, 0x27, 0x26, 0x0D, 0x0D, 0x16, 0x26, 0x0D, 0x0D, 0x19, 0x16, 0x0D]
    assert sp["colors"] == [0x0D,0x0D,0x10,0x20,0x0D,0x0D,0x15,0x26,0x0D,0x06,0x16,0x26,0x0D,0x0D,0x10,0x23]
    for rid in ("audio.sfx_12", "audio.sfx_15"):
        assert m[rid]["completeness"] == "request_exact"


def test_phase9_extraction_is_deterministic_in_isolated_dir(tmp_path):
    out = tmp_path / "slice"
    env = os.environ.copy(); env["PYTHONDONTWRITEBYTECODE"] = "1"
    for script, extra in ((REPO_ROOT / "tools/game_ir/extract_assets.py", []),
                          (REPO_ROOT / "tools/game_ir/extract_phase9_assets.py", [])):
        p = subprocess.run([sys.executable, str(script), "--out-root", str(out)], cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr
    shipped = json.loads((VERTICAL / "resource_manifest.json").read_text())
    regen = json.loads((out / "resource_manifest.json").read_text())
    assert regen["resources"] == shipped["resources"]
    assert regen["files"] == shipped["files"]
    for rel in shipped["files"]:
        assert (out / "assets" / rel).read_bytes() == (VERTICAL / "assets" / rel).read_bytes(), rel


def test_resources_loaded_by_runtime_match_manifest(ir_doc, resources):
    assert len(resources.file_bytes("chr.room0e")) == 8192
    assert sha(VERTICAL / "assets/graphics/chr_room0e.bin") == "71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa"
    tm = resources.tilemap("tilemap.room0e")
    assert tm.width == 312 and tm.height == 24
    assert tm.collision is not None and len(tm.collision) == 312 * 24
    assert resources.palette_colors("palette.room0e_bg")[0] == 0x0D
    assert resources.audio_descriptor("audio.sfx_12")["data"]["original_sfx_id"] == 12
    assert resources.audio_descriptor("audio.sfx_15")["data"]["original_sfx_id"] == 15
