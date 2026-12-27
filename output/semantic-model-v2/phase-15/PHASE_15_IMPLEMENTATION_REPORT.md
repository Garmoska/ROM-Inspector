# Phase 15 — Interactive Room 0 Prototype: Implementation Report

**Game:** *The Fantastic Adventures of Dizzy (USA), Aladdin Compact Cartridge, 1993* (NES, mapper 71)
**Game IR:** v0.13.0 at `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`
**Phase date:** 2026-12-27
**Target repository:** `C:\Leonov\ROM-Inspector-git`

---

## 1. Executive summary

Phase 15 delivers a runnable desktop prototype of reconstructed **Room 0** using the existing Game IR
v0.13.0 runtime. The application:

- loads Room 0 from the existing Game IR and extracted assets (no ROM required to run);
- renders the room with the extracted tilemap, attributes, CHR-RAM, palettes and semantic OAM;
- accepts keyboard input through a new input adapter and forwards only Game IR action IDs to the
  existing `Engine.step(actions)`;
- runs simulation at a fixed **60 Hz** with an accumulator-based scheduler decoupled from rendering;
- supports left/right movement, jump/landing, action input, key pickup, key use at the door
  (inventory, score +2 and visited flag), restart, focus-loss handling and a toggleable debug overlay;
- is deterministic for identical input sequences and independent of render/update frequency;
- was differentially validated against **FCEUX 2.8.1** in five reproducible scenarios.

**Primary results**

| Item | Result |
|---|---|
| New automated tests | **37 passed, 0 failed, 0 skipped** (`evidence/test_results.json`) |
| Safe historical regression run | **490 passed, 20 failed** of 510; all 20 pre-existing historical incompatibilities, 0 new Phase 15 failures; 2 historical file-rewriting tests deselected per safety rules |
| Game IR v0.13.0 unchanged | SHA-256 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` |
| Historical integrity | **9,006 / 9,010** Phase 14.1 baseline files byte-identical; **0** modified by Phase 15; 1 pre-existing Git-migration `.gitignore` + 3 pre-existing missing local Ghidra cache files; all protected anchors unchanged (`evidence/preservation_check.json`) |
| FCEUX mapped-variable differential | **0 mandatory mismatches** across 5 scenarios / 757 mapped variables per tick; all differences classified (frame/audio/RNG-ambient timing) |
| Playfield visual match | **0 / 47,104** NES colour-index mismatches at 17 of 20 checkpoints; 3 checkpoints classified (184 px idle-composite timing; 754/812 px missing reconstruction data after key use) |
| Room 0 key interaction | Pickup at tick **332**, key into slot `queue.b3` at tick **403**, key use at tick **576** (score `0002`, visited flag set) — identical ticks and state in FCEUX |
| Quality Gates | **22 PASS, 2 PARTIAL, 0 BLOCKED, 0 FAIL** (QG-06 Visual fidelity PARTIAL, QG-19 Regression PARTIAL) |

The prototype is a genuine interactive vertical slice, not a static demonstration. Room 0’s HUD has
known missing reconstruction data (mid-frame raster palette, 5th HUD row, HUD sprite overlays); these
are explicitly recorded, not hidden.

---

## 2. Architecture discovered

See `docs/RUNTIME_INTEGRATION.md` for the full API/architecture record.

- **Game IR** (`src/game_ir/loader/__init__.py`, schema `src/game_ir/schema/game-ir.schema.json`):
  `load_game_ir(path, validate=True) -> GameIrDocument` validates schema and semantic references.
  v0.13.0 contains 799 variables, 8 scenes, 71 tables, 32 item-use handler descriptors, 121
  metasprite descriptors and 5 reset profiles. Room 0 is scene `room_0` (`room_id=0`), display
  `256×224` (`playfield_height=192`, `hud_top=192`), 60×24 tilemap.
- **Resources** (`src/game_ir/systems/resources.py`): `ResourceManager(ir_data, base_dir)` resolves
  and hash-verifies every asset relative to the Game IR folder (`project.asset_base_dir="."`).
  Room 0 uses `chr.room0` (8192-byte CHR-RAM image), `tilemap.room0` (60×24 tiles + attributes),
  `tilemap.hud` (32×4), `palette.room0_bg`, `palette.room0_sprites`, sprite tables, animation,
  tables and audio descriptors.
- **Existing simulation runtime** (`src/game_ir/runtime/engine.py`): `Engine(ir_data, resources,
  audio_sink=None)`; `Engine.step(actions) -> TickTrace` executes `behaviors.tick` exactly once per
  tick; `engine.vars`, `engine.events`, `engine.tick`, `engine.state_hash()` are authoritative.
  There is no `restart()` API; a fresh `Engine` restores the initial IR state exactly. Input actions
  are `left`, `right`, `a` (jump, bit 7), `b` (action/use, bit 6), `start` (edge-press, bit 4).
  `sample_input` maps action IDs to `input_raw`; gameplay runs in `player_update`.
- **Timing**: IR `project.timing` declares `fps=60`, `mode=fixed_step_one_frame_per_tick`; NMI-equivalent
  work (meter tick, song countdown, `frame` increment) is already inside one `Engine.step`.
- **Existing renderer** (`src/game_ir/systems/render.py`): `Renderer(ir_data, resources)` with
  `build_semantic_oam(vars, events, current_tick)`, `visible_background_tiles`, `visible_hud_tiles`,
  `render(...) -> RenderedFrame(width, height, rgb, color_indices)`. Its historical implementation
  is left byte-identical.
- **Existing adapters/tools**: `adapters/headless.py` and `adapters/pygame_adapter.py` exist from
  earlier phases; the historical pygame adapter lacks fixed-step accumulation, focus-loss handling,
  a debug overlay and complete restart handling. FCEUX 2.8.1 is available at `tools/fceux/fceux64.exe`
  and driven via `-lua <script> <rom>`; historical later-phase captures use MesenCE. Phase 15 adds
  its own FCEUX Lua template/runner without altering historical scripts.

---

## 3. Actual runtime APIs used

| Purpose | Actual API / file |
|---|---|
| Load and validate Game IR | `game_ir.loader.load_game_ir(path)` |
| Load and verify extracted assets | `game_ir.systems.resources.ResourceManager(ir_data, base_dir)` |
| Create authoritative runtime | `game_ir.runtime.engine.Engine(ir_data, resources, audio_sink=...)` |
| Advance one 60 Hz tick | `Engine.step(actions: set[str]) -> TickTrace` |
| Read state | `Engine.vars` (dict of all 799 variables), `Engine.events`, `Engine.tick`, `Engine.state_hash()` |
| Input action IDs | `ir_data["input"]["actions"]` (`left`, `right`, `a`, `b`, `start`) |
| Reuse semantic rendering | `Room0Renderer(Renderer)` subclass calling inherited `scene_for`, `_layer_for`, `build_semantic_oam`, `visible_hud_tiles`, `_tile_pixel_color`, `_chr`, resource accessors and `RenderedFrame` |
| Optional approximate audio | existing `game_ir.systems.audio.WaveApproxAudioSink` (presentation-only, optional) |
| Read-only validation references | Phase 8 reference PPU/RAM/OAM/CHR dumps, FCEUX 2.8.1 captures |

No existing loader, engine, resource manager, renderer, schema or IR file was modified.

---

## 4. Technical decisions and rationale

1. **Reuse the existing `Engine` unchanged** rather than wrap or reimplement simulation. Input is
   only an action-ID set; movement/jump/collision/pickup/item use remain in the IR behavior program.
2. **New `Room0Renderer(Renderer)` subclass** instead of editing the historical renderer. This keeps
   historical files byte-identical while correcting two presentation bugs discovered during
   validation: NES sprite Y must be drawn at `OAM Y + 1`, and OAM priority requires reverse record
   order plus a source order matching reference OAM slots. The subclass reuses all semantic OAM,
   tilemap, palette and CHR logic from the existing renderer.
3. **Own fixed-step scheduler** (`FixedStepScheduler`) is the single timing owner. It calls
   `Engine.step` once per 60 Hz tick, so it does not create a second simulation clock; it complements
   the IR’s NMI/frame model rather than duplicating it. It clamps accepted frame time to 0.125 s and
   caps 8 simulation steps per update, discarding excess time to prevent catch-up bursts.
4. **Event-driven `InputAdapter`** that stores held keys, latches presses that are released between
   ticks, delivers edge-press actions (`start`) once per fresh press, ignores repeated key-down
   events, and clears all state on focus loss. It contains no game rules.
5. **Overlay reads runtime state directly** (`engine.vars/events/tick`) on every render; no shadow
   game state is maintained. The overlay is a pure function of engine state plus a display-only
   toggle flag.
6. **Restart via fresh `Engine`** guarantees exact tick-0 state (vars, events, trace, internal PPU
   queue) rather than relying on partial reset profiles; scheduler and input adapter are reset too.
7. **FCEUX capture via a dedicated Phase 15 Lua template** with explicit frame mapping
   (`frame = 899 + tick`) and case-sensitive FCEUX button names (`A`/`B` uppercase — a discovered
   FCEUX Lua API detail). Historical MesenCE scripts were untouched.
8. **Honest visual validation**: comparisons use NES colour indices, not raw screenshot RGB (FCEUX
   screenshot RGB palette differs slightly); HUD differences and missing presentation data are
   classified rather than hidden or papered over with placeholder assets.

---

## 5. New files and modules

### Application / presentation source

| File | Role |
|---|---|
| `src/game_ir/presentation/__init__.py` | Package exports |
| `src/game_ir/presentation/input_adapter.py` | Keyboard events → Game IR action IDs |
| `src/game_ir/presentation/scheduler.py` | Fixed 60 Hz accumulator scheduler with catch-up clamp |
| `src/game_ir/presentation/renderer.py` | `Room0Renderer(Renderer)` + nearest scaling helper |
| `src/game_ir/presentation/overlay.py` | Runtime debug-overlay text builder + pygame rendering |
| `src/game_ir/presentation/session.py` | `Room0Session` (IR/resources/engine/renderer/scheduler/input) |
| `src/game_ir/presentation/app.py` | `PrototypeApp` controller, pygame loop, CLI parser, error handling |
| `src/game_ir/presentation/__main__.py` | Optional `python -m game_ir.presentation` entry point |
| `runtime/run_room0_prototype.py` | Supported launcher script |

### Tools (new, additive)

| File | Role |
|---|---|
| `tools/game_ir/capture_phase15.lua.tmpl` | FCEUX 2.8.1 Lua reference capture template |
| `tools/game_ir/phase15_fceux_capture.py` | Build Lua from scenario JSON; run FCEUX; write manifest |
| `tools/game_ir/phase15_validate.py` | Mapped-state + tilemap + screenshot differential validation |
| `tools/game_ir/phase15_capture_prototype.py` | Drive real `PrototypeApp` under SDL dummy for screenshots |
| `tools/game_ir/phase15_build_evidence.py` | Discrepancy register, QGs, preservation check, artifact manifest |

### Tests

`tests/game_ir/test_phase15_input.py`, `test_phase15_scheduler.py`,
`test_phase15_renderer.py`, `test_phase15_runtime.py`, `test_phase15_app_launch.py` (37 tests).

### Deliverables under `output/semantic-model-v2/phase-15/`

- `docs/RUNTIME_INTEGRATION.md`, `docs/CONTROLS_AND_LAUNCH.md`
- `scenarios/s0_initial.json`, `s1_move_right.json`, `s2_move_left.json`, `s3_jump.json`,
  `s4_key_interaction.json`
- `evidence/fceux_reference/<scenario>/` (Lua script, manifest, `ram_frames.bin`, `states.ndjson`,
  screenshots, snapshot OAM/palette/nametable/CHR at selected ticks)
- `evidence/comparison/*.json` + `summary.json`
- `evidence/prototype_renders/<scenario>/tick_XXXX.png`
- `evidence/visual_comparison/*.png` (side-by-side prototype vs FCEUX)
- `evidence/screenshot_manifest.json`, `screenshot_manifest` hashes
- `evidence/test_results.json`, `pytest_phase15.xml`, `pytest_phase15.log`,
  `pytest_full_safe.log`
- `evidence/preservation_check.json` (9,006/9,010 exact baseline matches; 1 pre-existing `.gitignore` Git-migration difference matching Git HEAD; 3 pre-existing missing local-only Ghidra cache files; 0 Phase 15 modifications to baseline files; all protected anchors unchanged)
- `screenshots/01_initial_room0.png` … `08_restart_after_r.png`
- `discrepancy_register.json`, `discrepancy_register.md`
- `quality-gates/QG-01.json` … `QG-24.json`, `quality_gates.json`
- `artifact_manifest.json`
- this report

---

## 6. Runtime integration details

- `Room0Session` loads the IR once, constructs `ResourceManager`, `Room0Renderer`, `Engine`,
  `FixedStepScheduler(60.0)` and `InputAdapter.from_ir_input(ir["input"])`.
- `Room0Session.step(actions)` is a direct pass-through to `Engine.step(actions)` and records
  `last_actions` from the returned `TickTrace`.
- `Room0Session.advance(elapsed, action_source=...)` delegates to `scheduler.advance(...)`; for each
  fixed tick the default source samples `InputAdapter.sample_actions()` once and calls
  `Engine.step(actions)`. Tests inject deterministic callables as `action_source`.
- `Room0Session.render(...)` calls `Room0Renderer.render(engine.vars, events=engine.events,
  current_tick=engine.tick)`; it never writes to `engine.vars` or `engine.events`.
- `Room0Session.restart()` creates a new `Engine` from the same IR/resources, resets the scheduler
  accumulator/counters and clears the input adapter.
- `PrototypeApp.handle_event` handles UI keys (`Esc`, `R`, `F3`/backquote) itself and forwards all
  other key-down/up events to `session.input_adapter`; `WINDOWFOCUSLOST` calls
  `input_adapter.on_focus_lost()`.
- `PrototypeApp.update(dt)` calls `session.advance(dt)`; `PrototypeApp.render(surface)` blits the
  renderer frame with `pygame.transform.scale` (nearest-neighbour) and, when enabled, draws the
  debug overlay.

No runtime API change was required.

---

## 7. Rendering implementation

`Room0Renderer` renders the **Game IR display contract 256×224** (24 playfield rows at y=0–191,
4 HUD rows at y=192–223) with raw colour-index and RGB buffers for both pygame and PNG output.

- **Background**: `tilemap.room0` (60×24 tiles + attributes) scrolled by `scroll.left_x` (16-bit),
  pattern table 1 from `chr_room0.bin` (8192 bytes), palette `palette.room0_bg`.
- **HUD**: `tilemap.hud` (32×4) at y=192; semantic overlays replace score digits (row 3 cols 5–8,
  tile base `0xD4 + digit`) and life icons (row 3 cols 23–24, tile `0xD3`, count 2).
- **Sprites**: semantic OAM from inherited `build_semantic_oam(vars, events, current_tick)`
  (player metasprite, key/world objects, T02 objects, hidden secret star), player/object palettes
  from IR sprite palettes, transparent colour 0 skipped, clipping to canvas, sprite attribute bit 5
  (behind-BG) honoured using a background opacity mask.
- **Corrections validated against reference**: NES OAM Y displayed at **Y+1** (no 8-bit wrap);
  records composited in reverse priority order; source order key/world objects → T02/script objects
  → hidden star/groups → player, matching reference Room 0 OAM slots. At IR tick 0 the rendered
  playfield matches the Phase 8 reference PPU dump exactly: **0 / 47,104** colour-index mismatches.
- **Scaling**: integer `--scale` default 3; `pygame.transform.scale` (no smoothing) and
  `scale_rgb_nearest` produce exact pixel replication. Aspect 256×224 canvas maintained; no
  interpolation.
- **Missing data** (not substituted with placeholders): HUD mid-frame raster palette (U07), HUD row
  28/IR display crop, HUD OAM sprite overlays (U06), door-open dynamic VRAM tiles, auxiliary
  `$F4E1` objects. Details in §14/§15.

---

## 8. Input mapping

| Action | Keys | Runtime action ID / NES button | Notes |
|---|---|---|---|
| Move left | `←` | `left` / D-pad Left | held; runtime acceleration/collision |
| Move right | `→` | `right` / D-pad Right | held |
| Jump | `Z` or `Space` | `a` / NES A | held bit consumed by runtime `player_update` |
| Action / interact | `X` | `b` / NES B | held; runtime item-use animation/dispatch |
| Start | `Enter` | `start` / NES Start | edge-press action, delivered once per fresh press; not consumed by Room 0 IR |
| Restart | `R` | prototype UI | fresh Engine, scheduler reset, input cleared |
| Debug overlay | `F3` or `` ` `` | prototype UI | toggles overlay |
| Quit | `Esc` / window close | — | exits |

Verified behaviours (tests): key down/up held semantics; quick press+release between ticks delivered
to the next tick; repeated key-down does not re-trigger edge actions; two keys mapped to `a` (`Z`,
`Space`) combine; unknown keys ignored; focus loss clears held keys and pending presses; restart
clears input; missing/undeclared action bindings rejected at construction.

---

## 9. Fixed-timestep implementation

`FixedStepScheduler(hz=60.0, max_frame_time=0.125, max_steps_per_advance=8)`:

- `step_seconds = 1/60`; accumulator adds clamped elapsed wall time; whole steps are emitted only
  when accumulated time reaches one step.
- The app calls `clock.tick(60) / 1000.0` for elapsed time and passes it to `advance()`; rendering
  happens after simulation update and does not influence physics.
- Excess elapsed time beyond 0.125 s and steps beyond 8 per update are dropped and recorded in
  `dropped_seconds` (no unbounded catch-up).
- Each emitted step samples the input adapter once and calls `Engine.step(actions)` once, matching
  the IR `one tick = one 60 Hz gameplay frame` / NMI-per-tick model. There is no separate
  simulation clock.
- Determinism tested: identical action scripts produce identical state hashes; driving the same
  240-tick script via render/update chunking at 60, 120, 240 and 600 Hz produces identical final
  state hashes and snapshots.
- Restart resets scheduler accumulator, tick counts and dropped time.

---

## 10. Debug overlay details

Toggle: `F3` or backquote. Reads `engine.vars`, `engine.tick`, `engine.events` directly each render.
Example fields displayed:

- `ROOM 00/room_0 TICK 400 FRAME 145 LOAD 0(0)`
- `PLAYER world_x=161 screen=(128,56) vel_y=15(s=15) grounded=1 air=0`
- `MOVE dir_req=1 dir_act=1 accel=40 frac_x=83 mode=0 sub=0`
- `ANIM state=2 idx=2 tile=21 flip=0 input_raw=01 (L0 R1 A0)`
- `SCROLL left=31 fine=255 ring=31 map=8 bound=0 width_blocks=15`
- `INVENTORY active(b3)=9 A=[0,0,4,3] B=[0,0,0,9] T=[0,0,22,0] f2=22`
- `WORLD score=0 key_active=0 flags=FF visited=0 pickup_pending=0`
- `EVENTS t332 sound sfx12 | t332 object.picked_up ... | t0 music.start`

Overlay is translucent and drawn over the scaled window; it is disabled by default and toggleable
during gameplay. Tests verify it reflects runtime changes (`score`, tick/frame/input) and toggling
changes pixels.

---

## 11. Automated test results

**Phase 15 new tests:** `python -m pytest tests/game_ir/test_phase15_*.py -q` → **37 passed, 0 failed,
0 skipped** in 12.1 s (`evidence/pytest_phase15.xml`, `evidence/pytest_phase15.log`).

Coverage by area:

| Test file | Tests | Coverage |
|---|---:|---|
| `test_phase15_input.py` | 8 | left/right hold/release, jump/action default bindings, quick tap retention, edge-press, focus loss, repeats/multi-key, invalid bindings, IR semantics |
| `test_phase15_scheduler.py` | 6 | 60 Hz rate, fractional accumulation, long-pause clamp, reset/errors, render-frequency independence, deterministic replay |
| `test_phase15_renderer.py` | 9 | dimensions/asset loading, pixel-exact reference playfield (0/47,104), palette/RGB mapping, sprite Y+1, sprite priority, HUD tilemap vs reference nametable, HUD score/lives overlays, rendering isolation, nearest-neighbour scaling |
| `test_phase15_runtime.py` | 12 | IR v0.13.0/Room 0 init, stepping/input forwarding, left/right movement, jump trajectory/landing, action B, restart, key pickup + key use, debug overlay/toggle, app event loop/focus/restart/quit, viewport scaling/isolation, error messages, default path |
| `test_phase15_app_launch.py` | 2 | runnable launcher smoke (SDL dummy, 3 frames, screenshot 768×672), missing-IR exit code/message |

**Safe historical regression** (full `tests/`, excluding two historical tests that directly rewrite
project files — `test_phase13a_knowledge.py::test_validator_tool_passes` and
`::test_deterministic_rebuild`; no historical tests or baselines edited):

- **510 tests collected, 490 passed, 20 failed** (`evidence/pytest_full_safe.log`,
  `evidence/test_results.json`).
- All 20 failures are pre-existing historical incompatibilities of the target Git-layout tree:
  - 6 missing local-only Ghidra cache files referenced by preservation baselines;
  - 2 historical schema-$id tests hardcoding 0.12.0 instead of v0.13.0;
  - 4 Phase 13A preservation tests with obsolete pre-v0.13 hashes/additivity whitelist;
  - 2 Phase 14 preservation tests requiring absence of `.git` / obsolete Phase 14 additive whitelist;
  - 6 local-cache-dependent Phase 7 / CHR-RAM timeline pipeline tests.
- Three historical no-ROM/no-emulator source guards initially flagged new Phase 15 docstring/window
  strings; those strings were removed from `src/game_ir/presentation/*.py` and the guards now pass.
  **No new Phase 15 regression failures remain.**

---

## 12. FCEUX comparison results

**Setup:** FCEUX 2.8.1 (`tools/fceux/fceux64.exe`), natural boot input only (`Start` frames 620–623,
820–823), no RAM/state injection. FCEUX frame **899** is Game IR tick 0; tick `t` inputs are applied
on FCEUX frame `899 + t`. FCEUX `joypad.set` requires uppercase `A`/`B` (lowercase `start/left/right`
work). Captures are under `evidence/fceux_reference/<scenario_id>/` with manifests and SHA-256s.

**State comparison method:** all 757 mapped state variables were compared every tick against FCEUX
per-frame 2 KB RAM dumps (direct 8-bit variables and 16-bit low/high pairs; score compared through
its four BCD digit tiles `$03E2-$03E5`). Any mismatch not in a documented timing/presentation class
would be reported as mandatory. The frame counter offset was verified on every tick:
`FCEUX $48 == (IR frame + 4) & 0xFF`.

### Scenario results

| Scenario | Input sequence & frames | Expected reference behavior | Prototype behavior | Result | Discrepancies |
|---|---|---|---|---|---|
| **S0 initial** (`s0_initial`) | 0 ticks (FCEUX frame 899) | Room 0 initial state, player `world_x=160, screen_x=128, screen_y=176`, scroll 32, key active, score 0 | Identical mapped state; playfield render pixel-exact vs reference PPU dump and FCEUX | **PASS** — 757 mapped vars, 0 mandatory; 7 classified cells (frame + 6 audio ch0) | HUD 6,003/8,192 px differ (U07/U06/row28); playfield 0/47,104 |
| **S1 move right** (`s1_move_right`) | Hold Right ticks 1–60 (FCEUX frames 900–959, 61 captured frames incl. tick 0) | Player accelerates/moves right, camera scrolls | Final `world_x=251, screen_x=128, scroll.left_x=121`, animation state 2; all 757 vars match every tick | **PASS** — 0 mandatory; 469 classified cells | Playfield 0/47,104 at ticks 0,30,60; HUD palette difference; frame/audio/RNG classified |
| **S2 move left** (`s2_move_left`) | Hold Left ticks 1–60 (61 frames) | Player moves left, camera clamps at 0, decelerates after 60 | Final `world_x=68, screen_x=70, scroll.left_x=0`, animation state 1; all mapped vars match | **PASS** — 0 mandatory; 469 classified cells | Playfield 0/47,104 at ticks 0,30,60; HUD palette difference; frame/audio/RNG classified |
| **S3 jump** (`s3_jump`) | Press A ticks 1–3, idle through tick 45 (46 frames) | Jump triggered from idle; rise, apex, fall, land and recover | Airborne tick **1**, apex tick **15** `screen_y=140`, landing tick **36** (`grounded=1`), state 0 at tick 40; matches FCEUX trajectory exactly | **PASS** — 0 mandatory; 355 classified cells; trajectory equality true | Playfield 0/47,104 at ticks 0,1,8,15,25,40; **tick 35**: 184 px player idle-composite frame difference classified timing (IR frame 36 vs FCEUX `$48` 40, both gameplay state identical); HUD palette difference |
| **S4 key interaction** (`s4_key_interaction`) | Natural-input prefix from Phase 14 D1 windows 1–600 (11 windows: right, jump-right, jump-left, left, A, left, jump-left, left, B, right, B; 601 frames) | Walk/climb to key at world (100,40), pick up key, use it at door; score +2, visited flag, inventory changes, still Room 0 at tick 600 | Pickup at tick **332** (`object.picked_up record 9`, `queue.a0=4, queue.b0=9`, SFX 12), key enters `queue.b3=9` at tick **403**, key use at tick **576** (`item.used` `door_transition_handler`, score `0002`, `progress.visited_flag0=1`, queue cleared); matches FCEUX at every tick | **PASS** — 454,957 mapped cells, **0 mandatory**; 4,361 classified cells (frame/audio/RNG/ambient); score digits 601/601 match; background & static HUD tilemaps 0 mismatches at snapshots | Playfield 0/47,104 at ticks 0,331,332,400; **ticks 576/600**: 754/812 px classified — 148/138 px auxiliary `$F4E1` objects out-of-scope + 606/674 px door-open VRAM stream missing; HUD palette difference; FCEUX OAM extra 17 (HUD sprites+slot0) and 21 (+4 `$F4E1`) with 0 IR records missing |

Additional validation evidence:

- **Tilemap snapshots** at ticks 0, 15, 40, 60, 332, 576: background tiles+attributes match FCEUX
  nametable dumps **0 mismatches** (all 24×32 tiles); static HUD tile rows 25–27 + attributes match
  **0 mismatches**; dynamic score cell at tick 576 differs in FCEUX PPU nametable read by one frame
  while FCEUX RAM score digits match IR (classified D15-10).
- **OAM snapshots**: every IR semantic OAM record appears in FCEUX OAM at tick 0/15/40/60/332/576
  (`ir_records_not_in_fceux=0`); FCEUX extras are classified HUD OAM sprites/overlay (U06) and
  `$F4E1` auxiliary objects.
- **Visual comparison** uses NES colour indices mapped from FCEUX screenshots (RGB palette offset
  documented, D15-09). Aligned playfield comparison maps prototype canvas rows 8–191 to FCEUX
  screenshot rows 0–183 (PPU scanlines 8–191); HUD comparison maps prototype rows 192–223 to FCEUX
  rows 184–215 (PPU HUD rows 24–27). FCEUX HUD row 28 (rows 216–223) has no IR counterpart.

Full machine-readable results: `evidence/comparison/summary.json` and per-scenario JSON files.

---

## 13. Screenshots and locations

Prototype screenshots are generated by driving the real `PrototypeApp` event/update/render loop
(pygame SDL dummy video driver, 3× nearest-neighbour 768×672):
`evidence/screenshot_manifest.json` records tick, overlay state, state SHA-256 and PNG SHA-256.

| File (under `screenshots/`) | Contents |
|---|---|
| `01_initial_room0.png` | Initial Room 0, tick 0, overlay off |
| `02_initial_debug_overlay.png` | Initial Room 0, overlay on |
| `03_move_right_tick060.png` | After holding Right 60 ticks |
| `04_jump_apex_tick015.png` | Jump apex tick 15 (`screen_y=140`) |
| `05_key_pickup_tick0332.png` | Key pickup tick 332 (`object.picked_up`) |
| `06_key_inventory_tick0400.png` | Key in active inventory slot (`queue.b3=9`), overlay on |
| `07_key_used_score_tick0576.png` | Key used at door: `item.used`, score `0002`, visited flag, overlay on |
| `08_restart_after_r.png` | After pressing `R` at tick 400: back to tick 0 with overlay on |

Additional evidence images:

- `evidence/visual_comparison/s0_initial_prototype_vs_fceux.png`
- `evidence/visual_comparison/s3_jump_tick15_prototype_vs_fceux.png`
- `evidence/visual_comparison/s4_key_interaction_tick0576_prototype_vs_fceux.png`
- `evidence/launch_smoke_window.png` (actual pygame window run, 10 frames, `--debug`)
- `evidence/prototype_renders/<scenario>/tick_XXXX.png` (1× renderer frames at all screenshot ticks)
- `evidence/fceux_reference/<scenario>/shot_XXXX.png` (FCEUX reference screenshots)

---

## 14. Discrepancy register

Full machine-readable and Markdown versions: `discrepancy_register.json`, `discrepancy_register.md`
(13 entries). Summary:

| ID | Classification | Status | Summary |
|---|---|---|---|
| D15-01 | RENDERER_IMPLEMENTATION_BUG | FIXED | Historical renderer omitted NES sprite Y+1; fixed in `Room0Renderer` |
| D15-02 | RENDERER_IMPLEMENTATION_BUG | FIXED | Historical sprite priority order differed from reference OAM slots; fixed |
| D15-03 | MISSING_RECONSTRUCTION_DATA | DOCUMENTED | HUD mid-frame raster palette writes (U07) not reconstructed → HUD colours differ (~6,003/8,192 px) |
| D15-04 | MISSING_DATA / DISPLAY_FRAMING | DOCUMENTED | IR HUD 32×4 & 24+4 canvas vs FCEUX visible 23 playfield + 5 HUD rows; HUD row 28 absent |
| D15-05 | MISSING_RECONSTRUCTION_DATA | DOCUMENTED | HUD OAM sprite overlays / slot-0 marker (U06) omitted (FCEUX extra OAM 17 or 21, IR missing 0) |
| D15-06 | TIMING / EMULATOR_CAPTURE | CLASSIFIED | FCEUX `$48` = IR frame +4; audio ch0, RNG/ambient periodic fields and jump tick 35 idle-composite subframe differ; gameplay identical |
| D15-07 | MISSING_RECONSTRUCTION_DATA | DOCUMENTED | Door-open dynamic VRAM tile/attribute stream not reconstructed (606/674 px at ticks 576/600) |
| D15-08 | MISSING_DATA / OUT_OF_SCOPE | DOCUMENTED | Auxiliary `$F4E1` objects at world x=408/440 not modeled (148/138 px) |
| D15-09 | EMULATOR_CAPTURE | CLASSIFIED | FCEUX screenshot RGB palette slightly differs from palette file; comparisons use NES colour indices |
| D15-10 | EMULATOR_CAPTURE / TIMING | CLASSIFIED | FCEUX physical nametable HUD row 24 transient markers and 1-frame score/lives VRAM lag |
| D15-11 | TOOLING_FINDING | HANDLED | FCEUX `joypad.set` requires uppercase `A`/`B`; Phase 15 template maps explicitly; historical scripts untouched |
| D15-12 | OUT_OF_SCOPE | DOCUMENTED | APU waveform synthesis/audio equivalence not implemented (U05); optional approximate SFX9 cue |
| D15-13 | OUT_OF_SCOPE | UNCHANGED | Other Game IR v0.13.0 limitations (death/respawn/title, Room 0x2F lift, unmodeled handlers) |

---

## 15. Known limitations

**Implemented and validated**
- Game IR v0.13.0 loading, Room 0 initialization, fixed 60 Hz simulation, input adapter (incl.
  focus loss and quick taps), left/right movement, jump/landing, action B input, key pickup, key use
  state/score/visited flag, restart, debug overlay toggle, deterministic rendering isolation,
  near-nearest-neighbour scaling, runnable launcher and error messages.
- Playfield rendering pixel-exact against reference PPU dump at tick 0 and FCEUX at 17/20 checkpoints;
  background tilemaps and static HUD rows 25–27/attributes match FCEUX nametable captures.

**Implemented but partially validated**
- HUD rendering: tile data/overlays work (score/lives correct), but HUD colours do not match the
  original mid-frame raster palette, HUD row 28 is absent, and HUD OAM overlay sprites are omitted.
- Interaction post-effect visuals: key disappears and state/score/inventory/flag change, but the
  original open-door VRAM tiles and auxiliary `$F4E1` objects are not drawn.
- Real pygame window launch was smoke-tested for 10 frames (`evidence/launch_smoke_window.png`);
  interactive manual play was exercised through automated synthetic keyboard events under SDL dummy,
  not by a human session.
- Optional approximate audio sink is inherited from the existing adapter and not audio-validated;
  `--no-audio` disables it.

**Not implemented (out of scope)**
- Complete game implementation / all-room rendering & traversal.
- Title/menu/new-game progression, full death/respawn/game-over flow.
- Full audio/APU waveform synthesis.
- Rewriting Game IR or runtime architecture; missing item-use handlers; Room 0x2F lift; all
  historical limitations listed in the IR unresolved registry.

**Blocked by missing reconstruction data**
- HUD mid-frame raster palette values (U07) and HUD row 28 tile/attribute data.
- HUD OAM sprite overlay generation ($F2CD/$F328, U06).
- Full door-open dynamic nametable/VRAM update stream (IR only emits partial
  `ppu.tile_update_enqueued` events).
- Auxiliary `$F4E1` metered objects (declared out of scope in `room_0`).

---

## 16. Quality Gate results

Generated under `quality-gates/QG-01.json` … `QG-24.json` and `quality-gates/quality_gates.json`:
**22 PASS, 2 PARTIAL, 0 BLOCKED, 0 FAIL**.

| ID | Gate | Status | Notes |
|---|---|---|---|
| QG-01 | Architecture discovery | PASS | `docs/RUNTIME_INTEGRATION.md` |
| QG-02 | Game IR integrity | PASS | v0.13.0 hash unchanged |
| QG-03 | Historical integrity | PASS | 9,006/9,010 baseline files unchanged; 0 modified by Phase 15; 1 pre-existing `.gitignore` Git-migration diff + 3 pre-existing missing local cache files; protected anchors unchanged |
| QG-04 | Room 0 loading | PASS | Session/test + initial state |
| QG-05 | Static rendering | PASS | Extracted assets + screenshots |
| QG-06 | Visual fidelity | **PARTIAL** | Playfield exact; HUD palette/row28/HUD OAM and interaction VRAM/`$F4E1` missing data documented (D15-03…08) |
| QG-07 | Runtime integration | PASS | Read-only renderer from authoritative state |
| QG-08 | Input integration | PASS | Keyboard → actions → `Engine.step` |
| QG-09 | Movement | PASS | Left/right FCEUX match every tick |
| QG-10 | Jump | PASS | FCEUX trajectory match (airborne 1, apex 15 y140, land 36) |
| QG-11 | Interaction | PASS | Key pickup/key use state+timing match; visual post-effect caveat under QG-06 |
| QG-12 | Fixed timestep | PASS | 60 Hz scheduler + NMI single-step documentation |
| QG-13 | Determinism | PASS | Same input/frequency tests |
| QG-14 | Rendering isolation | PASS | No state mutation by rendering |
| QG-15 | Debug overlay | PASS | Toggleable, runtime-sourced, screenshots |
| QG-16 | Restart | PASS | Fresh Engine + scheduler/input reset |
| QG-17 | FCEUX comparison | PASS | 5 scenarios, 0 mandatory mismatches, classified differences |
| QG-18 | Automated tests | PASS | 37/37 new tests pass |
| QG-19 | Regression | **PARTIAL** | 490 pass / 20 pre-existing historical failures; 0 new; 2 file-rewriting tests deselected |
| QG-20 | Runnable application | PASS | Real window smoke + SDL dummy CLI test |
| QG-21 | Documentation | PASS | Runtime + controls/launch docs |
| QG-22 | Evidence | PASS | Screenshots, FCEUX captures, comparison JSON, discrepancy register |
| QG-23 | Scope control | PASS | Room 0 only; additive files; no historical rewrite |
| QG-24 | Final report | PASS | This report |

---

## 17. Launch instructions

From `C:\Leonov\ROM-Inspector-git`:

```powershell
python runtime/run_room0_prototype.py
python runtime/run_room0_prototype.py --debug --scale 3
python runtime/run_room0_prototype.py --game-ir <path-to-game_ir.json>
python runtime/run_room0_prototype.py --no-audio --max-frames 10 --screenshot out.png
python runtime/run_room0_prototype.py --help
```

Default keyboard mapping: `←`/`→` move, `Z` or `Space` jump (NES A), `X` action/interact (NES B),
`Enter` start (edge-press), `R` restart, `F3` or `` ` `` toggle debug overlay, `Esc` quit. Full
instructions and error messages: `docs/CONTROLS_AND_LAUNCH.md`.

Verification command results:
- Real pygame window smoke: `--max-frames 10 --no-audio --debug` exited 0, wrote
  `evidence/launch_smoke_window.png` (10 rendered frames, 14 fixed simulation ticks — demonstrates
  decoupled render/simulation timing).
- SDL dummy CLI smoke test (`tests/game_ir/test_phase15_app_launch.py`) passes: 3 frames, overlay
  visible, 768×672 screenshot.
- Missing `--game-ir` exits code 2 with `error: Game IR file not found: ...`.

---

## 18. Recommended next reconstruction steps

1. **HUD presentation data**: extract the HUD mid-frame raster palette writes ($811D–$8171) and the
   fifth HUD row 28 (tile + attribute row) plus HUD OAM overlay generation ($F2CD/$F328) in a future
   Game IR version; keep v0.13.0 immutable and validate with the existing Phase 15 visual/frame
   comparison harness.
2. **Door-open VRAM stream**: reconstruct the full 12-tile + attribute nametable update stream
   triggered by the Room 0 door handler (IR currently emits partial `ppu.tile_update_enqueued`
   events); extend the presentation renderer to apply reconstructed queued tile updates from the
   runtime stream.
3. **Auxiliary `$F4E1` objects**: model or explicitly render the two Room 0 auxiliary objects at
   world x=408/440 if they are to appear in the vertical slice.
4. **Audio**: implement APU waveform synthesis/validation separately; keep the existing semantic
   sound events and optional presentation sink separate.
5. **FCEUX alignment**: consider a documented offset option in the Phase 15 capture harness or a
   frame-phase-independent render comparison for idle-composite subframes; the current +4 frame
   counter difference is classified and gameplay-neutral.
6. **Broader presentation slice**: extend the same `Room0Session`/`FixedStepScheduler`/input
   architecture to additional reconstructed scenes while keeping the Game IR authoritative; add
   human play-test recordings and additional interaction scenarios (e.g., Room 0 key-door transition
   into Room 0x0E, already handled by runtime state).
7. **Overlay ergonomics**: optional scrolling/full event log and per-scene debug panels once more
   scenes are exposed; Phase 15 intentionally keeps the Room 0 overlay minimal and toggleable.

---

## Appendix A — Reproducing Phase 15 evidence

```powershell
# 1. Run Phase 15 tests
python -m pytest tests/game_ir/test_phase15_*.py -q

# 2. Capture FCEUX references (for each scenario; example)
python tools/game_ir/phase15_fceux_capture.py `
  --scenario output/semantic-model-v2/phase-15/scenarios/s4_key_interaction.json `
  --out output/semantic-model-v2/phase-15/evidence/fceux_reference/s4_key_interaction

# 3. Validate prototype vs FCEUX (state + tilemap + screenshots)
python tools/game_ir/phase15_validate.py

# 4. Capture prototype app screenshots / composites
python tools/game_ir/phase15_capture_prototype.py

# 5. Rebuild discrepancy register, QGs, preservation check and artifact manifest
python tools/game_ir/phase15_build_evidence.py
```

All validation reads the ROM and FCEUX only as reference evidence; the runtime package
(`src/game_ir/presentation/` + `runtime/run_room0_prototype.py`) never imports ROM-inspector,
FCEUX or emulator code, and runs without the ROM.
