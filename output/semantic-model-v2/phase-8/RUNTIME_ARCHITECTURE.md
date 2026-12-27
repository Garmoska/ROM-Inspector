# Phase 8 — Independent Game IR Runtime Architecture

## 1. Position in the pipeline

```text
Original ROM --(Phase 5/7 static decoders + Phase 8 extraction)--> assets + resource_manifest
                                  |
                                  +--> Game IR JSON (game_ir.json) + scenario.json
                                                  |
                                                  v
                             Independent runtime (src/game_ir, runtime/)
                                                  |
                        +-------------------------+-------------------------+
                        v                         v                         v
                 Headless execution       Software renderer        Optional pygame adapter
                 (trace/state hash)       (semantic OAM/PNG)       (display/input/approx audio)
```

The runtime imports only the Python standard library, `jsonschema` (schema validation), and optionally `pygame` in the presentation adapter. It does **not** import `rom_inspector`, does not read the ROM, and does not launch FCEUX/MesenCE/Ghidra.

## 2. Package structure

| Path | Responsibilities |
|---|---|
| `src/game_ir/loader/__init__.py` | JSON loading, Draft 2020-12 schema validation, semantic cross-reference validation (variables, procedures, resources), version check (`0.8.x`), scenario loading, input-schedule expansion. |
| `src/game_ir/runtime/engine.py` | Deterministic Game IR interpreter: typed variable store, generic instructions, structured control flow, procedure calls, conditions, semantic/domain ops, input sampling, event log, state hashing, trace snapshots. |
| `src/game_ir/systems/resources.py` | Resource resolution from the Game IR directory, SHA-256/byte-length verification for binary files, tilemap/collision map loading, palette access, expanded metasprite lookup, animation script and table lookup, audio descriptor access. |
| `src/game_ir/systems/render.py` | Pure software renderer: background/HUD tilemap rendering with NES attribute palettes, HUD overlays (score digits, life icons), semantic OAM builder for metasprite (direct + idle composite), scripted object quads (with trigger-tick visibility) and static quads, common 8×8 sprite drawing, stdlib PNG writer. |
| `src/game_ir/systems/audio.py` | Audio sink interface; headless silent sink; optional approximate SFX-9 cue sink clearly labelled presentation-only. |
| `src/game_ir/adapters/headless.py` | Deterministic scenario replay: captures per-tick state, events, hashes, checkpoint OAM/render snapshots, optional PNG output. |
| `src/game_ir/adapters/pygame_adapter.py` | Interactive display/input: keyboard → IR actions, 60 Hz fixed step, renders runtime RGB frames, optional approximate audio, HUD status text, reset (R), quit (Esc). |
| `runtime/run_vertical_slice.py` | User-facing launch entry point (`--headless`, `--scenario`, `--trace-out`, `--render-dir`, `--demo`, live interactive mode). |
| `tests/game_ir/` | Automated unit/integration/differential/preservation tests. |
| `tools/game_ir/` | Extraction, IR builder, reference capture runner, differential verifier. |

## 3. Execution model

- One `Engine.step(actions)` call executes one tick (one 60 Hz frame). The current tick's held actions are stored only long enough for `sample_input` to compose the raw controller byte into `input_raw`.
- `Engine.vars` is a flat dictionary keyed by declared variable IDs; every write is masked by the variable's declared width. Non-ephemeral variables define the persistent deterministic state; its canonical JSON hash is exposed as `state_hash()`.
- Each tick executes `behaviors.tick` in order. Procedures from `behaviors.procedures` are invoked via `call`; procedure arguments are passed by convention through declared variables (e.g. `tmp.arg_state`). Loop/call-depth guards protect against malformed IR.
- Domain ops (`scroll_stream`, `collision_pixel`, `anim_script_byte`, `table_lookup`, `score_add`, `meter_add`, `meter_tick`, `play_sfx`) are generic runtime implementations parameterized entirely by IR fields; they are documented in `docs/game-ir/SEMANTICS.md`.
- Every semantic event (music start, SFX request, score increment, flag trigger, HUD refresh, unresolved guard, collision out-of-range) is appended to the engine event list with its tick. Audio sinks receive a copy and never alter state.

## 4. Rendering and OAM separation

Rendering is strictly derived from runtime state and resources:

- `build_semantic_oam(vars, events, current_tick)` emits per-source OAM records `[Y, tile, attr, X]` for differential comparison and sprite drawing.
- `render(vars, events, current_tick)` composes a 256×224 NES colour-index buffer (background → HUD/overlays → decor/scripted objects → player) and maps it to RGB using the presentation palette resource.
- The renderer never mutates engine state and performs no collision/game logic. The `script_object.triggered` event is consulted only to reproduce the original draw-before-overlap visibility on the trigger tick.

## 5. Determinism and testability

- No wall-clock time, randomness, floating-point maths, or host-dependent iteration order is used in gameplay or rendering.
- Headless replay permits exact per-tick state hash comparison and event comparison.
- The renderer has no dependency on a display or image library; PNG encoding uses `zlib`/`struct`.
- The pygame adapter is optional and isolated; the automated tests run without a display or audio device.

## 6. Error handling

- Structural/schema or cross-reference/version problems → `GameIrValidationError` at load.
- Missing files, hash mismatches, wrong byte lengths, malformed resource JSON → `GameIrResourceError` in `ResourceManager`.
- Undefined runtime variable, loop/call-depth exhaustion, out-of-range lookup, invalid op/condition → `GameIrRuntimeError`.
- Unsupported original game branches that are never exercised by the slice (mode/submode/exit guards) emit `unresolved_behavior` events rather than inventing behavior.
