# Multi-Room Presentation Architecture (Game IR v0.15.0)

## Separation of shared infrastructure and room data

**Shared presentation infrastructure** lives in:

- `src/game_ir/presentation/presentation_model_v15.py` — `MultiRoomPresentation`:
  validates the declarative `presentation` object, selects room config by
  authoritative `scene.room_id`, resolves runtime palettes/backdrop, composes
  patched backgrounds, HUD tilemap/overlays/meter VRAM column streams, inventory
  and meter OAM overlays (`$C042/$C13F/$C100`), block-map priority table helper,
  deterministic serializable `state_snapshot` / `state_hash`.
- `src/game_ir/presentation/oam_composer_v15.py` — cursor-accurate playfield OAM
  composer replaying the original draw order/guards from authoritative vars and
  events: player metasprite, even/odd `$FC11` popup, hidden-secret stars (incl.
  pickup tick), T02 handlers, room-script stream (meter bonuses, region effect
  `$AE0B`, ambient `$B8C5`, T13 slot scan, vertical lift, priority pass).
- `src/game_ir/presentation/renderer_v15.py` — read-only PPU raster/playfield/
  sprite/HUD composition to a 256x224 NES-indexed frame: loading phases, NES
  8-sprites-per-scanline and per-pixel sprite priority (highest-priority sprite
  decides, behind-background blocks lower sprites), transition scanline,
  forced blanks, HUD raster window/left clip, HUD OAM window, sprite palette
  selection, real 256x224 RGB conversion via presentation palette table.
- `src/game_ir/presentation/renderer.py` — version-aware dispatch: v0.15 uses
  `MultiRoomPresentation` + `render_v15` when the room is declared; v0.14 keeps
  `Room0Presentation` + `_render_v14`; v0.13 keeps the legacy path byte-identical.
- `src/game_ir/loader/__init__.py` — version-aware schema selection and semantic
  validation gates for 0.13/0.14/0.15 (rejects newer features under older labels).
- Engine additive v0.15-only presentation hooks: `meter.hud_redraw` (every
  `$F2CD` redraw), `scene.room_loaded` (load completion), previous scroll
  context (`from_map_col`, `from_scroll_fine`) on `scene.exit_transition` so the
  one-tick priority-table refresh lag after a room load can be reproduced without
  mutable renderer state. No v0.13/v0.14 event stream or gameplay variable changes.

**Room-specific declarative configuration** lives in `game_ir.json`
`presentation.rooms` (`"0"`, `"14"`, `"13"`, `"15"`) and the referenced resource
assets:

- `room_id`, `scene_id`, background `tilemap_ref`, `playfield_palette_ref`,
  `sprite_palette_ref`, `hud_restore_palette_ref`, `playfield_backdrop_color`
  (RAM `$DB` runtime backdrop: Room 0 `$0D`; rooms 0x0E/0x0D/0x0F `$2C`).
- Room-specific CHR-RAM image reference through the scene background tilemap
  (`chr.room0`, `chr.room0e`, `chr.room13`, `chr.room15`); HUD background and
  HUD/inventory sprites share the same loaded room CHR image, including dynamic
  T13/item tiles `$DF-$FA`.
- Room 0 dynamic background door patch definitions (`patches` 44/52 at
  tilemap cells (13,4)/(13,5)) applied from authoritative `ppu.patch_applied`
  events; no leak into other rooms.
- Blocks maps `block_map_ref` + `width_blocks` + `priority_pass`
  (`oam_priority_pass` threshold/stream order; Room 0x0E 208/order8, Room 0x0D
  208/order7, Room 0x0F 214/order1) with the 72-byte 9x6 window table rebuilt
  from the room block map and stale one tick after room load.
- Room 0x0E `region_effect` config (`$AE0B-$AEEB` metasprite descriptor expansion
  at world x 1308 + vertical tile `$AE` chain at world x 1304).
- Shared `presentation.hud`, `presentation.meter_hud`, `presentation.raster`
  (`transition_scanline`, `forced_blank`, `hud_window`, `hud_sprite_window`,
  `sprite0`, `palette_state`, `loading_color_index`).
- Scene-level dynamic sources: `scene.script_handlers`, `room_script_stream`,
  `world_objects` (T13 collectibles), existing v0.13 semantic state.

## Runtime room selection and reset

1. `Engine.step(actions)` updates authoritative state:
   `scene.room_id`, `scene.loading`, scroll, objects, meter, etc.
2. `MultiRoomPresentation.has_room(room_id)` / `room_config(room_id)` selects
   declarative config each render; no hardcoded sequence.
3. `render_v15` consults `scene.loading` + `tmp.load_step` + `scene.room_loaded`
   event tick to select loading phases:
   - load commit + steps 0–11: uniform NES index 13 (black);
   - step 12: uniform room backdrop (`44` for 0x0E/0x0D/0x0F; Room 0 `13`);
   - step 13+: full background/HUD, playfield sprites suppressed;
   - `scene.room_loaded` tick: full background/HUD, playfield sprites suppressed;
   - next normal tick: playfield sprites drawn.
4. HUD OAM during loading step>=13 uses inventory slots without `$C100` clamp
   (matching natural-load evidence); normal gameplay applies clamp.
5. On room change, presentation state (room config, backdrop, tilemap/CHR,
   HUD overlay, patches, meter event replay, priority table context, observer
   state) is recomputed from authoritative vars/events; Room 0 door patches are
   room-context filtered and never appear in room 0x0E/0x0D/0x0F.
6. `Restart` creates a fresh Engine (tick 0) and Scheduler; presentation state
   and rendered frame return exactly to the tick-0 hashes.

## Presentation events consumed

- `ppu.tile_update_enqueued` / `ppu.patch_applied` (Room 0 door patches)
- `oam.fc11_draw` (popup cursor/mask records and wrap behaviour)
- `scene.exit_transition`, `scene.room_loaded` (room context/load phases/priority stale tick)
- `meter.hud_redraw`, `hud.refresh` (meter HUD active/restore state)
- `object.picked_up`, `sound` SFX 20 (T13/secret pickup-tick sprite visible)

All events are emitted by the existing Engine tick program; presentation never
creates gameplay events or alters inventory/transitions/collection.

## Adding a further room (future work)

Declare a room entry under `presentation.rooms` with scene/tilemap/palette/
backdrop/CHR references plus optional block map/priority pass/region effect/
dynamic patches; reuse the shared HUD/raster/OAM composer. Rooms 17/45/46/47
already have semantic scenes but are not reachable from Room 0 via modeled
transitions and remain legacy fallback.
