# Phase 28-31 Reproducibility

All generators are deterministic and ROM-only (plus preserved Phase 7 / 13a inventories and the
Phase 24–27 world graph). No emulator capture byte is used as reconstruction input.

```powershell
# 1. 50-room audit, complexity, dependency graph, grouping, extracted coverage
python tools/game_ir/build_phase28_31_audit.py

# 2. additive v0.17.0 schema (src + package copy)
python tools/game_ir/build_phase28_31_schema.py

# 3. additive v0.17.0 Game IR + assets + reconstructed presentation docs
python tools/game_ir/build_phase28_31_ir.py

# 4. static presentation validation (50 rooms), v0.16/v0.17 N1 regression,
#    controlled-entry transition & playability validation, coverage report
python tools/game_ir/phase28_31_validate.py

# 5. determinism + performance (includes rebuild-byte-identical check of the IR)
python tools/game_ir/phase28_31_determinism.py

# 6. historical preservation verification (read-only)
python tools/game_ir/phase28_31_preservation_check.py

# 7. Phase 28-31 tests
python -m pytest tests/game_ir/test_phase28_31_*.py -q -p no:cacheprovider

# 8. package manifest + independent re-hash verification
python tools/game_ir/phase28_31_finalize.py
```

Notes:

- `build_phase28_31_ir.py` verifies the v0.16.0 base IR SHA-256
  (`e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c`) and ROM SHA-256 before
  building; rebuilding twice produces the identical `game_ir.json` hash.
- Controlled-entry validation injects `scene.room_id` and runs the engine's own `scene_load_step`
  (header apply, T02 init, slot init, room_loaded). It is explicitly labelled
  `controlled_entry_state_injection_engine_test_not_natural` and is never reported as natural
  gameplay.
- Natural validation uses the preserved N1 controller-input scenario (7420 ticks) and compares
  v0.17.0 tick-for-tick against v0.16.0.
- Historical packages (Phase 15, 16–19, 20–23, 24–27) and v0.13–v0.16 IR/schemas are never written.
