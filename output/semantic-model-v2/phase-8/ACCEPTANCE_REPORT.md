# Phase 8 — Acceptance Report

**Overall status: PASSED**

The first independent vertical slice was selected, reconstructed, represented in Game IR v0.8.0, executed by an independent runtime without ROM/emulator, and differentially verified against a natural-input MesenCE reference capture with all mandatory checks matching.

## 1. Deliverables delivered

- **A. Research/selection:** `IMPLEMENTATION_PREFLIGHT.md`, `vertical_slice_candidates.json`, `VERTICAL_SLICE_SELECTION.md`, `vertical_slice_dependency_graph.json`, `vertical_slice_observations.json`, `vertical_slice_runtime_trace_manifest.json`, `VERTICAL_SLICE_RECONSTRUCTION_REPORT.md`.
- **B. Game IR:** `docs/game-ir/GAME_IR_DESIGN.md`, `game-ir.schema.json`, `SEMANTICS.md`, `RESOURCE_FORMATS.md`, examples, `vertical_slice/game_ir.json`, `vertical_slice/schema_validation.json`.
- **C. Resources:** `assets/` + `resource_manifest.json`; standalone copy under `vertical_slice/`; hashes and provenance verified.
- **D. Runtime:** `src/game_ir/` (loader, model, runtime engine, systems, adapters), `runtime/run_vertical_slice.py`, `RUNTIME_ARCHITECTURE.md`, `RUNTIME_USER_GUIDE.md`.
- **E. Verification:** `verification/reference/` natural-input capture, `original_reference_manifest.json`, `input_sequence.json`, `checkpoints.json`, `comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`, `runtime_states.ndjson`; automated tests in `tests/game_ir/`.
- **F. Integrity:** `preservation_baseline.sha256.json`, `preservation_verification.json`, `PRESERVATION_SCOPE.md`, `new_files.sha256.json`, `evidence/evidence_index.json`.
- **G. Reports:** `PHASE8_RESEARCH_REPORT.md`, `IMPLEMENTATION_SUMMARY.md`, `ACCEPTANCE_REPORT.md`, `REPRODUCIBILITY.md`.

## 2. Evidence summary

| Check | Result |
|---|---|
| Natural-input reference capture | MesenCE 2.2.1, 1,150 frames, no state injection; two independent runs identical on all common state fields |
| Runtime vs reference state | 45 mapped fields × 251 ticks = 11,295 checks, **0 mismatches** |
| Runtime vs reference events | SFX 9 at ticks 95,103,111,119,127,135,143,151; score +2 at 92–95 (→8); flag word `FF→FE` at tick 53; all match |
| Semantic OAM | Player, scripted object (present/absent incl. trigger-frame visibility), key decor match exact OAM blocks at 13 checkpoints |
| CHR-RAM | Asset SHA-256 `8e4136ec…d226` equals emulator snapshots at frames 899 and 1149 |
| Background/HUD graphics | 768 background tiles + 48 attributes match; 128 HUD tiles + 8 attributes match; BG palette and used sprite palettes 0–1 match |
| Tests | Existing 276 passed; new 24 passed; **total 300 passed, 0 failed** |
| Preservation | 1,146/1,146 baseline files unchanged; 182/182 Phase 5–7 artifacts unchanged; frozen Phase 6 engine unchanged; ROM unchanged |
| Extraction/build determinism | Isolated re-extraction and isolated IR rebuild reproduce shipped files byte-for-byte |

## 3. Acceptance criteria matrix

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| AC-01 | Preflight completed successfully | **PASS** | `IMPLEMENTATION_PREFLIGHT.md`; ROM/baseline/tests/model/emulator/inputs/isolation all verified |
| AC-02 | Vertical slice selected using documented comparative reasoning | **PASS** | `vertical_slice_candidates.json` (5 candidates), `VERTICAL_SLICE_SELECTION.md` |
| AC-03 | Original scenario reconstructed using static and runtime evidence | **PASS** | `VERTICAL_SLICE_RECONSTRUCTION_REPORT.md`, dependency graph, observation ledger, natural capture |
| AC-04 | Mandatory behaviors have explicit evidence and confidence classifications | **PASS** | Observation ledger OBS-01..OBS-15; IR evidence fields; reconstruction report §2/§4 |
| AC-05 | Versioned, language-independent Game IR specification exists | **PASS** | `docs/game-ir/*`, version `0.8.0`, JSON Schema Draft 2020-12, no host code |
| AC-06 | Actual vertical slice represented in Game IR | **PASS** | `vertical_slice/game_ir.json` (1 scene, 59 variables, 12 procedures, 2 room-script entries, rendering, audio, resources, 11 explicit unresolved items) |
| AC-07 | Game IR passes schema validation | **PASS** | `vertical_slice/schema_validation.json`: 0 schema errors, 0 semantic reference errors; tests |
| AC-08 | All referenced extracted assets exist and hashes verified | **PASS** | `resource_manifest.json` + ResourceManager hash/size checks; extraction/runtime tests |
| AC-09 | All required resources have source provenance | **PASS** | Every manifest record has ROM hash, bank/CPU/file offsets/encoding/method/evidence/completeness/confidence |
| AC-10 | Independent runtime loads and executes Game IR | **PASS** | `src/game_ir/`, `runtime/run_vertical_slice.py`; headless replay final hash; tests |
| AC-11 | Runtime requires neither ROM nor emulator | **PASS** | `tests/game_ir/test_preservation.py::test_runtime_has_no_rom_or_emulator_dependency`; headless CLI from temp cwd |
| AC-12 | Selected scenario executes deterministically in headless mode | **PASS** | Repeated replay equal state hashes/events; `test_deterministic_execution_and_headless_cli` |
| AC-13 | Scenario demonstrates meaningful gameplay behavior and verifiable state change | **PASS** | Walk/jump/collision, object flag `FF→FE`, anim state `0x1C`, score 0→8, SFX 9×8, landing y=144, left boundary clamp |
| AC-14 | Original emulator reference capture exists and is reproducible | **PASS** | `verification/reference/` + `capture.lua` + manifest; independent second run identical on common fields |
| AC-15 | Differential verification performed | **PASS** | `comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`, `verify_slice.py` |
| AC-16 | Mandatory checkpoints match, or discrepancies explicitly classified and justified | **PASS** | All mandatory state/event/OAM/graphics semantic checks match; presentation differences classified DIFF-01..05 |
| AC-17 | Full existing test suite passes | **PASS** | Existing 276 passed, 0 failed |
| AC-18 | New tests pass | **PASS** | 24 new tests passed, 0 failed; total 300 |
| AC-19 | All protected Phase 5–7 artifacts remain unchanged | **PASS** | `preservation_verification.json`: 182/182 protected unchanged; 1,146/1,146 baseline unchanged |
| AC-20 | Resource extraction and runtime execution are reproducible | **PASS** | Isolated extraction/build tests; deterministic runtime hash; capture determinism check |
| AC-21 | Project documents known limitations and unresolved behavior | **PASS** | IR `unresolved` U01–U11; reconstruction report §4; acceptance limitations; runtime docs |
| AC-22 | Final implementation usable as foundation for subsequent game reconstruction | **PASS** | General scene/tilemap/collision/entity/state/behavior/animation/audio/render design, validated pipeline and tests; recommended next steps in research report |

No criterion is marked PARTIAL, FAIL or NOT RUN.

## 4. Known limitations (explicit)

- Only Room 0 is runtime-validated; other rooms remain static/Phase-7 cataloged.
- Slice modes/branches never entered (`$AA!=0`, `$AE==2`, `$03C9`/`$03CB`, room exits/transitions/special rooms) are explicitly out of scope and guarded by `unresolved_behavior` events.
- APU waveform/music synthesis is not reconstructed; exact event IDs/ticks are. Optional interactive audio is an approximate cue.
- Original runtime/HUD palette effects on unused sprite palettes 2–3, F2CD HUD sprite/nametable mutations, raster palette writes, hidden HUD sprite groups and an unidentified animated decorative OAM sprite are omitted as presentation differences; semantic HUD/score/tiles/OAM used for verification match.
- Handler 3 room-0 object is encoded but unreachable by jump height.
- OAM clipping edge cases and `$BA` scratch shift are represented semantically; on-screen validation covers all checkpoints.
- Natural gameplay reachability of other rooms/special IDs from Phase 7 remains UNKNOWN and is not claimed.

## 5. Integrity statement

No protected Phase 5–7 file, original ROM, earlier capture, or external experiment directory was modified. The frozen Phase 6 temporal CHR engine is untouched and verified by SHA-256. Runtime capture bytes were used only as independent validation evidence, never as reconstruction input. Unknown bytes/behaviors were not silently zero-initialized or invented; they remain explicit in the IR and reports.
