"""Phase 14 preservation tests: only approved shared-file changes, no Git, manifest & baseline intact."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"
ROM_PATH = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
V012_IR = REPO_ROOT / "output/semantic-model-v2/phase-12/vertical_slice/game_ir.json"
V012_SHA = "2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7"
APPROVED = {
    "docs/game-ir/game-ir.schema.json",
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/schema/game-ir.schema.json",
}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_starting_state_manifest_only_approved_shared_changes():
    manifest = json.loads((P14 / "evidence/phase14_starting_state.sha256.json").read_text(encoding="utf-8"))
    changed, missing = [], []
    for rel, rec in manifest["files"].items():
        p = REPO_ROOT / rel
        if not p.is_file():
            missing.append(rel)
        elif sha(p) != rec["sha256"]:
            changed.append(rel)
    assert missing == []
    assert set(changed) <= APPROVED, sorted(set(changed) - APPROVED)
    assert set(changed) == APPROVED
    assert "src/game_ir/systems/resources.py" not in changed


def test_rom_phase12_ir_and_no_git():
    assert sha(ROM_PATH) == ROM_SHA
    assert sha(V012_IR) == V012_SHA
    assert not (REPO_ROOT / ".git").exists()


def test_phase14_deliverables_present_and_manifest_matches():
    for rel in ("artifact_manifest.json", "verification/differential_results.json",
                "verification/determinism_report.json", "verification/compatibility_report.json",
                "verification/preservation_report.json", "quality-gates/quality_gates.json",
                "design/SCHEMA_CHANGELOG.md", "PHASE14_FINAL_HOLISTIC_REPORT.md",
                "game_package/metadata/package_manifest.json"):
        assert (P14 / rel).is_file(), rel
    qg = json.loads((P14 / "quality-gates/quality_gates.json").read_text(encoding="utf-8"))
    assert len(qg["gates"]) >= 24
    for gid, g in qg["gates"].items():
        assert g["status"] in ("PASS", "PARTIAL", "FAIL", "NOT_APPLICABLE"), (gid, g["status"])
        assert g["explanation"] and g["evidence"]
    assert qg["gates"]["QG-19"]["status"] == "PASS"
    assert qg["gates"]["QG-20"]["status"] == "PASS"
    assert qg["gates"]["QG-21"]["status"] == "PASS"
    assert qg["gates"]["QG-22"]["status"] == "PARTIAL"
    man = json.loads((P14 / "artifact_manifest.json").read_text(encoding="utf-8"))
    assert man["file_count"] == len(man["files"]) > 100
    for entry in man["files"]:
        p = REPO_ROOT / entry["path"]
        assert p.is_file(), entry["path"]
        assert sha(p) == entry["sha256"] and p.stat().st_size == entry["bytes"]


def test_no_new_files_outside_phase14_tools_tests():
    manifest = json.loads((P14 / "evidence/phase14_starting_state.sha256.json").read_text(encoding="utf-8"))
    known = set(manifest["files"])
    added = []
    for root, dirs, names in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in {".git", ".pytest_cache", "__pycache__"}]
        for n in names:
            rel = (Path(root) / n).relative_to(REPO_ROOT).as_posix()
            if rel not in known:
                added.append(rel)
    outside = [x for x in added if not x.startswith(("output/semantic-model-v2/phase-14/", "tools/game_ir/", "tests/game_ir/"))]
    assert outside == []
