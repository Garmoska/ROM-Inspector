"""Phase 13A -- build the normalized gameplay knowledge datasets and coverage docs.

Reads:
  * docs/DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md content (encoded in
    tools/game_ir/phase13a_knowledge_data.py with provenance)
  * static ROM extraction evidence under
    output/semantic-model-v2/phase-13a/evidence/
  * prior project artifacts (Phase 7 inventory, Phase 12 Game IR / world graph)
Writes (deterministic, additive):
  docs/phase-13a/GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json
  docs/phase-13a/GAMEPLAY_KNOWLEDGE_CATALOG.json
  docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json
  docs/phase-13a/GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json
  docs/phase-13a/GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md
  docs/phase-13a/GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md
and evidence summaries:
  output/semantic-model-v2/phase-13a/evidence/world_graph_reconciliation.json
  output/semantic-model-v2/phase-13a/evidence/claims_audit.json
  output/semantic-model-v2/phase-13a/evidence/rom_evidence_manifest.json

Run from the repository root:
    python tools/game_ir/build_phase13a_knowledge.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import phase13a_knowledge_data as KD  # noqa: E402

P13 = ROOT / "output" / "semantic-model-v2" / "phase-13a"
EVID = P13 / "evidence"
DOCS = ROOT / "docs" / "phase-13a"
ROM_PATH = ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"

PHASE7_INV = ROOT / "output" / "semantic-model-v2" / "phase-7" / "room_descriptor_inventory.json"
PHASE12_IR = ROOT / "output" / "semantic-model-v2" / "phase-12" / "vertical_slice" / "game_ir.json"
PHASE12_WG = ROOT / "output" / "semantic-model-v2" / "phase-12" / "evidence" / "world_graph.json"

# Runtime observations recorded by earlier phases (natural input only; see the
# evidence strings in the referenced phase reports).
NATURAL_PICKUPS = {
    9: ["Phase 10 (docs/phase-10/PHASE10_HOLISTIC_REPORT.md): T13 record 9 (Dizzy's door key, object 4) picked up in Room 0 by B at frame 1231/tick 332; SFX 12; compact byte $05FD cleared."],
    60: ["Phase 10: T13 record 60 (plank of wood, object 8) picked up in Room 0x0E at frame 1993/tick 1094; SFX 12; $06FC cleared."],
    11: ["Phase 10: T13 record 11 (Denzil's elevator key, object 5) picked up in Room 0x0E at frame 2221/tick 1322; SFX 12; $0607 cleared."],
    7: ["Phase 11 (docs/phase-11/PHASE11_HOLISTIC_REPORT.md): T13 record 7 (rope, slot 4) picked up in Room 0x0E right side at frame 2857/tick 1958; SFX 12; $05F3 104->0."],
    59: ["Phase 12 Scenario B (docs/phase-12/PHASE12_HOLISTIC_REPORT.md): T13 record 59 (ground elevator key, object 8) picked up in Room 0x0F at tick 1277 (screen_y 160); SFX 12; $06F7 cleared."],
}
NATURAL_USES = {
    9: "Phase 9/10: room_0 key_opens_door rule - the key (queue B3 record 9) used with B at the Room 0 door (item use tick 576) arms the door (visited flag 0/score +2/SFX 12) and enables the Room 0 -> Room 0x0E transition (tick 672).",
    59: "Phase 12 Scenario B: item-use record 59 at the Room 0x0F lift (tick 1597; SFX 12; score 32->42; special flag $0733=1) activates the vertical lift; lift activation tick 1598, arrival tick 1717; handler $9FF0 room-table rule.",
}
DIFF_VERIFIED_PICKUP = {
    9: "Phase 10 differential verification: 3 T13 pickups exact (records 9/60/11), 0 mandatory mismatches.",
    60: "Phase 10 differential verification: 3 T13 pickups exact (records 9/60/11), 0 mandatory mismatches.",
    11: "Phase 10 differential verification: 3 T13 pickups exact (records 9/60/11), 0 mandatory mismatches.",
    7: "Phase 11 differential verification: record 7 pickup exact, 0 mandatory mismatches; re-verified in Phase 12 Scenario A.",
    59: "Phase 12 Scenario B differential verification: pickup tick 1277, item use tick 1597 and lift events exact; 0 mandatory mismatches.",
}
DIFF_VERIFIED_USE = {
    9: "Phase 10 differential verification: item use exact (record 9, Room 0).",
    59: "Phase 12 Scenario B differential verification: item use and lift activation/ride/arrival exact; 0 mandatory mismatches.",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def md_escape(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)

    rom_bytes = ROM_PATH.read_bytes()
    rom_sha = hashlib.sha256(rom_bytes).hexdigest()
    assert rom_sha == ROM_SHA256, "target ROM hash mismatch"

    identity = load_json(EVID / "rom_identity.json")
    item_texts = load_json(EVID / "rom_item_text_table.json")["records"]
    t13 = load_json(EVID / "rom_t13_item_records.json")["records"]
    room_desc_list = load_json(EVID / "rom_room_descriptions.json")["rooms"]
    secrets = load_json(EVID / "rom_hidden_secret_table.json")
    edition_ver = load_json(EVID / "edition_verification.json")
    retrieval_log = load_json(EVID / "source_retrieval_log.json")
    inventory = load_json(PHASE7_INV)
    game_ir = load_json(PHASE12_IR)
    world_graph = load_json(PHASE12_WG)

    desc_by_room = {d["room_id"]: d for d in room_desc_list}
    text_by_index = {t["index"]: t for t in item_texts}
    text_index_by_cpu = {int(t["cpu_address"][1:], 16): t["index"] for t in item_texts}

    # item-use jump table (bank 0 $8C3D, 40 entries)
    jt_file = 16 + 0 * 0x4000 + (0x8C3D - 0x8000)
    jump_table = {}
    for i in range(40):
        val = rom_bytes[jt_file + 2 * i] | (rom_bytes[jt_file + 2 * i + 1] << 8)
        jump_table[i] = f"${val:04X}"

    # Game IR coverage maps
    scene_ids = {sc["id"]: sc.get("room_id") for sc in game_ir["scenes"]}
    room_to_scene = {}
    for sc in game_ir["scenes"]:
        rid = sc.get("room_id")
        if rid is not None:
            room_to_scene[rid] = sc["id"]
    ir_world_objects: dict[int, list[dict]] = {}
    for sc in game_ir["scenes"]:
        for o in sc.get("world_objects", []):
            if o.get("kind") == "t13_object":
                ir_world_objects.setdefault(int(o["record_index"]), []).append({
                    "scene_id": sc["id"], "room_id": sc.get("room_id"), "world_object_id": o["id"],
                    "object_index": o.get("object_index"), "world_x": o.get("world_x"), "screen_y": o.get("screen_y"),
                })
    ir_item_rules: dict[int, list[dict]] = {}
    for sc in game_ir["scenes"]:
        for r in sc.get("item_use_rules", []):
            ir_item_rules.setdefault(int(r["required_record_index"]), []).append({
                "scene_id": sc["id"], "room_id": sc.get("room_id"), "rule_id": r["id"],
                "handler_kind": r.get("handler_kind", "transition_rule"),
            })

    # ------------------------------------------------------------------
    # 1. Source registry
    # ------------------------------------------------------------------
    external_sources = []
    for s in KD.SOURCES:
        s2 = dict(s)
        s2["claim_count"] = 0
        s2["evidence_status_baseline"] = "GUIDE_REPORTED"
        external_sources.append(s2)
    internal_sources = [dict(s) for s in KD.INTERNAL_SOURCES]
    for s in internal_sources:
        s["claim_count"] = 0

    registry = {
        "schema": "rom-inspector-phase13a-source-registry/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "primary_input_document": KD.RESEARCH_DOC,
        "primary_input_document_sha256": sha256_file(ROOT / KD.RESEARCH_DOC),
        "source_rom_sha256": ROM_SHA256,
        "evidence_status_vocabulary": KD.EVIDENCE_STATUSES,
        "edition_scope_vocabulary": KD.EDITION_SCOPES,
        "sources": external_sources,
        "internal_evidence_sources": internal_sources,
        "retrieval_log_ref": "output/semantic-model-v2/phase-13a/evidence/source_retrieval_log.json",
        "retrieval_summary": {
            "fetched_ok": ["Yolkfolk-GameArchive", "Yolkfolk-HelplineTranscript-1993"],
            "blocked_http_403": ["KGifford-GameFAQs-1998", "Yolkfolk-Forum-Poster-2026"],
            "failed": ["rcarter2-Vizzed-2013"],
            "not_attempted": ["MobyGames-NES-Releases"],
            "note": "KGifford content is taken from the internal research document transcription; no direct FAQ body was downloaded.",
        },
    }
    all_source_ids = {s["source_id"] for s in external_sources} | {s["source_id"] for s in internal_sources}

    # ------------------------------------------------------------------
    # 2. Catalog: items
    # ------------------------------------------------------------------
    item_id_by_text_index: dict[int, str] = {}
    guide_items = []
    all_claims: list[dict] = []
    source_claim_counts: dict[str, int] = {sid: 0 for sid in all_source_ids}

    def make_claim(claim_id, subject_type, subject_id, claim_type, statement, source_id, source_section, edition_scope, status, notes="", conflicts=None, url=None):
        assert source_id in all_source_ids, f"unknown source_id {source_id}"
        assert status in KD.EVIDENCE_STATUSES, f"bad status {status}"
        for e in edition_scope:
            assert e in KD.EDITION_SCOPES, f"bad edition scope {e}"
        c = {
            "claim_id": claim_id,
            "subject_type": subject_type,
            "subject_id": subject_id,
            "claim_type": claim_type,
            "statement": statement,
            "source_id": source_id,
            "source_url": url or KD.SOURCE_URLS[source_id],
            "source_section": source_section,
            "edition_scope": list(edition_scope),
            "evidence_status": status,
            "notes": notes,
            "conflicts": list(conflicts or []),
        }
        source_claim_counts[source_id] += 1
        return c

    BOTH = ["NES_GOLD_1991", "NES_ALADDIN_1993"]
    ALADDIN = ["NES_ALADDIN_1993"]
    GOLD = ["NES_GOLD_1991"]

    for order, gi in enumerate(KD.GUIDE_ITEMS, start=1):
        kid = f"GUIDE-ITEM-{order:03d}"
        text_idx = gi["text"]
        assert text_idx not in item_id_by_text_index, f"duplicate text index {text_idx}"
        item_id_by_text_index[text_idx] = kid
        text_rec = text_by_index[text_idx]
        recs = [r for r in t13 if r["item_text_index"] == text_idx]

        # ---- guide claims (GUIDE_REPORTED) ----
        claims = []
        scope = ALADDIN if gi["edition_note"] == "Aladdin only" else BOTH
        if "location_gold" in gi:
            claims.append(make_claim(f"CLM-{kid}-LOC-GOLD", "item", kid, "location",
                                     f"{gi['name']} — gold-cartridge location: {gi['location_gold']}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, GOLD, "GUIDE_REPORTED",
                                     notes="Gold-cartridge claim; must not be applied to the Aladdin target ROM."))
            claims.append(make_claim(f"CLM-{kid}-LOC-ALADDIN", "item", kid, "location",
                                     f"{gi['name']} — Aladdin location: {gi['location_aladdin']}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, ALADDIN, "GUIDE_REPORTED"))
            claims.append(make_claim(f"CLM-{kid}-PURPOSE", "item", kid, "purpose",
                                     f"{gi['name']} — {gi['purpose']}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, BOTH, "GUIDE_REPORTED"))
        else:
            claims.append(make_claim(f"CLM-{kid}-LOC", "item", kid, "location",
                                     f"{gi['name']} — guide location: {gi['location']}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, scope, "GUIDE_REPORTED"))
            claims.append(make_claim(f"CLM-{kid}-PURPOSE", "item", kid, "purpose",
                                     f"{gi['name']} — {gi['purpose']}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, scope, "GUIDE_REPORTED"))
        edition_note = gi["edition_note"]
        if edition_note not in ("NES", "Location differs"):
            en_scope = ALADDIN if edition_note.startswith("Aladdin") and "only" in edition_note else (
                ALADDIN if edition_note.startswith("Aladdin") else BOTH)
            claims.append(make_claim(f"CLM-{kid}-EDITION", "item", kid, "edition_note",
                                     f"{gi['name']} — edition note: {edition_note}.",
                                     "KGifford-GameFAQs-1998", KD.SECTION_ITEMS, en_scope, "GUIDE_REPORTED",
                                     notes="Edition qualifier retained verbatim from the FAQ transcription."))

        # ---- static ROM claims ----
        recs_summary = "; ".join(
            f"T13 record {r['record_index']}: room {r['room_hex']} world_x {r['world_x']} screen_y {r['screen_y']} handler {r['item_use_handler_index']} ({jump_table[r['item_use_handler_index']]})"
            for r in recs)
        claims.append(make_claim(
            f"CLM-{kid}-ROM-STATIC", "item", kid, "rom_static_placement",
            f"Bank-1 item text record {text_idx} '{text_rec['decoded_text']}' exists in the target ROM's item-name table; {recs_summary}.",
            "PHASE13A-EVIDENCE", "evidence/rom_item_text_table.json record %d; evidence/rom_t13_item_records.json records %s" % (
                text_idx, ", ".join(str(r["record_index"]) for r in recs)),
            ALADDIN, "STATICALLY_CONFIRMED",
            notes=gi["agreement_note"]))
        if gi["name"] == "Solid metal wrench":
            claims.append(make_claim(
                "CLM-GUIDE-ITEM-024-ROM-HANDLER", "item", kid, "rom_static_use",
                "Item-use handler index 31 ($8C3D jump table entry 31 -> $BACC) acts only when room == $2D (CMP #$2D; BNE -> RTS); on the $F84C overlap hit it calls $8C30, writes $01 to $0738, $0739, $073A and $073B (four elevator-enable flags) and awards score ($D3F4 Y=2).",
                "PHASE13A-EVIDENCE", "evidence/edition_verification.json indicator ED-03; bank0:$BACC-$BAFB",
                ALADDIN, "STATICALLY_CONFIRMED",
                notes="Static decode only; runtime wrench use not yet observed."))
        if gi["agreement"] == "conflict":
            claims.append(make_claim(
                f"CLM-{kid}-CONFLICT", "item", kid, "conflict",
                f"Guide location '{gi.get('location') or gi.get('location_aladdin')}' disagrees with the static ROM placement: {gi['agreement_note']}",
                "PHASE13A-EVIDENCE", "evidence/rom_t13_item_records.json; evidence/rom_room_descriptions.json",
                ALADDIN, "CONFLICTING_EVIDENCE",
                notes="Kept as conflicting evidence; neither claim is promoted."))

        # ---- runtime / IR / differential claims ----
        runtime_obs = []
        for r in recs:
            runtime_obs.extend(NATURAL_PICKUPS.get(r["record_index"], []))
        use_observed = False
        for r in recs:
            if r["record_index"] in NATURAL_USES:
                use_observed = True
                runtime_obs.append("Item use: " + NATURAL_USES[r["record_index"]])
        if runtime_obs:
            claims.append(make_claim(
                f"CLM-{kid}-RUNTIME", "item", kid, "runtime_observation",
                " | ".join(runtime_obs),
                "PROJECT-PHASE12-REPORT" if any("Phase 12" in x for x in runtime_obs) else (
                    "PROJECT-PHASE11-REPORT" if any("Phase 11" in x for x in runtime_obs) else "PROJECT-PHASE10-REPORT"),
                "phase reports: T13 pickup/item-use observations (natural input only)",
                ALADDIN, "RUNTIME_OBSERVED"))
        wo_scenes = []
        rules = []
        for r in recs:
            wo_scenes.extend(ir_world_objects.get(r["record_index"], []))
            rules.extend(ir_item_rules.get(r["record_index"], []))
        if wo_scenes or rules:
            claims.append(make_claim(
                f"CLM-{kid}-IR", "item", kid, "ir_representation",
                "Game IR v0.12.0 representation: world_objects=%s; item_use_rules=%s." % (
                    [w["world_object_id"] for w in wo_scenes], [x["rule_id"] for x in rules]),
                "PROJECT-PHASE12-GAME-IR", "vertical_slice/game_ir.json scenes world_objects/item_use_rules",
                ALADDIN, "IR_IMPLEMENTED"))
        diff_pick = [DIFF_VERIFIED_PICKUP[r["record_index"]] for r in recs if r["record_index"] in DIFF_VERIFIED_PICKUP]
        diff_use = [DIFF_VERIFIED_USE[r["record_index"]] for r in recs if r["record_index"] in DIFF_VERIFIED_USE]
        if diff_pick or diff_use:
            claims.append(make_claim(
                f"CLM-{kid}-DIFF", "item", kid, "differential_verification",
                " | ".join(diff_pick + diff_use),
                "PROJECT-PHASE12-REPORT" if any("Phase 12" in x for x in diff_pick + diff_use) else (
                    "PROJECT-PHASE11-REPORT" if any("Phase 11" in x for x in diff_pick + diff_use) else "PROJECT-PHASE10-REPORT"),
                "phase reports: differential verification results",
                ALADDIN, "DIFFERENTIALLY_VERIFIED"))

        # ---- reconciliation summary ----
        handler_indices = sorted({r["item_use_handler_index"] for r in recs})
        if gi["name"] == "Solid metal wrench":
            use_understanding = "handler_statically_decoded"
        elif use_observed:
            use_understanding = "runtime_observed_and_ir_modeled"
        else:
            use_understanding = "guide_only"
        location_source = "rom_static_room" if recs else "guide_only"
        diff_verified = bool(diff_pick or diff_use)
        effect_ir = "modeled" if (rules and wo_scenes) else ("partially_modeled" if (wo_scenes or rules) else "not_modeled")
        item_obj = {
            "knowledge_id": kid,
            "guide_order": order,
            "name": gi["name"],
            "edition_scope": scope if "location_gold" not in gi else BOTH,
            "guide": {
                "location_text": gi.get("location"),
                "location_gold": gi.get("location_gold"),
                "location_aladdin": gi.get("location_aladdin"),
                "purpose_text": gi["purpose"],
                "edition_note": edition_note,
            },
            "claims": claims,
            "rom_identity": {
                "item_text_index": text_idx,
                "item_text_cpu_address": text_rec["cpu_address"],
                "item_text_file_offset": text_rec["file_offset"],
                "rom_item_text": text_rec["decoded_text"],
                "raw_rom_text_bytes_hex": text_rec["raw_bytes_hex"],
                "t13_records": [{
                    "record_index": r["record_index"],
                    "table_cpu_address": r["table_cpu_address"],
                    "room_id": r["room_id"],
                    "room_hex": r["room_hex"],
                    "world_x": r["world_x"],
                    "screen_y": r["screen_y"],
                    "item_use_handler_index": r["item_use_handler_index"],
                    "item_use_handler_cpu": jump_table[r["item_use_handler_index"]],
                    "special_flag_index": r["special_flag_index"],
                    "room_description": desc_by_room.get(r["room_id"], {}).get("decoded_text"),
                } for r in recs],
            },
            "reconciliation": {
                "exists_in_target_edition": "confirmed_static",
                "identity_match": "matched_rom_item_text_record",
                "location_known": location_source,
                "location_agreement": gi["agreement"],
                "location_agreement_note": gi["agreement_note"],
                "rom_rooms": sorted({r["room_hex"] for r in recs}),
                "use_understanding": use_understanding,
                "item_use_handler_indices": handler_indices,
                "use_naturally_observed": use_observed,
                "runtime_observations": runtime_obs,
                "game_ir": {
                    "world_object_scenes": [w["scene_id"] for w in wo_scenes],
                    "world_object_ids": [w["world_object_id"] for w in wo_scenes],
                    "item_use_rules": rules,
                },
                "effect_in_game_ir": effect_ir,
                "differentially_verified": diff_verified,
                "differential_evidence": " | ".join(diff_pick + diff_use),
                "open_questions": list(gi["open_questions"]),
            },
        }
        guide_items.append(item_obj)
        all_claims.extend(claims)

    # Helpline transcript (1993, "For All Versions") corroborating claims (GUIDE_REPORTED)
    helpline_corroboration = [
        ("GUIDE-ITEM-024", "CLM-HELP-01", "Solid metal wrench — the mine elevators do not work; 'You can fix the elevator machine by using the machine wrench which is found to the right of the bridge near the mine entrance.'",
         KD.SECTION_HELP_MINE, "Corroborates the FAQ 'right of volcano' wording: Yolkfolk places the 8-bit volcano in the background near the mine entrance; ROM places the wrench in room 0x11 (countryside near an old wooden bridge over Silver Stream, bottom-left exit to mine room 0x2D)."),
        ("GUIDE-ITEM-028", "CLM-HELP-02", "Old medicine recipe — 'Grand Dizzy is ill in bed and needs you to make some medicine for him. The recipe is in his room and you can examine it. You'll need a Star Plant which can be found just below Grand Dizzy's hut, the Mushroom which is next to the mine entrance and an Empty Bottle which is also very close to Grand Dizzy's hut.'",
         KD.SECTION_HELP_MEDICINE, "Corroborates the Aladdin recipe placement (Grand Dizzy's house) and the cauldron ingredients; ROM places record 55 in room 0x05."),
        ("GUIDE-ITEM-046", "CLM-HELP-03", "Large bag of salt — 'If you drop the Bag of salt, found on the beach, into the water the buoyancy will be increased and the log will float.' (broken bridge over the Rocky Pool).",
         KD.SECTION_HELP_SALT, "Corroborates the Aladdin salt placement on the beach; ROM places record 30 in room 0x12 (Carber Bay) at world_x 2616."),
        ("GUIDE-ITEM-038", "CLM-HELP-04", "Gravedigger's spade — 'In Keldor village, you will have probably noticed a Grave Diggers Spade to the far left of Bridge Street which is too high to get. This can be reached by completing the mine cart game which starts in the mine.'",
         KD.SECTION_HELP_KELDOR, "Corroborates the ROM placement of record 42 at world_x 60 (far left) of room 0x1E (Bridge Street) and the mine-cart link."),
    ]
    by_kid = {it["knowledge_id"]: it for it in guide_items}
    for kid, cid, statement, section, note in helpline_corroboration:
        c = make_claim(cid, "item", kid, "corroborating_guide_statement", statement,
                       "Yolkfolk-HelplineTranscript-1993", section, ALADDIN, "GUIDE_REPORTED", notes=note)
        by_kid[kid]["claims"].append(c)
        all_claims.append(c)
    c_star = make_claim("CLM-HELP-05", "rule", "QUEST-12", "corroborating_guide_statement",
                        "Star gate — 'You will need all 250 stars to rescue Daisy.' (Codemasters Helpline transcript header: 'For All Versions - 19.8.93').",
                        "Yolkfolk-HelplineTranscript-1993", KD.SECTION_HELP_STARS, ALADDIN, "GUIDE_REPORTED",
                        notes="Corroborates the 250-star total; scope header declares 'For All Versions', dated 1993 (post-Aladdin).")
    c_scope = make_claim("CLM-HELP-06", "source_scope", "Yolkfolk-HelplineTranscript-1993", "edition_scope_note",
                         "Helpline transcript header: 'FANTASTIC DIZZY / This walkthrough is a transcript from the old Codemasters Helpline. / (For All Versions - 19.8.93)'.",
                         "Yolkfolk-HelplineTranscript-1993", KD.SECTION_HELP_HEADER, ["UNSPECIFIED"], "GUIDE_REPORTED",
                         notes="Edition scope is ambiguous by declaration; the content matches the 250-star/one-wrench Aladdin ruleset, so it is used only as corroboration.")
    helpline_extra_claims = [c_star, c_scope]
    all_claims.extend(helpline_extra_claims)

    # ROM-only item: ground elevator key (text index 25, T13 record 59)
    rom_only_items = []
    gt_idx = KD.ROM_ONLY_ITEM_EXPECTED_TEXT_INDEX
    gt_text = text_by_index[gt_idx]
    gt_recs = [r for r in t13 if r["item_text_index"] == gt_idx]
    assert len(gt_recs) == 1 and gt_recs[0]["record_index"] == 59
    gt_kid = "ROM-ITEM-001"
    gt_claims = [
        make_claim("CLM-ROM-ITEM-001-STATIC", "item", gt_kid, "rom_static_placement",
                   f"Bank-1 item text record {gt_idx} '{gt_text['decoded_text']}' exists in the target ROM; T13 record 59 places it in room 0x0F (Yolkfolk treehouse village base, description 'base of the Yolkfolk's secret treehouse village') at world_x 651, screen_y 140; item-use handler index 3 -> $9FF0 (room-table item handler).",
                   "PHASE13A-EVIDENCE", "evidence/rom_item_text_table.json record 25; evidence/rom_t13_item_records.json record 59; bank0:$9FF0-$A03A",
                   ALADDIN, "STATICALLY_CONFIRMED",
                   notes="No KGifford catalogue entry exists for this item text; FAQ lists three elevator keys while the ROM has four elevator key texts (Dylan's, Denzil's, Grand Dizzy's, ground elevator)."),
        make_claim("CLM-ROM-ITEM-001-RUNTIME-PICKUP", "item", gt_kid, "runtime_observation",
                   NATURAL_PICKUPS[59][0], "PROJECT-PHASE12-REPORT", "Phase 12 Scenario B pickup tick 1277",
                   ALADDIN, "RUNTIME_OBSERVED"),
        make_claim("CLM-ROM-ITEM-001-RUNTIME-USE", "item", gt_kid, "runtime_observation",
                   "Item use: " + NATURAL_USES[59], "PROJECT-PHASE12-REPORT", "Phase 12 Scenario B item use tick 1597 / lift ticks 1598-1717",
                   ALADDIN, "RUNTIME_OBSERVED"),
        make_claim("CLM-ROM-ITEM-001-IR", "item", gt_kid, "ir_representation",
                   "Game IR v0.12.0: world object room15.t13_record_59; item_use_rule room15.record59_lift_activate (handler_kind room_table_item_handler, trigger_x 1044, trigger_y script.lift.pos_y).",
                   "PROJECT-PHASE12-GAME-IR", "vertical_slice/game_ir.json scene room_15",
                   ALADDIN, "IR_IMPLEMENTED"),
        make_claim("CLM-ROM-ITEM-001-DIFF", "item", gt_kid, "differential_verification",
                   DIFF_VERIFIED_PICKUP[59] + " " + DIFF_VERIFIED_USE[59],
                   "PROJECT-PHASE12-REPORT", "Phase 12 comparison_b.json / verification results",
                   ALADDIN, "DIFFERENTIALLY_VERIFIED"),
    ]
    rom_only_items.append({
        "knowledge_id": gt_kid,
        "name": "The key for the ground elevator (ROM-only; not in the KGifford catalogue)",
        "guide_order": None,
        "edition_scope": ALADDIN,
        "claims": gt_claims,
        "rom_identity": {
            "item_text_index": gt_idx,
            "item_text_cpu_address": gt_text["cpu_address"],
            "item_text_file_offset": gt_text["file_offset"],
            "rom_item_text": gt_text["decoded_text"],
            "raw_rom_text_bytes_hex": gt_text["raw_bytes_hex"],
            "t13_records": [{
                "record_index": 59, "table_cpu_address": gt_recs[0]["table_cpu_address"],
                "room_id": 15, "room_hex": "0x0F", "world_x": 651, "screen_y": 140,
                "item_use_handler_index": 3, "item_use_handler_cpu": jump_table[3],
                "special_flag_index": 0,
                "room_description": desc_by_room[15]["decoded_text"],
            }],
        },
        "reconciliation": {
            "exists_in_target_edition": "confirmed_static",
            "identity_match": "rom_only_no_guide_entry",
            "location_known": "rom_static_room",
            "location_agreement": "not_comparable",
            "location_agreement_note": "No guide entry; not comparable.",
            "rom_rooms": ["0x0F"],
            "use_understanding": "runtime_observed_and_ir_modeled",
            "item_use_handler_indices": [3],
            "use_naturally_observed": True,
            "runtime_observations": NATURAL_PICKUPS[59] + ["Item use: " + NATURAL_USES[59]],
            "game_ir": {
                "world_object_scenes": ["room_15"], "world_object_ids": ["room15.t13_record_59"],
                "item_use_rules": ir_item_rules.get(59, []),
            },
            "effect_in_game_ir": "modeled",
            "differentially_verified": True,
            "differential_evidence": DIFF_VERIFIED_PICKUP[59] + " " + DIFF_VERIFIED_USE[59],
            "open_questions": ["KGifford catalogue omits this key; confirm whether the FAQ's 'Grand Dizzy elevator key' or another entry was intended to cover it (ROM has four distinct elevator key texts)."],
        },
    })
    all_claims.extend(gt_claims)
    item_id_by_text_index[gt_idx] = gt_kid
    item_by_id = {it["knowledge_id"]: it for it in guide_items + rom_only_items}

    # ROM item text index (all 55)
    rom_text_index = []
    for t in item_texts:
        kid = item_id_by_text_index.get(t["index"])
        rom_text_index.append({
            "text_index": t["index"],
            "cpu_address": t["cpu_address"],
            "file_offset": t["file_offset"],
            "decoded_text": t["decoded_text"],
            "matched_knowledge_id": kid,
            "matched_kind": ("guide_item" if (kid or "").startswith("GUIDE-ITEM") else ("rom_only_item" if kid else "unmatched")),
            "t13_records": [r["record_index"] for r in t13 if r["item_text_index"] == t["index"]],
        })
    unmatched_texts = [x for x in rom_text_index if x["matched_knowledge_id"] is None]
    assert len(unmatched_texts) == 1 and unmatched_texts[0]["text_index"] == 2 and unmatched_texts[0]["decoded_text"] == "NOTHING"

    # T13 record index (64)
    t13_index = []
    for r in t13:
        kid = item_id_by_text_index.get(r["item_text_index"]) if r["item_text_index"] is not None else None
        t13_index.append({
            "record_index": r["record_index"], "room_id": r["room_id"], "room_hex": r["room_hex"],
            "world_x": r["world_x"], "screen_y": r["screen_y"],
            "item_text_index": r["item_text_index"], "item_text": r["item_text"],
            "item_use_handler_index": r["item_use_handler_index"], "item_use_handler_cpu": jump_table[r["item_use_handler_index"]],
            "special_flag_index": r["special_flag_index"],
            "claimed_knowledge_id": kid,
            "claimed_kind": ("guide_item" if (kid or "").startswith("GUIDE-ITEM") else ("rom_only_item" if kid else "unmatched_nothing_placeholder")),
        })

    # Characters
    characters = []
    for ch in KD.CHARACTERS:
        cid = ch["id"]
        ch_claims = [make_claim(f"CLM-{cid}", "character", cid, "character_role", f"{ch['name']} — {ch['role']}.",
                                "KGifford-GameFAQs-1998", KD.SECTION_CHARACTERS, BOTH, "GUIDE_REPORTED", notes=ch["notes"])]
        all_claims.extend(ch_claims)
        characters.append({
            "knowledge_id": cid, "name": ch["name"], "role": ch["role"],
            "related_item_ids": ch["related_items"], "claims": ch_claims,
        })

    # Regions (catalog view)
    catalog_regions = []
    for reg in KD.REGIONS:
        rid = reg["id"]
        reg_claims = [make_claim(f"CLM-{rid}-MAP", "region", rid, "map_category",
                                 f"Yolkfolk NES map category '{reg['yolkfolk_category']}' (overview place names: {reg['overview_place_names'] or 'none'}).",
                                 "Yolkfolk-GameArchive", KD.SECTION_YF_MAPS, BOTH, "MAP_REFERENCE",
                                 notes="Map category label from the Yolkfolk archive index; the NES map link is a placeholder asset (no map image retrieved).")]
        if reg["overview_place_names"]:
            reg_claims.append(make_claim(f"CLM-{rid}-OVERVIEW", "region", rid, "overview_place",
                                         f"Yolkfolk overview lists place(s): {', '.join(reg['overview_place_names'])}.",
                                         "Yolkfolk-GameArchive", KD.SECTION_YF_OVERVIEW, BOTH, "GUIDE_REPORTED"))
        all_claims.extend(reg_claims)
        catalog_regions.append({
            "region_id": rid, "name": reg["name"], "yolkfolk_map_category": reg["yolkfolk_category"],
            "overview_place_names": reg["overview_place_names"],
            "mapping_status": reg["mapping_status"], "confidence": reg["confidence"],
            "crosswalk_ref": "docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json#" + rid,
            "claims": reg_claims,
        })

    # Minigames
    minigames = []
    for mg in KD.MINIGAMES:
        mid = mg["id"]
        mg_claims = [make_claim(f"CLM-{mid}-GUIDE", "minigame", mid, "minigame_description",
                                f"{mg['name']} — {mg['description']}", "KGifford-GameFAQs-1998", KD.SECTION_MINIGAMES,
                                mg["source_edition_scope"], "GUIDE_REPORTED", notes="Entry/exit: " + mg["entry_exit"])]
        mg_claims.append(make_claim(f"CLM-{mid}-YOLKFOLK", "minigame", mid, "minigame_description",
                                    f"{mg['name']} — listed on Yolkfolk overview mini-game list; ALL magic stars appearing in mini-games must be collected.",
                                    "Yolkfolk-GameArchive", KD.SECTION_YF_MINIGAMES, BOTH, "GUIDE_REPORTED"))
        if mg["id"] == "MINI-06":
            mg_claims.append(make_claim("CLM-MINI-06-ROM", "minigame", mid, "rom_static_gate",
                                        "Target ROM star counter $0770 initialises to 250 ($F92A) and is decremented per hidden-secret star pickup ($FC74); ROM text states the stargate door opens when all stars are collected.",
                                        "PHASE13A-EVIDENCE", "evidence/rom_hidden_secret_table.json star_counter; ROM text file 0x2EC67/0x2ECD7",
                                        ALADDIN, "STATICALLY_CONFIRMED"))
        all_claims.extend(mg_claims)
        minigames.append({
            "knowledge_id": mid, "name": mg["name"], "source_edition_scope": mg["source_edition_scope"],
            "description": mg["description"], "entry_exit": mg["entry_exit"], "guide_refs": mg["guide_refs"],
            "rom_static_evidence": mg["rom_evidence"], "notes": mg["notes"], "claims": mg_claims,
        })

    # Edition differences
    ed_diffs = []
    for ed in KD.EDITION_DIFFERENCES:
        did = ed["id"]
        c1 = make_claim(f"CLM-{did}-GOLD", "edition_difference", did, "edition_difference",
                        f"{ed['feature']} — gold (1991): {ed['gold']}.", "KGifford-GameFAQs-1998", KD.SECTION_EDITIONS, GOLD, "GUIDE_REPORTED")
        c2 = make_claim(f"CLM-{did}-ALADDIN", "edition_difference", did, "edition_difference",
                        f"{ed['feature']} — Aladdin (1993): {ed['aladdin']}.", "KGifford-GameFAQs-1998", KD.SECTION_EDITIONS, ALADDIN, "GUIDE_REPORTED")
        all_claims.extend([c1, c2])
        status = ed["evidence_status"]
        c3 = None
        if status != "UNRESOLVED":
            c3 = make_claim(f"CLM-{did}-ROM", "edition_difference", did, "rom_static_edition_indicator",
                            ed["rom_static"], "PHASE13A-EVIDENCE",
                            f"evidence/edition_verification.json indicator {ed['indicator_id']}", ALADDIN, status, notes=ed["notes"])
            all_claims.append(c3)
        ed_diffs.append({
            "difference_id": did, "feature": ed["feature"],
            "gold_1991": ed["gold"], "aladdin_1993": ed["aladdin"],
            "target_rom_static_evidence": ed["rom_static"] if status != "UNRESOLVED" else None,
            "target_rom_evidence_status": status, "indicator_id": ed["indicator_id"], "notes": ed["notes"],
            "claims": [c for c in (c1, c2, c3) if c is not None],
        })

    # Keldor topology
    keldor_claims = []
    for st in KD.KELDOR_GUIDE_STATEMENTS:
        c = make_claim(f"CLM-{st['statement_id']}", "keldor_topology", st["statement_id"], st["kind"], st["statement"],
                       "KGifford-GameFAQs-1998", KD.SECTION_KELDOR, BOTH, "GUIDE_REPORTED",
                       notes="Summary only - the full ASCII map was not directly retrieved; no finer guide edges are asserted.")
        keldor_claims.append(c)
    for lk in KD.KELDOR_ROM_LINKS:
        c = make_claim(f"CLM-{lk['link_id']}", "keldor_topology", lk["link_id"], "rom_static_link",
                       f"{lk['from_name']} (0x{lk['from_room']:02X}) -> {lk['to_name']} (0x{lk['to_room']:02X}) via {lk['mechanism']}: {lk['detail']}",
                       "PROJECT-PHASE7-INVENTORY", "room_descriptor_inventory.json exit_lists / scripted_transitions",
                       ALADDIN, "STATICALLY_CONFIRMED", notes="Static topology; not runtime-observed.")
        keldor_claims.append(c)
    all_claims.extend(keldor_claims)
    keldor_topology = {
        "guide_summary_ref": KD.SECTION_KELDOR,
        "guide_nodes": KD.KELDOR_GUIDE_NODES,
        "guide_statements": KD.KELDOR_GUIDE_STATEMENTS,
        "rom_static_nodes": [
            {"room_id": 0x1D, "room_hex": "0x1D", "name": "Castle Street", "rom_description": desc_by_room[0x1D]["decoded_text"]},
            {"room_id": 0x1E, "room_hex": "0x1E", "name": "Bridge Street", "rom_description": desc_by_room[0x1E]["decoded_text"]},
            {"room_id": 0x1F, "room_hex": "0x1F", "name": "Dock Street", "rom_description": desc_by_room[0x1F]["decoded_text"]},
        ] + [
            {"room_id": rid, "room_hex": f"0x{rid:02X}", "name": f"Tunnel {rid:#04x}", "rom_description": desc_by_room[rid]["decoded_text"]}
            for rid in range(0x25, 0x2C)
        ],
        "rom_static_links": KD.KELDOR_ROM_LINKS,
        "comparison": {
            "guide_connectors_corroborated": True,
            "guide_shopkeeper_lower_street": "ROM room 0x1D (Castle Street) description names the shopkeeper ('On Castle Street, where you'll find the shopkeeper'); static only.",
            "guide_portcullis_near_castle_street": "UNRESOLVED: static stub export 0x7E is in Bridge Street (0x1E) top exit list (default threshold) and 0x13 bottom list; stub static targets include room 0x2C (trolls' castle). No static evidence places it on Castle Street.",
            "guide_exits": {
                "graveyard": "0x1E top threshold 190 -> 0x17 (and 0x17 bottom default -> 0x1E)",
                "pirate_ship": "0x1F top default -> 0x1A (and 0x1A bottom threshold 100 -> 0x1F)",
                "rapids": "0x1D bottom default -> 0x13 (and 0x13 top threshold 500 -> 0x1D)",
                "village": "via Rapids room 0x13 top default -> 0x0F (village base)",
            },
            "all_guide_exit_directions_statically_corroborated": True,
            "tunnel_description_vs_link_agreement": "All seven tunnel descriptions (0x25-0x2B) match their scripted-transition street endpoints (records 17-30).",
        },
        "open_questions": [
            "Portcullis to trolls' castle: guide says near Castle Street; static stub 0x7E is in Bridge Street's top exit list - unresolved.",
            "Scope of 'lower street' for the shopkeeper is not verifiable from ROM text; the shopkeeper is named on Castle Street (0x1D).",
            "No Keldor room has been reconstructed or naturally visited in Game IR/runtime (static only).",
        ],
    }

    # ------------------------------------------------------------------
    # Catalog assembly + counts
    # ------------------------------------------------------------------
    status_hist: dict[str, int] = {}
    for c in all_claims:
        status_hist[c["evidence_status"]] = status_hist.get(c["evidence_status"], 0) + 1
    for sid, n in source_claim_counts.items():
        for s in external_sources:
            if s["source_id"] == sid:
                s["claim_count"] = n
        for s in internal_sources:
            if s["source_id"] == sid:
                s["claim_count"] = n

    catalog = {
        "schema": "rom-inspector-phase13a-knowledge-catalog/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "target_edition": {
            "edition_id": edition_ver["target_edition"],
            "label": edition_ver["target_edition_label"],
            "confidence": edition_ver["overall_confidence"],
            "evidence_file": "output/semantic-model-v2/phase-13a/evidence/edition_verification.json",
            "supporting_indicators": edition_ver["indicators_summary"]["supporting_aladdin_static"],
            "unresolved_indicators": edition_ver["indicators_summary"]["unresolved_non_discriminating"],
        },
        "evidence_status_vocabulary": KD.EVIDENCE_STATUSES,
        "edition_scope_vocabulary": KD.EDITION_SCOPES,
        "edition_differences": ed_diffs,
        "items": guide_items,
        "rom_only_items": rom_only_items,
        "rom_item_text_index": rom_text_index,
        "unmatched_item_texts": [{
            "text_index": 2, "decoded_text": "NOTHING", "cpu_address": text_by_index[2]["cpu_address"],
            "t13_records": [r["record_index"] for r in t13 if r["item_text_index"] == 2],
            "note": "Placeholder item text used by T13 records 0, 1 (room $FF dummy records) and 22-27 (rooms 0x1F, 0x13, 0x22, 0x18, 0x0E, 0x18). No guide item corresponds; meaning/handler not determined in Phase 13A.",
        }],
        "t13_record_index": t13_index,
        "characters": characters,
        "regions": catalog_regions,
        "minigames": minigames,
        "keldor_topology": keldor_topology,
        "corroborating_claims": [next(c for c in all_claims if c["claim_id"] == cid) for cid in ("CLM-HELP-01", "CLM-HELP-02", "CLM-HELP-03", "CLM-HELP-04", "CLM-HELP-05", "CLM-HELP-06")],
        "claim_index": sorted(all_claims, key=lambda c: c["claim_id"]),
        "counts": {
            "guide_items": len(guide_items),
            "rom_only_items": len(rom_only_items),
            "rom_item_text_records": len(item_texts),
            "rom_item_texts_matched_to_guide_items": sum(1 for x in rom_text_index if x["matched_kind"] == "guide_item"),
            "rom_item_texts_rom_only": sum(1 for x in rom_text_index if x["matched_kind"] == "rom_only_item"),
            "rom_item_texts_unmatched": len(unmatched_texts),
            "t13_records": len(t13),
            "t13_records_with_resolved_item_text": sum(1 for r in t13 if r["item_text"] is not None),
            "items_with_static_room_placement": sum(1 for it in guide_items if it["reconciliation"]["location_known"] == "rom_static_room"),
            "items_location_agreement_counts": _count([it["reconciliation"]["location_agreement"] for it in guide_items]),
            "items_use_naturally_observed": sum(1 for it in guide_items if it["reconciliation"]["use_naturally_observed"]),
            "items_differentially_verified": sum(1 for it in guide_items if it["reconciliation"]["differentially_verified"]),
            "items_effect_in_game_ir_counts": _count([it["reconciliation"]["effect_in_game_ir"] for it in guide_items]),
            "characters": len(characters),
            "regions": len(catalog_regions),
            "minigames": len(minigames),
            "edition_differences": len(ed_diffs),
            "claims_total": len(all_claims),
            "claims_by_evidence_status": dict(sorted(status_hist.items())),
            "claims_by_source": {k: v for k, v in sorted(source_claim_counts.items()) if v},
        },
    }

    # ------------------------------------------------------------------
    # 3. Region-room crosswalk
    # ------------------------------------------------------------------
    exit_lists = inventory["exit_lists"]
    scripted = inventory["scripted_transitions"]
    stubs = inventory["special_stubs"]

    room_to_region = {}
    for reg in KD.REGIONS:
        for rid in reg["rooms"]:
            assert rid not in room_to_region, f"room {rid} assigned twice"
            room_to_region[rid] = reg
    assert len(room_to_region) == 50, len(room_to_region)

    wg_rooms = world_graph["rooms"]
    wg_room_status = {}
    for key, val in wg_rooms.items():
        if not isinstance(val, dict) or val.get("room_id") is None:
            continue
        rid = val["room_id"]
        if val.get("scene_id"):
            wg_room_status[rid] = "modeled_game_ir_scene:" + val["scene_id"]
        elif val.get("reachability"):
            wg_room_status[rid] = val["reachability"]
        else:
            wg_room_status[rid] = "referenced_in_world_graph"

    runtime_rooms = {
        0: "NATURALLY_OBSERVED - Phase 7-12 natural captures (Room 0 start/hut); Game IR scene room_0; differentially verified (Phase 9/10).",
        14: "NATURALLY_OBSERVED - Phase 9-12 natural captures; Game IR scene room_0e; differentially verified (Phase 10/11/12).",
        13: "NATURALLY_OBSERVED - Phase 11-12 natural captures (loop Room 0x0E -> 0x0D -> 0x0E); Game IR scene room_13 (gameplay non-rendered); differentially verified (Phase 11/12).",
        15: "NATURALLY_OBSERVED - Phase 11 probe + Phase 12 Scenarios A/B; Game IR scene room_15; differentially verified (Phase 12).",
        17: "NATURALLY_OBSERVED_REACHABILITY_ONLY - Phase 12 natural-input probe_room15_right_exit entered room 0x11 (commit 4126, first move 4141); scene NOT reconstructed.",
        19: "NATURALLY_OBSERVED_REACHABILITY_ONLY - Phase 12 natural-input probe_room15_left_exit entered room 0x13 (commit 2421, first move 2436); scene NOT reconstructed.",
    }
    static_only_notes = {
        12: "STATIC_ONLY - world graph static exit-list target of room 0x0D top; never visited naturally.",
        2: "STATIC_ONLY - world graph static scripted-transition target (record 6); never visited naturally.",
        3: "STATIC_ONLY - world graph static scripted-transition target (record 14); never visited naturally.",
    }

    def room_runtime_status(room_id: int) -> str:
        if room_id in runtime_rooms:
            return runtime_rooms[room_id]
        if room_id in static_only_notes:
            return static_only_notes[room_id]
        return "NOT_OBSERVED - no natural runtime capture has visited this room in Phases 7-12."

    crosswalk_regions = []
    for reg in KD.REGIONS:
        rid = reg["id"]
        cands = []
        cand_room_ids = reg.get("candidate_room_ids", reg["rooms"])
        for room_id in cand_room_ids:
            d = desc_by_room[room_id]
            rom_edges = []
            for rec in exit_lists[f"0x{room_id:02X}"]:
                if rec["target_room"] != 0xFF:
                    rom_edges.append(f"exit list {'top' if rec['list_index'] == 1 else 'bottom'} {rec['record_cpu']} threshold {rec['threshold']} -> 0x{rec['target_room']:02X}")
            for t in scripted:
                if t["source_room"] == room_id:
                    rom_edges.append(f"scripted {t['cpu_address']} -> 0x{t['dest_room']:02X}")
            cands.append({
                "room_id": room_id,
                "room_hex": f"0x{room_id:02X}",
                "confidence": reg["confidence"] if room_id != 46 or rid != "REG-08" else "low",
                "rom_description_pointer": d.get("description_text_pointer"),
                "rom_description_text": d.get("decoded_text"),
                "static_exit_targets": rom_edges[:14],
                "runtime_status": room_runtime_status(room_id),
                "game_ir_scene": room_to_scene.get(room_id),
            })
        unresolved = list(reg["unresolved"])
        for room_id in cand_room_ids:
            if room_id not in runtime_rooms:
                unresolved.append(f"Room 0x{room_id:02X} has no runtime observation and no Game IR scene (static description/topology only).")
        crosswalk_regions.append({
            "region_id": rid,
            "name": reg["name"],
            "yolkfolk_map_category": reg["yolkfolk_category"],
            "overview_place_names": reg["overview_place_names"],
            "mapping_status": reg["mapping_status"],
            "confidence": reg["confidence"],
            "candidate_rooms": cand_room_ids,
            "candidate_room_details": cands,
            "rationale": reg["rationale"],
            "source_evidence": ["Yolkfolk-GameArchive: map category index (MAP_REFERENCE)"] + (["Yolkfolk-GameArchive: overview place list"] if reg["overview_place_names"] else []),
            "static_rom_evidence": "ROM room description strings (bank-1 description_text_pointer -> ASCII) and static exit lists / scripted transitions ($A5E1) / special stubs ($E190-$E382) from Phase 7 inventory.",
            "runtime_evidence": sorted({room_runtime_status(d["room_id"]).split(" - ")[0] for d in cands if d["room_id"] in runtime_rooms}) if any(d["room_id"] in runtime_rooms for d in cands) else [],
            "unresolved_questions": unresolved,
            "evidence_status": "STATICALLY_CONFIRMED" if reg["mapping_status"] == "mapped" else ("MAP_REFERENCE" if reg["mapping_status"] == "ambiguous" else "MAP_REFERENCE"),
        })

    rooms_rows = []
    for room_id in range(50):
        d = desc_by_room[room_id]
        reg = room_to_region[room_id]
        rooms_rows.append({
            "room_id": room_id,
            "room_hex": f"0x{room_id:02X}",
            "region_id": reg["id"],
            "region_name": reg["name"],
            "crosswalk_confidence": reg["confidence"],
            "rom_description_pointer": d.get("description_text_pointer"),
            "rom_description_text": d.get("decoded_text"),
            "world_graph_status": wg_room_status.get(room_id),
            "game_ir_scene": room_to_scene.get(room_id),
            "runtime_status": room_runtime_status(room_id),
        })
    assert len(rooms_rows) == 50

    # World graph reconciliation
    wg_recon = _reconcile_world_graph(world_graph, inventory, desc_by_room)

    crosswalk = {
        "schema": "rom-inspector-phase13a-region-room-crosswalk/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "method": "Guide region (Yolkfolk NES map category) -> candidate ROM room IDs. Candidate rooms are identified by the ROM room header description text (bank 1) and static exit-list/scripted-transition topology from the Phase 7 inventory; runtime and Game IR status come from Phase 12 artifacts. Regions are not forced one-to-one: one category may span several rooms and one room may be a candidate for several categories.",
        "normal_room_definition": "T01 room headers for room IDs 0x00-0x31 (50 standard headers). T01 index 0x32 is a non-header anomaly; exit-list targets outside 0x00-0x31 (0x7A-0x7F stubs, 0x32/0x33 specials) are not normal rooms.",
        "regions": crosswalk_regions,
        "rooms": rooms_rows,
        "coverage": {
            "normal_rooms_total": 50,
            "rooms_in_crosswalk": len(rooms_rows),
            "rooms_with_rom_description_text": sum(1 for r in rooms_rows if r["rom_description_text"]),
            "rooms_mapped_to_exactly_one_region": len(room_to_region),
            "guide_regions_total": len(crosswalk_regions),
            "regions_mapped": sum(1 for r in crosswalk_regions if r["mapping_status"] == "mapped"),
            "regions_ambiguous": sum(1 for r in crosswalk_regions if r["mapping_status"] == "ambiguous"),
            "regions_unresolved": sum(1 for r in crosswalk_regions if r["mapping_status"] == "unresolved"),
            "rooms_with_runtime_observation": len(runtime_rooms),
            "rooms_with_game_ir_scene": len(room_to_scene),
            "rooms_static_only": 50 - len(runtime_rooms),
        },
        "world_graph_reconciliation": wg_recon,
    }

    # ------------------------------------------------------------------
    # 4. Quest dependency graph
    # ------------------------------------------------------------------
    valid_item_ids = set(item_by_id) | {"ALL_MAGIC_STARS"}
    quests = []
    for q in KD.QUESTS:
        edges = []
        for e in q["edges"]:
            for endpoint in (e["from_node"], e["to_node"], e["required_item"]):
                assert endpoint in valid_item_ids or endpoint.startswith("GUIDE-CHAR-") or endpoint.startswith("QUEST-"), f"quest {q['id']} edge {e['id']} bad endpoint {endpoint}"
            rom_ev = e["rom_evidence"]
            status = e["evidence_status"]
            if e.get("unresolved") and status == "GUIDE_REPORTED" and any("CONFLICTING_EVIDENCE" in x for x in e.get("notes", "")):
                pass
            edges.append({
                "edge_id": e["id"],
                "from_node": e["from_node"],
                "to_node": e["to_node"],
                "required_item": e["required_item"],
                "trigger_condition": e["trigger_condition"],
                "item_consumption_or_persistence": e["item_consumption"],
                "resulting_world_state_change": e["resulting_world_state"],
                "reward": e["reward"],
                "transition": e["transition"],
                "source_id": "KGifford-GameFAQs-1998",
                "source_url": KD.SOURCE_URLS["KGifford-GameFAQs-1998"],
                "source_section": e["source_section"],
                "edition_scope": e.get("edition_scope", BOTH),
                "evidence_status": status,
                "rom_evidence": rom_ev,
                "notes": e.get("notes", ""),
                "unresolved": e.get("unresolved", []),
            })
        nodes = []
        for n in q["nodes"]:
            if n in item_by_id:
                nodes.append({"node_id": n, "kind": "item", "label": item_by_id[n]["name"], "edition_scope": item_by_id[n]["edition_scope"]})
            elif n.startswith("GUIDE-CHAR-"):
                ch = next(c for c in KD.CHARACTERS if c["id"] == n)
                nodes.append({"node_id": n, "kind": "character", "label": ch["name"], "edition_scope": BOTH})
            else:
                nodes.append({"node_id": n, "kind": "gate_or_location", "label": n, "edition_scope": BOTH})
        quests.append({
            "quest_id": q["id"], "name": q["name"], "summary": q["summary"],
            "guide_sections": q["guide_sections"], "edition_scope": BOTH,
            "nodes": nodes, "edges": edges, "unresolved": q["unresolved"],
        })

    quest_schema_extra = _augment_quest_graph(quests, item_by_id)
    quest_graph = {
        "schema": "rom-inspector-phase13a-quest-dependency-graph/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "method": "Guide-derived quest edges from KGifford (via research document). Each edge keeps required item, trigger, consumption/persistence, resulting state, reward and transition; 'not_specified_by_source' is used wherever the FAQ is silent. ROM evidence attached to an edge is static placement/decoding only unless explicitly marked RUNTIME_OBSERVED/IR/DIFFERENTIALLY_VERIFIED.",
        "item_consumption_vocabulary": {
            "not_specified_by_source": "The source does not state whether the item is consumed or kept.",
            "claimed_preserved_by_dropping": "Source says the egg is dropped and left in the lair before exiting (mechanics not specified); no runtime observation.",
        },
        "node_vocabulary": ["item", "character", "gate_or_location"],
        "quests": quests,
        "conflicts_register": quest_schema_extra["conflicts"],
        "summary": {
            "quest_count": len(quests),
            "edge_count": sum(len(q["edges"]) for q in quests),
            "edges_with_rom_static_evidence": sum(1 for q in quests for e in q["edges"] if e["rom_evidence"]),
            "edges_with_runtime_evidence": 0,
            "edges_by_evidence_status": _count([e["evidence_status"] for q in quests for e in q["edges"]]),
            "edges_with_not_specified_consumption": sum(1 for q in quests for e in q["edges"] if e["item_consumption_or_persistence"] == "not_specified_by_source"),
            "items_referenced": len({e["required_item"] for q in quests for e in q["edges"]} - {"ALL_MAGIC_STARS"}),
            "guide_claimed_quests": len(quests),
        },
    }

    # ------------------------------------------------------------------
    # 5. Write datasets
    # ------------------------------------------------------------------
    write_json(DOCS / "GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json", registry)
    write_json(DOCS / "GAMEPLAY_KNOWLEDGE_CATALOG.json", catalog)
    write_json(DOCS / "GAMEPLAY_REGION_ROOM_CROSSWALK.json", crosswalk)
    write_json(DOCS / "GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json", quest_graph)

    # Evidence summaries
    write_json(EVID / "world_graph_reconciliation.json", wg_recon)

    claims_audit = {
        "schema": "rom-inspector-phase13a-claims-audit/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "claims_total": len(all_claims),
        "claims_by_evidence_status": dict(sorted(status_hist.items())),
        "claims_by_source": {k: v for k, v in sorted(source_claim_counts.items()) if v},
        "guide_reported_claims_total": status_hist.get("GUIDE_REPORTED", 0) + status_hist.get("MAP_REFERENCE", 0),
        "promotion_rule": "Guide-derived claims remain GUIDE_REPORTED/MAP_REFERENCE. Stronger statuses are attached only to separate records backed by independent static/runtime/IR evidence, and every such record cites an internal source.",
        "differentially_verified_claims": sorted(
            [{"claim_id": c["claim_id"], "subject_id": c["subject_id"], "statement": c["statement"]} for c in all_claims if c["evidence_status"] == "DIFFERENTIALLY_VERIFIED"],
            key=lambda x: x["claim_id"]),
        "guide_claims_with_edition_scope": sum(1 for c in all_claims if c["evidence_status"] in ("GUIDE_REPORTED", "MAP_REFERENCE") and c["edition_scope"]),
        "claims_missing_source": [c["claim_id"] for c in all_claims if not c.get("source_id") or not c.get("source_url") or not c.get("source_section")],
    }
    write_json(EVID / "claims_audit.json", claims_audit)

    evidence_manifest = {
        "schema": "rom-inspector-phase13a-evidence-manifest/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "files": {},
    }
    for name in ["rom_identity.json", "rom_item_text_table.json", "rom_t13_item_records.json", "rom_room_descriptions.json",
                 "rom_hidden_secret_table.json", "rom_exit_graph.json", "edition_verification.json", "source_retrieval_log.json"]:
        p = EVID / name
        evidence_manifest["files"][name] = {"sha256": sha256_file(p), "size": p.stat().st_size}
    write_json(EVID / "rom_evidence_manifest.json", evidence_manifest)

    # ------------------------------------------------------------------
    # 6. Coverage matrix and backlog (Markdown)
    # ------------------------------------------------------------------
    write_text(DOCS / "GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md", _coverage_matrix_md(catalog, crosswalk, quest_graph, edition_ver, secrets, world_graph))
    write_text(DOCS / "GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md", _backlog_md(catalog, crosswalk, quest_graph, edition_ver, secrets, wg_recon))

    print("catalog items:", len(guide_items), "rom-only:", len(rom_only_items), "claims:", len(all_claims))
    print("claims by status:", dict(sorted(status_hist.items())))
    print("crosswalk coverage:", crosswalk["coverage"])
    print("world graph:", {k: v for k, v in wg_recon["summary"].items()})


def _count(seq) -> dict:
    out: dict = {}
    for x in seq:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items()))


def _reconcile_world_graph(world_graph: dict, inventory: dict, desc_by_room: dict) -> dict:
    """Compare the Phase 12 world graph (15 edges) with the complete static room graph."""
    exit_lists = inventory["exit_lists"]
    scripted = inventory["scripted_transitions"]
    # static keys
    static_exit = {}
    for room_hex, recs in exit_lists.items():
        src = int(room_hex, 16)
        for r in recs:
            # include $FF-target records for matching (world graph models room 0 top $C73C
            # -> 255 as an unresolved stub); $FF is excluded from the "missing" list below.
            key = ("exit", src, r["target_room"], r["record_cpu"])
            static_exit[key] = r
    static_script = {("scripted", t["source_room"], t["dest_room"], t["record_index"]): t for t in scripted}

    matched_exit_keys = set()
    matched_script_keys = set()
    existing_checks = []
    dup_keys = {}
    for e in world_graph["edges"]:
        kind = e.get("kind", "")
        src = e.get("source_room")
        tgt = e.get("target_room")
        matched_key = None
        if kind.startswith("scripted_transition"):
            ridx = e.get("record_index")
            key = ("scripted", src, tgt, ridx)
            if key in static_script:
                matched_key = key
                matched_script_keys.add(key)
        else:
            cpu = e.get("record_cpu") or e.get("list_pointer_cpu")
            key = ("exit", src, tgt, cpu)
            if key in static_exit:
                matched_key = key
                matched_exit_keys.add(key)
            else:
                # try by (src,tgt) with matching threshold if record_cpu ambiguous
                for k, r in static_exit.items():
                    if k[0] == "exit" and k[1] == src and k[2] == tgt and e.get("threshold") == r["threshold"]:
                        matched_key = k
                        matched_exit_keys.add(k)
                        break
        dup_keys.setdefault(matched_key, []).append(e["edge_id"]) if matched_key else None
        existing_checks.append({
            "edge_id": e["edge_id"], "kind": kind, "source_room": src, "target_room": tgt,
            "world_graph_reachability": e.get("reachability") or e.get("classification"),
            "modeled": bool(e.get("modeled")),
            "static_counterpart_found": matched_key is not None,
            "static_counterpart": (None if matched_key is None else (
                {"type": "scripted_transition", "record_index": matched_key[3], "cpu": static_script[matched_key]["cpu_address"]}
                if matched_key[0] == "scripted" else
                {"type": "exit_list", "list_index": static_exit[matched_key]["list_index"], "record_cpu": matched_key[3], "threshold": static_exit[matched_key]["threshold"]})),
        })

    duplicates = {str(k): v for k, v in dup_keys.items() if len(v) > 1}
    missing_exit = [{"source_room_hex": f"0x{k[1]:02X}", "target_room_hex": ("0x%02X" % k[2]) if k[2] < 0x7A else hex(k[2]),
                     "list_index": r["list_index"], "record_cpu": r["record_cpu"], "threshold": r["threshold"],
                     "is_special_stub_target": k[2] >= 0x7A or k[2] in (0x32, 0x33)}
                    for k, r in static_exit.items() if k not in matched_exit_keys and k[2] != 0xFF]
    missing_script = [{"record_index": k[3], "cpu_address": t["cpu_address"], "source_room_hex": t["source_room_hex"],
                       "dest_room_hex": t["dest_room_hex"], "trigger_x": t["trigger_x"], "trigger_y": t["trigger_y"]}
                      for k, t in static_script.items() if k not in matched_script_keys]

    # edges observed in world graph that are NOT statically defined at all
    unmatched_wg = [c["edge_id"] for c in existing_checks if not c["static_counterpart_found"]]

    hygiene = []
    for key, val in world_graph.get("rooms", {}).items():
        if not isinstance(val, dict) or val.get("room_id") is None:
            hygiene.append(f"rooms key '{key}' has no room_id value ({type(val).__name__}); ignored when compiling room status.")
    if any(e["edge_id"] == "room0f_bottom_to_room13" and e.get("target_room") == 19 for e in world_graph["edges"]):
        hygiene.append("edge_id 'room0f_bottom_to_room13' targets target_room 19 (0x13 = The Rapids / Crystal Falls room); the scene id 'room_13' is room_id 13 (0x0D). Edge id and scene id use different numbering conventions - naming hazard only; data target_room 19 matches the static record $C76C correctly.")
    if any(e["edge_id"] == "room0f_bottom_to_room11" and e.get("target_room") == 17 for e in world_graph["edges"]):
        hygiene.append("edge_id 'room0f_bottom_to_room11' targets target_room 17 (0x11 = countryside room); consistent with static record $C76F.")

    summary = {
        "world_graph_edges_total": len(world_graph["edges"]),
        "world_graph_edges_matching_static": sum(1 for c in existing_checks if c["static_counterpart_found"]),
        "world_graph_edges_without_static_counterpart": len(unmatched_wg),
        "distinct_static_transitions_represented": len(matched_exit_keys) + len(matched_script_keys),
        "duplicate_world_graph_edges_for_same_static_record": len(duplicates),
        "static_exit_list_transitions_total": sum(1 for k in static_exit if k[2] != 0xFF),
        "static_exit_list_transitions_in_world_graph": sum(1 for k in matched_exit_keys if k[2] != 0xFF),
        "static_exit_list_ff_target_records_in_world_graph": sum(1 for k in matched_exit_keys if k[2] == 0xFF),
        "static_exit_list_transitions_missing_from_world_graph": len(missing_exit),
        "missing_exit_list_edges_pointing_to_special_stubs_or_specials": sum(1 for m in missing_exit if m["is_special_stub_target"]),
        "static_scripted_transitions_total": len(static_script),
        "static_scripted_transitions_in_world_graph": len(matched_script_keys),
        "static_scripted_transitions_missing_from_world_graph": len(missing_script),
        "conflicts_between_world_graph_and_static": 0,
    }
    return {
        "schema": "rom-inspector-phase13a-world-graph-reconciliation/1",
        "phase": KD.PHASE,
        "generated": KD.GENERATED,
        "source_rom_sha256": ROM_SHA256,
        "inputs": {
            "world_graph": "output/semantic-model-v2/phase-12/evidence/world_graph.json",
            "static_inventory": "output/semantic-model-v2/phase-7/room_descriptor_inventory.json",
        },
        "method": "Every Phase 12 world-graph edge is matched to a static exit-list record or $A5E1 scripted-transition record by (source room, target room, record CPU / record index). Every static transition not represented in the world graph is listed as missing. No world-graph edge is added, removed or promoted; no runtime-observation status is assigned to static edges.",
        "existing_edge_checks": existing_checks,
        "duplicates": duplicates,
        "static_edges_missing_from_world_graph": {"exit_list": missing_exit, "scripted_transitions": missing_script},
        "unmatched_world_graph_edges": unmatched_wg,
        "conflicts": [],
        "data_hygiene_observations": hygiene,
        "externally_informed_connections_not_in_world_graph": [
            {"connection": "Village rooms 0x08-0x0E <-> hut interiors 0x06/0x04/0x01/0x05/0x07/0x02/0x00/0x03 (scripted $A5E1 records 1-16)", "guide_basis": "KGifford item locations (Dizzy's house/Dylan's hut/Daisy's house/Meeting hall/Dora's house/Grand Dizzy's house/Dozy's hut/Denzil's house)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "Keldor streets 0x1D/0x1E/0x1F <-> tunnels 0x25-0x2B (scripted records 17-30)", "guide_basis": "KGifford Keldor ASCII map summary", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "Village base 0x0F -> Rapids 0x13 (left, threshold 500) / countryside 0x11 (right)", "guide_basis": "Yolkfolk region index (The Rapids, The Road/countryside)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "0x12 Carber Bay -> 0x15 -> 0x16 -> 0x31 ocean chain; 0x18 -> 0x17 graveyard; 0x17 -> 0x1E Bridge St", "guide_basis": "Yolkfolk region index (Beach Area, Graveyard Area, Keldor Town)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "0x1F Dock St <-> 0x1A pirate ship upper decks -> 0x19/0x1B -> 0x1C hull -> 0x1D Castle St", "guide_basis": "Yolkfolk region index (Blackheart's Pirate Ship)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "0x11/0x12/0x18/0x2D mine chain: 0x11 -> 0x2D -> 0x2E -> 0x2F", "guide_basis": "Yolkfolk region index (Mine Area); KGifford item locations (in mine)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "0x18 top -> 0x21 Zaks' cloud castle (threshold 1500); 0x21 <-> 0x20/0x32; 0x20 -> 0x24; 0x22 <-> 0x23 <-> 0x24", "guide_basis": "Yolkfolk region index (Zaks' Castle)", "classification": "STATICALLY_DEFINED_NOT_IN_WORLD_GRAPH", "promoted": False},
            {"connection": "Special stubs 0x7A-0x7F dynamic room selection (0x7B from 0x22, 0x7C from 0x1D, 0x7D from 0x2E, 0x7E from 0x13/0x1E, 0x7F from 0x1A, 0x7A from 0x00)", "guide_basis": "KGifford item gates (portcullis, trolls' castle, closed mine, Zaks' castle access)", "classification": "STATIC_STUB_DYNAMIC_CONDITIONS_UNRESOLVED", "promoted": False},
        ],
        "promotion_rule": "No edge was added to the world graph and no external/static connection was promoted to runtime-observed in Phase 13A.",
        "summary": summary,
    }


def _augment_quest_graph(quests: list[dict], item_by_id: dict) -> dict:
    conflicts = []
    for q in quests:
        for e in q["edges"]:
            if "CONFLICTING_EVIDENCE" in e.get("notes", ""):
                conflicts.append({
                    "id": f"QCONF-{e['edge_id']}", "quest_id": q["quest_id"], "edge_id": e["edge_id"],
                    "description": e["notes"], "evidence_status": "CONFLICTING_EVIDENCE",
                })
    return {"conflicts": conflicts}


def _coverage_matrix_md(catalog, crosswalk, quest_graph, edition_ver, secrets, world_graph) -> str:
    c = catalog["counts"]
    cov = crosswalk["coverage"]
    wgr = crosswalk["world_graph_reconciliation"]["summary"]
    L = []
    L.append("# Gameplay Knowledge Coverage Matrix (Phase 13A)")
    L.append("")
    L.append("**Phase:** 13A — Gameplay Knowledge Integration  ")
    L.append("**Date:** 2026-12-26  ")
    L.append("**Target ROM SHA-256:** `" + ROM_SHA256 + "`  ")
    L.append("**Target edition:** NES Aladdin Compact Cartridge (1993) — statically confirmed (see `output/semantic-model-v2/phase-13a/evidence/edition_verification.json`)")
    L.append("")
    L.append("Coverage legend: **Guide** = external guide coverage (KGifford / Yolkfolk / Helpline); **Map** = Yolkfolk NES map availability; **Static ROM** = Phase 13A ROM static extraction (item text table, T13 placement, room description, code); **Runtime** = natural-input observation in Phases 9-12; **Game IR** = represented in Game IR v0.12.0; **Differential** = verified against MesenCE reference captures in Phases 9-12. `—` means none/unavailable. This matrix is generated by `tools/game_ir/build_phase13a_knowledge.py` from the four Phase 13A JSON datasets.")
    L.append("")
    L.append("## 1. Headline numbers")
    L.append("")
    L.append("| Measure | Value |")
    L.append("|---|---|")
    L.append(f"| Guide items (KGifford catalogue) | {c['guide_items']} |")
    L.append(f"| ROM item-name text records | {c['rom_item_text_records']} (matched to guide items {c['rom_item_texts_matched_to_guide_items']}, ROM-only {c['rom_item_texts_rom_only']}, unmatched placeholder {c['rom_item_texts_unmatched']}) |")
    L.append(f"| T13 pickup records | {c['t13_records']} (item-text pointer resolved {c['t13_records_with_resolved_item_text']}/{c['t13_records']}) |")
    L.append(f"| Items with static room placement | {c['items_with_static_room_placement']}/{c['guide_items']} |")
    L.append(f"| Items with use naturally observed | {c['items_use_naturally_observed']} |")
    L.append(f"| Items differentially verified | {c['items_differentially_verified']} |")
    L.append(f"| Guide regions (Yolkfolk NES categories) | {cov['guide_regions_total']} (mapped {cov['regions_mapped']}, ambiguous {cov['regions_ambiguous']}, unresolved {cov['regions_unresolved']}) |")
    L.append(f"| Normal ROM rooms in crosswalk | {cov['rooms_in_crosswalk']}/{cov['normal_rooms_total']} |")
    L.append(f"| Rooms observed in runtime (Phases 7-12) | {cov['rooms_with_runtime_observation']} |")
    L.append(f"| Rooms with Game IR scene | {cov['rooms_with_game_ir_scene']} |")
    L.append(f"| Hidden-secret star entries (ROM static) | {secrets['entry_count']} (star counter init {secrets['star_counter']['init_value']}) |")
    L.append(f"| World-graph edges matching static transitions | {wgr['world_graph_edges_matching_static']}/{wgr['world_graph_edges_total']} (distinct transitions {wgr['distinct_static_transitions_represented']}; duplicates {wgr['duplicate_world_graph_edges_for_same_static_record']}) |")
    L.append(f"| Static transitions missing from world graph | {wgr['static_exit_list_transitions_missing_from_world_graph']} exit-list + {wgr['static_scripted_transitions_missing_from_world_graph']} scripted |")
    L.append(f"| Quests / edges | {quest_graph['summary']['quest_count']} / {quest_graph['summary']['edge_count']} |")
    L.append(f"| Claims by status | {', '.join(f'{k}={v}' for k, v in c['claims_by_evidence_status'].items())} |")
    L.append("")
    L.append("## 2. Region coverage (14 Yolkfolk NES map categories)")
    L.append("")
    L.append("| Region | Map category | Guide | Map | Static ROM | Runtime | Game IR | Differential | Open questions |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in crosswalk["regions"]:
        rid = r["region_id"]
        reg_cat = next(x for x in catalog["regions"] if x["region_id"] == rid)
        map_col = "Category indexed; image not retrievable (placeholder link)"
        if r["candidate_room_details"]:
            rooms_txt = ", ".join(f"0x{d['room_id']:02X} ({d['confidence']})" for d in r["candidate_room_details"])
            static_col = f"Room description text + topology: {rooms_txt}"
        else:
            static_col = "No matching room description among the 50 normal rooms"
        runtime_col = "—" if not r["runtime_evidence"] else ("; ".join(r["runtime_evidence"]))
        ir_col = "—"
        rooms_with_ir = [d["room_id"] for d in r["candidate_room_details"] if d["game_ir_scene"]]
        if rooms_with_ir:
            ir_col = "Scenes: " + ", ".join(f"0x{x:02X}={room_to_scene_id(x)}" for x in rooms_with_ir)
        diff_col = "—"
        if any(x in (0x00, 0x0E, 0x0D, 0x0F) for x in [d["room_id"] for d in r["candidate_room_details"]]):
            diff_col = "Room 0x" + "/0x".join(f"{d['room_id']:02X}" for d in r["candidate_room_details"] if d["room_id"] in (0x00, 0x0E, 0x0D, 0x0F)) + " game logic differentially verified (Phases 9-12); other rooms —"
        oq = "; ".join(r["unresolved_questions"]) or "None recorded"
        L.append(f"| {md_escape(r['name'])} ({r['mapping_status']}, {r['confidence']}) | {md_escape(r['yolkfolk_map_category'])} | Yolkfolk overview / map category; KGifford place names | {map_col} | {md_escape(static_col)} | {md_escape(runtime_col)} | {md_escape(ir_col)} | {md_escape(diff_col)} | {md_escape(oq)} |")
    L.append("")
    L.append("Note: 'Differential' above refers to the room gameplay logic that happens to be verified, not to region-level verification; no external claim in this phase is DIFFERENTIALLY_VERIFIED.")
    L.append("")
    L.append("## 3. Item coverage (53 guide items + 1 ROM-only item)")
    L.append("")
    L.append("| ID | Item | Guide | Map | Static ROM | Runtime (natural) | Game IR | Differential | Open questions |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for it in catalog["items"] + catalog["rom_only_items"]:
        kid = it["knowledge_id"]
        rec = it["reconciliation"]
        if kid == "ROM-ITEM-001":
            guide_txt = "Not in KGifford catalogue (ROM-only item)"
        elif it["guide"]["edition_note"] != "Location differs":
            guide_txt = f"Location + purpose ({it['guide']['edition_note']})"
        else:
            guide_txt = "Location differs by edition; purpose recorded (gold + Aladdin claims kept separate)"
        rom_rooms = rec["rom_rooms"]
        static_col = "Text + placement: " + ", ".join(sorted({f"0x{r['room_id']:02X}@x{r['world_x']}" for r in it["rom_identity"]["t13_records"]})) if rom_rooms else "—"
        if it["rom_identity"]["t13_records"]:
            static_col += " (agreement: " + rec["location_agreement"] + ")"
        rt = rec["runtime_observations"]
        if not rt:
            runtime_col = "—"
        elif rec["use_naturally_observed"]:
            runtime_col = "Pickup observed + Use observed"
        else:
            runtime_col = "Pickup observed"
        ir = rec["game_ir"]
        ir_parts = []
        if ir["world_object_scenes"]:
            ir_parts.append("world_object in " + ",".join(ir["world_object_scenes"]))
        if ir["item_use_rules"]:
            ir_parts.append("rule " + ",".join(r["rule_id"] for r in ir["item_use_rules"]))
        ir_col = "; ".join(ir_parts) if ir_parts else "—"
        diff_col = "Yes (pickup" + (" + use" if rec["use_naturally_observed"] else "") + ")" if rec["differentially_verified"] else "—"
        oq = "; ".join(rec["open_questions"]) or "None recorded"
        L.append(f"| {kid} | {md_escape(it['name'])} | {md_escape(guide_txt)} | Not retrievable (placeholder) | {md_escape(static_col)} | {md_escape(runtime_col)} | {md_escape(ir_col)} | {md_escape(diff_col)} | {md_escape(oq)} |")
    L.append("")
    L.append("Agreement values: consistent / consistent_with_caveat / consistent_with_corroboration / wording_differs / conflict / not_comparable. `conflict` rows (crossbow, crowbar, cymbals) carry a CONFLICTING_EVIDENCE claim.")
    L.append("")
    L.append("## 4. Quest coverage (12 guide-derived quest chains)")
    L.append("")
    L.append("| Quest | Guide | Map | Static ROM | Runtime | Game IR | Differential | Open questions |")
    L.append("|---|---|---|---|---|---|---|---|")
    for q in quest_graph["quests"]:
        edges = q["edges"]
        with_rom = sum(1 for e in edges if e["rom_evidence"])
        guide_txt = f"{len(edges)} edge(s), GUIDE_REPORTED"
        static_col = f"ROM static pointers on {with_rom}/{len(edges)} edge(s)"
        oq = "; ".join(q["unresolved"]) or "None recorded"
        L.append(f"| {md_escape(q['quest_id'] + ' ' + q['name'])} | {guide_txt} | Not retrievable | {static_col} | — (no quest step naturally observed) | — (no quest logic implemented) | — | {md_escape(oq)} |")
    L.append("")
    L.append("## 5. Mini-game coverage")
    L.append("")
    L.append("| Mini-game | Guide | Map | Static ROM | Runtime | Game IR | Differential | Open questions |")
    L.append("|---|---|---|---|---|---|---|---|")
    mg_notes = {
        "MINI-01": "Sliding-puzzle logic not located in ROM; trigger scrolls not identified.",
        "MINI-02": "Rapids mini-game logic not identified; room 0x13 not reconstructed.",
        "MINI-03": "No normal room mapped; requirement difference between gold and Aladdin documented.",
        "MINI-04": "Mine-cart exit 1-3 targets not documented/identified; only exit 4 (spade) noted.",
        "MINI-05": "Archery challenge and trolls' castle gate not identified.",
        "MINI-06": "40 stars beyond the 210 hidden-secret entries: source unresolved (possibly mini-games).",
    }
    for mg in catalog["minigames"]:
        st = "Static: " + "; ".join(mg["rom_static_evidence"]) if mg["rom_static_evidence"] else "— (not located in ROM static analysis)"
        L.append(f"| {md_escape(mg['knowledge_id'] + ' ' + mg['name'])} | KGifford + Yolkfolk description | Not retrievable | {md_escape(st)} | — | — | — | {md_escape(mg_notes[mg['knowledge_id']])} |")
    L.append("")
    L.append("## 6. Keldor topology coverage")
    L.append("")
    L.append("| Aspect | Guide (KGifford summary) | Static ROM | Runtime | Game IR | Open question |")
    L.append("|---|---|---|---|---|---|")
    L.append("| Streets Castle/Bridge/Dock (0x1D/0x1E/0x1F) | Named primary connectors | Room descriptions + exit lists | — | — | — |")
    L.append("| Seven tunnels 0x25-0x2B | Tunnel entrances are primary connectors | Descriptions + $A5E1 records 17-30 endpoints agree | — | — | — |")
    L.append("| Shopkeeper | On the lower street | Named on Castle Street (0x1D) description | — | — | 'Lower street' wording not verifiable from text |")
    L.append("| Portcullis to trolls' castle | Near Castle Street | Stub 0x7E in Bridge St (0x1E) top exit list; stub static targets include 0x2C | — | — | CONFLICT/UNRESOLVED: guide says near Castle Street |")
    L.append("| Graveyard / pirate ship / Rapids / village exits | Stated as exits | 0x1E->0x17, 0x1F->0x1A, 0x1D->0x13, 0x13->0x0F | — | — | — |")
    L.append("")
    L.append("## 7. World Graph reconciliation coverage")
    L.append("")
    L.append(f"- Phase 12 world graph edges: **{wgr['world_graph_edges_total']}**, all matching a static transition ({wgr['world_graph_edges_matching_static']}); distinct static transitions represented: **{wgr['distinct_static_transitions_represented']}** (records 6 and 14 are each represented twice: `room13_scripted_*` and `room13_a5e1_record*`).")
    L.append(f"- Static exit-list transitions (target != $FF): **{wgr['static_exit_list_transitions_total']}** total, **{wgr['static_exit_list_transitions_in_world_graph']}** in world graph, **{wgr['static_exit_list_transitions_missing_from_world_graph']}** missing (of which {wgr['missing_exit_list_edges_pointing_to_special_stubs_or_specials']} point to special stubs/targets).")
    L.append(f"- Static scripted transitions ($A5E1, 31 records): **{wgr['static_scripted_transitions_in_world_graph']}** in world graph, **{wgr['static_scripted_transitions_missing_from_world_graph']}** missing.")
    L.append(f"- Conflicts between world graph and static evidence: **{wgr['conflicts_between_world_graph_and_static']}**.")
    L.append("- No world graph edge was added, removed or promoted in Phase 13A.")
    L.append("")
    return "\n".join(L) + "\n"


def room_to_scene_id(room_id: int) -> str:
    return {0: "room_0", 14: "room_0e", 13: "room_13", 15: "room_15"}.get(room_id, "")


def _backlog_md(catalog, crosswalk, quest_graph, edition_ver, secrets, wg_recon) -> str:
    items = [
        dict(prio=1, title="Aladdin mine elevator controller and wrench interaction", category="MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION",
             why="Primary edition discriminator and a core progression gate: the 1993 Aladdin ruleset uses one control machine fixed with the wrench so all elevators work.",
             have="STATIC: wrench item text 17 + T13 record 2 (room 0x11, x1382); item-use handler 31 ($BACC) acts only in room 0x2D and sets $0738-$073B to 1; rooms 0x10/0x2D/0x2E/0x2F descriptions; static exit topology 0x11 -> 0x2D -> 0x2E -> 0x2F.",
             missing_docs="No guide details the four elevator flags ($0738-$073B) individually or which elevator each flag enables.",
             missing_static="Which elevator each flag $0738-$073B gates (readers at bank13 $8F77 / bank0 $BAFC) is not yet traced end-to-end.",
             missing_impl="Rooms 0x10, 0x2D, 0x2E, 0x2F have no Game IR scene; item-use handler 31 is not modeled; no T13 world objects in those rooms.",
             missing_runtime="No natural capture has visited room 0x2D or picked up record 2 / used the wrench.",
             missing_verification="No differential comparison for the wrench handler or elevator flags.",
             next_action="Explore rooms 0x11 -> 0x2D with natural input (MesenCE); pick T13 record 2; use it at the control machine; confirm $0738-$073B = 1 and elevator usability; then plan a phase scene/rule for handler 31."),
        dict(prio=2, title="Medicine recipe and Grand Dizzy medicine quest", category="MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION",
             why="Confirms edition-specific recipe placement and a central quest chain.",
             have="STATIC: T13 records 6 (star plant, 0x0C), 5 (mushroom, 0x11), 4 (empty bottle, 0x0B), 3 (full bottle, 0x05), 55 (recipe, 0x05 = Grand Dizzy's hut), 48/49 (dragon egg, 0x05 and 0x2E); room 0x05 description mentions the cast iron cooking cauldron.",
             missing_docs="FAQ does not specify consumption of ingredients nor the exact cauldron trigger; recipe optionality is qualitative.",
             missing_static="Cauldron interaction code, handler for record 55 (index 0 = no-op RTS) and the spawn logic for record 3 are not decoded.",
             missing_impl="None of the related rooms (0x05, 0x0B, 0x0C, 0x11) has a Game IR scene; no quest or cauldron logic.",
             missing_runtime="No records of the quest have been picked up or used naturally.",
             missing_verification="No differential verification.",
             next_action="Reconstruct hut interiors starting with room 0x05 (Grand Dizzy's hut) and its T13 records 3/48/55; decode the cauldron check; capture natural pickup/use."),
        dict(prio=3, title="Salt and broken-bridge water-level interaction", category="MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION",
             why="Other edition-specific placement (beach right of ocean vs left of broken bridge) and a puzzle gate.",
             have="STATIC: salt T13 record 30 in room 0x12 at x2616 (far right of the 3,072 px Carber Bay beach), handler index 8 ($9B31); broken-bridge room 0x18 description 'grasslands near a broken bridge over a dangerous pond'; no salt record in 0x18.",
             missing_docs="FAQ describes the effect (put salt in water to raise the level and cross the log) but not the exact trigger area.",
             missing_static="Handler 8 ($9B31) not disassembled; water-level state variable and log crossing not identified.",
             missing_impl="Rooms 0x12/0x18 have no Game IR scene; no water-level interaction.",
             missing_runtime="No natural capture has visited room 0x12 or 0x18.",
             missing_verification="No differential verification.",
             next_action="Decode handler 8 and the room 0x18 script stream; add a natural route from room 0x13/0x0F or 0x17 into 0x12/0x18; observe pickup of record 30 and the broken-bridge use."),
        dict(prio=4, title="Dragon egg pickup and leave-behind behavior", category="MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION",
             why="Edition-specific Aladdin warning ('drop it and leave it in lair before exiting'); two egg placement records need explanation.",
             have="STATIC: egg text 39; T13 record 48 in room 0x05 (Grand Dizzy's hut) x148; record 49 in room 0x2E (mine near railway track) x1680, y160; handler index 0.",
             missing_docs="FAQ gives the Aladdin warning but not the exact drop/leave mechanics or what happens if carried out.",
             missing_static="The dragon encounter and any egg-drop handler/flag are not decoded; record 49's role is a hypothesis.",
             missing_impl="Rooms 0x05/0x2E have no Game IR scene.",
             missing_runtime="Not observed.",
             missing_verification="Not verified.",
             next_action="Decode the mine room 0x2E script/T02 entries and the dragon gate; natural-input probe room 0x2E; test pick record 49 / drop / exit behavior."),
        dict(prio=5, title="Mine Cart exits and item reachability", category="MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION",
             why="Mini-game with multiple exits that changes world access; gravedigger's spade is exit 4.",
             have="GUIDE: multiple exits; exit 4 gives access to the spade; Helpline: spade at far left of Bridge Street reachable after the mine cart game. STATIC: room 0x2E 'near the disused railway track' (low-confidence candidate); T13 spade record 42 in room 0x1E at x60, y78 (far left).",
             missing_docs="Only exit 4 is documented; other exit count/targets are not stated in the available sources; NES maps not retrievable.",
             missing_static="Mine-cart game code/mode entry not identified; special stub 0x7D (from 0x2E top, threshold 200) not decoded.",
             missing_impl="No game mode or room 0x2E scene.",
             missing_runtime="Not observed.",
             missing_verification="Not verified.",
             next_action="Decode the 0x2E script stream and special stub 0x7D; locate the mine-cart routine statically; then natural-input probe from room 0x2E."),
        dict(prio=6, title="Rapids -> waterfall -> rum sequence", category="MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION",
             why="NES-only 'Dizzy Down the Rapids' links the waterfall to rum access; region 0x13 is statically mapped but unexplored.",
             have="STATIC: room 0x13 'near the dangerous but glorious Crystal Falls of Swift River'; T13 rum record 63 (x428) and heavy bag of gold coins record 28 (x673) in 0x13; exit topology 0x0F bottom-left (threshold 500) -> 0x13 -> 0x1D (Castle St).",
             missing_docs="Available guides do not describe the Rapids mini-game mechanics in detail (map 'The Rapids' has NES link only, but is a placeholder).",
             missing_static="Rapids mini-game logic and any special entry/exit flags not located.",
             missing_impl="Room 0x13 has no Game IR scene.",
             missing_runtime="Only reachability of room 0x13 was observed (Phase 12 probe_room15_left_exit commit 2421); no gameplay inside it.",
             missing_verification="Not verified.",
             next_action="Reconstruct room 0x13 from its header/map/collision; natural route 0x0F -> 0x13; identify the Rapids sequence entry."),
        dict(prio=7, title="Bubble Dizzy and Aladdin star coverage", category="MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION",
             why="Mini-game gated from the pirate ship; gold vs Aladdin star requirement difference; 250-star gate in the target ROM.",
             have="STATIC: star counter $0770 = 250 init ($F92A), decremented per hidden-secret star pickup ($FC74); 210 hidden-secret star entries in bank-13 tables; ROM stargate text. GUIDE: Bubble Dizzy entered from pirate ship; Aladdin requires action-stage stars; Yolkfolk says all mini-game stars must be collected.",
             missing_docs="No mapping of which rooms/mini-games award the 40 stars beyond 210 hidden secrets; Bubble Dizzy mechanics not in KGifford summary.",
             missing_static="Bubble Dizzy routine not located; how the remaining 40 stars are awarded (mini-games?) and the stargate check code not decoded; star table bit-recycling across 64 flag bits vs 210 entries unexplained.",
             missing_impl="Pirate ship rooms 0x19-0x1C have no Game IR scene.",
             missing_runtime="Not observed.",
             missing_verification="Not verified.",
             next_action="Trace all writes/decrements of $0770 and readers near the stargate; decode the 64-bit availability mapping for 210 secrets; locate the Bubble Dizzy entry from pirate-ship rooms."),
        dict(prio=8, title="Keldor tunnel topology", category="MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION",
             why="Explicitly requested topology reconciliation between KGifford's ASCII map and ROM transitions.",
             have="STATIC: 0x1D/0x1E/0x1F street descriptions + 0x25-0x2B tunnel descriptions agree with the 14 $A5E1 scripted transitions (records 17-30); exit links to graveyard/pirate ship/Rapids/village confirmed statically; shopkeeper named on Castle Street.",
             missing_docs="Full KGifford ASCII map not directly retrievable (GameFAQs 403); portcullis 'near Castle Street' vs static Bridge St stub 0x7E needs resolution.",
             missing_static="Special stub 0x7E dynamic conditions (portcullis) not decoded.",
             missing_impl="No Keldor room has a Game IR scene.",
             missing_runtime="Keldor rooms never visited in natural captures.",
             missing_verification="Not verified.",
             next_action="Reconstruct street rooms 0x1D/0x1E/0x1F and one tunnel via a natural route (e.g. from room 0x13 -> 0x1D), verify tunnel scripted transitions; decode stub 0x7E."),
        dict(prio=9, title="Pygmy cow behavior", category="MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION",
             why="Source explicitly leaves the use unresolved; must not be invented.",
             have="GUIDE: given by Dylan after caged Pogie; FAQ author reports no known use; not required to finish. STATIC: T13 record 46 in room 0x01 (Dylan's hut, x250, y240), handler index 19 ($918F).",
             missing_docs="FAQ gives no use; Yolkfolk describes a Mega Drive-only 'Prince's Secret Sign' Pigmy Cow bonus (16-bit, not applicable to the NES target ROM).",
             missing_static="Handler 19 ($918F) not disassembled - it may be a generic handler or may reveal a use; check statically before concluding.",
             missing_impl="Room 0x01 not reconstructed.",
             missing_runtime="Not observed; no use captured.",
             missing_verification="Not applicable yet.",
             next_action="Decode item-use handler 19 ($918F) and check whether record 46 maps to any use path; keep 'unknown' if no use exists."),
        dict(prio=10, title="Unmapped regions among the 50 normal rooms", category="MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS",
             why="14 Yolkfolk categories vs 50 normal rooms; three categories are not cleanly mapped and 44/50 rooms lack any runtime observation.",
             have="Crosswalk: 11 mapped, 1 ambiguous (Mine Cart Ride candidate 0x2E low confidence), 2 unresolved (Bubble Dizzy, The Other Side); every one of the 50 rooms has ROM description text and exactly one region assignment; 6 rooms have runtime observation (0x00, 0x0D, 0x0E, 0x0F + reachability-only 0x11, 0x13).",
             missing_docs="NES map images not retrievable (Yolkfolk placeholders); 'The Other Side' and Bubble Dizzy have no ROM room description match; 'The Road' literal name absent from ROM text.",
             missing_static="Room 0x31 (cave below ocean floor) is assigned to Beach Area but could be 'The Other Side'; rooms 0x10 and 0x2D share one description pointer $B664; 0x2C/0x30 reachability depends on stub 0x7E.",
             missing_impl="44 rooms lack Game IR scenes.",
             missing_runtime="44 rooms never visited (5 of the 6 visited have full scenes except 0x11/0x13 reachability-only).",
             missing_verification="Only 4 scenes have differential verification.",
             next_action="Try archived/site-map or Wayback retrieval for Yolkfolk NES maps; probe rooms by region priority (hut interiors -> village -> Keldor -> mine -> beach); extend the crosswalk when new evidence arrives."),
        dict(prio=11, title="Item-use jump table ($8C3D) handlers beyond 3 and 31", category="MISSING_STATIC_ANALYSIS + MISSING_IMPLEMENTATION",
             why="Most guide items are 'use'-type items (door keys, shovel, water bucket, lever handles, etc.). 64 T13 records reference handler indices; only handler 3 ($9FF0, record 59) is modeled and handler 31 ($BACC, wrench) is statically decoded in this phase; handlers 0 = RTS/no action.",
             have="STATIC: 40-entry jump table $8C3D decoded (handlers listed in catalog t13_record_index item_use_handler_cpu); handler index distribution per record available.",
             missing_docs="Guides describe item uses in prose only.",
             missing_static="Handlers 1,2,4-30,32-39 not disassembled.",
             missing_impl="No item-use rules except records 9 and 59.",
             missing_runtime="Only records 9 and 59 used naturally.",
             missing_verification="Only records 9 and 59 verified.",
             next_action="Disassemble handlers in priority order driven by progression (e.g. handler 1 door keys, 8 salt, 22 trapdoor etc.), classify them as key/door, quest reward or trigger handlers."),
        dict(prio=12, title="Placeholder/duplicate T13 records", category="MISSING_STATIC_ANALYSIS + MISSING_DOCUMENTATION",
             why="64 T13 records vs 53 guide items; understanding duplicates matters for quest modeling.",
             have="STATIC: T13 records 0/1 (room $FF dummy), 22-27 text 'NOTHING' (rooms 0x1F, 0x13, 0x22, 0x18, 0x0E, 0x18); duplicate texts: dragon egg records 48/49 (0x05, 0x2E), caged Pogie records 51/52 (0x0D, 0x0E); extra ROM-only ground elevator key record 59.",
             missing_docs="Guides do not mention 'NOTHING' records or duplicate placements.",
             missing_static="Meaning of 'NOTHING' records (score-only pickups? placeholder slots?) and the second placements not determined.",
             missing_impl="Records 22-27, 48, 49, 51, 52 not modeled.",
             missing_runtime="Not observed.",
             missing_verification="Not verified.",
             next_action="Check the $F2B0 pickup / handler path for 'NOTHING' records and handler 0 behavior; capture one naturally in room 0x0E (record 26 or 52 are in room 0x0E right side, reachable but not reached in Phase 11/12)."),
    ]
    L = []
    L.append("# Gameplay Knowledge Investigation Backlog (Phase 13A)")
    L.append("")
    L.append("**Phase:** 13A — Gameplay Knowledge Integration  ")
    L.append("**Date:** 2026-12-26  ")
    L.append("**Target ROM SHA-256:** `" + ROM_SHA256 + "`  ")
    L.append("")
    L.append("This backlog is **research/analysis work**, not an instruction to implement gameplay. Each entry separates what is *missing documentation*, *missing static analysis*, *missing implementation* (Game IR scene/runtime representation), *missing runtime observation* (natural-input capture) and *missing verification* (differential check against the reference emulator). Nothing in this phase implements or promotes any behavior.")
    L.append("")
    L.append("## Prioritized backlog (1-10 per Phase 13A mission, plus follow-ups)")
    L.append("")
    for it in items:
        L.append(f"### P{it['prio']}. {it['title']}")
        L.append("")
        L.append(f"- **Gap categories:** {it['category']}")
        L.append(f"- **Why it matters:** {it['why']}")
        L.append(f"- **Evidence in hand:** {it['have']}")
        L.append(f"- **Missing documentation:** {it['missing_docs']}")
        L.append(f"- **Missing static analysis:** {it['missing_static']}")
        L.append(f"- **Missing implementation (Game IR/runtime):** {it['missing_impl']}")
        L.append(f"- **Missing runtime observation:** {it['missing_runtime']}")
        L.append(f"- **Missing verification:** {it['missing_verification']}")
        L.append(f"- **Recommended next action:** {it['next_action']}")
        L.append("")
    L.append("## Cross-cutting notes")
    L.append("")
    L.append("- **Edition control:** the target ROM is statically confirmed as the 1993 Aladdin Compact Cartridge (250-star counter, Aladdin-only wrench + single control machine, Aladdin recipe/salt placements). Gold-cartridge claims (100 stars, four interacting mine toggles, gold locations) stay edition-scoped and must not be used as target-ROM facts.")
    L.append("- **Map retrieval:** Yolkfolk NES map links are placeholder assets; per-area map images remain missing documentation. No other-platform map may be substituted without an explicit edition label.")
    L.append("- **Item identity breakthrough (static):** T13 record bytes 7-8 resolve as a little-endian bank-1 CPU pointer to the item-name text record (64/64 records resolved), giving static item identity and placement for every T13 record. See `output/semantic-model-v2/phase-13a/evidence/rom_t13_item_records.json`.")
    L.append("- **World graph:** Phase 12 world graph (15 edges) is fully consistent with static transitions but represents only 13 distinct transitions; the static room graph has many more (see `GAMEPLAY_REGION_ROOM_CROSSWALK.json` -> `world_graph_reconciliation`).")
    L.append("- **Do not invent:** pygmy cow use, trampet extra use, rope reusability, item consumption semantics are preserved as source-unknown / source-claimed.")
    L.append("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
