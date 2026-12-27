# Game IR — Execution Semantics

This document is normative for runtime implementers. No behavior depends on host language defaults or wall-clock timing.

## 1. Ticks and ordering

- One tick corresponds to one NTSC NES gameplay frame (60 Hz fixed step). Rendering is not part of gameplay timing.
- At the start of tick `k` the runtime latches the set of held input actions for that tick. Tick numbering starts at 1; the initial state before any tick is tick 0.
- The `behaviors.tick` instruction list executes top to bottom exactly once per tick.
- In the Room 0 slice the tick order mirrors the original main loop:
  1. `sample_input` -> `input_raw`
  2. frame counter increment (NMI-equivalent) and procedural `meter_tick` (original `$F374`)
  3. `scroll_follow` (`$C9C4` state semantics)
  4. `player_update` (`$8130` normal-mode update)
  5. `room_scripts` (`$8650`/`$9365`/`$93CA` scripted-object handlers)
- Events emitted during tick `k` carry `"tick": k`. Events emitted at construction (initial music start) carry tick 0.

## 2. Integer representation

- Variables are `u8` (range `0..255`) or `u16` (`0..65535`). Every write is masked to the target variable width.
- `add`/`sub` are modulo `2^width` where `width` is the instruction's declared width (8 or 16). No overflow flags are implicit; programs that need carries compute them explicitly with comparisons/shifts.
- `shl`/`shr` mask to `width`; shifts by amounts >= width yield 0 for left/logical-right; `asr` interprets the `width`-bit value as two's complement and performs floor-preserving arithmetic right shift (e.g. `0xF1 >> 2 == 0xFC`).
- `lit` values in values are read as integers and masked by the consuming operation's width. `{"var": id}` reads the variable's stored unsigned bits.
- Comparisons `compare` take `width` and `signed` explicitly. Unsigned comparisons compare masked values; signed comparisons interpret `<width>`-bit two's complement. `signed` never changes stored bits.

## 3. Control flow and calls

- `if` evaluates `cond`; only the selected branch executes.
- `while` evaluates `cond` before every iteration; iteration limit is 10,000 per loop invocation (exceeding raises `GameIrRuntimeError`).
- `break` raises to the nearest enclosing `while`.
- `call process` pushes a call frame (max depth 64) and executes the procedure's `steps`. `return` unwinds to the matching `call`. Procedures communicate only through declared state variables; the argument/return variable is documented per procedure.
- `emit` appends `{"type":"emit","event":<name>,"values":{...},"tick":k}`. Values are evaluated as integers.

## 4. Conditions

- `compare`: `left op right` with `op` in `eq, ne, lt, le, gt, ge`.
- `all` / `any`: logical conjunction/disjunction of child conditions (short-circuit allowed).
- `not`: logical negation.
- `truthy`: true when the `width`-masked value is non-zero.

## 5. Domain operations

### 5.1 `scroll_stream`

State variables: `pending` (u8 signed delta, two's complement), `ring_col` (`$4F`), `map_col` (`$4E`), `fine` (`$11`), `width_blocks` (`$4B`), `boundary` (`$03B4`). Parameters: `left_limit_map_col` (Room 0: 8), `column_fine_mask` (7), `left_boundary_fine_mask` (31).

1. Set `boundary = 0`. Let `delta = s8(pending)`. If `delta == 0`, return.
2. **Negative delta** (`count = -delta` as unsigned): repeat `count` times:
   - If `(fine & column_fine_mask) == 0`:
     - If `(fine & left_boundary_fine_mask) == 0` and `map_col == left_limit_map_col`: set `pending = 0`, `boundary = 2`, return (left clamp).
     - Decrement `ring_col` modulo 64. If `(ring_col & 3) == 3`, decrement `map_col` modulo 256; if `map_col` became `0xFF`, set it to `width_blocks - 1` (ring wrap).
   - Decrement `fine` modulo 256.
3. **Positive delta**: repeat `delta` times:
   - If `(fine & column_fine_mask) == 0` and `map_col == width_blocks`: set `pending = 0`, `boundary = 1`, return (right clamp).
   - If `(fine & column_fine_mask) == column_fine_mask`: increment `ring_col` modulo 64; if `(ring_col & 3) == 0`, increment `map_col` modulo 256; if `map_col - 1 == width_blocks`, set `map_col = 0`.
   - Increment `fine` modulo 256.
4. Write back `ring_col`, `map_col`, `fine`.

This models the scroll state machine of `$C9C4` exactly; nametable column rendering and map-cursor (`$52`) bookkeeping are rendering side effects handled by the direct tilemap renderer.

### 5.2 `collision_pixel`

Parameters: `x`, `y` (screen pixel values, low 8 bits used), `scroll_left`/`scroll_left_hi` (camera left edge), `collision_map` (tilemap id), `result` (variable). Let `y8 = y & 0xFF`; if `y8 >= 0xC0`, result is 0 (original `$DF48` early out). Let `wx = (scroll_left_hi << 8 | scroll_left) + (x & 0xFF)`. Tile coordinates are `tx = wx >> 3`, `ty = y8 >> 3`. If out of map bounds, result is 0 and `collision.out_of_range` is emitted (not exercised by the slice). Otherwise result is `collision[ty * width + tx]` (0 or 1).

### 5.3 `anim_script_byte`

Reads `script[index]` from the selected animation state in the animation resource. State lookup uses the state number as a decimal string key; index is zero-based. Missing state/index raises `GameIrRuntimeError` (IR must be complete; no silent defaults).

### 5.4 `table_lookup`

Reads `values[index]` from a table resource (`element_type`, declared length). Out-of-range raises `GameIrRuntimeError`.

### 5.5 `score_add`

`target = (target + amount) mod 10^digits`; emits `{"type":"score","amount":amount,"score":new_value,"tick":k}`. For Room 0, each call is the semantic equivalent of `$D3F4(A=2, Y=3)` adding 2 to the 4-digit BCD/tile-encoded score.

### 5.6 `meter_add`

Reproduces `$F328` for the slice:
- If `mode != 0`, return.
- Interpret `amount` as signed <width>-bit (`width=8`, signed required by schema).
- `total = signed(amount) + s8(value)`.
- If amount >= 0 and total < 0: total = 0x60. If amount < 0 and total < 0: set `value=0`, `timer=0x64`, run `meter_tick` semantics, return.
- If total >= 0x60: set `mode=1`, set all `clear_vars` to 0, total = 0x5F.
- Set `value = total & 0xFF`, `timer = 0x64`, then run `meter_tick` semantics (original `$F2CD` tail-jumps `$F374`).

### 5.7 `meter_tick`

Reproduces `$F374` with `$9A==0`:
- If `timer != 0`: decrement timer; if it becomes 0: if `mode == 0`, emit `{"type":"emit","event":<hud_refresh_event>,"values":{},"tick":k}`; else set timer=0x64.
- If `display != value`: if display > value decrement display else increment display and emit `{"type":"sound","channel":"sfx","sfx_id":sound_id,"resource":null,"tick":k}`; then increment timer modulo 256.
- Write display and timer.

### 5.8 `play_sfx`

Reads SFX id (low 8 bits), writes it to `target` (original `$03D5`), validates the audio resource id, and emits `{"type":"sound","channel":"sfx","sfx_id":id,"resource":resource_id,"tick":k}`.

## 6. Procedure contracts in the Room 0 slice

- `set_animation_state(tmp.arg_state)` — original `$D0DA`: rejects nonzero `player.mode` with an `unresolved_behavior` event; if grounded and `pickup.pending !=0` and `fall.counter==0`, clears directional input/accel/pending and overrides requested state with `0x1C`; writes `anim_state`/`anim_desired`, resets `anim_index=0`, calls `animation_step`.
- `animation_step` — original `$D12E`: loops reading script bytes. Byte `>=0x80` transitions to state `byte-0x80` via `set_animation_state` and continues (matching the original D12E/D0DA recursion/loop). Otherwise `anim_flip = (byte & 0x40) << 1` (0 or 0x80), `anim_tile = byte & 0x3F`, and if `(frame & 3)==0` increment `anim_index`; then break.
- `request_animation_state(tmp.arg_state)` — original `$D0C8`: equality early return; nonzero mode guarded with `unresolved_behavior`; call `set_animation_state`.
- `horizontal_move` — original `$8695`: save `world_x_prev`; halve `accel` when no/request mismatch, else increment up to `0x30` (restart sentinel `0xFF` wraps to 0 on first increment); integer step = 0/1/2; speed = speed table[accel]; add/subtract into 8-bit `frac_x` with carry/borrow applied to 16-bit `world_x`. Zero `$03CB` branch only.
- `sync_screen` — original `$8624/$865F/$864E`: latch `screen_x_prev`; compute `left_x = ((map_col-8)*4 + (ring_col&3))*8 + (fine&7)` (high byte 0 for Room 0); `screen_x = low8(world_x - left_x)`; if `screen_x < 0x10` or `>= 0xF5`, restore `world_x = world_x_prev`, latch `screen_x_prev=screen_x`, `screen_y_prev=screen_y`.
- `fine_scroll_correction` — original `$8726`: choose signed pending delta from screen X ("pull to 0x80" with ±1 at 0x7F/0x81 and ±2 otherwise); subtract pending from screen X.
- `apply_vertical` — original `$82F3/$8335`: displacement is signed `vel_y >> 2` for negative, logical `>>2` for positive, halved again if `anim_state<3 && air_frames<8`; add to `screen_y`; update `air_frames`/`fall.counter`.
- `land` — original `$8338`: collision query one pixel below feet at `screen_x±4`; if solid decrement `screen_y`; set grounded=1, air_frames=0; if `fall.counter!=0 && anim_state<0x15 && mode==0`, request state 0x15 and clear left/right.
- `player_update` — original `$81F5-$837F`: pickup-state hooks (`anim_state==0x1C`: every 8 frames `play_sfx 9`; when `anim_index==1` add score 2 and `meter_add(-15)`), animation step, input/movement gating, `$85D2` decode, jump velocity/-state request, horizontal move, screen sync, horizontal collision revert, vertical collision/landing/ceiling branch, fine-scroll correction, exit-range guard.
- `room_scripts` — generated from scene `room_scripts`: for each entry, test flag bit; compute 16-bit screen X and visibility (`high==0` or `high==0xFF && low>=0xF8`); test vertical overlap `overlap_y_a-overlap_y_extent < screen_y <= overlap_y_a+overlap_y_extent`; test horizontal overlap `overlap_x_center-overlap_x_extent < world_x <= overlap_x_center+overlap_x_extent`; on overlap clear flag bit, set pending pickup variable, emit `script_object.triggered`.

## 7. Rendering semantics (informative for verification)

- Background: 8×8 tiles from declared pattern table, palette index from standard NES attribute layout (2 bits per 16×16 quadrant), colour indices from the palette resource. Screen X = world tile X × 8 - camera left edge.
- HUD: fixed 32×4 tilemap at `hud_top`; overlays replace score digits (`tile_base + decimal digit`) and life icons (`repeated_tile` up to count).
- Player metasprite: when `anim_tile < idle_composite.threshold`, original `$D02C` composes frame `(frame >> shift) & mask` at `(x,y)` and frame `frame_b_base + b5` at `(x, y + bump)`, where `bump = (frame >> shift) & mask`; both use flip=0. Otherwise frame = `anim_tile`, flip = bit 7 of `anim_flip` (0/0x80); emit parts with `(y+dy)&0xFF, tile, attr, (x+dx)&0xFF`.
- Scripted object quad: visible when flag bit set, or on the tick where a `script_object.triggered` event for that entry was emitted (original draw-before-overlap rule); screen X = world_x - left edge; visibility follows the same high/low rule; Y = object_y + draw_y_offset; records in order top-left, bottom-left, top-right, bottom-right using the declared tile layout (`top_left=0, top_right=1, bottom_left=2, bottom_right=3` for the D7DD 2×2 tile numbering).
- Static quad: world-positioned decoration scrolled by camera; same visibility rule; 2×2 layout.
- Sound events are recorded by the engine regardless of audio sink; presentation audio is optional and not used for verification.

## 8. Error handling

The runtime raises `GameIrValidationError` for schema/version/reference errors, `GameIrResourceError` for missing/mismatched/hash-invalid resources, and `GameIrRuntimeError` for undefined variables/procedures at runtime, out-of-range table/animation access, loop/call depth exhaustion, or invalid conditions/ops. It never silently substitutes zero for missing data.


---

# Phase 9 semantics (v0.9.0 additions)

## 8. Tick ordering with scenes

Normal tick (loading flag == 0):
1. `sample_input` -> `input_raw` (`b` action maps to bit 6).
2. `frame += 1` (u8), `meter_tick`.
3. `scroll_follow`, `player_update`, `room_scripts` (Room 0 scripts guarded by `scene.room_id == 0`; Room 0x0E handlers are unmodeled), `world_objects`, `inventory_and_use`.
4. `inventory_and_use` runs the inventory queue timer update first, then:
   - if `anim_state == 0x11`: if `anim_index == 0` and `queue.f2 == 0`, call `scene_transition_check`; on success execute `start_scene_transition`; otherwise call `item_use_attempt`;
   - else: if `dialog.active == 0`, `anim_state == 0`, `queue.f2 == 0` and B bit (`input_raw & 0x40`) is set, request animation state `0x10`.

Loading tick (`scene.loading != 0`): only `scene_load_step` executes. Input is not sampled, `frame` is not incremented, and no gameplay procedure runs. This matches the original blocking `$A54D -> $83F2 -> $C500` room change; the frame counter stays frozen for the 14 loading ticks.

## 9. Phase 8 semantic correction: `$0582` is not the HUD life counter

New natural evidence (frames 1231–1252 and HUD nametable snapshots) shows `$0582` increments 2→3 at frame 1252 as the high byte of the `$0581-$0589` bank-0 `B8C5` ambient decorative-animation/timer state machine. The captured HUD tiles at row 3 columns 23–24 remain two static `$D3` icons before and after; they never display the changed byte. Phase 8 had mapped `lives` to `$0582` and overlaid that many icons (capped at two), which happened to match only because `$0582` stayed 2 during its shorter slice. v0.9 defines an unmapped semantic `hud.life_icons = 2` for the static HUD overlay and treats `$0581-$0589` as presentation-only ambient state (U12). The v0.8.0 artifact is preserved unchanged.

## 10. `scene_transition_check`

Inputs: active scene (via `room_id_var`), `player_world_x_var`, `player_screen_y_var`. For each `scene_transitions` entry of the active scene, in declaration order:
1. require `visited_flag_var != 0` (the `$073D` armed flag byte);
2. require `$F81A` overlap: `trigger_y <= screen_y <= trigger_y + trigger_y_extent` and `trigger_x - trigger_x_half_extent < world_x <= trigger_x + trigger_x_half_extent` (16-bit unsigned position, 8-bit Y masked);
3. on match write `result_var = 1`, target room, spawn X, spawn Y and transition index outputs and stop; otherwise `result_var = 0`.

A synthetic edge test covers exclusive lower X bound, inclusive upper X/Y bounds, wrong room/position and unarmed flag.

## 11. `start_scene_transition`

Explicit committed effects: copy target room/spawn to `scene.room_id`, `player.world_x`, `player.screen_y`; clear header start coords; call `set_animation_state(0)` (state/desired/index 0 and one animation step); set `scroll.fine = 0`; set `loader.spawn_adjust_flag = 1`; set `scene.room_ready = 0`; `play_sfx(15)`; if the first-visit flag is 0, `score_add(10)` and set it; emit `scene.transition`; `scene_load_begin`.

## 12. Inventory queue (`inventory_queue_tick`)

Arrays: timers 0..3 (`$95-$98`), object slots A 0..3 (`$0592-$0595`), record slots B 0..3 (`$0596-$0599`), guard (`$059A`, static `$FF`), aggregate F2 (`$F2 = timer0|timer1|timer2`). For X = 3,2,1,0:
- if timer[X] == 0: skip;
- increment timer[X] modulo 256;
- if timer[X] == 25: clear timer[X]; if X != 3 copy A[X]→A[X+1], B[X]→B[X+1], clear A[X]/B[X]; if the guard byte (for X=2) or B[X+2] (for X=1,0) is zero, set timer[X+1]=1.
Finally write F2 = timer0|timer1|timer2. The guard tests reproduce why slot 2's shift does not restart timer 3 with the static `$FF` guard.

## 13. World objects (`world_objects_tick`)

For each active collectible in the active scene's `world_objects` (active variable nonzero), if timer0 == 0 and either (`anim_state == 0x11` and `anim_index == 0`) or (`3 <= anim_state <= 5` and B held):
- 16-bit object overlap: `dx = (object_world_x - player_world_x + 0x18) & 0xFFFF` must be `< 0x20`; `dy = (object_screen_y - player_screen_y) & 0xFF` must be `>= 0xE0`;
- on overlap: clear object active var, set queue slot 0 A/B to `object_index`/`record_index`, set timer0 = 1 and F2 = 1, emit `object.picked_up` values `{object_index, record_index}`, emit sound with the object's pickup SFX id/resource (updating `last_sfx_id`), set result 1 and stop.

## 14. Item use (`item_use_attempt`)

For each rule of the active scene whose `source_room` matches, whose inventory record variable equals `required_record_index`, and whose referenced transition passes the same `$F81A` overlap: emit sound; set visited flag variable; set all four timers to 1; set F2 = 1; clear listed queue variables; emit `item.used` `{rule_room, record_index, flag_index}`; add `score_add` to the score variable modulo `10**score_digits` and emit `score`; set result 1. This models `$8BC6` SFX 12 -> `$8C80` flag/spawn/score +2 ordering.

## 15. Scene load (`scene_load_*`)

`load` config for Room 0x0E: `loader=ordinary_room_change`, `ticks=14`, width 78, start coord `0x8080`, T02 start/end indices 54/63, 32 stream columns, 32 centering iterations, ring init 32, masks 7/31, left limit 8, queue reset A `[0,1,2,3]`, B `[0,0,0,0]`.

Milestone schedule (1-based loading step):
- step 1 (frame 1572): header applied (`width=78`, start `$80/$80`, spawn-adjust cleared, script indices 54/63, ring=32, fine=0).
- step 4 (frame 1575): `scene_load_finalize_scroll` computes the exact C500 initial map column from world X (here 18), adds 32/4 = 8 streamed columns (26), then runs 32 iterations of: 16-bit left edge = `((((map_col-8)*4)+(ring&3))*8)+(fine&7)`, `screen_x = low8(world_x-left)`, `$8726` delta (±1/2 around `0x80`), subtract delta from screen X, apply `$C9C4` scroll stream. Result: map_col 26, ring 34, fine 16, left 592 (`$03BB=0x50,$03BC=2`), screen X 128, pending/boundary 0.
- step 13 (frame 1584): copy player world X low/high/screen Y into saved variables; reset queue A/B arrays.
- step 14 (frame 1585): loading=0, room_ready=1. Normal loop resumes at frame 1586 (tick 687).

The original streams columns across frames 1572-1574 with cycle-dependent pacing (map_col 20,22,25); IR holds the pre-stream map_col 15 for those three ticks and matches from frame 1575 onward (classified TIMING_DIFFERENCE, U14).

## 16. Collision and screen corrections in v0.9

- `collision_pixel` with `collision_map: "$scene.collision"` resolves the active scene's collision tilemap. This makes `player_update` reusable across scenes. Room 0x0E collision is extracted but not exercised by the post-entry idle window (U17).
- `sync_screen` computes the left edge as a 16-bit value (`$03BB/$03BC`) and screen X as low8 of the 16-bit difference, required for Room 0x0E left edge 592.
- Horizontal collision direction uses the original 8-bit comparison of `world_x_prev` low byte vs `world_x` low byte (`$8292`). When crossing `255 -> 257`, the low-byte comparison sees a decrease and probes `screen_x - 8`; this was the original game's behavior and is required for exact Room 0 movement (Phase 8 never crossed 255).

## 17. New rendering semantics

- `world_object_quad` resolves its object from the active scene; visible when `active_var != 0` or when an `object.picked_up` event for that record index occurred on the current tick. Screen X wraps like the original quad draw; Y is the object's screen Y; records are TL, BL, TR, BR using the object's 2x2 tile layout and attr.
- Layers/sprite sources select by `scene_ref`; v0.8 documents with no scene_ref remain single-scene.
- HUD overlays derive score digits and life icons from semantic variables; `hud.life_icons` is constant 2.


---
# Phase 10 semantics (v0.10.0 additions)

## 18. Tick ordering in v0.10 (supersedes §8 for v0.10 documents)

Every tick starts with `nmi_tick`:

1. `meter_tick` (`$F374`): identical to §5.7 plus (a) when the display increments, `decor_state_var` is set to `decor_state_on_increment` (`$F3A0`: `$B5 = 8`) before the SFX 19 event, and (b) when the SFX 19 sound is emitted, `sound_target_var` (`last_sfx_id`, `$03D5` via `$F98D`) is written.
2. `audio_deferred_song_tick`: if `countdown_var` (`$03D0`) is nonzero it is decremented; when it reaches 0 and `desired_var` (`$03CF`) differs from `current_var` (`$03CE`), an event `{"type":"music","event":"music.request","music_id":id,"resource":<declared resource or null>}` is emitted and `current_var` is set to `desired_var`. This mirrors the NMI code at `$D4F6-$D50A` and therefore runs during the loading ticks too.

Then, if `scene.loading != 0`: only `scene_load_step` executes (input, frame increment and gameplay are suspended; frame counter `$48` stays frozen). Otherwise:

1. `sample_input` → `input_raw`
2. `frame += 1` (`$48` wraps mod 256)
3. `scroll_follow` (`$C9C4`)
4. `player_update` (`$8130`); at the original `$D02C` player-draw point (immediately after `fine_scroll_correction`, before the exit-range check) the IR captures `player.draw_b5 = player.b5`, `player.draw_anim_state/tile/flip = player.anim_state/anim_tile/anim_flip`. These draw-time values are used by the player sprite source because later steps of the same tick (`t02_dispatch`, `$874F`, `inventory_and_use` B action) may change `$B5` or the animation state after the original sprite buffer was already built.
5. `t02_dispatch` → `t02_handlers_tick` over the active scene's `script_handlers` in order (replaces the v0.9 hand-expanded `room_scripts` procedure)
6. `ambient_decor_tick` (`$874F`)
7. `ambient_b8c5_tick` (`$B88B-$BA4B`)
8. `world_objects` → `world_objects_tick` (T13)
9. `inventory_and_use` → `inventory_queue_tick` + B action / transition / item use (`$8AA4/$8AE4`)

## 19. `collision_pixel`

Unchanged from §5.2. Room 0x0E collision is exercised with `collision_map: "$scene.collision"` (312-column map). The original `$DF48` reads a 9-column screen-map window maintained by the scroll streamer; the direct full-tilemap lookup is equivalent for the verified scroll states.

## 20. `rng_step`

Implements the original `$FC9E-$FCB5` 3-byte generator with explicit 8-bit carry behaviour:

```
a, b, c = state[0..2]
a1 = (a - 1) & 0xFF ; carry1 = 1 if a >= 1 else 0     # LDA $0A; SEC; SBC #1
t  = a1 ^ b                                            # EOR $0B
a2 = ((t << 1) | carry1) & 0xFF ; carry2 = (t >> 7)    # ROL A
c2 = ((carry2 << 7) | (c >> 1)) & 0xFF ; carry3 = c & 1 # ROR $0C
state[0] = a2                                           # STA $0A
u  = a2 ^ 0xFF
a3 = ((u << 1) | carry3) & 0xFF                        # EOR #$FF; ROL A
b2 = (a3 ^ 0x30 ^ b) & 0xFF                            # EOR #$30; EOR $0B; STA $0B
state[1] = b2 ; state[2] = c2
result = b2 ^ c2                                        # EOR $0C; RTS
```

The implementation is validated against all 373 captured `$FC9E` calls in the Phase 10 reference capture (bit-exact state transitions).

## 21. `t02_handlers_tick`

Context fields: `room_id_var`, `player_world_x_var`, `player_screen_y_var`, `left_x_var`/`left_x_hi_var` (16-bit camera left edge), `rng_vars` (3), `rng_result_var`, `result_var`, meter context (`meter_timer_var`, `meter_mode_var`, `meter_sound_id`, `meter_hud_refresh_event`, optional `meter_clear_vars`, `decor_state_var`, `decor_state_on_increment`, `sound_target_var`). Sets `result_var = 0`, then for each handler of the active scene in declaration order:

**`overlap_toggle_object`** (`$9365/$93CA`): read `world_x` (little-endian 16-bit) and `screen_y` from `table_resource` at `table_entry_index * table_stride` (`stride` 3). If `(flag_word_var & flag_mask) == 0`, skip. Visibility: `diff = (world_x - left) & 0xFFFF`; visible iff `diff >> 8 == 0` or (`diff >> 8 == 0xFF` and `diff & 0xFF >= 0xF8`). Overlap (`$F84C`) with `center_x = world_x + overlap_x_offset` (16-bit), `center_y = (screen_y + overlap_y_offset) & 0xFF`, `half_w = overlap_x_extent`, `half_h = overlap_y_extent`: `(center_y - half_h) & 0xFF < feet <= (center_y + half_h) & 0xFF` and `(center_x - half_w) & 0xFFFF < world_x_player <= (center_x + half_w) & 0xFFFF`. On overlap: toggle the flag bit (`flag_word_var ^= flag_mask`), set `trigger_pending_var = 1`, emit `t02.object_triggered` with `{entry_index, handler_index, parameter, flag_word}`, set `result_var = 1`. (Drawing happens on the same tick via the renderer's draw-before-overlap rule.)

**`oscillating_meter_object`** (`$919E`): read `world_x` (16-bit), `min_y`, `max_y` from the 4-byte table record. Visibility: `diff = (world_x - left) & 0xFFFF`; visible iff `diff >> 8 == 0` or (`diff >> 8 == 0xFF` and `diff & 0xFF >= 256 - visibility_margin`). If not visible, skip (state unchanged). Otherwise: `cur = state_y_var`, `d = state_dir_var`; if `min_y >= cur`: `cur = min_y; d = 0`; elif `cur > max_y`: `cur = max_y; d = 0`. If `d == 0`: call `rng_step` into `rng_result_var`; if result `< rng_trigger_max`: `d = 1 if ((cur - 1) & 0xFF) < min_y else 0xFF`; `cur = (cur + d) & 0xFF`. Elif `d in (0xFF, 1)`: `cur = (cur + d) & 0xFF`. Else: `d = 0`, same RNG branch as above. Write `state_y_var = cur`, `state_dir_var = d`. Then, if `meter_value_var == meter_display_var` and `$F84C(center_x = world_x + overlap_x_offset, center_y = (cur + overlap_y_offset) & 0xFF, half_w = overlap_x_half_width, half_h = overlap_y_half_height)` overlaps the player: apply the `meter_add` semantics (§5.6/§5.7) with `amount = meter_add` and the op's meter context; `result_var = 1`.

## 22. `room_visit_reward`

`room = room_id_var`; `group = table[group_table][room]`; `mask = table[mask_table][room & 7]`. If `visited_vars[group] & mask != 0`, do nothing. Otherwise set the bit and add `score_add` to `score_var` modulo `10**score_digits`, emitting the usual `score` event. This is `$F8E6-$F908`: visited bytes `$0712-$0719` with selector `$C200` and bit masks `$F918` (`$0712` starts with bit 0 set, Room 0 visited at boot).

## 23. `audio_deferred_song_tick`

`cd = countdown_var`; if 0 return; `cd = (cd - 1) & 0xFF`; write back; if `cd != 0` return. If `desired_var == current_var` return. Otherwise emit `music` event (`event: "music.request"`, `music_id = desired`, `resource = song_resources[str(desired)]` — validated when non-null) and set `current_var = desired`.

## 24. `b8c5_ambient_tick`

Implements the bank-0 `$B88B-$BA4B` state machine (the `$B88B` script entry) using `frame_var` (`frame`), `ambient.*` variables, `rng_vars`, and tables `effect_table` (`$B7EA`, 51 pairs, terminator effect `$FF`) and `move_table` (`$B84F`). Steps:

1. If `lock_var != 0` (`$0585`), return.
2. If `star_timer_var != 0` (`$0589`): if `(frame & 1) == 0` decrement `star_timer_var`; go to step 6.
3. If `(frame & 0x0F) == 0`: `r = rng_step`; if `r >= rng_result_threshold` (250) and `effect_var < star_effect_limit` (8): `star_timer_var = ((rng_state[0] & rng_result_mask) + star_timer_base) & 0xFF`.
4. If `timer_var == 0`: `seq = seq_var`; `y = ((seq + 1) << 1) & 0xFF`; `eff = effect_table[y]`; if `eff == 0xFF`: set `seq_var = 0`, position x = `reset_x` (little-endian lo/hi), `pos_y_var = reset_y`, recompute `y = 2` and `eff = effect_table[2]`; set `effect_var = eff`, `seq_var = (seq + 1) & 0xFF`, `timer_var = effect_table[y + 1]`.
5. Movement by `effect_var` (the `$B8FC-$BA48` dispatch):
   - `0x0C`: `timer -= 1`; if `(frame & 1) == 0` x += 1 (16-bit); y += `-move_table[timer]` (two's complement); to step 6.
   - `0x0B`: if `(frame & 1) == 0` x += 1; goto shared `$B961`: `timer -= 1`; `y += move_table[(0x1C - timer) & 0xFF]`; step 6.
   - `0x0A`: `timer -= 1`; if `(frame & 1) == 0` x -= 1 (16-bit borrow); y += `-move_table[timer]`; step 6.
   - `0x09`: shared `$B961` (as above).
   - otherwise: if `(frame & 1) != 0` step 6; `timer -= 1`; then per effect id (on even frames):
     - `1`: x += 1; `$B993` tail: if `(frame & 3) == 0`: y -= 1; if `y == effect1_y_min` (8): `y = effect1_y_wrap` ($A9 169), `room_var -= 1`, x += `$FF80` (i.e. x_lo += $80, x_hi += $FF + carry).
     - `2`: x += 1.
     - `3`: x += 1; `$B9E0` tail: if `(frame & 3) == 0`: y += 1; if `y == y_wrap_max` ($AA 170): `y = y_wrap_min` (9), `room_var += 1`, x += `$0080` (x_lo += $80, x_hi += carry).
     - `5`: x -= 1; `$B9E0` tail as above.
     - `6`: x -= 1.
     - `7`: x -= 1; `$B993` tail as above.
     - any other id: no movement.
6. Tail: if `cooldown_var != 0` decrement it.

`$BA4B-$BAC9` sprite drawing and the `$9390` room script are not part of this op.

## 25. Scene transitions without a visited flag (`flag_index 255`)

`scene_transition_check` skips the `visited_flag_var` test when `visited_flag_var` is null/absent and `visited_flag_index == 255` (`$A56B-$A56D`: `CMP #$FF; BEQ` skips `$073D`). This models the Room 0x0E → Room 0 return record 8, which is always armed.

## 26. `start_scene_transition` (v0.10)

In order: copy target room/spawn; clear header start coords; `set_animation_state(0)`; `scroll.fine = 0`; `loader.spawn_adjust_flag = 1`; `play_sfx` 15; `room_visit_reward` (generic `$F8E6`); `table_lookup` `table.song_request_by_room[room_id]` and, if it differs from `audio.desired_song`, set `audio.desired_song` and `audio.song_countdown = 120` (`$84D7-$84E6`); emit `scene.transition`; `scene_load_begin`. It does not clear `scene.room_ready`.

## 27. Scene load reset

`scene_load_save_reset` saves player world X low/high and screen Y, resets queue A slots to the load config's `queue_reset_a` (`$888D`: `[0,1,2,3]`), and — only when `reset_queue_b` is true (default, v0.9 behaviour) — resets queue B slots to `queue_reset_b`. v0.10 sets `reset_queue_b: false` because queue B (`$0596-$0599`) persists across room changes (natural capture frame 2714: B = `[0,0,11,60]`). `scene_load_finalize_scroll` now stores the boundary value left by the last centering-loop `scroll_stream` iteration (Room 0 return: boundary 1) instead of always writing 0.

## 28. Rendering details (v0.10)

- **D7DD wrap (`_d7dd_quad`)**: with screen-X high byte 0, draws `(x,y,base)`, `(x,y+8,base+2)`, and if `x+8 <= 255` also `(x+8,y,base+1)`, `(x+8,y+8,base+3)`. With high byte `$FF` and `x>=248`, draws the two wrap sprites `((x+8)&0xFF, y, base+1)` and `((x+8)&0xFF, y+8, base+3)`. With any other high byte, nothing is drawn.
- **T13 `world_object_quad`**: visible while the semantic active flag is nonzero or on the tick an `object.picked_up` event for the object's `record_index` was emitted; visibility follows `$89CC` (`hi == 0` or `hi == $FF`).
- **`t02_object_quad`**: visible while the handler flag bit is set or a `t02.object_triggered` event for its `entry_index` was emitted on the current tick; visible when `hi == 0` or (`hi == $FF` and `lo >= 0xF8`); drawn at y = `screen_y + draw_y_offset` with `_d7dd_quad` using `tile_base` and `sprite_attr`.
- **`t02_oscillating_group`**: for each `oscillating_meter_object` handler of the active scene: visible when `(world_x - left) & 0xFFFF` has high byte 0 or high byte `$FF` with low `>= 256 - visibility_margin`. Head tiles use `tile_base_high` if `cur & tile_base_switch_mask` else `tile_base_low`, drawn with `_d7dd_quad` at (x, cur). If `lo + 4 <= 255`, the chain is drawn with single sprites at x = `lo + 4`: repeatedly add `draw_chain_y_offset` (-8) to `cur` and draw while the result `>= min_y`, then draw one final sprite at `min_y` (reproducing the original do-while that may duplicate `min_y`).
- **Metasprite `variant_rule`** and the `player.draw_*` variables as described in GAME_IR_DESIGN §7.5.

## 29. Correction to Phase 9 report (song-8 request)

The Phase 9 report attributed the frame-1691 (tick 792) song-8 `$EFF0` call to an unmodeled Room 0x0E T02 handler (`P9-DIFF-06`/`U16`). Phase 10 disassembly shows it is the NMI deferred song request: `$845E` room enter (`$84D7-$84E6`) stores `$899A[14]=8` into `$03CF` and sets `$03D0=120`; the NMI handler `$D4F6-$D508` decrements `$03D0` every frame (including the loading ticks) and calls `$EFF0` with `$03CF` when it reaches 0. The same mechanism requests song 11 120 frames after the return to Room 0 (frame 2821 / tick 1922). The Phase 9 capture/report is left unchanged; the v0.10 model reproduces both requests exactly.


---

# Phase 11 execution semantics (v0.11.0)

## 30. Tick ordering with exit-resume and NMI suppression

`behaviors.tick` begins with `nmi_tick` unless both `loader.exit_resume != 0` and `loader.nmi_skip != 0`, in which case the NMI-equivalent call is skipped for that tick (observed frame 2108). Then:
1. If `scene.loading != 0`: execute `scene_load_step` only.
2. Else if `loader.exit_resume != 0`: clear `loader.exit_resume` and `loader.nmi_skip` without sampling input, incrementing frame, scrolling or running player_update; continue with hidden secrets/T02/ambient/room scripts/inventory.
3. Else normal: sample input, increment frame, scroll_follow, player_update; return if loading started; then hidden_secrets, t02_dispatch, ambient_decor_tick, room_scripts, inventory_and_use.
`nmi_tick` runs `meter_tick`, `audio_deferred_song_tick` and `audio_driver_tick`.

## 31. Exit-list transition semantics (`exit_transition_check`)

`screen_y >= 0xBE` is bottom; `screen_y < 0x1C` is top unless anim_state in 3–5 and `screen_y >= 0x14`. Requires `player.lock == 0`; picks the first record with `threshold >= world_x`; target 0xFF locks the player. On commit: set target room; bottom subtracts `0xA0` from `screen_y`, top adds `0xA0` and zeroes `vel_y` when `submode != 0`; clear scroll fine; set output exit kind (1 top, 2 bottom); `$F8E6` visited-byte reward and score add; selected record's `resume_nmi_skip_world_x_lt` sets `nmi_skip_var` when `world_x < limit`; `$84D2` desired-song/countdown 120; set loading with base ticks minus 1 when `short_load_var` is provided (13 vs 14). Emits `scene.exit_transition`. `scene_load_step` runs 14 steps normally or accepts ready at step 13 for short loads; `scene_load_ready` sets `loader.exit_resume` for short loads and clears `loader.short_load`.

## 32. Room scripts (`room_scripts_tick`)

Runs the active scene's `room_script_stream` entries in declaration order (after T02 dispatch and ambient_decor_tick). Entry kinds: `meter_bonus_object` ($F4E1/$87E4 meter objects), `ambient_b8c5` ($B88B state machine), `ambient_overlap_cooldown` ($9390 conditions/cooldown; SFX6 branch only on overlap conditions), `region_meter_effect` ($AE0B dx<3 hazard branch), `t13_slot_scan` (T13 world-object path), `oam_priority_pass` and `room_ready_banner` (presentation-only no-ops). All state effects are integer/declarative; the runtime contains only handler implementations for these named evidence-backed kinds.

## 33. Hidden secrets (`hidden_secrets_tick`) and T02 handler-6

`hidden_secrets_tick` scans the 211-byte bank13 room/X/Y tables with availability bitfield `secret.flag_byte0..7` (`$074F-$0756`); when room and player screen X/Y match and the bit is set, clears the bit (XOR mask), adds score +10, emits SFX20 and writes the SFX through `$F98D`. `moving_meter_platform` reads its 8-byte entry from `table.t02_handler6_meters`; state is shared at `$04EF-$04F2`; it initializes via `t02_init_handlers` on load step 1, is visible per `$919E`-style room-window rules, clamps and moves on timer expiry, runs `$F81A` overlap and adds +6 meter with SFX19.

## 34. APU driver state and register writes (`audio_driver_tick`)

`ApuDriverCore` operates on a 256-byte state image (`$0300-$03FF`) built from bound variables; global offsets and 39 per-channel fields map directly to the original `$0332/$0333/$0300/$03CE/$03CF/$03D0/$03D5` and four channel records at offsets 0/4/8/12. Each tick performs `$93A2-$9961`: song-request handling, tempo decrement, per-channel stream command fetch/note setup/instrument/envelope/arpeggio/vibrato/bend, SFX override/restore, and SFX request reader (`$F98D` state side effects). Output events are register writes for `$4000-$4015`; no audio-rate waveform synthesis occurs. Deterministic, no floating point, no host callbacks.

## 35. Timing classifications

Two original-vs-runtime differences are classified as TIMING_DIFFERENCE and excluded from mandatory state mismatches: `scroll.map_col` during the 13–14 blocking load ticks (original streams columns incrementally; IR finalizes at load end), and `room.script_start_index` on exit commit ticks 2094/2279/2522 (original `$F883` room-table scan crosses the frame boundary; IR writes the final index on load step 1). `resume_nmi_skip_world_x_lt` is a declarative threshold model of the observed missed-NMI resume frame, not a cycle-exact PPU alignment emulation.


# Phase 12 execution semantics (v0.12.0)

## 36. Tick ordering changes

`behaviors.tick` runs `nmi_tick` unless (a) `loader.exit_resume != 0 && loader.nmi_skip != 0`, or (b) `scene.loading != 0 && loader.audio_pause_left != 0 && scene.load_ticks_left == loader.audio_pause_left`. Rule (b) models the observed zero-audio/NMI blocking frame (load step 13 of the Room 0x0F -> Room 0x0E exit load; `audio_pause_step: 13` on that exit record). `scene_load_step` saves position/queue reset at step 13 for short/scripted loads and at step 14 (`$888D` frame) for full 14-tick exit loads; `scene_load_ready` clears `loader.audio_pause_left` and `loader.exit_load`. `exit_transition_check` computes `audio_pause_var = total_steps - audio_pause_step + 1` when the selected record declares `audio_pause_step`.

## 37. Player movement, lift coupling and long-fall stun

`player_update` order follows the original `$8130`: animation step, input gating, horizontal move, sync screen, vertical step, fine scroll correction, `landing_stun_tick`, then draw snapshots/OAM player sprites, lift coupling? No: the `$82C1-$82E4` lift coupling is evaluated after `screen_y_prev` is saved and before `vel_y` increment/vertical collision. When `script.lift.overlap != 0`: if `script.lift.mode != 0` it plays SFX 3 (`audio.sfx_3`); if `script.lift.pos_y < player.screen_y` it sets `screen_y = pos_y + 1`, `grounded = 1`, `vel_y = 0`, sets ephemeral `tmp.lift_coupled = 1` and suppresses both `vel_y` increment and the whole vertical collision/gravity step for that frame (original `JMP $837F`). `apply_vertical` leaves `air_frames` saturated at 63 while incrementing `fall.counter` (`$03CC`, clamped to `$46`). `land` sets grounded/air_frames=0 and requests animation state `0x15` (21) when `fall.counter != 0`, `anim_state < 21`, mode 0. `landing_stun_tick` (fixed `$D02C`) while `screen_y >= 4 && fall.counter != 0 && anim_state >= 21`: every `frame & 7 == 0` clears `dir.request` and `accel`, decrements `fall.counter`, and when it reaches 0 requests animation state 0; sets `player.b5 = 8` while the counter is nonzero and `0` at release. The `$D02C` player D521 draw is presentation and not represented as OAM source (classified in verification).

## 38. OAM cursor accounting

`nmi_tick` begins by setting `oam.cursor = 0x48` (`$DD49`). Draw sources add 4 per sprite: player metasprite (including idle-composite/variant rule; `player.sprite_count` records the count), T02 object/toggle/oscillating groups (head quad + `$D7BF` chain count), handler-6 D931/D8D8, handler-8 D8D8, meter-bonus and ambient-b8c5 groups (D7DD or D85A variant), hidden-secret star sprites (1 per visible available secret), T13 world-object quads (pre-pickup `$D7DD` count), lift `$D7BF` chain count, and the bank-14 `$BEE1` ambient fill loop `((256 - cursor) / 4)` RNG calls taken from the cursor value after all prior draws. The popup font draw (`$B8ED-$BA2F`, 27 sprites/frame for queued value 249, saturating at `$FC`) and room-0x0E `$D75D-$D7BE` multi-sprite effects are presentation differences not counted; their state impact is classified in the differential reports.

## 39. Room 0x0F script handlers

- `vertical_lift_object` (`$9DDC-$9FED`): first execution initialises `pos_y` from `table.script_lift_rooms` (room 15: x 1044, y_top 55, y_alt 175, flag enable 1) when the enable flag is 0 or `player.screen_y >= 0x5A`; mode states `$80/0/1/$FF/2/$FE`; activation requires flag != 0, `anim_state == 0x11`, overlap of `$F81A(x, pos_y, half 9, extent 26)`; activation plays SFX 14, sets `b5=6`, requests state `0x12`, sets mode `$FF` (or 1 when moving downward) and b5=5; movement 1 px per frame; arrival plays SFX 18, sets b5=0 and requests state 0; while overlap and `anim_state == 0x12` the player's `screen_y = pos_y + 2`. Draw chain tiles/attr override come from the stream entry `render_config`.
- `ambient_bank14_effect` (`$F9DE` → bank14 `$BEE1`): skipped when `room == 15 && world_x_hi < 8`; updates `script.ambient_b4` (`$B4`); when `frame & 3 == 0` and `$B4 == 0` and `(rng.b & 3) == 0` sets `$B4 = $7F`; increments `$B4`; sets `player.b5 = 4` when `$B4` is `$80` or `$C8`; performs the OAM fill RNG loop from `oam.cursor` (`((256 - cursor) / 4)` calls) and marker writes.
- `secret_trigger_99fd` (`$99FD-$9A7A`): returns when `world_x_hi >= 3`; when `script.room15_secret_flag != 0` performs presentation only; when 0 and `anim_state == 0x10` and `queue.b3 != 0x24` runs `$F84C` with the original operand bug (`A = queue.b3`, centre x 464, half 20, half_y 10); on hit requests state `0x11` and increments `anim_index`.
- `region_damage_effect` (`$B036-$B061`): `$F84C` centre x 1440 half 127, centre y 192 half 8; on overlap sets `player.screen_y = $BA`, adds meter `$60` via `$F328`, and requests animation 6 if desired state is not 6/7.

## 40. Item-use dispatch and generic room-table handler

`$8BC0` runs for a queued item record when `anim_state == 0x11`, `anim_index == 0` and `queue.f2 == 0`: plays SFX 12, copies the record to the active slot, sets the four queue timers to 1 and `f2 = 1`, computes slot X = `a3 * 5`, stores the item data, and dispatches through `$8C3D` indexed by record byte6. The declarative `room_table_item_handler` variant models the observed record-59 path (`byte6 == 3` → `$9FF0`): room table `$9DA6` (pointer `$9DA0[(byte9+1)*6]`), trigger x=1044, trigger y from a state variable (`script.lift.pos_y`), half 9, Y extent 26; on hit it clears the queue tail (`$8C30`), sets `script.special_flag_00 = 1` (flag index = record byte9), adds score +10 (`$D3F4(A=1,Y=2)`), and does not immediately clear the queue (the normal 24-frame inventory queue tick shifts it). Other `$8C3D` jump-table entries remain statically listed and unmodeled.

## 41. Hidden-secret popup/tick state

`hidden_secrets_tick` uses `secret.anim_tick` (`$0773`, incremented once per scan mod `$1C`; tile index `>>2` into `table.secret_tile_sequence`) and `secret.popup` (`$076F`: set to 1 on pickup, incremented every normal frame while nonzero, wraps to 0 at `$96`, reset by room change). `secret.flag_byte0..7` (`$074F-$0756`) remain the per-room secret availability bits; the Room 0x0F special flag `$0724` is separate.

## 42. Exit-load NMI suppression and timing classifications

The resume-tick NMI suppression rule is declarative per exit record (`resume_nmi_skip_world_x_lt`): Room 0x0D bottom exit threshold 1024 (Phase 11 evidence); Room 0x0F top exit threshold 2048 (Phase 12 evidence: commit `world_x` 1253 skipped, 2147 not skipped; threshold inferred in `(1253, 2147]`). Natural Room 0x0F bottom exits to rooms 19 and 17 showed NMI present on their resume resumes (probes frames 2435/4140) and are unmodeled records without the field. Phase 12 differential classification additionally uses `PRESENTATION_DIFFERENCE` (popup font sprites, `$D02C` stun draw, room-0x0E `$D75D-$D7BE` effect sprites, CHR carryover, HUD meter bar, unused palettes, partial left-edge VRAM column) and `PRESENTATION_DERIVED_STATE_DIFFERENCE` (RNG-driven room-script T02 handler-0/decoration state during popup frames). Mandatory gameplay state, events, audio, OAM sources and graphics remain unclassified-mismatch free.
