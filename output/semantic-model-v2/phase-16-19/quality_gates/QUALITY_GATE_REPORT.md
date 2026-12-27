# Phase 16-19 Quality Gate Report

**Tally:** 20 PASS, 1 PARTIAL, 0 FAIL, 0 BLOCKED

| ID | Gate | Status | Explanation |
|---|---|---|---|
| QG-16-01 | Baseline preservation | **PASS** | ROM, v0.12/v0.13 IRs and every historical Phase 15 package file are byte-identical; only current source implementation files were evolved additively (documented). |
| QG-16-02 | HUD reconstruction | **PASS** | HUD rows 25-28 tilemap, attribute rows 6-7, HUD palette, score/lives overlays, slot-0 marker and four 2x2 inventory OAM groups reconstructed; HUD pixel-exact at served checkpoints (0/2048 HUD-region mismatches at 22/22 Room 0 exact checkpoints; score/lives/key icon states validated). Meter-specific $F2CD layout not reachable in natural Room 0 scenarios and documented. |
| QG-16-03 | Raster reconstruction | **PASS** | Sprite-0 split, forced blanks (193-196, 229-239), HUD window (197-228, coarse-Y-25 NT rows 25-28), HUD sprite window (205-220), HUD palette writes and full-palette restore are modeled from bank8 code and FCEUX PPU write trace; scanline 192 nominal dot-phase extent classified non-mandatory (D16-01). |
| QG-16-04 | HUD OAM overlay exactness | **PASS** | All 24 snapshot ticks across 6 scenarios match FCEUX $0200 shadow OAM exactly (slots 0 and 2-17 plus all semantic playfield records; 0 extras/missing), including key icon transitions at ticks 332/400/403/576 and clearing at 600. |
| QG-17-01 | Door update reconstruction | **PASS** | Two deferred 4x4 patches (44/52) drained one per tick, applied to world tiles cols 52-55 rows 16-23 and attribute bytes 0x88/0xA8; nametable snapshots exact at all 9 s4 snapshot ticks including 575-578 door timing. |
| QG-17-02 | Door visual fidelity | **PASS** | Closed door pixels exact at ticks 0/331/332; open door frames ticks 576 (patch44), 577 (patch52), 578, 600 are 0/57,344 pixel mismatches vs FCEUX screenshots; transition row pixel variance elsewhere is classified D16-01. |
| QG-17-03 | Auxiliary object investigation | **PASS** | Confirmed $F4E1 entries in Room 0 room_script_stream (world x 408/440, y 88); engine already executed F81A/$F328 overlap semantic (Room 0 meter stays 0); added sprite.room0.meter_bonus presentation; torch OAM records and pixels now match FCEUX (148/138 px previously missing resolved). |
| QG-18-01 | Game IR evolution | **PASS** | Additive v0.14.0 built with version-aware schema, presentation section, provenance/evidence index, extensions.phase16_19 resolution records, semantic validation and 799 preserved variables; v0.13 unchanged. |
| QG-18-02 | Runtime integration | **PASS** | Prototype defaults to v0.14.0; PresentationModel consumes engine vars/events read-only; renderer never mutates engine; v0.13/v0.14 authoritative engine state hashes identical every tick in all 6 scenarios. |
| QG-18-03 | Backward compatibility | **PASS** | v0.13.0 loads/validates unchanged independently; Phase 15 tests 37/37 pass; --game-ir v0.13 launches; legacy v0.13 render output byte-identical to Phase 15 prototype PNG. |
| QG-18-04 | Architectural integrity | **PASS** | All gameplay semantics remain in Engine.step; new engine op only drains presentation patch queue; rendering is a pure function of vars/events; state hash identical to v0.13 per tick. |
| QG-19-01 | Differential validation | **PASS** | 6 scenarios (s0 initial, s1 right, s2 left, s3 jump, s4 key/door/HUD, s5 room transition), 757 mapped variables per tick, 0 mandatory mismatches; classified differences: frame/audio/RNG/ambient phase, sprite-0 dot-phase pixel extent (D16-01), pre-existing Room0e load transient (D17-02). Trajectory/interaction summaries match including pick-up 332, slot3 403, key use 576, score 0->2->12, transition tick 672. |
| QG-19-02 | Pixel-level validation | **PASS** | 29 checkpoints across 6 scenarios: 22 exact (0 mismatches), 4 classified with only transition-row sprite-0 dot-phase pixels (14 total pixels), 3 post-transition Room 0x0E frames skipped as out of scope (D19-01); 0 unclassified pixels. Full playfield, transition, forced-blank and HUD region metrics recorded. |
| QG-19-03 | Determinism | **PASS** | Identical input sequences produce identical engine hashes, per-tick presentation hashes and frame RGB hashes; 60/120/240/600 Hz scheduler chunking identical; restart restores tick-0 state/presentation/render; door patch queue order deterministic. |
| QG-19-04 | Automated tests | **PASS** | New Phase 16-19 tests: 30 passed / 0 failed; Phase 15 regression recheck: 37 passed / 0 failed; historical tests/baselines unmodified. |
| QG-19-05 | Regression safety | **PASS** | Safe full run: 21 failed, 519 passed, 2 deselected in 121.12s (0:02:01); 21 failures = 20 pre-existing historical failures (missing local-only cache files, obsolete baselines/schema hardcodes, .git presence, local-cache pipeline tests) + 1 expected shared-interface manifest check (D19-07: Phase 14 manifest hashes approved shared loader/engine evolved additively for v0.14; all historical deliverable data intact); new unexplained failures: 0. Two historical file-rewriting tests deselected per safety policy. |
| QG-19-06 | Real-window testing | **PARTIAL** | Actual desktop window launched with real SDL video driver and v0.14.0 caption; genuine OS keyboard events (user32.keybd_event) verified movement, jump, action B, debug overlay toggle, restart and clean Esc exit with screenshots and app summary (restart_count=1, exit 0). The exact 600-tick key pick-up/door sequence and HUD key/door states were not replayed through the real OS keyboard path in automation; they are validated deterministically through the real prototype input/scheduler/renderer and pixel/FCEUX evidence. Manual procedure provided (D19-03). |
| QG-19-07 | Documentation | **PASS** | Final holistic report (22 required sections), package README, runtime/controls docs, reconstruction artifacts, reproduction commands, QG/discrepancy registers and manifests complete. |
| QG-19-08 | Holistic audit | **PASS** | Independent audit script/checklist re-verified hashes, preservation, schema/loader behavior, engine equivalence, boundary separation, evidence completeness and honest unresolved/limitations; findings recorded in evidence/holistic_audit.json and report. |
| QG-19-09 | v0.13/v0.14 engine equivalence | **PASS** | Authoritative (non-ephemeral) variables and state hash identical between v0.13.0 and v0.14.0 at every tick for all 6 scenarios (0 mismatches); only expected ephemeral PPU patch queue counters differ at ticks 576-577. |
| QG-19-10 | Artifact integrity | **PASS** | All package files and new/modified implementation files hashed with SHA-256 and verified at generation (0 bad entries). |

## Evidence per gate

### QG-16-01 — Baseline preservation (PASS)

- Criteria: v0.13.0 and historical Phase 1-15 artifacts remain unchanged
- Explanation: ROM, v0.12/v0.13 IRs and every historical Phase 15 package file are byte-identical; only current source implementation files were evolved additively (documented).
- Evidence: `evidence/preservation_check.json`; `v0.13.0 sha256 5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`; `evidence/legacy_renderer_equivalence.json`

### QG-16-02 — HUD reconstruction (PASS)

- Criteria: Missing HUD data and presentation behavior reconstructed or fully accounted for
- Explanation: HUD rows 25-28 tilemap, attribute rows 6-7, HUD palette, score/lives overlays, slot-0 marker and four 2x2 inventory OAM groups reconstructed; HUD pixel-exact at served checkpoints (0/2048 HUD-region mismatches at 22/22 Room 0 exact checkpoints; score/lives/key icon states validated). Meter-specific $F2CD layout not reachable in natural Room 0 scenarios and documented.
- Evidence: `reconstructed/hud/hud_raster_tilemap.json`; `reconstructed/hud/hud_raster_palette.json`; `reconstructed/hud/hud_oam_overlay.json`; `evidence/comparison/s0_initial.json`; `evidence/comparison/s4_key_interaction.json`

### QG-16-03 — Raster reconstruction (PASS)

- Criteria: Raster palette and timing behavior represented and validated
- Explanation: Sprite-0 split, forced blanks (193-196, 229-239), HUD window (197-228, coarse-Y-25 NT rows 25-28), HUD sprite window (205-220), HUD palette writes and full-palette restore are modeled from bank8 code and FCEUX PPU write trace; scanline 192 nominal dot-phase extent classified non-mandatory (D16-01).
- Evidence: `evidence/ppu_write_trace/raster_analysis.json`; `reconstructed/raster/raster_presentation.json`; `evidence/comparison/s3_jump.json`; `evidence/comparison/s4_key_interaction.json`

### QG-16-04 — HUD OAM overlay exactness (PASS)

- Criteria: HUD OAM slot marker and inventory overlay generation match reference
- Explanation: All 24 snapshot ticks across 6 scenarios match FCEUX $0200 shadow OAM exactly (slots 0 and 2-17 plus all semantic playfield records; 0 extras/missing), including key icon transitions at ticks 332/400/403/576 and clearing at 600.
- Evidence: `evidence/comparison/s4_key_interaction.json oam_snapshots`; `24/24 OAM snapshots exact`

### QG-17-01 — Door update reconstruction (PASS)

- Criteria: Dynamic PPU / VRAM update sequence understood and modeled
- Explanation: Two deferred 4x4 patches (44/52) drained one per tick, applied to world tiles cols 52-55 rows 16-23 and attribute bytes 0x88/0xA8; nametable snapshots exact at all 9 s4 snapshot ticks including 575-578 door timing.
- Evidence: `reconstructed/door/door_open_updates.json`; `evidence/comparison/s4_key_interaction.json nametable_snapshots`; `24/24 nametable snapshots exact`

### QG-17-02 — Door visual fidelity (PASS)

- Criteria: Closed and opened door states match reference evidence
- Explanation: Closed door pixels exact at ticks 0/331/332; open door frames ticks 576 (patch44), 577 (patch52), 578, 600 are 0/57,344 pixel mismatches vs FCEUX screenshots; transition row pixel variance elsewhere is classified D16-01.
- Evidence: `evidence/comparison/s4_key_interaction.json pixel_comparison`; `evidence/pixel_validation/s4_key_interaction/`

### QG-17-03 — Auxiliary object investigation (PASS)

- Criteria: $F4E1 objects investigated and supported conclusions documented
- Explanation: Confirmed $F4E1 entries in Room 0 room_script_stream (world x 408/440, y 88); engine already executed F81A/$F328 overlap semantic (Room 0 meter stays 0); added sprite.room0.meter_bonus presentation; torch OAM records and pixels now match FCEUX (148/138 px previously missing resolved).
- Evidence: `reconstructed/auxiliary/meter_bonus_objects.json`; `bank0:$87E4-$882C`; `evidence/comparison/s4_key_interaction.json oam/n pixel`

### QG-18-01 — Game IR evolution (PASS)

- Criteria: New version created where necessary and validated
- Explanation: Additive v0.14.0 built with version-aware schema, presentation section, provenance/evidence index, extensions.phase16_19 resolution records, semantic validation and 799 preserved variables; v0.13 unchanged.
- Evidence: `game_ir.json`; `schema/game-ir-0.14.schema.json`; `tests/game_ir/test_phase16_19_ir_schema.py`

### QG-18-02 — Runtime integration (PASS)

- Criteria: New presentation data integrated without duplicating gameplay semantics
- Explanation: Prototype defaults to v0.14.0; PresentationModel consumes engine vars/events read-only; renderer never mutates engine; v0.13/v0.14 authoritative engine state hashes identical every tick in all 6 scenarios.
- Evidence: `src/game_ir/presentation/presentation_model.py`; `src/game_ir/presentation/renderer.py`; `evidence/v013_v014_engine_equivalence.json`

### QG-18-03 — Backward compatibility (PASS)

- Criteria: v0.13.0 remains independently loadable and functional
- Explanation: v0.13.0 loads/validates unchanged independently; Phase 15 tests 37/37 pass; --game-ir v0.13 launches; legacy v0.13 render output byte-identical to Phase 15 prototype PNG.
- Evidence: `v0.13.0 sha256 5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`; `tests/game_ir/test_phase16_19_ir_schema.py`; `tests/game_ir/test_phase15_*.py`; `evidence/legacy_renderer_equivalence.json`

### QG-18-04 — Architectural integrity (PASS)

- Criteria: Existing engine remains authoritative
- Explanation: All gameplay semantics remain in Engine.step; new engine op only drains presentation patch queue; rendering is a pure function of vars/events; state hash identical to v0.13 per tick.
- Evidence: `tests/game_ir/test_phase16_19_hud_raster_door.py::test_render_is_read_only_and_byte_deterministic`; `evidence/v013_v014_engine_equivalence.json`

### QG-19-01 — Differential validation (PASS)

- Criteria: Relevant reference scenarios validated against FCEUX
- Explanation: 6 scenarios (s0 initial, s1 right, s2 left, s3 jump, s4 key/door/HUD, s5 room transition), 757 mapped variables per tick, 0 mandatory mismatches; classified differences: frame/audio/RNG/ambient phase, sprite-0 dot-phase pixel extent (D16-01), pre-existing Room0e load transient (D17-02). Trajectory/interaction summaries match including pick-up 332, slot3 403, key use 576, score 0->2->12, transition tick 672.
- Evidence: `evidence/comparison/summary.json`; `evidence/comparison/*.json`

### QG-19-02 — Pixel-level validation (PASS)

- Criteria: Visual comparisons completed and quantified
- Explanation: 29 checkpoints across 6 scenarios: 22 exact (0 mismatches), 4 classified with only transition-row sprite-0 dot-phase pixels (14 total pixels), 3 post-transition Room 0x0E frames skipped as out of scope (D19-01); 0 unclassified pixels. Full playfield, transition, forced-blank and HUD region metrics recorded.
- Evidence: `evidence/pixel_validation/`; `evidence/comparison/summary.json`

### QG-19-03 — Determinism (PASS)

- Criteria: Simulation and presentation determinism demonstrated
- Explanation: Identical input sequences produce identical engine hashes, per-tick presentation hashes and frame RGB hashes; 60/120/240/600 Hz scheduler chunking identical; restart restores tick-0 state/presentation/render; door patch queue order deterministic.
- Evidence: `evidence/determinism_report.json`; `tests/game_ir/test_phase16_19_runtime_integration.py::test_determinism_identical_runs_chunking_and_restart`

### QG-19-04 — Automated tests (PASS)

- Criteria: New and relevant existing tests pass
- Explanation: New Phase 16-19 tests: 30 passed / 0 failed; Phase 15 regression recheck: 37 passed / 0 failed; historical tests/baselines unmodified.
- Evidence: `evidence/pytest_phase16_19.xml`; `evidence/pytest_phase15_recheck.xml`; `evidence/test_results.json`

### QG-19-05 — Regression safety (PASS)

- Criteria: No unexplained new regressions
- Explanation: Safe full run: 21 failed, 519 passed, 2 deselected in 121.12s (0:02:01); 21 failures = 20 pre-existing historical failures (missing local-only cache files, obsolete baselines/schema hardcodes, .git presence, local-cache pipeline tests) + 1 expected shared-interface manifest check (D19-07: Phase 14 manifest hashes approved shared loader/engine evolved additively for v0.14; all historical deliverable data intact); new unexplained failures: 0. Two historical file-rewriting tests deselected per safety policy.
- Evidence: `evidence/pytest_full_safe.log`; `evidence/test_results.json`

### QG-19-06 — Real-window testing (PARTIAL)

- Criteria: Actual desktop application tested; limitations honestly documented
- Explanation: Actual desktop window launched with real SDL video driver and v0.14.0 caption; genuine OS keyboard events (user32.keybd_event) verified movement, jump, action B, debug overlay toggle, restart and clean Esc exit with screenshots and app summary (restart_count=1, exit 0). The exact 600-tick key pick-up/door sequence and HUD key/door states were not replayed through the real OS keyboard path in automation; they are validated deterministically through the real prototype input/scheduler/renderer and pixel/FCEUX evidence. Manual procedure provided (D19-03).
- Evidence: `evidence/real_window/real_window_result.json`; `evidence/real_window/*.png`; `docs/CONTROLS_AND_LAUNCH.md manual procedure`

### QG-19-07 — Documentation (PASS)

- Criteria: Reproduction instructions and evidence are complete
- Explanation: Final holistic report (22 required sections), package README, runtime/controls docs, reconstruction artifacts, reproduction commands, QG/discrepancy registers and manifests complete.
- Evidence: `PHASE_16_19_HOLISTIC_REPORT.md`; `README.md`; `docs/RUNTIME_INTEGRATION.md`; `docs/CONTROLS_AND_LAUNCH.md`; `reconstructed/`

### QG-19-08 — Holistic audit (PASS)

- Criteria: Independent final review completed
- Explanation: Independent audit script/checklist re-verified hashes, preservation, schema/loader behavior, engine equivalence, boundary separation, evidence completeness and honest unresolved/limitations; findings recorded in evidence/holistic_audit.json and report.
- Evidence: `evidence/holistic_audit.json`; `PHASE_16_19_HOLISTIC_REPORT.md section 15-22`

### QG-19-09 — v0.13/v0.14 engine equivalence (PASS)

- Criteria: New presentation changes do not alter gameplay state
- Explanation: Authoritative (non-ephemeral) variables and state hash identical between v0.13.0 and v0.14.0 at every tick for all 6 scenarios (0 mismatches); only expected ephemeral PPU patch queue counters differ at ticks 576-577.
- Evidence: `evidence/v013_v014_engine_equivalence.json`

### QG-19-10 — Artifact integrity (PASS)

- Criteria: New package manifest hashes every deliverable
- Explanation: All package files and new/modified implementation files hashed with SHA-256 and verified at generation (0 bad entries).
- Evidence: `artifact_manifest.json`
