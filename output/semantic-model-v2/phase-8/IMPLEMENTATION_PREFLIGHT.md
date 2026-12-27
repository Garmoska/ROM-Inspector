# Phase 8 — Implementation Preflight

**Status: PASSED** (no blocker; all protected inputs verified and outputs isolated)

Date: 2026-12-25
Repository: `C:\Leonov\rom-inspector` (not a Git worktree)
Phase 8 output root: `output/semantic-model-v2/phase-8/`

## 1. Original ROM

| Property | Value |
|---|---|
| Path | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` |
| SHA-256 (measured) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Expected SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Match | **YES** |
| Format | NES 2.0, mapper 71 submapper 0, 16 × 16 KiB PRG, CHR-RAM 8 KiB |

The ROM was read-only throughout; no file in `input/` was written.

## 2. Preservation baseline (all pre-existing repository files)

A new SHA-256 baseline was generated for every pre-existing repository file, excluding only
documented caches (`__pycache__/`, `.pytest_cache/`, `*.pyc`) and the new Phase 8 output directory:

- Baseline manifest: `output/semantic-model-v2/phase-8/preservation_baseline.sha256.json`
- Files covered: **1146**
- Protected Phase 5–7 artifacts covered (subset): **182** files
- ROM covered and matching: **YES**

Key protected hashes:

| Artifact | SHA-256 |
|---|---|
| ROM | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| `output/semantic-model-v2/phase-7/semantic_model.v2.phase7.json` | `5112c9eb5458096e88f9eb3da2936119ed2b80f49e4bd162e875f8315c106dc1` |
| `output/semantic-model-v2/phase-7/ACCEPTANCE_REPORT.md` | `bf415aac02182727dac5993b89dbe4264e2ea7ac1f6e7ce52b691775d3c5c951` |

The Phase 6 temporal CHR engine (`src/rom_inspector/chr_ram_timeline.py` and all Phase 5/6/7 source,
tests, models, schemas, reports and capture artifacts) is treated as frozen and will not be modified.

## 3. Existing test baseline

Command (bytecode/cache disabled):

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q
```

Result: **276 passed, 0 failed** (203 earlier baseline + 73 Phase 7 tests), matching
`output/semantic-model-v2/phase-7/test_results.phase7.json` (`total_passed: 276`).

## 4. Phase 7 semantic model validity

- `semantic_model.v2.phase7.json` validated against `semantic_model.v2.phase7.schema.json`
  (JSON Schema Draft 2020-12, `jsonschema`): **0 validation errors**.
- Phase 7 acceptance report reports overall `PASSED`; room-0 CHR regression: 31 operations,
  31,648 writes, 8,192 known bytes, 0 capture mismatches; natural gameplay reachability of
  room 0x0E remains explicitly unestablished (not relied on here).

## 5. Tool availability

| Tool | Path | Status |
|---|---|---|
| Python | 3.13.14 (Pillow 12.3.0, jsonschema, pytest 9.1.1, pygame 2.6.1) | available |
| MesenCE 2.2.1 | `../mesence-recon/dist/mesen-nightly/Mesen.exe` (sha256 prefix `ad982b4613e8847b`) | available |
| FCEUX 2.8.1 | `tools/fceux/fceux64.exe` (sha256 prefix `cda1246b736d24b4`) | available |
| Ghidra 12.1.4 | `C:/Leonov/ghidra_12.1.4_PUBLIC` | available (not required: no project loaded) |
| Java 21 | Eclipse Adoptium JDK 21 | available |

MesenCE was verified headless with `--testRunner --doNotSaveSettings --enableStdout
--debug.scriptWindow.allowIoOsAccess=true <script.lua> <rom.nes>`; a smoke capture wrote
per-frame RAM state successfully to an isolated Phase 8 directory.

## 6. Input artifacts

All referenced inputs exist and hash-match the baseline: input ROM, Phase 5/6/7 models and schemas,
`room_descriptor_inventory.json`, `room_chr_catalog_static.json`, `runtime_capture_manifest.phase7.json`,
Phase 7 capture artifacts, and historical analysis outputs used as static/observational evidence.
No input artifact is missing.

## 7. Output isolation

All Phase 8 artifacts are written under `output/semantic-model-v2/phase-8/` (reports, docs,
experiments/captures, work files, vertical slice, runtime, verification). New source code will live
in new additive packages (`src/game_ir/`, `runtime/`, `tools/game_ir/`, `tests/game_ir/`) and new docs
under `docs/game-ir/`. No pre-existing path is targeted for overwrite.

## 8. Reproducible original-game scenario

Verified: MesenCE runs the original ROM headless and reproduces the known room-0 boot trajectory
(natural input script: Start 620–623, Start 820–823, then neutral input). At end of frame 850 the
observed state matches Phase 5/7 evidence: room `$93=0`, camera `$9C/$9D=$00A0`, player screen
`$A2/$A3=$80/$B0`, scroll offset `$03BB/$03BC=$0020/$0000`, object flags `$0774=0xFF`.

A natural-input exploration (Left input, then jump) reproduced deterministic room-0 movement,
jumping, floor/table collision, camera scrolling and a scripted object pickup (flag `$0774`
cleared, animation state `$1C`, score ticks, SFX request 9). These observations are captured as
independent validation evidence only; no runtime capture byte is used as reconstruction input.

## 9. Preflight gate

| Gate item | Result |
|---|---|
| ROM hash matches | PASS |
| Protected Phase 5–7 hashes recorded | PASS |
| Existing tests pass (276/276) | PASS |
| Phase 7 model validates | PASS |
| Emulator and capture tools available | PASS |
| All referenced input artifacts available | PASS |
| All new outputs isolated under Phase 8/new additive paths | PASS |
| Reproducible original-game scenario executable | PASS |
| No critical ambiguity threatens data integrity | PASS |

**Proceeding autonomously to Part II.**
