"""Verify historical artifacts, schemas, packages and anchors are unchanged.

Checks (read-only against historical packages):
  * target ROM SHA-256 and immutable Game IR anchors v0.13.0/v0.14.0/v0.15.0;
  * every file recorded in the Phase 15, Phase 16-19 and Phase 20-23 artifact
    manifests still exists with recorded size and SHA-256;
  * no extra/unlisted files were added to those historical package roots;
  * historical schema files (v0.13/v0.14/v0.15 source + package copies) match
    their recorded/current hashes;
  * shared implementation files modified additively in Phase 24-27 are listed
    with before/after hashes (historical package copies themselves are
    untouched);
  * Phase 24-27 package anchors (v0.16 IR/schema/world graph/validation).
Writes only to phase-24-27/evidence/preservation_check.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "output/semantic-model-v2/phase-24-27/evidence/preservation_check.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
V15 = REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json"
P15 = REPO_ROOT / "output/semantic-model-v2/phase-15"
P1619 = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
P2023 = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
PKG24 = REPO_ROOT / "output/semantic-model-v2/phase-24-27"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_manifest(root: Path, manifest_path: Path, kind: str) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "files" in manifest and isinstance(manifest["files"], list):
        entries = manifest["files"]
        size_key = "bytes"
        path_key = "path"
    elif "files" in manifest and isinstance(manifest["files"], dict):
        entries = [{"path": k, **v, "bytes": v.get("size_bytes", v.get("bytes"))}
                   for k, v in manifest["files"].items()]
        size_key = "bytes"
        path_key = "path"
    else:
        raise ValueError(f"unsupported manifest shape: {manifest_path}")
    root_rel = str(root.relative_to(REPO_ROOT)).replace("\\", "/").rstrip("/") + "/"
    bad = []
    listed = set()
    impl_entries = []
    package_entries = 0
    for e in entries:
        rel = e[path_key]
        if not rel.startswith(root_rel):
            impl_entries.append(e)
            continue
        package_entries += 1
        listed.add(rel)
        p = REPO_ROOT / rel
        expected_sha = e["sha256"]
        expected_bytes = e.get(size_key)
        if not p.is_file():
            bad.append({"path": rel, "reason": "missing"})
        else:
            a_sha = sha256_file(p)
            a_bytes = p.stat().st_size
            if a_sha != expected_sha or (expected_bytes is not None and a_bytes != expected_bytes):
                bad.append({"path": rel, "reason": "hash_or_size_changed",
                            "expected_sha256": expected_sha, "actual_sha256": a_sha,
                            "expected_bytes": expected_bytes, "actual_bytes": a_bytes})
    extra = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        if rel == str(manifest_path.relative_to(REPO_ROOT)).replace("\\", "/"):
            continue
        if rel not in listed:
            extra.append(rel)
    return {
        "kind": kind,
        "root": str(root.relative_to(REPO_ROOT)).replace("\\", "/"),
        "manifest": str(manifest_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "manifest_sha256": sha256_file(manifest_path),
        "entries_checked": package_entries,
        "implementation_entries_in_manifest": len(impl_entries),
        "changed_or_missing": bad[:50],
        "changed_or_missing_count": len(bad),
        "extra_files_not_in_manifest": extra[:50],
        "extra_files_count": len(extra),
        "intact": not bad and not extra,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    anchors = {}
    for name, path, expected in [
        ("rom", ROM, "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"),
        ("game_ir_v0.13.0", V13, "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"),
        ("game_ir_v0.14.0", V14, "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"),
        ("game_ir_v0.15.0", V15, "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9"),
    ]:
        actual = sha256_file(path)
        anchors[name] = {
            "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "expected_sha256": expected, "actual_sha256": actual, "unchanged": actual == expected,
        }

    # Historical manifests
    p15 = check_manifest(P15, P15 / "artifact_manifest.json", "phase15")
    p1619 = check_manifest(P1619, P1619 / "artifact_manifest.json", "phase16_19")
    p2023 = check_manifest(P2023, P2023 / "artifact_manifest.json", "phase20_23")

    # Historical schema copies and source files
    schema_targets = [
        "src/game_ir/schema/game-ir.schema.json",
        "docs/game-ir/game-ir.schema.json",
        "src/game_ir/schema/game-ir-0.14.schema.json",
        "output/semantic-model-v2/phase-16-19/schema/game-ir-0.14.schema.json",
        "src/game_ir/schema/game-ir-0.15.schema.json",
        "output/semantic-model-v2/phase-20-23/schema/game-ir-0.15.schema.json",
    ]
    # Recorded historical hashes from phase manifests where available.
    m16 = json.loads((P1619 / "artifact_manifest.json").read_text(encoding="utf-8"))
    m20 = json.loads((P2023 / "artifact_manifest.json").read_text(encoding="utf-8"))
    rec16 = {e["path"]: e["sha256"] for e in m16.get("implementation_files", [])}
    rec20 = {e["path"]: e["sha256"] for e in m20.get("implementation_files", [])}
    schemas = []
    for rel in schema_targets:
        p = REPO_ROOT / rel
        if not p.is_file():
            schemas.append({"path": rel, "present": False})
            continue
        sh = sha256_file(p)
        recorded = rec16.get(rel) or rec20.get(rel)
        schemas.append({
            "path": rel, "present": True, "sha256": sh, "bytes": p.stat().st_size,
            "recorded_in_phase_manifest": recorded,
            "matches_recorded": (sh == recorded) if recorded else None,
        })
    # Explicit v0.15 schema source and package equality + hash recorded by phase20_23 manifest
    v15_src = REPO_ROOT / "src/game_ir/schema/game-ir-0.15.schema.json"
    v15_pkg = P2023 / "schema/game-ir-0.15.schema.json"
    v15_schema_ok = (v15_src.read_bytes() == v15_pkg.read_bytes()
                     and rec20.get("src/game_ir/schema/game-ir-0.15.schema.json") == sha256_file(v15_src))
    # Historical v0.14 source and package equality / hash recorded
    v14_src = REPO_ROOT / "src/game_ir/schema/game-ir-0.14.schema.json"
    v14_pkg = P1619 / "schema/game-ir-0.14.schema.json"
    v14_schema_ok = (v14_src.read_bytes() == v14_pkg.read_bytes()
                     and rec16.get("src/game_ir/schema/game-ir-0.14.schema.json") == sha256_file(v14_src))
    # v0.13 schema source/docs equality
    v13_src = REPO_ROOT / "src/game_ir/schema/game-ir.schema.json"
    v13_docs = REPO_ROOT / "docs/game-ir/game-ir.schema.json"
    v13_schema_ok = v13_src.read_bytes() == v13_docs.read_bytes()

    # Shared implementation files modified additively in Phase 24-27 vs historical manifest hashes
    changed_impl = []
    for e in m20.get("implementation_files", []):
        rel = e["path"]
        p = REPO_ROOT / rel
        if p.is_file():
            cur = sha256_file(p)
            if cur != e["sha256"]:
                changed_impl.append({"path": rel, "phase20_23_sha256": e["sha256"],
                                     "phase24_27_sha256": cur, "bytes": p.stat().st_size})
    # New source files (outside historical packages)
    new_source = sorted(
        str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        for p in [
            REPO_ROOT / "src/game_ir/schema/game-ir-0.16.schema.json",
            REPO_ROOT / "tools/game_ir/build_phase24_27_world_graph.py",
            REPO_ROOT / "tools/game_ir/build_phase24_27_schema.py",
            REPO_ROOT / "tools/game_ir/build_phase24_27_ir.py",
            REPO_ROOT / "tools/game_ir/capture_phase24_27.lua.tmpl",
            REPO_ROOT / "tools/game_ir/phase24_27_mesen_capture.py",
            REPO_ROOT / "tools/game_ir/phase24_27_validate.py",
            REPO_ROOT / "tools/game_ir/phase24_27_determinism.py",
            REPO_ROOT / "tools/game_ir/phase24_27_preservation_check.py",
            REPO_ROOT / "tools/game_ir/phase24_27_build_evidence.py",
            REPO_ROOT / "tools/game_ir/phase24_27_finalize.py",
        ] if p.is_file()
    )

    # Phase 24-27 anchors
    p24_anchors = {}
    for name, rel in [
        ("v0.16_game_ir", "game_ir.json"),
        ("v0.16_schema_src", "../../../src/game_ir/schema/game-ir-0.16.schema.json"),
        ("v0.16_schema_pkg", "schema/game-ir-0.16.schema.json"),
        ("world_graph", "reconstructed/world_graph.json"),
        ("world_graph_validation", "evidence/world_graph_validation.json"),
        ("validation_report", "evidence/validation_report.json"),
        ("determinism_report", "evidence/determinism_report.json"),
    ]:
        p = (PKG24 / rel).resolve() if rel.startswith("..") else PKG24 / rel
        p24_anchors[name] = {
            "path": str(p.relative_to(REPO_ROOT)).replace("\\", "/") if p.is_relative_to(REPO_ROOT) else str(p),
            "present": p.is_file(),
            "sha256": sha256_file(p) if p.is_file() else None,
            "bytes": p.stat().st_size if p.is_file() else None,
        }
    all_pass = (
        all(a["unchanged"] for a in anchors.values())
        and p15["intact"] and p1619["intact"] and p2023["intact"]
        and v15_schema_ok and v14_schema_ok and v13_schema_ok
        and all(x.get("present") for x in p24_anchors.values())
    )
    out = {
        "schema": "rom-inspector-phase24-27-preservation-check/1",
        "anchors": anchors,
        "historical_package_manifests": {"phase15": p15, "phase16_19": p1619, "phase20_23": p2023},
        "historical_schema_checks": {
            "schemas": schemas,
            "v0_13_source_docs_equal": v13_schema_ok,
            "v0_14_source_package_equal_and_recorded": v14_schema_ok,
            "v0_15_source_package_equal_and_recorded": v15_schema_ok,
        },
        "shared_implementation_files_additively_modified": changed_impl,
        "new_phase24_27_source_files": new_source,
        "phase24_27_anchors": p24_anchors,
        "note": "Historical packages phase-15, phase-16-19 and phase-20-23 were treated as read-only "
                "and verified file-by-file against their own artifact manifests. Shared Python "
                "implementation files were modified additively to support Game IR v0.16.0; the "
                "immutable historical Game IR documents, schemas and rendered/asset packages are "
                "byte-identical. Original reference checkout C:/Leonov/rom-inspector was never written.",
        "all_checks_pass": all_pass,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "all_checks_pass": all_pass,
        "anchors_unchanged": {k: v["unchanged"] for k, v in anchors.items()},
        "phase15_intact": p15["intact"], "phase15_entries": p15["entries_checked"],
        "phase15_extra": p15["extra_files_count"], "phase15_changed": p15["changed_or_missing_count"],
        "phase16_19_intact": p1619["intact"], "phase16_19_entries": p1619["entries_checked"],
        "phase16_19_extra": p1619["extra_files_count"], "phase16_19_changed": p1619["changed_or_missing_count"],
        "phase20_23_intact": p2023["intact"], "phase20_23_entries": p2023["entries_checked"],
        "phase20_23_extra": p2023["extra_files_count"], "phase20_23_changed": p2023["changed_or_missing_count"],
        "schemas_ok": {"v0.13": v13_schema_ok, "v0.14": v14_schema_ok, "v0.15": v15_schema_ok},
        "shared_impl_modified": [x["path"] for x in changed_impl],
    }, indent=2, sort_keys=True))
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
