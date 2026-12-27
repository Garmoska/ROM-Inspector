# Phase 7 — Acceptance Report

**Overall status: `PASSED`**

This report evaluates every Phase 7 acceptance criterion independently and reports subsystem-level results separately. A state-injected harness capture validates the room loading mechanism only and is never represented as natural gameplay reachability.

## 1. Preflight result

- Decision: **PASSED** (`IMPLEMENTATION_PREFLIGHT.md`).
- 33/33 inspection-report hashes matched; 203/203 existing tests passed; preservation baseline covered 992 files; MesenCE + FCEUX infrastructure available; Phase 6 engine reusable unchanged.

## 2. Implementation summary

New additive modules: `room_architecture.py` (ROM-derived room/descriptor discovery), `chr_operation_discovery.py` (generic Phase-6-compatible operation sets), `chr_ram_scenarios.py` (scenario model, orchestration, carryover, generic runtime correlation), `fa94_reference.py` (independent 6502 reference execution), `phase7_verify.py` (deterministic verification, Evidence/model/schema/reports). New tests under `tests/`. No Phase 5/6 source, test, model, schema, capture or report was modified.

## 3. Architecture and modules

- Option C with Option B as data layer: ROM room architecture → generic loader operation discovery → scenario data/orchestration → unchanged Phase 6 `ChrRamTimeline` → separate runtime correlation/comparison → Evidence/semantic model.

## 4. Room inventory results

- 51 T01 pointers; 50 normal headers; 13 descriptor tables; 50 maps; 297 inline entries (92 unique source blocks); 332 T02 entries (49 rooms; 0x10 missing); 64 T13 records; 50 exit lists; 31 scripted transitions. Static reachability: 49 normal rooms reachable from room 0; room 0x10 unreached (static only). Room 0x32 anomaly and unresolved fields explicitly recorded.

## 5. Operation discovery results

- Generic discovery succeeded for all 50 normal rooms (room-change operation count 8..22 per room, total 759; room 0x0E has 19 and the full room-0 path has 31). No room-0-specific addresses in generic functions.

## 6. Room-0 regression results

- 31 operations, 31,648 writes, 8,192 known bytes at frame 960, zero mismatches vs FCEUX and MesenCE captures; static fields and byte payloads identical to Phase 6 (`equivalent=True`). Operation IDs are namespaced; provenance text differences documented.

## 7. Room-0x0E scenario results

- Fresh-unknown: 19 operations, 8,032 writes, 7,840 known, **352 explicitly unknown** (no binary emitted; mask only).
- Carried from room 0: 8,192 known; 352 carryover bytes retain prior room-0 final writers.
- Full state-injected scenario: 63 operations, 47,392 writes; frame-914 room 0x0E image SHA-256 `71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa` is byte-identical to Experiment B snapshot `chr_0914.bin`.
- Snapshot comparison: 32/32 frames compared, 0 mismatches, 18174 unknown bytes skipped.

## 8. Natural versus state-injected reachability

- **Natural gameplay reachability: NOT ESTABLISHED.** A bounded 1,750-frame natural-input exploration stayed in room 0; visited flag `$073D[0]` was never set.
- **State-injected harness: USED.** One-shot `emu.write` at frame 900 at `$8AE4` set record-0 preconditions so the game's own `$A54D` trigger loaded room 0x0E (frame 900) and reverse record 8 returned to room 0 (frame 915). Classification: `state_injected_harness`; it validates the room loading mechanism and is not gameplay reachability proof.

## 9. Runtime capture experiments and hashes

| Experiment | Classification | Frames/Snapshots | PPU trace SHA-256 (prefix) | Completeness |
|---|---|---|---|---|
| A intermediate | natural_scripted_input_schedule | 1205 / 17 | 8339660517588a7b | True |
| B room 0x0E | state_injected_harness | 1000 / 32 | 5ccf3acc7432d407 | True |
| B natural attempt | natural_input_attempt | 1750 / 0 | n/a (state log only) | complete |

- Experiment A reproduces all Companion Capture 01 overlapping streams and snapshots (240/600/960/1200/1205) byte-for-byte.
- All capture artifacts (scripts, metadata, snapshots) are copied under `capture_artifacts/`; full hashes are in `runtime_capture_manifest.phase7.json`.

## 10. FA94 validation results

- Structurally decoded: 19/19; independently cross-checked against 6502 reference: 19/19; runtime corroborated: 4 (T11 0, 1, 14 + $82DC). 15 T11 streams remain runtime-unobserved.
- Synthetic retained-lane streams: 160 tested, 0 mismatches; zero-page wrap cases: 61 (0 mismatches, max wrap events 26).
- Documented limitation: frozen Phase 6 decoder does not restore persisted `$36/$37` under header-bit-1 cross-call state (not exercised by ROM streams).

## 11. Semantic-model migration results

- Model valid: **True**; Phase 6 records preserved deep-equal: **True**; OBL-0003 status `passed`; CL34 added alongside unchanged CL10; EVD-0027/28/29 authority unclassified.
- Phase 7 schema validates both the Phase 6 model and the Phase 7 model.

## 12. Test results

- Existing baseline: 203 passed (expected 203) — status `passed`.
- Phase 7 tests: 73 passed, 0 failed — status `passed`.
- Total: 276 passed, 0 failed.

## 13. Preservation results

- Baseline files checked: 992; unchanged: 992; modified: 0; missing: 0; status: **passed**.
- Semantic preservation: OBL-0001/OBL-0002/CL10/EVD-0001..0026 deep-equal = **True**.

## 14. Acceptance matrix

| # | Acceptance criterion | Status | Evidence |
|---|---|---|---|
| AC-01 | All room structures inventoried with explicit epistemic classifications | PASS | room_descriptor_inventory.json |
| AC-02 | Generic discovery uses ROM-derived data, not room-0 hardcoded addresses | PASS | chr_operation_discovery.py; tests/test_chr_operation_discovery.py |
| AC-03 | Generic discovery succeeds for all 50 normal rooms | PASS | room_chr_catalog_static.json |
| AC-04 | Room-0 regression reproduces Phase 6 results | PASS | room0_regression.json |
| AC-05 | Phase 6 engine and protected artifacts remain unchanged | PASS | preservation_verification.json |
| AC-06 | Room 0x0E static operations discovered and validated | PASS | chr_ram_write_catalog.room_0E.json; room_chr_catalog_static.json |
| AC-07 | Scenario history and carryover provenance work correctly | PASS | room0e_carryover.json; chr_ram_provenance.room_0E.json |
| AC-08 | Runtime capture is independent from reconstruction | PASS | runtime_capture_manifest.phase7.json; chr_ram_comparison.room_0E.json |
| AC-09 | All known reconstructed bytes match the independent capture at validated targets | PASS | chr_ram_comparison.room_0E.json; room0_regression.json |
| AC-10 | Unknown bytes remain explicit | PASS | chr_ram_known_mask.room_0E_fresh_unknown.bin; room0e_carryover.json |
| AC-11 | Intermediate states validated only where independent evidence exists | PASS | room0_regression.json; chr_ram_timeline.scenario.json |
| AC-12 | FA94 validation distinguishes structural and runtime evidence | PASS | fa94_stream_validation.json |
| AC-13 | OBL-0001, OBL-0002 and CL10 preserved | PASS | semantic_model.v2.phase7.json; preservation_verification.json |
| AC-14 | Phase 7 Evidence records valid and grounded | PASS | semantic_model.v2.phase7.json; phase7_model_validation.json |
| AC-15 | Full test suite passes | PASS | test summary attached via --test-results; see ACCEPTANCE_REPORT.md §12 |
| AC-16 | Deterministic output checks pass | PASS | deterministic regeneration comparison (see implementation summary) |
| AC-17 | Full preservation verification passes | PASS | preservation_verification.json |

Status legend: **PASS** = performed and verified; **PARTIAL** = performed for part of scope or with explicitly recorded unknowns; **FAIL** = performed and failed; **NOT RUN** = not performed. Unperformed runtime experiments are never marked PASS.

## 15. Known limitations and unresolved questions

- Natural gameplay reachability of room 0x0E is **UNKNOWN / not established**; only state-injected validation exists.
- Room 0x10 / special rooms 0x32, 0x33, 0x7A-0x7F are not runtime-covered.
- 15 T11 streams are structural + 6502-reference validated only.
- Header fields 10-11/18-19, descriptor table tails, scripted-transition record tails 0-7 remain UNKNOWN.
- Persisted `$36/$37` cross-call state is unsupported by the frozen decoder (not exercised by ROM streams).
- Emulator agreement is not hardware proof; PAL behavior and real-hardware timing are unverified.
- Other screen-specific CHR writers (DE4C raw copy, $D98B/$DA92 queue paths targeting CHR) are not modeled per-scenario.

