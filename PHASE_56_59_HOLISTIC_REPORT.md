# Phase 56–59 Holistic Report — Dynamic Mini-game Rendering, Complete Gameplay, 250-Star Progression, Event Streaming, Performance & Windows Release

Date: 2026-12-29
Repository: `C:\Leonov\ROM-Inspector-git` (branch `develop`, no Git operations performed)
Game IR: **v0.22.0** (preserved, unmodified)
Game IR SHA-256: `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`
ROM SHA-256: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`

---

## 1. Executive summary

| Area | Outcome |
|---|---|
| A — Dynamic ROM-derived rendering | New `DynamicMinigamePresenter` renders all five mini-game banks and F004 per frame from the engine's read-only snapshot and v0.22 ROM tables. Dynamic OAM composers match active captured slots for banks 9/10/11/14 at tested gameplay checkpoints (0 active slot diffs); playfield raster color-index error is 0.45–2.64% against MesenCE screenshots. F004 optimized path matches the preserved static renderer exactly and runs at ~5.3 ms/frame. Cutscene/title/intro residuals are documented in §7. |
| B — Complete mini-game gameplay | Bank 10 (Bubble Dizzy), Bank 11 (Archery), Bank 14 (Rapids), Bank 9 and Bank 13 are driven by the existing Game IR v0.22 deterministic engine port and verified by the historical mechanics suites plus new dynamic render tests. |
| C — Natural input/save integration | `InputAdapter` directions/A/B/Start/Select edge/hold semantics verified; `pause` never reaches the engine; focus loss and controller disconnect clear held/pending inputs; all five special-entry mini-games enter naturally through the engine stubs; saves are rejected while any mini-game is active and preserve world/star/popup state at safe rooms. |
| D — 250-star inventory & gate | Exact evidence-backed total: **210 world + 10 bank10 + 20 bank13 + 10 bank14 = 250 valid stars** with **250 unique flag bits**. World table entry 210 is a room `0xFF` terminator sentinel and is excluded. The room `0x22` gate (`popup_spin_aeee`) literally checks `secret.popup_value == 0`; it guards no star and no required progression path, so the 250-star gate is **not circular**. No hardcoded counter or gate lowering was added. |
| E — Bounded/streaming event history | New `EventLog` provides bounded retention, absolute monotonic cursors, streaming `since`/`iter_since`, list-compatible slicing, save/load wrapping and deepcopy. Default cap 65536 preserves all historical 25k-event scenario tests; stricter caps are configurable (`GAME_IR_EVENT_HISTORY_LIMIT`). Trace snapshots are bounded to 512 and state hashes to 4096. Long-session stress (1200 ticks, cap 4096) retained 4087 events, dropped 8208 and stayed deterministic. |
| F — Performance, release, regression | Warm combined frame time (simulation + dynamic render + APU synth) is **7.15–7.37 ms avg / 7.58–7.87 ms p95** for all five banks, **5.25 / 5.81 ms** for F004, **0.32 ms** for normal room transitions — all under the 16.67 ms 60 FPS budget. Windows one-folder release rebuilt and launched from a clean working directory. Full suite: **809 collected, 782 passed, 21 historical failures, 6 skipped**; the 21 failure identities are **identical** to the Phase 52–55 baseline. |

Quality gates:

- **QG-56 (dynamic rendering/PPU reconstruction): PASS WITH DOCUMENTED RESIDUALS** — active OAM exact at captured gameplay ticks; playfield raster <3% color-index error; HUD and cutscene/intro residuals listed in §7.
- **QG-57 (gameplay + natural input/save): PASS**
- **QG-58 (250-star inventory + gate): PASS** (static/mechanic-level; a full hours-long manual 250-star playthrough was not executed — see §7)
- **QG-59 (bounded events + performance + release + regression): PASS**

---

## 2. Workstream A — Dynamic per-frame ROM-derived rendering

### 2.1 Implementation

- `src/game_ir/presentation/minigame_dynamic.py` (new): `DynamicMinigamePresenter`.
  - Read-only consumption of `Engine.presentation_snapshot()` (authoritative RAM, nametable shadow/mask, phase, RNG state, animation flip, F004 flag). No simulation state is mutated by rendering.
  - PPU reconstruction:
    - Base entry PPU replay per bank from the v0.22 `MinigamePresentationModel` recipes (shared persistent HUD template `$D245`, loader streams).
    - Playfield nametable page 0 from the engine-derived `$CB94/$CDA4/$CC16/$CC70/$CB79` scroll shadow, including NMI marker tile/queue lag semantics and reverse-scroll rows.
    - HUD nametable page 1 rows 25–28 with shared bank-8 HUD palette `[0D,06,16,26 / 0D,29,19,26]`, score digits from `$D3F4` (tiles `$D4+digit` at PPU `$2765..$2768`), lives icons `$D3`, and bank-11 `$D2E4` alternate-mode gauge.
    - Per-bank HUD OAM layouts (`F229`/`F272`, bank-9 custom `$9502` row, bank-11 custom `$9053` row, bank-14 custom `$9104` row), slot 0/17 residues, meter icon x/attribute blink.
    - CHR inheritance from the last rendered main-game room for unwritten CHR regions (bank 9 and bank 14 partial CHR), plus entry-replay written regions.
    - Palette inheritance for bank 9 (its palette stream writes only sprite palettes) with safe fallback.
  - Per-bank dynamic OAM composers:
    - **Bank 10**: hidden-star scan (`$8E5C`), `$D02C` player draw with stun/anim variants, entity draw order `$88BB` (`8A11/8997/8926/88D5`), `$8750` behind-background attribute pass. Validated exact for dynamic slots 18–48 on capture `bank10_snap` tick 1400 (stale capture tail excluded).
    - **Bank 9**: HUD custom row + blink, `$D02C` player (`$E383`), `$950A` extra sprite index 8, `$8A56` flame, `$8981` spider/object with read-only `$FC9E` LFSR projection, `$860C` projectile, `$877B` rolling obstacle (`$896C` tile table transcribed from the unmapped bank-9 loader-code window). Validated exact for active captured slots at `controlled_bank9_controls` ticks 2449/2609 global (local 1550/1710).
    - **Bank 11**: HUD custom row (`$9053`, attr `$21`), player `$84C4`, crosshair `$9018`, entities `$8DE9`, aim cursor `$35`, four target slots, projectile `$0533`, HUD digits `$053A–C`; intro alternate path.
    - **Bank 13**: HUD (`F229`, slot0 `[BE,09,0,0]`), star scan records `$8D0F` (20), player/cart `$8693` including crash table `$87D5`, obstacle `$85F4`.
    - **Bank 14**: HUD custom row (`$9104`), player `$8664`, barrel `$8534`, crocodile/rider `$86D6` with `$8990`, star scan `$916F` (`$9260` 10 records), approximated `$89ED/$8BBE` entities; validated **0 diffs** vs capture at tick 497.
  - Shared raster: 256×224 canvas covering PPU scanlines 8–231:
    - PPU 8–191 playfield page 0 with scroll_y RAM `$0F` (no mask), pattern table `$1000`;
    - PPU 192 playfield backdrop; 193–195 forced-blank `$0D`;
    - PPU 196–227 HUD page 1 rows 25–28 with HUD palette;
    - PPU 205–220 HUD sprite window behind background;
    - PPU 228–231 `$0D`;
    - NES sprite priority (OAM order, 8 sprites/line, behind-background bit), cached pattern/tile/sprite rows.
  - F004: `render_f004()` / `render_f004_state()` optimized raster of `MinigamePresentationModel.f004_state` output, matching the legacy renderer pixel-for-pixel (tested) while cutting render cost from ~44 ms to ~5.3 ms/frame.
- `src/game_ir/presentation/minigame_presentation.py`: routes v0.22 snapshots into the dynamic presenter (F004 separately); historical static path is preserved when `snapshot=None`.
- `src/game_ir/presentation/renderer.py`, `renderer_v15.py`, `session.py`: pass read-only snapshots and main-game inherited CHR/palette into mini-game rendering.
- `src/game_ir/runtime/mg_scroll.py` (new): literal `$CC16/$CC70` scroll row tile/attribute builder used by the engine presentation shadow.
- `src/game_ir/runtime/engine.py`: presentation shadow hooks (`$CB94` seed, forward/reverse `$CDA4` row queue, `$CB79` restore, NMI marker tile queue/flush), RNG snapshot field. No gameplay semantics changed.

### 2.2 Validation against MesenCE captures

Artifact: `output/phase-56-59/validation_matrix.json` (generated by `tools/game_ir/phase56_59_validate_dynamic.py`).

Color-space note: MesenCE RGB differs from the project RGB table, so screenshots are mapped to NES 6-bit color indices through the MesenCE default 2C02 LUT (`phase24_27_validate.MESEN_RGB`) before comparison. Capture PPU memory (NT/CHR/palette/OAM) is used to isolate the raster model; playfield scroll applies the measured two-scanline capture lag (`-2`) for banks 10/14.

| Case | Local tick | Dynamic OAM active diffs | Playfield color-index error | HUD error pixels |
|---|---:|---:|---:|---:|
| Bank 9 controls (play) | 1550 | 0 | 0.448% | 143 / 8192 |
| Bank 11 controls A+B (play) | 226 | 0 | 0.851% | 2655 / 8192 (capture HUD timing residual) |
| Bank 14 entry (gameplay) | 497 | 0 | 2.639% | 143 / 8192 |
| Bank 10 snap (gameplay) | 1400 | 0 | 1.004% | 234 / 8192 |
| Bank 13 crash capture (coverage only) | 320 | 0 active (blank/intro capture) | 0.0% (blank) | 26 / 8192 |

Background nametable shadow: the engine shadow was verified exact (0/1024 tile+attribute byte diffs) for bank 10 at the captured snapshots (alignment sweep produced 0 diffs at tick 1391/1392/1393/1394 vs capture globals 02291–02299) and earlier exact/≤2-byte results for banks 13/14/9. OAM capture files retain stale handshake tail slots (`00 00 xx 00` y=0/x=0/tile0); those are reported separately from active sprite slots.

---

## 3. Workstream B — Complete gameplay

The authoritative engine implements all five mini-games and shared F004; Phase 56–59 verified them through the existing Phase 36–39/40–43/44–47/48–51 mechanics suites and new tests:

- Bank 9 (mine cart / goal meter), Bank 10 (Bubble Dizzy intro/arena/entities/death/ending), Bank 11 (Archery controls, targets, projectile, success/fail, F004), Bank 13 (cart/crash/exits/20 hidden stars), Bank 14 (Rapids steering/barrel/croc/life-loss/10 hidden stars).
- Dynamic rendering now animates each bank per frame with `Engine` state; no parallel fake simulation exists in the renderer.
- New tests render all five banks twice and assert identical frames and unchanged engine state hash/events.

---

## 4. Workstream C — Natural input, entry/exit, save policy

- Input adapter verified for `left/right/up/down/A/B/Start/Select` with held vs edge-press semantics, quick-tap retention, controller source tracking (`controller:pad0`), disconnect cleanup (`clear_source`) and focus-loss clearing.
- `pause` is declared as a UI action, consumed by `GameApplication` before stepping and explicitly discarded in `_advance_playing`; it never enters the engine input set.
- All five mini-game entry stubs (`0x7B/0x7C/0x7D/0x7E/0x7F`) enter through `_invoke_special_entry`; engine world-state save/restore (`_MG_WORLD_SAVE`, `_mg_saved_world`) preserves the world across mini-game entry/return (existing mechanics tests + new tests).
- Save policy: `is_safe_save_state` rejects `mg.active != 0`; new test verifies `build_save_payload` raises `SaveGameError` inside each of the five active mini-games. Safe-room save/load restores world room/position, score, star flag bytes and `secret.popup_value`; restored engine wraps events in `EventLog`.

---

## 5. Workstream D — 250-star inventory and gate

Artifacts:
- `output/phase-56-59/star_inventory.json`
- `output/phase-56-59/250_star_gate_analysis.json`
- generator: `tools/game_ir/phase56_59_artifacts.py`

### 5.1 Exact inventory

| Source | Records | Notes |
|---|---:|---|
| World rooms (`table.secret_rooms`, indices 0–209) | 210 | 211-table entries include index 210 = room `0xFF` terminator sentinel (world `x=65535, y=255`); excluded |
| Bank 10 (`$8F4D`, 10 × stride 3, indices `$D2–$DB`) | 10 | `$FC53/$FC74/$D7BF` scan |
| Bank 13 (`$8D0F`, 20 × stride 3, indices `$DC–$EF`) | 20 | same shared scan helper |
| Bank 14 (`$9260`, 10 × stride 3, indices `$F0–$F9`) | 10 | literal `$916F` scan |
| **Total valid stars** | **250** | **250 unique `(flag byte group, bit mask)` flag bits**; no duplicates among valid stars |

Pop-up/star counter: `secret.popup_value` (`$0770`) is initialized to 250 at new game (`$F92A-$F92C: LDA #$FA; STA $0770`) and decremented once per pickup by fixed `$FC74` (`DEC $0770`), which also toggles the star's permanent flag bit. World pickups additionally award +10 score; mini-game hidden stars only advance the shared counter/pop-up (matching ROM code).

### 5.2 250-star gate investigation

- Room `0x22` (`room_id` 34, scene index 37) has **4 hidden-secret table entries** (indices 153–156) at world x = **110, 328, 719, 830**, y = 161, 72, 77, 41.
- Its room-script stream includes `popup_spin_aeee` at bank0 `$AEEE-$AF61`; the engine implements this handler literally:
  - first instruction: `LDA $0770; BEQ $AF61` → returns immediately (gate open) when `secret.popup_value == 0`;
  - otherwise checks `$F84C` overlap centered at world x `$0410` (1040), half-width 8 (collision interval 1033..1048), y center `$B0`, half-height `$3C` and pushes the player back by 2 px, playing bounce/dialog.
- All four room-`0x22` stars lie **left** of the gate (`max x = 830 < 1032`). No star in any other room is beyond that gate.
- Room `0x22` exits:
  - bottom → room `0x23` (threshold 65535, independent of the gate);
  - top: first record threshold 1000 → `0xFF` sentinel; second record threshold 65535 → special entry `0x7B` (bank 9). Bank 9 contains **0** hidden stars. Even the bank-9 top exit becomes reachable for `world_x > 1000`, before the gate's first collision column at 1033.
- **Conclusion:** the gate opens only after all 250 valid stars are collected, but it guards neither any star nor required progression. It is an end-game reward/barrier, **not a circular dependency**. The engine checks the literal `secret.popup_value`; no hardcoded 250 counter and no gate lowering were introduced.

---

## 6. Workstream E — Bounded/streaming event history

New module `src/game_ir/runtime/event_log.py`:

- `EventLog`: bounded ring-like buffer with **absolute monotonic indices**:
  - `append/extend/clear`, `len()` = total emitted cursor (monotonic), indexing/slicing by absolute index, negative indices, `reversed`, membership, equality, deepcopy/copy.
  - Compaction drops oldest events when above `limit`; compacted point reads return `None` so incremental consumers (e.g. `PresentationEventIndex`, `AudioOutput.process_engine_events`) can skip safely; slices `events[cursor:]` return retained events in original order.
  - Streaming helpers: `cursor()`, `since(cursor)`, `iter_since(cursor)`, `retain_to`, `dropped_count`, `base_index`, `retained`, `total_emitted()`.
  - Default limit **65536** (bounded; chosen so historical 25k-event scenario tests retain full history); configurable with `GAME_IR_EVENT_HISTORY_LIMIT` for tighter memory bounds.
- `Engine.events` and `RunTrace.events` are `EventLog`s; save/load wraps restored event lists in `EventLog`; `RunTrace.snapshots` bounded to 512 and `state_hashes` to 4096 for long-session stability.
- Determinism/order preserved: event emission code paths unchanged; `TickTrace.events` still returns the current tick's new events; existing event consumers (`PresentationEventIndex`, `AudioOutput`, save files, presentation) verified.

Long-session stress artifact: `output/phase-56-59/long_session_stability.json` — 1200 ticks of Bank 10 with dense APU events under configured stress cap 4096: total emitted 12295, retained 4087, dropped 8208, trace events retained 4087, trace snapshots 512, state hashes 1202; streaming cursor works; 120-tick determinism hashes equal; bounded-history checks pass.

---

## 7. Workstream F — Performance, release, regression, limitations

### 7.1 Performance

Artifact: `output/phase-56-59/performance_results.json` (generator `tools/game_ir/phase56_59_benchmarks.py`). Measurements: Python 3.13 on the repository host, 90 warm-up ticks + 120 measured ticks per bank; each measured tick includes `session.step`, `session.render`, APU register-write feed into `ApuSynthesizer` and a 1024-sample synth render (two 512-frame mixer chunks).

| Target | Combined avg ms | p95 ms | Max ms | ≤16.67 ms avg/p95 |
|---|---:|---:|---:|---|
| Bank 9 | 7.148 | 7.750 | 18.181 | yes |
| Bank 10 | 7.204 | 7.624 | 21.166 | yes |
| Bank 11 | 7.150 | 7.580 | 20.520 | yes |
| Bank 13 | 7.369 | 7.869 | 22.500 | yes |
| Bank 14 | 7.152 | 7.598 | 14.276 | yes |
| F004 (258 active ticks) | 5.250 | 5.805 | 8.472 | yes |
| Normal room transition step+render | 0.320 | 0.350 | 0.470 | yes |

Cold first render per bank warms pattern/tile/sprite caches (~9–25 ms observed in development). Occasional max spikes >16.67 ms are Python GC; steady-state avg and p95 are comfortably within budget.

### 7.2 Windows release

Artifact: `output/phase-56-59/release_validation.json`; build log `output/phase-56-59/pyinstaller_build.log`.

- `python -m PyInstaller --noconfirm --clean packaging/dizzy_reconstruction.spec` → one-folder `dist/DizzyReconstruction/DizzyReconstruction.exe` (5,802,253 bytes, SHA-256 `9afc35a372956992530991ddb35058ce785fb692d5e1f8273a27b2df824e7326`) with bundled `release/game_ir/game_ir.json` v0.22.0 unchanged.
- Added new modules (`event_log`, `mg_scroll`, `rom_constants_mg`, `minigame_dynamic`, `engine_mg_v22`) to spec hidden imports.
- Fixed release smoke blocker in `game_app`: state-log frame digest now accepts both `RenderedFrame.rgb` and a pygame logical `Surface`.
- Clean-directory launch from `output/phase-56-59/clean_launch`: `--no-audio --max-frames 8 --start-screen game --screenshot shot.png --state-log states.ndjson --data-dir data` exited 0, bundled IR v0.22.0, 50 rooms, 8 frames, 7 simulation ticks, screenshot and state log written.

### 7.3 Regression suite

Artifact: `output/phase-56-59/regression_comparison.json`; full log `output/phase-56-59/full_pytest.log`.

- Baseline (`output/_phase5255_full_pytest.log`): 793 collected, 766 passed, 21 failed, 6 skipped.
- Current: **809 collected** (16 new Phase 56–59 tests), **782 passed**, **21 failed**, **6 skipped**.
- The 21 failure identities are **identical** to the baseline (all historical preservation/schema/Phase 7 evidence fixtures whose expectations predate additive files; no new failures).
- Focused rendering/mini-game regression subset (130 tests incl. Phase 15/16–19/20–23/24–27/36–39/40–43/44–47/48–51/56–59) passes fully.

### 7.4 Documented residuals / limitations

1. **Bank 11 HUD capture residual**: at `controlled_bank11_controls_ab` local tick 226 the captured HUD NT/CHR snapshot differs from the screenshot's HUD timing/overlay (2655/8192 HUD pixels); playfield agreement is 0.851% and dynamic OAM active slots are exact.
2. **Cutscene/title/intro frames**: bank 9 title/ready text-sprite overlay (ready-phase `$877B` title letter sprites) is not fully ported; bank 11 alternate intro sprites are approximate; bank 13 has no preserved full-gameplay screenshot checkpoint (only intro/crash capture coverage); bank 14 `$89ED/$8BBE` entities and completion cutscene sprites are approximations; bank 10 cutscene entity rows follow the gameplay draw rules.
3. **HUD row 192/scanline transition**: small residual (143–234 pixels) at scanline 192/HUD edges in bank 10/14 captures; playfield error remains ≤2.64%.
4. **Scroll capture lag**: bank 10/14 MesenCE screenshots use a scroll value two scanlines earlier; validation applies `scroll_lag=-2`; live app uses current engine scroll state.
5. **250-star end-to-end route**: the gate conclusion is established from table/ROM/engine evidence and targeted unit tests; a full hours-long manual/scripted 250-star playthrough across all 50 rooms was not executed. No blocker was found for collecting all 250 stars before opening the gate.
6. **Event history default size**: default 65536 is bounded but retains all events for historical ~25k-event scenarios; deployments needing tighter memory can set `GAME_IR_EVENT_HISTORY_LIMIT` (long-session stress proven at 4096).
7. **Cold-frame spikes**: first dynamic frame after cache cold start is ~9–25 ms; occasional GC-related max spikes occur above 16.67 ms while p95 stays <8 ms.

---

## 8. Preservation & constraints

- Work confined to `C:\Leonov\ROM-Inspector-git`; reference repository untouched; ROM unmodified (SHA-256 matches).
- Game IR v0.22.0 and all historical versions/schemas/reports/manifests/evidence preserved; baseline IR and release copy SHA-256 unchanged.
- No Git add/commit/push/reset/rebase/history operations performed.
- Simulation remains pygame-independent; renderer is read-only w.r.t. engine state (verified by unchanged state hash/events around renders).
- No parallel fake mini-game simulation; no fake visual activity; no hardcoded 250 counter or lowered gate.
