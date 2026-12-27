# Phase 1.5 — Inspection Checkpoint (no project files modified)

Status: **read-only inspection completed; awaiting explicit approval** before creating the Phase 1.5 deliverables or running the scratch Ghidra overlay experiment.

I completed a read-only review of `ROM_ANALYSIS_REPORT.md`, `metadata.json`, `code_analysis.json`, the Ghidra exports/listing, the mapper log and CPU traces, verified the mapper-71 documentation, and inspected the installed Ghidra 12.1.4 API via `javap`. Inspection scripts were kept in `%TEMP%\rom_inspector_phase15`; nothing under `C:\Leonov\rom-inspector` was changed.

---

## 1. Validation findings

### 1.1 Mapper-window writes: 11,581 counter vs 3,000 log vs frequency table

| Quantity | Value | Source |
|---|---|---|
| Total writes in CPU window `$C000-$FFFF` over frames 1–1200 | **11,581** | Lua counter `mapper_write_count` (incremented on every write callback) |
| Detailed log entries | **3,000** | `traces/mapper_writes.log` (header + 3,000 rows); Lua caps logging at `MAX_MAPPER_LOGS = 3000` |
| Frames covered by the log | **1–897** (591 frames with ≥1 write, 306 with zero) | Last log row is frame 897; frames 898–1200 are unlogged |
| Writes represented by the log | 3,000 / 11,581 = **25.9%** | 8,581 later writes are counted only |
| Value-frequency table sum | **3,000** | Computed from the 3,000 logged rows, **not** the full run |
| Logged rows to `$FFF0/$FFF1` | 81 (frames 1–20): 40× `$FFF0←$04`, 40× `$FFF1←$04`, 1× `$FFF0←$DF` | Boot delay loop `$EE31-$EE59` |
| Logged rows to `$C00A-$C017` | 2,919 (frames 20–897); **all** satisfy `addr = $C00A + value` | Values in log: `00,01,02,03,05,07,08,09,0B,0C,0D` |
| Logged per-frame rate | avg 5.08 writes/frame, max 130 (frame 845) | Within logged span only |

**Corrections required:**

- Report §12 says “counts and distinct-value statistics come from the Lua counters for the full run”. **False.** Lua provides only the total 11,581; the distinct-value table is from the first 3,000 logged writes. Full-run per-value counts were never collected.
- §7 value table and §8 G10 must state that value frequencies and the `$C00A+value` property apply to the capped log (frames 1–897), not provably to all 11,581 writes. Bank values `04` (only in boot writes to `$FFF0/$FFF1`), `06`, `0A`, `0E`, `0F` never appear as `$C0xx` writes in the logged portion; their full-run occurrence is unknown.
- `metadata.json` names the log-derived counter `distinct_values` without marking it as log-only; this caused the report misstatement.

### 1.2 Ghidra 7,213 vs Python 1,381 instructions

The two numbers measure different things (different regions, different algorithms):

| Tool / scope | Region | Instructions | Bytes | Coverage of 16 KiB region |
|---|---|---|---|---|
| Ghidra flat 32 KiB image | `$8000-$BFFF` (bank 0 snapshot) | 3,402 | 7,189 | 43.9% |
| Ghidra flat 32 KiB image | `$C000-$FFFF` (fixed bank 15) | 3,811 | 7,667 | 46.8% |
| **Ghidra total** | both regions | **7,213** | 14,856 | — |
| **Python recursive descent** | `$C000-$FFFF` only | **1,381** | 2,830 | 17.3% |

- Listing parse finds 7,216 instruction-like lines because `$FFFA/$FFFC/$FFFE` are exported as `pointer16` data lines (`c007`, `ee20`, `fff9`); excluding those 3 gives exactly the 7,213 reported by `counts.instructions`.
- **All 1,381 Python instructions are a strict subset of Ghidra’s 3,811 fixed-bank instructions** (zero Python-only; all shared addresses decode to identical lengths). Ghidra has **2,430 additional fixed-bank instructions (4,837 bytes)**.
- Functions: Ghidra 156 = **52 in `$8000-$BFFF` + 104 in `$C000-$FFFF`**. Python had 61 candidate entries in the fixed bank only; 42 coincide with Ghidra function entries, 19 are other control-flow targets/entries (e.g. `$C007` NMI thunk, `$FFF9` RTI, mid-function jump targets).
- Why Ghidra has more:
  1. It analyses the whole flat image; its 52 bank-window functions contain calls/branches back into fixed-bank code, so auto-analysis creates 104 fixed-bank functions and decodes 2,430 instructions Python never reaches.
  2. Python starts only from the three vectors and halts at `RTS/RTI/BRK/JMP`, illegal opcodes and any transfer into `$8000-$BFFF`; it does not follow computed jumps, switch tables, or indirect dispatch (2 `JMP (abs)` in fixed bank).
  3. Ghidra’s jump/switch analysis also produces artifacts (e.g. the zero-page `caseD_82` at `$01A9`, and 17 computed-jump references into `$2000-$3FFF`; see 1.4). Conversely, some of Ghidra’s extra fixed-bank code is discovered only through bank-0 call flow that may belong to a different physical bank at runtime.
- The report never explains the scope difference. It should present this region split and state that Ghidra’s 7,213 is a flat-image figure, not a count of “real” game code instructions.
- Clarification: `ghidra/export/ghidra_fixed_bank_listing.asm` is misnamed — its header shows it covers `$8000-$FFFF` (both regions), not just the fixed bank.

### 1.3 Vector storage addresses vs resolved targets

Measured bytes (last 6 bytes of PRG-ROM = file offsets `0x4000A–0x4000F`): `07 C0 20 EE F9 FF`.

| Vector | Storage slot (CPU) | Slot PRG offset | Slot file offset | Stored target | Target fixed-bank offset | Target PRG offset | Target file offset |
|---|---|---|---|---|---|---|---|
| NMI | `$FFFA-$FFFB` | `0x3FFFA` | `0x4000A` | `$C007` (`4C 27 D4` = `JMP $D427`) | `0x0007` | `0x3C007` | `0x03C017` |
| RESET | `$FFFC-$FFFD` | `0x3FFFC` | `0x4000C` | `$EE20` (`SEI; CLD; LDX #$FF; TXS…`) | `0x2E20` | `0x3EE20` | `0x03EE30` |
| IRQ/BRK | `$FFFE-$FFFF` | `0x3FFFE` | `0x4000E` | `$FFF9` (single `40` = `RTI`, file `0x40009`) | `0x3FF9` | `0x3FFF9` | `0x040009` |

**Corrections required:**

- Report §3 table column **“Vector location” is wrong**: it repeats the target address (`$C007`, `$EE20`, `$FFF9`) instead of the storage slots (`$FFFA`, `$FFFC`, `$FFFE`). Target offsets in the other columns are correct.
- `code_analysis.json` names are confusing: `vectors.*.prg_offset` is the **slot** offset (`0x3FFFA/0x3FFFC/0x3FFFE`), while `prg_offset_in_fixed_bank` is the **target** offset. Document in errata (and fix naming in a later implementation pass).
- Ghidra’s `entry_points = ["fffa","fffc","fffe"]` and exports `NMI@fffa, RES@fffc, IRQ@fffe` are **storage slots** (from the 6502 processor spec’s `default_symbols`), not entry targets. Consequently Ghidra created functions at `$EE20` and at the NMI jump target `$D427`, but not at `$C007` (NMI thunk) or `$FFF9` (RTI). This was already noted in the MCP section; the §3 table contradicted it.

### 1.4 Hardware-register reference counts

Root causes of the differences:

1. **Different scope/decoded code.** Python counts register operands only in its 1,381 fixed-bank instructions. Ghidra’s export scans `getReferencesTo` for every address `$2000-$401F` over the whole flat image (7,213 instructions, 156 functions, both banks).
2. **Raw Ghidra export contains non-access references.** The 94 exported “hardware xrefs” are: **65 WRITE, 11 READ, 17 COMPUTED_JUMP, 1 DATA**. All 17 `COMPUTED_JUMP` entries originate at `$8C2C` (inside `FUN_8aa4` in the bank-0 window, from Ghidra’s switch/jump-table analysis) and land at `$2003`, `$2010`, `$2022`, `$2185`, `$218E`, `$21AD`, `$2285`, `$22B1`, `$23E6`, `$3020`, `$3185`, `$31A4`, `$33A5`, `$3485`, `$34A5`, `$3A90`, `$3D9D`. Sixteen are in the `$2008-$3FFF` PPU mirror range; one is `$2003`. They are **not hardware-register accesses**, yet the report’s §6.3 table aggregated them as register references (inflating PPUCTRL, PPUSCROLL, PPUADDR, PPUSTATUS, PPUMASK, OAMADDR, OAMDATA).
3. **Reference object vs instruction access.** Python counts one site per instruction with read/write classification; Ghidra counts reference objects. `LDA $4016` at `$FFB0` is exported by Ghidra as a `DATA` reference (1), not `READ`.
4. **Mirrors.** Python normalises `$2008-$3FFF` to PPU registers; Ghidra’s export scans exact addresses `$2000-$401F`, so mirrors would only appear if referenced (only the 17 computed-jump targets do).

Corrected comparison (genuine references only):

| Register | Python (fixed bank) | Ghidra fixed-bank genuine | Ghidra window genuine | Ghidra raw export (incl. 17 computed jumps) |
|---|---|---|---|---|
| PPUADDR | 20 | 24 | 0 | 26 |
| PPUCTRL | 5 | 10 | 1 | 14 |
| PPUDATA | 11 (9W+2R) | 14 (12W+2R) | 0 | 14 |
| PPUSCROLL | 2 | 4 | 0 | 12 |
| PPUSTATUS | 3 | 9 | 0 | 10 |
| PPUMASK | 5 | 6 | 0 | 7 |
| JOY1 | 3 (2W+1R) | 3 (2W+1 DATA) | 0 | 3 |
| OAMADDR | 2 | 2 | 0 | 3 |
| OAMDMA | 2 | 2 | 0 | 2 |
| OAMDATA | 0 | 0 | 0 | 1 |
| APU `$4011` / `APU_STATUS` | 1 / 1 | 1 / 1 | 0 / 0 | 1 / 1 |
| **Total** | **55 sites** | **76 sites** | **1 site** (`FUN_84d2` WRITE `$2000`) | **94 reference objects** |

- All 55 Python sites are a strict subset of Ghidra’s 76 fixed-bank genuine sites. The 21 extra fixed-bank sites (15 writes + 6 reads, e.g. `$C634`, `$C643`, `$C67C`, `$D3A1`, `$E160`, `$F185`, `$FA77`) lie in instructions Ghidra decoded beyond Python’s reach.
- **Corrections:** replace “94 hardware-register cross-references” in Exec Summary/§6/§10 with **77 genuine** (or show 94 raw with 17 `COMPUTED_JUMP` excluded); rebuild §6.3 table filtering `type in (READ, WRITE, DATA/COMPUTED_JUMP separately)`; state that Python’s table is fixed-bank-only.

### 1.5 Mapper 71 verification (authoritative documentation vs current PoC)

Header/submapper: mapper 71, **submapper 0**, flags6 bit0 = 1 → vertical mirroring, 256 KiB PRG, CHR-RAM 8 KiB, PRG-RAM 0. The filename identifies the **Aladdin Deck Enhancer** mini-cart version; NESCartDB/community documentation records PCB ALGNV1-1 “Aladdin V2.0”, CCU_V2.00 CF30288, mapper 71, vertical mirroring, 256 KiB (external documentation; not derivable from ROM bytes).

Verified mapper-71 facts (NESdev, NES 2.0 submappers, MAME, FCEUX lineage):

- PRG 128/256 KiB; 16 KiB switchable bank at `$8000-$BFFF`; last bank fixed at `$C000-$FFFF`; 8 KiB CHR-RAM not bank-switched; no PRG-RAM.
- **Bus conflicts: No.**
- Bank-select register at **`$C000-$FFFF`**: low bits select the 16 KiB bank (`xxxx PPPP`; 4 bits on BF9093, 3 on BF9097, 2 on BF9096/mapper 232). **There is no mirroring bit in this register.**
- Mirroring: **hardwired horizontal or vertical** on most boards (**submapper 0**). Only *Fire Hawk* (BF9097, **submapper 1**) has mapper-controlled single-screen mirroring via a separate register at `$8000-$9FFF` (bit 4); FCEUX enables it only after a write to `$9000-$9FFF`.
- **CIC stun control at `$E000-$FFFF`** on all games; address line A0 controls the latch.
- Aladdin CCU is a BF9093+BF9096 hybrid: single-game mini-carts wire PRG A17..A14 to INNER[3:0] (4-bit inner register at `$C000-$FFFF`); Quattro/ALGQV11 carts use outer bits written at `$8000-$BFFF` (mapper 232). So for this single-game cart, bank = low 4 bits written at `$C000-$FFFF` — the PoC’s 4-bit mapping assumption is **correct** for this cartridge.
- Power-on state is **not specified** by NESdev; MAME resets the bank register to bank 0 (`prg16_89ab(0)`). This ROM explicitly writes bank 0 (`STA $C00A` at `$EE6B`) before any switchable-window call, so it does not rely on power-on state.
- FCEUX’s mapper-71 handler (FCEU lineage) decodes `$C000-$FFFF` writes as `ROM_BANK16(0x8000, V)` and `$9000` writes as one-screen mirror setting; it does not implement CCU outer bits (irrelevant for this single-game cart if it never writes `$8000-$BFFF`; **note: writes to `$8000-$BFFF` were not instrumented**).

Errors in current PoC artifacts (must be corrected in `ANALYSIS_VALIDATION.md`, not silently rewritten in raw evidence):

| Location | Current statement | Verified correction |
|---|---|---|
| `mappers.py` mapper 71 notes | “bus conflicts are typical for this board” | **No bus conflicts** on mapper 71 |
| `mappers.py`; report §2/§7/§8 G10/§12 | “Bit 4 controls nametable mirroring”; table column “Bit 4 (mirroring control)” | No mirroring bit in `$C000-$FFFF` register; submapper 0 = hardwired vertical mirroring. Fire Hawk (submapper 1) uses `$8000-$9FFF` bit 4 separately. Value `$DF` at `$FFF0` has low nibble `F` = bank 15; upper bits are not mirroring. No mirroring change was demonstrated. |
| `mappers.py`; report §5/§8 G10/§11/§12 | “bus-conflict-safe table” / “bus-conflict-safe bank-select table” at `$C00A-$C019` | Not a bus-conflict mechanism (no conflicts exist). It is a **bank-number table** (bytes `00..0F` at `$C00A-$C019`; indexed `STA $C00A,X` exists at `$D510/$D51A`, and `STA $C00A+n` with immediate values at `$EE6B/$EE70/$EE78`). Its purpose (lookup-table convenience / anti-tamper / CIC avoidance) is a **hypothesis**. |
| `mappers.py`; report §2 | “Power-on bank selection is normally bank 0 (documented behaviour; verified at runtime)” | Not specified in mapper documentation; MAME resets to 0; ROM writes bank 0 explicitly before first switch. |
| Report §7 mapper table | Values/counts presented as full-run; `$DF` row interpreted with bit 4 mirroring | Value/count table is capped-log only; `$DF` = bank 15 value written at `$FFF0` (boot, CIC region) and immediately superseded by `$C00A←$00`. |
| Report §7 / G10 | `$FFF0/$FFF1` writes lumped as “bank-select writes”; boot loop not explained | Writes `$FFF0/$FFF1` alternate A0=0/1 with delay loops in `$E000-$FFFF` — consistent with the documented **CIC stun latch** (address line A0) and also alias the bank register in emulators (bank 4 for `$04`, bank 15 for `$DF`). They occur while only fixed-bank code executes. CIC-stun purpose is strongly suggested (hypothesis). |
| Report §3 table | “Vector location” column | Should show storage slots `$FFFA/$FFFC/$FFFE` (see 1.3). |
| Report Exec Summary/§6/§10 | “94 hardware-register xrefs” | 77 genuine references (94 raw incl. 17 `COMPUTED_JUMP`; see 1.4). |
| Report §12 limitations | “distinct-value statistics come from Lua counters for the full run” | Only total count is full-run; value frequencies are from first 3,000 logged writes (frames 1–897). |
| Report §8 A4/G10 | “switches PRG banks and/or mirroring” | Bank switching confirmed; mirroring switching not observed and not supported by mapper 71 submapper 0. |

### 1.6 Do runtime observations demonstrate physical bank selection?

Strictly, **no — the existing instrumentation records only writes to the CPU window** (`memory.registerwrite(0xC000, 0x4000, …)` logs address/value/PC; no bank-register readout or active-bank field exists in the traces). Also, writes to `$8000-$BFFF` (CCU outer register / Fire Hawk mirroring register) were not instrumented. For frames 898–1200 even the write log is absent (capped at frame 897).

However, the existing artifacts contain a strong **indirect** demonstration for bank 8 at frame 620–621:

- Trace `cpu_trace_frame_0621.txt` begins with an alternating loop at `$92B2 ↔ $92B5` (2,000-instruction window; registers X=`$5F`, P=`$34`→N=0).
- Latest logged bank write before/at frame 620 is `$C012 ← $08` (PC `$D51D`, frame 620). Per mapper-71 semantics, low nibble `8` selects bank 8 at `$8000-$BFFF`.
- At bank 8, CPU `$92B2` = PRG offset `0x212B2`: bytes `AE 02 20 10 FB` = `LDX $2002` (3 bytes) followed by `BPL $92B2` (2 bytes) — a standard vblank-poll loop, exactly matching the traced 3-byte/2-byte alternation and branch-back. At bank 0, CPU `$92B2` contains `68 18 69 01 A6 1E…` (`PLA; CLC; ADC #$01…`), which does not match the trace.
- Conclusion: the trace is only consistent with bank 8 being mapped/executed (given documented mapper semantics). It is still an inference, not a direct register observation. The report statement “runtime log confirms bank 11/12 are mapped there” should be softened to “consistent with mapper-71 semantics selected by the logged writes”.
- Also note the callback PC in mapper-write rows is the **next instruction address** (e.g. write `STA $C015` at `$EE70` logged with PC `$EE73`), confirmed against the static listing.

---

## 2. Bank-aware Ghidra: verified capabilities and alternatives

### Verified Ghidra 12.1.4 API (via `javap` on `SoftwareModeling.jar` and Ghidra API docs)

- `Program.createOverlaySpace(String overlaySpaceName, AddressSpace baseSpace) → ProgramOverlayAddressSpace` (throws `DuplicateNameException`, `LockException`, `IllegalStateException`, `InvalidNameException`); `renameOverlaySpace`, `removeOverlaySpace` also exist.
- `Memory.createInitializedBlock(name, start, InputStream, length, TaskMonitor, boolean overlay)` (and byte-fill / FileBytes / uninitialized / bit-mapped / byte-mapped variants). Docs: passing a **physical-space start with `overlay=true` forces creation of a new unique overlay address space**; passing a start already in an overlay space creates the block there. `MemoryBlock.isOverlay()` exists.
- `OverlayAddressSpace` API: `OV_SEPARATER = ":"`, `getOverlayedSpace()`, `getPhysicalSpace()`, `getOverlayAddress(Address)`, `translateAddress`, `contains(long)`, `getOverlayAddressSet()`, `isOverlaySpace()`.
- `AddressFactory.getAddress(String)` exists (GhidraMCP’s `parseAddress` is exactly `program.getAddressFactory().getAddress(text.trim())`); whether `"bank11:bbb6"`-style strings resolve is to be confirmed experimentally.
- `ReferenceManager.addMemoryReference(from, to, RefType, SourceType, int opIndex)` exists — explicit cross-bank references are possible.
- Ghidra docs warnings: overlays are supported but “use of overlays during analysis has limitations”; avoid adding overlay blocks to an already-analyzed overlay space; “analysis references from an overlay block prefer staying in that overlay space when a block exists at the referenced offset.”

### What overlays will and will not solve

- They give each bank a distinct address space (e.g. `bank11:bbb6`) with its own block, symbols, functions and decompiler scope.
- They do **not** automatically make a fixed-bank `JSR $BBB6` resolve to `bank11:BBB6`: the call site in physical space still points to physical `$BBB6` (bank-0 block). Cross-bank resolution needs a script/loader that tracks bank selects and creates explicit references (or a custom analyzer/loader). This is the key experiment to demonstrate.

### Alternatives

| Option | Description | Pros | Cons | Verdict |
|---|---|---|---|---|
| **A. Overlays in one Program** | 15 overlay spaces (`bank00`–`bank14`) each with a 16 KiB block at `$8000-$BFFF`; fixed bank 15 stays physical `$C000-$FFFF`; script adds explicit cross-bank references | Single program/project; MCP, symbols, decompiler see all banks; matches desired logical model; `MemoryBlock.isOverlay()` and colon-qualified addresses | Auto-analysis behavior with overlays uncertain; cross-bank calls still manual/scripted; possible duplicate/ambiguous functions; MCP address syntax unverified | **Recommended starting point**, gated by experiment |
| B. Per-bank Programs | Separate Ghidra program per bank (or bank+fixed pair) | Simple, robust standard analysis; no overlay quirks | MCP bridge serves one program at a time; symbols/call graph fragmented; fixed bank re-analysed per bank | Fallback / batch mode |
| C. Synthetic banked address space | Custom processor variant/address space with bank bits in the address (e.g. bank in high bits) | One unified address space with bank identity without overlays | Requires new SLEIGH/pspec language (not standard 6502), changes address semantics, broad tooling risk | Not now |
| D. Mapper-aware loader/extension | Custom iNES loader + analyzer that builds overlays/blocks and resolves bank switches | Best long-term automation | Highest implementation effort; needs Ghidra extension development and testing | Later phase |
| E. Hybrid | Overlay program for interactive/decompiler queries + script-generated cross-bank call-graph JSON + per-bank static exports | Pragmatic; keeps MCP usable; robust fallback if overlay analysis is weak | Two sources of truth to keep consistent | Combine with A |

CPU RAM/hardware registers: keep the existing uninitialized `ZERO_PAGE`/`STACK` blocks; optionally add named uninitialized/label blocks for work RAM (`$0000-$07FF`), PPU (`$2000-$2007`), APU/IO (`$4000-$4017`) and a bank table label at `$C00A-$C019` in the fixed bank. Every overlay symbol/function should be namespace-qualified with the bank (e.g. `bank11::FUN_BBB6`) and every address documented with bank-relative offset, PRG offset and file offset.

---

## 3. Proposed minimal experiment (Phase 3, after approval)

Scratch project only: `output/phase-1.5-scratch/` (gitignored, outside the existing `output/analysis-run`), existing Ghidra 12.1.4 install, no config/tool changes.

1. **Create overlays**: import the same 32 KiB flat PRG into a fresh scratch project; Java probe script attempts `createOverlaySpace("bank11", ramSpace)` (and `bank08`, `bank00`), then creates initialized 16 KiB overlay blocks at `$8000-$BFFF` from the extracted PRG banks. Record whether overlay blocks may overlap the physical `PRG_32K` block (and test a variant without the physical bank-0 window block if needed).
2. **Verify addressing/content**: read `bank11:BBB6` (`A2 20 BD 98 BC 95 00 E8 D0 F8 8E 00 20 8E 01 20 …`), `bank08:92B2` (`AE 02 20 10 FB`), and compare with physical `$BBB6` (`00` / bank-0 bytes). Confirm `Address.toString()`/`getAddress("bank11:bbb6")` behaviour.
3. **Disassemble/decompile in overlay**: disassemble/create function at `bank11:BBB6` with Ghidra (expect `LDX #$20`, `LDA $BC98,X`, `STA $00,X`, …, ending `JMP $BBF2`); confirm whether Ghidra’s own analyzer auto-follows/creates functions in overlays; run `DecompInterface` on the overlay function and record output/errors; test the `bank08:92B2` vblank loop too.
4. **Cross-bank call linkage**: inspect `FUN_ee69` at `$EE73` (`JSR $BBB6`) in the scratch program. Confirm the default reference is physical `$BBB6` (currently `FUN_bbb6`, body size 1, `00 BRK`). Add an explicit `addMemoryReference($EE73, bank11:BBB6, UNCONDITIONAL_CALL, USER_DEFINED, 0)`; inspect `getReferencesTo`/`getFunctionCalls` and re-decompile `FUN_ee69` to see how the call renders and whether both targets coexist. Also record how a script must resolve bank-select (`$C015←$0B` at `$EE70` → bank 11) before each call.
5. **MCP check (optional, same scratch project)**: serve the scratch program on `127.0.0.1:8080` using the existing `StartGhidraMcpBackend.java` pattern and test `mcp__ghidra__get_function_by_address("bank11:bbb6")`, `read_memory("bank11:bbb6", …)`, `list_segments` to verify overlay address syntax through the existing bridge; stop the backend afterwards.
6. **Record evidence** in `MAPPER_AWARE_GHIDRA_EXPERIMENT.md`: API outcomes, exceptions, listing/decompiler output, cross-reference behaviour, MCP compatibility, and whether overlays alone suffice or explicit bank resolution is required.

**Acceptance criteria for the experiment:** overlay space and block creation verified or failure precisely explained; bank-11 `$BBB6` disassembled as valid code distinct from bank 0; decompiler result recorded; default vs explicit cross-bank reference behaviour demonstrated; MCP overlay address handling documented; no changes to existing PoC files or the existing Ghidra project.

*(Phase 3 validation already confirmed the example is valid: bank 11, `$BBB6` → PRG offset `0x2FBB6`, file offset `0x02FBC6`; bytes disassemble cleanly from `$BBB6` for 28 instructions to `JMP $BBF2`: `LDX #$20; LDA $BC98,X; STA $00,X; INX; BNE; STX $2000; STX $2001; JSR $BCA3; …`. Bank 0 at `$BBB6` is `00` (`BRK`) followed by data bytes, and Ghidra created a 1-byte `FUN_bbb6` there. Runtime log frame 20 shows `$C015 ← $0B` at `$EE73` immediately before the JSR.)*

---

## 4. Runtime tracing design preview (Phase 4)

- **Track active PRG bank per mapper rule**: mapper-71 table entry (bank = value & 0x0F for this single-game CCU/ALGNV11; bits 4-7 ignored; no bus conflict); separately log `$8000-$BFFF` writes (CCU outer / Fire Hawk mirror register), `$E000-$FFFF` as CIC-region + bank alias, and `$9000-$9FFF` as Fire Hawk-only mirror register. Initialize from documented/emulator reset convention and flag the assumption; the first logged write (`$C00A←0` at `$EE6B`) overrides it.
- **Bus conflicts**: mapper capability table (`has_bus_conflicts`, conflict model). Mapper 71 = none; for other mappers compute effective value (e.g. `V & ROM[addr]`) and log raw vs effective. For mapper 71, log raw value and masked bank.
- **Trace format (JSONL or compact binary)**: per instruction in the window: `frame`, `cpu_cycle` (via `debugger.getcyclescount()`), `pc`, `active_bank`, `bank_relative_offset`, `prg_offset`, `file_offset`, `opcode_bytes` (either read via Lua at PC — must verify `memory.readbyte` on the ROM window — or joined post-capture from the local ROM using `(bank, pc)`), plus `a/x/y/p/s` where practical. Mapper-write events: `frame`, `cycle`, `write_pc`, `address`, `value`, `active_bank_before`, `active_bank_after`, `region` (`C000-DFFF` / `E000-FFFF` / `8000-BFFF` / `9000-9FFF`), conflict flag.
- **Overhead control**: per-instruction Lua callbacks are slow; keep full-run mapper-write events + compact full-run PC/bank ring buffer or dense bounded windows (per-frame/triggered around title/intro/gameplay/input), with cycle timestamps for ordering. Separate trace segments per frame; deterministic script inputs preserved.
- **Verification**: re-validate bank 8 at frame 620–621 (`bank08:92B2` loop) and bank 11 at `$EE73→$BBB6` by comparing traced `(bank, pc)` against static PRG bytes; add a self-check comparing executed opcode bytes to ROM.

---

## 5. Risks and expected changes

| Risk | Impact | Mitigation |
|---|---|---|
| Overlay block creation conflicts with existing physical `$8000-$BFFF` block, or auto-analysis ignores overlay blocks | Overlay design may need layout variant/fallback | Experiment step 1–3; fallback per-bank programs (B) or hybrid (E) |
| Decompiler/MCP may not handle overlay addresses cleanly | Reduced interactivity | Experiment steps 3 & 5; document fallback |
| Ghidra still links fixed-bank `JSR` to physical bank-0 target unless explicitly redirected | Wrong semantics if trusted blindly | Script must add explicit cross-bank refs and flag unresolved/ambiguous calls; never rely solely on auto-analysis |
| Cross-bank resolution heuristics (bank selected by computed value, indexed table, indirect jumps) | Some calls remain unresolved | Report status per call; treat table `$C00A-$C019` + `STA $C00A,X` patterns; manual/AI review with runtime trace cross-check |
| Runtime tracing overhead / Lua capabilities (opcode read, cycle counter) | Trace noise/slowdown or missing bytes | Bounded windows; post-join opcode bytes from ROM; verify `memory.readbyte` on ROM window |
| Mapper 71 corrections change gameplay-finding wording | Prior report statements become inaccurate | Record explicit errata; preserve raw artifacts; regenerate corrected report as a new version, not by mutating prior evidence |
| Existing Ghidra project/artifacts must be preserved | Reproducibility | All experiments in separate scratch project; no overwrites |

**Expected new deliverables after approval** (proposed location `C:\Leonov\rom-inspector\docs\phase-1.5\`):

1. `ANALYSIS_VALIDATION.md` — the six validations, measured tables, corrections/errata register, unchanged-evidence policy.
2. `MAPPER_AWARE_GHIDRA_DESIGN.md` — verified API, alternatives, recommended overlay architecture, layout, bank/call resolution, symbols, MCP implications.
3. `MAPPER_AWARE_GHIDRA_EXPERIMENT.md` — scratch-project experiment evidence (overlay creation, bank-11 `$BBB6`, bank-8 `$92B2`, decompiler, explicit cross-bank reference, MCP if tested).
4. `BANK_AWARE_TRACING_DESIGN.md` — trace schema, bank tracking/mapper rules, CIC/outer-register handling, bus-conflict framework, overhead/verification.
5. `IMPLEMENTATION_PLAN.md` — ordered tasks, risks, acceptance criteria, and later changes to `mappers.py` / `report_generator` / `code_analyzer` / `ghidra_adapter` / FCEUX Lua (to be executed only after this phase).

No additional tools or dependencies are proposed: the experiment uses existing Ghidra 12.1.4, its Java scripting/JDK, the existing GhidraMCP extension/bridge, the existing FCEUX Lua environment, and Python stdlib for analysis.

**Awaiting explicit approval before:**

- creating the four documents and implementation plan under `docs\phase-1.5\`, and
- creating/running the scratch Ghidra overlay experiment under `output\phase-1.5-scratch\`.

---

Sources:

- [NESdev Wiki — INES Mapper 071](https://www.nesdev.org/wiki/INES_Mapper_071)
- [NESdev Wiki — NES 2.0 submappers](https://www.nesdev.org/wiki/NES_2.0_submappers)
- [NESdev Wiki — INES Mapper 232](https://www.nesdev.org/wiki/INES_Mapper_232)
- [FCEU lineage mapper 71 source (fceulib mirror)](https://sourceforge.net/p/tom7misc/svn/HEAD/tree/trunk/fceulib/mappers/71.cc)
- [MAME Camerica board source](https://raw.githubusercontent.com/mamedev/mame/master/src/devices/bus/nes/camerica.cpp)
- [MAME Camerica/Codemasters board update commit](https://github.com/mamedev/mame/commit/3587aed8598058ca38357acc15bf38c89db63804)
- [NESCartDB — The Fantastic Adventures of Dizzy](https://nescartdb.com/profile/view/554/the-fantastic-adventures-of-dizzy)
- [NESdev forum — Aladdin Deck Enhancer / CCU CF30288 pinouts](https://forums.nesdev.org/viewtopic.php?p=249375)
- [Ghidra API — Memory](https://ghidra.re/ghidra_docs/api/ghidra/program/model/mem/Memory.html)
- [Ghidra API — Program](https://ghidra.re/ghidra_docs/api/ghidra/program/model/listing/Program.html)
