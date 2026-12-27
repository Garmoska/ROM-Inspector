# Room 0 Vertical Slice — Independent Game IR Runtime Package

This directory is the self-contained deliverable of Phase 8. It can be executed with the independent Game IR runtime **without the original ROM, Ghidra, FCEUX/MesenCE, or the ROM Inspector analysis environment**.

## Contents

| Path | Purpose |
|---|---|
| `game_ir.json` | Normative Game IR v0.8.0 document for the Room 0 vertical slice. |
| `scenario.json` | Deterministic 250-tick scenario: initial state, input schedule, expectations, checkpoint mapping. |
| `assets/` | Extracted resources (CHR-RAM, tilemaps, collision map, palettes, sprites, animations, audio descriptors, raw ROM provenance slices). |
| `resource_manifest.json` | Per-resource provenance, source addresses, decoding methods, hashes and completeness. |
| `renders/` | Runtime-rendered checkpoint PNGs (FCEUX presentation RGB palette). |
| `schema_validation.json` | Schema and reference validation results for the delivered IR. |

## What the slice does

From the original game's natural room-0 interactive state (statically derived initial state, equivalent to original `endFrame 899` after the natural boot Start inputs):

- Tick 1–53: Left is held; Dizzy accelerates and walks left while the camera follows and hits the left room boundary.
- Tick 49: A is pressed → jump velocity `0xF0`; animation state `4`. Jumping stops horizontally at the table edge collision.
- Tick 53: Dizzy's overlap box reaches the scripted wall object (`world X $0050`, overlap `y ∈ [141,160] , x ∈ [77,100]`, handler 2 table entry 11). Persistent object flag bit 0 clears (`0xFF → 0xFE`), the pending pickup flag is set, and the object remains visible on the trigger tick (draw-before-overlap).
- Tick 72: Landing on the table top at `screen_y = 144` (collision resolution), grounded flag set.
- Tick 88: Jump animation completes; grounded pickup interception starts animation state `0x1C`.
- Tick 92–95: Pickup animation adds score +2 per step (`0 → 2 → 4 → 6 → 8`).
- Tick 95–151: SFX id 9 is requested every 8 frames during state `0x1C` (8 requests at ticks 95,103,…,151).
- Tick 160–250: Pickup animation ends; idle animation resumes; final state: score 8, flag word `0xFE`, player `world_x=32`, `screen_x=34`, `screen_y=144`, scroll left edge 0, `anim_state=0`.

## Run headless

```powershell
python runtime/run_vertical_slice.py --headless
```

Optional:

```powershell
python runtime/run_vertical_slice.py --headless `
  --game-ir output/semantic-model-v2/phase-8/vertical_slice/game_ir.json `
  --scenario output/semantic-model-v2/phase-8/vertical_slice/scenario.json `
  --render-dir output/semantic-model-v2/phase-8/vertical_slice/renders `
  --trace-out output/semantic-model-v2/phase-8/verification/runtime_trace.json
```

Outputs a deterministic final state hash and event summary. No ROM or emulator is accessed.

## Interactive window (optional pygame)

```powershell
python runtime/run_vertical_slice.py            # live controls: ← → move, Z/Space jump, Enter Start, R reset, Esc quit
python runtime/run_vertical_slice.py --demo     # replay the deterministic slice input in a window
```

The interactive adapter only presents frames rendered from Game IR state and optionally plays a clearly-labelled approximate SFX 9 cue. It is not used for verification.

## Validation

```powershell
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q tests/game_ir
PYTHONPATH=src python tools/game_ir/verify_slice.py
```

See `docs/game-ir/` for the IR specification and `output/semantic-model-v2/phase-8/` reports for full research, differential verification, reproducibility and acceptance details.
