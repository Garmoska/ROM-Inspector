# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project at a glance

Two Python packages live side by side under `src/`:

- **`rom_inspector`** — a research/analysis tool that inspects an NES ROM and writes a Markdown technical report (`output/analysis-run/ROM_ANALYSIS_REPORT.md`), using Ghidra headless and FCEUX as optional external stages.
- **`game_ir`** — a deterministic, data-oriented reconstruction of *The Fantastic Adventures of Dizzy* (NES, mapper 71, 256 KiB PRG, CHR-RAM). A JSON "Game IR" document describes rooms, resources, state variables and behavior programs; the runtime interprets it with exact 8/16-bit integer semantics at 60 Hz ticks. A pygame desktop app on top provides the player-facing game.

The work has proceeded in numbered phases (latest completed: 64–67; phase 68 tests are present). Each phase is additive: it writes a new Game IR version, new tests, a holistic report at the repo root, and preserves every earlier Game IR document byte-identically. The latest report (`PHASE_64_67_HOLISTIC_REPORT.md`) is the best up-to-date status summary; `README.md` covers the ROM analysis PoC and the player app.

## Commands

Everything runs from the repository root with Python 3.10+ (3.13 in use). The package is **not** installed by default; pytest gets `src` via `pyproject.toml` (`pythonpath = ["src"]`). For anything else, either `python -m pip install -e .` or set `PYTHONPATH=src` / `$env:PYTHONPATH="src"` (PowerShell). The `runtime/*.py` launchers insert `src` themselves.

### Tests

```powershell
python -m pytest -q                                  # full suite (800+ tests)
python -m pytest tests/game_ir/test_phase68.py -q    # one phase file
python -m pytest tests/game_ir/test_phase68.py::test_name -q
python -m pytest tests -k "bank" -q
```

- ~21 historical tests (preservation/evidence checks) are expected to fail on this working tree; every phase report records the same failure identities and the rule is **zero new failures**. Do not "fix" historical failures or update historical SHA pins in old tests.
- Many tests read generated artifacts under the gitignored `output/semantic-model-v2/phase-*`, `output/phase-*` and the ROM in `input/` — they are not self-contained in a fresh clone.
- `tests/game_ir/` tests import shared helpers via `from game_ir_fixtures import *`; new phase tests follow the pattern `tests/game_ir/test_phaseNN.py`, add `src` to `sys.path`, and set `SDL_VIDEODRIVER=dummy` / `SDL_AUDIODRIVER=dummy` (see `test_phase64_67.py`, `test_phase68.py`). Tests use synthetic fixtures; never add copyrighted ROM bytes.

### Player desktop application

```powershell
python runtime/run_game.py                       # title screen, Game IR v0.22.2 from release/
python runtime/run_game.py --diagnostics         # JSON version/resource summary, exits
python runtime/run_game.py --max-frames 30 --screenshot out.png --no-audio
python runtime/run_game.py --playability-selftest   # diagnostic mini-game self-test, exits
python runtime/run_game.py --game-ir <historical game_ir.json>   # developer diagnostics
python -m game_ir.presentation                   # same entry point (needs src on PYTHONPATH)
```

`runtime/run_room0_prototype.py` is a backwards-compatible alias of `run_game.py`. Other flags: `--scale N`, `--fullscreen`, `--debug`, `--state-log FILE`, `--data-dir DIR`, `--start-screen title|game|options`. Saves/settings go to `%APPDATA%\DizzyReconstruction` (override with `DIZZY_DATA_DIR` or `--data-dir`). Controls are in `README.md` §0.

### ROM analysis CLI (separate PoC pipeline)

```powershell
$env:PYTHONPATH="src"
python -m rom_inspector analyze --rom ".\input\Game.nes" --output ".\output\analysis-run"
python -m rom_inspector analyze --rom ".\input\Game.nes" --output ".\output\analysis-run-v2" `
    --bank-aware --graphics --static --emulator
```

Exit codes: `0` success (including skipped optional stages), `2` invalid/missing ROM, `1` unexpected. External tools: Ghidra 12.1.4 at `C:\Leonov\ghidra_12.1.4_PUBLIC`, FCEUX in `tools/fceux/fceux64.exe`; missing tools skip only their stage. Run ROM analysis into a **new** output directory. The original `.nes` is opened read-only and hashed before/after each run.

### Game IR build and release

```powershell
python tools/game_ir/build_phase64_67_ir.py       # additive IR builder (source-of-truth for a version)
python -m PyInstaller --noconfirm --clean packaging/dizzy_reconstruction.spec
# -> dist/DizzyReconstruction/DizzyReconstruction.exe
```

Other phase builders/validators/evidence scripts are in `tools/game_ir/` (`build_phase*_ir.py`, `build_phase*_schema.py`, `verify_*`, `phase*_release.py`, `phase*_report.py`). Release validators check the PyInstaller build from a clean directory.

## Architecture

### `rom_inspector` (ROM analysis)

`cli.py` orchestrates stages: `rom_parser.py` (iNES/NES 2.0 header) → `binary_analyzer.py` (layout, entropy, bank map) → `cpu6502.py` + `code_analyzer.py` (recursive-descent 6502) / `ghidra_adapter.py` (headless import/export) / `graphics_analyzer.py` / `emulator_analyzer.py` (FCEUX Lua) → `report_generator.py` (`ROM_ANALYSIS_REPORT.md` + `metadata.json`). Phase-2/13 additions: `address_model.py`, `mapper_profile.py`, `bank_resolver.py`, `bank_trace.py`, `semantic_model_v2.py` (schema `semantic_model_v2.schema.json`), `room_architecture.py`, `room_extraction.py`, CHR-RAM verifier/scenario/timeline modules, `cdl.py`. Deterministic analysis needs no LLM; evidence is classified (confirmed / inferred / hypothesized / unknown) and must not be overstated.

### `game_ir` (reconstructed game)

#### Layered pipeline

1. **`loader/`** — `load_game_ir()` selects the schema for `ir_version` (`src/game_ir/schema/game-ir*.schema.json`; supports `0.8.x`–`0.22.x`), validates with `jsonschema` (Draft 2020-12, `additionalProperties: false`), then validates semantic references.
2. **`systems/resources.py`** — `ResourceManager` loads and SHA-256/length-verifies assets (`assets/` relative to the IR, `project.asset_base_dir`) and exposes tilemaps, palettes, metasprites, animation scripts, tables, files.
3. **`runtime/engine.py`** — `Engine` interprets `behaviors.tick`/`procedures` instruction programs (`set`, `add`, `if`, `while`, `call`, `emit`, `scroll_stream`, `collision_pixel`, `score_add`, `meter_*`, `play_sfx`, …) over typed `u8`/`u16` state variables. One step = one 60 Hz tick; guards `MAX_WHILE=10000`, `MAX_CALL_DEPTH=64`. `engine_mg_v22.py` (`MinigameV22Mixin`), `mg_scroll.py`, `rom_constants_mg.py` hold the five mini-game runtimes; `event_log.py` is the bounded consumer-safe event buffer; APU writes come from `systems/audio_driver.py` (`ApuDriverCore`).
4. **`systems/`** — `render.py` (pure Python software renderer + semantic OAM, no pygame/Pillow), `audio.py`, `apu_synth.py` (NES APU synthesizer fed by `apu.register_write` events), `event_index.py`, `resources.py`.
5. **`presentation/`** — `Room0Session` glues document + resources + engine + renderer + `FixedStepScheduler` (no game logic here; every tick is `Engine.step`), `renderer.py`/`renderer_v15.py`, `presentation_model*.py`, `game_app.py` (`GameApplication`: title/options/pause/save/settings/audio/input lifecycle), `input_adapter.py`/`controller.py`, `savegame.py`/`settings.py`/`storage.py`, `overlay.py`, `playability.py` (diagnostic self-test).
6. **`adapters/headless.py`** — deterministic scenario runner for tests/verification.

### Game IR document & versioning rules

- Game IR is language-independent JSON: no host expressions in IR; behavior lives in generic/domain instructions whose normative semantics are in `docs/game-ir/SEMANTICS.md`; design in `docs/game-ir/GAME_IR_DESIGN.md`; asset encodings in `docs/game-ir/RESOURCE_FORMATS.md`.
- **Versions are additive.** Never edit an older release IR/schema or old phase outputs. A new version is built by copying the previous `release/game_ir*` document in a `tools/game_ir/build_phase*_ir.py` script, applying changes, and writing both `output/semantic-model-v2/phase-X/game_ir.json` and `release/game_ir_<ver>/` (assets copied). Current default: `release/game_ir_0_22_2/game_ir.json` (v0.22.2, SHA-256 `998c1b13…`); `release/game_ir_0_22_1/` (v0.22.1) and `release/game_ir/` (v0.22.0) must stay byte-identical. `game_app.default_release_game_ir_path()` pins the default.
- Gameplay behavior belongs in the IR/engine (`runtime/engine*.py`); presentation only renders state. Fixes cite ROM addresses and differential evidence from MesenCE captures (reference emulator setup at `C:\Leonov\mesence-recon`, evidence under `output/phase-*`).
- The release bundle includes `release/` (IR + `assets/` + `config/`) and schemas, never the `.nes`, ROM analysis code, or `output/`.

## Invariants and gotchas

- `tests/game_ir/test_preservation.py::test_runtime_has_no_rom_or_emulator_dependency` forbids the strings `rom_inspector`, `Mesen`/`mesen`, `fceux`/`FCEUX`, `.nes`, `Fantastic Adventures` anywhere in `src/game_ir/**/*.py` and `runtime/run_vertical_slice.py`. The `game_ir` runtime must not import ROM analysis, an emulator, Ghidra, or the input ROM.
- The input ROM (`input/*.nes`, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`) and ROM-derived assets are copyrighted: `.gitignore` excludes `input/*.nes`, `output/`, `dist/`, and `tools/fceux/*`. Do not stage them. Tests that hash the ROM assert it is unchanged.
- `release/**` copies are preservation targets; `test_phase52_55_*`, `test_phase56_59.py`, `test_phase60_63.py`, `test_phase64_67.py` pin historical SHAs and version strings — additive test updates are fine, changing expected old hashes is not.
- The application must never silently fall back to the old v0.15 prototype; missing resources/IR fail loudly.
- Phase workflow conventions visible across phase reports: work stays on branch `develop`, phase reports state that no `git add/commit/push/reset/rebase` was performed, and the working tree carries uncommitted prior phase work — do not commit or rewrite history unless explicitly asked.
- Windows is the primary platform (PowerShell; Bash tool also works). Use `os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")` and dummy SDL drivers in headless tests.
