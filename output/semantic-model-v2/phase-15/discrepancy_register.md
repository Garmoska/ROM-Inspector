# Phase 15 Discrepancy Register

Every discrepancy observed between the Phase 15 prototype and the FCEUX / reference PPU evidence is recorded here with its classification and status. Nothing was silently adjusted to hide a difference.

| ID | Classification | Status | Summary |
|---|---|---|---|
| D15-01 | RENDERER_IMPLEMENTATION_BUG | FIXED_IN_PHASE_15 | Historical renderer drew NES sprite OAM Y without the PPU +1 scanline offset |
| D15-02 | RENDERER_IMPLEMENTATION_BUG | FIXED_IN_PHASE_15 | Historical renderer sprite source/record priority order differed from reference OAM slots |
| D15-03 | MISSING_RECONSTRUCTION_DATA | DOCUMENTED_NOT_FIXED | HUD mid-frame raster palette writes are not reconstructed (HUD colours differ) |
| D15-04 | MISSING_RECONSTRUCTION_DATA / DISPLAY_FRAMING_DIFFERENCE | DOCUMENTED_NOT_FIXED | IR HUD is 32x4 and IR canvas is 24 playfield + 4 HUD rows; reference visible frame has 5 HUD rows |
| D15-05 | MISSING_RECONSTRUCTION_DATA | DOCUMENTED_NOT_FIXED | HUD OAM/nametable sprite overlay effects are not reconstructed (U06) |
| D15-06 | TIMING_DIFFERENCE / EMULATOR_CAPTURE_DIFFERENCE | DOCUMENTED_CLASSIFIED | FCEUX frame counter phase is +4 relative to IR reference tick 0; audio/RNG/ambient timing differs |
| D15-07 | MISSING_RECONSTRUCTION_DATA / PRESENTATION | DOCUMENTED_NOT_FIXED | Door-open dynamic nametable/VRAM tile update stream is not reconstructed |
| D15-08 | MISSING_RECONSTRUCTION_DATA / OUT_OF_SCOPE_PRESENTATION | DOCUMENTED_NOT_FIXED | Auxiliary $F4E1 objects at world x=408/440 are not modeled (declared out of scope in IR) |
| D15-09 | EMULATOR_CAPTURE_DIFFERENCE | DOCUMENTED_CLASSIFIED | FCEUX screenshot RGB palette differs slightly from presentation palette file |
| D15-10 | EMULATOR_CAPTURE_DIFFERENCE / TIMING_DIFFERENCE | DOCUMENTED_CLASSIFIED | FCEUX nametable snapshot quirks: HUD row 24 markers and one-frame score/lives VRAM lag |
| D15-11 | TOOLING_FINDING / EMULATOR_API_DIFFERENCE | HANDLED_IN_PHASE_15_TOOLING | FCEUX joypad.set requires uppercase A/B button names; historical template used lowercase a/b |
| D15-12 | OUT_OF_SCOPE / ACCEPTED_LIMITATION | DOCUMENTED_OUT_OF_SCOPE | APU waveform synthesis and audio equivalence not implemented |
| D15-13 | OUT_OF_SCOPE / ACCEPTED_LIMITATION | UNCHANGED | Other Game IR v0.13.0 limitations remain unchanged (death/respawn/title, Room 0x2F lift, unmodeled handlers) |

## D15-01 — Historical renderer drew NES sprite OAM Y without the PPU +1 scanline offset

- **Classification:** RENDERER_IMPLEMENTATION_BUG
- **Status:** FIXED_IN_PHASE_15
- **Detail:** The existing systems/render.py draws sprite records at raw OAM Y. NES PPU displays OAM Y on the following scanline (Y+1). Room0Renderer overrides composition with y+1 (no 8-bit wrap so Y>=$EF stays hidden).
- **Impact:** Playfield rendering in Phase 15 matches reference PPU dumps and FCEUX screenshots exactly.
- **Evidence:** `tests/game_ir/test_phase15_renderer.py::test_initial_playfield_matches_reference_ppu_dump_pixel_exact`; `tests/game_ir/test_phase15_renderer.py::test_sprite_position_uses_oam_y_plus_one`; `evidence/comparison/summary.json (playfield 0/47104 pixel mismatches at 17/20 checkpoints)`

## D15-02 — Historical renderer sprite source/record priority order differed from reference OAM slots

- **Classification:** RENDERER_IMPLEMENTATION_BUG
- **Status:** FIXED_IN_PHASE_15
- **Detail:** Reference Room 0 OAM order is player slots 18-27, hidden star 28, T02 objects 29-32, key 33-36 (lower OAM index = higher priority). Room0Renderer draws sources lowest priority first and reverses records within a source.
- **Impact:** Sprite layering matches reference OAM order for reconstructed sources.
- **Evidence:** `tests/game_ir/test_phase15_renderer.py::test_sprite_layering_priority_matches_reference_oam_order`; `evidence/comparison/*.json tilemap_snapshots[].oam (IR records not in FCEUX = 0 at all snapshots)`

## D15-03 — HUD mid-frame raster palette writes are not reconstructed (HUD colours differ)

- **Classification:** MISSING_RECONSTRUCTION_DATA
- **Status:** DOCUMENTED_NOT_FIXED
- **Detail:** Original writes HUD palette values mid-frame ($811D-$8171: e.g. 3F02=16,3F03=26,3F00=0D,3F01=06,3F05=29,3F06=19,3F07=26 before restoring the room palette at vblank; known IR U07). IR stores the static room background palette; Phase 15 renders HUD with that palette, so HUD colour indices differ from FCEUX screenshots (about 6003/8192 HUD pixels at tick 0).
- **Impact:** HUD colours (pink border/lettering vs static-palette colours) differ; HUD tile/attribute data validates separately (rows 25-27 static 0 mismatches).
- **Evidence:** `evidence/comparison/s0_initial.json visual_comparison[0].hud`; `evidence/fceux_reference/s0_initial/capture.lua / PPU write analysis in report`; `IR unresolved U07 (immutable)`

## D15-04 — IR HUD is 32x4 and IR canvas is 24 playfield + 4 HUD rows; reference visible frame has 5 HUD rows

- **Classification:** MISSING_RECONSTRUCTION_DATA / DISPLAY_FRAMING_DIFFERENCE
- **Status:** DOCUMENTED_NOT_FIXED
- **Detail:** Game IR display is 256x224 = 24 playfield rows (0-23) + 4 HUD rows (24-27). FCEUX default 256x224 screenshot crops PPU scanlines 8-231 = 23 playfield rows (PPU 1-23) + 5 HUD rows (PPU 24-28); HUD row 28 tile/attribute data is absent from extracted IR assets.
- **Impact:** Prototype canvas shows playfield row 0 and omits HUD row 28 relative to the FCEUX crop; aligned rows 8..215 compare equivalently.
- **Evidence:** `evidence/comparison/s0_initial.json alignment notes`; `evidence/visual_comparison/s0_initial_prototype_vs_fceux.png`; `tests/game_ir/test_phase15_renderer.py::test_hud_tile_rows_match_reference_nametable`

## D15-05 — HUD OAM/nametable sprite overlay effects are not reconstructed (U06)

- **Classification:** MISSING_RECONSTRUCTION_DATA
- **Status:** DOCUMENTED_NOT_FIXED
- **Detail:** FCEUX OAM contains slot-0 split marker and HUD sprites (indices 2-17, tiles 0xD7-0xE6, attr 0x20, behind BG) that IR does not model. FCEUX extra OAM records at snapshots = 17 (16 HUD sprites + slot0) and are classified; all IR semantic OAM records are present (ir_records_not_in_fceux=0).
- **Impact:** Some HUD sprite overlay details are absent; gameplay score/life digits render via semantic HUD overlays and match state.
- **Evidence:** `evidence/comparison/*.json tilemap_snapshots[].oam`; `IR unresolved U06 (immutable)`

## D15-06 — FCEUX frame counter phase is +4 relative to IR reference tick 0; audio/RNG/ambient timing differs

- **Classification:** TIMING_DIFFERENCE / EMULATOR_CAPTURE_DIFFERENCE
- **Status:** DOCUMENTED_CLASSIFIED
- **Detail:** FCEUX frame 899 has $48=5 while MesenCE/IR reference frame 899 and IR tick 0 have frame=1; FCEUX $48 == (IR frame + 4) mod 256 for every compared tick. Classified mismatch fields: frame (all ticks), audio.ch0 six APU note-state fields, rng.a/b/c periodic ambient/decor ticks, and ambient.{star_timer,timer,x_lo,y} in the long interaction scenario. Every gameplay, inventory, interaction, scroll, collision and object variable matched on every tick (0 mandatory mismatches across 757 mapped variables x all scenarios).
- **Impact:** No gameplay effect. Visible effect: at jump tick 35, player anim_tile=0 uses the idle-composite metasprite whose frame_a depends on (frame>>3)&1; IR frame 36 vs FCEUX $48=40 selects the other composite half (184/47104 pixels differ, classified).
- **Evidence:** `evidence/comparison/s4_key_interaction.json state_comparison`; `evidence/comparison/s3_jump.json state_comparison`; `tests/game_ir/test_phase15_scheduler.py`

## D15-07 — Door-open dynamic nametable/VRAM tile update stream is not reconstructed

- **Classification:** MISSING_RECONSTRUCTION_DATA / PRESENTATION
- **Status:** DOCUMENTED_NOT_FIXED
- **Detail:** After key use (item.used tick 576), FCEUX displays the open doorway (black arch). IR emits two partial ppu.tile_update_enqueued events from the door table entry (tile 44 at x=13,y=4; tile 52 at x=13,y=5), but the original's full 12-tile + attribute VRAM update stream is not reconstructed in Game IR; Room0Renderer draws the static closed-door tiles. FCEUX nametable snapshot shows the door tile change at tick 577 while its displayed screenshot already shows it at tick 576.
- **Impact:** 606 pixels (tick 576) and 674 pixels (tick 600) of playfield difference at the doorway; interaction state/score/flag still match.
- **Evidence:** `evidence/comparison/s4_key_interaction.json visual_comparison tick 576/600`; `evidence/fceux_reference/s4_key_interaction/states.ndjson`; `evidence/visual_comparison/s4_key_interaction_tick0576_prototype_vs_fceux.png`

## D15-08 — Auxiliary $F4E1 objects at world x=408/440 are not modeled (declared out of scope in IR)

- **Classification:** MISSING_RECONSTRUCTION_DATA / OUT_OF_SCOPE_PRESENTATION
- **Status:** DOCUMENTED_NOT_FIXED
- **Detail:** At tick 576 FCEUX OAM contains four extra records [80,132,1,184], [88,133,1,184], [80,132,1,216], [88,133,1,216] (tiles 132/133, attr 1, x=184/216) — the two $F4E1 meter objects at (408,88)/(440,88) that scene room_0 explicitly lists as presentation/unreachable and not modeled. FCEUX extra OAM records rise from 17 to 21 at tick 576.
- **Impact:** 148 pixels (tick 576) / 138 pixels (tick 600) at the two wall-lamp positions.
- **Evidence:** `evidence/comparison/s4_key_interaction.json tilemap_snapshots tick 576 oam.fceux_extra_records`; `Game IR scene room_0 out_of_scope entry`

## D15-09 — FCEUX screenshot RGB palette differs slightly from presentation palette file

- **Classification:** EMULATOR_CAPTURE_DIFFERENCE
- **Status:** DOCUMENTED_CLASSIFIED
- **Detail:** FCEUX 2.8.1 screenshots use a slightly scaled RGB palette (e.g. (166,0,0) vs (164,0,0) in tools/fceux/palettes/FCEUX.pal). Validation maps every distinct screenshot RGB to the nearest presentation NES colour index and records the mapping/max distance; pixel comparisons are NES colour-index comparisons, never raw RGB equality.
- **Impact:** No reconstruction impact; raw RGB equality is not claimed.
- **Evidence:** `evidence/comparison/*.json visual_comparison[].screenshot_color_mapping`

## D15-10 — FCEUX nametable snapshot quirks: HUD row 24 markers and one-frame score/lives VRAM lag

- **Classification:** EMULATOR_CAPTURE_DIFFERENCE / TIMING_DIFFERENCE
- **Status:** DOCUMENTED_CLASSIFIED
- **Detail:** FCEUX physical nametable row 24 contains transient 0xD2/0xDF markers that move between nametables as the scroll streamer rotates columns while the visible HUD top border is unchanged (FCEUX screenshots tick0 vs tick60 differ by 1 HUD pixel). Dynamic score/life cells on row 27 can lag one frame in FCEUX PPU nametable reads (tick576 row3 col8 IR=214 vs snapshot=212) while FCEUX RAM score digits and displayed HUD match every tick.
- **Impact:** Validation compares static HUD rows 25-27 and attributes (0 mismatches) and score digits every tick (601/601 match), not the raw row-24 marker cells.
- **Evidence:** `evidence/comparison/*.json tilemap_snapshots[].hud (row24_note, dynamic_cell_mismatches)`; `evidence/fceux_reference/s4_key_interaction states/ram_frames`

## D15-11 — FCEUX joypad.set requires uppercase A/B button names; historical template used lowercase a/b

- **Classification:** TOOLING_FINDING / EMULATOR_API_DIFFERENCE
- **Status:** HANDLED_IN_PHASE_15_TOOLING
- **Detail:** FCEUX 2.8.1 Lua joypad.set silently ignores lowercase 'a'/'b' while lowercase start/left/right work. Initial probe scripts with lowercase a/b showed no A/B input. Phase 15 capture_phase15.lua.tmpl maps Game IR action 'a'->A and 'b'->B explicitly. Historical capture scripts were not modified.
- **Impact:** Correct FCEUX jump/action comparisons; historical files untouched.
- **Evidence:** `tools/game_ir/capture_phase15.lua.tmpl`; `evidence/fceux_reference/*/manifest.json frame_mapping.note`

## D15-12 — APU waveform synthesis and audio equivalence not implemented

- **Classification:** OUT_OF_SCOPE / ACCEPTED_LIMITATION
- **Status:** DOCUMENTED_OUT_OF_SCOPE
- **Detail:** Phase 15 does not synthesize APU waveforms. The existing optional WaveApproxAudioSink approximate SFX 9 cue is reused only as presentation audio; --no-audio disables it. FCEUX audio channel 0 note state differs at boot (classified audio phase difference, U05).
- **Impact:** No audio equivalence claimed.
- **Evidence:** `IR unresolved U05/U18`; `evidence/comparison/*.json AUDIO_PHASE_DIFFERENCE`

## D15-13 — Other Game IR v0.13.0 limitations remain unchanged (death/respawn/title, Room 0x2F lift, unmodeled handlers)

- **Classification:** OUT_OF_SCOPE / ACCEPTED_LIMITATION
- **Status:** UNCHANGED
- **Detail:** Phase 15 does not attempt to solve the remaining reconstruction limitations documented in the immutable IR unresolved registry (Phase 14.1 corrected registry). None blocked the Room 0 vertical slice.
- **Impact:** Documented scope boundary; no changes to historical IR/assets.
- **Evidence:** `Phase 14.1 audit report`; `IR unresolved registry`
