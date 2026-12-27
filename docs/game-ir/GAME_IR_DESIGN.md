# Game Intermediate Representation (Game IR) — Design

**Format version:** `0.12.0` (runtime accepts `0.8.x`, `0.9.x`, `0.10.x`, `0.11.x` and `0.12.x`; 0.11.x requires `extensions.phase11` + `audio.driver`; 0.12.x additionally requires `extensions.phase12` + `extensions.phase11` + `audio.driver`)
**Normative schema:** `docs/game-ir/game-ir.schema.json` (identical copy at `src/game_ir/schema/game-ir.schema.json`)
**Canonical encoding:** JSON (UTF-8). YAML may be used for authoring, but only JSON is normative.
**Phase 9 extension:** v0.9.0 is additive over v0.8.0. The original Phase 8 Room-0 vertical slice remains valid and executable unchanged.
**Phase 10 extension:** v0.10.0 is additive over v0.9.0. The Phase 9 Room 0 key/door/Room 0x0E document and the Phase 8 Room 0 slice remain valid and executable unchanged.
**Phase 11 extension:** v0.11.0 is additive over v0.10.0 (world graph/exit lists, generic room-script stream, T02 handler-6 moving meter platform, hidden-secret overlap, declarative bank-8 APU driver model). v0.8.0/v0.9.0/v0.10.0 documents validate and execute unchanged.

**Relationship to the Semantic Model:** The Semantic Model (`semantic_model.v2.*.json`) records *knowledge and evidence about the ROM*. Game IR records *the reconstructed game itself* in an executable, language-independent form.

## 1. Goals and non-goals

Game IR is designed to be:

1. **Data-oriented and language-independent.** No Python, JavaScript, C#, Lua or other host-language expressions/functions appear in IR documents. Behavior is expressed with a small typed instruction set and explicit semantic operations.
2. **Versioned and strict.** `ir_version` is mandatory, and the JSON Schema rejects malformed documents (`additionalProperties: false` at every structural level). Unknown future features are expected to arrive through versioned schema changes and explicit `extensions` objects, never through silently ignored fields.
3. **Deterministic.** Every operation has fixed-width integer semantics, an explicit evaluation order, and no floating-point or host-clock dependence. One tick equals one 60 Hz gameplay frame.
4. **Evidence-linked.** Resource entries, state variables, scene scripts, behaviors, rendering rules, and unresolved items carry provenance/evidence references.
5. **Minimal for the first slice, extensible for later slices.** The schema covers only concepts needed for Room 0 (scene, tilemap, collision, entity state, input, animation, scripted objects, HUD, sound events) but each concept is general.

Non-goals: it is not a general-purpose game engine format, not a replacement for the Semantic Model, and not a container for original 6502 machine code. The IR expresses semantic operations (acceleration, camera follow, overlap test, score add, sound request), not 6502 opcodes.

## 2. Top-level document

```json
{
  "ir_version": "0.8.0",
  "kind": "game-ir",
  "project": { ... },
  "input": { ... },
  "state": { "variables": [ ... ] },
  "resources": { ... },
  "scenes": [ ... ],
  "behaviors": { "tick": [ ... ], "procedures": { ... } },
  "audio": { ... },
  "rendering": { ... },
  "provenance": { ... },
  "unresolved": [ ... ],
  "extensions": { ... }            // optional
}
```

### 2.1 `project`

- `source_rom`: file name, SHA-256, mapper, PRG size, CHR-RAM size.
- `reconstruction`: phase, slice id/name, generator tool, status (`vertical_slice_verified`).
- `coordinate_system`: pixel units, origin top-left, X right, Y down, playfield size, HUD height, display size, room size in pixels.
- `timing`: 60 fps, `fixed_step_one_frame_per_tick`, tick-order note.
- `display`: width/height, playfield height, HUD top, tile size.
- `asset_base_dir`: base directory for resolving resource paths (relative to the Game IR document).

### 2.2 `input`

Logical actions (`left`, `right`, `a`, `start`), their NES button names, semantics (`held` or `edge_press`), the controller bit positions, sampling rule (`level_held_before_tick`), and tick ordering. Input is sampled once per tick by the `sample_input` instruction into `input_raw`; gameplay logic decodes bits from that variable. No hidden input state exists outside the declared variables.

### 2.3 `state`

A flat list of typed variables. Supported scalar types are `u8` and `u16`; signed interpretation is requested explicitly by signed comparisons and `asr`. Each variable has:

- unique `id` (e.g. `player.world_x`),
- `type` and `init`,
- human description,
- optional original-ROM RAM mapping (`ram_address`, `ram_address_high`, `ram_mapping`),
- optional `ephemeral` flag for scratch variables not part of persistent game state,
- `evidence` references.

Variables that map to two original bytes (`player.world_x`, `player.world_x_prev`) use `ram_address`/`ram_address_high` (little-endian). Some semantic variables intentionally have no one-to-one RAM byte: `score` (semantic decimal score derived from the original 4-digit tile-byte buffer `$03E2-$03E5`), `player.anim_flip` (original `$BA` is renderer scratch cleared by the sprite builder), and scratch variables.

All non-ephemeral variables start at `init` and are serialized deterministically. The runtime masks every write to the variable's declared width (`0xFF`/`0xFFFF`).

### 2.4 `resources`

Typed resource references:

| Array | Purpose |
|---|---|
| `files` | Binary file resources with path, format, SHA-256 and byte length (`chr.room0`). |
| `palettes` | JSON palette files (NES colour indices for background/sprites; separate presentation RGB palette). |
| `tilemaps` | Background/HUD tilemaps with tile/attribute/collision file paths, dimensions, tileset, pattern table and palette refs. |
| `sprite_tables` | Expanded metasprite frame tables. |
| `animations` | Animation-state script tables (script bytes including terminator). |
| `tables` | Small lookup tables (e.g. acceleration speed table). |
| `decor` | Static decorative world sprites. |
| `audio` | SFX/music request descriptors (waveform reproduction status explicit). |

Every resource reference used by scenes, behaviors, rendering or audio must resolve to an entry in the document; this is checked by the semantic reference validator and the resource manager.

### 2.5 `scenes`

A scene declares world tile dimensions, background tilemap and collision map references, a horizontal-follow camera (`viewport_width`, `follow_center_x`, initial/max left edge), room scripts, and an explicit `out_of_scope` list. Room scripts are data records (handler id, table entry, world X/Y, overlap box parameters, flag word/bit, tile base, draw offset, pending-state variable, evidence). For this slice, room 0's two T02 entries are represented.

### 2.6 `behaviors`

- `tick`: an ordered instruction list executed once per frame.
- `procedures`: named routines called with `call`; procedures communicate through state variables (argument convention documented per procedure, e.g. `tmp.arg_state`). `return` exits the current procedure call; top-level `return` ends the tick.

Structured control flow (`if`/`else`, `while`, `break`) is used instead of labels/gotos to keep the IR readable and language-neutral. A runtime iteration guard (10,000 iterations) and call-depth guard (64) prevent malformed IR from hanging; valid IR stays far below these limits.

### 2.7 `audio`

The initial music event (`music.start` with song id and resource), the set of SFX descriptors used, and an explicit `waveform_status` string. Waveform synthesis is intentionally not embedded in IR; IR captures exact sound events (id, tick, resource).

### 2.8 `rendering`

Declarative presentation description:

- `layers`: background/HUD tilemaps, tileset and pattern-table selection, palette reference, camera-follow flag, HUD Y offset, attribute file.
- `hud_overlays`: dynamic tile overlays driven by state variables (score digits, repeated life icons).
- `sprite_sources`:
  - `metasprite`: frame selector variable, flip variable, X/Y variables, table reference, pattern table, palette; optional `idle_composite` rule describing a two-metasprite composition selected by frame counter bits when the frame selector is below a threshold (the original idle player draw path).
  - `scripted_object_quad`: 2×2 tile sprite tied to a room-script entry, visible only while the flag bit is set (or on the trigger tick when the original draw-before-overlap rule applies).
  - `static_quad`: world-positioned 2×2 static decoration scrolled with the camera (the Room 0 key).
- `oam_comparison_note`: explains what OAM sources are semantically compared and what is omitted.

The renderer does not contain game logic. It derives observable sprite records and pixels entirely from state variables and resources.

### 2.9 `provenance` and `unresolved`

`provenance` identifies the source ROM SHA-256, evidence index, reconstruction method, and the capture policy (`runtime_capture_bytes_not_used_as_reconstruction_input`). `unresolved` is a required list of explicit unknowns/limitations, each classified `UNKNOWN`, `HYPOTHESIS`, `ACCEPTED_LIMITATION`, `OUT_OF_SCOPE`, or `PRESENTATION_DIFFERENCE`, with impact.

## 3. Behavior instruction set

All instructions are JSON objects with an `op` field. Operand values are either `{"lit": <integer>}` or `{"var": "<variable id>"}`. Conditions are explicit objects (`compare`, `all`, `any`, `not`, `truthy`) with explicit width and signedness for comparisons.

### 3.1 Generic instructions

| Op | Fields | Meaning |
|---|---|---|
| `set` | `target`, `value` | `target = value` truncated to target type width. |
| `add` / `sub` | `target`, `value`, `width` | Modular addition/subtraction over `width` bits. |
| `and` / `or` / `xor` | `target`, `value`, `width` | Bitwise operations. |
| `shl` / `shr` | `target`, `value`, `width` | Logical shift left/right; result masked to width. |
| `asr` | `target`, `value`, `width` | Arithmetic shift right on two's-complement value of width, result masked. |
| `neg` | `target`, `width` | Two's-complement negation. |
| `if` | `cond`, `then`, optional `else` | Structured branch. |
| `while` | `cond`, `body` | Structured loop; `break` leaves nearest loop. |
| `call` | `process` | Calls a procedure in `behaviors.procedures`. |
| `return` | — | Returns from current procedure call. |
| `emit` | `event`, optional `values` | Appends a semantic trace event with evaluated values. |
| `sample_input` | `target` | Samples current tick's held actions into a raw controller byte according to `input.action_bit_positions`. |

### 3.2 Semantic / domain instructions

| Op | Purpose |
|---|---|
| `scroll_stream` | Advances the horizontal ring/map/fine scroll state by signed pending delta with left/right clamp and boundary status. Parameters name every state variable and limit constant. |
| `collision_pixel` | Queries a tilemap collision layer at a screen pixel `(x,y)` offset by the 16-bit left camera edge; returns 0/1. Equivalent to the original `$DF48` tile solidity. |
| `anim_script_byte` | Reads the animation script byte for a state and index from the animation resource. |
| `table_lookup` | Looks up an integer in a declared table resource with bounds checking. |
| `score_add` | Adds an amount to the decimal score variable modulo `10^digits` and emits a `score` event. |
| `meter_add` | Applies the original signed meter update semantics (clamp, mode threshold, timer refresh, tick) with explicit variable names. |
| `meter_tick` | Decrements the meter hold timer, steps display toward target, emits optional HUD-refresh / sound events. |
| `play_sfx` | Records the SFX id into the target variable, validates the audio resource, and emits a `sound` event. |

Why domain instructions are allowed: they represent compact semantic mechanisms whose internal ordering is hardware/game-specific (e.g. ring-buffer scroll clamping, tile collision addressing, decimal score carry). Their parameters, limits and variable bindings live in the IR; they are documented in `SEMANTICS.md` and implemented generically by the runtime. They are not 6502 opcodes and do not reference ROM addresses at runtime.

## 4. Versioning and validation

- `ir_version` follows `MAJOR.MINOR.PATCH`; this runtime accepts `0.8.x` only and rejects unsupported versions at load.
- JSON Schema Draft 2020-12 performs structural validation. The loader additionally runs `validate_semantic_references`, which checks variable/procedure/resource cross references.
- The resource manager verifies file existence, file SHA-256 values and declared byte lengths before execution.
- Deterministic serialization: the builder writes stable JSON (`indent=2`, fixed key order/`sort_keys` for manifests) and the runtime exposes a stable SHA-256 over non-ephemeral state variables.

## 5. Extending Game IR

Future slices can add scenes, rooms, variables, tilemaps, animations, audio descriptors and behavior procedures without changing existing fields. New instruction kinds require a schema version increment. Unknown concepts must be listed in `unresolved` until a schema extension exists; the runtime never silently ignores unknown ops or resource types.


---

## 6. Phase 9 extension — Game IR v0.9.0

Phase 9 generalizes the IR from a single reconstructed room to a multi-scene gameplay path with evidence-backed constructs required by the natural Room 0 key/door/Room 0x0E scenario. All additions are optional in the schema; v0.8.0 documents validate and execute unchanged.

### 6.1 Multi-scene documents

- `scenes` may contain multiple scenes. Each scene may declare `room_id` (the `$93` room identifier), `sprite_palette_ref`, `world_objects`, `scene_transitions`, `item_use_rules`, `load` and `unmodeled_room_scripts`.
- `state.variables` may include `scene.room_id`, `scene.loading`, `scene.load_ticks_left` and `scene.room_ready`. Runtime scene lookup uses `scene.room_id`; v0.8 documents without it use their sole scene.
- `collision_pixel` accepts the sentinel `"$scene.collision"` in `collision_map`, resolved from the active scene's `collision_map_ref`. This lets one generic `player_update` procedure operate in every scene.
- `rendering.layers` and `sprite_sources` accept optional `scene_ref`; a scene selects its background/HUD layer and scene-specific sprite sources. A scene without `sprite_palette_ref` or a source with `palette_ref: "$scene.sprites"` uses the active scene's sprite palette.

### 6.2 World objects (`world_objects`)

A `t13_object` record describes a room object: `record_index`, `object_index`, world X/screen Y, optional tile source provenance, 2x2 `rendering` tiles/attr/pattern table/palette, and an optional `interaction`:

- `kind: "collectible"` names an `active_var` state variable and pickup SFX id/resource. `world_objects_tick` checks active state, animation/action gate, timer gate and the original `$F81A`/object overlap rules; on pickup it clears `active_var`, loads inventory slot 0 (`object_index`, `record_index`), starts timer 0 and emits `object.picked_up` + sound.
- The Room-0 key (T13 record 9, object index 4, world X 100, screen Y 40) is represented this way. Rendering uses `world_object_quad`, visible while `active_var` is nonzero or on the pickup tick (draw-before-overlap rule).

### 6.3 Scripted scene transitions (`scene_transitions`)

A transition record carries the original `$A5E1` fields: transition index, source room, trigger X/Y, F81A half-extent/extent, visited-flag index/variable, target scene/room, spawn world X/screen Y, first-visit reward/flag, transition SFX id/resource and evidence.

`scene_transition_check` evaluates the records for the active scene and writes a result flag plus target room/spawn outputs. The IR procedure `start_scene_transition` commits the change explicitly: room/spawn variables, `set_animation_state(0)`, fine-scroll clear, spawn-adjust flag, SFX 15, first-visit score, `scene.transition` event, and `scene_load_begin`.

### 6.4 Item use (`item_use_rules`)

An item-use rule binds a T13 record in an inventory slot variable to a transition trigger geometry. When the scene transition check fails, `item_use_attempt` tests the rule and on success emits sound, sets the visited flag, restarts queue timers, clears slot-0 queue entries, emits `item.used` and adds the rule's score via the same decimal score semantics (`$D3F4`). Room 0's rule is key record 9 at the door: SFX 12, flag 0, score +2.

### 6.5 Ordinary room-change load (`load` + `scene_load_*`)

A scene `load` record describes the blocking ordinary room-change loader (`$C500`/`$8444` path) declaratively: tick count, header width/start coord, T02 dispatch start/end indices, column-stream count, scroll-centering iteration count, ring/scroll masks/limits and initial queue values. Runtime primitives:

- `scene_load_begin` — enter loading state and set remaining ticks;
- `scene_load_tick` — return 1-based milestone step and decrement;
- `scene_load_apply_header` — apply width/start-coord/dispatch indices, clear spawn-adjust, initialize ring/fine;
- `scene_load_finalize_scroll` — compute C500 initial map column, 32-column stream delta and 32-iteration `$8624`/`$8726`/`$C9C4` centering loop (pure semantic op; produces map_col/ring/fine/left edge/screen X);
- `scene_load_save_reset` — save player position and reset inventory queue;
- `scene_load_ready` — clear loading and set room-ready flag.

While `scene.loading != 0`, the top-level tick executes only `scene_load_step`; input sampling, frame counter increment and normal gameplay are suspended, matching the original blocking load (the frame counter remains frozen for 14 ticks).

### 6.6 Inventory queue and action logic

- `inventory_queue_tick` implements the `$8AA4` four-slot timer/shift machine, including the `$059A` guard byte and `$F2` aggregate.
- `world_objects_tick` implements T13 collectible interaction/pickup (`$89CC/$8A5A/$8B22/$F2B0`).
- `inventory_and_use` implements B action-state request (`$10`), transition attempt in state `$11` index 0, and item use fallback.
- The Phase 9 scan also corrected a Phase 8 simplification: `$8292` compares only the low byte of `world_x_prev` and `world_x`, which changes collision-probe side when crossing 255→257. The v0.9 `player_update` reproduces the original 8-bit comparison and the 16-bit `sync_screen` left-edge formula (needed for Room 0x0E left edge 592).

### 6.7 Rendering additions

- `world_object_quad` sprite source references a scene object id and uses its rendering tiles/attr/palette; it is visible on the pickup tick via `object.picked_up` and thereafter only while `active_var` is nonzero.
- HUD life icons are now a constant semantic overlay variable `hud.life_icons` (2 in verified rooms), correcting the Phase 8 assumption that `$0582` was the live life counter (see SEMANTICS §9).

### 6.8 Versioning and compatibility

`ir_version` is `0.9.0`. The loader accepts both `0.8.x` and `0.9.x`; the single schema accepts both shapes and preserves all v0.8 required fields. Unknown versions and unknown ops are rejected. v0.8.0 artifacts are never rewritten.


---

## 7. Phase 10 extension — Game IR v0.10.0

Phase 10 replaces the hand-expanded per-room Room 0 script procedure with declarative T02 room-script handler records that both Room 0 and Room 0x0E use, adds the Room 0x0E T13 world objects, models the deterministic RNG and decorative/ambient state machine required to synchronise the oscillating T02 handler, moves the NMI clocks into every tick, and adds the natural return transition from Room 0x0E to Room 0. All additions are optional in the schema; v0.8.0 and v0.9.0 documents validate and execute unchanged.

### 7.1 Declarative T02 script handlers (`scene.script_handlers`)

A scene may declare an ordered list of `t02_handler` records in T02 table order. Each record carries its original identity (`entry_index`, `handler_index`, `handler_cpu`, `parameter`, `table_cpu`, `table_entry_index`, `table_resource`, `table_stride`) and one of two evidence-backed kinds:

- `overlap_toggle_object` (handlers 2/3, `$9365`/`$93CA`): the world X/screen Y come from the 3-byte handler table resource entry addressed by `table_entry_index`. `tile_base`, `sprite_attr`, `pattern_table`, `draw_y_offset`, overlap box parameters (`overlap_y_offset`=16, `overlap_y_extent`=10, `overlap_x_offset`=8, `overlap_x_extent`=12), `flag_word_var`, `flag_bit`, `flag_mask` and `trigger_pending_var` describe the behaviour. When the flag bit is set, the object is on screen (`hi==0` or `hi==$FF && lo>=$F8`) and the `$F84C` box overlaps the player, the bit is toggled, `trigger_pending_var` is set to 1 and a `t02.object_triggered` emit event is recorded.
- `oscillating_meter_object` (handler 0, `$919E`): the world X and min/max Y come from the 4-byte handler table resource entry. `state_y_var`/`state_dir_var` are the original 2-byte RAM state record (`$04E5+2k`), `tile_base_low`/`tile_base_high` select the animated head tiles by `(y & tile_base_switch_mask)`, `chain_tile` draws the vertical chain down to `min_y`, `sprite_attr`/`pattern_table` describe rendering, overlap parameters (`overlap_y_offset`=20, `overlap_y_half_height`=12, `overlap_x_offset`=8, `overlap_x_half_width`=16) and `meter_add` (20) define the interaction, `meter_value_var`/`meter_display_var` gate it (`value == display`), `rng_trigger_max` (5) gates the `$FC9E` random direction trigger and `visibility_margin` (8) is the `$FF`-page visibility margin. While visible the state clamps to `[min_y, max_y]`, moves 1 px/frame when the direction is ±1, and calls `rng_step` while idle; when idle & visible & `RNG < rng_trigger_max` it starts moving toward the opposite extreme (+1 at min, -1 otherwise).

Both kinds are executed by the `t02_handlers_tick` instruction in declaration order.

### 7.2 Deterministic RNG (`rng_step`) and NMI clocks (`nmi_tick`)

- `rng.vars` (`rng.a`/`rng.b`/`rng.c`, RAM `$0A-$0C`) hold the original 3-byte `$FC9E` LFSR state. `rng_step` performs the exact 8-bit shift/xor sequence and returns the A register result; the same primitive is used by `t02_handlers_tick`, `ambient_decor_tick` and `b8c5_ambient_tick`.
- `nmi_tick` is called at the start of **every** tick (including the 14 loading ticks of a blocking room change, mirroring the NMI that keeps running while the main loop is blocked): it runs `meter_tick` (`$F374`) and `audio_deferred_song_tick` (`$03D0` countdown; on zero, if `desired != current` emits `{"type":"music","event":"music.request","music_id":id,"resource":res|null}` and updates the current song). The meter tick now also writes `player.b5 = 8` on every display increment (`$F3A0`) and updates `last_sfx_id` on the SFX 19 sound request.
- `audio.desired_song` (`$03CF`), `audio.current_song` (`$03CE`) and `audio.song_countdown` (`$03D0`) are mapped state. `start_scene_transition` looks up `table.song_request_by_room[room_id]` and sets `desired` and `countdown=120` when it differs (the original deferred song request; this is the source of the song-8 request that Phase 9 attributed to an unmodeled T02 handler).

### 7.3 Ambient state (`ambient_*`) — `$874F` and `$B88B-$BA4B`

- `ambient_decor_tick` (`$874F`): every 64 frames (`frame & $3F == 0`) when `player.b5 == 8` it resets `player.b5` to 0 if `meter.timer != 0`; otherwise when `player.b5 < 6` and `loader.column_block == 0` it calls `rng_step` and sets `player.b5` to 2 (`<3`), 1 (`<6`) or 0.
- `b8c5_ambient_tick` (`$B88B-$BA4B`): complete state machine over `ambient.lock` (`$0585`), `ambient.star_timer` (`$0589`), `ambient.seq` (`$0586`), `ambient.effect` (`$0587`), `ambient.timer` (`$0588`), position `ambient.x_lo/x_hi/y` (`$0581-$0583`), `ambient.room` (`$0584`) and `ambient.cooldown` (`$058A`). It performs the `$B898` RNG call gate (`frame & $0F == 0` and `$0589 == 0`; RNG result `>= $FA` with effect `< 8` sets `$0589 = (rng.a & $3F) + $32`), the effect sequence advance from `table.b8c5_effects` (51 two-byte `[effect_id, duration]` records terminated by `$FF`, which resets the position to `$02F4/$47`), the per-effect movement rules for ids 1,2,3,5,6,7,9,10,11,12 driven by `table.b8c5_moves`, and the `$058A` decrement. Drawing of ambient sprites at `$BA4B` is presentation-only and not part of the IR.

### 7.4 T13 world objects and Room 0 re-entry

- `world_objects` is used for the Room 0 key (record 9, slot 4) and the five Room 0x0E T13 objects (records 7/11/26/52/60, slots 4..8), with persistent semantic `active_var`s `t13.record_XX_active` (initial 1; cleared on pickup; never reset by a room load, matching the original compact `$05CD+5*record+3` Y byte that `$888D` does not restore).
- Room 0x0E declares a `load` configuration and the return transition record 8 in its `scene_transitions` (`visited_flag_index: 255`, `visited_flag_var: null`, target Room 0, spawn 430/176). Room 0 also declares a `load` configuration (width 15, T02 indices 0/2) so the return path's 14-tick blocking load is executable. `scene_load_save_reset` gains `reset_queue_b` (default true for v0.9 compatibility); v0.10 sets it false because `$888D` resets only queue A slots to `[0,1,2,3]` while queue B persists across rooms.
- `room_visit_reward` (`$F8E6`) uses `table.room_visit_group` (`$C200`) and `table.room_visit_bit_masks` (`$F918`) over the eight mapped `progress.visit_byteN` (`$0712-$0719`) variables and adds the reward score the first time a room is visited. This replaces the Phase 9 one-off `progress.room0e_visit_bonus_paid` flag and is called from `start_scene_transition` after SFX 15.
- `start_scene_transition` no longer clears `scene.room_ready` (the original `$074B` is only set to 1 at the end of the first transition and is never cleared by later transitions; this is required for the return load's mapped state).

### 7.5 Rendering additions

- `metasprite` sources accept `variant_rule` (`var`, `min`, `add`, `tile_range`): when `tile_range[0] <= frame <= tile_range[1]` and the variable `>= min`, the metasprite frame index is increased by `add` (original `$D07D-$D088`: `anim_tile` in `$13-$17` with `$B5 >= 4` draws frame `anim_tile + 5`). The shipped v0.10 `sprite.player` reads draw-time variables `player.draw_anim_tile`, `player.draw_anim_flip`, `player.draw_b5` that `player_update` captures at the original `$D02C` call site (inside `$8130`, before `$8650 T02`, `$874F` and the end-of-tick B action can change animation state or `$B5`).
- `t02_object_quad` renders a declarative `overlap_toggle_object` handler using the original `$D7DD` 2x2 draw with 8-bit wrap handling; it is visible while the flag bit is set or on a tick that emitted `t02.object_triggered` for the handler's `entry_index` (draw-before-overlap).
- `t02_oscillating_group` renders every `oscillating_meter_object` handler of the scene: the `$D7DD` head (tiles `tile_base_low/high`) and the `$D7BF` chain of `chain_tile` sprites from `cur-8` down to `min_y` (plus the terminal `min_y` sprite), with the exact `$FF`-page visibility margin and tail carry rules.
- `world_object_quad` uses the exact `$89CC` visibility rule (`hi == 0` or `hi == $FF`) and the same `$D7DD` draw/wrap handling.

### 7.6 Versioning and compatibility

- `ir_version` is `0.10.0`; the loader accepts `0.8.x`, `0.9.x` and `0.10.x`; unsupported versions and unknown ops are rejected. The single schema accepts all three shapes, all v0.8/v0.9 required fields are preserved, and the Phase 8/9 artifacts are never rewritten. New instruction ops: `rng_step`, `t02_handlers_tick`, `room_visit_reward`, `audio_deferred_song_tick`, `b8c5_ambient_tick`. Extended existing ops (optional fields): `meter_tick` (`decor_state_var`, `decor_state_on_increment`, `sound_target_var`), `meter_add` (`hud_refresh_event`), `scene_load_save_reset` (`reset_queue_b`). Extended records: `scene_transition` (`visited_flag_var`/`first_visit_*` now optional/nullable), `sprite_source` (two new kinds + `variant_rule`).


---

## 8. Phase 11 extension — Game IR v0.11.0

Phase 11 adds four declarative structures while keeping every prior version valid: exit-list room transitions and the generic auxiliary room-script stream, T02 handler-6 moving meter platforms plus hidden-secret overlap, and a deterministic APU driver/register model. New instruction ops: `audio_driver_tick`, `room_scripts_tick`, `exit_transition_check`, `hidden_secrets_tick`, `t02_init_handlers`. New state/extension records are optional in the schema; the v0.11 feature gate requires `extensions.phase11` and `audio.driver` only for documents labelled `0.11.x`.

### 8.1 Exit lists and exit-list room transitions (`scene.exit_lists`, `exit_transition_check`)

Each scene may declare `exit_lists` with `top` and `bottom` lists: `list_pointer_cpu`, ordered `records` (`threshold`, `target_room`, `record_cpu`, `target_scene`, `modeled`, optional `load_ticks`, optional `resume_nmi_skip_world_x_lt`) and evidence. `exit_transition_check` implements `$8385-$83F0`: `screen_y >= 0xBE` selects bottom; `screen_y < 0x1C` selects top except jump animation states 3-5 when `screen_y >= 0x14`; a selected record with `threshold >= player.world_x` commits target room, adjusts `screen_y` by ±`$A0`, clears scroll fine, runs the generic `$F8E6` room-visit reward, requests the target room's song with countdown 120 (`$84D7-$84E6`), sets `scene.loading` and begins the target load. Exit-list loads complete in 13 ticks (`loader.short_load`, `short_load_var`) versus 14 for scripted transitions; the first post-load resume tick clears `loader.exit_resume` without sampling input, incrementing frame, scrolling or running player_update, then runs hidden secrets/T02/scripts. `scene_load_step` step 1 also executes `t02_init_handlers` (`$868F`/`$9FA9`), including handler-6 init `$969A` writing its max-x/dir bytes at the shared `$D5` state pointer. `scene_load_apply_header` optionally adjusts `world_x` by the old/new start-coordinate delta (`$C500`). `resume_nmi_skip_world_x_lt` is an evidence-documented timing rule on an exit record: when the commit `world_x` is below the threshold, `exit_transition_check` sets `nmi_skip_var` so the next resume tick suppresses `nmi_tick` (observed frame 2108 missed vblank NMI).

### 8.2 Generic auxiliary room-script stream (`scene.room_script_stream`, `room_scripts_tick`)

Rooms 0, 0x0E and 0x0D declare an ordered `room_script_stream` decoded from the room descriptor stream (`$9FDC`, `$A790`, `$A75B`) and dispatched by `$F482-$F4AF`: two-byte handler pointers in bank 1 selected through fixed shims, handler-owned parameter bytes, `00 00` terminator. A stream entry carries `handler_cpu`, `kind`, `parameters`, and evidence. `room_scripts_tick` executes entries in order at the original stream position and distinguishes evidence-backed semantics: `meter_bonus_object` (`$F4E1` → bank1 `$87E4`), `ambient_b8c5` (`$B88B`), `ambient_overlap_cooldown` (`$9390`), `region_meter_effect` (`$AE0B`), `t13_slot_scan` (`$8966`), and presentation-only `oam_priority_pass` (`$F4B8` → bank8 `$B8A3`) and `room_ready_banner` (`$BDE3`). No host-language callbacks are stored; only parameterized handlers backed by static/dynamic evidence are represented.

### 8.3 T02 handler-6 (`moving_meter_platform`), hidden secrets, handler-0 entry 58

`moving_meter_platform` is a declarative `t02_handler` kind for handler 6 (`$9734`, init `$969A`) with 8-byte table entries (`table.t02_handler6_meters`, bank 1 `$8E94`, 16 records): shared-state X-16 `$04EF-$04F0`, direction `$04F1`, timer `$04F2`, visibility from player world-X high byte, move interval and clamping only when the timer reaches the interval, `$F81A` overlap, meter add +6 and SFX19. `hidden_secrets_tick` models bank13 `$B31F-$B3CC` (tables `$B3CC/$B49F/$B572/$B645` of 211 bytes, availability bytes `$074F-$0756`, overlap score +10 and SFX20). `audio_deferred_song_tick` accepts `song_request_var` so `$EFF0` writes `$4011=0/$4015=0x0F` and sets `$0300`; `meter_tick` emits SFX19 via `$F98D` in addition to its event.

### 8.4 Bank-8 APU driver model (`audio.driver`, `audio_driver_tick`)

`audio.driver` declares `model: "bank8_apu_driver_register_model"`, `entry_cpu: "$93A2"`, `state_base_cpu: "$0300"`, global variable bindings (`song_request`, `tempo_reload`, `tempo_counter`, `song_current`, `song_pending`, `song_countdown`, `last_sfx_id`), four channels with 39 named state fields each, resource table ids, and base CPU addresses for the pattern region (`$9CF8`), arpeggio sequences/pointers (`$9990`/`$997A`), music/SFX instrument tables (`$ADB1`/`$9C32`) and fixed SFX table (`$FF00`). `audio_driver_tick` runs the deterministic `ApuDriverCore` and emits `{"type":"apu","event":"apu.register_write","register":R,"value":V}` events for `$4000-$4015`. Driver state variables are mapped to `$0300-$03D5`; initial state at frame 899 is derived statically from ROM tables and the boot warmup schedule (no capture bytes). Waveform/audio-rate synthesis is explicitly NOT part of the IR or runtime in v0.11.0.


---

## 9. Phase 12 extension — Game IR v0.12.0

Phase 12 is an additive evolution over v0.11.0: the Phase 11 document is loaded and extended; historical Phase 8/9/10/11 documents validate and execute unchanged under the same 0.12.0 schema (feature gates select the version shape). New scene `room_15` (Room 0x0F, room_id 15, 340x24 tiles) is reconstructed from ROM-only resources. No host-language callbacks are introduced; every behaviour is declarative and executed by generic runtime instructions.

### 9.1 New state variables and corrections

- `oam.cursor` (`$0015`, init `$48`): OAM sprite cursor reset by `$DD49` in `nmi_tick`; advanced by player/T02/world/hidden-secret/room-script draw paths (4 bytes per sprite) and read by the bank-14 `$BEE1` ambient OAM fill loop.
- `player.sprite_count` (ephemeral): per-tick count of player metasprite sprites drawn by `$D5F3` (0 on the exit-resume tick when `player_update` is skipped).
- `secret.popup` (`$076F`), `secret.anim_tick` (`$0773`, init 13): hidden-secret popup frame counter (wraps at `$96`, reset on room change) and star tile animation tick (mod `$1C`, indexed `>>2` into `table.secret_tile_sequence`).
- `script.lift.pos_y/mode/overlap` (`$03C7/$03C8/$03C9`, init 0/128/0): bank-0 `$9DDC` vertical lift state, reset on every room change (`$84C2-$84CC`). `loader.column_block` from v0.10/v0.11 is removed: `$03C9` is the lift overlap byte read by `$874F` and `$82C1`, not a loader column flag.
- `script.special_flag_00..08` (`$0733-$073B`), `script.flag_word8` (`$077C`, init 255), `script.room15_secret_flag` (`$0724`), `script.ambient_b4` (`$00B4`), `loader.audio_pause_left` (exit-load audio/NMI pause marker), `tmp.lift_coupled` (ephemeral), `t02.room15.h8.p1.counter` (`$04F3`), and T13 persistent active vars for records 17/33/37/56/59.
- Corrections carried in the v0.12 document: `apply_vertical` long-fall counter semantics (`$8312-$8335`: `air_frames` saturates at 63 while `$03CC` increments and clamps at 70); `player_update` `$82C1-$82E4` lift coupling placed before `vel_y` increment/vertical step and suppressing vertical motion while coupled (`JMP $837F`); new `landing_stun_tick` procedure implementing fixed-bank `$D02C-$D0C8`; exit-load save-reset moved to the `$888D` final step for full 14-tick exit loads; optional `audio_pause_step` on exit records; `exit_transition_check` `audio_pause_var`, `scene_load_ready` `audio_pause_var`, and `nmi_tick` gating by `loader.audio_pause_left`.

### 9.2 Room 0x0F scene

- Load configuration (14 ticks, width blocks 85, start coord `$8000`, script table 63..71), T02 handlers: handler-0 oscillating meter objects params 30..34 (entries 63..67), handler-2/3 overlap toggles param 10 (entries 68/69), and new handler-8 `bouncing_meter_object` entry 70 param 1 (`$9991`, init `$9924`, table `$8D4B` 16x7, vectors `$9AB4` 24 bytes, state 5 bytes `$04EF-$04F3`, `$D8D8` 2-sprite draw, `$F84C` overlap +2 meter).
- Room-script stream at bank-1 `$A8A4` (9 entries): T13 scan `$8966`, OAM priority pass `$F4B8`, three meter-bonus objects `$F4E1`/`$87E4`, `vertical_lift_object` `$9DDC` (table `$9DA6` stride 6, 9 rooms; state machine, `$F81A` overlap, SFX 14/18, player/board coupling), `ambient_bank14_effect` `$F9DE`→bank14 `$BEE1` (gate `room==15 && world_x_hi<8`, `$B4`/`$B5` updates, RNG fill loop), `secret_trigger_99fd` `$99FD-$9A7A`, `region_damage_effect` `$B036-$B061` (`$F84C` centre 1440,192 half 127x8, meter +`$60`, anim 6).
- Item-use rule `room15.record59_lift_activate` with new generic `handler_kind: "room_table_item_handler"`: `$8BC0` dispatch (SFX 12, timers=1, F2=1), `$8C3D` jump-table selector record byte6=3 → `$9FF0` room-table handler (x=1044, trigger Y = `script.lift.pos_y`, half 9, extent 26; sets `script.special_flag_00=1`, score +10, `$8C30` queue tail clear).
- Exit lists: top `$C769` → room 14 (`room_0e`, `load_ticks: 14`, `audio_pause_step: 13`, `resume_nmi_skip_world_x_lt: 2048`); bottom `$C76C` threshold 500 → room 19 and `$C76F` → room 17 declared unmodeled (STATICALLY_DEFINED; natural probes captured in evidence).

### 9.3 Rendering sources and resources

- New generic sprite sources: `t02_moving_meter_platform_group` (handler 6, `$D931`/`$D8D8`), `t02_bouncing_group` (handler 8, `$D8D8`), `meter_bonus_group` (`$F4E1`/`$D7DD`), `ambient_b8c5_group` (`$D7DD`/`$D85A`, cooldown Y offsets), `hidden_secret_sprite` (star tile sequence, attr `$10`), `vertical_lift_group` (stream entry `render_config`: `$D7BF` tile chain C8..CE with last attr override). `metasprite.active_count_var` suppresses player sprites on resume ticks.
- Room 0x0D/0x0F backgrounds: `background.room13`, `hud.room13`, `background.room15`, `hud.room15`; `tilemap.room13.tileset_ref` = `chr.room13` (ROM-only temporal CHR timeline), room 15 uses `chr.room15`; palettes `palette.room15_bg`, `palette.room15_sprites` (fixed-bank sprite stream with `$BDD6` room block bytes 0..2 overriding palette RAM indices 29..31 = sprite palette positions 13..15).
- New optional `render_config` on room-script entries (lift tile/attr data), `provenance.phase12_evidence_index`, and extension metadata `extensions.phase12`.

### 9.4 Schema and compatibility

The single JSON Schema (Draft 2020-12, strict, `additionalProperties: false`) has `$id` `.../0.12.0/game-ir.schema.json` and accepts 0.8.x–0.12.x documents; the loader enforces version prefixes and a v0.12 feature gate (`extensions.phase12`, `extensions.phase11`, `audio.driver`). New definitions/optional fields: `instr_oam_player_sprites`, new `t02_handler` variable `bouncing_meter_object`, `t02_init_handler` `bouncing_meter_object_init` (table stride 7), optional `oam_cursor_var`/`frame_var`/`meter_value_var`/`meter_display_var` on `t02_handlers_tick`, optional cursor/popup/anim fields on `hidden_secrets_tick`, optional handler configs on `room_scripts_tick`, `audio_pause_var` on `exit_transition_check`/`scene_load_ready`, `audio_pause_step` on `exit_record`, optional `exit_load_var`/`room_change_reset` on `exit_transition_check`, `item_use_rule` `oneOf` (original scripted record variant + `room_table_item_handler`), six new sprite source kinds, `metasprite.active_count_var`. History: Phase 5–11 artifacts and reports are untouched; shared files changed for v0.12 are recorded with hashes in `output/semantic-model-v2/phase-12/verification/preservation_report.json`.
