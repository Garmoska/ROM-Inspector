# Phase 13 static-first — handler semantics, OAM cursor and RNG ledger

**Machine-readable ledger:** `evidence/oam_rng_budget.json` (copy `handlers/oam_rng_budget.json`).

## RNG routine `$FC9E`

3-byte LFSR on `$0A/$0B/$0C`; returns result in A. Verified byte-for-byte (checks in JSON).

## Cursor-dependent RNG law

`$F9D6 -> bank14 $BEFC` (room 0x11) and `$F9DE -> $BEE1/$BEFC` (room 0x0F) run:

```
if $15 == 0: 0 calls
else: repeat JSR $FC9E; X = (X + 4) mod 256 until X == 0
=> calls = (256 - $15) / 4
```

`$15` is the OAM cursor reset each frame to `$48` by fixed `$DD49` (`$D4CA` NMI) and advanced by 4 per sprite by `$D7BF/$D7DD/$D85A/$D8D8/$D931/$D63F`.

## Quantitative reconciliation (existing `full_ref` capture, no new run)

In steady room 0x11 (e.g. frame 4148, cursor 112), FC9E calls equal (256-$15)/4 = 36 exactly, proving $BEFC fills OAM from cursor to $FF consuming one RNG per 4 sprites. When the bank-13 hidden-secret celebration is active ($076F != 0, triggered at frame 4328 by the secret scan return PCs $B3B5/$B3BA after D3F4/SF8? calls), fixed $EFB8 calls $FC11 on odd $48 frames -> bank3 $B8ED draws up to ~24 sprites AFTER the room-script handlers (and thus after $F9D6). End-of-frame $15 therefore exceeds the cursor observed by $F9D6, producing the ±~24 residual; on even $48 frames residual returns to 0. Cursor wrap to 0 suppresses subsequent draws and gives residual ~0/-1. This quantitatively closes the OAM-cursor/RNG interaction for the full_ref trace.

Key frames:

| Frame | Tick | Room | x | y | $15 | RNG calls | Event FC9E | $F3 | $F4 | $AA | $076F |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3998 | 3099 | 0x0F | 2370 | 156 | 228 | 37 | 37 | 20 | 20 | 0 | 2 |
| 3999 | 3100 | 0x0F | 2372 | 159 | 228 | 7 | 7 | 20 | 20 | 0 | 3 |
| 4000 | 3101 | 0x0F | 2374 | 162 | 228 | 37 | 37 | 20 | 20 | 0 | 4 |
| 4148 | 3249 | 0x11 | 55 | 48 | 112 | 36 | None | 20 | 20 | 0 | 0 |
| 4328 | 3429 | 0x11 | 415 | 126 | 236 | 29 | 29 | 20 | 20 | 0 | 2 |
| 4362 | 3463 | 0x11 | 483 | 112 | 220 | 33 | 33 | 20 | 20 | 0 | 36 |
| 4363 | 3464 | 0x11 | 485 | 114 | 220 | 9 | 9 | 25 | 21 | 0 | 37 |
| 4364 | 3465 | 0x11 | 487 | 116 | 228 | 31 | 31 | 25 | 22 | 0 | 38 |
| 4397 | 3498 | 0x11 | 553 | 108 | 0 | 0 | None | 95 | 53 | 0 | 71 |
| 4398 | 3499 | 0x11 | 555 | 108 | 252 | 24 | 24 | 95 | 55 | 1 | 72 |
| 4399 | 3500 | 0x11 | 555 | 109 | 0 | 0 | None | 95 | 56 | 1 | 73 |
| 4400 | 3501 | 0x11 | 555 | 110 | 248 | 26 | 26 | 95 | 57 | 1 | 74 |

## Divergence explanations

### tick_3100_frame_3999
- **Observed:** room 0x0F; FC9E calls = 7 at frame 3999 vs 37 at frames 3998/4000; star_flag_076F is already active (value 3); end cursor 228 gives 7 = (256-228)/4
- **Static explanation:** Room 0x0F script stream uses shim $F9DE -> bank14 $BEE1, which falls through to the $BEFC cursor-driven RNG fill loop ((256-$15)/4 calls/frame). The odd/even frame alternation (37 vs 7 calls) is caused by the same post-script star-effect drawing ($076F is already non-zero in room 0x0F) changing the end-of-frame cursor relative to the cursor seen by $BEE1. The draft IR did not account for the exact OAM cursor at the time of $F9DE/$BEE1, so its RNG state diverged at tick 3100; the emulator trace itself matches $FC9E transitions and the event FC9E counts exactly (37/7/37). This is an OAM-cursor accounting gap, not a contradiction of the room-0x0F gameplay handlers.
- **Confidence:** CONFIRMED via capture RNG transition counts + event FC9E counts; handler mechanism CONFIRMED from ROM

### tick_3464_frame_4363
- **Observed:** meter $F3 rises 20 -> 25 (display $F4 21), first $B252 gameplay overlap predicted by static geometry; room 0x11 $15=220, FC9E calls = 9 = (256-220)/4
- **Static explanation:** Room 0x11 handler $B252 runs for world_x_hi < 3 (world_x < 768). At player x=485 the walking player overlaps one of the six bonus entities: $B31B-$B333 requires $03CC==0 and velocity $051A,X >= 0, calls $F81A(world_x, y) and on carry calls $F328 with A=5. This adds 5 to meter $F3 (20->25) and sets $F5=100. RNG calls on that frame are exactly the $BEFC ambient loop 9 = (256-220)/4.
- **Confidence:** CONFIRMED (code + trace frame 4363)

### tick_3499_frame_4398
- **Observed:** $AA (player mode) transitions 0->1 at frame 4398 while x freezes at 555; $F3 stays 95 (=0x5F), $F4 counts up
- **Static explanation:** $F328: when added amount makes meter >= 0x60 (96), it sets $AA=1, clamps $F3 to 0x5F, sets $F5=100, and calls $F2CD. Sustained $B252 overlaps raised $F3 by 5/frame from frame 4383 (25 -> 30 -> ... -> 95 at frame 4397); the next overlap at frame 4398 would give 100 >= 96, so $AA becomes 1 and $F3 is clamped to 95. Mode 1 changes player update/animation (observed frozen x=555) and explains why the earlier planned path failed to reach the wrench.
- **Confidence:** CONFIRMED (code + trace frames 4383-4398)

## Handler ledger (summary)

| Handler | Bank | Sprites | Cursor delta | RNG calls |
|---|---|---|---|---|
| room_script:$95DA(bridge_animation) | 0 | up to 4 x $D7BF (bridge tiles) | 4 bytes per drawn sprite; 0 when $0728==0 or offscreen | 0 |
| room_script:$87A5/$87C7(region_decor_b1) | 0 | 0 | 0 | 0 |
| room_script:$FC2B->bank8$B9FA(bank8_presentation) | 15 shim -> 8 | 1 x $D7BF per active particle slot (8 slots, state at $0517+3j) | 4 bytes per drawn particle; 0 if particle offscreen | 1 or 2 per frame: $BA81 (select slot rand&7 when $03C5==0 and $AA==0) + optional $BA9C (if slot inactive: sets timer/x) |
| room_script:$A30D(decor_animation_room11) | 0 | 0 | 0 | 0 |
| room_script:$A2F9(decor_animation_room2f) | 0 | 0 | 0 | 0 |
| room_script:$8966(t13_slot_scan) | 0 | 1 x $D7DD (4 sprites) per active T13 slot visible; both scan directions cover all 10 slots | 16 bytes per visible active T13 slot (2/8 at right edge) | 0 |
| room_script:$B252(bonus_entity_group_room11) | 0 | up to 6 x $D7BF (1 sprite per active entity per frame) | 4 bytes per active entity drawn (0 if $15==0 at entry to $D7BF; loop 6 entities) | 0..6 per frame: 1 x $FC9E per entity only when its y ($0519+4i)==$C8 ($B269); negative result skips respawn |
| room_script:$B129(bonus_entity_group_room2f) | 0 | up to 6 x $D7BF | 4 bytes per active entity drawn | on y==0 spawn: 1 initial call ($B140) + >=1 rejection-sampling calls ($B155, retries world_x ranges high1:[0x38,0xF2), high2:[0x8A,0xFF], high3:[0,0xCC)); negative initial result skips spawn |
| room_script:$B43F(dragon_egg_lair_effect) | 0 | variable: $D7DD/$D85A calls in nest animation branches (up to ~8-12 D7xx calls per frame worst branch), plus $D7BF? (see disasm $B488-$B7DF) | 16/8 bytes per $D7DD, 16/8 per $D85A (suppressed at $15==0/>=0xEF) | 0..4 per frame conditional on animation stage $051F: 1 at $051F==0x0D ($B513); up to 2 at $051F==2 ($B542/$B549); 1 at $051F==0x1F ($B574); reads $0A without calling at $B5BF |
| room_script:$99A2(mine_cart_trigger) | 0 | 1 x $9B17 -> $D63F metasprite (metasprite rows*cols sprites; cart object) | 4 * rows * cols per $D63F call (metasprite descriptor dependent) | 0 |
| room_script:$9D1B(dynamite_blast_sequence) | 0 | $D7DD tile $8D at x=0xDC,y=5 (stage $0732==1) OR $9B17 metasprite object at x=0x05EA y=0x30 (stages>1) | 16 bytes per $D7DD; 4*rows*cols via $9B17->$D63F | 0 |
| room_script:$BAFC(control_machine_draw) | 0 | 6 x $D7BF (3 iterations x 2 columns) when $0738!=0 and world_x_hi in [2,5) | 4 bytes per drawn sprite ($BB46 also draws tile $91 overlay when ($48>>4)&3 == iteration) | 0 |
| room_script:$9DDC(vertical_lift_object) | 0 | up to 6 x $D7BF for car body + up to N x $D7BF ladder tiles ($C8 chain) + direct OAM y byte write at $15-2 | 4 bytes per $D7BF call (car 1..6 depending on screen x; ladder floor((lift_y-y_top)/8)+1) | 0 |
| room_script:$F4DB->bank8$B8D3(oam_priority_pass_alt) | 15 shim -> 8 | 0 | 0 | 0 |
| room_script:$F4E1->$87E4(meter_bonus_object) | 0 | 2 x $D7BF when screen_x high==0 | 8 bytes (2 sprites) per visible object | 0 |
| room_script:$F9D6->bank14$BEFC(ambient_bank14_effect_befc) | 15 shim -> 14 | direct OAM writes at $0200+4k for k from $15 up to wrap to $FF (NOT via $D7BF; does not change $15); plus staging $0100 writes via $BF88 ($14 cursor) | 0 | 0 if $15==0 else (256-$15)/4 per frame: JSR $FC9E at $BF1E once per loop iteration, X += 4 until X wraps to 0 |
| room_script:$F9DE->bank14$BEE1(ambient_bank14_effect_bee1) | 15 shim -> 14 | same direct OAM fill as $BEFC | 0 | same (256-$15)/4 cursor formula; gated off in room 0x0F when world_x_hi<8 (BEE1 gate) |
| t02:h0:$919E(vertical_meter_object) | 1 | $D7DD once (4 sprites) + $D7BF chain for tile height + final $D7BF at bound | 16 + 4*ceil(height tiles) bytes (conditional on screen_x high==0) | 0 or 1 per frame per visible object: $91FF when dir state is 0/invalid; repeats each frame until result<5 then direction ±1 |
| t02:h2:$9365(visited_object_a) | 1 | 1 x $D7DD (4 sprites) | 16 bytes | 0 |
| t02:h3:$93CA(visited_object_b) | 1 | 1 x $D7DD | 16 bytes | 0 |
| t02:h5:$95D5(oscillating_bonus_object) | 1 | 1 x $D7BF | 4 bytes | 1 when dir==0 and (frame&7)==0 and visible ($9625); result compared to table threshold (skip move if >= threshold) |
| t02:h6:$9734(moving_meter_platform) | 1 | 1 x $D8D8 or $D931 (1-2 sprites) | 4 or 8 bytes | 0 |
| t02:h8:$9991(bouncing_meter_object) | 1 | 1 x $D8D8 (1-2 sprites) | 4 or 8 bytes | helper $9AAE calls $FC9E: 1 per bounds clamp (x<min, x>=max, y<min, y>=max), plus when (frame&0xFF)==0; 0..5 calls/frame |
| t02:h9:$9ADA(wandering_hazard_object) | 1 | 1 x $D7DD (dir/rnd bit condition) or 1 x $D85A | 16 or 8 bytes | helper $9C25: 1 per bounds clamp (x<min,x>=max,y<min,y>=max) and when (frame&0xFF)==0; 0..5 calls/frame |
| t02:h10:$9C51(horizontal_moving_platform) | 1 | 1 x $D7DD or $D85A | 16 or 8 bytes | 0 |
| t02:h12:$9F13(visited_bonus_pickup) | 1 | 1 x $D7DD | 16 bytes | 0 |
| player_draw:$D522-$D742 | 15 | rows*cols from metasprite descriptor | 4 * rows * cols bytes; exits when X wraps to 0 | 0 |
| main_loop_global:$874F | 0 | 0 | 0 | 1 when ($48 & 0x3F)==0 and $B5<6 and $03C9==0 ($8764); else 0 |
| post_script:$FC11->bank3$B8ED | 15 -> 3 | variable star/celebration sprites via OAM cursor ($15) | 4 bytes per sprite drawn after room script handlers | 0 |

