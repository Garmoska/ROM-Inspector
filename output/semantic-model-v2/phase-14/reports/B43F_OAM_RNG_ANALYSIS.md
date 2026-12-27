# `$B43F` Dragon-Nest Handler — Branch-Level OAM and RNG Analysis

**Phase 14, Stage A (A1)** · **Date:** 2026-12-26
**ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` — SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`
**Machine-readable ledger:** `output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json` (SHA-256 `f8d4153a90f819ee7c80f4ff6db0a8b217863d7c14b818459c632ce32e014fc0`)
**Builder / verifier:** `tools/game_ir/build_phase14_static_completion.py`, `tools/game_ir/verify_phase14_static.py`

All facts below come from disassembly of the original ROM (bank 0 `$B43F-$B7E1`, fixed-bank draw/RNG/SFX helpers) and read-only cross-checks of preserved Phase 13 captures. No emulator state injection was used.

---

## 1. Routine identity and frame context

| Item | Value |
|---|---|
| Bank / range | Bank 0 (switchable at `$8000-$BFFF`), `$B43F-$B7E1` |
| Role | Room 0x2E room-script handler `dragon_egg_lair_effect` (Phase 13 naming) |
| Stream position | Room 0x2E script stream `$B6C1` order **15 of 16** — the **last** handler each frame |
| Dispatch | fixed `$F482/$F48A`; bank 0 selected before `JMP ($001C)` |
| Return | every exit `JMP $F4AF` → `$F48A` |
| Entry guard | `$B43F: LDA $9D; CMP #$05; BCS $B448; else JMP $F4AF` — handler is a no-op when `$9D < 5` (world x high byte < 5) |

Frame order (verified in Phase 13 and re-checked against fixed `$EF76-$EFEA` / NMI `$D4CA`):

1. NMI: `INC $48`; `$DD49` resets `$15 = $48` and fills OAM `$0200+$48..$02FF` with `$FF`.
2. Main loop: `JSR $C9C4`, `JSR $F515`, player update/draw `JSR $8130`.
3. `$FC11` once per frame: **even** `$48` before T02/global RNG/scripts (`$EF85`); **odd** `$48` after scripts (`$EFBE`). (Precision correction to Phase 13, which described it as odd-frame post-script only.)
4. `$865F` T02 init, `$8650` T02 frame dispatch (bank 1), `$874F` global RNG.
5. `$F482` room-script stream in stream order (room 0x2E ends with `$B43F`).
6. Bank-0 `$8C7D → JMP $EFB8`: queue timers `$8AA4`, dynamic tile consumer `$976C`, item-use start check, `$CFC6` vblank wait, loop.

Consequences for `$B43F`:

- Its draw calls consume `$15` starting from the cursor value left by earlier handlers (`$99A2`, `$8966`, `$F4DB`, 11 × `$F4E1→$87E4`, `$9DDC`) plus any even-frame `$FC11` draws.
- Its RNG calls happen **after** that frame's T02 dispatch and global RNG, and **before** post-script processing; they advance `$0A-$0C` for the rest of the frame and all later frames.
- Because it is last in the script stream, no later room-script handler in room 0x2E is affected within the same frame.

---

## 2. State variables and tables

### 2.1 State bytes (`$0517-$0528` only; `$0529-$052E` untouched)

| Addr | Role | Written at | First source |
|---|---|---|---|
| `$0517` | descriptor byte 0 (nest x offset) **and** first-frame latch (`0` → init stage=1, mask=1) | `$B479`, `$B5A3` (copy), `$B6DE` (read) | copied from `$B39E` table |
| `$0518` | descriptor byte 1 = nest draw 1 y | copy `$B599-$B5A3` | table |
| `$0519` | descriptor byte 2 = nest dx1 | copy | table |
| `$051A` | descriptor byte 3 = nest draw 2 y | copy | table |
| `$051B` | descriptor byte 4 = nest dx2 | copy | table |
| `$051C` | descriptor byte 5 = nest draw 3 y | copy | table |
| `$051D/$051E` | 16-bit screen x of nest base = `($065C - camera) + $0517` | `$B6EA-$B6F1` | derived |
| `$051F` | animation stage (1..`$1E`; `$1F` transient, reset same frame) | `$B47D`, `$B4E8`, `$B4F8`, `$B556`, `$B582` | 1 on first active frame |
| `$0520` | `$48` bit-mask gating stage advance; values 1/3/7 | `$B480`, `$B57D`, `$B5C7` | 1 initially / `$B3DA[rng&7]` / `$B3DA[$0A&1]` |
| `$0521` | falling-egg x offset (world x = `$055C + $0521`; screen x = `$065C - camera - $100 + $0521`) | `$B562-$B565`, `$B7C8` | `$F0`/`$F8` on trigger |
| `$0522` | falling-egg y (screen); `>= $C0` deactivates | `$B562-$B565`, `$B7D3` | `$64`/`$3C` on trigger |
| `$0523` | falling-egg state: 0 off, 1..4 active; selects `$B7E2` pair `$0523-1` | `$B51B`, `$B551`, `$B7DC` | 0 (room-entry clear) / RNG |
| `$0524` | flash/alternate tile timer; decremented when `($48 & 3) == 0` | `$B520`, `$B55B`, `$B5D5` | 4 on trigger; 0 initial |
| `$0525` | hit-stun counter: 0 = overlap enabled; `$0F` on hit | `$B79D`, `$B7AB` | 0 initial |
| `$0526` | completion latch (set once past world x `$0670`) | `$B473` | 0 (room-entry clear) |
| `$0527` | effective completion = `(egg?1:0) XOR $0526` | `$B45F`, `$B470` | computed every frame |
| `$0528` | egg-cluster screen y = `$B3E2[stage*3 + 2]` | `$B610` | table |

**Initialization:** bank 0 `$8782` (first instruction of room entry `$84CF`, called on every room load) zeroes `$0518..$0517` loop = `$0517-$052E` (24 bytes) and sets `$B1=$FA`, `$AE=0`. So every value above starts at 0 on every room entry — confirmed by D1 capture frame 4126 and D3 captures. See `shared_scratch_analysis.json` and the correction note in §7.

### 2.2 ROM tables (bank 0)

| Table | Address | Size | Format |
|---|---|---|---|
| `$B39E` | `$B39E-$B3D9` | 30 × 16-bit LE | pointers to 6-byte nest descriptors (palindromic) |
| nest descriptors | `$B344-$B39D` | 15 × 6 bytes | `[x_off, y1, dx1, y2, dx2, y3]` (all values nonnegative here) |
| `$B3DA` | `$B3DA-$B3E1` | 8 bytes | `[1,3,1,3,7,1,7,3]` stage-advance masks, indexed by RNG `& 7` or `$0A & 1` |
| `$B3E2` | `$B3E2-$B43B` | 31 × 3 bytes (entry 0 `ff ff ff` unused; stages 1..30 clean) | `[mode, x_offset, y]`; accessed at `$B3E2 + 3*$051F` |
| `$B7E2` | `$B7E2` | first 4 pairs reachable | `(dx_byte, dy_byte)`; applied as `2*byte` 8-bit delta to `$0521/$0522` |

Nest descriptor table (15 entries, `[x_off, y1, dx1, y2, dx2, y3]`):

| d | addr | bytes |
|---:|---|---|
| 0 | `$B344` | `09 31 08 36 08 3e` |
| 1 | `$B34A` | `07 32 09 37 09 3e` |
| 2 | `$B350` | `05 34 0a 38 0a 3f` |
| 3 | `$B356` | `03 38 0b 3a 0b 3f` |
| 4 | `$B35C` | `01 41 0c 40 0c 3f` |
| 5 | `$B362` | `01 45 0c 41 0c 40` |
| 6 | `$B368` | `03 48 0b 43 0b 40` |
| 7 | `$B36E` | `05 4b 0a 45 0a 40` |
| 8 | `$B374` | `07 4d 09 46 09 41` |
| 9 | `$B37A` | `08 4f 08 48 09 41` |
| 10 | `$B380` | `09 51 08 49 08 42` |
| 11 | `$B386` | `0a 53 07 4b 08 43` |
| 12 | `$B38C` | `0b 55 07 4c 07 44` |
| 13 | `$B392` | `0c 56 06 4d 07 45` |
| 14 | `$B398` | `0d 57 06 4e 06 46` |

Stage `s` (1..30) uses descriptor `d = s-1` for `s<=15`, `d = 30-s` for `s>=16` (stage 15 and 16 share d=14; stage 1 and 30 share d=0), and `$B3E2` entry `s`.

Stage table (`[mode, x_off, y]` from `$B3E2`; `world_x_base = $064C + x_off`):

| Stage | mode | x_off | y | Stage | mode | x_off | y |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2 | 0D | 34 | 16 | 0 | 15 | 60 |
| 2 | 2 | 0C | 36 | 17 | 0 | 14 | 5F |
| 3 | 2 | 0A | 38 | 18 | 0 | 12 | 5D |
| 4 | 2 | 08 | 3B | 19 | 0 | 11 | 5B |
| 5 | 2 | 06 | 43 | 20 | 0 | 0F | 59 |
| 6 | 1 | 06 | 4A | 21 | 0 | 0C | 56 |
| 7 | 1 | 08 | 4C | 22 | 1 | 0B | 52 |
| 8 | 1 | 09 | 4E | 23 | 1 | 09 | 4E |
| 9 | 1 | 0B | 52 | 24 | 1 | 08 | 4C |
| 10 | 0 | 0C | 56 | 25 | 1 | 06 | 4A |
| 11 | 0 | 0F | 59 | 26 | 2 | 06 | 43 |
| 12 | 0 | 11 | 5B | 27 | 2 | 08 | 3B |
| 13 | 0 | 12 | 5D | 28 | 2 | 0A | 38 |
| 14 | 0 | 14 | 5F | 29 | 2 | 0C | 36 |
| 15 | 0 | 15 | 60 | 30 | 2 | 0D | 34 |

The per-stage draw call list (tiles/positions for `$0524 != 0` and `$0524 == 0`) is enumerated for all 30 stages in `b43f_branch_ledger.json → stage_table`.

---

## 3. Complete branch-by-branch ledger

Notation: *calls* = `$D7DD/$D85A` draw calls. Each call emits 4 sprites / advances `$15` by 16 **normally**, 2 / 8 at the right-edge partial cases, 0 / 0 when suppressed (see §4).

| ID | Addresses | Condition | Effects | Draw calls | RNG calls |
|---|---|---|---|---|---|
| N01 | `$B43F-$B445` | `$9D < 5` | return `JMP $F4AF` (no state/OAM/RNG) | 0 | 0 |
| N02 | `$B448-$B45F` | always (after N01) | scan `$0599,$0598,$0597` for `#$30/#$31`; `X=1` if found else 0; `$0527 = X EOR $0526` | 0 | 0 |
| N03 | `$B462-$B473` | `$9D > 6` OR (`$9D==6` AND `$9C >= $70`) | latch `$0526=$0527=1` | 0 | 0 |
| N04 | `$B476-$B480` | `$0517 == 0` | `$051F=1`, `$0520=1` | 0 | 0 |
| **N05** | `$B483-$B4D2` | `$0527 != 0` (egg in inventory, or latch) | static 3-call display; `$1C/$1D=$0672`; returns via `$B7DF` (no trigger/RNG/state) | `D7DD` A=`$60` x=`$0672` y=`$42` attr=3; `D85A` A=`$7C` x=`$0674` y=`$50` attr=`$43`; `D85A` A=`$CF` x=`$0678` y=`$60` attr=`$43` → **3 calls / 12 sprites / 48 B** nominal | **0** |
| N06 | `$B4D5-$B4EB` | `$0527==0` AND `$9D==6` AND `$9C>=$10` (cave) | if `$051F==2` stay, else `INC $051F`; → `$B4FB` | 0 | 0 here |
| N07 | `$B4EE-$B4F8` | `$0527==0` AND not cave | `($48 & $0520)==0` → `INC $051F` → `$B4FB`; else → `$B585` (**skips trigger block incl. RNG**) | 0 | 0 here |
| N08 | `$B4FB-$B4FE` | `$0523 != 0` | → `$B56D` (skip stage `$0D`/`$02` triggers; still stage `$1F` check) | 0 | 0 |
| **N09** | `$B500-$B527` | `$0523==0` AND `$051F==$0D` AND NOT (`$9D==6` AND `$9C>=$40`) | `$0523 = 1 + (rng&1)` (1 or 2); `$0524=4`; `$0521=$F0`; `$0522=$64`; `JSR $F98D` with A=4 (SFX 4) | 0 (draw happens later in N13/N16) | **1** at `$B513` |
| **N10** | `$B52A-$B56A` | `$0523==0` AND `$051F==$02` | cave `$9D==6 && $9C>=$40`: `$0523=4`, `$051F=$1E`, `$0524=4`, `$0521=$F8`, `$0522=$3C`, SFX 4 (**0 RNG**). Else RNG#1 `$B542`: if low bit = 1 → `$B56D` (stage stays 2, `$0523` unchanged); if low bit = 0 → RNG#2 `$B549`, `$0523 = 3 + (rng2&1)` (3 or 4), `$051F=$1E`, `$0524=4`, `$0521=$F8`, `$0522=$3C`, SFX 4 | 0 | **1 or 2** (`$B542`, optional `$B549`) |
| **N11** | `$B56D-$B583` | `$051F == $1F` | `$0520 = $B3DA[rng & 7]`; `$051F = 1` | 0 | **1** at `$B574` |
| N12 | `$B585-$B5D7` | render prefix (normal path) | copy 6-byte nest descriptor `$B39E[$051F-1]` → `$0517-$051C`; if `$9D==6`: `$0520 = ($9C>=$20) ? 1 : $B3DA[$0A & 1]` (reads RNG state byte `$0A`, no call); if `$0524!=0` and `($48&3)==0`: `DEC $0524` | 0 | 0 |
| **N13** | `$B5D8-$B6C4` | render egg cluster for current stage (2 calls, mode/flash dependent) | screen x base = `$064C + table_x - camera`; `$0528 = table_y`; second call x shift: mode 0 → `-16`, mode 1 → `-15`, mode ≥2 → `-3` (see §4.1 tiles) | **2 × `D7DD`** → 8 sprites / 32 B nominal | 0 |
| **N14** | `$B6C7-$B721` | always in render path | `$60/$61 = $065C - camera`; 3 × `D7DD` tile `$60` at world x `$065C+desc[0]`, `+desc[2]`, `+desc[2]+desc[4]` and y `desc[1]`, `desc[3]`, `desc[5]` | **3 × `D7DD`** → 12 sprites / 48 B nominal | 0 |
| N15 | `$B724-$B729` | `$0523 == 0` | return `JMP $B7DF → $F4AF` | 0 | 0 |
| **N16** | `$B72C-$B766` | `$0523 != 0` | attr `$32 = 1` (or `$41` when `($48&2)!=0`); `$1E/$1F = ($065C - camera - $100) + $0521`; Y=`$0522`; call `D85A` if `($48&2)!=0` else `D7DD` with A=`$93` | **1 call** → 4 sprites / 16 B nominal | 0 |
| N17 | `$B766`, `$B7A6-$B7B6` | `$0525 != 0` (stunned; skips overlap) | `D0C8(5)`; `DEC $0525`; `$D0=$D1=$FF`; `$CF=$1E` | 0 | 0 |
| N18 | `$B76B-$B78C` | `$0525==0` AND `$1F==0` AND `dx∈[-20..11]` AND `dy∈[-44..-1]` AND `$AA==0` | overlap hit test: dx = `$1E - $A2` (`(dx<12)||(dx>=$EC)`), dy = `$0522 - $A3` (`$D4<=dy<$F8`) | 0 | 0 |
| N19 | `$B78E-$B7A3` | overlap hit | `$A6=$FF`; `D0C8(5)` (may set `$A5/$A6=$1C` if `$AC!=0 && $03D3!=0 && $03CC==0`, else 5); `$AB=$F0`; `$0525=$0F`; `$03CC=$0F`; `F328(15)` (meter +15; saturation → `$AA=1`, `$F3=$5F`, `$F5=$64`); then fall-through to N17 (`D0C8(5)`, `DEC $0525` → `$0E`, `$D0=$D1=$FF`, `$CF=$1E`) | 0 | 0 |
| N20 | `$B7B8-$B7DC` | `$0523 != 0` | `Y=($0523-1)*2`; `$0521 += 2*$B7E2[Y]`; `$0522 += 2*$B7E2[Y+1]`; if `$0522 >= $C0` → `$0523=0` | 0 | 0 |
| N21 | `$B7DF` | end | `JMP $F4AF` | 0 | 0 |

Overlap geometry details (`N18`): `$1E` is the falling egg's screen-x low byte; `$1F` must be 0; `$A2` = player screen x; `$A3` = player screen y; `$AA` must be 0 (no hit while player mode non-zero). `dx = $1E - $A2` (8-bit): pass if `dx < 0x0C` or `dx >= 0xEC` (i.e., −20..+11 px). `dy = $0522 - $A3` (8-bit): pass if `0xD4 <= dy < 0xF8` (signed −44..−1 px; egg above player). Hit effects are listed in N19; when `$03CC`/`$AA` gate, the 15-frame `$0525` stun still calls `D0C8(5)` and writes `$D0/$D1/$CF` every frame.

`$0523` falling-egg motion pairs (`$B7E2`, reachable 1..4):

| `$0523` | raw bytes | dx | dy |
|---:|---|---:|---:|
| 1 | `FD 02` | −6 | +4 |
| 2 | `FE 02` | −4 | +4 |
| 3 | `FF 03` | −2 | +6 |
| 4 | `00 04` | 0 | +8 |

---

## 4. Draw-call and cursor accounting

### 4.1 Per-call draw behaviour

| Helper | Normal | Right-edge partial | Suppressed (no OAM write, no cursor change) | Tiles |
|---|---|---|---|---|
| `$D7DD` (`$D7DD-$D859`) | 4 sprites, `$15 += 16` | 2 sprites, `$15 += 8` | `$15==0` or `$15 >= $EF`; or screen x high (`$1F`) not 0/`$FF`; or high `$FF` with low `< $F8` | col 0: A, A+2; col 1: A+1, A+3; attr `$32` |
| `$D85A` (`$D85A-$D8D7`) | 4 sprites, `$15 += 16` | 2 sprites, `$15 += 8` | same as `$D7DD` | col 0: A+1, A+3; col 1: A, A+2; attr `$32` |

Right-edge partials: (a) screen x high `$1F == 0` and low `$1E >= $F8` → left column drawn, cursor +8; (b) `$1F == $FF` and `$1E >= $F8` → right column drawn at wrapped x (0..7), cursor +8. Normal case (`$1F == 0`, low ≤ `$F7`): 4 sprites / +16. Any other `$1F` (e.g., ≥1, or `$FF` with low < `$F8`) returns with 0 sprites / +0.

Screen x for every `$B43F` call is 16-bit `world_x - camera`, where camera is `$03BC:$03BB` (little-endian: low `$03BB`, high `$03BC`).

### 4.2 Per-branch sprite/cursor budget

| Branch | Draw calls | Nominal sprites | Nominal cursor bytes | Notes |
|---|---:|---:|---:|---|
| N05 completion (`$0527 != 0`) | 3 | 12 | 48 | `D7DD` + 2×`D85A`; partial/suppressed per call |
| Normal, `$0523 == 0` | 5 | 20 | 80 | 2 egg cluster + 3 nest |
| Normal, `$0523 != 0` | 6 | 24 | 96 | +1 falling egg call (`D7DD`/`D85A` alternate) |
| N01 entry skip (`$9D < 5`) | 0 | 0 | 0 | no state read beyond `$9D` |

Per-frame cursor delta is not a constant: it is `Σ f(helper, screen_x_16(i), $15_before_i)` with `f ∈ {16, 8, 0}` as above. Because suppression depends on `$15` itself (`$15==0` or `>= $EF`), cursor state feeds back into the number of sprites emitted.

### 4.3 Egg-cluster tile pairs (`N13`, world x base `$064C + x_off`)

| mode (raw byte 0) | `$0524 != 0` | `$0524 == 0` |
|---|---|---|
| 0 (`$B684`) | `D7DD` A=`$70` x, y; `D7DD` A=`$6C` x−16, y+4 | `D7DD` A=`$68` x, y; `D7DD` A=`$64` x−16, y |
| 1 (`$B663`) | `D7DD` A=`$78` x, y; `D7DD` A=`$74` x−15, y+6 | same (timer not used) |
| ≥2 (`$B61C`) | `D7DD` A=`$8E` x, y; `D7DD` A=`$D3` x−3, y+`$10` | `D7DD` A=`$7C` x, y; `D7DD` A=`$CF` x−3, y+`$10` |

### 4.4 Stage advance and `$051F` transitions

- Non-cave: advance only when `($48 & $0520) == 0`; on other frames render uses the current stage and the trigger block (`$B4FB-$B583`, including all RNG) is skipped.
- Cave (`$9D==6` and `$9C >= $10`): every frame advances `$051F` except when `$051F == 2` (held), then the trigger block runs (no `$48` mask).
- Stage `$1F` is never stored across frames: incrementing `$1E → $1F` is immediately followed by the N11 trigger which resets `$051F = 1` in the same frame. Reachable stage set is 1..`$1E` across frames, `$1F` transient inside a frame.
- `$0523` starts 0; becomes 1/2 at stage `$0D` (or 3/4 or 4 at stage `$02`); cleared when `$0522 >= $C0`; while `$0523 != 0`, stage `$0D`/`$02` triggers are skipped (N08) but the falling egg continues to be drawn/moved and the overlap test remains active.

---

## 5. RNG calls and ordering

`$FC9E` (fixed): 24-bit LFSR over `$0A/$0B/$0C`; returns A = new `$0B EOR $0C`.

| Site | Condition | Calls | Result use |
|---|---|---:|---|
| `$B513` | N09 (stage `$0D`, non-cave-gated, `$0523==0`) | 1 | `$0523 = 1 + (A & 1)` |
| `$B542` | N10 (stage `$02`, non-cave-gated, `$0523==0`) | 1 (always) | if `A & 1` → abort retry (no second call) |
| `$B549` | N10, only if `$B542` result low bit = 0 | 1 (conditional) | `$0523 = 3 + (A & 1)` |
| `$B574` | N11 (stage `$1F`) | 1 | `$0520 = $B3DA[A & 7]` |

**Maximum `$B43F` RNG calls per frame = 2** (stage `$02`, first result even). Phase 13's partial ledger said "0..4"; exhaustive branch decode shows the three trigger stages (`$0D`, `$02`, `$1F`) are mutually exclusive within a frame, and stage `$02` issues at most two calls.

Ordering within a frame: trigger RNG calls execute **before** rendering (N09/N10/N11 precede N12-N14), so RNG-selected `$0523/$051F/$0520/$0524` values influence that same frame's draw list and cursor consumption. Non-consuming RNG-state read: `$0A & 1` at `$B5BF` selects `$0520` for cave `$9C < $20`.

Cave gating summary:
- Stage `$0D` and `$9D==6 && $9C>=$40`: jump to `$B52A`; since stage ≠ 2, no RNG/SFX/state; render.
- Stage `$02` and `$9D==6 && $9C>=$40`: deterministic `$0523=4`, `$051F=$1E`, no RNG, SFX 4.
- Stage `$02` and `$9D==6 && $9C<$40`: RNG retry loop (1 call per frame while odd; 2 calls on the success frame).

---

## 6. Effects on shared state, T02, room scripts and post-script processing

- **Shared scratch `$0517-$0528`:** fully listed in §2.1. In room 0x2E no other stream handler writes `$0517-$052E`, and the region is zeroed at every room entry by `$8782` (see `shared_scratch_analysis.json`). `$0529-$052E` is untouched.
- **Player state on hit (`N19`):** `$A6=$FF`, `D0C8(5)` (state 5 or `$1C` under the `$AC!=$0 && $03D3!=$0 && $03CC==0` condition), `$AB=$F0`, `$0525=$0F`, `$03CC=$0F`, `F328(15)` (+15 meter; saturation sets `$AA=1`, clamps `$F3=$5F`, `$F5=$64`, and clears `$CF/$D0/$B6/$B7`), then the shared stun tail calls `D0C8(5)` again, decrements `$0525`, and forces `$D0=$D1=$FF`, `$CF=$1E`. `$03CC` also suppresses `$B252` overlaps elsewhere while non-zero.
- **Audio:** `SFX 4` via `JSR $F98D(A=4)` at `$B56A` on stage `$0D`/`$02` triggers (not in the cave-gated cases).
- **Subsequent room-script handlers:** none in the same frame (order 15 is last in room 0x2E).
- **Next frame:** the RNG calls advance `$0A-$0C`, shifting every later RNG consumer: T02 `h5` (`$9625`), T02 `h8` helper (`$9AAE`), any item-use handler RNG, and `$B43F` itself next time it triggers.
- **Same frame after `$B43F`:** cursor `$15` carries into odd-frame `$FC11→bank3 $B8ED` (if `$076F != 0`), queue/item-use processing (`$8AA4`, which may dispatch `$8BC0` and handlers that draw/consume RNG), and the end-of-frame OAM state; NMI resets `$15=$48` next frame. Even-frame `$FC11` runs before T02/scripts and therefore changes the cursor `$B43F` sees.

---

## 7. Corrections / clarifications to the Phase 13 partial ledger

1. **RNG calls per frame:** 0..2 (not 0..4); stage `$02` can consume two calls on a success frame, all other cases ≤1.
2. **Stage `$0D`/`$02` trigger gating by `$48`:** in the non-cave path the whole trigger block (including its RNG calls) is skipped on frames where `($48 & $0520) != 0`; the stage does not advance on those frames.
3. **Cave override of `$0520`:** render prefix writes `$0520` every frame while `$9D==6` (`1` if `$9C>=$20`, else `$B3DA[$0A&1]`), reading RNG state `$0A` without a call.
4. **Room-entry scratch clear:** `$0517-$052E` is cleared at every room entry by bank 0 `$8782` (called from `$84CF`). Phase 13 stated room-change does not clear it; that is contradicted by the code.
5. **`$FC11` parity:** called once per frame — even `$48` **before** T02/scripts (`$EF85`), odd `$48` **after** scripts (`$EFBE`), not odd-only.
6. **Hit geometry precision:** `$1F` must be 0; dx window −20..+11; dy window −44..−1; `$AA` must be 0. Hit-frame `D0C8(5)` is called twice (once in N19, once in N17 tail) and `$0525` is set then decremented to `$0E` in the same frame.

---

## 8. Runtime evidence (read-only cross-check)

- Existing natural captures contain room 0x2E only in D3 (`d3_run1..3`, frames 7015–7299, 285 frames). In every one of those frames `$9D ∈ {1,2}` (< 5), so `$B43F` takes N01 (entry skip); captured `$0517-$052E` is 0 for all 285 frames — consistent with the `$8782` room-entry clear and zero writes.
- No existing capture reaches `$9D >= 5` in room 0x2E, so the active animation branches are **not** runtime-exercised. Predicted call/sprite/cursor formulas are static-only until a dedicated natural-input D4 capture (walk right in room 0x2E) is run in Stage D.
- The static entry-skip and zero-scratch prediction matches 285/285 captured frames (verified in `build_phase14_static_completion.py` checks `d3_room2e_scratch_zero`, `d3_room2e_9d_below_5`).

---

## 9. Unresolved / bounded items

| Item | Status | Impact |
|---|---|---|
| Active-branch runtime confirmation in room 0x2E | Static-complete; runtime not exercised (D4 planned in Stage D) | None for static semantics; differential test D4 required for runtime claim |
| Whether `$B43F` is used in any room other than 0x2E | Not observed in target-room streams; global room extraction confirms handler listed only for target rooms analysed (Phase 13) | Bounded to room 0x2E integration |
| Visual meaning of tiles (`$60`, `$64..$D3`, `$93`) | Not asserted (semantic/pixel identity not claimed) | Presentation only |
| Exact controller/route to reach `$9D>=5` naturally | Not part of static completion; handled in Stage D capture planning | Feasibility: room 0x2E width 240 tiles (1920 px); D3 ends at world x ≈ 0x02E1 (player `$9D=2`); ≈ 900 additional px of walking needed |

All ROM call sites inside `$B43F-$B7E1` are accounted for: `JSR {D7DD, D85A, FC9E, F98D, D0C8, F328}`, with 14 ROM/table verification checks passing in the ledger.
