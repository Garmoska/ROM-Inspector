# NES ROM Analysis Report — Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes

*RetroGame Factory — ROM Inspector (Proof of Concept) · generated 2026-12-21T21:12:58+00:00 · tool v0.1.0*

---

## 1. Executive Summary

**Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes** is a 262,160 B (256.0 KiB) **NES 2.0** image using **mapper 71** (Codemasters / Camerica (mapper 71), inferred from the mapper number). It contains 262,144 B (256.0 KiB) of PRG-ROM (16 × 16 KiB banks) and CHR-RAM (8,192 B (8.0 KiB) declared in the NES 2.0 header).

Interrupt vectors: **NMI $C007**, **RESET $EE20**, **IRQ/BRK $FFF9** (read from the last 6 bytes of PRG-ROM).

### Stage results

| Stage | Status | Summary |
|---|---|---|
| A - ROM identification | ok | NES 2.0, mapper 71, 262,144 B (256.0 KiB) PRG, CHR-RAM |
| B - Binary structure | ok | 3 sections, 16 PRG banks, 1 validation finding(s) |
| C - Graphics analysis | ok | CHR-RAM: no static CHR-ROM; runtime PPU capture rendered (frame 600) |
| D - Static code analysis (Python) | ok | 1381 instructions in fixed bank, 61 candidate entries, 55 hardware-register references |
| D - Ghidra headless analysis | ok | None functions, None memory blocks, language 6502:LE:16:default |
| E - Dynamic analysis | ok | FCEUX 2.8.1 ran 1200 frames, 21 screenshots |
| F - Preliminary gameplay findings | partial | static/dynamic evidence synthesised |
| Report generation | ok | ROM_ANALYSIS_REPORT.md + metadata.json |

### Key findings

- Deterministic recursive descent from the hardware vectors decoded **1381 instructions** (2830 bytes, 17.27% of the fixed bank) and identified **61 candidate entry points** (vectors, JSR and JMP targets) without assigning semantic names.
- Hardware register references found in decoded fixed-bank code: APU_$4011 (write ×1), APU_STATUS (write ×1), JOY1 (read ×1), JOY1 (write ×2), OAMADDR (write ×2), OAMDMA (write ×2), PPUADDR (write ×20), PPUCTRL (write ×5), PPUDATA (read ×2), PPUDATA (write ×9).
- Heuristic scan found 96 candidate `LDA #imm; STA $C000-$FFFF` mapper-register write sequences in PRG bank(s) 0, 10, 11, 12, 13, 14, 15.
- The cartridge uses **CHR-RAM** (no static CHR-ROM). The emulator capture of PPU memory at frame 600 yielded runtime pattern tables (PT0: 225 unique / 29 blank of 256, PT1: 245 unique / 9 blank of 256) and a palette dump; a 256×240 background reconstruction was rendered from captured nametable/CHR/palette state.
- Ghidra 12.1.4 bank-aware overlay analysis (`6502:LE:16:default`): **15 overlay blocks**, **14 cross-bank sites** annotated, **14 overlay functions**, 14 explicit references (default physical references preserved; decompiler call-rendering limitation documented).
- FCEUX 2.8.1 ran the ROM for **1200 frames**, captured 21 screenshots, 4 PPU/RAM state snapshots, and logged 11581 writes to the $C000-$FFFF mapper register window.

> **Scope statement:** this is an experimental, game-independent research utility. It does not reconstruct the game, does not classify every PRG byte as code, and does not invent semantic function names. Header-derived facts, inferred mapper knowledge, heuristic candidates and AI-assisted interpretations are labelled separately throughout this report.

### Phase 2 bank-aware analysis (corrected / validated)

- Canonical five-field address model active for mapper 71 / submapper 0 (16 × 16384 B PRG banks). Every exported symbol, reference, call resolution and trace event retains physical PRG bank, CPU address, bank-relative offset, PRG-ROM offset and ROM file offset ([bank_map.json](bank_map.json)).
- Static cross-bank call sites: **21** (CONFIRMED=14, INFERRED=0, AMBIGUOUS=1, UNRESOLVED=6); ambiguous/unresolved sites are preserved without speculative targets.
- `0xEE73 JSR $BBB6` → **bank 11 at 0xBBB6** (PRG 0x2FBB6, file 0x02FBC6) — **CONFIRMED**; evidence: STA $C015.
- `0xEE7B JSR $B500` → **bank 12 at 0xB500** (PRG 0x33500, file 0x033510) — **CONFIRMED**; evidence: STA $C016.
- Ghidra 12.1.4 bank-aware overlay run: **15 overlay blocks** created, **14 cross-bank sites** annotated, **14 overlay functions** disassembled/decompiled, explicit overlay references added alongside preserved default physical references.
- Ghidra MCP verification through the existing bridge: **verified_with_notes** ([details](#ghidra-mcp-bank-aware-verification)).
- Bank-aware FCEUX trace: 56846 events (45213 bank-qualified EXEC, 11581 mapper-write events); verification — bank 11 `$EE73→$BBB6`: **runtime_verified**, bank 12 `$EE7B→$B500`: **runtime_verified**, bank 8 `$92B2`: **runtime_verified**.

## 2. ROM Metadata

### File-level facts (measured from the file)

| Property | Value | Source |
|---|---|---|
| File name | Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes | File system |
| File size | 262,160 B (256.0 KiB) | File measurement |
| SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` | Computed (read-only) |
| MD5 | `69e62a47a4279163d9c02d50dd774a98` | Computed (read-only) |
| CRC32 | `1a93cbfc` | Computed (read-only) |
| Original ROM unchanged after analysis | True | SHA-256 re-check after all stages |

The ROM file is opened read-only; SHA-256 before analysis: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`, after analysis: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

### Header-derived information (NES 2.0 header)

Raw header bytes (16 bytes at file offset 0x000000):

```text
4e 45 53 1a 10 00 71 48 00 00 00 07 02 00 00 01
```

| Offset | Value | Binary | Decoded meaning |
|---|---|---|---|
| 0x00 | 0x4E | 01001110 | Magic 'N' |
| 0x01 | 0x45 | 01000101 | Magic 'E' |
| 0x02 | 0x53 | 01010011 | Magic 'S' |
| 0x03 | 0x1A | 00011010 | Magic 0x1A |
| 0x04 | 0x10 | 00010000 | PRG-ROM size LSB: 16 × 16 KiB = 262,144 B |
| 0x05 | 0x00 | 00000000 | CHR-ROM size LSB: 0 × 8 KiB = 0 B (0 = CHR-RAM) |
| 0x06 | 0x71 | 01110001 | Flags 6: mirroring=vertical, battery=False, trainer=False, four-screen=False, mapper bits 0-3=7 |
| 0x07 | 0x48 | 01001000 | Flags 7: console type=0, NES 2.0 id bits=2, mapper bits 4-7=4 |
| 0x08 | 0x00 | 00000000 | Flags 8: mapper bits 8-11=0, submapper=0 |
| 0x09 | 0x00 | 00000000 | Flags 9: PRG size MSB=0, CHR size MSB=0 |
| 0x0A | 0x00 | 00000000 | Flags 10: PRG-RAM shift=0, PRG-NVRAM shift=0 |
| 0x0B | 0x07 | 00000111 | Flags 11: CHR-RAM shift=7, CHR-NVRAM shift=0 |
| 0x0C | 0x02 | 00000010 | Flags 12: CPU/PPU timing=2 (other bits 0x00) |
| 0x0D | 0x00 | 00000000 | Flags 13: Vs. System type=0 |
| 0x0E | 0x00 | 00000000 | Flags 14: misc ROM count=0 |
| 0x0F | 0x01 | 00000001 | Flags 15: default expansion device=0x01 |

| Field | Value | Where it comes from |
|---|---|---|
| Header format | NES 2.0 | Header (flags 7 bits 2-3 = 0b10 identifies NES 2.0) |
| PRG-ROM size | 262,144 B (256.0 KiB) (16 × 16 KiB) | Header bytes 4 and 9 |
| CHR-ROM size | 0 B (0 × 8 KiB) | Header bytes 5 and 9 |
| Cartridge memory | CHR-RAM (no CHR-ROM bytes in file) | Header (CHR-ROM size = 0) |
| Mapper number | 71 (0x47) | Header bytes 6, 7, 8 |
| Submapper | 0 | Header byte 8 high nibble |
| Mirroring | vertical | Header flags 6 bit 0 and bit 3 |
| Battery-backed RAM | False | Header flags 6 bit 1 |
| Trainer | False | Header flags 6 bit 2 |
| Console type | 0 (NES / Famicom) | Header flags 7 bits 0-1 |
| CPU/PPU timing | 2 (Multiple timing regions) | Header byte 12 bits 0-1 |
| PRG-RAM / PRG-NVRAM | 0 B / 0 B | Header byte 10 nibbles (64 << shift) |
| CHR-RAM / CHR-NVRAM | 8,192 B (8.0 KiB) / 0 B | Header byte 11 nibbles (64 << shift) |
| Misc ROMs | 0 | Header byte 14 bits 0-1 |
| Default expansion device | 0x01 (Standard NES/Famicom controllers) | Header byte 15 |

### Inferred information (external mapper knowledge, not stored in the ROM)

| Property | Value | Basis |
|---|---|---|
| Mapper name | Codemasters / Camerica (mapper 71) | mapper database (external knowledge) |
| Mapper family | Codemasters (unlicensed) | mapper database (external knowledge) |
| Mapper description | Unlicensed Codemasters/Camerica mapper (validated against NESdev docs). 16 KiB switchable PRG bank at $8000-$BFFF; last 16 KiB PRG bank fixed at $C000-$FFFF; 8 KiB CHR-RAM; no PRG-RAM; no bus conflicts. Submapper 0 uses hardwired horizontal/vertical mirroring; submapper 1 (Fire Hawk) uses a separate single-screen mirroring register at $8000-$9FFF. | Mapper database |
| CHR memory kind | CHR-RAM | CHR-ROM size == 0 |
| CHR-RAM size | 8,192 B (8.0 KiB) | NES 2.0 header byte 11 |

Documented mapper register behaviour (inferred; verified against runtime evidence in section 7 where available):

- Bank-select register is written to $C000-$FFFF; low bits (4 bits on BF9093 / Aladdin CCU inner register) select the 16 KiB PRG bank at $8000-$BFFF; upper bits are ignored for bank selection.
- No bus conflicts are documented for mapper 71. The value written is the stored register value (A/X/Y), not the address index.
- Mirroring for submapper 0 (this header) is hardwired per header flags (vertical here); there is no bit-4 mirroring control in the $C000-$FFFF bank register. Fire Hawk (submapper 1) uses a separate $8000-$9FFF register bit 4.
- $E000-$FFFF is also the CIC stun control region (address line A0 controls the latch) and aliases the bank-select register in emulator decode.
- Power-on bank state is not specified by NESdev mapper documentation; MAME resets to bank 0; the ROM writes bank 0 ($C00A) before the first switchable-window call.
- $8000-$BFFF writes belong to the mapper-232/Quattro outer register or Fire Hawk mirroring register; single-game Aladdin ALGNV11 carts wire the 4-bit inner register at $C000-$FFFF (external PCB docs).
- External documentation: NESdev INES Mapper 071, NES 2.0 submappers, INES Mapper 232; MAME Camerica board source; FCEU-lineage mapper 71 source.

> Note: Header declares no PRG-RAM. NES games still have 2 KB of internal CPU work RAM ($0000-$07FF); this field only describes cartridge PRG-RAM.

### Header validation

Warnings raised while decoding the header:

- ⚠ NES 2.0 timing nibble is 2 ('multiple timing regions'); no single NTSC/PAL region is declared.

Declared layout size = 16 (header) + 0 (trainer) + 262144 (PRG) + 0 (CHR) = 262,160 bytes; actual file size = 262,160 bytes.

## 3. Binary Structure

### Section layout

| Section | Kind | File offset range | Size | SHA-256 (truncated) | Entropy (bits/B) | Zero bytes | Description |
|---|---|---|---|---|---|---|---|
| Header | header | 0x000000 - 0x00000F | 16 B | `e65e98829bff8212…` | 3.0306 | 37.5% | NES 2.0 header |
| PRG-ROM | prg | 0x000010 - 0x04000F | 262,144 B (256.0 KiB) | `63db32ac17243a42…` | 7.1778 | 11.6% | 16 x 16 KB PRG-ROM unit(s) |
| CHR-ROM | chr | 0x040010 - 0x040010 | 0 B | — | — | — | Absent: header declares CHR-RAM (0 CHR-ROM bytes in file) |

- PRG-ROM full SHA-256: `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f`

### Address spaces used in this report

The same byte has four different addresses depending on the context. Keeping them apart is essential for bank-switched cartridges:

| Address space | Range | Example | Notes |
|---|---|---|---|
| File offset | 0x000000 - 0x04000F | PRG-ROM starts at 0x000010 | Byte position inside the .nes file (includes the 16-byte header). |
| PRG-ROM offset | 0x00000 - 0x3FFFF | bank 15 starts at PRG offset 0x3C000 | Offset inside the extracted PRG-ROM payload (header and trainer removed). |
| Bank-relative offset | 0x0000 - 0x3FFF | offset 0x3FFA inside bank 15 holds the NMI vector low byte | Offset inside one PRG bank; file offset = PRG start + bank * bank_size + offset. |
| CPU address (PRG window) | $8000 - $FFFF | $8000-$BFFF = switchable 16 KB bank; $C000-$FFFF = fixed last bank | 16-bit address seen by the 6502. $8000-$BFFF depends on the bank register at runtime. |
| Runtime RAM / I/O | $0000 - $7FFF | $0000-$07FF CPU RAM, $2000-$2007 PPU registers, $4014 OAM DMA, $4016-$4017 controllers | Not present in the ROM file; mirrored and accessed through the CPU bus at runtime. |

### PRG bank map (inferred layout from mapper database)

- Bank size: **16,384 B (16.0 KiB)**; bank count: **16**; layout mode: fixed-last-bank (16 KB switchable window + 16 KB fixed window).
- Basis: inferred from mapper number via mapper database. Power-on bank assumption for the flat view: bank 0 at $8000-$BFFF.
- Mapping formula: `file_offset = PRG_start (0x000010) + bank × 0x4000 + bank_offset`; fixed bank CPU address = `$C000 + bank_offset`; switchable bank CPU address = `$8000 + bank_offset` while the bank register selects that bank.

| Bank | Role | File offset | PRG offset | CPU window(s) | Entropy | Zeros | First byte | First byte = bank # | SHA-256 (trunc.) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | switchable | 0x000010 | 0x00000 | $8000-$BFFF | 6.81 | 3.1% | $00 | yes | `47bc9bfec377…` |
| 1 | switchable | 0x004010 | 0x04000 | $8000-$BFFF | 6.97 | 6.5% | $01 | yes | `24af3ed6b7f3…` |
| 2 | switchable | 0x008010 | 0x08000 | $8000-$BFFF | 6.90 | 16.9% | $02 | yes | `11144f59895c…` |
| 3 | switchable | 0x00C010 | 0x0C000 | $8000-$BFFF | 5.99 | 25.0% | $03 | yes | `001bee0ac567…` |
| 4 | switchable | 0x010010 | 0x10000 | $8000-$BFFF | 6.68 | 14.5% | $04 | yes | `9dc423edd653…` |
| 5 | switchable | 0x014010 | 0x14000 | $8000-$BFFF | 6.34 | 18.5% | $05 | yes | `ec9cef79be02…` |
| 6 | switchable | 0x018010 | 0x18000 | $8000-$BFFF | 6.58 | 10.3% | $06 | yes | `415f0cd4459a…` |
| 7 | switchable | 0x01C010 | 0x1C000 | $8000-$BFFF | 6.80 | 15.9% | $07 | yes | `d6d055aa2f5a…` |
| 8 | switchable | 0x020010 | 0x20000 | $8000-$BFFF | 7.03 | 12.8% | $08 | yes | `bb600444bc4e…` |
| 9 | switchable | 0x024010 | 0x24000 | $8000-$BFFF | 6.71 | 17.5% | $09 | yes | `efdbc872079d…` |
| 10 | switchable | 0x028010 | 0x28000 | $8000-$BFFF | 7.23 | 9.3% | $0A | yes | `6e22d1b63cac…` |
| 11 | switchable | 0x02C010 | 0x2C000 | $8000-$BFFF | 7.18 | 7.9% | $0B | yes | `326bab9bc100…` |
| 12 | switchable | 0x030010 | 0x30000 | $8000-$BFFF | 6.93 | 10.3% | $0C | yes | `26c953b4e502…` |
| 13 | switchable | 0x034010 | 0x34000 | $8000-$BFFF | 7.46 | 7.0% | $0D | yes | `b56828c4260e…` |
| 14 | switchable | 0x038010 | 0x38000 | $8000-$BFFF | 7.30 | 5.2% | $0E | yes | `026f15a07212…` |
| 15 | fixed | 0x03C010 | 0x3C000 | $C000-$FFFF | 7.16 | 4.9% | $00 | no | `09b3a90ab26c…` |

### Interrupt vector table (last 6 bytes of PRG-ROM)

| Vector | Storage slot (CPU, PRG/file offset) | Target CPU address | Target file offset (if fixed bank) | Target PRG offset | First instructions at target |
|---|---|---|---|---|---|
| NMI | $FFFA (slot PRG 0x3FFFA, file 0x04000A) | $C007 | 0x03C017 | 0x3C007 | C007: 4C 27 D4 JMP $D427 |
| RESET | $FFFC (slot PRG 0x3FFFC, file 0x04000C) | $EE20 | 0x03EE30 | 0x3EE20 | EE20: 78       SEI ; EE21: D8       CLD ; EE22: A2 FF    LDX #$FF |
| IRQ/BRK | $FFFE (slot PRG 0x3FFFE, file 0x04000E) | $FFF9 | 0x040009 | 0x3FFF9 | FFF9: 40       RTI |

File offsets assume the vector target lies in the fixed last bank mapped at $C000-$FFFF. The storage slots are $FFFA (NMI), $FFFC (RESET) and $FFFE (IRQ/BRK); Ghidra's default symbols/entry_points report those slot addresses, not the targets.

- IRQ/BRK vector $FFF9 points into the last 16 bytes of the fixed bank, immediately before the vector table.

### Structural anomalies and observations

**Anomalies / validation findings:**

- Header: NES 2.0 timing nibble is 2 ('multiple timing regions'); no single NTSC/PAL region is declared.

**Observations (not necessarily errors):**

- 15 of 16 PRG banks start with a byte equal to their bank index (bank-ID signature pattern; inferred from byte layout).
- CHR-ROM is absent (0 bytes in file). Graphics are stored in CHR-RAM and written by code at runtime; static tile extraction from the ROM file is not possible.
- NES 2.0 header declares 0 bytes of cartridge PRG-RAM; CPU work RAM ($0000-$07FF) still exists inside the console.

### Canonical five-field address model and bank map (Phase 2)

The reusable `AddressTranslator` (`address_model.py`) is the only implementation of address conversion. Field order: **physical PRG bank, CPU address, bank-relative offset, PRG-ROM offset, original ROM file offset** ([bank_map.json](bank_map.json)).

| Mapper profile field | Value | Provenance |
|---|---|---|
| Mapper / submapper | 71 / 0 | Measured (header) + implemented profile |
| PRG bank size / count | 16384 B / 16 | Measured (header PRG size) + external docs |
| Switchable / fixed windows | ['0x8000', '0xBFFF'] / ['0xC000', '0xFFFF'] | External docs (NESdev mapper 071) |
| Bank register range / mask | ['0xC000', '0xFFFF'] / 0x0F | External docs; bank value = stored register A/X/Y |
| Bus conflicts | none | External docs: none for mapper 71 |
| Mirroring mode | hardwired_header | External docs + measured header (submapper 0 hardwired vertical) |
| CIC region | ['0xE000', '0xFFFF'] | External docs: $E000-$FFFF, address line A0 |
| Initial bank (modelling) | bank 0 — reset_assumption(bank0; MAME reset convention, hardware power-on not specified by NESdev) | Inferred assumption (MAME reset convention; not hardware-specified) |

| Physical bank | Role | CPU window | PRG bank base | ROM file base | Ghidra representation |
|---|---|---|---|---|---|
| 0 | switchable | ['0x8000', '0xBFFF'] | 0x00000 | 0x000010 | bank00 |
| 1 | switchable | ['0x8000', '0xBFFF'] | 0x04000 | 0x004010 | bank01 |
| 2 | switchable | ['0x8000', '0xBFFF'] | 0x08000 | 0x008010 | bank02 |
| 3 | switchable | ['0x8000', '0xBFFF'] | 0x0C000 | 0x00C010 | bank03 |
| 4 | switchable | ['0x8000', '0xBFFF'] | 0x10000 | 0x010010 | bank04 |
| 5 | switchable | ['0x8000', '0xBFFF'] | 0x14000 | 0x014010 | bank05 |
| 6 | switchable | ['0x8000', '0xBFFF'] | 0x18000 | 0x018010 | bank06 |
| 7 | switchable | ['0x8000', '0xBFFF'] | 0x1C000 | 0x01C010 | bank07 |
| 8 | switchable | ['0x8000', '0xBFFF'] | 0x20000 | 0x020010 | bank08 |
| 9 | switchable | ['0x8000', '0xBFFF'] | 0x24000 | 0x024010 | bank09 |
| 10 | switchable | ['0x8000', '0xBFFF'] | 0x28000 | 0x028010 | bank10 |
| 11 | switchable | ['0x8000', '0xBFFF'] | 0x2C000 | 0x02C010 | bank11 |
| 12 | switchable | ['0x8000', '0xBFFF'] | 0x30000 | 0x030010 | bank12 |
| 13 | switchable | ['0x8000', '0xBFFF'] | 0x34000 | 0x034010 | bank13 |
| 14 | switchable | ['0x8000', '0xBFFF'] | 0x38000 | 0x038010 | bank14 |
| 15 | fixed | ['0xC000', '0xFFFF'] | 0x3C000 | 0x03C010 | RAM (physical fixed bank) |

| Example location | Physical bank | CPU address | Bank-relative offset | PRG-ROM offset | ROM file offset |
|---|---|---|---|---|---|
| Caller JSR $BBB6 in FUN_ee69 | 15 | 0xEE73 | 0x2E73 | 0x3EE73 | 0x03EE83 |
| Target bank11_FUN_bbb6 | 11 | 0xBBB6 | 0x3BB6 | 0x2FBB6 | 0x02FBC6 |
| Bank-0 physical $BBB6 (flat default) | 0 | 0xBBB6 | 0x3BB6 | 0x03BB6 | 0x003BC6 |
| Bank-8 vblank loop $92B2 | 8 | 0x92B2 | 0x12B2 | 0x212B2 | 0x0212C2 |
| NMI vector storage slot | 15 | 0xFFFA | 0x3FFA | 0x3FFFA | 0x04000A |

## 4. Graphics Analysis

### CHR-RAM cartridge: no static CHR-ROM

The header declares **0 bytes of CHR-ROM**; the NES 2.0 header byte 11 (0x07) implies 8,192 B (8.0 KiB) of CHR-RAM. Tile data is not stored as ready-to-display CHR patterns in the ROM file: the program writes tiles into PPU pattern memory ($0000-$1FFF) at runtime. Static pattern-table extraction from the ROM file is therefore not possible, and any 'tiles' found by blind entropy search in PRG-ROM would be unverified guesses.

The graphics stage therefore relies on the emulator runtime capture (Stage E) to obtain the real PPU pattern memory, palette RAM and nametables.

### Runtime-captured PPU graphics (from emulator state)

- Source: runtime PPU memory capture (traces/chr_pattern_frame_0600.bin), CHR-RAM at **frame 600**.
- Raw capture copy: [chr_ram_captured.bin](graphics/runtime_captured/chr_ram_captured.bin) (8,192 B (8.0 KiB); PPU $0000-$1FFF).

| Pattern table | PPU namespace | Tiles | Unique tiles | Blank tiles | Most repeated | Contact sheet |
|---|---|---|---|---|---|---|
| 0 | PT0 ($0000-$0FFF, background) | 256 | 225 | 29 | tile 87 ×29, tile 94 ×4 | [PNG](graphics/runtime_captured/runtime_pattern_table_0_contact_sheet.png) |
| 1 | PT1 ($1000-$1FFF, sprites) | 256 | 245 | 9 | tile 0 ×9, tile 56 ×2, tile 136 ×2 | [PNG](graphics/runtime_captured/runtime_pattern_table_1_contact_sheet.png) |

![Runtime pattern table 0 contact sheet](graphics/runtime_captured/runtime_pattern_table_0_contact_sheet.png)

![Runtime pattern table 1 contact sheet](graphics/runtime_captured/runtime_pattern_table_1_contact_sheet.png)

> The contact sheets above decode the **runtime-captured** PPU pattern memory (after the game uploaded its tiles), not raw bytes from the ROM file.

### Runtime palette RAM ($3F00-$3F1F)

Captured palette bytes: `2c 05 15 0d 2c 15 30 21 2c 19 29 0d 2c 16 0d 26 2c 0d 10 30 2c 0d 15 28 2c 0d 06 26 2c 0d 30 2c` (universal backdrop colour index 0x2C).

| Palette type | Slot | NES colour indices | Approx. RGB (2C02 table) |
|---|---|---|---|
| background | 0 | $2C $05 $15 $0D | (56,180,204) (92,0,48) (160,20,100) (0,0,0) |
| background | 1 | $2C $15 $30 $21 | (56,180,204) (160,20,100) (236,238,236) (76,154,236) |
| background | 2 | $2C $19 $29 $0D | (56,180,204) (40,114,0) (116,196,0) (0,0,0) |
| background | 3 | $2C $16 $0D $26 | (56,180,204) (152,34,32) (0,0,0) (236,106,100) |
| sprite | 0 | $2C $0D $10 $30 | (56,180,204) (0,0,0) (152,150,152) (236,238,236) |
| sprite | 1 | $2C $0D $15 $28 | (56,180,204) (0,0,0) (160,20,100) (160,170,0) |
| sprite | 2 | $2C $0D $06 $26 | (56,180,204) (0,0,0) (84,4,0) (236,106,100) |
| sprite | 3 | $2C $0D $30 $2C | (56,180,204) (0,0,0) (236,238,236) (56,180,204) |

![Palette swatches](graphics/runtime_captured/palette_swatches.png)

NES colour indices are exact PPU values from the capture; RGB values are an approximation from a standard 2C02 palette table.

### Background reconstruction from captured PPU state

- Nametable 0 tiles + attribute table (traces/nametable_frame_0600.bin), pattern table $1000 selected by the last PPUCTRL write ($90), and captured palette RAM were combined into a 256×240 image.
- Reconstructed from captured PPU state (nametable 0, palette RAM, CHR memory) at scroll (0,0); does not include sprites, mid-frame scroll changes or earlier nametable scroll.

![Background reconstruction](graphics/runtime_captured/background_reconstruction_frame_0600.png)

Compare with the emulator framebuffer screenshot in section 7 (which also includes sprites and any mid-frame scroll effects).

Additional background reconstructions from the other full PPU state captures in this run:

| Frame | PPUCTRL | BG pattern table | Nametable source | Image |
|---|---|---|---|---|
| 240 | $81 | $0000 | traces/nametable_frame_0240.bin | [PNG](graphics/runtime_captured/background_reconstruction_frame_0240.png) |
| 960 | $90 | $1000 | traces/nametable_frame_0960.bin | [PNG](graphics/runtime_captured/background_reconstruction_frame_0960.png) |
| 1200 | $90 | $1000 | traces/nametable_frame_1200.bin | [PNG](graphics/runtime_captured/background_reconstruction_frame_1200.png) |

**Frame 240** background reconstruction ($0000 pattern table, PPUCTRL $81):

![Background reconstruction frame 240](graphics/runtime_captured/background_reconstruction_frame_0240.png)

**Frame 960** background reconstruction ($1000 pattern table, PPUCTRL $90):

![Background reconstruction frame 960](graphics/runtime_captured/background_reconstruction_frame_0960.png)

**Frame 1200** background reconstruction ($1000 pattern table, PPUCTRL $90):

![Background reconstruction frame 1200](graphics/runtime_captured/background_reconstruction_frame_1200.png)

### Method and caveats

- The header declares no CHR-ROM: this cartridge uses CHR-RAM. Graphics tiles are written by code at runtime and cannot be extracted statically from the ROM file. Use an emulator capture of PPU memory ($0000-$1FFF) to obtain the runtime pattern tables.
- Raw tile extraction does **not** reconstruct complete sprites, metasprites, tilemaps or animation sequences by itself.
- Tile previews are rendered with a synthetic grayscale palette for pattern clarity; real on-screen colours come only from runtime palette RAM.
- Tile inventory data: [tile_inventory.json](graphics/tile_inventory.json).

## 5. Static Code Analysis

### Execution entry points and vectors

| Entry | CPU address | Meaning |
|---|---|---|
| RESET | $EE20 | Execution starts here after power-on / reset |
| NMI | $C007 | Non-maskable interrupt (typically PPU vblank) |
| IRQ/BRK | $FFF9 | IRQ / BRK handler |

First instructions decoded at each vector target:

**RESET** ($EE20):

```asm
EE20: 78       SEI
EE21: D8       CLD
EE22: A2 FF    LDX #$FF
EE24: 9A       TXS
EE25: A9 0A    LDA #$0A
EE27: 85 72    STA $72
```

**NMI** ($C007):

```asm
C007: 4C 27 D4 JMP $D427
```

**IRQ_BRK** ($FFF9):

```asm
FFF9: 40       RTI
```

Fixed-bank entry points used for recursive descent: $C007, $EE20, $FFF9.
Vector/targets falling into the switchable window $8000-$BFFF (bank cannot be resolved statically): $8001, $80E7, $8130, $8444, $8650, $865F, $874F, $882D, $8A63, $90F9, $92AA, $93A2.

**Bank-value table candidate:** fixed-bank bytes $C00A..$C019 contain 16 consecutive ascending values `00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f` (bank offsets 0x000A+). This is a consecutive ascending byte run consistent with a bank-number table (e.g. indexed `STA $C00A,X` / `STA $C00A+n` writes of bank values). Mapper 71 has no documented bus conflicts, so this is NOT a bus-conflict-safe mechanism; the table's exact purpose is a hypothesis. Runtime bank-register writes match the address = $C00A + value pattern in the logged sample (see section 7).

### Mapper and bank-switching considerations

- Mapper 71 (Codemasters / Camerica (mapper 71)): **16 PRG banks × 16,384 B (16.0 KiB)**, 15 switchable bank(s) at $8000-$BFFF and 1 fixed bank at $C000-$FFFF (inferred layout).
- A flat linear disassembly of the whole 256 KiB PRG image cannot represent runtime execution: banks 0-14 share the same CPU address window $8000-$BFFF and are visible only while the mapper register selects them. Only the last bank ($C000-$FFFF) has a stable CPU mapping, so recursive descent was restricted to that bank.
- Bank-switch candidates below are a **heuristic raw byte-pattern scan** for `LDA #imm` followed by `STA $C000-$FFFF`; they can contain false positives and miss indirect ways of writing the mapper register (e.g. indexed stores or values computed in registers).

| PRG bank | Candidate sequences | Immediate values (derived bank = bits 0-3) |
|---|---|---|
| 0 | 4 | $01→bank 1, $3F→bank 15, $85→bank 5, $A9→bank 9 |
| 10 | 1 | $04→bank 4 |
| 11 | 2 | $0E→bank 14 |
| 12 | 2 | $00→bank 0, $0F→bank 15 |
| 13 | 1 | $14→bank 4 |
| 14 | 3 | $1F→bank 15, $8C→bank 12 |
| 15 | 83 | $00→bank 0, $01→bank 1, $02→bank 2, $03→bank 3, $04→bank 4, $07→bank 7, $08→bank 8, $09→bank 9, $0A→bank 10, $0B→bank 11, $0C→bank 12, $0D→bank 13, $0E→bank 14, $12→bank 2, $13→bank 3, $1E→bank 14, $20→bank 0, $50→bank 0, $90→bank 0 |

Full list: [disassembly/bank_switch_candidates.md](disassembly/bank_switch_candidates.md).

### Fixed-bank recursive-descent disassembly

| Metric | Value |
|---|---|
| Fixed bank | PRG bank 15 (0x3C000 PRG / 0x03C010 file), CPU $C000-$FFFF |
| Decoded instructions | 1381 |
| Decoded code bytes | 2830 (17.27% of 16 KiB fixed bank) |
| Candidate routine entries | 61 |
| JSR call sites | 71 |
| Hardware-register reference sites | 55 |
| Indirect jumps (`JMP (abs)`) | 2 |
| Unreached bytes in fixed bank | 13554 |
| Illegal opcode decode stops | 0 |
| Overlapping decode targets | 0 |

Recursive descent follows RESET, NMI, IRQ/BRK, JSR targets, absolute JMP targets, conditional branch targets and fall-through paths; it stops at RTS/RTI/BRK/JMP, illegal opcodes, and when control enters the switchable $8000-$BFFF window. Code reached only indirectly (jump tables, RTS-trick dispatch, bank-switched calls) remains undecoded and is reported as unreached bytes — it is **not** declared data.

Artifacts: [disassembly/fixed_bank_recursive.asm](disassembly/fixed_bank_recursive.asm), [disassembly/code_analysis.json](disassembly/code_analysis.json).

### Candidate routine entry points (no semantic names assigned)

| Entry | Kind | Call sites / source | First instruction |
|---|---|---|---|
| $C007 | hardware vector entry | vector | JMP $D427 |
| $EE20 | hardware vector entry | vector | SEI |
| $FFF9 | hardware vector entry | vector | RTI |
| $C19F | JSR target | $EF46 | LDA #$01 |
| $C1E3 | JSR target | $EED9, $EF43 | LDA #$83 |
| $C88D | JSR target | $CAFE, $CA0A | LDA $52 |
| $C937 | JSR target | $C90E | LDY $37 |
| $C9C4 | JSR target | $EF76 | LDA #$00 |
| $CB5A | JSR target | $CA76 | LDA $59 |
| $CFC6 | JSR target | $EFEA | BIT $2002 |
| $D336 | JSR target | $C1BC | LDA #$00 |
| $D356 | JSR target | $D34A | INC $94 |
| $D3BD | JSR target | $EEC9, $EF14 | LDA #$00 |
| $D3F4 | JSR target | $D33A | CLC |
| $D413 | JSR target | $EF3A | LDX #$08 |
| $D519 | JSR target | $C96A, $DE2D | TAX |
| $D98B | JSR target | $C1B2, $C1B9, $C1C8 | STX $1E |
| $D98F | JSR target | $DA20 | LDY #$00 |
| $DA5A | JSR target | $F3B0, $F3B7 | STX $D9 |
| $DA92 | JSR target | $D450 | LDY $14 |
| $DD39 | JSR target | $EED6, $C1AB | LDX #$00 |
| $DD49 | JSR target | $D4CA | LDX #$48 |
| $DD4B | JSR target | $DD3B | STX $15 |
| $DE1C | JSR target | $EF5A, $C1ED, $C1F2, $C1F7 | STA $32 |
| $DEBF | JSR target | $DE45 | PHA |
| $EE5C | JSR target | $EE39, $EE3F | LDX $70 |
| $EFF0 | JSR target | $D508, $EEDE, $EF23 | STA $0300 |
| $F209 | JSR target | $D49A | LDA $8F |
| $F374 | JSR target | $D4CD | LDA $9A |
| $F3AC | JSR target | $FF91 | LDX #$05 |

(31 further candidate entries are recorded in `disassembly/code_analysis.json`.)

### Hardware register references

| Register | Description | Access | Count |
|---|---|---|---|
| APU_$4011 | APU channel register (pulse/triangle/noise/DMC) | write | 1 |
| APU_STATUS | APU status / channel enable | write | 1 |
| JOY1 | Controller 1 port (also used for controller strobe) | read | 1 |
| JOY1 | Controller 1 port (also used for controller strobe) | write | 2 |
| OAMADDR | OAM address | write | 2 |
| OAMDMA | Sprite OAM DMA (writes $0200-$02FF page to PPU OAM) | write | 2 |
| PPUADDR | PPU address | write | 20 |
| PPUCTRL | PPU control register | write | 5 |
| PPUDATA | PPU data | read | 2 |
| PPUDATA | PPU data | write | 9 |
| PPUMASK | PPU rendering mask | write | 5 |
| PPUSCROLL | PPU scroll | write | 2 |
| PPUSTATUS | PPU status / vblank flag / sprite-0 hit | read | 3 |

Full per-instruction reference list: [disassembly/hardware_register_references.md](disassembly/hardware_register_references.md).

Decoded code contains 30 store instruction(s) targeting addresses in $8000-$FFFF (candidate mapper register writes or writes into the fixed-bank address range). These come from recursive-descent decoding rather than the raw byte-pattern heuristic above:

| Instruction address | Instruction | Target address |
|---|---|---|
| $C90B | `STA $C00C` | $C00C |
| $CFE1 | `STA $C012` | $C012 |
| $D4F3 | `STA $C012` | $C012 |
| $D510 | `STA $C00A,X` | $C00A |
| $D51A | `STA $C00A,X` | $C00A |
| $EE36 | `STA $FFF0` | $FFF0 |
| $EE3C | `STA $FFF1` | $FFF1 |
| $EE56 | `STA $FFF0` | $FFF0 |
| $EE6B | `STA $C00A` | $C00A |
| $EE70 | `STA $C015` | $C015 |
| $EE78 | `STA $C016` | $C016 |
| $EE80 | `STA $C00A` | $C00A |
| $EEB5 | `STA $C013` | $C013 |
| $EEBD | `STA $C00A` | $C00A |
| $EEE7 | `STA $C016` | $C016 |
| $EEF0 | `STA $C00A` | $C00A |
| $EEF8 | `STA $C015` | $C015 |
| $EF0B | `STA $C00A` | $C00A |
| $EF28 | `STA $C012` | $C012 |
| $EF30 | `STA $C00A` | $C00A |
| $EF94 | `STA $C017` | $C017 |
| $EF9C | `STA $C00A` | $C00A |
| $EFA4 | `STA $C00B` | $C00B |
| $EFAC | `STA $C00A` | $C00A |
| $F48E | `STA $C00B` | $C00B |

(5 further decoded stores are listed in `disassembly/code_analysis.json`.)

### Jump tables and indirect jumps

| Instruction at | Instruction | Pointer address | Pointer location | Static pointer value |
|---|---|---|---|---|
| $EFB5 | EFB5: 6C C3 00 JMP ($00C3) | $00C3 | CPU RAM / zero page (runtime-dependent pointer) | — |
| $F4AC | F4AC: 6C 1C 00 JMP ($001C) | $001C | CPU RAM / zero page (runtime-dependent pointer) | — |

### Bank entry previews (heuristic)

Every switchable bank starts with a byte equal to its bank index in this ROM (see bank map). The table shows the first decoded instructions after that byte; this is a linear preview, not a control-flow proof.

| Bank | Role | Preview start offset | First instructions |
|---|---|---|---|
| 0 | switchable | 0x0001 | 8001: A9 00    LDA #$00 ;  8003: 85 93    STA $93 ;  8005: A9 A0    LDA #$A0 ;  8007: 85 9C    STA $9C |
| 1 | switchable | 0x0001 | 8001: 00       BRK |
| 2 | switchable | 0x0001 | $8001: .byte $5F  ; stops: illegal opcode |
| 3 | switchable | 0x0001 | 8001: 0D 10 0D ORA $0D10 ; $8004: .byte $0F  ; stops: illegal opcode |
| 4 | switchable | 0x0001 | 8001: 30 30    BMI $8033 ;  8003: 30 30    BMI $8035 ;  8005: 30 30    BMI $8037 ;  8007: 30 30    BMI $8039 |
| 5 | switchable | 0x0001 | 8001: 01 02    ORA ($02,X) ; $8003: .byte $02  ; stops: illegal opcode |
| 6 | switchable | 0x0001 | $8001: .byte $0F  ; stops: illegal opcode |
| 7 | switchable | 0x0001 | $8001: .byte $0F  ; stops: illegal opcode |
| 8 | switchable | 0x0001 | 8001: 2C 02 20 BIT $2002 ;  8004: 50 FB    BVC $8001 ;  8006: 86 5D    STX $5D ;  8008: A2 02    LDX #$02 |
| 9 | switchable | 0x0001 | 8001: 20 BD D3 JSR $D3BD ;  8004: A5 07    LDA $07 ;  8006: 29 FE    AND #$FE ;  8008: 85 07    STA $07 |
| 10 | switchable | 0x0001 | 8001: 20 BD D3 JSR $D3BD ;  8004: 20 39 DD JSR $DD39 ;  8007: A5 07    LDA $07 ;  8009: 29 FE    AND #$FE |
| 11 | switchable | 0x0001 | 8001: 8D 3F 05 STA $053F ;  8004: 20 BD D3 JSR $D3BD ;  8007: 20 39 DD JSR $DD39 ;  800A: A5 07    LDA $07 |
| 12 | switchable | 0x0001 | 8001: 85 88    STA $88 ;  8003: 20 BD D3 JSR $D3BD ;  8006: A2 00    LDX #$00 ;  8008: 86 95    STX $95 |
| 13 | switchable | 0x0001 | 8001: A4 00    LDY $00 ; $8003: .byte $FC  ; stops: illegal opcode |
| 14 | switchable | 0x0001 | 8001: 20 BD D3 JSR $D3BD ;  8004: 20 39 DD JSR $DD39 ;  8007: A9 10    LDA #$10 ;  8009: 85 A2    STA $A2 |
| 15 | fixed | 0x0000 | C000: 00       BRK |

Full previews: [disassembly/per_bank_entry_preview.md](disassembly/per_bank_entry_preview.md).

### Largest unreached regions in the fixed bank (candidate data or indirectly reached code)

| Start | End | Size (bytes) |
|---|---|---|
| $DF1E | $EE1F | 3842 |
| $C1FF | $C88C | 1678 |
| $D51E | $D98A | 1133 |
| $CB79 | $CFC5 | 1101 |
| $F599 | $F98C | 1012 |
| $CFF5 | $D335 | 833 |
| $FCCA | $FF71 | 680 |
| $F9AE | $FC10 | 611 |
| $DAF4 | $DD38 | 581 |
| $F004 | $F208 | 517 |
| $F229 | $F373 | 331 |
| $C0AF | $C19E | 240 |

### Printable ASCII string candidates in PRG-ROM

Raw scan found 2000 runs of 5+ printable ASCII bytes; **427** pass a phrase-likeness heuristic (mostly letters/spaces, word-like tokens). The remaining runs are usually data tables or code bytes that happen to fall in the printable range. Phrase-like candidates sorted by bank and offset:

| File offset | Bank | Bank offset | CPU address (if fixed bank) | Length | Text |
|---|---|---|---|---|---|
| 0x004079 | 1 | 0x0069 | — | 15 | `A TASTY LOOKING` |
| 0x004089 | 1 | 0x0079 | — | 14 | `COOKED CHICKEN` |
| 0x00409A | 1 | 0x008A | — | 17 | `A LARGE GOLD COIN` |
| 0x0040AE | 1 | 0x009E | — | 7 | `NOTHING` |
| 0x0040B8 | 1 | 0x00A8 | — | 16 | `A LONG LENGTH OF` |
| 0x0040C9 | 1 | 0x00B9 | — | 10 | `TOUGH ROPE` |
| 0x0040E8 | 1 | 0x00D8 | — | 9 | `SHARP AXE` |
| 0x0040F4 | 1 | 0x00E4 | — | 15 | `dORA'S DOOR KEY` |
| 0x004106 | 1 | 0x00F6 | — | 16 | `dIZZY'S DOOR KEY` |
| 0x004119 | 1 | 0x0109 | — | 17 | `dENZIL'S DOOR KEY` |
| 0x00412D | 1 | 0x011D | — | 16 | `dAISY'S DOOR KEY` |
| 0x004140 | 1 | 0x0130 | — | 15 | `dOZY'S DOOR KEY` |
| 0x004152 | 1 | 0x0142 | — | 16 | `dYLAN'S DOOR KEY` |
| 0x004165 | 1 | 0x0155 | — | 13 | `GRAND dIZZY'S` |
| 0x004173 | 1 | 0x0163 | — | 8 | `DOOR KEY` |
| 0x00417E | 1 | 0x016E | — | 18 | `A PAIR OF FLIPPERS` |
| 0x004191 | 1 | 0x0181 | — | 15 | `FOR SWwIMmMmING` |
| 0x0041A3 | 1 | 0x0193 | — | 15 | `SOMmE STICKS OF` |
| 0x0041B3 | 1 | 0x01A3 | — | 9 | `DYNAMmITE` |
| 0x0041BF | 1 | 0x01AF | — | 17 | `A ONE TON WwEIGHT` |
| 0x0041D3 | 1 | 0x01C3 | — | 16 | `AN AQUA LUNG FOR` |
| 0x0041E4 | 1 | 0x01D4 | — | 12 | `UNDER WwATER` |
| 0x0041F3 | 1 | 0x01E3 | — | 17 | `A CROSSBOWw WwITH` |
| 0x004205 | 1 | 0x01F5 | — | 13 | `LOTS OF BOLTS` |
| 0x004215 | 1 | 0x0205 | — | 14 | `A SOLID MmETAL` |
| 0x004224 | 1 | 0x0214 | — | 7 | `WwRENCH` |
| 0x00422E | 1 | 0x021E | — | 16 | `A FULL BOTTLE OF` |
| 0x00423F | 1 | 0x022F | — | 9 | `MmEDICINE` |
| 0x00424B | 1 | 0x023B | — | 19 | `AN EMmPTY MmEDICINE` |
| 0x00425F | 1 | 0x024F | — | 6 | `BOTTLE` |
| 0x004268 | 1 | 0x0258 | — | 9 | `A RED AND` |
| 0x004272 | 1 | 0x0262 | — | 17 | `WwHITE MmUSHROOMm` |
| 0x004286 | 1 | 0x0276 | — | 15 | `A MmAGICAL STAR` |
| 0x00429E | 1 | 0x028E | — | 11 | `THE KEY FOR` |
| 0x0042AA | 1 | 0x029A | — | 16 | `dYLAN'S ELEVATOR` |
| 0x0042BD | 1 | 0x02AD | — | 11 | `THE KEY FOR` |
| 0x0042C9 | 1 | 0x02B9 | — | 17 | `dENZIL'S ELEVATOR` |
| 0x0042DD | 1 | 0x02CD | — | 17 | `THE KEY FOR GRAND` |
| 0x0042EF | 1 | 0x02DF | — | 16 | `dIZZY'S ELEVATOR` |
| 0x004302 | 1 | 0x02F2 | — | 15 | `THE KEY FOR THE` |

(387 further phrase-like candidates are recorded in `disassembly/code_analysis.json`.)

These strings are stored in PRG banks (not in CHR-ROM, which is absent). Some characters appear in mixed case (e.g. `d`, `Ww`, `Mm`), which indicates a custom font/tile mapping rather than plain ASCII rendering; the raw byte text is reported as found.

### Static bank-state propagation and cross-bank call resolution (Phase 2)

Bank-switch recognition analysed decoded fixed-bank code (mapper 71: bank value = stored register value masked `0x0F`, no bus conflicts; stores to `$C000-$FFFF`; `$E000-$FFFF` flagged as CIC region). Total cross-bank/indirect sites: **21** — CONFIRMED 14, INFERRED 0, AMBIGUOUS 1, UNRESOLVED 6 ([cross_bank_resolution.json](cross_bank_resolution.json)).

Status semantics: **CONFIRMED** = direct decoded write proves a unique bank on all reaching paths with no unverified assumption; **INFERRED** = derived using a documented modelling assumption; **AMBIGUOUS** = multiple candidate banks; **UNRESOLVED** = unknown/indirect target, no speculative target assigned.

| ID | Caller | Instruction | Resolved target / candidates | Status | Bank evidence |
|---|---|---|---|---|---|
| S001_CFE8 | bank 15 $CFE8 | JSR $80E7 | bank 8 @ 0x80E7 | CONFIRMED | STA $C012 ($C012 <- $08) |
| S002_CFEE | bank 15 $CFEE | JSR $90F9 | bank 8 @ 0x90F9 | CONFIRMED | STA $C012 ($C012 <- $08) |
| S003_D50B | bank 15 $D50B | JSR $93A2 | bank 8 @ 0x93A2 | CONFIRMED | STA $C012 ($C012 <- $08) |
| S004_EE73 | bank 15 $EE73 | JSR $BBB6 | bank 11 @ 0xBBB6 | CONFIRMED | STA $C015 ($C015 <- $0B) |
| S005_EE7B | bank 15 $EE7B | JSR $B500 | bank 12 @ 0xB500 | CONFIRMED | STA $C016 ($C016 <- $0C) |
| S006_EEB8 | bank 15 $EEB8 | JSR $BA89 | bank 9 @ 0xBA89 | CONFIRMED | STA $C013 ($C013 <- $09) |
| S007_EEEA | bank 15 $EEEA | JSR $9EDB | bank 12 @ 0x9EDB | CONFIRMED | STA $C016 ($C016 <- $0C) |
| S008_EF01 | bank 15 $EF01 | JSR $A127 | bank 11 @ 0xA127 | CONFIRMED | STA $C015 ($C015 <- $0B) |
| S009_EF2B | bank 15 $EF2B | JSR $92AA | bank 8 @ 0x92AA | CONFIRMED | STA $C012 ($C012 <- $08) |
| S010_EF3D | bank 15 $EF3D | JSR $8001 | bank 0 @ 0x8001 | CONFIRMED | STA $C00A ($C00A <- $00) |
| S011_EF40 | bank 15 $EF40 | JSR $882D | — | UNRESOLVED | bank state unknown (TOP) at call site: callee $8001 outside analysed context may modify bank register |
| S012_EF4B | bank 15 $EF4B | JSR $8444 | — | UNRESOLVED | bank state unknown (TOP) at call site: callee $8001 outside analysed context may modify bank register; callee $882D outside analysed context may modify bank register; callee $C1E3 may modify bank register (conservativ... |
| S013_EF70 | bank 15 $EF70 | JSR $8A63 | — | UNRESOLVED | bank state unknown (TOP) at call site: callee $8001 outside analysed context may modify bank register; callee $8444 outside analysed context may modify bank register; callee $882D outside analysed context may modify b... |
| S014_EF7C | bank 15 $EF7C | JSR $8130 | — | UNRESOLVED | bank state unknown (TOP) at call site: callee $8001 outside analysed context may modify bank register; callee $8444 outside analysed context may modify bank register; callee $882D outside analysed context may modify b... |
| S015_EF97 | bank 15 $EF97 | JSR $B31F | bank 13 @ 0xB31F | CONFIRMED | STA $C017 ($C017 <- $0D) |
| S016_EF9F | bank 15 $EF9F | JSR $865F | candidates: bank 0 @ 0x865F | AMBIGUOUS | multiple candidate banks reach this site: [0] |
| S017_EFA7 | bank 15 $EFA7 | JSR $8650 | bank 1 @ 0x8650 | CONFIRMED | STA $C00B ($C00B <- $01) |
| S018_EFAF | bank 15 $EFAF | JSR $874F | bank 0 @ 0x874F | CONFIRMED | STA $C00A ($C00A <- $00) |
| S019_EFB5 | bank 15 $EFB5 | JMP ($00C3) | — | UNRESOLVED | indirect jump target unresolved (CPU RAM / zero page pointer (runtime-dependent) at $00C3) |
| S020_F4AC | bank 15 $F4AC | JMP ($001C) | — | UNRESOLVED | indirect jump target unresolved (CPU RAM / zero page pointer (runtime-dependent) at $001C) |
| S021_FC23 | bank 15 $FC23 | JSR $B8ED | bank 3 @ 0xB8ED | CONFIRMED | STA $C00D ($C00D <- $03) |

Resolver limitations/notes:

- Static bank-state propagation only; runtime trace corroboration is a separate artifact (cross_bank_runtime_evidence.json).
- Indirect stores such as STA (zp),Y are not modelled as bank-register writes in Phase 2 v1.
- Callee bank effects are summarised conservatively: JSR into the $8000-$BFFF window leaves caller bank state unknown unless a decoded callee map with a preserving summary is supplied.
- Mapper 71 bank value is taken from the stored register value (A/X/Y) masked with 0x0F; the write address index does not select the bank (no bus conflicts).
- Stores to $E000-$FFFF are flagged cic_region; writes to $8000-$BFFF are not bank-changing for the mapper 71 submapper 0 profile.

## 6. Ghidra and Ghidra MCP Experiment

### 6.1 Ghidra installation and bank-aware overlay analysis

| Item | Value |
|---|---|
| Ghidra version / install dir | 12.1.4 / `C:\Leonov\ghidra_12.1.4_PUBLIC` |
| Processor language | `6502:LE:16:default` (standard 6502; no 2A03 definition) |
| Mode | bank_aware (Phase 2 overlay driver `NesBankOverlayAnalysis.java`) |
| Status | ok |
| Project | `ghidra/projects` / `ROMInspectorBankAware_6bc07e1f` |
| Duration / return code | 34.29 s / 0 |

Command executed:

```powershell
C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat C:\Leonov\rom-inspector\output\analysis-run-v2\ghidra\projects ROMInspectorBankAware_6bc07e1f -import C:\Leonov\rom-inspector\output\analysis-run-v2\ghidra\extracted\fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin -processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 -loader-blockName PRG_32K -scriptPath C:\Leonov\rom-inspector\src\rom_inspector\ghidra_scripts -postScript NesBankOverlayAnalysis.java C:\Leonov\rom-inspector\output\analysis-run-v2\ghidra\extracted\fantastic_adventures_of_dizzy_the_usa_al.prg C:\Leonov\rom-inspector\output\analysis-run-v2\ghidra\extracted\cross_bank_resolution_sites.tsv C:\Leonov\rom-inspector\output\analysis-run-v2\ghidra\export -analysisTimeoutPerFile 600 -overwrite -log C:\Leonov\rom-inspector\output\analysis-run-v2\logs\ghidra_bank_headless.log
```

### 6.2 Overlay representation (mapper 71, 16 KiB banks)

- Overlay blocks requested/active: **15** (`bank00`–`bank14`) at `$8000-$BFFF`, created via `Memory.createInitializedBlock(name, RAM:$8000, bytes, 0x4000, monitor, true)` (Phase 1.5 verified pattern).
- Overlay blocks created this run: 15; default physical space: `RAM`.
- Address parsing checks (single-colon input accepted): `bank11:bbb6` → `bank11::bbb6`; `bank08:92b2` → `bank08::92b2`; `bank11:8000` → `bank11::8000`
- Ghidra auto-analysis does **not** populate overlay blocks (Phase 1.5 measured 0 instructions / 0 functions); the driver explicitly runs `DisassembleCommand`, `CreateFunctionCmd` and `addMemoryReference`.

### 6.3 Bank-aware driver results

| Metric | Value |
|---|---|
| Resolved/inferred sites processed | 14 |
| Sites skipped (AMBIGUOUS/UNRESOLVED preserved, no speculative target) | 7 |
| Targets explicitly disassembled | 14 |
| Overlay functions created | 14 |
| Explicit cross-bank references added | 14 |
| Overlay functions total | 14 |

| Site | Caller | Instr | Transfer | Status | Overlay function | Body size | References from caller (after) |
|---|---|---|---|---|---|---|---|
| S001_CFE8 | $CFE8 | $CFE8 | JSR $80E7 | CONFIRMED | bank08_FUN_80e7 | 431 | RAM:80e7[DEFAULT], bank08:bank08::80e7[USER_DEFINED] |
| S002_CFEE | $CFEE | $CFEE | JSR $90F9 | CONFIRMED | bank08_FUN_90f9 | 433 | RAM:90f9[DEFAULT], bank08:bank08::90f9[USER_DEFINED] |
| S003_D50B | $D50B | $D50B | JSR $93A2 | CONFIRMED | bank08_FUN_93a2 | 1366 | RAM:93a2[DEFAULT], bank08:bank08::93a2[USER_DEFINED] |
| S004_EE73 | $EE73 | $EE73 | JSR $BBB6 | CONFIRMED | bank11_FUN_bbb6 | 206 | RAM:bbb6[DEFAULT], bank11:bank11::bbb6[USER_DEFINED] |
| S005_EE7B | $EE7B | $EE7B | JSR $B500 | CONFIRMED | bank12_FUN_b500 | 378 | RAM:b500[DEFAULT], bank12:bank12::b500[USER_DEFINED] |
| S006_EEB8 | $EEB8 | $EEB8 | JSR $BA89 | CONFIRMED | bank09_FUN_ba89 | 101 | RAM:ba89[DEFAULT], bank09:bank09::ba89[USER_DEFINED] |
| S007_EEEA | $EEEA | $EEEA | JSR $9EDB | CONFIRMED | bank12_FUN_9edb | 667 | RAM:9edb[DEFAULT], bank12:bank12::9edb[USER_DEFINED] |
| S008_EF01 | $EF01 | $EF01 | JSR $A127 | CONFIRMED | bank11_FUN_a127 | 21 | RAM:a127[DEFAULT], bank11:bank11::a127[USER_DEFINED] |
| S009_EF2B | $EF2B | $EF2B | JSR $92AA | CONFIRMED | bank08_FUN_92aa | 248 | RAM:92aa[DEFAULT], bank08:bank08::92aa[USER_DEFINED] |
| S010_EF3D | $EF3D | $EF3D | JSR $8001 | CONFIRMED | bank00_FUN_8001 | 303 | RAM:8001[DEFAULT], bank00:bank00::8001[USER_DEFINED] |
| S015_EF97 | $EF97 | $EF97 | JSR $B31F | CONFIRMED | bank13_FUN_b31f | 174 | RAM:b31f[DEFAULT], bank13:bank13::b31f[USER_DEFINED] |
| S017_EFA7 | $EFA7 | $EFA7 | JSR $8650 | CONFIRMED | bank01_FUN_8650 | 53 | RAM:8650[DEFAULT], bank01:bank01::8650[USER_DEFINED] |
| S018_EFAF | $EFAF | $EFAF | JSR $874F | CONFIRMED | bank00_FUN_874f | 51 | RAM:874f[DEFAULT], bank00:bank00::874f[USER_DEFINED] |
| S021_FC23 | $FC23 | $FC23 | JSR $B8ED | CONFIRMED | bank03_FUN_b8ed | 325 | RAM:b8ed[DEFAULT], bank03:bank03::b8ed[USER_DEFINED] |

Overlay functions (explicitly created by the driver):

| Function (auto) | Ghidra entry | Body size | Canonical five-field address | Decompiled |
|---|---|---|---|---|
| bank00_FUN_8001 | bank00::8001 | 303 | bank 0, CPU 0x8001, off 0x0001, PRG 0x00001, file 0x000011 | True |
| bank00_FUN_874f | bank00::874f | 51 | bank 0, CPU 0x874F, off 0x074F, PRG 0x0074F, file 0x00075F | True |
| bank01_FUN_8650 | bank01::8650 | 53 | bank 1, CPU 0x8650, off 0x0650, PRG 0x04650, file 0x004660 | True |
| bank03_FUN_b8ed | bank03::b8ed | 325 | bank 3, CPU 0xB8ED, off 0x38ED, PRG 0x0F8ED, file 0x00F8FD | True |
| bank08_FUN_80e7 | bank08::80e7 | 431 | bank 8, CPU 0x80E7, off 0x00E7, PRG 0x200E7, file 0x0200F7 | True |
| bank08_FUN_90f9 | bank08::90f9 | 433 | bank 8, CPU 0x90F9, off 0x10F9, PRG 0x210F9, file 0x021109 | True |
| bank08_FUN_92aa | bank08::92aa | 248 | bank 8, CPU 0x92AA, off 0x12AA, PRG 0x212AA, file 0x0212BA | True |
| bank08_FUN_93a2 | bank08::93a2 | 1366 | bank 8, CPU 0x93A2, off 0x13A2, PRG 0x213A2, file 0x0213B2 | True |
| bank09_FUN_ba89 | bank09::ba89 | 101 | bank 9, CPU 0xBA89, off 0x3A89, PRG 0x27A89, file 0x027A99 | True |
| bank11_FUN_a127 | bank11::a127 | 21 | bank 11, CPU 0xA127, off 0x2127, PRG 0x2E127, file 0x02E137 | True |
| bank11_FUN_bbb6 | bank11::bbb6 | 206 | bank 11, CPU 0xBBB6, off 0x3BB6, PRG 0x2FBB6, file 0x02FBC6 | True |
| bank12_FUN_9edb | bank12::9edb | 667 | bank 12, CPU 0x9EDB, off 0x1EDB, PRG 0x31EDB, file 0x031EEB | True |
| bank12_FUN_b500 | bank12::b500 | 378 | bank 12, CPU 0xB500, off 0x3500, PRG 0x33500, file 0x033510 | True |
| bank13_FUN_b31f | bank13::b31f | 174 | bank 13, CPU 0xB31F, off 0x331F, PRG 0x3731F, file 0x03732F | True |

### 6.4 Default physical references vs explicit overlay references

The flat image keeps its physical `PRG_32K` block (`$8000-$BFFF` = bank-0 snapshot). The driver preserves the default physical reference and adds an explicit `USER_DEFINED` overlay reference at the same call site; both coexist in Ghidra's reference manager and call graph. This matches the Phase 1.5 behaviour: explicit references add a call-graph edge but the decompiler may continue to render the default physical call target.

For `S004_EE73` (`$EE73 JSR $BBB6`, status CONFIRMED):

| Target space | Target address | Type | Source | Target function |
|---|---|---|---|---|
| RAM | bbb6 | UNCONDITIONAL_CALL | DEFAULT | FUN_bbb6 |
| bank11 | bank11::bbb6 | UNCONDITIONAL_CALL | USER_DEFINED | bank11_FUN_bbb6 |

| Caller function | Entry | Callees before | Callees after | Overlay callees added | Decompile before | Decompile after |
|---|---|---|---|---|---|---|
| FUN_cfc6 | cfc6 | 2 | 4 | bank08_FUN_90f9, bank08_FUN_80e7 | True | True |
| FUN_d427 | d427 | 9 | 10 | bank08_FUN_93a2 | True | True |
| FUN_ee69 | ee69 | 28 | 38 | bank12_FUN_b500, bank09_FUN_ba89, bank12_FUN_9edb, bank08_FUN_92aa, bank13_FUN_b31f, bank01_FUN_8650, bank11_FUN_bbb6, bank00_FUN_874f, bank11_FUN_a127, bank00_FUN_8001 | True | True |
| FUN_fc11 | fc11 | 2 | 3 | bank03_FUN_b8ed | True | True |

**Decompiler limitation [measured]:** `decompile_FUN_ee69_before.c` and `decompile_FUN_ee69_after.c` are textually identical; `FUN_bbb6(` appears in after: **True**; `bank11_FUN_bbb6` appears in after: **False**. The decompiler does not adopt the explicit cross-bank target automatically.

Bank-aware Ghidra artifacts: [overlays](ghidra/export/ghidra_bank_overlays.json), [sites](ghidra/export/ghidra_bank_sites.json), [functions](ghidra/export/ghidra_bank_functions.json), [summary](ghidra/export/ghidra_bank_summary.json) (+ 22 decompilation files).

<a id="ghidra-mcp-bank-aware-verification"></a>
### 6.5 Ghidra MCP verification (existing bridge, no config changes)

Status: **verified_with_notes**.

- Backend: Existing GhidraMCP extension HeadlessBackend served read-only on 127.0.0.1:8080 by src/rom_inspector/ghidra_scripts/StartGhidraMcpBackend.java via analyzeHeadless.bat -process <program> -noanalysis -readOnly; no Ghidra/MCP configuration changed
- `get_program_info`: name `fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin`, language `6502:LE:16:default`, function_count 278, memory_size 279040, max_address `bank14::bfff`

| Check | MCP operation | Result | Evidence |
|---|---|---|---|
| Overlay address spaces present | `list_segments` | pass | 18 blocks: ZERO_PAGE, STACK, PRG_32K (8000-ffff rwx) plus 15 overlay blocks bank00..bank14 (each bankNN::8000-bankNN::bfff, 16384 bytes, r--) |
| Overlay memory read bank 11 $BBB6 | `read_memory("bank11:bbb6", 32)` | pass | hex starts a2 20 bd 98 bc 95 00 e8 d0 f8 8e 00 20 8e 01 20 ...; LDX #$20 / LDA $BC98,X matches bank-relative offset 0x3BB6 (PRG 0x2FBB6, file 0x02FBC6) and runtime opcode bytes A220 |
| Overlay function bank 11 $BBB6 | `get_function_by_address("bank11:bbb6")` | pass_with_note | name bank11_FUN_bbb6, address bank11::bbb6, body bank11::bbb6-bank11::bbf8 (67 bytes in MCP view; driver export recorded bank11::bbb6-bank11::bddc / 206 bytes). Function exists in overlay space with the driver-assigned name. |
| Overlay decompilation bank 11 $BBB6 | `decompile_function_by_address("bank11:bbb6")` | pass | C pseudocode returned for bank11_FUN_bbb6 (truncated=false), with bank-local references such as FUN_bank11__bc96, FUN_bank11__bca3, FUN_bank11__bd52 |
| Overlay memory read bank 12 $B500 | `read_memory("bank12:b500", 16)` | pass | hex a2 00 8e 00 20 8e 01 20 a0 97 ad fe 07 29 3f c9 (LDX #$00; STX $2000; STX $2001; LDY #$97; LDA $07FE; AND #$3F; CMP #$04) |
| Overlay function bank 12 $B500 | `get_function_by_address("bank12:b500")` | pass | name bank12_FUN_b500, body bank12::b500-bank12::b679, 378 bytes (matches driver export body_size 378) |
| Overlay memory read bank 8 $92B2 | `read_memory("bank08:92b2", 16)` | pass | hex ae 02 20 10 fb a9 01 20 45 fa a9 07 20 1c de a9; LDX $2002; BPL -5 matches runtime opcode bytes AE0220 and 10FB |
| Overlay function bank 8 $92AA | `get_function_by_address("bank08:92aa")` | pass | name bank08_FUN_92aa, body bank08::92aa-bank08::93a1, 248 bytes |
| Cross-bank reference at fixed-bank call site $EE73 | `get_xrefs_from("ee73")` | pass | two UNCONDITIONAL_CALL references: to bbb6 (FUN_bbb6, default physical) and to bank11::bbb6 (bank11_FUN_bbb6, explicit overlay); matches driver export refs_from_caller_after |
| References to overlay target bank11::bbb6 | `get_xrefs_to("bank11:bbb6")` | pass | from ee73: UNCONDITIONAL_CALL to bbb6 (FUN_bbb6) and to bank11::bbb6 (bank11_FUN_bbb6) |
| Cross-bank reference at fixed-bank call site $EE7B | `get_xrefs_from("ee7b")` | pass | two UNCONDITIONAL_CALL references: to b500 (FUN_b500, default physical) and to bank12::b500 (bank12_FUN_b500, explicit overlay) |
| References to bank12:b500 | `get_xrefs_to("bank12:b500")` | partial_observation | returned one reference from ee7b (default target); the explicit overlay reference bank12::b500 is returned by get_xrefs_from("ee7b") and appears in get_function_calls("ee69"). Recorded as an MCP response-view difference, not a missing reference in the project. |
| Call graph of caller FUN_ee69 | `get_function_calls("ee69", direction=callees, limit=100)` | pass | 41 callee entries (default + explicit overlay refs), including overlay targets bank11::bbb6, bank12::b500, bank08::92aa, bank08::93a2, bank09::ba89, bank13::b31f, bank01::8650, bank00::8001, bank00::874f, bank12::9edb, bank11::a127 |
| Overlay function inventory in bank11 | `list_functions(filter="bank11", limit=100)` | note | 48 functions in bank11 overlay: driver-named bank11_FUN_a127, bank11_FUN_bbb6 plus 46 Ghidra default-named FUN_bank11__* functions; driver export records the 14 explicitly created overlay functions. The saved project contains additional auto-named functions in overlay spaces. |

- Backend stopped: Stop file ghidra/mcp_backend.stop was written; script printed GHIDRA_MCP_BACKEND_STOPPING, then the Java process (PID 32720) was terminated with Stop-Process and TCP port 8080 confirmed closed. No pre-existing process or configuration was modified.

Captured MCP responses: [ghidra/mcp/mcp_verification.md](ghidra/mcp/mcp_verification.md).

## 7. Dynamic Analysis

### Emulator and launch

| Item | Value |
|---|---|
| Emulator | FCEUX 2.8.1 |
| Version basis | tools/fceux/.source.json release manifest |
| Executable | `C:\Leonov\rom-inspector\tools\fceux\fceux64.exe` |
| Install scope | portable, project-local (no installer, no system changes) |
| Release archive SHA-256 | 415a49384af2c1be9039f95418acd55313d4293ca4938889765913ad3c52262c |
| Detection source | project-local portable install (tools/fceux/fceux64.exe) |
| Status | ok |
| ROM recognised / loaded | yes — 1200 frames emulated |
| Duration | 2.98 s |
| Return code | 0 |

Command executed:

```powershell
C:\Leonov\rom-inspector\tools\fceux\fceux64.exe -lua C:\Leonov\rom-inspector\output\analysis-run-v2\traces\fceux_capture.lua "C:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
```

### Capture timeline and input injection

- Frames emulated: 1200 at `emu.speedmode("maximum")`.
- Screenshot frames: 30, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600, 660, 720, 780, 840, 900, 960, 1020, 1080, 1140, 1200.
- Full state capture frames: 240, 600, 960, 1200.
- Input windows injected with `joypad.set` (97 frame events):
  - `start` held on frames 620-623 (4 frames)
  - `start` held on frames 820-823 (4 frames)
  - `start` held on frames 920-923 (4 frames)
  - `start` held on frames 1000-1003 (4 frames)
  - `right` held on frames 1060-1140 (81 frames)

### Screenshots

| Frame | File | Size | Preview |
|---|---|---|---|
| 30 | [fceux_frame_0030.png](screenshots/fceux_frame_0030.png) | 1,420 B (1.4 KiB) | ![frame 30](screenshots/fceux_frame_0030.png) |
| 60 | [fceux_frame_0060.png](screenshots/fceux_frame_0060.png) | 2,165 B (2.1 KiB) | ![frame 60](screenshots/fceux_frame_0060.png) |
| 120 | [fceux_frame_0120.png](screenshots/fceux_frame_0120.png) | 3,606 B (3.5 KiB) | ![frame 120](screenshots/fceux_frame_0120.png) |
| 180 | [fceux_frame_0180.png](screenshots/fceux_frame_0180.png) | 3,606 B (3.5 KiB) | ![frame 180](screenshots/fceux_frame_0180.png) |
| 240 | [fceux_frame_0240.png](screenshots/fceux_frame_0240.png) | 3,606 B (3.5 KiB) | ![frame 240](screenshots/fceux_frame_0240.png) |
| 300 | [fceux_frame_0300.png](screenshots/fceux_frame_0300.png) | 1,283 B (1.3 KiB) | ![frame 300](screenshots/fceux_frame_0300.png) |
| 360 | [fceux_frame_0360.png](screenshots/fceux_frame_0360.png) | 1,876 B (1.8 KiB) | ![frame 360](screenshots/fceux_frame_0360.png) |
| 420 | [fceux_frame_0420.png](screenshots/fceux_frame_0420.png) | 1,876 B (1.8 KiB) | ![frame 420](screenshots/fceux_frame_0420.png) |
| 480 | [fceux_frame_0480.png](screenshots/fceux_frame_0480.png) | 1,876 B (1.8 KiB) | ![frame 480](screenshots/fceux_frame_0480.png) |
| 540 | [fceux_frame_0540.png](screenshots/fceux_frame_0540.png) | 1,876 B (1.8 KiB) | ![frame 540](screenshots/fceux_frame_0540.png) |
| 600 | [fceux_frame_0600.png](screenshots/fceux_frame_0600.png) | 4,469 B (4.4 KiB) | ![frame 600](screenshots/fceux_frame_0600.png) |
| 660 | [fceux_frame_0660.png](screenshots/fceux_frame_0660.png) | 1,283 B (1.3 KiB) | ![frame 660](screenshots/fceux_frame_0660.png) |
| 720 | [fceux_frame_0720.png](screenshots/fceux_frame_0720.png) | 3,362 B (3.3 KiB) | ![frame 720](screenshots/fceux_frame_0720.png) |
| 780 | [fceux_frame_0780.png](screenshots/fceux_frame_0780.png) | 4,296 B (4.2 KiB) | ![frame 780](screenshots/fceux_frame_0780.png) |
| 840 | [fceux_frame_0840.png](screenshots/fceux_frame_0840.png) | 1,283 B (1.3 KiB) | ![frame 840](screenshots/fceux_frame_0840.png) |
| 900 | [fceux_frame_0900.png](screenshots/fceux_frame_0900.png) | 5,397 B (5.3 KiB) | ![frame 900](screenshots/fceux_frame_0900.png) |
| 960 | [fceux_frame_0960.png](screenshots/fceux_frame_0960.png) | 5,382 B (5.3 KiB) | ![frame 960](screenshots/fceux_frame_0960.png) |
| 1020 | [fceux_frame_1020.png](screenshots/fceux_frame_1020.png) | 5,384 B (5.3 KiB) | ![frame 1020](screenshots/fceux_frame_1020.png) |
| 1080 | [fceux_frame_1080.png](screenshots/fceux_frame_1080.png) | 5,505 B (5.4 KiB) | ![frame 1080](screenshots/fceux_frame_1080.png) |
| 1140 | [fceux_frame_1140.png](screenshots/fceux_frame_1140.png) | 5,426 B (5.3 KiB) | ![frame 1140](screenshots/fceux_frame_1140.png) |
| 1200 | [fceux_frame_1200.png](screenshots/fceux_frame_1200.png) | 5,500 B (5.4 KiB) | ![frame 1200](screenshots/fceux_frame_1200.png) |

Screenshots are the raw emulator framebuffer captures saved by `gui.savescreenshotas` (PNG, 256×224: FCEUX crops the 8 top and 8 bottom overscan lines of the 256×240 PPU frame).

### CPU register snapshots

| Frame | PC | A | X | Y | S | P | CPU cycles |
|---|---|---|---|---|---|---|---|
| 30 | FB35 | 03 | 03 | 8A | F8 | 85 | 863635 |
| 60 | B67E | 17 | 17 | FF | FB | 27 | 1757052 |
| 120 | B67C | 53 | 53 | FF | FB | 27 | 3543881 |
| 180 | B67C | 8F | 8F | FF | FB | 27 | 5330711 |
| 240 | B67C | CB | CB | FF | FB | 27 | 7117541 |
| 300 | DF04 | FF | 10 | 00 | F8 | 26 | 8904372 |
| 360 | 9F92 | 00 | 50 | 00 | FD | 27 | 10691200 |
| 420 | 9F92 | 00 | 50 | 00 | FD | 27 | 12478031 |
| 480 | A01B | 00 | 50 | 03 | FD | 27 | 14264860 |
| 540 | A019 | 00 | 50 | 03 | FD | 27 | 16051691 |
| 600 | A073 | 00 | C8 | 03 | FD | 36 | 17838521 |
| 660 | FAFE | 01 | 00 | ED | FB | 24 | 19625351 |
| 720 | 9330 | 00 | 3E | FF | FD | 66 | 21412181 |
| 780 | 9330 | 00 | 3E | FF | FD | 66 | 23199011 |
| 840 | D9A6 | FB | 00 | 0C | F5 | A4 | 24985841 |
| 900 | EF63 | 00 | 00 | 0C | FF | 67 | 26772670 |
| 960 | EF61 | 00 | 00 | 0C | FF | 67 | 28559502 |
| 1020 | EF61 | 00 | 00 | 0C | FF | 67 | 30346331 |
| 1080 | EF63 | 00 | 00 | 0C | FF | 67 | 32133161 |
| 1140 | EF63 | 00 | 00 | 0C | FF | 67 | 33919991 |
| 1200 | EF63 | 00 | 00 | 0C | FF | 67 | 35706822 |

`pc` is the 6502 program counter sampled via `memory.getregister("pc")` after `emu.frameadvance()`; it is a point-in-time sample (typically inside the vblank wait loop), not a full trace.

### Runtime memory and PPU state captures

| Frame | Last PPUCTRL | Pattern-memory tiles | CPU RAM (2 KB) | PPU pattern memory (8 KB) | Nametables (4 KB) | Palette (32 B) |
|---|---|---|---|---|---|---|
| 240 | 81 | 511 non-blank / 158 unique | [RAM](traces/ram_frame_0240.bin) | [CHR/PPU $0000-$1FFF](traces/chr_pattern_frame_0240.bin) | [nametables](traces/nametable_frame_0240.bin) | [palette](traces/palette_frame_0240.bin) |
| 600 | 90 | 474 non-blank / 468 unique | [RAM](traces/ram_frame_0600.bin) | [CHR/PPU $0000-$1FFF](traces/chr_pattern_frame_0600.bin) | [nametables](traces/nametable_frame_0600.bin) | [palette](traces/palette_frame_0600.bin) |
| 960 | 90 | 454 non-blank / 439 unique | [RAM](traces/ram_frame_0960.bin) | [CHR/PPU $0000-$1FFF](traces/chr_pattern_frame_0960.bin) | [nametables](traces/nametable_frame_0960.bin) | [palette](traces/palette_frame_0960.bin) |
| 1200 | 90 | 454 non-blank / 439 unique | [RAM](traces/ram_frame_1200.bin) | [CHR/PPU $0000-$1FFF](traces/chr_pattern_frame_1200.bin) | [nametables](traces/nametable_frame_1200.bin) | [palette](traces/palette_frame_1200.bin) |

CHR/PPU pattern memory ($0000-$1FFF), nametables ($2000-$2FFF) and palette RAM ($3F00-$3F1F) were read with `ppu.readbyterange`; CPU RAM ($0000-$07FF) with `memory.readbyterange`. Pattern-memory uniqueness proves the game uploaded real graphics data into CHR-RAM at runtime.

**State changes between captures** (bytes differing between snapshots):

| Interval | CPU RAM bytes changed (of 2048) | Pattern memory bytes changed (of 8192) | Nametable bytes changed (of 4096) |
|---|---|---|---|
| frame 240 → 600 | 1177 | 6663 | 2456 |
| frame 600 → 960 | 984 | 5195 | 4052 |
| frame 960 → 1200 | 190 | 0 | 994 |

### Mapper register writes ($C000-$FFFF) observed at runtime

Full-run Lua counter for writes to the $C000-$FFFF window: **11581**. Detailed log is capped at **3000** entries (frames 1–897); the value-frequency table below counts **only those logged writes** (sums to the logged count, not necessarily the full-run total). Under the validated mapper 71 profile, the stored value's low nibble selects the 16 KiB PRG bank at $8000-$BFFF; there is no mirroring bit in this register for submapper 0 and mapper 71 has no bus conflicts. Logged writes cover frames 1–897.

| Value written | Count (logged writes only) | Low nibble (bank select) | Interpretation |
|---|---|---|---|
| $00 | 712 | 0 | low nibble 0 selects bank 0; upper bits ignored for bank select |
| $01 | 480 | 1 | low nibble 1 selects bank 1; upper bits ignored for bank select |
| $02 | 232 | 2 | low nibble 2 selects bank 2; upper bits ignored for bank select |
| $03 | 5 | 3 | low nibble 3 selects bank 3; upper bits ignored for bank select |
| $04 | 80 | 4 | low nibble 4 selects bank 4; upper bits ignored for bank select |
| $05 | 315 | 5 | low nibble 5 selects bank 5; upper bits ignored for bank select |
| $07 | 30 | 7 | low nibble 7 selects bank 7; upper bits ignored for bank select |
| $08 | 810 | 8 | low nibble 8 selects bank 8; upper bits ignored for bank select |
| $09 | 2 | 9 | low nibble 9 selects bank 9; upper bits ignored for bank select |
| $0B | 1 | 11 | low nibble 11 selects bank 11; upper bits ignored for bank select |
| $0C | 291 | 12 | low nibble 12 selects bank 12; upper bits ignored for bank select |
| $0D | 41 | 13 | low nibble 13 selects bank 13; upper bits ignored for bank select |
| $DF | 1 | 15 | low nibble 15 selects bank 15; upper bits ignored for bank select (boot/CIC-region write; not a bank-select table write) |

**Static/dynamic correlation of observed writes** (`pc` is sampled inside the write callback and corresponds to the next instruction address for a 3-byte `STA abs`):

| Frame | Address | Value | Sampled PC | Matching static instruction |
|---|---|---|---|---|
| 1 | $FFF0 | $04 | $EE39 | `STA $FFF0` at $EE36 |
| 1 | $FFF1 | $04 | $EE3F | `STA $FFF1` at $EE3C |
| 20 | $FFF0 | $DF | $EE59 | `STA $FFF0` at $EE56 |
| 20 | $C00A | $00 | $EE6E | `STA $C00A` at $EE6B |
| 20 | $C015 | $0B | $EE73 | `STA $C015` at $EE70 |
| 20 | $C016 | $0C | $EE7B | `STA $C016` at $EE78 |
| 20 | $C016 | $0C | $D51D | decoded store(s) to this address exist: `STA $C016`@$EE78, `STA $C016`@$EEE7 |
| 292 | $C00A | $00 | $EE83 | `STA $C00A` at $EE80 |
| 292 | $C013 | $09 | $EEB8 | `STA $C013` at $EEB5 |
| 298 | $C00A | $00 | $EEC0 | `STA $C00A` at $EEBD |
| 298 | $C011 | $07 | $D51D | no decoded static store found at this address |
| 298 | $C00A | $00 | $D51D | `STA $C00A,X` at $D51A |
| 301 | $C016 | $0C | $EEEA | `STA $C016` at $EEE7 |
| 302 | $C017 | $0D | $D51D | decoded store(s) to this address exist: `STA $C017`@$EF94 |
| 322 | $C013 | $09 | $D51D | decoded store(s) to this address exist: `STA $C013`@$EEB5 |
| 335 | $C012 | $08 | $D4F6 | `STA $C012` at $D4F3 |
| 335 | $C016 | $0C | $D513 | decoded store(s) to this address exist: `STA $C016`@$EE78, `STA $C016`@$EEE7 |
| 619 | $C00A | $00 | $EEF3 | `STA $C00A` at $EEF0 |
| 619 | $C012 | $08 | $EF2B | `STA $C012` at $EF28 |
| 620 | $C012 | $08 | $D513 | decoded store(s) to this address exist: `STA $C012`@$CFE1, `STA $C012`@$D4F3, `STA $C012`@$EF28 |

First 20 logged writes (frame, register address, value, sampled PC):

```text
frame=   1  addr=$FFF0  value=$04  pc=$EE39
frame=   1  addr=$FFF1  value=$04  pc=$EE3F
frame=   1  addr=$FFF0  value=$04  pc=$EE39
frame=   2  addr=$FFF1  value=$04  pc=$EE3F
frame=   2  addr=$FFF0  value=$04  pc=$EE39
frame=   2  addr=$FFF1  value=$04  pc=$EE3F
frame=   3  addr=$FFF0  value=$04  pc=$EE39
frame=   3  addr=$FFF1  value=$04  pc=$EE3F
frame=   3  addr=$FFF0  value=$04  pc=$EE39
frame=   4  addr=$FFF1  value=$04  pc=$EE3F
frame=   4  addr=$FFF0  value=$04  pc=$EE39
frame=   4  addr=$FFF1  value=$04  pc=$EE3F
frame=   4  addr=$FFF0  value=$04  pc=$EE39
frame=   5  addr=$FFF1  value=$04  pc=$EE3F
frame=   5  addr=$FFF0  value=$04  pc=$EE39
frame=   5  addr=$FFF1  value=$04  pc=$EE3F
frame=   6  addr=$FFF0  value=$04  pc=$EE39
frame=   6  addr=$FFF1  value=$04  pc=$EE3F
frame=   6  addr=$FFF0  value=$04  pc=$EE39
frame=   7  addr=$FFF1  value=$04  pc=$EE3F
```

Full log: [mapper_writes.log](traces/mapper_writes.log).

### PPU / IO access counters and CPU trace

| Register | Writes observed |
|---|---|
| PPUCTRL ($2000) | 3333 |
| PPUMASK ($2001) | 14308 |
| PPUSTATUS ($2002, write mirror) | 0 |
| OAMADDR ($2003) | 1041 |
| OAMDATA ($2004) | 266496 |
| PPUSCROLL ($2005) | 3152 |
| PPUADDR ($2006) | 22438 |
| PPUDATA ($2007) | 68993 |

- OAM DMA writes to $4014 counted: **1041**.
- Controller port 1 ($4016) reads counted: **6232**.
- CPU trace callback registration succeeded: **true**.

| Trace file | Entries recorded | Limit | Status |
|---|---|---|---|
| [cpu_trace_startup.txt](traces/cpu_trace_startup.txt) | 2000 | 2000 | complete limit reached |
| [cpu_trace_bankaware_frame_0022.txt](traces/cpu_trace_bankaware_frame_0022.txt) | 15000 | 15000 | complete limit reached |
| [cpu_trace_frame_0621.txt](traces/cpu_trace_frame_0621.txt) | 2000 | 2000 | complete limit reached |
| [cpu_trace_frame_0901.txt](traces/cpu_trace_frame_0901.txt) | 2000 | 2000 | complete limit reached |
| [cpu_trace_frame_1061.txt](traces/cpu_trace_frame_1061.txt) | 2000 | 2000 | complete limit reached |

**Trace coverage by address region** (computed from the captured trace files):

| Trace file | Instructions | Fixed bank ($C000-$FFFF) | Switchable window ($8000-$BFFF) | Other addresses | Most frequent code pages |
|---|---|---|---|---|---|
| [cpu_trace_startup.txt](traces/cpu_trace_startup.txt) | 2000 | 2000 (100.0%) | 0 (0.0%) | 0 | $EExx×2000 |
| [cpu_trace_bankaware_frame_0022.txt](traces/cpu_trace_bankaware_frame_0022.txt) | 15000 | 15000 (100.0%) | 0 (0.0%) | 0 | $FBxx×9814, $FAxx×5186 |
| [cpu_trace_frame_0621.txt](traces/cpu_trace_frame_0621.txt) | 2000 | 1933 (96.7%) | 67 (3.4%) | 0 | $FBxx×1295, $FAxx×606, $92xx×37, $93xx×30, $D4xx×18, $D5xx×13, $C0xx×1 |
| [cpu_trace_frame_0901.txt](traces/cpu_trace_frame_0901.txt) | 2000 | 1603 (80.2%) | 397 (19.9%) | 0 | $F5xx×574, $DDxx×280, $D5xx×223, $FFxx×95, $E0xx×90, $96xx×79, $86xx×78, $D6xx×60 |
| [cpu_trace_frame_1061.txt](traces/cpu_trace_frame_1061.txt) | 2000 | 1569 (78.5%) | 431 (21.6%) | 0 | $F5xx×574, $DDxx×280, $D5xx×154, $E0xx×120, $FFxx×95, $86xx×92, $96xx×90, $DFxx×76 |

First lines of the startup CPU trace (`frame exec_addr pc a x y p s cycles`):

```text
# frame exec_addr pc a x y p s cycles
1 EE20 EE20 00 00 00 04 FD 2
1 EE21 EE21 00 00 00 04 FD 4
1 EE22 EE22 00 00 00 04 FD 6
1 EE24 EE24 00 FF 00 84 FD 8
1 EE25 EE25 00 FF 00 84 FF 10
1 EE27 EE27 0A FF 00 04 FF 13
1 EE29 EE29 0A FF 00 04 FF 15
1 EE2B EE2B DF FF 00 84 FF 18
1 EE2D EE2D DF FF 00 84 FF 20
1 EE2F EE2F 08 FF 00 04 FF 23
1 EE31 EE31 08 FF 00 04 FF 25
1 EE33 EE33 04 FF 00 04 FF 29
1 EE36 EE36 04 FF 00 04 FF 33
1 EE39 EE39 04 FF 00 04 FF 39
1 EE5C EE5C 04 FF 00 04 FD 42
1 EE5E EE5E 04 DF 00 84 FD 45
1 EE60 EE60 04 DF 08 04 FD 48
```

Tracing uses two `memory.registerexec` ranges ($8000-$BFFF and $C000-$FFFF) with a bounded entry limit per window. Because `memory.registerexec` matches CPU addresses, the recorded PC in $8000-$BFFF is bank-agnostic: it does not identify which physical PRG bank was mapped at that moment. The fixed-bank addresses ($C000-$FFFF) are unambiguous.

- FCEUX Lua capture ran 1200 frames; screenshots: 21; state captures: 4; mapper-region writes logged: 3000.

### Bank-aware FCEUX tracer v2 (Phase 2)

FCEUX Lua instrumentation v2 tracked `active_bank` on every write to `$C000-$FFFF` (bank register, with `$E000-$FFFF` flagged `cic_region`), logged writes to `$8000-$BFFF` as other-window events (none observed), and attached the active bank, cycles, registers and bank/offset fields to each dense-window execution record. Opcode bytes are joined from the PRG image via the canonical `AddressTranslator`.

| Metric | Value |
|---|---|
| Events total | 56846 |
| EXEC events (bank-qualified) | 45213 |
| Mapper-write events | 11581 |
| Other-window write events ($8000-$BFFF) | 0 |
| Watchpoint events (capped per watch) | 52 |
| Banks observed in EXEC | {'0': 423, '8': 472, '11': 958, '12': 16, '15': 43344} |
| Switchable banks observed | [0, 8, 11, 12] |
| Frames with dense EXEC | [1, 19, 20, 21, 22, 620, 900, 1060] |
| Address mapping mismatches | 0 |
| Illegal opcode events | 0 |
| Event buffer truncated | false |

**Full-run vs logged counters [measured]:** Lua counted `bank_mapper_write_count=11581`, of which **11581** detailed mapper-write events were logged (uncapped; sums match); bank transitions counted: 11059; watchpoint hits: 652 (only 52 logged, capped at 50 per watchpoint).

| Region | Full-run write count |
|---|---|
| C000-DFFF | 11500 |
| E000-FFFF | 81 |

Full-run raw-value counts (uncapped): `00`=4519, `01`=3238, `02`=562, `03`=5, `04`=80, `05`=1174, `07`=30, `08`=1415, `09`=2, `0B`=1, `0C`=291, `0D`=263, `DF`=1.

**Observation classes:** direct runtime observations = `active_bank` recorded in BEXEC/BWATCH and BMAP/BOTHER transition events; inferred bank state = initial bank 0 before the first explicit write (reset_assumption(bank0; MAME reset convention, hardware power-on not specified by NESdev)).

**Runtime verification of the required test cases:**

| Case | Description | Status | Evidence |
|---|---|---|---|
| bank11_ee73_bbb6 | Fixed-bank JSR $BBB6 at $EE73 after bank select $C015<-$0B | **runtime_verified** | write $0xC015<-0x0B bank 0→11; EXEC $0xBBB6 bank 11 op A220 PRG 0x2FBB6 file 0x02FBC6 frame 20 |
| bank12_ee7b_b500 | Fixed-bank JSR $B500 at $EE7B after bank select $C016<-$0C | **runtime_verified** | write $0xC016<-0x0C bank 11→12; EXEC $0xB500 bank 12 op A200 PRG 0x33500 file 0x033510 frame 20 |
| bank8_92b2 | Vblank poll loop at $92B2 executing with bank 8 selected | **runtime_verified** | EXEC $0x92B2 bank 8 op AE0220 PRG 0x212B2 file 0x0212C2 frame 620 |

**Static/dynamic join per cross-bank call site (runtime windows only; sites not observed in windows are not claimed):**

| Site | Static status | Target CPU | Selected bank | Runtime status | Target matches | Observed banks at PC | First opcode | First frame |
|---|---|---|---|---|---|---|---|---|
| S001_CFE8 | CONFIRMED | 0x80E7 | 8 | not_observed_in_trace_windows | 0 | — | — | — |
| S002_CFEE | CONFIRMED | 0x90F9 | 8 | not_observed_in_trace_windows | 0 | — | — | — |
| S003_D50B | CONFIRMED | 0x93A2 | 8 | matches_static_target | 3 | 8 | A58F | 620 |
| S004_EE73 | CONFIRMED | 0xBBB6 | 11 | matches_static_target | 1 | 11 | A220 | 20 |
| S005_EE7B | CONFIRMED | 0xB500 | 12 | matches_static_target | 1 | 12 | A200 | 20 |
| S006_EEB8 | CONFIRMED | 0xBA89 | 9 | not_observed_in_trace_windows | 0 | — | — | — |
| S007_EEEA | CONFIRMED | 0x9EDB | 12 | not_observed_in_trace_windows | 0 | — | — | — |
| S008_EF01 | CONFIRMED | 0xA127 | 11 | not_observed_in_trace_windows | 0 | — | — | — |
| S009_EF2B | CONFIRMED | 0x92AA | 8 | not_observed_in_trace_windows | 0 | — | — | — |
| S010_EF3D | CONFIRMED | 0x8001 | 0 | not_observed_in_trace_windows | 0 | — | — | — |
| S011_EF40 | UNRESOLVED | 0x882D | — | static_unresolved_or_ambiguous_no_claim | 0 | — | — | — |
| S012_EF4B | UNRESOLVED | 0x8444 | — | static_unresolved_or_ambiguous_no_claim | 0 | — | — | — |
| S013_EF70 | UNRESOLVED | 0x8A63 | — | static_unresolved_or_ambiguous_no_claim | 0 | — | — | — |
| S014_EF7C | UNRESOLVED | 0x8130 | — | static_unresolved_or_ambiguous_no_claim | 0 | 0 | — | — |
| S015_EF97 | CONFIRMED | 0xB31F | 13 | not_observed_in_trace_windows | 0 | — | — | — |
| S016_EF9F | AMBIGUOUS | 0x865F | — | static_unresolved_or_ambiguous_no_claim | 0 | 0 | — | — |
| S017_EFA7 | CONFIRMED | 0x8650 | 1 | not_observed_in_trace_windows | 0 | — | — | — |
| S018_EFAF | CONFIRMED | 0x874F | 0 | not_observed_in_trace_windows | 0 | — | — | — |
| S021_FC23 | CONFIRMED | 0xB8ED | 3 | not_observed_in_trace_windows | 0 | — | — | — |

Artifacts: [traces/bank_trace_header.json](traces/bank_trace_header.json), [traces/bank_trace_events.ndjson](traces/bank_trace_events.ndjson), [traces/bank_trace_summary.json](traces/bank_trace_summary.json), [traces/cross_bank_runtime_evidence.json](traces/cross_bank_runtime_evidence.json).

## 8. Preliminary Gameplay Findings

Each finding is classified as **Confirmed** (directly observed in ROM bytes, static analysis or runtime evidence), **Strongly inferred** (consistent multi-source evidence, not directly observed), **Hypothesized** (plausible from partial evidence or external knowledge, not verified in this run) or **Unknown** (no evidence collected). No gameplay mechanics are fabricated.

| ID | Finding | Evidence | Classification |
|---|---|---|---|
| A1 | The game initialises and drives the PPU through standard NES memory-mapped registers. | Static fixed-bank references: PPUADDR ×20, PPUDATA ×11, PPUCTRL ×5, PPUMASK ×5, PPUSTATUS ×3, OAMADDR ×2, PPUSCROLL ×2. Runtime counters confirm PPU register writes (section 7). | **Confirmed** |
| A2 | Sprites are refreshed every frame through OAM DMA ($4014), i.e. sprite objects exist and are updated continuously. | Static references to $4014: 2; runtime OAMDMA write count: 1041. | **Confirmed** |
| A3 | The game reads the controller port(s), so player input handling exists. | Static references to $4016/$4017: JOY1 ×3; runtime reads of $4016: 6232. | **Confirmed** |
| A4 | The game switches PRG banks at runtime through the mapper register window ($C000-$FFFF); mapper 71 submapper 0 mirroring is hardwired per header and no mirroring change was observed. | Decoded fixed-bank store instructions targeting $8000-$FFFF: 30; runtime observed register values: $00, $01, $02, $03, $04, $05, $07, $08, $09, $0B, $0C, $0D, $DF. Logged bank writes write value n to $C00A+n (bank-number table at $C00A-$C019; mapper 71 has no bus conflicts; see section 7). | **Confirmed** |
| A5 | Graphics patterns are uploaded into CHR-RAM at runtime (the cartridge has no CHR-ROM). | PPU pattern memory captures after emulation show many unique non-blank tiles (frame 240: 158 unique tiles, frame 600: 468 unique tiles, frame 960: 439 unique tiles, frame 1200: 439 unique tiles); static CHR-ROM size is 0. | **Confirmed** |
| A6 | The ROM boots and renders visible frames in FCEUX without emulator errors. | 1200 frames emulated; 21 non-empty PNG screenshots saved; return code 0; runtime errors: 0. | **Confirmed** |
| A7 | The fixed bank contains a structured program with reuse of routines (JSR call graph), not just linear init code. | 61 candidate entry points (vectors + JSR/JMP targets) were identified by recursive descent; see section 5. | **Confirmed** |

> Note: no AI-assisted gameplay notes (`gameplay_findings.json`) were merged into this run. In the delivered PoC run, visual interpretation of emulator screenshots and Ghidra MCP inspection results are recorded there with the same classification scheme.

## 9. Toolchain Assessment

### A. Tools already installed on the machine before this PoC

| Tool | Location / version | Observed role |
|---|---|---|
| Python | 3.13.14 at `C:\Users\borim\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe` | Orchestration, binary parsing, custom 6502 disassembler, graphics decoding, report generation |
| Pillow | Already installed in Python environment | PNG contact sheets, palette swatches, background reconstruction |
| pytest | Already installed in Python environment | Automated tests with synthetic ROM fixtures |
| Ghidra | 12.1.4 at `C:\Leonov\ghidra_12.1.4_PUBLIC` | Static reverse engineering via Headless Analyzer; 6502 language; Ghidra scripting |
| Ghidra MCP bridge | `ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/` (pre-existing process) | MCP interface consumed by Claude through `mcp__ghidra__*` tools |
| GhidraMCP extension | v12.1.4 in user Ghidra settings | Loopback HTTP backend exposing the loaded program to the bridge |
| Java (Temurin JDK) | OpenJDK 21 (used by Ghidra) | Runs analyzeHeadless and compiles the PoC's Ghidra Java scripts |
| PowerShell / Windows 11 | Host OS | Execution shell |

### B. Tools successfully used in this run

| Tool | What it was used for |
|---|---|
| Python 3.13 + custom modules | Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes: stages A, B, D (static scan), report generation |
| Pillow | Image rendering for graphics stage (runtime pattern tables, palette, background reconstruction) |
| Ghidra Headless Analyzer 12.1.4 | Imported 32 KiB flat PRG image with 6502:LE:16:default; exported None functions and listings |
| Ghidra script `NesRomExport.java` | Deterministic export of program info, functions, symbols, segments, hardware xrefs, call graph, listing |
| FCEUX 2.8.1 (portable, project-local; added during this PoC with user approval) | Lua automation: screenshots, register/RAM/PPU dumps, mapper-write log, CPU execution traces |

### C. Tools inspected but not used

| Tool / capability | Why it was inspected | Why it was not used |
|---|---|---|
| Mesen 2 | Candidate emulator for runtime inspection | Not installed; FCEUX portable was selected (one emulator is sufficient for the PoC) |
| Ghidra 2A03 processor definition | Exact NES CPU language | Not present in Ghidra 12.1.4; standard 6502 language used instead |
| NES-specific Ghidra loader / extension / iNES support | Direct ROM import with mapper awareness | None found in the installation; a preprocessing step + flat image was used instead |
| GhidraMCP GUI-context tools (`get_current_address`, `get_current_function`) | Exposed by the bridge when started without backend health | Called once to test capability: returned `[UNSUPPORTED]` because the backend was hosted headless (no GUI selection) |
| GhidraMCP modification tools (rename_function, rename_data, rename_variable, set_*_comment, set_function_prototype, set_local_variable_type) | Available through MCP | Read-only investigation; no program modifications were made (project stays reproducible) |
| Ghidra's built-in decompiler | C pseudocode for 6502 | Only invoked through MCP to test availability (see 6.5); not used as a primary analysis source |
| YY-CHR / equivalent CHR viewer | Tile viewing | Not installed; PNG contact sheets were generated directly with Pillow |
| External 6502 disassembler | Independent disassembly | Not installed; a small verified 6502 decoder was implemented in Python (also used for tests) |
| `pyghidra` / ghidra-mcp headless Python mode | Alternative headless MCP hosting | pyghidra is not installed in the ghidra-mcp tool environment; the installed GhidraMCP Java `HeadlessBackend` was used directly instead |

### D. Tools that were unavailable

| Tool | Status | Mitigation |
|---|---|---|
| FCEUX (pre-installed) | Not installed before this PoC | Obtained as official portable win64 archive into `tools/fceux/` after explicit user approval (no installer, no system configuration) |
| Mesen 2 | Not installed | Not needed |
| YY-CHR / graphics viewers | Not installed | Replaced by Pillow contact sheets |
| Third-party NES ROM parsing libraries | Not installed | Replaced by the PoC's own `rom_parser` (stdlib) |
| pyghidra in ghidra-mcp tool env | Not installed | Not required; Java extension backend hosted headlessly |

### E. Operations that failed

| Operation | Failure observed | Resolution / impact |
|---|---|---|

### F. Phase 2 bank-aware components

| Component | Role | Evidence |
|---|---|---|
| address_model.py | Canonical five-field address model (single implementation) | bank_map.json, resolution/trace records |
| mapper_profile.py | Mapper 71 submapper 0 hardware profile | profile JSON in bank_map/resolution/trace header |
| bank_resolver.py | Static bank-state propagation + cross-bank resolution | cross_bank_resolution.json |
| NesBankOverlayAnalysis.java | Ghidra overlay population, explicit disassembly/functions/references | ghidra/export/ghidra_bank_*.json |
| Bank-aware FCEUX Lua v2 + bank_trace.py | Active-bank execution/mapper-write tracing and postprocessing | traces/bank_trace_*.json/.ndjson |
| Existing Ghidra MCP bridge | Overlay-qualified address verification (no config change) | ghidra/mcp/mcp_verification.md |

## 10. Reconstruction Feasibility Assessment

| Area | Assessment | Explanation |
|---|---|---|
| ROM structure | **High** | Header (iNES/NES 2.0), sections, checksums, entropy and vector table were extracted deterministically and validated. Bank layout is inferred from the mapper database; for unlisted mappers it would drop to Low/Unknown. |
| Code analysis | **Medium** | Deterministic recursive descent decoded 1381 fixed-bank instructions (17.27% coverage; 61 candidate entries). Ghidra 12.1.4 with the standard 6502 language produced a function list and cross-references, but no 2A03-specific definition, no mapper-aware loader and no bank-aware analysis exist yet; switchable-bank code is only analysed heuristically. Full semantic recovery will need bank tracking and runtime correlation. |
| Graphics extraction | **Medium** | The cartridge uses CHR-RAM: static extraction is impossible, but emulator PPU memory capture recovered the runtime pattern tables, palette RAM, nametables and a 256×240 background reconstruction. Sprites/metasprites, animation and map assembly are not yet automated; meeting this level required an emulator capture. |
| Audio extraction | **Unknown** | Not attempted in this PoC. No APU register access analysis or music data extraction was performed (runtime PPU/IO counters did not cover APU channels). Would require APU write tracing and data-format research. |
| Level reconstruction | **Low** | Only a single nametable snapshot at one frame was rendered from the runtime capture (scroll 0,0 assumption). Level/map data structures, compression, room tables and camera logic were not identified; CHR-RAM + bank switching complicate static decoding. |
| Gameplay mechanics | **Low** | Controller reads, OAM DMA and PPU usage are confirmed, and screenshots show the booted game, but no gameplay rules, collision, inventory or movement variables were verified. Gameplay findings remain at the observation level (section 8). |
| Runtime behavior | **Medium** | FCEUX Lua automation ran 1200 frames, captured 21 screenshots, 4 PPU/RAM snapshots, 11581 mapper writes and 23000 traced instructions. Trace depth is bounded and sample-based; bank identity in $8000-$BFFF is not resolved in traces. |
| Ghidra MCP integration | **Unknown** | MCP experiment not recorded in this run. |
| AI-assisted interpretation | **Medium** | Claude used deterministic stage outputs, Ghidra MCP responses and emulator screenshots to correlate findings, with every claim labelled Confirmed/Strongly inferred/Hypothesized/Unknown. This works for triage and evidence collection but does not yet automate hypothesis testing or produce reproducible semantics. |
| Bank-aware static resolution (Phase 2) | Medium | Deterministic fixed-bank CFG propagation resolved 14 CONFIRMED and 0 INFERRED sites; 1 AMBIGUOUS and 6 UNRESOLVED preserved without speculation. Indirect stores and inter-bank flows are not fully solved. |
| Mapper-aware Ghidra representation | Medium | Overlay blocks (15), overlay functions (14), explicit references (14) and MCP queries work; auto-analysis ignores overlays and decompiler call rendering still defaults to the physical bank-0 target. |
| Bank-aware runtime tracing | Medium | Active-bank EXEC/mapper events captured with opcode bytes and five-field addresses; bank 8/11/12 cases: {'bank11_ee73_bbb6': 'runtime_verified', 'bank12_ee7b_b500': 'runtime_verified', 'bank8_92b2': 'runtime_verified'}. Dense windows are bounded and watch logs capped; full-run mapper counters uncapped. |

Ratings are specific to this ROM, this toolchain and this PoC's scope: **High** = reliable automated extraction demonstrated; **Medium** = partially demonstrated, requires manual/AI correlation or additional tooling; **Low** = only indirect evidence; **Unknown** = not investigated.

## 11. Recommended Next Steps

1. **Build a mapper-aware Ghidra loader/extension (highest priority).** Either implement a custom `iNES`/NES 2.0 loader or a Ghidra script that creates a program with one memory block per PRG bank (or overlays) driven by the mapper database, so bank switches and bank-local JSR/JMP targets resolve correctly. For mapper 71, map $8000-$BFFF as switchable overlays and $C000-$FFFF fixed.
2. **Make Ghidra MCP hosting reproducible.** Add a documented start/stop helper for the existing GhidraMCP backend (GUI mode when available, otherwise the installed extension's `HeadlessBackend`, as demonstrated) and expose bank/address context to AI queries. Do not modify the MCP configuration.
3. **Correlate runtime traces with static code.** Extend the FCEUX Lua capture to log the mapper register value alongside each traced instruction so PCs in $8000-$BFFF can be attributed to a physical PRG bank; increase trace windows around NMI/vblank and input reads.
4. **Automate runtime sprite/OAM recovery.** Capture OAM data (via $0200-$02FF shadow OAM and PPU OAM) and CHR snapshots over time to extract metasprites, animations and palette usage per scene.
5. **Extract level data incrementally.** Use nametable/CHR snapshots at multiple gameplay positions (scripted input) plus bank-switched decompression routines identified in Ghidra to locate level/map formats.
6. **Investigate audio.** Trace writes to APU registers ($4000-$4015) in FCEUX to identify sound engine entry points, then map music/SFX data formats statically.
7. **Research CHR-RAM graphics compression.** Identify the decompression routines (static code that writes PPUADDR $2006 / PPUDATA $2007) and their source tables in switchable banks; validate against runtime captures.
8. **Evaluate decompiler quality for 6502.** Test Ghidra's decompiler output on known routines with explicit calling conventions/zero-page usage and decide whether MCP decompilation is useful for semantic recovery.
9. **Generalise and regression-test.** Validate the pipeline on additional synthetic ROMs (NROM, UxROM/MMC1/MMC3) and homebrew ROMs; keep copyrighted ROMs and extracted assets out of version control.
10. **Plan the RetroGame Factory interface.** Define a stable JSON schema for stage results (`metadata.json`), asset manifests and evidence records with provenance/confidence so later Android or backend components can consume them.

## 12. Technical Limitations and Open Questions

- **Flat-image approximation.** The Ghidra program is a 32 KiB snapshot: PRG bank 0 mapped at $8000-$BFFF and the fixed last bank (bank 15) at $C000-$FFFF. Code/data reached through other switchable banks is invisible in that program, and cross-bank pointers are not resolved.
- **Mapper-71 bank-select knowledge is inferred from a mapper database.** Validated against NESdev/MAME/FCEUX docs: mapper 71 has no bus conflicts, the $C000-$FFFF bank register has no mirroring bit, submapper 0 uses hardwired header mirroring, and hardware power-on bank state is not specified (MAME resets to bank 0; the ROM writes bank 0 before first switch).
- **Recursive-descent static analysis is incomplete by design.** Indirect jumps (`JMP (abs)`), RTS-trick dispatch, computed jumps and bank-switched calls are not followed; unreached bytes may be code or data. No byte is declared non-code solely because it was not reached.
- **Heuristic bank-switch scan.** The `LDA #imm; STA $C000-$FFFF` byte-pattern scan cannot see computed values, indexed stores or writes via other registers and may report false positives (for example stores into the fixed-bank data area if any).
- **CHR-RAM graphics are runtime-only.** Static tile extraction from the ROM file is impossible; rendered contact sheets and background reconstructions depend on the emulator state at the captured frame. Sprites, metasprites and mid-frame scroll changes are not included in the background reconstruction.
- **Palette RGB values are approximate.** NES colour indices are exact PPU palette RAM bytes; RGB previews use a standard 2C02 palette table, not the analogue NTSC output of a specific console/revision.
- **CPU traces are bounded samples and bank-agnostic in $8000-$BFFF.** `memory.registerexec` matches CPU addresses, so traced PCs in the switchable window cannot be attributed to a physical bank without additional state; only short windows were traced.
- **No audio analysis, no level-format or gameplay-variable identification.** Those areas are marked Unknown/Low and are open work.
- **Ghidra MCP has no open/import/script/export tools.** The MCP experiment relies on the Headless Analyzer to load the program and serve results; MCP writes are executed on the headless program without a GUI transaction context and were not exercised in this read-only investigation.
- **External knowledge vs ROM evidence.** Gameplay descriptions that rely on general knowledge of the title are explicitly labelled Hypothesized unless corroborated by ROM, Ghidra or emulator evidence.
- **Project-local FCEUX download.** FCEUX 2.8.1 was fetched from its official GitHub release into `tools/fceux/` with user approval; archive SHA-256 was recorded in `tools/fceux/.source.json`. Emulator behaviour can differ from real hardware (timing, mapper quirks).
- **Phase 2 static bank resolution is conservative:** indirect stores (`STA (zp),Y` etc.) are not modelled as bank-register writes; callee bank effects are summarised conservatively, so sites after unanalysed switchable-window calls become unknown rather than guessed.
- **Ghidra auto-analysis remains overlay-unaware:** overlay blocks must be explicitly disassembled/annotated by the driver; adding an explicit overlay reference does not make the decompiler switch away from the default physical call target.
- **Overlay blocks are created read-only (`r--`)** by the verified `createInitializedBlock(..., overlay=true)` call; disassembly/decompilation works, but permission changes were not part of Phase 2.
- **Runtime bank state before the first explicit write is inferred** (reset assumption bank 0; hardware power-on state not specified by NESdev). Dense EXEC windows are bounded; mapper-write events and counters cover the full run.
- **Phase 2 implements only mapper 71 submapper 0**; other mapper families are intentionally unsupported and bank-aware stages are skipped with an explicit reason.

### Open questions

- Which decompression/transfer routines populate CHR-RAM from PRG banks, and where are the compressed graphics tables located?
- What are the semantics of the bank select values observed at runtime (e.g. values with bit 4 set) with respect to mirroring and bus conflicts?
- Which zero-page and RAM addresses hold player position, velocity, animation state, inventory and game-mode variables?
- How is level/map data encoded and which banks contain it?
- How is music/SFX data encoded and which code drives the APU?
- Can a mapper-aware Ghidra loader enable reliable decompilation of switchable-bank routines?

## Appendix A — Reproducibility and Artifacts

### Run command

```powershell
python -m rom_inspector analyze --rom "C:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes" --output C:\Leonov\rom-inspector\output\analysis-run-v2 --bank-aware --graphics --static --emulator
```

### Run environment

| Property | Value |
|---|---|
| Started (UTC) | 2026-12-21T21:08:34+00:00 |
| Finished (UTC) | 2026-12-21T21:09:14+00:00 |
| Tool version | 0.1.0 |
| Python | 3.13.14 (C:\Users\borim\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe) |
| Platform | Windows-11-10.0.26300-SP0 |
| Output directory | C:\Leonov\rom-inspector\output\analysis-run-v2 |
| ROM SHA-256 (start / end) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` / `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |

### Main artifacts

| Artifact | Description |
|---|---|
| [metadata.json](metadata.json) | Machine-readable aggregation of all stage results |
| [disassembly/fixed_bank_recursive.asm](disassembly/fixed_bank_recursive.asm) | Deterministic recursive-descent listing of the fixed PRG bank |
| [disassembly/code_analysis.json](disassembly/code_analysis.json) | Full structured static analysis results |
| [disassembly/hardware_register_references.md](disassembly/hardware_register_references.md) | Hardware register reference table |
| [disassembly/bank_switch_candidates.md](disassembly/bank_switch_candidates.md) | Heuristic mapper-register write candidates |
| [disassembly/per_bank_entry_preview.md](disassembly/per_bank_entry_preview.md) | Per-bank entry previews |
| [graphics/tile_inventory.json](graphics/tile_inventory.json) | Tile inventory (static or runtime-captured) |
| [ghidra/export/](ghidra/export/) | Ghidra deterministic exports (program info, functions, segments, symbols, xrefs, call graph, listing) |
| [ghidra/extracted/image_mapping.json](ghidra/extracted/image_mapping.json) | File/PRG/bank/CPU address mapping for the imported flat image |
| [screenshots/](screenshots/) | FCEUX framebuffer screenshots |
| [traces/](traces/) | Runtime state, RAM/CHR/nametable/palette dumps, mapper write log, CPU traces, Lua capture script |
| [logs/](logs/) | Structured run log and external tool stdout/stderr logs |

### Stage status detail

| Stage | Status | Reason / note |
|---|---|---|
| rom_identification | ok |  |
| binary_structure | ok |  |
| code_analysis | ok |  |
| bank_model | ok |  |
| bank_resolution | ok |  |
| graphics | ok |  |
| ghidra | ok |  |
| emulator | ok |  |
| report_generation | ok |  |
