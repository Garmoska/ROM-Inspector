# Phase 11 Holistic Report — World Graph Expansion, Room Script Generalization and Audio Reconstruction

**Project:** DIZZY NES independent reconstruction (`c:\Leonov\rom-inspector`)
**Game IR version:** 0.11.0 (additive over 0.8.0 / 0.9.0 / 0.10.0)
**Overall result:** **PASS** — 15/15 Quality Gates PASS, 23/23 Acceptance Criteria PASS, 392/392 tests PASS
**Required report path:** `docs/phase-11/PHASE11_HOLISTIC_REPORT.md`

---

## 1. Executive Summary

Phase 11 completed all three workstreams autonomously and delivered a valid, strict Game IR v0.11.0 with executed differential verification against a fresh natural-input MesenCE reference capture.

- **World graph / natural reachability:** natural input was extended beyond the Phase 10 exploration boundary through Room 0x0E → Room 0x0D top exit (`$C763`), Room 0x0D bottom exit (`$C760`) back to Room 0x0E at a different world X, twice, reaching the Room 0x0E right side. New natural observations: T13 record 7 pickup (frame 2857), T02 handler-2 entry 61 param 9 (frame 2888), handler-3 entry 62 param 9 (frame 3174), handler-0 entry 58 param 29 meter bonus (frame 3511–3530), Room 0x0D handler-6 moving meter platform (entry 53 param 3, meter adds at frames 2356/2361/2366), and the Room 0x0E bottom exit to Room 0x0F (observed naturally in probes frames 1843–1857, scene not reconstructed). The machine-readable world graph records 11 edges (4 modeled, 7 observed-unmodeled or static unresolved) with provenance and reachability classifications.
- **Auxiliary room scripts:** the `$A790`-style stream was decoded as a dispatcher (`$F482-$F4AF`) of two-byte handler pointers in bank 1 with handler-owned parameter bytes and a `00 00` terminator. Rooms 0, 0x0E and 0x0D declare data-driven `room_script_stream` entries executed by `room_scripts_tick`; seven evidence-backed kinds cover meter objects (`$F4E1`→`$87E4`), B8C5 ambient, `$9390` overlap cooldown, `$AE0B` region hazard, T13 scan (`$8966`) and presentation-only `$F4B8`/`$BDE3`. No Python callbacks exist in the IR.
- **Audio:** the bank-8 APU driver (`$93A2-$9961`) is reconstructed as a deterministic, ROM-free `ApuDriverCore` operating on the `$0300-$03D5` state page. The model reproduces **24,924 filtered APU register writes** for `$4000-$4015` (excluding OAM DMA `$4014` and controller `$4016/$4017`) across frames 900–3600 with **0 mismatched frames**, and **163 driver-state variables × 2,702 frames = 440,426 checks** with **0 mismatches**. Sound event contract is exact: 59 `$F98D` calls (SFX 9 ×16, 12 ×3, 15 ×1, 19 ×38, 20 ×1), deferred Song 8 request, initial Song 11 state. Waveform/audio-rate synthesis is explicitly deferred and not claimed.

**Verification headline:** 126 direct + 2 u16 mapped RAM variables + score, 348,558 field-tick checks; 16 raw mismatch field-ticks, all classified `TIMING_DIFFERENCE` (13 `scroll.map_col` load-streaming ticks, 3 `room.script_start_index` exit-commit scan ticks); **0 mandatory unclassified mismatches**. Three isolated processes produced byte-identical final state hash `8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8`.

## 2. Phase 11 Objectives and Scope

Workstream A expanded natural exploration of Room 0x0E (right-side objects, T02 entries 55–58/61–62, T13 records 7/26/52, alternate exits) and produced a structured world graph. Workstream B investigated and generalized the auxiliary room-script stream (`$A790`-style; `$87E4`, `$9390`, `$AE0B`, `$F4B8`) into data-driven IR. Workstream C promoted audio from event observations to a driver/channel state and APU register-write model for Song 8, Song 11, SFX 9, 12, 15, 19 while preserving the exact event contract; waveform synthesis was to be implemented only if justified by evidence. Stage 0–9 requirements (baseline, capture, verification, preservation, evidence registers, reporting) were executed in full.

Out of scope by design: waveform synthesis, unreached Room 0x0F scene reconstruction, Room 0x0D background/CHR rendering, T13 item-use jump table `$8C3D`, T02 handlers 1/4/5/7–12, and unobserved branches (explicitly classified).

## 3. Repository and Baseline State

- Repository: `c:\Leonov\rom-inspector` (not a git repository; preservation is hash-manifest based).
- ROM: `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
- Stage 0 baseline manifest: `output/semantic-model-v2/phase-11/preservation_baseline.sha256.json` (schema `rom-inspector-phase11-preservation-baseline/1`, SHA-256 `a31af90e31ae7d4ddefd93d35e9b08751346a7530d341d92b2957b7c1d9f237c`), **3,440 files** hashed, **2,417 protected Phase 5–10 output artifacts** (Phase 5: 19, Phase 6: 18, Phase 7: 145, Phase 8: 232, Phase 9: 594, Phase 10: 1,409).
- Historical Game IR hashes (unchanged): Phase 8 `3a26c61e2bfdfb578df347dd01cd09dfd11d093c65e220b9b14c04780325f72a` (0.8.0), Phase 9 `72ba7408a3f7e482b35f94bb7f92796e4b3d50a53f504808804fbd1e24ceade3` (0.9.0), Phase 10 `954a440d5a02da82fd7512b0bac219c66e6c6b71d68790ac57441eaf7868df57` (0.10.0).
- Protected Phase 10 report `docs/phase-10/PHASE10_HOLISTIC_REPORT.md` SHA-256 `c6c0d5b4204b4e8f5e73aa8b5115652aac4a4ea9ff06870aa7c22d90efba7494`; historical reports were not rewritten.
- Pre-existing unresolved/differences inspected: Phase 10 U05/U18 (audio waveform), U19 (auxiliary scripts, resolved in v0.11), U04 (stale, resolved), plus P10-DIFF/Room 0x0D presentation differences.

## 4. Environment and Tool Versions

- OS: Windows 11 Pro 10.0.26300 (platform `Windows-11-10.0.26300-SP0`), Shell: PowerShell/Bash.
- Python 3.13.14; `jsonschema` 4.26.0; `pytest` 9.1.1; `Pillow` 12.3.0.
- MesenCE 2.2.1 headless at `../mesence-recon/dist/mesen-nightly/Mesen.exe`, executable SHA-256 `ad982b4613e8847bff695d4c71b236a46fa46da1f09b3daaf0b20d7ecf2645ec`, used only for reference capture and probe instrumentation. The independent runtime has no ROM/emulator/Ghidra/ROM Inspector dependency.
- Capture script template: `tools/game_ir/capture_phase11.lua.tmpl`, SHA-256 `e1121da6a8899556a8957f620786e0759686f85408cb3d3d8a21fff8b655c4b8`.

## 5. Baseline Reproduction Results

Stage 0 and final QG-01/QG-15 reproduction (commands and hashes recorded under `output/semantic-model-v2/phase-11/quality-gates/`):

| Baseline | Command | Result | Hash |
|---|---|---|---|
| Phase 8 | `python runtime/run_vertical_slice.py --headless` | exit 0, 250 ticks | `33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140` |
| Phase 9 | `python runtime/run_phase9.py --headless` | exit 0, 850 ticks | `659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358` |
| Phase 10 | `python runtime/run_phase10.py --headless` | exit 0, 2001 ticks | `fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37` |
| Baseline tests | `python -m pytest -p no:cacheprovider --override-ini addopts= -q` (at Stage 0) | **364 passed** | `output/semantic-model-v2/phase-11/preservation_baseline.sha256.json` |
| Final tests | same command at Phase 11 completion | **392 passed, 0 failed, 0 skipped** (63.76 s) | `verification/test_results.phase11.json`, `verification/pytest_results.xml` |

No unexplained baseline regression was encountered. The only pre-existing test interaction was the Phase 10 version-gate test expecting `0.11.0` to be rejected on a v0.10-shaped document; v0.11 enforces a version feature gate (`extensions.phase11` + `audio.driver`) so v0.10-shaped documents labelled 0.11.0 are still rejected while real v0.11 documents load, and the existing test passes unchanged.

## 6. Natural-Input Exploration Methodology

MesenCE headless deterministic Lua capture drives only controller input windows (`inputPolled`), never RAM/PC injection. All evidence is natural input from power-on boot (Start 620–623, Start 820–823) into the canonical frame-899 interactive state. Exploration proceeded through probes (`probe_topexit*`, `probe_loop*`, `probe_botexit`, `probe_back15`, `probe_h6`, `probe_rs1..6`) recorded under `output/semantic-model-v2/phase-11/work/`. The final 2,701-tick scenario (frames 899–3600) contains 41 input windows (`tools/game_ir/build_phase11_scenario.py`, `vertical_slice/scenario.json`, SHA-256 `4d7d92b42007e07025f0d534147c884f8ee98077f26e466a0af4c0555ccb5a8b`). No state-injected diagnostics were used; `natural_vs_injected.state_injected_diagnostics` is empty in the world graph. Capture output includes per-frame state (`states.ndjson`), hooked events (`events.ndjson`), APU writes (`apu_writes.ndjson`), driver RAM per frame (`audio_state.ndjson`) and 62 checkpoint snapshot sets (OAM/palette/nametables/CHR). Repeat capture was byte-identical for all four streams (`states` `fc58310a…113`, `events` `a5b70204…` full hashes in `comparison_results.json`).

## 7. Room 0x0E Exploration Findings

- The room loop is natural: Room 0x0E top exit (frame 1979) → Room 0x0D; Room 0x0D bottom exit (frame 2094) → Room 0x0E at world X 654; second Room 0x0E top exit (frame 2279) → Room 0x0D; second bottom exit (frame 2522) → Room 0x0E right side (world X 1454, y 30). From there natural right/left/ramp/jump input lands on the right platforms y120 and y56.
- **T13 record 7** (x1320, y104) was naturally picked up at frame 2857 (tick 1958) via B; persistent byte `$05F3` changed 104→0, queue B0 record cross-check = 4, SFX 12 requested. Records 26 (x2372, y104) and 52 (x2380, y240) remain `NOT_REACHED` with persistent bytes `$0652=104`, `$06D4=240` unchanged.
- **T02 handler 0** entries 54–58: entry 58 (param 29) overlap produced meter +20 and an SFX 19 chain at frames 3511–3530; entries 55/56/57 were not individually reached in the final natural budget (`NOT_REACHED`; static table entries and state covered).
- **T02 handlers 2/3 parameter 9**: entry 61 (handler 2, param 9) overlapped at frame 2888 (tick 1989, flag word `$077A` → `0xDF`) and entry 62 (handler 3, param 9) at frame 3174 (tick 2275, flag word → `0x9F`); both caused score increments and SFX 9 chains (frames 2928–2984 and 3240–3296).
- **Hidden secret** triggered naturally during the left climb at frame 1812 (tick 913): bank13 hidden-secret overlap awarded score +10 and SFX 20; availability bytes matched every tick.
- **Room 0x0D handler-6 entry 53 param 3**: shared state `$04EF-$04F2` verified tick-exact; meter adds +6 at frames 2356, 2361, 2366 (SFX 19 chains through frame 2371).
- **Alternative exit**: Room 0x0E bottom exit (`$C766`) naturally entered Room 0x0F in probes `probe_botexit` (frame 1843 commit, C500 1844, 888D 1857) and `probe_loop2` (frame 2728); Room 0x0F is not reconstructed.

## 8. World Graph and Transition Model

`output/semantic-model-v2/phase-11/evidence/world_graph.json` (schema `rom-inspector-phase11-world-graph/1`, SHA-256 `207c60a0088643a203ff6dbef2e4ab662bd801189deb60444e6ceb318dfa6951`) records rooms (3 modeled + Room 0x0F observed-not-modeled + static Room 12/2/3), objects by room, all edges with reachability classifications and evidence, and explicit natural-vs-injected separation. Classes used: `dynamically_observed_natural`, `dynamically_observed_natural_phase10`, `dynamically_observed_natural_scene_not_implemented`, `dynamically_observed_natural_diagnostic_probe`, `statically_defined_unobserved`, `unresolved_static_stub_unobserved`, `NOT_REACHED`.

| Edge | Type | Source → target | Trigger / record | Observed frames | Runtime ticks | Modeled / reachability |
|---|---|---|---|---|---|---|
| room0_to_room0e_scripted | scripted `$A5E1[0]` | 0 → 14 | x430 y170, spawn 720/184 | 1571, 1585 | 672 | yes / dynamically observed natural |
| room0e_to_room0_scripted | scripted `$A649[8]` | 14 → 0 | x720 y184, spawn 430/176 | 2701, 2717 (Phase 10) | 1802 | yes / dynamically observed natural (Phase 10) |
| room0e_top_to_room13 | exit-list top `$C763` | 14 → 13 | y<28, 13-tick load | 1979, 1992, 2279, 2292 | 1080, 1380 | yes / dynamically observed natural |
| room13_bottom_to_room0e | exit-list bottom `$C760` | 13 → 14 | y≥190, 13-tick load | 2094, 2107, 2522, 2535 | 1195, 1623 | yes / dynamically observed natural |
| room0e_bottom_to_room0f | exit-list bottom `$C766` | 14 → 15 | y≥190, scene absent | probe 1843–1857; loop2 2728 | — | no / observed natural, scene not implemented |
| room0f_to_room0e_probe_back15 | observed return probe | 15 → 14 | natural probe return | 1900, 1913 | — | no / diagnostic probe observation |
| room13_top_to_room12 | exit-list top `$C75D` | 13 → 12 | y<28 | none | — | no / statically defined unobserved |
| room13_scripted_6_to_room2 | scripted `$A5E1[6]` | 13 → 2 | x1904 y136, flag 6 | none | — | no / statically defined unobserved |
| room13_scripted_14_to_room3 | scripted `$A5E1[14]` | 13 → 3 | x1136 y152, flag `$FF` | none | — | no / statically defined unobserved |
| room0_top_special_255 | exit-list stub `$C73C` | 0 → 255 | threshold 65535 | none | — | no / unresolved static stub |
| room0_bottom_special_122 | exit-list stub `$C73F` | 0 → 122 | threshold 65535 | none | — | no / unresolved static stub |

Exit-list semantics: top trigger `screen_y < 28` (jump anim states 3–5 require `<20`), bottom trigger `screen_y ≥ 190`; commit adds/subtracts `$A0` from screen Y, clears scroll fine, runs `$F8E6` visit reward and deferred song request (`$84D7-$84E6`), and begins a **13-tick** load (vs 14 for scripted transitions). `scene_load_apply_header` applies the `$C500` old/new start-coordinate delta to `world_x`. The resume tick after an exit load skips input sampling/frame increment/scroll/player_update while running scripts/T02/hidden secrets; input holds the previous raw value (observed frame 2536 raw=1 before dropping at 2537). At frame 2108 (first Room13→Room14 return, commit world_x 526) the original NMI does not execute at all (`$D427` absent, no APU writes, audio state frozen), unlike resumes at frames 1993/2293/2536 (incl. world_x 1326). This is modeled declaratively by exit record field `resume_nmi_skip_world_x_lt: 1024` and `loader.nmi_skip`; the threshold is inferred from one observed skip and documented as `P11-DIFF-03`.

## 9. T02 Reconstruction Findings

- **Dispatch/generic handlers:** handler 0 (`$919E`, table `$8AB3`) remains `oscillating_meter_object`; handlers 2/3 (`$9365`/`$93CA`, tables `$8BA0`/`$8C18`) remain `overlap_toggle_object`. Room 0x0E entries 54–58/59–62 and Room 0x0D entries 44–53 use the same parameterized records (no per-entry hardcoded functions).
- **Handler 0 entry 58 (param 29)**: executed as a declarative meter-bonus stream object; overlap at frame 3511 starts meter +20 and SFX 19 requests; final `meter.value=20`, `meter.display=20`; matched reference every tick. Entries 55/56/57 remain `NOT_REACHED`; their table records and state slots match static evidence.
- **Handlers 2/3 param 9 (entries 61/62)**: verified as shared overlap-toggle behavior with `$F917`-style flag bit set in `$077A` (handler-2 entry 61 bits 3/4, handler-3 entry 62 bits 5/6) and `$F81A` overlap at world X/screen Y from table `$8BA0/$8C18`, producing `917A`-equivalent runtime events (`t02.object_triggered`) at ticks 1989 and 2275 and the observed score/SFX 9 sequences.
- **Handler 6 (`moving_meter_platform`, init `$969A`, body `$9734`, table `$8E94`, 16 × 8-byte records)**: Room 0x0D entry 53 param 3. X-16 state bytes `$04EF-$04EF`, direction `$04F1`, timer `$04F2`; visibility from player world-X high byte; movement every 4 ticks (timer expiry) with clamp only on interval completion; `$F81A` overlap box `(x+8, screen_y+8, half 9, y_extent 26)`; meter +6 at frames 2356/2361/2366. `t02_init_handlers` on load step 1 models handler-6 init and the shared `$D5` state-pointer residue. State exact every tick.
- **Not modeled:** handlers 1, 3? (modeled), 4, 5, 7–12 and the T13 item-use jump table `$8C3D/$8BC0` (out of scope, no observed reach).

## 10. T13 Reconstruction Findings

- T13 persistent record array semantics were corrected during Phase 11: byte at `$05CD + 5*record + 3` holds the record's screen-Y while active and is cleared to 0 on pickup (`$F2B0`/`$888D`); the runtime variables `t13.record_XX_active` now carry these raw bytes (e.g. record 7 = 104, record 18 = 30, record 51 = 240) and are compared against reference memory every tick (8 records × 2,702 frames = 21,616 checks, 0 mismatches).
- **Record 7**: natural B pickup frame 2857 (`F2B0`/`8B22`), SFX 12, queue B0 record index 4 cross-check passed; byte cleared 104→0 and remained 0 across subsequent Room 0x0D/0x0E loads. Shares the generic T13 collectible path with Phase 10 record 9 (key, pickup frame 1231).
- **Records 26, 52 (Room 0x0E), 18, 51 (Room 0x0D)**: declared with generic collectible metadata (record index, world X/screen Y, tile base, `$F2B0`-style active byte), persistent bytes unchanged in the scenario, classified `NOT_REACHED`; no reachability or item-use claim is made.
- Rendering/CHR-RAM for T13 objects stays presentation-only; pickup/gameplay semantics are not conflated with graphics. Room 0x0D rendering is excluded (`U27`/`P11-DIFF-04`).

## 11. Auxiliary Room-Script Static Analysis

The `$A790`-style stream is a per-room descriptor byte stream located at Room 0 `$9FDC`, Room 0x0E `$A790`, Room 0x0D `$A75B` (bank 1). Fixed dispatcher `$F482-$F4AF` reads a two-byte handler pointer from bank 1, sets the active bank, and jumps via `($001C)`; handlers consume their own parameter bytes; `00 00` terminates the stream. Fixed shims: `$F4E1` reads 3 parameter bytes and jumps to bank 1 `$87E4` (meter bonus objects); `$F4B8` reads 1 parameter byte and jumps to bank 8 `$B8A3` (OAM priority pass). Handler identities from disassembly/runtime: `$87E4` meter bonus sprites/meter; `$B88B-$BA4B` B8C5 ambient state machine; `$9390` ambient overlap cooldown + SFX 6 conditions; `$AE0B-$AE9E` region meter effect around world X 1300 (hazard dx<3; unobserved prize/score/timer branch); `$8966-$8A62` T13 slot scan/collectibles; `$F4B8/$B8A3` OAM attribute priority bit pass; `$BDE3` room-ready banner. Static addresses were validated against mapper-aware bank resolution (bank 1 switchable, bank 8 driver/data, fixed bank 15 `$C000`). Records are bounded by the `00 00` terminator, executed in stream order once per normal frame after T02 dispatch.

## 12. Auxiliary Room-Script Dynamic Analysis

Reference hook counts over frames 899–3600 (natural capture): `87E4` 9,182 calls / 2,632 frames; `B88B` 2,632; `8966` 2,632; `9390` 2,799 calls / 2,417 frames; `AE0B` 1,629 frames; `F4B8` 1,959 frames; T02 hooks `919E` 9,795, `9365` 4,591, `93CA` 4,591, audio `93A2` 2,701, `969A` 9,969, `9734` 2,851. Runtime execution window for stream scripts equals reference `B88B`/`8966`/`87E4` frame sets exactly (normal non-loading ticks plus scripted-transition commit frame 1571; not on load-ready ticks). `$9390` conditions execute on Room 0x0E/0x0D ticks but the overlap/SFX 6 trigger was **not** observed (`F98D` id 6 count = 0, `ambient.cooldown` max = 0). `$AE0B` executed without triggering its dx<3 hazard (`script.ae0b_timer` max 0, no player mode-1 tick); prize branch remains unobserved. Presentation-only `$F4B8`/`$BDE3` produce no mapped gameplay state and are documented as no-ops in `room_scripts_tick`. All script state variables compared every tick match the reference.

## 13. Generic Room-Script IR Design

Each scene carries a declarative `room_script_stream` with an ordered list of entries (`handler_cpu`, `kind`, `parameters`, `evidence`). The v0.11.0 IR contains streams of length 5 (Room 0), 9 (Room 0x0E), 8 (Room 0x0D). Kinds: `room_ready_banner`, `meter_bonus_object`, `ambient_b8c5`, `t13_slot_scan`, `ambient_overlap_cooldown`, `region_meter_effect`, `oam_priority_pass` (presentation-only). `room_scripts_tick` is a single instruction with nested declarative configs per kind (`meter`, `ambient`, `t13`, `cooldown`, `region`, `presentation`) and no host-language callbacks or expressions. Parameters are plain integers/variable names; semantics are implemented once per named kind in the Python runtime. This is the smallest reusable abstraction supported by the observed stream structure; handlers with fundamentally different semantics are declared as distinct kinds.

## 14. Audio Driver Static Analysis

Bank 8 `$93A2-$9961` is a four-channel music/SFX sequencer with fixed-bank wrappers: song API `$EFF0-$F003` (sets `$0300` request byte; writes `$4011=0`, `$4015=$0F`), SFX API `$F98D-$F9AD` (fixed SFX table `$F9AE`, fallback `$F9C3`; updates `$03D5` last SFX and channel SFX override state), NMI dispatch `$D4E9-$D518` (bank 8 select, deferred song countdown `$03D0/$03CF/$03CE`, `JSR $93A2`). Driver state page is `$0300-$03FF`: globals `$0300` request, `$0332` tempo reload, `$0333` tempo counter, `$03CE` current song, `$03CF` pending/desired song, `$03D0` countdown, `$03D5` last SFX; four channels share a 39-field record at offsets 0/4/8/12 covering track/pattern offsets, duration counters, instrument, note/period bytes, arpeggio, vibrato, bend, envelope/fade/release and SFX save/override fields. Bank 8 tables: channel song pointer low/high (`$899A` region), pattern pointers, tempo, period low/high, arpeggio pointers/sequences (`$997A`/`$9990`), pattern region (`$9CF8`, 4,281 bytes), music/SFX instruments (`$ADB1`/`$9C32`), SFX fixed request table (`$FF00`/fixed `$F9AE`). All addresses were revalidated against current ROM banks (bank 8 switchable via `$C012`, fixed bank 15 at `$C000`). Static notes: `work/bank8_driver.asm`.

## 15. Audio Capture and Dynamic Findings

Reference capture hooks recorded `$F98D`, `$EFF0`, `$93A2`, `$D3F4`, `$E327`-equivalent state bytes and all APU register writes (`$4000-$4017`) per frame; `audio_state.ndjson` stores `$0300-$03D5` every frame. Findings: boot `$EFF0` song 1 at frame 307 (silenced by 899), song 0 frame 620, song 11 frame 845; deferred Room 0x0E request sets desired song 8 at frame 1571 (tick 672) with countdown 120 and `$EFF0` fires at frame 1691 (tick 792), matching Phase 10/11 runtime. Frame 899 has 7 driver writes already embodied in the derived initial state; frames 900–3600 contain 24,924 filtered writes. Reference replay against Phase 10 capture also remains exact (no Phase 10 event/state regression; full suite passes). The initial driver state was derived statically from ROM tables and the boot warmup timeline (frames 341, 343–899 skipping 342; EFF0 at 307/620/845) without copying capture bytes; frame-899 state matches `audio_state.ndjson` in all 163 mapped variables.

## 16. Song 8 and Song 11 Reconstruction

- **Song 8:** requested by the deferred room-request mechanism on entering Room 0x0E (desired=8, countdown=120 at tick 672), processed by `audio_deferred_song_tick` + NMI (`$EFF0` request event at tick 792/frame 1691). Driver/channel state and register stream for the song are exact through the full scenario (songs remain current=8 at final tick; `desired=8`, countdown 0).
- **Song 11:** active at the canonical frame-899 initial state (driver state derived from boot warmup; 7 frame-899 writes represented in initial state), continuing until the Room 0x0E request switches to song 8 at tick 792; its channel/register behavior before the switch matches the reference at every frame. The room-return request for song 11 (Phase 10 mechanism, frame 2821/tick 1922) is not triggered in this 2,701-tick route because the scenario ends before the return transition; the Phase 10 scenario separately verifies that request, and the v0.11 deferred-song instruction preserves it.

## 17. SFX 9, 12, 15, and 19 Reconstruction

| SFX | Role in scenario | Reference calls | Runtime calls | Event/register status |
|---|---|---|---|---|
| 9 | T02 handler-2/3 param 9 score reward chains (frames 2928–2984, 3240–3296) | 16 | 16 | exact request timing/id; register stream exact |
| 12 | T13 pickups (record 9 tick 332, item use tick 576, record 7 tick 1958 / frame 2857) | 3 | 3 | exact; register stream exact |
| 15 | Room 0 → Room 0x0E scripted transition (tick 672 / frame 1571) | 1 | 1 | exact; register stream exact |
| 19 | Meter display/handler-6 adds (16+2 duplicate ticks at frames 2356–2371) and entry 58 bonus chain (20 frames 3511–3530) | 38 | 38 | exact including duplicate same-tick calls; register stream exact |
| 20 (additional) | Hidden-secret reward frame 1812/tick 913 | 1 | 1 | exact; register stream exact |
| 6 (additional) | `$9390` cooldown path | 0 | 0 | unobserved; not claimed triggered |

## 18. APU Register-Level Model

`ApuDriverCore` (`src/game_ir/systems/audio_driver.py`) is a pure deterministic implementation over a 256-byte state page. It reproduces: channel tick/loop, tempo counter/reload, pattern command fetch, note setup, instrument loading, envelope progression, arpeggio sections, vibrato sections, bend, SFX request dispatch (`$F98D`), SFX channel override and restoration (`saved_instrument`, `saved_slide_delay`, `saved_arp_active`), and per-frame APU writes. For frames 900–3600 the runtime emits **24,924** `apu.register_write` events matching the filtered reference stream exactly (0 mismatched frames). Register write counts: `$4000` 2700, `$4001` 116, `$4002` 1093, `$4003` 116, `$4004` 2716, `$4005` 199, `$4006` 2706, `$4007` 1940, `$4008` 2701, `$4009` 326, `$400A` 2701, `$400B` 326, `$400C` 2760, `$400D` 254, `$400E` 1309, `$400F` 258, `$4011` 1, `$4015` 2702. Driver RAM state matches at all **440,426** variable-frame checks (163 variables × 2,702 frames). Frame 899's 7 historical driver writes are already applied in the initial state (state equality verified); comparison of the write stream starts at frame 900 (tick 1).

## 19. Waveform Synthesis Status and Limitations

Waveform/audio-rate synthesis (oscillator/noise/LFSR clocking, envelope timing at sample level, mixer output) is **NOT IMPLEMENTED and NOT claimed**. The verified boundary is sound event generation → deferred request processing → music/SFX dispatch → channel state transitions → APU register writes. No timbres or sampling rates are invented. `audio.waveform_status` and `U25`/`U05`/`U18` declare this limitation; the independent runtime needs no audio output library.

## 20. Game IR v0.11.0 Schema and Migration

`vertical_slice/game_ir.json` (SHA-256 `9eaa2d15372ffad9f97cc544bc739ee64f8ead5bb9f1df66ee9affd081a4d363`, 396,029 bytes, `ir_version: 0.11.0`) has 320 variables, 22 procedures, 3 scenes (`room_0`, `room_0e`, `room_13`), 39 tables, 4 tilemaps, 3 files, 6 audio resources, 28 unresolved records. Schema `docs/game-ir/game-ir.schema.json` = `src/game_ir/schema/game-ir.schema.json` ($id `https://rom-inspector.local/schemas/game-ir/0.11.0/game-ir.schema.json`, Draft 2020-12, strict `additionalProperties: false`); validated with 0 schema errors and 0 semantic reference errors. Additive constructs: `audio_driver` (globals, 4 channels × 39 field bindings, table ids, base CPU addresses), `room_script_stream`/`room_script_entry`/`room_script_parameters`, `exit_lists`/`exit_list`/`exit_record` (optional `load_ticks`, `resume_nmi_skip_world_x_lt`), `t02_init_handler`, `moving_meter_platform`, instructions `audio_driver_tick`, `room_scripts_tick`, `exit_transition_check`, `hidden_secrets_tick`, `t02_init_handlers`, optional fields on `scene_load_apply_header` (`adjust_world_x`, `world_x_var`), `audio_deferred_song_tick` (`song_request_var`), `scene_load_tick` (`short_load_var`), `scene_load_ready` (`short_load_var`, `exit_resume_var`), `exit_transition_check` (`scroll_fine_var`, `short_load_var`, `nmi_skip_var`), enum additions (`verified_extension`, `NOT_IMPLEMENTED`, `NOT_REACHED`). Migration is additive/copy-on-build: v0.11 is built from the unchanged v0.10 IR plus ROM-extracted data; no historical file is rewritten. Loader accepts `0.8.x–0.11.x`; a `0.11.x` document must declare `extensions.phase11` and `audio.driver`, so a v0.10-shaped document mislabelled 0.11.0 is rejected. v0.8/v0.9/v0.10 documents validate and execute unchanged (tests + baseline hashes).

## 21. Resource Provenance and Hashes

`vertical_slice/resource_manifest.json` (schema `rom-inspector-phase11-resource-manifest/1`, SHA-256 `d12b61641da19528e806d5c968d3fdcdd707707da0ba9bd982002fa0c9a4fbba`) has **88 resources / 89 files**: 44 inherited Phase 8/9/10 resources byte-identical + 44 Phase 11 additions. Every resource includes source ROM SHA-256, bank, CPU address, decoding method, payload SHA-256, evidence references, completeness/confidence; numeric-offset records include both bank-relative PRG offset and file offset (+16-byte header). Additions cover bank-8 audio tables/pattern region (4,281 bytes `$9CF8`), `audio.sfx_6`/`audio.sfx_19` descriptors, `metadata.audio_driver`, Room 0x0D tilemap/collision/raw/palettes/metadata, three auxiliary script streams + metadata, T02 handler-6 table (`table.t02_handler6_meters`, 16×8 `$8E94`), hidden-secret tables (`table.secret_rooms/x_lo/x_hi/y`, 211 bytes from bank13 `$B3CC/$B49F/$B572/$B645`) as listed in RESOURCE_FORMATS §21. Clean re-extraction with `extract_assets.py`, `extract_phase9_assets.py`, `extract_phase10_assets.py`, `extract_phase11_assets.py` into a fresh directory reproduced the manifest and all binary/JSON payloads byte-for-byte (`verification/reextraction_check.json`: PASS; `capture_bytes_used_as_reconstruction_input=false`).

## 22. Independent Runtime Architecture

The Python runtime (`src/game_ir/`) loads JSON and validates schema/semantic references; `Engine` executes declarative instructions with fixed-width integer semantics (`resource_manager`, `renderer` optional for presentation). Phase 11 adds `src/game_ir/systems/audio_driver.py` (`ApuDriverCore`, pure standard-library dataclasses/typing, no file/OS/emulator access) and engine ops for audio driver, room scripts, exit lists/loads, hidden secrets and T02 init. `runtime/run_phase11.py --headless` runs the scenario without ROM/emulator (prints final state hash and event summaries); `tools/game_ir/run_phase11_runtime.py` runs a scenario from a self-contained IR directory. Three isolated processes executed from a copied IR directory containing only `game_ir.json`, `scenario.json`, `assets/**`, with `PYTHONPATH` removed and distinct `PYTHONHASHSEED` values, produced identical outputs. Headless execution requires only the Python standard library plus `jsonschema` for validation; Pillow is optional for PNG render only.

## 23. Integrated Scenario

`vertical_slice/scenario.json` (`rom-inspector-phase11-scenario/1`, scenario_id `room0e_room0d_right_side_scripts_audio`) spans 2,701 ticks (reference frames 899→3600). Natural input prefix lands the key/door and enters Room 0x0E (frame 1571), climbs the left route, loops Room 0x0E→Room 0x0D→Room 0x0E twice (frames 1979/1993, 2094/2108, 2279/2293, 2522/2536), traverses the right platform, picks T13 record 7 (frame 2857), overlaps T02 entries 61 (2888) and 62 (3174), and finishes overlapping entry 58 (3511) at world X 1685, screen Y 56, room 14, score 48, meter 20/20, flag_word7 `0x9F`. Render checkpoints: 899, 948, 1100, 1475, 1570, 1586, 1700, 1800, 2560, 3600 (Room 0x0D interiors excluded, `room_0x0d_rendering_excluded: true`). Reference capture manifest `verification/reference/reference_manifest.json` has 377 artifacts, natural-input classification `natural_input_no_state_injection`; repeat capture is byte-identical.

## 24. Differential Verification

`tools/game_ir/verify_phase11.py` writes `verification/comparison_results.json` (SHA-256 `11e346259000fede177096af0096bc0c864684c917ddb4e89b38b602286968ea`) and `verification/DIFFERENTIAL_VERIFICATION_REPORT.md`. Summary:

- **State:** 126 direct + 2 u16 variables + score, 348,558 field-tick checks; 16 raw mismatch field-ticks, all classified `TIMING_DIFFERENCE`: 13 `scroll.map_col` during blocking loads (ticks 1572–1574, 1980–1982, 2095/2097, 2280–2282, 2523/2525) and 3 `room.script_start_index` on exit commit frames 2094/2279/2522 (original `$F883` scan crosses frame boundary; runtime commits final index at load step 1). Mandatory unclassified mismatches: **0**. T13 persistent byte checks: 21,616, 0 mismatches.
- **Events:** sound 59/59 exact; score transitions exact (including D3F4 carry behavior represented by final score transitions); T13 pickups exact + record cross-check; T02 overlaps exact (entries 61/62); exit-list transitions exact (4 commits, load ranges `[673,686],[1081,1093],[1196,1208],[1381,1393],[1624,1636]` match C500/888D timing); scripted transition exact; item use exact; music requests exact.
- **Scripts:** observed hook windows match runtime execution window; SFX6 count 0; AE0B timer 0; player mode-1 ticks 0.
- **Audio:** driver state 163 variables × 2,702 frames exact (440,426 checks); APU register write stream 24,924 writes frames 900–3600 exact; initial frame-899 state exact.
- **OAM:** 18/18 present semantic blocks matched, 31 absence checks passed at checkpoints 948, 1231, 1475, 1570, 1586, 1700, 1800 (Room 0x0D OAM excluded by U27).
- **Graphics:** 10 checkpoints; background exact at 9/10 (frame 1570 classified `$9754` key-door overlay 18 tiles/12 attributes), CHR exact 10/10, palette exact 6/10 (Room 0 unused sprite palettes 2–3 classified presentation; Room 0x0E exact), HUD rows 1–3 + attributes exact except classified score-refresh lag frame 1475 cell (3,8) and dynamic meter HUD tiles frame 3600 cols 14/17. PNG renders written to `verification/renders/`.
- **Determinism:** three isolated runs identical for final hash, per-tick hash chain, events, audio state and APU writes (`verification/determinism_report.json`).

## 25. Determinism Verification

Three isolated processes (`verification/determinism/run1..3.json`, `determinism_report.json`): each ran from copied `isolated_input` (only IR/scenario/assets) with `PYTHONPATH` stripped and `PYTHONHASHSEED` 1001/1002/1003. Identical across all three: final state SHA-256 `8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8`; per-tick hash chain SHA-256 `0f12d4ea8faefe7a125842b3d046dd07c7ae6baa451a019c164789c8d96517e0`; events SHA-256 `29c2b23e8d7f6edf2b49b19c77c1fcfc8c2f66a0efd491d5c0ca5a920a44fc57` (25,010 events); APU writes SHA-256 `8f5ea3b95f4347f27e4e2759f73e589c0a9618e6ea33160217a4dea40fccdd1d` (24,924 writes); audio-state digest `9f547722121f8a32e68d163ee7990e3a9e2e423ac1cc8c45922bd83b7232d188`; sound digest `c62b7258a7e43579067b3ef354ade5859fabadc74fa51f923d60198f8c6a5dfe`. No wall-clock or random dependence exists in simulation.

## 26. Full Regression Results

`python -m pytest -p no:cacheprovider --override-ini addopts= -q` → **392 passed, 0 failed, 0 errors, 0 skipped** in 63.76 s (`verification/test_run.log`, `verification/pytest_results.xml`, `verification/test_results.phase11.json`). That is 364 preserved baseline tests + 28 new Phase 11 tests across `tests/game_ir/test_phase11_schema.py` (6), `test_phase11_runtime.py` (6), `test_phase11_audio.py` (5), `test_phase11_extraction.py` (3), `test_phase11_preservation.py` (4), `test_phase11_differential.py` (4). Existing Phase 8/9/10 differential, schema, runtime, extraction and preservation tests all pass unchanged; Phase 10 preservation test's emulator-string scan was satisfied by keeping the new runtime module free of emulator/ROM references.

## 27. Quality Gate Results

Executed by `tools/game_ir/run_phase11_quality_gates.py`; logs `output/semantic-model-v2/phase-11/quality-gates/qg*.log`; JSON `quality_gates/quality_gates_results.json` (`15/15` PASS).

| QG | Title | Status | Key evidence |
|---|---|---|---|
| QG-01 | Baseline Integrity | PASS | Phase 8/9/10 hashes exact; 392 tests pass; 3,440-file baseline manifest; logs qg01_phase8/9/10 |
| QG-02 | Natural Exploration | PASS | 2,701-tick natural scenario (41 windows, frames 899–3600), probes beyond Phase 10, no state injection |
| QG-03 | World Graph Evidence | PASS | 11 edges, all with evidence + reachability + modeled flag; Room 0/0x0E preserved |
| QG-04 | T02 Expansion | PASS | entries 58/61/62 + handler-6 exact; 0 mandatory mismatches; 55/56/57 classified NOT_REACHED |
| QG-05 | T13 Expansion | PASS | record 7 pickup exact, 21,616 persistent-byte checks; rendering separate; 26/52/18/51 NOT_REACHED |
| QG-06 | Auxiliary Script Model | PASS | 3 data-driven streams, 7 evidence-backed kinds, no callbacks; unobserved classified |
| QG-07 | Script Differential Verification | PASS | hook windows exact, SFX6=0, AE0B timer=0, mandatory mismatches 0 |
| QG-08 | Audio Event Contract | PASS | 59/59 F98D exact, deferred song exact, Phase 10 regression tests pass |
| QG-09 | Audio Driver Reconstruction | PASS | 163 state vars exact, 24,924 register writes exact, waveform explicitly deferred |
| QG-10 | Audio Runtime Determinism | PASS | 3 isolated processes identical incl. audio/APU hashes; baseline tests pass |
| QG-11 | IR Schema and Compatibility | PASS | strict v0.11 schema, v0.8/9/10 valid/unchanged, v0.11 feature gate tested |
| QG-12 | Resource Integrity | PASS | 88 resources/89 files, clean re-extraction manifest+assets identical, capture bytes false |
| QG-13 | Integrated Differential Verification | PASS | all verdict flags true; 16 classified timing diffs; 0 unclassified; final hash exact |
| QG-14 | Deterministic Execution | PASS | 3 runs identical (final state/per-tick/events/APU/audio); headless |
| QG-15 | Full Regression and Preservation | PASS | 392/392 tests; preservation PASS; 2,417 protected artifacts unchanged; 7 shared files justified |

## 28. Protected Artifact Preservation

`verification/preservation_report.json`: baseline 3,440 files; **0 missing**; **2,417 protected Phase 5–10 output artifacts unchanged**; historical IR/report hashes unchanged. Exactly seven shared infrastructure/documentation files changed against Stage 0 baseline, all justified and listed: `src/game_ir/runtime/engine.py` (new v0.11 instructions/ops), `src/game_ir/loader/__init__.py` (v0.11 loader/scenario/refs/feature gate), `src/game_ir/schema/game-ir.schema.json` and `docs/game-ir/game-ir.schema.json` (additive schema, identical copies), `docs/game-ir/GAME_IR_DESIGN.md`, `docs/game-ir/SEMANTICS.md`, `docs/game-ir/RESOURCE_FORMATS.md` (Phase 11 documentation appended). No unexpected modified or deleted files. All new files are enumerated in the Phase 11 output/docs/test/tool tree and evidence index.

## 29. Evidence and Claim Register

`evidence/evidence_index.json` lists 25 evidence items (reference capture/repeat, IR, scenario, resource manifest, comparison results, baseline manifest, probe captures, NMI/F883 timing probes, Phase 10 report, determinism report, audio static disassembly, model scripts, re-extraction check, preservation report, QG results, test results, audio summary) with SHA-256 and tags. `evidence/claims_register.json` holds 17 claims spanning classifications CONFIRMED (e.g. natural room loop and right-side access; handler-6; entries 61/62/58; T13 record 7; stream structure; timing/resume rules; hidden secret; APU driver), DERIVED (handler semantics split), INFERRED (NMI-skip threshold model P11 claim 014), NOT_REACHED (records/entries 26/52/18/51/55/56/57), UNKNOWN (`$AE0B` prize branch), NOT_IMPLEMENTED (waveform synthesis). Each claim records supporting evidence, contradictory evidence (none), bank/address context, runtime observation and verification status.

## 30. Discrepancy Register

`evidence/discrepancy_register.json` contains 12 registered items: P11-DIFF-01 `scroll.map_col` load-streaming timing; P11-DIFF-02 `$03D1` F883 scan frame-boundary timing; P11-DIFF-03 inferred resume-NMI threshold; P11-DIFF-04 Room 0x0D rendering/CHR exclusion; P11-DIFF-05 key-door overlay + dynamic HUD tiles/score-refresh timing; P11-DIFF-06 Room 0 unused sprite palettes; P11-DIFF-07 Room 0x0F observed-not-reconstructed; P11-DIFF-08 Room 0x0D top/side static transitions unobserved; P11-DIFF-09 NOT_REACHED objects; P11-DIFF-10 unobserved `$9390` SFX6 and `$AE0B` prize branches; P11-DIFF-11 unmodeled T13 item-use/T02 handler families/handler-6 drawing; P11-DIFF-12 deferred waveform synthesis. None is hidden behind a presentation tolerance: gameplay state mismatches are zero.

## 31. Limitations and Unresolved Questions

- Waveform/audio-rate synthesis is not implemented (only event → driver state → register writes).
- Room 0x0F (Room 14 bottom exit) is naturally reachable/observed (probe_botexit frames 1843–1857, loop2 frame 2728, return probe frame 1900) but its scene/collision/scripts/rendering are not reconstructed.
- Room 0x0D background/CHR/OAM rendering is not reconstructed; Room 0x0D render checkpoints are excluded and its palette/tilemap assets are extracted for completeness only.
- T02 entries 55/56/57, T13 records 26/52 (Room 0x0E) and 18/51 (Room 0x0D) are `NOT_REACHED` by natural input; generic state/table representation exists, interactions not claimed.
- `$9390` cooldown/SFX 6 path and `$AE0B` prize/timer branch are unobserved; conditions are evaluated but not dynamically proven.
- T13 item-use jump table `$8C3D/$8BC0`, T02 handlers 1/4/5/7–12, and Room 0x0D A5E1 transitions 6/14 (to Rooms 2/3) and top exit to Room 12 remain unmodeled/unobserved.
- The exit-resume NMI suppression rule uses an inferred `world_x < 1024` threshold derived from one observed missed-vblank frame; cycle-exact PPU/CPU alignment is not emulated. Classified timing differences (`scroll.map_col` streaming and `$03D1` scan slices) are likewise timing-level, not gameplay discrepancies.
- Player mode-1 death/respawn path beyond immediate meter/hazard trigger is not modeled; main scenario avoids it.

## 32. Reproduction Guide

Prerequisites: Python 3.13+ with `jsonschema`, `pytest`; Pillow optional for PNGs; MesenCE 2.2.1 only for re-capturing reference evidence.

```powershell
# Validate v0.11 IR and scenario resources
python runtime/run_phase11.py --headless --validate-only
# Run the independent 2,701-tick scenario (expect final state 8ba9ef...dcfe8)
python runtime/run_phase11.py --headless
python runtime/run_phase11.py --headless --render-dir output/semantic-model-v2/phase-11/vertical_slice/renders
# Re-run differential verification (+ 3 isolated determinism processes)
python tools/game_ir/verify_phase11.py
# Re-run full test suite (expect 392 passed)
python -m pytest -p no:cacheprovider --override-ini addopts= -q
# Rebuild IR/scenario deterministically from ROM-extracted README assets
python tools/game_ir/build_phase11.py
python tools/game_ir/build_phase11_scenario.py
# Clean re-extraction into a fresh directory
python tools/game_ir/extract_assets.py --out-root <tmp>
python tools/game_ir/extract_phase9_assets.py --out-root <tmp>
python tools/game_ir/extract_phase10_assets.py --out-root <tmp>
python tools/game_ir/extract_phase11_assets.py --out-root <tmp>
# Re-run all Quality Gates (writes quality-gates/*.log + quality_gates_results.json)
python tools/game_ir/run_phase11_quality_gates.py
# Re-capture reference (requires MesenCE at ../mesence-recon/dist/mesen-nightly/Mesen.exe)
python tools/game_ir/run_phase11_reference_capture.py
```

ISO run helper: `python tools/game_ir/run_phase11_runtime.py --ir-dir <copied_vertical_slice_dir> --out run.json`. Reference capture is natural input only (`capture_phase11.lua.tmpl`); reconstruction reads ROM/extracted assets only.

## 33. Final Acceptance Statement

All 23 Acceptance Criteria are explicitly assessed with executed evidence:

| AC | Criterion | Status | Evidence |
|---|---|---|---|
| AC-01 | Phase 8/9/10 baselines reproduce | PASS | QG-01; hashes 33d749…, 659185…, fa37b3… |
| AC-02 | Natural-input exploration extended or limitations documented | PASS | 2,701-tick natural scenario; probes beyond Phase 10; NOT_REACHED classified |
| AC-03 | New world graph information structural | PASS | `evidence/world_graph.json` 11 edges, provenance, reachability |
| AC-04 | T02 expansion evidence-backed | PASS | entries 58/61/62, handler-6 state/meter, 0 mandatory mismatches |
| AC-05 | T13 expansion evidence-backed | PASS | record 7 pickup + 21,616 byte checks; unreachable records classified |
| AC-06 | Auxiliary room-script structure investigated | PASS | stream decode/dispatch static + dynamic counts |
| AC-07 | Reusable room-script representation implemented | PASS | `room_script_stream` + `room_scripts_tick`, 7 kinds, no callbacks |
| AC-08 | Audio event contract remains exact | PASS | 59/59 F98D, deferred Song 8, same-tick SFX19 duplicates exact |
| AC-09 | Song 8 and Song 11 investigated | PASS | deferred song 8 request/switch; song 11 initial state/register behavior exact |
| AC-10 | SFX 9, 12, 15, 19 investigated | PASS | counts 16/3/1/38 exact with register streams |
| AC-11 | Audio driver/channel behavior reconstructed | PASS | 39 fields × 4 channels + globals exact 440,426 checks |
| AC-12 | Register-level behavior implemented where justified | PASS | 24,924 writes `$4000-$4015` exact frames 900–3600 |
| AC-13 | Waveform synthesis claims accurate/evidence-based | PASS | explicitly deferred/not claimed; no fabricated timbres |
| AC-14 | Game IR v0.11.0 valid and strict schema validated | PASS | 0 schema/semantic errors; strict schema copies identical |
| AC-15 | New resources complete provenance | PASS | 88 resources/89 files; clean re-extraction identical; manifest hash |
| AC-16 | Independent runtime without ROM/emulator | PASS | isolated cwd with IR only; 3-process run; runtime CLI |
| AC-17 | Integrated differential verification executed | PASS | `comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md` |
| AC-18 | Three isolated runs deterministic | PASS | `determinism_report.json`: identical all hashes |
| AC-19 | Phase 8/9/10 backward compatibility preserved | PASS | historical hashes unchanged; tests pass |
| AC-20 | Full test suite passes | PASS | 392 passed, 0 failed/skipped |
| AC-21 | Protected artifacts preserved | PASS | 2,417 protected unchanged; 7 shared files justified |
| AC-22 | All 15 Quality Gates executed/reported | PASS | 15/15 PASS, 15 log files + JSON |
| AC-23 | One comprehensive report at required path | PASS | this document |

**Overall Phase 11 acceptance: PASS.**

## 34. Recommended Phase 12

1. Reconstruct Room 0x0F (Room 15) scene/collision/scripts/rendering to close the naturally observed Room 0x0E bottom exit; add its return edge to the world graph.
2. Extend natural-input exploration to unreached Room 0x0E T02 entries 55–57 (params 26–28) and T13 records 26/52, and Room 0x0D A5E1 transitions 6/14, capturing whether item-use jump table `$8C3D/$8BC0` becomes reachable.
3. Investigate `$9390` cooldown/SFX 6 trigger conditions and `$AE0B` prize/timer branch with natural gameplay or separately labeled state-injected diagnostics.
4. Reconstruct Room 0x0D CHR-RAM/background/OAM presentation to remove the remaining rendering exclusion and verify handler-6 platform sprites visually.
5. If waveform-level audio is desired, build an audio-rate APU renderer validated against original APU sample capture, keeping register-level verification as the independent regression anchor.
6. Replace the inferred `resume_nmi_skip_world_x_lt` timing rule with a cycle-accurate loader/vblank timing model if broader exit paths reveal additional NMI-skip cases.
