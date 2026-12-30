# Architecture Additions in v0.22.0

- **Bank 11 (`_mg22_*_bank11`)**: literal port of `$9227-$93C3` player/velocity integration,
  `$8597-$8657` projectile state, `$0517/$051E/$0525/$052C` target slots with `$8AB9/$8ADD-$8BB8`
  record-driven motion, `$9189/$91E9/$8DE9/$8E65/$8F26` projectile entity slots, `$8CE0/$8D59/$8C58`
  hazards, `$84C4` fail timer/BCD `$053A-$053D`, `$83B7-$84A7` success state machine, F004 routing
  with same-tick setup tick 1 and result-specific restore delay.
- **Bank 14 (`_mg22_*_bank14`)**: init + `$9846/$9912` intro, `$8E0C` direction/steering/velocity
  branch logic fixed to ROM parity, `$92FE/$927E/$931E/$940D/$8F7B/$8FAF/$9041/$9075` collision and
  scroll, `$916F` hidden-secret scan using ROM tables `$9260/$C200/$F918`, `$936F/$9504` heal,
  `$960B` 3-LFSR ripple consumption, `$81A5/$9692` completion trigger, `$81DC` mode drain + F004.
- **Presentation**: `game_ir.presentation.fa45` standalone T11/$FA94 decoder (bounds/diagnostics,
  deterministic metadata) integrated into `PPUReplay`; `game_ir.presentation.minigame_oam`
  implements `$D51E/$D521` metasprite and `$D7BF` OAM writers with F004 composition; F004 palette
  `$DA5A/$DA92` records and bank7 continuation CHR rows added.
- **Versioning**: v0.22 schema/loader accepts `extensions.phase48_51`, preserves all earlier
  packages/schema/extension validation, adds `table.mg_bank14_low_romdata` and
  `table.mg_f004_bank7_rows`.
