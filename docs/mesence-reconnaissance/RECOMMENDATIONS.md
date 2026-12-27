# MesenCE for ROM Inspector — Licensing, Recommendations and Next Steps

Evidence labels: **[Source-verified]**, **[Docs]**, **[Experimental]**, **[Measured]**,
**[Inferred]**. Research-only output: no ROM Inspector source, analysis runs, Phase 4/5 artifacts,
ROM, Ghidra or FCEUX configuration was modified. All MesenCE work was performed in
`C:\Leonov\mesence-recon\` with a byte-identical ROM copy.

---

## 1. Licensing and integration constraints (GPL-3.0)

MesenCE is licensed under **GNU GPL v3** (`LICENSE`, `README.md`). ROM Inspector currently has no
LICENSE file (`pyproject.toml`, repository root) and is an internal proof of concept. The notes
below are technical/practical observations, not a legal opinion.

| Scenario | What GPL-3.0 generally implies | Practical risk / action |
|---|---|---|
| **Running MesenCE as a separate executable** (GUI or `Mesen.exe --testRunner`, including from a Python launcher via `subprocess`) | The emulator remains a separate program; GPL obligations attach to distributing MesenCE itself. If the MesenCE binary (or an archive containing it) is redistributed with ROM Inspector, its GPL-3.0 license text and corresponding-source offer must accompany it. Internal use / merely invoking it on a local machine does not trigger source-disclosure obligations. | Low technical risk. Do not bundle `Mesen.exe` into the project repository or a shipped package without a licensing review and GPL compliance (license + source availability). Record version and download hash. |
| **Automating via Lua / `--testRunner`** (independent scripts we write, calling the public `emu` API) | Scripts are separate files loaded at runtime through a documented public interface. FSF has historically taken the position that scripts loaded into a GPL interpreter can raise derivative-work questions, while the common industry view treats original scripts using a public scripting API as separate works. No definitive legal opinion exists. | Low-to-moderate risk if scripts are original, communicate only through the public API, and are not shipped inside the MesenCE distribution. Flag for licensing review if scripts are distributed together with a MesenCE binary/package or are derived from MesenCE's bundled example scripts. |
| **Reading MesenCE source as a reference implementation** | Reading and studying source is permitted. Copyright protects expression (code, comments, non-trivial structures), not ideas, interfaces or hardware behaviour. Our documents paraphrase behaviour and cite paths/lines; they do not copy implementation code. | Low risk. Keep provenance notes (these four documents) and avoid copying code/comment blocks into ROM Inspector. Any independent reimplementation of behaviour should be based on hardware documentation and observed behaviour, not copied source. |
| **Copying or adapting MesenCE source into ROM Inspector** | Creates a derivative of GPL-3.0 code; the combined work must be distributed under GPL-3.0-compatible terms, with source code and notices provided to recipients. This conflicts with keeping ROM Inspector proprietary/closed and with any project whose license is not GPL-compatible. | **Flag for licensing review before any copying/adaptation.** Not needed for the recommendations below. Also note structs/headers from `Core/Debugger/*.h` (e.g. `BaseState`, `CartridgeState`) are GPL-licensed expression if copied. |
| **Linking ROM Inspector directly against MesenCE libraries** (`MesenCore.dll` via `ctypes`, static/dynamic linking, or embedding the core) | If distributed, linking a GPL-3.0 library into a program is widely treated as forming a combined work subject to GPL-3.0 (the dynamic-linking boundary is legally debated). Internal-only use is less constrained than redistribution, but relying on `MesenCore.dll` also couples to its ABI and init sequence. | **Flag for licensing review** before any distribution or productisation. For research-only experiments, prefer the separate-process route. |
| **Shipping/patching a MesenCE fork** | Any modifications to MesenCE itself must be released under GPL-3.0 when distributed. | Out of scope; not recommended (maintenance + licensing). |

No definitive legal opinion is given; cases involving redistribution, bundling, or linking require
review by counsel.

---

## 2. Prioritized recommendations

### A. Use without integration (highest priority, lowest cost)

Use MesenCE as a separate analysis/validation tool, unchanged.

Features to use directly:

- **Desktop debugger (GUI):** Tilemap/Tile/Sprite/Palette viewers, APU tab in Register Viewer,
  Trace Logger window (register/disassembly/PPU timing rows, custom format/condition), Event
  Viewer (NMI/IRQ/sprite-0/DMA/register/bg-colour), Memory Viewer with CDL colouring, Call Stack
  and Profiler, breakpoints, cycle/scanline/frame stepping and Step Back, label/comment import.
- **Headless one-off batches:** `Mesen.exe --testRunner ... script.lua rom.nes` for quick
  external captures/validation without writing any adapter (as in our probes).
- **Independent validation of our artifacts:** run the same input timeline and compare snapshots
  against FCEUX artifacts (already done in `probe5`: CHR-RAM/NT/palette byte-identical at frames
  600/960/1200; key RAM fields identical; CDL superset with 0 contradictions).

| Field | Assessment |
|---|---|
| Expected benefit | High. Immediate access to PPU/APU/mapper/event views and a second emulator for validating Phase 4/5 claims; zero changes to ROM Inspector. |
| Implementation complexity | Very low (download + isolated portable folder + existing ROM copy; Lua examples in `C:\Leonov\mesence-recon\scripts`). |
| Dependencies | A pinned MesenCE build (release tag 2.2.1 or fixed nightly zip hash), a portable `settings.json`, a ROM copy in an isolated directory, and for Lua file output the `--debug.scriptWindow.allowIoOsAccess=true` switch. |
| Risks and limitations | GUI is human-driven (not automated); nightly artifact is not a stable release; Lua/testRunner is CI-oriented; GPL applies if redistributed; mapper-71 `$8000-$BFFF`/CIC semantics differ from our profile/not modelled (unexercised on Dizzy). |
| Validatable on Dizzy ROM | **Yes — already validated experimentally** (header parse, timeline, snapshots, CDL, PPU/APU state, callbacks). |

### B. External instrumentation backend (recommended as second runtime reference)

Treat MesenCE as an optional, external runtime instrumentation backend driven by our own Lua
script via the headless test runner, producing offline artifacts. It complements — not replaces —
FCEUX. This is the direct extension of what `probe5.lua` demonstrated.

Features to access through Lua/files:

- Full PPU-bus write stream (`addMemoryCallback(..., write, ..., nesPpuMemory)`) split into
  CHR-RAM (`$0000-$1FFF`), nametable/attribute (`$2000-$2FFF`), palette (`$3F00-$3FFF`), with frame,
  CPU PC and value.
- Full APU register write stream (`$4000-$4017`) plus `getState()` APU channel snapshots at
  selected frames or on events.
- Mapper register writes (`$C000-$FFFF`, and `$8000-$BFFF` monitor) with PC, plus
  `convertAddress(0x8000, nesMemory)` verification; physical bank transitions.
- Sparse/range execution hooks on named addresses (`$EF2B`, `$92AA`, `$C500`, `$C6AC`, `$80E7`,
  `$D50B`, `$93A2`, `$FA45`, `$DE1C`, `$DEBF`, `$FA94`, `$F98D`, `$988F`, `$993E`, `$97FD`, …).
- Arbitrary-time snapshots of RAM (`nesInternalRam`), CHR-RAM (`nesChrRam`), nametable RAM
  (`nesNametableRam`), PPU view (`nesPpuDebug $2000-$2FFF`), palette (`nesPaletteRam`).
- CDL export (`getCdlData(nesPrgRom)`) or autosaved CDLv2 file; access counters where useful.
- Input injection in `inputPolled` callbacks for scenario extension (same timeline as FCEUX plus
  optional extra gameplay inputs).

| Field | Assessment |
|---|---|
| Expected benefit | High for Phase 4/5: resolves open questions that need full-session I/O evidence — Phase 5 U02/I06 (writer of 6 HUD nametable cells / 5 sprite-palette entries), dynamic validation of CHR-RAM block writes and room column streaming, VRAM queue behaviour; Phase 4 §11 tempo discrepancy and runtime validation of APU channel-specific register meanings; extended scenario reachability for SFX/arpeggio/bend. Also provides an independent emulator check (byte-identical PPU snapshots, CDL superset). |
| Implementation complexity | Medium. A single Lua capture script (extension of `probe5.lua`, ~150–300 lines) plus Python subprocess launcher and offline parser; no ROM Inspector source changes needed for the experiment itself. Needs streaming writes (buffered chunks / multiple files) to respect the 1 s per-callback watchdog and I/O sandbox switch. |
| Dependencies | MesenCE build pinned in an isolated folder + `settings.json`; `--testRunner --timeout=N --doNotSaveSettings --debug.scriptWindow.allowIoOsAccess=true`; separate output directory; existing ROM Inspector analysis artifacts for comparison. |
| Risks and limitations | Callback volume/overhead (PPU writes ~59k events, CPU writes can be far higher on wide ranges — scope ranges carefully); no Lua trace-logger/breakpoint/callstack/profiler APIs (use sparse exec hooks or C ABI if later needed); write callbacks fire pre-mutation; input must be set in `inputPolled`; Lua `io` is disabled by default; `--testRunner` is not a stable public IPC contract (pin the build; no bidirectional live control); RAM power-on/stale-buffer and one-frame audio-tick differences vs FCEUX (do not treat as game bugs); GPL-3.0 separation (subprocess + original scripts). |
| Validatable on Dizzy ROM | **Yes.** `probe5.lua` already validated the mechanism and produced matching snapshots/timeline/PPU counts; only the complete write-stream export to files and its comparison remain to be executed. |

### C. Custom adapter (defer until B proves useful)

A small, optional, standard-library-only Python module that (1) generates the MesenCE Lua capture
script from a timeline spec, (2) launches `Mesen.exe --testRunner` in an isolated portable home
directory with explicit I/O switch, (3) converts its outputs into ROM Inspector concepts
(five-field `AddressRecord` using the existing `AddressTranslator`/`MapperProfile`, NDJSON event
files aligned with `bank_trace_events.ndjson` conventions, CDLv2 parser/join, snapshot
comparison report) — **without touching existing FCEUX outputs**.

| Field | Assessment |
|---|---|
| Expected benefit | Medium–high if MesenCE becomes a routine second reference: repeatable captures, canonical address/artifact alignment, automated cross-emulator diff reports; enables future Phase 4/5 checks without bespoke scripts. |
| Implementation complexity | Medium (new code + tests; must handle callback buffering, subprocess lifecycle, version pinning, portable config; probable new modules + CLI flag later). **Do not implement in this research task.** |
| Dependencies | Python stdlib only (consistent with `cdl.py`); external MesenCE executable; pinned build hash; existing `address_model.py`, `mapper_profile.py`, `cdl.py` formats; optional label export from Ghidra to `.mlb` (not required). |
| Risks and limitations | Adds maintenance and an external-tool version dependency; nightly format/API churn; must keep FCEUX pipeline unchanged for reproducibility; GPL boundary: adapter code calls the executable/reads files (keep original, don't copy MesenCE code; get licensing review if shipping a MesenCE binary or linking `MesenCore.dll`); does not add game semantics. |
| Validatable on Dizzy ROM | **Yes.** Feasibility demonstrated by probes 1–5; an adapter would be validated by reproducing the `probe5` outputs and the comparison metrics in `ROM_INSPECTOR_COMPARISON.md` §4 deterministically. |

### D. Do not pursue

| Item | Why not |
|---|---|
| Replacing the FCEUX tracer/CDL stage outright with MesenCE | Would invalidate the existing Phase 4/5 evidence chain and `--cdl` artifacts; MesenCE Lua is a different dialect; no Lua trace logger/breakpoints; testRunner is a CI utility; mapper-71 `$8000-$BFFF` semantics differ (unexercised) and CIC latch unmodelled in both. Keep both emulators for independence. |
| Porting/reimplementing ROM Inspector's static resolver, five-field address model, provenance, Ghidra overlay pipeline inside MesenCE, or copying MesenCE code into ROM Inspector | Duplicates existing working functionality; MesenCE has no static cross-bank dataflow, no decompiler and no provenance; copying would import GPL-3.0 obligations. |
| Linking `MesenCore.dll` (C ABI) into ROM Inspector as the runtime backend now | Requires ctypes struct mirroring, UI-like init order, platform-specific DLL extraction, and triggers GPL combined-work questions on redistribution; the headless subprocess + Lua route already covers instrumentation needs. Revisit only if live bidirectional control (true pause/step/breakpoint orchestration) becomes a hard requirement, and only after licensing review. |
| Building a custom MesenCE fork or a persistent headless control server | High maintenance, GPL obligations on modified binaries, not justified by observed needs. |
| Using MesenCE's built-in CDL as a replacement for FCEUX CDL + `cdl.py` | Its extra flags (JumpTarget/SubEntryPoint/PCM/CRC) are useful for cross-checking, but it is not temporal, has no CHR-RAM CDL, and replacing would lose comparability; use only as independent validation. |
| Trying to settle mapper 71 `$8000-$BFFF`/CIC hardware behaviour using emulators | Neither FCEUX nor MesenCE models the CIC latch (both treat `$E000-$FFFF` as ordinary bank writes); both differ from our profile at `$8000-$BFFF` and the ROM never exercises that window in captured sessions. Resolving requires hardware documentation/tests, not another emulator. |
| Automatic game-semantics extraction from MesenCE | The emulator has no knowledge of Dizzy's room/map/audio formats; Phase 4/5-style reconstruction still requires static analysis and evidence-backed interpretation. |

### Recommendation summary

| Priority | Option | Benefit | Complexity | Dizzy validation | Decision |
|---|---|---|---|---|---|
| 1 | **A. Use without integration** | High | Very low | Already validated | **Adopt now** |
| 2 | **B. External instrumentation backend (headless Lua → files)** | High | Medium | Mechanism validated; full stream pending | **Adopt as second reference; run companion capture experiment** |
| 3 | **C. Custom adapter** | Medium–high | Medium | Feasibility demonstrated | **Defer; Go/No-Go after B** |
| 4 | **D. Do not pursue** (replace FCEUX, port source, link DLL now, fork) | Negative/duplicative | High | — | **Reject** |

---

## 3. Concrete next steps (at most three)

1. **Companion MesenCE capture on Dizzy (same 1,200-frame timeline, plus 5-frame tail).**
   Write a headless Lua capture script (extension of `probe5.lua`) that exports, into a new
   isolated directory only: (a) full PPU-bus write NDJSON `(frame, cpu_pc, ppu_addr, value)` for
   CHR-RAM/nametable/attribute/palette; (b) APU register write NDJSON `(frame, cpu_pc, addr, value)`
   and per-frame APU channel snapshots at 240/600/960/1200; (c) mapper-write/bank-transition NDJSON
   with post-write bank verified via `convertAddress`; (d) CHR-RAM/nametable/palette/RAM snapshots
   at 240/600/960/1200; (e) CDLv2 dump. Validate by re-running the §4 comparison (expect identical
   CHR/NT/palette at 600/960/1200, matching timeline frames 619/844/847/858, CDL superset), then
   use the PPU stream to identify the writers of the 6 HUD nametable cells (`$2765–$2768`,
   `$2777–$2778`) and 5 sprite-palette entries, and to verify CHR-RAM block write order/coverage
   for room 0 against Phase 5's reconstruction. Also compute per-frame `$0333` tempo tick writes to
   explain Phase 4 §11's count discrepancy.
2. **Targeted SFX / arpeggio / bend reachability run in MesenCE.**
   Using the same capture script with an extended input script (and, if needed, controlled RAM
   writes via `emu.write` recorded as artificial stimulus), register exec hooks on `$F98D`,
   `$988F`, `$993E`, `$9962`, `$97FD`, `$975B` and CPU write callbacks on `$0397/$039B/$039F/$03A3`,
   `$0301`, `$03A7/$03A4`, `$0325`, plus the APU write stream. Goal: either capture the first real
   execution of the SFX override/restore path with its exact APU register sequence (upgrading
   Phase 4's static-only claims) or record a stronger negative result (path not reached under
   stated inputs), keeping the same OBSERVED/INFERRED discipline. No changes to ROM Inspector or
   existing Phase 4 artifacts.
3. **Go/No-Go review for the optional adapter (C) and reference-build pinning.**
   After steps 1–2, decide whether the offline Python adapter is justified. Criteria: at least one
   open Phase 4/5 question materially advanced by MesenCE evidence; stable outputs across two runs
   with a pinned build (record zip SHA-256; prefer tag `2.2.1` or pin the nightly artifact hash);
   no need for live control; legal boundary remains subprocess + original scripts. If Go, specify
   the adapter before implementing it; if No-Go, keep MesenCE as an occasionally-used separate
   tool (A) with the documented scripts retained in the isolated research area only.

---

## 4. Executive summary

**1. What does MesenCE already know and do that we currently implement ourselves?**
It natively parses iNES/NES 2.0 headers (mapper/submapper, 12-bit mapper, PRG/CHR sizes, CHR-RAM,
mirroring, TV system, input type) with file validation; implements mapper 71 runtime semantics
(`BF909x`: 16 KiB switchable bank at `$8000-$BFFF`, last bank fixed at `$C000-$FFFF`, submapper 1
Firehawk mode, header mirroring, 8 KiB CHR-RAM page, no bus conflicts); translates CPU addresses
to physical PRG-RAM/ROM offsets (`convertAddress` / `BaseMapper::GetAbsoluteAddress` /
`CartridgeState`) including nametable/CHR mirroring mapping; tracks live mapper page tables; and
records cumulative code/data coverage (CDLv2 with CRC32, JumpTarget/SubEntryPoint/PCM flags) plus
execution/memory traces and debugger state. These overlap our `rom_parser.py`, `mapper_profile.py`,
`address_model.py`, FCEUX active-bank/CDL tracking and `cdl.py`. It does **not** duplicate our
static bank-state resolution, five-field provenance artifacts, Ghidra overlays/decompilation, or
Phase 4/5 game-semantic reconstructions.

**2. What additional runtime evidence can it provide?**
Exact hardware-level I/O and state: complete PPU-bus write stream with frame/CPU PC/VRAM
address/value (CHR-RAM, nametables, attributes, palette — 31,648 + 17,665 + 19,819 writes captured
in 1,205 frames); complete APU register write stream plus deep APU channel state
(`apu.square1/2`, `triangle`, `noise`, `dmc`, frame counter); typed side-effect-free memory spaces
and arbitrary-time snapshots (RAM, CHR-RAM, nametable RAM, palette, SPR-RAM, PRG); native mapper
page tables and per-address bank/mirroring queries; per-address read/write/exec access counters;
event-driven exec hooks across the whole session (e.g. 864/864 frames of NMI→bank-8 sound
dispatch, `$80E7` renderer from frame 858); CDL with jump-target/subentry/PCM flags and CRC;
save states in exec callbacks, step-back/rewind, callstack/profiler and event viewer (GUI/C ABI);
and an independent second emulator reference (byte-identical CHR-RAM and nametables and matching
key RAM fields vs FCEUX at frames 600/960/1200).

**3. Could it become a better instrumentation backend than FCEUX, or should we use both?**
Use **both**. For pure runtime observability MesenCE is technically stronger (typed memories,
PPU/APU write streams, APU state, native mapper state, access counters, CDL extras), and it is
fast headless (~2 s for 1,205 frames). But it should not replace FCEUX as the existing pipeline's
backend: the Phase 4/5 evidence chain and CDL joins are FCEUX-derived; MesenCE's Lua is a different
event-driven dialect with default-sandboxed I/O, a 1 s per-callback watchdog, no Lua
trace-logger/breakpoint/profiler APIs, and a CI-oriented `--testRunner` rather than a stable IPC
contract; mapper-71 `$8000-$BFFF` semantics differ (unexercised on Dizzy) and neither emulator
models the CIC latch. The highest-value role is as an independent second runtime reference and
richer instrumentation channel alongside FCEUX.

**4. What is the single most valuable next experiment on our Dizzy ROM?**
A **headless MesenCE companion capture of the same 1,200-frame session** that writes to isolated
files: the full PPU-bus write stream (frame, CPU PC, PPU address, value; CHR-RAM/nametable/
attribute/palette), the full APU register write stream plus per-frame APU channel snapshots, mapper
writes with verified bank transitions, CDLv2, and snapshots at 240/600/960/1200 — then diff
against the existing FCEUX artifacts and mine the PPU stream to identify the still-unnamed writers
of the 6 HUD nametable cells and 5 sprite-palette entries (Phase 5 U02/I06) and validate the
room-0 CHR-RAM/nametable reconstruction byte-for-byte; the APU stream additionally resolves the
Phase 4 tempo-tick count question. (A short follow-up scenario run with extra gameplay inputs can
then try to exercise the SFX/arpeggio/bend paths that neither capture has hit yet.)

---

## 5. Reproduction notes and artifact map

| Item | Path |
|---|---|
| Source clone (commit `d4fd23ec…`) | `C:\Leonov\mesence-recon\repo` |
| Nightly Windows build + portable `settings.json` | `C:\Leonov\mesence-recon\dist\mesen-nightly\` (zip in `...\dist\download\mesen-windows-aot.zip`, SHA-256 `2c966ff5…7bc9`) |
| ROM copy used by experiments | `C:\Leonov\mesence-recon\run\rom\dizzy.nes` (SHA-256 `6bc07e1f…4aa05`, unchanged) |
| Probe scripts | `C:\Leonov\mesence-recon\scripts\probe1.lua` … `probe5.lua` |
| Probe outputs / snapshots | `C:\Leonov\mesence-recon\run\out\` (`probe*.txt`, `*_mesen_*.bin`) |
| Auto-saved MesenCE CDL | `C:\Leonov\mesence-recon\dist\mesen-nightly\Debugger\NES\dizzy.nes.cdl` |
| Existing FCEUX artifacts used for comparison (read-only) | `output/analysis-run-v2/traces/`, `output/phase-3a-external-tools/cdl/` |

Canonical headless invocation used:

```powershell
cd C:\Leonov\mesence-recon\dist\mesen-nightly
.\Mesen.exe --testRunner --timeout=240 --doNotSaveSettings --enableStdout `
  --debug.scriptWindow.allowIoOsAccess=true `
  C:/Leonov/mesence-recon/scripts/probe5.lua `
  C:/Leonov/mesence-recon/run/rom/dizzy.nes
```

Companion documents: `MESENCE_ARCHITECTURE.md` (source map, mapper 71 model),
`MESENCE_DEBUGGER_AND_APIS.md` (debugger/Lua/C ABI capabilities), and
`ROM_INSPECTOR_COMPARISON.md` (FCEUX comparison, Phase 4/5 application, emulator knowledge
boundaries).
