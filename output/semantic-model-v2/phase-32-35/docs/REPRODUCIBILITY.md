# Reproducibility





## Rebuild IR and schema


```


python tools/game_ir/build_phase32_35_schema.py


python tools/game_ir/build_phase32_35_ir.py


```





## Scenarios and emulator captures


```


python tools/game_ir/phase32_35_scenarios.py


python tools/game_ir/phase32_35_capture.py --scenario output/semantic-model-v2/phase-32-35/scenarios/<scenario>.json --out <dir>


```


Captures use MesenCE `--testRunner` with hard timeout, ROM SHA-256 checked in manifests,


tick 0 = endFrame frame 899, boot Start windows frames 620--623 and 820--823.


`natural_route_n1_0_to_0x2F.json` is controller-input-only (`injection_count == 0`).


Controlled-entry scenarios explicitly declare `controlled_entry_direct_state_injection`.


MesenCE state at tick 0 equals engine initial state; engine step t corresponds to Mesen tick t.


(FCEUX historical presentation calibration $48 = IR frame + 4 remains unchanged.)





## Validation and evidence


```


python tools/game_ir/phase32_35_validate.py


python tools/game_ir/phase32_35_determinism.py


python tools/game_ir/phase32_35_performance.py


python tools/game_ir/phase32_35_preservation_check.py


python tools/game_ir/phase32_35_finalize.py


python tools/game_ir/phase32_35_manifest_verify.py


```





## Tests


```


pytest -q tests/game_ir/test_phase32_35_*.py


pytest -q --ignore=... (safe full suite with two historical artifact-rewriting tests deselected)


```


The two deselected tests remain `tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes`


and `::test_deterministic_rebuild`.


