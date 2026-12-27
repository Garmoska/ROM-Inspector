"""Phase 14.1 starting-state / final-state SHA-256 manifest builder (read-only).

Walks the repository (excluding cache dirs, .git and the Phase 14.1 output directory)
and hashes every existing file relevant to the Phase 14.1 audit: the ROM, source,
schema, loader, runtime, docs, tools, tests, Phase 12/13/13A/13-static/14 outputs and
root reports.

Usage (from repository root):
    python output/semantic-model-v2/phase-14-1/evidence/build_starting_state_14_1.py starting
    python output/semantic-model-v2/phase-14-1/evidence/build_starting_state_14_1.py final
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PHASE14_1_DIR = "output/semantic-model-v2/phase-14-1"
EXCLUDE_DIRS = {".pytest_cache", "__pycache__", ".git"}
ROM_PATH = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"

PROTECTED_ANCHORS = {
    "rom": {"path": ROM_PATH, "sha256": ROM_SHA},
    "phase12_accepted_ir": {
        "path": "output/semantic-model-v2/phase-12/vertical_slice/game_ir.json",
        "sha256": "2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7",
    },
    "game_ir_v0_13_0": {
        "path": "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json",
        "sha256": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
    },
    "schema_src": {
        "path": "src/game_ir/schema/game-ir.schema.json",
        "sha256": "59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf",
    },
    "schema_docs": {
        "path": "docs/game-ir/game-ir.schema.json",
        "sha256": "59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf",
    },
    "loader": {
        "path": "src/game_ir/loader/__init__.py",
        "sha256": "68865d11440e087dbf8364af1bb780eef00ab5f4ddb2e06bae7b2963bd795a18",
    },
    "runtime_engine": {
        "path": "src/game_ir/runtime/engine.py",
        "sha256": "edc1c699759a3c566a83f56a1f63400d282e2b27162798bfbea3ae4d65673a4b",
    },
    "resources_py": {
        "path": "src/game_ir/systems/resources.py",
        "sha256": "b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed",
    },
    "phase13a_baseline": {
        "path": "output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json",
        "sha256": "08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5",
    },
    "phase14_starting_state": {
        "path": "output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json",
        "sha256": "04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd",
    },
    "stage_b_design": {
        "path": "output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md",
        "sha256": None,
    },
    "stage_b_correction_report": {
        "path": "output/semantic-model-v2/phase-14/design/STAGE_B_CORRECTION_REPORT.md",
        "sha256": None,
    },
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(kind: str) -> dict:
    files: dict[str, dict] = {}
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = sorted(d for d in dns if d not in EXCLUDE_DIRS)
        for fn in sorted(fns):
            p = Path(dp) / fn
            rel = p.relative_to(ROOT).as_posix()
            if rel.startswith(PHASE14_1_DIR + "/"):
                continue
            files[rel] = {"sha256": sha(p), "size": p.stat().st_size}

    anchors = {}
    for name, info in PROTECTED_ANCHORS.items():
        p = ROOT / info["path"]
        cur = sha(p)
        anchors[name] = {
            "path": info["path"],
            "expected_sha256": info["sha256"],
            "actual_sha256": cur,
            "matches_expected": (info["sha256"] is None or cur == info["sha256"]),
        }

    return {
        "schema": "rom-inspector-phase14-1-state-manifest/1",
        "kind": kind,
        "description": (
            f"Phase 14.1 {kind}-state SHA-256 manifest covering every existing file relevant to the "
            "Phase 14.1 audit (excluding cache dirs, .git and output/semantic-model-v2/phase-14-1/)."
        ),
        "root": "c:/Leonov/rom-inspector",
        "excluded_dirs": sorted(EXCLUDE_DIRS),
        "excluded_prefixes": [PHASE14_1_DIR + "/"],
        "file_count": len(files),
        "total_bytes": sum(v["size"] for v in files.values()),
        "anchors": anchors,
        "files": dict(sorted(files.items())),
    }


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("starting", "final"):
        raise SystemExit("usage: build_starting_state_14_1.py starting|final")
    kind = sys.argv[1]
    out = ROOT / PHASE14_1_DIR / "evidence" / f"phase14_1_{kind}_state.sha256.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest = build(kind)
    out.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT).as_posix()}")
    print("sha256", sha(out))
    print("files", manifest["file_count"], "bytes", manifest["total_bytes"])


if __name__ == "__main__":
    main()
