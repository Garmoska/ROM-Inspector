# Phase 14 — Complete Game Reconstruction: Holistic Report (Stages 0–F)

**Single consolidated holistic report for Phase 14.** It supersedes the Stage A interim and Stage B working reports as the final deliverable; those earlier reports remain unmodified in place as historical checkpoints/evidence. Machine-readable companions are referenced throughout (`verification/`, `quality-gates/`, `artifact_manifest.json`, `game_package/metadata/`).

| Field | Value |
|---|---|
| Title | The Fantastic Adventures of Dizzy (USA, Aladdin Compact Cartridge) — Complete Game Reconstruction |
| ROM SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes, mapper 71) |
| Final Game IR | `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`, `ir_version` `0.13.0` |
| Schema | `src/game_ir/schema/game-ir.schema.json` = `docs/game-ir/game-ir.schema.json` (252,598 bytes, SHA-256 `59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf`) |
| Game IR content | 799 variables, 8 scenes (rooms `0x00, 0x0E, 0x0D, 0x0F, 0x11, 0x2D, 0x2E, 0x2F`), 71 tables, 32 item handlers, 121 metasprite descriptors, 5 reset profiles, 56 unresolved registry items |
| Quality gates | QG-01..QG-27: **24 PASS, 3 PARTIAL, 0 FAIL** |
| Differential | D1/D2/D3 mandatory gameplay-state mismatches **0** (757 mapped variables × 3,501/3,960/6,400 ticks) |
| Tests | 469 passed, 6 failed (6 known pre-existing historical failures, all classified) |
| Determinism | 3 isolated subprocess runs per scenario byte-identical; ROM independence verified (`rom_inspector` not imported) |
| Preservation | 8572 starting-state entries re-hashed; 4 approved shared files changed; 0 missing; resources.py byte-identical; ROM and v0.12 IR unchanged; no Git repository |
| Extracted package | `output/semantic-model-v2/phase-14/game_package/` — 171 files (169 indexed + manifest/README), 1,552,144 bytes at Phase 14.1 close (Phase 14 baseline 1,543,334 bytes; file count unchanged; total changed only by the approved `metadata/unresolved_registry.json` correction) |
| Artifact manifest | `artifact_manifest.json` — 440 files with SHA-256/size entries (self excluded; exact total in the file) |

## 1. Executive summary

Phase 14 delivered the complete Game IR v0.13.0 reconstruction of the ROM: the schema and loader were evolved additively, the deterministic Python runtime now executes the full integrated game model (rooms 0x00, 0x0D, 0x0E, 0x0F, 0x11, 0x2D, 0x2E, 0x2F; exact frame/NMI order; `$B43F` dragon-egg lair; `$D63F` metasprite draw; `$FC11` celebration popup; scratch; meter/death; mine lifts; record→handler item-use dispatch; reset profiles), a ROM-independent extracted component package was produced, and the result was validated against the Phase 13 static captures D1/D2/D3 with zero mandatory gameplay-state mismatches. All remaining differences are classified presentation/timing events and are disclosed in §5 and §9. Historical artifacts are preserved (only the four approved shared files differ from the starting state; `resources.py` was restored to its starting hash).

The only PARTIAL quality gates are honestly scoped: **QG-14** (presentation-only OAM cursor residuals on blocking-load/cooldown frames plus D1/D3 frame 3775), **QG-18** (death/game-over/soft/cold reset profiles are encoded and validated but no capture exercises them; `room_change` is runtime-verified in D3), and **QG-22** (no D4 natural-input capture was made, so `$B43F` active branches, `$B129` active path and on-screen `$D63F` usage remain STATIC_ONLY). No gate is marked PASS without executed evidence.

## 2. Scope, authority, method and stage history

- Authority: the ROM is the ultimate truth; Stage A static-first evidence, Stage B design Revision 2 (`design/GAME_IR_V0_13_DESIGN.md`) and the Phase 12 accepted Game IR v0.12.0 / Phase 13 draft v0.13.0 lineage were the inputs. Approved design decisions: **D1** hybrid historical-test policy (old tests unchanged, new Phase 14 tests added); **D2** v0.13.x requires `extensions.phase14`; **D3** canonical `t02.state_04E5..04F6`; **D4** record→handler table (30 decoded, 2 stub, 8 unused); **D5** separate handler resource descriptors; **D6** explicit `$9A`/`$8E` gates; **D7** exact `$FC11` draw law; **D8** top-level optional `reset_profiles`.
- Stages: **0** preflight/starting-state manifest → **A** static completion evidence (`evidence/`, `reports/`) → **B** design Revision 2 (`design/`) → **C** schema/loader/runtime/IR implementation (this stage) → **D** differential validation → **E** determinism/compatibility/preservation → **F** deliverables (this report, manifest, QG register, package).
- Stage A static evidence retained and used: `evidence/b43f_branch_ledger.json` (21 nodes / 30 stages / 14 checks), `evidence/metasprite_descriptor_inventory.json` (121 descriptors / 431 sub-descriptors / 1047 sprites), `evidence/shared_scratch_analysis.json`, `evidence/death_reset_analysis.json`, `reports/B43F_OAM_RNG_ANALYSIS.md`, `reports/METASPRITE_ANALYSIS.md`, `reports/STATIC_COMPLETION_REPORT.md`.

## 3. Starting state, preservation and compatibility policy

- Starting-state manifest: `evidence/phase14_starting_state.sha256.json` (8572 entries, SHA-256 `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd`). Re-hashed after completion: 4 changed, 0 missing, all changes are the approved shared files:
  - `docs/game-ir/game-ir.schema.json`
  - `src/game_ir/loader/__init__.py`
  - `src/game_ir/runtime/engine.py`
  - `src/game_ir/schema/game-ir.schema.json`
- `src/game_ir/systems/resources.py` is byte-identical to its pre-Phase-14 hash (`b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed`); the v0.13 optional resources are loaded lazily inside the engine so ResourceManager did not need modification.
- New files exist only under `output/semantic-model-v2/phase-14/`, `tools/game_ir/`, `tests/game_ir/`; no original historical test file was edited (D1 hybrid policy). ROM SHA-256 and accepted v0.12.0 IR SHA-256 `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7` are unchanged; no `.git` directory exists and no Git operation was performed.
- Backward compatibility: v0.8.0–v0.12.0 documents continue to load, schema/semantic-validate and run; the 0.11/0.12 gates are unchanged and the 0.13 gate is applied only to `0.13.x`. Historical tests: 469 passed, 6 failed — the 6 failures are exactly the known pre-existing checks (schema `$id` tests expecting 0.12.0, Phase 13A hashes of the approved shared files, obsolete Phase 13A additive whitelist); see QG-03/QG-25 and `verification/pytest_results.json`.

## 4. What was reconstructed

### 4.1 Game IR v0.13.0

- Built deterministically by `tools/game_ir/build_phase14.py` at `vertical_slice/game_ir.json` (SHA-256 ``see `artifact_manifest.json`): 799 state variables, 8 scenes, 71 tables, 8 CHR files, 9 tilemaps, 17 palettes, 1 sprite table(s), 1 animation set(s), 1 decor resource(s), 11 audio resource(s), 1 metasprite descriptor resource(s), 32 item-handler descriptors.
  - `room_0` — room `0x00`, 60×24 tiles, 1 world objects, 1 item-use rules, 2 script handlers, 5 room-script stream entries.
  - `room_0e` — room `0x0e`, 312×24 tiles, 5 world objects, 0 item-use rules, 9 script handlers, 9 room-script stream entries.
  - `room_13` — room `0x0d`, 276×24 tiles, 2 world objects, 0 item-use rules, 10 script handlers, 8 room-script stream entries.
  - `room_15` — room `0x0f`, 340×24 tiles, 5 world objects, 1 item-use rules, 8 script handlers, 9 room-script stream entries.
  - `room_11` — room `0x11`, 224×24 tiles, 2 world objects, 1 item-use rules, 8 script handlers, 7 room-script stream entries.
  - `room_2d` — room `0x2d`, 240×24 tiles, 2 world objects, 1 item-use rules, 8 script handlers, 14 room-script stream entries.
  - `room_2e` — room `0x2e`, 240×24 tiles, 3 world objects, 0 item-use rules, 11 script handlers, 16 room-script stream entries.
  - `room_2f` — room `0x2f`, 240×24 tiles, 0 world objects, 1 item-use rules, 5 script handlers, 10 room-script stream entries.
- Canonical state: `t02.state_04E5..04F6` (18 cells), shared room scratch `scratch.0517..052E` (24 room-scope variables cleared at room entry), `reset_profiles` (cold_reset, soft_reset, death_respawn, game_over_new_game, room_change), `extensions.phase14` gate with optional `phase13` lineage, provenance with Phase 14 evidence index/runtime verification summary and 56 unresolved items (U01–U62).
- Geometry/graphics/collision: target-room tilemaps carry `collision_rule: tile_group_aux_mask`, `collision_formula: aux[tile>>3] & (0x80 >> (tile&7))`, aux/tile-group/mask table references (`table.room11_aux`, `table.room2d_aux`, `table.room2e_aux`, `table.room2f_aux`, `table.collision_group_c200`, `table.collision_mask_e03b`), separate from dynamic PPU tile updates queued symbolically (`$9754`/`$976C`).
- Item-use model: 64 T13 records ×10 bytes (`table.t13_records`), 32-entry jump table `$8C3D`, 32 handler descriptors (30 decoded, 2 stub: 0 `$8C2F noop`, 4 `$A1FC` guard no-op; 8 out-of-table indices 32–39 unused), handler metadata/guards/hitboxes/slot scans/flags/score/PPU queue/SFX chains; 5 item-use rules refined for target rooms.
- `$D63F` metasprite table `$E383` (121 descriptors) round-tripped from the Stage A inventory; `$FC11` bank-3 `$B8ED-$BA31` popup with exact digit masks `$BA32`, parity digit order, EE/stride/drift/step rules and cursor wrap law (wrap stores old Y=252 and stops per `$B9FC-$BA17`; subsequent digits emit one sprite at 252).
- `$B43F` dragon-egg lair (N01–N21) tables: nest descriptors (90 B), stage masks (8 B), egg motion (8 B), 30-stage draw table (750 B), completion draws; `$B252`/`$B129` bonus groups; `$B9FA` bank-8 particles; `$BAFC` control machine; bridge/cart/dynamite; vertical lifts (`$9DDC-$9FED`, D7BF cursor semantics); `$AE0B` region effect including its D63E metasprite draw at world X 0x051C and the D7BF vertical run at 0x0518.

### 4.2 Schema and loader

- Schema v0.13.0 changes are additive/optional and byte-identical in both copies; exact diff is in `design/SCHEMA_CHANGELOG.md`. New instructions: `room_entry_init`, `camera_sync`, `fc11_tick`, `metasprite_draw`, `ppu_tile_update_enqueue`, `ppu_tile_queue_tick`, `vblank_wait_tick`, `load_complete_slot_init`, `death_respawn_tick`, plus reserved optional `song_update_pending`. New resources: `metasprite_descriptors`, `item_use_handler_table`, `item_use_handlers`. Extended: `exit_transition_check`/`start_scene_transition`/`death_respawn_tick`/`scene_load` (`room_entry_init`, `song_pending_var`), `item_use_attempt` (handler-table dispatch, compact/display slots, flags, tables), `meter_add`/`meter_tick` (dialog/retry), `t02_handlers_tick`/`t02_init_handlers`, `hidden_secrets_tick` (popup config), `oam_player_sprites.stun_draw`, `room_scripts_tick` (new sub-configs), `room_script_entry.kind`, `item_use_rule`, `provenance`, `unresolved_item`, `variable`, `tilemap_resource`. The loader validates the 0.13 gate, reset profiles, metasprite/handler resources, scratch/T02 canonical bindings, item-use tables, single `frame` writer inside `nmi_tick`, and room-entry requirements for target rooms.

### 4.3 What the runtime executes

`src/game_ir/runtime/engine.py` interprets the declarative Game IR without ROM/emulator access. The final tick order is:

1. `nmi_tick` — sole owner of `frame` ($0048), incremented when `system.script_mode_8e==0`, `scene.loading==0`, `loader.exit_resume==0`; when `$8E==0` resets `oam.cursor` to 72 ($DD49), clears `player.sprite_count`, runs `meter_tick` gated by `system.dialog_mode_9a==0` ($F374); then deferred song countdown tick and bank-8 audio driver tick.
2. `song_update_pending` hook (present in runtime/schema; not emitted by final IR).
3. If `scene.loading`: `scene_load_step` (apply header/T02 init at step 1, finalize scroll at step 4, save/reset + `load_complete_slot_init` ($888D) at step 13/14, `scene_load_ready`). Otherwise: input sampling, scroll follow, `player_update` (with `death_respawn_tick`, animation state $D0C8/$D12E, control, collision, lifts, stun, player OAM incl. `$D02C` extra stun frame, exit check), then even-frame `fc11_tick`, hidden-secret scan, `camera_sync` ($865F-$8694), T02 dispatch (all handler variants), ambient decor, room scripts (bridge, cart, dynamite, control machine, bank-8 scratch particles, bonus groups, `$B43F` lair, lift, secret, region effects, T13 slot scan), odd-frame `fc11_tick`, game-over check, inventory and item-use (queue + record→handler dispatch), PPU tile queue tick, vblank wait.

New runtime capabilities: exact `$FC11` cursor/mask drawing; `$D63F` descriptor expansion/clipping/cursor; `room_entry_init`; `$888D` slot rebuild (queue loop without slot copy, scan loop copies); `$84D7`/`$EFF0` song handling; `$AE0B`/`$D63F` region visuals; reset profile application; handler-table item dispatch with door/lift/hitbox/slot-scan/flag/sliding-tile/cymbals/no-op descriptors; T02 h5/h6/h8/h9/h10/h12 exact rules; meter dialog/retry gates and `$AA` mode axis; scratch aliasing and persistence profiles. Independent runner: `tools/game_ir/run_phase14_runtime.py` (reads only IR directory + scenario; deterministic JSON summary/trace).

### 4.4 Extracted component package

`output/semantic-model-v2/phase-14/game_package/` (built by `tools/game_ir/build_phase14_package.py`) is a ROM-independent, deterministic package: 169 indexed files (1,523,328 bytes at Phase 14.1 close; Phase 14 baseline 1,514,518 bytes) + manifest/README. Top-level components:

- `world/` — `rooms.json`, per-scene full descriptors (`scenes/*.json`), `exits.json`, `room_scripts.json`, `world_graph.json` (rooms as nodes; exit-list, scripted-transition and item-handler edges).
- `graphics/` — CHR binaries (`chr/*.bin`, 8), 9 tilemaps with tiles/attributes/collision + `meta.json`, palettes, player sprites/animations, decor, metasprite descriptors (121 descriptors), `graphics_index.json`.
- `objects/` — 20 world objects, 61 script handlers, 64 decoded T13 records, T02 state cells + per-room init handlers.
- `items/` — `handler_table.json`, `item_handlers.json` (32 descriptors), `item_use_rules.json`, `item_records.json`.
- `scripts/` — `tick.json`, `procedures.json` (23 procedures), `tables/*.json` (71 lookup tables), `script_index.json`.
- `physics/` — collision tables/formula/aux masks, RNG definition (3-byte LFSR $0A-$0C, $FC9E), movement/animation variables, camera load configs and sync op.
- `audio/` — 11 sound/music descriptor payloads and `audio_index.json` with the APU driver model.
- `metadata/` — `resource_index.json`, `world_index.json`, `provenance.json`, `unresolved_registry.json`, `completeness.json`, `package_manifest.json`, `package_schema.json` (Draft 2020-12 JSON Schema); `docs/` — `PACKAGE_FORMAT.md`, `RESOURCE_FORMATS.md`, `PROVENANCE.md`, `COMPLETENESS.md`.

### 4.5 Scenarios and runner

`output/semantic-model-v2/phase-14/scenarios/` holds D1 (`d1_prefix_4400_scenario.json`, 3,501 ticks), D2 (`d2_wrench_scenario.json`, 3,960 ticks) and D3 (`d3_controller_lift_scenario.json`, 6,400 ticks), input scripts unchanged from the Phase 13 static captures with schema `rom-inspector-phase14-scenario/1` and source metadata.

## 5. Validation results

### 5.1 Differential replay against Phase 13 static captures D1/D2/D3

Alignment: IR tick `t` ↔ capture frame `899 + t` (tick 0 = frame 899). All mapped non-ephemeral RAM variables (757: direct bytes + u16 pairs) were compared on every tick.

| Scenario | Ticks | Variables | Mandatory mismatches | Checkpoints | Classified events | Verdict |
|---|---:|---:|---:|---|---:|---|
| D1 | 3501 | 757 | 0 | all match (10) | 140 | PASS |
| D2 | 3960 | 757 | 0 | all match (0) | 140 | PASS |
| D3 | 6400 | 757 | 0 | all match (11) | 1287 | PASS |

Checkpoints: D1 frames 4126, 4141, 4160, 4161, 4328, 4363, 4397, 4398, 4399, 4400; D3 frames 6159, 6166, 6185, 6600, 6765, 6815, 7000, 7100, 7130, 7150, 7250; D2 has none. All match on mandatory gameplay fields.

Classified residual events by field:

| Scenario | Field | Events | Classification |
|---|---|---:|---|
| D1 | `oam.cursor` | 112 | TIMING_DIFFERENCE/PRESENTATION |
| D1 | `room.script_start_index` | 5 | TIMING_DIFFERENCE |
| D1 | `scroll.map_col` | 23 | TIMING_DIFFERENCE |
| D2 | `oam.cursor` | 112 | TIMING_DIFFERENCE/PRESENTATION |
| D2 | `room.script_start_index` | 5 | TIMING_DIFFERENCE |
| D2 | `scroll.map_col` | 23 | TIMING_DIFFERENCE |
| D3 | `audio.ch1.sfx_id` | 4 | TIMING_DIFFERENCE |
| D3 | `audio.ch3.sfx_id` | 1 | TIMING_DIFFERENCE |
| D3 | `audio.current_song` | 1 | TIMING_DIFFERENCE |
| D3 | `audio.desired_song` | 1 | TIMING_DIFFERENCE |
| D3 | `audio.song_countdown` | 108 | TIMING_DIFFERENCE |
| D3 | `oam.cursor` | 190 | TIMING_DIFFERENCE/PRESENTATION |
| D3 | `room.script_start_index` | 5 | TIMING_DIFFERENCE |
| D3 | `scroll.map_col` | 29 | TIMING_DIFFERENCE |
| D3 | `secret.anim_tick` | 629 | PRESENTATION_DERIVED_STATE_DIFFERENCE |
| D3 | `secret.cooldown` | 319 | PRESENTATION_DERIVED_STATE_DIFFERENCE |

Residual classes (all non-mandatory; no gameplay/RNG field mismatches):
- **Blocking-load / exit-resume presentation frames**: `oam.cursor`, `scroll.map_col`, `room.script_start_index` differ mid-load because the IR emits from its staged load state; the final loaded values converge and all non-load frames match (except the items below).
- **`$CFC6-$CFDA` conditional cooldown (`$0590=$98`, U8)**: not modeled (`enable_cooldown_write=false`) because it depends on vblank-overrun cycle timing. In capture its nonzero windows (D3 6660–6811 and 6908–7074, frozen during blocking load 7015–7029) suppress the hidden-secret scan, explaining `secret.cooldown` (319), `secret.anim_tick` (629) and 53 of the D3 `oam.cursor` frames. Presentation-only.
- **Single frame D1/D3 3775**: one room 0x0F frame with a one-sprite-set script/entity draw edge difference (8 bytes cursor).
- **Audio timing**: at the Room 0x11→0x2D commit (D3 frame 5724) the original `$84D7` runs after the capture snapshot boundary while the tick model sets desired song/countdown at commit; this yields one-frame differences in `audio.desired_song` (1) and later `audio.current_song` (1) and a constant 1-frame phase offset in `audio.song_countdown` (108 frames) until the countdown reaches 0. SFX slot `0xAB` sentinels clear one frame early on duration expiry (`audio.ch1.sfx_id` 4, `audio.ch3.sfx_id` 1). Audio driver state/APU/sound/music events otherwise match.

### 5.2 Determinism and ROM independence

- 3 separate subprocess runs per scenario, each from a fresh temporary directory containing only a copied IR directory (`game_ir.json` + assets) and scenario, produce byte-identical summaries and traces (`verification/determinism_report.json`, `verification/traces/d{1,2,3}_trace.json`).
- ROM-independence check: executing the runtime in a subprocess confirms `rom_inspector` is never imported (`rom_inspector_imported: false`).
- Frame-counter ownership validated: exactly one write to `frame` in the whole document, inside `nmi_tick`.

### 5.3 Compatibility

| Document | Version | Schema | Semantic | Runtime smoke | Result |
|---|---|---|---|---|---|
| `output/semantic-model-v2/phase-8/vertical_slice/game_ir.json` | 0.8.0 | True | True | 120 ticks, final `ddce93729fc49b06…` | OK |
| `output/semantic-model-v2/phase-9/vertical_slice/game_ir.json` | 0.9.0 | True | True | 120 ticks, final `0aa8c3ceea9a6ab2…` | OK |
| `output/semantic-model-v2/phase-10/vertical_slice/game_ir.json` | 0.10.0 | True | True | 120 ticks, final `19641fe25db78e14…` | OK |
| `output/semantic-model-v2/phase-11/vertical_slice/game_ir.json` | 0.11.0 | True | True | 120 ticks, final `27b70d27486e0c53…` | OK |
| `output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` | 0.12.0 | True | True | 120 ticks, final `51bd28bb1c8d0e83…` | OK |
| `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json` | 0.13.0 | True | True | 200 ticks, final `b8651260c063f2f2…` | OK |

Schema copies identical: True; schema `$id`: `https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json`.

### 5.4 Tests

Full suite (`verification/pytest_results.json`): **469 passed, 6 failed**. The 6 failures are exactly the pre-existing historical checks: `test_phase11_schema::test_v11_schema_copies_identical_and_new_defs_present`, `test_phase12_schema::test_v12_schema_copies_identical_and_new_defs_present` (hardcoded 0.12.0 `$id`), and four `test_phase13a_preservation` tests (hardcoded pre-Phase-14 hashes of the approved shared files plus the obsolete additive whitelist). No new test fails; new Phase 14 tests:

- `tests/game_ir/test_phase14_schema.py` — schema/loader gates, reset profiles, canonical T02/scratch, handlers, single frame writer, scenarios, package manifest/completeness.
- `tests/game_ir/test_phase14_runtime.py` — `$FC11` wrap/cursor law, `$D63F` expansion/clipping, room entry init, vblank cooldown gate/PPU queue, item-handler lookup/map, reset profiles, `$B43F` tables/config, RNG/camera, deterministic replay + frame increment.
- `tests/game_ir/test_phase14_differential.py` — saved differential/determinism reports and live mandatory-state replay against D1/D2/D3.
- `tests/game_ir/test_phase14_preservation.py` — starting-state manifest, ROM/v0.12 hashes, no Git, deliverables and manifest integrity, additive-only new files.

### 5.5 Preservation

- Starting-state manifest: 8572 entries checked; changed=4 (exactly the approved 4), missing=0, unexpected changed=[], `resources.py` restored/unchanged=True, new files outside phase-14/tools/tests=[], ROM unchanged=True, accepted v0.12 IR unchanged=True, no `.git`.
- `verification/preservation_report.json` contains the full lists and hashes.

### 5.6 Audio

- Bank-8 APU driver model (`systems/audio_driver.py`) runs each NMI with deferred song countdown and channel state; runtime emits deterministic `sound`/`music`/APU-register events. Audio driver state, APU writes, and sound/music event streams match the captures; residual audio differences are limited to the classified timing events in §5.1 (countdown phase at one transition; five 1-frame SFX-slot sentinel clears). Full waveform/sample synthesis remains out of scope (U05/U18/U25).

## 6. Quality gate register (QG-01..QG-27)

Machine-readable: `quality-gates/quality_gates.json` and `quality-gates/QG-XX.json`. Tally: 24 PASS, 3 PARTIAL, 0 FAIL.

| Gate | Status | Explanation | Evidence |
|---|---|---|---|
| QG-01 | **PASS** | Phase 14 starting-state manifest present and every entry re-hashed against the working tree. | 8572 entries; manifest sha256 04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd |
| QG-02 | **PASS** | Only the four approved shared files differ from the starting state; resources.py is byte-identical to its starting hash. | changed=['docs/game-ir/game-ir.schema.json', 'src/game_ir/loader/__init__.py', 'src/game_ir/runtime/engine.py', 'src/game_ir/schema/game-ir.schema.json']; resources_restored=True |
| QG-03 | **PASS** | Historical test failures are exactly the known schema-$id / Phase 13A-hash / obsolete-whitelist set; no regressions. | pytest: 469 passed, 6 failed; unexpected=[] |
| QG-04 | **PASS** | ROM SHA-256 unchanged. | 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05 |
| QG-05 | **PASS** | $B43F branch ledger complete and bounded in IR tables/procedures (21 nodes / 30 stages / 14 checks); active branches are STATIC_ONLY pending D4 natural capture. | evidence/b43f_branch_ledger.json; reports/B43F_OAM_RNG_ANALYSIS.md |
| QG-06 | **PASS** | $D63F metasprite descriptor inventory round-tripped into IR resource (121 descriptors / 431 sub-descriptors / 1047 sprites) with exact cursor/clipping law. | resources.metasprite_descriptors; graphics/metasprites |
| QG-07 | **PASS** | Shared scratch $0517-$052E modelled as 24 canonical room-scope variables, cleared at room entry ($8782); D1 $B252 cross-check matches mandatory state. | variables scratch.0517..052E; D1 differential |
| QG-08 | **PASS** | Final v0.13.0 Game IR is schema-valid and semantic-reference-valid with extensions.phase14 gate. | ir_version=0.13.0; schema_valid=True |
| QG-09 | **PASS** | Both schema copies are byte-identical. | sha256=59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf |
| QG-10 | **PASS** | Collision tables/aux masks integrated for target rooms; mandatory differential fields match in D1/D2/D3. | physics/collision.json; differential results |
| QG-11 | **PASS** | Dynamic tile updates/PPU queue separated from collision aux masks; mandatory state matches. | scripts/procedures.json; differential results |
| QG-12 | **PASS** | Canonical T02 state cells (18) and handler variants integrated; all mapped T02 state bytes match in D1/D2/D3. | objects/t02_state.json; differential results |
| QG-13 | **PASS** | Room script streams/global handlers integrated incl. bridge, cart, dynamite, control-machine, $B9FA scratch particles, $B252/$B129 bonus groups and $B43F lair. | scripts/procedures.json; world/room_scripts.json |
| QG-14 | **PARTIAL** | OAM/RNG execution order, cursor-coupled RNG branches and frame-counter ownership are reproduced and mandatory state matches; however OAM cursor ($15, presentation-only) still differs on blocking-load/exit-resume frames, on frames inside the capture's $0590 cooldown window (unmodeled $CFC6 write), and on D1/D3 frame 3775. All are classified presentation/timing differences; no RNG or gameplay field mismatches. | loading_frame_checks and classified_events in verification/differential_d*.json |
| QG-15 | **PASS** | Bonus meter ($F328/$F374), dialog/retry gates and $AA mode axis reproduced; D1/D2/D3 mandatory fields match. | differential results; D1 checkpoints |
| QG-16 | **PASS** | Mine elevator state machine (vertical_lift_object $9DDC-$9FED, lift table $9DA6 entries 5-8) reproduced; rooms 0x2D/0x2E lifts are runtime-verified in D3 (ride coverage 6720-7030), room 0x2F lift is statically modelled only (no 0x2F capture, U44); item handler 3/31 etc.; D3 mandatory state matches. | D3 differential; physics/movement.json; U44 |
| QG-17 | **PASS** | Record->handler item-use dispatch table (32 descriptors: 30 decoded, 2 stub; 8 out-of-table indices 32-39 unused) and the inventory queue/display slots are reproduced; D1/D2/D3 item-use and D3 lift mandatory fields match (handlers 1, 4 and 31 dispatched in D1-D3; other handlers static-only, U21/U51). | items/*.json; differential results; U21/U51 |
| QG-18 | **PARTIAL** | Five reset profiles (cold, soft, death_respawn, game_over_new_game, room_change) are encoded and schema-validated; room_change is runtime-verified in D3. death_respawn_tick and $8162 respawn are implemented from static decode and game over emits game.over only (game-over -> title/new-game reset not wired), but no capture exercises death, game over or reset; death/game-over/soft/cold profiles remain runtime_verified=false (U31, U42, U48). | reset_profiles; metadata/completeness.json; U31/U42/U48 |
| QG-19 | **PASS** | D1 differential: 757 mapped variables over 3501 ticks; mandatory mismatches=0; 140 classified timing/presentation events. | verification/differential_d1.json |
| QG-20 | **PASS** | D2 differential: 757 mapped variables over 3960 ticks; mandatory mismatches=0; 140 classified timing/presentation events. | verification/differential_d2.json |
| QG-21 | **PASS** | D3 differential: 757 mapped variables over 6400 ticks; mandatory mismatches=0; 1287 classified timing/presentation events. | verification/differential_d3.json |
| QG-22 | **PARTIAL** | OAM/RNG branches validated on D1 (cursor/RNG couplings) and D3 (skip branch); no D4 natural-input capture was made, so $B43F active animation branches (U45/U62), $B129 active path (U47), on-screen $D63F usage (U49) and the $B9FA active path (U46) remain STATIC_ONLY. | unresolved registry U45/U46/U47/U49/U62; reports/B43F_OAM_RNG_ANALYSIS.md |
| QG-23 | **PASS** | Three isolated subprocess runs per scenario are byte-identical; runtime check confirms rom_inspector is never imported. | verification/determinism_report.json |
| QG-24 | **PASS** | v0.8.0–v0.12.0 documents load, validate and execute in the v0.13 runtime; v0.13 document validates under the 0.13 schema. | verification/compatibility_report.json |
| QG-25 | **PASS** | Full pytest suite: all historical failures classified and explained; no unexpected failures. | 469 passed, 6 failed |
| QG-26 | **PASS** | Protected artifacts preserved (ROM, accepted v0.12 IR, Phase 13A baseline, Phase 13 static evidence, starting-state files); no Git repository created; additive package/tests/tools only. | verification/preservation_report.json |
| QG-27 | **PASS** | Complete SHA-256 artifact manifest generated covering Phase 14 outputs, shared-file changes, tools and tests. | artifact_manifest.json |

## 7. Acceptance criteria

| # | Criterion | Status | Notes |
|---:|---|---|---|
| 1 | Game IR v0.13.0 schema-valid and independently executable | MET | Loader strict schema + semantic validation pass; runner executes from IR+scenario only, no ROM import. |
| 2 | Integrated mechanics grounded in ROM evidence | MET | All Phase 14 mechanics implemented from decoded ROM routines/Stage A evidence; static-only branches disclosed (QG-22, U45–U62). |
| 3 | D1/D2/D3 reproduce mandatory state/events | MET | 0 mandatory mismatches across 757 variables × 13,861 ticks; checkpoints/all key events match; residual presentation/timing events classified. |
| 4 | OAM-dependent RNG causal model | MET | Cursor-coupled `$FC9E` RNG branches reproduced; all mapped RNG bytes match; cursor presentation residuals classified (QG-14 PARTIAL). |
| 5 | Mine elevator / item-use deterministic in IR | MET | D3 mandatory state matches; handlers 1/3/31 etc. exercised; 3× isolated determinism identical. |
| 6 | 3× isolated scenario executions identical | MET | Byte-identical summaries/traces per scenario (QG-23). |
| 7 | v0.8–v0.12 fixtures remain compatible | MET | All historical docs load/validate/run; historical tests unchanged with only the 6 known failures. |
| 8 | No protected historical artifact silently modified | MET | Starting-state re-hash: only approved 4 changed; ROM/v0.12/Phase13A/Phase13 static preserved; no Git. |
| 9 | Remaining unknowns explicit and traceable | MET | 56 unresolved registry items with classifications/impact in IR, package and this report (§8). |
| 10 | Final report supports independent reproduction | MET | This report + §10 commands + scripts + manifests/tests; deterministic artifacts. |

## 8. Incomplete / uncertain items and unresolved registry

### 8.1 Classification summary

Counts reflect the Phase 14.1 corrected package registry (`game_package/metadata/unresolved_registry.json`; see §14). The immutable Game IR v0.13.0 embedded `unresolved` array retains its as-built wording/classifications (U42 UNKNOWN, U31 NOT_IMPLEMENTED, U01/U21 OUT_OF_SCOPE, U43 UNKNOWN, etc.) and was not modified in Phase 14.1.

| Classification | Count |
|---|---:|
| ACCEPTED_LIMITATION | 9 |
| HYPOTHESIS | 1 |
| INFERENCE | 1 |
| NOT_IMPLEMENTED | 1 |
| NOT_REACHED | 1 |
| OUT_OF_SCOPE | 10 |
| PRESENTATION_DIFFERENCE | 11 |
| STATIC_ONLY | 15 |
| UNKNOWN | 3 |
| UNRESOLVED | 4 |

### 8.2 Items requiring runtime capture or further analysis (highlights)

- `$B43F` active animation branches in room 0x2E (`$9D>=5`), cave-region extra trigger semantics, egg/hit path: implemented from the Stage A ledger but STATIC_ONLY (U45, U62).
- `$B129` room 0x2F bonus group, `$B9FA` active particle path, `$D63F` on-screen usage in target rooms: STATIC_ONLY (U46, U47, U49).
- Player mode/death/respawn: mode axis, input gating and the immediate mode=1 transition are modelled and capture-verified (D1 frames 4398-4400); full death animation progression ($8130 mode increments in anim states 7/9), $8162 respawn and game-over detection are implemented from static decode only; the game-over -> title/menu/new-game path is not wired (U58). Reset profiles P1-P5 are encoded; only room_change is runtime-verified in D3; death/game-over/soft/cold are not capture-exercised (U01, U31, U42, U48, QG-18).
- `$CFC6` conditional `$0590=$98` vblank-overrun write and soft-reset combo mapping unresolved (U56/U08-area); causes classified cooldown/cursor residuals (not gameplay state).
- Presentation handlers and `$9754`/`$976C` absolute PPU addresses, metasprite visual meaning, select-menu/title paths, unmodeled exits (room 0x2E stub 0x7D, room 0x11 fallback 0x12): STATIC_ONLY / OUT_OF_SCOPE (U40, U50, U55, U57–U60).
- Per-frame raster palette writes, HUD sprite side effects, CHR-RAM streaming atomicity, APU waveform synthesis: ACCEPTED_LIMITATION/PRESENTATION_DIFFERENCE (U05–U07, U13–U15, U18, U23–U25).

### 8.3 Full unresolved registry (56 items)

Corrected Phase 14.1 registry (package metadata); the immutable Game IR v0.13.0 `unresolved` array retains the as-built text for entries corrected in Phase 14.1 (see §14).

| ID | Classification | Description |
|---|---|---|
| U01 | STATIC_ONLY | player.mode ($AA) != 0 axis and mode-gated input are modelled in v0.13 via death_respawn_tick ($8130/$D0C8/$8162) and $85D2 gating. The immediate transition to mode=1 (meter=$5F, timer=$64, display stepping) and the resulting mode-1 behaviour are capture-verified on D1 frames 4398-4400 (anim_state=5: world_x 555, screen_y 108->109->110). Full death animation progression (anim states 6->7/8->9 driving mode 1..$7F), $8162 respawn and game-over detection are implemented from static decode but not exercised by D1-D3 (U31, U48); game-over title/menu/new-game transition is out of scope (U58). |
| U02 | OUT_OF_SCOPE | player.submode ($AE) == 2 auto-movement branch and its jump logic are not reconstructed; player_update emits unresolved_behavior (code 4) and forces tmp.a=0 when submode != 0. The unexercised $B9FA active path can set $AE=2 (U46); D1-D3 never enter it. |
| U03 | OUT_OF_SCOPE | Phase 12 corrected $03C9 from the misidentified 'column-stream/auto-move block flag' to script.lift.overlap ($9DDC-$9FED vertical-lift $F81A overlap, which also gates the $874F ambient-decor RNG); the lift state machine including auto-move modes $02/$FE and the $03CB inverted-control branch (player.control_invert, horizontal_move $86BF-$86C8) are modelled in v0.13. The remaining unmodelled auto-movement branch is the player submode $AE==2 path (U02), which emits unresolved_behavior. |
| U05 | ACCEPTED_LIMITATION | APU waveform/sample synthesis is not reconstructed (same limitation as U18/U25); v0.13 models the bank-8 APU driver, channel state and register-write/event streams deterministically. SFX 9/12/15/19 and Songs 8/11 are exact at the register/event level since v0.11; Phase 14 adds SFX 3/6/8/14/16/18 and song-request events with the classified timing residuals in verification/differential_d*.json. |
| U06 | PRESENTATION_DIFFERENCE | F2CD/$F328 HUD sprite and nametable side effects (OAM $0208-$0247, VRAM streams $D2F5/$D2FD) are not reconstructed. Background HUD score digits are updated from semantic score. |
| U07 | PRESENTATION_DIFFERENCE | Per-frame raster palette writes in bank-8 playfield renderer (e.g., $811E/$DAB9 at checkpoint palettes) are not reproduced; renderer uses the static room/sprite palettes. |
| U08 | UNKNOWN | An animated decorative OAM sprite at X=12,Y=109 with cycling tiles 0x4F-0x52 is unidentified and omitted. |
| U09 | ACCEPTED_LIMITATION | Original player metasprite renderer scratch $BA shift and OAM clipping/carry edge behaviour are not modeled; semantic anim_flip and relative part offsets are used. |
| U10 | PRESENTATION_DIFFERENCE | Scroll map-cursor $52/$53, VRAM queue pointer $03E7/$03E8 and nametable ring rendering state are not modeled; gameplay scroll state $4E/$4F/$11/$03BB/$03BC is modeled exactly. |
| U11 | ACCEPTED_LIMITATION | Room-0 script object handler 3 (world X $0164, Y $2E) is encoded for completeness but is unreachable by normal jump height in room 0. |
| U12 | PRESENTATION_DIFFERENCE | Phase 8 correction: $0582 was labeled 'lives'; new natural evidence shows $0582 is high byte of B8C5 ambient decorative-animation/timer state and changes 2->3 at frame 1252 while HUD life icons remain two static $D3 tiles. HUD icons are modeled as constant 2 (hud.life_icons); $0581-$0589 ambient state is presentation-only and not state-mapped. |
| U13 | PRESENTATION_DIFFERENCE | Room 0x0E CHR-RAM/nametable streaming across the 14-tick blocking load (frames 1572-1589) is applied atomically by the runtime at scene switch; CHR and background are verified at stable frames 1590, 1600 and 1700. |
| U14 | ACCEPTED_LIMITATION | Original C500 column streaming progresses scroll map_col unevenly across the first ticks of each blocking load (e.g., frames 1572-1574: 20, 22, 25, 26) with CPU/PPU cycle-dependent pacing; the IR computes the exact initial/final scroll state (frame 1572 header fields, frame 1575 final state) but holds the pre-stream initial map_col during loading. |
| U15 | PRESENTATION_DIFFERENCE | The two deferred $9754 records registered by key/door use (tail bytes 0D 04 2C 34) drive presentation-side door-opening animation/graphics; they are recorded as event metadata only. |
| U18 | ACCEPTED_LIMITATION | APU waveform/sample synthesis is not reconstructed (same limitation as U05/U25); v0.13 models the bank-8 APU driver, channel state and register-write/event streams deterministically. SFX 9/12/15/19 and Songs 8/11 are exact at the register/event level since v0.11; Phase 14 adds SFX 3/6/8/14/16/18 and song-request events with the classified timing residuals in verification/differential_d*.json. |
| U20 | PRESENTATION_DIFFERENCE | B8C5 ambient effect sprite drawing ($BA4B-$BAC9) and T13/decorative OAM groups are presentation-only and excluded from semantic OAM. |
| U21 | STATIC_ONLY | T13 item-use dispatch IS implemented in v0.13: bank0 $8BC0 generic dispatch reads T13 record byte 6 ($F599 stride 10) and indexes the 32-entry jump table $8C3D-$8C7C; resources.item_use_handler_table maps all 64 records to handler indices 0-31 and resources.item_use_handlers holds 32 descriptors (30 decoded, 2 stub: 0 noop, 4 dispatch-guard no-op); indices 32-39 are out-of-table and unused. Runtime dispatch is exercised in D1/D2/D3 for handler 1 (record 9 door key, D1/D2/D3 tick 576), handler 4 (record 7 rope no-op, D3 tick 4045) and handler 31 (record 2 wrench, D3 tick 5264); the remaining 29 descriptors are static-only (U51) and no capture dispatches handler 0. |
| U22 | ACCEPTED_LIMITATION | T02 handler-3 toggle table: Phase 10/14 extract only params 0..11 (36 bytes, bank1 $8C18-$8C3B) of the bank-1 handler-3 table; params 12..38 used by other rooms (T02 script-table entries for rooms 0x01, 0x03, 0x04, 0x05, 0x07, 0x12, 0x13, 0x17, 0x19, 0x1A, 0x1B, 0x1C, 0x1E, 0x21, 0x22, 0x23, 0x29, 0x2B, 0x2C, 0x30) are not extracted or validated. ROM inspection shows the same bank-1 table continues at $8C3C-$8C8C with 27 further 3-byte [x_lo,x_hi,y] records (handler-3 params 12..38; 39 records total), immediately followed by the handler-5 table at $8C8D. The earlier statement that params >= 12 read into the bank-0 $8C3D T13 item-use jump table is a bank/address conflation and is incorrect. Modelled rooms use handler-3 params 0, 6, 7, 8, 9, 10, 11 only. |
| U23 | PRESENTATION_DIFFERENCE | CHR-RAM T13 object tile slots ($E7-$FA) persist in original hardware across room changes; the runtime uses static per-scene CHR images (chr.room0 / chr.room0e). |
| U24 | ACCEPTED_LIMITATION | Original C500 32-column nametable streaming pace during the two blocking loads (frames 1572-1574 and 1614-1616) is CPU/PPU-cycle-dependent; IR holds the pre-stream map_col until the step-4 finalization, and the F883 script-index scan of the return transition is committed at load step 1 rather than mid-frame. |
| U25 | NOT_IMPLEMENTED | APU waveform/sample synthesis (oscillator/noise/LFSR/envelope clocking at audio rate) is not implemented; v0.11 stops at verified APU register writes and driver/channel state. |
| U28 | OUT_OF_SCOPE | Room 0x0D A5E1 scripted transitions 6 (->Room 2 at x1904,y136, flag 6) and 14 (->Room 3 at x1136,y152, flag $FF) are outside the explored natural path and not modelled; Room 0x0D top exit ($C75D -> Room 12) likewise. |
| U29 | NOT_REACHED | Room 0x0E T13 records 26 (x2372,y104) and 52 (x2380,y240) and Room 0x0D T13 records 18/51 remain unobserved beyond gaps in the explored natural input budget; Room 0x0E T02 handler-0 param 28 (x2018) is active (oscillating; mapped state $04EB/$04EC matches capture) but no player interaction/trigger was observed. |
| U30 | UNKNOWN | Room 0x0E script $AE0B prize/score branch ($C3/$C4 == $A7/$AD -> $0748 timer, score +1 at digit 2, sprite 0x75) was not reached; only the dx<3 $F328(+$60) hazard branch is observed/modelled. |
| U31 | STATIC_ONLY | Player death/respawn path, separated by component: (1) mode axis and input gating are modelled via death_respawn_tick ($8130) and $85D2 gating; (2) the immediate transition into mode=1 (meter=$5F, timer=$64, display stepping) is modelled via meter_add/$F328 and capture-verified on D1 frames 4398-4400; (3) full death animation progression (mode 1..$7F incrementing while anim_state is 7 or 9; animation states 6->7 / 8->9 from the animation scripts) is implemented from static decode but not capture-exercised; (4) $8162 respawn (checkpoint restore, DEC $94, $80F8 reset_vars, room_entry_init, song request, same-room reload) is implemented from static decode but not capture-exercised; when $94 underflows to $FF the runtime emits game.over only and does not wire game-over -> title/menu -> new-game reset (U58); (5) reset-profile semantics are encoded separately (U42, QG-18); (6) D1-D3 capture coverage is limited to the three mode=1 frames 4398-4400 and room_change in D3. |
| U32 | OUT_OF_SCOPE | T02 handlers 1, 4, 7, 11 and 13 in non-target rooms remain unmodelled/out of scope; Room 0x0D handler-6 drawing tiles are presentation-only (movement/meter/cursor accounting modelled, tiles not rendered). Phase 14 models T02 handlers 0, 2, 3, 5, 6, 8, 9, 10 and 12 in the modelled rooms (including h5/h9/h10/h12 in rooms 0x11/0x2D/0x2E/0x2F); the T13 item-use jump table $8C3D/$8BC0 IS modelled (U21), not unmodelled. |
| U33 | OUT_OF_SCOPE | Room 0x0F bottom exit records: $C76C threshold 500 -> room 0x13 (decimal 19), $C76F threshold 65535 -> room 0x11 (decimal 17). Room 0x11 IS reconstructed as scene room_11 (room_id 17) and the $C76F exit was naturally exercised in D1 at frame 4126 (0x0F->0x11, 13-tick load, zero mandatory mismatches); room 0x13 (decimal 19) is NOT reconstructed and the $C76C exit remains unmodeled (runtime raises if triggered; Phase 12 naturally observed commit frame 2421 in probe_room15_left_exit). Natural reachability of both targets was observed in Phase 12 and recorded in phase-12/evidence/world_graph.json; the v0.13 IR exit record and package world/exits.json still carry the Phase 12 annotations modeled=false/target_scene=null and 'target Room 0x11 not reconstructed' (unchanged in Phase 14.1). |
| U34 | UNKNOWN | Room 0x0F special secret: the $99FD trigger branch (gate world_x_hi < 3, $0724==0, anim_state $10, queue.b3 != $24, buggy F84C box (464, queue.b3) half (20,10) -> request anim state $11 and increment anim_index) is modelled; the $910E pickup/prize state machine (sets $0724, queues item, awards score) is not implemented, and a natural pickup has not been observed. |
| U35 | PRESENTATION_DIFFERENCE | Bank-14 $BEE1 ambient snow OAM sprites (random via $FC9E into remaining OAM slots) are not represented in semantic OAM; their RNG consumption, $B4/$B5 state effects and gate are modeled. |
| U36 | HYPOTHESIS | Exit-resume NMI suppression is modeled by the inferred record field resume_nmi_skip_world_x_lt (Room 0x0D bottom exit: 1024 from Phase 11; Room 0x0F top exit: 2048 inferred in Phase 12 from Scenario B commit world_x 1253 skipped vs Scenario A commit world_x 2147 not skipped; exact mechanism/cycle alignment not established and no cycle-exact PPU alignment model is implemented). |
| U37 | PRESENTATION_DIFFERENCE | CHR-RAM carrying after Room 0x0F -> Room 0x0E leaves room-0x0E bytes not overwritten by the 0x0F visit; a static per-scene tileset cannot represent both pre- and post-Room-0x0F states. |
| U38 | OUT_OF_SCOPE | T02 handlers 1, 4, 7, 11 and 13 (and h4 init $942F) in non-target rooms remain out of scope/unmodelled. Reconstructed T02 handlers in the 8 modelled rooms: h0, h2, h3, h5, h6, h8, h9, h10, h12 (h5/h9/h10/h12 in rooms 0x11/0x2D/0x2E/0x2F; h6 in 0x0D/0x11; h0/h2/h3/h8 across target rooms). Runtime capture exercise in D1-D3: h0/h2/h3/h6/h8/h9/h5/h10 are processed in visited rooms with mapped state or trigger effects matching capture; h12 is evaluated in rooms 0x2D/0x2E during D3 with no pickup overlap triggered; h1/h4/h7/h11/h13 are unmodelled. |
| U39 | ACCEPTED_LIMITATION | Room 0x11 $B252, room 0x2F $B129 and room 0x2E $B43F are reconstructed as explicit handlers with shared scratch $0517-$052E (superseded Phase 13 unmodeled_script_handler). |
| U40 | OUT_OF_SCOPE | Special stub 0x7D (mine cart ride) target of room 0x2E top exit record $C859 threshold 200 is not reconstructed; in-room cart trigger ($99A2) state $1D is modeled. |
| U41 | PRESENTATION_DIFFERENCE | OAM cursor accounting is implemented for $B43F/$D63F/$B252/$B129/$B9FA/$BAFC/$95DA/$99A2/$9D1B/$FC11 and the thrown-item display slot; residual oam.cursor differences are confined to three classified presentation/timing sources: blocking-load/exit-resume frames, frames inside the capture's $0590 cooldown window (unmodeled $CFC6 write; D3 6660-6811 and 6908-7074), and D1/D3 frame 3775 (one room 0x0F draw edge). No gameplay/RNG field mismatches. |
| U42 | STATIC_ONLY | Death/reset persistence of elevator flags $0738-$073B is statically resolved: P1 cold reset and P2 soft reset clear the flags; P3 death/respawn, P4 game over -> title/new game and P5 room change preserve them. Runtime validation is separate: P5 room_change is runtime-verified in D3 (frames 5724/7015/7299); P1/P2/P3/P4 are runtime_verified=false because no capture exercises reset/death/game-over. Static semantic certainty does not imply runtime verification (QG-18 PARTIAL). |
| U43 | UNRESOLVED | Cymbals conflict: T13 record 58 is placed in room 0x2D by ROM; handler 24's room branch requires room 0x06; the guide claims the under-bridge area. The ROM placement and handler guard facts are statically decoded but the conflict is not resolved (duplicate summary in U53). |
| U44 | ACCEPTED_LIMITATION | Room 0x2D/0x2E/0x2F exits and lifts beyond the naturally captured route are statically modeled but only partially runtime-observed. |
| U45 | STATIC_ONLY | $B43F active branches in room 0x2E ($9D>=5): stages/RNG/cursor/egg/hit path modelled from the Stage A ledger; active branches not exercised by D1-D3. |
| U46 | STATIC_ONLY | $B9FA active particle path (room 0x11/0x2D) gate early-returns in all captures; spawn/collision/scroll-adjust path modelled statically. |
| U47 | STATIC_ONLY | $B129 room 0x2F bonus group modelled; room 0x2F not visited by natural captures. |
| U48 | STATIC_ONLY | Death/respawn progression ($8130/$8162/$80F8) is implemented in death_respawn_tick and reset_profiles encode P1-P5, but the death path is not capture-exercised: no capture exercises death animation progression, respawn or game over; the runtime emits game.over on life underflow without wiring the game-over -> title/menu -> new-game reset (U58). runtime_verified=false for death/game-over; only the mode=1 transition (D1 4398-4400) and room_change (D3) are capture-verified. |
| U49 | STATIC_ONLY | Metasprite drawing ($D63F) implemented with 121-descriptor inventory; target call sites clipped offscreen in D3. |
| U50 | STATIC_ONLY | Handlers $87A5/$87C7/$A30D/$A2F9/$B8D3 identity/presentation; control_machine_draw cursor modelled. |
| U51 | STATIC_ONLY | Item-use handlers other than 1/4/31 (28 decoded handlers + handler 0 stub; handler 4 stub is excluded and capture-consistent) are declarative descriptors with static semantics; non-target-room animation slots remain descriptive (handlers 20, 21, 24 are execution=descriptive). |
| U52 | STATIC_ONLY | Record 61 dynamite acquisition path is in unmodeled room 0x1C; handler 25 rule encoded for room 0x2F. |
| U53 | UNRESOLVED | Record 58 cymbals placement conflict (ROM room 0x2D vs guide) remains unresolved; this is a duplicate summary of U43. |
| U54 | UNRESOLVED | SFX 3 during lift ride ($82CF) supplement not modelled in events. |
| U55 | STATIC_ONLY | $9754/$976C dynamic tile updates modelled as symbolic PPU queue (tile,X,Y); absolute nametable addresses depend on live scroll. |
| U56 | STATIC_ONLY | $9A/$8E pause/dialog gates modelled as variables init 0; soft-reset combo mapping and $CFC6 $0590=$98 write unresolved. |
| U57 | OUT_OF_SCOPE | Room 0x2E top exit threshold 200 -> special stub 0x7D and room 0x11 bottom fallback 0x12 remain unmodeled exits. |
| U58 | OUT_OF_SCOPE | Select-menu path ($F056/$E129, $0D&0x20) and title/menu/game-over rendering unmodeled. |
| U59 | OUT_OF_SCOPE | Metasprite visual appearance / tile semantics not claimed. |
| U60 | UNRESOLVED | $03D4/$03CD periodic NMI update, $FF97 call and PPU pipeline details unmodeled. |
| U61 | INFERENCE | Exact ROM mechanism suppressing the $48 increment during blocking load frames is INFERENCE (gated in nmi_tick by loading/exit_resume/script_mode). |
| U62 | STATIC_ONLY | B43F cave-region extra trigger semantics beyond the ledger ($9D==6/$9C thresholds) implemented from ledger; not capture-exercised. |

Full impact/evidence fields: `game_package/metadata/unresolved_registry.json` (corrected Phase 14.1 registry); the immutable `vertical_slice/game_ir.json` `unresolved` array preserves the as-built text.

## 9. Known residual timing/presentation differences (disclosed, not hidden)

- Mandatory gameplay-state mismatch count is **0** across all scenarios; the following are non-mandatory and explicitly classified in `verification/differential_d*.json`:
  - D1/D2: `oam.cursor` 112 each (load-frame cursor accounting, cooldown window, D1 frame 3775), `scroll.map_col` 23 each, `room.script_start_index` 5 each.
  - D3: `oam.cursor` 190, `secret.anim_tick` 629, `secret.cooldown` 319, `audio.song_countdown` 108, `scroll.map_col` 29, `room.script_start_index` 5, `audio.ch1.sfx_id` 4, `audio.desired_song` 1, `audio.current_song` 1, `audio.ch3.sfx_id` 1.
- None affects gameplay fields, score, item use, lift state, RNG bytes, or mandatory events; no mandatory mismatch was filtered or hidden.
- `song_update_pending` and the finalize-frame NMI guard exist as optional schema/engine capabilities but are not emitted by the final IR because commit-frame sub-frame cycle alignment differs between transitions (measured from D3 frames 1571 vs 5724) and cannot be decided semantically without a cycle-exact model.

## 10. Independent reproduction

Prerequisites: Python 3 with repository `src/` importable; extracted assets already present under `output/semantic-model-v2/phase-14/vertical_slice/assets`; no ROM/emulator is needed for runtime/validation.

```bash
# 1. Re-apply the additive v0.13 schema (idempotent) and rebuild the final IR
python tools/game_ir/patch_schema_14.py
python tools/game_ir/build_phase14.py
# 2. Rebuild the extracted game package
python tools/game_ir/build_phase14_package.py
# 3. Run one scenario in the independent runtime
python tools/game_ir/run_phase14_runtime.py --scenario output/semantic-model-v2/phase-14/scenarios/d2_wrench_scenario.json --out /tmp/d2_summary.json
# 4. Full Stage D/E/F verification (differential, determinism, compatibility, preservation, pytest, QG, manifest)
python tools/game_ir/verify_phase14.py
# 5. Only regenerate the artifact manifest after editing report/deliverables
python tools/game_ir/verify_phase14.py --manifest-only
```

Expected final checks: D1/D2/D3 `verdict=PASS` with `mandatory=0`, determinism `all_identical=True`, compatibility `all_ok=True`, preservation `ok=True`, QG tally 24 PASS / 3 PARTIAL / 0 FAIL. Determinism runner summaries for each scenario are stored in `verification/determinism_report.json` (summary/trace SHA-256 per run).

## 11. Deliverable index and artifact manifest

All paths relative to `output/semantic-model-v2/phase-14/` unless noted:

- `vertical_slice/game_ir.json` + `vertical_slice/assets/**` — final Game IR v0.13.0 and referenced assets.
- `design/GAME_IR_V0_13_DESIGN.md` (Revision 2, preserved), `design/STAGE_B_CORRECTION_REPORT.md` (preserved), `design/SCHEMA_CHANGELOG.md` (v0.12.0→v0.13.0 diff).
- `evidence/` — Phase 14 starting-state manifest and Stage A static evidence (preserved); `reports/` — Stage A analyses (preserved); Stage A/B holistic working reports remain preserved as historical checkpoints.
- `scenarios/` — Phase 14 D1/D2/D3 scenario copies.
- `game_package/**` — extracted component package (see §4.4; `metadata/package_manifest.json`, `metadata/package_schema.json`).
- `verification/differential_results.json`, `differential_d1.json`, `differential_d2.json`, `differential_d3.json`, `determinism_report.json`, `compatibility_report.json`, `preservation_report.json`, `pytest_results.json`, `traces/d1_trace.json`, `traces/d2_trace.json`, `traces/d3_trace.json`.
- `quality-gates/quality_gates.json` + `QG-01.json`..`QG-27.json`.
- `artifact_manifest.json` — SHA-256 manifest covering 440 Phase 14 outputs, shared-file changes, tools and tests (self excluded).
- `PHASE14_FINAL_HOLISTIC_REPORT.md` — this single consolidated holistic report.
- Modified shared source files: `src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json`, `src/game_ir/loader/__init__.py`, `src/game_ir/runtime/engine.py`; new tools: `tools/game_ir/build_phase14.py`, `build_phase14_package.py`, `patch_schema_14.py`, `phase14_handlers.py`, `phase14_probe.py`, `phase14_rom.py`, `run_phase14_runtime.py`, `verify_phase14.py`; new tests: `tests/game_ir/test_phase14_*.py`.

## 12. Most valuable next step

Capture one short **natural-input D4** session in room 0x2E that advances `$9D` to ≥ 5 and triggers the `$B43F` active animation branches (with two identical repeats as originally planned), and if feasible a death/respawn capture; replay it with the same differential harness. That would convert QG-22 and QG-18 from PARTIAL to runtime-verified, promote U45/U46/U47/U48/U49/U62 from STATIC_ONLY to capture-confirmed where exercised, and leave the Game IR structure unchanged. A secondary optional refinement is a cycle-budget model of the `$CFC6` vblank-overrun condition to remove the remaining presentation-only cooldown/cursor residuals.

## 13. Status and preserved history

**Stage status: 0, A, B, C, D, E and F complete.** The earlier Stage A interim report (`PHASE14_HOLISTIC_REPORT.md`), Stage B report (`PHASE14_HOLISTIC_REPORT_STAGE_B.md`) and preflight report remain on disk unmodified as historical checkpoints/evidence; this document is the single consolidated holistic report for the completed Phase 14 work. No protected artifact was overwritten, no historical test was edited, and no Git repository was initialised.


## 14. Phase 14.1 final consistency audit (2026-12-27)

Phase 14.1 audited the completed Phase 14 deliverables against the actual Game IR v0.13.0, runtime, schema, loader, verification outputs and ROM, and reconciled stale/contradictory documentation and package metadata. The full audit report is `output/semantic-model-v2/phase-14-1/PHASE14_1_AUDIT_REPORT.md`; machine-readable evidence (starting/final SHA-256 manifests, consistency matrix, unresolved-registry audit, quality-gate audit, preservation report, Phase 14.1 artifact manifest and QG register) is under `output/semantic-model-v2/phase-14-1/`.

### 14.1 Files changed in Phase 14.1

- `PHASE14_FINAL_HOLISTIC_REPORT.md` — corrected §4.1 wording, §6 QG-16/17/18/22 rows, §8.1 classification counts, §8.2 highlights, §8.3 registry table; added this §14 audit note.
- `game_package/metadata/unresolved_registry.json` — corrected demonstrably stale or contradictory entries (see §14.2) and recalculated `by_classification`.
- `quality-gates/quality_gates.json`, `quality-gates/QG-16.json`, `QG-17.json`, `QG-18.json`, `QG-22.json` — wording/evidence precision corrections; statuses unchanged (24 PASS, 3 PARTIAL, 0 FAIL).
- `game_package/metadata/package_manifest.json` — derived manifest refreshed for the changed metadata file hash/size (`total_bytes` 1,523,328).
- `artifact_manifest.json` — derived Phase 14 artifact manifest refreshed after the above edits (440 files; exact total in the file).

Deliberately not changed: Game IR v0.13.0 `vertical_slice/game_ir.json` (SHA-256 `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`), both schema copies (`59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf`), loader (`68865d11440e087dbf8364af1bb780eef00ab5f4ddb2e06bae7b2963bd795a18`), runtime engine (`edc1c699759a3c566a83f56a1f63400d282e2b27162798bfbea3ae4d65673a4b`), `resources.py` (`b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed`), extracted assets, package content other than the approved metadata files, historical tests, Stage A/B evidence and design Revision 2, ROM (`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`) and accepted v0.12.0 IR (`2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`).

### 14.2 Substantive corrections

- **U21 / U32 (T13 item-use dispatch)** — the 32-entry bank0 `$8C3D` jump table, record→handler map and 32 handler descriptors (30 decoded, 2 stub; 8 out-of-table indices 32–39 unused) ARE implemented in v0.13 and dispatched in D1/D2/D3 for handlers 1, 4 and 31; the previous "unmodelled" wording was stale. The genuine limitation is the 29 descriptors not capture-exercised (U51) and handler 0 never dispatched. U21 is now `STATIC_ONLY`.
- **U33 (Room 0x0F bottom exits)** — target room 0x11 (decimal 17) IS reconstructed as scene `room_11` and its `$C76F` threshold-65535 exit was naturally exercised in D1 (frame 4126, 13-tick load, zero mandatory mismatches); target room 0x13 (decimal 19) is NOT reconstructed and its `$C76C` threshold-500 exit remains unmodeled (Phase 12 probe observed commit frame 2421). Exit thresholds preserved.
- **U01 / U31 / U48 (player mode, death, respawn)** — separated six concepts explicitly: (1) mode axis/input gating modelled; (2) immediate mode=1 transition (meter=$5F, timer=$64, display stepping) capture-verified on D1 frames 4398–4400; (3) full death animation progression implemented from static decode only; (4) `$8162` respawn implemented from static decode only, game over emits `game.over` only and the game-over → title/new-game path is not wired (U58); (5) reset-profile semantics encoded separately (U42/QG-18); (6) D1-D3 capture coverage limited to D1 4398–4400 and room_change. U01/U31 are now `STATIC_ONLY`; U48 rewritten so it no longer implies the game-over/new-game reset is wired.
- **U42 (mine-lift flag persistence)** — statically resolved (P1/P2 clear; P3/P4/P5 preserve) and reclassified from `UNKNOWN` to `STATIC_ONLY`; runtime validation kept separate (P5 room_change capture-verified in D3; P1/P2/P3/P4 `runtime_verified=false`, QG-18 PARTIAL).
- **U22 (T02 handler-3 table extent)** — ROM inspection shows the bank-1 handler-3 table continues at `$8C3C-$8C8C` with 27 further 3-byte `[x_lo,x_hi,y]` records (params 12–38; 39 records total) before the handler-5 table at `$8C8D`; params 12–38 are used by 20 non-target rooms but not extracted. The old statement that params ≥ 12 read into the bank-0 `$8C3D` T13 jump table is a bank/address conflation and was corrected; `ACCEPTED_LIMITATION` retained (modelled rooms use params ≤ 11 only).
- **U38 (T02 handler coverage)** — corrected: T02 handlers 0, 2, 3, 5, 6, 8, 9, 10 and 12 are represented/reconstructed in the modelled rooms; only handlers 1, 4, 7, 11 and 13 remain out of scope. Runtime exercise: h0/h2/h3/h5/h6/h8/h9/h10 processed in visited D1-D3 rooms with mapped state or trigger effects matching capture; h12 evaluated in rooms 0x2D/0x2E during D3 with no pickup overlap triggered; h1/h4/h7/h11/h13 unmodelled. The Phase 14.1 audit report contains the exact handler coverage matrix.
- **U41 (OAM cursor residuals)** — corrected to include all three classified sources (blocking-load/exit-resume frames, `$0590` cooldown-window frames, D1/D3 frame 3775), not only blocking-load frames; fixed "QM-14" typo to QG-14.
- **U03** — corrected the Phase 10 misidentification of `$03C9`: Phase 12 mapped `$03C9` to `script.lift.overlap` (lift state machine incl. auto-move modes $02/$FE and the `$874F` gate are modelled); the remaining unmodelled auto-movement branch is `$AE==2` (U02).
- **U05/U18, U14, U29, U34, U43/U53, U44** — updated outdated Phase 11/12 wording, exact D1/D3 residual counts, active-but-unobserved wording, `$910E` not-implemented clarity, duplicate cymbals conflict reconciled to `UNRESOLVED` (U43 and U53), and removed the non-existent `PHASE13_OPEN_QUESTIONS.md` reference (replaced with `world/exits.json` and phase-12 `world_graph.json`).
- **U45–U62** — ambiguous bare `Uxx` impact references (which collided with unrelated registry IDs) were qualified as `design §16 Ux`; unsupported "synthetic tests" claims in U47/U51 and the wrong handler count in U51 ("27 decoded" → 28 decoded + handler 0 stub, excluding 1/4/31) were corrected.
- **Quality gates** — QG-16 wording now scopes room 0x2F lift as statically modelled only (no 0x2F capture, U44); QG-17 "8 unused" → "8 out-of-table indices 32–39 unused"; QG-18 notes static-only death/game-over implementation and U31/U42/U48; QG-22 evidence corrected from stale design-U IDs to registry IDs U45/U46/U47/U49/U62. Statuses are unchanged (QG-14, QG-18, QG-22 are the only PARTIAL gates).
- **Corrected classification tally** (package registry): ACCEPTED_LIMITATION 9, HYPOTHESIS 1, INFERENCE 1, NOT_IMPLEMENTED 1, NOT_REACHED 1, OUT_OF_SCOPE 10, PRESENTATION_DIFFERENCE 11, STATIC_ONLY 15, UNKNOWN 3, UNRESOLVED 4 (56 total).

### 14.3 Findings intentionally left unresolved (immutable artifacts not modified)

- The Game IR v0.13.0 embedded `unresolved` array and per-scene `out_of_scope` prose retain the as-built Phase 14 wording (e.g., U21/U32 stale "unmodelled" claims; U33 "target Room 0x11 not reconstructed"; U42 UNKNOWN; U31 NOT_IMPLEMENTED; U01/U21 OUT_OF_SCOPE; room_0E "T13 item-use jump table ... not modeled" and "T02 handler 1,4,5,7-12 ... out of scope"; room_11/2D/2E/2F stale OAM-cursor/bonus-group prose). The corrected package registry and this report supersede them; a future IR rebuild should synchronize them.
- `assets/tables/t02_handler3_toggle.json` (IR and package) still states the table ends at `$8C3C` and params ≥ 12 read into the `$8C3D` jump table (see U22 correction).
- IR scene `room_15` exit record `$C76F` (target room 17) and package `world/exits.json` still carry `modeled:false`/`target_scene:null` with "target Room 0x11 not reconstructed"; the runtime resolves target rooms by `room_id` and D1 exercised 0x0F→0x11 (frame 4126) with zero mandatory mismatches.
- `game_package/docs/COMPLETENESS.md` and `PROVENANCE.md` are unchanged and still describe `metadata/unresolved_registry.json` as reproducing the registry "as present in the final IR"; the corrected package registry is now the Phase 14.1 reconciled copy.
- `vertical_slice/game_ir.json` `provenance.reconstruction_method` (copied into package `provenance.json`) narrates Phases 9–12 only; Phase 13/14 evidence is carried separately in `phase14_evidence_index` and `phase13_static_evidence`.
- Runtime/implementation limitations preserved from Phase 14: full death animation progression and `$8162` respawn are static-only (no death capture); game-over title/menu/new-game reset is not wired; room 0x2F lift is static-only; no D4 capture (B43F active branches, B129 active path, on-screen D63F, B9FA active path STATIC_ONLY); APU waveform synthesis not implemented; `$CFC6` cooldown write disabled (`enable_cooldown_write=false`); 29 item-use handler descriptors static-only; T02 handlers 1/4/7/11/13 out of scope; T02 handler-3 params 12–38 not extracted.

### 14.4 Preservation and verification results

- Phase 14.1 starting-state manifest: 9,010 files hashed (excluded caches, `.git` and the new `phase-14-1/` tree); final re-hash: 9 pre-existing files changed (the documentation/metadata/derived-manifest files listed in §14.1), 0 missing, all protected anchors unchanged, ROM/v0.12 IR/schema/loader/runtime/resources.py byte-identical to the starting state, no Git operation performed. Exact hashes: `phase-14-1/evidence/phase14_1_starting_state.sha256.json` and `phase14_1_final_state.sha256.json`.
- Full pytest at Phase 14.1: **468 passed, 7 failed** (baseline Phase 14: 469 passed, 6 failed). The 6 known historical failures are unchanged; the single new failure is `tests/game_ir/test_phase14_preservation.py::test_no_new_files_outside_phase14_tools_tests`, which fails solely because the mandated `output/semantic-model-v2/phase-14-1/` deliverables are outside the hard-coded Phase 14 additive prefixes. No historical test was edited. The Phase 13A deterministic rebuild test rewrote its accepted evidence in place byte-identically (SHA-256 unchanged vs the starting manifest).
- JSON syntax, registry IDs/classifications across the corrected package registry and this report, QG master/individual agreement, package manifest hashes and artifact manifest hashes were validated by the Phase 14.1 validation script; the Phase 14.1 QG register (QG14.1-01..15) is in `output/semantic-model-v2/phase-14-1/PHASE14_1_AUDIT_REPORT.md` and `evidence/phase14_1_quality_gates.json`.
- Game IR v0.13.0, schema, loader and runtime were not modified in Phase 14.1 (hashes unchanged from the starting manifest).
