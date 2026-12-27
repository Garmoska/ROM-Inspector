# ROM Inspector — Phase 2 Final Report: Bank-Aware Static Analysis v1

Date: 2026-12-21
Scope: mapper 71 submapper 0 (Codemasters / Camerica), target ROM *The Fantastic Adventures of Dizzy (USA)
(Aladdin Compact Cartridge) (Unl)*, NES 2.0, 256 KiB PRG (16 × 16 KiB banks), CHR-RAM 8 KiB, vertical mirroring.

## 1. Summary

Phase 2 implemented the approved bank-aware analysis pipeline in small, testable increments and ran it into a
**new** output directory (`output/analysis-run-v2/`) using `--bank-aware --graphics --static --emulator`.
The original PoC run (`output/analysis-run/`), the Phase 1.5 scratch/evidence (`output/phase-1.5-scratch/`,
`docs/phase-1.5/`, `PHASE_1_5_*.md`) and the input ROM were left untouched.

- Original ROM SHA-256 after all runs: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged;
  `metadata.json` records `rom_hash_unchanged: true`).
- All 9 pipeline stages in the v2 run completed with status `ok`.
- Test suite: **103 passed** (79 existing tests unchanged + 24 new Phase 2 synthetic tests).
- No new dependencies were installed; no Ghidra or MCP configuration was modified.
- The temporary GhidraMCP headless backend used for verification was stopped and port 8080 confirmed closed.

## 2. Deliverables

| Deliverable | Location |
|---|---|
| Corrected bank-aware report v2 | `output/analysis-run-v2/ROM_ANALYSIS_REPORT.md` |
| Canonical address model + mapper profile data | `output/analysis-run-v2/bank_map.json` |
| Static cross-bank resolution | `output/analysis-run-v2/cross_bank_resolution.json` |
| Ghidra overlay exports + decompilations | `output/analysis-run-v2/ghidra/export/ghidra_bank_*.json`, `decompile_*.c` |
| Bank-aware runtime trace artifacts | `output/analysis-run-v2/traces/bank_trace_{raw.txt,events.ndjson,header.json,summary.json}`, `cross_bank_runtime_evidence.json` |
| MCP verification | `output/analysis-run-v2/ghidra/mcp/mcp_verification.json` and `.md` |
| Machine-readable run metadata | `output/analysis-run-v2/metadata.json` |
| Updated README | `README.md` |
| Pre-modification backup | `output/phase-2-work/backup-src/20261221-215709/` |

## 3. Changed files

### New source modules

| File | Purpose |
|---|---|
| `src/rom_inspector/mapper_profile.py` | `MapperProfile` for mapper 71 submapper 0 (`bank_value_mask=0x0F`, no bus conflicts, hardwired header mirroring, `$E000-$FFFF` CIC region, initial-bank assumption, provenance separated into measured facts / external docs / hypotheses) |
| `src/rom_inspector/address_model.py` | Canonical five-field `AddressRecord` (physical bank, CPU address, bank-relative offset, PRG offset, ROM file offset) and `AddressTranslator`; bank map / vector slots |
| `src/rom_inspector/bank_resolver.py` | Fixed-bank CFG bank-state propagation, immediate/table/indexed/CIC write recognition, conservative callee summary, statuses `CONFIRMED`/`INFERRED`/`AMBIGUOUS`/`UNRESOLVED`, evidence/assumptions |
| `src/rom_inspector/bank_trace.py` | Bank-aware FCEUX trace postprocessor: joins active bank + PC with PRG opcode bytes and five-field addresses; verification cases; static/dynamic site join; observation classes |
| `src/rom_inspector/bank_report.py` | Report sections for address model, resolution, Ghidra overlays/MCP verification, trace, toolchain/limitations/feasibility additions |
| `src/rom_inspector/ghidra_scripts/NesBankOverlayAnalysis.java` | Ghidra overlay driver: creates `bank00`–`bank14` overlays, explicit disassembly/functions/references/comments for resolved sites, preserves default physical references, exports JSON + decompilations |

### Modified existing files

| File | Change |
|---|---|
| `src/rom_inspector/mappers.py` | Corrected mapper 71 notes (no bus conflicts, no bit-4 mirroring, submapper 0 hardwired, CIC region, bank table, provenance) |
| `src/rom_inspector/ghidra_adapter.py` | Bank-aware headless driver, resolution-site TSV export, canonical address enrichment of Ghidra exports |
| `src/rom_inspector/emulator_analyzer.py` | Bank-aware Lua instrumentation (active bank, mapper writes with region/flags, BEXEC records, watchpoints, raw trace output) and postprocessing hook |
| `src/rom_inspector/report_generator.py` | Errata corrections (vector storage slots, log-only mapper-write wording, computed-jump artifact filtering, mapper-71 wording) and Phase 2 report blocks |
| `src/rom_inspector/cli.py` | `--bank-aware` flag; `bank_model` and `bank_resolution` stages; bank-aware Ghidra/emulator wiring |
| `README.md` | Phase 2 usage, outputs, tests count, updated limitations |

`src/rom_inspector/code_analyzer.py` was backed up before implementation but not modified.

### New tests

`tests/test_address_model.py`, `tests/test_mapper_profile.py`, `tests/test_bank_resolver.py`, `tests/test_bank_trace.py`,
`tests/test_bank_aware_cli.py` — all synthetic fixtures only (synthetic NES 2.0 mapper-71 and iNES NROM ROMs, synthetic
trace lines).

## 4. Results (v2 run on Dizzy)

### Canonical model and mapper profile

- 16 PRG banks indexed 0–15, each 16 KiB; bank 15 fixed at `$C000-$FFFF`, banks 0–14 overlays `bank00`–`bank14`.
- Example: bank 11 `$BBB6` → bank offset `0x3BB6`, PRG offset `0x2FBB6`, file offset `0x02FBC6`.
- Vector storage slots (`$FFFA/$FFFC/$FFFE`) are reported separately from targets.

### Static bank-state propagation (T3–T5)

21 cross-bank/indirect sites found in the decoded fixed bank:

| Status | Count |
|---|---|
| CONFIRMED | 14 |
| INFERRED | 0 |
| AMBIGUOUS | 1 (`S016_EF9F`, `JSR $865F`) |
| UNRESOLVED | 6 (including indirect jumps `JMP ($00C3)` at `S019_EFB5`, `JMP ($001C)` at `S020_F4AC`) |

Required static cases resolved CONFIRMED: `S004_EE73` `JSR $BBB6` → bank 11 `$BBB6`; `S005_EE7B` `JSR $B500` → bank 12
`$B500`. Unresolved/ambiguous sites are preserved without speculative targets. `INFERRED` sites use documented modelling
assumptions (e.g. reset bank 0, table-loaded values).

### Ghidra overlay analysis (T4–T5)

- 15 overlay blocks created (`bank00`–`bank14`, `$8000-$BFFF`, read-only `r--`) via the Phase 1.5 verified
  `createInitializedBlock(..., overlay=true)` pattern.
- 14 resolved sites processed: 14 targets explicitly disassembled, 14 overlay functions created, 14 explicit
  `USER_DEFINED` references added; 7 AMBIGUOUS/UNRESOLVED sites skipped and preserved.
- Default physical `PRG_32K` references preserved alongside overlay references (e.g. `$EE73` has both `RAM:bbb6`
  DEFAULT and `bank11::bbb6` USER_DEFINED).
- Measured decompiler limitation: `decompile_FUN_ee69_before.c` and `_after.c` are textually identical;
  `FUN_bbb6(` remains, `bank11_FUN_bbb6` is not adopted by the caller decompilation. Overlay functions themselves
  decompile successfully (22 decompilation files).
- MCP verification (existing bridge, read-only backend): **verified_with_notes**. `get_program_info`, `list_segments`,
  `read_memory("bank11:bbb6")`, `get_function_by_address("bank11:bbb6")`, `decompile_function_by_address("bank11:bbb6")`,
  `bank12:b500`/`bank08:92b2` reads, `get_xrefs_from("ee73")`/`("ee7b")`, `get_xrefs_to("bank11:bbb6")` and
  `get_function_calls("ee69")` all corroborate the overlay representation (41 caller callee entries including overlay
  targets).

### Bank-aware FCEUX trace v2 (T6)

- 56,846 events total; 45,213 bank-qualified EXEC events; 11,581 mapper-write events (matches full-run counter, no cap,
  no truncation); 0 other-window (`$8000-$BFFF`) writes; 0 address-mapping mismatches; 0 illegal opcodes.
- Banks observed in EXEC: 0 (423), 8 (472), 11 (958), 12 (16), 15 (43,344). Mapper writes: 11,500 in `C000-DFFF`,
  81 in `E000-FFFF` (CIC region flagged).
- Required verification cases:

| Case | Status | Evidence |
|---|---|---|
| bank 11 `$EE73→$BBB6` | **runtime_verified** | `$C015←0x0B` (bank 0→11); EXEC `$BBB6` bank 11, opcode `A220`, PRG `0x2FBB6`, file `0x02FBC6`, frame 20 |
| bank 12 `$EE7B→$B500` | **runtime_verified** | `$C016←0x0C` (bank 11→12); EXEC `$B500` bank 12, opcode `A200`, PRG `0x33500`, file `0x033510`, frame 20 |
| bank 8 `$92B2` | **runtime_verified** | EXEC `$92B2` bank 8, opcode `AE0220`, PRG `0x212B2`, file `0x0212C2`, frame 620 |

- Static/dynamic join: `S003_D50B`, `S004_EE73`, `S005_EE7B` → `matches_static_target`; other confirmed sites
  `not_observed_in_trace_windows`; AMBIGUOUS/UNRESOLVED sites make no runtime bank claim.
- Direct observations (active bank in BEXEC/BWATCH, BMAP/BOTHER writes) are separated from inferred initial bank state
  (bank 0 reset assumption).

## 5. Tests

```text
python -m pytest -q   # 103 passed
```

Coverage added: address translation/round-trips/vectors/bank map; mapper-71 profile and unsupported mapper error;
resolver (direct, indexed, CIC-region, fixed-bank non-sites, $8000 non-bank writes, branch merge AMBIGUOUS, indirect
JMP/unknown write UNRESOLVED, reset assumption INFERRED, table-loaded INFERRED, JSON schema); bank-aware trace parsing,
opcode enrichment, verification, mismatch detection, malformed lines, static/dynamic join, Lua rendering; CLI
`--bank-aware` outputs/report/errata and graceful skip for unsupported mappers.

## 6. Unresolved issues / limitations

1. Static resolver is deliberately conservative: after calls into switchable code whose bank effects are unknown, bank
   state becomes TOP (`S011`–`S014` UNRESOLVED); indirect bank stores (`STA (zp),Y`) are not modelled; no computed jump
   table resolution (`S019`, `S020`).
2. `S016_EF9F` remains AMBIGUOUS; one candidate (`bank 0`) is shown only as a candidate, not as a resolved target.
3. Ghidra auto-analysis does not populate overlays; explicit driver commands are required. The decompiler does not
   adopt explicit cross-bank call targets in caller pseudocode.
4. MCP view differences recorded in `mcp_verification.json`: `get_function_by_address("bank11:bbb6")` reports 67 bytes
   vs the driver export's 206-byte body; `get_xrefs_to("bank12:b500")` returns only the default reference while
   `get_xrefs_from("ee7b")` returns both; the saved project contains 46 additional auto-named `FUN_bank11__*` functions
   beyond the 14 driver-created overlay functions.
5. Dense EXEC windows are bounded and open at fixed frames; 11 CONFIRMED sites were not observed in those windows (no
   runtime claim made). Watchpoint log entries are capped at 50 per watch (52 logged of 652 hits); full-run mapper
   counters are uncapped.
6. Bank-aware support is intentionally limited to mapper 71 submapper 0; no other mapper families, gameplay, audio,
   level reconstruction, or custom Ghidra extension were added.

## 7. Recommended next phase

**Phase 3 (recommended): bank-aware coverage and semantic resolution hardening** — keep the same single-mapper scope
and evidence discipline:

1. Extend the static resolver with indirect-store tracking, per-bank callee summaries from decoded bank entry points,
   and jump-table resolution for `JMP ($xxxx)` dispatch, to reduce the 6 UNRESOLVED / 1 AMBIGUOUS sites.
2. Add a controller-selectable trace mode (target-bank PC watchpoints / longer window budget) so more of the 14
   resolved sites can be corroborated at runtime without flooding the event buffer.
3. Investigate the Ghidra saved-project vs script-export function differences and add a reproducible bank-aware call
   graph export; evaluate a mapper-aware Ghidra loader/extension only if it can be delivered without changing the
   existing MCP configuration.
4. Keep original PoC/Phase 1.5/v2 artifacts versioned side by side (new output directories only).
