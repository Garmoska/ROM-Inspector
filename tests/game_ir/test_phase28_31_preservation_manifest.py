"""Phase 28-31 historical preservation, determinism and package manifest tests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
EV = PKG / "evidence"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_preservation_check_pass_and_anchors():
    rep = json.loads((EV / "preservation_check.json").read_text(encoding="utf-8"))
    assert rep["pass"] is True
    for name in ("rom", "game_ir_v0.13.0", "game_ir_v0.14.0", "game_ir_v0.15.0", "game_ir_v0.16.0"):
        assert rep["anchors"][name]["unchanged"] is True, name
    for pkg in ("phase15", "phase16_19", "phase20_23", "phase24_27"):
        assert rep["packages"][pkg]["intact"] is True, pkg
        assert rep["packages"][pkg]["changed_or_missing_count"] == 0
        assert rep["packages"][pkg]["extra_files_count"] == 0
    for k, v in rep["historical_skeleton_schemas"].items():
        assert v["source_package_identical"] is True, k


def test_determinism_report_all_checks_true():
    rep = json.loads((EV / "determinism_report.json").read_text(encoding="utf-8"))
    assert rep["all_checks_true"] is True
    assert all(rep["checks"].values())
    assert rep["ir_rebuild_byte_identical"] is True
    assert rep["ir_sha256"] == sha(PKG / "game_ir.json")
    assert rep["identical_runs"]["state_hashes_identical"] is True
    assert rep["identical_runs"]["presentation_hashes_identical"] is True
    assert rep["identical_runs"]["frame_hashes_identical"] is True
    assert rep["restart_restores_tick0"] is True
    assert rep["scheduler_chunking_identical"] is True


def test_manifest_and_independent_verification():
    manifest = json.loads((PKG / "artifact_manifest.json").read_text(encoding="utf-8"))
    verify = json.loads((EV / "manifest_verification.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "rom-inspector-phase28-31-artifact-manifest/1"
    assert verify["verification_pass"] is True
    assert verify["mismatched_count"] == 0 and verify["unlisted_count"] == 0
    assert verify["manifest_sha256"] == sha(PKG / "artifact_manifest.json")
    listed = {e["path"]: e for e in manifest["files"]}
    assert verify["entries_verified"] == len(listed)
    # independently re-hash every manifest entry here
    for rel, e in listed.items():
        p = REPO_ROOT / rel
        assert p.is_file(), rel
        assert sha(p) == e["sha256"], rel
        assert p.stat().st_size == e["bytes"], rel


def test_package_deliverables_present():
    for rel in ("PHASE_28_31_HOLISTIC_REPORT.md", "README.md", "game_ir.json",
                "schema/game-ir-0.17.schema.json", "discrepancy_register.json",
                "discrepancy_register.md", "quality_gates/quality_gates.json",
                "audit/room_audit.json", "audit/room_complexity.json",
                "audit/shared_mechanisms.json", "audit/dependency_graph.json",
                "audit/room_grouping.json", "audit/extracted_coverage.json"):
        assert (PKG / rel).is_file(), rel
    for qg in range(1, 23):
        assert (PKG / f"quality_gates/QG-28-{qg:02d}.json").is_file(), qg
