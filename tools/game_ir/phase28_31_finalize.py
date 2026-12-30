"""Phase 28-31 package manifest builder + independent verification."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
MANIFEST = PKG / "artifact_manifest.json"
VERIFY = PKG / "evidence/manifest_verification.json"

IMPLEMENTATION_FILES = [
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/presentation/presentation_model_v15.py",
    "src/game_ir/presentation/renderer.py",
    "src/game_ir/schema/game-ir-0.17.schema.json",
    "tools/game_ir/phase28_31_common.py",
    "tools/game_ir/build_phase28_31_audit.py",
    "tools/game_ir/build_phase28_31_schema.py",
    "tools/game_ir/build_phase28_31_ir.py",
    "tools/game_ir/phase28_31_validate.py",
    "tools/game_ir/phase28_31_determinism.py",
    "tools/game_ir/phase28_31_preservation_check.py",
    "tools/game_ir/phase28_31_finalize.py",
    "tests/game_ir/test_phase28_31_ir_schema.py",
    "tests/game_ir/test_phase28_31_audit_coverage.py",
    "tests/game_ir/test_phase28_31_presentation.py",
    "tests/game_ir/test_phase28_31_runtime_validation.py",
    "tests/game_ir/test_phase28_31_preservation_manifest.py",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def category(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p.startswith("assets/"):
        return "asset"
    if p.startswith("audit/"):
        return "audit"
    if p.startswith("reconstructed/"):
        return "reconstructed"
    if p.startswith("scenarios/"):
        return "scenario"
    if p.startswith("evidence/"):
        return "evidence"
    if p.startswith("quality_gates/"):
        return "quality_gate"
    if p.startswith("docs/"):
        return "documentation"
    if p.startswith("schema/"):
        return "schema"
    if p.startswith("tests/"):
        return "test"
    return "root"


def main() -> int:
    files = []
    for p in sorted(PKG.rglob("*")):
        if not p.is_file():
            continue
        if p == MANIFEST or p == VERIFY:
            continue
        rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        files.append({
            "path": rel,
            "package_path": str(p.relative_to(PKG)).replace("\\", "/"),
            "bytes": p.stat().st_size, "sha256": sha(p),
            "category": category(str(p.relative_to(PKG))),
        })
    impl = []
    for rel in IMPLEMENTATION_FILES:
        p = REPO_ROOT / rel
        if p.is_file():
            impl.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})
        else:
            impl.append({"path": rel, "missing": True})
    manifest = {
        "schema": "rom-inspector-phase28-31-artifact-manifest/1",
        "package_root": str(PKG.relative_to(REPO_ROOT)).replace("\\", "/"),
        "file_count": len(files), "total_package_bytes": sum(f["bytes"] for f in files),
        "files": files,
        "implementation_file_count": len(impl),
        "implementation_files": impl,
        "manifest_self_listed": False,
        "verification_report_excluded": True,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # independent verification: re-read and re-hash every entry + walk package
    bad = []
    listed = set()
    for e in files:
        p = REPO_ROOT / e["path"]
        listed.add(e["path"])
        if not p.is_file() or sha(p) != e["sha256"] or p.stat().st_size != e["bytes"]:
            bad.append(e["path"])
    extra = []
    for p in sorted(PKG.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        if rel in (str(MANIFEST.relative_to(REPO_ROOT)).replace("\\", "/"),
                   str(VERIFY.relative_to(REPO_ROOT)).replace("\\", "/")):
            continue
        if rel not in listed:
            extra.append(rel)
    impl_bad = []
    for e in impl:
        p = REPO_ROOT / e["path"]
        if e.get("missing") or not p.is_file() or sha(p) != e["sha256"]:
            impl_bad.append(e["path"])
    verify = {
        "schema": "rom-inspector-phase28-31-manifest-verification/1",
        "manifest_sha256": sha(MANIFEST),
        "entries_verified": len(files),
        "mismatched_entries": bad,
        "mismatched_count": len(bad),
        "unlisted_package_files": extra,
        "unlisted_count": len(extra),
        "implementation_entries_verified": len(impl),
        "implementation_mismatched": impl_bad,
        "verification_pass": not bad and not extra and not impl_bad,
    }
    VERIFY.parent.mkdir(parents=True, exist_ok=True)
    VERIFY.write_text(json.dumps(verify, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "verify_pass": verify["verification_pass"]}, indent=2))
    return 0 if verify["verification_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
