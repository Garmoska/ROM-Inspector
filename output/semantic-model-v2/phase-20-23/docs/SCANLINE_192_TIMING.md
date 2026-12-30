# Scanline-192 Sprite-0 Transition Timing Investigation

## ROM evidence

`bank8:$80E7-$82A7` (fixed call path from the NMI/main HUD handler) waits for
the PPU sprite-0 hit flag (`BIT $2002` / 6502 V flag bit 6), then at `$80FF`
disables rendering mid-scanline (`$2001=0`), writes the HUD palette/nametable
preset (`$2006=$0720`, coarse-Y 25), runs the HUD OAM build calls and restores
rendering (`$2001=$1E/$0E` raster phases). Existing Phase 16–19 PPU write
trace (`output/semantic-model-v2/phase-16-19/evidence/ppu_write_trace/`) proves
66 non-OAM PPU register writes per steady frame and confirms the sprite-0 hit
poll/blank timing.

## Observed difference

On PPU scanline 192 (canvas row 184), the number of playfield background pixels
drawn before the mid-scanline blank varies with CPU-poll/PPU-dot alignment.
Natural captures in Phase 20–23 (FCEUX 2.8.1) show pre-blank extents 0–6 across
Rooms 0, 0x0D, 0x0E, 0x0F (Phase 16–19 observed 0–7 in Room 0:

- Room 0: pre-blank colour is playfield palette0 colour3 `$06`; x=0 is sprite-0
  pixel colour `$0D`; remainder of row is backdrop `$0D`.
- Rooms 0x0E/0x0D/0x0F: playfield palette0 colour3 is `$0D`; backdrop is `$2C`
  (44); x=1..k pre-blank pixels are `$0D`, remainder `$2C`.
- Model renders the deterministic nominal 7-pixel extent x=1..7 with room
  palette0 colour3, x=0 sprite-0 pixel `$0D`.

`evidence/ppu_write_trace/raster_analysis.json` records observed spans per room
and checkpoints. Across 290 checkpoints, 155 are fully pixel-exact; the
transition-row-only class accounts for 105 checkpoints (501 surviving pixels
total, <=7 per frame); the remaining 30 non-exact checkpoints are classified
state-derived/emulator-phase (ambient/T02 RNG, meter cascade, FCEUX Scenario B
load-resume one-frame) with 0 unclassified pixels.

## Decision

Exact per-frame dot phase would require cycle-level CPU poll / PPU pipeline
alignment (a cycle-accurate CPU/PPU timing emulator), which the mission
explicitly discourages unless necessary and which cannot be cleanly expressed
in the deterministic tick renderer without disproportionate complexity. The
difference is at most 7 pixels on one transitional scanline and is
non-mandatory; all gameplay, HUD, playfield and state presentation remain exact
or state-classified. The nominal 7-pixel approximation is preserved and
documented as `NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE`.
