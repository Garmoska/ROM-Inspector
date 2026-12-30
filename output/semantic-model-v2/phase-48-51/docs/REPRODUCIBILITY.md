# Phase 48-51 Reproducibility (Game IR v0.22.0)

All commands run from `C:\Leonov\ROM-Inspector-git`.

## Build
```powershell
python tools/game_ir/build_phase48_51_schema.py
python tools/game_ir/build_phase48_51_ir.py
python tools/game_ir/phase48_51_evidence.py
```

## Tests
```powershell
python -m pytest -q tests/game_ir/test_phase48_51.py
python -m pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```

## MesenCE captures (new in Phase 48-51)
The two new captures use the retained Phase 36-39 capture template and runner:
```powershell
python -c "import sys; sys.path.insert(0,'tools/game_ir'); import phase36_39_capture as c; from pathlib import Path; c.run_once(Path('C:/Leonov/mesence-recon/dist/mesen-nightly/Mesen.exe'), Path('output/semantic-model-v2/phase-48-51/scenarios/controlled_bank11_success_forced.json').resolve(), Path('output/semantic-model-v2/phase-48-51/evidence/emulator/controlled_bank11_success_forced').resolve(), 180, Path('output/semantic-model-v2/phase-48-51/game_ir.json').resolve())"
python -c "import sys; sys.path.insert(0,'tools/game_ir'); import phase36_39_capture as c; from pathlib import Path; c.run_once(Path('C:/Leonov/mesence-recon/dist/mesen-nightly/Mesen.exe'), Path('output/semantic-model-v2/phase-48-51/scenarios/controlled_bank14_steering.json').resolve(), Path('output/semantic-model-v2/phase-48-51/evidence/emulator/controlled_bank14_steering').resolve(), 180, Path('output/semantic-model-v2/phase-48-51/game_ir.json').resolve())"
```
Historical captures referenced are read-only in `phase-36-39`, `phase-40-43`, `phase-44-47`.

## Evidence
- `evidence/fa45_decoder_validation.json`
- `evidence/presentation/presentation_comparison.json`
- `evidence/differential_comparison_v022.json`
- `evidence/outcome_validation_v022.json`
- `evidence/determinism_report.json`
- `evidence/performance_report.json`
- `evidence/preservation_check.json`
- `evidence/phase48_51_evidence_index.json`
