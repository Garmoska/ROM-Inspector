# Reproducibility (Phase 44-47)

```powershell
python tools/game_ir/build_phase44_47_schema.py
python tools/game_ir/build_phase44_47_ir.py
python tools/game_ir/phase44_47_evidence.py
python tools/game_ir/phase44_47_performance.py
python tools/game_ir/phase44_47_finalize.py
python -m pytest -q tests/game_ir/test_phase44_47.py
python -m pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```

New MesenCE captures:
`python tools/game_ir/phase36_39_capture.py --scenario output/semantic-model-v2/phase-44-47/scenarios/<id>.json --out output/semantic-model-v2/phase-44-47/evidence/emulator/<id> --ir output/semantic-model-v2/phase-40-43/game_ir.json`
for `controlled_bank9_controls`, `controlled_bank13_crash_f004_long`, `controlled_bank11_fail_f004_long`.
