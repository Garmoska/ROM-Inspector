# Phase 16-19 Discrepancy Register

Total entries: **14**. Every non-exact validation result is classified with evidence; none is silently ignored.

## D16-01 — PPU scanline 192 (canvas row 184) pre-blank background pixel extent varies 0..7 pixels (colour $06, x>=1) with CPU/sprite-0-hit dot phase.

- **Phase / area:** 16 / raster
- **Classification:** NON_MANDATORY_TIMING_DIFFERENCE
- **Status:** CLASSIFIED_DOCUMENTED
- **Detail:** sprite-0 handler $80FF $2001=0 disables rendering mid-scanline. Observed extents: s0=7, s1 tick30=5, s1 tick60=6, s2=7, s3=7, s4 tick400=0, s4 tick403=3, s4 tick576/600=7. Presentation model renders the nominal 7-pixel extent (x=1..7) with x=0 sprite-0 pixel colour $0D.
- **Impact:** At most 7 pixels on one transitional scanline per frame; all other 57,337 pixels per frame compare exact at served checkpoints.
- **Evidence:** `evidence/comparison/s1_move_right.json`; `evidence/comparison/s4_key_interaction.json`; `evidence/ppu_write_trace/raster_analysis.json`; `bank8:$80E7-$8102`

## D16-02 — IR mapped variable frame ($0048) is FCEUX $48 - 4 at every tick; presentation evaluates original $0048-driven sprite animation with frame_counter offset 4.

- **Phase / area:** 16 / timing/emulator
- **Classification:** TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE
- **Status:** RESOLVED_FOR_PRESENTATION_CLASSIFIED_IN_STATE
- **Detail:** Phase 15 D15-06 classified the +4 boot-phase offset. v0.14 presentation.frame_counter={ir_var:frame, offset:4} restores original animation phase for player idle composite and $F4E1 torch animation; gameplay variable remains unchanged and matched/classified in state differentials.
- **Impact:** No gameplay effect; visual phase matches reference screenshots (s3 tick35 and s4 door/torch frames now exact).
- **Evidence:** `evidence/comparison/*.json state_comparison.classified_events`; `evidence/comparison/s3_jump.json pixel tick35 exact`; `reconstructed/raster/raster_presentation.json frame_counter`

## D16-03 — Dynamic energy-meter HUD sprites/VRAM side effects ($F2CD/$F328, OAM slots 2-17 meter layout and $D2F5/$D2FD streams) are not triggered in natural Room 0 scenarios (meter remains 0).

- **Phase / area:** 16 / HUD meter
- **Classification:** NOT_REACHED_OUT_OF_SCOPE
- **Status:** DOCUMENTED_UNRESOLVED
- **Detail:** Room 0 static inventory/score/lives HUD, HUD raster split, palette, HUD OAM inventory groups and slot-0 marker are fully reconstructed and validated. Meter-specific presentation requires a Room 0 scenario where meter.value changes; none occurs in Phase 15/16-19 natural inputs and $F3AC/$F328 meter layout would overwrite the same OAM slots.
- **Impact:** Meter bar rendering remains unvalidated in Room 0; out of scope for natural Room 0 slice because meter is never nonzero.
- **Evidence:** `IR presentation.notes`; `evidence/comparison/*.json state meter.value=0`; `fixed:$F2CD-$F31D`

## D16-04 — FCEUX runtime sprite palette RAM ($3F10-$3F1F) differs from the static extracted palette.room0_sprites for palettes 2/3 because NMI $DA92 re-applies a 7-byte packet at $3F19-$3F1F every frame.

- **Phase / area:** 16 / palette
- **Classification:** EMULATOR_RUNTIME_PALETTE_UPDATE
- **Status:** RESOLVED
- **Detail:** Packet values [0D,10,15,0D,0D,26,36] produce runtime sprite palettes [0D,0D,10,20,0D,0D,15,26,0D,0D,10,15,0D,0D,26,36]; modeled as palette.room0_sprites_nmi. Room 0 game sprites use palettes 0/1 (identical) and HUD icons palette 0.
- **Impact:** None for observed Room 0 sprites; runtime palette modeled for fidelity.
- **Evidence:** `evidence/ppu_write_trace/ppu_register_writes_frames895_910.txt`; `assets/palettes/room0_sprites_nmi.json`; `fixed:$DA92-$DAEB`

## D17-01 — FCEUX PPU nametable snapshots at frame 899+t reflect VRAM written by NMI at the start of that frame (model tick t-1), while FCEUX screenshots at frame 899+t display the visual consequence of tick t.

- **Phase / area:** 17 / door update timing
- **Classification:** CAPTURE_LATENCY_CONVENTION
- **Status:** CLASSIFIED_DOCUMENTED
- **Detail:** Verified: snap_1475 closed vs shot_1475 upper door open; snap_1476 patch44 rows16-19 + attr 88 and score tile; snap_1477 patch52 rows20-23 + attr A8. Validation compares snapshots against model state max(0,t-1) and screenshots against render tick t; both match 0 mismatches.
- **Impact:** Documented alignment convention; no defect.
- **Evidence:** `evidence/comparison/s4_key_interaction.json`; `evidence/fceux_reference/s4_key_interaction/snap_1475/1476/1477`; `evidence/fceux_reference/s4_key_interaction/shot_1475/1476`

## D17-02 — After the Room 0 -> Room 0x0E transition (tick 672), FCEUX vs IR differ for scroll.map_col and oam.cursor on load ticks 673-684.

- **Phase / area:** 17 / transition state
- **Classification:** PRE_EXISTING_V013_LIMITATION/ROOM0E_LOAD_TRANSIENT
- **Status:** DOCUMENTED_PRE_EXISTING
- **Detail:** Identical values are produced by the immutable v0.13.0 engine (authoritative state hashes byte-identical v0.13 vs v0.14 for every tick of s5 up to 700). Room 0x0E loading internals are outside Room 0 presentation scope and were not compared by Phase 15. Transition tick, room 14, spawn position, score 2->12 first-visit reward and all other mapped fields match.
- **Impact:** 13 transient Room 0x0E loading ticks; no effect on Room 0 reconstruction or transition event/state.
- **Evidence:** `evidence/comparison/s5_room_transition.json`; `evidence/v013_v014_engine_equivalence.json`

## D17-03 — Room 0 $F4E1 auxiliary meter-bonus objects at world x=408/440 y=88 were present in ROM room_script_stream and engine overlap semantics but lacked a sprite source in v0.13 rendering.

- **Phase / area:** 17 / auxiliary objects
- **Classification:** RESOLVED
- **Status:** RESOLVED
- **Detail:** v0.14 adds sprite.room0.meter_bonus (meter_bonus_group) and palette.room0_sprites_nmi; OAM slots 31-34 match FCEUX exactly at tick576 and torch pixels match screenshots at ticks 576/577/578/600 (0 mismatches).
- **Impact:** 148/138 px previously missing now match exactly.
- **Evidence:** `evidence/comparison/s4_key_interaction.json`; `reconstructed/auxiliary/meter_bonus_objects.json`

## D19-01 — Post-transition Room 0x0E frames (s5 ticks 672/673/686) are not pixel-validated and use the unchanged v0.13 legacy renderer.

- **Phase / area:** 19 / scope
- **Classification:** OUT_OF_SCOPE
- **Status:** DOCUMENTED
- **Detail:** Phase 16-19 scope is Room 0; semantic transition state is validated per tick and transition tick 672 matches FCEUX. Room 0x0E HUD/raster reconstruction remains future work.
- **Impact:** 3 post-transition screenshot checkpoints skipped; Room 0 frames all validated.
- **Evidence:** `evidence/comparison/s5_room_transition.json pixel_comparison skipped classification`

## D19-02 — FCEUX screenshot RGB palette differs slightly from the presentation RGB table; comparisons map screenshot colours to nearest NES colour indices.

- **Phase / area:** 19 / capture
- **Classification:** EMULATOR_CAPTURE_DIFFERENCE
- **Status:** CLASSIFIED_DOCUMENTED
- **Detail:** Same approach as Phase 15 D15-09; per-screenshot mapping recorded in pixel reports (max squared RGB distance <=27).
- **Impact:** None on colour-index comparison; documented.
- **Evidence:** `evidence/comparison/*.json pixel_comparison color_mapping`

## D19-03 — Real desktop-window test injects genuine OS keyboard events via user32.keybd_event (not a human session) and covers movement, jump, action, overlay toggle, restart and clean exit, but does not replay the exact 600-tick key pick-up/door sequence through the real OS keyboard path.

- **Phase / area:** 19 / real window
- **Classification:** AUTOMATION_LIMITATION
- **Status:** DOCUMENTED_PARTIAL
- **Detail:** The 600-tick door/HUD sequence is validated deterministically through the real prototype app/InputAdapter/scheduler under SDL dummy and by pixel-exact FCEUX comparison. A concise manual procedure is provided for owner verification of key pickup, HUD key icon and door opening in a real window.
- **Impact:** QG-19-06 PARTIAL; all other Room 0 evidence unaffected.
- **Evidence:** `evidence/real_window/real_window_result.json`; `evidence/real_window/*.png`; `docs/CONTROLS_AND_LAUNCH.md`

## D19-04 — APU waveform synthesis remains out of scope (U05); semantic audio events and approximate cue preserved.

- **Phase / area:** 19 / audio
- **Classification:** OUT_OF_SCOPE
- **Status:** DOCUMENTED_OUT_OF_SCOPE
- **Detail:** Differential state comparison classifies audio.ch0 boot-phase fields only; no audio waveforms are claimed.
- **Impact:** Audio not reconstructed; not part of mission.
- **Evidence:** `evidence/comparison/*.json state_comparison.classified_events`; `IR unresolved U05`

## D19-05 — 20 pre-existing historical test failures remain in the Git-layout tree (missing local-only Ghidra cache files, obsolete schema/baseline expectations, .git presence, local-cache pipeline tests).

- **Phase / area:** 19 / historical tests
- **Classification:** PRE_EXISTING_FAILURES
- **Status:** DOCUMENTED_PRE_EXISTING
- **Detail:** Full safe regression run excludes two historical file-rewriting tests. New Phase 16-19 tests (30) and Phase 15 tests (37) all pass; no previously passing behavioral test newly fails.
- **Impact:** Historical repository test hygiene only; not a Phase 16-19 regression.
- **Evidence:** `evidence/pytest_full_safe.log`; `evidence/test_results.json`

## D19-07 — Phase 14 deliverables manifest test reports hash mismatch for approved shared files src/game_ir/loader/__init__.py and src/game_ir/runtime/engine.py after additive v0.14 evolution.

- **Phase / area:** 19 / historical test manifests
- **Classification:** EXPECTED_SHARED_INTERFACE_EVOLUTION
- **Status:** DOCUMENTED_EXPECTED_SHARED_EVOLUTION
- **Detail:** Both files are named in the Phase 14 preservation test's APPROVED shared-change set. They gained version-aware v0.14 schema/validation (loader) and the additive ppu_patch_queue_tick op (engine); all Phase 14 deliverables/data files are intact and the v0.13 rendering/gameplay paths remain equivalent (legacy renderer PNG match, authoritative engine state identical to v0.13 at every tick). Historical test/baseline unmodified. No other historical test newly fails besides the 20 pre-existing failures.
- **Impact:** One expected historical manifest hash check failure; not a functional regression. QG-19-05 explanation records it explicitly.
- **Evidence:** `evidence/pytest_full_safe.log`; `evidence/test_results.json`; `evidence/preservation_check.json`; `evidence/v013_v014_engine_equivalence.json`

## D19-06 — Windows desktop scaling (200% DPI) makes the captured client area 1024x896 for requested --scale 2 (logical 512x448; each NES pixel 4x4 physical pixels).

- **Phase / area:** 19 / real window environment
- **Classification:** ENVIRONMENT_NOTE
- **Status:** DOCUMENTED_ENVIRONMENT
- **Detail:** Client capture still shows the exact v0.14 rendered content; aspect and integer scaling checks pass. Launch at --scale 1 or 3 as desired.
- **Impact:** None on rendering content; noted for evidence interpretation.
- **Evidence:** `evidence/real_window/real_window_result.json client_rect`; `evidence/real_window/01_initial.png`
