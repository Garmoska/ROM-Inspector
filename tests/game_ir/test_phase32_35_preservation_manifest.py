"""Phase 32-35 historical preservation and package manifest integrity tests."""
from __future__ import annotations
import hashlib, json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_historical_preservation_report_passes():
    pres = load(PKG / "evidence/preservation_check.json")
    assert pres["pass"] is True
    for a in pres["anchors"].values():
        assert a["unchanged"] is True
        assert a["actual_sha256"] == a["expected_sha256"]
    for s in pres["historical_skeleton_schemas"].values():
        assert s["source_package_identical"] is True
    for name, p in pres["packages"].items():
        assert p["intact"] is True, (name, p.get("changed_or_missing")[:2], p.get("extra_files_not_in_manifest")[:2])
        assert p["changed_or_missing_count"] == 0 and p["extra_files_count"] == 0


def test_historical_schemas_byte_unchanged_and_v018_added():
    for ver, phase in (("0.14", "phase-16-19"), ("0.15", "phase-20-23"), ("0.16", "phase-24-27"), ("0.17", "phase-28-31")):
        src = REPO / f"src/game_ir/schema/game-ir-{ver}.schema.json"
        pkg = REPO / f"output/semantic-model-v2/{phase}/schema/game-ir-{ver}.schema.json"
        assert src.read_bytes() == pkg.read_bytes()
    assert (REPO / "src/game_ir/schema/game-ir-0.18.schema.json").read_bytes() == (PKG / "schema/game-ir-0.18.schema.json").read_bytes()


def test_manifest_and_independent_verification():
    m = load(PKG / "artifact_manifest.json")
    v = load(PKG / "evidence/manifest_verification.json")
    assert v["verification_pass"] is True
    assert v["mismatched_count"] == 0 and v["unlisted_count"] == 0
    assert v["implementation_mismatched"] == []
    assert v["manifest_sha256"] == hashlib.sha256((PKG / "artifact_manifest.json").read_bytes()).hexdigest()
    assert m["file_count"] == len(m["files"]) == v["entries_verified"]
    assert m["manifest_self_listed"] is False and m["verification_report_excluded"] is True
    # Every listed file exists and matches on disk.
    for e in m["files"]:
        p = REPO / e["path"]
        assert p.is_file(), e["path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == e["sha256"], e["path"]
        assert p.stat().st_size == e["bytes"], e["path"]
    # Required deliverables present.
    for rel in ("PHASE_32_35_HOLISTIC_REPORT.md", "game_ir.json", "discrepancy_register.json",
                "discrepancy_register.md", "artifact_manifest.json", "schema/game-ir-0.18.schema.json",
                "quality_gates/QUALITY_GATE_REPORT.md", "audit/independent_holistic_audit.md",
                "docs/ARCHITECTURE_V018.md"):
        assert (PKG / rel).is_file(), rel


def test_all_quality_gate_files_present_and_consistent():
    qg = load(PKG / "quality_gates/quality_gates.json")
    ids = [g["id"] for g in qg["gates"]]
    assert ids == [f"QG-32-{i:02d}" for i in range(1, 24)]
    for g in qg["gates"]:
        f = PKG / "quality_gates" / f"{g['id']}.json"
        assert f.is_file()
        d = load(f)
        assert d["status"] == g["status"]
        assert d["status"] in ("PASS", "PARTIAL", "FAIL", "BLOCKED")
        assert d["evidence_exists"] is True, g["id"]
