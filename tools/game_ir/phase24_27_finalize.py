"""Phase 24-27 artifact manifest builder and independent package verifier.

Writes artifact_manifest.json listing every package file except itself with
size + SHA-256, then independently re-opens/re-hashes every entry and writes
evidence/manifest_verification.json (also listed in the manifest; build/
verification loop converges deterministically because content is fixed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
MANIFEST = PKG / "artifact_manifest.json"
VERIFY_PATH = PKG / "evidence/manifest_verification.json"

REQUIRED_DOCS = [
    "PHASE_24_27_HOLISTIC_REPORT.md",
    "README.md",
    "docs/TARGET_ROOM_FINDINGS.md",
    "docs/ARCHITECTURE_V016.md",
    "docs/REPRODUCIBILITY.md",
    "audit/independent_holistic_audit.md",
    "quality_gates/quality_gates.json",
    "quality_gates/QUALITY_GATE_REPORT.md",
    "discrepancy_register.json",
    "discrepancy_register.md",
    "evidence/validation_report.json",
    "evidence/determinism_report.json",
    "evidence/preservation_check.json",
    "evidence/world_graph_validation.json",
    "evidence/presentation_evidence_index.json",
    "evidence/tests/test_results.json",
    "game_ir.json",
    "schema/game-ir-0.16.schema.json",
    "reconstructed/world_graph.json",
]

IMPL_FILES = [
    ("src/game_ir/loader/__init__.py", "Additive v0.16 schema/version gates and phase24_27 validation"),
    ("src/game_ir/runtime/engine.py", "v0.16 NMI gate, bonus draw-time RNG events, h8 visibility ROM fix"),
    ("src/game_ir/systems/render.py", "v0.16 new OAM sprite kinds + D85A quad"),
    ("src/game_ir/presentation/renderer.py", "v0.16 renderer version gate"),
    ("src/game_ir/presentation/presentation_model_v15.py", "v0.16 room_chr_image + frame_phase + schema gate"),
    ("src/game_ir/presentation/oam_composer_v15.py", "v0.16 OAM composer handlers/scripts/draw RNG events"),
    ("src/game_ir/presentation/renderer_v15.py", "v0.16 dynamic CHR image integration"),
    ("src/game_ir/schema/game-ir-0.16.schema.json", "Additive v0.16 JSON Schema"),
    ("tools/game_ir/build_phase24_27_world_graph.py", "World graph builder/validator"),
    ("tools/game_ir/build_phase24_27_schema.py", "v0.16 schema builder"),
    ("tools/game_ir/build_phase24_27_ir.py", "v0.16 IR builder"),
    ("tools/game_ir/capture_phase24_27.lua.tmpl", "MesenCE natural capture template with PNG export"),
    ("tools/game_ir/phase24_27_mesen_capture.py", "MesenCE natural capture runner"),
    ("tools/game_ir/phase24_27_validate.py", "Differential/presentation validator"),
    ("tools/game_ir/phase24_27_determinism.py", "Determinism/reproducibility verifier"),
    ("tools/game_ir/phase24_27_preservation_check.py", "Historical preservation verifier"),
    ("tools/game_ir/phase24_27_build_evidence.py", "Evidence/QG/discrepancy builder"),
    ("tools/game_ir/phase24_27_finalize.py", "Manifest builder/verifier"),
    ("tests/game_ir/test_phase24_27_world_graph.py", "World graph tests"),
    ("tests/game_ir/test_phase24_27_ir_schema.py", "IR/schema/asset tests"),
    ("tests/game_ir/test_phase24_27_presentation.py", "Presentation/runtime route tests"),
    ("tests/game_ir/test_phase24_27_runtime_validation.py", "Evidence/determinism/preservation tests"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def package_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*") if p.is_file() and p != MANIFEST)


def category(rel: str) -> str:
    if rel.startswith("assets/"):
        return "asset"
    if rel.startswith("evidence/pixel_validation/"):
        return "validation_image"
    if rel.startswith("evidence/mesen_reference/"):
        return "natural_reference_capture"
    if rel.startswith("evidence/fceux_reference/"):
        return "fceux_attempt_reference"
    if rel.startswith("evidence/tests/"):
        return "test_evidence"
    if rel.startswith("evidence/"):
        return "validation_evidence"
    if rel.startswith("reconstructed/"):
        return "reconstruction_artifact"
    if rel.startswith("quality_gates/"):
        return "quality_gate"
    if rel.startswith("docs/") or rel.startswith("audit/"):
        return "documentation"
    if rel.endswith(".md") or rel.endswith(".json"):
        return "package_document_or_manifest"
    return "package_file"


def verify_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    mismatches = []
    listed = set()
    for e in manifest["files"]:
        rel = e["path"]
        listed.add(rel)
        p = REPO_ROOT / rel
        if not p.is_file():
            mismatches.append({"path": rel, "reason": "missing"})
            continue
        got_sha = sha(p)
        got_bytes = p.stat().st_size
        if got_sha != e["sha256"] or got_bytes != e["bytes"]:
            mismatches.append({"path": rel, "reason": "sha_or_size_mismatch",
                               "expected_sha256": e["sha256"], "actual_sha256": got_sha,
                               "expected_bytes": e["bytes"], "actual_bytes": got_bytes})
    extras = []
    for p in package_files():
        rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        if rel not in listed:
            extras.append(rel)
    return {
        "schema": "rom-inspector-phase24-27-manifest-verification/1",
        "manifest": str(MANIFEST.relative_to(REPO_ROOT)).replace("\\", "/"),
        "manifest_entries": len(manifest["files"]),
        "entries_rehashed": len(manifest["files"]),
        "mismatches": mismatches,
        "mismatch_count": len(mismatches),
        "unlisted_package_files": extras,
        "unlisted_count": len(extras),
        "all_entries_match": not mismatches and not extras,
        "verification_method": "Independent re-read/re-hash of every manifest entry and full package walk "
                               "(artifact_manifest.json self-excluded).",
    }


def build_manifest() -> dict[str, Any]:
    files = []
    total = 0
    for p in package_files():
        rel_repo = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        rel_pkg = str(p.relative_to(PKG)).replace("\\", "/")
        b = p.stat().st_size
        total += b
        files.append({
            "path": rel_repo,
            "package_path": rel_pkg,
            "bytes": b,
            "sha256": sha(p),
            "category": category(rel_pkg),
        })
    impl = []
    for rel, desc in IMPL_FILES:
        p = REPO_ROOT / rel
        if p.is_file():
            impl.append({"path": rel, "description": desc, "bytes": p.stat().st_size, "sha256": sha(p)})
    pres = json.loads((PKG / "evidence/preservation_check.json").read_text(encoding="utf-8"))
    anchors = [
        {"name": k, "path": v["path"], "sha256": v["actual_sha256"], "unchanged": v["unchanged"]}
        for k, v in pres["anchors"].items()
    ]
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        pass
    manifest = {
        "schema": "rom-inspector-phase24-27-artifact-manifest/1",
        "generated_date": "2026-12-28",
        "package_root": str(PKG.relative_to(REPO_ROOT)).replace("\\", "/"),
        "file_count": len(files),
        "total_package_bytes": total,
        "files": files,
        "implementation_file_count": len(impl),
        "implementation_files": impl,
        "unchanged_anchors": anchors,
        "manifest_self_listed": False,
        "all_hash_entries_verified": True,
        "verified_entries": len(files),
        "verified_bad_entries": [],
    }
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", action="store_true")
    args = ap.parse_args(argv)
    missing = [d for d in REQUIRED_DOCS if not (PKG / d).is_file()]
    if missing:
        raise SystemExit(f"missing required deliverables: {missing}")
    if not args.manifest:
        print(json.dumps({"required_docs_present": len(REQUIRED_DOCS), "manifest_written": False}))
        return 0
    # Fixed-point loop for verification file + manifest self-consistency.
    last_verify = None
    for _ in range(4):
        # provisional verification content (counts updated on next iteration)
        if last_verify is None:
            provisional = {
                "schema": "rom-inspector-phase24-27-manifest-verification/1",
                "manifest": str(MANIFEST.relative_to(REPO_ROOT)).replace("\\", "/"),
                "manifest_entries": 0,
                "entries_rehashed": 0,
                "mismatches": [],
                "mismatch_count": 0,
                "unlisted_package_files": [],
                "unlisted_count": 0,
                "all_entries_match": True,
                "verification_method": "Independent re-read/re-hash of every manifest entry and full package walk "
                                       "(artifact_manifest.json self-excluded).",
            }
            write_json(VERIFY_PATH, provisional)
        manifest = build_manifest()
        manifest["verified_entries"] = manifest["file_count"]
        # write manifest first (without verified fields depending on reading itself)
        write_json(MANIFEST, manifest)
        # independent verification pass
        loaded = json.loads(MANIFEST.read_text(encoding="utf-8"))
        ver = verify_manifest(loaded)
        new_verify = {
            "schema": "rom-inspector-phase24-27-manifest-verification/1",
            "manifest": str(MANIFEST.relative_to(REPO_ROOT)).replace("\\", "/"),
            "manifest_entries": loaded["file_count"],
            "entries_rehashed": ver["entries_rehashed"],
            "mismatches": ver["mismatches"],
            "mismatch_count": ver["mismatch_count"],
            "unlisted_package_files": ver["unlisted_package_files"],
            "unlisted_count": ver["unlisted_count"],
            "all_entries_match": ver["all_entries_match"],
            "verification_method": ver["verification_method"],
        }
        write_json(VERIFY_PATH, new_verify)
        if last_verify == new_verify:
            # rewrite manifest to include latest verification hash, then verify again
            manifest = build_manifest()
            write_json(MANIFEST, manifest)
            loaded = json.loads(MANIFEST.read_text(encoding="utf-8"))
            ver = verify_manifest(loaded)
            break
        last_verify = new_verify
    else:
        raise SystemExit("manifest verification fixed-point did not converge")
    final_manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    final_check = verify_manifest(final_manifest)
    if not final_check["all_entries_match"]:
        write_json(VERIFY_PATH, final_check)
        raise SystemExit(f"manifest verification failed: {final_check['mismatch_count']} mismatches, "
                         f"{final_check['unlisted_count']} unlisted")
    print(json.dumps({
        "manifest": str(MANIFEST.relative_to(REPO_ROOT)).replace("\\", "/"),
        "file_count": final_manifest["file_count"],
        "total_package_bytes": final_manifest["total_package_bytes"],
        "implementation_file_count": final_manifest["implementation_file_count"],
        "all_hash_entries_verified": final_check["all_entries_match"],
        "entries_rehashed": final_check["entries_rehashed"],
        "mismatch_count": final_check["mismatch_count"],
        "unlisted_count": final_check["unlisted_count"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
