# Phase 4 — Semantic Reconstruction Report

**Target ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*  
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`  
**Header/board:** NES 2.0, mapper 71 submapper 0 (Codemasters/Camerica), 16 × 16 KiB PRG banks, CHR-RAM 8 KiB, vertical mirroring  
**Subsystem reconstructed:** **Bank-8 APU music and sound-effect driver** (per-frame NMI-scheduled 4-channel sequencer + song request API + SFX trigger/override path)

**Deliverables in this directory:**
- `SEMANTIC_RECONSTRUCTION_REPORT.md` (this file)
- `semantic_model.json` (schema `rom-inspector-semantic-model/1`; 18 functions, 20 call edges, 50 data records, 12 tables, 10 command definitions, 33 claims, 14 runtime observations, 10 unresolved hypotheses, 11 artifact inconsistencies, 24 evidence references)
- `EVIDENCE_INDEX.md` (exact artifacts, hashes, addresses, trace slices, CDL offsets, reproducibility steps)

**Integrity:** No existing source code, mapper profile/address model, Ghidra program/project content, Ghidra MCP configuration, ROM, FCEUX installation, or previous analysis run was modified. New files exist only under `docs/phase-4/`. One read-only Ghidra MCP backend session was started against the existing project and stopped again (see §2.4). **Side-effect note:** opening the existing Ghidra project in read-only mode refreshed two project index metadata files (`idata/~index.dat` and `versioned/~index.dat`); their bytes are identical to the pre-existing `~index.bak` backups (`cmp` identical) and no other project file was touched, so project content is unchanged; only those two index files' modification timestamps changed. This is documented in §11 rather than altered.

**Confidence vocabulary used throughout** (as required):
- **OBSERVED** — directly visible in disassembly/memory access or runtime trace/CDL/RAM artifact.
- **STRONGLY INFERRED** — supported by multiple independent observations.
- **INFERRED** — plausible interpretation supported by partial evidence.
- **SPECULATIVE** — hypothesis requiring validation.
- **UNKNOWN** — insufficient evidence.

Observations and interpretations are stated separately. No hypothesis is promoted because it matches expected game behaviour.

---

## 1. Executive summary

### 1.1 What was reconstructed

The pilot successfully reconstructed a real, coherent game subsystem from the existing evidence base: the **APU music and sound-effect engine**. It is built from **physical PRG bank 15** (fixed) and **physical PRG bank 8** (switchable) with supporting data/call sites in banks 0 and 9:

1. The fixed-bank **NMI handler** (`$D427–$D518`, bank 15) ends every active frame by saving the current bank ID (read from `$8000`), selecting **bank 8** via `STA $C012`, optionally triggering a delayed pending-song change through `$EFF0`, calling the bank-8 driver at **`$93A2`**, and restoring the previous bank through the bus-conflict-safe table at `$C00A+X`.
2. **Bank 8 `$93A2`** is the per-frame 4-channel APU driver: a wrapper (`$93A2–$93CA`), channel-loop helper (`$93CB–$93E3`), channel tick engine and command interpreter (`$93E4–$9848`), envelope/vibrato parameter loader (`$9849–$988E`), sound-effect override path (`$988F–$993D`), SFX restore (`$993E–$9961`), and an unreferenced request reader (`$9962–$9979`).
3. **Song and pattern data** lives in bank 8: 138 pattern IDs (130 unique streams), 76 per-channel track lists, note→APU period tables, tempo table, 22 music instrument rows (`$ADB1–$AE60`), arpeggio tables, and 21 SFX instrument rows. A parser built from the reconstructed command grammar decodes all 138 streams with zero errors and the union of pattern streams and track lists tiles the data region `$9CF8–$ADB0` (4,281 bytes) exactly, with no gaps or overlaps.
4. **Song selection** is funnelled through fixed-bank API `$EFF0` (A = song id): 27 call sites exist across banks 0, 9–15; a room-indexed table (`$899A`, bank 0, 50 entries) and a 120-frame delayed-switch mechanism (`$03CE/$03CF/$03D0`) are also identified.
5. A **sound-effect trigger API** exists at fixed-bank `$F98D` (54 call sites, ids 0–20): it allocates a channel slot (`$F9AE`/`$F9C3` tables) and writes the id into that channel's SFX slot (`$0397,Y`). The bank-8 SFX override path and its fixed-bank note/duration table (`$FF00–$FF29`) were reconstructed statically, but **never executed** in the captured session.

### 1.2 Strongest conclusions (summary; full ledger in §10)

- **OBSERVED:** The NMI handler calls **physical bank 8 `$93A2`** every frame via `STA $C012=8` / `JSR $93A2` / restore-bank `STA $C00A,X`, with the save/restore and mapper writes captured at frames 900 and 1060.
- **OBSERVED:** The bank-8 driver is a 4-channel NES APU driver (writes `$4015=$0F`, loops `X=0,4,8,12`, writes `$4000/$4002/$4003,X` with **channel-specific** meanings: pulse1/2 control+period, triangle linear counter+period, noise control/noise period/length load — not a uniform volume/pitch register set across channels; see §4.2).
- **OBSERVED:** Runtime RAM snapshots identify the active song at frame 600 as **song 1** (title screen) and at frames 960/1200 as **song 0x0B** (in-game room), confirmed by channel-pointer table entries, tempo, note/duration/instrument fields matching decoded pattern bytes, and CDL data-read flags.
- **OBSERVED:** All 138 pattern streams parse with the reconstructed command grammar; the data region is completely covered by streams + track lists; CDL data flags match the table reads for the two songs played.
- **OBSERVED (command dispatch/state/register behaviour):** The exercised command forms' dispatch and state/register effects — `0x01–0x6F` note, `0x70–0xF8` duration, `0xF9` slide delay, `0xFA` instrument, and `0xFF` pattern end — are observed in handler code and corroborated by runtime RAM/register values (`command_set` confidence OBSERVED); `0x00` follows the zero/rest handler path in code (dispatch observed) but its interpretation as REST/NOTE-OFF is STRONGLY INFERRED (`command_set` `0x00` STRONGLY INFERRED). Higher-level semantic interpretation of the exercised command forms is a separate claim (CL33, `static_semantic_interpretation`, STRONGLY INFERRED).
- **STRONGLY INFERRED:** Higher-level semantic interpretation of the exercised command forms, including `0x00` as REST/NOTE-OFF (CL33; static interpretation supported by runtime RAM/register values); the runtime-executed vibrato path (CL13); audio gate and Start-button pause-toggle roles (CL03); scene transition `$92AA` primary purpose (CL17) and `$8001`/`$904D` transition-variant relationship (CL25).
- **INFERRED (static semantic interpretation; static-only/unexercised where noted):** `0xFB/0xFC` bend-mode and `0xFE` tempo command semantics (CL26; zero occurrences in all 138 patterns, handler bodies unexecuted); `0xFD` arpeggio and continuous-bend mechanics (CL27; arpeggio handler/playback not executed in the captured session, `0xFD` occurs only in patterns not reached); SFX dispatch/override/restore mechanism (CL30; code/table structure observed in CL15 but the entire path is unexercised); envelope nibble-role and vibrato waveform interpretation (CL29/CL28); room→song table/`$93` mapping and delayed-switch intent (CL31); `$EB` timing/region-flag interpretation (CL04).
- **STATIC-ONLY / UNEXERCISED in the 1200-frame capture:** SFX trigger/override/restore path (`$F98D`, `$988F`, `$993E`, `$9962`), arpeggio (`0xFD` handler at `$97FD`), continuous pitch bend (`$975B–$97BC`), the `0xFB/0xFC/0xFE` command handlers, and the `$EB != 0` (PAL-like) extra-pass branch. None of these handler semantics are runtime-validated by this capture. Absence from a bounded capture is not proof of unreachability, but CDL code coverage over the whole session is zero for those handler paths.

### 1.3 Unresolved questions (summary; full list in §11)

- None of the SFX code (`$F98D`, `$988F`, `$993E`, `$9962`) executed in the captured 1200-frame session; SFX behaviour and id→sound mapping are static only.
- Bank-8 `$9962` (reads `$0301`) has no direct caller, no Ghidra function, zero CDL code; its activation is unresolved (possibly dead code or indirect dispatch).
- Arpeggio and continuous-bend code paths were never exercised by the played song data; their semantics are inferred from control flow only.
- The 12-byte overlap between the song channel-pointer high-byte table and the period-low table (`$9B66–$9B71`) is structurally consistent but design intent is unknown.
- A small quantitative discrepancy exists between the simple tempo-tick model and the frame-960→1200 duration-counter decrement count (29 decrements vs ~34 predicted); exact per-frame timing needs a per-frame watchpoint trace.
- Bank 10 writes pending song id `0xFF` (`$A6DC/$A82A`); downstream handling by the driver is not defined by the tables and was not observed.

---

## 2. Evidence sources and artifact paths

### 2.1 Artifact map (actual paths inspected; not assumed)

| Area | Authoritative artifacts (current repository) |
|---|---|
| ROM & metadata | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`; `output/phase-3a-external-tools/cdl-integration-run/metadata.json`; `output/phase-3a-external-tools/cdl-integration-run/ROM_ANALYSIS_REPORT.md` |
| Mapper profile & canonical address model | `output/phase-3a-external-tools/cdl-integration-run/bank_map.json` (schema `rom-inspector-address-model/1`); `output/analysis-run-v2/ghidra/extracted/image_mapping.json` |
| Static cross-bank resolution | `output/phase-3a-external-tools/cdl-integration-run/cross_bank_resolution.json`; `output/phase-3a-external-tools/cdl-integration-run/disassembly/code_analysis.json`; `.../disassembly/fixed_bank_recursive.asm` |
| Ghidra exports (bank-aware) | `output/analysis-run-v2/ghidra/export/ghidra_bank_functions.json`, `ghidra_bank_sites.json`, `ghidra_bank_overlays.json`, `ghidra_bank_summary.json`, `decompile_bank08_FUN_93a2.c`, `decompile_bank08_FUN_92aa.c`, `decompile_FUN_d427_after.c`, other overlay decompiles |
| Ghidra project & MCP | `output/analysis-run-v2/ghidra/projects/ROMInspectorBankAware_6bc07e1f`; `output/analysis-run-v2/ghidra/mcp/mcp_verification.md` / `.json`; script `src/rom_inspector/ghidra_scripts/StartGhidraMcpBackend.java` (used read-only in this phase) |
| Extracted PRG / flat image | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` (262,144 B, PRG SHA-256 `63db32ac…`); `..._prg_flat32k.bin` (32 KiB: bank 0 at `$8000`, bank 15 at `$C000`) |
| Bank-aware runtime trace | `output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson` (56,846 events), `bank_trace_raw.txt`, `bank_trace_summary.json`, `bank_trace_header.json`, `cross_bank_runtime_evidence.json` |
| Runtime state / RAM | `traces/runtime_state.json`; `traces/ram_frame_0240.bin`, `ram_frame_0600.bin`, `ram_frame_0960.bin`, `ram_frame_1200.bin`; `traces/mapper_writes.log`; `traces/cpu_trace_*.txt`; screenshots `screenshots/fceux_frame_*.png` |
| CDL capture & analysis | `output/phase-3a-external-tools/cdl/dizzy_session.cdl` (262,144 B, SHA-256 `cb253b85…`); `cdl/capture_log.txt`; `cdl/cdl_capture.lua`; `output/phase-3a-external-tools/cdl-integration-run/cdl_analysis.json` |
| Prior-phase reports/context | `PHASE_1_5_FINAL_REPORT.md`, `PHASE_1_5_CHECKPOINT.md`, `PHASE_2_FINAL_REPORT.md`, `output/analysis-run/gameplay_findings.json`, `docs/phase-1.5/*`, `docs/phase-3a/*` |

Full hashes and sizes are in `EVIDENCE_INDEX.md` §1.

### 2.2 Address model used (verified against `bank_map.json`)

Every code/data location in this report is given with **physical bank** and **CPU address** (plus PRG/file offsets where useful):

- Fixed bank: **physical bank 15**, CPU `$C000–$FFFF`, `prg_offset = 0x3C000 + (cpu - 0xC000)`, `file_offset = prg_offset + 0x10`.
- Switchable window: CPU `$8000–$BFFF` maps to whichever physical bank 0–14 is selected by writing to `$C000–$FFFF` (low nibble). `prg_offset = bank*0x4000 + (cpu - 0x8000)`, `file_offset = prg_offset + 0x10`.
- Ghidra overlay names: `bank00`…`bank14` for physical banks 0–14; fixed bank 15 remains the default `RAM`/`PRG_32K` address space (`$C000–$FFFF`).

Throughout §4–§9, addresses such as `$93A2` in the **driver context** mean **CPU `$93A2` in physical bank 8**; fixed-bank addresses are explicitly marked "bank 15" where ambiguity could arise.

**Critical alias observation (OBSERVED):** the flat 32 KiB Ghidra image maps physical **bank 0** at `$8000–$BFFF`, so flat-space references to `$93A2` or `$8001` alias physical bank 0, not bank 8. This is why the flat decompilation of `FUN_d427` shows `FUN_93a2()` while the true target is bank 8 `$93A2` (see §5, §11).

### 2.3 Observation vs interpretation discipline

- Direct disassembly bytes and runtime trace/RAM/CDL values are labelled **OBSERVED**.
- Control-flow interpretations ("this table is a note period table", "this is an instrument row") are labelled **STRONGLY INFERRED** only when supported by multiple independent observations (e.g., static code + table structure + runtime register values + CDL flags), otherwise **INFERRED** or **SPECULATIVE**.
- No audio was captured; "sounds like" statements are avoided. The engine's semantics are reconstructed as APU register writes and state transitions.
- Absence of a trace event in a bounded window is never treated as proof of non-occurrence; CDL coverage over the whole session is reported separately.

### 2.4 Ghidra MCP use in this phase

A read-only backend was hosted on `127.0.0.1:8080` for the existing saved project using the existing `StartGhidraMcpBackend.java` script (`-noanalysis -readOnly`), then stopped. Live queries (all read-only) were made for: `get_program_info`, `get_function_by_address`/`decompile_function_by_address` on `bank08:93a2`, `bank08:93cb`, `bank08:93e4`, `bank08:9849`, `bank08:988f`, `bank08:993e`, `bank08:92aa`, `93a2` (flat alias), `d427`, `eff0`, `f98d`, `f209`, `fc90`, `ff97`, and `read_memory` on `bank08:993e` and `bank08:9962`. These confirmed the bank-qualified boundaries/decompilations and exposed the saved-project vs export boundary discrepancy documented in §11.

---

## 3. Candidate subsystem evaluation and selection rationale

### 3.1 Evidence scorecard

Scoring is qualitative based on the actual artifacts inspected (H = strong, M = partial, L = weak/none).

| Candidate cluster | Static quality | Decompiler output | Xrefs / cross-bank | Runtime EXEC evidence | CDL code coverage | CDL data coverage | State/time observations | Coherence across functions | Selection |
|---|---|---|---|---|---|---|---|---|---|
| **APU music/SFX engine (bank 8 `$93A2` + fixed `$D4E9` block + request/SFX APIs)** | H: 1,366 B driver + 22-row instrument table + 138 validated patterns + tables | M–H: `decompile_bank08_FUN_93a2.c`, MCP decompiles of fixed APIs; stack-game artifacts noted | H: S003 CONFIRMED; 27 song-request + 54 SFX-trigger sites; fix bank tables | H: executed every frame in windows 620/900/1060; mapper writes & APU writes visible | H: 92AA–988E covered incl. init/fetch/note setup/vibrato; 0 for SFX/arpeggio/bend | H: flags match song tables, all played notes' period entries, instruments, patterns | H: RAM 600/960/1200 fully decodable; tempo/countdown counters; trace registers | **H**: 10+ related functions, clear data/state, selectable songs | **SELECTED** |
| Player movement / input / pause | M: input read at `$FF97`, pause `$F209`, bank-0 `$874F`/`$8130`, bank-1 `$8650` | L–M (some decompiled functions) | M | M: input injection Right/Start changes screens; F209 executed | M | L–M | M: screenshots/RAM diffs; no per-frame player coordinate trace | M: scattered routines, weak direct linking to visible movement without more traces | Not selected (input helper `$FF97/$F209` is included as supporting context for the audio pause/gate) |
| Scene transition / graphics loader (`$92AA`, `$8001/$904D`, `$D98B`, `$FA45`, `$DE1C`) | M–H: decompiled `$92AA`, static resolver S009 | M | H | M: frame 620 shows `$92AA` vblank/call `$FA45`; CDL code covers `$92AA` and `$8001` | H | M: graphics data not semantically decoded | L–M: screenshots show title/intro; no decoded graphics format | M: visually coherent but semantic meaning of PPU data requires graphics decoding | Not selected as primary; `$92AA` is included as the audio-gate writer related to the selected cluster |
| Password / name-entry / logo screen (bank 12 `$B500`, `$9EDB`, `$B7B4`) | M: decompiled `$B500`, `$9EDB`; CDL bank 12 code 2,379 B | M | M | M: bank 12 `$B500` executed frame 20 (startup) | H: bank 12 code heavily covered | M | M: frame 240 screenshot shows Codemasters logo; RAM page 3 sprite records | M: input/render loop; more UI-specific | Not selected; used only as page-3 RAM-overlap evidence |
| Boot/init & region detect (`$EE20–$EEE0`, bank 9 `$BA89`, bank 11 `$BBB6`) | H: decompiled `$BA89`, `$EE20/$EE69` | H for `$BA89`, `$EE69` | H: S004/S005/S006 verified | H: frames 19–22 dense startup traces | H | M | M | M: heterogeneous init sequence; fewer shared-state semantics | Not selected; `$BA89` (`$EB`) is included as upstream context |
| Gameplay room/entity logic (bank 0 `$84D2/$8130/$8A7D`, bank 13 `$B31F`, bank 1 `$8650`) | M: several decompiled routines (with heavy Ghidra artifacts) | M | M | L: dense windows contain only a small slice of gameplay; no per-frame object RAM trace | M | L–M | L–M: one movement input window; no object-state per-frame capture | M: promising but weakest runtime linkage | Not selected this pilot |

### 3.2 Why the sound engine was selected

1. **Strongest static-to-runtime closure:** the call chain `NMI $D4E9 → STA $C012=8 → JSR $93A2` is confirmed by static bank-state propagation (S003_D50B, CONFIRMED), by bank-qualified Ghidra overlays, and by three independent dense runtime windows (frames 620, 900, 1060) showing the exact mapper write, `active_bank=8`, and the driver instructions.
2. **A complete, decodable data model:** unlike the graphics/entity candidates, the sound data format could be reconstructed and **validated mechanically** (all 138 patterns parse, exact 4,281-byte tiling, every song/pattern reference valid, CDL data flags match the predicted table reads).
3. **State is observable in existing artifacts:** four RAM snapshots plus per-instruction register values in the trace allow direct correlation of state fields with decoded song/pattern data (song 1 at frame 600, song 0x0B at 960/1200).
4. **Cross-function coherence:** the cluster spans NMI scheduling, bank switching, request API, delayed song switching, per-channel interpreter, envelopes/vibrato, pause gate, and an SFX subsystem — enough related functions in context to satisfy the pilot objective rather than guessing isolated routines.
5. **Honest confidence gradient:** part of the subsystem (music playback) is runtime-exercised while another part (SFX, arpeggio, bend) is demonstrably unexercised in the captured session, allowing explicit separation of observed vs inferred behaviour rather than uniform speculation.

No selection was made on the basis of suggestive names or addresses; the selection rests on the evidence matrix above.

---

## 4. Selected subsystem architecture

### 4.1 Bank and control-flow architecture

```
                         physical bank 15 (fixed, $C000-$FFFF)
  NMI vector $FFFA -> $C007 JMP $D427 [FUN_d427]
     |
     +-- if $09 != 0: PPU scroll/OAM DMA ($4014), F209 (Start pause toggle),
     |                 DD49/F374, FF97 (controller read -> $0D/$0E),
     |                 FC90($EB) delay; if $0D==$F0 -> JMP $EE20 (soft reset)
     |
     +-- SOUND DISPATCH $D4E9-$D518:
            $13 = $80
            A = $8000 (bank ID byte of current bank) -> PHA
            STA $C012 <- 8                     ; select physical bank 8
            if $03D0 != 0: DEC $03D0
                 if $03D0 == 0 and $03CF != $03CE:
                       JSR $EFF0 (A = $03CF)   ; delayed pending song switch
            JSR $93A2                          ; cross-bank site S003_D50B
            PLA -> TAX; STA $C00A,X            ; restore previous bank via table
            restore A/X/Y; RTI
     |
     +-- fixed tables / APIs:
            $EFF0  song request API (A = song id -> $0300,$03CE; $03D0=0; $4011=0; $4015=$0F)
            $F209  Start-button pause toggle ($8E) unless $8F forces audio
            $F98D  SFX trigger API (A = SFX id -> channel slot $0397,Y via $F9AE/$F9C3)
            $FC90  variable busy-wait delay (A iterations; 0 = immediate return)
            $FF97  controller strobe/read ($4016/$4017 -> $0D/$0E)
            $FF00-$FF29  21 SFX (note, duration) pairs
            $F9AE-$F9D5  SFX channel-allocation tables
            $C00A-$C019  write-address table for bus-conflict-safe bank restore

                         physical bank 8 (switchable, $8000-$BFFF)
  $93A2-$93CA sound_driver_entry  (audio gate; $EB branch; transfers to helper $93CB)
    |--- $93CB-$93E3 channel_loop_helper ($4015=$0F; JSR $93E4 for X=0,4,8; JMP $93E4 for X=$0C)
    |        normal entry: branch target $93CB at $93B7/$93C1 (single pass)
    |        extra pass ($EB!=0, $074E>=5): JSR $93CB at $93C8; effective RTS target $93CB repeats loop once
    |--- $93E4-$9848 channel_tick_engine:
    |        - global song state $0300 (0/AB/other -> new-song init $945A)
    |        - per-channel music/SFX dispatch, tempo gate, duration/pattern fetch
    |        - command interpreter $94F0-$9654
    |        - note setup / period tables $9B66/$9BC6
    |        - envelope fade $9655-$969F
    |        - arpeggio $96A0-$96DA, vibrato $96DB-$975A, bend $975B-$97BC
    |        - tails/special effects $97BF-$97FC, $9496-$94B2
    |--- $9849-$988E envelope/vibrato parameter loader (from instrument row)
    |--- $988F-$993D SFX override play path (JF 944A when $0397,X != 0/AB)
    |--- $993E-$9961 SFX restore (JSR 94C6 when SFX ends)
    |--- $9962-$9979 SFX request reader ($0301 -> $039B,$0397) [no caller found]
    |
    |--- bank-8 data tables:
             $9AD2-$9B5D  song channel track-list pointer tables (4 lo/hi pairs, 20 song slots)
             $9B66-$9BC5  note->period low (96 entries)   [overlaps tail of ch3 hi table $9B66-$9B71]
             $9BC6-$9C25  note->high byte table (96 entries; pulse/triangle period high, noise length load for X=12)
             $9CE4-$9CF7  tempo reload table (20 song slots)
             $99BE/$9A48  pattern-id -> stream pointer tables (138 entries)
             $9CF8-$ADB0  pattern command streams + track lists (4,281 B; exactly tiled)
             $ADB1-$AE60  music instrument table (22 rows x 8 bytes)
             $997A-$99BD  arpeggio pointer/step tables (11 pointers)
             $9C32-$9CD9  SFX instrument table (21 rows x 8 bytes)
             $9CDA-$9CE3  SFX request map (2 x 5 bytes)
    |--- $92AA-$93A1 scene transition routine; sets $8F=1/$8E=0 at entry
    |--- $8001-$80BD / $904D-$90F8 transition-animation variants (selected by $EB)

  Other banks:
    bank 0  $899A  room/area index -> song id table (50 entries)
    bank 0  $84D2  room request fragment: if table[$93] != $03CF -> $03CF=pending, $03D0=0x78
    bank 9  $BA89  timing measurement -> $EB (observed 0; region/timing flag)
    banks 0,9,10,11,12,13,14,15: 27 direct JSR $EFF0 song-request call sites
    banks 0,1,9,10,11,12,13,14,15: 54 direct JSR $F98D SFX-trigger call sites
```

### 4.2 APU channel slot mapping (OBSERVED register addresses; channel-specific hardware semantics)

The engine indexes per-channel state with `X ∈ {0, 4, 8, 12}` and writes `$4000,X`, `$4002,X`, `$4003,X`. The RAM layout is shared (stride 4), but the hardware registers reached by these writes are **channel-specific** and must not be described as uniform volume/pitch registers:

| X | `$4000,X` control write | `$4002,X` write | `$4003,X` write | Channel / hardware registers |
|---|---|---|---|---|
| 0 | `$4000` pulse1 control (duty / length-halt / envelope / volume) | `$4002` pulse1 period low | `$4003` pulse1 period high (low 3 bits) + length-counter load | Pulse 1 |
| 4 | `$4004` pulse2 control | `$4006` pulse2 period low | `$4007` pulse2 period high + length-counter load | Pulse 2 |
| 8 | `$4008` triangle **linear counter** (not a volume register) | `$400A` triangle period low | `$400B` triangle period high bits + length-counter load | Triangle |
| 12 | `$400C` noise control (length-halt / envelope / volume; no duty bits) | `$400E` noise period select (**not a pitch-period low byte**) | `$400F` noise **length-counter load** (**not a conventional pitch-period high byte**) | Noise |

`$4015` is written `$0F` at channel-loop helper entry ($93CD; enable all four channels), and `$10` is written to `$400C` during new-song init ($9400). The shared "control byte" written to `$4000,X` is the instrument's base table value (ADB3 or SFX 9C34) OR the current envelope value (`$0387`); its hardware meaning differs by channel: pulse1/2 volume/envelope control at `$4000/$4004`, the triangle linear counter at `$4008` (not volume), and noise control at `$400C`. Likewise the note-table byte pair from `$9B66/$9BC6` is stored into the shared `$0334–$0337` RAM fields and written to `$4002/$4003,X`: pulse period low/high for X=0/4; triangle period low/high bits for X=8 (upper bits of `$400B` are length-counter load); noise period (`$400E`) and noise length-counter load (`$400F`) for X=12. For X=12 these bytes do not form a pitch period. Vibrato/bend modify the same RAM words and write the same channel-specific registers; runtime-observed vibrato writes in this capture were on X=4 (effective `$4006` pulse2 period low) and X=8 (effective `$400A` triangle period low).

### 4.3 RAM state map (sound workspace while engine active)

- Globals: `$0300` song request/`$AB` loaded sentinel; `$0301` SFX request (unreferenced reader); `$0332` tempo reload; `$0333` tempo tick counter; `$074E` PAL-like extra-pass divider; `$03CE` current song id; `$03CF` pending song id; `$03D0` countdown; `$03D5` last SFX id; `$8D` Start-button latch; `$8E` pause flag; `$8F` force-audio gate; `$EB` timing/region flag; `$0D/$0E` controller state; `$13` NMI frame flag.
- Per-channel state `address + X` for `X ∈ {0,4,8,12}`: `$0302–$03B3` (40 fields; full table §6). Highest address `$03A7+12=$03B3`.
- Zero-page temporaries used by the driver: `$01/$02` (track-list pointer), `$03/$04` (command-stream pointer), `$05/$06` (arpeggio sequence pointer). These are shared zero-page scratch; ownership is transient.

**Important:** RAM page 3 is **not** exclusively sound state. On the logo screen, bank 12 `$B500`/`$B7B4-$B7FC` uses `$0300-$0303 + 4*Y` as 4-byte OAM/sprite records; RAM frame 240 confirms `5F 19 02 A1 …` records there while no song is active. Sound-state interpretations are valid only when the sound engine is active (frames 600/960/1200 in this capture).

### 4.4 Data-table architecture

| Table | Physical bank | CPU range (PRG offset / file offset) | Size | Structure | Confidence |
|---|---|---|---|---|---|
| Pattern pointer lo | 8 | `$99BE–$9A47` (0x219BE / 0x219CE) | 138 B | indexed by pattern id 0..0x89 | OBSERVED |
| Pattern pointer hi | 8 | `$9A48–$9AD1` (0x21A48 / 0x21A58) | 138 B | parallel high-byte table | OBSERVED |
| Song channel pointer tables | 8 | `$9AD2–$9B71` (0x21AD2 / 0x21AE2) | 160 B | 4 channels × (20 lo + 20 hi), stride 0x28; overlaps period low at `$9B66–$9B71` | OBSERVED |
| Note-parameter low / high (period tables) | 8 | `$9B66–$9BC5` / `$9BC6–$9C25` (0x21B66 / 0x21BC6) | 96 + 96 B | note index 0..0x5F; pulse/triangle period; for X=12 written to noise `$400E`/length load `$400F` (not a pitch-period pair; see §4.2) | STRONGLY INFERRED |
| Tempo table | 8 | `$9CE4–$9CF7` (0x21CE4 / 0x21CF4) | 20 B | song id -> reload | OBSERVED |
| Pattern streams + track lists | 8 | `$9CF8–$ADB0` (0x21CF8 / 0x21D08) | 4,281 B | 130 unique streams + 72 unique lists; exact tiling | OBSERVED |
| Music instrument table | 8 | `$ADB1–$AE60` (0x22DB1 / 0x22DC1) | 176 B | 22 rows × 8; bytes 0–6 = ADB1–ADB7 | STRONGLY INFERRED |
| Arpeggio pointer/sequences | 8 | `$997A–$99BD` (0x2197A / 0x2198A) | 68 B | 11 pointers at `$997A` (22 B) + sequences `$9990–$99BD` (46 B); unexercised | INFERRED |
| SFX instrument table | 8 | `$9C32–$9CD9` (0x21C32 / 0x21C42) | 168 B | 21 rows × 8 (same field layout as music) | INFERRED |
| SFX request map | 8 | `$9CDA–$9CE3` (0x21CDA / 0x21CEA) | 10 B | two 5-byte tables | INFERRED |
| Fixed SFX note/duration pairs | 15 | `$FF00–$FF29` (0x3FF00 / 0x3FF10) | 42 B | 21 pairs (note, duration) | INFERRED |
| SFX channel allocation | 15 | `$F9AE–$F9D5` (0x3F9AE / 0x3F9BE) | 40 B | 21-byte id table + 19-byte song table | INFERRED |
| Room→song table | 0 | `$899A–$89CB` (0x0099A / 0x009AA) | 50 B | room index -> song id | STRONGLY INFERRED |

Full field definitions and observed values are in `semantic_model.json` (`tables`, `data_locations`). The table bytes themselves are structurally a 96-entry low/high pair; see §4.2 for the channel-specific hardware meaning when written to the APU.

---

## 5. Function-by-function analysis

Every address below is **physical bank 15 (fixed)** unless labeled **bank 8**, **bank 0**, or **bank 9**.

### 5.1 NMI handler — bank 15 `$D427–$D518` (`FUN_d427`, 242 B)

- **Caller:** hardware NMI vector `$FFFA → $C007: JMP $D427` (vector slot in bank 15; `fixed_bank_recursive.asm` lines 1–7).
- **Disassembly/decompiler:** `decompile_FUN_d427_after.c` (Ghidra), `fixed_bank_recursive.asm`; live MCP confirms `FUN_d427` body `0xD427–0xD518`.
- **Observed structure:**
  - `$D427`: if `$07FE` bit 7 clear → `INC $00; BIT $2002; RTI` (inactive/early NMI path). **[OBSERVED]**
  - `$D432–$D4CD`: when `$09 != 0`, saves A/X/Y, updates PPU (`$2001=0`, palette `$3F00`/`$DB`, `$DA92` VRAM buffer, `$49..`), restores `$2001/$2000`, sets scroll `$2005` from `$11/$0F`, `$2003=0`, `$4014=2` (OAM DMA from `$0200`), calls `$F209` (mute toggle), conditionally updates counters/sprite logic and calls `$DD49/$F374`, calls `$FF97` (controller read), `$FC90($EB)` delay, and checks `$0D == $F0` for soft reset to `$EE20`. **[OBSERVED static; PPU/OAM/controller counters confirm the hardware activity in runtime_state.json]**
  - `$D4E9–$D518` sound dispatch:
    ```
    D4E9: LDA #$80      ; frame flag
    D4EB: STA $13
    D4ED: LDA $8000     ; current bank ID byte at offset 0 of selected bank
    D4F0: PHA
    D4F1: LDA #$08
    D4F3: STA $C012     ; select physical bank 8
    D4F6: LDA $03D0
    D4F9: BEQ $D50B
    D4FB: DEC $03D0
    D4FE: BNE $D50B
    D500: LDA $03CF     ; pending song id (A retained for EFF0)
    D503: CMP $03CE     ; current song id
    D506: BEQ $D50B
    D508: JSR $EFF0     ; apply pending song
    D50B: JSR $93A2     ; bank-8 sound driver
    D50E: PLA           ; saved bank id
    D50F: TAX
    D510: STA $C00A,X   ; bus-conflict-safe bank restore table
    D513: PLA / TAY / PLA / TAX / PLA / RTI
    ```
    **[OBSERVED static; runtime traced at frames 900/1060, see §7]**
- **Bank-switching semantics:** each switchable bank 0–14 begins with its own bank number at offset 0 (observed first bytes: bank 0 = `00`, bank 1 = `01`, … bank 14 = `0E`), so `LDA $8000` reliably reads the current bank ID; `$C00A+X` is the mapper-71 write address for bank X (table `00..0F` at `$C00A–$C019`), avoiding bus conflicts. **[OBSERVED static + runtime]** At frames 900/1060 the saved ID was 0 (`$8000` byte read 0) and the restore wrote `$C00A ← 0x00`.
- **Ghidra caveats:** the flat decompile shows `FUN_93a2()` in flat space (bank-0 alias) and `(&DAT_c00a)[bVar1] = bVar1` for the restore; bank-aware overlay `bank08::93a2` resolves the true target. The Ghidra decompiler also sees `FUN_eff0()` without argument (A is implicit in 6502).
- **Runtime correlation:** see §7.1–7.2. **Confidence: OBSERVED** for control flow and runtime path; non-sound NMI duties only described at summary level (outside pilot scope).

### 5.2 Bank 8 `$93A2–$93CA` — sound driver entry (`bank08_FUN_93a2` in saved project; merged export spans `$93A2–$993D`)

- **Physical address:** bank 8, CPU `$93A2–$93CA` (41 bytes); bank_offset `0x13A2–0x13CA`, PRG offset `0x213A2–0x213CA`, file offset `0x213B2–0x213DA`.
- **Disassembly:** raw bytes via CPU decoder; `decompile_bank08_FUN_93a2.c` (merged view); MCP `bank08_FUN_93a2` 41 B calling `FUN_bank08__93cb` and `FUN_bank08__93e4(0/4/8/C)`.
- **Callers:** only `$D50B` (NMI). **Cross-bank resolver:** S003_D50B CONFIRMED (bank 8 `$93A2`); runtime matched.
- **Logic:**
  - `LDA $8F; BNE $93B5` — if force-audio flag set, continue to play path.
  - `LDA $8E; BEQ $93B5` — if pause flag clear, continue to play path.
  - Else (`$8F==0 && $8E!=0`): `STA $4015` with A=0 (silence), `LDA $EB; JSR $FC90` (region delay), `RTS`. **[Mute branch]**
  - `$93B5`: `LDA $EB; BEQ $93CB` (normal path jumps directly to the channel-loop helper at `$93CB`). If `$EB != 0`: `INC $074E; LDA $074E; CMP #$05; BCC $93CB`; when >=5: `LDA #0; STA $074E; JSR $93CB` (extra pass; because `JSR` pushes a return address whose effective RTS target is `$93CB`, the 4-channel loop runs twice for that NMI, then returns to the NMI caller `$D50D`). **[OBSERVED static; extra pass unexercised because `$EB=0`]**
  - The entry function does **not** itself write `$4015=$0F` or invoke `$93E4`; those actions belong to the channel-loop helper at `$93CB–$93E3` (§5.3).
- **Arguments/returns:** none explicit; reads RAM flags `$8F`, `$8E`, `$EB`, `$074E`; transfers control to the helper at `$93CB` by branch (`$93B7`/`$93C1`) or extra-pass `JSR $93C8`; the final helper RTS returns to the NMI caller (`$D50D`).
- **Runtime:** frames 900/1060 enter with `$8F=0`, `$8E=0`, `$EB=0` and take the `$93B7 BEQ $93CB` branch to the helper; the helper's `$93CD STA $4015` executes with A=0x0F and the channel loop runs 4 passes. Frame 620 enters with `$8F=1` (set by `$92AA`), then the song-id-0 path inside `$93E4` silences channels. **Confidence: OBSERVED** for entry/gate/EB check/helper transfer; extra-pass branch unexercised.

### 5.3 Bank 8 `$93CB–$93E3` — channel-loop helper (`FUN_bank08__93cb`, 25 B)

- **Physical address:** bank 8, CPU `$93CB–$93E3` (25 bytes); bank_offset `0x13CB–0x13E3`, PRG offset `0x213CB–0x213E3`, file offset `0x213DB–0x213F3`.
- **Logic (`$93CB–$93E1`):** `LDA #$0F; STA $4015`; `LDX #$00; JSR $93E4` (`$93D2`); `LDX #$04; JSR $93E4` (`$93D7`); `LDX #$08; JSR $93E4` (`$93DC`); `LDX #$0C; JMP $93E4` (`$93E1`, tail transfer). The four invocations correspond to X=0,4,8,12 (pulse1/pulse2/triangle/noise slots).
- **Entered:** normally by branch from the entry function to `$93CB` (`BEQ $93CB` at `$93B7` when `$EB==0`, or `BCC $93CB` at `$93C1` when `$EB!=0` and `$074E<5`): the helper runs once and its final RTS returns to the NMI caller `$D50D`. Additionally, when `$EB!=0` and `$074E` reaches 5, the entry executes `JSR $93CB` at `$93C8`; the pushed return address has effective RTS target `$93CB`, so after the four invocations the helper is re-entered at `$93CB` for a second pass, and the next RTS returns to `$D50D`. **[OBSERVED static; extra-pass JSR unexercised because `$EB=0`]**
- **Runtime:** the normal 4-channel loop at `$93CB–$93E4` is executed in frames 620/900/1060 (trace/CDL); the `JSR $93C8` extra-pass entry itself is not executed (`$EB=0`). **Confidence: OBSERVED static/runtime for normal loop; purpose of the double pass INFERRED.**

### 5.4 Bank 8 `$93E4–$9848` — channel tick engine and command interpreter (`FUN_bank08__93e4`, 1,125 B)

This is the core. It is entered once per channel per frame with `X ∈ {0,4,8,12}`.

#### 5.4.1 Global song state check (`$93E4–$93F3`)

```
93E4: LDA $0300
93E7: BNE 93ED
93E9: STA $4015      ; A=0 -> silence all channels
93EC: RTS
93ED: CMP #$AB
93EF: BEQ 9441       ; already loaded -> process channel
93F1: JMP 945A       ; new song id -> initialise all channels
```
- `$0300 = 0`: silent/stop; observed at frame 620 (transition), where the four `$93E9 STA $4015` writes with A=0 occurred.
- `$0300 = $AB`: existing song sentinel; set at `$94AF` after initialisation.
- Any other value: treated as song id; `$945A` loads state for all four channels, clears APU/state (`$93F4–$9440`), sets `$0300=$AB`. **[OBSERVED static; runtime frame 620 observed the 0 branch; CDL code covers the new-song init blocks]**

#### 5.4.2 New-song initialisation (`$945A–$9495`)

- Indexed by `Y = $0300` (song id 0–0x13):
  - `$9AD2+Y`, `$9AE6+Y` → channel 0 track-list lo/hi (`$0315,$0322`)
  - `$9AFA+Y`, `$9B0E+Y` → channel 1 (`$0319,$0326`)
  - `$9B22+Y`, `$9B36+Y` → channel 2 (`$031D,$032A`)
  - `$9B4A+Y`, `$9B5E+Y` → channel 3 (`$0321,$032E`)
  - `$9CE4+Y` → tempo reload `$0332`
- Clears per-channel positions/counters (`$0323/$0327/$032B/$032F`, `$0324/$0328/$032C/$0330`, `$0305/$0309/$030D/$0311`, `$0397/$039B/$039F/$03A3`), sets `$0333=1`; zeros `$4000–$400F` then `$400C=$10`; writes `$4015=$0F`.
- **Note:** fields like `$0365` (last note) and `$0387` (envelope) are *not* reset here; stale values from a previous song can persist until a note/rest writes them. This is consistent with RAM frame 960 ch0 having note `$34` during a rest (see §6/§8).
- **Validation:** CDL data flags flag exactly the table bytes for songs 1 and 0x0B (see §7.4); CDL code covers 77/77 + 60/60 bytes of these blocks.

#### 5.4.3 Per-channel existence/SFX dispatch and tempo gate (`$9441–$9459`, `$94B3–$94C8`)

- `LDA $0397,X`: `0` → music path; `$AB` → SFX-active path; other → `JMP $988F` SFX takeover.
- `LDA $0333; BNE $9655`: when tempo counter is zero, `DEC $0324,X`; if result negative → `$94B3`:
  - If `$0397,X == $AB` and `$03A4,X == 0` → `LDA #0; STA $0397,X; JSR $993E` (end SFX and restore).
  - Otherwise `$94C9`: fetch next command/pattern (below).
- **Observed:** in dense windows frames 900/1060, `$944D` reads `$0333` with nonzero values (0x02/0x06) and jumps to `$9655`; command fetching was therefore not in those windows, but CDL marks `$94C9–$9508` (50/64 bytes) and `$94B3–$94C8` (5/22 bytes) as executed earlier/later in the session.

#### 5.4.4 Pattern/command fetch (`$94C9–$9508`)

```
94C9: LDA $0315,X -> $01   ; track-list pointer low
94CE: LDA $0322,X -> $02   ; high
94D3: LDY $0323,X          ; list index
94D6: LDA ($01),Y          ; pattern id
94D8: TAY
94D9: LDA $99BE,Y -> $03   ; command stream pointer low
94DE: LDA $9A48,Y -> $04   ; high
94E3: LDA $0397,X; BNE 94ED
94E8: LDA #0; STA $0304,X  ; clear bend mode on command fetch when not SFX
94ED: LDY $0305,X          ; command offset
94F0: LDA ($03),Y
... dispatch ...
```
- Command grammar and addresses are tabulated in §5.4.5.
- Pattern end (`$960A–$9621`): after a note/rest, if next byte is `$FF` → reset `$0305=0`, `INC $0323,X`, load next pattern id from list; if that byte is `$FF` → reset `$0323=0` (loop list). All 138 streams end in `$FF`; all lists are `... $FF`.

#### 5.4.5 Command interpreter (`$94F0–$9654`)

Dispatch tree (observed disassembly):

| Opcode | Handler | Semantics | Confidence | Runtime / data |
|---|---|---|---|---|
| `$00` | `$94F0→$9599` | Rest/note-off: `$0344=0`; at `$95A7` copies last note `$0365` into `$0344` (pitch held), sets `$0377=$0384=$0385`; reloads duration `$0324` from `$0313`; no instrument reload | STRONGLY INFERRED | 93 occurrences; ch0 long rest in pattern 0 observed in RAM 960/1200 |
| `$01–$6F` | `$958D→$9599` | Note: store `$0344/$0365`, reload duration, load the note-parameter pair from `$9B66/$9BC6` into `$0334–$0337`, write `$4002/$4003,X` (channel-specific registers; §4.2), load envelope/vibrato via `$9849`, write `$4000,X` (channel control byte) | OBSERVED dispatch/runtime; semantic names CL33 | 2,251 occurrences; notes 0x10–0x4B; runtime $4000/$4002 writes |
| `$70–$F8` | `$958D–$9598` | Duration: `$0313 = opcode − $70` (0–136); continue interpreter loop | OBSERVED | 657 occurrences; RAM `$0313=3F` matches `0xAF` |
| `$F9` | `$9572–$958C` | Slide delay: `$0395,X = operand`; if not SFX `$0366,X = operand` | OBSERVED | 24 occurrences; RAM `$0366/$0395=0A` for F9 0A |
| `$FA` | `$9549–$9571` | Instrument: `$0396,X = operand<<3`; if not SFX `$0325,X = operative`; clears `$0366/$0302/$0303` | OBSERVED | 123 occurrences; operands 0–10,14–21; RAM `$0325` matches |
| `$FB` | `$951F–$953E` | Bend mode 1: `$0304=1; $0312=operand`; clear `$0303/$0302` (if not SFX) | INFERRED | 0 occurrences in data; never executed |
| `$FC` | `$9540–$9547` | Bend mode 2: `$0304=2; $0312=operand`; clear `$0303/$0302` | INFERRED | 0 occurrences; never executed |
| `$FD` | `$9509–$951A → $97FD–$981C` | Arpeggio: `$0314 = low nibble`, `$0345 = high nibble`, `$0346=0`, `$0302=0`, `$0303=1` | INFERRED | 52 occurrences in data, but none reached in captured songs; CDL `$97FD` 0/32 |
| `$FE` | `$94F7–$9507` | Tempo: `$0332 = operand` | INFERRED | 0 occurrences; tempo comes from `$9CE4` table |
| `$FF` | command-fetch `$94F7` / after-note `$960A` | Pattern terminator after note/rest; treated as tempo if ever fetched as a command (not present in data at fetch positions; >=0xFE handler body `$94FB–$9507` not marked code in CDL) | OBSERVED structure; semantics CL26 | All 138 streams terminate with FF |

Semantic interpretation of the exercised opcode purposes is recorded in CL33 (STRONGLY INFERRED); static-only handler semantics for 0xFB/0xFC/0xFE and for arpeggio/bend are in CL26/CL27 (INFERRED, unexercised in capture).

#### 5.4.6 Note setup, envelope, vibrato, arpeggio, bend

- **Note setup (`$9599–$9654`):** copies `$0313 → $0324`; if not SFX and note nonzero:
  - `$0365 = note`; load the high byte from `$9BC6,Y` → `$0336,$0337` and write `$4003,X` (pulse/triangle period high bits + length-counter load; for X=12 this is noise length-counter load `$400F`); load the low byte from `$9B66,Y` → `$0334,$0335` and write `$4002,X` (pulse/triangle period low; for X=12 this is noise period `$400E`; see §4.2); `$0387=0`; call `$9849`; if fade-in interval `$0375==0` then `$0387=$0386`; `$0367=$0366`.
  - On rest (`$95A7`): `$0344 = $0365`, `$0377=$0384=$0385`, jump to `$9602` (advance command pointer). **[Rest/note-off semantics: STRONGLY INFERRED, CL33]**
- **Envelope fade (`$9655–$969F`):** two independent countdowns: `$0375/$0376` (fade-in: on expiry increment `$0387` until `$0386`), `$0377/$0384` (fade-out: on expiry decrement `$0387` toward 0). At `$9689`: `Y=$0325,X`; if `$0397,X !=0` use SFX control table `$9C34,Y`, else music `$ADB3,Y`; `ORA $0387,X`; `STA $4000,X` (channel control: pulse/noise control; triangle linear counter `$4008` for X=8; see §4.2). **[Block executed in frames 900/1060; nibble-role semantic interpretation CL29 is INFERRED]**
- **Arpeggio (`$96A0–$96DA`):** `$96A0 LDA $0303,X; BEQ $96DB`; when active it uses `$0314` as index into pointer table `$997A` → sequence pointer `$05/$06`, steps counter `$0346` (0..`$0345−1`), adds the offset to `$0344` and writes the channel-specific `$4002/$4003,X` registers. **Not executed in capture; behaviour and musical effect are static-only (CL27, INFERRED).**
- **Vibrato (`$96DB–$975A`):** if `$0302 != 0`: first honor delay `$0367` (`DEC`, skip when nonzero); then 4-phase (`$0347` = 0..3) step of `$0354` added (phase 0,3) or subtracted (phase 1,2) from the 16-bit RAM word (`$0334/$0337`), phase length `$0355`; writes `$4002/$4003,X` (observed runtime writes at X=4 → `$4006` pulse2 period low, X=8 → `$400A` triangle period low; for X=12 these addresses alias noise `$400E/$400F` and are not a pitch period). **[Path executed in frames 900/1060; four-phase interpretation CL28 is INFERRED]**
- **Continuous bend (`$975B–$97BC`):** if `$0304 != 0`: modes 1/2 add/subtract `$0312` to/from the low byte (`$0334`), modes 3/4 to/from the high byte (`$0337`); writes `$4003,X` or `$4002,X` (channel-specific). In capture `$0304` is always 0; only the mode check runs. **[Static-only semantics CL27, INFERRED]**
- **Special/tail (`$97BF–$97FC`):** if `$0397 != 0`: `$9C39,Y` =1 → XOR `$0337` with `$ADB5,Y`; =2 → swap `$0334` and `$0337`; writes `$4003,X`. Then `JMP $9496` tail. **[Static-only SFX path]**
- **Channel tail (`$9496–$94B2`):** if `$03A4,X` nonzero decrement; if `X == $0C` decrement `$0333` (reload from `$0332` when negative → `$944D` gate); set `$0300=$AB`; RTS.

#### 5.4.7 Runtime correlation

- Trace frames 900/1060 hit the steady-state path: `$93A2` → `$93E4` → `$9441` → `$944D` (tempo nonzero) → `$9655` → `$969D STA $4000,X` → `$975B` (bend check → 0) → `$97BF` → `$97DA` → `$9496` tail → `$94AD` → RTS. Observed register values at `$969D` match instrument control byte OR envelope value (`0x10, 0xF7, 0xFB, 0xB0` at frame 900; `0x10, 0xF9, 0xFD, 0xB0` at 1060) with effective registers `$4000/$4004/$4008/$400C`. Vibrato period writes `$9705/$973A STA $4002,X` observed (`0x57/0xD4` at 900; `0x80/0xD6` at 1060) with effective registers `$4006` (X=4) and `$400A` (X=8).
- **Ghidra decompilation note:** `decompile_bank08_FUN_93a2.c` contains `BADSPACEBASE`/`register0x22` artifacts caused by 6502 JSR/RTS and stack-relative idioms, and mislabels some APU writes as generic `DAT_4000`-style offsets. The raw byte disassembly (EV08 via existing CPU decoder) was used as the ground truth; the decompile was used for cross-checking control flow only.
- **Open:** exact audible/PERCEPTUAL meaning of each command (e.g., which instrument timbre) is not assigned; exact timing model shows a minor discrepancy (§11).

### 5.5 Bank 8 `$9849–$988E` — instrument envelope/vibrato loader (`FUN_bank08__9849`, 70 B)

- Called from `$95E2` (music note setup) and `$98F0` (SFX path).
- `Y = $0325,X` (instrument index ×8); if `$0397,X != 0` reads `$9C32/Y+...` else `$ADB1/Y+...`:
  - byte 0 high nibble → `$0375` and `$0376` (fade-in interval/counter);
  - byte 0 low nibble → `$0377` and `$0384` (fade-out interval/counter);
  - byte 1 low nibble → `$0385` (release/decay rate used on note-off);
  - byte 1 high nibble → `$0386` (target volume).
- **Runtime:** CDL marks 58/70 code bytes; trace windows don't include it because notes were held; RAM fields and `$4000,X` values match the decoded instruments for instruments 1, 3, 5, 6, 7. **Confidence: STRONGLY INFERRED**; label of `$0385` as release rate is INFERRED from the rest branch.

### 5.6 Bank 8 `$988F–$993D` — SFX override play handler (`FUN_bank08__988f`, 175 B)

- Entered via `JMP $988F` at `$944A` when `$0397,X` is nonzero and not `$AB`.
- `LDA $03A7,X; BNE $98AC`: if no SFX active, saves current `$0325 → $0396`, `$0366 → $0395`, `$0303 → $0394`, and writes `$4000,X = 0` (silence before launch).
- Sets `$0325,X = $0397,X << 3` (SFX instrument row index), clears `$0366,$0302,$0303`; `Y = $0397,X << 1`; loads `$03A4,X = $FF01,Y` (duration) and `$0344,X = $FF00,Y` (note); loads the note byte pair `$9B66/$9BC6` into `$0334–$0337` and writes `$4002/$4003,X` (channel-specific registers; §4.2; for X=12 noise period `$400E`/length load `$400F`); calls `$9849`; sets `$0387` to target if `$0375==0`; writes channel control byte `$4000,X = $9C34,Y | $0387`; clears `$0367`; sets `$03A7=$AB` and `$0397=$AB`; then either sets bend from `$9C38/$9C37`, vibrato from `$9C35` via `$981D`, or falls back to `$944D`.
- **CDL:** 0/175 code bytes; **no trace events.** Reconstruction is **INFERRED** (static only). The exact perceptual effect of ids 1–20 is **UNKNOWN**.

### 5.7 Bank 8 `$993E–$9961` — SFX end restore (`FUN_bank08__993e`, 36 B)

- Called by `$94C6` only when `$0397,X == $AB` and the SFX duration `$03A4,X` has expired at note expiry.
- Restores `$0325 ← $0396` (instrument), `$0366 ← $0395` (slide delay), `$0303 ← $0394` (arpeggio flag); clears `$0346` and `$03A7`; writes `$4000,X = 0`; clears `$0386`/`$0387`; RTS.
- **CDL:** 0/36; unexecuted. **Confidence: INFERRED.**

### 5.8 Bank 8 `$9962–$9979` — SFX request reader (no Ghidra function; 24 B)

```
9962: AD 01 03  LDA $0301
9965: F0 12     BEQ $9979 (RTS)
9967: A8        TAY
9968: B9 DA 9C  LDA $9CDA,Y
996B: 8D 9B 03  STA $039B       ; channel 1 SFX slot
996E: B9 DF 9C  LDA $9CDF,Y
9971: 8D 97 03  STA $0397       ; channel 0 SFX slot
9974: A9 00     LDA #0
9976: 8D 01 03  STA $0301
9979: 60        RTS
```
- **Referencing:** no direct `JSR/JMP $9962` found in a full-PRG opcode scan; MCP `get_function_by_address(bank08:9962)` → `FUNCTION_NOT_FOUND`; CDL code 0/24. Direct stores to `$0301` in the PRG are indexed writes in bank-12 `$B7D0/$B81E` that belong to the logo-screen sprite buffer, not a sound request. Tables `$9CDA/$9CDF` have CDL data flags 0.
- **Conclusion:** presence/registers are **OBSERVED** static; its role as an SFX request dispatch is **INFERRED** from its own body; reachability is **SPECULATIVE/UNKNOWN** (possible dead code or indirect dispatch). See §11.

### 5.9 Bank 15 `$EFF0–$F003` — song request API (`FUN_eff0`, 20 B)

- MCP decompile:
  ```c
  void FUN_eff0(undefined1 param_1) {
    DAT_0300 = param_1; DAT_03ce = param_1; DAT_03d0 = 0;
    DAT_4011 = 0; DAT_4015 = 0xf; return;
  }
  ```
- Stores requested song id into the driver command byte `$0300` and current-song id `$03CE`, resets delayed-switch countdown `$03D0`, zeros DPCM direct load `$4011`, enables all APU channels via `$4015=$0F`.
- **Callers (27 direct JSR `$EFF0` sites):** bank 0: `$8156` (0x0E), `$81B2`/`$845B` (table `$899A,X`); bank 9: `$80E8` (0x08), `$8417` (0x08), `$8770` (0x0E), `$8E1F` (0x12); bank 10: `$807D` (0x06), `$8227` (0x0E), `$A5E9` (0x03), `$A6BA` (0x00), `$A799` (0x0E); bank 11: `$8134` (0x0D); bank 12: `$801D` (0x0F), `$85AD` (0x0E), `$866F` (0x0B), `$8A87` (0x00); bank 13: `$80B7` (0x04), `$84F7` (0x0E), `$8844` (0x0E), `$887C` (0x0E); bank 14: `$8059` (0x11), `$811D` (0x0E), `$82AD` (0x11); bank 15: `$D508` (A from `$03CF`, delayed switch), `$EEDE` (0x01, boot), `$EF23` (0x00, transition). **[Addresses/count OBSERVED static; operands observed in instruction bytes]**
- **Canonical ranges:** bank 15; CPU `$EFF0–$F003` (20 B); bank_offset `0x2FF0–0x3003`; PRG offset `0x3EFF0–0x3F003`; file offset `0x3F000–0x3F013`.
- **Body:** `$EFF0 STA $0300` (requested id), `$EFF3 STA $03CE` (current id), `$EFF6 LDA #0 / $EFF8 STA $03D0`, `$EFFB STA $4011` (A=0), `$EFFE LDA #$0F / $F000 STA $4015`, `$F003 RTS`. The function body is 20 bytes; individual instruction ranges (e.g. the first store occupies `$EFF0–$EFF2`, the next starts at `$EFF3`) are not the function boundary.
- **Runtime/CDL:** CDL fixed-bank code range `0x2FEA–0x3003` includes the whole body `$EFF0–$F003`; RAM `$03CE=01` at frame 600 and `$0300=$AB` are consistent; dense windows don't contain an explicit `EFF0` call (it happened earlier/outside the 2,000-instruction windows). **Confidence: OBSERVED** for code; call-site mapping OBSERVED static.

### 5.10 Bank 15 `$F209–$F228` — Start-button pause/mute toggle (`FUN_f209`, 32 B)

- MCP decompile:
  ```c
  if (DAT_008f != 0) { DAT_008e = 0; return; }
  bVar1 = DAT_000d & 0x10;
  if (bVar1 == DAT_008d) return;
  DAT_008d = bVar1;
  if (bVar1 == 0) return;
  DAT_008e ^= 1;
  ```
- Called from NMI `$D49A`. `$0D` bit 4 = Start (derived from controller read bit order and runtime evidence; see §5.11).
- **Runtime:** frames 900/1060 execute `$F209–$F21A` with `$8F=0`, `$0D&0x10=0`, no toggle; `$8E=0` in both. CDL fixed-bank code range `0x3209–0x3228` covers it. **Confidence: STRONGLY INFERRED** (Control flow OBSERVED; "pause/mute" meaning inferred from effect on driver gate).

### 5.11 Bank 15 `$F98D–$F9AD` — SFX trigger API and tables (`FUN_f98d`, 33 B)

- MCP decompile:
  ```c
  bVar1 = (&DAT_f9ae)[param_1];
  if (bVar1 == 0) bVar1 = (&DAT_f9c3)[DAT_03ce];
  DAT_03d5 = param_1;
  (&DAT_0397)[bVar1] = param_1;
  ```
- Meaning: `A` = SFX id; if `$F9AE[id] != 0` use that value (all nonzero entries are `$0C`) as channel-state offset Y; otherwise use `$F9C3[current song $03CE]` (values `0` or `4`). Then store the id at `$0397,Y` (channel 0/1/2/3 SFX slot: `$0397`, `$039B`, `$039F`, `$03A3`).
- Tables: `$F9AE` 21 bytes (ids 0–20) with nonzero entries for ids 1,2,3,4,7,8,9,19 (`0x0C` → noise channel slot); `$F9C3` 19 bytes (songs 0–0x12) values 0 or 4.
- **54 direct JSR `$F98D` sites** across banks 0,1,9,10,11,12,13,14,15; immediate ids at sites: 0–9, 12, 14, 15, 16, 18, 19, 20 (all ≤ 20, matching table sizes).
- **Runtime/CDL:** F98D is **absent from CDL code ranges** and no F98D call appears in dense windows; `$0397/$039B/$039F/$03A3` are all 0 in RAM 600/960/1200. **INFERRED** for the static-only code/table semantics; the routine is **unexercised/runtime-unverified** in the captured session.

### 5.12 Bank 15 `$FF97–$FFB9` — controller read (`FUN_ff97` + helper `FUN_ffae`)

- Strobe `STX $4016` with X=1 then 0; `JSR $FFAE` with X=1 reads `$4017` (port 2) into `$0E`; with X=0 reads `$4016` (port 1) into `$0D`; 8 iterations `LDA $4016,X; LSR A; ROL $0D,X`; then `LDA $0D; ORA $0E; STA $0D`.
- Bit mapping derived by simulating LSR/ROL: first serial bit (A) ends at bit7, …, last (Right) at bit0. Runtime confirms: frame 900 idle `$0D=0x00`; frame 1060 Right held `$0D=0x01`. Mapping: bit0 Right, bit1 Left, bit2 Down, bit3 Up, bit4 Start, bit5 Select, bit6 B, bit7 A. **Confidence: STRONGLY INFERRED** (runtime value + serial order + ROL semantics).
- **CDL:** fixed code range `0x3F72–0x3FB9` includes `$FF97–$FFB9`; trace frames 900/1060 show `$FFB0–$FFB9` and `$FFA7–$FFAD` executed.

### 5.13 Bank 15 `$FC90–$FC9D` — variable delay loop (`FUN_fc90`, 14 B)

- If A=0 returns immediately; else loops A times over an inner `Y=255..1` countdown (~1,280 cycles/iteration). Used as `FC90($EB)` in NMI `$D4D5` and mute path `$93B1`, `FC8D` wrapper (loads `$EB`, ASL) in scene transitions, and direct calls with constants (e.g., `#$32` at `$938F`). **OBSERVED** static + MCP; runtime `$D4D5` with A=0 returns at `$FC92`.

### 5.14 Bank 8 `$92AA–$93A1` — scene transition and audio gate (`bank08_FUN_92aa`, 248 B)

- **Caller:** fixed bank `$EF2B` `JSR $92AA` after `STA $C012=8` at `$EF28` (cross-bank site S009_EF2B CONFIRMED; runtime bank-8 activity inside it at frame 620).
- **Primary role (STRONGLY INFERRED):** screen transition / curtain routine:
  - `$92AA`: `LDA #1; STA $8F` (force-audio gate), `LDA #$0D; STA $DB`; waits vblank; calls `$FA45(1)`, `$DE1C(7)`; clears 4 KiB PPU nametable via `$2006/$2007`; calls `$DE1C(8)`; calls `$D98B($82A8)` (compressed PPU data writer); calls `$F9EE`, `$DD39`, sets `$37=$12`, calls `$D3E5`, `$DD3E`; sets `$9A=1`, `$8E=0`, `$3C=$14`.
  - `$930C–$93A1`: disables rendering (`$2001=0`); loops: vblank wait, `$FC8D` twice, `INC $37` (from `$12`, skips `$77`), `$D3E5` sets OAM `$0200` Y=`$37`; fills `$0208–$023F` with 8 sprites `(Y=$37,tile=1,attr=0,X=8/248)`; calls `$8001` (bank 8, when `$EB==0`) or `$904D` (bank 8, when `$EB!=0`); loops until `$37 >= $D4`; then `$3C=$FF`, waits vblank, `FC90($32)`, if controller `$0D == 0` decrements `$3C` and loops; when input or timeout: wait vblank, `JMP $D3BD` (tail call; returns to `$EF2E`).
- **Runtime:** frame 620 trace shows 34 vblank polls at `$92B2/$92B5`, `$92B7 LDA #1`, `$92B9 JSR $FA45` with bank 8 active. CDL bank8 code covers `$92AA–$9377`, `$937B–$93B8`; bank-8 `$8001` code is marked executed. S009's site-join reports "not_observed_in_trace_windows" because the entry `$92AA` itself is outside the 2,000-instruction window; the in-body PC `$92B2` is observed.
- **Related variants (STRONGLY INFERRED):** bank 8 `$8001–$80BD` and `$904D–$90F8` are near-duplicate transition-animation helpers that read local table `$80BE` and fixed-bank tables `$FD00/$FE00` and write PPU registers; they differ in small delay-loop counts. `$EB==0` (observed) selected `$8001`; `$904D` has CDL code 0.
- **Confidence:** function content OBSERVED; primary purpose STRONGLY INFERRED; exact visual result SPECULATIVE.

### 5.15 Bank 15 `$EFF0` delayed-switch path + bank 0 `$84D2` room request (dialogue between banks)

- Bank 0 `$84D2` fragment:
  ```
  84D7: LDX $93
  84D9: LDA $899A,X     ; room->song table
  84DC: CMP $03CF       ; pending song
  84DF: BEQ $84E9
  84E1: STA $03CF
  84E4: LDA #$78        ; 120 frames
  84E6: STA $03D0
  84E9: JSR $F883 / JSR $C500
  ```
- NMI `$D4F6–$D508`: when `$03D0` reaches 0 and `$03CF != $03CE`, calls `$EFF0` with A loaded from `$03CF` at `$D500` (A is preserved through `CMP`), which applies the pending song and clears `$03D0`.
- Immediate song-change paths exist too: bank 0 `$81AF LDA $899A,X; JSR $EFF0` and `$8458 LDA $899A,X; JSR $EFF0`.
- **Runtime:** frame 900 trace `$D4F6 LDA $03D0` → `0x41`; RAM frame 960 `$03D0=0x05`, `$03CE=$03CF=0x0B`; 60 frames later exactly `0x41−0x3C=0x05`. Frame 1060 trace `$D4F6` → `0x00`, `BEQ $D50B`. Countdown mechanics and sampled counter values are **OBSERVED** (CL05); interpretation of `$93` as room/area id, table `$899A` as a room→song map, and the 120-frame delay as a music-transition delay is **INFERRED** (CL31). The delayed `JSR $EFF0` itself was not observed in the captured windows.
- **Room→song table `$899A`:** 50 bytes; entry 0 = `0x0B`, matching the song observed at frames 960/1200 with `$93=0`; other entries include song ids also requested across banks (0x02,0x07,0x08,0x09,0x0A,0x0C,0x10,0x12). **STRONGLY INFERRED.**

### 5.16 Bank 9 `$BA89–$BAED` — timing/region detection (`bank09_FUN_ba89`, 101 B)

- Called at boot from fixed `$EEB8` after `STA $C013=$09` (S006_EEB8 CONFIRMED). Decompiled output exists (`decompile_bank09_FUN_ba89.c`).
- Rotates/counts loop iterations across up to 10 vblank windows; sets `$EB` from a threshold (high byte >7, or high==8 and low >`$51`).
- **Runtime:** CDL bank9 code ranges cover `$BA89–$BAED` (89 bytes); `$EB` read as 0 at `$D4D3` and `$93B5` in frames 900/1060. Downstream, `$EB` selects: `FC90` delay amount in NMI, `$93B5` extra-pass branch in the driver, `$CFE8/$CFEE` PPU routine choice, `$936E` `$8001/$904D` transition variant.
- **Confidence:** execution/values OBSERVED; interpretation as PAL/NTSC timing-classification **INFERRED** (not mapped to exact CPU/PPU ratios).

---

## 6. Data and state reconstruction

### 6.1 Globals and non-channel state (CPU RAM, 1 byte unless noted)

| Address | Proposed name | Observed values | Interpretation / evidence | Confidence |
|---|---|---|---|---|
| `$0300` | song request / loaded sentinel | 0xAB (frames 600/960/1200); 0x00 (frame 620 trace); 0x5F (frame 240 unrelated) | `$EFF0` writes requested id; `$93E4` treats 0=silence, 0xAB=loaded, other=load song; `$94AF` sets 0xAB | STRONGLY INFERRED |
| `$0301` | SFX request id | 0x00 (600/960/1200); 0x19 in frame 240 sprite record | read/cleared by `$9962`; no confirmed sound writer | UNKNOWN |
| `$0332` / `$0333` | tempo reload / tick counter | 06/02 (600), 06/03 (960), 06/06 (1200) | loaded from `$9CE4`; gates `$0324` decrement and command fetch | STRONGLY INFERRED |
| `$03CE` / `$03CF` / `$03D0` | current song / pending song / switch countdown | 01/00/00 (600); 0B/0B/05 (960); 0B/0B/00 (1200); `$D4F6` read 0x41 at 900 trace, 0x00 at 1060 | `$EFF0` sets current & clears countdown; `$84D2` arms pending+0x78; NMI decrements and switches | STRONGLY INFERRED |
| `$074E` | PAL extra-pass divider | not executed (`$EB=0`) | incremented when `$EB!=0`; at ≥5 runs extra channel loop | STRONGLY INFERRED (mechanism); purpose INFERRED |
| `$8F` | force-audio gate | 1 (frame 600, frame 620 trace), 0 (frames 900/1060, F209 reads) | set by `$92AA` and many transition/init routines; clears `$8E` effect; driver plays if set | STRONGLY INFERRED |
| `$8E` | pause/mute flag | 0 (600/960/1200; 900/1060 trace) | toggled by Start via `$F209`; driver silences & skips when `$8F==0 && $8E!=0` | STRONGLY INFERRED |
| `$8D` | Start-button latch | 0 (trace) | edge-detect state for `$F209` | OBSERVED |
| `$0D/$0E` | controller 1/2 state (merged into `$0D`) | `$0D`=0x00 (frame 900), 0x01 (frame 1060, Right held) | bit0 Right,1 Left,2 Down,3 Up,4 Start,5 Select,6 B,7 A | STRONGLY INFERRED |
| `$EB` | timing/region flag | 0 (frames 900/1060 trace at `$D4D3`, `$93B5`; RAM 600/960/1200) | set by bank9 `$BA89`; steers PAL-like branches/delays | value OBSERVED; meaning INFERRED |
| `$93` | room/area index | 0 (frames 960/1200) | indexes `$899A` room→song table; `$899A[0]=0x0B` matches playing song | INFERRED |
| `$03D5` | last SFX id | 0 (not written in session) | set by `$F98D` before table lookup | OBSERVED static |
| `$13` | NMI frame flag | 0x80 set in NMI; main loop `$EF61/$EF63` polls bit7 | synchronization flag | OBSERVED |
| `$01–$06` | transient pointers | — | `$01/$02` track-list ptr, `$03/$04` command-stream ptr, `$05/$06` arpeggio ptr; shared ZP scratch | OBSERVED static |

### 6.2 Per-channel state `address + X` for `X ∈ {0,4,8,12}` (`$0302–$03B3`)

The full 40-field map is in `semantic_model.json` (`D_C01`…`D_C40`). Summary grouped by function; all addresses are **base + X**:

| Group | Fields (base) | Observed example (frame 960 ch1) | Confidence |
|---|---|---|---|
| Flags/mode | `$0302` vibrato active, `$0303` arpeggio active, `$0304` bend mode | `$0302`=1, `$0303`=0, `$0304`=0 | STRONGLY INFERRED / INFERRED |
| Stream cursor | `$0305` command offset, `$0313` duration reload, `$0314` arpone index, `$0323` pattern-list pos, `$0324` duration counter, `$0325` instrument×8 | `$0305`=09, `$0313`=01, `$0324`=01, `$0325`=08 | OBSERVED |
| Track pointer | `$0315` lo, `$0322` hi | `$0315`=79, `$0322`=A7 → $A779 | OBSERVED |
| Pitch / note-parameter pair | `$0344` note, `$0334/$0335` low byte cur/base, `$0336/$0337` high byte base/cur | note=`1A`, pair `0x02F9` base, current `0x02FA` | OBSERVED |
| Vibrato | `$0347` phase, `$0354` step, `$0355` phase length, `$0356` counter | phase=01, step=01, length=02, counter=01 | STRONGLY INFERRED |
| Arpeggio | `$0345` length, `$0346` step counter | 0 / 0 (inactive) | INFERRED |
| Note-off/slide | `$0365` last note, `$0366/$0367` slide delay reload/counter | `$0365`=1A, `$0366`=00, `$0367`=00 | OBSERVED |
| Envelope | `$0375/$0376` fade-in reload/counter, `$0377/$0384` fade-out interval/counter, `$0385` release rate, `$0386` target, `$0387` current | `$0375`=00, `$0377`=02, `$0384`=01, `$0385`=05, `$0386`=0D, `$0387`=0C | STRONGLY INFERRED |
| Bend | `$0312` bend rate | 0 | INFERRED |
| SFX section | `$0394` saved arp flag, `$0395` saved slide delay, `$0396` saved instrument, `$0397` SFX slot/id, `$03A4` SFX duration, `$03A7` SFX active marker | `$0395`=0A, `$0396`=08, others 0 | INFERRED (SFX) / OBSERVED static (save/restore sites) |

**Channel-specific hardware meaning (must not be generalised):** `$0334–$0337` are shared RAM note-parameter bytes consumed by note setup/vibrato/bend and written to `$4002/$4003,X`, but their hardware targets differ per channel: X=0/4 pulse1/2 period low/high (`$4002/$4003`, `$4006/$4007`); X=8 triangle period low/high (`$400A/$400B`, upper bits of `$400B` length-counter load); X=12 noise period (`$400E`) and noise length-counter load (`$400F`), where `$400F` is **not** a pitch-period high byte. Similarly `$0387`/the control byte is ORed into `$4000,X`: pulse/noise control or the triangle linear counter at `$4008`, not a uniform volume register. See §4.2 and `D_C14`–`D_C17` / `D_C34`.

Evidence per field: multiple static read/write sites (listed in JSON) plus RAM snapshots frames 600/960/1200; fields with only one/two static sites (`$0312`, `$0385`, `$0394`–`$03A7`) carry lower confidence. Names are proposed semantics, not asserted as original symbol names.

### 6.3 Channel identity: what the four slots are

- Slots X=0,4,8,12 correspond to APU channel register blocks. This is **OBSERVED** at the register-address level (`$4000/$4004/$4008/$400C`, `$4002/$4006/$400A/$400E`, `$4003/$4007/$400B/$400F`) and STRONGLY INFERRED as pulse1/pulse2/triangle/noise. The code does not name instruments per channel; a song's track list assigns pattern streams to each slot.
- Runtime evidence at frames 960/1200 shows all four slots active for song 0x0B: ch0 long rest (instrument 5, note 0x34, output `$4000` value 0x10 = base control byte OR 0 envelope), ch1/ch2 instruments 1 with vibrato active and decaying envelopes (`$4000` values 0xF9–0xFD at `$4004`/`$4008`), ch3 instrument 6 (noise slot) with note 0x11 (`$400C` value 0xB0) and its own vibrato parameters (step 3, period 1).
- **Channel-specific register semantics:** the shared stride-4 RAM layout does not imply identical hardware semantics. Effective writes: X=0 `$4000/$4002/$4003` (pulse1), X=4 `$4004/$4006/$4007` (pulse2), X=8 `$4008/$400A/$400B` (triangle linear counter/period; `$4008` is not volume), X=12 `$400C/$400E/$400F` (noise control, noise period, noise length-counter load; `$400F` is not a pitch-period high byte). See §4.2.

### 6.4 Instrument table decode (bank 8 `$ADB1–$AE60`, 22 rows × 8 bytes)

Row layout (bytes named by CPU addresses in the code):

| Byte | Used by | Meaning | Confidence |
|---|---|---|---|
| `ADB1` (row+0) | `$9849` | high nibble = fade-in interval (`$0375/$0376`); low nibble = fade-out interval (`$0377/$0384`) | STRONGLY INFERRED |
| `ADB2` (row+1) | `$9849` | high nibble = target volume `$0386`; low nibble = release/decay interval `$0385` | STRONGLY INFERRED / INFERRED for low nibble |
| `ADB3` (row+2) | `$95F0-$969D` | Channel control byte base, ORed with `$0387` and written to `$4000,X`: for pulse1/2 (`$4000/$4004`) duty bits 7–6, length-halt 5, constant-volume 4, volume 3–0 (low nibble 0 in all rows); for triangle (X=8, `$4008`) this is the linear counter, not volume; for noise (X=12, `$400C`) bits 7–6 are unused | STRONGLY INFERRED |
| `ADB4` (row+3) | `$981D` | vibrato step `$0354` (0 = no vibrato) | STRONGLY INFERRED |
| `ADB5` (row+4) | `$981D` | vibrato phase length `$0355` | STRONGLY INFERRED |
| `ADB6` (row+5) | `$9647`/`$9528` | bend rate `$0312` (0 in all rows) | INFERRED |
| `ADB7` (row+6) | `$9647` | bend mode `$0304` (0 in all rows) | INFERRED |
| row+7 | — | unused/padding | OBSERVED (no read site) |

Rows used by patterns: `FA` operands 0–10 and 14–21 (11, 12, 13 not referenced). Observed rows for the captured songs: 1 (`ADB1=02 ADB2=D5 ADB3=F0 ADB4=01 ADB5=02`), 3 (`00 F2 70 01 02`), 5 (`00 00 10 00 00`), 6 (`01 80 B0 00 00`), 7 (`01 D0 30 03 01`); runtime RAM fields and `$4000,X` effective register values (`$4000/$4004/$4008/$400C`) match these exactly.

### 6.5 SFX data tables (static only)

- SFX instrument table `$9C32–$9CD9` (21 rows × 8) mirrors `ADB1–ADB7` at `9C32–9C38`, plus a 9th byte `$9C39` for special effects (static interpretation: 1 = XOR high RAM byte $0337 with `ADB5,Y`; 2 = swap low/high RAM bytes $0334/$0337; observed in row bytes: rows 0x20→1, 0x28→0, 0x30→0, etc.; exact per-id behaviour INFERRED and unexercised in capture).
- Fixed-bank `$FF00–$FF29` 21 pairs `(note, duration)` read at `$98C3/$98C9`.
- `$9CDA/$9CDF` 5-byte maps read by `$9962` (never executed).
- **Confidence:** table locations/sizes OBSERVED; SFX path/table use INFERRED (static only; all SFX handlers/tables unexercised in the captured session, CDL code/data 0); audible outcomes UNKNOWN.

### 6.6 CDL-confirmed data-read model

For the two songs actually played, predicted reads match CDL flags exactly (details in §7.4 and EVIDENCE_INDEX §5.2): song 1 and song 0x0B channel-pointer entries, pattern pointer entries for IDs 0,1,4,22,40,97,98, pattern stream ranges, period-table bytes for every played note, instrument table bytes per instrument. This independently confirms the table interpretations, not merely the code layout.

---

## 7. Runtime correlation

### 7.1 Scheduling and bank switching

- Dense windows exist at frames 1, 19, 20, 21, 22, 620, 900, 1060. Each of frames 620, 900, 1060 contains exactly **one** `$93A2` entry (NMI once per frame), triggered by `$D50B JSR $93A2` while `active_bank=8`, preceded by mapper write `$C012 ← 0x08` at `$D4F3`/`$D4F6`, and followed (after the driver returns) by `$D50E PLA; $D50F TAX; $D510 STA $C00A,X` with `X=0` producing mapper write `$C00A ← 0x00` at cycle 31,540,416 in frame 1060 and returning to main loop `$EF63`.
- This is a direct runtime confirmation of the static bank save/restore design and of cross-bank site **S003_D50B** (bank 8 `$93A2`); the Phase 2 runtime join table also lists S003 as `matches_static_target` with target bank 8 and first frame 620.
- Note: the trace's `frame` label has a documented one-frame callback offset; cycles are used for ordering and are internally consistent (frame 900 window spans 6,506 cycles at cycles 26,772,672–26,779,178; frame 1060 window spans 6,504 cycles at 31,537,555–31,544,059).

### 7.2 Executed driver paths in dense windows

| Frame | What the dense window shows | What it does not show |
|---|---|---|
| 620 | `$92AA` vblank poll (`$92B2/$92B5` ×34), `$92B7 LDA #$01`, `$92B9 JSR $FA45` (bank 8); one `$93A2` call with `$8F=1`, `$8E=0`, `$EB=0`; `$93CD STA $4015` A=0x0F; then all four channels take the `$0300==0` branch (`$93E9 STA $4015` A=0) → silence | Later channels/paths after `$93E9`; `$92AA` end; `$D3BD` tail |
| 900 | One `$93A2` call with `$8F=0,$8E=0,$EB=0`; `$93CD STA $4015` A=0x0F; 4 channel passes through existing-song path `$9441` → `$944D` (tempo `$0333` nonzero → skip duration/fetch) → envelope/vibrato/arpeggio-check/bend-check/tail; observed `$969D STA $4000,X` (A=0x10/0xF7/0xFB/0xB0 at X=0/4/8/C) and `$973A STA $4002,X` (A=0x57 at X=4, 0xD4 at X=8); two `$97BF/$97DA` checks per channel; `$D4F6` countdown read A=0x41 | Command fetch, new-song init, FA/F9/duration/note setup, instrument loader, FD parser, SFX path, bend arithmetic |
| 1060 | Same structure; `$D4F6` read A=0x00 (`BEQ $D50B`); `$969D` A=0x10/0xF9/0xFD/0xB0; `$9705 STA $4002,X` A=0x80 (X=4) and 0xD6 (X=8) (vibrato add branch); `$9705`/`$973A` combinations show oscillating vibrato phase; bank restore at `$D50E–$D510` and RTI→`$EF63` | Same unobserved blocks as frame 900 |

The difference between frames 900 and 1060 in vibrato branch (`$973A` subtract vs `$9705` add) and register values shows the vibrato state machine running across frames; RAM captures at 960 and 1200 show `$0347` vibrato phase changing (ch1 01→03, ch2 01→00) and envelope/period values changing. **[OBSERVED]** Effective register addresses: `$969D STA $4000,X` reaches `$4000/$4004/$4008/$400C` for X=0/4/8/12; `$9705/$973A STA $4002,X` reaches `$4006` (X=4 pulse2 period low) and `$400A` (X=8 triangle period low). The arpeggio/bend/SFX blocks are check-only or unexecuted in these windows (not runtime behaviour claims).

### 7.3 State correlation with RAM snapshots

- **Frame 600 (title screen context from PoC screenshots G1/G2):** `$0300=$AB`, `$8F=1`, `$8E=0`, `$03CE=01`, `$03CF=00`, `$03D0=00`; channel pointers `9CF8/9D2F/9D5A/9D77`; tempo `$0332=06`; note values `39/29/1D/00`; instruments `18/18/08/28`; durations `01/01/01/3F`; command offsets `0A/0A/0A/00`. Decoded song-1 track lists begin `[1,1,5,5,5,5,9,…]`, `[4,4,6,…]`, `[22,22,14,…]`, `[0,24,24,…]`; pattern 1 at `$9D98` starts `FA 03 F9 0A 70 34 35 71 37 39 35 …` — matching instrument 3 (`$18`), slide delay `0A`, duration reload `01` (from opcode `71`), current note `0x39` at stream offset `0A`. **[STRONGLY INFERRED match; all values observed]**
- **Frames 960 and 1200 (in-game room scene; PoC G3–G6):** `$0300=$AB`, `$8F=0`, `$8E=0`, `$03CE=$03CF=0x0B`, `$03D0=0x05` (960) / `0x00` (1200), `$93=0`; channel pointers `A769/A779/A77B/A77D`; tempo 06. Decoded song-0x0B lists: ch0 `[0,99,99,100,100,99,99,101,…]`, ch1 `[98]`, ch2 `[97]`, ch3 `[40]`. Pattern 0 at `$9D93` is `FA 05 AF 00 FF` → instrument 5 (`$28`), duration reload `0x3F`, rest; this matches RAM ch0 `$0313=3F`, `$0325=28`, `$0324` 0x35→0x18, note 0x34 (carried from previous note). Ch1/ch2/ch3 consume patterns 98/97/40 (all marked by CDL data flags; ch0 pattern 99 at `$A7A7` not yet reached). **[STRONGLY INFERRED; observed values]**
- **Frame 240 (logo screen; PoC G1):** `$0300-$030F = 5F 19 02 A1 5F 1A 02 99 …`, repeating 4-byte `(X, tile, attr, Y)` records, not sound state; bank 12 `$B500/$B7B4` writes this buffer. **[OBSERVED]**
- **Music switch countdown:** frame 900 trace `$D4F6` sees `$03D0=0x41`; RAM 960 has `0x05`; 0x41 − 60 frames = 0x05; frame 1060 trace sees 0x00; RAM 960/1200 have `$03CE=$03CF=0x0B`, so no pending change fires. **[OBSERVED]**

### 7.4 CDL coverage vs trace windows

CDL is cumulative over the full 1200-frame CDL session; the trace's dense EXEC windows are bounded to 2,000 instructions each. The join in `cdl_analysis.json` reports 1,039/1,039 unique executed PRG offsets marked code (`agreement_ratio=1.0`), including banks 0, 8, 11, 12, 15.

CDL contribution beyond the dense windows (computed per block from `dizzy_session.cdl`):

- **Executed in the full session, not visible in dense windows:** bank-8 `$93F4–$9495` new-song init/table load (77/77 + 60/60 bytes), `$94C9–$9508` command fetch (50/64), `$9549–$9571` FA instrument (41/41), `$9572–$958C` F9 (27/27), `$958D–$9598` duration (12/12), `$9599–$9654` note setup (176/188), `$9672–$9690` envelope (improved coverage), `$96DB–$975A` vibrato (107/128), `$981D–$988E` vibrato setup + instrument loader (35/44 + 58/70), and the **non-SFX** half of `$944D–$949A`; bank 9 `$BA89–$BAED` region detect (89 bytes); bank 8 transition variant `$8001–$80BD`.
- **Never executed in the session:** bank-8 SFX path `$988F–$993D` (0/175), SFX restore `$993E–$9961` (0/36), SFX request `$9962–$9979` (0/24), FD arpeggio parser `$97FD–$981C` (0/32), bend arithmetic `$975B–$97BC` (only 5 check bytes of 98), arpeggio play body `$96A0–$96DA` (only 5 check bytes of 59), fixed-bank F98D SFX trigger (absent), bank-8 `$904D` variant (0), PAL branch `$93B5–$93CA` (4/22 check bytes only).
- **Data-read flags:** positive flags at exact predicted bytes for song table entries (song 1 at offsets +1; song 0x0B at +0x0B), pattern pointer entries (IDs 0,1,4,22,40,97,98), pattern stream ranges, both period-table bytes for all 23 distinct notes in played patterns, instrument table bytes matching code-path-specific reads (e.g., instrument 5 `ADB1/ADB2` unread because its only occurrence is a rest), and indirect-data ranges for track lists/pattern streams. Negative flags at SFX tables (`$9C32–`, `$9CDA–`, `$FF00–`, `$F9AE–`) corroborate that the SFX subsystem was untouched.

**Caveat:** CDL flags are cumulative and first-access-only (documented in `cdl_analysis.json` notes); a missing flag is not proof of non-access under all conditions, while a present flag is positive evidence.

### 7.5 What runtime evidence does not cover

- No dense window covers frames 2–18, 23–619, 621–899, 901–1059 (except startup windows 19–22); away from the windows only mapper-write events (all 11,581 writes, uncapped) and watchpoint hits (52 logged of 652 hits) exist.
- Watchpoint events: 52 logged, capped at 50 per watch; their targets and the reason for the cap should be checked before using them for precise timing (not used as primary evidence here).
- No APU output capture, no per-instruction memory-read trace, no per-frame RAM snapshot series; sound state is sampled at only two active frames (600, 960, 1200) plus register samples in dense windows.
- Inputs injected: Start at 620–623, 820–823, 920–923, 1000–1003; Right at 1060–1140. No sound-effect-triggering gameplay event (e.g., item pickup, collision) was executed, consistent with SFX remaining unexercised.

---

## 8. Reconstructed behavioural model

### 8.1 End-to-end behaviour (observed steps vs inferred steps marked)

1. **Song request (global):**
   - Any code may call fixed-bank `$EFF0` with A = song id. The observed code stores A into `$0300` (driver request) and `$03CE` (current), clears the pending-switch countdown `$03D0`, zeros DPCM direct load (`$4011`), and enables all APU channels (`$4015=$0F`). **[OBSERVED code structure, CL05; MCP decompile. The higher-level description of `$EFF0` as a "song request" API is an interpretation of that observed state write, not an additional observed fact.]**
   - On room/screen entry, bank-0 code can look up a song id from table `$899A` indexed by `$93` and either call `$EFF0` immediately (`$81AF`, `$8458`) or arm a delayed change (`$84D2`: if new id != pending `$03CF`, set `$03CF=new`, `$03D0=0x78`). **[INFERRED]**
   - At boot, `$EEDE` requests song 1; before the scene transition `$EF23` requests song 0 (silence). **[OBSERVED static; song 1 playing at frame 600 confirms the former]**
2. **NMI dispatch:** On each active NMI (`$07FE` bit7 set), fixed bank 15 handles PPU/input work, then at `$D4E9`: sets `$13=$80`, saves current bank ID read from `$8000`, selects bank 8 (`$C012`), decrements `$03D0`; if it reaches 0 and `$03CF != $03CE`, calls `$EFF0` with A=`$03CF`; calls bank-8 `$93A2`; restores the previous bank via `$C00A+X`; returns. **[OBSERVED static and runtime]**
3. **Audio gate and channel loop (`$93A2`):**
   - If `$8F==0` and `$8E!=0`: write `$4015=0`, delay `$FC90($EB)`, return (muted). **[OBSERVED static; effect INFERRED]**
   - If `$EB!=0`: every 5th frame increment `$074E` and when it reaches 5 run an extra channel pass (`$93CB`) via stack-return trick, then run the normal 4-channel pass. **[OBSERVED static; unexercised, purpose INFERRED]**
   - Transfer to channel-loop helper `$93CB`: write `$4015=$0F`; run channel pass for X=0,4,8,12 (JSR at `$93D2/$93D7/$93DC`, tail JMP at `$93E1`). **[OBSERVED]**
4. **New song initialisation (`$945A`):** If `$0300` is neither 0 nor `$AB`, load the four channel track-list pointers from the song tables and tempo from `$9CE4` using song id as index; clear APU registers `$4000–$400F`, write `$400C=$10`, `$4015=$0F`; clear per-channel cursors/counters and SFX slots; set `$0300=$AB`. **[OBSERVED static; CDL code]**
5. **Per-channel tick (for each X):**
   - Global `$0300==0` → write `$4015=0`, return (silence). **[OBSERVED runtime frame 620]**
   - SFX dispatch: `$0397,X` nonzero and != `$AB` → SFX takeover (`$988F`, static); `$AB` → SFX-active handling.
   - Tempo gate: only when `$0333==0` does `$0324,X` decrement. When it expires, if SFX active and duration `$03A4,X==0` → restore (`$993E`); else fetch the next command.
   - Command fetch: list position `$0323,X` indexes the channel's track list (pointer `$0315/$0322,X`) to obtain a pattern id; the id indexes the pattern pointer tables (`$99BE/$9A48`) to obtain a command-stream pointer; offset `$0305,X` selects the current byte.
   - Command interpreter processes non-note commands immediately until it reaches a note or rest; then it sets up the note and stops interpreting for that channel this frame. After a note/rest, if the next byte is `$FF`, it advances the track-list position (looping at a `$FF` list byte).
   - Note: `$01–$6F` loads the note byte pair from `$9B66/$9BC6` and writes `$4002/$4003,X` with channel-specific hardware meaning (pulse/triangle period; noise `$400E`/length load `$400F`; §4.2); loads envelope/vibrato via `$9849`; writes the channel control byte to `$4000,X` (`$4008` linear counter for X=8, `$400C` noise control for X=12). Rest `$00` holds last pitch and sets decay rate from `$0385`. **[Structure OBSERVED; semantic names CL33 STRONGLY INFERRED]**
   - Per-frame modulation (even on held notes): fade-in/fade-out envelope updates `$0387` and writes the control byte to `$4000,X`; vibrato (`$0302`) modifies the low note byte and writes `$4002/$4003,X` (runtime-executed path; four-phase `+,−,−,+` interpretation is INFERRED, CL28); arpeggio (`$0303`) and bend (`$0304`) modify the same RAM words and write the same channel-specific registers, but are static-only in this capture (CL14/CL27). **[Envelope/vibrato execution OBSERVED; envelope nibble semantics CL29 INFERRED; arpeggio/bend STATIC only]**
   - Tail: decrement SFX duration `$03A4,X`; for X=12 decrement `$0333` and reload from `$0332` when negative; set `$0300=$AB`. **[OBSERVED runtime frames 900/1060]**
6. **Pause and transition gating:**
   - On each NMI with rendering enabled, `$F209` checks `$8F`: if set, it clears `$8E`; else it edge-detects Start (`$0D & 0x10`) and toggles `$8E`. When `$8E=1` and `$8F=0`, the driver silences and skips updates (`$93A2`). **[STRONGLY INFERRED]**
   - During scene transition `$92AA` sets `$8F=1`, `$8E=0`; after the transition returns, `$EF35` clears `$8F`. Observed `$8F=1` at frame 600 (title) and in the frame-620 transition trace, `$8F=0` at frames 900/1060. **[OBSERVED values; role INFERRED]**
7. **SFX path (static-only semantic interpretation, never executed in capture):** A game routine calls `$F98D` with an SFX id (0–20); the routine picks a channel slot — noise for ids 1,2,3,4,7,8,9,19, otherwise pulse1/pulse2 based on `$F9C3[current song]` — and writes the id into `$0397,Y`. On the next NMI, that channel's tick sees the pending id and takes `$988F`: saves current instrument/slide/arpeggio state, loads the SFX instrument row from `$9C32`, note+duration from `$FF00/$FF01`, period from the same note tables, starts the envelope, and marks `$0397=$03A7=$AB`. When the SFX duration and note duration expire, `$993E` restores saved state. **[Structure observed static (CL15); mechanism semantics INFERRED (CL30); unexercised — CDL code/data 0, no trace events]**

### 8.2 Observations vs interpretations in the behavioural model

| Step | Observed | Inferred |
|---|---|---|
| NMI→bank 8 `$93A2`, register writes, `$C00A` restore | Exact instructions, bank values, cycles | Generality across all frames (observed at 3 windows) |
| Song 1 at frame 600, song 0x0B at 960/1200 | RAM values and pointer equality | Association with "title"/"room/hut" uses PoC screenshot timeline (EV18) |
| Pattern/command grammar, data tiling | Bytes parse and tile; runtime command examples | That unused opcodes (FB/FC/FE) behave as inferred from code only |
| Envelopes/vibrato | Code, RAM values, trace $4000/$4002 writes | Perceptual/musical effect |
| Arpeggio/bend | Code only | Behaviour and musical use |
| SFX | Code and table structure only | Activation, audible result, id mapping |
| Pause/gate | Code, `$8F/$8E` values at snapshots/frames | That Start pauses music; that transitions intend to force audio |

---

## 9. Pseudocode

The following is a traceable representation; comments give physical bank and CPU addresses. Names are proposed (not original symbols). Sections marked **[static-only]** were not exercised at runtime.

### 9.1 NMI tail (bank 15, `$D4E9–$D518`)

```text
on_nmi_tail():                                   # bank 15 $D4E9
    ram[$13] = $80                               # frame flag
    old_bank = read_cpu($8000)                   # bank ID byte at offset 0
    push(old_bank)
    write_cpu($C012, 8)                          # select physical bank 8
    if ram[$03D0] != 0:                          # $D4F6
        ram[$03D0] -= 1
        if ram[$03D0] == 0 and ram[$03CF] != ram[$03CE]:
            song_request(ram[$03CF])             # JSR $EFF0 (A retained from $D500)
    call_bank8(0x93A2)                           # JSR $93A2
    saved = pop()
    write_cpu($C00A + saved, saved)              # restore previous bank via table
    restore_regs_and_rti()
```

### 9.2 Driver entry and channel-loop helper (bank 8, `$93A2–$93E3`)

```text
sound_driver_entry_bank8():                      # bank 8 $93A2-$93CA (41 B)
    if ram[$8F] == 0 and ram[$8E] != 0:          # pause/force gate
        write_apu($4015, 0x00)                   # silence all
        delay(ram[$EB])                          # JSR $FC90 at $93B1
        return
    if ram[$EB] != 0:                            # region/PAL-like extra pass
        ram[$074E] += 1
        if ram[$074E] >= 5:
            ram[$074E] = 0
            jsr $93CB                            # JSR $93CB at $93C8 (extra pass)
            # entry into helper runs four invocations; final RTS effective target $93CB
            # re-enters helper for a second pass; next RTS returns to NMI caller $D50D
            return
    goto channel_loop_helper                     # BEQ $93CB at $93B7 (or BCC $93C1); normal single pass

channel_loop_helper():                           # bank 8 $93CB-$93E3 (25 B)
    write_apu($4015, 0x0F)                       # $93CD enable all channels
    channel_tick(0x00)                           # $93D2 JSR (X=0, pulse1 slot)
    channel_tick(0x04)                           # $93D7 JSR (X=4, pulse2 slot)
    channel_tick(0x08)                           # $93DC JSR (X=8, triangle slot)
    channel_tick(0x0C)                           # $93E1 JMP (tail; X=12 noise slot)
```

### 9.3 Channel tick / command interpreter (bank 8, `$93E4–$9848`, `$9849–$988E`)

```text
channel_tick(X):                                 # bank 8 $93E4; X in {0,4,8,12}
    song_state = ram[$0300]
    if song_state == 0:
        write_apu($4015, 0x00)                   # $93E9
        return
    if song_state != 0xAB:
        init_song(song_state)                    # $945A (loads all 4 channels)
        finish_channel_tail(X)                   # $9496
        return
    # existing song: per-channel dispatch $9441
    sfx = ram[$0397 + X]
    if sfx != 0 and sfx != 0xAB:
        sfx_takeover(X)                          # $988F [static-only]
        ... (joins $944D)
    if ram[$0333] != 0:                          # tempo tick gate
        goto per_frame_modulation                # $9655
    ram[$0324 + X] -= 1                          # note duration counter
    if signed(ram[$0324 + X]) < 0:
        if ram[$0397 + X] == 0xAB and ram[$03A4 + X] == 0:
            ram[$0397 + X] = 0
            sfx_restore(X)                       # JSR $993E [static-only]
        else:
            fetch_and_execute_commands(X)        # $94C9
    per_frame_modulation(X):
        envelope_update(X)                       # $9655-$969F
        if ram[$0303 + X] != 0: arpeggio_apply(X) # $96A0 [static-only]
        if ram[$0302 + X] != 0: vibrato_apply(X)  # $96DB-$975A [runtime]
        if ram[$0304 + X] != 0: bend_apply(X)     # $975B-$97BC [static-only]
        if ram[$0397 + X] != 0: sfx_special(X)    # $97BF-$97FC [static-only]
    finish_channel_tail(X):
        if ram[$03A4 + X] != 0: ram[$03A4 + X] -= 1
        if X == 0x0C:
            ram[$0333] -= 1
            if signed(ram[$0333]) < 0: ram[$0333] = ram[$0332]
        ram[$0300] = 0xAB
        return

init_song(song_id):                               # $945A-$9495
    for ch, X in [(0,0),(1,4),(2,8),(3,12)]:
        lo = table[$9AD2 + ch*0x28 + song_id]
        hi = table[$9AE6 + ch*0x28 + song_id]
        ram[$0315 + X] = lo; ram[$0322 + X] = hi
        ram[$0305+X]=0; ram[$0313+X]=1; ram[$0314+X]=0
        ram[$0323+X]=0; ram[$0324+X]=0; ram[$0325+X]=0
        ram[$0397+X]=0; ram[$03A4+X]=0; ram[$03A7+X]=0
    ram[$0332] = table[$9CE4 + song_id]          # tempo
    ram[$0333] = 1
    ramp_regs 0x4000..0x400F = 0; write $400C=0x10; write $4015=0x0F
    ram[$0300] = 0xAB

fetch_and_execute_commands(X):                    # $94C9-$9654
    $01/$02 = ram[$0315+X]/ram[$0322+X]           # track-list pointer
    loop:
        pattern_id = read_ptr($01, ram[$0323+X])
        stream_ptr = table[$9A48+pattern_id]<<8 | table[$99BE+pattern_id]
        if ram[$0397+X] == 0: ram[$0304+X] = 0    # $94E3 (clear bend)
        cmd = read_ptr(stream_ptr, ram[$0305+X])
        switch cmd:
            0x00: goto rest_and_note_off(X)       # $9599
            0x01..0x6F: goto note_setup(X, cmd)
            0x70..0xF8: ram[$0313+X] = cmd - 0x70; advance_cursor(); goto loop
            0xF9: p=next(); ram[$0395+X]=p
                  if ram[$0397+X]==0: ram[$0366+X]=p; advance_cursor(); goto loop
            0xFA: p=next(); p<<=3; ram[$0396+X]=p
                  if ram[$0397+X]==0:
                      ram[$0325+X]=p; ram[$0366+X]=0; ram[$0302+X]=0; ram[$0303+X]=0
                  advance_cursor(); goto loop
            0xFB/0xFC: [static-only] if not SFX: ram[$0304+X]=1/2; ram[$0312+X]=next()
                       ram[$0303+X]=0; ram[$0302+X]=0; advance_cursor(); goto loop
            0xFD: [static-only] p=next(); ram[$0314+X]=p&15; ram[$0345+X]=p>>4
                  ram[$0346+X]=0; ram[$0302+X]=0; ram[$0303+X]=1; advance_cursor(); goto loop
            0xFE: [static-only] ram[$0332]=next(); advance_cursor(); goto loop
            0xFF: (only if fetched as command; not present in data) same as FE
        rest_and_note_off(X):
            ram[$0344+X]=0; ram[$0324+X]=ram[$0313+X]
            if ram[$0397+X]==0:
                ram[$0344+X]=ram[$0365+X]         # hold last pitch
                ram[$0377+X]=ram[$0385+X]; ram[$0384+X]=ram[$0385+X]
            goto after_note
        note_setup(X, note):
            ram[$0344+X]=note; ram[$0324+X]=ram[$0313+X]
            if ram[$0397+X]==0:
                ram[$0365+X]=note
                hi=table[$9BC6+note]; write_apu($4003+X,hi); ram[$0336+X]=ram[$0337+X]=hi   # channel-specific: pulse/triangle period high+len load; X=12 noise len load $400F
                lo=table[$9B66+note]; write_apu($4002+X,lo); ram[$0335+X]=ram[$0334+X]=lo   # channel-specific: pulse/triangle period low; X=12 noise period $400E
                ram[$0387+X]=0; load_instrument_params(X)
                if ram[$0375+X]==0: ram[$0387+X]=ram[$0386+X]
                ram[$0367+X]=ram[$0366+X]
        after_note:
            ram[$0305+X] += 1
            if read_ptr(stream_ptr, ram[$0305+X]) == 0xFF:   # $960A
                ram[$0305+X]=0; ram[$0323+X]+=1
                if read_ptr($01, ram[$0323+X]) == 0xFF: ram[$0323+X]=0
            goto per_frame_modulation

load_instrument_params(X):                        # $9849-$988E
    row = ram[$0325+X]                             # instrument id * 8
    base = 0x9C32 if ram[$0397+X] != 0 else 0xADB1
    b0 = table[base + row + 0]; b1 = table[base + row + 1]
    ram[$0375+X]=b0>>4; ram[$0376+X]=b0>>4         # fade-in interval
    ram[$0377+X]=b0&15; ram[$0384+X]=b0&15         # fade-out interval
    ram[$0385+X]=b1&15                              # release/decay rate
    ram[$0386+X]=b1>>4                              # target volume

envelope_update(X):                               # $9655-$969F
    if ram[$0375+X] != 0:
        ram[$0376+X] -= 1
        if ram[$0376+X] == 0:
            ram[$0376+X] = ram[$0375+X]; ram[$0387+X] += 1
            if ram[$0387+X] == ram[$0386+X]: ram[$0375+X] = 0
    if ram[$0377+X] != 0:
        ram[$0384+X] -= 1
        if ram[$0384+X] == 0:
            ram[$0384+X] = ram[$0377+X]; ram[$0387+X] -= 1
            if ram[$0387+X] == 0: ram[$0377+X] = 0
    row = ram[$0325+X]
    base_ctrl = table[(0x9C34 if ram[$0397+X]!=0 else 0xADB3) + row]
    write_apu($4000 + X, base_ctrl | ram[$0387+X])   # channel-specific: $4000/$4004 control, $4008 triangle linear counter, $400C noise control

vibrato_apply(X):                                 # $96DB-$975A [runtime]
    if ram[$0367+X] != 0: ram[$0367+X] -= 1; return   # delay before vibrato
    if ram[$0347+X] in (1, 2): period -= ram[$0354+X]  # subtract branch
    else:                      period += ram[$0354+X]  # add branch
    write period to $4002/$4003+X (with carry/borrow into high byte)   # channel-specific; observed X=4 -> $4006, X=8 -> $400A
    ram[$0356+X] -= 1
    if ram[$0356+X] == 0:
        ram[$0356+X] = ram[$0355+X]
        ram[$0347+X] = (ram[$0347+X] + 1) & 3
```


### 9.4 Request APIs and SFX (bank 15 / bank 8)

```text
song_request(song_id):                            # bank 15 $EFF0
    ram[$0300] = song_id; ram[$03CE] = song_id
    ram[$03D0] = 0
    write_apu($4011, 0)                           # DPCM direct load
    write_apu($4015, 0x0F)                        # enable APU channels

start_pause_toggle():                             # bank 15 $F209
    if ram[$8F] != 0: ram[$8E] = 0; return
    b = ram[$0D] & 0x10
    if b == ram[$8D]: return
    ram[$8D] = b
    if b != 0: ram[$8E] ^= 1

sfx_trigger(sfx_id):                              # bank 15 $F98D [static-only]
    y = table[$F9AE + sfx_id]
    if y == 0: y = table[$F9C3 + ram[$03CE]]
    ram[$03D5] = sfx_id
    ram[$0397 + y] = sfx_id                       # channel SFX slot

sfx_takeover(X):                                  # bank 8 $988F [static-only]
    if ram[$03A7+X] == 0:
        ram[$0396+X] = ram[$0325+X]; ram[$0395+X] = ram[$0366+X]
        ram[$0394+X] = ram[$0303+X]; write_apu($4000+X, 0)
    ram[$0325+X] = ram[$0397+X] * 8
    ram[$0366+X]=0; ram[$0302+X]=0; ram[$0303+X]=0
    y = ram[$0397+X] * 2
    ram[$03A4+X] = table[$FF01 + y]               # duration
    ram[$0344+X] = table[$FF00 + y]               # note
    load note pair from $9B66/$9BC6; write $4002/$4003+X   # channel-specific; static-only
    load_instrument_params(X)
    if ram[$0375+X] == 0: ram[$0387+X] = ram[$0386+X]
    write_apu($4000+X, table[$9C34 + ram[$0325+X]] | ram[$0387+X])
    ram[$03A7+X] = 0xAB; ram[$0397+X] = 0xAB
    [set bend/vibrato from $9C37/$9C38 or $9C35 via $981D]
    goto $944D

sfx_restore(X):                                   # bank 8 $993E [static-only]
    ram[$0325+X] = ram[$0396+X]; ram[$0366+X] = ram[$0395+X]
    ram[$0303+X] = ram[$0394+X]
    ram[$0346+X]=0; ram[$03A7+X]=0; write_apu($4000+X, 0)
    ram[$0386+X]=0; ram[$0387+X]=0

room_song_request():                              # bank 0 $84D2 fragment
    new_song = table[$899A + ram[$93]]
    if new_song != ram[$03CF]:
        ram[$03CF] = new_song
        ram[$03D0] = 0x78                          # 120 frames
```

### 9.5 Pseudocode provenance

- Every statement maps to the addresses cited in §5 and in `semantic_model.json` (`functions`, `command_set`, `data_locations`).
- Pseudocode is intentionally at the instruction-semantics level; stack tricks (`JSR $93CB`, `PLA/TAX/STA $C00A,X`) are shown as bank restore/repeat mechanisms.
- Branches marked static-only correspond to CDL code coverage 0 or check-only in §7.4.

---

## 10. Evidence ledger and confidence assessments

Full machine-readable entries are in `semantic_model.json` (`claims`, `data_locations`, `tables`, `functions`, `unresolved_hypotheses`, `artifact_inconsistencies`). Each claim carries a `statement_kind` separating direct code/data observations from runtime-executed behaviour, static semantic interpretation, and unresolved hypotheses:

- `observed_code_or_data_structure` — Directly observed instruction/data-structure layout or CDL/runtime artifact; semantic meaning of the structure may be interpreted separately.
- `runtime_executed_behavior` — Behaviour directly exercised in the captured runtime session (trace/RAM/CDL).
- `static_semantic_interpretation` — Meaning attributed to observed code/data by static reasoning; not necessarily runtime-exercised.
- `unresolved_hypothesis` — Hypothesis or unresolved question not established by the evidence.

Ledger (33 claims):

| Claim ID | Statement kind | Semantic claim | Confidence | Evidence (summary) | Source locations | Runtime | Open questions |
|---|---|---|---|---|---|---|---|
| CL01 | `runtime_executed_behavior` | The per-frame NMI handler calls a sound routine in physical PRG bank 8 at $93A2: it reads the current bank ID from $8000, pushes it, writes $C012=8, calls $93A2, then restores the previous bank via STA $C00A,X with the saved id. | OBSERVED | Static disassembly of $D4ED-$D518; Static resolver S003_D50B CONFIRMED bank 8 $93A2; Runtime mapper_write $C012<-0x08 at cycle 26774784 (frame 900) and 31539663 (frame 1060); Runtime exec $93A2 with active_bank=8; restore mapper_write $C00A<-0x00 at cycle 31540416; Bank ID bytes 00..0E at offset 0 of banks 0..14 | bank 15 $D4E9-$D518 (prg 0x3D4E9, file 0x3D4F9); bank 8 $93A2 (prg 0x213A2, file 0x213B2); cross_bank_resolution.json S003_D50B | R01, R02, R06 | None for this path. |
| CL02 | `runtime_executed_behavior` | The routine at bank 8 $93A2/$93CB-$93E4 region is a 4-channel NES APU driver: it writes $4015=$0F, iterates X=0,4,8,12, and writes $4000/$4002/$4003,X with channel-specific hardware meaning: pulse1/2 control+period ($4000-$4003, $4004-$4007), triangle linear counter+period ($4008,$400A,$400B), noise control+period+length load ($400C,$400E,$400F). It is not a uniform set of volume/pitch registers across all four channels. | OBSERVED | Static disassembly $93CB-$993D; Ghidra decompile bank08_FUN_93a2; Runtime exec $93CD STA $4015 with A=0x0F; $969D STA $4000,X with X=0/4/8/12; $973A/$9705 STA $4002,X with X=4/8; effective register addresses and standard NES APU layout | bank 8 $93A2-$93CA (entry); bank 8 $93CB-$93E3 (helper: $4015=$0F + four channel invocations); bank 8 $93E4-$993D (channel engine) | R03, R04, R05 | No audio output capture; audible effect of register values inferred from standard NES APU map.; For X=12, $400F is noise length-counter load and $400E is noise period select, not pitch-period registers; noise pitch semantics are not claimed. |
| CL03 | `static_semantic_interpretation` | The audio gate at $93A2 is: when $8F==0 and $8E!=0, silence via $4015=0 and delay FC90($EB); otherwise run updates. $8F is set to 1 by transition/init routines including $92AA and cleared after them; $8F observed 1 at frames 600 and 620, 0 at frames 900/1060. $8E is toggled by Start via $F209 and cleared when $8F!=0. | STRONGLY INFERRED | Static $93A2-$93B4, $92AA ($92AC), $EF33-$EF35, $F209-$F228; RAM frame 600: $8F=1,$8E=0; frame 900/1060 trace: $8F=0,$8E=0; frame 620 trace: $8F=1; Multiple direct STA $8F sites across banks 0,11,12,13,15 | bank 8 $93A2,X=$8F,$8E; bank 8 $92AA; bank 15 $F209 | R07, R08, R10 | $8F exact semantics beyond transition gate inferred; pause effect not audio-verified. |
| CL04 | `static_semantic_interpretation` | $EB is a timing/region flag produced by bank 9 $BA89 and used to pick PAL-like delay paths in NMI ($D4D3), driver extra pass ($93B5), and transition variant ($936E). In the captured session $EB=0 and the alternate branches were not executed. | INFERRED | Decompile bank09_FUN_ba89.c; CDL bank9 code at $BA89-$BAED; Trace frames 900/1060 read $EB=0 at $D4D3 and $93B5; CDL code 4/22 bytes in $93B5-$93CA PAL branch | bank 9 $BA89 (prg 0x27A89); bank 15 $D4D3; bank 8 $93B5,$936E | R02, R07 | NTSC/PAL classification of $EB values 0/1 inferred from threshold structure. |
| CL05 | `observed_code_or_data_structure` | Fixed-bank API $EFF0 (full 20-byte body $EFF0-$F003) stores A into $0300 (driver request) and $03CE (current song), clears $03D0, writes $4011=0 and $4015=$0F, then RTS. The NMI tail ($D4F6-$D508) decrements $03D0 once per NMI and, when it reaches 0 and $03CF!=$03CE, calls $EFF0 with A=$03CF. Sampled runtime values: $D4F6 read 0x41 at frame 900 and 0x00 at frame 1060; RAM frame 960 has $03D0=0x05, $03CE=$03CF=0x0B. | OBSERVED | MCP decompile FUN_eff0 0xEFF0-0xF003 (20 B); Static $EFF0-$F003 and $D4F6-$D508; Trace frame 900 D4F6 A=0x41; frame 1060 D4F6 A=0x00; RAM frame 960 $03D0=0x05, $03CE=$03CF=0x0B; frame 1200 $03D0=0x00 | bank 15 $EFF0-$F003 (prg 0x3EFF0-0x3F003, file 0x3F000-0x3F013); bank 15 $D4F6-$D508 | R06, R10, R12 | Pending song id 0xFF written by bank 10 $A6DC/$A82A would be passed to the driver at Y=0xFF; behavior undefined by tables and unobserved. |
| CL06 | `runtime_executed_behavior` | At frame 600 (title screen) the active song is song 1: the four channel track-list pointers in RAM equal the song-1 entries ($9CF8,$9D2F,$9D5A,$9D77) with tempo 06, and note/duration/instrument fields match decoded pattern 1 ($9D98); CDL data flags mark those table entries and patterns 0,1,4,22,40. | STRONGLY INFERRED | RAM frame 600 field decode; Song table $9AD2/$9AE6 song 1 entries; Pattern stream decode $9D98; CDL data flags 9CF8-9CF9,9D2F,9D5A,9D77,9CE5,9D93-9DB0,9DD9-9E08,A1CA-A1EB; Screenshots/PoC finding G1 (title screen) | bank 8 tables $9AD2..; RAM $0300-$03B3 | R10, R13 | Title screen identification relies on PoC screenshot timeline EV18. |
| CL07 | `runtime_executed_behavior` | At frames 960/1200 (in-game room scene) the active song is song 0x0B: channel pointers equal song-0x0B entries ($A769,$A779,$A77B,$A77D) with tempo 06; RAM song table lookup $899A[$93=0]=0x0B matches; CDL data flags mark song-0x0B table entries and patterns 0,97,98,40. CDL does not mark pattern 0x63/99 because channel 0 pattern 0 is a long rest not finished within 1200 frames. | STRONGLY INFERRED | RAM frames 960/1200 field decode; Song table and room table $899A; CDL data flags 9ADD/9AF1/9B05/9B19/9B2D/9B41/9B55/9B69/9CEF; A769-A76A, A779-A7A6, 9D93-9DB0, A1CA-A1EB; Pattern stream parser: pattern 0 duration 0x3F, ch0 list pos 1 | bank 8 tables; bank 0 $899A; RAM $0300-$03B3 | R11, R13 | Room identity (home hut) from PoC finding G6; not proven here. |
| CL08 | `static_semantic_interpretation` | Sound channel workspace is $0302-$03B3 with 4-byte stride per channel (X=0,4,8,12) plus globals $0300/$0301/$0332/$0333; field map C01-C40 is inferred from multiple read/write sites and matches RAM snapshots in frames 600/960/1200. | STRONGLY INFERRED | Static disassembly of all field accesses; RAM field decode at three frames; CDL data/code consistency | RAM $0300-$03B3; bank 8 $93E4-$993D | R10, R11, R13 | Two fields ($0312 bend rate, $0385 release rate) remain inferred from limited sites. |
| CL09 | `runtime_executed_behavior` | RAM page 3 is shared with other screens: at frame 240 (logo screen) $0300-$03FF holds 4-byte sprite records (X,tile,attr,Y) written by bank-12 $B500/$B7B4; sound state is valid only while sound engine is active. | OBSERVED | RAM frame 240 bytes e.g. 5F 19 02 A1 pattern; Disassembly bank 12 $B7B4-$B7FC writes $0300-$0303+4Y; Bank 12 $B500 clears $0300-$03FF to FF | RAM $0300-$03FF; bank 12 $B500/$B7B4 (prg 0x33500..) | R10, R12 | No conflict observed because sound engine initializes after the logo screen in this run. |
| CL10 | `observed_code_or_data_structure` | Observed dispatch structure and data layout of the pattern bytecode: 0x00 goes to the zero/rest path; 0x01-0x6F to the single-byte note path; 0x70-0xF8 to duration = opcode-0x70; 0xF9/0xFA/0xFB/0xFC/0xFD/0xFE to length-2 handlers; 0xFF is checked as pattern terminator after note/rest (also shares the >=0xFE fetch branch, which is not exercised at fetch position). All 138 pattern streams parse with zero errors and their union with 76 track lists tiles $9CF8-$ADB0 (4,281 bytes). This claim records code/data structure; semantic interpretation of opcodes is in CL26, CL27, CL33. | OBSERVED | Static disassembly $94F0-$9654; Parser validation over all 138 pointer entries; Tiling coverage 4281/4281 bytes no holes/overlaps; Runtime command examples FA/F9/DUR/NOTE in RAM state and CDL | bank 8 $94F0-$9654; data $9CF8-$ADB0 | R11, R13 | FB/FC/FE have zero occurrences in data; their semantics are static-only. 0xFF dual interpretation edge case absent in data. |
| CL11 | `observed_code_or_data_structure` | Observed music-clock code/data structure and sampled state: tempo reload $0332 is loaded from $9CE4 at song load; tempo tick counter $0333 is decremented in the channel-3 (X=0x0C) tail at $94A2-$94AA and reloaded from $0332 when negative; note duration $0324,X is decremented at $9452 only when $0333==0. Sampled RAM: $0332=06, $0333=02/03/06 and ch0 $0324=0x35->0x18 at frames 600/960/1200. Exact frames-per-tick model remains unresolved (CL32/U09). | OBSERVED | Static $944D-$9455 and $9496-$94AA; RAM $0332=06,$0333 values 02/03/06; $0324 ch0 0x35->0x18 | bank 8 $944D,$9496-$94AA | R11 | Exact frames-per-tick not fully reconciled (29 decrements over 240 frames vs nominal 7). |
| CL12 | `observed_code_or_data_structure` | Observed instrument-table structure and runtime output correspondence: 22 rows x 8 bytes at $ADB1-$AE60; code accesses bytes ADB1..ADB7 of each row; CDL data flags match exactly the bytes read for instruments 1,3,5,6,7 in the captured session; runtime $969D writes to $4000,X equal the row's ADB3 byte OR envelope field $0387 for effective registers $4000/$4004/$4008/$400C. Semantic nibble roles are treated separately in CL29. | OBSERVED | Static $9849-$988E,$95F0-$969D; Table decode; CDL data flags per byte; Runtime $969D A values 0x10,0xF7,0xFB,0xB0 (frame 900) and 0x10,0xF9,0xFD,0xB0 (frame 1060) | bank 8 $ADB1-$AE60; $9849-$988E | R04, R13 | Instrument perceptual identity (e.g., 'bass', 'lead') not assigned; only parameters. |
| CL13 | `runtime_executed_behavior` | Runtime-executed vibrato path: frames 900/1060 execute the $96EE-$9756 block (vibrato play) and write $4002,X via $9705/$973A for X=4 (effective $4006 pulse2 period low) and X=8 (effective $400A triangle period low); RAM $0347 vibrato phase changes between frames 960 and 1200 (ch1 01->03, ch2 01->00) and $0354/$0355 values match instrument bytes ADB4/ADB5 for the active instruments. The path is runtime-exercised; the precise waveform interpretation is in CL28. | STRONGLY INFERRED | Static $96DB-$975A,$981D-$9848; Runtime trace blocks vibrato_play 44/48 events in frames 900/1060; $9705/$973A STA $4002,X observed; RAM $0347 phase and $0354/$0355 values match instruments 1/3/6 | bank 8 $96DB-$975A,$981D-$9848 | R04, R05, R11 | Exact musical effect of phase sign sequence inferred. |
| CL14 | `observed_code_or_data_structure` | Non-execution facts for arpeggio and continuous pitch bend in the captured session: CDL code bytes in $97FD-$981C (FD parser/apply) = 0/32; $96A0-$96DA (arpeggio play) = 5/59 (only the inactive check); $975B-$97BC (bend arithmetic) = 5/98 (only the mode check); RAM $0303/$0304 are 0 at frames 600/960/1200; all 22 instrument rows have ADB6=ADB7=0; no FB/FC/FE command appears in any of the 138 pattern streams (FD appears 52 times only in patterns not reached by played songs in this capture). | OBSERVED | CDL block coverage: cmd_FD_parse 0/32; bend_play 5/98; arpeggio_play 5/59; Runtime trace only executes check at $975B/$96A0; RAM $0303/$0304=0 frames 600/960/1200; Pattern decode: FDA total 52 but only in patterns not reached by played songs; FB/FC/FE count 0 | bank 8 $975B-$97BC,$96A0-$96DA,$97FD-$981C | R09, R11 | Semantics inferred from static code only. |
| CL15 | `observed_code_or_data_structure` | Observed static structure of the SFX subsystem: fixed-bank API $F98D-$F9AD (33 B, MCP decompile) has 54 direct JSR call sites across banks 0,1,9,10,11,12,13,14,15 with immediate ids 0-20; tables $F9AE (21 B), $F9C3 (19 B), $9C32-$9CD9 (21x8 B), $9CDA-$9CE3 (2x5 B) and fixed $FF00-$FF29 (21 pairs) are present/coherently sized; bank-8 handlers $988F-$993D, $993E-$9961, $9962-$9979 exist. All SFX code and tables are unexercised in the captured session: CDL code 0 at $988F-$9961 and F98D; CDL data 0 at SFX tables; no F98D/988F/993E/9962 trace events; RAM SFX slots $0397/$039B/$039F/$03A3/$03A4/$03A7 are 0 at frames 600/960/1200. Semantic interpretation of the mechanism is in CL30; $9962 reachability is CL16. | OBSERVED | MCP decompile FUN_f98d; Static $988F-$9979; Table sizes 21/19/21/21x8/10/42 bytes; CDL code/data 0 for SFX handlers/tables; RAM SFX slot fields 0 | bank 15 $F98D-$F9AD and $F9AE-$F9D5, $FF00-$FF29; bank 8 $988F-$9979, $9C32-$9CE3 | R09, R11, R13 | None for non-execution; semantics untested at runtime (CL30). |
| CL16 | `unresolved_hypothesis` | The 1-byte SFX request reader at bank 8 $9962 is unreferenced by direct calls, has no Ghidra function, 0 CDL code bytes, and its input $0301 has no confirmed sound-request writer (only sprite-buffer indexed writes in bank 12). | SPECULATIVE | Full PRG scan for JSR/JMP to $9962: none; MCP get_function_by_address bank08:9962: not found; CDL code 0/24 at $9962; Scan for writes to $0301 | bank 8 $9962-$9979 (prg 0x21962, file 0x21972) | — | Whether $9962 is dead code or reached indirectly is unresolved; $0301 definition as SFX request is inferred from the handler itself. |
| CL17 | `runtime_executed_behavior` | Scene transition $92AA sets $8F=1/$8E=0, clears 4 KiB of nametable, loads palette/data, runs a timed sprite-strip loop with $37 from $12 to $D4, calls bank-8 $8001 (when $EB==0) or $904D (when $EB!=0), waits for input/countdown, then tail-jumps to $D3BD. It is a transition routine with an audio-gate side effect, not part of the audio engine proper. | STRONGLY INFERRED | Decompile bank08_FUN_92aa.c and static disassembly; Runtime frame 620 executes $92B2-$92B9 in bank 8; CDL bank8 code ranges; S009_EF2B CONFIRMED bank 8 $92AA | bank 8 $92AA-$93A1 (prg 0x212AA, file 0x212BA) | R07 | Visual purpose and $8001 vs $904D distinction inferred. |
| CL18 | `observed_code_or_data_structure` | Bank-8 $8001 is a distinct routine from bank-0 $8001: the JSR $8001 at $92AA:9372 executes in bank 8 (observed via CDL bank8 code at $8001-$80BD and flat-vs-bank alias analysis), whereas the JSR $8001 at $EF3D resolves to bank 0 ($8001-$8136). The two $8001 routines differ in code and role; a flat-address view conflates them. | OBSERVED | Static resolver S010_EF3D CONFIRMED bank 0 $8001; CDL bank8 code ranges 0001-0090,009E-00BD and bank0 code 8001-801A,801D-8136; Byte comparison shows bank8 $8001 vs $904D are near-duplicate variants, not bank0 $8001; Flat Ghidra image maps bank 0 at $8000-$BFFF | bank 8 $8001 (prg 0x20001, file 0x20011); bank 0 $8001 (prg 0x00001, file 0x00011) | R07 | Exact role of the two $8001 routines beyond transition animation not fully reconstructed. |
| CL19 | `observed_code_or_data_structure` | Flat Ghidra program default mapping aliases switchable-window CPU addresses to physical bank 0; the NMI caller decompilation shows FUN_93a2() in flat space (bank 0 alias) even though the true target is bank 8 $93A2. Bank-aware overlays ($bank08::...) and the runtime active_bank=8 resolve the ambiguity. | OBSERVED | image_mapping.json flat image regions: 0x8000-0xBFFF = bank 0, 0xC000-0xFFFF = bank 15; MCP get_function_by_address(93a2) -> FUN_93a2 2 bytes in flat space vs bank08_FUN_93a2 in overlay space; decompile_FUN_d427_after.c shows FUN_93a2(); Runtime active_bank=8 at $93A2 | output/analysis-run-v2/ghidra/extracted/image_mapping.json; Ghidra project overlay spaces | R02 | None; documented Phase 2 limitation. |
| CL20 | `observed_code_or_data_structure` | Artifact inconsistency: ghidra_bank_functions.json records bank08_FUN_93a2 with a merged body 0x93A2-0x993D (1366 bytes), while the saved project read via MCP splits the region into bank08_FUN_93a2 (0x93A2-0x93CA, 41 B), FUN_bank08__93cb (25 B), FUN_bank08__93e4 (1125 B), FUN_bank08__9849 (70 B), FUN_bank08__988f (175 B), FUN_bank08__993e (36 B). Impact: function boundary claims must specify which Ghidra view is used; logical analysis in this report uses the split MCP boundaries plus raw byte disassembly. | OBSERVED | ghidra_bank_functions.json bank08_FUN_93a2 body_min/max; Live MCP get_function_by_address calls on bank08:93a2/93cb/93e4/9849/988f/993e | output/analysis-run-v2/ghidra/export/ghidra_bank_functions.json; Ghidra project ROMInspectorBankAware_6bc07e1f | — | Cause of discrepancy (auto-analysis re-split vs script-time creation) not investigated further. |
| CL21 | `observed_code_or_data_structure` | CDL coverage is consistent with static/traced execution: all 1,039 unique PRG offsets executed in dense trace windows are marked code in CDL (agreement 1.0); CDL additionally marks code bytes for driver blocks absent from the dense windows (new-song init 77/77, command fetch 50/64, FA handler 41/41, F9 27/27, DUR 12/12, note setup 176/188, vibrato 107/128, envelope loader 58/70) while SFX path (0/175), SFX restore (0/36), SFX request (0/24), FD parser (0/32) have zero code bytes. | OBSERVED | cdl_analysis.json trace_join agreement_ratio 1.0; Per-block CDL code counts computed from dizzy_session.cdl and block ranges | dizzy_session.cdl; bank_trace_events.ndjson | R13 | CDL is cumulative; no per-access order or counts. |
| CL22 | `observed_code_or_data_structure` | CDL data flags confirm data-table access: song-1/song-0x0B pointer-table entries are flagged at exactly the indices used; both bytes of the low/high period tables are flagged for all 23 distinct notes played; instrument-table bytes are flagged exactly as accessed (including absence of reads for zero-valued fields); indirect-data ranges match pattern-list and pattern-stream bytes played. For X=12 noise slot these table bytes are written to $400E/$400F (noise period/length load) and are not claimed to be pitch-period bytes. | OBSERVED | CDL flags at $9AD3,$9ADD,$9AE7,$9AF1...; Period-table flags 0x02 for notes 0x10..0x45 played; Instrument flags for inst 1,3,5,6,7; Indirect data ranges 9CF8-9CF9,9D2F-9D30,9D5A-9D5B,9D77-9D78,9D93-9DB0,9DD9-9E08,A1CA-A1EB,A769-A76A,A779-A7A6 | dizzy_session.cdl bank 8 offsets | R13 | CDL data bits are first-access only; absence of a flag can mean 'not read' or stale-bit suppression. |
| CL23 | `observed_code_or_data_structure` | The 12-byte overlap between song channel pointer table T02 ($9B5E-$9B71) and period-low table T04 ($9B66-$9BC5) is real and mutually consistent: ch3 high-byte entries for songs 8..0x13 equal the low bytes of notes 0..0x0B. | OBSERVED | Byte values 9B66-9B71 match both interpretations; All 20 song track-list pointers resolve to valid pattern lists | bank 8 $9B5E-$9B71 vs $9B66-$9BC5 | R10, R11 | Whether deliberate space reuse or coincidence is UNKNOWN; behavior is consistent either way. |
| CL24 | `runtime_executed_behavior` | The capture session ran with NTSC-like timing ($EB=0) and produced a 1200-frame session where the title song (1) played at frames ~600 and gameplay song (0x0B) at frames 960-1200; SFX never triggered and the 4th/arpeggio/bend command paths were never reached. | STRONGLY INFERRED | Runtime $EB=0; RAM frames 600/960/1200; CDL code/data coverage; Trace windows frames 1,19-22,620,900,1060 | traces/runtime_state.json, ram_frame_*.bin, dizzy_session.cdl | R10, R11, R13 | Absence of events in a bounded 1200-frame capture is not proof of unreachability in full gameplay. |
| CL25 | `static_semantic_interpretation` | Bank-8 routines $8001-$80BD and $904D-$90F8 are near-duplicate transition-animation helpers that read local table $80BE and fixed-bank tables $FD00/$FE00; $92AA selects $8001 when $EB==0 and $904D when $EB!=0. In the captured session $8001 executed (CDL code 0001-0090,009E-00BD) and $904D did not. | STRONGLY INFERRED | Static disassembly of both routines shows identical structure with small delay-count differences; Call sites $9372/$9378 guarded by LDA $EB/BNE; CDL code ranges bank8 0001-0090,009E-00BD executed; 904D-90F8 = 0 | bank 8 $8001-$80BD (prg 0x20001, file 0x20011); bank 8 $904D-$90F8 (prg 0x2104D, file 0x2105D); bank 8 $936E-$937B | R07, R13 | Exact timing/region calibration and visual result not validated. |
| CL26 | `static_semantic_interpretation` | Static semantic interpretation of the bend-command and tempo-command handlers: opcodes 0xFB/0xFC set bend mode $0304=1/2 with rate $0312=operand and clear $0303/$0302; opcode 0xFE sets tempo reload $0332=operand (0xFF at command-fetch position shares the same handler). These handlers have zero occurrences in all 138 pattern streams and the >=0xFE handler body ($94FB-$9507) is not marked code in CDL; the bend handler body ($951F-$9548) is unexecuted. The interpretation is therefore static-only and not runtime-confirmed. | INFERRED | Static disassembly $94F7-$9507,$951F-$9548; Pattern parser: FB/FC/FE count 0; CDL code does not cover handler bodies (only dispatch comparisons) | bank 8 $94F7-$9507 (tempo/FF fetch branch); bank 8 $951F-$9548 (bend commands) | — | Semantics and musical effect unvalidated; 0xFF dual role edge case not present in data at fetch positions. |
| CL27 | `static_semantic_interpretation` | Static semantic interpretation of arpeggio and continuous pitch bend mechanics: opcode 0xFD sets arpeggio index $0314 (low nibble) and length $0345 (high nibble), clearing $0302 and setting $0303; the $96A0-$96DA path adds offsets from pointer table $997A sequences to the current note and rewrites the period; bend modes $0304 add/subtract $0312 to/from period low (modes 1/2) or high (modes 3/4) at $975B-$97BC. These paths were not executed in the captured session (CL14); no runtime behaviour or musical effect is claimed. | INFERRED | Static disassembly $9509-$951A,$96A0-$96DA,$97FD-$981C,$975B-$97BC; CDL coverage 0/5 bytes as in CL14; RAM flags 0 and instrument ADB6/7 zero | bank 8 $96A0-$96DA,$975B-$97BC,$97FD-$981C,$997A-$99BD | — | Exact arpeggio sequence semantics and bend pitch direction/rate unvalidated; static inference only. |
| CL28 | `static_semantic_interpretation` | Static semantic interpretation of the vibrato waveform/parameter roles: the code at $96DB-$975A uses phase counter $0347 (0..3) to add the step ($0354) in phases 0 and 3 and subtract it in phases 1 and 2, reloading the phase length from $0355; step/period are loaded from instrument bytes ADB4/ADB5 by $981D-$9848. The vibrato path itself is runtime-exercised (CL13), but this four-phase interpretation and parameter role mapping are inferred from code and RAM values rather than from audio observation. | INFERRED | Static $96DB-$975A,$981D-$9848; RAM $0347/$0354/$0355 values match ADB4/ADB5; Runtime trace executes vibrato blocks (CL13) | bank 8 $96DB-$975A,$981D-$9848 | R04, R05, R11 | Exact audible pitch trajectory not captured; phase/waveform interpretation inferred. |
| CL29 | `static_semantic_interpretation` | Static semantic interpretation of envelope parameter roles: instrument byte ADB1 high nibble -> fade-in interval ($0375/$0376), low nibble -> fade-out interval ($0377/$0384); ADB2 high nibble -> target volume ($0386), low nibble -> release/decay rate ($0385) used on note-off/rest ($95B2-$95B8); $0387 ramps toward target and is ORed into the channel control byte. Supported by code and RAM evolution (e.g., ch1 envelope $0387 0C->0A, target 0D; ch2 0C->0D), but nibble-role naming and musical meaning are inferred, not audio-validated. | INFERRED | Static $9849-$988E,$95B2-$95B8,$9655-$969F; RAM frames 600/960/1200 envelope fields; Runtime $969D writes equal ADB3\|$0387 | bank 8 $9849-$988E,$9655-$969F,$95B2-$95B8 | R04, R11 | Exact distinction between ADB1-low fade-out and ADB2-low release rate inferred from rest branch; audible envelope shape unvalidated. |
| CL30 | `static_semantic_interpretation` | Static semantic interpretation of the SFX dispatch/override/restore mechanism: $F98D chooses a channel slot Y via $F9AE[id] (nonzero=$0C noise slot) or $F9C3[current song] (0/4), stores the id at $0397,Y; the channel engine at $9441 routes a nonzero id other than $AB to $988F, which saves current instrument/slide/arpeggio state ($0396/$0395/$0394), loads SFX instrument row $9C32+id*8, note/duration pair $FF00+2*id, period from $9B66/$9BC6, special effect $9C39, and marks $0397=$03A7=$AB; $993E restores saved state when $03A7/$0397==$AB and SFX duration $03A4==0 at note expiry. All of this is static-only and unexercised in the captured session (CL15); audible SFX behaviour and id mapping are unknown. | INFERRED | MCP decompile FUN_f98d; Static $988F-$993E; Table structures $9C32,$9CDA,$F9AE,$FF00; CDL code/data 0 for all SFX paths/tables | bank 15 $F98D-$F9D5,$FF00-$FF29; bank 8 $988F-$9961,$9C32-$9CE3 | — | Audible results and per-id effect names unknown; runtime unverified.; Relationship of $9962/$0301 to F98D path unresolved (CL16). |
| CL31 | `static_semantic_interpretation` | Static semantic interpretation of song switching and room mapping: bank-0 $84D2 reads song id table $899A indexed by $93, compares with pending $03CF, stores pending and arms $03D0=0x78 so the NMI later calls $EFF0 when the countdown expires and pending differs from $03CE; bank-0 $81AF/$8458 request $899A[$93] immediately. The counter mechanics are observed (CL05), but the interpretation of $93 as a room/area id, the 120-frame delay as a music transition delay, and table $899A as a room->song map are inferred; the delayed JSR $EFF0 itself was not observed in captured windows. | INFERRED | Static $84D2-$84EB,$81AF,$8458,$D4F6-$D508; RAM $899A[0]=0x0B matches song observed at 960/1200; Trace/RAM counter samples (CL05) | bank 0 $84D2,$899A; bank 15 $D4F6-$D508 | R06, R10, R12 | $93 room naming not proven; delayed switch call not observed directly; pending 0xFF unresolved. |
| CL32 | `unresolved_hypothesis` | Unresolved exact timing model: a simple model of one $0324 decrement every 7th frame (tempo reload 06 with counter wrap) predicts ~34 decrements over the 240 frames between RAM snapshots 960 and 1200, while ch0 $0324 decreases 0x35->0x18 (29). The cause (capture phase/frame-label offset, an unmodelled decrement condition, or a different effective tick period) remains unresolved; qualitative tempo gating is observed (CL11), exact frames-per-tick is not established. | SPECULATIVE | RAM frames 960/1200 $0324,$0332,$0333 values; Static $944D/$9496-$94AA | RAM $0300-$03B3; bank 8 $944D,$9496-$94AA | R11 | Requires per-frame watchpoint trace of $0324/$0333 to resolve (see U09). |
| CL33 | `static_semantic_interpretation` | Static semantic interpretation of the exercised command semantics: opcode 0x00 is a rest/note-off path that copies last note $0365 to $0344 (holds pitch), sets fade-out timing from $0385 and does not call the instrument loader; 0x01-0x6F is a note path (reload duration, period tables, instrument envelope, channel register writes); 0x70-0xF8 sets duration reload to opcode-0x70; 0xF9 sets slide delay $0395/$0366; 0xFA sets instrument index $0325/$0396=operand*8. These interpretations are inferred from handler code and supported by runtime RAM values matching decoded patterns at frames 600/960/1200, but the names/roles remain proposed semantics. | STRONGLY INFERRED | Static $94F0-$9654; RAM frames 600/960/1200 note/duration/instrument/offset values; CDL data flags matching table reads; Runtime $4000/$4002 writes | bank 8 $94F0-$9654 | R04, R05, R10, R11 | Rest/note-off perceptual behaviour inferred; unexercised opcode semantics separated in CL26/CL27. |

**Confidence distribution in `semantic_model.json`:** functions 7 OBSERVED, 4 STRONGLY INFERRED, 6 INFERRED, 1 SPECULATIVE (18 total); data records 16 OBSERVED, 20 STRONGLY INFERRED, 13 INFERRED, 1 UNKNOWN (50); tables 4 OBSERVED, 3 STRONGLY INFERRED, 5 INFERRED (12); claims 15 OBSERVED, 9 STRONGLY INFERRED, 7 INFERRED, 2 SPECULATIVE (33); claim statement kinds: observed_code_or_data_structure 12, runtime_executed_behavior 8, static_semantic_interpretation 11, unresolved_hypothesis 2.

---

## 11. Contradictions and unresolved questions

### 11.1 Artifact inconsistencies (I01–I11; numbering matches `semantic_model.json`)

1. **Ghidra function-boundary discrepancy (I01/CL20).** `ghidra_bank_functions.json` records `bank08_FUN_93a2` with body `bank08::93a2–bank08::993d` (reported `body_size` 1,366 B; note added during Phase 5 documentation review: the inclusive range `$93A2–$993D` is 1,436 bytes (`0x993D−0x93A2+1`), so the export's `body_size` field does not equal its own inclusive range endpoints — documented here, JSON left unchanged), whereas the saved project queried via MCP splits the region into `bank08_FUN_93a2` (`$93A2–$93CA`, 41 B), `FUN_bank08__93cb` (25 B), `FUN_bank08__93e4` (`$93E4–$9848`, 1,125 B), `FUN_bank08__9849` (70 B), `FUN_bank08__988f` (`$988F–$993D`, 175 B) and `FUN_bank08__993e` (36 B). **Impact:** statements like "the driver function" must name the view; this report uses the split MCP boundaries and raw bytes. The export decompile file contains stack-relative artifacts (`BADSPACEBASE`, `register0x22`) not present in the actual machine code semantics; the raw disassembly is authoritative.
2. **Flat address space vs physical banks (I02/CL19).** The flat 32 KiB Ghidra image maps bank 0 at `$8000–$BFFF` and bank 15 at `$C000–$FFFF`. Flat decompilations show `FUN_93a2()` (alias to bank 0 byte at `$93A2`, a 2-byte flat function) and treat both `$8001` calls as the same address. **Impact:** bank-qualified overlays (`bank08::93a2`) and runtime `active_bank=8` are required; conclusions in this report preserve physical banks.
3. **CDL data-flag semantics (I03).** Flags are first-access only, distinguish direct vs indirect (`0x02` vs `0x20`), and CHR-RAM is not persisted. **Impact:** only positive flags are used as evidence; absence is used only in combination with code coverage and trace (e.g., SFX path 0 code bytes + no trace).
4. **Table overlap (I04/CL23).** Song channel high-byte table (`$9B5E–$9B71`) and period-low table (`$9B66–$9BC5`) share 12 bytes. Values are consistent for all 20 song slots and all period notes 0–0x0B. **Impact:** range definitions must share these bytes; no behavioural contradiction observed; design intent **UNKNOWN**.
5. **Page-3 RAM reuse (I05/CL09).** Sound workspace `$0300–$03B3` is overlaid with bank-12 logo sprite buffer `$0300–$03FF`. **Impact:** RAM frame 240 cannot be interpreted as sound state; state interpretation depends on active screen/song. No conflict was observed because the sound engine initializes after the logo screen.
6. **Tempo timing discrepancy (I06/U09).** RAM 960→1200 shows ch0 duration counter decrementing 0x35→0x18 (29) while `$0333` goes 03→06 with reload 06 and `$0324` nominally decrements on every 7th frame; a simple model predicts ~34 decrements in 240 frames. **Impact:** qualitative gating behaviour is solid; exact tick period is unresolved (possible capture phase/label offset or an unmodelled condition). Not normalized or silently explained away.
7. **Emulator/mapper model difference (I07, inherited from Phase 3A).** FCEUX 2.8.1 mapper 71 treats `$8000–$BFFF`/`$E000–$FFFF` writes differently from the ROM Inspector profile's monitored/CIC semantics; zero `$8000–$BFFF` writes occurred, so the difference was not exercised. **Impact:** no impact on observed `$C000–$DFFF` bank-select writes; CIC-latch claims remain static/doc-based.
8. **CDL vs dense trace coverage (I08).** Dense windows are bounded and open at fixed frames; they contain only ~6,500 cycles around the NMI entry (one `$93A2` call) and no command-fetch/new-song-init/SFX/arpeggio code. CDL over the full session shows those blocks executed (except SFX/FD/bend bodies). **Impact:** runtime claims are limited to observed paths; CDL code/data flags supply the rest with appropriate confidence reduction.
9. **CDL session vs integration run (I09).** Separate FCEUX sessions with same frame-numbered inputs; code agreement 1.0 and data/state consistency strongly support determinism but are not identical instrumentation. **Impact:** cross-artifact matches are consistent; minor timing differences (frame labels) are possible.
10. **$9962 unrepresented in Ghidra (I10).** No function object, no caller, no CDL code; only raw bytes. **Impact:** modelled as a speculative grouping, not a confirmed routine.
11. **Ghidra project index timestamp refresh (I11).** Opening the existing project read-only for the Phase 4 MCP session refreshed `ROMInspectorBankAware_6bc07e1f.rep/idata/~index.dat` and `versioned/~index.dat`; both are byte-identical to the existing `~index.bak` files (`cmp -s`), and no `.gpr`, `.prp`, program database or other project files were modified. **Impact:** no project content change; only index-file modification timestamps updated.

**Preserved non-inconsistency observation — $8001 dual-bank collision (CL18; not an I-record).** `$EF3D JSR $8001` is bank 0 (bank 0 selected at `$EF30`), while `$92AA:9372 JSR $8001` is bank 8 (bank 8 active; bank-8 `$8001–$80BD` CDL code executed). The two `$8001` routines have different code; a flat call graph conflates them. **Impact:** no impact on the audio call chain (`$93A2`), but important for interpreting `$92AA`. This is a structural collision observation under I02's flat-address problem (CL18/CL19), not a separate artifact inconsistency record, so it is kept outside the I01–I11 list.

### 11.2 Unresolved hypotheses (U01–U10 in JSON)

| ID | Hypothesis | Confidence | Why unresolved | What would validate |
|---|---|---|---|---|
| U01 | `$EB!=0` extra pass (`JSR $93CB` every 5th frame) compensates soundtrack tempo on PAL-like timing | SPECULATIVE | Branch never executed (`$EB=0`) | Run with PAL timing/force `$EB=1`, measure note durations and APU write cadence |
| U02 | SFX subsystem is functional game audio not triggered by the capture script | INFERRED | 54 F98D call sites and coherent tables exist, but zero runtime execution | Exercise gameplay events or trace F98D call |
| U03 | Bank-8 `$9962` is dead code or indirectly dispatched | UNKNOWN | No direct caller, no Ghidra function, CDL 0, `$0301` writes are sprite buffer | Indirect-flow analysis or write-watchpoint on `$0301` during broader gameplay |
| U04 | 12-byte table overlap is intentional packing | UNKNOWN | Values satisfy both tables | Source/build-pattern comparison (behaviourally irrelevant if equal) |
| U05 | `$9CDA/$9CDF` encode a two-voice SFX pairing for request ids 1–4 | SPECULATIVE | `$9962` never executed; no request writer | Exercise `$9962` or locate indirect writer of `$0301` |
| U06 | Song id `$FF` (written pending by bank 10 `$A6DC/$A82A`) means stop/sentinel | SPECULATIVE | Would index tables at Y=`$FF`; path not triggered | Trigger bank-10 path or inspect caller in next phase |
| U07 | `$8001`/`$904D` are NTSC/PAL transition variants | INFERRED | Similar code, `$EB` selector, delay differences; only `$8001` executed | Force `$EB=1` or PAL run and compare rendered transition |
| U08 | `$93` is room/area id; frames 960–1200 room maps to song 0x0B (home hut) | INFERRED | Table lookup + song match; room name from PoC screenshots | Decode bank-1 room text/room-load tables, correlate `$93` with graphics data |
| U09 | Tempo tick discrepancy is capture-phase/frame-offset or unmodelled condition | SPECULATIVE | Only two RAM snapshots | Per-frame watchpoint trace of `$0324/$0333` and `$93A2` entry |
| U10 | Pause (`$8E`) silences and freezes sequence updates (no background time advance) | INFERRED | Driver skips entire update and writes `$4015=0`; no audio/resume test | Audio capture or register trace across pause/resume |

### 11.3 Things that could change conclusions

- If the saved Ghidra project has auto-analysis modifications beyond the script export, function-boundary labels should not be used as semantic boundaries; raw bytes remain authoritative (already applied here).
- If CDL was captured with different timing than the integration run in untraced frames, the song/pattern reachability (e.g., whether pattern 0x63 was reached) could differ slightly between sessions; the integration RAM snapshots and CDL flags are consistent for the observed songs, and no claim depends on untraced reachability.
- If FCEUX's mapper 71 differs from hardware on `$E000–$FFFF` writes, the boot sound/CIC behavior could differ on real hardware; all observed bank selects in this subsystem were `$C000–$DFFF`, unaffected.

---

## 12. Recommended next semantic investigation

1. **Highest-value targeted runtime experiment (uses existing FCEUX/Lua infrastructure):** run a longer session (several thousand frames) with the same input script plus gameplay events that trigger sound effects, while logging:
   - writes to the APU register range `$4000–$4017` (address, value, PC, frame/cycle),
   - per-frame (or every-NMI) snapshot of the sound workspace `$0300–$03B3` plus `$8E/$8F/$EB/$8D/$0D`,
   - write-watchpoints on `$0301`, `$0397`, `$039B`, `$039F`, `$03A3`, `$03D0`, `$03CF`.
   This single experiment would validate the SFX trigger/override/restore path (currently static-only), the arpeggio and bend paths (need a session that reaches pattern `$63`/`$67`/`$FD` and/or force song with those commands), the pause toggle's audible/state effect, and the exact per-frame tempo model. It would also reveal whether `$9962`/`$0301` is ever used and whether `$FF` pending song occurs.
2. **Exercise `$EB != 0` (PAL-like) branch:** either run the ROM in PAL timing (if supported by the existing emulator configuration) or use a controlled runtime poke of `$EB`/test harness to determine the effect of the 5th-frame extra channel pass and the `$904D` transition variant, while observing whether song tempo changes.
3. **Continue semantic reconstruction of an adjacent subsystem using the same evidence method:** the strongest next candidate by the §3 scorecard is the **scene/room loading and graphics path** (`$92AA`, bank-8 `$8001/$904D`, bank-0 `$8001`, fixed `$D98B/$FA45/$DE1C`) because it is already bank-resolved and runtime-observed; alternatively the **input/pause/player control** cluster (`$FF97`, `$F209`, bank-0 `$874F/$8130`, bank-13 `$B31F`). Both can reuse the same static-table+CDL+RAM+trace workflow.
4. **Do not begin a broader reverse-engineering effort** beyond this pilot without separate discussion (per Phase 4 mandate).

**Infrastructure verdict:** No new infrastructure phase is required for continued semantic reconstruction; the current bank-aware static analysis, CDL capture/analysis, FCEUX Lua capture, and Ghidra MCP tooling are sufficient to support the methodology demonstrated here. The one concrete missing runtime observation is **APU register-write/per-frame sound-state logging** (the existing tracer logs EXEC and mapper writes, not APU writes or per-frame RAM series); it is a small, targeted extension to the existing capture script/watchpoints, not a new infrastructure phase, and only becomes necessary if higher confidence on SFX/arpeggio/tempo is required.

---

## 13. Final evaluation (required questions)

**1. Was it possible to identify a meaningful game subsystem using the existing evidence?**
Yes. The APU music/SFX driver in physical bank 8 (with its fixed-bank NMI dispatch, song request API, delayed room→song switching, instrument/pattern tables and SFX override path) was reconstructed to a detailed level, including a validated table/bytecode model and runtime correlation. This is a real game subsystem, not a label inferred from a routine name.

**2. Which evidence sources contributed most to understanding its behaviour?**
In order of decisive contribution:
1. **Static bank-aware disassembly + Ghidra decompilations/MCP** (control flow, tables, APIs; raw bytes resolved where Ghidra had stack artifacts).
2. **Runtime RAM snapshots at frames 600/960/1200** (direct state values that matched decoded songs/patterns; enabled song identification).
3. **Bank-aware trace (`bank_trace_events.ndjson`)** (proved bank 8 execution, mapper writes/restore, APU register write values and vibrato branches at frames 620/900/1060).
4. **CDL analysis** (code coverage of driver paths outside the bounded trace windows and data-read flags validating table semantics).
5. **Static cross-bank resolver (`S003_D50B` etc.) and prior Phase 2/3A artifacts** (bank attribution and trace/CDL provenance).
Graphics/screenshot artifacts were used only as high-level screen context, not as behavioural proof.

**3. Did CDL reveal useful information not available from the existing runtime tracer?**
Yes, substantially:
- **Code coverage beyond bounded trace windows:** CDL proves the new-song initialisation, table loading, command fetch, `$FA`/`$F9`/duration decode, note setup, envelope loader, vibrato setup and the `$8001` transition variant were executed during the session, although the dense trace windows (1, 2,000-instruction slices around frames 620/900/1060) never show them. Conversely, CDL shows 0 code bytes for SFX (`$988F–$993E`), `$9962`, `$FD` parser and the SFX trigger F98D, proving those paths were never reached in the session.
- **Data-read evidence:** CDL data flags identify exactly which song-pointer table entries (song 1 offset +1 and song 0x0B offset +0x0B), pattern pointer entries (IDs 0,1,4,22,40,97,98), pattern bytes, period-table notes and instrument-table bytes were touched, validating the decoded table semantics independently of the trace.
- **Caveat:** CDL is cumulative and first-access-only, carries no order/cycle/frame/bank-transition data, and does not record CHR-RAM; it complements rather than replaces the tracer.

**4. Did bank-aware analysis make a practical difference to the reconstruction?**
Yes, decisively:
- The flat 32 KiB Ghidra image maps physical **bank 0** into `$8000–$BFFF`; flat references to `$93A2` alias bank-0 bytes (MCP returns a 2-byte `FUN_93a2` in flat space), while the true sound driver is physical **bank 8 `$93A2`**. Only the bank-aware overlay `bank08::93a2` / cross-bank resolver S003_D50B and runtime `active_bank=8` give the correct code and decompilation.
- The same CPU address `$8001` is used by two different physical routines: bank 0 `$8001` (called from fixed `$EF3D` after `STA $C00A=0`) and bank 8 `$8001` (called from bank-8 `$92AA:9372`); CDL code ranges and byte comparison prove they are distinct, and bank 8 `$8001` has a near-duplicate `$904D` variant selected by `$EB`. A flat analysis would conflate them.
- The bank save/restore on NMI (`LDA $8000` bank-ID byte, `STA $C012=8`, restore via `$C00A+X`) and the bank-8 driver's read of a **fixed-bank 15** table at `$FF00` (for SFX note/duration) are cross-bank relationships that only make sense with the physical bank model.
- CDL bank attribution by physical PRG offset and the static resolver's S003/S009/S010 records were essential to proving which bank's code and data were used.

**5. Which conclusions are strongly supported, and which remain hypotheses?**
- **OBSERVED / strongly supported (code/data structure or runtime-executed):** NMI→bank8 `$93A2` dispatch with bank save/restore; 4-channel APU register writes with channel-specific register semantics; song-request API `$EFF0–$F003` and delayed-switch countdown code/sampled values; song 1 at frame 600 and song 0x0B at frames 960/1200 (RAM pointers/notes match decoded data; CDL data flags match); complete 138-pattern bytecode parse and 4,281-byte data tiling; instrument/period/tempo table structure and CDL read matches; envelope/vibrato path execution (runtime); page-3 RAM sharing with logo sprite buffer; bank-aware alias issues.
- **OBSERVED (command dispatch/state/register behaviour):** exercised opcode dispatch and register/state effects for `0x01–0x6F`, `0x70–0xF8`, `0xF9`, `0xFA`, and `0xFF` (`command_set` confidence OBSERVED; dispatch structure CL10); the zero/rest handler path's code structure is OBSERVED, but its REST/NOTE-OFF meaning is not itself an observed fact (see next bullet).
- **STRONGLY INFERRED:** higher-level semantic interpretation of the exercised command forms (CL33; static semantic interpretation supported by runtime RAM/register values), including `0x00` as REST/NOTE-OFF (`command_set` `0x00` STRONGLY INFERRED); Start-button pause toggle and audio gate roles (CL03; static interpretation); scene transition `$92AA` primary purpose (CL17; path observed at frame 620, purpose inferred); `$8001/$904D` variant relationship (CL25; static interpretation); exact envelope nibble roles are INFERRED (CL29).
- **INFERRED (static only; unexercised in capture):** SFX subsystem mechanism semantics (CL30; structure observed CL15), arpeggio and bend behaviour (CL27), vibrato waveform interpretation (CL28), FB/FC/FE command semantics (CL26), room→song/$93 mapping and delayed-switch intent (CL31), SFX audible behaviour/id mapping (unknown at runtime), `$EB` PAL/NTSC interpretation.
- **SPECULATIVE / UNKNOWN:** `$9962` reachability (SPECULATIVE/UNKNOWN); tempo tick exact model (SPECULATIVE CL32/U09); table-overlap intent (UNKNOWN); pending song `$FF` semantics (SPECULATIVE).

**6. What additional runtime experiment would provide the greatest improvement in confidence?**
A single targeted FCEUX session that (a) logs APU register writes `$4000–$4017` with frame/cycle/PC, (b) snapshots or watchpoints the sound workspace (`$0300–$03B3`, `$8E/$8F/$EB`, `$0397/$039B/$039F/$03A3`, `$03CF/$03D0`) every frame, and (c) plays long enough and triggers gameplay actions that invoke `$F98D` SFX and reach the `$FD`/arpeggio and bend-bearing patterns (e.g., later patterns of song 0x0B such as pattern 0x63/103, or other songs with FD), plus a Start-press pause/resume. This would convert the SFX, arpeggio, bend, pause and tempo-tick models from static inference to runtime-observed, and resolve `$9962`/`$0301` usage. A secondary experiment would force `$EB=1` (or run PAL timing) to validate the `$074E` extra-pass branch and `$904D` variant.

**7. Is the current ROM Inspector infrastructure sufficient for continued semantic reconstruction, or is a specific missing capability blocking progress?**
It is **sufficient**; no new infrastructure phase is warranted by this pilot. The bank-aware resolver, Ghidra overlays/MCP, CDL capture/analysis, FCEUX Lua trace and RAM snapshots together enabled the reconstruction and cross-validation above. The only concrete limitation encountered is that the existing FCEUX capture does not log **APU register writes or per-frame sound-state series**, so paths not reached by the bounded dense EXEC windows could only be demonstrated via CDL code flags + static analysis; expanding the capture script's watchpoints to `$4000–$4017` and per-frame sound RAM would close that gap using existing tooling. No missing capability blocks continued semantic reconstruction of adjacent subsystems.

---

### Completion criteria check

| Criterion | Status |
|---|---|
| One real game subsystem reconstructed to a meaningful level | Yes — bank-8 APU music/SFX engine (music path runtime-validated; SFX path statically reconstructed with confidence separation) |
| Several related functions analysed in context | Yes — 18 function/region records across banks 15, 8, 0, 9; 20 call edges (helper→engine four channel invocations X=0/4/8/C, entry→helper branch/JSR) with runtime/CDL correlation |
| Physical bank identity preserved | Yes — five-field addressing throughout; bank-8 vs bank-0 aliases documented |
| Static and runtime evidence explicitly correlated | Yes — §7, runtime observation IDs R01–R14 mapped to claims and functions |
| Semantic claims have traceable evidence and confidence | Yes — §10 ledger and `semantic_model.json` |
| JSON model valid and internally consistent | Validated programmatically: parses, IDs/evidence resolve, PRG/file offsets match bank/CPU formulas, sizes consistent, no duplicate edges, confidence/statement_kind vocabularies valid; see `Phase 4 Corrective Validation` |
| Three deliverables complete | `SEMANTIC_RECONSTRUCTION_REPORT.md`, `semantic_model.json`, `EVIDENCE_INDEX.md` |
| No existing source/ROM/config/previous artifacts modified | Verified: only `docs/phase-4/` created; ROM/SHA unchanged; Ghidra backend read-only and stopped |


---

## Phase 4 Corrective Validation

This narrowly scoped corrective pass updated only `SEMANTIC_RECONSTRUCTION_REPORT.md`, `semantic_model.json`, and `EVIDENCE_INDEX.md`. No application source, mapper profile/address model, tracing infrastructure, ROM, previous analysis output, or Ghidra project content was modified, and no new Ghidra analysis was run.

### Corrections made

1. **Song request API canonical ranges (`fn_song_request_api`):** corrected to CPU `$EFF0–$F003` (20 B), bank_offset `0x2FF0–0x3003`, PRG `0x3EFF0–0x3F003`, file `0x3F000–0x3F013`; full body description now includes `$EFF6–$F003` (`LDA #0/STA $03D0`, `STA $4011`, `LDA #$0F/STA $4015`, `RTS`) and distinguishes the 20-byte function body from individual instruction ranges and from CDL range `0x2FEA–0x3003`. Updated in JSON, report §5.9 and `EVIDENCE_INDEX.md`.
2. **Bank-8 call-edge offsets:** independently recomputed from bank 8 formula (`PRG = 0x20000 + (CPU − 0x8000)`, `file = PRG + 0x10`):
   - CE09 `$95E2` → PRG `0x215E2`, file `0x215F2` (was `0x213E2`/`0x213F2`).
   - CE11 `$944A` → PRG `0x2144A`, file `0x2145A` (was `0x2134A`/`0x2135A`).
   - CE12 `$94C6` → PRG `0x214C6`, file `0x214D6` (was `0x213C6`/`0x213D6`).
   All call-edge site offsets were then recomputed/validated programmatically (20 edges, 0 mismatches).
3. **Call-graph correction:** removed the duplicate CE07 (sound driver entry → channel tick engine with the helper's call sites). The actual layout is entry `$93A2–$93CA` → helper `$93B7` branch / `$93C1` branch / `$93C8` extra-pass JSR → channel-loop helper `$93CB–$93E3` → channel engine `$93E4–$9848`. CE08 and new CE19/CE20/CE21 represent the four helper→engine invocations at `$93D2` (X=0, JSR), `$93D7` (X=4, JSR), `$93DC` (X=8, JSR), `$93E1` (X=$0C, tail JMP); CE06 records the `$EB!=0` extra pass (`JSR $93C8`, effective RTS target `$93CB` causes one repeated loop before returning to NMI caller `$D50D`); CE22 records the normal branch path to `$93CB`. `fn_sound_driver_entry` no longer claims `$4015=$0F` or direct `$93E4` calls; `fn_channel_loop_helper` records the normalized normal path and the effective-RTS extra-pass mechanism; `fn_channel_tick_engine.called_by` lists only the helper (plus the static SFX tail jump). All other edges were reviewed and their offsets revalidated; no other duplicate/misattributed edges remain.
4. **Channel-specific APU register semantics:** updated `D_C14`–`D_C17`, `D_C34`, `T04_period_tables`, claims CL02/CL12/CL22/CL27/CL28, runtime observations R04/R05, and report §1.2/§4.2/§5.4.6/§5.4.7/§6.2/§6.3/§6.4/§7.2/§8.1/§9.3/§10 to state explicitly:
   - `$4000,X` is a channel control byte, not a uniform volume register: pulse1/2 control (`$4000/$4004`), triangle linear counter (`$4008`), noise control (`$400C`).
   - For X=12, `$400E` is the noise period register and `$400F` is the noise length-counter load register, **not** a conventional pitch-period high byte; `$4002/$4003,X` for X=12 target those noise registers and are not a pitch-period pair.
   - Shared RAM words `$0334–$0337` are retained as generic note-parameter bytes with channel-specific hardware mapping documented; observed values were not altered.
5. **Confidence and statement-kind separation:** added `statement_kind` to all 33 claims with four categories (`observed_code_or_data_structure`, `runtime_executed_behavior`, `static_semantic_interpretation`, `unresolved_hypothesis`). Split over-combined claims: CL05 (observed API/counter facts) vs CL31 (inferred room/delayed-switch semantics); CL10 (observed dispatch structure) vs CL26/CL27/CL33 (static semantic interpretations); CL12 (observed instrument table/output match) vs CL29 (inferred envelope nibble roles); CL13 (runtime-executed vibrato path) vs CL28 (inferred four-phase waveform interpretation); CL15 (observed static SFX structure and non-execution) vs CL30 (inferred SFX mechanism, explicitly unexercised); CL11 (observed clock structure/sampled values) vs CL32 (unresolved exact tick model). The SFX path, arpeggio, continuous bend, FB/FC/FE handlers, and `$EB!=0` branch remain explicitly unexercised in the captured session. `fn_sfx_trigger_api`, T10 and T11 were lowered from STRONGLY INFERRED to INFERRED because they are static-only; R09 was corrected so FD/SFX are not described as CDL-covered.
6. **Other consistency fixes found during validation:** corrected T08 arpeggio table size from 62 to 68 bytes (22 B pointer table + 46 B sequences = `$997A–$99BD`); normalized every function/table to inclusive canonical ranges with `size_bytes = cpu_end − cpu_start + 1`; added missing canonical offsets/size to collection `D03_song_tables`; fixed `fn_sound_driver_entry` CDL text and `CE02` bank-context wording; regenerated the §10 ledger table from the JSON claims so report and model agree.

### Validation checks performed (programmatic, over `semantic_model.json`)

| Check | Result |
|---|---|
| JSON parses (`json.load`) | PASS |
| All call-edge `from_function`/`to_function` IDs exist in `functions` | PASS (20 edges, 18 functions) |
| Call-edge site CPU address lies inside the caller function's CPU range | PASS (all 20 edges) |
| No duplicate call edges (same caller, callee, site) | PASS (0 duplicates) |
| Channel-loop helper → tick engine invocations cover X=0,4,8,12 | PASS (CE08/CE19/CE20/CE21) |
| All `evidence_refs` resolve to declared evidence IDs (EV01–EV24) | PASS (0 unresolved) |
| All runtime evidence references resolve to declared R01–R14 | PASS (0 unresolved) |
| Every physical-bank PRG offset equals the canonical formula from CPU address + bank | PASS (18 functions, 12 tables, 20 call edges, 1 PRG-backed collection record) |
| Every file offset equals PRG offset + 0x10 (16-byte NES 2.0 header) | PASS (all records) |
| Function/table `cpu_start ≤ cpu_end`, `size_bytes = end − start + 1`, and CPU inside bank window | PASS (all) |
| Confidence values belong to `OBSERVED / STRONGLY INFERRED / INFERRED / SPECULATIVE / UNKNOWN` | PASS (all functions, tables, data, claims, edges, hypotheses, commands) |
| Claim `statement_kind` belongs to the four defined kinds | PASS (33/33) |
| Required schema keys present for functions/claims/data/tables | PASS |
| Report/EVIDENCE_INDEX agreement on corrected facts (EFF0 ranges, CE09/CE11/CE12 offsets, call-graph layout, channel-specific register text, statement_kind ledger, no stale song-request-boundary/T08-size/removed-edge text) | PASS (checked by content scan; see change summary in final response) |

Record counts after correction: 18 functions, 20 call edges, 50 data locations, 12 tables, 10 command entries, 33 claims, 14 runtime observations, 10 unresolved hypotheses, 11 artifact inconsistencies, 24 evidence references.

### Remaining inconsistencies or limitations

- All items in §11 remain as documented: Ghidra/export function-boundary discrepancy (I01), flat-address bank alias (I02), CDL first-access/indirect-bit semantics and cumulative coverage (I03, I08), 12-byte table overlap `$9B66–$9B71` (I04), page-3 RAM reuse (I05), tempo tick-rate discrepancy 29 vs ~34 (I06/U09/CL32), emulator/mapper model difference not exercised (I07), bounded trace windows (I08), separate CDL/integration sessions (I09), `$9962` not a Ghidra function (I10), and the previously documented read-only Ghidra project index-file mtime refresh (I11; content identical to `.bak`).
- Static-only mechanisms remain unverified at runtime: SFX trigger/override/restore, arpeggio, continuous bend, FB/FC/FE handlers, `$EB!=0` branch, `$9962`/`$0301` activation.
- No audio capture exists; channel-specific hardware semantics beyond register addressing (e.g., exact noise-period bit usage, triangle linear-counter reload behaviour) are inferred from the standard NES APU map and are explicitly marked as such.
- `fn_room_song_request` remains a 26-byte inspected fragment (`$84D2–$84EB`) rather than a fully proven function boundary; this is recorded in the function record rather than expanded into another subsystem.

### Confirmation

The ROM SHA-256 remains `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`; the CDL capture SHA-256 remains `cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918`; no previous analysis artifacts, source files, mapper/address-model files, or Ghidra project content were modified in this corrective pass (the prior read-only Ghidra MCP index-file timestamp note in §11 I11 is unchanged). Only the three `docs/phase-4/` deliverables were updated.
