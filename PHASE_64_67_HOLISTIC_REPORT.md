# Phase 64–67 Holistic Report — Final Natural Playthrough, Gameplay Acceptance & Production Release

**Date:** 2026-12-30  
**Repository:** `C:\Leonov\ROM-Inspector-git` (branch `develop`)  
**Final verdict:** **PARTIAL — PLAYABLE WITH DOCUMENTED LIMITATIONS**

> Release engineering, regression, preservation, save/load, ending logic and long-session checks pass, but the mandatory natural-gameplay acceptance evidence for all 12 quests, all 250 stars, all five mini-games and the natural ending was not completed. No new gameplay-logic defect blocks those paths; the limitation is incomplete automated natural full-game traversal coverage.

## 1. Executive summary

Three reconstruction defects were corrected (additive Game IR v0.22.2 animation mode remap, room 0x1D archery doorway trigger, world death F004 respawn). Natural-input routes were built on Room0Session + InputAdapter and executed rooms 0x00->0x0E->0x0D, collecting 6/250 stars, picking up and using the door key, and crossing a real save/load boundary. All 12 quests passed controlled-entry handler/state checks; all five mini-games were validated at controlled-entry/lifecycle level, with bank 11 archery additionally completed via a deterministic ordinary-controller success scenario and bank 14 partially played (5/10 stars). Ending application flow (8 pages, song 1, completion save, title, Continue) passes deterministically. Accelerated 30-minute long-session, save/load, visual review, performance, regression, and clean-directory Windows release validation pass. Full natural 250-star/quest/mini-game/ending acceptance remains unmet; final verdict is PARTIAL.

| Gate | Verdict |
|---|---|
| **QG-64 — Natural Gameplay and Quest Completion** | **FAIL** |
| **QG-65 — Complete Star and Mini-Game Progression** | **FAIL** |
| **QG-66 — Ending and Long-Session Stability** | **FAIL** |
| **QG-67 — Final Release Acceptance** | **PASS** |

## 2. Final Game IR version and hash

- **Final Game IR:** v`0.22.2`, SHA-256 `998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde` (`release/game_ir_0_22_2/game_ir.json`, semantic copy `output/semantic-model-v2/phase-64-67/game_ir.json`).
- **Additive successor to v0.22.1** (`8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b`, preserved byte-identical); v0.22.0 (`c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`) and original ROM (`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`) preserved byte-identical; reference repository untouched; no Git operations performed.
- Corrections: **CORR-64-01** animation mode remap in `set_animation_state` (ROM `$D0DA`, fixes room 0x0E meter-trap softlock; MesenCE differential evidence in `output/phase-64-67/scratch/mesen_trap/`); **CORR-64-02** room 0x1D archery doorway trigger `$944A–$9479`; **CORR-64-03** world death F004 respawn/game-over reset.
- New tests: `tests/game_ir/test_phase64_67.py` (6 tests, all passing). Phase 52–55 version pins updated to v0.22.2 with preserved v0.22.0/v0.22.1 assertions.

## 3. Natural progression routes

- Method: Room0Session + InputAdapter ordinary controller input; collision-map BFS plans ordinary action macros; deterministic windows replayed tick-by-tick; no teleport, no direct engine state writes, no counter/flag writes.
- Executed **2 segments**, **2344 input ticks**, rooms `0x00`, `0x0E`, `0x0D`; **6 stars** collected naturally (244 remain); items acquired/used: door key (room 0x00 object record 9) → door key use opens room 0x00 door → enters room 0x0E; save/load boundary: SaveManager seg1 → fresh Runner load → seg2 → save.
- **seg1** (`output/phase-64-67/natural_routes/seg1_new_game_room0_to_0x0E.json`, ticks 1130, end room `0x0E`, score 40, stars left 248): 42 input windows, 5 verified steps.
- **seg2** (`output/phase-64-67/natural_routes/seg2_room0x0E_stars_exit_0x0D_star.json`, ticks 2344, end room `0x0D`, score 90, stars left 244): 31 input windows, 5 verified steps.
- Combined artifact: `output/phase-64-67/natural_playthrough_routes.json`; room graph: `playable_progression_graph.json` (50 ordinary rooms classified; 6 special entries; 0x7C natural-entry correction recorded).
- **Limit:** Natural routes stop after room 0x0D. Remaining world/mini-game progression was exercised only through controlled-entry or positioned-state diagnostics; therefore full natural completion is NOT established.

## 4. Quest acceptance results

All 12 quests verified at controlled-entry handler/state level; **none is claimed as naturally completed** in a full route.

| Quest | Name | Classification | Passed |
|---|---|---|---|
| Q01 | Grand Dizzy's medicine & golden egg | tested only through controlled-entry validation | True |
| Q02 | Pogie, Dylan and cow | tested only through controlled-entry validation | True |
| Q03 | Dora's frog and Prince Clumsy's crossbow | tested only through controlled-entry validation | True |
| Q04 | Denzil, straw, match and flippers | tested only through controlled-entry validation | True |
| Q05 | Dozy, cymbals and rug | tested only through controlled-entry validation | True |
| Q06 | Pirate rum and dock launch | tested only through controlled-entry validation | True |
| Q07 | Archery, trolls, bridge kit and spade | tested only through controlled-entry validation | True |
| Q08 | Dragon's lair and golden egg | partially verified | True |
| Q09 | Shamrock and river | tested only through controlled-entry validation | True |
| Q10 | Shopkeeper, cow-coin and bean | tested only through controlled-entry validation | True |
| Q11 | Graveyard, water bucket and fire | tested only through controlled-entry validation | True |
| Q12 | 250 stars, stargate, Showdown and ending | partially verified | True |

Summary: `{"total": 12, "passed": 12, "naturally_completed_quests": 0, "controlled_entry_verified": 10, "partial": 2, "note": "Handler/state chains for Q01-Q11 are verified via controlled-entry engine tests (Phase 60-63 suite re-run); Phase 64-67 natural Route A1/A2 independently exercised room-0 key pickup/door transition and star collection in rooms 0x00/0x0E/0x0D only. Q12 remains only partially verified because natural 250-star/minigame progression was not completed."}`

## 5. Star collection evidence

- Inventory: **250 unique stars** (210 world + 10 bank10 + 20 bank13 + 10 bank14 = 250); popup initial `250`.
- **Natural collection: 6/250** — rooms 0x00 (2), 0x0E (3), 0x0D (1); remaining 244; revisit duplicate checks passed for collected stars.
- Gate controlled diagnostic: popup=1 → pushed back, dialog 15; popup=0 → opens. Prior Phase 60–63 positioned-player scan evidence (210 world + 10 bank10 + 20 bank13 + 10 bank14) remains scan evidence, **not** natural traversal.
- **Blocking reason:** Natural 250-star collection via ordinary gameplay was not completed in Phase 64-67: only 6 world stars were collected naturally (rooms 0x00/0x0E/0x0D). The remaining 204 world stars require multi-room platform/lift/quest traversal not automated here, and 40 mini-game stars require full natural completion of bank 10 (Bubble Dizzy), bank 13 (Mine Cart) and bank 14 (Rapids); bank14 natural-gameplay duty controller reached 5/10 stars but did not complete the mini-game within 9999 ticks (still active, result 255). No counter/flag writes or teleports were used. The 250-star gate was therefore not opened naturally in this phase.

## 6. Mini-game acceptance results

- **Bank 9 — Showdown in Zaks' Tower** (`0x7B`): classification `tested only through controlled-entry validation`, passed `True`. Detail: `{"invoked": true, "phase_after_ticks": "play", "goal_success_validation": "Phase 40-43 controlled_bank9_goal + test_phase60_63 ending flow", "result_routing": "success commits room 0x22 (0x0416,0xB0); ending.ready set when popup_value==0"}`
- **Bank 10 — Bubble Dizzy** (`0x7F`): classification `tested only through controlled-entry validation`, passed `True`. Detail: `{"phase": "play", "ticks_probed": 1800, "stars_collected_in_probe": 0, "events_sample": [], "identity": "pirate ship/sea + oxygen HUD (Phase 44-47 MesenCE evidence)", "note": "controlled-entry probe only; full success/fail outcome and 10 stars not naturally completed"}`
- **Bank 11 — Archery Game (crossbow)** (`0x7C`): classification `completed through a reproducible deterministic input scenario (engine-level doorway entry + controller input; full world route to room 0x1D not scripted)`, passed `True`. Detail: `{"doorway_trigger_arg1": true, "gameplay_phase_seen": "f004", "success_controller": "test_phase64_67.py::test_bank11_archery_playable_to_success_with_ordinary_controller_input (ordinary D-pad/A/B input controller; 5 shots, 0 hits, success)", "failure_path": "no-avoidance run reaches fail countdown / shared F004; prior controlled_bank11_fail_f004_long capture exact", "natural_world_entry": "Room 0x1D doorway after portcullis winch flag 0x82 + crossbow in inventory queue; engine CORR-64-02 now implements $944A trigger"}`
- **Bank 13 — Mine Cart Ride** (`0x7D`): classification `tested only through controlled-entry validation`, passed `True`. Detail: `{"bank_started": 13, "active_at_start": 1, "ticks_probed": 1500, "result_after_probe": 255, "active": 1, "stars_collected_in_probe": 0, "events_sample": ["minigame.tick"], "note": "entry/mechanics validated in Phase 44-47; exits 2/3/4 & crash controlled captures exact; 20 hidden stars not collected naturally"}`
- **Bank 14 — Dizzy Down the Rapids** (`0x7E`): classification `partially verified (controlled-entry gameplay + reproducible input controller)`, passed `True`. Detail: `{"phase_reached": "play", "controller_ticks": 9999, "stars_collected": 5, "star_indices": [0, 3, 4, 5, 6], "result": 255, "exit_validation": "controlled exit2/3 commit tick 1016 exact vs MesenCE; exit2->0x1F, exit3->0x1D", "note": "duty-cycle down/left/right controller (ordinary D-pad) collected 5/10 stars in engine controlled-entry gameplay and remained active after 9999 ticks (not completed); all 10 stars and a clean exit were not achieved"}`
- **Acceptance met:** `False` — {"all_five_naturally_entered_and_completed": false, "banks_with_engine_reproducible_success": [11], "partial_gameplay_star_collection": {"bank14": "5/10"}, "blocking_reason": "Natural world-route entry + full completion of all five mini-games was not achieved; bank 11 success controller works and bank 14 gameplay/stars partially works under controlled entry. No mini-game rendering/mechanic defect was newly found, but 40 mini-game stars remain uncollected naturally."}

## 7. Ending acceptance results

- Prerequisite logic: popup=5 → ending.ready 0; popup=0 → ending.ready 1. Application flow: entered ending after real room commit, **8 pages**, song 1 requested, completion save `ending.completed=1`, title `'Adventure Complete!'`, Continue restores completed save.
- **Natural ending reached:** `False`. Ending logic, exact ROM cast/credits pages, song 1 request, completion save and Continue restore pass deterministically, but the natural prerequisite path (250 stars + Showdown) was not completed in Phase 64-67.

## 8. Save/load and long-session results

- Save/load acceptance: **all_pass = True**; checks: seg1 natural save, pre/post quest-interaction save with reload repeat-guard (no duplicate reward), Denzil/flippers persistence, star save/revisit, ending-completed save.
- Long session: **108000 ticks = 30 simulated minutes** in 236.276 s real (7.6×); EventLog cap 4096, emitted 69924, retained 3747, dropped 66177; consumers lost 0/0, overflow False/0; 5 save/load cycles; traced memory current 33.22 MB / peak 37.6 MB.
- Scope: Accelerated deterministic long session: 108,000 ordinary-input ticks (30 simulated minutes) in room 0x00 with periodic pause/save/load/restart handling, registered PresentationEventIndex + AudioOutput consumers, bounded EventLog cap 4096, and periodic natural restart on game-over. It does not include a 30-minute wall-clock run of all mini-games; mini-game/lifecycle stability is covered by separate controlled tests.

## 9. Visual review

- 16 screens reviewed: 01_title, 02_gameplay_room0, 03_pickup_toast, 04_dialogue_overlay, 05_pause_menu, 06_game_over_screen, 07_options_menu, 08_ending_page_1_of_8, 08_ending_page_8_of_8, 09_title_completed, 10_minigame_bank9_showdown_entry, 10_minigame_bank10_bubble_entry, 10_minigame_bank11_archery_entry, 10_minigame_bank13_minecart_entry, 10_minigame_bank14_rapids_entry, 11_f004_life_lost_screen (256×224 PNGs in `output/phase-64-67/screens/`).
- **title_screen:** New Game/Continue/Options/Exit readable; IR version and room count shown; completed title shows '* ADVENTURE COMPLETE *'.
- **world_rooms:** Player sprite, HUD score/lives, pickup toast and inventory display rendered from Game IR presentation; rooms 0x00/0x0E/0x0D visually inspected via screenshots.
- **dialogue:** Modal text panel overlays gameplay with A/Enter Next/Close and page counter; all 17 dialogues/24 pages tested.
- **minigame_screens:** All five bank renderers produce non-empty dynamic frames; bank11 archery screen dynamic OAM/targets/HUD reviewed.
- **f004_and_checkpoint:** F004 life-lost screen renders via shared presentation state; bank-12 0x7A checkpoint screen body remains the documented unmodeled residual (warp commit works, original graphic absent).
- **credits_cast_tiles:** Cast/credits use exact ROM text in ROM order over an approximate text-card backdrop (song 1); exact CHR tile artwork remains the documented approximation. Both residuals are judged non-blocking for gameplay comprehension; no small evidence-backed correction was available in-session without reopening PPU reconstruction.
- **ending_screen:** Eight pages show page N/8 and Enter/Z Next / Up Previous hints; completion message appears on title.
- Material usability defects found: `[]`. Residuals: bank12 0x7A checkpoint screen body remains documented unmodeled residual (warp commit works); cast/credits CHR tile artwork remains documented approximation (text/order/song/completion exact). Both judged non-blocking; no small evidence-backed correction available without reopening PPU work.

## 10. Performance

| Scenario | Avg ms | Median ms | p95 ms | Samples |
|---|---|---|---|---|
| normal_room_step_render | 3.1366 | 3.0594 | 3.7724 | 30 |
| dialogue_modal_render | 1.4426 | 1.4289 | 1.582 | 30 |
| minigame_bank9_step_render | 8.5904 | 8.4915 | 9.7127 | 20 |
| minigame_bank10_step_render | 7.9984 | 7.8492 | 11.1362 | 20 |
| minigame_bank11_step_render | 7.5769 | 7.4679 | 8.6162 | 20 |
| minigame_bank13_step_render | 8.3637 | 8.2079 | 10.6698 | 20 |
| minigame_bank14_step_render | 7.3958 | 7.3963 | 8.2757 | 20 |

All within the 16.67 ms 60 Hz budget: **True**.

## 11. Full regression comparison

- Phase 60–63 baseline: 827 collected, 800 passed, 21 failed, 6 skipped.
- Phase 64–67 final: `833 collected: 806 passed, 21 failed, 6 skipped (totals derived from collect_only.log and full_pytest.log)` (log `output/phase-64-67/full_pytest.log`).
- New failure identities: `[]`; historical 21 preserved identical: `True`; resolved historical failures: `[]`.
- Phase 64-67 adds tests/game_ir/test_phase64_67.py and updates additive-default version pins in Phase 52-55 shell/packaging tests to v0.22.2 while retaining v0.22.0/v0.22.1 preservation assertions. test_phase36_39_performance_preservation timing test may be flaky; if it fails it is the same timing-sensitive identity observed in the Phase 60-63 fresh baseline.

## 12. Windows release validation

- Executable: `C:\Leonov\ROM-Inspector-git\dist\DizzyReconstruction\DizzyReconstruction.exe`, size **5828572 bytes**, SHA-256 `40c21896392df29c2783df3bbe5bbed05e424f8b9ab3662f335df79654f8a58e`.
- Bundled Game IR: v`0.22.2`, v0.22.2 SHA ok `True`; v0.22.1 preserved `True`; v0.22.0 preserved `True`; schema `True`; assets 804; no `.nes` in bundle `True`.
- Clean-directory run (outside repo, temp copy): diagnostics exit 0, version `0.22.2`, rooms 50, resources_validated `True`, no repo path `True`; title launch exit 0 state `title`; gameplay exit 0 state `playing` ticks 7; audio available `True` music 1 apu writes 93; bundled save/load `True`, dialogue `True`, ending flow `True`.
- **All required release checks pass:** `True`. Launch logs: `release_launch_logs.json`, `release_validation.log`, `pyinstaller_build.log`; screenshots `screens/release_*.png`.

## 13. Remaining limitations

- Natural full-game route coverage stops at room 0x0D: 6/250 stars collected naturally; 244 remain (204 world + 40 mini-game).
- 0/12 quest chains completed in a full natural route; all 12 verified only via controlled-entry/engine scenarios (Q08/Q12 partial).
- All five mini-games validated at controlled-entry/lifecycle level; only bank 11 has a reproducible deterministic ordinary-controller success scenario (entered via controlled doorway trigger state), and bank 14 ordinary gameplay collected 5/10 stars without completion. Natural world entry + success/failure for all five not demonstrated.
- Ending pages/song/save/title/Continue pass only in deterministic application flow from an ending-ready state; the natural 250-star + Showdown prerequisite path was not completed.
- Bank 12 special entry 0x7A checkpoint screen body remains the documented unmodeled presentation residual (warp commit works).
- Cast/credits use exact ROM text/order over an approximate CHR tile backdrop; retained documented approximation.
- Long-session test is an accelerated deterministic 30-minute room-0x00 input pattern (108,000 ticks), not a wall-clock all-mini-game session.
- Historical preservation/evidence tests (21 baseline failures) remain failing for the same baseline reasons; they are unrelated to Phase 64-67 behavior and were not altered.

## 14. Final Quality Gate verdicts

| Gate | Verdict | Evidence |
|---|---|---|
| **QG-64 — Natural Gameplay and Quest Completion** | **FAIL** | Natural routes executed only rooms 0x00->0x0E->0x0D (2 stars -> 6/250, key pickup/use, one ordinary room transition). All 12 quest chains passed handler/state verification only via controlled-entry scenarios; 0/12 were completed in a full natural route. Q08/Q12 partially verified. No progression blocker was identified as an engine defect, but the PASS criterion 'all required quest chains can be completed through ordinary gameplay' is not demonstrated by natural evidence. |
| **QG-65 — Complete Star and Mini-Game Progression** | **FAIL** | 6/250 stars collected naturally (world stars in rooms 0x00/0x0E/0x0D); 244 remain. Bank 11 archery is playable to success via ordinary controller input after the corrected room 0x1D doorway trigger (reproducible deterministic scenario), but natural world-route entry/mini-game completion for all five mini-games was not achieved. Bank 14 ordinary D-pad controller collected 5/10 stars and did not complete within 9999 ticks; banks 9/10/13 were verified at controlled entry/lifecycle level only. The 250-star gate was verified closed/open only in controlled diagnostics; it was not opened naturally. |
| **QG-66 — Ending and Long-Session Stability** | **FAIL** | Ending prerequisite logic, 8-page ROM cast/credits order, navigation/auto-advance, song 1, completion save, title 'Adventure Complete!' and Continue restore all pass in deterministic application flow, but the ending was not reached through natural progression (requires 250 natural stars + Showdown success). Save/load integrity and accelerated 30-minute (108,000 tick) long-session stability with bounded EventLog and consumer safety pass. |
| **QG-67 — Final Release Acceptance** | **PASS** | Windows one-folder release rebuilt with additive Game IR v0.22.2 (bundled v0.22.0/v0.22.1 preserved); clean-directory packaged executable validation all_required_pass=True; no new test failures=True; ROM/v0.22.0/v0.22.1/v0.22.2 preservation=True; required evidence artifacts present. |

### Final verdict: **PARTIAL — PLAYABLE WITH DOCUMENTED LIMITATIONS**

The reconstruction is playable, release-validated and regression-clean, with real natural-input evidence for early progression (rooms 0x00/0x0E/0x0D, 6 stars, key/door, save/load) and corrected defects. It is not declared PASS because the acceptance requirement of a natural full-game playthrough (all quests, all 250 stars, all five mini-games naturally entered/completed, natural ending) is not met. No new engine-level progression blocker was found; the gap is incomplete automated natural traversal of the full adventure.

## Artifacts

- `output/phase-64-67/ending_acceptance.json`
- `output/phase-64-67/long_session_stability.json`
- `output/phase-64-67/minigame_acceptance_matrix.json`
- `output/phase-64-67/natural_playthrough_routes.json`
- `output/phase-64-67/performance_results.json`
- `output/phase-64-67/playable_progression_graph.json`
- `output/phase-64-67/preservation.json`
- `output/phase-64-67/quest_acceptance_matrix.json`
- `output/phase-64-67/regression_comparison.json`
- `output/phase-64-67/release_launch_logs.json`
- `output/phase-64-67/release_validation.json`
- `output/phase-64-67/save_load_acceptance.json`
- `output/phase-64-67/star_collection_acceptance.json`
- `output/phase-64-67/visual_review_inventory.json`
- `output/phase-64-67/screens/`
- `output/phase-64-67/natural_routes/`
- `output/phase-64-67/saves/`
- `output/phase-64-67/full_pytest.log`
- `output/phase-64-67/release_validation.log`
- `output/phase-64-67/release_launch_logs.json`
- `output/phase-64-67/pyinstaller_build.log`
