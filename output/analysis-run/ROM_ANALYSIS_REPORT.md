# NES ROM Analysis Report — Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes

*RetroGame Factory — ROM Inspector (Proof of Concept) · generated 2026-12-21T19:45:28+00:00 · tool v0.1.0*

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
| D - Ghidra headless analysis | ok | 156 functions, 3 memory blocks, language 6502:LE:16:default |
| E - Dynamic analysis | ok | FCEUX 2.8.1 ran 1200 frames, 21 screenshots |
| F - Preliminary gameplay findings | ok | static/dynamic evidence synthesised; AI-assisted MCP notes merged |
| Report generation | ok | ROM_ANALYSIS_REPORT.md + metadata.json |

### Key findings

- Deterministic recursive descent from the hardware vectors decoded **1381 instructions** (2830 bytes, 17.27% of the fixed bank) and identified **61 candidate entry points** (vectors, JSR and JMP targets) without assigning semantic names.
- Hardware register references found in decoded fixed-bank code: APU_$4011 (write ×1), APU_STATUS (write ×1), JOY1 (read ×1), JOY1 (write ×2), OAMADDR (write ×2), OAMDMA (write ×2), PPUADDR (write ×20), PPUCTRL (write ×5), PPUDATA (read ×2), PPUDATA (write ×9).
- Heuristic scan found 96 candidate `LDA #imm; STA $C000-$FFFF` mapper-register write sequences in PRG bank(s) 0, 10, 11, 12, 13, 14, 15.
- The cartridge uses **CHR-RAM** (no static CHR-ROM). The emulator capture of PPU memory at frame 600 yielded runtime pattern tables (PT0: 225 unique / 29 blank of 256, PT1: 245 unique / 9 blank of 256) and a palette dump; a 256×240 background reconstruction was rendered from captured nametable/CHR/palette state.
- Ghidra 12.1.4 headless analysis imported the flat 32 KiB PRG image as `6502:LE:16:default` and produced **156 functions**, 3 memory blocks and 94 hardware-register cross-references.
- FCEUX 2.8.1 ran the ROM for **1200 frames**, captured 21 screenshots, 4 PPU/RAM state snapshots, and logged 11581 writes to the $C000-$FFFF mapper register window.
- Ghidra MCP experiment: 10 capabilities checked; verdict — Ghidra MCP is a workable foundation for AI-assisted interactive inspection of a loaded NES program: metadata, memory, segments, function enumeration, disassembly, cross-references, call graph and decompiler output all worked through the existing bridge with zero configuration changes once a backend was served. It is not sufficient by itself: program loading, scripting and bulk export stay with the Headless Analyzer, there is no bank/mapper awareness, and decompiler output needs interpretation. A mapper-aware loader plus a documented start/stop helper for the backend would make it substantially stronger.

> **Scope statement:** this is an experimental, game-independent research utility. It does not reconstruct the game, does not classify every PRG byte as code, and does not invent semantic function names. Header-derived facts, inferred mapper knowledge, heuristic candidates and AI-assisted interpretations are labelled separately throughout this report.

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
| Mapper description | Unlicensed Codemasters mapper. 16 KB switchable PRG bank mapped at $8000-$BFFF; the last 16 KB PRG bank is fixed at $C000-$FFFF. CHR-RAM (8 KB); no CHR-ROM. | Mapper database |
| CHR memory kind | CHR-RAM | CHR-ROM size == 0 |
| CHR-RAM size | 8,192 B (8.0 KiB) | NES 2.0 header byte 11 |

Documented mapper register behaviour (inferred; verified against runtime evidence in section 7 where available):

- Bank register is written to $C000-$FFFF (bus conflicts are typical for this board).
- Bits 0-3 select the 16 KB PRG bank mapped at $8000-$BFFF (documented for 128/256 KB games).
- Bit 4 controls nametable mirroring (polarity is verified against runtime evidence where available).
- Power-on bank selection is normally bank 0 (documented behaviour; verified at runtime).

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

| Vector | Vector location | Target CPU address | Target file offset (if fixed bank) | Target PRG offset | First instructions at target |
|---|---|---|---|---|---|
| NMI | $C007 | $C007 | 0x03C017 | 0x3C007 | C007: 4C 27 D4 JMP $D427 |
| RESET | $EE20 | $EE20 | 0x03EE30 | 0x3EE20 | EE20: 78       SEI ; EE21: D8       CLD ; EE22: A2 FF    LDX #$FF |
| IRQ/BRK | $FFF9 | $FFF9 | 0x040009 | 0x3FFF9 | FFF9: 40       RTI |

File offsets assume the vector target lies in the fixed last bank mapped at $C000-$FFFF.

- IRQ/BRK vector $FFF9 points into the last 16 bytes of the fixed bank, immediately before the vector table.

### Structural anomalies and observations

**Anomalies / validation findings:**

- Header: NES 2.0 timing nibble is 2 ('multiple timing regions'); no single NTSC/PAL region is declared.

**Observations (not necessarily errors):**

- 15 of 16 PRG banks start with a byte equal to their bank index (bank-ID signature pattern; inferred from byte layout).
- CHR-ROM is absent (0 bytes in file). Graphics are stored in CHR-RAM and written by code at runtime; static tile extraction from the ROM file is not possible.
- NES 2.0 header declares 0 bytes of cartridge PRG-RAM; CPU work RAM ($0000-$07FF) still exists inside the console.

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

**Bank-value table candidate:** fixed-bank bytes $C00A..$C019 contain 16 consecutive ascending values `00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f` (bank offsets 0x000A+). On mapper 71 (bus conflicts) code commonly writes a bank number to an address in $C000-$FFFF whose ROM byte equals that number, so this looks like a bus-conflict-safe bank-select table. Runtime bank-register writes match this pattern (see section 7).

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

## 6. Ghidra and Ghidra MCP Experiment

### 6.1 Ghidra installation and processor configuration

| Item | Value |
|---|---|
| Installation directory | `C:\Leonov\ghidra_12.1.4_PUBLIC` |
| Ghidra version | 12.1.4 |
| Headless analyzer | `C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat` |
| Processor language used | `6502:LE:16:default` (Standard 6502) |
| Language files present | 6502.cspec, 6502.ldefs, 6502.pspec, 6502.sla, 6502.slaspec, 65c02.sla, 65c02.slaspec |
| Ricoh 2A03 definition present | False |
| GhidraMCP extension (user settings) | `C:\Users\borim\AppData\Roaming\ghidra\ghidra_12.1.4_PUBLIC\Extensions\GhidraMCP` (v12.1.4) |

**Processor assessment:** Ghidra 12.1.4 ships a `6502` language (`6502:LE:16:default`, 16-bit address space, little-endian) and a `65C02` variant, but **no dedicated Ricoh 2A03/RP2A03 definition**. The 2A03 is a 6502 with the decimal-mode (BCD) circuitry removed and audio/PPU I/O on-chip; disassembly is identical. The only semantic difference (SED/ADC/SBC BCD behaviour, which NES code does not rely on) does not affect static analysis. No NES-specific loader or iNES/cartridge extension was found in the Ghidra installation or the installed extensions, so the raw ROM cannot be imported directly with mapper awareness.

### 6.2 Import strategy and extracted binary mapping

Direct import of the 256 KiB `iNES` file is unsuitable: the 6502 address space is 64 KiB, the file has a 16-byte header and 16 PRG banks overlaid on the same CPU window. The PoC therefore extracts two ROM-derived files (see [ghidra/extracted/image_mapping.json](ghidra/extracted/image_mapping.json)):

| File | Size | SHA-256 | Purpose |
|---|---|---|---|
| [fantastic_adventures_of_dizzy_the_usa_al.prg](ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg) | 262,144 B (256.0 KiB) | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` | Complete PRG-ROM payload, byte-identical to file offset 0x10 onward |
| [fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin](ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin) | 32,768 B (32.0 KiB) | `a054bab5e0bd4e19de2ca390b8f48c227192d1e319cbdeec7329abc870f06d17` | 32 KiB flat snapshot imported into Ghidra: bank 0 at $8000-$BFFF, fixed bank 15 at $C000-$FFFF |

| Image offset | CPU range | PRG bank | PRG offset | Original file offset | Note |
|---|---|---|---|---|---|
| 0x0000 | 0x8000-0xBFFF | 0 | 0x00000 | 0x000010 | switchable window, power-on bank selected |
| 0x4000 | 0xC000-0xFFFF | 15 | 0x3C000 | 0x03C010 | fixed last bank (interrupt vectors at $FFFA-$FFFF) |

Mapping formula (fixed bank): `file_offset = 0x10 + bank × 0x4000 + (cpu_address − 0xC000)` for banks at $C000-$FFFF. Other banks are listed under `other_banks` in the mapping file; they appear at $8000-$BFFF only when selected at runtime.

### 6.3 Deterministic headless analysis (Ghidra Headless Analyzer)

| Item | Value |
|---|---|
| Status | ok |
| Project | `ghidra/projects` / `ROMInspector_6bc07e1f` (dedicated to this experiment) |
| Imported program | fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin |
| Processor requested | 6502:LE:16:default via `-processor` |
| Loader | BinaryLoader, base address 0x8000, block name PRG_32K |
| Post-script | `NesRomExport.java` (this PoC's deterministic exporter) |
| Duration | 11.07 s |
| Return code | 0 |
| Logs | [ghidra_headless_stdout.log](logs/ghidra_headless_stdout.log), [ghidra_headless_stderr.log](logs/ghidra_headless_stderr.log), [ghidra_headless.log](logs/ghidra_headless.log) |

Command executed:

```powershell
C:\Leonov\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat C:\Leonov\rom-inspector\output\analysis-run\ghidra\projects ROMInspector_6bc07e1f -import C:\Leonov\rom-inspector\output\analysis-run\ghidra\extracted\fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin -processor 6502:LE:16:default -loader BinaryLoader -loader-baseAddr 0x8000 -loader-blockName PRG_32K -scriptPath C:\Leonov\rom-inspector\src\rom_inspector\ghidra_scripts -postScript NesRomExport.java C:\Leonov\rom-inspector\output\analysis-run\ghidra\export -analysisTimeoutPerFile 600 -overwrite -log C:\Leonov\rom-inspector\output\analysis-run\logs\ghidra_headless.log
```

**Program information reported by Ghidra:**

| Property | Value |
|---|---|
| Program name | fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin |
| Executable format | Raw Binary |
| Language / compiler spec | 6502:LE:16:default / default |
| Processor / endian / pointer size | 6502 / little / 2 bytes |
| Image base | 0000 |
| Address range | 0000 - ffff |
| Memory size | 33,280 B (32.5 KiB) |
| Instructions / functions / symbols / defined data | 7213 / 156 / 1420 / 477 |
| Entry points (external) | fffa, fffc, fffe |
| SHA-256 of imported image (Ghidra) | a054bab5e0bd4e19de2ca390b8f48c227192d1e319cbdeec7329abc870f06d17 |

**Memory blocks:**

| Name | Start | End | Size | Initialized | R | W | X |
|---|---|---|---|---|---|---|---|
| ZERO_PAGE | 0000 | 00ff | 256 B | False | True | True | False |
| STACK | 0100 | 01ff | 256 B | False | True | True | False |
| PRG_32K | 8000 | ffff | 32,768 B (32.0 KiB) | True | True | True | True |

**Function analysis summary:**

Ghidra created **156 functions** from the 32 KiB flat image. Ghidra's default 6502 analysis seeds entry points from the processor spec's default symbols (NMI=$FFFA, RES=$FFFC, IRQ=$FFFE) and follows calls/branches; function names are auto-generated (`FUN_...`/`SUB_...`) — no semantic names were applied.

| Name (auto) | Entry | Body size (addresses) | Namespace | Calling convention | Thunk |
|---|---|---|---|---|---|
| caseD_82 | 01a9 | 1 | switchD_8c2c | unknown | False |
| FUN_8001 | 8001 | 18 | Global | unknown | False |
| FUN_8013 | 8013 | 228 | Global | unknown | False |
| FUN_80f8 | 80f8 | 56 | Global | unknown | False |
| FUN_8130 | 8130 | 138 | Global | unknown | False |
| FUN_81c2 | 81c2 | 51 | Global | unknown | False |
| FUN_81f5 | 81f5 | 171 | Global | unknown | False |
| FUN_82a0 | 82a0 | 83 | Global | unknown | False |
| FUN_82f3 | 82f3 | 69 | Global | unknown | False |
| FUN_8338 | 8338 | 67 | Global | unknown | False |
| FUN_837b | 837b | 119 | Global | unknown | False |
| FUN_83f2 | 83f2 | 82 | Global | unknown | False |
| FUN_8444 | 8444 | 142 | Global | unknown | False |
| FUN_84d2 | 84d2 | 91 | Global | unknown | False |
| FUN_852d | 852d | 23 | Global | unknown | False |
| FUN_8544 | 8544 | 9 | Global | unknown | False |
| FUN_854d | 854d | 75 | Global | unknown | False |
| FUN_8598 | 8598 | 58 | Global | unknown | False |
| FUN_85d2 | 85d2 | 82 | Global | unknown | False |
| FUN_8624 | 8624 | 42 | Global | unknown | False |

Full list: [ghidra/export/ghidra_functions.json](ghidra/export/ghidra_functions.json) (156 functions).

**Call graph (most connected functions by number of distinct callees):**

| Function | Entry | Callees | Callers |
|---|---|---|---|
| FUN_ee69 | ee69 | 28 | 1 |
| FUN_f056 | f056 | 21 | 1 |
| FUN_8aa4 | 8aa4 | 19 | 1 |
| FUN_81f5 | 81f5 | 10 | 1 |
| FUN_84d2 | 84d2 | 10 | 1 |
| FUN_83f2 | 83f2 | 9 | 2 |
| FUN_c5c0 | c5c0 | 9 | 1 |
| FUN_d427 | d427 | 9 | 0 |
| FUN_8130 | 8130 | 8 | 1 |
| FUN_b500 | b500 | 7 | 1 |

Call graph: [ghidra/export/ghidra_callgraph.json](ghidra/export/ghidra_callgraph.json) (156 nodes, 303 callee edges).

**Ghidra cross-references to hardware registers ($2000-$401F):**

| Register | Xref count |
|---|---|
| PPUADDR | 26 |
| PPUCTRL | 14 |
| PPUDATA | 14 |
| PPUSCROLL | 12 |
| PPUSTATUS | 10 |
| PPUMASK | 7 |
| JOY1 | 3 |
| OAMADDR | 3 |
| OAMDMA | 2 |
| APU_$4011 | 1 |
| APU_STATUS | 1 |
| OAMDATA | 1 |

Full list: [ghidra/export/ghidra_hardware_xrefs.json](ghidra/export/ghidra_hardware_xrefs.json) (94 references).

**Defined strings:** none defined.

**Exported artifacts:** [program_info](ghidra/export/ghidra_program_info.json), [functions](ghidra/export/ghidra_functions.json), [segments](ghidra/export/ghidra_segments.json), [symbols](ghidra/export/ghidra_symbols.json), [hardware_xrefs](ghidra/export/ghidra_hardware_xrefs.json), [strings](ghidra/export/ghidra_strings.json), [callgraph](ghidra/export/ghidra_callgraph.json), [listing](ghidra/export/ghidra_fixed_bank_listing.asm).

### 6.4 Ghidra MCP integration: availability and connection

The connected Ghidra MCP integration consists of two processes/parts already present on the machine:

- **MCP bridge** (`ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/`, started from the user's `ghidra-mcp` tool installation) exposing the `mcp__ghidra__*` tools to Claude. It talks to a local HTTP backend at `http://127.0.0.1:8080/` and is **not** a Python library.
- **GhidraMCP extension** (v12.1.4, installed in the per-user Ghidra settings at `C:\Users\borim\AppData\Roaming\ghidra\ghidra_12.1.4_PUBLIC\Extensions\GhidraMCP`): provides the loopback HTTP backend (`BackendHttpServer`, 2.0.0). In its normal GUI mode it is a Ghidra plugin started inside the CodeBrowser tool; the extension also ships a headless backend class (`HeadlessBackend.start(program, port)`) used by the ghidra-mcp headless mode.

At the start of this session no Ghidra GUI was running, so port 8080 was closed and the first MCP call failed with `[BACKEND_UNAVAILABLE] Cannot reach the GhidraMCP backend at http://127.0.0.1:8080/`. Without modifying any MCP configuration, the analyzed Ghidra project was opened headlessly and the **installed extension's own `HeadlessBackend`** was served on `127.0.0.1:8080` by this PoC's `StartGhidraMcpBackend.java` script. The existing MCP bridge then connected to it (`mode: headless`, no `gui_context` capability).

### 6.5 Ghidra MCP experiment results

Experiment performed: 2026-12-21T19:41:48+00:00.

| Backend property | Value |
|---|---|
| Mode | headless |
| Url | http://127.0.0.1:8080/ |
| Program | fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin |
| Language id | 6502:LE:16:default |
| How hosted | Installed GhidraMCP extension class HeadlessBackend.start(currentProgram, 8080) invoked by StartGhidraMcpBackend.java from analyzeHeadless -process -noanalysis -readOnly; project locked read-only; stopped via stop file after the experiment. |
| Initial state | Before hosting: mcp__ghidra__get_program_info -> [BACKEND_UNAVAILABLE] Cannot reach the GhidraMCP backend at http://127.0.0.1:8080/. Is Ghidra running with the GhidraMCP plugin enabled and a program open? (ConnectionError) |

MCP tools exposed by the connected bridge: `get_program_info`, `list_functions`, `list_methods`, `search_functions_by_name`, `list_classes`, `list_namespaces`, `list_segments`, `list_imports`, `list_exports`, `list_data_items`, `list_strings`, `get_function_by_address`, `get_current_address`, `get_current_function`, `decompile_function`, `decompile_function_by_address`, `disassemble_function`, `get_xrefs_to`, `get_xrefs_from`, `get_function_xrefs`, `get_function_calls`, `read_memory`, `rename_function_by_address`, `rename_function`, `rename_data`, `rename_variable`, `set_function_prototype`, `set_local_variable_type`, `set_decompiler_comment`, `set_disassembly_comment`.

GUI-context tools registered in the bridge but unavailable without a GUI selection: `get_current_address`, `get_current_function`.

**Required capability investigation (preliminary questions):**

| # | Question | MCP operation | Result | Evidence / notes |
|---|---|---|---|---|
| 1 | How Claude accesses the connected Ghidra instance | mcp__ghidra__* via ghidra-mcp.exe bridge -> http://127.0.0.1:8080/ | success (after hosting backend) | Bridge process was already running. With no Ghidra GUI open the backend port was closed; after the installed extension's HeadlessBackend was served on 127.0.0.1:8080, get_program_info and all read tools responded. No MCP configuration was modified. |
| 2 | How to open or import a program | (none exposed) | unavailable via MCP | The bridge exposes no open/import tool. Import was done with analyzeHeadless.bat (-import flat32k.bin, BinaryLoader, 6502:LE:16:default); the program was then served to MCP by StartGhidraMcpBackend.java. |
| 3 | Whether program information can be queried | get_program_info | success | Returned name, Raw Binary format, language 6502:LE:16:default, memory_size 33280, 156 functions, entry_points fffa/fffc/fffe, md5/sha256. |
| 4 | Whether memory regions can be inspected | list_segments, read_memory | success | 3 blocks: ZERO_PAGE 0000-00ff rw-, STACK 0100-01ff rw-, PRG_32K 8000-ffff rwx (32768 B initialized). read_memory(fffa,6) = '07 c0 20 ee f9 ff'; read_memory(c000,32) shows the 00..0f bank table at c00a. |
| 5 | Whether disassembly can be requested | disassemble_function | success | FUN_ee20: 28 instructions (ee20-ee59) returned as address/bytes/instruction objects; FUN_c042: 51 instructions (first 30 captured). |
| 6 | Whether functions can be enumerated | list_functions, search_functions_by_name, get_function_by_address | success | 156 functions, paginated (offset/limit, has_more). FUN_ee20, FUN_d427, FUN_c042, FUN_8001 resolved. FUN_c007 and FUN_fff9 returned FUNCTION_NOT_FOUND (no function created at the NMI thunk or the RTI interrupt stub). |
| 7 | Whether decompiler output can be retrieved | decompile_function_by_address (also decompile_function by name) | success with caveats | C pseudocode returned for FUN_ee20, FUN_ee69, FUN_c042 and FUN_8001. Output contains register/stack artifacts (uStack0000, DAT_fff1 = FUN_ee5c()) and 'Removing unreachable block' warnings for FUN_ee69. |
| 8 | Whether cross-references can be inspected | get_xrefs_to, get_xrefs_from, get_function_xrefs, get_function_calls | success | get_xrefs_to(2002): 9 READ refs; get_xrefs_to(4014): 2 WRITE refs; get_xrefs_to(4016): 3 refs; get_xrefs_from(ee73): CALL to FUN_bbb6; get_function_xrefs(ee5c): calls from ee39, ee3f; get_function_calls(FUN_ee69): 1 caller, 31 callees. |
| 9 | Whether scripts can be executed | (none exposed) | unavailable via MCP | No script-execution tool exists in the bridge. Ghidra scripts (NesRomExport.java, StartGhidraMcpBackend.java) were run through analyzeHeadless postScript outside MCP. |
| 10 | Whether analysis results can be exported | (no export/save tool; read tools only) | limited | No export operation is exposed. Individual tool responses were captured by Claude into ghidra/mcp/*.json. Bulk deterministic export (functions, segments, symbols, xrefs, callgraph, listing) was produced by NesRomExport.java via analyzeHeadless. |

**Experiment steps (actual tool calls):**

| # | Step | MCP tool | Result | Excerpt / artifact |
|---|---|---|---|---|
| 1 | Probe connected MCP bridge before any Ghidra backend was served | `mcp__ghidra__get_program_info` | failed | [BACKEND_UNAVAILABLE] Cannot reach the GhidraMCP backend at http://127.0.0.1:8080/ (ConnectionError) |
| 2 | Import flat 32 KiB PRG image, analyze with 6502:LE:16:default, export results (outside MCP) | `analyzeHeadless.bat + NesRomExport.java` | success | 156 functions, 7213 instructions, 3 memory blocks; PRG_32K dump byte-identical to imported image → [ghidra_program_info.json](ghidra/export/ghidra_program_info.json) |
| 3 | Serve analyzed program through installed GhidraMCP HeadlessBackend on 127.0.0.1:8080 (outside MCP) | `analyzeHeadless.bat -process -noanalysis -readOnly + StartGhidraMcpBackend.java` | success | GHIDRA_MCP_BACKEND_READY port=8080 program=fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin language=6502:LE:16:default → [ghidra_mcp_backend_stdout.log](logs/ghidra_mcp_backend_stdout.log) |
| 4 | Query program metadata | `mcp__ghidra__get_program_info` | success | language_id 6502:LE:16:default, processor 6502, memory_size 33280, function_count 156, entry_points [fffa, fffc, fffe] → [get_program_info.json](ghidra/mcp/get_program_info.json) |
| 5 | Inspect memory regions | `mcp__ghidra__list_segments` | success | ZERO_PAGE 0000-00ff rw- (uninitialized); STACK 0100-01ff rw- (uninitialized); PRG_32K 8000-ffff rwx (32768 bytes) → [list_segments.json](ghidra/mcp/list_segments.json) |
| 6 | List exports / entry points | `mcp__ghidra__list_exports` | success | NMI@fffa, RES@fffc, IRQ@fffe (processor-spec default symbols at the vector table addresses) → [list_exports.json](ghidra/mcp/list_exports.json) |
| 7 | Enumerate functions (first page) | `mcp__ghidra__list_functions(offset=0, limit=25)` | success | 25 of 156 returned (has_more=true); includes switchD_8c2c::caseD_82@01a9, FUN_8001@8001, FUN_8013@8013 ... → [list_functions_page0.json](ghidra/mcp/list_functions_page0.json) |
| 8 | Search functions by name | `mcp__ghidra__search_functions_by_name('FUN_e')` | success | 15 matches incl. FUN_e11f, FUN_ee20, FUN_ee5c, FUN_ee69, FUN_efb8, FUN_eff0 → [search_functions_FUN_e.json](ghidra/mcp/search_functions_FUN_e.json) |
| 9 | Resolve candidate functions at reset, NMI, IRQ and fixed-bank addresses | `mcp__ghidra__get_function_by_address` | partial | FUN_ee20@ee20 (60 bytes), FUN_d427@d427 (242 bytes), FUN_c042@c042 (109 bytes), FUN_8001@8001 (18 bytes) found; c007 and fff9 -> FUNCTION_NOT_FOUND → [function_FUN_ee20.json](ghidra/mcp/function_FUN_ee20.json) |
| 10 | Disassemble reset routine | `mcp__ghidra__disassemble_function(0xee20)` | success | 28 instructions: SEI, CLD, LDX #0xff, TXS ... STA 0xfff0, JSR 0xee5c, STA 0xfff1, JSR 0xee5c ... JMP 0xee69 → [disassemble_FUN_ee20.json](ghidra/mcp/disassemble_FUN_ee20.json) |
| 11 | Disassemble fixed-bank candidate routine | `mcp__ghidra__disassemble_function(0xc042, limit=30)` | success | 51 instructions total; first 30 show writes to 0x200,X .. 0x20f,X (shadow OAM $0200-$020F sprite records) → [disassemble_FUN_c042.json](ghidra/mcp/disassemble_FUN_c042.json) |
| 12 | Retrieve decompiler output for four functions | `mcp__ghidra__decompile_function_by_address` | success | FUN_ee20 (boot delay loop + FUN_ee69 call), FUN_ee69 (bank writes c00a/c015/c016 + 31 calls), FUN_c042 (OAM record building), FUN_8001 (zero-page init) → [decompile_FUN_ee69.json](ghidra/mcp/decompile_FUN_ee69.json) |
| 13 | Inspect hardware-register cross-references | `mcp__ghidra__get_xrefs_to(0x2002, 0x4014, 0x4016)` | success | PPUSTATUS 9 READ xrefs; OAMDMA 2 WRITE xrefs (FUN_d427@d497, FUN_dd3e@dd45); JOY1 3 xrefs (2 WRITE strobe in FUN_ff97, 1 DATA in FUN_ffae) → [xrefs_to_0x2002.json](ghidra/mcp/xrefs_to_0x2002.json) |
| 14 | Inspect call graph and instruction-level xrefs | `mcp__ghidra__get_function_calls(0xee69), get_xrefs_from(0xee73), get_function_xrefs(0xee5c)` | success | FUN_ee69: 1 caller (FUN_ee20@ee59), 31 callees; xref from ee73 -> FUN_bbb6; FUN_ee5c called from ee39 and ee3f → [function_calls_FUN_ee69.json](ghidra/mcp/function_calls_FUN_ee69.json) |
| 15 | Read program memory through MCP | `mcp__ghidra__read_memory(0xfffa,6; 0xc000,32)` | success | fffa: 07 c0 20 ee f9 ff (NMI=$C007, RESET=$EE20, IRQ=$FFF9); c000: ... 4c 27 d4 00 01 02 ... 0f ... → [read_memory_0xfffa.json](ghidra/mcp/read_memory_0xfffa.json) |
| 16 | List defined data, strings, imports, namespaces | `mcp__ghidra__list_data_items, list_strings, list_imports, list_namespaces` | success | 477 data items (mostly undefined1 zero-page DAT_ labels); 0 strings; 0 imports; 1 namespace (switchD_8c2c) → [list_data_items_page0.json](ghidra/mcp/list_data_items_page0.json) |
| 17 | Query GUI-context tools | `mcp__ghidra__get_current_address, get_current_function` | failed | [UNSUPPORTED] The current GUI location is not available in headless mode → [failed_gui_only.json](ghidra/mcp/failed_gui_only.json) |

**Observations from the MCP responses:**

- All read-only MCP tools worked against the headless-hosted backend: program info, segments, exports, functions, disassembly, decompilation, xrefs, call graph, memory reads, data items, strings, imports and namespaces.
- get_program_info / list_exports report entry points at the vector-table addresses fffa/fffc/fffe (the processor spec's default NMI/RES/IRQ symbols), not at the jump targets. The NMI target $C007 is a JMP $D427 thunk and has no function; Ghidra created FUN_d427 at the jump target instead. The IRQ target $FFF9 is a single RTI and has no function.
- Flat-image bank limitation demonstrated live: FUN_ee69 decompilation shows writes DAT_c00a=0, DAT_c015=0xb, DAT_c016=0xc before calls, and get_xrefs_from(0xee73) resolves JSR $BBB6 to FUN_bbb6 inside the bank-0 copy of $8000-$BFFF. The FCEUX runtime log shows the same write values ($C015=$0B then $C016=$0C) and confirms that at runtime bank 11 / bank 12 are mapped there, so the static target is NOT the executed code for those calls.
- read_memory confirmed the ROM-derived image content exactly: vectors 07 c0 20 ee f9 ff at $FFFA and the 00 01 02 ... 0f bank-value table at $C00A.
- Ghidra's decompiler supports the 6502 language and returned C pseudocode for every sampled function, including useful structural facts: FUN_c042 writes four 4-byte sprite records into $0200-$020F (classic NES shadow OAM), FUN_ee69 writes mapper registers then calls 31 functions, FUN_ee20 is a nested delay loop using FF/FFF0/FFF1 writes.
- Decompiler output carries register/stack artifacts: uStack0000 assignments, implicit A-register values expressed as function return values (DAT_fff1 = FUN_ee5c() although FUN_ee5c is a delay routine returning via RTS with A unchanged), no typed zero-page variables, and 'Removing unreachable block' warnings in FUN_ee69 (0xef65, 0xef70, 0xef76, 0xef85, ...).
- Spurious switch-analysis artifact: list_namespaces returns switchD_8c2c and list_functions includes switchD_8c2c::caseD_82 at address 01a9, which lies inside uninitialized ZERO_PAGE (0000-00ff). Treat this function as an analysis artifact.
- list_strings returns 0 items: Ghidra's automatic analysis does not define the plaintext ASCII item/location text in PRG bank 1 as string data (the Python raw scan found it). list_data_items' 477 items are mostly zero-page undefined1 labels referenced by decompiled code.
- The MCP bridge registered all 30 tools at startup (the backend was not reachable when the bridge started, so capabilities were unknown); the two GUI-context tools fail at call time in headless mode with [UNSUPPORTED]. No write/modification tools were exercised to keep the program and project unmodified (the project was also processed with -readOnly).
- Pagination works as documented: list_functions(offset=0, limit=25) returned total=156 and has_more=true; list_data_items returned total=477.

**Decompiler assessment:** Ghidra 12.1.4's decompiler does support the 6502 processor module and returned C-like pseudocode through MCP for all four sampled functions. The output is useful for structure and data-flow hints (shadow-OAM record construction in FUN_c042, mapper-register writes before calls in FUN_ee69, delay loop in FUN_ee20) but is not directly recompilable: stack/register artifacts (uStack0000), implicit 6502 registers rendered as function return values, untyped zero-page globals, and unreachable-block warnings. Decompiled call targets inside $8000-$BFFF refer to the bank-0 snapshot only.

**MCP limitations observed:**

- No MCP tools exist for opening/importing a program, executing Ghidra scripts, or exporting/saving analysis results; these operations must be done with analyzeHeadless, the Ghidra GUI or a custom extension.
- No mapper/bank awareness: MCP sees the 32 KiB flat image (bank 0 at $8000-$BFFF, fixed bank 15 at $C000-$FFFF). Call targets, xrefs and decompiled calls inside $8000-$BFFF are resolved against bank 0 only.
- The MCP bridge talks to a GUI plugin backend at 127.0.0.1:8080 by default; when no Ghidra GUI is open the backend is unreachable ([BACKEND_UNAVAILABLE]). In this session the installed extension's HeadlessBackend was hosted on that port by a script; this is not a built-in, documented workflow of the MCP bridge.
- GUI-context tools (get_current_address, get_current_function) return [UNSUPPORTED] in headless mode.
- Write/modification tools (rename_*, set_*_comment, set_function_prototype, set_local_variable_type) were not exercised; the headless backend runs writes directly rather than on the Swing thread and the project was opened read-only.
- Ghidra's 6502 analysis produced a spurious switch case label at address 01a9 in uninitialized zero-page memory and reports entry points as vector-slot addresses.
- Decompilation artifacts: unknown calling convention, register/stack noise, unreachable-block removal warnings.

**Verdict:** Ghidra MCP is a workable foundation for AI-assisted interactive inspection of a loaded NES program: metadata, memory, segments, function enumeration, disassembly, cross-references, call graph and decompiler output all worked through the existing bridge with zero configuration changes once a backend was served. It is not sufficient by itself: program loading, scripting and bulk export stay with the Headless Analyzer, there is no bank/mapper awareness, and decompiler output needs interpretation. A mapper-aware loader plus a documented start/stop helper for the backend would make it substantially stronger.

Saved MCP artifacts: [decompile_FUN_8001.json](ghidra/mcp/decompile_FUN_8001.json), [decompile_FUN_c042.json](ghidra/mcp/decompile_FUN_c042.json), [decompile_FUN_ee20.json](ghidra/mcp/decompile_FUN_ee20.json), [decompile_FUN_ee69.json](ghidra/mcp/decompile_FUN_ee69.json), [disassemble_FUN_c042.json](ghidra/mcp/disassemble_FUN_c042.json), [disassemble_FUN_ee20.json](ghidra/mcp/disassemble_FUN_ee20.json), [failed_gui_only.json](ghidra/mcp/failed_gui_only.json), [function_FUN_8001.json](ghidra/mcp/function_FUN_8001.json), [function_FUN_c042.json](ghidra/mcp/function_FUN_c042.json), [function_FUN_d427.json](ghidra/mcp/function_FUN_d427.json), [function_FUN_ee20.json](ghidra/mcp/function_FUN_ee20.json), [function_calls_FUN_ee69.json](ghidra/mcp/function_calls_FUN_ee69.json), [function_lookup_failures.json](ghidra/mcp/function_lookup_failures.json), [get_program_info.json](ghidra/mcp/get_program_info.json), [list_data_items_page0.json](ghidra/mcp/list_data_items_page0.json), [list_exports.json](ghidra/mcp/list_exports.json), [list_functions_page0.json](ghidra/mcp/list_functions_page0.json), [list_imports.json](ghidra/mcp/list_imports.json), [list_namespaces.json](ghidra/mcp/list_namespaces.json), [list_segments.json](ghidra/mcp/list_segments.json), [list_strings.json](ghidra/mcp/list_strings.json), [read_memory_0xc000.json](ghidra/mcp/read_memory_0xc000.json), [read_memory_0xfffa.json](ghidra/mcp/read_memory_0xfffa.json), [search_functions_FUN_c0.json](ghidra/mcp/search_functions_FUN_c0.json), [search_functions_FUN_e.json](ghidra/mcp/search_functions_FUN_e.json), [xrefs_from_0xee73.json](ghidra/mcp/xrefs_from_0xee73.json), [xrefs_to_0x2002.json](ghidra/mcp/xrefs_to_0x2002.json), [xrefs_to_0x4014.json](ghidra/mcp/xrefs_to_0x4014.json), [xrefs_to_0x4016.json](ghidra/mcp/xrefs_to_0x4016.json).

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
| Duration | 2.33 s |
| Return code | 0 |

Command executed:

```powershell
C:\Leonov\rom-inspector\tools\fceux\fceux64.exe -lua C:\Leonov\rom-inspector\output\analysis-run\traces\fceux_capture.lua "C:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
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

Total writes observed to the $C000-$FFFF window: **11581** (3000 logged). Values below are interpreted with the mapper 71 documentation (bits 0-3 = PRG bank at $8000-$BFFF; bit 4 = mirroring control):

| Value written | Count | Bits 0-3 (derived PRG bank) | Bit 4 (mirroring control) | Interpretation |
|---|---|---|---|---|
| $00 | 712 | 0 | 0 | bank/mirroring register write |
| $01 | 480 | 1 | 0 | bank/mirroring register write |
| $02 | 232 | 2 | 0 | bank/mirroring register write |
| $03 | 5 | 3 | 0 | bank/mirroring register write |
| $04 | 80 | 4 | 0 | bank/mirroring register write |
| $05 | 315 | 5 | 0 | bank/mirroring register write |
| $07 | 30 | 7 | 0 | bank/mirroring register write |
| $08 | 810 | 8 | 0 | bank/mirroring register write |
| $09 | 2 | 9 | 0 | bank/mirroring register write |
| $0B | 1 | 11 | 0 | bank/mirroring register write |
| $0C | 291 | 12 | 0 | bank/mirroring register write |
| $0D | 41 | 13 | 0 | bank/mirroring register write |
| $DF | 1 | 15 | 1 | bank/mirroring register write |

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
| [cpu_trace_frame_0621.txt](traces/cpu_trace_frame_0621.txt) | 2000 | 2000 | complete limit reached |
| [cpu_trace_frame_0901.txt](traces/cpu_trace_frame_0901.txt) | 2000 | 2000 | complete limit reached |
| [cpu_trace_frame_1061.txt](traces/cpu_trace_frame_1061.txt) | 2000 | 2000 | complete limit reached |

**Trace coverage by address region** (computed from the captured trace files):

| Trace file | Instructions | Fixed bank ($C000-$FFFF) | Switchable window ($8000-$BFFF) | Other addresses | Most frequent code pages |
|---|---|---|---|---|---|
| [cpu_trace_startup.txt](traces/cpu_trace_startup.txt) | 2000 | 2000 (100.0%) | 0 (0.0%) | 0 | $EExx×2000 |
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

## 8. Preliminary Gameplay Findings

Each finding is classified as **Confirmed** (directly observed in ROM bytes, static analysis or runtime evidence), **Strongly inferred** (consistent multi-source evidence, not directly observed), **Hypothesized** (plausible from partial evidence or external knowledge, not verified in this run) or **Unknown** (no evidence collected). No gameplay mechanics are fabricated.

| ID | Finding | Evidence | Classification |
|---|---|---|---|
| A1 | The game initialises and drives the PPU through standard NES memory-mapped registers. | Static fixed-bank references: PPUADDR ×20, PPUDATA ×11, PPUCTRL ×5, PPUMASK ×5, PPUSTATUS ×3, OAMADDR ×2, PPUSCROLL ×2. Runtime counters confirm PPU register writes (section 7). | **Confirmed** |
| A2 | Sprites are refreshed every frame through OAM DMA ($4014), i.e. sprite objects exist and are updated continuously. | Static references to $4014: 2; runtime OAMDMA write count: 1041. | **Confirmed** |
| A3 | The game reads the controller port(s), so player input handling exists. | Static references to $4016/$4017: JOY1 ×3; runtime reads of $4016: 6232. | **Confirmed** |
| A4 | The game switches PRG banks and/or mirroring at runtime through the mapper register window ($C000-$FFFF). | Decoded fixed-bank store instructions targeting $8000-$FFFF: 30; runtime observed register values: $00, $01, $02, $03, $04, $05, $07, $08, $09, $0B, $0C, $0D, $DF. Every runtime bank-select address matches the bus-conflict-safe table at $C00A-$C019 (see section 7). | **Confirmed** |
| A5 | Graphics patterns are uploaded into CHR-RAM at runtime (the cartridge has no CHR-ROM). | PPU pattern memory captures after emulation show many unique non-blank tiles (frame 240: 158 unique tiles, frame 600: 468 unique tiles, frame 960: 439 unique tiles, frame 1200: 439 unique tiles); static CHR-ROM size is 0. | **Confirmed** |
| A6 | The ROM boots and renders visible frames in FCEUX without emulator errors. | 1200 frames emulated; 21 non-empty PNG screenshots saved; return code 0; runtime errors: 0. | **Confirmed** |
| A7 | The fixed bank contains a structured program with reuse of routines (JSR call graph), not just linear init code. | 61 candidate entry points (vectors + JSR/JMP targets) were identified by recursive descent; see section 5. | **Confirmed** |
| G1 | The ROM boots through a publisher logo sequence to a title screen showing 'CAMERICA PRESENTS', 'the fantastic adventures of DIZZY' and 'PRESS START'. | FCEUX screenshots at frame 240 (CODEMASTERS / 'ABSOLUTELY BRILLIANT!' logo, ©1992 Codemasters Software Co. Ltd.) and frame 600 (title screen). Background reconstruction frame 600 reproduces the title background (logo, clouds, ground) from captured PPU memory without sprites. | **Confirmed** |
| G2 | Pressing Start on the title screen leads to a story/intro screen whose on-screen text begins 'Daisy has been captured by the evil wizard zaks. Only dizzy is brave and clever enough to rescue her from a terrible fate. Leaving the safety of ...'. | Start was injected on frames 620-623; screenshots at frames 720 and 780 show the illustrated text scroll. The text is not present verbatim as plain ASCII in PRG-ROM (raw scan for 'captured'/'Daisy has'/'zaks' returned no hits), so title/intro text is stored in an encoded/compressed form or generated from tile/graphics data, unlike the plaintext bank-1 text tables. | **Confirmed** |
| G3 | After the intro the game enters an interactive room scene containing a white/pink egg-shaped player sprite that matches the Dizzy character shown on the title screen. | Screenshots at frames 900, 960, 1020 show the room with the character sprite on the floor; frames 1080-1200 show the same sprite after movement input. The background reconstruction for frame 960 contains the room without the character, confirming the character is drawn from the sprite layer. | **Confirmed** |
| G4 | Holding the Right controller button moves the player sprite to the right and scrolls the room view horizontally (player control and room scrolling are functional). | Right was held on frames 1060-1140 via joypad.set. Frame 1080 differs from frame 960/1020: the sprite is at a new position; by frame 1140 the view shows another section of the room (ladder, second cabinet, door) and the sprite has advanced. Nametable bytes changed by 994 between state captures 960 and 1200; 37 zero-page RAM bytes and 37 shadow-OAM bytes changed between 960 and 1200. | **Confirmed** |
| G5 | The gameplay HUD shows 'SCORE 0000' at bottom-left, 'LIVES' with two life icons at bottom-right, and a white key icon near the top-left of the play area. | Visible in FCEUX screenshots 900, 960, 1020, 1080, 1140, 1200; confirmed by upscaled HUD crops of frame 1080. No numeric value next to the key icon was legible in the captured frames. | **Confirmed** |
| G6 | The interactive scene starts in a wooden hut interior containing a bed labelled 'DIZZY', shelves with bottles/jars, cupboards, a window, a ladder and a door; this is consistent with the player's home hut in the 'treehouse village'. | Visual: bed headboard reads 'DIZZY' in screenshots 900-1020; room furniture visible across 900-1200 and in background reconstruction 960. Static text: PRG bank 1 contains 'c   HOMmE SWwEET HOMmE!', 'YOU ARE IN YOUR VERY OWwN TREEHOUSE HUT, ...' and other treehouse-village location descriptions. Exact location name is not displayed on screen during the captured frames. | **Strongly inferred** |
| G7 | PRG bank 1 contains plaintext item-description and location-description text tables. | Raw string scan of PRG bank 1 (file offsets 0x004079-0x007000 region): item phrases such as 'A TASTY LOOKING' / 'COOKED CHICKEN', 'A LARGE GOLD COIN', 'A LONG LENGTH OF' / 'TOUGH ROPE', "dORA'S DOOR KEY", "dIZZY'S DOOR KEY", 'A PAIR OF FLIPPERS' / 'FOR SWwIMmMmING', 'AN AQUA LUNG FOR' / 'UNDER WwATER', 'A CROSSBOWw WwITH' / 'LOTS OF BOLTS', 'A ONE TON WwEIGHT', 'A MmAGICAL STAR', 'A COMmPLETE D.I.Y.' / 'ROPE BRIDGE KIT'; location/narration strings at bank-1 offset 0x2005+ such as 'c   HOMmE SWwEET HOMmE!', 'YOU ARE IN YOUR VERY OWwN TREEHOUSE HUT, ', 'cA PEACEFUL ATMmOSPHERE ENGULFS YOU IN dYLANS HUT.', "cOH WwOE! YOU FEEL SO SAD STANDING IN dAISY'S EMmPTY HUT, ", 'cYOU ARE AT THE VERY TOP OF THE TREEHOUSE VILLAGE...', 'NEAR AN OLD WwOODEN BRIDGE OVER SILVER STREAMm, ...'. Mixed-case sequences ('d', 'Ww', 'Mm') indicate a custom font/tile encoding, also visible in the intro screen font. | **Confirmed** |
| G8 | The game has an inventory/item system with item descriptions (food, coins, character door keys, elevator keys, tools, treasures) tied to named characters and locations. | G7 item descriptions are contiguous at PRG bank 1 offsets ~0x0069-0x0653 and include keys for Dora, Dizzy, Denzil, Daisy, Dozy, Dylan, elevators for Dylan/DenZil/Grand Dizzy/ground, and puzzle items (flippers, dynamite, aqua lung, crossbow, mushroom, etc.). The HUD shows a key icon. An inventory screen itself was not opened or observed in the captured frames, so the runtime UI structure remains unverified. | **Strongly inferred** |
| G9 | The game polls controller port 1 continuously and refreshes sprite OAM via DMA ($4014) during play. | Runtime: 6,232 reads of $4016 and 1,041 writes to $4014 over 1,200 frames; input injection changed the on-screen player position (G4). Static: Python fixed-bank analysis found JOY1 ($4016) and OAMDMA ($4014) references; Ghidra MCP get_xrefs_to($4014) returned WRITE refs at FUN_d427@d497 and FUN_dd3e@dd45; get_xrefs_to($4016) returned strobe WRITEs in FUN_ff97 and a DATA ref in FUN_ffae. | **Confirmed** |
| G10 | The game switches PRG banks very frequently through mapper-register writes using a bus-conflict-safe table at $C00A-$C019 (value n written to address $C00A+n). | Runtime: 11,581 writes to $C000-$FFFF in 1,200 frames; values observed 0x00-0x0D (plus 0x04/0xDF during the reset delay loop at $FFF0/$FFF1); each bank-select write address equals $C00A + value (e.g. $C016 <- 0x0C, $C012 <- 0x08, $C00A <- 0x00). Static: bytes 00 01 02 ... 0F at $C00A-$C019 (bank 15 offsets 0x000A-0x0019); reset code $EE6B STA $C00A, $EE70 STA $C015 (0x0B), $EE78 STA $C016 (0x0C). Bit 4 was 0 in every observed value, so no mirroring change was observed in this run. | **Confirmed** |
| G11 | Execution traverses the switchable $8000-$BFFF window constantly: CPU traces hit code pages $81-$87 and $92-$97 there, interleaved with fixed-bank pages $C0, $C9, $D0-$DF and $EF-$FF. | cpu_trace_frame_0621 (Start press): pages 92,93,C0,D4,D5,FA,FB; cpu_trace_frame_0901/1061 (gameplay idle / holding Right): pages 81-87, 93-97, C0, C9, D0, D1, D4-D6, DA, DD, DF, E0, EF, F2, F3, F5, FC, FF. Because FCEUX memory.registerexec matches CPU addresses, the physical bank behind each $8000-$BFFF PC is not resolved by this trace. | **Confirmed** |
| G12 | Shadow OAM at $0200-$02FF holds 4-byte sprite records (Y, tile, attributes, X), and Ghidra's decompilation of FUN_c042 shows exactly this record format with constants that match the captured RAM. | Captured RAM frame 960/1200: $0200: BF 00 00 00 FF 00 00 00 CC D7 20 14 CC D8 20 14 D4 D9 20 14 D4 DA 20 14 CC DB 20 60 ...; MCP decompile/disassemble of FUN_c042 writes Y=$CC/$D4, attribute=$20 and X values into $0200-$020F. The linkage from $0200 page to PPU OAM is the standard NES OAM DMA behaviour (runtime $4014 writes counted: 1,041). | **Strongly inferred** |
| G13 | Gameplay routines that are run each frame include fixed-bank functions FUN_d427 (entered from the NMI vector via JMP at $C007), FUN_d3bd, FUN_dd39, FUN_c1e3 and several switchable-bank routines; the initial boot path is FUN_ee20 -> FUN_ee69. | Vectors: NMI=$C007 (JMP $D427), RESET=$EE20, IRQ=$FFF9 (RTI). MCP decompilation: FUN_ee20 contains the boot delay loop and calls FUN_ee69; FUN_ee69 writes $C00A/$C015/$C016 and calls 31 functions. Runtime traces show page $FA-$FB and fixed-bank pages active during title/menu frames. No semantic role is asserted for these auto-named routines beyond observed behaviour. | **Strongly inferred** |
| G14 | Certain characters in the bank-1 text are encoded as mixed-case sequences ('d' for D-like glyphs, 'Ww'/'Mm' for W/M), pointing to a variable-width or multi-tile font mapping rather than plain ASCII rendering. | Raw strings such as 'WwEIGHT', 'MmAGICAL', 'dIZZY' and the on-screen intro font letters (large decorative capitals) are consistent with this, but the exact glyph mapping table was not located. | **Hypothesized** |
| G15 | Exact gameplay rules (collision, item pickup, damage, scoring, room transitions) and their implementing routines/variables were not identified in this PoC. | No gameplay interaction beyond Right movement and Start presses was executed; RAM/zero-page variables are referenced by code but their semantics are unverified. | **Unknown** |

This section merges deterministic stage outputs, actual Ghidra MCP responses and visual inspection of FCEUX screenshots performed by Claude during the PoC run. Screenshot-based observations are limited to what is visible in the captured frames; file paths are relative to the report directory.

### Explicit unknowns (no evidence collected in this PoC)

- Inventory screen layout/behaviour and how item descriptions are indexed and displayed (item description table exists in bank 1, but the inventory UI was not opened in the captured run).
- Level/room data structures, metatile definitions, compression/decompression routines populating CHR-RAM and nametables.
- Semantics of zero-page/RAM variables used for player position, velocity, animation, room state, score and lives.
- Player movement/animation routines and jump/gravity mechanics (code executing in $8000-$BFFF could not be attributed to physical banks in traces).
- Audio engine, music/SFX data formats and APU register usage (not analysed; APU writes were not counted).
- How title/intro text is stored (not found as plain ASCII in PRG-ROM).
- Meaning of the key icon in the HUD and whether it reflects an item/keys counter.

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
| Ghidra Headless Analyzer 12.1.4 | Imported 32 KiB flat PRG image with 6502:LE:16:default; exported 156 functions and listings |
| Ghidra script `NesRomExport.java` | Deterministic export of program info, functions, symbols, segments, hardware xrefs, call graph, listing |
| GhidraMCP extension backend (headless-hosted) | Mode `headless` on 127.0.0.1:8080; 17 MCP tool calls recorded |
| Connected `mcp__ghidra__*` MCP tools | 30 tools exposed; see section 6.5 |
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
| mcp__ghidra__get_program_info (initial probe) | [BACKEND_UNAVAILABLE] Cannot reach the GhidraMCP backend at http://127.0.0.1:8080/. Is Ghidra running with the GhidraMCP plugin enabled and a program open? (ConnectionError) | Resolved without configuration changes by serving the analyzed project through the installed GhidraMCP extension HeadlessBackend on 127.0.0.1:8080 (StartGhidraMcpBackend.java). |
| mcp__ghidra__get_current_address / get_current_function | [UNSUPPORTED] The current GUI location is not available in headless mode | Expected capability difference: these tools require the Ghidra GUI (gui_context capability). |
| open/import program through MCP | No such tool exposed | Performed with analyzeHeadless before starting the MCP backend. |
| execute Ghidra script / export via MCP | No such tool exposed | Performed with analyzeHeadless postScript (NesRomExport.java) and results captured from MCP read tools by Claude. |

## 10. Reconstruction Feasibility Assessment

| Area | Assessment | Explanation |
|---|---|---|
| ROM structure | **High** | NES 2.0 header, mirrors, mapper 71, 16x16 KiB PRG banks, CHR-RAM 8 KiB, vectors and bank-ID signature byte were extracted deterministically and validated; flat 32 KiB Ghidra image verified byte-identical to the source slice. Bank behaviour is inferred from the mapper database but was confirmed dynamically (bank-table writes at $C00A-$C019). |
| Code analysis | **Medium** | Ghidra 12.1.4 (6502 language) produced 156 functions / 7,213 instructions / 303 call-graph edges on the 32 KiB flat image, and the Python recursive descent decoded 1,381 instructions (17.27%) in the fixed bank with 61 candidate entries. MCP disassembly and decompilation work. However there is no mapper-aware loader: $8000-$BFFF is analysed as bank 0 only, so cross-bank calls (e.g. JSR $BBB6 under bank 11) resolve to the wrong bank, and only 14/16 banks are reached at runtime in this capture. |
| Graphics extraction | **Medium** | The cartridge is CHR-RAM (no static CHR-ROM). Emulator capture recovered both 4 KiB pattern tables at 4 frames, palette RAM, nametables and rendered title/logo/gameplay background reconstructions (256x240, background layer only) plus grayscale tile contact sheets. Sprites/metasprites, animation sequences, tilemaps for other rooms and compressed source graphics are not reconstructed. |
| Audio extraction | **Unknown** | Not attempted. APU register writes ($4000-$4013/$4015) were not logged in the capture, no music/SFX data was located and no audio output was recorded. The Ghidra xref export lists only a small number of APU-region references because analysis covers only the flat image. |
| Level reconstruction | **Low** | Single-room background snapshots were reconstructed at frames 600 (title) and 960/1200 (starting hut) from nametable 0 at scroll (0,0); horizontal room scrolling was observed visually but the scrolled view is not reflected in the nametable-0 render. Room/level data structures, compression and camera logic were not identified. |
| Gameplay mechanics | **Low** | Confirmed: Start advances title -> intro -> gameplay; holding Right moves the player sprite and scrolls the room; HUD (SCORE, LIVES, key icon) is visible; bank-1 plaintext item/location text exists. Not established: collision, pickups, damage, inventory UI, scoring, NPC/dialogue logic or the variables implementing them. No mechanics were inferred beyond observed behaviour. |
| Runtime behavior | **Medium** | FCEUX 2.8.1 Lua automation ran 1,200 frames in 2.4 s: 21 screenshots, 4 full RAM/PPU state captures, 4 bounded CPU traces (2,000 instructions each), 11,581 mapper-region writes logged, plus PPU/OAM-DMA/controller access counters. Traces are short windows and cannot attribute $8000-$BFFF PCs to physical banks; screenshots are 256x224 (overscan cropped by FCEUX). |
| Ghidra MCP integration | **Medium** | The existing bridge + GhidraMCP extension worked for every read/query operation exercised (program info, segments, exports, functions, disassembly, decompilation, xrefs, call graph, memory reads, data items, lists) once the installed HeadlessBackend served the analyzed project on 127.0.0.1:8080. Missing open/import/script/export tools, GUI-only tools unsupported headlessly, no bank awareness, and decompiler calling-convention artifacts keep this at Medium; all tool results were captured to ghidra/mcp/. |
| AI-assisted interpretation | **Medium** | Claude correlated static disassembly, Ghidra MCP decompilation/xrefs, bank-table writes and emulator screenshots to classify findings (Confirmed / Strongly inferred / Hypothesized / Unknown). The approach works for triage and evidence collection, but semantic claims still require manual hypotheses and runtime verification; no automated reasoning loop or semantic naming was implemented. |

Ratings are specific to this ROM, this toolchain and this PoC's scope: **High** = reliable automated extraction demonstrated; **Medium** = partially demonstrated, requires manual/AI correlation or additional tooling; **Low** = only indirect evidence; **Unknown** = not investigated.

## 11. Recommended Next Steps

1. **Mapper-aware Ghidra loader/extension (highest priority).** Import PRG banks as overlays/separate address spaces for the $8000-$BFFF window, driven by the mapper database (for mapper 71: 16 KiB switchable bank 0-14 + fixed bank 15 at $C000-$FFFF). Validate that JSR $BBB6 under bank 11 resolves to bank 11 ($8000+B6 offset 0x3BB6 in PRG) rather than the bank-0 snapshot.
2. **Formalise the Ghidra MCP hosting workflow.** Provide a documented start/stop helper (e.g. a `mcp-backend` CLI subcommand wrapping the installed GhidraMCP `HeadlessBackend`, or launching Ghidra GUI with the plugin) and keep the MCP configuration untouched. Optionally extend the PoC's Java script to expose health/stop endpoints or a fixed lifecycle.
3. **Bank-aware execution tracing.** Log the current PRG bank register value alongside each traced instruction in FCEUX (hook the bus-conflict-safe table writes $C00A-$C019) so PCs in $8000-$BFFF can be attributed to physical PRG banks; use this to map the game's per-frame call graph.
4. **Automate sprite/OAM and scene capture.** Record OAM shadow ($0200-$02FF) and PPU OAM over time, capture CHR/nametable snapshots on every room/scroll change, and reconstruct full screens including sprites for sprite/metasprite extraction.
5. **Identify text/font and inventory logic.** Use the bank-1 plaintext item/location tables as anchors: find code referencing bank 1 ($C00B table write) and the routines that render them; open the inventory screen via scripted input and capture it.
6. **Reverse the CHR-RAM graphics pipeline.** With bank-aware Ghidra, locate routines that write PPUADDR/PPUDATA and populate CHR-RAM from PRG banks 2-14; identify compressed tile data and validate decompression against captured CHR memory.
7. **Research level/room data and camera logic.** Use multi-position captures while walking right/left/up/down, diff nametables/CHR, and correlate with bank 6/10/11/12/13 accesses.
8. **Add audio tracing.** Log APU register writes ($4000-$4015) in FCEUX and identify the sound engine entry points and music/SFX data locations.
9. **Improve the 6502 decompiler experience.** Define calling conventions / zero-page variable types via MCP `set_function_prototype`/`set_local_variable_type` on a scratch copy of the program and measure whether decompiled output becomes cleaner.
10. **Generalise and harden.** Add synthetic tests for other mappers/bank layouts, compare against homebrew ROMs across mappers, make the emulator timeline configurable via CLI, and keep ROM-derived copyrighted assets out of any public repository.
11. **Plan the RetroGame Factory interface.** Define a stable JSON schema for stage results (`metadata.json`), asset manifests and evidence records with provenance/confidence so later Android or backend components can consume them.

## 12. Technical Limitations and Open Questions

- **Flat-image approximation.** The Ghidra program is a 32 KiB snapshot: PRG bank 0 mapped at $8000-$BFFF and the fixed last bank (bank 15) at $C000-$FFFF. Code/data reached through other switchable banks is invisible in that program, and cross-bank pointers are not resolved.
- **Mapper-71 bank-select knowledge is inferred from a mapper database.** The exact mirroring-bit polarity and power-on bank are documented behaviour; runtime writes were logged but mirroring effects were not verified against the PPU rendering.
- **Recursive-descent static analysis is incomplete by design.** Indirect jumps (`JMP (abs)`), RTS-trick dispatch, computed jumps and bank-switched calls are not followed; unreached bytes may be code or data. No byte is declared non-code solely because it was not reached.
- **Heuristic bank-switch scan.** The `LDA #imm; STA $C000-$FFFF` byte-pattern scan cannot see computed values, indexed stores or writes via other registers and may report false positives (for example stores into the fixed-bank data area if any).
- **CHR-RAM graphics are runtime-only.** Static tile extraction from the ROM file is impossible; rendered contact sheets and background reconstructions depend on the emulator state at the captured frame. Sprites, metasprites and mid-frame scroll changes are not included in the background reconstruction.
- **Palette RGB values are approximate.** NES colour indices are exact PPU palette RAM bytes; RGB previews use a standard 2C02 palette table, not the analogue NTSC output of a specific console/revision.
- **CPU traces are bounded samples and bank-agnostic in $8000-$BFFF.** `memory.registerexec` matches CPU addresses, so traced PCs in the switchable window cannot be attributed to a physical bank without additional state; only short windows were traced.
- **No audio analysis, no level-format or gameplay-variable identification.** Those areas are marked Unknown/Low and are open work.
- **Ghidra MCP has no open/import/script/export tools.** The MCP experiment relies on the Headless Analyzer to load the program and serve results; MCP writes are executed on the headless program without a GUI transaction context and were not exercised in this read-only investigation.
- **External knowledge vs ROM evidence.** Gameplay descriptions that rely on general knowledge of the title are explicitly labelled Hypothesized unless corroborated by ROM, Ghidra or emulator evidence.
- **Project-local FCEUX download.** FCEUX 2.8.1 was fetched from its official GitHub release into `tools/fceux/` with user approval; archive SHA-256 was recorded in `tools/fceux/.source.json`. Emulator behaviour can differ from real hardware (timing, mapper quirks).
- FCEUX `gui.savescreenshotas` output is 256x224 (8 top/bottom overscan lines cropped), while the background reconstruction is the full 256x240 PPU frame; direct pixel comparison requires aligning the top 8-line offset.
- The emulator timeline is a fixed deterministic script (1,200 frames, Start presses at defined frames, Right held 1060-1140). Different ROMs will need different input schedules; timing is approximate because FCEUX ran at maximum speed.
- The mapper write log is capped at 3,000 entries (11,581 writes occurred); counts and distinct-value statistics come from the Lua counters for the full run, while the detailed per-write log covers only the first 3,000 events.
- Input timeline and captures were validated on FCEUX 2.8.1 only; real hardware mapper behaviour (bus conflicts, reset timing) and Mesen 2 were not compared.
- Ghidra analysis ran on a 32 KiB flat image (bank 0 + fixed bank 15). Bank 0 contains only ~small code; most switchable-bank code (banks 2-14) is absent from the Ghidra program, and switch analysis produced a spurious zero-page case (switchD_8c2c::caseD_82 at $01A9).
- Text strings in bank 1 use a custom mixed-case tile/font encoding; the byte runs are confirmed but their exact glyph mapping was not decoded.
- MCP modification tools (rename_*, set_*_comment, set_function_prototype, set_local_variable_type) were not exercised, so write-path behaviour in headless mode is untested.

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
python -m rom_inspector analyze --rom "C:\Leonov\rom-inspector\input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes" --output C:\Leonov\rom-inspector\output\analysis-run --graphics --static --emulator --emulator-timeout 180
```

### Run environment

| Property | Value |
|---|---|
| Started (UTC) | 2026-12-21T19:45:14+00:00 |
| Finished (UTC) | 2026-12-21T19:45:28+00:00 |
| Tool version | 0.1.0 |
| Python | 3.13.14 (C:\Users\borim\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe) |
| Platform | Windows-11-10.0.26300-SP0 |
| Output directory | C:\Leonov\rom-inspector\output\analysis-run |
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
| graphics | ok |  |
| ghidra | ok |  |
| emulator | ok |  |
