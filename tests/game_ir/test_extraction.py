from __future__ import annotations
from game_ir_fixtures import *  # noqa: F401,F403 (fixtures + sys.path setup)
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
VERTICAL = PHASE8 / "vertical_slice"
MANIFEST = REPO_ROOT / "output/semantic-model-v2/phase-8/resource_manifest.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_shipped_assets_match_manifest_hashes():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["capture_bytes_used_as_reconstruction_input"] is False
    assert m["resource_count"] == len(m["resources"]) == 20
    assert m["source_rom"]["sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    for r in m["resources"]:
        p = PHASE8 / r["destination_path"]
        assert p.is_file(), r["destination_path"]
        assert sha(p) == r["sha256"], r["resource_id"]
        if "decoded_size_bytes" in r:
            assert p.stat().st_size == r["decoded_size_bytes"]
    # standalone vertical slice assets are a deterministic copy
    for f in m["files"]:
        a = PHASE8 / "assets" / f
        b = VERTICAL / "assets" / f
        assert a.is_file() and b.is_file()
        assert sha(a) == sha(b), f


def test_extracted_rom_constants_and_provenance():
    assets = VERTICAL / "assets"
    # CHR is the frozen Phase 7 static room-0 reconstruction
    chr_ = (assets / "graphics/chr_room0.bin").read_bytes()
    ref_chr = (REPO_ROOT / "output/semantic-model-v2/phase-7/chr_ram_reconstruction.room0_regression.bin").read_bytes()
    assert len(chr_) == 8192 and chr_ == ref_chr
    rom = (REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes").read_bytes()
    prg = rom[16:]
    b1, b2, b5, b15 = prg[0x4000:0x8000], prg[0x8000:0xC000], prg[0x14000:0x18000], prg[0x3C000:0x40000]
    assert (assets / "raw/room0_map.bin").read_bytes() == b2[0x0001:0x0001 + 90]
    assert (assets / "raw/room0_header.bin").read_bytes() == b1[0x1FC6:0x1FC6 + 22]
    assert (assets / "raw/room0_collision_aux.bin").read_bytes() == b1[0x39AA:0x39AA + 32]
    assert (assets / "raw/room0_descriptors.bin").read_bytes() == b5[0x0001:0x0001 + 1700]
    tiles = (assets / "tilemaps/room0_tiles.bin").read_bytes()
    assert len(tiles) == 60 * 24
    assert tiles[0] == 0x51  # first descriptor tile
    coll = (assets / "tilemaps/room0_collision.bin").read_bytes()
    assert coll[22 * 60 + 5] == 1  # floor
    assert coll[18 * 60 + 6] == 1  # table top
    assert coll[15 * 60 + 6] == 0  # open air
    assert coll[3 * 60 + 20] == 1  # ceiling beam
    hud = (assets / "tilemaps/hud_tiles.bin").read_bytes()
    assert len(hud) == 128 and hud[:32] == b"\xd2" * 32
    assert hud[32:36] == bytes.fromhex("dfe0edf0")
    bg = json.loads((assets / "palettes/bg_room0.json").read_text())["colors"]
    assert bg == [0x0D, 0x2C, 0x16, 0x06, 0x0D, 0x20, 0x29, 0x06, 0x0D, 0x06, 0x16, 0x26, 0x0D, 0x06, 0x1D, 0x10]
    sp = json.loads((assets / "palettes/sprite_room0.json").read_text())["colors"]
    assert sp[:8] == [0x0D, 0x0D, 0x10, 0x20, 0x0D, 0x0D, 0x15, 0x26]
    # metasprite table / animation tables are decoded from fixed ROM
    ms = json.loads((assets / "sprites/player_metasprites.json").read_text())
    assert ms["frame_count"] == 64 and len(ms["frames"]) == 128
    f0 = next(fr for fr in ms["frames"] if fr["index"] == 0 and fr["flip"] == 0)
    assert f0["source_pointer"] == "$E475"
    assert [(p["dx"], p["dy"], p["tile"], p["attr"]) for p in f0["parts"]] == [
        (-16, -19, 5, 0x81), (7, -19, 5, 0xC1), (-8, -8, 9, 0x01), (-1, -8, 9, 0x41)]
    anims = json.loads((assets / "sprites/animations.json").read_text())
    assert anims["states"]["0"]["script"] == [0x00, 0x01, 0x80]
    assert anims["states"]["4"]["script"][0] == 0x4C
    assert anims["states"]["28"]["script"] == [0x34, 0x34, 0x35, 0x35, 0x34, 0x35, 0x34, 0x35, 0x34, 0x34, 0x35, 0x35, 0x34, 0x34, 0x35, 0x35, 0x80]
    sfx = json.loads((assets / "audio/sfx_9.json").read_text())
    assert sfx["original_sfx_id"] == 9 and sfx["channel_slot_offset"] == 0x0C
    assert sfx["note_duration_pair_hex"] == b15[0xFF12 - 0xC000:0xFF12 - 0xC000 + 2].hex()
    # T13 key decor derivation
    decor = json.loads((assets / "metadata/room0_decor.json").read_text())["decor_sprites"][0]
    assert decor["world_x"] == 0x64 and decor["tiles"] == {"top_left": 0xE7, "top_right": 0xE8, "bottom_left": 0xE9, "bottom_right": 0xEA}


def test_extraction_reproducible_in_isolated_dir(tmp_path):
    out = tmp_path / "out"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(REPO_ROOT / "tools/game_ir/extract_assets.py"), "--repo-root", str(REPO_ROOT), "--out-root", str(out)]
    p1 = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p1.returncode == 0, p1.stderr
    m1 = json.loads((out / "resource_manifest.json").read_text())
    shipped = json.loads(MANIFEST.read_text())
    assert {r["resource_id"]: r["sha256"] for r in m1["resources"]} == {r["resource_id"]: r["sha256"] for r in shipped["resources"]}
    # rerun into same dir: outputs must be byte-identical
    before = {r["resource_id"]: (out / r["destination_path"]).read_bytes() for r in m1["resources"]}
    manifest_before = (out / "resource_manifest.json").read_bytes()
    p2 = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p2.returncode == 0, p2.stderr
    assert (out / "resource_manifest.json").read_bytes() == manifest_before
    assert {r["resource_id"]: (out / r["destination_path"]).read_bytes() for r in m1["resources"]} == before
