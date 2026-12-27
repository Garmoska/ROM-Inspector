# Phase 13 static-first — item-use handlers

**JSON:** `handlers/item_use_handlers.json` (copy in `evidence/`).

## Dispatch (`$8BC0-$8C2C`, jump table `$8C3D`)

$F98D(A=0x0C) SFX 12 ...

Consumption: $8AA4-$8AE4: each timer $95..$98 increments per frame; at 0x19 (25) resets to 0; for X=2..0 shifts item/timer slots one step toward slot 3 ($0592/X -> $0593/X, $0596/X -> $0597/X) and clears old; slot 3 (used item) is overwritten by slot 2 when X=2 expires. Result: any item use (successful or failed, any handler including 0) consumes the active item after ~24 frames.

## Required handlers

### Handler 31 — $BACC (bank 0)

- **required_room:** 0x2D
- **required_item:** the used item (T13 record 2 wrench is the only handler-31 record)
- **overlap:** {'routine': '$F84C', 'center_x': 1017, 'center_y': 160, 'half_x': 24, 'half_y': 10, 'args': 'A=$A0, LDY #$0A, LDX #$18, $20/$21=$03F9'}
- **guards:** ['$93 == 0x2D']
- **state_changes:** {'$0738': 1, '$0739': 1, '$073A': 1, '$073B': 1}
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2', 'draft_observation': '+10 in Phase 13 draft run'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers ($95-$98=1, $F2=1) -> $8AA4 shifts queue after 24 ticks (24 increments to 0x19); handler calls $8C30 clear display on hit; on failed room check handler returns without $8C30 but timers still cause queue shift
- **failure:** outside room 0x2D or no overlap: no flags/score; display slot not cleared by handler; item still consumed via dispatch timers

### Handler 3 — $9FF0 (bank 0)

- **required_room:** lift table entry room for record byte 9 (special_flag_index)
- **required_item:** records 10,11,12,34,59; record 12 = Grand Dizzy's elevator key -> entry 2 room 0x0B
- **overlap:** {'routine': '$F81A', 'x': 'lift_table[flag_index].world_x', 'y': '$03C7 (current lift y, shared)', 'half': '9x26 fixed'}
- **guards:** ['current room == lift_table[flag_index].room']
- **state_changes:** STA $0733,X = 1 where X=record byte 9 (lift flag)
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; $8C30 on hit
- **failure:** room mismatch or no overlap: returns without flag/score/$8C30; dispatch still consumes item
- **notes:** Record 12 is placed in room 0x2D but its table entry is room 0x0B (lift entry 2, $0735). None of the handler-3 records target the mine flag window $0738-$073B (checked all 64 T13 records).

### Handler 6 — $96AA (bank 0)

- **required_room:** 0x11
- **required_item:** T13 record 19 bridgebuilder's axe (placed in room 0x2E; used in 0x11)
- **overlap:** {'routine': '$F84C', 'center_x': 870, 'center_y': 100, 'half_x': 16, 'half_y': 30, 'args': 'A=$64, LDX #$10, LDY #$1E, $20/$21=$0366'}
- **guards:** ['$93 == 0x11']
- **state_changes:** {'$0728': 1}
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; $8C30 on hit
- **failure:** wrong room / no overlap: no $0728, no tile updates; item still consumed by dispatch timers

### Handler 25 — $9CF2 (bank 0)

- **required_room:** 0x2F
- **required_item:** T13 record 61 dynamite (placed in room 0x1C; used in 0x2F)
- **overlap:** {'routine': '$F84C', 'center_x': 1500, 'center_y': 72, 'half_x': 20, 'half_y': 32, 'args': 'A=$48, LDX #$14, LDY #$20, $20/$21=$05DC'}
- **guards:** ['$93 == 0x2F']
- **state_changes:** {'$0732': 1}
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; $8C30 on hit
- **failure:** wrong room/no overlap: no $0732; item consumed by dispatch timers

### Handler 2 — $8CF2 (bank 0)

- **required_room:** 0x05
- **required_item:** T13 records 4,5,6; record 5 mushroom placed in room 0x11
- **overlap:** {'routine': '$F84C', 'center_x': '0x024E=590', 'center_y': '0x70=112', 'half_x': 16, 'half_y': 10, 'args': 'A=$70, LDY #$0A, LDX #$10'}
- **guards:** ['$93 == 0x05']
- **state_changes:** sets $C0=$0721 (slot), $BF=$20, $C3/$C4=$8D3F (animation/handler vector), $C5/$C6=record pointer ($1C/$1D)
- **score:** {'routine': '$D3F4', 'args': 'A=5, Y=3'}
- **sfx:** {'handler': 6, 'dispatch': 12}
- **consumption:** dispatch timers; handler calls no $8C30 (display slot cleared by animation? see $8D3F->$8D5C branch; note $8D7A sets $BF=$38 etc.; $8C30 called in $8D6D path when timer ends)
- **failure:** wrong room/no overlap: none; item consumed by dispatch timers
- **notes:** NPC gift animation path; the mushroom record in room 0x11 will do nothing when used in room 0x11.

### Handler 5 — $8DD2 (bank 0)

- **required_room:** 0x09
- **required_item:** records using handler 5 (not in required record list)
- **overlap:** {'routine': '$F81A', 'x': '0x039A? (LDA #$9A; STA $20; LDA #$03; STA $21 -> $039A=922)', 'y': '0xA0=160', 'half': '9x26 fixed'}
- **guards:** ['$93 == 0x09', '$03C3 == 0']
- **state_changes:** writes slot $059B-$059D at $0721: room/position values $93,$03,$9B; INC $03C3; tracks $03C4; queues $9754 with A=$B5,X=$1C,Y=4; clears $C7
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; no $8C30 in handler
- **failure:** wrong room/no overlap/$03C3!=0: nothing
- **notes:** Room 0x09 stair/gate mechanism; records using handler 5 are listed in records_by_handler.

### Handler 8 — $9B31 (bank 0)

- **required_room:** 0x18
- **required_item:** T13 record 30 salt
- **overlap:** {'primary': '$F84C center_x=0x0326=806, center_y=0x50=80, half 16x10, args A=$50,X=$10,Y=$0A', 'secondary': '$F81A x=0x03A4=932, y=$50=80 (sets direction $C1=$FF vs primary $C1=1)'}
- **guards:** ['$93 == 0x18']
- **state_changes:** sets $C0=$0721, $BF=$48, $C3/$C4=$9B9B (anim), $C5/$C6=record ptr, $C1=1 (primary) or $FF (secondary)
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': 6, 'dispatch': 12}
- **consumption:** dispatch timers; animation ends at $9BE8 -> sets C3/C4=$8C7D restoring normal vector
- **failure:** wrong room/no overlap: nothing

### Handler 13 — $95B1 (bank 0)

- **required_room:** 0x23
- **required_item:** T13 record 39
- **overlap:** {'routine': '$F84C', 'center_x': '0x00E8=232', 'center_y': '0x90=144', 'half_x': 24, 'half_y': 10, 'args': 'A=$90, LDY #$0A, LDX #$18'}
- **guards:** ['$93 == 0x23']
- **state_changes:** {'$073C': 1}
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; $8C30 on hit
- **failure:** wrong room/no overlap: nothing

### Handler 18 — $94FD (bank 0)

- **required_room:** 0x16
- **required_item:** T13 record 45 pickaxe (placed in room 0x12)
- **overlap:** {'routine': '$F84C', 'center_x': '0x0610=1552', 'center_y': '0xB0=176', 'half_x': 20, 'half_y': 10, 'args': 'A=$B0, LDX #$14, LDY #$0A'}
- **guards:** ['$93 == 0x16']
- **state_changes:** {'$F8': 1}
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': None, 'dispatch': 12}
- **consumption:** dispatch timers; $8C30 on hit
- **failure:** wrong room/no overlap: nothing

### Handler 23 — $ABC6 (bank 0)

- **required_room:** 0x18
- **required_item:** T13 record 57 shamrock (placed in room 0x2E)
- **overlap:** {'routine': '$F84C', 'center_x': '0x05AA=1450', 'center_y': '0x50=80', 'half_x': 45, 'half_y': 40, 'args': 'A=$50, LDX #$2D, LDY #$28'}
- **guards:** ['$93 == 0x18']
- **state_changes:** sets $C2 = 1 if player x < 0x05AA/0x0300? code: if world_x<0x05AA sets $C2=1 else 0; $C0=$0721, $BF=$1F, $C3/$C4=$AC19, $C5/$C6=record ptr
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2'}
- **sfx:** {'handler': 6, 'dispatch': 12}
- **consumption:** dispatch timers; animation $AC19-$AC5C ends -> C3/C4=$8C7D and $0746=1 (shamrock placed)
- **failure:** wrong room/no overlap: nothing

### Handler 24 — $9C49 (bank 0)

- **required_room:** 0x06 (for effect branch); SFX always
- **required_item:** T13 record 58 brass cymbals (placed in room 0x2D)
- **overlap:** {'routine': None, 'note': 'no hitbox/overlap check; effect runs on item use'}
- **guards:** ['unconditional SFX 0 and SFX 8 ($F98D A=0, A=8)', '$93 == 0x06 and $0731 == 0 for state effect']
- **state_changes:** if room==0x06 and $0731==0: $0731=1; $F01C(A=0x0C); $D3F4(A=1,Y=2); finds slot with record $27 (39) sets its Y=$7F ($059D,X) and compact $0693=$7F; $D0C8($11); INC $A9
- **score:** {'routine': '$D3F4', 'args': 'A=1, Y=2 (room-0x06 branch only)'}
- **sfx:** {'handler': 'SFX 0 then SFX 8 unconditionally at $9C49-$9C52; dispatch also SFX 12'}
- **consumption:** dispatch timers; no $8C30
- **failure:** if not room 0x06: ONLY SFX 0 and 8 play; no score/state change; item still consumed by dispatch timers
- **cymbals_discrepancy:** ROM places record 58 in room 0x2D (world_x 1800, screen_y 90) and handler 24's gameplay branch requires room 0x06 with the Persian rug (record 39) present. The guide claim 'under bridge right of volcano' conflicts with the ROM placement; preserved as UNRESOLVED without speculation.

## Required T13 records

| Rec | Room | world_x | screen_y | Handler | Text |
|---|---|---|---|---|---|
| 2 | 0x11 | 1382 | 120 | 31 | A SOLID METAL / WRENCH |
| 5 | 0x11 | 620 | 126 | 2 | A RED AND / WHITE MUSHROOM |
| 12 | 0x2D | 726 | 120 | 3 | THE KEY FOR GRAND / dIZZY'S ELEVATOR |
| 19 | 0x2E | 264 | 144 | 6 | A BRIDGEBUILDER'S / SHARP AXE |
| 48 | 0x05 | 148 | 240 | 0 | A WARM GOLDEN / DRAGON EGG |
| 49 | 0x2E | 1680 | 160 | 0 | A WARM GOLDEN / DRAGON EGG |
| 57 | 0x2E | 1850 | 120 | 23 | A SOLID GOLD / IRISH SHAMROCK |
| 58 | 0x2D | 1800 | 90 | 24 | A PAIR OF BRASS / CYMBALS |
| 61 | 0x1C | 1016 | 62 | 25 | SOME STICKS OF / DYNAMITE |

## Resolved anomalies

- **Record 12 / 'Grand Dizzy's elevator key':** handler 3 uses lift table entry `special_flag_index=2` (room 0x0B, world_x 180) and writes `$0735`; it does not affect the mine flags `$0738-$073B`.
- **Dragon eggs records 48/49:** identical text/handler 0 (no-op on use); room-0x2E `$B43F` scans inventory slots for either record.
- **Cymbals record 58:** ROM places it in room 0x2D; handler 24 effect requires room 0x06 + record 39. Conflict preserved as UNRESOLVED.

