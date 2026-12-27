# Phase 6 — Read-Only Inspection and Implementation Plan

No files were modified during the inspection pass. The repository was read only, the existing test suite was run with cache/bytecode writes disabled, and in-memory read-only prototypes were used to verify feasibility.

---

## 1. Inventory of relevant sources and artifacts

### Source files

| File | Role |
|---|---|
| `src/rom_inspector/chr_ram_verifier.py` | Existing OBL-0001 verifier: ROM parsing, `BankedPrg`, T12/room/object table parsers, `$DEBF` decoder, coverage/comparison, Evidence/model update. Must remain unchanged. |
| `src/rom_inspector/semantic_model_v2.py` | Semantic Model v2 loader, validation, migration, schema checks, formatting helpers. |
| `src/rom_inspector/semantic_model_v2.schema.json` | Original v2 schema. Must remain unchanged. |
| `src/rom_inspector/cpu6502.py` | Existing opcode table/decoder; useful for verifying `$FA94` instruction semantics. |
| `src/rom_inspector/emulator_analyzer.py` | Existing FCEUX Lua capture generation; only counts `$2000-$2007` writes and dumps snapshots, not per-write PPU values. |
| `src/rom_inspector/graphics_analyzer.py` | Existing tile/CHR/nametable capture analysis. |
| `src/rom_inspector/cdl.py`, `bank_trace.py`, `mappers.py`, `mapper_profile.py` | Existing CDL, bank trace and mapper-71 address-model context. |
| `tests/test_chr_ram_verifier.py` | Existing verifier tests and synthetic fixtures. Must remain unchanged. |

### Capture and model artifacts

| Artifact | Actual path | Identity |
|---|---|---|
| Target ROM | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | 262,160 B, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Reference PRG | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144 B, `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| FCEUX frame-960 CHR capture | `output/analysis-run-v2/traces/chr_pattern_frame_0960.bin` | 8,192 B, `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| MesenCE frame-960 CHR capture | `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin` | 8,192 B, identical hash and bytes to FCEUX |
| MesenCE raw CHR/PPU trace | `docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson` | 69,132 PPU-bus writes; 31,648 CHR writes; complete/truncated=false |
| MesenCE CPU PPU-reg trace | `docs/mesence-reconnaissance/companion-capture-01/data/main/cpu_ppu_reg_writes.ndjson` | 69,132 `$2007` writes, paired 1:1 with PPU-bus writes |
| MesenCE exec/queue/mapper traces | `docs/mesence-reconnaissance/companion-capture-01/data/main/{exec_events,ppu_queue_flushes,mapper_writes,per_frame_state}.ndjson`, `run_meta.json`, `snapshots/state_*.json` | Loader/session context and timing |
| MesenCE derived CHR report | `docs/mesence-reconnaissance/companion-capture-01/data/derived/chr.json` | 31 sessions / 31,648 CHR writes; direct comparison to frame-960 capture |
| Original v2 model | `output/semantic-model-v2/phase-5/semantic_model.v2.json` | 22 Evidence records; OBL-0001 `not_run`; CL10 `OBSERVED`; SHA-256 `caf1aae64e5ae906dfb0bffd6ef13b47e532f98428a64cd3e5eaf91cc448bf28` |
| Original schema copy | `output/semantic-model-v2/phase-5/semantic_model.v2.schema.json` | SHA-256 `18643bab2a1716133113d3e6897ac2d256ab6414949414adf350f35d317f1c10` |
| Phase 5 verified model | `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` | 23 Evidence records (`EVD-0001..0023`), OBL-0001 `passed`, CL10 unchanged; SHA-256 `8d492142e92c0272341bbf31b62b63f771691feb53cb398ff12dc9151ac94a94` |
| Phase 5 verified schema | `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json` | SHA-256 `a88aa461817acedf51ab3e52d91e8caa29d8299867cd702cb7d6bbd41618e47e` |
| Existing verifier source | `src/rom_inspector/chr_ram_verifier.py` | SHA-256 `de9bb226244a783729895df261b751dd51cc238aaa9311a306a2fa14c82a3cc6` |
| Phase 5 reconstructed binary | `output/semantic-model-v2/phase-5/verification/reconstructed_chr_ram.bin` | SHA-256 `0aecea2fdc758d69e913af21c88726a596e2ae3410bc98fcfeedc95cae9a5469` |
| Phase 5 verification result | `output/semantic-model-v2/phase-5/verification/verification_result.json` | SHA-256 `c6c1182b209a4d521bf448a664d1aa9b7cc72f47469c954a93d22f04691c69f4` |

All 11 files in `output/semantic-model-v2/phase-5/verification/` were hashed and will be included in the preservation baseline.

### Trace completeness findings

- MesenCE records **31,648 CHR writes** to `$0000-$1FFF`, covering all 8,192 unique addresses; no CHR writes occur after frame 858 through the end of the capture (frame 1205).
- Every one of the 69,132 CPU `$2007` writes pairs with a PPU-bus write: **0 value mismatches**, CPU-to-PPU cycle delta exactly **+1** for every pair.
- Callback values are **pre-write** values. Raw PPU-bus callback PC is mid-fetch, so store attribution must use the CPU `$2007` callback return PCs mapped to static `STA $2007` instructions.
- Three CPU/PPU pairs cross a frame-label boundary; therefore ordering must use CPU cycles/stream order, not frame labels alone.
- CHR-RAM is 8 KiB `$0000-$1FFF`; no CHR mirroring/normalization is needed for these addresses.
- The trace contains only five CHR-writer store return PCs:
  - `$92CF` — `$92AA` clear loop (`STA $2007` at `$92CC`): 4,096 writes
  - `$DF02` / `$DF0C` — `$DEBF` tile RLE (`STA $2007` at `$DEFF` / `$DF09`): 16,944 writes
  - `$FB43` / `$FB55` — `$FA94` bitstream decoder (`STA $2007` at `$FB40` / `$FB52`): 10,608 writes
- FCEUX has no per-write PPU stream; it provides snapshots and sparse CPU traces only. Its frame-960 CHR snapshot is byte-identical to MesenCE’s.
- No `$D98B` command-stream or `$DA92` VRAM-queue write targets CHR-RAM in this capture; their `$2007` writes target nametable/palette addresses only.

---

## 2. Current baseline

- Full test suite: **164 passed in 5.99s** (`PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q`).
- No `output/semantic-model-v2/phase-6/` implementation artifacts existed before this inspection report.
- Existing repository files count: 1,001 files under `input/`, `docs/`, `output/`, `src/`, `tests/`, `tools/`; the preservation baseline will cover all pre-existing protected files, including root project files and keys, excluding generated caches/bytecode.

---

## 3. Exact explanation of the 576-byte gap

The 576 bytes are **not unresolved**. Every byte has an explicit, statically reproducible writer. A read-only in-memory prototype already reproduced all 31 CHR-writing sessions, all 8,192 bytes, with **zero mismatches** against the frame-960 capture.

| Range | Bytes | Final writer | Source / mechanism | Ordering and observations |
|---|---:|---|---|---|
| `$07F0-$07FF` | 16 | `$92AA` clear loop | Constant zero fill; `STA $2007` at `$92CC` | Frames 639–641, after transition DE1C(7); DE1C(1) later writes `$0000-$07EF` and stops before `$07F0` |
| `$0A90-$0AEF` | 96 | `$92AA` clear loop | Constant zero fill | Same clear; DE1C(2) ends `$0A8F`; inline entry 4 starts `$0AF0` |
| `$0C90-$0CEF` | 96 | `$92AA` clear loop | Constant zero fill | Same clear; DE1C(3) and inline entry 2 start `$0CF0` |
| `$0EB0-$0FFF` | 336 | `$92AA` clear loop | Constant zero fill | Same clear; object blocks end `$0EAF`; no later write |
| `$1D00-$1D1F` | 32 | Transition `$FA45(1)` → `$FA94` | Decoded font stream from bank 8 `$892F–$904C`, destination `$1000–$1F9F` | Frames 621–639; clear only covers `$0000-$0FFF`; DE1C(0) later starts at `$1D20`, leaving these 32 bytes untouched |

### Clear-loop facts

The `$92AA` routine is at bank 8 `$92AA–$93A1`. The actual clear code is:

```text
$92C1  LDA #$00
$92C3  STA $2006
$92C6  STA $2006
$92C9  TAX            ; X = 0 -> 256 outer iterations
$92CA  LDY #$10       ; Y = 16 inner iterations
$92CC  STA $2007      ; callback return PC $92CF
$92CF  DEY
$92D0  BNE $92CC
$92D2  DEX
$92D3  BNE $92CA
```

This writes **4,096 zero bytes to PPU/CHR-RAM `$0000–$0FFF`**, in frames 639–641. The raw trace confirms 4,096 writes with value `00` and sequential addresses `$0000–$0FFF`, all at store PC `$92CC`. Phase 5 prose describing `$92AA` as clearing `$2000–$2FFF` is incorrect; this is a documentation correction to record separately, not a silent edit.

### Transition-font facts

- T11 entry 1 at `$F9FE`: `2F 89 00 88` → source bank 8 `$892F`, destination `$1000`, region bit 1, unit `$00`.
- First stream byte at `$892F` is `$FA` = 250 units; each unit emits 16 bytes → **4,000 bytes**, destination `$1000–$1F9F`.
- The stream is consumed through `$904C`; high-byte/low-byte pointer advances to `$904D` with Y=30.
- Output bytes at offset `$0D00–$0D1F` (destination `$1D00–$1D1F`) are:

```text
E8 90 60 80 80 00 00 00 F0 E0 80 00 00 00 00 00
FF FF FF FB FF FF D9 DD FF FF FF FC F1 E2 E6 E6
```

- These are exactly the 32 capture bytes and exactly the bytes seen in the raw PPU trace at frames 621–639. The non-zero count is 24; the zeros are part of the decoded font stream, not an assumed clear value.

---

## 4. Evidence for clear-loop and transition-font writes, and DE1C(7)/(8)

### `DE1C(7)` / `DE1C(8)` discrepancy

T12 entries at `$DD59 + index*5`:

| Entry | Raw record | Bank | Source | Dest | Tiles | Decoded bytes |
|---:|---|---:|---|---|---:|---|
| `DE1C(7)` | `2B 89 FF 01 88` | 8 | `$892B` | `$1FF0` | 1 | `0F 80` → 16 × `$80` |
| `DE1C(8)` | `2B 89 00 02 08` | 8 | `$892B` | `$0000` | 2 | `0F 80 0F FF` → 16 × `$80` + 16 × `$FF` |

- Both are **executed** in the captured session: DE1C(7) at frame 639, DE1C(8) at frame 641.
- Raw trace at frame 641 confirms `$0000-$001F` receives sixteen `$80` bytes followed by sixteen `$FF` bytes.
- DE1C(7) is overwritten by DE1C(0) (`$1D20-$1FFF`) in the first and second room-load passes.
- DE1C(8) is overwritten by DE1C(1) (`$0000-$07EF`) in the first and second room-load passes.
- Neither contributes to the frame-960 image.
- The verifier’s decode of DE1C(8) is correct. Phase 5 prose describing “both `$80` bytes” / all-`$80` output is wrong. The discrepancy is documentation-only for the frame-960 image, but it matters for an accurate temporal model and any intermediate-frame reconstruction. This will be recorded as a new finding with explicit provenance; the original Phase 5 documents will not be modified.

### Other CHR writers

Static scanning finds additional `STA $2007` sites in banks 8, 11, 12 and fixed bank 15, including `$D98B` and `$DA92`, but the captured runtime trace shows they wrote only nametable/palette data, not CHR-RAM. In this session, only `$DEBF`, `$FA94`, and the `$92AA` clear loop wrote CHR-RAM.

The `$FA94` decoder is not fully formalized at token level in Phase 5, but its instruction-level behavior is reconstructible from fixed-bank `$FA94–$FBDB`, helpers `$FB60/$FB70/$FB95/$FBAB`, and tables `$FBDC–$FBEE`. A read-only prototype produced 4,000 bytes from `$892F`, including the exact `$1D00-$1D1F` bytes, and a full 31-operation prototype reproduced all 8,192 capture bytes with zero mismatches. Note the unit-count loop semantics: a first byte of `$00` means 256 units (used by T11 entry 14, the 4,096-byte title font stream).

---

## 5. Proposed temporal reconstruction architecture

### New module

Create `src/rom_inspector/chr_ram_timeline.py` without modifying `chr_ram_verifier.py`. It will reuse existing verifier helpers (`parse_nes2_rom`, `BankedPrg`, `parse_de1c_table`, `parse_room_inline_chr_list`, `parse_room_object_table`, `build_object_block_specs`, `debf_decode_bank`, `ppu_address`) but add generic operation metadata so table entries not present in `DE1C_CONTEXT` (notably `DE1C(23)`) are supported.

#### Decoder implementation

- `$DEBF`: reuse existing instruction-faithful decoder.
- `$FA94`: implement instruction-faithful fixed-bank decoder/wrapper for T11 (`$F9FD–$FA44`), including bit-buffer helpers and the `0 → 256 units` count behavior. It will cover `$FA45` streams 0, 1, and 14. `$FA86/$F9EE` is nametable-only and will not enter the CHR timeline.
- Clear operation: explicit `$92AA` operation emitting 4,096 zero bytes to `$0000–$0FFF`.
- No byte values will be copied from the frame-960 capture or the raw trace into the reconstruction.

#### Provenance model

Each write operation records:

- operation ID and sequence number
- source function/address and physical PRG bank
- source CPU range and PRG/file offsets
- destination CHR-RAM interval
- decoder algorithm and decoded byte count
- runtime frame/cycle range and observed writer PC, where available
- Evidence references
- `derivation_class`: one of `statically_reconstructed`, `observed_runtime_replay`, `inferred`, `unknown`
- `runtime_observation`: whether the write was directly observed in the MesenCE trace, and whether the statically decoded bytes match the observed trace bytes
- confidence and limitations

The main reconstruction mode uses `derivation_class = statically_reconstructed` for all ROM-derived writes, with `runtime_observation = directly_observed` as a separate corroboration field. Trace bytes are used only to validate decoded output and justify operation ordering, never as reconstruction input. Initial CHR-RAM state starts as **unknown for all 8,192 bytes**; no implicit zero initialization is allowed. Unknown bytes are represented explicitly by a known mask. Because every address is written at least twice before frame 960, all 8,192 bytes become known by then.

#### Ordered operation list

The model will encode all 31 observed write sessions:

1. `FA45(0)` frame 20 → `$0000-$09CF` (2,512 B, bank 12 `$B96B`)
2. `DE1C(0..3)` frames 304–307 via `$C1E3` → `$1D20-$1FFF`, `$0000-$07EF`, `$0820-$0A8F`, `$0CF0-$0D6F`
3. `FA45(14)` frame 308 → `$1000-$1FFF` (4,096 B, bank 13 `$AA38`; first byte `$00` ⇒ 256 units)
4. `DE1C(23)` frame 328 → `$0800-$0FFF` (2,048 B, bank 9 `$B595`)
5. `FA45(1)` frame 621 → `$1000-$1F9F` (4,000 B, bank 8 `$892F`)
6. `DE1C(7)` frame 639 → `$1FF0-$1FFF` (16 × `$80`)
7. `$92AA` clear frames 639–641 → `$0000-$0FFF` (4,096 × `$00`)
8. `DE1C(8)` frame 641 → `$0000-$001F` (16 × `$80` + 16 × `$FF`)
9. `DE1C(4)` frame 821 → `$0800-$081F`
10. `DE1C(6)` frame 831 → `$0800-$081F`
11. `DE1C(0..3)` first room pass frames 831–835
12. `DE1C(0..3)` second room pass frames 848–852
13. Room inline entries 1–4 frames 852–856 → `$1000-$1CFF`, `$0CF0-$0D2F`, `$0D30-$0D6F`, `$0AF0-$0C8F`
14. `$DEA2` object slots 0–3 and room entry 9 frame 857 → `$0D70/$0DB0/$0DF0/$0E30/$0E70` through `$0EAF`
15. Final `DE1C(4)` frame 858 → `$0800-$081F`

The prototype recorded 31,648 total writes, 8,192 unique bytes written, 23,456 overwritten occurrences, and zero final mismatches. Final writers include 544 bytes from the clear loop, 32 bytes from the transition font stream, and the expected room-load blocks.

#### Query API

The model will support:

- `apply(operation)` — apply a decoded block or clear operation, updating values, known mask, write history, and last writer
- `final_writer(offset)` — operation ID and provenance for the last write
- `provenance_at(offset)` — full write history and final provenance
- `reconstruct_at(frame=...)` or `reconstruct_at(operation_index=...)` — state at a point in time with explicit unknown mask
- `compare(capture_bytes)` — separate comparison step; no capture parameter in reconstruction
- `coverage()` — coverage, uncovered ranges, overwrite accounting, and final-writer histogram

#### Outputs

Under `output/semantic-model-v2/phase-6/`:

- `phase6_research_report.md`
- `chr_ram_write_catalog.json`
- `chr_ram_timeline.json`
- `chr_ram_provenance.json`
- `chr_ram_coverage_report.json`
- `chr_ram_reconstruction.bin` and `chr_ram_known_mask.bin` (explicit per-byte mask; mask is all-known for the expected complete case)
- `chr_ram_comparison.json`
- `emulator_comparison.json`
- `verification_evidence.json`
- `semantic_model.v2.phase6.json`
- `semantic_model.v2.phase6.schema.json`
- `preservation_baseline.sha256.json`
- `preservation_verification.json`
- `ACCEPTANCE_REPORT.md`

If any bytes remain unknown, the full-case `chr_ram_reconstruction.bin` will not be emitted as a misleading complete image; a partial artifact with explicit unknown mask/provenance will be emitted instead. The known-mask companion is emitted in all cases.

#### Cross-emulator comparison

`emulator_comparison.json` will report:

- FCEUX `chr_pattern_frame_0960.bin` and MesenCE `chr_0960.bin` hashes and sizes
- 8,192-byte comparison with zero differing bytes
- emulator versions and capture conditions (FCEUX 2.8.1; MesenCE 2.2.1+d4fd23ec…)
- explicit distinction that emulator agreement is **not** independent ROM reconstruction and is not hardware proof

#### Semantic Model v2 integration

Base model for Phase 6: `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` (OBL-0001 already `passed`, Evidence through `EVD-0023`, CL10 `OBSERVED`). It will remain unchanged on disk.

Proposed new model content:

- **OBL-0002** — `Full frame-960 CHR-RAM reconstruction`, linked to existing claim `CL10` without changing CL10’s statement or confidence. OBL-0001 remains deep-equal and `passed`.
- **EVD-0024** — native runtime Evidence record for MesenCE Companion Capture 01 CHR write trace and snapshots; `source_class = runtime_capture`, confidence `OBSERVED`, authority `unclassified`, coverage complete for the 31,648 observed CHR writes.
- **EVD-0025** — native derived-analysis Evidence record for the static 31-operation temporal reconstruction/catalog; `source_class = derived_analysis`, confidence recorded separately (proposed `STRONGLY INFERRED`), authority `unclassified`, coverage complete for 8,192 bytes.
- **EVD-0026** — native `verification_execution` Evidence record for the OBL-0002 run, produced by `rom_inspector.chr_ram_timeline` `1.0.0`, with input/output hashes, acceptance criteria and result summary.
- **I09** — new documentation-correction finding covering the Phase 5 clear-target error, the 576-byte origin characterization, and the DE1C(8) prose discrepancy, with explicit provenance to EVD-0024/EVD-0025. No legacy evidence IDs will be fabricated.
- **Schema extension**: `semantic_model.v2.phase6.schema.json` extends the Phase 5 verified schema backward-compatibly to:
  - allow empty `expected_uncovered_ranges` for full-coverage obligations
  - allow native-phase6 Evidence assignment/origin values
  - allow a timeline-verifier execution detail/result shape alongside the existing Phase 5 verification shape
  - preserve validation of existing EVD-0023 and all original records

The original schema and original Phase 5 model/schema/verification outputs will not be modified. Validation will include schema checks, preservation of all unchanged top-level sections, deep equality of OBL-0001 and CL10, and delta checks for the new records.

---

## 6. Files proposed to be created or modified

### New files

- `src/rom_inspector/chr_ram_timeline.py`
- `tests/test_chr_ram_timeline.py`
- All artifacts under `output/semantic-model-v2/phase-6/` listed above
- This inspection report: `output/semantic-model-v2/phase-6/PHASE_6_INSPECTION_REPORT.md`

### Modified existing files

**None.** No existing source, tests, documents, models, schemas, captures, emulator files, Ghidra files or Phase 4/5 artifacts will be edited.

### Preservation baseline

Before implementation, record SHA-256 hashes of all existing protected files into `output/semantic-model-v2/phase-6/preservation_baseline.sha256.json`. At completion, `preservation_verification.json` will report unchanged/missing/modified counts against that baseline. The baseline must be computed before creating implementation artifacts; this inspection report is not itself a protected baseline input.

---

## 7. Additional capture experiment required?

**Not required for the Phase 6 frame-960 room-0 objective.**

Existing MesenCE Companion Capture 01 provides complete, calibrated CHR-write ordering/values and addresses for all 31 sessions, and static ROM decoders reproduce the entire frame-960 image with zero mismatches. Both emulator frame-960 snapshots also agree byte-for-byte.

Optional future corroboration, if desired beyond Phase 6: an isolated FCEUX 2.8.1 Lua run logging `$2007` writes, addresses and values into a new output directory. This would give a second emulator’s write-level trace, but it is not needed to satisfy the current acceptance criteria and should not be mixed into existing capture artifacts.

---

## 8. Risks, limitations and unresolved ambiguities

1. **Emulator evidence is not hardware proof.** MesenCE and FCEUX agreement plus deterministic ROM reconstruction does not prove real-hardware behavior.
2. **Scope is one room, one frame, one input script.** The full reconstruction claim applies to room 0 at frame 960 in the captured execution path; other rooms, frames, timings (`$EB != 0` PAL-like variants), or room transitions are not covered.
3. **Frame-label conventions differ.** MesenCE event labels are offset from FCEUX callback labels; ordering must use CPU cycles and static call order, not frame labels alone. Three CPU/PPU write pairs cross an `EndFrame` label boundary.
4. **Raw PPU callback PC is mid-fetch.** Attribution must use CPU `$2007` return PCs mapped to static `STA $2007` addresses (`$92CF`, `$DF02`, `$DF0C`, `$FB43`, `$FB55`), not the raw PPU-bus callback PC.
5. **Initial CHR-RAM state is undefined.** The model must keep all bytes unknown until explicitly written; it must never initialize unknown bytes to zero and then call them reconstructed. Frame-960 coverage is complete only because explicit writes cover every address, not because of an assumed initial state.
6. **`$FA94` is instruction-level rather than fully documented at token level.** The decoder will be validated against all used streams, the full raw trace, and the frame-960 capture; a translation defect remains a code risk mitigated by tests.
7. **Prior documentation contains errors.** Phase 5’s clear target, 576-byte origin narrative, and DE1C(8) description conflict with runtime/decoder evidence. Phase 6 must record these as new findings rather than repeating or silently editing them.
8. **Schema/validation compatibility.** OBL-0002’s zero uncovered ranges and native Evidence records require a backward-compatible Phase 6 schema/validation extension; original schema and Phase 5 verification artifacts must remain valid and unchanged.
9. **Trace ordering only, not trace values.** Runtime traces are used to justify session order and corroborate values; if a static decoder were to fail, trace bytes must not be substituted to manufacture a complete reconstruction.

---

**Status:** Read-only inspection complete. No existing files were changed. Implementation has not started and awaits explicit approval.
