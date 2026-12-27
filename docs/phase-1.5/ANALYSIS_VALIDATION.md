# Analysis Validation — Phase 1.5

**Status:** Phase 1.5 validation of the ROM Inspector PoC (Dizzy run).
**Date:** 2026-12-21.
**Scope:** read-only review of the existing PoC report and artifacts, external mapper documentation, and the installed Ghidra 12.1.4 API plus a scratch overlay experiment. No existing PoC implementation, no original analysis artifact, no original Ghidra project and no MCP configuration were modified.

Evidence classes used throughout this document:

- **[Measured]** — read directly from the ROM or existing PoC artifacts, or observed in the scratch experiment.
- **[External docs]** — validated against NESdev Wiki, MAME/FCEUX source lineage and PCB documentation.
- **[Hypothesis]** — interpretation not directly confirmed by a measurement.
- **[Proposal / correction]** — proposed wording or design change; not applied to the original files.

Original artifacts referenced below live under `output/analysis-run/` (untouched). Scratch experiment evidence lives under `output/phase-1.5-scratch/`.

---

## 1. Mapper-window writes: 11,581 counter vs 3,000 log vs value-frequency table

### Measured facts

| Quantity | Value | Evidence |
|---|---|---|
| Full-run write counter in CPU window `$C000-$FFFF` | **11,581** | `metadata.json` → `emulator.mapper_writes.count`; `traces/runtime_state.json` → `keys.mapper_write_count`; Lua variable `mapper_write_count` incremented on every `memory.registerwrite(0xC000, 0x4000, …)` callback over 1,200 frames |
| Detailed log rows | **3,000** | `traces/mapper_writes.log` (CSV header + 3,000 rows); Lua `MAX_MAPPER_LOGS = 3000` |
| Logged frame span | **frames 1–897** | First row frame 1, last row frame 897; 591 distinct frames with ≥1 write, 306 frames with zero writes; frames 898–1200 are unlogged |
| Log coverage | 3,000 / 11,581 = **25.9 %** | 8,581 writes occurred after the log was capped |
| Sum of value-frequency counts | **3,000** | `metadata.json` → `emulator.mapper_writes.distinct_values`; computed from the 3,000 logged entries, not the full run |
| Logged rows to `$FFF0`/`$FFF1` | **81** (frames 1–20): 40× `$FFF0←$04`, 40× `$FFF1←$04`, 1× `$FFF0←$DF` | Boot delay loop `$EE31-$EE59` |
| Logged rows to `$C00A-$C017` | **2,919** (frames 20–897) | All satisfy `address = $C00A + value` |
| Values seen in logged `$C0xx` writes | `00,01,02,03,05,07,08,09,0B,0C,0D` | `$04` occurs only in the 81 `$FFF0/$FFF1` boot writes; `06,0A,0E,0F` absent from the capped log |
| Distinct `(addr,value,pc)` triples in log | 52 | Log analysis |
| Logged writes per frame | mean 5.08, max 130 (frame 845) | Within frames 1–897 only |

Value counts **within the capped log** (sum = 3,000): `00`:712, `01`:480, `02`:232, `03`:5, `04`:80, `05`:315, `07`:30, `08`:810, `09`:2, `0B`:1, `0C`:291, `0D`:41, `DF`:1.

### Why the three figures differ

`emulator_analyzer.py` generates a Lua `memory.registerwrite(0xC000, 0x4000, callback)` hook. The callback always increments `mapper_write_count`, but appends a text line only while `#mapper_write_lines < 3000`. When the capture is parsed, `distinct_values` is computed with `Counter` over the logged entries (`result["mapper_writes"]["distinct_values"]`), i.e. only the first 3,000 writes. The Python side stores `count=11581`, `logged=3000`, and a per-value table whose counts sum to 3,000. Full-run per-value counters were never implemented in the Lua script.

### Corrections (not yet applied to original report)

| ID | Location in existing report/artifacts | Current statement | Correction |
|---|---|---|---|
| C1 | `ROM_ANALYSIS_REPORT.md` §12 (limits) | “counts and distinct-value statistics come from the Lua counters for the full run, while the detailed per-write log covers only the first 3,000 events” | **Incorrect.** Lua provides only the total 11,581. Distinct-value/address/PC frequencies come from the capped 3,000-entry log (frames 1–897). Only the total is full-run. |
| C2 | §7 value table and §8 G10 | Table presented as general observation; `values observed 0x00-0x0D…` and “each bank-select write address equals `$C00A + value`” | Qualify explicitly: value frequencies and the `$C00A+value` relation are measured on the 3,000 logged writes (frames 1–897), not proven for the remaining 8,581 writes. |
| C3 | `metadata.json` / report wording | `distinct_values` name suggests full-run statistics | Rename or document as `logged_value_counts` (first 3,000 writes); keep `count` as full-run total. |
| C4 | §7 / G10 | Boot writes to `$FFF0/$FFF1` treated as bank-select writes without distinction | Report them separately as boot writes in the `$E000-$FFFF` region (bank-register alias + CIC stun latch); see §5 and §6 below. |

---

## 2. Ghidra 7,213 instructions vs Python 1,381 instructions

### Measured facts

The PoC ran Ghidra on the flat 32 KiB image (`$8000-$BFFF` = PRG bank 0 snapshot; `$C000-$FFFF` = fixed bank 15). Python's recursive descent covered only `$C000-$FFFF`.

| Tool / scope | Region | Instructions | Bytes | Coverage of 16 KiB region |
|---|---|---|---|---|
| Ghidra flat 32 KiB image | `$8000-$BFFF` (bank 0 snapshot) | 3,402 | 7,189 | 43.9 % |
| Ghidra flat 32 KiB image | `$C000-$FFFF` (fixed bank 15) | 3,811 | 7,667 | 46.8 % |
| **Ghidra total** | both regions | **7,213** | 14,856 | — |
| **Python recursive descent** | `$C000-$FFFF` only | **1,381** | 2,830 | 17.3 % |

Counts were obtained by parsing `ghidra/export/ghidra_fixed_bank_listing.asm` (excluding three `; pointer16` data lines at `$FFFA/$FFFC/$FFFE` that otherwise look like instruction lines: raw parse 7,216 − 3 = 7,213, matching `ghidra_program_info.json` → `counts.instructions = 7213`) and `disassembly/fixed_bank_recursive.asm` (1,381 instructions / 2,830 bytes, matching `code_analysis.json`).

- **Python is a strict subset of Ghidra in the fixed bank:** all 1,381 Python instruction addresses occur in Ghidra's 3,811 fixed-bank instructions, with identical instruction lengths (0 Python-only; 0 length mismatches). Ghidra has **2,430 additional fixed-bank instructions (4,837 bytes)**.
- Ghidra functions: 156 = **52 entries in `$8000-$BFFF` + 104 entries in `$C000-$FFFF`** (`ghidra_functions.json`). Python identified 61 candidate entries in the fixed bank only; 42 coincide with Ghidra function entries, 19 are other control-flow targets/entries (e.g. `$C007` NMI thunk, `$FFF9` RTI, mid-function jump targets such as `$C9D7`, `$CA66`, `$CA6D`).
- The exported listing `ghidra_fixed_bank_listing.asm` is misnamed: its header and contents cover `$8000-$FFFF` (both regions), not just the fixed bank.
- The 7,213 Ghidra instructions include 3,402 instructions decoded from the bank-0 window. Those are real disassemblies of the **bank-0 snapshot**, not of the bank selected at any particular runtime moment.

### Why Ghidra has more instructions

1. **Scope:** Ghidra analyzes the whole 32 KiB flat image; Python analyzes only the fixed bank.
2. **Entry-point discovery:** Python starts only at RESET `$EE20`, NMI `$C007`, IRQ `$FFF9` and follows only fixed-bank flow. Ghidra seeds from the processor spec's default symbols and auto-discovers 156 functions across both regions; its 52 bank-window functions contain calls/branches back into `$C000-$FFFF`, from which 104 fixed-bank functions and 2,430 extra fixed-bank instructions are reached.
3. **Control-flow handling:** Python stops at `RTS/RTI/BRK/JMP`, illegal opcodes and any target in `$8000-$BFFF`; it does not follow computed jumps, switch tables, or indirect dispatch. Ghidra runs full auto-analysis, including switch/jump-table analysis and computed-flow artifacts (e.g. zero-page `switchD_8c2c::caseD_82` at `$01A9`, and 17 `COMPUTED_JUMP` references into `$2000-$3FFF`; see §4).
4. **Important caveat [Measured/Hypothesis]:** Ghidra's extra fixed-bank instructions are not automatically "more correct" for the real banked system: some are reachable only via bank-0 call flow that may belong to another bank at runtime, and Ghidra decodes some data as code. Conversely, Ghidra demonstrably identifies real fixed-bank functions outside Python's reach. The two numbers must be reported with their scopes and algorithms, not compared directly as a single "truth".

### Corrections

| ID | Location | Current statement | Correction |
|---|---|---|---|
| C5 | Exec Summary / §6.3 / §10 | “7,213 instructions” compared implicitly with Python's 1,381 without scope split | Add the region breakdown table; state Ghidra total = 3,402 window + 3,811 fixed; Python = 1,381 fixed only; note Python is a strict subset of Ghidra's fixed-bank instructions. |
| C6 | Ghidra export/listing naming | `ghidra_fixed_bank_listing.asm` | Document that this listing covers `$8000-$FFFF` (flat image), not only the fixed bank; rename in a future run. |

---

## 3. Interrupt vector storage addresses vs resolved target addresses

### Measured facts

Vector table bytes are the last 6 bytes of PRG-ROM: PRG offsets `0x3FFFA–0x3FFFF`, file offsets `0x4000A–0x4000F` (file size `0x40010`):

```
file 0x4000A..0x4000F: 07 C0 20 EE F9 FF
```

| Vector | Storage slot (CPU) | Slot PRG offset | Slot file offset | Stored target | Target fixed-bank offset | Target PRG offset | Target file offset | First bytes at target |
|---|---|---|---|---|---|---|---|---|
| NMI | `$FFFA-$FFFB` | `0x3FFFA` | `0x4000A` | `$C007` | `0x0007` | `0x3C007` | `0x03C017` | `4C 27 D4` = `JMP $D427` |
| RESET | `$FFFC-$FFFD` | `0x3FFFC` | `0x4000C` | `$EE20` | `0x2E20` | `0x3EE20` | `0x03EE30` | `78 D8 A2 FF 9A…` = `SEI; CLD; LDX #$FF; TXS` |
| IRQ/BRK | `$FFFE-$FFFF` | `0x3FFFE` | `0x4000E` | `$FFF9` | `0x3FF9` | `0x3FFF9` | `0x040009` | `40` = `RTI` (one byte before the NMI slot) |

- Ghidra `get_program_info.entry_points = ["fffa","fffc","fffe"]` and `list_exports` entries `NMI@fffa`, `RES@fffc`, `IRQ@fffe` are the **storage slots** from the 6502 processor spec's default symbols (`6502.pspec`: `<symbol name="NMI" address="FFFA">`, `RES` at `FFFC`, `IRQ` at `FFFE`), not execution targets.
- Ghidra created functions at the RESET target `$EE20` (`FUN_ee20`) and at the NMI jump target `$D427` (`FUN_d427`), but no function at the NMI thunk `$C007` or the single-`RTI` IRQ target `$FFF9`. MCP `get_function_by_address("c007")` and `("fff9")` return `FUNCTION_NOT_FOUND` (recorded in `ghidra/mcp/function_lookup_failures.json`).

### Corrections

| ID | Location | Current statement | Correction |
|---|---|---|---|
| C7 | Report §3 vector table column “Vector location” | Shows `$C007`, `$EE20`, `$FFF9` — the **targets** — in the “Vector location” column, duplicating “Target CPU address” | “Vector location” must show the storage slots `$FFFA`, `$FFFC`, `$FFFE` (with slot PRG/file offsets `0x3FFFA/0x3FFFC/0x3FFFE`, `0x4000A/0x4000C/0x4000E`). Target columns are otherwise correct. |
| C8 | `disassembly/code_analysis.json` field naming | `vectors.*.prg_offset` holds the **slot** PRG offset (`0x3FFFA/0x3FFFC/0x3FFFE`), while `prg_offset_in_fixed_bank` holds the **target** PRG offset | Rename in a future run (e.g. `slot_prg_offset` / `target_prg_offset`); document current meaning in errata. |
| C9 | MCP experiment interpretation | `entry_points`/exports at `fffa/fffc/fffe` must not be read as execution entry addresses | Already noted in §6.5 observations; ensure §3 table does not contradict it. |

---

## 4. Hardware-register reference counts: Python vs Ghidra

### Measured facts

- **Python:** 55 instruction sites in the 1,381 fixed-bank instructions (49 writes, 6 reads: JOY1 read 1, PPUDATA read 2, PPUSTATUS read 3). Python normalizes PPU mirror addresses `$2008-$3FFF` to `$2000-$2007` and classifies access from the mnemonic (`STA/STX/STY` etc. = write; other reads = read).
- **Ghidra export `ghidra_hardware_xrefs.json`:** 94 reference objects obtained by calling `getReferencesTo` for every address `$2000-$401F` across the whole flat image. Reference types: **65 WRITE, 11 READ, 17 COMPUTED_JUMP, 1 DATA**.
- The **17 COMPUTED_JUMP** references all originate at `$8C2C` (`FUN_8aa4`, bank-0 window) and point to:
  `$2003`, `$2010`, `$2022`, `$2185`, `$218E`, `$21AD`, `$2285`, `$22B1`, `$23E6`, `$3020`, `$3185`, `$31A4`, `$33A5`, `$3485`, `$34A5`, `$3A90`, `$3D9D`.
  Sixteen lie in the PPU mirror range `$2008-$3FFF`; one is `$2003`. They are switch/jump-table artifacts, not hardware-register accesses.
- Genuine references after excluding those 17: **77** = 76 fixed-bank sites (64 WRITE, 11 READ, 1 DATA) + 1 bank-window site (`FUN_84d2` WRITE `$2000`).

Corrected per-register comparison:

| Register | Python (fixed bank, 1,381 instr) | Ghidra fixed-bank genuine (76) | Ghidra window genuine (1) | Ghidra raw export (94, incl. 17 computed jumps) |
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
| APU `$4011` | 1 | 1 | 0 | 1 |
| APU_STATUS | 1 | 1 | 0 | 1 |
| **Total** | **55 sites** | **76 sites** | **1 site** | **94 refs** |

- All 55 Python sites are present among Ghidra's 76 fixed-bank genuine sites. Access classification agrees except `LDA $4016` at `$FFB0`: Python counts it as a read; Ghidra exports a `DATA` reference (1) instead of `READ`.
- Ghidra has 21 additional fixed-bank genuine sites (15 writes + 6 reads) in instructions outside Python's decoded set. Examples: `$C634`, `$C643`, `$C67C`, `$C694`, `$C6AE`, `$C6B1`, `$C6B4`, `$C705`, `$D3A1`, `$D3AA`, `$D3AD`, `$D3B4`, `$D3B7`, `$E160`, `$F185`, `$F1B0`, `$F1B8`, `$FA77`, `$FA7C`, `$FB40` (plus one more; see `code_analysis`/export comparison in the validation analysis).

### Root causes summary

1. Scope difference: Python = 1,381 fixed-bank instructions; Ghidra = 7,213 instructions across both regions.
2. Reference objects vs instruction sites: Ghidra exports every reference object, including `DATA` and `COMPUTED_JUMP`.
3. The 17 computed-jump references were aggregated by the report's Ghidra table as if they were hardware xrefs, inflating several PPU register counts (and creating a spurious OAMDATA count).
4. Python's fixed-bank-only table is internally consistent; Ghidra's genuine count on the same fixed bank is 76 sites vs Python's 55 because Ghidra decoded 2,430 additional fixed-bank instructions.

### Corrections

| ID | Location | Current statement | Correction |
|---|---|---|---|
| C10 | Exec Summary; §6.3 program table; §6.3 hardware xref table; §10 feasibility | “94 hardware-register cross-references”; table values PPUADDR 26, PPUCTRL 14, PPUSCROLL 12, PPUSTATUS 10, PPUMASK 7, OAMADDR 3, OAMDATA 1, etc. | Filter Ghidra reference types: exclude/separate `COMPUTED_JUMP`. Report **77 genuine** (76 fixed + 1 window) or show raw 94 with the 17 computed jumps listed separately. Correct per-register counts per table above; OAMDATA genuine count is 0. |
| C11 | §6.3/§10 comparison | Python vs Ghidra counts shown without scope labels | Label Python as fixed-bank-only (55 sites) and Ghidra as flat-image genuine (77; 76 in fixed bank, 1 in bank-0 window); explain the 21 extra fixed sites arise from Ghidra's extra decoded instructions. |

---

## 5. Mapper 71 verification against authoritative documentation

### ROM header [Measured]

`Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`:
header `4E 45 53 1A 10 00 71 48 00 00 00 07 02 00 00 01` → NES 2.0, PRG 16 × 16 KiB = 256 KiB, CHR-ROM 0 (header byte 11 = 0x07 → 8 KiB CHR-RAM via `64 << 7`), mapper 71, **submapper 0**, flags6 bit 0 = 1 → **vertical mirroring**, no battery, no trainer, PRG-RAM 0.

### External documentation [External docs]

- **NESdev Wiki, INES Mapper 071:** Codemasters/Camerica mapper; PRG 128/256 KiB; 16 KiB switchable bank at `$8000-$BFFF`; last bank fixed at `$C000-$FFFF`; 8 KiB CHR-RAM, not bank-switched; no PRG-RAM; **bus conflicts: No**.
- **Bank select register `$C000-$FFFF`:** low bits select 16 KiB PRG bank at `$8000-$BFFF` (`xxxx PPPP`: 4 bits on BF9093, 3 bits on BF9097, 2 bits on BF9096/mapper 232). **No mirroring bit in this register.**
- **Mirroring:** hardwired horizontal or vertical on most boards (**submapper 0**). Only *Fire Hawk* (BF9097, **submapper 1**) has mapper-controlled single-screen mirroring through a separate register at `$8000-$9FFF` (bit 4); FCEUX enables it only after a write to `$9000-$9FFF`.
- **CIC stun control `$E000-$FFFF`:** present on all games; address line A0 controls a latch to the CIC stun circuit (bit-field not fully documented).
- **Aladdin Deck Enhancer / CCU:** the filename identifies the Aladdin mini-cart version. NESCartDB/community documentation records PCB ALGNV1-1 “Aladdin V2.0”, CCU_V2.00 (CF30288), mapper 71, vertical mirroring, 256 KiB PRG, 8 KiB CHR-RAM. Community pinout/MAME notes describe the CCU as a BF9093+BF9096 hybrid: single-game mini-carts wire PRG A17..A14 to INNER[3:0] and use the `$C000-$FFFF` inner register (4 bits), whereas Quattro/ALGQV11 carts (mapper 232) use outer bits written at `$8000-$BFFF` (MAME BF9096: data bits 3-4 → outer block) and data bits 0-1 → inner page. That PCB identification is external documentation, not derivable from ROM bytes.
- **Power-on state:** NESdev does not specify a hardware power-on bank value; MAME resets the bank register to bank 0 (`prg16_89ab(0)`) and fixes the last bank. The ROM itself explicitly writes bank 0 (`STA $C00A` at `$EE6B`) before any `$8000-$BFFF` call.
- **FCEUX mapper-71 lineage:** classic `Mapper71_write` decodes writes by `A & 0xF000`: cases `$C000/$D000/$E000/$F000` call `ROM_BANK16(0x8000, V)`; case `$9000` sets one-screen mirroring via `(V >> 3) & 2`; other high nibbles are ignored. FCEUX documentation/community notes describe its compatibility rule for Fire Hawk mirroring after `$9000-$9FFF` writes. FCEUX does not model the CCU outer register; that is irrelevant for this single-game cart (inner 4 bits only) provided the game never relies on outer-bank writes to `$8000-$BFFF` (those writes were not instrumented in the PoC capture).

### Consequences for the ROM's bank mapping

- **Bank mapping assumption is correct for this cartridge:** bank = low 4 bits of writes at `$C000-$FFFF`; bank size 16 KiB; fixed bank 15 at `$C000-$FFFF`.
- **Bus-conflict terminology is wrong:** mapper 71 has no bus conflicts on the documented boards. The `$C00A-$C019` table (bytes `00..0F`) is a bank-number table, not a bus-conflict mechanism.
- **Mirroring-bit interpretation is wrong:** there is no bit-4 mirroring control for submapper 0. Header mirroring is hardwired vertical. No runtime mirroring change was demonstrated by existing artifacts.
- **`$FFF0/$FFF1` boot writes:** these are in the `$E000-$FFFF` region, which both aliases the bank register in emulators (low nibble 4 → bank 4 for `$04`; low nibble 15 → bank 15 for `$DF`) and, per documentation, drives the CIC stun latch through A0. The alternating `$FFF0/$FFF1` writes with delay calls (`$EE31-$EE59`) strongly suggest a CIC-stun/reset-delay routine **[Hypothesis]**; only fixed-bank code executes during the loop, so the transient bank selection has no observable execution effect. The final `$DF` write at `$EE56` is immediately followed by `$C00A←$00` at `$EE6B` (bank 0).

### Corrections register (mapper 71)

| ID | Location | Current statement | Correction | Evidence class |
|---|---|---|---|---|
| C12 | `mappers.py` mapper 71 `register_notes`; report §2/§10 | “bus conflicts are typical for this board” | Mapper 71 has **no bus conflicts**. Remove conflict claim; describe `$C00A-$C019` as a bank-number table. | External docs |
| C13 | `mappers.py` mapper 71 `register_notes`; report §2/§7/§8 G10/§12 | “Bit 4 controls nametable mirroring”; table column “Bit 4 (mirroring control)” | No mirroring bit in `$C000-$FFFF` bank register; submapper 0 = hardwired vertical mirroring. Fire Hawk (submapper 1) uses separate `$8000-$9FFF` bit 4. `$DF` low nibble = bank 15; upper bits are not mirroring. | External docs + header [Measured] |
| C14 | `mappers.py`; report §5/§8 G10/§11/§12 | “bus-conflict-safe table” / “bus-conflict-safe bank-select table” at `$C00A-$C019` | Call it the **bank-number table** / indexed bank-value table (`STA $C00A,X` at `$D510/$D51A`; `STA $C00A+n` at `$EE6B/$EE70/$EE78`). Purpose is an open hypothesis. | Measured + hypothesis |
| C15 | `mappers.py`; report §2 | “Power-on bank selection is normally bank 0 (documented behaviour; verified at runtime)” | Power-on state is not specified in the NESdev mapper page; MAME resets to bank 0; the ROM explicitly writes bank 0 (`$C00A←0` at `$EE6B`) before the first switchable-window call. Say “emulator reset convention; ROM selects bank 0 before first use”; do not claim runtime verification of reset state. | External docs + measured |
| C16 | Report §7 mapper write table | `$DF` row with “bit 4 = 1 mirroring control”; ambiguity between bank mirroring and boot writes | Separate `$C0xx` bank writes from `$FFF0/$FFF1` boot writes; `$DF` = low-nibble bank 15 written at `$FFF0` during boot; upper bits ignored by bank register; no mirroring change observed. | Measured + external docs |
| C17 | Report §8 A4/G10 and §10 | “switches PRG banks and/or mirroring” | Bank switching confirmed; mirroring switching not observed; mapper 71 submapper 0 has hardwired vertical mirroring. | Measured + external docs |
| C18 | Report §2/§7/A4 | `$FFF0/$FFF1` writes described simply as bank-select writes | Document `$E000-$FFFF` as bank-register alias + CIC stun control region (A0 latch); boot loop explanation is a hypothesis. | External docs + hypothesis |
| C19 | Instrumentation gap | PoC only hooked writes `$C000-$FFFF` | Writes to `$8000-$BFFF` (CCU outer register / Fire Hawk mirroring register) were not instrumented; this is a coverage gap for other mapper-71 variants. | Measured |

---

## 6. Do runtime mapper observations demonstrate physical bank selection?

### What the existing artifacts actually measure [Measured]

- The FCEUX script hooks `memory.registerwrite(0xC000, 0x4000, …)` and records `(frame, address, value, pc_sampled)` for the first 3,000 writes plus an uncapped count. It does **not** read the mapper’s bank register, does not log writes to `$8000-$BFFF`, and does not attach an active-bank field to CPU traces.
- CPU traces record `frame, exec_addr, pc, a, x, y, p, s, cycles`; `memory.registerexec` matches CPU addresses, not physical banks.
- Therefore the existing runtime artifacts by themselves show **writes to the CPU window**, not a direct readout of which physical bank was mapped. Statements such as “runtime log confirms bank 11/12 are mapped there” are **inferences** assuming documented mapper semantics.

### Indirect evidence present in existing artifacts

1. **Bank 8 at frame 620–621 [Measured + External docs + inference]:**
   - Latest logged bank write at/before frame 620: `$C012 ← $08`, sampled PC `$D51D` (frame 620). By mapper-71 semantics, low nibble `8` selects bank 8 at `$8000-$BFFF`.
   - `cpu_trace_frame_0621.txt` begins with alternating executions at `$92B2` and `$92B5` (registers X=`$5F`, P=`$34` → N=0).
   - Bank 8, CPU `$92B2` = PRG offset `0x212B2`: bytes `AE 02 20 10 FB` = `LDX $2002` (3 bytes), `BPL $92B2` (2 bytes) — a vblank-poll loop that exactly matches the traced 3-byte/2-byte alternation and branch-back.
   - Bank 0 at `$92B2` = PRG offset `0x12B2`: `68 18 69 01 A6 1E…` (`PLA; CLC; ADC #$01; LDX $1E…`), which does not match the trace.
   - The scratch Ghidra overlay `bank08:92B2` disassembly confirms the same bytes decode to `LDX $2002; BPL $92B2` (`evidence/04_disasm_bank08_92b2.txt`).
   - Conclusion: strongly consistent with physical bank 8 being selected and executed at frame 620–621; still an inference from documented mapper semantics, not a direct register sample.

2. **Bank 11 at `$EE73` (`JSR $BBB6`) [Measured + External docs]:**
   - Static: `$EE69` (fixed bank 15) executes `LDA #$0B` (`$EE6E`), `STA $C015` (`$EE70`), `JSR $BBB6` (`$EE73`), with no intervening bank write. The write value `$0B` has low nibble 11 → bank 11 selected at `$8000-$BFFF`.
   - Runtime log frame 20 contains `(frame=20, addr=C015, value=0B, pc=EE73)` (the sampled PC is the next instruction address after the 3-byte `STA $C015`).
   - Target bytes: bank 11 PRG offset `0x2FBB6` (file offset `0x02FBC6`) = `A2 20 BD 98 BC 95 00 E8 D0 F8 8E 00 20 8E 01 20 …`, valid 6502 code (`LDX #$20; LDA $BC98,X; STA $00,X; INX; BNE; STX $2000; STX $2001; JSR $BCA3 …`). Bank 0 at CPU `$BBB6` = `00 85 91 A9 …` (`BRK` then bytes) — Ghidra created a 1-byte `FUN_bbb6` at physical `$BBB6`.
   - The successful game boot/rendering under FCEUX and the coherent bank-11 disassembly support the inference; direct bank-register observation requires the Phase 4 instrumentation.

3. **Frames 898–1200:** the write log is capped at frame 897, so no logged mapper-write history exists for traces at frames 901 and 1061. Bank attribution for those traces requires the new bank-aware tracer; the existing artifacts cannot supply it.

### Conclusions / corrections

| ID | Location | Current statement | Correction |
|---|---|---|---|
| C20 | Report §6.5 observations / §7 / §8 G10 | “runtime log … confirms that at runtime bank 11 / bank 12 are mapped there”; runtime mapper observations treated as direct demonstration | Soften to “consistent with documented mapper-71 semantics (logged `$C015←$0B` immediately precedes `JSR $BBB6`); physical bank selection was not directly sampled.” Cite the bank-8 `$92B2` trace match as indirect evidence. |
| C21 | Report §7/§12 | No mention of instrumentation gaps | Document: no active-bank field in traces; no `$8000-$BFFF` write logging; log capped at frame 897; callback PC is the next instruction after a 3-byte `STA`. |

---

## 7. Consolidated corrections register

| ID | Artifact / section | Issue | Correction | Status |
|---|---|---|---|---|
| C1 | Report §12 | Log-only stats described as full-run | Correct to log-only (first 3,000 writes) | Open (not applied) |
| C2 | Report §7 table / §8 G10 | Log-only values stated generally | Qualify with frames 1–897 / 3,000 logged writes | Open |
| C3 | `metadata.json` / report | `distinct_values` naming ambiguous | Rename/document `logged_value_counts` | Open |
| C4 | Report §7/G10 | Boot `$FFF0/$FFF1` writes conflated with bank-select writes | Separate boot/CIC-region writes | Open |
| C5 | Exec Summary/§6.3/§10 | 7,213 vs 1,381 not scoped | Add region split (3,402 + 3,811; Python 1,381 subset) | Open |
| C6 | Ghidra export | `ghidra_fixed_bank_listing.asm` misnamed | Document covers `$8000-$FFFF` | Open |
| C7 | Report §3 table | “Vector location” shows targets | Show slots `$FFFA/$FFFC/$FFFE` | Open |
| C8 | `code_analysis.json` | `prg_offset` field is slot offset | Rename/document slot vs target offsets | Open |
| C9 | Report §6/MCP | Entry points fffa/fffc/fffe are slots | Clarify in vector section | Open |
| C10 | Exec Summary/§6.3/§10 | 94 xrefs incl. 17 computed jumps reported as hardware refs | Report 77 genuine; separate computed jumps | Open |
| C11 | §6.3/§10 | Python vs Ghidra counts unscoped | Label scopes and subset relation | Open |
| C12 | `mappers.py`/report | Mapper 71 “bus conflicts typical” | No bus conflicts | Open |
| C13 | `mappers.py`/report | Bit 4 mirroring control | No mirroring bit; submapper 0 hardwired vertical; Fire Hawk separate register | Open |
| C14 | `mappers.py`/report | “bus-conflict-safe table” | Bank-number table at `$C00A-$C019`; purpose hypothesis | Open |
| C15 | `mappers.py`/report | Power-on bank documented/verified | Not documented; MAME reset 0; ROM writes 0 first | Open |
| C16 | Report §7 table | `$DF`/bit-4 mirroring interpretation | Low nibble = bank 15; boot $FFF0 write; no mirroring change | Open |
| C17 | Report A4/G10/§10 | “and/or mirroring” switching | Bank switching confirmed; mirroring unchanged | Open |
| C18 | Report §2/§7 | `$FFF0/$FFF1` calls unexplained | Boot/CIC-region explanation (hypothesis) | Open |
| C19 | Instrumentation | `$8000-$BFFF` writes not logged | Document coverage gap; add in tracing v2 | Open |
| C20 | §6.5/§7/G10 | Runtime log “confirms” physical banks | Inference only; cite bank-8 trace + bank-11 example | Open |
| C21 | §7/§12 | Instrumentation gaps undocumented | Add gaps (no bank field, log cap, PC semantics) | Open |

**Policy:** Original artifacts under `output/analysis-run/` (report, metadata, disassembly, Ghidra export, screenshots, traces, logs) remain unchanged as the preserved evidence of the first PoC run. All corrections in this document are an explicit errata layer. Any corrected report must be generated as a new version/directory and must reference this validation document.

---

## 8. Open questions and verification items

1. Confirm whether the game ever writes to `$8000-$BFFF` (CCU outer/Fire Hawk register region) — not covered by the existing instrumentation; bank-aware tracer v2 must monitor it.
2. Directly sample the active bank register (or an equivalent verified observation) at runtime to replace the indirect bank-8/bank-11 evidence with a measured bank trace.
3. Reconcile full-run value frequencies by moving per-value counting into the Lua mapper-write callback (no logging cap on counters).
4. Confirm exact FCEUX 2.8.1 handling of out-of-range bank values (e.g. `$DF` at `$FFF0`) in the installed build; only values `$00-$0D` matter for the logged bank-select writes after boot.
5. Validate whether any mapper-232/Aladdin outer-bank semantics could apply to this specific Aladdin cart; current evidence (single-game ALGNV11 classification, 4-bit inner writes `$00-$0D` and successful emulation) supports the 4-bit inner-bank model.

---

## Appendix — Sources and evidence paths

**External documentation**
- NESdev Wiki: INES Mapper 071 — https://www.nesdev.org/wiki/INES_Mapper_071
- NESdev Wiki: NES 2.0 submappers — https://www.nesdev.org/wiki/NES_2.0_submappers
- NESdev Wiki: INES Mapper 232 — https://www.nesdev.org/wiki/INES_Mapper_232
- FCEU-lineage mapper 71 source (fceulib mirror) — https://sourceforge.net/p/tom7misc/svn/HEAD/tree/trunk/fceulib/mappers/71.cc
- MAME Camerica board source — https://raw.githubusercontent.com/mamedev/mame/master/src/devices/bus/nes/camerica.cpp
- NESCartDB Dizzy profile — https://nescartdb.com/profile/view/554/the-fantastic-adventures-of-dizzy
- NESdev forum Aladdin CCU pinouts — https://forums.nesdev.org/viewtopic.php?p=249375

**Existing artifacts reviewed (read-only, under `output/analysis-run/`)**
- `ROM_ANALYSIS_REPORT.md`, `metadata.json`
- `disassembly/code_analysis.json`, `disassembly/fixed_bank_recursive.asm`
- `ghidra/export/ghidra_program_info.json`, `ghidra_functions.json`, `ghidra_hardware_xrefs.json`, `ghidra_symbols.json`, `ghidra_fixed_bank_listing.asm`
- `ghidra/mcp_experiment.json`, `ghidra/mcp/*.json`
- `traces/mapper_writes.log`, `traces/runtime_state.json`, `traces/cpu_trace_frame_0621.txt`, `traces/cpu_trace_frame_0901.txt`, `traces/cpu_trace_frame_1061.txt`
- Input ROM: SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (unchanged)
