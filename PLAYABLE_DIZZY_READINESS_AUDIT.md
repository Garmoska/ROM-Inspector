# Playable Dizzy — Final Readiness Audit & Completion Roadmap

**Date:** 2026-12-29  
**Target:** *The Fantastic Adventures of Dizzy (USA), Aladdin Compact Cartridge, 1993*  
**Baseline Game IR:** v0.22.0 — SHA-256 `c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**Audit scope:** current working tree only (`C:\Leonov\ROM-Inspector-git`). No historical IR, report, capture, reference directory, or git history was modified.

> **Audit stance.** The project has an unusually deep, deterministic *mechanics reconstruction* of the ROM. It does **not** yet have a finished player-facing game. This report separates what the engine can simulate from what a player can actually launch, see, hear, understand, and complete today.

---

## 1. Executive summary

**Verdict: NOT YET PLAYABLE END-TO-END. The simulation foundation is strong; the player-facing shell and several required gameplay paths are incomplete.**

What is genuinely usable today:

- The v0.22 Game IR loads and executes deterministically: **50 ordinary room scenes**, **978 state variables**, **127 ROM-defined transition records**, **332 T02 script handlers**, **62 placed T13 item records**, **32 item-use handler descriptors**, and all 49 bank-0 room-script kinds used by the 50 rooms.
- All **50 room backgrounds/assets are present and statically validated** (`output/semantic-model-v2/phase-32-35/evidence/static_presentation_validation.json`: 50/50 passed), and the v0.22 renderer can render every room without error.
- One **natural controller-input route** through 8 rooms (`0x00 → 0x0E → 0x0D → 0x0F → 0x11 → 0x2D → 0x2E → 0x2F`) still reproduces on v0.22 (7420 ticks, key/wrench pickups, mine lifts, score 186; verified during this audit).
- Deterministic tests are healthy for gameplay logic: latest focused tests pass (10/10 Phase 48-51, 44/44 app/minigame/phase44-47 selection). The 21 full-suite failures are unchanged historical preservation/evidence tests, not gameplay regressions.

What prevents a complete playthrough today:

1. **The documented launcher loads the wrong IR.** `runtime/run_room0_prototype.py` defaults to the Phase 20-23 v0.15 IR with only 8 rooms (`src/game_ir/presentation/app.py:57-60`). The 50-room v0.22 IR is only reachable by manually passing `--game-ir`.
2. **The actual ending is missing.** No ending/credits state machine, trigger, assets, or UI exist. The ROM contains "WELL DONE" and credits text around file offset `0x2EC00`, but the engine only implements special entry `0x7B` returning to room `0x22` at `(1046,176)` after *Showdown in Zaks' Tower*.
3. **The 250-star gate cannot be satisfied.** `secret.popup_value` starts at 250 and is decremented by hidden stars. Main-world hidden secrets total **210**; only bank 14 implements its 10 minigame stars → **220 maximum**, leaving **30 stars unimplemented** in banks 9/10/11/13. The room `0x22` stargate barrier (`popup_spin_aeee`) therefore never clears in normal play.
4. **All five mini-games are effectively invisible.** Probing each entry over 180 ticks produced **0 changed pixels** in all five; banks 9, 10, 13 render solid black, banks 11 and 14 render one static entry frame. Mechanics are partly or fully implemented, but a player cannot see the player sprite, targets, hazards, obstacles, or intro.
5. **No audio playback exists.** The exact APU driver state and register-write stream are implemented and the extracted tables cover 20 songs and SFX 0-20, but there is no waveform synthesizer. `WaveApproxAudioSink` only emits a single square blip for SFX 9 (`src/game_ir/systems/audio.py`).
6. **No title, menu, new-game, pause, or game-over/restart flow exists.** Launching starts directly in room 0 (`Engine` initial state). `R` restarts in the prototype; game over only emits an event.
7. **Quest/item world-state wiring is incomplete.** Many item-use handlers only trigger animation slots or tile patches that the engine does not convert into persistent gameplay/collision state (e.g., water bucket/fire flag `$0749` is read but never set; rope puzzle `$0726` likewise; `noop`/stub handlers cover 19 item records). Dialog text and NPC rewards are events only.
8. **Input is incomplete.** Default keyboard bindings omit **up**, **down**, and **select** even though the IR declares up/down and mini-games 13/14 (and vertical shooting in 11) need them. No controller support.
9. **No standalone packaging or save/load exists.** `pyproject.toml` declares no `pygame` dependency, the game entry point is a repo script, assets live in gitignored `output/`, and there is no PyInstaller/build configuration.
10. **Performance is below 60 Hz on this machine** (measured ~32 fps for step+render on v0.22 with no window scaling; phase evidence reports ~0.41 s per 10 end-to-end frames).

Top blockers are therefore not further ROM research. They are a small set of concrete engineering/integration deliverables: fix launch/input, implement audio synthesis, implement dynamic mini-game rendering plus remaining bank 10/14 play logic, finish the ending and 30 stars, wire required item/puzzle effects, and add a title/menu/restart shell.

---

## 2. Current implementation inventory

| Component | What exists | Evidence | Player-usable today? |
|---|---|---|---|
| Interactive launcher | `runtime/run_room0_prototype.py` → `game_ir.presentation.app.main()` | `src/game_ir/presentation/app.py` | **Partially** — runs, but defaults to v0.15 (8 rooms); v0.22 works only via `--game-ir` |
| Alternate interactive adapter | `runtime/run_vertical_slice.py` → `pygame_adapter.py` | `src/game_ir/adapters/pygame_adapter.py` | No — old room-0 slice; hard-coded left/right/A/start; no B/up/down |
| Latest Game IR | v0.22.0 at `output/semantic-model-v2/phase-48-51/game_ir.json` | 3.3 MB JSON; schema `game-ir-0.22` | Loads in engine/renderer; not the launcher default |
| Runtime engine | `Engine` (500 KB) with version-gated ops, 5 mini-game banks, F004, room scripts, T02, items, audio driver | `src/game_ir/runtime/engine.py` | Yes via session/headless; no player menu/save |
| Loader/validator | Supports 0.8–0.22, jsonschema + semantic validation + cache | `src/game_ir/loader/__init__.py` | Yes |
| Multi-room renderer | `Room0Renderer`, `MultiRoomPresentation`, `renderer_v15`, OAM composer; background, HUD, inventory, sprites, patches | `src/game_ir/presentation/renderer.py`, `renderer_v15.py`, `oam_composer_v15.py`, `presentation_model_v15.py` | Main world: yes (static 50/50, dynamic validated 10/50); mini-games: no dynamic rendering |
| Mini-game presentation | `MinigamePresentationModel`, `PPUReplay`, `fa45.py`, `minigame_oam.py` | Entry CHR/NT/palette replay; F004 OAM exact at checkpoints | **No for gameplay** — 0 changed pixels/180 ticks; F004 background prehistory residual |
| Input | `InputAdapter`: keyboard held/edge actions; focus-loss clearing | `src/game_ir/presentation/input_adapter.py` | Partial — no up/down/select, no gamepad, no key config |
| Audio semantics | Exact bank-8 APU driver model (`ApuDriverCore`), register-write events | `src/game_ir/systems/audio_driver.py` | No audible music/SFX |
| Audio sink | `WaveApproxAudioSink` — SFX 9 square blip only | `src/game_ir/systems/audio.py` | No |
| Session / scheduler | Fixed 60 Hz `FixedStepScheduler`, `Room0Session`, restart | `presentation/session.py`, `scheduler.py` | Yes (minimal; restart only) |
| Headless runner | Deterministic scenario runner / PNG render | `src/game_ir/adapters/headless.py`, `runtime/run_phase*.py` | Developer-only |
| Save/load | None | no persistence code in `src/game_ir` | No |
| Title/menu/ending | None; `reset_profiles` are declarative metadata only (`runtime_verified` false except room change) | `game_ir.json` `reset_profiles`, U58 | No |
| Tests / validation | 732 passing / 21 pre-existing preservation failures / 6 skipped at v0.22; focused tests pass | `phase-48-51/evidence/tests/test_results.json`; audit reruns | Developer-only |
| Packaging | No game console entry, no pygame dependency, assets in gitignored `output/` | `pyproject.toml`, `requirements.txt` | No standalone build |

### IR / content facts (v0.22.0)

- 50 ordinary rooms `0x00–0x31`; 52 tilemaps (50 rooms + HUD + one extra).
- 62 placed T13 item records (records 2–63; records 0–1 are `NOTHING` placeholders).
- 332 T02 script handlers across 12 implemented kinds; 49 distinct bank-0 room-script entry kinds (all dispatched by the engine).
- 49/50 rooms have a script stream, world objects, and sprite sources; room `0x10` is an unreferenced duplicate/anomaly.
- 436 sprite source descriptors; 51 CHR assets; all resource files present.
- Reachability (static graph): 36 naturally reachable, 11 conditionally reachable, 2 only via special-entry outcome (`0x2C`, `0x30`), 1 unreachable (`0x10`); only **9 rooms** have natural runtime observation (`0x00, 0x0D, 0x0E, 0x0F, 0x11, 0x13, 0x2D, 0x2E, 0x2F`).
- Audio: 20 song channel pointer sets, 4281-byte pattern region, 21-entry SFX table, 10 distinct room songs; full driver tables present.

---

## 3. 50-room playability matrix

**Legend / criteria columns**

- **1 BG:** background and static presentation available.
- **2 Obj:** objects/interactives represented as `world_objects / script_handlers`.
- **3 Entry:** `N` natural no-item route in static graph; `C` conditional on decoded item/flag gates; `S` special-entry/minigame outcome only; `X` none.
- **4 Move:** movement/interaction through engine.
- **5 Coll:** collision/terrain functional. `P` = static collision works, but item-driven terrain/world changes in this room are only visual/tile patches and are not reflected in collision or verified.
- **6 Scripts:** room-specific scripts/events implemented. `P` = present but some are dialog/animation-event only or incomplete.
- **7 Items:** can collect/use items here. `Y` local effect wired or item pickup works; `P` some local collectors/uses are noops, cosmetic, or disconnected; `—` none.
- **8 Hazards:** enemies/hazards/dynamic objects implemented in engine (`Y`); `—` none.
- **9 Exits:** transitions operational. `P` = route depends on an incomplete minigame presentation/screen or ending is missing.
- **10 Played:** actually exercised through natural player/controller input in a validated capture (`Y`) vs engine/controlled/static evidence only (`N`).

**Classifications used:** `PLAYABLE_WITH_LIMITATIONS` (natural player-input evidence exists; still missing global presentation/audio/dialog and some local effects), `ENGINE_TESTED_ONLY` (engine mechanisms and static presentation implemented/validated by controlled entry or static analysis, but never played end-to-end via normal input), `INACCESSIBLE` (no normal transition).

| Room | Name / region | 1 BG | 2 Obj | 3 Entry | 4 Move | 5 Coll | 6 Scripts | 7 Items | 8 Haz | 9 Exits | 10 Played | Classification | Concise explanation |
|---:|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|---|
| 0x00 | Dizzy's house — Treehouse Interiors | Y | 1/2 | N | Y | Y | Y | Y | — | P | Y | PLAYABLE_WITH_LIMITATIONS | Key/door/pickup natural validated; bottom exit `0x7A` bank-12 screen missing; no dialog/audio. |
| 0x01 | Dylan's hut (0x01) — Interiors | Y | 1/2 | C | Y | Y | P | P | — | Y | N | ENGINE_TESTED_ONLY | Pogie trigger is event-only (no text/reward wiring); pygmy-cow pickup; door-key gated; untested input. |
| 0x02 | Daisy's hut (0x02) — Interiors | Y | 2/1 | C | Y | Y | Y | Y | — | Y | N | ENGINE_TESTED_ONLY | Dozy key + animal cage pickups; simple scripts; untested input. |
| 0x03 | Meeting hall (0x03) — Interiors | Y | 1/2 | N | Y | Y | Y | Y | — | Y | N | ENGINE_TESTED_ONLY | Grand Dizzy key pickup; ambient objects work; untested input. |
| 0x04 | Dora's hut (0x04) — Interiors | Y | 1/3 | C | Y | Y | Y | P | — | Y | N | ENGINE_TESTED_ONLY | Frog quest item pickup; exit script; untested input. |
| 0x05 | Grand Dizzy's hut (0x05) — Interiors | Y | 3/2 | C | Y | Y | P | P | — | Y | N | ENGINE_TESTED_ONLY | Medicine/cauldron trigger is animation/score only; recipe/medicine/dragon-egg chain not enforced; untested. |
| 0x06 | Dozy's hut (0x06) — Interiors | Y | 1/1 | C | Y | Y | P | P | — | Y | N | ENGINE_TESTED_ONLY | Rug pickup; cymbals handler sets cosmetic flag/dialog event only; untested. |
| 0x07 | Denzil's hut (0x07) — Interiors | Y | 1/1 | C | Y | Y | P | P | — | Y | N | ENGINE_TESTED_ONLY | Flippers pickup; rope-use script reads `$0726` which nothing writes → rope repair not functional; untested. |
| 0x08 | Village near Dozy (0x08) — Treehouse Village | Y | 0/3 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | T02 platforms/toggles implemented; untested input. |
| 0x09 | Village near Dora (0x09) — Treehouse Village | Y | 0/6 | N | Y | P | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | T02 handlers; one-ton-weight item use patches tiles only (`03C3` unused); untested. |
| 0x0A | Village near Dylan (0x0A) — Treehouse Village | Y | 2/6 | N | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | T02 objects; Dylan key + lift key pickups; untested. |
| 0x0B | Village centre (0x0B) — Treehouse Village | Y | 2/6 | N | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | T02 handler 11; vertical lift enabled by lift-key handler; untested. |
| 0x0C | Village near Denzil (0x0C) — Treehouse Village | Y | 3/9 | N | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | T02 handlers; pickups; untested. |
| 0x0D | Forest/village room (0x0D) — Treehouse Village | Y | 2/10 | N | Y | Y | Y | P | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; Daisy key/cage; cage interaction partial; no dialog/audio. |
| 0x0E | House-exit hub (0x0E) — Treehouse Village | Y | 5/9 | N | Y | Y | Y | P | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; doors/region meter/rope pickup; rope item handler is stub; no dialog/audio. |
| 0x0F | Hillside base room (0x0F) — Treehouse Village | Y | 5/8 | N | Y | P | P | P | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; lift/damage/secret work; weed-killer/plank/crossbow/noop items affect visuals only. |
| 0x10 | Anomalous room (0x10) — Mine Area | Y | 0/0 | X | — | — | — | — | — | — | N | INACCESSIBLE | Unreferenced duplicate header/map of `0x2D`; no incoming transition, scripts, objects; renderable only by direct injection. |
| 0x11 | Countryside/bridge (0x11) — The Road | Y | 2/8 | N | Y | P | Y | Y | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; axe use + bridge animation captured; bridge/terrain state is visual; no audio/dialog. |
| 0x12 | Carber Bay beach (0x12) — Beach Area | Y | 3/8 | N | Y | Y | P | P | Y | Y | N | ENGINE_TESTED_ONLY | Chest/pickaxe/salt/aqualung pickups; aqualung noop, salt animation-only; top `0x33` exit unreachable. |
| 0x13 | Crystal Falls/rapids (0x13) — The Rapids | Y | 3/5 | N | Y | Y | P | P | Y | P | Y | PLAYABLE_WITH_LIMITATIONS | Natural observed; chicken/rug/star scripts; exit `0x7E` → bank 14 (incomplete visuals/entities). |
| 0x14 | Graveyard cave (0x14) — Graveyard Area | Y | 3/9 | N | Y | Y | Y | P | Y | Y | N | ENGINE_TESTED_ONLY | Bucket/trampet pickups (noop handlers), spring script; untested. |
| 0x15 | Shallow sea (0x15) — Beach Area | Y | 0/10 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Underwater area; no swimming/drowning model (flippers/aqualung noop); untested. |
| 0x16 | Wreck/sunken ship (0x16) — Beach Area | Y | 1/10 | N | Y | Y | Y | P | Y | Y | N | ENGINE_TESTED_ONLY | Pickaxe flag drives rising platform; chest/pickaxe visual patches only; untested. |
| 0x17 | Graveyard/church (0x17) — Graveyard Area | Y | 1/19 | N | Y | P | Y | P | Y | Y | N | ENGINE_TESTED_ONLY | Rope-bridge kit and spade handlers enqueue tile patches only; no collision change; untested. |
| 0x18 | Broken bridge/river (0x18) — The Road | Y | 3/8 | N | Y | P | P | P | Y | Y | N | ENGINE_TESTED_ONLY | River script; salt/green-bean effects are animation/tile-only, water-raise not wired; untested. |
| 0x19 | Pirate ship rigging (0x19) — Pirate Ship | Y | 1/5 | N | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | Winch-handle pickup; presentation-only script; untested. |
| 0x1A | Pirate ship upper deck (0x1A) — Pirate Ship | Y | 0/10 | N | Y | Y | Y | — | Y | P | N | ENGINE_TESTED_ONLY | Exit `0x7F` → Bubble Dizzy (bank 10 partial, black rendering); untested. |
| 0x1B | Pirate ship interior (0x1B) — Pirate Ship | Y | 1/9 | N | Y | P | Y | P | Y | Y | N | ENGINE_TESTED_ONLY | Zaks winch-handle pickup; crowbar handler patches tiles only; untested. |
| 0x1C | Pirate ship hull (0x1C) — Pirate Ship | Y | 1/14 | N | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | Dynamite pickup; T02 objects; untested. |
| 0x1D | Castle Street (0x1D) — Keldor Town | Y | 2/12 | N | Y | P | P | P | Y | P | N | ENGINE_TESTED_ONLY | Winch/portcullis, bean, umbrella, coin pickups; coin/cow flag unused; exit `0x7C` archery incomplete. |
| 0x1E | Bridge Street (0x1E) — Keldor Town | Y | 2/13 | N | Y | Y | Y | Y | Y | P | N | ENGINE_TESTED_ONLY | Spade/crowbar pickups; exit `0x7E` → rapids incomplete. |
| 0x1F | Dock Street (0x1F) — Keldor Town | Y | 1/15 | N | Y | Y | P | P | Y | Y | N | ENGINE_TESTED_ONLY | Launch script; rum handler animation-only (no Blackheart gate); untested. |
| 0x20 | Cloud approach (0x20) — Zaks' Castle | Y | 0/4 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Door to `0x24` requires record 62 (Zaks handle) via door handler; untested. |
| 0x21 | Cloud castle (0x21) — Zaks' Castle | Y | 0/6 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Bottom `0x32` redirect to `0x18` implemented; T02 objects; untested. |
| 0x22 | Zaks' tower approach (0x22) — Zaks' Castle | Y | 1/8 | C | Y | Y | P | Y | Y | P | N | ENGINE_TESTED_ONLY | Stargate barrier needs `popup_value==0` (all 250 stars; max 220 obtainable); exit `0x7B`; ending missing. |
| 0x23 | Central castle (0x23) — Zaks' Castle | Y | 0/9 | C | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Crumble script with rug flag `073C` wired; conditional via door 7; untested. |
| 0x24 | Lower castle (0x24) — Zaks' Castle | Y | 0/5 | C | Y | P | P | — | Y | Y | N | ENGINE_TESTED_ONLY | Fire hazard `burn_b0f2`; bucket item does not set `$0749`, so fire never clears; lift/warp; untested. |
| 0x25 | Keldor tunnel (0x25) — Keldor Town | Y | 0/5 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps via `special_warp_bb7e`; T02 handlers; untested. |
| 0x26 | Keldor tunnel (0x26) — Keldor Town | Y | 0/3 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps; T02; untested. |
| 0x27 | Keldor tunnel (0x27) — Keldor Town | Y | 0/4 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps; T02; untested. |
| 0x28 | Keldor tunnel (0x28) — Keldor Town | Y | 0/5 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps; T02; untested. |
| 0x29 | Keldor tunnel (0x29) — Keldor Town | Y | 0/7 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps; T02; untested. |
| 0x2A | Keldor tunnel (0x2A) — Keldor Town | Y | 0/5 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warps; T02; untested. |
| 0x2B | Keldor tunnel (0x2B) — Keldor Town | Y | 0/1 | N | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Side-edge warp + `bounce_9906`; gold-coins handler animation-only; untested. |
| 0x2C | Trolls' castle reception (0x2C) — Keldor Castle | Y | 0/8 | S | Y | Y | Y | — | Y | Y | N | ENGINE_TESTED_ONLY | Only via archery result 1 (`0x7C`), whose rendering is static/incomplete; bridge-kit route; untested. |
| 0x2D | Diamond mines control (0x2D) — Mine Area | Y | 2/8 | N | Y | Y | Y | P | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated: wrench control machine + lifts; cymbals record placement conflict residual; no audio/dialog. |
| 0x2E | Mine rail track (0x2E) — Mine Cart Ride | Y | 3/11 | C | Y | Y | Y | P | Y | P | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; lifts/cart trigger/dragon-egg lair; top exit `0x7D` mine cart has no dynamic visuals. |
| 0x2F | Deepest mines (0x2F) — Mine Area | Y | 0/5 | C | Y | P | Y | — | Y | Y | Y | PLAYABLE_WITH_LIMITATIONS | Natural route validated; lift/dynamite/bonus group; dynamite tile-update path not collision-verified. |
| 0x30 | Trolls' castle interior (0x30) — Keldor Castle | Y | 1/10 | S | Y | Y | Y | Y | Y | Y | N | ENGINE_TESTED_ONLY | Only via `0x2C` (archery); rope-bridge-kit pickup; untested. |
| 0x31 | Ocean-floor cave (0x31) — Beach Area | Y | 1/2 | N | Y | Y | Y | P | Y | Y | N | ENGINE_TESTED_ONLY | Gold-coin pickup whose handler flag is unused; T02; untested. |

**Room summary:** 9 `PLAYABLE_WITH_LIMITATIONS`, 40 `ENGINE_TESTED_ONLY`, 1 `INACCESSIBLE` (`0x10`). No room is `VISUAL_ONLY` or `DATA_ONLY` at *engine* level, but **through the documented default launcher only 8 of the 50 rooms exist** because it loads v0.15.

### Special room entries (`0x32`, `0x33`, `0x7A`–`0x7F`)

| Entry | Natural trigger | Implemented behavior | Player-facing status |
|---|---|---|---|
| `0x32` | Room `0x21` bottom exit → redirect to `0x18` | Redirect + spawn clamp implemented | Works |
| `0x33` | Room `0x12` top record threshold 4900 > room width 3072 | Redirect to `0x2E` implemented | Statically unreachable/unsatisfiable |
| `0x7A` | Room `0x00` bottom (`screen_y >= 0xBE`) | Saves state, restores saved room/checkpoint; bank-12 `$8001` screen body unmodeled | Respawn works; transition screen missing; natural trigger unverified |
| `0x7B` | Room `0x22` top exit `world_x > 1000` | Starts bank 9 *Showdown in Zaks' Tower*; returns room `0x22` `(1046,176)` | Mechanics implemented; **black screen**; ending missing; star gate blocks approach |
| `0x7C` | Room `0x1D` top exit `world_x > 300` | Bank 11 archery; result 0 → `0x1D`, nonzero → `0x2C` | Mechanics implemented/validated; **static screen** |
| `0x7D` | Room `0x2E` top exit `world_x > 200` | Bank 13 mine cart; results 0/1/2/3/4 → `0x2E`/`0x2E`/`0x12`/`0x18`/`0x1E` | Mechanics deep/validated; **black screen**; hidden stars missing |
| `0x7E` | Room `0x13` bottom or `0x1E` top `world_x > 2500` | Bank 14 rapids; result 2 → `0x1F`, 3 → `0x1D`, default → `0x13` | Core physics implemented; entity/finale partial; **static screen**; up/down unbound |
| `0x7F` | Room `0x1A` bottom `world_x > 1160` | Bank 10 Bubble Dizzy; result 0 → `0x1A`, nonzero → `0x12` | Partial mechanics; **black screen**; cutscene/entities missing |

---

## 4. World progression dependency graph

Derived from `world_graph.transitions` (127 transitions: 76 exit-list, 31 scripted, 4 secret-combo entries, 2 special redirects, 14 special-stub results), item gate descriptors, and engine behavior.

```text
NEW GAME (currently: direct IR initial state in 0x00; no title/menu)
  │
  └─ 0x00 Dizzy's house ──[record 09 Dizzy key used at door]──► 0x0E village hub
         │ (bottom exit 0x7A → checkpoint respawn; bank12 screen missing)
         ▼
  0x0E hub ◄──► 0x0D ◄──► 0x0F ──► 0x11 ──► 0x2D ──► 0x2E ──► 0x2F   (validated natural route; no item gating except wrench/lift)
    │             │         │            │
    ├─► huts: 0x02 (key 13→0x06), 0x04 (key 14→0x04), 0x0A→0x01 (key 15),
    │          0x0B→0x05 (key 16), 0x0C→0x07 (key 17), 0x0D→0x02 (key 18)
    │          0x03→hall, 0x08/0x09/0x0A/0x0B/0x0C treehouse paths
    │
    ├─► lifts: lift-key items 10/11/12/34/59 enable lift table entries via handler 3;
    │           wrench record 02 used at 0x2D control machine enables all 4 mine lifts
    │
    ├─► beach: 0x12 ↔ 0x15 ↔ 0x16 ↔ 0x31; 0x18 ↔ 0x17 ↔ 0x1E ↔ 0x1D; 0x13 ↔ 0x0F/0x1D/0x1E
    │
    ├─► pirate ship: 0x1F/0x1A/0x1B/0x1C/0x19; record 62 (Zaks handle) placed 0x1B
    │
    ├─► Keldor tunnels: 0x25–0x2B (side-edge special warps)
    │
    ├─► minigame entries (all currently visually incomplete):
    │    0x1D ──0x7C──► BANK 11 ARCHERY ──success──► 0x2C ──► 0x30 (bridge kit)
    │    0x13/0x1E ──0x7E──► BANK 14 RAPIDS ──2/3──► 0x1F / 0x1D
    │    0x1A ──0x7F──► BANK 10 BUBBLE DIZZY ──death/ending──► 0x1A / 0x12
    │    0x2E ──0x7D──► BANK 13 MINE CART ──1/2/3────► 0x2E / 0x12 / 0x18
    │    0x00 bottom ──0x7A──► BANK 12 transition screen (unmodeled) ──► same room
    │
    └─► Zaks' Castle: 0x18/0x21 → 0x20 ──[record 62 Zaks handle at door 7]──► 0x24 ──► 0x23 ──► 0x22
                                                                                   ▲
       0x22 stargate barrier: requires secret.popup_value == 0 (collect all 250 stars)
       Currently achievable decrements: 210 world entries + 10 bank14 = 220 → 30 missing
       0x22 top exit ──0x7B──► BANK 9 SHOWDOWN IN ZAKS' TOWER ──goal──► 0x22 (1046,176)
       Actual ending / Daisy rescue / credits: NOT IMPLEMENTED
```

### Progression conclusions

- **Start a new game and reach the final objective naturally? No.** A new-game state exists as the IR's initial room `0x00`, and a large portion of the world (including the validated 8-room route) can be traversed. But:
  1. The required star total for the `0x22` stargate cannot be met (220 of 250 available).
  2. All five mini-games are blind (static/black rendering), so the archery-gated branch (`0x2C → 0x30`), the mine-cart exits, the rapids exits, Bubble Dizzy, and the final tower sequence cannot be completed by a normal player with present visuals/input.
  3. The actual ending does not exist in the engine.
  4. The documented launcher does not load the 50-room world at all.
  5. Many quest/puzzle chains are bypassed rather than enforced: items are placed directly in the rooms and collectible on contact; quest rewards are not gated; several item-use handlers do nothing persistent.
- **Item dependencies actually enforced by the engine:** door keys (records 9, 13–18, 62) and lift keys/wrench via handlers 1, 3, 31; star gate via `popup_value`. Most other guide quest chains are not enforced as prerequisites.
- **Irreversible/blocking risks:** star gate unsatisfiable; room `0x24` fire never extinguished (`0749` never written); `0x10` unreachable; bank-10 natural ending path unverified; bank-12 `0x7A` screen missing; no game-over/title restart.

---

## 5. Player and gameplay mechanics inventory

Implemented in engine and IR v0.22; natural-input evidence mainly from the 8-room route and Phase 44-47 bank 9/13/14 captures.

| Mechanic | Status | Evidence / limitations |
|---|---|---|
| Horizontal movement, acceleration/friction | Implemented | Player update procedures, ROM timings; validated natural route and bank-9 controller capture 1,720 ticks |
| Jump / falling / gravity | Implemented | Velocity/gravity/landing procedures; validated in natural route |
| Collision | Implemented (static map) | Literal `$DFE0/$E08A`/`collision_pixel`; **dynamic terrain patches do not modify collision**; some item-built bridges/planks/graves are visual only |
| Terrain interaction | Partial | Lifts, moving platforms, springs, falling/crumbling objects, winch/portcullis mechanics implemented; swimming/drowning not modeled; fire extinguishing flag disconnected |
| Damage / death | Implemented (logic); unverified end-to-end | Meter/hit/hazard damage; F004 life-lost screen wired; no emulator capture of main-world death (`U48 runtime_verified=false`) |
| Respawn | Implemented | `death_respawn_tick`; checkpoint save/restore; F004 continue/game-over paths; no title/new-game restart UI |
| Animation | Implemented | `$D0C8/$D12E` machine + anim scripts; main-world render animated (38 distinct frames in 40 probes); mini-games animate only logically, not rendered |
| Invulnerability / temporary states | Partial | Hit timers, F004, launch/stun/fall modes modeled; some `U01/U02/U03` mode branches (submode 2, auto-movement, select menu) out of scope |
| Input | Partial | IR declares left/right/up/down/A/B/start/select; default keyboard only binds left/right/A/B/start; no gamepad |
| Pause / save | Missing | No pause, no persistence, no select menu |
| Faithfulness assessment | Good for core platforming | Main-world physics/collision/scripts are literal and validated on captured windows; gaps are quest/NPC/terrain-state wiring, swimming, and shell features |

---

## 6. Item and inventory coverage

- **Placement:** 62 of 64 T13 records (records 2–63) are placed as `t13_object` collectibles across 49 rooms; records 0–1 are `NOTHING` placeholders. Every placed item is active immediately and picks up on overlap in the use animation (`actor.state==0x11` or throw state). No quest prerequisite or visibility gating is enforced.
- **Inventory model:** 4-slot queue (`queue.a0..a3` / `queue.b0..b3`), display slots and compact record arrays, timers/shift, item-use B dispatch, consumption/clear, HUD inventory icon groups. Validated across transitions in engine tests and HUD presentation tests.
- **Persistence:** in-memory inventory/score/flags persist across room transitions and mini-games via `$E129/$E11F/$E142` save/restore (tests + captures). **No disk save/load.**
- **Item-use handlers:** 32 descriptors cover all 64 record indices; 29 `full`, 3 `descriptive` (records 50, 53, 58).
  - Working with persistent gameplay consequences: door keys (handler 1: 8 records), lift keys (handler 3: 5 records), wrench (31), axe bridge state (6), rug/spike flag (13), winch (15), pickaxe rising-platform flag (18), chicken/rug flag (9), dynamite state (25), chest/medicine/Pogie/cymbals partial flags (10/14/22/24), scripted gate (5, tile patch + guard flag), green bean (7, tile patch), crowbar (12, tile patch), rope bridge kit (16, tile patch), spade (17, tile patch), plank (29, tile patch).
  - **No persistent effect:** `noop` handler 0 — records **0, 1, 20, 21, 22, 23, 24, 25, 26, 27, 31, 37, 43, 44, 48, 49, 54, 55** (includes aqualung, flippers, umbrella, crossbow, dragon egg, recipe, straw, and other passive/quest items); stub handler 4 — **record 7 rope**; animation-only `room_animation_effect` — records **4, 5, 6, 28, 30, 32, 56, 57, 63** (engine ignores `animation_slot` state; e.g., water bucket/fire, salt/water, rum/Blackheart, weed killer, gold coins/troll, shamrock/leprechaun); `descriptive` handlers 20/21/24 (cage, match, cymbals partial).
  - **Flags written but not used for gameplay:** `$0724` (frog), `$0725` (cow/coin), `$0727` (chest draw only), `$072E` (dialog/draw only), `$0745` (dialog/draw only), `$03C3` (guard only), `$0749` (fire) read but **never written**, `$0726` (rope) read but **never written**.
- **Missing item/menu functions:** item pickup name/description display; inventory selection/scroll UI beyond fixed 4 groups; puzzle prerequisite enforcement; NPC reward exchanges (Prince Clumsy/crossbow, Dylan/cow, Dozy/rug, Grand Dizzy/dragon egg, Blackheart/rum, shopkeeper bean, leprechaun, troll, Armorog); drop/use-in-place semantics for items that should rest in the world.
- **Required items obtainable naturally?** All placed items are collectible once their room is reachable (and the rooms mostly are); the natural route verified key, rope, wrench. However quest items are effectively granted without completing their quests, and several item uses that should change the world do nothing. This is both over-permissive (puzzles skipped) and under-functional (world effects missing).

---

## 7. Puzzle and progression coverage

Guide-derived 12 quest chains (Phase 13A `GAMEPLAY_QUEST_DEPENDENCY_GRAPH.json`) vs current engine:

| Quest | Guide chain | Current engine status |
|---|---|---|
| Q01 Grand Dizzy's medicine | Bottle + mushroom + star plant → cauldron → medicine → Grand Dizzy | **Partial/cosmetic**: medicine trigger/dialog event + slot scan exist; ingredients/full bottle are directly collectible; `room_animation_effect` scoring only; no enforced crafting or reward gate |
| Q02 Pogie → Dylan | Cage Pogie → give to Dylan → pygmy cow | **Event only**: Pogie trigger dialog event, cage handler flag `0745` draw/dialog; no text, no exchange logic; pygmy cow pickup already placed |
| Q03 Dora → Prince Clumsy → crossbow | Frog to Prince Clumsy → crossbow | **Partial/event**: frog handler sets `0724` (unused), song/slot scan; crossbow pickup already placed/noop |
| Q04 Denzil and straw/match/flippers | Straw + match → unfreeze Denzil → flippers | **Not wired**: match handler descriptive; rope script `$0726` unset; flippers noop |
| Q05 Dozy and cymbals/rug | Cymbals wake Dozy → rug | **Partial**: cymbals sets `0731` for dialog/draw/music; rug pickup direct; no text/reward gating |
| Q06 Blackheart and rum | Give rum → enter ship | **Cosmetic**: rum handler animation only; ship rooms already reachable |
| Q07 Troll castle & bridge kit | Bridge kit → graveyard gap → skull key | **Partial**: archery result 1 leads to `0x2C→0x30` (kit), but kit/spade only patch tiles; no collision change; archery screen static |
| Q08 Mine dragon + golden egg | Golden egg from Grand Dizzy → dragon lair | **Partial**: `$B43F` dragon-egg lair effect implemented/static-tested; egg record 48 placed directly; medicine reward not enforced |
| Q09 Dragon's lair & shamrock | Shamrock → leprechaun moves | **Cosmetic**: shamrock handler animation only; no NPC gate |
| Q10 Shopkeeper coin/bean | Coin → shopkeeper → bean | **Cosmetic**: coin handler flag `0725` unused; bean placed directly; no exchange |
| Q11 Graveyard spade/bucket/trampet | Spade digs grave → bucket/trampet → water bucket/fire | **Partial/broken**: spade tile patch only; bucket/trampet noop; water bucket animation only; `$0749` fire clear never set |
| Q12 Zaks' Castle final access | All stars → stargate → tower → ending | **Blocked/incomplete**: 220/250 stars; stargate barrier logic present; bank 9 returns to `0x22`; no ending/credits |

**Puzzle elements that work as gameplay gates:** door-key transitions (record 9, 13–18, 62), lift/elevator keys and wrench (`handler 3/31`), rug spike safety (`073C`), pickaxe rising platform (`00F8`), dynamite blast (`mine.dynamite_state`), winch/portcullis state (`0722`), chicken/rug state (`00F9`).

**Puzzle elements represented only cosmetically or not at all:** terrain-changing item uses (plank, crowbar, spade, rope bridge kit, green bean, salt, water bucket/fire, one-ton weight), NPC/quest exchanges, dialogue/hints, item names, proper reward gating. These need a short program of targeted engine tests (`Category D` below) to determine which actually block intended routes; several are already known broken (`0749`, `0726`, animation slots ignored).

---

## 8. Enemy and hazard coverage

| Category | Inventory | Status |
|---|---|---|
| T02 handler 1 `oscillating_object_h1` | 3 handlers | Implemented; handler-1 controlled capture validated |
| T02 handler 4 `wandering_object_h4` | 22 handlers | Implemented; room `0x25` controlled capture validated |
| T02 handler 7 `falling_object_h7` | 7 handlers | Implemented; controlled drag capture validated |
| T02 handler 11 `moving_object_h11` | 27 handlers | Implemented; rooms `0x1B`, `0x1D`, `0x1F`, `0x22` captures |
| Overlap toggles / oscillating / bouncing / moving platforms / bonus pickups | 79 / 53 / 25 / 29 / 9 / 30 / 27 handlers | Implemented in engine; presentation OAM composer covers all; natural/controlled coverage partial (unmodeled count 0) |
| Wandering hazard objects | 21 handlers | Implemented (`t02_wandering_hazard_group`); some rooms no emulator capture |
| Bank-0 dynamic mechanisms | `burn_b0f2`, `river_aaf2`, `crumble_a4b6`, `launch_9793`, `rug_launch_a845`, `overlay_bbc8`, `winch_8e75`, `portcullis_draw_8fef`, `mine_cart_trigger`, `dynamite_blast_sequence`, `dragon_egg_lair_effect`, `special_warp_bb7e`, `rising_platform_952e`, `spring_a996`, `floor_drift_9afe`, `popup_spin_aeee`, etc. | Implemented and mostly controlled-entry validated (`phase-36-39` 0 mandatory mismatches); **fire clear state missing** (`0749`); some visual/dialog side effects cosmetic |
| Hidden secret stars | 210 main-world entries across 49 rooms + 10 bank14 minigame entries | Engine scan implemented; OAM sprite composer exists; **30 stars missing from banks 9/10/11/13** |
| Mini-game hazards/enemies | Bank 9 enemy/hazards; bank 10 arena entities; bank 11 targets/hazards; bank 13 obstacles; bank 14 entity/crocodile | Bank 9/11/13 mechanics implemented; bank 10 entities/arena **missing**; bank 14 entities **partial**; all invisible on screen |
| Required vs optional | Most world hazards are standard platforming obstacles; the mini-game hazards and star pickups are required for complete play | Remaining gaps are gameplay-critical primarily in banks 10/14 and stars |

---

## 9. Five-mini-game readiness matrix

| Bank | Name / entry | Enter naturally? | Intro / normal gameplay | Controls | Obstacles/hazards | Success / fail | Return & state preservation | Presentation | Classification | Smallest effort to make playable |
|---:|---|---|---|---|---|---|---|---|---|---|
| 9 | Showdown in Zaks' Tower — `0x7B` (room `0x22` top, wx>1000) | Route exists in IR; gated by unsatisfiable star barrier; bank-9 entry controlled-validated | Full literal port incl. title walk/ready/play, prelude CPU approximation; validated 1,720-tick input capture | Left/right/A jump — bound | Enemy/hazards/death implemented | Goal → room `0x22` `(1046,176)`; game over resets/F004; success returns but **no ending** | Save/restore verified; inventory/score persist | **Black** static frame; 0 pixel change/180 ticks | **PARTIALLY_IMPLEMENTED** (mechanics strong, presentation/ending missing) | Add dynamic bank-9 rendering (player, enemy, hazards, scrolling, HUD); wire post-goal ending; verify visible playthrough — **MEDIUM** |
| 10 | Bubble Dizzy — `0x7F` (room `0x1A` bottom, wx>1160) | Yes (IR exit) | Health drain/scroll/input/score/death/ending state machines; **intro/cutscene, arena entities, tile collision missing**; ending only normalized exact | Left/right/A accel — bound | Arena entities/hazards missing | Death → `0x1A`; ending → `0x12`; natural ending path unverified | Save/restore wired | **Black**; 0 pixel change | **PARTIALLY_IMPLEMENTED** | Port intro/cutscene + arena entities/tile collision + dynamic rendering; validate natural ending — **HIGH** |
| 11 | Archery Game — `0x7C` (room `0x1D` top, wx>300) | Yes | Mechanics **IMPLEMENTED_AND_VALIDATED** (controls, targets, projectiles, hazards, timers, success/fail) | A shoot, B rise/duck, left/right; up/down declared but **not bound** | Complete in engine | Success → `0x2C`; fail → F004 → `0x1D`; commit ticks validated | Verified | **Static frame** (11,606 non-black pixels, 0 change) | **PARTIALLY_IMPLEMENTED** (blind screen) | Add dynamic bank-11 OAM/sprites/targets/projectile/HUD rendering; bind up/down; visual playtest — **MEDIUM** |
| 13 | Mine Cart Ride — `0x7D` (room `0x2E` top, wx>200) | Yes | Full literal loop/track/objects/obstacles/exits/crash validated tick-exact (370 ticks); **hidden-star collection missing** | Left/right/up (up **not bound**); crash/track mechanics | Track obstacles/crash/crumble implemented | Exits 1–4 + crash mapped; return ticks exact (e.g., exit 1 tick 217) | Verified | **Black**; 0 change | **PARTIALLY_IMPLEMENTED** | Dynamic bank-13 rendering + bind up + hidden-star scan + F004 visual fix — **MEDIUM-HIGH** |
| 14 | Dizzy Down the Rapids — `0x7E` (room `0x13` bottom / `0x1E` top wx>2500) | Yes | Intro/steering/collision/scroll/heal/exits validated core; **entity/crocodile partial; special completion phase partial**; 10 hidden secrets implemented | Right/left/up/down — **up/down not bound** | Entity/crocodile rewards/hits partial | Exits 2/3 → `0x1F`/`0x1D` exact tick 1016; default → `0x13`; special finale simplified | Verified (inventory/score persist) | **Static frame** (6,272 non-black pixels, 0 change) | **PARTIALLY_IMPLEMENTED** | Bind up/down; finish entities/crocodile + special completion; add dynamic rendering; playtest — **MEDIUM-HIGH** |

**Also:** special entry `0x7A` (bank 12 `$8001` arg `$87`) is a checkpoint-respawn transition screen; engine returns to the saved room but the bank-12 screen body/visual is **not implemented** (limitation, likely Category B unless play shows it is hit on normal routes).

**Overall:** mechanics tiers are good-to-strong (bank 11/13 complete, bank 9 strong, bank 14 core, bank 10 partial), but **player-facing mini-games are not playable today** because their screens do not animate and input lacks up/down.

---

## 10. Graphics and animation readiness

### Available / validated

- **50/50 room presentation data**: CHR 2bpp assets (51 files), background tilemaps + attributes + collision, palettes (103), T13 object tile sheets, sprite palettes, HUD tiling, item-use animation tables, metasprite descriptors (121 descriptors, 210 KB), 52 tilemaps.
- **Static validation 50/50** pixel-perfect vs ROM-only extraction (`phase-32-35/evidence/static_presentation_validation.json`).
- **Main-world renderer**: full multi-room pipeline — background + dynamic patches, sprite sources (436 total), per-room priority pass, 8-sprites/scanline composition, HUD window, inventory icons, meter, hidden-secret star, celebration popup, bank-0 draw events, vertical lifts, script-stream draws. Renderer renders all 50 rooms without error; room-0 probe produced 38 distinct frames over 40 ticks.
- **Dynamic emulator validation** exists for **10/50 rooms** (`0x00, 0x0B, 0x0D, 0x0E, 0x0F, 0x11, 0x13, 0x2D, 0x2E, 0x2F`; phase 32-35 audit) plus controlled captures of `0x16, 0x18, 0x1D, 0x1F, 0x22, 0x1B, 0x25` and mini-game entry checkpoints. The other rooms have static/controlled coverage only.
- **Mini-game entry assets**: loader replay (`D3BD/D98B/DE1C/FA45`), CHR/NT/palette snapshots, F004 CHR rows/palette/OAM slots 18–62 byte-exact at checkpoints 440/520.

### Gaps by impact

- **Critical:** no per-frame dynamic mini-game rendering (player/targets/hazards/obstacles/scroll/HUD/intro), producing 3 black screens and 2 frozen screens; missing ending/credits screen (ROM credits text exists but no asset/UI); missing title/logo/menu (bank 12 logo/title screens known from MesenCE captures/docs but not extracted/modeled); missing dialogue/text rendering (no text resources/UI; `dialog.open` events only).
- **Important:** F004 life-lost screen background nametable prehistory missing — pixel comparison 56,680/57,344 differ; screen can appear wrong/blank although CHR/OAM/palette are exact. No item-name pickup display; some dynamic OAM groups excluded in older scopes (ambient/decor partially covered by newer composer); title/menu/game-over screens absent (U58).
- **Optional / non-goals:** exact per-frame OAM cursor, PPU raster scanline timing, scanline-192 0–7 px phase, CHR predecessor stale bytes, palette prehistory bytes, exact PPU nametable streaming pacing, decompressor scratch `$0719`. Do **not** rebuild a PPU emulator or exact OAM replay for these.

**Animation:** main-world animation scripts/timers are implemented and render; mini-game animation state machines tick in engine but are never drawn. Transition loading visuals (black → backdrop → full) are modeled in `renderer_v15`.

---

## 11. Music and sound readiness

Classify the layers explicitly:

| Layer | Status | Evidence |
|---|---|---|
| Original music tracks identified | **Yes** | 20 song entries with 4-channel pointer sets (`table.audio_song_ch*_*`); 10 distinct room songs (`table.song_request_by_room`: 0,2,7,8,9,10,11,12,16,18) |
| Patterns/sequences extracted | **Yes** | 4,281-byte pattern region, arpeggio tables, instrument tables, SFX tables, 19-song SFX channel override map, tempo/period tables — all in Game IR v0.22 tables |
| Music/SFX data decoded (semantics) | **Yes** | `ApuDriverCore` (`src/game_ir/systems/audio_driver.py`) is an exact register/state model of bank-8 `$93A2-$9961` + `$EFF0/$F98D`; validated against 2,002 captured frames / 24,924 APU register writes (0 mismatches) |
| Engine generates sound/music events | **Yes** | Room-change deferred song requests (`song_request_by_room`), SFX trigger events, `apu.register_write` events; probe generated 945 APU writes in 120 ticks |
| Audio playback implemented | **No** | Only `WaveApproxAudioSink` plays a single 80 ms square blip for `sfx_id==9`; ignores all music and other SFX; nothing writes `$4000-$4015` to a mixer |
| Integrated into gameplay | **No** | No audible music on rooms/transitions/minigames; no SFX beyond SFX 9 |

**Simplest reliable path:** implement a small NES APU synthesizer (2 pulse, triangle, noise, status/length/envelope/sweep; no DPCM needed unless analysis shows otherwise) that consumes the existing per-frame register-write stream from `ApuDriverCore` and feeds `pygame.mixer` (or pre-render each song/SFX to WAV via the same synth and play samples at runtime, with song switching via `$EFF0`/deferred countdown already modeled). Because register semantics are already exact, this preserves recognizable original music/SFX without emulating the CPU/PPU. Handle pause (driver `pause`/`$4015`), song transitions, SFX-over-music channel save/restore (already modeled in driver state). **Effort: MEDIUM; no further ROM reverse engineering needed.** Exact hardware waveform equality is Category C, not required.

---

## 12. Runtime and target-platform readiness

| Capability | Current state | Needed for release |
|---|---|---|
| Application startup | `runtime/run_room0_prototype.py` / `python -m game_ir.presentation`; starts in room 0 | Point to v0.22 IR by default; add title/logo boot; bundle assets |
| Main menu / new game | **Missing**; initial state is new-game equivalent | Title screen + New Game/Continue/Options; reset-profile new game |
| Game loop | Fixed 60 Hz scheduler; ~32 fps measured step+render at 256×224 on this machine (no scale) | Optimize render (cache backgrounds/CHR, cheaper blits) and/or decouple; target 60 fps |
| Input mapping | Keyboard left/right/A/B/Start only; no up/down/select; no gamepad; no rebinding | Bind all 8 actions; keyboard + controller; config |
| Rendering performance | ~32 fps step+render; evidence ~0.41 s / 10 end-to-end frames | Cache static layers/backgrounds, avoid per-frame Python per-pixel work; measure on target |
| Audio playback | Only SFX 9 blip; no music/SFX | Full APU synth or pre-rendered audio + mixer; volume/mute |
| Pause / resume | **Missing** | Pause overlay; stop/resume engine/audio |
| Restart | `R` restarts scenario in prototype | Title/game-over restart; restart from pause |
| Save / load | **Missing** | Versioned JSON save of engine variables/flags; save at safe states; load/continue |
| Error handling | CLI catches `GameIrError`; runtime traceback otherwise | User-facing error dialog/fallback; asset validation at startup |
| Window resizing / scaling | Fixed `--scale` integer nearest-neighbour; DPI aware; no resize/fullscreen | Resizable/fullscreen with aspect-preserving nearest scaling |
| Asset packaging | Assets under gitignored `output/semantic-model-v2/phase-48-51/`; loader resolves relative to IR JSON; `pygame` not declared | Bundle release IR + assets in package; declare dependencies; reproducible build |
| Standalone executable | **Missing** | PyInstaller (or chosen target) one-folder build with launcher/test |

**Target platform:** not confirmed by the owner. **Recommended simplest architecture:** keep the Python 3.13 + `pygame` desktop app and deterministic Game IR v0.22 engine; package as a PyInstaller **one-folder Windows desktop executable** first. The engine is already platform-independent data-driven Python, so a web/Godot/console front-end remains possible later without rewriting gameplay. Decisions that depend on target: packaging format (PyInstaller vs web export vs engine port), controller API (pygame joystick vs browser Gamepad API), audio backend (pygame mixer vs WebAudio), save-file location, and distribution size/asset licensing.

---

## 13. Outstanding limitations classified A / B / C / D

### CATEGORY A — required for playable completion

| ID | Limitation | Evidence / impact | Fix / test | Cost | Needs new ROM RE? |
|---|---|---|---|---|---|
| A1 | Launcher defaults to v0.15 IR (8 rooms); v0.22 not default | `app.py` `ACTIVE_GAME_IR = PHASE20_23_GAME_IR`; 42 rooms absent on normal launch | Switch default + smoke test | LOW | No |
| A2 | Actual ending/credits/Daisy rescue missing | ROM credits text at ~`0x2EC00`; IR has no ending state/asset; `0x7B` returns to `0x22` (1046,176) | Identify ending trigger/routine (emulator run + bank12/bank-11/bank-0 disasm), implement sequence and UI | MEDIUM | Yes (small) |
| A3 | 250-star gate unsatisfiable (220/250) | `secret.popup_value` init 250; 210 main hidden secrets (`table.secret_rooms`); only bank14 decrements `$0770` (10 entries); banks 9/10/11/13 have no star scan | Add star collection in banks 9/10/11/13 (30 stars); test counter reaches 0 and barrier clears | MEDIUM | Yes (small) |
| A4 | Mini-games have no dynamic visuals | Probe: 0 pixel changes/180 ticks; banks 9/10/13 black; 11/14 static; renderer only snapshots + F004 OAM | Implement per-frame mini-game rendering (semantic sprites/background/scroll/HUD) for all banks | HIGH | No for data (tables/descriptors exist); some RE for sprite mapping |
| A5 | Bank 10 intro/cutscene/arena entities/tile collision missing | v0.22 report; normalized ending only; natural ending unverified | Port `$8A82-$8D4C`, `$80D2-$8186`, arena `$8650-$8A7B`, `$8E47/$8E54/$85CA` | MEDIUM-HIGH | Yes |
| A6 | Bank 14 entity/crocodile/special completion partial | `$86D6/$8990/$89ED/$8BBE`, `$9528/$9692` incomplete | Finish entity/crocodile behavior + special completion | MEDIUM | Yes |
| A7 | Audio not playable | Only SFX9 square blip; no waveform synth | APU synth fed by existing register stream + mixer | MEDIUM | No |
| A8 | Title/menu/new game/pause/game-over/restart shell missing | U58; Engine starts at room 0; no UI | Implement title/menu flow, pause, game-over restart, reset profiles | MEDIUM | Minimal (title art/strings) |
| A9 | Missing input bindings up/down/select + no controller | `default_key_bindings` lacks up/down; bank13/14 need up/down; select unused | Add bindings, controller mapping, rebinding | LOW | No |
| A10 | Required item/puzzle world effects not wired | `$0749` fire never set; `$0726` rope never set; animation slots ignored; `noop`/stub records 19; tile patches don't change collision; quest chains unenforced | Wire persistent state + collisions/triggers for required puzzles; at minimum bucket/fire, rope, bridge/plank/salt/bean/spade, NPC reward gates; verify route | MEDIUM-HIGH | Partly (handler side effects) |
| A11 | No standalone build / undeclared pygame / assets not bundled | `pyproject.toml`, `requirements.txt`; assets under `output/` | Bundle IR/assets, declare dependency, PyInstaller build + launch test | LOW-MEDIUM | No |

### CATEGORY B — quality improvements

| ID | Limitation | Impact | Recommended fix | Cost |
|---|---|---|---|---|
| B1 | No dialogue/text/item-name rendering | Story, hints, pickup names, NPC feedback invisible; `dialog.open` events unused | Extract ROM message/item/room text; add text box/UI; render item names on pickup | MEDIUM |
| B2 | F004 life-lost screen background wrong (pixel diff 56,680/57,344) | Ugly/unreadable failure screen; game-over prompt invisible | Render own life-lost background using existing CHR/OAM/palette + reconstructed tiles or captured screen asset | MEDIUM |
| B3 | `0x7A` bank-12 transition screen missing | Missing visual on room-0 bottom special path | Port/reproduce bank-12 screen or minimal equivalent | LOW-MEDIUM |
| B4 | Runtime presentation validated only 10/50 rooms | Visual defects in 40 rooms may be hidden | Automated render comparison / manual sweep of all rooms using natural state | MEDIUM |
| B5 | Save/load absent | No progress persistence | Add JSON save/load at room boundaries/save points | MEDIUM |
| B6 | Performance ~32 fps | Game feels sluggish, not 60 Hz | Cache static backgrounds/tiles, precompute surfaces, optimize per-pixel loops | MEDIUM |
| B7 | Window resize/fullscreen/gamepad/rebinding | Usability gap | Add display scaling modes + controller config | LOW |
| B8 | Optional quest/NPC flavor and exact item animation slots | Fidelity gap | Only after required puzzles; reuse extracted text/sprites | MEDIUM |

### CATEGORY C — research-only residual (do not spend initial-release time)

| ID | Limitation | Why it is non-player-critical |
|---|---|---|
| C1 | Bank 10 frame-phase −4, bank 11 frame phase +1, bank 13 `$74` phase, bank 14 RNG 3-step prehistory | Diagnostic parity offsets; alignment matches; no player-visible logic difference |
| C2 | Dynamic CHR/NT/palette byte residuals (bank 11 552/1376 NT, bank 9/13 palette prehistory, bank 14 39 CHR bytes, bank 10/11/13 entry palette/NT differences) | Internal renderer fidelity; semantic presentation is the goal |
| C3 | F004 nametable prehistory pixel exactness | Exact PPU replay not required; B2 covers visible usability |
| C4 | Hidden-star cooldown `$0590`/`$CFC6` sprite-0 raster timing, OAM cursor residual | Presentation cadence only |
| C5 | Scanline-192 0–7 px phase, C500 streaming pacing, decompressor scratch `$0719`, scanline raster details | Invisible during normal play |
| C6 | 21 pre-existing historical test failures (preservation/evidence tests, `phase7`, `chr_ram_timeline`) | Test-suite hygiene only; failure set unchanged |
| C7 | Bank 9 unsynchronized prelude CPU-cycle approximation | Timing approximation; mechanics validated |
| C8 | Exact APU waveform/register-timing equality beyond current model | Recognizable audio is sufficient; register stream already exact |
| C9 | Unreachable `0x33` unsatisfiable guard, unused `0x10` room, T13 `NOTHING` records 0–1 | ROM oddities; no player impact |
| C10 | Special entries / minigame body fixed-point alignment edge cases already validated | No player-facing difference |

### CATEGORY D — unverified; smallest practical test

| ID | Uncertainty | Smallest practical test |
|---|---|---|
| D1 | Do plank, salt, green bean, crowbar, spade, rope bridge kit, one-ton weight, winch/portcullis, dynamite and similar tile-patch handlers actually gate any route in the engine's collision maps? | In engine/emulator, attempt natural route through each affected room with and without item use; record whether passage/exit is possible. Compare to ROM collision/PPU behavior. |
| D2 | Does room `0x24` fire block progression without `$0749` clearing? | Drive player across room `0x24` in engine with right/jump inputs; observe meter/lives/position over 600 ticks; repeat in MesenCE. |
| D3 | Can the `0x22` stargate barrier be bypassed by jumping/alternate route while `popup_value != 0`? | Scripted input sweep around barrier in engine + emulator; check if top exit `0x7B` is reachable with 250 stars counter untouched. |
| D4 | Is each mini-game naturally enterable and completable by real input (beyond state-injected tests), especially bank 10 ending and bank 14 result 2? | After dynamic rendering/input fix: full playthrough each minigame in interactive app; capture success and fail paths, state restore, and return rooms. |
| D5 | Runtime visual correctness of the 40 rooms not dynamically emulator-validated | Render engine frames at room entry/action checkpoints and diff against MesenCE captures for each room (or visually inspect). |
| D6 | Are all 250 stars actually obtainable and does `secret.popup_value==0` open the stargate and show the ROM "WELL DONE" text? | Engine/emulator run after adding 30 minigame stars: collect all, check counter 0, barrier pass, text/music, tower entry. |
| D7 | Whether natural `0x7A` room-0 bottom trigger occurs in normal play | Drive/simulate room 0 floor/fall; verify `$88/$89` checkpoint write and bank-12 screen need. |
| D8 | Whether all 127 transition records and 49 special warp side edges are reachable/operational through player input | Automated route/coverage bot or manual sweep; log visited rooms/edges vs `world_graph.transitions`. |
| D9 | Save/load and long-run stability across transitions/mini-games | After implementing save/load, 30+ minute scripted playthrough with hashes/save reload equality and no crash. |
| D10 | Performance on the eventual target platform | Benchmark on owner's target hardware after renderer optimization; verify 60 fps with audio. |

---

## 14. Estimated remaining implementation effort

Assumes one experienced developer, reusing existing v0.22 engine/assets; excludes exact PPU/OAM/RAM parity work. ROM RE estimates are small-to-moderate and could shift ±50%.

| Work package | Relative cost | Rough effort | New ROM RE? |
|---|---|---|---|
| WP1 Runtime shell, launcher, input, title/menu, save/load, packaging | LOW–MEDIUM | 4–8 days | Minimal (title/logo/menu assets/text) |
| WP2 Audio playback (APU synth + mixer/integration) | MEDIUM | 4–7 days | No |
| WP3 Mini-game playability (dynamic rendering + bank 10/14 logic + stars + inputs) | HIGH | 15–30 days | Yes (bank 10/14 logic, some sprite mapping, 30 stars) |
| WP4 World puzzle/quest/dialogue completion (required item effects, text UI, gates) | MEDIUM–HIGH | 8–15 days | Partly (handler side effects/messages) |
| WP5 Ending & release flow (credits/ending state machine, post-Showdown sequence, final verification) | MEDIUM | 4–8 days | Yes (small) |
| WP6 Full playthrough, visual sweep, performance & release polish | MEDIUM | 5–10 days | No |
| **Total** | | **~40–78 developer-days (8–16 weeks solo; less with parallel help)** | |

Cost-conscious cuts: postpone optional quest flavor, exact mini-game frame fidelity, save/load (if target release allows start-to-finish sessions), and all Category C work. The minimum path to a playable ending still requires WP1 (launcher/input/title flow), WP2 (audio), WP3 (mini-games visible/completable + 30 stars), WP4 (only route-critical puzzles/ending gate), WP5 (ending), WP6 (verification/package).

---

## 15. Prioritized completion roadmap

Order optimizes a player reaching the real ending as soon as possible; dependencies are explicit. Each package is outcome-oriented (no approval checkpoints).

### WP1 — Runtime Shell, Input & Buildable Game (do first; unblocks manual playtesting)

- **Objective:** Launch the full 50-room game with correct input, real menu flow, and reproducible startup.
- **Implement:** point default launcher at v0.22 release IR; bundle/copy release IR+assets into a release directory; add up/down/select bindings and gamepad mapping; title/logo/new-game/continue screen; pause; game-over → title/restart; basic JSON save/load at room boundaries; declare `pygame`; add PyInstaller one-folder build + smoke test; resizable/fullscreen integer scaling.
- **Reuse:** `presentation/app.py`, `session.py`, `input_adapter.py`, `reset_profiles` metadata (`reset.game_over_new_game`, `reset.cold_reset`, `reset.death_respawn`), `pygame` adapter; bank-12/MesenCE title references for a recognizable title (or extracted graphics).
- **Missing:** UI screens/pause/save, packaging config, key mappings.
- **Dependencies:** None.
- **Acceptance:** clean build launches standalone; default IR reports v0.22/50 rooms; all 8 input actions work; new game starts at `0x00`; pause/restart/save/load round-trip works; title screens render.
- **Effort:** LOW–MEDIUM. **Player result:** installable game you can launch, control, pause, save, and restart.

### WP2 — Audio Playback (parallelizable with WP1)

- **Objective:** Make all music and sound effects audible and synchronized.
- **Implement:** NES APU synthesizer (pulse×2, triangle, noise; envelopes/sweeps/length; `$4000-$4015`) consuming existing `ApuDriverCore` register-write stream; pygame mixer 44.1/22 kHz stereo or mono output; room/minigame song switching via existing deferred song events; SFX events; pause/mute/volume; avoid blocking game loop (pre-render/cache or threaded mixer).
- **Reuse:** `audio_driver.py`, all `table.audio_*` data, engine `audio_driver_tick`, music/sfx event emission, `WaveApproxAudioSink` hook point.
- **Missing:** waveform synthesis/playback, event-to-sink routing for all SFX/music.
- **Dependencies:** None (WP1 only for final packaging).
- **Acceptance:** music plays in rooms and mini-games; room transitions switch songs per `song_request_by_room`; SFX 3–20 audible at correct events; pause/mute works; no frame pacing regression; deterministic register stream unchanged.
- **Effort:** MEDIUM. **Player result:** recognizable original music and effects.

### WP3 — Mini-game Playability & Star Completion

- **Objective:** Every mini-game is enterable, visible, controllable, winnable, losable, and returns correctly.
- **Implement:** per-frame mini-game presentation for banks 9/10/11/13/14 (background scroll/nametable streaming, player sprite animation, targets/hazards/obstacles/projectiles, HUD/meter/lives/timer, intro/ready/cutscene text/objects); finish bank 10 intro/cutscene/arena entities/tile collision; finish bank 14 entity/crocodile motion + special completion; add hidden-star collection for banks 9/10/11/13 (30 remaining stars, reaching 250); bind up/down in launcher; fix F004 failure screen visuals (B2) so life-lost/game-over screens are legible.
- **Reuse:** `minigame_presentation.py` (PPUReplay/FA45/loader replay), `minigame_oam.py`, engine `_mg19/20/21/22_*` state machines, ROM tables/`mg_*_romdata`, existing MesenCE captures for reference, metasprite descriptors.
- **Missing:** dynamic frame drawing, bank 10/14 residual logic, 30 minigame stars, up/down bindings.
- **Dependencies:** WP1 for input/playtest; can start rendering work independently.
- **Acceptance:** each of the 5 mini-games shows moving player/obstacles and can be completed and failed through keyboard input; natural entry and return rooms correct; state/lives/inventory/score preserved; all 250 stars obtainable; documented playthrough of each success and failure path.
- **Effort:** HIGH. **Player result:** mini-games (including gating archery, mine-cart routes, rapids, Bubble Dizzy, final Showdown) actually playable.

### WP4 — World Puzzle, Quest & Dialogue Completion

- **Objective:** Required puzzles/items react correctly and the intended progression/quests work with visible feedback.
- **Implement:** text system (extract ROM item names, room descriptions, dialogue/message strings; render text boxes and item pickup labels; map `dialog_id`s); wire `animation_slot`/item-use effects into persistent world state and collision/triggers for required puzzles: water bucket/fire (`0749`), rope (`0726`), plank, salt/water, green bean, crowbar, spade, rope-bridge kit, one-ton weight, winch/portcullis, medicine/cauldron/rewards, NPC exchange/reward gates (at minimum those needed for the real route; then remaining quests); ensure star-gate "WELL DONE" message and barrier behavior.
- **Reuse:** item handler descriptors/notes, room-script configs, existing flags/vars, `_bc_dialog` event, T13/door/lift tables, MesenCE captures and disassembly.
- **Missing:** text assets/UI; persistent state/collision updates for animation/tile-only handlers; quest gating/rewards.
- **Dependencies:** WP1 (text UI), partial overlap with WP3 (star gate).
- **Acceptance:** all route-critical quests solvable via intended interactions; pickups/uses persist and affect terrain/collision/NPC state; dialogue text visible; automated tests for each required interaction; no progression soft-lock.
- **Effort:** MEDIUM–HIGH. **Player result:** the game feels like Dizzy — items, puzzles, NPCs, and feedback work and make sense.

### WP5 — Ending & Final Sequence

- **Objective:** Complete the actual game ending from Showdown in Zaks' Tower / stargate to credits.
- **Implement:** identify and port the ending trigger/state machine and credits/Daisy rescue sequence (ROM text at ~`0x2EC00`); ensure Showdown success + all-stars state advances to ending; render ending text/graphics and play ending music; transition to title/credits/restart; final save/score handling.
- **Reuse:** ROM disassembly/analysis artifacts, MesenCE for observing original ending, existing renderer/audio/UI.
- **Missing:** ending routine identification and implementation; ending UI/assets.
- **Dependencies:** WP3 (complete Showdown/stars), WP2 (ending music), WP4 partially (stargate), WP1 (flow).
- **Acceptance:** from a valid new game (or verified equivalent state), completing all stars, passing the stargate, and finishing Showdown reaches a real ending/credits screen and returns to title/new game; documented end-to-end playthrough capture.
- **Effort:** MEDIUM. **Player result:** the game can actually be finished.

### WP6 — End-to-End Validation, Polish & Release Package

- **Objective:** Prove the complete game is stable, complete enough, and shippable.
- **Implement:** automate/record full playthrough covering all 50 rooms, required items/puzzles, all 5 mini-games success+failure, death/respawn/game-over, save/load; fix defects; resolve all Category D tests; render-check the 40 unvalidated rooms; optimize rendering/audio performance to 60 fps on target; finalize standalone build, controls/help screen, versioning, and documentation; leave Category C restrictions documented.
- **Reuse:** existing headless engine, scenarios, MesenCE captures, test suite, new feature tests.
- **Missing:** full-playthrough harness, performance optimization, final packaging/QA docs.
- **Dependencies:** WP1–WP5.
- **Acceptance:** release acceptance criteria in §17 all pass; no progression-blocking defects; standalone executable runs a complete playthrough; performance acceptable; noncritical limitations documented.
- **Effort:** MEDIUM. **Player result:** a reliable, launchable, complete playable Dizzy reconstruction.

---

## 16. Recommended target architecture

- **Keep the current architecture:** deterministic **Game IR v0.22** data + Python `Engine` + pygame presentation. It is already data-driven and platform-independent; a rewrite would throw away validated work.
- **Recommended first target:** Windows 11 desktop standalone via **PyInstaller one-folder** (or one-file) bundling:
  - Python runtime + `src/game_ir` package,
  - `pygame` (declared dependency),
  - a release copy of v0.22 `game_ir.json` and its `assets/` directory,
  - no dependency on `output/semantic-model-v2` historical folders at runtime,
  - no ROM/emulator/Ghidra needed at runtime.
- **Runtime layering:** keep `Engine`/Game IR purely simulation (no pygame imports); presentation layer handles window/input/audio/UI. Freeze the IR version for release; add extracted text/title/ending assets as additive resources/presentation data rather than proliferating new Game IR versions. Avoid expanding schema for internal-only state; store save data as a small versioned JSON of engine variables (+ selected metadata).
- **Renderer:** maintain semantic multi-room renderer and add a dedicated mini-game frame renderer (reusing `PPUReplay`/FA45/OAM/ROM tables). Cache static backgrounds/CHR/palette in surfaces; avoid per-frame Python per-pixel loops where possible. Exact PPU/OAM replay is not an architecture goal.
- **Audio:** self-contained APU synth module (or offline pre-rendered tracks/SFX cache) feeding pygame mixer; reuse `ApuDriverCore`/register stream.
- **Decisions gated on confirmed target platform:** executable packaging format, controller support API, audio backend, save location, distribution/licensing (ROM-derived assets remain copyrighted; do not publish). If web or console is later chosen, the Game IR + Python engine can serve as reference/protocol; a front-end port would be a new shell, not a gameplay rewrite.

---

## 17. Explicit release acceptance criteria

A playable reconstruction is accepted only when all of the following are demonstrated on the release build:

**Gameplay**
- [ ] A new game can be started from the title/menu; continue works if save/load is included.
- [ ] The player can explore all required/ordinary rooms through normal transitions (all 50 visited or documented exclusions like unreachable `0x10`).
- [ ] Essential rooms/transitions (including all 127 decoded edges or their reachable subset) work; intentional gates (door keys, lifts, minigames) behave correctly.
- [ ] Required items can be collected and used with correct world reactions; required puzzles are solvable (at minimum route-critical: doors, lifts/wrench, archery/trolls, mine cart, rapids, Bubble Dizzy, stargate/250 stars).
- [ ] Essential enemies/hazards behave correctly and do not make required routes impossible.
- [ ] All five mini-games can be entered naturally, played with understandable controls, succeeded, failed, and returned correctly with lives/inventory/score/world state preserved; up/down controls work.
- [ ] The game can reach its real ending (Showdown in Zaks' Tower → rescue/credits) through natural play; no developer state injection required.
- [ ] Death, respawn, game over, restart/new game work and are visibly understandable.

**Presentation**
- [ ] The game is visually recognizable as the original: backgrounds, player, NPCs/enemies/objects, items/inventory icons, HUD/score, mini-game scenes, transitions, death/completion screens present and legible.
- [ ] Dialogue/item/room text and pickup feedback are readable where required.
- [ ] Music plays for rooms and mini-games and switches correctly; all required SFX play; mute/volume works; audio stays synchronized and does not stall the loop.
- [ ] F004/game-over/life-lost screens are readable.

**Reliability**
- [ ] A complete playthrough runs without crashes or progression-blocking defects.
- [ ] Game state (inventory, flags, score, lives, room) is preserved correctly across room transitions, mini-games, death/respawn, and save/load (if included).
- [ ] Input is reliable for keyboard and target controller; no stuck keys on focus loss.
- [ ] Performance is acceptable (target 60 fps or documented acceptable minimum) on the chosen platform.
- [ ] A standalone build launches from a clean directory with bundled assets.

**Validation**
- [ ] At least one complete end-to-end playthrough is documented (recorded inputs/log + captured checkpoints/video).
- [ ] Critical puzzle/item interactions and all mini-game success/failure paths have reproducible automated or scripted tests.
- [ ] No developer-only state injection is required for normal progression (existing controlled-entry tests remain as diagnostics only).
- [ ] Known noncritical limitations (Category B/C) are documented.

**Explicitly not release requirements:** exact NES RAM variables/layout, RNG implementation, CPU cycle timing, PPU register behavior, OAM/nametable byte equality, internal software architecture, byte-for-byte emulator state equality, PPU emulator reconstruction, or exact hardware APU waveform equality.

---

## 18. Main risks and unknowns

1. **Ending routine / final sequence not yet located in implementation terms** (Category A2). Small ROM RE risk; mitigate by observing a real Showdown completion in MesenCE and disassembling bank 12/bank-11 text/credits path; if complex, implement a faithful semantic ending using ROM text/music rather than literal code.
2. **30 missing stars** (A3) — likely in banks 9/10/11/13; could require per-bank tile/table decode. Mitigate by searching for `$0770`/`$FC74` patterns and hidden-secret tables in those bank disassemblies; fallback is semantic star placement at original coordinates if tables exist.
3. **Mini-game rendering scope** (A4) is the largest cost. Avoid pixel-exact PPU replay; render semantically from existing tables/descriptors and OAM sources; use captured checkpoints as visual references.
4. **Puzzle/quest gating uncertainty** (D1/D2/D3). Current engine may allow bypassing broken puzzles via static collision; resolve with quick engine/emulator route tests before investing in every quest. Focus on intended required route.
5. **Bank 10/14 remaining logic** may hide additional unported subroutines; scope by playability acceptance rather than byte-exactness.
6. **Audio synth performance/quality** in pure Python may be too slow at 60 Hz; mitigate by pre-rendering songs/SFX to WAV via offline synth (driver stream) and using sample mixing, or writing a small vectorized synth.
7. **Dialogue/text extraction** may require decoding a text compression/format; budget a small RE task; minimum viable is item names, key hints, and ending/credits from ROM strings.
8. **Save/load semantics** — engine state is plain variables; minigame/F004 mid-state saves are risky; save at room/safe states only, with versioning.
9. **20-room/40-room visual validation gaps** (D5) and performance measurement on unknown target hardware (D10).
10. **Copyright/distribution:** ROM-derived assets/IR must not be committed to a public repository (`.gitignore` already excludes `input/*.nes`, `output/`, `tools/`); standalone builds are for local/personal use unless licensing is resolved.
11. **Noise in the test suite:** 21 historical preservation/evidence failures can mask real regressions; consider a release-focused test marker/target while preserving historical tests untouched.

---

## Final recap

- **Genuinely playable today:** a deterministic engine covering all 50 rooms' static presentation and much of their mechanics; one validated natural 8-room route; mini-game mechanics substantially reconstructed; item/inventory/room-transition logic in memory. Through the documented launcher, only 8 rooms load at all.
- **Most important blockers:** missing ending; 250-star gate unsatisfiable (220/250); mini-games invisible (0 pixel change; 3 black, 2 static); audio not playable; missing title/menu/pause/restart; incomplete item/puzzle world-state wiring; missing up/down input; launcher defaults to old v0.15 IR.
- **Most important missing presentation components:** dynamic mini-game rendering, ending/credits, title/menu/game-over screens, dialogue/item-name text, F004 readable background, full audio.
- **Music and sound ready?** **Data/semantics ready, playback not ready.** All 20 songs and SFX tables/driver are extracted and exact; no waveform synthesis or mixer integration exists beyond a single SFX 9 blip.
- **Estimated remaining effort:** ~40–78 developer-days (~8–16 weeks solo), dominated by WP3 mini-game playability (15–30 days) and WP4 puzzle/quest completion (8–15 days); WP1 ~4–8, WP2 ~4–7, WP5 ~4–8, WP6 ~5–10.
- **Recommended order:** WP1 (shell/input/launcher) → WP2 (audio, parallel) → WP3 (minigames + stars + dynamic rendering) → WP4 (required puzzles/quests/text) → WP5 (ending) → WP6 (full playthrough, performance, standalone package).
- **Research tasks to abandon for the initial playable release:** exact RAM/OAM/PPU/RNG/cycle-timing parity, PPU emulator or exact OAM replay, hidden-star PPU sprite-0 cooldown timing, scanline phase, CHR predecessor/palette prehistory bytes, decompressor scratch, frame-phase offsets, exact APU waveform equality, historical preservation-test cleanup, and further micro-analysis of already-validated routines. Spend remaining effort on player-visible completeness instead.
