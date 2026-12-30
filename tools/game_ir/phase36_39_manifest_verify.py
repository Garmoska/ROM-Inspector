"""Independent manifest verification for Phase 36-39 package."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-36-39"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    mf = PKG / "artifact_manifest.json"
    m = json.loads(mf.read_text(encoding="utf-8"))
    files = m["files"]
    bad = []
    verified = 0
    for rel, rec in files.items():
        p = PKG / rel
        if not p.is_file():
            bad.append({"path": rel, "reason": "missing"})
            continue
        if p.stat().st_size != rec["size_bytes"]:
            bad.append({"path": rel, "reason": "size_mismatch"})
            continue
        if sha_file(p) != rec["sha256"]:
            bad.append({"path": rel, "reason": "hash_mismatch"})
            continue
        verified += 1
    listed = set(files)
    actual = set()
    for p in PKG.rglob("*"):
        if p.is_file():
            rel = p.relative_to(PKG).as_posix()
            if rel in ("artifact_manifest.json", "evidence/manifest_verification.json"):
                continue
            actual.add(rel)
    unlisted = sorted(actual - listed)
    missing = sorted(listed - actual)
    impl_bad = []
    impl_verified = 0
    for rel, rec in m.get("implementation_files", {}).items():
        p = REPO / rel
        if not p.is_file() or sha_file(p) != rec["sha256"] or p.stat().st_size != rec["size_bytes"]:
            impl_bad.append(rel)
        else:
            impl_verified += 1
    out = {
        "schema": "rom-inspector-phase36-39-manifest-verification/1",
        "manifest_path": "artifact_manifest.json",
        "manifest_sha256": sha_file(mf),
        "file_count": len(files),
        "verified_files": verified,
        "mismatches": bad,
        "unlisted_files": unlisted,
        "missing_files": missing,
        "implementation_file_count": len(m.get("implementation_files", {})),
        "implementation_verified": impl_verified,
        "implementation_mismatches": impl_bad,
        "pass": not bad and not unlisted and not missing and not impl_bad,
        "note": "Verification report is intentionally excluded from the manifest to avoid recursive hashing.",
    }
    out_path = PKG / "evidence/manifest_verification.json"
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"pass": out["pass"], "files": verified, "mismatches": len(bad),
                      "unlisted": len(unlisted), "impl": impl_verified, "impl_bad": len(impl_bad)}, indent=2))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
