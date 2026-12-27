from __future__ import annotations
from game_ir_fixtures import *  # noqa: F401,F403 (fixtures + sys.path setup)
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
VERTICAL = PHASE8 / "vertical_slice"
VERIFY = PHASE8 / "verification"


def test_reference_manifest_and_artifacts(reference_dir):
    m = json.loads((reference_dir / "reference_manifest.json").read_text())
    assert m["classification"] == "natural_input_no_state_injection"
    assert m["input_windows"][0]["start"] == 620 and m["input_windows"][0]["buttons"] == ["start"]
    assert any(w["start"] == 900 and w["end"] == 952 and w["buttons"] == ["left"] for w in m["input_windows"])
    assert any(w["start"] == 948 and w["end"] == 952 and w["buttons"] == ["a"] for w in m["input_windows"])
    assert m["max_frames"] == 1150 and m["scenario_reference_frame_0"] == 899
    import hashlib
    for name, rec in m["artifacts"].items():
        p = reference_dir / name
        assert p.is_file(), name
        assert hashlib.sha256(p.read_bytes()).hexdigest() == rec["sha256"], name
    lines = (reference_dir / "states.ndjson").read_text().splitlines()
    assert len(lines) == 1150
    last = json.loads(lines[-1])
    assert last["f"] == 1150


def test_existing_differential_results_pass():
    c = json.loads((VERIFY / "comparison_results.json").read_text())
    assert c["all_mandatory_checks_match"] is True
    assert c["state_comparison"]["mismatch_count"] == 0
    assert c["state_comparison"]["total_checks"] > 10000
    assert c["event_comparison"]["all_events_match"] is True
    assert c["oam_comparison"]["all_sources_match"] is True
    assert c["graphics_comparison"]["background"]["match"] is True
    assert c["graphics_comparison"]["hud"]["match"] is True
    assert c["graphics_comparison"]["chr_ram"]["match_0899"] is True
    assert c["graphics_comparison"]["palette"]["used_palette_entries_match"] is True
    allowed = {"RECONSTRUCTION_ERROR", "RUNTIME_ERROR", "TIMING_DIFFERENCE", "PRESENTATION_DIFFERENCE", "UNKNOWN_ORIGINAL_BEHAVIOR", "ACCEPTED_LIMITATION"}
    for d in c["mismatch_classification"]:
        assert d["classification"] in allowed
        assert d["classification"] != "RECONSTRUCTION_ERROR"


def test_verifier_reproduces_comparison_in_isolated_dir(tmp_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(REPO_ROOT / "tools/game_ir/verify_slice.py"),
           "--out-dir", str(tmp_path / "verify"), "--render-dir", str(tmp_path / "renders")]
    p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    c = json.loads((tmp_path / "verify/comparison_results.json").read_text())
    assert c["all_mandatory_checks_match"] is True
    assert c["state_comparison"]["mismatch_count"] == 0
    assert (tmp_path / "verify/DIFFERENTIAL_VERIFICATION_REPORT.md").is_file()
    assert (tmp_path / "verify/input_sequence.json").is_file()
    assert (tmp_path / "verify/checkpoints.json").is_file()
    assert (tmp_path / "verify/original_reference_manifest.json").is_file()
    assert (tmp_path / "renders/runtime_frame_0000.png").is_file()


def test_verifier_detects_tampered_runtime_behavior(tmp_path):
    # copy standalone vertical slice, alter jump velocity constant in IR, expect a state mismatch
    slice_dir = tmp_path / "slice"
    shutil.copytree(VERTICAL, slice_dir, ignore=shutil.ignore_patterns("renders"))
    ir = json.loads((slice_dir / "game_ir.json").read_text())
    proc = ir["behaviors"]["procedures"]["player_update"]
    found = False
    def walk(steps):
        nonlocal found
        for ins in steps:
            if ins.get("op") == "if":
                walk(ins.get("then", [])); walk(ins.get("else", []))
            elif ins.get("op") == "while":
                walk(ins.get("body", []))
            elif ins.get("op") == "set" and ins.get("target") == "player.vel_y" and ins.get("value") == {"lit": 240}:
                ins["value"] = {"lit": 238}; found = True
    walk(proc["steps"])
    assert found
    (slice_dir / "game_ir.json").write_text(json.dumps(ir), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(REPO_ROOT / "tools/game_ir/verify_slice.py"),
           "--game-ir", str(slice_dir / "game_ir.json"), "--scenario", str(slice_dir / "scenario.json"),
           "--out-dir", str(tmp_path / "verify"), "--render-dir", str(tmp_path / "renders")]
    p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 1, p.stdout + p.stderr
    c = json.loads((tmp_path / "verify/comparison_results.json").read_text())
    assert c["state_comparison"]["mismatch_count"] > 0
    assert c["all_mandatory_checks_match"] is False
