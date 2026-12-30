# Phase 28-31 test evidence

- `pytest_full_safe.log`: full safe suite after implementation changes, deselecting the two historical
  artifact-rewriting tests (`test_phase13a_knowledge.py::test_validator_tool_passes`,
  `::test_deterministic_rebuild`). 615 collected. 22 failures = the 21 pre-existing baseline failure IDs
  (identical set; 0 new historical failures) + 1 own manifest test that ran before
  `artifact_manifest.json` existed. Re-run of all Phase 28-31 tests after finalize: 24 passed
  (`phase28_31_tests.log`).
- `pytest_baseline_safe.log`: pre-change baseline run (21 failures).
- `baseline_failed_ids.txt` / `full_safe_failed_ids.txt`: failure ID sets; diff shows only the own
  manifest test as an extra pre-finalize entry and no missing baseline IDs.
- `phase28_31_tests.log`: `python -m pytest tests/game_ir/test_phase28_31_*.py -q` after finalize.
- `test_results.json`: machine-readable summary.
