"""Phase 13A -- schema + referential-integrity validation of the knowledge datasets.

Usage (from repository root):
    python tools/game_ir/validate_phase13a.py [--out PATH]

Writes output/semantic-model-v2/phase-13a/quality-gates/validation_report.json
and exits non-zero if any check fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "phase-13a"
SCHEMAS = ROOT / "output" / "semantic-model-v2" / "phase-13a" / "schemas"
EVID = ROOT / "output" / "semantic-model-v2" / "phase-13a" / "evidence"
DEFAULT_OUT = ROOT / "output" / "semantic-model-v2" / "phase-13a" / "quality-gates" / "validation_report.json"

STATUSES = {"GUIDE_REPORTED", "MAP_REFERENCE", "STATICALLY_CONFIRMED", "RUNTIME_OBSERVED", "IR_IMPLEMENTED", "DIFFERENTIALLY_VERIFIED", "CONFLICTING_EVIDENCE"}
SCOPES = {"NES_GOLD_1991", "NES_ALADDIN_1993", "NES_BOTH_EDITIONS", "UNSPECIFIED"}
EXPECTED_ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"

PAIRS = [
    ("source_registry.schema.json", "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json", "registry"),
    ("knowledge_catalog.schema.json", "GAMEPLAY_KNOWLEDGE_CATALOG.json", "catalog"),
    ("region_room_crosswalk.schema.json", "GAMEPLAY_REGION_ROOM_CROSSWALK.json", "crosswalk"),
    ("quest_dependency_graph.schema.json", "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json", "quest_graph"),
]


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    import jsonschema  # local import so --help works without the dependency
    from jsonschema import Draft202012Validator

    failures: list[str] = []
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        if not ok:
            failures.append(f"{name}: {detail}")

    docs = {}
    for schema_name, doc_name, key in PAIRS:
        schema = load(SCHEMAS / schema_name)
        doc = load(DOCS / doc_name)
        docs[key] = doc
        errs = sorted(Draft202012Validator(schema).iter_errors(doc), key=lambda e: list(e.path))
        detail = "; ".join(f"{'/'.join(map(str, e.path))}: {e.message}" for e in errs[:5])
        check(f"schema_valid:{doc_name}", len(errs) == 0, detail or f"0 errors (strict Draft 2020-12)")

    registry, catalog, crosswalk, qg = docs["registry"], docs["catalog"], docs["crosswalk"], docs["quest_graph"]

    # ---- source ids ----
    ext_ids = {s["source_id"] for s in registry["sources"]}
    int_ids = {s["source_id"] for s in registry["internal_evidence_sources"]}
    all_src = ext_ids | int_ids
    check("registry_source_ids_unique", len(ext_ids) == len(registry["sources"]) and len(int_ids) == len(registry["internal_evidence_sources"]))
    check("registry_has_primary_kgifford", "KGifford-GameFAQs-1998" in ext_ids)
    check("registry_has_yolkfolk", "Yolkfolk-GameArchive" in ext_ids)
    check("registry_has_gold_comparative", "rcarter2-Vizzed-2013" in ext_ids)

    # ---- claims ----
    claims = catalog["claim_index"]
    cids = [c["claim_id"] for c in claims]
    check("claim_ids_unique", len(cids) == len(set(cids)), f"{len(cids)} claims")
    check("claims_total_matches_counts", catalog["counts"]["claims_total"] == len(claims), f"{catalog['counts']['claims_total']} vs {len(claims)}")
    bad_src = [c["claim_id"] for c in claims if c["source_id"] not in all_src]
    check("claim_sources_registered", not bad_src, str(bad_src[:5]))
    bad_url = [c["claim_id"] for c in claims if not c.get("source_url")]
    check("claims_have_source_url", not bad_url, str(bad_url[:5]))
    bad_sec = [c["claim_id"] for c in claims if not c.get("source_section")]
    check("claims_have_source_section", not bad_sec, str(bad_sec[:5]))
    bad_status = [c["claim_id"] for c in claims if c["evidence_status"] not in STATUSES]
    check("claim_statuses_valid", not bad_status, str(bad_status[:5]))
    bad_scope = [c["claim_id"] for c in claims if not c["edition_scope"] or not set(c["edition_scope"]) <= SCOPES]
    check("claim_edition_scopes_valid", not bad_scope, str(bad_scope[:5]))
    ext_promoted = [c["claim_id"] for c in claims if c["source_id"] in ext_ids and c["evidence_status"] not in ("GUIDE_REPORTED", "MAP_REFERENCE", "CONFLICTING_EVIDENCE")]
    check("external_claims_not_promoted", not ext_promoted, str(ext_promoted[:5]))
    guide_claims_missing_scope = [c["claim_id"] for c in claims if c["evidence_status"] in ("GUIDE_REPORTED", "MAP_REFERENCE") and not c["edition_scope"]]
    check("guide_claims_have_edition_scope", not guide_claims_missing_scope, str(guide_claims_missing_scope[:5]))
    strong_claims = [c for c in claims if c["evidence_status"] in ("STATICALLY_CONFIRMED", "RUNTIME_OBSERVED", "IR_IMPLEMENTED", "DIFFERENTIALLY_VERIFIED")]
    strong_from_external = [c["claim_id"] for c in strong_claims if c["source_id"] not in int_ids]
    check("strong_claims_cite_internal_sources_only", not strong_from_external, str(strong_from_external[:5]))
    diff_claims = [c for c in claims if c["evidence_status"] == "DIFFERENTIALLY_VERIFIED"]
    check("differential_verified_claims_are_internal_and_few", len(diff_claims) > 0 and all(c["source_id"] in int_ids for c in diff_claims), f"{len(diff_claims)} claims")
    conflicts = [c for c in claims if c["evidence_status"] == "CONFLICTING_EVIDENCE"]
    check("conflicting_evidence_claims_present", len(conflicts) >= 3, f"{len(conflicts)} claims")

    # ---- items ----
    items = catalog["items"]
    rom_only = catalog["rom_only_items"]
    check("guide_item_count_53", len(items) == 53, str(len(items)))
    check("guide_item_ids_unique", len({i["knowledge_id"] for i in items}) == len(items))
    check("rom_only_item_count_1", len(rom_only) == 1)
    all_items = items + rom_only
    all_item_ids = {i["knowledge_id"] for i in all_items}
    missing_loc_claim = [i["knowledge_id"] for i in items if not any(c["claim_type"] == "location" for c in i["claims"])]
    check("every_guide_item_has_location_claim", not missing_loc_claim, str(missing_loc_claim[:5]))
    missing_purpose = [i["knowledge_id"] for i in items if not any(c["claim_type"] == "purpose" for c in i["claims"])]
    check("every_guide_item_has_purpose_claim", not missing_purpose, str(missing_purpose[:5]))
    no_guide_claim = [i["knowledge_id"] for i in items if not any(c["evidence_status"] == "GUIDE_REPORTED" for c in i["claims"])]
    check("every_guide_item_has_guide_reported_claim", not no_guide_claim, str(no_guide_claim[:5]))
    check("every_guide_item_matched_to_rom_text", all(i["rom_identity"]["t13_records"] for i in items), "all guide items have >=1 T13 placement record")
    check("every_guide_item_has_static_placement", all(i["reconciliation"]["location_known"] == "rom_static_room" for i in items))
    gold_only_claims = [c for c in claims if c["edition_scope"] == ["NES_GOLD_1991"]]
    check("gold_only_claims_scoped_and_guide_reported", len(gold_only_claims) > 0 and all(c["source_id"] in ext_ids for c in gold_only_claims), f"{len(gold_only_claims)} gold-only claims")
    wrench = next(i for i in items if i["name"] == "Solid metal wrench")
    check("wrench_is_aladdin_scoped", wrench["edition_scope"] == ["NES_ALADDIN_1993"], str(wrench["edition_scope"]))
    cow = next(i for i in items if i["name"] == "Incredibly small pygmy cow")
    check("pygmy_cow_use_preserved_unknown", "no known use" in cow["guide"]["purpose_text"].lower() and cow["reconciliation"]["use_naturally_observed"] is False)
    # ROM item-text index consistency
    rti = catalog["rom_item_text_index"]
    check("rom_item_text_index_55_unique", len(rti) == 55 and [x["text_index"] for x in rti] == list(range(55)))
    matched = [x for x in rti if x["matched_kind"] == "guide_item"]
    check("rom_item_texts_matched_53", len(matched) == 53, str(len(matched)))
    check("unmatched_item_text_only_nothing", [x["text_index"] for x in rti if x["matched_kind"] == "unmatched"] == [2])
    t13i = catalog["t13_record_index"]
    check("t13_index_64_unique", len(t13i) == 64 and [x["record_index"] for x in t13i] == list(range(64)))
    check("t13_claims_reference_known_items", all(x["claimed_knowledge_id"] is None or x["claimed_knowledge_id"] in all_item_ids for x in t13i))
    count_mismatch = catalog["counts"]["guide_items"] != len(items) or catalog["counts"]["t13_records_with_resolved_item_text"] != sum(1 for x in catalog["t13_record_index"] if x["item_text"] is not None)
    check("catalog_counts_consistent", not count_mismatch)

    # ---- edition ----
    ed = load(EVID / "edition_verification.json")
    check("target_edition_aladdin_catalog", catalog["target_edition"]["edition_id"] == "NES_ALADDIN_1993")
    check("target_edition_aladdin_evidence", ed["target_edition"] == "NES_ALADDIN_1993" and ed["overall_confidence"] == "high")
    ind_ids = {x["indicator_id"] for x in ed["indicators"]}
    check("edition_indicators_present", {"ED-01", "ED-02", "ED-03", "ED-04", "ED-05", "ED-06", "ED-07"} <= ind_ids, str(sorted(ind_ids)))
    check("edition_evidence_has_gold_expectations", all(x["expected_gold"] and x["expected_aladdin"] for x in ed["indicators"]))
    check("edition_evidence_has_ambiguity_fields", all("ambiguity" in x for x in ed["indicators"]))
    check("edition_verification_rom_sha", ed["rom_sha256"] == EXPECTED_ROM_SHA)
    gold_diff_scope_ok = all(
        any(set(c["edition_scope"]) == {"NES_GOLD_1991"} for c in d["claims"]) for d in catalog["edition_differences"])
    check("edition_differences_keep_gold_and_aladdin_separate", gold_diff_scope_ok)

    # ---- crosswalk ----
    regs = crosswalk["regions"]
    rooms = crosswalk["rooms"]
    check("crosswalk_regions_14", len(regs) == 14, str(len(regs)))
    check("crosswalk_rooms_50_unique", len(rooms) == 50 and [r["room_id"] for r in rooms] == list(range(50)))
    reg_ids = {r["region_id"] for r in regs}
    check("crosswalk_region_ids_unique", len(reg_ids) == 14)
    bad_room_region = [r["room_id"] for r in rooms if r["region_id"] not in reg_ids]
    check("crosswalk_rooms_region_ids_valid", not bad_room_region, str(bad_room_region[:5]))
    bad_cands = []
    for r in regs:
        cids_r = sorted(d["room_id"] for d in r["candidate_room_details"])
        if cids_r != sorted(r["candidate_rooms"]):
            bad_cands.append(r["region_id"])
        if any(not (0 <= x <= 49) for x in cids_r):
            bad_cands.append(r["region_id"] + ":range")
        if r["mapping_status"] == "mapped" and not r["rationale"]:
            bad_cands.append(r["region_id"] + ":rationale")
    check("crosswalk_mapping_sets_consistent_and_in_range", not bad_cands, str(bad_cands[:5]))
    mapped_rooms = sorted(x for r in regs for x in r["candidate_rooms"] if r["mapping_status"] == "mapped")
    check("crosswalk_all_50_rooms_assigned_once", mapped_rooms == list(range(50)), f"{len(mapped_rooms)} mapped room ids")
    mapped_regions_ok = all(r["confidence"] in ("high", "medium", "low", "none") and r["rationale"] for r in regs)
    check("crosswalk_every_region_has_rationale_and_confidence", mapped_regions_ok)
    unr = [r for r in regs if r["mapping_status"] == "unresolved"]
    check("crosswalk_unresolved_regions_explicit", len(unr) >= 1 and all(r["candidate_rooms"] == [] and r["unresolved_questions"] for r in unr), str([r["region_id"] for r in unr]))
    cov = crosswalk["coverage"]
    check("crosswalk_coverage_counts", cov["normal_rooms_total"] == 50 and cov["rooms_in_crosswalk"] == 50 and cov["regions_mapped"] == 11 and cov["regions_ambiguous"] == 1 and cov["regions_unresolved"] == 2, json.dumps(cov, sort_keys=True))
    check("crosswalk_all_rooms_have_rom_description", cov["rooms_with_rom_description_text"] == 50)

    # ---- world graph reconciliation ----
    wgr = crosswalk["world_graph_reconciliation"]
    wgs = wgr["summary"]
    check("world_graph_all_edges_match_static", wgs["world_graph_edges_matching_static"] == wgs["world_graph_edges_total"] == 15 and wgs["world_graph_edges_without_static_counterpart"] == 0)
    check("world_graph_duplicates_identified", wgs["duplicate_world_graph_edges_for_same_static_record"] == 2 and len(wgr["duplicates"]) == 2)
    check("world_graph_no_promotions", wgr["promotion_rule"].startswith("No edge was added") and all(x["promoted"] is False for x in wgr["externally_informed_connections_not_in_world_graph"]))
    check("world_graph_conflicts_recorded", isinstance(wgr["conflicts"], list) and wgs["conflicts_between_world_graph_and_static"] == len(wgr["conflicts"]))
    check("world_graph_missing_edges_listed", len(wgr["static_edges_missing_from_world_graph"]["exit_list"]) == wgs["static_exit_list_transitions_missing_from_world_graph"] and len(wgr["static_edges_missing_from_world_graph"]["scripted_transitions"]) == wgs["static_scripted_transitions_missing_from_world_graph"])

    # ---- quest graph ----
    quests = qg["quests"]
    check("quest_count_12", len(quests) == 12, str(len(quests)))
    check("quest_ids_unique", len({q["quest_id"] for q in quests}) == len(quests))
    edge_ids = [e["edge_id"] for q in quests for e in q["edges"]]
    check("quest_edge_ids_unique", len(edge_ids) == len(set(edge_ids)))
    edge_required = {"edge_id", "required_item", "trigger_condition", "item_consumption_or_persistence", "resulting_world_state_change", "reward", "transition", "source_id", "source_url", "source_section", "edition_scope", "evidence_status", "rom_evidence", "notes", "unresolved"}
    bad_edges = [e["edge_id"] for q in quests for e in q["edges"] if not edge_required <= set(e)]
    check("quest_edges_have_required_fields", not bad_edges, str(bad_edges[:5]))
    bad_req = [e["edge_id"] for q in quests for e in q["edges"] if not (e["required_item"] in all_item_ids or e["required_item"].startswith("GUIDE-CHAR-") or e["required_item"] == "ALL_MAGIC_STARS")]
    check("quest_required_items_resolve", not bad_req, str(bad_req[:5]))
    bad_qsrc = [e["edge_id"] for q in quests for e in q["edges"] if e["source_id"] != "KGifford-GameFAQs-1998"]
    check("quest_edges_attributed_to_kgifford", not bad_qsrc)
    q_statuses = {e["evidence_status"] for q in quests for e in q["edges"]}
    check("quest_edges_remain_guide_reported", q_statuses == {"GUIDE_REPORTED"}, str(q_statuses))
    q_counts_ok = (qg["summary"]["quest_count"] == len(quests) and qg["summary"]["edge_count"] == len(edge_ids)
                   and qg["summary"]["edges_with_runtime_evidence"] == 0)
    check("quest_summary_consistent", q_counts_ok)
    check("quest_conflicts_register_present", len(qg["conflicts_register"]) >= 1 and all(c["evidence_status"] == "CONFLICTING_EVIDENCE" for c in qg["conflicts_register"]))

    report = {
        "schema": "rom-inspector-phase13a-validation-report/1",
        "phase": "13A",
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["ok"]),
        "checks_failed": len(failures),
        "result": "PASS" if not failures else "FAIL",
        "failures": failures,
        "checks": checks,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"validation: {report['result']} ({report['checks_passed']}/{report['checks_total']} checks)")
    for f in failures:
        print("  FAIL:", f)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
