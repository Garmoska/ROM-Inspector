# Mapper-Aware Ghidra Experiment — Evidence and Results

**Date:** 2026-12-21.
**Scratch location:** `C:\Leonov\rom-inspector\output\phase-1.5-scratch\` (all experimental scripts, projects, logs and evidence are confined here; original `output/analysis-run/` artifacts and Ghidra project untouched).
**Tools:** existing Ghidra 12.1.4 (`C:\Leonov\ghidra_12.1.4_PUBLIC`), existing GhidraMCP extension + bridge, JDK used by Ghidra; no new dependencies, no configuration changes.

Evidence classes: **[Measured]** = observed in this experiment; **[External docs]** = NESdev/MAME/FCEUX documentation; **[Hypothesis]** = interpretation.

---

## 1. Inputs and setup

Copied from existing run outputs into scratch (hashes verified equal) **[Measured]**:

| Scratch input | Size | SHA-256 |
|---|---|---|
| `extracted/dizzy.prg` (full PRG payload) | 262,144 B | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| `extracted/dizzy_flat32k.bin` (32 KiB flat image: bank 0 + bank 15) | 32,768 B | `a054bab5e0bd4e19de2ca390b8f48c227192d1e319cbdeec7329abc870f06d17` |
| `extracted/image_mapping.json` | — | copy of existing mapping sidecar |
| `scripts/StartGhidraMcpBackend.java` | — | copy of existing PoC script (used only inside scratch) |

Scratch projects created with a fresh import/analysis of `dizzy_flat32k.bin` using `-processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 -loader-blockName PRG_32K`:

- `projects/OverlayProbe` — baseline analysis, then `OverlayProbe.java` postScript: overlay creation, content checks, explicit disassembly/function creation, decompilation, cross-bank reference tests, MCP serving.
- `projects/OverlayMatrix` — `OverlayMatrix.java`: API creation-combination matrix.
- `projects/OverlayAuto` — `-preScript CreateOverlays.java` (overlays created before auto-analysis) + `-postScript ReportOverlayAnalysis.java` (checks what the analyzer did).

Scratch scripts (all in `output/phase-1.5-scratch/scripts/`): `OverlayProbe.java`, `OverlayMatrix.java`, `CreateOverlays.java`, `ReportOverlayAnalysis.java`, `StartGhidraMcpBackend.java` (copy).

Key logs: `logs/01_import_analyze_stdout.log`, `logs/02_overlay_probe_stdout.log`, `logs/04_matrix_probe_stdout.log`, `logs/05_mcp_backend_stdout.log`, `logs/06_auto_overlay_stdout.log`.

---

## 2. Experiment A — overlay block creation API matrix

Script `OverlayMatrix.java` on a fresh analyzed flat image (`evidence/matrix_output.txt`):

| Test | Call pattern | Result [Measured] |
|---|---|---|
| A | `ov = createOverlaySpace("tA", RAM)`; `createInitializedBlock("tA_blk", ov.getAddress(0x8000), bank11_bytes, 0x4000, monitor, true)` | **OK.** Block `tA_blk` created in a **new overlay space named after the block** (`tA_blk`), `start=tA_blk::8000`, `end=tA_blk::bfff`, `isOverlay=true`. The pre-created empty space `tA` remained unused (`tA::` present in space list). Bytes at block start: `0B 8D 3F 05…` (bank 11); bytes at `tA_blk:bbb6`: `A2 20 BD 98 BC…` (correct bank 11). |
| B | `createOverlaySpace("tB", RAM)`; `createInitializedBlock("tB_blk", tB:0000, bank11, 0x4000, monitor, false)` | **FAILED:** `ghidra.program.model.mem.MemoryConflictException: Part of range (0000, 3fff) already exists in memory.` (even at a free range) |
| C | `createOverlaySpace("tC", RAM)`; `createUninitializedBlock("tC_blk", tC:8000, 0x4000, false)` | **FAILED:** `MemoryConflictException: Part of range (8000, bfff) already exists in memory.` |
| D | `createInitializedBlock("tD_blk", RAM:8000, bank11, 0x4000, monitor, true)` without pre-creating a space | **OK.** Created overlay space `tD_blk` containing block `tD_blk` at `tD_blk::8000`–`tD_blk::bfff`, `isOverlay=true`. |

**Conclusion:** in Ghidra 12.1.4 the working pattern for an overlay block is `Memory.createInitializedBlock(<overlayName>, RAM:$8000, InputStream, 0x4000, TaskMonitor, true)`. The resulting overlay address-space name equals the block name. `overlay=false` conflicts with the physical memory map; `createOverlaySpace` alone only creates an empty overlay space and is not the space used by the `overlay=true` block creation. `ProgramOverlayAddressSpace`/`Memory.createInitializedBlock` throw `MemoryConflictException` as shown; no silent fallback occurred.

### 2.1 Pitfall found in the first probe run (evidence retained)

The first `OverlayProbe` run used `mem.getBlock(overlayAddress)` to decide whether an overlay block already existed. That call returned the physical `PRG_32K` block (`isOverlay=false`) at `$8000`, so the script skipped creation of all overlay blocks. Reads from `bank11:bbb6` then returned the bank-0 snapshot bytes (`00 85 91 A9…`) and disassembly/function creation at `bank11:bbb6` had no effect; the function ended up as a physical thunk (`thunk_FUN_fff9`). Full output: `evidence/00_summary_attempt1_fallthrough.txt`.

**Lesson [Measured]:** do not use `Memory.getBlock(overlayAddress)` as an overlay existence test (it falls back to the physical block when no overlay block exists). Iterate `Memory.getBlocks()` and check `block.isOverlay()` / `block.getStart().getAddressSpace().getName()`.

---

## 3. Experiment B — `OverlayProbe` on fresh scratch project

Command (from scratch): `analyzeHeadless.bat projects OverlayProbe -process dizzy_flat32k.bin -noanalysis -scriptPath scripts -postScript OverlayProbe.java extracted\dizzy.prg evidence -log logs\02_overlay_probe.log`.

Result: exit 0; script completed; headless log `REPORT: Save succeeded for processed file: /dizzy_flat32k.bin`. Full output: `evidence/00_summary.txt`; decompilation/disassembly files `evidence/03`–`08`.

### 3.1 Overlay creation and layout [Measured]

15 overlay spaces/blocks `bank00` … `bank14` created via the pattern above, each:

- `createInitializedBlock(bankNN, RAM:8000, bank NN bytes, 0x4000, monitor, true)`
- `block=bankNN`, `space=bankNN`, `isOverlay=true`, `start=bankNN::8000`, `end=bankNN::bfff`, `size=16384`
- `bank11` space: `getName()='bank11'`, `toString()='bank11::'`
- Address parsing: `AddressFactory.getAddress("bank11:bbb6")` → `bank11::bbb6` (space `bank11`); `"bank08:92b2"` → `bank08::92b2` (space `bank08`).
- Final spaces: `[RAM:, OTHER:, bank00::, …, bank14::]`; blocks: `ZERO_PAGE`, `STACK`, `PRG_32K` (physical, RAM) + 15 overlay blocks.

### 3.2 Content verification [Measured]

| Address | Bytes (32 / 16) | Interpretation |
|---|---|---|
| `bank11:bbb6` | `A2 20 BD 98 BC 95 00 E8 D0 F8 8E 00 20 8E 01 20 20 A3 BC 84 13 A5 16 29 BF C9 BF D0 0C A9 0F 85` | Bank 11 code: `LDX #$20; LDA $BC98,X; STA $00,X; INX; BNE $BBB8; STX $2000; STX $2001; JSR $BCA3; …` |
| physical `$BBB6` (RAM / `PRG_32K`, bank-0 snapshot) | `00 85 91 A9 00 85 92 A9 01 8D C6 03 20 F2 83 4C AF F4 A5 9D C9 02 90 03 4C AF F4 AD 17 05 D0 07` | Bank 0 snapshot at same CPU address: `00` = `BRK` followed by data/bytes |
| `bank08:92b2` | `AE 02 20 10 FB A9 01 20 45 FA A9 07 20 1C DE A9` | `LDX $2002; BPL $92B2; LDA #$01; JSR $FA45; …` |
| physical `$92B2` (bank-0 snapshot) | `68 18 69 01 A6 1E 20 BF D7 4C B8 EF A6 C0 8E 21` | `PLA; CLC; ADC #$01; LDX $1E; …` — different code from bank 8 |

Evidence: `evidence/02_content_check.txt`.

### 3.3 Disassembly in overlays [Measured]

- `DisassembleCommand(bank11:bbb6, null, true).applyTo(program, monitor)` → `applied=true`.
  - Disassembly begins (addresses are overlay-qualified):
    ```
    bank11::bbb6  A2 20        LDX #0x20
    bank11::bbb8  BD 98 BC     LDA 0xbc98,X
    bank11::bbbb  95 00        STA 0x0,X
    bank11::bbbd  E8           INX
    bank11::bbbe  D0 F8        BNE 0xbbb8
    bank11::bbc0  8E 00 20     STX 0x2000
    bank11::bbc3  8E 01 20     STX 0x2001
    bank11::bbc6  20 A3 BC     JSR 0xbca3
    …
    bank11::bbf2  4C 52 BD     JMP 0xbd52
    bank11::bbf5  4C 58 BD     JMP 0xbd58
    bank11::bbf8  60           RTS
    …
    ```
  - Follow-flow stayed inside `bank11` for intra-bank calls/branches (`bank11::bbc6 JSR → bank11::bca3`; see MCP xrefs below). At `$BBDC` the instruction `JSR $0020` targets zero-page RAM `$0020` (observed as `SUB_0020@0020` in the call graph), which is outside the overlay block and not a cross-bank PRG call.
  - Full disassembly: `evidence/03_disasm_bank11_bbb6.txt`.
- `CreateFunctionCmd("bank11_FUN_bbb6", bank11:bbb6, null, USER_DEFINED)` → `applied=true`; function **`bank11_FUN_bbb6`**, entry `bank11::bbb6`, body `bank11::bbb6`–`bank11::bddc`, body size **206 addresses**.
- `DisassembleCommand(bank08:92b2, null, true)` → `applied=true`; disassembly begins `bank08::92b2 AE 02 20 LDX 0x2002`, `bank08::92b5 10 FB BPL 0x92b2`, then `LDA #$1; JSR $FA45; …`; `CreateFunctionCmd("bank08_FUN_92b2", …)` created **`bank08_FUN_92b2`**, body `bank08::92b2`–`bank08::93a1`, body size **240 addresses**. Full disassembly: `evidence/04_disasm_bank08_92b2.txt`.
- Final overlay function inventory: 2 overlay functions (`bank08_FUN_92b2`, `bank11_FUN_bbb6`).

### 3.4 Decompilation of overlay functions [Measured]

- `DecompInterface.openProgram(program)` → `decompileFunction(f, 60, monitor)`:
  - `bank11_FUN_bbb6`: `decompileCompleted=true errorMessage=`; C pseudocode produced (`evidence/05_decompile_bank11_bbb6.c`). Excerpt:
    ```c
    void bank11_FUN_bbb6(byte param_1)
    {
      DAT_2000 = 0x20;
      do {
        *(undefined1 *)(ushort)DAT_2000 = *(undefined1 *)(DAT_2000 + 0xbc98);
        DAT_2000 = DAT_2000 + 1;
      } while (DAT_2000 != 0);
      DAT_2001 = DAT_2000;
      func_0xbca3();
      DAT_0013 = param_1;
      ...
      DAT_2007 = (&UNK_bank11__bdea)[bVar2] & DAT_0018;
      ...
    }
    ```
    The decompiler resolves overlay data with a bank-qualified symbol (`UNK_bank11__bdea`) and renders overlay-local helpers (`func_0xbca3()`, `func_0xbbf9()`). Known 6502 decompiler artifacts remain (`uStack0000`, unknown calling convention, `DAT_xxxx` zero-page names).
  - `bank08_FUN_92b2`: `decompileCompleted=true errorMessage=`; output includes `/* WARNING: Removing unreachable block (RAM,0x9324) */` … (18 warnings; addresses reported with `RAM,` even though the function is in `bank08`), loop `do { } while (-1 < DAT_2002);`, calls `FUN_fa45(1)`, `FUN_de1c(7)`, etc. (`evidence/06_decompile_bank08_92b2.c`).

### 3.5 Default vs explicit cross-bank references [Measured]

Before adding any reference:

- `FUN_ee69`: entry `ee69`, body `ee69-efb7`.
- Physical `$BBB6` function: `FUN_bbb6`, body `bbb6-bbb6`, body size 1 (byte `00` = `BRK`).
- References from `$EE73`:
  ```
  to=bbb6 space=RAM type=UNCONDITIONAL_CALL source=DEFAULT
  ```
- `FUN_ee69.getCalledFunctions()` (28 functions) contains **`FUN_bbb6 @ bbb6 (space=RAM)`** — the default flat-image target; no overlay functions.
- `FUN_ee69` decompilation before: calls `FUN_bbb6();` (`evidence/07_decompile_FUN_ee69_before.c`).

Add explicit reference:

```
rm.addMemoryReference(ram.getAddress(0xEE73), bank11.getAddress(0xBBB6),
                      RefType.UNCONDITIONAL_CALL, SourceType.USER_DEFINED, 0)
→ returned: to=bank11::bbb6 type=UNCONDITIONAL_CALL source=USER_DEFINED
```

After adding:

- References from `$EE73` now **two**:
  ```
  to=bbb6 space=RAM type=UNCONDITIONAL_CALL source=DEFAULT
  to=bank11::bbb6 space=bank11 type=UNCONDITIONAL_CALL source=USER_DEFINED
  ```
- References to `bank11::bbb6`: `from=ee73 space=RAM type=UNCONDITIONAL_CALL source=USER_DEFINED`.
- References to physical `$BBB6`: `from=ee73 space=RAM type=UNCONDITIONAL_CALL source=DEFAULT`.
- `FUN_ee69.getCalledFunctions()` now contains **both** `FUN_bbb6 @ bbb6 (space=RAM)` and `bank11_FUN_bbb6 @ bank11::bbb6 (space=bank11)` (29 callees in direct API; MCP reports 32 entries because of loop/call-site detail — see §5).
- `bank11_FUN_bbb6.getCallingFunctions()` → `FUN_ee69 @ ee69 (space=RAM)`.
- `FUN_ee69` decompilation after: **textually identical** to before (still `FUN_bbb6();`; `evidence/08_decompile_FUN_ee69_after.c`; diff shows no differences).

**Conclusion [Measured]:** explicit cross-bank references add a second call-graph edge and make the overlay target discoverable by function/call queries, but they do not remove the default physical reference and do not change the decompiler's call rendering. Cross-bank call semantics must be tracked in explicit metadata/annotations and verified by a bank-aware analysis driver; the decompiler call display is not bank-aware by itself.

### 3.6 Overlay-specific observation on default references

The physical `FUN_bbb6` is a 1-byte function at bank-0 snapshot byte `00` (`BRK`). In an earlier attempt where overlay blocks were missing, Ghidra had labelled the physical `$BBB6` function differently (`thunk_FUN_fff9`); in the clean final run it is `FUN_bbb6`. Treat physical bank-0 window functions conservatively; the definitive bank-11 routine is `bank11_FUN_bbb6`.

---

## 4. Experiment C — Ghidra auto-analysis with overlays present before analysis

Command: fresh project `OverlayAuto` imported with `-preScript CreateOverlays.java extracted\dizzy.prg -postScript ReportOverlayAnalysis.java evidence`.

- `CreateOverlays.java` created `bank00`…`bank14` overlay blocks successfully (log lines: `CreateOverlays: created bank00 … bank11 …`).
- Ghidra auto-analysis ran (log `06_auto_overlay.log`; includes the same decompiler warnings for `FUN_8aa4` seen in the baseline flat analysis).
- Post-analysis report (`evidence/09_auto_analysis_overlays.txt`):

| Check | Result [Measured] |
|---|---|
| Instructions in each of the 15 overlay blocks | **0** (all blocks) |
| Functions in overlay blocks | **0** (all blocks) |
| `bank11:bbb6` | `instruction=null function=null` |
| `bank08:92b2` | `instruction=null function=null` |
| `bank11:8001` | `instruction=null function=null` |
| `bank11:bbf9` | `instruction=null function=null` |
| References from `$EE73` | only `to=bbb6 space=RAM type=UNCONDITIONAL_CALL source=DEFAULT` |
| `FUN_ee69` callees | 28 functions, all `space=RAM`; **no overlay functions** |

**Conclusion [Measured]:** Ghidra 12.1.4's automatic analyzer does not discover or analyze code in overlay blocks even when they exist before analysis; it leaves them at 0 instructions/0 functions and does not redirect fixed-bank calls into overlays. Explicit `DisassembleCommand` + `CreateFunctionCmd` + `addMemoryReference` (as in Experiment B) are required in the bank-aware driver.

---

## 5. Experiment D — Existing Ghidra MCP bridge with overlay-qualified addresses

Setup: copied `StartGhidraMcpBackend.java` in scratch served the saved `OverlayProbe` project (containing overlays, `bank11_FUN_bbb6`, `bank08_FUN_92b2`, both `$EE73` references) read-only on `127.0.0.1:8080`; pre-existing bridge `ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/` was used unchanged. Backend was stopped via `mcp/backend.stop`; port 8080 confirmed closed. Raw captured responses: `mcp/mcp_overlay_test_results.md`; backend log: `logs/05_mcp_backend_stdout.log`.

| MCP call | Result [Measured] |
|---|---|
| `get_program_info` | `name=dizzy_flat32k.bin`, language `6502:LE:16:default`, `min_address=0000`, `max_address=bank14::bfff`, `memory_size=279040`, `function_count=158`, `entry_points=[fffa,fffc,fffe]`, MD5/SHA-256 matching flat image (`a054…`) |
| `list_segments(limit=30)` | total 18: `ZERO_PAGE` (rw-), `STACK` (rw-), `PRG_32K` (rwx, 32768, `8000-ffff`), and 15 overlay blocks `bank00`…`bank14` (`bankNN::8000`–`bankNN::bfff`, size 16384, permissions **`r--`**, initialized true) |
| `read_memory("bank11:bbb6", 32)` | `address=bank11::bbb6`, hex `a2 20 bd 98 bc 95 00 e8 d0 f8 8e 00 20 8e 01 20 20 a3 bc 84 13 a5 16 29 bf c9 bf d0 0c a9 0f 85`, `gaps=[]` |
| `read_memory("bank08:92b2", 16)` | `address=bank08::92b2`, hex `ae 02 20 10 fb a9 01 20 45 fa a9 07 20 1c de a9` |
| `get_function_by_address("bank11:bbb6")` | `bank11_FUN_bbb6`, address `bank11::bbb6`, body `bank11::bbb6`–`bank11::bddc`, `body_size=206` |
| `get_function_by_address("bank08:92b2")` | `bank08_FUN_92b2`, address `bank08::92b2`, body `bank08::92b2`–`bank08::93a1`, `body_size=240` |
| `get_function_by_address("bbb6")` | physical `FUN_bbb6`, address `bbb6`, body size 1 |
| `search_functions_by_name("bank1")` | `bank11_FUN_bbb6 @ bank11::bbb6` (total 1) |
| `disassemble_function("bank11:bbb6", limit=40)` | succeeded; `total=92`, `has_more=true`; addresses `bank11::bbb6` etc.; first instructions `LDX #0x20`, `LDA 0xbc98,X`, `STA 0x0,X`, … |
| `decompile_function_by_address("bank11:bbb6")` | succeeded; `bank11_FUN_bbb6` C pseudocode (same as direct `DecompInterface` output) |
| `decompile_function_by_address("bank08:92b2")` | succeeded; `bank08_FUN_92b2` C pseudocode with unreachable-block warnings |
| `get_xrefs_to("bank11:bbb6")` | 1 item: `from=ee73`, `type=UNCONDITIONAL_CALL`, `from_function=FUN_ee69@ee69` |
| `get_xrefs_from("ee73")` | 2 items: `to=bbb6` → `FUN_bbb6@bbb6`; `to=bank11::bbb6` → `bank11_FUN_bbb6@bank11::bbb6` (both `UNCONDITIONAL_CALL`) |
| `get_xrefs_from("bank11:bbc6")` | `to=bank11::bca3`, `type=UNCONDITIONAL_CALL`, `to_label=SUB_bank11__bca3` (overlay flow stays in overlay) |
| `get_xrefs_to("bank08:92b2")` | `from=bank08::92b5`, `type=CONDITIONAL_JUMP`, `from_function=bank08_FUN_92b2` |
| `get_function_calls("ee69", direction=callees, limit=40)` | `total=32`; first two entries at `call_site=ee73`: `target=bbb6` → `FUN_bbb6` and `target=bank11::bbb6` → `bank11_FUN_bbb6`; remaining entries are the original RAM targets |
| `get_function_calls("bank11:bbb6", direction=both)` | callers: `FUN_ee69@ee73` (1); callees: 6 entries — `SUB_bank11__bca3 @ bank11::bca3`, `SUB_0020 @ 0020` (RAM/zero-page target of `JSR $0020`), `SUB_bank11__bbf9 @ bank11::bbf9`, and 3× `SUB_bank11__bddd @ bank11::bddd` |

**Conclusion [Measured]:** the existing GhidraMCP bridge and tools accept overlay-qualified addresses (`"bank11:bbb6"`) without any configuration change; overlay blocks, overlay functions, disassembly, decompilation, xrefs and call graph including both default physical and explicit overlay references are all queryable. Responses format overlay addresses with double colon (`bank11::bbb6`). The bridge's address parser (`AddressFactory.getAddress`) accepts the single-colon input.

---

## 6. Acceptance-criteria check

| Criterion | Status | Evidence |
|---|---|---|
| Overlay blocks can be created successfully | **Verified** — 15 overlay blocks/spaces; supported pattern found; failure modes documented | §2, §3.1, `evidence/00_summary.txt`, `matrix_output.txt` |
| Bank-11 code correctly disassembled in the correct bank context | **Verified** — `bank11:bbb6` decodes to valid routine, distinct from physical bank-0 bytes; function body 206 addresses | §3.2–3.3, `evidence/03_disasm_bank11_bbb6.txt` |
| Bank-8 test case `$92B2` | **Verified** — `bank08:92b2` bytes `AE 02 20 10 FB…` decode to `LDX $2002; BPL $92B2`; function body 240 addresses | §3.2–3.3, `evidence/04_disasm_bank08_92b2.txt` |
| Ghidra can decompile the overlay function | **Verified** — `decompileCompleted=true` for both overlay functions | §3.4, `evidence/05_decompile_bank11_bbb6.c`, `evidence/06_decompile_bank08_92b2.c` |
| Default physical references vs explicit cross-bank references | **Verified** — default physical ref remains; explicit overlay ref added; both coexist; call graph includes both; decompiler output unchanged | §3.5 |
| Whether Ghidra auto-analysis follows overlays | **Verified negative** — 0 instructions/functions in all overlays; default refs only | §4, `evidence/09_auto_analysis_overlays.txt` |
| MCP accepts overlay-qualified addresses | **Verified** — `"bank11:bbb6"` works; all tested tools succeed | §5, `mcp/mcp_overlay_test_results.md` |
| Resulting function/reference information queryable through MCP | **Verified** — function info, disassembly, decompilation, xrefs, call graph all returned | §5 |
| Failure documentation with exact exceptions | **Verified** — `MemoryConflictException` messages, `getBlock` fall-through pitfall, auto-analysis limitation, decompiler call rendering limitation | §2, §2.1, §4, §3.5 |
| Existing implementation/report/project/MCP config untouched | **Verified** — only new files under `docs/phase-1.5/` and `output/phase-1.5-scratch/` created | paths checked |

---

## 7. Limitations and unresolved items observed

1. **Auto-analysis ignores overlay blocks** (measured, 0/0 in every overlay even when created pre-analysis). A future bank-aware driver must explicitly disassemble and create functions in overlays. Do not rely on Ghidra auto-analysis for bank content.
2. **Default physical references persist** and the decompiler keeps rendering the physical `FUN_bbb6()` call after an explicit overlay reference is added. Cross-bank call semantics are only represented by the explicit reference/call graph edge plus external metadata; decompilation of callers is not bank-aware.
3. **Overlay block permissions are read-only (`r--`)** after `createInitializedBlock(..., overlay=true)` while physical `PRG_32K` is `rwx`. Disassembly, function creation, decompilation and MCP queries worked; whether setting executable permission changes analyzer/decompiler behaviour was not tested.
4. **Overlay creation API subtleties:** `createOverlaySpace` alone creates an unused empty space; `overlay=true` creates a uniquely named space from the block name; `overlay=false` causes `MemoryConflictException`. Creating more than one block inside one overlay space was not tested (not needed for 16 KiB banks).
5. **Address format:** input `"bank11:bbb6"` parses, output format is `"bank11::bbb6"`; consumers should normalize/quotes correctly. GhidraMCP responses expose overlay-qualified addresses but not PRG/file offsets — a sidecar mapping is required to satisfy the explicit address-model requirement.
6. **Physical bank-0 snapshot remains** in `$8000-$BFFF` alongside overlays; default flow and references can silently point to it. Future design should consider whether to keep it (with explicit “default physical” tagging) or map only fixed bank in physical RAM.
7. **One unexpected call target:** `bank11_FUN_bbb6` contains `JSR $0020` (`bank11::bbdc`), which resolves to physical RAM `$0020` (`SUB_0020@0020`), outside the overlay; this is a real operand, not a cross-bank PRG call, and shows overlay flow can also leave to RAM. No BCD/mirroring/etc. issues affect this experiment.
8. **Scratch project artifacts contain ROM-derived bytes** (overlay blocks, extracted PRG, flat image); they remain only under `output/` (gitignored) and must not be committed publicly.
9. **MCP backend was hosted read-only via a copied script**; no MCP configuration or installation was modified. The scratch backend was stopped and port 8080 verified closed.

---

## 8. Reproduction (scratch only)

All commands run from `C:\Leonov\rom-inspector\output\phase-1.5-scratch` using `C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat`:

```powershell
# 1. baseline project + analysis
analyzeHeadless.bat projects OverlayProbe -import extracted\dizzy_flat32k.bin `
  -processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 `
  -loader-blockName PRG_32K -analysisTimeoutPerFile 600 -log logs\01_import_analyze.log

# 2. overlays + disassembly/function/decompiler/reference probe
analyzeHeadless.bat projects OverlayProbe -process dizzy_flat32k.bin -noanalysis `
  -scriptPath scripts -postScript OverlayProbe.java extracted\dizzy.prg evidence `
  -log logs\02_overlay_probe.log

# 3. API matrix (fresh project)
analyzeHeadless.bat projects OverlayMatrix -import extracted\dizzy_flat32k.bin `
  -processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 `
  -loader-blockName PRG_32K -analysisTimeoutPerFile 600 -log logs\03_matrix_import.log
analyzeHeadless.bat projects OverlayMatrix -process dizzy_flat32k.bin -noanalysis `
  -scriptPath scripts -postScript OverlayMatrix.java extracted\dizzy.prg evidence `
  -log logs\04_matrix_probe.log

# 4. auto-analysis with pre-existing overlays (fresh project)
analyzeHeadless.bat projects OverlayAuto -import extracted\dizzy_flat32k.bin `
  -processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 `
  -loader-blockName PRG_32K -scriptPath scripts `
  -preScript CreateOverlays.java extracted\dizzy.prg `
  -postScript ReportOverlayAnalysis.java evidence -analysisTimeoutPerFile 600 `
  -log logs\06_auto_overlay.log

# 5. MCP serving (read-only scratch backend; stop via mcp\backend.stop)
analyzeHeadless.bat projects OverlayProbe -process dizzy_flat32k.bin -noanalysis -readOnly `
  -scriptPath scripts -postScript StartGhidraMcpBackend.java 8080 mcp\backend.stop `
  -log logs\05_mcp_backend.log
```
