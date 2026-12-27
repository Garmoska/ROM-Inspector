# Phase 15 — Interactive Room 0 Prototype Package

**Run from the repository root:**

```powershell
python runtime/run_room0_prototype.py
```

Optional flags: `--debug`, `--scale 3`, `--no-audio`, `--game-ir <path>`,
`--max-frames N --screenshot out.png`.

**Controls:** `←`/`→` move · `Z` or `Space` jump (NES A) · `X` action/interact (NES B) ·
`Enter` start (edge-press) · `R` restart · `F3`/`` ` `` debug overlay · `Esc` quit.

## Package index

- `PHASE_15_IMPLEMENTATION_REPORT.md` — full Phase 15 engineering report
- `PHASE_15_HOLISTIC_REPORT.md` — holistic assessment, gate/evidence overview and next steps
- `docs/RUNTIME_INTEGRATION.md` — discovered runtime APIs and integration architecture
- `docs/CONTROLS_AND_LAUNCH.md` — launch instructions, keyboard mapping, error handling
- `discrepancy_register.md` / `.json` — 13 classified discrepancies (fixed/documented/missing data)
- `screenshots/` — 8 prototype screenshots (3×, overlay on/off, interaction, restart)
- `evidence/` — FCEUX reference captures, comparison JSON, prototype renders, visual composites,
  test/regression logs, preservation check, screenshot manifest
- `scenarios/` — 5 reproducible scenario definitions (initial, right, left, jump, key interaction)
- `quality-gates/` — QG-01 … QG-24 results and `quality_gates.json` (22 PASS, 2 PARTIAL)
- `artifact_manifest.json` — SHA-256/size manifest of all Phase 15 deliverables and new source files

**Implementation files (outside this folder):**

- `runtime/run_room0_prototype.py`
- `src/game_ir/presentation/{__init__,__main__,input_adapter,scheduler,renderer,overlay,session,app}.py`
- `tests/game_ir/test_phase15_{input,scheduler,renderer,runtime,app_launch}.py`
- `tools/game_ir/capture_phase15.lua.tmpl`,
  `tools/game_ir/phase15_{fceux_capture,validate,capture_prototype,build_evidence}.py`

Game IR v0.13.0, extracted assets, historical baselines/reports/tests and the historical renderer
were not modified.
