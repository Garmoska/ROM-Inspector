# Phase 20–23 — Room 0 Completion, Multi-Room Presentation & World Validation

Authoritative report: [`PHASE_20_23_HOLISTIC_REPORT.md`](PHASE_20_23_HOLISTIC_REPORT.md)

## What this package contains

- `game_ir.json` — additive **Game IR v0.15.0** (SHA-256
  `78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9`),
  immutable v0.14.0 baseline preserved; schema `schema/game-ir-0.15.schema.json`
  (also at `src/game_ir/schema/`).
- `assets/` — copied byte-identical Phase 16–19 assets + new block maps/raw
  references and room CHR/palette/tilemap/mapping data for Rooms 0x0E/0x0D/0x0F.
- `reconstructed/` — declarative presentation config summaries:
  `presentation/multi_room_presentation.json`, `presentation/priority_pass.json`,
  `meter_hud/meter_hud.json`, `rooms/room_<id>.json`.
- `scenarios/` — natural-input FCEUX scenarios `s0..s6`, `m1..m4`.
- `evidence/fceux_reference/` — natural FCEUX captures (RAM, state, OAM,
  nametable, palette, screenshots, per-capture manifest SHA-256).
- `evidence/comparison/` — differential validation reports (state/OAM/NT/palette/
  pixels), `summary.json`, aligned Phase 12 MesenCE supplementary validation,
  meter HUD summary.
- `evidence/pixel_validation/` — prototype frames, diff masks and side-by-side
  images per checkpoint.
- `evidence/ppu_write_trace/raster_analysis.json` — scanline-192 timing analysis.
- `evidence/determinism_report.json`, `evidence/legacy_renderer_equivalence.json`
  — determinism and backward-compatibility evidence.
- `evidence/real_window/` — genuine SDL desktop-window adaptive OS-input logs,
  state log, screenshots, result JSON.
- `evidence/tests/` — pytest logs/JUnit XML and `test_results.json`.
- `evidence/preservation_check.json`, `evidence/presentation_evidence_index.json`,
  `evidence/room_selection.json`.
- `quality_gates/` — machine-readable `quality_gates.json` + individual QG JSONs
  and human-readable `QUALITY_GATE_REPORT.md`.
- `discrepancy_register.json` / `.md` — classified discrepancies and limitations.
- `artifact_manifest.json` — SHA-256/size/description manifest of all package files.
- `audit/independent_holistic_audit.md` — independent final review.
- `docs/` — launch/controls, multi-room runtime, validation/reproduction,
  meter HUD investigation, scanline-192 timing.

## Quick start

```powershell
python runtime/run_room0_prototype.py
```

Supported rooms: Room 0 plus Rooms 0x0E, 0x0D, 0x0F (naturally reachable closed
set from Room 0 via modeled transitions). v0.13.0 and v0.14.0 remain explicitly
launchable with `--game-ir`; historical packages untouched.
