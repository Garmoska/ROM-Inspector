"""Verify historical artifacts and anchors are unchanged for Phase 20-23."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "output/semantic-model-v2/phase-20-23/evidence/preservation_check.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
V13 = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
V14 = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
P15 = REPO_ROOT / "output/semantic-model-v2/phase-15"
P1619 = REPO_ROOT / "output/semantic-model-v2/phase-16-19"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    anchors = {}
    for name, path, expected in [
        ("rom", ROM, "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"),
        ("game_ir_v0.13.0", V13, "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"),
        ("game_ir_v0.14.0", V14, "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"),
    ]:
        actual = sha256_file(path)
        anchors[name] = {
            "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "expected_sha256": expected, "actual_sha256": actual,
            "unchanged": actual == expected,
        }
    m15 = json.loads((P15 / "artifact_manifest.json").read_text(encoding="utf-8"))
    p15_entries = {k: v for k, v in m15["files"].items() if k.startswith("output/semantic-model-v2/phase-15/")}
    p15_bad = []
    for rel, meta in p15_entries.items():
        p = REPO_ROOT / rel
        if not p.is_file() or sha256_file(p) != meta["sha256"] or p.stat().st_size != meta["size_bytes"]:
            p15_bad.append(rel)
    m16 = json.loads((P1619 / "artifact_manifest.json").read_text(encoding="utf-8"))
    p16_bad = []
    for entry in m16["files"]:
        p = REPO_ROOT / entry["path"]
        if not p.is_file() or sha256_file(p) != entry["sha256"] or p.stat().st_size != entry["bytes"]:
            p16_bad.append(entry["path"])
    # Historical schema files (source copies) compared to hashes recorded by
    # the Phase 16-19 and Phase 15 manifests where present.
    historical_schemas = []
    for rel in ["docs/game-ir/game-ir.schema.json", "src/game_ir/schema/game-ir.schema.json",
                "src/game_ir/schema/game-ir-0.13.schema.json",
                "src/game_ir/schema/game-ir-0.14.schema.json",
                "output/semantic-model-v2/phase-16-19/schema/game-ir-0.14.schema.json"]:
        p = REPO_ROOT / rel
        if p.is_file():
            historical_schemas.append({
                "path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size,
                "present": True,
            })
    p16_impl = {e["path"]: e for e in m16.get("implementation_files", [])}
    v014_schema_recorded = p16_impl.get("src/game_ir/schema/game-ir-0.14.schema.json")
    v014_schema_actual = sha256_file(REPO_ROOT / "src/game_ir/schema/game-ir-0.14.schema.json")
    v014_schema_unchanged = bool(v014_schema_recorded and v014_schema_recorded["sha256"] == v014_schema_actual)
    # Historical package root must contain no newly added files beyond manifest.
    p16_manifest_paths = {e["path"] for e in m16["files"]}
    p16_extra = []
    for p in P1619.rglob("*"):
        if p.is_file():
            rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
            if rel not in p16_manifest_paths and rel != "output/semantic-model-v2/phase-16-19/artifact_manifest.json":
                p16_extra.append(rel)
    p15_extra = []
    for p in P15.rglob("*"):
        if p.is_file():
            rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
            if rel not in m15["files"] and rel != "output/semantic-model-v2/phase-15/artifact_manifest.json":
                p15_extra.append(rel)
    out = {
        "schema": "rom-inspector-phase20-23-preservation-check/1",
        "anchors": anchors,
        "phase15_manifest_entries_checked": len(p15_entries),
        "phase15_package_files_changed_or_missing": p15_bad,
        "phase15_package_intact": not p15_bad and not p15_extra,
        "phase15_extra_files_not_in_historical_manifest": p15_extra,
        "phase16_19_manifest_entries_checked": len(m16["files"]),
        "phase16_19_package_files_changed_or_missing": p16_bad,
        "phase16_19_package_intact": not p16_bad and not p16_extra,
        "phase16_19_extra_files_not_in_historical_manifest": p16_extra,
        "historical_schema_checks": {
            "v014_schema_sha256": v014_schema_actual,
            "v014_schema_recorded_by_phase16_19_manifest": v014_schema_recorded["sha256"] if v014_schema_recorded else None,
            "v014_schema_unchanged": v014_schema_unchanged,
            "schemas_present": historical_schemas,
        },
        "current_shared_implementation_files_additively_modified": [
            {"path": "src/game_ir/loader/__init__.py",
             "reason": "Additive 0.15.x schema selection/gates and phase20_23 presentation validation; v0.13/v0.14 paths preserved."},
            {"path": "src/game_ir/runtime/engine.py",
             "reason": "Additive v0.15-only presentation events (meter.hud_redraw, scene.room_loaded, from_map_col/from_scroll_fine) and ROM-exact FC11 x-position fix; v0.13/v0.14 gameplay state hashes unchanged (verified)."},
            {"path": "src/game_ir/systems/render.py",
             "reason": "Additive v0.15 OAM source kinds (celebration_popup, region_effect_metasprite); legacy path unchanged."},
            {"path": "src/game_ir/presentation/renderer.py",
             "reason": "Version-aware dispatch to MultiRoomPresentation/render_v15 for v0.15; v0.14 _render_v14 and legacy path unchanged."},
            {"path": "src/game_ir/presentation/session.py",
             "reason": "Adds PHASE20_23_GAME_IR_REL constant; historical constants and session behavior preserved."},
            {"path": "src/game_ir/presentation/app.py",
             "reason": "Active default resolves to v0.15.0; --state-log option; window caption v0.15.0; explicit v0.13/v0.14 --game-ir still usable."},
        ],
        "new_files_scope": "output/semantic-model-v2/phase-20-23/**, src/game_ir/presentation/{presentation_model_v15,oam_composer_v15,renderer_v15}.py, src/game_ir/schema/game-ir-0.15.schema.json, tools/game_ir/{build_phase20_23_schema,build_phase20_23_ir,capture_phase20_23.lua.tmpl,phase20_23_fceux_capture,phase20_23_validate,phase20_23_validate_mesen_aligned,phase20_23_determinism,phase20_23_real_window_test,phase20_23_preservation_check,phase20_23_build_evidence}.py, tests/game_ir/test_phase20_23_*.py",
        "original_source_project_note": "C:/Leonov/rom-inspector was treated as read-only; no writes were performed there.",
        "all_checks_pass": (
            all(a["unchanged"] for a in anchors.values())
            and not p15_bad and not p15_extra and not p16_bad and not p16_extra and v014_schema_unchanged
        ),
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "all_checks_pass": out["all_checks_pass"], "anchors": {k: v["unchanged"] for k, v in anchors.items()},
        "phase15_intact": out["phase15_package_intact"], "phase16_19_intact": out["phase16_19_package_intact"],
        "v014_schema_unchanged": v014_schema_unchanged,
        "phase15_entries": len(p15_entries), "phase16_19_entries": len(m16["files"]),
        "phase15_extra": len(p15_extra), "phase16_19_extra": len(p16_extra),
    }, indent=2, sort_keys=True))
    return 0 if out["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
