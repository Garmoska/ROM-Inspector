# Phase 14 — Stage A Static Completion Report

**Date:** 2026-12-26
**Stage:** A (Static completion; ROM-only analysis, new Phase 14 artifacts only)
**ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` — SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (verified at start and end of every builder/verifier run)
**Scope:** A1 `$B43F` branch-level OAM/RNG ledger · A2 `$D63F` metasprite inventory · A3 shared scratch `$0517-$052E` · A4 death/reset flag survival

---

## 1. Outcome

**Stage A static completion gate: MET.** All required artifacts were produced from ROM disassembly, all 50 in-builder machine checks pass, the verifier passes, outputs are deterministic (two runs byte-identical), and all 8,572 pre-Phase-14 files remain byte-identical to the Phase 14 starting-state manifest.

| Gate condition | Result |
|---|---|
| `$B43F` branch-level OAM accounting complete or unresolved branches bounded | **MET** — 21 branch nodes, all 30 stages, all draw call sites, all RNG sites and cursor rules decoded; active branches not runtime-exercised (bounded; D4 planned for Stage D) |
| `$D63F` descriptors and cursor effects understood | **MET** — 121 descriptors / 431 sub-descriptors decoded; cursor, clipping, wrap and placement rules proven; target call sites 0x36/0x6A decoded |
| Shared scratch dependencies represented or classified | **MET** — room-entry clear at `$8782` (correction to Phase 13), layouts and orders of `$B9FA`, `$B252`, `$B129`, `$B43F` decoded; D1 capture cross-validated |
| Remaining uncertainties documented with evidence and impact | **MET** — see §6 |

No Stage B design or Game IR/runtime/test modification was started. All pre-existing files (ROM, Game IR schemas, loader, engine, tests, historical evidence) are unchanged.

---

## 2. Deliverables and commands

### 2.1 New files created in Stage A

| Path | SHA-256 |
|---|---|
| `tools/game_ir/build_phase14_static_completion.py` | `a3cfc0cb6cbb479db392d324f7fca49b717d669364745ce2a135815a44b829b3` |
| `tools/game_ir/verify_phase14_static.py` | `16822d6d7379bd923c60a85436b0d0b49145fcdd4d5f4cacaba0e3f2cb37e60d` |
| `output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json` | `f8d4153a90f819ee7c80f4ff6db0a8b217863d7c14b818459c632ce32e014fc0` |
| `output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json` | `267d1a1920d2ca875a33d288adb96593042d198f126379b8cd27fdb07cf9f704` |
| `output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json` | `1d58bcdc49107c1f3f48f8f841b2806f77a59a7211de5f402aaeda1abff91ace` |
| `output/semantic-model-v2/phase-14/evidence/death_reset_analysis.json` | `6ef788e05a4075ba70bd72961d56a006d862fccae07c300b21878b54378e769f` |
| `output/semantic-model-v2/phase-14/reports/B43F_OAM_RNG_ANALYSIS.md` | `6e53e57b63ed64d05a07ec07d89b474b1d158dfd7818dae0ec413d7e8ad3994c` |
| `output/semantic-model-v2/phase-14/reports/METASPRITE_ANALYSIS.md` | `f005c0155794eb60c31924488ae4bc49406b55f6e06dda6602f19865e520adc8` |
| `output/semantic-model-v2/phase-14/reports/STATIC_COMPLETION_REPORT.md` | this report |

`death_reset_analysis.json` is an additional Stage A evidence file for A4 (not in the minimum list in the mission, but required to make the death/reset finding independently inspectable).

### 2.2 Commands executed

```text
python tools/game_ir/build_phase14_static_completion.py   (run twice: identical hashes)
python tools/game_ir/verify_phase14_static.py             (PASS; starting state 8572 files, 0 mismatch)
```

The builder verifies the ROM SHA-256, disassembles the routine ranges from the ROM, asserts 50 machine-code/table/capture checks, and re-builds each document in memory to confirm byte-identical determinism. The verifier re-checks ROM bytes, schema names, all embedded `verification_checks`, and compares every file in `phase14_starting_state.sha256.json` against disk.

---

## 3. A1 — `$B43F` branch-level OAM/RNG ledger

**Files:** `evidence/b43f_branch_ledger.json`, `reports/B43F_OAM_RNG_ANALYSIS.md`

### 3.1 Headline results

- Routine `$B43F-$B7E1` (bank 0, room 0x2E stream order 15, last). Entry skip when `$9D < 5`.
- **Two top-level display modes:**
  - **Completion branch** (`$0527 != 0`, where `$0527 = (egg in $0599/$0598/$0597 as $30/$31 ? 1 : 0) XOR $0526`, and `$0526` latches to 1 when world x ≥ `$0670`): static 3-call display at world x `$0672/$0674/$0678`, **12 sprites / 48 bytes nominal, 0 RNG**, no state/stage updates.
  - **Normal animated path** (`$0527 == 0`): 5 draw calls (2 egg-cluster `$D7DD` + 3 nest `$D7DD`, tile `$60`) plus optional 1 falling-egg call when `$0523 != 0` → **20 sprites / 80 bytes** (24 / 96 with egg) nominal, subject to per-call right-edge partial (2 sprites / 8 bytes) and suppression (0/0).
- **Stage machine** `$051F` 1..30 (`$1F` transient reset to 1 in the same frame), indexed by `$B39E` → 15 palindromic 6-byte nest descriptors and `$B3E2` 3-byte `[mode, x_off, y]` table; `$0520` frame mask (`$48 & $0520`) gates stage advance in the non-cave region; cave region (`$9D==6 && $9C>=$10`) advances every frame except stage 2.
- **RNG:** `$FC9E` at `$B513` (stage `$0D`, 1 call), `$B542`/`$B549` (stage `$02`, 1 call on odd result, 2 calls on even result), `$B574` (stage `$1F`, 1 call). **Maximum 2 calls per frame.** Cave gating: stage `$0D` skips RNG at `$9D==6 && $9C>=$40`; stage `$02` becomes deterministic (`$0523=4`, stage `$1E`, 0 RNG) in that region. Non-consuming RNG-state read `$0A & 1` selects `$0520` for cave `$9C<$20`.
- **Falling egg:** `$0523` 1..4 selects `$B7E2` pairs `(−6,+4)`, `(−4,+4)`, `(−2,+6)`, `(0,+8)`; clears at `$0522 >= $C0`. Drawn via `$D85A` on frames with `$48 & 2`, else `$D7DD`, tile `$93`, attr 1 or `$41`.
- **Hit / player effects:** overlap requires `$1F==0`, dx ∈ [−20..+11], dy ∈ [−44..−1], `$AA==0`, `$0525==0`; hit does `$A6=$FF`, `D0C8(5)` (state 5 or `$1C`), `$AB=$F0`, `$0525=$0F`, `$03CC=$0F`, `F328(15)` (+15 meter; saturation → `$AA=1`, `$F3=$5F`, `$F5=$64`), then the stun tail calls `D0C8(5)` again, decrements `$0525`, sets `$D0=$D1=$FF`, `$CF=$1E`. 15 frames of stun; `$0525` and `$03CC` gate re-hit/other overlaps.
- **Audio:** SFX 4 via `$F98D(4)` at `$B56A` on stage `$0D`/`$02` triggers (outside cave-gated cases).
- **Interaction with other handlers:** last script handler in room 0x2E → affects the next frame's RNG consumers (T02 h5/h8, etc.) and same-frame post-script cursor consumers (odd-frame `$FC11→bank3 $B8ED`, queue/item-use); shared scratch `$0517-$0528` is exclusive to `$B43F` in room 0x2E and cleared each room entry.

### 3.2 Corrections to Phase 13 partial ledger

1. RNG max is 2/frame (not 0..4).
2. Non-cave `$48 & $0520` gating skips the whole trigger block (including RNG) on non-advance frames.
3. Cave render prefix overwrites `$0520` every frame (reads `$0A`, no RNG call).
4. Hit-frame `D0C8(5)` is called twice; `$0525` is set `$0F` then decremented to `$0E` in the same frame.
5. `$FC11` runs once per frame: even frames before T02/scripts, odd frames after.

### 3.3 Runtime evidence

D3 room 0x2E frames 7015–7299: `$9D ∈ {1,2}` → `$B43F` entry skip every frame; scratch stays 0 (285/285). No existing capture exercises the active branches; dedicated D4 natural capture proposed for Stage D (walk right in room 0x2E to `$9D ≥ 5`).

---

## 4. A2 — `$D63F` metasprite routine and descriptor inventory

**Files:** `evidence/metasprite_descriptor_inventory.json`, `reports/METASPRITE_ANALYSIS.md`

- Routine `$D63E-$D7BE` (fixed). Descriptor pointer table `$E383` (121 pointers). All 121 descriptors decode cleanly: **431 sub-descriptors**, **1,047 sprites total**, max 22 (index `$6B`); 249 inline-compact sub-descriptors (6 of them 2×2 consecutive-tile), 182 shape-pointer, 71 descriptors with flip bits, 117 with x/y offsets, **0** using bit-2 `$90` attribute offset.
- Descriptor format: stream byte 0 = chained sub-descriptor count; flags bits = V/H flip (attr bits 7/6 + step −8), has signed offsets, compact tile base `B` (1×1 `[B]` or 2×2 `[B..B+3]`), else 2-byte pointer to shape (`cols` high nibble, `rows` low nibble + row-major tiles); attr = `flags & 0xC3`; bit2 would add `$90`.
- Cursor: `$15 += 4` per emitted sprite; `$15 == 0` at entry emits nothing; wrap `$FC→$00` stops emission for the rest of the call/chain and leaves `$15=0`; per-sprite x clipping: computed 16-bit x high byte must be `$00` else sprite omitted **without cursor advance**; no y clipping (8-bit wrap).
- Placement: first x = `X + x_offset` (or `X − x_offset − 8` when H-flipped; rightmost column first), subsequent columns step ±8; first y = `Y + y_offset` (or `Y − y_offset − 8` when V-flipped; bottom row first).
- Calling convention: `A` index, `X` screen x low, `$43` screen x high ∈ {`$FF`,`$00`,`$01`}, `Y` screen y, carry = mirror-X, `$16/$17 = $E383` during gameplay.
- Target call sites:
  - **Room 0x2E `$99A2`** at `$99DD` via `$9B17`: descriptor `0x36` (`$E915`, 4×4 = 16 sprites, tiles `$B8..$C7`, flags `$02`) at world x `$0068`, y `$32`, every frame `$A5 != $1D` (not riding); 64 bytes nominal, clipped by x high byte.
  - **Room 0x2F `$9D1B`** at `$9D83` via `$9B17`: descriptor `0x6A` (`$EC8A`, 3×3 = 9 sprites, tiles `$BC..$C4`, flags `$21`, offsets −16/−16) at world x `$05EA`, y `$30` when `$0732 ∈ [2..$15]`; 36 bytes nominal. (`$0732==1` uses `$D7DD` tile `$8D` at `$05DC/$2F`.)
- All 32 call sites enumerated (9 `JSR $D63E`, 2 `JMP $D63F`, 21 `JSR $9B17`); target-room interactions with `$99A2`/`$9D1B`/`$9B17`/`$16/$17` fully documented.
- Runtime cross-check: D3 room 0x2E frames 7015–7299 have `$A5 ∈ {0,2}` → `$99A2` calls `$D63F` every frame, but cart screen x = `$0068 − camera ∈ $FE4F..$FF08` → all sprites clipped → predicted 0 sprites/0 cursor; not isolated in capture (bounded prediction).

---

## 5. A3 — Shared scratch `$0517-$052E` and A4 — death/reset

**Files:** `evidence/shared_scratch_analysis.json`, `evidence/death_reset_analysis.json`

### 5.1 A3 findings

- **Initialization (correction to Phase 13):** every room entry calls `JSR $8782` at `$84CF` (both from `$8444` room change and from respawn `$81B7 JMP $84CF`): `LDX #$18; LDA #0; loop STA $0516,X; DEX; BNE` zeroes **`$0517-$052E` exactly** (24 bytes), sets `$B1=$FA`, `$AE=0`. Cold reset (`$EE87-$EEA0`) also zeroes it. **No cross-room history dependence.** Phase 13's statement that room change does not clear `$0517-$052E` is contradicted by the code and by capture frames 4126 (all zero).
- **Layouts (all in the same 24 bytes, in stream order per frame):**
  - `$B9FA` (bank 8; room 0x11 order 2, room 0x2D order 13): 8 × 3-byte particles `[x@+0, y@+1(0=off), speed@+2]`; gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1` (else returns early, possibly zeroing `$03C5`); when active and `$03C5==0 && $AA==0` spawns via 2 RNG calls and reads `$0C`; gameplay branch `F328(1)` at high `$03C5`; reads `$A3/$B1/$03C5/$AA/$0597-$0599/$0C/$03C5/$B1`.
  - `$B252` (bank 0; room 0x11 order 5): 6 × 4-byte entities `[world_x_lo@+0, world_x_hi@+1, y@+2, anim@+3]`; `y==$C8` triggers 1 RNG per entity per frame until result bit 7 clear; fresh room zeros give first-frame x = `$01FE..$0203` (matches D1 frame 4140 exactly); frame-4363 slot 1 = x 490, y 88 (Phase 13 entity 1); overlap via `F81A`, `F328(5)`; reads RNG state `$0A` for attr.
  - `$B129` (bank 0; room 0x2F order 0): 6 × 4-byte entities with `y==0` spawn via RNG loop (`$0C` used for high byte), `F328(8)` on overlap; reads `$0A` for attr.
  - `$B43F` (bank 0; room 0x2E order 15): uses `$0517-$0528` only (18 bytes; `$0529-$052E` untouched).
- **Shared use `$B9FA`/`$B252` in room 0x11:** both target the same 24 bytes with incompatible strides (3 vs 4), `$B9FA` first each frame. In every captured room 0x11/0x2D frame (D1 275, D2 734, D3 1598 / 1291), the `$B9FA` gate evaluates to early-return (`continue=0`); `$03C5`-reset condition true in 259/718/1582/1259 frames; scratch matches `$B252` layout. The corruption path exists statically and must be modeled in stream order if a route ever enables the `$B9FA` gate in room 0x11.
- **Other rooms' handlers** (banks 0, 7, 9, 10, 11, 12) also use `$0517-$052E`; listed by address in the JSON (target rooms cannot inherit state due to `$8782`).
- **Game IR recommendation:** represent `$0517-$052E` as 24 explicit room-scoped scratch bytes zeroed on room load; execute `$B9FA/$B252/$B129/$B43F` as procedures on the shared byte array in script-stream order; make `$B1` and `$03C5` explicit variables.

### 5.2 A4 death/reset findings (static)

| Path | Trigger | Effect on `$0738-$073B` | Evidence |
|---|---|---|---|
| Cold reset | reset vector `$FFFC → $EE20` | **cleared** by `$EE87-$EEA0` RAM clear loop (pages 0 and 2..7; **page 1 skipped**; `$07FE/$07FF` saved/restored) | `EE20`, `EE87`, `FFFC` bytes verified |
| Soft-reset combo | NMI `$D4D8`: `$0D == $F0` → `JMP $EE20` | **cleared** via cold-reset path | `D4D8` bytes verified |
| In-game death/respawn | player mode `$AA` 1..`$7F` → `$AA==$80` → `$8162`: restore checkpoint `$03BF-$03C1`, `$F3=0`, `D365` DEC `$94` (life count), `JMP $84CF` | **preserved** (no write/clear; `$84CF` only clears scratch `$0517-$052E` via `$8782`; respawn skips `$84C2-$84CC` lift-state reset) | `8130`, `8159`, `8162`, `D0C8`, `D151` state scripts (6→7, 8→9), `F328`, `D365` verified |
| Game over → title/new game | `$94` underflows to `$FF`; `$EFC1` `JMP $EEC0` → title/menu (`$9EDB`, `$A127`) → `$EF14` → `$8001` new-game init → `$8444` | **preserved** statically (no RAM clear on `$EEC0` path; `$8001` explicit init list does not include `$0738-$073B`; `$F908` clears `$0712-$0719`, `$F920` fills `$074F-$076E`; ROM scan found no other page-7 clear) | `EFC1`, `EEC0`, `8001`, `F908`, `F920` verified |
| Room change | `$8444` → `$84C2-$84CC` reset (only `$03C7/$03C8/$03C9`, `$00FB/$00FC`) → `$84CF` | **preserved** | `8444`+`84C2` disassembled |

Dead-code / write scan: only handler 31 (`$BAEA-$BAF3`) and handler 3 indexed `STA $0733,X` (`$A030`; no record targets entries 5-8) write the flag window; no other page-7 bulk clear exists. Static status: **STATIC_CONFIRMED**, runtime **UNVERIFIED** (no existing capture exercises death/reset; a natural D4 capture is optional, not required because the behavior is established statically). For Game IR v0.13, the reset/death persistence rules can be represented explicitly with provenance and `runtime_verified: false`.

---

## 6. Remaining uncertainties and impact

| Item | Status | Impact on v0.13 integration |
|---|---|---|
| `$B43F` active-branch runtime observation in room 0x2E | Static complete; no capture reaches `$9D>=5` in 0x2E | Model can be built from static ledger; Stage D D4 natural capture needed before claiming runtime verification |
| `$B9FA` vs `$B252` cross-writer corruption path in room 0x11 | Statically decoded; gate never continues in existing captures | Model both writers in stream order; no runtime claim until exercised |
| Death/reset runtime confirmation | Static-confirmed; runtime unverified | Encode as static-proven persistence with `runtime_verified: false`; no MesenCE injection experiment (not needed) |
| Soft-reset combo exact button mapping (`$0D == $F0`) | Path/effect proven; button mapping not decoded | Not needed for gameplay semantics |
| Title/menu line-by-line audit for page-7 writes | ROM-wide clear-loop scan found none; spot-checked | Low risk |
| Metasprite visual identity (tiles → picture) | Not asserted; structural decoding complete | Presentation only |
| `$B9FA`/`$B252`/`$B129` full branch-level RNG ledger beyond scratch usage | Outside A1–A3 narrow scope; structure/RNG sites documented | Design stage may extend if T02/room-script coverage requires |

---

## 7. Preservation check

`python tools/game_ir/verify_phase14_static.py` → **PASS**:
- ROM SHA-256 unchanged;
- all 50 embedded verification checks `ok`;
- starting-state manifest: **8,572 files checked, 0 mismatch** (no pre-existing file modified);
- only new files under `output/semantic-model-v2/phase-14/` and `tools/game_ir/*phase14*` were created.

---

## 8. Stage A recommendations for Stage B (design)

1. Represent `$0517-$052E` as a 24-byte room-scoped scratch state array cleared on room load, with handlers `$B9FA`, `$B252`, `$B129`, `$B43F` operating on it in room-script stream order; encode `$B43F`'s stage/egg/hit state and RNG call sites exactly (max 2 calls; trigger-before-render ordering; cave gating; `$48 & $0520` gating).
2. Include `$D63F` metasprite drawing as a reusable declarative procedure using the decoded descriptor format (or precomputed descriptor data with provenance) so cursor increments, per-sprite x clipping, entry-zero and wrap rules are exact for `$99A2` (index `0x36`) and `$9D1B` (index `0x6A`).
3. Record death/reset persistence semantics explicitly: cold reset/soft-reset combo clear `$0738-$073B`; in-game death/respawn and game-over/new-game preserve them; room change preserves them; mark runtime verification status.
4. Add the `$FC11` parity rule (even: pre-script; odd: post-script) to the planned OAM/RNG execution order.
5. Plan D4 in Stage D: natural-input capture walking right in room 0x2E to `$9D>=5` (and optionally into the egg/nest region) to runtime-validate `$B43F` active branches and `$D63F` cart draw when on-screen; repeat ≥2× and verify byte-identical.
