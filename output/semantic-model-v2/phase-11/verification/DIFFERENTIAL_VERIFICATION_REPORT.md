# Phase 11 Differential Verification Report

- Game IR version: **0.11.0**; scenario `room0e_room0d_right_side_scripts_audio`; ticks **2701** (frames 899–3600).
- Reference repeatability (official vs repeat): states=True, events=True, apu_writes=True, audio_state=True.
- Mapped state: 126 direct + 2 u16 variables, 348558 field-ticks; total raw mismatch events **16**, classified timing differences **16**, mandatory unclassified **0**.
- T13 persistent-byte checks: 21616 across records [7, 9, 11, 26, 52, 60, 18, 51], mismatches 0.
- Event contracts: sound=True (59 calls), score=True, T13 pickups=True (records_match=True), T02 overlaps=True, exit transitions=True, load timing=True, scripted transitions=True, item use=True, music=True.
- Audio: driver state 163 vars × 2702 frames match=True; APU writes 24924 across frames 900–3600 match=True; initial state frame 899 match=True.
- Room scripts: observed B88B/8966/87E4 hook windows match runtime execution window=True; SFX6 triggers=0; AE0B timer max=0; player mode-1 ticks=0.
- OAM semantic checkpoints: 18/18 present blocks matched, 31 absence checks passed, match=True.
- Graphics checkpoints (10): background exact 9/10 (1570 classified door overlay), CHR exact 10/10, palette exact 5/10, HUD rows1-3+attrs exact 8/10; mandatory match=True.
- Isolated determinism: True.
- Final state: room=14 x=1685 y=56 score=48 meter=20 flags(w4,w6,w7)=(255,255,159); state SHA-256 `8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8`.

## Classified timing differences

- tick 673 / frame 1572 `scroll.map_col` reference=20 runtime=15 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 674 / frame 1573 `scroll.map_col` reference=22 runtime=15 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 675 / frame 1574 `scroll.map_col` reference=25 runtime=15 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1081 / frame 1980 `scroll.map_col` reference=8 runtime=18 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1082 / frame 1981 `scroll.map_col` reference=10 runtime=18 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1083 / frame 1982 `scroll.map_col` reference=13 runtime=18 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1195 / frame 2094 `room.script_start_index` reference=6 runtime=44 — TIMING_DIFFERENCE: At exit-list commit the original $F883 room-table scan ($86CE) runs across the frame boundary, so endFrame samples catch $03D1 mid-increment (6 at commit frames 2094/2279/2522; frame 1979 sampled before the first increment); at the next load frame $03D1 reaches the exact target script start index (44/54) and matches. IR commits the final start index at load step 1.
- tick 1196 / frame 2095 `scroll.map_col` reference=18 runtime=20 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1198 / frame 2097 `scroll.map_col` reference=23 runtime=20 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1380 / frame 2279 `room.script_start_index` reference=6 runtime=54 — TIMING_DIFFERENCE: At exit-list commit the original $F883 room-table scan ($86CE) runs across the frame boundary, so endFrame samples catch $03D1 mid-increment (6 at commit frames 2094/2279/2522; frame 1979 sampled before the first increment); at the next load frame $03D1 reaches the exact target script start index (44/54) and matches. IR commits the final start index at load step 1.
- tick 1381 / frame 2280 `scroll.map_col` reference=25 runtime=35 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1382 / frame 2281 `scroll.map_col` reference=28 runtime=35 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1383 / frame 2282 `scroll.map_col` reference=30 runtime=35 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1623 / frame 2522 `room.script_start_index` reference=6 runtime=44 — TIMING_DIFFERENCE: At exit-list commit the original $F883 room-table scan ($86CE) runs across the frame boundary, so endFrame samples catch $03D1 mid-increment (6 at commit frames 2094/2279/2522; frame 1979 sampled before the first increment); at the next load frame $03D1 reaches the exact target script start index (44/54) and matches. IR commits the final start index at load step 1.
- tick 1624 / frame 2523 `scroll.map_col` reference=43 runtime=45 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.
- tick 1626 / frame 2525 `scroll.map_col` reference=48 runtime=45 — TIMING_DIFFERENCE: Original $C500 streams map columns across blocking load frames (map_col 20/22/25, 8/10/13, 18/23, 25/28/30, 43/48); IR holds the pre-stream column and matches the finalized column after load. Observed only during scene.loading=1 ticks.

## Mandatory mismatches

None.

## Result

**PASS**
