# Phase 16-19 — Runtime Integration and Presentation Architecture

## Data flow
```text
PyGame KEYDOWN/KEYUP/WINDOWFOCUSLOST
        |
        v
InputAdapter (unchanged Phase 15: keyboard -> Game IR action IDs)
        |
        v
FixedStepScheduler (60 Hz accumulator, unchanged Phase 15)
        |
        v
Room0Session.step(actions) -> existing Game IR Engine.step(actions)
        |  authoritative engine.vars / engine.events / engine.tick / state_hash
        |
        +--> existing Engine gameplay semantics (unchanged; v0.14 adds only
        |       ppu_patch_queue_tick draining one deferred presentation patch/tick)
        |
        v
PresentationModel (Room0Presentation, read-only):
  - patched Room 0 background tilemap + attributes from ppu.patch_applied events
  - HUD raster tilemap (tilemap.hud_raster rows 25..28 + score/lives overlays)
  - HUD OAM overlay records (slot-0 marker + 4 inventory 2x2 groups)
  - raster presentation plan (playfield, scanline-192 transition, forced blanks,
    HUD window, HUD sprite window, sprite-0 marker)
  - presentation state snapshot / SHA-256 hash
        |
        v
Room0Renderer (v0.14 path for Room 0; legacy v0.13 path preserved byte-identical)
        |
        v
pygame Surface (nearest-neighbour scale) + debug overlay
```

## Game IR v0.14.0 additions
- Top-level `presentation` object (schema `game-ir-presentation/0.14.0`) with:
  `canvas` (FCEUX 256x224 crop PPU scanlines 8..231), `frame_counter` (`frame` + offset 4 evidence-based presentation phase), `raster` (playfield/transition/forced_blank/hud_window/hud_sprite_window/sprite0/palette_state incl. PPU write timeline), `hud` (tilemap_ref, visible rows 1..4, palette_ref, overlay_source, oam_overlay), `door_updates` (queue drain rule/op, initial pending patches 44/52, patch descriptors from bank 5 ROM data), `auxiliary_objects` (meter_bonus_room0), evidence and notes.
- New resources: `tilemap.hud_raster` (32x5; rows 24..28; attrs 16 bytes), `palette.hud_raster`, `palette.room0_sprites_nmi`; new sprite source `sprite.room0.meter_bonus` (`meter_bonus_group`).
- New behavior op `ppu_patch_queue_tick` replaces the tick's `ppu_tile_queue_tick` (one deferred entry per tick; emits `ppu.patch_applied`); gameplay variables unchanged.
- Additive v0.14 schema file `src/game_ir/schema/game-ir-0.14.schema.json`; historical `game-ir.schema.json` and docs copy remain byte-identical. Loader chooses schema by declared version; v0.13 documents continue using the historical schema.
- Engine state equivalence: all authoritative variables and state hashes equal v0.13.0 every tick in s0..s5 (only ephemeral presentation queue counters differ on ticks 576-577 by design).

## Presentation model details (all values read from IR presentation data)
- **Raster**: scanline 0..191 playfield with `palette.room0_bg` + `palette.room0_sprites_nmi` (FCEUX crop canvas rows 0..183 = PPU 8..191); scanline 192 transition row (background tile D2 palette0 colour 6 nominal x=1..7, x=0 sprite-0 pixel colour 13); forced blank 193..196 and 229..239 colour 13; HUD window PPU 197..228 (canvas 189..220) displaying tilemap rows 1..4 with `palette.hud_raster`, PPU mask/control/scroll/nametable semantics captured from bank8 `$80E7-$82A7`; HUD sprite window PPU 205..220 behind background; full palette restore at ~229.
- **HUD OAM**: `$C01A` four 2x2 groups at OAM slots 2..17 from `queue.a0..a3` (tile = `$D7 + 4*item` + layout `[0,1;2,3]`) and `queue.timer0..3` x offsets with `$C100` clamp rules slots 2-5 (`x<$54 -> $14`) and slots 14-17 (`x>=$A0 -> $14`); slot 0 marker `[BF,00,00,00]`. Records generated from authoritative current vars each render; validated against FCEUX `$0200` dumps at ticks 0/331/332/400/403/576/577/578/600.
- **Door updates**: `ppu.tile_update_enqueued` entries (patch 44 at block 13,4; patch 52 at block 13,5) are queued by the unchanged door handler and drained one per tick by `ppu_patch_queue_tick`; `ppu.patch_applied` events replace the corresponding 4x4 world tile block (columns written vertically) and 4x4-tile attribute byte. Renderer reads applied events up to current tick; FCEUX screenshots tick 576/577/578/600 match 0 pixel mismatches; FCEUX nametable snapshots align to model tick t-1 (documented capture latency).
- **Auxiliary objects**: `sprite.room0.meter_bonus` renders the `$87E4` two-sprite objects at world x 408/440 y 88 using the presentation hardware frame phase; engine `room_scripts_tick` already owns overlap/meter semantics.
- **Frame phase**: presentation evaluates original `$0048`-driven sprite animation using `presentation.frame_counter = {ir_var: frame, offset: 4}`; authoritative `frame` variable semantics unchanged.

## Known limitations
See `../discrepancy_register.md` and `../PHASE_16_19_HOLISTIC_REPORT.md` sections 16-17:
scanline 192 sprite-0 dot-phase extent (D16-01); dynamic meter HUD `$F2CD/$F328` not reachable in natural Room 0 scenario (D16-03); pre-existing v0.13 Room 0x0E loading transient `scroll.map_col`/`oam.cursor` ticks 673-684 (D17-01/02); post-transition Room 0x0E presentation out of scope (D19-01); real-window automation limitation (D19-03); APU waveforms out of scope (D19-04); 20 pre-existing historical test failures (D19-05).
