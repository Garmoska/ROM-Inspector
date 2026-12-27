# Phase 7 — Implementation Summary

## Files (all additive)

| File | Role |
|---|---|
| `src/rom_inspector/room_architecture.py` | ROM-derived room architecture discovery: T01 pointers/headers, 13 descriptor tables, room maps, inline CHR lists, T02 script table, T13 object records, exit lists, $A5E1 scripted transitions, special stubs, static reachability, classifications, anomalies. |
| `src/rom_inspector/chr_operation_discovery.py` | Generic ROM-derived `ChrWriteOperation` discovery for DE1C/C1E3, room inline lists, DEA2 HUD + T13 object blocks, FA45/FA94, $92AA clear, $82DC nametable decode; path sets `intro_prelude`, `new_game_transition`, `room_change`. |
| `src/rom_inspector/chr_ram_scenarios.py` | Scenario dataclasses, validation, planning, execution over unchanged `ChrRamTimeline`, explicit initial-state policy, carryover, in-progress frame policy, generic runtime correlation adapter, snapshot comparison, trace-prefix evidence state. |
| `src/rom_inspector/fa94_reference.py` | Independent instruction-level 6502 execution reference for fixed-bank `$FA94-$FBDB` (used only for validation). |
| `src/rom_inspector/phase7_verify.py` | Deterministic verification/artifact/model/report generator, CLI entry point. |
| `tests/test_room_architecture.py` | Room inventory tests. |
| `tests/test_chr_operation_discovery.py` | Generic discovery + room-0 regression tests. |
| `tests/test_chr_ram_scenarios.py` | Scenario engine, carryover, correlation, FA94 reference/synthetic tests. |
| `tests/test_phase7_evidence.py` | Semantic model migration, preservation, determinism tests. |

## Public APIs

- `room_architecture.discover_room_inventory(repo_root) -> RoomInventory`; also `parse_t01_headers`, `parse_descriptor_tables`, `parse_room_maps`, `parse_inline_chr_lists`, `parse_script_table`, `parse_t13_objects`, `parse_exit_lists`, `parse_scripted_transitions`, `parse_special_room_stubs`, `compute_static_reachability`.
- `chr_operation_discovery.discover_path_ops(prg, path, room_id, prefix=...)`; `discover_room_enter_ops`, `discover_room_change_ops`, `discover_new_game_transition_ops`, `discover_intro_prelude_ops`, `discover_de1c_ops`, `discover_c1e3_ops`, `discover_fa45_ops`, `discover_inline_ops`, `discover_dea2_hud_ops`, `discover_dea2_object_ops`, `discover_transition_clear_op`, `decode_nametable_transition_stream`.
- `chr_ram_scenarios.load_scenario`, `scenario_from_dict`, `save_scenario`, `validate_scenario`, `plan_scenario(prg, scenario)`, `execute_scenario(plan, prior_timeline=None)`, `correlate_scenario_trace(operations, trace_dir)`, `extract_operation_timings`, `reconstruct_in_progress_with_trace_prefix`, `compare_snapshot_to_reconstruction`.
- `fa94_reference.execute_fa94_reference(prg, source_bank, source_cpu, zero_page=None)`.
- `phase7_verify.run_phase7(repo_root, experiments_root=None, output_dir=None, test_results=None)`; CLI: `PYTHONPATH=src python -m rom_inspector.phase7_verify run --output-dir output/semantic-model-v2/phase-7/ [--experiments-root <dir>] [--test-results <json>] [--no-write]`.

## Reproducible verification procedure

```text
# 1. Baseline tests (cache/bytecode disabled)
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q

# 2. Regenerate all Phase 7 artifacts (deterministic)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m rom_inspector.phase7_verify run --output-dir output/semantic-model-v2/phase-7/ --test-results output/semantic-model-v2/phase-7/test_results.phase7.json

# 3. Run the full suite (existing 203 + Phase 7 tests)
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q

# 4. Preservation check is part of the generated preservation_verification.json;
#    it recomputes all 992 pre-existing file SHA-256 values from
#    output/semantic-model-v2/phase-7/preservation_baseline.sha256.json.
```

External capture experiments (raw write streams remain outside the repository; hashes are recorded and snapshots/scripts are copied into `output/semantic-model-v2/phase-7/capture_artifacts/`):

- Experiment A: `../mesence-recon/experiments/phase7-intermediate-snapshots-01` (run-a, 1,205 frames, 17 snapshots).
- Experiment B: `../mesence-recon/experiments/phase7-room0e-01` (run-injected state-injected harness, 1,000 frames, 32 snapshots; runs/natural bounded natural attempt).

## Safety and preservation notes

- Phase 6 frozen files (`chr_ram_timeline.py`, `test_chr_ram_timeline.py`, `chr_ram_verifier.py`, all Phase 5/6 artifacts) are untouched and verified by SHA-256.
- No capture byte is ever used as reconstruction input; correlation/comparison is read-only validation.
- Unknown CHR-RAM bytes are always explicit (`known_mask`); fresh-unknown room 0x0E emits only a mask, no complete binary.
- Experiment B is explicitly classified `state_injected_harness`; natural gameplay reachability is not claimed.
- Copied capture scripts under `capture_artifacts/` are verbatim experimental artifacts and retain their original experiment-local `OUT_DIR` paths; all portable model, scenario, manifest and Evidence JSON artifacts contain only repository-relative or experiment-relative paths.
