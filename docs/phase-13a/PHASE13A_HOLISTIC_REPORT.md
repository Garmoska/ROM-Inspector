# Phase 13A — Holistic Report: Gameplay Knowledge Integration

**Project:** The Fantastic Adventures of Dizzy (NES) independent reconstruction
**Phase:** 13A — Gameplay Knowledge Integration (research, reconciliation and coverage analysis; **no implementation**)
**Date:** 2026-12-26
**Status:** **PASS** — all 8 Quality Gates PASS; all 14 Acceptance Criteria PASS
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged, verified before and after)
**Game IR:** v0.12.0 unchanged (`output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` SHA-256 `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`); schema unchanged (`e666b9128c75bc3a2b51fb712e8ed387e6bc5b84f4c3b7be0423ed7da93f6993`)
**Primary input:** `docs/DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md` (SHA-256 recorded in the source registry)

---

## 1. Executive summary

Phase 13A built a traceable bridge between external gameplay guides, the target NES ROM, existing static/runtime evidence, the current World Graph and Game IR, and the future reconstruction backlog. It is strictly additive: no Game IR semantics, schema, source module, ROM or protected artifact was modified.

Key results:

1. **Edition is statically confirmed as NES Aladdin Compact Cartridge (1993)** with high confidence from six independent static indicators (gold-RC comparison unavailable): the new-game star counter is initialised to **250** (`$F92A: LDA #$FA; STA $0770`, decremented by `$FC74` per hidden-secret star); the Aladdin-only **"A SOLID METAL WRENCH"** item text and T13 record 2 exist, and its item-use handler 31 (`$BACC`) acts only in room `$2D` and sets **all four** elevator-enable flags `$0738-$073B` to 1 in one action; the **medicine recipe** is placed in room `0x05` (Grand Dizzy's hut, "large cast iron cooking cauldron"); the **large bag of salt** is placed in room `0x12` (Carber Bay beach, `world_x` 2616 of 3,072 px — far right); the **inventory queue** (`$8AA4-$8AE2`) shifts picked-up items toward the rightmost slot. Movement speed cannot be compared without a gold ROM and is recorded as unresolved (it does not discriminate edition here).
2. **Item identity breakthrough (static, new in this phase):** the T13 pickup record bytes 7-8 are a little-endian pointer to the bank-1 item-name text record. The bank-1 item-name table (55 records, `$8067-$864F`) resolves **64/64** T13 records, giving every pickup record a static item name and a static room/x/y placement.
3. **External knowledge normalized** into four schema-validated, deterministic datasets: source registry (16 sources: 7 external + 9 internal evidence sources), knowledge catalogue (53 KGifford items + 1 ROM-only item, 55 ROM item texts, 64 T13 records, 8 edition differences, 15 characters, 14 regions, 6 mini-games, Keldor topology graph), region-room crosswalk (50/50 normal rooms, 14 regions), and quest dependency graph (12 quest chains, 32 edges). 293 claims are recorded with source ID, URL, section, edition scope, claim type and evidence status. 192 guide-derived claims remain `GUIDE_REPORTED`/`MAP_REFERENCE`; no guide claim was promoted.
4. **All 50 normal ROM rooms have a ROM description string** decoded from their bank-1 header pointer, giving direct static evidence for the crosswalk: 11 regions map with high/medium confidence, 1 is ambiguous (Mine Cart Ride — `0x2E` low-confidence candidate only), 2 stay explicitly unresolved (Bubble Dizzy, The Other Side). 44 rooms are static-only; 6 have runtime observation (0x00, 0x0D, 0x0E, 0x0F with Game IR scenes; 0x11 and 0x13 reachability-only by Phase 12 probes).
5. **World Graph reconciliation:** all 15 Phase-12 world-graph edges match a static transition (13 distinct transitions; scripted records 6 and 14 are each represented twice); 0 conflicts. The static room graph has **76 exit-list transitions (target ≠ `$FF`) and 31 scripted transitions**, of which the world graph represents 8 + 4. Missing edges are listed; none was added or promoted to runtime-observed.
6. **Map/walkthrough validation:** the Yolkfolk game archive page was fetched live (HTTP 200, 35,361 bytes, SHA-256 recorded); all 14 NES map links resolve to the same placeholder `assets/images/placeholders/generic.svg`, so **no NES map image was retrievable** and none was substituted. GameFAQs (KGifford) returned HTTP 403 anti-bot; KGifford content rests on the research-document transcription. A newly discovered corroborating source (Yolkfolk-hosted 1993 Codemasters Helpline transcript, "For All Versions") was fetched and used only as corroboration.
7. **Quality Gates:** QG1-QG8 **8/8 PASS**. **Acceptance Criteria:** AC1-AC14 **14/14 PASS**. Full test suite **439 passed, 0 failed, 0 skipped** (414 existing + 25 new Phase 13A tests).

**Explicit limitations:** no map image retrieved; KGifford FAQ not directly retrieved; only 5 T13 records have both a static placement and a natural runtime observation (9, 11, 60, 7, 59); only 2 item uses were naturally observed (records 9 and 59); the item-use handlers of 62 records remain undecoded (only handler 3 and handler 31 are decoded); the 40 stars beyond the 210 hidden-secret entries are unexplained; 44/50 rooms have no runtime observation; the gold-cartridge ruleset was not directly sampled. **No guide-derived claim is `DIFFERENTIALLY_VERIFIED`.**

---

## 2. Scope and methodology

**In scope (performed):** repository/evidence inventory; edition verification; external knowledge normalization with strict schemas; 14-region ↔ 50-room crosswalk; item and quest reconciliation; map/walkthrough validation; coverage matrix; prioritized investigation backlog; quality gates and tests. **Not performed (by design):** any Game IR/schema/runtime/source change, any new gameplay behavior, any ROM modification, any room reconstruction.

**Method:**
- Static ROM extraction (`tools/game_ir/build_phase13a_evidence.py`, read-only): bank-1 item-name text table, T13 record table, room description strings (via header bytes 16-17), hidden-secret tables, star-counter code, item-use jump table `$8C3D`, wrench handler disassembly context; cross-checked against the protected Phase 7 room inventory and Phase 12 Game IR / world graph.
- Knowledge normalization (`tools/game_ir/phase13a_knowledge_data.py`, `tools/game_ir/build_phase13a_knowledge.py`): guide content encoded with provenance and edition scope, merged with static evidence; deterministic output (sorted keys, fixed date string, no volatile fields).
- Validation (`tools/game_ir/validate_phase13a.py`): strict JSON Schema Draft 2020-12 validation + 68 referential-integrity checks.
- Quality gates (`tools/game_ir/run_phase13a_quality_gates.py`): preservation diff against a Stage 0 baseline, edition, provenance, crosswalk, catalogue, quest graph, world graph and reproducibility checks.
- Network retrieval (read-only GETs on 2026-12-26): logged in `output/semantic-model-v2/phase-13a/evidence/source_retrieval_log.json`.

---

## 3. Workstream 1 — Repository and evidence inventory (baseline)

Recorded before creating any Phase 13A file (`output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json`, SHA-256 `08a95266...a1a5`):

| Item | Value |
|---|---|
| Baseline files hashed (excluding `.pytest_cache`, `__pycache__`, `.git`, phase-13a dirs) | 7,351 |
| Protected artifacts (Phase 5-12 outputs, docs, `docs/game-ir`, `src/game_ir`, `input`) | 6,333 |
| ROM identity | SHA-256 `6bc07e1f…aa05`, 262,160 bytes, NES 2.0 mapper 71, 16 × 16 KiB PRG, 8 KiB CHR-RAM |
| Game IR | v0.12.0, 4 scenes (`room_0`, `room_0e`, `room_13`, `room_15`), 347 state variables, 23 procedures |
| Schema | Draft 2020-12, strict `additionalProperties:false`, `$id` 0.12.0 (canonical copy = docs copy) |
| World Graph | `output/semantic-model-v2/phase-12/evidence/world_graph.json` — 15 edges (6 modeled, 2 observed-unmodeled, 4 static-unresolved + 3 historical/duplicate), rooms 0/0x0E/0x0D/0x0F modeled |
| Room inventory | `output/semantic-model-v2/phase-7/room_descriptor_inventory.json` — 50 normal room headers (`0x00-0x31`), 50 room maps, 50 exit lists, 31 scripted transitions (`$A5E1`), special stubs `0x7A-0x7F`, T01 index `0x32` non-header anomaly |
| Existing item/object/script records in IR | T13 world objects: records 9 (room_0), 7/11/26/52/60 (room_0e), 18/51 (room_13), 17/33/37/56/59 (room_15); item-use rules: `room0.key_opens_door` (record 9), `room15.record59_lift_activate` (record 59) |
| Existing tests | 414 passed (Phase 12 final state) |

---

## 4. Edition verification evidence

Full evidence: `output/semantic-model-v2/phase-13a/evidence/edition_verification.json`. **Conclusion: NES Aladdin Compact Cartridge (1993), confidence high.** Six independent static indicators support Aladdin; none supports gold; one is non-discriminating.

| ID | Indicator | Expected gold (1991) | Expected Aladdin (1993) | Actual target-ROM evidence | Status | Confidence |
|---|---|---|---|---|---|---|
| ED-01 | Star total counter | 100 | 250 | `$F920-$F92F`: fills `$074F-$076E` with `$FF`, then `$F92A: LDA #$FA (250); STA $0770`. `$FC74-$FC8C`: XOR availability bit and `DEC $0770` on hidden-secret pickup. | STATICALLY_CONFIRMED | high |
| ED-02 | Wrench item presence | Not listed | Aladdin-only item | Bank-1 item text record 17 "A SOLID MmETAL / WwRENCH" ($8203); T13 record 2 in room `0x11` (`world_x` 1382, `screen_y` 120), handler index 31. | STATICALLY_CONFIRMED | high |
| ED-03 | Mine elevator control | 4 interacting toggle machines | 1 control machine + nearby item (wrench); then all elevators work | Handler 31 (`$BACC`) is reachable only when room == `$2D` (`CMP #$2D; BNE → RTS`) and sets `$0738, $0739, $073A, $073B` to 1 in one action on the `$F84C` hit. | STATICALLY_CONFIRMED | high |
| ED-04 | Medicine recipe location | In the mine | Grand Dizzy's house | T13 record 55 "AN OLD MmEDICINE / RECIPE" in room `0x05` (`world_x` 310); room `0x05` description pointer `$A293`: "IN GRAND dIZZY'S HUT NEAR A LARGE CAST IRON COOKING CAULDRON". | STATICALLY_CONFIRMED | high |
| ED-05 | Large bag of salt location | Left of broken bridge | Beach, right of ocean | T13 record 30 "A LARGE BAG / OF SALT" in room `0x12` (3,072 px wide, "AT CARBER BAY GAZING OVER GOLDEN SANDS AND PALM TREES") at `world_x` 2616; broken-bridge room is `0x18`, no salt record there. | STATICALLY_CONFIRMED | high |
| ED-06 | Inventory insertion | Earlier ordering | Picked-up item placed as far right as possible | Queue routine `$8AA4-$8AE2` iterates X = 3→0, copies slot X to X+1 when the slot timer hits `$19`, never shifts X = 3; Phase 10/12 natural captures show rightward shifts. | STATICALLY_CONFIRMED | medium (gold code not available for direct comparison) |
| ED-07 | Movement speed | Slower | Faster | Speed table present (`table.move_speed`, bank0 `$86F5-$8725`), exercised in captures; no gold ROM available for comparison. | UNRESOLVED | none |

Gold-cartridge facts (100 stars, four mine toggles, gold item locations, slower movement) are carried only with `edition_scope: ["NES_GOLD_1991"]` and `GUIDE_REPORTED` status; `rcarter2-Vizzed-2013` is edition-scoped gold and comparative-only. No gold-only fact was used as a target-ROM fact.

---

## 5. Source-quality assessment

| Source ID | URL | Retrieval 2026-12-26 | Edition scope | Authority / treatment | Used claims |
|---|---|---|---|---|---|
| `KGifford-GameFAQs-1998` | gamefaqs.gamespot.com/nes/587269-…/faqs/3004 | HTTP 403 anti-bot interstitial; content via research-document transcription | both NES editions, high confidence | Primary reference (items, quests, editions, mini-games, Keldor summary); edition qualifiers retained | 157 |
| `Yolkfolk-GameArchive` | yolkfolk.com/game/fantastic-dizzy-the-fantastic-adventures-of-dizzy/ | HTTP 200, 35,361 bytes, SHA-256 `1c7671b9…432c` | both, high | Primary map index + overview + mini-game list; fan archive; map images are placeholders | 29 |
| `Yolkfolk-HelplineTranscript-1993` | yolkfolk.com/…/Walkthrough_FantasticDizzyHelpline-38bc3584.txt | HTTP 200, 20,448 bytes, SHA-256 `3553291a…30aa` | "For All Versions – 19.8.93" → corroborating | Corroborates 250 stars, wrench at bridge near mine, recipe in Grand Dizzy's room, salt on beach, spade far-left Bridge Street; never sole proof | 6 |
| `rcarter2-Vizzed-2013` | vizzed.com/boards/thread.php?id=65819 | fetch failed (curl transfer error); via research doc | gold only (100 stars, four mine controls) | Comparative only; must not be imported as Aladdin facts | 0 |
| `Yolkfolk-Forum-Poster-2026` | yolkfolk.com/topic.php?id=6893 | HTTP 403 | candidate (PAL NES poster map) | Candidate only; not retrieved | 0 |
| `MobyGames-NES-Releases` | mobygames.com/game/3142/…/releases/nes/ | not attempted | both | Secondary corroboration of 1991/1993 releases | 0 |
| `RESEARCH-DOC-2026-12-26` | `docs/DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md` | local | both | Transcription carrier for KGifford/Yolkfolk content | 0 direct |

Plus internal evidence sources (`ROM-TARGET-6bc07e1f`, `PHASE13A-EVIDENCE`, `PROJECT-PHASE7-INVENTORY`, `PROJECT-PHASE12-GAME-IR`, `PROJECT-PHASE12-WORLD-GRAPH`, `PROJECT-PHASE9/10/11/12-REPORT`) used only for `STATICALLY_CONFIRMED` / `RUNTIME_OBSERVED` / `IR_IMPLEMENTED` / `DIFFERENTIALLY_VERIFIED` claims.

**Map retrieval result (Workstream 6):** the live Yolkfolk page lists all 14 NES map categories (Beach Area, Blackheart's Pirate Ship, Bubble Dizzy, Graveyard Area, Keldor Town, Keldor Castle Area, Mine Area, Mine Cart Ride, The Other Side, The Rapids, The Road, Yolkfolk Treehouse Village, Yolkfolk Treehouses: Interors, Zaks' Castle) but every NES link is the identical placeholder `assets/images/placeholders/generic.svg` (The Rapids has no 16-bit link). No map image was retrieved; no map from another platform or edition was substituted.

---

## 6. Normalized knowledge datasets

All four datasets are generated deterministically and validate with 0 errors against strict Draft 2020-12 schemas in `output/semantic-model-v2/phase-13a/schemas/` (`additionalProperties:false` recursively; 68/68 integrity checks).

| Deliverable | Records | Notes |
|---|---|---|
| `docs/phase-13a/GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json` | 7 external + 9 internal sources; 7-status vocabulary; retrieval summary | Every claim's `source_id` resolves; URLs/sections recorded |
| `docs/phase-13a/GAMEPLAY_KNOWLEDGE_CATALOG.json` | 53 guide items + 1 ROM-only item; 55 ROM item texts; 64 T13 index; 8 edition differences; 15 characters; 14 regions; 6 mini-games; Keldor topology; 293-claim index | Claims: GUIDE_REPORTED 178, MAP_REFERENCE 14, STATICALLY_CONFIRMED 76, RUNTIME_OBSERVED 6, IR_IMPLEMENTED 11, DIFFERENTIALLY_VERIFIED 5, CONFLICTING_EVIDENCE 3 |
| `docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json` | 14 regions; 50 rooms; coverage; world-graph reconciliation | 50/50 rooms, each with ROM description text and one region |
| `docs/phase-13a/GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json` | 12 quests; 32 edges; 2-entry conflicts register | 29/32 edges carry ROM static pointers; 0 runtime; 31/32 consumption `not_specified_by_source` |
| `docs/phase-13a/GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md` | Regions, items, quests, mini-games, Keldor, world-graph coverage | Generated from datasets |
| `docs/phase-13a/GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md` | 12 prioritized entries (10 per mission + 2 follow-ups) | Each separates missing documentation / static / implementation / runtime / verification |

Evidence artifacts under `output/semantic-model-v2/phase-13a/evidence/`: `rom_identity.json`, `rom_item_text_table.json`, `rom_t13_item_records.json`, `rom_room_descriptions.json`, `rom_hidden_secret_table.json`, `rom_exit_graph.json`, `edition_verification.json`, `source_retrieval_log.json`, `world_graph_reconciliation.json`, `claims_audit.json`, `rom_evidence_manifest.json`.

---

## 7. Item catalogue reconciliation

- **Identity mapping:** 55 bank-1 item-name text records (CPU `$8067-$864F`, file `0x4077-0x465F`) were extracted. T13 record bytes 7-8 resolve to these records **64/64** (including the 2 dummy records 0-1 → "NOTHING").
- **Guide coverage:** all **53** KGifford catalogue items match a ROM item-name text record (some with wording variants, e.g. "Gravedigger's rusty spade" vs ROM "A GRAVEDIGGERS MUDDY SPADE"; "Portcullis winch handle" vs "A PORTCULLIS WINCH WHEEL"). All 53 have at least one T13 placement record.
- **ROM-only item:** "THE KEY FOR THE GROUND ELEVATOR" (text 25, T13 record 59, room `0x0F` `world_x` 651) has no KGifford entry (the FAQ lists three elevator keys; the ROM has four elevator-key texts). It is the only item with `DIFFERENTIALLY_VERIFIED` behavior beyond the Dizzy door key: Phase 12 Scenario B naturally picks it (tick 1277) and uses it at the Room `0x0F` lift (tick 1597), modeled in IR (`room15.record59_lift_activate`).
- **Placement agreement (53 guide items):** consistent 43, consistent_with_caveat 1 (dry match, room `0x18` grasslands below the cloud castle), consistent_with_corroboration 1 (spade, room `0x1E` far left — matches the 1993 Helpline), wording_differs 5 (rope, straw, shamrock, aqualung, caged Pogie), **conflict 3** (crossbow, crowbar, cymbals — see §14).
- **Edition-specific locations:** salt record 30 is in room `0x12` far right (Aladdin); recipe record 55 is in room `0x05` Grand Dizzy's hut (Aladdin). Gold placements stay gold-scoped guide claims.
- **Runtime/IR/differential status of guide items:** 1 use naturally observed (Dizzy door key — record 9), 4 guide items differentially verified (pickups records 9/60/11/7 + 59 is ROM-only) → 4 guide items differentially verified; 1 modeled in IR (door key), 9 partially modeled (world object only: rope 7, Denzil elevator key 11, caged Pogie 51/52, plank 60, Daisy door key 18, Denzil door key 17, roast chicken 33, crossbow 37, snappy weed killer 56), 43 not modeled. The Room `0x0E` record 26 world object has the unmatched "NOTHING" text (not a guide item).
- **Unknowns preserved:** pygmy cow "no known use; not required to finish" (Yolkfolk's Mega Drive-only Pigmy Cow bonus is not NES evidence); trampet "no other use"; rope "described as reusable" kept as a testable guide claim; consumption semantics recorded as `not_specified_by_source` unless the guide states otherwise.
- **Duplicate placements:** dragon egg records 48 (room `0x05`, Grand Dizzy's hut) and 49 (room `0x2E`, mine near railway track); caged Pogie records 51 (room `0x0D`) and 52 (room `0x0E`), both `world_x` 2380, `screen_y` 240; "NOTHING" records 22-27.
- **Use understanding:** only handler 31 (wrench, `$BACC`) is statically decoded in this phase; handler 3 (`$9FF0`, room-table item handler for record 59) was decoded in Phase 12; handler 0 (`$8C2F`) is RTS/no-op. All other handler indices for the 64 records are listed with jump-table addresses but not interpreted.

---

## 8. Region-to-room crosswalk statistics

Method: ROM room header description text (bank 1) + static exit lists / `$A5E1` scripted transitions / special stubs; runtime and Game IR status from Phase 12 artifacts. See `GAMEPLAY_REGION_ROOM_CROSSWALK.json`.

| Region (Yolkfolk category) | Status | Confidence | ROM rooms | Key ROM description evidence |
|---|---|---|---|---|
| Beach Area | mapped | high | 0x12, 0x15, 0x16, 0x31 | Carber Bay golden sands; crystal clear waters of Carber Bay; under the sea near pirate galleon wreck; deep cave below ocean floor |
| Blackheart's Pirate Ship | mapped | high | 0x19, 0x1A, 0x1B, 0x1C | rigging / upper decks / deep into ship / hull of Blackheart the pirate's ship |
| Bubble Dizzy | **unresolved** | none | — | no matching room description; described as a mini-game entered from the pirate ship |
| Graveyard Area | mapped | high | 0x14, 0x17 | cold dark graveyard near old haunted church; eerie cave below the haunted graveyard |
| Keldor Town | mapped | high | 0x1D, 0x1E, 0x1F, 0x25-0x2B (10) | Castle Street (shopkeeper), Bridge St., Dock St.; seven tunnels between the streets |
| Keldor Castle Area | mapped | high | 0x2C, 0x30 | reception hall of the trolls' eerie castle; "this deadly castle" (paired by exits) |
| Mine Area | mapped | high | 0x10, 0x2D, 0x2E, 0x2F | diamond mines near elevator control machines (0x10/0x2D share `$B664`); disused railway track; deepest tunnels |
| Mine Cart Ride | **ambiguous** | low | candidate 0x2E only | mini-game category; only 0x2E mentions a railway track |
| The Other Side | **unresolved** | none | — | no ROM description match; category listed by Yolkfolk only |
| The Rapids | mapped | high | 0x13 | Crystal Falls of Swift River |
| The Road | mapped | medium | 0x11, 0x18 | countryside near old wooden bridge over Silver Stream; grasslands near broken bridge over dangerous pond (Yolkfolk overview: "The countryside") |
| Yolkfolk Treehouse Village | mapped | high | 0x08-0x0F (8) | treehouse village / paths near huts; base of the Yolkfolk's secret treehouse village |
| Yolkfolk Treehouses: Interiors | mapped | high | 0x00-0x07 (8) | Dizzy/Dylan/Daisy huts, Meeting Hall, Dora/Grand Dizzy/Dozy/Denzil huts |
| Zaks' Castle | mapped | high | 0x20-0x24 (5) | soft white clouds; Zaks' magical cloud castle; Zaks' tower; central/lower castle |

Coverage: **50/50** normal rooms in crosswalk with ROM description text; exactly one region assignment each; 11 mapped, 1 ambiguous, 2 unresolved; **6** rooms with runtime observation (0x00, 0x0D, 0x0E, 0x0F + reachability-only 0x11, 0x13), **4** rooms with Game IR scenes; **44** static-only.

---

## 9. Keldor topology reconciliation

The KGifford ASCII map itself was not directly retrieved (GameFAQs 403); only the research document's summary is encoded as `GUIDE_REPORTED` statements (Castle/Bridge/Dock Street + tunnel entrances as primary connectors, shopkeeper on the lower street, portcullis to trolls' castle near Castle Street, exits toward graveyard, pirate ship, Rapids, village). The ROM static graph corroborates all four exit directions and the connector set:

- 0x1D Castle Street ↔ 0x13 Rapids (exit lists; 0x13 top default → 0x0F village); 0x1E Bridge Street ↔ 0x17 Graveyard (threshold 190); 0x1F Dock Street ↔ 0x1A Pirate ship (threshold 100); 0x1E ↔ 0x1F.
- 14 scripted transitions (`$A5E1` records 17-30) link the three streets to the seven tunnels 0x25-0x2B; every tunnel's ROM description matches its street endpoints (e.g. 0x25 "between Dock St. and Castle St." ↔ records 29 (0x1D→0x25) and 30 (0x1F→0x25)).
- Shopkeeper is named in the Castle Street (0x1D) description; "lower street" is not verifiable from ROM text.
- **Unresolved:** the guide says the portcullis to trolls' castle is near Castle Street, but the static stub export `0x7E` is in Bridge Street's top exit list (default) and the Rapids bottom list; stub static targets include 0x2C (trolls' castle reception). Recorded as unresolved, not forced.

---

## 10. World Graph reconciliation

Full data: `GAMEPLAY_REGION_ROOM_CROSSWALK.json#world_graph_reconciliation` and `output/semantic-model-v2/phase-13a/evidence/world_graph_reconciliation.json`.

- Phase 12 world graph: **15 edges**, all **15/15** match a static exit-list record or `$A5E1` scripted record; **0 unmatched**; **0 conflicts**.
- **13 distinct static transitions** are represented; scripted records 6 and 14 are each represented twice (`room13_scripted_*` and `room13_a5e1_record*`).
- Static graph size: **121 exit-list records** in total, of which **76** have a real target (the other 45 carry the `$FF` no-target sentinel; one of those, `$C73C`, is modeled as the room-0 top stub), plus **31 scripted transitions**. World graph represents **8** of the 76 real exit-list transitions (+ the `$C73C` `$FF` record) and **4** of the 31 scripted transitions. Missing: **68 exit-list** (8 of them pointing to special stubs/specials `0x7A-0x7F`, `0x32`, `0x33`) and **27 scripted** transitions — all listed in the reconciliation artifact.
- Externally informed connections not in the world graph (village↔hut pairs, Keldor tunnels, village base→Rapids/countryside, beach chain, pirate ship chain, mine chain, Zaks' castle chain, special stubs) are listed with their guide basis and `promoted: false`. **No edge was added or promoted to runtime-observed.**
- Data-hygiene observations (not modified; Phase 12 artifact stays protected): the `rooms` map contains a `"room_13_"` key with null value; edge id `room0f_bottom_to_room13` targets `target_room` 19 (`0x13`) whereas scene id `room_13` is room 13 (`0x0D`) — naming hazard only, data matches static record `$C76C`.

---

## 11. Quest graph statistics

12 guide-derived chains, 32 edges, all `GUIDE_REPORTED` (source KGifford, URL + section on every edge): medicine (5 edges), Pogie→Dylan (2), Dora→Prince Clumsy→Crossbow (2), Denzil (3), Dozy (2), Blackheart/rum (4), Troll Castle/bridge kit (2), dragon egg (2), shamrock (1), shopkeeper/coin/bean (2), graveyard/spade/bucket/trampet (5), Zaks' Castle/final access (2). 29/32 edges carry static ROM pointers (item placement / code / ROM text); 0 edges have runtime evidence; 31/32 edges record consumption/persistence as `not_specified_by_source` (the remaining one is the Aladdin dragon-egg drop-and-leave warning, `claimed_preserved_by_dropping`). Conflicts register: `QCONF-QUEST-05-E1` (cymbals), `QCONF-QUEST-06-E2` (crowbar), `QCONF-QUEST-03-E1` (crossbow).

---

## 12. Coverage gaps (summary; full detail in the coverage matrix)

- **Items:** all 53 have static placement; only 1 guide item has a naturally observed use; 43/53 are not represented in Game IR at all.
- **Quests:** 12/12 guide-only; none observed or implemented.
- **Mini-games:** 6/6 guide-only; only the final-star gate and the mine-cart/room-0x2E link have static ROM pointers.
- **Regions:** 11 mapped (2 via medium/low interpretation), 2 unresolved, 1 ambiguous; 44/50 rooms static-only; 0 map images.
- **Mechanics discovered statically that are not yet modeled:** 250-star counter (`$0770`), 210 hidden-secret entries vs 64 availability bits (`$074F-$0756` with `$C200/$F918` wrap), 40 unaccounted stars, item-use handlers 1-30/32-39, special stubs `0x7A-0x7F` dynamic room selection, `$2D` room identity/wrench control-machine flow.

---

## 13. Conflicts and unresolved questions

| ID | Subject | Conflict / question | Treatment |
|---|---|---|---|
| CONF-1 | Crossbow (GUIDE-ITEM-020) | FAQ: given by Prince Clumsy after returning Dora; ROM: T13 record 37 pickup in room 0x0F (`world_x` 467, `screen_y` 240); no NPC/room text names Prince Clumsy | `CONFLICTING_EVIDENCE` claim; unresolved; needs runtime observation |
| CONF-2 | Very strong crowbar (GUIDE-ITEM-032) | FAQ: "right side of Bridge Street"; ROM: record 38 in 0x1E at `world_x` 60 (far left of 1,920 px) | `CONFLICTING_EVIDENCE` claim; unresolved |
| CONF-3 | Brass cymbals (GUIDE-ITEM-048) | FAQ: "area under bridge right of volcano"; ROM: record 58 in room 0x2D (mines near elevator control machines) at `world_x` 1800, `screen_y` 90 | `CONFLICTING_EVIDENCE` claim; unresolved |
| U-1 | Keldor portcullis | Guide: near Castle Street; static stub 0x7E export from Bridge Street (0x1E) top / 0x13 bottom | Unresolved |
| U-2 | Pygmy cow | FAQ: no known use; Yolkfolk Mega Drive-only bonus is 16-bit, not NES evidence | Preserved unknown |
| U-3 | 40 stars beyond 210 hidden secrets | 250 counter init vs 210 secret table entries; mini-game stars note (Yolkfolk) | Unresolved |
| U-4 | Star availability bit recycling | 8 flag bytes / 64 bits vs 210 entries via `$C200/$F918` wrap | Static fact recorded; semantics unexplained |
| U-5 | Rooms 0x10 vs 0x2D | Share description pointer `$B664`; 0x10 is 8 blocks wide | Unresolved relation |
| U-6 | Dragon egg record 49 in 0x2E | Candidate for Aladdin drop-and-leave-in-lair; hypothesis only | Unresolved |
| U-7 | Caged Pogie records 51/52 | Two placements (0x0D, 0x0E); relation to trap mechanic unknown | Unresolved |
| U-8 | "NOTHING" records 22-27 | Placeholder item text; meaning/handler unknown | Unresolved |
| U-9 | Movement speed / gold terrain | No gold ROM for comparison | Unresolved |
| U-10 | Bubble Dizzy, The Other Side, Mine Cart Ride | No (or only low-confidence) room mapping; maps not retrievable | Explicitly unresolved/ambiguous |
| U-11 | KGifford FAQ and NES map images | Not directly retrievable (403 / placeholders) | Recorded; transcription/map index only |
| U-12 | Rope reusability, item consumption, trampet extra use | Guide claims only | Preserved as guide-reported / unknown |

---

## 14. Quality Gates QG1..QG8

Record: `output/semantic-model-v2/phase-13a/quality-gates/phase13a_quality_gates.json` (per-gate `QG-01.json`..`QG-08.json`, logs alongside). **Result: 8/8 PASS.**

| QG | Title | Status | Key evidence |
|---|---|---|---|
| QG1 | Preservation | **PASS** | ROM SHA unchanged; baseline 7,351 files: 7,351 unchanged, 0 changed, 0 missing; 6,333/6,333 protected unchanged; all new files inside additive scopes; full pytest 439 passed, 0 failed, 0 skipped |
| QG2 | Edition correctness | **PASS** | `evidence/edition_verification.json`: target `NES_ALADDIN_1993`, confidence high; indicators ED-01..ED-06 support Aladdin; ED-07 unresolved; gold-only claims gold-scoped |
| QG3 | Source provenance | **PASS** | 293/293 claims have source ID, URL, section, edition scope, status; 0 external guide claims promoted; 0 claims missing source; 5 DIFFERENTIALLY_VERIFIED claims all internal and tied to records 9/59 |
| QG4 | Room crosswalk | **PASS** | 50/50 rooms, 50/50 ROM description text, exactly one region each; 14 regions (11 mapped, 1 ambiguous, 2 unresolved); every mapping has rationale + confidence |
| QG5 | Item catalogue | **PASS** | 53/53 guide items normalized; 64/64 T13 records resolved to item text; edition-specific locations preserved; pygmy-cow/trampet unknown uses and rope reusability preserved |
| QG6 | Quest graph | **PASS** | 12 quests, 32 edges; required item/trigger/consumption/state/reward/transition/evidence fields; all GUIDE_REPORTED; 3 conflicts registered |
| QG7 | World Graph reconciliation | **PASS** | 15/15 edges match static transitions (13 distinct; 2 duplicate pairs); 0 conflicts; 68 exit-list + 27 scripted missing transitions listed; no promotions |
| QG8 | Reproducibility | **PASS** | 4 datasets + 2 MD + 10 generated evidence files rebuild byte-identically; schemas validate; 68/68 integrity checks; 7/7 deliverables present; commands documented |

## 15. Acceptance Criteria AC1..AC14

| AC | Criterion | Status | Evidence |
|---|---|---|---|
| AC1 | Target ROM edition verified or uncertainty documented | **PASS** | 6 static Aladdin indicators; ED-07 unresolved documented; conclusion high confidence |
| AC2 | External source registry created | **PASS** | `GAMEPLAY_KNOWLEDGE_SOURCE_REGISTRY.json` (6 external + 9 internal sources, retrieval log) |
| AC3 | Complete guide-derived item catalogue normalized | **PASS** | 53 items + 1 ROM-only; 293 claims; provenance per claim |
| AC4 | Character and quest catalogue normalized | **PASS** | 15 characters with roles/claims; 12 quests / 32 edges |
| AC5 | Fourteen NES map categories represented | **PASS** | 14 `regions` in catalog + crosswalk (all 14 mapped-index entries in retrieval log) |
| AC6 | Mini-games and special sequences represented | **PASS** | 6 mini-games in catalog with claims + static evidence notes |
| AC7 | Keldor topology represented as a graph | **PASS** | guide nodes/statements + 13 static ROM links + comparison/open questions |
| AC8 | All 50 normal ROM rooms included in crosswalk | **PASS** | `rooms` length 50, ids 0-49, all with ROM description; coverage 50/50 |
| AC9 | Existing World Graph reconciled with external knowledge | **PASS** | 15/15 match, 13 distinct, duplicates, missing edges listed, 0 conflicts, external connections listed un-promoted |
| AC10 | Gameplay coverage matrix generated | **PASS** | `GAMEPLAY_KNOWLEDGE_COVERAGE_MATRIX.md` |
| AC11 | Prioritized investigation backlog generated | **PASS** | `GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md` (P1-P10 + 2 follow-ups, gap categories separated) |
| AC12 | No guide-derived claim silently promoted | **PASS** | validator checks: external claims only GUIDE_REPORTED/MAP_REFERENCE (or explicit CONFLICTING_EVIDENCE); strong claims cite internal sources |
| AC13 | Existing tests pass and protected artifacts unchanged | **PASS** | 439 passed (414 existing + 25 new), 0 failed; 6,333/6,333 protected unchanged; preservation PASS |
| AC14 | Complete holistic report produced | **PASS** | this report |

---

## 16. Tests and preservation results

- **Full test suite:** 439 passed, 0 failed, 0 errors, 0 skipped (run by QG1; JUnit XML `verification/pytest_results.xml`, summary `verification/test_results.json`, log `quality-gates/qg1_pytest.log`).
- **New Phase 13A tests (25):** `tests/game_ir/test_phase13a_knowledge.py` (19: strict schema validity, recursive strictness, validator pass, registry/retrieval evidence, catalogue completeness & unknowns, ROM-only item, no promotion, characters/regions/mini-games, Keldor, edition evidence, ROM extraction, crosswalk, world-graph reconciliation, quest graph, determinism) and `tests/game_ir/test_phase13a_preservation.py` (6: ROM hash, baseline unchanged, protected unchanged, Game IR/schema unmodified, additive-only new files, deliverables exist).
- **Preservation (`verification/preservation_report.json`):** baseline 7,351 files (SHA-256 `08a95266…a1a5`); unchanged 7,351; changed 0; missing 0; protected 6,333 unchanged; shared modifications **none**; historical outputs rewritten **false**; new files all under `output/semantic-model-v2/phase-13a/`, `docs/phase-13a/`, `tools/game_ir/` (5 new files), `tests/game_ir/` (2 new files).
- **Game IR / schema:** unchanged (hashes verified).

---

## 17. Reproduction instructions

From `C:\Leonov\rom-inspector` (Python 3.13, `jsonschema` 4.26.0; optional `pytest`):

```bash
# 1. Static ROM evidence extraction (deterministic, read-only on the ROM)
python tools/game_ir/build_phase13a_evidence.py
# 2. Build the four JSON datasets + coverage matrix + backlog (deterministic)
python tools/game_ir/build_phase13a_knowledge.py
# 3. Schema + referential-integrity validation (68 checks)
python tools/game_ir/validate_phase13a.py
# 4. Quality gates QG1..QG8 (runs full pytest, determinism rebuild; writes preservation/repro reports)
python tools/game_ir/run_phase13a_quality_gates.py
# 5. Optional targeted tests
python -m pytest tests/game_ir/test_phase13a_knowledge.py tests/game_ir/test_phase13a_preservation.py -q
```

The source-retrieval evidence (`evidence/source_retrieval_log.json`) is a static record of the 2026-12-26 network state; the build does not depend on live network. Re-running steps 1-2 reproduces all datasets byte-identically (verified by QG8 and `test_deterministic_rebuild`). Exact deliverable/schema hashes are in `verification/repro_manifest.json`.

---

## 18. Recommended scope for Phase 13

The prioritized backlog (`GAMEPLAY_KNOWLEDGE_INVESTIGATION_BACKLOG.md`) is the authoritative list. In priority order, the recommended actual Phase 13 reconstruction work is:

1. **Mine entrance + elevator control (rooms 0x11, 0x2D, 0x2E, 0x2F) and the wrench interaction** — static path already decoded (record 2 at 0x11 x1382; handler 31 only in 0x2D; flags `$0738-$073B`); reconstruct 0x2D as the first target room, trace what each of the four flags enables, naturally pick record 2 and use it at the control machine, then verify differentially.
2. **Grand Dizzy's hut (0x05) and the medicine quest** — reconstruct 0x05 (cauldron), then 0x0B/0x0C; decode the cauldron check and records 3/48/55 use.
3. **Carber Bay beach (0x12) and broken-bridge grasslands (0x18)** — salt pickup record 30 and handler 8 (`$9B31`), broken-bridge water-level interaction.
4. **Dragon egg / lair** — dragon gate and record 49 leave-behind behavior in 0x2E.
5. **Mine cart ride** — decode stub 0x7D and the mine-cart mode; map exits 1-4.
6. **Rapids (0x13)** — natural route 0x0F → 0x13; Crystal Falls sequence and rum record 63.
7. **Pirate ship (0x19-0x1C) and Bubble Dizzy / star accounting** — trace `$0770` writers/readers and the stargate check; locate Bubble Dizzy entry; explain the 40-star gap.
8. **Keldor streets and tunnels (0x1D/0x1E/0x1F, 0x25-0x2B)** — visit via 0x13 → 0x1D; verify scripted transitions; decode stub 0x7E (portcullis).
9. **Hut interiors and village ground 0x0E/0x0F records not yet reached** — notables: record 52 (room 0x0E right side), record 26 ("NOTHING" placeholder), record 17/33/37/56 (room 0x0F).
10. **Item-use handlers** — disassemble `$8C3D` handlers in progression order (door keys handler 1, salt handler 8, etc.) as rooms enter scope.
11. **Map evidence** — attempt archived/Wayback retrieval of Yolkfolk NES maps (or community maps) to resolve "The Other Side", Bubble Dizzy, Mine Cart Ride, and The Road; do not substitute other-platform maps without a label.

Deliverable for the next phase should remain additive: new Game IR scenes/features only after static + natural-runtime evidence, preserving GUIDE_REPORTED status for any unverified external claim.
