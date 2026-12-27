# Phase 8 — Holistic Report: First Independent Game Vertical Slice

**Project:** RetroGame Factory / ROM Inspector — DIZZY ROM Reconstruction  
**Phase:** 8 — First Independent Game Vertical Slice  
**Date:** 2026-12-25  
**Status:** **PASSED — verified end-to-end vertical slice**  
**Target ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**ROM format:** NES 2.0, mapper 71 submapper 0, 16 × 16 KiB PRG banks, 8 KiB CHR-RAM, vertical mirroring

---

## 1. Executive Summary

Phase 8 set out to prove a complete reconstruction pipeline for a meaningful part of the original Dizzy NES game:

```text
Original ROM
   ↓ static + dynamic reverse engineering
Semantic reconstruction (code + data + natural runtime evidence)
   ↓
Extracted assets + versioned Game IR
   ↓
Independent runtime (no ROM, no emulator)
   ↓
Reconstructed playable vertical slice
   ↓
Differential verification against the original game
```

The selected slice is **Room 0 (Dizzy's house): walk left, jump, collect a scripted wall object, land on the table, complete the pickup animation, gain score and trigger sound effects**.

The result is a working, independently executable slice:

- **20 extracted resources** with full ROM provenance and hashes.
- **Game IR v0.8.0** — a strict, versioned, language-independent JSON representation with no host-language code.
- An independent Python runtime (`src/game_ir/`, `runtime/run_vertical_slice.py`) requiring **neither the ROM nor any NES emulator/analysis environment**, with deterministic headless execution and an optional pygame presentation adapter.
- A natural-input MesenCE reference capture (no state injection) and a frame-by-frame differential comparison:
  - **11,295 state checks** (45 mapped fields × 251 ticks) — **0 mismatches**.
  - **Exact event match**: 8 SFX-9 requests, 4 score increments to 8, flag toggle at tick 53, no unresolved-behavior events.
  - **Exact semantic OAM match** for player, scripted object (including trigger-frame visibility), and key decoration at all 13 checkpoints.
  - **Exact CHR, background/HUD tile and attribute, and used-palette matches**.
- **Tests:** existing 276 + new 24 = **300 passed, 0 failed**.
- **Preservation:** **1,146/1,146** pre-existing baseline files unchanged, including **182/182** protected Phase 5–7 artifacts; frozen Phase 6 CHR engine unchanged; ROM hash unchanged.

Known limitations are explicit and classified — primarily presentation-only differences (APU waveform synthesis, unused sprite palette runtime effects, omitted decorative OAM entries, F2CD HUD side effects) and out-of-scope branches never entered by this slice.

---

## 2. Project Context and Baseline

Phase 8 builds on accepted Phase 1–7 research:

| Phase | Established baseline |
|---|---|
| 1–3 | Mapper-aware address model, bank switching analysis, bank-qualified code analysis, Ghidra/FCEUX integration, CDL code/data classification. |
| 4 | APU sound/music driver reconstruction; music streams, SFX interfaces, instruments/tables; runtime APU observations. |
| 5 | Room/scene loading, graphics formats, CHR-RAM reconstruction, room maps/descriptors, VRAM queue and rendering paths. |
| 6 | Generic temporal CHR-RAM reconstruction engine; instruction-faithful FA94/DEBF reconstruction; provenance for CHR bytes; independent capture comparison. Frozen. |
| 7 | 50 normal room headers, 13 descriptor tables, 50 room maps, 297 inline CHR entries, 332 T02 script entries, 64 T13 records, 50 exit lists, 31 scripted transitions; generic CHR discovery; Room 0 regression (31 operations, 31,648 writes, 8,192 known bytes, zero capture mismatches); Room 0x0E state-injected validation; 276 passing tests; 992 protected files unchanged. |

### Phase 8 preflight (PASSED)

- ROM hash verified read-only.
- New preservation baseline created for **1,146** pre-existing files (excluding `__pycache__/`, `.pytest_cache/`, `*.pyc`, and the new `output/semantic-model-v2/phase-8/`), covering **182** Phase 5–7 artifacts.
- Existing test baseline: **276 passed**, matching Phase 7's recorded results.
- Phase 7 semantic model validated against its Draft 2020-12 schema: **0 errors**.
- MesenCE 2.2.1, FCEUX 2.8.1, Ghidra 12.1.4, Java 21, Python 3.13.14, jsonschema 4.26.0, pytest 9.1.1, Pillow 12.3.0 and pygame 2.6.1 all verified available. Ghidra was not required in Phase 8.
- MesenCE headless `--testRunner` execution verified with a small smoke capture.
- All Phase 8 outputs isolated under `output/semantic-model-v2/phase-8/` and new additive source/doc/test/tool/runtime paths.

Preflight report: `IMPLEMENTATION_PREFLIGHT.md`.

---

## 3. Epistemic Discipline and Evidence Policy

All Phase 8 artifacts use consistent classifications:

- **OBSERVED** — directly seen in runtime capture/trace or a reproducible test.
- **STATIC** — established by ROM bytes, disassembly or static data analysis.
- **DERIVED** — computed from explicitly identified evidence.
- **HYPOTHESIS** — plausible, not yet verified.
- **UNKNOWN** — not established.

Rules observed throughout:

- Static reachability was never promoted to observed gameplay reachability.
- The only state-injected evidence from Phase 7 (Room 0x0E) was not used for this slice.
- **No runtime capture byte was used as reconstruction input.** Runtime captures were used strictly as independent validation evidence.
- Unknown bytes were never zero-filled to complete an output. The CHR image used here is fully known from the static Phase 7 scenario.
- Every implemented behavior has a code/data provenance or an explicit classification; unsupported branches emit `unresolved_behavior` events rather than invented behavior.

---

## 4. Vertical Slice Selection

Five candidates were scored in `vertical_slice_candidates.json`; rationale is in `VERTICAL_SLICE_SELECTION.md`.

| ID | Candidate | Natural-input evidence | Main unknown/risk | Decision |
|---|---|---|---|---|
| CAND-A | Room 0 basic walk/jump/collision/scroll | OBSERVED | Low | Foundation; subsumed by CAND-C |
| CAND-B | Room 0 → Room 0x0E transition | Only state-injected harness (Phase 7 Exp B); natural reachability UNKNOWN | Transition tails, reachability | Rejected |
| **CAND-C** | **Room 0 walk/jump → scripted object pickup** | **OBSERVED naturally** | **Bounded** | **SELECTED** |
| CAND-D | Room 0 bottom exit → special 0x7A | Not observed; floor solid across view | UNKNOWN stub semantics | Rejected |
| CAND-E | Multi-object/multi-room sequence | Not observed for other rooms | Many unvalidated dependencies | Rejected for first slice |

### Why CAND-C

1. **Natural, reproducible path.** Room 0 is reached from power-on with natural Start-button windows (620–623, 820–823); the slice uses only ordinary Left and A controller input from the resulting state. No RAM/state injection.
2. **Rich but bounded behavior.** It includes scene loading, input decode, acceleration, camera-follow scrolling with clamp, jump/gravity integration, tile collision with floor/table/wall, room-script object overlap, persistent flag state change, pickup animation state, score increment, SFX request and rendering/HUD.
3. **High-confidence evidence.** Mechanics are corroborated by ROM disassembly, tables and frame-by-frame natural-input MesenCE capture.
4. **Reusable architecture.** The concepts cover scene/tilemap/collision, entities, room scripts/triggers, animation, flags, score and audio events needed for later rooms.
5. **No invented mechanics.** Unreachable/untested behavior (handler 3 high object, alternate modes, other rooms) was not fabricated.

---

## 5. Reconstructed Original Scenario

### 5.1 Scenario timeline

Reference mapping: **runtime tick `k` ↔ original emulator `endFrame 899 + k`**.

| Phase | Emulator frames | Runtime ticks | Original behavior (reconstructed and verified) |
|---|---|---|---|
| Natural boot | Start 620–623, Start 820–823 | — | Reaches Room 0 interactive state (endFrame 899): room 0, world X `$00A0`, screen X `$80`, screen Y `$B0`, left edge `$20`, anim state 0, grounded, object flags `$FF`, score 0, lives 2. |
| Walk left | 900–952 | 1–53 | Left held. Acceleration `$CF` ramps `0→$30`; speed table `$86F5` added to 1/256 fractional accumulator `$D2` and 16-bit world X `$9C/$9D`; camera-follow scroll pulls screen X toward `$80` and consumes pending delta `$5B` in the ring/map/fine scroll state; left edge decreases from `$20` to 0 and clamps (`$03B4=2`). |
| Jump | 948–952 | 49–53 | A held while state<3 and grounded. `vel_y=$F0`, desired state = 3+direction → state 4 (jump animation); vertical accumulator increments each frame; displacement = arithmetic `>>2` (−4,−4,−4,−4,−3…). Horizontal collision against the table face blocks camera advance at world X 84 on tick 53. |
| Scripted pickup | 952 | 53 | Room-0 T02 entry 0 → handler `$9365`, table `$8BA0` entry 11 (world X `$0050`, Y `$86`), tile base `$CF`. Visibility check; overlap via `$F84C` parameters (`y_a=$96`, y extent 10, x center `$58`, x extent 12) ⇒ `140 < screen_y ≤ 160` and `76 < world_x ≤ 100`. Flag word `$0774` `FF→FE`; `$03D3=1`. Handler draws object before overlap, so it remains visible on trigger tick and disappears next frame. |
| Landing | 971 | 72 | Landing collision at `screen_y-1` (`screen_x±4`) on table tile row 18 → Dizzy stops at `screen_y=144`, grounded=1, air_frames=0. (Floor is row 22, y=176.) |
| Pickup animation start | 987 | 88 | Jump animation script (state 4, 17 bytes × 4 frames) completes; grounded pickup interception in `$D0DA` sets state `$1C`, clears `$03D3`, `$D0`, `$CF`, input left/right. |
| Score + SFX | 991–1050 | 92–151 | In state `$1C`, while `anim_index==1` (ticks 92–95) `$D3F4(A=2,Y=3)` adds 2 to the 4-digit tile-encoded score four times → score 8. `$F328($F1)` updates meter timer (`$F5`), display/value stay 0. `$F98D(9)` requested every 8 frames: ticks 95, 103, 111, 119, 127, 135, 143, 151. |
| Idle / final | 1058–1149 | 159–250 | Pickup animation ends; idle animation state 0 resumes. Final: score 8, flag word `0xFE`, world X 32, screen X 34, screen Y 144, left edge 0, anim state 0, grounded. |

### 5.2 Core state machine and implementation boundary

The normal-mode gameplay update (`$8130` path, `$AA==0`) was reconstructed as semantic behaviors:

1. **Pickup hooks** (`anim_state==$1C`): every 8 frames request SFX 9; at `anim_index==1`, add score 2 and meter add −15.
2. **Animation step** (`$D12E`): read script byte; byte≥`$80` transitions state (with nested/outer loop semantics); otherwise flip = `(byte&$40)<<1`, tile = `byte&$3F`, advance index when `(frame&3)==0`.
3. **Input/movement gate**: states ≥3 only decode input when `anim_index==0`; states <3 only when grounded; mode/submode branches outside slice are guarded.
4. **Input decode** (`$85D2`): Left precedence over Right; direction request/active; acceleration restart sentinel `$FF`; A held/pressed flags.
5. **Jump / state request** (`$827C`, `$D0C8`): A held → `vel_y=$F0`; desired state = 3+direction; equality early return; grounded pickup interception in state assignment.
6. **Horizontal movement** (`$8695`): acceleration halving on release/mismatch; increment to `$30`; speed lookup `$86F5`; 16-bit add/subtract with fractional accumulator.
7. **Screen/camera sync** (`$8624/$865F/$864E`): left edge formula `((($4E-8)*4 + ($4F&3))*8 + ($11&7))`; screen X = low8(world X − left edge); out-of-bounds revert.
8. **Horizontal collision** (`$852D/$8544` via `$DF48`): checks `screen_x∓8`, `screen_y-12`; reverts camera and re-syncs.
9. **Vertical update** (`$82E7-$8598`, `$8338`, `$82F3`): velocity increment/caps; positive collision below → land; negative ceiling branch for `screen_y<$38`; displacement and air/fall counters.
10. **Fine scroll correction** (`$8726`): screen X error from `$80` becomes signed pending delta (`±1/±2`), applied to screen X; next tick `$C9C4` consumes it.
11. **Room scripts** (`$8650/$9365/$93CA`): flag test, visibility high/low rule, overlap box, flag toggle, pending pickup flag, `script_object.triggered` event.

### 5.3 Collision model

`$DF48` maps a screen pixel to a room tile through the room map/descriptors and evaluates:

`solid = aux[descriptor_tile >> 3] & (0x80 >> (descriptor_tile & 7))`

For Room 0 this yields a static 60×24 solidity tilemap:
- row 22 is the floor;
- row 18 has solid table tops;
- row 3 is the ceiling beam;
- walls/edges and furniture blocks are represented;
- rows above `y=0xC0` early-out as non-solid per original `$DF48`.

The IR stores the collision tilemap resource and a `collision_pixel` semantic operation; no ROM is needed at runtime.

### 5.4 Scroll model

`scroll_stream` reproduces `$C9C4` state updates exactly (ring col `$4F`, map col `$4E`, fine `$11`, pending delta `$5B`, boundary `$03B4`) including left clamp at map col 8/fine multiple of 32 and right clamp at map col == width. Rendering-related column/map-cursor side effects (`$52`, nametable ring) are not required for gameplay state; the runtime renders directly from the world tilemap + camera left edge.

### 5.5 Animation model

- 32 state scripts decoded from fixed-bank pointer table `$D151` and scripts starting `$D191`.
- Script step interval 4 frames controlled by `frame & 3 == 0`.
- State 0 idle script `[00, 01, 80]`; walk 1 `[53 54 55 56 55 54 53 57 81]`; walk 2 `[13..17 82]`; jump 4 `[4C..53 84]`; pickup 28 (`$1C`) 16 data bytes + `80`.
- Original idle rendering path (`anim_tile<2`) is not a direct metasprite index: `$D02C` composes frame `(frame>>3)&1` plus frame `2+$B5` (at Y+bump) — represented explicitly as an `idle_composite` rendering rule and verified via OAM.
- Direct frames (`anim_tile≥2`) use expanded metasprite parts from `$E383`/`$D522` with horizontal flip from animation bit 6.

### 5.6 Score, meter, audio events

- **Score:** original stores 4 decimal digit tiles at `$03E2-$03E5` (`$D4 + digit`), updated by `$D3F4(A=2,Y=3)`; IR uses semantic decimal `score` (0→8), decodes/compares against original tile bytes, and renders digits via HUD overlay.
- **Meter:** `$F328` signed clamp, mode threshold `$60`, timer `$64`, calls `$F374`; `$F374` decrements timer, steps display, emits HUD refresh event when timer reaches 0. IR has `meter_add`/`meter_tick`; state `$F3/$F4/$F5` matched every tick.
- **SFX 9:** event exact (id 9, tick, resource). Descriptor: channel slot offset `$0C` (noise channel `$03A3`), instrument row 72 at bank 8 `$9C32`, note/duration `$FF12-$FF13 = 37 2F`. Waveform synthesis is not reconstructed.
- **Music:** Room 0 song request `$899A[0]=$0B` (`$EFF0`); emitted as `music.start` tick 0 event; driver waveform not reconstructed.

### 5.7 Graphics and rendering

- **CHR-RAM:** 8,192 B statically reconstructed through the frozen Phase 7 room-0 scenario; pattern table `$0000` sprites, `$1000` background/HUD; byte-identical to original CHR snapshots at frames 899 and 1149 (SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`).
- **Background:** 60×24 tile indices + 15×6 attribute bytes from bank-2 map + bank-5 descriptors; frame-899 visible 32×24 tiles and 6×8 attributes match the emulator nametable exactly.
- **HUD:** 32×4 tilemap (row 24 marker `D2`; rows 25–27 static HUD data) + 8 attribute bytes; runtime overlays 4 score digits at row 3 cols 5–8 (`tile $D4+digit`) and 2 life icons (`$D3`) at row 3 cols 23–24 from `lives=$0582=2`; matches original HUD tiles/attributes exactly.
- **Player sprites:** expanded 64-frame × 2-flip metasprite table from `$E383`/`$D522`; direct and idle-composite paths verified against original OAM.
- **Scripted object:** 2×2 tiles `CF,D1,D0,D2` at `(world_x−left_edge, object_y−8)`, attr 1; draw-before-overlap visibility on trigger tick; flag bit controls subsequent disappearance.
- **Key decoration:** T13 record 9 (`$F5F3`, source `$8613` bank 3) → world X 100, screen Y 40, 2×2 tiles `E7,E9,E8,EA`, attr 0; scrolled with camera; matches OAM at checkpoints.
- **Palettes:** BG palette variant 0 = `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`; used sprite palettes 0–1 = `0D 0D 10 20 / 0D 0D 15 26`; both match original active frame palette. Unused sprite palette entries 2–3 differ due to original runtime/HUD palette effects (classified presentation difference).

---

## 6. Game IR v0.8.0

**Specification:** `docs/game-ir/GAME_IR_DESIGN.md`, `game-ir.schema.json`, `SEMANTICS.md`, `RESOURCE_FORMATS.md`, examples under `docs/game-ir/examples/`. Runtime schema copy at `src/game_ir/schema/game-ir.schema.json` is byte-identical (SHA-256 `8b24fb0a93e983657824155a98e2248a085df21613565661676226a422632d5a`).

### 6.1 Design principles

- **Data-oriented, language-independent JSON.** No Python/JS/C# expressions or code in the IR.
- **Versioned and strict.** `ir_version` checked (`0.8.x` accepted); JSON Schema Draft 2020-12 with `additionalProperties: false`; semantic cross-reference validator checks every variable/procedure/resource.
- **Deterministic.** 60 Hz fixed step; explicit 8/16-bit integer semantics; no floating point or wall clock; stable state hash.
- **Evidence-linked.** Variables, resources, scene scripts, behaviors, rendering and unresolved items carry evidence/provenance.
- **Separation of concerns.** Knowledge about the ROM lives in the Semantic Model; the reconstructed game lives in Game IR; presentation/audio adapters are separate.

### 6.2 Document shape

```json
{
  "ir_version": "0.8.0",
  "kind": "game-ir",
  "project": { "source_rom", "reconstruction", "coordinate_system", "timing", "display", "asset_base_dir" },
  "input": { "actions", "action_bit_positions", "sampling", "tick_order" },
  "state": { "variables": [ 59 typed variables ] },
  "resources": { "files", "palettes", "tilemaps", "sprite_tables", "animations", "tables", "decor", "audio" },
  "scenes": [ { "id": "room_0", "camera", "room_scripts", "out_of_scope", ... } ],
  "behaviors": { "tick": [ ... ], "procedures": { 12 procedures } },
  "audio": { "initial_music_event", "sfx_events", "waveform_status" },
  "rendering": { "layers", "hud_overlays", "sprite_sources", "oam_comparison_note" },
  "provenance": { "source_rom_sha256", "evidence_index", "reconstruction_method", "capture_policy" },
  "unresolved": [ 11 explicit items ]
}
```

Delivered IR: `vertical_slice/game_ir.json`, SHA-256 `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a`.

### 6.3 State variables

59 variables cover:
- frame counter, raw input, decoded input flags, direction request/active, acceleration, fractional X;
- player 16-bit world X + previous, screen X/Y + previous scratch, animation state/desired/index/tile/flip semantic, mode/submode, vertical velocity, grounded, air frames, lock/scratch, b5;
- scroll pending delta, ring/map column, fine scroll, boundary, left edge low/high, room width blocks;
- script flag word, pending pickup flag, fall counter;
- semantic score (mapped to 4 BCD-like tile bytes), last SFX id, meter value/display/timer, lives (`$0582`);
- ephemeral scratch variables used by procedures.

Every non-ephemeral write is masked to its declared width. Semantic variables without one-to-one RAM bytes document their mapping (e.g. score tile encoding, `anim_flip` vs original scratch `$BA`).

### 6.4 Instruction set and behavior model

- **Generic instructions:** `set`, `add/sub`, `and/or/xor`, `shl/shr/asr`, `neg`, structured `if/else`, `while/break`, `call/return`, `emit`, `sample_input`.
- **Semantic/domain instructions:** `scroll_stream`, `collision_pixel`, `anim_script_byte`, `table_lookup`, `score_add`, `meter_add`, `meter_tick`, `play_sfx`.
- **Procedures (12):** `set_animation_state`, `animation_step`, `request_animation_state`, `scroll_follow`, `fine_scroll_correction`, `horizontal_move`, `sync_screen`, `apply_vertical`, `land`, `player_update`, `meter_tick`, `room_scripts`.
- **Guards:** loop limit 10,000, call depth 64, out-of-range table/animation lookup raises `GameIrRuntimeError` (no silent defaults). Out-of-scope branches emit `unresolved_behavior` events.
- **Rendering is declarative:** layers, HUD overlays (score digits/repeated tile), metasprite source (with `idle_composite`), scripted object quads (with flag mask and trigger-frame visibility), static decor quads.

### 6.5 Validation results

`vertical_slice/schema_validation.json`:

- shipped Game IR: **0 JSON Schema errors, 0 semantic reference errors**;
- minimal example `docs/game-ir/examples/minimal_game_ir.json`: **0 schema errors**;
- schema copies identical: **true**.

---

## 7. Resource Extraction

Tool: `tools/game_ir/extract_assets.py` (ROM-only; no capture input). Output: `assets/` and `resource_manifest.json`; copied to `vertical_slice/assets/`.

| Resource | File(s) | Source/provenance summary |
|---|---|---|
| `chr.room0` | `graphics/chr_room0.bin` (8,192 B) | Frozen Phase 7 static room-0 scenario; byte-identical to emulator CHR at frames 899/1149. |
| `tilemap.room0.tiles` | `tilemaps/room0_tiles.bin` (1,440 B) | 60×24 tiles from bank-2 map `$8001` + 17-byte descriptors bank 5 `$8001`. |
| `tilemap.room0.attrs` | `tilemaps/room0_attributes.bin` (90 B) | Descriptor byte 16 per map block (15×6). |
| `collision.room0` | `tilemaps/room0_collision.bin` (1,440 B) | Descriptor class/group + bank-1 aux mask `$B9AA`, equivalent to `$DF48`. |
| `tilemap.hud.tiles` | `tilemaps/hud_tiles.bin` (128 B) | Row 24 marker `D2` + fixed ROM `$D24F-$D2AE`; runtime score/life overlays. |
| `tilemap.hud.attrs` | `tilemaps/hud_attributes.bin` (8 B) | Fixed ROM `$D2D3-$D2DA`. |
| `palette.room0_bg` / `_sprites` | `palettes/*.json` | Bank-1 palette block `$B983-$B9A9` variant 0; `$C19F/$C1D0` + `$B980-$B982`; presentation RGB separate. |
| `sprites.player_metasprites` | `sprites/player_metasprites.json` | 64 frames × flip from `$E383` table via `$D522` engine semantics (expanded parts with signed dx/dy, tile, attr). |
| `animations.player` | `sprites/animations.json` | 32 states from `$D151` pointer table + scripts `$D191+`; step interval 4. |
| `table.move_speed` | `metadata/move_speed_table.json` | 49-entry u8 table bank 0 `$86F5-$8725`. |
| `decor.room0` | `metadata/room0_decor.json` | T13 record 9 (`$F5F3`, source `$8613` bank 3) key decoration world X `$64`, screen Y `$28`, tiles E7-EA. |
| `audio.sfx_9` / `audio.music_song_11` | `audio/*.json` | SFX id 9 descriptor (`$F98D`, `$F9AE`, `$9C32`, `$FF12`); Room 0 song 11 request (`$899A[0]=$0B`). |
| raw evidence | `raw/room0_{map,descriptors,collision_aux,header}.bin` | Direct ROM slices for audit/re-derivation (90 / 1,700 / 32 / 22 B). |

Every manifest record includes ROM SHA-256, source bank/CPU/file offset, original/decoded format, decoded size, destination, SHA-256, decoding method, evidence refs, completeness and confidence. Total: **20 resources**. Extraction is deterministic: isolated rerun reproduces every file byte-for-byte.

---

## 8. Independent Runtime

### 8.1 Structure

| Component | Location | Responsibility |
|---|---|---|
| Loader/validator | `src/game_ir/loader/` | JSON load, schema validation, semantic cross-reference validation, version gate, scenario input expansion. |
| Engine | `src/game_ir/runtime/engine.py` | Variable store, instruction interpreter, conditions, procedures, semantic ops, input sampling, events, state hash, trace snapshots. |
| Resource manager | `src/game_ir/systems/resources.py` | Path resolution, SHA-256/size verification, tilemap/collision/palette/metasprite/animation/table/audio loading. |
| Renderer | `src/game_ir/systems/render.py` | Software RGB renderer (stdlib PNG writer), semantic OAM builder (background/HUD/overlays, direct/idle-composite player, scripted quads, static decor). |
| Audio | `src/game_ir/systems/audio.py` | Headless sink; optional approximate SFX-9 cue (clearly labelled). |
| Headless adapter | `src/game_ir/adapters/headless.py` | Deterministic replay, snapshots, events, hashes, checkpoint PNGs. |
| Pygame adapter | `src/game_ir/adapters/pygame_adapter.py` | Optional 60 Hz interactive window (arrows move, Z/Space jump, Enter Start, R reset, Esc quit), `--demo` replay. |
| Launch entry | `runtime/run_vertical_slice.py` | CLI front-end (`--headless`, `--ticks`, `--render-dir`, `--trace-out`, `--demo`, `--frames`). |

### 8.2 Independence

- No `rom_inspector` imports, no ROM path references, no emulator invocations in runtime code; verified by test.
- Only Python stdlib + `jsonschema` required; `pygame` optional.
- Tested from a temp working directory with no `PYTHONPATH` and no ROM access.
- Interactive adapter smoke-tested under dummy SDL video/audio; headless path is the verification path.

### 8.3 Determinism

- Integer arithmetic, fixed tick order, explicit event ordering, no randomness/clock dependency.
- Headless replay of 250 ticks yields final state SHA-256:
  `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`.
- Repeated runs produce identical state hashes and event lists.

### 8.4 Runtime command

```powershell
python runtime/run_vertical_slice.py --headless
```

Outputs: ticks 250; final state hash; score 8; flag word 254; world X 32; screen X 34; screen Y 144; 8 sounds; 4 score events; 2 emits (`script_object.triggered` tick 53, `hud.refresh` tick 194).

---

## 9. Differential Verification

### 9.1 Reference capture

- **Emulator:** MesenCE 2.2.1 (`--testRunner --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true`).
- **Input:** natural Start 620–623, Start 820–823, Left 900–952, A 948–952; no state/RAM injection.
- **Artifacts (75):** `capture.lua`, `states.ndjson` (1,150 frames), `events.ndjson`, checkpoint OAM/palette/nametable/PPU/RAM snapshots, CHR at 899 & 1149, manifest with SHA-256s.
- **Determinism:** two independent MesenCE processes (exploratory `captures/ref-explore-06/` and official `verification/reference/`) produced identical values on all common state fields across all 1,150 frames; official adds `$0582` lives.
- **Reproducibility script:** `tools/game_ir/run_reference_capture.py` + `capture_reference.lua.tmpl`.

### 9.2 Comparison method

`tools/game_ir/verify_slice.py` replays the scenario in the Game IR runtime from statically derived initial state, then compares:

1. **State:** semantic variables auto-mapped via declared `ram_address`/`ram_address_high` to original RAM fields; `score` decoded from original 4 tile bytes `$03E2-$03E5` (`$D4+digit`).
2. **Events:** original hook events (`$F98D`, `$D3F4`, `$917A`) vs runtime sound/score/flag events.
3. **OAM:** 13 checkpoints — player (incl. idle composite and flip), active/inactive scripted object (incl. trigger-frame rule), key decoration — matched as exact record blocks `(Y, tile, attr, X)`.
4. **Graphics semantics:** CHR hash; visible background 32×24 tiles + 6×8 attributes at frame 899; HUD 4×32 tiles + 8 attributes incl. score/lives; BG palette and used sprite palettes; unused palette entries classified separately.
5. **Mismatch classification:** every difference assigned one of `RECONSTRUCTION_ERROR`, `RUNTIME_ERROR`, `TIMING_DIFFERENCE`, `PRESENTATION_DIFFERENCE`, `UNKNOWN_ORIGINAL_BEHAVIOR`, `ACCEPTED_LIMITATION`.

### 9.3 Results

**Overall mandatory verification: PASS (`all_mandatory_checks_match: true`)**

| Check | Result |
|---|---|
| State | 45 mapped fields × 251 ticks = **11,295 checks, 0 mismatches** |
| Sound events | 8 SFX-9 events at ticks `95,103,111,119,127,135,143,151` — exact |
| Score events | ticks `92,93,94,95`, amount 2, score `2,4,6,8` — exact |
| Flag toggle | tick 53 (`script_object.triggered`, entry 0, world_x 84, flag word 254) — exact |
| Unresolved events | none |
| OAM | Player, object, key blocks exact at all 13 checkpoints; object present on trigger tick and absent afterwards |
| CHR-RAM | Asset hash = emulator snapshots at frames 899 and 1149 |
| Background | 768 tiles, 48 attributes — 0 mismatches |
| HUD | 128 tiles (incl. `0000` score and 2 life icons), 8 attributes — 0 mismatches |
| Palettes | BG 16 entries match; used sprite palettes 0–1 match |
| Final state | score 8, flag `0xFE`, world X 32, screen X 34, screen Y 144, runtime SHA-256 `33d749…8140` |

### 9.4 Classified differences

| ID | Classification | Description |
|---|---|---|
| DIFF-01 | PRESENTATION_DIFFERENCE | Unused sprite palette entries 2–3 change during original runtime due to per-frame/HUD palette effects; entries used by reconstructed sprites match. |
| DIFF-02 | PRESENTATION_DIFFERENCE | Original OAM includes hidden HUD sprite groups, F2CD overlay sprites, and an unidentified animated decorative sprite (X=12,Y=109, tiles 4F–52); omitted from semantic OAM matching. |
| DIFF-03 | PRESENTATION_DIFFERENCE | Original screenshots use a different RGB mapper from runtime presentation palette; NES colour indices/tile identity/OAM match. |
| DIFF-04 | ACCEPTED_LIMITATION | APU waveform synthesis not reconstructed; sound/music events exact, optional presentation cue approximate. |
| DIFF-05 | PRESENTATION_DIFFERENCE | F2CD HUD nametable/sprite mutations after `$F328` not reproduced; semantic HUD score digits update correctly. |

No `RECONSTRUCTION_ERROR`, `RUNTIME_ERROR`, `TIMING_DIFFERENCE` or `UNKNOWN_ORIGINAL_BEHAVIOR` mismatch was observed.

### 9.5 Tamper sensitivity

`tests/game_ir/test_differential.py::test_verifier_detects_tampered_runtime_behavior` alters jump velocity constant in a copy of the IR (`0xF0→0xEE`), reruns verification, and confirms it returns failure with nonzero state mismatches — demonstrating the comparison is not vacuous.

---

## 10. Automated Tests and Quality Gates

| Suite | Tests | Result |
|---|---|---|
| Existing repository baseline | 276 | **passed** |
| New Phase 8 `tests/game_ir/` | 24 | **passed** |
| **Total** | **300** | **300 passed, 0 failed** |

New test coverage:

- **Extraction:** manifest hashes/sizes, CHR = Phase 7 reference, ROM source address slices, tilemap/collision/palette/HUD/metasprite/animation/audio constants, isolated deterministic re-extraction.
- **Game IR:** schema validity, malformed document rejection, version gate, undefined variable/process/resource rejection, missing/corrupt asset rejection, deterministic builder match, runtime isolation.
- **Runtime:** initial state, input decode, full movement/jump/collision/interaction timeline, wall/table collision constraints, animation stepping, HUD score/lives overlay, semantic OAM, renderer dimensions/content, deterministic replay, headless CLI smoke test without ROM/emulator, undefined-variable runtime error.
- **Differential:** reference manifest/artifact hashes, existing comparison pass, isolated re-verification pass, tamper detection.
- **Preservation:** ROM hash, all 1,146 baseline hashes unchanged, 182 protected Phase 5–7 files unchanged, runtime has no ROM/emulator dependency.

Test log: `test_run.log`; summary: `test_results.phase8.json`.

---

## 11. Preservation and Integrity

- **Baseline:** `preservation_baseline.sha256.json` — 1,146 pre-existing files; exclusions: `__pycache__/`, `.pytest_cache/`, `*.pyc`, `output/semantic-model-v2/phase-8/`.
- **Verification:** `preservation_verification.json` — **status passed**; 1,146 unchanged, 0 modified, 0 missing; protected Phase 5–7: 182/182 unchanged; frozen Phase 6 `chr_ram_timeline.py` unchanged; ROM unchanged.
- **Scope:** `PRESERVATION_SCOPE.md`; **new files:** `new_files.sha256.json` (263 additive files including this holistic report; the manifest excludes itself).
- No Phase 5–7 source/test/model/schema/report/capture was modified. No original ROM, earlier capture, or external experiment data was touched.
- MesenCE ran with `--doNotSaveSettings` and wrote only into Phase 8's `verification/reference/`.


---

## 12. Known Limitations and Unresolved Behavior

Documented in `game_ir.json` `unresolved` (U01–U11), reconstruction report §4 and acceptance report §4:

| Area | Classification | Detail / impact |
|---|---|---|
| Player mode `$AA!=0` | OUT_OF_SCOPE | Alternate state machine not entered in slice; runtime emits `unresolved_behavior` if encountered. |
| Submode `$AE==2` | OUT_OF_SCOPE | Alternate jump path never entered; guarded. |
| `$03C9` auto-move / `$03CB` reverse scroll | OUT_OF_SCOPE | Both zero throughout slice; not modeled. |
| Room exits/transitions/special rooms | OUT_OF_SCOPE | Not in slice; screen Y outside `[0x1C,0xBE)` emits `unresolved_behavior`. |
| APU waveform synthesis (SFX 9, music 11) | ACCEPTED_LIMITATION | Events exact; optional presentation SFX cue is approximate. |
| F2CD HUD sprite/NT side effects | PRESENTATION_DIFFERENCE | HUD score digits themselves match. |
| Per-frame raster palette writes / unused sprite palettes 2–3 | PRESENTATION_DIFFERENCE | Used palettes match exactly. |
| Unidentified animated decorative OAM sprite (X=12,Y=109, tiles 4F–52) | UNKNOWN | Visual decoration only; excluded from semantic OAM comparison. |
| `$BA` scratch shift / OAM clipping edge cases | ACCEPTED_LIMITATION | Semantic flip/offsets validated on on-screen checkpoints. |
| Scroll map cursor `$52`, VRAM queue `$03E7/$03E8`, ring nametable layout | PRESENTATION_DIFFERENCE | Gameplay scroll state modeled exactly; renderer draws direct from world tilemap. |
| Room-0 handler 3 object (world X `$0164`, Y `$2E`) | ACCEPTED_LIMITATION | Encoded for completeness; naturally unreachable by Room-0 jump height (requires screen Y 53–72; min jump Y 140). |

---

## 13. Reproducibility

Full environment, commands and determinism notes are in `REPRODUCIBILITY.md`. Summary:

| Tool | Version/path |
|---|---|
| OS | Windows 11 Pro (10.0.26300), Git Bash/PowerShell; not a Git worktree |
| Python | 3.13.14 |
| jsonschema | 4.26.0 |
| pytest | 9.1.1 |
| Pillow | 12.3.0 (not required by runtime) |
| pygame | 2.6.1 (optional interactive adapter) |
| MesenCE | 2.2.1, `../mesence-recon/dist/mesen-nightly/Mesen.exe`, exe sha256 prefix `ad982b4613e8847b`, core DLL prefix `e231c3f7ab496aed` |
| FCEUX | 2.8.1 available; only its presentation palette file is used |
| Ghidra | 12.1.4 available; not invoked in Phase 8 |
| Java | Adoptium JDK 21 available; not invoked |

Key commands:

```powershell
# Full test suite (expect 300 passed)
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q

# Independent headless runtime
python runtime/run_vertical_slice.py --headless

# Differential verification against shipped reference
PYTHONPATH=src python tools/game_ir/verify_slice.py

# Re-extract / rebuild / re-capture
PYTHONPATH=src python tools/game_ir/extract_assets.py
python tools/game_ir/build_vertical_slice.py
python tools/game_ir/run_reference_capture.py
```

Determinism facts:
- Isolated re-extraction reproduces all 20 asset files byte-for-byte.
- Isolated IR rebuild reproduces `game_ir.json`, `scenario.json`, `resource_manifest.json` byte-for-byte.
- Repeated headless runtime runs produce identical state hashes and events.
- Two independent MesenCE runs matched on all common state fields across 1,150 frames.
- Schema/reference validation: 0 errors; schema copies identical.

---

## 14. Deliverables Map

All under `output/semantic-model-v2/phase-8/` unless otherwise noted:

### A. Research and selection
- `IMPLEMENTATION_PREFLIGHT.md`
- `vertical_slice_candidates.json`
- `VERTICAL_SLICE_SELECTION.md`
- `vertical_slice_dependency_graph.json`
- `vertical_slice_observations.json`
- `vertical_slice_runtime_trace_manifest.json`
- `VERTICAL_SLICE_RECONSTRUCTION_REPORT.md`
- **`PHASE8_HOLISTIC_REPORT.md` (this unified report)**

### B. Game IR
- `docs/game-ir/GAME_IR_DESIGN.md`
- `docs/game-ir/game-ir.schema.json` (identical runtime copy in `src/game_ir/schema/`)
- `docs/game-ir/SEMANTICS.md`
- `docs/game-ir/RESOURCE_FORMATS.md`
- `docs/game-ir/examples/minimal_game_ir.json` (schema-valid full example)
- `docs/game-ir/examples/room0_slice_excerpt.json`
- `vertical_slice/game_ir.json`
- `vertical_slice/scenario.json`
- `vertical_slice/schema_validation.json`
- `src/game_ir/` (loader, model, runtime engine, systems, adapters)
- `runtime/run_vertical_slice.py`

### C. Resources
- `assets/` (20 files) + `resource_manifest.json`
- `vertical_slice/assets/` + `vertical_slice/resource_manifest.json`

### D. Runtime documentation
- `RUNTIME_ARCHITECTURE.md`
- `RUNTIME_USER_GUIDE.md`
- `vertical_slice/README.md`
- `vertical_slice/renders/` (checkpoint PNGs)

### E. Verification
- `verification/reference/` (capture.lua, states.ndjson, events.ndjson, 75 artifacts, reference_manifest.json)
- `verification/original_reference_manifest.json`
- `verification/input_sequence.json`
- `verification/checkpoints.json`
- `verification/comparison_results.json`
- `verification/DIFFERENTIAL_VERIFICATION_REPORT.md`
- `verification/runtime_states.ndjson`
- `captures/` (exploratory natural-input calibration captures)
- `tests/game_ir/` (24 tests)
- `tools/game_ir/` (extract_assets.py, build_vertical_slice.py, capture_reference.lua.tmpl, run_reference_capture.py, verify_slice.py)

### F. Integrity
- `preservation_baseline.sha256.json`
- `preservation_verification.json`
- `PRESERVATION_SCOPE.md`
- `new_files.sha256.json`
- `evidence/evidence_index.json`
- `test_results.phase8.json`, `test_run.log`

### G. Reports
- `PHASE8_RESEARCH_REPORT.md`
- `IMPLEMENTATION_SUMMARY.md`
- `ACCEPTANCE_REPORT.md`
- `REPRODUCIBILITY.md`
- `PHASE8_HOLISTIC_REPORT.md` (this document)

---

## 15. Acceptance Criteria Matrix

| ID | Criterion | Status | Basis |
|---|---|---|---|
| AC-01 | Preflight completed successfully | **PASS** | `IMPLEMENTATION_PREFLIGHT.md`; hashes, baseline, tests, model, tools, inputs, isolation, reproducible scenario. |
| AC-02 | Vertical slice selected using documented comparative reasoning | **PASS** | 5 candidates scored; CAND-C selected with rationale. |
| AC-03 | Original scenario reconstructed using static and runtime evidence | **PASS** | Disassembly + natural-input capture + observation ledger + dependency graph. |
| AC-04 | Mandatory behaviors have explicit evidence and confidence classifications | **PASS** | 15 observations OBS-01..15; IR evidence fields; reconstruction report §2/§4. |
| AC-05 | Versioned, language-independent Game IR specification exists | **PASS** | v0.8.0 JSON Schema + design/semantics/resource docs; no host code. |
| AC-06 | Actual vertical slice represented in Game IR | **PASS** | 1 scene, 59 vars, 12 procedures, 2 room scripts, rendering, audio, 11 unresolved items. |
| AC-07 | Game IR passes schema validation | **PASS** | 0 schema errors, 0 semantic reference errors; examples validate. |
| AC-08 | All referenced assets exist and hashes verified | **PASS** | Manifest + ResourceManager hash/size checks + tests. |
| AC-09 | All required resources have provenance | **PASS** | 20 resources with ROM/bank/CPU/offset/format/method/evidence/completeness/confidence. |
| AC-10 | Independent runtime loads and executes Game IR | **PASS** | `src/game_ir/`, `runtime/run_vertical_slice.py`; headless 250-tick run. |
| AC-11 | Runtime requires neither ROM nor emulator | **PASS** | No imports/paths; tested from temp cwd with no ROM access. |
| AC-12 | Deterministic headless execution | **PASS** | Repeated runs equal state hashes/events; fixed final hash. |
| AC-13 | Meaningful gameplay behavior + verifiable state change | **PASS** | Walk/jump/collision, flag `FF→FE`, anim `0x1C`, score 0→8, 8× SFX 9, landing y=144, clamp X=32. |
| AC-14 | Original emulator reference capture exists and is reproducible | **PASS** | MesenCE natural-input capture with script/manifest; two-run common-field determinism. |
| AC-15 | Differential verification performed | **PASS** | 11,295 state checks, event/OAM/graphics comparisons, report. |
| AC-16 | Mandatory checkpoints match or discrepancies classified | **PASS** | 0 mismatches mandatory; 5 classified presentation/limitation differences. |
| AC-17 | Full existing test suite passes | **PASS** | 276 passed, 0 failed. |
| AC-18 | New tests pass | **PASS** | 24 passed, 0 failed; total 300. |
| AC-19 | Protected Phase 5–7 artifacts unchanged | **PASS** | 182/182 unchanged; full baseline 1,146/1,146. |
| AC-20 | Extraction and runtime reproducible | **PASS** | Isolated byte-identical extraction/build; deterministic runtime; capture determinism. |
| AC-21 | Known limitations and unresolved behavior documented | **PASS** | IR unresolved U01–U11; reports; runtime guards. |
| AC-22 | Foundation for subsequent reconstruction | **PASS** | General scene/tilemap/collision/entity/behavior/animation/audio/render architecture, validated pipeline, tests, next steps. |

No criterion is PARTIAL, FAIL, or NOT RUN.

---

## 16. Conclusion and Recommended Next Steps

Phase 8 achieved its objective: a **complete, independently executable, differentially verified vertical slice** of the original Dizzy ROM. The reconstructed Room 0 scenario executes in a new runtime from extracted assets and a declarative Game IR — without the ROM or any NES emulator — and reproduces the original game's movement, collision, camera behavior, scripted object interaction, state change, animation, score and sound events frame-for-frame. Every mandatory check matched the original emulator reference; all deviations are explicitly classified presentation differences or accepted limitations.

### Recommended next steps

1. **Expand within Room 0:** walking right to the door, additional natural object interactions, explicit room exit/transition validation.
2. **Generalize Game IR:** native scene-switch/transition operations, entity tables, and a reusable script expansion mechanism (currently room-0 script records are expanded by the builder into IR instructions).
3. **Verify more naturally reachable rooms:** apply the same natural-input capture + state-mapping + OAM/graphics comparison methodology to other rooms, using Phase 7 static operation discovery.
4. **Audio promotion:** once APU driver work is in scope, replace event-only SFX/music with stream/waveform playback while preserving the already-verified event contract.
5. **Multi-object sequences:** only after natural reachability and interaction rules are established for those objects/rooms.

---

*This holistic report synthesizes the detailed Phase 8 artifacts. Authoritative machine-readable evidence remains in `verification/comparison_results.json`, `vertical_slice/game_ir.json`, `resource_manifest.json`, `preservation_verification.json`, and the reference capture artifacts. Any conflict between this narrative and machine artifacts should be resolved in favor of the machine artifacts and investigated.*
