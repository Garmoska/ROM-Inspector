# Phase 9 — Implementation Preflight

**Date:** 2026-12-25  
**Repository:** `C:\Leonov\rom-inspector` (not a Git worktree; file-hash preservation used)  
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged)

## 1. Repository state inspected

- Phase 8 implementation and full `PHASE8_HOLISTIC_REPORT.md` read.
- `src/game_ir/`: loader, engine, resource manager, renderer, audio, adapters; Game IR v0.8.0 schema copy.
- `runtime/run_vertical_slice.py`; Phase 8 builder (`tools/game_ir/build_vertical_slice.py`), extraction (`extract_assets.py`), capture (`run_reference_capture.py`, `capture_reference.lua.tmpl`), verifier (`verify_slice.py`).
- Phase 8 artifacts: `vertical_slice/` (Game IR, 20 assets, scenario, renders), `verification/reference/` (1,150 frames, 75 artifacts), `verification/comparison_results.json`, preservation baseline for 1,146 files.
- Phase 5–7 artifacts: 50 room headers, 13 descriptor tables, 50 maps, 297 inline CHR entries, 332 T02 entries, 64 T13 records, 50 exit lists, 31 scripted transitions; Room 0x0E CHR reconstruction `chr_ram_reconstruction.room_0E.bin` SHA-256 `71cb66cb…`; Phase 5–7 counts 182 protected artifacts as recorded in Phase 8 baseline.

## 2. Environment

- OS: Windows 11 Pro 10.0.26300; PowerShell 5.1 and Git Bash available.
- Python 3.13.14; jsonschema 4.26.0; pytest 9.1.1; Pillow 12.3.0.
- MesenCE 2.2.1 at `../mesence-recon/dist/mesen-nightly/Mesen.exe` (headless `--testRunner` captures verified).
- FCEUX 2.8.1 available under `tools/fceux/` (presentation palette only used by prior phases).
- Ghidra not required; no ROM-analysis modules imported by runtime.

## 3. Baseline tests and runtime

- `python -m pytest -p no:cacheprovider --override-ini addopts= -q`: **300 passed** (Phase 8 recorded baseline 300).
- `python runtime/run_vertical_slice.py --headless`: ticks 250, final state SHA-256 `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`, score 8, flag 254, world X 32, screen X 34, Y 144, 8 SFX-9 events, 4 score events.
- Phase 8 Game IR SHA-256 `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a`; Phase 8 report SHA-256 `ade38728891f0de248c7bdf5ac5cc5fe4c04cbd776ab5ff8f01cc80231d5a020`.

## 4. Phase 9 preservation baseline

`preservation_baseline.sha256.json` records **1,410** pre-existing files and **414** Phase 5–8 output artifacts, excluding `__pycache__/`, `.pytest_cache/`, `*.pyc`, `output/semantic-model-v2/phase-9/`, `docs/phase-9/`. Protected: ROM, all Phase 5–8 output artifacts, Phase 8 Game IR/report, existing evidence/schema until explicit documented extension.

## 5. Initial investigation findings (before implementation)

- Room 0 right side contains the exit door; scripted transition record 0 (`$A5E1`) targets Room 0x0E at trigger X 430 / Y 170 with visited flag `$073D[0]`.
- The door requires the key from the beam T13 object (record 9, world X 100, Y 40) to be picked up, carried through the inventory queue, and used at the door (`$8BC0/$8C80` sets `$073D[0]` and scores +2). A second B press then transitions.
- **Natural reachability was proven experimentally** with closed-loop controller input (probe-06): Room 0x0E reached at original frame 1571 with no state/RAM injection. Phase 7's state-injected harness is not needed.
- The transition uses the ordinary room-change load path, not the new-game transition path. CHR after load (frames 1590+) equals the Phase 7 static Room 0x0E reconstruction `71cb66cb…`.
- New GPU/IR gaps identified: T13 world objects, inventory queue/item use, scripted scene transition, blocking multi-tick room load, multi-scene resources/rendering, 16-bit left-edge sync and low-byte collision-direction comparison, and the `$0582` vs HUD-life-icon semantic correction.

## 6. Isolation and change management

- All new artifacts under `output/semantic-model-v2/phase-9/` and `docs/phase-9/`; new additive sources include `src/game_ir` extensions, `runtime/run_phase9.py`, `tools/game_ir/extract_phase9_assets.py`, `tools/game_ir/build_phase9.py`, `tools/game_ir/run_phase9_reference_capture.py`, `tools/game_ir/capture_phase9.lua.tmpl`, `tools/game_ir/verify_phase9.py`, `tests/game_ir/test_phase9_*.py`.
- Shared Phase 8 IR infrastructure extended additively; exact modified-file allowlist is verified in `preservation_verification.json` and never includes Phase 5–8 output artifacts or ROM.
