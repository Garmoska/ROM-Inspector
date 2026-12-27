# Phase 7 — Multi-Room Reconstruction & Scenario Generalization: Research Report

**Classification tags:** `[STATIC]` ROM bytes/instruction analysis · `[DERIVED]` computed from static/observed evidence · `[OBS]` directly observed in a runtime artifact · `[HYP]` plausible but unvalidated · `[UNKNOWN]` not established.

**Core separation:** ROM structures determine what is written; scenario history determines when/why; temporal provenance explains every byte; runtime captures independently validate; unknowns remain unknown until evidence resolves them.

## 1. Room descriptor inventory `[STATIC]` / `[DERIVED]`

| Structure | Count | Notes |
|---|---|---|
| T01 pointers | 51 | bank 1 $8003-$8068; entry 0x32 is not a standard header |
| Normal room headers (22 bytes) | 50 | 50 rooms 0x00-0x31 |
| Descriptor tables (T08) | 13 | banks 3, 4, 5, 9; not just bank-5 $8001 |
| Room maps (bank 2) | 50 | width x 6 bytes at header[20..21] |
| Inline CHR entries | 297 | 92 unique source blocks |
| T02 script entries | 332 | 49 rooms; room 0x10 missing |
| T13 object records | 64 | 32 rooms matched |
| Exit lists | 50 | 3-byte records [x_lo,x_hi,target] terminated at threshold $FFFF |
| Scripted transitions ($A5E1) | 31 | bank 0, 13-byte records; records 0-7 have unresolved 4-byte tails |
| Statically reachable normal rooms | 49 | room 0x10 unreachable in static graph (static only, not a runtime claim) |
| Runtime observed normal rooms | 0x00 | Companion Capture 01 only |

- **Existence/reference/reachability classification** is recorded per room and per descriptor table in `room_descriptor_inventory.json`: exists in ROM, referenced by structures, referenced by room map (descriptors), statically reachable, runtime observed, runtime reachability unknown.
- **Room 0x32** remains an explicit anomaly: T01 `$8FD6` is not a 22-byte header; special-case `$8485` conditionally rewrites room ID to `$18`.
- **Descriptor tails** beyond required extents and header fields 10-11/18-19 remain `[UNKNOWN]`.

## 2. Generic CHR operation discovery `[STATIC]` / `[DERIVED]`

- All 50 normal rooms are cataloged through the same ROM-derived discovery functions (`chr_operation_discovery.py`); no room-0-specific addresses are hardcoded.
- Room-change operation counts: min 8, max 22, total 759.
- Fresh-unknown coverage range: 3776 to 7840 bytes (mean 7377.92); no room is fully known from a fresh unknown state with the room-enter loader set alone.
- Supported path operation sets: `intro_prelude` (observed room-0 prelude), `new_game_transition` ($EF14-$EF5C including $92AA/DE1C(4)/DE1C(6)/C1E3/room enter/final DE1C(4)), `room_change` (room enter only; no transition clear, no DE1C(6), no final DE1C(4)).

## 3. Room-0 regression `[OBS]` / `[DERIVED]`

| Metric | Phase 6 | Generic Phase 7 scenario |
|---|---|---|
| Operations | 31 | 31 |
| Total writes | 31648 | 31648 |
| Frame-960 known bytes | 8192 | 8192 |
| Frame-960 mismatches | 0 | 0 |
| Static field differences | — | 0 |
| Byte payload differences | — | 0 |

- Equivalent to Phase 6: **True** (operation IDs namespaced; provenance text differences documented in `room0_regression.json`).
- Runtime correlation vs Experiment A: **passed** — 31/31 sessions matched, 31648 CHR writes, 0 address/value/writer mismatches.
- Experiment A reproduces Companion Capture 01 overlaps byte-for-byte: **True**.

## 4. Room 0x0E scenario `[STATIC]` / `[OBS]` / `[HYP]`

- **Static room-change set:** 19 operations (DE1C(0..3), 6 inline entries totalling 3,936 decoded bytes with overlaps, 4 HUD slots, 5 T13 object blocks), 8,032 writes, 7,840 known bytes from unknown, 352 explicitly unknown bytes.
- **Fresh-unknown unknown ranges:** `$07F0-$081F`, `$0A90-$0ADF`, `$0C80-$0CEF`, `$0FB0-$0FFF`, `$1D00-$1D1F` (352 bytes). No reconstruction binary is emitted for this state; only `chr_ram_known_mask.room_0E_fresh_unknown.bin`.
- **Carryover from stable room 0:** 352 bytes keep prior room-0 final writers; carried state has 8,192 known bytes. The full 63-operation scenario has 47,392 writes and reproduces the room 0x0E image at frame 914 byte-identically.
- **Room 0x0E frame-914 reconstructed SHA-256:** `71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa` (match with snapshot: True).
- **Natural vs state-injected reachability:** the bounded natural-input attempt (1,750 frames) did NOT reach room 0x0E and never set visited flag $073D[0]. Experiment B used a **state-injected harness** (one-shot `emu.write` at frame 900 at `$8AE4` setting record-0 preconditions). This validates the loading mechanism only; natural gameplay reachability remains `[UNKNOWN]`.
- **Loader-path observation `[OBS]`:** under the scripted transition, the game executed $F883/$868F/$C500 and the room-enter loader set (C1E3/DE1C(0..3), C6C2 inline, 888D/8920/DEA2), without $92AA, $8001 init, DE1C(6) or final DE1C(4) — matching the modelled static `room_change` operation set. `$8444` hook was not invoked on this path.

## 5. Runtime captures and validation `[OBS]`

| Experiment | Classification | Frames | Snapshots | Result |
|---|---|---|---|---|
| A: intermediate snapshots | natural scripted input schedule (same as Companion Capture 01) | 1205 | 17 | all overlaps byte-identical; all 17 snapshot comparisons 0 mismatches (in-progress frames validated via trace-prefix state) |
| B: room 0x0E | state_injected_harness | 1000 | 32 | all 32 snapshot comparisons 0 mismatches; 63/63 sessions correlated; 0 unattributed writes |
| B: natural attempt | natural_input_attempt | 1750 | 0 | room 0x0E NOT reached; visited flag never set |

**Intermediate-state validation policy:** frames strictly inside a multi-frame operation are reported as `in_progress` by the scenario layer; the static reconstruction state contains only completed operations. For snapshot validation, an evidence-only state applies a prefix of the static decoded operation payload selected by the independent trace's per-frame write count. This never modifies the static timeline and never uses trace bytes as decoded data.

## 6. FA94 validation `[STATIC]` / `[DERIVED]` / `[OBS]`

| Category | Count | Detail |
|---|---|---|
| T11 streams structurally decoded | 18 | positive multiple of 16, destination in CHR-RAM, bank-bounded, exact consumption |
| Streams structurally decoded (incl. $82DC) | 19 | 18 T11 + nametable $82DC |
| Independently cross-checked (6502 reference) | 19 | decoded bytes + consumed bytes + lane state $20-$2F/$33 match |
| Runtime corroborated | 4 | T11 0, 1, 14 (CHR) + $82DC (nametable, non-CHR); 15 T11 streams remain runtime-unobserved |
| Synthetic retained-lane streams | 160 | 0 mismatches (reachable lane domain) |
| Synthetic zero-page-wrap cases | 61 | max 26 wrapped accesses in one stream; 0 mismatches |

- **Documented limitation:** the frozen Phase 6 decoder does not restore the persisted `$36/$37` pair from zero-page input at header-bit-1 call entry (synthetic demonstration in `fa94_stream_validation.json`). No ROM T11/$82DC stream has header bit 1, so no observed/structural stream is affected. The Phase 6 decoder was not modified.
- **Out-of-domain note:** decoder mode dispatch differs from raw 6502 only for initial `$20-$23` mode bytes outside 0..3, which the ROM routine cannot produce.

## 7. Scenario engine and provenance

- `Scenario` / `ScenarioStep` / `InputWindow` / `SnapshotTarget` / `CaptureRef` / `ReconstructionTarget`; validation rejects invalid rooms, paths, frames, visits, capture refs and over-range operation indices.
- Operation IDs are namespaced `OP-<step_id>-<KIND>-<nnn>`; repeated room visits use distinct step IDs/visit indices; collisions with carried prior operations are rejected.
- Initial state policy is explicit: `power_on_unknown`, `prior_scenario_state` (requires a documented prior timeline) or `external_anchor` (requires anchor note). Unknown bytes are never zero-initialized.
- Carryover re-applies prior operations through the unchanged `ChrRamTimeline.apply`; prior final writers remain traceable.

## 8. Semantic model migration

- Phase 7 model is derived additively from the frozen Phase 6 model: OBL-0001, OBL-0002, CL10 and EVD-0001..EVD-0026 are deep-equal; `OBL-0003` (claim `CL34`), `EVD-0027` (runtime capture, OBSERVED), `EVD-0028` (derived discovery, STRONGLY INFERRED), `EVD-0029` (verification execution, OBSERVED) are added with authority `unclassified`.
- Phase 7 schema is derived from the Phase 6 schema with additive enum extensions and the Phase 7 result-summary shape; it still validates the Phase 6 model.

## 9. Acceptance criteria snapshot

| ID | Criterion | Status |
|---|---|---|
| AC-01 | All room structures inventoried with explicit epistemic classifications | PASS |
| AC-02 | Generic discovery uses ROM-derived data, not room-0 hardcoded addresses | PASS |
| AC-03 | Generic discovery succeeds for all 50 normal rooms | PASS |
| AC-04 | Room-0 regression reproduces Phase 6 results | PASS |
| AC-05 | Phase 6 engine and protected artifacts remain unchanged | PASS |
| AC-06 | Room 0x0E static operations discovered and validated | PASS |
| AC-07 | Scenario history and carryover provenance work correctly | PASS |
| AC-08 | Runtime capture is independent from reconstruction | PASS |
| AC-09 | All known reconstructed bytes match the independent capture at validated targets | PASS |
| AC-10 | Unknown bytes remain explicit | PASS |
| AC-11 | Intermediate states validated only where independent evidence exists | PASS |
| AC-12 | FA94 validation distinguishes structural and runtime evidence | PASS |
| AC-13 | OBL-0001, OBL-0002 and CL10 preserved | PASS |
| AC-14 | Phase 7 Evidence records valid and grounded | PASS |
| AC-15 | Full test suite passes | PASS |
| AC-16 | Deterministic output checks pass | PASS |
| AC-17 | Full preservation verification passes | PASS |

## 10. Known limitations and unresolved questions

- Natural gameplay reachability of room 0x0E is NOT established (state-injected harness only).
- Only room 0 and room 0x0E have runtime validation; the other 48 normal rooms are statically cataloged only.
- Room 0x10 remains an inventory anomaly; unreachable is not claimed absolutely.
- Special rooms 0x32/0x33/0x7A-0x7F, PAL behavior, hardware timing, and other screen-specific CHR writers (DE4C raw copy, command/queue writers) are outside scope.
- 15 of 18 T11 streams are structurally + 6502-reference validated only; runtime capture of each caller remains outstanding.
- Persisted `$36/$37` aross header-bit-1 calls is unsupported by the frozen decoder (not exercised by ROM streams).

