# Game IR — Resource Formats

All Game IR paths are relative to the Game IR document directory (`project.asset_base_dir = "."`). The Room 0 vertical slice ships `assets/` both under `output/semantic-model-v2/phase-8/assets/` and as a standalone copy under `output/semantic-model-v2/phase-8/vertical_slice/assets/`. Authoritative provenance, source banks/addresses, decoding methods, hashes and completeness are recorded in `resource_manifest.json` (root manifest uses `assets/...` paths).

No runtime capture byte is used as a resource input. The CHR-RAM image is reconstructed statically by the frozen Phase 7 room-0 scenario over ROM-resident tables/streams.

## 1. CHR-RAM image — `graphics/chr_room0.bin`

- 8,192 bytes = two NES 2bpp pattern tables, 256 tiles each (`tile_index * 16` bytes).
- Pattern table 0 (`$0000-$0FFF`): sprite tiles.
- Pattern table 1 (`$1000-$1FFF`): background and HUD tiles.
- NES 2bpp tile layout: 8 bytes plane 0, 8 bytes plane 1; pixel `(x,y)` colour = bit `7-x` of plane0 | (bit of plane1 << 1), 0..3.
- Resolved from the room-0 `new_game_transition` + `new_game` CHR operations. Byte-identical to the reference emulator CHR snapshots at frames 899 and 1149.

## 2. Tilemaps — `tilemaps/room0_*.bin`, `tilemaps/hud_*.bin`

- `*_tiles.bin`: row-major `u8` tile indices (`width * height` bytes). Room 0: 60×24 = 1,440 bytes; HUD: 32×4 = 128 bytes.
- `*_attributes.bin`: NES attribute bytes, one byte per 32×32-pixel block (4×4 tiles).
  - Room 0: 15×6 = 90 bytes, indexed `block_row * 15 + block_col`.
  - HUD: 8 bytes (attribute row 6 of the nametable; applies to the 4 HUD rows).
  - Within an attribute byte, 2 bits per 16×16 quadrant: top-left bits 0–1, top-right 2–3, bottom-left 4–5, bottom-right 6–7.
- `room0_collision.bin`: row-major `u8` solid flags (0/1), 60×24 = 1,440 bytes. Bit value = `aux[descriptor_tile >> 3] & (0x80 >> (descriptor_tile & 7))`, equivalent to `$DF48` for Room 0.

HUD runtime overlays (not stored in the static tile bytes): score digits at row 3, columns 5–8 using tiles `0xD4 + digit`; life icons at row 3, columns 23–24 using tile `0xD3` for each of the initial 2 lives.

## 3. Palettes — `palettes/*.json`

- `palette.room0_bg`: 16 NES 2C02 colour indices for `$3F00-$3F0F`. Built from room palette block variant 0 (`$B983-$B992`): backdrop `0D`, then four 3-colour groups with `0D` inserted for each palette's colour 0: `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`.
- `palette.room0_sprites`: 16 sprite palette indices (`$3F10-$3F1F`). First 8 entries (palettes 0–1) are used by player/object/key and match the original active palette: `0D 0D 10 20 0D 0D 15 26`; entries 8–15 record the static load-time palette; original active frames may alter unused palettes 2–3 via per-frame/HUD effects (documented presentation difference).
- `presentation.nes_rgb_fceux`: presentation-only 64×3 RGB mapping from `tools/fceux/palettes/FCEUX.pal`. It is not ROM-derived and never used for semantic colour verification.
- Runtime capture references (for validation only): `pal_0899.hex` etc.

## 4. Metasprite table — `sprites/player_metasprites.json`

Expanded static decode of the original `$D522` metasprite descriptor engine over table `$E383` (64 frame pointers). Format:

```json
{
  "table": "player_metasprites",
  "format": "expanded_metasprite_parts",
  "source": {"rom": "<sha256>", "bank": 15, "table_cpu": "$E383", "engine_cpu": "$D522-$D63A", "pattern_table": 0},
  "frame_count": 64,
  "frames": [
    {"index": 0, "flip": 0, "source_pointer": "$E475",
     "parts": [{"dx": -16, "dy": -19, "tile": 5, "attr": 129}, ...]}
  ]
}
```

- Each `(index, flip)` frame has signed pixel offsets `dx,dy` relative to the entity screen X/Y, an 8-bit sprite tile index (pattern table 0), and an OAM attribute byte (palette bits 0–1, priority bit 5, hflip bit 6, vflip bit 7).
- Both `flip=0` and `flip=1` expansions are stored. The expansion follows descriptor flags (negative X/Y steps, mirroring, optional offsets, compact 1×1/2×2 tile forms, pointer-based tile-count grids) exactly.
- The dedicated idle path (`anim_tile < 2`) is represented in IR by the `idle_composite` rendering rule rather than baked into this table (it composes frames `(frame>>3)&1` and `2+b5`).

## 5. Animation scripts — `sprites/animations.json`

Table `$D151` (states 0..31) with script bytes from `$D191` onward. Each state stores `source_pointer`, the raw `script` bytes up to and including the first byte with bit 7 set, and `frames` (bytes < 0x80). Runtime semantics (`$D12E`):

- byte < 0x80: tile selector = `byte & 0x3F`, flip bit = `(byte & 0x40) << 1`, advance `anim_index` when `(frame & 3) == 0`;
- byte ≥ 0x80: transition to state `byte - 0x80` via `set_animation_state` and continue reading (nested/outer loop semantics).

## 6. Lookup tables — `metadata/move_speed_table.json`

Object `{"values": [49 u8 entries], "source": {...}}`. Entry index = `accel` (`0..0x30`); values are the fractional speed bytes added/subtracted to `$D2` (1/256 px units). The integer pixel step is 2 at `accel=0x30`, 1 at other non-zero values, 0 at 0.

## 7. Decorations — `metadata/room0_decor.json`

Static world sprite derived from T13 record 9 (`$F5F3`, record hex `00640028138601f48000`): world X = `0x64`, screen Y = `0x28`, 2×2 tiles `E7,E8,E9,EA` from pattern table 0, attr 0. Layout is derived from the room object setup and validated against OAM records `$84-$90` at checkpoints. Visual decoration only; no gameplay behavior.

## 8. Audio descriptors — `audio/*.json`

- `audio.sfx_9`: original SFX request id 9, `$F98D` channel slot offset `0x0C` (noise channel, `$03A3`), instrument row index `72` (bank 8 `$9C32+72`, 8 bytes), note/duration pair `$FF12-$FF13` (`37 2F`), and reproduction status `event_exact_waveform_not_reconstructed`. The IR/runtime reproduce the exact request event (id + tick + resource); waveform synthesis is an explicit accepted limitation. The presentation adapter may play a clearly labelled approximate cue.
- `audio.music_song_11`: Room 0 song request (`$899A[0]=$0B`, request API `$EFF0`), event `music.start` at tick 0. Music waveform/scheduling inside the APU driver is not reconstructed for this slice.

## 9. Raw evidence files — `raw/*.bin`

Direct ROM slices preserved for audit/re-derivation: Room 0 map (90 B, bank 2 `$8001`), 100 descriptors (1,700 B, bank 5 `$8001`), collision aux table (32 B, bank 1 `$B9AA`), 22-byte room header (bank 1 `$9FC6`). They are not required by the runtime except via decoded assets.

## 10. Resource manifest fields

Each resource record in `resource_manifest.json` includes: `resource_id`, `type`, `source_rom_sha256`, `source_bank`, `source_cpu_address`, `source_prg_offset`, `source_file_offset`, `original_encoding`, `decoded_format`, `decoded_size_bytes`, `destination_path`, `sha256`, `decoding_method`, `evidence_refs`, `completeness`, `confidence`, optional `decoded_dimensions`/`notes`. The manifest is deterministic; re-running `tools/game_ir/extract_assets.py` reproduces every file byte-for-byte.


---

# Phase 9 resource additions (v0.9.0)

Phase 9 builds on the same extraction pipeline. Room-0 resources are reused byte-for-byte from Phase 8; Room 0x0E resources and SFX 12/15 descriptors are added under `output/semantic-model-v2/phase-9/vertical_slice/assets/`. The Phase 9 manifest schema is `rom-inspector-phase9-resource-manifest/1` with **33 resources** (20 reused Room-0 + 13 Phase 9 additions).

## 11. Room 0x0E CHR-RAM — `graphics/chr_room0e.bin`

- 8,192-byte two-pattern-table CHR-RAM image from the frozen Phase 7 static ordinary room-change reconstruction (`chr_ram_reconstruction.room_0E.bin`), SHA-256 `71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa`.
- ROM-only; equals the naturally captured CHR at frames 1590, 1699 and 1749. 352 bytes retain prior room-0 final writers on the ordinary room-change path (Phase 7 carryover analysis).
- Pattern table 0 sprites, pattern table 1 background/HUD.

## 12. Room 0x0E tilemaps — `tilemaps/room0e_*.bin`

- `room0e_tiles.bin` 312×24 tiles (7,488 B), `room0e_attributes.bin` 78×6 attributes (468 B), `room0e_collision.bin` 312×24 collision flags (7,488 B), decoded from bank-2 map `$89C1` (468 bytes) + bank-5 descriptors `$86A5` (252 records used) + bank-1 aux `$BA18`. Dimensions 2,496×192 px.
- Visible background validation uses physical nametable ring offset `$4F & 31` (2 at Room 0x0E spawn): all 768 visible tiles and 768 attribute palette entries match at stable frames 1590/1699/1749.
- Collision layer is extracted generically and retained for future movement scenarios; not exercised by the verified idle window.

## 13. Room 0x0E palettes — `palettes/bg_room0e.json`, `sprite_room0e.json`

- BG: palette block `$B9C4` variant 0 at `$B9C7-$B9D3`, expanded by `$BDD6` with universal backdrop `0D`: `0D 19 29 0D 0D 27 26 0D 0D 16 26 0D 0D 19 16 0D` (matches captured `pal_1590`).
- Sprites: fixed stream bytes `$C1D2-$C1E1`: `0D 0D 10 20 0D 0D 15 26 0D 06 16 26 0D 0D 10 23`; all 16 entries match captured `pal_1590`/`pal_1749`.

## 14. Room 0x0E metadata — `metadata/room0e_metadata.json`

Header fields, 9 T02 script entries, 5 T13 match records, collision aux table, dimensions, scroll-init derivation and T02 dispatch indices (start 54, next room 63). Room-0E per-frame T02 handlers and off-screen T13 objects are documented as unmodeled.

## 15. Additional audio event descriptors — `audio/sfx_12.json`, `audio/sfx_15.json`

- SFX 12 (`$8A5D` key pickup and `$8BC6` key/door use) and SFX 15 (`$A5B1` transition SFX) request descriptors: `$F98D` API, `$F9AE[id]` channel nibble (both zero -> fallback `$F9C3` indexed by `$03CE`), event-only reproduction. Exact sound event ticks/ids are verified; waveform synthesis remains out of scope.
- Room 0/0x0E resource manifest records source ROM SHA-256, bank/CPU/file offsets where applicable, decoding method, evidence, completeness and confidence for every resource.

## 16. Event-only API and validation

- `audio.sfx_12` / `audio.sfx_15` use `json_sfx_descriptor`; the runtime validates resource ids and emits `sound` events with exact id/tick, no waveform.
- Resource provenance was independently checked by re-running `tools/game_ir/extract_assets.py` and `tools/game_ir/extract_phase9_assets.py` into a clean directory: all 33 files and manifest records reproduce byte-for-byte.


---

# Phase 10 resource additions (v0.10.0)

Phase 10 reuses the Phase 9 extraction pipeline and appends ROM-only tables and decoded metadata under `output/semantic-model-v2/phase-10/vertical_slice/assets/`. The Phase 10 manifest schema is `rom-inspector-phase10-resource-manifest/1` with **44 resources** (33 reused from Phase 9 byte-for-byte + 11 Phase 10 additions). Every new record carries source ROM SHA-256, bank, CPU address, PRG/file offsets, decoding method, evidence references, completeness and confidence. `capture_bytes_used_as_reconstruction_input` is `false`.

## 17. T02 handler data tables

- `table.t02_handler0_oscillating` — `tables/t02_handler0_oscillating.json`, bank 1 `$8AB3` (file offset 0x4AC3), 57 × 4-byte records `[world_x_lo, world_x_hi, min_y, max_y]` (params 0..56 used by T02 entries). Read by handler 0 `$919E` as `$8AB3 + param*4`.
- `table.t02_handler2_toggle` — `tables/t02_handler2_toggle.json`, bank 1 `$8BA0`, 40 × 3-byte records `[world_x_lo, world_x_hi, screen_y]` (ends exactly at `$8C18`). Read by handler 2 `$9365`.
- `table.t02_handler3_toggle` — `tables/t02_handler3_toggle.json`, bank 1 `$8C18`, 12 × 3-byte records (ends at `$8C3C`, immediately before the `$8C3D` T13 item-use jump table). Params >= 12 used by other rooms read into the jump table and are not extracted (completeness `complete_for_params_0_11`; Room 0 uses 11, Room 0x0E uses 8/9).

## 18. Visit bitmap and song request tables

- `table.song_request_by_room` — `tables/song_request_by_room.json`, bank 0 `$899A`, 50 bytes (rooms 0..49); `$8458` reads `$899A[room_id]` at room enter; if different from `$03CF`, `$03CF = value` and `$03D0 = 120` (NMI deferred request). Room 0 → 11, Room 14 → 8.
- `table.room_visit_group` — `tables/room_visit_group.json`, fixed bank `$C200`, 256 bytes (`$C200[X]` selects the visited byte `$0712+Y`; for T02 table index `X` selects the `$0774+Y` flag byte as well). Room 0..7 → 0, 8..15 → 1, ..., 56..63 → 7.
- `table.room_visit_bit_masks` — `tables/room_visit_bit_masks.json`, fixed bank `$F918`, 8 bytes `01 02 04 08 10 20 40 80`; bit index = id & 7.
- `table.b8c5_effects` — `tables/b8c5_effect_sequence.json`, bank 0 `$B7EA`, 102 bytes = 51 two-byte `[effect_id, duration]` records terminated by effect `$FF` (record 50). Effect ids 1,2,3,5,6,7,9,10,11,12 are modelled.
- `table.b8c5_moves` — `tables/b8c5_move_offsets.json`, bank 0 `$B84F`, 32 bytes vertical step table.

## 19. Decoded metadata

- `metadata.room0e_t02_handlers` — `metadata/room0e_t02_handlers.json`: all 9 Room 0x0E T02 entries (indices 54..62) with handler kind, handler CPU, table entry values (world X, Y/min/max), flag selector byte/bit/mask (`$C200[index]`, `$F918[index&7]`), handler-0 state RAM addresses `$04E5+2k`, and evidence references.
- `metadata.room0e_t13_objects` — `metadata/room0e_t13_objects.json`: the five Room 0x0E T13 records (7, 11, 26, 52, 60) with object/slot index (4..8), world X/screen Y, bank-3 tile source pointer, tile base `$D7+4*slot`, compact RAM addresses and item-use selector byte.
- `metadata.room0_load` — `metadata/room0_load.json`: Room 0 header fields (width 15, start coord `$8080`) and the return-load configuration (14 ticks, T02 indices 0/2, stream/centering constants, queue reset).

## 20. Re-extraction

Running `extract_assets.py`, `extract_phase9_assets.py` and `extract_phase10_assets.py` with the same `--out-root` reproduces all 44 resource files, the resource manifest and its SHA-256 byte-for-byte from the ROM alone (verified in the Phase 10 quality gates; clean-temporary-directory check in `tests/game_ir/test_phase10_extraction.py`). No capture byte is read by any extractor.


---

## 21. Phase 11 resource additions (v0.11.0)

Phase 11 runs the Phase 8/9/10 extractors followed by `tools/game_ir/extract_phase11_assets.py` into the same `--out-root`. The manifest schema is `rom-inspector-phase11-resource-manifest/1`: **88 resources / 89 files** (44 inherited byte-identical + 44 Phase 11 additions), `capture_bytes_used_as_reconstruction_input: false`, deterministic re-extraction byte-identical (manifest SHA-256 `d12b61641da19528e806d5c968d3fdcdd707707da0ba9bd982002fa0c9a4fbba`).

New resource families:
- **Audio driver (bank 8)**: song channel pointer/tempo/period low/high/arp pointer tables (`table.audio_song_ch0..3_lo/hi`, `table.audio_period_low/high`, `table.audio_arp_pointers`, `table.audio_arp_sequences`, `table.audio_music_instruments`, `table.audio_sfx_instruments`, `table.audio_pattern_ptr_lo/hi`, `table.audio_pattern_region` 4,281 bytes from `$9CF8`, `table.audio_song_request`/`table.sfx_request_map`, `table.sfx_fixed_request_table`). Descriptors `metadata.audio_driver`, `audio.sfx_6`, `audio.sfx_19`; audio resource ids for songs 8/11 and SFX 9/12/15/19 already inherited from earlier phases.
- **Room 0x0D**: `tilemap.room13.tiles/attrs`, `collision.room13`, `raw.room13.header/map/descriptors/collision_aux`, `palette.room13_bg/sprites`, `metadata.room13` (presentation-only in v0.11; rendering not implemented).
- **Auxiliary script streams**: `table.aux_script_stream_room0` (`$9FDC`), `table.aux_script_stream_room0e` (`$A790`), `table.aux_script_stream_room13` (`$A75B`), plus `metadata.room_scripts` decoded dispatch/parameter metadata.
- **T02 handler-6**: `table.t02_handler6_meters` (16 × 8-byte records bank1 `$8E94`).
- **Hidden secrets**: `table.secret_rooms`, `table.secret_x_lo`, `table.secret_x_hi`, `table.secret_y` (211 bytes each; bank13 `$B3CC/$B49F/$B572/$B645`).

Every record carries source ROM SHA-256, bank, CPU address, provenance (bank-relative and file offset where applicable; descriptors/metadata carry textual source references), decoding method, payload SHA-256, completeness, confidence and evidence references.


---

## 22. Phase 12 resource additions (v0.12.0)

Phase 12 runs the Phase 8/9/10/11 extractors followed by `tools/game_ir/extract_phase12_assets.py` into the same `--out-root`. Manifest schema `rom-inspector-phase12-resource-manifest/1`: **112 resources / 113 files** (88 inherited byte-identical + 24 Phase 12 additions), `capture_bytes_used_as_reconstruction_input: false`, deterministic ROM-only re-extraction byte-identical (manifest SHA-256 `3b12571d1f5d1418ee515efc888c43ee2f52411edf6bdb16a7dd0684a414d93a`).

New resources (all with ROM SHA-256, bank, CPU address/bank-qualified expression, bank-relative PRG offset and file offset when the payload is a direct slice, decoding method, payload SHA-256 and evidence refs):
- **CHR-RAM temporal reconstructions**: `chr.room13`, `chr.room15` — 8,192-byte images replayed from ROM-only loader operations (`$DD59/$DE1C/$DEBF/$DEA2/$DF48` + room inline CHR lists) in visit order using `ChrRamTimeline`; metadata `metadata.chr_timeline_phase12` records the operation timeline. `chr.room15` SHA-256 `72c1ac4a8b37efb413401e897d947680f976d9c5d3d01e962681bd626ef8617e` matches the natural Room 0x0F capture (Scenario B entry frames 1857+). Room 0x0F CHR bytes that carry over from the source Room 0x0E phase (tiles 227-230 in Scenario A; Room 0x0E tiles 200-206 after return) are classified presentation carryover (U37).
- **Room 0x0F scene**: `tilemap.room15.tiles` (340x24), `tilemap.room15.attrs`, `collision.room15` (aux `$DF48` solidity), `raw.room15.header/map/descriptors/collision_aux`, `palette.room15_bg` (variant 0 expanded with backdrop `$0D`), `palette.room15_sprites` (fixed-bank stream `$C1D2` 16 sprite colours with bank-1 block bytes 0..2 overriding positions 13..15), `metadata.room15`, `metadata.room15_stream`.
- **Tables**: `table.t02_handler8_bouncing` (16x7 bank1 `$8D4B`), `table.t02_handler8_vectors` (24 bytes `$9AB4`), `table.script_lift_rooms` (9x6 bank0 `$9DA6`), `table.aux_script_stream_room15` (bank1 `$A8A4`), `table.b8c5_cooldown_y_offsets` (16 bytes bank0 `$B86E`), `table.secret_tile_sequence` (7 bytes fixed `$FCB6`).
- **Audio**: SFX descriptors `audio.sfx_14`, `audio.sfx_18`, `audio.sfx_3` (fixed table `$F98D`/`$F9AE`).
- **Room 0x0D rendering metadata**: `metadata.room13_rendering`; `tilemap.room13.tiles` now references `chr.room13`.

All Phase 12 functional verification is differential against natural-input MesenCE captures; capture bytes are never read by any extractor or runtime.
