# Phase 5 — Semantic Reconstruction Report

**Target ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**Header/board:** NES 2.0, mapper 71 submapper 0 (Codemasters/Camerica), 16 × 16 KiB PRG banks, CHR-RAM 8 KiB, vertical mirroring  
**Subsystem reconstructed:** **NES scene/room loading and graphics pipeline** — transition entry, intro/curtain loader, room header/map/descriptor model, table-driven CHR/palette/nametable loaders, VRAM update queue, room object/HUD sprite chunks, and per-frame PPU rendering.

**Deliverables in this directory:**
- `SEMANTIC_RECONSTRUCTION_REPORT.md` (this file)
- `semantic_model.json` (schema `rom-inspector-semantic-model/1`; 50 functions, 78 call edges, 49 data records, 14 tables, 8 graphics-format records, 33 claims, 14 runtime observations, 12 unresolved hypotheses, 8 artifact inconsistencies, 22 evidence references)
- `EVIDENCE_INDEX.md` (exact artifacts, hashes, address tables, stream extents, verification procedure and reproducibility commands)

**Integrity:** No application source code, mapper profile / canonical address model, Ghidra project or MCP configuration, ROM, FCEUX installation or previous analysis run was modified. New repository files exist only under `docs/phase-5/`; the only edit outside that directory is the requested Phase 4 documentation cleanup in `docs/phase-4/SEMANTIC_RECONSTRUCTION_REPORT.md` (Part 1 of this task). One small 6502 emulator/decoder verification helper was created in the operating-system temp directory (outside the repository) and used only to re-execute existing fixed-bank decoder/loader routines over the existing PRG image; all verification targets and algorithms are described in §7, §8 and `EVIDENCE_INDEX.md`.

**Confidence vocabulary used throughout:**
- **OBSERVED** — directly visible in disassembly, table/data bytes, or runtime trace/CDL/RAM/PPU artifact.
- **STRONGLY INFERRED** — supported by multiple independent observations (static + runtime and/or byte-exact structural validation).
- **INFERRED** — plausible interpretation supported by partial static or runtime evidence.
- **SPECULATIVE** — hypothesis requiring validation.
- **UNKNOWN** — insufficient evidence.

Observations and interpretations are stated separately. No hypothesis is promoted because it matches expected NES game behaviour.

---

## 1. Executive summary

### 1.1 What was reconstructed

The pilot reconstructed the complete title-to-gameplay room loading and rendering pipeline to the level of concrete functions, bank-qualified calls, byte formats, RAM state and byte-exact PPU output for one room:

1. **Transition entry and control flow.** Fixed-bank block `$EF14–$EF5C` exits the boot/title loop, requests song 0 (`$EFF0`), selects **physical bank 8** (`STA $C012=8` at `$EF28`) and calls `$92AA` (`S009_EF2B` CONFIRMED). `$92AA` (`bank08_FUN_92aa`, `$92AA–$93A1`) loads a narration/transition screen and runs a sprite-stripe/curtain loop for frames ~619–843. On return, fixed code selects bank 0 (`STA $C00A=0` at `$EF30`) and calls bank-0 `$8001` (game/room-session init), bank-0 `$882D` (room object table init), fixed `$C1E3` (initial CHR blocks), fixed `$C19F` (HUD + sprite palettes), bank-0 `$8444` (room enter: song request, script lookup, room header parse/render, object setup) and fixed `$DE1C(4)` (final CHR patch). The main loop starts at `$EF5D`; the room is interactive from frame ~858.
2. **Room selection and data model.** Bank-1 pointer table `$8003` has **51 two-byte pointers** indexed by room id `$93`. Each room header (22-byte fixed prefix for room 0 at `$9FC6`) supplies width in 4-tile blocks, a map stream pointer in **bank 2**, a descriptor table pointer + bank (**bank 5** for room 0), an inline CHR copy list pointer (**bank 7** blocks), a palette block pointer (**bank 1** `$B980-$B9A9`), a description text pointer, transition-trigger list pointers, and two unresolved auxiliary pointers. The map is a 6-band × width grid of bytes (room 0: 6×15 at bank-2 `$8001-$805A`), each indexing a **17-byte descriptor** (16 tile indices laid out as a 4×4 block + 1 attribute byte). The renderer (`$C500`, `$C88D`, `$C937`, `$C9C4`) streams 32 tile columns per screen into a 64-column/two-nametable ring over vertical mirroring.
3. **Byte-exact validation for room 0.** Reconstructing room 0 from ROM bytes reproduces the captured frame-960 nametable exactly for the playfield: **768/768 tile bytes and 64/64 attribute bytes** of nametable-0 rows 0–23; 2041/2048 bytes of the two captured virtual nametables match, with the 7 differences explained (1 tile marker written by `$C6AC`, 6 HUD cells later modified at runtime). CHR-RAM reconstruction from 14 decoded blocks matches **7616/7616 covered bytes** of the captured 8 KiB CHR-RAM; the remaining 576 bytes are stale prior-screen tiles. Background palette reconstruction matches captured `$3F00-$3F0F` exactly; 5 sprite-palette entries were later modified at runtime.
4. **Graphics data formats.** Three custom decoders were reconstructed from code and validated by emulation:
   - `$D98B` — **PPU command stream interpreter** (literal writes, PPU address set, row advance, repeat blocks, raw copies, nametable toggle, sub-stream calls). Used for palette/clear/HUD/marker streams.
   - `$DEBF` — **byte-oriented 16-byte tile-row RLE** decoder (used by the `$DE1C` table loader and the room inline CHR list).
   - `$FA94` — **bit-packed 16-byte-unit stream decoder** (used by `$FA45` table entries for CHR blocks and by `$F9EE/$FA86` for a 2048-byte nametable pair). Byte-exact output verified for the transition streams; token-level grammar partly inferred.
   In addition, the VRAM update queue format (`$0100` buffer, `$DA5A` append, `$DA92` flush), `$FA45` 4-byte table records, `$DE1C` 5-byte table records, the room CHR list format, and the room map/descriptor format were reconstructed.
5. **Palette and per-frame rendering.** Bank-1 `$BDD6` builds the 16-byte background palette shadow at `$DB-$EA` from the room palette block (three 13-byte animated variants selected by `$03CD`) and queues `$3F00-$3F0F` + `$3F1D-$3F1F`. `$C19F` sets sprite palettes `$3F10-$3F1F` via `$D98B($C1D0)`. Every frame, `$CFC6` selects bank 8 and calls `$80E7` (`$EB==0`; CDL-executed) or `$90F9` (`$EB!=0`; unexecuted PAL-like variant), which waits on the sprite-0 flag, writes the palette shadow and PPU control/mask/scroll state and calls timed helpers `$C01A/$C100`. NMI `$D427` writes backdrop `$3F00=$DB`, flushes the VRAM queue, performs OAM DMA and scroll restore.
6. **Bank-12 `$B500/$B7B4` scoping.** `$B500–$B679` is the Codemasters logo screen loop (executed frame 20; screenshot frame 240). `$B7B4` is an internal entry point inside the `$B67A–$B7FC` sprite-record builder called by `$B500`; `$B7FD–$B87C` is a related metasprite builder. These routines are screen-specific and **not** part of the general room pipeline; their only overlap is page-3 RAM (`$0300–$03FF`) reuse.

### 1.2 Strongest conclusions (summary; full ledger in §10)

- **OBSERVED:** Fixed transition block `$EF14–$EF5C` calls bank-8 `$92AA` at `$EF2B` after `STA $C012=8` (runtime mapper write frame 619, `pc_sampled $EF2B`), then calls bank-0 `$8001`/`$882D`/`$8444`, fixed `$C1E3`/`$C19F`, and `$DE1C(4)`; room loading begins at frame 844 (`$C00B←1 pc $C505`) and room 0 is rendered in frames 844–855.
- **OBSERVED:** Room 0 map/descriptor reconstruction (`bank1 $9FC6` → `bank2 $8001-$805A` → `bank5 $8001` 17-byte records) reproduces the captured frame-960 playfield nametable byte-exactly (768/768 tiles, 64/64 attributes).
- **OBSERVED:** CHR-RAM loading uses multiple distinct compressed-block paths; 14 decoded blocks cover 7616 bytes and all 7616 match the frame-960 CHR-RAM capture.
- **OBSERVED:** The `$DEBF` RLE state machine and `$D98B`/`$FA94` decoders were re-executed over the existing PRG image and produced byte-exact PPU write sequences matching captured PPU memory; the transition data footprint `$82A8-$904C` in bank 8 sums exactly to the CDL data flags for those streams.
- **OBSERVED:** Runtime mapper writes trace the room-load bank choreography: 192 initial (`$C00C←2` at `$C90E` / `$C00F←5` at `$D51D`) column/band bank switches in frames 844–847, 32 bank-0 switches at `$C674` in frame 847, 5 bank-3 switches at `$D51D` in frame 856, 108 additional scroll columns in frames 1060–1144, and per-frame `$C012←8` at `$CFE4` from frame 858.
- **STRONGLY INFERRED:** The header/map/descriptor semantics (4×4 tile block + attribute byte; 6 bands; 64-column ring; width in 4-tile blocks), the palette-animation role of `$03CD`, and the narration/curtain role of `$92AA` follow from static structure plus exact derived reconstruction and screen context.
- **INFERRED / UNRESOLVED:** Physical role of room header fields `$BB/$BC` and `$C9/$CA`; writer(s) of the 6 residual HUD cell updates and 5 sprite-palette changes seen at frame 960; exact token grammar of `$FA94`; room-exit/trigger path (`$C713`, bank-0 `$83E9–$8443`) and special rooms `$7A–$7F`; PAL-like variants `$90F9/$904D` (never executed, `$EB=0`); title/menu return logic in bank 12 `$9EDB` / bank 11 `$A127`.

### 1.3 Unresolved questions (summary; full list in §11)

- Room-exit trigger tables and `$C713` scanning are static-only; no room change was exercised by the captured inputs (CDL 0 for `$C713` and `$83F2–$8443`).
- The exact writer of the 6 differing HUD nametable cells and the 5 differing sprite-palette entries at frame 960 was not traced.
- The `$FA94` bit-packed format's adaptive lane/token grammar is only partially formalized; output is byte-verified for the two used streams.
- The column cache branch in `$C88D`/`$C937` (`$03F3–$04AA`) and reverse (leftward) scroll path `$CA66–$CB59` were not runtime-exercised.
- Room header fields 10–11 (`$B9AA`) and 18–19 (`$9FDC` for room 0) are read but semantically unresolved.
- PAL-like variants (`$EB!=0`) of `$8001/$904D` and `$80E7/$90F9` remain inferred near-duplicates; `$EB=0` in every snapshot.
- Special rooms `$7A–$7F` and room 0x32 header pointer `$8FD6` were not reconstructed.
- Title/menu logic in bank 12 `$9EDB` and bank 11 `$A127` that returns into `$EF14` was not reconstructed in depth.

---

## 2. Evidence sources and artifact paths

### 2.1 Artifact map (actual paths inspected)

| Area | Authoritative artifacts (current repository) |
|---|---|
| ROM & metadata | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`; `output/phase-3a-external-tools/cdl-integration-run/metadata.json`, `ROM_ANALYSIS_REPORT.md` |
| Mapper/address model | `output/phase-3a-external-tools/cdl-integration-run/bank_map.json`; `output/analysis-run-v2/ghidra/extracted/image_mapping.json` |
| Static cross-bank resolution | `output/phase-3a-external-tools/cdl-integration-run/cross_bank_resolution.json` (S001–S021); `.../disassembly/code_analysis.json`, `fixed_bank_recursive.asm` |
| Ghidra exports | `output/analysis-run-v2/ghidra/export/ghidra_bank_functions.json`, `ghidra_bank_sites.json`, `ghidra_bank_overlays.json`, `ghidra_bank_summary.json`; existing decompiles `decompile_bank00_FUN_8001.c`, `decompile_bank08_FUN_92aa.c`, `decompile_bank12_FUN_b500.c`, `decompile_bank12_FUN_9edb.c`, `decompile_bank01_FUN_8650.c`, others |
| Extracted PRG | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` (262,144 B, SHA-256 `63db32ac…`) |
| Runtime trace | `output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson` (56,846 events: 45,213 EXEC, 11,581 mapper_write, 52 watchpoint), `bank_trace_summary.json`, `bank_trace_header.json`, `cross_bank_runtime_evidence.json` |
| Runtime state / RAM | `traces/runtime_state.json`; `traces/ram_frame_0240.bin`, `_0600.bin`, `_0960.bin`, `_1200.bin`; `mapper_writes.log`; `cpu_trace_*.txt` |
| PPU captures | `traces/nametable_frame_0240/0600/0960/1200.bin` (4096 B each), `chr_pattern_frame_*.bin` (8192 B each), `palette_frame_*.bin` (32 B each) |
| CDL capture & analysis | `output/phase-3a-external-tools/cdl/dizzy_session.cdl` (262,144 B, SHA-256 `cb253b85…`), `cdl/capture_log.txt`, `cdl_cdl_capture.lua`; `cdl-integration-run/cdl_analysis.json` |
| Screenshots | `output/analysis-run-v2/screenshots/fceux_frame_*.png` (frames 240, 360, 600, 720, 780, 900, 960, 1140, 1200 inspected) |
| Prior-phase context | `output/analysis-run/gameplay_findings.json`; `docs/phase-4/*`; `PHASE_2_FINAL_REPORT.md`; `docs/phase-1.5/*`; `docs/phase-3a/*` |

Full hashes and sizes are in `EVIDENCE_INDEX.md` §1.

### 2.2 Address model used

Every code/data location is given with **physical bank** and **CPU address** (plus PRG/file offsets where useful):

- Fixed bank: **physical bank 15**, CPU `$C000–$FFFF`, `prg_offset = 0x3C000 + (cpu − 0xC000)`, `file_offset = prg_offset + 0x10`.
- Switchable window: CPU `$8000–$BFFF` maps to the physical bank 0–14 selected by writing to the mapper register window (`$C000–$FFFF`); `prg_offset = bank*0x4000 + (cpu − $8000)`, `file_offset = prg_offset + 0x10`. The bus-conflict-safe helper `$D519` selects bank A by `STA $C00A,X` with X=A.
- **Flat Ghidra image caveat:** the default 32 KiB image maps bank 0 at `$8000–$BFFF`, so flat references to bank-8 `$8001/$80E7/$92AA/$90F9` or bank-1 `$BDD6` alias bank 0. Bank-qualified overlay addresses and runtime `active_bank` are preserved throughout; flat-space evidence is never sufficient for switchable-window routines.
- CPU RAM addresses are given as `$00xx`/`$03xx` etc.; PRG-ROM offsets appear as `0x0xxxx–0x3xxxx` and file offsets include the 16-byte NES 2.0 header.

### 2.3 Observation vs interpretation discipline

- Direct disassembly bytes, table bytes, and runtime trace/CDL/RAM/PPU values are labelled **OBSERVED**.
- Data-format semantics are **STRONGLY INFERRED** when the reconstructed format reproduces captured PPU bytes exactly (and corroborated by code); otherwise **INFERRED** or **UNKNOWN**.
- Derived emulation (re-executing existing fixed-bank decoder/loader routines over the existing PRG image) is labelled as derived static analysis (`EV20`), separate from captured runtime evidence; where derived output matches a captured PPU snapshot, the match itself is OBSERVED.
- Absence of a dense trace window is never treated as non-execution; CDL coverage over the whole session is reported separately.

### 2.4 Ghidra MCP use in this phase

No live Ghidra MCP session was started for Phase 5. Existing bank-aware Ghidra exports/decompilations were inspected read-only; where decompilation was truncated (e.g. `decompile_bank08_FUN_92aa.c` ends in an unreachable loop), raw byte disassembly from the existing PRG image was used instead. This avoids any further project-file timestamp side effects.

---

## 3. Candidate map evaluation and expansion

Starting candidates were evaluated from static bytes, existing exports and runtime evidence. Several initially separate-looking routines proved to belong to distinct subsystems.

| Starting candidate | Physical bank | Actual role found | Confidence | Key evidence |
|---|---|---|---|---|
| `$92AA` | 8 | Intro/transition screen loader + sprite-stripe/curtain loop; loads font CHR (`$FA45(1)`), inline tiles (`$DE1C(7/8)`), palette/clear stream (`$D98B $82A8`), two-nametable narration screen (`$F9EE`), then animates `$37=$12..$D4` calling `$8001` (or `$904D` if `$EB!=0`) | OBSERVED code/runtime; purpose STRONGLY INFERRED | CDL bank8 `$92AA–$93B8`; watchpoint `bank8_92b2` frame 619; mapper `$C012←8` at `$EF2B`; screenshots 720/780 |
| `$8001` | 8 | Per-band raster/PPU-address helper for the intro curtain, NOT a transition-animation copy of room loader. Waits on `$2002` bit6 (sprite-0 hit), uses `$37`, offset table `$80BE` and fixed tables `$FD00/$FE00`, writes `$2006/$2001` in timed loop | OBSERVED code/execution; effect STRONGLY INFERRED | CDL bank8 `$8001–$8090,$809E–$80BD`; tables read in CDL; symmetric PAL variant `$904D` unexecuted |
| `$904D` | 8 | PAL-like near-duplicate of `$8001` selected when `$EB!=0`; never executed in capture | INFERRED | CDL bank8 `$904D–$90F8` 0 code bytes; `$EB=0` in RAM/trace |
| `$8001` | 0 | **Distinct routine**: gameplay/room-session initial state setup; sets `$93=0`, `$9C=$A0`, `$9D=0`, `$A3=$B0`, clears state; calls `$DE1C(4)`, `$F908/$F920`, `$C19F`, `$F3AC`, `$DA92` | OBSERVED code/execution | `decompile_bank00_FUN_8001.c`; CDL bank0 `$8001–$8136`; `S010_EF3D` CONFIRMED bank 0; mapper flow |
| `$D98B` | 15 | PPU command-stream interpreter; used by 39 raw call-site hits for palette, nametable clear, HUD layout and palette streams | OBSERVED | Disassembly `$D98B–$DA59`; emulator outputs for `$82A8/$C18A/$D245/$C1D0`; CDL data reads of streams |
| `$FA45` | 15 | Table-driven CHR block loader using 18×4-byte table `$F9FD–$FA44` and bitstream decoder `$FA94`; called at `$92B9` with index 1 to load font CHR to `$1000` | OBSERVED | Disassembly `$FA45–$FA85`; emulated all 18 indices; stream `$892F–$904C` |
| `$DE1C` | 15 | Table-driven CHR block loader using 39×5-byte table `$DD59–$DE1B` and byte-RLE decoder `$DEBF`; loads gameplay CHR blocks (indices 0–4,6,7,8 used in observed path) | OBSERVED | Disassembly `$DE1C–$DE4B`; emulated indices 0–8; frame-960 CHR match |
| `$B500` | 12 | **Screen-specific**: Codemasters logo screen loop (frame 240); writes page-3 `$0300–$03FF` sprite records, nametable tiles from `$B8F5`, APU sweep tones; loops calling `$B67A` | STRONGLY INFERRED | Disassembly `$B500–$B679`; watchpoint `bank12_b500` frame 20; screenshot 240; CDL bank12 code |
| `$B7B4` | 12 | **Internal entry inside `$B67A–$B7FC`** (not a standalone function): sprite/record engine tail emitting 4-byte records into `$0300–$03FF`; called by `$B500` via `$B67A` | STRONGLY INFERRED | Disassembly `$B67A–$B7FC`; RAM frame 240 page-3 records; CDL bank12 `$B663–$B87C` |

**Expanded cluster (found by following the data flow):** fixed transition block `$EF14–$EF5C`; fixed HUD setup `$C19F`; fixed room renderer `$500–$C712` + helpers `$C88D/$C937/$C9C4` + exit scan `$C713`; fixed VRAM queue `$DA5A/$DA92`; fixed palette builder trampoline `$DF1E` → bank-1 `$BDD6`; bank-1 room script dispatch `$8650/$868F` and room-0 handlers `$9365/$93CA/$942F`; bank-0 `$8444/$882D/$888D/$8920/$83E9`; fixed per-frame dispatcher `$CFC6` and bank-8 renderers `$80E7/$90F9`; fixed helpers `$D3BD/$D3A1/$D3E5/$DD39/$D519/$C01A/$C100/$C042`; fixed NMI `$D427–$D518`.

---

## 4. Subsystem architecture and control flow

### 4.1 Transition initiation and control flow

**Observed flow from the captured session (frames 619–857):**

1. **Before the transition (frames ~1–618):** boot code runs bank-12 logo screen `$B500` (frame 20; screenshots 240) and title/menu screens (bank 12 `$9EDB` at `$EEEA`, bank 11 `$A127` at `$EF01`); title screen screenshot at frame 600. These screen-internal routines are outside this pilot, but their return path enters the fixed transition at `$EF14` when Start is pressed (input injected frames 620–623; trace frame labels carry a documented one-frame offset).
2. **`$EF14–$EF5C` (fixed bank 15):**
   - `$EF14 JSR $D3BD` resets PPU state (rendering off, `$09=0`, `$0100=0`, palette `$3F00=$0D`, `$11/$0F=0`, PPUADDR left at `$3EFF`).
   - `$EF1F LDA #0; $EF23 JSR $EFF0` requests song 0 (song-request API; Phase 4 CL05).
   - `$EF26 LDA #8; $EF28 STA $C012; $EF2B JSR $92AA` selects **bank 8** and calls the intro/curtain loader. Runtime mapper write `$C012←0x08` at `pc_sampled $EF2B`, frame 619 (`R01`).
   - `$EF2E LDA #0; $EF30 STA $C00A` restores **bank 0**; `$EF33–$EF35` clears `$8F` audio gate.
   - `$EF37 JSR $FF72`, `$EF3A JSR $D413` (fixed) reset per-room helper state; `$EF3D JSR $8001` (bank 0 game init, `S010` CONFIRMED); `$EF40 JSR $882D` (bank 0 object table init); `$EF43 JSR $C1E3` (fixed initial CHR blocks); `$EF46 JSR $C19F` (fixed HUD/palettes); `$EF49 LDA $93; $EF4B JSR $8444` (bank 0 room enter); `$EF58 LDA #4; $EF5A JSR $DE1C` (fixed final CHR patch).
3. **Main loop `$EF5D–$EFEF`:** waits for NMI sync (`$13` bit7), calls scroll streamer `$C9C4` at `$EF76`, bank-1 per-frame script dispatch `$8650` at `$EFA7` (bank 1 selected at `$EFA4`), gameplay helpers, then `$CFC6` at `$EFEA` and loops.
4. **Per-frame render dispatch `$CFC6–$CFF4`:** `BIT $2002; BVC $CFDB` checks sprite-0 flag bit6; if clear, saves bank ID from `$8000`, selects bank 8 via `STA $C012=8` (runtime `pc_sampled $CFE4` every frame from 858), calls `$80E7` when `$EB==0` (CDL-executed) or `$90F9` when `$EB!=0` (CDL 0), then restores the saved bank via `JMP $D519`. If sprite-0 flag is already set, it disables rendering (`STA $2001=0`), optionally sets `$0590=$98`, and returns.
5. **Room-to-room transitions (static, not exercised):** bank-0 `$839C–$83E9` detects exit conditions using camera/player positions and calls fixed `$C713` to scan the room's 3-byte `[position_16, room_id]` trigger list; `$83E9 STA $93` commits the new room id, runs `$CFC6`/`$D3BD`, and either dispatches special rooms `$7A–$7F` (stubs `$E190–$E350`) or jumps back into `$8444`/`$845E`. CDL code for `$C713` and `$83F2–$8443` is zero in the captured session, so this path is static-only (CL22, U06).

**Condition selecting `$8001` vs `$904D`:** inside `$92AA` at `$936E LDA $EB; BNE $9378`: `$EB==0` calls bank-8 `$8001`, `$EB!=0` calls bank-8 `$904D`. `$EB` is the timing/region flag produced by bank-9 `$BA89` at boot (Phase 4); it was 0 throughout this session. Similarly `$CFC6` selects `$80E7` vs `$90F9` on `$EB`. The pairs are structurally near-duplicate variants with different delay counts (CL30/U08); the observed screen/room path uses only `$8001` and `$80E7`.

**Synchronous vs split across frames:** the transition is **not** a single monolithic synchronous load. It is sequenced across frames by the `$92AA` loop (each iteration waits vblank/NMI `$13` and calls `$8001`, which itself waits on the sprite-0 flag) for about 225 frames (619→843); room rendering in `$C500` similarly spreads its column writes across several frames (frames 844–847) because each column ends with `$DA92` flush and the code executes inside frame time; CHR list loading continues through frames 851–856. The per-frame renderer `$80E7` is called once per main-loop iteration after the NMI sync. NMI itself independently performs palette backdrop write, VRAM queue flush, OAM DMA, scroll restore, and sound-bank dispatch (Phase 4).

### 4.2 Room selection and header/map/descriptor model

**Room pointer table (T01):** bank 1 `$8003–$8068`, 51 little-endian 16-bit pointers. Entry `i` points to a bank-1 header region for room id `$93=i`. Entries 0–49 run monotonically `$9FC6`→`$B930`; entry 50 (`$93=0x32`) points to `$8FD6` (special-case pointer; code at `$8485` checks `$93==$32`).

**Room 0 header (22 bytes, `$9FC6–$9FDB`), fields as decoded by `$C500`:**

| Byte | Value (room 0) | Stored to | Role |
|---|---|---|---|
| 0 | `0F` | `$4B` | Width in 4-tile map blocks (15 blocks = 60 tile columns) |
| 1–2 | `00 00` | `$91/$92` | Room anchor / spawn offset used in camera computation |
| 3–4 | `01 80` | `$5E/$5F` | Descriptor table base pointer (`$8001`) |
| 5–6 | `3C C7` | `$03DB/$03DC` | Transition-trigger list pointer #1 (`$C73C`) |
| 7–8 | `3F C7` | `$03DD/$03DE` | Transition-trigger list pointer #2 (`$C73F`) |
| 9 | `05` | `$1B` | Descriptor physical bank (5) |
| 10–11 | `AA B9` | `$BB/$BC` | Auxiliary pointer `$B9AA` (role unresolved, U01) |
| 12–13 | `80 B9` | `$CD/$CE` | Palette block pointer (`$B980`; `$BDD6` adds 3 → `$B983`) |
| 14–15 | `EE 9F` | `$BD/$BE` | Inline CHR copy list pointer (`$9FEE`) |
| 16–17 | `04 A0` | `$03BD/$03BE` | Encoded room description text pointer (`$A004`) |
| 18–19 | `DC 9F` | `$C9/$CA` | Auxiliary pointer `$9FDC` (18-byte subtable; role unresolved, U01) |
| 20–21 | `01 80` | `$50/$51` | Map stream base pointer (`$8001`, read in bank 2) |

Following the 22-byte header, room 0 contains: 18-byte subtable `$9FDC–$9FED`; inline CHR copy list `$9FEE–$A003`; encoded text `$A004–$A046` (block ends before room 1 header at `$A047`).

**Map grid (T07):** bank 2 `$8001–$805A` = 6 rows × 15 bytes. Row `r` base is `$8001 + r*$4B`; during rendering `$C937` reads map byte at `$22 = $52 + r*$4B`, where `$52` starts at `$50 + $4E` and advances every 4 rendered tile columns. CDL data flags in bank 2 are exactly six runs of 13 bytes (`$8002–$800E`, `$8011–$801D`, …, `$8059`) = columns 1..13 of each row, matching the camera positions reached in the session (initial camera `$9C=$00A0` → `$4E=1`, then scrolling to `$4E=13` at frame 1200).

**Descriptor records (T08):** bank 5 `$8001` onward, 17 bytes each; observed reachable extent `$8001–$86A4` (map byte values up to `0x63`). Bytes 0–15 are a 4×4 tile-index block; byte 16 is the attribute byte. `$C937` reads descriptor offsets `[phase, 4+phase, 8+phase, 12+phase]` where `phase = $54 & 3` — i.e., the four vertically stacked tiles of column `phase` in the 4×4 block — and writes byte 16 as the attribute value for that 4-tile-wide band.

**Rendering algorithm (CL07/CL26):**
- `$C500` computes start column `$4E` from camera and clamps it; sets `$4F=$20`, `$54/$55=$2000`, `$56/$57=$23C0`.
- 32 iterations: `JSR $C88D` (build one column into `$0100` queue), `JSR $DA92` (flush), `INC $54`. Every 4th iteration (`$54 & 3 == 0`): `INC $56`, `INC $52`, `INC $4E`.
- `$C88D` queues 6 one-byte attribute writes at `$23C0 + band*8 + attr_col` and a type-1 vertical write of 25 bytes (24 tiles + `$DF`) to PPU column address `$2000 + col`; `$C937` does the per-band map/descriptor fetches and bank switches (bank 2 for map read, descriptor bank via `$D519`).
- After 32 columns, `$C500` runs 32 iterations selecting bank 0 (`STA $C00A=0` at `$C674`) and calling `$8624`, `$8726`, `$C9C4`, `$DA92`.
- `$C6AC` writes marker tile `$D2` to `$59:$58` (`$2300` for room 0), then `$C1E3` reloads initial CHR blocks, the inline CHR list is processed (`$C6BA–$C6FF`), and `$DF1E` builds the palette.
- Subsequent scrolling uses `$C9C4`: `$5B` holds pending horizontal scroll delta; every 8th `$11` step one column is rendered at ring position `$4F` into nametable `$24` when `$4F>=0x20`, advancing `$4F/$52/$4E/$56/$57`. At frame 1060–1144 this yields 108 extra columns (`R07`).

### 4.3 Graphics data paths and custom formats

The ROM does **not** use a single graphics loader; the pilot found eight distinct formats/mechanisms (`GF01–GF08` in JSON):

| Format | Mechanism | Producer/table | Consumer | Where observed |
|---|---|---|---|---|
| **GF01** | `$D98B` PPU command stream | Streams in bank 8/fixed bank via caller pointers | `$D98B` | Palette/clear/HUD/sprite palettes (intro `$82A8`, `$C18A`, `$D245`, `$C1D0`) |
| **GF02** | `$DEBF` byte-oriented 16-byte tile-row RLE | Tables T12 (`$DE1C`) and room T05 inline CHR list | `$DEBF` | Gameplay CHR blocks (bank 7), room object CHR blocks (bank 3), intro tiles (bank 8/bank 1) |
| **GF03** | `$FA94` bit-packed 16-byte-unit stream | Table T11 (`$FA45`) and `$F9EE/$FA86` | `$FA94` | Intro font tiles `$892F→$1000`; intro two-nametable narration `$82DC→$2000` |
| **GF04** | Room header / map grid / 4×4 block descriptor | Bank 1 headers, bank 2 map, descriptor bank 5 | `$C500/$C88D/$C937/$C9C4` | Room 0 playfield; reproduced frame-960 nametable |
| **GF05** | `$FA45` 4-byte record | Fixed table `$F9FD–$FA44` (18) | `$FA45` | Intro font; other UI screens |
| **GF06** | `$DE1C` 5-byte record | Fixed table `$DD59–$DE1B` (39) | `$DE1C` | Gameplay CHR blocks |
| **GF07** | VRAM queue command format | `$0100` buffer; `$DA5A` append / direct | `$DA92` flush | Room column writes, palette/CHR reads |
| **GF08** | Room inline CHR copy list | Room header `$BD/$BE` (`$9FEE` for room 0) | `$C6BA–$C6FF` | Room 0 bulk tiles from bank 7 |

**Distinct BG/sprites/palettes/nametable/attributes paths:**
- **Background tiles/CHR-RAM** come from (a) room inline CHR list → `$DEBF` (bank 7 bulk room tiles), (b) `$DE1C` indices 0–4/6/7/8, (c) `$FA45(1)` intro font tiles, (d) bank-3 object/HUD tile blocks via `$888D/$8920`, (e) `$DE1C(4)` final 2-tile patch.
- **Nametable/layout** comes from (a) room map/descriptor streamer (`$C88D/$C937` into NT0 and ring NT1), (b) `$F9EE/$FA86` compressed two-nametable narration screen during `$92AA`, (c) `$D98B` direct tile writes for HUD (`$D245`), clear (`$C18A`, `$82A8`).
- **Attributes** are produced per 4×4 descriptor byte (`$C937` → queue attribute writes) for the room playfield, and via `$D98B` streams for HUD/intro screens.
- **Palettes** have three sources: `$92AA` early palette writes (`$D98B $82A8`), `$C19F` sprite palette stream (`$D98B $C1D0`), and the room palette builder (`$BDD6` via `$DF1E`) writing `$3F1D-$3F1F` and `$3F00-$3F0F`; per-frame `$80E7` rewrites `$3F00-$3F0F` from the `$DB-$EA` shadow and NMI writes `$3F00=$DB`.
- **Sprites/OAM** are prepared in page `$0200` (sprite-0 record set by `$D3E5`; HUD 2×2 sprite groups by `$C042`; entity/player update code), copied by `$4014=2` DMA (`$DD39`/`$DD3E`/`$DD49`/NMI), and synchronized to scanlines through the `$2002` sprite-0 hit flag consumed by `$8001` (curtain) and `$80E7` (playfield).

### 4.4 Palette, OAM and per-frame PPU update path

- **Room palette build (CL11/CL28):** `$C500` stores the palette block pointer `$B980` in `$CD/$CE`. After the inline CHR list, `$C702 JSR $DF1E` selects bank 1, calls `$BDD6`, then restores bank 0. `$BDD6`:
  - computes `$60 = 13*$03CD` (`$03CD` = 0/1/2 set by NMI from timer `$03D4` thresholds `$A0/$C8/$E1`),
  - queues a 3-byte write to PPU `$3F1D-$3F1F` from `$B980-$B982` (`10 3C 20`),
  - adds 3 to `$CD` (leaving `$CD=$83,$CE=$B9`, matching RAM frame 960),
  - expands the 13-byte variant at `$B983 + 13*$03CD` (backdrop byte + 12 colours, backdrop repeated in each 4-byte group) into `$0183–$0192`, copies it to `$DB-$EA`, and queues a 16-byte write to `$3F00-$3F0F`.
  - Emulation for `$03CD=0,1,2` produced variant palettes `$DB-$EA`: `t=0: 0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10` (matches frame-960 capture `$3F00-$3F0F`), `t=1: 0D 01 16 06 …`, `t=2: 0D 0D 16 06 …`.
- **HUD/sprite palettes:** `$C19F` runs before `$8444`; `$C1D0` writes `$3F10-$3F1F` = `0D 0D 10 20 0D 0D 15 26 0D 06 16 26 0D 0D 10 23`. At frame 960, 5 entries differ from this (offsets +9,+10,+11,+14,+15) and from `$BDD6`'s `$3F1D-$3F1F` write; the later writer is untraced (U02/I06).
- **Per-frame renderer `$80E7` (NTSC; `$EB=0`):** waits on `$2002` bit6 (sprite-0 hit at Y=$BF set by `$C19F`/`$D3E5`), disables rendering, performs timed palette writes (`$3F02=$16,$3F03=$26`, `$3F00=$0D,$3F01=$06`, `$3F05=$29,$3F06=$19,$3F07=$26`), sets PPUADDR `$0720`, PPUMASK `$08`, PPUCTRL `$93`, scroll 0, calls `$C01A` and `$C100`, restores/clears PPUMASK and PPUCTRL, then writes `$3F00=$0D` plus `$DC-$EA` to `$3F01-$3F0F`, sets PPUMASK `$10`, PPUCTRL `$07`, and returns. Frame-960 background palette matches the final shadow write exactly. `$90F9` is the `$EB!=0` mirror (unexecuted; CDL 0).
- **NMI `$D427–$D518`:** writes `$3F00=$DB`, flushes the VRAM queue (`$DA92`), handles optional queue/score field updates (`$49/$58/$59/$5A`), restores PPUMASK `$08`/PPUCTRL `$07`, sets scroll `$2005` from `$11/$0F`, does OAM DMA (`$4014=2`), toggles pause `$F209`, updates timer `$03D4`/`$03CD`, clears OAM tail (`$DD49`), calls `$F374`, reads controller `$FF97`, delays `$FC90($EB)`, then performs the Phase-4 sound bank-8 dispatch at `$D4E9–$D518`.
- **VRAM queue (GF07):** records `[optional 0x01][hi][lo][len][data…]`; type-1 sets PPUCTRL `($09^4)|$80` (vertical increment when `$09=0`), restores `$09|$80`; buffer at `$0100`, write index `$14`, reset by `$DA92`.

### 4.5 Physical bank roles observed in the pipeline

| Physical bank | Observed role in this subsystem | Code/data evidence |
|---|---|---|
| 0 | Game init `$8001`, room enter `$8444`, object table init `$882D`, object sprite init `$888D/$8920`, room-change commit `$83E9`, room-exit checks `$839C/$83CA` | CDL bank0 code 1813 B, data 63 B |
| 1 | Room pointer table, room headers, script table `$86CE`, handler tables `$9F8C/$9FA9`, handlers `$9365/$93CA/$942F`, palette builder `$BDD6`, palette block `$B980`, CHR block `$9578` | CDL bank1 code 468 B, data 124 B |
| 2 | Room map grids (room 0 at `$8001`) | CDL code 0, data 78 B (six 13-byte runs) |
| 3 | Room object/HUD 4-tile CHR blocks (`$8004`, `$8613`) | CDL code 0, data 62 B (8 + 54) |
| 5 | Room 4×4 block descriptors (`$8001–$86A4`) | CDL code 0, data 776 B |
| 7 | Bulk gameplay CHR tiles (`$8001`, `$8C5B`, `$8ED6`, `$957C`, `$9CD7`, `$9D15`, `$B563`, `$9578`) | CDL code 0, data 6288 B |
| 8 | Intro/curtain loader `$92AA`, curtain helpers `$8001/$904D`, per-frame renderers `$80E7/$90F9`, transition streams `$82A8–$904C`, `$80BE` table, sound driver `$93A2+` | CDL code 1687 B, data 3808 B |
| 12 | Codemasters logo screen `$B500`, internal `$B7B4` helper `$B67A–$B7FC`, metasprite builder `$B7FD–$B87C` (screen-specific) | CDL code 2379 B, data 3199 B |
| 15 | Fixed transition entry, room renderer `$C500/$C88D/$C937/$C9C4`, HUD/palette setup `$C19F`, decoder/loader platforms `$D98B/$DA5A/$DA92/$DD59/$DE1C/$DEBF/$F9FD/$FA45/$FA94`, NMI, OAM/PPU helpers, palette trampoline `$DF1E`, curtain tables `$FD00–$FEFF` | CDL code 4394 B, data 1375 B |

---

## 5. Function-by-function analysis

Full machine-readable records (addresses, offsets, responsibilities, callers, runtime/CDL evidence, confidence, open questions) are in `semantic_model.json` (`functions`). Summary:

| Function ID | Bank | CPU range | Role | Confidence | Runtime evidence |
|---|---|---|---|---|---|
| `fn_transition_entry` | 15 | `$EF14–$EF5C` | New-game transition sequencing | OBSERVED (runtime) | R01, R02, R03 |
| `fn_main_loop_scene_update` | 15 | `$EF5D–$EFEF` | Main loop: NMI sync, scroll streamer, script dispatch, frame render | OBSERVED | R06, R07 |
| `fn_scene_frame_dispatch` | 15 | `$CFC6–$CFF4` | Per-frame bank-8 renderer dispatch (`$80E7`/`$90F9` on `$EB`) | OBSERVED | R06 |
| `fn_select_bank_bus_safe` | 15 | `$D519–$D51D` | `TAX; STA $C00A,X` bank select | OBSERVED | R01/R03/R05/R06 |
| `fn_ppu_command_stream_decoder` | 15 | `$D98B–$DA59` | D98B PPU command interpreter | OBSERVED | R02, R09, R11 |
| `fn_vram_queue_append` | 15 | `$DA5A–$DA91` | Append queue record to `$0100` | OBSERVED | R05, R09 |
| `fn_vram_queue_flush` | 15 | `$DA92–$DAF3` | Flush/reset `$0100` queue to PPU | OBSERVED | R03, R09 |
| `fn_fa45_table_chr_block_loader` | 15 | `$FA45–$FA85` | 18-entry table CHR block loader | OBSERVED | R02 |
| `fn_fa86_nametable_block_entry` | 15 | `$FA86–$FA93` | Set PPUADDR `$2000`, fall into `$FA94` | OBSERVED | R02 |
| `fn_fa94_bitstream_block_decoder` | 15 | `$FA94–$FBDB` | Bit-packed 16-byte-unit decoder | OBSERVED (output) | R02, R10 |
| `fn_f9ee_intro_nametable_trampoline` | 15 | `$F9EE–$F9F4` | `LDX #$DC; LDY #$82; JMP $FA86` | OBSERVED | R02 |
| `fn_de1c_table_chr_block_loader` | 15 | `$DE1C–$DE4B` | 39-entry table CHR block loader | OBSERVED | R02, R03, R05, R07 |
| `fn_debf_tile_rle_decoder` | 15 | `$DEBF–$DF1D` | 16-byte tile RLE decoder | OBSERVED | R02, R09, R10 |
| `fn_dea2_banked_chr_copy` | 15 | `$DEA2–$DEBA` | Bank-`$19` wrapper for `$DEBF` (region 0) | OBSERVED | R05, R06 |
| `fn_df1e_palette_trampoline` | 15 | `$DF1E–$DF2B` | Select bank 1, call `$BDD6`, restore bank 0 | OBSERVED | R05 |
| `fn_c1e3_load_initial_chr_blocks` | 15 | `$C1E3–$C1FE` | Call `$DE1C(0..3)` | OBSERVED | R03, R10 |
| `fn_c19f_hud_palette_setup` | 15 | `$C19F–$C1CF` | OAM clear, NT clear/HUD layout, sprite palettes, sprite-0 Y | OBSERVED | R09, R11 |
| `fn_room_header_parse_and_render` | 15 | `$C500–$C712` | Room header parse, 32-column render, second loop, marker, CHR list, palette | OBSERVED | R03, R04, R05, R09 |
| `fn_room_column_queue_builder` | 15 | `$C88D–$C936` | Build one room column into queue | OBSERVED | R03, R04, R07 |
| `fn_room_block_descriptor_fetch` | 15 | `$C937–$C9C3` | Per-band map/descriptor fetch/queue | OBSERVED | R03, R07, R09 |
| `fn_room_scroll_streamer` | 15 | `$C9C4–$CB59` | Per-frame column streaming for scroll | OBSERVED (fwd) | R06, R07 |
| `fn_room_transition_table_scan` | 15 | `$C713–$C73B` | Scan 3-byte exit triggers vs camera | OBSERVED (static) | — |
| `fn_room_script_lookup` | 15 | `$F883–$F8E5` | Scan room script table, call bank-1 `$868F` | OBSERVED | R03 |
| `fn_room_palette_builder_bank1` | 1 | `$BDD6–$BE6D` | Build `$DB-$EA`, queue palette writes | OBSERVED | R05, R11 |
| `fn_hud_scroll_split_helper_a` | 15 | `$C01A–$C041` | Timed helper during split | OBSERVED (structure) | R06 |
| `fn_hud_sprite_x_fixup` | 15 | `$C100–$C13E` | HUD sprite X fixup with delay | OBSERVED (structure) | R06 |
| `fn_hud_sprite_oam_builder` | 15 | `$C042–$C0AE` | Build 4 HUD 2×2 sprite OAM groups | OBSERVED | R06, R09 |
| `fn_nmi_handler` | 15 | `$D427–$D518` | NMI PPU/palette/queue/OAM/scroll + sound dispatch | OBSERVED | R06 |
| `fn_d3bd_reset_ppu_state` | 15 | `$D3BD–$D3E4` | Rendering off, palette `$3F00=0D`, clear scroll | OBSERVED | R03 |
| `fn_d3a1_apply_ppu_shadows` | 15 | `$D3A1–$D3BC` | Apply `$11/$0F` scroll and `$07/$08` shadows | OBSERVED | R06 |
| `fn_d3e5_set_sprite0` | 15 | `$D3E5–$D3F3` | Set sprite-0 Y record | OBSERVED | R02, R09 |
| `fn_oam_clear_and_dma` | 15 | `$DD39–$DD58` | Clear OAM shadow + DMA `$4014=2` | OBSERVED | R06, R09 |
| `fn_game_init_bank0` | 0 | `$8001–$812F` | Game/room-session initial state + calls | OBSERVED | R03, R04 |
| `fn_room_change_commit_bank0` | 0 | `$83E9–$8443` | Commit new room id, special room dispatch | OBSERVED (static) | — |
| `fn_room_enter_bank0` | 0 | `$8444–$852C` | Room enter: song, script, header/render, object setup | OBSERVED | R03–R06 |
| `fn_room_table_init_bank0` | 0 | `$882D–$888C` | Copy 65 object records, clear arrays, tail `DE1C(6)` | OBSERVED | R03–R05 |
| `fn_room_object_setup_bank0` | 0 | `$888D–$891F` | Room/HUD object tile + parameter setup | OBSERVED | R05, R06, R09 |
| `fn_room_object_tile_copy_bank0` | 0 | `$8920–$8965` | Copy 4-tile bank-3 block, store slot params | OBSERVED | R05, R06 |
| `fn_room_script_dispatch_bank1` | 1 | `$8650–$86CD` | Per-frame/init room script dispatch | OBSERVED | R03, R06 |
| `fn_room_frame_handler_a_bank1` | 1 | `$9365–$93C9` | Room-0 per-frame handler A | OBSERVED (structure) | R06 |
| `fn_room_frame_handler_b_bank1` | 1 | `$93CA–$942E` | Room-0 per-frame handler B | OBSERVED (structure) | R06 |
| `fn_room_init_handler_b_bank1` | 1 | `$942F–$9453` | Room-0 init handler B | OBSERVED (structure) | R03 |
| `fn_logo_screen_bank12` | 12 | `$B500–$B679` | Codemasters logo screen loop | STRONGLY INFERRED | R13 |
| `fn_logo_sprite_anim_helper_bank12` | 12 | `$B67A–$B7FC` | Logo sprite-record builder; `$B7B4` internal entry | STRONGLY INFERRED | R13 |
| `fn_logo_sprite_builder_bank12` | 12 | `$B7FD–$B87C` | Metasprite record builder | INFERRED | R13 |
| `fn_playfield_frame_renderer_ntsc` | 8 | `$80E7–$82A7` | Per-frame playfield/HUD renderer (`$EB==0`) | STRONGLY INFERRED | R06, R09, R11 |
| `fn_playfield_frame_renderer_pal` | 8 | `$90F9–$92A9` | PAL-like variant (`$EB!=0`) | INFERRED | — |
| `fn_intro_curtain_loader` | 8 | `$92AA–$93A1` | Intro/narration loader + curtain loop | OBSERVED | R01, R02 |
| `fn_curtain_raster_helper_ntsc` | 8 | `$8001–$80BD` | Per-band raster helper (`$EB==0`) | OBSERVED | R02 |
| `fn_curtain_raster_helper_pal` | 8 | `$904D–$90F8` | PAL-like variant (`$EB!=0`) | INFERRED | — |

### 5.1 Selected function notes

- **`fn_intro_curtain_loader` (`$92AA–$93A1`, bank 8):** sets `$8F=1`, `$DB=0x0D`; waits vblank; calls `$FA45(1)` (A=1), `$DE1C(7)`, clears PPU `$2000–$2FFF` with 4096 zero writes, `$DE1C(8)`; waits vblank; `$D98B($82A8)`; waits vblank; `$F9EE`; `$DD39` OAM clear+DMA; sets `$37=$12`, `$D3E5`, `$DD3E` DMA; sets `$9A=1,$8E=0,$3C=0x14`; enters rendering loop. The loop waits `$13`, disables rendering (`$2001=0`), clears PPUCTRL bit0, sets `$2000/$09=$07`, waits `$13`, restores `$2001=$08`, then each iteration waits `$13`, calls `$FC8D` twice, increments `$37` (skipping `$77`), calls `$D3E5`, fills OAM `$0208–$023F` with tile-1 sprites at Y=`$37`, and calls `$8001` (`$EB==0`) or `$904D` (`$EB!=0`), looping while `$37 < $D4`; then sets `$3C=$FF`, waits vblank, delays `$32`, decrements `$3C` while `$0D==0`, waits vblank, and tail-jumps `$3BD`.
- **`fn_room_header_parse_and_render` (`$C500–$C712`):** parses header and computes `$1E = old camera+anchor`, updates camera from anchor, stores header fields into `$4B,$5E/$5F,$03DB-$03DE,$1B,$BB/$BC,$CD/$CE,$BD/$BE,$03BD/$03BE,$C9/$CA,$50/$51`. The renderer's exact queue writes were emulated/derived and matched the captured nametable (CL08).
- **`fn_room_palette_builder_bank1` (`$BDD6–$BE6D`):** emulation outputs `$DB-$EA` and queue buffer bytes exactly; `$CD` left at `$B983` matches RAM frame 960.
- **`fn_playfield_frame_renderer_ntsc` (`$80E7–$82A7`):** the entry and exit PPU writes were code-traced; note that Ghidra export's `body_size` 431 does not match its own inclusive range (449) — see I03.

---

## 6. Data and state reconstruction

### 6.1 RAM state key to the room/graphics pipeline (values at frames 960/1200 unless noted)

| Address | Field | 960 | 1200 | Role / writes |
|---|---|---|---|---|
| `$0093` | room id | `00` | `00` | Set by `$8001`/`$83E9`; indexes T01, `$899A`, script/object scans |
| `$0091–$0092` | room anchor | `00 00` | `00 00` | Header bytes 1–2; camera computation in `$C500` |
| `$009C–$009D` | camera X (16-bit) | `A0 00` | `2A 01` | Set to `$00A0` by `$8001`; updated by scroll/room logic; `$8001` initial `$9C=0xA0` explains `$4E` start=1 |
| `$00A2–$00A3` | player screen X/Y | `80 B0` | `80 B0` | `$8001` sets `$A3=0xB0`; used by exit triggers (`$A3>=0xBE`) and `$83E9` |
| `$004B` | room width (4-tile blocks) | `0F` | `0F` | Header byte 0; map row stride |
| `$0050–$0051` | map base pointer | `01 80` | `01 80` | Header bytes 20–21 (`$8001` bank 2) |
| `$0052–$0053` | map cursor pointer | `0A 80` | `0E 80` | Starts `$50/$51+$4E`; advances every 4 rendered columns |
| `$004E` | map column index | `09` | `0D` | Start=1 + 8 initial increments; 4 more during scroll |
| `$004F` | ring column index | `20` | `31` | Initial 0x20; increments/wraps in ring |
| `$0054–$0055` | PPU column dest | `20 20` | `11 24` | Low/high address; high `$24` after ring wrap |
| `$0056–$0057` | PPU attribute dest | `C8 23` | `C4 27` | Low/high attribute address |
| `$005E–$005F` | descriptor base pointer | `01 80` | `01 80` | Header bytes 3–4; bank in `$1B` |
| `$001B` | descriptor bank | `05` | `05` | Header byte 9 |
| `$00BD–$00BE` | CHR list pointer | `EE 9F` | `EE 9F` | Header bytes 14–15 |
| `$00CD–$00CE` | palette block pointer | `83 B9` | `83 B9` | Header bytes 12–13 + 3 after `$BDD6` |
| `$03BD–$03BE` | room text pointer | `04 A0` | `04 A0` | Header bytes 16–17 (`$A004`) |
| `$03DB–$03DE` | exit trigger pointers | `3C C7 3F C7` | same | Header bytes 5–8 (`$C73C/$C73F`) |
| `$00BB–$00BC` | aux pointer | `AA B9` | `AA B9` | Header bytes 10–11 (role UNKNOWN, U01) |
| `$00C9–$00CA` | aux pointer | `DC 9F` | `DC 9F` | Header bytes 18–19 (role UNKNOWN, U01) |
| `$00DB–$00EA` | BG palette shadow (16 B) | `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10` | same | `$DB` backdrop; `$BDD6` builds; NMI/`$80E7` apply |
| `$0100–$01FF` | VRAM queue buffer | queue records present | queue records present | `$14` write index; `$DA5A` append / `$DA92` flush |
| `$0200–$02FF` | OAM shadow | records incl. sprite0 Y=$BF | records | DMA `$4014=2`; HUD/entity/player records |
| `$03CD` | palette variant selector | `00` | `00` | From NMI `$03D4` timer thresholds |
| `$03D4` | palette timer | `00` | `00` (or low value) | Incremented by NMI; selects `$03CD` |
| `$0037` | curtain Y | `00` | `00` | `$12`→`$D4` during `$92AA` |
| `$003C` | curtain wait countdown | `00` | `00` | `$14` then `$FF` during curtain wait |
| `$05CD–$0711` | room object RAM table | copied entries | copied | 65×5 bytes copied from `$F599` by `$882D` |
| `$0592–$05CC` | room/HUD slot state | `$0592=[0,1,2,3]`; params at `+20` = `64 00 28 04 09` | same | `$888D/$8920` init; `$C042` reads `$0592` |
| `$0712–$0773` | visited-room bitmap | `$0712=01` | same | `$F8E6` sets bits; `$C200` selects index |

### 6.2 ROM tables and data blocks

All 14 tables (T01–T14) and 20 ROM data locations (D30–D49) are listed with exact inclusive ranges and offsets in `semantic_model.json` and `EVIDENCE_INDEX.md` §2. Highlights:
- **T01** bank1 `$8003–$8068` (51×2); **T02** bank1 `$86CE–$8AB1` (332×3); **T03/T04** bank1 `$9F8C–$9FA5`, `$9FA9–$9FC2` (13×2 each); **T05** room0 block `$9FC6–$A046`; **T06** palette block `$B980–$B9A9`; **T07** room0 map `$8001–$805A` (bank2); **T08** descriptors bank5 `$8001–$86A4`; **T09** `$80BE–$80E6` (bank8); **T10** `$FD00–$FEFF` (fixed); **T11** `$F9FD–$FA44` (18×4); **T12** `$DD59–$DE1B` (39×5); **T13** object table `$F599–$F81D` (65 copied records with 65th overlapping fixed code); **T14** `$C200–$C2FF`.
- **CHR source blocks:** bank7 `$8001–$8B3D`, `$8C5B–$8ED5`, `$8ED6–$95D4`, `$957C–$97B6`, `$9CD7–$9D50`, `$9D15–$9D50`, `$B563–$B6DE`, `$9578–$957B`; bank3 `$8004–$800B`, `$8613–$8648`; bank1 `$9578–$9587`; bank8 `$892B–$892E`.
- **Transition stream blocks (bank 8):** `$82A8–$82DB` (D98B, 52 B), `$82DC–$892A` (FA94, 1615 B), `$892B–$892E` (DEBF, 4 B), `$892F–$904C` (FA94 font, 1822 B); together 3493 B = CDL data count for `$82A8–$904C`.

---

## 7. Runtime correlation

### 7.1 Frame timeline (observed mapper writes, watchpoints and CDL)

| Frames | Event | Evidence |
|---|---|---|
| 20 | Logo screen `$B500` executes in bank 12; watchpoints `bank11_bbb6` and `bank12_b500`; screenshot 240 shows Codemasters logo | R13 |
| 600 | Title screen; `$EB=0`, `$9C=$3C`; song 1 playing (Phase 4) | R08, EV12 |
| 619 | Start returns to fixed `$EF14`; mapper `$C00A←0 pc $EEF3`; then `$C012←8 pc $EF2B` (transition selects bank 8); watchpoint `bank8_92b2` first hit | R01 |
| 619–843 | `$92AA` runs: bank-8 CDL code `$92AA–$93B8`, `$8001–$80BD`; bank-8 data `$82A8–$904C`; watchpoint hits at `$92B2` (capped 50); screenshots 720/780 show narration text | R02 |
| 844–847 | Room header/render: `$C00B←1 pc $F888` (script lookup), `$C00B←1 pc $C505` (header); 192 pairs `$C00C←2 pc $C90E` and `$C00F←5 pc $D51D` (32 columns × 6 bands); frame 847 32× `$C00A←0 pc $C674` | R03, R04 |
| 851–855 | CHR list processing: 5× `$C00B←1 pc $C6C7`; frame 855 `$C00B←1 pc $DF23` and `$C00A←0 pc $DF2B` (palette builder `$BDD6`) | R05 |
| 856 | 5× `$C00D←3 pc $D51D` (bank 3 object/HUD tile copies from `$888D/$8920`); `$C00A←0 pc $C712` | R05 |
| 858–1199 | Main loop per-frame: `$C012←8 pc $CFE4` (342 times) for `$80E7`; `$C00A←0 pc $F4B7`; CDL bank8 `$80E7–$82A7` executed, `$90F9` zero | R06 |
| 960 / 1200 | RAM snapshots confirm room/scroll/palette state; PPU captures confirm nametable/CHR/palette reconstruction | R08–R11 |
| 1060–1144 | Right input: 108 additional `$C90E/$D51D` pairs (18 columns × 6 bands) | R07 |

### 7.2 CDL coverage and data-bank proof

CDL totals: fixed bank 15 code 4,394 B / data 1,375 B; bank 0 code 1,813 / data 63; bank 1 code 468 / data 124; bank 2 code 0 / data 78; bank 3 code 0 / data 62; bank 5 code 0 / data 776; bank 7 code 0 / data 6,288; bank 8 code 1,687 / data 3,808. The data-only banks 2, 3, 5, 7 exactly correspond to the room map, object CHR blocks, descriptors and bulk CHR blocks, proving those regions were read as data during the session. CDL code ranges confirm execution of `$92AA–$93B8`, `$8001–$8090/$809E–$80BD`, `$C500–$C712` (multiple blocks), `$C88D–$C9CE`, `$C1E3–$C1FE`, `$C19F–$C1CF`, `$BDD6–$BE6D`, bank-0 `$8001–$8136`, `$8444–$852C`, `$882D–$8925`, `$888D–$8965`, bank-8 `$80E7–$81ED`, `$8200–$82A7`, and bank-1 handlers `$9365–$9423`. CDL also shows zero code for `$904D–$90F8`, `$90F9–$92A9`, `$C713–$C73B`, and bank-0 `$83F2–$8443` — matching the `$EB==0` NTSC session and the fact that no room change occurred.

**Dense trace limitation (R14):** dense EXEC windows exist only at frames 1, 19–22, 620, 900, 1060 (2,000 instructions each). Frame 620's window shows bank-8 PCs `$92B2–$93EC` (polling loop/tail only; `$92AA` entry is outside the 2,000-instruction window); frames 900/1060 show bank-8 sound-driver PCs `$93A2–$97DA`, not the renderer body. Room-load PCs (`$C500/$C88D/$C937/$BDD6/$80E7`) are therefore correlated through mapper writes + CDL + captured RAM/PPU state rather than dense PC windows.

### 7.3 PPU capture verification (frame 960)

- **Nametable (R09):** derived reconstruction from `$9FC6`/`$8001` map/`$8001` descriptors + `$C18A` clear + `$D245` HUD + `$C6AC` marker matches the captured 4096-byte capture: NT0 rows 0–23 **768/768** tiles, attributes **64/64**; `$2000–$27FF` **2041/2048** bytes; the 7 differences are `$2300=$D2` (marker written by `$C6AC`) and 6 HUD cells `$2765–$2768,$2777–$2778` later modified at runtime; `$2800–$2FFF` mirrors `$2000–$27FF` exactly.
- **CHR-RAM (R10):** 14 decoded blocks cover `$0000–$0EAF`, `$0AF0–$0B8F`, `$0CF0–$0D6F`, `$1000–$1FFF` (with overlaps) = 7,616 bytes; **7,616/7,616** match the capture; uncovered ranges `$07F0–$07FF`, `$0A90–$0AEF`, `$0C90–$0CEF`, `$0EB0–$0FFF`, `$1D00–$1D1F` (576 bytes) retain prior-screen data.
- **Palette (R11):** `$3F00–$3F0F` = `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`, matching `$DB–$EA` (with `$DB=0D`) and the `$80E7` shadow write; `$3F10–$3F1F` differs from `$C1D0` in 5 entries (offsets +9,+10,+11,+14,+15).
- **OAM:** frame-960 `$0200` page contains sprite-0 Y=`$BF`, HUD 2×2 groups using tiles `$D7–$E6`, player/entity sprites, and room-0 object tiles `$E7–$EA` matching the bank-3 blocks loaded by `$888D/$8920`.

---

## 8. End-to-end reconstructed example: room 0

### 8.1 Path from ROM data to PPU memory

1. **Transition → room load:** frame 619 `$EF2B` → bank 8 `$92AA` (intro/curtain screen, frames 619–843) → frame 844 `$EF3D` bank-0 `$8001` sets `$93=0`, `$9C=$A0`, `$9D=0`, `$A3=$B0`, calls `$C19F` (clears both nametables to `$DF`, writes HUD layout/attributes to `$2700–$279F` and `$27F0–$27FF`, sets sprite palettes, sets sprite-0 Y). `$EF40` bank-0 `$882D` copies 65 object records from `$F599`, clears arrays and tail-calls `$DE1C(6)` (bank1 `$9578` 2 tiles → `$0800`). `$EF43` `$C1E3` loads `$DE1C(0..3)`.
2. **Room enter `$EF4B` → bank-0 `$8444`:** `$EFF0` requests song for room 0 (`$899A[0]=0x0B`); `$F883` scans room script table (room-0 entries `[00 02 0B]`, `[00 03 0B]`) and dispatches handlers (`$9365`, `$93CA` per-frame; `$942F` init); `$84EC JSR $C500`.
3. **`$C500` header parse:** reads pointer T01[0]=`$9FC6`; stores room state; `$4B=0F`; descriptor ptr `$8001` bank 5; map ptr `$8001`; CHR list `$9FEE`; palette `$B980`→`$B983`; text `$A004`; exit lists `$C73C/$C73F`. Camera `$9C=$00A0` gives initial `$4E`: `($9C>>5)=5`, `5-4=1`, `+8=9 < $4B(15)`, `-8=1`, so `$52=$8001+1=$8002`.
4. **Initial 32-column render (frames 844–847):** for screen column `c=0..31`, map column `k = 1+(c>>2)`, phase `p=c&3`, attr column `a=c>>2`:
   - for band `r=0..5`: map byte `M=bank2[$8001 + r*15 + k]`; descriptor `D=bank5[$8001 + M*17]`; tile bytes for rows `4r+q` = `D[p+4q]` (`q=0..3`); attribute byte at `$23C0 + r*8 + a` = `D[16]`.
   - queue type-1 write of 24 tiles + `$DF` to PPU `$2000+c` (increment 32), attributes as above, flush via `$DA92`.
   - Room 0 map bytes (90 B): `5F 1B 27 1B 27 1B 27 1B 27 1B 27 1B 27 1B 60 | 3F 1C 1D 1C 1D 1C 2F 03 03 04 1C 1D 1C 1D 37 | … | 3B 38 12 13 2D 2E 15 1E 1F 12 13 10 11 33 63` (row separators shown as `|`).
   - The first rendered row (`c=0..31`) is `79 7A 7A 7A 79 BF BF BF …`, exactly matching the captured nametable row 0.
5. **Second pass / markers / CHR list / palette (frames 847–855):** 32× bank-0 calls (`$8624/$8726/$C9C4/$DA92`); marker `$D2` written to `$2300` (`$C6AC`); `$C1E3` reload; inline CHR list `$9FEE`: 208 tiles bank7 `$8001-$8B3D` → `$1000-$1CFF`, then 4 tiles bank7 `$9CD7-$9D14` → `$0CF0`, 4 tiles `$9D15-$9D50` → `$0D30`, 26 tiles bank7 `$B563-$B6DE` → `$0AF0-$0B8F`; `$DF1E` → `$BDD6` builds palette `$DB-$EA` and queues `$3F00-$3F0F` and `$3F1D-$3F1F`.
6. **`$C19F` HUD stream:** `$D98B($C18A)` fills `$2000-$27FF` with `$DF`; `$D98B($D245)` writes 176 bytes: `$2700-$279F` (160 bytes, HUD rows 24–28 of nametable 1) and `$27F0-$27FF` (16 attribute bytes); `$D98B($C1D0)` writes `$3F10-$3F1F`; `$D3E5` sets sprite-0 Y=`$BF`.
7. **Bank-0 `$8001`/`$8444` environment:** `$8001` sets `$93=0`, camera `$9C=$A0`, `$A3=$B0`, calls `$DE1C(4)` (bank7 `$9578` → `$0800`), `$C19F`, `$F3AC`, `$DA92`; `$882D` and `$C1E3` run as above; `$888D/$8920` copy bank3 `$8004` 4 tiles → `$0D70/$0DB0/$0DF0/$0E30` (tiles `$D7–$E6`) and room-0 entry 9 bank3 `$8613` → `$0E70` (tiles `$E7–$EA`), writing `$059B` params.
8. **Post-load:** `$EF5A $DE1C(4)` overwrites `$0800-$081F` with bank7 `$9578`; main loop begins; `$80E7` per-frame renderer runs from frame 858 with palette shadow `$DC-$EA`; scrolling at frames 1060–1144 streams 18 more columns into NT1 (`$2411` etc.).

### 8.2 Verified room-0 results

- **Nametable:** exact match 768/768 tile bytes + 64/64 attribute bytes in NT0 rows 0–23; full `$2000–$27FF` comparison 2041/2048 with 7 explained differences (CL08).
- **CHR:** 14 decoded blocks, 7,616/7,616 covered bytes match frame-960 CHR-RAM (CL10); table of blocks in `EVIDENCE_INDEX.md` §5.
- **Palette:** background palette exact; sprite palette residual 5 entries (U02).
- **Object/HUD evidence:** bank3 source extents consumed by `$DEBF` exactly equal CDL data runs (8 B + 54 B); OAM contains tile groups `$D7–$EA`.

### 8.3 Intro/narration transition screen (secondary end-to-end example)

`$92AA` streams decoded/emulated:
- `$D98B($82A8)` (52 B): palette `$3F00-$3F07 = 0D 06 16 26 0D 0D 0D 0D`, `$3F10-$3F13 = 0D`; nametable/attribute initialization writes (2,176 writes + 12 palette in emulator).
- `$FA45(1)` (table T11 entry `[2F,89,00,88]`) → bank 8 `$892F–$904C`, 250 units → **4,000 bytes** to PPU `$1000–$1F9F` (font/tiles for background pattern table `$1000`).
- `$F9EE` → `$FA86` (`LDX #$DC; LDY #$82`) → bank 8 `$82DC–$892A`, 128 units → **2,048 bytes** to `$2000–$27FF` (two nametables of narration text/attributes; screenshots 720/780 show the narration parchment text).
- `$DE1C(7)` bank 8 `$892B` 1 tile → `$1FF0-$1FFF`; `$DE1C(8)` 2 tiles → `$0000-$001F` (both `$80` bytes; later overwritten by `$C1E3`/font).
- Sprite strip: `$37=$12..$D4`; OAM records tile 1 at `$0208–$023F`; per-iteration `$8001` uses table `$80BE` and fixed tables `$FD00/$FE00` to write PPU address/mask pairs for the raster/curtain effect; `$92AA` waits for `$0D` input or `$3C` timeout then `$D3BD`.
The four bank-8 stream extents sum to 3,493 B = CDL data count for `$82A8–$904C`; `$904D` (PAL helper code) immediately follows the last consumed byte of the font stream.

### 8.4 Bank-12 logo screen (contrast / out-of-scope)

At frame 20 `$EE7B` selects bank 12 and calls `$B500`; watchpoint `bank12_b500` fires at frame 20; screenshot frame 240 shows the Codemasters logo. `$B500` clears nametable, copies tile records from `$B8F5`, writes attributes at `$23E8/$23CA/$23D5`, sets page 3 `$0300–$03FF` to `$FF`, plays APU sweep tones, and loops `$B67A` (which contains internal entry `$B7B4` emitting 4-byte sprite records into `$0300–$03FF` using `$B881/$B8DB/$B8E1` tables) until exit. `$B7FD–$B87C` is a related metasprite builder. These are screen-specific: they do not consume the room header/map/descriptor/CHR-list formats and are not called by the room-loading path (CL25/CL33).

---

## 9. Pseudocode (traceable summary)

Full field-level detail is in the JSON function records and GF01–GF08. Representative pseudocode:

```text
# fixed $EF14 transition
reset_ppu_state()                      # $D3BD
song_request(0)                        # $EFF0
select_bank(8)                         # $EF28 STA $C012
intro_curtain_loader()                 # bank 8 $92AA (frames 619..~843)
select_bank(0)                         # $EF30 STA $C00A
$8F = 0; $FF72(); $D413()
game_init_bank0()                      # bank 0 $8001
room_table_init_bank0()                # bank 0 $882D
load_initial_chr_blocks()              # fixed $C1E3 (DE1C 0..3)
hud_and_palette_setup()                # fixed $C19F (D98B $C18A/$D245/$C1D0; D3E5)
room_enter_bank0()                     # bank 0 $8444 (song, $F883, $C500, $888D)
de1c_table_loader(4)                   # fixed $DE1C, final CHR patch
# main loop $EF5D: wait NMI sync; scroll_streamer; script_dispatch; frame_dispatch

# room renderer $C500 and helpers
load_room_header(room_id=$93)          # bank1 pointer table $8003, 22-byte header
$4E = clamp_from_camera($9C/$9D); $52/$53 = $50/$51 + $4E
for col in 0..31:
    queue_room_column(col)             # $C88D: 6 bands via $C937
        for band in 0..5:
            mapbyte = read_bank2($22 + band*$4B)
            desc = descriptor_bank[$5E/$5F + mapbyte*17]
            queue_attr($23C0 + band*8 + (col>>2), desc[16])
            for q in 0..3: queue_tile(desc[(col&3) + 4*q])
        queue type1 vertical write 24 tiles + $DF to $2000+col
    flush_vram_queue()                 # $DA92
    $54++; every 4th: $56++, $52++, $4E++
# second 32-iteration bank0 pass; marker $D2 at $59:$58; $C1E3; inline CHR list -> $DEBF; palette -> $BDD6

# $DEBF tile RLE
for each tile (16 bytes):
    ctrl = src[next]; literals = (ctrl>>4)+1; repeats = ctrl&0x0F; written = 0
    for i in literals: b = src[next]; write PPU(b); last=b; written++
    while written < 16:
        if repeats != 0: write PPU(last); repeats--; written++
        else: write PPU(last); written++            # repeat to row fill
    if repeats exhausted early: continue reading src bytes as literals until written == 16

# $BDD6 palette builder
$60 = 13*$03CD
queue(type0, hi=$3F, lo=$1D, len=3, data=$B980..$B982)
$CD += 3
pal = expand($B983 + 13*$03CD)        # backdrop repeated in each of 4 groups
$DB-$EA = pal; queue(type0, hi=$3F, lo=$00, len=16, data=pal)

# $80E7 per-frame (NTSC)
wait_2002_bit6_sprite0_hit()
PPUMASK=0; timed palette writes (fixed entries)
set PPUADDR $0720; PPUMASK=$08; PPUCTRL=$93; scroll(0,0)
$C01A(); $C100()
timed PPUMASK updates/disable; write $3F00=$0D + $DC-$EA to $3F01-$3F0F
PPUMASK=$10; PPUCTRL=$07; return
```

---

## 10. Evidence ledger and confidence assessments

`semantic_model.json` separates direct code/data observations, runtime-executed behaviour, static semantic interpretations and unresolved hypotheses via `statement_kind`. Counts after generation: 50 functions (44 OBSERVED, 3 STRONGLY INFERRED, 3 INFERRED), 78 call edges, 49 data records (24 OBSERVED, 17 STRONGLY INFERRED, 5 INFERRED, 3 UNKNOWN), 14 tables (8 OBSERVED, 5 STRONGLY INFERRED, 1 INFERRED), 8 graphics format records, 33 claims (24 OBSERVED, 8 STRONGLY INFERRED, 1 INFERRED; statement kinds: observed_code_or_data_structure 20, runtime_executed_behavior 8, static_semantic_interpretation 5), 14 runtime observations, 12 unresolved hypotheses, 8 artifact inconsistencies, 22 evidence references.

| Claim ID | Statement kind | Semantic claim | Confidence | Evidence (summary) | Source locations | Runtime | Open questions |
|---|---|---|---|---|---|---|---|
| CL01 | `observed_code_or_data_structure` | The fixed-bank transition block $EF14-$EF5C sequences: reset PPU state ($D3BD); request song 0 via $EFF0; select bank 8 and call $92AA; restore bank 0; call $FF72/$D413, bank-0 $8001, bank-0 $882D, fixed $C1E3, fixed $C19F, bank-0 $8444, fixed $DE1C(4); then the main loop begins at $EF5D. | OBSERVED | Direct byte disassembly of $EF14-$EF5C; cross-bank sites S009_EF2B (CONFIRMED), S010_EF3D (CONFIRMED); CDL fixed/bank0 code coverage; mapper write C012<-8 at pc EF2B frame 619. | bank 15 $EF14-$EF5C; bank 8 $92AA; bank 0 $8001/$882D/$8444; fixed $C1E3/$C19F/$DE1C | R01, R03 | None. |
| CL02 | `runtime_executed_behavior` | The new-game transition runs from frame 619 to about frame 843: mapper write $C012<-0x08 at pc_sampled $EF2B occurs at frame 619, watchpoint bank8_92b2 is hit 50 times from frame 619 (capped at 50), CDL bank8 code covers $92AA-$93B8 and $8001-$80BD, and bank-0 room loading begins at frame 844 with mapper write $C00B<-1 pc $C505. | OBSERVED | bank_trace_events.ndjson mapper_write and watchpoint events; CDL code ranges; frames 844-857 mapper write sequence. | frame 619-857 interval | R01, R02, R03, R04, R05 | Dense EXEC windows do not contain the $92AA entry instruction; timing is inferred from frame-labelled mapper writes/watchpoints (one-frame label offset caveat in trace header). |
| CL03 | `observed_code_or_data_structure` | The room pointer table at bank1 $8003 has 51 little-endian entries; $C505 reads entry $93 to get a bank-1 header pointer; room 0 -> $9FC6, room 1 -> $A047, ..., room 0x31 -> $B930, room 0x32 -> $8FD6. | OBSERVED | Byte disassembly $C500-$C5B6; table parse of $8003-$8068; room0 header parse matches RAM frame-960 shadow fields. | bank 1 $8003-$8068; $C505 | R03, R08 | None. |
| CL04 | `observed_code_or_data_structure` | Room 0 header $9FC6 has width 0x0F, descriptor pointer $8001 in bank 5, map pointer $8001 in bank 2, CHR-list pointer $9FEE, description pointer $A004, palette pointer $B980, transition-list pointers $C73C/$C73F, and aux pointers $B9AA/$9FDC; its inline CHR list is [07,D0,00,01,80], FF, [07,04,CF,D7,9C], [07,04,D3,15,9D], [07,1A,AF,63,B5], 00. | OBSERVED | Header byte decode; $C500 parse; RAM frame-960 values $4B=0F,$5E/$5F=$8001,$1B=05,$CD/$CE=$B983,$50/$51=$8001; CDL bank1 data $9FC6-$A003. | bank 1 $9FC6-$A046; RAM $4B,$5E-$5F,$1B,$CD-$CE,$50-$51 | R08 | Roles of header fields 10-11 ($B9AA) and 18-19 ($9FDC) remain unresolved (U01). |
| CL05 | `observed_code_or_data_structure` | Room map bytes are read from bank 2 during $C937; room 0 map occupies bank2 $8001-$805A (6 rows x 15 bytes). CDL data flags mark exactly $8002-$800E, $8011-$801D, ..., $804D-$8059: 6 runs of 13 bytes (columns 1..13 of each row), matching the columns reached by initial render + Right scrolling in the session. | OBSERVED | CDL data runs in bank 2; room0 map bytes; frame-960/1200 RAM map-column counters ($4E=9 then 13). | bank 2 $8001-$805A | R08, R12, R13 | None. |
| CL06 | `runtime_executed_behavior` | Room 0 descriptor reads use bank 5 with 17-byte records indexed by map byte (bank5 $8001..$86A4 observed extent, 100 records); CDL flags 776 bytes in that range, matching the descriptors touched. | OBSERVED | CDL bank5 data flags/runs; $C937 pointer arithmetic; mapper writes C00F<-5 at D51D 192+108 times. | bank 5 $8001-$86A4 | R03, R07, R12 | None. |
| CL07 | `observed_code_or_data_structure` | The fixed-bank room renderer ($C500/$C88D/$C937/$C9C4) reconstructs the room playfield into nametable 0 as follows: for each screen column, 6 bands each read one map byte, fetch a 17-byte descriptor, queue 4 tiles for column phase ($54&3) via a type-1 vertical write and one attribute byte at $23C0+band*8+attr_col; 24 tiles + $DF are queued per column; $C500 performs 32 initial columns and the scroll streamer performs additional columns into the 64-column ring. | STRONGLY INFERRED | Byte disassembly of $C500/$C88D/$C937/$C9C4; emulator/derived reconstruction; exact nametable match; mapper write counts. | fixed $C500-$CB59 | R03, R04, R07, R09 | Descriptor byte layout row-major 4x4 is inferred from column-phase indexing and verified by exact reconstruction. |
| CL08 | `runtime_executed_behavior` | Reconstructing room 0 from ROM data (bank1 header $9FC6, bank2 map $8001, bank5 descriptors $8001, $C18A clear fill, $D245 HUD writes, $C6AC marker D2) matches captured frame-960 nametable data: 768/768 tiles and 64/64 attributes for NT0 rows 0-23; 2041/2048 bytes of the two captured nametables ($2000-$27FF) match. The 7 differences are 1 marker tile ($2300=$D2 written by $C6AC) and 6 HUD cells ($2765-$2768,$2777-$2778) later modified at runtime. | OBSERVED | Byte-exact comparison of derived reconstruction against EV13 nametable_frame_0960.bin; emulator runs of $D98B($C18A), $D98B($D245). | frame 960 nametable capture | R09 | Writers of the 6 residual HUD cell updates were not traced. |
| CL09 | `runtime_executed_behavior` | CHR-RAM loading consists of distinct paths: DE1C(0-3) from bank7 via $C1E3; room-0 inline CHR list (bank7 $8001 208 tiles -> $1000, bank7 $9CD7/9D15/B563 extras); DE1C(4) bank7 $9578 -> $0800 final patch; DE1C(6) bank1 $9578 -> $0800 earlier (overwritten); DE1C(7)/(8) from bank8 $892B at transition; $888D/$8920 4-tile bank3 blocks at $0D70/$0DB0/$0DF0/$0E30 and $0E70. | OBSERVED | CDL bank1/3/7/8 data ranges; DE1C table parse; emulator/state-machine decode of 14 blocks; frame-960 CHR comparison. | banks 1,3,7,8 data blocks; fixed $C1E3/$DE1C/$DEBF/$DEA2; bank0 $888D/$8920 | R02, R05, R10, R12 | None. |
| CL10 | `runtime_executed_behavior` | All 14 decoded CHR blocks match the frame-960 CHR-RAM capture for every covered byte (7616/7616); the remaining 576 bytes ($07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF, $1D00-$1D1F) are outside the decoded load set and retain data from earlier screens. | OBSERVED | Byte-exact comparison against EV13 chr_pattern_frame_0960.bin; source extents recomputed by decoder emulation. | frame 960 CHR-RAM capture | R10 | None. |
| CL11 | `runtime_executed_behavior` | The background palette shadow $DB-$EA is built at room load by bank-1 $BDD6 (called via $DF1E from $C702) from room palette block $B980-$B9A9: leading 3 bytes queued to $3F1D-$3F1F, then 13-byte variant selected by $03CD expanded to 16 bytes (backdrop repeated per group); frame-960 $3F00-$3F0F equals captured palette exactly and $80E7 rewrites $3F00=0D plus $DC-$EA to $3F01-$3F0F. | OBSERVED | Emulator run of $BDD6 + $DA92 for $03CD=0/1/2; CDL bank1 data $B980-$B98F; frame-960 palette capture. | bank 1 $B980-$B9A9; RAM $DB-$EA; fixed $BDD6/$DF1E/$80E7 | R05, R11 | Captured sprite palettes $3F10-$3F1F differ in 5 entries from load-time $C1D0/BDD6 values; later writer not traced (U02). |
| CL12 | `observed_code_or_data_structure` | The $92AA screen loader uses four data streams bounded consecutively in bank 8: D98B command stream $82A8-$82DB (52 B); FA94 nametable stream $82DC-$892A (1615 B, 128 units -> 2048 B to $2000-$27FF); DEBF inline tile stream $892B-$892E (4 B -> $1FF0/$0000); FA94 font stream $892F-$904C (1822 B, 250 units -> 4000 B to $1000-$1F9F). These extents sum to 3493 bytes, exactly matching CDL data flags $82A8-$904C. | OBSERVED | Emulator runs of D98B/FA45/F9EE; CDL bank8 data run $82A8-$904C; stream terminator/extent computations. | bank 8 $82A8-$904C | R02, R12 | None. |
| CL13 | `observed_code_or_data_structure` | $D98B is a PPU command-stream interpreter used by 39 raw JSR/JMP operand sites across banks 8-15; it supports literal PPUDATA writes, PPU address set, address-row adjust ($FA/$F8), repeat blocks ($FC/$FB), literal copy ($FD), nametable toggle ($FE), stream jump ($F0-$F9) and sub-stream call ($FF). Its output was byte-emulated for streams $82A8,$C18A,$D245,$C1D0. | OBSERVED | Raw byte disassembly $D98B-$DA59; emulator PPU write logs; call-site scan. | fixed $D98B-$DA59; streams D30/D34/D35/D36 | R02, R09, R11 | None. |
| CL14 | `observed_code_or_data_structure` | $FA45 is a table-driven CHR block loader: 18 four-byte records at $F9FD-$FA44 give source pointer, address-unit and bank/region; it switches banks via $D519 and calls $FA94 to decompress into PPU. All 18 indices were emulated to valid PPU write ranges; index 1 loads 4000 bytes to $1000-$1F9F during the transition. | OBSERVED | Raw byte disassembly $FA45-$FBDC; table decode; emulator runs for indices 0-17. | fixed $F9FD-$FBDB; bank 8 $892F-$904C | R02, R12 | None. |
| CL15 | `observed_code_or_data_structure` | $DE1C is a table-driven CHR block loader: 39 five-byte records at $DD59-$DE1B give source pointer, address-unit, tile count and bank/region; it switches banks and calls $DEBF to decode 16-byte tiles. Indices 0-8 were verified: 0-4 match the frame-960 CHR capture, 5-8 were emulated/static. | OBSERVED | Raw byte disassembly $DE1C-$DF1D; table decode; emulator/state-machine verification. | fixed $DD59-$DF1D | R02, R03, R05, R10 | None. |
| CL16 | `observed_code_or_data_structure` | $DEBF decodes byte-oriented RLE streams into 16-byte NES 2bpp tiles: control byte high nibble +1 = literal byte count, low nibble = repeat count for the last literal (0 repeats until the 16-byte row fills); when repeats finish early, remaining bytes are read as literals. This exact state machine matched 7616/7616 covered captured CHR bytes. | OBSERVED | Exact state-machine translation of $DEBF; comparison to EV13 CHR capture; CDL data extents. | fixed $DEBF-$DF1D | R10, R12 | None. |
| CL17 | `runtime_executed_behavior` | The room 0 load executes frames 844-857 with the mapper-write pattern: frame 844 $C00B<-1 at $F888/$C505; frames 844-847 192 pairs $C00C<-2 at $C90E ($C88D bank 2 map reads) and $C00F<-5 at $D51D ($C937 bank 5 descriptor reads); frame 847 32x $C00A<-0 at $C674; frames 851/854/855 $C00B<-1 at $C6C7 (CHR list bank switches); frame 855 $C00B<-1 at $DF23 / $C00A<-0 at $DF2B (palette); frame 856 5x $C00D<-3 at $D51D (bank3 entity tile copies); frames 858+ per-frame $C012<-8 at $CFE4. | OBSERVED | bank_trace_events.ndjson mapper_write events grouped by frame and pc_sampled. | frames 844-858 mapper writes | R03, R04, R05, R06 | None. |
| CL18 | `runtime_executed_behavior` | During the captured Right input (frames 1060-1144), 108 additional $C90E/$D51D pairs (18 columns x 6 bands) occur, bringing the total to 300; RAM frame 1200 shows $4F=0x31, $52/$53=$800E, $4E=13, $54/$55=$2411, $56/$57=$27C4, $9C/$9D=$012A, matching ring-column advancement. | OBSERVED | Mapper write events frames 1060-1444; RAM frame 1200 fields; screenshots frame 1140. | frames 1060-1144 | R07, R08 | None. |
| CL19 | `observed_code_or_data_structure` | $CFC6 selects bank 8 and calls $80E7 when $EB==0 or $90F9 when $EB!=0; $80E7 waits on $2002 bit6, sets PPUCTRL/PPUMASK shadow values, writes fixed palette entries and $DC-$EA to $3F01-$3F0F, calls timed helpers $C01A/$C100, and finishes with PPUMASK=$10/PPUCTRL=$07; $90F9 mirrors it with different delays. | OBSERVED | Byte disassembly $CFC6-$CFF4 and bank8 $80E7-$82A7/$90F9-$92A9; CDL fixed code $CFC6-$CFF4 and bank8 $80E7-$82A7 executed, $90F9 zero; mapper writes $C012<-8 pc $CFE4 every frame 858+. | fixed $CFC6-$CFF4; bank 8 $80E7-$92A9 | R06, R11 | Exact scanline/split timing inferred (CL32). |
| CL20 | `observed_code_or_data_structure` | $C19F clears OAM and DMA, fills PPU $2000-$27FF with $DF using D98B stream $C18A, writes HUD layout/attributes to $2700-$279F and $27F0-$27FF using stream $D245, calls $D336, waits vblank, writes sprite palettes $3F10-$3F1F using stream $C1D0, and sets sprite-0 Y=$BF via $D3E5. | OBSERVED | Byte disassembly $C19F-$C1CF; emulator outputs for the three D98B streams; CDL fixed code C19F-C1CF; frame-960 nametable/palette capture. | fixed $C19F-$C1CF; streams $C18A/$D245/$C1D0 | R09, R11 | None. |
| CL21 | `observed_code_or_data_structure` | $F883 scans the bank-1 3-byte room script table $86CE (332 parsed entries, rooms 0x00-0x31) for room id $93 and invokes bank-1 $868F, which dispatches through table $9FA9 (13 entries) to init handlers; the per-frame $8650 entry dispatches through table $9F8C. For room 0 entries [00 02 0B] and [00 03 0B], per-frame handlers $9365 and $93CA and init handler $942F are selected. | OBSERVED | Byte disassembly $F883-$F8E5, bank1 $8650-$86CD, tables $86CE/$9F8C/$9FA9; CDL bank1 code; mapper writes $C00B<-1 at $F888 frame 844. | bank 1 $86CE-$8AB1,$9F8C-$9FC2; fixed $F883-$F8E5; bank 1 $8650-$86CD | R03, R06 | Table terminator/end semantics and handlers for other rooms not reconstructed. |
| CL22 | `observed_code_or_data_structure` | Room exit triggers: room header bytes 5-8 store two pointers ($03DB/$03DD) to 3-byte [position_16, room_id] lists; $C713 scans for the first entry with position >= camera ($9C/$9D); bank-0 $839C/$83CA/$83E9 commit a new room id $93, run $CFC6/$D3BD and jump back into $8444 (special rooms $7A-$7F dispatch to bank-0 stubs $E190-$E350). | STRONGLY INFERRED | Byte disassembly $C713-$C73B, bank0 $837F-$8443; fixed data $C73C onwards; CDL shows $C713 and $83F2-$8443 not executed in captured session. | fixed $C713-$C73B; bank 0 $83E9-$8443 | — | Runtime exit path not exercised; terminator/ordering semantics inferred from code only. |
| CL23 | `observed_code_or_data_structure` | Bank-0 room enter routine $8444 requests the room song via $899A[$93]→$EFF0, calls $F8E6/$8782 and $F883 script dispatch, calls fixed $C500 room header/render, stores $9C/$9D/$A3 to $03BF-$03C1, calls $888D object setup, $C042 HUD OAM builder, $D336, OAM DMA and $D3A1 scroll shadow apply. | OBSERVED | Byte disassembly bank0 $8444-$852C; CDL bank0 code; runtime mapper writes and RAM frames. | bank 0 $8444-$852C | R03, R05, R06 | None. |
| CL24 | `observed_code_or_data_structure` | Bank-0 $8001 initializes the game/room session (sets $93=0 and many state fields, calls DE1C(4), $F908/$F920, $C19F, $F3AC, $DA92); $882D copies 65x5 bytes from fixed table $F599 to $05CD-$0711, clears arrays and tail-calls DE1C(6); $888D/$8920 copy four-tile bank-3 blocks to CHR $0D70/$0DB0/$0DF0/$0E30 (tiles $D7-$E6) and room-0 entry 9 block bank3 $8613 to $0E70 (tiles $E7-$EA), and copy entity params into $059B. | OBSERVED | Byte disassembly bank0 $8001-$812F, $882D-$8965; CDL bank0 code and bank3 data (8+54 bytes); frame-960 CHR and OAM matches. | bank 0 $8001-$812F,$882D-$8965; fixed $F599-$F818; bank 3 $8004-$800B,$8613-$8648 | R03, R05, R06, R10 | None. |
| CL25 | `observed_code_or_data_structure` | Bank-12 $B500-$B679 is the Codemasters logo screen (executed frame 20; screenshot frame 240): it clears/sets PPU state, writes nametable tiles from $B8F5, fills page-3 $0300-$03FF with $FF, plays APU sweep tones and loops calling $B67A-$B7FC (internal entry $B7B4) which builds 4-byte sprite records in $0300-$03FF; $B7FD-$B87C is a related metasprite builder. These routines are logo/screen-specific and are not part of the general room-loading pipeline, although they share page 3 with the sound workspace. | STRONGLY INFERRED | Byte disassembly bank12 $B500-$B87C; watchpoint bank12_b500 frame 20; CDL bank12 code; RAM frame 240; screenshot frame 240. | bank 12 $B500-$B87C | R13 | None. |
| CL26 | `static_semantic_interpretation` | The room map/descriptor semantics are: each map byte selects a 32x32-pixel block composed of a 4x4 grid of 8x8 tiles plus one attribute byte; map width is in 4-tile blocks; 6 bands cover 24 tile rows; the renderer writes one 256-pixel-wide screen of 32 tile columns per pass and streams additional columns into the opposite nametable as the camera scrolls. | STRONGLY INFERRED | Exact nametable reproduction from these semantics (768/768 tiles, 64/64 attrs), code paths $C500/$C88D/$C937/$C9C4, and scroll RAM fields. | fixed $C500-$CB59; bank1/2/5 data | R03, R04, R07, R08, R09 | Descriptor field order (row-major) inferred from phase indexing; verified empirically. |
| CL27 | `static_semantic_interpretation` | The $92AA routine is the title/intro-to-gameplay transition screen: it loads font/tile CHR to $1000, decompresses a two-nametable narration layout to $2000-$27FF, sets palettes, animates a sprite strip/curtain via $37 and bank8 $8001 (or $904D in the PAL-like branch), waits for input or timeout, then returns to fixed transition code that begins room loading. | STRONGLY INFERRED | Decoded streams (text-like tile layout), code flow $92AA-$93A1, runtime frames 619-843, screenshots frames 720/780 showing narration text. | bank 8 $92AA-$93A1; fixed $EF14-$EF5C | R01, R02 | Exact relationship between curtain loop and text scroll not frame-verified. |
| CL28 | `static_semantic_interpretation` | Palette animation/variants are implemented by $03CD (0/1/2) set from NMI timer $03D4 thresholds; $BDD6 selects variant at $B983+13*$03CD, and $80E7 re-applies the $DB-$EA shadow each frame. | STRONGLY INFERRED | Byte disassembly $D4B0-$D4C7, $BDD6-$BE6D, $80E7; emulator palette outputs for all three variants; frame-960 palette match. | fixed $D4B0-$D4C7,$BDD6-$BE6D,$80E7; bank1 $B980-$B9A9 | R05, R06, R11 | Per-frame $03CD cycling was not observed across snapshots (only $03CD=0 at frame 960). |
| CL29 | `static_semantic_interpretation` | Bank8 $80E7 (and $90F9) is the per-frame playfield/HUD raster renderer, not a room loader: it is selected every frame by $CFC6, is gated by $2002 sprite-0 status, writes the $DC-$EA palette shadow and PPU control/mask shadows, and uses timed helpers $C01A/$C100 during the HUD/split window. | STRONGLY INFERRED | Disassembly $80E7-$82A7; CDL execution every gameplay frame; mapper writes $C012<-8 pc $CFE4 frames 858+; palette match. | bank 8 $80E7-$82A7; fixed $CFC6-$CFF4,$C01A-$C13E | R06, R11 | Exact scanline timing and the role of early palette writes before the full shadow write remain partly inferred. |
| CL30 | `static_semantic_interpretation` | PAL-like variants ($EB!=0) of both the per-frame renderer ($90F9) and curtain helper ($904D) are structural near-duplicates with different delay counts, selected by the same $EB flag. | INFERRED | Disassembly of $90F9-$92A9 and $904D-$90F8; CDL code 0 for both; $EB=0 in all snapshots/traces. | bank 8 $904D-$90F8,$90F9-$92A9 | R06 | Not runtime-validated; exact PAL timing intent inferred. |
| CL31 | `observed_code_or_data_structure` | The room inline CHR list and $DE1C/$FA45/$D98B stream loaders are separate, reusable graphics transport mechanisms: $DE1C indexes fixed table T12 (39 entries), $FA45 indexes fixed table T11 (18 entries), $D98B accepts arbitrary PPU command streams, and room headers embed their own CHR list and palette/map pointers. | OBSERVED | Disassembly and table parsing of all three loaders; many raw call sites across banks; verified outputs. | fixed $D98B-$DAF3,$DD59-$DF1D,$F9FD-$FBDB | R02, R03, R09 | None. |
| CL32 | `observed_code_or_data_structure` | The VRAM queue buffer at $0100 uses records [optional 0x01][hi][lo][len][data]; type-1 records temporarily set PPUCTRL=($09^4)|$80 (vertical increment when $09=0) and restore $09|$80; $DA5A appends records and $DA92 flushes/resets them. | OBSERVED | Disassembly $DA5A-$DAF3; emulator queue construction/flush; frame 960/1200 RAM buffer contents. | fixed $DA5A-$DAF3; RAM $0100-$01FF,$0014 | R03, R09 | None. |
| CL33 | `observed_code_or_data_structure` | $B500/$B7B4 are not part of the general room/scene graphics pipeline: $B500 is the logo screen loop and $B7B4 is an internal entry of its $B67A-$B7FC sprite-record builder writing page-3 $0300-$03FF; the room pipeline instead uses bank-1 headers, bank-2 maps, bank-5 descriptors, bank-7/3 CHR blocks and fixed-bank renderers. | STRONGLY INFERRED | Disassembly bank12 $B500-$B87C; runtime execution frame 20; screenshot frame 240; CDL/PPU comparisons for room pipeline. | bank 12 $B500-$B87C | R13 | None. |

**Runtime observation IDs (`R01–R14`):** R01 transition mapper/watchpoint; R02 CDL bank-8 intro/curtain coverage; R03 initial room-load bank choreography (frames 844–847); R04 second-pass bank-0 switches; R05 CHR list/palette/bank-3 switches (frames 851–856); R06 per-frame `$CFE4` bank-8 dispatch frames 858–1199; R07 scroll columns frames 1060–1144; R08 RAM frame 960/1200 state; R09 nametable reconstruction comparison; R10 CHR reconstruction comparison; R11 palette comparison; R12 CDL per-bank totals; R13 logo watchpoints/RAM page 3; R14 dense trace window limitation.

---

## 11. Contradictions and unresolved questions

### 11.1 Artifact inconsistencies (documented, not silently corrected)

1. **I01 — Flat Ghidra address space vs physical banks.** The flat 32 KiB Ghidra image maps bank 0 at `$8000–$BFFF`; switchable-window functions (`$8001/$80E7/$92AA/$90F9` bank 8, `$BDD6` bank 1, etc.) cannot be identified from flat addresses alone. This model preserves physical-bank-qualified addresses and runtime active banks.
2. **I02 — Static resolver marks bank-0 calls UNRESOLVED.** `cross_bank_resolution.json` marks `S011_EF40` (`JSR $882D`) and `S012_EF4B` (`JSR $8444`) UNRESOLVED, although byte disassembly shows bank 0 selected at `$EF30` with no intervening bank write and CDL bank-0 code covers `$882D–$8925`, `$8444–$852C`. Edges CE03/CE06 are documented as STRONGLY INFERRED; the resolver artifact was not modified.
3. **I03 — Ghidra export `body_size` vs inclusive range arithmetic.** `ghidra_bank_functions.json` reports `body_size` values that conflict with `body_max − body_min + 1` for several overlay functions: `bank08_FUN_80e7` reports 431 for `$80E7–$82A7` (449 B); `bank01_FUN_8650` reports 53 for `$8650–$868E` (63 B); `bank08_FUN_93a2` reports 1,366 for `$93A2–$993D` (1,436 B; also noted in Phase 4 cleanup); `bank11_FUN_bbb6` reports 206 for `$BBB6–$BDDC` (551 B); `bank12_FUN_9edb` reports 667 for `$9EDB–$AE96` (4,028 B). This model uses inclusive endpoints and computed `size_bytes`.
4. **I04 — CDL cumulative/first-access and no CHR-RAM flags.** CDL flags are first-access-only and CHR-RAM coverage is not persisted; used only as positive evidence, with CHR verification based on the frame-960 CHR-RAM capture.
5. **I05 — RAM page-3 reuse.** Bank-12 logo routines write 4-byte sprite records into `$0300–$03FF` while the sound driver uses `$0300–$03B3`; frame-240 page-3 data is excluded from room/sound state interpretation.
6. **I06 — Load-time reconstruction vs frame-960 capture residuals.** 6 HUD nametable cells (`$2765–$2768,$2777–$2778`) and 5 sprite-palette entries differ between load-time reconstruction and frame-960 capture; writers are untraced and reported as U02/U03 rather than normalized.
7. **I07 — Dense EXEC windows do not cover room-loading code.** Dense windows exist only at frames 1,19–22,620,900,1060; `$92AA` entry and room-load/renderer body PCs are absent. Runtime correlation relies on mapper writes + CDL + RAM/PPU captures.
8. **I08 — Trace frame-label offset.** Trace header notes a one-frame `emu.framecount()` label offset; transition start appears at frame 619 while Start is injected at 620–623. Timing statements carry this caveat; execution order/sequence conclusions are unaffected.

**Additional observation (not an inconsistency record):** `$882D` loops 65 times (`CPX #$41`) over 10-byte records starting `$F599`; the 65th copied 5-byte record comes from `$F819–$F81D`, which overlaps fixed-bank code at `$F81A` (verified in RAM frame 960 `$070D–$0711 = FF C5 A3 F0 09`). This is documented in T13 rather than altered.

### 11.2 Unresolved hypotheses (U01–U12 in JSON)

| ID | Hypothesis / open question | Confidence | Why unresolved | What would validate |
|---|---|---|---|---|
| U01 | Room header fields 10–11 (`$B9AA`) and 18–19 (`$9FDC` for room 0) pointers have a specific game role | UNKNOWN | Stored by `$C500`, data read, consumers not traced | Locate readers of `$BB/$BC/$C9/$CA` in gameplay code; trace one room |
| U02 | Sprite palette `$3F10–$3F1F` entries are updated by a gameplay/palette routine after load | UNKNOWN | 5 entries differ at frame 960 from `$C1D0`/`$BDD6` outputs | PPU write watchpoint `$3F10–$3F1F` during frames 855–960 |
| U03 | Six HUD nametable cells are updated by runtime score/lives logic | UNKNOWN | Load-time `$D245` output differs from frame-960 capture in 6 cells | Watch writes `$2760–$2780` during gameplay |
| U04 | `$FA94` bitstream token/lane grammar can be formalized from code | INFERRED | Output byte-verified; adaptive lane/token details not fully decoded | Formalize `$FA94/$FB70/$FB95/$FBAB`, test on additional streams |
| U05 | `$92AA` is used only for title→gameplay narration/curtain, not room-to-room transitions | INFERRED | Only caller `$EF2B`; executed once | Trace an actual room-to-room transition and check `$92AA` entry |
| U06 | Room-exit trigger scan/commit path works as reconstructed | INFERRED | Static-only; CDL 0 for `$C713`, `$83F2–$8443` | Move through a room exit and capture `$93`/mapper writes |
| U07 | Special rooms `$7A–$7F` and room 0x32 pointer `$8FD6` have dedicated behavior | UNKNOWN | Stubs `$E190–$E350` and special dispatch not traversed | Disassemble stubs; exercise a special room |
| U08 | `$904D/$90F9` are PAL-like timing variants of `$8001/$80E7` | INFERRED | `$EB=0` throughout capture; CDL 0 for both | Run PAL timing or force `$EB=1` and compare |
| U09 | Title/menu logic in bank 12 `$9EDB` / bank 11 `$A127` returns into `$EF14` on Start | UNKNOWN | Only observed flow; not reconstructed in depth | Disassemble title/menu state machine and return condition |
| U10 | Early `$80E7` palette writes are visible mid-frame or always overwritten by the final shadow write | INFERRED | Final frame-960 palette equals shadow; timing not cycle-resolved | Cycle-accurate PPU register trace within one frame |
| U11 | Column cache path (`$03F3–$04AA`) is used on room revisits/scrollback | INFERRED | Cache branch not exercised in room-0 initial render | Trigger a revisit/backtrack that populates cache |
| U12 | Reverse scroll path `$CA66–$CB59` works symmetrically for leftward scrolling | INFERRED | Only Right input was injected | Hold Left in a room with room for leftward scroll |

---

## 12. Final evaluation

**1. What part of the scene/room loading pipeline is directly reconstructed?**
The transition sequence from logo/title exit through `$EF14–$EF5C` into room interactivity is reconstructed from entry to exit: fixed transition entry, bank-8 `$92AA` intro/curtain loader (streams and animation loop), bank-0 game init `$8001`, room-object table init `$882D`/`$888D`/`$8920`, room enter `$8444`, fixed room header/map/descriptor renderer `$500/$C88D/$C937/$C9C4`, fixed CHR/palette/HUD loaders `$C1E3/$C19F/$DE1C/$DEBF/$DF1E/$BDD6/$D98B`, VRAM queue `$DA5A/$DA92`, room-0 data/CHR/palette/OAM state, and per-frame renderer dispatch `$CFC6 → $80E7` (NTSC; `$90F9` PAL branch identified but unexecuted). Room-exit triggers and special rooms are statically reconstructed only.

**2. What is known about the graphics data format?**
Eight formats/mechanisms are documented (GF01–GF08): `$D98B` command stream grammar; `$DEBF` 16-byte tile-row byte RLE; `$FA94` bit-packed 16-byte-unit stream (top-level structure and byte output verified; token-level grammar partly inferred); room header 22-byte layout; 6-band × width room map grid; 17-byte 4×4 tile block + attribute descriptors; `$FA45` 4-byte table records; `$DE1C` 5-byte table records; room inline CHR list (5-byte entries + `FF` region switch + `00` terminator); VRAM queue record format with type-0/type-1 PPUCTRL handling. The room map/descriptor pipeline reproduces the captured nametable byte-exactly.

**3. Can at least one room or scene be traced from ROM data to PPU-visible structures?**
Yes — **room 0** is traced end-to-end from `bank1 $9FC6` header → `bank2 $8001–$805A` map → `bank5 $8001` 17-byte descriptors → nametable/attributes, and from `bank7/bank3/bank1/bank8` compressed CHR blocks → CHR-RAM, with byte-exact matches against frame-960 captures (768/768 playfield tiles, 64/64 attributes, 7,616/7,616 CHR bytes, exact background palette, OAM tile groups). The intro/narration transition screen is also traced from `bank8 $82DC–$904C` streams to two nametables `$2000–$27FF` and font CHR `$1000–$1F9F`; the Codemasters logo screen `$B500/$B7B4` is traced as a separate screen-specific path.

**4. Which parts are only partially understood?**
Room-exit trigger lists and `$C713`/`$83E9–$8443` (static only); special rooms `$7A–$7F` and room 0x32 pointer; room header fields `$BB/$BC/$C9/$CA`; runtime writers of 6 HUD cells and 5 sprite-palette entries; `$FA94` token grammar; `$C88D` column cache and `$C9C4` reverse scroll path; `$80E7` exact scanline timing and early palette writes; `$90F9/$904D` PAL variants; title/menu logic in bank 12 `$9EDB`/bank 11 `$A127`; semantic identity of many gameplay fields initialized by `$8001` and room script handlers `$9365/$93CA/$942F`.

**5. Which findings depend on runtime evidence versus static analysis?**
- **Runtime-dependent:** transition timing/frames 619–843 and room-load frame choreography (mapper writes/watchpoints: R01–R07); CDL coverage/code/data proofs (R02, R12, R13); exact frame-960 RAM values (R08); byte-exact nametable/CHR/palette comparisons against captured PPU snapshots (R09–R11); `$EB=0` and unexecuted PAL paths; absence of room-exit/scroll-reverse paths in CDL.
- **Static-only (with derived emulation validation):** header/map/descriptor semantics and `$C500/$C88D/$C937/$C9C4` logic; `$DEBF/$D98B/$FA94/$FA45/$DE1C` decoder semantics and table formats; `$BDD6` palette builder math; the 18/39-entry loader tables; most function boundaries and call edges; room-exit/trigger path; special-room stubs; title/menu logic.
- **Hybrid:** room-0 reconstruction uses static ROM bytes + derived decoder/algorithm emulation, validated by comparison with runtime PPU captures; runtime correlation uses CDL + mapper writes where dense PC windows are absent (R14).

**6. What single additional experiment would most improve confidence?**
A targeted isolated FCEUX/Lua capture on an **isolated copy of the ROM** (leaving the original, production scripts, and existing runs untouched) that: (a) records **all PPU register writes (`$2000–$2007`) with frame/scanline/cycle/PC** for one full room-load window (e.g., frames 615–870), and (b) logs **mapper writes with active bank** plus **frame-start snapshots of `$93/$9C/$9D/$4E/$4F/$52/$53/$54/$55/$56/$57/$03CD`** and **watchpoints on `$3F10–$3F1F`, `$2700–$27FF`, and `$93`** while also injecting inputs that trigger a **room exit** and **leftward scroll**. Rationale: this single capture would resolve the per-frame/split timing of `$80E7`/`$8001`, confirm or refute the five unexplained sprite-palette entries and six HUD cell writes, validate the room-exit trigger path and reverse scroll path that are static-only today, and provide direct write evidence for the `$3F00/$3F10/$2300` updates without creating a new general-purpose tracing subsystem. Run specifications (ROM copy hash, exact input sequence, frame range, and script) would be recorded in a new isolated capture directory; no production capture script or existing artifact would be modified.

**7. Infrastructure note:** existing bank-aware static analysis, Ghidra exports, CDL capture/analysis, FCEUX trace/RAM/PPU captures and bank-resolution artifacts were sufficient. The only concrete missing observation is PPU-register-write/per-frame state logging during the transition/room-load window; no new tool dependency or general tracing subsystem is required.

---

## 13. Validation and integrity statement

- `semantic_model.json` parses as valid JSON; all function/call-edge/data/table/claim/evidence/runtime IDs resolve; call-edge sites lie inside their caller ranges (or are explicit fall-through/indirect sites) and direct JSR/JMP bytes match the declared target ranges; physical-bank PRG/file offsets satisfy the canonical formulas; sizes equal `end-start+1`; confidence values belong to `OBSERVED/STRONGLY INFERRED/INFERRED/SPECULATIVE/UNKNOWN`; claim `statement_kind` values belong to the four defined kinds; no duplicate call edges.
- Byte-exact checks: room-0 nametable reconstruction (768/768 playfield tiles, 64/64 attributes; 2041/2048 over `$2000–$27FF` with 7 explained residuals); CHR reconstruction (7,616/7,616 covered bytes); palette `$3F00–$3F0F` exact, 5 sprite entries residual; decoder source extents match CDL data ranges (`bank8 $82A8–$904C` = 3,493 B; bank2 six 13-byte runs; bank3 8+54 B; bank7 runs; bank5 observed extent).
- Integrity: original ROM SHA-256 unchanged (`6bc07e1f…`); existing CDL/traces/RAM/PPU captures/previous reports untouched; no application source, mapper profile/canonical address model, Ghidra project/MCP configuration, or FCEUX installation modified; new repository artifacts are only under `docs/phase-5/` plus the requested Phase 4 report cleanup.
- Phase 4 cleanup applied: §11.1 renumbered I01–I11 to match JSON with the `$8001` dual-bank observation preserved outside the list; §1.2/§13.5 command-set confidence aligned (`0x01–0x6F/0x70–0xF8/0xF9/0xFA/0xFF` OBSERVED; `0x00` interpretation STRONGLY INFERRED; higher-level semantics CL33); §8.1 step 1 `$EFF0` labelled OBSERVED code structure (CL05) with role interpretation separated; additional arithmetic note on inclusive range `$93A2–$993D` = 1,436 B (not 1,366 B) documented without changing `semantic_model.json`.
