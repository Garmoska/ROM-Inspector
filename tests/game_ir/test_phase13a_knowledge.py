"""Phase 13A -- tests for the gameplay knowledge datasets and evidence."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
P13 = REPO_ROOT / "output" / "semantic-model-v2" / "phase-13a"
DOCS = REPO_ROOT / "docs" / "phase-13a"
SCHEMAS = P13 / "schemas"
EVID = P13 / "evidence"
QG_DIR = P13 / "quality-gates"
ROM_PATH = REPO_ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"

STATUSES = {"GUIDE_REPORTED", "MAP_REFERENCE", "STATICALLY_CONFIRMED", "RUNTIME_OBSERVED", "IR_IMPLEMENTED", "DIFFERENTIALLY_VERIFIED", "CONFLICTING_EVIDENCE"}

PAIRS = [
    ("source_registry.schema.json", "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json"),
    ("knowledge_catalog.schema.json", "GAMEPLAY_KNOWLEDGE_CATALOG.json"),
    ("region_room_crosswalk.schema.json", "GAMEPLAY_REGION_ROOM_CROSSWALK.json"),
    ("quest_dependency_graph.schema.json", "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json"),
]


def load(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, script, *args], cwd=str(REPO_ROOT), capture_output=True, text=True)


# ---- schema / validation -------------------------------------------------

@pytest.mark.parametrize("schema_name,doc_name", PAIRS)
def test_datasets_validate_against_strict_schemas(schema_name, doc_name):
    jsonschema = pytest.importorskip("jsonschema")
    schema = load(SCHEMAS / schema_name)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    doc = load(DOCS / doc_name)
    errs = list(jsonschema.Draft202012Validator(schema).iter_errors(doc))
    assert errs == [], [f"{list(e.path)}: {e.message}" for e in errs[:5]]


def test_schemas_are_strict_recursively():
    jsonschema = pytest.importorskip("jsonschema")

    def walk(node, path="$"):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                assert node.get("additionalProperties") is False, f"{path}: object without additionalProperties:false"
            for k, v in node.items():
                walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    for schema_name, _ in PAIRS:
        walk(load(SCHEMAS / schema_name))
        jsonschema.Draft202012Validator.check_schema(load(SCHEMAS / schema_name))


def test_validator_tool_passes():
    before = sha(QG_DIR / "validation_report.json") if (QG_DIR / "validation_report.json").is_file() else None
    proc = _run("tools/game_ir/validate_phase13a.py")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rep = load(QG_DIR / "validation_report.json")
    assert rep["result"] == "PASS" and rep["checks_failed"] == 0 and rep["checks_total"] >= 60
    assert before is None or sha(QG_DIR / "validation_report.json") == before


# ---- source registry -----------------------------------------------------

def test_source_registry_has_primary_sources_and_retrieval_status():
    reg = load(DOCS / "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json")
    ids = {s["source_id"] for s in reg["sources"]}
    assert {"KGifford-GameFAQs-1998", "Yolkfolk-GameArchive", "rcarter2-Vizzed-2013", "Yolkfolk-Forum-Poster-2026", "MobyGames-NES-Releases"} <= ids
    assert set(reg["evidence_status_vocabulary"]) == STATUSES
    kg = next(s for s in reg["sources"] if s["source_id"] == "KGifford-GameFAQs-1998")
    assert kg["edition_confidence"] == "high" and set(kg["edition_scope"]) == {"NES_GOLD_1991", "NES_ALADDIN_1993"}
    rc = next(s for s in reg["sources"] if s["source_id"] == "rcarter2-Vizzed-2013")
    assert rc["edition_scope"] == ["NES_GOLD_1991"] and "NOT" in rc["treatment"]
    assert "KGifford-GameFAQs-1998" in reg["retrieval_summary"]["blocked_http_403"]
    assert "Yolkfolk-GameArchive" in reg["retrieval_summary"]["fetched_ok"]
    assert reg["source_rom_sha256"] == ROM_SHA


def test_yolkfolk_map_retrieval_evidence_records_placeholders():
    log = load(EVID / "source_retrieval_log.json")
    yf = next(r for r in log["retrievals"] if r["source_id"] == "Yolkfolk-GameArchive")
    assert yf["http_status"] == 200 and len(yf["map_category_entries"]) == 14
    assert all(e["nes_link"] == "assets/images/placeholders/generic.svg" for e in yf["map_category_entries"])
    assert "placeholder" in yf["map_retrieval_conclusion"].lower()
    claims = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")["claim_index"]
    # No claim pretends a map image was available
    assert not any("map_image" in c["claim_type"] for c in claims)


# ---- catalog -------------------------------------------------------------

def test_catalog_item_catalogue_complete_and_preserves_unknowns():
    cat = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    items = cat["items"]
    assert len(items) == 53
    by_name = {i["name"]: i for i in items}
    # every FAQ item is represented with location + purpose claims
    for it in items:
        assert any(c["claim_type"] == "location" and c["evidence_status"] == "GUIDE_REPORTED" for c in it["claims"])
        assert any(c["claim_type"] == "purpose" and c["evidence_status"] == "GUIDE_REPORTED" for c in it["claims"])
        assert it["rom_identity"]["rom_item_text"]
        assert it["rom_identity"]["t13_records"], it["knowledge_id"]
    assert by_name["Solid metal wrench"]["edition_scope"] == ["NES_ALADDIN_1993"]
    # edition-specific locations are separate claims per edition
    salt = by_name["Large bag of salt"]
    loc_claims = [c for c in salt["claims"] if c["claim_type"] == "location"]
    assert {tuple(c["edition_scope"]) for c in loc_claims} == {("NES_GOLD_1991",), ("NES_ALADDIN_1993",)}
    gold_salt = next(c for c in loc_claims if c["edition_scope"] == ["NES_GOLD_1991"])
    aladdin_salt = next(c for c in loc_claims if c["edition_scope"] == ["NES_ALADDIN_1993"])
    assert "broken bridge" in gold_salt["statement"].lower() and "beach" in aladdin_salt["statement"].lower()
    recipe = by_name["Old medicine recipe"]
    assert any(c["claim_type"] == "location" and c["edition_scope"] == ["NES_GOLD_1991"] and "mine" in c["statement"].lower() for c in recipe["claims"])
    assert any(c["claim_type"] == "location" and c["edition_scope"] == ["NES_ALADDIN_1993"] and "grand dizzy" in c["statement"].lower() for c in recipe["claims"])
    # unknown uses preserved
    cow = by_name["Incredibly small pygmy cow"]
    assert "no known use" in cow["guide"]["purpose_text"].lower()
    assert cow["reconciliation"]["use_naturally_observed"] is False and cow["reconciliation"]["effect_in_game_ir"] == "not_modeled"
    trampet = by_name["Gymnast's bouncy trampet"]
    assert "no other use" in trampet["guide"]["purpose_text"].lower()
    # rope persistence kept as a guide-claimed (testable) property
    rope = by_name["Long length of tough rope"]
    assert any(c["claim_type"] == "purpose" and "reusable" in c["statement"] and c["evidence_status"] == "GUIDE_REPORTED" for c in rope["claims"])


def test_catalog_rom_item_identity_breakthrough():
    cat = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    assert cat["counts"]["rom_item_text_records"] == 55
    assert cat["counts"]["t13_records"] == 64
    assert cat["counts"]["t13_records_with_resolved_item_text"] == 64
    assert cat["counts"]["rom_item_texts_matched_to_guide_items"] == 53
    assert cat["counts"]["rom_item_texts_rom_only"] == 1
    assert cat["counts"]["rom_item_texts_unmatched"] == 1
    # ROM-only ground elevator key is runtime observed / IR modeled / differentially verified
    gt = cat["rom_only_items"][0]
    assert gt["knowledge_id"] == "ROM-ITEM-001"
    assert gt["rom_identity"]["item_text_index"] == 25 and gt["rom_identity"]["t13_records"][0]["record_index"] == 59
    st = {c["evidence_status"] for c in gt["claims"]}
    assert {"STATICALLY_CONFIRMED", "RUNTIME_OBSERVED", "IR_IMPLEMENTED", "DIFFERENTIALLY_VERIFIED"} <= st
    # T13 record index maps every record to either a guide item, the ROM-only item, or the NOTHING placeholder
    t13i = cat["t13_record_index"]
    assert len(t13i) == 64 and [x["record_index"] for x in t13i] == list(range(64))
    assert all(x["claimed_kind"] in ("guide_item", "rom_only_item", "unmatched_nothing_placeholder") for x in t13i)
    assert {x["record_index"] for x in t13i if x["claimed_kind"] == "unmatched_nothing_placeholder"} == {0, 1, 22, 23, 24, 25, 26, 27}


def test_no_guide_claim_promoted_without_independent_evidence():
    cat = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    reg = load(DOCS / "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json")
    ext_ids = {s["source_id"] for s in reg["sources"]}
    int_ids = {s["source_id"] for s in reg["internal_evidence_sources"]}
    claims = cat["claim_index"]
    for c in claims:
        assert c["evidence_status"] in STATUSES
        assert c["source_id"] in (ext_ids | int_ids)
        assert c["source_url"] and c["source_section"] and c["edition_scope"]
        if c["source_id"] in ext_ids and c["evidence_status"] not in ("GUIDE_REPORTED", "MAP_REFERENCE", "CONFLICTING_EVIDENCE"):
            raise AssertionError(f"external claim promoted: {c['claim_id']} -> {c['evidence_status']}")
        if c["evidence_status"] in ("STATICALLY_CONFIRMED", "RUNTIME_OBSERVED", "IR_IMPLEMENTED", "DIFFERENTIALLY_VERIFIED"):
            assert c["source_id"] in int_ids, c["claim_id"]
    # conflicting evidence claims are exactly the guide-vs-ROM placement conflicts
    conflicts = [c for c in claims if c["evidence_status"] == "CONFLICTING_EVIDENCE"]
    assert {c["subject_id"] for c in conflicts} == {"GUIDE-ITEM-020", "GUIDE-ITEM-032", "GUIDE-ITEM-048"}
    # differentially verified claims exist but only for naturally observed+IR-modeled records 9 and 59
    dv = [c for c in claims if c["evidence_status"] == "DIFFERENTIALLY_VERIFIED"]
    assert {c["subject_id"] for c in dv} == {"GUIDE-ITEM-001", "GUIDE-ITEM-003", "GUIDE-ITEM-011", "GUIDE-ITEM-013", "ROM-ITEM-001"}


def test_catalog_characters_regions_minigames():
    cat = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    assert len(cat["characters"]) == 15
    assert {c["name"] for c in cat["characters"]} >= {"Pogie", "Daisy", "Denzil", "Dylan", "Grand Dizzy", "Dozy", "Dora", "Prince Clumsy", "Theodore", "Shamus / leprechaun", "Shopkeeper", "Blackheart", "Troll guards", "Armorog", "Mine dragon"}
    assert len(cat["regions"]) == 14
    assert len(cat["minigames"]) == 6
    names = {m["name"] for m in cat["minigames"]}
    assert any("Sliding puzzle" in n for n in names) and any("Rapids" in n for n in names) and any("Bubble Dizzy" in n for n in names)
    assert any("Mine Cart" in n for n in names) and any("Crossbow" in n for n in names) and any("Final tower" in n for n in names)
    assert len(cat["edition_differences"]) == 8
    # gold-cartridge comparative facts remain gold-scoped
    for d in cat["edition_differences"]:
        assert any(c["edition_scope"] == ["NES_GOLD_1991"] for c in d["claims"])


def test_keldor_topology_graph_present_and_reconciled():
    cat = load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")
    kt = cat["keldor_topology"]
    assert len(kt["guide_nodes"]) >= 6 and len(kt["rom_static_links"]) >= 10
    assert kt["comparison"]["guide_connectors_corroborated"] is True
    assert kt["comparison"]["all_guide_exit_directions_statically_corroborated"] is True
    assert "UNRESOLVED" in kt["comparison"]["guide_portcullis_near_castle_street"]


# ---- edition evidence ----------------------------------------------------

def test_edition_verification_evidence_is_static_and_aladdin():
    ed = load(EVID / "edition_verification.json")
    assert ed["target_edition"] == "NES_ALADDIN_1993" and ed["overall_confidence"] == "high"
    ind = {x["indicator_id"]: x for x in ed["indicators"]}
    assert set(ind) == {"ED-01", "ED-02", "ED-03", "ED-04", "ED-05", "ED-06", "ED-07"}
    assert ind["ED-07"]["evidence_status"] == "UNRESOLVED" and ind["ED-07"]["supports_edition"] is None
    for k in ("ED-01", "ED-02", "ED-03", "ED-04", "ED-05", "ED-06"):
        assert ind[k]["evidence_status"] == "STATICALLY_CONFIRMED" and ind[k]["supports_edition"] == "NES_ALADDIN_1993"
    # independent indicators
    assert "250" in ind["ED-01"]["actual_rom_evidence"] or "$FA" in ind["ED-01"]["actual_rom_evidence"]
    assert "wrench" in ind["ED-02"]["name"].lower() and "$2D" in ind["ED-03"]["actual_rom_evidence"]
    assert "GRAND dIZZY" in ind["ED-04"]["actual_rom_evidence"]
    assert "CARBER BAY" in ind["ED-05"]["actual_rom_evidence"]
    secrets = load(EVID / "rom_hidden_secret_table.json")
    assert secrets["entry_count"] == 210 and secrets["star_counter"]["init_value"] == 250
    assert secrets["star_counter"]["init_bytes_hex"].startswith("a9fa8d7007")


def test_rom_extraction_evidence_matches_target_rom():
    assert sha(ROM_PATH) == ROM_SHA
    ident = load(EVID / "rom_identity.json")
    assert ident["sha256"] == ROM_SHA and ident["size_bytes"] == 262160
    t13 = load(EVID / "rom_t13_item_records.json")
    assert t13["pointer_resolution"] == {"resolved": 64, "total": 64, "all_resolved": True}
    by_idx = {r["record_index"]: r for r in t13["records"]}
    assert by_idx[2]["item_text"] == "A SOLID MmETAL / WwRENCH" and by_idx[2]["room_id"] == 0x11
    assert by_idx[55]["item_text"] == "AN OLD MmEDICINE / RECIPE" and by_idx[55]["room_id"] == 0x05
    assert by_idx[30]["item_text"] == "A LARGE BAG / OF SALT" and by_idx[30]["room_id"] == 0x12
    assert by_idx[59]["room_id"] == 0x0F and by_idx[59]["item_use_handler_index"] == 3
    desc = load(EVID / "rom_room_descriptions.json")
    assert desc["room_count"] == 50
    dmap = {d["room_id"]: d["decoded_text"] for d in desc["rooms"]}
    assert "GRAND dIZZY'S" in dmap[5] and "CARBER BAY" in dmap[18] and "BROKEN BRIDGE" in dmap[24]
    assert "DIAMmOND" in dmap[0x2D] or "DIAMmOND" in dmap[45]


# ---- crosswalk -----------------------------------------------------------

def test_crosswalk_covers_all_50_rooms_and_14_regions():
    cw = load(DOCS / "GAMEPLAY_REGION_ROOM_CROSSWALK.json")
    assert len(cw["regions"]) == 14
    assert len(cw["rooms"]) == 50 and [r["room_id"] for r in cw["rooms"]] == list(range(50))
    assert all(r["rom_description_text"] for r in cw["rooms"])
    assert all(r["region_id"] for r in cw["rooms"])
    cov = cw["coverage"]
    assert cov["rooms_in_crosswalk"] == 50 and cov["rooms_mapped_to_exactly_one_region"] == 50
    assert cov["regions_mapped"] == 11 and cov["regions_ambiguous"] == 1 and cov["regions_unresolved"] == 2
    # expected high-confidence placements from ROM description text
    room_region = {r["room_id"]: r["region_id"] for r in cw["rooms"]}
    assert room_region[0x00] == "REG-13" and room_region[0x07] == "REG-13"          # huts 0x00-0x07 interiors
    assert all(room_region[r] == "REG-12" for r in range(0x08, 0x10))               # village 0x08-0x0F
    assert room_region[0x12] == "REG-01" and room_region[0x15] == "REG-01" and room_region[0x16] == "REG-01" and room_region[0x31] == "REG-01"
    assert all(room_region[r] == "REG-02" for r in range(0x19, 0x1D))               # pirate ship
    assert room_region[0x17] == "REG-04" and room_region[0x14] == "REG-04"          # graveyard
    assert room_region[0x1D] == "REG-05" and room_region[0x1E] == "REG-05" and room_region[0x1F] == "REG-05"
    assert all(room_region[r] == "REG-05" for r in range(0x25, 0x2C))               # tunnels
    assert room_region[0x2C] == "REG-06" and room_region[0x30] == "REG-06"          # keldor castle
    assert room_region[0x10] == "REG-07" and room_region[0x2D] == "REG-07" and room_region[0x2E] == "REG-07" and room_region[0x2F] == "REG-07"
    assert room_region[0x13] == "REG-10"                                            # rapids
    assert room_region[0x11] == "REG-11" and room_region[0x18] == "REG-11"          # the road (medium)
    assert all(room_region[r] == "REG-14" for r in range(0x20, 0x25))               # zaks castle
    # unresolved regions carry no forced rooms
    unr = [r for r in cw["regions"] if r["mapping_status"] == "unresolved"]
    assert {r["name"] for r in unr} == {"Bubble Dizzy", "The Other Side"}
    assert all(r["candidate_rooms"] == [] and r["unresolved_questions"] for r in unr)


def test_world_graph_reconciliation():
    cw = load(DOCS / "GAMEPLAY_REGION_ROOM_CROSSWALK.json")
    wgr = cw["world_graph_reconciliation"]
    s = wgr["summary"]
    assert s["world_graph_edges_total"] == 15 and s["world_graph_edges_matching_static"] == 15
    assert s["world_graph_edges_without_static_counterpart"] == 0
    assert s["distinct_static_transitions_represented"] == 13 and s["duplicate_world_graph_edges_for_same_static_record"] == 2
    assert s["conflicts_between_world_graph_and_static"] == 0 and wgr["conflicts"] == []
    assert len(wgr["static_edges_missing_from_world_graph"]["exit_list"]) == s["static_exit_list_transitions_missing_from_world_graph"] > 0
    assert len(wgr["static_edges_missing_from_world_graph"]["scripted_transitions"]) == s["static_scripted_transitions_missing_from_world_graph"] > 0
    assert all(x["promoted"] is False for x in wgr["externally_informed_connections_not_in_world_graph"])
    assert all(c["static_counterpart_found"] for c in wgr["existing_edge_checks"])


# ---- quest graph ---------------------------------------------------------

def test_quest_graph_12_chains_and_fields():
    qg = load(DOCS / "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json")
    assert len(qg["quests"]) == 12
    expected_names = ["medicine", "Pogie", "Dora", "Denzil", "Dozy", "Blackheart", "Troll Castle", "golden egg", "shamrock", "Shopkeeper", "Graveyard", "Zaks"]
    for key in expected_names:
        assert any(key.lower() in q["name"].lower() for q in qg["quests"]), key
    all_item_ids = {i["knowledge_id"] for i in load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")["items"] + load(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json")["rom_only_items"]}
    for q in qg["quests"]:
        assert q["edges"]
        for e in q["edges"]:
            assert e["evidence_status"] == "GUIDE_REPORTED"
            assert e["source_id"] == "KGifford-GameFAQs-1998"
            assert e["required_item"] in all_item_ids or e["required_item"].startswith("GUIDE-CHAR-") or e["required_item"] == "ALL_MAGIC_STARS"
            assert e["trigger_condition"]
            assert e["item_consumption_or_persistence"]
            assert e["source_url"].startswith("https://gamefaqs.gamespot.com/")
    assert qg["summary"]["edges_with_runtime_evidence"] == 0
    # consumption unknowns preserved
    e = next(e for q in qg["quests"] for e in q["edges"] if e["required_item"] == "GUIDE-ITEM-016")
    assert e["item_consumption_or_persistence"] == "not_specified_by_source"
    # Aladdin dragon egg leave-in-lair edge exists with Aladdin-scoped note
    egg_edges = [e for q in qg["quests"] for e in q["edges"] if "leave" in e["trigger_condition"].lower()]
    assert len(egg_edges) == 1 and "Aladdin" in egg_edges[0]["trigger_condition"]
    # pygmy cow never assigned a use in quest edges
    assert not any("cow" in e["trigger_condition"].lower() and "give the pygmy" in e["trigger_condition"].lower() for q in qg["quests"] for e in q["edges"])


# ---- determinism ---------------------------------------------------------

def test_deterministic_rebuild():
    tracked = [
        "docs/phase-13a/GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json",
        "docs/phase-13a/GAMEPLAY_KNOWLEDGE_CATALOG.json",
        "docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json",
        "docs/phase-13a/GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json",
        "docs/phase-13a/GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md",
        "docs/phase-13a/GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md",
        "output/semantic-model-v2/phase-13a/evidence/rom_item_text_table.json",
        "output/semantic-model-v2/phase-13a/evidence/rom_t13_item_records.json",
        "output/semantic-model-v2/phase-13a/evidence/edition_verification.json",
        "output/semantic-model-v2/phase-13a/evidence/claims_audit.json",
    ]
    before = {t: sha(REPO_ROOT / t) for t in tracked}
    p1 = _run("tools/game_ir/build_phase13a_evidence.py")
    assert p1.returncode == 0, p1.stdout + p1.stderr
    p2 = _run("tools/game_ir/build_phase13a_knowledge.py")
    assert p2.returncode == 0, p2.stdout + p2.stderr
    after = {t: sha(REPO_ROOT / t) for t in tracked}
    assert before == after
