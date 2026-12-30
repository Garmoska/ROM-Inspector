# Reproducibility (Phase 40-43)

```powershell
python tools/game_ir/build_phase40_43_schema.py
python tools/game_ir/build_phase40_43_ir.py
python tools/game_ir/build_phase40_43_research.py
python tools/game_ir/phase40_43_cartridge_check.py
python tools/game_ir/phase40_43_validate.py
python tools/game_ir/phase40_43_presentation.py
python tools/game_ir/phase40_43_performance.py
python tools/game_ir/phase40_43_finalize.py
python -m pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```

MesenCE new captures use `tools/game_ir/phase36_39_capture.py --scenario output/semantic-model-v2/phase-40-43/scenarios/<id>.json --out output/semantic-model-v2/phase-40-43/evidence/emulator/<id> --ir output/semantic-model-v2/phase-40-43/game_ir.json` with MesenCE at `../mesence-recon/dist/mesen-nightly/Mesen.exe` (verified deterministic byte-identical replay of Phase 36-39 capture).
