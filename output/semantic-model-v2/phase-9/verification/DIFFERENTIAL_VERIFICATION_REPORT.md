# Phase 9 — Differential Verification Report

**Scenario:** `room0_key_door_room0e` — Game IR **0.9.0** vs natural-input MesenCE reference capture  
**Reference mapping:** runtime tick `k` <-> original endFrame `899 + k`  
**Overall mandatory result:** **PASS**

## State
- Ticks compared: **851** (0..850); mapped fields/tick: **70**
- Total mapped-field checks: **59570**
- Exact mismatches: **3**; mandatory mismatches: **0**
- Classified differences: **3** (`scroll.map_col` at ticks 673-675, frames 1572-1574: runtime 15 vs reference 20/22/25; exact final 26 from tick 676; TIMING_DIFFERENCE U14)

## Events
- SFX requests: **3** reference vs **3** runtime — match **True** (ticks [332, 576, 672]; ids [12, 12, 15])
- Score additions: **2** reference nonzero D3F4 vs **2** runtime — match **True** ([(576, 2, 2), (672, 10, 12)])
- Key pickup: match **True** (tick 332, record 9/object 4)
- Item/door use: match **True** (tick 576, flag 0, SFX 12, +2 score)
- Scene transition: match **True** (tick 672, room 14, spawn 720/184, SFX 15, first-visit +10)
- Music difference: **1** classified (Room-0x0E handler song 8 request at tick 792; OUT_OF_SCOPE_ROOM_0E_HANDLER)

## OAM
- Checkpoints: **18**
- Present semantic blocks checked/matched: **36/36** (mandatory match **True**)
- Key-absence checks: **21** matched

## Rendering / resources
- CHR comparisons: **6**, mismatches **0** (room-0 asset SHA-256 `8e4136ec...`; room-0e asset SHA-256 `71cb66cb...`)
- Background tiles: **4608** compared, **18** mismatches (all 18 at frame 1570 door-opening overlay, classified PRESENTATION_DIFFERENCE)
- Background attribute palette entries: **4608** compared, **12** mismatches (all 12 in the same door region)
- HUD rows 25-27 tiles: **576** compared, **1** mismatch (frame 1475 units digit HUD refresh lag, TIMING_DIFFERENCE)
- HUD top-border row 24: **192** compared, **120** mismatches (PRESENTATION_DIFFERENCE after scroll)
- HUD attributes: **48** compared, **0** mismatches
- Background palette: **96** checks, **0** mismatches; used sprite palettes: **48** checks, **0** mismatches; Room-0E all 16 sprite entries match
- Graphics mandatory match with classified differences: **True**

## Final state
- Runtime: room 14, world_x 720, screen (128,184), score 12, visited_flag0 1, room_ready 1, left_edge 592, map/ring/fine 26/34/16
- Reference: room 14, world_x 720, screen (128,184), score 12, visited_flag0 1, room_ready 1, left_edge 592, map/ring/fine 26/34/16
- Final state match: **True**; runtime final SHA-256: `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358`

## Reproducibility
- Reference capture repeated twice: states identical **True**, events identical **True**
- Runtime executed three times: final hashes identical **True**; all three final hashes `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358`

## Classified differences
- **P9-DIFF-01** [TIMING_DIFFERENCE] (state): scroll.map_col transient during room-load streaming frames 1572-1574 (runtime 15 vs reference 20/22/25); frame 1575+ exact (26).
- **P9-DIFF-02** [PRESENTATION_DIFFERENCE] (rendering): Door-opening nametable effect at frame 1570 (18 tiles + 12 attribute palette entries cleared/changed in doorway region); opening visual from deferred $9754 records is not rendered (U15).
- **P9-DIFF-03** [TIMING_DIFFERENCE] (rendering): HUD score-digit tile write lags semantic score by a few frames (frame 1475 units digit 0 vs semantic 2); HUD matches at frame 1570 (0002) and 1590+ (0012). HUD digits are rendered live from semantic score.
- **P9-DIFF-04** [PRESENTATION_DIFFERENCE] (rendering): HUD top-border row 24 ($D2 marker/background row) is not static after scrolling; HUD rows 25-27 and attributes match at every checkpoint.
- **P9-DIFF-05** [PRESENTATION_DIFFERENCE] (rendering): Room-0 unused sprite palettes 2-3 change during original runtime; sprites use palettes 0-1 (exact match); Room-0E all 16 sprite palette bytes match.
- **P9-DIFF-06** [OUT_OF_SCOPE_ROOM_0E_HANDLER] (events/audio): Reference frame 1691 (tick 792) calls $EFF0 with song 8 from an unmodeled Room-0x0E T02 handler; runtime does not emit this music request. No mapped state or rendering difference.
- **P9-DIFF-07** [PRESENTATION_DIFFERENCE] (state_excluded): $0582 changes 2->3 at frame 1252 as part of B8C5 ambient decorative-animation/timer state; not mapped as gameplay state (Phase 8 mislabeled lives). HUD life icons remain 2 static tiles and match.
- **P9-DIFF-08** [PRESENTATION_DIFFERENCE] (rendering): Room-0E CHR/nametable streaming over load frames 1572-1589 is applied atomically; stable frames 1590+ match exactly (CHR SHA-256, background and HUD).
- **P9-DIFF-09** [PRESENTATION_DIFFERENCE] (rendering): Unmodeled Room-0/0x0E decorative OAM/HUD sprite groups and ambient effects remain excluded from semantic OAM (same scope as Phase 8).
