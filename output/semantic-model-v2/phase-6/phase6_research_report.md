# Phase 6 — Temporal CHR-RAM Reconstruction Research Report

This report documents the production Phase 6 temporal CHR-RAM reconstruction engine for room 0 at frame 960. The original ROM is the reconstruction source, runtime traces are independent corroboration, and emulator captures are comparison targets only.

## 1. Architecture implemented

- New module: `src/rom_inspector/chr_ram_timeline.py` (module `rom_inspector.chr_ram_timeline` 1.0.0).
- Generic temporal engine `ChrRamTimeline` with an explicit unknown initial state for all 8,192 CHR-RAM addresses, ordered write history, known/unknown mask, write counts, final-writer map, address-level provenance, coverage calculation, intermediate reconstruction at a frame or operation index, and a separate read-only capture comparison.
- Public query API: `apply(operation)`, `final_writer(offset)`, `provenance_at(offset)`, `reconstruct_at(frame=...)`, `reconstruct_at(operation_index=...)`, `compare(capture_bytes)`, `coverage()`, `reconstructed_bytes()`, `known_mask_bytes()`.
- No existing Phase 4/5 source, verifier, model, schema, capture or artifact was modified. `chr_ram_verifier.py` is imported read-only for `parse_nes2_rom`, `BankedPrg`, T12/room/object table parsers and the instruction-faithful `$DEBF` decoder.
- Strict data-flow separation: `ROM -> static decoders -> reconstructed CHR-RAM`; `runtime trace -> independent corroboration`; `capture -> separate comparison only`.

## 2. `$FA94` decoder explanation

`$FA94-$FBDB` is translated instruction-faithfully, with helpers `$FB60` (sentinel-bit shift/load), `$FB70` (two-bit read through the same sentinel convention), `$FB95` (prefix table decode) and `$FBAB` (lane-state initialisation), and the five 4-byte state tables at `$FBDC-$FBEE` read directly from fixed-bank PRG bytes. Byte 0 is the unit count: `$00` means 256 units (the `DEC $33`/`BEQ` loop), not zero, and each unit emits exactly 16 bytes (8 immediate `$36` bytes then 8 buffered `$0719[7..0]` bytes in reverse). The bit buffer `$34` uses a sentinel bit created by rotating a newly loaded byte through carry; data bits are consumed MSB-first, 8 per byte. At each unit boundary one header bit selects either retained lane state (1) or re-initialisation of lane modes `$20,X` for X=3..0 (0). For each of 8 positions, a control bit of 1 repeats the previous `$36`/`$37` pair (which persists across units), while 0 reads a 2-bit symbol v, seeds `$36=v` and `$37=2|(v>>1)`, then iterates seven times until the sentinel in `$37` shifts out; each iteration reads the mode `$20,X`, updates X through `$24,X`/`$28,X`/`$2C,X` according to 1-3 transition bits, and shifts bit0(X) into `$36` and bit1(X) into `$37`. The decoder derives the documented output sizes dynamically: FA45(0) = 2,512 B (bank 12 `$B96B`), FA45(1) = 4,000 B (bank 8 `$892F-$904C`, 250 units), FA45(14) = 4,096 B (bank 13 `$AA38`, first byte `$00` = 256 units).

## 3. `$DEBF` decoder integration

The existing instruction-faithful byte-oriented tile-row RLE decoder `debf_decode_bank` from `chr_ram_verifier.py` is reused unchanged for all `$DE1C` T12 entries (including generic entry DE1C(23)), room-0 inline CHR list entries and `$DEA2` object-table blocks. The new module derives source bank/source CPU/destination/tile-count descriptors from the T12 table, room-0 header inline list and T13 object table, then validates decoded size = tile_count x 16.

## 4. Explicit `$92AA` clear operation

The clear loop is an explicit temporal `explicit_fill` operation, not a decoded block: bank 8 `$92AA-$93A1`, clear code `$92C1-$92D3`, CPU instruction `STA $2007` at `$92CC` (observed callback return PC `$92CF`), destination `$0000-$0FFF`, 4,096 writes of `$00`, runtime frames 639-641, derivation class `statically_reconstructed`, runtime observation `directly_observed`. It clears `$0000-$0FFF` and is not interpreted as `$2000-$2FFF`.

## 5. Full 31-operation timeline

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

Intermediate frame states (frame-based reconstruction includes operations whose observed start frame is at or before the requested frame):

| Frame | Operations included | Last operation | Known bytes | Unknown bytes | Coverage |
|---|---|---|---|---|---|
| 20 | 1 | OP-001 | 2512 | 5680 | 0.306640625 |
| 328 | 7 | OP-007 | 8192 | 0 | 1.0 |
| 621 | 8 | OP-008 | 8192 | 0 | 1.0 |
| 639 | 10 | OP-010 | 8192 | 0 | 1.0 |
| 640 | 10 | OP-010 | 8192 | 0 | 1.0 |
| 641 | 11 | OP-011 | 8192 | 0 | 1.0 |
| 831 | 14 | OP-014 | 8192 | 0 | 1.0 |
| 852 | 22 | OP-022 | 8192 | 0 | 1.0 |
| 857 | 30 | OP-030 | 8192 | 0 | 1.0 |
| 860 | 31 | OP-031 | 8192 | 0 | 1.0 |
| 960 | 31 | OP-031 | 8192 | 0 | 1.0 |

## 6. Runtime trace correlation

- CPU `$2007` writes: 69132; PPU-bus writes: 69132; paired 1:1: True.
- CPU-to-PPU cycle delta exactly +1: True; value mismatches: 0; frame-label crossing pairs: 3.
- CHR-RAM writes (`$0000-$1FFF` filter): 31648 across 31 sessions; unique addresses: 8192; covers all 8,192 addresses: True.
- CHR writer return-PC counts: {'$92CF': 4096, '$DF02': 13219, '$DF0C': 3725, '$FB43': 5304, '$FB55': 5304}.
- Non-CHR PPU writes excluded by address filter: 37484; this includes nametable/palette writes from `$D98B` return PC `$D9E4`, `$DA92/$DA5A` VRAM queue return PCs `$DAB8/$DAE0`, and FA94 nametable writes via `$FB43/$FB55`.
- Correlation result: `passed`; address mismatches 0, value mismatches 0, writer-PC mismatches 0.

Ordering uses CPU cycles and trace stream order; frame labels are recorded only for reporting. Three CPU/PPU pairs cross frame-label boundaries. Callbacks fire pre-write; the recorded `v` is the value about to be written (pre-mutation) and matches decoded bytes 1:1; attribution uses CPU `$2007` return PCs mapped to static `STA $2007` instructions, never the raw PPU-bus callback PC (mid-fetch).

| # | Operation | Label | Writes | Addr mis | Value mis | Writer-PC mis | Writer PCs | CPU cycles | Status |
|---|---|---|---|---|---|---|---|---|---|
| 1 | OP-001 | FA45(0) | 2512 | 0 | 0 | 0 | $FB43,$FB55 | 584378-1009865 | matched |
| 2 | OP-002 | DE1C(0) | 736 | 0 | 0 | 0 | $DF02,$DF0C | 9023066-9045695 | matched |
| 3 | OP-003 | DE1C(1) | 2032 | 0 | 0 | 0 | $DF02,$DF0C | 9045956-9109115 | matched |
| 4 | OP-004 | DE1C(2) | 624 | 0 | 0 | 0 | $DF02,$DF0C | 9109376-9129035 | matched |
| 5 | OP-005 | DE1C(3) | 128 | 0 | 0 | 0 | $DF02,$DF0C | 9129293-9133339 | matched |
| 6 | OP-006 | FA45(14) | 4096 | 0 | 0 | 0 | $FB43,$FB55 | 9141030-9755338 | matched |
| 7 | OP-007 | DE1C(23) | 2048 | 0 | 0 | 0 | $DF02,$DF0C | 9755584-9813591 | matched |
| 8 | OP-008 | FA45(1) | 4000 | 0 | 0 | 0 | $FB43,$FB55 | 18462399-19025545 | matched |
| 9 | OP-009 | DE1C(7) | 16 | 0 | 0 | 0 | $DF02,$DF0C | 19025791-19026030 | matched |
| 10 | OP-010 | $92AA clear loop | 4096 | 0 | 0 | 0 | $92CF | 19026100-19064913 | matched |
| 11 | OP-011 | DE1C(8) | 32 | 0 | 0 | 0 | $DF02,$DF0C | 19065129-19065684 | matched |
| 12 | OP-012 | DE1C(4) | 32 | 0 | 0 | 0 | $DF02,$DF0C | 24421741-24422296 | matched |
| 13 | OP-013 | DE1C(6) | 32 | 0 | 0 | 0 | $DF02,$DF0C | 24727250-24727985 | matched |
| 14 | OP-014 | DE1C(0) | 736 | 0 | 0 | 0 | $DF02,$DF0C | 24728261-24751109 | matched |
| 15 | OP-015 | DE1C(1) | 2032 | 0 | 0 | 0 | $DF02,$DF0C | 24751370-24814967 | matched |
| 16 | OP-016 | DE1C(2) | 624 | 0 | 0 | 0 | $DF02,$DF0C | 24815228-24835106 | matched |
| 17 | OP-017 | DE1C(3) | 128 | 0 | 0 | 0 | $DF02,$DF0C | 24835364-24839410 | matched |
| 18 | OP-018 | DE1C(0) | 736 | 0 | 0 | 0 | $DF02,$DF0C | 25235017-25258526 | matched |
| 19 | OP-019 | DE1C(1) | 2032 | 0 | 0 | 0 | $DF02,$DF0C | 25258787-25323668 | matched |
| 20 | OP-020 | DE1C(2) | 624 | 0 | 0 | 0 | $DF02,$DF0C | 25323929-25344418 | matched |
| 21 | OP-021 | DE1C(3) | 128 | 0 | 0 | 0 | $DF02,$DF0C | 25344676-25348722 | matched |
| 22 | OP-022 | Room inline entry 1 | 3328 | 0 | 0 | 0 | $DF02,$DF0C | 25349015-25454615 | matched |
| 23 | OP-023 | Room inline entry 2 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25454892-25456894 | matched |
| 24 | OP-024 | Room inline entry 3 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25457160-25459126 | matched |
| 25 | OP-025 | Room inline entry 4 | 416 | 0 | 0 | 0 | $DF02,$DF0C | 25459395-25473262 | matched |
| 26 | OP-026 | Object slot 0 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25491968-25493155 | matched |
| 27 | OP-027 | Object slot 1 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25493582-25494769 | matched |
| 28 | OP-028 | Object slot 2 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25495199-25496386 | matched |
| 29 | OP-029 | Object slot 3 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25496816-25498003 | matched |
| 30 | OP-030 | Room entry 9 | 64 | 0 | 0 | 0 | $DF02,$DF0C | 25498843-25500720 | matched |
| 31 | OP-031 | DE1C(4) | 32 | 0 | 0 | 0 | $DF02,$DF0C | 25520645-25521200 | matched |

## 7. Special findings

- **Clear-loop target correction:** `$92AA` writes 4,096 zeros to `$0000-$0FFF`. Final-writer clear-loop ranges: $07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF (544 bytes total). Phase 5 prose describing `$2000-$2FFF` is corrected by finding I09.
- **576-byte origin:** 544 bytes are final-writer zeros from the `$92AA` clear loop and 32 bytes at `$1D00-$1D1F` are transition-font bytes from the FA45(1)/`$FA94` stream. The original Phase 5 documents were not edited.
- **Transition font `$1D00-$1D1F`:** decoded from bank 8 `$892F-$904C` to `$1000-$1F9F`; values match the documented 32 bytes: True; values `E890608080000000F0E0800000000000FFFFFFFBFFFFD9DDFFFFFFFCF1E2E6E6`. The decoder derives these bytes from the ROM stream; the expected sequence is used only as a validation target.
- **DE1C(7) / DE1C(8):** both execute in the captured session. DE1C(7) writes 16 x `$80` to `$1FF0-$1FFF` at frame 639; DE1C(8) writes 16 x `$80` then 16 x `$FF` to `$0000-$001F` at frame 641. Both ranges are overwritten before frame 960; the verifier's decoder is correct and the Phase 5 all-`$80` prose for DE1C(8) is documented as a discrepancy in I09.
- **Other PPU writers:** address filtering is explicit and tested. Attribution uses CPU `$2007` return PCs mapped to static `STA $2007` instructions (`$92CF`, `$DF02`, `$DF0C`, `$FB43`, `$FB55`), never the raw PPU-bus callback PC; writes outside `$0000-$1FFF` are excluded even when the writer PC is a CHR writer (observed FA94 nametable writes via `$FB43/$FB55`).

## 8. Frame-960 reconstruction results

- Observed write sessions: 31 (expected 31).
- Total CHR writes: 31648 (expected 31,648).
- Unique addresses written: 8192; overwritten occurrences: 23456.
- Known bytes: 8192; unknown bytes: 0; coverage fraction: 1.0.
- Reconstructed image SHA-256: `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`; known-mask SHA-256: `6ba042a6672c64272ce75901468fd210026cd674fe9f1e11b46c9302e47e2136`.
- Final-writer bytes: clear loop 544, transition font 32; remaining bytes are from room-load blocks listed below.
- Write-count histogram: {'2': 576, '3': 4064, '4': 80, '5': 2848, '6': 624}.

Final-writer breakdown:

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

## 9. Provenance model

Every operation carries `operation_id`, `sequence_number`, `operation_type`, `source_function`, `source_cpu_address`, `physical_prg_bank`, `source_cpu_range`, `source_prg_offset`, `source_file_offset`, `destination_start`, `destination_end`, `decoded_size`, `decoder`, `runtime_frame_start`, `runtime_frame_end`, `observed_writer_pc`, `evidence_refs`, `derivation_class`, `runtime_observation`, `confidence` and `limitations`. All 31 operations are `statically_reconstructed` and separately `directly_observed` in the MesenCE trace. Address-level provenance records each byte's known state, value, write count, ordered write history and final writer.

## 10. Frame-960 comparison and cross-emulator comparison

- FCEUX frame-960 capture comparison: 8192 matches, 0 mismatches, 0 unknown skipped; capture SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`.
- MesenCE frame-960 capture comparison: 8192 matches, 0 mismatches, 0 unknown skipped.
- Cross-emulator snapshot comparison: FCEUX 2.8.1 vs MesenCE 2.2.1+d4fd23ec; 8192 bytes compared, 0 differing bytes; hashes equal: True.
- Epistemic distinction: emulator agreement is not independent ROM reconstruction and is not hardware proof; the independent reconstruction chain is ROM -> static decoders -> CHR-RAM.

## 11. Semantic Model v2 integration

- Base model: `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` (unchanged on disk).
- New Evidence: `EVD-0024` (runtime capture, confidence OBSERVED), `EVD-0025` (derived analysis, confidence STRONGLY INFERRED), `EVD-0026` (verification execution, confidence OBSERVED); all authority assessments remain unclassified.
- New obligation: `OBL-0002` — Full frame-960 CHR-RAM reconstruction; status `passed`.
- New finding: `I09` covering the Phase 5 clear-target documentation error, corrected origin of the 576 bytes, and the DE1C(8) documentation discrepancy, referencing EVD-0024 and EVD-0025.
- Schema: `semantic_model.v2.phase6.schema.json` extends the Phase 5 verified schema backward-compatibly; original schema and Phase 5 verified schema are unchanged.
- Model validation valid: True; OBL-0001 unchanged: True; CL10 confidence unchanged: True.

## 12. Preservation

Preservation verification: `passed` — 972/972 protected files unchanged, 0 modified, 0 missing; key protected files all unchanged: True.

## 13. Known limitations

- Scope is room 0 at frame 960 for the captured execution path and input script only; other rooms, frames, PAL-like branches (`$EB != 0`) and unobserved streams are not covered.
- Initial CHR-RAM state is unknown by construction; full coverage is established only by explicit writes.
- Emulator capture and cross-emulator agreement are not hardware proof.
- Runtime trace ordering/attribution uses CPU cycles, stream order and mapped CPU return PCs; raw PPU-bus callback PC is mid-fetch and is not used for attribution.
- `$FA94` token semantics were derived instruction-faithfully and validated on the three observed streams and the complete runtime CHR trace; unobserved streams remain untested.
- Phase 5 prose errors are recorded as I09 rather than editing original Phase 5 documents.
