"""Phase 28-31 historical preservation verification (read-only).

Verifies ROM, historical Game IR anchors v0.13-v0.16, historical schema source
and package copies, and Phase 15 / 16-19 / 20-23 / 24-27 package manifests
file-by-file including extra-file detection.  Also records before/after hashes
of the shared implementation files modified additively in Phase 28-31.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
OUT = PKG / "evidence/preservation_check.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ANCHORS = {
    "rom": (ROM, "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"),
    "game_ir_v0.13.0": (REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json",
                        "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"),
    "game_ir_v0.14.0": (REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json",
                        "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"),
    "game_ir_v0.15.0": (REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json",
                        "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9"),
    "game_ir_v0.16.0": (REPO_ROOT / "output/semantic-model-v2/phase-24-27/game_ir.json",
                        "e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c"),
}
SCHEMA_COPIES = {
    "src/game_ir/schema/game-ir.schema.json": "docs/game-ir/game-ir.schema.json",
    "src/game_ir/schema/game-ir-0.14.schema.json": "output/semantic-model-v2/phase-16-19/schema/game-ir-0.14.schema.json",
    "src/game_ir/schema/game-ir-0.15.schema.json": "output/semantic-model-v2/phase-20-23/schema/game-ir-0.15.schema.json",
    "src/game_ir/schema/game-ir-0.16.schema.json": "output/semantic-model-v2/phase-24-27/schema/game-ir-0.16.schema.json",
}
PACKAGES = {
    "phase15": "output/semantic-model-v2/phase-15",
    "phase16_19": "output/semantic-model-v2/phase-16-19",
    "phase20_23": "output/semantic-model-v2/phase-20-23",
    "phase24_27": "output/semantic-model-v2/phase-24-27",
}
SHARED_FILES = [
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
    "src/game_ir/presentation/presentation_model_v15.py",
    "src/game_ir/presentation/renderer.py",
]
# recorded v0.16 baseline hashes captured at the start of Phase 28-31 (from the
# pre-change working tree; see report baseline section)
SHARED_BASELINE_SHA256 = {
    "src/game_ir/loader/__init__.py": "dc89beea0163bf2ff2b5b556586b751aa455e1ffcaa8fac069adaacd3c78a234",
    "src/game_ir/runtime/engine.py": "cb402a444ea680f31cde83a47bb106252cc600a40ce6b32539e08b2d6cba33de",
    "src/game_ir/presentation/presentation_model_v15.py": "44f38b8d21543e449931cd16abb3f25b80f4fc92d3e50d3dd4b770a711ae204e",
    "src/game_ir/presentation/renderer.py": "182962dbc243620aa707245a4c0b015d76025cf1284a4993c6754624d810f1b8",
}
UNMODIFIED_SHARED_SHA256 = {
    "src/game_ir/presentation/oam_composer_v15.py": "cdc9708e6c7f503edd210a604aa66377dbe561a3cf5454a7517fd699682e2d70",
    "src/game_ir/presentation/renderer_v15.py": "d9b2c7f98468ca58548c3e2adcf1d74ebbe9e05e950aaa61859a5635c9618f3a",
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_manifest(root: Path, manifest_path: Path, kind: str) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = manifest.get("files")
    entries: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for e in raw:
            rel = e.get("path") or e.get("repo_path") or e.get("package_path")
            if rel and not rel.startswith("output/"):
                rel = str((root / rel).relative_to(REPO_ROOT)).replace("\\", "/")
            entries.append({"path": rel, "sha256": e["sha256"],
                            "bytes": e.get("bytes", e.get("size_bytes"))})
    elif isinstance(raw, dict):
        for k, v in raw.items():
            entries.append({"path": k, "sha256": v["sha256"], "bytes": v.get("bytes", v.get("size_bytes"))})
    root_rel = str(root.relative_to(REPO_ROOT)).replace("\\", "/") + "/"
    listed = set()
    bad = []
    pkg_entries = 0
    impl_entries = 0
    for e in entries:
        rel = e["path"]
        if not rel.startswith(root_rel):
            impl_entries += 1
            continue
        pkg_entries += 1
        listed.add(rel)
        p = REPO_ROOT / rel
        if not p.is_file():
            bad.append({"path": rel, "reason": "missing"})
            continue
        sh = sha256_file(p)
        sz = p.stat().st_size
        if sh != e["sha256"] or (e.get("bytes") is not None and sz != e.get("bytes")):
            bad.append({"path": rel, "reason": "hash_or_size_changed",
                        "expected_sha256": e["sha256"], "actual_sha256": sh})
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
        "kind": kind, "root": root_rel.rstrip("/"),
        "manifest": str(manifest_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "manifest_sha256": sha256_file(manifest_path),
        "package_entries_checked": pkg_entries, "implementation_entries": impl_entries,
        "changed_or_missing": bad[:50], "changed_or_missing_count": len(bad),
        "extra_files_not_in_manifest": extra[:50], "extra_files_count": len(extra),
        "intact": not bad and not extra,
    }


def main() -> int:
    anchors = {}
    for name, (path, expected) in ANCHORS.items():
        actual = sha256_file(path)
        anchors[name] = {"path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
                         "expected_sha256": expected, "actual_sha256": actual,
                         "unchanged": actual == expected}
    schemas = {}
    for src_rel, pkg_rel in SCHEMA_COPIES.items():
        sp, pp = REPO_ROOT / src_rel, REPO_ROOT / pkg_rel
        ok = sp.is_file() and pp.is_file() and sp.read_bytes() == pp.read_bytes()
        schemas[src_rel] = {"package_copy": pkg_rel, "source_sha256": sha256_file(sp) if sp.is_file() else None,
                            "source_package_identical": bool(ok)}
    packages = {}
    for kind, rel in PACKAGES.items():
        root = REPO_ROOT / rel
        packages[kind] = check_manifest(root, root / "artifact_manifest.json", kind)
    shared = {}
    for rel in SHARED_FILES:
        after = sha256_file(REPO_ROOT / rel)
        before = SHARED_BASELINE_SHA256[rel]
        shared[rel] = {"baseline_sha256": before, "sha256": after,
                       "modified_additively": before != after}
    unmodified = {}
    for rel, before in UNMODIFIED_SHARED_SHA256.items():
        after = sha256_file(REPO_ROOT / rel)
        unmodified[rel] = {"recorded_sha256": before, "sha256": after, "unchanged": before == after}
    report = {
        "schema": "rom-inspector-phase28-31-preservation-check/1",
        "classification": "read_only_historical_verification",
        "anchors": anchors,
        "historical_skeleton_schemas": schemas,
        "packages": packages,
        "shared_implementation_files": shared,
        "unmodified_shared_files_verified": unmodified,
        "added_schemas": ["src/game_ir/schema/game-ir-0.17.schema.json",
                          "output/semantic-model-v2/phase-28-31/schema/game-ir-0.17.schema.json"],
        "pass": (all(a["unchanged"] for a in anchors.values())
                 and all(s["source_package_identical"] for s in schemas.values())
                 and all(p["intact"] for p in packages.values())
                 and all(u["unchanged"] for u in unmodified.values())),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("preservation pass:", report["pass"],
          "; packages:", {k: (v["package_entries_checked"], v["intact"]) for k, v in packages.items()})
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
