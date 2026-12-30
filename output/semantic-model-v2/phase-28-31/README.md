# Phase 28–31 — Full World Scene Reconstruction & Gameplay Coverage Expansion

Target ROM: *The Fantastic Adventures of Dizzy (USA)*, Aladdin Compact Cartridge (1993), NES,
mapper 71 submapper 0, 256 KiB PRG, 8 KiB CHR-RAM,
SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

This package is additive on top of the immutable Phase 15 / 16–19 / 20–23 / 24–27 packages. It delivers:

1. **Complete 50-room ROM audit** (`audit/room_audit.json`, `room_audit.md`): every ordinary room
   `0x00–0x31` extracted from the ROM (header, pointers, bank mapping, tilemap/attributes, palette +
   backdrop, inline CHR + CHR-RAM timeline, block map/collision, T13 object records, T02 handlers,
   script streams, hidden secrets, OAM composition, dynamic BG/CHR updates, animations, environment
   effects, exits/transitions, shared-mechanism dependencies, provenance, remaining unknowns).
2. **Complexity classification, dependency graph, grouping and shared-mechanism inventory.**
3. **Additive Game IR v0.17.0** (`game_ir.json`, schema `schema/game-ir-0.17.schema.json`):
   - 50 scenes (the 8 historical scenes preserved + 42 new scenes),
   - 50 presentation configs (8 historical preserved + 42 new),
   - complete ROM-only assets for the 42 new rooms (tilemaps, attributes, collision, raw map,
     palettes, CHR, decoded script streams, metadata, full T02 handler tables),
   - new state variables (`script.flag_word1..4/10..31`, `t02.state_04F7..0516`),
   - explicit `unmodeled_t02_handler` / `unmodeled_script_handler` declarations for ROM handlers
     not reconstructed (never silently dropped), and
   - new modeled shared mechanisms: `screen_y_clamp` (`$A970`/`$A983`), `screen_y_clamp_bottom`
     (`$AA0B`), constant `region_decor_b1` selector profiles (`$8795`/`$8799`/`$87A0`), additional
     decor CHR animation entry points (`$A2CC`/`$A2DB`/`$A2EA`/`$A2F9`/`$A308`),
     door dynamic background patches for new rooms with scripted door records.
4. **Validation evidence**: ROM-only static presentation validation 50/50 rooms exact; natural
   controller-input route regression v0.16 vs v0.17 identical (771 common variables × 7420 ticks,
   events hash, presentation snapshots); controlled-entry transition validation 67/67 exit-list +
   31/31 scripted; controlled-entry playability/determinism tests for all 42 new rooms; determinism
   report; preservation report; machine-readable three-dimension coverage report.
5. **Quality gates QG-28-01..QG-28-22**, discrepancy register, docs, independent audit, and
   SHA-256 artifact manifest with independent re-verification.

## Coverage (headline)

| Dimension | Result |
|---|---|
| Extracted coverage | **50 / 50** rooms (unresolved extraction anomaly: room 0x10 aux pointer `$8001` is not a stream) |
| Presentation coverage | **20 fully reconstructed** (8 reference + 12 new) / **30 partially reconstructed** / 50 static-validated |
| Playable coverage | **20 fully playable** (8 natural-reference + 12 engine controlled-entry only) / **29 partially playable** (unmodeled ROM handlers) / **1 data-only** (0x10) |
| Transitions | exit-list 67/67, scripted 31/31 controlled-entry validated |
| Natural route regression | N1 7420 ticks: 0 common-state mismatches, identical events and presentation snapshots |
| New tests | 24 Phase 28–31 tests pass |

Partial rooms are honest: they have complete static presentation and all modeled shared mechanisms,
but contain ROM-defined T02 handlers (1/4/7/11) and/or room-specific bank-0 script handlers whose
behavior was not reconstructed (see `audit/room_audit.json` and the discrepancy register).

## Reproduce

```powershell
python tools/game_ir/build_phase28_31_audit.py
python tools/game_ir/build_phase28_31_schema.py
python tools/game_ir/build_phase28_31_ir.py
python tools/game_ir/phase28_31_validate.py
python tools/game_ir/phase28_31_determinism.py
python tools/game_ir/phase28_31_preservation_check.py
python -m pytest tests/game_ir/test_phase28_31_*.py -q
python tools/game_ir/phase28_31_finalize.py
```

Full details: `PHASE_28_31_HOLISTIC_REPORT.md`.
