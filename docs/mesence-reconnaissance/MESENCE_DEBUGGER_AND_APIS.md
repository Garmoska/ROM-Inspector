# MesenCE Debugger, Lua and Automation Interfaces

Scope: MesenCE at commit `d4fd23ec48806984f741be6bc186a648815c8ca2` (see
`MESENCE_ARCHITECTURE.md` §0 for retrieval metadata and evidence labels). Experimental results
were produced with an isolated nightly Windows build against a byte-identical Dizzy ROM copy
(`C:\Leonov\mesence-recon\`).

Evidence labels: **[Source-verified]**, **[Docs]**, **[Experimental]**, **[Measured]**,
**[Inferred]**.

---

## 1. Debugger architecture and attachment model

- `Debugger` (`Core/Debugger/Debugger.h/.cpp`) is the system-independent controller created per
  loaded console when a debugger is requested. It owns `LabelManager`, `MemoryDumper`,
  `Disassembler`, `DisassemblySearch`, `MemoryAccessCounter`, `ScriptManager`,
  `TraceLogFileSaver`, `CdlManager`, one `IDebugger` + `ExpressionEvaluator` per CPU type
  (`Debugger::Debugger`, `Core/Debugger/Debugger.cpp:60-140`).
- For NES, `NesDebugger` (`Core/NES/Debugger/NesDebugger.h/.cpp`) owns `CodeDataLogger` (PRG),
  optional `_chrRomCdl` (only created when `NesChrRom` size > 0), `NesEventManager`,
  `NesAssembler`, `CallstackManager` (which owns `Profiler`), `BreakpointManager`,
  `NesTraceLogger`, `NesPpuTools`, `StepBackManager`, `DummyNesCpu` (for predictive breakpoints).
  [Source-verified] `NesDebugger.cpp:39-84`.
- **Attachment is the master switch.** `Emulator::_internalDebugger` is non-null only while a
  `Debugger` exists; every CPU/PPU hook (`ProcessInstruction`, `ProcessMemoryRead/Write`,
  `ProcessPpuRead/Write`, `ProcessPpuCycle`, `ProcessInterrupt`) is a no-op otherwise
  (`Core/Shared/Emulator.h:285-360`, `Core/Shared/Emulator.cpp:1115-1180`). Consequently CDL,
  access counters, execution trace, breakpoints and Lua memory callbacks are active only while
  the debugger is attached.
- **How it attaches:** `Emulator::GetDebugger(true)` lazily calls `InitDebugger()` →
  `ResetDebugger(true)` (`Emulator.cpp:1115, 1147`). In the UI this happens when a debug window
  opens; in headless `--testRunner` mode, `DebugApi.LoadScript` calls `GetDebugger(true)` through
  `WrapDebuggerCall`, so simply loading a Lua script attaches the debugger (and enables CDL).
  [Source-verified] `InteropDLL/DebugApiWrapper.cpp:40-54, 457-461`; [Experimental] CDL was
  already accumulating at frame 1 of `probe1.lua`.
- `ScriptManager`/`ScriptHost`/`ScriptingContext` (`Core/Debugger/Script*.cpp`) host one
  `ScriptingContext` (one `lua_State`) per script. Scripts are loaded at any time; callbacks are
  invoked synchronously on the emulation thread. `Debugger::ProcessEvent` forwards engine events
  to scripts before its own handling (`Debugger.cpp:589-593`).

---

## 2. Capability classification

Legend for columns: **GUI** = desktop UI window/control; **Lua** = `emu.*` API from a `.lua`
script; **C API** = exported function in `MesenCore.dll` (`InteropDLL/*.cpp`, wrapped by
`UI/Interop/*.cs`); **Internal** = C++ API only (not exposed); **No** = not available.

| Capability | Implementation (source) | GUI | Lua | C API | Internal | Notes |
|---|---|---|---|---|---|---|
| CPU instruction tracing | `BaseTraceLogger<T>` (`Core/Debugger/BaseTraceLogger.h`), `NesTraceLogger` (`Core/NES/Debugger/NesTraceLogger.cpp`), 30,000-row ring (`ExecutionLogSize`) | Trace Logger window (`UI/Debugger/Windows/TraceLoggerWindow.*`) | No direct API; custom exec memory callbacks can build a trace | `SetTraceOptions(CpuType, TraceLoggerOptions)`, `GetExecutionTrace(TraceRow*, start, count)`, `ClearExecutionTrace`, `StartLogTraceToFile(path)`, `StopLogTraceToFile` | `ITraceLogger::SetOptions/GetExecutionTrace`; `NesDebugger::GetTraceLogger()` | Disabled by default (`_options = {}`, `_enabled=false`); UI Trace Logger window enables it via `DebugApi.SetTraceOptions` (`TraceLoggerViewModel.cs:252-268`). Trace includes disassembly, registers, flags, PPU cycle/scanline/frame, optional clock/frame counters, condition expression and custom format. |
| Execution breakpoints | `BreakpointManager` (`Core/Debugger/BreakpointManager.*`), `Breakpoint` (`Breakpoint.h`), `NesDebugger::ProcessInstruction/ProcessRead` | Breakpoint windows/disassembly gutter; marked breakpoints in Event Viewer | No breakpoint API; `emu.addMemoryCallback(fn, emu.callbackType.exec, start, [end], cpuType, memType)` observes execution (callback may call `emu.breakExecution()`) | `SetBreakpoints(Breakpoint[], count)` (execute/read/write/forbid, ranges, conditions, CPU/memory type) | `BreakpointManager::CheckBreakpoint`, predictive breakpoints via `DummyNesCpu` | Breakpoint conditions evaluated by `ExpressionEvaluator` (NES-specific in `ExpressionEvaluator.Nes.cpp`). Multiple functional types per breakpoint; forbid breakpoints. |
| Read/write breakpoints | Same `BreakpointManager`; `BreakpointType::Read/Write`, `MemoryOperationInfo` includes operation type | Yes | No dedicated API; `addMemoryCallback` read/write callbacks; can return a replacement byte (read and write) or call `emu.breakExecution()` | `SetBreakpoints` | Same | Lua read callback runs after the read and can override the returned value; write callback runs before the write and can override the written value (`NesMemoryManager.h:60-85`, `NesMemoryManager.cpp:125-131`, `ScriptingContext::InternalCallMemoryCallback`). |
| Memory access logging | `BaseTraceLogger::LogNonExec` (when enabled), `MemoryAccessCounter`, `NesEventManager` (register writes, DMA, NMI/IRQ, sprite-0 hit, bg-color), Lua callbacks | Trace Logger, Event Viewer, Memory Viewer access counters | `addMemoryCallback` (read/write/exec, CPU/PPU bus or physical memory type); `getAccessCounters(memoryType, counterType)`; `resetAccessCounters()` | `GetDebugEvents`, `GetEventViewerOutput/Event`, `SetEventViewerConfig`, `GetMemoryAccessCounts`, `ResetMemoryAccessCounts`, `SetTraceOptions` | `MemoryAccessCounter::ProcessMemoryRead/Write/Exec`, `NesEventManager::AddEvent` | Access counters: per-byte Read/Write/Exec counts and last access clocks (`AccessCounterType` in `LuaApi.cpp:63-71`), active whenever debugger attached; verified experimentally (536 bytes written in first 60 frames at internal RAM, `probe3.txt`). |
| Call stack / call tracing | `CallstackManager` (`Core/Debugger/CallstackManager.*`), updated from JSR/BRK/RTS/RTI/NMI/IRQ in `NesDebugger::ProcessCallStackUpdates/ProcessInterrupt`; `Profiler` | Call Stack window, Profiler window | No | `GetCallstack(CpuType, StackFrameInfo*, &count)`, `GetProfilerData`, `ResetProfiler`, `GetProfilerCpuUsage` | `CallstackManager::GetCallstack/Push/Pop/GetProfiler` | Stack frames carry relative + absolute source/target/return addresses, stack pointer and flags (NMI/IRQ). Profiler tracks exclusive/inclusive/min/max cycles and call counts per absolute address. |
| CPU register inspection | `NesCpuState` (`Core/NES/NesTypes.h:65-76`), `NesCpu::Serialize`, `NesDebugger::GetState` | Register Viewer (`UI/Debugger/RegisterViewer/NesRegisterViewer.cs` — CPU/PPU/APU tabs), status bar | `getState()` (`cpu.pc`, `cpu.a`, `cpu.x`, `cpu.y`, `cpu.sp`, `cpu.ps`, `cpu.cycleCount`, `masterClock`, `frameCount`), `getCpuState(cpuType?)`, `setCpuState(state, cpuType?)`, `getCpuCycleCount(cpuType?)`, `getMasterClock()` | `GetCpuState`, `SetCpuState`, `GetProgramCounter`, `SetProgramCounter`, `GetInstructionProgress`, `EvaluateExpression` | `NesCpu::GetState()` | `getCpuState()` returns keys `a, x, y, sp, ps, pc, cycleCount` (verified `probe2.txt`). `getState()` exposes `cpu.*` and `ppu.*`, `apu.*`, `mapper.*`, `memoryManager.*`, `controlManager.*`, `clockRate`, `fps`, `frameCount`, `masterClock`, `consoleType`, `region`. |
| RAM inspection and snapshots | `MemoryDumper` (`Core/Debugger/MemoryDumper.*`), `InternalRamHandler`, `BaseMapper::ReadRam/WriteRam`, `SaveStateManager` | Memory Viewer/Hex Editor, Watch window, Save States UI | `read/write/read16/write16/read32/write32`, `getMemorySize`, `getState`/`setState`, `createSavestate()`/`loadSavestate(state)` (exec-callback only), `takeScreenshot()` (returns PNG bytes as string) | `GetMemorySize`, `GetMemoryState`, `SetMemoryState`, `GetMemoryValues`, `SetMemoryValues`, `GetMemoryValue`, `SetMemoryValue`, `SaveStateFile`, `LoadStateFile`, `SaveState`, `LoadState`, `TakeScreenshot` | `MemoryDumper::GetMemoryValue/SetMemoryValues`, `Emulator::Serialize/Deserialize` | For NES: `nesMemory`/`nesDebug` (64 KiB relative CPU bus), `nesInternalRam` (2 KiB), `nesWorkRam`, `nesSaveRam`, `nesMapperRam`, `nesPrgRom` (256 KiB for Dizzy), `nesChrRam` (8 KiB), `nesChrRom`, `nesNametableRam` (2 KiB), `nesSpriteRam` (256 B), `nesSecondarySpriteRam` (32 B), `nesPaletteRam` (32 B), `nesPpuMemory`/`nesPpuDebug` (16 KiB relative PPU bus). `createSavestate`/`loadSavestate`/`rewind` require being inside an **exec** memory callback for the main CPU (`LuaApi.cpp` `checksavestateconditions`). |
| PPU memory inspection | `NesConsole::DebugReadVram` → `BaseMapper::DebugReadVram`/`ReadPaletteRam`; `MemoryDumper`; `NesPpuTools` (`NesPpuTools.cpp`), palette RAM, OAM | Tile Viewer, Tilemap Viewer, Sprite Viewer, Palette Viewer, PPU state in Register Viewer | `read/write` on `nesPpuMemory`/`nesPpuDebug` (`$0000-$3FFF`), `nesChrRam`, `nesChrRom`, `nesNametableRam`, `nesPaletteRam`, `nesSpriteRam`, `nesSecondarySpriteRam`; `convertAddress(ppuAddr, nesPpuMemory)`; PPU write callbacks via `addMemoryCallback(..., nesPpuMemory)`; `getState()` `ppu.*` (control/mask/status, scanline, cycle, scroll, vram addresses, paletteRam0..31, secondary OAM, etc.) | `GetTileView`, `GetTilemapSize`, `GetTilemap`, `GetTilemapTileInfo`, `GetSpritePreviewInfo`, `GetSpriteList`, `GetPaletteInfo`, `SetPaletteColor`, `GetTilePixel`, `SetTilePixel`, `GetMemoryState(NesPpuMemory)`, `GetPpuState` | `NesPpuTools::GetTilemap/GetSpriteList`; `NesPpu::GetState/SetState` | Tile/Sprite/Palette viewer logic (e.g. tile decoding, sprite evaluation, tilemap composition) is implemented in `Core/NES/Debugger/NesPpuTools.cpp` and exposed only via the C API/UI, not Lua. |
| CHR-RAM inspection | `MemoryType::NesChrRam`, `InitializeChrRam`, `convertAddress` | Tile Viewer (CHR tab), Memory Viewer | `read/write` with `nesChrRam` (physical 8 KiB for Dizzy) or `nesPpuMemory` `$0000-$1FFF`; `getMemorySize(memType.nesChrRam)`; `convertAddress(0x1000, nesPpuMemory)` → `{nesChrRam, 0x1000}` | `GetMemoryState(NesChrRam)`, `GetMemoryValues`, `GetTileView` | `BaseMapper::_chrRam`, `_chrPages` | Verified: `nesChrRam` size 8192; CHR-RAM nonzero counts 2,086 bytes at frame 100, 5,536 at 600 (`probe3.txt`); PNG-free raw dumps written from Lua (`chr_mesen_0960.bin`). CDL for CHR **ROM** only (`_chrRomCdl` created only if `NesChrRom.Size > 0`); there is no drawn-CHR-RAM CDL in this version. |
| Nametable inspection | Nametable RAM (`NesNametableRam`), mapper PPU mapping, `GetPpuAbsoluteAddress`/`GetRelativeAddress` | Tilemap Viewer, Memory Viewer | `read/write` `nesNametableRam` (physical, 2 KiB for vertical mirroring) or `nesPpuMemory`/`nesPpuDebug` at `$2000-$3EFF` (address-translated); `convertAddress` for mirroring; PPU write callbacks give address/value stream; PPU write address does not cover `$2007` reads | `GetTilemap`, `GetMemoryState(NesNametableRam)`, `GetMemoryState(NesPpuMemory)` | `BaseMapper::SetNametable/SetMirroringType`, `DebugWriteVram` | Verified mirroring: `$2000/$2800 → offset 0`, `$2400/$2C00 → offset 0x400` (`probe2.txt`). |
| Palette inspection | `NesPpu::ReadPaletteRam/WritePaletteRam`, `nesPaletteRam` (32 B) | Palette Viewer, Tilemap/Tile/Sprite preview palettes | `read/write` `nesPaletteRam`, `nesPpuMemory`/`nesPpuDebug` at `$3F00-$3F1F`; `getState()` `ppu.paletteRam0..31` and `ppu.paletteRamMask`; PPU write callbacks at `$3F00-$3FFF` | `GetPaletteInfo`, `SetPaletteColor`, `GetMemoryState(NesPaletteRam)` | `NesPpuTools::GetPaletteInfo`, `PpuState` | Verified: `convertAddress(0x3F00, nesPpuMemory)` → `{nesPaletteRam, 0}`. |
| APU register inspection | `NesApu` channels (`Core/NES/APU/*`), `NesApu::Serialize`, `NesApuState` | Register Viewer "APU" tab (`NesRegisterViewer.cs:74-211`), no dedicated waveform/register window | `getState()` exposes deep channel state: `apu.square1/2.duty, dutyPos, realPeriod, timer.period/timer/lastOutput, envelope.* (volume, counter, divider, constantVolume, start, lengthCounter.*), sweep*`; `apu.triangle.*` (linearCounter, linearControlFlag, sequencePosition, timer, lengthCounter); `apu.noise.*` (modeFlag, shiftRegister, timer, envelope, lengthCounter); `apu.dmc.*` (sampleAddr, sampleLength, currentAddr, bytesRemaining, bitsRemaining, outputLevel, timer, irqEnabled, loopFlag, …); `apu.frameCounter.*`. Write events via CPU write callbacks `$4000-$4017` (register write value/address) | `GetCpuState` only returns CPU state; APU state is not a separate C export (the internal `NesState` via `GetConsoleState` includes `Apu`, but the public `GetConsoleState(BaseState&, ConsoleType)` does return it) | `NesApu::GetState/Serialize`, `SetApuState` via console state | Experimental: `getState()` keys dumped in `probe1.txt` lines 3–107. No Lua setter for individual APU fields except `setState`/`setCpuState` (APU state is not part of CPU state; `setState` accepts the flat state table). |
| Frame stepping and cycle stepping | `StepType` (`Core/Debugger/DebugTypes.h:380-393`): `Step, StepOut, StepOver, CpuCycleStep, PpuStep, PpuScanline, PpuFrame, SpecificScanline, RunToNmi, RunToIrq, StepBack`; `NesDebugger::Step`; `Debugger::SleepUntilResume` | Run/Pause, Step Into/Over/Out, Step Cycle, Step Scanline/Frame, Run to NMI/IRQ, Run single frame | `emu.step(count, emu.stepType.*, cpuType?)` (all types except `stepBack`), `emu.breakExecution()`, `emu.resume()`, `emu.reset()`, `emu.stop(code)`; frame counting via `startFrame`/`endFrame` event callbacks | `Step(CpuType, count, StepType)`, `ResumeExecution`, `Pause`, `Resume`, `IsPaused`, `IsExecutionStopped` | `Debugger::Step/Resume/SleepUntilResume`, `StepRequest` | Lua has no blocking “advance N frames” call: scripts are event-driven (verified). `emu.breakExecution()` is implemented as `Step(defaultCpu, 1, Step)`. Step over/out use CallstackManager return address/SP. |
| Reverse execution / step-back | `StepBackManager` (`Core/Debugger/StepBackManager.*`), `RewindManager` (`Core/Shared/RewindManager.*`), history viewer | Step Back (instruction/scanline/frame), rewind shortcut, History Viewer | `emu.rewind(seconds)` — only inside an exec callback; `stepType` enum excludes `stepBack` | `Step(CpuType, count, StepType::StepBack)`, history API (`InteropDLL/HistoryApiWrapper.cpp`) | `StepBackManager::StepBack/CheckStepBack`; rewind cache | Rewind is enabled by default in UI config (`Preferences.EnableRewind = true`, `RewindBufferSize = 300`, `UI/Config/PreferencesConfig.cs:55-56`); `RewindManager::Start` requires `RewindBufferSize > 0`. Step-back reuses the rewind mechanism (re-executes with cached per-instruction savestates up to `DefaultClockLimit`). Not tested in our probes. |
| Code/Data Logger / coverage | `CodeDataLogger`, `NesCodeDataLogger`, `CdlManager` (`Core/Debugger/CdlManager.*`, `CodeDataLogger.*`), flags `Code=0x01, Data=0x02, JumpTarget=0x04, SubEntryPoint=0x08` (`DebugTypes.h:54-61`) plus NES `PcmData=0x80` (`NesDebugger.h`), `CdlFlags::SubEntryPoint` set for JSR/BRK targets, `JumpTarget` for branches/jumps not falling through (`NesDisUtils::GetOpFlags`) | Memory Viewer code/data colouring, CDL window, Save/Restore CDL dialogs, Load CDL file | `emu.getCdlData(memType)` returns the raw per-byte flag table (allocation-heavy: one Lua table of `size` entries); no Lua save/load/reset start/stop; write the table with Lua I/O if needed | `GetCdlData`, `SetCdlData`, `ResetCdl`, `SaveCdlFile`, `LoadCdlFile`, `MarkBytesAs`, `GetCdlStatistics`, `GetCdlFunctions` | `CodeDataLogger::SetCode/SetData`, `CdlManager::GetCdlFlags/GetCdlStatistics/GetCdlFunctions` | Always recording while debugger attached. File format: `"CDLv2"` (5 bytes) + 4-byte little-endian CRC32 of PRG ROM + PRG flag bytes + optional CHR-ROM bytes (`CodeDataLogger.h:5-9`, `CodeDataLogger.cpp:80-120`). Auto-load at `Debugger` construction, auto-save at destruction to `<HomeFolder>/Debugger/<ConsoleName>/<rom><ext>.cdl`; `AutoResetCdl` default true; `LoadCdlFiles` merges/replaces by CRC (`Debugger.cpp:106, 136`; `CdlManager.cpp:76-95`). Verified: `dist/mesen-nightly/Debugger/NES/dizzy.nes.cdl` (262,153 bytes) created automatically; `getCdlData(nesPrgRom)` worked in Lua.
| Debug symbols, labels, external symbol loading | `LabelManager` (`Core/Debugger/LabelManager.*`), `DebugWorkspaceManager` (`UI/Debugger/Utilities/DebugWorkspaceManager.cs`), importers in `UI/Debugger/Integration/*` | Label list/editor, comment editing, label/comment import/export, default labels (`DefaultLabelHelper`) | `emu.getLabelAddress(label)` (read-only; returns `{address, memType}` or nil); label/comment annotations affect disassembly/trace output | `SetLabel(address, memType, label, comment)`, `ClearLabels` | `LabelManager::SetLabel/GetLabelAbsoluteAddress/GetComments` | Workspace JSON stored in debugger folder (`.json`); auto-loaded symbol files next to ROM: `.mlb` (Mesen), `.sym`, `.dbg`, `.cdb` (SDCC), `.elf`, `.fns` (NESASM), defaults `AutoLoad*Files = true` except `AutoLoadCdlFiles = false` (`IntegrationConfig.cs`); `TestRunner` calls `DebugWorkspaceManager.Load()` before loading scripts (`TestRunner.cs:41`), so matching files are loaded. No Lua label creation API. |
| Lua scripting | `LuaApi` (`Core/Debugger/LuaApi.cpp`), `ScriptingContext` (`ScriptingContext.cpp`), embedded Lua 5.5.1 | Script Window (editor, run/pause, log, reload), bundled scripts (`UI/Debugger/Utilities/LuaScripts/*.lua`) and documentation JSON | Yes (see §3) | `LoadScript(name, path, content, scriptId)`, `RemoveScript`, `GetScriptLog` | `ScriptManager::LoadScript/ProcessEvent/ProcessMemoryOperation` | Scripts are event-driven, not co-routine/blocking. Sandbox: `io`, `os`, `package` libraries are not loaded unless `ScriptAllowIoOsAccess` config flag is true; network (LuaSocket) gated by `ScriptAllowNetworkAccess`; watchdog `ScriptTimeout` default 1 s per callback (`ScriptingContext.cpp:54-100, 150-166`; `ScriptWindowConfig.cs:29`). |

Additional GUI-only debugger features (not exposed via Lua; some via C API): memory search
(`UI/Debugger/Windows/MemorySearchWindow`), watch window, disassembly editor/modification
(frozen addresses via `UpdateFrozenAddresses`), assembler (`AssembleCode` C API, `NesAssembler`),
code/data marking (`MarkBytesAs`), save ROM to disk with CDL stripping
(`DebugApi.SaveRomToDisk`/`NesDebugger::SaveRomToDisk`), audio/DMA/APU views via Register Viewer,
HD-pack tools (out of scope).

---

## 3. Lua API reference

### 3.1 Environment and execution model

- Lua **5.5.1** (`Lua/lua.h:20-24`), standard base/table/string/math/coroutine/utf8/debug
  libraries; `io`, `os`, `package` only when `AllowIoOsAccess`; LuaSocket `socket.core`/`mime.core`
  when `AllowIoOsAccess && AllowNetworkAccess` (`ScriptingContext::LuaOpenLibs`,
  `ScriptingContext.cpp:150-166`).
- One global table `emu` (`luaL_requiref(_lua, "emu", LuaApi::GetLibrary, 1)`) with 54 functions,
  7 enum pseudo-functions, plus `emu.memType` enumerated from `enum class MemoryType`
  (`LuaApi.cpp:88-198`). "Debug" variants of relative memory types are generated by OR-ing
  `0x100` (`nesMemory` 8 → `nesDebug` 264; `nesPpuMemory` 9 → `nesPpuDebug` 265) — only
  `read/write/read16/...` decode that bit; `getMemorySize` rejects the combined value because it
  checks the raw enum (`LuaApi.cpp:288-296`; verified `probe2.txt`).
- Callbacks are invoked synchronously by the emulator thread. Watchdog: `ScriptTimeout` seconds
  (default 1) applies per callback invocation; timer resets at entry of each event/memory callback
  batch (`ScriptingContext::ExecutionCountHook`, `InternalCallMemoryCallback`, `CallEventCallback`).
  Long callbacks throw a Lua error ("Maximum execution time … exceeded"). Errors are appended to
  the script log and do not stop emulation.
- Two callback classes: **memory callbacks** (`Read`, `Write`, `Exec`) and **event callbacks**
  (`Nmi`, `Irq`, `StartFrame`, `EndFrame`, `Reset`, `ScriptEnded`, `InputPolled`, `StateLoaded`,
  `StateSaved`, `CodeBreak`, `HaltStarted`, `HaltEnded`; `Core/Shared/EventType.h`).
  Event callback signature: `function(cpuType)` (except `InputPolled` etc. same). Memory callback
  signature: `function(address, value)`; returning an integer replaces the value for reads/writes.
  `addMemoryCallback` returns an integer reference usable with `removeMemoryCallback`.
- **Read callback** runs after the read and can replace the returned byte. **Write callback** runs
  before the write and can replace the written byte; returning `nil` leaves it unchanged.
  Mapper/PPU effects happen **after** the callback returns — verified for mapper writes (see
  Architecture §2.5 Q7) and source for PPU writes (`BaseMapper::WriteVram`,
  `NesMemoryManager::Write`). [Source-verified] + [Experimental]
- Relative memory callback address matching: callbacks registered with `nesMemory` match the CPU
  bus address (`$0000-$FFFF`); `nesPpuMemory` matches the PPU bus address passed by
  `ProcessPpuRead/Write` (`$0000-$3FFF`); absolute memory types match physical offsets. Calling
  `convertAddress` inside a callback is allowed.
- `inputPolled` is the documented place to call `setInput` (`LuaDocumentation.json`); state set in
  `endFrame` is overwritten by `BaseControlManager::UpdateInputState` at the next poll — verified
  experimentally (`probe4` vs `probe5`). `setInput(inputTable, port, subPort)` has a stack-reading
  quirk in `LuaApi.cpp:980-1026`: with 2 arguments the port resolves to default 0; use
  `emu.setInput(t, 0)` for port 0 (bundled `ReverseMode.lua` does this). [Source-verified] +
  [Experimental]

### 3.2 Complete function list (64 entries in `LuaDocumentation.json`, checked against `LuaApi.cpp`)

Signatures below follow the **actual Lua argument order** (reverse of `LuaCallHelper` pop order in
`LuaApi.cpp`, and consistent with `UI/Debugger/Documentation/LuaDocumentation.json`).

| Function (Lua call form) | Source line | Notes |
|---|---|---|
| `emu.read(address, memoryType, signed?) -> int` | 297 | 8-bit; `nesDebug`/`nesPpuDebug` avoid side effects on writes? (documented; source uses `DebugRead` either way, see §2) |
| `emu.write(address, value, memoryType)` | 314 | Side effects occur for `nesMemory`/`nesPpuMemory`; use Debug variants to suppress register side effects |
| `emu.read16/read32(address, memoryType, signed?)` | 330/347 | Little-endian `memorySize` wrap at end |
| `emu.write16/write32(address, value, memoryType)` | 364/380 | |
| `emu.readWord/writeWord` | aliases of 16-bit | Backward compatibility |
| `emu.convertAddress(address, memoryType, cpuType?) -> {address, memType} \| nil` | 395 | Relative→absolute (e.g. `nesMemory` → `nesPrgRom` offset) or absolute→relative; returned keys are `address` and `memType` |
| `emu.getLabelAddress(label) -> {address, memType} \| nil` | 426 | Also tries `label.."+0"` for multi-byte labels |
| `emu.addMemoryCallback(callback, callbackType, startAddress, endAddress?, cpuType?, memoryType?) -> int` | 451 | Defaults: `endAddress=startAddress`, `cpuType=cpuType.nes`, `memoryType=memType.nesMemory` |
| `emu.removeMemoryCallback(reference, callbackType, startAddress, endAddress?, cpuType?, memoryType?)` | 482 | Must match registration parameters |
| `emu.addEventCallback(callback, eventType) -> int` | 511 | Callback receives `cpuType` |
| `emu.removeEventCallback(reference, eventType)` | 524 | |
| `emu.getMemorySize(memoryType) -> int` | 288 | Rejects Debug-suffixed values (checks raw enum) |
| `emu.measureString(text, maxWidth?) -> {width, height}` | 537 | |
| `emu.drawString/drawLine/drawPixel/drawPixels/drawRectangle/clearScreen` | 552-670 | Debug HUD/console overlay drawing |
| `emu.getScreenSize()`, `getDrawSurfaceSize(surface?)`, `getScreenBuffer()`, `setScreenBuffer(buffer)`, `getPixel(x,y)`, `selectDrawSurface(surface, scale?)`, `getMouseState()` | 684-803 | Frame buffer access (see bundled scripts) |
| `emu.log(data)` | 809 | Log window |
| `emu.displayMessage(category, text)` | 821 | |
| `emu.reset()` | 838 | System reset |
| `emu.stop(exitCode?)` | 847 | Stops emulation; with `--testRunner`, process exit code = stop code (experiment: `stop(0)` → exit 0) |
| `emu.breakExecution()` | 856 | Requests break at next instruction (`Step(defaultCpu,1,Step)`) |
| `emu.resume()` | 865 | Resumes after break |
| `emu.step(count, stepType, cpuType?)` | 874 | `stepType` enum excludes `stepBack` |
| `emu.rewind(seconds)` | 893 | Exec memory callback only; requires rewind enabled |
| `emu.takeScreenshot() -> string` | 904 | Returns PNG binary data as a Lua string (write via I/O to save) |
| `emu.getInput(port, subPort?) -> table` | 945 | Buttons `a,b,start,select,up,down,left,right` (lowercase) |
| `emu.setInput(inputTable, port, subPort?)` | 980 | See timing/arity notes in §3.1 |
| `emu.getAccessCounters(memoryType, counterType) -> array` | 1028 | `counterType`: `readCount=0, writeCount=1, execCount=2, lastReadClock=3, lastWriteClock=4, lastExecClock=5`; array indexed `0..size-1`; verified `getAccessCounters(memType.nesInternalRam, 1)` |
| `emu.resetAccessCounters()` | 1062 | |
| `emu.getCdlData(memoryType) -> array` | 1070 | Only ROM memory types with a registered CDL (`nesPrgRom`, and `nesChrRom` if CHR ROM present); array indexed `0..size-1`; verified for Dizzy (CHR-RAM → only `nesPrgRom` works) |
| `emu.getRomInfo() -> {name, path, fileSha1Hash}` | 1110 | |
| `emu.createSavestate() -> string` | 1161 | Exec memory callback only |
| `emu.loadSavestate(state) -> bool` | 1171 | Exec memory callback only |
| `emu.getState() -> table` | 1185 | Full console serialized map; see §3.3 |
| `emu.setState(table)` | 1231 | Load from a key-value table |
| `emu.getCpuState(cpuType?) -> table` | 1214 | NES keys: `a, x, y, sp, ps, pc, cycleCount` |
| `emu.setCpuState(table, cpuType?)` | 1246 | |
| `emu.getCpuCycleCount(cpuType?)` | 1316 | |
| `emu.getMasterClock()` | 1328 | |
| `emu.isKeyPressed(keyName)`, `getPressedKeys()` | 924/930 | Host keyboard (not controller) |
| `emu.getScriptDataFolder()` | 1092 | Requires IO/OS access flag |
| `emu.getLogWindowLog()` | 1124 | Emulator log window text |
| `emu.addCheat(cheatType, cheatCode)`, `clearCheats()` | 1132/1147 | |
| Enum tables: `emu.memType`, `emu.callbackType`, `emu.eventType`, `emu.counterType`, `emu.cpuType`, `emu.stepType`, `emu.cheatType`, `emu.drawSurface` | 175-198 | Names are lowercased first letter of C++ enum members |

### 3.3 `emu.getState()` contents for NES (experimental inventory)

`LuaApi::GetState` serializes `NesConsole` with `SerializeFormat::Map`
(`NesConsole::Serialize`, `Core/NES/NesConsole.cpp:100-127`): `_cpu`, `_ppu`, `_memoryManager`,
`_apu`, `_mapper`, `_controlManager` (+ Lua-added `fps`, `clockRate`, `consoleType`, `region`,
`frameCount`, `masterClock`). `Serializer::NormalizeName` strips leading `_` and lowercases, so
keys are prefixed (`cpu.`, `ppu.`, `apu.`, `mapper.`, `memoryManager.`, `controlManager.`).
`Serializer::StreamArray` emits array elements only for `elementCount <= 64`
(`Utilities/Serializer.h:395-410`) and `WriteMapFormat` handles only bool/integral/float/string
(not enums). Consequences (all verified in `run/out/probe1.txt`):

- Present: `cpu.{pc,a,x,y,sp,ps,cycleCount}`, entire `ppu.*` control/mask/status/scroll/vram/
  `paletteRam0..31`/`secondarySpriteRam0..31`, entire `apu.*` channel state (see table above),
  `mapper.bf9097Mode`, `mapper.chrMemoryOffset0..63`, `controlManager.*`, `memoryManager.openBusHandler.*`.
- Absent: `mapper.prgMemoryOffset*` (256 entries > 64), `mapper.mirroringType` (enum), `mapper.prgType*`/
  `aprgMemoryAccess*` (enums), `mapper` RAM arrays, `cpu` `NmiFlag`/`IrqFlag` (hidden in Map mode
  by `NesCpu::Serialize:595-610`). Therefore PRG bank mapping must be obtained via
  `convertAddress` or the C API `GetConsoleState`.

---

## 4. External automation interfaces

### 4.1 Headless test runner (`--testRunner`)

Source: `UI/Program.cs:80-99`, `UI/Utilities/TestRunner.cs`, `UI/Utilities/CommandLineHelper.cs`.

- Invocation documented in `CommandLineHelper.GetAvailableSwitches()`:
  `--testRunner [lua script] [rom file]` — "Runs a Lua script in headless mode (use emu.exit(...) to stop execution)".
  **Source discrepancy:** the implemented Lua function is `emu.stop(exitCode)` (`LuaApi.cpp:847`);
  there is no `emu.exit` in `LuaApi::GetLibrary`. [Source-verified] + [Experimental]
- Flow: `Program.Main` first requires a configuration file (`ConfigManager.GetConfigFile()` =
  `<HomeFolder>/settings.json`); `HomeFolder` is the exe folder if a portable `settings.json`
  exists there, else `Documents/MesenCE` or legacy `Documents/Mesen2` (`ConfigManager.cs:22-23,
  190-214`). If no config exists the GUI wizard starts instead of the test runner.
  `TestRunner.Run` then: disables settings saving; parses CLI; requires exactly one ROM file;
  `EmuApi.InitDll`; applies config; `InitializeEmu(home, 0, 0, softwareRenderer=true, noAudio=true,
  noVideo=true, noInput=true)`; `Pause`; sets `EmulationFlags.ConsoleMode`; `LoadRom`;
  `DebugWorkspaceManager.Load()`; loads each `.lua` via `DebugApi.LoadScript`; sets
  `MaximumSpeed`; `Resume`; waits until `!IsRunning()` or timeout (default 100 s, override
  `--timeout=N`); returns `GetStopCode()` as process exit code.
- Useful switches (all tested unless noted): `--testRunner`, `--timeout=SECONDS`,
  `--doNotSaveSettings`, `--enableStdout` (log window to stdout), and config-path switches applied
  by `ConfigManager.ProcessSwitch` such as `--debug.scriptWindow.allowIoOsAccess=true` (required
  for Lua `io.open`), `--debug.scriptWindow.scriptTimeout=...`,
  `--preferences.rewindBufferSize=...`. [Source-verified] + [Experimental]
- Isolation: with a `settings.json` containing `{}` next to `Mesen.exe`, all extracted dependency
  DLLs, `Debugger/NES/*.cdl`, and saves stay inside the exe folder. `DependencyHelper` extracts
  embedded native files (e.g. `MesenCore.dll`) into `HomeFolder` (`UI/Utilities/DependencyHelper.cs`).
- Performance: 40 frames ≈ 0.3 s, 600 frames ≈ 1.1 s, 1205 frames with Lua callbacks ≈ 2.1–2.3 s
  wall clock on this machine including startup (`time` measurements of `probe3`/`probe4`/`probe5`).
  [Experimental]
- Limitations: no IPC/socket; the parent process cannot inject commands mid-run (control happens
  through the Lua script or via the C ABI); no built-in way to read the script log from stdout
  (`ScriptingContext::Log` writes to its own ring buffer; `emu.getLogWindowLog()` returns
  `MessageManager` log, not the script log — use `io` to write output files); debugger is attached
  only because a script is loaded; no Lua API for trace logger/breakpoints; "test runner" is intended
  for project CI tests, not a documented stable public automation API.

### 4.2 `MesenCore.dll` C ABI

`InteropDLL/InteropDLL.vcxproj` builds `MesenCore.dll` exporting `extern "C"` functions used by
the C# UI (`UI/Interop/*.cs` P/Invokes; e.g. `UI/Interop/DebugApi.cs` contains ~89 `DllImport`
declarations, `EmuApi.cs` ~43). The DLL is extracted next to `Mesen.exe` at runtime.

Key exported groups:

- **Emulator lifecycle** (`InteropDLL/EmuApiWrapper.cpp`): `InitDll`, `InitializeEmu`,
  `LoadRom(filename, patchFile)`, `Pause`, `Resume`, `IsPaused`, `IsRunning`, `Stop`,
  `GetStopCode`, `Release`, `GetRomInfo`, `GetRomHash`, `SaveStateFile`, `LoadStateFile`,
  `SaveState`, `LoadState`, `GetTimingInfo`, `TakeScreenshot`, `GetLog`, `GetGameMemorySize`.
- **Debugger** (`InteropDLL/DebugApiWrapper.cpp`): `InitializeDebugger`, `ReleaseDebugger`,
  `IsDebuggerRunning`, `IsExecutionStopped`, `ResumeExecution`, `Step`, `GetDisassemblyOutput`,
  `GetDisassemblyRowAddress`, `SearchDisassembly`, `FindOccurrences`, `SetTraceOptions`,
  `GetExecutionTrace`, `ClearExecutionTrace`, `StartLogTraceToFile`, `StopLogTraceToFile`,
  `SetBreakpoints`, `SetInputOverrides`, `EvaluateExpression`, `GetCallstack`,
  `GetProfilerData/ResetProfiler/GetProfilerCpuUsage`, `GetConsoleState`, `GetCpuState`,
  `GetPpuState`, `SetCpuState`, `SetPpuState`, `GetProgramCounter`, `SetProgramCounter`,
  `GetDebuggerFeatures`, `GetInstructionProgress`, `GetDebuggerLog`, `UpdateFrozenAddresses`,
  `GetMemorySize/State/Value/Values`, `SetMemoryState/Value/Values`, `GetAbsoluteAddress`,
  `GetRelativeAddress`, `SetLabel`, `ClearLabels`, `ResetMemoryAccessCounts`,
  `GetMemoryAccessCounts`, `GetCdlStatistics`, `GetCdlFunctions`, `ResetCdl`, `SaveCdlFile`,
  `LoadCdlFile`, `GetCdlData`, `SetCdlData`, `MarkBytesAs`, `GetTileView`, `GetPpuToolsState`,
  `GetTilemap`, `GetTilemapSize`, `GetTilemapTileInfo`, `GetSpritePreviewInfo`, `GetSpriteList`,
  `GetPaletteInfo`, `SetPaletteColor`, `GetTilePixel`, `SetTilePixel`, `GetDebugEvents`,
  `GetEventViewerOutput/Event`, `LoadScript`, `RemoveScript`, `GetScriptLog`, `AssembleCode`,
  `GetRomHeader`, `SaveRomToDisk`.
- **Input/config/history/record/netplay** wrappers in sibling files.

The ABI is C-compatible and could be loaded via Python `ctypes`, but: (a) structs are shared
C++ layout structs from `Core/Debugger/DebugTypes.h` (must be mirrored carefully), (b) the DLL
depends on being initialised in the same order as `TestRunner`/UI (`InitDll` → `InitializeEmu` →
`LoadRom` → debugger auto-init on first debug call), (c) it is part of the GPL-3.0 work (see
`RECOMMENDATIONS.md` §1), (d) `MesenCore.dll` is not published as a standalone SDK; the supported
artifact is the Mesen application. [Source-verified] + [Inferred]

### 4.3 File-based interfaces

- **CDL:** auto-loaded from / auto-saved to `<HomeFolder>/Debugger/NES/<romfile>.cdl` (CDLv2 +
  CRC32 + 262,144 bytes for Dizzy; `CodeDataLogger::GetCdlFilePath`, `CdlManager::LoadCdlFiles/
  SaveCdlFiles`); `AutoResetCdl` default true. In our runs `Debugger/NES/dizzy.nes.cdl` was created
  automatically. [Source-verified] + [Experimental]
- **Debug workspace / labels:** `<DebuggerFolder>/<rom>.json` (`DebugWorkspaceManager`), plus
  auto-loaded `.mlb/.sym/.dbg/.cdb/.elf/.fns` files next to the ROM (config-gated).
- **Savestates:** `.mss` via C API/UI; Lua can produce binary strings in exec callbacks.
- **Screenshots:** Lua `takeScreenshot()` returns PNG bytes; C API `TakeScreenshot` writes to the
  UI screenshot handler; `emu.getScreenBuffer()` returns raw pixels.
- **Lua output:** only via enabled `io` (or `log` + UI log, not stdout).

---

## 5. Answers: what can an external Python process do?

| Goal | Available? | Exact mechanism |
|---|---|---|
| Start / load a ROM | **Yes** | Launch `Mesen.exe --testRunner [--timeout=N] [--doNotSaveSettings] [--enableStdout] [--debug.scriptWindow.allowIoOsAccess=true] script.lua rom.nes` as a subprocess (TestRunner loads ROM and script). Or C ABI: `InitDll` → `InitializeEmu` → `LoadRom`. A valid `settings.json` must exist in HomeFolder for the test runner path. [Source-verified] + [Experimental] |
| Pause / resume emulation | **Yes (script-driven or C ABI)** | Lua `emu.breakExecution()` (request break at next instruction), `emu.resume()`, `emu.stop(code)`; C ABI `Pause`/`Resume`/`IsPaused`/`Step`. No external async pause in testRunner mode without script cooperation. [Source-verified] |
| Advance a specified number of frames | **Yes (counted)** | Event callbacks `startFrame`/`endFrame`; call `emu.stop(0)` at the target frame (our probes). Or `emu.step(1, emu.stepType.ppuFrame)`. No blocking `frameadvance` function. [Source-verified] + [Experimental] |
| Read CPU registers | **Yes** | `emu.getState()["cpu.pc"/"cpu.a"/...]`, `emu.getCpuState()`, `emu.getCpuCycleCount()`, `emu.getMasterClock()`; C ABI `GetCpuState`/`GetProgramCounter`. Verified `probe1`/`probe2`. |
| Read arbitrary CPU memory | **Yes** | `emu.read(address, emu.memType.nesMemory|nesDebug)` or absolute types (`nesInternalRam`, `nesPrgRom`, …); `read16/read32`; full buffers via loop / C ABI `GetMemoryState`/`GetMemoryValues`. Verified 2048-byte RAM dumps. |
| Read PPU memory | **Yes** | `emu.read(ppuAddr, emu.memType.nesPpuMemory|nesPpuDebug)` for `$0000-$3FFF`; `nesPpuMemory` covers CHR-RAM, nametables (address-translated), palette RAM. Verified nametable/palette/CHR dumps. |
| Read CHR-RAM | **Yes** | `emu.read(addr, emu.memType.nesChrRam)` (8,192 bytes physical) or PPU `$0000-$1FFF`; C ABI `GetMemoryState(NesChrRam)`. Verified byte-exact match with FCEUX snapshots at frames 600/960/1200. |
| Read mapper state | **Partial (Lua) / Yes (C ABI)** | Lua `getState()` → `mapper.bf9097Mode`, `mapper.chrMemoryOffset0..63`; PRG bank via `emu.convertAddress(cpuAddr, emu.memType.nesMemory)` → physical PRG offset, bank = offset/0x4000; mirroring via `convertAddress(0x2000/0x2400/0x2800/0x2C00, nesPpuMemory)`. C ABI `GetConsoleState` returns full `CartridgeState.PrgMemoryOffset[0x100]` and `Mirroring`. No single Lua call returns the active PRG bank number. Verified experimentally. |
| Set breakpoints / watchpoints | **Watchpoints via Lua callbacks; breakpoints via C ABI only** | Lua `addMemoryCallback(fn, callbackType.read|write|exec, start, end?, cpuType, memType)` gives non-halting hooks (can call `emu.breakExecution()` inside); there is **no** Lua breakpoint list API. C ABI `SetBreakpoints` supports execute/read/write ranges with conditions. C ABI `GetDebuggerFeatures` reports RunToIrq/RunToNmi/StepOver/StepOut/StepBack/CallStack/CpuCycleStep. |
| Receive instruction execution events | **Yes** | `addMemoryCallback(fn, emu.callbackType.exec, start, end?, emu.cpuType.nes, emu.memType.nesMemory)`; callback receives `(address, opcodeByte)` for every opcode fetch in range; use `getState()["cpu.*"]` for registers; `convertAddress(address, nesMemory)` yields bank-qualified physical offset. Verified for `$93A2` (864 hits, frames 340–1204, physical `0x213A2` bank 8) and `$80E7` (705,577 hits, frames 858–1204). No Lua trace-logger API. |
| Receive memory access events | **Yes** | Same `addMemoryCallback` with `read`/`write` on CPU bus (`nesMemory`), PPU bus (`nesPpuMemory`), or absolute memory types (`nesChrRam`, `nesNametableRam`, `nesPaletteRam`, `nesSpriteRam`, `nesPrgRom`, …). Verified: `$C000-$FFFF` writes (mapper), PPU bus writes (CHR 31,648 / NT 17,665 / palette 19,819 in probe5). Callback return value overrides read/write value. |
| Save snapshots or dumps | **Yes** | Lua: raw memory dumps via `read` loops + `io` (IO permission needed), `createSavestate()`/`loadSavestate()` (inside exec callback), `takeScreenshot()`; C ABI: `SaveStateFile`/`LoadStateFile`, `GetMemoryState`, `SaveCdlFile`. CDL auto-saves on debugger teardown. Verified raw RAM/CHR/NT/palette dumps and auto-saved CDL. |
| Capture execution traces to a file | **Yes with custom Lua (exec callbacks + io); built-in trace logger is C ABI/UI only** | Built-in Trace Logger: `SetTraceOptions(CpuType, {Enabled=true, Format, Condition, …})` + `StartLogTraceToFile(path)` / `StopLogTraceToFile()` (C ABI, `InteropDLL/DebugApiWrapper.cpp:109-131`), 30,000-row ring, text output. From Lua only exec callbacks writing own lines (with `AllowIoOsAccess`); slow for whole sessions but exact for bounded ranges. |

---

## 6. Experimental validation summary (isolated, Dizzy ROM copy)

All scripts and outputs are under `C:\Leonov\mesence-recon\` (scripts in `scripts/`, outputs in
`run/out/`; never in the ROM Inspector repo). Headless command pattern:

```powershell
cd C:\Leonov\mesence-recon\dist\mesen-nightly
.\Mesen.exe --testRunner --timeout=240 --doNotSaveSettings `
  --debug.scriptWindow.allowIoOsAccess=true `
  C:/Leonov/mesence-recon/scripts/probe5.lua C:/Leonov/mesence-recon/run/rom/dizzy.nes
```

| Observation | Result | Evidence |
|---|---|---|
| Header / ROM load | NES 2.0, mapper 71 sub 0, PRG 256 KiB, CHR RAM 8 KiB, vertical mirroring, no battery/trainer | `probe2_stdout.log` / `probe5_stdout.log` |
| `getState()` inventory | 301 keys; APU/PPU/CPU full state; `mapper.bf9097Mode`; `mapper.chrMemoryOffset0..63`; no PRG offsets/mirroring | `probe1.txt` |
| `convertAddress` | `$8000→PRG offset` reveals bank (frame 1: bank 4; frame 30: bank 12; frame 40: bank 0x30000=bank 12; `$C000→0x3C000` bank 15) | `probe1.txt`, `probe2.txt` |
| Mirroring / CHR mapping | Vertical (`$2000/$2800→0`, `$2400/$2C00→0x400`); `$0000-$1FFF` → `nesChrRam` 0..8191 | `probe2.txt` |
| Memory callbacks | CPU bus read/write/exec and PPU bus write callbacks fire; mapper write callback is pre-write; callback argument order is `(fn, callbackType, start, end, cpuType, memoryType)` | `probe2.txt` (first attempt with swapped args produced 0 PPU callbacks; corrected in `probe3`/`probe5`) |
| Access counters | `getAccessCounters(nesInternalRam, 1)` → 536 bytes with nonzero write counts by frame 60; read counters 324 bytes | `probe3.txt` |
| CDL | active from frame 1 with script attached; `getCdlData(nesPrgRom)` returns 262,144-entry table; auto-saved CDLv2 file 262,153 bytes with CRC32 `0xF732C8FD` (= PRG CRC32) | `probe1.txt`, `dist/mesen-nightly/Debugger/NES/dizzy.nes.cdl` |
| Input injection | `emu.setInput(table, 0)` inside `inputPolled` callback drives game; in `endFrame` it is overwritten | `probe4` (no transition) vs `probe5` (intro at 619, room load 844) |
| Runtime timeline | `$B500` logo frame 19; `$D50B` JSR sound and `$93A2` bank-8 driver first at frame 340 every frame to 1204 (864 hits); `$92AA` intro frame 619; `$C500` room load frame 844; `$C6AC` marker frame 847; `$80E7` renderer frames 858–1204 (705,577 hits); `$FA45` 3 hits, `$DE1C` 18, `$DEBF` 27, `$FA94` 4; `$F98D` SFX trigger 0, `$988F` SFX override 0, `$97FD` arpeggio 0 (same paths unexercised in the FCEUX session) | `probe5.txt` |
| PPU write stream | `nesPpuMemory` write callback: CHR 31,648, nametable 17,665, palette 19,819 writes over 1205 frames; first writes at frame 19 by PC `$FB44`/`$FB56` | `probe5.txt` |
| Snapshots | CHR-RAM, nametable (4,096-byte PPU view) and palette dumps: byte-identical to FCEUX at frames 600, 960, 1200 (frame 240: NT/palette identical, CHR differs in 2,840 bytes); RAM differs in 99–121 bytes (mostly `$0100` VRAM-queue/stack residue and timing/audio counters) | comparison script over `run/out/*_mesen_*.bin` vs `output/analysis-run-v2/traces/*` (see `ROM_INSPECTOR_COMPARISON.md` §4) |

---

## 7. Assessment as a runtime instrumentation backend

**Verdict: usable as a second, independent instrumentation backend via the headless test runner +
Lua script producing files; not a drop-in replacement for the FCEUX stage as-is.**

Strengths relative to the FCEUX Lua pipeline:

- Much richer read-only observability: typed memory spaces with side-effect-free reads, PPU-bus
  write stream with exact VRAM addresses, full APU channel state, access counters, CDL with
  jump-target/sub-entry-point flags and CRC, physical PRG offset conversion, save states in exec
  callbacks, rewind/step-back, breakpoints/profiler/call stack via C ABI.
- Headless and fast: 1,205 frames with several Lua hooks in ~2.1 s wall clock.
- Deterministic startup (default RAM zeroed; `RamPowerOnState` configurable).

Friction points that must be designed around if used by an external Python process:

1. Scripts are callback-driven; there is no blocking frame loop. Timing of input injection matters
   (`inputPolled`, not `endFrame`).
2. Lua I/O is disabled by default; file/network output requires an explicit CLI/config switch
   (`--debug.scriptWindow.allowIoOsAccess=true`, and `allowNetworkAccess` for sockets). The
   1-second per-callback watchdog applies.
3. `--testRunner` is a CI-oriented utility, not documented as a stable IPC API; no bidirectional
   control channel, no stdout for script logs; requires an existing `settings.json`.
4. Several debugger features exist only in the C ABI/UI (breakpoints, trace logger, profiler,
   call stack, tile/sprite viewers, CDL save path). Lua must emulate them with memory callbacks
   (accurate but higher overhead) or the C ABI must be used (GPL/ABI coupling).
5. Mapper 71 `$8000-$BFFF` write semantics differ from our profile (not exercised on Dizzy);
   CIC stun latch is not modelled (same as FCEUX); RAM power-on state differs from FCEUX (zeros
   vs FCEUX's observed `FF` residue), producing harmless stale-buffer differences.
6. Callback argument order (`cpuType` before `memoryType`), pre-write timing for mapper/PPU
   writes, and the `setInput` arity quirk are easy pitfalls; they are documented here and validated
   experimentally.
