# Phase 10 — Differential Verification Report

**Scenario:** `room0e_exploration_t02_t13_return` — Game IR **0.10.0** vs natural-input MesenCE reference capture

- Reference capture: `verification/reference/` (tick k = original endFrame 899+k; natural input only, no state/RAM injection).
- Reference repeatability: states byte-identical = **True**; events byte-identical = **True**.
- Runtime replay of the final IR reconstruction: deterministic = **True**; final state SHA-256 `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`.

## State comparison

| Metric | Value |
|---|---:|
| Ticks compared (tick 0 .. 2001) | 2002 |
| Mapped RAM/score fields per tick | 106 |
| RAM/score field checks | 212,212 |
| T13 persistent active-flag checks (6 records) | 12,012 |
| **Total state checks** | **224,224** |
| Classified timing differences | 8 |
| Mandatory mismatches | **0** |

Semantic variables without a 1:1 RAM byte (not directly compared): `hud.life_icons, player.anim_flip, player.draw_anim_flip, player.draw_anim_state, player.draw_anim_tile, player.draw_b5, scene.load_ticks_left, scene.loading, score, t13.record_07_active, t13.record_09_active, t13.record_11_active, t13.record_26_active, t13.record_52_active, t13.record_60_active`.
T13 active flags are compared against the original compact-record active byte (`$05CD+5*record+3 != 0`); `player.draw_*` values are validated indirectly through semantic OAM.

## Event comparisons

| Event class | Reference | Runtime | Match |
|---|---:|---:|---|
| SFX requests (SFX 9/12/15/19) | 42 | 42 | True |
| Score changes (per-tick decoded-score transitions) | 10 | 10 | True |
| T13 pickups (`$F2B0`) | 3 | 3 | True |
| T02 object overlaps (`$917A`) | 2 | 2 | True |
| Scene transitions (`$A59B`) | 2 | 2 | True |
| Item use (`$8BC0/$8C80/$9754`) | 1 | 1 | True |
| Deferred music requests (`$EFF0`) | 2 | 2 | True |

- SFX ticks/ids (42 events): [(332, 12), (576, 12), (672, 15), (813, 9), (821, 9), (829, 9), (837, 9), (845, 9), (853, 9), (861, 9), (869, 9), (1094, 12), (1237, 19), (1238, 19), (1239, 19), (1240, 19), (1241, 19), (1242, 19), (1243, 19), (1244, 19), (1245, 19), (1246, 19), (1247, 19), (1248, 19), (1249, 19), (1250, 19), (1251, 19), (1252, 19), (1253, 19), (1254, 19), (1255, 19), (1256, 19), (1322, 12), (1509, 9), (1517, 9), (1525, 9), (1533, 9), (1541, 9), (1549, 9), (1557, 9), (1565, 9), (1802, 15)].
- Score transitions: [(576, 2, 2), (672, 10, 12), (814, 2, 14), (815, 2, 16), (816, 2, 18), (817, 2, 20), (1506, 2, 22), (1507, 2, 24), (1508, 2, 26), (1509, 2, 28)].
- T13 pickups: [(332, 4, 9), (1094, 8, 60), (1322, 5, 11)].
- T02 overlaps: [(774, 60, 3, 8), (1465, 59, 2, 8)].
- Scene transitions: [(672, 14, 720), (1802, 0, 430)]; rejected transition checks at ticks [576].
- Music requests: [(792, 8, None), (1922, 11, 'audio.music_song_11')] (plus initial song 11 at tick 0).
- Reference T02 dispatch hook counts from frame 899: {'919E': 5580, '9365': 3090, '93CA': 3090, '8966': 1974, 'B88B': 1974, 'FC9E': 369}.
- Runtime `unresolved_behavior` events: 0; `hud.refresh` events: 3.

## Semantic OAM comparison

- Checkpoints: 38; present blocks matched: **86 / 86**; absent/off-screen checks passed: **276 / 276**; mandatory match: **True**.
- Sources: player metasprite (draw-time anim state/tile/flip/B5, idle composite and $B5>=4 alternate frame rule), declarative T02 overlap objects (Room 0 handlers and Room 0x0E entries 59-62, drawn on overlap tick via D7DD draw-before-overlap), T13 world objects (Room 0 key; Room 0x0E records 60/11/7), handler-0 oscillating heads + chains (all 5 Room 0x0E objects when visible).
- OAM attribute bit 5 (behind-background priority) is set by the original bank-8 $B8A3 pass for Room 0x0E sprites and is masked out in both sides before comparison.

## Graphics comparison

- Checkpoints: 20; mandatory match with classified differences: **True**.
- CHR comparisons: 20, mismatches (all classified): 5.
- Background tiles: 15,360 compared, 114 classified mismatches.
- Background attribute palette entries: 15,360 compared, 60 classified mismatches.
- HUD content rows 25-27: 1,920 compared, 9 classified mismatches; HUD attributes: 160 checks, 0 mismatches.
- HUD top-border row 24: 640 tiles, 388 mismatches (excluded presentation row).
- Background palettes: 320 checks, 32 classified mismatches.

## Final state

| Field | Runtime | Reference |
|---|---|---|
| room | 0 | 0 |
| player world X / screen X / screen Y | 430 / 204 / 176 | 430 / 204 / 176 |
| score | 28 | 28 |
| flag word Room 0 / byte 7 | 255 / 231 | 255 / 231 |
| visit bytes 0/1 | 1 / 64 | 1 / 64 |
| T13 active rec09/11/60/07 | 0/0/0/1 | 0/0/0/1 |
| scroll left / map / ring / fine | 224 / 15 / 32 / 0 | 224 / 15 / 32 / 0 |
| meter value/display/timer | [0, 0, 0] | [0, 0, 0] |
| **final state match** | **True** | |

## Classified differences (complete)

| ID | Classification | Scope | Detail |
|---|---|---|---|
| P10-DIFF-01 | TIMING_DIFFERENCE | state | scroll.map_col differs on the 3 streaming ticks of each blocking load (ticks 673-675: runtime 15 vs ref 20/22/25; ticks 1803-1805: runtime 26 vs ref 9/12/14). Final values at step 4 (26 and 15) and every later tick are exact. |
| P10-DIFF-02 | TIMING_DIFFERENCE | state | On the return transition tick (tick 1802) the original $F883/$868F scan is interrupted mid-frame (03D1=0, 03D2=1) and completes at load step 1 (tick 1803: 0/2); IR keeps the previous room's indices until step 1. |
| P10-DIFF-03 | PRESENTATION_DIFFERENCE | rendering | $9754 deferred door-opening nametable overlay (18 tiles + 12 attribute palette entries, rows 16-21 / cols 24-26) is not rendered: frame 1570 after key use, and the opened door persists in the original nametable after Room 0 re-entry (frames 2710/2718/2750/2900). |
| P10-DIFF-04 | TIMING_DIFFERENCE | rendering | HUD score digits are rendered live from semantic score; the original display-refresh path lags by a few frames (frame 1475 tick 576: units digit; frame 1575 tick 676: tens digit; frame 2405 tick 1506: units digit). HUD matches at subsequent checkpoints. |
| P10-DIFF-05 | PRESENTATION_DIFFERENCE | rendering | Dynamic HUD energy-meter bar tiles (rows 1-3, cols 14/17) updated by original $F2CD/$F328 VRAM side effects are not rendered; observed at frame 2221 (6 tiles) while the static HUD retains the full-bar tiles. |
| P10-DIFF-06 | TIMING_DIFFERENCE | rendering | At frame 2136 (tick 1237) the leftmost streamed background column (24 tiles) lags by one column while the camera scrolls; the other 744 visible tiles match. |
| P10-DIFF-07 | PRESENTATION_DIFFERENCE | rendering | CHR-RAM and background palette streaming during the blocking loads is applied atomically: at frame 1575 (tick 676) 3,946 CHR bytes and the last background palette entry still reflect the previous room; at frame 2710 (tick 1811) 2,352 CHR bytes and the last background palette entry differ. |
| P10-DIFF-08 | PRESENTATION_DIFFERENCE | rendering | After Room 0 re-entry the original CHR-RAM retains tiles $DF-$FA copied by $888D from the persisted queue B slots (B2=11, B3=60 -> T13 entries 11/60) and the Room 0x0E T13 object tiles, plus one residual tile $AE (376 bytes total); runtime uses static chr.room0. |
| P10-DIFF-09 | PRESENTATION_DIFFERENCE | rendering | HUD top-border row 24 (nametable row 24, $D2 marker row) is not static content after scrolling (388 tile mismatches across 20 checkpoints); HUD content rows 25-27 and 8 attribute bytes are compared instead. |
| P10-DIFF-10 | PRESENTATION_DIFFERENCE | rendering | Room 0 unused sprite palettes 2-3 change via original runtime effects (Phase 9 P9-DIFF-05); used palettes 0-1 match in Room 0 and all 16 Room 0x0E sprite palette bytes match. |
| P10-DIFF-11 | TIMING_DIFFERENCE | oam_rendering | Transition ticks (frame 1571 tick 672 and frame 2701 tick 1802) are excluded from OAM/graphics checkpoints: the original still displays the previous room's OAM/graphics on the transition frame because the render pass runs after the blocking load returns, while the IR switches scene at transition commit. All mapped state at those ticks matches. |
| P10-DIFF-12 | AUDIO_SYNTHESIS_LIMITATION | audio | APU waveform synthesis is not reconstructed. SFX 9/12/15/19 and the deferred music requests (song 8 at Room 0x0E entry, song 11 on return) are verified as exact request events; SFX 19 is event-exact only (no descriptor extracted). |
| P10-DIFF-13 | PRESENTATION_DIFFERENCE | oam | OAM attribute bit 5 (behind-background priority, added by the original bank-8 $B8A3 pass / room script entry $F4B8) is normalized out; B8C5 ambient sprites and $87E4 decorative OAM groups are excluded from semantic OAM (their state $0581-$058A is verified). |

No `RECONSTRUCTION_ERROR`, `RUNTIME_ERROR`, `UNMODELED_HANDLER`, `UNMODELED_OBJECT` or `UNKNOWN_ORIGINAL_BEHAVIOR` difference remains for the mapped verification scope.
**All mandatory differential checks match: True.**
