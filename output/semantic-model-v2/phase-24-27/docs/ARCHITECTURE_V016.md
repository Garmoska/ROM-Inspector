# Game IR v0.16.0 Architecture (Additive)

## Versioning & isolation

- v0.13.0 (`phase-14/vertical_slice/game_ir.json`), v0.14.0 (`phase-16-19/game_ir.json`) and
  v0.15.0 (`phase-20-23/game_ir.json`) documents and schemas remain byte-identical (hashes verified
  in `evidence/preservation_check.json`).
- v0.16.0 adds `src/game_ir/schema/game-ir-0.16.schema.json` plus package copy; loader selects it
  by `ir_version` prefix `0.16.` and extends semantic version gates while retaining exact historical
  error strings for v0.13/v0.14 tests.
- Engine remains authoritative. No second gameplay source of truth: world graph is declarative
  reconstruction data; presentation reads runtime state/events read-only.

## World graph

Top-level `world_graph` in `game_ir.json` equals `reconstructed/world_graph.json` (SHA-256
`60513bb63a8ccc4bd96a9d0b02245d91928b9777e7942e1865db8da30c098064` at build):
50 ordinary rooms, 8 special entries, 127 transitions, 32 item gates, deterministic closures
(natural 36, conditional 47 incl natural, special-entry 49, controlled-only 0x10), 17 validation
checks (`WG-C01–C17`). See report Section 5–7.

## Scenes & presentation extension

- Four new scenes `room_11` (17), `room_2d` (45), `room_2e` (46), `room_2f` (47) reuse the existing
  v0.13–v0.15 scene schema (tilemap/collision/palette/block map/script handlers/world objects/
  item-use rules/exit lists/room_script_stream).
- `presentation.rooms` now has 8 configs: 0/13/14/15 (unchanged v0.15) + 17/45/46/47. New fields:
  `dynamic_background` (ROM descriptor patches + queue rule), `chr_animation` (decor CHR patch
  table/Tile/offset rule), `priority_pass` (`oam_priority_pass_alt`, threshold 115 for 45/46/47).
- `presentation.t13_inventory_chr` references new decoded asset `assets/graphics/t13_object_tiles.bin`
  (64 T13 records × 64 B, SHA-256 `ccf80d4e398cbc71992e8e68663f96c708f5f68003f1f1dc2fd7a716093da045`).
- `hidden_secret_sprite.secret_flags` extended to 32 bytes.
- New sprite source kinds: `t02_oscillating_bonus_group`, `t02_visited_bonus_group`,
  `script_stream_draw`, `t02_wandering_hazard_group`, `t02_horizontal_moving_group`.
- `scene_load_ready` optional `inventory_chr_vars` emits `scene.room_loaded.values.inventory_queue_b`
  snapshot so CHR inventory overlay persists after item use clears queue.b.

## Engine (runtime) changes — v0.16-gated or ROM semantics fixes

1. **NMI `$09` gate (v0.16 IR behavior)**: `nmi_tick` runs cursor reset + `$F374` meter_tick only on
   normal/final-load ticks (`(loading==0 && exit_resume==0) || (loading!=0 && load_ticks_left<=1)`),
   skipped on blocking-load ticks and exit-resume; audio ticks always run (original `$D4E9` path).
   Derived from natural RAM probe ticks 7226–7245. Historical IR documents unchanged.
2. **Bouncing h8 visibility gate** (shared engine semantic fix, bank1 `$99B1–$99C3`): hide when
   `(x_min_hi-1) > p_hi` OR `(x_max_hi+1) < p_hi`. Fixes Room 0x2E state/RNG divergence at tick
   7178/7200; existing tests/captures unaffected (passes).
3. **Bonus draw-time RNG events** (v0.16 config `draw_event`): `_room_script_b252`/`_room_script_b129`
   record per-entity `rng.a` at attr computation time and emit `oam.b252_draw_attrs`/
   `oam.b129_draw_attrs`; historical configs do not request events.
4. `scene_load_ready` additive `inventory_chr_vars` payload.
5. `_v15_additive` version gate accepts `0.15.` and `0.16.` for meter HUD redraw events.

## Presentation changes

- `MultiRoomPresentation`: `is_v016`, `frame_phase(vars)`, `room_chr_image()` applying T13
  inventory slot tiles and decor CHR animation with PPU one-frame latency and latest-even-patch
  accumulation; v0.15 path returns base CHR unchanged.
- `renderer_v15`: uses `room_chr_image` for v0.16 backgrounds/HUD; renders new room configs.
- `oam_composer_v15`: new T02 h5/h9/h10/h12 handling, h6 player world_x hi gate, popup overwrite
  semantics, B252 attr pre-ambient RNG fix, room scripts (bridge, control machine, cart, dynamite,
  scratch particles gated by decor, bonus entity groups with per-entity draw RNG events and x_hi==0
  sentinel, ambient bank14 $BEFC RNG fill reconstruction with carry formula), player lift-ride y-2.
- `systems/render.py`: `_d85a_quad`, new sprite kinds (`t02_oscillating_bonus_group`,
  `t02_wandering_hazard_group`, `t02_horizontal_moving_group`, `t02_visited_bonus_group`,
  `script_stream_draw`).
- Historical v0.15 package renderer/tests continue to pass; Phase 15 legacy v0.13 renderer still
  matches Phase 15 tile0 PNG.

## Evidence index

`evidence/presentation_evidence_index.json` lists all source hashes, ROM routines/tables and
validation artifact hashes referenced by `provenance.phase24_27_evidence_index`.
