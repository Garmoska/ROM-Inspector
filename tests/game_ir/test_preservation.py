from __future__ import annotations
from game_ir_fixtures import *  # noqa: F401,F403 (fixtures + sys.path setup)
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_rom_unchanged():
    p = REPO_ROOT / ROM_REL
    assert p.is_file()
    assert _sha(p) == ROM_SHA


def test_preservation_baseline_unchanged():
    base = json.loads((PHASE8 / "preservation_baseline.sha256.json").read_text())
    assert base["file_count"] == len(base["files"]) == 1146
    missing, modified = [], []
    for rel, rec in base["files"].items():
        p = REPO_ROOT / rel
        if not p.is_file():
            missing.append(rel)
        elif _sha(p) != rec["sha256"]:
            modified.append(rel)
        if len(missing) + len(modified) > 20:
            break
    assert not missing, missing
    assert not modified, modified
    protected_57 = [k for k in base["files"] if k.startswith("output/semantic-model-v2/phase-") and "phase-8" not in k]
    assert len(protected_57) >= 182
    assert not any(k.startswith("output/semantic-model-v2/phase-8/") for k in base["files"])


def test_runtime_has_no_rom_or_emulator_dependency():
    root = REPO_ROOT / "src/game_ir"
    py_files = list(root.rglob("*.py")) + [REPO_ROOT / "runtime/run_vertical_slice.py"]
    assert py_files
    for p in py_files:
        text = p.read_text(encoding="utf-8")
        for forbidden in ["rom_inspector", "Mesen", "mesen", "fceux", "FCEUX", ".nes", "Fantastic Adventures"]:
            assert forbidden not in text, f"{forbidden!r} in {p}"
    # runtime loads only via game_ir package + stdlib (+ optional pygame/pillow-free rendering)
    assert (REPO_ROOT / "src/game_ir/schema/game-ir.schema.json").is_file()
