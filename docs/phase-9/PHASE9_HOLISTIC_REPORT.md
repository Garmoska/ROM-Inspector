# Phase 9 — Holistic Report: Game IR Generalization and Second Gameplay Scenario

**Project:** RetroGame Factory / ROM Inspector — DIZZY ROM Reconstruction  
**Phase:** 9 — Game IR Generalization and Second Gameplay Scenario  
**Date:** 2026-12-25  
**Status:** **PASSED — verified multi-scene natural-input scenario**  
**Target ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**ROM format:** NES 2.0, mapper 71 submapper 0, 16 × 16 KiB PRG banks, 8 KiB CHR-RAM, vertical mirroring

---

## 14.1 Executive Summary

**Objective.** Turn Game IR from a format demonstrated by one reconstructed Room 0 slice into a general, evidence-backed representation of multiple gameplay situations, demonstrated by at least one additional naturally reachable gameplay scenario verified independently against the original game.

**Implemented.** A complete natural-input scenario and an additive **Game IR v0.9.0** extension were built:

1. **Scenario:** From the canonical Room 0 interactive state (frame 899), the player climbs the furniture to the wooden beam, picks up the T13 key (B), walks/falls to the right door, presses B to use the key (arming the door, +2 score, SFX 12), waits for the inventory/action queue to clear, presses B again, and transitions naturally to **Room 0x0E** (frame 1571, tick 672). The ordinary room-change loader streams graphics/scroll state over 14 blocking ticks; the runtime then observes stable Room 0x0E idle through tick 850 (frame 1749).
2. **Game IR v0.9.0 (additive; v0.8.0 preserved):** multi-scene documents (`room_id`, per-scene collision/rendering), `world_objects` (T13 key), `scene_transitions` (the `$A5E1` record 0 trigger), `item_use_rules` (key opens door), declarative `scene_load` config with multi-tick loader milestones, scene/sprite layer selection, `world_object_quad` rendering, scene-scoped collision sentinel, 16-bit camera-left sync, low-byte horizontal collision direction, and the Phase 8 `$0582` semantic correction.
3. **Runtime:** new semantic operations for scene transition checks, item use, inventory queue timing, T13 world-object pickup, and room-load milestones; generic 16-bit sync and current-scene collision; multi-scene renderer. Runtime remains pure Python, deterministic, headless, and independent of ROM/emulator/Ghidra/ROM Inspector.
4. **Resources:** 33 extracted resources (the 20 Room 0 resources reused byte-for-byte from Phase 8 plus 13 Room 0x0E/SFX additions) with full provenance and hashes; extraction reproduces byte-for-byte in a clean directory.
5. **Verification:** Natural-input MesenCE capture (fixed controller windows only, no state/RAM injection) repeated in two independent processes with identical states/events. Differential verification:
   - **59,570** state checks (70 mapped fields × 851 ticks): **0 mandatory mismatches**, **3 classified timing differences** (`scroll.map_col` transient during load frames 1572–1574); all other 59,567 checks exact.
   - Exact sound/score/key-pickup/item-use/transition events; exact semantic OAM at 18 checkpoints (36 present blocks + 21 absence checks); exact CHR hashes, background tiles/attributes (except 18 tiles + 12 attribute palette entries of the classified door-opening overlay at frame 1570), HUD rows 25–27 (one classified HUD-refresh timing tile), HUD attributes and used palettes.
   - **Tests:** 300 baseline + 32 new = **332 passed, 0 failed**.
   - **Preservation:** 1,410 baseline files → 1,401 unchanged, 9 intentional shared IR doc/infrastructure modifications, 0 missing/unexpected; all **414** Phase 5–8 output artifacts unchanged; ROM unchanged.

**Explicit limitations.** Room 0x0E per-frame T02 handlers and off-screen T13 objects are not modeled; Room 0x0E collision is extracted but not exercised during the post-entry idle window; APU waveform synthesis for SFX 12/15 and music is not reconstructed; door-opening nametable overlay, HUD top-border row 24 post-scroll, unused Room-0 sprite palettes 2–3, transient CHR/nametable load streaming, and the Room-0x0E handler song-8 request at tick 792 are classified presentation/out-of-scope differences; three load-streaming `scroll.map_col` ticks are classified timing differences. Phase 8's misattribution of `$0582` to HUD lives is documented and corrected in v0.9.0 without rewriting the v0.8.0 artifact.

---

## 14.2 Preflight and Baseline

Full detail: `output/semantic-model-v2/phase-9/IMPLEMENTATION_PREFLIGHT.md`.

- **Git:** repository is not a Git worktree (`git` state unavailable); preservation uses SHA-256 manifests.
- **Baseline commit/state:** Phase 8 accepted state. Phase 8 Game IR SHA-256 `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a`; Phase 8 holistic report SHA-256 `ade38728891f0de248c7bdf5ac5cc5fe4c04cbd776ab5ff8f01cc80231d5a020`.
- **Baseline tests:** **300 passed** (`python -m pytest -p no:cacheprovider --override-ini addopts= -q`).
- **Phase 8 baseline execution:** `python runtime/run_vertical_slice.py --headless` → ticks 250, final hash `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`, score 8, flag 254, world X 32, screen X 34, Y 144, 8 SFX-9, 4 score events. Re-verified unchanged after all Phase 9 changes.
- **Environment:** Python 3.13.14, jsonschema 4.26.0, pytest 9.1.1, Pillow 12.3.0; MesenCE 2.2.1 at `../mesence-recon/dist/mesen-nightly/Mesen.exe`; FCEUX 2.8.1 present (no new use); Ghidra not needed.
- **Phase 9 preservation baseline:** `preservation_baseline.sha256.json` — **1,410 files**, including **414** Phase 5–8 output artifacts; excludes caches and the new Phase 9 output/doc directories. Hash `2a03762da357efd5ef763165e42d96e2ebffe13bafd45508842bbdd93c014dc4`.
- **Pre-existing tools:** Phase 8 extraction/builder/capture/verifier infra under `tools/game_ir/` and runtime under `src/game_ir/` inspected and reused.

---

## 14.3 Scenario Selection

Candidate comparison is recorded in `output/semantic-model-v2/phase-9/scenario/scenario_candidates.json` (hash `241db0fa…`). Criteria: static evidence, natural reachability, capture reproducibility, new architectural value, asset availability, verification feasibility, risk.

| ID | Candidate | Natural reachability evidence | Decision / reason |
|---|---|---|---|
| **P9-CAND-A** | **Room 0 key acquisition → door key use → Room 0x0E transition** | **OBSERVED** with natural controller input from boot (probe-06 frame 1571; official capture/repeat) | **SELECTED.** Maximizes new architecture (world object, inventory queue, item use, scripted transition, multi-tick load, multi-scene resources/rendering) with bounded assets and deterministic repeatability. |
| P9-CAND-B | Room 0 door B interaction without key | OBSERVED (probe-01): enters action state `$10/$11`, no transition because `$073D[0]=0` | Rejected as primary; subsumed as negative control inside selected scenario. |
| P9-CAND-C | Room 0 bottom exit to special room `$7A` | Static exit threshold `screen_y >= $C0` (192), floor solid at y=176 | Rejected: not naturally reachable; only static table evidence. |
| P9-CAND-D | Room 0 handler-3 high object | Requires screen Y 53–72; minimum reachable jump height ~140 (Phase 8 U11) | Rejected: not naturally reachable. |
| P9-CAND-E | Room 0 B-button/action animation only | OBSERVED as part of selected scenario | Rejected as primary: too little new state/resource scope alone. |
| P9-CAND-F | State-injected Room 0→0x0E transition (Phase 7 Experiment B style) | State injection only | Rejected: a natural path was proven; injection unnecessary and would lower evidence quality. |

**Reachability classification:** `natural_input_no_state_injection`. Boot uses Start 620–623 and Start 820–823; all later inputs are ordinary controller windows. No `emu.write`, save state, RAM mutation, or state snapshot is used by the capture script.

---

## 14.4 Original-Game Investigation

### 14.4.1 Capture setup and inputs

- Tool: MesenCE 2.2.1 headless `--testRunner --timeout=180 --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true`.
- Script: `tools/game_ir/capture_phase9.lua.tmpl` (rendered to `verification/reference/capture.lua`). Logs state at endFrame for frames 1..1749 (95 RAM fields), hooks events, and snapshots OAM/palette/nametable/PPU/CHR/RAM at 24 checkpoints.
- **Fixed input windows (frames):** Start 620–623, Start 820–823; Right 900–956; A+Right 957–981; A+Left 982–1010; Left 1011–1042; A 1043–1100; Left 1108–1150; A+Left 1152–1174; Left 1175–1205; B 1207–1208; Right 1237–1431; B 1453–1454; B 1549–1550; neutral thereafter.
- Scenario mapping: **runtime tick k ↔ original endFrame 899 + k**; 850 ticks (frames 899..1749).
- Artifacts: **147** files in `verification/reference/` with manifest hash `f58122ae8aefa30264d708f69cf1b80703b8bc91540cd124db8b5ed85daeec0e`; an identical repeat capture exists in `verification/reference-repeat/`.
- `states.ndjson` SHA-256 `9b29746d343cb94b226705eeb287109d4e098d7220964a1a64d8c69214cac76b` and `events.ndjson` SHA-256 `124928cfe22e393bc96884c0be41825725141a39414d079c2ed1ed6bc0b5d19b` are byte-identical across the two runs.

### 14.4.2 Observed timeline (original game)

| Tick | Frame | Event / behavior |
|---:|---:|---|
| 0 | 899 | Room 0 interactive state: world X 160, screen (128,176), left edge 32, score 0, flag word 255, `$0582=2`, key object active in T13 slot 4 (record 9, object index 4), queue A `[0,1,2,3]`, guard `$059A=$FF`. |
| 308–309 | 1207–1208 | B pressed on the beam → state `$10` (use/interact animation; script bytes masked with bit 6 flip: tile 19, flip `$80`). |
| 331 | 1230 | State `$10` index 6; key still active, player at (106,56), left edge 0. |
| **332** | **1231** | Animation script transitions to state `$11` index 0; T13 object interaction overlaps key → `$8B22`/`$F2B0`: key inactive, queue slot 0 A=4/B=9, timer0 starts 1 then increments to 2, F2=2, SFX 12 (`$F98D`). Key is drawn on the pickup tick (draw-before-overlap). |
| 355/379/403 | 1254/1278/1302 | 25-frame queue shifts move (A=4,B=9) to slots 1, 2, 3; timers cascade; `$059A=$FF` prevents slot-2 shift from restarting timer 3. |
| 408–575 | — | Player walks/falls right across furniture/beam to the door; world X reaches 431, screen Y 176, grounded. |
| **576** | **1475** | B press at door: state `$11` index 0, F2=0 → `$A54D` transition check fails (visited flag 0); key-use path `944A/A199 → F2BC → 8BC0 → 8C19 → 8C80`: SFX 12, `$073D[0]=1`, two deferred `$9754` records (tail `0D 04 2C 34`), score +2 (`$D3F4 A=2,Y=3`). All four queue timers set to 1; F2=1. `$0582` had changed 2→3 at frame 1252 (ambient state; HUD icons unchanged). |
| 600 | 1499 | Queue shift clears slot 3. F2 reaches 0 at tick 648. |
| 650–651 | 1549–1550 | Second B press starts state `$10`; at tick 671 state `$10` index 6. |
| **672** | **1571** | Animation reaches state `$11` index 0. `$A54D` succeeds: room=14, world X=720, screen Y=184, state=0, fine=0, `$03C6=1`, SFX 15; `$83F2` room change; first-visit reward `$F8E6` adds +10 (score 12); `F883` dispatch; `$C500` load begins. Frame counter freezes at 161. |
| 673 | 1572 | Header/milestone 1: width 78, start coord `$80/$80`, spawn-adjust cleared, T02 start/end 54/63, ring 32, fine 0. Original column stream is mid-flight (`map_col=20`). |
| 674–675 | 1573–1574 | Original stream progresses `map_col=22`, then 25 (cycle-dependent). |
| **676** | **1575** | Scroll centering completes: map_col 26, ring 34, fine 16, left 592, screen X 128, pending/boundary 0. |
| 685 | 1584 | `$C500` completion effects: saved position `$03BF-$03C1 = (208,2,184)`; queue A reset `[0,1,2,3]`, B zero; HUD/T13 setup. `D3F4 A=0` display refresh (no score change). |
| 686 | 1585 | `$074B=1` (room ready), loading ends; frame remains 161. |
| 687 | 1586 | Normal loop resumes (frame 162); idle animation runs; Room 0x0E per-frame T02 handlers start (unmodeled in IR). |
| 792 | 1691 | Unmodeled Room 0x0E handler requests song 8 (`$EFF0`); no mapped gameplay effect. |
| 850 | 1749 | Final: Room 0x0E, world X 720, screen (128,184), score 12, flag word 255, visited flag 0=1, room ready=1, left 592, map/ring/fine 26/34/16. |

### 14.4.3 Reproducibility and determinism

- Two independent MesenCE processes produced byte-identical `states.ndjson` and `events.ndjson` (all 1,749 rows, 3,007 events).
- No nondeterministic behavior was observed in the scenario. The only timing-sensitive detail is the original C500 column-streaming pace across frames 1572–1574 (map_col 20/22/25); its final state is deterministic and exact.
- Capture bytes are verification-only; no capture byte is used in Game IR or resource extraction.

---

## 14.5 Game IR Changes

### 14.5.1 Versions and compatibility

- Previous: **Game IR v0.8.0** (Room 0 slice), preserved unchanged at `output/semantic-model-v2/phase-8/vertical_slice/game_ir.json`.
- New: **Game IR v0.9.0**, `output/semantic-model-v2/phase-9/vertical_slice/game_ir.json`, SHA-256 `72ba7408a3f7e482b35f94bb7f92796e4b3d50a53f504808804fbd1e24ceade3`.
- One schema (`docs/game-ir/game-ir.schema.json`, identical copy `src/game_ir/schema/game-ir.schema.json`, SHA-256 `d89f4bf9405a0b5de124e434ba8ef2874508c04fdd0e64e8773f7ea186d14c4d`) accepts both `0.8.x` and `0.9.x`; loader accepts `0.8.x`/`0.9.x` and rejects other versions. All v0.8 required fields remain required-compatible; v0.9 additions are optional.
- Rationale: additive extension with no removed/renamed v0.8 fields → minor version bump (0.8.0 → 0.9.0). v0.8 artifact remains executable and hash-verified.

### 14.5.2 New constructs and exact semantics

| Construct | Original evidence | IR representation / semantics |
|---|---|---|
| Multi-scene state | `$93` room id; `$C500` scene selection; `$074B` ready; blocking room load | `scene.room_id` (mapped `$93`), `scene.loading`, `scene.load_ticks_left`, `scene.room_ready` (mapped `$074B`); scenes keyed by `room_id`; loader suspends normal ticks. |
| Scene-scoped collision | `$DF48` operates against loaded room data | `collision_pixel.collision_map = "$scene.collision"` resolves active scene `collision_map_ref`; v0.8 literal IDs unchanged. |
| T13 world object | `$89CC-$8A62`, `$8B22-$8BA8`, `$F2B0` | `world_objects` with `record_index=9`, `object_index=4`, (100,40), rendering tiles, collectible `active_var`, pickup SFX 12. `world_objects_tick` implements gate/overlap/pickup. |
| Inventory queue | `$8AA4-$8AE2`; guard from `$EEC0` | `queue.*` variables; `inventory_queue_tick` four-slot timers/shift/guard/F2. |
| B action / door use | `$8AE4-$8B1F`, `$8BC0-$8CF1` | `inventory_and_use` procedure; state 0 + B → state `$10`; state `$11` index0/F2=0 → transition check, else item-use rule (flag 0, score +2, SFX 12, timers all 1). |
| Scripted transition | `$A5E1` record 0; `$A54D-$A5C5`; `$F81A`; `$F8E6` | `scene_transitions` record (X 430, Y 170, ±9/26 window, flag 0, room 14, spawn 720/184, first-visit +10, SFX 15); `scene_transition_check` + `start_scene_transition`. |
| Blocking room load | `$83F2/$845E/$84EC-$852C`, `$C500-$C712` | Scene `load` config + `scene_load_begin/tick/apply_header/finalize_scroll/save_reset/ready`; 14 ticks with header at step 1, scroll at 4, save/reset at 13, ready at 14. `scene_load_finalize_scroll` reproduces C500 initial map col, 32-column stream, 32-iteration centering loop. |
| Multi-scene rendering | Room 0/0x0E CHR/tilemaps/palettes; T13 key draw | `scene_ref` on layers/sprite sources; per-scene tileset/palette; `world_object_quad` (visible while active or on pickup event tick); `sprite_palette_ref` + `"$scene.sprites"`. |
| 16-bit scroll left edge | `$8624-$8694` | `sync_screen` computes 16-bit left `$03BB/$03BC` and low8 world-left; required for left edge 592 in Room 0x0E. |
| Low-byte horizontal collision side | `$8292-$829D` compares `$9E` vs `$9C` only | v0.9 `player_update` compares low bytes; 255→257 is treated as a decrease and probes screen_x−8 (exact original behavior; Phase 8 never crossed 255). |
| `$0582` correction | B8C5 ambient state; HUD tile change absent at 1252 | Phase 8 `lives` mapped `$0582` removed; `hud.life_icons = 2` static overlay; v0.8 artifact unchanged. |

### 14.5.3 Document statistics and schema validation

- **95 variables** (70 RAM-mapped non-ephemeral fields + score, 7 semantic non-RAM fields, ephemeral temps), **16 procedures**, **2 scenes** (`room_0`, `room_0e`), **18 resource references** (2 files, 5 palettes, 3 tilemaps, 1 sprite table, 1 animation table, 1 lookup table, 1 decor, 4 audio descriptors), **18 unresolved items** (U01–U18), **1 world object**, **1 scene transition**, **1 item-use rule**.
- Schema validation: v0.9 IR **0 schema errors, 0 semantic reference errors**; v0.8 IR **0/0**; minimal v0.8 example **0/0**. Unknown ops, invalid scene refs, missing active variables, target-scene/room mismatches and unsupported versions are rejected. Normative JSON contains no host-language code or expression fields.
- The v0.9 tick loop explicitly gates loading: while `scene.loading != 0`, only `scene_load_step` executes (no input/frame/meter/gameplay), reproducing the blocked original main loop.

---

## 14.6 Runtime Implementation

### 14.6.1 Architecture and modules

| Component | Location | Phase 9 change |
|---|---|---|
| Loader/validator | `src/game_ir/loader/__init__.py` | Version 0.8/0.9 gate; scenario schema v9; semantic validation for world objects, transitions, item rules, load config, scene-scoped layers/sources, new ops. |
| Engine | `src/game_ir/runtime/engine.py` | New ops: `scene_transition_check`, `scene_load_begin/tick/apply_header/finalize_scroll/save_reset/ready`, `inventory_queue_tick`, `world_objects_tick`, `item_use_attempt`; current-scene lookup; `$scene.collision`; 16-bit/semantic scroll helpers; sound helper. |
| Resource manager | `src/game_ir/systems/resources.py` | Unchanged; loads all 33 assets, SHA-256/length checks, multiple tilemaps/palettes/audio. |
| Renderer | `src/game_ir/systems/render.py` | Active-scene selection, per-scene background/HUD/tileset/palette, `world_object_quad`, scene sprite palette resolution, scene_ref filtering; v0.8 single-scene path preserved. |
| Headless adapter / CLI | `src/game_ir/adapters/headless.py`, `runtime/run_phase9.py` | New Phase 9 CLI; deterministic ticks/snapshots/events/render checkpoints; Phase 8 CLI unchanged. |
| Tools | `tools/game_ir/` | `extract_phase9_assets.py`, `build_phase9.py` (deterministic v0.9 builder), `capture_phase9.lua.tmpl`, `run_phase9_reference_capture.py`, `verify_phase9.py`. |

### 14.6.2 Execution model

- Fixed 60 Hz tick, integer-only state, explicit u8/u16 masking, no wall clock/randomness.
- Normal tick order: `sample_input` → `frame++` → `meter_tick` → `scroll_follow` → `player_update` → `room_scripts` (guarded Room 0 only) → `world_objects` → `inventory_and_use`.
- Loading tick order: `scene_load_step` only; frame and input frozen. The 14 loading ticks are ticks 673–686; normal execution resumes at tick 687.
- Event ordering is deterministic: pickup emits `object.picked_up` then sound; item use emits sound, `item.used`, score; transition emits sound 15, score +10, `scene.transition`; engine append order is stable.
- Guard rails retained: loop limit 10,000, call depth 64, out-of-range animation/table errors; unresolved behavior emits explicit events; no silent defaults.

### 14.6.3 Determinism, independence, resource lifecycle

- Repeated runs (including 3 isolated runs) produce identical final state SHA-256 `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358`, identical per-tick state hashes and event lists, and byte-identical 24 rendered PNG checkpoints.
- Runtime loads only Game IR JSON + extracted assets; no `rom_inspector`, ROM path, emulator invocation, subprocess, or capture reference. Verified in a clean temp directory containing only `src/game_ir`, `runtime/run_phase9.py`, and `vertical_slice/{game_ir.json,scenario.json,assets}` with `PYTHONPATH` unset.
- Resource lifecycle: all resources are validated/loaded once at construction; active scene is selected from `scene.room_id`, so Room 0x0E resources become active at transition commit. Loading of CHR/nametables during the blocking load is applied atomically (presentation timing difference U13); gameplay scroll/camera/room state follows the 14-tick milestones.
- Optional pygame adapter remains optional; headless path requires only stdlib + jsonschema.

### 14.6.4 Known runtime limitations

See §14.12: Room 0x0E T02 handlers/off-screen T13 objects unmodeled; collision extracted but post-entry idle does not exercise it; no APU waveform synthesis; door-opening nametable overlay and transient HUD row/score timing not reproduced; Room 0x0E handler song-8 request not emitted; CHR/nametable streaming applied atomically.

---

## 14.7 Assets and Resources

- Manifest: `output/semantic-model-v2/phase-9/vertical_slice/resource_manifest.json`, schema `rom-inspector-phase9-resource-manifest/1`, SHA-256 `06b6b2dc2dae5d5e1f394d173316b914c81adb7d15a5816328846fce6690db9f`, **33 resources / 33 files**, `capture_bytes_used_as_reconstruction_input: false`.
- Every record contains ROM SHA-256, source bank/CPU address/file offset where applicable, encoding/decoded format, size, destination, SHA-256, decoding method, evidence references, completeness and confidence.

| Group | Files / resource IDs | Provenance and completeness |
|---|---|---|
| Room 0 reused | 20 resources (`chr.room0`, room0 tilemap/attrs/collision/raw, HUD, palettes, player metasprites/animations, speed table, decor, SFX9, music11) | Byte-identical to Phase 8 ROM-only extraction. `chr.room0` SHA-256 `8e4136ec…`; verified against captured frames 899/1231/1475/1570. |
| Room 0x0E CHR | `chr.room0e` (`graphics/chr_room0e.bin`, 8,192 B) | Phase 7 static ordinary room-change reconstruction from ROM; SHA-256 `71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa`; equals captured CHR at frames 1590/1699/1749; 352 bytes retain prior Room-0 writers. Complete for verified stable frames. |
| Room 0x0E tilemaps | `tilemap.room0e.tiles` (7,488 B), `tilemap.room0e.attrs` (468 B), `collision.room0e` (7,488 B), raw map/descriptors/aux/header (468/4,284/32/22 B) | Bank 2 map `$89C1`, bank 5 descriptors `$86A5` (252 records), bank 1 aux `$BA18`, header `$A77A`; static generic decode. Visible 768 tiles/attrs match captured frames 1590/1699/1749. Collision completeness: extracted; not exercised by idle verification. |
| Room 0x0E palettes | `palette.room0e_bg`, `palette.room0e_sprites` | BG from `$B9C4` variant0 expanded with backdrop `0D`; sprites from fixed `$C1D2-$C1E1`; all 16 BG and all 16 sprite entries match captured frames 1590/1699/1749. |
| Room 0x0E metadata | `metadata.room0e` (header, 9 T02 entries, 5 T13 matches, scroll init, dispatch indices) | Phase 7 inventory + ROM decode; static completeness for modeled scope. |
| Audio additions | `audio.sfx_12`, `audio.sfx_15` | Request descriptors from `$F98D/$F9AE/$F9C3`; event-exact only; waveform unresolved/out-of-scope. |
| Presentation | `palette.presentation.nes_rgb_fceux` | Reused presentation-only RGB table; not ROM-derived, not used for semantic colour comparison. |

**Re-extraction determinism:** running `extract_assets.py` then `extract_phase9_assets.py` into a clean temporary directory reproduced all 33 files and the identical manifest SHA-256 `06b6b2dc…` (0 mismatches).

---

## 14.8 Differential Verification

Authoritative machine results: `output/semantic-model-v2/phase-9/verification/comparison_results.json` (SHA-256 `70ca5f78…`). Human summary: `verification/DIFFERENTIAL_VERIFICATION_REPORT.md`.

### 14.8.1 Coverage and exact results

| Area | Coverage | Mismatches | Classification / note |
|---|---:|---:|---|
| Reference repeatability | 1,749 state rows + events, two processes | 0 | Byte-identical states/events. |
| Simulation state | **70 fields × 851 ticks = 59,570 checks** | **3 exact / 0 mandatory** | 3 are `scroll.map_col` at ticks 673–675 (runtime 15 vs reference 20/22/25), classified `TIMING_DIFFERENCE` (U14). All other 59,567 checks exact. |
| SFX events | 3 reference vs 3 runtime | 0 | Exact ticks/ids: (332,12), (576,12), (672,15). |
| Score events | 2 nonzero reference D3F4 vs 2 runtime | 0 | (576, +2, score 2), (672, +10, score 12). Reference frame 1584 `D3F4(A=0,Y=0)` is a zero-amount display refresh, not a score change. |
| Key pickup | 1 reference `F2B0` vs 1 runtime event | 0 | Tick 332; record 9/object 4; SFX 12. |
| Item/door use | Reference `8BC0/8C19/8C80` | 0 | Tick 576; flag 0 set; timers all 1; SFX 12; score +2. |
| Scene transition | Reference `A54D` success / `A59B` vs runtime | 0 | Tick 672; room 14; spawn (720,184); SFX 15; first-visit +10. |
| Music/scripting | Reference frame 1691 song 8 | 1 classified | `OUT_OF_SCOPE_ROOM_0E_HANDLER`: unmodeled Room 0x0E T02 handler; no mapped state/rendering effect. |
| Runtime unresolved events | 0 | 0 | No unresolved behavior emitted. |
| Semantic OAM | 18 checkpoints; **36 present blocks + 21 absence checks** | 0 mandatory | Player (idle composite/direct), Room 0 scripted objects, Room 0 key (present at ticks 0/332 incl. pickup tick, absent afterward); Room 0x0E player blocks at 691/720/750/800/850. |
| CHR-RAM | 6 graphics checkpoints | 0 | Room 0 asset = captured CHR at frames 899/1475/1570; Room 0x0E asset = captured CHR at 1590/1699/1749. |
| Background tiles | 768 × 6 = 4,608 | 18 classified | All 18 at frame 1570 in door region rows 16–21/cols 24–26: original `$9754` deferred door-opening overlay; all other 4,590 tiles exact. |
| Background attribute palette entries | 768 × 6 = 4,608 | 12 classified | All 12 in the same door region (attribute palette changes to 0). |
| HUD rows 25–27 tiles | 96 × 6 = 576 | 1 classified | Frame 1475 units digit still 0 while semantic score is 2 (HUD display-refresh timing); all other 575 exact; HUD 0002 at 1570 and 0012 at 1590+. |
| HUD top-border row 24 | 32 × 6 = 192 | 120 classified | Row 24 `$D2` marker/background row is not static after camera scrolling; excluded as presentation difference; actual HUD content rows 25–27 compared. |
| HUD attributes | 8 × 6 = 48 | 0 | Exact at all checkpoints. |
| Background palette | 16 × 6 = 96 | 0 | Exact at all checkpoints (Room 0 and Room 0x0E). |
| Sprite palettes (used 0–1) | 8 × 6 = 48 | 0 | Exact; Room 0x0E all 16 sprite entries match. Room 0 unused palettes 2–3 differ (classified presentation). |
| Final state | 13 fields | 0 | Runtime and reference both room 14, world X 720, screen (128,184), score 12, flag word 255, visited flag0 1, ready 1, left 592, map/ring/fine 26/34/16. |
| Runtime determinism | 3 runs | 0 | Same final hash, per-tick hashes, events, and 24 rendered PNG hashes. |

**Final runtime state SHA-256:** `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358`.

### 14.8.2 Frame/tick alignment and temporal behavior

- Alignment is exact 1:1 (`tick k = endFrame 899+k`); no offsets were applied.
- The frame counter freezes for the 14 loading ticks (161) and resumes at tick 687 (162), matching the original blocked load.
- The only non-exact temporal behavior is the internal C500 column-stream progress (`map_col` 20/22/25 across frames 1572–1574); the IR deliberately holds the pre-stream initial map column until finalization at frame 1575. This is a CPU/PPU-cycle-dependent presentation/loading pace, not a gameplay state error; final scroll/camera state and every subsequent tick are exact.

### 14.8.3 Classified differences (complete)

| ID | Classification | Detail / impact |
|---|---|---|
| P9-DIFF-01 | TIMING_DIFFERENCE | `scroll.map_col` transient at ticks 673–675 (runtime 15 vs reference 20/22/25); exact final 26 from tick 676; all other scroll fields exact. U14. |
| P9-DIFF-02 | PRESENTATION_DIFFERENCE | Door-opening nametable overlay at frame 1570 (18 tiles + 12 attribute palette entries in rows 16–21/cols 24–26) from deferred `$9754` records; not rendered. Flag/score/SFX exact; 4,590/4,608 tiles and 4,596/4,608 attribute palette entries match. U15. |
| P9-DIFF-03 | TIMING_DIFFERENCE | HUD score units digit lags semantic score by a few frames (frame 1475 one tile); HUD matches at 1570/1590+. U13/HUD refresh note. |
| P9-DIFF-04 | PRESENTATION_DIFFERENCE | HUD top-border row 24 (`$D2` marker/background row) is not static after camera scrolling; rows 25–27 and HUD attributes match. |
| P9-DIFF-05 | PRESENTATION_DIFFERENCE | Room 0 unused sprite palettes 2–3 change via original runtime/HUD effects; used palettes 0–1 and all Room 0x0E sprite palettes match. |
| P9-DIFF-06 | OUT_OF_SCOPE_ROOM_0E_HANDLER | Reference frame 1691 (tick 792) requests song 8 via an unmodeled Room 0x0E T02 handler; runtime emits only initial Room-0 song 11 at tick 0. No mapped state/rendering difference. U16. |
| P9-DIFF-07 | PRESENTATION_DIFFERENCE | `$0582` 2→3 at frame 1252 is B8C5 ambient animation/timer state, not HUD lives; not state-mapped. HUD life icons match as 2 static tiles. U12. |
| P9-DIFF-08 | PRESENTATION_DIFFERENCE | Room 0x0E CHR/nametable streaming over load frames 1572–1589 applied atomically; stable frames 1590+ match exactly. U13. |
| P9-DIFF-09 | PRESENTATION_DIFFERENCE | Unmodeled decorative/HUD OAM groups and ambient effects remain excluded from semantic OAM (same scope as Phase 8). |

No `RECONSTRUCTION_ERROR`, `RUNTIME_ERROR` or `UNKNOWN_ORIGINAL_BEHAVIOR` difference remains. Tamper testing (changing the item-use rule score from +2 to +3 in the copy) makes the verifier return failure with mandatory state mismatches, confirming the comparison is not vacuous.

---

## 14.9 Regression Testing

- **Phase 8 regression:** `python runtime/run_vertical_slice.py --headless` still produces ticks 250, final hash `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`, score 8, flag 254, world X 32, screen (34,144), 8 SFX-9, 4 score events. Phase 8 Game IR SHA-256 unchanged. Phase 8 differential verification remains passing in the full suite.
- **New scenario:** 850 ticks, fixed input, final state and all mandatory checks pass.
- **Cross-scenario tests:** both scenarios execute in one runtime; v0.8/v0.9 schema validation and version gates tested; shared procedures (`sync_screen`, `player_update`, `room_scripts`) work in both documents.
- **Synthetic edge-case tests:** transition condition bounds (flag unset, exclusive lower X, inclusive upper X/Y, wrong position); inventory guard `$FF` vs `00`; wrong transition position (no item use/transition); wrong inventory record index (no transition); no-key variant (no pickup/use/transition, final Room 0); mutated transition target room/scene rejection; load milestones; scene load frame freeze; queue reset/state persistence; deterministic repeated execution; renderer scene switch/HUD/key OAM.
- **Full suite:** **332 passed, 0 failed, 0 skipped** (`test_results.phase9.json`, `test_run.log`, `quality-gates/pytest_results.xml`). 300 baseline tests + 32 new Phase 9 tests (12 runtime, 6 preservation, 5 differential, 5 schema, 4 extraction).

---

## 14.10 Quality Gate Matrix

| Gate | Status | Command / test | Result | Evidence |
|---|---|---|---|---|
| **QG-01 Repository integrity** | **PASS** | `preservation_verification.json`; `test_phase9_preservation.py` | 1,410 baseline files: 1,401 unchanged, 9 expected shared modifications, 0 missing/unexpected; all 414 Phase 5–8 output artifacts unchanged; ROM SHA-256 unchanged; Phase 8 IR/report unchanged; schema copies identical. | `preservation_baseline.sha256.json`, `preservation_verification.json`, `quality-gates/qg01_repository_integrity.log` |
| **QG-02 Baseline regression** | **PASS** | `python runtime/run_vertical_slice.py --headless`; Phase 8 tests | Ticks 250, hash `33d749…8140`, score 8, flag 254, X 32, screen (34,144); 300 baseline tests pass (included in 332). | `quality-gates/qg02_phase8_regression.log`, `test_results.phase9.json` |
| **QG-03 IR schema validation** | **PASS** | `qg03_ir_schema_validation.log`; `test_phase9_schema.py` | v0.9 0 schema/0 semantic errors; v0.8 0/0; minimal example 0/0; unknown op/scene ref/target scene/version rejected; schema copies identical SHA-256 `d89f4bf9…`; no host-language code. | `quality-gates/qg03_ir_schema_validation.log`, `quality-gates/qg03_ir_schema_validation.json` |
| **QG-04 Runtime independence** | **PASS** | Isolated temp copy run 3× with `PYTHONPATH` unset, no ROM/emulator/tools | Final hash matches `659185…c358` in all runs; 24/24 PNGs identical; temp contains only `src/game_ir`, runtime script, vertical slice IR/assets. | `quality-gates/qg04_runtime_independence.json`, `qg04_qg05_isolated.log` |
| **QG-05 Determinism** | **PASS** | 3 isolated runtime runs; 3 verifier replays; 2 reference captures | Runtime final hashes/per-tick hashes/events/24 PNGs identical; reference states/events byte-identical; all deterministic flags true. | `quality-gates/qg05_determinism.json`, `comparison_results.json`, `reference-repeat/` |
| **QG-06 Differential verification** | **PASS** | `PYTHONPATH=src python tools/game_ir/verify_phase9.py` | 59,570 state checks, 3 classified/0 mandatory; exact events; 36 present +21 absence OAM checks; CHR 6/6; background 4,608 checks with 18+12 classified door overlay; HUD 1 classified tile + 120 classified row24; attrs/palettes exact; final state match; all mandatory checks true. | `comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`, `quality-gates/qg10_reproducibility_commands.log` |
| **QG-07 Resource provenance** | **PASS** | `extract_assets.py` + `extract_phase9_assets.py` into clean temp; `test_phase9_extraction.py` | All 33 resources hashes/sizes/provenance verified; isolated re-extraction byte-identical; manifest SHA-256 `06b6b2dc…`; capture bytes not used. | `quality-gates/qg07_resource_provenance.json`, `quality-gates/qg07_resource_provenance.log` |
| **QG-08 Test suite** | **PASS** | `python -m pytest -p no:cacheprovider --override-ini addopts= -q` | Previous 300; new 32; total **332 passed, 0 failed, 0 skipped**. | `test_run.log`, `test_results.phase9.json`, `quality-gates/pytest_results.xml` |
| **QG-09 Documentation consistency** | **PASS** | `quality-gates/qg09_docs_consistency.log`; `test_phase9_*` | IR design/SEMANTICS/resource docs updated to v0.9; schema matches accepted constructs; examples validate; resource manifest counts match; evidence references resolve; this report exists. | `quality-gates/qg09_docs_consistency.log`, docs under `docs/game-ir/` and `docs/phase-9/` |
| **QG-10 Reproducibility** | **PASS** | Five exact commands executed | Validate IR, Phase 8 regression, Phase 9 scenario, differential verification, full test suite all exit 0 with expected outputs. | `quality-gates/qg10_reproducibility_commands.log` |

---

## 14.11 Preservation Report

- **Protected file count:** 1,410 baseline files; **414** Phase 5–8 output artifacts.
- **Unchanged files:** 1,401 / 1,410.
- **Changed files:** **9 expected shared Phase 8 IR documentation/infrastructure files**:
  - `docs/game-ir/game-ir.schema.json`
  - `docs/game-ir/GAME_IR_DESIGN.md`
  - `docs/game-ir/SEMANTICS.md`
  - `docs/game-ir/RESOURCE_FORMATS.md`
  - `src/game_ir/schema/game-ir.schema.json`
  - `src/game_ir/loader/__init__.py`
  - `src/game_ir/runtime/engine.py`
  - `src/game_ir/systems/render.py`
  - `tests/game_ir/test_game_ir_schema.py` (version-gate test updated from expecting 0.9 rejection to 0.7 rejection; 0.9 acceptance tested)
- **Unexpected modifications:** 0. **Missing/deleted baseline files:** 0.
- **Phase 5–8 output artifacts modified:** 0 / 414 (all Phase 5, 6, 7, 8 reports, captures, semantic models, CHR reconstructions, Phase 8 vertical slice and Game IR unchanged).
- **ROM hash:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged).
- **Key artifact hashes:** Phase 9 Game IR `72ba7408…ceade3`; Phase 9 scenario `fa47e0be…640796`; resource manifest `06b6b2dc…6690db9f`; schema `d89f4bf9…864da4d`; comparison results `70ca5f78…f35ec`; reference states `9b29746d…cac76b`; reference events `124928cf…b5d19b`; preservation verification `2e031d19…d1e05e`.
- **Expected modification rationale:** all nine are shared Phase 8 Game IR infrastructure/documentation. Changes are additive v0.9 support plus the explicitly documented `$0582` correction and version-gate test adjustment. No previous Phase 5–8 analysis artifact or v0.8 Game IR was rewritten.
- Complete new-file hashes: `new_files.sha256.json`; preservation scope mirrors Phase 8 rules (caches excluded; Phase 9 output/docs additive).

---

## 14.12 Remaining Limitations and Unresolved Questions

Maintained distinction: **confirmed** (zero-mismatch state/events/verified frames), **derived** (static reconstruction corroborated by captured frames), **inferred**, **unknown**.

1. **Room 0x0E T02 per-frame handlers** (handler 0 params 25–29; handlers 2/3 params 8–9): listed as unmodeled. In the verified idle window they do not change any mapped state at the player's position, but they do cause the reference song-8 request at tick 792. Overlap/object behavior in Room 0x0E remains future work (U16, P9-DIFF-06).
2. **Room 0x0E T13 objects** (5 records; world X 296/300/324/500/1320/2372/2380) are off-screen at spawn and not rendered/modeled (U16).
3. **Room 0x0E collision** is extracted and available, but the verified scenario stays idle after transition; collision behavior in the new room is not differentially exercised (U17). Synthetic tests cover only the generic scene-scoped collision binding.
4. **APU waveforms** for SFX 9/12/15 and music song 11 (plus unmodeled song 8 request) are not synthesized; sound requests are event-exact only (U05, U18).
5. **Blocking room-load streaming:** CHR/nametable updates over frames 1572–1589 are applied atomically; transient `scroll.map_col` values (20/22/25) are not matched for 3 loading ticks (U13, U14). Stable frames 1590+ match exactly.
6. **Door-opening visual from deferred `$9754` records** (tail `0D 04 2C 34`): flag/score/SFX/timers are reconstructed; the 3×6 tile + attribute clear at frame 1570 is not rendered (U15).
7. **HUD details:** HUD score digits are rendered live from semantic score, so the original display-refresh lag at frame 1475 differs on one tile; HUD top-border row 24 is not static post-scroll (Phase 8 had validated it only at frame 899). Rows 25–27 and HUD attributes match (P9-DIFF-03/04).
8. **Room 0 unused sprite palettes 2–3** remain dynamic in the original; sprites use palettes 0–1 which match, and all Room 0x0E sprite palettes match (P9-DIFF-05).
9. **Ambient/decorative state (`$0581-$0589`, `$0582`, B8C5)** is presentation-only and intentionally unmapped. `$0582` is confirmed not to be the live HUD life counter; `hud.life_icons=2` models the static overlay. Whether ambient state affects future gameplay is UNKNOWN.
10. **Original-game edge behaviors outside the scenario:** low-byte collision wrap is reproduced for 255→257; other 16-bit wrap/clamp edge cases and unused branches (mode `$AA≠0`, submode `$AE=2`, `$03C9/$03CB`) remain out of scope/guarded, unchanged from Phase 8.
11. **Generalization boundary:** new IR constructs are justified by observed behaviors (T13 collectible, 4-slot inventory queue, item use, scripted transition, ordinary room-change load, multi-scene rendering). No universal scripting VM or general entity-component system was introduced. Other rooms/T02 handlers will likely justify further reusable script/entity constructs.

---

## 14.13 Recommended Next Phase

**Phase 10 — Generalize T02 script execution and extend Room 0x0E natural gameplay.** Based on actual Phase 9 results:

1. **Room 0x0E gameplay in a second natural scenario:** walk/jump/collide in Room 0x0E using the already-extracted collision/tilemaps, exercise the 9 T02 handler entries and 5 T13 objects, and naturally return to Room 0 (transition record 8) if reachable.
2. **Reusable IR script/behavior layer:** replace hand-expanded per-room script procedures with data-driven reusable T02/T13 handler procedures (flag tests, overlap/subtype dispatch) driven by the existing `room_scripts`/`world_objects` tables; this directly addresses the largest remaining duplication and the unmodeled handlers.
3. **Render/load fidelity:** decide whether to model the C500 streaming schedule and deferred `$9754` door-opening overlay, or formalize them as presentation adapters.
4. **Audio promotion:** only after gameplay generalization, reconstruct APU event/music-stream behavior (starting with song 8/11 and SFX 12/15) while preserving the exact event contract.
5. **Keep v0.8/v0.9 regression gates green** and continue additive versioned IR evolution.

---

## 14.14 Reproduction Guide

Prerequisites: Python 3.13+ with `jsonschema`, `pytest` (and optional Pillow/pygame for presentation); MesenCE 2.2.1 at `../mesence-recon/dist/mesen-nightly/Mesen.exe` only for re-capturing.

```powershell
# 1. Validate Game IR v0.9 (and resources)
python runtime/run_phase9.py --headless --validate-only

# 2. Phase 8 regression
python runtime/run_vertical_slice.py --headless
# expected final_state_sha256 33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140

# 3. Phase 9 scenario (writes PNG checkpoints when --render-dir given)
python runtime/run_phase9.py --headless
python runtime/run_phase9.py --headless --render-dir output/semantic-model-v2/phase-9/vertical_slice/renders
# expected final_state_sha256 659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358

# 4. Differential verification against the shipped natural-input capture
$env:PYTHONPATH="src"; python tools/game_ir/verify_phase9.py

# 5. Full test suite (expect 332 passed)
python -m pytest -p no:cacheprovider --override-ini addopts= -q

# Optional: re-extract resources deterministically
python tools/game_ir/extract_assets.py --out-root output/semantic-model-v2/phase-9/vertical_slice
python tools/game_ir/extract_phase9_assets.py --out-root output/semantic-model-v2/phase-9/vertical_slice

# Optional: rebuild Game IR v0.9 deterministically
python tools/game_ir/build_phase9.py

# Optional: re-capture the natural-input reference (two runs, repeatable)
python tools/game_ir/run_phase9_reference_capture.py --timeout 180
```

Isolated independence check used by QG-04: copy only `src/game_ir`, `runtime/run_phase9.py`, and `vertical_slice/{game_ir.json,scenario.json,assets}` into a clean temp directory, leave `PYTHONPATH` unset, and run `python runtime/run_phase9.py --game-ir slice/game_ir.json --scenario slice/scenario.json --headless`.

---

## 14.15 Final Acceptance Statement

**Phase 9 is complete and accepted as PASS.** The implementation delivers a genuine architectural generalization of Game IR and a second, naturally reachable, independently verified gameplay scenario.

| Criterion | Status | Basis |
|---|---|---|
| AC-01 Phase 8 baseline inspected/reproduced | **PASS** | Preflight; 300 baseline tests; Phase 8 runtime hash `33d749…`. |
| AC-02 New scenario selected with evidence-based criteria | **PASS** | 6 candidates scored; P9-CAND-A selected; rejected alternatives documented. |
| AC-03 Original-game reference capture | **PASS** | Natural-input MesenCE capture, 147 artifacts, repeat byte-identical. |
| AC-04 Natural reachability / fallback classification | **PASS** | `natural_input_no_state_injection`; transition frame 1571; no state writes. |
| AC-05 Meaningful Game IR generalization | **PASS** | Multi-scene, world objects, transitions, item use, load milestones, inventory queue, scene rendering, collision/sync fixes; each evidence-backed. |
| AC-06 IR language-independent | **PASS** | Strict JSON schema, no host-language code; test scans. |
| AC-07 Schema validates new artifact and rejects invalid structures | **PASS** | 0 errors v0.9/v0.8/minimal; invalid op/refs/version/rooms rejected. |
| AC-08 Runtime executes new scenario without ROM/emulator | **PASS** | Isolated temp run; no forbidden imports/paths; final hash matches. |
| AC-09 Resource provenance/hashes | **PASS** | 33 resources, manifest hashes, deterministic re-extraction. |
| AC-10 New scenario deterministic | **PASS** | 3 isolated runs identical hashes/events/24 PNGs; reference repeat identical. |
| AC-11 Differential verification executed | **PASS** | 851 ticks, events, OAM, graphics, final state. |
| AC-12 Numerical coverage/mismatches | **PASS** | 59,570 checks; 3 classified timing/0 mandatory; events/OAM/graphics counts reported. |
| AC-13 Reconstruction/runtime errors fixed or documented | **PASS** | Low-byte collision and 16-bit sync fixed; ring/fine load fixed; remaining differences explicitly classified (P9-DIFF-01..09, U12–U18). |
| AC-14 Phase 8 regression valid | **PASS** | Unchanged hash/behavior; v0.8 IR untouched. |
| AC-15 Both scenarios execute under updated architecture | **PASS** | v0.8 and v0.9 via same runtime package; both tested. |
| AC-16 Full test suite passes | **PASS** | 332 passed, 0 failed, 0 skipped. |
| AC-17 All quality gates executed/reported | **PASS** | QG-01..QG-10 PASS with commands/evidence. |
| AC-18 Protected Phase 5–8 artifacts unchanged | **PASS** | 414/414 unchanged; only 9 documented shared IR docs/infra modified. |
| AC-19 Complete report at `docs/phase-9/PHASE9_HOLISTIC_REPORT.md` | **PASS** | This document. |
| AC-20 Report self-contained with evidence | **PASS** | All results, hashes, commands, classifications and limitations consolidated here. |

No acceptance criterion is FAIL or PARTIAL. The implementation is safe to use as the foundation for the next phase, provided the documented out-of-scope Room 0x0E handler/object/collision and presentation limitations remain explicit.

---

*Authoritative machine-readable evidence remains in `output/semantic-model-v2/phase-9/verification/comparison_results.json`, `vertical_slice/game_ir.json`, `vertical_slice/scenario.json`, `vertical_slice/resource_manifest.json`, `preservation_verification.json`, and `quality-gates/`. If this narrative conflicts with machine artifacts, investigate the conflict and resolve in favor of the machine artifacts.*
