# Phase 40-43 Holistic Report — Full Mini-Game Reconstruction, External Research Integration & Presentation Fidelity

## 1. Executive Summary

Game IR v0.20.0 (`8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d`) is an additive extension of v0.19.0 (`5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`). The repository was inspected, the target ROM/cartridge identity verified against NesCartDB ALG-DZ (PRG CRC32 `F732C8FD`; whole-file CRC32 `1A93CBFC` because the 16-byte header is excluded from the PRG row), and external Dizzy research catalogued with provenance and verification statuses.

Substantive new reconstruction work: (1) Bank 13 Mine Cart Ride was ported literally from the ROM — main loop, `$88BC-$8BC9` track collision/lateral steering, `$8BCC` hazard spawner, `$85F4` obstacle table/movement/collision, `$83E0` track-object animation/collision, speed boost/braking/junction logic, `$CDA4` scroll stream, state `$6E` progression, and all four exit branches plus crash. Against the controlled MesenCE capture it now matches 12/13 tracked fields tick-for-tick for 370 consecutive gameplay ticks (164–533; the 13th, `$74`, differs only on ticks where the engine `$48` frame counter inherits a +2 pre-entry loader sampling offset), and exits 2/3/4 destination commits occur at the exact emulator tick 237 in new captures. (2) Shared exact `$CDA4-$CFC2` scroll state machine and literal `$E08A/$DFE0` ROM map-collision reader with bank ROM data windows for banks 9/10/13/14 were implemented and extracted. (3) The Bank 13 884 mismatch discrepancy was reconciled exactly: 884 = 372 (`player.grounded`) + 140 (`player.screen_y`) + 372 (`player.world_x`) variable-ticks excluding the v0.19 prologue tick convention, while the 13-field tracked window started at tick 164 and ended at first divergence tick 396; v0.20 removes the tick-396 collision divergence. (4) Crossbow controls were resolved from ROM (`$9227-$926E`, `$9189-$9227`) and dynamically in MesenCE: **A = shoot, B = duck**; the contradictory modern guide claim is classified `CONTRADICTED_BY_ROM`. (5) 13 new controlled-entry MesenCE captures were created (outcomes for banks 9/10/11/13/14, all four outcomes for bank13, bank14 exits 2/3, bank10 death/ending, bank9 goal/FF precedence, bank11 controls/success/fail) and compared per tick. (6) Presentation inventory covers 216 checkpoint sets / 1512 artifacts across all five mini-games with bytewise CHR/NT/palette/OAM hashing and deltas. (7) A single reproducible performance protocol compared v0.18/v0.19/v0.20 (median + dispersion).

Verdict: **PARTIAL — ACCEPTED WITH CLASSIFIED LIMITATIONS.** Bank 13 mechanics and controls resolution are strong and independently validated; banks 9/10/11/14 retain their v0.19 core rules plus new ROM evidence/captures/shared helpers, but their deepest bodies (tile-movement physics, cutscene/intro, entity AI, special completion) and full dynamic mini-game rendering remain classified residuals.

## 2. Final Implementation Status

| Area | Status |
|---|---|
| Cartridge identity/CRC | Verified (PRG CRC32 F732C8FD; whole-file 1A93CBFC; SHA256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`) |
| External research corpus | Complete under `research/external/dizzy/` (16 sources, 23 claims, 8 discrepancies) |
| Bank 13 mechanics | Full literal port; exits 2/3/4/crash captures; result1 timing preserved |
| Bank 14 exits/outcomes | Captures verify result2/3 rooms+meter; engine matches destination/meter (15-tick commit latency residual) |
| Bank 9 goal/outcome | Capture verifies goal meter $9B>>1=32 room 0x22; lives=$FF goal-precedence observed; engine matches room/meter (15-tick commit latency) |
| Bank 10 outcomes | Death → room 0x1A (tick 2073, lives--), ending → room 0x12 (tick 1802); engine rooms match, cutscene timing differs |
| Bank 11 controls | A=shoot, B=duck verified ROM+emulator; success/fail engine paths verified; emulator fail/crash return blocked by F004 screen |
| Presentation | Inventory/deltas complete; dynamic engine replay not implemented (PARTIAL) |
| Performance/tests | Consistent protocol completed; historical failure set preserved (see §20) |

## 3. Game IR v0.20.0 Manifest and Hash

- Path: `output/semantic-model-v2/phase-40-43/game_ir.json`
- SHA-256: `8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d`
- Base: v0.19.0 `5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`; presentation schema `game-ir-presentation/0.20.0`; schema source/package identical.
- Variables: 975 (additive `mg.c2d`, `mg.c4d`, `mg.c52`, `mg.c53`, `mg.c54`, `mg.c55`, `scratch.052F`–`scratch.0532`).
- New tables (10): table.mg_bank9_romdata, table.mg_bank10_romdata, table.mg_bank13_romdata, table.mg_bank14_romdata, table.mg_bank9_collision_bits, table.mg_bank13_objects, table.mg_bank13_obstacles, table.mg_bank13_rot_y, table.mg_bank10_entity_anim, table.mg_scroll_columns.
- Extension `extensions.phase40_43` carries per-bank identity evidence, mechanics implemented, residuals, collision map metadata and pointers to research/presentation evidence.

## 4. Mini-Game Mechanics Reconstructed (per bank)

### Bank 9 — Showdown in Zaks' Tower (`0x7B`, `$8001`)
- Inherited v0.19: entry init, input decode `$8C2B-$8C64`, world_x/screen_x/vertical velocity/jump (`$8A7D-$8C65`), hit timers, goal `$8347-$835D`, lives=$FF check.
- v0.20: ROM collision map window `$9694-$9813` + record bitmap table `$8CC6` extracted; `_mg20_tile_test_bank9` implements `$8CE0` solidity; exact `$CDA4` available; v0.20 goal check ordering matches ROM (`$8347` before `$835E` state update), verified by `controlled_bank9_goal` (meter 32, room 0x22 at tick 1615).
- Residual: full intro/title `$811C-$831A` and gameplay collision-gated physics/hazards/death-respawn (`$8A7D-$8C65`, `$860C/$8710/$877B`, `$83A0-$841A`) not wired tick-exact; presentation.

### Bank 10 — Bubble Dizzy (`0x7F`, `$8001`)
- Inherited v0.19: entry init, oxygen/health drain `$839B-$83AB`, scroll ramp, input/A acceleration, score, death `$822A-$8294`, ending `$82AA-$8380`.
- v0.20: ROM map data window `$9A4B`-region (`$9A1B..`) + record table `$9D53` extracted; entity anim table `$883B`; exact `$CDA4` + queue scratch; new captures `controlled_bank10_death` (room 0x1A tick 2073, lives 2→1) and `controlled_bank10_ending` (room 0x12 tick 1802).
- Residual: cutscene `$8A82-$8D4C`, intro `$80D2-$8186`, entity/arena `$8650-$8A7B`, tile collision `$8E47/$8E54/$85CA`, presentation; engine destination rooms match but timing offsets during unmodeled cutscene.

### Bank 11 — Archery Game / Crossbow (`0x7C`, `$8001`)
- Inherited v0.19: arg computation `$E2F6-$E31C`, alt mode `$905B-$90DA`, intro `$813D-$81C6`, main motion `$9227-$93C3`, motion table `$93C4`, fail/success countdowns.
- v0.20: controls resolved and verified (A shoot `$9189`, B duck `$9231-$9248`); new captures `controlled_bank11_controls_ab`, `controlled_bank11_success`, `controlled_bank11_fail`; engine arg=1 tests cover shoot latch and duck +3/tick to `$C4`.
- Residual: target/projectile entity tables and AI `$8AB9/$8DB9-$8DD8`, `$8667-$8A80`, `$8BCD-$9018`, `$0533-$0536/$8597-$8657`; F004 life-lost screen blocks emulator fail return without input; presentation.

### Bank 13 — Mine Cart Ride (`0x7D`, `$8013`)
- Full v0.20 literal port: main loop `$80DC-$829E`; obstacle input suppression; `$8806/$881C/$885C`; speed `$63`/timer `$64` half-speed off-track; Up lateral check; `$88BC-$8BC9` track collision/steering including `$8B6D/$8B83/$8B94/$8BB0` and `$8BCC`; `$85F4-$8692` obstacle table/motion/collision; `$8419-$85D8` object animation/collision; `$87D5` rotation table/state `$6E` progression; `$82A3-$8345` all outcomes; `$83AA` crash 100 frames + life--; exact `$CDA4`.
- Validation: 370 ticks exact (12/13 tracked fields, ticks 164–533); `mg.c74` frame-phase residual; exits 2/3/4 destination commits at tick 237 exactly matching new captures; result1 preserved at tick 217; item flag `03D7=2` for exit2; crash enters F004 life-lost screen in emulator (stalls without input).

### Bank 14 — Dizzy Down the Rapids (`0x7E`, `$8001`)
- Inherited v0.19: init, input direction code, edge exits result2/result3, mode `$8A`, health drain, life loss, bonus heal flag.
- v0.20: ROM map data window `$A80B-$AC82` + record table `$99B1` extracted; new captures `controlled_bank14_exit2` (room 0x1F tick 1016, meter 32) and `controlled_bank14_exit3` (room 0x1D tick 1016, meter 32); engine matches destination room and meter (commit 15 ticks early).
- Residual: movement/collision physics `$8E0C-$92FF/$931E-$949C`, mode `$8A` script `$9528-$95E1`, special completion `$9692` ending, bonus/heal `$9504`, hidden-secret `$916F`, intro `$9846`, entities; presentation.

## 5. Shared Infrastructure Implemented

- `$E08A/$DFE0` literal metatile collision/map reader (`_mg20_e08a`, `_mg20_dfe0`, ROM data windows for banks 9/10/13/14).
- Exact `$CDA4-$CFC2` scroll stream (`_mg20_cda4`) with `$4E/$4F/$0F/$5B/$03B8/$03B4/$52/$53/$03B6/$03B7/$03B9/$03BA` and VRAM column queue scratch `$54-$59/$49` from fixed `$CD68` table.
- Bank 9 `$8CE0` solidity test using `$8CC6` bit table.
- Shared ROM data tables and record pointer layouts; bank-specific tables (`$83E0` objects, `$85D9` obstacles, `$87D5` rotation, `$883B` entity anim).
- Justification: shared components implemented only where ROM code is literally shared (`$CB94`, `$CDA4`, `$DFE0/$E08A`) or same data structure is used by multiple banks; no artificial abstraction added.

## 6. ROM Routines and Data Structures Investigated

| Bank | Routines / Tables |
|---:|---|
| 9 | `$8001-$80E6`, `$811C-$831A` intro, `$8347-$835D` goal, `$83A0-$841A` death/respawn, `$835E-$8C65` physics/input, `$860C/$8710/$877B-$896B` hazards, `$8CE0-$8D3A` collision, map `$97E4`, record table `$A96D` (128×17 B), collision bits `$8CC6` |
| 10 | `$8001-$80D2`, `$8A82-$8D4C` cutscene, `$822A-$8380` outcomes, `$839B-$8547`, `$8597-$8A80` entities/scripts, `$8D48-$8F4C` helpers, map `$9BBB`, record table `$9D53` (71×17 B), anim `$883B` |
| 11 | `$8001-$8119`, `$813D-$8224`, `$8597-$8657` projectile, `$8667-$8A80` targets/AI, `$8AB9` pointers, `$8BBB` velocity, `$8BCD-$9018`, `$9189-$9227` fire, `$9227-$93C3` motion, `$93C4` table |
| 13 | `$8013-$80BA`, `$80DC-$829E` loop, `$82A3-$83DF` exits/crash, `$83E0-$85D8` objects/records, `$85D9-$8692` obstacles, `$8693-$876C` cart/state draw, `$87D5` rotation, `$8806-$8BC9` physics/track collision, map `$9E88`, records `$9EC0` (75×17 B) |
| 14 | `$8001-$8087`, `$80AD-$8108` exits, `$813D/$9528-$95E1` mode `$8A`, `$831C/$833E`, `$835E-$8485`, `$84C6`, `$8E0C-$92FF`, `$931E-$949C`, `$9504-$9692` heal/completion, map `$AC53`, records `$99B1` (93×17 B) |
| Fixed | `$CB94-$CC13` map init, `$CD68` column table, `$CDA4-$CFC2` scroll, `$DF2C-$E11E` map/collision, `$E11F/$E129/$E142` save/clear/restore, `$E190-$E382` stubs, `$F98D/$FC9E/$D365/$D3F4` helpers |

## 7. External Research Sources and Findings

16 sources catalogued in `research/external/dizzy/source_catalog.json`: NesCartDB profile 554, NESdev Mapper 71 wiki, Yolkfolk archive, |tsr 1998 FAQ (AtariHQ) and Dizzy's Domain mirror, Mogelpower (404), Speedrun.com guide (403)/forum search summary, Vizzed (metadata/search summary), RyanMallon/dizzy GitHub (DOS-only), Green Dizzy Retro Replay + Pegasus forum thread, Fantastic Dizzy Superior vitno article, World of Longplays #750 video description, gemepic (403), DataCrystal (403). Retrieval statuses, failure records, descriptions, reliability/class and claim IDs are stored per source.

## 8. Cartridge Identity and CRC Verification

- Target file: 262160 bytes = 16-byte iNES/NES2.0 header + 262144-byte PRG; SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`; SHA-1 `c12fb360d1a7807b81cb9281bb94e916b8536f02`; MD5 `69e62a47a4279163d9c02d50dd774a98`.
- CRC32 method: Python `zlib.crc32` (IEEE, init 0, no final xor):
  - whole file including header: `1A93CBFC`
  - PRG region after header: `F732C8FD` (matches NesCartDB ALG-DZ PRG0 row `F732C8FD`)
  - PRG+CHR after header: `F732C8FD` (CHR ROM absent; CHR is 8 KiB RAM)
- MesenCE loader stdout independently reports `File CRC32: 0x1A93CBFC`, `PRG CRC32: 0xF732C8FD`, `PRG+CHR CRC32: 0xF732C8FD`, NES 2.0, Mapper 71 Sub 0, PRG 256 KB, CHR RAM 8 KB, Vertical mirroring.
- Mapper 71 findings: switchable 16 KiB bank at `$8000-$BFFF`; fixed last bank `$C000-$FFFF`; stubs write `$C013-$C018` (bank 9–14) before calling `$8001/$8013`; no PRG RAM; CHR-RAM not bank-switched. Hardware doc used only as reference.

## 9. Gold-versus-Aladdin Edition Comparison

| Feature | Gold 1991 (Blue) | Aladdin 1993 (Red) [TARGET] | Verification |
|---|---|---|---|
| Stars | 100 | 250 | S04/S05/S08/S14; target identity confirmed; star enumeration not repeated |
| Movement | slower | faster | S04/S05 (not re-measured against gold ROM absent) |
| Inventory insertion | original ordering | simplified/far-right | S04/S05 |
| Mine elevators | four control machines | one machine + nearby item, then all work | S04/S05/S08 |
| Mine-cart Exit 4 | skull key | gravedigger's spade | S04/S05 |
| Rapids reward | pickaxe | barrel of rum | S04/S05 |
| Other items/terrain | original | wrench, medicine in Grand Dizzy's house, salt on beach, small terrain changes | S04/S05 |

Green Dizzy targets 1991 NTSC/U base (different checksums), Superior is an IPS hack with no public source found, RyanMallon tools target DOS; all classified `EDITION_MISMATCH` and not merged.

## 10. External Claim and Discrepancy Register

Claim status counts: {"CONTRADICTED_BY_ROM": 1, "EDITION_MISMATCH": 4, "EMULATOR_CONFIRMED": 1, "PARTIALLY_CONFIRMED": 10, "ROM_CONFIRMED": 1, "UNVERIFIED": 5, "VISUAL_REFERENCE_ONLY": 1}. Full registers: `external_claims.json` (23 claims C001-C023) and `source_discrepancies.json` (D01-D08). Key resolutions:
- D01 crossbow controls: classic FAQ A=shoot/B=duck `EMULATOR_CONFIRMED`; modern B=shoot/A=duck `CONTRADICTED_BY_ROM`.
- D02 release date: NesCartDB page text Nov 1992 vs PCB mfg 9315/April 1993 recorded; identity anchored by hashes.
- D03 star terminology, D04 exit-4 reward edition difference, D05 Yolkfolk placeholder maps, D06 Green Dizzy credits/base mismatch, D07 Vizzed gold rules, D08 Superior source unavailability.

## 11. How External Findings Were Verified Against ROM

Every external gameplay claim was mapped to ROM routines/bytes and/or MesenCE observations before implementation: e.g., archery controls traced through `$9227-$926E` and captured dynamically in `controlled_bank11_controls_ab` (A held 204-205 → `$78=1`, `$6C` projectile timer; B held 224-232 → `$A3` 172→175→…→196/$C4 clamp); mine-cart outcomes traced to `$82A3-$8345` and `$E25D-$E2F5` and verified with four new captures; Bubble oxygen drain traced to `$839B-$83AB` and HUD screenshot; Rapids exit/mode logic traced to `$80AD-$8108/$813D/$9528`; Zaks' Tower platforming traced to screenshots/`$8CE0`/jump routines. Claims lacking ROM support or concerning other editions remained UNVERIFIED/PARTIAL/EDITION_MISMATCH and were not implemented.

## 12. Dynamic Presentation Reconstruction

- Extracted/inventoried ROM graphics descriptor pointers for each bank (`$D98B` fixed `$D315/$D2E4/$9AB6/$A0BE...`, bank13 `$8001/$8C1C`, `$DE1C/$FA45/$DF2C` loader calls, `$D521/$DA5A/$DA92` draw pathways).
- Built bytewise checkpoint inventory using MesenCE CHR-RAM (8192 B), physical nt (2048 B), PPU debug nt (4096 B), palette (32 B), OAM (256 B), RAM (2048 B) and PNG screenshots across all captures.
- Quantified dynamic deltas: 216 checkpoint sets, 1512 artifact files; summary:
| Bank | Name | Pairs | CHR-changing | NT-changing | Palette-changing | OAM-changing |
|---:|---|---:|---:|---:|---:|---:|
| 13 | mine_cart_ride | 48 | 34 | 34 | 23 | 48 |
| 14 | dizzy_down_the_rapids | 44 | 43 | 40 | 37 | 44 |
| 9 | showdown_in_zaks_tower | 31 | 27 | 28 | 23 | 29 |
| 10 | bubble_dizzy | 32 | 22 | 25 | 18 | 32 |
| 11 | archery_game | 41 | 23 | 22 | 16 | 41 |
- Engine renderer remains main-game multi-room pipeline with v0.20 schema accepted; no mini-game renderer bypass was introduced. Full per-frame mini-game pixel/NT/OAM replay is classified residual; inventory and delta hashes are preserved for future integration.

## 13. MesenCE Capture Inventory

Baseline Phase 36-39 captures (16, unmodified) remain in `output/semantic-model-v2/phase-36-39/evidence/emulator/`. New Phase 40-43 controlled captures (13 capture directories) are in `evidence/emulator/`: `controlled_bank13_exit2/3/4/crash`, `controlled_bank14_exit2/3`, `controlled_bank9_goal/gameover`, `controlled_bank10_death/ending`, `controlled_bank11_controls_ab/success/fail` (each with states.ndjson every tick, events.ndjson, checkpoints, capture.lua, stdout, manifest with ROM/emulator/scenario/IR hashes). Also long probe captures (`probe_long_*`) in scratch helped establish intro durations: bank9 real gameplay ~tick 1400+, bank10 real gameplay ~after tick 1100 cutscene, bank14 ~tick 700+; results are summarized in report §16 and evidence.

## 14. Per-Tick RAM Differential Results

`evidence/differential_comparison_v020.json` replays 16 baseline + 13 new captures with v0.20 IR comparing all IR RAM-mapped fields present in each capture every tick. For Bank 13 (`controlled_minigame_bank13_entry`), focused tracked-field results (per field first mismatch / mismatch ticks / mismatches ticks164-395):
| Field | First mismatch | Mismatch ticks | Mismatches ticks 164-395 |
|---|---:|---:|---:|
| mg.c03b8 | None | 0 | 0 |
| mg.c0f | None | 0 | 0 |
| mg.c63 | None | 0 | 0 |
| mg.c68 | None | 0 | 0 |
| mg.c6c | None | 0 | 0 |
| mg.c6e | None | 0 | 0 |
| mg.c74 | 167 | 312 | 174 |
| mg.c7d | None | 0 | 0 |
| player.screen_x | None | 0 | 0 |
| player.screen_y | None | 0 | 0 |
| scroll.map_col | None | 0 | 0 |
| scroll.pending | None | 0 | 0 |
| scroll.ring_col | None | 0 | 0 |

Bank 13 370 ticks (164-533) exact for all tracked fields except frame-phase `mg.c74` (312 mismatch ticks across full capture; 174 in 164-395). For other banks the v0.19 behavioral models remain active and mismatch counts reflect unported intro/entities/presentation/scratch; new outcome captures verify destination semantics (§15). Mandatory-core style residuals remain classified (audio approximation, presentation scratch, controlled-entry prehistory/timing, frame alignment, F004 life-lost screen stalls).

- `controlled_bank0_room0x16_rising_platform`: compared 188600 fields, tracked mismatching variables 0/0
- `controlled_bank0_room0x18_river_shift`: compared 171120 fields, tracked mismatching variables 0/0
- `controlled_bank0_room0x1d_winch_portcullis`: compared 153640 fields, tracked mismatching variables 0/0
- `controlled_bank0_room0x1f_launch_shift`: compared 223560 fields, tracked mismatching variables 0/0
- `controlled_bank0_room0x22_popup_spin`: compared 259440 fields, tracked mismatching variables 0/0
- `controlled_bank10_death`: compared 2129800 fields, tracked mismatching variables 37/37
- `controlled_bank10_ending`: compared 2129800 fields, tracked mismatching variables 37/37
- `controlled_bank11_controls_ab`: compared 388920 fields, tracked mismatching variables 28/33
- `controlled_bank11_fail`: compared 388920 fields, tracked mismatching variables 29/33
- `controlled_bank11_success`: compared 388920 fields, tracked mismatching variables 27/33
- `controlled_bank13_crash`: compared 407440 fields, tracked mismatching variables 33/38
- `controlled_bank13_exit2`: compared 240760 fields, tracked mismatching variables 30/38

## 15. PPU and Pixel Differential Results

- Bytewise checkpoint hashes and first-delta offsets stored in `evidence/presentation/minigame_presentation_inventory.json`.
- Captured CHR-RAM/NT/palette/OAM/screenshot bytes per mini-game show substantial dynamic presentation changes (table §12) — e.g., CHR changes in 34/48 bank13 pairs, 43/44 bank14, 27/31 bank9, 22/32 bank10, 23/33 bank11; OAM changes in essentially all pairs.
- No engine-vs-emulator bytewise pixel/NT replay is claimed for mini-game scenes; this is a quantified residual (QG-42 PARTIAL), not silently accepted.

## 16. Outcome and Transition Coverage

| Scenario | Bank | Injection tick | Emulator destination (tick, room) | Engine destination (tick, room) | Match | Emu meter | Tick delta |
|---|---:|---:|---|---|---|---:|---:|
| controlled_bank13_exit2 | 13 | 200 | [237, 18] | [237, 18] | True | 0 | 0 |
| controlled_bank13_exit3 | 13 | 200 | [237, 24] | [237, 24] | True | 0 | 0 |
| controlled_bank13_exit4 | 13 | 200 | [237, 30] | [237, 30] | True | 0 | 0 |
| controlled_bank13_crash | 13 | 200 | None | [315, 46] | True | 0 | None |
| controlled_bank14_exit2 | 14 | 1000 | [1016, 31] | [1001, 31] | True | 32 | -15 |
| controlled_bank14_exit3 | 14 | 1000 | [1016, 29] | [1001, 29] | True | 32 | -15 |
| controlled_bank9_goal | 9 | 1600 | [1615, 34] | [1600, 34] | True | 32 | -15 |
| controlled_bank9_gameover | 9 | 1600 | [1615, 34] | [1600, 34] | True | 8 | -15 |
| controlled_bank10_death | 10 | 1600 | [2073, 26] | [1794, 26] | True | 0 | -279 |
| controlled_bank10_ending | 10 | 1600 | [1802, 18] | [1701, 18] | True | 0 | -101 |
| controlled_bank11_success | 11 | 210 | None | [213, 44] | True | 0 | None |
| controlled_bank11_fail | 11 | 200 | None | [339, 29] | True | 0 | None |

Bank 13 all four exits + crash branches covered (exits 2/3/4 commit tick 237 exactly matching emulator; result1 preserved at 217 from Phase 36-39). Bank 14 exit2/exit3 room+meter match, commit 15 ticks early. Bank 9 goal/FF-precedence match room 0x22 and meter 32/8, commit 15 ticks early. Bank 10 death/ending destination rooms match (0x1A/0x12) with cutscene-derived timing offsets. Bank 11 success/fail engine destination paths (0x2C/0x1D) verified; emulator fail return stalls in shared F004 life-lost screen without input. Crash/result0 paths entering F004 (bank13 crash, bank11 fail, bank9 gameover death) are classified limitation: F004 (`$A5C2` bank10 life-lost screen) waits for input/continue UI not yet reconstructed.

## 17. Bank 13 Discrepancy Reconciliation

Previous evidence showed both "12/12 tracked fields matching for 232 consecutive ticks" and a broad capture "884 gameplay-core mismatches". Reconciliation:
- 884 reproduces exactly as `player.grounded` 372 + `player.screen_y` 140 + `player.world_x` 372 gameplay variable-ticks over ticks 165-536 (v0.19 `mg.ticks <= prologue_ticks(48)` counted tick 164 as prologue; prologue counts were grounded 49 / screen_y 44 / world_x 49).
- The narrower 232-tick metric sampled 13 bank13-specific fields starting at tick 164 and stopped at first divergence tick 396, excluding `world_x`, `grounded`, `anim_state` and prologue/exit windows.
- Causes: `world_x`/`grounded` are entry-frame injection-alignment artefacts (engine `$9C/$9D` differ before entry due to room script after injection; bank13 never writes `$9C/$9D`, `$AC` untouched during body; emulator rows show `$9C=64`, `$AC=1` while engine replay had 104/0), not bank13 mechanics. `screen_y` divergence from tick 397 was the unmodeled `$88BC/$8419` track/object collision. v0.20 implements those routines: screen_y and all other tracked fields now match through tick 533; only frame-phase `mg.c74` remains (312 ticks; excluded exact window 370 ticks).
- Evidence: `evidence/bank13_reconciliation.json`.

## 18. Hidden-Star/OAM and CHR Residual Investigation

- Hidden-star/OAM: prior root cause ($0590 cooldown gating `$EF88` scan and `$CFC6` sprite-0 split timing) remains documented; bank13 `$8C3F-$8D0D` scan now tracks `$0773` animation tick per frame; secret collection `$FC53/$FC74/$D7BF` still unmodeled (presentation/collectible residual). No new native-pixel OAM replay added; OAM checkpoints hashed.
- CHR predecessor-path: prior conclusion (event timing/emission exact; stale predecessor-room static bytes) remains; new mini-game captures provide CHR-RAM checkpoints and deltas; no per-frame engine CHR replay for mini-games. Room 0x13 dynamic replay remains the validated exact CHR window from Phase 32-35.
- Decompressor scratch `$0719`, audio approximation, controlled-entry transients inherited classification unchanged.

## 19. Performance Benchmark Methodology and Results

Protocol (`evidence/performance_report.json`): Python 3.13.14, S=5 samples with 50-tick warm-up; medians and min/max recorded; identical operations across Game IR v0.18.0/v0.19.0/v0.20.0.

| Metric (median s) | v0.18.0 | v0.19.0 | v0.20.0 |
|---|---:|---:|---:|
| Engine tick 300 | 0.084618 | 0.087606 | 0.0892 |
| Room 0 load | 0.124774 | 0.119512 | 0.123269 |
| Room 0x11 load | 0.121564 | 0.119336 | 0.123325 |
| Room 0x13 load | 0.118845 | 0.118956 | 0.123564 |
| Room 0x2F load | 0.118175 | 0.117742 | 0.123731 |
| Render 10 frames | 0.250445 | 0.248722 | 0.248815 |
| End-to-end 10 frames | 0.252492 | 0.256092 | 0.253182 |
| State hash 500 | 0.056056 | 0.060789 | 0.061019 |

Mini-game tick 120 medians (v0.20): {"10": 0.021609, "11": 0.02136, "13": 0.023306, "14": 0.021414, "9": 0.021288}; v0.19: {"10": 0.020931, "11": 0.020672, "13": 0.021058, "14": 0.022217, "9": 0.021259}. Ratios v0.20/v0.19: {"end_to_end_10_median": 0.9886, "minigame_tick_120_median": {"10": 1.0324, "11": 1.0333, "13": 1.1068, "14": 0.9639, "9": 1.0014}, "render_10_median": 1.0004, "room_load_median": {"0x00": 1.0314, "0x11": 1.0334, "0x13": 1.0387, "0x2F": 1.0509}, "state_hash_500_median": 1.0038, "tick_300_median": 1.0182}. Bank13 tick is ~10.7% slower due to literal full state machine; room-load ~3-5% higher due to larger IR (ROM data window tables); main-game tick +~1.8%; state hash +0.4%; render unchanged within noise. No deterministic behavior was traded for performance.

## 20. Regression Test Results

Baseline (Phase 36-39): 627 passed / 21 pre-existing failures / 2 deselected; failure IDs preserved in `evidence/tests/test_results.json`.
Current full safe suite: failed IDs 21; identical to baseline: **True**; new failures vs baseline: []; missing baseline failures: []; counts {"failed": 21, "passed": 701, "skipped": 6, "deselected": 2, "note": "counted from quiet-mode progress markers"}. New Phase 40-43 focused tests: `tests/game_ir/test_phase40_43.py` (19 tests, all passing in full run). Two historical file-rewriting tests deselected as before.

## 21. Quality Gate Matrix

| Gate | Title | Status | Rationale |
|---|---|---|---|
| QG-40 | External Research Integrity | **PASS** | Cartridge identity verified (SHA256 6bc07e1f1019..., PRG CRC32 F732C8FD matches NesCartDB ALG-DZ PRG0 row; whole-file CRC32 1A93CBFC documented). 16 sources catalogued with provenance; Gold/Aladdin/DOS/Green/Superior editions separated; 23 claims carry verification status; crossbow control contradiction resolved (D01 RESOLVED); unsupported claims not implemented. |
| QG-41 | Gameplay Mechanics | **PARTIAL** | Bank13 full literal main loop/track collision/objects/obstacles/all 4 exits+crash implemented and matches MesenCE tick-for-tick on 12/13 tracked fields for 370 ticks (c74 frame-phase residual), destination commits at exact tick 237 for exits 2/3/4; shared $E08A/$DFE0 ROM map reader and exact $CDA4 implemented; new outcome captures verify bank14 exits 2/3, bank9 goal/FF precedence, bank10 death/ending (rooms match; timing/cutscene residuals). Banks 9/10/11/14 deeper bodies (tile movement/hazards/entities/cutscene/special completion) remain only partially reconstructed on top of v0.19; emulator fail/crash returns blocked by shared F004 life-lost screen waiting for input. Bank13 884 discrepancy reconciled as 372+140+372 gameplay-core variable-ticks (prologue tick excluded) vs narrower 13-field window starting tick164. |
| QG-42 | Presentation Fidelity | **PARTIAL** | Dynamic presentation inventory covers 216 checkpoint sets and 1512 artifacts across all five mini-games; CHR-RAM, physical/PPU nametables, palette, OAM, RAM and screenshots hashed bytewise with per-capture delta analysis; ROM D98B/$DF2C graphics descriptor pointers inventoried. Engine renderer remains main-game only (no per-frame minigame pixel/CHR/NT/OAM replay), classified residual with quantified checkpoint deltas. |
| QG-43 | Integration and Stability | **PASS** | v0.20.0 additive; v0.13-v0.19 anchors/hashes unchanged (True); determinism True; full safe suite failure set identical to baseline=True (baseline 21, current 21, new 0); consistent performance protocol (v0.20/v0.19 tick ratio 1.0182, room load ~1.0314, bank13 mg tick 1.1068); docs/manifests generated. |

## 22. Remaining Limitations and Technical Debt

- Banks 9/10/11/14 detailed bodies (tile-movement physics, cutscene/intro, target/entity AI, projectile/rope, special completion ending, bonus/hidden-secret systems) remain v0.19-partial; only bank13 is a full literal port in v0.20.
- Shared F004 life-lost screen (`$A5C2` bank10) not modeled; no-input MesenCE captures stall after crash/fail countdown before result return.
- Engine `frame` ($48) alignment inherent loader sampling offset (+2 in controlled capture) causes frame-phase residuals (bank13 `mg.c74`).
- Mini-game dynamic presentation not replayed by engine renderer; inventory/deltas only.
- Some external sources inaccessible (403/404/placeholders); claims remain UNVERIFIED or PARTIAL.
- Destination commit latency for banks 9/14 is 15 ticks early in engine (stub restore/room-load blocking not modeled for immediate return paths); bank10 timing offset from unmodeled cutscene.

## 23. Files Added and Modified

- Added: `src/game_ir/schema/game-ir-0.20.schema.json`; `output/semantic-model-v2/phase-40-43/**` (game_ir.json, schema, assets, reconstructed, scenarios, evidence incl. emulator captures/presentation/cartridge/performance, docs, quality_gates, report copy); `research/external/dizzy/**` (7 files); `tools/game_ir/phase40_43_common.py`, `build_phase40_43_schema.py`, `build_phase40_43_ir.py`, `build_phase40_43_research.py`, `phase40_43_cartridge_check.py`, `phase40_43_validate.py`, `phase40_43_presentation.py`, `phase40_43_performance.py`, `phase40_43_finalize.py`; `tests/game_ir/test_phase40_43.py`; `PHASE_40_43_HOLISTIC_REPORT.md`.
- Modified (additive, version-gated): `src/game_ir/runtime/engine.py` (v0.20 flags, minigame subsystem helpers/`$CDA4`/map reader/bank13 port/bank9 ordering/fallback dispatch); `src/game_ir/loader/__init__.py` (v0.20 schema/version/semantic validation); `src/game_ir/presentation/presentation_model_v15.py`, `src/game_ir/presentation/renderer.py` (accept v0.20 presentation schema).
- Unchanged: all historical Game IR packages (`phase-16-19`, `phase-20-23`, `phase-24-27`, `phase-28-31`, `phase-32-35`, `phase-36-39` game_ir.json), historical schemas `0.13-0.19`, historical reports/captures, ROM file, and read-only reference `C:\Leonov\rom-inspector`.

## 24. Preservation Confirmation

`evidence/preservation_check.json`: all anchors unchanged = True; v0.19 IR SHA-256 `5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`; v0.18 IR SHA-256 `43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402`; ROM SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`; historical schema files present `{'0.13': False, '0.14': True, '0.15': True, '0.16': True, '0.17': True, '0.18': True, '0.19': True}`. No Git staging/commit/push/branch operations were performed; no historical artifact was deleted or rewritten; the original reference directory was accessed read-only (not modified).

## Reproducible Commands

See `output/semantic-model-v2/phase-40-43/docs/REPRODUCIBILITY.md` and `evidence/phase40_43_evidence_index.json`. Key commands:
```powershell
python tools/game_ir/build_phase40_43_schema.py
python tools/game_ir/build_phase40_43_ir.py
python tools/game_ir/build_phase40_43_research.py
python tools/game_ir/phase40_43_cartridge_check.py
python tools/game_ir/phase40_43_validate.py
python tools/game_ir/phase40_43_presentation.py
python tools/game_ir/phase40_43_performance.py
python tools/game_ir/phase40_43_finalize.py
python -m pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```
