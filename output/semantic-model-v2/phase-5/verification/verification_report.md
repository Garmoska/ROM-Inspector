# CHR-RAM Reconstruction Verification Report — OBL-0001 / CL10

**Status:** `passed`
**Verifier:** `rom_inspector.chr_ram_verifier` version `1.0.0` (operation `chr_ram_reconstruction_verify`)
**Obligation:** `OBL-0001` — claim `CL10`
**Inputs:** original NES 2.0 ROM, extracted PRG, frame-960 CHR-RAM capture (read-only; no network/emulator)

## 1. Input hash validation

| Role | Path | Size | Expected SHA-256 | Actual SHA-256 | Valid |
|---|---|---:|---|---|---|
| target_rom | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | 262,160 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` | true |
| prg_image | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144 | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` | true |
| ppu_chr_capture | `output/analysis-run-v2/traces/chr_pattern_frame_0960.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` | true |

- ROM header: NES 2.0, mapper 71 submapper 0, PRG banks 16 (262,144 bytes), CHR ROM 0 bytes.
- Extracted PRG: 262,144 bytes, SHA-256 `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` (matches reference PRG artifact: true).
- Capture: 8192 bytes, SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`.

## 2. Decoder algorithm traceability

- **Algorithm:** DEBF byte-oriented 16-byte tile-row RLE
- **Implementation:** Instruction-faithful state machine: per tile read control byte; literal count = high nibble + 1; repeat count = low nibble; read literals to $2007; repeat the last literal until repeat count is exhausted or the 16-byte tile fills; repeat count 0 fills to 16 bytes; if repeats finish while the row is incomplete, continue reading subsequent bytes as literals with the literal counter wrapping 0 -> 0xFF; advance source pointer past the consumed bytes (16-bit carry); each tile emits exactly 16 bytes; $32 tile count controls loop termination.
- **Destination formula:** PPU address = (((region << 4) | (addr_unit >> 4)) << 8) | ((addr_unit << 4) & 0xFF); region is the carry/region bit from T12 bank_region bit7, room list selector $36 bit0, or 0 for $DEA2.
- **Source definitions:**
  - docs/phase-5/EVIDENCE_INDEX.md section 3.2 (DEBF pseudocode and block table)
  - docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md GF02 and section 8.1
  - docs/phase-5/semantic_model.json graphics_formats[GF02]; docs/phase-5/EVIDENCE_INDEX.md GF06/GF08
  - Fixed-bank ROM $DEBF-$DF1D read from the extracted PRG image (not a hardcoded output table)

## 3. Block-level reconstruction results

| # | Block | Loader | Source bank/CPU | Source bytes | Tiles | Dest | Decoded B | Capture match | Final bytes | Overwritten B |
|---:|---|---|---|---:|---:|---|---:|---|---:|---:|
| 1 | DE1C(6) | DE1C | bank 1 $9578–$9587 | 16 | 2 | $0800–$081F | 32 | 0/32 | 0 | 32 |
| 2 | DE1C(0) | DE1C | bank 7 $8C5B–$8ED5 | 635 | 46 | $1D20–$1FFF | 736 | 736/736 | 736 | 0 |
| 3 | DE1C(1) | DE1C | bank 7 $8ED6–$95D4 | 1791 | 127 | $0000–$07EF | 2032 | 2032/2032 | 2032 | 0 |
| 4 | DE1C(2) | DE1C | bank 7 $957C–$97B6 | 571 | 39 | $0820–$0A8F | 624 | 624/624 | 624 | 0 |
| 5 | DE1C(3) | DE1C | bank 7 $9CD7–$9D50 | 122 | 8 | $0CF0–$0D6F | 128 | 128/128 | 0 | 128 |
| 6 | Room list 1 | C500 inline list -> DEBF | bank 7 $8001–$8B3D | 2877 | 208 | $1000–$1CFF | 3328 | 3328/3328 | 3328 | 0 |
| 7 | Room list 2 | C500 inline list -> DEBF | bank 7 $9CD7–$9D14 | 62 | 4 | $0CF0–$0D2F | 64 | 64/64 | 64 | 0 |
| 8 | Room list 3 | C500 inline list -> DEBF | bank 7 $9D15–$9D50 | 60 | 4 | $0D30–$0D6F | 64 | 64/64 | 64 | 0 |
| 9 | Room list 4 | C500 inline list -> DEBF | bank 7 $B563–$B6DE | 380 | 26 | $0AF0–$0C8F | 416 | 416/416 | 416 | 0 |
| 10 | Object slot 0 | DEA2 -> DEBF | bank 3 $8004–$800B | 8 | 4 | $0D70–$0DAF | 64 | 64/64 | 64 | 0 |
| 11 | Object slot 1 | DEA2 -> DEBF | bank 3 $8004–$800B | 8 | 4 | $0DB0–$0DEF | 64 | 64/64 | 64 | 0 |
| 12 | Object slot 2 | DEA2 -> DEBF | bank 3 $8004–$800B | 8 | 4 | $0DF0–$0E2F | 64 | 64/64 | 64 | 0 |
| 13 | Object slot 3 | DEA2 -> DEBF | bank 3 $8004–$800B | 8 | 4 | $0E30–$0E6F | 64 | 64/64 | 64 | 0 |
| 14 | Room entry 9 | DEA2 -> DEBF | bank 3 $8613–$8648 | 54 | 4 | $0E70–$0EAF | 64 | 64/64 | 64 | 0 |
| 15 | DE1C(4) | DE1C | bank 7 $9578–$957B | 4 | 2 | $0800–$081F | 32 | 32/32 | 32 | 0 |

### Excluded documented transition context

| Block | Source bank/CPU | Tiles | Dest | Decoded B | Overwritten by primary blocks |
|---|---|---:|---|---:|---|
| DE1C(7) | bank 8 $892B–$892C | 1 | $1FF0–$1FFF | 16 | DE1C(0) |
| DE1C(8) | bank 8 $892B–$892E | 2 | $0000–$001F | 32 | DE1C(1) |

These transition blocks are not rows of the Phase 5 final-writer block table and are excluded from coverage accounting. Earlier repeated runtime loads (first $C1E3 pass, earlier $DE1C(4), title/transition/clear-loop writes) are likewise not re-simulated; the final-writer schedule reflects documented final content.

## 4. Coverage and overwrite accounting

- CHR-RAM size: **8,192** bytes ($0000–$1FFF).
- Logical blocks decoded: **15**; bytes written total: **7,776**.
- Finally covered bytes: **7,616**; uncovered bytes: **576**.
- Overwritten occurrences: **160**; overwritten unique offsets: **160**; final-writer blocks: **13**.
- Block-level capture matches: **14**; mismatches: **1** (DE1C(6)).
- Covered ranges: `$0000-$07EF` (2032 B), `$0800-$0A8F` (656 B), `$0AF0-$0C8F` (416 B), `$0CF0-$0EAF` (448 B), `$1000-$1CFF` (3328 B), `$1D20-$1FFF` (736 B).
- Uncovered ranges: `$07F0-$07FF` (16 B), `$0A90-$0AEF` (96 B), `$0C90-$0CEF` (96 B), `$0EB0-$0FFF` (336 B), `$1D00-$1D1F` (32 B).

### Overlap / overwrite order

| Earlier | Later | Overlap | Bytes | Content equal |
|---|---|---|---:|---|
| DE1C(6) | DE1C(4) | $0800-$081F | 32 | false |
| DE1C(3) | Room list 2 | $0CF0-$0D2F | 64 | true |
| DE1C(3) | Room list 3 | $0D30-$0D6F | 64 | true |

## 5. Byte-exact comparison

- Covered offsets compared: **7,616**.
- Matching bytes: **7,616**; mismatching bytes: **0**.
- No mismatches over covered offsets.

- Reconstructed binary artifact: `reconstructed_chr_ram.bin` (8,192 bytes; SHA-256 `0aecea2fdc758d69e913af21c88726a596e2ae3410bc98fcfeedc95cae9a5469`). Uncovered offsets are filled with `0x00` and marked not reconstructed.

### Uncovered capture analysis (context only; not reconstructed)

- Uncovered bytes: 576; zero bytes in capture: 552; nonzero bytes in capture: 24.
- All-zero ranges in capture: `$07F0-$07FF` (16 B), `$0A90-$0AEF` (96 B), `$0C90-$0CEF` (96 B), `$0EB0-$0FFF` (336 B) — total 544 bytes.
- Transition-font region bytes ($1D00–$1D1F): 32; MesenCE PPU_WRITE_ANALYSIS reports 24/32 nonzero in this region.
- Uncovered offsets are not reconstructed and are excluded from the byte comparison. Capture statistics are reported for context only. Companion Capture 01 describes 544 bytes in all-zero clear-loop ranges plus a 32-byte transition-font region ($1D00-$1D1F); MesenCE PPU_WRITE_ANALYSIS reports 24/32 nonzero bytes in that region. The verifier reports the observed capture values without using them as reconstruction input.

## 6. Acceptance criteria

| ID | Criterion | Status |
|---|---|---|
| AC-1 | Required input SHA-256 values are verified before reconstruction. | passed |
| AC-2 | Output buffer is exactly 8,192 bytes covering CHR-RAM $0000-$1FFF. | passed |
| AC-3 | Zero mismatches over the 7,616 covered offsets against chr_pattern_frame_0960.bin. | passed |
| AC-4 | Uncovered ranges are accounted for exactly (576 bytes: $07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF, $1D00-$1D1F). | passed |
| AC-5 | The verifier is deterministic and read-only over all inputs (no writes to ROM, PRG or captures). | passed |

## 7. Documented inconsistencies and resolution

### DISC-ROOM-LIST-4-END — Room-list-4 endpoint: $0B8F versus arithmetic endpoint $0C8F

- **Documented:** docs/phase-5/EVIDENCE_INDEX.md section 3.2 prints Room list 4 output as $0AF0-$0B8F with 26 tiles (416 bytes).
- **Computed:** Derived from ROM inline entry: destination start $0AF0, tile_count 26, decoded size 416 bytes -> computed end $0C8F. The printed end $0B8F is inconsistent with 416 bytes from $0AF0.
- **Resolution / verifier representation:** Verifier uses the computed destination interval from addr_unit and tile count; the printed source typo is recorded, not silently corrected in source artifacts.
- **Status:** `recorded_and_resolved_by_computed_destination_interval`

### DISC-BLOCK-COUNT — Fourteen decoded blocks versus fifteen block/table rows

- **Documented:** Phase 5 claim CL10 says '14 decoded CHR blocks'; EVIDENCE_INDEX.md section 3.2 describes 15 logical block rows when the Object slot 0..3 row is expanded to four destinations (4 DE1C + 4 inline + DE1C(4) + DE1C(6) + 4 object slots + room entry 9).
- **Computed:** Verifier decoded 15 logical blocks; block-level comparison against capture gives 14 matching blocks and 1 mismatching block(s) (DE1C(6)); 13 blocks own final bytes. DE1C(3) matches capture at its destination but all 128 of its bytes are re-written by inline entries 2/3 with identical content, so it is not a final writer; DE1C(6) is overwritten by DE1C(4).
- **Resolution / verifier representation:** Verifier reports both counts explicitly: 15 logical decoded block rows; 14 block-level matches to capture (15 minus overwritten DE1C(6)); 13 blocks contributing final bytes. Coverage (7,616) is computed from destination interval union, so no historical count is used as input to the reconstruction.
- **Status:** `recorded_both_representations`

### DISC-OVERWRITTEN-DE1C-6 — Overwritten DE1C(6) block

- **Documented:** EVIDENCE_INDEX.md lists DE1C(6) (bank 1 $9578-$9587, 16 source bytes -> 32 bytes at $0800-$081F) as 0/32 match, overwritten by DE1C(4).
- **Computed:** DE1C(6) decoded 32 bytes from bank 1 $9578-$9587 (16 source bytes); block-vs-capture match 0/32; overwritten by [{'block_id': 'DE1C(4)', 'schedule_order': 15, 'range_start': '$0800', 'range_end': '$081F', 'bytes': 32, 'bytes_equal_to_reconstruction': 0, 'bytes_equal_to_later_block': 0, 'byte_content_equal': False}]. DE1C(4) decoded 32 bytes; match 32/32.
- **Resolution / verifier representation:** DE1C(6) is independently decoded and compared; it is included in bytes_written_total and overwritten accounting but is not a final contributor. DE1C(4) is final.
- **Status:** `recorded_and_accounted`

### DISC-BYTE-ACCOUNTING — Bytes written, finally covered, overwritten and uncovered

- **Documented:** Phase 5/OBL-0001 expects 7,616 covered bytes and 576 uncovered bytes; Companion Capture 01 describes 544 clear-loop zero bytes plus 32 transition-font bytes in the uncovered set.
- **Computed:** bytes_written_total=7776; covered=7616; overwritten_occurrences=160; overwritten_unique_offsets=160; uncovered=576; uncovered zero bytes in capture=552; uncovered nonzero bytes=24; all-zero ranges total=544; transition-font region bytes=32.
- **Resolution / verifier representation:** Uncovered bytes are not reconstructed. Ranges are calculated from the destination interval union: four all-zero capture ranges total 544 bytes, and $1D00-$1D1F is 32 bytes of leftover transition-font region (24/32 nonzero per MesenCE analysis; actual observed counts are reported above). '544 zeros plus 32 transition-font bytes' is an origin/range split, not a count of nonzero bytes.
- **Status:** `recorded_and_calculated`

### DISC-TRANSITION-BLOCKS — Transition DE1C(7)/(8) blocks excluded from final-writer accounting

- **Documented:** EVIDENCE_INDEX.md section 3.2 notes DE1C(7) (bank 8 $892B, 1 tile -> $1FF0-$1FFF) and DE1C(8) (2 tiles -> $0000-$001F) as transition writes later overwritten by gameplay CHR blocks.
- **Computed:** Excluded context blocks independently decoded: DE1C(7) -> $1FF0-$1FFF (16 bytes, source $892B-$892C = 0f80, unique decoded bytes ['0x80'], sha256 4e972baaee2ad54f...); DE1C(8) -> $0000-$001F (32 bytes, source $892B-$892E = 0f800fff, unique decoded bytes ['0x80', '0xFF'], sha256 4c2d6d4eefad0593...)
- **Resolution / verifier representation:** Transition blocks are not rows of the Phase 5 final block table and are excluded from the 15-logical-block final-writer schedule, coverage accounting and final image. Their decoded context is reported separately; they are overwritten by DE1C(0)/DE1C(1) in the primary schedule.
- **Status:** `recorded_and_excluded_from_final_schedule`

### DISC-DE1C-8-CONTENT — DE1C(8) decoded content differs from the Phase 5 prose summary ('both $80 bytes')

- **Documented:** docs/phase-5/EVIDENCE_INDEX.md section 3.2 and docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md section 8.3 describe DE1C(8) (4 source bytes -> 32 bytes at $0000-$001F) as 32 bytes of $80 ('both $80 bytes').
- **Computed:** Verifier reads bank 8 source bytes $892B-$892E = 0f800fff and decodes tile 1 = 80808080808080808080808080808080 and tile 2 = ffffffffffffffffffffffffffffffff for tile count 2. Control byte 0x0F in each tile means one literal repeated 15 times: the first tile literal is 0x80 and the second tile literal is 0xFF, so the decoded bytes are 16 x 0x80 followed by 16 x 0xFF (not 32 x 0x80).
- **Resolution / verifier representation:** The verifier uses the independently decoded DE1C(8) bytes and does not copy the prose summary. DE1C(8) is an excluded transition-context block overwritten by DE1C(1) in the final-writer schedule, so the final covered reconstruction and comparison are unaffected. The discrepancy is recorded, not silently corrected in source docs.
- **Status:** `recorded_new_discrepancy_excluded_from_final_accounting`

## 8. Verification Evidence and OBL-0001 update

- New first-class Evidence record: `EVD-0023` (kind `verification_execution`, source_class `verification_execution`).
- Verifier recorded in evidence: `rom_inspector.chr_ram_verifier` version `1.0.0`, operation `Independent DEBF byte-RLE reconstruction from PRG extracted from the original ROM, destination interval coverage calculation, and byte-exact comparison against the frame-960 CHR-RAM capture for OBL-0001 / CL10.`.
- Input hashes recorded in `verification_evidence.json` / evidence `verification_execution.input_hashes`.
- Evidence coverage: `partial` — Covered offsets of the final-writer reconstruction (7616 of 8192 CHR-RAM bytes); 576 uncovered bytes are not reconstructed.
- Evidence confidence: `OBSERVED`; authority_assessment: `unclassified` (claim-relative, unclassified).
- OBL-0001 status before: `not_run` -> after: `passed` (origin `recorded_in_source`).
- OBL-0001 verifier: `rom_inspector.chr_ram_verifier` `1.0.0`; produced evidence: ['EVD-0023'].
- Claim CL10 confidence before: `OBSERVED` -> after: `OBSERVED` (changed: `false`).
- Updated model: `semantic_model.v2.verified.json`; validation status: `passed` (schema valid: `true`, semantic valid: `true`).
- The original `semantic_model.v2.json` and original schema are unchanged. The verified model validates against the backward-compatible schema extension `semantic_model.v2.verified.schema.json` (native `verification_execution` evidence).

## 9. Limitations

- Verification covers the documented Phase 5 final-writer block model for room 0 at frame 960 only.
- Uncovered 576 bytes are not reconstructed; the reconstructed binary fills them with 0x00 and excludes them from comparison.
- Earlier title/transition/clear-loop/repeated runtime writes are not simulated; the final-writer block schedule reflects documented final content.
- The frame-960 CHR capture is an emulator capture, not hardware proof.
- Claim CL10 confidence is not changed by this verification; verification Evidence authority remains unclassified.

## 10. Reproducibility

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.chr_ram_verifier verify \
    --model output/semantic-model-v2/phase-5/semantic_model.v2.json \
    --obligation OBL-0001 \
    --output-dir output/semantic-model-v2/phase-5/verification/
```

Deterministic outputs (no timestamps, no absolute paths, UTF-8/LF JSON, deterministic binary). Read-only over all inputs; no network access and no emulator dependency.

