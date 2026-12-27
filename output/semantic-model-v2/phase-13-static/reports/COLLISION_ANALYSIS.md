# Phase 13 static-first — tile/collision and dynamic $9754 analysis

**Status:** CONFIRMED from ROM machine code.

## Collision formula

`solid = aux[tile >> 3] & (0x80 >> (tile & 7))`

Proven by fixed-bank routine `$DFE0-$E03A` (shared `$DF48-$E03A` code region):
- `$DFF2` selects bank 2 and `$E044` fetches the room map byte.
- `$DFFA-$E01A` follows the descriptor pointer `$5E/$5F` and descriptor bank `$1B` (header bytes 3..4, 9).
- `$E02C` `LDA $C200,Y` with fixed table `$C200[i] = i>>3`; `$E030` `LDA ($BB),Y` with `$BB/$BC` copied from header bytes 10..11 (`$C57A-$C581`).
- `$E037` `AND $E03B,X` with `$E03B = 80 40 20 10 08 04 02 01`.

## Dynamic tile updates `$9754`

- `$9754` appends `(tile/descriptor, room, X, Y)` to RAM queues `$04AA/$03F9/$0434/$046F`.
- Consumer `$976C` (called from `$EFCD`) calls `$96E5`; `$F3BD` enqueues PPU nametable writes in the `$0100` staging queue (4 columns x 4 tiles from descriptor data).
- **Collision impact: none.** Collision reads bank-2 map ROM, descriptor-bank ROM and bank-1 aux ROM; `$9754` only writes PPU nametable via `$2007`. The absolute PPU target address depends on live scroll pointers (`$50-$53`, `$4F`).

## Target-room $9754 call sites

| Call | Handler | Effect |
|---|---|---|
| $96CC | item_use_handler_6_axe | $96CC JSR $9754 |
| $96D5 | item_use_handler_6_axe | $96D5 JSR $9754 |
| $9D65 | room_script_9D1B_dynamite_blast | $9D65 JSR $9754 |
| $9D6E | room_script_9D1B_dynamite_blast | $9D6E JSR $9754 |

All ROM `JSR $9754` sites (including non-target handlers) are in `evidence/collision_evidence.json#dynamic_tile_update_9754.all_call_sites`.

