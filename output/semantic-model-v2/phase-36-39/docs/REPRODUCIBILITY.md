# Reproducibility (Phase 36-39)

```
python tools/game_ir/build_phase36_39_schema.py
python tools/game_ir/build_phase36_39_ir.py
python tools/game_ir/phase36_39_scenarios.py
# for each scenario in scenarios/_index.json:
python tools/game_ir/phase36_39_capture.py --scenario output/semantic-model-v2/phase-36-39/scenarios/<id>.json --out output/semantic-model-v2/phase-36-39/evidence/emulator/<id>
python tools/game_ir/phase36_39_validate.py compare
python tools/game_ir/phase36_39_evidence.py
python tools/game_ir/phase36_39_performance.py
python tools/game_ir/phase36_39_finalize.py
```

MesenCE: `../mesence-recon/dist/mesen-nightly/Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings
--enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <ROM>`. Tick 0 = endFrame frame 899;
boot Start windows 620-623 and 820-823; controller-input-only vs controlled_entry_direct_state_injection
classification is stored in every scenario and capture manifest. All captures include ROM SHA-256,
emulator path/hash/command, injection count, state field address list, event addresses, checkpoint artifact
hashes and IR hash.

Tests:
```
pytest -q tests/game_ir/test_phase36_39_*.py
pytest -q tests --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```
