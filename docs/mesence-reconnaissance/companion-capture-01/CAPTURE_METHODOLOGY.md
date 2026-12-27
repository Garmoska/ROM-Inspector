# Companion Capture 01 — Capture Methodology

Scope: an isolated, reproducible MesenCE runtime capture of *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)* using only the standalone `Mesen.exe` and its public Lua scripting API. No `MesenCore.dll` linkage, C ABI use, or MesenCE source adaptation was used. No ROM Inspector source, existing FCEUX capture/output, Ghidra project, Phase 4/5 deliverable, original ROM, or existing MesenCE probe/output was modified.

Evidence labels used in this document set:

- **OBSERVED-RUNTIME** — directly recorded by the new capture/calibration (raw records referenced).
- **SOURCE-VERIFIED** — verified in the MesenCE source at commit `d4fd23ec48806984f741be6bc186a648815c8ca2`.
- **CALIBRATED** — verified by the purpose-built calibration run.
- **CROSS-EMULATOR** — agreement/difference measured against existing FCEUX artifacts.
- **INFERRED** / **UNRESOLVED** — interpretation or open question.

---

## 1. Build, ROM and integrity identity

| Item | Value |
|---|---|
| MesenCE source commit | `d4fd23ec48806984f741be6bc186a648815c8ca2` (verified by `git rev-parse HEAD` in `C:\Leonov\mesence-recon\repo`) |
| Mesen.exe ProductVersion | `2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2`, FileVersion `2.2.1`, FileDescription `Mesen`, OriginalFilename `Mesen.dll` |
| Original `dist\mesen-nightly\Mesen.exe` SHA-256 | `ad982b4613e8847bff695d4c71b236a46fa46da1f09b3daaf0b20d7ecf2645ec` |
| Original `dist\mesen-nightly\MesenCore.dll` SHA-256 | `e231c3f7ab496aeda4238780f189441d6d246ceb8263aae258ef06c467b98757` |
| Downloaded `dist\download\mesen-windows-aot.zip` SHA-256 | `2c966ff56de6ac6c70399d41d652d783fd23dc217dcee9bab8da262c419a7bc9` (contains `Mesen.exe` only; byte-identical to dist copy) |
| Experimental runtime copy | `experiments\companion-capture-01\emulator-runtime\` — byte-identical copy of `dist\mesen-nightly` files except the pre-existing `Debugger\` folder was not copied. `Mesen.exe` SHA-256 above; `MesenCore.dll` SHA-256 above; `settings.json` is `{}` (3 bytes). |
| ROM used | `C:\Leonov\mesence-recon\run\rom\dizzy.nes`, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` — matches `input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` exactly |
| ROM header (MesenCE stdout) | iNES NES 2.0, Mapper 71 Sub 0, 256 KiB PRG, 0 KiB CHR ROM, 8 KiB CHR RAM, vertical mirroring, no battery; File CRC32 `0x1A93CBFC`, PRG CRC32 `0xF732C8FD`; 2 NES controllers connected; uninitialized-read log messages `$00FF,$0016,$07FE,$07FF` |

### Isolation and preservation

- All new scripts, logs, calibration, runs and analysis live under `C:\Leonov\mesence-recon\experiments\companion-capture-01\`.
- New repository files live only under `docs\mesence-reconnaissance\companion-capture-01\`.
- Why an experimental runtime copy: `Mesen.exe --testRunner` creates/updates `<home>\Debugger\NES\dizzy.nes.cdl` on exit. Its home folder is the executable's directory when `settings.json` exists there (`UI\Config\ConfigManager.cs`; `UI\Program.cs`). Running the original binary directly would have overwritten the pre-existing `dist\mesen-nightly\Debugger\NES\dizzy.nes.cdl`. The experiment therefore ran a byte-identical copy in `experiments\companion-capture-01\emulator-runtime\` with its own `Debugger\` directory. The original CDL remained at SHA-256 `484e43561875c92c68f850053fab39364662cccb8cb5341a75785e60f8514eb9`, mtime `2026-12-25 11:39:43`, before and after the experiment.
- Original `run\rom\dizzy.nes`, `run\out\*` prior outputs and probes were only read/compared; hashes unchanged (e.g. `ram_mesen_0960.bin` `eabc47f5…`, `Mesen.exe` `ad982b46…`).
- No savestate was loaded at startup; each run launched a fresh emulator process with fresh emulated RAM.

---

## 2. Runs and command lines

Main capture (run A and run B): identical script content and input configuration, differing only in `RUN_ID`/output directory wrappers (`scripts\run-a.lua`, `scripts\run-b.lua`), both loading the byte-identical `scripts\capture_main.lua`.

```text
emulator-runtime\Mesen.exe --testRunner --timeout=300 --doNotSaveSettings --enableStdout ^
  --debug.scriptWindow.allowIoOsAccess=true scripts\run-a.lua ^
  C:\Leonov\mesence-recon\run\rom\dizzy.nes
```

The same command was used for run B (`scripts\run-b.lua`), a third independent main run for clean CDL (`scripts\run-cdl-main.lua`), a minimal control `scripts\baseline.lua`, the mid-development calibration `scripts\calibration.lua`, and SFX scenarios `scripts\sfx_p1-sweep.lua` / `scripts\sfx_p2-sweep-interact.lua`.

`--debug.scriptWindow.allowIoOsAccess=true` is required because the capture scripts use Lua `io.open` to write NDJSON/binary artifacts. With the default setting, MesenCE omits the Lua `io`, `os` and `package` libraries (`Core\Debugger\ScriptingContext.cpp` `LuaOpenLibs`, `LoadScript`; `Core\Shared\SettingTypes.h` `ScriptAllowIoOsAccess=false`). Without the flag the capture scripts fail at first output open. No network access was enabled. `--testRunner` is a batch CI mechanism, not an IPC contract: scripts run synchronously with the emulation thread, use `MaximumSpeed`, and terminate via `emu.stop(0)`; the host enforces `--timeout` seconds wall time (`UI\Utilities\TestRunner.cs`). `--enableStdout` captures the emulator log (ROM header, uninitialized reads); `--doNotSaveSettings` is redundant with TestRunner's `DisableSaveSettings` but explicit.

---

## 3. Timeline, frame numbering and input sequence

Main capture length: **1205 frames** = the 1200-frame main timeline plus a 5-frame tail (frames 1201–1205). Frame 0 does not exist in the recorded artifacts; labels start at 1.

Input sequence (NES controller port 0, applied through `emu.setInput` in the `inputPolled` event callback), identical to the previous FCEUX and MesenCE experiments:

| Frames | Buttons |
|---|---|
| 620–623 | `start` |
| 820–823 | `start` |
| 920–923 | `start` |
| 1000–1003 | `start` |
| 1060–1140 | `right` |
| all other frames | none |

`inputPolled` fires at PPU scanline 241 (`NesConfig.InputScanline` default 241; calibration: frame 1 `EndFrame` at CPU cycle 27278, scanline 240 cycle 0; `InputPolled` at cycle 27392 ≈ scanline 241 with `getState().frameCount == 2`). The capture frame counter is initialized to 1 and incremented at the end of the `endFrame` callback. Consequently:

- At `endFrame` callback for frame N, the counter equals N and `getState().frameCount` equals N; snapshots at N are taken there (scanline 240 cycle 0, before the vblank NMI).
- Events between `endFrame(N-1)` and `endFrame(N)` are labelled N. This includes the NMI/sound-driver work performed in the vblank that immediately follows `endFrame(N-1)`, and matches `getState().frameCount` at those callbacks.
- `InputPolled` for frame N is dispatched after `endFrame(N-1)` and applies `buttonsFor(N)`.

The previous MesenCE `probe5.lua` used an internal counter incremented at `endFrame` and described events during the first frame as frame 0. Therefore the new event labels are **one greater** than the previous probe labels for events between frame boundaries (e.g. previous `$93A2` firstFrame `340` = new label `341`; previous `$B500` `19` = new `20`; previous `$EF2B`/`$C500`/`$C6AC`/`$80E7` `619/844/847/858` = new `620/845/848/859`). Snapshot labels agree because both probe5 and this capture sample at `endFrame` with the same counter value.

Calibration (`calib\calibration.txt`) confirmed:

```text
ENDFRAME our=1 frameCount=1 cpu.cycleCount=27278 ppu.scanline=240 ppu.cycle=0
INPUTPOLLED our=2 cpu.pc=EE63 cpu.cycleCount=27392
STARTFRAME our=2 frameCount=2 cpu.cycleCount=29665 ppu.scanline=-1 ppu.cycle=0
ENDFRAME our=2 frameCount=2 cpu.cycleCount=57059 ppu.scanline=240 ppu.cycle=0
```

Input timing validation: snapshots at 240/600/960/1200 are byte-identical to the previous MesenCE `run\out\*_mesen_*.bin` snapshots (RAM, CHR-RAM, PPU nametable view, palette), and match FCEUX exactly for CHR/nametable/palette at 600/960/1200 (see `CROSS_EMULATOR_COMPARISON.md`). A third independent main run (`scripts\run-cdl-main.lua`) reproduced every raw stream byte-for-byte.

---

## 4. Callback semantics (source-verified + calibrated)

Public Lua API signatures were verified against the installed source commit (`Core\Debugger\LuaApi.cpp`, `Core\Debugger\ScriptingContext.cpp`, `Core\NES\NesMemoryManager.cpp`, `Core\NES\NesPpu.cpp`, `Core\NES\BaseMapper.cpp`):

- `addMemoryCallback(callback, callbackType, startAddr, endAddr, cpuType, memType)` — Lua arguments are consumed from the top of the stack; the effective order is `(callback, type, start, end, cpuType, memType)`. Callback receives `(address, value)`. `addEventCallback(callback, eventType)`.
- `convertAddress(address, memType, cpuType)` returns `{address=..., memType=...}` in physical space (`nesMemory` → PRG/ROM offset; `nesPpuMemory` → physical CHR-RAM/NT/palette offset). `getState()` serializes the whole console; `getCpuState()` serializes only CPU state; `emu.read(address, memType)` needs `nesDebug`/`nesPpuDebug` (`0x100` bit) to suppress side effects on relative memories.

### Mutation ordering

- **CPU write callbacks are pre-write.** `NesMemoryManager::Write` calls `Emu::ProcessMemoryWrite` (script callbacks) before dispatching `_ramWriteHandlers[addr]->WriteRam` (`Core\NES\NesMemoryManager.cpp:125-129`). The callback's `value` is the value about to be written; returning nothing leaves it unchanged.
- **PPU-bus write callbacks are pre-write.** Palette writes: `NesPpu.cpp:1602-1605` calls `ProcessPpuWrite` before `WritePaletteRam`. CHR/nametable writes: `BaseMapper.cpp:997-1000` calls `ProcessPpuWrite` before `MapperWriteVram`/`InternalWriteVram`. During rendering `NesPpu.cpp:1607-1612` passes the substituted LSB value; all captured writes occurred under blanking or were still logged with the value actually written.
- **Calibrated pre-write proof:** reading PPU memory inside the write callback returned the old value: `PPUBUS f=20 c=585295 pc=FB44 ppu=0012 val=07 old_read=00 region=chr` (`calib\calibration.txt`). The callback saw the pre-mutation byte `00`, not the new `07`.
- **Palette write callback address** is the raw PPU bus address (`_ppuBusAddress`); classification masks `addr & 0x3FFF`; palette entries use `addr & 0x1F`. **CHR/NT callback address** is the 14-bit PPU address (mapper/palette mirroring was handled downstream by the emulator).
- **Mapper write callback is pre-write** (`ProcessMemoryWrite` before `BaseMapper::WriteRam` → `WriteRegister`). The logged `b0` is `convertAddress(0x8000, nesMemory)` taken inside the callback and therefore reflects the bank *before* the write. Post-write banks were resolved from the next write's `b0` or the per-frame end sample (`per_frame_state.ndjson` `b8`), not assumed.

### PC and timing semantics

- **Exec callback:** `pc` equals the hooked instruction address (state before the instruction executes); registers (`ra`=A, `x`, `y`, `s`) are pre-instruction. Example: `EXEC f=1 c=7 hookaddr=EE20 cpu.pc=EE20 op=78`.
- **CPU write callback PC is the address of the next instruction** (operand fetch has advanced PC). Calibration: `STA $2007` at `$FB40` produced CPU-write PC `$FB43`; the `$FB52` `STA $2007` produced `$FB55`, matching static disassembly. Calibration also showed `STA $FFF0` at `$EE36-$EE38` producing callback PC `$EE39`, the same `pc_sampled` convention used by FCEUX (`$EE39`). Therefore CPU-write PCs in the raw streams are *return PCs*; static store addresses are obtained by decoding the 3-byte instruction immediately before them (used throughout the analyses; e.g. `$DAB8` = STA `$2007` at `$DAB5`).
- **PPU-bus write callback PC is mid-fetch of the following instruction** (about 1 CPU cycle after the CPU write callback). Calibration: CPU `$2007` write at cycle `584378`, PC `$FB43`, value `00`; PPU callback at cycle `584379`, PC `$FB44`, value `00`. Across the entire capture all 69,132 CPU `$2007` writes pair 1:1 in order with all 69,132 PPU-bus writes: **0 value mismatches, and the CPU-cycle delta is exactly +1 for all 69,132 pairs** (`data/derived/ppu_basics.json`). Three pairs cross the `EndFrame` label boundary (CPU write late in frame N, PPU bus write in frame N+1). Therefore PPU-bus write attribution uses the ordered CPU `$2007` write stream to recover the exact CPU instruction address; the PPU callback PC is retained raw.
- **Event callbacks:** `endFrame` fires at PPU scanline 240 cycle 0 (`NesPpu::SendFrame` before `_frameCount++`); `startFrame` at scanline wrap; `inputPolled` at scanline 241. `nmi` event count was 1120; `D427` exec count was 1120 (first frame 37), while `D4E9`/`D50B`/`$93A2` dispatch ran on 864 frames (341–1205, missing frame 342 and no dispatch before 341).
- **API cost measured in-script (2000 calls, `calib\calibration.txt`):** `getCpuState` 0.0010 s (~0.5 µs/call), `getCpuState` includes `cycleCount`; `getCpuCycleCount` and `emu.read` below clock resolution; `getState` 0.0820 s (~41 µs/call); `convertAddress` below clock resolution. Hot callbacks therefore used `getCpuState()` (not `getState()`); `getState()` was called only once per frame in `endFrame` and at snapshots/special state records.

---

## 5. Capture configuration and output schema

All streams are under `experiments\companion-capture-01\runs\run-a\` (run B identical) and copied to `data\main\`.

| Output | Content | Count (run A) | Completeness |
|---|---|---|---|
| `ppu_bus_writes.ndjson` | every `nesPpuMemory` write `$0000-$3FFF`: `f,c,pc,a,v` | 69,132 (CHR 31,648; NT 17,665; palette 19,819) | complete, untruncated |
| `cpu_ppu_reg_writes.ndjson` | CPU writes `$2000-$2003,$2005-$2007`: `f,c,pc,a,v` | 113,478 (`$2007` 69,132; `$2006` 22,478; `$2001` 14,332; `$2000` 3,354; `$2005` 3,140; `$2003` 1,042) | complete except intentionally excluded `$2004` OAMDATA writes (256 per OAM DMA, ~1,042 DMAs) |
| `apu_writes.ndjson` | CPU writes `$4000-$4017`: `f,c,pc,a,v` | 10,314 | complete, untruncated |
| `mapper_writes.ndjson` | CPU writes `$8000-$FFFF`: `f,c,pc,a,v,b0` | 11,744 | complete, untruncated; all writes observed in `$C00A-$FFF1` |
| `state_writes.ndjson` | CPU RAM writes `$0300-$03FF` + watched zero page `$0D,$0E,$13,$14,$37,$3C,$8D,$8E,$8F,$EB`: `f,c,pc,a,v` | 203,235 | complete, untruncated (experiment dir; not copied to docs data due to size; hash in manifest) |
| `ppu_queue_flushes.ndjson` | every execution of fixed `$DA92`: `f,c,p,b,a,x,y,s,ra,ret,len,q` where `ret` is stack return address +1 and `q` is the queue bytes `$0100..$0100+len-1` | 851 | complete; `$DA92` is also entered via tail `JMP $D353` so `ret` is the caller of `$D336` in that path |
| `exec_events.ndjson` | exec hit for every hook listed below: `k,f,c,p,b,a,x,y,s,ra,op` | 11,698 | complete for non-aggregated hooks |
| `exec_highfreq.ndjson` | per-frame aggregate for `$80E7` and `$8001` (split by physical bank): `k,f,b,hits,fc,fa,fx,fy,fs` | 705,577 `$80E7` hits / 347 frames; 229,313 `$8001` hits (229,312 bank 8 + 1 bank 0) | intentionally aggregated, not dropped |
| `per_frame_state.ndjson` | per frame: `f,fc` (`getState().frameCount`), `cc` (CPU cycle count), `b8` bank at `$8000`, `bC` bank at `$C000`, `pc`, `sel` hex of 122 selected addresses (address list in `run_meta.json`) | 1,205 | complete |
| `ram_per_frame.bin` | complete 2,048-byte CPU RAM snapshot at every `endFrame`, 2048 B/frame sequentially | 1,205 × 2,048 B | complete |
| `snapshots/` | at frames 240, 600, 960, 1200, 1205: `ram_*.bin` (2,048 B via `nesInternalRam`), `chr_*.bin` (8,192 B `nesChrRam`), `ntppu_*.bin` (4,096 B `nesPpuDebug` `$2000-$2FFF`), `ntphys_*.bin` (2,048 B `nesNametableRam`), `pal_*.bin` (32 B `nesPaletteRam`), `oam_*.bin` (256 B `nesSpriteRam`), `state_*.json` (all non-table `apu.*`, `cpu.*`, `ppu.*`, `mapper.*` + `frameCount/masterClock/consoleType/region/fps/clockRate`) | 5 sets | complete |
| `run_meta.json` | counts, hooks, input windows, selected-address list, truncation flags | — | — |

Exec hooks (all record every hit unless noted):

- Fixed bank (`$C000-$FFFF`, physical bank 15): `EF14, EF2B, EFF0, D427, D4E9, D50B, FF97, F209, F98D, C19F, C1E3, C500, C6AC, C6C2, C88D, C937, C9C4, C713, C042, DF1E, DE1C, DEBF, DEA2, FA45, FA94, F9EE, D98B, DA5A, DA92, F883, F8E6, D3BD, D3E5, DD39, DD3E, DD49, D336, D3F4, D37C, D413`.
- Switchable window (`$8000-$BFFF`, physical bank resolved via `convertAddress` at each hit): `B500, 92AA, 904D, 90F9, 93A2, 988F, 993E, 9962, 97FD, 975B, 8650, 868F, 9365, 93CA, 942F, BDD6, 8444, 882D, 888D, 8920, 83E9`.
- Aggregated only (intentionally filtered, not a cap/truncation): `$80E7` (bank-8 renderer spin loop, 705,577 hits) and `$8001` (bank-8 curtain wait loop + one bank-0 call, 229,313 hits). Each still records per-frame hit counts and the first-hit CPU cycle/registers/ bank; `$8001` is split by resolved physical bank so the single bank-0 call at frame 821 is separated from bank-8 hits (last bank-8 hit frame 821).
- Not logged by design: `$2004` OAMDATA writes (OAM DMA), PPU register reads, OAM memory writes via `nesSpriteRam`, and CPU read callbacks. OAM/PPU/RAM state is captured in snapshots/per-frame RAM. The PPU-bus write callback registered on `nesPpuMemory` does not include OAM (`$2004` uses `MemoryType::NesSpriteRam`).

### Known limitations

1. The PPU/CPU streams carry CPU cycle count (`cpu.cycleCount`), not PPU dot/scanline; scanline/cycle is recorded only in snapshots and calibration. CPU cycle count is sufficient to order events and establish exact callback deltas (+1 cycle CPU→PPU), but a per-event `ppu.scanline/cycle` was not serialized (calling `getState()` per event was rejected: ~41 µs/call vs ~0.5 µs for `getCpuState()`).
2. CPU write PCs are next-instruction PCs; static store instruction addresses were recovered by disassembly, not guessed directly from the callback. PPU-bus callback PCs are mid-fetch and were not used alone for attribution.
3. `endFrame` snapshots occur at scanline 240 cycle 0, before the vblank NMI. FCEUX snapshots are taken after a Lua `frameadvance()` return and can bracket a different NMI boundary; this is the direct cause of the `$0333` snapshot difference analyzed in `APU_WRITE_ANALYSIS.md`.
4. Exec hooks observe CPU addresses, not physical banks. Every switchable-window hook resolves `convertAddress(addr, nesMemory)` in the callback and records `b`; offline analyses count only the expected physical bank where applicable (e.g. `$975B` bank 8). Collisions in other banks are not silently counted as bank-8 hits.
5. `$80E7`/`$8001` are aggregated per frame: exact ordering of individual spin iterations is not retained (only per-frame count and first-hit cycle/registers/bank). They are not truncated and not dropped.
6. The SFX experiment is a separate input scenario; see `SFX_REACHABILITY.md`. Main capture only covers the fixed 1200-frame input script.
7. Both emulators agreeing does not prove hardware correctness; this evidence is runtime behaviour in MesenCE (and cross-emulator consistency), not hardware verification.

---

## 6. Performance, watchdog and determinism measurements

- Emulator `ScriptTimeout` default is 1 second per callback (`Core\Shared\SettingTypes.h:938`); the watchdog is reset at each callback entry. All captures completed with no Lua errors, no timeout messages and exit code 0 (`logs\*_stdout.log`; only the 20 standard ROM/CPU-uninitialized lines).
- Buffers: callbacks format one compact line into an in-memory Lua table; `endFrame` writes/clears all buffers once per frame (`table.concat`). No file I/O inside memory callbacks except snapshots at checkpoint frames (240/600/960/1200/1205) and queue-flush reads at `$DA92` entry.
- Wall-clock (`time` around the process): full capture run A 3.344 s / run B 3.342 s (earlier run 3.364/3.359 s); minimal control script with identical input/frame count and no memory callbacks: **1.774 s** (`runs\baseline\baseline.txt`: `frames=1205 cpu.clock=1.6540`). Script-reported CPU clock: full capture 3.16 s vs control 1.65 s. Instrumentation overhead ≈ **+1.6 s (≈1.9× wall)** for 69k PPU + 113k CPU-reg + 10k APU + 12k mapper + 203k RAM-write + 11.7k exec + ~935k aggregated spin-loop callbacks; no watchdog hit and no dropped/truncated events.
- Determinism: run A and run B produced **byte-identical** `ppu_bus_writes`, `cpu_ppu_reg_writes`, `apu_writes`, `mapper_writes`, `state_writes`, `ppu_queue_flushes`, `exec_events`, `exec_highfreq`, `per_frame_state`, `ram_per_frame.bin`, and all 35 snapshot files. A third independent main run (`analysis\cdl_main_session_out\`) reproduced the same raw streams byte-identically and produced a clean main-session-only CDL (`analysis\cdl_main_only.cdl`, SHA-256 `5d85d1dca7b1a6ff4e0ee20eab9475fc044fceac8d5a61e47760a79b2b0f6a1c`). After the separate SFX experiments, the experiment runtime's CDL accumulated those paths (`analysis\cdl_cumulative_main_plus_sfx.cdl`, SHA-256 `27b959a75ee7d0f20eab49bdcb91d5d4071889836e20fecb6f7fc046afb1dc25`). Reproducibility details and hashes are in `data/derived/reproducibility.json` and `capture_manifest.json`.

---

## 7. Reproducing the capture

From `C:\Leonov\mesence-recon\experiments\companion-capture-01\`:

```powershell
.\emulator-runtime\Mesen.exe --testRunner --timeout=300 --doNotSaveSettings --enableStdout `
  --debug.scriptWindow.allowIoOsAccess=true scripts\run-a.lua `
  C:\Leonov\mesence-recon\run\rom\dizzy.nes
# run B: same command with scripts\run-b.lua
```

Outputs are written to `runs\run-a\` and `runs\run-b\`. Offline analysis is reproducible with `python scripts\analyze_evidence.py` (reads only the experiment directory and read-only FCEUX artifacts; writes `analysis\*`). Calibration: `scripts\calibration.lua` → `calib\calibration.txt`. SFX scenarios: `scripts\sfx_p1-sweep.lua` and `scripts\sfx_p2-sweep-interact.lua`.
