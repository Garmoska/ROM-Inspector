from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import hashlib, json
from pathlib import Path

PHASE12_SHARED_ADDITIONS = {"src/game_ir/systems/render.py"}  # Phase 12 shared evolution: new generic v0.12 sprite-source kinds

EXPECTED_SHARED_MODIFICATIONS = {
    "docs/game-ir/GAME_IR_DESIGN.md",
    "docs/game-ir/RESOURCE_FORMATS.md",
    "docs/game-ir/SEMANTICS.md",
    "docs/game-ir/game-ir.schema.json",
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/schema/game-ir.schema.json",
}


def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_stage0_preservation_baseline_unchanged():
    baseline = load_json(PHASE11 / "preservation_baseline.sha256.json")
    assert baseline["schema"] == "rom-inspector-phase11-preservation-baseline/1"
    assert baseline["file_count"] == 3440 and baseline["protected_phase5_10_artifact_count"] == 2417
    changed = []; missing = []
    for rel, info in baseline["files"].items():
        p = REPO_ROOT / rel
        if not p.is_file():
            missing.append(rel)
        elif _sha(p) != info["sha256"]:
            changed.append(rel)
    assert missing == []
    assert set(changed) == EXPECTED_SHARED_MODIFICATIONS | PHASE12_SHARED_ADDITIONS


def test_protected_phase5_10_artifacts_unchanged():
    baseline = load_json(PHASE11 / "preservation_baseline.sha256.json")
    prefixes = tuple(f"output/semantic-model-v2/phase-{n}" for n in (5, 6, 7, 8, 9, 10))
    protected = {k: v for k, v in baseline["files"].items() if k.startswith(prefixes)}
    assert len(protected) == 2417
    for rel, info in protected.items():
        assert _sha(REPO_ROOT / rel) == info["sha256"], rel
    for rel in ("docs/phase-9/PHASE9_HOLISTIC_REPORT.md", "docs/phase-10/PHASE10_HOLISTIC_REPORT.md"):
        if rel in baseline["files"]:
            assert _sha(REPO_ROOT / rel) == baseline["files"][rel]["sha256"], rel


def test_historical_ir_hashes_unchanged():
    baseline = load_json(PHASE11 / "preservation_baseline.sha256.json")
    for rel in ("output/semantic-model-v2/phase-8/vertical_slice/game_ir.json",
                "output/semantic-model-v2/phase-9/vertical_slice/game_ir.json",
                "output/semantic-model-v2/phase-10/vertical_slice/game_ir.json",
                "docs/phase-10/PHASE10_HOLISTIC_REPORT.md"):
        assert _sha(REPO_ROOT / rel) == baseline["files"][rel]["sha256"], rel


def test_preservation_report_matches_baseline():
    report = load_json(VERIFY_DIR / "preservation_report.json")
    assert report["result"] == "PASS"
    assert set(report["modified_shared_infrastructure"]) == EXPECTED_SHARED_MODIFICATIONS
    assert report["protected_phase5_10_unchanged"] is True
