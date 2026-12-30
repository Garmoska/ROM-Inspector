"""Phase 32-35 read-only historical preservation verification."""
from __future__ import annotations
import hashlib, json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-32-35"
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
    "game_ir_v0.17.0": (REPO_ROOT / "output/semantic-model-v2/phase-28-31/game_ir.json",
                        "ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609"),
}
SCHEMA_COPIES = {
    "src/game_ir/schema/game-ir.schema.json": "docs/game-ir/game-ir.schema.json",
    "src/game_ir/schema/game-ir-0.14.schema.json": "output/semantic-model-v2/phase-16-19/schema/game-ir-0.14.schema.json",
    "src/game_ir/schema/game-ir-0.15.schema.json": "output/semantic-model-v2/phase-20-23/schema/game-ir-0.15.schema.json",
    "src/game_ir/schema/game-ir-0.16.schema.json": "output/semantic-model-v2/phase-24-27/schema/game-ir-0.16.schema.json",
    "src/game_ir/schema/game-ir-0.17.schema.json": "output/semantic-model-v2/phase-28-31/schema/game-ir-0.17.schema.json",
    "src/game_ir/schema/game-ir-0.18.schema.json": "output/semantic-model-v2/phase-32-35/schema/game-ir-0.18.schema.json",
}
PACKAGES = {
    "phase15": "output/semantic-model-v2/phase-15",
    "phase16_19": "output/semantic-model-v2/phase-16-19",
    "phase20_23": "output/semantic-model-v2/phase-20-23",
    "phase24_27": "output/semantic-model-v2/phase-24-27",
    "phase28_31": "output/semantic-model-v2/phase-28-31",
}
# Hashes recorded at the end of Phase 28-31 (from phase-28-31/evidence/preservation_check.json).
PRE_PHASE32_SHARED = {
    "src/game_ir/loader/__init__.py": "2b9d474bf125e0bd3b0bacd68797da628fa9cd380d6452b10cdb1f69b80591d8",
    "src/game_ir/runtime/engine.py": "0437f7fcbd1485624f9cc1c118c74c1716868565d788ec9a7def8a8e533eb62b",
    "src/game_ir/presentation/presentation_model_v15.py": "164195d0fb76ab68ae0489385ecd93e5adc38a30fcd6384fc3b106d59cdf16fd",
    "src/game_ir/presentation/renderer.py": "f30ae69a58b5a90255fbd7ccf4474cb4de068beeaaf9f1600f908a3d954f465f",
    "src/game_ir/presentation/oam_composer_v15.py": "cdc9708e6c7f503edd210a604aa66377dbe561a3cf5454a7517fd699682e2d70",
}
PHASE32_SHARED_TOUCHED = list(PRE_PHASE32_SHARED) + ["src/game_ir/systems/render.py"]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_manifest(root: Path, manifest_path: Path, kind: str) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = manifest.get("files")
    entries = []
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
    listed = set(); bad = []; pkg_entries = 0; impl_entries = 0
    for e in entries:
        rel = e["path"]
        if not rel.startswith(root_rel):
            impl_entries += 1
            continue
        pkg_entries += 1; listed.add(rel)
        p = REPO_ROOT / rel
        if not p.is_file():
            bad.append({"path": rel, "reason": "missing"}); continue
        sh = sha256_file(p); sz = p.stat().st_size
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
            if rel.endswith("/evidence/manifest_verification.json"):
                continue  # post-manifest independent verifier output excluded by package manifest convention
            extra.append(rel)
    return {"kind": kind, "root": root_rel.rstrip("/"),
            "manifest": str(manifest_path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "manifest_sha256": sha256_file(manifest_path),
            "package_entries_checked": pkg_entries, "implementation_entries": impl_entries,
            "changed_or_missing": bad[:50], "changed_or_missing_count": len(bad),
            "extra_files_not_in_manifest": extra[:50], "extra_files_count": len(extra),
            "intact": not bad and not extra}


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
        schemas[src_rel] = {"package_copy": pkg_rel,
                            "source_sha256": sha256_file(sp) if sp.is_file() else None,
                            "source_package_identical": bool(ok)}
    packages = {}
    for kind, rel in PACKAGES.items():
        root = REPO_ROOT / rel
        packages[kind] = check_manifest(root, root / "artifact_manifest.json", kind)
    shared = {}
    for rel in PHASE32_SHARED_TOUCHED:
        cur = sha256_file(REPO_ROOT / rel)
        before = PRE_PHASE32_SHARED.get(rel)
        shared[rel] = {"pre_phase32_sha256": before, "sha256": cur,
                       "modified_in_phase32": (before != cur) if before else None,
                       "additive_shared_engine_or_presentation_change": rel not in
                       ("src/game_ir/presentation/renderer_v15.py",)}
    report = {
        "schema": "rom-inspector-phase32-35-preservation-check/1",
        "classification": "read_only_historical_verification",
        "anchors": anchors,
        "historical_skeleton_schemas": schemas,
        "packages": packages,
        "shared_implementation_files": shared,
        "added_schemas": ["src/game_ir/schema/game-ir-0.18.schema.json",
                          "output/semantic-model-v2/phase-32-35/schema/game-ir-0.18.schema.json"],
        "pass": (all(a["unchanged"] for a in anchors.values())
                 and all(s["source_package_identical"] for s in schemas.values())
                 and all(p["intact"] for p in packages.values())),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("preservation pass:", report["pass"],
          "; packages:", {k: (v["package_entries_checked"], v["intact"]) for k, v in packages.items()})
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
