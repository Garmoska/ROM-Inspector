# ROM Inspector vs MesenCE — Capability Comparison and Application to Phases 4 and 5

Scope: comparison of the existing ROM Inspector pipeline (FCEUX 2.8.1 + Ghidra 12.1.4 + CDL)
with MesenCE at commit `d4fd23ec48806984f741be6bc186a648815c8ca2`, plus experimental
cross-emulator results on the Dizzy ROM. Evidence labels as in `MESENCE_ARCHITECTURE.md` §0.

---

## 1. Existing ROM Inspector pipeline (baseline)

Relevant components (read-only inspection, not modified):

| Area | Existing implementation |
|---|---|
| ROM parsing / header | `src/rom_inspector/rom_parser.py` (iNES 1.0 + NES 2.0, warnings, sizes, submapper, mirroring, CHR-RAM) |
| Hardware model | `src/rom_inspector/mapper_profile.py` (mapper 71 submapper 0 immutable `MapperProfile`, monitored regions, provenance) |
| Address model | `src/rom_inspector/address_model.py` (`AddressTranslator`, canonical five-field `AddressRecord`: physical bank, CPU address, bank offset, PRG offset, file offset; `bank_map.json`) |
| Static bank-state analysis | `src/rom_inspector/bank_resolver.py` (fixed-bank CFG propagation, `CONFIRMED/INFERRED/AMBIGUOUS/UNRESOLVED`; 21 sites on Dizzy), `bank_report.py` |
| Static code / Ghidra | `cpu6502.py`, `code_analyzer.py`, `ghidra_adapter.py`, `ghidra_scripts/NesBankOverlayAnalysis.java` (bank00–bank14 overlays, explicit cross-bank functions/references, decompiles) |
| FCEUX runtime capture | `emulator_analyzer.py`: generates `traces/fceux_capture.lua`, launches `fceux64.exe -lua`, 1,200-frame timeline, screenshots every 60 frames, state captures at 240/600/960/1200 (RAM 2,048 B, CHR pattern `$0000-$1FFF` 8,192 B, nametable `$2000-$2FFF` 4,096 B, palette `$3F00-$3F1F` 32 B), register snapshots, 4 × 2,000-instruction CPU traces, PPU register write counters (`$2000-$2007`), OAM DMA (`$4014`) count, controller reads (`$4016`), legacy mapper-write log (`$C000-$FFFF`, capped 3,000), bank-aware extension: `memory.registerexec` over `$8000-$FFFF` producing `BEXEC` records with active bank/PRG offset/registers/opcode, `BMAP` mapper writes with raw/effective value/before/after bank/region/CIC flag, `BOTHER` `$8000-$BFFF` writes, `BWATCH` single-address exec watchpoints (log capped 50 per watch; event buffer 200,000), `memory.registerwrite` hooks on `$C000-$FFFF` and `$8000-$BFFF` |
| Trace post-processing | `bank_trace.py` (joins `BEXEC` with PRG opcode bytes, five-field addresses, verification cases, static/dynamic join, mismatch detection; outputs `bank_trace_raw.txt`, `bank_trace_events.ndjson`, `bank_trace_summary.json`, `cross_bank_runtime_evidence.json`) |
| CDL | `cdl.py` (pure-Python FCEUX `.cdl` parser, canonical mapping by PRG offset, per-bank summary, merge, trace join; integrated via `--cdl`); capture done in isolated experiment (`output/phase-3a-external-tools/cdl/`) because FCEUX's Lua `cdlog` needs `docdlogger()` first |
| Semantic reconstruction | Phase 4 (`docs/phase-4/`: bank-8 APU driver, 18 functions, 33 claims, 14 runtime observations) and Phase 5 (`docs/phase-5/`: room/graphics pipeline, 50 functions, 33 claims, byte-exact room 0 validation) |

What the existing pipeline does **not** capture from the emulator: APU channel internal state,
exact PPU-bus write stream (address + value for `$2007` data writes / VRAM writes), direct
nametable/CHR-RAM/palette reads at arbitrary times (only four snapshots), typed memory spaces
side-effect-free, per-address access counters, save states during execution, step-back/rewind,
call-stack/profiler data, mapper page tables directly (bank is reconstructed by Lua from writes),
or a single-pass full-memory/PPU/APU timeline. FCEUX CPU traces are bounded to 2,000 instructions
at four frames and are bank-agnostic except for the derived `BEXEC` bank field.

---

## 2. Feature comparison table

Classification legend: **Used** = already used by ROM Inspector; **Available, unused** = present in
MesenCE but not currently used by our pipeline; **New** = capability not available in our current
stack; **Custom** = would require custom instrumentation/adapter code.

| Capability | Existing FCEUX implementation | MesenCE implementation | Classification | Potential benefit |
|---|---|---|---|---|
| **Mapper 71 support** | FCEUX 2.8.1 `src/boards/71.cpp` (`M71Write`: `$9000-$9FFF` sets one-screen mirroring, else `preg = V`; `Sync`: `setprg16(0x8000,preg)`, `setprg16(0xC000,~0)`, `setchr8(0)`). Diverges from our profile at `$8000-$BFFF` (bank-select in FCEUX) and does not model CIC latch. | `Core/NES/Mappers/Codemasters/BF909x.h` (`BF909x`), `MapperFactory.cpp:363`: 16 KiB PRG pages, fixed last bank, 8 KiB CHR page, NES 2.0 submapper check (submapper 1 → Firehawk mode), `$9000` auto-detect, writes `< $C000` = mirroring when in Firehawk mode, full-value modulo page select. Diverges from our profile similarly at `$8000-$BFFF`; no CIC latch. Verified: identical bank states on Dizzy's observed write sequence. | Used (runtime reference) / available | Independent second implementation; both agree on all Dizzy-relevant behaviour; the `$8000-$BFFF` question remains a documented, unexercised hardware-model divergence (not resolvable by either emulator alone). |
| **Bank-state visibility** | Derived in Lua: `active_bank` updated on writes to `$C000-$FFFF` (mask 0x0F % count), recorded per `BEXEC`/`BMAP`; no native query; bank attribution verified 0 mismatches against CDL/five-field model in v2 run. | Native mapping tables `_prgPages[0x100]`, `_prgMemoryOffset[0x100]`; `BaseMapper::GetState()` → `CartridgeState.PrgMemoryOffset[0x100]`; Lua: `convertAddress(0x8000, nesMemory)` → physical PRG byte offset (bank = offset/0x4000), `getState()["mapper.bf9097Mode"]`, `mapper.chrMemoryOffset*`; C ABI `GetConsoleState` (full), `GetAbsoluteAddress`. Caveat: write callbacks are pre-write. | Available, unused | Ground-truth bank state without reconstructing it from writes; independent validation of `cross_bank_resolution.json` sites and our `bank_map.json`; can catch cases where a write is ignored or aliases differently. Experiment: `$8000` → bank 4 at frame 1, bank 12 at frame 30; `$93A2` → `0x213A2` bank 8 at driver entry. |
| **CPU execution trace** | Lua `memory.registerexec($8000-$FFFF)` dense windows: 4 × 2,000 instructions at frames 1, 621, 901, 1061 (plus bank-aware `BEXEC` 45,213 events in v2 run across the same windows); `bank_trace.py` enriches opcodes. | Built-in Trace Logger (`NesTraceLogger`/`BaseTraceLogger`, 30,000-row ring; disassembly, registers, flags, PPU scanline/cycle/frame; text file via C ABI `StartLogTraceToFile`, enabled via `SetTraceOptions`). Lua: `addMemoryCallback(..., exec, start, end)` over sparse ranges (exact, our probes: `$D50B`/`$93A2` every frame, `$80E7` 705,577 hits) + `getState()` registers. | Trace logger: Available, unused; exec-range hooks: Available, unused (alternative instrumentation) | Full-session, address-selective or range-selective execution evidence without 2,000-instruction windows; e.g. proved NMI→bank-8 dispatch on all 864 frames 340–1204 rather than three sampled windows; trace logger gives full disassembly rows (C ABI) for bounded windows. |
| **Memory access trace** | Only targeted hooks: mapper write log (`$C000-$FFFF` + bank-aware `BMAP`), PPU register write *counters* (`$2000-$2007`, no data addresses), OAM DMA count, controller read count, watchpoints (exec only), CDL cumulative code/data bits. No data-read/write value trace. | Lua read/write callbacks on CPU bus (`nesMemory`/`nesDebug`), PPU bus (`nesPpuMemory`), or absolute memories (`nesChrRam`, `nesNametableRam`, `nesPaletteRam`, `nesSpriteRam`, `nesPrgRom`, `nesInternalRam`, …); callback gets address+value and may override; mapper/PPU write callbacks fire before mutation. C ABI: trace logger logs non-exec read/write operations too, event viewer (NMI/IRQ/DMA/sprite-0/register events), access counters. | New capability (not currently captured) | Exact PPU write stream (verified: 31,648 CHR + 17,665 NT + 19,819 palette writes in 1,205 frames with CPU PC); exact APU register write stream; exact ROM data-read attribution per bank; can answer Phase 5 open questions (which code writes the 6 HUD cells / 5 sprite-palette entries) and Phase 4 timing questions. Must manage volume/overhead. |
| **Register snapshots** | `memory.getregister("pc"/"a"/"x"/"y"/"s"/"p")` at capture frames (4 snapshots) and inside dense trace windows; `debugger.getcyclescount()`. | `getState()["cpu.*"]`, `getCpuState()`, `getState()["ppu.*"]`, `getState()["apu.*"]`, `getState()["mapper.*"]`; C ABI `GetCpuState`/`GetPpuState`/`GetConsoleState`; full savestates in exec callbacks. | Available, unused (existing used at 4 frames) | Rich typed snapshots (CPU + PPU + APU + mapper) at arbitrary event-driven points (e.g. every NMI, every write to a target register), not just four frames. Verified `getCpuState` keys and complete state inventory. |
| **PPU / CHR inspection** | 4 snapshots each of CHR pattern `$0000-$1FFF`, nametable `$2000-$2FFF`, palette `$3F00-$3F1F` via `ppu.readbyterange`; screenshots; renderer in `graphics_analyzer.py`; CDL CHR part absent for CHR-RAM games. | Direct memory types: `nesChrRam` (8,192 B), `nesChrRom` (0), `nesNametableRam` (2,048 B physical), `nesPaletteRam` (32 B), `nesSpriteRam` (256 B), `nesSecondarySpriteRam` (32 B), relative `nesPpuMemory` (16 KiB, address-translated, includes mirroring) / `nesPpuDebug`; PPU write callbacks with exact VRAM address; PPU tools/tile+sprite+palette viewers via C ABI/UI; mirroring via `convertAddress`. Verified byte-identical CHR-RAM/NT at frames 600/960/1200 vs FCEUX. | Available, unused (equivalent snapshots used) | More memory types, arbitrary capture times/events, and full write stream rather than four snapshots; PPU viewers (tilemap/sprite/palette) available for human inspection. No game-format awareness. |
| **APU inspection** | None (FCEUX Lua has no APU state exposure in our script; only mapped writes to `$4000-$4017` would be visible if hooked, and they are not). Phase 4 used static disassembly + RAM snapshots + trace windows. | `getState()` exposes full channel state: square1/2 duty, dutyPos, realPeriod, timer, envelope (volume/counter/divider/constantVolume/start/lengthCounter.*), sweep; triangle linear counter/linear control/sequence/timer/length; noise modeFlag/shiftRegister/timer/envelope/length; DMC sampleAddr/length/currentAddr/bytesRemaining/outputLevel/timer/irq/loop; frame counter. CPU write callbacks on `$4000-$4017` give register write stream. Register Viewer APU tab (UI). | New capability | Direct runtime validation of Phase 4 §4.2 (channel-specific meanings of `$4000/$4002/$4003,X` writes), envelope/vibrato/arpeggio/bend effects, tempo-count discrepancy (§11), SFX override register effects — without inferring from RAM only. |
| **Code/Data coverage** | FCEUX CDL (`.cdl`, 262,144 B PRG only for CHR-RAM; bits: code 0x01, data 0x02, area 0x0C, indirect code 0x10, indirect data 0x20, low-area 0x80; first-access semantics for area/indirect bits); captured in isolated experiment with `docdlogger()` workaround; parsed/joined by `cdl.py`; whole-session cumulative. | Built-in CDL while debugger attached: flags Code 0x01, Data 0x02, JumpTarget 0x04, SubEntryPoint 0x08 (JSR/BRK and non-fallthrough branch/jump targets), NES PCM 0x80; CDLv2 file = `"CDLv2"` + CRC32 + PRG bytes (+ CHR-ROM bytes if present); auto load/save to `Debugger/NES/<rom>.cdl`, `AutoResetCdl`; Lua `getCdlData(nesPrgRom)`; C ABI save/load/stats/functions. No drawn-CHR-RAM CDL. | Available, unused (FCEUX CDL already integrated) | Independent CDL cross-check with extra semantic bits (JumpTarget/SubEntryPoint/PCM) and CRC binding; experiment: all 11,001 FCEUX code bytes are also marked code in MesenCE, MesenCE adds 533 code bytes; 10 PRG banks match exactly in code/data counts; differences in banks 8/12/15 explained by cumulative multi-session MesenCE CDL and frame alignment. |
| **Lua automation** | FCEUX 2.8.1 Lua 5.1: frame loop with `emu.frameadvance`, `memory.registerexec`/`registerwrite`/`registerread`, `memory.getregister`, `memory.readbyterange`, `ppu.readbyterange`, `gui.savescreenshotas`, `joypad.set`, `debugger.getcyclescount`, `cdl.*`; script is a flat coroutine-style loop; one callback per address. | MesenCE Lua 5.5.1: event-driven (`startFrame`/`endFrame`/`inputPolled`/`Nmi`/`Irq`/`CodeBreak`/…), memory callbacks read/write/exec with value override, typed memory spaces, `convertAddress`, state/savestate, access counters, CDL getter, HUD drawing, input table; scripts run synchronously on emulation thread with 1 s per-callback watchdog and default-sandboxed I/O/OS. No `frameadvance`, no breakpoint/trace-logger/profiler/callstack Lua APIs. | Available (new dialect, not drop-in) | Richer state access and typed memory; requires new scripts (our probes demonstrate feasibility); existing FCEUX Lua scripts are not portable. |
| **External automation** | FCEUX launched as subprocess `fceux64.exe -lua script.lua rom.nes`; script writes all artifacts; exit via `emu.exit()` or `os.exit`; no IPC. | Headless `Mesen.exe --testRunner [--timeout=N] [--doNotSaveSettings] [--enableStdout] [--debug.scriptWindow.allowIoOsAccess=true] script.lua rom.nes`; exits with `emu.stop(code)`; or native C ABI `MesenCore.dll` (`InitDll`/`InitializeEmu`/`LoadRom`, debug exports, 89+43 UI imports); config switches via CLI; auto CDL file. Requires existing `settings.json`; sandbox/IO switch; testRunner is CI-oriented. Verified headless runs (1,205 frames ≈ 2.1–2.3 s). | New (MesenCE) / available | Python can drive MesenCE as a second subprocess backend without modifying either codebase; no persistent bidirectional channel unless using MesenCore.dll (licensing/coupling caveats). |
| **Trace export** | `traces/cpu_trace_*.txt` (4 × 2,000 lines), `bank_trace_raw.txt` → `bank_trace_events.ndjson` (56,846 events in v2), `cross_bank_runtime_evidence.json`, `cdl_analysis.json`. | Trace Logger file export via C ABI (`StartLogTraceToFile`; 30,000-row ring, text format configurable); Lua callbacks writing custom NDJSON with `io` (requires I/O switch; verified probes wrote files); `createSavestate` binary strings; C ABI `GetExecutionTrace` ring read. No Lua trace-logger API. | Custom (for NDJSON adapter), built-in available via C ABI/UI | Can export full PPU/APU/bank/exec event streams in our own schema; built-in trace logger covers bounded instruction windows through the C ABI. |
| CPU registers | 4 snapshots + trace lines | `getState()`/`getCpuState()`/C ABI | Used equivalent | — |
| Breakpoints (exec/read/write) | None in production script (only `registerexec` watchpoints/logging; FCEUX debugger GUI has breakpoints, not scripted). | Full conditional breakpoints (`SetBreakpoints`, UI); Lua only memory callbacks + `breakExecution`. | Available via C ABI/UI | Scripted conditional breaks through MesenCore.dll (requires licensing review); not needed for capture-only backend. |
| Frame/cycle stepping | Not scripted | Lua `step(count, stepType, cpuType)`, `breakExecution/resume`, event callbacks; C ABI `Step`; full StepType set incl. CpuCycleStep/PpuStep/PpuScanline/PpuFrame/SpecificScanline/RunToNmi/RunToIrq. | Available, unused | Precise stepping for interactive/automated debugging; in headless script mode stepping is still possible inside callbacks (not blocking). |
| Reverse execution / step-back | Not available in FCEUX Lua script; FCEUX has savestates but unused. | `StepBackManager` + rewind buffer (default 300 MB), `StepType::StepBack` (C ABI), Lua `emu.rewind(seconds)` in exec callback; History Viewer UI. | New capability | Replay/backtrack around a suspect write (e.g. HUD cell writer) without rerunning from frame 0; not exercised experimentally. |
| Call stack / profiler | Not available in FCEUX script. | `CallstackManager` + `Profiler`; C ABI `GetCallstack`, `GetProfilerData/Reset/GetCpuUsage`; UI windows. | New capability | Per-function call counts/inclusive/exclusive cycles over a session; call stack at breakpoints. |
| Debug symbols / labels | Ghidra symbols are offline, not fed to FCEUX. | Labels/comments (`LabelManager`), workspace JSON, import of `.mlb/.sym/.dbg/.cdb/.elf/.fns`, auto-load next to ROM; Lua `getLabelAddress`; C ABI `SetLabel`. | Available, unused | Could map our Ghidra/ROM Inspector function names into MesenCE for readable traces/views; read-only validation tool. |
| Events (NMI/IRQ/sprite-0/DMA/register/bg color) | Mapper writes / exec captures only; no event stream. | `NesEventManager` records per-frame debug events; C ABI `GetDebugEvents`, Event Viewer UI; Lua event callbacks `nmi`, `irq`, `startFrame`, `endFrame`, `inputPolled`, `stateLoaded`, etc. | Available (Lua NMI/IRQ events), unused | Per-frame NMI/IRQ and sprite-0 hit timing evidence; simple `nmi` event callback can count NMI dispatch frames. |

---

## 3. Summary of feature status (what we use, what is unused, what is new)

- **Already used (equivalents exist in our FCEUX pipeline):** header facts (also parsed by
  `rom_parser.py`), mapper 71 runtime bank switching, snapshot dumps of RAM/CHR/NT/palette at four
  frames, bounded CPU traces, mapper write log, bank-aware `BEXEC` trace, CDL coverage, Lua-driven
  capture and file export, screenshots, input injection, frame counting.
- **Available in MesenCE but unused:** built-in Trace Logger (via C ABI/UI), conditional
  breakpoints, stepping (cycle/scanline/frame/NMI/IRQ), step-back/rewind, callstack and profiler,
  event viewer (NMI/IRQ/sprite-0/DMA/register/bg-color), label/symbol import, PPU tile/sprite/
  palette viewers, access counters, `getCpuState`/`getPpuState`/`getConsoleState` typed state,
  CDLv2 JumpTarget/SubEntryPoint/PCM flags and CRC, save/load CDL, savestates inside exec
  callbacks, `convertAddress` bank/mirroring queries, mirroring-aware PPU memory reads.
- **Genuinely new runtime capabilities (not in our FCEUX capture):** full PPU-bus write stream
  with exact VRAM addresses/values and CPU PC; full APU register write stream plus deep APU channel
  state; typed/side-effect-separated memory spaces (`nesMemory`/`nesDebug`, `nesPpuMemory`/
  `nesPpuDebug`, physical `nesChrRam`/`nesNametableRam`/`nesPaletteRam`/`nesSpriteRam`); per-address
  read/write/exec access counters; hardware-truth mapper page tables (`CartridgeState`); event
  callbacks for NMI/IRQ/frame boundaries; reverse execution; call stack/profiler.
- **Would require custom instrumentation/adaptation:** a MesenCE-side Lua capture script producing
  the same artifact concepts as `emulator_analyzer.py` + `bank_trace.py` (bank-qualified `BEXEC`,
  `BMAP`, PPU/APU streams); a parser/adapter converting MesenCE CDLv2 and event files into
  ROM Inspector's canonical five-field schema; an orchestration layer to launch MesenCE headless
  and collect outputs. None of this is game-specific semantics.

---

## 4. Two-emulator independent runtime comparison (experimental)

Setup: MesenCE nightly (master artifact, 2026-12-24 build) headless `--testRunner` with
`probe5.lua` (1,205 frames, same input windows as the FCEUX run: Start 620–623, 820–823, 920–923,
1000–1003; Right 1060–1140). Input was injected in the `inputPolled` event callback. Existing
FCEUX artifacts read-only from `output/analysis-run-v2/traces/` and
`output/phase-3a-external-tools/cdl-integration-run/traces/`. MesenCE outputs in
`C:\Leonov\mesence-recon\run\out\`. [Experimental]

### 4.1 Timeline / function-entry agreement

| Event | FCEUX evidence (existing) | MesenCE probe5 | Agreement |
|---|---|---|---|
| Boot CIC-style delay writes `$FFF0/$FFF1 ← 04` (bank 4) | mapper writes at PC `$EE39`/`$EE3F` from frame 1; ~3/frame | `TRANS f=0 pc=EE39 addr=FFF0 val=04 bank 0->4`; 80 boot writes then `$EE56 $FFF0←$DF` → bank 15 at frame 19 | Match (MesenCE `endFrame` numbering is 0-based relative to FCEUX `emu.framecount()`; one-frame offset at logo) |
| Logo screen `$B500` in bank 12 | bank switches `$C015←0B`, `$C016←0C` around frame 20; exec window frame 20 includes banks 11/12 | `$B500` first executed frame 19; `$C015←0B` / `$C016←0C` at frame 19 | Match (frame index offset 1) |
| Title transition | mapper writes at frames 292/298/300/301; budget title screen at 600 | bank 12→0 at frame 291; bank 9/7/13 switches 303–329 | Match |
| Sound driver starts | Phase 4: NMI dispatch `$C012←8`, `JSR $93A2` each frame; title song 1 at frame 600 | `$D50B` and `$93A2` first at frame 340, then every frame through 1204 (864 hits); `$C012←8` at PC `$D4F6` | Match; full-run per-frame evidence |
| Start press → intro | Phase 5: `$C012←8` at PC `$EF2B` frame 619; `$92AA` watchpoint `$92B2` frame 619 | `$EF2B` and `$92AA` first executed frame 619 (bank 8, phys `0x212AA`) | Match |
| Room load | Phase 5: room loading begins frame 844; marker `$C6AC` at 847; 192 bank switches frames 844–847 | `$C500` first executed frame 844 (bank 15); `$C6AC` frame 847 | Match |
| Per-frame renderer | Phase 5: `$C012←8` at PC `$CFE4` every frame from 858; `$80E7` CDL-executed | `$80E7` first executed frame 858, 705,577 hits through 1204; bank 8 | Match |
| SFX / arpeggio paths | Phase 4: `$F98D`, `$988F`, `$993E`, `$97FD` unexecuted in 1,200-frame FCEUX session | `$F98D` 0 hits, `$988F` 0, `$97FD` 0 | Match (same coverage gap) |
| Bank 8 code coverage | CDL bank 8 code 1,687 B | MesenCE CDL bank 8 code 1,687 B | Exact match |

### 4.2 Snapshot byte comparison (MesenCE `probe5` vs existing FCEUX captures)

| Frame | RAM 2,048 B (diff bytes) | CHR-RAM 8,192 B | Nametable 4,096 B PPU view | Palette 32 B |
|---|---|---|---|---|
| 240 | 757 differ | 2,840 differ | **0 differ (identical)** | **0 differ** |
| 600 | 121 differ | **0 differ** | **0 differ** | 1 differ (index 30/0x1E) |
| 960 | 99 differ | **0 differ** | **0 differ** | **0 differ** |
| 1200 | 108 differ | **0 differ** | **0 differ** | **0 differ** |

[Experimental] Frame-960 CHR-RAM and nametable dumps are byte-identical to the captures used for
Phase 5's byte-exact room-0 validation (7,616/7,616 CHR bytes and 768/768 tiles). CRC SHA-256 of
dumps: e.g. frame 960 CHR `8e4136ec98…` identical on both emulators.

**Key Phase 4/5 RAM fields all match** at frames 600/960/1200: `$93` room=0, camera `$9C/$9D`
(0x003C/0x00A0/0x012A), `$4B` width=0x0F, `$50/$51` map ptr 0x8001, `$52/$53` cursor, `$4E/$4F`,
`$54–$57`, `$5E/$5F` descriptor ptr, `$1B` bank 5, `$BD/$BE` CHR list ptr, `$CD/$CE` palette ptr,
`$DB–$EA` background palette shadow (`0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`),
`$0300`=`$AB`, `$0301`=0, `$03CE`/`$03CF` song IDs (1 at 600, 0x0B at 960/1200), `$03D0`
countdown, `$0332` tempo reload 6, `$03CD`/`$03D4` palette variant/timer, `$0D/$0E` controller,
`$13`, `$8E` pause, `$8F`, `$EB` region flag 0, `$14` queue index, `$07FE/$07FF` (0x80/0x97).
The only mismatch among these 33 tracked field groups is `$0333` (music tempo tick counter = 0x02
in FCEUX vs 0x01 in MesenCE) at frame 600 — a one-frame musical timing alignment difference.

The 99–121 differing RAM bytes per frame are concentrated in:
- `$0100–$01FF` scratch/stack/VRAM-queue page residue (FCEUX shows `FF` bytes in unused slots
  where MesenCE has `00`; MesenCE's RAM power-on default is zeros),
- sound/timing counters that are one frame out of phase (`$0333/$0334`, `$0367`, `$038F`, etc.),
- OAM/sprite-shadow cells and scratch temporaries (`$0249–$026C`, `$02AB–$02B7`), and
- one stray byte at frame 600 palette index `0x1E` (sprite palette entry `$3F1E`; the Phase 5
  report already noted 5 sprite-palette entries change at runtime and an untraced writer).

Frame 240 CHR-RAM differs by 2,840 bytes while nametable/palette are identical; the likely cause
is logo-screen CHR/animation update timing or the initial-RAM difference, not the room pipeline
(by frame 600 CHR-RAM is identical and stays identical). Not investigated further.

Interpretation [Inferred]: the two emulators agree on all gameplay-visible PPU output and
game-level RAM state for this ROM; differences are emulator housekeeping (RAM initialisation,
stack/queue residue, sub-frame timing of a music tick), so MesenCE is a credible independent
runtime reference for Dizzy.

### 4.3 CDL agreement

FCEUX CDL (`output/phase-3a-external-tools/cdl/dizzy_session.cdl`, single 1,200-frame session,
SHA-256 `cb253b85…`) vs MesenCE autosaved CDL
(`C:\Leonov\mesence-recon\dist\mesen-nightly\Debugger\NES\dizzy.nes.cdl`, CDLv2, CRC32
`0xF732C8FD` = PRG CRC32, accumulated across probes 1–5 in the isolated directory — **cumulative
across more than one session**, so it is expected to be a superset): [Experimental]

| Bank (16 KiB) | MesenCE code / data bytes | FCEUX code / data bytes |
|---|---|---|
| 0 | 1,813 / 63 | 1,813 / 63 |
| 1 | 468 / 124 | 468 / 124 |
| 2 | 0 / 78 | 0 / 78 |
| 3 | 0 / 62 | 0 / 62 |
| 5 | 0 / 776 | 0 / 776 |
| 7 | 0 / 6,288 | 0 / 6,288 |
| 8 | 1,687 / 3,992 | 1,687 / 3,808 |
| 9 | 89 / 1,426 | 89 / 1,426 |
| 11 | 63 / 224 | 63 / 224 |
| 12 | 2,872 / 3,457 | 2,379 / 3,199 |
| 13 | 108 / 1,928 | 108 / 1,928 |
| 15 | 4,434 / 1,632 | 4,394 / 1,375 |
| **Total** | **11,534 code / 20,050 data / 93 both** | **11,001 code / 19,351 data / 93 both** |

Set comparison: code common 11,001, MesenCE-only 533, FCEUX-only **0**; data common 19,349,
MesenCE-only 701, FCEUX-only 2. MesenCE additionally flags 591 `JumpTarget`, 126 `SubEntryPoint`,
and 0 `PcmData` bytes. Ten banks match exactly; the differences are confined to banks 8, 12, 15
and are consistent with the multi-session MesenCE accumulation and one-frame timing differences.
No FCEUX code mark is contradicted by MesenCE. [Experimental]

---

## 5. Application to Phase 4 (sound subsystem)

Phase 4 reconstructed the bank-8 APU driver from static disassembly, FCEUX traces, RAM snapshots
and CDL; it explicitly lists what was *observed* vs *strongly inferred* vs *unexercised*.

| Phase 4 investigation | What existing evidence provides | Exact MesenCE mechanism that adds evidence | What it can / cannot establish |
|---|---|---|---|
| **NMI sound dispatch** (`$D4E9–$D518`: save bank ID, `STA $C012=8`, `JSR $93A2`, restore via `$C00A,X`) | Static disassembly + bank-aware trace (`S003_D50B` CONFIRMED); dense windows at frames 620, 900, 1060 show `BEC` events; mapper writes `$C012←8` | Lua exec callbacks at `$D50B` (the `JSR $93A2` instruction) and `$93A2` (bank-8 entry) with `convertAddress(0x93A2, nesMemory)` → physical `0x213A2` bank 8; CPU write callbacks on `$C000-$FFFF` for `$C012←8` and `$C00A+X` restore; event callback `nmi`; `getState()["cpu.*"]` inside callback for A/X/Y/SP at dispatch | Confirms per-frame execution on **all** frames (864 frames 340–1204 in our run), not only three sampled windows; verifies restore address `$C00A+X` value and saved bank ID dynamically; does not explain semantics beyond hardware execution (the game-level meaning of "frame flag `$13`" etc. remains reconstructed). |
| **Bank 8 sound driver execution** (`$93A2–$93E4–$9961` chains) | CDL code ranges for bank 8 (1,687 B code), static CFG, trace windows showing steady-state path at 900/1060 | Exec callbacks on any bank-8 address (`addMemoryCallback(..., exec, addr, addr)`), `StepType::RunToNmi`/`CpuCycleStep`/step-back, Trace Logger (C ABI) for bounded full-disassembly windows; `getCdlData(nesPrgRom)` for per-physical-byte coverage with JumpTarget/SubEntryPoint flags | Can produce dense traces for the exact frames of interest (e.g. 619–620 transition, 844 room load, 900/1060) without 2,000-instruction cap by using C ABI Trace Logger or sparse address hooks; CDL cross-check with independent emulator. Cannot name driver semantics automatically. |
| **APU writes and channel state** (`$4000/$4002/$4003,X`, `$4015`, `$4011`, per-channel registers) | Static register meaning table (§4.2); trace windows show `$969D STA $4000,X` and vibrato `$9705/$973A`; RAM snapshots at 4 frames; no APU internal state | CPU write callbacks over `$4000-$4017` capture every register write with frame, CPU PC, value, plus `getState()` inside/after callback exposes `apu.square1/2.*`, `apu.triangle.*`, `apu.noise.*`, `apu.dmc.*`, `apu.frameCounter.*` (period, timer, duty, envelope volume/counter, length counter, sweep, shift register); `getAccessCounters` | Directly validates: channel-specific meanings of `$4000/$4002/$4003,X` writes; envelope fade counters; vibrato effect on period; length-counter reload; whether a write actually reaches hardware in the same frame. Could resolve Phase 4 §11 tempo discrepancy by logging per-frame `$0333`/notes and APU writes; cannot assign perceptual/timbre names. |
| **Music command processing** (`$94F0–$9654` interpreter; patterns/track lists) | Grammar decoded from disassembly; all 138 streams parse; CDL data matches tables; RAM snapshots show command fields | Write callbacks on `nesInternalRam` addresses (`$0300–$03FF`, narrow ranges to limit volume) to log every state-field change with PC/frame; exec hooks at dispatch addresses (`$94F0`, `$958D`, `$9599`, `$9655`, `$96DB`, `$97FD`, …); read callbacks on `nesMemory` `$8000-$BFFF` filtered by PC to log table reads from bank 8 with physical offset | Confirms at runtime how command bytes translate to state/RAM/APU writes; can verify `$0300/$0325/$0344/$0365/$0313` fields per note; still requires our static grammar for meaning. |
| **Sound RAM state** (`$0300–$03B3`, `$0332/$0333`, `$03CE/$03CF/$03D0`, `$8E/$8F`, `$EB`) | Four RAM snapshots, static field map, Phase 4 §6 | Arbitrary-time reads via `emu.read(addr, emu.memType.nesInternalRam)`/`nesDebug`, full 2 KB dumps, save/restore state inside exec callbacks (`createSavestate`/`loadSavestate`), step-back; verified `$0300/$03CE/$03CF/$03D0/$0332/$0333/$03CD/$03D4/$8E/$8F/$EB` values match FCEUX at frames 600/960/1200 (except one-frame tempo tick) | Enables event-triggered snapshots (e.g. on every `$EFF0` song request, on `$F98D` SFX trigger, on song end) instead of four fixed frames; enables replay to inspect a specific tick. |
| **SFX paths not exercised in FCEUX capture** (`$F98D` trigger API, `$988F` override, `$993E` restore, `$9962` request reader, `$97FD` arpeggio, bend `$975B`) | Static-only; CDL code 0 for these addresses in FCEUX capture; Phase 4 flags them INFERRED/unexercised | Exec callbacks on `$F98D`, `$988F`, `$993E`, `$9962`, `$97FD`, `$975B` (each with physical bank check via `convertAddress`), write callbacks on `$0397/$039B/$039F/$03A3`, `$0301`, `$03A7`, `$03A4`, `$0325` etc., APU write stream `$4000-$4017` and `getState()` APU fields; input injection through `inputPolled`; direct RAM pokes via `emu.write` (as controlled stimulus, recorded explicitly) | Detects whether/when each path runs under an extended input scenario; captures exact APU register sequence produced by an SFX id; can confirm `$9962` reachability (indirect caller?) by whether any PC executes it. Note `$9962` has no direct caller in our static scan; if never executed even when `$0301` written, still unresolved. No automatic id→sound mapping. |

### 5.1 Proposed Phase-4 evidence questions MesenCE can answer directly

- **Tempo tick count discrepancy (Phase 4 §11):** capture every frame's `$0333` value and every
  write to `$0333`/`$0324` with frame and PC via CPU write callbacks; count note changes per frame
  across 600–1200; compare with the simple 60 Hz tempo-tick model. (MesenCE's own 4-snapshot run
  differed from FCEUX by one tick at frame 600, so the per-frame event stream will show whether
  this is snapshot alignment or a genuine model gap.)
- **SFX static path:** add input stimulus and hooks at `$F98D/$988F/$993E`; record APU register
  writes and channel state during the first hit. Even "zero hits under extended inputs" is useful,
  but is not proof of unreachability (same discipline as Phase 4).

---

## 6. Application to Phase 5 (scene/graphics pipeline)

Phase 5 reconstructed room loading from static code, derived re-execution of decoders, FCEUX
mapper writes, CDL and four PPU snapshots; its byte-exact room-0 validation used frame-960
nametable/CHR/palette captures. MesenCE reproduces those snapshots byte-identically (§4.2) and
adds a full write stream.

| Phase 5 investigation | What existing evidence provides | Exact MesenCE mechanism that adds evidence | What it can / cannot establish |
|---|---|---|---|
| **Room initialization** (`$EF14–$EF5C` → `$92AA` → bank-0 `$8001/$882D`, `$C1E3/$C19F`, bank-0 `$8444` → `$C500`, `$DE1C(4)`) | Static flow; mapper writes frames 619/844–847; CDL code ranges; snapshots | Exec hooks on `$EF2B`, `$92AA`, `$C500`, `$C88D`, `$C937`, `$C9C4`, `$C6AC`, `$DF1E`, `$BDD6`, `$C1E3`, `$C19F`, `$DE1C`, `$FA45`; CPU write callbacks on `$0100-$01FF` (VRAM queue) and PPU bus; arbitrary RAM/PPU snapshots; save state at frame 844 and single-step/replay | Confirms first-execution frames and full call ordering on every run; can snapshot just before/after each stage (e.g. after `$C1E3`, after inline CHR list, after palette build) rather than only 4 global frames. Verified MesenCE hits `$C500` frame 844, `$C6AC` 847, `$80E7` from 858. |
| **Mapper bank transitions** (`$C00A-$C019` writes, `$D519` helper, room column/band choreography) | Bank-aware FCEUX trace (11,581 mapper writes, 45,213 BEXEC); static resolver 21 sites; Phase 5 lists 192 pairs frames 844–847, 32 bank-0 switches at `$C674`, 5 bank-3 at `$D51D` frame 856, 108 scroll columns 1060–1144, `$C012←8` per frame from 858 | CPU write callback on `$C000-$FFFF` with `getState()["cpu.pc"]`; `convertAddress(0x8000, nesMemory)` for post-write physical bank (sample at next event/frame); full `CartridgeState` via C ABI; no 200k event cap (event count bounded only by Lua memory/file throughput) | Independent confirmation of bank choreography and static/dynamic site join with exact physical bank; detects any write to `$8000-$BFFF` (would expose the mapper-71 model divergence); resolves the `S016_EF9F` ambiguity if exercised. |
| **CHR-RAM writes** (`$2007` writes via `$DA92` flush, `$D98B`, `$DEBF`, `$FA94`, `$FA45`, `$DE1C`) | Static decoders + derived re-execution matched frame-960 capture (7,616/7,616 bytes); CDL data for banks 7/3/1; 4 CHR snapshots vs FCEUX | PPU-bus write callback registered with `nesPpuMemory` (`$0000-$1FFF`) gives every CHR-RAM byte write with frame, CPU PC, PPU address, value (verified 31,648 CHR writes in 1,205 frames); `emu.read(addr, nesChrRam)` direct physical inspection at any frame; differential snapshots | Attributes every CHR-RAM write to a CPU PC and frame; can verify decoder output byte-for-byte in execution order (not only final snapshot), verify how many bytes each of the 14 blocks writes and their order, find which code performs `$DE1C(4)` final patch, and measure timing across frames 844–857. Still requires our decoders to interpret formats. |
| **PPU nametable and attribute updates** (`$C88D/$C937` column streaming, `$C19F` HUD, `$D98B` streams, `$F9EE/$FA86` narration, `$C6AC` marker) | Static rendering algorithm; CDL; frame-960 NT capture matched 768/768 tiles + 64/64 attributes except 6 HUD cells; unresolved writer of the 6 HUD cells | PPU write callbacks on `$2000-$2FFF` (verified 17,665 NT writes), specifically filter addresses equal to the 6 differing cells (`$2765–$2768`, `$2777–$2778`) and attribute-table addresses `$23C0-$27FF`; record `cpu.pc` + frame + value; direct `nesNametableRam`/relative PPU reads | Directly identifies the writer(s) and timing of the 6 HUD cell modifications (Phase 5 U02/I06) and every marker/attribute write; can verify the 6-band × 32-column ring write sequence and the `$DF` clear/initialisation passes byte-by-byte. Does not decode the tile map format by itself. |
| **VRAM queue operations** (`$0100` buffer, `$14` index, `$DA5A` append, `$DA92` flush) | Static format; RAM snapshots show queue bytes; CDL; emulation of `$BDD6` queue output | Write callbacks on `nesInternalRam` `$0100-$01FF` + `$14` (careful: high frequency during column rendering; filter by address ranges or enable only around frame 844–857), exec hooks on `$DA5A/$DA92`, PPU-bus write stream after each flush; direct queue buffer reads/save state | Confirms queue record structure and flush semantics dynamically; can count records per flush, detect partial flushes, and compare `$0100` bytes at flush time. |
| **Graphics decompression** (`$D98B` command stream, `$DEBF` tile RLE, `$FA94` bit-packed stream, `$FA45`/`$DE1C` tables) | Decoders reconstructed from code and re-executed; stream extents verified by CDL data ranges; frame-960 output match | Exec hooks on `$D98B`, `$DEBF`, `$FA94`, `$FA45`, `$DE1C` (MesenCE probe5 hit counts: `$FA45` 3, `$DE1C` 18, `$DEBF` 27, `$FA94` 4, `$D98B` 907) with arguments/registers from `getState()`; PPU write stream shows the exact emitted `(PPU addr, value)` sequence for each call; read callbacks on `nesMemory` `$8000-$BFFF` (bank-qualified) show compressed source reads | Validates each decoder's output sequence and input stream reads on an independent emulator; resolves Phase 5's partial `$FA94` token grammar (U07) by observing all emitted addresses/values for every invocation; still not a decompiler of the game format. |
| **Room map and tile loading** (room header table bank 1, map bank 2, descriptor bank 5, CHR lists bank 7/3) | Static parse; derived room-0 map/descriptor reconstruction exact; CDL data bytes per bank; FCEUX CDL data runs match camera positions | CPU read callbacks on `nesMemory` `$8000-$BFFF` (data reads only; opcode fetches are not delivered to read callbacks) with `convertAddress(addr, nesMemory)` → physical bank/offset; or CDL data flags + added read events; direct physical reads of PRG via `nesPrgRom`; bank changes tracked separately | Confirms which physical bytes are read as data, when, and by which PC/bank as camera scrolls; validates Phase 5 CDL-derived runs (six 13-byte runs in bank 2 etc.); can observe special rooms or unscrolled columns if inputs are extended. Note read callbacks on wide ROM ranges may be high volume; scope to specific address windows or frames. |

---

## 7. What an emulator knows — and what it does not

MesenCE emulates the NES hardware. Its knowledge boundary is the hardware/programmer's model,
plus generic debugging structures (instructions, labels, CDL, callstack). It has **no** model of
the Dizzy game engine.

| Item | Understood directly by MesenCE? | Where it comes from | What ROM Inspector / Phase 4–5 still must reconstruct |
|---|---|---|---|
| CPU instructions and their effects | **Yes** — 6502 opcode table, addressing modes, cycle timing, flags, NMI/IRQ/BRK, unofficial opcodes, bus/PPU timing approximations | `NesCpu`, `NesDisUtils`, `Disassembler`, `ExpressionEvaluator.Nes` | Nothing at ISA level; our disassembler/Ghidra duplicate this for static analysis and are not replaced by a runtime emulator. |
| Hardware memory maps | **Yes** — CPU `$0000-$FFFF` internal RAM/mirrors, PPU `$2000-$3FFF`, APU `$4000-$4017`, cartridge `$4020-$FFFF` via mapper page tables, PPU `$0000-$3FFF` CHR/NT/palette | `NesMemoryManager`, `BaseMapper`, `NesPpu` | Our five-field address model (physical bank, bank offset, PRG offset, file offset) must still be derived; MesenCE gives physical PRG offset directly and CPU address, but not our file offset/bank naming conventions. |
| Mapper registers and bank switching | **Yes** — BF909x writes, current page tables, mirroring, `_bf9097Mode`; no CIC latch | `BF909x`, `BaseMapper` | Hardware register semantics for `$8000-$BFFF` remain a documented discrepancy between implementations; static bank-state propagation and cross-bank target resolution are ours. |
| PPU tile and nametable structures | **Partially** — PPU RAM, tile decoding/viewers, sprite evaluation, palette, mirroring, byte-level VRAM writes, CDL "drawn CHR" for CHR ROM | `NesPpu`, `NesPpuTools`, `PpuTools` | Meaning of tile indices, 4×4 descriptor blocks, 6-band map grid, 64-column ring, attribute byte layout, palette variants, metasprite groups — all game-specific, reconstructed in Phase 5. |
| APU register semantics | **Yes** — channel state, timers, envelopes, length counters, frame sequencer, DMC | `NesApu`, `SquareChannel`, `TriangleChannel`, `NoiseChannel`, `DeltaModulationChannel`, `ApuFrameCounter` | Note/period tables → musical notes, instrument rows, tempo semantics, song/pattern grammar, channel allocation policy, SFX meanings — game-specific (Phase 4). |
| Game-specific data structures | **No** | — | Room headers, pointer tables, song tables, pattern streams, RAM layout (`$0300-$03B3`, `$0592-$0773`, etc.), object tables. |
| Game-specific room formats | **No** | — | 4×4 tile descriptor + attribute byte, map grid layout, room header field roles, trigger lists, script tables. |
| Game-specific compression algorithms | **No** — sees only the CPU instructions performing decompression and the PPU/memory writes they emit | `NesCpu` + memory callbacks | `$D98B` command stream, `$DEBF` tile RLE, `$FA94` bitstream, `$FA45`/`$DE1C` tables — reconstructed by Phase 5; MesenCE can only confirm I/O. |
| Meaning of individual game objects and state variables | **No** | — | Player/entity structs, HUD layout, camera logic, song IDs → screens, SFX IDs → sounds, room scripts. |

Practical consequence: MesenCE can provide **stronger and more complete hardware-level runtime
evidence** (executed PCs, bank mappings, exact PPU/APU I/O streams, memory state, coverage) but
cannot interpret that evidence in game terms. Phase 4/5-style semantic reconstruction still
requires static code/data analysis, and each new claim must still be tied to observed code/data
with the same confidence vocabulary.

---

## 8. Complement vs replace

- **As a replacement for FCEUX:** not recommended. Existing Phase 4/5 evidence, CDL joins, bank
  traces and report schemas are FCEUX-derived; replacing would invalidate comparability; MesenCE
  Lua is a different event-driven dialect with sandbox/IO/watchdog constraints and no Lua
  trace-logger/breakpoint/profiler API; its `--testRunner` is a CI utility, not a guaranteed IPC
  contract; mapper 71 `$8000-$BFFF` semantics differ (unexercised on Dizzy) and CIC is unmodelled
  in both.
- **As a complement (independent second runtime reference):** strongly justified. Experimentally
  it reproduces the FCEUX timeline at the function-entry level, byte-identical CHR-RAM and
  nametable snapshots for the gameplay room at frames 600/960/1200, identical key RAM fields, and
  a strictly-superset CDL code marking (0 contradictions). It adds observation channels (PPU/APU
  write streams, APU state, mapper page tables, access counters, arbitrary-time snapshots) that
  directly address open Phase 4/5 questions.
