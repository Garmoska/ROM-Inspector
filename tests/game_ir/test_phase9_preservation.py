from __future__ import annotations
from phase9_fixtures import *  # noqa: F401,F403
import hashlib, json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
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
    "tests/game_ir/test_game_ir_schema.py",
}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_rom_unchanged():
    assert _sha(REPO_ROOT / ROM_REL) == ROM_SHA


def test_phase9_preservation_baseline():
    base = json.loads((PHASE9 / "preservation_baseline.sha256.json").read_text())
    assert base["file_count"] == len(base["files"]) == 1410
    assert base["protected_phase5_8_artifact_count"] == 414
    missing, modified, unexpected = [], [], []
    for rel, rec in base["files"].items():
        p = REPO_ROOT / rel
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
    assert len(protected) == 414
    for k in protected:
        assert _sha(REPO_ROOT / k) == base["files"][k]["sha256"], k


def test_phase8_ir_and_report_unchanged():
    base = json.loads((PHASE9 / "preservation_baseline.sha256.json").read_text())
    ir_rel = "output/semantic-model-v2/phase-8/vertical_slice/game_ir.json"
    rp_rel = "output/semantic-model-v2/phase-8/PHASE8_HOLISTIC_REPORT.md"
    assert _sha(REPO_ROOT / ir_rel) == base["files"][ir_rel]["sha256"]
    assert _sha(REPO_ROOT / rp_rel) == base["files"][rp_rel]["sha256"]


def test_schema_copies_identical_and_phase8_schema_evolution():
    d = REPO_ROOT / "docs/game-ir/game-ir.schema.json"
    s = REPO_ROOT / "src/game_ir/schema/game-ir.schema.json"
    assert d.read_bytes() == s.read_bytes()
    schema = json.loads(d.read_text())
    assert schema["$defs"]["scene"]["properties"]["room_scripts"]["minItems"] == 0
    assert "instr_scene_transition_check" in schema["$defs"]
    assert "world_object_quad" in json.dumps(schema["$defs"]["sprite_source"])


def test_runtime_has_no_rom_or_emulator_dependency():
    root = REPO_ROOT / "src/game_ir"
    py_files = list(root.rglob("*.py")) + [REPO_ROOT / "runtime/run_vertical_slice.py", REPO_ROOT / "runtime/run_phase9.py"]
    assert py_files
    for p in py_files:
        text = p.read_text(encoding="utf-8")
        for forbidden in ["rom_inspector", "Mesen", "mesen", "fceux", "FCEUX", ".nes", "Fantastic Adventures"]:
            assert forbidden not in text, f"{forbidden!r} in {p}"
    # runtime itself must not read raw ROM files or spawn emulators
    combined = "\n".join(p.read_text(encoding="utf-8") for p in py_files)
    for forbidden in ["subprocess", "input/Fantastic", "emu.", "ghidra"]:
        assert forbidden not in combined, forbidden
    assert (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").is_file()
    assert (REPO_ROOT / "runtime/run_phase9.py").is_file()


def test_phase9_outputs_isolated_additively():
    assert (PHASE9 / "vertical_slice/game_ir.json").is_file()
    assert (PHASE9 / "vertical_slice/scenario.json").is_file()
    assert (PHASE9 / "preservation_baseline.sha256.json").is_file()
    assert (PHASE9 / "verification/comparison_results.json").is_file()
    assert (REPO_ROOT / "docs/phase-9").is_dir()
