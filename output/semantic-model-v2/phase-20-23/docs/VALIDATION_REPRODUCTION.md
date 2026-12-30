# Validation and Reproduction — Phase 20–23

All commands run from `C:\Leonov\ROM-Inspector-git` with Python 3.13. The
original source project `C:\Leonov\rom-inspector` is read-only and was not
modified. Historical packages (`phase-14`, `phase-15`, `phase-16-19`, earlier)
and the ROM are immutable anchors; Phase 20–23 is additive under
`output/semantic-model-v2/phase-20-23/`.

## Build artifacts (reproducible)

```powershell
python tools/game_ir/build_phase20_23_schema.py
python tools/game_ir/build_phase20_23_ir.py
```

- Schema: `src/game_ir/schema/game-ir-0.15.schema.json` and package copy
  `schema/game-ir-0.15.schema.json` (identical).
- IR: `output/semantic-model-v2/phase-20-23/game_ir.json` (`v0.15.0`, SHA-256
  `78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9`,
  1,097,888 bytes). Assets are copied byte-identical from the immutable Phase
  16–19 package; new resources are added additively.

## FCEUX natural-input reference captures

Eleven natural-input scenarios under `scenarios/` (no RAM/state injection):

| Scenario | Ticks | Purpose |
|---|---|---|
| `s0_initial`..`s4_key_interaction` | 0,60,60,45,600 | Room 0 baseline/movement/jump/key/door/popup regression |
| `s5_room_transition` | 700 | Room 0 -> 0x0E transition/loading + destination |
| `s6_meter_hud` | 700 | Natural Room 0 meter trigger (jump near x=408 at tick 524), display progression, expiry/restore |
| `m1_room0e_room0d` | 1640 | Scenario A prefix: 0 -> 0x0E -> 0x0D -> 0x0E transitions, loading, 0x0D objects/meter |
| `m2_room0e_meter` | 2800 | Scenario A prefix: 0x0E/0x0F/0x0D meter + dynamic presentation, RNG-phase cascade evidence |
| `m3_room0f_lift` | 1895 | Scenario B: 0x0F lift ride/exit -> 0x0E; FCEUX load-resume timing evidence |
| `m4_loading_transitions` | 1210 | Dense checkpoint capture of blocking load phases at every transition |

Reference captures live under `evidence/fceux_reference/<scenario>/` with
`manifest.json` (SHA-256 of every artifact), `ram_frames.bin`, `states.ndjson`,
`shot_####.png`, and `snap_####_{oam,pal,nt}.bin`. Alignment conventions
inherited from Phase 16–19:

- FCEUX RAM/state frame `899+t` <-> authoritative IR state after tick `t`.
- FCEUX screenshot frame `899+t` <-> prototype render at tick `t`.
- FCEUX nametable/palette snapshot frame `899+t` <-> presentation model state
  at `max(0, t-1)` (loading blank ticks are recorded as skipped transients).
- FCEUX shadow OAM `$0200` snapshot frame `899+t` <-> model OAM at tick `t`.

Capture command (example):

```powershell
python tools/game_ir/phase20_23_fceux_capture.py --scenario output/semantic-model-v2/phase-20-23/scenarios/s6_meter_hud.json --out output/semantic-model-v2/phase-20-23/evidence/fceux_reference/s6_meter_hud
```

No controlled RAM-injection experiments were needed for Phase 20–23; all
evidence is natural-input.

## Differential, OAM, nametable, palette and pixel validation

```powershell
python tools/game_ir/phase20_23_validate.py
python tools/game_ir/phase20_23_validate_mesen_aligned.py
```

Results: `evidence/comparison/summary.json`, `m1..m4/s0..s6.json`,
`mesen_aligned_state_validation.json`, pixel images/diffs under
`evidence/pixel_validation/<scenario>/`.

Aggregate for 11 scenarios (9,710 ticks, 7,358,797 mapped state cells):
- **0 mandatory mismatches**, **0 unclassified pixel mismatches**.
- 244 total shadow-OAM snapshot ticks (59 loading-blank skipped; 185 checked);
  0 unclassified OAM record/count mismatches, classified state-derived/timing
  mismatches documented in scenario reports.
- 244 total nametable snapshots (56 loading skipped; 188 checked); 0 modulo-classified fails.
- 244 total palette snapshots (59 loading skipped; 185 checked); 0 modulo-classified fails.
- 290 pixel checkpoints: 155 exact, 135 classified non-mandatory/state-derived/
  emulator-phase only. Regions split playfield rows 0–183, transition row 184,
  HUD rows 185–223 (forced blanks 185–188/221–223, HUD window 189–220).

Discrepancy classes are explained in `discrepancy_register.md`; the key items
are the sprite-0 dot-phase extent, FCEUX boot-phase `$48 = IR frame + 4`
(RNG/ambient/T02 phase), Room 0x0E RNG-phase meter collision cascade in
Scenario A, and the FCEUX Scenario B load-resume one-frame timing offset.
The preserved Phase 12 MesenCE natural references (`reference_a` Scenario A
0–2800, `reference_b` Scenario B 0–1895) are frame-phase aligned with the IR
frame variable; `phase20_23_validate_mesen_aligned.py` compares the 164 mapped
overlay keys every tick (0 mandatory mismatches; only documented pre-existing
transient scratch `oam.cursor`/`scroll.map_col`/`room.script_start_index`) and
all 757 mapped variables at 68/63 full-RAM checkpoints (0 mandatory mismatches).

## Determinism and backward compatibility

```powershell
python tools/game_ir/phase20_23_determinism.py
python tools/game_ir/phase20_23_real_window_test.py
python tools/game_ir/phase20_23_preservation_check.py
python tools/game_ir/phase20_23_build_evidence.py
```

- `evidence/determinism_report.json`: identical runs give identical per-tick
  state/presentation/frame hashes; scheduler chunking 60/120/240/600 Hz agrees
  across room transitions; restart restores exact tick-0 state/presentation/
  frame; v0.13/v0.14/v0.15 Engine gameplay states match on s6/m1.
- `evidence/legacy_renderer_equivalence.json`: v0.13 legacy render byte-identical
  to Phase 15 tick-0 reference PNG; v0.14/v0.15 Room 0 render equal on s4 and
  pre-meter s6 checkpoints; post-meter s6 differences are the intentional new
  v0.15 meter HUD validated against FCEUX.
- `evidence/real_window/real_window_result.json`: genuine SDL desktop window
  driven with `user32.keybd_event` via adaptive state-log scheduling covers
  move, jump, key pickup, HUD key icon movement, door use, door patch visual
  update, score, Room 0 -> 0x0E transition, restart, clean exit (`all_pass=true`).
- `evidence/preservation_check.json`: ROM/v0.13/v0.14 anchors unchanged;
  Phase 15 (183 entries) and Phase 16–19 (557 entries) package manifests
  unchanged; v0.14 schema unchanged.

## Automated tests

```powershell
python -m pytest tests/game_ir/test_phase20_23_*.py -q
python -m pytest tests/game_ir/test_phase16_19_*.py -q
python -m pytest tests/game_ir/test_phase15_*.py -q
python -m pytest tests -q -p no:cacheprovider ^
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes ^
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```

Evidence logs/JUnit XML and `evidence/tests/test_results.json` are written under
`evidence/tests/`. The two deselected historical tests rewrite artifacts in
place (out of safe scope); remaining historical failures are pre-existing
Git-layout/cache/baseline expectations or the expected shared-interface manifest
check, documented in the discrepancy register and test results summary.

## Regenerate final manifests/reports

```powershell
python tools/game_ir/phase20_23_finalize.py --manifest
```

The final SHA-256 manifest `artifact_manifest.json` lists all package files
(path, bytes, SHA-256, description); verification recomputes every hash.
