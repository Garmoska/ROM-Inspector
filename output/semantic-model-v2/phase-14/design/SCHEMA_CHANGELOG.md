# Game IR Schema Changelog — v0.12.0 → v0.13.0

Canonical schema files (byte-identical):

- `src/game_ir/schema/game-ir.schema.json`
- `docs/game-ir/game-ir.schema.json`

`$id`: `https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json`
Size: 252,598 bytes; SHA-256 `59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf`
Patcher: `tools/game_ir/patch_schema_14.py` (idempotent; writes both copies identically).

All changes are additive/optional; no existing definition gained a required property, no enum
token was removed, and `additionalProperties: false` is preserved on existing definitions. The
loader keeps the v0.11/v0.12 feature gates unchanged and adds the v0.13 gate
(`extensions.phase14` + `extensions.phase12` + `extensions.phase11` + `audio.driver`; `phase13`
is optional lineage). v0.8.0–v0.12.0 documents remain accepted by the same schema and runtime.

## Top-level additions

- `reset_profiles`: optional array of `reset_profile` objects with `profile_kind` enum
  (`cold_reset`, `soft_reset`, `death_respawn`, `game_over_new_game`, `room_change`),
  `cleared_vars`, `preserved_vars`, `cleared_memory_notes`, `evidence`,
  `runtime_verified`, `runtime_evidence_refs`.

## Definition extensions

- `variable`: optional `scope` (`room` / `scene` / `global`), `persistence`
  (`session` / `room` / `reset_cleared` / `reset_preserved`), `runtime_verified`.
- `tilemap_resource`: optional `collision_rule` (`tile_group_aux_mask`), `collision_formula`,
  `aux_table_ref`, `tile_group_table_ref`, `collision_mask_table_ref`.
- `resources`: optional `metasprite_descriptors`, `item_use_handler_table`, `item_use_handlers`
  arrays with new defs `metasprite_descriptors_resource` (`format` =
  `game_ir_metasprite_descriptors_v1`, `descriptor_count`, `table_cpu`),
  `item_use_handler_table_resource` (`format` = `game_ir_t13_handler_map_v1`, `record_count`,
  `entry_count`, `handler_byte_offset`, jump-table metadata) and
  `item_use_handler_resource` (32 descriptors 0..31: `handler_index`, `handler_cpu`,
  `classification` decoded/stub/unused, `kind`, `item_records`, `required_room`/`required_rooms`,
  `execution`, optional `hitbox`/`alt_hitbox`/`guard_vars`/`set_vars`/`inc_vars`,
  `deferred_tile_updates`, `slot_scan`, `animation_slot`, `dispatch_sfx_chain`,
  `clear_display_slot`, `score_add`, `score_digit_position`, `sfx_id`, `sfx_resource`,
  `song_request`, `anim_request`, `inc_anim_index`, `evidence`, `notes`).

## New instructions (added to `instruction.oneOf`)

- `room_entry_init` — `$8782` scratch clear (`$0517-$052E` 24 vars), `$B1=$FA`, `$AE=0`, `$076F=0`.
- `camera_sync` — `$865F-$8694` 8-bit rotate-chain scroll sync (ring/map_col/fine → left/left_hi,
  carry dropped between rotate and ASL/ROL).
- `fc11_tick` — `$FC11` → bank 3 `$B8ED-$BA31` celebration popup (digit planes, 3×5 mask table,
  parity digit order, cursor +4 with wrap leaving cursor 252 per `$B9FC-$BA17`, drift/step).
- `metasprite_draw` — `$D63F-$D7BE` metasprite draw (optional world_x/camera or x_var/x_hi_var,
  descriptor index/table, mirror, cursor, optional emitted/delta result vars & event).
- `ppu_tile_update_enqueue`, `ppu_tile_queue_tick` — declarative PPU tile queue (`$9754`).
- `vblank_wait_tick` — `$CFC6-$CFDA` vblank wait / cooldown write (optional
  `enable_cooldown_write`, default false; runtime document sets false because the conditional
  `$0590=$98` write is vblank-overrun timing dependent, U8).
- `load_complete_slot_init` — `$888D-$8965` display-slot rebuild after load (queue loop without
  slot copy, compact active clear, scan loop copying active room records to slots 4..9).
- `death_respawn_tick` — `$8130/$8162` mode axis, respawn, room entry init, reset/preserve lists.
- `song_update_pending` — `$84D7-$84E6` deferred room-change song compare/update (reserved
  optional op; final v0.13.0 document applies the compare at commit like v0.12 and does not emit
  this instruction).

## Existing instruction extensions

- `instr_exit_transition_check`: `room_entry_init`, `song_pending_var` (optional; unused in final
  document), existing `short_load_var`/`nmi_skip_var`/`exit_load_var`/`audio_pause_var` retained.
- `instr_start_scene_transition` / `scene_load` / `instr_death_respawn_tick`: `room_entry_init`;
  `scene_load.skip_room_change_reset`, `scene_load.room_entry_init`.
- `instr_audio_deferred_song_tick`: optional `finalize_loading_var`, `finalize_ticks_left_var`,
  `finalize_exit_load_var` (optional NMI-on-finalize-frame guard; unused in final document).
- `instr_item_use_attempt`: `handler_table`, `use_handler_descriptors`, `record_table`,
  `door_table`, `lift_table`, `compact_vars` (320), `display_slot_vars` (50),
  `display_slot_offset_var`, `queue_a3_var`, `visited_flag_vars` (8), `lift_flag_vars` (9),
  `trigger_y_var`, `rope_record_index`, `ppu_queue_count_var`, `queue_b_vars` (4),
  `queue_timer_vars` (4), `legacy_unmatched_semantics`.
- `instr_meter_add` / `instr_meter_tick`: `dialog_mode_var`, `retry_counter_var`,
  `retry_gate_var`, `retry_gate_value`.
- `instr_t02_handlers_tick`: dialog/retry fields; `instr_t02_init_handlers.target_vars`.
- `instr_hidden_secrets_tick`: popup fields (`increment_popup`, `popup_tile_var`, `popup_x_var`,
  `popup_y_var`, `popup_step_var`, `popup_value_var`, `popup_tile_value`, `popup_x_offset`,
  `popup_y_offset`, `popup_clear_scratch_value`, `scratch_vars`, `song_request`).
- `instr_oam_player_sprites.stun_draw`: `frame_base`, `frame_shift`, `frame_mask`,
  `min_anim_state`, `screen_y_min`, `screen_y_var`, `anim_state_var`, `fall_counter_var`.
- `instr_room_scripts_tick`: `display_slot_offset_var`, `display_slot_vars`, `compact_vars`,
  `t13_dialog_guard_var`, `meter` dialog/retry extras, sub-configs `control_machine_draw`,
  `b9fa_scratch_particles` (incl. `b5_var`, `meter`), `b252_bonus_group`, `b129_bonus_group`,
  `dragon_egg_lair` (incl. `stage_masks_table`, `egg_motion_table`), refined
  `bridge_animation`/`mine_cart_trigger`/`dynamite_blast_sequence`.
- `room_script_entry.kind`: added `control_machine_draw`, `bank8_scratch_particles`,
  `bonus_entity_group_room11`, `bonus_entity_group_room2f`, `dragon_egg_lair_effect`.
- `item_use_rule` (`hitbox_room_action`): `handler_index`, `handler_cpu`, `clear_display_slot`,
  `deferred_tile_updates`, `room_guard`.
- `provenance`: `phase14_evidence_index`, `runtime_verification_summary`, `reset_profiles`.
- `unresolved_item`: `runtime_verified`; classification tokens `STATIC_ONLY`, `UNRESOLVED`,
  `INFERENCE` added alongside existing tokens.
- `byte_length` upper bound (65535) removed on the new graph/table resources (metasprite
  descriptors file is 209,966 bytes).
