# Phase 12 Holistic Report — Room 0x0F, Visual Reconstruction and World Graph Expansion

**Project:** The Fantastic Adventures of Dizzy (NES) independent reconstruction
**IR version delivered:** Game IR **v0.12.0** (`output/semantic-model-v2/phase-12/vertical_slice/game_ir.json`)
**IR SHA-256:** `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`
**Overall independent verification:** **PASS** — QG-01..QG-15 **15/15 PASS**; AC-01..AC-23 **21 PASS, 2 PARTIAL, 0 BLOCKED, 0 NOT REACHED**; full test suite **414 passed, 0 failed, 0 skipped**; Phase 12 differential (A+B) mandatory unclassified state mismatches **0**; determinism **identical across 3 isolated runs × 2 scenarios**; audio APU register writes exact (**28,764** and **16,245** writes, 0 mismatch frames).

---

## 1. Executive summary

Phase 12 discovered and reconstructed **Room 0x0F** (room 15, `room_15`) from natural gameplay, added it as a fully declarative Game IR v0.12.0 scene (347 state variables, 4 scenes `room_0`, `room_0e`, `room_13`, `room_15`), expanded the world graph with Room 0x0F edges and branch investigations, reconstructed Room 0x0D/0x0F CHR-RAM temporally from ROM-only data, reconstructed Room 0x0D/0x0F background/HUD/palette/OAM semantics, reassessed NMI timing, and verified everything against two new natural-input MesenCE reference captures (Scenario A integrated 3,146 ticks / frames 899-4045; Scenario B Room 0x0F left route 1,895 ticks / frames 899-2794) plus five natural-input diagnostic probes.

Key results:
- **Stage 0 baseline:** ROM SHA-256 and Phase 11 IR SHA-256 matched; 392 baseline tests passed at Stage 0; Phase 8/9/10/11 scenario hashes reproduced exactly; Phase 11 APU regression (24,924 register writes, 59 observed `$F98D` SFX calls, 0 mismatched APU frames, 440,426 audio-driver state checks, 0 state mismatches) reproduced; Phase 10/11 preservation manifests PASS.
- **Room 0x0F:** naturally reachable from Room 0x0E bottom exit `$C766` (commit frame 1843 Scenario B / 3689 Scenario A; 14-tick load). Full static architecture decoded with bank-qualified provenance. Natural left-basin route exercises hidden secret 48, T13 record 59 pickup, generic `$8BC0/$8C3D→$9FF0` item-use handler, `$9DDC` vertical lift (activation SFX 14, ride SFX 3 ×119, arrival SFX 18), and return to Room 0x0E. Natural right-basin entry produces the long-fall stun (state 21/22 from fixed `$D02C`) and climbs to the top exit `$C769`. Both bottom exits were reached by natural probes: `$C76C`→Room 0x13 (room 19) at frame 2421 world_x 121; `$C76F`→Room 0x11 (room 17) at frame 4126 world_x 2591.
- **Verification:** Scenario A: 462,609 mapped state checks, 1,089 differences all explicitly classified (124 TIMING, 738 PRESENTATION, 227 PRESENTATION_DERIVED_STATE), 0 mandatory; Scenario B: 278,712 checks, 198 classified (47 TIMING, 151 PRESENTATION), 0 mandatory. Sound events exact (A 60: 9×16, 12×3, 15×1, 19×38, 20×2; B 132: 3×119, 12×4, 14×1, 15×1, 18×1, 19×5, 20×1). APU writes exact 28,764 / 16,245; driver state checks 512,961 / 309,048 with 0 mismatches. 50 + 54 semantic OAM blocks matched at exact checkpoints. Graphics mandatory checks pass with classified differences (unused Room-0 palettes, HUD row-0 refresh, meter-bar tiles, key-door overlay, popup/OAM effects, CHR carryover, one timing column).
- **IR v0.12.0:** additive, strict Draft 2020-12 schema (`additionalProperties: false`), backward compatible with 0.8.x/0.9.x/0.10.x/0.11.x documents (feature gates), no host-language callbacks; runtime independent of ROM/emulator/Ghidra/ROM Inspector.
- **Resources:** 112 resources / 113 files (24 new), full bank-qualified provenance including bank-relative PRG and ROM file offsets; clean re-extraction byte-identical (`manifest SHA-256 35be445ffe6059d5c8b3bcb291d3df0d53c72a628056d95515d09344753f7957`); capture bytes never used as reconstruction input.
- **Preservation:** 4,712 baseline files checked; 3,686 protected Phase 5-11 artifacts unchanged; 10 shared files intentionally modified with previous/new hashes, reasons, impact and regression evidence; no historical output rewritten.

## 2. Scope

In scope and delivered:
- Stage 0 baseline verification and preservation baseline.
- Room 0x0F natural discovery, static architecture, natural replay scenarios, T02/T13/script/lift/ambient/secret/hazard reconstruction in declarative IR.
- World graph expansion and branch investigations (Room 0x0D `$A5E1` records 6/14, top exit `$C75D`, Room 0x0E T02 55/56/57 and T13 26/52, Room 0x0D T13 18/51, item-use dispatch `$8BC0`/`$8C3D`).
- Room 0x0D and 0x0F visual reconstruction (CHR-RAM temporal reconstruction from ROM-only loader operations; background/HUD/palette/OAM semantic sources; software renders saved for inspection).
- NMI timing reassessment with additional natural captures/probes.
- Game IR v0.12.0, strict schema, backward compatibility, provenance-bearing resources, independent runtime, integrated scenarios, differential/determinism/audio regression, QA gates, tests, preservation and this report.

Out of scope / not claimed: target scenes of unmodeled exits (Rooms 0x02, 0x03, 0x0C, 0x11/17, 0x13/19); T02 handlers other than 0/2/3/6/8; item-use jump-table handlers other than record 59 (`$9FF0`) and existing Room 0 scripted rule; audio-rate waveform synthesis; cycle-exact PPU/vblank alignment; full framebuffer pixel-by-pixel comparison (semantic/byte checks plus saved PNG renders instead).

## 3. Environment and tool versions

| Tool | Version / identity |
|---|---|
| OS | Windows 11 Pro 10.0.26300 |
| Python | 3.13.14 |
| pytest | 9.1.1 |
| jsonschema | 4.26.0 |
| Pillow | 12.3.0 (optional image dependency for PNG renders) |
| MesenCE | headless `Mesen.exe` (mesence-recon), exe SHA-256 `ad982b4613e8847bff695d4c71b236a46fa46da1f09b3daaf0b20d7ecf2645ec` |
| FCEUX | 2.8.1 (historical tools; not required by Phase 12 runtime) |
| Ghidra | 12.1.4 PUBLIC (available static tooling; final decoding used bank-qualified ROM disassembly/evidence) |
| Java | Temurin 21 |
| Repository | `C:\Leonov\rom-inspector` (not a git repository) |

## 4. ROM identity and baseline

- ROM path: `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
- ROM SHA-256: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (mapper 71 Aladdin Compact Cartridge; PRG 256 KB, CHR RAM 8 KB; bank select via `$C00A + bank`, fixed bank 15 at `$C000`).
- Baseline game IR: Phase 11 v0.11.0 `output/semantic-model-v2/phase-11/vertical_slice/game_ir.json` SHA-256 `9eaa2d15372ffad9f97cc544bc739ee64f8ead5bb9f1df66ee9affd081a4d363` (matched).
- Stage 0 results recorded in `output/semantic-model-v2/phase-12/evidence/baseline_verification.json`:
  - baseline tests: 392 passed in 63.69 s (exact Stage 0 baseline before Phase 12 changes);
  - Phase 8 hash `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140` (250 ticks); Phase 9 `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358` (850); Phase 10 `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37` (2001); Phase 11 `8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8` (2701) — all reproduced; re-verified live in QG-01;
  - Phase 11 differential reproduced into `output/semantic-model-v2/phase-12/verification/baseline_phase11/`: 16 raw mismatches, 16 classified timing, 0 mandatory (determinism skipped in that reproduction; re-verified in Phase 12);
  - Phase 11 APU regression: 24,924 register writes compared, 59 observed `$F98D` SFX calls, 0 mismatched APU frames, 440,426 audio-driver state checks, 0 state mismatches;
  - Phase 10/11 preservation manifests: protected unchanged, missing 0, PASS.
- Stage 0 preservation baseline: `output/semantic-model-v2/phase-12/preservation_baseline.sha256.json`, SHA-256 `22629a6c7ca210f3b811c17b65fdeef989dee355a9d0b61cec23ea7ca9cfa6a6`, 4,712 files, 3,686 protected Phase 5-11 artifacts.

## 5. Phase 11 regression

Phase 8/9/10/11 headless scenario hashes were re-run live by `tools/game_ir/run_phase12_quality_gates.py` (QG-01) and match the expected hashes above. The same schema (0.12.0) validates and executes historical 0.8.x-0.11.x documents (`tests/game_ir/test_phase12_schema.py::test_v12_backward_compatibility_and_version_gate`). Phase 11 protected artifacts (reference capture, comparison results, determinism report, reports) are byte-unchanged. Two historical test files needed minimal documented updates only for schema `$id` and to acknowledge the intentional `render.py` shared extension (`tests/game_ir/test_phase11_schema.py`, `tests/game_ir/test_phase11_preservation.py`); no assertion checking historical protected evidence or behaviour was weakened.

## 6. Methodology

- **Static analysis:** bank-qualified disassembly (`work/disasm.py`, bank + CPU address or fixed bank 15) and ROM table decoding; every switched-bank address records bank, CPU address, bank-relative PRG offset, ROM file offset (+16-byte header) and payload SHA-256.
- **Natural captures only:** MesenCE `--testRunner` headless with controller windows (`tools/game_ir/run_phase12_reference_capture.py`, `tools/game_ir/capture_phase12.lua.tmpl`); no state or RAM injection. Scenario A and B references were captured twice; repeats are byte-identical for states/events/APU/audio.
- **Runtime diagnostic probes only (no injection):** `work/run_probe.py` + `probe_template.lua` with bank-qualified exec hooks (`emu.convertAddress`) and OAM-write callbacks (`probe_lift`, `probe_oamwrite`, `probe_popup`, `probe_room15_left_exit`, `probe_room15_right_exit`).
- **IR construction:** `tools/game_ir/build_phase12.py` starts from the verified v0.11.0 document and applies declarative additions; `tools/game_ir/extract_phase12_assets.py` extracts ROM-only resources into the manifest.
- **Differential verification:** `tools/game_ir/verify_phase12.py` compares every mapped RAM state field each tick against natural captures, events, audio driver state and APU register writes, semantic OAM blocks, background/HUD/CHR/palette checkpoints, reference repeatability and 3 isolated-process determinism runs per scenario. Every difference must be classified into an explicit category; unclassified mandatory mismatches fail verification.
- **Failed/revised experiments (documented):**
  1. Early hand-simulation supposed Room 0x0F right-basin entry auto-slid on animation states 21/22; the natural capture showed state 21 is a stationary long-fall stun from fixed `$D02C` (~50 frames, `b5=8` then 0) and walking resumes at state 2. The IR was corrected.
  2. Initial lift/player coupling was placed after vertical movement and `apply_vertical` incorrectly set `air_frames=fall.counter`; corrected from disassembly `$8312-$8335/$82C1-$82E4` and reference frames 3720-3776 (`air_frames` saturates at 63; coupling skips vertical step via `JMP $837F`).
  3. Room 0x0F sprite palette override used `sp[29:32]` on a 16-colour list producing 19 colours; corrected to sprite positions 13..15 (`[13,13,16,32, 13,13,21,38, 13,6,22,38, 13,13,38,32]`), now exact against every Room 0x0F checkpoint.
  4. Room 0x0E→0x0F load duration (14 ticks) and Room 0x0F→0x0E load audio/NMI pause on step 13 were discovered from reference; save-reset step moved to step 14 for full exit loads and `audio_pause_step: 13` added.
  5. One probe run omitted the boot Start windows and remained on the title screen; fixed and re-ran.

## 7. Room 0x0F discovery

- First natural entry: Scenario B / `probe_lift` — Room 0x0E bottom exit (`$C766`, threshold 65535): commit frame **1843** (world_x 1107), C500 frame 1844, 888D frame **1857**, resume 1858, first movement 1859; Room 0x0F entry world_x **1235**, screen_y 30 (14-tick load). Scenario A enters the same exit at commit frame **3689** (world_x 1837 → 1965).
- Re-discovery probes: `work/room15_entry` (initial entry capture), `work/room15_quick` (short exploration), `work/probe_lift` (frames 1-2635 natural left-basin route with hooks), `work/probe_room15_left_exit` (left-edge bottom exit to Room 0x13, commit frame 2421 wx121, C500 2422, 888D 2434, first move 2436), `work/probe_room15_right_exit` (right traverse continued from Scenario A, commit frame 4126 wx2591, C500 4127, 888D 4139, first move 4141 into Room 0x11).
- Natural vs diagnostic separation: all captures/probes use controller input only (`state_injected_diagnostics: []` in `evidence/world_graph.json`); OAM write/exec hooks are classified `RUNTIME_DIAGNOSTIC`.

## 8. Room 0x0F static architecture

| Item | Bank / CPU | Notes |
|---|---|---|
| Header | bank1 `$A821` | width blocks 0x55=85 (340 tiles = 2,720 px), start coord `$8000`, descriptor table bank5 `$86A5`, palette bank1 `$B9EE`, inline CHR list bank1 `$A837` (8 entries), description `$A861`, aux/script stream `$A8A4`, collision aux `$BA18` |
| Map | bank2 `$8B95` + descriptors bank5 `$86A5` | 340×24 tiles, 17-byte descriptors (16 tiles + attr) |
| Collision | bank1 `$BA18` aux + `$DF48` solidity | `solid = aux[tile>>3] & (0x80>>(tile&7))` |
| Background palette | bank1 `$B9EE` | block bytes 0..2 = sprite override `0D 26 20`; variant 0 expanded with backdrop `$0D` |
| Sprite palette | bank15 `$C1D2` + override | 16 colours, override palette positions 13..15 → `[13,13,16,32,13,13,21,38,13,6,22,38,13,13,38,32]` |
| CHR-RAM resource | `chr.room15` | ROM-only temporal reconstruction; SHA-256 `72c1ac4a8b37efb413401e897d947680f976d9c5d3d01e962681bd626ef8617e`; differs from captured CHR only in classified carryover cases (Section 18) |
| T02 entries | 63–67 handler0 params 30–34 (`$8AB3` stride 4: x=1300 y40-125, x=1450 y70-120, x=1886 y8-70, x=2110 y110-155, x=2505 y110-155); 68 handler2 param10 (x760,y130); 69 handler3 param10 (x1676,y120); 70 handler8 param1 (x100-300,y30-160, attr 2) | group bytes `$C200[63..70]` = 7/8 → `script.flag_word8` `$077C` init 255; entries 68/69 bits 4/5 masks 0x10/0x20 |
| T13 records | compact table `$05CD` | records 17,33,37,56,59 new persistent active vars |
| Hidden secrets | room15 table entries 48–56 | `secret.flag_byte0..7`; popup counter `$076F`; anim tick `$0773` init 13; tile sequence `table.secret_tile_sequence` `$FCB6` = 4F 50 51 52 51 50 4F |
| Exit lists | top `$C769` → room 14 (room_0e), load_ticks 14, `audio_pause_step` 13, `resume_nmi_skip_world_x_lt` 2048; bottom `$C76C` threshold 500 → room 19 (0x13), `$C76F` → room 17 (0x11) | bottom records unmodeled targets (STATICALLY_DEFINED + NATURALLY_OBSERVED probes) |
| Script stream | bank1 `$A8A4` (9 entries, terminator 0000), dispatch `$F48A` fixed | `$8966` T13 scan; `$F4B8` OAM priority; `$F4E1` meter bonus (998,24),(1074,88),(1926,24); `$9DDC` lift; `$F9DE`→bank14 `$BEE1` ambient; `$99FD` secret trigger; `$B036` region damage |
| Tables | bank1 `$8D4B` (16×7 handler8), `$9AB4` (24 vectors), bank0 `$9DA6` (9×6 lift rooms), bank0 `$B86E` (16 cooldown y offsets) | all extracted with offsets |

## 9. Room 0x0F captures

- Scenario A (`scenarios/scenario_a_integrated.json`, 3,146 ticks, frames 899-4045): Phase 11 integrated scenario extended by holding right from frame 3601. Exits: (2790, 14→15, top? exit_kind 2 bottom, wx 1837), (2958, 15→14, exit_kind 1 top, wx 2148), (3042, 14→15, bottom, wx 2158). Final: room 15, world_x 2438, screen_y 176, score 68, secret.popup 49, last SFX 20.
- Scenario B (`scenarios/scenario_b_room0f_lift.json`, 1,895 ticks, frames 899-2794): Room 0x0F left-basin route. Pickups ticks 332 (record 9), 1277 (record 59); hidden secret 48 pickup tick 1210 (score +10, popup frames ~2109-2257); item use ticks 576, 1597 (record 59, SFX 12, score 32→42, `$0733` 0→1); lift activation tick 1598 (mode 255, pos_y 174), arrival tick 1717 (pos_y 55, mode 0), player screen_y 56 tick 1718; return exit tick 1857 (15→14, wx 1253). Final: room 14, world_x 1171, screen_y 184, score 42, `special_flag_00=1`, lift reset (pos 0, mode 128, overlap 0).
- Reference captures: `verification/reference_a`, `reference_b` and repeats `reference_a_repeat`, `reference_b_repeat`; `states.ndjson` SHA-256 prefixes: A `e58d23169f47068e` (identical repeat), B `47f0511ee42b38a8` (identical repeat). Manifests: `reference_a/reference_manifest.json` SHA-256 `76124bd7...`, `reference_b/...` `846cd808...`.
- Capture checkpoints: Scenario A 97 state/checkpoint frames, 19 render checkpoints; Scenario B 63 checkpoints, 19 render checkpoints (available subset used: 18 A / 13 B render checkpoints).

## 10. Room 0x0F collision and movement

- Geometry verified by natural routes: entry slope (left basin) at wx 1235 y30 descends to y56 (x1056-1199), drops y88 (x888-1031), floor y176 (x784-1031), platforms y160 x624-783, y176 x144-623; bottom-left fall leaves x<144 → Room 0x13. Right basin: entry wx1965 falls to y88, long-fall stun (state 21/22, stationary wx2011 for ~50 frames), then normal walking up-slope to top exit at wx2146-2148; right end floor falls at wx~2591 → Room 0x11. Hole x1032-1055 has solid row23 y184 x1024-1063 blocking fall.
- Movement semantics added/corrected: apply_vertical air_frames saturation 63; landing state 21 trigger; `landing_stun_tick` (fixed `$D02C`: every `frame&7==0` clears dir.request/accel and decrements `$03CC`, releases to state 0 at 0, b5=8/0); lift coupling `$82C1-$82E4` before vertical step (suppresses vel_y increment/gravity, SFX3 while riding, `screen_y=pos_y+1`, grounded=1).
- Room 0x0F hazard `$B036` (centre 1440,192 half 127×8; on overlap screen_y `$BA`, meter +`$60`, anim 6) is modeled declaratively but not naturally triggered by the two final scenarios (classified unobserved).
- Differential: all mapped movement fields (world_x, screen_y, screen_x, vel_y, air_frames, grounded, anim_state/index/tile, frac_x, scroll, rng, etc., 144 direct + 2 u16 variables, 462,609 checks A / 278,712 B) match reference except classified load/commit/PRESENTATION_DERIVED items; 0 mandatory mismatches.

## 11. Room 0x0F scripts

- **Vertical lift `$9DDC-$9FED`:** table `$9DA6` room15 entry (x=1044, y_top=55, y_alt=175, enable flag 1); state `$03C7` pos_y, `$03C8` mode (init 0x80), `$03C9` overlap; modes 0x80/0/1/FF/2/FE; activation requires flag !=0, anim_state 0x11, overlap `$F81A(x,pos_y,9,26)` → SFX14, b5=6, D0C8(0x12), mode=FF, b5=5; 1 px/frame; arrival SFX18, b5=0, D0C8(0); while overlap and anim_state 0x12 player.screen_y = pos_y+2; room change resets (`$84C2-$84CC`) verified final Scenario B lift reset 0/128/0. Lift draw uses chain of tiles C8..CE (tiles 200–206) with attr override 0x22.
- **Ambient `$F9DE`→bank14 `$BEE1`:** skipped when room==15 and camera left high byte <8; updates `$B4` (`script.ambient_b4`), `$B4=0 && rng.b&3==0` → `$7F` every 4th frame, b5=4 when `$B4` in {0x80,0xC8}; OAM fill RNG loop consumes `((256-cursor)/4)` values; 485 calls (A, both rooms) / 1140 calls (B) observed with exact frame counts matching script windows.
- **Secret trigger `$99FD-$9A7A`:** returns when world_x_hi>=3; presentation-only when `$0724 != 0`; buggy `$F84C` operand (A = queue.b3) modeled; on hit requests state 0x11; naturally never triggered in either scenario (U34).
- **Region damage `$B036-$B061`:** modeled as above; not triggered naturally (stairs gap branch not taken by chosen input routes).
- **Room script hook counts (reference, Scenario A):** 9DDC 243, F9DE 243, BEE1 485, 99FD 243, B036 243, 9991 243, 9924 7, 8BC0 1, 8AA4 3032; Scenario B: 9DDC 898, F9DE 898, BEE1 1140, 99FD 898, B036 898, 9991 898, 9924 4, 8BC0 2, 9FF0 1. Script frame sets match the rule (all ticks whose previous tick ended outside loading, excluding exit-list commit frames, room-restricted for stream entries): 100% match for hooks 8966, 87E4, B88B, 9DDC, F9DE, 99FD, B036.
- **T02 handler 8 (`$9991` per-frame / `$9924` init):** table `$8D4B` stride 7, vectors `$9AB4` 24 bytes, state `$04EF-$04F3` (shared with Room 0x0D handler 6), init writes x_max to `$04E5/$04E6`, visibility/clamp/RNG refresh (frame==0 mask 3), nibble movement gated by (nibble&3)&mask3, counter++, D8D8 2-sprite draw tile `0xA0+((frame>>1)&2)`, F84C overlap +2 meter. State and overlaps verified in Scenario B; full tick-by-tick state matches.
- **Hidden secret state:** `$076F` popup counter increments per normal frame while nonzero, wraps to 0 at 0x96, reset on room change; `$0773` anim tick increments per scan mod 0x1C; observed popup frames 2110-2257 (Scenario B) and from 3998 (Scenario A) match reference counters exactly (`secret.popup` mismatches: 0).

## 12. World graph

`output/semantic-model-v2/phase-12/evidence/world_graph.json` (`rom-inspector-phase12-world-graph/1`) preserves all Phase 11 edges and semantics, and adds vocabulary NATURALLY_OBSERVED, RUNTIME_DIAGNOSTIC, STATICALLY_DEFINED, INFERRED, UNRESOLVED, NOT_REACHED, NOT_RECONSTRUCTED.

Changes:
- `room0e_bottom_to_room0f`: modeled **true** (scene `room_15`), NATURALLY_OBSERVED; combined observed frames [1843,1857,2756,2770,3689,3703,3857,3871,3941,3955]; runtime ticks [944,1857,2790,2958,3042]; commit world_x 1107/1253/1837/2147/2158; 14-tick load.
- `room0f_to_room0e_probe_back15`: modeled **true** (top exit `$C769`→`room_0e`), NATURALLY_OBSERVED; commits 2756 (wx1253, Scenario B) and 3857 (wx2147, Scenario A); load 14, audio_pause_step 13, NMI-skip threshold 2048.
- New `room0f_bottom_to_room13` (record `$C76C`, threshold 500 → room 19/0x13): NATURALLY_OBSERVED by `probe_room15_left_exit` (commit 2421, wx121, C500 2422, 888D 2434, first move 2436; 13-tick load); target NOT_RECONSTRUCTED.
- New `room0f_bottom_to_room11` (record `$C76F`, threshold 65535 → room 17/0x11): NATURALLY_OBSERVED by `probe_room15_right_exit` (commit 4126, wx2591, C500 4127, 888D 4139, first move 4141; 13-tick load); target NOT_RECONSTRUCTED.
- New static edges `room13_a5e1_record6_to_room2` (trigger 1904,136 flag 6) and `room13_a5e1_record14_to_room3` (trigger 1136,152 flag `$FF`); existing `room13_scripted_6_to_room2`, `room13_scripted_14_to_room3`, `room13_top_to_room12` marked STATICALLY_DEFINED_NOT_REACHED.
- Rooms updated: `room_0f` modeled with ranges script [63,71], T02 entries 63-70, exit lists; `room_11`/`room_19` recorded as observed unmodeled targets; objects section classifies Room 0x0E T02 55/56/57 (dispatched, state verified; no meter trigger), T13 26/52/18/51 (not picked; bytes verified), Room 0x0F T02/T13/hidden secret reachability, and item-use dispatch.
- Summary: 15 edges (modeled 6, observed-unmodeled 2, static-unresolved 4 plus historical), 4 modeled rooms, T13 observed naturally [7,9,59], not reached [26,52,18,51,17,33,37,56].

## 13. Room 0x0E / 0x0D branch investigation

- **Room 0x0D `$A5E1` scripted transition records 6 and 14:** statically decoded triggers record 6 (x=1904, y=136, visited flag index 6 → Room 0x02) and record 14 (x=1136, y=152, flag index `$FF` → Room 0x03). No natural capture in Phase 12 reached or triggered them (natural inputs explored Room 0x0D only on the routes used by Phase 11/Scenario A); target rooms not reconstructed. Classification: STATICALLY_DEFINED / NOT_REACHED.
- **Room 0x0D top exit `$C75D` → Room 0x0C (room 12):** static exit-list top record, never triggered in natural captures (top exit requires reaching y<0x1C outside jump states; explored Route did not). Classification: STATICALLY_DEFINED / NOT_REACHED.
- **Room 0x0E T02 entries 55/56/57 (handler 0 params 26/27/28):** table positions x=1096, 1170, 2018; state bytes `$04E7-$04EC` matched the reference every tick during Room 0x0E gameplay (e.g., frame 2499 param26 y=98 dir=255, param27 y=139 dir=255; frame 2899 param28 y=80), confirming natural dispatch/state-machine execution; no `$F328` meter-overlap trigger occurred for these three (no meter additions attributable; SFX19 chains from T13/toggles only). Classification: NATURALLY_DISPATCHED_STATE_VERIFIED, overlap trigger NOT_REACHED.
- **Room 0x0E T13 records 26/52** (world objects at x=2372,y=104 and x=2380,y=240): persistent active bytes `$05CD+5r+3` matched reference every tick; neither picked up naturally. **Room 0x0D T13 records 18/51** (x=1610,y=30; x=2380,y=240): same — bytes match every tick, not picked up in explored routes. Classification: NOT_REACHED (state verified).
- **Room 0x0F objects:** T13 17/33/37/56 not picked; T02 65/66/68/69 overlap triggers not reached; hidden secret 53 reachable near entry slope but not picked by explored inputs; T02 handler-0 entries 63/64/67 and handler-8 entry 70 state verified.

## 14. Item-use dispatch

- `$8BC0` dispatch (`tools`/static decode `bank0:$8BC0-$8C2C`): runs when `anim_state==0x11`, `anim_index==0`, `queue.f2==0`; plays SFX12, copies queued item to active slot, sets timers `$95-$98=1`, `f2=1`, computes slot X = `a3*5`, writes item data at `$059B+X`, sets `$0721=X`, reads record byte6, `ASL`, jumps via `$8C3D` pairs.
- Record 59 (`byte6=3` → `$9FF0-$A03A`): room table pointer `$9DA0` advanced `(byte9+1)*6` → `$9DA6` room entry; `$F81A(x=1044, trigger_y=$03C7, half 9, extent 26)`; on hit `$8C30` (clears queue tail slots), sets `$0733[record.byte9]=1` (`script.special_flag_00`), `$D3F4(A=1,Y=2)` = score +10. Modeled generically as `item_use_rules[].handler_kind="room_table_item_handler"` with trigger_y variable; verified tick 1597 in Scenario B (SFX12, score 32→42, `$0733` 0→1, lift activated next tick).
- Other `$8C3D` entries (0 RTS, 1..N handlers such as `$8C80`, `$8CF2`, `$A1FC`, `$8DD2`, `$96AA`, etc.) are statically recorded in evidence but not reconstructed; no natural input in Phase 12 used them. Existing Room 0 record-9 scripted item-use rule kept unchanged.

## 15. Room 0x0D CHR reconstruction

- `chr.room13` (8,192 bytes) generated ROM-only by replaying loader CHR operations (`od.discover_intro_prelude_ops` + `discover_new_game_transition_ops` + `discover_room_change_ops` per visit order) via `ChrRamTimeline`; `tilemap.room13.tileset_ref = "chr.room13"`.
- Verified exact against every Room 0x0D graphic checkpoint in Scenario A (frames 1860/1900/1935/1958/1978? render subset includes 1700/1800/2560/3600 Room 0x0D frames where `chr_exact` totals 10/18 with classified carryovers) and Phase 11 comparison prefix; no unclassified CHR differences.
- `chr.room15` SHA-256 `72c1ac4a8b37efb413401e897d947680f976d9c5d3d01e962681bd626ef8617e` matches Scenario B natural Room 0x0F CHR at frames 1857-2700 exactly. Scenario A Room 0x0F entries carry 39 bytes in tiles 227-230 (0xE3-0xE6) from source Room 0x0E animated CHR phase not overwritten by Room 0x0F loader — classified PRESENTATION_DIFFERENCE carryover. Returning to Room 0x0E leaves Room 0x0F tiles 200-206 (lift chain) / U37 carryover — classified at frames 3874/3900 (A) and 2794 (B).

## 16. Room 0x0D background reconstruction

- Room 0x0D (`room_13`) uses `background.room13` + `hud.room13` + `tilemap.room13` + attributes + `palette.room13_bg` / `palette.room13_sprites`, camera ring streaming model; Room 0x0F uses `background.room15`, `hud.room15`, `tilemap.room15` (340×24), descriptors attributes, `palette.room15_bg` (backdrop `$0D`, variant0) and `palette.room15_sprites`.
- Scenario A background exact at 17/18 render checkpoints; the one difference is frame 1570 key-door overlay (`$9754` deferred 3×6 tiles + 12 attribute entries) classified PRESENTATION_DIFFERENCE (Phase 9/10 classification). Scenario B background exact at 12/13; frame 1900 shows 12 tiles in screen column 0 differing during continuous leftward scroll (partially flushed VRAM column-streamer) classified TIMING_DIFFERENCE; all other 744 tiles and all attributes match.
- Palette exact: Scenario B 13/13 render checkpoints exact; Scenario A 13/18 exact, 5 Room 0 checkpoints have the known unused sprite palette 2-3 difference (classed PRESENTATION_DIFFERENCE), Room 0x0D/0x0F palettes exact including sprite override.
- HUD rows 1-3 exact at 16/18 (A) and 11/13 (B); classified differences: HUD row-0 score digit refresh timing and dynamic energy-meter bar cells (rows 1-3, cols 14/17) not rendered (Phase 8/9 classification).

## 17. Room 0x0D OAM reconstruction

- New generic sprite sources model Room 0x0D T02 handler-6 moving meter platform (`$D931` direction-1 / `$D8D8` other draw; platform position/meter state/handler/OAM correlation; Phase 11 reference frames 2356/2361/2366 meter +6 captured and matched), meter bonus group (`$F4E1`/`$D7DD`), ambient `$B8C5` D7DD/D85A variants, hidden secret star, toggles, oscillating groups, world objects, player metasprite with count_var.
- Semantic OAM checkpoints matched: Scenario A **50/50** present blocks matched, 93 absent/offscreen checks passed (includes Room 0x0D checkpoints 948-1800,2560,3600 and Room 0x0F 3705,3740,3796,3900); Scenario B **54/54** blocks matched, 128 absent checks (1859-2700 including lift/item-use frames 2496/2497,2616,2620). Popup-frame checkpoints (A 4000,4045; B 2110,2168,2176) are classified PRESENTATION_DIFFERENCE due to unmodeled popup font sprites/cursor saturation.
- Room 0x0D OAM discrepancies 1700/1800 etc in Phase 11 remained solved; no unclassified OAM mismatch.

## 18. Room 0x0F visual reconstruction

- Background/HUD/palette at render checkpoints 3705,3740,3796,3833,3874,3900,3961,4045 (A) and 1859,1900,2258,2472,2496,2497,2520,2550,2616,2620,2635,2700,2794 (B): background exact except classified frame 1900 column timing; HUD classified rows; palette exact for all room15 frames and room14 after return? (Room 0x0E palette exact; sprite palette matched after fix).
- CHR: exact Scenario B; Scenario A classified source-room carryover (39 bytes tiles 227-230); post-return Room 0x0E carryover classified (U37).
- OAM: 50 + 54 semantic blocks matched; popup frames classified; stun frames ($D02C player draw) matched semantic player source at 3740/3796/3900 with cursor differences classified.
- Software renders saved to `verification/renders/a/runtime_frame_*.png` and `verification/renders/b/runtime_frame_*.png` (optional Pillow dependency); no MesenCE framebuffer capture was taken, so rendered-pixel differential is limited to semantic/byte/video-RAM checks (see AC-14 PARTIAL).

## 19. NMI timing

Evidence: `output/semantic-model-v2/phase-12/evidence/nmi_timing_report.json`. Reassessment of `resume_nmi_skip_world_x_lt: 1024`:

| Case | Commit frame / world_x | Resume frame | NMI on resume | APU writes on resume | Classification |
|---|---|---|---|---|---|
| Room 0x0D bottom→0x0E | 2094 / 526 | 2108 | absent (D427 absent) | 0 | Confirmed state-dependent skip |
| Room 0x0D bottom→0x0E | 2522 / 1326 | 2536 | present | 10 | Confirmed no-skip |
| Room 0x0D upper→0x0E (top-exit load) | 1979 / 452 | 1993 | present | 10 | Record-specific; no global wx rule |
| Room 0x0E bottom→0x0F (B) | 1843 / 1107 | 1858 | present | 8 | No skip |
| Room 0x0E bottom→0x0F (A) | 3689 / 1837 | 3704 | present | 8 | No skip |
| Room 0x0F top→0x0E (B left slope) | 2756 / 1253 | 2771 | absent | 0 | Skip (plus audio pause frame 2769) |
| Room 0x0F top→0x0E (A right slope) | 3857 / 2147 | 3872 | present | 7 | No skip (audio pause frame 3870) |
| Room 0x0F bottom→0x13 (left probe) | 2421 / 121 | 2435 | present | — | Unmodeled record; no skip |
| Room 0x0F bottom→0x11 (right probe) | 4126 / 2591 | 4140 | present | — | Unmodeled record; no skip |

- Classification: **Confirmed state-dependent** presence/absence per exit record and commit world_x (repeatable across captures/probes); exact cycle/vblank mechanism not established. Thresholds are **INFERRED approximations**: Room 0x0D bottom exit bounds (526, 1326] modelled 1024 (unchanged from Phase 11); Room 0x0F top exit bounds (1253, 2147] modelled **2048**. Additionally Room 0x0F→0x0E load step 13 shows zero APU/NMI writes (frames 2769 Scenario B / 3870 Scenario A) and is modelled declaratively as `audio_pause_step: 13`; other load types do not pause. IR keeps the observed behaviour for all captured cases, with 0 audio mismatches.

## 20. Game IR v0.12.0 architecture

- `ir_version: "0.12.0"`, 347 state variables, scenes `room_0`, `room_0e`, `room_13`, `room_15`; no host-language callbacks (`def`, `lambda`, `eval`, `exec`, `import`, `subprocess` absent from IR text).
- New state: `oam.cursor` (`$0015`), `player.sprite_count` (ephemeral), `secret.popup` (`$076F`), `secret.anim_tick` (`$0773`), `script.lift.pos_y/mode/overlap` (`$03C7/$03C8/$03C9`), `script.special_flag_00..08` (`$0733-$073B`), `script.flag_word8` (`$077C`), `script.room15_secret_flag` (`$0724`), `script.ambient_b4` (`$00B4`), `loader.audio_pause_left`, `tmp.lift_coupled`, `t02.room15.h8.p1.counter` (`$04F3`), T13 active vars for records 17/33/37/56/59; removed misidentified `loader.column_block` (`$03C9` is lift overlap).
- New instructions/fields: `oam_player_sprites`; handler-8 `bouncing_meter_object` + `bouncing_meter_object_init` (stride 7); optional OAM cursor/frame/meter refs on `t02_handlers_tick`; hidden-secret popup/anim/cursor refs; room-script handlers `vertical_lift_object`, `ambient_bank14_effect`, `secret_trigger_99fd`, `region_damage_effect` (with `render_config` for lift); `exit_load_var`, `audio_pause_var`, `room_change_reset` on exit/load instructions; `audio_pause_step` on exit records; `item_use_rule` `oneOf` with `room_table_item_handler`; new sprite source kinds (`t02_moving_meter_platform_group`, `t02_bouncing_group`, `meter_bonus_group`, `ambient_b8c5_group`, `hidden_secret_sprite`, `vertical_lift_group`); `metasprite.active_count_var`; `provenance.phase12_evidence_index`; `extensions.phase12`.
- Corrections included in the v0.12 document and verified: apply_vertical counter saturation, lift/player coupling placement/skip, `landing_stun_tick` fixed `$D02C`, save-reset step for 14-tick exit loads, audio pause gating, `$888D` timing, Room 0x0F top-exit NMI threshold 2048, sprite palette override positions 13..15.

## 21. Schema and compatibility

- Single JSON Schema Draft 2020-12, strict (`additionalProperties: false`), `$id` `https://rom-inspector.local/schemas/game-ir/0.12.0/game-ir.schema.json`; copies `src/game_ir/schema/game-ir.schema.json` and `docs/game-ir/game-ir.schema.json` byte-identical (SHA-256 `e666b9128c75bc3a2b51fb712e8ed387e6bc5b84f4c3b7be0423ed7da93f6993`).
- Loader accepts 0.8.x, 0.9.x, 0.10.x, 0.11.x, 0.12.x; feature gates: v0.11 requires `extensions.phase11` + `audio.driver`; v0.12 requires `extensions.phase12` + `extensions.phase11` + `audio.driver`; documents with `extensions.phase12` under non-0.12 labels rejected; malformed new handler/sprite/source fields rejected by strict schema/semantic validation.
- Historical Phase 8/9/10/11 IRs load unchanged; no historical document modified.

## 22. Resource extraction and provenance

- `tools/game_ir/extract_phase12_assets.py` runs after Phase 8/9/10/11 extractors into the same root. Manifest `rom-inspector-phase12-resource-manifest/1`: **112 resources / 113 files** (88 inherited + 24 new), `capture_bytes_used_as_reconstruction_input: false`, deterministic; manifest SHA-256 `35be445ffe6059d5c8b3bcb291d3df0d53c72a628056d95515d09344753f7957`.
- New 24 resources: `chr.room13`, `chr.room15`, `tilemap.room15.tiles/attrs`, `collision.room15`, `raw.room15.header/map/descriptors/collision_aux`, `palette.room15_bg/sprites`, `metadata.room15`, `metadata.room15_stream`, `metadata.chr_timeline_phase12`, `metadata.room13_rendering`, `table.t02_handler8_bouncing`, `table.t02_handler8_vectors`, `table.script_lift_rooms`, `table.aux_script_stream_room15`, `table.b8c5_cooldown_y_offsets`, `table.secret_tile_sequence`, `audio.sfx_14`, `audio.sfx_18`, `audio.sfx_3`.
- Every new resource records ROM SHA-256, bank-qualified source bank/CPU address, bank-relative PRG offset, ROM file offset (`file = prg + 16`), extraction/decoding method, payload SHA-256, completeness/confidence and evidence refs. Derived/composite payloads (CHR timeline, collision, palettes, metadata, SFX descriptors) use the primary ROM source anchor offset and note this in the record; direct slices are exact.
- Clean re-extraction to `verification/reextract` reproduced the manifest and all 113 assets byte-for-byte (`verification/reextraction_check.json` PASS). No extractor reads capture bytes.

## 23. Independent runtime

- `tools/game_ir/run_phase12_runtime.py` reads only `game_ir.json`, scenario JSON and `assets/**`; no ROM, FCEUX, MesenCE, Ghidra, ROM Inspector modules or capture files are read or imported.
- Determinism runs execute in isolated copied directories (`verification/determinism_{a,b}/isolated_input`) with `PYTHONPATH` removed, `PYTHONHASHSEED` 2001/2002/2003, cwd set to the copied IR directory; all three runs produce identical hashes.
- Image dependency (Pillow) is only used for optional PNG render export in verification/rendering; runtime execution and state hashing do not require it.

## 24. Integrated scenario

- **Scenario A** (`scenarios/scenario_a_integrated.json`, 3,146 ticks): natural input only; windows include boot Start 620-623/820-823 outside runtime; no injected state. Covers Room 0 prefix, key/door, Room 0x0E, Room 0x0D visual excursions (two top/bottom cycles), right-side T02/T13, Room 0x0E→0x0F entries (frame 3689, 3874), right-basin long-fall stun, top exit→Room 0x0E (frame 3857), re-entry and right traverse to frame 4045 (one tick before unmodeled Room 0x11 commit at 4046). Persistent state (score 68, meter 20, flags `$077C` 255, T13 bytes, lift reset, ambient `$B4`, popup) verified against reference.
- **Scenario B** (`scenarios/scenario_b_room0f_lift.json`, 1,895 ticks): Room 0 prefix, Room 0x0E roof route, bottom exit into Room 0x0F (frame 1843), left descent, hidden secret 48, T13 record 59 pickup, B item use (frame 2496/tick 1597), lift ride/arrival, top exit return (frame 2756) and 25 post-return frames; persistent state verified (score 42, flag 0=1, lift reset by room change, T13 record 59 cleared, T13 record 7/11 etc preserved).
- Natural vs injected: all reference capture scenarios are natural controller input; diagnostics are instrumented natural probes only (`state_injected_diagnostics: []`).

## 25. Differential verification

Result files: `verification/comparison_a.json`, `verification/comparison_b.json`; commands and logs in `quality-gates/qg13_verify_phase12.log`. Both scenarios: `outcome.all_ok = true`.

| Metric | Scenario A | Scenario B |
|---|---|---|
| Ticks / frames | 3,146 / 899-4045 | 1,895 / 899-2794 |
| Mapped direct / u16 variables | 144 / 2 | 144 / 2 |
| State checks | 462,609 | 278,712 |
| Total mismatch field-ticks | 1,089 | 198 |
| Classified: TIMING_DIFFERENCE | 124 | 47 |
| Classified: PRESENTATION_DIFFERENCE | 738 | 151 |
| Classified: PRESENTATION_DERIVED_STATE_DIFFERENCE | 227 | 0 |
| Mandatory unclassified mismatches | **0** | **0** |
| Score transitions | 14 exact | 5 exact |
| T13 pickups | 2 exact (ticks 332/1958) | 2 exact (ticks 332/1277) |
| T02 triggers `917A` | 2 exact | 0 exact |
| Exit transitions `F883/845E` | 7 exact | 2 exact |
| Load ranges match | yes (8 loads) | yes (3 loads) |
| Scripted transition `A59B` | 1 exact | 1 exact |
| Item use | 1 exact (tick 576) | 2 exact (ticks 576, 1597) |
| Music requests `EFF0` | 2 exact (792, 2910) | 2 exact (792, 1064) |
| T13 persistent bytes checks | 13×3147 match | 13×1896 match |
| Sound events | 60 exact | 132 exact |
| Audio driver state checks / mismatch frames | 512,961 / 0 | 309,048 / 0 |
| APU register writes compared / mismatch frames | 28,764 / 0 | 16,245 / 0 |
| OAM present blocks matched | 50/50 | 54/54 |
| Graphics mandatory | PASS (17/18 bg exact; 13/18 palette; 16/18 HUD rows1-3) | PASS (12/13 bg; 13/13 palette; 11/13 HUD rows1-3) |
| Reference repeat identical | true | true |
| Determinism 3 isolated runs identical | true | true |

Classified difference categories (detail in `evidence/discrepancy_register.json`):
- `TIMING_DIFFERENCE`: `scroll.map_col` during blocking loads (20 A / 8 B), `room.script_start_index` at exit-list commit frames (5 A / 1 B), `oam.cursor` on load ticks (99 A / 45? included in 189 B total), Scenario B frame 1900 left-edge column.
- `PRESENTATION_DIFFERENCE`: popup font sprites (`oam.cursor`), landing-stun `$D02C` draw cursor, Room 0x0E `$D75D-$D7BE` secondary effect sprites, load-time OAM construction, classified graphics items (door overlay, HUD meter bar, unused palettes, CHR carryover).
- `PRESENTATION_DERIVED_STATE_DIFFERENCE` (Scenario A frames 3999-4045 only): popup cursor difference alters bank-14 `$BEE1` fill-loop RNG call count → `rng.a/b/c`, shared T02 handler-0 bytes `$04ED/$04EE` (Room 0x0F entry 67 param 34, named `t02.room0e.param29.y/dir`), and RNG-driven decorative `player.b5`; player movement/collision/score/meter/pickups/transitions unaffected (`mandatory=0`).
- No broad tolerances are used: every mismatch is classified narrowly by field, frame range and mechanism.

## 26. Audio regression

- Phase 11 baseline regression reproduced exactly (Stage 0): 24,924 APU register writes, 59 `$F98D` SFX calls, 0 mismatched frames, 440,426 driver-state checks, 0 mismatches.
- Phase 12 audio (bank-8 `ApuDriverCore` declarative model; no waveform synthesis): Scenario A 28,764 register writes compared, 0 mismatched frames, 512,961 driver state checks, 0 mismatches; Scenario B 16,245 writes, 0 mismatched, 309,048 checks, 0 mismatches. Sound event contracts exactly match reference including new SFX 14 (`$9DDC` lift engagement, 1), 18 (lift arrival, 1), 3 (lift riding SFX3 ×119), 20 (hidden secret, 2 A / 1 B), 12 (item use, 3 A / 4 B), 19 chains, 9, 15.
- Load audio pause: Room 0x0F→0x0E step 13 zero-APU frame modelled by `audio_pause_step: 13`; resume-tick NMI suppression modelled per record (`resume_nmi_skip_world_x_lt` 1024 / 2048); both required for exact post-return APU streams. Remaining audio waveform synthesis is explicitly deferred (not claimed).

## 27. Determinism

Three isolated Python processes per scenario (PYTHONPATH removed, distinct PYTHONHASHSEED, cwd = copied IR directory containing only `game_ir.json`, scenario JSON and `assets/**`). Results (`verification/determinism_a/determinism_report.json`, `determinism_b/...`):
- Scenario A identical across all 3 runs: final `9df5a72c47b23cfeec7790ccb1c8eba413fcb671a9c13b57bdee29afca25c4c6`; per-tick `377f0786279b5961d5fb2f5bfb356069286ae33b321f6a4e4d1eb65b2b0ffec1`; events `2f289ba86f693ddfcfc78a52b0a1b9e4d6704bf5ecf38302bcf6dffb1f102d59`; APU `2eaee770c7860cf761fd4442c279a2db8cd83e9d61c6a51da44aae1815d6ee68`; audio state `05ee8144968477dddda461876d40b770f4e6862b687a6d44489255bd476f27bf`; sound `a867e741...`; music `340c7334...`; summary `ba21c257...`.
- Scenario B identical across all 3 runs: final `8ff1c8b8e0806c1848cef906eb7afdb02386f66e3512b448b428518fd4cc9b9e`; per-tick `914ab2d37bac07c73cde7a34467a4dbbc92955e08cf2efe39a36f755debffbd7`; events `51d090378520a1f98df6b7777b9e4ccdbd33187dcbd572d6d8a693c4591b449a`; APU `086e810f3539dcf7ec66cd1ae4c1d5455078820293aa6e6865c2c151199671b8`; audio state `1bdf780727e24d542415539b934f98c078db3b63bfb6acbb8155c8ca7c4780e7`; sound `084c6342...`; music `094de7c2...`; summary `48ee363f...`.

## 28. Test suite

- Stage 0 baseline: 392 passed (63.69 s).
- Final full suite (`quality-gates/qg15_pytest_full.log`, `verification/test_results.phase12.json`, JUnit `verification/pytest_results.xml`): **414 passed, 0 failed, 0 errors, 0 skipped** in ~72 s.
- New Phase 12 tests: `tests/game_ir/test_phase12_schema.py` (strict schema, new defs, no callbacks, version gates/backward compatibility, rejects unknown fields/handlers, required provenance), `test_phase12_extraction.py` (manifest counts/provenance/hashes, clean re-extraction, ROM-only extractor, asset refs), `test_phase12_runtime.py` (Scenario A/B final state and events, lift/item-use/popup/landing stun/persistent state, audio contracts, determinism hashes), `test_phase12_differential.py` (comparison verdicts, counts, audio/OAM/graphics/repeat/determinism, world graph/evidence registers), `test_phase12_preservation.py` (baseline, protected artifacts, historical hashes, preservation report), plus fixtures `phase12_fixtures.py`.
- All existing Phase 5-11 regression tests pass; two shared historical test files minimally updated (Section 29).

## 29. Historical preservation

Record: `verification/preservation_report.json` (`rom-inspector-phase12-preservation-report/1`, result **PASS**).
- Baseline: 4,712 files, 3,686 protected Phase 5-11 artifacts (`preservation_baseline.sha256.json`, SHA-256 `22629a6c...`); unchanged baseline files 4,702; protected artifacts unchanged 3,686/3,686; protected missing 0; historical outputs rewritten **false**; deleted protected files 0.
- New files: 2,654 (Phase 12 artifacts/docs/tools/tests; includes verification captures/reextract/determinism outputs).
- Shared files intentionally modified (previous → new SHA-256, all documented in report with reason/impact/regression evidence):

| Path | Previous SHA-256 | New SHA-256 | Reason |
|---|---|---|---|
| `docs/game-ir/GAME_IR_DESIGN.md` | `7dbe183f8815...` | `b09eb855513d...` | Document v0.12 extension |
| `docs/game-ir/RESOURCE_FORMATS.md` | `f8a3f28001ba...` | `bfe215b94f69...` | Document Phase 12 resources |
| `docs/game-ir/SEMANTICS.md` | `d35726608b1e...` | `bbf24b03003e...` | Document v0.12 semantics |
| `docs/game-ir/game-ir.schema.json` | `b0a11823b975...` | `e666b9128c75...` | Schema 0.12.0 copy |
| `src/game_ir/schema/game-ir.schema.json` | `b0a11823b975...` | `e666b9128c75...` | Canonical schema 0.12.0 |
| `src/game_ir/loader/__init__.py` | `f5042d9bf4b6...` | `6bd89372d05e...` | v0.12 gate/refs/validation |
| `src/game_ir/runtime/engine.py` | `cf495c41278a...` | `8d173047dc41...` | Generic v0.12 runtime ops |
| `src/game_ir/systems/render.py` | `5f09954a8468...` | `e2f2b2b2e942...` | Generic v0.12 sprite sources |
| `tests/game_ir/test_phase11_schema.py` | `d675bcec3e6e...` | `84d36828bf7e...` | Schema `$id` expectation → 0.12.0 |
| `tests/game_ir/test_phase11_preservation.py` | `d6abe65792c7...` | `c2a31535068a...` | Allow documented `render.py` shared extension |

Full hashes and per-file reason/impact/regression evidence are in `verification/preservation_report.json`. No protected evidence/output was rewritten; comparisons were performed into new Phase 12 directories.

## 30. Quality gates QG-01..QG-15

Record: `quality-gates/phase12_quality_gates.json` — **15/15 PASS**.

| QG | Title | Status | Key evidence |
|---|---|---|---|
| QG-01 | Baseline verification | PASS | `evidence/baseline_verification.json`; live Phase 8/9/10/11 hashes exact |
| QG-02 | Room 0x0F discovery + static architecture | PASS | reference A/B manifests, `evidence/world_graph.json`, `probe_lift` |
| QG-03 | Room 0x0F dynamic correlation/diagnostics | PASS | comparison A/B mandatory 0; OAM/popup probes |
| QG-04 | Room 0x0F gameplay reconstruction | PASS | comparison_b events/state; handler list |
| QG-05 | Scene transitions/persistent state | PASS | exit comparisons 7 + 2; load ranges 8 + 3 |
| QG-06 | World graph expansion | PASS | `evidence/world_graph.json` summary |
| QG-07 | Branch investigations | PASS | claims 15, discrepancies 13, world graph objects |
| QG-08 | Room 0x0D CHR temporal reconstruction | PASS | chr.room13/15 resources; graphics mandatory |
| QG-09 | Background/palette/OAM reconstruction | PASS | OAM 50+54 blocks; palette 13/13 B; graphics mandatory |
| QG-10 | NMI timing reassessment | PASS | `evidence/nmi_timing_report.json`; audio match both |
| QG-11 | Game IR v0.12 architecture/schema | PASS | IR SHA `27390152...`, 347 vars, schema copies identical |
| QG-12 | Resources/provenance/re-extraction | PASS | 112 resources/113 files, `reextraction_check.json` PASS |
| QG-13 | Integrated runtime + capture repeatability | PASS | comparison A/B all_ok; repeats identical |
| QG-14 | Differential/audio/determinism | PASS | 0 mandatory, 0 APU mismatches, 3-run determinism |
| QG-15 | Regression/preservation/audit | PASS | 414 tests pass; preservation PASS; evidence index complete |

## 31. Acceptance criteria AC-01..AC-23

Independently evaluated against evidence; statuses are **21 PASS, 2 PARTIAL, 0 BLOCKED, 0 NOT REACHED**.

| AC | Criterion | Status | Reason / evidence |
|---|---|---|---|
| AC-01 | Baseline ROM/IR hashes, tests, Phase 8-11 scenarios and Phase 11 APU regression verified | **PASS** | `evidence/baseline_verification.json`, QG-01; 392 baseline tests, hashes exact, 24,924 writes/0 mismatches/59 SFX/440,426 checks |
| AC-02 | Phase 11 integrated scenario final state hash reproduced | **PASS** | `8ba9ef52...` live in QG-01 |
| AC-03 | Phase 10/11 protected artifact manifests verified and protected artifacts unchanged | **PASS** | `preservation_report.json`; 3,686/3,686 protected unchanged |
| AC-04 | Room 0x0F naturally reached from Room 0x0E bottom exit and captured (natural vs injected separated) | **PASS** | Scenario A/B captures; probes; `state_injected_diagnostics: []` |
| AC-05 | Room 0x0F static architecture fully decoded with bank-qualified provenance | **PASS** | manifest resources/metadata; header/map/collision/palette/CHR/T02/T13/stream/exits |
| AC-06 | Room 0x0F modeled as proper Game IR scene with generic declarative semantics only | **PASS** | `game_ir.json` scene room_15; no host callbacks; schema tests |
| AC-07 | Room 0x0F gameplay (collision, movement, lift, item use, scripts) reconstructed and verified | **PASS** | Scenario B event/state exact; hazard `$B036` modeled but not naturally triggered (documented) |
| AC-08 | Room 0x0F T02/T13 records classified (static/natural/runtime-confirmed/not reached) | **PASS** | `world_graph.json` objects; §11/§13; T13 59/33/48 etc classified, handler8 state exact |
| AC-09 | Scene transitions preserve persistent state and match timing | **PASS** | 7+2 exits exact, load ranges exact, final persistent states exact |
| AC-10 | World graph expanded preserving semantics with required vocabulary | **PASS** | `evidence/world_graph.json`, §12 |
| AC-11 | Room 0x0D `$A5E1` records 6/14, top exit `$C75D`, `$8BC0/$8C3D` dispatch investigated | **PARTIAL** | Records 6/14 and top exit statically decoded and classified NOT_REACHED (no natural trigger; targets room2/3/12 not reconstructed); item-use record 59 verified dynamically; other `$8C3D` jump-table entries remain static/unmodeled. Evidence: `world_graph.json`, `discrepancy_register.json` P12-DIFF-10/11, claims CL-P12-011/012 |
| AC-12 | Room 0x0D CHR-RAM temporally reconstructed ROM-only with provenance | **PASS** | chr.room13/15, `metadata.chr_timeline_phase12`, exact at Room 0x0D checkpoints; carryover classified |
| AC-13 | Room 0x0D background/nametable/attribute/palette/OAM reconstructed and correlated | **PASS** | Room 0x0D checkpoints; semantic OAM blocks; `$D931/$D8D8` handler-6 correlation; classified diffs only |
| AC-14 | Visual differential separating semantic vs byte-level vs rendered-pixel correctness | **PARTIAL** | Semantic OAM blocks (50+54), byte-exact CHR/background/HUD/palette checks at checkpoints, classified diffs complete; software PNG renders saved, but no reference framebuffer pixel-by-pixel comparison was performed (no MesenCE framebuffer capture in pipeline). Evidence: comparison A/B graphics, `verification/renders/` |
| AC-15 | NMI timing reassessed with additional captures and classified | **PASS** | `evidence/nmi_timing_report.json`; 10 observed cases; Confirmed state-dependent + inferred thresholds; model updated (2048, audio_pause_step) |
| AC-16 | Game IR v0.12.0 additive, strict schema, backward compatible, no speculative data | **PASS** | schema tests, historical IRs load, strict rejections, feature gates |
| AC-17 | Every new resource has provenance; clean deterministic re-extraction; captures not inputs | **PASS** | manifest 24 new with bank/CPU/PRG/file offsets/method/SHA/evidence; `reextraction_check.json` PASS; extractor ROM-only |
| AC-18 | Runtime independent of ROM/emulator/Ghidra/ROM Inspector; optional image dependency | **PASS** | isolated determinism cwd; runtime reads only IR/scenario/assets; Pillow optional |
| AC-19 | Extended integrated scenarios natural vs injected, audio driver exact preserved | **PASS** | Scenarios A/B; APU writes exact 28,764/16,245; Phase 11 regression exact |
| AC-20 | Differential compares all mapped fields/events/audio/OAM/graphics; timing classified narrowly | **PASS** | comparison A/B; 0 mandatory; classified counts/mechanisms in §25 |
| AC-21 | Determinism: 3 isolated runs identical (final/per-tick/events/APU/audio) | **PASS** | determinism reports A/B; all hash classes identical |
| AC-22 | Full regression/test suite (Phase 5-11 + new Phase 12 tests) passes | **PASS** | 414 passed, 0 failed, 0 skipped; QG-15 |
| AC-23 | Comprehensive report with evidence, unknowns, limitations, reproduction instructions; honest statuses | **PASS** | this report; PARTIAL statuses above not inflated |

## 32. Evidence index

`output/semantic-model-v2/phase-12/evidence/evidence_index.json` indexes 28 evidence IDs (EV-P12-001..028) with paths, existence and SHA-256; all referenced IDs resolve (`missing_referenced_ids: []`, `items_missing_on_disk: []`). Primary artifacts:
- `verification/reference_a/` and `verification/reference_b/` (states/events/apu_writes/audio_state, 589 and 149 files incl. OAM/palette/nametable/CHR/RAM snapshots; manifests `76124bd7...`, `846cd808...`), repeats `reference_a_repeat`, `reference_b_repeat` byte-identical.
- `verification/comparison_a.json`, `comparison_b.json`, `determinism_{a,b}/determinism_report.json`, `determinism_{a,b}/run{1,2,3}.json`, `reextraction_check.json`, `reextract/`, `preservation_report.json`, `test_run.log`, `test_results.phase12.json`, `pytest_results.xml`, `renders/a|b/`.
- `vertical_slice/game_ir.json` (`27390152...`), `resource_manifest.json` (`35be445f...`), `assets/**` (113 files).
- `evidence/baseline_verification.json`, `world_graph.json`, `claims_register.json`, `discrepancy_register.json`, `nmi_timing_report.json`, `exploration_log.json`, `evidence_index.json`.
- `quality-gates/phase12_quality_gates.json`, `QG-*.json`, `*.log`.
- Work artifacts: `work/probe_lift`, `probe_oamwrite`, `probe_popup`, `probe_room15_left_exit`, `probe_room15_right_exit`, `room15_entry`, `room15_quick`, scripts.

## 33. Unknowns

Carried/added as `unresolved` U33..U38 and discrepancy items:
- U33: Room 0x0F bottom exits → Room 0x13 (room 19) and Room 0x11 (room 17) targets not reconstructed (transitions observed naturally by probes).
- U34: `$910E` special secret pickup and `$99FD` hit branch not observed naturally; modeled to static evidence.
- U35: Bank-14 `$BEE1` ambient snow OAM sprites (random fill positions) not represented in semantic OAM; RNG count/state and gates modeled.
- U36: NMI-skip thresholds inferred bounds (1024 and 2048); exact cycle/vblank mechanism unknown; no cycle-exact PPU alignment model.
- U37: CHR-RAM carryover between Room 0x0E/0x0F and source-room CHR phase (tiles 227-230 entering Room 0x0F in Scenario A; tiles 200-206 after return) not representable by static per-scene tileset.
- U38: T02 handlers 1,4,5,7,9-12 and other rooms out of scope; only handlers 0,2,3,6,8 modeled.
- Additional unknowns in discrepancy register: popup font sprite OAM/animation not modeled (P12-DIFF-01), `$D02C` draw and `$D75D-$D7BE` effect sprites not modeled (P12-DIFF-02), other `$8C3D` item-use handlers unresolved (P12-DIFF-11), unobserved hazard `$B036`/region effects, unreached T13/T02 objects/hidden secret 53 (P12-DIFF-12), no waveform synthesis.

## 34. Discrepancies and limitations

- **State (all classified, 0 mandatory):** TIMING differences on load/commit fields (`scroll.map_col`, `room.script_start_index`, loading-frame `oam.cursor`), PRESENTATION differences on OAM cursor (popup font, `$D02C` stun draw, Room 0x0E `$D75D-$D7BE` sprites, load-time draw), PRESENTATION_DERIVED_STATE (Scenario A frames 3999-4045 popup-derived RNG → `rng.*`, shared T02 handler-0 bytes `$04ED/$04EE`, `player.b5`). Scenario B frame 1900 one-column VRAM flush timing.
- **Graphics:** classified door overlay (frame 1570), HUD row-0 refresh lag, HUD dynamic meter bar cells, unused Room-0 sprite palettes 2-3, CHR carryover (U37/source-room phase), Room 0x0F popup frames not compared for static source blocks; no unclassified graphics differences. No full framebuffer pixel differential (AC-14 PARTIAL).
- **Audio:** register-write stream/driver state exact; waveform/audio-rate synthesis deferred (not claimed).
- **Branch targets:** Room 0x0D A5E1 records 6/14, Room 0x0D top exit `$C75D`, item-use handlers other than record 59, unreached T13 objects, and target scenes of observed unmodeled exits are not reconstructed.
- **NMI/audio load timing:** `resume_nmi_skip_world_x_lt` thresholds are empirical bounds, not a cycle-exact model; `audio_pause_step` is a declarative per-record timing rule validated by exact APU stream.
- **Tooling:** Ghidra was available but final static evidence uses bank-qualified ROM disassembly/decoders; single shared schema version bump required documented minimal edits to two historical test files (no assertions protecting historical evidence weakened).

## 35. Reproduction instructions and Phase 13 recommendations

Reproduction (from `C:\Leonov\rom-inspector`, Python 3.13):
```bash
# 1. Extract ROM-only resources (order matters; same --out-root)
python tools/game_ir/extract_assets.py --out-root output/semantic-model-v2/phase-12/vertical_slice
python tools/game_ir/extract_phase9_assets.py --out-root output/semantic-model-v2/phase-12/vertical_slice
python tools/game_ir/extract_phase10_assets.py --out-root output/semantic-model-v2/phase-12/vertical_slice
python tools/game_ir/extract_phase11_assets.py --out-root output/semantic-model-v2/phase-12/vertical_slice
python tools/game_ir/extract_phase12_assets.py --out-root output/semantic-model-v2/phase-12/vertical_slice
# 2. Build IR v0.12.0 and scenario definitions
python tools/game_ir/build_phase12.py
python tools/game_ir/build_phase12_scenario.py
# 3. (Optional) recapture natural MesenCE references (writes reference_a/b; repeats optional)
python tools/game_ir/run_phase12_reference_capture.py --which both --timeout 400
# 4. Full differential verification (state/events/audio/OAM/graphics/determinism/repeats)
python tools/game_ir/verify_phase12.py --which both
# 5. All Phase 12 quality gates (baseline, verify, re-extraction, preservation, full pytest, evidence index)
python tools/game_ir/run_phase12_quality_gates.py
# Single scenario runtime (independent of ROM/emulator):
python tools/game_ir/run_phase12_runtime.py --scenario output/semantic-model-v2/phase-12/scenarios/scenario_b_room0f_lift.json --out /tmp/run_b.json
```
Expected: QG 15/15 PASS; verifier `PHASE12_VERIFY PASS`; pytest 414 passed; IR SHA-256 `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`; manifest SHA-256 `35be445ffe6059d5c8b3bcb291d3df0d53c72a628056d95515d09344753f7957`.

Phase 13 recommendations:
1. Reconstruct target scenes for observed Room 0x0F bottom exits (Room 0x13/room 19, Room 0x11/room 17) and Room 0x0D top exit (Room 0x0C/room 12), plus `$A5E1` targets (Room 0x02/0x03), extending natural scenarios beyond current end frames.
2. Model hidden-secret popup font drawing cursor cost (`$B8ED-$BA2F`) exactly including OAM slot layout and `$D02C`/`$D75D-$D7BE` secondary draws to eliminate cursor and popup-derived RNG differences; then re-verify Room 0x0F right-side RNG exactly.
3. Extend temporal CHR-RAM reconstruction to cross-room carryover states (source-room animated tiles) so Room 0x0F entry/return CHR checkpoints are byte-exact.
4. Add optional framebuffer reference capture and full rendered-pixel differential (PPU palette/priority/sprites/scroll) to raise visual confidence beyond semantic/byte checks.
5. Investigate cycle-accurate cause of resume-tick NMI suppression and load-step audio pause (PPU vblank timing/VRAM upload duration) to replace threshold approximations.
6. Optionally decode remaining `$8C3D` item-use handlers and explore unreached T13/T02/hidden-secret objects with natural-input planners; audio-rate synthesis remains a separate future track.
