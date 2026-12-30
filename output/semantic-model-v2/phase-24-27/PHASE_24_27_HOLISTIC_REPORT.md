# Phase 24–27 Holistic Report — Complete World Graph Reconstruction & World Coverage Expansion

Target ROM: *The Fantastic Adventures of Dizzy (USA)*, Aladdin Compact Cartridge (1993), NES,
mapper 71 submapper 0, 256 KiB PRG, 8 KiB CHR-RAM,
SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

Package: `output/semantic-model-v2/phase-24-27/`. Original checkout `C:/Leonov/rom-inspector`
was treated as read-only and never modified. No `git add`, `git commit` or `git push` was performed.

---

## 1. Executive Summary

Phase 24–27 reconstructed the complete ROM-defined world graph for all 50 ordinary rooms
`0x00–0x31` plus special entries `0x32`, `0x33`, `0x7A–0x7F`, added an additive Game IR v0.16.0
extending the authoritative engine/presentation to Rooms `0x11`, `0x2D`, `0x2E`, `0x2F`, and
validated the new rooms with a new natural-input MesenCE capture reaching Room `0x2F` (first entry
tick 7227, load complete tick 7241) via the existing natural route through `0x11 -> 0x2D -> 0x2E`.

Key outcomes:

- **World graph:** 50 rooms + 8 special entries, 127 transitions (76 exit-list, 31 scripted, 20
  special/redirect/combo), 32 item gates, 17/17 integrity checks PASS; classifications
  36 naturally_reachable / 11 conditionally_reachable / 2 reachable_through_special_entry /
  1 unused_or_unreferenced (0x10) / 0 unknown; 9 naturally observed rooms.
- **Game IR:** additive v0.16.0 with embedded world graph, 8 supported scenes, 8 room presentation
  configs, new OAM/T02/script handlers, decoded T13 inventory CHR asset, dynamic CHR/decor overlays,
  dynamic background patches, and ROM-evidence-calibrated engine corrections (h8 visibility gate,
  NMI `$09` load gate, per-entity bonus draw RNG events, room2f active-slot sentinel).
- **Natural validation:** new MesenCE controller-only capture 7420 ticks / 8319 state records / 29
  snapshots; model state 0 mandatory mismatches across 2,493,456 overlay cells and 21,953 full-RAM
  checkpoint cells; CHR/palette/NT exact; OAM and pixels 0 unclassified (only classified residuals).
- **Preservation:** v0.13.0/v0.14.0/v0.15.0 IR/schemas/artifacts untouched; Phase 15 (183),
  Phase 16–19 (557) and Phase 20–23 (2,512) package manifests verified file-by-file with 0 changes
  and 0 extra files.
- **Tests/determinism:** 25 new tests pass; 91 historical prefix tests pass; safe full suite
  568 passed / 21 failed / 2 deselected with failure ID set identical to Phase 20–23 baseline;
  determinism 11/11 checks true; world graph rebuild byte-deterministic.
- **Quality gates:** QG-24 – QG-42: **19 PASS**, 0 PARTIAL, 0 FAIL, 0 BLOCKED.

---

## 2. Final Verdict

**PASS / ACCEPTED** for Phase 24–27 completion, subject to explicitly documented classified
residuals and unresolved items (Section 17–18). Every mandatory mission requirement has
evidence-backed verification:

| Mandate | Status |
|---|---|
| Complete 50-room + 0x32 inventory | PASS |
| ROM evidence for room/transition/world data | PASS |
| Validated machine-readable world graph with 14 integrity checks | PASS (17 checks) |
| Deterministic reachability with rigorous natural/conditional/special/controlled separation | PASS |
| Investigate 0x11/0x2D/0x2E/0x2F | PASS |
| Extend Game IR/runtime/presentation to new naturally accessible rooms | PASS (8 scenes) |
| Natural gameplay validation (controller only; no injection) | PASS (new MesenCE natural route to 0x2F) |
| Differential reference validation (FCEUX primary where possible, MesenCE where supported) | PASS with documented FCEUX phase divergence D24-04 |
| Determinism/reproducibility | PASS |
| Regression/historical preservation | PASS |
| Package manifest/integrity/documentation | PASS |

No unclassified state, OAM, CHR, palette, nametable or pixel mismatch remains. All residuals are
classified, bounded and recorded in `discrepancy_register.json/.md`.

---

## 3. Key Discoveries

1. **Room 0x2F is naturally reachable from Room 0x2E.** A controller-only extension from the
   preserved D3 route (hold right on lift, press `b`, wait lift ride, walk left with 4-tick
   `a+left` jumps every 35 ticks) reaches Room `0x2F` at tick 7227 (frame 8126); load completes
   tick 7241 (frame 8140). This was captured in both the Python model and MesenCE with identical
   state/transition timing.
2. **Special entry decoding:** `0x32` always rewrites room to `0x18` with x clamp; `0x33` redirects
   to `0x2E` only from room `0x12` top record `$C787` threshold 65535 (world_x > 4900) which is
   impossible within room width 3072 -> unsatisfiable/unused; `0x7B–0x7F` stubs decode to concrete
   room/coordinate outcomes; `0x7A` saved-room stub trigger remains unknown. Secret A+B combo at
   room 0 sets `$03CA` 3..6 dispatching `0x7C–0x7F`.
3. **Bouncing h8 visibility gate (bank1 `$99B1–$99C3`):** skip when `(x_min_hi-1) > p_hi` or
   `(x_max_hi+1) < p_hi`. The previous model missed the left-side skip; at Room 0x2E tick 7178 the
   original freezes h8 state while the model kept moving and consumed RNG at tick 7200. Fixed;
   state/RNG then match through Room 0x2E and 0x2F (end RNG identical).
4. **NMI `$09`/`$D437` load gate:** natural RAM probe `n1_route_to_2f_load_probe` (ticks 7226–7245)
   shows `$09=0` during blocking load ticks 7228–7240 and exit-resume tick 7242, with cursor/meter
   timer frozen; original NMI runs PPU/cursor/meter (`$DD49/$F374`) only when `$09 != 0`, while
   audio path `$D4E9` runs. v0.16 IR models this in `nmi_tick` (v0.13/14/15 docs unchanged), fixing
   the 94-tick meter.timer residual and load cursor transients.
5. **Bonus-entity draw-time RNG attributes:** bank0 `$B129`/`$B252` read `$0A` per entity during the
   tick; spawn ticks advance RNG between entities. Engine now emits per-tick `oam.b129_draw_attrs`/
   `oam.b252_draw_attrs` events; composer uses per-entity RNG (probe tick 7328 reference attr `0xE1`
   from draw-time rng.a=213, not end-of-tick `0x61`).
6. **Room 0x2F active-slot sentinel:** bank0 `$B199–$B19C` skips x_hi==0 slots before displacement/
   draw; composer fixed accordingly.
7. **T13 inventory icon CHR tiles:** decoded `assets/graphics/t13_object_tiles.bin` (64 records ×
   64 bytes) and T13 slot copy to CHR tiles D7/DB/DF/E3; decor CHR patches for room 0x11 (`$A3C6`)
   and 0x2F (`$A456`) applied with PPU one-frame latency and latest-even accumulation.
8. **MesenCE capture alignment:** state/OAM/CHR/palette at frame 899+t align IR tick t; `ntppu`
   aligns tick t-1; `takeScreenshot()` framebuffer aligns tick t-2; MesenCE `$0048` equals IR
   `frame` while Phase 20–23 v0.15 offset 4 is FCEUX-calibrated (D24-02/03).
9. **FCEUX natural replay divergence:** FCEUX diverged after Room 0x11 due boot/RNG phase (entered
   0x15 backwards tick 4276; 0x2D only at tick 7041; never 0x2E/0x2F). Retained honestly; MesenCE
   is primary aligned reference for new rooms. New N1 capture states frames 899–7299 are identical
   to preserved Phase 13 D3 capture 7299/7299.
10. **Room 0x10** has no incoming transfer in any ROM table; its header duplicates 0x2D data with
    empty CHR/T02/T13 -> classified `unused_or_unreferenced`, reachable only by controlled state.

---

## 4. Room Inventory and Coverage Statistics

World graph `reconstructed/world_graph.json` (SHA-256
`60513bb63a8ccc4bd96a9d0b02245d91928b9777e7942e1865db8da30c098064`) and sub-artifacts
(`room_inventory.json`, `transitions.json`, `room_coverage_matrix.json`,
`reachability_analysis.json`).

| Metric | Count |
|---|---|
| Ordinary rooms | 50 (`0x00–0x31`) |
| Special entries | 8 (`0x32,0x33,0x7A–0x7F`) |
| Rooms with ROM map present | 50/50 |
| Rooms with T01 header/exit pointers/descriptor/palette/inline CHR | 50/50 |
| Rooms with description text | 50/50 |
| Rooms with T13 object records | 32 rooms (64 records total) |
| Rooms with hidden-secret entries | 49 rooms (211 entries) |
| Rooms with T02 handler entries | 49 rooms |
| Phase 13 full static room data extracted | 4 (0x11/0x2D/0x2E/0x2F) |
| Game IR v0.16 extracted assets | 8 scenes (0,0x0D,0x0E,0x0F,0x11,0x2D,0x2E,0x2F) |
| Complete presentation model v0.15 | 4 rooms |
| Complete presentation model v0.16 | 8 rooms |
| Naturally observed in captures | 9 (`0x00,0x0D,0x0E,0x0F,0x11,0x13,0x2D,0x2E,0x2F`) |

Each room record carries: room ID/hex, region/description, ROM header/map/descriptor/palette/CHR/
exit pointers, static extraction presence fields, semantic IR/presentation presence flags,
outgoing/incoming transition IDs, natural observation flag, classification/conditions/rationale,
reachability booleans, evidence list, unresolved list and confidence.

Inventory completeness note: all 50 rooms have ROM-level inventory even where runtime/semantic
reconstruction is intentionally scoped to 8 scenes; presence flags are explicit `false` for
non-reconstructed rooms rather than implied support. 0x32 is inventoried as a special redirect
entry with non-standard T01 pointer `$8FD6`.

---

## 5. World Graph Summary

Schema `rom-inspector-phase24-27-world-graph/1`, embedded top-level in `game_ir.json`.

- Address model: five-field provenance (source ROM SHA / bank / CPU address / bank-relative PRG
  offset / ROM file offset).
- Transitions total 127:
  - exit-list 76 (`exit_list_bottom` 38, `exit_list_top` 38; bank1 T01 header exit pointers,
    fixed `$C73C` area records);
  - scripted_transition 31 (bank0 `$A5E1` table, 31 × 13-byte records; door table `$A5D4`);
  - special_entry_transitions 20: `special_redirect` 2 (`0x32` bank0 `$8485–$84A2`, `0x33`
    `$84A5–$84AB + $81C2`), `special_stub_result` 14 (`0x7B–0x7F` branch outcomes), secret combo 4
    (`$03CA` values 3–6 -> `0x7C–0x7F`).
- Item gates 32: handler-1 door records `[9,13,14,15,16,17,18,62]` flags 0..7; 31 handlers decoded
  with kinds (`room_animation_effect` 7, `slot_scan_handler` 6, `sliding_tile_effect` 5, etc.).
- Validation `evidence/world_graph_validation.json`: 17 checks all PASS:
  - mandatory 14 WG-C01..C14: valid room IDs/sources/targets/handler IDs/item IDs/state predicates,
    no dangling edges, no duplicate transition IDs/edges, impossible-condition detection
    (0x12 threshold 4900 > width 3072), one-way consistency, special entry coverage, reachability
    classification consistency, unresolved explanation presence.
  - completeness 3 WG-C15..C17: special-entry ROM signatures verified, stub branch signatures
    verified, inventory/natural observation consistency.

---

## 6. Transitions and Trigger Conditions

Every transition record has `id`, `kind`, `transition_type` (exit_list_top/bottom,
scripted_transition, scripted_door_transition, special_redirect, special_stub_result,
special_entry_condition), `source`, `target`, `source_exit`, `conditions`, `requires_items`,
`requires_flags`, `one_way`, `state_carried`, `state_effects`, `state_reset`, `rom_evidence`,
`validation_status`, `confidence`, `unresolved`, `reachability_evidence`.

- 8 transitions carry item prerequisites (door items for scripted flag_index 0–7); 8 carry flag
  prerequisites; 26 are one-way.
- Validation statuses: statically_defined 67, statically_defined_unconditional 23,
  statically_defined_result_conditional 14, naturally_observed 10,
  statically_defined_item_conditional 7, statically_defined_special_input 4,
  statically_unsatisfiable_condition 2.
- Exit-list selection semantics decoded: first record with `threshold >= world_x`; `0xFF` target
  blocks; top/bottom selected by screen_y/anim state (`$8385–$83F0`); unsatisfiable records
  identified when threshold > room width.
- Door flags/scripted transitions: used door item records map flag indices 0..7; tail bytes decode
  to door-table tile_x/tile_y/patch bytes 9..12.
- Stub branches: `0x7B` returns room `0x22` (1046,176) alternate unreferenced path (1010); `0x7C`
  result0 -> `0x1D` (1784,144) else `0x2C` (992,160); `0x7D` results 0/1/2/3/default ->
  `0x2E`(162,64)/`0x2E`(1488,40)/`0x12`(2832,96,$03D7=2)/`0x18`(2028,120)/`0x1E`(16,29,0xD0C8(5));
  `0x7E` result2 -> `0x1F`(50,1), result3 -> `0x1D`(20,1), default -> `0x13`(400,80); `0x7F`
  result0 -> `0x1A`(1140,80) else `0x12`(790,128). Stub minigame bodies that produce result
  values remain documented unresolved (WG-U01).
- State carried/reset fields record inventory/score/progress retention vs subgame-room resets.

---

## 7. Natural Reachability and Classification

Classification vocabulary: `naturally_reachable`, `conditionally_reachable`,
`reachable_through_special_entry`, `reachable_only_from_controlled_state`,
`unreachable_from_initial_state`, `unused_or_unreferenced`, `unknown`.

- Natural no-item closure: **36 rooms** (ROM static graph from initial room 0 plus initial-room
  key exit record 0; natural captures observe 9 of them).
- Conditional closure: **47 rooms** (adds 11 conditional: door-item-gated rooms and lift-progress
  rooms 0x2E/0x2F etc; wrench handler 31 flags `$0738–$073B` required for mine lifts).
- Special-entry closure: **49 rooms** (adds 0x2C and 0x30 reached only via stub outcomes; medium
  confidence; never natural).
- Unused/unreferenced: **1 room (0x10)**; unknown: **0 rooms**.
- Controlled-state only: 0x10 (direct `$93` poke); RAM/debugger injection is never reported as
  natural.
- Runtime natural observation (controller input only): 9 ordinary rooms
  `0x00,0x0D,0x0E,0x0F,0x11,0x13,0x2D,0x2E,0x2F` from preserved D1/D2/D3/P12 captures and new N1
  capture. Room 0x2F is `conditionally_reachable` (requires wrench/lift progression) **and**
  `naturally_observed=true`; this distinction is explicit in graph, coverage matrix and per-room
  reachability records.
- Special entries: 0x32 reachable_through_special_entry (from 0x21 bottom exit), 0x33 unused,
  0x7A unknown, 0x7B–0x7F reachable_through_special_entry.

---

## 8. Detailed Findings for 0x11, 0x2D, 0x2E, 0x2F

(A fuller ROM-address-level account is in `docs/TARGET_ROOM_FINDINGS.md`.)

- **0x11 (Room 17):** ROM header/map/descriptor/inline CHR; script stream `$A949` with bridge
  animation `$95DA`, T13 scan `$8966`, priority pass, B8C5 ambient, `$FC2B/$B9FA` particles, decor
  `$A30D/$A3C6`, bonus group `$B252`, ambient `$F9D6->$BEFC`; T13 wrench record 2; T02 h9 hazard.
  Natural entry tick 3227 (frame 4126), wrench pickup tick 3945, bottom exit to 0x2D tick 4825.
  Scene `room_11`, presentation config room 17 with dynamic patches 136/137 (bridge repair via axe
  handler 6, static/not naturally triggered), decor CHR table `$A3C6`.
- **0x2D (Room 45):** handlers h12 visited bonus p0/p1 (`$9F13`), h5 oscillating bonus p21–23
  (`$95D5`), h10 moving platforms p23–25 (`$9C51`); script control machine `$BAFC`; priority pass
  alt threshold 115; wrench handler 31 use at control machine tick 5264 sets lift flags `$0738–$073B`;
  lift `$0738` ride; bottom exit to 0x2E tick 6116 (frame 7015), load complete 6130. Natural entry
  tick 4825/load 4839. Presentation priorities, patches/stream metadata, T13 inventory CHR; L3
  exact except classified residuals.
- **0x2E (Room 46):** handlers h5 p24–29, h12 p2–5, h8 bouncing p25 (`$9991`, table `$8D4B`
  stride 7, vectors table); script mine cart trigger `$99A2` (top exit `$C859` -> stub 0x7D),
  T13 scan, priority pass alt, meter bonuses; dynamic metadata. Natural entry tick 6116/load 6130.
  Engine h8 visibility correction reproduces reference at tick 7178/7200; lift + left-jump
  extension reaches 0x2F bottom exit at tick 7227/load 7241. Presentation CHR/palette/NT exact;
  OAM/pixel residuals only hidden-star cooldown + dot-phase.
- **0x2F (Room 47):** handlers h12 p6–8, h0 oscillating p55/56 (chain tiles/overlap meter +20);
  script stream `$B793`: bonus entity group `$B129` (6 entities, RNG spawn rejection, scratch
  `$0517–$052E`, tiles `$BA/$BB`, attrs from draw-time `$0A` bits, meter +8), T13 scan, priority
  pass alt, meter bonus objects, decor `$A2F9/$A456` (tiles 0x17/0x18); dynamic patches 72/83
  (dynamite blast, static/not naturally triggered). Natural entry tick 7227/frame8126, load 7241;
  final tick 7420 world_x 366 screen_y 104 score 186; all lift flags persisted. New natural
  capture validates OAM/CHR/palette/NT/pixels; room2f bonus attr event confirmed by probe tick 7328
  (attr `0xE1`). Hidden-star cooldown residual only.

---

## 9. Additional Rooms Implemented

- **World graph:** all 50 ordinary rooms + special entries (inventory/reachability complete).
- **Game IR/runtime/presentation (v0.16.0):** four primary target rooms added:
  - Room 0x11 (`scene room_11`, presentation config `"17"`)
  - Room 0x2D (`scene room_2d`, config `"45"`)
  - Room 0x2E (`scene room_2e`, config `"46"`)
  - Room 0x2F (`scene room_2f`, config `"47"`)
  total supported scenes 8 (existing 0, 0x0D, 0x0E, 0x0F + new four). New scenes reuse the
  existing architecture: scenes include tilemaps/collision/block maps/palettes, world objects,
  item-use rules, T02 handlers, room script stream entries, exit lists/transitions and load
  metadata. New assets: byte-identical copy of 196 v0.15 assets + decoded
  `graphics/t13_object_tiles.bin` (4,096 bytes, SHA-256 `ccf80d4e…da045`).
- **Presentation configs:** full palette/backdrop/tilemap/block map/priority pass/dynamic
  backgrounds/decor CHR configs for 17/45/46/47; `t13_inventory_chr` slot mapping; hidden-star
  `secret_flags` extended to 32 bytes.
- **Non-target rooms:** inventory/semantic/ROM evidence complete; IR scene/presentation flags
  explicitly false where not reconstructed (no overclaim).

---

## 10. Game IR and Architecture Changes

- **Schema:** `src/game_ir/schema/game-ir-0.16.schema.json` (identical package copy), additive from
  v0.15: accepts `0.16.x`, presentation schema const `game-ir-presentation/0.16.0`, new sprite
  kinds (`t02_oscillating_bonus_group`, `t02_visited_bonus_group`, `script_stream_draw`,
  `t02_wandering_hazard_group`, `t02_horizontal_moving_group`), `chr_animation` room field,
  `t13_inventory_chr`, hidden-star secret_flags up to 32, `draw_event` on b129/b252 configs,
  `inventory_chr_vars`/`note` on scene_load_ready, `world_graph` required top-level object.
- **Loader:** selects v0.16 schema by prefix; requires `extensions.phase24_27` and top-level
  `world_graph`; validates phase24_27 doc structure (world graph schema/counts/checks, extension,
  evidence index, 8 presentation rooms, t13_inventory_chr ref) and new sprite kinds; historical
  v0.13/v0.14/v0.15 docs and error messages preserved (tests pass).
- **IR content:** base v0.15 SHA verified (`78a98373…dd95d9`); v0.16 `game_ir.json` SHA-256
  `e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c`, 1,960,375 bytes; embeds
  world graph; adds 4 scenes and 4 presentation configs, dynamic background/decor configs,
  calibrated `nmi_tick` load gate, draw events, evidence index pointer, resolved/unresolved
  registries. No second source of truth: engine remains authoritative; world graph is declarative
  reconstruction data; presentation consumes state/events read-only.

---

## 11. Runtime and Presentation Changes

- **Engine (`src/game_ir/runtime/engine.py`):**
  - v0.16 `nmi_tick` behavior gate for original `$09/$D437` NMI PPU/cursor/meter path (loading
    blocking ticks and exit-resume skipped; final load tick runs; audio ticks always run).
  - bouncing h8 visibility gate ROM fix (bank1 `$99B1–$99C3`).
  - bonus group `_room_script_b129`/`_room_script_b252` per-entity draw-time `rng.a` events
    (`oam.b129_draw_attrs`/`oam.b252_draw_attrs`) only when config requests `draw_event`.
  - `scene_load_ready` carries `inventory_queue_b` snapshot for CHR overlay persistence.
  - v0.15 additive gate accepts `0.16.` for meter HUD redraw events.
- **Presentation (`presentation_model_v15.py`, `renderer_v15.py`,
  `oam_composer_v15.py`, `systems/render.py`):**
  - `room_chr_image`: T13 inventory slot copies (D7/DB/DF/E3 from record tiles) + decor CHR
    animation (`$A3C6`/`$A456`) with one-frame PPU latency/latest-even accumulation; v0.15 returns
    base CHR unchanged.
  - New OAM composer handling: T02 h5/h9/h10/h12, h6 world_x hi gate, popup overwrite semantics,
    B252 attr pre-ambient RNG, bridge/control-machine/cart/dynamite/scratch particles/bonus groups
    (draw-event RNG + x_hi sentinel)/ambient bank14 `$BEFC` RNG fill inverse chain; player
    lift-ride y-2; priority-pass alt; `D85A` quad.
  - Renderer renders new room configs and uses dynamic CHR image; v0.13/v0.14/v0.15 paths
    preserved (legacy v0.13 tick0 matches Phase15 PNG; v0.14==v0.15 Room0 RGB).
- **frozen on-disk frame phase:** v0.16 presentation keeps Phase 20–23 `frame_counter.offset=4`
  (FCEUX calibration D16-02/D24-03); MesenCE validation uses documented in-memory offset 0 view.

---

## 12. Natural Scenarios

| Scenario | File | Ticks | Classification |
|---|---|---|---|
| N1 natural route 0 -> 0x2F | `scenarios/n1_natural_route_0_to_0x2F.json` | 7420 | controller input only; no state/RAM injection |
| N1 load probe | `scenarios/n1_route_to_2f_load_probe.json` | 7245 | natural prefix; RAM snapshots ticks 7226–7245 |
| N1 room2f probe | `scenarios/n1_route_to_2f_room2f_probe.json` | 7335 | natural prefix; OAM/RAM/screens ticks 7326–7333 |
| FCEUX attempt | same N1 route via `phase24_27` capture evidence | 7420 | natural FCEUX attempt; diverged after 0x11 (D24-04) |

Natural route milestones (MesenCE + model agreement):
- boot windows Start 620–623, 820–823; tick mapping frame = 899 + tick;
- 0 -> 0x0E tick 672, 0x0E <-> 0x0D at 1080/1195/1380, 0x0E -> 0x0F tickets 1623, etc.;
  0x0F -> 0x11 tick 3227 (frame 4126), load complete 3240/3241;
- wrench record 2 pickup tick 3945 (queue.b0=2);
- 0x11 -> 0x2D tick 4825 (frame 5724), load 4839; wrench control machine handler 31 tick 5264
  sets `$0738–$073B`; lift ride; 0x2D -> 0x2E tick 6116 (frame 7015), load 6130;
- extension: lift hold right ticks 6401–6613, b 6614–6635, wait lift ride 6636–6730, left jumps
  every 35 ticks starting 6731, wait 7228–7241; 0x2E -> 0x2F tick 7227, load 7241;
- final tick 7420 Room 0x2F world_x 366 screen_y 104 score 186; inventory queue `a=0,1,2,3`,
  `b=0,0,0,0` after wrench use; lift flags all 1; `script.flag_word7=156`.
- Preserved capture continuity: N1 frames 899–7299 states identical to preserved Phase 13 D3
  capture **7299/7299**; D1 prefix identical through frame 4163 (first difference frame 4164 is
  D1's own differing controller input bit `$000D`).

---

## 13. FCEUX / MesenCE Differential Results

- **MesenCE primary aligned reference (new natural capture):**
  - State overlay: 7421 ticks, 336 mapped variable keys, 2,493,456 cell comparisons; **0 mandatory
    mismatches**. Mismatched fields all classified: audio (sfx ids/song/countdown), hidden-star
    scan `secret.anim_tick`/`secret.cooldown` + `oam.cursor` (D24-01), pre-existing load transient
    `scroll.map_col`/`room.script_start_index`/`oam.cursor` + single-tick tick7231 load scroll
    transient (D24-05).
  - Full RAM checkpoints: 29 checkpoints × 757 mapped variables = 21,953 cells; **0 mandatory
    mismatches**; only classified audio and hidden-star residual.
  - CHR: 28 compared checkpoints (1 loading skipped) 8,192 bytes each -> **0 diff bytes**.
  - Palette: 28 checkpoints (1 loading skipped) 32 entries each -> **0 mismatch**.
  - Nametable: 27 checkpoints (2 loading-adjacent skipped), 768 bg tiles+attrs + 128 HUD cells ->
    **0 mismatch** (alignment tick t-1).
  - OAM: 27 compared checkpoints (2 loading/room_loaded skipped); HUD slots 0 mismatches;
    15 checkpoints exact; 12 checkpoints residual only hidden-star tile/cursor (0 unclassified).
  - Pixels: 29 checkpoints (256×224), 3 exact (3261, 3262, 7241), 618 mismatch pixels total all
    classified: 256 loading row-186 transient, 39 HUD icon room-load transient, 85 sprite-0 dot
    phase, 12 HUD start dot phase, 14 HUD end dot phase, 212 hidden-star residual; **0
    unclassified**. Summary images under `evidence/pixel_validation/n1_route_to_2f/`.
- **FCEUX attempt:** natural FCEUX replay of same route diverged after Room 0x11 due FCEUX boot/
  RNG phase (+4 frame phase); entered Room 0x15 backwards tick 4276, reached Room 0x2D only tick
  7041, never 0x2E/0x2F. 151 artifacts retained under `evidence/fceux_reference/n1_route_to_2f/`;
  classified D24-04. Historical FCEUX calibration (offset 4) preserved in v0.16 presentation;
  earlier room validation and regression tests remain passing.
- **Preserved MesenCE D1/D2/D3:** used as supplemental/reproducibility anchors; N1 prefix matches
  D3 exactly; D2/D1 paths referenced in world graph natural evidence.

---

## 14. Determinism and Reproducibility

`evidence/determinism_report.json` (SHA-256 `d63e7294…7d7fc`): all 11 checks true.

- Two full 7420-tick runs: identical per-tick state hash list (state chain digest
  `d5b898cedab3e7e1f89f8a3cb65877bc8e14962b63364cf1e7e511e85b441e61`), identical presentation
  hashes and rendered frame hashes at all 29 checkpoints; final presentation hash
  `2ff22f08…e7ac9`, final frame hash `2fce93ce…ed94`; final room 47, world_x 366, score 186.
- Restart after full run restores tick-0 state/presentation/frame hashes and variables exactly.
- Scheduler chunking 60/120/240/600 Hz converges to identical state/presentation/frame/tick result.
- World graph builder rebuild twice from scratch: all six artifact hashes byte-identical; 17
  validation checks pass; on-disk world graph SHA-256 `60513bb6…98064`.
- Historical compatibility: v0.13/v0.14/v0.15/v0.16 load with 0 schema/0 semantic errors; v0.13
  legacy render matches Phase 15 tick-0 PNG; v0.14/v0.15 Room 0 tick-0 RGB equal.
- Natural capture determinism: N1 capture states frames 899–7299 match preserved Phase 13 D3
  states 7299/7299.

---

## 15. Regression and Preservation

- **Focused historical tests:** Phase 15/16–19/20–23 focused suites 91 passed, 0 failed
  (`evidence/tests/pytest_historical_prefixes_recheck.xml/.log`).
- **Safe full suite:** `pytest tests -q -p no:cacheprovider` with the same two historical
  artifact-rewriting tests deselected (`test_phase13a_knowledge.py::test_validator_tool_passes`,
  `::test_deterministic_rebuild`): 589 tests collected, **568 passed / 21 failed / 2 deselected**
  (JUnit XML; redirected log summary derived from XML), failure ID set **identical** to Phase
  20–23 baseline (21 pre-existing historical preservation/baseline/shared-manifest checks), 0 new
  unexplained failures (`evidence/tests/test_results.json`, `pytest_full_safe.xml/.log`).
- **New tests:** 25/25 passed (`tests/game_ir/test_phase24_27_{world_graph,ir_schema,presentation,
  runtime_validation}.py`), covering world graph inventory/checks, v0.16 schema/loader/assets,
  historical IR loading, natural route transitions/persistence, captured CHR/OAM, draw-time RNG
  event attr, render determinism, validation/determinism/preservation evidence and manifests.
- **Historical artifacts:** `evidence/preservation_check.json` PASS — ROM, v0.13/v0.14/v0.15 IR
  hashes unchanged; Phase 15 183/183, Phase 16–19 557/557, Phase 20–23 2,512/2,512 files intact,
  0 extra; historical schema source/package copies equal and match recorded manifest hashes.
- **Shared implementation changes additive:** loader, engine, systems/render, presentation
  model/composer/renderer files updated for v0.16 only/calibrations; historical package copies and
  Game IR docs untouched. No historical tests weakened or thresholds lowered.

---

## 16. Quality Gates QG-24 – QG-42

All 19 gates **PASS** (details `quality_gates/quality_gates.json` and `QUALITY_GATE_REPORT.md`):

| Gate | Title | Status | Evidence Highlights |
|---|---|---|---|
| QG-24 | Complete room inventory 50 + 0x32 | PASS | 50 rooms, 8 specials, all ROM fields; flags honest for non-IR rooms |
| QG-25 | ROM evidence coverage | PASS | ROM pointers/headers/maps/hashes/signatures/WG checks |
| QG-26 | World graph integrity | PASS | 17/17 checks (14 mandatory + 3 completeness) |
| QG-27 | Transition completeness | PASS | 127 transitions all kinds + conditions/items/flags/state/ROM evidence |
| QG-28 | Conditional reachability | PASS | 36 natural / 47 conditional / 49 special / 0x10 controlled-only closures |
| QG-29 | Natural reachability classification | PASS | 9 observed; no injection-as-natural; vocab rigorous |
| QG-30 | Investigation 0x11/0x2D/0x2E/0x2F | PASS | static+dynamically validated, N1 natural route to 0x2F |
| QG-31 | Additional room coverage | PASS | v0.16 8 scenes + 8 presentation configs + assets |
| QG-32 | Gameplay integration | PASS | 0 mandatory state mismatches, inventory/flags/score persistence |
| QG-33 | Natural route validation | PASS | N1 reaches 0x11/0x2D/0x2E/0x2F; D3 prefix 7299/7299; FCEUX attempt documented |
| QG-34 | Differential validation | PASS | state/RAM/OAM/CHR/pal/NT/pixel PASS, 0 unclassified |
| QG-35 | Presentation validation | PASS | CHR 28/28, pal 28/28, NT 27/27 exact; OAM/pixel residuals classified only |
| QG-36 | Historical compatibility | PASS | v0.13/14/15 immutable/loadable; legacy renderer match |
| QG-37 | Existing room regression | PASS | 91 prefix tests pass; safe full failure set baseline-identical |
| QG-38 | Determinism | PASS | 11/11 checks incl restart/chunking/graph rebuild/D3 prefix |
| QG-39 | Test suite | PASS | 25 new + 91 prefix pass; 568 passed/21 baseline failed/2 deselected |
| QG-40 | Historical artifact integrity | PASS | 183+557+2512 entries intact; schemas/anchors unchanged |
| QG-41 | Package integrity | PASS | manifest all files SHA-256 + independent rehash verification |
| QG-42 | Documentation completeness | PASS | 22-section report, README, docs, audit, QG, discrepancy register, manifest |

Caveats embedded honestly in evidence: QG-27/D24-09 stub mini-game bodies static-only; QG-34/35
pixel/OAM residuals are classified not zero-exact; QG-37 inherits 21 pre-existing suite failures.

---

## 17. Discrepancy Register

`discrepancy_register.json` (10 entries, 0 unclassified/unexplained, 0 actions required) and
`discrepancy_register.md`:

- **D24-01** hidden-secret scan cooldown `$0590/$0773` Phase 14 U56 residual -> 212 pixel mismatches
  across 12 checkpoints + 12 OAM residual checkpoints + secret state/cursor; gameplay flags/score/
  inventory unaffected.
- **D24-02** capture pipeline alignment: state/OAM/CHR/palette tick t, NT tick t-1, screenshot
  framebuffer tick t-2; documented/calibrated.
- **D24-03** frame-counter phase: MesenCE `$0048 = IR frame` (offset 0 used in in-memory validation
  view); on-disk v0.16 preserves FCEUX-calibrated offset 4 (D16-02/D20-02).
- **D24-04** FCEUX natural route attempt diverged after 0x11 due boot/RNG phase; retained,
  classified; MesenCE primary for 0x2E/0x2F.
- **D24-05** blocking-load transient fields (scroll.map_col 32, script_start_index 5, cursor 1,
  single tick7231 scroll/screen_x) + loading snapshot skips (OAM 2, NT 2, palette 1, CHR 1) +
  loading pixels row186 256px and HUD icon 39px.
- **D24-06** raster dot-phase boundary pixels: sprite-0 85px/22 checkpoints, HUD start 12px/4,
  HUD end 14px/4.
- **D24-07** audio phase `audio.*` classified/out of scope (U05 waveform synthesis).
- **D24-08** safe suite 21 pre-existing failures equal baseline; 2 deselected historical
  artifact-rewriting tests; 0 new unexplained.
- **D24-09** world graph unresolved special-stub bodies/result distributions, 0x7A trigger, 0x10
  purpose, non-IR terrain traversability; medium confidence for stub-only rooms.
- **D24-10** Room 0x2F semantically conditional despite natural observation (wrench/lift flags);
  no reclassification to unconditional.

---

## 18. Unresolved Issues

1. **Special-stub minigame bodies/results (WG-U01):** bank 9/10/11/13/14 bodies behind `0x7B–0x7F`
   not disassembled; branch target/result values decoded statically; result distributions unknown.
   Stub-only rooms 0x2C/0x30 remain medium-confidence special-entry reachability.
2. **0x7A saved-room trigger (WG-U02):** `$88/$89` path conditions unresolved; classified unknown.
3. **Room 0x10 purpose (WG-U03/WG-U04):** duplicate 0x2D data, empty CHR/T02/T13, no incoming
   reference; treated unused/controlled-state only.
4. **0x33 unsatisfiable guard:** `$C787` threshold 4900 > room 0x12 width 3072; intended use not
   established.
5. **Non-reconstructed rooms:** item pickup/use semantics outside 8 IR scenes are static graph
   derivations, not runtime-simulated; conditional closure assumes reachable item placement.
6. **Hidden-secret cooldown residual (D24-01):** `$CFC6` conditional `$0590=$98` write static-only;
   star OAM tile/visibility/popup cursor/cursor scratch differ on some frames; gameplay unaffected.
7. **FCEUX extended-route divergence (D24-04):** emulator boot/RNG phase difference (preserved
   D20-02 class); no FCEUX natural validation for 0x2E/0x2F.
8. **Audio:** waveform synthesis out of scope (U05); audio phase differences classified only.
9. **Cycle-exact dot-phase raster/WRAM latency:** boundary pixel residuals documented; no
   cycle-accurate PPU/CPU emulation introduced.
10. **Pre-existing test failures:** 21 safe-suite failures inherited; 2 deselected tests not run
    as they rewrite historical artifacts in place.

---

## 19. Manifest and Package Integrity

- `artifact_manifest.json`: schema `rom-inspector-phase24-27-artifact-manifest/1`; lists every
  package file except itself with repo-relative path, package path, size, SHA-256, category;
  implementation file records for 22 shared/new source/tool/test files; unchanged anchors;
  `manifest_self_listed=false`.
- `evidence/manifest_verification.json`: independent re-read/re-hash of every manifest entry and
  full package walk; 0 mismatches, 0 unlisted package files (manifest self-excluded); produced by
  `tools/game_ir/phase24_27_finalize.py --manifest`.
- Key recorded hashes at report writing:
  - `game_ir.json`: `e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c` (1,960,375 B)
  - `schema/game-ir-0.16.schema.json`: `231dcdbf334c80173feb62851cb75c1d4f30c4f73c3e700b78289e48b35b68a5` (273,117 B)
  - `reconstructed/world_graph.json`: `60513bb63a8ccc4bd96a9d0b02245d91928b9777e7942e1865db8da30c098064` (779,723 B)
  - `evidence/validation_report.json`: `a551dec5c19260c528904c6dcf0cd9116118f314ce2a8df6b8709dc4e6ce38f0` (336,820 B)
  - `evidence/determinism_report.json`: `d63e729472bb65b0c9f0b370e8a37e0bec147785f84d5cc1a36cc0c0b2d9d7fc` (13,429 B)
  - `evidence/world_graph_validation.json`: `127cede89116063f4f18fa891de9e38ccdbb9bbd014ce098638c9de734134f68` (3,621 B)
- Historical packages verified read-only in `evidence/preservation_check.json`; manifest excludes
  only itself and includes the verification report; finalizer fails non-zero on any mismatch.

---

## 20. Exact File Inventory

Complete per-file exact inventory (path, size, SHA-256, category) is in `artifact_manifest.json`
and independently verified in `evidence/manifest_verification.json`. Group summary:

| Group | Content |
|---|---|
| Root docs/manifests | `PHASE_24_27_HOLISTIC_REPORT.md`, `README.md`, `discrepancy_register.json/.md`, `game_ir.json`, `artifact_manifest.json` |
| `schema/` | `game-ir-0.16.schema.json` |
| `assets/` | 196 byte-identical v0.15 assets + `graphics/t13_object_tiles.bin` (197 files) |
| `reconstructed/` | `world_graph.json`, `world_graph/{room_inventory,transitions,room_coverage_matrix,reachability_analysis}.json`, `rooms/room_{17,45,46,47}.json`, `presentation/multi_room_presentation_v016.json`, `room2f_extension_windows.json` (11 files) |
| `scenarios/` | `n1_natural_route_0_to_0x2F.json`, `n1_route_to_2f_load_probe.json`, `n1_route_to_2f_room2f_probe.json` |
| `evidence/` | JSON reports/indexes (`validation_report.json`, `determinism_report.json`, `preservation_check.json`, `world_graph_validation.json`, `presentation_evidence_index.json`, `manifest_verification.json`), `tests/` logs/XML/results, `pixel_validation/n1_route_to_2f/` 116 images (29×4), `mesence_reference/` three natural captures (RAM/OAM/CHR/palette/NT/screenshots/manifests), `fceux_reference/n1_route_to_2f/` 151 retained attempt artifacts, capture run log |
| `quality_gates/` | `quality_gates.json`, `QUALITY_GATE_REPORT.md`, 19 per-gate JSON files |
| `docs/` | `TARGET_ROOM_FINDINGS.md`, `ARCHITECTURE_V016.md`, `REPRODUCIBILITY.md` |
| `audit/` | `independent_holistic_audit.md` |
| Tools/tests (repo) | `tools/game_ir/build_phase24_27_{world_graph,schema,ir}.py`, `capture_phase24_27.lua.tmpl`, `phase24_27_mesen_capture.py`, `phase24_27_validate.py`, `phase24_27_determinism.py`, `phase24_27_preservation_check.py`, `phase24_27_build_evidence.py`, `phase24_27_finalize.py`; `tests/game_ir/test_phase24_27_*.py` (4 files); `src/game_ir/schema/game-ir-0.16.schema.json` |
| Immutable historical | Phase 15/16–19/20–23 packages untouched; v0.13/v0.14/v0.15 IR/schemas untouched |

Exact package path/hash for every file including all assets and screenshots is therefore
authoritatively recorded in `artifact_manifest.json` (with `evidence/manifest_verification.json`
confirming every entry after write).

---

## 21. Final Acceptance

Phase 24–27 is **ACCEPTED**. Every mandatory mission requirement is met with ROM evidence,
machine-readable world graph validation, additive Game IR v0.16.0, natural controller-only
capture reaching Room 0x2F, deterministic state/presentation validation with zero unclassified
mismatches, preserved historical packages/schemas, unchanged baseline failure set, complete
quality-gate evidence, discrepancy register, audit, and independently verified artifact manifest.

Accepted classified limitations: D24-01 hidden-star cooldown presentation residual, D24-02/03
capture/frame alignment conventions, D24-04 FCEUX extended-route phase divergence, D24-05/06
loading/dot-phase boundary transients, D24-07 audio phase out of scope, D24-08 pre-existing test
failures, D24-09 world-graph unresolved stub internals, D24-10 conditional natural 0x2F semantics.

---

## 22. Appendix — Required Evaluation Mapping (22 Mandatory Report Sections)

1. Executive summary — Section 1
2. Final verdict — Section 2
3. Key discoveries — Section 3
4. Room inventory/coverage statistics — Section 4
5. World graph summary — Section 5
6. Transitions/trigger conditions — Section 6
7. Natural reachability & classification — Section 7
8. Detailed findings 0x11/0x2D/0x2E/0x2F — Section 8
9. Additional rooms implemented — Section 9
10. Game IR/architecture changes — Section 10
11. Runtime/presentation changes — Section 11
12. Natural scenarios — Section 12
13. FCEUX/MesenCE differential results — Section 13
14. Determinism/reproducibility — Section 14
15. Regression/preservation — Section 15
16. QG-24..QG-42 — Section 16
17. Discrepancy register — Section 17
18. Unresolved issues — Section 18
19. Manifest/integrity — Section 19
20. Exact file inventory — Section 20
21. Final acceptance — Section 21
22. Section mapping/close-out — this appendix (no additional hidden claims beyond Sections 1–21).
