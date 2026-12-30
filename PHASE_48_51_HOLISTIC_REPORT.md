# Phase 48-51 Holistic Report — Bank 11 Targets/Projectiles, Bank 14 Rapids, FA45 Bitstream CHR Decoder & Dynamic OAM

## 1. Executive Summary

Game IR v0.22.0 (`c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`) is an
additive extension of immutable v0.21.0
(`6bcefd7225b2d23a706cb07ae846d9a24b03e2e9b3ad62395eb3fab0a4a880e9`). Work was driven by ROM
disassembly of banks 10/11/14 + fixed-bank `$FA45/$FA94`, `$D51E/$D521`, `$D7BF`, `$DA5A/$DA92`,
`$CDA4`, `$E08A`, plus two new MesenCE captures (`controlled_bank11_success_forced`,
`controlled_bank14_steering`) and retained Phase 36-47 captures.

Highlights:
- **Bank 11 completed and validated** (`IMPLEMENTED_AND_VALIDATED`): literal port of player control/
  velocity integration (`$9227-$93C3`, A=shoot / B=rise-duck preserved), target slots
  `$0517/$051E/$0525/$052C` with RNG spawn/dedup/thresholds and record-driven AI (`$8AB9/$8ADD-$8BB8`),
  course projectile entities `$6C/$6D/$6E` (`$9189/$91E9/$8DE9/$8E65/$8F26`), hazards
  `$8CE0/$8D59/$8BB8/$8C58`, third projectile state `$8597-$8657`, fail BCD timer `$053A-$053D`,
  success state machine `$83B7-$84A7`, and shared F004 continuation. Against
  `controlled_bank11_controls_ab`, RNG/target/type/state fields match exactly; after diagnostic
  frame-parity alignment every tracked gameplay/F004 field matches (only OAM cursor `$15/$86` and
  three inactive pre-entry scratch cells differ). `controlled_bank11_fail_f004_long`: F004 entry
  tick 338, exit 596, destination commit 611 — all exact. New success capture: raw -1 frame-phase,
  aligned destination commit tick 786 exact.
- **Bank 14 rapids core literal and validated** (`PARTIAL_IMPLEMENTED_VALIDATED_CORE`): full init,
  `$9846/$9912` intro cutscene (exact ticks 109-363 after PRNG-prestate alignment), `$8E0C`
  steering/velocity branch logic, `$8FE/$927E/$931E/$940D/$8F7B/$8FAF/$9041/$9075` collision and
  `$CDA4` current/scroll stream, `$916F` hidden-secret scan, `$9504` heal, `$960B` LFSR ripple
  calls, `$81A5/$9692` completion trigger and `$81DC` mode drain/F004 routing. New
  `controlled_bank14_steering` (700 ticks, right/left/up/down windows) matches player coordinates,
  direction codes `$60/$63`, pending scroll `$5B`, map/ring/fine scroll and collision response every
  tick 109-699 after RNG alignment; only entity/crocodile/heal subsystem residual (health `$9B`
  diverges at tick 634). Exit2/exit3 commit tick 1016 preserved exact.
- **Bank 10**: inherited v0.21 death/ending + F004 retained; normalized ending exact 1802; raw
  death -4 frame-phase residual unchanged; intro/cutscene/arena entity port remains a clearly
  classified limitation (not newly claimed).
- **FA45 reverse-engineered and completed**: ROM evidence proves `$FA45/$FA94` is a **compressed
  CHR-RAM bitstream loader** (T11 `$F9FD-$FA44`, 18 x 4-byte entries, all destinations `$0000-$1FFF`),
  **not a nametable compressor** as Phase 44-47 wording implied. Standalone decoder
  `game_ir.presentation.fa45` decodes all 18 streams deterministically with bounds/diagnostic errors.
  Replay now writes bank10 stream 15 (`$1000`, 3360 B), bank11 stream 17 (`$1000`, 3328 B), bank13
  streams 12/13 (`$0000` 2176 B / `$1000` 3360 B), and bank14 stream 16 (`$05A0`, 2640 B). Every
  entry stream is byte-exact against captured CHR (0 differing bytes). Corrected bank14 entry recipe
  (`DE1C:01, FA45:10, DE1C:25`; previous `FA45:25/DE1C:10` did not correspond to ROM call sites).
- **F004 dynamic presentation completed for CHR/palette/OAM**: added bank7 `$BCEB` continuation CHR
  rows (`$04F0/$0510`, 64 bytes) and `$DA5A` palette records (`$3F12`, `$3F19`). Implemented literal
  `$D51E/$D521/$D7BF` metasprite/OAM composer; F004 OAM slots 18-62 (45 sprites) match the captured
  OAM byte-for-byte at ticks 440 and 520. F004 CHR regions are exact (1792 bytes across `$0200`,
  `$04F0`, `$0510`, `$0A10`); palette written bytes exact (5/5). Pixel diff remains quantified
  (56,680/57,344) because F004 reuses prior-room nametable prehistory not reconstructable from F004
  alone.
- **Quality**: determinism all-pass (state/event/presentation hashes identical 3x), regression
  anchors exact, performance benchmarked v0.21 vs v0.22 including new decoder/OAM operations.
  Historical packages v0.13-v0.21 and ROM hashes unchanged.

Verdict: **PARTIAL — ACCEPTED WITH CLASSIFIED LIMITATIONS** (Bank 11 complete; Bank 14 core physics/
collision/steering validated but entity/crocodile subsystem partial; Bank 10 intro/cutscene remains
unported; dynamic per-frame OAM/pixels for non-F004 scenes partially modeled).

## 2. Final Implementation Status

| Area | Status | Notes |
|---|---|---|
| Cartridge identity | Verified | ROM SHA-256 `6bc07e..., PRG CRC32 F732C8FD`, whole CRC32 `1A93CBFC` |
| Bank 9 | Validated anchor preserved | Goal/gameover commit tick 1615 exact |
| Bank 10 | Partial (inherited) | Normalized ending exact 1802; raw death -4 frame-phase; intro/cutscene/entities residual |
| Bank 11 | Implemented and validated | Full targets/projectiles/AI/hazards/timers/success/fail; controls + fail + success captures |
| Bank 13 | Validated anchor preserved | Exits 2/3/4 tick 237; crash F004 commit 574 exact |
| Bank 14 | Partial implemented validated core | Intro + barrel physics/collision/current/steering + exits exact; entity/heal and special finale residual |
| Shared F004 | Implemented and validated | 59 inclusive setup ticks, 200 loop ticks; bank7 CHR rows/palette/OAM exact; bank11 exact entry/exit/commit |
| FA45/FA94 decoder | Implemented and validated | All 18 streams decoded; 5 entry streams 0 diff vs capture |
| Dynamic presentation | Partial (integrated) | CHR/NT/palette written-region comparison; F004 OAM exact; bank pixel/per-frame OAM residual |
| Tests/determinism/perf | Complete | Focused 10 pass; full safe suite 732 pass / same 21 baseline failures; determinism all_pass |

## 3. Game IR v0.22.0 Manifest and Hash

- Path: `output/semantic-model-v2/phase-48-51/game_ir.json`
- SHA-256: `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`
- Base: v0.21.0 `6bcefd...`; schema `src/game_ir/schema/game-ir-0.22.schema.json` (copied byte-identically
  into package `schema/`); presentation schema `game-ir-presentation/0.22.0`.
- New tables: `table.mg_bank14_low_romdata` (6566 bytes, `$8000-$99A5`), `table.mg_f004_bank7_rows`
  (64 bytes, two `$BCEB` F004 continuation rows).
- New variables: none (`extensions.phase48_51.new_variables = []`).
- Extension `extensions.phase48_51`: FA45 metadata for all 18 streams (bank/source/destination/stream
  and decoded length/SHA-256/decoder version/usage), corrected bank recipes, timing override
  (`bank11 result0=15, result1=16`), minigame status/validation/residuals, presentation/OAM/F004
  replay description, evidence refs.

## 4. Bank 11 Reconstruction

Implemented literal mechanics in `_mg22_*_bank11`:
- **Player** (`$9227-$93C3`): A=shoot (`$9189`), B=rise/duck (A3 +3 to clamp C4; surface A3=$AC),
  frame-gated acceleration/friction, `$93C4` subpixel table, clamps/bounce at x `$0C/$F4`, y `$08/$AA`,
  latched fire `$78`.
- **Target slots** (`$8674/$8729/$87EF/$88B3/$8977/$8A51`): 3 RNG calls per type with ROM's wasted
  middle call, duplicate-type checks, type/attr/tile randomization, record table `$8AB9/$8ADD-$8BB8`
  (18 records: y,x,count, direction-duration pairs), 8-direction movement on odd frames, direction
  `$14` falling-hazard launch, `$C8-$FF` exit/fade path and `$0538` spawn trigger.
- **Projectile entity slots** (`$9189/$91E9/$8DE9/$8E65/$8F26`): `$6C/$6D/$6E` homing/fade motion,
  `$8F26` target hit box (±10, ±14), slot→`$C8`, `$0537` decrement, `$9011` score +2 (`D3F4 A=2,Y=3`).
- **Hazards** (`$8CE0/$8D59/$8BCC/$8C58`): `$7F/$80/$81/$82` and `$87/$88/$89/$8A` RNG spawn,
  motion tables `$8BBB/$8DD9`, player hit box and `$0537` increment/$83=10.
- **Timers/outcomes**: `$84C4` `$0539` fail timer/A3 drift, BCD `$053A-$053D`, `$0539==$8C` → F004,
  `$83B7-$84A7` success sequence, `$053F==2` alternate mode `$905B`.
- **Validation**: `controlled_bank11_controls_ab` raw mismatches only frame parity (6), OAM cursor (1),
  inactive pre-entry scratch (3); aligned run has only `mg.c86`, `scratch.0518/0530/0532` (all
  non-gameplay/transient). Fail capture: F004 tick 338/exit 596/commit 611 exact. New success capture:
  aligned commit 786 exact, raw 785 (-1 `FRAME_COUNTER_PHASE`). Targeted unit tests verify shot event,
  B rise to `$AF`/`$C4`, hit score/status, miss no-op.

## 5. Bank 14 Reconstruction

Implemented literal core in `_mg22_*_bank14`:
- Initialization incl. `$CB94` pointer `$AC53` → `$AC83`, state `$A2=$10/$A3=$34/$9B=$F3<<1/$4E=6/$4F=24/$03B8=24`.
- Intro `$9846/$9912`: A2 walk-in to `$60`, `$7B` phase arc using `$8DF6`, D0C8/D12E animation
  state machine (states 2/3/0), 3 LFSR calls/tick via `$960B`, final `$7B=$DC`.
- Steering/physics `$8E0C`: `$60` toward `$63` every 8 frames, input decode direction 0-5 (right/left
  with up variants), parity-correct branch dispatch (fixed two inverted parity branches from draft),
  velocity/friction cooldown `$64`, `$92FE/$927E` vertical/scroll, `$8F7B/$8FAF` right wall,
  `$9041/$9075` left wall (fixed blocked-range branch), `$931E/$940D` collision records, `$CDA4`
  exact scroll stream.
- Environment: `$936F` crocodile/bonus interactions, `$9504` heal +0x20 cap C0 with `$89` timer,
  `$916F` hidden-secret coordinate/record check (`$9260`, `$C200`, `$F918`, `$FC53/$FC74`),
  `$83B1/$8411/$8485` spawn setup (partial entity state), partial `$84C6/$86D6/$89ED/$8BBE`, exit
  corridors 2/3, mode drain `$81DC`, special completion trigger `$9692`.
- **Validation**: `controlled_minigame_bank14_entry` aligned: intro exact 109-363, only entity
  scratch residual from tick 364; `controlled_bank14_steering` aligned: movement/steering/collision/
  scroll exact all 700 ticks, only `$9B` heal at tick 634 residual; exits 2/3 commit tick 1016 exact.
- **Remaining**: full `$86D6/$8990/$89ED/$8BBE` entity/crocodile motion and reward hits, full
  `$9528` trajectory and `$9692/$9745` finale animation.

## 6. Bank 10 Reconstruction

Preserved inherited v0.21 literal death (`$822A-$82A7`) and ending (`$82BC-$8398`) state machines +
F004/deferred commit. Normalized ending state machine exact tick 1802; raw `controlled_bank10_death`
commit 2069 vs emulator 2073 (-4 frame-phase/prehistory). Bank 10 intro/cutscene `$8A82-$8D4C` and
arena entities remain `NOT_IMPLEMENTED` (explicit residual; no hardcoded timing replacement added).

## 7. Bank 9 and Bank 13 Regression Results

All regression anchors unchanged and exact:
- Bank 9 goal and game-over destination commit [1615, 0x22]; Bank 9 controls capture retained exact
  player fields (no v0.22 modifications to Bank 9/13 mechanics).
- Bank 13 exits 2/3/4 destination [237, 0x12/0x18/0x1E]; crash through F004 destination [574, 0x2E];
  exit2/exit3/exit4/crash rows in `outcome_validation_v022.json` all `EXACT_DESTINATION_TICK`.

## 8. FA45 Reverse-Engineering Findings

- `$FA45`: `A` is T11 index; `Y = A*4`; selects bank low nibble (`$FA00,Y & $0F`) via `$D519`;
  loads source pointer `$F9FD,Y/$F9FE,Y` to `$F6/$F7`; computes 14-bit PPU destination from
  `bank_region` (`$FA00,Y`): high nibble/top region bits → `$2006` hi, low nibble → `$2006` lo.
  Calls `$FA94`; restores bank.
- `$FA94-$FBDB`: 16-byte-unit bitstream decoder. First byte = unit count (0 encodes 256); bit buffer
  with sentinel reload (`$FB60/$FB65/$FB70`), lane prefix tables `$FBDC-$FBEE`, per unit 8 immediate
  bytes + 8 buffered bytes emitted via `$2007` (`$FB40/$FB52`). Outputs exactly `units * 16` bytes.
- All 18 T11 destinations are in CHR-RAM `$0000-$1FFF` (e.g. bank10:15 → `$1000` 3360 B,
  bank11:17 → `$1000` 3328 B, bank13:12 → `$0000` 2176 B, bank13:13 → `$1000` 3360 B, bank14:16 →
  `$05A0` 2640 B). It is **not** a nametable decoder/compressor.
- Shares no format with D3BD/D98B or DE1C/DEBF; handled as dedicated bitstream CHR loader.

## 9. Decoder/Interpreter Design and Tests

- New module `src/game_ir/presentation/fa45.py` (`game_ir.presentation.fa45/1.0.0`):
  - `parse_t11_table_from_reader`, `parse_fa94_tables_from_reader`;
  - `decode_fa45(read_fixed, read_bank, index)` with index/source-window/consumed/output/CHR-RAM
    bounds checks, `FA45Error` diagnostics, unit-count invariant and immutable `FA45Record` metadata
    (stream/decoded SHA-256, source/dest, lengths, decoder version);
  - is a self-contained stdlib-only instruction-faithful port of `$FA94Decoder` semantics (no runtime dependency on analysis packages; validated by re-decoding all 18 T11 streams).
- Integration: `MinigamePresentationModel.replay_entry` applies decoded bytes at destination PPU
  address via `PPUReplay` (v0.22 only; v0.21 historical behavior unchanged), stores per-bank stream
  metadata.
- Tests in `tests/game_ir/test_phase48_51.py`: all 18 streams decode deterministically to inventory
  hashes/assets; invalid index rejected; all five entry streams compare 0 diff vs capture CHR;
  corrected bank14 recipe; output destinations CHR-only.

## 10. Extracted PPU Data Inventory

- `assets/graphics/fa45_00.bin` … `fa45_17.bin`: decoded CHR outputs for all 18 T11 entries (SHA-256
  in `extensions.phase48_51.fa45.streams` and `reconstructed/fa45.json`).
- Each stream record carries source bank/CPU range, stream length, decoded length, destination PPU
  address/range, unit count, stream/decoded SHA-256, decoder version, recipe usage.
- Bank recipes (`extensions.phase44_47.presentation.bank_recipes` corrected in v0.22):
  9: D3BD, D98B D315, DE1C 1F-23, D98B 9C6C;
  10: D3BD, FA45:0F, DE1C 18/1A/19/1B, D98B D315, DF2C 9DE1;
  11: D3BD, D98B D315, DE1C 1D/1C/1E, FA45:11, DF2C A0BE, D98B 9AB6;
  13: D3BD, D98B 8001, FA45:0C, DE1C 24, FA45:0D, D98B D2E4, DF2C 8C1C;
  14: D3BD, DE1C 0C, D98B D315, DF2C B0C3, DE1C 01, FA45:10, DE1C 25.
- Validation (`fa45_decoder_validation.json`): all 5 used streams `exact=true`, 0 differing bytes.

## 11. Text/Glyph Reconstruction

ROM evidence corrects the Phase 44-47 assumption: `$D51E/$D521` are **metasprite/OAM writers**, not
nametable text layout. F004 text/digits/lives are OAM sprites over CHR rows loaded by
`$A70E/$A6E5/$DA5A` (+ bank7 `$BCEB` continuation rows at `$04F0/$0510`). F004 palette records
`$A6E0` (PPU `$3F12`, bytes `10 20`) and `$B017` (PPU `$3F19`, bytes `0D 15 27`) are replayed from ROM.
F004 OAM reconstruction draws: lives text/metasprites via `$D521` descriptors at `$A8BA`, `$A82E` star
`$D7BF` (`FCB6[anim>>2]` at 0x6A,0x7A), hundreds/tens/units glyphs at `$24+digit`, and tile `$14`
metasprite at 0x70,0x8C. Captured OAM slots 18-62 match all 180 bytes at ticks 440/520.

## 12. OAM Reconstruction

- New `src/game_ir/presentation/minigame_oam.py`: `OAMShadow` cursor `$15`, `$D7BF` single writer,
  `$D51E/$D521` descriptor interpreter (strip counts, attr bits/flip/priority, bit5 explicit offsets,
  bit4 inline 1x1/2x2 tiles, external tile tables including fixed-bank pointers `$C000+`, bit2 `$90`
  attr offset, negative step offset handling, cursor wrap guard), and `compose_f004_oam`.
- F004 OAM validated byte-exact for slots 18-62 at 440/520 (45 records, cursor ends `$FC`); slots
  0-17 are prior-room prehistory excluded from write-comparison and documented.
- Per-frame dynamic OAM for all bank scenes is not yet replayed into renderer; classified residual.

## 13. Palette and Attribute Reconstruction

- F004 palette writes validated exact (5 written bytes: `$3F12` 2, `$3F19` 3). Entry palettes:
  bank10/11/14 written bytes exact; bank9 (11/28) and bank13 (22/28) show inherited predecessor
  palette bytes classified as presentation/prehistory residual (not substituted by capture data).
- Attribute/NT: bank9/10/14 written NT exact at checkpoint; bank13 NT exact; bank11 552/1376 written
  NT bytes differ due dynamic column/stream state (classified residual).
- Renderer consumes PPUReplay palette/attribute state read-only; no simulation mutation.

## 14. Renderer Integration

- `MinigamePresentationModel` retains single architecture; v0.22 gates FA45/OAM/F004 additions
  (`_v22`), preserving v0.21 renderer behavior.
- Renderer uses decoded CHR/FA45/NT/palette snapshots; adds OAM sprite compositing for F004
  (sprite pattern base from PPUCTRL bit3, H/V flip, palette 0x10+pal*4, priority ignored/residual).
- `Room0Renderer` / `presentation_model_v15` version gates extended to accept
  `game-ir-presentation/0.22.0`; no second presentation architecture introduced.

## 15. MesenCE Capture Inventory

Retained read-only (Phase 36-39, 40-43, 44-47): 16 baseline + 13 Phase40-43 + 4 Phase44-47 captures
(entry x5, bank9 controls/goal/gameover, bank13 exits/crash long, bank14 entries/exits/result2,
bank10 death/ending, bank11 controls/fail/success/fail_f004_long, F004 long).

New Phase 48-51 captures (captured with final v0.22 IR, manifests under
`evidence/emulator/<scenario>/`):
| Capture | Ticks | Purpose |
|---|---:|---|
| `controlled_bank11_success_forced` | 820 | Clear target/hazard state at tick 200 to validate `$83B7-$84A7` success sequence to destination commit |
| `controlled_bank14_steering` | 700 | Controlled route + right/left/up/down windows verifying steering/current/collision |

## 16. Per-Tick RAM Differential Results

`evidence/differential_comparison_v022.json` (430+ tracked fields; post-entry windows):

| Scenario | Window | Mismatching fields | Taxonomy |
|---|---:|---:|---|
| bank11 controls raw | 127-420 | 10 | FRAME_COUNTER_PHASE 6, PRESENTATION_ONLY 1, TRANSIENT_SCRATCH 3 |
| bank11 controls frame-parity aligned | 127-420 | 4 | PRESENTATION_ONLY 1 (`mg.c86`), TRANSIENT_SCRATCH 3 (`0518/0530/0532`) |
| bank11 fail raw | 127-595 | 12 | FRAME_COUNTER_PHASE 8, PRESENTATION_ONLY 1, TRANSIENT_SCRATCH 3 |
| bank11 fail aligned | 127-595 | 4 | same non-gameplay residual; 0 BEHAVIORAL |
| bank14 entry raw | 109-498 | 12 | RNG_STATE_DIVERGENCE 3, UNMODELED_SUBSYSTEM 9 |
| bank14 entry RNG-aligned | 109-498 | 9 | UNMODELED_SUBSYSTEM 9 (entity scratch only, first >=364; intro exact) |
| bank14 steering RNG-aligned | 109-699 | 21 | UNMODELED_SUBSYSTEM 21 (movement/steering/scroll exact; entity/heal residual) |
| bank11 success forced aligned | 127-786 | destination exact 786; raw 785 (-1) | FRAME_PHASE_OFFSET_ALIGNED_EXACT |

Every mismatch row includes scenario/tick/variable/address/expected/actual/first/last/count/root
cause/gameplay_critical/visible_output/corrective_action. No genuine gameplay divergence in bank11
was reclassified as presentation; frame offsets are explicitly diagnostic only.

## 17. CHR / Nametable / Attribute / Palette / OAM Comparison

| Entry checkpoint | Tick | CHR written diff | NT written diff | Palette written diff | Classification |
|---|---:|---:|---:|---:|---|
| 9 | 232 | 0 / 5520 | 0 / 16 | 11 / 28 | PARTIAL (palette prehistory residual) |
| 10 | 232 | 0 / 5248 | 0 / 16 | 0 / 28 | EXACT |
| 11 | 137 | 0 / 6128 | 552 / 1376 | 0 / 28 | PARTIAL (dynamic NT residual) |
| 13 | 160 | 0 / 5600 | 0 / 836 | 22 / 28 | PARTIAL (palette prehistory residual) |
| 14 | 118 | 39 / 7440 (offsets >= $1C00) | 0 / 16 | 0 / 28 | PARTIAL (post-init dynamic CHR) |

F004 (ticks 440/520): CHR regions `$0A10` 0/1120, `$0200` 0/608, `$04F0` 0/32, `$0510` 0/32; OAM
slots 18-62 0 differing bytes; palette written 0/5 differing. Bank14 FA45 stream region itself is
0 diff; only dynamic CHR `$1C4x` remains.

## 18. Pixel Comparison Results

- Entry checkpoint PNGs at early ticks are blank during load (`SCREEN_BLANK_DURING_LOAD`), so pixel
  comparisons are vacuous/unsupported as exact claims.
- F004 checkpoints ticks 440/520 (static ROM-derived state + captured vars): 56,680 differing pixels
  of 57,344 (emulator non-black 46,193). Classified `QUANTIFIED_RESIDUAL`: CHR/OAM/palette are
  byte-exact, but F004 reuses the previous room's nametable, which is not reconstructable from the
  F004 routines alone; renderer background replay remains the limiting factor. No pixel-exact claim
  is made for mini-game scenes.

## 19. Frame-Alignment Investigation

- Bank 11 controlled captures: engine `$48` is capture `$48` + 1 from loader sampling. Mechanics use
  engine-authoritative frame counter unchanged. Diagnostic parity alignment (pre-step `$48 = capture
  frame - 1` for ticks >=127) makes raw parity-dependent target movement/fail drift/success timing
  line up: aligned fail commit 611 and success commit 786 exact.
- Bank 14: frame phase aligns exactly with capture; remaining divergence is RNG prehistory
  (engine transition consumes 3 room-script LFSR steps capture does not) and entity subsystem, not
  frame phase.
- Bank 13 `$74` phase residual and bank 10 death -4 remain inherited/classified
  `FRAME_COUNTER_PHASE`/`CAPTURE_PREHISTORY`; Bank 9 prelude CPU approximation retained.
- No full CPU-clock emulator introduced; cycle-level work limited to documented RNG/timer order.

## 20. Determinism Results

`evidence/determinism_report.json`: 3 runs each of bank11 controls, bank11 fail, bank14 entry,
bank13 crash produced identical state hashes, event hashes and destination lists; PPU replay/F004
presentation hashes identical across 3 fresh models. `all_pass = True`.

## 21. Performance Benchmark Methodology and Results

Same interpreter, S=3 samples, warm-up; medians seconds (`evidence/performance_report.json`):

| Operation | v0.21.0 | v0.22.0 |
|---|---:|---:|
| main tick 300 | 0.3108 | 0.3159 |
| state hash 500 | 0.3348 | 0.3095 |
| end-to-end 10 frames | 0.4203 | 0.4080 |
| PPU replay all 5 entries | 0.1342 | 0.1670 (~1.24x incl. FA45 decode) |
| bank9 120 ticks | 0.1466 | 0.1601 |
| bank10 120 ticks | 0.1426 | 0.1408 |
| bank11 120 ticks | 0.1393 | 0.1443 |
| bank13 120 ticks | 0.1470 | 0.1425 |
| bank14 120 ticks | 0.1416 | 0.1450 |
| F004/mini render 10 frames | unsupported/historical | 0.6420 |
| FA45 decode all 18 streams | N/A | 0.2260 |
| OAM generation 1000x | N/A | 0.1515 |

No correctness/determinism trade-off; replay increase is bounded to one-time entry decode (FA45).

## 22. Regression Test Results

- Focused Phase 48-51 tests: **10 passed, 0 failed** (`tests/game_ir/test_phase48_51.py`; log
  `evidence/tests/focused_phase48_51_pytest.log`).
- Phase 44-47 tests: **21 passed**.
- Full safe suite log `evidence/tests/full_safe_pytest.log`: **732 passed, 21 failed, 6 skipped**
  (quiet-mode marker counts; 2 deselected as in prior phases). Failure set identical to v0.21
  baseline: **21/21 identical**, **new failures = []**, **missing baseline failures = []**
  (`evidence/tests/test_results.json`). Three runtime-dependency guard failures caused by the draft
  `fa45.py` importing `rom_inspector` were eliminated by making the decoder stdlib-only; final run
  restores the exact baseline failure set.
- All regression anchors in `outcome_validation_v022.json` exact as listed in Section 7 and 4/5.

## 23. Quality Gate Matrix

| Gate | Title | Status | Rationale |
|---|---|---|---|
| QG-48 | Gameplay Mechanics | **PARTIAL** | Bank 11 target/projectile/AI/hit/hazard/success/fail fully reconstructed and validated (controls/fail/success captures). Bank 14 barrel physics/collision/steering/current/scroll/intro/secret/heal/exit/F004 literal and validated on entry+steering captures; entity/crocodile motion (`$86D6/$8990/$89ED/$8BBE`), full `$9528`/`$9692` finale remain residual. Bank 10 intro/cutscene not newly ported. Bank 9/13 anchors preserved exact. |
| QG-49 | PPU Data and Graphics Decoding | **PASS** | `$FA45/$FA94` fully reverse-engineered as CHR-RAM bitstream loader; decoder implemented with bounds/diagnostics/tests; all 18 streams decoded, 5 entry streams exact vs MesenCE CHR; all five entry datasets investigated; F004 glyph/metasprite layout decoded/replayed byte-exact (OAM, CHR, palette); no unsupported assumptions (Phase 44-47 nametable wording corrected). |
| QG-50 | Dynamic Presentation Fidelity | **PARTIAL** | F004 OAM 45/45 sprites, CHR 1792 bytes (including bank7 continuation), palette 5/5 written exact; entry CHR exact for 9/10/11/13 and all FA45 regions exact for 14; NT/palette written-region residuals quantified. Per-frame dynamic OAM for non-F004 mini-game scenes, full pixel replay/nametable prehistory, and bank14 39 dynamic CHR bytes remain residual; pixels quantified, not claimed exact. |
| QG-51 | Integration and Stability | **PASS** | Game IR v0.22.0 additive; v0.13-v0.21 packages/schemas/reports/captures unchanged (preservation all_ok); frame alignment investigated without distorting mechanics; determinism all_pass; all regression anchors exact; focused tests pass and full safe suite maintains historical baseline; performance measured; docs/reproducibility complete. |

## 24. Remaining Limitations and Technical Debt

See `docs/KNOWN_LIMITATIONS.md`. Summary: Bank 14 entity/crocodile and special finale; Bank 10
intro/cutscene/entities; Bank 11 frame-phase offset (diagnostic alignment only) and non-F004
per-frame OAM/pixel replay; bank14 39 dynamic CHR bytes and bank9/13 palette prehistory; bank11
capture RNG 3-step transition prehistory; F004 nametable prehistory prevents pixel exactness.

## 25. Files Added and Modified

Added: `src/game_ir/presentation/fa45.py`; `src/game_ir/presentation/minigame_oam.py`;
`src/game_ir/schema/game-ir-0.22.schema.json`; `tools/game_ir/phase48_51_common.py`,
`build_phase48_51_schema.py`, `build_phase48_51_ir.py`, `phase48_51_evidence.py`;
`tests/game_ir/test_phase48_51.py`; `output/semantic-model-v2/phase-48-51/**` (game_ir.json,
schema, assets incl. two new tables and `fa45_*.bin`, reconstructed JSONs, scenarios
`controlled_bank11_success_forced.json`/`controlled_bank14_steering.json`, evidence incl. two new
MesenCE captures, disassembly archive in docs/disassembly, docs); `PHASE_48_51_HOLISTIC_REPORT.md`.

Modified (v0.22-gated/additive): `src/game_ir/runtime/engine.py` (v0.22 gates, bank11 full port,
bank14 core port, F004 bank7 staging/same-tick setup, result-specific restore delay);
`src/game_ir/presentation/minigame_presentation.py` (FA45 replay, F004 palette/OAM, sprite render,
version cache keys); `src/game_ir/presentation/renderer.py`,
`src/game_ir/presentation/presentation_model_v15.py` (accept 0.22 schema/version);
`src/game_ir/loader/__init__.py` (0.22 schema/version/phase48_51 validation). Historical files,
reports, captures, schemas and ROM untouched.

## 26. Preservation Verification

`evidence/preservation_check.json`: ROM SHA-256 `6bc07e...` OK, PRG CRC32 `F732C8FD`, whole CRC32
`1A93CBFC`; historical IR hashes intact (v0.13-v0.20 dirs + v0.21 hash `6bcefd...`; phase-48-51
current `c4591f...`); historical reports present; `all_ok = True`. Read-only reference directory
`C:\Leonov\rom-inspector` was not modified. No Git operations performed.

## 27. Reproducible Validation Commands

```powershell
python tools/game_ir/build_phase48_51_schema.py
python tools/game_ir/build_phase48_51_ir.py
python tools/game_ir/phase48_51_evidence.py
python -m pytest -q tests/game_ir/test_phase48_51.py
python -m pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```
Capture commands in `output/semantic-model-v2/phase-48-51/docs/REPRODUCIBILITY.md`. Evidence index:
`output/semantic-model-v2/phase-48-51/evidence/phase48_51_evidence_index.json`.
