# Phase 3A — External NES Reverse-Engineering Tools Evaluation

Date: 2026-12-24
Target ROM: *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*, NES 2.0, mapper 71 submapper 0, 256 KiB PRG (16 × 16 KiB), 8 KiB CHR-RAM, vertical mirroring, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
Environment inspected: Ghidra 12.1.4 (`C:\Leonov\ghidra_12.1.4_PUBLIC`), Java 21.0.13 (Temurin), FCEUX 2.8.1 (`tools/fceux/fceux64.exe`, source tag `v2.8.1` of `TASEmulators/fceux`), ROM Inspector Phase 2 implementation and `output/analysis-run-v2`.

Evidence labels used throughout:

- **[Source-verified]** — observed directly in inspected source code or binary header bytes.
- **[Docs claim]** — stated in project documentation, README, issue report, or help text; not yet reproduced here.
- **[Measured]** — observed in existing ROM Inspector artifacts (`output/analysis-run-v2`) or workspace inspection.
- **[Interpretation]** — architectural judgement based on the above.
- **[Unverified]** — not yet established; requires the proposed experiment.

**Status:** Iteration 1 investigation complete; Iteration 2 experiments (E1, E2) and CDL integration (I1) completed after approval. The original Iteration 1 findings are retained below, with the final decisions, experiment observations, changed files, test results and remaining limitations recorded in §9.

---

## 1. Decision summary

| Candidate | Decision | Rationale (short) |
|---|---|---|
| **GhidraNes** | **Use for independent validation (not integrated); do not replace or complement the custom loader/overlay infrastructure.** | Loads mapper 71 only as a generic 16 KiB-bank layout; NES 2.0 parsing is a TODO; no mapper-71 register semantics, no bank-state analysis, and its overlay naming/default space conflict with our canonical five-field model. One isolated load experiment is worth doing for cross-checking loader behaviour. |
| **FCEUX Code/Data Logger (CDL)** | **Integrate selected component: CDL parser + canonical coverage evidence + optional CLI input, after experiment verification.** | CDL is indexed by physical PRG-ROM offset and therefore aligns with our canonical model for mapper 71; it adds cumulative data-read and whole-session code coverage that our existing bank-aware tracer does not record, without duplicating bank-transition/timing event logs. |
| **Other tools** | **Reject as integration targets for now; no action beyond documentation.** | No candidate offers a concrete capability gap that CDL + our existing stack does not already cover; most are either archived, GUI-only, or duplicate disassembly/debugging. |

Detailed reasoning and the single Iteration 2 approval request are in §8.

---

## 2. GhidraNes — source and compatibility analysis

Repository: <https://github.com/kylewlacy/GhidraNes>. Default branch `main`; latest commit `4c419644` (2026-05-31); release `v20260531`; 89 stars; 4 open issues; not archived. Repository created 2019-10-17. The project was recently updated by contributors for newer Ghidra versions (CHANGELOG entries for v20260328, v20260404, v20260531).

### A1. Project and version compatibility

| Item | Finding | Evidence |
|---|---|---|
| Ghidra versions targeted | Release assets exist for Ghidra 10.3–12.1, including `ghidra_12.1_4c41964_20260531_GhidraNes.zip`. CI matrix lists 12.1, not 12.1.4. | [Source-verified] `.github/workflows/_build.yml`, GitHub Releases API |
| Ghidra 12 API change handling | `build.gradle` selects `src/compat/ghidra12` when Ghidra major version ≥ 12, else `src/compat/ghidra11`. The gh-12 loader adapter uses `ImporterSettings` instead of the older loader signature. | [Source-verified] `GhidraNes/build.gradle`, `GhidraNes/src/compat/ghidra12/ghidranes/GhidraNesLoader.java` |
| Java requirement | README and CI use Java 21+. Local Java is Temurin 21.0.13. | [Source-verified] README "Installation"; CI `java-version: '21'`; local `java -version` |
| Installation mechanism | Standard Ghidra Extension zip installed via `File > Install Extensions...`; `extension.properties` present. | [Source-verified] `GhidraNes/extension.properties`, README |
| Build system | Gradle extension build applying `$GHIDRA_INSTALL_DIR/support/buildExtension.gradle`; no third-party dependencies beyond Ghidra-provided APIs (Gson used by our script is separate). | [Source-verified] `GhidraNes/build.gradle` |
| Maintenance | Active in 2025–2026; small contributor base. Open issue #39 (2026-10-20) reports a real analysis defect and states it was built/tested on Ghidra 12.1.4 / Windows 11 (JDK 25 for Gradle) in an unmerged fix context. | [Source-verified] issues/commits API; [Docs claim] issue #39 |
| Buildability against 12.1.4 | No 12.1.4 release asset exists; the 12.1 asset is the closest match. A prebuilt zip can be tried without building. Actual loading/analysis on 12.1.4 is **unverified**. | [Unverified] |

### A2. ROM format and mapper support

Source: `GhidraNes/src/main/java/ghidranes/NesRomHeader.java`, `NesRom.java`, `mappers/NesMapper.java`, `mappers/MMC1Mapper.java`.

| Aspect | Finding | Evidence |
|---|---|---|
| iNES parsing | Reads magic `NES\x1A`, PRG/CHR byte counts, flags6/7/9/10, 5 padding bytes. | [Source-verified] `NesRomHeader` constructor |
| NES 2.0 | `flagRomFormat = (flags7 & 0x0C) >> 2`; when `== 2`, code contains only `// TODO: Handle NES 2.0 format`. Size fields are still computed with iNES 1.0 formulas (`units × 0x4000` / `× 0x2000`). Flags byte 8 (mapper high bits + submapper) and byte 9 are never read. | [Source-verified] `NesRomHeader.java` |
| Our ROM header | Bytes `4E 45 53 1A 10 00 71 48 00 00 00 07 02 00 00 01`: flags7 `0x48` → format bits `2` (NES 2.0); mapper low `7`, high `4` → `71`; PRG size `0x10 × 16 KiB = 256 KiB`; CHR `0`; trainer off; mirroring bit set (vertical) but ignored by the parser. | [Measured] header read-only inspection; [Source-verified] `NesRomHeader` formulas |
| Headered size coincidence | GhidraNes would compute the correct 256 KiB PRG and 0 CHR for this ROM only because simple-notation size fields coincide with iNES 1.0 byte units at these values. NES 2.0-specific fields (submapper, exponent/multiplier sizes, CHR-RAM size, timing) are ignored. | [Source-verified] + [Interpretation] |
| Mirroring | Mirroring bit and four-screen bit are commented out / unused. | [Source-verified] `NesRomHeader.java` |
| Mapper 71 | Mapper 71 is dispatched to `MMC1Mapper` ("16K bankable PRG ROM" group). There is no mapper-71-specific class, register decode, CIC region handling, or bus-conflict model. | [Source-verified] `NesMapper.getMapper` switch, `getPrgBankSize`; [Docs claim] README lists mapper 71 under "16K bankable PRG ROM" |
| CHR-RAM | Loader only maps CHR ROM if present (`chrRomSize > 0`); CHR-RAM is not represented as a PPU memory space. | [Source-verified] `NesRom.getLoadOptions`, `NesMapper.mapChrRom` |
| Conclusion | Mapper 71 is genuinely loadable as *16 KiB bank blocks*, but its hardware behaviour (bank register at `$C000-$FFFF`, fixed last bank at `$C000-$FFFF`, CIC latch at `$E000-$FFFF`) is not implemented; it is a generic grouping, not a mapper implementation. | [Interpretation] |

### A3. Memory model

Source: `GhidraNesLoaderBase.java`, `mappers/MMC1Mapper.java`, `util/MemoryBlockDescription.java`, `util/Bank.java`.

- PRG is split into 16 KiB chunks and each physical bank is loaded as an initialized Ghidra block with `overlay = true` (`MemoryBlockDescription.initialized(..., true, monitor)`), so Ghidra places each block in its own overlay address space named `PRG00` … `PRG15` (block names also serve as overlay-space names in the existing Phase 1.5 measurement).
- Default base addresses: every bank at `0x8000` except the last bank, which defaults to `0xC000`. Load options (`BankAddressOption`) let the user set each bank's base or choose `"All"`, in which case a bank gets blocks at both `0x8000` and `0xC000` (names like `PRG00_8`, `PRG00_C`).
- There is no built-in distinction between a fixed bank and a switchable bank in the mapper class; positioning is a load-time user choice.
- Bank switching is **not** dynamically modelled. README explicitly states there is no automatic bank-switch control-flow analysis and describes manual reference/fallthrough editing.
- No cross-bank references are generated automatically.
- No bank map, PRG offset, or original-file-offset sidecar is exported. Bank identity exists only as the overlay space name; file/PRG offsets are implicit in the loader's slicing of the payload.

Comparison with ROM Inspector's five-field model (`src/rom_inspector/address_model.py`, `bank_map.json`):

| Canonical field | GhidraNes representation | Compatible? |
|---|---|---|
| 1. Physical PRG bank | `PRGnn::` overlay space (one per physical bank) | Conceptually yes, naming differs |
| 2. CPU address | Address within that space (base depends on load option) | Only if user sets bases to `$8000` / `$C000`; default matches for our 16-bank layout |
| 3. Bank-relative offset | Derivable from address minus chosen base; not stored | Not explicit |
| 4. PRG-ROM offset | Not represented; implicit in load slicing | No |
| 5. ROM file offset | Not represented | No |

- Multiple physical banks at the same CPU address: yes, through separate overlay spaces, but only at load time; the loader does not know which bank is active.
- Our implementation (`NesBankOverlayAnalysis.java`): starts from a 32 KiB flat snapshot (bank 0 at `$8000`, fixed bank 15 at `$C000`) in the default `RAM` space, creates 15 explicit overlays `bank00`…`bank14` at `$8000`, leaves fixed bank 15 in default physical space, and writes explicit cross-bank references/functions/comments only for statically resolved sites (`CONFIRMED`/`INFERRED`). `address_model.py` owns all five-field conversions and `bank_map.json` is the machine-readable sidecar.
- **Conflict:** the two models produce different overlay names (`PRGnn` vs `bankNN`), different treatment of the fixed bank (overlay block `PRG15` vs default `RAM` fixed bank), and different project creation paths (GhidraNes is a loader creating the program; our script augments an already-imported flat image). Loading both into one program is not viable without mapping/renaming work; the models cannot be mixed transparently.

### A4. Analysis capabilities

| Capability | GhidraNes | Provided by stock Ghidra 12.1.4? |
|---|---|---|
| Disassembly initialization | Loader maps blocks; relies on Ghidra auto-analysis | Yes |
| Function creation | Only labels vector targets and adds external entry points (`addVectorEntryPoint`); no function creation. Open issue #39 reports Ghidra's `EntryPointAnalyzer` drops reset/NMI on some ROMs (example: *Adventures of Lolo* / MMC1). | Yes (stock analyzer; known limitation) |
| Reference generation | None automatic beyond vector pointer data; cross-bank references manual | Stock references default to default space |
| Interrupt vector handling | Labels `IRQ`/`NMI`/`RES` at `PRG15::FFFE/FFFA/FFFC` (last bank), creates pointer data and external entry point; target label `irq`/`vblank`/`reset`. No code creation. | Partial |
| Code/data identification | None (no CDL import; no heuristic code/data separation) | Stock only |
| Cross-bank control flow | None; README documents manual right-click reference and fallthrough rebasing | Not automatic |
| Indirect calls/jumps | No special handling | Stock 6502 language |
| Decompiler | Uses stock `6502:LE:16:default` and Ghidra decompiler; no extension-specific decompiler support | Yes |
| Custom analyzer | `GhidraNesAnalyzer` is an unmodified template stub (`getDefaultEnablement=false`, `canAnalyze=false`, `added` returns false) | N/A |
| MMIO labels | Creates labels for PPU/APU/IO registers in default address space | Useful small feature |

Issue #39 also notes the bundled `skel` template language can collide with other extensions; removal is proposed there, not merged. This is relevant only if GhidraNes is installed alongside other extensions.

### A5. Capability matrix vs ROM Inspector

| Capability | GhidraNes | ROM Inspector current (Phase 2) |
|---|---|---|
| ROM header handling | iNES 1.0 fields; NES 2.0 TODO; ignores submapper/mirroring | NES 2.0 parsed; mapper/submapper verified; mirroring, CHR-RAM, warnings recorded |
| Mapper 71 hardware profile | Generic 16 KiB bank group only | Explicit mapper-71 submapper-0 profile: windows, register range, mask, CIC region, provenance |
| Physical bank separation | Yes, overlay per bank, load-time base choice | Yes, `bank00`–`bank14` overlays created by script; fixed bank stays physical |
| Canonical five-field mapping | No | Yes (`AddressRecord`, `AddressTranslator`, `bank_map.json`) |
| Bank switching model | None (manual) | Static CFG bank-state propagation, statuses `CONFIRMED`/`INFERRED`/`AMBIGUOUS`/`UNRESOLVED` (21 sites; 14 confirmed, 1 ambiguous, 6 unresolved in v2 run) |
| Cross-bank references/functions | Manual only | Explicit overlay disassembly, functions, references for resolved sites (14 functions/references added in v2 run) |
| Interrupt vectors | Labels/entry points; known analyzer drop issue | Vectors resolved to canonical records; vector slots in `bank_map.json`; fixed-bank disassembly |
| Runtime evidence | None | Bank-aware FCEUX trace: 45,213 EXEC events, 11,581 mapper writes, banks 0/8/11/12/15 observed, physical PRG offsets + frame/cycle/registers |
| Code/data classification (runtime data reads) | None | None (gap) |
| Report / machine-readable artifacts | None | Full run artifacts + report |
| Decompilation | Stock Ghidra on overlays | Stock Ghidra on overlays, verified in Phase 1.5/2 |
| Reusable pieces | Loader plumbing, MMIO register label list, vector-labeling idea | — |

**Potential reuse:** the MMIO/APU register label list is a small convenience; our `code_analyzer.hardware_register()` already provides register naming in reports, and Ghidra labels are optional. Nothing else is a concrete advantage over the current implementation.

---

## 3. FCEUX Code/Data Logger — mechanism and applicability

Source inspected at tag `v2.8.1` (`96a1db9b98e553a8514a1d63c1bcf8ae8bb7c1e8`) of `TASEmulators/fceux`, matching `tools/fceux/.source.json` (version 2.8.1).

### B1. CDL format and generation

| Question | Finding | Evidence |
|---|---|---|
| File layout | One byte per **PRG ROM byte**, followed by one byte per CHR ROM byte when CHR ROM exists. For CHR-RAM games (`CHRram[0]` true), `cdloggerVideoDataSize = 0`, so the file contains only the PRG part (262,144 bytes for our ROM). The 16-byte `.nes` header is not included. | [Source-verified] `src/drivers/Qt/CodeDataLogger.cpp` `InitCDLog()` / `SaveCDLogFile()`; `src/drivers/win/cdlogger.cpp`; [Docs claim] Qt guide "The .cdl file" |
| PRG byte flags | `0x01` executed as code; `0x02` read as data; `0x0C` 8 KiB CPU area (`$8000`/`$A000`/`$C000`/`$E000`); `0x10` code reached via indirect `JMP ($nnnn)`; `0x20` data read via indirect pointer (`($nn,X)` / `($nn),Y`); `0x40` unused; `0x80` accessed while CPU address below `$8000`. Vectors set `0x0E` (data + area `11`). | [Source-verified] `src/debug.cpp` `LogCDData()` (lines 525–590), `LogCDVectors()` (lines 503–520); [Docs claim] Qt guide; local `web/help/CodeDataLogger.html` is older and says bit 7 is unused — source and Qt guide confirm bit 7 semantics |
| CHR byte flags | `0x01` drawn by PPU; `0x02` read through `$2007`. Not present for CHR-RAM. | [Source-verified] `src/ppu.cpp`; [Docs claim] Qt guide |
| ROM offset indexing | `GetPRGAddress(A)` computes `&Page[A >> 11][A] - PRGptr[0]`: the physical PRG buffer offset of the currently mapped page and CPU address. It is **not** a CPU address or bank number; it is the physical PRG-ROM offset. | [Source-verified] `src/debug.cpp` lines 262–287 |
| AA-bit semantics nuance | In `LogCDData`, flag bits (including `0x0C`, `0x10`, `0x20`, `0x80`) are written only when the byte was not already logged (`if (cdloggerdata[j+i] & 1) continue` / `if (!(cdloggerdata[j] & 2))`). Thus area/indirect bits describe the **first** logged access per byte, not necessarily the last; the docs' "last mapped" wording is imprecise. | [Source-verified] `src/debug.cpp` lines 535–570 vs [Docs claim] Qt guide |
| Generation control | GUI `Debug > Code/Data Logger`; Lua `cdlog` library exposes `startcdlogging`, `pausecdlogging`, `savecdlogfile`, `savecdlogfileas`, `resetcdlog`, `loadcdlog`, `docdlogger`, `loadfile`. However, the Lua implementations are active only when compiled with `__WIN_DRIVER__` (no-ops otherwise). Whether the project-local `fceux64.exe` is a Windows-driver build is **unverified** until tested. | [Source-verified] `src/lua-engine.cpp` lines 5557–5630, 6427–6440; [Unverified] local binary build flavour |
| Auto-save / association | Default `.cdl` path is the ROM's folder with `.cdl` extension; `AutoSaveCDL` (on by default), `AutoLoadCDL`, `AutoResumeCDL` options; loading merges by bitwise OR; loading a ROM resets the log. The file has no header, no ROM hash, and no version field. | [Source-verified] Qt `CodeDataLogger.cpp`; [Docs claim] Qt guide |
| Separate execution vs data | Yes: bits 0 and 1, plus indirect-reach bits. No per-event counts, no temporal order, no frame/cycle/PC/registers, no bank-write events, no writes. | [Source-verified] |
| Mapper-dependent bank attribution | The byte index is physical PRG offset, so one CDL byte represents one physical byte regardless of which CPU bank it appeared in. Bank identity is **not** stored; only the first-access 8 KiB CPU area bits are available. | [Source-verified] + [Interpretation] |

### B2. Compatibility with mapper 71

- FCEUX 2.8.1 registers mapper 71 as `"CAMERICA BF9093"` → `Mapper71_Init` (`src/ines.cpp` board table). [Source-verified]
- `src/boards/71.cpp`:
  - `M71Write`: if `(A & 0xF000) == 0x9000`, sets internal mirroring (`mirr`); otherwise `preg = V`; then `Sync()`.
  - `Sync`: `setprg16(0x8000, preg)`, `setprg16(0xC000, ~0)`, `setchr8(0)`, restore header hardwired mirroring if `mirr == 0`.
  - Power-on: `preg = 0`, `mirr = 0`.
- **Consequence for our ROM:** each access through `$8000-$BFFF` resolves to the physical 16 KiB bank in `preg`; `$C000-$FFFF` resolves to bank 15 (last bank). `GetPRGAddress` subtracts the PRG base pointer, so CDL attributes those accesses to the correct physical PRG offset even as the bank changes over time. The file is 262,144 bytes for our CHR-RAM ROM. [Source-verified] + [Interpretation]
- **Limitations/ambiguities:**
  1. One CDL byte per physical byte collapses all accesses from different times/CPU windows; no bank-transition chronology, no execution counts, no per-frame split.
  2. The first-access rule means the `0x0C` CPU-area bits can be stale if a physical bank is later reached from another window (e.g. if bank 15 were also selected at `$8000`).
  3. FCEUX's mapper-71 write decode differs from our profile at `$8000-$BFFF`: FCEUX treats writes there (except `$9000-$9FFF`) as bank-select writes, while our profile treats them as monitored/non-bank for submapper 0. In the existing v2 runtime trace, `bank_other_write_count = 0`, so this discrepancy was not exercised by our ROM in the captured session. [Measured] `bank_trace_summary.json`; [Source-verified] `boards/71.cpp` vs `mapper_profile.py`
  4. FCEUX does not model the `$E000-$FFFF` CIC stun latch as such; writes there still change `preg` (`M71Write`). Our profile marks the region as bank-affecting with CIC notes. Observed trace writes `$FFF0/$FFF1` value `0x04` changed the active bank in both interpretations.
  5. Writes are not logged as data, so the bank-register write instructions are visible only via their code bytes.
  6. CHR-RAM coverage is not persisted in `.cdl`; no CHR part exists for this ROM.
  7. CDL association with a ROM is by filename/path only; no embedded CRC/hash. Any parser must validate expected PRG size and record the ROM hash externally.

### B3. Comparison with ROM Inspector runtime tracer

Existing tracer data (`output/analysis-run-v2/traces/`): FCEUX Lua script hooks `memory.registerexec` over `$8000-$FFFF`, `memory.registerwrite` over `$C000-$FFFF` and `$8000-$BFFF`, watchpoints, and writes `BEXEC`/`BMAP`/`BOTHER`/`BWATCH` events.

| Evidence | Existing bank-aware tracer | FCEUX CDL |
|---|---|---|
| Execution entries | `BEXEC` with frame, cycle, PC, active bank, window, bank offset, PRG offset, file offset, registers, opcode bytes, trace window id | Bit 0 per physical byte, cumulative |
| Coverage duration | Dense `BEXEC` only in bounded trace windows (frames 1, 19–22, 620, 900, 1060; 45,213 events in v2 run); mapper writes across whole 1,200-frame run (11,581 writes) | Whole logging session if left on; compact fixed-size file |
| Data reads | Not recorded (only selected PPU/mapper/watch hooks) | Yes, bit 1 + indirect bit `0x20` |
| Code/data classification | Only via static analysis | Direct runtime code/data marks |
| Bank transitions / mapper writes | `BMAP` with raw/effective value, before/after bank, region, CIC flag | None |
| Temporal ordering / frame / cycle / registers | Yes | None |
| Physical PRG attribution | Explicit five-field record per event | Implicit physical PRG offset index; no bank field |
| CHR-RAM | Captured separately via Lua PPU reads | Not in `.cdl` for CHR-RAM |
| Independence | Same FCEUX emulator and mapper implementation; Lua callback instrumentation | Same FCEUX emulator and mapper implementation; core debug hook instrumentation |

[Measured] figures from `analysis-run-v2/traces/bank_trace_summary.json` and `bank_trace_raw.txt`: banks observed in `BEXEC` 0 (423), 8 (472), 11 (958), 12 (16), 15 (43,344); `BEXEC` distinct PCs per bank 0: 232, 8: 105, 11: 31, 12: 16, 15: 655.

**Assessment:** CDL is not redundant with the existing tracer for data reads and whole-session code coverage, and it is much more compact for persistent coverage. It is weaker for causality (no ordering, cycles, registers, or bank-switch events) and depends on the same emulator/mapper implementation, so it is *complementary independent evidence*, not a replacement. The strongest unique contributions are (a) data-read identification across the entire run, (b) code coverage outside the bounded dense trace windows, and (c) a compact per-run artifact that can be merged across sessions.

### B4. Integration proposal (not yet implemented)

If the experiment in §8 confirms correct mapper-71 physical attribution:

1. Add a pure-Python, standard-library-only CDL module (working name `src/rom_inspector/cdl.py`):
   - Parse PRG (and optional CHR ROM) bytes; validate length against expected PRG size from `MapperProfile`/`ParsedRom`; record file SHA-256 and source path.
   - Flag model: code/data/8 KiB-area/indirect-code/indirect-data/low-area bits; helpers for code/data/both/unlogged classification.
   - Canonical mapping: `AddressTranslator.prg_offset_to_record(offset)` gives the five-field `AddressRecord`; per-bank coverage summaries and per-bank code/data sets.
   - Evidence join with existing bank trace: accept parsed `BEXEC` events (by PRG offset) and classify agreement/conflict (e.g., trace-executed offset not marked code in CDL; CDL code offset never executed in trace windows; CDL data offset statically disassembled as code). Distinguish "not observed" from "contradicted".
   - Merge multiple CDL files by OR, retaining source list and conflicts.
2. CLI integration: optional `--cdl PATH` (no effect when omitted; existing runs unchanged) that emits a `cdl_analysis.json` artifact and a short summary section in the report when a bank-aware profile is available.
3. Tests in `tests/test_cdl.py`: synthetic CDLs covering mapper-71 bank mapping for all 16 banks, fixed vs switchable windows, flag decoding, CHR-RAM length, optional CHR ROM length, truncation/oversize rejection, AA-bit first-access caveat, indirect flags, merge, and trace-join conflict classes.

No FCEUX source modification, no new third-party dependency, no change to `bank_trace.py` event format.

---

## 4. Other candidate tools (concise)

Only tools with a concrete potential benefit are listed. No installation or execution was performed.

| Tool | URL | Maintenance status | Main capabilities | Relevance to our ROM | Integration difficulty | Duplicates existing functionality? |
|---|---|---|---|---|---|---|
| **Mesen2** | <https://github.com/SourMesen/Mesen2> | Repository archived (read-only) as of inspection; last push 2026-06-04; 2.4k stars | NES debugger, trace logger, code/data logger per CPU/PPU memory type, Lua API including `getCdlData`, `getPrgRomOffset`/`getChrRomOffset`, memory callbacks | Could be an independent emulator validator for CDL and bank-aware coverage; same `CDLv2` concept but different header format ("CDLv2" + CRC32) | High: not installed in project, archived, different `.cdl` variant; would need separate capture and parser | Yes for debugging/tracing; adds cross-emulator independence only |
| **retrodisasm** | <https://github.com/retroenv/retrodisasm> | Active (pushed 2026-12-23) | Go tracing disassembler, outputs asm6/ca65/nesasm/retroasm, optional `-cdl`, execution-flow tracing, reassembly verify; mappers/banking experimental | Could cross-check static code/data separation using our CDL | Medium: external Go binary, no Python API; output format not our canonical model | Yes for disassembly; only validation value |
| **qalle2/nes-disasm** | <https://github.com/qalle2/nes-disasm> | Archived; last push 2025-06-29 | Python NES disassembler consuming FCEUX `.cdl` | Small reference for CDL→disassembly semantics | Low, but archived | Yes |
| **da65 (cc65)** / **NERD** | <https://github.com/cc65/cc65>, <https://github.com/Hexadecinull/NERD> | cc65 active; NERD pushed 2026-08 | 6502 disassembler with info/RANGE directives; NERD converts Mesen2 CDLv2 to da65 ranges and verifies rebuild | Downstream documented use of CDL; not needed for bank-aware analysis | N/A | Yes for disassembly; NERD explicitly does not support PRG > 32 KiB/banking |

**Conclusion:** no other tool is worth integrating now. Mesen2 is the only credible cross-emulator independent validator, but it is archived and requires a separate capture path; record it as a future option if CDL proves valuable and cross-emulator confirmation is needed. Static disassemblers duplicate our analysis and do not understand our five-field bank model.

---

## 5. Practical advantages and limitations

### GhidraNes

Advantages:
- Prebuilt Ghidra 12.1 extension asset exists; simple extension install; creates a `PRGnn` overlay block per physical bank and labels vectors/MMIO registers automatically; maps full 256 KiB at load time rather than snapshotting bank 0.

Limitations:
- NES 2.0 is unimplemented (TODO); our ROM loads only by header-field coincidence; submapper and mirroring ignored.
- Mapper 71 is a generic 16 KiB-bank grouping, not a mapper implementation; no register/CIC/fixed-window semantics.
- No bank-switch control flow, no cross-bank references, no code/data separation, no runtime evidence.
- Fixed bank becomes an overlay (`PRG15`) rather than default space; naming and default addresses differ from our model; coexisting in one program conflicts.
- Open issue #39 reports vector-entry analysis failures on some banked ROMs (unmerged).
- Its loader creates a different project layout; replacing our custom loader/overlay stack would discard canonical five-field mapping, static bank resolution, runtime correlation, and reports without a demonstrated gain.

### FCEUX CDL

Advantages:
- Physical PRG-offset indexing verified in source; correct for mapper 71's switchable bank across transitions.
- Adds whole-session cumulative code coverage and data-read/indirect-read evidence not present in our tracer; compact 262 KiB file for our ROM.
- Lua `cdlog` library exists in source for scripted capture (subject to `__WIN_DRIVER__` build check).
- Straightforward mapping to canonical `AddressRecord` by PRG offset.

Limitations:
- Cumulative bitmask only; no ordering, cycles, frames, registers, bank writes, or write data.
- No ROM hash/header; association is file naming; needs external validation.
- First-access semantics make CPU-area/indirect bits potentially stale.
- FCEUX mapper-71 write decode differs from our profile for `$8000-$BFFF` (unexercised in our trace) and does not model CIC latch.
- Same emulator and mapper implementation as our tracer, so it is independent in instrumentation, not in emulation semantics.
- Local FCEUX build may be Qt (where Lua CDL functions are no-ops); must verify before relying on scripted capture.

---

## 6. Risks and unknowns

- GhidraNes 12.1 asset compatibility with Ghidra 12.1.4: **[Unverified]**; release matrix targets 12.1 only.
- Isolated Ghidra extension installation without touching main install/user profile: must verify profile redirection; fallback is a self-contained Ghidra copy or stopping.
- FCEUX portable binary build flavour and whether Lua `cdlog` works headlessly: **[Unverified]**.
- FCEUX auto-save/ROM-folder `.cdl` could write next to the input ROM; experiment must copy the ROM into the isolated directory and use explicit CDL save paths.
- CDL capture session length matches existing 1,200-frame scripted session only; gameplay coverage beyond that session is not evaluated.
- Existing `output/analysis-run*` and Phase 1.5/2 artifacts must remain untouched; all experiments write only under `output/phase-3a-external-tools/`.

---

## 7. Recommended decisions per candidate

1. **GhidraNes — Use for independent validation only (not integrated).** Run one isolated load/analysis experiment in Iteration 2 to confirm the source-based conclusion on the real ROM under Ghidra 12.1.4. Do not replace our loader/overlay script and do not install into the main Ghidra profile. If the experiment fails or confirms generic-only behaviour, record it and close the candidate. Selected components (MMIO labels) are not worth adding.
2. **FCEUX CDL — Integrate the CDL evidence component** (parser + canonical mapping + optional `--cdl` CLI/report output + tests), provided the isolated experiment confirms correct physical offset attribution and transcript capture on this binary. Keep the existing bank-aware tracer unchanged as the source of temporal/bank-transition evidence.
3. **Other tools — Reject for integration now.** Revisit Mesen2 only if cross-emulator validation becomes a requirement later.

---

## 8. Iteration 2 plan and single approval request

Approve or reject the following consolidated plan as a whole. Nothing below has been executed yet.

### Experiment E1 — GhidraNes isolated compatibility and load test

- **What:** Download the prebuilt `ghidra_12.1_4c41964_20260531_GhidraNes.zip` from the `v20260531` GitHub release into `output/phase-3a-external-tools/ghidranes/`; install/load it only in an isolated Ghidra user-settings/home directory under the same path; create an isolated Ghidra project there; headless-import the unmodified ROM using the "NES ROM" loader; run default analysis; export (via a small script stored in the isolated directory) memory blocks/address spaces, block contents checksums vs PRG slices, symbols/functions/vector targets, instruction/function counts, and loader/analyzer log.
- **Expected evidence:** whether the 12.1 zip loads on 12.1.4; whether NES 2.0 header is accepted and mapped as predicted (16 × 16 KiB blocks, mapper 71); whether reset/NMI functions are analyzed (issue #39); exact overlay names/default spaces vs our model; any decompiler/function output worth reusing.
- **Files touched:** only new files under `output/phase-3a-external-tools/ghidranes/` (and the isolated Ghidra user home/project inside it). The main Ghidra installation `C:\Leonov\ghidra_12.1.4_PUBLIC`, existing Ghidra projects, Ghidra MCP, ROM Inspector source, and the ROM are not modified. If Ghidra cannot be redirected to an isolated user home/settings dir, stop and report instead of writing to the default profile, or use a self-contained Ghidra copy under the isolated directory only if approved as part of this plan.
- **Rollback:** delete `output/phase-3a-external-tools/ghidranes/`; verify before/after snapshots of `C:\Leonov\ghidra_12.1.4_PUBLIC` and the default Ghidra user profile are unchanged.

### Experiment E2 — FCEUX CDL capture and attribution verification

- **What:** Create an isolated portable FCEUX copy under `output/phase-3a-external-tools/fceux/` (copying the local `tools/fceux/fceux64.exe` plus required DLLs/Lua runtime from the same installed version, no main-install changes) and a byte-identical copy of the ROM under the same tree (hash checked). Run FCEUX with an isolated Lua script that mirrors the existing 1,200-frame input timeline from `output/analysis-run-v2/traces/fceux_capture.lua`, calls `cdlog.startcdlogging()` via `pcall`, saves the result with `cdlog.savecdlogfileas()` to `output/phase-3a-external-tools/cdl/dizzy_session.cdl`, pauses, records `cdlog` availability, and exits. No writes to `tools/fceux/` or `input/`.
- **Analysis:** verify `.cdl` size = 262,144 bytes; parse flags; compare every `BEXEC` PRG offset from the existing read-only `analysis-run-v2/traces/bank_trace_raw.txt` against CDL bit 0 (expect consistent marking where the CDL session covers the same window; classify discrepancies); inspect per-bank code/data/unlogged counts for banks 0–15; verify switchable-bank offsets (e.g. bank 11 `$BBB6` at PRG `0x2FBB6`, bank 8 `$92B2` at `0x212B2`, bank 12 `$B500` at `0x33000`) and fixed bank 15 offsets; check AA bits and indirect flags on samples; confirm no CHR section.
- **Files touched:** only new files under `output/phase-3a-external-tools/cdl/` and `output/phase-3a-external-tools/fceux/`.
- **Rollback:** delete `output/phase-3a-external-tools/`; verify the input ROM SHA-256 and `output/analysis-run*` hashes unchanged; snapshot `tools/fceux` before/after to confirm no writes.

### Implementation I1 — CDL integration (conditional on E2 evidence)

- **New:** `src/rom_inspector/cdl.py` — parser, validation, flag model, canonical mapping via `AddressTranslator`, per-bank summaries, merge, join/conflict classification against `BEXEC` trace events.
- **New:** `tests/test_cdl.py` — synthetic tests for address mapping, flags, length/edge cases, merge, trace join/conflicts.
- **Modified (additive, backward compatible):** `src/rom_inspector/cli.py` — optional `--cdl PATH` argument; `src/rom_inspector/bank_report.py` or `report_generator.py` — concise CDL section only when CDL data is present. No change to default outputs when `--cdl` is omitted. No change to `bank_trace.py` event format, `mapper_profile.py`, `address_model.py`, or existing run directories.
- **Outcome if E2 shows Lua CDL is unavailable or attribution is wrong:** do not implement I1; document the limitation, keep the parser idea deferred, and close CDL as "defer pending capture method".
- **Verification:** run full existing test suite plus new tests; verify ROM SHA-256 unchanged; verify `output/analysis-run/`, `output/analysis-run-v2/`, `output/phase-1.5-scratch/`, `output/phase-2-work/` unchanged; no new dependencies; no Ghidra MCP/config changes.

### Final documentation

Append a concise "Iteration 2 implementation summary" to this same file (`docs/phase-3a/EXTERNAL_TOOLS_EVALUATION.md`) with experiment observations, changed files, test results, final adopt/reject decisions, and remaining limitations. No additional documents unless a technical reference is genuinely necessary.

### Approval request

Please approve this consolidated Iteration 2 plan (E1, E2, and conditional I1 with the stated file changes and isolation/rollback rules). Once approved, I will execute the experiments, implement CDL integration only if the evidence justifies it, run tests and hash checks, and update this report.

---

## 9. Iteration 2 implementation summary (final)

Date: 2026-12-24. All experiments ran only under `output/phase-3a-external-tools/`. The ROM SHA-256 before and after is `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`. A preservation manifest (`output/phase-3a-external-tools/preservation_manifest_before.json`) covering 534 files in `input/` (ROM), `output/analysis-run/`, `output/analysis-run-v2/`, `output/phase-1.5-scratch/`, `output/phase-2-work/`, `tools/fceux/` and `docs/phase-1.5/` was re-checked after all work: **0 changed, 0 missing**. The default user profile `C:\Users\borim\.ghidra` was not created; the main Ghidra installation and Ghidra MCP were not modified. No new Python, Java or external dependencies were added.

### 9.1 E1 — GhidraNes isolated compatibility and load test

- **Setup [measured]:** downloaded release asset `ghidra_12.1_4c41964_20260531_GhidraNes.zip` (SHA-256 `d73b5671ed12904fc8daeda65ca6910d7e441cca3e2d9d0a19389e7f08b9caf3`) into `output/phase-3a-external-tools/ghidranes/download/`. Extracted it under an isolated Ghidra user-settings tree (`ghidranes/settings/.../Extensions/GhidraNes`) and ran `C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat` with `application.settingsdir`, `user.home`, `application.tempdir`, `application.cachedir` and `ghidra.external.modules` redirected into `ghidranes/`. Extension load was confirmed by Ghidra's script-path listing and by the `NES ROM` loader log.
- **Header/loader [measured]:** FCEUX-independent import log confirms GhidraNes accepted the NES 2.0 ROM and logged `PRG ROM size: 262144 bytes, 16 banks of size 16384 bytes`, `CHR ROM size: 0 bytes`, `Created mapper: MMC1Mapper for mapper number: 71`, `No CHR bank sizes found for mapper 71`. NES 2.0 header fields were not parsed; values match by header-field coincidence as predicted in §2/A2.
- **Memory model [measured]:** created 16 overlay address spaces `PRG00`–`PRG15` plus `RAM` and `OTHER`; `PRG00`–`PRG14` blocks are at `$8000-$BFFF`, `PRG15` is at `$C000-$FFFF`. SHA-256 of every `PRGnn` block equals the SHA-256 of the corresponding 16 KiB physical PRG bank slice (16/16 matches). The default `RAM` space contains uninitialized `PRG_ROM` (`$8000-$FFFF`), `SRAM` (`$6000-$7FFF`) and RAM/PPU/APU mirror blocks. This confirms the overlay naming and fixed-bank-as-overlay model differs from ROM Inspector's `bank00`–`bank14` + physical fixed bank model.
- **Analysis [measured]:** default auto-analysis produced 1,380 instructions and 61 functions: 42 functions in `PRG15` (including `reset` at `PRG15::ee20`, `vblank` at `PRG15::c007`; vector labels `NMI`/`RES`/`IRQ` at `PRG15::fffa/fffc/fffe`, external entry points `PRG15::fff9`, `PRG15::c007`, `PRG15::ee20`; no function at the IRQ target `PRG15::fff9`), 19 one-address functions in default `RAM` at `$8000-$BFFF` (e.g. `FUN_8001`, `FUN_80e7`, `FUN_90f9`, `FUN_bbb6`, corresponding to fixed-bank call targets but not mapped to physical overlays), and **0 functions/instructions in `PRG00`–`PRG14`**. Open issue #39's reset/NMI failure did not reproduce on this ROM, but the default-RAM functions confirm that cross-bank targets are not resolved by the extension. No reusable capability beyond the previously noted MMIO label list was found.
- **Artifacts:** `ghidranes/export/ghidranes_export.json`, `ghidranes_export_stdout.log`, `ghidranes_headless.log`, and isolated project `ghidranes/project/GhidraNesEval.*`.
- **Final decision — GhidraNes: Reject for integration/replacement.** The isolated test confirmed the source-based conclusion (NES 2.0 TODO, generic MMC1 mapper handling for mapper 71, no dynamic bank switching or cross-bank references). No components were integrated; the experiment artifacts are kept as validation evidence only.

### 9.2 E2 — FCEUX CDL capture and attribution verification

- **Setup [measured]:** copied the local FCEUX 2.8.1 portable files into `output/phase-3a-external-tools/fceux/` and a byte-identical ROM copy to `fceux/rom/dizzy.nes`. Ran the isolated Lua capture script `cdl/cdl_capture.lua` for the same 1,200-frame input timeline as `analysis-run-v2/traces/fceux_capture.lua`.
- **Tooling finding [measured]:** in the local FCEUX Win32-driver build the Lua `cdlog` table exists (all nine functions), but calling `cdlog.startcdlogging()` without first opening the Code/Data Logger dialog crashed on the first frame because `CDLoggerROMChanged()` only allocates the CDL buffers when `hCDLogger` exists. Calling `cdlog.docdlogger()` first, then `resetcdlog()`/`startcdlogging()`/`savecdlogfileas()` works. This is recorded as an FCEUX capture limitation; the production ROM Inspector emulator stage was not modified to call `docdlogger()`.
- **CDL output [measured]:** `cdl/dizzy_session.cdl`, exactly 262,144 bytes (PRG only; no CHR part for CHR-RAM), SHA-256 `cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918`. Totals: 11,001 code bytes, 19,351 data bytes (93 both), 231,885 unlogged bytes, 24 indirect-code bytes, 17,829 indirect-data bytes, 0 below-`$8000` bytes. Notable per-bank code/data counts: bank 0 1813/63, bank 7 0/6288, bank 8 1687/3808, bank 11 63/224, bank 12 2379/3199, bank 13 108/1928, bank 15 4394/1375.
- **Physical attribution verification [measured]:** joined against the existing read-only `analysis-run-v2/traces/bank_trace_events.ndjson` (56,846 events; 45,213 EXEC events across banks 0/8/11/12/15). All **1,039** unique PRG offsets executed in the trace windows were marked code in the CDL (`trace_offsets_not_marked_code = 0`, agreement ratio 1.0), including switchable-bank offsets (e.g. bank 11 `$BBB6` = PRG `0x2FBB6`, bank 8 `$92B2` = PRG `0x212B2`, bank 12 `$B500` = PRG `0x33500`) and fixed bank 15. All 45,213 trace events had `0x0C` CPU-area bits consistent with their CPU addresses (0 mismatches). The CDL contains 9,962 code bytes outside the bounded dense trace windows (whole-session coverage) and 19,351 data bytes not captured by the bank-aware tracer.
- **Emulator-model limitations recorded (not hardware-profile changes):** FCEUX 2.8.1 `src/boards/71.cpp` treats writes to `$8000-$BFFF` other than `$9000-$9FFF` as mapper bank-register writes while the ROM Inspector mapper 71 submapper 0 profile treats that window as monitored non-bank; the observed v2 trace had zero writes there. FCEUX also does not model the `$E000-$FFFF` CIC stun latch (writes still change the bank register). Both are written into `cdl_analysis.json` and the report section; `mapper_profile.py` was not changed. Other recorded limitations: CDL flags are cumulative and first-access-only for area/indirect bits; no ordering/cycle/frame/register/bank-write evidence; no ROM hash/header; CHR-RAM absent from `.cdl`.
- **Final decision — FCEUX CDL: Integrate selected component (implemented).** Parser, canonical mapping, trace join, optional CLI flag, report section and tests are implemented. CDL capture remains an external isolated-script procedure; no automatic CDL capture was added to `emulator_analyzer.py`, and the existing bank-aware tracer remains unchanged as the temporal/bank-transition evidence source.

### 9.3 I1 — CDL integration: changed files

| File | Change |
|---|---|
| `src/rom_inspector/cdl.py` | **New.** Standard-library-only CDL parser (`parse_cdl`, `load_cdl`), flag model and helpers (`CdlImage`), exact PRG/CHR length validation, merge by bitwise OR, canonical per-bank summary (`summarize_prg`) using `AddressTranslator.prg_offset_to_record`, trace join (`join_with_trace`, `iter_trace_events`), `analyze_cdl` document builder, and recorded emulator-model limitations (`CDL_LIMITATIONS`). |
| `src/rom_inspector/cli.py` | Added optional `--cdl PATH`; added `cdl` stage status and `results["cdl"]`; after the emulator stage, maps the CDL, joins against `traces/bank_trace_events.ndjson` when present, and writes `cdl_analysis.json`. Default behaviour when `--cdl` is omitted is unchanged; CDL errors fail gracefully without aborting the analysis. |
| `src/rom_inspector/bank_report.py` | Added `cdl_markdown(results)` rendering the Phase 3A CDL coverage section, per-bank table, trace-join table/mismatch samples, emulator-model limitations and artifact link. |
| `src/rom_inspector/report_generator.py` | Hooked `bank_report.cdl_markdown` into the Dynamic Analysis section, including the no-emulator and failed-emulator early-return paths so `--cdl` works without `--emulator`. |
| `tests/test_cdl.py` | **New.** 13 synthetic tests covering parser validation, flags/classification, merge, mapper-71 physical bank attribution and canonical five-field mapping, trace join/mismatches, NDJSON parsing, CLI `--cdl` behaviour, default-run backward compatibility, failure handling, and `--cdl` without `--bank-aware`. |

No changes were made to `address_model.py`, `mapper_profile.py`, `bank_trace.py`, `emulator_analyzer.py`, the Ghidra overlay script, Ghidra installation/configuration, Ghidra MCP, or any previous run/output directory.

### 9.4 Verification results

- **End-to-end CLI run [measured]:** isolated run `output/phase-3a-external-tools/cdl-integration-run/` with `--bank-aware --emulator --emulator-path output/phase-3a-external-tools/fceux/fceux64.exe --cdl output/phase-3a-external-tools/cdl/dizzy_session.cdl`: all stages `ok`; `cdl_analysis.json` reports 11,001 code / 19,351 data bytes, 45,213 EXEC events, 1,039 unique PRG offsets, **0 mismatches**, agreement 1.0; `ROM_ANALYSIS_REPORT.md` contains the new `### FCEUX Code/Data Logger coverage (Phase 3A)` section and emulator-model limitation notes.
- **Tests:** new `tests/test_cdl.py`: **13 passed**. Full suite: **116 passed** (103 pre-existing + 13 new) in 1.88 s.
- **Preservation:** 534 preserved files unchanged; ROM SHA-256 unchanged; default `.ghidra` profile absent; no changes to `output/analysis-run/`, `output/analysis-run-v2/`, `output/phase-1.5-scratch/`, `output/phase-2-work/`, `tools/fceux/`, or `docs/phase-1.5/`.
- **Isolated artifacts:** `ghidranes/` (download, isolated settings/home/project, export JSON/logs), `cdl/` (capture script, `.cdl`, logs), `fceux/` (portable copy + ROM copy + config), `cdl-integration-run/` (end-to-end run outputs), `preservation_manifest_before.json`.

### 9.5 Remaining limitations and deliberately not implemented

- GhidraNes remains unintegrated and its NES 2.0 TODO, generic mapper-71 mapping, overlay naming/fixed-bank model conflict, and open issue #39 remain external project limitations; it remains useful only as an optional isolated comparison reference.
- CDL capture is not automatic in the production emulator stage; the isolated capture requires `cdlog.docdlogger()` due the Win32-driver CDL buffer initialization issue, and FCEUX's mapper-71 write decode/CIC-model differences are documented as emulator-model limitations rather than fixed or accommodated in the hardware profile.
- CDL evidence is cumulative and carries no temporal order, cycles, frames, registers, mapper writes or bank transitions; it cannot distinguish first-access area/indirect bits from later accesses. The existing bank-aware tracer remains required for those facts. CDL capture was evaluated for mapper 71 submapper 0 on this ROM only; CHR-ROM CDL sections are parsed/validated but not exercised by this CHR-RAM ROM.
- No other candidate tools (Mesen2, retrodisasm, da65/NERD, qalle2/nes-disasm) were installed or integrated; they remain rejected/deferred for the reasons in §4.

