# Companion Capture 01 — Cross-Emulator Comparison (MesenCE vs FCEUX)

MesenCE side: new `companion-capture-01` run A (run B byte-identical; third run byte-identical). FCEUX side: existing artifacts read **read-only** — no FCEUX run was started and no FCEUX output was modified:
`C:\Leonov\rom-inspector\output\analysis-run-v2\traces\` (`ram_frame_*.bin`, `chr_pattern_frame_*.bin`, `nametable_frame_*.bin`, `palette_frame_*.bin`, `runtime_state.txt`, `cpu_trace_frame_0901.txt`, `cpu_trace_frame_1061.txt`), `output\analysis-run-v2\traces\bank_trace_events.ndjson`, `output\phase-3a-external-tools\cdl\dizzy_session.cdl`, and Phase 4/5 documents. Both emulators ran the same ROM SHA-256 `6bc07e1f…`; MesenCE used the identical input windows (620–623/820–823/920–923/1000–1003 Start; 1060–1140 Right).

---

## 1. Snapshot agreement at checkpoints 240 / 600 / 960 / 1200

Byte differences between MesenCE `runs/run-a/snapshots/*` and FCEUX `output/analysis-run-v2/traces/*`:

| Frame | RAM (2,048 B) | CHR-RAM (8,192 B) | Nametable PPU view (4,096 B) | Palette (32 B) |
|---:|---:|---:|---:|---:|
| 240 | 757 differ | 2,840 differ | **0** | **0** |
| 600 | 121 differ | **0** | **0** | 1 differ (index `0x1E`) |
| 960 | 99 differ | **0** | **0** | **0** |
| 1200 | 108 differ | **0** | **0** | **0** |

- **OBSERVED-RUNTIME / CROSS-EMULATOR:** frame-960 CHR-RAM and nametable snapshots are byte-identical to the existing FCEUX captures used for Phase 5 validation (and identical to the previous MesenCE probe5 snapshots at all four frames). Frame-960 `$3F00-$3F0F` equals the `$DB-$EA` shadow and Phase 5's reconstruction; FCEUX `$3F10-$3F1F` is identical to MesenCE at 960/1200, so the five dynamic sprite-palette entries and the frame-960 nametable residuals are reproduced by both emulators.
- **RAM differences are concentrated in housekeeping/scratch**, not gameplay state: e.g. frame 600: 11 zero-page bytes, 79 bytes in stack/queue page `$0100`, 16 OAM-shadow bytes, 15 page-3 bytes; frame 960: 9/68/16/6; frame 1200: 10/68/20/6 (+4 other). The largest single contributor is uninitialized/stack/queue residue (`FF` vs `00`; MesenCE logs uninitialized reads `$00FF,$0016,$07FE,$07FF` at boot). Key Phase 4/5 fields (`$93,$9C/$9D,$4A/$4B,$50-$57,$5E/$5F,$1B,$BD/$BE,$CD/$CE,$DB-$EA,$03CE/$03CF/$03D0,$0332,$0300`, etc.) match at 600/960/1200 except:
  - `$0333` at frame 600: MesenCE `01`, FCEUX `02` (investigated in `APU_WRITE_ANALYSIS.md` §3);
  - `$48` (NMI handler `INC $48` counter): MesenCE vs FCEUX `$2A` vs `$2E` at 600, `$16` vs `$1A` at 960, `$DE` vs `$E2` at 1200 — a constant +4 NMI increments in FCEUX, indicating a boot/title NMI-enable timing difference, not gameplay divergence.
- **Frame-240 CHR-RAM** still differs by 2,840 bytes (first bytes at `$09D4…`), while nametable/palette are identical; by frame 600 CHR-RAM is byte-identical and remains so. This reproduces the previously documented logo/title update-timing difference; not investigated further here.
- **Frame-600 palette index `0x1E`:** MesenCE `0x38`, FCEUX `0x30` (title-screen palette animation phase; `palette.json`). Not a gameplay palette difference: frames 960/1200 palettes match exactly.

---

## 2. Execution timeline, bank transitions and one-frame differences

### 2.1 Observed absolute CPU-cycle anchors

CPU cycle counts are each emulator's own counter (MesenCE `cpu.cycleCount`, FCEUX `debugger.getcyclescount()`); their origin differs by ~7 cycles at boot.

| Event | FCEUX frame / cycle | MesenCE frame / cycle | MesenCE − FCEUX cycles | Note |
|---|---|---|---|---|
| Boot mapper write `$FFF0←04` (`$EE39`) | f1 / 33 | f1 / 40 | +7 | cycle-counter origin offset |
| Logo `$B500` first execute/watch | f20 / 583,402 | f20 / 583,407 | +5 | same absolute time; same label |
| Title transition `$EE83 C00A←0` | f292 / 8,670,117 | f292 / 8,667,620 | −2,497 | MesenCE ~0.08 frame earlier |
| Title `$EEB8 C013←09` | f292 / 8,690,017 | f292 / 8,687,520 | −2,497 | same sub-frame offset |
| `$EEC0 C00A←0` (title wait complete) | f298 / 8,844,994 | f304 / 9,021,176 | **+176,182 (≈5.92 frames)** | MesenCE takes ~6 more frames in this title-screen wait; biggest timing divergence |
| `$EEEA C016←0C` (title/menu entry) | f301 / 8,957,258 | f307 / 9,133,441 | +176,183 | same ~6-frame offset |
| First sound dispatch `$C012←8` at `$D4F6` | **f335** / 9,946,863 | **f341** / 10,123,055 | **+176,192 (≈5.92 frames)** | FCEUX enters sound-active title state ~6 frames earlier; MesenCE also has no dispatch on frame 342 |
| Start→intro `$C012←8` at `$EF2B` | f619 / 18,429,688 | f620 / 18,456,982 | +27,294 (≈0.92 frame) | input/frame-phase offset; labels +1 |
| Room load `$C00B←1` at `$C505` | f844 / 25,106,499 | f845 / 25,133,806 | +27,307 | same ~0.92-frame offset |
| `$C674 C00A←0` first | f847 / 25,197,925 | f848 / 25,225,306 | +27,381 | second-room pass |
| Per-frame renderer `$C012←8` at `$CFE4` | f858 / 25,532,544 | f859 / 25,559,851 | +27,307 | `$80E7` first execute cycle 25,559,862 (MesenCE) |

**Why these offsets exist (interpretation):**

1. **Frame labels differ by convention/phase by up to one.** Our `frame` counter equals `getState().frameCount` at `endFrame` and labels snapshots identically to FCEUX snapshot labels; events inside the vblank/NMI after `endFrame(N-1)` carry our label N. FCEUX's Lua callbacks during its iteration N see `emu.framecount()` one lower (e.g. trace file `cpu_trace_frame_0901.txt` contains lines labelled frame `900`; `cpu_trace_bankaware_frame_0022.txt` is from input frame 22 and lines label 19–22 during the window). The previous MesenCE probe5 used a 0-based endFrame counter, so its reference anchors (`B500` 19, `$93A2` 340, `$EF2B`/`$C500`/`$C6AC`/`$80E7` 619/844/847/858) are one less than the new labels (20, 341, 620, 845, 848, 859). This is a label convention, not a changed capture.
2. **A real (~6-frame) state-timing difference exists at the title screen.** Between `$EEB8` (frame 292) and `$EEC0`, MesenCE spends ~6 frames more in the title-screen wait than FCEUX (`+176,182` cycles), so FCEUX enters the sound-active title state and starts its NMI music dispatch ~6 frames earlier in absolute time. This is not explained by frame labels (both events are on the same frame 292 at the start; the delta appears between them).
3. **Later anchors differ by ~0.92 frame (~27.3k cycles), not ~6 frames.** The fixed input schedule at frame 620 triggers the Start transition in both emulators at nearly the same absolute time (title screen is input-driven; MesenCE's title-screen state lag did not delay input acceptance by 6 frames). MesenCE's transition/room-load events are consistently +27.3k cycles (~0.92 frame) later than FCEUX, consistent with controller-poll/frame-boundary and sub-frame phase differences (MesenCE applies input in `inputPolled` at scanline 241; FCEUX applies `joypad.set` before `frameadvance`). The residual 0.08-frame variation (`+27,294` to `+27,381`) reflects additional sub-frame execution differences.
4. **Sound-driver start / frame 342:** MesenCE `D4E9`/`D50B`/`$93A2` run on 864 frames (341–1205; missing 342) while FCEUX logs 865 `$C012←8` writes at `pc_sampled $D4F6` over frames 335–1199 (the FCEUX capture ended at iteration 1200). The skipped MesenCE frame 342 is a real one-frame dispatch gap: `$D427` NMI handler ran on frame 342, but the `$D4E9` tail did not reach `D50B`; it is one contributor to the tempo-counter phase difference (see `APU_WRITE_ANALYSIS.md` §3.2).
5. **Bank transitions agree in sequence and physical resolution:** all 11,744 MesenCE mapper writes are to `$C00A-$FFF1` (0 to `$8000-$BFFF`), values `00–0D` plus boot `04/DF`; bank-after sampled via `convertAddress` equals `value mod 16` for every write (0 mismatches), and the 11,222 bank transitions include the same choreography as FCEUX: boot `04→15→0→11→12` at frames 1/20, title `12→0→9→7→…→12/13` at 292–308, bank 8 dispatch at 341+, `$EF2B` bank 8 at 620, `$C505`/`$C90E`/`$D51D` room-load pairs at 845–848, `$C674` bank-0 switches at 848, bank-3 copies at 857, per-frame `$CFE4` bank 8 from 859 (347 writes). MesenCE frame labels are 0–1 higher than FCEUX's callback labels at these anchors because of the frame-boundary convention above.

### 2.2 Function-entry anchors and coverage

MesenCE exec hooks (all resolved through `convertAddress` for switchable addresses; `data/main/exec_events.ndjson`, `data/derived/mapper_exec_summary.json`):

| Event | MesenCE result | Existing FCEUX / Phase 4-5 reference | Comment |
|---|---|---|---|
| `$B500` logo (bank 12) | 1 hit frame 20, bank 12, `prg=0x33500` | watchpoint frame 20 | match |
| `$93A2` sound driver (bank 8) | 864 hits frames 341–1205, bank 8, `prg=0x213A2` | `$D50B`/`$93A2` first around frame 340 (probe5 0-based) | +1 label convention; FCEUX absolute start ~6 frames earlier (title-state timing) |
| `$D50B`/`$D4E9` NMI sound tail | 864 hits frames 341–1205; missing 342 | every-frame NMI dispatch in FCEUX | one skipped frame 342 in MesenCE |
| `$92AA` intro (bank 8) | 1 hit frame 620, bank 8, `prg=0x212AA` | watchpoint `$92B2` frame 619 (probe5/FCEUX) | +1 label convention |
| `$C500` room load (fixed) | 1 hit frame 845; mapper `$C00B←1` at `$C505` frame 845 | frame 844 | +1 label; absolute +27,307 cycles |
| `$C6AC` marker (fixed) | 1 hit frame 848 | frame 847 | +1 label |
| `$80E7` per-frame renderer (bank 8) | 347 frames, hits 705,577, first frame 859, bank 8, `prg=0x200E7` | frame 858 (probe5/FCEUX) | +1 label; exact aggregate count expected |
| `$90F9`/`$904D` PAL variants | 0 hits | CDL 0 | `$EB=0` NTSC path only |
| `$C713` exit scan, `$83E9` room commit | 0 hits | CDL 0 | no room exit exercised |
| `$DE1C`/`$DEBF`/`$FA45`/`$FA94` | 18 / 27 / 3 / 4 hits; frames 20–858 | CDL code; Phase 5 derived decode | full runtime call counts added |
| `$F98D/$988F/$993E/$9962/$97FD/$975B` | 0 / 0 / 0 / 0 / 0 / 1,179 (check entry) | SFX paths 0 in FCEUX CDL except `$975B` static check | separate SFX experiment reaches 5 of 6 (see `SFX_REACHABILITY.md`); `$9962` remains unobserved |

All switchable exec hooks in the main run resolved to the expected physical bank where applicable (e.g. `$92AA`/`$93A2`/`$80E7` bank 8; `$BDD6` bank 1; `$8444/$882D/$888D/$8920` bank 0; `$B500` bank 12). `$8001` is the dual-bank address: 229,312 bank-8 hits (curtain wait loop, frames 668–821) plus **one** bank-0 hit at frame 821 (`prg=0x00001`), confirming the two distinct routines without aliasing.

### 2.3 APU dense-trace agreement (see `APU_WRITE_ANALYSIS.md` §4)

- FCEUX `cpu_trace_frame_0901.txt` (label 900) driver write sequence (`$93CD/$969D/$973A...`) is **identical in store PC, effective register and value** to MesenCE frame 901; FCEUX `cpu_trace_frame_1061.txt` (label 1060) matches MesenCE frame 1061 identically (7 writes each). Cycle offset is +27,306 (~0.92 frame), the same input/phase offset as the room anchors.
- Unshifted labels show one-frame envelope/vibrato value differences (`F7/F8`, `57/58`, `D4/D5`), consistent with the event-label/NMI boundary offset rather than a different register semantics.
- Tempo counter `$0333`: full MesenCE per-frame series is deterministic and follows a 7-active-call countdown (`DEC $94A2`, reload 6 at `$94AA`), freezing during intro idle (frames 621–845) and pause (921–1000). At the FCEUX snapshot-600 cycle (`17,838,521`), MesenCE is also still at value 2 (its frame-600 DEC occurs at `17,838,706`); FCEUX snapshot 600 (`2`) is taken before its frame-600 NMI/DEC, MesenCE `EndFrame(600)` (`1`) after its frame-600 DEC. See `APU_WRITE_ANALYSIS.md` §3 for the complete count/phase evidence and the bounded inference about FCEUX's unsampled frames.

---

## 3. CDL / code-coverage comparison

Clean main-session-only MesenCE CDL (`analysis/cdl_main_only.cdl`, SHA-256 `5d85d1dca7b1a6ff4e0ee20eab9475fc044fceac8d5a61e47760a79b2b0f6a1c`, from the third identical main run) vs existing FCEUX `dizzy_session.cdl` (read-only; SHA-256 `cb253b85…`):

| Bank | MesenCE code / data bytes | FCEUX code / data bytes |
|---:|---:|---:|
| 0 | 1,813 / 63 | 1,813 / 63 |
| 1 | 468 / 124 | 468 / 124 |
| 2 | 0 / 78 | 0 / 78 |
| 3 | 0 / 62 | 0 / 62 |
| 5 | 0 / 776 | 0 / 776 |
| 7 | 0 / 6,288 | 0 / 6,288 |
| 8 | 1,687 / 3,808 | 1,687 / 3,808 |
| 9 | 89 / 1,426 | 89 / 1,426 |
| 11 | 63 / 224 | 63 / 224 |
| 12 | 2,384 / 3,180 | 2,379 / 3,199 |
| 13 | 108 / 1,928 | 108 / 1,928 |
| 15 | 4,394 / 1,372 | 4,394 / 1,375 |
| **Total** | **11,006 code / 19,329 data** | **11,001 code / 19,351 data** |

Code set comparison: common 11,001; MesenCE-only **5** (bank 12); FCEUX-only **0**. Differences are confined to bank 12 code/data and bank 15 data (consistent with the title-phase timing/coverage difference and the RAM-init/scratch differences). SFX target code flags in the main-only CDL: `$975B` `0x05` (code + jump target) in MesenCE vs `0x01` in FCEUX; `$988F,$993E,$9962,$97FD,$F98D` all `0x00` in both. After the separate SFX experiment runs (same emulator runtime, cumulative CDL `analysis/cdl_cumulative_main_plus_sfx.cdl`, SHA-256 `27b959a7…`), code coverage expands (e.g. bank 0 2,685, bank 8 2,111, bank 13 156, bank 15 6,131) and SFX target flags become `$988F=0x05`, `$993E=0x09`, `$97FD=0x05`, `$F98D=0x09`, while `$9962` remains `0x00` — independent corroboration of the SFX reachability results. This cumulative file mixes main + both SFX scenarios and is labelled accordingly; the main-session-only comparison uses the clean third-run CDL.

---

## 4. Reproducibility and instrumentation impact

- **Main capture:** run A vs run B byte-identical for every NDJSON/raw file and all snapshot files (`reproducibility.json`: 10/10 streams identical, all snapshots identical; `run_meta` differs only in `run_id` and elapsed CPU time). A third independent run reproduced the raw streams byte-for-byte and yielded the clean CDL above.
- **SFX experiment:** p1-sweep replayed after the probe script was finalized; `sfx_hits`, `apu_writes`, `sfx_frame_state` and `sfx_ram_writes` were byte-identical. p2 hit counts matched the previous execution.
- **Instrumentation impact:** full capture wall time 3.34 s vs minimal control 1.77 s (+1.6 s, ≈1.9×); no watchdog timeouts, no Lua errors, no truncation. State/output determinism and snapshot equality with the previous probe5 (which used far less instrumentation) demonstrate that the capture callbacks did not perturb emulation state. The only “missing” events are intentional filters/aggregations documented in `CAPTURE_METHODOLOGY.md` §5.

---

## 5. What MesenCE adds beyond the FCEUX baseline (measured in this capture)

1. **Exact PPU write stream (69,132 writes with CPU PC and value):** attributes the six HUD cells to `$D336/$D3F4/$D37C` queued via `$DA5A` and flushed at `$DAB8` (caller `$851B` from bank-0 `$8444` at frame 857; earlier calls at 830/844 from `$C19F`→`$D336`), attributes the five dynamic sprite-palette entries to the bank-0 record at `$BDD9` queued at `$BDE8-$BDEC` and flushed by NMI (`$D450→$DA92`), and attributes every CHR-RAM byte to `$DEBF`, `$FA94`, or the `$92AA` clear loop.
2. **Exact CHR write ordering/overwrites:** 31 logical loader/clear sessions (33 raw clear chunks before merging), repeated `$DE1C(0..3)`/`$DE1C(4)`/`$DE1C(6)` loads, and new evidence correcting the Phase 5 report's `$92AA` clear target (`$0000–$0FFF`, not `$2000–$2FFF`), the Room-list-4 end address (`$0C8F`, not `$0B8F`), and the origin of the 576 uncovered bytes (544 zeros from the clear vs 32 bytes of transition font data).
3. **APU write stream plus channel state:** 10,314 register writes with PC/cycle, full `apu.*` snapshots at 240/600/960/1200, per-frame `$0333`/`$0324` series, pause/idle-path evidence, exact 7-write agreement with FCEUX dense traces at matched frames, and the snapshot-phase explanation of the frame-600 `$0333` difference.
4. **SFX reachability:** runtime observation of `$F98D` (ids 9/19/20; caller banks 0/13/15), `$988F`, `$993E`, `$97FD` arpeggio, and the `$975B` entry/check; explicit coverage gap for `$9962` and bend arithmetic.
5. **Hardware-truth bank resolution:** every mapper write's post-bank resolved via `convertAddress` (0 mismatches vs `value mod 16`), all 11,744 writes confined to `$C00A-$FFF1`; dual-bank `$8001` disambiguated (229,312 bank-8 + 1 bank-0).
6. **Unbroken per-frame RAM** (2,048 B × 1,205) and per-frame selected state, plus complete untruncated event streams, enabling direct CPU-side attribution that FCEUX's 4 snapshots and bounded 2,000-instruction windows could not provide.

**Confidence assessment:**
- **Strong (OBSERVED-RUNTIME + CROSS-EMULATOR):** PPU/HUD/palette/CHR output equality at frames 600/960/1200; CHR and nametable byte equality; key RAM fields; mapper bank transitions and physical bank resolution; SFX/arpeggio hits; tempo mechanics in MesenCE.
- **Inferred with explicit caveat:** FCEUX's complete per-frame `$0333` series outside the sampled snapshots/dense windows; root cause of the ~6-frame title-screen wait difference (not decomposed in this experiment; candidates include emulator timing/PPU alignment and RAM-init differences, but the observed consequence is measured directly); semantic names for score/life HUD tiles and SFX id meanings (code context + UI/screenshot inference).
- **Unresolved:** `$9962` reachability and bend arithmetic under other gameplay/rooms; `$92AA` D98B clear details in Phase 5's model (new evidence only; Phase 5 model not modified); hardware correctness cannot be concluded from two emulators agreeing.

No existing FCEUX, Phase 4/5, ROM, Ghidra or original MesenCE artifact was modified; all new MesenCE evidence lives under `C:\Leonov\mesence-recon\experiments\companion-capture-01\` and new repository files only under `docs\mesence-reconnaissance\companion-capture-01\`.
