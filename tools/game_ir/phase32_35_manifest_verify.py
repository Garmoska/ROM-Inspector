"""Independent Phase 32-35 artifact manifest verifier."""
from __future__ import annotations
import hashlib, json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
MAN = PKG / "artifact_manifest.json"
OUT = PKG / "evidence/manifest_verification.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    m = json.loads(MAN.read_text(encoding="utf-8"))
    mismatched = []
    listed = set()
    for e in m["files"]:
        rel = e["path"]
        listed.add(rel)
        p = REPO / rel
        if not p.is_file():
            mismatched.append({"path": rel, "reason": "missing"})
        else:
            sh = sha(p); sz = p.stat().st_size
            if sh != e["sha256"] or sz != e.get("bytes"):
                mismatched.append({"path": rel, "reason": "hash_or_size_changed",
                                   "expected_sha256": e["sha256"], "actual_sha256": sh})
    unlisted = []
    excl = {str(MAN.relative_to(REPO)).replace("\\", "/"), str(OUT.relative_to(REPO)).replace("\\", "/")}
    for p in sorted(PKG.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(REPO)).replace("\\", "/")
        if rel in excl:
            continue
        if rel not in listed:
            unlisted.append(rel)
    impl_bad = []
    for e in m.get("implementation_files", []):
        p = REPO / e["path"]
        if not p.is_file() or sha(p) != e["sha256"] or p.stat().st_size != e["bytes"]:
            impl_bad.append(e["path"])
    report = {
        "schema": "rom-inspector-phase32-35-manifest-verification/1",
        "manifest_sha256": sha(MAN),
        "entries_verified": len(m["files"]),
        "implementation_entries_verified": len(m.get("implementation_files", [])),
        "implementation_mismatched": impl_bad,
        "mismatched_count": len(mismatched),
        "mismatched_entries": mismatched[:50],
        "unlisted_count": len(unlisted),
        "unlisted_package_files": unlisted[:50],
        "excluded_post_manifest_files": sorted(excl),
        "verification_pass": not mismatched and not unlisted and not impl_bad,
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("manifest verification:", report["verification_pass"], "entries", report["entries_verified"],
          "mismatched", report["mismatched_count"], "unlisted", report["unlisted_count"])
    return 0 if report["verification_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
