# Phase 10 Game IR v0.10.0 vertical slice

- `game_ir.json` — Game IR v0.10.0 (Room 0 key/door → Room 0x0E T02/T13 exploration → return to Room 0). Built deterministically by `tools/game_ir/build_phase10.py` from the frozen Phase 9 v0.9.0 document plus ROM-derived Phase 10 assets.
- `scenario.json` — 2001-tick natural-input scenario (tick k ↔ original endFrame 899+k). Built by `tools/game_ir/build_phase10_scenario.py`.
- `resource_manifest.json` + `assets/` — 44 ROM-extracted resources (33 reused byte-for-byte from Phase 9 + 8 tables + 3 decoded metadata files). Re-extract with:
  `python tools/game_ir/extract_assets.py --out-root <dir>` then `extract_phase9_assets.py --out-root <dir>` then `extract_phase10_assets.py --out-root <dir>`.
- `renders/` — runtime PNG renders at the scenario checkpoints (presentation only; verified separately against captured nametable/OAM/palette snapshots).

Run:
```
python runtime/run_phase10.py --headless --validate-only
python runtime/run_phase10.py --headless
```
Expected `final_state_sha256`: `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`.
