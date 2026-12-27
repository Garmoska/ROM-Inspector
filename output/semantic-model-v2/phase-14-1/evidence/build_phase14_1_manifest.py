"""Build the Phase 14.1 artifact manifest.

Covers every Phase 14.1 deliverable under output/semantic-model-v2/phase-14-1/
(except the manifest itself) and every modified pre-existing file recorded in
evidence/preservation_report.json, with SHA-256 and size.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P141 = ROOT / "output/semantic-model-v2/phase-14-1"
EV = P141 / "evidence"
OUT = P141 / "artifact_manifest.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    pres = json.loads((EV / "preservation_report.json").read_text(encoding="utf-8"))
    entries = []
    for p in sorted(P141.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts or p == OUT:
            continue
        rel = p.relative_to(ROOT).as_posix()
        entries.append({"path": rel, "category": "phase14_1_deliverable",
                        "bytes": p.stat().st_size, "sha256": sha(p)})
    for c in pres["changed_files"]:
        p = ROOT / c["path"]
        entries.append({"path": c["path"], "category": "modified_pre_existing",
                        "bytes": p.stat().st_size, "sha256": sha(p)})
    entries.sort(key=lambda e: e["path"])
    manifest = {
        "schema": "rom-inspector-phase14-1-artifact-manifest/1",
        "audit_date": "2026-12-27",
        "description": ("Phase 14.1 artifact manifest covering every Phase 14.1 deliverable under "
                        "output/semantic-model-v2/phase-14-1/ (self excluded) and every modified pre-existing file."),
        "file_count": len(entries),
        "total_bytes": sum(e["bytes"] for e in entries),
        "excludes": ["output/semantic-model-v2/phase-14-1/artifact_manifest.json (self)"],
        "files": entries,
    }
    OUT.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # self-check
    bad = [e["path"] for e in entries
           if not (ROOT / e["path"]).is_file() or sha(ROOT / e["path"]) != e["sha256"]
           or (ROOT / e["path"]).stat().st_size != e["bytes"]]
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}: files={manifest['file_count']} "
          f"bytes={manifest['total_bytes']} bad={len(bad)}")
    print("manifest sha256", sha(OUT))
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
