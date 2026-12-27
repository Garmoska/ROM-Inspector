"""Phase 13A -- quality gate runner (QG1..QG8).

Usage (from repository root):
    python tools/game_ir/run_phase13a_quality_gates.py [--skip-pytest] [--skip-determinism]

Writes:
    output/semantic-model-v2/phase-13a/quality-gates/QG-01.json .. QG-08.json
    output/semantic-model-v2/phase-13a/quality-gates/phase13a_quality_gates.json
    output/semantic-model-v2/phase-13a/verification/preservation_report.json
    output/semantic-model-v2/phase-13a/verification/repro_manifest.json
    output/semantic-model-v2/phase-13a/verification/pytest_results.xml
    output/semantic-model-v2/phase-13a/verification/test_results.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P13 = ROOT / "output" / "semantic-model-v2" / "phase-13a"
EVID = P13 / "evidence"
QG_DIR = P13 / "quality-gates"
VER = P13 / "verification"
DOCS = ROOT / "docs" / "phase-13a"
ROM_PATH = ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
EXPECTED_ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"

DELIVERABLES = [
    "docs/phase-13a/GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json",
    "docs/phase-13a/GAMEPLAY_KNOWLEDGE_CATALOG.json",
    "docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json",
    "docs/phase-13a/GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json",
    "docs/phase-13a/GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md",
    "docs/phase-13a/GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md",
    "docs/phase-13a/PHASE13A_HOLISTIC_REPORT.md",
]

ALLOWED_NEW_PREFIXES = (
    "output/semantic-model-v2/phase-13a/",
    "docs/phase-13a/",
)
ALLOWED_NEW_FILES = {
    "tools/game_ir/build_phase13a_evidence.py",
    "tools/game_ir/build_phase13a_knowledge.py",
    "tools/game_ir/phase13a_knowledge_data.py",
    "tools/game_ir/validate_phase13a.py",
    "tools/game_ir/run_phase13a_quality_gates.py",
}
ALLOWED_NEW_PREFIX_FILES = ("tests/game_ir/test_phase13a_",)
EXCLUDE_DIRS = {".pytest_cache", "__pycache__", ".git"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_cmd(cmd: list[str], log_path: Path | None = None) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("$ " + " ".join(cmd) + "\n\n" + proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    return proc.returncode, proc.stdout + proc.stderr


def qg1_preservation(pytest_results: dict | None) -> dict:
    baseline = load(P13 / "preservation_baseline.sha256.json")
    rom_sha = sha(ROM_PATH)
    changed, missing, protected_changed, protected_missing = [], [], [], []
    unchanged = 0
    protected_prefixes = tuple(baseline["protected_prefixes"])
    for rel, info in baseline["files"].items():
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            if rel.startswith(protected_prefixes):
                protected_missing.append(rel)
            continue
        h = sha(p)
        if h != info["sha256"]:
            changed.append({"path": rel, "previous_sha256": info["sha256"], "new_sha256": h})
            if rel.startswith(protected_prefixes):
                protected_changed.append(rel)
        else:
            unchanged += 1
    new_files = []
    disallowed_new = []
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in EXCLUDE_DIRS]
        for fn in fns:
            p = Path(dp) / fn
            rel = p.relative_to(ROOT).as_posix()
            if rel in baseline["files"]:
                continue
            new_files.append(rel)
            if rel.startswith(ALLOWED_NEW_PREFIXES) or rel in ALLOWED_NEW_FILES or rel.startswith(ALLOWED_NEW_PREFIX_FILES):
                continue
            disallowed_new.append(rel)
    protected_total = sum(1 for k in baseline["files"] if k.startswith(protected_prefixes))
    ok = (rom_sha == EXPECTED_ROM_SHA == baseline["rom"]["sha256"]
          and not changed and not missing and not protected_changed and not protected_missing
          and not disallowed_new
          and pytest_results is not None and pytest_results.get("failed", 1) == 0 and pytest_results.get("errors", 1) == 0)
    detail = {
        "rom_sha256_unchanged": rom_sha == EXPECTED_ROM_SHA == baseline["rom"]["sha256"],
        "baseline_files": baseline["file_count"],
        "baseline_unchanged": unchanged,
        "baseline_changed": changed,
        "baseline_missing": missing[:20],
        "protected_total": protected_total,
        "protected_unchanged": not protected_changed and not protected_missing,
        "deleted_protected": protected_missing,
        "new_files_count": len(new_files),
        "new_files_by_scope": _count_prefixes(new_files),
        "disallowed_new_files": disallowed_new[:20],
        "pytest": pytest_results,
    }
    report = {
        "schema": "rom-inspector-phase13a-preservation-report/1",
        "baseline": {"path": "output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json",
                     "sha256": sha(P13 / "preservation_baseline.sha256.json"),
                     "file_count": baseline["file_count"], "protected_artifact_count": protected_total},
        "result": "PASS" if ok else "FAIL",
        "shared_modifications": changed,
        "historical_outputs_rewritten": False,
        **detail,
    }
    write(VER / "preservation_report.json", report)
    return {"id": "QG1", "title": "Preservation", "status": "PASS" if ok else "FAIL",
            "evidence": ["verification/preservation_report.json"],
            "summary": f"ROM unchanged; baseline {baseline['file_count']} files: {unchanged} unchanged, {len(changed)} changed, {len(missing)} missing; protected unchanged={not protected_changed and not protected_missing}; new files {len(new_files)} all additive; pytest {pytest_results}" if pytest_results else "pytest skipped",
            "detail": detail}


def _count_prefixes(files):
    out: dict[str, int] = {}
    for f in files:
        if f.startswith("output/semantic-model-v2/phase-13a/"):
            k = "output/semantic-model-v2/phase-13a"
        elif f.startswith("docs/phase-13a/"):
            k = "docs/phase-13a"
        elif f.startswith("tests/game_ir/"):
            k = "tests/game_ir"
        elif f.startswith("tools/game_ir/"):
            k = "tools/game_ir"
        else:
            k = "other"
        out[k] = out.get(k, 0) + 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-pytest", action="store_true")
    ap.add_argument("--skip-determinism", action="store_true")
    args = ap.parse_args()
    QG_DIR.mkdir(parents=True, exist_ok=True)
    VER.mkdir(parents=True, exist_ok=True)

    gates: list[dict] = []

    # ---- pytest (needed by QG1) ----
    pytest_results = None
    if not args.skip_pytest:
        junit = VER / "pytest_results.xml"
        rc, out = run_cmd([sys.executable, "-m", "pytest", "-q", "--junitxml=" + str(junit)], QG_DIR / "qg1_pytest.log")
        summary_line = [l for l in out.splitlines() if " passed" in l or " failed" in l or "error" in l.lower()]
        # parse junit xml for counts
        import xml.etree.ElementTree as ET
        passed = failed = errors = skipped = 0
        if junit.is_file():
            root = ET.parse(junit).getroot()
            suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
            for s in suites:
                passed += int(s.attrib.get("tests", 0)) - int(s.attrib.get("failures", 0)) - int(s.attrib.get("errors", 0)) - int(s.attrib.get("skipped", 0))
                failed += int(s.attrib.get("failures", 0))
                errors += int(s.attrib.get("errors", 0))
                skipped += int(s.attrib.get("skipped", 0))
        pytest_results = {"returncode": rc, "passed": passed, "failed": failed, "errors": errors, "skipped": skipped,
                          "summary": (summary_line[-1] if summary_line else "")[:300]}
        write(VER / "test_results.json", pytest_results)

    gates.append(qg1_preservation(pytest_results))

    validation = load(QG_DIR / "validation_report.json") if (QG_DIR / "validation_report.json").is_file() else None
    if validation is None:
        rc, out = run_cmd([sys.executable, "tools/game_ir/validate_phase13a.py"])
        validation = load(QG_DIR / "validation_report.json")
    v_by_name = {c["check"]: c["ok"] for c in validation["checks"]}

    catalog = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    crosswalk = load(DOCS / "GAMEPLAY_REGION_ROOM_CROSSWALK.json")
    quest_graph = load(DOCS / "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json")
    registry = load(DOCS / "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json")
    ed = load(EVID / "edition_verification.json")
    secrets = load(EVID / "rom_hidden_secret_table.json")

    # ---- QG2 edition correctness ----
    ind = {x["indicator_id"]: x for x in ed["indicators"]}
    qg2_ok = (ed["target_edition"] == "NES_ALADDIN_1993" and ed["overall_confidence"] == "high"
              and all(k in ind for k in ("ED-01", "ED-02", "ED-03", "ED-04", "ED-05", "ED-06", "ED-07"))
              and ind["ED-07"]["evidence_status"] == "UNRESOLVED"
              and all(x["supports_edition"] == "NES_ALADDIN_1993" for k, x in ind.items() if k != "ED-07")
              and v_by_name.get("target_edition_aladdin_catalog", False)
              and v_by_name.get("edition_differences_keep_gold_and_aladdin_separate", False))
    gates.append({"id": "QG2", "title": "Edition correctness", "status": "PASS" if qg2_ok else "FAIL",
                  "evidence": ["evidence/edition_verification.json", "GAMEPLAY_KNOWLEDGE_CATALOG.json#edition_differences"],
                  "summary": f"Target {ed['target_edition']} confidence {ed['overall_confidence']}; Aladdin-supporting indicators {len(ed['indicators_summary']['supporting_aladdin_static'])}; unresolved {ed['indicators_summary']['unresolved_non_discriminating']}; gold-only claims kept edition-scoped",
                  "detail": {"indicators": [{"id": x["indicator_id"], "name": x["name"], "status": x["evidence_status"], "supports": x["supports_edition"], "confidence": x["confidence"]} for x in ed["indicators"]]}})

    # ---- QG3 source provenance ----
    ca = load(EVID / "claims_audit.json")
    qg3_ok = (validation["result"] == "PASS" and ca["claims_missing_source"] == []
              and v_by_name.get("external_claims_not_promoted", False)
              and v_by_name.get("strong_claims_cite_internal_sources_only", False)
              and v_by_name.get("guide_claims_have_edition_scope", False)
              and v_by_name.get("claims_have_source_url", False) and v_by_name.get("claims_have_source_section", False))
    gates.append({"id": "QG3", "title": "Source provenance", "status": "PASS" if qg3_ok else "FAIL",
                  "evidence": ["quality-gates/validation_report.json", "evidence/claims_audit.json", "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json"],
                  "summary": f"{ca['claims_total']} claims; by status {ca['claims_by_evidence_status']}; no external guide claim promoted; claims missing source: {len(ca['claims_missing_source'])}",
                  "detail": {"claims_by_source": ca["claims_by_source"], "differentially_verified_claims": ca["differentially_verified_claims"]}})

    # ---- QG4 room crosswalk ----
    cov = crosswalk["coverage"]
    qg4_ok = (cov["normal_rooms_total"] == 50 and cov["rooms_in_crosswalk"] == 50
              and cov["rooms_mapped_to_exactly_one_region"] == 50
              and v_by_name.get("crosswalk_rooms_50_unique", False)
              and v_by_name.get("crosswalk_every_region_has_rationale_and_confidence", False)
              and v_by_name.get("crosswalk_unresolved_regions_explicit", False)
              and v_by_name.get("crosswalk_all_50_rooms_assigned_once", False)
              and v_by_name.get("crosswalk_mapping_sets_consistent_and_in_range", False))
    gates.append({"id": "QG4", "title": "Room crosswalk", "status": "PASS" if qg4_ok else "FAIL",
                  "evidence": ["GAMEPLAY_REGION_ROOM_CROSSWALK.json#coverage", "GAMEPLAY_REGION_ROOM_CROSSWALK.json#rooms"],
                  "summary": f"50/50 normal rooms in crosswalk with ROM description text ({cov['rooms_with_rom_description_text']}/50); 14 regions: mapped={cov['regions_mapped']}, ambiguous={cov['regions_ambiguous']}, unresolved={cov['regions_unresolved']}; every mapping has rationale + confidence",
                  "detail": {"coverage": cov}})

    # ---- QG5 item catalogue ----
    items = catalog["items"]
    cow = next(i for i in items if i["name"] == "Incredibly small pygmy cow")
    trampet = next(i for i in items if i["name"] == "Gymnast's bouncy trampet")
    rope = next(i for i in items if i["name"] == "Long length of tough rope")
    qg5_ok = (len(items) == 53 and catalog["counts"]["rom_item_texts_matched_to_guide_items"] == 53
              and catalog["counts"]["t13_records_with_resolved_item_text"] == 64
              and v_by_name.get("every_guide_item_has_location_claim", False)
              and v_by_name.get("every_guide_item_has_purpose_claim", False)
              and v_by_name.get("every_guide_item_matched_to_rom_text", False)
              and v_by_name.get("every_guide_item_has_static_placement", False)
              and v_by_name.get("pygmy_cow_use_preserved_unknown", False)
              and "no known use" in cow["guide"]["purpose_text"].lower()
              and "no other use" in trampet["guide"]["purpose_text"].lower()
              and "reusable" in rope["guide"]["purpose_text"].lower()
              and v_by_name.get("gold_only_claims_scoped_and_guide_reported", False))
    gates.append({"id": "QG5", "title": "Item catalogue", "status": "PASS" if qg5_ok else "FAIL",
                  "evidence": ["GAMEPLAY_KNOWLEDGE_CATALOG.json#items", "output/semantic-model-v2/phase-13a/evidence/rom_item_text_table.json", "output/semantic-model-v2/phase-13a/evidence/rom_t13_item_records.json"],
                  "summary": f"53/53 guide items normalized and matched to ROM item text records; 64/64 T13 records item-text pointer resolved; edition-specific salt/recipe locations kept as separate gold/Aladdin claims; unknown uses preserved (pygmy cow, trampet); rope reusability preserved as guide claim",
                  "detail": {"guide_items": len(items), "location_agreement_counts": catalog["counts"]["items_location_agreement_counts"], "rom_only_items": len(catalog["rom_only_items"])}})

    # ---- QG6 quest graph ----
    qg6_ok = (v_by_name.get("quest_count_12", False) and v_by_name.get("quest_ids_unique", False)
              and v_by_name.get("quest_edge_ids_unique", False) and v_by_name.get("quest_edges_have_required_fields", False)
              and v_by_name.get("quest_required_items_resolve", False) and v_by_name.get("quest_edges_remain_guide_reported", False)
              and v_by_name.get("quest_summary_consistent", False) and v_by_name.get("quest_conflicts_register_present", False)
              and quest_graph["summary"]["edges_with_runtime_evidence"] == 0)
    gates.append({"id": "QG6", "title": "Quest graph", "status": "PASS" if qg6_ok else "FAIL",
                  "evidence": ["GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json"],
                  "summary": f"{quest_graph['summary']['quest_count']} quest chains, {quest_graph['summary']['edge_count']} edges; all GUIDE_REPORTED; required item/trigger/consumption/state/reward/transition fields present; consumption 'not_specified_by_source' on {quest_graph['summary']['edges_with_not_specified_consumption']} edges; conflicts register {len(quest_graph['conflicts_register'])}",
                  "detail": quest_graph["summary"]})

    # ---- QG7 world graph reconciliation ----
    wgr = crosswalk["world_graph_reconciliation"]
    wgs = wgr["summary"]
    qg7_ok = (wgs["world_graph_edges_matching_static"] == wgs["world_graph_edges_total"] == 15
              and wgs["world_graph_edges_without_static_counterpart"] == 0
              and wgs["conflicts_between_world_graph_and_static"] == len(wgr["conflicts"]) == 0
              and wgs["static_exit_list_transitions_missing_from_world_graph"] > 0
              and v_by_name.get("world_graph_no_promotions", False)
              and v_by_name.get("world_graph_missing_edges_listed", False)
              and v_by_name.get("world_graph_duplicates_identified", False))
    gates.append({"id": "QG7", "title": "World Graph reconciliation", "status": "PASS" if qg7_ok else "FAIL",
                  "evidence": ["GAMEPLAY_REGION_ROOM_CROSSWALK.json#world_graph_reconciliation", "output/semantic-model-v2/phase-13a/evidence/world_graph_reconciliation.json"],
                  "summary": f"15/15 world-graph edges match static transitions (13 distinct; 2 duplicate pairs for scripted records 6/14); 0 conflicts; missing from world graph: {wgs['static_exit_list_transitions_missing_from_world_graph']} exit-list + {wgs['static_scripted_transitions_missing_from_world_graph']} scripted transitions; no edge promoted to runtime-observed",
                  "detail": wgs})

    # ---- QG8 reproducibility ----
    deliverables_present = {d: (ROOT / d).is_file() for d in DELIVERABLES}
    det_ok = True
    det_detail = {"skipped": bool(args.skip_determinism)}
    if not args.skip_determinism:
        tracked = [
            "docs/phase-13a/GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json",
            "docs/phase-13a/GAMEPLAY_KNOWLEDGE_CATALOG.json",
            "docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json",
            "docs/phase-13a/GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json",
            "docs/phase-13a/GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md",
            "docs/phase-13a/GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md",
            "output/semantic-model-v2/phase-13a/evidence/rom_identity.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_item_text_table.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_t13_item_records.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_room_descriptions.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_hidden_secret_table.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_exit_graph.json",
            "output/semantic-model-v2/phase-13a/evidence/edition_verification.json",
            "output/semantic-model-v2/phase-13a/evidence/world_graph_reconciliation.json",
            "output/semantic-model-v2/phase-13a/evidence/claims_audit.json",
            "output/semantic-model-v2/phase-13a/evidence/rom_evidence_manifest.json",
        ]
        before = {t: sha(ROOT / t) for t in tracked if (ROOT / t).is_file()}
        rc1, _ = run_cmd([sys.executable, "tools/game_ir/build_phase13a_evidence.py"], QG_DIR / "qg8_build_evidence.log")
        rc2, _ = run_cmd([sys.executable, "tools/game_ir/build_phase13a_knowledge.py"], QG_DIR / "qg8_build_knowledge.log")
        after = {t: sha(ROOT / t) for t in tracked if (ROOT / t).is_file()}
        rc3, _ = run_cmd([sys.executable, "tools/game_ir/validate_phase13a.py"], QG_DIR / "qg8_validate.log")
        det_ok = (rc1 == 0 and rc2 == 0 and rc3 == 0 and before == after)
        det_detail.update({"rebuild_returncodes": [rc1, rc2, rc3], "byte_identical": before == after,
                           "files_compared": len(before),
                           "changed": [k for k in before if before.get(k) != after.get(k)]})
    repro = {
        "schema": "rom-inspector-phase13a-repro-manifest/1",
        "phase": "13A",
        "commands": [
            "python tools/game_ir/build_phase13a_evidence.py",
            "python tools/game_ir/build_phase13a_knowledge.py",
            "python tools/game_ir/validate_phase13a.py",
            "python tools/game_ir/run_phase13a_quality_gates.py",
        ],
        "deliverables": {d: {"sha256": sha(ROOT / d), "size": (ROOT / d).stat().st_size} for d in DELIVERABLES if (ROOT / d).is_file()},
        "schemas": {p.name: {"sha256": sha(p), "size": p.stat().st_size} for p in sorted((P13 / "schemas").glob("*.json"))},
    }
    write(VER / "repro_manifest.json", repro)
    qg8_ok = all(deliverables_present.values()) and det_ok and validation["result"] == "PASS"
    gates.append({"id": "QG8", "title": "Reproducibility", "status": "PASS" if qg8_ok else "FAIL",
                  "evidence": ["verification/repro_manifest.json", "quality-gates/validation_report.json"],
                  "summary": f"Schemas validate ({validation['checks_passed']}/{validation['checks_total']} checks); deterministic rebuild byte-identical={det_detail.get('byte_identical')}; deliverables present {sum(deliverables_present.values())}/{len(deliverables_present)}; commands documented in report + repro_manifest",
                  "detail": {"deliverables_present": deliverables_present, "determinism": det_detail}})

    for g in gates:
        num = int(g["id"][2:])
        write(QG_DIR / f"QG-{num:02d}.json", g)

    overall = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    summary = {
        "schema": "rom-inspector-phase13a-quality-gates/1",
        "phase": "13A",
        "overall_result": overall,
        "gates_total": len(gates),
        "gates_passed": sum(1 for g in gates if g["status"] == "PASS"),
        "gates": [{k: g[k] for k in ("id", "title", "status", "summary", "evidence")} for g in gates],
    }
    write(QG_DIR / "phase13a_quality_gates.json", summary)
    print(f"quality gates: {overall} ({summary['gates_passed']}/{summary['gates_total']} PASS)")
    for g in gates:
        print(f"  {g['id']} {g['title']}: {g['status']} — {g['summary'][:160]}")
    if overall != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
