# Known Limitations and Classified Residuals (v0.19.0)

- **Mini-game internal bodies** -- Entry/init constants, prologue timing, core rules (input, movement,
  timers/health, scroll streaming, outcome branches, result timing), result dispatch and world
  save/restore are reconstructed and tested for banks 9/10/11/13/14. Detailed in-bank subroutines
  (tilemap collision, enemy/object tables, intro/prelude animation scripts, sprite/CHR presentation)
  remain classified residuals per bank in `extensions.phase36_39.minigames[*].unresolved_details` and
  `unresolved[]`. During active mini-game bodies, captured ROM state diverges from the simplified
  model where those subroutines run; counts are recorded as minigame_gameplay_core_mismatches.
- **Hidden-star cooldown trigger** -- `$EF88` gating is implemented; the `$CFC6` sprite-0-hit
  observation is a PPU raster/CPU-cycle timing condition, documented with root cause.
- **OAM cursor** -- linked to hidden-star scan gating; deltas equal +4 per visible hidden secret.
- **CHR predecessor timeline** -- dynamic replay exact for room 0x13 windows; static predecessor stale
  tiles remain classified.
- **Dynamic nametable/attribute/OAM full-array bytewise equality** -- checkpoint arrays captured and
  hashed; engine-vs-emulator exact CHR replay established for room 0x13 windows, other full-frame
  dynamic array equality is classified as validation coverage limitation.
- **Audio** -- existing classified APU driver approximation, isolated from gameplay timing/state.
- **Bank 14 result-2 dynamic capture** -- controlled injection did not trigger the `$80AD` edge branch
  because the `$9846` intro sequence keeps the game in prelude through the capture window; result-2
  path is validated by ROM disassembly and engine tests only (negative capture retained).
- **Shared scratch `$0719`** -- decompressor temporary buffer; capture mismatch classified.
- **Historical failures** -- 21 pre-existing failures unchanged from Phase 32-35 baseline.
