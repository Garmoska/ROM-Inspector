# Phase 3A — Checkpoint A: Investigation Plan

**Status:** Read-only orientation only. The repository layout was listed and the existence of `output/phase-3a-external-tools/` and `docs/phase-3a/` was checked. No output directory was created; no existing file was modified.

Facts confirmed from that listing:

- The unzipped ROM is at `c:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` (262,160 bytes; the 16-byte NES 2.0 header plus 256 KiB PRG).
- The FCEUX install is at `tools/fceux/` with `fceux64.exe`, `fceux.chm` (manual), `luaScripts/` including `UsingLuaScripting-ListofFunctions.txt`, and `.source.json` recording provenance.
- Existing Phase 1.5/2 design and reports are in `docs/phase-1.5/` and `PHASE_2_FINAL_REPORT.md`, with run artifacts in `output/analysis-run-v2/`.

---

## 1. Sources to inspect

### GhidraNes

- Repository: `https://github.com/kylewlacy/GhidraNes`
- README, LICENSE, build files (Gradle/Maven/Ant/`build.gradle`, `extension.properties`, `Module.manifest`), source tree, Issues, Releases/Tags, commit history and last-commit date, `.github/` CI config.
- Ghidra API usage: imports of `ghidra.*` packages, `ProgramLoader`/`AbstractProgramLoader`, `Language`/`LanguageProvider`, `sled`/`Disassembler`/`Analyzer`/`GhidraScript` classes, `AddressSpace`/overlay usage.

### FCEUX Code/Data Logger

- Documentation: `https://fceux.com/web/help/CodeDataLogger.html`
- Local manual: `tools/fceux/fceux.chm` (CDL and Lua sections) and `tools/fceux/luaScripts/UsingLuaScripting-ListofFunctions.txt` (whether any CDL-related Lua functions exist).
- FCEUX source on GitHub (CDL implementation and mapper 71 implementation): to be located from `.source.json` provenance — likely `TASEmulators/fceux` or the upstream `fceux` repo; exact files such as `src/cdl.cpp`/`cdlogger.cpp` (or current equivalents), `src/boards/...` mapper 71 / BMC 42-in-1 / Codemasters board code, and `src/x6502*.cpp` for read/write/exec hooks that drive CDL.
- Local binary version: `tools/fceux/fceux64.exe` 2.8.1 (verify via `.source.json`).

### ROM Inspector baseline (for the comparison)

- `src/rom_inspector/mapper_profile.py` — mapper 71 profile, bank value mask `0x0F`, `$E000-$FFFF` CIC region, mirroring, provenance fields.
- `src/rom_inspector/address_model.py` — `AddressRecord`, `AddressTranslator` (`cpu_to_record`, `prg_offset_to_record`, `file_offset_to_record`, `record_from_ghidra`, `ghidra_address`, `vector_slots`), `build_bank_map`.
- `src/rom_inspector/bank_resolver.py` — `BankResolver.resolve`, `_bank_write_state`, `_propagate`, `_callee_may_modify_bank`, statuses (`CONFIRMED`/`INFERRED`/`AMBIGUOUS`/`UNRESOLVED`).
- `src/rom_inspector/bank_trace.py` — `process_bank_trace`, runtime EXEC/mapper-write event parsing and static/dynamic join.
- `src/rom_inspector/ghidra_scripts/NesBankOverlayAnalysis.java` — overlay creation (`bank00`–`bank14`), `addressFor`, reference/function/disassembly creation, `decompile`, JSON exports.
- `src/rom_inspector/ghidra_adapter.py`, `emulator_analyzer.py` (`render_fceux_lua`, trace/Lua harness), `rom_parser.py`, `mappers.py`.
- `docs/phase-1.5/MAPPER_AWARE_GHIDRA_DESIGN.md`, `MAPPER_AWARE_GHIDRA_EXPERIMENT.md`, `ANALYSIS_VALIDATION.md`, `BANK_AWARE_TRACING_DESIGN.md`; `PHASE_2_FINAL_REPORT.md`.
- Existing run artifacts for concrete comparison: `output/analysis-run-v2/bank_map.json`, `cross_bank_resolution.json`, `ghidra/export/ghidra_bank_*.json`, `traces/bank_trace_*.{ndjson,json,txt}`, `metadata.json`.
- Installed Ghidra 12.1.4: `C:\Leonov\ghidra_12.1.4_PUBLIC\` (version file, `Ghidra/Features/Base` API jar if needed for compatibility checks — read-only, via `javap`/`unzip -l`, no modification).

---

## 2. Exact source-code areas to examine

### A. GhidraNes

1. **Build/install**: build script, target Ghidra version (from `application.properties`/`extension.properties`/`build.gradle`/CI), Java source/target compatibility, whether it is a Ghidra Extension (`.zip` with `extension.properties`) or a module/script; third-party dependencies.
2. **Maintenance**: latest commit date, open/closed issues about modern Ghidra versions, releases.
3. **Loader / header parsing**: the `Loader` class(es) and any iNES header parser — how it reads magic `NES\x1A`, flags 6/7/8/9/10-13, distinguishes iNES 1.0 vs NES 2.0, computes PRG/CHR sizes (including exponent form and CHR-RAM detection), mapper number (including NES 2.0 high nibble / submapper byte 8), mirroring bits.
4. **Mapper support**: mapper table/registry/class hierarchy — determine whether mapper 71 exists as code or only documentation; what bank-switching semantics are implemented for it if present; whether the Aladdin Deck Enhancer / Codemasters banking (bank `$8000-$BFFF` written by value to `$C000-$FFFF`, with the `$E000-$FFFF` CIC-protected region on real carts) is modeled.
5. **Memory/address model**: how PRG is loaded into Ghidra (single block vs. multiple blocks; ordinary address spaces vs. `OverlayAddressSpace`; bank mapping strategy; CPU `$8000-$FFFF` vs. linear file mapping); whether banks get distinct address spaces/overlays; how a CPU address is mapped to a file offset and back; whether multiple physical banks can alias the same CPU address; whether cross-bank references are possible.
6. **Analysis**: every analyzer/script (e.g. `Analyzer`, `Function`, `Reference`, `Disassembler`, vector handling at `$FFFA-$FFFF`, indirect `JMP ($xxxx)` handling, reset/NMI/IRQ entry points), and separation of extension code vs. stock Ghidra analyzer behavior.
7. **Decompiler**: whether it does anything specific for 6502; otherwise stock Ghidra decompiler behavior on 6502 is a known limitation.

### B. FCEUX CDL

1. **CDL file structure**: byte-per-byte layout, per-ROM-offset indexing (PRG and CHR regions), flag bit definitions (code/data/execute/data-access etc.), file naming/sidecar association (`.cdl` next to ROM? header/version?).
2. **Generation/control**: GUI toggle and config; whether logging can be toggled/persisted through Lua or CLI; output path logic.
3. **Index computation**: in the emulator source, how the ROM offset for a CPU read/exec is computed for banked mappers — directly from `PRGptr`/`VROM` pointer arithmetic or from a mapper-provided offset. This is decisive for mapper 71: whether the CDL index is the **physical PRG offset** or a **CPU address**.
4. **Mapper 71 board implementation in FCEUX**: which file implements Codemasters/Aladdin mapper, how its bank register is decoded (value vs. mask, which CPU address bits select the bank for `$8000-$BFFF` and whether `$C000-$FFFF` is fixed), so we can evaluate what CDL will record during bank transitions.
5. **Data access granularity**: whether CDL distinguishes read vs. write vs. execute, and whether it tracks per-frame or just a cumulative bitset.

### C. ROM Inspector modules

Statically, read-only — to build an accurate capability matrix and identify possible mapping conflicts.

---

## 3. Inspection methods

All read-only:

- **Web fetch / GitHub API** for GhidraNes and FCEUX source repositories (repo tree, raw files, commits, issues, releases). No cloning, no building, no execution.
- **Local file reads** of the ROM Inspector modules, docs, and existing output artifacts.
- **Local documentation reads**: `tools/fceux/fceux.chm` (via read-only extraction or the `hh`/HTML extraction if available — no writes to the FCEUX dir; if extraction is needed, it would be proposed separately or done to memory/stdout) and the Lua function list text file.
- **Read-only toolchain checks**: `ghidraRun.bat`/version file, `java -version`, `javap` against installed jars if needed for API compatibility assertions.
- **Static reading of `fceux64.exe` metadata** only if needed for version confirmation (prefer `.source.json`).

No file is written outside the final approved deliverables under `docs/phase-3a/` (later, after Checkpoint B/D approval). The investigation phase stays read-only.

---

## 4. Planned experiments (for later approval at Checkpoint B — NOT executed now)

These are candidates only. Each will be listed in Checkpoint B with exact files/config touched and rollback steps, and none will run without explicit approval:

1. **GhidraNes build compatibility probe** — copy/clone GhidraNes into `output/phase-3a-external-tools/ghidranes/`, attempt an offline build against Ghidra 12.1.4 (or inspect its API usage via `javap` if building is unnecessary). Requires network/file writes and possibly build tools.
2. **GhidraNes load attempt on our ROM** — if build succeeds, import the ROM in an isolated Ghidra project under the isolated output dir; observe whether it accepts NES 2.0, recognizes mapper 71, and how it maps banks. Would require running Ghidra headless with a project path strictly under the isolated dir.
3. **FCEUX CDL capture** — run `fceux64.exe` with an isolated config (`--config` alternative or copied config in the isolated dir), enable CDL logging, run the ROM through a short scripted session (existing bank-aware Lua harness or a minimal Lua script under the isolated dir), stop, and inspect the produced `.cdl`. Requires executing FCEUX against our ROM and writing files only under the isolated dir.
4. **CDL vs. bank-trace reconciliation** — a throwaway read-only comparison script kept in the isolated dir (not added to `src/`) that maps `.cdl` byte indices to PRG offsets and compares with `traces/bank_trace_raw.txt` / `cross_bank_resolution.json`, to empirically test mapper-71 bank attribution.

Each experiment will be proposed individually; rejection of any leaves the others unaffected.

---

## 5. Expected deliverables (after Checkpoint D approval)

Under `docs/phase-3a/`:

- `EXTERNAL_TOOLS_EVALUATION.md` — summary and capability matrix.
- `GHIDRANES_COMPATIBILITY_ANALYSIS.md` — Parts A1–A5.
- `FCEUX_CDL_ANALYSIS.md` — Parts B1–B4.
- `INTEGRATION_RECOMMENDATIONS.md` — Parts C and D.

Every document will label claims as **[Source-verified]**, **[Docs claim]**, **[Experimental]**, **[Interpretation]**, or **[Unverified]**, with file paths, line numbers, and URLs.

---

## 6. Risks and limitations

- **GhidraNes maintenance risk**: it may target an older Ghidra (e.g. 9.x/10.x) and older Java; API changes in 12.1.4 may make it unbuildable without modification. If so, that is a finding, not something to patch during evaluation.
- **Mapper 71 support risk**: documentation may list it while code does not implement it, or implement only generic Codemasters banking without the Aladdin CIC-region nuance. Verification must be by code path, not README.
- **FCEUX source version mismatch**: the local binary is 2.8.1; the public repo may have diverged. Conclusions about CDL behavior should be grounded in 2.8.1-tagged source where possible, otherwise flagged as version-uncertain until an experiment confirms.
- **CDL ambiguity risk**: CDL may index by ROM offset assuming the mapper's current bank at access time, which for mapper 71 could be correct for `$8000-$BFFF` but collapse `$C000-$FFFF`/CIC behavior or mis-attribute if FCEUX's mapper implementation differs. Static inspection plus the isolated experiment are needed to settle this.
- **CHM extraction**: reading `fceux.chm` may require extraction tooling; if that implies writing files or installing something, it should be proposed at Checkpoint B rather than done silently.
- **Execution risk**: running FCEUX or Ghidra headless can write user-profile/config files outside the isolated directory unless redirected; any experiment will set explicit isolated paths and verify no external writes during rollback.
- **Scope creep**: Part C (other tools) will be kept brief and limited to tools with concrete relevance; no catalogue.

---

Checkpoint A is complete. The next step, pending explicit approval, is the read-only source and documentation investigation, followed by Checkpoint B findings and experiment proposals — without installing, building, or executing anything.
