# Game IR v0.17.0 Architecture (Additive)

## Versioning & isolation

- v0.13.0 (`phase-14/vertical_slice/game_ir.json`), v0.14.0 (`phase-16-19/game_ir.json`),
  v0.15.0 (`phase-20-23/game_ir.json`) and v0.16.0 (`phase-24-27/game_ir.json`) are byte-identical
  (verified in `evidence/preservation_check.json`). Their schemas and package manifests are intact.
- v0.17.0 adds `src/game_ir/schema/game-ir-0.17.schema.json` (+ package copy) and a loader path for
  `ir_version` prefix `0.17.`. Loader error strings and gates for historical documents are retained.
- Engine remains authoritative; presentation consumes vars/events read-only; no gameplay rules were
  added to presentation code and no room-specific engine forks were created.

## Scene & presentation coverage

- 50 scenes cover rooms 0–49 exactly once. The 8 historical scenes retain their v0.16.0 fields
  (tilemap refs, handlers, world objects, script streams, load config, item rules). Additive changes
  in v0.17: exit-list records whose targets now have scenes are marked `modeled=true`; room 0x0D
  (`room_13`) gains its two ROM scripted transitions (records 6 and 14 from bank0 `$A5E1`).
- 42 new scenes (`r01..r12`, `r0f?` no: `r10`,`r12`-… exact ids in `audit/room_grouping.json`)
  are generated deterministically from ROM extraction:
  - load metadata: width blocks, start coord, T02 table start/end index, 14-tick ordinary room
    change, 32-column streaming/centering config, T02 init handler list;
  - T02 handlers: modeled kinds (`overlap_toggle_object`, `oscillating_meter_object`,
    `moving_meter_platform`, `bouncing_meter_object`, `oscillating_bonus_object`,
    `wandering_hazard_object`, `horizontal_moving_platform`, `visited_bonus_pickup`) with state
    variables allocated sequentially from `$04E5` using the ROM stride map plus explicit
    `unmodeled_t02_handler` records for handlers 1/4/7/11;
  - world objects for every T13 record (object_index = 4 + slot, CHR tiles `0xD7+4*slot`);
  - room script streams decoded with the complete 63-entry shim table (all 50 room streams
    decode to the `$0000` terminator). Untraced gameplay handlers are declared
    `unmodeled_script_handler` with static disassembly notes; visual-only handlers
    `$9AEB/$AC6B/$981F/$AA1E/$949C` are presentation-only;
  - exit lists from the Phase 7 ROM inventory with modeled targets mapped to scenes, and
    scripted transitions from the 31-record bank0 table;
  - item-use rules are delegated to the generic `$8BC0` item-use handler dispatch already
    present in v0.14/v0.16 (`item_use_handlers` descriptors for all 32 handlers).
- 42 new presentation configs (`presentation.rooms`) with ROM-derived backdrop = palette block
  variant[0] byte0 (`$BE00–$BE65` loader evidence), block map for the `$B8A3/$B8D3` priority pass
  where the stream contains one, `chr_animation` (`decor_chr_patch` 48-byte tables) for the nine
  new rooms with `decor_animation` stream entries, and `dynamic_background` door patches for the
  six new rooms with scripted door records 1–7.

## Shared mechanisms (extension summary)

- New engine room-script kinds: `screen_y_clamp` (`$A970`, `$A983`) and `screen_y_clamp_bottom`
  (`$AA0B`), both driven by declared entry parameters.
- `region_decor_b1` constant profiles `$8795=0x88`, `$8799=0x8A`, `$87A0=0x04`.
- `decor_chr_patch` presentation configs support six entry points (`$A30D`, `$A2F9`, `$A2CC`,
  `$A2DB`, `$A2EA`, `$A308`) each with its ROM B2 base/tile table.
- Door dynamic background patches use existing `ppu_patch_queue_tick` + presentation
  `dynamic_background.patches` (no new engine code).
- T02 init state buffer extended to the full audited allocation `$04E5–$0523` (63 bytes; the
  upper bytes alias the existing `scratch.0517..` variables exactly as the original RAM does).

## Compatibility notes

- `MultiRoomPresentation.is_v016` is true for v0.16 and v0.17 (dynamic CHR overlay path);
  `is_v017` identifies v0.17. v0.15 path remains byte-identical.
- `renderer.py` selects `MultiRoomPresentation` for schema `game-ir-presentation/0.17.0`.
- `Engine._v15_additive` includes v0.17, preserving presentation event hooks.
- Unmodeled T02 handlers are skipped by `_op_t02_handlers_tick`; unmodeled stream handlers are
  ignored by `_op_room_scripts_tick` (no state/RNG/OAM side effects).
