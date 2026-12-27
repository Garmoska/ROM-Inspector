# Stage B Design Correction Report — Game IR v0.13.0

**Phase:** 14 — Stage B (design corrections only; no Stage C implementation)
**Date:** 2026-12-26
**Primary deliverable:** `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` (Revision 2)
**Supplementary file (this report):** `output/semantic-model-v2/phase-14/design/STAGE_B_CORRECTION_REPORT.md`
**Target ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged)

## 1. Files modified / created

| Action | Path | SHA-256 |
|---|---|---|
| Modified (primary deliverable) | `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` | `e92927c1a43446823dc490a60558d8609f29946c2f9c6200b3f669019166642d` (177,439 bytes) |
| Created (supplementary report) | `output/semantic-model-v2/phase-14/design/STAGE_B_CORRECTION_REPORT.md` | see §6 (this file is not self-hashed) |

No other file was created, modified or deleted. No ROM, schema, loader, runtime, test, Phase 12, Phase 13A, Phase 13 static-first or Phase 13 draft artifact was touched. Git was not initialized or used. **Stage C was not started.**

## 2. Frame-counter correction

### 2.1 Defect corrected

Revision 1 of the design placed `frame += 1` in both `nmi_tick` and the top-level `tick` else-branch, producing two increments on an ordinary gameplay tick. It also misread ROM `$DD49: LDX #$48` (immediate constant 0x48 = 72) as loading the RAM frame counter variable `$48` and proposed `oam.cursor = frame`.

### 2.2 Authoritative ownership (ROM / capture evidence)

- ROM gameplay increment site: fixed-bank NMI `$D4A1 INC $48` (RAM `$0048`), gated by `$D49D LDA $8E; BNE $D4D0`. No gameplay handler writes `$48`; handlers only read/mask it.
- `$DD49` disassembly: `A2 48 LDX #$48; 86 15 STX $15` — immediate constant **0x48 = 72**, then OAM fill from offset `$48` to `$02FF` with `$FF`. It does **not** reference RAM `$48`. Draft IR literal `oam.cursor = 72` is therefore correct (E8 reclassified REFINE → KEEP).
- Capture evidence: `$48` advances once per ordinary tick (D1 frame 4126 `$48=41`, 4363 `$48=8`, with a 14-frame freeze across one load); frozen across blocking-load ticks (D1 4127–4140; D3 7016–7030) and on the exit-resume tick (D3 7030 stays 85), resuming on the next ordinary tick (D1 4141 → 42; D3 7031 → 86). `$15` resets to 72 at D1 4139 / D3 7029 (literal constant).

### 2.3 Corrected design contract (§3.1, §3.1.1, §9)

- **Sole owner:** `nmi_tick`. Exact point: first gated action inside `nmi_tick`:
  `if system.script_mode_8e == 0 and scene.loading == 0 and loader.exit_resume == 0: frame += 1`.
- **Top-level increment removed:** the top-level `tick` procedure contains zero writes to `frame`; `sample_input → scroll_follow → player_update` no longer increments it.
- **Invariant added (normative):** “During one ordinary gameplay tick, the authoritative gameplay frame counter advances exactly once.”
- **Parity:** `frame & 1` equals `$48 & 1`; consumed at step 5 (even: pre-T02 `$FC11`), step 8 (T02 h5/h8/h9 frame masks), step 9 (`$874F` `frame & 0x3F == 0`), step 10 (`$B43F` `$48` masks, `$BEFC` `frame & 3 == 0`, handler masks), step 12 (odd: post-script `$FC11`), and `$B8ED` `((frame >> 2) & 3) | $10`.
- **`$FC11` odd-frame behaviour:** invoked at most once per gameplay tick when `$8E == 0`: even frames at step 5 (pre-T02; cursor/OAM visible to hidden secrets, T02, `$874F`, cursor-coupled RNG and scripts), odd frames at step 12 (post-script; cursor visible only to post-script steps 13–18 and end-of-frame OAM). `$076F` increments once per frame regardless of parity; wrap at `$96` resets 0 with no draw; no RNG calls.
- **Interactions verified:** ambient `$874F` timing; RNG execution order T02 → `$874F` → scripts → post-script item/queue; OAM cursor reset 0x48 (72) and helper laws; T02 and room-script ordering; post-script steps 13–18.
- **Exceptional paths verified:** loading ticks (no frame advance; D1 4127–4140, D3 7016–7030); room transitions (commit tick already advanced once; load ticks frozen; resume at D1 4141/D3 7031); exit-resume tick (no advance at tick start; D3 7030); NMI-skip tick (`nmi_tick` not called; no advance); pause/script mode `$8E != 0` (no `INC $48`); reset paths (P1/P2 clear `$48`, P3/P4/P5 preserve).
- **Whole-document frame references updated:** §0.3 (evidence rows), §0.5.1, §2.3 E8, §2.5 tally, §3.1 step 0 + loading/exit-resume paragraphs, new §3.1.1, §3.3 status note, §3.4 cursor bullet 1 and final bullet, §8.2 `oam.cursor`, §9 `nmi_tick` and top-level `tick`, §11 provenance item-use/frame order, §13 compatibility bullet, §15.1–15.3 tests/anchors, §16 U25.

## 3. Item-use dispatch table — exhaustive classification (indices 0–39)

### 3.1 ROM facts established

- Jump table at `$8C3D` has **32 entries** (`$8C3D-$8C7C`), each a bank-0 address in `$8C2F-$BACC`. Phase 13 evidence / `room_extraction.ITEM_USE_JUMP_TABLE_COUNT = 40` over-reads past the table: offset `$8C3D+64=$8C7D` is code (`$8C7D: 4C B8 EF JMP $EFB8`, the room-script return trampoline) followed by handler-1 prologue at `$8C80` (`A9 D4 85 22 ...`). Indices 32–39 are not dispatch targets.
- Dispatch (`$8C1C-$8C2C`) reads handler index from ROM T13 record byte 6 (`$F599 + 10*r + 6`; `$F8B5` prepares `$1E/$1F=$F599+10r` and `$1C/$1D=$05CD+5r`), computes `X=2*h`, and jumps through `$8C3D[X]`.
- All 64 ROM T13 records extracted (`$F599`, stride 10): handler byte values 0..31 (max 31); every index 0–31 is referenced by at least one record; indices 32–39 by none.
- All 32 in-table handler targets disassembled from ROM bank 0; shared helpers `$F84C`, `$F81A`, `$D3F4`, `$9754`, `$8C30`, `$D0C8`, `$F01C`, `$F98D`, `$F8B5` decoded. Full per-index evidence/semantics are in the design document §6.7.

### 3.2 Classification totals (each index 0–39 appears exactly once)

| Classification | Count | Indices |
|---|---:|---|
| DECODED | 30 | 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31 |
| ALIAS | 0 | — (all 32 in-table targets are distinct; no handler tail-jumps to another in-table handler) |
| STUB | 2 | 0 (`$8C2F RTS`), 4 (`$A1FC` effective no-op: dispatch sets `$95=1` at `$8BDB` before handler; handler `LDA $95; BEQ $A209; RTS`; no other call sites; body `$A209-$A28A` unreachable) |
| UNUSED | 8 | 32, 33, 34, 35, 36, 37, 38, 39 (not table entries; bytes at `$8C7D+`; no T13 record handler byte ≥32) |
| UNRESOLVED | 0 | — |
| **Total** | **40** | 0–39 |

### 3.3 Runtime-status summary

- Confirmed by natural captures D1–D3: **handler 1** (door/transition: D1/D2/D3 frames 1302 pickup and 1499 use of record 9 in room 0 — `$073D=1`, units digit 212→214, consumed) and **handler 31** (wrench: D2 frame 4844 pickup of record 2; D3 frames 6162–6187 dispatch/hit in room 0x2D — flags 0→1 at 6163, `$03E4` 212→213, consumed at 6187; failed-hitbox probe `d3_probe5` flags 0 and item consumed).
- Handler 4: effective no-op guard; D3 frames 4844–4968 show record 7 (rope) dispatched and consumed with no handler effect (body not executed).
- All other 27 decoded handlers and handler 0: `Not confirmed` (no natural-capture dispatch in D1–D3; static ROM decode only).
- Indices 32–39: `Not applicable` (not table entries).

### 3.4 Consistency checks applied to item-use/queue text

- Queue consumption model confirmed against ROM `$8AA4`/`$8BC0`: dispatch sets `$95-$98=1` and `$F2=1` before handler jump; timers increment and at 25 reset/shift slots (X=2 overwrites slot 3, X=1 moves 1→2, X=0 moves 0→1; timer X+1 restarted only when `$0598,X == 0`); failed/missed uses still consume the item; `$8C30` display-slot clear is handler-specific. Capture anchors added (D3 4844–4968, 6163–6187, d3_probe5).
- Corrected stale text: jump table “40 entries” → 32 entries; T13 handler-byte source `$F783+5r` → `$F599 + 10r + 6`; `item_use_handler_table.entry_count: 40` → `32`; “28 undecoded handlers” → exhaustive 40-row classification; §16 U18/U24 updated; §17 D4/D5 updated.

## 4. Whole-document consistency review results

| Check | Result |
|---|---|
| Exactly one ordinary frame increment per gameplay tick | **PASS** — `nmi_tick` sole owner; top-level has zero `frame` writes; invariant in §3.1.1; all `frame += 1` occurrences are the single `nmi_tick` step, its §9 obligation, or explanatory removal notes |
| No conflicting frame/parity definitions | **PASS** — `frame & 1 == $48 & 1`; parity consumers listed in §3.1.1; `$FC11` parity consistent across §3.1, §3.1.1, §3.3, §9 |
| `oam.cursor` reset consistent | **PASS** — corrected to literal 0x48 (72) per `$DD49: LDX #$48; STX $15` in §0.5.1, §2.3 E8, §3.1 step 0, §3.4, §8.2, §9, §13 |
| Consistency of `$FC11` and other frame-dependent behaviour | **PASS** — `$FC11` even/pre-T02 vs odd/post-script; `$874F`, T02 h5/h8/h9, `$B43F`, `$BEFC`, `$B8ED` masks aligned with the single tick-local `frame` |
| Exactly 40 uniquely indexed item-use entries | **PASS** — table rows 0–39 each exactly once (programmatic check: 40 rows, 40 unique, missing 0, duplicates 0) |
| Classification totals reconciled | **PASS** — DECODED 30 + ALIAS 0 + STUB 2 + UNUSED 8 + UNRESOLVED 0 = 40 |
| Item-use queue consumption / failed-use consistency | **PASS** — dispatch sets timers before handler; shift/overwrite mechanics match ROM; failed use consumption documented and capture-referenced |
| Valid section references and cross-references | **PASS** — all internal `§` references resolve to existing headings (external refs §21 holistic report and preflight §8.3 remain external); corrected §16-D2→§17-D2, §6.8→§6.7 mis-pointers |
| Evidence-backed vs inferred/hypothesis distinguishable | **PASS** — `ROM`, `CAPTURE`, `STATIC_ONLY`, `INFERENCE`, `UNRESOLVED` labels preserved; new U25 records the load-time `$48`-freeze mechanism as capture-aligned `INFERENCE` |
| `STATIC_ONLY` / `CAPTURE_CONFIRMED` statuses preserved | **PASS** — no static behaviour promoted to runtime-confirmed; handler 1/31 capture-confirmed; `$B43F`/`$D63F`/`$B9FA`/death-reset remain `STATIC_ONLY`; 27 decoded handlers remain `Not confirmed` |
| Every Phase 13 draft construct classified KEEP/REFINE/SUPERSEDE | **PASS** — §2.1–§2.4 unchanged in coverage; E8 decision corrected REFINE→KEEP with §2.5 tally updated; all schema/loader/engine/IR constructs still classified |

## 5. Remaining unresolved questions

Unchanged from design §16 (§16 items U1–U25), with these notes from this correction:
- **U25 (new):** exact ROM mechanism that suppresses `$48` increment during blocking load (NMI disable vs `$8E` vs missed vblank) not decoded; IR uses `scene.loading == 0` gate, capture-aligned (D1 4127–4140, D3 7016–7030, resume 4141/7031).
- Item-use animation/presentation consumers (`$C3/$C4` vectors, `$F01C`, animation subroutines) remain undecoded at animation-frame granularity (U18/U24); handler-level trigger/effect semantics are statically decoded for all 30 DECODED handlers.
- Open design decisions §17 D1–D8 remain for project-owner approval; no decision was silently taken in this correction.

## 6. Preservation checks and hashes

- Starting-state manifest `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json`: **8,572 files checked, 0 changed, 0 missing** (read-only SHA-256 comparison performed after edits).
- ROM SHA-256: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged).
- Accepted v0.12.0 Game IR: `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7` (unchanged).
- Stage A evidence `b43f_branch_ledger.json`: `f8d4153a90f819ee7c80f4ff6db0a8b217863d7c14b818459c632ce32e014fc0` (unchanged).
- Files modified/created by this correction (SHA-256 computed after all edits):

| Path | Bytes | SHA-256 |
|---|---:|---|
| `output/semantic-model-v2/phase-14/design/GAME_IR_V0_13_DESIGN.md` | 177,439 | `e92927c1a43446823dc490a60558d8609f29946c2f9c6200b3f669019166642d` |
| `output/semantic-model-v2/phase-14/design/STAGE_B_CORRECTION_REPORT.md` | this file | not self-hashed |

**Stage C implementation status: NOT STARTED.** Only the two design documents under `output/semantic-model-v2/phase-14/design/` were written/modified.
