# Resource Formats

- **CHR (`graphics/chr/*.bin`)**: 8192-byte NES pattern-table CHR payloads, 2 bits per pixel planar tiles
  (16 bytes per tile), as referenced by Game IR `resources.files` (`chr_room*`).
- **Tilemaps (`graphics/tilemaps/<id>/`)**: a raw tile-index byte per cell (`*_tiles.bin`, row-major, length =
  width_tiles * height_tiles), optional attribute byte per cell (`*_attributes.bin`) and optional collision
  aux mask byte per cell; tile semantics are defined by `meta.json` (`tileset_ref`, `palette_ref`,
  `pattern_table`, collision metadata).
- **Palettes (`graphics/palettes.json`)**: Game IR palette records with 16-entry NES color index arrays and
  presentation RGB mapping.
- **Metasprite descriptors (`graphics/metasprites/metasprite_descriptors.json`)**: format
  `game_ir_metasprite_descriptors_v1`, 121 descriptors for ROM table `$E383`; each descriptor expands to
  sub-descriptors and OAM sprite entries (x/y offsets, tile, attributes, flips) as emitted by `$D63F-$D7BE`.
- **Player sprites/animations (`graphics/sprites/`)**: expanded metasprite frames for the player and
  per-state animation script byte arrays.
- **Tables (`scripts/tables/*.json`)**: each table file contains `table_id`, `values` (byte array),
  `source`, `complement`/`fields` metadata where present. Table IDs are canonical Game IR resource ids.
- **Audio (`audio/assets/*.json`)**: extracted sound/music descriptors (note streams, instruments, channel
  programs) plus `audio_index.json` containing the bank-8 APU driver state model and tables.
- **Item handlers (`items/item_handlers.json`)**: 32 descriptors (`handler_index` 0..31) corresponding to the
  ROM jump table `$8C3D`; kinds: `noop_stub`, `door_transition_handler`, `room_animation_effect`,
  `lift_table_handler`, `dispatch_guard_stub`, `scripted_room_gate`, `hitbox_room_action`,
  `sliding_tile_effect`, `world_x_flag_handler`, `slot_scan_handler`, `flag_room_action`, `cymbals_handler`.
- **T13 records (`objects/t13_records.json`, `items/item_records.json`)**: 64 records × 10 raw bytes
  (`raw_bytes`) plus decoded fields (room, world_x, screen_y, special_flag_index, handler_index) and the
  record→handler map (`record_handler_map`).
