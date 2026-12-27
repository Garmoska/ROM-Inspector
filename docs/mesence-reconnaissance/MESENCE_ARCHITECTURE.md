# MesenCE Architecture and Source-Code Map

Research-only reconnaissance for **ROM Inspector** (no ROM Inspector source, analysis run,
ROM, Ghidra or FCEUX configuration was modified).

## 0. Retrieval metadata and provenance

| Item | Value | Evidence |
|---|---|---|
| Repository | <https://github.com/nesdev-org/MesenCE> | [Source-verified] `git remote -v` |
| Branch | `master` (`origin/HEAD -> origin/master`) | [Source-verified] `git rev-parse`, `git symbolic-ref` |
| Commit inspected (HEAD) | `d4fd23ec48806984f741be6bc186a648815c8ca2` — "Builds: Split builds into separate workflows for each OS (#329)", committed 2026-12-24 23:55:20 +0900 | [Source-verified] `git log -1` |
| Retrieval date | 2026-12-25 (local date; clone performed 2026-12-25 morning) | [Measured] |
| Working tree | clean (`git status --short` empty) | [Measured] |
| Latest release tag | `2.2.1` = `20ba206cef5ba207c21203176d02cb9f43dda9fb`, dated 2026-06-05 02:30:28 -0700; `2.2.0` also present | [Source-verified] `git for-each-ref refs/tags`; GitHub Releases API (`Mesen 2.2.1`) |
| Commits between `2.2.1` and HEAD | 121 | [Source-verified] `git rev-list --count 2.2.1..HEAD` |
| Version reported by source | `2.2.1` — `Core/Shared/EmuSettings.cpp:165` (`EmuSettings::GetVersion()` returns `(2<<16)|(2<<8)|1`) and `UI/UI.csproj:11` (`<Version>2.2.1</Version>`) | [Source-verified] |
| License | GNU GPL v3 (`LICENSE`; `README.md` "License") | [Source-verified] |
| Local isolated clone | `C:\Leonov\mesence-recon\repo` (sparse blob filter, full checkout) | [Measured] |
| Experimental binary | Nightly Windows net10.0 AoT build, downloaded 2026-12-25 from `https://nightly.link/nesdev-org/MesenCE/workflows/build-windows/master/Mesen%20%28Windows%20-%20net10.0%20-%20AoT%29.zip`; zip SHA-256 `2c966ff56de6ac6c70399d41d652d783fd23dc217dcee9bab8da262c419a7bc9`; extracted `Mesen.exe` (65,702,400 bytes, timestamp 2026-12-24 14:59 UTC — 4 minutes after the HEAD commit timestamp, so it corresponds to HEAD `d4fd23ec` or a near-identical commit) | [Measured]; mapping to HEAD is [Inferred] |
| Experimental workspace | `C:\Leonov\mesence-recon\dist\mesen-nightly\` (binary + portable `settings.json`), `...\scripts\` (Lua probes), `...\run\rom\dizzy.nes` (byte-identical copy, SHA-256 `6bc07e1f…4aa05`), `...\run\out\` (probe outputs) | [Measured] |

Evidence labels used in all four reconnaissance documents:

- **[Source-verified]** — read directly in MesenCE source at `d4fd23ec` (path/line cited).
- **[Docs]** — stated in MesenCE documentation or embedded Lua documentation (`UI/Debugger/Documentation/LuaDocumentation.json`), not independently re-derived from code.
- **[Experimental]** — observed by running the isolated nightly `Mesen.exe` headless against the Dizzy ROM copy; outputs in `C:\Leonov\mesence-recon\run\out\`.
- **[Measured]** — observed in the local workspace, git metadata, or existing ROM Inspector artifacts.
- **[Inferred]** — architectural judgement, not directly established.

---

## 1. Repository and architecture reconnaissance

### 1.1 Top-level layout

| Directory | Role |
|---|---|
| `Core/` | Native C++17 emulator core for all supported systems (`NES`, `SNES`, `Gameboy`, `GBA`, `PCE`, `SMS`, `WS`) plus shared infrastructure (`Shared`, `Debugger`, `Netplay`). Compiled as DLL `MesenCore` by `InteropDLL/InteropDLL.vcxproj` (`<TargetName>MesenCore</TargetName>`). |
| `Core/NES/` | NES console: CPU, PPU, APU, mapper framework and all mappers, loaders, header parser, ROM data, NES debugger. |
| `Core/Debugger/` | System-independent debugger: `Debugger`, `BreakpointManager`, `CallstackManager`, `Profiler`, `MemoryDumper`, `MemoryAccessCounter`, `CdlManager`/`CodeDataLogger`, `LabelManager`, `StepBackManager`, `ScriptManager`/`ScriptHost`/`ScriptingContext`/`LuaApi`, `Disassembler`, `ExpressionEvaluator`. |
| `Core/Shared/` | `Emulator`, `IConsole`, `BaseControlManager`, `SaveStateManager`, `RewindManager`, `EmuSettings`, `MessageManager`, `MemoryType`, `EventType`, `RomInfo`, `RecordedRomTest`. |
| `UI/` | .NET 10 / Avalonia desktop front-end (C#): views, view models, config, interop wrappers (`UI/Interop/*.cs`), headless test runner (`UI/Utilities/TestRunner.cs`), debugger windows (`UI/Debugger/Windows`), bundled Lua example scripts (`UI/Debugger/Utilities/LuaScripts`) and Lua API documentation (`UI/Debugger/Documentation/LuaDocumentation.json`). |
| `InteropDLL/` | `extern "C"` C ABI exported by `MesenCore.dll` (`EmuApiWrapper.cpp`, `DebugApiWrapper.cpp`, `TestApiWrapper.cpp`, `ConfigApiWrapper.cpp`, `InputApiWrapper.cpp`, `HistoryApiWrapper.cpp`, `RecordApiWrapper.cpp`, `NetplayApiWrapper.cpp`). |
| `Lua/` | Embedded Lua interpreter (headers declare Lua 5.5.1: `Lua/lua.h` `LUA_VERSION_MAJOR_N 5`, `LUA_VERSION_MINOR_N 5`, `LUA_VERSION_RELEASE_N 1`) and LuaSocket sources. |
| `Windows/`, `Linux/`, `Sdl/`, `MacOS/` | Platform renderers/audio/input/keyboard back-ends used by the core. |
| `Utilities/` | Serialization (`Serializer`), file/zip/IPS/CRC/string utilities, video/audio helpers, `magic_enum`. |
| `.github/workflows/` | Build/test CI; `build-windows.yml` builds `UI` + publishes `Mesen.exe`; `tests.yml` runs `PGOHelper.exe ... citests` against `nesdev-org/MesenTests`. |

### 1.2 Subsystem boundaries

| Boundary | Primary source files / classes / entry points | Responsibility |
|---|---|---|
| **ROM loading and cartridge configuration** | `Core/NES/Loaders/RomLoader.cpp` (`RomLoader::LoadFile`), `Core/NES/Loaders/iNesLoader.cpp` (`iNesLoader::LoadRom`), `Core/NES/NesHeader.cpp` (`NesHeader::Get*`), `Core/NES/RomData.h` (`RomData`, `NesRomInfo`), `Core/NES/MapperFactory.cpp` (`MapperFactory::InitializeFromFile`, `GetMapperFromID`), `Core/NES/GameDatabase.cpp` | Detect format by magic (`NES\x1A`, `FDS\x1A`, `NESM\x1A`, `NSFE`, `UNIF`, `STBX`, or database-assisted headerless), parse header fields, split PRG/CHR/trainer, pick and construct mapper, initialize mapper memory mappings. |
| **CPU emulation** | `Core/NES/NesCpu.h/.cpp` (`NesCpu`, `NesCpuState` in `Core/NES/NesTypes.h`), `Core/NES/Debugger/DummyNesCpu.*`, `Core/Debugger/Base6502Assembler.*`, `Core/NES/Debugger/NesAssembler.*` | 6502 (2A03) instruction execution, cycle accounting, NMI/IRQ/DMC DMA, registers. Calls `_emu->ProcessInstruction<CpuType::Nes>()` at each instruction (`Core/NES/NesCpu.cpp:173`) and `_emu->ProcessMemoryRead/Write<CpuType::Nes>` from the memory manager. |
| **Memory mapping** | `Core/NES/BaseMapper.h/.cpp` (`BaseMapper::SetCpuMemoryMapping`, `SetPpuMemoryMapping`, `SelectPrgPage*`, `SelectChrPage*`, `_prgPages[0x100]`, `_chrPages[0x40]`, `GetAbsoluteAddress`, `GetRelativeAddress`), `Core/NES/NesMemoryManager.h/.cpp` (`Read`/`Write`/`DebugRead`/`DebugWrite`), `Core/NES/NesConsole.h/.cpp`, `Core/NES/INesMemoryHandler.h`, `Core/NES/InternalRamHandler.h` | CPU-side 256-byte page tables mapping `$4020-$FFFF` to PRG ROM / work RAM / save RAM / mapper RAM, PPU-side 256-byte page tables for `$0000-$3FFF` to CHR ROM/RAM/nametable RAM/palette, plus fixed internal RAM `$0000-$1FFF` (mirrored 2 KiB). |
| **Mapper implementations** | `Core/NES/Mappers/**` (≈ hundreds of headers organised by vendor), selected in `Core/NES/MapperFactory.cpp:GetMapperFromID` (`switch(romData.Info.MapperID)`); shared base `Core/NES/BaseMapper.h`; debugger mapper-state hook `BaseMapper::GetMapperStateEntries()` / `GetState()` | Register writes (`WriteRegister`), optional reads (`ReadRegister`, default reads disabled), bank/page selection, mirroring changes, IRQ/audio hooks, per-mapper state serialization (`Serialize`). |
| **PPU** | `Core/NES/BaseNesPpu.h/.cpp`, `Core/NES/NesPpu.h/.cpp` (`NesPpu<T>`), `Core/NES/DefaultNesPpu.h`, `Core/NES/NesTypes.h` (`NesPpuState`), `Core/NES/Debugger/NesPpuTools.*` | Scanline/dot PPU state machine, register handling (`$2000-$2007`), VRAM reads/writes via `_mapper->ReadVram/WriteVram`, OAM, palette RAM, sprite-0 hit, NMI generation, nametable mirroring through mapper mapping. |
| **APU** | `Core/NES/APU/NesApu.h/.cpp`, `SquareChannel.h`, `TriangleChannel.h`, `NoiseChannel.h`, `DeltaModulationChannel.h/.cpp`, `ApuEnvelope.h`, `ApuLengthCounter.h`, `ApuTimer.h`, `ApuFrameCounter.h`, `Core/NES/NesSoundMixer.*` | Register semantics for `$4000-$4017`, per-channel timers/envelopes/length counters, frame sequencer, DMC DMA hook. Full channel state is serialized (and therefore exposed in Lua `getState()`, see §1.3). |
| **Debugger** | `Core/Debugger/Debugger.h/.cpp` (`Debugger`, `DebuggerRequest`), `Core/Debugger/IDebugger.h`, `Core/NES/Debugger/NesDebugger.h/.cpp` (`NesDebugger`), `BreakpointManager`, `CallstackManager`, `Profiler`, `MemoryAccessCounter`, `MemoryDumper`, `Disassembler`, `ExpressionEvaluator` (+ per-CPU variants), `CdlManager`, `CodeDataLogger`, `NesCodeDataLogger`, `LabelManager`, `StepBackManager`, `PpuTools`/`NesPpuTools`, `FrozenAddressManager` | All execution/data breakpoints, stepping, call-stack/profiler tracking, memory inspection, CDL, disassembly/labels, expression evaluation, reverse execution, PPU tile/sprite inspection. Most hooks run only while a `Debugger` instance exists (`Emulator::_internalDebugger != nullptr`, `Core/Shared/Emulator.h:285-360`). |
| **Trace / logging facilities** | `Core/Debugger/BaseTraceLogger.h` (template), `Core/NES/Debugger/NesTraceLogger.*`, `Core/Debugger/ITraceLogger.h`, `Core/Debugger/TraceLogFileSaver.h`, `Core/NES/Debugger/NesEventManager.*`, `Core/Debugger/BaseEventManager.*`, `Core/Debugger/MemoryAccessCounter.*`, `Core/Debugger/Profiler.*`, `Core/Debugger/CallstackManager.*`, `Core/Shared/MessageManager.*` | (a) Execution trace logger ring buffer of 30,000 rows (`BaseTraceLogger::ExecutionLogSize`), optional text-file logging (`TraceLogFileSaver`), (b) per-frame debug event viewer data (NMI/IRQ/sprite-0/DMA/register writes/background-color changes), (c) per-address read/write/exec counters and last-access clock, (d) JSR/RTS-based callstack and function profiler, (e) log window / stdout (`--enableStdout`). |
| **Lua scripting and external interfaces** | `Core/Debugger/LuaApi.h/.cpp`, `ScriptingContext.cpp`, `ScriptManager.cpp`, `ScriptHost.cpp`, `LuaCallHelper.cpp`; `UI/Utilities/TestRunner.cs`, `UI/Utilities/CommandLineHelper.cs`, `UI/Interop/*.cs`; `InteropDLL/*.cpp` (`MesenCore.dll`) | Script sandbox/context, `emu` global API, memory/event callbacks, savestate/rewind/step, CDL/access-counter getters; headless `--testRunner`; C ABI for UI and potential external callers; label/Cdl/workspace file integration (`UI/Debugger/Utilities/DebugWorkspaceManager.cs`). |

### 1.3 Key call chain for load → mapper → bank switch → PPU

```
RomLoader::LoadFile (Core/NES/Loaders/RomLoader.cpp)
  └─ iNesLoader::LoadRom (Core/NES/Loaders/iNesLoader.cpp:12)
       ├─ NesHeader::GetMapperID / GetSubMapper / GetRomHeaderVersion / GetPrgSize / GetChrSize / GetChrRamSize ...
       └─ fills RomData { Info, PrgRom, ChrRom, ChrRamSize, ... }
MapperFactory::InitializeFromFile (Core/NES/MapperFactory.cpp:651)
  ├─ GetMapperFromID -> case 71: new BF909x() (Core/NES/MapperFactory.cpp:363)
  └─ BaseMapper::Initialize (Core/NES/BaseMapper.cpp:612)
       ├─ copies PRG/CHR into _prgRom/_chrRom, registers MemoryType::NesPrgRom / NesChrRom
       ├─ Initialise save/work/mapper/nametable RAM; InitializeChrRam if no CHR ROM (line 505)
       ├─ SetPpuMemoryMapping(0x0000,0x1FFF, ChrRam) when CHR RAM exists
       ├─ SetupDefaultWorkRam; SetMirroringType(romData.Info.Mirroring) (line 845)
       └─ InitSpecificMapper -> BF909x::InitMapper (BF909x.h:15)
NesMemoryManager::Write (Core/NES/NesMemoryManager.cpp:125)
  ├─ _emu->ProcessMemoryWrite<CpuType::Nes> (debugger hooks + Lua write callbacks; before the write)
  └─ _ramWriteHandlers[addr]->WriteRam -> BaseMapper::WriteRam -> BF909x::WriteRegister (BF909x.h:28)
       └─ SelectPrgPage(0, value) -> SetCpuMemoryMapping -> records _prgMemoryOffset/_prgPages
PPU $2007 write -> NesPpu::WriteVram -> BaseMapper::WriteVram (Core/NES/BaseMapper.cpp:997)
  ├─ _emu->ProcessPpuWrite<CpuType::Nes>(addr, value, NesPpuMemory) (Lua PPU write callbacks fire here)
  └─ InternalWriteVram -> _chrPages[addr >> 8][(uint8_t)addr] = value
```

---

## 2. ROM loading and cartridge model

### 2.1 iNES and NES 2.0 parsing

All header fields are decoded in `Core/NES/NesHeader.h` (layout struct `NesHeader`, 16 bytes) and
`Core/NES/NesHeader.cpp`:

| Function | Lines | Behaviour |
|---|---|---|
| `GetRomHeaderVersion` | 82–91 | `(Byte7 & 0x0C)==0x08` → NES 2.0; `==0x00` → iNES; otherwise "OldiNes". |
| `GetMapperID` | 6–17 | NES 2.0: `((Byte8 & 0x0F) << 8) | (Byte7 & 0xF0) | (Byte6 >> 4)` (12-bit); iNES: `(Byte7 & 0xF0) | (Byte6 >> 4)`; old iNES: `Byte6 >> 4`. |
| `GetSubMapper` | 180–187 | NES 2.0: `(Byte8 & 0xF0) >> 4`; otherwise `0`. |
| `GetPrgSize` / `GetChrSize` | 110–138 | NES 2.0 supports upper size nibbles in `Byte9` and exponent/multiplier form when low nibble is `0x0F`/high nibble `0xF0`; otherwise `(((Byte9 & 0x0F) << 8) | PrgCount) * 0x4000` and `(((Byte9 & 0xF0) << 4) | ChrCount) * 0x2000`. iNES: `PrgCount == 0` means 256 × 16 KiB. |
| `GetWorkRamSize`/`GetSaveRamSize`/`GetChrRamSize`/`GetSaveChrRamSize` | 140–178 | NES 2.0 `Byte10`/`Byte11` nibbles → `128 * 2^(n-1)` bytes (0 = 0); non-NES 2.0 returns `-1` (defaults apply). |
| `GetMirroringType` | 189–196 | `Byte6 & 0x08` → FourScreens; else `Byte6 & 0x01` → Vertical else Horizontal. |
| `GetGameSystem`/`GetNesGameSystem` | 29–72 | NES 2.0 `Byte7 & 0x03` console type, `Byte12 & 0x03` TV system (0 NTSC, 1 PAL, 2 NTSC/PAL-compatible → NTSC, 3 Dendy); iNES `Byte9 & 0x01` PAL, `Byte7 & 1/2` Vs/PlayChoice. |
| `GetInputType` | 198–210 | NES 2.0 `Byte15` if valid enum index. |

`iNesLoader::LoadRom` (`Core/NES/Loaders/iNesLoader.cpp:12-160`) copies the header, parses all
fields into `RomData::Info` (`NesRomInfo`, `Core/NES/RomData.h`), handles the 512-byte trainer,
computes CRC32 of the PRG+CHR payload and of PRG alone, decides sizes, validates file length
(`prgSize == 0` → error; `prgSize + chrSize > dataSize` → error; `< dataSize` → warning), and
copies data into `romData.PrgRom` and `romData.ChrRom` (padding PRG to at least 256 bytes for mapper
page tables). `RomData.Info.FilePrgOffset` is fixed to `sizeof(NesHeader)` = 16 (line 28).

The header is validated only structurally (magic, non-zero PRG, file long enough for declared
sizes, trainer present). There is no strict NES 2.0 reserved-bit rejection.

For non-NES 2.0 ROMs only, the game database (`GameDatabase::SetGameInfo`) may override mapper,
mirroring or sizes by PRG+CHR CRC32; for NES 2.0 ROMs the database is bypassed for sizes
(`iNesLoader.cpp:69`: `if(!databaseEnabled || romData.Info.IsNes20Header || !GameDatabase::GetDbRomSize(...))`)
and the header is authoritative. [Source-verified]

**Our Dizzy ROM through this parser** — header bytes
`4E 45 53 1A 10 00 71 48 00 00 00 07 02 00 00 01`:

| Byte | Value | Parsed meaning |
|---|---|---|
| 4 / 5 (`PrgCount`/`ChrCount`) | `0x10` / `0x00` | PRG units 16 → 16 × 16 KiB = 256 KiB; CHR ROM 0 |
| 6 (`Byte6`) | `0x71` | mapper low nibble 7; mirroring bit 0 = 1 → Vertical; four-screen bit 3 = 0; battery/trainer bits clear |
| 7 (`Byte7`) | `0x48` | `(0x48 & 0x0C)==0x08` → NES 2.0; mapper high nibble `0x40` → mapper 71; console type bits `0x00` → NES |
| 8 (`Byte8`) | `0x00` | mapper upper nibble 0; submapper 0 |
| 9 (`Byte9`) | `0x00` | PRG upper nibble 0; CHR upper nibble 0 |
| 10 (`Byte10`) | `0x00` | work RAM 0; save RAM 0 |
| 11 (`Byte11`) | `0x07` | low nibble 7 → CHR RAM 128 × 2^6 = 8192 bytes; save CHR RAM 0 |
| 12 (`Byte12`) | `0x02` | TV system "works on NTSC/PAL", resolved to NTSC |
| 13–14 | `0x00` | Vs. PPU variant / reserved |
| 15 (`Byte15`) | `0x01` | input type enum value 1 |

Experimental confirmation (`run/out/probe2_stdout.log` / `probe1.txt`):

```
[iNes] NES 2.0 file: Yes
[iNes] Mapper: 71 Sub: 0
[iNes] PRG ROM: 256 KB
[iNes] CHR ROM: 0 KB
[iNes] CHR RAM: 8 KB
[iNes] CHR Save RAM: 0 KB
[iNes] Work RAM: 0 KB
[iNes] Save RAM: 0 KB
[iNes] Mirroring: Vertical
[iNes] Battery: No
File CRC32: 0x1A93CBFC / PRG CRC32: 0xF732C8FD
```

[Experimental] This matches the ROM Inspector header model (`rom_parser.py` / `mapper_profile.py`
`measured_facts`) exactly.

### 2.2 Internal cartridge representation

1. **`RomData`** (`Core/NES/RomData.h`) is the transient load product: `Info` (`NesRomInfo`:
   format, `IsNes20Header`, `MapperID`, `SubMapperID`, `Mirroring`, `HasBattery`, `HasEpsm`,
   `System`, `InputType`, `Header` copy, CRC32 hashes, `FilePrgOffset`), `PrgRom` bytes,
   `ChrRom` bytes, `TrainerData`, and `ChrRamSize`/`SaveChrRamSize`/`WorkRamSize`/`SaveRamSize`
   (`-1` = unspecified / default).
2. **`MapperFactory::InitializeFromFile`** constructs the mapper via `GetMapperFromID` and calls
   `BaseMapper::Initialize` (see flow above). `BaseMapper` (`Core/NES/BaseMapper.h`) owns:
   - `_prgRom`, `_chrRom`, `_chrRam`, `_workRam`, `_saveRam`, `_mapperRam`, `_nametableRam`
     (all registered with `Emulator::RegisterMemory` as `MemoryType::NesPrgRom`, `NesChrRom`,
     `NesChrRam`, `NesWorkRam`, `NesSaveRam`, `NesMapperRam`, `NesNametableRam`);
   - **CPU mapping tables indexed per 256-byte page**: `_prgPages[0x100]` (host pointer),
     `_prgMemoryOffset[0x100]` (byte offset into the selected source, e.g. `page * pageSize`),
     `_prgMemoryType[0x100]` (`PrgRom`/`SaveRam`/`WorkRam`/`MapperRam`), `_prgMemoryAccess[0x100]`;
   - **PPU mapping tables per 256-byte page**: `_chrPages[0x40]`, `_chrMemoryOffset[0x40]`,
     `_chrMemoryType[0x40]`, `_chrMemoryAccess[0x40]`;
   - current `_mirroringType` (applied via `SetMirroringType`, which calls `SetNametables` →
     `SetPpuMemoryMapping` for `$2000-$2FFF` and `$3000-$3FFF`; `Core/NES/BaseMapper.cpp:845`);
   - `_romInfo` (`NesRomInfo`), sizes, optional `Epsm` expansion audio.
   Page numbers passed to `SelectPrgPage`/`SetCpuMemoryMapping` are reduced with
   `page = page % pageCount` (or `pageCount + page` for negative, e.g. `-1` = last page)
   in `BaseMapper::SetCpuMemoryMapping` (`Core/NES/BaseMapper.cpp:49, 98-106`). Bank switching
   is therefore represented solely by these page tables; there is no separate "current bank
   number" field.
3. **`CartridgeState`** (`Core/NES/NesTypes.h:165-192`) is the debugger-facing snapshot returned by
   `BaseMapper::GetState()` (`Core/NES/BaseMapper.cpp:1151`): sizes, page counts/sizes,
   `PrgMemoryOffset[0x100]`, `PrgType[0x100]`, `PrgMemoryAccess[0x100]`,
   `ChrMemoryOffset[0x40]`, `ChrType[0x40]`, `ChrMemoryAccess[0x40]`, mirroring, battery flag, and
   up to 200 custom `MapperStateEntry` records from the virtual `GetMapperStateEntries()`
   (BF909x returns none). `NesConsole::GetConsoleState` (`Core/NES/NesConsole.cpp:410`) places it
   into `NesState::Cartridge`; this is what the C API `GetConsoleState` returns.
4. **CHR-RAM allocation:** in `BaseMapper::Initialize` (`BaseMapper.cpp:612-756`), if
   `_chrRomSize == 0` (or NES 2.0 header declares CHR RAM) `InitializeChrRam(totalChrRam)` is
   called (`BaseMapper.cpp:505`). `totalChrRam = ChrRamSize + SaveChrRamSize` when either is
   specified; for Dizzy that is `8192 + 0`. With no CHR ROM, `$0000-$1FFF` is mapped to CHR-RAM
   page 0 by default (`SetPpuMemoryMapping(0x0000, 0x1FFF, 0, ChrMemoryType::ChrRam)`), and
   BF909x additionally calls `SelectChrPage(0, 0)`.
5. **SRAM/work RAM:** NES 2.0 declared sizes (`0` for Dizzy) → `_saveRamSize = 0`, `_workRamSize = 0`;
   `SetupDefaultWorkRam` therefore maps nothing at `$6000-$7FFF`. `BaseMapper::GetSaveRamSize()`
   defaults to `0x2000` only when the header gives `-1` (iNES 1.0) and battery is present.
6. **Mirroring:** `BaseMapper::Initialize` calls `SetMirroringType(romData.Info.Mirroring)` from the
   header (Vertical for Dizzy). Any runtime mirroring change is a mapper responsibility.

Experimental verification of the resulting memory model (`run/out/probe2.txt`):

| Query | Result |
|---|---|
| `emu.getMemorySize(memType.nesPrgRom)` | 262144 |
| `emu.getMemorySize(memType.nesChrRam)` | 8192 |
| `emu.getMemorySize(memType.nesChrRom)` | 0 |
| `emu.getMemorySize(memType.nesNametableRam)` | 2048 (2 physical nametables) |
| `emu.getMemorySize(memType.nesInternalRam)` | 2048 |
| `emu.getMemorySize(memType.nesWorkRam)` / `nesSaveRam` / `nesMapperRam` | 0 / 0 / 0 |
| `emu.getMemorySize(memType.nesPaletteRam)` / `nesSpriteRam` / `nesSecondarySpriteRam` | 32 / 256 / 32 |
| `emu.getMemorySize(memType.nesMemory)` / `nesPpuMemory` | 65536 / 16384 (relative CPU/PPU spaces) |
| `emu.convertAddress(0x2000/0x2400/0x2800/0x2C00, nesPpuMemory)` | nametable RAM offsets 0 / 1024 / 0 / 1024 → **vertical mirroring** |
| `emu.convertAddress(0x0000, nesPpuMemory)` / `0x1000` | `nesChrRam` offset 0 / 4096 (8 KiB page mapped at `$0000-$1FFF`) |
| `emu.convertAddress(0x3F00, nesPpuMemory)` | `nesPaletteRam` offset 0 |

[Experimental]

### 2.3 Mapper 71 implementation

Mapper 71 is registered in the mapper factory switch at `Core/NES/MapperFactory.cpp:363`
(mapper ID 71 constructs a `BF909x` instance).

The entire implementation is `Core/NES/Mappers/Codemasters/BF909x.h` (47 lines):

- `class BF909x : public BaseMapper` (line 6).
- Member `bool _bf9097Mode = false; //Auto-detect for firehawk` (line 9).
- `GetPrgPageSize()` = `0x4000` (16 KiB), `GetChrPageSize()` = `0x2000` (8 KiB) (lines 12–13).
- `InitMapper()` (lines 15–26):
  - if `_romInfo.SubMapperID == 1` → `_bf9097Mode = true`;
  - `SelectPrgPage(0, 0)` → PRG bank 0 at `$8000-$BFFF`;
  - `SelectPrgPage(1, -1)` → last PRG bank at `$8000 + 1*0x4000 = $C000-$FFFF` (fixed bank);
  - `SelectChrPage(0, 0)` → 8 KiB CHR page 0 at PPU `$0000-$1FFF` (CHR-RAM for Dizzy).
- `WriteRegister(addr, value)` (lines 28–40) — registered for the default range `$8000-$FFFF`
  (`RegisterStartAddress()`/`RegisterEndAddress()` defaults in `BaseMapper.h:119-120`, added by
  `AddRegisterRange` in `BaseMapper::Initialize`). In prose: if the write address is exactly
  `$9000`, the Firehawk-mode flag is set to true; then, if the address is at least `$C000` **or**
  Firehawk mode is still false, the value is used to select PRG page 0; otherwise (address below
  `$C000` while Firehawk mode is true) the value's bit 4 selects the single-screen mirroring mode
  (`ScreenAOnly` when set, `ScreenBOnly` when clear).
- `Serialize(Serializer& s)` (lines 42–46) serializes `_bf9097Mode` after `BaseMapper::Serialize`
  (which persists page tables, RAM arrays, mirroring type). Consequently `mapper.bf9097Mode`
  appears in Lua `getState()` (see §2.6).

Notable semantics:

- `SelectPrgPage(0, value)` passes the **full 8-bit value**; page selection wraps modulo PRG page
  count (`value % 16` for 256 KiB). There is no explicit `& 0x0F` mask. For a 16-bank (power of
  two) ROM this is identical to masking to the low nibble; for non-power-of-two bank counts the
  two formulas can differ (e.g., 12 banks: `(0x1F & 0x0F) % 12 = 3` vs `0x1F % 12 = 7`).
- Fixed bank `SelectPrgPage(1, -1)` → `pageCount + (-1)` = last bank (physical bank 15 for Dizzy).
- No bus-conflict model (`HasBusConflicts()` not overridden → `false`).
- No CIC/stun latch: writes to `$E000-$FFFF` are ordinary bank-register writes for any address
  ≥ `$C000`.
- Submapper 0 (auto-detect off): writes anywhere in `$8000-$BFFF` select PRG bank; a write to
  exactly `$9000` switches `_bf9097Mode` on, after which writes below `$C000` select
  single-screen mirroring (`$9000` itself falls into the mirroring branch because `addr < 0xC000`
  is evaluated after the flag is set). Submapper 1 starts in Firehawk mode.
- The mirroring selected in Firehawk mode is `ScreenAOnly` when `value & 0x10`, else
  `ScreenBOnly`; header mirroring is not restored when leaving this path.

### 2.4 Comparison with ROM Inspector `mapper_profile.py`

`src/rom_inspector/mapper_profile.py` builds an immutable `MapperProfile` for mapper 71 /
submapper 0 only (2–16 PRG banks, 16 KiB bank size, fixed bank = bank count − 1).

| Aspect | ROM Inspector `mapper_profile.py` | MesenCE `BF909x` (+ `BaseMapper`) | Verdict |
|---|---|---|---|
| Scope | Mapper 71 submapper 0 only; raises `UnsupportedMapperProfileError` otherwise | Mapper 71 all ROM sizes/submappers 0/1; 16 KiB PRG pages, 8 KiB CHR pages, CHR ROM or RAM | MesenCE broader; both correct for our header |
| Bank register window | `$C000-$FFFF` (two monitored regions `$C000-$DFFF`, `$E000-$FFFF`); `$8000-$BFFF` monitored but `affects_prg_bank=False`; `$9000-$9FFF` monitored Fire Hawk window `affects_prg_bank=False` | Any write `$8000-$FFFF`; `$C000-$FFFF` always bank-select; `$8000-$BFFF` bank-select while `!_bf9097Mode`; exactly `$9000` flips `_bf9097Mode`, then `$8000-$BFFF` writes change mirroring | **Divergence in `$8000-$BFFF` for submapper 0.** Unexercised on Dizzy: 0 writes observed there in FCEUX (`bank_other_write_count = 0`) and in our MesenCE run (`mw.low = 0`). [Source-verified] + [Experimental] |
| Bank value derivation | Stored value masked with `0x0F`, then reduced modulo bank count (documented assumption) | Full 8-bit `value % pageCount`; no mask | Equivalent for 16-bank Dizzy; may differ for non-power-of-two bank counts [Source-verified] |
| Fixed bank | `fixed_bank = bank_count - 1` (15) at `$C000-$FFFF` | `SelectPrgPage(1, -1)` → last page at `$C000-$FFFF` | Agree [Source-verified] + [Experimental] |
| Initial bank | `initial_bank = 0`, source `reset_assumption(bank0; MAME reset convention…)` | `SelectPrgPage(0, 0)` in `InitMapper` (deterministic bank 0) | Agree [Source-verified] |
| Mirroring | `mirroring_mode = "hardwired_header"`, no register; header says vertical | `SetMirroringType(header)` in `BaseMapper::Initialize`; mutable only in Firehawk mode | Agree for submapper 0 [Source-verified] + [Experimental] |
| Submapper 1 (Fire Hawk) | Documented in profile notes / monitored region; profile refuses submapper 1 | Implemented: `_bf9097Mode=true` at init; writes `< $C000` set `ScreenAOnly/ScreenBOnly` from bit 4 | MesenCE models it; our profile intentionally does not analyse it |
| CIC/stun latch | `cic_region = (0xE000, 0xFFFF)`, flagged in trace; writes still bank-select | Not modelled; `$E000-$FFFF` writes are plain bank writes | Equivalent behaviour; MesenCE has no metadata flag |
| Bus conflicts | `bus_conflict_model = "none"` | `HasBusConflicts()` false | Agree [Source-verified] |
| CHR-RAM | `chr_size` / `chr_ram_size` measured from header; CHR-RAM 8 KiB | NES 2.0 `GetChrRamSize()` (7 → 8192), mapped at `$0000-$1FFF` (`ChrPageSize` 8 KiB) | Agree [Source-verified] + [Experimental] |
| Static provenance / hypotheses | Explicit measured/external/hypothesis/source lists | None (runtime only) | ROM Inspector carries provenance; MesenCE does not |
| Hardware accuracy caveats (their model vs ours) | `$8000-$BFFF` logged-only, mask-then-mod, CIC metadata | `$8000-$BFFF` bank-select pre-Firehawk, full-value modulo, no CIC latch, `$9000` exact-address auto-detect | Neither implementation is proven on hardware for `$8000-$BFFF`; NESdev wiki lists `$C000-$FFFF` as the bank register. Recorded as a divergence, not resolved here. [Inferred] |

No source code from MesenCE was copied; comparison is behavioural.

### 2.5 Answers to the seven questions

1. **How does MesenCE represent a loaded cartridge internally?**
   As a `RomData` load product (header fields in `NesRomInfo`, byte vectors `PrgRom`/`ChrRom`) handed
   to a subclass of `BaseMapper` (`BF909x` for mapper 71). `BaseMapper` keeps host pointers to PRG
   ROM, CHR ROM/RAM, work/save/mapper/nametable RAM and **per-256-byte-page mapping tables**
   (`_prgPages[0x100]`, `_prgMemoryOffset[0x100]`, `_prgMemoryType`, `_prgMemoryAccess`, and the
   64-entry PPU-side equivalents). There is no explicit "current bank" variable for mapper 71; the
   bank is implicit in the `$8000-$BFFF` page entries (`$80..$BF`) and can be read back as
   `_prgMemoryOffset[0x80] / 0x4000`. Debugger-facing snapshot: `CartridgeState` from
   `BaseMapper::GetState()`. [Source-verified] `Core/NES/BaseMapper.h/.cpp`, `Core/NES/RomData.h`,
   `Core/NES/NesTypes.h:165-192`.

2. **Where is Mapper 71 implemented?**
   `Core/NES/Mappers/Codemasters/BF909x.h` (class `BF909x`), instantiated in
   `Core/NES/MapperFactory.cpp:363` (`case 71: return new BF909x();`). Base mapping machinery is
   in `Core/NES/BaseMapper.cpp/.h`. (Sibling mapper 232 / `BF9096` lives in
   `Core/NES/Mappers/Codemasters/BF9096.h` and is separate.) [Source-verified]

3. **How does its implementation differ from our `mapper_profile.py`?**
   See the table in §2.4. The substantive functional differences are (a) treatment of writes to
   `$8000-$BFFF` in submapper 0 (bank-select vs logged-only), (b) exact `$9000` auto-detect into
   Firehawk mirroring mode, (c) full-value modulo vs mask-then-modulo bank selection, (d) it models
   submapper 1 at runtime, (e) it carries no CIC metadata or provenance. For our ROM's observed
   write pattern (only `$C000-$FFFF`, values ≤ `0x0F` except the boot `$DF` which mod 16 = 15 and
   the static mask also gives 15) the two models produce identical bank states. [Source-verified] +
   [Experimental]

4. **Does it distinguish Mapper 71 submappers?**
   Yes: `NesHeader::GetSubMapper()` reads NES 2.0 `Byte8` high nibble (`Core/NES/NesHeader.cpp:180`),
   `iNesLoader` stores it in `romData.Info.SubMapperID` (`iNesLoader.cpp:32`), and `BF909x` checks
   `SubMapperID == 1` in `InitMapper` and sets `_bf9097Mode`. Submapper 0 stays in auto-detect mode.
   The selected mode is also serialized as `mapper.bf9097Mode` in Lua `getState()` (false for
   Dizzy, observed experimentally). [Source-verified] + [Experimental]

5. **Does it model the relevant Aladdin/Camerica variant correctly?**
   For the *Aladdin Compact Cartridge* single-game Dizzy board, the relevant behaviour is 16 KiB
   switchable at `$8000-$BFFF`, last bank fixed at `$C000-$FFFF`, 8 KiB CHR-RAM, header mirroring,
   bank-select writes at `$C000-$FFFF`. MesenCE implements all of these and produced a runtime
   timeline that matches the existing FCEUX captures at the byte level for CHR-RAM and nametable
   snapshots (frames 600/960/1200) and at function-entry level (intro at frame 619, room loader at
   844, marker at 847, per-frame renderer from 858). Caveat: the `$8000-$BFFF` register window is
   modelled differently from our profile and the CIC latch is not modelled by either emulator;
   Dizzy never writes `$8000-$BFFF` in the captured session, so the divergence is not observable on
   this ROM. [Source-verified] + [Experimental] (details in `ROM_INSPECTOR_COMPARISON.md` §4)
   No claim is made that the hardware behaviour of `$8000-$BFFF` was verified.

6. **Can its internal mapper state be queried externally or through Lua/debugger interfaces?**
   - **Internal C++:** yes — `BaseMapper::GetState()` → `CartridgeState` (full `PrgMemoryOffset[0x100]`,
     `ChrMemoryOffset[0x40]`, mirroring, sizes) and `BF909x::_bf9097Mode` via its `Serialize`.
   - **C ABI (`MesenCore.dll`):** `GetConsoleState(BaseState&, ConsoleType)` fills `NesState`
     including `Cartridge` (`InteropDLL/DebugApiWrapper.cpp:181`; `NesConsole::GetConsoleState`,
     `Core/NES/NesConsole.cpp:410`).
   - **Lua:** partially — `emu.getState()` returns `mapper.bf9097Mode` and
     `mapper.chrMemoryOffset0..63` (64-entry array is within the Serializer's ≤64 map limit) but
     **not** `_prgMemoryOffset` (256-entry array is skipped in `SerializeFormat::Map`;
     `Utilities/Serializer.h:395-410`) and not `_mirroringType` (enum values are not emitted by
     `WriteMapFormat`). `emu.convertAddress()` exposes the mapping externally (next answer).
   - **GUI:** memory viewer / memory mappings display uses the same debugger APIs; mapper-specific
     state is visible only if the mapper implements `GetMapperStateEntries()` (BF909x does not).
   [Source-verified] + [Experimental]

7. **Can it expose the currently mapped physical PRG bank for a given CPU address?**
   Yes, indirectly and reliably:
   - **Lua/External:** `emu.convertAddress(cpuAddr, emu.memType.nesMemory)` returns a table
     `{address, memType}` where `memType == emu.memType.nesPrgRom (47)` and `address` is the
     **byte offset in physical PRG ROM** for CPU addresses `$8000-$FFFF`
     (`Core/NES/BaseMapper.cpp:1030-1056` via `NesConsole::GetAbsoluteAddress`). The physical bank is
     `address // 0x4000` (16 KiB banks).
     Experimental: frame 1 `0x8000 → 0x10000` (bank 4), `0xC000 → 0x3C000` (bank 15), `0xFFFA → 0x3FFFA`;
     frame 30 `0x8000 → 0x30000` (bank 12); frame 40 `0xC000 → 0x3C000` (bank 15). Also
     `convertAddress(0x93A2, nesMemory)` at driver entry returned `0x213A2` → bank 8. [Experimental]
     In the C ABI the same mapping is `GetAbsoluteAddress(AddressInfo)`.
   - **Internally:** `_prgMemoryOffset[(addr >> 8)] / _prgPageSize`, or `CartridgeState.PrgMemoryOffset`.
   - **Write-timing caveat:** CPU `Write` callbacks fire *before* the mapper register is updated
     (`NesMemoryManager::Write` calls `_emu->ProcessMemoryWrite` then `WriteRam`); calling
     `convertAddress(0x8000)` inside a write callback returns the *previous* bank. This was
     observed experimentally (first `$FFF0←$04` write at PC `$EE39` reported bank 0; the next write
     at `$EE3F` reported bank 4). Query at frame end, on the next instruction, or derive the new
     bank from the written value. [Source-verified] + [Experimental]

### 2.6 Mapper/bank state surfaces summary

| Surface | PRG page offsets | Mirroring | `_bf9097Mode` | CHR mapping |
|---|---|---|---|---|
| `BaseMapper::GetState()` / `CartridgeState` (C++) | full 256 entries | yes | no (mapper-specific) | 64 entries |
| `GetConsoleState` (MesenCore.dll C ABI) | full | yes | no | full |
| Lua `emu.getState()` | **no** (array > 64 skipped in Map format) | **no** (enum not emitted) | **yes** (`mapper.bf9097Mode`) | `mapper.chrMemoryOffset0..63` |
| Lua `emu.convertAddress(addr, memType)` | per address (`nesPrgRom` offset) | via `$2000-$2C00` → `nesNametableRam` offsets | no | via `$0000-$1FFF` → `nesChrRam` offsets |
| Lua `getCdlData` / `getAccessCounters` | physical PRG offsets (absolute memory type) | no | no | CHR ROM only (CDL); CHR RAM no CDL |
| GUI Memory Viewer / Mappings | via `GetState`/mapping API | via PPU mappings | only custom entries | via mappings |

[Source-verified] + [Experimental]

---

## 3. Experimental confirmation summary (isolated run)

All experiments ran only under `C:\Leonov\mesence-recon\` with a byte-identical ROM copy, a
portable `settings.json` (`{}`) next to `Mesen.exe`, and `--doNotSaveSettings`. The original ROM
SHA-256 was verified unchanged (`6bc07e1f…4aa05`). MesenCE automatically created
`dist/mesen-nightly/Debugger/NES/dizzy.nes.cdl` (CDLv2, 262,153 bytes) during the debugger
sessions; that file is inside the isolated directory only. Detailed capability tests are in
`MESENCE_DEBUGGER_AND_APIS.md`; cross-emulator comparisons are in `ROM_INSPECTOR_COMPARISON.md`.

| Probe (`C:\Leonov\mesence-recon\scripts\`) | Purpose | Result |
|---|---|---|
| `probe1.lua` | ROM info, `getState()` key inventory, memory sizes, `convertAddress`, CDL getter | Headless run succeeded; full state key dump captured; CDL active; see Doc 2 §5 |
| `probe2.lua` | Mirroring via PPU address conversion, CHR-RAM read, CPU/PPU memory callbacks (first attempt had `cpuType`/`memoryType` arguments swapped — documented in Doc 2) | Mirroring vertical confirmed; callback argument order corrected from source |
| `probe3.lua` | 600-frame capture with corrected callbacks, bank transitions, CHR/NT nonzero counts, access counters | 259 sound-driver frames starting at frame 340; bank transitions logged |
| `probe4.lua` | 1205 frames; input attempted in `endFrame` | Input did not stick (cleared by next `UpdateInputState`) — documented limitation |
| `probe5.lua` | 1205 frames with input injected from `inputPolled` event callback; PPU/APU/bank hooks; snapshots at 240/600/960/1200 | Full timeline reproduced; PPU write stream captured (CHR 31,648 / NT 17,665 / palette 19,819 writes); snapshots compare byte-identically to FCEUX for CHR-RAM and nametables at 600/960/1200 |
