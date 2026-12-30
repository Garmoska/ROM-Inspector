# RetroGame Factory — ROM Inspector (Proof of Concept)

A small, game-independent Python utility that investigates a Nintendo Entertainment System (NES) ROM file and
generates a detailed Markdown technical analysis report (`ROM_ANALYSIS_REPORT.md`).

This is the first experimental component of the future **RetroGame Factory** project. It is a research utility, not a
game reconstruction system: it extracts structural, technical, graphical and behavioural evidence, keeps header facts,
inferred mapper knowledge, heuristics and AI-assisted interpretation clearly apart, and documents what could not be
determined.

The PoC was executed against **The Fantastic Adventures of Dizzy (NES)** (NES 2.0, mapper 71, 256 KiB PRG, CHR-RAM);
the delivered report is at:

```text
output/analysis-run/ROM_ANALYSIS_REPORT.md
```

---

## 0. Player desktop application (Phase 52-55)

The reconstructed game now has a player-facing desktop application built on the deterministic **Game IR v0.22.0**
engine (all 50 rooms). Historical Game IR versions remain available for developer diagnostics via `--game-ir`.

```powershell
# from any working directory:
python runtime/run_game.py
python runtime/run_room0_prototype.py      # backwards-compatible alias
python -m game_ir.presentation             # module entry point (needs src on PYTHONPATH)
python runtime/run_game.py --diagnostics  # prints loaded Game IR version / rooms / resource validation
```

Controls:

| Input | Action |
|---|---|
| Arrow keys | Move / menu navigation |
| Z or Space | A (jump) |
| X | B (action / interact) |
| Enter | Start / menu select |
| Right Shift | Select |
| Esc | Pause overlay / back / exit |
| F3 or ` | Debug overlay (shows loaded Game IR version) |

Gamepads are supported through pygame joystick (D-pad/hat, left stick, A/B, Start/Select); disconnecting or losing
focus clears all held inputs. The application provides title/New Game/Continue/Options/Exit, pause (Resume, Restart,
Save Game, Return to Title), game-over Restart/Title, versioned atomic JSON saves (`<data dir>/savegame.json`) and
separate persisted settings (`<data dir>/settings.json`). Original NES music and SFX are synthesized from the
engine's existing `apu.register_write` stream by `game_ir.systems.apu_synth` and played through `pygame.mixer`.

Release resources live in `release/game_ir/game_ir.json` (byte-identical v0.22.0, SHA-256
`c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a`) plus `release/game_ir/assets/` and
`release/config/default_settings.json`. The runtime never depends on historical `output/semantic-model-v2/phase-*`
directories, the original ROM, an emulator or Ghidra.

Build the Windows one-folder desktop release (PyInstaller 6+):

```powershell
python -m PyInstaller --noconfirm --clean packaging/dizzy_reconstruction.spec
# result: dist/DizzyReconstruction/DizzyReconstruction.exe (runs standalone from a clean directory)
```

---

## 1. What the PoC demonstrates

| Stage | Mechanism | Result on the Dizzy run |
|---|---|---|
| A — ROM identification | Pure-Python iNES / NES 2.0 header parser, validation, checksums | NES 2.0, mapper 71, 16 × 16 KiB PRG banks, CHR-RAM 8 KiB, vertical mirroring |
| B — Binary structure | Layout, entropy, per-section checksums, PRG bank map, vector table, anomalies | 16 banks, bank-ID signature byte in banks 0-14, 32 KiB flat image mapping |
| C — Graphics | Static CHR-ROM tile extraction **or** rendering of emulator-captured PPU memory | CHR-RAM cartridge: runtime pattern tables, palette RAM, title/logo/gameplay background reconstructions (PNG) |
| D — Static code | Custom 6502 recursive-descent analysis + Ghidra 12.1.4 Headless Analyzer (6502 language) | 1,381 fixed-bank instructions decoded; Ghidra: 156 functions, 7,213 instructions, 303 call-graph edges |
| E — Dynamic analysis | FCEUX 2.8.1 Lua automation | 1,200 frames, 21 screenshots, 4 RAM/PPU state captures, 4 CPU traces, 11,581 mapper writes logged |
| F — Gameplay findings | Evidence correlation (static + runtime + Ghidra MCP + screenshots), classified | Confirmed / Strongly inferred / Hypothesized / Unknown findings in report section 8 |
| Ghidra MCP experiment | Existing `ghidra-mcp` bridge + installed GhidraMCP extension, queried by Claude | 17 tool calls recorded; 10 required capabilities assessed; results in `ghidra/mcp_experiment.json` and `ghidra/mcp/` |

Deterministic analysis needs **no LLM API key**. AI-assisted interpretation is additive and recorded as classified
evidence.

---

## 2. Environment used

Already installed on the machine (not reinstalled or modified):

- **Python 3.13** (3.10+ supported) with **Pillow** and **pytest**
- **Ghidra 12.1.4** at `C:\Leonov\ghidra_12.1.4_PUBLIC` — `support\analyzeHeadless.bat`, Java 21, bundled 6502/65C02 processor language
- **GhidraMCP** — bridge process `ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/` plus the GhidraMCP extension installed in
  `%APPDATA%\ghidra\ghidra_12.1.4_PUBLIC\Extensions\GhidraMCP`. Configuration was **not** modified.

Added during the PoC with explicit user approval:

- **FCEUX 2.8.1 win64** portable archive (official TASEmulators GitHub release) extracted into `tools/fceux/`
  (`fceux64.exe`). No installer, no system-wide changes, no registry edits. Download URL, archive SHA-256 and date are
  recorded in `tools/fceux/.source.json`.

Inspected but not available / not used: Mesen 2, YY-CHR, standalone 6502 disassemblers, NES ROM parsing libraries,
`pyghidra`, NES-specific Ghidra loaders. Details are in report section 9.

---

## 3. Installation

```powershell
cd C:\Leonov\rom-inspector
python -m pip install -r requirements.txt      # Pillow (runtime) + pytest (dev); both already present
# optional editable install providing the `rom-inspector` console script:
python -m pip install -e .
```

No other software needs to be installed. If you copy the project elsewhere, either install Ghidra/FCEUX there or pass
`--ghidra-dir` / `--emulator-path`; missing external tools cause only their stage to be skipped, with the reason
recorded in the report.

---

## 4. Usage

Base analysis (stages A, B, deterministic Python static analysis, report):

```powershell
python -m rom_inspector analyze `
    --rom "C:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes" `
    --output ".\output\analysis-run"
```

Full run with all optional stages:

```powershell
python -m rom_inspector analyze `
    --rom ".\input\Game.nes" `
    --output ".\output\analysis-run" `
    --graphics `
    --static `
    --emulator
```

Bank-aware analysis (Phase 2, mapper 71 submapper 0 only — writes into a **new** output directory):

```powershell
python -m rom_inspector analyze `
    --rom ".\input\Game.nes" `
    --output ".\output\analysis-run-v2" `
    --bank-aware --graphics --static --emulator
```

Options:

| Option | Meaning |
|---|---|
| `--rom PATH` | Input `.nes` file (opened read-only; never modified) |
| `--output DIR` | Output directory for the analysis run |
| `--bank-aware` | Enable Phase 2 bank-aware model/resolution, Ghidra overlay analysis and bank-aware FCEUX tracing (mapper 71 submapper 0 only; skipped with a recorded reason for other mappers) |
| `--graphics` | Run Stage C (static CHR-ROM tiles; with `--emulator` also runtime PPU rendering) |
| `--static` | Run Ghidra Headless Analyzer import/analysis/export into a dedicated project under `output/.../ghidra/projects` |
| `--emulator` | Run FCEUX Lua automation (launch, screenshots, state, traces) |
| `--ghidra-dir DIR` | Ghidra installation (default `$env:GHIDRA_INSTALL_DIR` or `C:\Leonov\ghidra_12.1.4_PUBLIC`) |
| `--emulator-path EXE` | FCEUX executable (default: auto-detect, including `tools/fceux/fceux64.exe`) |
| `--ghidra-timeout N` | Seconds for the Ghidra headless run (default 900) |
| `--emulator-timeout N` | Seconds for the FCEUX capture run (default 240) |
| `--verbose` | Debug logging |

Exit codes: `0` success (including skipped optional stages), `2` invalid/truncated/missing ROM, `1` unexpected error.

The original ROM is hashed before and after the run; `metadata.json` records `rom_hash_unchanged: true`.

### Output directory

```text
output/analysis-run/
├── ROM_ANALYSIS_REPORT.md          # main deliverable (sections 1-12 + appendix)
├── metadata.json                   # machine-readable aggregation of every stage
├── bank_map.json                   # (--bank-aware) mapper profile + canonical five-field address model for all 16 banks/vectors
├── cross_bank_resolution.json      # (--bank-aware) static cross-bank call sites with status/evidence/candidate targets
├── disassembly/
│   ├── fixed_bank_recursive.asm    # deterministic recursive-descent listing ($C000-$FFFF)
│   ├── code_analysis.json          # full static analysis data
│   ├── hardware_register_references.md
│   ├── bank_switch_candidates.md   # heuristic byte-pattern scan (labelled as heuristic)
│   └── per_bank_entry_preview.md
├── graphics/
│   ├── tile_inventory.json
│   ├── chr_rom/                    # static CHR-ROM contact sheets (CHR-ROM games)
│   └── runtime_captured/           # CHR-RAM captures, runtime pattern tables, palette swatches, background reconstructions
├── ghidra/
│   ├── extracted/                  # .prg, flat 32 KiB image, image_mapping.json
│   ├── projects/                   # dedicated Ghidra project ROMInspector_<sha8>
│   ├── export/                     # Ghidra program info, functions, segments, symbols, xrefs, call graph, listing; bank-aware overlay export (ghidra_bank_*.json) and decompiles
│   ├── mcp/                        # exact responses captured from the live Ghidra MCP tools; bank-aware mcp_verification.json/.md
│   └── mcp_experiment.json         # structured MCP experiment record
├── screenshots/                    # FCEUX PNG screenshots (256x224)
├── traces/                         # Lua capture script, runtime state, RAM/CHR/nametable/palette dumps, mapper write log, CPU traces; bank-aware: bank_trace_raw.txt, bank_trace_events.ndjson, bank_trace_header.json, bank_trace_summary.json, cross_bank_runtime_evidence.json
└── logs/                           # JSON-lines run log + external tool stdout/stderr
```

Optional AI-assisted notes placed in the output directory are merged into the next report generation:
`gameplay_findings.json`, `ghidra/mcp_experiment.json`, `feasibility_notes.json`, `next_steps.json`, `limitations.json`.

---

## 5. How it works

### ROM parsing and address spaces

`rom_parser.py` supports iNES 1.0 and NES 2.0 (12-bit mapper numbers, submappers, PRG/CHR MSB nibbles, RAM sizes,
timing, expansion device) and rejects bad magic, truncated files and missing files with explicit errors. Trailing data
and dirty headers produce warnings rather than failures. `mappers.py` holds the inferred mapper knowledge (NROM, MMC1,
UxROM, CNROM, MMC3, AxROM, MMC2/4, GxROM, mapper 71 Codemasters/Camerica, etc.).

The report keeps four address concepts separate: **file offset**, **PRG-ROM offset**, **bank-relative offset** and
**CPU address** ($8000-$FFFF cartridge window; $0000-$7FFF RAM/IO).

### Static code analysis

- `cpu6502.py`: complete 256-entry NMOS 6502 opcode table (151 legal opcodes, 105 undocumented flagged) and decoder.
- `code_analyzer.py`: recursive descent in the fixed bank ($C000-$FFFF) from RESET/NMI/IRQ following JSR, absolute JMP,
  branches and fall-through; stops at RTS/RTI/BRK/illegal opcodes and when control enters the switchable window.
  Reports candidate entries (no semantic names), hardware-register references, indirect jumps, unreached regions,
  phrase-like ASCII string candidates, and a **heuristic** scan for `LDA #imm; STA $C000-$FFFF` bank-switch sequences.
  Switchable banks get linear entry previews and statistics only — a flat disassembly of a switchable window is invalid.
- `ghidra_adapter.py`: extracts the PRG-ROM and a **32 KiB flat image** (bank 0 at $8000-$BFFF, fixed last bank at
  $C000-$FFFF) with `image_mapping.json`. Ghidra 12.1.4 imports it with `-processor 6502:LE:16:default -loader
  BinaryLoader -loader-baseAddr 0x8000`; `NesRomExport.java` exports program info, functions, segments, symbols,
  hardware xrefs, call graph and a listing. The 48→32 KiB detail matters: the NES CPU only addresses 32 KiB of PRG at
  $8000-$FFFF, and the Ghidra 6502 address space is 64 KiB.

Ghidra has **no 2A03-specific language** (only 6502/65C02). The 2A03 differs from a 6502 only by the absence of decimal
mode, which does not affect disassembly. There is **no NES mapper-aware loader**; the flat image is a snapshot
assumption, and `$8000-$BFFF` always shows bank 0 in Ghidra.

### Graphics

- CHR-ROM games: pattern tables are decoded to 8×8 tile contact sheets (grayscale preview palette) with a tile inventory.
- CHR-RAM games (like Dizzy): raw extraction from the file is impossible; the report says so. With `--emulator`, the
  captured PPU pattern memory ($0000-$1FFF), palette RAM ($3F00-$3F1F) and nametable 0 are used to render 256×240
  background reconstructions at each state capture, plus palette swatches and runtime pattern-table contact sheets.
  Reconstructions contain the background layer only (no sprites, no mid-frame scroll changes).

### Emulator automation (FCEUX)

`emulator_analyzer.py` generates `traces/fceux_capture.lua` and launches
`fceux64.exe -lua <script> <rom>`. Default timeline: 1,200 frames at maximum speed, screenshots every 60 frames,
state captures at frames 240/600/960/1200, input injected with `joypad.set` (Start at 620/820/920/1000, Right held
1060-1140), and four 2,000-instruction CPU trace windows via `memory.registerexec`. It also counts PPU register writes,
OAM DMA writes ($4014) and controller reads ($4016), and logs writes to the mapper window ($C000-$FFFF, capped at 3,000
entries). The timeline is a module constant (`DEFAULT_TIMELINE`) tuned to this ROM; other games may need different
input schedules.

### Ghidra MCP experiment

The connected `ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/` bridge is an MCP stdio server for Claude — it is
**not** a Python library, so the utility does not implement an MCP client. At session start no Ghidra GUI was running,
so port 8080 was closed and the first MCP call failed with `[BACKEND_UNAVAILABLE]`. Without changing any MCP
configuration, the analyzed project was opened headlessly and the **installed GhidraMCP extension's own
`HeadlessBackend`** was served on 127.0.0.1:8080 by `StartGhidraMcpBackend.java`:

```powershell
# 1. deterministic import + analysis + export (Stage D --static)
python -m rom_inspector analyze --rom <rom> --output .\output\analysis-run --static

# 2. serve the existing analyzed project to the MCP bridge (stop file ends the loop)
C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat `
    .\output\analysis-run\ghidra\projects ROMInspector_<sha8> `
    -process <program_name> -noanalysis -readOnly `
    -scriptPath .\src\rom_inspector\ghidra_scripts `
    -postScript StartGhidraMcpBackend.java 8080 .\output\analysis-run\ghidra\mcp_backend.stop

# 3. use mcp__ghidra__* tools from Claude, then create mcp_backend.stop
```

MCP tool names are never invented by the utility: the capability matrix in `ghidra/mcp_experiment.json` reflects the
tools actually exposed by the bridge (30 tools; `get_current_address`/`get_current_function` are GUI-only and return
`[UNSUPPORTED]` in headless mode). MCP has **no tools for opening/importing a program, running scripts or exporting
results** — those stay with `analyzeHeadless`.

---

## 6. Tests

```powershell
python -m pytest -q
```

103 tests use **synthetic ROM fixtures only** (no copyrighted ROMs): valid iNES headers, NES 2.0 identification and mapper
extraction, malformed/truncated files, trainer/trailing data, checksums, 6502 opcode table and decoding, recursive
descent, hardware references, bank-switch scan, tile decoding/contact sheets/inventory, CHR-RAM handling and runtime
capture rendering, report generation (all 12 sections, side-artifact merging), CLI behaviour (base run, graphics flag,
invalid ROM exit code 2, skipped Ghidra/emulator stages), Lua script rendering, runtime-state parsing, Ghidra
detection/extraction, and Phase 2 coverage: canonical address translation, mapper 71 profile, static bank-state
resolution (direct/indexed/CIC writes, branch merge, indirect/unknown writes, reset assumption, table loads),
bank-aware trace parsing/verification/static join, bank-aware Lua rendering and CLI/report integration.

---

## 7. Known limitations (summary)

The full list is in report section 12. Highlights:

- Ghidra's default import sees only the 32 KiB flat image (bank 0 + fixed bank). With `--bank-aware`, Phase 2 adds
  read-only Ghidra overlay blocks `bank00`..`bank14` for $8000-$BFFF plus explicit disassembly, functions and
  cross-bank references; Ghidra auto-analysis still ignores overlays and the decompiler does not propagate
  cross-bank types (documented in the report).
- Recursive descent does not follow indirect jumps, RTS-trick dispatch or bank-switched calls; unreached bytes are not
  declared data. Static bank-state resolution is a conservative dataflow (addresses only, no full register/ALU
  simulation) and cannot resolve indirect bank writes or computed jump tables; such sites stay `AMBIGUOUS`/`UNRESOLVED`.
- The bank-aware model covers mapper 71 submapper 0 only; other mapper families are reported as unsupported.
- CHR-RAM graphics are recovered only through runtime capture (4 snapshots), background layer only; compressed source
  graphics, sprites/metasprites, animation and other rooms are not reconstructed.
- FCEUX screenshots are 256×224 (overscan cropped); background reconstructions are full 256×240 at scroll (0,0).
- CPU traces are short (2,000 instructions), sampled at fixed frames, and bank-agnostic in $8000-$BFFF.
- The legacy mapper write log is capped at 3,000 of 11,581 writes (counters cover the full run). With `--bank-aware`,
  bank-map write events are logged for the entire run in the hooked regions without that cap (bounded only by the
  200,000-event buffer, whose truncation flag is exported).
- No audio analysis; no level-format or gameplay-variable identification beyond classified observations.
- MCP modification tools were not exercised; the project was processed read-only.
- Only FCEUX 2.8.1 was used; real hardware and Mesen 2 were not compared.

---

## 8. Repository / copyright notes

- The input ROM and all extracted ROM-derived assets (graphics, disassembly, screenshots, memory dumps) are
  **copyrighted game material** and must **not** be committed to a public repository. `.gitignore` excludes
  `input/*.nes`, `output/`, `tools/` and archives.
- The original `.nes` file is never written to; its SHA-256 is verified unchanged at the end of every run.
- Extracted files under `output/` are local analysis artifacts only.
