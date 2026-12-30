# Phase 36-39 Holistic Report -- Mini-Game Reconstruction, Dynamic Runtime Differential Validation & Final Gameplay Fidelity

## 1. Executive Summary

Game IR v0.19.0 (SHA-256 `5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`) is an additive extension of v0.18.0 (`43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402`). Mini-game banks 9/10/11/13/14 were reverse-engineered from bank disassembly: entry/initialization constants, prologue timing, controller decoding, movement/velocity/scroll state rules, timers/health, outcome branches and result-return timing were reconstructed and implemented in the shared engine as `minigame_tick` state machines. A bank-13 model matches the controlled MesenCE capture on 28/28 init fields, on 12/12 tracked gameplay fields for 232 consecutive ticks, and reproduces the result-1 return to room 0x2E at exactly tick 217. 16 new controlled-entry MesenCE captures cover T02 handlers 1/4/11, five bank-0 mechanism rooms, dynamic CHR/PPU packet/patch events, item-use (room 0x11 axe), mini-game entries for all five banks, and a mini-game result return path. Across all 16 captures the bytewise RAM comparison yields 0 mandatory gameplay mismatches; all other differences are classified. Residuals were resolved or precisely explained: hidden-star cooldown root cause ($EF88 gating + $CFC6 sprite-0 split timing), OAM cursor residual linked to the same scan gating, CHR timeline status established as checkpoint/predecessor artifact with identical v0.18/v0.19 event streams. Profiling traced the v0.18 regression to per-load jsonschema validation and per-tick hashing/accessor overhead; safe optimizations reduce 1000-tick time to 0.4061 s (v0.18 0.4078 s, ratio 0.996) and room-load times to ~0.20283 s without changing hashes or historical behavior.

## 2. Final Verdict

**PARTIAL — ACCEPTED WITH CLASSIFIED LIMITATIONS.** Core requested reconstruction is implemented, additive, deterministic and validated: mini-game entry/init/core rules/result paths, expanded emulator evidence, residual root-cause resolution, and safe performance optimization. Limitations are genuine and explicit: (a) detailed mini-game subroutines (tilemap collision, enemy/object tables, prelude/intro animations, sprite/CHR presentation) remain classified residuals, so active mini-game body state diverges from ROM after the validated windows; (b) full bytewise engine-vs-emulator nametable/attribute/OAM equality beyond the validated CHR windows is not established; (c) hidden-star cooldown trigger remains a PPU raster timing limitation; (d) bank-14 result-2 dynamic trigger was blocked by the intro sequence (engine/static validation only); (e) 21 pre-existing historical test failures remain unchanged.

## 3. Baseline and Scope

- Baseline: v0.18.0 SHA-256 `43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402`.
- ROM: `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
- Previous accepted tests: 627 passed / 21 pre-existing failures / 2 deselected.
- All historical packages/schemas/reports preserved read-only; no Git staging/commit/push operations performed.

## 4. ROM Research Methodology

Direct ROM bank reads (banks 0,1,9,10,11,13,14,15), recursive-descent 6502 disassembly with the project's `rom_inspector.cpu6502` decoder, fixed-bank table extraction, targeted controlled experiments in MesenCE, every-tick probe capture for residual root-cause correlation, and engine replay differential on bytewise RAM fields. ROM SHA-256 was checked by every builder/capture/validation tool. External gameplay knowledge was not used as implementation evidence; only ROM bytes/behavior were used.

## 5. Mini-Game Bank and Entry-Point Inventory

| Bank | Name | Entry | Entry CPU | Prologue | Init match | Implemented | Unresolved |
|---:|---|---|---|---:|---|---:|---:|
| 9 | bank9_side_scrolling_action | 0x7B | $8001 | 22 | 23/23 | 7 | 5 |
| 10 | bank10_scrolling_action | 0x7F | $8001 | 41 | 21/25 | 8 | 4 |
| 11 | bank11_action_paddle | 0x7C | $8001 | 30 | 36/36 | 7 | 4 |
| 13 | bank13_mine_cart_ride | 0x7D | $8013 | 48 | 28/28 | 6 | 5 |
| 14 | bank14_exit_action | 0x7E | $8001 | 32 | 21/21 | 7 | 5 |

Relationship: five independent in-bank bodies sharing fixed-bank infrastructure ($D3BD/$D98B/$D521/$DA5A/$DA92, $CDA4 scroll stream, $D4CD NMI/audio, $FC9E RNG, $D3F4 score) and common save/restore protocol ($E129/$E11F/$E142). Bank 13 has a second entry point at $8013 ($8001 is a data/table prelude). Bank 11's entry argument A is computed by stub $E2F6-$E31C (0/1/2; arg 2 selects the alternate $905B countdown mode).

## 6. Mini-Game Mechanics Reconstruction

### Bank 9 - bank9_side_scrolling_action

Implemented mechanics (ROM evidence in parentheses):
- entry initialization constants $4B/$4C/$50/$51/$5E/$5F/player position/$9B=meter<<1 ($8001-$80E6, $8D33-$8D3A)
- controller decode $8C2B-$8C64: bit0 right, bit1 left, bit7 A; input flags B6/B7/B8/B9
- horizontal movement $8C92-$8C65: world_x += right-left, screen_x = world_x low byte
- animation request / jump start $8A7D-$8AC4: desired=(A?3:0)+(left?1:right?2:0), vel_y=$F0 on jump
- vertical velocity integration $8AE2-$8B2A and $8BEA-$8BF0 (arithmetic shifts, air_frames, $0F clamp)
- hit timer $8420-$8445 ($65 countdown, $B5/$6F)
- goal outcome $8347-$835D: map_col==$96 and screen_x<$1E -> meter=$9B>>1; game over $83D6-$83DC

Classified unresolved details:
- in-bank tilemap collision routine $8CE0 and hazard/object state machines $860C/$877B/$8710
- death/respawn block save-restore $83A0-$841A and mode $AA 0x80 sequence
- intro/title animation sequences $811C-$831A timing
- sprite drawing / CHR stream presentation ($8981/$8A56/$D521/$DA5A/$DA92)
- camera scroll stream $CDA4 updates of map_col/fine/ring columns

Result values: {"0xFFFF_game_over_ignored": "A=$FF on lives=$FF; stub 0x7B ignores result", "goal": "A=$9B>>1, stub 0x7B ignores result and commits room 0x22 (0x0416,0xB0)"}


### Bank 10 - bank10_scrolling_action

Implemented mechanics (ROM evidence in parentheses):
- entry initialization constants $4A/$49/$4B/$4C/$50/$51/$5E/$5F/$8B/$9B=$C0/player position ($8001-$80D2)
- health drain $839B-$83AB: $48&$3F in {0,$14,$28} -> $9B--
- scroll speed ramp $83AE-$83BF: pending steps toward $60 every 16 frames
- input/anim requests $83E9-$847A: right/left map to D0C8(2)/(1), idle D0C8(0); map_col>=50 gates x<0xC0/x>=0x2C
- A-button acceleration $847C-$849D: pending>=0xC8 and frame&15==0 -> pending++, latch $46
- score tick $84F0/$85CA: pending in [2,$F7] and frame&3==0 -> +1 score
- death phase $822A-$8294: screen_y -> $8F, timer $B4 -> result 0 + life decrement
- ending phase $82AA-$8380: map_col==7 and screen_x>=$B4 -> timer $65, anim/scroll script, result 1

Classified unresolved details:
- tile collision helpers $8E47/$8E54/$85CA when map_col<$32 (movement fall-through modeled without collision map)
- $CDA4 camera scroll streaming of map_col/fine
- intro sequence $80D2-$8186 and enemy/arena object scripts $8650-$8721
- sprite/CHR/palette presentation calls ($D521/$D7BF/$D8D8/$8598/$8E54/$8E5C)

Result values: {"0": "death phase completion -> stub 0x7F room 0x1A (0x0474,0x50)", "1": "ending timer completion -> stub 0x7F room 0x12 (0x0316,0x80)"}


### Bank 11 - bank11_action_paddle

Implemented mechanics (ROM evidence in parentheses):
- entry/store arg $053F and $8001-$8119 initialization constants ($A2=$98,$A3=$C4,$61=$80,$62=$D8,$0537=4,$60=$36,$053A=1,$053B=2...)
- entry argument A computed by stub 0x7C ($E2F6-$E31C: $03CA, world_x hi, queue $0597-$0599==$25)
- alternate mode arg==2 ($905B-$90DA): $60=$FF decrement; $60==$3C -> result 0
- intro phase $813D-$81C6: $60=$36 countdown, $62-=2, $A2/$A3 step to $80; A quits with result 0 when arg==0 ($8213-$8223)
- main motion $9227-$93C1: B rise (bit6, A3+=3 to $C4), idle descend to $AC, A latch $78, left/right/up/down velocity with $0C/$F4/$08/$AA clamps, friction, $93C4 acceleration table, bounce velocity reversal, positions $61/$62
- death countdown $84E5-$850E + $81DA-$81ED + $837B-$838A: $0537==8/$053E -> $0539=1, $9B path, $0539==$8C -> life dec + result 0
- success countdown cycle $841F-$84A7: $7C==0 && $79==$EC -> $7C=1; $7C grows to >=$A0; $79 decrements to $DC -> result 1

Classified unresolved details:
- object/entity tables $8AB9/$8DD9/$8DB9-$8DD8 and collision/draw routines $8667-$89A2/$8BCD-$9011
- $0533/$0535/$0536 projectile/rope state machine $8597-$8657
- prelude sequence $81C6-$8224 before main loop
- sprite/CHR/palette presentation ($D521/$D51E/$DA5A/$D98B)

Result values: {"0": "fail/alt/quit -> stub 0x7C room 0x1D (0x06F8,0x90)", "1": "success countdown -> stub 0x7C room 0x2C (0x03E0,0xA0)"}


### Bank 13 - bank13_mine_cart_ride

Implemented mechanics (ROM evidence in parentheses):
- entry/gameplay initialization $8013-$80BA ($4B=8,$4C=$FE,$50=$88,$51=$9E,$5E=$C0,$5F=$9E,$4E=$FE,$5B=$F8,$A2=$82,$A3=$80,$63=1,$6E=0...)
- exit/outcome branch selection $82A3-$8345: cols $DC-$DF & x=$82 -> 1; cols $70/$71/$72/$74 & x=$62 -> 2 (y-=5); cols $19-$1C & x=$42 -> 3; cols<$08 -> 4; otherwise crash -> 0
- exit animation timing $8345-$83A5: $87=$0C + $7F=$0A frames then STA $81 result
- crash sequence $83AA-$83DF: $7F=$64 frames, life decrement, result 0
- state $6E progression $876D-$87D4 toward $28 and fall trigger y>=$C0 -> state $28 ($811C-$812E)
- vertical drop/scroll increment $885C-$88B9: y++, pending=1, score +1 every 16 frames, boundary clamp

Classified unresolved details:
- track collision/tile-jump table $88BC-$8B4E and $8B4F-$8BC9 (track tile map at bank13 $9E88)
- track table $83E0-$8418 record loading and $8512-$85D8 track animation
- cart rendering/animation ($8693-$876C, $87D5 table, $D521 draws)
- $CDA4 camera scroll streaming of map_col/$0F/$4F
- rock/track object routines $8419-$85D8

Result values: {"0": "crash/game over -> stub 0x7D default path (room 0x1E, wx16, y29)", "1": "cols DC-DF/x=82 -> room 0x2E (1488,40) anim 3", "2": "cols 70-74/x=62 -> room 0x12 (2832,96) item.flag_03D7=2", "3": "cols 19-1C/x=42 -> room 0x18 (2028,120) accel/vel cleared", "4": "cols <08 -> stub default branch * (room 0x1E, wx16, y29, accel=30)"}

Gameplay-window validation vs MesenCE: exact run 232 ticks from first main-loop tick; per-field first mismatch: mg.c03b8:436, mg.c0f:435, mg.c63:None, mg.c68:435, mg.c6c:435, mg.c6e:396, mg.c74:284, mg.c7d:435, player.screen_x:None, player.screen_y:397, scroll.map_col:444, scroll.pending:None, scroll.ring_col:436.
Result-return validation: entry tick 116, result-1 start 176, engine destination commit tick 217, emulated destination room tick 217, final state match=True.

### Bank 14 - bank14_exit_action

Implemented mechanics (ROM evidence in parentheses):
- entry/init $8001-$8087: $A2=$10,$A3=$70,$4A=3,$4B=8,$4C=$8F,$50/$51,$5E/$5F,$49=1,$9B=meter<<1,$46=$FF,$63=0,$60=2
- input direction code $8E8D-$8ECE: right->1(+up->2), left->5(+up->4), up->3, down->0
- exit corridors $80AD-$8108: cols $36-$3B & left edge x in $0C..$EF -> result 2 with meter=min($9B>>1,$5A); cols $7E-$84 & right edge x-2 in {$F1,$F2} -> result 3 with same meter
- mode $8A start $8109-$8135 when health==$C0 and $8A==0 and $45==0
- mode $8A progression $813D/$9528-$95E1: $8A++ to $6E; $9B drains 4 on even frames in $81DC phase; $8A banded advance/decelerate $81F3-$8235
- completion/life-loss $8269-$8285: $8A==$C8 -> life--, lives==$FF -> result 0 else $8A=$64 countdown phase -> resume
- bonus/heal $9504-$9525: health +=$20 clamp $C0 when $89==0, $89=$28

Classified unresolved details:
- tile collision/movement routines $8E65-$92FF/$931E-$949C (collision map at bank14 $AC53)
- mode $8A rendering/position script $9528-$95E1 (visual component)
- special completion path $9692 (reached at map_col $8D/x $B4 conditions) and bonus objects
- hidden-secret scan/draw call $91ED ($FC53/$FC74/$D7BF)
- sprite/CHR/palette presentation

Result values: {"0": "lives exhausted in $8A completion -> stub 0x7E default room 0x13 (400,80)", "2": "left corridor exit -> room 0x1F (50,1) c5/c6=50/0", "3": "right corridor exit -> room 0x1D (20,1) c5/c6=229/255"}


## 7. ROM Evidence and Address Mapping

| Bank | Key routines / tables / constants |
|---:|---|
| 9 | $8001-$80E6 entry/init; $831D-$8420 main loop; $8420-$8445 timers; $8A7D-$8AC4 input/anim/jump; $8AE2-$8B2A physics; $8C2B-$8C65 input/horizontal; $8CE0 collision; $8D33 $9B=meter<<1; $8347-$835D goal; $83D6-$83DC game over |
| 10 | $8001-$80D2 init; $839B-$83AB health drain phases 0/$14/$28 of frame&$3F; $83AE-$83BF scroll ramp; $83E9-$847A input/movement gates; $847C-$849D A-latch; $84F0/$85CA score; $822A-$8294 death ($B4 timer, D365); $82AA-$8380 ending ($65 timer, result 1) |
| 11 | $8001-$8119 init + $053F arg; $905B-$90DA alt mode; $813D-$81C6 intro; $8213-$8223 A-quit; $9227-$93C1 full velocity/position input with $93C4 table; $81DA-$81ED/$84E5-$850E/$837B fail countdown; $841F-$84A7 success countdown |
| 13 | $8013-$80BA init/prologue; $80DC-$829E loop; $885C-$88B9 counters/scroll/score/boundary; $82A3-$8345 exit branch selection; $8345-$83A5 12+10 frame animation; $83AA-$83DF crash ($64 timer); $876D-$87D4 state progression; $E25D-$E2F5 stub |
| 14 | $8001-$8087 init; $8E8D-$8ED0 input direction $63; $80AD-$8108 edge corridors results 2/3; $8109-$8135 mode $8A start; $813D/$9528-$95E1 progress bands; $8269-$8285 life loss/result 0; $9504-$9525 bonus heal |
| Shared | fixed $D3BD/$D98B/$D521/$DA5A/$DA92 draw/CHR; $CDA4 scroll ($4E/$4F/$0F/$03B8); $D3F4 score; $FC9E RNG; $E129/$E11F/$E142 stub save/clear/restore; $E1AE-$E382 special stubs; $CFC6/$EF88 hidden-star split/cooldown |

## 8. Game IR v0.19.0 Architecture

- ir_version `0.19.0`, schema `game-ir-0.19.0.schema.json`, presentation schema `game-ir-presentation/0.19.0`.
- Variables: 965 total (v0.18: 876; additive `mg.active/entry/bank/phase/result/ticks/arg`, `mg.res_9b`, RAM-mapped minigame scratch).
- New table: `table.minigame_bank11_motion` (52 bytes, bank11 $93C4-$93F7).
- Extensions.phase36_39: 5 minigames, special_entry_minigames map, residuals, evidence_refs.
- Tick integration: `mg.active != 0` branch runs sample_input + minigame_tick; normal gameplay branch unchanged.
- Historical versions retain their schemas/loader paths/event streams; v0.19 schema adds `minigame_tick`, `minigame_scratch` flag and provenance key.

## 9. Engine and Presentation Changes

- Engine: `_op_minigame_tick`, per-bank `_mg_init_bankN`/`_mg_tick_bankN`, `_mg_start` ($E129 save/$E11F clear/$9A=1), `_mg_finish` ($E142 restore + room commit via special entry result path), `_mg_cda4_scroll`, prologue frame freeze via `system.script_mode_8e`, bank13 result timing phases (4/12/10/15 ticks), additional engine optimizations (state_hash, get/set masks, input table cache, audio state direct access).
- Presentation: unchanged read-only multi-room presentation extended to accept v0.19 schema; mini-game graphics are not implemented in the renderer (classified residual); engine emits `minigame.start/tick/result` and result events.
- Loader: v0.19 schema selection/semantic validation, validation result cache keyed by path+mtime+size.
- Input: additive `up`/`down` actions for banks 11/14 controller bits 2/3; historical input action lists unchanged.

## 10. Special-Entry Integration

All eight entries tested: 0x32, 0x33, 0x7A, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F. 0x32 rewrite, 0x33 special path and 0x7A checkpoint respawn dispatch unchanged; 0x7B-0x7F now start the reconstructed mini-game bodies and dispatch on the returned result. Every result path of 0x7B-0x7F was tested (destination room/world_x/screen_y/effects) and emits a resolved `scene.special_entry` event with `result_unresolved=0`. World integration verified: $E129 saves $9C-$A5, $E11F clears $5F-$8A plus queue timers/$F2, $E142 restores player state; inventory/score/flags persist across body (except ROM-defined death life decrement). 0x7D result 1 was dynamically captured: engine and MesenCE both commit room 0x2E at tick 217 with (1488,40); final core state matches. 0x7A bank12 screen body remains classified residual.

## 11. Dynamic Mechanism Coverage Matrix

| Mechanism | Rooms | Engine | Emulator captures | Mandatory mismatches | Gap |
|---|---|---|---|---:|---|
| t02_handler_1 | 3 | t02_handlers_tick oscillating_object_h1 | controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_t02_h11_room1b, controlled_t02_h1_room1d, controlled_t02_h4_room25 | 0 | Controlled-entry capture verifies autonomous/input update vs engine; natural occurrence covered by phase32/phase36 scenarios. |
| t02_handler_4 | 22 | t02_handlers_tick wandering_object_h4 | controlled_t02_h4_room25 | 0 | Controlled-entry capture room 0x25. |
| t02_handler_7 | 7 | t02_handlers_tick falling_object_h7 | controlled_room0x0B_h7_drag, natural_route_n1_0_to_0x2F | 0 | None for modeled behavior. |
| t02_handler_11 | 27 | t02_handlers_tick moving_object_h11 | controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_bank0_room0x22_popup_spin, controlled_t02_h11_room1b, controlled_t02_h1_room1d, controlled_t02_h4_room25 | 0 | Controlled-entry capture room 0x1B. |
| bank0_script_handlers | 50 | room_scripts_tick / _room_script_bank0 (all 49 kinds) | controlled_bank0_room0x16_rising_platform, controlled_bank0_room0x18_river_shift, controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_bank0_room0x22_popup_spin, controlled_chain_room0x13, controlled_itemuse_room0x11_axe, controlled_room0x0B_h7_drag, controlled_t02_h11_room1b, controlled_t02_h1_room1d, controlled_t02_h4_room25, natural_route_n1_0_to_0x2F | 0 | Not every room has an individual capture; mechanism coverage spans rising platform, river/state draw, winch/portcullis, launch/region shift, popup/burn/special warp, rug/overlay/CHR in room 0x13/0x1D. |
| scripted_room_transitions | 50 | scene_transition_check | controlled_bank0_room0x16_rising_platform, controlled_bank0_room0x18_river_shift, controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_bank0_room0x22_popup_spin, controlled_itemuse_room0x11_axe, controlled_minigame_bank10_entry, controlled_minigame_bank11_entry, controlled_minigame_bank13_entry, controlled_minigame_bank13_result1, controlled_minigame_bank14_entry, controlled_minigame_bank14_result2, controlled_minigame_bank9_entry, controlled_t02_h11_room1b, controlled_t02_h1_room1d, controlled_t02_h4_room25, natural_route_n1_0_to_0x2F | 0 | Routes exercised through room0->0x0E and room0x20->0x24/room0x1D->0x25 in controlled captures. |
| special_warps_bb7e | 9 | room_script special_warp_bb7e | controlled_bank0_room0x22_popup_spin | 0 | Event hook BB7E executed in room 0x22 controlled capture. |
| dynamic_chr_f9f5_cff9 | 2 | ppu.chr_write / ppu.patch_applied events + presentation room_chr_image replay | controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x22_popup_spin, controlled_chain_room0x13 | 0 | Room 0x1D capture exercises F9F5/CFF9 event stream; bytewise CHR checkpoint comparison validated for room 0x13 windows. |
| ppu_patch_queue_9754_976c | 50 | ppu_patch_queue_tick / ppu_tile_update_enqueued | controlled_bank0_room0x16_rising_platform, controlled_bank0_room0x18_river_shift, controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_bank0_room0x22_popup_spin, controlled_itemuse_room0x11_axe, controlled_minigame_bank14_result2 | 0 | Nametable/attribute bytewise comparison per checkpoint in new captures is recorded in evidence/ppu_checkpoint_hashes.json; full frame-by-frame dynamic nametable equality beyond checkpoints classified residual. |
| moving_platforms_lifts | 10 | _room_script_vertical_lift / rising_platform / spring / launch | controlled_bank0_room0x16_rising_platform, controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift | 0 | Room 0x16/0x1F captures exercise 952E/9793; vertical lift event not directly captured in new scenarios (existing static/engine tests). |
| winch_portcullis | 2 | _room_script_bank0 winch_8e75/portcullis_draw_8fef | controlled_bank0_room0x1d_winch_portcullis | 0 | Room 0x1D controlled capture exercises winch and portcullis draw hooks. |
| rug_overlay | 1 | _room_script_bank0 rug_launch_a845/overlay_bbc8 | controlled_bank0_room0x1d_winch_portcullis | 0 | Room 0x13 and 0x1D captures exercise A845/BBC8 hooks. |
| item_use_and_inventory_hud | 5 | item_use_attempt / inventory_queue_tick / item handlers | controlled_itemuse_room0x11_axe, natural_route_n1_0_to_0x2F | 0 | Room 0x11 axe record-19 use captured end-to-end (anim 16->17, deferred tiles 137/136, score +10, handler $96AA events). |
| score_bonus_and_rng | 50 | score_add / rng_step / handler RNG | controlled_minigame_bank13_result1, controlled_t02_h4_room25, natural_route_n1_0_to_0x2F | 0 | RNG state prehistory differences in controlled-entry captures classified state_mismatch_controlled_entry_prehistory. |
| minigame_entry_exit | 5 | minigame_tick / _mg_start / _mg_finish + special entry dispatch | controlled_minigame_bank10_entry, controlled_minigame_bank11_entry, controlled_minigame_bank13_entry, controlled_minigame_bank13_result1, controlled_minigame_bank14_entry, controlled_minigame_bank14_result2, controlled_minigame_bank9_entry | 0 | Mini-game detailed subroutines/visual presentation remain classified residuals per minigame definitions. |
| restart_room_reentry_dynamic_presentation | 50 | Engine.reset_profile / scene_load_step / presentation replay | controlled_bank0_room0x16_rising_platform, controlled_bank0_room0x18_river_shift, controlled_bank0_room0x1d_winch_portcullis, controlled_bank0_room0x1f_launch_shift, controlled_bank0_room0x22_popup_spin, natural_route_n1_0_to_0x2F | 0 | OAM cursor/cooldown residuals classified; deterministic replay verified. |

## 12. MesenCE Capture Inventory

16 new phase-36-39 captures (all classified `controlled_entry_direct_state_injection_NOT_natural`), plus 3 historical phase-32-35 reference captures (1 natural controller-only + 2 controlled).

| Capture | Ticks | Injections | Artifacts | Checkpoints | Manifest SHA-256 (prefix) |
|---|---:|---:|---:|---|---|
| controlled_bank0_room0x16_rising_platform | 205 | 83 | 45 | 6 | e173173f45e7d4cb |
| controlled_bank0_room0x18_river_shift | 186 | 70 | 45 | 6 | 35ca9d9902e3699e |
| controlled_bank0_room0x1d_winch_portcullis | 167 | 57 | 45 | 6 | 12de41183f03782a |
| controlled_bank0_room0x1f_launch_shift | 243 | 109 | 45 | 6 | 5b8cdf087564336d |
| controlled_bank0_room0x22_popup_spin | 282 | 140 | 45 | 6 | aa04612468e1d23b |
| controlled_itemuse_room0x11_axe | 158 | 59 | 66 | 9 | 882d1665c909f253 |
| controlled_minigame_bank10_entry | 612 | 135 | 171 | 24 | 7b879ec6d8dc9577 |
| controlled_minigame_bank11_entry | 517 | 70 | 171 | 24 | 14e604c428f9925a |
| controlled_minigame_bank13_entry | 536 | 83 | 171 | 24 | ad9ae2c760a5da4e |
| controlled_minigame_bank13_result1 | 246 | 131 | 73 | 10 | 0f682b65f0b622f1 |
| controlled_minigame_bank14_entry | 498 | 57 | 171 | 24 | 3f31f33f6a5eb44d |
| controlled_minigame_bank14_result2 | 398 | 97 | 87 | 12 | 1ed191814afcd148 |
| controlled_minigame_bank9_entry | 632 | 153 | 171 | 24 | b59ce4f99cba7f90 |
| controlled_t02_h11_room1b | 291 | 135 | 45 | 6 | 301333323dc45b3f |
| controlled_t02_h1_room1d | 177 | 57 | 45 | 6 | 363f351c94f3f93d |
| controlled_t02_h4_room25 | 197 | 74 | 45 | 6 | d901e5f0fe8e9541 |

Each capture directory contains states.ndjson (every tick sampled), events.ndjson, OAM/palette/NT/CHR checkpoint artifacts, PNG screenshots at checkpoints, capture.lua, capture_stdout.txt and capture_manifest.json. Manifests record ROM SHA-256 `6bc07e1f...`, MesenCE exe hash/command, scenario hash, IR hash, field/event address lists and artifact hashes.

## 13. Differential Validation Results

Bytewise RAM comparison over all v0.19 IR RAM-mapped fields at every captured tick (sample_stride=1).

| Scenario | Compared fields | Mandatory gameplay mismatches | Minigame prologue core | Minigame gameplay core | Transient core | Final core match |
|---|---:|---:|---:|---:|---:|---|
| controlled_bank0_room0x16_rising_platform | 187780 | 0 | 0 | 0 | 5 | True |
| controlled_bank0_room0x18_river_shift | 170376 | 0 | 0 | 0 | 6 | True |
| controlled_bank0_room0x1d_winch_portcullis | 152972 | 0 | 0 | 0 | 6 | True |
| controlled_bank0_room0x1f_launch_shift | 222588 | 0 | 0 | 0 | 6 | True |
| controlled_bank0_room0x22_popup_spin | 258312 | 0 | 0 | 0 | 8 | True |
| controlled_itemuse_room0x11_axe | 144728 | 0 | 0 | 0 | 5 | True |
| controlled_minigame_bank10_entry | 560592 | 0 | 41 | 70 | 6 | True |
| controlled_minigame_bank11_entry | 473572 | 0 | 28 | 84 | 5 | True |
| controlled_minigame_bank13_entry | 490976 | 0 | 144 | 884 | 6 | True |
| controlled_minigame_bank13_result1 | 225336 | 0 | 144 | 77 | 7 | True |
| controlled_minigame_bank14_entry | 456168 | 0 | 33 | 558 | 1 | True |
| controlled_minigame_bank14_result2 | 364568 | 0 | 33 | 1806 | 1 | True |
| controlled_minigame_bank9_entry | 578912 | 0 | 95 | 1207 | 8 | True |
| controlled_t02_h11_room1b | 266556 | 0 | 0 | 0 | 6 | True |
| controlled_t02_h1_room1d | 162132 | 0 | 0 | 0 | 6 | True |
| controlled_t02_h4_room25 | 180452 | 0 | 0 | 0 | 8 | True |

Total mandatory gameplay mismatches across all captures: **0**. Mismatch classification counts are stored per scenario in `evidence/differential_comparison.json` (audio approximation, hidden-star cooldown/anim residuals, OAM cursor, presentation scratch zero-page cells, decompressor scratch $0719, controlled-entry prehistory, capture boundary/alignment timing, controlled-entry transients that reconverge by final tick, and classified mini-game body/prologue residuals during active bodies). No mismatch was removed by reclassification.

## 14. Gameplay State Comparison

Compared variables include player world_x/screen_x/screen_y/anim_state/anim_index/vel_y/grounded/lock, room id, scene loading, scroll map/ring/fine/pending/boundary, meter, score, lives, dialog/queue state, T02 state, flags, RNG/ambient state, and all minigame scratch/state cells. Final-tick core state matches the emulator in 16/16 captures. Controlled-entry transient core mismatches occur only on injected load/input-window boundaries and reconverge; they are listed per scenario in `transient_core_mismatches`.

## 15. Nametable and Attribute Comparison

All 16 captures include physical nametable RAM (2048 B) and PPU nametable debug (4096 B) dumps at checkpoints; SHA-256 hashes for 995 OAM/palette/NT/CHR checkpoint artifacts are recorded in `evidence/ppu_checkpoint_hashes.json`. Exact engine-vs-emulator dynamic nametable replay is validated in the Phase 32-35 room 0x13 evidence (F9F5/overlay/rug patches) and event coverage (9754/976C) is present in every bank-0 capture. Full bytewise NT/attribute equality for all new captures is not claimed (classified validation coverage limitation).

## 16. CHR-RAM Comparison

- Room 0x13 controlled-chain: 3/3 checkpoint windows exact (0 differing bytes; existing reference evidence).
- New room 0x1D capture exercises dynamic CHR packet events F9F5=54 and CFF9=108; CHR-RAM dumps (8192 B) captured at 10 checkpoints.
- Engine v0.19 and v0.18 produce identical engine event streams (`evidence/engine_equivalence_v018_v019.json`: core_state_identical=True, event_stream_identical=True), confirming event emission/NMI one-frame replay order is unchanged. Static predecessor-room stale tiles remain classified.

## 17. Palette Comparison

Palette RAM (32 B) captured at every checkpoint for all 16 captures and hashed in `evidence/ppu_checkpoint_hashes.json`. Palette HUD raster behavior is unchanged from Phase 32-35 validated presentation; minigame palette/CHR presentation is not reconstructed (classified residual).

## 18. OAM and Sprite Comparison

OAM shadow (256 B) captured at every checkpoint for all captures. Sprite source/OAM composition behavior unchanged in v0.19 (engine events identical on the dynamic CHR scenario). Natural-route `oam.cursor` residual (8 sampled ticks) is root-caused to hidden-star scan gating: deltas 4/8 equal 4 x visible secrets in room 0x2E during cooldown, verified by focused test `test_hidden_star_cooldown_freeze_links_to_oam_cursor_residual`. Existing handler-7 and room-0x13 OAM checkpoints remain valid regression references.

## 19. Residual Investigation Results

- Hidden-star cooldown: `root_cause_identified_trigger_remains_ppu_raster_timing_residual`. Cooldown set events observed at ticks 5780, 6020, 6940; gating implemented via `cooldown_var`; trigger is PPU sprite-0 split raster timing (documented, not synthesized).
- OAM cursor: `root_cause_linked_to_hidden_star_cooldown_scan_gating`; mismatch ticks: 6140, 6160, 6980, 7000, 7020, 7040, 7060, 7080.
- CHR timeline: `checkpoint_alignment_validated_dynamic_windows_exact_static_predecessor_classified`.
- Shared decompressor scratch $0719: `root_cause_identified_classified`.
- Audio: `existing_classified_approximation_isolated`.
- Controlled-entry transients: `explained_load_phase_offsets`.

## 20. Performance Benchmark and Profiling

| Metric | v0.17.0 | v0.18.0 | v0.19.0 |
|---|---:|---:|---:|
| 1000-tick engine (s) | 0.4562 | 0.4078 | 0.4061 |
| Room 0 load (s) | 0.20617 | 0.20481 | 0.20283 |
| Room 0x11 load (s) | 0.19263 | 0.21058 | 0.20084 |
| Room 0x13 load (s) | 0.20301 | 0.20427 | 0.19791 |
| Room 0x2F load (s) | 0.2007 | 0.19956 | 0.20077 |
| Dynamic T02 200 ticks (s) | 0.0832 | 0.0888 | 0.0962 |
| Dynamic bank-0 200 ticks (s) | 0.0779 | 0.0864 | 0.0912 |
| Presentation state 20 frames (s) | 0.0085 | 0.0088 | 0.0092 |
| Render 20 frames (s) | 0.6351 | 0.6109 | 0.6273 |
| End-to-end 20 frames (s) | 0.6219 | 0.6217 | 0.6797 |

Ratios v0.19/v0.18: {"end_to_end_20_frames": 1.093, "render_20_frames": 1.027, "room_load": {"0x00": 0.99, "0x11": 0.954, "0x13": 0.969, "0x2F": 1.006}, "tick_ms": 0.996}. Ratios v0.19/v0.17: {"render_20_frames": 0.988, "room_load": {"0x00": 0.984, "0x11": 1.043, "0x13": 0.975, "0x2F": 1.0}, "tick_ms": 0.89}. Mini-game bank13 200 ticks: {"events": 1794, "render_frame_seconds": null, "render_note": "minigame presentation not implemented (classified residual): GameIrRuntimeError: no rendering scene for room_id 125", "render_supported": false, "started": true, "tick_200_seconds": 0.0636}. Historical reported v0.18 regression (tick 0.4376 s, room load 1.285x, render 1.375x) was dominated by per-load jsonschema validation in `load_game_ir` and per-tick `state_hash` json.dumps / accessor calls (profile saved in performance_report.json). With validation cache, tick hashing optimization and direct accessors, v0.19 is ~equal to v0.18 and faster than v0.17 on tick; room loads after first validation are ~0.20 s (cache hit) in all versions.

## 21. Optimizations and Their Correctness Evidence

- OPT-36-01: loader: validation cache keyed by resolved path + mtime_ns + size (pure function of file bytes; self-invalidating on edit) — scope: Room0Session / load_game_ir; correctness: same validation result; tests cover schema/semantic validation and loader cache; historical tests unchanged.
- OPT-36-02: engine: state_hash builds canonical JSON string directly instead of json.dumps; byte-identical output — scope: every tick; correctness: test_state_hash_matches_json_dumps_reference and all pinned historical hashes.
- OPT-36-03: engine: precomputed variable masks + direct dict access in get/set with unchanged undefined-variable error path; precomputed input action tables in sample_input — scope: instruction dispatch per tick; correctness: full regression suite; v0.19 core-equals-v0.18 test.
- OPT-36-04: engine: _audio_load_state/_audio_store_state direct vars dict access with precomputed masks — scope: audio driver tick; correctness: historical audio state hashes pinned in tests pass.
- Measured result: no behavior change; `test_state_hash_matches_json_dumps_reference` passes; v0.18/v0.19 engine core state and event stream identical on controlled-chain scenario; pinned historical hashes pass in full suite.

## 22. Determinism Results

`evidence/determinism_report.json`: all_pass=True. Checks: controlled_bank0_room0x18_river_shift_repeat=True, controlled_itemuse_room0x11_axe_repeat=True, controlled_minigame_bank13_entry_repeat=True, controlled_minigame_bank13_result1_repeat=True, controlled_t02_h4_room25_repeat=True, dynamic_presentation_repeat=True, minigame_entry_0x7B_repeat=True, minigame_entry_0x7C_repeat=True, minigame_entry_0x7D_repeat=True, minigame_entry_0x7E_repeat=True, minigame_entry_0x7F_repeat=True, natural_route_repeat=True, restart=True, rng_handler_room1d_repeat=True, room_reentry=True, special_entries_cycle_repeat=True.
Repeated runs use SHA-256 of per-tick state hashes/events; covers natural route 7420 ticks, controlled scenarios, all five mini-games, special-entry cycles, RNG-sensitive room 0x1D, restart, room re-entry and dynamic presentation.

## 23. Test Suite Results

- Focused Phase 36-39 tests: log `evidence/tests/phase36_39_tests.log`; marker counts 55 passed / 0 failed / 6 skipped (skips are optional historical packages without game_ir and manifest/report checks before finalize; re-run after finalize covers the latter).
- Full safe suite (two historical file-rewriting tests deselected): failed IDs 21; baseline failures 21; identical set=True; new failures vs baseline=[]; missing baseline failures=[].
- Summary line from log: `FAILED tests/test_phase7_evidence.py::test_reports_and_scenario_index - Asser...` (quiet mode may omit summary counts; failed IDs collected from FAILED lines).
- Pinned historical state hashes (Phase 10/11/12/15) pass with the optimized engine; no assertions or expected results were weakened.

## 24. Historical Compatibility and Preservation Audit

- Anchors all unchanged: True (v0.13.0-v0.18.0 IR hashes and ROM hash).
- Phase 32-35 immutable package manifest: 1108 files checked, 0 mismatches.
- Historical schema copies identical: True (0.18).
- New v0.19 schema source/package identical: True.
- No historical Game IR JSON, historical schema, historical report, capture artifact or test fixture was modified. No git add/commit/push/branch/history operation was performed.

## 25. Quality Gate Evaluation

| Gate | Title | Status | Rationale |
|---|---|---|---|
| QG-36-01 | Mini-Game ROM Audit | PASS | All five banks (9/10/11/13/14) and entries 0x7B-0x7F investigated; modes identified; unresolved details classified per bank. |
| QG-36-02 | Mini-Game Mechanics | PASS | Every claimed mechanic has direct bank disassembly evidence and engine implementation; no speculative mechanics presented as verified; remaining detailed subroutines explicitly classified unresolved. |
| QG-36-03 | Mini-Game Engine Integration | PASS | Implemented via shared Engine minigame_tick op, shared RAM-mapped variables, deterministic state, event emission; renderer remains read-only and contains no minigame logic. |
| QG-36-04 | Mini-Game Determinism | PASS | Determinism report all_pass=True including all five mini-game entry repeats, special entry cycles, RNG-sensitive room, restart/re-entry, dynamic presentation. |
| QG-36-05 | Mini-Game Result Paths | PASS | Success/failure/result paths tested for all implemented branches; bank13 result-1 return dynamically captured and matched; bank14 result-2 dynamic trigger blocked by intro (classified residual); stub defaults labelled. |
| QG-37-01 | Dynamic Coverage Inventory | PASS | 16 dynamic mechanisms inventoried with rooms, ROM routines, engine implementation, tests, emulator evidence and gaps. |
| QG-37-02 | Expanded Emulator Evidence | PASS | 16 new controlled-entry captures cover T02 h1/h4/h11, 5 bank-0 mechanism rooms, dynamic CHR/PPU patches (F9F5/CFF9/9754/976C/F50A), item-use (room 0x11 axe), special result return (0x7D result 1), mini-game entry for all five banks. |
| QG-37-03 | Capture Reproducibility | PASS | Every capture manifest records ROM SHA-256, emulator path/hash/command, scenario hash, injection count, state field addresses, event addresses, checkpoints and artifact hashes; scenario JSON records injections/windows/ticks. |
| QG-37-04 | Gameplay Differential | PASS | 0 mandatory gameplay mismatches across all 16 controlled captures; all residual mismatches classified (controlled-entry load/window transients, minigame prologue/body model residuals, scratch, audio, hidden-star cooldown, OAM cursor). Natural route remains 0 mandatory. |
| QG-37-05 | PPU Differential | PARTIAL | CHR-RAM bytewise replay exact for room 0x13 windows (3/3, 0 diff bytes) and events F9F5/CFF9 present in room 0x1D capture; OAM/palette/nametable/CHR checkpoint arrays captured and hashed for all 16 captures (995 artifacts). Full bytewise engine-vs-emulator nametable/attribute/OAM equality beyond validated CHR windows not established; classified limitation. |
| QG-38-01 | Hidden-Star Residual | PASS | Root cause precisely identified ($EF88 gating of $B31F scan/$0773 anim tick on $0590; $0590 set by $CFC6 sprite-0 split when popup active); gating semantics implemented and tested; trigger remains PPU raster timing limitation documented with every-tick probe windows. |
| QG-38-02 | OAM Cursor Residual | PASS | Investigated and linked to same hidden-star scan gating: 8 natural mismatch ticks show deltas 4/8 = 4 x visible secrets while cooldown skips scan; test verifies relation. |
| QG-38-03 | CHR Timeline | PASS | Status established: event ordering/EMISSION exact (v0.18 and v0.19 identical event streams and core state on room 0x13 scenario); remaining difference is checkpoint alignment/predecessor stale tiles, not event timing implementation. |
| QG-38-04 | Special Entries | PASS | All 8 entries 0x32/0x33/0x7A-0x7F tested; result paths validated; 0x7A screen body classified residual; no unexplained placeholders. |
| QG-38-05 | World Integration | PASS | Mini-game start/finish preserves inventory/score/flags and restores player vars per $E129/$E11F/$E142; all result destinations load; bank13 result-1 dynamic return matches destination timing/state; restart/re-entry deterministic. |
| QG-39-01 | Performance Benchmark | PASS | Reproducible benchmark for v0.17/v0.18/v0.19 across room ticks, room loads 0/0x11/0x13/0x2F, T02/bank-0/mini-game scenarios, presentation replay, rendering and end-to-end frames. |
| QG-39-02 | Performance Investigation | PASS | Profiled hot paths (jsonschema validation per load, state_hash json.dumps, get/set mask lookups, audio state copies); attributions and optimizations documented. |
| QG-39-03 | Optimization Safety | PASS | Optimizations preserve exact behavior: state_hash byte-equivalence test, pinned historical hashes, full regression suite, identical v0.18/v0.19 engine core/event stream. |
| QG-39-04 | Version Compatibility | PASS | Historical v0.13-v0.18 packages loadable; loader/schema version gating rejects mislabelled docs; v0.19 additive only. |
| QG-39-05 | Historical Preservation | PASS | All anchors unchanged; Phase 32-35 immutable package manifest 1108 files intact (0 mismatches); historical schemas identical. |
| QG-39-06 | Full Test Regression | PASS | Full safe suite failed IDs identical to baseline: True; new failures vs baseline: 0; baseline 21 pre-existing failures unchanged; focused phase36-39 tests 55 passed / 0 failed. |
| QG-39-07 | Final Package Integrity | PASS | Artifact manifest lists all package files with SHA-256/size; independent verification report confirms hashes; package schema/format valid. |

Gate status summary: {'PASS': 21, 'PARTIAL': 1}.

## 26. Known Limitations and Unresolved Questions

- `phase36_39.minigame_bank9_unresolved_details` (ACCEPTED_LIMITATION): Mini-game bank 9 (bank9_side_scrolling_action, entry 0x7B): internal bodies partially reconstructed; unresolved details: in-bank tilemap collision routine $8CE0 and hazard/object state machines $860C/$877B/$8710; death/respawn block save-restore $83A0-$841A and mode $AA 0x80 sequence; intro/title animation sequences $811C-$831A timing; sprite drawing / CHR stream presentation ($8981/$8A56/$D521/$DA5A/$DA92); camera scroll stream $CDA4 updates of map_col/fine/ring columns Impact: Unmodeled subroutines may diverge from ROM after the reconstructed init/mechanics window; entry/init, timers, outcomes and result paths are implemented and tested.
- `phase36_39.minigame_bank10_unresolved_details` (ACCEPTED_LIMITATION): Mini-game bank 10 (bank10_scrolling_action, entry 0x7F): internal bodies partially reconstructed; unresolved details: tile collision helpers $8E47/$8E54/$85CA when map_col<$32 (movement fall-through modeled without collision map); $CDA4 camera scroll streaming of map_col/fine; intro sequence $80D2-$8186 and enemy/arena object scripts $8650-$8721; sprite/CHR/palette presentation calls ($D521/$D7BF/$D8D8/$8598/$8E54/$8E5C) Impact: Unmodeled subroutines may diverge from ROM after the reconstructed init/mechanics window; entry/init, timers, outcomes and result paths are implemented and tested.
- `phase36_39.minigame_bank11_unresolved_details` (ACCEPTED_LIMITATION): Mini-game bank 11 (bank11_action_paddle, entry 0x7C): internal bodies partially reconstructed; unresolved details: object/entity tables $8AB9/$8DD9/$8DB9-$8DD8 and collision/draw routines $8667-$89A2/$8BCD-$9011; $0533/$0535/$0536 projectile/rope state machine $8597-$8657; prelude sequence $81C6-$8224 before main loop; sprite/CHR/palette presentation ($D521/$D51E/$DA5A/$D98B) Impact: Unmodeled subroutines may diverge from ROM after the reconstructed init/mechanics window; entry/init, timers, outcomes and result paths are implemented and tested.
- `phase36_39.minigame_bank13_unresolved_details` (ACCEPTED_LIMITATION): Mini-game bank 13 (bank13_mine_cart_ride, entry 0x7D): internal bodies partially reconstructed; unresolved details: track collision/tile-jump table $88BC-$8B4E and $8B4F-$8BC9 (track tile map at bank13 $9E88); track table $83E0-$8418 record loading and $8512-$85D8 track animation; cart rendering/animation ($8693-$876C, $87D5 table, $D521 draws); $CDA4 camera scroll streaming of map_col/$0F/$4F; rock/track object routines $8419-$85D8 Impact: Unmodeled subroutines may diverge from ROM after the reconstructed init/mechanics window; entry/init, timers, outcomes and result paths are implemented and tested.
- `phase36_39.minigame_bank14_unresolved_details` (ACCEPTED_LIMITATION): Mini-game bank 14 (bank14_exit_action, entry 0x7E): internal bodies partially reconstructed; unresolved details: tile collision/movement routines $8E65-$92FF/$931E-$949C (collision map at bank14 $AC53); mode $8A rendering/position script $9528-$95E1 (visual component); special completion path $9692 (reached at map_col $8D/x $B4 conditions) and bonus objects; hidden-secret scan/draw call $91ED ($FC53/$FC74/$D7BF); sprite/CHR/palette presentation Impact: Unmodeled subroutines may diverge from ROM after the reconstructed init/mechanics window; entry/init, timers, outcomes and result paths are implemented and tested.
- `phase36_39.hidden_star_cooldown_trigger` (ACCEPTED_LIMITATION): Hidden-star $0590 cooldown trigger ($CFC6 sprite-0 split timing) remains a PPU-raster timing residual; $EF88 gating semantics implemented (cooldown_var) and root cause documented. Impact: Presentation/animation cadence only; no core gameplay effect.
- `phase36_39.chr_predecessor_timeline` (PRESENTATION_DIFFERENCE): Static CHR predecessor-room bytes outside validated dynamic replay windows remain classified; dynamic room 0x13 F9F5/CFF9 replay exact. Impact: Static predecessor CHR asset only; dynamic event replay validated exactly for room 0x13 windows.
- `phase36_39.decompressor_scratch_0719` (ACCEPTED_LIMITATION): $0719 is a shared $FA94-$FB56 decompressor temporary buffer also mapped as progress.visit_byte7; scratch writes during stream decoding are not modeled as gameplay state. Impact: Capture-only scratch mismatch during stream decoding; no gameplay state effect.
- Mini-game visual presentation (bank CHR/nametable/OAM composition) is not reconstructed; presentation remains main-game only. Mini-game bodies emit `minigame.*` events for audit.
- Bank 14 result-2 branch was not dynamically triggered because its $9846 intro sequence occupies the full capture window; this is recorded as negative capture evidence and result-2 is validated statically and via engine tests.
- Dynamic per-frame bytewise nametable/attribute/OAM equality for all captures is not established; checkpoint arrays and hashes are preserved and classified.
- Hidden-star cooldown trigger exact frame depends on PPU raster/CPU-cycle timing; gating semantics and root cause are complete, trigger remains a timing-model residual.
- 21 pre-existing historical test failures remain (unchanged from baseline).

## 27. Changed Files Inventory

### New package
- `output/semantic-model-v2/phase-36-39/**` (game_ir.json, schema copy, assets copy + `table.minigame_bank11_motion`, audit, evidence incl. 16 emulator captures, quality_gates, docs, scenarios, reconstructed/minigames.json, report, artifact_manifest.json).
### New schema
- `src/game_ir/schema/game-ir-0.19.schema.json`.
### New tools
- `tools/game_ir/phase36_39_common.py`, `build_phase36_39_schema.py`, `build_phase36_39_ir.py`, `phase36_39_scenarios.py`, `capture_phase36_39.lua.tmpl`, `phase36_39_capture.py`, `phase36_39_validate.py`, `phase36_39_evidence.py`, `phase36_39_performance.py`, `phase36_39_finalize.py`, `phase36_39_manifest_verify.py`.
### New tests
- `tests/game_ir/test_phase36_39_ir_schema.py`, `test_phase36_39_minigames.py`, `test_phase36_39_special_entries.py`, `test_phase36_39_residuals.py`, `test_phase36_39_performance_preservation.py`.
### Modified shared implementation (additive, version-gated)
- `src/game_ir/runtime/engine.py`: v0.19 minigame subsystem, hidden_secrets cooldown_var wiring, optimization (state_hash, get/set masks, input cache, audio state direct access), v0.19 version gating.
- `src/game_ir/loader/__init__.py`: v0.19 schema/version/semantic validation + validation cache.
- `src/game_ir/presentation/presentation_model_v15.py`, `src/game_ir/presentation/renderer.py`: accept v0.19 presentation schema.
- `src/game_ir/schema/game-ir-0.19.schema.json`: new additive schema.
- Historical Game IR packages, historical schemas 0.13-0.18, reports and baselines: unchanged.

## 28. Artifact and Manifest Integrity

- `artifact_manifest.json` lists every package file with SHA-256 and size; verification report `evidence/manifest_verification.json` written by `tools/game_ir/phase36_39_manifest_verify.py`.
- IR SHA-256: `5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`; schema source/package identical; ROM hash checked in all manifests; 16 capture manifests hash-verified.
- Residual stride-1 probe windows preserved in `evidence/residual_cooldown_windows.json` with raw probe provenance hash.

## 29. Final Technical Assessment

The reconstruction is materially stronger than v0.18.0: every mini-game bank is identified and its entry contract, initialization, prologue timing, core control/timer/outcome logic, result mapping and world save/restore are implemented and tested in the shared engine; bank 13's reconstructed rules match the ROM tick-for-tick over a 232-tick gameplay window and reproduce a complete special-entry result-return sequence on the exact tick. Dynamic validation breadth expanded from 3 historical captures to 16 new captures spanning T02 handlers, bank-0 mechanisms, dynamic CHR/PPU patches, item-use, mini-game entries and result return, with zero mandatory gameplay mismatches and every residual classified with evidence. Known limitations are the detailed mini-game subroutines and presentation, full-frame PPU array equality, the PPU raster-timed hidden-star cooldown trigger and the 21 pre-existing historical test failures. Accordingly the verdict is PARTIAL — ACCEPTED WITH CLASSIFIED LIMITATIONS.
