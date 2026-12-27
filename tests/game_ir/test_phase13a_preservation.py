"""Phase 13A -- preservation tests (additive-only phase; no Game IR / schema changes)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
P13 = REPO_ROOT / "output" / "semantic-model-v2" / "phase-13a"
ROM_PATH = REPO_ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE12_IR_SHA = "2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7"
SCHEMA_SHA = "e666b9128c75bc3a2b51fb712e8ed387e6bc5b84f4c3b7be0423ed7da93f6993"

ALLOWED_NEW_PREFIXES = (
    "output/semantic-model-v2/phase-13a/",
    "docs/phase-13a/",
)
ALLOWED_NEW_FILES = {
    "tools/game_ir/build_phase13a_evidence.py",
    "tools/game_ir/build_phase13a_knowledge.py",
    "tools/game_ir/phase13a_knowledge_data.py",
    "tools/game_ir/validate_phase13a.py",
    "tools/game_ir/run_phase13a_quality_gates.py",
}
ALLOWED_NEW_PREFIX_FILES = ("tests/game_ir/test_phase13a_",)
EXCLUDE_DIRS = {".pytest_cache", "__pycache__", ".git"}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _baseline():
    return load(P13 / "preservation_baseline.sha256.json")


def test_rom_hash_unchanged():
    manifest = _baseline()
    assert sha(ROM_PATH) == ROM_SHA == manifest["rom"]["sha256"]
    assert manifest["rom"]["size"] == ROM_PATH.stat().st_size


def test_baseline_files_unchanged_and_present():
    manifest = _baseline()
    assert manifest["schema"] == "rom-inspector-phase13a-preservation-baseline/1"
    assert manifest["file_count"] == len(manifest["files"])
    changed, missing = [], []
    for rel, info in manifest["files"].items():
        p = REPO_ROOT / rel
        if not p.is_file():
            missing.append(rel)
        elif sha(p) != info["sha256"]:
            changed.append(rel)
    assert changed == [], changed[:10]
    assert missing == [], missing[:10]


def test_protected_artifacts_unchanged():
    manifest = _baseline()
    prefixes = tuple(manifest["protected_prefixes"])
    protected = {k: v for k, v in manifest["files"].items() if k.startswith(prefixes)}
    assert len(protected) == manifest["protected_artifact_count"]
    assert manifest["protected_artifact_count"] > 6000
    for rel, info in protected.items():
        assert sha(REPO_ROOT / rel) == info["sha256"], rel


def test_game_ir_and_schema_unmodified():
    # Phase 13A must not modify Game IR semantics or schema.
    assert sha(REPO_ROOT / "output/semantic-model-v2/phase-12/vertical_slice/game_ir.json") == PHASE12_IR_SHA
    assert sha(REPO_ROOT / "src/game_ir/schema/game-ir.schema.json") == SCHEMA_SHA
    assert sha(REPO_ROOT / "docs/game-ir/game-ir.schema.json") == SCHEMA_SHA
    manifest = _baseline()
    for rel in ("output/semantic-model-v2/phase-12/vertical_slice/game_ir.json",
                "src/game_ir/schema/game-ir.schema.json",
                "docs/game-ir/game-ir.schema.json",
                "src/game_ir/runtime/engine.py",
                "src/game_ir/loader/__init__.py"):
        assert rel in manifest["files"]
        assert sha(REPO_ROOT / rel) == manifest["files"][rel]["sha256"], rel


def test_new_files_are_additive_only():
    manifest = _baseline()
    known = set(manifest["files"])
    disallowed = []
    for dp, dns, fns in os.walk(REPO_ROOT):
        dns[:] = [d for d in dns if d not in EXCLUDE_DIRS]
        for fn in fns:
            p = Path(dp) / fn
            rel = p.relative_to(REPO_ROOT).as_posix()
            if rel in known:
                continue
            if rel.startswith(ALLOWED_NEW_PREFIXES) or rel in ALLOWED_NEW_FILES or rel.startswith(ALLOWED_NEW_PREFIX_FILES):
                continue
            disallowed.append(rel)
    assert disallowed == [], disallowed[:20]


def test_required_deliverables_exist():
    for name in ("GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json", "GAMEPLAY_KNOWLEDGE_CATALOG.json",
                 "GAMEPLAY_REGION_ROOM_CROSSWALK.json", "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json",
                 "GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md", "GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md"):
        assert (REPO_ROOT / "docs" / "phase-13a" / name).is_file(), name
    for name in ("source_registry.schema.json", "knowledge_catalog.schema.json",
                 "region_room_crosswalk.schema.json", "quest_dependency_graph.schema.json"):
        assert (P13 / "schemas" / name).is_file(), name
    for name in ("rom_identity.json", "edition_verification.json", "rom_t13_item_records.json",
                 "rom_item_text_table.json", "rom_room_descriptions.json", "rom_hidden_secret_table.json",
                 "world_graph_reconciliation.json", "claims_audit.json", "source_retrieval_log.json"):
        assert (P13 / "evidence" / name).is_file(), name
