# Phase 8 — Reproducibility Guide

## 1. Environment used

| Component | Version / path | Notes |
|---|---|---|
| OS | Windows 11 Pro (10.0.26300), Git Bash + PowerShell | Repository is not a Git worktree. |
| Python | 3.13.14 | Standard library + dependencies below. |
| jsonschema | 4.26.0 | Draft 2020-12 schema validation. |
| pytest | 9.1.1 | Tests. |
| Pillow | 12.3.0 | Present in environment; not required by the independent runtime (PNG writer uses stdlib `zlib`/`struct`). |
| pygame | 2.6.1 | Optional interactive presentation adapter only; not needed for headless/tests. |
| MesenCE | 2.2.1 (`../mesence-recon/dist/mesen-nightly/Mesen.exe`, exe SHA-256 prefix `ad982b4613e8847b`, core DLL prefix `e231c3f7ab496aed`) | Original-game reference capture only. Invoked with `--doNotSaveSettings`. |
| FCEUX | 2.8.1 (`tools/fceux/fceux64.exe`) | Not required by Phase 8 scripts; `tools/fceux/palettes/FCEUX.pal` is used as presentation RGB palette only. |
| Ghidra | 12.1.4 (`C:/Leonov/ghidra_12.1.4_PUBLIC`) | Available; not invoked in Phase 8. |
| Java | Eclipse Adoptium JDK 21 | Not invoked in Phase 8. |
| Source ROM | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`, read-only. |

All artifacts under `output/semantic-model-v2/phase-8/` are generated from the ROM, the static Phase 7 baseline data, and (for validation only) MesenCE natural-input reference captures. No capture byte is used as reconstruction input.

## 2. One-command checks

Run from `C:\Leonov\rom-inspector`:

```powershell
# 1) Full test suite (existing 276 + Phase 8: 24 = 300 expected)
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q

# 2) Independent headless runtime (no ROM/emulator)
python runtime/run_vertical_slice.py --headless

# 3) Differential verification against the shipped reference capture
PYTHONPATH=src python tools/game_ir/verify_slice.py
```

Expected headless output summary: ticks 250; final state SHA-256 `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140`; score 8; flag_word 254; player world_x 32, screen_x 34, screen_y 144; sounds `(95,9)`…`(151,9)`; score events `(92,2),(93,4),(94,6),(95,8)`; emits `(53, script_object.triggered)`, `(194, hud.refresh)`.

## 3. Full reproduction procedure

### 3.1 Resource extraction (ROM-only)

```powershell
PYTHONPATH=src python tools/game_ir/extract_assets.py
```

Writes `output/semantic-model-v2/phase-8/assets/` (20 files) and `resource_manifest.json` (source ROM hash, bank/CPU/offset provenance, decoding methods, SHA-256 per file). Verified deterministic: rerunning into an isolated directory reproduces every file byte-for-byte (`tests/game_ir/test_extraction.py`). The CHR asset is the frozen Phase 7 static room-0 reconstruction (`chr_ram_reconstruction.room0_regression.bin`, SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`).

### 3.2 Build Game IR + scenario + standalone slice

```powershell
python tools/game_ir/build_vertical_slice.py
```

Copies `assets/` into `vertical_slice/assets/`, writes `vertical_slice/game_ir.json` (IR v0.8.0, SHA-256 `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a`), `vertical_slice/scenario.json`, and `vertical_slice/resource_manifest.json`. Determinism test: rebuilding into an isolated directory matches the shipped `game_ir.json`, `scenario.json` and manifest byte-for-byte.

### 3.3 Original-game natural-input reference capture

```powershell
python tools/game_ir/run_reference_capture.py
```

Generates `verification/reference/capture.lua` from `tools/game_ir/capture_reference.lua.tmpl`, runs:

```text
<Mesen.exe> --testRunner --timeout=180 --doNotSaveSettings --enableStdout \
  --debug.scriptWindow.allowIoOsAccess=true capture.lua <ROM>
```

Input schedule (emulator frames): Start 620–623, Start 820–823, Left 900–952, A 948–952; max frame 1150. No memory/state injection. Checkpoint frames 899, 900, 901, 948, 952, 971, 987, 991, 994, 1019, 1059, 1093, 1101, 1149 save OAM, palette, physical/PPU nametables, full RAM; CHR at 899 and 1149. `reference_manifest.json` lists every artifact hash.

Reproducibility evidence: the same input schedule was executed in two independent MesenCE processes (exploratory `captures/ref-explore-06/` and official `verification/reference/`). All common state fields for frames 1..1150 are identical; the official capture additionally records `$0582` (lives). `verification/original_reference_manifest.json` records the common-field determinism check.

### 3.4 Differential verification

```powershell
PYTHONPATH=src python tools/game_ir/verify_slice.py
```

Replays the scenario with the independent engine starting from IR initial values, maps semantic variables to original RAM fields (plus decoded 4-digit score), compares all 251 ticks, extracts and compares original/runtime events, matches OAM blocks at checkpoints, and compares CHR, background/HUD tiles/attributes, and palettes against the frame-899 reference. Writes `comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`, `input_sequence.json`, `checkpoints.json`, `original_reference_manifest.json`, `runtime_states.ndjson`, and `vertical_slice/renders/*.png`.

Expected: state checks 11,295 / mismatches 0; events match; OAM match; graphics semantic match; `all_mandatory_checks_match: true`.

### 3.5 Schema validation and examples

```powershell
python runtime/run_vertical_slice.py --headless --ticks 1   # also exercises loader validation
```

`vertical_slice/schema_validation.json` records zero JSON Schema errors and zero semantic reference errors for `vertical_slice/game_ir.json`, and zero schema errors for `docs/game-ir/examples/minimal_game_ir.json`. The schema copies in `docs/game-ir/` and `src/game_ir/schema/` are byte-identical.

### 3.6 Preservation verification

`preservation_baseline.sha256.json` (1,146 pre-existing files, excluding caches and `output/semantic-model-v2/phase-8/`) is checked by `tests/game_ir/test_preservation.py` and recorded in `preservation_verification.json`:

- 1,146/1,146 baseline files unchanged; 0 modified, 0 missing;
- 182/182 Phase 5–7 artifacts unchanged;
- frozen Phase 6 engine `src/rom_inspector/chr_ram_timeline.py` unchanged;
- ROM SHA-256 unchanged;
- all new files enumerated in `new_files.sha256.json`.

To verify independently without pytest, recompute SHA-256 for each path in `preservation_baseline.sha256.json` and compare.

## 4. Determinism notes

- Gameplay/rendering use integer arithmetic only; no wall clock, randomness or host-language iteration-order dependence.
- JSON builders use stable ordering (`sort_keys=True` for manifests/models where applicable; fixed construction order for `game_ir.json`/`scenario.json`).
- PNG rendering uses deterministic zlib compression; runtime state hash excludes ephemeral scratch variables.
- Emulator capture artifacts are deterministic across independent runs on this machine/emulator build (verified on all common fields; events counts/timing identical).
- Tests do not require a GUI or audio device; the pygame adapter is tested only with `SDL_VIDEODRIVER=dummy` if invoked manually.

## 5. Isolation and safety

All Phase 8 new outputs are under `output/semantic-model-v2/phase-8/`; additive source/docs/tests/tools/runtime paths are new files only. No original ROM, capture, Phase 5–7 artifact, or external experiment directory was modified. MesenCE wrote only to the Phase 8 verification reference directory. The original ROM was opened read-only by extraction and by the emulator.
