# Phase 10 — Holistic Report: Multi-Room Gameplay, Reusable Script Execution and World-Object System

**Project:** RetroGame Factory / ROM Inspector — DIZZY ROM Reconstruction  
**Phase:** 10 — Multi-Room Gameplay, Reusable Script Execution and World-Object System  
**Date:** 2026-12-25  
**Status:** **PASSED — natural-input Room 0x0E gameplay, declarative T02/T13 reconstruction, differential verification and return transition**  
**Target ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**ROM format:** NES 2.0, mapper 71 submapper 0, 16 × 16 KiB PRG banks, 8 KiB CHR-RAM, vertical mirroring

---

## 15.1 Executive Summary

**Objective.** Generalize room-specific gameplay behavior and reusable world-object interactions, using Room 0x0E as the experimental environment, without adding hardcoded Room 0x0E procedures.

**Implemented.**

1. **Gameplay scenario (natural input only, from boot).** The Phase 9 natural-input prefix (frames 1–1585: boot, Room 0 key pickup, key use at the door, transition into Room 0x0E, 14-tick load) continues with 1,315 frames of Room 0x0E gameplay and the natural return to Room 0:
   - walk right and jump into the T02 handler-3 object at (835,150) → flag bit toggled, pickup state `$1C`, 8 × SFX 9, +8 score (tick 774);
   - walk left to the T13 record-60 object at (500,168) and pick it up with B → queue (object 8, record 60), SFX 12 (tick 1094);
   - climb the left slope (collision/slope walk verified) and pick up T13 record-11 at (300,136) with B (tick 1322);
   - during that walk, cross the T02 handler-0 oscillating object at world X 400: its deterministic RNG-driven head is at the bottom of its travel and the player overlaps it → `$F328` meter +20, 20 × SFX 19 display steps, `$B5=8` (tick 1237);
   - jump from the platform edge into the T02 handler-2 object at (377,116) → flag bit toggled, pickup state `$1C`, +8 score (tick 1465);
   - walk right to the return door at (720,184), press B → transition record 8 (`flag_index $FF`, always armed) → Room 0 re-entry at (430,176), 14-tick blocking load, and stable Room 0 idle (transition tick 1802; first normal tick 1817).
   - Natural NMI deferred song requests are reproduced exactly: song 8 at tick 792 (120 frames after Room 0x0E entry) and song 11 at tick 1922 (120 frames after return). This corrects the Phase 9 assumption that the song-8 request came from a T02 handler.
2. **Game IR v0.10.0 (additive; v0.8.0 and v0.9.0 preserved).**
   - Declarative T02 room-script handler records (`scene.script_handlers`, kinds `overlap_toggle_object` and `oscillating_meter_object`) driven by ROM table resources replace the hand-expanded per-room `room_scripts` procedure; both Room 0 (2 entries) and Room 0x0E (9 entries) use the same mechanism and the same `t02_handlers_tick` op.
   - T13 world objects generalized to all Room 0x0E objects (5 records) plus the Room 0 key, with persistent semantic active flags (the original compact RAM Y byte is not restored on room changes).
   - Deterministic `rng_step` ($FC9E) with the two ambient RNG consumers ($874F, $B898) and the complete B8C5 ambient state machine ($B88B–$BA4B, variables `$0581–$058A`, effect/move tables).
   - NMI clocks moved into an every-tick `nmi_tick` (`meter_tick` + `audio_deferred_song_tick`), including loading ticks; `meter_tick` now sets `$B5=8` on display increments and writes `$03D5`.
   - Generic room-visit bitmap reward (`room_visit_reward`, `$F8E6`, `$C200`/`$F918`/`$0712–$0719`), Room 0 return transition record 8 (`visited_flag_index: 255`), Room 0 load configuration, and `scene_load_save_reset.reset_queue_b=false` (queue B persists across rooms; queue A resets to `[0,1,2,3]` via `$888D`).
   - Draw-time player state capture (`player.draw_b5`, `player.draw_anim_state/tile/flip`) and metasprite `variant_rule` + idle frame_b add variable, reproducing the original `$D02C` player renderer (including the `$B5>=4` +5-frame alternate walk frames) and fixing an OAM timing mismatch hidden in Phases 8–9.
   - Declarative T02 rendering sources `t02_object_quad` and `t02_oscillating_group` with the exact `$D7DD` 8-bit wrap draw and `$D7BF` chain draw.
3. **Runtime.** All new constructs are interpreted by the pure-Python deterministic runtime (no ROM/emulator/Ghidra/ROM Inspector dependency). Phase 8 and Phase 9 documents execute unchanged with identical final hashes.
4. **Resources.** 44 ROM-only resources (33 reused byte-for-byte from Phase 9 + 8 tables + 3 decoded metadata files) with full provenance and hashes; clean-directory re-extraction is byte-identical.
5. **Differential verification.** 2,002 ticks compared against a repeatable natural-input MesenCE capture (two independent processes byte-identical): **224,224 state checks, 0 mandatory mismatches, 8 classified timing differences**; 42 SFX events, 10 score transitions, 3 T13 pickups (with record indices), 2 T02 overlaps, 2 scene transitions, 1 item use and 2 deferred music requests exact; semantic OAM 86 present blocks + 276 absence checks exact at 38 checkpoints; rendering at 20 checkpoints with only classified presentation/timing differences; final state exact.
6. **Tests.** 332 baseline + 32 new = **364 passed, 0 failed, 0 skipped**.
7. **Preservation.** 2,017 baseline files → 2,009 unchanged, **8 expected shared IR doc/infrastructure modifications**, 0 unexpected, 0 missing, **1,008/1,008 Phase 5–9 output artifacts unchanged**; ROM unchanged; 13 new files outside the Phase 10 output/doc directories.

**Explicit limitations.** Four Room 0x0E T02 entries (handler-0 params 26–29) and three T13 records (7, 26, 52) are off-screen in the selected natural scenario; they are reconstructed and their state is verified unchanged every tick, but their interaction effects are **NOT_REACHABLE_IN_SELECTED_SCENARIO**, not claimed as dynamically observed. Room 0x0E auxiliary per-frame script entries (`$F4E1` ×4 / `$87E4`, `$9390`, `$AE0B`, `$F4B8` OAM priority pass) are not modeled (verified no mapped-state effect in the scenario). APU waveform synthesis is not reconstructed; SFX 19 is event-exact only. The `$9754` door-opening nametable overlay, the dynamic HUD meter bar, HUD score refresh lag, CHR/palette load streaming, a one-column background streaming lag, and CHR-RAM persistence after return remain classified presentation/timing differences (P10-DIFF-01..13).

---

## 15.2 Preflight and Baseline

- **Repository state:** not a Git worktree (`git status` unavailable); SHA-256 preservation used. Preflight summary: `output/semantic-model-v2/phase-10/work/` scripts and this baseline.
- **Environment:** Python 3.13.14; jsonschema 4.26.0; pytest 9.1.1; Pillow 12.3.0; MesenCE 2.2.1 at `../mesence-recon/dist/mesen-nightly/Mesen.exe` (capture only).
- **Phase 10 preservation baseline:** `output/semantic-model-v2/phase-10/preservation_baseline.sha256.json` (SHA-256 `ba2936af792e566d47ed4aef92724ee322d6f95cd1146442cb61e4c5034a0797`) — **2,017 files**, including **1,008** Phase 5–9 output artifacts; excludes caches and the new Phase 10 output/doc directories.
- **Baseline tests:** **332 passed** (`python -m pytest -p no:cacheprovider --override-ini addopts= -q`).
- **Phase 8 baseline execution:** `python runtime/run_vertical_slice.py --headless` → ticks 250, final hash `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140` (re-verified unchanged after all Phase 10 changes, QG-02).
- **Phase 9 baseline execution:** `python runtime/run_phase9.py --headless` → ticks 850, final hash `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358` (re-verified unchanged, QG-02).
- **Baseline artifact hashes:** Phase 8 Game IR `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a`; Phase 9 Game IR `72ba7408a3f7e482b35f94bb7f92796e4b3d50a53f504808804fbd1e24ceade3`; Phase 9 report `b613c0ec7e71edd46ae4d3596b1a950d35aef0de200a8c8c769a5f78e3254d49`; Phase 9 wall-clock schema `d89f4bf9405a0b5de124e434ba8ef2874508c04fdd0e64e8773f7ea186d14c4d`.
- **Target ROM SHA-256 unchanged:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

---

## 15.3 Scenario Investigation and Selection

Candidate comparison: `output/semantic-model-v2/phase-10/scenario/scenario_candidates.json` (SHA-256 `059fbb45aa3a4b86d0293b383690049592d8a390625541a20bffc14543f14118`). Criteria: static evidence, natural reachability, capture reproducibility, new architectural value, resource availability, differential feasibility, risk.

| ID | Candidate | Reachability evidence | Decision |
|---|---|---|---|
| **P10-CAND-A** | **Room 0x0E exploration: T02 handler-3 jump object, T13 records 60/11 via B, handler-0 meter object, T02 handler-2 jump object, return transition record 8 to Room 0** | **OBSERVED with natural controller input from boot (probes; official + repeat captures byte-identical)** | **SELECTED** |
| P10-CAND-B | Room 0x0E walking-only collision probe | OBSERVED (probe) | Rejected as primary: no object interaction; subsumed by A |
| P10-CAND-C | Immediate return transition (B at spawn) | OBSERVED (probe, transition frame 1613) | Subsumed: return transition is the end of A |
| P10-CAND-D | Right-side objects beyond the floor gap (handler-0 params 26–29, T13 records 7/26/52, handlers 2/3 param 9) | NOT REACHED in the explored natural input space (floor gap cols 126–139 / step geometry) | Not selected; reconstructed generically and reported NOT_REACHABLE_IN_SELECTED_SCENARIO |
| P10-CAND-E | State-injected far-right exploration | state injection only | Rejected: natural path exists |

**Final scenario:** `room0e_exploration_t02_t13_return`, 2,001 ticks (original frames 899–2900; tick k ↔ endFrame 899+k). Input windows are natural controller buttons only; no `emu.write`, state injection or RAM mutation is used by the capture script (classification `natural_input_no_state_injection`).

---

## 15.4 Original-Game Observations

### 15.4.1 Capture environment and reproducibility

- Tool: MesenCE 2.2.1 headless `--testRunner --timeout=240 --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true`.
- Script: `tools/game_ir/capture_phase10.lua.tmpl` (rendered to `verification/reference/capture.lua`). Logs 111 RAM fields at endFrame for frames 1..2900, hooks 23 code addresses (including `919E/9365/93CA` handler dispatch, `FC9E` RNG calls, `917A` flag toggle, `F2B0` T13 pickup, `F98D` SFX, `D3F4` score, `EFF0` music, `A54D/A59B` transitions, `C500` load), and snapshots OAM/palette/nametables/PPU/CHR/RAM at 95 checkpoint frames.
- Two independent MesenCE processes produced byte-identical `states.ndjson` (`1f745a397822ecd9baa5f6bb53e23af4988fbc8cdb24c75ec499967fe23eb977`, 2,900 rows) and `events.ndjson` (`a9e0ee7d7dd906b209c598502bf3bec33175e28b2dfd3a2d77e71bf749a1009e`, 16,334 events). Artifacts: 561 files; manifest SHA-256 `150ffc7d92c9b35f3e46291f6c643315a1c0c3cef2ab0507a823ca7c669a54a3`.
- Capture bytes are verification-only; no capture byte is read by any extractor, builder or the runtime.

### 15.4.2 Fixed input windows (absolute frames)

Start 620–623, Start 820–823 (boot); Right 900–956; A+Right 957–981; A+Left 982–1010; Left 1011–1042; A 1043–1100; Left 1108–1150; A+Left 1152–1174; Left 1175–1205; B 1207–1208; Right 1237–1431; B 1453–1454; B 1549–1550 (Phase 9 prefix); Right 1590–1660; A 1672–1673; Left 1785–1960; B 1972–1973; Left 2070–2186; B 2200–2201; Right 2300–2352; A 2362–2363; Right 2490–2670; B 2680–2681 (Room 0x0E and return).

### 15.4.3 Observed timeline (original game; tick = frame − 899)

| Tick | Frame | Behavior |
|---:|---:|---|
| 0 | 899 | Canonical Room 0 state; RNG `$0A-$0C = 8D AA B0`; ambient B8C5 state `$0581-$058A = B2,02,26,0E,00,00,03,42,00,00`. |
| 332 | 1231 | Room 0 T13 key (record 9, slot 4) picked at state `$11` index 0; compact byte `$05FD=0`; SFX 12. |
| 576 | 1475 | B at door: state `$11` index 0; `$A54D` transition check fails (flag 0); item use sets flag 0, +2 score, SFX 12; deferred `$9754` door overlay. |
| 672 | 1571 | B again: `$A54D` succeeds → Room 0x0E (14), spawn (720,184); SFX 15; first-visit reward +10 (score 12), `$0713=$40`, `$03CF=8`, `$03D0=120`; 14-frame blocking `$C500` load (frames 1572–1585). |
| 687 | 1586 | First normal Room 0x0E tick. T02 dispatch runs handler-0 entries 54–58 (`$919E`) and handlers 2/3 entries 59–62 (`$9365`/`$93CA`) every frame; T13 routine `$8966` scans 10 slots; B8C5 script `$B88B` runs. |
| 774 | 1673 | Jump into handler-3 object entry 60 (world 835,150): `$917A` toggles `$077B` bit4 (FF→EF), `$03D3=1`; pickup state `$1C` from tick 812 (frame 1711): 8 × SFX 9 (ticks 813..869), `$D3F4` +2 on ticks 814–817 (score 20). |
| 792 | 1691 | NMI deferred song request `$EFF0` song 8 (`$03D0` reaches 0). |
| 1094 | 1993 | B action (state `$11` index 0) overlaps T13 record 60 (slot 8, world 500,168) → `$F2B0`: slot inactive, compact `$06FC=0`, queue (8,60), timer0=1, SFX 12; queue shifts at ticks 1117/1141/1165. |
| 1237 | 2136 | Walking left over the step at world X ≈ 400: handler-0 entry 54 (param 25) head state Y=137→… overlaps; `$F3==$F4` → `$F328(+20)` → meter 20, timer 100, display ramps 1→20 over ticks 1237–1256 with 20 × SFX 19, `$B5=8`. |
| 1293 | 2192 | `$874F` (frame counter `$48=0`): `$B5==8` and meter timer ≠0 → `$B5=0`; no RNG call. |
| 1322 | 2221 | B action overlaps T13 record 11 (slot 5, world 300,136) → queue (5,11), SFX 12, compact `$0607=0`. |
| 1465 | 2364 | Jump from platform edge into handler-2 object entry 59 (world 377,116): `$917A` toggles `$077B` bit3 (EF→E7), `$03D3=1`; pickup state `$1C` from tick 1502 (frame 2401): 8 × SFX 9 (1509..1565), +2 on ticks 1506–1509 (score 28); meter -15 ×4 drops value 20→5→0. |
| 1802 | 2701 | B at return door (723,184): `$A54D` matches record 8 (flag `$FF`) → Room 0, spawn (430,176), SFX 15, `$03C6=1`, song desired 11 + countdown 120; `$F883` scan; 14-tick load (frames 2702–2715); saved position (174,1,176) and queue A `[0,1,2,3]` at frame 2714; queue B stays `[0,0,11,60]`; normal resume tick 1817 (frame 2716). |
| 1819 | 2718 | Stable Room 0 re-entry: room 0, world X 430, screen (204,176), score 28, `$074B=1`, `$0774=FF`, `$077B=E7`, `$0712=01`, `$0713=40`, scroll left 224, map/ring/fine 15/32/0. Open door nametable state persists (P10-DIFF-03). |
| 1922 | 2821 | Deferred song request `$EFF0` song 11. |
| 2001 | 2900 | Final state identical to reference in all 13 checked final fields. |

### 15.4.4 Relevant original code

- T02 dispatch: `$8650–$86CD`; scan/index `$F883–$F8E5`; handler tables `$9F8C` / `$9FA9`.
- Handler 0 `$919E–$9220` (table `$8AB3`); handlers 2/3 `$9365–$93C9`, `$93CA–$942E` (tables `$8BA0`, `$8C18`); visited bits `$9167–$918F`; overlap `$F84C–$F882`.
- T13 setup `$882D–$8965`; per-frame `$8966–$8A62`; pickup `$8B22–$8BA8`, `$F2B0–$F2CC`; item use `$8BC0–$8CF1`, `$A199–$A1A8`.
- RNG `$FC9E–$FCB5`; decorative tick `$874F–$877B`; B8C5 ambient `$B88B–$BA50` (tables `$B7EA`, `$B84F`); room script `$9390–$93DC`.
- NMI `$D4B0–$D50A`; meter `$F328–$F3AB`; song request `$EFF0`; room enter `$845E–$852C`; visit reward `$F8E6–$F918`.
- Player draw `$D02C–$D0C5` called from `$8382` inside `$8130`.
- Transitions `$A54D–$A5C5`; record 8 at `$A649`.

---

## 15.5 T02 Reconstruction

**Table structure and dispatch.** T02 (`bank1 $86CE`, 332 × 3-byte `[room_id, handler_index, parameter]`) is scanned at room enter by `$F883` (`$03D1` = first index of room; `$868F` runs the init-handler table `$9FA9`, a no-op `$9FC3` stub for handler indices 0/2/3). Per frame `$8650` walks all entries of the current room with cursor `$03D2`/`$46`, looks up the handler address in `$9F8C[handler_index]`, passes `parameter` in `$45`, and handlers continue via `$8684`/`$86C3`. Entries execute in table order every normal frame; there is no per-frame re-arming other than handler-internal state (`$0588/$0589`, `$04E5+2k`, visited bits). T02 handlers run before `$874F` and the `$F2/$CB` script list (`$8966` T13, `$B88B` ambient).

**Room 0x0E entries and semantics.** Indices 54–58 → handler 0 (`$919E`, params 25–29, 2-byte state records at `$04E5+2k`); indices 59–62 → handlers 2/3 (`$9365`/`$93CA`, params 8/9). Visited flag selection: `$C200[index]` = 6,6,7,7,7,7,7,7,7; masks `$F918[index&7]` → entries 59–62 use byte `$077B` bits 3,4,5,6 (masks 8,16,32,64). Handler 0 does not use visited bits.

- **Handler 0 (`oscillating_meter_object`):** table `$8AB3 + param*4` = `[world_x_lo, world_x_hi, min_y, max_y]`. Visible when `(world_x − left)` high byte is 0, or `$FF` with low ≥ 248. State clamps to `[min_y,max_y]`; when direction is 0 it calls `$FC9E` every visible frame and starts ±1 movement when the result < 5 (+1 when at min, −1 otherwise); moves 1 px/frame; at max overshoot clamps; never updates while invisible. Head drawn by `$D7DD` (tile base `$93` or `$97` from `y & 4`, attr 2) and chain of tile `$9B` at x+4 from `y−8` down to `min_y` (terminal `min_y` drawn). Overlap `$F84C(center_x = world_x+8, center_y = y+20, half 16×12)` with `$F3==$F4` → `$F328(+20)`.
- **Handlers 2/3 (`overlap_toggle_object`):** table `$8BA0` (40 entries; handler 2, tile base `$CF`) / `$8C18` (12 entries; handler 3, tile base `$D3`) at `param*3`. Visible when flag bit set and high byte 0 or (`$FF` with low ≥ `$F8`). Overlap `$F84C(center_x = world_x+8, center_y = screen_y+16, half 12×10)` toggles the flag bit, sets `$03D3=1` (player pickup state `$1C`), and draws on the overlap tick (draw-before-overlap).

**Dynamic observations.** Reference hook counts from frame 899: `919E` 5,580 (5 per normal Room 0x0E frame), `9365` 3,090 and `93CA` 3,090 (2 per Room 0 frame + 2 each per Room 0x0E frame), `8966` 1,974 and `B88B` 1,974 (once per normal frame), `FC9E` 369. The runtime executes the same declaration-ordered handlers every normal tick; mapped handler-0 state `$04E5–$04EE`, flags `$0774/$077B`, and pickup state are compared every tick.

**Coverage matrix** (`output/semantic-model-v2/phase-10/evidence/t02_coverage_matrix.json`, SHA-256 `8b842447b9cbf74ef03ab7762ca953bff7822c27a96e91c55494dddbbc6c7521`):

| Entry | Handler / param | Object | Static | Reached (dispatch) | Effect observed | Reconstructed | Diff. verified | Notes |
|---:|---|---|---|---|---|---|---|---|
| 54 | 0 / 25 | X400, Y52–146 | yes | yes | yes | yes | yes | visible ticks ~1001–1819; meter +20 tick 1237; head/chain in OAM; state `$04E5/$04E6` exact |
| 55 | 0 / 26 | X1096, Y80–130 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; `$04E7/$04E8` exact 0 |
| 56 | 0 / 27 | X1170, Y110–165 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; `$04E9/$04EA` exact 0 |
| 57 | 0 / 28 | X2018, Y65–100 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; `$04EB/$04EC` exact 0 |
| 58 | 0 / 29 | X1650, Y8–40 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; `$04ED/$04EE` exact 0 |
| 59 | 2 / 8 (`$9365`) | X377, Y116 | yes | yes | yes | yes | yes | overlap tick 1465 (bit 3); OAM quads incl. wrap draw; pickup state |
| 60 | 3 / 8 (`$93CA`) | X835, Y150 | yes | yes | yes | yes | yes | overlap tick 774 (bit 4); OAM 0..774 + absent 775+ |
| 61 | 2 / 9 (`$9365`) | X1330, Y80 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; flag bit 5 unchanged |
| 62 | 3 / 9 (`$93CA`) | X1456, Y55 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen; flag bit 6 unchanged |
| R0-0 | 2 / 11 (`$9365`) | X80, Y134 | yes | yes | yes (rendered) | yes | yes | rendered quad at Room 0 checkpoints; overlap not triggered in this scenario |
| R0-1 | 3 / 11 (`$93CA`) | X356, Y46 | yes | yes | NOT_REACHABLE | yes | yes (state) | off-screen/unreachable in Room 0 scenario |

**Unresolved.** None at the reconstructed scope. Handler-3 parameters ≥ 12 (used by other rooms) read beyond the `$8C18` data extent into the `$8C3D` jump table and are not extracted (U22).

---

## 15.6 T13 Reconstruction

**Table structure.** Fixed-bank T13 table `$F599`, 64 × 10-byte records; `$882D` copies 5 bytes per record to RAM `$05CD+5i`; `$888D` clears 10 slot table entries `$059B+5s` (5 bytes each), copies 4 tiles from bank 3 to CHR tile `$D7+4*slot` (slots 0–3 HUD from entry 0 using queue B values `$0596..$0599`; then room matches in table order at slots 4+), and writes `[x_lo, x_hi, y, slot, record_index]` to `$059B+5*slot`. Per-frame `$8966/$89CC` scans slots 0..9: active iff slot `y` (`$059D,X`) ≠ 0; draw 2×2 quad `$D7DD` (tile base `$D7+4*slot`, attr 0) when screen-X high byte is 0 or `$FF`; interaction only when state `$11` index 0 with `$A9=0` or state 3–5 with B held, timer0 = 0, `$BF=0`, and overlap `(obj_x − px + $18) & $FFFF < $20` and `(obj_y − py) & $FF >= $E0`; pickup `$F2B0` clears slot Y and compact byte 3 (`$05CD+5*rec+3`), loads queue slot 0 with `(slot, record_index)`, timer0=1, F2=1, then SFX 12. Persistence: the compact byte-3 "Y/active" byte is not restored by `$888D`, so collected objects stay gone across room changes; queue B persists, and on Room 0 re-entry `$888D` uses B2/B3 (11/60) to select HUD T13 entries (observed in CHR, P10-DIFF-08).

**Room 0x0E objects:** record 7 (slot 4, X1320, Y104, tiles `$E7-$EA`), record 11 (slot 5, X300, Y136, tiles `$EB-$EE`), record 26 (slot 6, X2372, Y104, tiles `$EF-$F2`), record 52 (slot 7, X2380, Y240, tiles `$F3-$F6`), record 60 (slot 8, X500, Y168, tiles `$F7-$FA`). Room 0 key: record 9 (slot 4, X100, Y40, tiles `$E7-$EA`).

**Dynamic behavior observed.** Key: rendered until pickup tick 332, pickup queue (4,9), SFX 12, absent afterward and still inactive after returning to Room 0 (compact `$05FD=0`). Record 60: rendered while approaching from spawn (including the `$D7DD` wrap-entry frames when `hi=$FF, lo>=$F8`), picked at tick 1094 (state `$11` index 0), queue (8,60), SFX 12. Record 11: rendered from tick ~1042, picked at tick 1322, queue (5,11), SFX 12. Records 7/26/52 off-screen; active flags verified 1 and matching compact bytes `$05F3/$0652/$06D4`.

**Coverage matrix** (`evidence/t13_coverage_matrix.json`, SHA-256 `7f5fbf819ca493af866654ed824f7af397afb22e21372ed84950f3135e53bb20`):

| Record | Room | Slot | World X/Y | Status |
|---:|---:|---:|---|---|
| 9 | 0 | 4 | 100 / 40 | static, reached, effect observed (pickup tick 332), reconstructed, differentially verified (incl. no-respawn after return) |
| 7 | 14 | 4 | 1320 / 104 | static, reached, reconstructed, differentially verified (active flag only), NOT_REACHABLE_IN_SELECTED_SCENARIO |
| 11 | 14 | 5 | 300 / 136 | static, reached, effect observed (pickup tick 1322), reconstructed, differentially verified |
| 26 | 14 | 6 | 2372 / 104 | static, reached, reconstructed, differentially verified (active flag only), NOT_REACHABLE_IN_SELECTED_SCENARIO |
| 52 | 14 | 7 | 2380 / 240 | static, reached, reconstructed, differentially verified (active flag only), NOT_REACHABLE_IN_SELECTED_SCENARIO (Y=240 below playfield) |
| 60 | 14 | 8 | 500 / 168 | static, reached, effect observed (pickup tick 1094), reconstructed, differentially verified |

**Reusable representation.** v0.9 `world_objects` was sufficient once the active state was treated as a persistent semantic variable (`t13.record_XX_active`, compared against reference compact byte ≠ 0 for all 6 records across all 2,002 ticks: 12,012 checks, 0 mismatches); rendering uses the exact `$89CC` visibility rule and `$D7DD` wrap draw. Interaction rules unchanged from v0.9 were verified on Room 0x0E objects (including state 3–5 with B held and state `$11` index 0).

---

## 15.7 Game IR Architecture

- **Previous version:** 0.9.0 (frozen at `output/semantic-model-v2/phase-9/vertical_slice/game_ir.json`, hash `72ba7408…ceade3`).
- **New version:** **0.10.0** (`output/semantic-model-v2/phase-10/vertical_slice/game_ir.json`, SHA-256 `954a440d5a02da82fd7512b0bac219c66e6c6b71d68790ac57441eaf7868df57`). Schema `docs/game-ir/game-ir.schema.json` = `src/game_ir/schema/game-ir.schema.json` (SHA-256 `707274e99dfaf2fcbf6f48f7a22dae85109b4404d7095b92605fcdbea49579cf`), Draft 2020-12, `ir_version` pattern `^0\.(8|9|10)\.[0-9]+$`.
- **Document statistics:** 141 variables (120 non-ephemeral, 106 RAM/score-mapped or semantic), 20 procedures (removed hand-expanded `room_scripts`; added `t02_dispatch`, `rng_step`, `nmi_tick`, `ambient_decor_tick`, `ambient_b8c5_tick`), 2 scenes (`room_0`: 2 handlers, 1 object, 1 transition, 1 item rule, load config; `room_0e`: 9 handlers, 5 objects, 1 transition, load config), 9 tables, 44 resources, 14 sprite sources, 22 unresolved items (U01–U24 minus resolved U16/U17).
- **New constructs and exact semantics** (normative details in `docs/game-ir/SEMANTICS.md` §18–§29):
  1. `scene.script_handlers` (`t02_handler` oneOf `overlap_toggle_object` | `oscillating_meter_object`) — declarative T02 records with table resource references, flag/overlap/meter/RNG/visibility parameters and evidence; replaces per-room script procedures.
  2. `t02_handlers_tick` — generic dispatch over the active scene's handlers (exact `$F84C` box, `$D7DD`-relevant visibility rules, RNG-driven handler-0 state machine and `$F328` meter add).
  3. `rng_step` — exact `$FC9E` 3-byte LFSR with explicit carries.
  4. `ambient_decor_tick` (procedure using generic ops + `rng_step`) — `$874F` `$B5` state machine.
  5. `b8c5_ambient_tick` — complete `$B88B–$BA4B` state machine (lock, star timer, RNG gate, sequence table, per-effect moves, cooldown).
  6. `audio_deferred_song_tick` — NMI `$03D0/$03CF` countdown → `music.request` event (`§EFF0`).
  7. `room_visit_reward` — `$F8E6` visited bitmap over `progress.visit_byte0..7` using `table.room_visit_group`/`table.room_visit_bit_masks`.
  8. `meter_tick` optional `decor_state_var`/`decor_state_on_increment`/`sound_target_var`; `meter_add` optional `hud_refresh_event`.
  9. `scene_transition_check` accepts `visited_flag_var: null` with `visited_flag_index: 255`; `scene_transition` first-visit fields optional (reward moved to generic `room_visit_reward`).
  10. `scene_load_save_reset.reset_queue_b` (default true; v0.10 uses false) and boundary retention in `scene_load_finalize_scroll`.
  11. `metasprite.variant_rule` + draw-time `player.draw_*` variables; `t02_object_quad` and `t02_oscillating_group` sprite sources; corrected `world_object_quad` `$89CC` visibility and `$D7DD` wrap draw.
- **Compatibility and migration.** v0.8.0 and v0.9.0 validate (0 schema/0 semantic errors) and execute unchanged (hashes 33d749…, 659185…); no breaking change, no migration needed. Loader accepts 0.8.x/0.9.x/0.10.x and rejects 0.7.0, 1.0.0, 0.11.0, 0.10.x, ""; unknown ops/handler kinds and invalid references are rejected. Normative JSON contains no host-language code.
- **Architectural rationale and boundaries.** Every new construct is used by at least one implemented scenario and backed by ROM evidence and a disassembly location. T02 and T13 remain distinct concepts: a shared deterministic RNG/event/state layer, but separate dispatch (T02 per-frame records with handler tables) and object systems (T13 slot table with pickup queue). No universal scripting VM or entity-component system was introduced; the unmodeled auxiliary Room 0x0E script stream entries are explicitly documented rather than generalized speculatively.

---

## 15.8 Runtime Implementation

| Component | Location | Phase 10 change |
|---|---|---|
| Loader / strict validation | `src/game_ir/loader/__init__.py` | Version gate 0.10; scenario schema `rom-inspector-phase10-scenario/1`; reference validation for new ops, handler records, tables, flag masks, flag-255 transitions, variant rules, new sprite sources. |
| Engine | `src/game_ir/runtime/engine.py` | `_rng_step`; `t02_handlers_tick` (both kinds); `room_visit_reward`; `audio_deferred_song_tick`; `b8c5_ambient_tick`; shared `_meter_add_core`; `meter_tick` decor/sound-target; flag-255 transition check; `scene_load_save_reset.reset_queue_b`; boundary in `scene_load_finalize_scroll`. |
| Renderer | `src/game_ir/systems/render.py` | `_d7dd_quad` wrap rules; `t02_object_quad`; `t02_oscillating_group` (head + chain); exact `$89CC` `world_object_quad` visibility; metasprite `variant_rule`; draw-time player variables. |
| Headless adapter / CLI | `src/game_ir/adapters/headless.py` (unchanged), `runtime/run_phase10.py` | Phase 10 CLI; deterministic ticks, snapshots, events, renders, validate-only. |
| Tools | `tools/game_ir/` | `extract_phase10_assets.py`, `build_phase10.py`, `build_phase10_scenario.py`, `capture_phase10.lua.tmpl`, `run_phase10_reference_capture.py`, `verify_phase10.py`. |

- **Handler execution:** `t02_dispatch` calls `t02_handlers_tick` in declaration order on every normal tick; states `$04E5–$04EE`, flags and `$03D3` are updated exactly as the original, events `t02.object_triggered` emitted deterministically.
- **Object execution:** `world_objects_tick` (v0.9 semantics) generalized across 5 Room 0x0E objects and the Room 0 key; active state persistent; draw-before-pickup event; pickup SFX 12 and queue insertion exact.
- **Collision and movement:** Room 0x0E collision exercised through the existing `collision_pixel`/`player_update` with `$scene.collision`; slope/climb/descent, jumps, wall stop and right-edge stops match the original in all mapped fields; no `collision.out_of_range` events.
- **Multi-scene lifecycle:** `nmi_tick` runs on every tick including the 14 loading ticks; loading ticks only execute `scene_load_step`; T13 active flags, flag bytes, visited bitmap, queue B, RNG and ambient state persist; animation, fine scroll, spawn and queue A reset per load; `scene_ready` semantics corrected (never cleared by return, matching `$074B`).
- **Determinism and independence:** fixed 60 Hz tick, integer-only semantics, no wall clock/randomness; runtime loads only Game IR JSON + extracted assets; verified in an isolated temporary tree with `PYTHONPATH` unset and no ROM/emulator/tools (QG-04); 3 isolated runs produced identical final hash `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`, identical per-tick hashes, events, and 93 rendered PNGs.

---

## 15.9 Assets and Provenance

- Manifest: `output/semantic-model-v2/phase-10/vertical_slice/resource_manifest.json`, schema `rom-inspector-phase10-resource-manifest/1`, SHA-256 `5ba1a02e44fcc30a9b1f2943dff1755ec1eb5de161c6b25d91093fd422bb587a`, **44 resources / 44 files**, `capture_bytes_used_as_reconstruction_input: false`.
- **Reused (33, byte-identical to Phase 9):** Room 0 resources (20), Room 0x0E CHR/tilemaps/palettes/metadata (10), SFX 12/15 (2), and Phase 9 audio/music descriptors as listed in the manifest.
- **New Phase 10 resources (11):**

| Resource | Bank / CPU | File offset | Bytes | SHA-256 | Completeness |
|---|---|---|---:|---|---|
| `table.t02_handler0_oscillating` (57×4) | 1 `$8AB3` | 0x4AC3 | 228 | `0fda0d2afd8a31e1df1a7a3abf1e2923570ca710c32184637b47ec9254433bca` | complete |
| `table.t02_handler2_toggle` (40×3) | 1 `$8BA0` | 0x4BB0 | 120 | `40139c72bfe4980dc8ff96d849979025b9bc37696a022e42094672d9e3251502` | complete |
| `table.t02_handler3_toggle` (12×3) | 1 `$8C18` | 0x4C28 | 36 | `f3c7495e7309d12df7cdb35c8e2403c60f5a0d95f4256214f06c74321ec8510e` | complete for params 0–11 |
| `table.song_request_by_room` (50) | 0 `$899A` | 0x09BA | 50 | `8c72e6aa2cc85b3cce33c06beb56e604e57f6980564f7aea67fd6eb840a0f0e0` | complete rooms 0–49 |
| `table.room_visit_group` (256) | 15 `$C200` | 0x3C210 | 256 | `bea5aebe2536064e80929aa95d572b49ee1b555610d76f7c80646020db95bee0` | complete |
| `table.room_visit_bit_masks` (8) | 15 `$F918` | 0x3F928 | 8 | `774f7849fb4cff62f4ca16a3df93d024d0c7b8446ae494525fe65e30f8aa4f27` | complete |
| `table.b8c5_effects` (51×2) | 0 `$B7EA` | 0x380A | 102 | `c2030351d2f1937e697f5c1daa070f7bdc930229abbc4e938a7079e48eed3fc2` | complete |
| `table.b8c5_moves` (32) | 0 `$B84F` | 0x386F | 32 | `4ad3f8a2f63a0a19e9980c452b77e42f27c7254e9ee3a20109ad2261492a2c10` | complete |
| `metadata.room0e_t02_handlers` | 1 `$86CE/$8AB3/$8BA0/$8C18` | 0x46DE | 7,063 (json) | `c1b953fb1972c897478245517dd117377e9be9c9be008c0b94af0f3bb805239b` | complete |
| `metadata.room0e_t13_objects` | 15 `$F599` | 0x3F5A9 | 4,427 (json) | `8e0202f5c9bd42023e420ed7c6f218f6b40d26fe198dfdd923b554988d1fc650` | complete |
| `metadata.room0_load` | 1 `$9FC6` | 0x5FD6 | 1,266 (json) | `afc45c875a7af6938742403d20622deab8a025db9101ae1efcf4a59d0e22e121` | complete |

- Extraction: `tools/game_ir/extract_assets.py` → `extract_phase9_assets.py` → `extract_phase10_assets.py` with one `--out-root`. Re-extraction into a clean temporary directory reproduced the identical manifest (SHA-256 `5ba1a02e…`) and all 44 files byte-for-byte (QG-09). Evidence references per record are in the manifest and `evidence/evidence_index.json`.

---

## 15.10 Differential Verification

Authoritative machine results: `output/semantic-model-v2/phase-10/verification/comparison_results.json` (SHA-256 `fd5aca97c177c2d836cebcb53403b04a99860155062428371ca54507d64db3ab`). Human summary: `verification/DIFFERENTIAL_VERIFICATION_REPORT.md` (SHA-256 `cafd56e3da538650378b6e10d9f6b97e732d9cdf23a969a0d1e96022bad5fff3`).

| Area | Coverage | Mismatches | Classification |
|---|---:|---:|---|
| Reference repeatability | 2,900 state rows + 16,334 events, 2 independent processes | 0 | Byte-identical states and events. |
| State fields | **106 mapped fields × 2,002 ticks = 212,212 checks** | 8 | 8 classified `TIMING_DIFFERENCE` (P10-DIFF-01/02). All other 212,204 exact. |
| T13 active flags | 6 records × 2,002 ticks = **12,012 checks** | 0 | Exact vs compact `$05CD+5*rec+3 != 0`. |
| **State total** | **224,224 checks, 2,002 ticks** | **0 mandatory** | 8 classified timing differences only. |
| SFX events | 42 ref vs 42 runtime (ids 9×16, 12×4, 15×2, 19×20) | 0 | Exact ticks/ids. |
| Score changes | 10 decoded-score transitions (576+2, 672+10, 814–817 +2×4, 1506–1509 +2×4) | 0 | Exact; D3F4 carry calls handled via decoded-score deltas. |
| T13 pickups | 3 ref `$F2B0` vs 3 runtime (ticks 332, 1094, 1322; objects 4,8,5; records 9,60,11) | 0 | Exact ticks, object indices, record indices (cross-checked against queue B0 state). |
| T02 overlaps | 2 ref `$917A` vs 2 runtime (ticks 774 entry 60 handler 3 param 8; 1465 entry 59 handler 2 param 8) | 0 | Exact; flags and pickup state exact. |
| Scene transitions | 2 ref `$A59B` vs 2 runtime (tick 672 room 14 spawn 720; tick 1802 room 0 spawn 430) | 0 | Exact; rejected transition check at tick 576 matches. |
| Item use | 1 ref (`$8BC0/$8C80/$9754` tick 576) vs 1 runtime | 0 | Exact. |
| Deferred music | 2 ref `$EFF0` vs 2 runtime (tick 792 song 8 res null; tick 1922 song 11 `audio.music_song_11`) + initial tick0 song 11 | 0 | Exact. Corrects Phase 9 P9-DIFF-06 attribution. |
| Runtime unresolved events | 0 | 0 | — |
| Semantic OAM | 38 checkpoints; **86 present blocks + 276 absence checks** | 0 | Exact after normalizing priority bit 5 (P10-DIFF-13). Includes player (idle composite, `$B5>=4` +5 alternate frames, draw-time override at B-press tick), T02 quads (incl. draw-before-overlap at ticks 774/1465 and wrap draw), T13 quads (incl. wrap entry), handler-0 head+chain. |
| CHR-RAM | 20 graphics checkpoints | 5 classified | At frames 1575/2710 load streaming, and 2718/2750/2900 post-return persistence (29 tiles/376 bytes: `$AE`, `$DF–$FA`) — PRESENTATION_DIFFERENCE. All Room 0 initial, Room 0x0E stable checkpoints and Room 0 before-load checkpoints match exactly. |
| Background tiles / attributes | 15,360 tiles + 15,360 attribute palette entries | 114 / 60 classified | 18 tiles + 12 attributes = `$9754` door overlay at frame 1570 and persistent open door after return (frames 2710/2718/2750/2900); 24 tiles = 1-column streaming lag at frame 2136; all other tiles/entries exact. |
| HUD rows 25–27 | 1,920 tiles | 9 classified | 3 tiles score display-refresh lag (frames 1475, 1575, 2405); 6 tiles dynamic meter bar (frame 2221). HUD attributes 160/160 exact; row 24 excluded presentation (388 mismatches). |
| Background/sprite palettes | 320 bg entries + used sprite bytes | 32 bg classified | Background palette streaming during loads (frames 1575, 2710); Room 0 unused sprite palettes 2–3 (used 0–1 exact; all Room 0x0E sprite palette bytes exact). |
| Final state | 13 fields | 0 | Exact: room 0, world X 430, screen (204,176), score 28, `$0774=FF`, `$077B=E7`, `$0713=40`, `$074B=1`, scroll left 224 / map 15 / ring 32 / fine 0, meter `[0,0,0]`. |
| Runtime determinism | 3 isolated runs + verifier rerun | 0 | Identical hashes/events/renders. |

**Final runtime state SHA-256:** `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`.

### Classified differences (complete, with IDs)

| ID | Classification | Detail |
|---|---|---|
| P10-DIFF-01 | TIMING_DIFFERENCE | `scroll.map_col` at the 3 streaming ticks of each load (673–675: 15 vs 20/22/25; 1803–1805: 26 vs 9/12/14); exact from step 4 (26 and 15). |
| P10-DIFF-02 | TIMING_DIFFERENCE | Return transition tick 1802: reference `$03D1/$03D2 = 0/1` (mid-frame `$F883/$868F` scan); IR keeps prior values until load step 1 (0/2) at tick 1803. |
| P10-DIFF-03 | PRESENTATION_DIFFERENCE | `$9754` door-opening overlay (18 tiles + 12 attributes, rows 16–21/cols 24–26) not rendered at frame 1570, and the opened-door nametable persists through Room 0 re-entry (frames 2710/2718/2750/2900). |
| P10-DIFF-04 | TIMING_DIFFERENCE | HUD score display-refresh lag (1 tile at frames 1475, 1575, 2405); HUD digits drawn live from semantic score. |
| P10-DIFF-05 | PRESENTATION_DIFFERENCE | Dynamic HUD energy-meter bar (6 tiles rows 1–3/cols 14,17 at frame 2221) from `$F2CD/$F328` VRAM side effects not rendered. |
| P10-DIFF-06 | TIMING_DIFFERENCE | Leftmost streamed background column lags one column (24 tiles) at frame 2136 while scrolling. |
| P10-DIFF-07 | PRESENTATION_DIFFERENCE | CHR-RAM and background palette streaming during blocking loads applied atomically (frame 1575: 3,946 CHR bytes + 1 palette entry; frame 2710: 2,352 CHR bytes + 1 palette entry). |
| P10-DIFF-08 | PRESENTATION_DIFFERENCE | Post-return CHR-RAM persistence: tiles `$DF–$FA` hold T13/HUD slot tiles copied by `$888D` from persisted queue B (B2=11, B3=60) and Room 0x0E object tiles; one residual tile `$AE` (376 bytes across 29 tiles). |
| P10-DIFF-09 | PRESENTATION_DIFFERENCE | HUD top-border row 24 (`$D2` marker row) is dynamic after scrolling (388 tile mismatches across 20 checkpoints); HUD content rows 25–27 and attributes are compared instead. |
| P10-DIFF-10 | PRESENTATION_DIFFERENCE | Room 0 unused sprite palettes 2–3 change via original runtime effects (Phase 9 P9-DIFF-05). |
| P10-DIFF-11 | TIMING_DIFFERENCE | Transition ticks (frames 1571, 2701) excluded from OAM/graphics checkpoints: original renders the previous room's frame on the transition frame (render pass runs after the blocking load returns); all mapped state at those ticks matches. |
| P10-DIFF-12 | AUDIO_SYNTHESIS_LIMITATION | APU waveforms not synthesized; SFX 9/12/15/19 and music requests 8/11 verified as exact request events (SFX 19 event-only, no descriptor). |
| P10-DIFF-13 | PRESENTATION_DIFFERENCE | OAM attribute bit 5 (behind-background priority from `$B8A3`/`$F4B8`) normalized out; ambient B8C5 and `$87E4` decorative OAM groups excluded (their state `$0581–$058A` is verified). |

No `RECONSTRUCTION_ERROR`, `RUNTIME_ERROR`, `UNMODELED_HANDLER`, `UNMODELED_OBJECT` or `UNKNOWN_ORIGINAL_BEHAVIOR` difference remains in the mapped verification scope.

---

## 15.11 Regression Results

- **Phase 8:** `python runtime/run_vertical_slice.py --headless` → 250 ticks, final hash `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140` (unchanged); v0.8.0 IR untouched; all Phase 8 tests pass.
- **Phase 9:** `python runtime/run_phase9.py --headless` → 850 ticks, final hash `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358` (unchanged); v0.9.0 IR, manifest, captures and report untouched; all Phase 9 tests pass.
- **Phase 10:** 2,001 ticks, final hash `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`; deterministic across runs; all mandatory differential checks pass.
- **Cross-scenario tests:** v0.8/v0.9/v0.10 documents all load, validate and execute under the updated runtime; v0.10 IR uses the same `player_update`/`sync_screen`/collision ops across two rooms. Synthetic edge tests cover RNG vectors, T02 handler kinds, T13 pickups, visit reward, deferred song + loading tick, B8C5 state machine, flag-255 transition bounds, queue B persistence, draw-time capture and determinism.
- **Full suite:** **364 passed, 0 failed, 0 skipped** (332 baseline + 32 Phase 10: 7 schema, 12 runtime, 5 differential, 3 extraction, 5 preservation).

---

## 15.12 Quality Gate Matrix

| Gate | Status | Command / test | Numerical result | Evidence |
|---|---|---|---|---|
| **QG-01 Repository integrity** | **PASS** | `run_quality_gates.py`; `test_phase10_preservation.py` | 2,017 baseline files: 2,009 unchanged, 8 expected shared modifications, 0 unexpected, 0 missing; 1,008/1,008 Phase 5–9 artifacts unchanged; ROM SHA-256 unchanged; 13 new files outside Phase 10 dirs. | `preservation_baseline.sha256.json`, `preservation_verification.json`, `quality-gates/qg01_repository_integrity.log` |
| **QG-02 Baseline regression** | **PASS** | `run_vertical_slice.py --headless`; `run_phase9.py --headless` | Phase 8 hash `33d749…8140`; Phase 9 hash `659185…c358`; both exit 0. | `quality-gates/qg02_baseline_regression.log`, `qg02_phase8_runtime.out.json` |
| **QG-03 Game IR schema/versioning** | **PASS** | `validate_game_ir`/`validate_semantic_references`; `test_phase10_schema.py` | v0.10 0/0; v0.09 0/0; v0.08 0/0; schema copies identical `707274e9…`; unknown op/kind, bad flag mask, bad object var, bad target room, bad version rejected. | `quality-gates/qg03_ir_schema_validation.log/.json` |
| **QG-04 Runtime independence** | **PASS** | Isolated temp tree (`src/game_ir`, `runtime/run_phase10.py`, slice IR/scenario/assets; `PYTHONPATH` unset) ×3 | 3/3 exit 0; no ROM/emulator/tools in tree; final hash `fa37b317…840f37` all runs. | `quality-gates/qg04_runtime_independence.json`, `qg04_qg05_isolated.log` |
| **QG-05 Determinism** | **PASS** | 3 isolated runs; verifier rerun; 2 reference captures | Identical final hash, per-tick hashes, events, 93 rendered PNG hashes; reference states/events byte-identical. | `quality-gates/qg05_determinism.json` |
| **QG-06 T02 correctness** | **PASS** | `t02_coverage_matrix.json`; `test_phase10_runtime.py`; comparison results | 11 entries (2 Room 0, 9 Room 0x0E): 11 static, 11 dispatched, 4 effect observed + differential, 11 reconstructed, 11 differentially verified, 7 off-screen/unreachable (state verified); 0 unresolved. | `evidence/t02_coverage_matrix.json`, `quality-gates/qg06_t02_correctness.json` |
| **QG-07 T13 correctness** | **PASS** | `t13_coverage_matrix.json`; `test_phase10_runtime.py`; comparison results | 6 records: 6 static/reconstructed/differentially verified, 3 effect-observed pickups (9,11,60), 3 off-screen state-verified; 12,012 active-flag checks 0 mismatch; 0 unresolved. | `evidence/t13_coverage_matrix.json`, `quality-gates/qg07_t13_correctness.json` |
| **QG-08 Collision & multi-scene** | **PASS** | comparison results; runtime tests | Room 0x0E walking, slope climb/descent, jumps, wall stop all field-exact (224,224 checks, 0 mandatory); 2 transitions, 2 × 14-tick loads, final state exact. | `quality-gates/qg08_collision_multiscene.json`, `verification/comparison_results.json` |
| **QG-09 Resource provenance** | **PASS** | 3-tool clean re-extraction; `test_phase10_extraction.py` | 44 resources/44 files; manifest + files byte-identical on re-extraction (`5ba1a02e…`); every record has source/hash/evidence; `capture_bytes_used=false`. | `quality-gates/qg07_resource_provenance.json/.log` |
| **QG-10 Differential verification** | **PASS** | `PYTHONPATH=src python tools/game_ir/verify_phase10.py` | Exit 0; 224,224 state checks, 0 mandatory, 8 classified timing; events exact; OAM 86 present + 276 absent exact; graphics 20 checkpoints classified-only; final exact. | `verification/comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`, `quality-gates/qg06_differential_verification.log` |
| **QG-11 Full test suite** | **PASS** | `python -m pytest -p no:cacheprovider --override-ini addopts= -q` | 332 baseline + 32 new = **364 passed, 0 failed, 0 skipped**. | `test_results.phase10.json`, `test_run.log`, `quality-gates/pytest_results.xml` |
| **QG-12 Documentation consistency** | **PASS** | `run_quality_gates.py` doc checks | Schema contains all v0.10 constructs and version pattern; design/semantics/resource docs updated; minimal example validates; excerpt parseable; manifest paths exist; IR tables in manifest; historical reports/IR unchanged; this report exists. | `quality-gates/qg09_docs_consistency.log` |
| **QG-13 Reproducibility** | **PASS** | 7 exact commands (validate, Phase 8, Phase 9, Phase 10, verify, extraction test, full suite) | All exit 0 with expected hashes. | `quality-gates/qg10_reproducibility_commands.log` |

**Exceptions:** QG-12 initially failed on an over-strict self-test token (`room0_slice_excerpt` is an illustrative excerpt, not a standalone document) and a regex-escaped version-pattern string; the check script was corrected to parse the excerpt as an excerpt and match the schema pattern text, then re-evaluated PASS with all substantive checks unchanged. No gate is FAIL or PARTIAL.

---

## 15.13 Preservation Report

- **Protected baseline:** 2,017 files (`preservation_baseline.sha256.json`, `ba2936af…`), including 1,008 Phase 5–9 output artifacts.
- **Unchanged:** 2,009 / 2,017.
- **Expected shared modifications (8):** `docs/game-ir/game-ir.schema.json`, `docs/game-ir/GAME_IR_DESIGN.md`, `docs/game-ir/SEMANTICS.md`, `docs/game-ir/RESOURCE_FORMATS.md`, `src/game_ir/loader/__init__.py`, `src/game_ir/runtime/engine.py`, `src/game_ir/schema/game-ir.schema.json`, `src/game_ir/systems/render.py`. All are shared Phase 8 IR infrastructure/docs extended additively for v0.10.
- **Unexpected modifications:** 0. **Missing:** 0.
- **Protected Phase 5–9 output artifacts changed:** 0 / 1,008 (all Phase 5–9 reports, captures, semantic models, CHR reconstructions, Game IRs, manifests, verification and quality-gate artifacts unchanged).
- **New files outside Phase 10 dirs (13):** `runtime/run_phase10.py`; `tools/game_ir/{build_phase10.py,build_phase10_scenario.py,capture_phase10.lua.tmpl,extract_phase10_assets.py,run_phase10_reference_capture.py,verify_phase10.py}`; `tests/game_ir/{phase10_fixtures.py,test_phase10_schema.py,test_phase10_runtime.py,test_phase10_differential.py,test_phase10_extraction.py,test_phase10_preservation.py}`.
- **ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged).
- **Evidence:** `preservation_verification.json` (SHA-256 `2ba74e5ec29d389b196a91a06414e0ba7cf35692304946093133bcc1becd0a79`), `quality-gates/qg01_repository_integrity.log`.
- **Historical Phase 9 report correction (recorded, not rewritten):** Phase 9 P9-DIFF-06/U16 attributed the tick-792 song-8 request to an unmodeled T02 handler. Phase 10 establishes it is the NMI deferred song request set at room enter (`$845E/$84D7-$84E6`, `$D4F6-$D508`). The Phase 9 report and capture are unchanged.

---

## 15.14 Limitations and Unresolved Questions

Explicit epistemic distinctions:

- **Confirmed (exact state/events/OAM/final-state matches, 0 mandatory mismatches):** Room 0x0E walking/collision/slope/jump; T02 entries 54, 59, 60 handlers and entries 55–58/61–62 dispatch + state; T13 records 9, 11, 60 pickup/persistence and records 7/26/52 active state; RNG and B8C5 ambient state (`$0581–$058A`, 369 RNG calls); NMI meter/song clocks (42 SFX, 2 music requests); return transition record 8 and Room 0 re-entry; visit bitmap.
- **Derived:** The handler-0 movement/rendering semantics for the four off-screen objects (identical code to entry 54; state fields `$04E7–$04EE` exact); T13 record 7/26/52 rendering (same `$D7DD` path as records 11/60); the Room-0 HUD/meter presentation deltas are derived from captured nametable snapshots.
- **Inferred:** None promoted to confirmed.
- **Unknown / not reached / not implemented:**
  1. T02 entries 55–58 and 61–62 and T13 records 7/26/52 are off-screen in the selected scenario — their interaction/rendering effects are NOT_REACHABLE_IN_SELECTED_SCENARIO.
  2. Room 0x0E auxiliary script stream entries `$F4E1` ×4 (`$87E4` two-sprite meter +2 objects at (486,120)/(946,88)/(1222,24)/(2022,56)), `$9390` (ambient overlap cooldown `$058A=$1C` + SFX 6; verified never triggered), `$AE0B` (meter effect near world X 1300) and `$F4B8` (bank-8 OAM priority pass / text VM) are not modeled (U19); `$B88B` sprite drawing is presentation-only (U20).
  3. T13 item-use jump table `$8C3D` / `$8BC0` path not modeled and not reached (U21); handler-3 params ≥ 12 not extracted (U22).
  4. APU waveform synthesis not reconstructed; SFX 19 event-only (U05/U18/P10-DIFF-12).
  5. Presentation/timing differences P10-DIFF-01..11, 13 remain classified: load streaming map_col, return scan indices, `$9754` door overlay and persistent open door, HUD score lag, HUD meter bar, one-column background lag at frame 2136, atomic CHR/palette streaming during loads, CHR-RAM persistence after return (U23), HUD row 24, Room 0 unused sprite palettes, transition-tick render exclusion, OAM priority bit/ambient sprites (U24).
  6. Alternative rooms/T02 handler 1,4–12 and other T13 item-use tables remain out of scope; no universal script VM/ECS was introduced.

---

## 15.15 Recommended Next Phase

**Phase 11 — Reachability, room-graph expansion and audio promotion.** Based on actual Phase 10 findings:

1. **Extend natural-input exploration past the gap:** reach the right-side Room 0x0E objects (handler-0 params 26–29, T13 records 7/26/52, handlers 2/3 param 9) or another Room 0x0E exit, exercising the remaining off-screen T02/T13 entries and the exit list/special-room paths.
2. **Model the auxiliary room script stream as data:** represent the `$A790`-style 3-byte stream entries (`$87E4`, `$9390`, `$AE0B`, `$F4B8`) with a generic room-script list so presentation/handler scripts stop being per-room exceptions (the `$87E4` meter +2 objects and `$9390` cooldown/SFX 6 are concrete next targets).
3. **Abstract the player draw snapshot / T13 CHR persistence:** decide whether to model the dynamic CHR-RAM T13 slot contents and the `$F2CD` HUD/meter VRAM updates as semantic presentation state, removing P10-DIFF-05/08 and the HUD meter part of the OAM/presentation exclusions.
4. **Audio promotion:** reconstruct APU event/music-stream behavior starting with songs 8/11 and SFX 9/12/15/19, preserving the exact event contract.
5. **Keep v0.8/v0.9/v0.10 regression gates green** and continue additive versioned IR evolution (v0.11.0).

---

## 15.16 Reproduction Guide

Prerequisites: Python 3.13+ with `jsonschema`, `pytest` (Pillow optional for PNG rendering); MesenCE 2.2.1 at `../mesence-recon/dist/mesen-nightly/Mesen.exe` only for re-capturing.

```powershell
# 1. Validate Game IR v0.10 (and resources)
python runtime/run_phase10.py --headless --validate-only

# 2. Phase 8 regression (expect 250 ticks, hash 33d749...8140)
python runtime/run_vertical_slice.py --headless

# 3. Phase 9 regression (expect 850 ticks, hash 659185...c358)
python runtime/run_phase9.py --headless

# 4. Phase 10 scenario (expect 2001 ticks, hash fa37b317...840f37)
python runtime/run_phase10.py --headless
python runtime/run_phase10.py --headless --render-dir output/semantic-model-v2/phase-10/vertical_slice/renders

# 5. Differential verification against the shipped natural-input capture
$env:PYTHONPATH="src"; python tools/game_ir/verify_phase10.py

# 6. Full test suite (expect 364 passed)
python -m pytest -p no:cacheprovider --override-ini addopts= -q

# 7. Resource provenance (clean re-extraction)
$tmp = Join-Path $env:TEMP "p10_extract"
python tools/game_ir/extract_assets.py --out-root $tmp
python tools/game_ir/extract_phase9_assets.py --out-root $tmp
python tools/game_ir/extract_phase10_assets.py --out-root $tmp
# compare $tmp/resource_manifest.json with vertical_slice/resource_manifest.json (byte-identical)

# Optional: rebuild Game IR v0.10 / scenario deterministically
python tools/game_ir/build_phase10.py
python tools/game_ir/build_phase10_scenario.py

# Optional: re-capture the natural-input reference (two runs, repeatable)
python tools/game_ir/run_phase10_reference_capture.py --timeout 240

# Optional: re-run all quality gates (~4 min, rewrites quality-gates/*)
python output/semantic-model-v2/phase-10/work/run_quality_gates.py
```

Isolated independence check (QG-04): copy only `src/game_ir`, `runtime/run_phase10.py`, and `slice/{game_ir.json,scenario.json,assets}` into a clean temp directory, unset `PYTHONPATH`, and run `python runtime/run_phase10.py --game-ir slice/game_ir.json --scenario slice/scenario.json --headless`. Expected `final_state_sha256`: `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37`.

Key artifact hashes: Game IR `954a440d…7868df57`; scenario `0696ae57…6c5145`; resource manifest `5ba1a02e…422bb587a`; schema `707274e9…9579cf`; comparison results `fd5aca97…64db3ab`; differential report `cafd56e3…d5fff3`; reference manifest `150ffc7d…69a54a3`; preservation verification `2ba74e5e…cd0a79`; quality gate summary `6ec1529c…e8ca`.

---

## 15.17 Final Acceptance Statement

**Phase 10 is complete and accepted as PASS.** All 23 acceptance criteria are met with executed evidence; none is FAIL or PARTIAL.

| Criterion | Status | Basis |
|---|---|---|
| AC-01 Phase 8/9 baselines reproduced | **PASS** | Preflight; 332 baseline tests; Phase 8 `33d749…`, Phase 9 `659185…` (QG-02). |
| AC-02 Room 0x0E gameplay investigated with natural input | **PASS** | Natural-input probes and 2,001-tick capture (no injection). |
| AC-03 Reproducible reference capture | **PASS** | 561 artifacts; two processes byte-identical states/events; manifest `150ffc7d…`. |
| AC-04 Meaningful Room 0x0E scenario reconstructed | **PASS** | Walking/jumps/slopes, 2 T02 overlaps, 2 T13 pickups, handler-0 meter, return transition + Room 0 re-entry. |
| AC-05 Actual Room 0x0E collision investigated/verified | **PASS** | All player/scroll fields exact across 2,002 ticks (0 mandatory); tests + QG-08. |
| AC-06 T02 structure and execution semantics investigated | **PASS** | Dispatch `$8650/$F883`, tables `$8AB3/$8BA0/$8C18`, handlers `$919E/$9365/$93CA`, visited bits `$C200/$F918/$077B`. |
| AC-07 T02 behavior reconstructed and verified | **PASS** | Entry 54 (+meter), 59, 60 dynamically observed + differentially verified; all 9 Room 0x0E entries + 2 Room 0 entries reconstructed; off-screen entries reported NOT_REACHABLE. |
| AC-08 T13 structure and object semantics investigated | **PASS** | Table/slot/CHR/pickup/persistence analysis; 5 Room 0x0E records + Room 0 key. |
| AC-09 T13 behavior reconstructed and verified | **PASS** | Records 9/11/60 pickups exact; 7/26/52 active state exact; persistence verified across return. |
| AC-10 New IR capabilities justified by actual behavior | **PASS** | Every construct backed by disassembly and used by the scenario (§15.7). |
| AC-11 Game IR language-independent | **PASS** | Strict JSON schema; no host code; test scans (QG-03/QG-12). |
| AC-12 v0.8.0/v0.9.0 documents remain executable | **PASS** | 0/0 validation; unchanged hashes 33d749…/659185…. |
| AC-13 Runtime executes without ROM/emulator | **PASS** | Isolated temp run 3/3 (QG-04). |
| AC-14 New resources complete provenance/hashes | **PASS** | 44 resources; clean re-extraction byte-identical (QG-09). |
| AC-15 New scenario deterministic | **PASS** | 3 isolated runs identical hashes/events/93 PNGs (QG-05). |
| AC-16 Differential verification executed | **PASS** | 224,224 state checks + events/OAM/graphics/final state (QG-10). |
| AC-17 Errors fixed or reported unresolved | **PASS** | All mandatory errors fixed (return transition scene placement, meter SFX target/B5, queue B reset, load boundary, draw-time player state, duplicate sprite ids, T13 visibility, ring-offset formula); remaining differences classified P10-DIFF-01..13. |
| AC-18 Phase 8/9 regression pass | **PASS** | Unchanged hashes and full baseline tests. |
| AC-19 Full test suite passes | **PASS** | 364 passed, 0 failed, 0 skipped. |
| AC-20 All 13 quality gates executed/reported | **PASS** | QG-01..QG-13 all PASS with commands/evidence. |
| AC-21 Protected Phase 5–9 artifacts unchanged | **PASS** | 1,008/1,008 unchanged; only 8 documented shared files modified. |
| AC-22 Authoritative report at required path | **PASS** | This document. |
| AC-23 Report complete and self-contained | **PASS** | All evidence, results, limitations and reproduction commands consolidated here. |

The result is suitable as the foundation for Phase 11, provided the explicitly documented off-screen-object, auxiliary-script, audio and presentation limitations remain open items.

---

*Authoritative machine-readable evidence: `output/semantic-model-v2/phase-10/verification/comparison_results.json`, `verification/DIFFERENTIAL_VERIFICATION_REPORT.md`, `vertical_slice/{game_ir.json,scenario.json,resource_manifest.json}`, `evidence/{evidence_index.json,t02_coverage_matrix.json,t13_coverage_matrix.json}`, `preservation_verification.json`, `test_results.phase10.json` and `quality-gates/`. If this narrative conflicts with machine artifacts, resolve in favour of the machine artifacts.*
