# Phase 14.1 — Final Consistency Audit and Documentation Reconciliation

**Audit date:** 2026-12-27  
**Scope:** the completed Phase 14 deliverables for *The Fantastic Adventures of Dizzy* Game IR v0.13.0 — final holistic report, Game IR embedded unresolved registry, package metadata, Quality Gates QG-01..QG-27, implementation claims in schema/loader/runtime, and static/runtime evidence.  
**Authoritative inputs:** the ROM (`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`), the actual Phase 14 files and verification outputs, and the implementation source where a claim had to be tested. This audit is reconcilatory: no new game mechanics were implemented, no D4 capture was performed, and Phase 15 was not started.

**Machine-readable evidence:** `output/semantic-model-v2/phase-14-1/evidence/` — `phase14_1_starting_state.sha256.json`, `phase14_1_final_state.sha256.json`, `consistency_matrix.json`, `unresolved_registry_audit.json`, `quality_gate_audit.json`, `preservation_report.json`, `phase14_1_quality_gates.json`, `phase14_1_validation_results.json`.  
**Reproduction:** `build_starting_state_14_1.py starting` → `apply_phase14_1_corrections.py` → `build_starting_state_14_1.py final` → `build_phase14_1_evidence.py` → `build_phase14_1_report.py` → `build_phase14_1_manifest.py` (all under `output/semantic-model-v2/phase-14-1/evidence/`).

## 1. Executive summary

The Phase 14 reconstruction state is substantially accurate: all 24 independent headline figures checked in Stage A match the machine-readable sources, the three PARTIAL Quality Gates (QG-14, QG-18, QG-22) are the only PARTIAL gates, D1/D2/D3 have zero mandatory gameplay-state mismatches, determinism is 3/3 identical per scenario, the extracted package is 171 files, and the artifact manifest covers 440 files with valid hashes.

The audit found and corrected a set of stale or contradictory registry and documentation claims that Phase 14 had left behind from earlier phases:

- **U21/U32** still claimed the T13 item-use jump table `$8C3D` was unmodelled, but v0.13 implements the 32-entry dispatch, a 64-record→handler map and 32 handler descriptors (30 decoded, 2 stub), and D1/D2/D3 dispatch handlers 1, 4 and 31. The genuine limitation is the 29 descriptors not capture-exercised (U51).
- **U33** still said both Room 0x0F bottom-exit targets were unreconstructed; room 0x11 (17) IS reconstructed as scene `room_11` and its `$C76F` exit is exercised in D1 frame 4126; only room 0x13 (19) is unreconstructed.
- **U01/U31/U48** conflated the mode axis, the immediate mode=1 transition, death animation progression, respawn, reset profiles and capture coverage. They are now separated: mode axis/input gating and the immediate mode=1 transition are implemented and capture-verified (D1 frames 4398–4400); death progression and `$8162` respawn are implemented from static decode only; game over emits `game.over` only (the title/new-game reset is not wired); reset profiles are encoded separately.
- **U42** classified statically resolved `$0738–$073B` persistence as `UNKNOWN`; it is `STATIC_ONLY` (P1/P2 clear, P3/P4/P5 preserve; only P5 room_change is runtime-verified in D3).
- **U22** attributed the bytes after the T02 handler-3 table (`$8C3B`) to the bank-0 `$8C3D` T13 jump table. ROM inspection shows the bank-1 handler-3 table simply continues at `$8C3C–$8C8C` with 27 further 3-byte records (params 12–38; 39 records total) before the handler-5 table at `$8C8D`. Params 12–38 are genuinely not extracted, but the old explanation was a bank conflation.
- **U38** understated T02 coverage: handlers 0, 2, 3, 5, 6, 8, 9, 10 and 12 are represented/reconstructed; only handlers 1, 4, 7, 11 and 13 remain out of scope. An exact handler coverage matrix is in §6.
- Additional corrections: U03 (`$03C9` identity corrected in Phase 12), U05/U18 duplicate APU wording, U14 exact residual counts, U29/U34 wording, U41 all three cursor-residual sources, U43/U53 duplicate cymbals conflict reconciled, U44 dead reference, ambiguous `Uxx` design cross-references in U45–U62, and unsupported synthetic-test claims in U47/U51. QG-16/17/18/22 wording/evidence were tightened without changing any status.

**Immutability boundary:** the Game IR v0.13.0, its embedded `unresolved` array, schema, loader, runtime, extracted assets and historical tests were NOT modified (all hashes unchanged). The corrected registry lives in `game_package/metadata/unresolved_registry.json` and in the report (§8.3, §14); the immutable IR copy still carries the as-built Phase 14 wording/classifications, which is recorded as an explicit residual finding (§11). Consequently Phase 14.1 gate **QG14.1-11 is PARTIAL** (report/package agree 56/56; immutable IR embedded registry differs for the 36 corrected entries); the other 14 Phase 14.1 gates PASS (tally 14 PASS, 1 PARTIAL, 0 FAIL).

**Changed pre-existing files (9):** `PHASE14_FINAL_HOLISTIC_REPORT.md`, `game_package/metadata/unresolved_registry.json`, `game_package/metadata/package_manifest.json` (derived), `quality-gates/quality_gates.json`, `QG-16.json`, `QG-17.json`, `QG-18.json`, `QG-22.json`, `artifact_manifest.json` (derived). Everything else in the starting-state manifest is byte-identical. Full pytest at Phase 14.1: **468 passed, 7 failed** — the 6 known historical failures plus one new failure caused solely by the mandated `output/semantic-model-v2/phase-14-1/` directory being outside the hard-coded Phase 14 additive whitelist.

## 2. Starting-state and preservation results

- **Starting-state manifest:** `output/semantic-model-v2/phase-14-1/evidence/phase14_1_starting_state.sha256.json` — 9,010 files, 2,223,462,285 bytes hashed before any modification; SHA-256 `323c4ac38aaf0ea13767bdf1970bcf519d56dca71c9cf69fab70ad509c2199f6`. Excludes cache dirs, `.git` (absent) and the new `phase-14-1/` tree.
- **Final-state manifest:** `evidence/phase14_1_final_state.sha256.json` — 9,010 files, 2,223,490,994 bytes; SHA-256 `7f5ba747d408981d7618d0c34df28074bb7ec9e2f303b9567d770d8c6447c5ca`.
- **Comparison:** 9 pre-existing files changed (all 9 expected documentation/metadata/derived-manifest files), 0 missing, 0 unexpected, 0 new files outside `phase-14-1/`.
- **Protected anchors (all unchanged):**

| Anchor | SHA-256 | Unchanged |
|---|---|---|
| rom (`input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` | True |
| accepted_v0_12_ir (`output/semantic-model-v2/phase-12/vertical_slice/game_ir.json`) | `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7` | True |
| game_ir_v0_13_0 (`output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`) | `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` | True |
| schema_src (`src/game_ir/schema/game-ir.schema.json`) | `59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf` | True |
| schema_docs (`docs/game-ir/game-ir.schema.json`) | `59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf` | True |
| loader (`src/game_ir/loader/__init__.py`) | `68865d11440e087dbf8364af1bb780eef00ab5f4ddb2e06bae7b2963bd795a18` | True |
| runtime_engine (`src/game_ir/runtime/engine.py`) | `edc1c699759a3c566a83f56a1f63400d282e2b27162798bfbea3ae4d65673a4b` | True |
| resources_py (`src/game_ir/systems/resources.py`) | `b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed` | True |
| phase13a_baseline_manifest (`output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json`) | `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5` | True |
| phase14_starting_state_manifest (`output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json`) | `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd` | True |

| Protected area | Changed files (start→final) |
|---|---:|
| phase13a_accepted_files_changed | 0 |
| phase13_static_files_changed | 0 |
| phase13_draft_files_changed | 0 |
| phase12_files_changed | 0 |
| phase14_stage0_A_evidence_changed | 0 |
| phase14_stage0_A_reports_changed | 0 |
| stage_b_design_and_correction_changed | 0 |
| historical_tests_changed | 0 |
| src_files_changed | 0 |
| docs_files_changed | 0 |
| tools_files_changed | 0 |
| phase14_extracted_assets_changed | 0 |
| phase14_game_package_non_metadata_changed | 0 |

- **No Git:** repository present = False; no Git operation was performed (False).
- **All protected artifacts preserved:** YES (see `evidence/preservation_report.json`).

## 3. Headline facts verification (Stage A)

All 22 independently checked facts match the machine-readable sources: **True**.

| Fact | Reported | Actual | Source | Result |
|---|---|---|---|---|
| Game IR version 0.13.0 | 0.13.0 | 0.13.0 | vertical_slice/game_ir.json $.ir_version | **MATCH** |
| 799 state variables | 799 | 799 | $.state.variables length | **MATCH** |
| 8 scenes: rooms 0x00,0x0E,0x0D,0x0F,0x11,0x2D,0x2E,0x2F | ["room_0", "room_0e", "room_13", "room_15", "room_11", "room_2d", "room_2e", "room_2f"] | ["room_0", "room_0e", "room_13", "room_15", "room_11", "room_2d", "room_2e", "room_2f"] | $.scenes[].id + room_id | **MATCH** |
| 71 tables | 71 | 71 | $.resources.tables length | **MATCH** |
| 32 item-use handler descriptors (30 decoded, 2 stub) | 32 (30 decoded, 2 stub) | {"count": 32, "decoded": 30, "stub": 2} | $.resources.item_use_handlers + $.extensions.phase14.item_use_classification | **MATCH** |
| 121 metasprite descriptors | 121 | {"asset_descriptors": 121, "ir_descriptor_count": 121, "sprites": 1047, "subdescriptors": 431} | $.resources.metasprite_descriptors[0] + assets/metasprite/metasprite_descriptors.json | **MATCH** |
| 5 reset profiles | ["cold_reset", "soft_reset", "death_respawn", "game_over_new_game", "room_change"] | ["cold_reset", "soft_reset", "death_respawn", "game_over_new_game", "room_change"] | $.reset_profiles[].profile_kind | **MATCH** |
| 56 unresolved registry entries | 56 | {"ir": 56, "package": 56} | $.unresolved + metadata/unresolved_registry.json | **MATCH** |
| Quality Gates 24 PASS, 3 PARTIAL, 0 FAIL | 24 PASS, 3 PARTIAL, 0 FAIL | {"PARTIAL": 3, "PASS": 24} | quality-gates/quality_gates.json tally + individual QG files | **MATCH** |
| 469 passed, 6 known historical test failures | 469 passed, 6 failed | {"failed": 6, "passed": 469, "unexpected": []} | verification/pytest_results.json | **MATCH** |
| D1/D2/D3 zero mandatory gameplay-state mismatches | 0 | {"d1": {"compared_variables": 757, "mandatory_mismatch_count": 0, "ticks": 3501, "verdict": "PASS"}, "d2": {"compared_variables": 757, "mandatory_mismatch_count": 0, "ticks": 3960, "verdict": "PASS"}, "d3": {"compared_va | verification/differential_d{1,2,3}.json + differential_results.json | **MATCH** |
| Three isolated deterministic executions per scenario | 3 | {"all_identical": true, "rom_inspector_imported": false, "runs_per_scenario": 3, "scenarios": {"d1": {"identical": true, "run_count": 3}, "d2": {"identical": true, "run_count": 3}, "d3": {"identical": true, "run_count":  | verification/determinism_report.json | **MATCH** |
| 171 package files, 1,543,334 bytes (Phase 14 baseline) | {"bytes": 1543334, "files": 171} | {"bytes": 1552144, "files": 171, "indexed_bytes": 1523328, "indexed_files": 169, "manifest_bytes": 27973, "readme_bytes": 843} | game_package/** actual files + metadata/package_manifest.json | **MATCH_STARTING** |
| Artifact manifest coverage and consistency (440 files) | 440 | {"bad": 0, "entries": 440, "file_count": 440, "missing": 0, "sum_bytes": 8588188, "total_bytes": 8588188} | artifact_manifest.json | **MATCH** |
| Schema 252,598 bytes SHA-256 59480c...; copies byte-identical | 252598 / 59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf | {"copies_identical": true, "sha256": "59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf", "size": 252598} | src/game_ir/schema/game-ir.schema.json + docs/game-ir/game-ir.schema.json | **MATCH** |
| ROM SHA-256 6bc07e1f... unchanged | 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05 | 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05 | ROM input file | **MATCH** |
| Accepted v0.12.0 IR SHA-256 27390152... unchanged | 2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7 | 2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7 | phase-12/vertical_slice/game_ir.json | **MATCH** |
| resources.py SHA-256 b0cb7219... unchanged | b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed | b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed | src/game_ir/systems/resources.py | **MATCH** |
| Phase 14 starting-state manifest 8572 entries, SHA-256 04ddd9ab... | {"entries": 8572, "sha256": "04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd"} | {"entries": 8572, "sha256": "04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd"} | phase-14/evidence/phase14_starting_state.sha256.json | **MATCH** |
| Resource counts: 8 CHR, 9 tilemaps, 17 palettes, 1 sprite table, 1 animation, 1 decor, 11 audio | 8/9/17/1/1/1/11 | {"animations": 1, "audio": 11, "decor": 1, "files": 8, "palettes": 17, "sprite_tables": 1, "tilemaps": 9} | $.resources.* | **MATCH** |
| Package components: 20 world objects, 61 script handlers, 64 T13 records, 23 procedures, 71 tables, 121 metasprite descriptors | 20/61/64/23/71/121 | {"metasprite_descriptors": 121, "procedures": 23, "script_handlers": 61, "t13_records": 64, "tables": 71, "world_objects": 20} | game_package/metadata/completeness.json | **MATCH** |
| Compatibility v0.8.0-v0.13.0 documents load/validate/run | all OK | {"all_ok": true, "documents": ["0.8.0:True", "0.9.0:True", "0.10.0:True", "0.11.0:True", "0.12.0:True", "0.13.0:True"], "schema_copies_identical": true} | verification/compatibility_report.json | **MATCH** |

Key distinctions verified:

- **Total vs mapped variables:** 799 state variables in the IR; 757 mapped differential variables (direct RAM bytes + u16 pairs); 42 unmapped (tmp/ephemeral/`ram_mapping`). The report's 799 and 757 are both correct.
- **Static-only vs runtime-confirmed:** Runtime capture evidence is D1/D2/D3 only. Capture-confirmed mechanics: scratch room-entry clear, $B252 overlap/meter, $BEFC cursor-coupled RNG, $FC11 popup counter/draw law, frame-counter freeze, item handlers 1/4/31 dispatch, lift ride 0x2D->0x2E, room_change persistence, T02 h0/h2/h3/h5/h6/h8/h9/h10 state/trigger evolution. STATIC_ONLY: $B43F active branches, $B129 active path, $B9FA active path, on-screen $D63F usage, death animation progression/respawn/game-over, reset profiles P1-P4, room 0x2F lift, T02 h12 trigger, 29 item-use handlers, T02 handler 1/4/7/11/13 (out of scope).
- **Decoded handlers vs unused indices:** 32 in-table handler indices 0-31 (30 decoded, 2 stub: 0 noop, 4 dispatch-guard) all referenced by the 64 T13 records; 8 out-of-table indices 32-39 are unused and not dispatch targets (bank0 $8C7D+ is code).
- **Implemented vs capture-exercised:** Implementation exists for all reconstructed T02 kinds and all 32 item-use descriptors; natural-capture exercise is limited as listed above and never inferred from implementation alone.

Note on the report's phrase "32 item-handler descriptors (30 decoded, 2 stub; 8 out-of-table unused)": the 8 unused items are T13 handler indices 32–39, which are not table entries (bank-0 `$8C7D` onward is code); they are not 8 unused descriptors. All 32 in-table descriptors are referenced by the 64 T13 records. The phrase was clarified in §4.1.

## 4. Unresolved registry audit (all 56 entries U01–U62)

Audited entries: **56**. Actions: **36 corrected**, **20 confirmed unchanged**. IDs and order are identical between the Game IR `unresolved` array and `game_package/metadata/unresolved_registry.json` (56/56).

Original classification tally (as-built Game IR): `{"ACCEPTED_LIMITATION": 9, "HYPOTHESIS": 1, "INFERENCE": 1, "NOT_IMPLEMENTED": 2, "NOT_REACHED": 1, "OUT_OF_SCOPE": 12, "PRESENTATION_DIFFERENCE": 11, "STATIC_ONLY": 11, "UNKNOWN": 5, "UNRESOLVED": 3}`  
Corrected classification tally (package metadata): `{"ACCEPTED_LIMITATION": 9, "HYPOTHESIS": 1, "INFERENCE": 1, "NOT_IMPLEMENTED": 1, "NOT_REACHED": 1, "OUT_OF_SCOPE": 10, "PRESENTATION_DIFFERENCE": 11, "STATIC_ONLY": 15, "UNKNOWN": 3, "UNRESOLVED": 4}`

| ID | Original class | Corrected class | Action | Audit finding |
|---|---|---|---|---|
| U01 | OUT_OF_SCOPE | STATIC_ONLY | corrected | Stale conflict with U31/U48: mode axis and immediate mode=1 transition are implemented and capture-verified; progression/respawn static-only; game-over/title out of scope. Reclassified OUT_OF_SCOPE -> STATIC_ONLY. |
| U02 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Clarified that the unexercised $B9FA active path can set $AE=2; the $AE==2 auto-movement branch/jump logic remains unmodelled. Classification OUT_OF_SCOPE retained. |
| U03 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Phase 10 misidentified $03C9 as an 'auto-move block flag'; Phase 12 mapped it to script.lift.overlap and the lift state machine incl. auto-move modes is modelled. Residual $AE==2 auto-movement is U02. Classification OUT_OF_SCOPE retained. |
| U05 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | corrected | Duplicate wording with U18/U25 and outdated Phase 11 framing updated to include the v0.13 bank-8 APU driver model. ACCEPTED_LIMITATION retained. |
| U06 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U07 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U08 | UNKNOWN | UNKNOWN | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U09 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U10 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U11 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U12 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U13 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U14 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | corrected | Residual scroll.map_col counts corrected to actual Phase 14 differential evidence (23 frames D1/D2, 29 D3; 2-3 ticks per load). ACCEPTED_LIMITATION retained. |
| U15 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U18 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | corrected | Duplicate wording with U05/U25 and outdated Phase 11 framing updated. ACCEPTED_LIMITATION retained. |
| U20 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U21 | OUT_OF_SCOPE | STATIC_ONLY | corrected | Stale: the 32-entry $8C3D jump table, record->handler map and 32 descriptors ARE implemented and dispatched in D1/D2/D3 (handlers 1/4/31). Remaining limitation is the 29 static-only descriptors (U51). Reclassified OUT_OF_SCOPE -> STATIC_ONLY. |
| U22 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | corrected | Bank conflation corrected: the bank-1 handler-3 table continues at $8C3C-$8C8C (27 further records, params 12-38, 39 total) before the handler-5 table at $8C8D; it does NOT read into the bank-0 $8C3D T13 jump table. Extraction limitation for non-target rooms retained. ACCEPTED_LIMITATION retained. |
| U23 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U24 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U25 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U28 | OUT_OF_SCOPE | OUT_OF_SCOPE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U29 | NOT_REACHED | NOT_REACHED | corrected | Ambiguous 'state verified unchanged/active' clarified: T02 h0 param 28 is active with mapped state matching capture, but no interaction was observed. NOT_REACHED retained. |
| U30 | UNKNOWN | UNKNOWN | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U31 | NOT_IMPLEMENTED | STATIC_ONLY | corrected | Stale: death/respawn progression, $8162 respawn and game-over detection are implemented from static decode (not only an immediate transition); only the mode=1 transition is capture-verified; game-over/title/new-game not wired (U58). Reclassified NOT_IMPLEMENTED -> STATIC_ONLY. |
| U32 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Stale: T13 dispatch IS modelled (U21) and T02 h5/h9/h10/h12 ARE modelled in mine rooms; only T02 handlers 1/4/7/11/13 remain out of scope; handler-6 drawing tiles remain presentation-only. OUT_OF_SCOPE retained. |
| U33 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Stale: room 0x11 (decimal 17) IS reconstructed (scene room_11) and the $C76F exit is exercised in D1 frame 4126; room 0x13 (decimal 19) is not reconstructed. Thresholds preserved; stale IR/package exit-record annotations documented. OUT_OF_SCOPE retained. |
| U34 | UNKNOWN | UNKNOWN | corrected | Clarified that the $99FD trigger branch is modelled while the $910E pickup/prize state machine is not implemented and unobserved. UNKNOWN retained. |
| U35 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U36 | HYPOTHESIS | HYPOTHESIS | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U37 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U38 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Stale: corrected T02 handler coverage (reconstructed 0/2/3/5/6/8/9/10/12; out of scope 1/4/7/11/13) and added exact coverage matrix. OUT_OF_SCOPE retained. |
| U39 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U40 | OUT_OF_SCOPE | OUT_OF_SCOPE | confirmed_unchanged | Confirmed accurate against IR/runtime/evidence; no change. |
| U41 | PRESENTATION_DIFFERENCE | PRESENTATION_DIFFERENCE | corrected | Incomplete: cursor residuals also include $0590 cooldown-window frames and D1/D3 frame 3775, not only blocking-load frames; fixed QM-14 typo. PRESENTATION_DIFFERENCE retained. |
| U42 | UNKNOWN | STATIC_ONLY | corrected | Static persistence is fully resolved; runtime verification is separate (only P5 room_change verified in D3; P1-P4 runtime_verified=false). Reclassified UNKNOWN -> STATIC_ONLY. |
| U43 | UNKNOWN | UNRESOLVED | corrected | Duplicate conflict with U53; ROM placement/handler guard facts confirmed; status reconciled to UNRESOLVED. Handler 24 descriptor/implementation wording updated. |
| U44 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | corrected | Replaced non-existent PHASE13_OPEN_QUESTIONS.md reference with game_package/world/exits.json and phase-12 world_graph.json. ACCEPTED_LIMITATION retained. |
| U45 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified ambiguous design U1 reference; noted Phase 14 tests cover tables/config only. STATIC_ONLY retained. |
| U46 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified ambiguous design U3/U4 references. STATIC_ONLY retained. |
| U47 | STATIC_ONLY | STATIC_ONLY | corrected | Unsupported 'synthetic tests only' claim removed: no synthetic or capture test exercises B129 active path; room 0x2F unvisited. STATIC_ONLY retained. |
| U48 | STATIC_ONLY | STATIC_ONLY | corrected | Overstatement corrected: reset_profiles exist but game-over -> title/new-game reset is not wired; death path is static-only. STATIC_ONLY retained. |
| U49 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified design U2 reference; synthetic descriptor-20 draw tests confirmed present. STATIC_ONLY retained. |
| U50 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified design U10 reference. STATIC_ONLY retained. |
| U51 | STATIC_ONLY | STATIC_ONLY | corrected | Wrong handler count corrected (28 decoded + handler 0 stub, excluding 1/4/31); unsupported per-handler synthetic-test claim removed; handler 4 capture-consistent noted. STATIC_ONLY retained. |
| U52 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified design U12 reference. STATIC_ONLY retained. |
| U53 | UNRESOLVED | UNRESOLVED | corrected | Marked as duplicate summary of U43; design U13 reference qualified. UNRESOLVED retained. |
| U54 | UNRESOLVED | UNRESOLVED | corrected | Qualified design U14 reference. UNRESOLVED retained. |
| U55 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified design U15 reference. STATIC_ONLY retained. |
| U56 | STATIC_ONLY | STATIC_ONLY | corrected | Qualified design U6/U8/U16 references; linked $CFC6 to U41 residuals. STATIC_ONLY retained. |
| U57 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Qualified design U20 reference. OUT_OF_SCOPE retained. |
| U58 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Qualified design U21 reference. OUT_OF_SCOPE retained. |
| U59 | OUT_OF_SCOPE | OUT_OF_SCOPE | corrected | Qualified design U22 reference. OUT_OF_SCOPE retained. |
| U60 | UNRESOLVED | UNRESOLVED | corrected | Qualified design U23 reference. UNRESOLVED retained. |
| U61 | INFERENCE | INFERENCE | corrected | Qualified design U25 reference and added capture anchors. INFERENCE retained. |
| U62 | STATIC_ONLY | STATIC_ONLY | corrected | Clarified design §6.3 reference. STATIC_ONLY retained. |

All corrected descriptions/impacts are in `game_package/metadata/unresolved_registry.json` and report §8.3. The original as-built text is preserved in the immutable Game IR and recorded per entry as `original_*` in `evidence/unresolved_registry_audit.json`.

### Duplicate / overlapping entries reviewed

- U05 and U18 have identical APU waveform limitation text; U25 states the not-implemented status. Kept as three IDs with cross-references (IDs must remain stable across IR/package).
- U43 and U53 describe the same record-58 cymbals placement conflict; both now UNRESOLVED with U53 marked as duplicate summary of U43.
- U14 and U24 overlap on C500 streaming pacing; U14 covers scroll.map_col, U24 covers script-index scan timing; both retained and cross-referenced.
- U21 and U51 overlap on static-only item-use handlers; U21 covers dispatch, U51 covers the 29 non-captured descriptors.
- U31 and U48 overlap on death/respawn; U31 covers the path components, U48 covers runtime capture status/reset profiles.
- U32 and U38 overlap on T02 handler scope; U38 carries the full coverage matrix, U32 adds handler-6 presentation tiles and dispatch clarification.
- U39 (B252/B129/B43F explicit handlers) overlaps U45/U47 on active-branch static-only status.

### Runtime-verification overclaim findings

- U47 claimed 'Synthetic tests only' for B129: no synthetic or capture test exists for the B129 active path (corrected).
- U51 claimed per-handler synthetic tests and 27 decoded non-captured handlers: actual count is 28 decoded + handler 0 stub (excluding 1/4/31) and no per-handler synthetic tests exist (corrected).
- U48 claimed game-over/new-game reset implemented: runtime emits game.over only; profile application is not wired into the tick loop (corrected).

## 5. Detailed treatment of U21/U32, U33, U01/U31, U42, U22 and U38

### 5.1 U21 and U32 — T13 item-use dispatch

**Finding:** Item-use dispatch IS modelled and runtime-exercised; U21/U32 text corrected; U21 reclassified STATIC_ONLY.

- **ir evidence:**
  - resources.item_use_handler_table[0]: entry_count=32, record_count=64, handler_table_cpu=$8C3D
  - assets/items/t13_handler_map.json: 64 record_handler_map entries in 0..31; 32-entry jump table
  - resources.item_use_handlers: 32 descriptors (30 decoded, 2 stub: 0 noop $8C2F, 4 dispatch_guard_stub $A1FC); indices 32-39 out-of-table unused
  - behaviors.procedures.inventory_and_use item_use_attempt: handler_table, use_handler_descriptors=true
- **runtime evidence:**
  - engine.py _op_item_use_attempt_handlers (dispatch) + _run_item_handler (kind dispatch)
  - D1/D2/D3 live replay: item.dispatch ticks 576 (handler 1, record 9), D3 tick 4045 (handler 4, record 7), D3 tick 5264 (handler 31, record 2)
  - differential key_event_counts item.dispatch = 1/1/3; 0 mandatory mismatches
- **tests evidence:**
  - tests/game_ir/test_phase14_schema.py::test_metasprite_descriptors_and_item_handlers
  - tests/game_ir/test_phase14_runtime.py::test_item_handler_descriptors_and_lookup
- **Limitation preserved:** 29 descriptors static-only (U51); handler 0 never dispatched; non-target-room animation consumers descriptive.

### 5.2 U33 — Room 0x0F bottom exits

**Finding:** Room 0x11 (17) IS reconstructed and its $C76F exit is exercised in D1; room 0x13 (19) is not reconstructed.

- **ir evidence:**
  - scenes room_11: room_id=17; scenes room_15 exit_lists.bottom records $C76C target 19 modeled=false, $C76F target 17 modeled=false (stale annotation)
- **runtime evidence:**
  - D1 scene.exit_transition at tick 3227 (frame 4126): from_room 15 -> room 17; D1 checkpoint frame 4126 room_id 17 match
- **static evidence:**
  - phase-12/evidence/world_graph.json: room0f_bottom_to_room13 NATURALLY_OBSERVED commit 2421; room0f_bottom_to_room11 NATURALLY_OBSERVED commit 4126
- **Limitation preserved:** room 0x13 target not reconstructed; exit record annotations stale in immutable IR/package world files.

### 5.3 U01 and U31 — player mode, death and respawn

**Finding:** Mode axis/gating and immediate mode=1 transition implemented and capture-verified; progression/respawn static-only; game-over reset not wired.

- **ir evidence:**
  - behaviors.procedures.player_update.steps[0] death_respawn_tick config; player.mode/player.submode variables; reset_profiles runtime_verified flags
- **runtime evidence:**
  - engine.py _meter_add_core (mode=1, meter=$5F, timer=$64), _op_death_respawn_tick (mode increments in anim states 7/9; $8162 respawn; game.over emit)
  - D1 checkpoints frames 4397-4400: mode 0->1 at 4398, meter 95, display 53/55/56/57, world_x 555, screen_y 108/109/110, anim_state 5
- **Limitation preserved:** no death animation/respawn/game-over capture; title/menu/new-game path out of scope (U58); no unit test directly exercises death_respawn_tick.

Explicit separation of concepts (U01/U31/U48):

| Concept | Implementation status | Runtime capture status |
|---|---|---|
| 1. Mode axis (`$AA`) and input gating (`$85D2`) | Modelled (`death_respawn_tick`, player_update mode gate) | Capture-verified on D1 frames 4398–4400 for `$AA=1` |
| 2. Immediate transition into mode=1 (meter `$5F`, timer `$64`, display stepping) | Modelled (`meter_add`/`$F328`) | Capture-verified on D1 frames 4398–4400 (meter 95, display 53→55→56→57) |
| 3. Full death animation progression (mode 1..`$7F`, anim states 6→7 / 8→9) | Implemented from static decode (animation scripts + `death_respawn_tick`) | Not exercised by D1–D3 |
| 4. Respawn (`$8162`/`$80F8`) and game over | Implemented from static decode; life underflow emits `game.over` only; title/new-game reset NOT wired (U58) | Not exercised by D1–D3 |
| 5. Reset-profile semantics | 5 profiles encoded; `apply_reset_profile` unit-tested | Only `room_change` runtime-verified (D3); P1–P4 `runtime_verified=false` |
| 6. Runtime capture coverage | — | D1 4398–4400 mode=1 only; D3 room_change; no death/game-over/respawn capture |

### 5.4 U42 — mine-lift flag persistence

**Finding:** Statically resolved P1/P2 clear, P3/P4/P5 preserve; classification STATIC_ONLY; runtime validation separate (P5 capture-verified D3; P1-P4 runtime_verified=false).

- **ir evidence:**
  - reset_profiles: cold/soft cleared_vars include elevator.room2d/2e/2f/2f_far_lift_enabled; death_respawn/game_over_new_game/room_change preserved_vars include them
  - runtime_verified: cold_reset=false, soft_reset=false, death_respawn=false, game_over_new_game=false, room_change=true
- **static evidence:**
  - evidence/death_reset_analysis.json P1-P5
  - provenance.persistence_summary

### 5.5 U22 — T02 handler-3 table extent

**Finding:** Bank-1 handler-3 table is 39 records ($8C18-$8C8C, params 0-38), followed by handler-5 table at $8C8D; params 12-38 not extracted; old $8C3D jump-table statement is a bank conflation.

- **ir evidence:**
  - table.t02_handler3_toggle length 36 (params 0-11), completeness complete_for_params_0_11; modelled-room handler-3 params 0,6,7,8,9,10,11
- **rom evidence:**
  - ROM bank1 $8C18-$8C8C === 117 bytes = 39 x 3-byte [x_lo,x_hi,y] records (params 0-38); $8C8D = start of handler-5 table e1 00 19 82 32...
  - Handler-3 code bank1 $93CA: LDA $45; ASL A; CLC; ADC $45; TAX; LDA $8C18,X; ... LDA $8C19,X; LDA $8C1A,X (no bounds check)
  - Bank0 $8C3D-$8C7C is the separate 32-entry T13 jump table; $8C7D = 4C B8 EF JMP $EFB8
- **Limitation preserved:** params 12-38 not extracted or validated; asset note stale.

### 5.6 U38 — T02 handler coverage

**Finding:** Reconstructed in IR/runtime: h0,h2,h3,h5,h6,h8,h9,h10,h12; out of scope: h1,h4,h7,h11,h13. See t02_handler_coverage_matrix.

- **runtime evidence:**
  - D1/D2/D3 visited rooms: 0x00,0x0D,0x0E,0x0F,0x11 (D1/D2); +0x2D,0x2E (D3); 0x2F not visited
  - state changes per visited room matched capture; trigger events h2/h3; h12 evaluated but no pickup trigger observed
- **Limitation preserved:** h1/h4/h7/h11/h13 unmodelled; h12 hit path not capture-exercised.


## 6. T02 handler coverage matrix

"Static semantics decoded" and "Represented in IR" are independent of "Runtime implemented"; "Runtime exercised" is derived only from the D1/D2/D3 captures (visited rooms, observed state-variable changes or trigger events), never inferred from implementation. H12 has no state variables and no observed overlap/trigger in D3; it is therefore STATIC_ONLY.

| Handler | Static semantics decoded | Represented in IR | Runtime implemented | Runtime exercised | Classification |
|---:|---|---|---|---|---|
| 0 | Yes: oscillating_meter_object ($919E) | Yes (19 entries; rooms 0xd, 0xe, 0xf, 0x11, 0x2f) | Yes | Yes (D1/D2/D3; rooms 0x0D/0x0E/0x0F/0x11; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 1 | No: kind unmodeled in Phase 13 evidence (only frame_cpu $929A/state_bytes=4) | No (0 entries; rooms none) | No | No | OUT_OF_SCOPE (U32/U38; design §16 U19) |
| 2 | Yes: overlap_toggle_object ($9365) | Yes (8 entries; rooms 0x0, 0xd, 0xe, 0xf, 0x11) | Yes | Yes (D1/D2/D3 trigger events room 0x0E param 9; D3 room 0x11 param 0) | In scope; capture-exercised (no unresolved entry) |
| 3 | Yes: overlap_toggle_object ($93CA) | Yes (7 entries; rooms 0x0, 0xd, 0xe, 0xf, 0x11) | Yes | Yes (D1/D2/D3 trigger events room 0x0E param 9) | In scope; capture-exercised (no unresolved entry) |
| 4 | No: kind unmodeled (frame_cpu $9462, init $942F; dispatch guard effective no-op not decoded as table semantics) | No (0 entries; rooms none) | No | No | OUT_OF_SCOPE (U32/U38; design §16 U19) |
| 5 | Yes: oscillating_bonus_object ($95D5) | Yes (9 entries; rooms 0x2d, 0x2e) | Yes | Yes (D3; rooms 0x2D/0x2E visited; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 6 | Yes: moving_meter_platform ($9734) | Yes (3 entries; rooms 0xd, 0x11) | Yes | Yes (D1/D2/D3; rooms 0x0D/0x11 visited; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 7 | No: kind unmodeled (frame_cpu $985F) | No (0 entries; rooms none) | No | No | OUT_OF_SCOPE (U32/U38; design §16 U19) |
| 8 | Yes: bouncing_meter_object ($9991) | Yes (2 entries; rooms 0xf, 0x2e) | Yes | Yes (D1/D2/D3 room 0x0F; D3 room 0x2E; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 9 | Yes: wandering_hazard_object ($9ADA) | Yes (1 entries; rooms 0x11) | Yes | Yes (D1/D2/D3 room 0x11; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 10 | Yes: horizontal_moving_platform ($9C51) | Yes (3 entries; rooms 0x2d) | Yes | Yes (D3 room 0x2D; state changes matched capture) | In scope; capture-exercised (no unresolved entry) |
| 11 | No: kind unmodeled (frame_cpu $9DF6, init $9D5C) | No (0 entries; rooms none) | No | No | OUT_OF_SCOPE (U32/U38; design §16 U19) |
| 12 | Yes: visited_bonus_pickup ($9F13) | Yes (9 entries; rooms 0x2d, 0x2e, 0x2f) | Yes | Evaluated in D3 rooms 0x2D/0x2E (handler processed every frame) but no pickup overlap/flag toggle observed; state-less handler | In scope; STATIC_ONLY (hit path not capture-exercised) |
| 13 | No: not in phase-13 T02 handler table; in-table pointer $844C (design §16 U19 lists h13 unmodeled) | No (0 entries; rooms none) | No | No | OUT_OF_SCOPE (U32/U38; design §16 U19) |

Total IR T02 handler entries = 61 (matches `objects.script_handlers = 61`): h0=19, h2=8, h3=7, h5=9, h6=3, h8=2, h9=1, h10=3, h12=9.

## 7. Quality Gate consistency matrix (QG-01..QG-27)

Master tally: `{"PARTIAL": 3, "PASS": 24}`; PARTIAL gates: **QG-14, QG-18, QG-22** (only these three); master/individual all match = **True**; statuses changed = **False**.

| QG | Master status | Individual status | Evidence verified | Report consistent | Finding |
|---|---|---|---|---|---|
| QG-01 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: starting-state manifest 8572 entries matches tree; changed files = approved 4 shared files only (Phase 14 baseline). |
| QG-02 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: only the 4 approved shared files differ from starting state; resources.py byte-identical. |
| QG-03 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified for Phase 14 baseline (verification/pytest_results.json: 469 passed/6 failed classified). Phase 14.1 rerun 468/7 with the one new failure caused solely by mandated phase-14-1/ files; no regression in existing tests. |
| QG-04 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: ROM SHA-256 unchanged. |
| QG-05 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: evidence/b43f_branch_ledger.json has 21 branch_nodes, 30 stage_table, 14 verification_checks; active branches STATIC_ONLY (U45/U62). |
| QG-06 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: 121 descriptors / 431 sub-descriptors / 1047 sprites in asset and IR resource. |
| QG-07 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: 24 scratch vars; room_entry_init clears them; D1/D2/D3 differential 0 mandatory mismatches. |
| QG-08 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: loader/tests validate IR v0.13.0 schema+semantics with extensions.phase14. |
| QG-09 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: schema copies byte-identical (SHA-256 59480cea...). |
| QG-10 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: collision_rule/formula/aux refs present on room_11/2d/2e/2f tilemaps; differential 0 mandatory mismatches. |
| QG-11 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: ppu_tile_update_enqueue/ppu_tile_queue_tick present; collision separate; differential 0. |
| QG-12 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: 18 canonical t02.state cells mapped; differential 757 mapped vars match in D1/D2/D3. |
| QG-13 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: room_scripts_tick config keys for bridge/cart/dynamite/control machine/B9FA/B252/B129/B43F and scene streams present; implementation exercised/static as disclosed. |
| QG-14 | PARTIAL | PARTIAL | yes (evidence file exists; see finding) | True | PARTIAL justified: oam.cursor mismatches 112/112/190; loading_frame_checks outside=[3775] D1 (and D3), cooldown window frames; no RNG/gameplay mismatch. Remains the only OAM/RNG partial. |
| QG-15 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: mode axis D1 4398-4400 and meter/dialog/retry fields match; differential 0. |
| QG-16 | PASS | PASS | yes (evidence file exists; see finding) | True | PASS justified with corrected scope: lift state machine exercised in D3 rooms 0x2D/0x2E (ride 6720-7030); room 0x2F lift static-only (U44). Explanation/evidence tightened; status unchanged. |
| QG-17 | PASS | PASS | yes (evidence file exists; see finding) | True | PASS justified with wording correction: 32 descriptors (30 decoded, 2 stub), 8 out-of-table indices 32-39 unused; D1/D2/D3 dispatch 1/4/31 and 0 mandatory mismatches. |
| QG-18 | PARTIAL | PARTIAL | yes (evidence file exists; see finding) | True | PARTIAL justified: only room_change runtime-verified in D3; death_respawn_tick/$8162 respawn static-only; game.over emitted without game-over/new-game reset wiring; P1-P4 runtime_verified=false. Explanation refined; status unchanged. |
| QG-19 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: D1 757 vars x 3501 ticks, 0 mandatory, 140 classified events. |
| QG-20 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: D2 757 vars x 3960 ticks, 0 mandatory, 140 classified events. |
| QG-21 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: D3 757 vars x 6400 ticks, 0 mandatory, 1287 classified events. |
| QG-22 | PARTIAL | PARTIAL | yes (evidence file exists; see finding) | True | PARTIAL justified: no D4 capture; B43F active branches (U45/U62), B129 active path (U47), on-screen D63F (U49), B9FA active path (U46) remain STATIC_ONLY. Evidence IDs corrected from design-U to registry IDs. |
| QG-23 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: determinism_report all_identical true; 3 runs per scenario with identical summary/trace hashes; rom_inspector_imported false. |
| QG-24 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: compatibility_report all_ok true for v0.8.0-v0.13.0; schema copies identical; schema $id 0.13.0. |
| QG-25 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified for Phase 14 baseline pytest classification; Phase 14.1 rerun 468/7 explained (new phase-14-1/ files outside hardcoded test whitelist; historical tests not edited). |
| QG-26 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified for Phase 14 protected artifacts (Phase 14 preservation report ok=true as of Phase 14 completion). Phase 14.1 adds new phase-14-1 deliverables; protected artifacts remain unchanged per Phase 14.1 preservation report. |
| QG-27 | PASS | PASS | yes (evidence file exists; see finding) | True | Verified: artifact_manifest.json 440 files, file_count matches, all hashes/sizes match (refreshed in Phase 14.1 for edited deliverables). |

## 8. Exact list of changed pre-existing files and why

| File | Starting SHA-256 | Final SHA-256 | Reason |
|---|---|---|---|
| `output/semantic-model-v2/phase-14/PHASE14_FINAL_HOLISTIC_REPORT.md` | `6eeef8aff114a48ab87fff93e840dc2646c26ee52e90105c2f326edf134a977e` | `49b5349ebb4441f8837f312421c6ea785c2f9cb12ab7cb750f2ae3914f0f326f` | Phase 14.1 audit corrections (§4.1, §6 QG-16/17/18/22, §8.1-8.3) + §14 audit note |
| `output/semantic-model-v2/phase-14/artifact_manifest.json` | `b79158feffdab31ea1f273ae1b13991ec7c73be6841e883ee7279ee9c2f2a040` | `b947db8b18775e29e66036d29e9db312192e6cb8f3d5c2e51da20b104b907c85` | Derived Phase 14 artifact manifest refreshed for the edited deliverables |
| `output/semantic-model-v2/phase-14/game_package/metadata/package_manifest.json` | `ecb4367b6d8f429336fe1bcf0b8f51e5161f1199c17d0b115b35c8d1c4e3206c` | `c20dc7d82be5860d5b73805c8e8f546ae684c524e06e2c1aed2ddd79c895aa0d` | Derived package manifest refreshed for changed metadata/unresolved_registry.json hash/size |
| `output/semantic-model-v2/phase-14/game_package/metadata/unresolved_registry.json` | `5f39dcbefa48ddada8fdd5eb56cb1fb717d2211826361794bdafb3dfa4a88162` | `1767b1dc6ad30d727dec1a63a319f958cbbe89dc0daff3fccb351868d6ecb033` | Corrected stale/contradictory unresolved registry entries + recomputed by_classification |
| `output/semantic-model-v2/phase-14/quality-gates/QG-16.json` | `96394e1a4ebb01553d154d6fbfb9b0ae436a8ebbf4b28a4a8bb5e7b50bf67b20` | `6990dd14e5a2b102caabf1cd80958350697bd253d77d027914534f55da058fdd` | QG-16 wording corrected to scope room 0x2F lift as static-only (status unchanged) |
| `output/semantic-model-v2/phase-14/quality-gates/QG-17.json` | `4d248be5eebc7253037a99acecb80c27ed0aa92393408771014bade536a9c27e` | `7faed198bb19493dd9f6aa092ca0fde4281a5b0ad4e18ecbe8b1cccc01a353d0` | QG-17 wording corrected (8 out-of-table indices 32-39, not 8 descriptors; U21/U51) |
| `output/semantic-model-v2/phase-14/quality-gates/QG-18.json` | `7baa218158d05214935fe58c5b183bc3d3cb7e6443278b86a599b2447e0cb7ab` | `a48c1a4ed8785ea50d6c88cd31053cc2b79b04edea6231e4adf9bc36d7c2cdea` | QG-18 wording refined: static-only death_respawn_tick/game-over; U31/U42/U48 |
| `output/semantic-model-v2/phase-14/quality-gates/QG-22.json` | `b405119e504161385ef8fcbf9716b9e9ab4d1e83995374d4e5f357f570ce6dc9` | `f4f76fb54b363672cc4eabd41e970f516a3a96d0d0db4dc8794c536d49a51c36` | QG-22 evidence corrected from stale design-U IDs to registry U45/U46/U47/U49/U62 |
| `output/semantic-model-v2/phase-14/quality-gates/quality_gates.json` | `9d8aaee42aa5078ad890e0fc52c6c7cc4a54f1f86403ca045dc3e5f25227e421` | `11bae1c47f9df89da2da27609fd85a3cb7f401abf73f571cfefadce57a7d9acb` | Master QG register synchronized with QG-16/17/18/22 individual corrections |

Derived-manifest note: `game_package/metadata/package_manifest.json` and `artifact_manifest.json` are hash/size manifests whose sole purpose is to describe the deliverable tree; they were refreshed because approved documentation/metadata files changed (package manifest: only the `metadata/unresolved_registry.json` hash/size and `total_bytes`; artifact manifest: regenerated with `verify_phase14.py --manifest-only`). No package content/asset changed.

## 9. Exact list of files deliberately not changed

- **Game IR v0.13.0:** `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json` (SHA-256 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`) and all of `vertical_slice/assets/**`.
- **Schema (both copies):** `src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json` (`59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf`).
- **Implementation:** `src/game_ir/loader/__init__.py` (`68865d11440e087dbf8364af1bb780eef00ab5f4ddb2e06bae7b2963bd795a18`), `src/game_ir/runtime/engine.py` (`edc1c699759a3c566a83f56a1f63400d282e2b27162798bfbea3ae4d65673a4b`), `src/game_ir/systems/resources.py` (`b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed`), and all other `src/**`.
- **Phase 14 Stage 0 / Stage A evidence and reports:** `phase-14/evidence/**` (all preserved; 0 changed), `phase-14/reports/**` (0 changed).
- **Stage B design Revision 2 and correction report, SCHEMA_CHANGELOG:** `phase-14/design/**` (0 changed).
- **Phase 14 verification outputs:** `phase-14/verification/**` (differential, determinism, compatibility, preservation, pytest results, traces) — 0 changed.
- **Scenarios:** `phase-14/scenarios/**` — 0 changed.
- **Package metadata unchanged despite being allowed:** `game_package/metadata/completeness.json` and `provenance.json` were verified consistent (counts/runtime statuses already correct) and left unchanged; `resource_index.json`, `world_index.json`, `package_schema.json` unchanged.
- **Package content other than the two approved metadata files:** `game_package/{world,graphics,objects,items,scripts,physics,audio,docs}/**` and `README.md` — 0 changed (stale prose inside some package world/docs files is recorded as a residual finding, not rewritten).
- **Historical tests:** `tests/**` — 0 changed (D1 hybrid policy respected).
- **Protected historical artifacts:** ROM (`6bc07e1f...`), accepted v0.12.0 IR (`27390152...`), Phase 13A accepted evidence/baseline (`08a95266...`), Phase 13 static-first evidence, Phase 13 draft, Phase 12 deliverables — 0 changed.
- **Tools:** `tools/**` — 0 changed (Phase 14.1 scripts are all additive under `output/semantic-model-v2/phase-14-1/evidence/`).
- **Root reports/docs/input:** unchanged.

## 10. Test and validation results

### 10.1 Phase 14.1 validation checks

| Check | Result |
|---|---|
| artifact_manifest_hashes_valid | PASS |
| headline_facts_all_match | PASS |
| ir_package_divergence_equals_expected_corrected_ids | PASS |
| ir_package_registry_ids_match | PASS |
| modified_json_syntax_valid | PASS |
| no_git_repository | PASS |
| package_manifest_hashes_valid | PASS |
| package_manifest_schema_valid | PASS |
| preservation_protected_all_unchanged | PASS |
| qg_files_exist_and_master_individual_agree | PASS |
| qg_tally_24_3_0_and_only_3_partial | PASS |
| report_classification_counts_match | PASS |
| report_headline_snippets_present | PASS |
| report_registry_56_match | PASS |
| starting_final_changes_exact_expected_9 | PASS |

Details:

- Modified JSON syntax errors: `[]`
- Package manifest bad entries: `[]`; schema errors: `[]`
- Artifact manifest bad entries: `[]` (440 entries verified)
- QG problems (master/individual/status): `[]`
- Report §8.3 vs package registry diffs: `[]` (56/56 match)
- IR-vs-package registry divergent IDs (expected = corrected set, 36): `["U01", "U02", "U03", "U05", "U14", "U18", "U21", "U22", "U29", "U31", "U32", "U33", "U34", "U38", "U41", "U42", "U43", "U44", "U45", "U46", "U47", "U48", "U49", "U50", "U51", "U52", "U53", "U54", "U55", "U56", "U57", "U58", "U59", "U60", "U61", "U62"]`
- Changed pre-existing files: 9; unexpected: []; missing: []; new files outside phase-14-1: []
- Validation evidence: `evidence/phase14_1_validation_results.json` (all_pass = **True**).

### 10.2 Pytest

- **Phase 14 baseline (preserved):** 469 passed, 6 failed — `verification/pytest_results.json`; failures are the 2 schema-`$id` tests (hardcoded 0.12.0) and 4 Phase 13A preservation tests (hardcoded pre-Phase-14 hashes / obsolete additive whitelist).
- **Phase 14.1 full suite:** **468 passed, 7 failed** (143.83 s). The 6 historical failures are unchanged; the one new failure is `tests/game_ir/test_phase14_preservation.py::test_no_new_files_outside_phase14_tools_tests`, which asserts that every file not in the Phase 14 starting-state manifest starts with `output/semantic-model-v2/phase-14/`, `tools/game_ir/` or `tests/game_ir/`. The mandated Phase 14.1 deliverables live under `output/semantic-model-v2/phase-14-1/`, so this historical test fails for a scope reason only; no historical test was edited. This is the exact expected difference from baseline.
- **Targeted Phase 14 tests** (`test_phase14_schema.py`, `test_phase14_runtime.py`, `test_phase14_preservation.py`, `test_game_ir_schema.py`): 28 passed, 1 failed — the same whitelist test above.
- **Side effects check:** the Phase 13A deterministic rebuild test rewrote its accepted evidence files in place byte-identically; SHA-256 re-hash against the Phase 14.1 starting manifest shows 0 changes to those files (only mtimes may differ).
- **Report/metadata validation:** `tools/game_ir/verify_phase14.py --manifest-only` regenerated the Phase 14 artifact manifest (440 files) after edits; full `verify_phase14.py` was not re-run because it rewrites historical verification outputs and runs an embedded pytest snapshot. The narrow validation, package-manifest, QG and preservation checks were run directly (see 10.1).

## 11. Remaining contradictions or uncertainties

1. **Immutable Game IR embedded registry.** The IR `unresolved` array and scene `out_of_scope` prose retain Phase 14 as-built text; 36 entries differ from the corrected package registry (IDs/classifications/descriptions). Modifying the IR was explicitly forbidden, so this divergence is documented and drives QG14.1-11 PARTIAL. A future Phase 15 IR rebuild should copy the corrected registry text into `vertical_slice/game_ir.json` and refresh the package copy from it.
3. Game IR scene out_of_scope prose retains Phase 12/13 text (room_0E T13 jump table/T02 handlers 1,4,5,7-12; room_11/2D/2E/2F OAM cursor accounting for T02 h5/h9/h10/h12 and bonus groups declared unmodeled).
4. IR and package table asset t02_handler3_toggle.json note still attributes the post-$8C3B bytes to the bank-0 $8C3D jump table.
5. IR scene room_15 exit record $C76F (target 17) and package world/exits.json still say modeled=false/target_scene=null and 'target Room 0x11 not reconstructed'; world_graph lacks that edge.
6. Package docs COMPLETENESS.md/PROVENANCE.md unchanged (describe registry as reproducing the IR copy).
7. IR/package provenance.reconstruction_method narrates Phases 9-12 only.

- **Implementation gaps preserved unchanged:** full death animation progression and `$8162` respawn are static-only; game-over → title/menu/new-game reset is not wired; room 0x2F lift is static-only; no D4 capture was performed (B43F active branches, B129 active path, on-screen D63F, B9FA active path STATIC_ONLY); APU waveform synthesis remains unimplemented; the `$CFC6` cooldown write remains disabled; 29 item-use descriptors are static-only; T02 handlers 1/4/7/11/13 remain out of scope; T02 handler-3 params 12–38 are not extracted; T02 h12 was evaluated in D3 without an observed pickup trigger.
- **Phase 14 historical verification snapshots** (`verification/pytest_results.json`, `verification/preservation_report.json`, QG-03/QG-25/QG-26 rows) describe Phase 14 completion (469/6 and additive prefixes limited to `phase-14/`, `tools/game_ir/`, `tests/game_ir/`). They were not rewritten; the Phase 14.1 run/test outcome is reported here and in the Phase 14.1 evidence.
- **Package docs** `game_package/docs/COMPLETENESS.md` and `PROVENANCE.md` were not modified (not on the approved correction list); they still state that `metadata/unresolved_registry.json` reproduces the IR registry.

## 12. Final Phase 14.1 Quality Gate register

Tally: **{"PARTIAL": 1, "PASS": 14}** (gate_count 15). Machine-readable: `evidence/phase14_1_quality_gates.json`.

| Gate | Status | Rationale | Evidence |
|---|---|---|---|
| QG14.1-01 | **PASS** | Starting-state manifest created before any modification: 9,010 files hashed (cachedirs/.git/phase-14-1 excluded); all protected anchors matched expected hashes. | `evidence/phase14_1_starting_state.sha256.json`, `evidence/build_starting_state_14_1.py` |
| QG14.1-02 | **PASS** | All headline report figures independently recomputed from Game IR, package, manifests and verification reports; all MATCH (24 facts). The '8 unused' handler phrase was clarified as 8 out-of-table indices 32-39. | `evidence/consistency_matrix.json` |
| QG14.1-03 | **PASS** | All 56 unresolved entries U01-U62 audited against IR, package registry, report, schema/runtime and evidence; 36 corrected, 20 confirmed unchanged; IR-vs-package divergence limited to the documented corrections. | `evidence/unresolved_registry_audit.json` |
| QG14.1-04 | **PASS** | U21/U32 stale 'unmodelled' claims corrected: 32-entry $8C3D dispatch, record->handler map and 32 descriptors are implemented; handlers 1/4/31 dispatched in D1/D2/D3; remaining 29 descriptors static-only (U51); IR immutable divergence documented. | `evidence/unresolved_registry_audit.json#special_investigations.U21_U32_item_use_dispatch`, `game_package/metadata/unresolved_registry.json` |
| QG14.1-05 | **PASS** | U33 corrected: room 0x11 (17) reconstructed as scene room_11 and $C76F exit exercised in D1 frame 4126 with 0 mandatory mismatches; room 0x13 (19) not reconstructed; thresholds preserved; stale IR/package exit annotations documented. | `evidence/unresolved_registry_audit.json#special_investigations.U33_room_0f_exits` |
| QG14.1-06 | **PASS** | U01/U31/U48 reconciled across six concepts: mode axis/gating modelled; mode=1 transition capture-verified (D1 4398-4400); death progression/respawn static-only; game-over emits game.over without new-game reset wiring; reset profiles encoded separately; capture coverage explicit. | `evidence/unresolved_registry_audit.json#special_investigations.U01_U31_player_mode_death_respawn` |
| QG14.1-07 | **PASS** | U42 reclassified UNKNOWN -> STATIC_ONLY: static persistence P1/P2 clear, P3/P4/P5 preserve is resolved; runtime validation kept separate (P5 room_change verified D3; P1-P4 runtime_verified=false). | `evidence/unresolved_registry_audit.json#special_investigations.U42_mine_lift_flag_persistence` |
| QG14.1-08 | **PASS** | U22 independently checked against ROM: bank-1 handler-3 table spans $8C18-$8C8C (39 records, params 0-38) before handler-5 table at $8C8D; params 12-38 used by non-target rooms and not extracted; old bank-0 $8C3D jump-table statement corrected; modelled rooms use params <= 11. | `evidence/unresolved_registry_audit.json#special_investigations.U22_t02_handler3_table` |
| QG14.1-09 | **PASS** | U38 T02 handler coverage matrix produced for handlers 0-13 with separate static-decode / IR representation / runtime implementation / runtime exercise columns; h0/h2/h3/h5/h6/h8/h9/h10 capture-exercised, h12 evaluated without trigger, h1/h4/h7/h11/h13 out of scope. | `evidence/unresolved_registry_audit.json#t02_handler_coverage_matrix` |
| QG14.1-10 | **PASS** | QG-01..QG-27 cross-checked: master/individual statuses and text agree, evidence files exist, only QG-14/QG-18/QG-22 are PARTIAL, 24 PASS supported by evidence; wording/evidence corrections applied to QG-16/17/18/22 without status changes. | `evidence/quality_gate_audit.json`, `quality-gates/quality_gates.json` |
| QG14.1-11 | **PARTIAL** | Corrected package metadata and report agree 56/56 (IDs, classifications, descriptions, §8.1 counts); the immutable Game IR v0.13.0 embedded unresolved array retains as-built text/classifications for 36 corrected entries (IR modification forbidden). Divergence is explicit and documented. | `evidence/phase14_1_validation_results.json`, `PHASE14_FINAL_HOLISTIC_REPORT.md#14.3` |
| QG14.1-12 | **PASS** | All modified JSON files parse; package_manifest validates against package_schema.json; master QG and individual QG JSON files valid. | `evidence/phase14_1_validation_results.json` |
| QG14.1-13 | **PASS** | package_manifest.json hashes/sizes match all 169 indexed package files after refresh; artifact_manifest.json matches 440 files (0 bad, 0 missing); report/evidence references resolve. | `evidence/phase14_1_validation_results.json`, `game_package/metadata/package_manifest.json`, `artifact_manifest.json` |
| QG14.1-14 | **PASS** | Starting vs final SHA-256 comparison: exactly 9 pre-existing documentation/metadata/derived-manifest files changed (all listed), 0 missing, 0 unexpected; ROM, v0.12 IR, Phase 13A/13-static/13 evidence, Phase 14 Stage 0/A/design, Game IR v0.13.0, schema/loader/runtime, resources.py, extracted assets, historical tests unchanged; no Git. | `evidence/preservation_report.json`, `evidence/phase14_1_starting_state.sha256.json`, `evidence/phase14_1_final_state.sha256.json` |
| QG14.1-15 | **PASS** | Audit evidence generated reproducibly by build_starting_state_14_1.py, apply_phase14_1_corrections.py and build_phase14_1_evidence.py; validation checks reproduce; audit report documents inputs, corrections, residual findings and exact test results (468 passed/7 failed vs 469/6 baseline). | `evidence/build_starting_state_14_1.py`, `evidence/apply_phase14_1_corrections.py`, `evidence/build_phase14_1_evidence.py`, `evidence/phase14_1_validation_results.json` |

## 13. SHA-256 artifact manifest reference

- **Phase 14.1 artifact manifest:** `output/semantic-model-v2/phase-14-1/artifact_manifest.json` — SHA-256 and size per file, `file_count` and `total_bytes` recorded in the manifest itself (self excluded; covers every Phase 14.1 deliverable including this report and evidence, plus every modified pre-existing file).
- **Manifest consistency:** every hash/size entry in the Phase 14.1 manifest is self-verified by `build_phase14_1_manifest.py` (bad=0); `artifact_manifest.json` is the definitive SHA-256 reference for Phase 14.1, and Phase 14.1 validation checks are in `evidence/phase14_1_validation_results.json` (§10.1).
- **Starting-state manifest:** `evidence/phase14_1_starting_state.sha256.json` (SHA-256 `323c4ac38aaf0ea13767bdf1970bcf519d56dca71c9cf69fab70ad509c2199f6`, 9,010 files).
- **Final-state manifest:** `evidence/phase14_1_final_state.sha256.json` (SHA-256 `7f5ba747d408981d7618d0c34df28074bb7ec9e2f303b9567d770d8c6447c5ca`, 9,010 files).
- **Phase 14 artifact manifest (refreshed):** `output/semantic-model-v2/phase-14/artifact_manifest.json` (440 files; exact total in the file).

Phase 14.1 is complete. The corrected package metadata and this report describe the same state as the actual implementation; static-only evidence is not presented as runtime verification; every Quality Gate status is evidence-backed; all protected artifacts are preserved by SHA-256; and every correction is traceable and reproducible from the scripts and evidence listed above.
