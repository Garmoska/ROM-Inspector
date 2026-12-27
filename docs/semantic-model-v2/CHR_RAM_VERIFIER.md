# CHR-RAM Reconstruction Verifier — OBL-0001

**Module:** `src/rom_inspector/chr_ram_verifier.py`  
**Verifier identity/version:** `rom_inspector.chr_ram_verifier` / `1.0.0`  
**Operation:** `chr_ram_reconstruction_verify`  
**Target obligation:** `OBL-0001` (claim `CL10`)  
**Output directory:** `output/semantic-model-v2/phase-5/verification/`

The verifier independently reconstructs the documented room-0 frame-960 CHR-RAM image from the
original NES 2.0 ROM and the documented decoder/tables, compares covered bytes against the
frame-960 capture, calculates coverage from destination intervals (not hardcoded results), records
machine-readable Evidence, and writes a separately updated v2 model. Original v1/v2 artifacts,
original schema, ROM, PRG and capture files remain unmodified.

---

## 1. Command

Run from the repository root:

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.chr_ram_verifier verify `
    --model output/semantic-model-v2/phase-5/semantic_model.v2.json `
    --obligation OBL-0001 `
    --output-dir output/semantic-model-v2/phase-5/verification/
```

Arguments:

- `--model` (required): original v2 model (`rom-inspector-semantic-model/2`) containing `OBL-0001`
  with `verification_status = not_run`.
- `--obligation` (required): obligation ID (`OBL-0001`).
- `--output-dir` (required): directory receiving verification artifacts (created if absent).
- `--repo-root` (optional, default `.`): repository root used to resolve the relative input paths
  recorded in `OBL-0001.required_inputs`.

Exit codes: `0` passed; `1` failed or inconclusive; `2` blocked (required input/model invalid);
`3` CLI/IO error. No network access, no emulator dependency, no new Python dependency beyond
`jsonschema` already required by Semantic Model v2.

Python API: `execute_verification(model_dict, "OBL-0001", repo_root=..., rom_path=..., prg_path=...,
capture_path=..., original_mapping=...)`, `verify_cli(...)`, `write_outputs(outcome, output_dir)`,
`build_verified_schema()`, `validate_verified_model(...)`, plus lower-level functions
`parse_nes2_rom`, `BankedPrg`, `debf_decode_bank`, `decode_block`, `apply_schedule`,
`parse_de1c_table`, `parse_room_inline_chr_list`, `parse_room_object_table`.

---

## 2. Reconstruction method and traceability

1. **Original ROM -> PRG extraction.** Read the NES 2.0 ROM, validate its SHA-256 against
   `OBL-0001` EV01/target ROM, parse the 16-byte NES 2.0 header, and extract the PRG image
   (`prg_banks * 16,384` bytes). Validate the extracted PRG SHA-256 against EV07 and verify it is
   byte-identical to the required EV07 PRG artifact.
2. **Block descriptors derived from ROM tables/headers.**
   - **DE1C(0..4,6)** from fixed table T12 `$DD59` (39 x 5-byte records) using GF06 address math.
     The documented call/final-writer selection is 0..3 (`$C1E3`), 4 (final `$EF5A`), 6 (`$882D`
     tail), plus transition context 7/8 (excluded from final accounting).
   - **Room inline CHR entries 1..4** by resolving T01 room-0 header
     (`$8003` -> `$9FC6`), reading the header CHR-list pointer (bytes 14–15 -> `$9FEE`), and parsing
     the GF08 list (`[bank, tile_count, addr_unit, src_lo, src_hi]`, `0xFF` region selector
     decrement, `0x00` terminator).
   - **Object slots 0..3** and **room-entry 9** from T13 `$F599` records: slots use entry 0 source
     pointer/bank 3 to destinations derived from tile-address unit `$D7 + 4*slot`; room entries are
     selected by scanning the 64 copied entries for room id 0 and nonzero field 3, with destinations
     continuing from `$E7 + 4*match`.
3. **DEBF decoder.** Instruction-faithful state machine matching fixed-bank `$DEBF-$DF1D` and
   documented GF02/EVIDENCE_INDEX section 3.2: control byte high nibble + 1 = literal count, low
   nibble = repeat count; repeat the last literal until count exhausted or 16-byte tile fills;
   repeat count 0 fills to 16; early repeat completion continues reading literals with the literal
   counter wrapping `0 -> 0xFF`; each tile emits exactly 16 bytes and the 16-bit source pointer
   advances past consumed bytes. No output bytes are read from previous reports or cached files.
4. **Destination formula.** `PPU = (((region << 4) | (addr_unit >> 4)) << 8) | ((addr_unit << 4) & 0xFF)`
   with region bit from T12 bank_region bit 7, room-list `$36` bit 0, or 0 for `$DEA2`.
5. **Final-writer schedule.** 15 logical block entries in documented observed/load order:
   `DE1C(6)` (frame 831), `DE1C(0..3)` (second `$C1E3` reload frames 848–852), room inline entries
   1..4 (frames 852–856), object slots 0..3 + room entry 9 (frame 857), final `DE1C(4)` (frame 858).
   Repeated identical runtime passes and transition writes are documented separately and not
   simulated.
6. **Coverage and comparison.** Write decoded bytes in schedule order into an 8,192-byte buffer
   while tracking write counts/last writer. Covered offsets are the union of destination intervals;
   uncovered offsets are the complement in `$0000-$1FFF`. Compare every covered offset
   byte-for-byte with the capture; compare each block at its destination too; record every mismatch.
   Uncovered offsets are not reconstructed (buffer fill `0x00`) and are reported separately.

---

## 3. Outputs

| File | Purpose |
|---|---|
| `verification_result.json` | Machine-readable inputs/hashes, decoder traceability, reconstruction/coverage/comparison summary, acceptance criteria, discrepancies, limitations. |
| `verification_report.md` | Human-readable verification report. |
| `reconstructed_chr_ram.bin` | 8,192-byte image independently generated by the verifier; covered bytes decoded; uncovered bytes `0x00` (not reconstructed). |
| `block_results.json` | Per-block source/destination/tile/decode/capture comparison/final-writer/overwrite data, excluded transition context, overlaps and overwrite accounting. |
| `coverage_report.json` | Calculated covered/uncovered ranges and byte accounting, overwrite accounting, uncovered capture analysis, input hashes. |
| `verification_evidence.json` | New Evidence record (`EVD-0023`), input/output hashes, result summary, obligation update and claim-confidence preservation. |
| `semantic_model.v2.verified.json` | Separate updated v2 model: original content + new Evidence record + updated `OBL-0001`; original `semantic_model.v2.json` untouched. |
| `semantic_model.v2.verified.schema.json` | Backward-compatible schema extension adding native `verification_execution` Evidence shape; original schema untouched. |

All JSON/Markdown use UTF-8, LF, `indent=2`, no timestamps and no absolute paths; two independent
runs produce byte-identical outputs.

---

## 4. Evidence record and obligation update

On successful execution (passed/failed/inconclusive; blocked due invalid inputs does not update
the model):

- New Evidence record `EVD-0023`:
  - `kind`/`source_class`: `verification_execution`;
  - `legacy_ids: []`, `legacy_v1: null` (native v2 evidence, not a fabricated legacy entry);
  - producer `rom_inspector.chr_ram_verifier` `1.0.0`, operation description/parameters;
  - ROM context populated from the target ROM; per-evidence confidence `OBSERVED` with
    `confidence_origin = recorded_in_source`;
  - coverage `partial` with calculated covered/uncovered ranges;
  - `authority_assessment` remains `unclassified` (claim-relative authority not asserted);
  - `verification_execution` detail: verifier, operation, command, input hashes, output hashes,
    result summary, acceptance criteria, artifacts;
  - source artifact hash declaration = SHA-256 of `reconstructed_chr_ram.bin`
    (`hash_declaration_origin = verifier_recorded`).
  - `missing_metadata` is `[]` (all fields recorded by the execution).
- `OBL-0001` updated:
  - `verification_status` = actual outcome (`passed`/`failed`/`inconclusive`),
    `verification_status_origin = recorded_in_source`;
  - `verifier = {identity: "rom_inspector.chr_ram_verifier", version: "1.0.0", origin: "recorded_in_source"}`;
  - `produced_evidence_ids = ["EVD-0023"]`;
  - `actual_result` = structured outcome summary;
  - `limitations` retains source-inconsistency limitations and adds verification-scope limitations.
- **Claim `CL10` confidence is never changed by the verifier** (`OBSERVED` before and after).
- All other model content is deep-equal to the original.

The original schema did not have a native-v2 Evidence record shape (`legacy_ids` required one
`EVxx` ID and `legacy_v1` was required). Rather than fabricate a legacy entry or mutate the
original schema/migration output, the verifier emits a backward-compatible schema extension
(saved as `semantic_model.v2.verified.schema.json`) and validates the updated model against it plus
delta semantic checks (all original validation remains applicable to the unchanged original model).

---

## 5. Documented discrepancies (recorded, not silently repaired)

The verifier explicitly reports:

- **Room-list-4 endpoint:** printed as `$0AF0-$0B8F` (26 tiles / 416 B) but computed destination
  interval from ROM `addr_unit` and tile count is `$0AF0-$0C8F`; verifier uses computed interval.
- **14 decoded blocks vs 15 logical rows:** expanding the `Object slot 0..3` row yields 15 block
  rows; block-level capture comparison gives 14 matches + 1 mismatch (`DE1C(6)`); 13 blocks own
  final bytes because `DE1C(3)` is re-written in two halves by inline entries 2/3 with identical
  content. Coverage (7,616) is calculated from destination union.
- **Overwritten `DE1C(6)`:** decoded 32 bytes, 0/32 match capture, overwritten by final `DE1C(4)`
  (32/32 match); included in bytes-written/overwrite accounting only.
- **Byte accounting:** bytes written total 7,776; finally covered 7,616; overwritten occurrences
  160 (128 from `DE1C(3)` + 32 from `DE1C(6)`); uncovered 576. Uncovered capture analysis reports
  552 zero bytes and 24 nonzero bytes in capture: four all-zero ranges total 544 bytes, plus the
  32-byte `$1D00-$1D1F` transition-font region (24/32 nonzero per MesenCE). "544 zeros + 32
  transition-font bytes" is an origin/range split, not a count of nonzero bytes.
- **Transition `DE1C(7)/(8)`** decoded as excluded context (not rows of the Phase 5 final table),
  overwritten by `DE1C(0)`/`DE1C(1)`. New finding: `DE1C(8)` source bytes `$892B-$892E` =
  `0F 80 0F FF` decode to 16 x `$80` followed by 16 x `$FF`, whereas Phase 5 prose describes
  "both `$80` bytes". The verifier uses the decoded bytes; final reconstruction is unaffected
  because `DE1C(8)` is excluded/overwritten.

---

## 6. Limitations

- Covers the documented Phase 5 final-writer block model for room 0 at frame 960 only.
- Uncovered 576 bytes are not reconstructed; binary fills them with `0x00`.
- Earlier repeated runtime loads and title/transition/clear-loop writes are not simulated.
- The frame-960 CHR capture is an emulator capture, not hardware proof.
- Verification authority assessment remains unclassified; claim `CL10` confidence is unchanged.
