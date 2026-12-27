# Companion Capture 01 — APU Write Analysis

Raw evidence: `data/main/apu_writes.ndjson`, `data/main/state_writes.ndjson` (experiment dir; filtered extract `analysis/tempo_sound_state_writes.ndjson`), `data/main/per_frame_state.ndjson`, `data/main/ram_per_frame.bin`, `data/main/snapshots/{state,ram}_*.{json,bin}`, `data/derived/apu.json`. Run B is byte-identical.

---

## 1. APU register write coverage

**OBSERVED-RUNTIME:** 10,314 CPU writes to `$4000-$4017` over 1,205 frames. Counts by register (`apu.json` `by_register`):

| Register | Writes | Register | Writes | Register | Writes | Register | Writes |
|---|---:|---|---:|---|---:|---|---:|
| `$4000` | 813 | `$4004` | 584 | `$4008` | 562 | `$400C` | 1,020 |
| `$4001` | 20 | `$4005` | 40 | `$4009` | 60 | `$400D` | 23 |
| `$4002` | 389 | `$4006` | 437 | `$400A` | 415 | `$400E` | 357 |
| `$4003` | 300 | `$4007` | 320 | `$400B` | 60 | `$400F` | 279 |
| `$4010` | 1 | `$4011` | 4 | `$4012` | 1 | `$4013` | 1 |
| `$4014` | 1,042 | `$4015` | 2,026 (`$93CD`/`$93D0` 784, `$93E9`/`$93EC` 900, `$93AC`/`$93AF` 80, `$EFF0`/`$F003` 3, `$9405`/`$9408` 2, bank12 257) | `$4016` | 1,560 | `$4017` | 0 |

`$4014` writes are OAM DMA triggers (`STA $4014` at fixed `$D497`, callback PC `$D49A`, 779; plus 256 from bank-12 logo code at `$B777` and 7 from fixed OAM-DMA helper `$DD45`/callback `$DD48`); `$4016` writes are controller strobe (`STA $4016` at fixed `$FF99/$FF9D`, callback PCs `$FF9C/$FFA0`, 779 each); these are I/O, not audio. `$4010-$4013` DMC writes occur during the logo screen; `$4017` is not written at all (APU frame counter stays in 4-step mode, `stepMode=0` in all snapshots).

### 1.1 Writer attribution and phase breakdown

Principal sound-driver store instructions (CPU callback PC → static store address; register is channel-relative for X=0/4/8/12):

| Callback PC | Store instruction | Meaning (Phase 4 model, confirmed by observed X/address pairing) | Count |
|---|---|---|---:|
| `$93D0` | `$93CD STA $4015` | driver loop channel enable `$0F` | 784 |
| `$93EC` | `$93E9 STA $4015` | idle path (`$0300 == 0`): write `$4015=0`, return | 900 |
| `$93AF` | `$93AC STA $4015` | pause path (`$8E != 0`, `$8F == 0`): write `$4015=0`, return | 80 |
| `$96A0` | `$969D STA $4000,X` | per-channel control register (`$4000/$4004/$4008/$400C`) | 2,098 |
| `$9708` | `$9705 STA $4002,X` | vibrato-add period low (`$4002/$4006/$400A/$400E`) | 431 |
| `$973D` | `$973A STA $4002,X` | vibrato-subtract period low (`$4002/$4006/$400A/$400E`) | 488 |
| `$95C8/$95D4/$95DF/$95FC` | `STA $4003,X/$4002,X/$4001,X/$4000,X` | note setup (high, low, sweep, control) for each channel | 131 each |
| `$98D6/$98E2/$98ED/$990A/$9917/$989A` | SFX override path `$988F-$993D` | SFX takeover writes (only in SFX experiment; 0 in main run) | 0 (main) |

Phase counts:

- **Logo/title bank-12 code (frames < 300):** 2,623 writes from bank-12 PCs `$B5xx-$B7xx` (e.g. `$B777`, `$B5C8`, `$B5E8`, …), including DMC `$4010-$4013`/`$4011` writes.
- **Transition idle (frames 621–845):** 1,593 writes. `$0300` is `0` throughout (`per_frame_state.ndjson`), so the driver takes the `$93E4→$93E9` idle branch four times per NMI: 900 writes `$4015=0` at callback PC `$93EC`. The remaining writes are `$4014` OAM DMA, `$4016` strobes and one `$4001` write.
- **Pause (frames 921–1000, `$8E=1`):** 320 writes total, exactly 80 × (`$4014` OAM DMA + two `$4016` strobes + one `$4015=0` at `$93AF`). **No channel-register writes occur during pause**; the driver returns at `$93B4`.
- **Active title/gameplay driver:** `$4015=$0F` at `$93CD`/`$93D0`; four channel passes per NMI; shared `STA $4000,X` reaches effective registers `$4000`, `$4004`, `$4008`, `$400C` for X=0,4,8,12 and vibrato `STA $4002,X` reaches `$4006` and `$400A` in the captured windows (and `$4002`/`$400E` in other channels). This confirms Phase 4 §4.2's channel-specific register mapping dynamically (`apu_writes.ndjson` `a` values; no CPU-register inference needed).

No APU register writes were truncated; `apu_writes.ndjson` is the complete stream.

---

## 2. Channel and APU state snapshots

Captured via `getState()` at frames 240, 600, 960, 1200 (and 1205 tail) — complete `apu.*` fields in `data/main/snapshots/state_*.json`; summarized from `apu.json` `channel_snapshots`.

| Frame / context | Square 1 | Square 2 | Triangle | Noise | DMC / Frame counter |
|---|---|---|---|---|---|
| **240** (logo screen) | duty 2, timer.period 97, realPeriod 48, env.vol 0 const, length 8 | duty 2, timer.period 3953, realPeriod 1976, env.vol 11 const, length 28 | timer.period 0, linearCounter 0 | timer.period 95, mode true, shift 13604, env.vol 0, length 28 | DMC silence=true, bytesRemaining 0, sampleAddr 49152, outputLevel 0; frameCounter step 2, irqFlag true, stepMode 0 |
| **600** (title, song 1) | duty 1, timer.period 255, realPeriod 127, env.vol 15 const, length 10 | duty 1, timer.period 641, realPeriod 320, env.vol 15 const, length 10 | timer.period 640, linearCounter 123 reload 123, controlFlag true, sequencePos 5, length 10 | timer.period 3, mode false, env.vol 0, length 0, shift 28727 | DMC silent; frameCounter step 3, irqFlag true, stepMode 0 |
| **960** (room 0, paused) | duty 0, timer.period 1, realPeriod 0, env.vol 0, length 0 disabled | duty 3, timer.period 1525, realPeriod 762, env.vol 12 const, length 0 disabled | timer.period 214, linearCounter 124, controlFlag true, sequencePos 2 | timer.period 7, mode false, env.vol 5 const, length 0 disabled | DMC silent; frameCounter step 1, irqFlag true, stepMode 0 |
| **1200** (room 0, active) | duty 0, timer.period 1, realPeriod 0, env.vol 0, length 0 | duty 3, timer.period 1709, realPeriod 854, env.vol 10 const, length 10 | timer.period 213, linearCounter 125, controlFlag true, sequencePos 30 | timer.period 7, mode false, env.vol 1 const, length 10 | DMC silent; frameCounter step 3, irqFlag true, stepMode 0 |

Cross-checks with the RAM shadow (raw snapshots):

- Sound RAM at frame 600: `$0300=$AB`, `$03CE=$01`, `$0332=$06`, `$0333=$01` (MesenCE; FCEUX snapshot `$02` — see §3), `$0334-$0337 = 7F 7F 00 00`, instrument/volume shadow bytes `$0387-$0392 = 0F 00 02 0F 0F 01 05 0D 0B 00 00 00`. The active channels and non-zero envelope/volume state agree with Phase 4's title-song decode (song 1, channels 1/2/triangle active; noise silent).
- Frame 960/1200: `$0300=$AB`, `$03CE=$03CF=$0B`, `$03D0` `5`/`0`, `$0332=$06`, `$0333=$03`/`$06`, instrument bytes `$0325/$0329/$032D/$0331 = 28 08 08 30`; square1 is silent/low-period while square2/triangle/noise are active with changing envelope volumes, consistent with the Phase 4 song-0x0B decode. The `$0304` bend-mode byte is `0` in all four main snapshots.
- In every snapshot DMC remains silent (`silenceFlag=true`, `bytesRemaining=0`, `outputLevel=0`, `irqEnabled=false`, `sampleAddr=49152`, `sampleLength=1`) and the frame counter stays in 4-step mode (`stepMode=0`); the NMI/driver never enables DMC IRQ (`$4017` never written).
- **Comparison limitation:** FCEUX Lua exposes no APU channel state; this table is new MesenCE-only evidence and is compared against Phase 4's static model/RAM shadows, not against FCEUX internal APU state. Two emulators agreeing on APU *register writes* (below) does not prove hardware correctness.

---

## 3. Tempo counter `$0333` investigation (frame-600 discrepancy)

### 3.1 Exact mechanics observed in MesenCE

- **Static code (`docs/phase-4/SEMANTIC_RECONSTRUCTION_REPORT.md` §5.4):** new-song init sets `$0333=1` (`$943A INY; $943B STY $0333`); channel tail at `$94A2 DEC $0333` runs only for the X=`$0C` (noise) channel pass; if negative, `$94A7 LDA $0332; $94AA STA $0333` reloads 6. The counter gates duration decrement/command fetch at `$944D LDA $0333; BNE $9655`.
- **Runtime confirmation (`state_writes.ndjson`, filtered to sound PCs):**
  - Init store: callback PC `$943E` (`STY $0333`) with value `1` exactly **twice**: frames **341** (title song init) and **846** (room song init).
  - Decrement: callback PC `$94A5` (`DEC $0333`) with values `(v, v-1)` (6502 read-modify-write performs a dummy write of the old value then the new value; both are delivered by the pre-write CPU callback) on **every active driver frame**. On underflow frames the pair is `(0, 255)`, followed by reload callback PC `$94AD` (`STA $0333`) value `6` from `$0332=6` (80 reloads).
  - Active frames (559 total, `apu.json` `tempo`): **341, 343–620, 846–920, 1001–1205**. Missing frames:
    - **342:** driver dispatch (`D4E9/D50B/$93A2`) absent (NMI handler `$D427` ran, but the `$D4E9` tail did not); root cause not needed for the model; this is a one-frame skip at sound start.
    - **621–845:** `$0300=0` during the transition (idle path `$93E4→$93E9` writes `$4015=0` four times per frame; 900 writes at PC `$93EC`); `$0333` stays frozen at `2`.
    - **921–1000:** `$8E=1` pause; `$93A2` takes the `$93AC` branch (`STA $4015=0`, callback PC `$93AF`, 80 writes total, one per pause frame) and returns; `$0333` stays frozen at `3`; duration counters also freeze, while NMI `$03D0` continues decrementing.
  - Envelope/period series (`per_frame_state.ndjson`, `ram_per_frame.bin`): active frames decrement `$0333` once, with period exactly **7 active calls**: `6,5,4,3,2,1,0,6,...`. Examples: frame 599 `2`, 600 `1`, 601 `0`, 602 `6`; frame 920 `3` (frozen through 1000), 1001 `2`, 1002 `1`, 1003 `0`, 1004 `6`; frame 1199 `0`, 1200 `6`, 1205 `1`.
- **Tempo counter model (STRONGLY SUPPORTED, runtime):** `$0333` is a 7-active-call countdown, initialized to 1 at each new-song init, decremented once per active driver invocation on the X=`$0C` tail, wrapping `0→6`; it freezes whenever the driver returns before the channel loop (idle song pointer `$0300=0`, pause `$8E≠0` with `$8F=0`) or the NMI sound tail is not dispatched. It cannot be inferred to tick every *frame*: the intro idle and pause freeze prove frame-based models wrong.

### 3.2 Why the frame-600 snapshots differ (MesenCE 1 vs FCEUX 2)

Evidence:

1. **Main capture snapshot (OBSERVED-RUNTIME):** frame 600 RAM `$0333=01`, `$0332=06`, `$0300=AB`, `$03CE=01`, `$48=0x2A`. FCEUX existing `ram_frame_0600.bin` has `$0333=02`, `$48=0x2E` (4 more NMI-frame increments); all 33 tracked key field groups otherwise match (Phase 5/prior comparison). Frame 960 both `$0333=03` (frozen during pause); frame 1200 both `$06`.
2. **Absolute CPU-cycle alignment with FCEUX dense traces:**
   - FCEUX dense trace labelled frame 900 reads `$0333` at cycle `26,774,860`, yielding `A=02` at `$9655` (`cpu_trace_frame_0901.txt` lines 561/564 etc). MesenCE DEC events near that cycle: frame 900 `c=26,773,023` writes old `3` → new `2`; next DEC frame 901 `c=26,802,811` new `1`. At cycle `26,774,860` MesenCE `$0333` is therefore **2** — matches FCEUX. Moreover the full FCEUX frame-900 sound-driver APU write sequence (7 writes) is **identical in PC, register and value** to MesenCE frame 901 (`apu.json` `fceux_trace_comparison` `exact_match_900_vs_901=true`).
   - FCEUX dense trace labelled frame 1060 reads `$0333` at cycle `31,539,732`, yielding `A=06`; MesenCE frame 1060 reloaded `$0333=6` at `c=31,538,235` and next DEC is frame 1061 `c=31,567,694`. At that FCEUX cycle MesenCE `$0333=6`; the complete FCEUX frame-1060 APU write sequence is **identical in PC/register/value** to MesenCE frame 1061 (`exact_match_1060_vs_1061=true`).
   - FCEUX RAM snapshot 600 is taken at CPU cycle `17,838,521` (existing `runtime_state.txt`), which is **before** FCEUX's frame-600 NMI sound dispatch (`D4F6` at `17,840,573`). MesenCE `EndFrame(600)` is at cycle `17,865,812`, which is **after** MesenCE's frame-600 NMI sound dispatch (`D50B` at `17,838,094`; DEC write at `17,838,706/7`). At the FCEUX snapshot cycle (`17,838,521`) MesenCE has not yet executed its frame-600 DEC: its value is still `2` (frame-599 EndFrame=2; DEC old 2 → new 1 happens 185 cycles later). FCEUX's frame-600 DEC occurs after its snapshot; if evaluated after its frame-600 DEC, FCEUX's value maps `2→1`, the same post-DEC value as MesenCE.
3. **Invocation-count check:** Before the frame-600 DEC, FCEUX executed 265 sound-driver dispatches (first `D4F6` at frame label 335, cycle `9,946,863`), MesenCE 258 (first `D50B` at frame 341, cycle `10,123,055`, minus skipped frame 342). `265 mod 7 = 258 mod 7 = 6`; starting from init value 1, both have `$0333=2` immediately before the frame-600 decrement. MesenCE snapshots *after* its frame-600 DEC and shows `1`; FCEUX snapshots *before* its frame-600 DEC and shows `2`.
4. **Not an APU-write-sequence difference:** the driver code and per-frame register-write order/values are identical at matched frames (dense traces 900/1060; see §4). FCEUX first dispatches the driver `5.92` frames earlier in absolute cycles because of a title-screen timing difference (`EEB8`→`EEC0`: FCEUX frame 298 c8,844,994 vs MesenCE frame 304 c9,021,176; +176,182 cycles / 6 label frames, plus the skipped MesenCE frame 342), but the count difference at frame 600 is exactly `7` discrete decrements, which is `0 mod 7`, so the pre-DEC values coincide.
5. **Not an initial-RAM effect:** MesenCE logs uninitialized reads at boot (`$00FF,$0016,$07FE,$07FF`) and initializes RAM differently from FCEUX (zeros vs `FF` residue), but `$0333` is explicitly initialized (`STY $0333 = 1`) at song init (frames 341 and 846) before any decrement; its value is not derived from uninitialized RAM.
6. **Interpretation (INFERRED, bounded):** the frame-600 `$0333` difference is a **snapshot-phase/NMI-boundary artifact combined with a real 6-frame title-phase timing offset**, not evidence of a different tempo-counter interpretation, different tick rule, different APU write sequence, or initial-state dependence. Frame 960/1200 agreements (frozen mid-pause; both 6) and the dense-trace matches are consistent with this model. What remains unresolved: we do not have a full per-frame FCEUX `$0333` trace (only 4 snapshots + 2 dense windows), so the exact FCEUX active-tick index at frame 1200 cannot be independently counted; conclusions about FCEUX's *complete* timeline beyond the sampled points are inferred from the shared code model and the observed sparse/bounded values. This does not weaken the MesenCE runtime model, which is directly observed on every frame and byte-identical across runs.

### 3.3 Tempo-related RAM writes (main run)

From `state_writes.ndjson` (filtered sound addresses; derived `analysis/tempo_sound_state_writes.ndjson`):

| PC (callback) | Static store | Address | Count | Values / frames |
|---|---|---|---:|---|
| `$943E` | `$943B STY $0333` | `$0333` | 2 | `1` at frames 341 and 846 (song init) |
| `$94A5` | `$94A2 DEC $0333` | `$0333` | 1,118 | two writes per DEC (dummy old + new): 477 normal frames `(v,v-1)`, 80 underflow frames `(0,255)` followed by the `$94AD` reload, and 2 init frames (`$943E` init=1 then `(1,0)`); active frames 341,343–620,846–920,1001–1205 |
| `$94AD` | `$94AA STA $0333` | `$0333` | 80 | value `6` (reload from `$0332=06`) |
| `$967A/$967F/$9682` | envelope fade counter updates | `$0390/$0393` | many | active driver frames; values decay per frame |
| `$96D8` (SFX experiment only) | arpeggio step | `$0346` | — | see SFX report |

`$0324/$0328/$032C/$0330` duration counters and `$0313/$0317/$031B/$031F` reload bytes are present in `per_frame_state.ndjson` selected fields; the full 2 KB per-frame RAM is in `ram_per_frame.bin`.

---

## 4. Cross-emulator APU comparison and Phase 4 assessment

- **Dense trace comparison (exact):**
  - FCEUX `cpu_trace_frame_0901.txt` (callback frame label 900) 7 driver writes: `$93CD→$4015=0F`, `$969D→$4000=10`, `$969D→$4004=F7`, `$973A→$4006=57`, `$969D→$4008=FB`, `$973A→$400A=D4`, `$969D→$400C=B0` (cycles 26,774,828–26,775,452). MesenCE frame 901 (cycles 26,802,134–26,802,758): **identical 7 writes** (same store instruction, effective register, value; cycle offset +27,306 ≈ 0.917 frame).
  - FCEUX `cpu_trace_frame_1061.txt` (label 1060): `$93CD→$4015=0F`, `$969D→$4000=10`, `$969D→$4004=F9`, `$9705→$4006=80`, `$969D→$4008=FD`, `$9705→$400A=D6`, `$969D→$400C=B0`; MesenCE frame 1061: **identical 7 writes** (cycle offset +27,306).
  - Unshifted labels (e.g. FCEUX label 900 vs MesenCE frame 900) show one-frame phase differences in envelope/vibrato values (`$4004 F7 vs F8`, `$4006 57 vs 58`, `$400A D4 vs D5`) and an extra note-setup write path in MesenCE frame 1060; this is the same one-frame event-label/NMI-boundary offset, not a different register model. Mapping FCEUX dense-trace label N to MesenCE frame N+1 gives exact matches at both sampled windows.
- **Phase 4 validation:**
  - Confirms runtime `$4015` enable (`$0F`) at `$93CD`/$93D0, channel-slot register mapping (`$4000/$4002/$4003,X` with X=0/4/8/12 reaching the channel-specific registers), vibrato period writes at `$9705`/`$973A`, note setup writes at `$95C5/$95D1/$95DC/$95F9`, tempo gate at `$944D`, and pause path `$93AC`/`$93AF`.
  - New evidence beyond Phase 4: complete 1,205-frame APU write stream (10,314 writes) with PC/cycle; per-frame `$0333`/`$0324` series; APU internal channel state at 4 checkpoints; exact 7-write agreement with FCEUX in both dense windows (with the one-frame label mapping); direct runtime observation of the pause path's `$4015=0` writes and the intro idle path's `$4015=0` writes (900 events).
  - Not changed: Phase 4's `$FB/$FC/$FE` static-only status (zero occurrences in data; `$0304` stays 0), SFX path status in the main 1,200-frame capture (all six SFX targets 0 in main except `$975B` check entry), and the inference that `$0333` gates note duration; the SFX experiment separately demonstrates `$988F/$993E/$97FD` (see `SFX_REACHABILITY.md`).
