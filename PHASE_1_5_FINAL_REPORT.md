# Phase 1.5 Final Report — Validation and Mapper-Aware Ghidra Experiment

**Date:** 2026-12-21
**Status:** Phase 1.5 completed within the approved boundaries. Existing implementation, original report/artifacts, existing Ghidra project, MCP configuration and input ROM were not modified; the scratch MCP backend was stopped and port 8080 is closed.

---

## 1. Scratch experiment results (actual, measured)

### Overlay creation API (Ghidra 12.1.4)

- The working pattern is `Memory.createInitializedBlock("bankNN", RAM:$8000, bankBytes, 0x4000, monitor, true)`. It created 15 overlay spaces/blocks `bank00`–`bank14` at `bankNN::8000`–`bankNN::bfff`, `isOverlay=true`, with correct PRG bank bytes.
- `createOverlaySpace()` alone only creates an empty, unused space; `overlay=false` throws `MemoryConflictException: Part of range (8000, bfff) already exists in memory`.
- `Memory.getBlock(overlayAddr)` falls through to the physical `PRG_32K` block when no overlay block exists — the first probe hit this pitfall (evidence retained in `output/phase-1.5-scratch/evidence/00_summary_attempt1_fallthrough.txt`).

### Bank-11 `$BBB6` (primary test)

- `bank11:bbb6` bytes `A2 20 BD 98 BC 95 00 E8 D0 F8 8E 00 20 8E 01 20…` disassemble correctly as `LDX #$20; LDA $BC98,X; STA $00,X; INX; BNE $BBB8; STX $2000; STX $2001; JSR $BCA3…`; physical `$BBB6` (bank-0 snapshot) is `00 85 91…` (`BRK`/data).
- `bank11_FUN_bbb6` created with body `bank11::bbb6`–`bank11::bddc` (206 addresses); Ghidra decompiled it successfully (`decompileCompleted=true`); overlay-local calls resolved inside `bank11` (e.g. `JSR $BCA3` → `bank11::bca3`).

### Bank-8 `$92B2` (secondary test)

- `bank08:92b2` = `AE 02 20 10 FB…` → `LDX $2002; BPL $92B2`, matching the existing runtime trace at frames 620–621; physical `$92B2` holds different bank-0 bytes.
- `bank08_FUN_92b2` body is 240 addresses and decompiles.

### Default vs explicit cross-bank references

- Before: `$EE73` had only the default reference `→ bbb6 (RAM, DEFAULT)`; physical `FUN_bbb6` has body size 1; `FUN_ee69` callees included only RAM functions.
- After `addMemoryReference($EE73, bank11::bbb6, UNCONDITIONAL_CALL, USER_DEFINED, 0)`: both references coexist (`bbb6` RAM/DEFAULT and `bank11::bbb6`/USER_DEFINED); call graph contains both `FUN_bbb6@bbb6` and `bank11_FUN_bbb6@bank11::bbb6`; `FUN_ee69` decompilation is **unchanged** (still renders `FUN_bbb6();`).

### Auto-analysis with overlays present before analysis

- All 15 overlays ended with **0 instructions and 0 functions**; `$EE73` still linked only to physical `$BBB6`; no overlay callees.
- Explicit scripted disassembly/function creation is mandatory.

### Existing Ghidra MCP bridge

- Accepted `"bank11:bbb6"` (responses format `bank11::bbb6`) with no config change.
- Verified:
  - `get_program_info`: `function_count=158`, `memory_size=279040`, `max_address=bank14::bfff`.
  - `list_segments`: 18 blocks (ZERO_PAGE, STACK, PRG_32K + 15 overlay blocks); overlay blocks `r--`, physical `PRG_32K` `rwx`.
  - `read_memory`: `bank11:bbb6` returns `a2 20 bd 98…`; `bank08:92b2` returns `ae 02 20 10 fb…`.
  - `get_function_by_address`/`search_functions_by_name`: finds `bank11_FUN_bbb6` and `bank08_FUN_92b2`.
  - `disassemble_function`: 92 instructions total for `bank11_FUN_bbb6`.
  - `decompile_function_by_address`: succeeds for both overlay functions.
  - `get_xrefs_to/from`: both default and explicit edges at `$EE73`; intra-overlay xref `bank11::bbc6 → bank11::bca3`.
  - `get_function_calls`: both physical and overlay callees; overlay intra-bank callees.
- Captured responses: `C:\Leonov\rom-inspector\output\phase-1.5-scratch\mcp\mcp_overlay_test_results.md`.

---

## 2. Generated documents

| Document | Path |
|---|---|
| Analysis validation / errata | `C:\Leonov\rom-inspector\docs\phase-1.5\ANALYSIS_VALIDATION.md` |
| Mapper-aware Ghidra design | `C:\Leonov\rom-inspector\docs\phase-1.5\MAPPER_AWARE_GHIDRA_DESIGN.md` |
| Ghidra experiment evidence | `C:\Leonov\rom-inspector\docs\phase-1.5\MAPPER_AWARE_GHIDRA_EXPERIMENT.md` |
| Bank-aware tracing design | `C:\Leonov\rom-inspector\docs\phase-1.5\BANK_AWARE_TRACING_DESIGN.md` |
| Implementation plan | `C:\Leonov\rom-inspector\docs\phase-1.5\IMPLEMENTATION_PLAN.md` |

Scratch workspace (scripts, projects, logs, evidence, MCP captures): `C:\Leonov\rom-inspector\output\phase-1.5-scratch\`.

---

## 3. Unresolved technical limitations

- Ghidra auto-analysis ignores overlay blocks entirely; a bank-aware driver must explicitly disassemble, create functions and add references.
- Default physical bank-0 references persist; explicit cross-bank references add a second call-graph edge but the decompiler still renders the physical target (`FUN_bbb6()`). The physical bank-0 `$8000-$BFFF` snapshot remains an ambiguity source.
- Overlay blocks are created with `r--` permissions; whether changing permissions affects analysis/decompiler behavior was not tested.
- Ghidra/MCP exposes overlay-qualified addresses, not PRG/file offsets; a `bank_map.json` sidecar carrying the five-field address model is required.
- Decompiler artifacts remain (unknown calling convention, `uStack`/register noise, unreachable-block warnings; bank-08 warnings label `RAM,0x93xx`).
- Existing runtime artifacts cannot directly prove active bank (only indirect bank-8/bank-11 evidence); writes to `$8000-$BFFF` and frames 898–1200 were not logged, and mapper-write value frequencies are capped-log only.
- Mapper-71 corrections are documented as open errata (no bus conflicts, no bit-4 mirroring; bank-number table; power-on/reset assumption), not yet applied to code/report.
- The Aladdin CCU PCB identification is external documentation; `$8000-$BFFF` outer-register behavior remains unmonitored for this ROM.

---

## 4. Recommended next implementation phase

**Phase 2 — Bank-Aware Static Analysis v1** (detailed as T1–T9 in `IMPLEMENTATION_PLAN.md`), requiring separate explicit approval:

1. **T1–T2:** apply documented errata in `mappers.py`/report generator and implement the explicit five-field address model + mapper profile (`bank_model.py`).
2. **T3–T5:** static bank-switch/`JSR` resolver, Ghidra overlay driver using the proven creation pattern with explicit disassembly/function creation/references, and MCP verification/helper with sidecar mapping.
3. **T6:** FCEUX bank-aware tracer v2 (active bank per instruction, opcode bytes, mapper-write regions/counters, bus-conflict framework) — verify bank 8 `$92B2` and bank 11 `$EE73→$BBB6` directly.
4. **T7–T9:** synthetic tests, corrected/bank-aware report v2 in a new output directory (original preserved), review checkpoint.

Phase 3 (custom mapper-aware loader/extension, broader mappers, audio/level/gameplay work) should wait until Phase 2 results are reviewed.

---

## 5. Verification summary

- Input ROM SHA-256 unchanged: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
- Original `output/analysis-run/` report, metadata, artifacts and existing Ghidra project untouched (timestamps unchanged).
- Original PoC source files untouched.
- Scratch MCP backend stopped; port 8080 verified closed; only the pre-existing `ghidra-mcp.exe` bridge process remains.
- All experimental files are confined to `output/phase-1.5-scratch/`; Phase 1.5 documents are confined to `docs/phase-1.5/`.
