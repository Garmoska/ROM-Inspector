# Phase 1.5 → Next Implementation Plan

**Status:** proposal only. No main ROM Inspector implementation file has been modified. Execution of any task below requires a separate explicit approval.
**Inputs:** `ANALYSIS_VALIDATION.md`, `MAPPER_AWARE_GHIDRA_DESIGN.md`, `MAPPER_AWARE_GHIDRA_EXPERIMENT.md`, `BANK_AWARE_TRACING_DESIGN.md`, `PHASE_1_5_CHECKPOINT.md`, and the scratch experiment under `output/phase-1.5-scratch/`.
**Recommended next implementation phase:** **Phase 2 — Bank-Aware Static Analysis v1** (Tasks T1–T9 below: errata + explicit address model + overlays/Ghidra driver + bank-aware trace v2 + MCP verification), followed by generalization/loader work in Phase 3.

---

## 1. Principles / constraints for implementation

1. **Preserve original evidence:** `output/analysis-run/` (report, metadata, artifacts, traces, Ghidra project) remains untouched. Corrected/bank-aware results are written to a new output directory (e.g. `output/analysis-run-v2/` or `output/bank-aware/`) with explicit references to the original run and the validation errata.
2. **Explicit address model everywhere:** every analysed code location, symbol, reference, call-graph edge, trace row and report table retains physical PRG bank, CPU address, bank-relative offset, PRG offset and ROM file offset (see `MAPPER_AWARE_GHIDRA_DESIGN.md` §1).
3. **No invented capabilities or semantics:** Ghidra API usage is limited to verified 12.1.4 APIs/behaviours; mapper facts tagged external documentation; hypotheses remain labelled.
4. **No silent cross-bank resolution:** default flat-image (bank-0) references are tagged as default/physical and never presented as resolved runtime targets. Resolved overlay references carry status/evidence.
5. **Existing tools/configuration:** use existing Ghidra 12.1.4, existing GhidraMCP extension/bridge (no config/install changes), existing FCEUX 2.8.1, existing Python environment; no new dependencies unless separately justified and approved.
6. **ROM immutability / copyright:** keep the input ROM read-only; never commit ROM-derived assets (`output/`, scratch overlays, extracted PRG, screenshots, traces are local/gitignored).
7. **Backwards-compatible, testable changes:** each task has acceptance criteria and synthetic-fixture tests; the original PoC tests remain green.

---

## 2. Ordered tasks, dependencies, acceptance criteria

### Phase 2A — Foundations: errata + mapper model + address model

#### T1. Apply validation errata in code and report generator (no changes to preserved run)
- **Depends on:** none.
- **Changes (future):**
  - `mappers.py`: mapper 71 spec corrected — remove bus-conflict claim; remove bit-4 mirroring claim; add `submapper` handling notes (0 = hardwired H/V; 1 = Fire Hawk mirroring register at `$8000-$9FFF`/`$9000-$9FFF`); add bank-number table description for `$C00A-$C019` (not bus-conflict-safe); note power-on state not specified (MAME resets bank 0); note `$E000-$FFFF` CIC stun region; note `$8000-$BFFF` outer/Fire Hawk register monitoring gap.
  - `report_generator.py`: vector table “Vector location” uses storage slots; add slot PRG/file offsets; scope Ghidra/Python instruction counts; filter Ghidra hardware xrefs by reference type (exclude/list `COMPUTED_JUMP` separately) and report genuine totals; label mapper-write value table as logged-only (frames/range) and separate boot `$FFF0/$FFF1` writes; keep the original run intact.
  - `code_analyzer.py`: rename/clarify `vectors.*.prg_offset` (slot) vs `prg_offset_in_fixed_bank` (target) or add explicit aliases; keep `fixed_bank_recursive.asm` naming; rename “bus-conflict” wording in bank-table candidate description; keep `_candidate_bank_switches` labelled heuristic.
  - `emulator_analyzer.py`: rename/expose log-only stats (`logged_value_counts`, `counted_total_writes`), frames covered by log; retain compatibility fields if needed.
  - `ghidra_scripts/NesRomExport.java` / output naming: document/rename `ghidra_fixed_bank_listing.asm` to reflect `$8000-$FFFF` coverage in future exports (do not rename existing artifact).
- **Acceptance criteria:**
  - A fresh synthetic-fixture test suite passes; new tests assert corrected mapper-71 fields and report text (no “bus conflicts”, no “bit 4 mirroring”, vector slots correct, logged-only wording, genuine xref totals).
  - Regenerated report v2 (new directory) differs from original only in documented corrections; original report byte-identical to before.
  - A machine-readable errata check/test confirms each correction ID C1–C21 is addressed.

#### T2. Introduce explicit bank-aware address model + mapper profile module
- **Depends on:** T1 (mapper spec).
- **New module (proposal):** `src/rom_inspector/bank_model.py`:
  - `Location` dataclass/dict: `physical_bank`, `cpu_address`, `bank_offset`, `prg_offset`, `file_offset`, `window` (`switchable`/`fixed`), optional `ghidra_space` (`bankNN:xxxx`).
  - Functions: `location_from_cpu(bank, cpu, mapper_spec, prg_offset_base=0x10)`; `location_from_file_offset`; `bank_windows(mapper_spec)`; `vector_slots`/`targets`; JSON serialization schema `bank_map.json`.
  - `MapperProfile` (mapper 71: bank size 16 KiB, bank count 16, bank register `$C000-$FFFF`, mask 0x0F, bus conflicts none, outer window behaviour, mirroring profile submapper 0/1, CIC region `$E000-$FFFF`).
- **Acceptance criteria:**
  - Unit tests verify formulas against known measured examples: `bank11 $BBB6 → bank_offset 0x3BB6, prg 0x2FBB6, file 0x02FBC6`; fixed `$EE73 → 0x2E73/0x3EE73/0x3EE83`; bank8 `$92B2 → 0x12B2/0x212B2/0x212C2`; NMI slot `$FFFA → 0x3FFA/0x3FFFA/0x4000A`.
  - Every produced symbol/reference/trace row can be serialized with all five fields; round-trip tests for all 16 banks × windows; invalid combos flagged.

#### T3. Static bank-switch / call-resolution analyzer (non-Ghidra foundation)
- **Depends on:** T2; uses existing `cpu6502.py`/`code_analyzer.py`.
- **New module/script (proposal):** `bank_resolver.py`:
  - Track bank state across straight-line decoded code in fixed bank and each bank overlay (immediate `LDA #imm; STA $C000-$FFFF`; table `STA $C00A,X` with known index; flag computed/indirect writes).
  - For `JSR/JMP $8000-$BFFF` sites, emit `cross_bank_resolution.json` records: caller location (5 fields), call bytes, target CPU address, resolved bank/overlay target, status (`resolved_static_immediate`, `resolved_static_table`, `ambiguous`, `unresolved`), evidence (write instruction addresses/bytes/register values), confidence.
  - Use existing fixed-bank recursive listing plus per-bank decoded entries where available; mark assumptions explicitly.
- **Acceptance criteria:**
  - For the Dizzy ROM (in a new run output): `$EE73 JSR $BBB6` resolves to bank 11 `$BBB6` with evidence `$C015←$0B`; `$EE7B JSR $B500` resolves to bank 12 `$B500` with `$C016←$0C`; `$EE6B STA $C00A` selects bank 0; known ambiguous/table sites are labelled ambiguous, not invented.
  - Synthetic 6502 fixture tests cover immediate bank select, indexed table select, ambiguous computed value, JSR vs JMP, branch path state merges.
  - Mapping output validates against T2 `bank_map.json` schema.

### Phase 2B — Ghidra bank-aware driver (proven overlay pattern)

#### T4. Implement deterministic scratch-compatible Ghidra overlay driver script
- **Depends on:** T1–T3; proven pattern from `MAPPER_AWARE_GHIDRA_EXPERIMENT.md`.
- **Changes (future):**
  - New Ghidra script(s) under e.g. `src/rom_inspector/ghidra_scripts/` (separate from original report run): `BuildBankOverlays.java` / `NesBankAnalysis.java` (or Python/Jython wrapper) implementing:
    1. fresh project import of flat32k (existing adapter path) or new bank-aware project under new output dir;
    2. overlay creation for banks 0–14 using `createInitializedBlock("bankNN", RAM:0x8000, bankBytes, 0x4000, monitor, true)` — **not** `createOverlaySpace` + `overlay=false`; scan `getBlocks()` for existence (not `getBlock(overlayAddr)`);
    3. explicit disassembly + function creation in overlays for entries/targets from T3 (and intra-bank follow-flow; auto-analysis is not overlay-aware);
    4. explicit `addMemoryReference` for resolved cross-bank calls (`bankNN:offset`, UNCONDITIONAL_CALL/JUMP, USER_DEFINED); annotate default physical refs vs resolved overlay refs; never delete/rename original PoC artifacts;
    5. export `bank_map.json`, `cross_bank_resolution.json`, overlay functions/disassembly/decompile dumps, and MCP-compatible evidence under new output dir.
  - Update `ghidra_adapter.py` (new mode/flag e.g. `--bank-aware` in later approved task) to orchestrate import → overlay driver → exports; preserve default flat mode for compatibility.
- **Acceptance criteria:**
  - In a new run directory: 15 overlay blocks exist; `bank11_FUN_bbb6` disassembled (206-address body) and decompiled; `bank08_FUN_92b2` disassembled (240-address body) and decompiled; `$EE73` has default physical ref + explicit `bank11::bbb6` ref; call graph includes both; automatic analysis exclusion is documented (driver does explicit work).
  - Re-running the pipeline is deterministic/idempotent (existing project handling, overlay conflicts handled).
  - Original `output/analysis-run` remains untouched.

#### T5. MCP integration verification with bank-aware project
- **Depends on:** T4.
- **Changes (future):**
  - Add a documented helper (e.g. CLI subcommand/script) to start/stop the **existing** GhidraMCP backend on the new project without changing MCP configuration (reuse `StartGhidraMcpBackend.java` pattern; stop file). Do not modify GhidraMCP installation.
  - Capture/verify MCP queries: `list_segments`, `read_memory("bankNN:xxxx")`, `get_function_by_address`, `search_functions_by_name`, `disassemble_function`, `decompile_function_by_address`, `get_xrefs_to/from`, `get_function_calls` for `bank11:bbb6` / `bank08:92b2`.
  - Ensure sidecar `bank_map.json` is consulted to enrich MCP results with PRG/file offsets (MCP outputs only overlay-qualified addresses).
- **Acceptance criteria:**
  - Documented helper starts/stops cleanly; port 8080 closed after stop; no MCP config modification.
  - Regression test/scripted checklist reproduces the Phase 1.5 MCP queries with expected function names, body sizes, xrefs (both default physical + resolved overlay edge), and overlay-qualified address formatting (`bank11:bbb6` input, `bank11::bbb6` output).
  - Report clearly states auto-analysis limitation and decompiler call-rendering limitation (if still present).

### Phase 2C — Bank-aware runtime tracing v2

#### T6. Implement FCEUX Lua bank-aware tracer v2 + Python postprocessor
- **Depends on:** T2 (address model/mapper profile), T3/T4 (resolution sidecar for cross-checking).
- **Changes (future):**
  - Extend/replace generated Lua capture script (`emulator_analyzer.py` template or new module) per `BANK_AWARE_TRACING_DESIGN.md`: mapper-profile constants; active bank state machine; hooks for `$C000-$FFFF`, `$8000-$BFFF`, `$9000-$9FFF`; uncapped per-region/per-value counters; mapper-write events (raw/effective, bank before/after, region, flags); execution events with frame, cycle, PC, active bank, bank-relative/PRG/file offsets, opcode bytes (joined from PRG in Python or direct if verified), registers in bounded windows; initial-bank assumption in header; bounded dense/ring capture modes; optional watchpoints.
  - Python postprocessor: join opcode bytes/address mapping from PRG copy; validate bank state (static/dynamic join); produce `bank_trace_header.json`, `bank_trace_events.ndjson`, `bank_trace_summary.json`, `cross_bank_runtime_evidence.json` (linking to `cross_bank_resolution.json`).
  - Bus-conflict framework: mapper profile `bus_conflict_model` (`none` for 71; `and` generic); log raw/effective.
- **Acceptance criteria:**
  - Existing PoC still runs unchanged by default; new mode is opt-in/versioned.
  - Trace tests/checks pass: frames 620–621 `$92B2/$92B5` events show `active_bank=8`, opcode bytes `AE0220`/`10FB`; frame 20 `$C015←$0B` then `$EE73 JSR $BBB6` then `$BBB6` exec with `active_bank=11`, prg `0x2FBB6`, file `0x02FBC6`, opcode `A220`; bank 12 `$B500` similar; boot `$FFF0/$FFF1` events flagged `E000-FFFF`/`cic_region`; counters sum equals full-run total; no cap misreporting.
  - Performance within acceptable bounds for 1,200-frame run (measure; tune window sizes); deterministic output ordering.

### Phase 2D — Tests, report v2, documentation

#### T7. Tests and fixtures for bank-aware features
- **Depends on:** T1–T6.
- **Changes (future):** extend `tests/` with synthetic fixtures for:
  - bank model formulas/round-trip; mapper profile (71 submapper 0/1, conflict profiles);
  - bank-switch resolver (immediate, table, ambiguous, JMP, paths);
  - report generator errata (vector slots, xref filtering, logged-only stats, mapper notes);
  - Ghidra adapter/overlay driver unit-level where feasible (mock command construction) + optional integration test when Ghidra present (skip with reason if absent);
  - Lua script render assertion for bank-tracking hooks/fields; trace postprocessor fixtures (NDJSON rows → opcode join/address mapping/bank assertions).
- **Acceptance criteria:** all existing 79 tests + new tests pass; no test relies on copyrighted ROM; optional Ghidra/emulator integration tests skip gracefully if tools absent.

#### T8. Generate corrected/bank-aware report v2 and update README
- **Depends on:** T1–T7.
- **Changes (future):**
  - Run full bank-aware pipeline on the Dizzy ROM into a new output directory; generate a v2 report that includes errata, corrected counts, bank-aware address tables, cross-bank resolution evidence, runtime bank trace verification, Ghidra overlay/MCP experiment summary, limitations.
  - Update `README.md` with new mode/CLI flags/artifacts; document original report preservation.
- **Acceptance criteria:**
  - v2 report contains all required sections from the PoC spec plus corrections; all links resolve; `metadata.json` includes bank map/resolution/trace outputs; original report/artifacts unchanged.
  - README instructions reproduce both legacy and bank-aware runs.

#### T9. Phase 2 review checkpoint
- **Depends on:** T1–T8.
- **Deliverable:** concise review of v2 results, regression status, remaining limitations, go/no-go recommendation for Phase 3 (custom mapper-aware loader / broader mappers / audio-level-gameplay work).
- **Acceptance criteria:** measured evidence for all corrected claims; no unresolved high-severity risk without documented mitigation.

### Phase 3 (later, not part of Phase 2 approval)

- **T10. Custom mapper-aware Ghidra loader/extension** (if overlay/decompiler limitations become blocking): iNES/NES 2.0 import + overlay blocks + bank-resolution analyzer; evaluate removing physical bank-0 snapshot to fix decompiler call rendering; set overlay block permissions as needed; compare with script-driver approach.
- **T11. Generalize mappers/bank layouts**: mapper 0/2/3/4/71/232 profiles; bus-conflict models; tests with synthetic/homebrew ROMs.
- **T12. Graphics/audio/level/gameplay investigations** as separate approved research tasks (not covered here).

---

## 3. Risks and mitigations

| Risk | Likelihood / Impact | Mitigation | Acceptance check |
|---|---|---|---|
| Overlay blocks ignored by auto-analysis | Certain (measured) / High if relied upon | Driver performs explicit `DisassembleCommand`/`CreateFunctionCmd`; report states auto-analysis limitation | T4 acceptance: overlay functions/instructions exist from explicit driver |
| Default physical references persist; decompiler shows physical call target | Certain (measured) / Medium-High | Tag default vs resolved edges; sidecar `cross_bank_resolution.json`; verify runtime with trace; evaluate removing physical bank-0 block in Phase 3 T10 | T3/T4 report and T5 MCP outputs show both edges and labels; T6 trace confirms executed bank |
| Bank resolution via heuristics wrong on computed/indirect switches | Medium / High | Conservative statuses (`ambiguous`/`unresolved`), evidence fields, runtime trace cross-check; never silently resolve | T3 synthetic tests; T6 runtime mismatch reporting |
| `getBlock(overlayAddress)` fall-through / wrong `createOverlaySpace` pattern | Certain if naive / Medium | Use proven `createInitializedBlock(name, RAM:$8000, ..., overlay=true)`; scan blocks; verify bytes/isOverlay after creation | T4 checks; unit/integration test |
| Overlay blocks read-only (`r--`) or other API restrictions affect analysis | Unknown / Medium | Test `setExecute`/permissions in T4; if needed adjust or document limitation | Documented result; functions/decompiler still work |
| MCP address format / tool differences | Low-Medium / Medium | Verified `"bankNN:xxxx"` input; normalize outputs; regression checklist; no config changes | T5 checklist passes |
| Runtime tracer overhead / FCEUX Lua API behavior (registerwrite on `$8000-$BFFF`, memory.readbyte, frame label) | Medium / Medium | Bounded dense windows + ring/flush; static opcode join avoids Lua ROM reads; verify callbacks early in T6 | Performance measurement + T6 acceptance checks |
| Log/stats truncation/misreporting repeats | Low-Medium / High | Uncapped counters, separate `logged`/`counted`, explicit frame coverage; tests assert sums | T6/T7 tests |
| Existing artifacts accidentally overwritten | Low / High | New output directory, read-only original run, immutable ROM hash check; tests/CI check original hashes | T8 acceptance; SHA checks |
| Mapper/board variant errors (Aladdin CCU outer register, Fire Hawk mirroring, other mappers) | Medium / Medium | Profile-driven mapper table; external docs cited; monitor `$8000-$BFFF` writes in tracer; flag variant assumptions | T6 logs `$8000-$BFFF` events; validation doc sources |
| Scope creep into full game reconstruction | Medium / Medium | Tasks limited to static/trace bank-aware analysis; no audio/level semantics; Phase 3 separate approval | Review against T1–T9 acceptance |

---

## 4. Suggested order and rough effort (for planning only; no implementation started)

| Order | Task | Rough effort | Blocking? |
|---|---|---|---|
| 1 | T1 errata code/report generator | 0.5–1 day | no |
| 2 | T2 bank model + mapper profile | 0.5–1 day | T1 |
| 3 | T3 bank resolver + resolution JSON | 1–2 days | T2 |
| 4 | T4 Ghidra overlay driver + adapter mode | 1–2 days | T1–T3 |
| 5 | T5 MCP verification helper/checklist | 0.5 day | T4 |
| 6 | T6 FCEUX bank-aware tracer v2 + postprocessor | 1–2 days | T2–T4 |
| 7 | T7 tests/fixtures | 0.5–1 day (alongside) | T1–T6 |
| 8 | T8 report v2 + README | 0.5–1 day | T1–T7 |
| 9 | T9 review checkpoint | 0.5 day | all |

---

## 5. Recommended next implementation phase

**Recommendation: approve and execute Phase 2 — “Bank-Aware Static Analysis v1” (T1–T9) as one bounded phase**, with the following minimal first milestone:

1. **T1 + T2** — correct mapper-71/report errors and establish the five-field address model + mapper profile.
2. **T3 + T4 + T5** — bank resolver + overlay driver producing `bank11_FUN_bbb6`/`bank08_FUN_92b2` linkage and verified MCP queries in a new output directory.
3. **T6** — bank-aware FCEUX tracer v2 verifying runtime bank 8/bank 11 and closing the “writes vs physical bank” gap.
4. **T7–T9** — tests, v2 report, review checkpoint.

Do not start Phase 3 (custom loader/extension or game-specific research) until Phase 2 results are reviewed and separately approved.

---

## 6. Traceability to Phase 1.5 findings

| Phase 1.5 finding | Planned action |
|---|---|
| C1–C4 mapper-write log/count ambiguity | T1 wording/metadata fixes; T6 uncapped counters + per-region/value stats |
| C5–C6 instruction count scope/listing naming | T1 report fixes; maintain region split in v2 |
| C7–C9 vector slot/target confusion | T1 report fix; T2 vector slot model |
| C10–C11 94 xrefs incl. 17 computed jumps | T1 Ghidra xref export filter/reporting |
| C12–C19 mapper 71 corrections / instrumentation gaps | T1 mapper spec; T2 profile; T6 monitor `$8000-$BFFF`/`$9000-$9FFF`/`$C000-$FFFF` regions |
| C20–C21 indirect bank evidence / trace gaps | T6 active-bank tracer + verification tests |
| Overlay API pitfalls/findings | T4 driver using proven pattern; tests; documented limits |
| Overlay MCP support verified | T5 regression checklist + sidecar address model integration |

---

## 7. Files expected to change in Phase 2 (after separate approval)

Existing main implementation files (not modified in Phase 1.5):

- `src/rom_inspector/mappers.py` — mapper 71 facts/submappers/profile.
- `src/rom_inspector/report_generator.py` — vector table, xref filtering, scoped counts, mapper-write wording, bank-aware sections.
- `src/rom_inspector/code_analyzer.py` — vector field naming, bank-table wording, hooks for bank resolver.
- `src/rom_inspector/binary_analyzer.py` — address-space/bank mapping helpers alignment with T2 (if needed).
- `src/rom_inspector/ghidra_adapter.py` — bank-aware overlay mode + sidecar exports (legacy default preserved).
- `src/rom_inspector/emulator_analyzer.py` — generated Lua v2 bank-aware tracer + trace postprocessor (legacy default preserved).
- `src/rom_inspector/ghidra_scripts/` — new overlay/bank-aware export scripts (existing scripts preserved).
- `tests/` — new synthetic tests/fixtures.
- `README.md` — document v2/bank-aware mode.

New (proposed): `src/rom_inspector/bank_model.py`, `src/rom_inspector/bank_resolver.py`, trace postprocessor module, new tests.

No changes to: `output/analysis-run/` original artifacts, `output/analysis-run/ghidra/projects` original project, Ghidra installation, GhidraMCP installation/configuration, Ghidra MCP bridge configuration, FCEUX portable installation, input ROM.
