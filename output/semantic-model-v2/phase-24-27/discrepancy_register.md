# Phase 24–27 Discrepancy Register

All discrepancies observed during Phase 24–27 reconstruction and validation are recorded here. No discrepancy is hidden; classified residuals are explicitly bounded and evidence-backed.

| ID | Area | Classification | Status | Summary |
|---|---|---|---|---|
| D24-01 | hidden-secret scan cooldown / OAM / pixels | `PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL` | CLASSIFIED_DOCUMENTED | Hidden-secret scan cooldown $0590 and animation tick $0773 differ from the original because the conditional $CFC6 $0590=$98 write (Phase 14 U56 static-only) is not modeled. |
| D24-02 | capture alignment | `EMULATOR_CAPTURE_PIPELINE_ALIGNMENT` | DOCUMENTED_CALIBRATED | MesenCE endFrame snapshots align at tick t for RAM/OAM/CHR/palette, tick t-1 for ntppu, and tick t-2 for takeScreenshot() framebuffer. |
| D24-03 | frame counter phase / presentation | `TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE` | CLASSIFIED_DOCUMENTED | MesenCE $0048 equals IR frame (offset 0); Phase 20-23 v0.15 presentation.frame_counter.offset=4 is calibrated to FCEUX $0048 = IR frame + 4. |
| D24-04 | FCEUX natural route attempt | `EMULATOR_BOOT_PHASE_DIVERGENCE` | CLASSIFIED_DOCUMENTED | FCEUX natural replay of the combined D3+extension route diverged after Room 0x11 due to FCEUX boot/RNG phase (+4 frame phase vs MesenCE), so it did not reach 0x2E/0x2F. |
| D24-05 | loading transients | `PRE_EXISTING_V013_LIMITATION/LOADING_TRANSIENT` | CLASSIFIED_DOCUMENTED | Blocking-load transient scratch fields and two loading-boundary pixel residuals are classified/documented; normal frames match. |
| D24-06 | raster dot phase | `NON_MANDATORY_TIMING_DIFFERENCE` | CLASSIFIED_DOCUMENTED | Transition sprite-0 scanline (row 184), HUD start scanline 196 (row 188 x0..7) and HUD end forced-blank boundary rows 222-223 edge pixels vary with CPU/PPU dot phase. |
| D24-07 | audio | `AUDIO_PHASE_DIFFERENCE` | CLASSIFIED_DOCUMENTED | APU channel/audio driver/SFX request phase fields differ on MesenCE natural route; waveform synthesis remains out of scope (U05). |
| D24-08 | historical test suite | `PRE_EXISTING_DOCUMENTED` | PRE_EXISTING_DOCUMENTED | Safe full suite preserves the Phase 20-23 baseline failure set exactly; two historical artifact-rewriting tests deselected as before. |
| D24-09 | world graph coverage/confidence | `UNRESOLVED_SPECIAL_STUB_BODIES` | UNRESOLVED_DOCUMENTED | Bank 9/10/11/13/14 special-stub mini-game bodies and result distributions, 0x7A saved-room trigger, 0x10 purpose and some non-IR terrain traversability remain static-only/unresolved. |
| D24-10 | Room 0x2F reachability semantics | `CONDITIONAL_REACHABILITY_OBSERVED` | DOCUMENTED | Room 0x2F is naturally observed (new N1 capture) but retains classification conditionally_reachable because the route requires the Room 0x2D wrench control-machine progression flags ($0738-$073B) enabling the 0x2D/0x2E/0x2F lifts. |

## D24-01 — hidden-secret scan cooldown / OAM / pixels

- **Classification:** `PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** Hidden-secret scan cooldown $0590 and animation tick $0773 differ from the original because the conditional $CFC6 $0590=$98 write (Phase 14 U56 static-only) is not modeled.
- **Detail:** The original skips the bank-13 $B31F hidden-secret scan while $0590 is nonzero; the model increments $0773/scan every frame. In natural MesenCE capture this changes star tile ping-pong phase, star visibility on some frames (e.g. Room 0x2D tick 5866; Room 0x2F at tick 7380/7420), oam.cursor scratch by +/-4, and popup OAM occupancy (Room 0x2D tick 5866 one popup sprite missing in model when extra star consumes cursor). Secret availability flags, score, pickup overlap, SFX, player state and room progression are identical on every tick (0 mandatory state mismatches; only audio/secret-cooldown/oam.cursor classified).
- **Evidence:** `evidence/validation_report.json`, `evidence/mesence_reference/n1_route_to_2f/states.ndjson`, `reconstructed/world_graph.json`
- **Impact:** 212 of 618 pixel mismatches across 12 checkpoints and all 12 OAM residual checkpoints belong to this Phase 14 residual; 0 unclassified pixels/OAM records; gameplay unaffected.

## D24-02 — capture alignment

- **Classification:** `EMULATOR_CAPTURE_PIPELINE_ALIGNMENT`
- **Status:** DOCUMENTED_CALIBRATED
- **Summary:** MesenCE endFrame snapshots align at tick t for RAM/OAM/CHR/palette, tick t-1 for ntppu, and tick t-2 for takeScreenshot() framebuffer.
- **Detail:** Established empirically: OAM/CHR/palette/RAM match model tick t; ntppu matches tick t-1 (scroll-streamer one-frame PPU write latency, same as Phase 20-23); screenshots match model render tick t-2 across scroll/animation phase (e.g. tick3429 left285 matches render tick3427 left281; tick7241 exact). Validation tool encodes per-channel alignment and crops MesenCE 256x240 PNG rows 8..231 (PPU scanlines 8..231).
- **Evidence:** `evidence/validation_report.json`, `evidence/validation_report.json#alignment_conventions`
- **Impact:** Capture timing convention only; no model state/gameplay change; documented per checkpoint.

## D24-03 — frame counter phase / presentation

- **Classification:** `TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** MesenCE $0048 equals IR frame (offset 0); Phase 20-23 v0.15 presentation.frame_counter.offset=4 is calibrated to FCEUX $0048 = IR frame + 4.
- **Detail:** The v0.16 IR preserves the Phase 20-23 FCEUX-calibrated offset 4 on disk for historical rendering compatibility. For supplementary MesenCE natural reference comparison the validator applies an in-memory MesenCE-aligned presentation view with offset 0; engine gameplay state and on-disk IR are untouched. This is the Phase 16-19 D16-02 / Phase 20-23 D20-02 limitation preserved, not a new defect.
- **Evidence:** `evidence/validation_report.json`, `game_ir.json#/presentation/frame_counter`
- **Impact:** FCEUX long-scenario RNG/ambient/frame phase differences remain classified; MesenCE aligned validation uses offset 0 and matches all OAM/CHR/palette/NT/pixels modulo residuals.

## D24-04 — FCEUX natural route attempt

- **Classification:** `EMULATOR_BOOT_PHASE_DIVERGENCE`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** FCEUX natural replay of the combined D3+extension route diverged after Room 0x11 due to FCEUX boot/RNG phase (+4 frame phase vs MesenCE), so it did not reach 0x2E/0x2F.
- **Detail:** FCEUX capture (natural input only, same scenario windows) reached Room 0x11 at tick 3227 but later entered Room 0x15 backwards at tick 4276 due phase-shifted player/mode state, reached Room 0x2D only at tick 7041, and never entered 0x2E/0x2F within 7420 ticks. The FCEUX artifacts are retained under evidence/fceux_reference/n1_route_to_2f/. MesenCE natural capture n1_route_to_2f (same controller script) reaches Room 0x11, 0x2D, 0x2E at the preserved D3 ticks and newly reaches 0x2F at tick 7227/7241; its frames 899-7299 states are identical to the preserved Phase 13 D3 capture (7299/7299).
- **Evidence:** `evidence/fceux_reference/n1_route_to_2f/manifest.json`, `evidence/mesence_reference/n1_route_to_2f/capture_manifest.json`, `evidence/validation_report.json#preserved_reference_continuity`
- **Impact:** FCEUX cannot serve as aligned dynamic reference for the extended route; MesenCE natural capture is the primary aligned reference for Rooms 0x11/0x2D/0x2E/0x2F, with FCEUX historical alignment preserved for earlier rooms.

## D24-05 — loading transients

- **Classification:** `PRE_EXISTING_V013_LIMITATION/LOADING_TRANSIENT`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** Blocking-load transient scratch fields and two loading-boundary pixel residuals are classified/documented; normal frames match.
- **Detail:** Overlay classified: scroll.map_col 32 ticks (loading incremental column stream), room.script_start_index 5 ticks (loading T02 scan), oam.cursor 1 load tick, and a single-tick Room 0x2F load scroll/screen_x transient at tick 7231 (resolved tick 7232; loading blocks gameplay). Full-RAM checkpoints are all normal frames. Snapshot OAM/NT/palette/CHR loading ticks skipped (2/2/1/1). Pixel residuals: tick 3227 row 186 (256 px loading boundary line), tick 3242 2x2 HUD inventory icon (39 px, room_loaded frame HUD VRAM write latency; tick 3261 exact).
- **Evidence:** `evidence/validation_report.json#state_validation`, `evidence/validation_report.json#oam_validation`, `evidence/validation_report.json#pixel_validation`
- **Impact:** Blocking-load boundary ticks only; all normal gameplay ticks/checkpoints match.

## D24-06 — raster dot phase

- **Classification:** `NON_MANDATORY_TIMING_DIFFERENCE`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** Transition sprite-0 scanline (row 184), HUD start scanline 196 (row 188 x0..7) and HUD end forced-blank boundary rows 222-223 edge pixels vary with CPU/PPU dot phase.
- **Detail:** Inherited Phase 16-19/20-23 sprite-0 dot phase plus HUD start/end mid-scanline raster transitions in new rooms. Model renders nominal raster; original shows 0..7 edge pixels of HUD/playfield colors on boundary scanlines. 43 pixels total across checkpoints (row184/188/222-223), 0 unclassified.
- **Evidence:** `evidence/validation_report.json#pixel_validation`
- **Impact:** 111 of 618 pixel mismatches (sprite-0 85 px / 22 checkpoints, HUD start 12 px / 4, HUD end 14 px / 4) on boundary scanlines only; playfield/HUD interior exact.

## D24-07 — audio

- **Classification:** `AUDIO_PHASE_DIFFERENCE`
- **Status:** CLASSIFIED_DOCUMENTED
- **Summary:** APU channel/audio driver/SFX request phase fields differ on MesenCE natural route; waveform synthesis remains out of scope (U05).
- **Detail:** All audio.* overlay/full-RAM mismatches classified AUDIO_PHASE_DIFFERENCE; semantic audio events preserved; no gameplay/score/inventory effect.
- **Evidence:** `evidence/validation_report.json#state_validation`
- **Impact:** Audio state only; out of scope per mission.

## D24-08 — historical test suite

- **Classification:** `PRE_EXISTING_DOCUMENTED`
- **Status:** PRE_EXISTING_DOCUMENTED
- **Summary:** Safe full suite preserves the Phase 20-23 baseline failure set exactly; two historical artifact-rewriting tests deselected as before.
- **Detail:** See evidence/tests/test_results.json; 25 new Phase 24-27 tests all pass; historical prefix suites (Phase 15/16-19/20-23) 91/91 pass; safe full failure IDs equal baseline.
- **Evidence:** `evidence/tests/test_results.json`, `evidence/tests/pytest_full_safe.log`
- **Impact:** 0 new unexplained regressions.

## D24-09 — world graph coverage/confidence

- **Classification:** `UNRESOLVED_SPECIAL_STUB_BODIES`
- **Status:** UNRESOLVED_DOCUMENTED
- **Summary:** Bank 9/10/11/13/14 special-stub mini-game bodies and result distributions, 0x7A saved-room trigger, 0x10 purpose and some non-IR terrain traversability remain static-only/unresolved.
- **Detail:** All 127 ROM transition edges and stub branch targets are machine-readable; rooms 0x2C/0x30 reachable only via stub outcomes are classified reachable_through_special_entry (medium confidence); 0x10 has no incoming transfer; 0x12 top threshold 4900 exceeds width 3072 (0x33 unsatisfiable). No natural reachability is claimed for stub-only rooms.
- **Evidence:** `reconstructed/world_graph.json`, `reconstructed/world_graph/reachability_analysis.json`, `evidence/world_graph_validation.json`
- **Impact:** Documented in world graph unresolved registry; does not affect target rooms 0x11/0x2D/0x2E/0x2F.

## D24-10 — Room 0x2F reachability semantics

- **Classification:** `CONDITIONAL_REACHABILITY_OBSERVED`
- **Status:** DOCUMENTED
- **Summary:** Room 0x2F is naturally observed (new N1 capture) but retains classification conditionally_reachable because the route requires the Room 0x2D wrench control-machine progression flags ($0738-$073B) enabling the 0x2D/0x2E/0x2F lifts.
- **Detail:** World graph distinguishes ROM topology, natural no-item closure (36), conditional closure (11), special-entry closure, and runtime natural observation (9 rooms). 0x2F was entered with controller input only at tick 7227 (load complete 7241) after wrench pickup tick 3945 and control-machine use tick 5264; this is conditional natural gameplay, not an unconditional no-item route and not debugger injection.
- **Evidence:** `reconstructed/world_graph.json`, `reconstructed/world_graph/reachability_analysis.json`, `evidence/validation_report.json#state_validation`
- **Impact:** No classification change: observed=true, conditionally_reachable=true.

