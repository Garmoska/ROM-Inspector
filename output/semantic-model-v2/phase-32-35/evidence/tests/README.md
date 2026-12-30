# Phase 32-35 Test Evidence

- `pytest_baseline_safe.log` + `baseline_failed_ids.txt`: recorded before Phase 32-35 implementation; 21 historical failure IDs.
- `pytest_full_safe.log` + `full_safe_failed_ids.txt`: safe full suite with the two historical artifact-rewriting tests deselected (`test_phase13a_knowledge.py::test_validator_tool_passes`, `::test_deterministic_rebuild`). Exact failure-ID set identical to baseline (21/21); 0 new unexplained failures; 627 passed / 21 failed / 2 deselected.
- `phase32_35_tests.log`: focused Phase 32-35 suite (35 passed / 0 failed).
- `test_results.json`: machine-readable summary of both runs and exact failure-ID comparison.
