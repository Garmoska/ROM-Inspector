from __future__ import annotations
from phase12_fixtures import *  # noqa: F401,F403
import hashlib, json
from pathlib import Path

EXPECTED_SHARED_MODIFICATIONS = {
    "docs/game-ir/GAME_IR_DESIGN.md",
    "docs/game-ir/RESOURCE_FORMATS.md",
    "docs/game-ir/SEMANTICS.md",
    "docs/game-ir/game-ir.schema.json",
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/systems/render.py",
    "src/game_ir/schema/game-ir.schema.json",
    "tests/game_ir/test_phase11_schema.py",
    "tests/game_ir/test_phase11_preservation.py",
}


def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_stage0_preservation_baseline_unchanged():
    baseline = load_json(P12 / "preservation_baseline.sha256.json")
    assert baseline["schema"] == "rom-inspector-phase12-preservation-baseline/1"
    assert baseline["file_count"] == 4712 and baseline["protected_phase5_11_artifact_count"] == 3686
    changed = []; missing = []
    for rel, info in baseline["files"].items():
        p = REPO_ROOT / rel
        if not p.is_file(): missing.append(rel)
        elif _sha(p) != info["sha256"]: changed.append(rel)
    assert missing == []
    assert set(changed) == EXPECTED_SHARED_MODIFICATIONS


def test_protected_phase5_11_artifacts_unchanged():
    baseline = load_json(P12 / "preservation_baseline.sha256.json")
    prefixes = tuple([f"output/semantic-model-v2/phase-{n}" for n in (5, 6, 7, 8, 9, 10, 11)] +
                     ["docs/phase-1.5", "docs/phase-3a", "docs/phase-4", "docs/phase-5", "docs/phase-9", "docs/phase-10", "docs/phase-11"])
    protected = {k: v for k, v in baseline["files"].items() if k.startswith(prefixes)}
    assert len(protected) == 3686
    for rel, info in protected.items():
        assert _sha(REPO_ROOT / rel) == info["sha256"], rel


def test_historical_ir_and_reports_hashes_unchanged():
    for rel, h in (
        ("output/semantic-model-v2/phase-8/vertical_slice/game_ir.json", None),
        ("output/semantic-model-v2/phase-9/vertical_slice/game_ir.json", None),
        ("output/semantic-model-v2/phase-10/vertical_slice/game_ir.json", None),
        ("output/semantic-model-v2/phase-11/vertical_slice/game_ir.json", "9eaa2d15372ffad9f97cc544bc739ee64f8ead5bb9f1df66ee9affd081a4d363"),
        ("docs/phase-11/PHASE11_HOLISTIC_REPORT.md", None),
    ):
        baseline = load_json(P12 / "preservation_baseline.sha256.json")
        assert rel in baseline["files"]
        assert _sha(REPO_ROOT / rel) == baseline["files"][rel]["sha256"], rel
        if h: assert _sha(REPO_ROOT / rel) == h


def test_preservation_report_and_shared_modifications_recorded():
    rep = load_json(VERIFY_DIR / "preservation_report.json")
    assert rep["result"] == "PASS"
    assert rep["final"]["protected_unchanged"] is True and rep["final"]["protected_changed"] == [] and rep["final"]["protected_missing"] == []
    mods = {m["path"] for m in rep["shared_modifications"]}
    assert EXPECTED_SHARED_MODIFICATIONS <= mods
    for m in rep["shared_modifications"]:
        assert m["previous_sha256"] and m["new_sha256"] and m["reason"] and m["impact"] and m["regression_evidence"]
