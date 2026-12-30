# Mini-Game Semantics (v0.19.0)

## Bank 10 - bank10_scrolling_action (`0x7F`, `$8001`)

Classification: `bank10:$8001-$84FF` ... `core_rules_implemented_with_classified_residuals`

Implemented:
- entry initialization constants $4A/$49/$4B/$4C/$50/$51/$5E/$5F/$8B/$9B=$C0/player position ($8001-$80D2)
- health drain $839B-$83AB: $48&$3F in {0,$14,$28} -> $9B--
- scroll speed ramp $83AE-$83BF: pending steps toward $60 every 16 frames
- input/anim requests $83E9-$847A: right/left map to D0C8(2)/(1), idle D0C8(0); map_col>=50 gates x<0xC0/x>=0x2C
- A-button acceleration $847C-$849D: pending>=0xC8 and frame&15==0 -> pending++, latch $46
- score tick $84F0/$85CA: pending in [2,$F7] and frame&3==0 -> +1 score
- death phase $822A-$8294: screen_y -> $8F, timer $B4 -> result 0 + life decrement
- ending phase $82AA-$8380: map_col==7 and screen_x>=$B4 -> timer $65, anim/scroll script, result 1

Unresolved (classified):
- tile collision helpers $8E47/$8E54/$85CA when map_col<$32 (movement fall-through modeled without collision map)
- $CDA4 camera scroll streaming of map_col/fine
- intro sequence $80D2-$8186 and enemy/arena object scripts $8650-$8721
- sprite/CHR/palette presentation calls ($D521/$D7BF/$D8D8/$8598/$8E54/$8E5C)

Result values: {"0": "death phase completion -> stub 0x7F room 0x1A (0x0474,0x50)", "1": "ending timer completion -> stub 0x7F room 0x12 (0x0316,0x80)"}

## Bank 11 - bank11_action_paddle (`0x7C`, `$8001`)

Classification: `bank11:$8001-$8119` ... `core_rules_implemented_with_classified_residuals`

Implemented:
- entry/store arg $053F and $8001-$8119 initialization constants ($A2=$98,$A3=$C4,$61=$80,$62=$D8,$0537=4,$60=$36,$053A=1,$053B=2...)
- entry argument A computed by stub 0x7C ($E2F6-$E31C: $03CA, world_x hi, queue $0597-$0599==$25)
- alternate mode arg==2 ($905B-$90DA): $60=$FF decrement; $60==$3C -> result 0
- intro phase $813D-$81C6: $60=$36 countdown, $62-=2, $A2/$A3 step to $80; A quits with result 0 when arg==0 ($8213-$8223)
- main motion $9227-$93C1: B rise (bit6, A3+=3 to $C4), idle descend to $AC, A latch $78, left/right/up/down velocity with $0C/$F4/$08/$AA clamps, friction, $93C4 acceleration table, bounce velocity reversal, positions $61/$62
- death countdown $84E5-$850E + $81DA-$81ED + $837B-$838A: $0537==8/$053E -> $0539=1, $9B path, $0539==$8C -> life dec + result 0
- success countdown cycle $841F-$84A7: $7C==0 && $79==$EC -> $7C=1; $7C grows to >=$A0; $79 decrements to $DC -> result 1

Unresolved (classified):
- object/entity tables $8AB9/$8DD9/$8DB9-$8DD8 and collision/draw routines $8667-$89A2/$8BCD-$9011
- $0533/$0535/$0536 projectile/rope state machine $8597-$8657
- prelude sequence $81C6-$8224 before main loop
- sprite/CHR/palette presentation ($D521/$D51E/$DA5A/$D98B)

Result values: {"0": "fail/alt/quit -> stub 0x7C room 0x1D (0x06F8,0x90)", "1": "success countdown -> stub 0x7C room 0x2C (0x03E0,0xA0)"}

## Bank 13 - bank13_mine_cart_ride (`0x7D`, `$8013`)

Classification: `bank13:$8013-$83DF` ... `core_rules_implemented_with_classified_residuals`

Implemented:
- entry/gameplay initialization $8013-$80BA ($4B=8,$4C=$FE,$50=$88,$51=$9E,$5E=$C0,$5F=$9E,$4E=$FE,$5B=$F8,$A2=$82,$A3=$80,$63=1,$6E=0...)
- exit/outcome branch selection $82A3-$8345: cols $DC-$DF & x=$82 -> 1; cols $70/$71/$72/$74 & x=$62 -> 2 (y-=5); cols $19-$1C & x=$42 -> 3; cols<$08 -> 4; otherwise crash -> 0
- exit animation timing $8345-$83A5: $87=$0C + $7F=$0A frames then STA $81 result
- crash sequence $83AA-$83DF: $7F=$64 frames, life decrement, result 0
- state $6E progression $876D-$87D4 toward $28 and fall trigger y>=$C0 -> state $28 ($811C-$812E)
- vertical drop/scroll increment $885C-$88B9: y++, pending=1, score +1 every 16 frames, boundary clamp

Unresolved (classified):
- track collision/tile-jump table $88BC-$8B4E and $8B4F-$8BC9 (track tile map at bank13 $9E88)
- track table $83E0-$8418 record loading and $8512-$85D8 track animation
- cart rendering/animation ($8693-$876C, $87D5 table, $D521 draws)
- $CDA4 camera scroll streaming of map_col/$0F/$4F
- rock/track object routines $8419-$85D8

Result values: {"0": "crash/game over -> stub 0x7D default path (room 0x1E, wx16, y29)", "1": "cols DC-DF/x=82 -> room 0x2E (1488,40) anim 3", "2": "cols 70-74/x=62 -> room 0x12 (2832,96) item.flag_03D7=2", "3": "cols 19-1C/x=42 -> room 0x18 (2028,120) accel/vel cleared", "4": "cols <08 -> stub default branch * (room 0x1E, wx16, y29, accel=30)"}

## Bank 14 - bank14_exit_action (`0x7E`, `$8001`)

Classification: `bank14:$8001-$8285` ... `core_rules_implemented_with_classified_residuals`

Implemented:
- entry/init $8001-$8087: $A2=$10,$A3=$70,$4A=3,$4B=8,$4C=$8F,$50/$51,$5E/$5F,$49=1,$9B=meter<<1,$46=$FF,$63=0,$60=2
- input direction code $8E8D-$8ECE: right->1(+up->2), left->5(+up->4), up->3, down->0
- exit corridors $80AD-$8108: cols $36-$3B & left edge x in $0C..$EF -> result 2 with meter=min($9B>>1,$5A); cols $7E-$84 & right edge x-2 in {$F1,$F2} -> result 3 with same meter
- mode $8A start $8109-$8135 when health==$C0 and $8A==0 and $45==0
- mode $8A progression $813D/$9528-$95E1: $8A++ to $6E; $9B drains 4 on even frames in $81DC phase; $8A banded advance/decelerate $81F3-$8235
- completion/life-loss $8269-$8285: $8A==$C8 -> life--, lives==$FF -> result 0 else $8A=$64 countdown phase -> resume
- bonus/heal $9504-$9525: health +=$20 clamp $C0 when $89==0, $89=$28

Unresolved (classified):
- tile collision/movement routines $8E65-$92FF/$931E-$949C (collision map at bank14 $AC53)
- mode $8A rendering/position script $9528-$95E1 (visual component)
- special completion path $9692 (reached at map_col $8D/x $B4 conditions) and bonus objects
- hidden-secret scan/draw call $91ED ($FC53/$FC74/$D7BF)
- sprite/CHR/palette presentation

Result values: {"0": "lives exhausted in $8A completion -> stub 0x7E default room 0x13 (400,80)", "2": "left corridor exit -> room 0x1F (50,1) c5/c6=50/0", "3": "right corridor exit -> room 0x1D (20,1) c5/c6=229/255"}

## Bank 9 - bank9_side_scrolling_action (`0x7B`, `$8001`)

Classification: `bank9:$8001-$80E6` ... `core_rules_implemented_with_classified_residuals`

Implemented:
- entry initialization constants $4B/$4C/$50/$51/$5E/$5F/player position/$9B=meter<<1 ($8001-$80E6, $8D33-$8D3A)
- controller decode $8C2B-$8C64: bit0 right, bit1 left, bit7 A; input flags B6/B7/B8/B9
- horizontal movement $8C92-$8C65: world_x += right-left, screen_x = world_x low byte
- animation request / jump start $8A7D-$8AC4: desired=(A?3:0)+(left?1:right?2:0), vel_y=$F0 on jump
- vertical velocity integration $8AE2-$8B2A and $8BEA-$8BF0 (arithmetic shifts, air_frames, $0F clamp)
- hit timer $8420-$8445 ($65 countdown, $B5/$6F)
- goal outcome $8347-$835D: map_col==$96 and screen_x<$1E -> meter=$9B>>1; game over $83D6-$83DC

Unresolved (classified):
- in-bank tilemap collision routine $8CE0 and hazard/object state machines $860C/$877B/$8710
- death/respawn block save-restore $83A0-$841A and mode $AA 0x80 sequence
- intro/title animation sequences $811C-$831A timing
- sprite drawing / CHR stream presentation ($8981/$8A56/$D521/$DA5A/$DA92)
- camera scroll stream $CDA4 updates of map_col/fine/ring columns

Result values: {"0xFFFF_game_over_ignored": "A=$FF on lives=$FF; stub 0x7B ignores result", "goal": "A=$9B>>1, stub 0x7B ignores result and commits room 0x22 (0x0416,0xB0)"}
