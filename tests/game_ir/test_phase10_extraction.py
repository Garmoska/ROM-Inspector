from __future__ import annotations
from phase10_fixtures import *  # noqa: F401,F403
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_manifest_complete_and_files_match():
    m = json.loads((VERTICAL / "resource_manifest.json").read_text(encoding="utf-8"))
    assert m["schema"] == "rom-inspector-phase10-resource-manifest/1"
    assert m["resource_count"] == len(m["resources"]) == 44
    assert m["capture_bytes_used_as_reconstruction_input"] is False
    assert m["deterministic"] is True
    assert m["source_rom"]["sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    ids = [r["resource_id"] for r in m["resources"]]
    assert len(ids) == len(set(ids))
    for r in m["resources"]:
        assert r["source_rom_sha256"] == m["source_rom"]["sha256"]
        p = VERTICAL / r["destination_path"]
        assert p.is_file(), r["resource_id"]
        assert _sha(p) == r["sha256"], r["resource_id"]
        assert p.stat().st_size == r["decoded_size_bytes"], r["resource_id"]
        assert r["evidence_refs"] and r["decoding_method"] and r["completeness"] and r["confidence"]
    for rel in m["files"]:
        assert (VERTICAL / "assets" / rel).is_file(), rel


def test_new_phase10_resources_present_and_decoded():
    tables = {t["id"]: t for t in json.loads((VERTICAL / "game_ir.json").read_text(encoding="utf-8"))["resources"]["tables"]}
    assert len(tables) == 9  # move_speed + 8 Phase 10 tables
    for tid, length in (("table.t02_handler0_oscillating", 228), ("table.t02_handler2_toggle", 120),
                        ("table.t02_handler3_toggle", 36), ("table.song_request_by_room", 50),
                        ("table.room_visit_group", 256), ("table.room_visit_bit_masks", 8),
                        ("table.b8c5_effects", 102), ("table.b8c5_moves", 32)):
        assert tables[tid]["length"] == length
        doc = json.loads((VERTICAL / tables[tid]["path"]).read_text(encoding="utf-8"))
        assert doc["length"] == length == len(doc["values"])
    h0 = json.loads((VERTICAL / "assets/tables/t02_handler0_oscillating.json").read_text())["values"]
    assert h0[25 * 4:25 * 4 + 4] == [0x90, 0x01, 0x34, 0x92]
    assert h0[29 * 4:29 * 4 + 4] == [0x72, 0x06, 0x08, 0x28]
    h2 = json.loads((VERTICAL / "assets/tables/t02_handler2_toggle.json").read_text())["values"]
    assert h2[8 * 3:8 * 3 + 3] == [0x79, 0x01, 0x74]
    h3 = json.loads((VERTICAL / "assets/tables/t02_handler3_toggle.json").read_text())["values"]
    assert h3[8 * 3:8 * 3 + 3] == [0x43, 0x03, 0x96]
    songs = json.loads((VERTICAL / "assets/tables/song_request_by_room.json").read_text())["values"]
    assert songs[0] == 11 and songs[14] == 8
    meta = json.loads((VERTICAL / "assets/metadata/room0e_t02_handlers.json").read_text(encoding="utf-8"))
    assert len(meta["handlers"]) == 9 and [h["entry_index"] for h in meta["handlers"]] == list(range(54, 63))
    t13 = json.loads((VERTICAL / "assets/metadata/room0e_t13_objects.json").read_text(encoding="utf-8"))["objects"]
    assert [(o["record_index"], o["object_index"], o["world_x"], o["screen_y"]) for o in t13] == [
        (7, 4, 1320, 104), (11, 5, 300, 136), (26, 6, 2372, 104), (52, 7, 2380, 240), (60, 8, 500, 168)]
    r0 = json.loads((VERTICAL / "assets/metadata/room0_load.json").read_text(encoding="utf-8"))
    assert r0["load"]["width_blocks"] == 15 and r0["load"]["script_table_end_index"] == 2


def test_reextraction_into_clean_directory_is_byte_identical(tmp_path):
    out = tmp_path / "slice"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for tool in ("extract_assets.py", "extract_phase9_assets.py", "extract_phase10_assets.py"):
        p = subprocess.run([sys.executable, str(REPO_ROOT / "tools/game_ir" / tool), "--out-root", str(out)],
                           cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
    assert (out / "resource_manifest.json").read_bytes() == (VERTICAL / "resource_manifest.json").read_bytes()
    m1 = json.loads((VERTICAL / "resource_manifest.json").read_text(encoding="utf-8"))
    for rel in m1["files"]:
        a = VERTICAL / "assets" / rel
        b = out / "assets" / rel
        assert b.is_file() and _sha(a) == _sha(b), rel
    # extraction never reads capture bytes: tools only reference the ROM + Phase 7 inventory
    for tool in ("extract_phase10_assets.py",):
        text = (REPO_ROOT / "tools/game_ir" / tool).read_text(encoding="utf-8")
        assert "verification" not in text and "capture.lua" not in text
