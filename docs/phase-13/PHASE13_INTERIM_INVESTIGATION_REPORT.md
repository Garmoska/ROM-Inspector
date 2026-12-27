# PHASE 13 — INTERIM INVESTIGATION REPORT
## Mine & Elevator Reconstruction: Evidence Audit and Methodology Review

**Checkpoint type:** Mandatory investigation checkpoint — **not** an implementation phase.
**Date:** 2026-12-26
**Repository:** `C:\Leonov\rom-inspector`
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes; verified before and after this report)
**Authoritative status:** This report is the authoritative record of the Phase 13 investigation state at the checkpoint. Implementation is **STOPPED** pending review/approval of the revised strategy in §9.

> **Important working-tree disclosure (read first).** Before this checkpoint instruction was received, the session had already started Phase 13 implementation work: it created new draft artifacts under `output/semantic-model-v2/phase-13/` (including a draft `vertical_slice/game_ir.json` v0.13.0), new tooling under `tools/game_ir/`, and modified **four shared infrastructure files** (`src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json`, `src/game_ir/runtime/engine.py`, `src/game_ir/loader/__init__.py`). Per instruction 1 ("Preserve all existing work… Do not delete, overwrite or regenerate"), nothing was reverted. All historical Phase 5–12 and Phase 13A deliverable artifacts are byte-unchanged, the Phase 12 Game IR v0.12.0 is byte-unchanged, and the ROM is unchanged. The draft implementation is **unapproved, unverified, and frozen**; §11 recommends an explicit keep/revert decision before any work resumes.

---

## 1. Executive summary

The Phase 13 investigation established the ROM-level representation of rooms, metatiles, CHR-RAM, palettes, collision, object placement, scripts and transitions for the four target rooms (0x11, 0x2D, 0x2E, 0x2F), and decoded the wrench → elevator-controller mechanism statically end to end. It also produced one major runtime finding that invalidates the first planned natural scenario and exposes a methodology problem: the room 0x11 script handler `$B252` (a bonus-entity group) is gameplay-affecting (meter +5 per overlap frame; meter saturation sets `$AA` player mode 1), and the room 0x11 ambient handler `$F9D6→$BEFC` consumes RNG as a function of the OAM cursor `$15`. Because OAM-cursor accounting and `$B252`/`$B129`/`$B43F` are not yet modeled, the natural capture diverged from the draft IR at reference tick 3464 (frame 4363) and the reference player entered mode `$AA=1` at tick 3499 (frame 4398), never reaching the wrench or room 0x2D in emulator evidence.

Key confirmed results (all with ROM address references in §5–§7):

1. **ROM map infrastructure is fully identified** (Phase 7 inventory + Phase 13 static analysis): 22-byte room headers (bank 1), 17-byte 4×4-tile descriptors (banks 3/5), maps in bank 2 (width blocks × 6), 32-byte bank-1 collision mask tables evaluated by fixed `$DF48`, bank-1 room palette blocks (42 bytes) with fixed sprite palette at `$C1D2`, bank-1 inline CHR lists replayed through `chr_operation_discovery`/`ChrRamTimeline`, bank-1 T02 script table `$86CE` + handler tables `$9F8C`/`$9FA9`, fixed-bank T13 records `$F599`, fixed-bank exit lists, bank-0 scripted transitions `$A5E1`, bank-1 room script stream via header bytes 18–19 and fixed dispatcher `$F48A`, fixed stubs `$E190-$E382`. Mapper 71 (`BF909x`) bank model confirmed from the emulator source and code (`STA $C00A/$C00B/$C012/$C018` select a 16 KiB bank at `$8000-$BFFF` using the written value; bank 15 fixed at `$C000-$FFFF`).
2. **All four target room dossiers are statically complete** for descriptor, map, collision, palettes, CHR timeline, T02 entries, T13 placements, room-script streams, exits, hidden secrets and description text (`output/semantic-model-v2/phase-13/evidence/room_dossiers.json`, `room_script_handlers.json`, `t02_handlers.json`, `t13_mine_records.json`).
3. **Wrench / controller mechanism is statically decoded** (`evidence/wrench_handler_31.json`, `elevator_state_provenance.json`): T13 record 2 (`$F5AD`, text "A SOLID METAL WRENCH", handler index 31) at room 0x11 `world_x=1382, screen_y=120`; item-use dispatch `$8BC0-$8C2C` jumps via `$8C3D[31] = $BACC`; handler 31 requires room `$2D` and `$F84C(center_x=1017, center_y=160, half 24×10)`, then sets `$0738=$0739=$073A=$073B=1`, awards +10 score (`$D3F4 A=1,Y=2`), and calls `$8C30` (display-slot clear). It calls no extra SFX; dispatch plays SFX 12.
4. **The four flags are the four mine vertical lifts**: `$9DDC` indexes `$0733,Y` with lift-table entry index `Y`; entries 5–8 (`$9DA6+5×6…`) are room 0x2D (x=180), 0x2E (x=1076), 0x2F (x=1204, `world_x_hi<6`) and 0x2F (x=1812, `world_x_hi>=6`). Entries 5–8 have `y_enable=0`; the flag gates activation/auto-move (`$9E84`, `$9EC3`), not initial placement.
5. **A Phase 13A static claim is contradicted**: the claimed `$073B` read at bank 13 `$8F77` is a false positive inside CHR/data (bank 13 contains CHR data decoded by `FA45(14)` and code only around `$B31F+`); the real readers of `$0738-$073B` are the indexed reads in `$9DDC` and the presentation read `LDA $0738` at `$BAFC`.
6. **Runtime checkpoint status is NOT REACHED for the gameplay targets**: natural emulator captures exist only for the prefix into room 0x11 (`work/prefix_ref`, 4,161 frames) and a divergent full attempt (`work/full_ref`, 6,380 frames). Wrench pickup, controller activation, lift motion, and rooms 0x2D/0x2E/0x2F are **not** naturally observed in emulator evidence yet. `work/full_ref` diverged from the draft IR because of unmodeled `$B252` meter overlaps and OAM-cursor-driven RNG consumption.
7. **Inefficiency finding:** the investigation mixed static and runtime work without first completing the OAM-cursor/RNG model for the new rooms. That produced an 865-tick planned path and a 5,481-tick capture that were invalidated at tick ~3464; the wasted runtime was ~18 s of capture plus ~10 minutes of search/composition, and the divergence could have been predicted statically from `$B252`'s `JSR $F328` and `$F9D6`'s cursor-dependent RNG loop.

---

## 2. Current investigation inventory (chronological)

### 2.1 Static analysis activities

| # | Activity | Artifacts / paths | Outcome |
|---|---|---|---|
| S1 | Baseline inspection: repo layout, Phase 12 & 13A reports, ROM hash, baseline pytest | `/tmp/baseline_pytest.log` (shell capture; 439 tests, exit 0), Phase 12/13A reports | Baseline confirmed: ROM hash `6bc07e1f…aa05`, Phase 12 IR `27390152…f7f7`, Phase 13A 439 tests passing |
| S2 | Read Phase 7 room inventory for target rooms; dumped headers, maps, exits, T02, T13, scripted transitions, special stubs | `output/semantic-model-v2/phase-7/room_descriptor_inventory.json` (protected, read-only) | Room headers/maps/exits/T02/T13 structures located for 0x11/0x2D/0x2E/0x2F |
| S3 | Read Phase 13A static evidence: room descriptions, T13 item records, item-name text, hidden secrets, edition verification | `output/semantic-model-v2/phase-13a/evidence/*.json` (protected, read-only) | Item texts mapped to T13 records; wrench record 2; 55 item texts; 211 secret entries; room description strings |
| S4 | Investigated mapper model for bank switching | MesenCE source `C:\Leonov\mesence-recon\repo\Core\NES\Mappers\Codemasters\BF909x.h`; `src/rom_inspector/mapper_profile.py` | Confirmed mapper 71: write to `$C000-$FFFF` selects 16 KiB bank at `$8000-$BFFF` by written value; bank 15 fixed at `$C000-$FFFF` |
| S5 | Disassembled item-use handler 31 and helpers | Inline `disasm.py` (Phase 12 work) → `evidence/wrench_handler_31.json` | Handler 31 (`$BACC-$BAFB`), `$F84C`, `$8C30`, `$8BC0-$8C2C`, `$D3F4`, `$F8B5` fully decoded |
| S6 | Read/disassembled elevator lift routine `$9DDC-$9FED`, lift table `$9DA6`, flag array `$0733,Y` | `evidence/elevator_state_provenance.json` | Flag → lift entry mapping; flag read sites `$9E0F`, `$9E84`, `$9EC3`; control-machine draw `$BAFC` read `$0738` |
| S7 | Scanned all 16 PRG banks for direct absolute references to `$0738-$073B` | `evidence/elevator_state_provenance.json#direct_absolute_reference_scan` | Code references: `$BAEA/$BAED/$BAF0/$BAF3` writes, `$BAFC` read; all other hits in data regions (bank 7 `$AF71`, fixed `$F7D3` inside T13 table, bank 13 `$8F77` in CHR data) |
| S8 | Disassembled item-use jump table `$8C3D` (40 entries) and mine-relevant handlers | `evidence/item_use_handlers.json` | Handler 0/2/3/6/8/13/18/23/24/25/31 facts; room restrictions, hitboxes, state writes, score, SFX |
| S9 | Decoded T02 dispatch (`bank1 $8650-$86CD`), handler tables `$9F8C`/`$9FA9`, state stride, visited-flag mechanism (`$C200`/`$F918`), handlers 0/2/3/5/6/8/9/10/12 | `evidence/t02_handlers.json`; inline disassembly | Complete decode of handler tables 5 (`$8C8D`), 9 (`$8E01`+`$9C2B`), 10 (`$8F94`), 12 (`$9074`); discovered 26-entry handler-8 table `$8D4B-$8E00` (Phase 12 resource held only 16 entries); discovered `$03D2` 8-bit wrap for entries ≥256 |
| S10 | Decoded room-script stream format (`$F482/$F48A`), shims `$F4E1/$F4DB/$8966/$9DDC/$F9D6/$FC2B` and room handlers | `evidence/room_script_handlers.json`; `tools/game_ir/extract_phase13_assets.py` | Stream pointers and entries decoded for all four rooms; handler semantics classified gameplay vs presentation vs unmodeled |
| S11 | Decoded special stub `$E25D-$E2F5` (room 0x7D mine cart ride) and exit mapping | `evidence/special_stubs.json` | Static targets: results return to 0x2E at (162,64)/(1488,40) or route to 0x12/0x18/0x1E; minigame body not decoded |
| S12 | Decoded hidden-secret bitmap size and room-script/room-visit bitmap distinction | Inline ROM reads; `fixed $F920-$F92F`, `$FC53-$FC8C`, `$F8E6-$F918` | Secret availability bitmap is 32 bytes `$074F-$076E` (Phase 12 IR modeled only 8); room-visit bitmap is `$0712-$0719` (separate) |
| S13 | Extended asset extraction to 4 rooms + tables + CHR timeline | `tools/game_ir/extract_phase13_assets.py`; `output/semantic-model-v2/phase-13/vertical_slice/{assets,resource_manifest.json}` | 175 resources / 176 files; 62 new resources; existing 112 resources bit-identical to Phase 12; CHR timeline produces `chr.room11/2d/2e/2f` with 0 unknown bytes |
| S14 | Built deterministic static-evidence datasets | `tools/game_ir/build_phase13_evidence.py`; `output/semantic-model-v2/phase-13/evidence/` (10 files) | Dossiers for all four rooms; provenance; handler decodes; manifest |
| S15 | Draft IR builder + schema/engine/loader extensions (pre-checkpoint, unapproved) | `tools/game_ir/build_phase13.py`, `patch_schema_13.py`; modified shared files; draft IR | Draft v0.13.0 validates in local loader; 389 variables, 8 scenes. **Not accepted; see §11** |

### 2.2 ROM structures and tables examined (evidence references)

- T01 room pointer table bank 1 `$8003-$8068` (51 LE pointers); 22-byte headers bank 1 (`src/rom_inspector/room_architecture.py`, `room_descriptor_inventory.json#room_headers`).
- Target room headers: `$A8C2` (0x11), `$B5E3` (0x2D), `$B6AB` (0x2E), `$B77D` (0x2F).
- Room maps bank 2: `$9393` (0x11), `$A75B` (0x2D), `$A8C3` (0x2E), `$AA2B` (0x2F); descriptor tables bank 5 `$A7B5` (0x11), bank 3 `$AADB` (0x2D/0x2E/0x2F); descriptor size 17 bytes.
- Collision aux tables bank 1: `$BA86` (0x11), `$BD92` (0x2D/0x2E/0x2F); solidity routine fixed `$DF48-$E03A`.
- Palette blocks bank 1: `$BA32` (0x11), `$BD3E` (0x2D, 0x2E), `$BD68` (0x2F); base sprite stream fixed `$C1D2-$C1E1`.
- Inline CHR lists bank 1: `$A8D8` (0x11), `$B5F9` (0x2D), `$B705` (0x2E), `$B7B6` (0x2F); CHR loaders fixed `$DD59/$DE1C/$DEBF/$DEA2/$DF48`; discovery in `src/rom_inspector/chr_operation_discovery.py`; replay in `src/rom_inspector/chr_ram_scenarios.py::ChrRamTimeline`.
- T02 table bank 1 `$86CE` (332×3, sentinel `FF 33 04`); per-frame handler table bank 1 `$9F8C`; init table bank 1 `$9FA9`; visited flag tables fixed `$C200-$C2FF` and `$F918-$F91F`; state base `$04E5`.
- T13 table fixed `$F599` (64×10); item text bank 1 `$8067-$864F`; T13 slot setup `$888D-$8965`; per-frame scan `$8966-$8A62`; pickup `$8B22/$F2B0-$F2CC`.
- Item-use jump table bank 0 `$8C3D` (40×2); dispatch bank 0 `$8BC0-$8C2C`; helper `$F8B5-$F8E5` (fixed), `$8AA4-$8AE4` (queue), `$D3F4-$D413` (score), `$F328-$F373` (meter), `$F84C-$F882` and `$F81A-$F84B` (overlap).
- Room script streams bank 1: `$A949` (0x11), `$B62D` (0x2D), `$B6C1` (0x2E), `$B793` (0x2F); dispatch fixed `$F482-$F4B7`; room draw/state handlers `$9DDC-$9FED`, `$BAFC-$BB79`, `$87A5-$87E3`, `$95DA-$96A7`, `$99A2-$99F7`, `$9D1B-$9DA6`, `$B43F-$B684`, `$B252-$B33F`, `$B129-$B24F`, `$A2F9-$A3C5`, `$A30D-$A3C5`, bank 14 `$BED4-$BF30`, bank 8 `$B8A3/$B9FA`.
- Lift table bank 0 `$9DA6-$9DDB` (9×6): entries 0–4 rooms 0x0F/0x0C/0x0B/0x0A/0x24 (y_enable=1), entries 5–8 rooms 0x2D/0x2E/0x2F/0x2F (y_enable=0).
- Hidden-secret tables bank 13 `$B3CC/$B49F/$B572/$B645` (211 entries); availability `$074F-$076E`; init `$F920-$F92F`; scan `$B31F-$B3CC`.
- Room exit lists fixed bank: `$C778/$C77B` (0x11), `$C853/$C856` (0x2D), `$C859/$C85F` (0x2E), `$C862/$C865` (0x2F).
- Scripted transitions bank 0 `$A5E1` (31×13): none source from 0x11/0x2D/0x2E/0x2F.
- Special stubs fixed `$E190-$E382`; room 0x2E top record `$C859` threshold 200 → room 0x7D.
- ROM identity/edition: Phase 13A `edition_verification.json` (6 Aladdin static indicators ED-01…ED-06; ED-07 unresolved), unchanged.

### 2.3 Runtime experiments and emulator sessions (new in this session)

| # | Experiment | Purpose | Initial state | Actions | Result | New information | Reusable evidence |
|---|---|---|---|---|---|---|---|
| R1 | Baseline pytest run (`python -m pytest -q -p no:cacheprovider`) | Verify Stage-0 regression | Unmodified repo | None (tests only) | 439 passed, exit 0 | Baseline intact before edits | `/tmp/baseline_pytest.log` (shell temp; not repo artifact) |
| R2 | Phase-13 extractor pipeline run (6 extractors into `output/semantic-model-v2/phase-13/vertical_slice`) | ROM-only resource extraction | ROM only | Deterministic static extraction | 175 resources / 176 files; existing 112 resources byte-identical to Phase 12 | Reusable Room 0x11/2D/2E/2F assets + tables; CHR reconstruction | `output/.../phase-13/vertical_slice/resource_manifest.json`, `assets/**` |
| R3 | CHR timeline probe (inline Python using `room_architecture.load_prg`, `discover_room_change_ops`, `ChrRamTimeline`) | Check ROM-only CHR reconstruction for new rooms | ROM only | Visit order 0→0x0E→0x0F→0x11→0x2D→0x2E→0x2F | 0 unknown bytes; room15 state matches Phase 12 `72c1ac4a…`; new SHA-256 `01671cd1…/53e3516d…/2d57700d…/00f1f565…` | Confirms loader-op model extends to new rooms | `vertical_slice/assets/metadata/chr_timeline_phase13.json`, `graphics/chr_room*.bin` |
| R4 | IR-only replay of Phase 12 Scenario A + 116 right ticks in draft v0.13 IR | Verify draft IR reaches 0x11 transition matching Phase 12 probe | IR init state (frame 899) | Scenario A windows + right 4046–4161 | Transition 15→17 at tick 3227 (frame 4126); player room 17 x=81,y=56 at tick 3262 | Confirms draft room load/exit-list wiring for 0x11 | IR simulation script output (ephemeral); `work/scenario_prefix_probe.json` |
| R5 | IR-only BFS wrench planner (`work/plan_mine.py`, output `work/path_wrench.json`) | Find controller-only input path to T13 record 2 | Post-tick-3262 draft IR state | 865-tick action sequence | Reached record 2 pickup at IR tick 4127 (x=1376,y=136); path 865 actions | Planned natural candidate input; **not** emulator evidence | `work/path_wrench.json` (865 actions), `work/plan_mine.py` |
| R6 | IR-only rope-consumption and queue-wait simulation (inline + `work/run_mine_plan.py`) | Understand why wrench was not in active slot 3 | Post-wrench IR state (queue B `[0,0,0,7]`) | 55 idle, B×2, wait | B at tick 4205 dispatches unmatched record 7 (rope); queue shifts so wrench reaches b3=2 by tick 4253 | Confirms queue blocking semantics: active slot 3 held rope; an item cannot pass an occupied slot (static `$8AA4` + IR) | `work/run_mine_plan.py`, `work/compose_mine.py` |
| R7 | IR-only left-jump/cave route simulation | Find route from wrench area to 0x2D without top-exit | Post-consume IR state (tick 4253) | 761 ticks: left+A when x>230, else left | Bottom exit 17→45 at tick 5014, commit world_x=81, screen_y=30; load 13 ticks (IR) | Identifies accessible bottom exit under left hill (x≈81) rather than under-bridge chamber | `work/compose_mine.py` (works with in-code route; **not yet persisted as a standalone reproducible script**) |
| R8 | Draft IR Sim of room 0x2D walk + wrench use (`work/compose_mine.py`) | Verify draft controller rule | IR post-load x=529,y=30 | Right 269 ticks, settle, B×2 | x=1016 at settle, drift to 1022; B dispatch at IR tick 5331 sets all four flags=1, score 124→134 | Draft rule hitbox fixed; end-to-end IR-only controller activation | `work/composed_actions.json` (5,481 ticks), `work/compose_mine.py` |
| R9 | Phase 12 runtime regression check (`tools/game_ir/run_phase12_runtime.py` Scenario B) | Ensure engine edits did not alter historical behavior | Phase 12 IR + Scenario B | 1,895 ticks | Final hash `8ff1c8b8…9b9e` == expected; APU 16,245 | Backward compatibility of v0.12 path preserved at this sample | stdout only |
| R10 | **MesenCE natural prefix capture** (`tools/game_ir/run_phase13_reference_capture.py`, `work/scenario_prefix_probe.json` → `work/prefix_ref`) | Validate draft IR vs emulator for room 0x11 entry only | Boot + start windows; natural controller windows from Phase 12 Scenario A + right 4046–4161 | 4,161 frames (ticks 3,262), 10.7 s wall | Entry 15→17 at frame 4126 matches; player movement frames 4141–4161 matches; differences: known Phase 12 popup-RNG fields plus new room-0x11 T02 h9 state (`$04F4/$04F3`) due to RNG divergence | Natural room 0x11 entry confirmed; RNG/cursor divergence identified as blocker | `work/prefix_ref/` (67 files), `work/scenario_prefix_probe.json` |
| R11 | **MesenCE natural full scenario capture** (`work/scenario_full_probe.json` → `work/full_ref`) | Attempt to naturally observe wrench pickup and controller | Same boot/prefix + composed 5,481-tick input (R5–R8) | 6,380 frames max, 17.6 s wall | **Diverged**: reference meter rose 20→95 from `$B252` overlaps starting tick 3464 (frame 4363); player mode `$AA` became 1 at tick 3499 (frame 4398); player froze at x=555; never reached wrench/0x2D; ended room 15 | Critical finding: `$B252` (room 0x11 bonus entities) and meter-saturation `$AA=1` are gameplay-critical and unmodeled; RNG divergence also perturbs T02 states | `work/full_ref/` (247 files), `work/scenario_full_probe.json`, `work/compare_full.py` output |
| R12 | IR-vs-reference comparison scripts (`work/compare_full.py`, inline diffs) |  Measure divergence & classify fields | Captures R10/R11 | Read-only comparison | First mismatch tick 3100 (frame 3999, popup-derived RNG); room-0x11 divergence tick 3464 / 3499; `world_x` mismatch from tick 3500 | Quantifies dependency chain: popup cursor → ambient RNG → T02/hazard/bonus states | `work/compare_full.py`, `work/full_ref/states.ndjson`, `events.ndjson` |

**Not performed at this checkpoint:** no emulator state injection, no deterministic repeat captures (repeats), no full differential verification, no new Phase 13 tests, no final quality gates, no holistic report.

### 2.4 Scripts created / modified

| Path | Kind | Notes |
|---|---|---|
| `tools/game_ir/build_phase13_evidence.py` | New | Deterministic static-evidence extractor → `phase-13/evidence/` (10 files) |
| `tools/game_ir/extract_phase13_assets.py` | New | ROM-only resource extractor for 4 rooms, tables, CHR timeline, SFX 8/16 |
| `tools/game_ir/capture_phase13.lua.tmpl` | New | MesenCE capture template; extended hooks/fields (276 fields incl. `$04F4-$04F6`, `$0517-$0527`, `$0712-$0719`, `$0728`, `$0732`, `$073C`, `$0779`, `$077D`, compact T13 bytes, `$074F-$076E`) |
| `tools/game_ir/run_phase13_reference_capture.py` | New | MesenCE reference runner (uses new template) |
| `tools/game_ir/build_phase13.py` | New (draft) | Builds draft v0.13.0 IR from Phase 12 IR + manifest |
| `tools/game_ir/patch_schema_13.py` | New (draft) | Patched schema to draft 0.13.0 definitions |
| `output/semantic-model-v2/phase-13/work/plan_mine.py` | New (work) | IR BFS/A* planner; generated `path_wrench.json` |
| `output/semantic-model-v2/phase-13/work/run_mine_plan.py` | New (work) | Wrench+consume base + abandoned combined search |
| `output/semantic-model-v2/phase-13/work/plan_stage2.py` | New (work) | Staged search attempt; superseded by deterministic route in `compose_mine.py`; background run stopped |
| `output/semantic-model-v2/phase-13/work/compose_mine.py` | New (work) | Deterministic full-plan composition + IR verification |
| `output/semantic-model-v2/phase-13/work/compare_full.py` | New (work) | IR vs reference full-state/event comparator |
| Phase 12 `work/disasm.py`, `work/probe_*` | Read-only reused | Static disassembler and existing Phase 12 probe evidence (`probe_room15_right_exit` frames 4126–4160) |
| Shared files modified (pre-checkpoint, frozen) | Modified | `src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json`, `src/game_ir/loader/__init__.py`, `src/game_ir/runtime/engine.py` |

### 2.5 Intermediate datasets and generated artifacts

- **Static evidence** (`output/semantic-model-v2/phase-13/evidence/`): `rom_identity.json`, `room_dossiers.json` (47 KB), `elevator_state_provenance.json` (17.8 KB), `wrench_handler_31.json` (23.3 KB), `item_use_handlers.json` (9.6 KB), `t02_handlers.json` (10.0 KB), `room_script_handlers.json` (66.3 KB), `special_stubs.json` (12.0 KB), `t13_mine_records.json` (13.3 KB), `rom_evidence_manifest.json`. The manifest records SHA-256 of each file except itself.
- **Extracted assets** (`output/semantic-model-v2/phase-13/vertical_slice/assets/`, 176 files): 4 room tilemaps/attributes/collision; raw headers/maps/descriptors/aux; 8 palette JSONs; 4 CHR images; 4 room metadata; 4 stream metadata; 4 stream tables; new handler tables 5/9/10/12, handler-9 vectors, handler-8 26-entry table, visited group/mask tables; `metadata/chr_timeline_phase13.json` (147 operations across 7 states); `audio/sfx_8.json`, `audio/sfx_16.json`; all 112 Phase-12 resources identical.
- **Draft IR** (`output/semantic-model-v2/phase-13/vertical_slice/`): `resource_manifest.json` (175 resources/176 files), draft `game_ir.json` (v0.13.0, 389 variables, 8 scenes; SHA-256 `ce87d341d74d77efd906b63ed345eaff5bc3b8651a57ce9c63d64b647b35e5f3`, unverified/unapproved).
- **Runtime captures**: `work/prefix_ref/` (67 files: states/events/APU/audio_state, 10 checkpoints OAM/palette/nametable/RAM/CHR + manifest); `work/full_ref/` (247 files: same artifact classes for 39 checkpoints + manifest); both classified `natural_input_no_state_injection`, ROM hash recorded, MesenCE command recorded.
- **Scenarios/work**: `work/scenario_prefix_probe.json` (3,262 ticks), `work/scenario_full_probe.json` (5,481 ticks, 257 windows), `work/composed_actions.json`, `work/path_wrench.json`, `work/stage2a.out`, `work/search_to2d.log`.

### 2.6 Tests and validation activities

- Baseline full suite (before edits): **439 passed, exit 0**.
- `load_game_ir` validation of draft v0.13.0: **passes local loader/schema** (not an accepted-game-IR validation).
- Historical Phase 12 runtime Scenario B regression: final hash matches expected.
- After the pre-checkpoint schema/engine edits, `python -m pytest tests/game_ir -q` showed **6 failures**, all expected-and-unresolved consequences of the draft shared-file changes: `test_phase11_schema.py::test_v11_schema_copies_identical_and_new_defs_present` and `test_phase12_schema.py::test_v12_schema_copies_identical_and_new_defs_present` (expect schema `$id` 0.12.0), and 4 tests in `test_phase13a_preservation.py` (expect schema/engine/loader unchanged and no Phase 13 files). The full test suite was not re-run after edits. No Phase 13 tests were written.

---

## 3. Runtime experiment audit (what each experiment contributed, redundancy)

- **Necessary / high-value:** R10 (prefix natural capture) is the minimal runtime experiment needed to validate any room-0x11 model; it confirmed the 0x11 entry transition and surfaced the RNG/cursor dependency at low cost (10.7 s, 4,161 frames). R11 was valuable as a diagnostic (exposed `$B252`/mode-1 and end-to-end divergence) but was run **prematurely**, before the room-0x11 script/RNG/cursor model was complete; the 5,481-tick capture could have been deferred until R10's discrepancies were resolved. R3/R4/R9 were cheap verifications of static models; R9 should accompany every shared-engine change.
- **Redundant or low-value:** R5/R6/R7/R8 (IR-only planning) were useful as design aids but are not evidence of original behavior; the wrench path planner and the abandoned stage-2 planner (`plan_stage2.py` background run, ~5 min CPU at ~430 nodes/s, killed/replaced) are redundant with a direct deterministic route once geometry was understood. Three separate planner/composer scripts overlap. The first heuristic aimed at the under-bridge chamber (x≈860), which the collision map shows enclosed except the bottom exit hole; the accessible route is the under-hill cave at x≈24–96. This wasted search time. The long planned path (865 ticks) also inflated the invalid capture.
- **Experiments replaceable by static analysis:** why the wrench was not in active inventory slot 3 is fully answerable statically from `$8AA4-$8AE2` and `$8BC0-$8C2D` (implemented; R6 confirmed). The room-0x11 entry transition was already evidenced by Phase 12 `work/probe_room15_right_exit` (frame 4126, commit world_x 2591, C500 4127, 888D 4139, first move 4141); R10 is a repeat of that transition with new model comparison rather than new discovery.
- **Unresolved runtime dependence:** whether `$B252`/`$B129`/`$B43F` state arrays start at deterministic values (they live in `$0517-$052E` scratch RAM shared with other handlers), whether dynamic `$9754` tile updates affect collision, whether lift motion matches (SFX 14/18/3, coupling `$82C1`), and death/reset semantics of `$0738-$073B` genuinely require runtime observation after the static model is complete.

---

## 4. ROM map infrastructure analysis

### 4.1 Room descriptors — **CONFIRMED (statics; Phase 7 decoders + Phase 13 verification)**

- **Room identity:** 50 normal rooms `0x00–0x31`; T01 pointer table bank 1 `$8003-$8068` (51×2 LE, includes non-header index `0x32` anomaly at `$8FD6`, handled by bank 0 `$8485` room rewrite to `$18`). Execution room ID is RAM `$93`, loaded from the T01/header path at room change. Target headers:

| Room | Header ptr (bank 1) | Width blocks | Start coord | Descriptor table (bank:ptr) | Exit ptrs (top/bottom) | Aux1 ptr | Palette block | Inline CHR list | Description ptr | Aux2 / script stream | Map ptr (bank 2) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0x11 | `$A8C2` | 56 (0x38) | `$8A00` | 5:`$A7B5` | `$C778`/`$C77B` | `$BA86` | `$BA32` | `$A8D8` | `$A8FD` | `$A949` | `$9393` |
| 0x2D | `$B5E3` | 60 (0x3C) | `$8840` | 3:`$AADB` | `$C853`/`$C856` | `$BD92` | `$BD3E` | `$B5F9` | `$B664` | `$B62D` | `$A75B` |
| 0x2E | `$B6AB` | 60 (0x3C) | `$8840` | 3:`$AADB` | `$C859`/`$C85F` | `$BD92` | `$BD3E` | `$B705` | `$B73E` | `$B6C1` | `$A8C3` |
| 0x2F | `$B77D` | 60 (0x3C) | `$8840` | 3:`$AADB` | `$C862`/`$C865` | `$BD92` | `$BD68` | `$B7B6` | `$B7E5` | `$B793` | `$AA2B` |

- **22-byte header layout** (`src/rom_inspector/room_architecture.py::parse_t01_headers`): byte 0 = width in 4-tile blocks; bytes 1–2 LE = start coordinate word; 3–4 = descriptor table pointer; 5–6 = exit-list pointer 1 (top); 7–8 = pointer 2 (bottom); byte 9 = descriptor table bank; 10–11 = aux pointer 1; 12–13 = palette block pointer; 14–15 = inline CHR list pointer; 16–17 = description text pointer; 18–19 = aux pointer 2; 20–21 = map pointer. Phase 7 labels `aux_pointer_1`/`aux_pointer_2` semantic roles as "UNKNOWN" in its unresolved list; Phase 12/13 evidence establishes aux1 is the 32-byte tile-collision mask table and aux2 is the room script stream pointer (both **CONFIRMED** by use in `$DF48`/`$F482` and extraction).
- **Encoding:** no compression on map bytes or descriptors; they are direct indexed tables. Maps are `width_blocks × 6` bytes read from bank 2. Bank switching: mapper 71 BF909x; any write to `$C000-$FFFF` sets the 16 KiB PRG bank at `$8000-$BFFF` from the written value (address is not the bank selector; values used are e.g. `STA $C00A`=0 bank0, `$C00B`=1 bank1, `$C012`=8, `$C018`=14). Bank 15 is fixed at `$C000-$FFFF`.

### 4.2 Tile and metatile representation — **CONFIRMED**

- **Metatile = 4×4 individual 8×8 tiles (32×32 px) = one 17-byte descriptor**: 16 tile IDs row-major (`d[0..15]`) + 1 attribute byte (`d[16]`). Evidence: `room_architecture.py` descriptor parsing, `extract_phase13_assets.py::extract_room`, `vertical_slice/assets/tilemaps/*_tiles.bin`/`*_attributes.bin`, phase-7 `classifications.rooms`.
- Map block grid = width in 4-tile blocks × 6 block rows (height fixed 24 tiles = 192 px). Map byte = descriptor index. Full tilemap dimensions: 0x11 224×24 tiles (1,792 px wide); 0x2D/0x2E/0x2F 240×24 tiles (1,920 px wide). Max descriptor indices referenced: 238 (0x11), 159 (0x2D), 159 (0x2E), 154 (0x2F). Unreferenced descriptor tail extents remain UNKNOWN (Phase 7 note).
- **No separate foreground collision layer**: visual tiles and collision share the same tile IDs, with solidity supplied by the per-room aux mask table (see 4.5). Background layer only (single plane); HUD is separate (fixed HUD tilemap/attribute resources used by earlier phases).
- **Tile dictionary / reuse:** descriptors are shared within a room via the descriptor table, and the 13 descriptor tables are shared across rooms (0x2D/0x2E/0x2F share bank 3 `$AADB`). Tile IDs index into the 512-tile CHR-RAM (two pattern tables); tile-to-graphics mapping is runtime-loaded CHR (4.3).

### 4.3 CHR graphics — **CONFIRMED (statics; runtime confirmation for new rooms pending)**

- Graphics are not CHR-ROM; the ROM carries CHR-RAM loader tables/streams. Per-room **inline CHR list** (bank 1 pointer in header bytes 14–15) contains 5-byte entries naming source bank, tile count / address unit, source address, destination pattern-table address (e.g., 0x11 list `$A8D8`, first entry bank 4 source `$A597`, 208 tiles → PPU `$1000-$1CFF`; phase-7 `room_descriptor_inventory.json#inline_chr_lists`). Additional CHR operations come from fixed loader tables `$DD59/$DE1C/$DEBF/$DEA2/$DF48` and bank-0 `$C500/$8444/$C1E3`.
- **ROM-only temporal reconstruction** (`chr_operation_discovery.py` + `ChrRamTimeline`): replaying the generic room-change operation catalog over the natural visit order 0→0x0E→0x0F→0x11→0x2D→0x2E→0x2F yields complete images with 0 unknown bytes: `chr.room11` SHA-256 `01671cd1012675e7…`, `chr.room2d` `53e3516dcb5c4a38…`, `chr.room2e` `2d57700daa7dff70…`, `chr.room2f` `00f1f56562071baa…` (total 147 operations; `metadata/chr_timeline_phase13.json`). The room 0x0F state hash reproduces Phase 12's `72c1ac4a8b37efb4…`, cross-validating the method.
- **Uncertainty:** CHR timeline is visit-order specific; runtime CHR bytes for the four rooms have not yet been compared against these images; cross-room carryover (animated tiles) is not modeled (known from Phase 12 U37).

### 4.4 Palettes and attributes — **CONFIRMED (statics); runtime pending**

- Each room header points to a bank-1 **42-byte palette block**: 3-byte sprite-color override + three 13-byte background variants. Background expanded as `[0x0D, v0[1..3], 0x0D, v0[4..6], 0x0D, v0[7..9], 0x0D, v0[10..12]]` (universal backdrop `$0D`); 0x11 block `$BA32` (`0D 29 37 | …`), 0x2D/0x2E `$BD3E` (`09 19 29 | …`, variants identical), 0x2F `$BD68` (`12 05 27 | …`). Sprite palette = fixed stream `$C1D2-$C1E1` (16 colors) with block bytes 0–2 overriding positions 13–15 / PPU palette indices 29–31. Extracted: `palette.room11/2d/2e/2f_bg/_sprites`.
- **Attribute data:** one byte per 4×4-tile map block (`descriptor byte 16`), stored as `tilemaps/*_attributes.bin`; palette selection per block uses the standard NES 2-bit attribute quadrant derived from this byte by the renderer (`src/game_ir/systems/render.py::_attr_palette`).
- **Uncertainty:** runtime palette-write timing (VRAM upload during `$C500` load) and per-room palette variant switching are not runtime-observed for the target rooms.

### 4.5 Collision and physical properties — **CONFIRMED (statics); dynamic-update effect INFERRED**

- Collision is **not** implied by tile graphics alone. Each room header's `aux_pointer_1` points to a 32-byte bank-1 mask table. Fixed `$DF48-$E03A` computes `solid = aux[tile >> 3] & (0x80 >> (tile & 7))`. Extracted 32-byte tables: 0x11 `$BA86` = `000000007fffff0000000003c103401ec1700010020070000e071205270d2627`; 0x2D/0x2E/0x2F `$BD92` = `7f80007e7fffdfcbf3d0000000000000000000100202400507801205270d0616`. Solid-tile counts in the 24-row maps: 0x11 932/5376; 0x2D 3226/5760; 0x2E 2911/5760; 0x2F 3189/5760.
- Special properties (ladders/platforms/hazards/moving lifts) are **not** separate collision classes in the map: they are implemented by scripts/handlers (e.g., vertical lift `$9DDC` modifies player `screen_y` via coupling `$82C1-$82E4`; hazard/region scripts call `$F328/$B036`; T02 handlers draw/animate and score). Player movement physics is the shared bank-0 routine `$8130-$8725` (already reconstructed in Phases 8–12 and verified for rooms 0/0x0E/0x0D/0x0F).
- **Uncertainty (INFERRED):** `$9754` deferred tile updates (axe bridge `$96AA`, dynamite blast `$9D1B`, key/door overlay in earlier phases) write background/nametable tiles; Phase 12 classified its key-door use as presentation-only. Whether a `$9754` update ever changes the collision map used by `$DF48` was not verified for the mine rooms; current model treats them as presentation-only. This must be confirmed before relying on post-blast/post-axe collision behavior.

### 4.6 Object placement — **CONFIRMED (statics)**

Objects are independent of the tilemap and split across two systems:

- **T02 script/object table** (bank 1 `$86CE`, 332 × 3-byte records `[room_id, handler_index, parameter]`, sentinel `FF 33 04`). Per-frame dispatch `bank1 $8650-$86CD` indexes handler address table bank 1 `$9F8C` and passes parameter in `$45`; room enter `$F883`/`$868F` runs init table `$9FA9`. Shared handler state starts at `$04E5` (pointer `$D5/$D6`), advanced by each handler's own stride (0:2, 2:0, 3:0, 5:2, 6:4, 8:5, 9:5, 10:4, 12:0). Visited-bit selection uses the 8-bit dispatch index `$03D2` (wraps mod 256 for entries ≥256): `LDX $03D2; LDY $C200,X` (= index>>3) → flag byte `$0774+Y`; mask `$F918[$03D2 & 7]` (= 1<<bit). Room-visit reward bitmap is separate at `$0712-$0719` (same tables `$C200/$F918`). Target room T02 entries: 0x11 entries 71–78 (handlers 0,0,2,3,2,6,6,9); 0x2D 296–303 (12,12,5,5,5,10,10,10); 0x2E 304–314 (5×6, 12×4, 8); 0x2F 315–319 (12×3, 0×2). Visited flag byte/mask mapping per entry is in `evidence/room_dossiers.json#t02_entries`. Newly decoded handlers: 5 (`$95D5`, table `$8C8D` stride 5, oscillating bonus +2 meter), 9 (`$9ADA`, table `$8E01` stride 7 + vectors `$9C2B`, wandering hazard: toggles `$03CB` and sets `$03CC=$0F` unless room 0x15/0x16), 10 (`$9C51`, table `$8F94` stride 8, horizontal moving platform + meter add), 12 (`$9F13`, table `$9074` stride 3, visited bonus pickup: toggle visited bit, meter −50 saturating, score +10, SFX 16). Handler 8 table is 26 entries (`$8D4B-$8E00`), not 16 as extracted in Phase 12.
- **T13 pickup objects** (fixed bank `$F599`, 64 × 10-byte records: room, world_x LE, screen_y, source-tile pointer, item-use handler index, bank-1 item-text pointer, special-flag index). Active state lives in compact RAM bytes `$05CD+5r+3` (screen-Y while active; cleared by `$F2B0` pickup). T13 slot setup `$888D-$8965`, per-frame `$8966-$8A62`, pickup `$8B22/$F2B0`. Target rooms: 0x11 records 2 (wrench wx 1382 y 120 handler 31 flag 0 source `$AA05`) and 5 (mushroom wx 620 y 126 handler 2 flag 2 `$8A7D`); 0x2D records 12 (Grand Dizzy elevator key wx 726 y 120 handler 3 flag 2 `$8542`) and 58 (brass cymbals wx 1800 y 90 handler 24 `$A8ED`); 0x2E records 19 (axe wx 264 y 144 handler 6 `$8024`), 49 (dragon egg wx 1680 y 160 handler 0 `$965C`), 57 (shamrock wx 1850 y 120 handler 23 `$A1BD`); 0x2F none. Handler 0 is RTS/no action. Record 48 is the other dragon egg at room 0x05 (wx 148, y 240, handler 0). Room 0x2E script `$B43F` scans inventory queue B slots 1–3 for records `$30/$31` (48/49) to drive the dragon nest effect at `world_x >= $0670`.
- **Other object systems:** room-script stream at header aux2 (bank 1): `$A949` (7 entries), `$B62D` (14), `$B6C1` (16), `$B793` (10); fixed dispatcher `$F482/$F48A` reads 2-byte handler pointers + handler-owned params, terminated `00 00`, switches to bank 0 (or shims to bank 8/14). Hidden-secret pickup table bank 13 (211 entries; `$B3CC` rooms, `$B49F/$B572` x lo/hi, `$B645` y); availability bitmap `$074F-$076E` (32 bytes, init `$FF` by `$F920-$F92F`); star counter `$0770`=250 (`$F92A`). Scripted transitions bank 0 `$A5E1` (31×13 bytes); none source from the four target rooms. Special stubs fixed `$E190-$E382`; stub 0x7D handler `$E25D-$E2F5` runs bank-13 `JSR $8013` minigame and returns to 0x2E at (162,64)/(1488,40) or 0x12/0x18/0x1E.

---

## 5. Four-room reconstruction status

Status vocabulary: **STATIC DECODED** = ROM data/code extracted and consistent; **PARTIAL** = some aspects decoded; **NOT OBSERVED** = no natural emulator capture; **DRAFT UNAPPROVED** = pre-checkpoint draft IR artifact exists but is not accepted evidence.

### 5.1 Room 0x11 (room 17)

| Category | Status | Evidence | Remaining uncertainty |
|---|---|---|---|
| Room descriptor | STATIC DECODED | Header `$A8C2`; `room_dossiers.json#0x11` | — |
| Map geometry | STATIC DECODED | Map bank2 `$9393`; descriptors bank5 `$A7B5`; 56×6 blocks; 224×24 tiles; max desc 238; `tilemaps/room11_{tiles,attributes}.bin` | Unreferenced descriptor tail extent; dynamic `$9754` tile updates not reflected |
| Tile definitions | STATIC DECODED | 17-byte 4×4 descriptors; loaded assets | Per-tile semantic roles not individually annotated |
| CHR graphics | STATIC DECODED (ROM-only) | Inline list `$A8D8`; `chr.room11` SHA `01671cd1012675e7…`; 88 timeline ops | Not runtime-compared; visit-order dependent; carryover not modeled |
| Palette information | STATIC DECODED | Block `$BA32`; `palette.room11_bg/_sprites` | Runtime palette upload timing unobserved |
| Collision | STATIC DECODED | Aux `$BA86`; 932 solid tiles; `collision.room11`; `$DF48` rule | `$9754` effect on collision INFERRED none; player kinematics in-room unobserved for full path |
| Object placement | STATIC DECODED | T13 rec 2 (wrench), 5 (mushroom); T02 entries 71–78; hidden secrets 6 entries; `room_dossiers.json` | T02 h9 (wandering hazard) runtime state not matched (RNG); bonus group `$B252` unmodeled |
| Scripts | STATIC DECODED + PARTIAL semantics | Stream `$A949`: `$95DA` bridge anim, `$87A5` B1, `$FC2B` bank8 presentation, `$A30D` decor, `$8966` T13, `$B252` bonus entities, `$F9D6→$BEFC` ambient; `room_script_handlers.json` | `$B252` and `$B129`-style entities not modeled; OAM cursor/RNG contributions of `$FC2B`/`$A30D`/`$F9D6` not exact |
| Exits | STATIC DECODED; entry naturally observed; exit-out NOT OBSERVED in emulator | Top `$C778`→0x0F; bottom `$C77B` ≤1000→0x2D, `$C77E`→0x12; Phase 12 probe + R10 entry frame 4126; 13-tick load observed | Bottom exits to 0x2D/0x12 not naturally observed; exit coordinates/load timing for those not runtime-confirmed |
| Runtime observation | PARTIAL (entry + 20 ticks walking) | `work/prefix_ref` frames 4126–4161: player `world_x/screen_y/anim` match draft IR; `work/full_ref` diverged at tick 3464/3499 | No natural wrench pickup; no complete room traverse; RNG/cursor divergence |

### 5.2 Room 0x2D (room 45)

| Category | Status | Evidence | Remaining uncertainty |
|---|---|---|---|
| Room descriptor | STATIC DECODED | Header `$B5E3`; `room_dossiers.json#0x2D` | — |
| Map geometry | STATIC DECODED | Map `$A75B`; descriptors bank3 `$AADB`; 60×6 blocks; 240×24 tiles; max desc 159 | Descriptor tail extent; dynamic updates |
| Tile definitions | STATIC DECODED | `tilemaps/room2d_*` | Semantic roles |
| CHR graphics | STATIC DECODED (ROM-only) | Inline list `$B5F9`; `chr.room2d` SHA `53e3516dcb5c4a38…`; 108 ops | Not runtime-compared |
| Palette information | STATIC DECODED | Block `$BD3E` (shared 0x2E); `palette.room2d_*` | Runtime timing unobserved |
| Collision | STATIC DECODED | Aux `$BD92`; 3,226 solid tiles; `collision.room2d` | Player kinematics/lifts unobserved |
| Object placement | STATIC DECODED | T13 rec 12 (elevator key, handler 3), 58 (cymbals, handler 24); T02 entries 296–303 (h12 ×2, h5 ×3, h10 ×3) | Cymbals conflict unresolved; T02 runtime states unobserved; handler 3 applies in lift entry 2 (room 0x0B) not 0x2D |
| Scripts | STATIC DECODED + PARTIAL | Stream `$B62D`: `$BAFC` control-machine draw, `$8966`, `$F4DB` OAM pass, 8×`$F4E1` meter objects, `$9DDC` lift, `$87C7` B1, `$FC2B` | `$FC2B`/`$F4DB` presentation effects not decoded; OAM cursor exactness not modeled |
| Exits | STATIC DECODED; NOT OBSERVED | Top `$C853`→0x11; bottom `$C856`→0x2E | No natural observation |
| Runtime observation | NOT OBSERVED | Only draft IR simulation (R8) | Full room unobserved in emulator |

### 5.3 Room 0x2E (room 46)

| Category | Status | Evidence | Remaining uncertainty |
|---|---|---|---|
| Room descriptor | STATIC DECODED | Header `$B6AB`; `room_dossiers.json#0x2E` | — |
| Map geometry | STATIC DECODED | Map `$A8C3`; descriptors bank3 `$AADB`; 60×6 blocks; 240×24 tiles; max desc 159 | Descriptor tail extent; dynamic updates |
| Tile definitions | STATIC DECODED | `tilemaps/room2e_*` | Semantic roles |
| CHR graphics | STATIC DECODED (ROM-only) | Inline list `$B705`; `chr.room2e` SHA `2d57700daa7dff70…`; 130 ops | Not runtime-compared |
| Palette information | STATIC DECODED | Block `$BD3E`; `palette.room2e_*` | Runtime timing |
| Collision | STATIC DECODED | Aux `$BD92`; 2,911 solid tiles; `collision.room2e` | Mine-cart ride and scripts unobserved |
| Object placement | STATIC DECODED | T13 rec 19 (axe wx264 y144 h6), 49 (dragon egg wx1680 y160 h0), 57 (shamrock wx1850 y120 h23); T02 entries 304–314 (h5×6, h12×4, h8 p25); note record 49 handler 0 | Semantics of two dragon eggs (48 in 0x05 / 49 in 0x2E) unresolved; handler 23/6 act in rooms 0x18/0x11 |
| Scripts | STATIC DECODED + PARTIAL | Stream `$B6C1`: `$99A2` mine-cart trigger, `$8966`, `$F4DB`, 11×`$F4E1`, `$9DDC`, `$B43F` dragon-egg lair effect | `$B43F` not modeled; `$99A2` ride state partially decoded; bonus group `$B43F` shares scratch `$0517-$0528` |
| Exits | STATIC DECODED; NOT OBSERVED | Top `$C859` ≤200→0x7D stub, `$C85C`→0x2D; bottom `$C85F`→0x2F | Stub 0x7D minigame body not decoded |
| Runtime observation | NOT OBSERVED | — | Full room unobserved |

### 5.4 Room 0x2F (room 47)

| Category | Status | Evidence | Remaining uncertainty |
|---|---|---|---|
| Room descriptor | STATIC DECODED | Header `$B77D`; `room_dossiers.json#0x2F` | — |
| Map geometry | STATIC DECODED | Map `$AA2B`; descriptors bank3 `$AADB`; 60×6 blocks; 240×24 tiles; max desc 154 | Descriptor tail extent; dynamic updates |
| Tile definitions | STATIC DECODED | `tilemaps/room2f_*` | Semantic roles |
| CHR graphics | STATIC DECODED (ROM-only) | Inline list `$B7B6`; `chr.room2f` SHA `00f1f56562071baa…`; 147 ops | Not runtime-compared |
| Palette information | STATIC DECODED | Block `$BD68`; `palette.room2f_*` | Runtime timing |
| Collision | STATIC DECODED | Aux `$BD92`; 3,189 solid tiles; `collision.room2f` | Player kinematics/lifts unobserved |
| Object placement | STATIC DECODED | No T13 records; T02 entries 315–319 (h12 p6–8, h0 p55, h0 p56); hidden secrets 7 | Gift/collect objects runtime state unobserved |
| Scripts | STATIC DECODED + PARTIAL | Stream `$B793`: `$B129` bonus entities, `$8966`, `$F4DB`, 4×`$F4E1`, `$9DDC` lift, `$A2F9` decor, `$9D1B` dynamite blast | `$B129` unmodeled; `$9D1B` modeled in draft IR statically; tile update collision impact unverified |
| Exits | STATIC DECODED; NOT OBSERVED | Top `$C862`→0x2E; bottom `$C865`→0x2F self-loop | Self-loop entry positioning/load behavior unobserved |
| Runtime observation | NOT OBSERVED | — | Full room unobserved |

---

## 6. Elevator mechanic analysis

### 6.1 Static architecture (CONFIRMED unless marked)

- **Wrench identity/placement:** Item text record 17 "A SOLID METAL WRENCH" (bank 1 `$8203`); T13 record 2 (fixed `$F5AD`) room 0x11, `world_x=1382`, `screen_y=120`, handler index 31 (`$8C3D+62 = $BACC`), special flag index 0, source tiles `$AA05`. Pickup is the generic T13 slot path: active byte `$05DA` holds 120 until `$F2B0` clears it; queue slot 0 receives `(object_index=4, record=2)`; queue shifts right via `$8AA4-$8AE2` (25-frame timers) into the first free slot; the active item is slot 3 (`$0599` = `queue.b3`). An occupied slot blocks further shifting (confirmed statically and in IR R6).
- **Dispatch:** `$8BC0-$8C2C` runs when `anim_state==$11`, `anim_index==0`, `queue.f2==0`, and `queue.b3 != 0`. It plays SFX 12 (`$F98D`), sets timers `$95-$98=1` and `F2=1`, copies the record pointer `$F8B5` (full record `$1E/$1F`; compact record `$1C/$1D`), spawns a display slot at `$059B+5*queue.a3`, sets `$0721`, reads record byte 6 (`handler index`), doubles it, and jumps through `$8C3D[index]` (`JMP ($0022)`). The 24-frame queue shift caused by the timers removes the active slot 3 item (which receives slot 2 and drops the old slot 3) — consumption applies to every item, including handlers that fail their room/overlap checks (INFERRED from `$8AA4` + confirmed in IR R6; no emulator observation yet).
- **Handler 31 (`$BACC-$BAFB`):** `LDA $93; CMP #$2D; BNE RTS` (room restriction). Sets `$20/$21=$03F9` (trigger_x=1017), `A=$A0` (center_y=160), `Y=$0A` (half_h=10), `X=$18` (half_w=24), `JSR $F84C`; `BCC RTS`. On overlap: `JSR $8C30` (clears slot `$059D+$0721` and compact record byte 3 — display slot/active byte, not inventory), `LDA #1` → `STA $0738,$0739,$073A,$073B`, `LDY #2; JSR $D3F4` with A=1 (score +10). No SFX inside handler. Repeat use: writes 1 again; +10 score each successful use, but record 2 is one-shot (no respawn source).
- **Flags and lift table:** `$0733-$073B` is a 9-byte flag array indexed by `$9DDC` lift-table entry index `Y` (`LDA $0733,Y` at `$9E0F`, `$9E84`, `$9EC3`). Table `$9DA6` (9×6: room, x_lo, x_hi, y_top, y_alt, y_enable): entries 5–8 = room 0x2D (`$00B4`=180, y 63/159, en 0) → `$0738`; room 0x2E (`$0434`=1076, 63/159, 0) → `$0739`; room 0x2F (`$04B4`=1204, 95/167, 0) → `$073A`; room 0x2F (`$0714`=1812, 87/167, 0, selected when `world_x_hi >= 6` at `$9DEF-$9DFF`) → `$073B`.
- **Flag effects in `$9DDC-$9FED`:** when `$03C7` (lift pos_y) is 0 on room first run, `$03C7 = y_top`; if flag==0, branch to y_enable check; if flag!=0 and player `screen_y < $5A`, keep y_top; y_enable==0 for entries 5–8 keeps y_top regardless. During `mode==$80` (idle/off-overlap) with `screen_x_hi==0` and flag!=0: proximity auto-move states (mode 2 when at top and `screen_y > y_alt+$CE`; mode `$FE` when away and `screen_y <= y_top+$1E`). While `mode==0` (armed by overlap), activation requires `flag != 0 && anim_state == $11 && overlap`; then SFX 14, `b5=6`, `D0C8($12)`, `mode = $FF` if not at top else `$01`, `b5=5` when moving up. 1 px/frame; arrival at `y_top`/`y_alt` sets `mode=0`, SFX 18, `b5=0`, `D0C8(0)`; `anim_state==$12` couples player `screen_y = pos_y+2`. Lift state bytes reset on every room change (`$84C2-$84CC`).
- **Control machine draw (`$BAFC-$BB79`):** reads `$0738` (`LDA $0738`); if zero return; if 2 <= `world_x_hi` < 5 draws tiles `$92/$91` at x=`$03E8`=1000 via `$D7BF` with attr `$80/$81`. Presentation-only.
- **Other readers/writers:** direct absolute scan found only these code sites; `$A030` (handler 3) writes `$0733+X` for T13 records with handler 3, but no record with handler 3 has `special_flag_index` 5..8 (record 12 = 2, record 10 = 3, record 11 = 1, record 59 = 0, record 34 = 4), so for `$0738-$073B` handler 31 is the only reachable writer statically. Phase 13A's bank-13 `$8F77` reference is a data false positive (bank 13 CHR data; timeline op `FA45(14)` physical bank 13). `$0738-$073B` are not initialized by any room-change/load routine found; boot values are 0 (`boot/room-entry RAM checks` in Phase 12/13 runtime captures show `$0738-$073B = 0`).
- **Item handler 3 (`$9FF0`) generic elevator key:** reads record byte 9 (special flag index X), indexes lift table entry X (`$9DA0 + 6*(X+1)`), checks current room matches entry room, `$F81A(x=entry.world_x, y=$03C7, 9, 26)`, sets `$0733+X=1`, score +10. Record 12 ("THE KEY FOR GRAND DIZZY'S ELEVATOR", flag index 2) therefore targets lift entry 2 = room 0x0B (x=180), not any mine lift — a static naming/placement observation to verify in a later phase. Record 59 uses the same handler for lift entry 0 (room 0x0F, Phase 12 verified).
- **Related item handlers decoded statically:** 6 axe (`$96AA`: room 0x11, `$F84C` center 870,100 half 16×30 → `$9754` tile updates, `$0728=1`, score +10); 25 dynamite (`$9CF2`: room 0x2F, center 1500,72 half 20×32 → `$0732=1`, score +10; stream `$9D1B` blast sequence, SFX 8 at trigger, tile updates at counter $16); 8 salt, 18 pickaxe, 23 shamrock, 24 cymbals, 13 (room 0x23), 2, 14 etc. are decoded only as far as placement/room/hitbox (`evidence/item_use_handlers.json`); several target rooms outside the mine phase.

### 6.2 State-transition table (evidence-supported only)

| Current state | Trigger | Guard/condition | State changes | Observable effect | Evidence |
|---|---|---|---|---|---|
| Flags `$0738-$073B = 0` (new game/boot) | none (init) | `$0733-$073B` zero-initialised; `$F920-$F92F` fills `$074F-$076E` only | none | Lifts drawn at `y_top`; cannot engage/auto-move | Boot RAM checks (Phase 12/13 captures), `$9DDC` disasm |
| Any room ≠ 0x2D, active item = wrench (record 2) | B dispatch with `anim_state=$11,index=0,f2=0` | handler 31 `CMP #$2D; BNE RTS` | SFX 12; timers=1; F2=1; display slot spawn; handler returns; queue shift consumes item after 24 frames | No flags change; wrench lost | `$8BC0-$8C2C`, `$BACC-$BACC`, `$8AA4-$8AE2` (consumption INFERRED) |
| Room 0x2D, active item = wrench, outside hitbox | B dispatch | `$F84C(1017,160,24,10)` returns carry clear | dispatch side effects only | No flags change; wrench consumed | `$BACC-$BAE4`, `$F84C-$F882` |
| Room 0x2D, active item = wrench, hitbox overlap | B dispatch | `$F84C` overlap true | `$8C30`; `$0738=$0739=$073A=$073B=1`; score +10 | Four mine lifts become enabled; control machine draw enabled when 2≤`world_x_hi`<5; score increase | `$BAE5-$BAFB`, `$D3F4`, `$BAFC` |
| Flags all 1, room 0x2D/0x2E/0x2F lift idle `mode=$80` | Player overlap at lift x with `anim_state=$11` | `flag!=0`, `$F81A(x,pos,9,26)` overlap → `mode=0` (arm) | mode `$80→0` | Lift arms | `$9E59-$9E6A`, `$9E41-$9E45` |
| Armed `mode=0` | Player at lift (`anim_state=$11`) | `flag!=0`, overlap | SFX 14; `b5=6`; `D0C8($12)`; `mode=$FF` (up) or `$01` (down from bottom), `b5=5` if starting up | Lift rides 1 px/frame; player screen_y follows `pos_y+2` while `anim_state=$12` | `$9EC1-$9EF1`, `$9EF4-$9F09` |
| Lift moving | arrival at `y_top` or `y_alt` | new y equals bound | mode=0; if overlap SFX 18, b5=0, `D0C8(0)`; `pos_y` updated | Lift stops at top/bottom | `$9EF4-$9F22` |
| Lift not overlapping | any | mode becomes `$80` | mode `0→$80` | Lift parks; auto-move may trigger if flag set and on-screen | `$9E6D-$9E74`, `$9E77-$9EA2` |
| Any room change | room exit/load | `$84C2-$84CC` | `$03C7=0`, `$03C8=$80`, `$03C9=0`; flags `$0738-$073B` **not** reset (static) | Lift re-initialises from table next visit; flags persist | `start_scene_transition` evidence; static scans found no flag reset |
| Unknown death/reset | death | not located | UNKNOWN | UNKNOWN | No evidence |

### 6.3 Specific unanswered elevator questions

1. Natural pickup of T13 record 2 (wrench) has **not** been observed in emulator evidence; the only natural attempt (`work/full_ref`) diverged at tick 3464 before reaching it.
2. Natural controller activation at (1017,160) and resulting lift motion/SFX/coupling have **not** been observed; static decode is complete, draft IR-only simulation exists but is not evidence.
3. Persistence of `$0738-$073B` across room transitions is statically supported (no reset writers) but **not** runtime-verified in the new rooms; death/game-over reset behavior is **UNKNOWN** (no reset writer located; not observed).
4. Exact effect of `$0738-$073B` when a lift's `y_enable` is 0 has only the activation/proximity gate effect (placement is always `y_top`); whether this is intentional or a table quirk is **UNKNOWN**.
5. Repeat activation: handler 31 is idempotent for flag values (writes 1), but re-acquisition of the wrench is impossible (one T13 record cleared at pickup); whether any other code could set record byte3 nonzero is **UNKNOWN** (none found).
6. Record 12 "Grand Dizzy's elevator key" special flag index 2 maps to lift entry 2 = room 0x0B; whether the text naming is intentional or a ROM data anomaly is **UNKNOWN**.
7. Whether `$9754` deferred tile updates alter collision for axe/dynamite passages: **INFERRED** presentation-only; unverified.

---

## 7. Evidence classification

### CONFIRMED
- Target ROM identity SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`; Aladdin 1993 edition indicators ED-01…ED-06 (`phase-13a/evidence/edition_verification.json`), verified unchanged.
- Room header layout, target header fields, map/descriptor extraction, collision aux tables and `$DF48` solidity rule; tilemaps/collision for all 4 rooms (`room_dossiers.json`, `assets/tilemaps/*`).
- Palette block format and extraction (`palette.room*_bg/_sprites`, `extract_phase13_assets.py`).
- ROM-only CHR timeline validity for the visit path (0 unknown bytes; room15 hash matches Phase 12; new CHR hashes recorded).
- T02 dispatch mechanism, table extents (handler 5=30×5, 9=21×7, 10=28×8, 12=9×3, handler-8 full=26×7), state stride map, `$03D2` 8-bit dispatch index and visited bit mapping (`evidence/t02_handlers.json`).
- Full semantics of handlers 5, 9, 10, 12; existing 0/2/3/6/8 references; item-use jump table entries; handler 31; handler 3; handlers 6/25 room/hitbox/state actions; score helper `$D3F4`; overlap helpers `$F81A/$F84C`; queue shift `$8AA4`.
- Lift table entries 5–8 content and flag mapping; `$9DDC` flag read sites; `$BAFC` reading `$0738`; absence of flag reset writers in scanned code/static paths.
- Room-script stream byte layouts and handler kinds for all four rooms; `$E25D` special stub 0x7D static return targets.
- Hidden-secret bitmap is 32 bytes `$074F-$076E` and distinct from room-visit bitmap `$0712-$0719` (fixed `$F920`, `$F8E6`, `$FC53`).
- Runtime: natural entry into room 0x11 at frame 4126 via `$C76F` exit list (Phase 12 probe and R10 confirm); draft IR matches player state through frame 4161; divergence of R11 at reference tick 3464 (meter 20→25/55/95), tick 3499 (`$AA` 0→1, x frozen at 555), consistent with `$B252` meter +5 overlaps (`JSR $F328`, A=5) and `$F328` meter saturation (`$F348 STA $AA #1`).

### INFERRED
- Item consumption (including invalid/room-restricted uses) follows from `$8BC0` timers + `$8AA4` shift; confirmed in IR, not yet in emulator.
- `$9754` nametable/tile updates do not affect collision map used by `$DF48`.
- Two dragon-egg placements (records 48 and 49) are alternative/equivalent placements of the same item name; `$B43F` checks inventory queue slots for either record; exact drop/leave semantics unresolved.
- Bonus-entity groups `$B252`/`$B129` are deterministic given scratch RAM `$0517-$052E` initial values and `$FC9E` RNG; their exact gameplay effect is meter +5 (0x11) / +8 (0x2F) on overlap with `$03CC==0` and non-negative velocity (partially decoded; not fully verified).
- Lift flags persist across room changes because no reset site was found; session lifetime assumed.

### UNKNOWN
- Whether `$9754` tile updates or room scripts modify collision/passability; death/reset behavior of elevator flags; scratch-RAM initial values of `$0517-$052E` at first room 0x11 visit (shared with unmodeled handlers); exact `$B43F`/`$B129`/`$B252` full state machines; mine-cart stub 0x7D minigame body; OAM cursor contributions of new-room drawing routines (`$B252`, `$A30D`, `$FC2B`→bank8 `$B9FA`, `$F4DB`→`$B8D3`, T02 h5/h9/h10/h12, `$9D1B`); runtime CHR/palette/background/OAM equality for target rooms; natural observations of 0x2D/0x2E/0x2F, wrench pickup/use, lift ride; cymbals conflict; record 48 vs 49 semantics; audit of all T02 state layouts against reference beyond early room-0x11 h0 bytes.

### CONTRADICTED (earlier statements/assumptions)
- **Phase 13A ED-03 claim "`$073B` is read at bank13 `$8F77`"** — contradicted: bank 13 `$8F77` is CHR/data (not executable code; bank 13 has CHR data via `FA45(14)` op and code near `$B31F+`); the direct-scan hit is a data false positive. The actual `$073B` reader is `$9DDC` via `$0733,Y` (and `$0738` additionally read at `$BAFC`).
- **Phase 12 extraction resource `table.t02_handler8_bouncing` (16 entries)** — contradicted as a complete table: handler-8 table `$8D4B-$8E00` has 26 entries (param 25 used by room 0x2E entry 314). The Phase 12 resource remains valid for Room 0x0F's param 1 but is incomplete generally.
- **Phase 12 hidden-secret model (8 availability bytes `$074F-$0756`)** — contradicted as globally complete: `$F920-$F92F` initialises 32 bytes `$074F-$076E`; secret indices in the target rooms map to groups >7 (`$C200[$B445]=22` etc.), requiring 32 bytes.
- **Investigation assumption that the room-0x11 bottom exit to 0x2D is reached under the bridge (x 816–904)** — contradicted by collision geometry/IR analysis: that chamber is enclosed by solid tiles; the accessible bottom drop is the under-hill cave opening at tile ~18–19 into the bottom hole at x≈24–96 (IR bottom exit commit at world_x=81, screen_y≥190). Runtime confirmation of the 0x2D transition still pending.
- **Assumption that the 865-tick planned wrench input was a valid natural scenario** — contradicted by R11: emulator diverged because `$B252` and cursor-driven RNG were not modeled.

---

## 8. Inefficiency and redundancy assessment

1. **Static vs runtime balance:** predominantly static in output volume (S1–S15), but runtime was attempted too early relative to model completeness (R10/R11).
2. **Findings obtained directly from ROM data:** all room infrastructure and layouts, all handler/flag/table decodes, elevator mechanism, T02/script/exit/T13 dossiers, CHR timeline, `$B252` presence and its `$F328` call, `$F9D6` cursor-RNG loop, `$8AA4` queue blocking, `$F920` 32-byte bitmap.
3. **Findings requiring runtime:** room-0x11 entry transition confirmation (also had Phase 12 probe evidence), the exact divergence point and magnitude in a composed input (R11 diagnosis), and the observation that `$B252` overlaps occur at the planned path's trajectory. The latter could have been predicted from geometry + `$B252` rules if modeled first.
4. **Necessary runtime:** one short prefix capture to validate a completed room-0x11 cursor/RNG/script model; later, targeted natural captures for wrench pickup, controller use, lift ride, persistence, death reset. No state injection appears necessary for the core mechanic if the model is completed.
5. **Duplicated knowledge:** R10 re-observed the already-known Phase 12 `probe_room15_right_exit` transition; R6 re-derived queue behavior that `$8AA4` states directly; planner scripts (`plan_mine.py`, `run_mine_plan.py`, `plan_stage2.py`) overlap.
6. **ROM data could answer sooner:** why the wrench wasn't active (static `$8AA4`; 1 minute vs repeated IR trials); room-0x11 hazard/bonus positions and behavior (static tables/code); hidden-secret bitmap size (`$F920-$F92F` already in Phase 13A evidence); accessible bottom-exit geometry (collision map + simple connectivity check, not trial jumps/heuristics).
7. **Repeated probing before understanding structures:** yes — R11 attempted a 5,481-tick gameplay capture before decoding/modeling `$B252`/`$B43F` and OAM cursor/RNG contributions; the first stage-2 search used a heuristic toward an enclosed chamber (≈25k nodes/57.6 s wasted before manual geometry inspection). The full capture cost 17.6 s and 247 artifacts for a scenario known invalid at tick 3464.
8. **Most significant remaining uncertainty:** exact OAM-cursor and RNG-consumption model for the new rooms (ambient `$F9D6→$BEFC` fill loop depends on `$15`; `$FC2B`→bank8 `$B9FA`, `$A30D` decor, `$B252` draws, T02 h5/h9/h10/h12 draws, T13 slot draws alter `$15`), coupled with unmodeled gameplay handlers `$B252/$B129/$B43F` and meter-saturation mode `$AA=1`. Without this, no RNG-dependent object in rooms 0x11/0x2E (bonus groups, bouncing objects, hazards, visited bonuses) can be verified naturally.

**Qualitative efficiency:** the static ROM work was efficient and produced complete dossiers; the runtime/planning track was not efficient because model dependencies were not closed first. Numerical anchors from logs: baseline suite 439 tests (shell capture); extractor runs completed 6 commands in seconds each; CHR probe zero unknown bytes; prefix capture 10.7 s/4,161 frames; full capture 17.6 s/6,380 frames (5,481 ticks); wrench BFS 887 nodes/2.4 s; stage-2 search ~25,000 nodes/57.6 s before redirect; full_ref has 247 files; draft work directory has 325 files.

---

## 9. Revised static-first investigation strategy

> No implementation in this stage. Each activity has objective, inputs, expected output, dependencies, acceptance criteria, and completion evidence.

### Priority A — Static infrastructure (consolidate and extend, using existing tools)

**A1. Consolidate a single ROM map/object extraction module**  
- Objective: one documented, deterministic API/CLI that decodes any room (header, map, descriptors, attributes, collision, palettes, inline CHR list, T02/T13/streams/exits/reachable geometry) without ad-hoc shell snippets.  
- Inputs: target ROM; `src/rom_inspector/room_architecture.py`; `chr_operation_discovery.py`; `chr_ram_scenarios.py`; Phase 7 inventory.  
- Output: consolidated module/CLI + regenerated dossiers for 0x11/0x2D/0x2E/0x2F (reusing existing `evidence/room_dossiers.json` format).  
- Dependencies: none new.  
- Acceptance: same hashes for all extracted assets as current `resource_manifest.json`; no capture input; all four room dossiers reproduce byte-identically.  
- Completion evidence: reproducible CLI command log + hash comparison report.

**A2. Annotate tile/dictionary semantics and collision relationship**  
- Objective: confirm which tiles/descriptor blocks are solid vs decorative, and whether dynamic `$9754` writes feed collision.  
- Inputs: ROM code `$DF48-$E03A`, `$96E5/$9754/$EFB8`, room maps/aux; existing captures.  
- Output: tile-solidity matrix per room (tile ID → solid), list of tile IDs targeted by `$9754` calls in target scripts (axe/dynamite), statement whether collision buffer reads VRAM nametable or separate map RAM.  
- Acceptance: every solid tile in the 4 collision maps traceable to `aux[tile>>3]&mask`; `$9754` target addresses identified and collision path proven or disproven.  
- Evidence: disassembly excerpts + table dumps + scripts.

**A3. Complete static decode of unmodeled room handlers and OAM cursor/RNG budget**  
- Objective: finish static semantics of `$B252`, `$B129`, `$B43F`, `$99A2`, `$9D1B`, `$95DA`, `$A2F9/$A30D`, `$FC2B`→bank8 `$B9FA`, `$F4DB`→bank8 `$B8D3`, `$F9D6`→bank14 `$BEFC`, T02 h5/h9/h10/h12 draw counts, `$B252` draws. Produce a per-frame OAM cursor ledger and RNG call ledger per room (which routine calls `$FC9E` how many times, and how `$15` moves).  
- Inputs: ROM code; Phase 12 engine `oam.cursor`/`$FC9E` models; `work/prefix_ref`/`full_ref` state traces (for later verification only).  
- Output: `oam_rng_budget.json` (per handler: sprites emitted, cursor delta per condition, RNG calls per condition), decoded state machines for `$B252/$B129/$B43F/$99A2`.  
- Dependencies: A1; static disassembly.  
- Acceptance: ledger covers every stream handler + T02 handler + player draw used in target rooms; explains the exact R10 divergence at tick 3100+ and R11 tick 3464/3499 quantitatively (without new runtime runs, using existing capture traces).  
- Evidence: disassembly + ledger + reconciliation against existing trace fields (`$15`, `$0A-$0C`, `$04E5-$04F6`, `$00AA`).

### Priority B — Automatic room reconstruction

**B1. Deterministic renderer/decode verification for all 4 rooms**  
- Objective: confirm existing tools decode and render the rooms from ROM data (tilemap, attributes, palettes, CHR, collision overlay, object placements).  
- Inputs: A1 outputs; `src/game_ir/systems/render.py`; existing assets.  
- Output: deterministic decoded images/maps and an inspection manifest (dimensions, palette, CHR hashes, object coordinate overlays).  
- Dependencies: A1.  
- Acceptance: each room's decode reproducible byte-for-byte; sprite/object coordinates match T13/T02 tables; renders generated without capture bytes.  
- Evidence: manifests + hashes + images.

### Priority C — Static gameplay analysis (complete)

**C1. Elevator mechanism closure**  
- Objective: close remaining static questions in §6.3 (death/reset writers, `$0738-$073B` readers/writers across all banks with indexed/indirect addressing, lift state machine exact timing, record-12 mapping).  
- Inputs: ROM code; existing dossiers.  
- Output: finalized `elevator_state_model.md/json` with complete state table and unanswered list.  
- Acceptance: every flag read/write accounted for; reset behavior proven absent or located; lift transitions fully enumerated with cycle/tick semantics.  
- Evidence: disassembly + data references.

**C2. Item-use handler closure for mine-relevant records**  
- Objective: document handlers 31, 3, 6, 25, 2, 5, 8, 13, 18, 23, 24 and T13 record semantics (2,5,12,19,49,57,58 + 48,61) with consumption/persistence and room restrictions; resolve cymbals conflict if possible statically.  
- Inputs: `$8C3D` table, handler code, T13 table, item text table.  
- Output: finalized `item_use_handlers.json` / record dossier.  
- Acceptance: each handler has guards, state changes, SFX/score, consumption evidence; conflicts preserved if unresolved.  
- Evidence: address-level disassembly.

### Priority D — Targeted runtime verification (smallest necessary set, only after A–C)

**D1. Repeatable natural prefix capture for room 0x11 entry** — objective: verify completed cursor/RNG/script model against emulator at frames 4126–~4400 (short window, no full traverse). Inputs: completed model; natural input from Phase 12 Scenario A + right. Output: capture + state/event comparison with 0 mandatory mismatches or classified list. Acceptance: `$15`, `$0A-$0C`, T02 states, `$B252` meter effects, `$AA` mode match; determinism repeated twice. Evidence: capture dirs + comparison report.  
**D2. Natural wrench pickup** — objective: observe T13 record 2 pickup and inventory/queue behavior naturally. Inputs: D1-validated input extension to x≈1382,y≈120 (verified path from model, avoiding known hazards by design). Output: natural trace of pickup (SFX 12, queue slots, active byte). Acceptance: natural, repeatable, matches static/IR.  
**D3. Natural controller activation** — objective: observe wrench use at control machine (x≈1017,y≈160 in 0x2D), all four flags 0→1, score +10, control-machine draw, lift behavior; then lift ride and room-transition persistence; test repeat use and invalid room use (wrench outside 0x2D). Acceptance: natural input only, ≥3 isolated repeats, no unclassified state mismatches.  
**D4. Optional death/reset observation** — only if naturally reachable; otherwise remains UNKNOWN documented.  
- No injection planned unless D2/D3 blocked by an unreachable natural condition (then document obstacle and run a clearly labeled injected experiment).

### Priority E — Game IR integration (do NOT start now; evidence required first)

Required artifacts before implementation approval: accepted A1–A3 dossiers and OAM/RNG ledgers; C1–C2 finalized models; D1–D3 natural captures; explicit decision on the pre-checkpoint draft (`output/.../phase-13/vertical_slice`, schema/engine/loader edits) — either revert to Phase 13A baseline or formally adopt as draft baseline after review. Any integration must be additive, schema-validated, backward compatible for v0.8–v0.12, and differentially verified with the full required category set.

---

## 10. Explicit unresolved questions

| ID | Question | Current evidence | Why unresolved |
|---|---|---|---|
| Q1 | Exact OAM cursor (`$15`) and RNG consumption per frame in each target room | Static call sites identified; R10/R11 show divergence from tick 3100/3464 | New-room draw routines/presentation shims not fully decoded/counted |
| Q2 | `$B252` (0x11) and `$B129` (0x2F) full state machine and scratch-RAM init | Partial disassembly; R11 confirms `$B252` gameplay effect | Initial `$0517-$052E` values depend on prior game history |
| Q3 | `$B43F` dragon-egg lair effect full behavior | Partial decode; scans queue B slots for records 48/49 | State machine/presentation not fully decoded |
| Q4 | Death/reset effect on `$0738-$073B` | No reset writer found; boot/room-change 0 confirmed | No death observation; full code scan for indirect zeroing not proven |
| Q5 | `$9754` tile updates vs collision map | `$9754/$96E5` decoded as nametable queue; Phase 12 classified presentation-only | Collision path (`$DF48`) buffer relationship not explicitly traced for mine updates |
| Q6 | Two dragon eggs (48 in 0x05, 49 in 0x2E) semantics | Same item text, handler 0, both checked by `$B43F` | No runtime observation; ROM carries two placements |
| Q7 | Cymbals conflict (record 58 placed 0x2D; handler 24 room branch 0x06; guide under-bridge) | Static record/handler decode | Need runtime observation of record 58 use/placement |
| Q8 | Record 12 "Grand Dizzy's elevator key" flag index 2 → lift entry 2 (room 0x0B) vs name | Static handler 3/lift table | Naming/placement anomaly not explained by ROM text alone |
| Q9 | Mine-cart ride stub 0x7D and in-room trigger `$99A2` ride behavior | Static entry/return targets; partial `$99A2` decode | Minigame body not decoded/observed |
| Q10 | Natural observation of 0x2D/0x2E/0x2F, wrench pickup/use, lift motion/persistence | Only draft IR simulation; reference captures diverged | Model incomplete (Q1/Q2) |
| Q11 | Whether `$0738-$073B` flags have any additional reader in non-scanned memory (indirect/table) | Direct scan + indexed `$0733,Y` found; `$BAFC` direct | Full static pointer/indirect analysis not exhaustive |
| Q12 | CHR/palette/background/OAM runtime equality for target rooms | ROM-only reconstructions; no runtime comparison yet | No valid natural capture into 0x2D/0x2E/0x2F |
| Q13 | Status/ownership of pre-checkpoint draft Phase 13 implementation | 4 shared files + draft artifacts exist | Requires user decision (preserve/revert/adopt) |

---

## 11. Recommended next actions

1. **Freeze and decide the pre-checkpoint working tree:** explicitly decide whether the four modified shared infrastructure files (`src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json`, `src/game_ir/runtime/engine.py`, `src/game_ir/loader/__init__.py`) and draft `output/semantic-model-v2/phase-13/` artifacts are (a) preserved as a draft branch pending review, or (b) reverted to the Phase 13A baseline for a clean static-first restart. Note: Game IR v0.12.0 and all historical protected artifacts are already unchanged; the 6 failing historical tests are purely from these draft edits and will resolve on either decision (update tests only if adopted).
2. **Approve and execute Priority A (A1–A3) first**, especially the OAM cursor + RNG ledger and static decode of `$B252/$B129/$B43F/$99A2/$FC2B/$F4DB/$A30D/$A2F9`. Close the model before any new MesenCE run.
3. **Complete Priority C (C1–C2)** static closure (elevator flags/reset/readers; item handlers; record 12 anomaly; dynamic tile updates vs collision).
4. **Validate static model against existing captured traces only** (`work/prefix_ref`, `work/full_ref`) by reconciling `$15`, RNG, `$B252` state, `$AA` mode transitions — no new emulator runs required for this validation.
5. **Then run the minimal Priority D natural experiments**: short prefix (room 0x11 model check) → natural wrench pickup → natural controller activation/lift/persistence → repeats (≥3) → optional death check.
6. **Only after evidence acceptance, revisit Priority E** with additive Game IR design, schema/loader versioning, resource provenance, full differential categories, and quality gates.
7. **Record all static findings in the existing Phase 13 evidence files** on resumption (e.g., append `$B252`/`$B129`/`$B43F` state-machine decodes and OAM/RNG ledger), and replace ad-hoc shell heredocs with persisted, deterministic tools.

---

### Checkpoint verification

- **ROM:** SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` unchanged (verified at creation of this report).
- **Historical Game IR:** `output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` remains `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7` (unchanged). A **new draft** Phase 13 IR exists at `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json` (SHA-256 `ce87d341d74d77efd906b63ed345eaff5bc3b8651a57ce9c63d64b647b35e5f3`), created before this checkpoint and not accepted.
- **Protected artifacts vs Phase 13A baseline (6,333 protected files):** 6,329 unchanged; **4 changed** (disclosed above): `docs/game-ir/game-ir.schema.json`, `src/game_ir/schema/game-ir.schema.json`, `src/game_ir/loader/__init__.py`, `src/game_ir/runtime/engine.py`. All protected Phase 5–12 outputs/docs, `input/`, and Phase 13A deliverables are byte-unchanged.
- **No new implementation introduced during this checkpoint:** only this report file was added.
- **No new runtime experiments performed during this checkpoint:** only inspection of existing artifacts.
- **Status:** investigation paused/stopped pending explicit approval of the revised static-first strategy in §9.
