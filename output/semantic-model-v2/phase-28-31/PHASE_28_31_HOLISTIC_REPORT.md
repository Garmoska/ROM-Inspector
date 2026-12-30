# Phase 28–31 Holistic Report — Full World Scene Reconstruction & Gameplay Coverage Expansion

Target ROM: *The Fantastic Adventures of Dizzy (USA)*, Aladdin Compact Cartridge (1993), NES,
mapper 71 submapper 0, 256 KiB PRG, 8 KiB CHR-RAM,
SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

Package: `output/semantic-model-v2/phase-28-31/`. Original project `C:/Leonov/rom-inspector` and the
ROM were never modified. No `git add`, `git commit` or `git push` was performed.

---

## 1. Executive Summary

Phase 28–31 audited all 50 ordinary rooms `0x00–0x31` from original ROM data, reconstructed the
complete static presentation for all 50 rooms, added an additive Game IR v0.17.0 containing 50
scenes and 50 presentation configurations, implemented reusable shared mechanisms supported by ROM
evidence, and validated the result against the preserved natural-input reference route and with
controlled-entry engine tests.

Key outcomes:

- **Complete 50-room audit** (`audit/room_audit.json`): every room's ROM header/pointers/banks,
  tilemap/attributes/collision, palette/backdrop, inline CHR + direct CHR-RAM image (0 unknown bytes),
  T02 handlers/placement, T13 records, decoded script stream, hidden secrets, OAM composition,
  dynamic updates, animations, environment effects, exits/transitions, shared-mechanism dependencies,
  provenance and remaining unknowns. Complexity: B=2, C=18, D=30 (new rooms: B=2, C=10, D=30).
- **Additive Game IR v0.17.0**: 50 scenes (8 historical preserved + 42 new), 50 presentation configs,
  42-room assets, full T02 handler tables, new state variables, explicit unmodeled-handler
  declarations, and new modeled shared mechanisms (`screen_y_clamp`, `screen_y_clamp_bottom`,
  constant `region_decor_b1` profiles, six decor CHR animation entry points, door dynamic background
  patches).
- **Static presentation validated 50/50 rooms** pixel-exact against an independent ROM-only
  extraction renderer, with full asset hash parity.
- **Natural regression PASS**: v0.17.0 reproduces v0.16.0 exactly on the preserved 7420-tick N1 route
  (771 common variables compared every tick: 0 mismatches; events hash equal; presentation snapshots
  equal; final state room 0x2F / world_x 366 / screen_y 104 / score 186).
- **Transitions**: 67/67 modeled exit-list records and 31/31 scripted transitions validated by
  controlled-entry engine tests.
- **Playability**: 20 rooms fully playable (8 reference + 12 new controlled-entry-validated),
  29 partially playable (ROM T02 handlers 1/4/7/11 and/or bank-0 room scripts not reconstructed),
  1 data-only/unused (0x10). All 42 new rooms deterministic under repeated controlled-entry runs.
- **Coverage** is machine-readable and separates Extracted (50/50), Presentation (20 full, 30
  partial, 50 static-validated) and Playable (20 full, 29 partial, 1 data-only).
- **Determinism** all checks true; **Historical preservation** all anchors/schemas/packages intact;
  IR rebuild byte-identical.
- **Quality gates** QG-28-01..QG-28-22: **19 PASS, 3 PARTIAL, 0 FAIL, 0 BLOCKED** (see §28).

Honest scope statement: complete reconstruction of every gameplay handler in all 42 new rooms was
not achievable within this session. 29 new rooms contain ROM-defined handlers that are not
reconstructed; they have complete static presentation, modeled shared mechanisms and declared static
semantics, and are classified partially playable. New rooms also have no emulator reference capture
(differential validation is available only for the 8 preserved rooms; new rooms use ROM-only
independent static parity plus engine controlled-entry tests).

---

## 2. Final Verdict

**PARTIAL — ACCEPTED WITH CLASSIFIED LIMITATIONS.** All audit, architecture, integration, static
presentation, regression, determinism, preservation and packaging mandates are met; gameplay
coverage is maximised where ROM evidence permitted but 29 of 42 new rooms remain partially playable
due to unmodeled ROM handlers, and no emulator differential capture exists for new rooms. No
unexplained mandatory discrepancy remains; all residuals are in the discrepancy register.

---

## 3. Initial Baseline and Preservation Anchors

| Anchor | SHA-256 |
|---|---|
| ROM | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Game IR v0.13.0 | `5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c` |
| Game IR v0.14.0 | `1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3` |
| Game IR v0.15.0 | `78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9` |
| Game IR v0.16.0 | `e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c` |

Baseline safe-suite run (before changes, 2 historical artifact-rewriting tests deselected):
568 passed / 21 failed / 2 deselected; 21 failure identifiers recorded and re-compared after changes
(§26). Reusable mechanisms identified before implementation: shared engine procedures (T02 dispatch,
item-use handler descriptors/dispatch for all 32 handlers, T13 slot scan, hidden secrets, exit/scripted
transition checks, vertical lifts, ambient/B8C5, bonus groups, meter HUD, OAM priority passes,
presentation `chr_animation` / `dynamic_background` / `t13_inventory_chr`), `room_extraction` and
`chr_operation_discovery` generic ROM extractors, and the Phase 24–27 world graph.

---

## 4. Complete 50-Room Audit

Full record per room: `audit/room_audit.json` (schema `rom-inspector-phase28-31-room-audit/1`);
summary table `audit/room_audit.md`. Every room required fields: room id/hex, dimensions, ROM header,
map pointer/bank, descriptor table pointer/bank, collision aux pointer/bank, palette block pointer,
inline CHR pointer/list, stream pointer, exit-list pointers, description pointer, T01 pointer,
tilemap/attributes/collision hashes, palette bg/sprite/variants, direct CHR image hash/bytes, T02
entries with placement decode and state allocation/visited flag mapping, T13 records, complete
decoded script stream, exits, hidden secrets, OAM/dynamic/animation/environment/special-mechanism
inventories, complexity, shared-mechanism dependencies, provenance and remaining unknowns.

Highlights:

- All 50 script streams decode completely with the 63-entry shim table (terminator `$0000`).
- Room 0x10: header `aux_pointer_2=$8001` is not a stream; no T02, T13, inline CHR; duplicates 0x2D
  map/palette data; no incoming ROM reference.
- T13 records exist in 32 rooms (64 records); hidden-secret table covers 49 rooms (211 entries).
- Backdrop `$DB` decoded from palette-block variant[0] byte0 via bank1 `$BE00–$BE65`; values are
  0x0D, 0x2C (rooms 0x08–0x0C) or 0x1C etc. per room.

---

## 5. Room Complexity Classification

`audit/room_complexity.json` (evidence-backed). Counts over all 50 rooms: **A=0, B=2, C=18, D=30**.
New rooms: B=2 (`0x02, 0x04`), C=10 (`0x03, 0x08, 0x09, 0x0A, 0x0C, 0x15, 0x19, 0x1C, 0x30, 0x31`),
D=30 (all others). Class D rule: unmodeled T02 handler 1/4/7/11 or unmodeled gameplay stream handler,
or room 0x10 anomaly. Existing 8 reference rooms are also classified (C for 0x0D/0x0E/0x0F/0x2D/0x2E;
etc.).

## 6. Shared Mechanism Inventory

`audit/shared_mechanisms.json` — 48 mechanism entries with rooms, status and evidence. Modeled and
reused: T02 handlers 0/2/3/5/6/8/9/10/12, T13 generic item-use dispatch, hidden-secret scan, exit
and scripted transition checks, vertical lifts (`$9DDC`), ambient B8C5/B8C5-cooldown/bank14 variants,
region effects, meter bonus objects, priority passes, source-drawn bonus groups, decor CHR animation,
bridge/cart/dynamite/particle scripts, region decor selector, door patches. New in Phase 28–31:
`screen_y_clamp` (`$A970`/`$A983`), `screen_y_clamp_bottom` (`$AA0B`), constant `region_decor_b1`
profiles (`$8795/$8799/$87A0`), decor CHR animation entry points (`$A2CC/$A2DB/$A2EA/$A2F9/$A308`),
door dynamic background patches for new door rooms, extended T02 state buffer `$04E5–$0523`.
Unmodeled (declared): T02 handlers 1/4/7/11 and the bank-0 room-specific handlers listed in the audit
(including `$BB7E` special warp, `$F50A` region screen shift, `$F9F5` PPU packet draw, several
state-machine sequences).

## 7. Implementation Dependency Graph

`audit/dependency_graph.json`: 50 room nodes, shared-mechanism nodes, dependency edges room→mechanism,
and room-transition link edges from the Phase 24–27 world graph. Computed from audit usage; establishes
implementation order (G0 reference → G1/G2 simple/interactive → G3 dynamic → G4 unmodeled-handler rooms).

## 8. Room Grouping and Implementation Sequence

`audit/room_grouping.json`:
- G0 existing reference scenes: 0x00, 0x0D, 0x0E, 0x0F, 0x11, 0x2D, 0x2E, 0x2F (preserved).
- G1 Class A: none.
- G2 Class B: 0x02, 0x04.
- G3 Class C: 0x03, 0x08, 0x09, 0x0A, 0x0C, 0x15, 0x19, 0x1C, 0x30, 0x31.
- G4 Class D: remaining 30 new rooms, with 22 evidence-based subgroups by (unmodeled T02 set,
  unmodeled stream shims) — e.g. rooms 0x25–0x2A share T02 handler 4 + `$BB7E` warp; 0x1D/0x1E share
  handlers 1/11; 0x0B/0x12/0x17 share handler 7.

## 9–11. Rooms Fully Reconstructed / Partially Reconstructed / Not Implemented

- **Fully reconstructed (20 total)**: 8 reference rooms (0x00,0x0D,0x0E,0x0F,0x11,0x2D,0x2E,0x2F +
  accepted classified Phase 24–27 residuals) and 12 new rooms: **0x02, 0x03, 0x04, 0x08, 0x09, 0x0A,
  0x0C, 0x15, 0x19, 0x1C, 0x30, 0x31** (static presentation exact, all present T02/stream handlers
  modeled or presentation-only, controlled-entry validated, deterministic). New rooms carry the
  limitation "no emulator capture; engine controlled-entry only".
- **Partially reconstructed (29 new rooms)**: 0x01, 0x05, 0x06, 0x07, 0x0B, 0x12, 0x13, 0x14, 0x16,
  0x17, 0x18, 0x1A, 0x1B, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
  0x29, 0x2A, 0x2B, 0x2C. Static presentation complete; missing unmodeled T02 handlers
  (1/4/7/11) and/or room-specific bank-0 script handlers listed per room.
- **Data extracted, not playable (1)**: 0x10 (unused/unreferenced duplicate; aux pointer not a stream).
- **Not implemented at all**: none of the 50 rooms lacks a scene and presentation config; every room
  is extractable and statically renderable. Unmodeled subsystems: special entry stubs 0x7A–0x7F,
  APU waveform synthesis (out of scope), the room-specific handlers above.

## 12. Extracted Coverage — 50 / 50

See `docs/COVERAGE_METRICS.md` and `evidence/coverage_report.json`. Missing data: none. Unresolved
extraction fields: room 0x10 `aux_pointer_2=$8001` not a stream.

## 13. Presentation Coverage — 20 full / 30 partial / 50 static-validated

Static validation: `evidence/static_presentation_validation.json` — 50/50 pass, 0 pixel mismatches,
tiles/attributes/collision/CHR/palette parity. Dynamic features configured where ROM evidence exists:
priority passes in 26 rooms (existing+new), decor CHR animations in 9 new + 2 legacy rooms, door
dynamic background patches in 6 new rooms, lifts/ambient/bonus/T02 groups per modeled handlers.
Partial rooms are those with unmodeled T02/stream presentation-affecting handlers (29) plus 0x10.

## 14. Playable Coverage — 20 full / 29 partial / 1 data-only

`evidence/coverage_report.json` `playable_coverage`: fully_playable 20
(naturally_validated 8, engine_controlled_entry_only 12), partially_playable 29, data-only 1.
Distinguishes natural accessibility (world graph: 36 natural / 11 conditional / 2 special-entry /
1 unused; naturally observed 9) from controlled-entry validation.

## 15. New Game IR Version and Schema

- IR: `output/semantic-model-v2/phase-28-31/game_ir.json`, version `0.17.0`, schema
  `src/game_ir/schema/game-ir-0.17.schema.json` (identical package copy).
- Additive schema changes: `ir_version` pattern accepts 0.17.x; presentation schema const
  `game-ir-presentation/0.17.0`; room_script_entry kinds `screen_y_clamp`, `screen_y_clamp_bottom`;
  `t02_handler` variant `unmodeled_t02_handler`; provenance property
  `phase28_31_evidence_index`; `instr_t02_init_handlers.state_byte_vars` maxItems 64.
- Loader: prefix 0.17 supported; v0.17 requires `extensions.phase28_31`, phase24_27 + world_graph;
  historical error paths preserved.
- Deterministic rebuild produces byte-identical `game_ir.json`.

## 16. Architecture Changes

`docs/ARCHITECTURE_V017.md`; source modifications additive and minimal:
`src/game_ir/loader/__init__.py` (v0.17 gates/validation), `src/game_ir/runtime/engine.py`
(0.17 additive event hooks, new room-script kinds, skip unmodeled T02), 
`src/game_ir/presentation/presentation_model_v15.py` (0.17 schema enable, `is_v017`),
`src/game_ir/presentation/renderer.py` (select multi-room presentation for 0.17.0).
No room-specific engine forks; presentation remains read-only.

## 17. Shared Mechanism Implementation Details

- `screen_y_clamp` (`$A970` room 0x22, `$A983` room 0x1E): when world_x high byte equals the
  parameter high byte and world_x ≥ parameter, clamp player.screen_y to parameter (0x0A).
- `screen_y_clamp_bottom` (`$AA0B` room 0x13): screen_y ≥ 0xB0 → screen_y=screen_y_prev=0xBD, vel_y=0.
- `region_decor_b1` constant profiles: `$8795`→0x88, `$8799`→0x8A, `$87A0`→0x04 (rooms 0x12/0x14/0x15/
  0x16/0x31).
- Decor CHR animation: `$A2CC` B2=0x17/$A486; `$A2DB` B2=0x59/$A426; `$A2EA` B2=0x0C/$A3F6;
  `$A2F9` B2=0x17/$A456; `$A308` B2=0xAA/$A3C6; `$A30D` B2=0x1F/$A3C6.
- Door patches: `$C300/$C400` patch descriptors 243/244 (rooms 0x08–0x0C) and 85/76 (room 0x20)
  wired through existing `ppu_patch_queue_tick` + `dynamic_background.patches`.
- T02 state buffer extended to `$04E5–$0523`; `$0517–$0523` reuse the existing scratch variables
  (true RAM aliasing preserved).

## 18. Static Presentation Validation

`evidence/static_presentation_validation.json`: 50/50 rooms pass; every room `pixel_mismatches=0`,
all data checks true (tiles/attributes/collision/CHR/map/bg-palette/sprite-palette/tilemap refs),
3 camera-window tile/attribute/palette checks true. Room 13 historical asset convention and room 0
runtime NMI sprite palette are documented historical exceptions handled explicitly in the checker.

## 19. Dynamic Presentation Validation

Verified at runtime: presentation model enabled for 0.17.0 (`is_v016`/`is_v017`), decor CHR overlay
changes bytes on even frame phases for room 0x12, v0.16 no-overlay path unchanged (`chr.room0`
identity); renderer renders every room in loading (sprites suppressed) and normal gameplay frames
deterministically (50/50 rooms × 3 renders). Priority-pass configs validated against stream entries
and thresholds; door patches configured only for evidenced door rooms. Unmodeled dynamic handlers
remain declared (D2831-01/02).

## 20. Gameplay and Collision Validation

All 42 new rooms: controlled-entry real load path (`scene_load_step`), spawn on collision-derived
floor, idle/move/jump 80-tick smoke, render at 3 checkpoints, presentation snapshot, deterministic
repeat; 0 errors; 42/42 identical. New mechanism runtime tests pass (clamp variants, decor selectors,
unmodeled T02 skip). Collision maps are extracted from ROM aux tables and hash-verified against
independent extraction for all 50 rooms.

## 21. Transition and Persistence Validation

- Exit-list: 67/67 modeled records pass controlled-entry trigger, correct arrival room, 13-tick load
  completes with `scene.loading=0`, `scene.room_ready=1`.
- Scripted: 31/31 records pass (including new room-0x13 records 6/14; flag-gated records tested with
  flag injected; unconditional with flag 255).
- Item persistence route (controlled entry): room 0x02 load initialises display slots with records 13
  and 50; record 13 picked up (active var 0, queue.b contains 13); inventory queue settles; scripted
  transition record 16 moves to room 0x0D; queue record 13 and collected state persist; score
  increases (first-visit reward); pressing B dispatches item handler 1 (`door_transition_handler`,
  guarded in room 0x0D as ROM-defines).
- Restart restores tick-0 state/presentation/frame exactly; room re-entry verified in exit chain and
  duplicate-run hash equality.

## 22. Multi-Room Gameplay Scenarios

`scenarios/`: copied N1 natural route (controller input only, 7420 ticks, 8 rooms), room0 regression
reference, controlled-entry exit chain 0x0A→0x0B→0x0C→0x0D→0x0E, controlled-entry item persistence
0x02→0x0D, controlled-entry dynamic rooms (0x0A lift/ambient/priority; 0x1C decor; 0x31 priority/
platform; 0x20 door patches). Natural route exercised with controller input; all other routes are
explicitly labelled controlled-entry state injection and are never reported as natural.

## 23. FCEUX / MesenCE Differential Results

No new emulator capture was produced in Phase 28–31. Differential validation uses the preserved
MesenCE natural N1 capture evidence indirectly via the v0.16.0 vs v0.17.0 N1 regression (identical
common state 771 variables × 7420 ticks, identical events hash, identical presentation snapshots;
final room 0x2F, world_x 366, screen_y 104, score 186). For the 42 new rooms, independent ROM-only
static extraction parity (50/50 rooms, 0 pixel mismatches) replaces emulator capture; classified
D2831-04. Historical FCEUX/MesenCE residuals (D24-01..D24-10) are preserved.

## 24. Determinism Results

`evidence/determinism_report.json` (schema `rom-inspector-phase28-31-determinism/1`): all 5 checks
true — identical full runs (7420 ticks state/presentation/frame hashes), restart restores tick 0,
scheduler chunking 60/120/240/600 Hz identical to single-step reference (700 ticks), controlled-entry
repeat identical, IR rebuild byte-identical. 42/42 new rooms deterministic in playability validation.

## 25. Performance Results

2000-tick N1 prefix: v0.16.0 0.3775 ms/tick; v0.17.0 0.3802 ms/tick (+0.72%). No new per-frame
allocations introduced; static resources decoded/cached via ResourceManager; room data immutable.
Session init ~0.9 s due to larger IR/asset set.

## 26. Regression Test Results

- Focused Phase 28–31 tests: `tests/game_ir/test_phase28_31_{ir_schema,audit_coverage,presentation,
  runtime_validation,preservation_manifest}.py` — **24 passed / 0 failed** after finalize
  (`evidence/tests/phase28_31_tests.log`).
- Safe full suite (`pytest tests -q -p no:cacheprovider` with the two historical
  artifact-rewriting tests deselected): 615 collected, 613 run. The post-change run recorded 591
  passed / 22 failed: the 21 failure IDs are **identical** to the pre-change baseline (0 new
  historical failures) and the single extra failure was this phase's own manifest test executed
  before `artifact_manifest.json` existed; it passes after finalize (so the effective final result is
  592 passed / 21 pre-existing failures / 2 deselected). Logs and ID sets in `evidence/tests/`.
- N1 natural regression v0.16 vs v0.17: PASS (§23).

## 27. Historical Artifact Preservation Evidence

`evidence/preservation_check.json`: PASS. ROM and v0.13–v0.16 IR hashes unchanged; historical schema
source/package copies identical (game-ir.schema.json, 0.14, 0.15, 0.16); Phase 15 183/183, Phase
16–19 557/557, Phase 20–23 2,512/2,512, Phase 24–27 944/944 manifest entries intact with 0 extra
files. Shared implementation files modified additively: loader, engine, presentation_model_v15,
renderer (before hashes recorded in Phase 24–27 manifest; after hashes in preservation report).

## 28. Quality Gate Results

`quality_gates/quality_gates.json` + 22 per-gate JSON + `QUALITY_GATE_REPORT.md`:
- PASS (19): QG-28-01,02,03,04,05,06,07,10,11,12,14,15,16,17,18,19,20,21,22.
- PARTIAL (3): QG-28-08 Dynamic Presentation, QG-28-09 Gameplay Behavior, QG-28-13 Differential
  Validation (reasons in gate JSON and report).
- FAIL (0), BLOCKED (0).

## 29. Discrepancy Register

`discrepancy_register.json` / `.md`: 9 entries, 0 unclassified/unexplained:
D2831-01 unmodeled T02 handlers (rooms listed); D2831-02 unmodeled bank-0 room scripts; D2831-03
special-entry stubs 0x7A–0x7F inherited; D2831-04 no emulator captures for new rooms; D2831-05 CHR
pattern-table-0 stale path; D2831-06 room 0x10 anomaly; D2831-07 room 0x0D door patches not added to
preserved config; D2831-08 inherited D24 residuals; D2831-09 performance informational.

## 30. Unresolved Issues

1. Unmodeled T02 handlers 1/4/7/11 (state machines/moving objects/hazards) in 17 rooms (list in
   audit) — gameplay partial.
2. Unmodeled bank-0 room-specific script handlers (states `$0722–$0770`, `$A9/$AB/$AC/$F8/$FC`,
   `$BB7E` warp, `$F50A` region shift, `$F9F5` PPU packet draw) — gameplay/presentation partial.
3. Special-entry stubs 0x7A–0x7F and their exit records remain unmodeled; the engine raises if an
   exit selects an unmodeled special target (inherited behavior).
4. No emulator reference captures for the 42 new rooms.
5. Room 0x10's purpose/unreferenced duplicate status unresolved (WG-U03).
6. CHR pattern table 0 predecessor-path stale tiles unobservable without natural captures.
7. Inherited Phase 24–27 residuals (hidden-star cooldown, capture alignment, audio phase, etc.).

## 31. Package Manifest and Integrity Verification

`artifact_manifest.json` lists every package file except itself (path, package path, size, SHA-256,
category) plus implementation file records; `evidence/manifest_verification.json` independently
re-hashes every entry and walks the package: 0 mismatches, 0 unlisted files,
`verification_pass=true`. Key hashes: `game_ir.json` sha256 =
`ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609`; schema sha256 recorded in
manifest; see `artifact_manifest.json` for the exact package file list (all files except the
manifest itself and the verification report).

## 32. Exact File Inventory

Authoritative inventory: `artifact_manifest.json` (every file with size/SHA-256/category).
Groups: root docs/manifest/game_ir/discrepancy; `schema/`; `assets/` (197 v0.16 byte-identical +
42 rooms × 9 assets + 9 full T02 tables + metadata); `audit/` (room audit, complexity, mechanisms,
dependency graph, grouping, extracted coverage, audit summary, independent audit); `evidence/`
(validation, static presentation, natural regression, transition, playability, coverage, determinism,
preservation, evidence index, manifest verification, tests logs/XML/results); `quality_gates/`;
`docs/`; `reconstructed/rooms/*.json` (42) + `reconstructed/presentation/multi_room_presentation_v017.json`;
`scenarios/` (5).

## 33. Independent Holistic Audit

See `audit/independent_holistic_audit.md`: methodology, independently verified claims, deliberate
non-claims (no natural claims for new rooms, no overclaim of partial rooms, no emulator differential
claim for new rooms), residual risks and conclusion (PARTIAL / ACCEPTED WITH CLASSIFIED LIMITATIONS).

## 34. Final Acceptance Assessment

Accepted as Phase 28–31 **PARTIAL completion** with maximised verified coverage:
- All 50 rooms audited and extracted (50/50); all 50 statically rendered and pixel-validated.
- 20 fully playable rooms (8 reference incl. natural validation + 12 new controlled-entry-validated);
  29 partially playable rooms with explicit unmodeled-handler records; 1 data-only unused room.
- All modeled transitions validated (67/67 + 31/31); natural regression exact; determinism,
  preservation, quality gates and manifest verified.
- Residual gaps are explicitly documented and classified; nothing is hidden or overclaimed.
