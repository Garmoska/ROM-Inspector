# Phase 6 — Acceptance Report

**Overall status: PASSED**

The reconstruction engine explains not only what every CHR-RAM byte contains, but how it acquired that value. The ROM is the reconstruction source; runtime traces are independent corroboration; captures are comparison targets only.

## 1. Architecture implemented

- `src/rom_inspector/chr_ram_timeline.py` — generic temporal CHR-RAM reconstruction engine with unknown initial state, ordered write operations, decoded block writes, explicit fill operations, overlapping writes, last-writer determination, address-level provenance, reconstruction at a specified operation index or frame, coverage calculation and separate capture comparison.
- Required API implemented: `apply(operation)`, `final_writer(offset)`, `provenance_at(offset)`, `reconstruct_at(frame=...)`, `reconstruct_at(operation_index=...)`, `compare(capture_bytes)`, `coverage()`.
- Separation enforced: reconstruction functions accept only ROM-derived operations; the capture is passed only to the separate `compare()` step; runtime traces are read only in the separate `correlate_runtime_trace()` corroboration step.
- Existing Phase 4/5 implementations and protected files were not modified.

## 2. `$FA94` decoder explanation

`$FA94-$FBDB` is translated instruction-faithfully, with helpers `$FB60` (sentinel-bit shift/load), `$FB70` (two-bit read through the same sentinel convention), `$FB95` (prefix table decode) and `$FBAB` (lane-state initialisation), and the five 4-byte state tables at `$FBDC-$FBEE` read directly from fixed-bank PRG bytes. Byte 0 is the unit count: `$00` means 256 units (the `DEC $33`/`BEQ` loop), not zero, and each unit emits exactly 16 bytes (8 immediate `$36` bytes then 8 buffered `$0719[7..0]` bytes in reverse). The bit buffer `$34` uses a sentinel bit created by rotating a newly loaded byte through carry; data bits are consumed MSB-first, 8 per byte. At each unit boundary one header bit selects either retained lane state (1) or re-initialisation of lane modes `$20,X` for X=3..0 (0). For each of 8 positions, a control bit of 1 repeats the previous `$36`/`$37` pair (which persists across units), while 0 reads a 2-bit symbol v, seeds `$36=v` and `$37=2|(v>>1)`, then iterates seven times until the sentinel in `$37` shifts out; each iteration reads the mode `$20,X`, updates X through `$24,X`/`$28,X`/`$2C,X` according to 1-3 transition bits, and shifts bit0(X) into `$36` and bit1(X) into `$37`. The decoder derives the documented output sizes dynamically: FA45(0) = 2,512 B (bank 12 `$B96B`), FA45(1) = 4,000 B (bank 8 `$892F-$904C`, 250 units), FA45(14) = 4,096 B (bank 13 `$AA38`, first byte `$00` = 256 units).

Validation targets derived through the decoder (not hardcoded outputs): FA45(0) 2,512 bytes, FA45(1) 4,000 bytes, FA45(14) 4,096 bytes. FA45(1) stream consumption ends at `$904C` (pointer advances to `$904D`).

## 3. `$DEBF` integration

The existing instruction-faithful `$DEBF` decoder from `chr_ram_verifier.py` is reused unchanged. The Phase 6 module adds generic T12 descriptor support (including DE1C(23), which is absent from the Phase 5 DE1C_CONTEXT subset), room-0 inline CHR list decoding and DEA2/T13 object block decoding.

## 4. Full 31-operation timeline

| # | Operation | Label | Type | PRG bank | Source CPU range | Destination | Bytes | Frames | Derivation | Runtime | Decoded SHA-256 prefix |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | OP-001 | FA45(0) | fa45_bitstream_decode | 12 | (47467, 48878) | $0000-$09CF | 2512 | 20-34 | statically_reconstructed | directly_observed | 3ce42778542dbe98 |
| 2 | OP-002 | DE1C(0) | de1c_tile_rle_decode | 7 | (35931, 36565) | $1D20-$1FFF | 736 | 304-304 | statically_reconstructed | directly_observed | 6d555de6897046f7 |
| 3 | OP-003 | DE1C(1) | de1c_tile_rle_decode | 7 | (36566, 38356) | $0000-$07EF | 2032 | 304-306 | statically_reconstructed | directly_observed | 48aaa2e989fef9d0 |
| 4 | OP-004 | DE1C(2) | de1c_tile_rle_decode | 7 | (38268, 38838) | $0820-$0A8F | 624 | 306-307 | statically_reconstructed | directly_observed | 227203c7620bb570 |
| 5 | OP-005 | DE1C(3) | de1c_tile_rle_decode | 7 | (40151, 40272) | $0CF0-$0D6F | 128 | 307-307 | statically_reconstructed | directly_observed | a384769e733c60a0 |
| 6 | OP-006 | FA45(14) | fa45_bitstream_decode | 13 | (43576, 45494) | $1000-$1FFF | 4096 | 308-328 | statically_reconstructed | directly_observed | 853f75da248cfa09 |
| 7 | OP-007 | DE1C(23) | de1c_tile_rle_decode | 9 | (46485, 47910) | $0800-$0FFF | 2048 | 328-330 | statically_reconstructed | directly_observed | 03d2939e916d499b |
| 8 | OP-008 | FA45(1) | fa45_bitstream_decode | 8 | (35119, 36940) | $1000-$1F9F | 4000 | 621-639 | statically_reconstructed | directly_observed | e2c98b8dfad6fc51 |
| 9 | OP-009 | DE1C(7) | de1c_tile_rle_decode | 8 | (35115, 35116) | $1FF0-$1FFF | 16 | 639-639 | statically_reconstructed | directly_observed | 4e972baaee2ad54f |
| 10 | OP-010 | $92AA clear loop | explicit_fill | 8 | (37569, 37587) | $0000-$0FFF | 4096 | 639-641 | statically_reconstructed | directly_observed | ad7facb2586fc6e9 |
| 11 | OP-011 | DE1C(8) | de1c_tile_rle_decode | 8 | (35115, 35118) | $0000-$001F | 32 | 641-641 | statically_reconstructed | directly_observed | 4c2d6d4eefad0593 |
| 12 | OP-012 | DE1C(4) | de1c_tile_rle_decode | 7 | (38264, 38267) | $0800-$081F | 32 | 821-821 | statically_reconstructed | directly_observed | 66687aadf862bd77 |
| 13 | OP-013 | DE1C(6) | de1c_tile_rle_decode | 1 | (38264, 38279) | $0800-$081F | 32 | 831-831 | statically_reconstructed | directly_observed | 56df00d050f04e71 |
| 14 | OP-014 | DE1C(0) | de1c_tile_rle_decode | 7 | (35931, 36565) | $1D20-$1FFF | 736 | 831-832 | statically_reconstructed | directly_observed | 6d555de6897046f7 |
| 15 | OP-015 | DE1C(1) | de1c_tile_rle_decode | 7 | (36566, 38356) | $0000-$07EF | 2032 | 832-834 | statically_reconstructed | directly_observed | 48aaa2e989fef9d0 |
| 16 | OP-016 | DE1C(2) | de1c_tile_rle_decode | 7 | (38268, 38838) | $0820-$0A8F | 624 | 834-835 | statically_reconstructed | directly_observed | 227203c7620bb570 |
| 17 | OP-017 | DE1C(3) | de1c_tile_rle_decode | 7 | (40151, 40272) | $0CF0-$0D6F | 128 | 835-835 | statically_reconstructed | directly_observed | a384769e733c60a0 |
| 18 | OP-018 | DE1C(0) | de1c_tile_rle_decode | 7 | (35931, 36565) | $1D20-$1FFF | 736 | 848-849 | statically_reconstructed | directly_observed | 6d555de6897046f7 |
| 19 | OP-019 | DE1C(1) | de1c_tile_rle_decode | 7 | (36566, 38356) | $0000-$07EF | 2032 | 849-851 | statically_reconstructed | directly_observed | 48aaa2e989fef9d0 |
| 20 | OP-020 | DE1C(2) | de1c_tile_rle_decode | 7 | (38268, 38838) | $0820-$0A8F | 624 | 851-852 | statically_reconstructed | directly_observed | 227203c7620bb570 |
| 21 | OP-021 | DE1C(3) | de1c_tile_rle_decode | 7 | (40151, 40272) | $0CF0-$0D6F | 128 | 852-852 | statically_reconstructed | directly_observed | a384769e733c60a0 |
| 22 | OP-022 | Room inline entry 1 | room_inline_tile_rle_decode | 7 | (32769, 35645) | $1000-$1CFF | 3328 | 852-855 | statically_reconstructed | directly_observed | 656897ef022e74ea |
| 23 | OP-023 | Room inline entry 2 | room_inline_tile_rle_decode | 7 | (40151, 40212) | $0CF0-$0D2F | 64 | 855-855 | statically_reconstructed | directly_observed | 6edf42b3fc9e6057 |
| 24 | OP-024 | Room inline entry 3 | room_inline_tile_rle_decode | 7 | (40213, 40272) | $0D30-$0D6F | 64 | 855-855 | statically_reconstructed | directly_observed | 98a6ae0897e26a29 |
| 25 | OP-025 | Room inline entry 4 | room_inline_tile_rle_decode | 7 | (46435, 46814) | $0AF0-$0C8F | 416 | 855-856 | statically_reconstructed | directly_observed | c959f36df1501b7c |
| 26 | OP-026 | Object slot 0 | dea2_tile_rle_decode | 3 | (32772, 32779) | $0D70-$0DAF | 64 | 857-857 | statically_reconstructed | directly_observed | f5a5fd42d16a2030 |
| 27 | OP-027 | Object slot 1 | dea2_tile_rle_decode | 3 | (32772, 32779) | $0DB0-$0DEF | 64 | 857-857 | statically_reconstructed | directly_observed | f5a5fd42d16a2030 |
| 28 | OP-028 | Object slot 2 | dea2_tile_rle_decode | 3 | (32772, 32779) | $0DF0-$0E2F | 64 | 857-857 | statically_reconstructed | directly_observed | f5a5fd42d16a2030 |
| 29 | OP-029 | Object slot 3 | dea2_tile_rle_decode | 3 | (32772, 32779) | $0E30-$0E6F | 64 | 857-857 | statically_reconstructed | directly_observed | f5a5fd42d16a2030 |
| 30 | OP-030 | Room entry 9 | dea2_tile_rle_decode | 3 | (34323, 34376) | $0E70-$0EAF | 64 | 857-857 | statically_reconstructed | directly_observed | 6a2ade3014fe2e3a |
| 31 | OP-031 | DE1C(4) | de1c_tile_rle_decode | 7 | (38264, 38267) | $0800-$081F | 32 | 858-858 | statically_reconstructed | directly_observed | 66687aadf862bd77 |

## 5. CHR write count

- Sections/operations: 31.
- Total CHR writes: 31648 (expected 31,648).
- Unique addresses written: 8192; overwritten occurrences: 23456.
- Runtime corroboration observed 31648 CHR writes; writer return-PC counts: {'$92CF': 4096, '$DF02': 13219, '$DF0C': 3725, '$FB43': 5304, '$FB55': 5304}.

## 6. Coverage and known-mask results

- Initial state: 0 known / 8,192 unknown.
- Frame-960 known bytes: 8192; unknown bytes: 0; coverage fraction: 1.0.
- Covered ranges: ['$0000-$1FFF']; uncovered ranges: [].
- Known mask: `chr_ram_known_mask.bin` (8,192 bytes, SHA-256 `6ba042a6672c64272ce75901468fd210026cd674fe9f1e11b46c9302e47e2136`); reconstructed image: `chr_ram_reconstruction.bin` (SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`).
- Write-count histogram: {'2': 576, '3': 4064, '4': 80, '5': 2848, '6': 624}.

## 7. Final-writer statistics

- Final writer clear-loop bytes: 544; final writer transition-font bytes: 32.

| Operation | Label | Type | Destination | Final-writer bytes | Writer mechanism |
|---|---|---|---|---|---|
| OP-008 | FA45(1) | fa45_bitstream_decode | $1000-$1F9F | 32 | $FA45 -> $FA94 |
| OP-010 | $92AA clear loop | explicit_fill | $0000-$0FFF | 544 | $92AA clear loop |
| OP-018 | DE1C(0) | de1c_tile_rle_decode | $1D20-$1FFF | 736 | $DE1C -> $DEBF |
| OP-019 | DE1C(1) | de1c_tile_rle_decode | $0000-$07EF | 2032 | $DE1C -> $DEBF |
| OP-020 | DE1C(2) | de1c_tile_rle_decode | $0820-$0A8F | 624 | $DE1C -> $DEBF |
| OP-022 | Room inline entry 1 | room_inline_tile_rle_decode | $1000-$1CFF | 3328 | $C6C2 inline CHR list -> $DEBF |
| OP-023 | Room inline entry 2 | room_inline_tile_rle_decode | $0CF0-$0D2F | 64 | $C6C2 inline CHR list -> $DEBF |
| OP-024 | Room inline entry 3 | room_inline_tile_rle_decode | $0D30-$0D6F | 64 | $C6C2 inline CHR list -> $DEBF |
| OP-025 | Room inline entry 4 | room_inline_tile_rle_decode | $0AF0-$0C8F | 416 | $C6C2 inline CHR list -> $DEBF |
| OP-026 | Object slot 0 | dea2_tile_rle_decode | $0D70-$0DAF | 64 | $DEA2 -> $DEBF |
| OP-027 | Object slot 1 | dea2_tile_rle_decode | $0DB0-$0DEF | 64 | $DEA2 -> $DEBF |
| OP-028 | Object slot 2 | dea2_tile_rle_decode | $0DF0-$0E2F | 64 | $DEA2 -> $DEBF |
| OP-029 | Object slot 3 | dea2_tile_rle_decode | $0E30-$0E6F | 64 | $DEA2 -> $DEBF |
| OP-030 | Room entry 9 | dea2_tile_rle_decode | $0E70-$0EAF | 64 | $DEA2 -> $DEBF |
| OP-031 | DE1C(4) | de1c_tile_rle_decode | $0800-$081F | 32 | $DE1C -> $DEBF |

## 8. Provenance model

Each of the 31 operations records operation ID, sequence number, type, source function, CPU address/range, physical PRG bank, PRG/file offsets, destination interval, decoded size, decoder, runtime frame range, observed writer PCs, Evidence references, derivation class, runtime observation, confidence and limitations. `derivation_class` (`statically_reconstructed`) and `runtime_observation` (`directly_observed`) are recorded separately. Address-level provenance includes every write in order and the final writer for all 8,192 addresses.

## 9. Frame-960 comparison

- FCEUX capture: 8192 matches / 0 mismatches over 8192 compared known bytes; unknown skipped 0; capture SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`.
- MesenCE capture: 8192 matches / 0 mismatches.
- Capture bytes were not used in decoding or state construction; comparison is a separate operation after the complete image was built.

## 10. Cross-emulator comparison

- FCEUX 2.8.1 and MesenCE 2.2.1+d4fd23ec each provide an 8,192-byte frame-960 CHR-RAM snapshot; both files have SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` (FCEUX) and `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` (MesenCE).
- Bytes compared: 8192; differing bytes: 0; fully identical: True.
- Capture conditions: FCEUX 1200-frame session with the scripted Start/Right input schedule and snapshot at frame 960; MesenCE Companion Capture 01 run-a, 1205 frames (1200-frame main timeline + 5-frame tail), same input schedule, snapshot at frame 960, not truncated.
- Explicit distinction: emulator agreement is separate from the independent ROM-only reconstruction, and emulator agreement is not hardware proof.

## 11. New Evidence records

| Evidence | Source class | Confidence | Authority | Producer | Version |
|---|---|---|---|---|---|
| EVD-0024 | runtime_capture | OBSERVED | unclassified | MesenCE (Mesen.exe) | 2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2 |
| EVD-0025 | derived_analysis | STRONGLY INFERRED | unclassified | rom_inspector.chr_ram_timeline | 1.0.0 |
| EVD-0026 | verification_execution | OBSERVED | unclassified | rom_inspector.chr_ram_timeline | 1.0.0 |

- EVD-0024: native runtime capture Evidence for MesenCE Companion Capture 01 CHR write trace and snapshots (confidence OBSERVED, authority unclassified).
- EVD-0025: native derived-analysis Evidence for the static temporal reconstruction and 31-operation write catalog (confidence STRONGLY INFERRED, authority unclassified).
- EVD-0026: verification execution Evidence produced by `rom_inspector.chr_ram_timeline` 1.0.0, recording input/output hashes, operation, parameters, coverage, limitations, verification result and artifacts (confidence OBSERVED, authority unclassified).
- New finding I09 covers the Phase 5 clear-target documentation error, the corrected origin of the 576 bytes, and the DE1C(8) decoder/documentation discrepancy, referencing EVD-0024 and EVD-0025.
- Validation: schema valid `True`, duplicate IDs 0, reference errors 0, Phase 5 base model still valid against Phase 5 schema: True.

## 12. OBL-0002 final status

- Verification status: **`passed`**.
- Produced Evidence: ['EVD-0026'].
- Scope: room 0, frame 960, 31 operations, 31,648 writes, 8,192 known bytes, 0 unknown bytes, 0 mismatches.
- Acceptance criteria met: True.

## 13. OBL-0001 unchanged confirmation

OBL-0001 is deep-equal to the Phase 5 verified model: `True`; verification status remains `passed`.

## 14. CL10 confidence unchanged confirmation

CL10 statement and confidence are unchanged (`OBSERVED`): statement unchanged `True`, confidence unchanged `True`, full record unchanged `True`.

## 15. Test results

Test execution summary provided to the deterministic artifact generator:

{
  "status": "passed",
  "command": "PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q",
  "baseline_tests_passed": 164,
  "phase6_tests_passed": 39,
  "full_suite_tests_passed": 203,
  "full_suite_status": "passed"
}

## 16. Preservation results

- Status: `passed`
- Baseline: `output/semantic-model-v2/phase-6/preservation_baseline.sha256.json` (SHA-256 `ed7f9d361751bd3b51f555a77e7a672594be64f8f4ebba434853b6a36f5d496f`), 972 protected files.
- Unchanged: 972; modified: 0; missing: 0.
- Key protected files all unchanged: True (19 checks: verifier, Phase 5 model/schema/verifier outputs, ROM, PRG and captures).

## 17. Known limitations

- Scope is one room (room 0), one frame (960) and one captured input script.
- Initial CHR-RAM state is unknown until explicitly written; no implicit zero initialisation.
- Emulator agreement and deterministic reconstruction are not hardware proof.
- Runtime attribution uses CPU return PCs mapped to static stores, not raw PPU callback PCs; three CPU/PPU pairs cross frame-label boundaries, so ordering uses cycles and stream order.
- `$FA94` token semantics are validated on the observed streams (FA45(0), FA45(1), FA45(14)); unobserved streams and PAL-like branches are outside this phase.
- Phase 5 documentation discrepancies are recorded in I09 without modifying Phase 5 artifacts.

## 18. Acceptance criteria

| # | Acceptance criterion | Status |
|---|---|---|
| 1 | The FA94 decoder is independently implemented and tested. | passed |
| 2 | All 31 CHR-writing sessions are represented. | passed |
| 3 | All 31,648 writes are accounted for. | passed |
| 4 | Initial CHR-RAM state is unknown, not assumed zero. | passed |
| 5 | Every address has explicit provenance at frame 960. | passed |
| 6 | All 8,192 bytes are known at frame 960. | passed |
| 7 | Reconstruction uses original ROM data only. | passed |
| 8 | Runtime traces are used only for corroboration. | passed |
| 9 | All 8,192 reconstructed bytes match the capture. | passed |
| 10 | Cross-emulator comparison is reported separately. | passed |
| 11 | EVD-0024, EVD-0025 and EVD-0026 are valid. | passed |
| 12 | OBL-0002 reflects the actual result. | passed |
| 13 | OBL-0001 remains unchanged and passed. | passed |
| 14 | CL10 remains unchanged. | passed |
| 15 | All tests pass. | passed |
| 16 | All preservation checks pass. | passed |
