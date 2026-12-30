# Mini-Game Bank and Entry-Point Inventory

| Bank | Entry | Entry CPU | Prologue ticks | Init alignment | Implemented mechanics | Unresolved details |
|---:|---|---|---:|---|---|---|
| 10 | 0x7F | $8001 | 41 | 21/25 | 8 | 4 |
| 11 | 0x7C | $8001 | 30 | 36/36 | 7 | 4 |
| 13 | 0x7D | $8013 | 48 | 28/28 | 6 | 5 |
| 14 | 0x7E | $8001 | 32 | 21/21 | 7 | 5 |
| 9 | 0x7B | $8001 | 22 | 23/23 | 7 | 5 |

Bank 13 gameplay-window validation: 232 exact ticks from first main-loop tick (Fields exact tick-for-tick from the first captured main-loop tick until the first divergence caused by unmodeled track collision/object subroutine ($88BC/$8BE..) at the first mismatch tick of scroll/state fields.).
