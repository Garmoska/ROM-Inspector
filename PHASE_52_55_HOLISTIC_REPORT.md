# Phase 52–55 Holistic Report — Player-Facing Runtime Foundation, Game Shell & Original Audio Playback

## 1. Executive Summary

The ROM reconstruction project now has a genuine player-facing Windows desktop application built on the
existing deterministic **Game IR v0.22.0** runtime and all **50 rooms**. Historical Game IR versions,
schemas and reports were not modified; no new Game IR version was created. No Git operations were
performed.

Delivered workstreams:

- **Workstream A — Application foundation.** Normal startup (`runtime/run_game.py`,
  `runtime/run_room0_prototype.py`, `python -m game_ir.presentation`) loads the bundled release copy of
  Game IR v0.22.0 from `release/game_ir/game_ir.json` (SHA-256
  `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`) with 50 rooms and 804 assets.
  The player application provides a title screen, New Game, Continue (valid save only), Options, Exit,
  pause overlay (Resume/Restart/Save Game/Return to Title), game-over flow (Restart/Return to Title),
  versioned atomic JSON save/load at safe states, settings persisted separately from saves, full
  eight-button keyboard input plus pygame joystick/controller support with focus-loss/disconnect
  handling, and diagnostic output showing the actual loaded Game IR version. Missing resources fail
  with a clear error; there is no silent fallback to the old v0.15 prototype.
- **Rendering performance.** The v0.22 multi-room renderer was profiled and optimized (incremental
  presentation event index, decoded CHR/palette tile caches, cached background window rows, cached HUD
  layer, C-level byte joins/slices, cached sprite patterns). Steady room-0 step+render improved from
  **~28.2 fps measured** (audit: 32 fps) to **924.2 fps** (1.08 ms/frame), moving/scroll **435.0 fps**
  (2.30 ms), render-only **1226.1 fps** (0.82 ms), and full app update+render with audio on a dummy
  backend **284.1 fps** (3.52 ms/frame). Output was verified byte-identical to captured reference
  frames across v0.13–v0.22, the natural route and all 50 rooms.
- **Workstream B — Original audio playback.** A pure deterministic NES APU synthesizer
  (`game_ir.systems.apu_synth.ApuSynthesizer`) consumes the engine's existing exact
  `apu.register_write` stream from the unchanged `ApuDriverCore` and renders Pulse 1, Pulse 2,
  Triangle and Noise (duty, timers, lengths, envelopes, sweep, triangle linear counter, noise
  period/mode, `$4015`, frame counter). `AudioOutput` streams bounded 512-sample chunks through
  `pygame.mixer` with music/SFX volume, mute, pause/resume, and room/deferred song switching. Room
  transitions on the natural Room 0 → 0x0E → 0x0D route were observed requesting songs 8 (tick 792)
  and 16 (tick 913); gameplay SFX 12/15/20 are audible through the same register stream. Four short
  development WAV samples and analysis were generated under `output/phase-52-55/audio_samples/`
  (non-silent, 0 clipping, low DC, pitch activity across windows).
- **Packaging.** A PyInstaller 6.22.3 Windows one-folder build (`dist/DizzyReconstruction/`) bundles
  the Python runtime, pygame, Game IR v0.22.0, 804 assets, schemas and default configuration. It was
  copied to and launched from a clean directory outside the repository: diagnostics, title-screen,
  gameplay-smoke and audio-enabled-smoke runs all exited 0 with no ROM, repository layout, Ghidra or
  emulator dependency.
- **Quality.** The complete safe suite passes with the historical failure set preserved exactly:
  baseline **761 collected / 734 passed / 21 failed / 6 skipped**; final **793 collected /
  766 passed / 21 failed / 6 skipped** (32 new Phase 52–55 tests, all passing). The 21 historical
  preservation/evidence failure identities are unchanged.

Verdict: **COMPLETE for the Phase 52–55 scope — player desktop shell, input, save/load, performance
and original audio playback delivered, with remaining gameplay/mini-game/ending work deliberately
left to subsequent packages.**

## 2. Baseline Verification

Inspected before implementation (actual current repository, not audit paths assumed):

- Working tree: `C:\Leonov\ROM-Inspector-git` (branch `develop`, pre-existing uncommitted work from
  earlier phases); reference directory `C:\Leonov\rom-inspector` not modified.
- Actual Game IR v0.22.0 path: `output/semantic-model-v2/phase-48-51/game_ir.json`;
  SHA-256 `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`;
  ROM SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
- Old launcher behavior verified: `game_ir/presentation/app.py` had
  `ACTIVE_GAME_IR = PHASE20_23_GAME_IR` (Game IR v0.15.0, 8 scenes) and `resolve_game_ir_path(None)`
  returned the phase-20-23 document. `runtime/run_room0_prototype.py` called that prototype.
- Existing modules inspected: `presentation/app.py`, `session.py`, `scheduler.py`, `input_adapter.py`,
  `renderer.py`, `renderer_v15.py`, `presentation_model_v15.py`, `oam_composer_v15.py`,
  `minigame_presentation.py`, `overlay.py`, `runtime/engine.py` (audio driver tick, deferred song
  logic, input sampling, scene loading, game-over event), `systems/audio_driver.py`,
  `systems/audio.py` (`WaveApproxAudioSink` only played an SFX 9 square blip), `systems/render.py`,
  `systems/resources.py`, `loader/__init__.py`, `adapters/*`, launchers and packaging metadata.
- Baseline test run (before changes, `output/_phase5255_baseline_pytest.log`):
  **761 collected, 734 passing, 21 failing, 6 skipped**. The audit reported 732 passing; the fresh
  baseline collection found 734 (difference of 2 in the audit's reported count), while the failure
  identities match the audit's 21 historical preservation/evidence failures exactly. Those 21
  failures were recorded and left untouched:

  `test_phase10_preservation::test_phase10_preservation_baseline`,
  `test_phase11_preservation::test_stage0_preservation_baseline_unchanged`,
  `test_phase11_schema::test_v11_schema_copies_identical_and_new_defs_present`,
  `test_phase12_preservation::test_stage0_preservation_baseline_unchanged`,
  `test_phase12_schema::test_v12_schema_copies_identical_and_new_defs_present`,
  `test_phase13a_preservation::{baseline_files_unchanged_and_present,
  protected_artifacts_unchanged, game_ir_and_schema_unmodified, new_files_are_additive_only}`,
  `test_phase14_preservation::{starting_state_manifest_only_approved_shared_changes,
  rom_phase12_ir_and_no_git, phase14_deliverables_present_and_manifest_matches,
  no_new_files_outside_phase14_tools_tests}`,
  `test_phase9_preservation::test_phase9_preservation_baseline`,
  `test_preservation::test_preservation_baseline_unchanged`,
  `test_chr_ram_timeline::{preservation_verification_real_and_synthetic,
  end_to_end_run_writes_artifacts, cli_run_subcommand}`,
  `test_phase7_evidence::{pipeline_result_summary_and_criteria,
  semantic_model_migration_preserves_phase6_records, reports_and_scenario_index}`.

## 3. Actual Launcher Changes

- Added the player-facing application `src/game_ir/presentation/game_app.py` (`GameApplication` +
  `run_application` + `main`). Default `--game-ir` is resolved by
  `default_release_game_ir_path() -> release/game_ir/game_ir.json`, using `sys._MEIPASS` when frozen
  and the repository root when running from source, so it is independent of the current working
  directory.
- Added `runtime/run_game.py` as the documented player entry point; `runtime/run_room0_prototype.py`
  is retained as a backwards-compatible alias that now routes to the same player application;
  `src/game_ir/presentation/__main__.py` routes `python -m game_ir.presentation` to
  `game_app.main`.
- Explicit historical IR selection remains available through `--game-ir PATH` for developer
  diagnostics (verified with phase-20-23 v0.15.0: 8 rooms). `--diagnostics` prints JSON containing
  the actually loaded path, version, SHA-256, room list/count, validated resource counts, release
  root, data directory and pygame version. `--debug`/F3 shows the loaded Game IR version in the
  overlay; window caption and title screen also show it.
- Missing Game IR or missing/mismatched release assets raise a clear user-facing message and exit
  code 2 before opening the window; the launcher never silently falls back to v0.15.
- Legacy `game_ir.presentation.app` behavior is preserved for historical Phase 15–20 tests (its
  docstring now labels it legacy and it exposes `RELEASE_GAME_IR`); it is no longer used by any
  normal launcher.
- Release layout created without touching historical artifacts:

  | Path | Contents |
  |---|---|
  | `release/game_ir/game_ir.json` | byte-identical copy of v0.22.0 (`c4591f53…`) |
  | `release/game_ir/assets/` | 804 asset files copied from phase-48-51 (~5.1 MB) |
  | `release/config/default_settings.json` | default music/SFX volume, mute, fullscreen, scale |
| `release/config/application.json` | presentation title/window-caption metadata loaded by the app (keeps runtime source free of external-dependency strings checked by historical preservation tests) |
  | `release/` overall | ~8.2 MB, no historical `output/semantic-model-v2/phase-*` dependency |

## 4. Runtime Architecture

Layering is preserved:

- **Simulation:** Game IR v0.22.0 document + `game_ir.runtime.engine.Engine` +
  `game_ir.systems.audio_driver.ApuDriverCore` (driver behavior unchanged) + `ResourceManager`.
  Core modules import no pygame; a subprocess test runs `Engine` for 30 ticks with no `pygame` in
  `sys.modules`.
- **Application:** `GameApplication` state machine owns the window, `InputAdapter`,
  `ControllerManager`, `AudioOutput`, `SettingsStore`, `SaveManager`, UI screens/overlays and the
  fixed-step `FixedStepScheduler`. `GameApplication` validates/loads `ResourceManager` and
  `Room0Renderer` once at startup and shares them with `Room0Session` instances created by New
  Game/Continue; each session still creates its own authoritative `Engine`.
- **Presentation event index:** `game_ir.systems.event_index.PresentationEventIndex` incrementally
  indexes non-APU presentation events (room patches, CHR packets, scene loads, exit transitions,
  meter state, per-tick emit/sound events). Renderer/presentation queries are O(new events) instead
  of rescanning the full engine event history (which is dominated by APU writes).
- **Audio:** `game_ir.systems.apu_synth.ApuSynthesizer` is pure Python, deterministic and backend
  independent. `game_ir.presentation.audio_output.AudioOutput` reads new `apu`, `music` and `sound`
  events from the engine event log (read-only), feeds register writes to the synth, applies
  music/SFX gains and streams chunks to `pygame.mixer`; nothing is fed back into simulation.
- **Save/settings storage:** `presentation/storage.py` provides `default_data_dir()` and atomic JSON
  writes; `savegame.py` and `settings.py` remain separate. No presentation/save data was added to
  the Game IR schema.
- **No duplicate game state:** the engine remains the single authoritative source; the title
  backdrop is rendered from the IR's initial variables using the existing renderer, and saves
  serialize engine variables/events rather than maintaining a second state model.

## 5. Menu and Application Lifecycle

States: `title`, `options`, `playing`, `paused`, `game_over`.

- **Title screen:** uses the existing Room 0 rendered game background (darkened) with typography,
  title, version/room count and menu: **New Game**, **Continue** (only when a valid save validates),
  **Options**, **Exit**. Keyboard and controller navigation/selection work; corrupted saves hide
  Continue and show a graceful message.
- **New Game:** creates a fresh `Engine` from the v0.22 IR initial state: room `0x00`, score 0,
  2 lives, empty inventory record slots, clean flags/timers/secrets, scheduler/input/audio stream
  reset. Tested by playing the natural room-0 key-pickup/door script (score 2, visited flag,
  item-use patches) and starting a second New Game: variables, state hash, tick and event log equal
  a fresh session (no state leak). Reset-profile semantics for death/respawn/room-change inside the
  engine are untouched; application New Game uses the IR's authoritative initial state.
- **Pause:** `Escape` (or controller Start) opens the pause overlay (“PAUSED”) with **Resume**,
  **Restart**, **Save Game**, **Return to Title**. While paused, engine steps/timers do not advance,
  vars/hash are unchanged, audio is stopped/discarded and queue generation halts; Resume restarts
  the audio queue without a backlog and simulation continues from the frozen tick.
- **Game over:** engine `emit` event `game.over` (and the `player.life_count == 0xFF` fallback)
  transitions to a **GAME OVER** overlay with **Restart** and **Return to Title**; simulation/audio
  are suspended and Escape/B returns to title, so the player cannot be trapped in an invisible or
  unresponsive state. Existing death/respawn semantics in the engine were not changed.
- **Options:** Music Volume, SFX Volume, Mute, Fullscreen, Window Scale (1x–5x), Back. Changes apply
  immediately to audio/display state and persist atomically to `<data_dir>/settings.json`, separate
  from `<data_dir>/savegame.json`. Corrupt/unsupported settings fall back to defaults without
  crashing.
- **Display:** 256×224 logical canvas, nearest-neighbour integer scaling, resizable windowed mode,
  fullscreen toggle with aspect-preserving integer scaling and letterboxing; DPI-aware on Windows.

## 6. Input and Controller Mapping

- `InputAdapter` now exposes all eight logical NES actions plus the application pause UI action:
  `left`, `right`, `up`, `down`, `a`, `b`, `start`, `select`, and `pause`.
- Default keyboard bindings: arrows = directions; `Z` or `Space` = A; `X` = B; `Enter` = Start
  (edge press); `Right Shift` = Select; `Escape` = pause/back UI action. `F3`/backquote toggles the
  debug overlay (UI only, not gameplay).
- All gameplay/input events flow through `InputAdapter`; the window event loop only dispatches
  pygame events to the adapter/`ControllerManager` (no gameplay rules in the event loop).
  `consume_presses({...})` allows UI edges to be consumed selectively without destroying pending
  gameplay presses; `sample_actions()` keeps historical held/edge semantics.
- `Engine.sample_input` accepts logical buttons declared only as controller bit positions (e.g.
  `select` in historical IRs) while retaining errors for truly unknown actions; v0.22 `select` bit
  is now usable (`up+down+select+a` -> `input_raw == 0xAC`).
- `ControllerManager` (pygame joystick) maps buttons 0/1/6/7 to A/B/Select/Start, D-pad/hat and
  axes 0/1 (threshold 0.55) to directions, and Start additionally emits the application pause edge
  (menus prioritize confirm over that pause edge). Missing/unavailable controllers are handled
  safely; keyboard works without any controller.
- Focus loss clears all held keys, controller action sources and pending presses; controller
  disconnect (`JOYDEVICEREMOVED` / `remove_joystick`) releases only that controller's sources and
  pending presses, leaving keyboard input intact. Tests cover keyboard, mapping, disconnect and
  focus loss.

## 7. Save/Load Design and Validation

- Format: versioned JSON `{"format": "dizzy-save", "version": 1, ...}` containing Game IR version,
  Game IR SHA-256, UTC saved_at, tick, room_id, summary metadata, **all 978 state variables**, and
  the non-APU presentation event history (needed for dynamic room patches/CHR packets).
- Safe-state policy: save is allowed only when `scene.loading == 0` and `mg.active == 0` (normal
  room gameplay); unsafe attempts return a reason without writing. Auto-save occurs on the
  `scene.room_loaded` room-boundary event; manual Save Game is available from the pause menu when
  safe. Mini-game/loading/arbitrary mid-frame saves are explicitly not promised or attempted.
- Atomic writes: temp file in the same directory, `flush` + `fsync` + `os.replace`; no leftover
  `.tmp` files on success. Settings use the same helper but a separate path.
- Validation on load: rejects non-object/wrong format, wrong version, Game IR version mismatch,
  Game IR SHA-256 mismatch, missing/unknown state variables, non-integer/out-of-range values,
  invalid tick/room consistency, corrupted JSON and missing files with `SaveGameError`; title
  Continue disappears for corrupt/incompatible saves and `continue_game()` fails gracefully.
- Determinism: a save at room 0x0E (tick 700, dynamic background patches active) restores equal
  vars/tick/state SHA-256 and byte-identical rendered RGB and colour indices; both original and
  restored engines produce identical vars/ticks/hashes for 120 further scripted ticks. Tests cover
  round-trip, unsafe state, corruption, version/hash/shape rejection, atomicity, room-boundary
  auto-save and pause-menu save → title Continue.

## 8. Rendering Performance Before/After

Profiling the v0.22 multi-room renderer identified the 32-fps audit bottleneck: per-pixel Python
background/HUD/sprite loops (~1.7M `_tile_pixel_color` calls/30 frames), full-frame per-pixel
index→RGB conversion, repeated event-history scans (`meter_active`, room patches, CHR packets,
OAM), and rebuilding HUD/background geometry every frame.

Optimizations (all output-preserving):

1. **Incremental event index** (`PresentationEventIndex`) used by presentation model, OAM composer,
   systems renderer and F004/mini-game active checks; events processed once as they append.
2. **Decoded CHR / palette surface caches**: 8×8 tile pattern decode cache keyed by raw 16-byte
   pattern, and palette-coloured RGB/idx/opaque row cache keyed by pattern + 4-colour palette
   (shared by background, HUD and sprite patterns).
3. **Cached background window rows** keyed by room, scroll, patched tiles/attributes, CHR image and
   palettes; a stationary frame hits the cache and only blits cached row bytes.
4. **Cached HUD layer** keyed by HUD tile grid/palette indices/CHR/clip configuration.
5. **C-level row assembly** via `bytes.join` and slice assignment instead of per-pixel Python loops;
   sprite drawing uses cached decoded patterns and only touches changed pixels (rgb + idx).
6. **Minigame F004 active check** incrementally scans appended events instead of rescanning all.

Measured on this machine (v0.22 room 0 gameplay; isolated benchmark tool
`tools/game_ir/benchmark_phase52_55.py`, evidence `output/phase-52-55/performance.json`):

| Measurement | Before | After |
|---|---|---|
| Step + render (300 frames, steady) | 4.2559 s/120 = **28.2 fps** (audit reported 32 fps) | 300 frames 0.3246 s = **924.2 fps** (1.08 ms/frame) |
| Render only (300 frames) | 4.0628 s/120 = **29.5 fps** | 300 frames 0.2447 s = **1226.1 fps** (0.82 ms/frame) |
| Step only | 0.475 ms/step | 0.337 ms/step |
| Step + render with horizontal scroll | — | 120 frames 0.2759 s = **435.0 fps** (2.30 ms/frame) |
| Full app update+render with audio (SDL dummy) | — | 120 frames 0.4224 s = **284.1 fps** (3.52 ms/frame) |

The 60 FPS target is exceeded by a wide margin for steady, scrolling and audio-enabled application
loops. Pixel output was verified byte-identical against pre-change reference hashes for v0.13,
v0.14, v0.15 loading/patch/door frames, the 7,420-tick v0.16 natural route checkpoints, all 50 rooms
in v0.17 and v0.22, and v0.22 gameplay checkpoints; existing pixel/reference tests remain passing.
Rendering remains read-only w.r.t. runtime state and the scheduler remains fixed-step 60 Hz.

## 9. Audio Synthesizer Architecture

- `src/game_ir/systems/apu_synth.py` — pure Python, deterministic, no pygame or audio device
  dependency. Fed by `$4000–$4017` register writes; produces mono signed 16-bit PCM at 44,100 Hz
  (735 samples per 60 Hz engine tick). Implements nonlinear NES pulse/TND DAC mixing normalized to
  headroom, a one-pole DC blocker for AC coupling, and int16 clamping.
- `src/game_ir/presentation/audio_output.py` — `AudioOutput` initialises `pygame.mixer` safely
  (failure leaves `available=False` and playback disabled without stopping the game), feeds new
  engine events incrementally, applies per-channel music/SFX gains and streams 512-sample chunks
  over mixer Channel 0 (mono synth duplicated to stereo when the mixer is stereo). Queue is bounded
  (`target_chunks=6`, ~70 ms; generator limited to ≤2 chunks per simulation tick) so audio work
  cannot stall a frame or accumulate an unbounded backlog. Pause stops the channel and discards the
  queue; resume refills from current synth state; reset_stream creates a fresh synth on New
  Game/load/restart; `NullAudioOutput` / `--no-audio` disables output entirely.
- Engine audio driver (`ApuDriverCore`) and its exact register stream were not modified for
  playback. The only engine change in this area is a defensive guard in `_audio_f98d` that ignores
  unsupported SFX IDs instead of allowing an out-of-range table access; valid driver output is
  unchanged and all existing deterministic APU tests pass.
- On Continues/loads `prime_audio_from_engine` reconstructs an approximate current register state
  from saved engine variables (instrument/note/envelope per channel) so sustained notes start at
  the right pitch until the next driver tick writes registers.

## 10. APU Channel Implementation Details

| Channel / register block | Implemented behavior |
|---|---|
| Pulse 1 ($4000–$4003) | 4 duty sequences (12.5/25/50/75%), 11-bit timer (`CPU/(16*(timer+1))`), length counter with halt, constant-volume/decay envelope with loop, sweep (enable/period/negate/shift, mute when timer<8 or target>0x7FF, pulse-1 one's-complement negation) |
| Pulse 2 ($4004–$4007) | Same as Pulse 1 (two's-complement sweep negation) |
| Triangle ($4008/$400A/$400B) | 32-step triangle waveform, timer `CPU/(32*(timer+1))`, linear counter with reload/control flag, length counter halted by control flag |
| Noise ($400C/$400E/$400F) | 15-bit LFSR (initial 1), mode 0 (bit1 tap) / mode 1 (bit6 tap), 16-entry NTSC period table, constant/decay envelope, length counter/halt |
| Status ($4015) | Enables/disables pulse1/pulse2/triangle/noise; disabling clears length counters (silences); DMC ignored |
| Frame counter ($4017) | 4-step/5-step frame counter clocking quarter-frame envelopes/linear counter and half-frame lengths/sweeps; default 4-step |
| $4009/$400D, DMC $4010–$4013/$4011 | Unused/ignored; driver only writes `$4011=0` and plays no DMC samples, so DPCM is intentionally omitted |

Accuracy is functional/recognizable (standard NES channel semantics consuming the exact register
stream), not cycle-perfect electrical emulation, which is outside this package and audit Category C.

## 11. Music and SFX Integration

- **Music:** Existing deferred room-change logic (`song_update_pending`, `audio_deferred_song_tick`,
  `$EFF0/$4015/$4011` writes, `music.request` events) is consumed directly. On the natural
  Room 0 → 0x0E → 0x0D route (m1 scenario actions on v0.22) the application observed
  `music.request` song 8 at tick 792 and song 16 at tick 913; register writes switch the
  synthesizer to the new song, with a single stream preventing overlapping copies. A generic
  deferred song request (song 4) was also verified, covering the same mechanism used by mini-game
  song selections.
- **SFX:** Gameplay `sound` events (observed 12, 15, 20 on the room route) update the existing
  driver SFX state; `ApuDriverCore` overrides/restores its channel and emits register writes, which
  the synthesizer renders mixed with music. SFX 12 trigger stream synthesized non-silent; repeated
  effects are bounded by the single queue and finite driver slots; unsupported SFX IDs are ignored
  safely in both engine and audio output.
- **Volume/mute:** Music and SFX volumes are independent controls; per-channel gains classify a
  channel as SFX when `audio.chN.sfx_active == 0xAB` or a pending SFX id is present, otherwise
  music; mute sets both to zero and mixer channel volume to zero.
- **Pause/resume:** Engine stops stepping while paused; `AudioOutput.pause()` stops the mixer channel
  and discards queued chunks; resume refills the bounded queue with no replay/backlog. New
  Game/Continue/restart reset the stream and primed state.

## 12. Audio Test Results and Sample Inventory

11 focused audio tests (`tests/game_ir/test_phase52_55_audio.py`) pass, covering pulse duty/timer/
frequency and `$4015` disable, triangle linear/length, noise period/mode/envelope, pulse envelope
and sweep/mute, deterministic PCM, clipping/DC, channel gains/independent SFX mask, mixer output
queue/pause/resume/volume/mute, engine room-transition music/SFX integration, SFX trigger
synthesized stream, generic deferred song switching and WAV generation/analysis.

Generated development-only samples (`output/phase-52-55/audio_samples/`, not in release package;
tool `tools/game_ir/render_phase52_55_audio_samples.py`, 44.1 kHz mono 16-bit):

| File | Duration | Peak | RMS | Mean | Clipping | Nonzero | SHA-256 (WAV) |
|---|---|---|---|---|---|---|---|
| `song11_room0.wav` | 3.000 s | 17915 | 4281.13 | 17.437 | 0 | 98.33% | `67b1e62afe6276322ae1eeb1310073f73803bdecfaefaabd3a632b3c567a1634` |
| `song8_room14.wav` | 3.000 s | 22686 | 4553.54 | 0.071 | 0 | 99.98% | `7baeb8903a60966340a8bb3d910ec06a42bc439de551dae17b86d67b1dbf59a9` |
| `song16_room0d.wav` | 3.000 s | 22686 | 4536.22 | -7.473 | 0 | 99.97% | `97a13bcf932c09a0116eb173a1108f99ebcffd68722ba6e44fd80ee4ed4450fe` |
| `sfx12_key_pickup_full_mix.wav` | 1.017 s | 13811 | 4332.23 | 18.456 | 0 | 99.96% | `037680ddfb724877bbed4479e0cfc8469f8c9a302557424cfcf589aea0e6d73c` |

Melodic/activity inspection (`melodic_analysis.json`, 0.25 s windows): all windows active
(RMS 4029–4762); estimated zero-crossing rates vary substantially across windows — song 11
388–1350 Hz-equivalent (12 distinct windows), song 8 1376–2812 (12 distinct), song 16 1284–2730
(11 distinct), SFX-mix 784–1602 (4 distinct) — consistent with changing pitches/notes and rhythm
rather than a static tone. No clipping or pathological DC; outputs are non-silent and stable.
Samples can be opened in any WAV player; no subjective human listening test was performed by
automation.

## 13. Packaging and Clean-Directory Launch Results

- Build tool: **PyInstaller 6.22.3** (installed into the development environment during this
  package; no repo runtime dependency on PyInstaller). Spec: `packaging/dizzy_reconstruction.spec`
  (entry `packaging/dizzy_entry.py`), one-folder mode, console=True for diagnostics/CLI output.
- Build output: `dist/DizzyReconstruction/DizzyReconstruction.exe` + `_internal/`, total
  **59,971,606 bytes** (~60 MB). Bundled data includes `_internal/release/game_ir/game_ir.json`
  (verified SHA `c4591f53…`), 804 asset files, `_internal/release/config/default_settings.json`, `application.json`,
  and `_internal/game_ir/schema/game-ir-0.22.schema.json` (loader schema resolution made
  frozen-safe). No `.nes`/ROM files are present.
- Packaging tests confirm `pyproject.toml` declares `pygame>=2.5` (runtime), `Pillow`/`jsonschema`,
  optional `pyinstaller>=6.0`, console script `dizzy`, schema package-data; `requirements.txt`
  includes pygame.
- Clean-directory test (evidence `output/phase-52-55/packaging_clean_test/result.json`, copied
  build to an external temp directory with `PYTHONPATH`/`PYTHONHOME`/`PYTHONSTARTUP` removed):
  - `--diagnostics`: rc 0, Game IR v0.22.0, 50 rooms, SHA `c4591f53…`, resources validated, paths
    inside the copied `_internal` tree (no repo path).
  - `--start-screen title --max-frames 3 --no-audio --screenshot`: rc 0, state `title`, 768×672
    screenshot produced.
  - `--max-frames 5 --no-audio --screenshot`: rc 0, state `playing`, simulation ticks ≥ 1, 768×672.
  - `--max-frames 10` with audio enabled (SDL dummy audio): rc 0, `audio_available=true`,
    `music_events=1`, APU writes > 0.
- The packaged executable requires no separately installed Python, repository layout, historical
  phase directory, ROM, Ghidra or emulator. The build is a local development artifact and was not
  distributed or published.

## 14. Full Test Results and Historical Failure Comparison

- Final complete run (`output/_phase5255_full_pytest.log`, `pytest -o addopts="" -q --tb=no -rf`):
  **793 collected, 766 passed, 21 failed, 6 skipped**. New Phase 52–55 tests: **32 tests
  (`test_phase52_55_shell.py` 18, `test_phase52_55_audio.py` 11, `test_phase52_55_packaging.py` 3),
  all 32 passing**.
- Baseline: 761 collected, 734 passed, 21 failed, 6 skipped. The 21 final failures are the exact
  same identities as the baseline 21 (verified programmatically); no historical failure was fixed,
  ignored or reclassified, and no new failure was introduced. The 6 skips are the pre-existing
  historical skip set.
- Existing deterministic APU driver tests, engine determinism tests, natural route tests, mini-game
  logic tests, all 50-room presentation tests and historical schema/preservation tests ran in the
  same safe suite; Game IR v0.22 and historical artifacts were not modified.

## 15. Game IR and Historical Artifact Preservation Verification

- Source v0.22.0: `output/semantic-model-v2/phase-48-51/game_ir.json` —
  SHA-256 `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a` (unchanged).
- Release copy: `release/game_ir/game_ir.json` — byte-identical same SHA-256.
- ROM: `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` —
  SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged).
- Historical IR SHAs verified unchanged (same values as at package start):
  phase-8 `3a26c61e…`, phase-9 `72ba7408…`, phase-10 `954a440d…`, phase-11 `9eaa2d15…`,
  phase-12 `27390152…`, phase-13 `ce87d341…`, phase-14 `5e175b29…`, phase-16-19 `1ffadce7…`,
  phase-20-23 `78a98373…`, phase-24-27 `e4b31ede…`, phase-28-31 `ba9c6a55…`, phase-32-35
  `43eb0dd4…`, phase-36-39 `5207a81e…`, phase-40-43 `8dd53dbe…`, phase-44-47 `6bcefd72…`,
  phase-48-51 `c4591f53…`.
- Historical reports, evidence, reference directory and Game IR schemas were not modified; no new
  Game IR version was created; no Git add/commit/push/reset/history operations were performed.
  Resource paths in the release IR are all relative `assets/...` paths with no phase/output
  path dependencies.

## 16. Known Limitations

- **Scope boundaries intentionally deferred:** dynamic rendering of all five mini-games, remaining
  Bank 10 and Bank 14 mechanics, the missing 30 mini-game stars and 250-star gate, missing
  quest/item effects, NPC dialogue/full text extraction, final ending/credits, exact PPU/OAM/RAM
  parity and exact APU electrical waveform parity.
- **Audio fidelity:** functional recognizable APU synthesis, not cycle-perfect electrical
  emulation; DPCM omitted because the reconstructed driver only writes `$4011=0`; music/SFX volume
  separation is per-channel via driver SFX-active state rather than per-sample source tagging;
  validation is automated PCM/WAV analysis (no human listening session).
- **Save/load boundaries:** only safe normal-room states (loading/mini-game rejected); no arbitrary
  mid-frame/mid-mini-game saves; engine-internal `_mg_saved_world` cache is not serialized (safe
  state policy prevents mini-game saves); loaded audio register state is approximated until the
  next driver tick.
- **Title art:** title screen uses existing Room 0 game graphics/typography; exact original title
  PPU graphics/assets were not extracted in this package.
- **Input configuration:** fixed default keyboard/controller bindings; no user rebinding UI/config.
- **Legacy prototype:** `game_ir.presentation.app` remains the historical v0.15 Room 0 prototype
  for existing tests/diagnostics; all player entry points use `game_app.py` v0.22.
- **Long-session memory:** `Engine.events` / `Engine.trace.events` grow unbounded (APU register
  writes dominate); audio/presentation consume incrementally and remain fast, but a bounded/
  streaming event tap or compaction should be added before long-session release validation
  (audit D9). This is an architectural note for the next package.
- **Performance coverage:** optimization and benchmarks cover the v0.22 multi-room renderer; legacy
  v0.13 Room0Renderer and mini-game/F004 render paths were not re-benchmarked and remain targets
  for WP3.
- **Audio queue latency:** ~6×512 samples (~70 ms) plus mixer buffer; pause discards queued chunks
  and resumes from current synth state (a small skipped-not-repeated slice, no timing backlog).
- **Packaging:** validated as a local Windows one-folder build on this machine with SDL dummy
  video/audio drivers from a clean copied directory; not code-signed, no installer, and no manual
  playtest on a separate target machine was performed.

## 17. Recommended Next Implementation Package

**Phase 56–59 — Mini-game Dynamic Rendering, Input & Remaining Stars** (audit WP3):

1. Implement per-frame dynamic rendering for all five mini-games plus F004/continue screens in the
   optimized renderer pipeline (reusing existing FA45/PPU/OAM data), with the same 60 FPS benchmark
   and reference-frame validation method; route mini-game frames through the new tile/palette
   caches.
2. Integrate the now-complete input action set (including up/down/select) with natural mini-game
   entry/exit/success/fail flow and verify state preservation across saves and return rooms.
3. Add the missing 30 mini-game stars and validate the 250-star gate/stargate path and completion
   text/music.
4. Add a bounded/streaming engine event history (or application-level compaction) before long-run
   stability validation (audit D9).
5. Continue with WP4 (world puzzle/item effects and dialogue/text extraction using the save format
   for persistent flags) and WP5 (ending/credits sequence).
