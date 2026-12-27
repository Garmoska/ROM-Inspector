# CHR-RAM Reconstruction Verifier — Final Report (OBL-0001 / CL10)

**Verifier:** `rom_inspector.chr_ram_verifier` version `1.0.0` (operation `chr_ram_reconstruction_verify`)  
**Obligation:** `OBL-0001` — claim `CL10`  
**Result:** **`passed`** — independent reconstruction reproduced the historical result; CL10 confidence unchanged (`OBSERVED` → `OBSERVED`).

---

## 1. Exact files created and modified

**Created:**
- `src/rom_inspector/chr_ram_verifier.py`
- `tests/test_chr_ram_verifier.py`
- `docs/semantic-model-v2/CHR_RAM_VERIFIER.md`
- `output/semantic-model-v2/phase-5/verification/verification_result.json`
- `output/semantic-model-v2/phase-5/verification/verification_report.md`
- `output/semantic-model-v2/phase-5/verification/reconstructed_chr_ram.bin`
- `output/semantic-model-v2/phase-5/verification/block_results.json`
- `output/semantic-model-v2/phase-5/verification/coverage_report.json`
- `output/semantic-model-v2/phase-5/verification/verification_evidence.json`
- `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json`
- `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json` (backward-compatible schema extension for native verification Evidence; original schema untouched)
- `output/semantic-model-v2/phase-5/verification/preservation_baseline.sha256.json`
- `output/semantic-model-v2/phase-5/verification/preservation_verification.json`
- `output/semantic-model-v2/phase-5/verification/VERIFICATION_FINAL_REPORT.md` (this report)

**Modified existing files:** none.

---

## 2. Decoder algorithms used

- **DEBF byte-oriented 16-byte tile-row RLE** — instruction-faithful state machine matching fixed-bank `$DEBF–$DF1D` and GF02/EVIDENCE_INDEX §3.2: control byte high nibble + 1 literals, low nibble repeats; repeat 0 fills to 16 bytes; early repeat completion continues literal reads with the counter wrapping `0→0xFF`; 16 output bytes per tile; 16-bit source pointer advance.
- **Destination formula** — `PPU = (((region << 4) | (addr_unit >> 4)) << 8) | ((addr_unit << 4) & 0xFF)`; region from T12 bank_region bit 7, inline selector `$36` bit 0, or 0 for `$DEA2`.
- **Block sources derived from ROM, not hardcoded outputs:**
  - T12 fixed `$DD59` (39×5) for `DE1C(0..4,6)` and excluded transition context `DE1C(7,8)`.
  - T01 room pointer `$8003` → room-0 header `$9FC6` → CHR-list pointer bytes 14–15 → GF08 inline list at `$9FEE`.
  - T13 fixed `$F599` object table → entry 0 for object slots 0–3 (`$DEA2`, bank 3, tile address units `$D7/$DB/$DF/$E3`) and 64-entry scan for room 0 + nonzero field3 → room entry 9 (`$E7` → PPU `$0E70`).
- **Final-writer schedule order:** `DE1C(6)` (frame 831), `DE1C(0..3)` second `$C1E3` reload (848–852), inline entries 1–4 (852–856), object slots + room entry 9 (857), final `DE1C(4)` (858).

---

## 3. Source ROM and capture hashes

| Artifact | Size | SHA-256 |
|---|---:|---|
| Target ROM | 262,160 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Extracted PRG (from ROM header+bytes) | 262,144 | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| Reference PRG artifact | 262,144 | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` (byte-identical to extraction) |
| Frame-960 CHR capture | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| MesenCE `chr_0960.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| Verifier `reconstructed_chr_ram.bin` | 8,192 | `0aecea2fdc758d69e913af21c88726a596e2ae3410bc98fcfeedc95cae9a5469` |

---

## 4. Block-level reconstruction results

| # | Block | Source (bank/CPU) | Source B | Tiles | Dest | Decoded B | Capture match | Final B | Overwritten B |
|---:|---|---|---:|---:|---|---:|---|---:|---:|
| 1 | DE1C(6) | bank 1 `$9578–$9587` | 16 | 2 | `$0800–$081F` | 32 | 0/32 | 0 | 32 |
| 2 | DE1C(0) | bank 7 `$8C5B–$8ED5` | 635 | 46 | `$1D20–$1FFF` | 736 | 736/736 | 736 | 0 |
| 3 | DE1C(1) | bank 7 `$8ED6–$95D4` | 1791 | 127 | `$0000–$07EF` | 2032 | 2032/2032 | 2032 | 0 |
| 4 | DE1C(2) | bank 7 `$957C–$97B6` | 571 | 39 | `$0820–$0A8F` | 624 | 624/624 | 624 | 0 |
| 5 | DE1C(3) | bank 7 `$9CD7–$9D50` | 122 | 8 | `$0CF0–$0D6F` | 128 | 128/128 | 0 | 128 |
| 6 | Room list 1 | bank 7 `$8001–$8B3D` | 2877 | 208 | `$1000–$1CFF` | 3328 | 3328/3328 | 3328 | 0 |
| 7 | Room list 2 | bank 7 `$9CD7–$9D14` | 62 | 4 | `$0CF0–$0D2F` | 64 | 64/64 | 64 | 0 |
| 8 | Room list 3 | bank 7 `$9D15–$9D50` | 60 | 4 | `$0D30–$0D6F` | 64 | 64/64 | 64 | 0 |
| 9 | Room list 4 | bank 7 `$B563–$B6DE` | 380 | 26 | `$0AF0–$0C8F` | 416 | 416/416 | 416 | 0 |
| 10–13 | Object slots 0–3 | bank 3 `$8004–$800B` | 8 | 4 | `$0D70/$0DB0/$0DF0/$0E30` | 64 each | 64/64 each | 64 each | 0 |
| 14 | Room entry 9 | bank 3 `$8613–$8648` | 54 | 4 | `$0E70–$0EAF` | 64 | 64/64 | 64 | 0 |
| 15 | DE1C(4) | bank 7 `$9578–$957B` | 4 | 2 | `$0800–$081F` | 32 | 32/32 | 32 | 0 |

**Excluded transition-context blocks independently decoded (not in final accounting):**
- `DE1C(7)` bank 8 `$892B–$892C` (`0f 80`), 1 tile → `$1FF0–$1FFF`, 16 × `$80`, overwritten by `DE1C(0)`.
- `DE1C(8)` bank 8 `$892B–$892E` (`0f 80 0f ff`), 2 tiles → `$0000–$001F`, decoded as **16 × `$80` + 16 × `$FF`**, overwritten by `DE1C(1)`.

---

## 5. Coverage and overwrite accounting

- CHR-RAM size: **8,192** bytes (`$0000–$1FFF`).
- Logical blocks decoded: **15**; bytes written total: **7,776**.
- Finally covered bytes: **7,616**; uncovered bytes: **576**.
- Overwritten occurrences: **160**; overwritten unique offsets: **160**.
- Write-count histogram: {0: 576, 1: 7,456, 2: 160}.
- Final-writer blocks: **13**; block-level capture matches: **14**; mismatching blocks: **1** (`DE1C(6)`).
- Covered ranges: `$0000-$07EF`, `$0800-$0A8F`, `$0AF0-$0C8F`, `$0CF0-$0EAF`, `$1000-$1CFF`, `$1D20-$1FFF`.
- Overlaps:
  - `DE1C(6)` → `DE1C(4)`, `$0800-$081F`, 32 B, content **not equal**, 0/32 equal.
  - `DE1C(3)` → `Room list 2`, `$0CF0-$0D2F`, 64 B, content identical.
  - `DE1C(3)` → `Room list 3`, `$0D30-$0D6F`, 64 B, content identical.

---

## 6. Mismatch statistics

- Final reconstruction over covered offsets: **7,616 compared, 7,616 match, 0 mismatches**.
- Per-block comparison: 14 blocks match capture; `DE1C(6)` has 32/32 mismatches (overwritten, contributes 0 final bytes).
- Reconstructed binary vs capture differs only at 24 bytes inside the uncovered `$1D00-$1D1F` transition-font region; those bytes are not reconstructed and are excluded from comparison.
- Uncovered capture analysis (context only): 552 zero bytes, 24 nonzero bytes; four all-zero ranges total 544 bytes; `$1D00-$1D1F` is 32 bytes (24/32 nonzero), consistent with MesenCE analysis.

---

## 7. Exact uncovered ranges and inconsistencies

**Calculated uncovered ranges (576 B):**
- `$07F0-$07FF` (16 B)
- `$0A90-$0AEF` (96 B)
- `$0C90-$0CEF` (96 B)
- `$0EB0-$0FFF` (336 B)
- `$1D00-$1D1F` (32 B)

**Explicitly recorded discrepancies:**
1. **Room-list-4 endpoint:** printed as `$0AF0-$0B8F` with 416 B, but computed destination interval from ROM `addr_unit` and 26 tiles is `$0AF0-$0C8F`. Verifier uses the computed interval; typo recorded, not silently repaired.
2. **14 decoded blocks vs 15 rows:** expanding `Object slot 0..3` yields 15 logical block rows; 14 match capture at block level, 1 (`DE1C(6)`) does not; 13 blocks own final bytes because `DE1C(3)` is re-written in two halves by inline entries 2/3 with identical content. Coverage 7,616 is computed from destination union, not assumed.
3. **Overwritten DE1C(6):** independently decoded 32 B from bank 1, block-vs-capture 0/32; overwritten by final `DE1C(4)` (32/32 match); included in bytes-written/overwrite accounting only.
4. **Byte accounting / 576 uncovered:** bytes written 7,776 = covered 7,616 + overwritten occurrences 160; uncovered 576 is not reconstructed. "544 clear-loop zeros + 32 transition-font bytes" is an origin/range split; actual capture has 544 bytes in all-zero ranges plus 32-byte transition region containing 24 nonzero bytes.
5. **Transition DE1C(7)/(8):** excluded from the 15-row final-writer schedule and coverage accounting; decoded separately and reported as overwritten by DE1C(0)/DE1C(1).
6. **New discrepancy found:** `DE1C(8)` source bytes `0F 80 0F FF` decode to 16×`$80` followed by 16×`$FF`; Phase 5 prose describes “32 bytes of `$80` / both `$80` bytes”. Verifier uses decoded bytes; final reconstruction is unaffected because `DE1C(8)` is excluded/overwritten.

---

## 8. Verification Evidence details

- New first-class Evidence record: **`EVD-0023`**
  - `kind = verification_execution`, `source_class = verification_execution`
  - `legacy_ids = []`, `legacy_v1 = null` (native v2 execution evidence; no fabricated legacy ID/entry)
  - Producer: `rom_inspector.chr_ram_verifier` version `1.0.0`, origin `recorded_in_source`
  - Operation description/parameters, command, verifier/operation and `deterministic = true`
  - Input hashes (ROM, PRG, capture) with expected/actual SHA-256, sizes and `valid = true`
  - Output hashes: `reconstructed_chr_ram.bin` SHA-256 `0aecea2f…`, and `verification_result.json`
  - Coverage: `partial` — 7,616 covered / 576 uncovered calculated ranges
  - Confidence: `OBSERVED` (`confidence_origin = recorded_in_source`)
  - Authority assessment: `unclassified` (claim-relative authority not asserted)
  - `missing_metadata = []`
- `verification_evidence.json` records Evidence record, obligation before/after update, claim-confidence before/after and updated-model validation.
- Native verification Evidence required a backward-compatible schema extension (`semantic_model.v2.verified.schema.json`); the original schema and migration schema copy remain byte-identical.

---

## 9. OBL-0001 final status and CL10 confidence

- **OBL-0001:** `not_run` → **`passed`**
  - `verification_status_origin = recorded_in_source`
  - `verifier = {identity: "rom_inspector.chr_ram_verifier", version: "1.0.0", origin: "recorded_in_source"}`
  - `produced_evidence_ids = ["EVD-0023"]`
  - `actual_result` records status passed, 15 blocks, 7,616 covered, 576 uncovered, 160 overwritten, 0 covered mismatches, reconstructed SHA-256, verified acceptance criteria and ranges.
  - Original source-inconsistency limitations retained; verification-scope limitations appended.
- **CL10 confidence:** **`OBSERVED` before → `OBSERVED` after** (unchanged; claim record deep-equal to original).
- Updated model validation: **passed** (extended schema valid, delta semantic checks valid, original model validation passed). Original `semantic_model.v2.json` unchanged (SHA-256 `caf1aae6…`).

---

## 10. Unit and integration test results

- New verifier tests: **26 passed**.
- Pre-existing test baseline: **138 passed**.
- Full suite: **164 passed in 6.11s**.

Coverage includes: valid/invalid ROM hash, valid/invalid capture hash, invalid capture size, synthetic DEBF decoding (including early-repeat quirk), invalid source range, invalid destination range/overflow, overlapping blocks and overwrite ordering, exact coverage/uncovered calculation, synthetic injected mismatch, real end-to-end ROM/capture verification, injected mismatch through the full pipeline (status failed, CL10 preserved), evidence creation, OBL-0001 update, original model preservation, updated-model schema validation, deterministic CLI output, CLI exit codes and delivered artifact consistency.

---

## 11. Protected-file SHA-256 verification

`preservation_verification.json`: **result `passed`, discrepancies `[]`**.

- Baseline recorded before implementation: **958 existing files**.
- **958 / 958 unchanged**, 0 modified, 0 missing.
- Categories: Phase 4 artifacts 3/3, Phase 5 artifacts 3/3, prior Semantic Model v2 outputs 8/8, ROM files 7/7, captures 340/340, existing pipeline outputs 443/443, existing source/tests 41/41, tools 97/97, docs 13/13, project config 3/3.
- Key inputs unchanged: ROM `6bc07e1f…`, PRG `63db32ac…`, capture `8e4136ec…`, original `semantic_model.v2.json` `caf1aae6…`, original schema copy `18643bab…`.
- No existing file was modified; all changes are new files in approved locations.

---

## 12. Known limitations

- Verification covers the documented Phase 5 final-writer block model for room 0 at frame 960 only.
- Uncovered 576 bytes are not reconstructed; `reconstructed_chr_ram.bin` fills them with `0x00` and excludes them from comparison.
- Earlier repeated runtime writes (first `$C1E3` pass, earlier `DE1C(4)`, title/transition/clear-loop writes) are not simulated; the 15-logical-block final-writer schedule reflects documented final content.
- Transition `DE1C(7)/(8)` are decoded only as excluded context; `DE1C(8)` prose discrepancy is recorded, not silently fixed.
- Frame-960 capture is an emulator capture, not hardware proof.
- Verification Evidence authority remains `unclassified`; claim CL10 confidence was deliberately not raised.
- Native verification Evidence required the separate backward-compatible schema extension because the original v2 schema only models legacy-backed Evidence records.
