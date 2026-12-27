# Phase 13 static-first — elevator state model

**JSON:** `elevator_state_model.json`.

## Wrench

T13 record 2, room 0x11, world_x=1382, screen_y=120, handler 31 (`$BACC`).

## Controller handler 31 (`$BACC-$BAFB`)

- Room check: `$93 == $2D`.
- Hitbox `$F84C(center_x=1017, center_y=160, half 24x10)` via `$20/$21=$03F9`, `A=$A0`, `Y=$0A`, `X=$18`.
- On hit: `$8C30` clear display, `$0738=$0739=$073A=$073B=1`, `$D3F4(A=1,Y=2)`. No handler SFX; dispatch plays SFX 12.

## Four mine lifts (`$9DA6-$9DDB`, stride 6)

| Index | Flag | Room | world_x | y_top | y_alt | y_enable |
|---|---|---|---|---|---|---|
| 5 | $0738 | 0x2D | 180 | 63 | 159 | 0 |
| 6 | $0739 | 0x2E | 1076 | 63 | 159 | 0 |
| 7 | $073A | 0x2F | 1204 | 95 | 167 | 0 |
| 8 | $073B | 0x2F | 1812 | 87 | 167 | 0 |

## State machine `$9DDC-$9FED`

- State: `$03C7` lift y, `$03C8` mode ($80 standby/$00 idle/$01 down/$FF up/$02/$FE auto), `$03C9` overlap, `$0733,Y` enable flag.
- Room change resets `$03C7=0`, `$03C9=0`, `$03C8=$80` (`$84C2-$84CC`) but does NOT reset flags.
- New-game RAM clear `$0000-$07FF` (`$EE87-$EEA0`) clears flags.
- Boarding: flag!=0, player `$A5==$11`, overlap `$03C9!=0` → SFX 14, `$B5=6`, `$D0C8($12)`, mode=+1 (at y_top) or -1 (otherwise, `$B5=5`).
- Movement 1 px/frame; arrival at y_top/y_alt sets mode=0; if overlapping: SFX 18, `$B5=0`, `$D0C8(0)`.
- Player coupling: while `$A5==$12`, `$A3 = lift_y + 2`.

## Record 12 anomaly

CONFIRMED: record 12 does not control the four mine lifts ($0738-$073B); it controls lift entry 2 (room 0x0B). Used in room 0x2D it fails the room check. The English name is misleading; no speculative resolution needed.

## Persistence

- Room change: flags persist (no writes to `$0738-$073B` in `$8444`).
- New game: cleared by full RAM clear.
- Death/reset: UNKNOWN statically (D4 optional runtime).

