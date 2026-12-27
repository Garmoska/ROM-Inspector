# Phase 8 — Preservation Scope and New Files

## Protected pre-existing repository (baseline)

`preservation_baseline.sha256.json` records the SHA-256 and size of every pre-existing repository file at Phase 8 start (excluding documented caches and the new Phase 8 output directory):

- **1,146** files covered (includes **182** Phase 5–7 output artifacts under `output/semantic-model-v2/phase-5/`, `phase-6/`, `phase-7/`, all Phase 5–7 source modules and tests, all earlier analysis runs, captures and docs).
- Excluded: `__pycache__/`, `.pytest_cache/`, `*.pyc`, `output/semantic-model-v2/phase-8/`.
- The original ROM (`input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`) is covered and verified unchanged.
- The frozen Phase 6 CHR temporal engine (`src/rom_inspector/chr_ram_timeline.py`), Phase 5/6/7 modules, tests, models, schemas, reports and capture artifacts were not modified.
- `tools/fceux/` configuration was not modified; MesenCE runs used `--doNotSaveSettings` and wrote only inside the Phase 8 output directory.

Verification results and the exact hash of every baseline file are in `preservation_verification.json`.

## New additive files (Phase 8)

All new files are additive and live under:

- `output/semantic-model-v2/phase-8/` — all Phase 8 reports, work/calibration artifacts, exploratory captures, reference capture, verification artifacts, extracted assets, vertical slice, renders.
- `docs/game-ir/` — Game IR design, schema, semantics, resource formats, examples.
- `src/game_ir/` — independent Game IR runtime package and copy of the schema.
- `runtime/` — launch entry point (`run_vertical_slice.py`).
- `tools/game_ir/` — deterministic extraction (`extract_assets.py`), IR builder (`build_vertical_slice.py`), reference capture runner/script template (`run_reference_capture.py`, `capture_reference.lua.tmpl`), differential verification (`verify_slice.py`).
- `tests/game_ir/` — automated tests for extraction, Game IR, runtime, differential verification, preservation.

No pre-existing file was edited, renamed, deleted or overwritten. The complete new-file list with SHA-256 hashes is generated in `new_files.sha256.json` (all files created outside the excluded cache patterns; includes Phase 8 outputs and additive source/docs/tests/tools/runtime files).
