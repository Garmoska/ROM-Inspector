# Phase 9 Game IR v0.9.0 Vertical Slice — Room 0 Key/Door → Room 0x0E

- `game_ir.json` — normative v0.9.0 multi-scene IR (Room 0 + Room 0x0E), 95 variables, 16 procedures, 18 resource references.
- `scenario.json` — 850-tick fixed natural controller input script (tick k ↔ original frame 899+k).
- `assets/` — 33 extracted resources (20 reused Room 0 + 13 Room 0x0E/SFX additions), verified against `resource_manifest.json`.
- `renders/` — runtime PNG checkpoints (ticks 0, 576, 671, 691, 800, 850).

Run:
```powershell
python runtime/run_phase9.py --headless
python runtime/run_phase9.py --headless --render-dir output/semantic-model-v2/phase-9/vertical_slice/renders
PYTHONPATH=src python tools/game_ir/verify_phase9.py
```
Expected final state: Room 0x0E, world X 720, screen (128,184), score 12, visited flag 0 = 1, room ready = 1, scroll left 592 / map 26 / ring 34 / fine 16, final state SHA-256 `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358`.

The Phase 8 v0.8.0 artifact under `output/semantic-model-v2/phase-8/` is preserved unmodified and remains executable through `runtime/run_vertical_slice.py`.
