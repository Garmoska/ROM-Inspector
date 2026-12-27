# Phase 15 — Runtime Integration Documentation

This document records the actual runtime architecture discovered in the repository and how the
Phase 15 interactive Room 0 prototype integrates with it. No game rules were reimplemented.

## 1. Architecture discovered (QG-01)

### 1.1 Game IR document and loader

- **Current Game IR**: `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`
  - `ir_version`: `0.13.0` (immutable; SHA-256 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`)
  - 799 state variables; 8 scenes (`room_0`, `room_0e`, `room_13`, `room_15`, `room_11`, `room_2d`,
    `room_2e`, `room_2f`); 71 tables; 32 item-use handler descriptors; 121 metasprite descriptors;
    5 reset profiles.
  - Room 0 scene: `room_id = 0`, display `256×224` (`playfield_height=192`, `hud_top=192`),
    `camera.initial_left_x = 32`, `width_tiles = 60`, `height_tiles = 24`.
  - Initial IR state is the documented original Room 0 interactive state corresponding to the
    reference capture at frame 899 (player `world_x=160`, `screen_x=128`, `screen_y=176`,
    `scroll.left_x=32`, `frame=1`, `anim_state=0`, `t13.record_09_active=40`, `score=0`).
- **Loader API** (`src/game_ir/loader/__init__.py`):
  - `load_game_ir(path, validate=True) -> GameIrDocument` (dataclass with `.path`, `.data`,
    `.schema_valid`); validates JSON schema and semantic references.
  - `load_scenario(path)`, `scenario_actions_by_tick(scenario)` (used by historical phases; Phase 15
    scenarios use a small Phase 15 format read by its own tooling).
  - Error types in `src/game_ir/errors.py`: `GameIrError`, `GameIrValidationError`,
    `GameIrResourceError`, `GameIrRuntimeError`.
- **Resource manager** (`src/game_ir/systems/resources.py`):
  - `ResourceManager(ir_data, base_dir)` loads/verifies all files relative to the Game IR directory
    (`project.asset_base_dir = "."` → `output/semantic-model-v2/phase-14/vertical_slice/assets/`),
    verifying recorded SHA-256/size; exposes `file_bytes`, `palette_colors`, `presentation_rgb`,
    `tilemap`, `collision_map`, `metasprite`, `animation_script`, `table_values`, `audio_descriptor`.
  - Missing files raise `GameIrResourceError("missing resource file: ...")`.

### 1.2 Existing simulation runtime (`src/game_ir/runtime/engine.py`)

- `Engine(ir_data, resources, *, audio_sink=None)` initialises all 799 variables from IR `init`
  values, sets `tick = 0`, `scene = ir_data["scenes"][0]` (`room_0`), and emits the initial
  `music.start` event at tick 0.
- **Input representation** (IR `input` block): action IDs `left`, `right`, `a` (NES A / jump, bit 7),
  `b` (NES B / action-use, bit 6), `start` (NES Start, edge-press, bit 4). `Engine.step(actions)`
  takes an iterable of action IDs; `sample_input` maps them to `input_raw`. Gameplay logic in
  `player_update` reads `input_raw` bits (A=0x80, B=0x40, Left=0x02, Right=0x01).
- **Simulation stepping API**: `Engine.step(actions=None) -> TickTrace`.
  - Increments `engine.tick`; executes `behaviors.tick` once; returns
    `TickTrace(tick, input_actions, input_raw, state, events, state_sha256)`.
  - Mutates only the engine's own state (`engine.vars`, `engine.events`, `engine.trace`, `tick`).
  - `Engine.state()`, `Engine.vars`, `Engine.events`, `Engine.tick`, `Engine.state_hash()` expose
    authoritative state. `Engine.restart` does not exist; Phase 15 restart constructs a fresh
    `Engine` from the same immutable IR/resources.
  - `Engine.apply_reset_profile(name)` exists for declared reset profiles, but Phase 15 restart uses
    a fresh `Engine` because `reset.cold_reset` does not cover every historical artefact of a long
    run (e.g., PPU queue/trace/events); fresh construction guarantees exact tick-0 state.
- **Frame / NMI clock model**: IR `project.timing = {fps: 60, mode: "fixed_step_one_frame_per_tick"}`.
  One `Engine.step` is one 60 Hz gameplay frame; the IR already models NMI-equivalent work
  (`nmi_tick`, meter tick, song countdown, `frame` increment) inside that step. There is no separate
  wall-clock simulation in the IR.

### 1.3 Existing rendering system (`src/game_ir/systems/render.py`)

- `Renderer(ir_data, resources)` resolves scenes/layers/tilemaps/palettes/CHR, builds semantic OAM
  from runtime state (`build_semantic_oam(vars, events, current_tick)`), exposes
  `visible_background_tiles(vars)`, `visible_hud_tiles(vars)`, and `render(vars, events,
  current_tick) -> RenderedFrame(width, height, rgb bytes, color_indices bytes)`.
- Layer configuration for Room 0: background `tilemap.room0` 60×24, `chr.room0` 8192-byte CHR-RAM
  image, `palette.room0_bg`, pattern table 1, camera follow; HUD `tilemap.hud` 32×4 at `y=192`,
  same tileset/palette; overlays: score digits (row 3 cols 5–8, tile base 212) and life icons
  (row 3 col 23, tile 211, count 2). Sprite sources include `sprite.player` metasprite,
  `sprite.world_object_key`, Room 0 T02 script objects (`h2p11`, `h3p11`) and
  `sprite.hidden_secret_star`; presentation RGB table `presentation.nes_rgb_fceux` (64 colours).
- Historical `Renderer` was left byte-identical (historical integrity). Phase 15 adds a subclass
  `Room0Renderer(Renderer)` that reuses its semantic OAM/tilemap/palette/CHR logic and overrides
  only pixel composition to correct sprite Y and OAM priority (see §4).

### 1.4 Existing adapters, tests and emulator tooling

- `src/game_ir/adapters/headless.py` and `pygame_adapter.py` exist from earlier phases; the Phase 15
  app does not replace them. The historical `pygame_adapter` had no fixed-step accumulator,
  debug overlay, focus-loss handling, or restart after input release; Phase 15 provides a dedicated
  presentation package instead.
- Existing FCEUX tooling: `tools/fceux/fceux64.exe` (2.8.1), run with `-lua <script> <rom>` and
  `gui.savescreenshotas`; historical capture scripts in `tools/game_ir/` are MesenCE-oriented for
  later phases. Phase 15 adds a dedicated FCEUX 2.8.1 Lua template/runner
  (`tools/game_ir/capture_phase15.lua.tmpl`, `tools/game_ir/phase15_fceux_capture.py`).
- Existing reference captures under `output/semantic-model-v2/phase-8/verification/reference/`
  (MesenCE frame 899 PPU/RAM/OAM/CHR dumps) are used as read-only validation evidence.

## 2. Phase 15 module structure

```text
runtime/run_room0_prototype.py            CLI launcher (adds src/ to sys.path, calls app.main)
src/game_ir/presentation/
  input_adapter.py    keyboard events -> Game IR action IDs (held/edge-press, tap retention, focus loss)
  scheduler.py        FixedStepScheduler: 60 Hz accumulator, catch-up clamp, no second clock
  renderer.py         Room0Renderer(Renderer): read-only frame composition + sprite Y/priority fixes
  overlay.py          build_debug_lines(engine) + pygame translucent overlay renderer
  session.py          Room0Session: loads IR/resources, owns Engine + Renderer + Scheduler + InputAdapter
  app.py              PrototypeApp event/update/render controller + pygame window loop + CLI
  __init__.py         package exports
  __main__.py         optional python -m entry point
tools/game_ir/
  capture_phase15.lua.tmpl        FCEUX 2.8.1 Lua capture template
  phase15_fceux_capture.py        builds Lua from scenario JSON and runs FCEUX
  phase15_validate.py             mapped-state + tilemap + screenshot differential validation
  phase15_capture_prototype.py    drives real PrototypeApp under SDL dummy for screenshots
tests/game_ir/test_phase15_*.py   automated tests
output/semantic-model-v2/phase-15/ scenarios, docs, evidence, screenshots, QGs, report
```

## 3. Data flow (required logical separation)

```text
PyGame KEYDOWN/KEYUP/WINDOWFOCUSLOST
        │  (app.py translates event objects; UI keys R/F3/`/Esc handled by app)
        ▼
InputAdapter (key code -> action id; held set; pending press latch; edge_press semantics)
        │  sample_actions() once per simulation tick
        ▼
FixedStepScheduler (60 Hz accumulator, clamped elapsed, max 8 steps/update)
        │  step_callback per fixed tick
        ▼
Room0Session.step(actions) -> existing Game IR Engine.step(actions)
        │  authoritative engine.vars / engine.events / engine.tick
        ├─────────────────────────────┐
        ▼                             ▼
Room0Renderer.render(engine.vars)   build_debug_lines(engine) -> Debug overlay
        │
        ▼
pygame Surface (nearest-neighbour integer scale) -> desktop window
```

The renderer and overlay never write to engine state. Input contains no movement, collision, jump or
interaction logic; it only produces the action IDs the existing runtime expects.

## 4. Renderer integration details

`Room0Renderer` inherits `game_ir.systems.render.Renderer` and reuses:

- `scene_for`, `_layer_for`, `_left_edge`, `_attr_palette`, `_tile_pixel_color`, `_chr`,
  `build_semantic_oam(events, current_tick)` (all existing semantic rules for objects, metasprites,
  script objects, T02 handlers, visibility, scroll/ring logic and hidden secrets),
- `visible_hud_tiles` (semantic score/lives overlays),
- resource loading/palette tables and `RenderedFrame`.

It overrides only the composition loop with these presentation corrections:

1. **NES sprite Y**: OAM byte Y is displayed at `Y + 1` (no 8-bit wrap; `Y >= $EF` stays off-screen).
   The historical renderer drew raw OAM Y and was one pixel high for every sprite.
2. **OAM priority**: records within a source are composited in reverse order, and sprite sources are
   drawn lowest-priority first (`world_object_quad`/`static_quad` → T02/script objects →
   `hidden_secret_sprite`/other groups → player `metasprite`). This reproduces the reference Room 0
   OAM slot order (player slots 18–27 highest among reconstructed sprites, hidden star 28, T02
   29–32, key 33–36).
3. **Sprite attribute bit 5 (behind-background)**: tracked with an opacity mask built while drawing
   background/HUD tiles; sprite pixels behind opaque BG are skipped. Room 0 playfield sprites do
   not use bit 5; HUD OAM sprites that do are not reconstructed (U06).

**Verified exact**: at IR tick 0, `Room0Renderer` playfield rows 0–191 match the Phase 8 reference
PPU dump (`chr_0899`, `ntppu_0899`, `pal_0899`, `oam_0899`) with **0 / 47,104** colour-index
mismatches. In FCEUX comparisons, aligned playfield screenshots match **0 / 47,104** pixels at 17 of
20 checkpoints; the three exceptions are classified (see discrepancy register).

Known presentation gaps not worked around:
- HUD is drawn with the static room palette; FCEUX HUD uses mid-frame raster palette writes (U07).
- IR HUD tilemap is 32×4 rows; FCEUX visible frame has five HUD rows (row 28 absent) and its default
  256×224 screenshot crops PPU scanlines 8–231, while the IR display contract is 24 playfield rows
  + 4 HUD rows (see D15-04).
- HUD OAM overlay sprites are omitted (U06).
- Door-open dynamic VRAM tiles and the auxiliary `$F4E1` objects are not reconstructed (D15-07/08).

## 5. Fixed-step scheduler and NMI model

`FixedStepScheduler` (`src/game_ir/presentation/scheduler.py`):

- default `hz = 60.0` → `step_seconds = 1/60`;
- accumulates elapsed wall-clock seconds passed by the app (`clock.tick(60) / 1000.0`);
- emits whole ticks only when the accumulator reaches `step_seconds`;
- clamps a single update’s accepted elapsed time to `max_frame_time = 0.125 s` and caps
  `max_steps_per_advance = 8`; excess time is discarded into `dropped_seconds` (no unbounded
  catch-up after a pause);
- invokes the session step callback once per tick; the callback samples `InputAdapter` once and
  calls `Engine.step(actions)` exactly once. This matches the IR’s `one tick = one 60 Hz gameplay
  frame` NMI model; there is no second simulation clock or wall-clock-dependent physics;
- rendering runs after `advance()` in the app loop at whatever rate the renderer achieves; serveral
  render frames may occur between ticks or several ticks per render frame when rendering is slower
  than 60 Hz, with identical per-tick results for identical input sequences (tested at 60/120/240/600
  Hz update chunking).

Input adapter guarantees: press and release events are processed between ticks; a press followed by
release before the next tick is latched for one tick; held keys are sampled each tick; edge-press
actions (`start`) are delivered once per fresh press; `WINDOWFOCUSLOST` clears all held keys and
pending presses. `R` restart constructs a fresh `Engine`, resets scheduler/accumulator, clears the
input adapter, and leaves the loaded IR/resources/renderer intact.

## 6. Error handling

- Missing Game IR path: `GameIrValidationError` → CLI prints `error: Game IR file not found: <path>`
  and exits with code 2 without opening a window.
- Missing/corrupt asset or hash mismatch: `GameIrResourceError` from `ResourceManager` → CLI prints
  the resource error and exits 2.
- Missing pygame: `RuntimeError` with an installation hint (target environment already provides
  pygame 2.6.1).
- No absolute paths are hardcoded; defaults resolve from the repository root relative to the source
  file (`src/game_ir/presentation/app.py` → `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`).
  Assets resolve relative to the loaded Game IR path.
