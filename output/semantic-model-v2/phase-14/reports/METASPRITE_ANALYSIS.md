# `$D63F` Metasprite Routine — Descriptor Format, Inventory and Room 0x2E/0x2F Call Sites

**Phase 14, Stage A (A2)** · **Date:** 2026-12-26
**ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` — SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`
**Machine-readable inventory:** `output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json` (SHA-256 `267d1a1920d2ca875a33d288adb96593042d198f126379b8cd27fdb07cf9f704`)
**Builder / verifier:** `tools/game_ir/build_phase14_static_completion.py`, `tools/game_ir/verify_phase14_static.py`

---

## 1. Routine and calling convention

| Item | Value |
|---|---|
| Entry | fixed bank 15: `JSR $D63E` executes `CLC; PHP` then falls into `$D63F`; `JSR`/`JMP $D63F` uses caller carry; bank-0 wrapper `$9B17` does `PHP; …; PLP; JMP $D63F` (preserves caller carry) |
| Range | `$D63E-$D7BE` (fixed bank, CPU `$C000-$FFFF`) |
| `A` | descriptor index (`0..120`, table `$E383`) |
| `X` | screen x low byte → `$3E` |
| `$43` | screen x high byte; code increments and compares with 3 (`$D642-$D64A`), so only `$FF` (−256..−1), `$00`, `$01` proceed; all other values return immediately without drawing |
| `Y` | screen y byte → `$3F` |
| carry | mirror-X flag → `$3D`: toggles attr bit 6 and negates x step (`$39`); does not negate `x_offset` |
| `$16/$17` | pointer to the descriptor-pointer table; gameplay value `$E383` (set at bank 0 `$817B-$8181` and fixed `$C1E3-$C1E9`; not modified by target-room handlers) |
| `$90` | attribute offset added when a sub-descriptor flags bit 2 is set; **no descriptor in the 121-entry table sets bit 2**, so `$90` is never used |
| OAM writes | `$0200+X` = y, `$0201+X` = tile, `$0202+X` = attr, `$0203+X` = x low byte |

### 1.1 OAM cursor (`$15`)

- One sprite consumes 4 bytes: after writing 4 OAM bytes, `X = X + 4` (`$D784`, `$D822`, `$D854`, `$D8A2`, `$D8D2`).
- **Entry-zero rule:** `LDX $15; BEQ $D7B2` — if `$15 == 0`, no sprites are emitted; cursor remains 0; descriptor parsing still runs to advance the chain/repeat count.
- **Wrap rule:** after incrementing X, `BEQ $D7B2` — when `$15` wraps `$FC → $00`, emission stops for that call and all remaining chained sub-descriptors; `$15` stays 0 (suppressing subsequent helpers).
- **Clipping rule:** each sprite's 16-bit x is `$42:$37`; the OAM write happens only when the high byte (`$44`, copied from `$42`) is `$00`. When nonzero, the sprite is **omitted without writing OAM and without advancing `$15`** (the coordinate stepping continues). There is no y clipping; OAM y is 8-bit wrap.
- The cursor delta of a call is therefore `4 × (number of sprites whose computed x high byte is 0)` until wrap/entry-zero; it depends on the caller-supplied screen x and on the descriptor's offsets/steps.

---

## 2. Descriptor format (decoded from `$D65F-$D6EB`, `$D6FF-$D75B`, `$D7B2-$D7BE`)

A descriptor is a byte stream:

1. **byte 0** — `$41` = number of chained sub-descriptors (each iteration draws one metasprite; `$42` initial x-high is reset to `$43` per sub-descriptor; the stream then continues to the next sub-descriptor at `Y = $40 + 1`).
2. **each sub-descriptor**:
   - **flags byte** (`$32`), shifted MSB-first:
     - bit 7 = V-flip → attr bit 7; `y_step = −8` (else `+8`)
     - bit 6 = H-flip → attr bit 6; `x_step = −8` (else `+8`)
     - bit 5 = present signed `x_offset`, `y_offset` (next 2 bytes, `$37/$38`)
     - bit 4 = **compact tile list**: next byte `B` is a base tile number
       - bit 3 = 0 → 1×1, tile `[B]`
       - bit 3 = 1 → 2×2, tiles `[B, B+1, B+2, B+3]` (consecutive, row-major: row0 `B,B+1`; row1 `B+2,B+3`)
     - bit 4 = 0 → next 2 bytes are a little-endian pointer to out-of-line shape data: byte 0 high nibble = `columns`, low nibble = `rows`; followed by `columns × rows` tile bytes row-major (first column advances by `x_step` within a row; each row advances y by `y_step`)
     - bit 2 = add `$90` to attr (not used by any descriptor)
     - bits 1-0 = palette → attr bits 1-0
   - **attr byte** = `flags & 0xC3` (+ `$90` if bit 2). This is written to every sprite of the sub-descriptor.

### 2.1 Placement (first-sprite offset)

Code at `$D6FF-$D757` computes the first sprite position from entry `(X low, $43 high)` and `Y`:

- x first = `X + x_offset` when `x_step > 0`; `X − x_offset − 8` when `x_step < 0` (H-flip draws the rightmost column first, then columns step left by 8; the drawn region is the mirror of the unflipped region).
- y first = `Y + y_offset` when `y_step > 0`; `Y − y_offset − 8` when `y_step < 0` (V-flip draws the bottom row first, stepping up by 8).
- 16-bit x carry/borrow is tracked into `$42/$44`; sprites whose x high byte is nonzero are skipped as above.
- Example: descriptor 0x6A (flags `$21`: bit 5 offsets, palette 1; `x_offset = −16`, `y_offset = −16`; 3×3 shape) → first sprite at `(X − 16, Y − 16)`, columns `X−16, X−8, X`, rows `Y−16, Y−8, Y`, 9 sprites.
- Example: descriptor 0x36 (flags `$02`: palette 2; no offsets/flips; 4×4 shape) → first sprite at `(X, Y)`, 4 columns × 4 rows, 16 sprites.

The decoder, including the faithful first-sprite simulation, is implemented in `build_phase14_static_completion.py::decode_metasprite`; every sub-descriptor in the inventory carries `first_sprite_offset_px`, `columns`, `rows`, `x_step`, `y_step`, `tile_source`, `shape_pointer`, and `tiles_row_major`.

---

## 3. Descriptor inventory summary

Source table: fixed `$E383-$E474` (121 × 16-bit LE pointers, `$E383` = `$E475`; first descriptor at `$E475`).

| Statistic | Value |
|---|---:|
| Descriptors | 121 |
| Sub-descriptors decoded | 431 |
| Total sprites across all descriptors | 1,047 |
| Max sprites in one descriptor | 22 (index 0x6B) |
| Sub-descriptors using inline compact tiles | 249 (6 of them 2×2) |
| Sub-descriptors using out-of-line shape pointer | 182 |
| Descriptors using flip bits | 71 |
| Descriptors using x/y offsets | 117 |
| Descriptors using bit-2 `$90` attr offset | **0** |

Sprite-count histogram (descriptor count → sprites): 2:7, 3:6, 4:11, 5:1, 6:21, 7:6, 8:7, 9:23, 10:14, 11:1, 12:9, 14:1, 15:2, 16:2, 17:2, 20:4, 21:2, 22:2.

All 121 descriptors parse cleanly with in-bank shape pointers (verified; no out-of-range reads). Full per-sub-descriptor details are in `metasprite_descriptor_inventory.json → descriptors`.

### 3.1 Target-room descriptors

| Index | Pointer | Sub-descs | Sprites | Columns × rows | Tiles | Offsets / flags | Used by |
|---:|---|---:|---:|---|---|---|---|
| `0x36` | `$E915` | 1 | 16 | 4 × 4 | `$B8..$C7` row-major | offsets 0,0; flags `$02` (palette 2) | room 0x2E `$99A2` via `$9B17` at `$99DD` |
| `0x6A` | `$EC8A` | 1 | 9 | 3 × 3 | `$BC..$C4` row-major | offsets −16,−16; flags `$21` (palette 1) | room 0x2F `$9D1B` via `$9B17` at `$9D83` |

---

## 4. Call sites

Scanned from ROM bytes: 9 × `JSR $D63E` (carry forced 0), 2 × `JMP $D63F` (wrapper), 21 × `JSR $9B17` wrapper. Complete list with handler attribution is in the inventory (`call_sites`).

### 4.1 Relevant to room 0x2E

- **`$99A2` mine-cart handler** (`$99A2-$99FA`, stream order 0):
  - When `$A5 != $1D` (not riding), every frame:
    - `$42 = $68`, `$43 = $00` (world x `$0068` = 104), `Y = $32` (50), `A = $36`, `CLC`, `JSR $9B17`.
    - `$9B17` subtracts camera `$03BC:$03BB`, sets `X = $42` (screen x low), leaves `$43` = screen x high, `A = $36`, `Y = $32`, carry = 0, `JMP $D63F`.
  - Draws descriptor **0x36**: 16 sprites / 64 bytes nominal, clipped per sprite by computed x high byte. Because camera is ~`$0160..$0219` in captured room 0x2E frames, screen x is negative (`$FFxx`/`$FExx`), so the descriptor currently draws nothing.
  - When `$A5 == $1D` (riding): ride-update branch returns before `$99DD`; **0 `$D63F` calls**.
  - The draw happens **before** the ride-trigger test (`$9D==0 && $9C<$87`) in the same handler; the cursor effect is therefore present in any frame where `$A5 != $1D`, including the trigger frame.

### 4.2 Relevant to room 0x2F

- **`$9D1B` dynamite-blast handler** (`$9D1B-$9DA6`, stream order 9):
  - `$0732` state machine: 0 idle → 1 ignition (overlap test) → 2..`$15` animation → `$16` transition (queues `$9754` tile updates, resets `$0732=0`).
  - When `$0732 == 1`: `$D7DD` tile `$8D` at screen x `$05DC - camera`, y `$2F`, attr 1 (4 sprites / 16 B nominal).
  - When `$0732` ∈ 2..`$15` (reached through `$9D73`/`$9D76` after increment): `$42=$EA`, `$43=$05` (world x `$05EA` = 1514), `Y=$30` (48), `A=$6A`, `CLC`, `JSR $9B17` → descriptor **0x6A**: 9 sprites / 36 bytes nominal, offsets −16,−16 and per-sprite x clipping.
  - When `$0732 == 0` or `$16`: no call.

### 4.3 Other call sites (outside target-room streams)

- Bank 0 direct `JSR $D63E`: `$9588` (routine `$952E-$95AE`), `$9A1D` + `$9A77` (`$99FD` secret trigger), `$9AE5` (handler `$9A7D-$9AEA`), `$AEBA`.
- Bank 12: `$8899`, `$8B11`, `$A22F` (`JSR $D63E`); `$8AFC` (`JMP $D63F` wrapper).
- Bank 14: `$85B8` (`JSR $D63E`).
- Bank 0 `JSR $9B17` sites: `$9361`, `$9377`, `$938A`, `$9819`, `$9836`, `$984A`, `$9900`, `$99DD` (target), `$9AF8` (descriptor 0x4A), `$9C43`, `$9CCF`, `$9CEC`, `$9D83` (target), `$A96A`, `$AA7E`, `$ABA9`, `$AC89`, `$B123`, `$BC4F`, `$BDA9`, `$BE91`.

### 4.4 Interactions

- **`$9B17` wrapper** (bank 0, `$9B17-$9B2E`): `PHP; STA $18; LDA $42; SEC; SBC $03BB; STA $42; LDA $43; SBC $03BC; STA $43; LDX $42; LDA $18; PLP; JMP $D63F`. Caller sets world x in `$42/$43`, descriptor index in `A`, y in `Y`, carry for mirror-X. Target callers use `CLC`.
- **`$16/$17`**: gameplay value `$E383` set at bank 0 `$817B-$8181` (room/respawn player init) and fixed `$C1E3-$C1E9`; neither `$99A2` nor `$9D1B` modifies `$16/$17`; no target-room handler writes `$16/$17` (only bank-0 `$817D/$8181`).
- **`$99A2` / `$9D1B` shared zero-page side effects of `$D63F`:** clobbers `$1E/$1F`, `$20-$25`, `$30`, `$32`, `$37-$44`, and `$15`; reads `$15`, `$16/$17`, `$43`, `$3D`, `$90`. Neither handler relies on those temporaries after the call.
- **`$99A2` also calls `$9B17` only through descriptor 0x36**; `$9D1B` uses descriptor 0x6A plus its `$D7DD` state-1 draw. No other target-room handler calls `$D63F`.
- T02 handlers in rooms 0x2E/0x2F use `$D7BF`, `$D7DD`, `$D8D8`, `$D931` only, not `$D63F`.

---

## 5. Runtime cross-check (read-only)

`d3_run1..3` room 0x2E frames 7015–7299 (285 frames):
- `$A5` ∈ {0, 2} in every frame → `$99A2` executes the `$99DD` `$D63F` call each frame.
- camera `$03BC:$03BB` ∈ `$0160..$0219`; cart screen x `$0068 − camera` ∈ `$FE4F..$FF08` → high byte `$FF` or `$FE`; static clipping predicts **0 sprites / 0 cursor bytes** from this call in every captured frame.
- Existing captures do not isolate per-handler cursor deltas; the prediction is bounded to 0 contribution. Active (on-screen) metasprite output for descriptor 0x36/0x6A is statically decoded only; Stage D may add a natural capture in room 0x2E deeper to observe the cart when on-screen.

---

## 6. Unresolved / bounded items

| Item | Status | Impact |
|---|---|---|
| Pixel/visual meaning of tiles | Not claimed (structure + tile bytes decoded) | Presentation only |
| Runtime cursor validation of D63F when on screen | Bounded to 0 sprites in existing captures; D4-style capture optional in Stage D | Static model complete |
| Callers outside target rooms | Address-inventoried only | Out of scope |
