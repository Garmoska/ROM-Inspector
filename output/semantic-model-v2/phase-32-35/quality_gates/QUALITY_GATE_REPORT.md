# Phase 32-35 Quality Gate Report

| Gate | Title | Status | Summary |
|---|---|---|---|
| QG-32-01 | Baseline Integrity | PASS | All historical anchors, schema copies, and Phase 15--31 packages verified intact. |
| QG-32-02 | T02 Handler Completeness | PASS | Handlers 1/4/7/11 implemented for all 59 entries; 0 unmodeled remain. |
| QG-32-03 | T02 Runtime Correctness | PARTIAL | Engine controlled-entry determinism/tests for all four; h7 MesenCE differential exact 88/88; handlers 1/4/11 lack individual emulator differential captures (ROM disassembly + unit tests only). |
| QG-32-04 | Bank-0 Script Completeness | PASS | All 49 bank-0 script kinds modeled (23 previously unmodeled shim kinds / 35 entries); 0 unmodeled stream entries; controlled-entry smoke errors none. |
| QG-32-05 | Special Warp Correctness | PASS | Special warp table $FF2A extracted and engine left/right entry tests validate room/world_x/screen_y and scene.special_warp; no emulator direct capture (classified residual coverage limitation). |
| QG-32-06 | Region Screen-Shift Correctness | PASS | F50A 5-byte params decoded; engine trigger test validates B1/submode/meter/event; MesenCE room 0x13 capture shows F50A active 351 ticks. |
| QG-32-07 | PPU Packet Correctness | PASS | F9F5 packet animation and CFF9/DA5A/DA92 queue modeled; MesenCE room 0x13 shows F9F5=351, CFF9=702 and CHR tile B8-BB changes reproduced exactly. |
| QG-32-08 | Dynamic CHR Correctness | PASS | 3/3 room0x13 checkpoint windows have 0 differing bytes between engine presentation replay and MesenCE CHR-RAM. |
| QG-32-09 | Dynamic Nametable and Attribute Correctness | PARTIAL | Nametable and palette checkpoints captured (10 room0x13 + 13 natural) and patch queue events exercised; no full byte-level nametable comparison against engine presentation for new dynamic patches. |
| QG-32-10 | OAM and Sprite Behaviour | PARTIAL | OAM shadows captured at every checkpoint; new draw/cursor logic tested in engine/composer; no full OAM-byte differential for every checkpoint. |
| QG-32-11 | Special Entry Coverage | PASS | All 0x7A--0x7F (plus 0x32/0x33) have evidence-backed classifications and supported dispatch; 0 unexplained placeholders. |
| QG-32-12 | Mini-Game Behaviour | PASS | ROM-defined result paths implemented/validated for 0x7C--0x7F; bank9/10/11/13/14 internal bodies explicitly classified residual; default branch emits unresolved event. |
| QG-32-13 | Room Playability Expansion | PASS | All 29 previously partially playable rooms investigated; controlled-entry deterministic outcomes recorded and remaining limitations documented (room 0x10 excluded as anomaly, special-entry-dependent rooms flagged). |
| QG-32-14 | Room Coverage Integrity | PASS | Categories kept separate; counts {"controlled_entry_playable": 49, "extracted": 50, "fully_playable": 40, "naturally_reachable_validated": 8, "rooms_total": 50, "runtime_presentation_validated_emulator": 10, "static_presentation_validated": 50}. |
| QG-32-15 | Natural Emulator Evidence | PARTIAL | One new controller-input-only natural MesenCE capture (7420 ticks, 8 rooms) plus controlled-entry captures for 0x0B and 0x13; other new rooms have no natural/emulator captures with explicit reasons. |
| QG-32-16 | Differential Validation | PASS | All available comparisons classified; natural mandatory gameplay mismatch count 0; handler7 post-trigger exact; room0x13 CHR replay exact; remaining residuals classified. |
| QG-32-17 | Transition and Persistence Correctness | PASS | Exit lists including special-entry records modeled; special entry result paths load destinations; determinism/restart/re-entry checks pass; mini-game body residual noted. |
| QG-32-18 | Determinism | PASS | All determinism checks pass: True. |
| QG-32-19 | Historical Compatibility | PASS | v0.13--v0.17 load unchanged; historical schemas/packages intact; v0.18 loads. |
| QG-32-20 | Regression Safety | PASS | Safe full suite: 627 passed / 21 pre-existing failures / 2 deselected; failure IDs identical to baseline (21/21); new failures 0. Phase 32-35 focused tests: 35 passed / 0 failed. |
| QG-32-21 | Performance | PASS | Tick ratio v0.18/v0.17=1.168; render ratio=1.375; reasonable=True. |
| QG-32-22 | Manifest Integrity | PASS | Manifest generated and independently verified (see evidence/manifest_verification.json). |
| QG-32-23 | Independent Holistic Audit | PASS | Independent review performed; overclaims corrected/qualified; findings recorded. |

Summary: `{"PARTIAL": 4, "PASS": 19}`

PARTIAL gates are honest: handlers 1/4/11 have ROM-disassembly/unit validation but not individual emulator capture; dynamic nametable/OAM validation is checkpoint-captured but not byte-differential for every mechanism; natural/controlled emulator coverage is partial and explicitly separated.
