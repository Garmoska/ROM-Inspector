from __future__ import annotations
from game_ir_fixtures import *  # noqa: F401,F403 (fixtures + sys.path setup)
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import pytest

from game_ir.errors import GameIrResourceError, GameIrValidationError
from game_ir.loader import load_game_ir, validate_game_ir, validate_semantic_references
from game_ir.systems.resources import ResourceManager

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
VERTICAL = PHASE8 / "vertical_slice"
IR_PATH = VERTICAL / "game_ir.json"


def test_schema_and_references_validate_shipped_ir(ir_doc):
    assert validate_game_ir(ir_doc.data) == []
    assert validate_semantic_references(ir_doc.data) == []
    assert ir_doc.data["kind"] == "game-ir"
    assert ir_doc.data["ir_version"] == "0.8.0"
    # no host-language code markers in the IR
    text = json.dumps(ir_doc.data)
    for forbidden in ["def ", "lambda", "function(", "eval(", "exec("]:
        assert forbidden not in text


def test_schema_rejects_malformed_documents(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    del bad["project"]
    assert validate_game_ir(bad)
    bad2 = copy.deepcopy(ir_doc.data)
    bad2["unexpected_top_level"] = 1
    assert validate_game_ir(bad2)
    bad3 = copy.deepcopy(ir_doc.data)
    bad3["behaviors"]["tick"][0] = {"op": "exec_python", "code": "print(1)"}
    assert validate_game_ir(bad3)
    bad4 = copy.deepcopy(ir_doc.data)
    bad4["scenes"][0]["camera"]["follow_center_x"] = 999
    assert validate_game_ir(bad4)


def test_loader_rejects_unsupported_version(ir_doc, tmp_path):
    bad = copy.deepcopy(ir_doc.data)
    bad["ir_version"] = "0.7.0"
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(GameIrValidationError):
        load_game_ir(p)


def test_semantic_reference_rejection(ir_doc):
    bad = copy.deepcopy(ir_doc.data)
    # undefined variable in a behavior instruction
    proc = bad["behaviors"]["procedures"]["fine_scroll_correction"]
    proc["steps"][0]["then"][0]["target"] = "ghost.variable"
    errs = validate_semantic_references(bad)
    assert any("undefined variable ghost.variable" in e for e in errs)
    # undefined process
    bad2 = copy.deepcopy(ir_doc.data)
    bad2["behaviors"]["tick"].append({"op": "call", "process": "no_such_process"})
    assert any("undefined process" in e for e in validate_semantic_references(bad2))
    # undefined resource
    bad3 = copy.deepcopy(ir_doc.data)
    bad3["behaviors"]["procedures"]["scroll_follow"]["steps"][0]["collision_map"] = "no.such.map"
    bad3["behaviors"]["procedures"]["player_update"]["steps"]  # touch
    # inject a bad table reference instead
    bad3 = copy.deepcopy(ir_doc.data)
    hm = bad3["behaviors"]["procedures"]["horizontal_move"]["steps"]
    idx = next(i for i, x in enumerate(hm) if x.get("op") == "table_lookup")
    hm[idx]["table"] = "table.missing"
    assert any("undefined table resource table.missing" in e for e in validate_semantic_references(bad3))


def test_missing_asset_and_corrupt_hash_rejected(ir_doc, tmp_path):
    # copy standalone vertical slice into temp and damage it
    dst = tmp_path / "slice"
    shutil.copytree(VERTICAL, dst, ignore=shutil.ignore_patterns("renders"))
    doc = copy.deepcopy(ir_doc.data)
    # missing asset
    (dst / "assets/tilemaps/room0_tiles.bin").unlink()
    with pytest.raises(GameIrResourceError):
        ResourceManager(doc, dst)
    # restore and corrupt a hashed file
    shutil.copyfile(VERTICAL / "assets/tilemaps/room0_tiles.bin", dst / "assets/tilemaps/room0_tiles.bin")
    (dst / "assets/graphics/chr_room0.bin").write_bytes(b"\x00" * 8192)
    with pytest.raises(GameIrResourceError):
        ResourceManager(doc, dst)


def test_build_is_deterministic_and_matches_shipped(tmp_path):
    out = tmp_path / "build1"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(REPO_ROOT / "tools/game_ir/build_vertical_slice.py"), "--out-dir", str(out)]
    p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert (out / "game_ir.json").read_bytes() == IR_PATH.read_bytes()
    assert (out / "scenario.json").read_bytes() == (VERTICAL / "scenario.json").read_bytes()
    assert (out / "resource_manifest.json").read_bytes() == (VERTICAL / "resource_manifest.json").read_bytes()
    # rebuild in place
    p2 = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p2.returncode == 0
    assert (out / "game_ir.json").read_bytes() == IR_PATH.read_bytes()
