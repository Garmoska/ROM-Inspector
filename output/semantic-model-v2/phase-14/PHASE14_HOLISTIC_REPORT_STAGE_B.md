# PHASE 14 — GAME IR v0.13 INTEGRATION & DIFFERENTIAL VALIDATION
## Holistic Report — Stages 0, A and B (Design Complete; Implementation Pending Approval)

**Date:** 2026-12-26
**Working directory:** `C:\Leonov\rom-inspector` (ordinary directory; no `.git`; Git not initialized or used)
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes, mapper 71)
**Accepted Game IR:** v0.12.0 — `output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` (`2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`, byte-unchanged)
**Target Game IR:** v0.13.0 — **designed (Revision 2), not implemented; Stage C not started**
**Stage A checkpoint (preserved, unchanged):** `output/semantic-model-v2/phase-14/PHASE14_HOLISTIC_REPORT.md` (`c63781aa62e052fc06f2d23a7201204895d1f532141905c4cdeb0efdbfda0f95`)
**Preflight report (preserved, unchanged):** `output/semantic-model-v2/phase-14/PHASE14_PREFLIGHT_REPORT.md` (`8d5d8b06788cfa73401ba375d69c6dbe8dfbf65ff324dc882a2b366fca2f46c4`)

> **Status disclosure (read first).** This single consolidated holistic report covers **Stage 0 (preflight), Stage A (static completion), and Stage B (Game IR v0.13.0 design, including the Stage B design corrections / Revision 2)**. **Stages C (implementation), D (differential validation), E (determinism/compatibility/regression), and F (final deliverables) have NOT been executed.** No Game IR schema, loader, runtime, test, ROM, Phase 12, Phase 13A, Phase 13 static-first or Phase 13 draft artifact was modified. Stage C requires separate explicit approval from the project owner. Every gate/acceptance item belonging to Stages C–F is reported as `NOT_STARTED` or `PARTIAL`, never as `PASS`. The earlier Stage A interim report remains preserved as an approved checkpoint; this document is the current consolidated holistic view.

---

## 1. Executive summary

**Overall status: Stages 0, A and B complete; the Game IR v0.13.0 design is ready for owner approval; implementation (Stage C) is pending.**

Completed and verified work:

1. **Stage 0 — Preflight and working-state preservation.** ROM identity verified; Phase 13A preservation manifest verified (`08a95266…a1a5`, unmodified); baseline recalculated (7,351 files, 0 missing, 4 pre-existing shared-file differences); starting-state manifest created (`04ddd9ab…4cbd`, 8,572 pre-Phase-14 files, deterministic); full test suite run and saved (443 passed, 6 failed, 0 skipped; every failure classified: 5 shared-file differences, 1 obsolete whitelist, 0 regressions, 0 environment); preflight report produced and approved.
2. **Stage A — Static completion (A1–A4).** All required machine-readable evidence files plus an additional death/reset evidence file, three reports, a deterministic ROM-only builder and a verifier were produced. **50/50** builder checks pass, verifier PASS, outputs byte-identical across two runs.
   - **A1 `$B43F`:** branch-level ledger — 21 branch nodes, 30 stage rows, every draw call site, cursor delta rule, RNG sites (`$B513/$B542/$B549/$B574`, **max 2 calls/frame**), hit geometry/effects, interaction map.
   - **A2 `$D63F`:** full decoder and inventory of **121 descriptors / 431 sub-descriptors / 1,047 sprites**, cursor/clipping/wrap/placement rules, 32 call sites; target-room call sites `$99A2 → descriptor 0x36` (room 0x2E) and `$9D1B → descriptor 0x6A` (room 0x2F).
   - **A3 shared scratch `$0517-$052E`:** proven zeroed at **every room entry** by bank-0 `$8782`; layouts and frame ordering for `$B9FA/$B252/$B129/$B43F`; D1 cross-validation exact; `$B9FA`/`$B252` conflict path explicitly bounded.
   - **A4 death/reset:** statically resolved — in-game death/respawn and game-over/new-game **preserve** `$0738-$073B`; cold reset and NMI soft-reset combo **clear** them via `$EE87`. Runtime status: `STATIC_CONFIRMED; UNVERIFIED`.
3. **Stage B — Game IR v0.13.0 design (Revision 2).** Produced the complete design document `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` plus correction report `design/STAGE_B_CORRECTION_REPORT.md`:
   - every verified Stage A / Phase 13 mechanic mapped to explicit Game IR constructs (target rooms `room_11`, `room_2d`, `room_2e`, `room_2f`, frame order, shared scratch, collision vs PPU updates, T02 handlers, room/global scripts, `$B43F`, `$D63F`, meter/death, lifts/persistence, item-use/queue);
   - every pre-existing draft v0.13 construct reviewed and classified **KEEP / REFINE / SUPERSEDE** (schema 24, loader 5, engine 10, draft IR 7 groups);
   - proposed schema changes, variables, procedures, events, reset profiles, provenance links, backward-compatibility requirements for v0.8–v0.12, validation/test plan, explicit unresolved list;
   - **Revision 2 corrections** after architectural review: single authoritative frame-counter owner (`nmi_tick`) with invariant "During one ordinary gameplay tick, the authoritative gameplay frame counter advances exactly once"; corrected `$DD49` cursor reset as literal `$0x48` (72); exhaustive classification of all 40 item-use dispatch indices 0–39 with corrected 32-entry table boundary.
4. **Preservation:** all 8,572 pre-Phase-14 files remain byte-identical (verified after every stage); ROM unchanged; accepted v0.12.0 IR and all historical evidence/captures unchanged.

**Not started (requires Stage B design approval / Stage C authorisation):** v0.13.0 schema/loader/runtime implementation; Game IR integration; D1–D3 differential validation; D4 natural capture; determinism runs; full compatibility/regression evidence; final artifact manifest; final holistic report (Stage F).

**Current verdict:** **IN PROGRESS — Stages 0, A and B complete; Stage B design Revision 2 awaits owner approval of design content and open decisions D1–D8; Stage C and later stages remain OPEN.**

---

## 2. Working-state preservation and governance

| Item | Result |
|---|---|
| ROM SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` — match, unchanged |
| Phase 13A baseline manifest | `output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json` — SHA-256 `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5` match, unmodified |
| Phase 14 starting-state manifest | `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` — SHA-256 `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd`; 8,572 files; deterministic |
| Pre-Phase-14 files modified by Phase 14 | **0** (verified against starting-state manifest after Stage B corrections: 8,572 checked, 0 changed, 0 missing) |
| Git | Not used; no repository initialized |
| Stage C implementation | **Not started** |

### 2.1 The four pre-existing shared-file differences (preserved, unchanged)

| Path | Baseline SHA-256 (size) | Current SHA-256 (size) |
|---|---|---|
| `src/game_ir/schema/game-ir.schema.json` | `e666b912…f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) |
| `docs/game-ir/game-ir.schema.json` | `e666b912…f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) |
| `src/game_ir/loader/__init__.py` | `6bd89372…37fb8` (39,337) | `a74475d8bf84f2d6ac9608fdffb7c9743486f94f32fa7e9e8bde0ad36b23c21b` (44,846) |
| `src/game_ir/runtime/engine.py` | `8d173047…f7b90d` (98,914) | `61fe84f81a3b9c550674cc3703c73d60348fa9072d0a69cc5028cfc093afb8f1` (120,575) |

These are the **pre-existing, unapproved Phase 13 draft v0.13.0 implementation** (schema `$id` 0.13.0 with draft handler/script kinds; loader accepts `0.13.x` with feature gate; engine implements draft kinds; draft IR at `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json`, `ce87d341d74d77efd906b63ed345eaff5bc3b8651a57ce9c63d64b647b35e5f3`, validates with 0 errors). They remain untouched; Stage B reviewed every draft construct and classified it KEEP/REFINE/SUPERSEDE. No trustworthy copy of pre-draft v0.12-revision schema bytes exists on disk (baseline hashes only), so v0.13.0 must evolve the current schema in Stage C with explicit review.

### 2.2 Test baseline at Stage 0 (saved complete output)

`output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` (`fe20454e…6b91`) — **443 passed, 6 failed, 0 skipped, 0 errors** (78.75 s; Python 3.13.14, pytest 9.1.1).

| Failure | Cause | Classification |
|---|---|---|
| `test_phase11_schema.py::test_v11_schema_copies_identical_and_new_defs_present` | asserts schema `$id == 0.12.0`; draft schema `$id` is 0.13.0 | shared-file difference |
| `test_phase12_schema.py::test_v12_schema_copies_identical_and_new_defs_present` | same `$id` assertion | shared-file difference |
| `test_phase13a_preservation.py::test_baseline_files_unchanged_and_present` | 4 changed files | shared-file difference |
| `test_phase13a_preservation.py::test_protected_artifacts_unchanged` | 4 changed protected files | shared-file difference |
| `test_phase13a_preservation.py::test_game_ir_and_schema_unmodified` | schema hash mismatch | shared-file difference |
| `test_phase13a_preservation.py::test_new_files_are_additive_only` | pre-existing draft/static files + Phase 14 files outside Phase 13A whitelist | obsolete preservation whitelist |

Genuine regressions: 0. Environment failures: 0. No historical test was modified, weakened, skipped or deleted.

---

## 3. Stage A — Static completion results

### 3.1 A1 — `$B43F` branch-level OAM/RNG

- **Routine:** bank 0 `$B43F-$B7E1`; room 0x2E stream order 15 (last); entry skip when `$9D < 5`; all exits `JMP $F4AF`.
- **Branch ledger:** 21 nodes (`B43F-N01..N21`); 30 stages (`$051F` 1..`$1E`, `$1F` transient reset to 1 same frame); tables `$B39E` (30 pointers → 15 palindromic 6-byte nest descriptors), `$B3DA` masks `[1,3,1,3,7,1,7,3]`, `$B3E2` stage `[mode,x_off,y]` table, `$B7E2` reachable motion pairs `(1:FD,02 → −6,+4)`, `(2:FE,02 → −4,+4)`, `(3:FF,03 → −2,+6)`, `(4:00,04 → 0,+8)`.
- **OAM budget:** completion branch (`$0527 != 0`): 3 draw calls (`D7DD`+2×`D85A`), 12 sprites / 48 B nominal, 0 RNG; normal path (`$0527 == 0`): 5 calls (2 egg cluster `D7DD` + 3 nest `D7DD`), 20 sprites / 80 B nominal; +1 falling-egg call when `$0523 != 0` → 24 sprites / 96 B nominal. Per call: 4 sprites/+16 B normal, 2/+8 right-edge partial, 0/0 suppressed (`$15==0` or `>=$EF`, or screen-x high unsupported). Cursor delta is state-dependent and causal (`$15` feeds back into suppression).
- **RNG law:** `$FC9E` sites `$B513` (stage `0D`, 1 call), `$B542` (stage `02`, first call; abort if low bit 1), `$B549` (stage `02`, second call if first low bit 0), `$B574` (stage `1F`, 1 call). **Max 2 calls/frame**; mutually exclusive stages; trigger RNG runs before rendering and changes same-frame draw state/cursor. Non-consuming RNG-state read `$0A & 1` at `$B5BF` for cave `$0520`. Non-cave `($48 & $0520)` gate skips whole trigger block on non-advance frames; cave prefix overwrites `$0520` every frame.
- **Hit/player effects:** geometry dx∈[−20..+11], dy∈[−44..−1], `$1F==0`, `$AA==0`, `$0525==0`; hit sets `$A6=$FF`, `D0C8(5)` (may yield state `$1C`), `$AB=$F0`, `$0525=$0F`, `$03CC=$0F`, `F328(15)` (+15 meter; saturation → `$AA=1`, `$F3=$5F`, `$F5=$64`), then stun tail second `D0C8(5)`, `DEC $0525`→`$0E`, `$D0=$D1=$FF`, `$CF=$1E`. `SFX 4` at `$B56A` on stage `0D`/`02` triggers.
- **Runtime:** D3 room 0x2E frames 7015–7299 (285) all have `$9D ∈ {1,2}` → entry skip exercised; scratch 0 (285/285). Active branches **not** runtime-exercised (`STATIC_ONLY`) → D4 planned for Stage D.

### 3.2 A2 — `$D63F` metasprite routine

- Routine `$D63E-$D7BE`; pointer table `$E383` (121 pointers); gameplay `$16/$17 = $E383`.
- **Inventory:** 121 descriptors, 431 sub-descriptors, 1,047 sprites, max 22 (`0x6B`); 249 inline-compact sub-descriptors (6 2×2), 182 shape-pointer, 71 descriptors with flip bits, 117 with offsets, **0** using bit-2 `$90` attr offset. Sprite histogram: 2:7, 3:6, 4:11, 5:1, 6:21, 7:6, 8:7, 9:23, 10:14, 11:1, 12:9, 14:1, 15:2, 16:2, 17:2, 20:4, 21:2, 22:2.
- **Format/placement:** stream byte 0 = chained sub-descriptor count; flags bits V-flip/H-flip (attr bits 7/6, step −8), has signed x/y offsets, compact tile base `B` (`[B]` 1×1 or `[B..B+3]` 2×2 row-major), else shape pointer (`cols` high nibble/`rows` low nibble + row-major tiles); attr = `flags & 0xC3` (+`$90` if bit 2, unused). First x = `X + x_off`, or `X − x_off − 8` if H-flip; first y analog with V-flip.
- **Cursor/clipping:** `$15 += 4`/sprite; `$15==0` entry emits nothing; wrap `$FC→0` stops emission and leaves `$15=0`; per-sprite x clipping: computed x high byte must be `$00` else sprite omitted **without cursor advance**; no y clipping; `$43` high must be `$FF/$00/$01` else return.
- **Target call sites:** room 0x2E `$99A2` at `$99DD` via `$9B17` → descriptor `0x36` (`$E915`, 4×4=16 sprites, tiles `$B8..$C7`, flags `$02`) at world `(0x0068,0x32)` every frame `$A5!=0x1D`; room 0x2F `$9D1B` at `$9D83` → descriptor `0x6A` (`$EC8A`, 3×3=9 sprites, tiles `$BC..$C4`, offsets −16/−16, flags `$21`) at world `(0x05EA,0x30)` when `$0732∈[2..$15]`. All 32 call sites enumerated.
- **Runtime:** D3 room 0x2E `$A5∈{0,2}` → call each frame; camera `$0160..$0219` → cart screen x `$FE4F..$FF08` → predicted 0 sprites / 0 cursor bytes; `STATIC_ONLY` (not isolated from end-of-frame `$15`).

### 3.3 A3 — Shared scratch `$0517-$052E`

- **Initialization:** bank 0 `$8782` (called from `$84CF` at every room load, including respawn `$81B7 JMP $84CF`) clears `$0517-$052E` (24 bytes) to 0, sets `$B1=$FA`, `$AE=0`; `$84D2-$84D4` sets `$076F=0`. Cold reset also clears. **No cross-room history dependence.** This corrects Phase 13’s claim that room change does not clear the region.
- **Layouts:**
  - `$B9FA` (bank 8; room 0x11 order 2, room 0x2D order 13): 8 × 3 B `[x, y(0=off), speed]`; gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1`; spawn uses 2 RNG calls when `$03C5==0 && $AA==0`; reads `$0C`/`$0A`; gameplay `F328(1)` at high `$03C5`; draws `$D7BF` per active slot.
  - `$B252` (bank 0; room 0x11 order 5): 6 × 4 B `[x_lo, x_hi, y, anim/vel]`; `y==$C8` → 1 RNG retry/entity/frame until bit7=0; reads `$0A`; overlap `F81A`, `F328(5)`; zero-start first step matches D1 frame 4140.
  - `$B129` (bank 0; room 0x2F order 0): 6 × 4 B `[x_lo, x_hi, y, velocity]`; `y==0` → RNG spawn loop; reads `$0C`/`$0A`; overlap `F328(8)`.
  - `$B43F` (bank 0; room 0x2E order 15): uses `$0517-$0528` (18 B); `$0529-$052E` untouched.
- **Room 0x11 `$B9FA`/`$B252` conflict:** `$B9FA` (order 2) before `$B252` (order 5) over the same 24 bytes with incompatible strides. In all captured frames (D1 275, D2 734, D3 1598 + 1291) the `$B9FA` gate evaluates to early-return; `$03C5`-reset condition true in 259/718/1582/1259 frames; scratch matches `$B252` layout; frame 4363 slot 1 = x 490, y 88.
- **Other rooms:** handlers in banks 0, 7, 9, 10, 11, 12 also use the region; target rooms cannot inherit state due to `$8782`.
- **Design recommendation adopted:** 24 explicit room-scoped scratch bytes cleared on room load; `$B9FA/$B252/$B129/$B43F` execute on the shared array in stream order; `$B1` and `$03C5` explicit variables.

### 3.4 A4 — Death/reset survival of `$0738-$073B`

| Path | Trigger | Effect on `$0738-$073B` |
|---|---|---|
| Cold reset | reset vector `$FFFC → $EE20` | **cleared** by `$EE87-$EEA0` RAM clear (pages 0 and 2..7; page 1 skipped; `$07FE/$07FF` saved/restored) |
| Soft-reset combo | NMI `$D4D8`: `$0D == $F0` → `JMP $EE20` | **cleared** via cold-reset path |
| In-game death/respawn | `$AA` 1..`$7F` → `$80` → `$8162`: restore checkpoint `$03BF-$03C1`, `$F3=0`, `D365 DEC $94`, `$80F8` clears player state, `JMP $84CF` | **preserved** (no write/clear; `$84CF→$8782` clears scratch only; respawn skips `$84C2-$84CC` lift-state reset) |
| Game over → title/new game | `$94` underflows to `$FF`; `$EFC1 → $EEC0` → title/menu → `$8001` new-game init → `$8444` | **preserved** statically (no RAM clear on `$EEC0`; `$8001` init excludes `$0738-$073B`) |
| Room change | `$8444 → $84C2-$84CC` (only `$03C7/$03C8/$03C9`, `$00FB/$00FC`) | **preserved** |

Write scan: only handler 31 (`$BAEA-$BAF3`) and indexed handler 3 `STA $0733,X` (`$A030`, no record targets 5–8) write the window. Status: **STATIC_CONFIRMED; runtime UNVERIFIED**.

### 3.5 Phase 13 corrections recorded during Stage A

1. `$0517-$052E` **is** cleared at every room entry by `$8782`.
2. `$B43F` RNG max is **2/frame** (not 0..4); non-cave `($48 & $0520)` gating skips trigger block; cave render overwrites `$0520`; hit-frame `D0C8(5)` called twice.
3. `$FC11` runs once per frame: even `$48` before T02/scripts (`$EF85`), odd `$48` after scripts (`$EFBE`) — not odd-only.
4. Cold/new-game RAM clear skips **page 1**; pages 0 and 2–7 cleared.
5. `$D63F` compact tiles use consecutive base tiles (`[B..B+3]` for 2×2); `$90` attr offset unused by all 121 descriptors.
6. Death/reset `$0738-$073B` survival resolved statically (was UNKNOWN).

---

## 4. Stage B — Game IR v0.13.0 design (Revision 2)

**Deliverables:** `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` (`e92927c1…42d`, 177,439 bytes) and `design/STAGE_B_CORRECTION_REPORT.md` (`0074faae…7e3`, 12,324 bytes). Design only; no implementation.

### 4.1 Scope and architecture

v0.13.0 is an additive evolution of accepted v0.12.0 adding the four target mine rooms (`room_11` room_id 17, `room_2d` 45, `room_2e` 46, `room_2f` 47), exact frame execution order, shared scratch, collision vs PPU separation, `$B43F`, `$D63F`, meter/death, lifts/persistence, item-use/queue, and all required T02/room-script handler kinds, variables, resources, procedures, events, reset profiles and provenance. Architecture: declarative handler `kind` + typed sub-config executed by generic runtime instructions; new generic low-level instructions for reusable primitives; top-level optional `reset_profiles`; no host callbacks; no ROM/emulator at runtime; deterministic fixed 60 Hz tick.

### 4.2 Review of pre-existing draft v0.13 constructs

Every draft construct reviewed against Phase 13 static-first and Stage A evidence:

| Group | Constructs | KEEP | REFINE | SUPERSEDE / mixed |
|---|---:|---:|---:|---|
| Schema (`patch_schema_13.py`; S1–S24) | 24 | 9 | 12 | 3 |
| Loader (L1–L5) | 5 | 2 (L1, L4 KEEP+EXTEND) | 2 | 1 ADD (L5) |
| Engine (E1–E10) | 10 | 5 (E4, E5, E6, E8, E10) | 4 (E1, E2, E7, E9) | 1 REFINE/SUPERSEDE (E3) |
| Draft IR content (I1–I7) | 7 | 3 KEEP / KEEP-with-corrections | 4 | — |

Notable decisions:
- **SUPERSEDE:** draft `bank8_presentation` no-op for `$B9FA` → explicit `bank8_scratch_particles` (shared-scratch/RNG/cursor handler); draft `presentation_only` for `$BAFC` → `control_machine_draw` (cursor-coupled); draft `unmodeled_script_handler` for `$B252`/`$B129`/`$B43F` → explicit handler kinds.
- **REFINE:** draft T02 kinds h5/h9/h10/h12 (add cursor accounting, correct visibility/draw conditions, verify against ROM); item-use dispatch becomes handler-index-driven (`$8C3D`, 32-entry table); room-script kinds add cursor/draw/`$9754`/`$D63F` fields; `hidden_secrets_tick` popup increment moved to new `fc11_tick`.
- **KEEP:** schema `$id` bump; `region_decor_b1`; `oam_priority_pass_alt`; `decor_animation`; `ambient_bank14_effect_befc`; `ambient_bee1` gates; `t02_handlers_tick` score/last_sfx fields; `_room_script_ambient_bee1`; `_room_script_vertical_lift`; `_op_t02_init_handlers` pointer semantics; `nmi_tick` literal `oam.cursor = 72` (E8 corrected to KEEP in Revision 2 — `$DD49: LDX #$48; STX $15` is immediate 0x48, not RAM `$48`).

### 4.3 Frame execution order and invariant (ROM re-verified)

Normative order (fixed bank `$EF76-$EFED`, NMI `$D427-$D4E9`, `$DD49`, `$F209`, `$FC11`, `$865F`, `$8650`, `$874F`, `$F482`, `$8C7D→$EFB8`, `$8AA4`, `$976C`, `$CFC6`):

1. **NMI** (`step 0`): PPU/OAM DMA; `$F209` pause handling; if `$8E==0`: `INC $48`; periodic `$03D4/$03CD`; `JSR $DD49` (`$15 = 0x48` literal, OAM fill); `JSR $F374` meter tick; `$FF97`; audio `$FC90`; soft-reset combo check. If `$8E!=0`: skip `INC $48`, `$DD49`, `$F374`.
2. Main loop top (`$EF50-$EF73`): clear flags; wait NMI; if `$8E!=0` non-target script path.
3. `$C9C4` scroll streamer (`scroll_follow`).
4. `$F515` render prep (presentation).
5. `$8130` player update/draw (death axis, input, movement/collision, lift, animation, `sync_screen`, landing stun, player OAM, exit-list check).
6. **Even `$48`**: `$FC11` pre-T02 celebration.
7. `$0590` gate → bank 13 `$B31F` hidden-secret scan/draw.
8. `$865F` camera left-edge compute (bank 0) — **correction to Stage A wording: this is camera sync, not T02 init**.
9. Bank 1 `$8650` T02 frame dispatch in table order (`$D5/$D6=$04E5/$04` state pointer).
10. `$874F` global RNG/ambient decor.
11. `$F482` room-script stream in stream order.
12. **Odd `$48`**: `$FC11` post-script celebration.
13. Game-over check (`$94 == $FF` → `$EEC0`).
14. `$8AA4` inventory queue timers + item-use entry.
15. `$976C` dynamic tile queue consumer (**presentation only; no collision effect**).
16. `$EFD0-$EFE7` select-menu start check (unmodeled out of scope).
17. `$CFC6` vblank wait (static conditional `$0590=$98` declared `STATIC_ONLY`, not bound in fixture).
18. `$EFED` wait next NMI.

**T02 init** `$868F` runs only during room load (`$F89B` call site), not per frame.

**Frame-counter invariant (§3.1.1):** `nmi_tick` is the **sole owner** of `frame`; exact increment point is its first gated action:
`if system.script_mode_8e == 0 and scene.loading == 0 and loader.exit_resume == 0: frame += 1`.
Top-level `tick` contains **zero** writes to `frame`. Parity `frame & 1 == $48 & 1`; consumed by step 6/12 `$FC11`, T02 h5/h8/h9 masks, `$874F` (`frame & 0x3F`), `$B43F` (`$48 & $0520`, `$48 & 2`, `$48 & 3`), `$BEFC` (`frame & 3`), `$B8ED` attr shift. Loading/exit-resume/NMI-skip/`$8E!=0` ticks do not advance; capture anchors D1 4127–4140 & D3 7016–7030 frozen, resume D1 4141 / D3 7031. `$FC11` runs once per tick when `$8E==0`: even pre-T02 (cursor visible to T02/`$874F`/scripts/`$BEFC` RNG), odd post-script (cursor visible only to post-script steps and end-of-frame OAM); popup `$076F` increments once/frame, wraps at `$96` with no draw, no RNG calls.

**OAM cursor:** reset to literal `0x48` (72) by `$DD49` when `$8E==0`; draw-helper cursor table for `$D7BF` (+4), `$D7DD/$D85A` (16/8/0), `$D8D8/$D931`, `$D63F`, `$B9D8`, `$BEFC` (0, direct OAM, RNG loop), `$B9FA`, `$BAFC`, `$B43F`, `$9DDC`, player draw. Cursor-coupled RNG law: `$F9D6→$BEFC` / `$F9DE→$BEE1`: 0 if cursor 0 else `(256 − cursor_at_handler)/4`.

### 4.4 Shared scratch model

- 24 explicit variables `scratch.0517`…`scratch.052E` (u8, init 0, RAM mapped; non-ephemeral) — the single shared array; no per-handler private copies. Clear via new `room_entry_init` in `scene_load_step`: 24 bytes ← 0, `script.decor_state_b1` (`$B1`) ← `0xFA`, `player.submode` (`$AE`) ← 0, `secret.popup` (`$076F`) ← 0; companion `script.flag_03c5` (`$03C5`).
- Handler layouts/order: `$B9FA` 8×3 B, `$B252` 6×4 B, `$B129` 6×4 B, `$B43F` `$0517-$0528`; room stream order tables for 0x11/0x2D/0x2E/0x2F; `$B9FA` before `$B252` in room 0x11, both on the same array; conflict path statically modelled, runtime-unverified.

### 4.5 Collision vs PPU/nametable updates

- Collision formula `solid = aux[tile >> 3] & (0x80 >> (tile & 7))` (`$DFE0-$E03A`), `$C200` group table, `$E03B` mask table, aux from header bytes 10–11; collision retained via existing `collision_pixel` + per-room collision map resources, with optional provenance metadata on `tilemap_resource` (`collision_rule`, formula, table refs).
- `$9754` / `$976C` dynamic tile updates: queue to `$0100` PPU staging; **no collision state change** (proven statically). Modelled by new presentation-only `ppu_tile_update_enqueue` / `ppu_tile_queue_tick` instructions with ephemeral count vars; target call sites axe handler 6 (`$96CC`, `$96D5`) and dynamite `$9D1B` (`$9D65`, `$9D6E`).

### 4.6 Mechanics mapped to IR constructs

- **T02 handlers (target rooms):** h0 `oscillating_meter_object`, h2/h3 `overlap_toggle_object`, h5 refined `oscillating_bonus_object`, h6 `moving_meter_platform` + init, h8 `bouncing_meter_object` + init, h9 refined `wandering_hazard_object`, h10 refined `horizontal_moving_platform`, h12 refined `visited_bonus_pickup`; per-room entries 71–78 (0x11), 40–47 (0x2D), 48–58 (0x2E), 59–63 (0x2F); canonical state cells `t02.state_04E5..04F6`; init-pass pointer quirks (h6 writes `$04E5`/`$04E9` in room 0x11; h8 writes `$04E5` in 0x2E while frame state is `$04F1-$04F5`).
- **Room scripts/global handlers:** `$95DA` bridge (cursor added), `$87A5/$87C7` decor, `$FC2B→$B9FA` shared-scratch particles, `$A30D/$A2F9` decor presentation, `$8966` T13 scan, `$B252`/`$B129` explicit bonus groups, `$BEFC` ambient RNG loop, `$BAFC` control machine draw (cursor), `$B8D3` OAM pass, `$87E4` meter bonuses, `$9DDC` lift, `$99A2` cart (adds `$D63F` descriptor 0x36 + `$AC/$AD` clear), `$9D1B` dynamite (adds D7DD/D63F + two `$9754` at state `$16`), `$B43F` dragon-egg lair.
- **`$B43F`:** full N01–N21 ledger, 30-stage table, RNG sites max 2/frame, cursor formula, cave/non-cave gating, hit effects, new `dragon_egg_lair_effect` kind + tables; runtime `STATIC_ONLY` (D3 exercises N01 skip only).
- **`$D63F`:** new `metasprite_descriptors` resource (121 descriptors/431 sub-descriptors/1,047 sprites from ROM, provenance) + new `metasprite_draw` instruction with cursor/wrap/entry-zero/x-clipping rules; target callers `$99A2`/`$9D1B`.
- **Meter/death:** `$F328` exact signed/saturation semantics; `$D0C8` forced state 6/8 under `$AA!=0`; `$8130` `$AA` increment; `$8162` respawn sequence (checkpoint restore, `$F3=0`, `DEC $94`, `$80F8` reset, room reload preserving lift state); `$94==$FF` game over; variables `player.life_count` (`$94`, init 2 with conditional-3 note), `progress.retry_counter_03d9`, `system.dialog_mode_9a`; new `death_respawn_tick` + `respawn_reload`.
- **Lifts/persistence:** entries 5–8 `$9DA6` (`0x2D` x=180 63/159; `0x2E` x=1076 63/159; `0x2F` x=1204 95/167 and x=1812 87/167; selection by `world_x_hi>=6`); state `$03C7/$03C8/$03C9`; flags `$0738-$073B`; P1–P5 matrix; `reset_profiles` records (`runtime_verified:false` for P3/P4).
- **Item-use/queue:** dispatch `$8BC0-$8C2C`, preconditions, display slot offset `5×$0595` (`$0721`), timers `$95-$98=1`/`$F2=1`, consumption via `$8AA4` shift at 25 (`~24` frames, regardless of success/failure), `$8C30` handler-specific; exhaustive 40-index classification (§4.8).

### 4.7 Schema / variables / procedures / events / provenance summary

- **New ops:** `room_entry_init`, `camera_sync`, `fc11_tick`, `metasprite_draw`, `ppu_tile_update_enqueue`, `ppu_tile_queue_tick`, `vblank_wait_tick`, `death_respawn_tick`; extended `item_use_attempt`, `t02_handlers_tick`, `room_scripts_tick`, `t02_init_handler`, `item_use_rule`, `tilemap_resource`, `variable`, `scene.load`; new `reset_profile`, `metasprite_descriptors_resource`, `item_use_handler_table`; new handler kinds (`control_machine_draw`, `bank8_scratch_particles`, `bonus_entity_group_room11`, `bonus_entity_group_room2f`, `dragon_egg_lair_effect`); extension gate `extensions.phase14` recommended for 0.13.x (draft `phase13` optional lineage).
- **New variables:** 24 `scratch.*` cells; `script.flag_03c5`; `player.life_count`; `system.script_mode_8e`; `system.dialog_mode_9a`; `secret.cooldown`, `secret.popup_tile/x/y/step/value`; `progress.retry_counter_03d9`; `queue.display_slot_offset`; canonical `t02.state_04E5..04F6`; ephemeral PPU queue vars; `tmp.*` as needed.
- **Procedures:** `nmi_tick` (sole frame owner), top-level `tick`, `player_update`, `scene_load_step`, `request_animation_state`, `hidden_secrets`, `inventory_and_use`, `respawn_reload`.
- **Events:** `player.mode_changed`, `player.respawn`, `game.over`, `scene.room_entry_init`, `b43f.*`, `oam.fc11_draw`, `oam.metasprite_draw`, `ppu.tile_update_enqueued/consumed`, `item.dispatch/handler_result/display_slot_cleared/unmodeled_handler`; existing events retained.
- **Provenance:** every new record/variable/instruction carries evidence refs (`disasm:`, `evidence:phase14/...`, `evidence:phase13-static/...`, `capture:D1@frame`, `rom:sha256`); `provenance.phase14_evidence_index`, `runtime_verification_summary`, `reset_profiles`.

### 4.8 Stage B Revision 2 corrections (architectural review)

1. **Frame counter:** `nmi_tick` sole owner; redundant top-level `frame += 1` removed; invariant added (§3.1.1); parity/`$FC11`/ambient/RNG/OAM/T02/script/loading/resume/reset interactions verified; all references corrected.
2. **`$DD49` cursor reset:** corrected to literal `0x48` (72) (`LDX #$48; STX $15`); E8 reclassified REFINE → KEEP; all `oam.cursor = frame` text removed.
3. **Item-use exhaustive classification (indices 0–39):**
   - Table-bound correction: `$8C3D` jump table has **32 entries** (`$8C3D-$8C7C`); `$8C7D` is `JMP $EFB8` code and `$8C80` handler 1; Phase 13 “40 entries” over-read corrected; all 64 T13 records byte 6 ∈ [0,31].
   - **Classification totals:** **DECODED 30** (indices 1, 2, 3, 5–31), **ALIAS 0**, **STUB 2** (0 `$8C2F RTS`; 4 `$A1FC` effective no-op via dispatch guard `$95=1`), **UNUSED 8** (32–39, not table entries), **UNRESOLVED 0**; total 40; each index appears exactly once.
   - Runtime status: handler 1 (door/transition) and 31 (wrench) `CAPTURE_CONFIRMED` (D1/D2/D3 1302/1499; D2 4844; D3 6162–6187); handler 4 no-op capture-consistent (D3 4844–4968 record 7 rope); remaining decoded handlers static-only (`Not confirmed`); 32–39 not applicable.
   - T13 handler-byte source corrected to `$F599 + 10r + 6`; `item_use_handler_table.entry_count` 32; no `undecoded_handler` entry used for any index.
4. **Whole-document consistency verification:** 40 unique item rows; totals reconcile; cross-references resolve; line-level typo fixes; no `STATIC_ONLY` promoted to runtime-confirmed; new `U25` records the load-time `$48`-freeze mechanism as capture-aligned `INFERENCE`.

### 4.9 Backward compatibility requirements (v0.8–v0.12)

- Schema accepts v0.8.x–v0.13.x; no required field added to existing defs; no enum token removed; `additionalProperties:false` preserved; both schema copies must remain byte-identical.
- Loader: accepts `0.8.`–`0.13.`; historical feature gates unchanged for 0.11/0.12; v0.13 gate only for `0.13.x`.
- Runtime: v0.8–v0.12 documents execute byte-identically; new branches only via new fields/kinds; legacy `t02_init_handlers`/`item_use_attempt` paths retained; `nmi_tick` literal 72 and frame ownership are document data.
- Accepted artifacts untouched; historical test policy separate (§4.10).

### 4.10 Historical-test policy (separate recommendation; NOT applied)

Six pre-existing failures (5 shared-file differences, 1 obsolete whitelist). Options: **A** leave historical tests byte-identical (add Phase 14 tests); **B** generation-aware update (registry/approved-version allowlist/transition lineage per preflight §8.3); **C (recommended)** hybrid — historical files untouched in Stage C; new Phase 14 tests encode generation registry + approved-version allowlist + transition lineage; ask again before editing the two schema-`$id` tests. **Open decision D1.**

### 4.11 Validation/test plan (Stages C–F)

- **Schema/static:** v0.13 fixture validates; schema copies identical; strictness tests; collision formula reproduction vs Phase 13 static hashes; `$9754`/`$976C` no-collision invariant; `$B43F` tables/invariants vs ledger; `$D63F` descriptor round-trip vs inventory; scratch init/layouts; persistence profiles; item-use table boundary + 40-index classification + one `frame`-write instruction in `nmi_tick`; builder determinism.
- **Engine unit tests:** T02 new kinds/init bindings; room-script kinds incl. D63F/cursor/`$9754`; `$B43F` N01–N21; `$D63F` draw cases; shared scratch aliasing; meter/death; lifts; item-use per-handler + queue; reset profiles; frame-counter parity/increment tests.
- **Stage D differential:** D1 checkpoints 4126/4328/4363/4398/4400 + key/parity/frame anchors; D2 pickup 4844 + prefix; D3 controller/lift/0x2E/persistence + item/frame anchors; D4 new natural capture room 0x2E to `$9D>=5` (≥2 repeats) for `$B43F` active branches and on-screen `$D63F` (optional death capture). Mismatch classification mandatory.
- **Stage E:** 3× isolated determinism; full suite counts; v0.8–v0.12 compatibility; preservation against starting-state manifest except approved transition list.
- **Stage F:** final deliverables (`SCHEMA_CHANGELOG.md`, `differential_results.json`, `determinism_report.json`, `compatibility_report.json`, `preservation_report.json`, `quality_gates.json`, `artifact_manifest.json`, traces, final holistic report).

---

## 5. Unresolved decisions and unresolved/runtime-unverified items

### 5.1 Open design decisions requiring owner approval before Stage C (§17)

| # | Decision | Recommended option | Alternatives |
|---:|---|---|---|
| D1 | Historical-test policy | **C hybrid** | B generation-aware update; A leave red |
| D2 | v0.13 extension gate | **Require `extensions.phase14` for 0.13.x; `phase13` optional lineage** | keep draft `phase13` requirement |
| D3 | T02 canonical state variables | **Canonical `t02.state_04E5..04F6` in v0.13 document** | keep v0.12 per-room names for `$04E5-$04F3` + add `$04F4-$04F6` |
| D4 | Item-use dispatch model | **Record→handler table with 30 decoded + 2 stub/no-op; 8 out-of-table unused; no `undecoded_handler`** | draft room/record rule matching |
| D5 | Item handler representation | **Separate resource/extension handler descriptors** | extend `item_use_rule` oneOf with §7.2 variants |
| D6 | `$9A`/`$8E` gates in procedures | **Model as explicit gated variables (init 0)** | omit from v0.13 |
| D7 | `$FC11` draw law timing | **Decode `$B8ED-$BA31` fully in Stage C, exact cursor count** | popup increment only first, static constant pending decode |
| D8 | Reset-profile placement | **Top-level optional `reset_profiles` array** | inside `extensions.phase14` |

### 5.2 Unresolved / runtime-unverified behaviour (design §16, U1–U25)

- **Static-only behaviour requiring Stage D D4 capture for runtime claims:** `$B43F` active animation branches (U1); `$D63F` on-screen metasprite/cursor contribution (U2); `$B9FA` gate-continues cross-writer corruption path in room 0x11 (U3); full branch-level semantics of `$B252/$B129/$B9FA` beyond Phase 13 summaries (U4); death/respawn path details incl. `$81F5` and game-over/title audit (U5); `$0738-$073B` death/game-over runtime survival (U11).
- **Static-only / inference:** soft-reset combo mapping (U6); `$FC11→$B8ED` exact celebration sprite/cursor law (U7); `$CFC6 $0590=$98` conditional write (U8); new T02 kind h5/h9/h10 refinements (U9); presentation handlers `$87A5/$87C7/$A30D/$A2F9/$B8D3/$BAFC` (U10); record 61 acquisition outside modeled rooms (U12); `$9754` absolute PPU addresses (U15); `$9A`/`$8E`/`$8D`/`$8F` details (U16); `$8001` conditional life init & zero-list transcription (U17); `$0746/$0731/$073C/$F8/$C0-$C6` animation-slot variables (U24); load-time `$48`-freeze mechanism (U25).
- **Unresolved (explicitly out of scope/non-blocking):** cymbals record 58 placement conflict (U13); SFX 3 during lift ride (U14); item-use animation-frame presentation consumers (U18); T02 handlers 1/4/7/11/13 outside target rooms (U19); room 0x2E stub 0x7D / room 0x11 exit 0x12 (U20); select-menu `$F056`/`$E129` path (U21); metasprite visual meaning (U22); `$03D4/$03CD` periodic NMI update/`$FF97`/PPU pipeline (U23).

---

## 6. Quality gate matrix (through Stage B)

Machine-readable statuses from Stage A are unchanged (design does not implement gates); Stage B planning/traceability recorded.

| Gate | Status | Explanation |
|---|---|---|
| QG-01 Starting-state manifest verified | **PASS** | 8,572 files; deterministic (`04ddd9ab…4cbd`); re-verified after Stage B corrections: 0 changed, 0 missing |
| QG-02 Shared-file differences documented/preserved | **PASS** | Four files unchanged; roles documented |
| QG-03 Historical test failures classified | **PASS** | 5 shared-file, 1 whitelist, 0 regressions/environment |
| QG-04 ROM identity unchanged | **PASS** | `6bc07e1f…4aa05` verified |
| QG-05 `$B43F` accounting complete/bounded | **PASS** | 21 nodes/30 stages/14 checks; active branches `STATIC_ONLY` |
| QG-06 `$D63F` accounting complete | **PASS** | 121/431/1047 + cursor/clipping; 6 checks |
| QG-07 Shared scratch understood | **PASS** | `$8782` room-entry clear; layouts/orders; 19 checks; D1 cross-check |
| QG-08 v0.13 schema valid | **NOT_STARTED** | Design complete (Revision 2); implementation pending Stage C |
| QG-09 Schema copies identical | **PARTIAL** | Current draft copies identical; Phase 14 schema pending |
| QG-10 Collision integrated | **NOT_STARTED** | Design mapped (§4.5); implementation pending |
| QG-11 Dynamic tile vs collision separated | **NOT_STARTED** | Design mapped (§4.5); implementation pending |
| QG-12 T02 handlers integrated | **NOT_STARTED** | Design mapped (§4.6); implementation pending |
| QG-13 Room scripts/global handlers integrated | **NOT_STARTED** | Design mapped (§4.6); implementation pending |
| QG-14 OAM/RNG execution order reproduced | **NOT_STARTED** | Design complete incl. frame invariant; implementation pending |
| QG-15 Bonus meter and `$AA` behavior reproduced | **NOT_STARTED** | Design mapped; implementation pending |
| QG-16 Mine elevator state machine reproduced | **NOT_STARTED** | Design mapped; implementation pending |
| QG-17 Item-use dispatch/queue reproduced | **NOT_STARTED** | Design includes exhaustive classification; implementation pending |
| QG-18 Persistence represented | **NOT_STARTED** | Design includes `reset_profiles`; implementation pending |
| QG-19 D1 differential validation | **NOT_STARTED** | Stage D pending |
| QG-20 D2 differential validation | **NOT_STARTED** | Stage D pending |
| QG-21 D3 differential validation | **NOT_STARTED** | Stage D pending |
| QG-22 OAM/RNG branch validation | **PARTIAL** | Static complete; D3 skip branch captured; D4 pending |
| QG-23 Determinism | **PARTIAL** | Stage 0/A artifacts and Stage B documents deterministic; runtime runs pending |
| QG-24 v0.8–v0.12 compatibility | **PASS** | Fixtures unchanged; historical tests pass on current shared files |
| QG-25 Historical regression tests passed/explained | **PASS** | 443 passed; 6 failures classified |
| QG-26 Protected artifacts preserved | **PASS** | 8,572/8,572 byte-identical; ROM unchanged |
| QG-27 Artifact manifest complete | **PARTIAL** | Current inventory in §8; final manifest pending Stage F |

**Tally:** 12 PASS, 5 PARTIAL, 10 NOT_STARTED. No NOT_STARTED/PARTIAL gate is claimed complete.

---

## 7. Acceptance criteria matrix (through Stage B)

| # | Criterion | Status | Explanation |
|---|---|---|---|
| 1 | Game IR v0.13.0 schema-valid and independently executable | **NOT_MET** | Design complete; Stage C not started |
| 2 | Integrated mechanics grounded in ROM evidence | **PARTIAL** | Stage A evidence + Stage B design complete; integration pending |
| 3 | D1/D2/D3 reproduce mandatory state/events | **NOT_MET** | Stage D not started |
| 4 | OAM-dependent RNG causal model | **PARTIAL** | Static laws and frame/cursor design complete; IR implementation pending |
| 5 | Mine elevator/item-use deterministic in IR | **NOT_MET** | Stage C/D pending |
| 6 | 3× isolated scenario executions identical | **NOT_MET** | Stage E pending |
| 7 | v0.8–v0.12 fixtures remain compatible | **MET** | Unchanged; historical tests pass |
| 8 | No protected historical artifact silently modified | **MET** | 8,572/8,572 byte-identical; ROM identical |
| 9 | Remaining unknowns explicit and traceable | **MET** | Design §16 U1–U25, §17 D1–D8 |
| 10 | Final report supports independent reproduction | **PARTIAL** | Stages 0/A/B reproducible; final report pending Stage F |

---

## 8. Phase 14 artifact inventory and SHA-256 hashes

### 8.1 Phase 14 artifacts (all new; pre-existing files untouched)

| Path | Bytes | SHA-256 |
|---|---:|---|
| `output/semantic-model-v2/phase-14/PHASE14_PREFLIGHT_REPORT.md` | 28,005 | `8d5d8b06788cfa73401ba375d69c6dbe8dfbf65ff324dc882a2b366fca2f46c4` |
| `output/semantic-model-v2/phase-14/PHASE14_HOLISTIC_REPORT.md` (Stage A interim, preserved) | 41,728 | `c63781aa62e052fc06f2d23a7201204895d1f532141905c4cdeb0efdbfda0f95` |
| `output/semantic-model-v2/phase-14/PHASE14_HOLISTIC_REPORT_STAGE_B.md` (this report) | — | — (not self-hashed) |
| `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` (Revision 2) | 177,439 | `e92927c1a43446823dc490a60558d8609f29946c2f9c6200b3f669019166642d` |
| `output/semantic-model-v2/phase-14/design/STAGE_B_CORRECTION_REPORT.md` | 12,324 | `0074faaedcf25c4eee51f4b91a4bd1ffdf5e9510899c5ea3b24d27dadf64a7e3` |
| `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` | 2,672,031 | `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd` |
| `output/semantic-model-v2/phase-14/evidence/build_starting_state.py` | 16,187 | `f1231acba26cde10f499219916897e4c5fea545873df6a75315bface6362c273` |
| `output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` | 49,431 | `fe20454ee1c07360ceee688cc62b9cd8a5e8833d101ff3ee7e81e9ee2aed6b91` |
| `output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json` | 87,337 | `f8d4153a90f819ee7c80f4ff6db0a8b217863d7c14b818459c632ce32e014fc0` |
| `output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json` | 530,685 | `267d1a1920d2ca875a33d288adb96593042d198f126379b8cd27fdb07cf9f704` |
| `output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json` | 39,866 | `1d58bcdc49107c1f3f48f8f841b2806f77a59a7211de5f402aaeda1abff91ace` |
| `output/semantic-model-v2/phase-14/evidence/death_reset_analysis.json` | 11,948 | `6ef788e05a4075ba70bd72961d56a006d862fccae07c300b21878b54378e769f` |
| `output/semantic-model-v2/phase-14/reports/B43F_OAM_RNG_ANALYSIS.md` | 21,560 | `6e53e57b63ed64d05a07ec07d89b474b1d158dfd7818dae0ec413d7e8ad3994c` |
| `output/semantic-model-v2/phase-14/reports/METASPRITE_ANALYSIS.md` | 11,467 | `f005c0155794eb60c31924488ae4bc49406b55f6e06dda6602f19865e520adc8` |
| `output/semantic-model-v2/phase-14/reports/STATIC_COMPLETION_REPORT.md` | 17,470 | `124722c5216e072ff3edbf3f565535107abd1e24f51defeb388cffb54b791c74` |
| `tools/game_ir/build_phase14_static_completion.py` | 76,660 | `a3cfc0cb6cbb479db392d324f7fca49b717d669364745ce2a135815a44b829b3` |
| `tools/game_ir/verify_phase14_static.py` | 4,726 | `16822d6d7379bd923c60a85436b0d0b49145fcdd4d5f4cacaba0e3f2cb37e60d` |

### 8.2 Protected / referenced artifacts (unchanged)

- ROM: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 B).
- Phase 13A baseline manifest: `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5`.
- Accepted v0.12.0 IR: `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`.
- Shared files current hashes: schema copies `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e`; loader `a74475d8bf84f2d6ac9608fdffb7c9743486f94f32fa7e9e8bde0ad36b23c21b`; engine `61fe84f81a3b9c550674cc3703c73d60348fa9072d0a69cc5028cfc093afb8f1`.
- Draft v0.13 IR: `ce87d341d74d77efd906b63ed345eaff5bc3b8651a57ce9c63d64b647b35e5f3` (preserved reference; unapproved).
- Phase 13 static key evidence (unchanged): collision `104b5e47…4fa7`; OAM/RNG budget `66e7bedf…aa37`; elevator `67e57e67…a054`; item-use `0d64bf37…44c`; runtime verification summary `6cd89342…e782`; artifact manifest `6b46c816…63d3f`.

---

## 9. Preservation verification

- `python tools/game_ir/verify_phase14_static.py` → PASS at Stage A (ROM hash; 50 embedded checks; 8,572 starting-state files, 0 mismatch).
- Post-Stage-B correction check: read-only SHA-256 comparison against `phase14_starting_state.sha256.json` → **8,572 files checked, 0 changed, 0 missing**.
- Only new files created under `output/semantic-model-v2/phase-14/` (evidence, reports, design) and `tools/game_ir/*phase14*`; no pre-existing file created/modified/deleted by Phase 14.
- ROM SHA-256, accepted v0.12.0 IR hash and all Stage A evidence hashes match recorded values.

---

## 10. Recommendations / next steps

1. **Approve Stage B design (Revision 2)** and resolve open decisions **D1–D8** (§5.1), especially D1 (historical-test policy) and D2 (`extensions.phase14` gate).
2. **Stage C implementation** (requires explicit approval): evolve schema copies identically; loader validation; engine new ops/handlers; build v0.13.0 IR with provenance; add Phase 14 tests; keep v0.8–v0.12 acceptance.
3. **Stage D differential validation:** D1 checkpoints 4126/4328/4363/4398/4400 (+ key/parity/frame anchors); D2 pickup 4844 (+ prefix); D3 controller/lift/0x2E (+ item/frame anchors); new natural-input D4 capture in room 0x2E to `$9D>=5` (≥2 identical repeats) for `$B43F` active branches and on-screen `$D63F`; classify every mismatch.
4. **Stage E:** 3× isolated determinism per scenario; v0.8–v0.12 fixtures; full suite counts; preservation against the Phase 14 starting-state manifest.
5. **Stage F:** final `SCHEMA_CHANGELOG.md`, `differential_results.json`, `determinism_report.json`, `compatibility_report.json`, `preservation_report.json`, `quality_gates.json`, `artifact_manifest.json`, runtime traces, and the final version of this holistic report.

**Current phase verdict:** **IN PROGRESS — Stages 0, A and B complete (Stage B design Revision 2 delivered); design and open decisions await owner approval; Stage C implementation has NOT started; Stages C–F remain OPEN.**

---

*End of consolidated Phase 14 holistic report (Stages 0, A, B).*
