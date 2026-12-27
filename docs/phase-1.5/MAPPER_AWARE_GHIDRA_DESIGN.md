# Mapper-Aware Ghidra Representation — Architecture and Design

**Status:** Phase 1.5 design proposal based on the installed Ghidra 12.1.4 API, the scratch overlay experiment (`MAPPER_AWARE_GHIDRA_EXPERIMENT.md`) and the corrected mapper-71 facts (`ANALYSIS_VALIDATION.md`).
**Scope:** design for a future implementation phase. No main ROM Inspector source file was modified.

Evidence labels: **[Measured]** = observed in scratch Ghidra experiment or existing artifacts; **[API verified]** = signature/docs checked in Ghidra 12.1.4 via `javap`/API docs; **[External docs]** = NESdev/MAME/FCEUX documentation; **[Proposal]** = design decision not yet implemented.

---

## 1. Requirements and the explicit address model

The approved architectural requirement is that **every analysed code location retains**:

1. Physical PRG bank number (0–15; plus region tag `fixed` for bank 15 at `$C000-$FFFF`).
2. CPU address (16-bit 6502 address, e.g. `$BBB6`).
3. Bank-relative offset (`CPU address - window base`: `$8000-$BFFF` → `cpu - $8000`; `$C000-$FFFF` → `cpu - $C000`).
4. PRG-ROM offset (byte offset in the extracted PRG payload).
5. Original ROM file offset (`PRG offset + 0x10`, since the NES 2.0 header is 16 bytes and no trainer exists).

### 1.1 Formulas (mapper 71, 16 × 16 KiB PRG banks, 0x10-byte header)

| Location type | Bank | CPU address | Bank-relative offset | PRG offset | ROM file offset |
|---|---|---|---|---|---|
| Switchable window (bank *b* ∈ 0..14) | *b* | `$8000 + o` | `o` (`0x0000..0x3FFF`) | `b × 0x4000 + o` | `0x10 + b × 0x4000 + o` |
| Fixed bank (bank 15) | 15 | `$C000 + o` | `o` (`0x0000..0x3FFF`) | `0x3C000 + o` | `0x3C010 + o` |
| Vector table slot | 15 | `$FFFA/$FFFC/$FFFE` | `0x3FFA/0x3FFC/0x3FFE` | `0x3FFFA/0x3FFFC/0x3FFFE` | `0x4000A/0x4000C/0x4000E` |

**Note on CPU address ambiguity:** a CPU address in `$8000-$BFFF` is only meaningful together with the active physical bank. `$BBB6` in bank 11 (`file offset 0x02FBC6`) and `$BBB6` in bank 0 (`file offset 0x003BC6`) are different code/data. Every exported symbol, reference, disassembly line, trace event and AI query result must carry the physical bank or an equivalent overlay-space qualifier.

### 1.2 Worked examples [Measured]

| Description | Physical bank | CPU address | Bank-relative offset | PRG offset | ROM file offset |
|---|---|---|---|---|---|
| Caller `JSR $BBB6` in `FUN_ee69` | 15 (fixed) | `$EE73` | `0x2E73` | `0x3EE73` | `0x3EE83` |
| Target `bank11_FUN_bbb6` | 11 | `$BBB6` | `0x3BB6` | `0x2FBB6` | `0x02FBC6` |
| Bank 0 physical `$BBB6` (`BRK`/data) | 0 | `$BBB6` | `0x3BB6` | `0x03BB6` | `0x003BC6` |
| Bank 8 vblank poll `$92B2` | 8 | `$92B2` | `0x12B2` | `0x212B2` | `0x212C2` |

The mapping must be emitted as a machine-readable sidecar (proposed name: `bank_map.json`) alongside any Ghidra/MCP results, because Ghidra function records and MCP responses expose only overlay-qualified addresses, not PRG/file offsets **[Measured]**.

---

## 2. Verified Ghidra 12.1.4 capabilities

Checked via `javap` against the installed `SoftwareModeling.jar`/`Base.jar`/`Decompiler.jar`, Ghidra API docs, and the scratch experiment.

### 2.1 API signatures [API verified]

- `Program.createOverlaySpace(String overlaySpaceName, AddressSpace baseSpace) → ProgramOverlayAddressSpace`
  - Exceptions: `DuplicateNameException`, `LockException`, `IllegalStateException`, `InvalidNameException`.
  - `Program.renameOverlaySpace`, `Program.removeOverlaySpace` exist.
- `Memory.createInitializedBlock(String name, Address start, InputStream is, long length, TaskMonitor monitor, boolean overlay)` (plus byte-fill, `FileBytes`, uninitialized, bit-mapped, byte-mapped variants all with an `overlay` boolean).
  - API docs: a physical-space start address with `overlay=true` forces creation of a new unique overlay address space; a start address already in an overlay space creates the block in that space (per docs — see actual 12.1.4 behaviour in §2.2).
- `MemoryBlock.isOverlay()`; `MemoryBlock.getStart()/getEnd()/getSize()`.
- `OverlayAddressSpace`: `OV_SEPARATER = ":"`, `isOverlaySpace()`, `getOverlayedSpace()`, `getPhysicalSpace()`, `getOverlayAddress(Address)`, `translateAddress(...)`, `contains(long)`, `getOverlayAddressSet()`.
- `AddressFactory.getAddress(String)` parses space-qualified addresses; GhidraMCP's `parseAddress()` is exactly `program.getAddressFactory().getAddress(text.trim())` **[Measured, GhidraMCP source]**.
- `ReferenceManager.addMemoryReference(Address from, Address to, RefType type, SourceType source, int opIndex)`.
- `DisassembleCommand(Address start, AddressSetView restrictedSet, boolean followFlow)` and `CreateFunctionCmd(String name, Address entry, AddressSetView body, SourceType source)` exist and are usable from a GhidraScript/Jython script/Java extension.
- `DecompInterface.openProgram(Program)` / `decompileFunction(Function, int, TaskMonitor)` work on overlay functions **[Measured]**.
- Ghidra docs warnings: “Use of overlays during analysis has limitations that must be considered”; avoid adding overlay blocks to an already-analyzed overlay space; analysis references from an overlay block prefer staying in that overlay space when a block exists at the referenced offset.

### 2.2 Actual 12.1.4 behaviour measured in the scratch experiment

| Finding | Measured behaviour | Evidence |
|---|---|---|
| Overlay block creation pattern | `createInitializedBlock(<overlayName>, RAM:$8000, stream, 0x4000, monitor, true)` created an overlay address space **named after the block** (`bank11`), block at `bank11::8000`–`bank11::bfff`, `isOverlay=true`, bytes from the supplied PRG bank | `evidence/00_summary.txt`, `evidence/matrix_output.txt` |
| `createOverlaySpace` alone | Creates an empty overlay address space; it is **not** the space used when a block is subsequently created with `overlay=true` — that creates a *new* space named after the block, leaving the pre-created space empty (observed as orphan `tA::` next to `tA_blk::`) | `evidence/matrix_output.txt` (Test A) |
| `overlay=false` | `MemoryConflictException: Part of range (8000, bfff) already exists in memory` when overlapping `PRG_32K`; also failed for an overlay address at free range `0000-3FFF` and for `createUninitializedBlock` with `overlay=false` | `evidence/matrix_output.txt` (Tests B, C) |
| Block creation with physical start + `overlay=true` | Works without pre-creating an overlay space; space named after the block | `evidence/matrix_output.txt` (Test D) |
| Overlay existence check pitfall | `Memory.getBlock(overlayAddress)` returned the physical `PRG_32K` block (`isOverlay=false`) when no overlay block existed at that address; checking that returned value skipped overlay creation and all reads fell through to the bank-0 snapshot. Correct check: iterate `getBlocks()` and test `block.isOverlay()` / `block.getStart().getAddressSpace().getName()` | `evidence/00_summary_attempt1_fallthrough.txt` |
| Address syntax | `AddressFactory.getAddress("bank11:bbb6")` accepted (single colon input); address string formats as `bank11::bbb6`; `getName()` = `bank11` | `evidence/00_summary.txt` |
| Overlay block permissions | Overlay blocks created via `createInitializedBlock` report permissions `r--` (read-only) via MCP `list_segments`, whereas physical `PRG_32K` is `rwx` | `output/phase-1.5-scratch/mcp/mcp_overlay_test_results.md` |
| Auto-analysis with overlays present before analysis | After a full `analyzeHeadless` import with 15 overlay blocks created in `-preScript`: **0 instructions and 0 functions in every overlay**; `$EE73` still only linked to physical RAM `$BBB6`; no overlay callees in `FUN_ee69` | `evidence/09_auto_analysis_overlays.txt` |
| Explicit overlay disassembly | `DisassembleCommand(bank11:bbb6, null, true)` applied; instructions produced; follow-flow from overlay addresses stays in the same overlay (`bank11::bbc6 JSR → bank11::bca3`) | `evidence/03_disasm_bank11_bbb6.txt`, MCP xrefs |
| Explicit overlay functions | `CreateFunctionCmd("bank11_FUN_bbb6", bank11:bbb6, null, USER_DEFINED)` created `bank11_FUN_bbb6` body `bank11::bbb6`–`bank11::bddc` (206 addresses); `bank08_FUN_92b2` body 240 addresses | `evidence/00_summary.txt` |
| Decompiler on overlay functions | `decompileCompleted=true` for both functions; C output references overlay data (`UNK_bank11__bdea`) and intra-overlay helper calls; bank08 output has unreachable-block warnings labelled with `RAM,0x93xx` | `evidence/05_decompile_bank11_bbb6.c`, `evidence/06_decompile_bank08_92b2.c` |
| Default cross-bank reference | `$EE73` initially has one reference to physical `bbb6` space `RAM`, type `UNCONDITIONAL_CALL`, source `DEFAULT`; physical function `FUN_bbb6` body size 1 (`00` = BRK) | `evidence/00_summary.txt` |
| Explicit cross-bank reference | `addMemoryReference($EE73, bank11::bbb6, UNCONDITIONAL_CALL, USER_DEFINED, 0)` returned a reference to `bank11::bbb6`. Both references then coexist from `$EE73`; `FUN_ee69.getCalledFunctions()` contains both `FUN_bbb6@bbb6 (RAM)` and `bank11_FUN_bbb6@bank11::bbb6`; calling-functions of the overlay function contains `FUN_ee69` | `evidence/00_summary.txt` |
| Decompiler after explicit reference | `FUN_ee69` decompilation before and after adding the overlay reference is **textually identical** (still calls `FUN_bbb6();`), i.e. the decompiler retains the default physical call target | diff of `07_decompile_FUN_ee69_before.c` vs `08_decompile_FUN_ee69_after.c` |
| MCP overlay support | Existing GhidraMCP bridge accepted `"bank11:bbb6"` and returned overlay-qualified addresses (`bank11::bbb6`), overlay blocks in `list_segments`, overlay functions in `get_function_by_address`/`search_functions_by_name`, disassembly/decompilation of the overlay function, xrefs and call graph including both physical and overlay edges | `mcp/mcp_overlay_test_results.md` |

### 2.3 Implications

1. Overlays are a **viable representation** for per-bank content, symbols, functions, disassembly, decompilation and MCP queries.
2. **Overlays alone do not solve cross-bank control flow.** Ghidra's auto-analysis ignores overlay blocks entirely (0 instructions/functions) and fixed-bank `JSR/JMP` targets in `$8000-$BFFF` continue to resolve to the physical bank-0 snapshot. Even an explicit overlay reference adds an edge to the call graph but does not replace the default physical reference in decompiler output.
3. The bank-aware layer must be an **explicit scripted analysis driver** that (a) creates overlay blocks, (b) resolves bank state at each call site, (c) disassembles/creates functions in the correct overlay, and (d) records both physical/default and resolved overlay edges with confidence/status metadata.

---

## 3. Recommended architecture (Option A: overlays + bank-aware script driver + sidecar map)

### 3.1 Program layout [Proposal; informed by measured behaviour]

Single Ghidra Program (one project under a dedicated new project directory):

| Region | Ghidra space / block | Content | Notes |
|---|---|---|---|
| `$0000-$00FF` | physical `RAM` / `ZERO_PAGE` (uninitialized) | CPU zero page | existing processor-spec block |
| `$0100-$01FF` | physical `RAM` / `STACK` (uninitialized) | CPU stack | existing processor-spec block |
| `$8000-$BFFF` (analysis) | 15 overlay spaces `bank00`..`bank14`, each one initialized overlay block `$8000-$BFFF` (16 KiB) from PRG banks 0..14 | switchable PRG window per bank | created with measured pattern; do not rely on `createOverlaySpace` + `overlay=false` |
| `$C000-$FFFF` | physical `RAM` / initialized block (fixed bank 15) | fixed PRG bank 15 + vector table | keep physical `ram` addresses for fixed bank; optionally namespace `fixed` |
| physical `$8000-$BFFF` | remaining physical block from flat import (bank 0 snapshot) | baseline bank-0 content | **Known ambiguity source:** default JSR refs go here. Two design variants: (i) keep it for backwards compatibility and mark its targets as “default physical (bank 0 snapshot)”; (ii) in a future loader build a fixed-bank-only physical block so unresolved window targets are visibly unmapped. Experiment kept it and proved both refs coexist. |
| `$2000-$2007`, `$4000-$4017` | optional named uninitialized/label blocks in physical RAM | PPU/APU/IO register documentation | not required for overlay experiment; useful for symbols/comments; verify block creation does not conflict with existing RAM |
| `$C00A-$C019` | label/comment in fixed bank | bank-number table `00..0F` | annotate as data table, not bus-conflict table |

Every overlay block has exactly one 16 KiB block in this design (sufficient for mapper 71); each overlay address `bankNN:xxxx` maps directly to PRG bank NN at offset `xxxx`.

### 3.2 Namespace/symbol convention [Proposal]

- Overlay functions: name prefixed with bank, e.g. `bank11_FUN_bbb6`, or a Ghidra namespace `BANK11` containing `FUN_bbb6`; the experiment used prefixed names (`bank11_FUN_bbb6`, `bank08_FUN_92b2`) successfully and they were unambiguous via MCP `search_functions_by_name`.
- Auto-generated labels remain patterns like `SUB_bank11__bca3`, `UNK_bank11__bdea` when Ghidra creates overlay symbols; the bank name is embedded by Ghidra's overlay address formatting.
- Fixed-bank functions keep existing names (e.g. `FUN_ee69`) in physical RAM space; their addresses are unambiguous in `$C000-$FFFF`.
- No semantic naming is invented; names remain address/bank-based unless supported by evidence.

### 3.3 Bank-aware resolution driver [Proposal, partially demonstrated]

A script (Java GhidraScript or a loader/analyzer extension later) should run after project creation/import:

1. **Create overlays** for banks 0..14 using the proven `createInitializedBlock(name, RAM:$8000, bytes, 0x4000, monitor, true)` pattern; verify bytes and `isOverlay()`; avoid the `getBlock(overlayAddr)` fall-through pitfall.
2. **Decode/resolve the switchable bank state** for call sites. For mapper 71 (this ROM): bank register written at `$C000-$FFFF`, bits 0-3 (low nibble); no bus conflicts; bits 4-7 ignored; table at `$C00A-$C019` used with `STA $C00A,X`/`STA $C00A+n`. The driver should:
   - identify writes in fixed-bank and already-resolved bank code (`LDA #imm; STA abs` with `abs ∈ $C000-$FFFF`, `STA $C00A,X` indexed table patterns, indirect/computed values flagged ambiguous);
   - track the most recent decisive bank write along straight-line code/basic blocks before each `JSR/JMP $8000-$BFFF`;
   - resolve call targets to `bankNN:offset` when the bank value is statically known; classify unresolved/ambiguous sites (data-dependent bank, path-dependent state, indirect JMP, table-driven dispatch).
3. **Populate overlays:** for each resolved target/entry, run `DisassembleCommand(overlayAddr, null, true)` and `CreateFunctionCmd(..., USER_DEFINED)`; follow flow stays inside the overlay for intra-bank branches/calls (measured). Intra-bank references/function bodies are created by Ghidra; cross-bank calls from overlay code into fixed bank/register addresses resolve normally (e.g. RAM/zero-page targets like `SUB_0020` were observed as RAM targets).
4. **Add explicit cross-bank references** at call sites (`ReferenceManager.addMemoryReference` with `RefType.UNCONDITIONAL_CALL`/`UNCONDITIONAL_JUMP`, `SourceType.USER_DEFINED`) pointing to the overlay address. Mark the call site with a comment/annotation containing bank value, source of evidence and confidence. Keep the default physical reference visible but explicitly tag it as “flat-image default (bank-0 snapshot)”.
5. **Export mapping and resolution results** to sidecars:
   - `bank_map.json` — for every bank/location/function/symbol: physical bank, CPU address, bank-relative offset, PRG offset, file offset, Ghidra space-qualified address, role (switchable/fixed), mapper register provenance.
   - `cross_bank_resolution.json` — per call site: caller address, call instruction, raw bytes, target CPU address, resolved bank, resolved overlay address, status (`resolved_static_immediate`, `resolved_static_table`, `ambiguous`, `unresolved`), evidence (static write instruction address/bytes; optional runtime trace reference), timestamp/tool version.
6. **Never trust auto-analysis in overlays:** measured to produce 0 instructions/functions in overlays; the driver must perform overlay disassembly/function creation explicitly. If future Ghidra versions add overlay-aware analysis, the driver should detect/adapt.

### 3.4 Decompilation / cross-bank call rendering limitation [Measured]

- Overlay function decompilation works and uses overlay-qualified symbols.
- Adding an explicit overlay reference at `$EE73` does **not** change `FUN_ee69` decompiler output: it still calls physical `FUN_bbb6()` (bank 0 snapshot). The call graph/MCP responses show both edges.
- Consequences for AI-assisted analysis:
  - Treat decompiled calls from fixed bank into `$8000-$BFFF` as **ambiguous/default** unless the call target has been resolved; consult `cross_bank_resolution.json` and the overlay reference / runtime trace.
  - For reliable decompilation of cross-bank calls, future implementation options: (a) post-process decompiler output / annotate; (b) remove or relocate the physical bank-0 window block and rely on explicit references (to be tested); (c) build a mapper-aware loader/analyzer extension that controls flow; (d) analyze each bank in a separate Program (fallback). None is implemented yet.
- Decompiled overlay functions retain known 6502 decompiler artifacts: `uStack0000` stack/register noise, unknown calling convention, `func_0x...`/`SUB_bank11__...` naming, unreachable-block warnings (bank08 warnings mention `RAM,0x93xx` even for overlay addresses).

### 3.5 Mapper metadata and hardware variant notes

- Mapper-71 spec in the future implementation must match the validated facts (see `ANALYSIS_VALIDATION.md` §5): no bus conflicts; bank select `$C000-$FFFF` low 4 bits; submapper 0 hardwired H/V mirroring; Fire Hawk submapper 1 separate `$8000-$9FFF` mirroring register; `$E000-$FFFF` CIC stun latch (A0); `$C00A-$C019` bank-number table; writes to `$8000-$BFFF` reserved for CCU outer/Fire Hawk variants and not observed in this run.
- The Aladdin CCU single-game mapping (4-bit inner register) is externally documented PCB behaviour; the ROM header declares mapper 71/submapper 0, consistent with it.

### 3.6 MCP integration implications [Measured + Proposal]

- Existing GhidraMCP accepted overlay addresses in the form `"bank11:bbb6"` (single colon); responses format them as `"bank11::bbb6"`. Tools tested successfully: `get_program_info`, `list_segments`, `read_memory`, `get_function_by_address`, `search_functions_by_name`, `disassemble_function`, `decompile_function_by_address`, `get_xrefs_to`, `get_xrefs_from`, `get_function_calls`.
- `get_program_info` reports `memory_size` including overlay blocks (279,040 bytes in the experiment), `function_count` including overlay functions (158), `max_address` `bank14::bfff`.
- `list_segments` lists overlay blocks (permissions `r--` after creation; physical `PRG_32K` `rwx`).
- No new MCP tooling or configuration is required to query overlay programs; the existing bridge works unchanged. AI prompts must use space-qualified addresses for `$8000-$BFFF` targets and must consult the bank map sidecar for PRG/file offsets.
- The GhidraMCP `get_function_xrefs`/`get_function_calls` and `get_xrefs_*` return both the default physical reference and explicit overlay references; consumers must distinguish them by `to`/`target` space and reference source (MCP JSON currently exposes target string and function names; source field may need to come from the exported sidecar or a future export).

---

## 4. Alternatives assessment

| Option | Description | Evidence / status | Pros | Cons | Recommendation |
|---|---|---|---|---|---|
| **A. Overlays in one Program + scripted driver + sidecar** | 15 bank overlay spaces at `$8000-$BFFF`; fixed bank physical; explicit references; JSON mapping | Overlay creation, disassembly, decompilation, MCP verified in scratch experiment; auto-analysis ignored overlays; explicit ref coexists but decompiler unchanged | Single program; MCP sees overlays/blocks/functions; decompiler works on overlay functions; address model explicit via sidecar | Needs explicit disassembly/function creation; cross-bank flow must be resolved by script; default physical refs remain; decompiler call rendering unresolved; overlay blocks read-only | **Recommended for next implementation phase**, with scripted driver and explicit “default vs resolved” metadata |
| B. Per-bank separate Programs | One Program per bank window (+ fixed bank) or bank+fixed pairs | Not tested in Phase 1.5 | Standard analysis behavior; no overlay quirks; clean decompiler per bank | MCP backend serves one program at a time; cross-bank call graph must be stored externally; duplicates fixed bank; awkward interactive AI use | Fallback for per-bank static exports/batch analysis |
| C. Custom mapper-aware loader/extension | iNES/NES 2.0 loader + analyzer extension creating overlays/blocks and auto-resolving bank switches | Not implemented; highest effort | Cleanest long-term: import ROM directly, bank-aware flow/refs, one workflow | Development effort, extension build/deploy; needs rigorous validation; more scope than a PoC | Recommended as later phase after script prototype |
| D. Synthetic banked address space / custom 6502 variant | Extend address space so bank is part of address (e.g. bank bits in high address bits) | Not implemented | One unified address space; no separate overlay resolution for intra-bank references | Requires custom SLEIGH/pspec processor variant; non-standard 6502 addressing; may break decompiler/analysis assumptions; larger risk | Not recommended now |
| E. Hybrid | Option A interactive program + bank-aware JSON/exports + optional per-bank Program exports | A relies on JSON sidecar already; B untested | Pragmatic; keeps MCP working; sidecar guarantees explicit address model; fallback if decompiler resolution becomes blocking | Two representations to keep consistent | Combine with A; produce per-bank exports as evidence/QA |

**Why not "overlays only"?** Measured: auto-analysis produced 0 overlay instructions/functions, default fixed-bank calls still target physical bank 0, and an explicit reference did not change decompiler call rendering. A bank-aware driver is mandatory.

---

## 5. Outstanding design/verification items (for implementation phase)

1. Decide whether the physical `PRG_32K` block should keep the bank-0 snapshot at `$8000-$BFFF` or the import should map only the fixed bank `$C000-$FFFF` physically (leaving window targets unmapped until resolved). Test whether removing physical bank-0 content changes decompiler call rendering of `FUN_ee69`.
2. Test whether overlay block permissions can be set executable/read-write as appropriate (currently `r--`) and whether that affects analysis/decompiler.
3. Test creating additional blocks in an existing overlay space (passing an address in an existing overlay space to `createInitializedBlock` with `overlay=false`/`true`) if future mappers need split ranges in one overlay.
4. Formalize the bank-resolution state machine for non-trivial code paths (branches, bank switch tables, bank value computed in registers/stack) and thresholds for `resolved` vs `ambiguous`.
5. Decide whether to represent the 16 KiB bank-ID byte (bytes 0x00 at bank offsets 0..14 hold 00..0E) as data/header or code; Ghidra overlay blocks begin at `$8000` (offset 0 = bank-ID byte); entries after it (`$8001`) are code. The driver must not misdecode the bank-ID byte as code; current bank 11 routine at `$BBB6` is unaffected, but entry-point discovery must account for it.
6. Decide how to expose the sidecar bank map to Claude/AI queries: MCP responses give overlay addresses + offsets; `bank_map.json` supplies PRG/file offsets and bank identity; possibly add a future extension tool or include mapping in the report.
7. Cross-bank calls into `$C000-$FFFF` from overlay code: test whether Ghidra reference/flow from overlay to physical fixed bank works as expected (observed `SUB_0020` into RAM/zero-page, and calls from overlay code to fixed-bank routines in `bank08_FUN_92b2` callees like `FUN_fa45@fa45` (RAM) — these are target addresses in `$C000-$FFFF`/RAM and resolved in physical space, which is correct for fixed bank; verify for all overlay functions).
8. Keep the original analysis run untouched; produce a new versioned output directory for bank-aware results and cross-reference both reports.

---

## 6. Summary

- **Representation:** single Ghidra 12.1.4 Program with 15 overlay blocks (`bank00`..`bank14`) at `$8000-$BFFF` created via `createInitializedBlock(..., overlay=true)`; fixed bank 15 physical at `$C000-$FFFF`; explicit sidecar `bank_map.json` carrying bank/CPU/bank-offset/PRG-offset/file-offset for every location.
- **Analysis:** scripted bank-aware driver that resolves `$C000-$FFFF` bank writes, disassembles/creates functions in the right overlays, and adds explicit cross-bank references while flagging default physical references and unresolved/ambiguous sites. Auto-analysis and the decompiler do not resolve cross-bank flow automatically.
- **MCP:** existing bridge works with overlay addresses (`bank11:bbb6`), overlay blocks, functions, disassembly, decompilation, xrefs and call graph — verified end-to-end.
- **Fallback:** per-bank Programs or later custom mapper-aware loader if overlay limitations (decompiler call resolution, physical bank-0 ambiguity) become blocking.
