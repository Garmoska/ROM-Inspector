# PHASE 14 — GAME IR v0.13 INTEGRATION & DIFFERENTIAL VALIDATION
## Holistic Report — Stage A Checkpoint (Interim)

**Date:** 2026-12-26
**Working directory:** `C:\Leonov\rom-inspector` (normal directory; no `.git`; Git not used)
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256 (verified):** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes, mapper 71)
**Accepted Game IR:** v0.12.0 — `output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` (`2739015244…f7f7`, byte-unchanged)
**Target Game IR:** v0.13.0 — **not yet designed or implemented**

> **Status disclosure (read first).** This report is the **holistic report through the end of Stage A** (Stage 0 preflight + Stage A static completion). **Stages B (Game IR v0.13 design), C (implementation), D (differential validation), E (determinism/compatibility/regression), and F (final deliverables) have NOT been executed.** No Game IR schema, loader, runtime, test, or historical artifact was modified. Every gate/acceptance item that belongs to Stages B–F is reported as `NOT_STARTED` or `PARTIAL`, never as `PASS`. The final Phase F holistic report will supersede this interim report when those stages are approved and executed.

---

## 1. Executive summary

**Overall status: Stages 0 and A complete and verified; static-completion gate met; Game IR v0.13.0 integration and differential validation pending approval of Stage B design.**

Completed work:

1. **Stage 0 — Preflight and working-state preservation.** ROM identity verified; Phase 13A preservation manifest verified (`08a95266…a1a5`, unmodified); baseline recalculated (7,351 files, 0 missing, 4 pre-existing shared-file differences); starting-state manifest created (`04ddd9ab…4cbd`, 8,572 pre-Phase-14 files, deterministic); full test suite run and saved (443 passed, 6 failed, 0 skipped; every failure classified: 5 shared-file differences, 1 obsolete whitelist, 0 regressions, 0 environment); preflight report produced (`PHASE14_PREFLIGHT_REPORT.md`, approved).
2. **Stage A — Static completion (A1–A4).** All three required machine-readable evidence files plus an additional death/reset evidence file, three reports, a deterministic ROM-only builder and a verifier were produced. **50/50** builder checks pass, verifier PASS, outputs byte-identical across two runs.
   - **A1 `$B43F`:** complete branch-level ledger — 21 branch nodes, 30 stage rows, every draw call site, cursor delta rule, RNG site (`$B513/$B542/$B549/$B574`, **max 2 calls/frame**), hit geometry/effects, and interaction map.
   - **A2 `$D63F`:** full decoder and inventory of **121 descriptors / 431 sub-descriptors / 1,047 sprites**, cursor/clipping/wrap/placement rules, and 32 call sites; target-room call sites are `$99A2 → descriptor 0x36` (room 0x2E) and `$9D1B → descriptor 0x6A` (room 0x2F).
   - **A3 shared scratch `$0517-$052E`:** proven zeroed at **every room entry** by bank-0 `$8782` (correction to Phase 13); layouts and frame ordering for `$B9FA/$B252/$B129/$B43F`; D1 capture cross-validation exact; `$B9FA`/`$B252` conflict path explicitly bounded.
   - **A4 death/reset:** statically resolved — in-game death/respawn and game-over/new-game **preserve** `$0738-$073B`; cold reset and NMI soft-reset combo **clear** them via `$EE87`. Runtime status: `STATIC_CONFIRMED; UNVERIFIED` (no experiment required).
3. **Preservation:** all 8,572 pre-Phase-14 files remain byte-identical (verifier PASS); ROM unchanged; no pre-existing file created/modified/deleted by Phase 14.

Not yet started (requires Stage B design approval): v0.13.0 schema/loader/runtime implementation, Game IR integration of collision/T02/room scripts/OAM-RNG/bonus-meter/lifts/item-use, D1–D3 differential validation, D4 OAM/RNG branch capture, determinism runs, full compatibility/regression evidence, final artifact manifest and final holistic report.

---

## 2. Working-state preservation outcome

| Item | Result |
|---|---|
| ROM SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` — match, unchanged |
| Phase 13A baseline manifest | `output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json` — SHA-256 `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5` match, unmodified |
| Baseline recalculation | 7,351 present, 0 missing, **4 changed** (the known shared files) |
| Phase 14 starting-state manifest | `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` — SHA-256 `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd`; 8,572 files; deterministic |
| Pre-Phase-14 files modified by Phase 14 | **0** (verified against starting-state manifest before/after Stage A) |
| Files created by Phase 14 | 14 (12 under `output/semantic-model-v2/phase-14/` including this report, 2 tools; see §20) |

### 2.1 The four pre-existing shared-file differences (preserved, unchanged since Phase 13)

| Path | Baseline SHA-256 (size) | Current SHA-256 (size) |
|---|---|---|
| `src/game_ir/schema/game-ir.schema.json` | `e666b912…f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) |
| `docs/game-ir/game-ir.schema.json` | `e666b912…f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) |
| `src/game_ir/loader/__init__.py` | `6bd89372…37fb8` (39,337) | `a74475d8bf84f2d6ac9608fdffb7c9743486f94f32fa7e9e8bde0ad36b23c21b` (44,846) |
| `src/game_ir/runtime/engine.py` | `8d173047…f7b90d` (98,914) | `61fe84f81a3b9c550674cc3703c73d60348fa9072d0a69cc5028cfc093afb8f1` (120,575) |

Assessment (from `PHASE14_PREFLIGHT_REPORT.md`): these are a **pre-existing, unapproved Phase 13 draft v0.13.0 implementation** (schema `$id` 0.13.0 with draft handler/script kinds; loader accepts `0.13.x` with feature gate; engine implements draft kinds; draft IR at `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json` validates with 0 errors). They remain untouched; Phase 14 has not silently accepted or reverted them. No trustworthy copy of the pre-draft v0.12-revision schema bytes exists on disk (baseline stores hashes only), so Phase 14 v0.13.0 must evolve the current schema with explicit review in Stage B/C.

### 2.2 Test suite at Stage 0 (saved complete output)

`output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` — **443 passed, 6 failed, 0 skipped, 0 errors** (78.75 s; Python 3.13.14, pytest 9.1.1).

| Failure | Cause | Classification |
|---|---|---|
| `test_phase11_schema.py::test_v11_schema_copies_identical_and_new_defs_present` | asserts schema `$id == 0.12.0`; draft schema `$id` is 0.13.0 (all other assertions pass) | shared-file difference |
| `test_phase12_schema.py::test_v12_schema_copies_identical_and_new_defs_present` | same `$id` assertion | shared-file difference |
| `test_phase13a_preservation.py::test_baseline_files_unchanged_and_present` | 4 changed files | shared-file difference |
| `test_phase13a_preservation.py::test_protected_artifacts_unchanged` | 4 changed protected files | shared-file difference |
| `test_phase13a_preservation.py::test_game_ir_and_schema_unmodified` | schema hash mismatch (loader/engine also differ; Phase 12 IR hash matches) | shared-file difference |
| `test_phase13a_preservation.py::test_new_files_are_additive_only` | 1,172 pre-existing Phase 13 draft/static files + Phase 14 files outside Phase 13A whitelist | obsolete preservation whitelist |

Genuine regressions: 0. Environment failures: 0. No historical test was modified, weakened, skipped or deleted. Note: `tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild` re-runs Phase 13A builders, which deterministically rewrites 13A evidence files (bytes/hashes unchanged, mtimes updated) — preservation checks compare SHA-256 content.

---

## 3. Static completion results (Stage A)

### 3.1 A1 — `$B43F` branch-level OAM/RNG

- **Routine:** bank 0 `$B43F-$B7E1`; room 0x2E stream order 15 (last); entry skip when `$9D < 5`; all exits `JMP $F4AF`.
- **Branch ledger:** 21 nodes (`B43F-N01..N21`) covering entry skip, inventory scan/`$0527`, world-x gate `$0670`/`$0526` latch, first-frame init, completion branch, cave vs non-cave stage advance, `$0523` trigger bypass, stage `$0D`/`$02`/`$1F` triggers, render prefix, egg cluster, nest, falling egg, stun, overlap test, hit apply, egg motion/despawn, return.
- **OAM budget:**
  - Completion branch (`$0527 != 0`): 3 draw calls (`D7DD`+2×`D85A`), 12 sprites / 48 B nominal, 0 RNG.
  - Normal path (`$0527 == 0`): 5 draw calls (2 egg cluster `D7DD` + 3 nest `D7DD`), 20 sprites / 80 B nominal; +1 falling-egg call when `$0523 != 0` → 24 sprites / 96 B nominal.
  - Per call (`D7DD`/`D85A`): 4 sprites / +16 B normal; 2 / +8 B right-edge partial; 0 / +0 suppressed (`$15==0` or `>= $EF`, or screen-x high unsupported). Cursor delta is state-dependent and causal (`$15` feeds back into suppression).
- **RNG law for this handler:** `$FC9E` sites `$B513` (stage `0D`, 1 call), `$B542` (stage `02`, first call; abort if low bit 1), `$B549` (stage `02`, second call if first low bit 0), `$B574` (stage `1F`, 1 call). **Max 2 calls/frame.** Non-consuming RNG-state read `$0A & 1` at `$B5BF` for cave `$0520`. Trigger RNG executes before rendering and changes same-frame draw state.
- **Stage machine:** `$051F` 1..`$1E` across frames (`$1F` transient, reset same frame); `$B39E` 30 pointers → 15 palindromic 6-byte nest descriptors; `$B3E2` 30 `[mode,x_off,y]` entries; `$B3DA` masks `[1,3,1,3,7,1,7,3]`; `$B7E2` reachable pairs `(FD,02),(FE,02),(FF,03),(00,04)` → 8-bit deltas `(−6,+4),(−4,+4),(−2,+6),(0,+8)`.
- **Hit/player effects:** geometry dx ∈ [−20..+11], dy ∈ [−44..−1], `$1F==0`, `$AA==0`, `$0525==0`; hit sets `$A6=$FF`, `D0C8(5)` (may yield state `$1C`), `$AB=$F0`, `$0525=$0F`, `$03CC=$0F`, `F328(15)` (+15 meter; saturation → `$AA=1`, `$F3=$5F`, `$F5=$64`), then stun tail second `D0C8(5)`, `DEC $0525`→`$0E`, `$D0=$D1=$FF`, `$CF=$1E`. `SFX 4` at `$B56A` on stage `0D`/`02` triggers.
- **Interactions:** last script handler in room 0x2E → no later script handler same frame; next-frame RNG consumers (T02 h5 `$9625`, h8 `$9AAE`, etc.) see advanced `$0A-$0C`; same-frame post-script draws consume cursor `$15` (odd-frame `$FC11→bank3 $B8ED` when `$076F!=0`, item-use/queue); scratch `$0517-$0528` exclusive to `$B43F` in 0x2E.
- **Runtime:** D3 room 0x2E frames 7015–7299 (285) all have `$9D ∈ {1,2}` → entry skip exercised; scratch remains 0 (285/285). Active branches not exercised; D4 proposed for Stage D.

### 3.2 A2 — `$D63F` metasprite

- Routine `$D63E-$D7BE`; pointer table `$E383` (121 pointers); gameplay `$16/$17 = $E383`.
- **Inventory:** 121 descriptors, 431 sub-descriptors, 1,047 sprites, max 22 (`0x6B`); 249 inline-compact sub-descriptors (6 2×2), 182 shape-pointer, 71 descriptors with flip bits, 117 with offsets, 0 using bit-2 `$90` attr offset. Sprite histogram: 2:7, 3:6, 4:11, 5:1, 6:21, 7:6, 8:7, 9:23, 10:14, 11:1, 12:9, 14:1, 15:2, 16:2, 17:2, 20:4, 21:2, 22:2.
- **Format:** stream byte 0 = chained sub-descriptor count; flags bits: V-flip/H-flip (attr bits 7/6, step −8), has offsets, compact tile base `B` (`[B]` 1×1 or `[B..B+3]` 2×2), else shape pointer (`cols` high nibble / `rows` low nibble + row-major tiles); attr = `flags & 0xC3`; bit2 would add `$90`.
- **Cursor:** `$15 += 4`/sprite; `$15==0` entry → no sprites; wrap `$FC→0` stops emission; per-sprite x clipping: high byte must be `$00` else sprite omitted **without cursor advance**; no y clipping.
- **Placement:** first x = `X + x_off` (or `X − x_off − 8` if H-flip, rightmost column first), columns step ∓8; first y = `Y + y_off` (or `Y − y_off − 8` if V-flip, bottom row first).
- **Target call sites:** room 0x2E `$99A2` at `$99DD` via `$9B17` → descriptor `0x36` (`$E915`, 4×4=16 sprites, tiles `$B8..$C7`, flags `$02`) at world `(0x0068, 0x32)` when `$A5 != 0x1D`; room 0x2F `$9D1B` at `$9D83` → descriptor `0x6A` (`$EC8A`, 3×3=9 sprites, tiles `$BC..$C4`, offsets −16/−16, flags `$21`) at world `(0x05EA, 0x30)` when `$0732 ∈ [2..$15]`. All 32 call sites enumerated (9 `JSR $D63E`, 2 `JMP $D63F`, 21 `JSR $9B17`).
- **Runtime:** D3 room 0x2E: `$A5 ∈ {0,2}` → call every frame; camera `$0160..$0219` → cart screen x `$FE4F..$FF08` → predicted 0 sprites / 0 cursor bytes; not isolated from end-of-frame `$15`.

### 3.3 A3 — Shared scratch `$0517-$052E`

- **Initialization:** bank 0 `$8782` (called from `$84CF` at every room load, including respawn `$81B7 JMP $84CF`) clears `$0517-$052E` (24 bytes) to 0 and sets `$B1=$FA`, `$AE=0`. Cold reset also clears. **No cross-room history dependence.** This corrects the Phase 13 claim that room change does not clear the region.
- **Layouts:**

| Handler | Bank / rooms (order) | Layout in `$0517-$052E` | RNG / state usage |
|---|---|---|---|
| `$B9FA` | bank 8; 0x11 (2), 0x2D (13) | 8 × 3 B `[x, y(0=off), speed]` | gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1`; otherwise early return (may clear `$03C5`); spawn uses 2 RNG calls when `$03C5==0 && $AA==0`; reads `$0C` (speed); gameplay `F328(1)` at high `$03C5` |
| `$B252` | bank 0; 0x11 (5) | 6 × 4 B `[x_lo, x_hi, y, anim]` | `y==$C8` → 1 RNG retry/entity/frame until bit7=0; reads `$0A` for attr; overlap `F81A`, `F328(5)`; zero-start first step matches D1 frame 4140 exactly |
| `$B129` | bank 0; 0x2F (0) | 6 × 4 B `[x_lo, x_hi, y, vel]` | `y==0` → RNG spawn loop; reads `$0C` (x high), `$0A` (attr); overlap `F328(8)` |
| `$B43F` | bank 0; 0x2E (15) | `$0517-$0528` (18 B) | full ledger in A1; `$0529-$052E` untouched |

- **Room 0x11 `$B9FA`/`$B252` conflict:** `$B9FA` (order 2) runs before `$B252` (order 5) over the same 24 bytes with incompatible strides. In all captured frames (D1 275, D2 734, D3 1598 + 1291) the `$B9FA` gate evaluates to early-return (`continue=0`); `$03C5`-reset condition true in 259/718/1582/1259 frames; scratch matches `$B252` layout; frame 4363 slot 1 = x 490, y 88.
- **Other rooms:** handlers in banks 0, 7, 9, 10, 11, 12 also use the region (address lists in JSON); target rooms cannot inherit state due to `$8782`.
- **Game IR recommendation:** model `$0517-$052E` as 24 explicit room-scoped scratch bytes cleared on room load; execute `$B9FA/$B252/$B129/$B43F` on the shared array in stream order; `$B1` and `$03C5` explicit variables.

### 3.4 A4 — Death/reset survival of `$0738-$073B`

| Path | Trigger | Effect on `$0738-$073B` |
|---|---|---|
| Cold reset | reset vector `$FFFC → $EE20` | **cleared** by `$EE87-$EEA0` RAM clear loop (pages 0 and 2..7; **page 1 skipped**; `$07FE/$07FF` saved/restored) |
| Soft-reset combo | NMI `$D4D8`: `$0D == $F0` → `JMP $EE20` | **cleared** via cold-reset path |
| In-game death/respawn | `$AA` 1..`$7F` → `$80` → `$8162`: restore checkpoint `$03BF-$03C1`, `$F3=0`, `D365` DEC `$94` (HUD life icons), `JMP $84CF` | **preserved** (no write/clear; `$84CF→$8782` clears only scratch; respawn skips `$84C2-$84CC` lift-state reset) |
| Death sequence detail | `F328` saturation sets `$AA=1`; `$8130` increments `$AA` while `$A5 ∈ {7,9}`; `D0C8` forces states 6/8 when `$AA!=0`; animation scripts transition 6→7 and 8→9 | — |
| Game over → title/new game | `$94` underflows to `$FF`; `$EFC1` `JMP $EEC0` → title/menu (`$9EDB`, `$A127`) → `$EF14` → `$8001` new-game init → `$8444` | **preserved** statically (no RAM clear on `$EEC0` path; `$8001` init excludes `$0738-$073B`; `$F908` clears `$0712-$0719`; `$F920` fills `$074F-$076E`; no other page-7 clear found) |
| Room change | `$8444 → $84C2-$84CC` (only `$03C7/$03C8/$03C9`, `$00FB/$00FC`) | **preserved** |

Write scan: only handler 31 (`$BAEA-$BAF3`) and indexed handler 3 `STA $0733,X` (`$A030`, no record targets 5–8) write the flag window. Status: **STATIC_CONFIRMED; runtime UNVERIFIED** (no existing capture exercises death; natural experiment not required since behavior is statically established).

### 3.5 Phase 13 corrections recorded during Stage A

1. `$0517-$052E` **is** cleared at every room entry by `$8782` (Phase 13 said it was not).
2. `$B43F` RNG max is **2/frame** (not 0..4); non-cave `($48 & $0520)` gating skips the trigger block; cave render overwrites `$0520`; hit-frame `D0C8(5)` called twice.
3. `$FC11` runs once per frame: even `$48` before T02/scripts (`$EF85`), odd `$48` after scripts (`$EFBE`) — not odd-only.
4. Cold/new-game RAM clear skips **page 1** (`$0100-$01FF`); pages 0 and 2–7 cleared.
5. `$D63F` compact tiles use consecutive base tiles (`[B..B+3]` for 2×2), not four stream bytes; `$90` attr offset unused by all 121 descriptors.
6. Death/reset `$0738-$073B` survival resolved statically (was UNKNOWN).

---

## 4. Game IR v0.13 schema changes

**Status: NOT STARTED (Stage B design not submitted/approved; Stage C not started).**

- Current working-tree schema copies remain the pre-existing draft (`c371d8ee…`, `$id` 0.13.0, 85 `$defs`, byte-identical to each other); no Phase 14 schema edit was made.
- The accepted v0.12.0 Game IR document is byte-unchanged and still loads/validates.
- Planned v0.13.0 schema work (upon approval): evolve the current schema with explicit review of every draft construct; add verified constructs for collision, T02 handlers, room scripts, OAM/RNG ordering, bonus meter/player mode, mine lifts and persistence, item-use dispatch/queue; preserve v0.8–v0.12 acceptance; keep the two schema copies identical by automated check.

---

## 5. Runtime implementation details

**Status: NOT STARTED.**

`src/game_ir/runtime/engine.py` remains the pre-existing draft version (`61fe84f8…`); no Phase 14 runtime change was made. The independent-runtime constraints (no ROM/emulator/Inspector imports; deterministic 60 Hz fixed step; IR-only semantics) remain requirements for Stage C.

---

## 6. New variables and procedures

**Status: NOT STARTED (implementation).** Static evidence establishes the state and operations that Stage B must map (candidates, not yet IR elements):

- Collision: tile group lookup via fixed `$C200`, mask table `$E03B`, aux pointer from header bytes 10–11; `$9754` PPU-update separation (Phase 13 evidence).
- T02 handlers 0/2/3/5/6/8/9/10/12, room scripts and global handlers (`$B252`, `$B129`, `$B43F`, `$99A2`, `$9D1B`, `$95DA`, `$A2F9`, `$A30D`, `$FC2B`, `$F4DB`, `$F4E1`, `$F9D6`, `$F9DE`, `$BAFC`, `$9DDC`, `$8966`, `$87A5`, `$87C7`) as mapped in Phase 13 evidence and refined by Stage A (e.g., `$FC11` parity, `$B43F` ledger, `$9BFA/$B252` scratch).
- Scratch: 24 explicit room-scoped bytes `$0517-$052E`, `$B1`, `$03C5`, plus `$B43F` state bytes (`$051F-$0528`), `$B252` 6 entities, `$B129` 6 entities, `$B9FA` 8 particles.
- Player state: `$AA` mode (saturation/death sequence), `$A5/$A6` state, `$94` HUD life-icon/death counter, checkpoint `$03BF-$03C1`, meter `$F3/$F4/$F5`, `$03CC`, `$0525`.
- Mine lifts: lift entries 5–8 `$9DA6`, flags `$0738-$073B`, `$03C7/$03C8/$03C9`, persistence semantics (room change/death/game over preserve; cold/soft reset clear).
- `$D63F` metasprite procedure with 121-descriptor inventory and cursor/clipping semantics; target descriptors `0x36` (cart) and `0x6A` (blast).

---

## 7. Collision and dynamic tile semantics

**Status: Grounded in accepted Phase 13 evidence; NOT YET INTEGRATED into Game IR.**

- Proven formula `solid = aux[tile >> 3] & (0x80 >> (tile & 7))` (`$DFE0-$E03A`), confirmed in `output/semantic-model-v2/phase-13-static/evidence/collision_evidence.json`.
- `$9754` enqueues PPU nametable writes only and does **not** modify collision state; target call sites (axe handler 6 `$96CC`/`$96D5`, dynamite blast `$9D65`/`$9D6E`) documented in Phase 13 evidence.
- Stage A confirms `$9D1B` blast transition at `$0732==$16` queues the two `$9754` updates (`$9D5F-$9D6E`) before drawing the blast metasprite.

---

## 8. OAM/RNG behavior

**Status: Static models complete for Stage A scope; NOT YET implemented in Game IR.**

- Frame order: NMI (`$48++`, `$15=$48`, hide OAM `$48+`) → player update/draw → `$FC11` (even pre-script / odd post-script) → T02 init/frame → global RNG `$874F` → room scripts in stream order → post-script (`$8AA4`, `$976C`, item-use check, `$CFC6`).
- OAM cursor dependent RNG law (accepted from Phase 13, validated by D1): `$F9D6→$BEFC` calls `$FC9E` `0` if `$15==0` else `(256 − $15_at_handler)/4` times, consuming cursor slots in a loop; D1 frame 4148: 36 calls = (256−112)/4.
- `$B43F` RNG: 0..2 calls/frame at `$B513/$B542/$B549/$B574`; non-cave advance gated by `($48 & $0520)==0`; trigger-before-render; cave overrides.
- `$B43F` cursor: 3 calls/12 sprites/48 B (completion) or 5–6 calls/20–24 sprites/80–96 B nominal (normal); per-call partial/suppressed rule.
- `$D63F` cursor: +4/sprite, entry-zero/wrap/per-sprite x clipping (non-advancing on clipped sprites).
- `$FC11` parity correction affects cursor seen by handlers on even frames.

---

## 9. Bonus meter and player mode

**Status: Behavior grounded in Phase 13 D1 evidence and extended statically in A4; NOT YET integrated into Game IR.**

- `$B252` overlap geometry and `F328(5)` increments; saturation `$F3 >= 0x60` → `$AA=1`, `$F3=0x5F`, `$F5=0x64`; D1 frames 4363 (`$F3` 20→25), 4398 (`$F3=95`, `$AA=1`), 4400 (`$AA=1`) are mandatory differential targets once runtime integration exists (Stage D).
- Static continuation decoded in A4: `$AA` increments while `$A5 ∈ {7,9}`; at `$AA=0x80`, `$8162` restores checkpoint, zeroes `$F3`, decrements `$94` (HUD life icons), reloads room via `$84CF` (skipping `$84C2-$84CC` reset); `$94` underflow → `$FF` → game over to title (`$EFC1→$EEC0`) with flags preserved.

---

## 10. Mine elevator mechanics

**Status: Grounded in Phase 13 static + D3 natural evidence; persistence extended by A4; NOT YET integrated into Game IR.**

- Wrench T13 record 2 (room 0x11, x=1382, y=120, handler 31 `$BACC`); handler 31 room 0x2D check, hitbox `F84C(1017,160,24,10)`, flags `$0738-$073B=1`, `$8C30`, `D3F4(1,2)`, SFX 12 at dispatch.
- Four lifts `$9DA6` entries 5–8 (rooms 0x2D/0x2E/0x2F/0x2F; x 180/1076/1204/1812; y_top 63/63/95/87; y_alt 159/159/167/167; y_enable 0); flags `$0738-$073B`; controller through handler 31; lift state `$03C7` y, `$03C8` mode, `$03C9` overlap; boarding SFX 14, `$B5=6`, `$D0C8($12)`, 1 px/frame, player `$A3=lift_y+2` (`$A5==$12`), arrival SFX 18; room change resets `$03C7=0,$03C9=0,$03C8=$80` but preserves flags (Phase 13).
- Phase 14 A4: death/respawn preserves flags (and skips lift-state reset); game over/new game preserves flags statically; cold reset/soft-reset combo clears them; room entry `$8782` clears only `$0517-$052E`.
- Record 12 ("Grand Dizzy's elevator key") uses handler 3 writing `$0735`, unrelated to mine flags (Phase 13).

---

## 11. Item-use and queue semantics

**Status: Grounded in Phase 13 evidence; NOT YET integrated into Game IR.**

- Dispatch `$8BC0-$8C2C`, jump table `$8C3D` (40 entries); preconditions `$A5==0x11`, `$A9==0`, `$F2==0`, inventory/record checks; SFX 12; timers `$95-$98=1`, `$F2=1`, display slot `$059B+5*$0721`; `$8AA4` shifts timers/queue at 25 and overwrites slot 3 → active item consumed after ~24 frames even on handler hitbox failure; `$8C30` clear is handler-specific.
- 11 decoded handlers (31, 3, 6, 25, 2, 5, 8, 13, 18, 23, 24) and records 2, 5, 12, 19, 49, 57, 58, 48, 61 cross-referenced in Phase 13 evidence.
- Stage A `$9D1B` blast state machine (`$0732`) and `$9D83` `$D63F` call decoded; `$99A2` cart trigger and `$99DD` `$D63F` call decoded (see `metasprite_descriptor_inventory.json` and `b43f_branch_ledger.json`).

---

## 12. Differential validation results

**Status: NOT STARTED.** No differential validation was performed in Stages 0/A. Existing Phase 13 captures were used only as read-only static cross-checks:

| Capture | Phase 13 result (reference, not Phase 14 validation) | Phase 14 Stage A use |
|---|---|---|
| D1 prefix frames 1–4400 (runs ×2, byte-identical `2328c39f…`) | key frames 4126, 4328, 4363, 4398, 4400; `$F3` 25 @4363, `$AA=1` @4398 | validated `$B43F` skip-branch/scratch-zero (room 0x2E not in D1); scratch layout at 4126/4140/4328/4363 etc. |
| D2 wrench pickup frames 1–4859 (×2, `76cc6a41…`) | pickup `$8B22` at 4844; SFX 12; compact rec 2 y 120→0; queue `$0596=2`; active `$0599=7` | room 0x11 scratch/B9FA gate check (734 frames) |
| D3 controller/lift frames 1–7299 (×3, identical) | flags 0→1 at 6163/tick 5264; SFX 12; lift 63→159 1 px/frame; `$A3=lift_y+2`; SFX 14/18; room 0x2E at 7015; flags persist; `$03C7` reinit 63 | room 0x2E frames 7015–7299: `$9D<5` → B43F skip; scratch 0; `$A5∈{0,2}`, camera range for D63F clipping |
| D4 OAM/RNG branch capture | not performed (Phase 13) | planned for Stage D; existing captures do not exercise `$B43F` active branches |

No Game IR value was compared with any capture in Phase 14; zero differential claims are made.

---

## 13. Determinism results

**Status: PARTIAL (Stage 0/A artifacts deterministic; runtime determinism not applicable/not run).**

| Check | Result |
|---|---|
| Starting-state manifest rebuild | identical SHA-256 `04ddd9ab…4cbd` across runs |
| Stage A builder two runs | identical hashes: ledger `f8d4153a…`, inventory `267d1a19…`, scratch `1d58bcdc…`, death/reset `6ef788e0…` |
| In-memory rebuild within builder | byte-identical (asserted per output) |
| Phase 13 test suite side effect | `test_deterministic_rebuild` rewrites 13A files deterministically (content hashes unchanged) |
| Game IR runtime 3× scenarios | not run (Stage C/E) |

---

## 14. Backward compatibility

**Status: PASS for the unchanged current state; v0.13 evolution pending.**

- v0.8.0, v0.9.0, v0.10.0, v0.11.0, v0.12.0 Game IR fixtures load/validate and pass the historical test suites (part of the 443 passing tests) with no Phase 14 modifications to shared files.
- Accepted v0.12.0 IR `27390152…f7f7` byte-identical.
- Stage B/C must preserve this compatibility; the existing draft schema/loader already accept v0.8–v0.12 per tests.

---

## 15. Full test results

- **Command:** `python -m pytest -p no:cacheprovider -o addopts="" -v` (Stage 0; no files changed).
- **Result:** **443 passed, 6 failed, 0 skipped, 0 errors** in 78.75 s.
- **Saved output:** `output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` (`fe20454e…6b91`).
- **Failures:** exactly the 6 pre-existing failures classified in §2.2 (5 shared-file differences + 1 obsolete whitelist). No tests were added for Phase 14 yet (Stage C/D/E), and no existing test was modified.
- Phase 13 static tests: 10/10 pass. Phase 9/10/11/12/13A runtime, differential, extraction, audio and knowledge tests all pass except the six listed.
- **Not re-run after Stage A:** Stage A added only tools and Phase 14 evidence/report files; shared files unchanged. Verifier confirms starting-state preservation (8,572/8,572 byte-identical).

---

## 16. Preservation verification

- `python tools/game_ir/verify_phase14_static.py` → **PASS**: ROM hash; 50 embedded checks; 8,572 starting-state files, 0 mismatch.
- Tool hash check at report time: builder `a3cfc0cb…29b3`; verifier `16822d6d…e60d`.
- Phase 13A accepted artifacts: hashes match `phase-13a/verification/repro_manifest.json` (7 deliverables + 4 schemas); mtime side effect from test rebuild noted.
- Phase 13 static artifacts: hashes unchanged (protected via starting-state manifest and Phase 13 `protected_artifacts_check.json`).
- Phase 13 draft artifacts: untouched (520 files) — neither used nor overwritten.
- Original ROM: byte-identical.

---

## 17. Remaining unknowns and limitations

| # | Item | Status | Impact |
|---|---|---|---|
| 1 | `$B43F` active animation branches runtime observation in room 0x2E | Static-complete; not exercised by existing captures (D3 `$9D<5`) | Stage D D4 natural capture needed for runtime claim; model ready |
| 2 | `$D63F` cart on-screen runtime cursor effect | Bounded (offscreen in D3; predicted 0) | Stage D optional D4; static model complete |
| 3 | `$B9FA`/`$B252` cross-writer corruption path in room 0x11 | Statically decoded; gate never continues in captures | Model both in order; runtime unverified |
| 4 | Death/reset runtime confirmation | Static-confirmed | Mark `runtime_verified:false`; optional D4 death capture |
| 5 | Soft-reset combo button mapping (`$0D==$F0`) | Path/effect proven; mapping not decoded | Not needed for gameplay semantics |
| 6 | Title/menu line-by-line page-7 write audit | ROM-wide clear-loop scan found none; spot-checked | Low risk |
| 7 | Metasprite visual tile meaning | Not asserted (structure decoded) | Presentation only |
| 8 | SFX 3 during lift ride (`$82CF`) | Phase 13 open item | Not blocking; supplementary |
| 9 | Cymbals record 58 placement vs guide | Phase 13 UNRESOLVED | Not blocking |
| 10 | `$99A2`/`$9D1B` full branch-level RNG/OAM beyond A2 scope | Only scratch/D63F/order decoded; full handlers to be modeled in Stage C from Phase 13 + Stage A evidence | Design must include full handler semantics |

---

## 18. Quality Gate matrix (through Stage A)

**Machine-readable (interim):**

```json
{
  "phase": "14",
  "checkpoint": "Stage A (Stages B-F not started)",
  "gates": {
    "QG-01": {"status": "PASS", "evidence": "phase14_starting_state.sha256.json 04ddd9ab...; 8572 files; verifier PASS"},
    "QG-02": {"status": "PASS", "evidence": "PHASE14_PREFLIGHT_REPORT.md & 2.1; four shared files unchanged; hashes match Phase 13 report checkpoint"},
    "QG-03": {"status": "PASS", "evidence": "5 shared-file-difference failures + 1 obsolete-whitelist failure; 0 regressions; 0 environment; preflight report section 6"},
    "QG-04": {"status": "PASS", "evidence": "ROM SHA-256 6bc07e1f... verified by builders/verifier"},
    "QG-05": {"status": "PASS", "evidence": "b43f_branch_ledger.json: 21 nodes, 30 stages, 14 checks ok; active branches statically complete and runtime-bounded"},
    "QG-06": {"status": "PASS", "evidence": "metasprite_descriptor_inventory.json: 121 descriptors, cursor/clipping rules, 6 checks ok"},
    "QG-07": {"status": "PASS", "evidence": "shared_scratch_analysis.json: room-entry clear 8782, layouts, 19 checks ok; D1 cross-check"},
    "QG-08": {"status": "NOT_STARTED", "evidence": "Phase 14 Game IR v0.13.0 schema not designed/implemented; pre-existing draft schema untouched"},
    "QG-09": {"status": "PARTIAL", "evidence": "current schema copies byte-identical (pre-existing draft); Phase 14 schema pending"},
    "QG-10": {"status": "NOT_STARTED", "evidence": "collision semantics not yet integrated (Phase 13 evidence only)"},
    "QG-11": {"status": "NOT_STARTED", "evidence": "dynamic tile separation not yet integrated"},
    "QG-12": {"status": "NOT_STARTED", "evidence": "T02 handlers not yet integrated"},
    "QG-13": {"status": "NOT_STARTED", "evidence": "room scripts/global handlers not yet integrated"},
    "QG-14": {"status": "NOT_STARTED", "evidence": "OAM/RNG order not yet implemented in Game IR (static order refined by Stage A)"},
    "QG-15": {"status": "NOT_STARTED", "evidence": "bonus meter/$AA not yet integrated"},
    "QG-16": {"status": "NOT_STARTED", "evidence": "mine elevator state machine not yet integrated"},
    "QG-17": {"status": "NOT_STARTED", "evidence": "item-use dispatch/queue not yet integrated"},
    "QG-18": {"status": "NOT_STARTED", "evidence": "persistence not yet represented (Stage A static rules ready)"},
    "QG-19": {"status": "NOT_STARTED", "evidence": "D1 differential validation not run"},
    "QG-20": {"status": "NOT_STARTED", "evidence": "D2 differential validation not run"},
    "QG-21": {"status": "NOT_STARTED", "evidence": "D3 differential validation not run"},
    "QG-22": {"status": "PARTIAL", "evidence": "static branch ledger complete; existing captures exercise skip branch only; D4 pending"},
    "QG-23": {"status": "PARTIAL", "evidence": "Stage 0/A artifacts deterministic; runtime scenario determinism not run"},
    "QG-24": {"status": "PASS", "evidence": "v0.8-v0.12 fixtures unchanged; historical tests pass on current shared files"},
    "QG-25": {"status": "PASS", "evidence": "443 passed; all 6 failures explicitly classified"},
    "QG-26": {"status": "PASS", "evidence": "8572/8572 starting-state files byte-identical; ROM identical"},
    "QG-27": {"status": "PARTIAL", "evidence": "interim inventory in this report; final artifact_manifest.json pending Stage F"}
  }
}
```

| Gate | Status | Explanation |
|---|---|---|
| QG-01 Starting-state manifest verified | **PASS** | 8,572 files; deterministic rebuild; verifier PASS |
| QG-02 Shared-file differences documented/preserved | **PASS** | Four files unchanged; roles documented |
| QG-03 Historical test failures classified | **PASS** | 5 shared-file, 1 whitelist, 0 regressions/environment |
| QG-04 ROM identity unchanged | **PASS** | SHA-256 verified on every builder/verifier run |
| QG-05 `$B43F` accounting complete/bounded | **PASS** | Static complete; active branches not runtime-exercised (bounded) |
| QG-06 `$D63F` accounting complete | **PASS** | Full inventory + cursor/clipping; target call sites |
| QG-07 Shared scratch understood | **PASS** | Cleared at room entry `$8782`; layouts/order/D1 validation |
| QG-08 v0.13 schema valid | **NOT_STARTED** | No Phase 14 schema yet |
| QG-09 Schema copies identical | **PARTIAL** | Current draft copies identical; Phase 14 schema pending |
| QG-10 Collision integrated | **NOT_STARTED** | — |
| QG-11 Dynamic tile vs collision separated | **NOT_STARTED** | — |
| QG-12 T02 handlers integrated | **NOT_STARTED** | — |
| QG-13 Room scripts/global handlers integrated | **NOT_STARTED** | — |
| QG-14 OAM/RNG execution order reproduced | **NOT_STARTED** | Static model refined by Stage A |
| QG-15 Bonus meter and `$AA` behavior reproduced | **NOT_STARTED** | — |
| QG-16 Mine elevator state machine reproduced | **NOT_STARTED** | — |
| QG-17 Item-use dispatch/queue reproduced | **NOT_STARTED** | — |
| QG-18 Persistence represented | **NOT_STARTED** | Static rules ready (A4) |
| QG-19 D1 differential validation | **NOT_STARTED** | — |
| QG-20 D2 differential validation | **NOT_STARTED** | — |
| QG-21 D3 differential validation | **NOT_STARTED** | — |
| QG-22 OAM/RNG branch validation | **PARTIAL** | Static complete; skip branch runtime-confirmed; D4 pending |
| QG-23 Determinism | **PARTIAL** | Builders deterministic; runtime runs pending |
| QG-24 v0.8–v0.12 compatibility | **PASS** | Fixtures unchanged; historical tests pass |
| QG-25 Historical regression tests passed/explained | **PASS** | 443 passed; 6 failures explained |
| QG-26 Protected artifacts preserved | **PASS** | 8,572 files byte-identical; ROM unchanged |
| QG-27 Artifact manifest complete | **PARTIAL** | Interim inventory here; final manifest pending |

**Tally:** 11 PASS, 5 PARTIAL, 11 NOT_STARTED (where PARTIAL counts include gates partially satisfied by static work; none of the NOT_STARTED/PARTIAL gates is claimed complete).

---

## 19. Acceptance Criteria matrix

| # | Criterion | Status | Explanation |
|---|---|---|---|
| 1 | Game IR v0.13.0 schema-valid and independently executable | **NOT_MET** | Stage B/C not started |
| 2 | Integrated mechanics grounded in ROM evidence | **PARTIAL** | Stage A static evidence complete; integration pending |
| 3 | D1/D2/D3 reproduce mandatory state/events | **NOT_MET** | Stage D not started |
| 4 | OAM-dependent RNG causal model | **PARTIAL** | Causal static laws and branch ledger proven; IR implementation pending |
| 5 | Mine elevator/item-use deterministic in IR | **NOT_MET** | Stage C/D pending |
| 6 | 3× isolated scenario executions identical | **NOT_MET** | Stage E pending (Stage A builds deterministic) |
| 7 | v0.8–v0.12 fixtures remain compatible | **MET** | Unchanged; historical tests pass |
| 8 | No protected historical artifact silently modified | **MET** | 8,572/8,572 byte-identical; verifier PASS |
| 9 | Remaining unknowns explicit and traceable | **MET (interim)** | §17 and each evidence file's `unresolved_or_bounded` |
| 10 | Final report supports independent reproduction | **PARTIAL** | Stages 0/A reproducible; final report pending Stages B–F |

---

## 20. Artifact inventory and SHA-256 hashes

### 20.1 Phase 14 artifacts (all new; pre-existing files untouched)

| Path | Bytes | SHA-256 |
|---|---:|---|
| `output/semantic-model-v2/phase-14/PHASE14_PREFLIGHT_REPORT.md` | 28,005 | `8d5d8b06788cfa73401ba375d69c6dbe8dfbf65ff324dc882a2b366fca2f46c4` |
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
| `output/semantic-model-v2/phase-14/PHASE14_HOLISTIC_REPORT.md` | this report | not self-hashed |

### 20.2 Protected / referenced artifacts (unchanged)

- ROM: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 B).
- Phase 13A baseline manifest: `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5`.
- Accepted v0.12.0 IR: `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`.
- Shared files current hashes: schema copies `c371d8ee…f11e`; loader `a74475d8…c21b`; engine `61fe84f8…b8f1`.
- Phase 13 static key evidence (unchanged, from Phase 13 report): collision `104b5e47…4fa7`; OAM/RNG budget `66e7bedf…aa37`; elevator `67e57e67…a054`; item-use `0d64bf37…44c`; runtime verification summary `6cd89342…e782`; artifact manifest `6b46c816…63d3f`.

---

## 21. Recommendations / next steps

1. **Approve Stage B (Game IR v0.13.0 design).** Produce `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` mapping each mechanic to IR constructs, with:
   - explicit keep/refine/supersede decision for every pre-existing draft schema/loader/engine construct;
   - mapping for collision formula and `$9754` separation; T02 handlers 0/2/3/5/6/8/9/10/12; room scripts/global handlers; exact OAM/RNG execution order (including `$FC11` parity and `$F9D6` cursor loop); `$B43F` ledger (stages, RNG sites, cursor formula, hit effects); `$D63F` metasprite procedure; bonus meter/`$AA`/`$94` sequence; mine lifts and persistence table (including cold reset clear, death/game-over preserve); item-use dispatch/queue; `$0517-$052E` shared scratch as 24 explicit bytes with stream-order handlers;
   - list of new/modified variables/procedures, new event types, unresolved semantics, compatibility impact, test plan.
2. **Decide the historical-test policy** (from preflight §8.3): leave the six historical tests as-is (accurate red record) vs. a generation-aware update that preserves their intent (whitelist/baseline lineage, version-aware `$id`, approved shared-file transition list).
3. **Stage C implementation** after design approval: evolve schema copies (identical), loader, engine; keep v0.8–v0.12 acceptance; add Phase 14 tests; provenance for all new room/collision/handler/elevator data.
4. **Stage D differential validation:** D1 checkpoints 4126/4328/4363/4398/4400; D2 pickup frame 4844/SFX 12/queue/rope; D3 controller/lift/0x2E; new natural-input D4 capture in room 0x2E reaching `$9D>=5` (≥2 identical repeats) for `$B43F` active branches and on-screen `$D63F`; classify every mismatch.
5. **Stage E:** 3× isolated determinism per scenario; all v0.8–v0.12 fixtures; full test suite counts; preservation against the Stage 14 starting manifest.
6. **Stage F:** final `design/SCHEMA_CHANGELOG.md`, `evidence/differential_results.json`, `determinism_report.json`, `compatibility_report.json`, `preservation_report.json`, `quality_gates.json`, `artifact_manifest.json`, runtime traces, and the final version of this holistic report.

**Current phase verdict:** **IN PROGRESS — Stages 0 and A accepted as complete; static-completion gate MET; Game IR v0.13.0 integration, differential validation and final acceptance remain OPEN pending Stage B approval.**
