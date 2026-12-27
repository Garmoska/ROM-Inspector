from __future__ import annotations
from phase9_fixtures import *  # noqa: F401,F403
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFY9 = REPO_ROOT / "tools/game_ir/verify_phase9.py"
VERIFY_DIR = REPO_ROOT / "output/semantic-model-v2/phase-9/verification"


def test_reference_manifest_and_artifacts(reference_dir):
    m = json.loads((reference_dir / "reference_manifest.json").read_text())
    assert m["schema"] == "rom-inspector-phase9-reference-capture-manifest/1"
    assert m["classification"] == "natural_input_no_state_injection"
    assert m["max_frames"] == 1749 and m["scenario_reference_frame_0"] == 899
    assert any(w["start"] == 620 and w["buttons"] == ["start"] for w in m["input_windows"])
    assert any(w["start"] == 1207 and w["buttons"] == ["b"] for w in m["input_windows"])
    assert any(w["start"] == 1549 and w["buttons"] == ["b"] for w in m["input_windows"])
    assert len(m["artifacts"]) == 147
    for name, rec in m["artifacts"].items():
        p = reference_dir / name
        assert p.is_file(), name
        assert hashlib.sha256(p.read_bytes()).hexdigest() == rec["sha256"], name
    rows = [json.loads(l) for l in (reference_dir / "states.ndjson").read_text().splitlines() if l.strip()]
    assert len(rows) == 1749 and rows[0]["f"] == 1 and rows[-1]["f"] == 1749
    assert rows[899 - 1]["0093"] == 0 and rows[899 - 1]["009C"] | (rows[899 - 1]["009D"] << 8) == 160


def test_reference_capture_repeatability(reference_dir):
    rep = REPEAT_DIR
    for name in ("states.ndjson", "events.ndjson"):
        assert (reference_dir / name).is_file() and (rep / name).is_file()
        assert (reference_dir / name).read_bytes() == (rep / name).read_bytes(), name
    c = json.loads((VERIFY_DIR / "comparison_results.json").read_text())
    rr = c["reference_repeatability"]
    assert rr["identical_states"] is True and rr["identical_events"] is True
    assert rr["states_rows"] == 1749


def test_existing_differential_results_pass():
    c = json.loads((VERIFY_DIR / "comparison_results.json").read_text())
    assert c["all_mandatory_checks_match"] is True
    sc = c["state_comparison"]
    assert sc["ticks_compared"] == 851 and sc["fields_per_tick"] == 70
    assert sc["total_checks"] == 59570
    assert sc["mismatch_count"] == 3 and sc["mandatory_mismatch_count"] == 0
    assert sc["mismatch_fields"] == {"scroll.map_col": 3}
    assert c["events_mandatory_match"] is True
    assert c["events_comparison"]["sound_events"]["match"] is True
    assert c["events_comparison"]["score_events"]["ticks_match"] is True
    assert c["events_comparison"]["score_events"]["values_match"] is True
    assert c["events_comparison"]["key_pickup"]["match"] is True
    assert c["events_comparison"]["item_use"]["match"] is True
    assert c["events_comparison"]["scene_transition"]["match"] is True
    assert c["events_comparison"]["runtime_unresolved_events"] == []
    assert c["oam_comparison"]["all_mandatory_sources_match"] is True
    assert c["oam_comparison"]["present_blocks_checked"] == 36
    assert c["oam_comparison"]["absent_checks"] == 21
    g = c["graphics_comparison"]
    assert g["mandatory_match_with_classified_differences"] is True
    gs = g["summary"]
    assert gs["chr_comparisons"] == 6 and gs["chr_mismatches"] == 0
    assert gs["background_tiles_compared"] == 4608 and gs["background_tile_mismatches"] == 18
    assert gs["background_palette_entries_compared"] == 4608 and gs["background_attribute_palette_mismatches"] == 12
    assert gs["hud_rows1_3_tiles_compared"] == 576 and gs["hud_rows1_3_mismatches"] == 1
    assert gs["hud_attr_checks"] == 48 and gs["hud_attr_mismatches"] == 0
    assert gs["background_palette_checks"] == 96 and gs["background_palette_mismatches"] == 0
    assert gs["sprite_palette_used_checks"] == 48 and gs["sprite_palette_used_mismatches"] == 0
    for d in c["classified_differences"]:
        assert d["classification"] in {"TIMING_DIFFERENCE", "PRESENTATION_DIFFERENCE", "OUT_OF_SCOPE_ROOM_0E_HANDLER", "ACCEPTED_LIMITATION"}
    assert c["final_state_match"] is True and c["final_state"]["runtime"] == {**c["final_state"]["reference"], "key_active": 0}
    assert c["runtime_determinism"]["all_deterministic"] is True
    assert (VERIFY_DIR / "DIFFERENTIAL_VERIFICATION_REPORT.md").is_file()


def test_verifier_reproduces_comparison_in_isolated_dir(tmp_path):
    env = os.environ.copy(); env["PYTHONPATH"] = str(REPO_ROOT / "src"); env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(VERIFY9), "--out-dir", str(tmp_path / "verify"), "--render-dir", str(tmp_path / "renders")]
    p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    c = json.loads((tmp_path / "verify/comparison_results.json").read_text())
    assert c["all_mandatory_checks_match"] is True
    assert c["state_comparison"]["mandatory_mismatch_count"] == 0
    assert (tmp_path / "verify/DIFFERENTIAL_VERIFICATION_REPORT.md").is_file()
    assert (tmp_path / "renders/runtime_frame_0000.png").is_file()
    assert (tmp_path / "renders/runtime_frame_0850.png").is_file()


def test_verifier_detects_tampered_runtime_behavior(tmp_path):
    slice_dir = tmp_path / "slice"
    shutil.copytree(VERTICAL, slice_dir, ignore=shutil.ignore_patterns("renders"))
    ir = json.loads((slice_dir / "game_ir.json").read_text())
    ir["scenes"][0]["item_use_rules"][0]["score_add"] = 3
    (slice_dir / "game_ir.json").write_text(json.dumps(ir), encoding="utf-8")
    env = os.environ.copy(); env["PYTHONPATH"] = str(REPO_ROOT / "src"); env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(VERIFY9), "--game-ir", str(slice_dir / "game_ir.json"),
           "--scenario", str(slice_dir / "scenario.json"), "--out-dir", str(tmp_path / "verify"),
           "--render-dir", str(tmp_path / "renders")]
    p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert p.returncode == 1, p.stdout + p.stderr
    c = json.loads((tmp_path / "verify/comparison_results.json").read_text())
    assert c["all_mandatory_checks_match"] is False
    assert c["state_comparison"]["mandatory_mismatch_count"] > 0
    assert c["final_state_match"] is False
