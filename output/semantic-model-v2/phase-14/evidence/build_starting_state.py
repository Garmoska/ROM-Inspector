"""Phase 14 Stage 0 starting-state manifest builder (read-only w.r.t. all pre-existing files).

Walks the repository (excluding cache dirs and the Phase 14 output directory), hashes every
pre-Phase-14 file, classifies each file by artifact generation, recalculates the Phase 13A
preservation baseline status, and writes:

    output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json

Run from the repository root:
    python output/semantic-model-v2/phase-14/evidence/build_starting_state.py
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PHASE14_DIR = "output/semantic-model-v2/phase-14"
PHASE13A_BASELINE = "output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json"
PHASE13A_BASELINE_SHA = "08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5"
OUT = ROOT / PHASE14_DIR / "evidence" / "phase14_starting_state.sha256.json"
ROM_PATH = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
EXCLUDE_DIRS = {".pytest_cache", "__pycache__", ".git"}

SHARED_FILES = (
    "src/game_ir/schema/game-ir.schema.json",
    "docs/game-ir/game-ir.schema.json",
    "src/game_ir/loader/__init__.py",
    "src/game_ir/runtime/engine.py",
)

PHASE13A_TOOLS = {
    "tools/game_ir/build_phase13a_evidence.py",
    "tools/game_ir/build_phase13a_knowledge.py",
    "tools/game_ir/phase13a_knowledge_data.py",
    "tools/game_ir/validate_phase13a.py",
    "tools/game_ir/run_phase13a_quality_gates.py",
}
PHASE13_DRAFT_TOOLS = {
    "tools/game_ir/build_phase13.py",
    "tools/game_ir/build_phase13_evidence.py",
    "tools/game_ir/capture_phase13.lua.tmpl",
    "tools/game_ir/extract_phase13_assets.py",
    "tools/game_ir/patch_schema_13.py",
    "tools/game_ir/run_phase13_reference_capture.py",
}
PHASE13_STATIC_TOOLS = {
    "tools/game_ir/build_phase13_static.py",
    "tools/game_ir/capture_phase13_static.lua.tmpl",
    "tools/game_ir/run_phase13_static_capture.py",
    "tools/game_ir/verify_phase13_static.py",
}
PHASE13_STATIC_SRC = {
    "src/rom_inspector/phase13_analysis.py",
    "src/rom_inspector/room_extraction.py",
    "src/rom_inspector/room_render_static.py",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generation_of(rel: str) -> str:
    if (rel.startswith("output/semantic-model-v2/phase-13a/") or rel.startswith("docs/phase-13a/")
            or rel in PHASE13A_TOOLS or rel.startswith("tests/game_ir/test_phase13a_")):
        return "phase13a_accepted"
    if (rel.startswith("output/semantic-model-v2/phase-13/") or rel.startswith("docs/phase-13/")
            or rel in PHASE13_DRAFT_TOOLS):
        return "phase13_draft"
    if (rel.startswith("output/semantic-model-v2/phase-13-static/") or rel in PHASE13_STATIC_TOOLS
            or rel in PHASE13_STATIC_SRC or rel == "tests/test_phase13_static.py"
            or rel == "PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md"):
        return "phase13_static_first"
    return "historical_baseline"


def main() -> None:
    baseline_path = ROOT / PHASE13A_BASELINE
    baseline_sha = sha(baseline_path)
    assert baseline_sha == PHASE13A_BASELINE_SHA, (baseline_sha, PHASE13A_BASELINE_SHA)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_files = baseline["files"]
    protected_prefixes = tuple(baseline["protected_prefixes"])

    # Recalculate Phase 13A baseline status (read-only).
    missing, changed = [], []
    for rel, info in baseline_files.items():
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
        else:
            h = sha(p)
            if h != info["sha256"]:
                changed.append({
                    "path": rel,
                    "baseline_sha256": info["sha256"],
                    "baseline_size": info["size"],
                    "current_sha256": h,
                    "current_size": p.stat().st_size,
                })
    changed.sort(key=lambda x: x["path"])
    assert missing == [], missing[:10]
    assert [c["path"] for c in changed] == sorted(SHARED_FILES), changed
    changed_by_path = {c["path"]: c for c in changed}

    # Walk all pre-Phase-14 files.
    files: dict[str, dict] = {}
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = sorted(d for d in dns if d not in EXCLUDE_DIRS)
        for fn in sorted(fns):
            p = Path(dp) / fn
            rel = p.relative_to(ROOT).as_posix()
            if rel.startswith(PHASE14_DIR + "/"):
                continue
            gen = generation_of(rel)
            in_baseline = rel in baseline_files
            if gen == "historical_baseline":
                assert in_baseline, f"unclassified pre-Phase-14 file: {rel}"
            else:
                assert not in_baseline, f"baseline file classified as new: {rel}"
            files[rel] = {
                "sha256": sha(p),
                "size": p.stat().st_size,
                "origin": "pre_phase14",
                "generation": gen,
                "protected": rel.startswith(protected_prefixes),
            }

    gen_counts = Counter(v["generation"] for v in files.values())
    assert gen_counts["phase13a_accepted"] == 49, gen_counts
    assert gen_counts["phase13_draft"] == 520, gen_counts
    assert gen_counts["phase13_static_first"] == 652, gen_counts
    assert gen_counts["historical_baseline"] == len(baseline_files) == 7351, gen_counts

    # Shared-file analysis with checkpoint evidence.
    checkpoint = json.loads(
        (ROOT / "output/semantic-model-v2/phase-13-static/evidence/protected_artifacts_check.json")
        .read_text(encoding="utf-8")
    )
    checkpoint_changed = {c["path"]: c for c in checkpoint["baseline_changed"]}
    shared_docs = {
        "src/game_ir/schema/game-ir.schema.json": (
            "Game IR JSON Schema (canonical source copy). Pre-existing Phase 13 draft edit: "
            "$id bumped to 0.13.0 and draft v0.13 definitions added by tools/game_ir/patch_schema_13.py "
            "(new t02_handler variants oscillating_bonus_object/wandering_hazard_object/"
            "horizontal_moving_platform/visited_bonus_pickup, item_use_rule hitbox_room_action, "
            "room_script_entry kinds region_decor_b1/bridge_animation/mine_cart_trigger/"
            "dynamite_blast_sequence/ambient_bank14_effect_befc/presentation_only/oam_priority_pass_alt/"
            "bank8_presentation/decor_animation/unmodeled_script_handler, new optional instruction fields). "
            "Byte-identical to docs/game-ir/game-ir.schema.json. Unapproved, untested draft; "
            "predates the Phase 13 static-first evidence."
        ),
        "docs/game-ir/game-ir.schema.json": (
            "Documentation copy of the Game IR JSON Schema. Byte-identical to "
            "src/game_ir/schema/game-ir.schema.json (hash c371d8ee7a28...). Same pre-existing Phase 13 "
            "draft edit as the canonical copy."
        ),
        "src/game_ir/loader/__init__.py": (
            "Game IR loader/validator. Pre-existing Phase 13 draft edit: supports 0.13.x version "
            "prefix and adds v0.13 feature gate requiring extensions.phase13/phase12/phase11 and "
            "audio.driver, plus semantic validation for the draft v0.13 handler/script kinds "
            "(stride checks, hitbox_room_action, region_decor_b1/bridge_animation/mine_cart_trigger/"
            "dynamite_blast_sequence). Draft v0.13 IR at output/semantic-model-v2/phase-13/vertical_slice/"
            "game_ir.json loads and validates with it (0 schema errors, 0 semantic errors)."
        ),
        "src/game_ir/runtime/engine.py": (
            "Game IR runtime engine. Pre-existing Phase 13 draft edit (+21,661 bytes): implements the "
            "draft v0.13 constructs (hitbox_room_action dispatch/queue note at line 838, "
            "oscillating_bonus_object, wandering_hazard_object, horizontal_moving_platform, "
            "visited_bonus_pickup, region_decor_b1, bridge_animation, mine_cart_trigger, "
            "dynamite_blast_sequence, ambient_bank14_effect_* including skip_negative_clamp, "
            "vertical_lift_object, pass-through presentation kinds). Unapproved, unverified draft; "
            "does not implement the Phase 13 static-first findings (no $B43F model, no OAM-cursor "
            "RNG law, no collision formula, no shared-scratch model)."
        ),
    }
    shared = []
    for rel in SHARED_FILES:
        p = ROOT / rel
        cur = sha(p)
        entry = {
            "path": rel,
            "baseline_sha256": changed_by_path[rel]["baseline_sha256"],
            "baseline_size": changed_by_path[rel]["baseline_size"],
            "current_sha256": cur,
            "current_size": p.stat().st_size,
            "mtime_utc": __import__("datetime").datetime.fromtimestamp(
                p.stat().st_mtime, __import__("datetime").timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "classification": "pre_existing_phase13_draft_edit",
            "role_in_current_tree": shared_docs[rel],
            "matches_phase13_static_report_checkpoint": (
                checkpoint_changed.get(rel, {}).get("current_sha256") == cur
            ),
            "checkpoint_evidence": [
                "PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md section 10.2 (hash and size)",
                "output/semantic-model-v2/phase-13-static/evidence/protected_artifacts_check.json "
                "(baseline_changed entry current_sha256/current_size)",
                "docs/phase-13/PHASE13_INTERIM_INVESTIGATION_REPORT.md (disclosure of the four "
                "modified shared files)",
            ],
            "unchanged_since_phase13_checkpoint": True,
        }
        assert entry["matches_phase13_static_report_checkpoint"], rel
        shared.append(entry)

    # Phase 13A determinism acceptance record check.
    repro = json.loads(
        (ROOT / "output/semantic-model-v2/phase-13a/verification/repro_manifest.json")
        .read_text(encoding="utf-8")
    )
    mismatched = []
    for rel, info in repro["deliverables"].items():
        if sha(ROOT / rel) != info["sha256"]:
            mismatched.append(rel)
    for name, info in repro["schemas"].items():
        rel = f"output/semantic-model-v2/phase-13a/schemas/{name}"
        if sha(ROOT / rel) != info["sha256"]:
            mismatched.append(rel)
    assert not mismatched, mismatched

    # Phase 14 files created so far (excluded from the starting state).
    phase14_files = []
    p14 = ROOT / PHASE14_DIR
    if p14.is_dir():
        for p in sorted(p14.rglob("*")):
            if p.is_file() and p != OUT:
                phase14_files.append(p.relative_to(ROOT).as_posix())

    by_generation: dict[str, list[str]] = {}
    for rel, info in files.items():
        by_generation.setdefault(info["generation"], []).append(rel)

    rom_path = ROOT / ROM_PATH
    rom_sha = sha(rom_path)
    assert rom_sha == ROM_SHA == baseline["rom"]["sha256"]

    manifest = {
        "schema": "rom-inspector-phase14-starting-state/1",
        "description": (
            "Phase 14 Stage 0 starting-state SHA-256 manifest. Captures the pre-Phase-14 state of "
            "the working directory as found at Stage 0 (including the four pre-existing Phase 13 "
            "draft shared-file edits and all pre-existing Phase 13/13A/static-first artifacts). "
            "Files under output/semantic-model-v2/phase-14/ are created during Phase 14 and are "
            "excluded from 'files'."
        ),
        "taken_utc": "2026-12-26",
        "scope": {
            "root": "c:/Leonov/rom-inspector",
            "excluded_dirs": sorted(EXCLUDE_DIRS),
            "excluded_prefixes": [PHASE14_DIR + "/"],
            "origin_rule": "every entry in 'files' has origin=pre_phase14; Phase 14-created files are listed separately",
        },
        "rom": {
            "path": ROM_PATH,
            "sha256": rom_sha,
            "size": rom_path.stat().st_size,
            "expected_sha256": ROM_SHA,
            "matches_expected": True,
            "mapper": 71,
            "prg_16k_banks": 16,
            "chr_rom_8k_banks": 0,
        },
        "phase13a_baseline": {
            "path": PHASE13A_BASELINE,
            "sha256": baseline_sha,
            "expected_sha256": PHASE13A_BASELINE_SHA,
            "matches_expected": True,
            "file_count": baseline["file_count"],
            "protected_artifact_count": baseline["protected_artifact_count"],
            "protected_prefixes": list(protected_prefixes),
            "recalculated": {
                "present": len(baseline_files) - len(missing),
                "missing_count": len(missing),
                "missing": missing,
                "changed_count": len(changed),
                "changed": changed,
            },
        },
        "shared_file_differences": shared,
        "protection": {
            "protected_prefixes": list(protected_prefixes),
            "protected_file_count": baseline["protected_artifact_count"],
            "protected_files_byte_identical_to_phase13a_baseline": (
                baseline["protected_artifact_count"] - len(SHARED_FILES)
            ),
            "protected_files_differing": list(SHARED_FILES),
            "note": (
                "All four differing protected files are the pre-existing Phase 13 draft edits; "
                "they are preserved as found and are not restored. All other protected files and "
                "the ROM are byte-identical to the Phase 13A baseline."
            ),
        },
        "artifact_generations": {
            "historical_baseline": {
                "description": "Files present in the Phase 13A preservation baseline manifest (accepted historical project state, Phase 5-12 deliverables, docs, tools, tests, input).",
                "file_count": gen_counts["historical_baseline"],
                "protected_file_count": sum(
                    1 for v in files.values()
                    if v["generation"] == "historical_baseline" and v["protected"]
                ),
            },
            "phase13a_accepted": {
                "description": "Accepted Phase 13A addenda (pre-existing at Phase 14 start; byte-identical to phase-13a/verification/repro_manifest.json).",
                "file_count": gen_counts["phase13a_accepted"],
                "paths": sorted(by_generation.get("phase13a_accepted", [])),
                "repro_manifest_hash_check": "all 7 deliverables and 4 schemas match",
            },
            "phase13_draft": {
                "description": "Preserved, unapproved Phase 13 draft artifacts (output, tools, docs/phase-13 interim report). Pre-existing at Phase 14 start; untouched.",
                "file_count": gen_counts["phase13_draft"],
                "paths": sorted(by_generation.get("phase13_draft", [])),
            },
            "phase13_static_first": {
                "description": "Verified Phase 13 static-first artifacts (output/semantic-model-v2/phase-13-static/ 643 files = 642 listed in artifact_manifest.json + the manifest itself, 4 tools, 3 src modules, 1 test, 1 root report). Pre-existing at Phase 14 start; untouched.",
                "file_count": gen_counts["phase13_static_first"],
                "paths": sorted(by_generation.get("phase13_static_first", [])),
            },
        },
        "file_count": len(files),
        "files": dict(sorted(files.items())),
        "phase14_created_files_excluded_from_starting_state": phase14_files,
        "generated_by": "output/semantic-model-v2/phase-14/evidence/build_starting_state.py",
    }
    OUT.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT).as_posix())
    print("manifest sha256", sha(OUT))
    print("files", len(files), "generations", dict(gen_counts))
    print("baseline changed", len(changed), "missing", len(missing))


if __name__ == "__main__":
    main()
