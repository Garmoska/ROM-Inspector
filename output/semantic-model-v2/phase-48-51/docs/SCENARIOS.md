# Phase 48-51 MesenCE Scenarios

New deterministic scenarios in this package:
- `scenarios/controlled_bank11_success_forced.json` — controlled bank11 route plus tick-200 direct
  state injection clearing targets ($0537=0, $0517/$051E/$0525/$052C=0) and hazards
  ($0081=0,$0089=0,$0533=0,$053E=0,$0539=0) to isolate `$83B7-$84A7` success and destination commit.
  Capture: `evidence/emulator/controlled_bank11_success_forced/`.
- `scenarios/controlled_bank14_steering.json` — controlled bank14 route plus right/left/up/down
  input windows ticks 380-500 to validate barrel steering, wall/tile collision, current and scroll.
  Capture: `evidence/emulator/controlled_bank14_steering/`.

Retained historical scenarios/captures referenced read-only (not modified):
- `phase-36-39`: `controlled_minigame_bank9/10/11/13/14_entry`.
- `phase-40-43`: bank9 controls/goal/gameover, bank10 death/ending, bank11 controls_ab/fail/success,
  bank13 exit2/3/4/crash, bank14 exit2/3.
- `phase-44-47`: `controlled_bank9_controls`, `controlled_bank13_crash_f004_long`,
  `controlled_bank11_fail_f004_long`.

Capture invocation and expected results are in `REPRODUCIBILITY.md` and
`../evidence/outcome_validation_v022.json`.
