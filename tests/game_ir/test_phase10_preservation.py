from __future__ import annotations
from phase10_fixtures import *  # noqa: F401,F403
import hashlib
import json
from pathlib import Path

REPO_ROOT_ = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
INTENTIONAL_SHARED_MODIFICATIONS = {
    "docs/game-ir/game-ir.schema.json",
    "docs/game-ir/GAME_IR_DESIGN.md",
    "docs/game-ir/SEMANTICS.md",
    "docs/game-ir/RESOURCE_FORMATS.md",
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/schema/game-ir.schema.json",
    "src/game_ir/systems/render.py",
}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_rom_unchanged():
    assert _sha(REPO_ROOT_ / ROM_REL) == ROM_SHA


def test_phase10_preservation_baseline():
    base = json.loads((PHASE10 / "preservation_baseline.sha256.json").read_text())
    assert base["file_count"] == len(base["files"]) == 2017
    assert base["protected_phase5_9_artifact_count"] == 1008
    missing, modified, unexpected = [], [], []
    for rel, rec in base["files"].items():
        p = REPO_ROOT_ / rel
        if not p.is_file():
            missing.append(rel)
        elif _sha(p) != rec["sha256"]:
            modified.append(rel)
            if rel not in INTENTIONAL_SHARED_MODIFICATIONS:
                unexpected.append(rel)
    assert not missing, missing[:10]
    assert not unexpected, unexpected[:10]
    assert set(modified) == INTENTIONAL_SHARED_MODIFICATIONS, set(modified)
    protected = [k for k in base["files"] if k.startswith("output/semantic-model-v2/phase-")]
    assert len(protected) == 1008
    for k in protected:
        assert _sha(REPO_ROOT_ / k) == base["files"][k]["sha256"], k


def test_phase8_and_phase9_artifacts_unchanged():
    base = json.loads((PHASE10 / "preservation_baseline.sha256.json").read_text())
    for rel in ("output/semantic-model-v2/phase-8/vertical_slice/game_ir.json",
                "output/semantic-model-v2/phase-8/PHASE8_HOLISTIC_REPORT.md",
                "output/semantic-model-v2/phase-9/vertical_slice/game_ir.json",
                "output/semantic-model-v2/phase-9/vertical_slice/resource_manifest.json",
                "docs/phase-9/PHASE9_HOLISTIC_REPORT.md"):
        assert _sha(REPO_ROOT_ / rel) == base["files"][rel]["sha256"], rel


def test_runtime_has_no_rom_or_emulator_dependency():
    root = REPO_ROOT_ / "src/game_ir"
    py_files = list(root.rglob("*.py")) + [
        REPO_ROOT_ / "runtime/run_vertical_slice.py",
        REPO_ROOT_ / "runtime/run_phase9.py",
        REPO_ROOT_ / "runtime/run_phase10.py",
    ]
    for p in py_files:
        text = p.read_text(encoding="utf-8")
        for forbidden in ["rom_inspector", "Mesen", "mesen", "fceux", "FCEUX", ".nes", "Fantastic Adventures"]:
            assert forbidden not in text, f"{forbidden!r} in {p}"
    combined = "\n".join(p.read_text(encoding="utf-8") for p in py_files)
    for forbidden in ["subprocess", "input/Fantastic", "emu.", "ghidra", "phase-10/verification"]:
        assert forbidden not in combined, forbidden


def test_phase10_outputs_exist_and_isolated_additively():
    for rel in ("vertical_slice/game_ir.json", "vertical_slice/scenario.json", "vertical_slice/resource_manifest.json",
                "verification/comparison_results.json", "verification/DIFFERENTIAL_VERIFICATION_REPORT.md",
                "verification/reference/states.ndjson", "verification/reference-repeat/states.ndjson",
                "evidence/evidence_index.json", "evidence/t02_coverage_matrix.json", "evidence/t13_coverage_matrix.json",
                "scenario/scenario_candidates.json", "preservation_baseline.sha256.json"):
        assert (PHASE10 / rel).is_file(), rel
    assert (REPO_ROOT_ / "docs/phase-10").is_dir()
    docs_schema = (REPO_ROOT_ / "docs/game-ir/game-ir.schema.json").read_bytes()
    src_schema = (REPO_ROOT_ / "src/game_ir/schema/game-ir.schema.json").read_bytes()
    assert docs_schema == src_schema
