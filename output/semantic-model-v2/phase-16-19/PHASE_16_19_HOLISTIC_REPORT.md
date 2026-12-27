# Phase 16–19 — Holistic Report
## Room 0 Visual Fidelity Reconstruction, Dynamic PPU State, Game IR Evolution, and Holistic Validation

**Game:** *The Fantastic Adventures of Dizzy (USA)*, Aladdin Compact Cartridge (1993), NES mapper 71, submapper 0
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`
**Base Game IR:** v0.13.0, `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`, SHA-256 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` (immutable, verified)
**New Game IR:** **v0.14.0**, `output/semantic-model-v2/phase-16-19/game_ir.json`, SHA-256 `1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3`
**Report date:** 2026-12-27
**Repository:** `C:\Leonov\ROM-Inspector-git` (no Git staging/commit/push performed)

> **Evidence labels used in this report:** **[VERIFIED]** = directly measured/reproduced (hash, test, emulator trace, pixel comparison); **[OBSERVED]** = experimental emulator observation; **[INFERRED]** = technical inference from code+data (evidence listed); **[UNRESOLVED]** = open question/limitation.

---

## 1. Executive Summary

Phase 16–19 turned the Phase 15 Room 0 vertical slice into a substantially more faithful reconstruction of the original game. The missing HUD and raster behavior (bank 8 `$80E7–$82A7`, HUD rows 25–28 from ROM `$D24F–$D2CE`, attributes `$D2D3–$D2E2`, HUD palette writes `$8118–$816E`, HUD OAM overlay generation `$C01A/$C100`) was reconstructed from disassembly, ROM data and FCEUX PPU traces; the door-opening dynamic PPU/VRAM update was reconstructed as the original two-entry deferred `$9754` queue drained one patch per tick into 4×4 world tiles + attribute bytes (bank 5 descriptors `$82ED/$8375`); and the Room 0 auxiliary `$F4E1` meter-bonus objects at world x=408/440 were confirmed, modeled for presentation, and validated.

The result was delivered as an additive, schema-validated **Game IR v0.14.0** with a new `presentation` model, a version-aware loader and an additive engine op (`ppu_patch_queue_tick`) that leaves every authoritative gameplay variable byte-identical to v0.13.0 at every tick of all validation scenarios **[VERIFIED]**. The interactive prototype now defaults to v0.14.0 while v0.13.0 remains independently loadable and its legacy renderer output remains byte-identical to the Phase 15 prototype render **[VERIFIED]**.

Validation against new FCEUX 2.8.1 natural-input captures (6 scenarios incl. a room transition) shows **0 mandatory mapped-state mismatches** across 1,113,547 compared cells, **24/24 exact OAM snapshots**, **24/24 exact patched nametable/HUD snapshots**, and **22/29 pixel-exact Room 0 checkpoints** (remaining 4 checkpoints differ only by 14 total pixels on the sprite-0/forced-blank transition scanline, classified non-mandatory; 3 post-transition Room 0x0E frames are out of scope) **[VERIFIED]**. Determinism across repeated runs, scheduler chunking (60/120/240/600 Hz) and restart passes; 30 new tests and 37 Phase 15 tests pass, with no new unexplained failures in the safe historical suite (20 pre-existing historical failures and 1 expected shared-interface manifest check, D19-07); a real desktop window was launched and driven with genuine OS keyboard events for movement, jump, action, overlay, restart and exit (door/HUD sequence via real keyboard marked PARTIAL; see QG-19-06). Quality gates: **20 PASS, 1 PARTIAL, 0 FAIL, 0 BLOCKED**.

---

## 2. Final Mission Verdict

**Verdict: SUBSTANTIALLY SUCCESSFUL — all primary technical objectives achieved; one honest PARTIAL gate (QG-19-06 real-window door/HUD sequence) and documented out-of-scope/unresolved limitations remain.**

- Room 0 HUD/raster, door PPU updates and auxiliary objects are reconstructed from ROM/code evidence and validated against FCEUX **[VERIFIED]**.
- Game IR evolved additively to v0.14.0; v0.13.0 untouched **[VERIFIED]**.
- Existing engine remains authoritative; gameplay state identical to v0.13.0 every tick **[VERIFIED]**.
- Determinism, differential/pixel validation, automated tests and documentation complete **[VERIFIED]**.
- Real desktop window tested with real OS keyboard events; exact 600-tick door/HUD sequence through the real keyboard path was not automated (deterministic input/scheduler/renderer path + FCEUX pixel evidence cover it) → QG-19-06 PARTIAL, manual procedure provided **[UNRESOLVED only for that real-window automation scope]**.

---

## 3. Scope and Baseline

**In scope:** Room 0 visual/presentation reconstruction (HUD, raster split, HUD OAM overlays, room inventory icons, door dynamic VRAM updates, Room 0 `$F4E1` auxiliary objects), Game IR additive evolution, runtime integration in the existing interactive prototype, differential/pixel/determinism validation, regression checks, documentation, holistic audit.

**Out of scope and preserved:** APU waveform synthesis (U05); non-Room-0 scene presentation (Room 0x0E+ remains legacy v0.13 presentation; semantic state preserved); full-game progression/title/death/reset flows; historical artifacts (Phase 1–15 packages, captures, manifests, baselines) untouched; no Git staging/commit/push/branch operations.

**Baseline verified [VERIFIED]:**
| Item | Value |
|---|---|
| ROM SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Game IR v0.13.0 SHA-256 | `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` (unchanged `True`) |
| Game IR v0.12.0 SHA-256 | `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7` (unchanged `True`) |
| Phase 15 historical package files | 183/183 unchanged (`intact=True`) |
| Phase 15 tests at baseline | 37 passed |
| Pre-existing historical failures | 20 (see D19-05); plus 1 expected shared-interface manifest check (D19-07) |

---

## 4. Architecture Before and After

### 4.1 Before (Phase 15) [VERIFIED by source inspection]
```text
PyGame events -> InputAdapter -> FixedStepScheduler (60 Hz) -> Room0Session.step -> Engine.step
Engine.vars/events/tick -> Room0Renderer(Renderer) legacy composition + debug overlay -> pygame Surface
```
Phase 15 used the static 4-row `tilemap.hud` at y=192 with the static room palette, no HUD OAM overlay, no door patched background, no room0 meter-bonus sprite source, and a 256x224 canvas aligned to PPU scanlines 0..223.

### 4.2 After (Phase 16–19) [VERIFIED by source inspection and tests]
```text
PyGame KEYDOWN/KEYUP/WINDOWFOCUSLOST
  -> InputAdapter (unchanged)
  -> FixedStepScheduler (unchanged, 60 Hz)
  -> Room0Session.step -> existing Game IR Engine.step(actions)
       authoritative engine.vars / engine.events / engine.tick / state_hash
       (gameplay semantics unchanged; new op ppu_patch_queue_tick drains one presentation patch/tick)
  -> Room0Presentation (pure read-only presentation model, src/game_ir/presentation/presentation_model.py)
       patched background tilemap/attributes from ppu.patch_applied events
       HUD raster tilemap rows 25..28 + score/lives overlays
       HUD OAM overlay records (slot 0 marker + 4 inventory groups)
       raster plan / palette refs / canvas mapping
       presentation state snapshot + SHA-256 hash
  -> Room0Renderer (version-aware: v0.14 Room 0 raster path; v0.13 legacy path unchanged)
  -> pygame Surface (nearest-neighbour scale) + debug overlay
```
**Responsibility boundaries [VERIFIED by code inspection/tests]:** gameplay state, collision, movement, inventory, door semantics, transitions and events stay in `Engine`; presentation model consumes vars/events read-only; renderer consumes presentation plan/pixels only; input adapter contains no game rules. `tests/game_ir/test_phase16_19_hud_raster_door.py::test_render_is_read_only_and_byte_deterministic` asserts rendering does not mutate vars/events/hash.

**Files modified/added:** see section 18. Historical v0.13 shared schema `src/game_ir/schema/game-ir.schema.json` and `docs/game-ir/game-ir.schema.json` were **not modified**; a new additive `game-ir-0.14.schema.json` is version-selected by the loader.

---

## 5. Workstream 16 — HUD and Raster Reconstruction

### 5.1 Findings and evidence

**[VERIFIED — ROM disassembly]** `bank8:$80E7–$82A7` is the per-frame HUD raster routine called from fixed `$CFDB/$CFE8`:
- `$80E7–$80EA`: `BIT $2002 / BVC` waits for the **sprite-0 hit flag (bit 6 / 6502 V flag)**, not vblank.
- `$80F8–$816E`: turns rendering off (`$2000=0`, `$2001=0`), sleeps, writes HUD palette `$3F02=$16`, `$3F03=$26`, `$3F00=$0D`, `$3F01=$06`, `$3F05=$29`, `$3F06=$19`, `$3F07=$26`.
- `$817B–$819F`: writes `$2006=$07,$20` (v coarse Y=25, NT1), `$2001=$08`, `$2000=$93`, `$2005=0,0`; at ~scanline 197 rendering resumes on nametable rows 25..28 (tilemap row 24 solid `$D2` is skipped).
- `$81AC–$81AF`: calls `$C01A` and `$C100` to generate HUD OAM overlay sprites; `$81B4` sets `$2001=$1E` (~scanline 205), `$81DB` `$2001=$0E` (~scanline 220); `$81E5–$81EB` forces blank; `$8200–$8291` restores full background palette from RAM `$DC–$EA`; `$82A1/$82A4` set `$2001=$10`, `$2000=$90`.

**[OBSERVED — FCEUX 2.8.1 PPU write trace]:** `evidence/ppu_write_trace/ppu_register_writes_frames895_910.txt` (66 non-OAM writes/frame, identical frames 895–910) confirms every write and value; derived scanlines: sprite-0 hit 192, forced blank 193–196, HUD window 197–228, sprites on ~205, sprites off ~220, forced blank 229+; `raster_analysis.json` records the trace summary.

**[VERIFIED — ROM data]:** HUD visible rows 25–28 tiles = fixed `$D24F–$D2CE` (128 bytes); attributes for rows 24–31 = `$D2D3–$D2E2` (16 bytes); row 24 = solid `$D2` ×32 from the existing v0.13 asset (marker `$C6AC`). Rendered against FCEUX frame 899 nametable matches all tiles except the dynamic score/lives cells, which are supplied by the existing semantic overlays (`score` row 3 cols 5–8; `lives` row 3 cols 23–24).

**[VERIFIED — HUD palette]** `palette.hud_raster` = `[0D,06,16,26, 0D,29,19,26, 0D,06,16,26, 0D,06,1D,10]`; `palette.room0_sprites_nmi` = runtime sprite palette after the NMI `$DA92` packet `$3F19–$3F1F` `[0D,10,15,0D,0D,26,36]` re-applied every frame (`palette.room0_sprites` palettes 2/3 differ in static asset; D16-04).

**[VERIFIED — HUD OAM]** `$C01A–$C0AE` builds four 2×2 icon groups in OAM slots 2–17 from `queue.a0..a3` (tile base `$D7 + 4*item`) and `queue.timer0..3` x offsets (`$48/$60/$78/$90` bases, `$CC/$D4` rows, attr `$20` behind BG); `$C100–$C126` clamps slots 2–5 when x<`$54` to `$14` and slots 14–17 when x>=`$A0` to `$14`. Slot 0 is the sprite-0 marker `[BF,00,00,00]`. This was modeled in `presentation.hud.oam_overlay` and validated **exactly against FCEUX `$0200` shadow OAM at all 24 snapshot ticks** (ticks 0/331/332/400/403/576/577/578/600 across scenarios), including the key icon appearing at group 0 (tick 332), group 2 (tick 400), group 3 (tick 403+), and clearing after key use (tick 600) **[VERIFIED]**.

### 5.2 Implementation
- New assets: `assets/tilemaps/hud_raster_tiles.bin` (32×5), `hud_raster_attributes.bin` (16 bytes), `palettes/hud_raster.json`, `palettes/room0_sprites_nmi.json` (ROM-derived; hashes in IR `extensions.phase16_19.new_resources`).
- New Game IR resources `tilemap.hud_raster`, `palette.hud_raster`, `palette.room0_sprites_nmi`; top-level `presentation` schema `game-ir-presentation/0.14.0`.
- `Room0Presentation` implements patched background, HUD tilemap+overlays, HUD OAM slots, raster config access and deterministic state hash; `Room0Renderer._render_v14` composes the FCEUX-aligned 256×224 canvas: playfield PPU 8–191 (canvas rows 0–183), scanline 192 transition (nominal background color 6 x=1..7, sprite-0 pixel color 13 at x=0), forced blank 193–196/229–239, HUD window 197–228 (canvas 189–220, tilemap rows 1..4), HUD sprite window 205–220 behind background, HUD palette, sprite palette NMI.
- No HUD/window data was hardcoded in renderer pixel logic; palette/tilemap/scanline/OAM rules are read from `ir_data["presentation"]`.

### 5.3 Acceptance criteria
- Missing HUD components reconstructed or unresolved status supported: **DONE** (all listed HUD/raster items reconstructed; meter-specific `$F2CD/$F328` not reachable in natural Room 0 scenario — D16-03).
- Fifth HUD row and attributes: **DONE** (`tilemap.hud_raster` rows 25–28, attribute rows 6–7; row 28 rendered at PPU 221–228/canvas 213–220; pixel-exact).
- HUD OAM overlay generation understood/modeled: **DONE** (exact slot records at all 24 snapshot ticks).
- Raster palette changes with timing: **DONE** (bank8 program + PPU trace; scanline 192 sub-line dot phase classified).
- No independent gameplay semantics; existing rendering functional: **DONE** (tests + legacy path equivalence).

---

## 6. Workstream 17 — Dynamic Door and PPU Updates

### 6.1 Findings and evidence
**[VERIFIED — disassembly]** Item-use door handler `bank0:$8C80–$8CF1` reads door transition table `$A5D4` entry 1 (`(record byte9+1)*13`) bytes 9..12 = `0D 04 2C 34` and calls `bank0:$9754` twice: `(patch $2C=44, X=13, Y=4)` and `(patch $34=52, X=13, Y=5)`. `$9754–$976B` appends to a 60-entry deferred queue (`$C7`/`$C8` head/tail; fields room `$03F9`, X `$0434`, Y `$046F`, patch `$04AA`). `$976C–$9792` drains **exactly one entry per frame** (`$976C` checks `$14 < $28` queue byte budget). `$96E5–$9753` converts block coords (`x_arg*4`, `y_arg*4`) to live nametable addresses. Fixed `$F3BD–$F47A` reads a 17-byte bank 5 descriptor via fixed `$C300/$C400` pointers + base `$8001` (RAM `$5E/$5F`; bank `$1B`=5) and emits four type-1 vertical-increment tile packets (4 tiles per column) + one attribute packet.

**[VERIFIED — ROM data]** Patch 44 at bank5 `$82ED` (file offset `0x142FD`): descriptor bytes `00 00 00 C4 00 00 00 C5 00 00 00 C3 00 00 00 C5 88` → columns `[[0,0,0,0],[0,0,0,0],[0,0,0,0],[C4,C5,C3,C5]]` (`[[0,0,0,0],[0,0,0,0],[0,0,0,0],[196,197,195,197]]`), attr `0x88`. Patch 52 at bank5 `$8375` (file offset `0x14385`): descriptor bytes `00 00 00 C3 00 00 00 C5 5D 5E 5E 5E 5F 60 60 60 A8` → columns `[[0,0,0,0],[0,0,0,0],[0,0,0,0],[C3,C5,5E,60]]` (exact stored columns `[[0,0,93,95],[0,0,94,96],[0,0,94,96],[195,197,94,96]]`), attr `0xA8`. Column c is read from descriptor offsets `c, 4+c, 8+c, 12+c` (the +1 pointer stride per iteration in `$F3BD`). Values are verified against the ROM bytes in `tests/game_ir/test_phase16_19_hud_raster_door.py::test_door_patch_descriptors_from_rom_and_application_timing` and stored authoritatively in `reconstructed/door/door_open_updates.json`.

**[OBSERVED — FCEUX]** Nametable snapshots: tick 576 closed; tick 577 rows16–19 cols16–18 →00, attr `AA→88`, score tile `D4→D6`; tick 578 rows20–23 updated (row20 cols16–18→00; rows22–23 floor tiles restored), attr `AA→A8`. Screenshots: tick 576 upper door open, tick 577 full opening; v0.14 render matches tick 576/577/578/600 screenshots with 0 pixel mismatches and all 9 s4 nametable snapshots match 0 mismatches (model state tick t-1 alignment — D17-01).

### 6.2 Implementation
- Game IR v0.14 `behaviors.tick` replaces `ppu_tile_queue_tick` with `ppu_patch_queue_tick` (one entry/tick; emits `ppu.patch_applied` with patch/x/y/remaining). Gameplay variables unchanged; only ephemeral queue counters differ at ticks 576–577.
- `presentation.door_updates` stores queue rule, initial pending entries and both patch descriptors with ROM offsets; `Room0Presentation.patched_background` applies events up to current tick to a copy of `tilemap.room0` (4×4 block + attribute byte at world block `(x_arg,y_arg)`); renderer renders patched background. No static door replacement tile assumption: both 4×4 blocks include floor/arch restoration columns exactly as original.

### 6.3 Auxiliary objects (`$F4E1`, world x=408/440)
**[VERIFIED — evidence]** Room 0 `room_script_stream` table `$9FDC` entries 1/2 are `$F4E1` meter_bonus_object `(world_x=408, screen_y=88)` and `(440,88)`. Fixed `$F4E1–$F507` reads 3 parameter bytes and calls bank0 `$87E4–$882C`: visible only when `(world_x-left)` high byte 0; draws two 8×8 sprites at y=screen_y-8/screen_y with tile `$84+((frame>>2)&2)` (+1) and attr `((frame<<2)&0x40)|1`; F81A overlap center `(world_x, screen_y+8)` half 9×26 triggers `$F328` meter +2. Engine `room_scripts_tick` already executed the overlap/meter semantics in v0.13 (Room 0 meter remains 0 in natural scenarios). Missing v0.13 piece was presentation: v0.14 adds `sprite.room0.meter_bonus` (`meter_bonus_group`, palette `palette.room0_sprites_nmi`). FCEUX OAM slots 31–34 at tick 576 `[50,84,01,B8],[58,85,01,B8],[50,84,01,D8],[58,85,01,D8]` match exactly; torch pixels match screenshots at ticks 576/577/578/600 (previously 148/138 px missing now 0 mismatches). Frame phase uses presentation `frame_counter` offset 4 (D16-02), matching original `$0048` animation (torch tiles 0x84/0x86/attrs 01/41 at ticks 572–600 exact) **[VERIFIED]**.

### 6.4 Acceptance criteria
Closed/opened door visual states match reference: **DONE**. Dynamic PPU updates reproducible one-per-tick: **DONE**. Door interaction governed by existing Engine; renderer/input do not duplicate logic: **DONE**. No unsupported behavior introduced: **DONE** (`$F4E1` evidence-backed).

---

## 7. Workstream 18 — Game IR Evolution and Runtime Integration

### 7.1 Game IR v0.14.0 [VERIFIED]
- Additive copy of v0.13.0: same 799 variables, 8 scenes, 71 tables, 32 item handlers, 121 metasprite descriptors, 23 procedures, reset profiles, audio driver config; only `ir_version`, one tick op (`ppu_patch_queue_tick`), new resources/sprite source, updated Room 0 out_of_scope text and additive `presentation`/`extensions.phase16_19`/provenance pointer/unresolved entries.
- `presentation` object schema `game-ir-presentation/0.14.0`: canvas `[8,231]` 256×224; `frame_counter {ir_var: frame, offset: 4}`; raster (playfield, transition scanline, forced blanks, HUD window, HUD sprite window, sprite-0 marker, palette state with HUD writes/NMI sprite palette write/restore writes/PPU write timeline); HUD tilemap/palette/overlay source/OAM overlay config; door update queue + patches; auxiliary object data; evidence/notes.
- Provenance: `provenance.phase16_19_evidence_index` → `evidence/presentation_evidence_index.json`; `extensions.phase16_19` records resolved items (U06, U07, D15-07 door, D15-08 $F4E1), unresolved items, new resource hashes, behavior change note.
- Assets: `assets/` is a byte-identical copy of all 192 v0.13 assets plus 4 new files; verified in tests.
- Schema: new `src/game_ir/schema/game-ir-0.14.schema.json` + package copy; historical v0.13 schema and docs copy unchanged; loader `schema_for_document` chooses v0.14 schema only for 0.14.x documents; version gates require `extensions.phase16_19` + `presentation`; presentation semantic references validated (tilemap/palette refs, var refs, 4×4 patch columns, sprite source, drain op).
- v0.13.0 independently loadable/validated (`tests/game_ir/test_phase16_19_ir_schema.py`, Phase 14 tests, Phase 15 tests) **[VERIFIED]**.

### 7.2 Runtime integration [VERIFIED]
- `runtime/run_room0_prototype.py` unchanged; `game_ir.presentation.app.resolve_game_ir_path(None)` resolves to `output/semantic-model-v2/phase-16-19/game_ir.json`; window caption `Dizzy Room 0 prototype (Game IR v0.14.0)`; legacy `DEFAULT_GAME_IR` constant retained for Phase 15 test compatibility; `--game-ir` loads either version; v0.13 session uses legacy renderer/Presentation disabled.
- `Room0Session` exposes `presentation_state()` / `presentation_state_hash()`; renderer/overlay remain read-only.
- Engine authoritative: v0.13 vs v0.14 state hashes and all non-ephemeral variables identical every tick for all 6 scenarios (`evidence/v013_v014_engine_equivalence.json`) **[VERIFIED]**.
- Legacy renderer equivalence: v0.13 tick0 render equals Phase 15 saved prototype PNG byte-for-byte (`evidence/legacy_renderer_equivalence.json`) **[VERIFIED]**.

---

## 8. Workstream 19 — Differential Validation, Regression Testing, and Holistic Audit

### 8.1 FCEUX differential validation
Reference captures: new FCEUX 2.8.1 natural-boot captures (Start 620–623/820–823; tick0 frame 899) under `evidence/fceux_reference/` for 6 scenarios (phase-15 reference evidence preserved separately). All 757 mapped variables per tick compared; frame_offset `$48 == IR frame + 4` checked; score digits compared every tick.

| Scenario | Ticks | Mapped vars/tick | Mandatory mismatches | Classified cells | Trajectory match | OAM snapshots exact | NT snapshots exact | Pixel exact | Verdict |
|---|---:|---:|---:|---:|---|---:|---:|---|---|
| `s0_initial` | 0 | 757 | 0 | 7 | True | 1 | 1 | 1/1 | PASS |
| `s1_move_right` | 60 | 757 | 0 | 469 | True | 3 | 3 | 1/3 | PASS |
| `s2_move_left` | 60 | 757 | 0 | 469 | True | 3 | 3 | 3/3 | PASS |
| `s3_jump` | 45 | 757 | 0 | 355 | True | 5 | 5 | 7/7 | PASS |
| `s4_key_interaction` | 600 | 757 | 0 | 4361 | True | 9 | 9 | 7/9 | PASS |
| `s5_room_transition` | 700 | 757 | 0 | 4548 | True | 3 | 3 | 3/6 | PASS |

**Totals:** 1,113,547 mapped cells compared, **0 mandatory mismatches**, 10,209 classified difference cells (frame boot phase, audio ch0 phase, RNG/ambient presentation phase, and 13 transient pre-existing Room0e loading cells on s5 ticks 673–684 for `scroll.map_col`/`oam.cursor` — D17-02) **[VERIFIED]**. Interactions match exactly: pickup tick 332 (queue.a0=4,queue.b0=9,timer0=2,SFX12), key reaches slot 3 tick 403, key use tick 576 (`door_transition_handler`, score 0002, visited flag 0), s5 second B at 650–651 triggers transition tick 672 to room 14, score 2→12 first-visit reward, spawn x=720 y=184.

**OAM/tilemap snapshots:** all 24/24 $0200 shadow OAM snapshots match exactly (HUD slots 0/2–17 exact, semantic records 0 missing/extra); all 24/24 PPU nametable snapshots match visible background tiles+attributes and HUD rows 25–28 tiles+attributes (including dynamic score/lives overlay cells) at documented tick t-1 alignment (D17-01). Tilemap visibility/scroll/streaming preserved.

### 8.2 Pixel-level validation
29 checkpoints across 6 scenarios compared 1:1 at 256×224 (FCEUX crop PPU scanlines 8..231): **22 exact (0 mismatches)**, 4 checkpoints with classified mismatches (14 pixels total — only transition scanline row 184 x=1..7 colour 6 vs backdrop 13, sprite-0 dot phase D16-01), 3 post-transition Room 0x0E frames skipped as out of scope (D19-01). **0 unclassified pixels.** Regions reported per checkpoint: playfield rows 0–183 (184×256 = 47,104 px), transition row 184, HUD region rows 184–223 (forced blank upper 185–188, HUD window 189–220, forced blank lower 221–223). Per-checkpoint exacts: s0 tick0; s1 tick0 exact (+2 px tick30/+1 px tick60 classified); s2 ticks0/30/60; s3 ticks0/1/8/15/25/35/40 (tick35 idle composite now exact via frame_counter offset); s4 ticks0/331/332/576/577/578/600 exact (+7 px tick400/+4 px tick403 classified); s5 ticks0/576/577 exact (Room 0). Comparison images: `evidence/pixel_validation/<sid>/` (`reference_tick_*.png`, `prototype_tick_*.png`, `diff_tick_*.png`, `side_by_side_tick_*.png`); FCEUX colour-index mapping recorded per checkpoint (D19-02).

### 8.3 Determinism [VERIFIED]
`evidence/determinism_report.json` checks all true: identical input sequences → identical per-tick engine state hashes, presentation state hashes, final/frame RGB hashes; 60/120/240/600 Hz scheduler chunking identical; restart restores tick0 state hash `51a63e03824a11b2dc36ed67f05f273f44c08060e22df4228251bbc37c68c867`, presentation hash `8d81702f5cbc0ab024a2ca30575f0c8f434b8e721acc1e4a06a8b02488ee8963`, frame hash `3a8f53bbff83d665b14623ad135471994edfcfc01706ef877a48eb74ac1420fa`; door patch queue applied `[] → [44] → [44,52]` deterministic at ticks 575/576/577 with stable hashes.

### 8.4 Automated tests [VERIFIED]
- New Phase 16–19: **30 passed / 0 failed / 0 errors** (`evidence/pytest_phase16_19.xml`, `.log`).
- Phase 15 recheck: **37 passed / 0 failed** (`evidence/pytest_phase15_recheck.xml`, `.log`).
- Safe full regression: **21 failed, 519 passed, 2 deselected in 121.12s (0:02:01)**; failed tests = 21 = 20 pre-existing baseline failures + 1 expected shared-interface manifest check (D19-07); **new unexplained failures = 0**; two historical file-rewriting tests deselected (`.log`, `test_results.json`).
- Test coverage added: IR schema/loader/gates/preservation/resources; HUD tilemap/palette/OAM; raster config/sprite-0/transition/blank windows; door descriptors/queue/patched tiles/HUD icon frames; auxiliary objects; pixel/FCEUX checkpoints; runtime default v0.14, legacy v0.13, app loop, restart, determinism, chunking, rendering isolation, CLI launch.

### 8.5 Real interactive application test [PARTIAL]
`evidence/real_window/real_window_result.json`: launched actual pygame window with real SDL video driver (no dummy) — window found title `Dizzy Room 0 prototype (Game IR v0.14.0)`, client capture `[768, 352, 1792, 1248]` (Windows 200% DPI scaling note D19-06); injected genuine OS keyboard events (`user32.keybd_event` with scan codes): Right movement, Z jump, X action, F3 overlay toggle twice, R restart, Esc clean exit; screenshots `01_initial.png` … `09_after_restart.png`, `exit_window_surface.png`; app summary exit code 0, `restart_count=1`, `overlay_shown=false`, `simulation_ticks` advanced. Checks 14/14 pass (restart screenshot differs from initial by 2976 px idle-composite animation phase; deterministic restart verified separately). **Not completed in real-window automation:** exact natural key pick-up → HUD key icon → door open → second B transition sequence through OS keyboard (timing-sensitive 600-tick script); validated deterministically via real prototype InputAdapter/scheduler/renderer and FCEUX pixel evidence. Concise manual test procedure in `docs/CONTROLS_AND_LAUNCH.md`; QG-19-06 PARTIAL, D19-03.

### 8.6 Independent holistic audit
`evidence/holistic_audit.json`: independent recomputation of hashes/metrics and boundary review; result **PASS** (all checks true). Audit verified: v0.13/ROM/Phase15 package intact; v0.14 hash matches validation evidence; all scenarios pass with 0 mandatory/unclassified; OAM/NT snapshots exact; engine equivalence; legacy renderer equivalence; determinism; tests; manifest integrity; register/report presence; QG statuses honest (QG-19-06 PARTIAL not overclaimed); presentation-only engine op; unresolved items recorded.

---

## 9. Game IR Version and Integrity

| Property | Value |
|---|---|
| Base version | v0.13.0 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` (unchanged) |
| New version | **v0.14.0** |
| New IR SHA-256 | `1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3` |
| New IR bytes | 1073635 |
| Schema | `schema/game-ir-0.14.schema.json` (additive; version-selected); historical v0.13 schema unchanged |
| Variables | 799 (same IDs/types/init/RAM mappings; no gameplay variables added) |
| Scenes / tables | 8 / 71 (same; Room 0 `room_script_stream` unchanged; out_of_scope updated to remaining items) |
| New resources | `tilemap.hud_raster` (32×5 + 16 attr bytes), `palette.hud_raster`, `palette.room0_sprites_nmi`; `sprite.room0.meter_bonus` source |
| New behavior op | `ppu_patch_queue_tick` (one deferred patch/tick; emits `ppu.patch_applied`) |
| Presentation | `presentation` schema `game-ir-presentation/0.14.0`; `frame_counter` offset 4; raster/HUD/door/auxiliary data + evidence |
| Provenance | `provenance.phase16_19_evidence_index` → `evidence/presentation_evidence_index.json`; `extensions.phase16_19` resolved/unresolved/new_resources/behaviors_change |
| Validation | `load_game_ir` schema+semantic validation passes; v0.13 load/semantics validation passes; negative tests reject missing presentation/phase16_19, bad refs, bad patch columns, bad vars |

---

## 10. FCEUX Differential Results

Detailed per-scenario reports: `evidence/comparison/<sid>.json`; summary `evidence/comparison/summary.json`. Captures/manifests: `evidence/fceux_reference/<sid>/` (`capture.lua`, `manifest.json`, `ram_frames.bin`, `states.ndjson`, `shot_*.png`, `snap_*_{oam,pal,nt,chr}.bin`). Methodology: natural boot input only (Start 620–623/820–823), no RAM/state injection; FCEUX frame 899 = IR tick 0; tick t input frame 899+t; FCEUX `$48 == IR frame + 4` verified; diff compares all mapped direct u8 and u16 low/high variables + score BCD tiles + trajectory/interaction milestones; OAM snapshot = `$0200` shadow buffer; nametable snapshots = PPU `$2000-$2FFF` at `$2000` 4KB with physical vertical-mirroring layout.

**Classification of differences:** mandatory = unclassified gameplay/state mismatch (0); non-mandatory timing = sprite-0 dot-phase scanline pixels; known emulator-specific = FCEUX screenshot palette mapping; incomplete reconstruction = pre-existing Room0e load transient (D17-02), meter HUD not reached (D16-03); unresolved = none beyond documented limitations.

---

## 11. Pixel-Level Visual Fidelity Results

**Reference:** FCEUX 256×224 default screenshots (PPU scanlines 8..231). **Prototype:** `Room0Renderer._render_v14` 256×224 same viewport (canvas row y = PPU scanline y+8), NES colour index output mapped through `presentation.nes_rgb_fceux`. **Comparison:** nearest-NES-index conversion per screenshot (recorded mapping), exact index comparison over all 57,344 pixels, region breakdown; diff/side-by-side images saved.

- **Exact pixel matches:** 22/29 checkpoints (0/57,344 mismatches each).
- **Classified mismatch checkpoints:** 4 (14 total pixels), all `NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE` on canvas row 184 x=1..7.
- **Skipped:** 3 post-transition Room 0x0E frames (out of scope).
- **Mismatch percentage:** exact checkpoints 0.000000%; worst classified checkpoint 7/57,344 = 0.012207%.
- **Region notes:** Playfield rows 0–183 exact at all Room 0 checkpoints (0 mismatches); HUD rows 184–223 exact including full 4-row HUD window rows 189–220 (row 28 now rendered at canvas 213–220), forced blank rows 185–188/221–223 and HUD OAM key icon frames; transition row 184 x=0 sprite-0 black pixel exact, x=1..7 nominal vs dot-phase variable (D16-01).
- **Known palette conversion:** FCEUX RGB vs presentation table; nearest index mapping max squared distance recorded (≤27); no claim made on raw RGB equality.

---

## 12. Determinism Results

From `evidence/determinism_report.json` (all true):
1. Identical input sequences produce identical final and per-tick engine state hashes, presentation state hashes and rendered frame RGB hashes.
2. Different update chunking (60/120/240/600 Hz scheduler advances over the same 240-tick action script) yields identical tick count, final state hash, presentation hash and rendered frame hash.
3. Restart restores tick-0 engine vars/state hash, presentation state hash and rendered frame hash.
4. Door deferred patch queue order/timing deterministic; raster/HUD state derived purely from IR data/vars/events.
5. v0.13 vs v0.14 authoritative engine equivalence all scenarios/ticks; legacy renderer byte-identical to Phase 15 PNG.

---

## 13. Automated Test Results

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Phase 16–19 new tests | `python -m pytest tests/game_ir/test_phase16_19_*.py -q` | **30 passed, 0 failed, 0 skipped** | `evidence/pytest_phase16_19.xml`, `.log` |
| Phase 15 tests | `python -m pytest tests/game_ir/test_phase15_*.py -q` | **37 passed, 0 failed** | `evidence/pytest_phase15_recheck.xml`, `.log` |
| Safe full regression | `python -m pytest tests -q -p no:cacheprovider --deselect ...test_validator_tool_passes --deselect ...test_deterministic_rebuild` | **21 failed, 519 passed, 2 deselected in 121.12s (0:02:01)**; failures 21 = 20 pre-existing + 1 expected shared manifest check (D19-07), new unexplained 0 | `evidence/pytest_full_safe.log`, `evidence/test_results.json` |

New tests cover: HUD raster tilemap/attributes/palette; raster plan/sprite-0/forced blanks/HUD window; HUD OAM slots/clamps/tiles; frame_counter offset and jump tick35 exactness; door ROM descriptors/patch queue/timing/patched world tiles/attrs; door open pixel exactness; auxiliary meter-bonus objects OAM/pixels/semantics; schema/gates/reference validation/asset hashes/package deliverables; runtime default v0.14/legacy v0.13; app overlay/restart/quit; CLI launch; determinism/chunking/restart; rendering isolation. Historical tests/baselines were not edited.

---

## 14. Real Desktop-Window Test Results

See section 8.5. Result: **PARTIAL**. Evidence directory `evidence/real_window/` (14/14 programmatic checks pass). Actual desktop window launched and rendered; genuine OS keyboard events via `user32.keybd_event` (with scan codes, foreground focus verified) exercised movement, jump, action, overlay on/off, restart and Esc exit; screenshots confirm updated v0.14 HUD (full HUD palette/vines/score/lives) and responsive rendering; app summary rc=0, restart_count=1, overlay hidden, ticks advanced. Not completed: automated OS-key replay of the exact 600-tick key-pick/door-opening sequence and HUD key icon state in real window; covered by deterministic SDL-dummy app/InputAdapter/scheduler/renderer tests and pixel-exact FCEUX references; manual procedure provided (D19-03, D19-06).

---

## 15. Quality Gate Matrix

Machine register: `quality_gates/quality_gates.json`; per-gate JSON `quality_gates/QG-*.json`; human summary `quality_gates/QUALITY_GATE_REPORT.md`.
**Tally:** **20 PASS, 1 PARTIAL, 0 FAIL, 0 BLOCKED.**

| ID | Gate | Status | Summary |
|---|---|---|---|
| QG-16-01 | Baseline preservation | **PASS** | ROM, v0.12/v0.13 IRs and every historical Phase 15 package file are byte-identical; only current source implementation files were evolved additively (documented). |
| QG-16-02 | HUD reconstruction | **PASS** | HUD rows 25-28 tilemap, attribute rows 6-7, HUD palette, score/lives overlays, slot-0 marker and four 2x2 inventory OAM groups reconstructed; HUD pixel-exact at served checkpoints … |
| QG-16-03 | Raster reconstruction | **PASS** | Sprite-0 split, forced blanks (193-196, 229-239), HUD window (197-228, coarse-Y-25 NT rows 25-28), HUD sprite window (205-220), HUD palette writes and full-palette restore are mode… |
| QG-16-04 | HUD OAM overlay exactness | **PASS** | All 24 snapshot ticks across 6 scenarios match FCEUX $0200 shadow OAM exactly (slots 0 and 2-17 plus all semantic playfield records; 0 extras/missing), including key icon transitio… |
| QG-17-01 | Door update reconstruction | **PASS** | Two deferred 4x4 patches (44/52) drained one per tick, applied to world tiles cols 52-55 rows 16-23 and attribute bytes 0x88/0xA8; nametable snapshots exact at all 9 s4 snapshot ti… |
| QG-17-02 | Door visual fidelity | **PASS** | Closed door pixels exact at ticks 0/331/332; open door frames ticks 576 (patch44), 577 (patch52), 578, 600 are 0/57,344 pixel mismatches vs FCEUX screenshots; transition row pixel … |
| QG-17-03 | Auxiliary object investigation | **PASS** | Confirmed $F4E1 entries in Room 0 room_script_stream (world x 408/440, y 88); engine already executed F81A/$F328 overlap semantic (Room 0 meter stays 0); added sprite.room0.meter_b… |
| QG-18-01 | Game IR evolution | **PASS** | Additive v0.14.0 built with version-aware schema, presentation section, provenance/evidence index, extensions.phase16_19 resolution records, semantic validation and 799 preserved v… |
| QG-18-02 | Runtime integration | **PASS** | Prototype defaults to v0.14.0; PresentationModel consumes engine vars/events read-only; renderer never mutates engine; v0.13/v0.14 authoritative engine state hashes identical every… |
| QG-18-03 | Backward compatibility | **PASS** | v0.13.0 loads/validates unchanged independently; Phase 15 tests 37/37 pass; --game-ir v0.13 launches; legacy v0.13 render output byte-identical to Phase 15 prototype PNG. |
| QG-18-04 | Architectural integrity | **PASS** | All gameplay semantics remain in Engine.step; new engine op only drains presentation patch queue; rendering is a pure function of vars/events; state hash identical to v0.13 per tic… |
| QG-19-01 | Differential validation | **PASS** | 6 scenarios (s0 initial, s1 right, s2 left, s3 jump, s4 key/door/HUD, s5 room transition), 757 mapped variables per tick, 0 mandatory mismatches; classified differences: frame/audi… |
| QG-19-02 | Pixel-level validation | **PASS** | 29 checkpoints across 6 scenarios: 22 exact (0 mismatches), 4 classified with only transition-row sprite-0 dot-phase pixels (14 total pixels), 3 post-transition Room 0x0E frames sk… |
| QG-19-03 | Determinism | **PASS** | Identical input sequences produce identical engine hashes, per-tick presentation hashes and frame RGB hashes; 60/120/240/600 Hz scheduler chunking identical; restart restores tick-… |
| QG-19-04 | Automated tests | **PASS** | New Phase 16-19 tests: 30 passed / 0 failed; Phase 15 regression recheck: 37 passed / 0 failed; historical tests/baselines unmodified. |
| QG-19-05 | Regression safety | **PASS** | Safe full run: 21 failed, 519 passed, 2 deselected in 121.12s (0:02:01); 21 failures = 20 pre-existing historical failures (missing local-only cache files, obsolete baselines/schem… |
| QG-19-06 | Real-window testing | **PARTIAL** | Actual desktop window launched with real SDL video driver and v0.14.0 caption; genuine OS keyboard events (user32.keybd_event) verified movement, jump, action B, debug overlay togg… |
| QG-19-07 | Documentation | **PASS** | Final holistic report (22 required sections), package README, runtime/controls docs, reconstruction artifacts, reproduction commands, QG/discrepancy registers and manifests complet… |
| QG-19-08 | Holistic audit | **PASS** | Independent audit script/checklist re-verified hashes, preservation, schema/loader behavior, engine equivalence, boundary separation, evidence completeness and honest unresolved/li… |
| QG-19-09 | v0.13/v0.14 engine equivalence | **PASS** | Authoritative (non-ephemeral) variables and state hash identical between v0.13.0 and v0.14.0 at every tick for all 6 scenarios (0 mismatches); only expected ephemeral PPU patch que… |
| QG-19-10 | Artifact integrity | **PASS** | All package files and new/modified implementation files hashed with SHA-256 and verified at generation (0 bad entries). |

---

## 16. Discrepancy Register Summary

Full register: `discrepancy_register.json` / `discrepancy_register.md` (14 entries).

| ID | Classification | Status | Summary |
|---|---|---|---|
| D16-01 | NON_MANDATORY_TIMING_DIFFERENCE | CLASSIFIED_DOCUMENTED | PPU scanline 192 (canvas row 184) pre-blank background pixel extent varies 0..7 pixels (colour $06, x>=1) with CPU/sprite-0-hit dot phase. |
| D16-02 | TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE | RESOLVED_FOR_PRESENTATION_CLASSIFIED_IN_STATE | IR mapped variable frame ($0048) is FCEUX $48 - 4 at every tick; presentation evaluates original $0048-driven sprite animation with frame_counter offset 4. |
| D16-03 | NOT_REACHED_OUT_OF_SCOPE | DOCUMENTED_UNRESOLVED | Dynamic energy-meter HUD sprites/VRAM side effects ($F2CD/$F328, OAM slots 2-17 meter layout and $D2F5/$D2FD streams) are not triggered in natural Room 0 scenarios (meter remains 0). |
| D16-04 | EMULATOR_RUNTIME_PALETTE_UPDATE | RESOLVED | FCEUX runtime sprite palette RAM ($3F10-$3F1F) differs from the static extracted palette.room0_sprites for palettes 2/3 because NMI $DA92 re-applies a 7-byte packet at $3F19-$3F1F every frame. |
| D17-01 | CAPTURE_LATENCY_CONVENTION | CLASSIFIED_DOCUMENTED | FCEUX PPU nametable snapshots at frame 899+t reflect VRAM written by NMI at the start of that frame (model tick t-1), while FCEUX screenshots at frame 899+t display the visual consequence of tick t. |
| D17-02 | PRE_EXISTING_V013_LIMITATION/ROOM0E_LOAD_TRANSIENT | DOCUMENTED_PRE_EXISTING | After the Room 0 -> Room 0x0E transition (tick 672), FCEUX vs IR differ for scroll.map_col and oam.cursor on load ticks 673-684. |
| D17-03 | RESOLVED | RESOLVED | Room 0 $F4E1 auxiliary meter-bonus objects at world x=408/440 y=88 were present in ROM room_script_stream and engine overlap semantics but lacked a sprite source in v0.13 rendering. |
| D19-01 | OUT_OF_SCOPE | DOCUMENTED | Post-transition Room 0x0E frames (s5 ticks 672/673/686) are not pixel-validated and use the unchanged v0.13 legacy renderer. |
| D19-02 | EMULATOR_CAPTURE_DIFFERENCE | CLASSIFIED_DOCUMENTED | FCEUX screenshot RGB palette differs slightly from the presentation RGB table; comparisons map screenshot colours to nearest NES colour indices. |
| D19-03 | AUTOMATION_LIMITATION | DOCUMENTED_PARTIAL | Real desktop-window test injects genuine OS keyboard events via user32.keybd_event (not a human session) and covers movement, jump, action, overlay toggle, restart and clean exit, but does not replay the exact 600-tick key pick-up/door sequence through the real OS keyboard path. |
| D19-04 | OUT_OF_SCOPE | DOCUMENTED_OUT_OF_SCOPE | APU waveform synthesis remains out of scope (U05); semantic audio events and approximate cue preserved. |
| D19-05 | PRE_EXISTING_FAILURES | DOCUMENTED_PRE_EXISTING | 20 pre-existing historical test failures remain in the Git-layout tree (missing local-only Ghidra cache files, obsolete schema/baseline expectations, .git presence, local-cache pipeline tests). |
| D19-07 | EXPECTED_SHARED_INTERFACE_EVOLUTION | DOCUMENTED_EXPECTED_SHARED_EVOLUTION | Phase 14 deliverables manifest test reports hash mismatch for approved shared files src/game_ir/loader/__init__.py and src/game_ir/runtime/engine.py after additive v0.14 evolution. |
| D19-06 | ENVIRONMENT_NOTE | DOCUMENTED_ENVIRONMENT | Windows desktop scaling (200% DPI) makes the captured client area 1024x896 for requested --scale 2 (logical 512x448; each NES pixel 4x4 physical pixels). |

---

## 17. Known Limitations

1. **Scanline 192 dot-phase extent (D16-01):** nominal 7 background pixels modeled; original varies 0–7 per frame with sprite-0 hit/CPU phase. Max 7 pixels difference at 4/29 checkpoints.
2. **Dynamic energy-meter HUD `$F2CD/$F328` (D16-03):** not triggered in natural Room 0 scenarios (meter 0); meter OAM/VRAM layout remains unreconstructed/unvalidated.
3. **Pre-existing Room 0x0E loading transient (D17-02):** `scroll.map_col`/`oam.cursor` differ on ticks 673–684 after transition; identical in v0.13.0 engine (outside Room 0 scope).
4. **Room 0x0E post-transition presentation (D19-01):** out of scope; legacy v0.13 renderer used, pixel validation skipped for 3 frames; semantic transition validated.
5. **Real-window door/HUD automation (D19-03):** OS keyboard automated test covers movement/jump/action/overlay/restart/exit; exact door sequence via real keyboard pending manual verification; QG-19-06 PARTIAL.
6. **APU waveforms (D19-04, U05):** out of mission; semantic audio events preserved; optional approximate cue unchanged.
7. **Metrics/heuristics not captured for all potential Room 0 states:** e.g. meter HUD, death/respawn/title, other rooms; only Room 0 natural-interaction states validated.
8. **Historical test failures (D19-05/D19-07):** 20 pre-existing Git-tree/cache failures plus 1 expected Phase 14 manifest hash check for the approved shared loader/engine files evolved additively for v0.14; no functional regression, no historical test/baseline edited.
9. **Windows DPI scaling (D19-06):** physical window capture scaled; noted for interpreting real-window screenshots.
10. **FCEUX screenshot RGB palette mapping (D19-02):** raw RGB differs from presentation table; comparisons use nearest NES colour index.

**Unresolved questions:** none that block Room 0 reconstruction; open items are listed above (meter HUD behavior outside observed states, Room 0x0E presentation/loading transient, full-game scope, audio waveforms).

---

## 18. Files Created and Modified

### 18.1 New implementation and test files (outside package)
| `src/game_ir/presentation/presentation_model.py` | new | Deterministic Room 0 presentation model: deferred door patches, HUD tilemap overlay, HUD OAM overlay generation, raster config access, presentation state snapshot/hash. |
| `src/game_ir/schema/game-ir-0.14.schema.json` | new | Additive v0.14.0 JSON Schema (presentation object, frame_counter, ppu_patch_queue_tick); historical v0.13 schema untouched. |
| `tools/game_ir/build_phase16_19_schema.py` | new | Reproducible generator for the additive v0.14 schema from the authoritative v0.13 schema. |
| `tools/game_ir/build_phase16_19_ir.py` | new | Reproducible builder for Game IR v0.14.0, asset copy, new HUD assets and reconstructed JSON artifacts. |
| `tools/game_ir/phase16_19_fceux_capture.py` | new | FCEUX 2.8.1 natural-input reference capture runner for Phase 16-19 scenarios. |
| `tools/game_ir/phase16_19_validate.py` | new | Differential mapped-state, OAM, nametable and pixel validation harness. |
| `tools/game_ir/phase16_19_determinism.py` | new | Determinism, v0.13/v0.14 engine equivalence and legacy renderer equivalence evidence. |
| `tools/game_ir/phase16_19_real_window_test.py` | new | Real desktop-window launch and OS keyboard-event interaction test. |
| `tools/game_ir/phase16_19_ppu_probe.lua` | new | FCEUX Lua PPU register write probe used for raster timing evidence. |
| `tests/game_ir/test_phase16_19_ir_schema.py` | new | Phase 16-19 IR schema, loader, preservation and resource tests. |
| `tests/game_ir/test_phase16_19_hud_raster_door.py` | new | Phase 16-19 HUD/raster/HUD OAM/door/auxiliary rendering and pixel tests. |
| `tests/game_ir/test_phase16_19_runtime_integration.py` | new | Phase 16-19 runtime integration, determinism, backward compatibility and app tests. |

### 18.2 Modified current implementation files
| `src/game_ir/loader/__init__.py` | modified | Adds 0.14.x version support, version-aware schema selection (new v0.14 schema file; historical schema untouched), v0.14 gates and presentation reference validation. |
| `src/game_ir/runtime/engine.py` | modified | Adds ppu_patch_queue_tick (one deferred patch entry drained per tick, emits ppu.patch_applied); all v0.13 ops unchanged. |
| `src/game_ir/presentation/renderer.py` | modified | Adds version-aware v0.14 Room 0 raster composition (scanline plan, HUD window, HUD OAM, patched background); v0.13 legacy path preserved byte-identical. |
| `src/game_ir/presentation/session.py` | modified | Adds current phase-16-19 default path constant, presentation state/hash accessors; legacy default constant retained. |
| `src/game_ir/presentation/app.py` | modified | Default launcher resolves to v0.14.0; caption updated; --game-ir still loads v0.13.0; legacy DEFAULT_GAME_IR constant kept for Phase 15 tests. |

> Historical immutable artifacts were **not modified**: Game IR v0.13.0 (`5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`), v0.12.0 (`2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`), ROM (`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`), Phase 1–15 packages (including all `output/semantic-model-v2/phase-15/**` evidence/reports/manifests), historical shared schema `game-ir.schema.json` (src+docs copy identical), and all historical test files/baselines. The Phase 15 `artifact_manifest.json` hashes three current presentation integration files (`renderer.py`, `session.py`, `app.py`) which were evolved for v0.14 runtime integration; all Phase 15 package files remain byte-identical (`evidence/preservation_check.json`). No Git staging/commit/push/reset/clean was performed.

### 18.3 Package contents
See `artifact_manifest.json` (complete file list with sizes/SHA-256) and `README.md`. Key directories: `reconstructed/`, `assets/`, `schema/`, `scenarios/`, `docs/`, `evidence/{fceux_reference,comparison,pixel_validation,ppu_write_trace,real_window}`, `quality_gates/`.

---

## 19. Artifact Integrity and SHA-256 Manifest

- Complete manifest: `artifact_manifest.json` (all package files with byte sizes and SHA-256 plus new/modified implementation files). All hashes are verified at generation by `tools/game_ir/phase16_19_build_evidence.py` (0 bad entries); see manifest fields `file_count`, `total_package_bytes`, `implementation_file_count` and `verified_bad_entries` in the builder output/audit.
- Unchanged anchors verified: ROM `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`; v0.13.0 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`; v0.12.0 `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`; historical schemas unchanged; Phase 15 historical package intact (`183/183` entries).
- Key artifact hashes:
  - `game_ir.json` v0.14.0: `1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3` (1073635 bytes)
  - `schema/game-ir-0.14.schema.json`: `eb013346bc258a1581e31d48bf1646332ceb86093aa0a96247b0204da31a0189`
  - `assets/tilemaps/hud_raster_tiles.bin`: `88cf32e9984aee5967945c717121d409a53345ac5086894aa186a7671cd5949b`
  - `assets/tilemaps/hud_raster_attributes.bin`: `c8b3d3309a9be7183018999b79e8a81ed87663b4f05762acea426e4583e83dfb`
  - `assets/palettes/hud_raster.json`: `64f1c965d52128f162f7643dd411d482cb2f18fceebd4ce64d006ff2b904ebf9`
  - `assets/palettes/room0_sprites_nmi.json`: `4d705d467dc6cbefc254e9531fb465c78157403182062733bdcb4fd088e273ff`
- Provenance index: `evidence/presentation_evidence_index.json` (items E16-01…E16-11 map code addresses, ROM offsets, FCEUX traces/captures, validation reports, tests, real-window evidence).

---

## 20. Reproduction Instructions

Run from repository root `C:\Leonov\ROM-Inspector-git` (PowerShell):

```powershell
# 1. Rebuild additive schema + Game IR v0.14.0 (v0.13 must remain hash 5e175b29...)
python tools/game_ir/build_phase16_19_schema.py
python tools/game_ir/build_phase16_19_ir.py

# 2. Launch prototype v0.14.0 (default)
python runtime/run_room0_prototype.py
python runtime/run_room0_prototype.py --debug --scale 3
python runtime/run_room0_prototype.py --game-ir output/semantic-model-v2/phase-14/vertical_slice/game_ir.json  # legacy v0.13.0

# 3. New FCEUX reference captures (repeat per scenario; backs up/restores fceux.cfg)
foreach ($sid in 's0_initial','s1_move_right','s2_move_left','s3_jump','s4_key_interaction','s5_room_transition') {
  python tools/game_ir/phase16_19_fceux_capture.py `
    --scenario "output/semantic-model-v2/phase-16-19/scenarios/$sid.json" `
    --out "output/semantic-model-v2/phase-16-19/evidence/fceux_reference/$sid"
}

# 4. Differential + OAM + nametable + pixel validation
python tools/game_ir/phase16_19_validate.py

# 5. Determinism, v0.13/v0.14 engine equivalence, legacy renderer equivalence
python tools/game_ir/phase16_19_determinism.py

# 6. Real desktop-window OS-keyboard test (real SDL video driver)
python tools/game_ir/phase16_19_real_window_test.py

# 7. Tests
python -m pytest tests/game_ir/test_phase16_19_*.py -q
python -m pytest tests/game_ir/test_phase15_*.py -q
python -m pytest tests -q -p no:cacheprovider `
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes `
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild

# 8. Rebuild quality gates/discrepancy/docs/audit/manifest/report from evidence
python tools/game_ir/phase16_19_build_evidence.py

# Optional: raw FCEUX PPU register write probe used for raster timing analysis
# (run with FCEUX -lua tools/game_ir/phase16_19_ppu_probe.lua <rom>; appends/writes the trace file under evidence/ppu_write_trace/)
```

Validation/report regeneration is deterministic given the captured FCEUX evidence and generated IR. The FCEUX capture runner requires the ROM at `input/...nes` and `tools/fceux/fceux64.exe`; all other steps need no emulator.

---

## 21. Remaining Work and Recommendations

1. **Meter HUD presentation (`$F2CD/$F328`):** extend reconstruction/validation for OAM slots 2–17 meter layout and `$D2F5/$D2FD` VRAM streams if a natural Room 0 scenario with meter change is identified; current natural Room 0 scenarios keep meter 0.
2. **Real-window manual/automated door confirmation:** perform the manual procedure in `docs/CONTROLS_AND_LAUNCH.md` or add an adaptive OS-key replay driven from a state log; close QG-19-06.
3. **Pre-existing Room 0x0E loading transient (`scroll.map_col`/`oam.cursor` ticks 673–684):** investigate only if Room 0x0E becomes in scope; requires separate Game IR phase preserving v0.14.
4. **Non-Room-0 presentation:** apply the same presentation-data pattern (raster/HUD/door/OAM) to further scenes if later phases expand scope.
5. **Scanline-192 dot-phase exactness:** if bit-exact mid-scanline timing is desired, model CPU cycle alignment of sprite-0 polling loop; currently classified non-mandatory (≤7 px).
6. **APU waveform synthesis:** separate subsystem per mission exclusion; keep semantic audio events.
7. **Historical test hygiene:** local-only Ghidra cache files/schema hardcodes in old preservation tests could be reconciled separately without touching historical baselines.
8. **Windows DPI awareness in prototype:** optional SDL high-DPI handling if physical window scaling should be 1:1; not a rendering correctness issue.

---

## 22. Final Acceptance Statement

Phase 16–19 delivered an evidence-backed, additive, deterministic and validated improvement to the Room 0 reconstruction. **[VERIFIED]** v0.13.0 and all historical Phase 1–15 artifacts remain unchanged; **[VERIFIED]** HUD (rows 25–28, HUD palette, HUD OAM groups/slot 0), raster split/palettes/forced blanks, deferred door-open PPU updates and Room 0 `$F4E1` auxiliary objects are reconstructed from ROM/code/FCEUX evidence; **[VERIFIED]** Game IR v0.14.0 is schema-valid, provenance-tagged, loadable, and preserves every authoritative gameplay variable and state hash of v0.13.0; **[VERIFIED]** the prototype defaults to v0.14.0 while v0.13.0 remains independently usable with byte-identical legacy rendering; **[VERIFIED]** 6 FCEUX scenarios show 0 mandatory state mismatches, exact OAM/NT snapshots, 22/29 pixel-exact checkpoints with only classified ≤7-pixel transition-line variance and 0 unclassified pixels; **[VERIFIED]** determinism, 30 new + 37 Phase 15 tests, full-suite regression safety, documentation, quality gate/discrepancy registers and holistic audit are complete. The only PARTIAL gate is **QG-19-06** (real-window testing: actual window and real OS keyboard events verified for movement/jump/action/overlay/restart/exit; exact key/door/HUD sequence via real keyboard left to the provided manual procedure while deterministically validated through the prototype and FCEUX). Remaining limitations are explicitly documented in section 17 and the discrepancy register. **No Git staging, commit, or push was performed.**

**Authoritative deliverable:** `output/semantic-model-v2/phase-16-19/PHASE_16_19_HOLISTIC_REPORT.md`
