# Phase 16-19 — Room 0 HUD/Raster Reconstruction, Dynamic Door PPU Updates, Game IR v0.14.0

**Authoritative report:** [`PHASE_16_19_HOLISTIC_REPORT.md`](PHASE_16_19_HOLISTIC_REPORT.md)

## Quick navigation
| Path | Contents |
|---|---|
| `game_ir.json` | Additive Game IR **v0.14.0** (v0.13.0 preserved at `../phase-14/vertical_slice/game_ir.json`) |
| `schema/game-ir-0.14.schema.json` | Additive v0.14 schema (historical v0.13 schema untouched) |
| `assets/` | Byte-identical copy of v0.13 assets + `hud_raster_tiles.bin`, `hud_raster_attributes.bin`, `palettes/hud_raster.json`, `palettes/room0_sprites_nmi.json` |
| `reconstructed/hud/`, `raster/`, `door/`, `auxiliary/` | Machine-readable reconstructed presentation data with evidence |
| `scenarios/` | 6 natural-input validation scenarios `s0_initial` … `s5_room_transition` |
| `evidence/fceux_reference/` | New FCEUX 2.8.1 natural-input captures (RAM, screenshots, OAM, PPU dumps) |
| `evidence/comparison/` | Differential state/tilemap/OAM/pixel JSON reports + `summary.json` |
| `evidence/pixel_validation/` | Reference/prototype/diff/side-by-side PNGs per checkpoint |
| `evidence/determinism_report.json`, `v013_v014_engine_equivalence.json`, `legacy_renderer_equivalence.json` | Determinism and compatibility evidence |
| `evidence/ppu_write_trace/` | FCEUX PPU register-write trace + raster analysis |
| `evidence/real_window/` | Real desktop-window test screenshots/result |
| `evidence/test_results.json`, `pytest_*.xml/.log` | Test evidence |
| `quality_gates/` | Quality gate register (machine + human readable) |
| `discrepancy_register.json/.md` | Discrepancy register |
| `docs/` | Runtime integration and controls/launch/manual test docs |
| `artifact_manifest.json` | SHA-256/size manifest for all package and implementation files |

## Launch
```powershell
python runtime/run_room0_prototype.py
python runtime/run_room0_prototype.py --debug --scale 3
```
The prototype now defaults to Game IR **v0.14.0**; the historical v0.13.0 IR remains loadable with `--game-ir output/semantic-model-v2/phase-14/vertical_slice/game_ir.json`. See `docs/CONTROLS_AND_LAUNCH.md`.
