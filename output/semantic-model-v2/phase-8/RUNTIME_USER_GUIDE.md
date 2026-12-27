# Phase 8 — Runtime User Guide

## 1. Requirements

- Python 3.10+ (verified with 3.13.14)
- `jsonschema` (schema validation) — already in `requirements.txt`
- Optional: `pygame` 2.6.x for the interactive window/approximate audio
- **Not required:** original ROM, Ghidra, FCEUX, MesenCE, ROM Inspector analysis modules

## 2. Quick start (headless, no GUI, no ROM)

From the repository root:

```powershell
python runtime/run_vertical_slice.py --headless
```

Expected key results:

- ticks: 250
- final state SHA-256: `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`
- score: 8; flag_word: 254 (0xFE); player_world_x: 32; player_screen_x: 34; player_screen_y: 144
- sound events: `(95,9), (103,9), (111,9), (119,9), (127,9), (135,9), (143,9), (151,9)`
- score events: `(92,2), (93,4), (94,6), (95,8)`
- emit events: `(53, script_object.triggered)`, `(194, hud.refresh)`

Optional outputs:

```powershell
python runtime/run_vertical_slice.py --headless `
  --game-ir output/semantic-model-v2/phase-8/vertical_slice/game_ir.json `
  --scenario output/semantic-model-v2/phase-8/vertical_slice/scenario.json `
  --render-dir output/semantic-model-v2/phase-8/vertical_slice/renders `
  --trace-out output/semantic-model-v2/phase-8/verification/runtime_trace.json
```

## 3. Interactive mode (optional)

```powershell
python runtime/run_vertical_slice.py             # live keyboard control
python runtime/run_vertical_slice.py --demo     # replay deterministic slice input in a window
python runtime/run_vertical_slice.py --demo --frames 120 --scale 3
```

Controls: Left/Right arrows move, Z or Space = A (jump), Enter = Start, R = reset, Esc = quit.
The window draws the independent renderer output. The optional SFX cue is an explicitly approximate presentation tone, not reconstructed APU audio. Use `--no-audio` to disable it.

## 4. Files you need

Only the standalone slice directory is required:

```text
output/semantic-model-v2/phase-8/vertical_slice/
  game_ir.json
  scenario.json
  assets/
  resource_manifest.json
```

The runtime resolves `assets/...` paths relative to the Game IR document. You can copy this directory anywhere and run:

```powershell
python <repo>/runtime/run_vertical_slice.py --headless --game-ir <copied>/game_ir.json --scenario <copied>/scenario.json
```

## 5. Re-running extraction and verification

```powershell
# Re-extract assets from the ROM (static/ROM-only; writes a new manifest)
PYTHONPATH=src python tools/game_ir/extract_assets.py

# Rebuild Game IR + scenario + standalone assets copy
python tools/game_ir/build_vertical_slice.py

# Re-run the natural-input MesenCE reference capture (requires MesenCE path)
python tools/game_ir/run_reference_capture.py

# Re-run differential verification
PYTHONPATH=src python tools/game_ir/verify_slice.py

# Run the tests
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q
```

## 6. Interpreting output

- **Game IR state** contains semantic variables (e.g. `player.world_x`, `player.anim_state`, `score`, `script.flag_word`, `pickup.pending`, `scroll.left_x`). Variables mapped to original NES RAM carry `ram_address`/`ram_address_high`/`ram_mapping` metadata in `game_ir.json`; `docs/game-ir/SEMANTICS.md` defines all operations.
- **Events** are deterministic and tick-numbered. `unresolved_behavior` events (with codes) indicate the slice entered an explicitly out-of-scope branch; none occur in the verified scenario.
- **Renders** use FCEUX RGB presentation palette. `vertical_slice/renders/runtime_frame_XXXX.png` corresponds to scenario tick XXXX. Semantic comparisons in `verification/` use tile identities, OAM records, and palette colour indices, not RGB pixels.

## 7. Limitations

See `game_ir.json` `unresolved`, `docs/game-ir/SEMANTICS.md`, and `ACCEPTANCE_REPORT.md`. The runtime is scoped to the Room 0 vertical slice; it is not a general NES emulator, and it does not synthesize original APU music/SFX waveforms.
