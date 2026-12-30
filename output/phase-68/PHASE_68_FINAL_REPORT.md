# Phase 68 Final Report — Gameplay Completion & Human Playability

**Repository:** `C:\Leonov\ROM-Inspector-git` (branch `develop`, no Git history operations performed)
**Date:** 2026-12-30
**Verdict:** **PARTIAL — PLAYABLE WITH DOCUMENTED LIMITATIONS**

> All five mini-games are now genuinely completable with ordinary button inputs and return correctly to the world.
> A genuine critical player-facing softlock was found and fixed in the Bank 10 ending sequence. Release and
> regression validation pass. Full natural 250-star collection / natural ending progression remains unverified
> in a single continuous playthrough, so the PASS criterion is not claimed.

## 1. Overall verdict

**PARTIAL — PLAYABLE WITH DOCUMENTED LIMITATIONS.**

- Core movement, traversal, item pickup/use, dialogue, save/load, death/respawn and ending application flow work.
- All five mini-games complete through ordinary D-pad/A/B inputs with verified result and return-room routing.
- A critical Bank 10 Bubble Dizzy ending softlock was discovered through natural-input play and fixed (**CORR-68-01**).
- The Windows one-folder release was rebuilt and validated from a clean directory outside the repository
  (`all_required_pass: true`), including a packaged-exe diagnostic playability self-test of all five mini-games
  and world death/recovery.
- The remaining limitation is evidence coverage for the *entire* adventure in one natural run: 12/12 quest chains
  are verified at controlled-entry handler/state level; the natural route covers 8 rooms and 6 world stars;
  mini-game controllers collect 5/10 Bank 10 stars and 10/10 Bank 14 stars (0/20 Bank 13 stars) in separate runs.
  21 unique stars were collected across separate ordinary-input scenarios; 229 remain uncollected in a single
  natural playthrough; the natural ending was therefore not reached end-to-end.

## 2. What was already working

- New Game from room 0x00, movement, jumping, room transitions; ordinary-input route N1 traverses rooms
  0x00, 0x0E, 0x0D, 0x0F, 0x11, 0x2D, 0x2E, 0x2F (7420 ticks), score 186, two lives.
- Door-key pickup/use (record 9, room 0x00) and B-button pickup/use of records 7 (room 0x11) and 2 (room 0x2D).
- Phase 64–67 fixes: animation mode remap (CORR-64-01), room 0x1D archery doorway trigger (CORR-64-02),
  world death F004 respawn (CORR-64-03).
- All 12 quest handler/state chains at controlled-entry level (Phase 60–63 tests).
- Modal dialogue, HUD, pause/restart/title/options, game-over flow, versioned save/load with autosave.
- Ending application flow (8 pages, song 1, completion save, 'Adventure Complete!' title, Continue restore).
- Historical Game IR releases v0.22.0 / v0.22.1 and v0.22.2 preserved byte-for-byte; no IR change was needed.

## 3. Defects discovered

1. **CORR-68-01 (critical, fixed) — Bank 10 Bubble Dizzy ending softlock.**
   - Reaching a valid Bank 10 exit (`scroll.map_col == 7`, `screen_x >= 0xB4`) started the ending phase, but the
     ending scroll sign was inverted relative to ROM `$82EC–$82FD`: the port drove fine scroll away from `$30`
     to the left boundary instead of centering on `$30`, so the ending never transitioned to the final state and
     never returned to the world.
   - A secondary robustness issue: if ending entry leaves the swim-up trajectory misaligned at `$2C == $FE`
     (`A3 < $60`), the original 256-step wrap waited ~6144 frames before retrying; on a natural exit the ending
     would appear frozen for ~105 seconds.
   - Fixed in `src/game_ir/runtime/engine_mg_v22.py::_b10_ending_tick`: corrected pending sign
     (`fine < 0x30 -> 0xFF`, `fine > 0x30 -> 0x01`) and added a short 3-step retry on a missed `$FE` alignment
     (capture-aligned paths still trigger on the first `$FE`).

2. **Investigated non-defect — Bank 14 Down the Rapids `map_col 0x59` dead end.**
   - Holding down enters a dead-end channel at map_col `0x59`. A fresh MesenCE capture of the original ROM under
     the same input shows the identical dead end (`output/phase-68/mesen_b14/states.ndjson`), confirming the engine's
     Barrel physics/scroll/collision are faithful. The route-guided controller steers left at the fork and completes
     the ride while collecting all 10 hidden stars.

## 4. Defects fixed

- **CORR-68-01** as above.
- No other engine or IR defect was confirmed in Phase 68. No Game IR data file was modified.

## 5. Remaining limitations

- Natural 250-star collection and natural ending were not demonstrated in one continuous playthrough:
  - Natural route N1: **6/250** stars (rooms 0x00, 0x0E, 0x0D).
  - Bank 10 success controller: **5/10** stars in that ride.
  - Bank 14 route controller: **10/10** stars.
  - Bank 13 controller: **0/20** stars (successful exit without collecting hidden stars).
  - Combined upper bound across these separate ordinary-input scenarios: **21/250**; **229** remain uncollected
    in a single run.
- All five mini-game controllers begin from controlled entry (engine special-entry or controlled doorway state);
  natural world-route entry into the mini-games was not scripted. (Entry paths are documented in the world graph and
  control guide.)
- The natural-room traversal covers 8 of 50 ordinary rooms; remaining rooms retain ROM/world-graph classification and
  controlled-entry handler evidence. No quest chain was completed in one full natural route.
- Save/load is intentionally rejected during mini-games and room loading; safe-state saves and all persistence checks pass.
- Presentation residuals carried forward: Bank 12 checkpoint screen body unmodeled (warp works); cast/credits backdrop
  approximation; Bank 9 frames render sprites/HUD over a mostly black backdrop (logic playable).
- Historical baseline tests (21 preservation/evidence failures) remain failing for pre-existing reasons unrelated to
  gameplay; 6 tests skipped; **zero new failures**.

## 6. Actual ordinary-input gameplay evidence

| Evidence | Level | Result |
|---|---|---|
| Natural route N1 (`natural_route_n1_0_to_0x2F`) | ordinary gameplay input (no injection) | 7420 ticks, 8 rooms, records 9/7/2 picked+used, 6 stars, score 186, save/load at tick 2600 |
| Bank 9 Showdown | ordinary buttons after controlled entry 0x7B | hold left; completes to room 0x22, `ending.ready=1` when 250-star flag set; without it `ending.ready=0` |
| Bank 10 Bubble Dizzy | ordinary buttons after controlled entry 0x7F | bubble-riding controller; completes 5187 ticks, result 1 -> room 0x12, lives 2, ending completes in 210 ticks, 5/10 stars |
| Bank 11 Archery | ordinary buttons after controlled room 0x1D doorway state | aim/shoot/duck controller; success phase, result 1 -> room 0x2C (992,160), lives 2 |
| Bank 13 Mine Cart | ordinary buttons after controlled entry 0x7D | timed inputs (left x4, right x4, up x16); result 1 -> room 0x2E; idle failure result 0, life 2->1 |
| Bank 14 Rapids | ordinary buttons after controlled entry 0x7E | route-guided D-pad controller; completion result 1 -> room 0x13, 10/10 stars |
| World death/recovery | ordinary right input after controlled room 0x0E placement | collapse trigger -> F004 -> respawn room 0x0E, lives 2->1; also verified inside packaged exe selftest |
| Save/load, dialogue, ending, title | application flow | all checks pass (`save_load_playability.json`) |

Reproducible tests: `tests/game_ir/test_phase68.py` (6 tests), plus existing Phase 44–67 tests.

## 7. Quest completion status

- **12/12** quest handler chains pass controlled-entry validation (Phase 60–63 suite re-run in full regression).
- Q01–Q11: `tested only through controlled-entry validation` — required interactions, rewards, guards and persistence work;
  none completed in a single natural full-game route.
- Q12 (250 stars, stargate, Showdown, ending): `partially verified` — gate/ending logic, showdown completion and
  ending pages/save/title/Continue pass; natural 250-star prerequisite path is not complete.
- No new quest dependency or softlock defect was found in Phase 68.

## 8. Mini-game completion status

| Bank | Mini-game | Ordinary-input completion | Return | Stars in controller run |
|---|---|---|---|---|
| 9 | Showdown in Zaks' Tower | Yes (result 0 = goal path, room 0x22) | room 0x22 (1046,176) | n/a |
| 10 | Bubble Dizzy | Yes (result 1, 5187 ticks; ending 210 ticks) | room 0x12 | 5/10 |
| 11 | Archery Game | Yes (result 1, 5528 ticks) | room 0x2C (992,160) | n/a |
| 13 | Mine Cart Ride | Yes (result 1, 1157 ticks); failure path verified | room 0x2E | 0/20 |
| 14 | Dizzy Down the Rapids | Yes (result 1, 5944 ticks, 10/10 stars) | room 0x13 | 10/10 |

## 9. Full progression and ending status

- 250-star inventory and persistence logic verified (`star_progression_validation` / tests): 210 world + 10 Bank 10 +
  20 Bank 13 + 10 Bank 14 = 250.
- 250-star gate (room 0x22 stargate) and Showdown prerequisite logic verified with controlled diagnostics and
  Bank 9 ordinary-input run.
- Ending application flow, completion save and Continue verified.
- **Not achieved:** collecting all 250 stars and reaching the ending through one continuous natural playthrough.

## 10. Regression results

- Fresh pre-change baseline: 833 collected, 806 passed, 21 historical failures, 6 skipped.
- Final: **839 collected, 812 passed, 21 failed, 6 skipped.**
- New failure identities: **[]**; historical 21 failures identical; 6 new tests in `tests/game_ir/test_phase68.py`.
- Full log: `output/phase-68/full_pytest.log`; comparison: `output/phase-68/regression_comparison.json`.

## 11. Release validation

- Clean directory outside repo copied from `dist/DizzyReconstruction`; no `.nes` files in bundle; bundled v0.22.0/v0.22.1/v0.22.2
  IR hashes verified; 804 assets; schema present.
- Packaged exe: `--diagnostics` OK (version 0.22.2, 50 rooms, resources validated, no repo paths); title/gameplay/audio launches OK;
  `--playability-selftest` returned `all_ok: true` (all five mini-games + world death recovery); bundled save/load, dialogue,
  ending flow, completed title and Continue all pass.
- Validation artifacts: `output/phase-68/release_validation.json`, `release_validation.log`, `release_launch_logs.json`,
  `screens/release_*.png`, `pyinstaller_build.log`.

## 12. Exact executable path and SHA-256

- Path: `C:\Leonov\ROM-Inspector-git\dist\DizzyReconstruction\DizzyReconstruction.exe`
- Size: 5,844,902 bytes
- SHA-256: `30b7c4f32b0e95f510b1bc7999bac5ace23737a8b825768a8e86dbe77874cf22`

## 13. Game IR version and SHA-256

- Version: **v0.22.2** (unchanged)
- Path: `C:\Leonov\ROM-Inspector-git\release\game_ir_0_22_2\game_ir.json`
- SHA-256: `998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde`
- Preserved: ROM `6bc07e1f...aa05`, v0.22.0 `c4591f53...7145a`, v0.22.1 `8893c335...892b`.

## 14. Instructions for a human player

1. Launch `DizzyReconstruction.exe` (no ROM or source files required).
2. On the title screen select **New Game** (Up/Down + Z/Space/Enter; gamepad D-pad + A/Start).
3. Move with arrow keys / D-pad; **Z/Space** (A) jumps and advances dialogue; **X** (B) picks up/uses items;
   **Esc** (keyboard) or Start (gamepad) pauses. See `player_controls_guide.md` for full controls and mini-game tips.
4. Explore rooms and doors, talk to NPCs with A/B, pick up items with B and use them near the right NPC/place.
5. Save via Pause → Save Game; Continue from the title screen.
6. Mini-game quick tips: Showdown — hold left; Bubble Dizzy — steer to bubbles to drift left, then swim right at the
   left end; Archery — D-pad aim, A shoot, B duck; Mine Cart — steer at junctions with timed left/right/up; Rapids —
   follow the river and steer left at the fork.
7. Diagnostic-only flags (not needed for normal play): `--diagnostics`, `--playability-selftest`.

## Evidence artifacts

`gameplay_audit.json`, `gameplay_blockers.json`, `gameplay_fixes.json`, `room_playability_matrix.json`,
`quest_playability_matrix.json`, `item_interaction_matrix.json`, `minigame_playability_matrix.json`,
`human_input_scenarios.json`, `progression_integrity.json`, `save_load_playability.json`, `player_controls_guide.md`,
`visual_review_inventory.json`, `regression_comparison.json`, `release_validation.json`, `full_pytest.log`,
`release_validation.log`, `mesen_b14/`, `screens/`, `release_launch_logs.json`, `pyinstaller_build.log`.
