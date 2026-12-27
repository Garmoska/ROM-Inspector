# Gameplay Knowledge Investigation Backlog (Phase 13A)

**Phase:** 13A — Gameplay Knowledge Integration  
**Date:** 2026-12-26  
**Target ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  

This backlog is **research/analysis work**, not an instruction to implement gameplay. Each entry separates what is *missing documentation*, *missing static analysis*, *missing implementation* (Game IR scene/runtime representation), *missing runtime observation* (natural-input capture) and *missing verification* (differential check against the reference emulator). Nothing in this phase implements or promotes any behavior.

## Prioritized backlog (1-10 per Phase 13A mission, plus follow-ups)

### P1. Aladdin mine elevator controller and wrench interaction

- **Gap categories:** MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION
- **Why it matters:** Primary edition discriminator and a core progression gate: the 1993 Aladdin ruleset uses one control machine fixed with the wrench so all elevators work.
- **Evidence in hand:** STATIC: wrench item text 17 + T13 record 2 (room 0x11, x1382); item-use handler 31 ($BACC) acts only in room 0x2D and sets $0738-$073B to 1; rooms 0x10/0x2D/0x2E/0x2F descriptions; static exit topology 0x11 -> 0x2D -> 0x2E -> 0x2F.
- **Missing documentation:** No guide details the four elevator flags ($0738-$073B) individually or which elevator each flag enables.
- **Missing static analysis:** Which elevator each flag $0738-$073B gates (readers at bank13 $8F77 / bank0 $BAFC) is not yet traced end-to-end.
- **Missing implementation (Game IR/runtime):** Rooms 0x10, 0x2D, 0x2E, 0x2F have no Game IR scene; item-use handler 31 is not modeled; no T13 world objects in those rooms.
- **Missing runtime observation:** No natural capture has visited room 0x2D or picked up record 2 / used the wrench.
- **Missing verification:** No differential comparison for the wrench handler or elevator flags.
- **Recommended next action:** Explore rooms 0x11 -> 0x2D with natural input (MesenCE); pick T13 record 2; use it at the control machine; confirm $0738-$073B = 1 and elevator usability; then plan a phase scene/rule for handler 31.

### P2. Medicine recipe and Grand Dizzy medicine quest

- **Gap categories:** MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION
- **Why it matters:** Confirms edition-specific recipe placement and a central quest chain.
- **Evidence in hand:** STATIC: T13 records 6 (star plant, 0x0C), 5 (mushroom, 0x11), 4 (empty bottle, 0x0B), 3 (full bottle, 0x05), 55 (recipe, 0x05 = Grand Dizzy's hut), 48/49 (dragon egg, 0x05 and 0x2E); room 0x05 description mentions the cast iron cooking cauldron.
- **Missing documentation:** FAQ does not specify consumption of ingredients nor the exact cauldron trigger; recipe optionality is qualitative.
- **Missing static analysis:** Cauldron interaction code, handler for record 55 (index 0 = no-op RTS) and the spawn logic for record 3 are not decoded.
- **Missing implementation (Game IR/runtime):** None of the related rooms (0x05, 0x0B, 0x0C, 0x11) has a Game IR scene; no quest or cauldron logic.
- **Missing runtime observation:** No records of the quest have been picked up or used naturally.
- **Missing verification:** No differential verification.
- **Recommended next action:** Reconstruct hut interiors starting with room 0x05 (Grand Dizzy's hut) and its T13 records 3/48/55; decode the cauldron check; capture natural pickup/use.

### P3. Salt and broken-bridge water-level interaction

- **Gap categories:** MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION
- **Why it matters:** Other edition-specific placement (beach right of ocean vs left of broken bridge) and a puzzle gate.
- **Evidence in hand:** STATIC: salt T13 record 30 in room 0x12 at x2616 (far right of the 3,072 px Carber Bay beach), handler index 8 ($9B31); broken-bridge room 0x18 description 'grasslands near a broken bridge over a dangerous pond'; no salt record in 0x18.
- **Missing documentation:** FAQ describes the effect (put salt in water to raise the level and cross the log) but not the exact trigger area.
- **Missing static analysis:** Handler 8 ($9B31) not disassembled; water-level state variable and log crossing not identified.
- **Missing implementation (Game IR/runtime):** Rooms 0x12/0x18 have no Game IR scene; no water-level interaction.
- **Missing runtime observation:** No natural capture has visited room 0x12 or 0x18.
- **Missing verification:** No differential verification.
- **Recommended next action:** Decode handler 8 and the room 0x18 script stream; add a natural route from room 0x13/0x0F or 0x17 into 0x12/0x18; observe pickup of record 30 and the broken-bridge use.

### P4. Dragon egg pickup and leave-behind behavior

- **Gap categories:** MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION
- **Why it matters:** Edition-specific Aladdin warning ('drop it and leave it in lair before exiting'); two egg placement records need explanation.
- **Evidence in hand:** STATIC: egg text 39; T13 record 48 in room 0x05 (Grand Dizzy's hut) x148; record 49 in room 0x2E (mine near railway track) x1680, y160; handler index 0.
- **Missing documentation:** FAQ gives the Aladdin warning but not the exact drop/leave mechanics or what happens if carried out.
- **Missing static analysis:** The dragon encounter and any egg-drop handler/flag are not decoded; record 49's role is a hypothesis.
- **Missing implementation (Game IR/runtime):** Rooms 0x05/0x2E have no Game IR scene.
- **Missing runtime observation:** Not observed.
- **Missing verification:** Not verified.
- **Recommended next action:** Decode the mine room 0x2E script/T02 entries and the dragon gate; natural-input probe room 0x2E; test pick record 49 / drop / exit behavior.

### P5. Mine Cart exits and item reachability

- **Gap categories:** MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION
- **Why it matters:** Mini-game with multiple exits that changes world access; gravedigger's spade is exit 4.
- **Evidence in hand:** GUIDE: multiple exits; exit 4 gives access to the spade; Helpline: spade at far left of Bridge Street reachable after the mine cart game. STATIC: room 0x2E 'near the disused railway track' (low-confidence candidate); T13 spade record 42 in room 0x1E at x60, y78 (far left).
- **Missing documentation:** Only exit 4 is documented; other exit count/targets are not stated in the available sources; NES maps not retrievable.
- **Missing static analysis:** Mine-cart game code/mode entry not identified; special stub 0x7D (from 0x2E top, threshold 200) not decoded.
- **Missing implementation (Game IR/runtime):** No game mode or room 0x2E scene.
- **Missing runtime observation:** Not observed.
- **Missing verification:** Not verified.
- **Recommended next action:** Decode the 0x2E script stream and special stub 0x7D; locate the mine-cart routine statically; then natural-input probe from room 0x2E.

### P6. Rapids -> waterfall -> rum sequence

- **Gap categories:** MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION
- **Why it matters:** NES-only 'Dizzy Down the Rapids' links the waterfall to rum access; region 0x13 is statically mapped but unexplored.
- **Evidence in hand:** STATIC: room 0x13 'near the dangerous but glorious Crystal Falls of Swift River'; T13 rum record 63 (x428) and heavy bag of gold coins record 28 (x673) in 0x13; exit topology 0x0F bottom-left (threshold 500) -> 0x13 -> 0x1D (Castle St).
- **Missing documentation:** Available guides do not describe the Rapids mini-game mechanics in detail (map 'The Rapids' has NES link only, but is a placeholder).
- **Missing static analysis:** Rapids mini-game logic and any special entry/exit flags not located.
- **Missing implementation (Game IR/runtime):** Room 0x13 has no Game IR scene.
- **Missing runtime observation:** Only reachability of room 0x13 was observed (Phase 12 probe_room15_left_exit commit 2421); no gameplay inside it.
- **Missing verification:** Not verified.
- **Recommended next action:** Reconstruct room 0x13 from its header/map/collision; natural route 0x0F -> 0x13; identify the Rapids sequence entry.

### P7. Bubble Dizzy and Aladdin star coverage

- **Gap categories:** MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION
- **Why it matters:** Mini-game gated from the pirate ship; gold vs Aladdin star requirement difference; 250-star gate in the target ROM.
- **Evidence in hand:** STATIC: star counter $0770 = 250 init ($F92A), decremented per hidden-secret star pickup ($FC74); 210 hidden-secret star entries in bank-13 tables; ROM stargate text. GUIDE: Bubble Dizzy entered from pirate ship; Aladdin requires action-stage stars; Yolkfolk says all mini-game stars must be collected.
- **Missing documentation:** No mapping of which rooms/mini-games award the 40 stars beyond 210 hidden secrets; Bubble Dizzy mechanics not in KGifford summary.
- **Missing static analysis:** Bubble Dizzy routine not located; how the remaining 40 stars are awarded (mini-games?) and the stargate check code not decoded; star table bit-recycling across 64 flag bits vs 210 entries unexplained.
- **Missing implementation (Game IR/runtime):** Pirate ship rooms 0x19-0x1C have no Game IR scene.
- **Missing runtime observation:** Not observed.
- **Missing verification:** Not verified.
- **Recommended next action:** Trace all writes/decrements of $0770 and readers near the stargate; decode the 64-bit availability mapping for 210 secrets; locate the Bubble Dizzy entry from pirate-ship rooms.

### P8. Keldor tunnel topology

- **Gap categories:** MISSING_RUNTIME_OBSERVATION + MISSING_IMPLEMENTATION + MISSING_VERIFICATION
- **Why it matters:** Explicitly requested topology reconciliation between KGifford's ASCII map and ROM transitions.
- **Evidence in hand:** STATIC: 0x1D/0x1E/0x1F street descriptions + 0x25-0x2B tunnel descriptions agree with the 14 $A5E1 scripted transitions (records 17-30); exit links to graveyard/pirate ship/Rapids/village confirmed statically; shopkeeper named on Castle Street.
- **Missing documentation:** Full KGifford ASCII map not directly retrievable (GameFAQs 403); portcullis 'near Castle Street' vs static Bridge St stub 0x7E needs resolution.
- **Missing static analysis:** Special stub 0x7E dynamic conditions (portcullis) not decoded.
- **Missing implementation (Game IR/runtime):** No Keldor room has a Game IR scene.
- **Missing runtime observation:** Keldor rooms never visited in natural captures.
- **Missing verification:** Not verified.
- **Recommended next action:** Reconstruct street rooms 0x1D/0x1E/0x1F and one tunnel via a natural route (e.g. from room 0x13 -> 0x1D), verify tunnel scripted transitions; decode stub 0x7E.

### P9. Pygmy cow behavior

- **Gap categories:** MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS + MISSING_RUNTIME_OBSERVATION
- **Why it matters:** Source explicitly leaves the use unresolved; must not be invented.
- **Evidence in hand:** GUIDE: given by Dylan after caged Pogie; FAQ author reports no known use; not required to finish. STATIC: T13 record 46 in room 0x01 (Dylan's hut, x250, y240), handler index 19 ($918F).
- **Missing documentation:** FAQ gives no use; Yolkfolk describes a Mega Drive-only 'Prince's Secret Sign' Pigmy Cow bonus (16-bit, not applicable to the NES target ROM).
- **Missing static analysis:** Handler 19 ($918F) not disassembled - it may be a generic handler or may reveal a use; check statically before concluding.
- **Missing implementation (Game IR/runtime):** Room 0x01 not reconstructed.
- **Missing runtime observation:** Not observed; no use captured.
- **Missing verification:** Not applicable yet.
- **Recommended next action:** Decode item-use handler 19 ($918F) and check whether record 46 maps to any use path; keep 'unknown' if no use exists.

### P10. Unmapped regions among the 50 normal rooms

- **Gap categories:** MISSING_DOCUMENTATION + MISSING_STATIC_ANALYSIS
- **Why it matters:** 14 Yolkfolk categories vs 50 normal rooms; three categories are not cleanly mapped and 44/50 rooms lack any runtime observation.
- **Evidence in hand:** Crosswalk: 11 mapped, 1 ambiguous (Mine Cart Ride candidate 0x2E low confidence), 2 unresolved (Bubble Dizzy, The Other Side); every one of the 50 rooms has ROM description text and exactly one region assignment; 6 rooms have runtime observation (0x00, 0x0D, 0x0E, 0x0F + reachability-only 0x11, 0x13).
- **Missing documentation:** NES map images not retrievable (Yolkfolk placeholders); 'The Other Side' and Bubble Dizzy have no ROM room description match; 'The Road' literal name absent from ROM text.
- **Missing static analysis:** Room 0x31 (cave below ocean floor) is assigned to Beach Area but could be 'The Other Side'; rooms 0x10 and 0x2D share one description pointer $B664; 0x2C/0x30 reachability depends on stub 0x7E.
- **Missing implementation (Game IR/runtime):** 44 rooms lack Game IR scenes.
- **Missing runtime observation:** 44 rooms never visited (5 of the 6 visited have full scenes except 0x11/0x13 reachability-only).
- **Missing verification:** Only 4 scenes have differential verification.
- **Recommended next action:** Try archived/site-map or Wayback retrieval for Yolkfolk NES maps; probe rooms by region priority (hut interiors -> village -> Keldor -> mine -> beach); extend the crosswalk when new evidence arrives.

### P11. Item-use jump table ($8C3D) handlers beyond 3 and 31

- **Gap categories:** MISSING_STATIC_ANALYSIS + MISSING_IMPLEMENTATION
- **Why it matters:** Most guide items are 'use'-type items (door keys, shovel, water bucket, lever handles, etc.). 64 T13 records reference handler indices; only handler 3 ($9FF0, record 59) is modeled and handler 31 ($BACC, wrench) is statically decoded in this phase; handlers 0 = RTS/no action.
- **Evidence in hand:** STATIC: 40-entry jump table $8C3D decoded (handlers listed in catalog t13_record_index item_use_handler_cpu); handler index distribution per record available.
- **Missing documentation:** Guides describe item uses in prose only.
- **Missing static analysis:** Handlers 1,2,4-30,32-39 not disassembled.
- **Missing implementation (Game IR/runtime):** No item-use rules except records 9 and 59.
- **Missing runtime observation:** Only records 9 and 59 used naturally.
- **Missing verification:** Only records 9 and 59 verified.
- **Recommended next action:** Disassemble handlers in priority order driven by progression (e.g. handler 1 door keys, 8 salt, 22 trapdoor etc.), classify them as key/door, quest reward or trigger handlers.

### P12. Placeholder/duplicate T13 records

- **Gap categories:** MISSING_STATIC_ANALYSIS + MISSING_DOCUMENTATION
- **Why it matters:** 64 T13 records vs 53 guide items; understanding duplicates matters for quest modeling.
- **Evidence in hand:** STATIC: T13 records 0/1 (room $FF dummy), 22-27 text 'NOTHING' (rooms 0x1F, 0x13, 0x22, 0x18, 0x0E, 0x18); duplicate texts: dragon egg records 48/49 (0x05, 0x2E), caged Pogie records 51/52 (0x0D, 0x0E); extra ROM-only ground elevator key record 59.
- **Missing documentation:** Guides do not mention 'NOTHING' records or duplicate placements.
- **Missing static analysis:** Meaning of 'NOTHING' records (score-only pickups? placeholder slots?) and the second placements not determined.
- **Missing implementation (Game IR/runtime):** Records 22-27, 48, 49, 51, 52 not modeled.
- **Missing runtime observation:** Not observed.
- **Missing verification:** Not verified.
- **Recommended next action:** Check the $F2B0 pickup / handler path for 'NOTHING' records and handler 0 behavior; capture one naturally in room 0x0E (record 26 or 52 are in room 0x0E right side, reachable but not reached in Phase 11/12).

## Cross-cutting notes

- **Edition control:** the target ROM is statically confirmed as the 1993 Aladdin Compact Cartridge (250-star counter, Aladdin-only wrench + single control machine, Aladdin recipe/salt placements). Gold-cartridge claims (100 stars, four interacting mine toggles, gold locations) stay edition-scoped and must not be used as target-ROM facts.
- **Map retrieval:** Yolkfolk NES map links are placeholder assets; per-area map images remain missing documentation. No other-platform map may be substituted without an explicit edition label.
- **Item identity breakthrough (static):** T13 record bytes 7-8 resolve as a little-endian bank-1 CPU pointer to the item-name text record (64/64 records resolved), giving static item identity and placement for every T13 record. See `output/semantic-model-v2/phase-13a/evidence/rom_t13_item_records.json`.
- **World graph:** Phase 12 world graph (15 edges) is fully consistent with static transitions but represents only 13 distinct transitions; the static room graph has many more (see `GAMEPLAY_REGION_ROOM_CROSSWALK.json` -> `world_graph_reconciliation`).
- **Do not invent:** pygmy cow use, trampet extra use, rope reusability, item consumption semantics are preserved as source-unknown / source-claimed.

