# Companion Capture 01 — Sound-Effect Reachability Experiment

This is a **separate experiment** from the 1,205-frame main capture. The ROM was not modified; no code or RAM was patched or poked; all inputs were normal NES controller-port-0 button presses applied through `emu.setInput` in the `inputPolled` callback. Evidence: `experiments\companion-capture-01\sfx\p1-sweep\`, `...\sfx\p2-sweep-interact\`; copies of key raw files in `data/sfx/`; summary in `data/derived/sfx.json`.

---

## 1. Target addresses and verified meanings

Meanings were verified against the existing Phase 4 reconstruction (`docs/phase-4/SEMANTIC_RECONSTRUCTION_REPORT.md` §§4.1, 4.2, 5.4–5.11, 5.14; `docs/phase-4/semantic_model.json`) and checked with static disassembly of the unmodified PRG image. All addresses are given in the canonical five-field form (physical bank; CPU address; bank-relative offset; PRG-ROM offset; file offset = PRG + 0x10).

| Target | Bank | CPU | Bank offset | PRG offset | File offset | Verified meaning (Phase 4 + static code) |
|---|---:|---|---|---|---|---|
| `$F98D` | 15 | `$F98D` | `0x398D` | `0x3F98D` | `0x3F99D` | SFX trigger API. `A` = SFX id (0–20); stores id in `$03D5`, selects channel-state offset `Y = $F9AE[id]` or (if zero) `$F9C3[$03CE]`, then writes id to `$0397,Y` (`$0397/$039B/$039F/$03A3`). |
| `$988F` | 8 | `$988F` | `0x188F` | `0x2188F` | `0x2189F` | SFX override/takeover path entered from `$944A` when `$0397,X` is nonzero and `< >$AB`; saves channel state, writes `$4000,X=0`, loads SFX instrument row `$9C32+8*id`, note/duration from fixed `$FF00/$FF01`, period from `$9B66/$9BC6`, writes channel registers, starts envelope/vibrato/bend, sets `$0397,X=$03A7,X=$AB`. |
| `$993E` | 8 | `$993E` | `0x193E` | `0x2193E` | `0x2194E` | SFX restore path called from `$94C6` when `$0397,X==$AB` and SFX duration `$03A4,X` expired; restores saved instrument/slide/arpeggio/control state. |
| `$9962` | 8 | `$9962` | `0x1962` | `0x21962` | `0x21972` | SFX request reader: `LDA $0301`, `BEQ RTS`, writes `$039B/$0397`. No direct `JSR/JMP` caller found in static scan; reachability unresolved (Phase 4 §5.8/§11 U03/U05). |
| `$97FD` | 8 | `$97FD` | `0x17FD` | `0x217FD` | `0x2180D` | Arpeggio command handler (`0xFD`): splits operand into low nibble `$0314,X` and high nibble `$0345,X`, clears `$0346,X/$0302,X`, sets `$0303,X=1`, jumps back to command loop; playback body at `$96A0-$96DA` steps `$0346,X` and rewrites period. |
| `$975B` | 8 | `$975B` | `0x175B` | `0x2175B` | `0x2176B` | Continuous bend entry/check: `LDA $0304,X; BEQ $97BF`; modes 1/2/3/4 at `$977C/$97A7/$9797/$976C` add/subtract `$0312,X` to period low/high and write `$4002,X/$4003,X`; with `$0304,X==0` only the check/entry is entered. |

Main 1,205-frame capture hit status (raw `data/main/exec_events.ndjson`, `run_meta.json`): `$F98D` 0, `$988F` 0, `$993E` 0, `$9962` 0, `$97FD` 0, `$975B` **1,179 hits** (all bank 8; entry/check only — `$0304` is 0 on all sound-active frames in the main run).

---

## 2. Input scenarios (normal gameplay inputs only)

Both scenarios use the **same prefix as the main capture** first, to reach the same interactive room-0 state:

```text
frames 620-623 start; 820-823 start; 920-923 start; 1000-1003 start; 1060-1140 right
```

Then, in a fresh emulator process for each scenario, controller input continues as follows (complete explicit windows are recorded in `data/sfx/<plan>/run_meta.json` and in the wrappers `scripts\sfx_<plan>.lua`):

| Scenario | Frames | Input design | File |
|---|---:|---|---|
| **p1-sweep** | 1–6000 | 60/120-frame blocks cycling single buttons and combos: right/left, A, B, right+A, right+B, left+A, left+B, up/down with A/B, A+B, up, down, select, right+up+B, right+down+B, etc.; no Start (pause) in the post-1200 phase. | `data/sfx/p1-sweep/`, `scripts/sfx_p1-sweep.lua` |
| **p2-sweep-interact** | 1–11000 | Systematic right-then-left step sweep across the room (24-frame moves alternating walk/jump, 10-frame probes of B/A/up+B/down+B/A+B/up/down/select at each step), followed by long right holds with periodic A/B/up/down/select probes. | `data/sfx/p2-sweep-interact/`, `scripts/sfx_p2-sweep-interact.lua` |

Neither scenario pokes RAM/ROM, loads savestates, changes emulator timing, or uses test-only cheat/dispatch mechanisms. p1 was replayed after the probe script was finalized and reproduced all four event streams (`sfx_hits`, `apu_writes`, `sfx_frame_state`, `sfx_ram_writes`) byte-identically.

---

## 3. Observed hits

| Target | p1-sweep (6000 frames) | p2-sweep-interact (11000 frames) | Physical PRG bank(s) observed |
|---|---:|---:|---|
| `$F98D` | **72** | **51** | fixed bank 15 (hook + all fixed callers); callers also bank 0, bank 13 |
| `$988F` | **49** | **49** | bank 8 (`prg=0x2188F` confirmed in records) |
| `$993E` | **15** | **35** | bank 8 (`prg=0x2193E`) |
| `$9962` | **0** | **0** | — (coverage gap; §5) |
| `$97FD` | **10** | **23** | bank 8 (`prg=0x217FD`) |
| `$975B` | **7,263** | **13,515** | bank 8 (`prg=0x2175B`), 100% bank 8; no other-bank collisions |

### 3.1 `$F98D` triggers, caller attribution and SFX ids

`$F98D` is a fixed-bank `JSR` target; at entry the probe read the 6502 stack (`$0100+SP+1` low, `+2` high), computed `return = pushed+1`, `call_site = return-3`, and resolved the caller's physical bank/PRG offset with `convertAddress(call_site, nesMemory)`. Every observed `call_site` matches an existing `JSR $F98D` site in the static PRG scan (54 sites, Phase 4 §5.11), validating the stack attribution.

p1-sweep (`data/sfx/p1-sweep/sfx_hits.ndjson`; p2 has the same five sites, different counts):

| Call site (five-field) | SFX id (`A`) | p1 hits | p1 frames (sample) | Static context (code context, observed; semantic label inferred) |
|---|---:|---:|---|---|
| bank 0, `$8203`, boff `0x0203`, PRG `0x00203`, file `0x00213` | **9** | 16 | 2159, 2167, 2175, 2183, 2191, 2199, 2207, 2215, 2527…2583 | inside bank-0 routine at `$81F5`: `LDA $A5; CMP #$1C; BNE …; LDA $48; AND #$07; BNE …; LDA #$09; JSR $F98D` — periodic id 9 while `$A5==0x1C` (every 8th frame); triggered by down+B/right movement windows in p1 |
| bank 13, `$B3B8`, boff `0x33B8`, PRG `0x373B8`, file `0x373C8` | **20** | 2 | 1246 (right+A; player Y=110), 1928 (down+A) | inside bank-13 routine `$B360–$B3CB` checking an object's `$1E/$1F` coordinates against player `$A2/$A3` (`CMP #$20`/`#$10`), calling `$D3F4` score builder then `LDA #$14; JSR $F98D` |
| fixed 15, `$EFE4`, boff `0x2FE4`, PRG `0x3EFE4`, file `0x3EFF4` | **20** | 4 | 1981, 3421, 4321, 5701 (first frame of each `select` window) | main loop `$EFCA–$EFE7`: `LDA $0D; AND #$20` (Select bit), `BEQ`, then checks `$F2/$BF/$AA` zero, `LDA #$14; JSR $F98D; JSR $F056` |
| fixed 15, `$F1EC`, boff `0x31EC`, PRG `0x3F1EC`, file `0x3F1FC` | **20** | 4 | 2036, 3475, 4376, 5754 (≈55 frames into the same `select` windows) | routine `$F1C0–$F1FD` loop waiting on Select bit `$0D & 0x20`; after loop: `JSR $D3BD; LDA #$14; JSR $F98D; … JSR $E158; JSR $F883; JSR $C500; JMP $84FE` (room re-init path) |
| fixed 15, `$F3A6`, boff `0x33A6`, PRG `0x3F3A6`, file `0x3F3B6` | **19** | 46 | 1270, 1271(×2), 1272(×2), 1273, 5203…; numerous during movement | inside fixed `$F374` (called from NMI `$D4CD`): when `$F4 != $F3`, moves `$F4` toward `$F3`; on the increment branch sets `$B5=8; LDA #$13; JSR $F98D` |

p2-sweep-interact observed the same five sites/ids: bank0 `$8203` id9 ×16, bank13 `$B3B8` id20 ×1, fixed `$EFE4` id20 ×15, fixed `$F1EC` id20 ×15, fixed `$F3A6` id19 ×4 (`data/sfx/p2-sweep-interact/sfx_hits.ndjson`). Only SFX ids **9, 19 and 20** were observed; the other 18 ids (0–8,10–18) and the other 49 call sites were not reached by these room-0 inputs.

**Channel-slot resolution observed (runtime confirmation of Phase 4 CL15):** `$F98D` writes `$03D5=id` and `$0397,Y=id` (`state_writes`/`sfx_ram_writes`):
- id 9 and id 19 → `$03A3` (offset `Y=$0C`; static table `$F9AE[9]=$0C`, `$F9AE[19]=$0C`);
- id 20 → `$039B` (offset `Y=4`; `$F9AE[20]=0`, so fallback `$F9C3[$03CE]` with song `$0B`: byte `$F9C3[0x0B]=4` from the ROM table `00 00 00 04 ...`).
- The corresponding `$988F` hits show `X=12` for ids 9/19 and `X=4` for id 20, confirming the channel-slot offsets.

### 3.2 `$988F` takeover and `$993E` restore

- First observed id20 event (`data/sfx/p1-sweep/sfx_hits.ndjson`): `F98D` at frame 1246, cycle 37,081,915, caller bank 13 `$B3B8`, `A=20`; then `988F` at frame 1247, cycle 37,106,444, bank 8, `prg=0x2188F`, `a=$988F`, `X=4` (channel offset 4 = `$039B`); then `993E` restore at frame 1263, cycle 37,582,887, bank 8, `prg=0x2193E`, `X=4`.
- **APU writes around the first takeover** (`data/sfx/p1-sweep/apu_writes.ndjson`; callback PCs → effective register/value):
  - frame 1246 (before takeover, normal music driver): `$93D0→$4015=0F`, `$96A0→$4000=10`, `$96A0→$4004=F8`, `$973D→$4006=FA`, `$96A0→$4008=FB`, `$973D→$400A=D5`, `$96A0→$400C=32`, `$973D→$400E=67`.
  - frame 1247 (NMI processes `$039B=$14`, enters `$988F` for X=4): `$989A→$4004=00` (silence), `$98D6→$4007=00`, `$98E2→$4006=3F`, `$98ED→$4005=00`, `$990A→$4004=BE` (SFX control byte), then `$96A0→$4004=BE`, `$9708→$4006=8F` (vibrato add), and normal channel writes for X=8/12. These are exactly the store sites/structure reconstructed statically in Phase 4 §5.6 (`$988F–$993D`), now observed at runtime.
  - frames 1248–1257: envelope decay on `$4004` (`BD,BC,BB,BA,B9,B8,B7,B6`) with `$0393` decrementing `08→00`; RAM `$039B` remains `$AB` while active.
  - frame 1263: `$993E` restore hit; RAM `$039B` cleared to `00` by `$94C6`; subsequent APU writes include `$95C8/$95D4/$95DF/$95FC` note-setup writes to `$4007/$4006/$4005/$4004` and `$400B/$400A/$4009/$4008`, `$400F/$400E/$400D/$400C`.
- **Channel state at hit snapshots** (`data/sfx/p1-sweep/snapshots/state_1246.json`, `state_1247.json`; full set in experiment dir):
  - frame 1246: square2 duty 3, timer.period 1525, realPeriod 762, envelope.volume 8, envelope.counter 2, lengthCounter 0; noise timer.period 159, envelope.volume 2; triangle timer.period 213, linearCounter 123.
  - frame 1247: square2 duty 2, timer.period 287, realPeriod 143, envelope.volume 14, counter 1; noise timer.period 379, envelope.volume 1. This is a direct state change of the targeted channel (offset 4/pulse2) as the SFX takeover starts; the SFX channel is isolated from the other channels' state except for the common frame sequencer.
- p1 had 49 `$988F` hits and 15 `$993E` restores; p2 had 49 and 35. Not every `$F98D` call produced a new takeover `$988F` in the same/next NMI (e.g. repeated id triggers while a slot is already active or overwritten before the next NMI); the raw hit streams record the exact pairing.

### 3.3 `$97FD` arpeggio path

- First p1 hit: frame **3621**, cycle 107,805,244, bank 8, `prg=0x217FD`, `A=$41`; subsequent hits at frames 3733, 3782, 3845, 3957, 4069, 4181, 4230, 4293, 4408 (10 hits; p2 23 hits from frame 3625 to 10978). These occur during extended room-0 gameplay across several different input windows, not only one button window; the spacing is consistent with pattern data containing the `$FD` arpeggio command reached after ~3,000 frames of the room song (Phase 4 reported `0xFD` occurs in patterns not reached in the first 1,200 frames). We did not decode the exact song/pattern index reached at frame 3621 from this capture; the input-window correlation is recorded in `sfx_frame_state.ndjson`/`run_meta.json` and the command-effect evidence below.
- **Observed command effect** (`data/sfx/p1-sweep/sfx_ram_writes.ndjson` at frame 3621): PC `$94ED` `$0304=00`; PC `$9803` `$0314=01`; PC `$980D` `$0345=04`; PC `$9812` `$0346=00`; `$0302=00`; `$0303=01`. Playback body executes at PC `$96D8` (`$0346` increments 00→01→02→03… on frames 3622–3625).
- **APU writes around the hit** (`apu_writes.ndjson`):
  - frame 3621 (note setup/other channels): `$95C8→$4003=00`, `$95D4→$4002=8E`, `$95DF→$4001=00`, `$95FC→$4000=3E`; `$95C8→$4007=03`, `$95D4→$4006=57`, `$95DF→$4005=00`, `$95FC→$4004=FD`; triangle/noise setup writes.
  - frame 3622 (arpeggio stepping): `$96A0→$4000=3D`, **`$96CF→$4002=8E`**, **`$96D5→$4003=00`**; frame 3623 `$4002=6A`; frame 3624 `$4002=54`. The arpeggio body modifies the pulse-1 period low byte while the note is held.
- **Channel state snapshots** (`data/sfx/p1-sweep/snapshots/state_3621..3624.json`): square1 timer.period / realPeriod changes `285/142 → 285/142 → 213/106`, and later snapshots show `213/106` (3631) and `143/71` (3651), while square2 period ~1711–1715 and triangle ~213–215 stay roughly stable; square1 envelope volume 14→13→12→4 over frames 3621–3631. This is direct runtime evidence of the arpeggio period modulation that Phase 4 had marked static-only/unexercised.
- p1's 10 `$97FD` hits and p2's 23 were all in physical bank 8.

### 3.4 `$975B` bend entry

- Runtime hits: 1,179 in main, 7,263 in p1, 13,515 in p2; **all** resolved to physical bank 8 (`b=8`, `prg=0x2175B`). The hook is at the entry/check instruction `$975B LDA $0304,X; $975E BEQ $97BF`; this instruction is reached during normal channel passes (e.g. first p1 hit frame 341, cycle 10,123,554, `A=0,X=4,Y=0,SP=242`).
- **The bend arithmetic branches were not executed in the tested runs:**
  - In the main run all writes to `$0304` in sound-active frames are 0; the 22 non-zero `$0304` writes in p1 occur only on frames 34–58 during the bank-12 logo screen (page-3 sprite-buffer reuse, before the sound driver starts at frame 341). In p1/p2 after frame 341 `$0304` writes are 0.
  - Zero APU writes occurred at the bend-body store PCs `$9776/$9786/$9791/$97A1/$97B1/$97BC` in both SFX runs (`data/derived/sfx.json` `bend_body_apu_writes = 0`).
  - Phase 4 static scan found zero occurrences of bend-mode commands `0xFB/0xFC` across all 138 decoded patterns, consistent with these runtime observations. Condition needed to exercise the arithmetic: `$0304,X` nonzero (a `$FB`/`$FC` command or other writer; not reached by the ROM's played music in these runs).
- Therefore `$975B` as an address is **reached** (entry/check), but the previously unexercised bend arithmetic body remains unobserved; this refines rather than contradicts Phase 4's “only 5 check bytes” statement.

---

## 4. Coverage gaps

### 4.1 `$9962` (SFX request reader) — still unobserved

- **0 hits** in the main 1,205-frame run, p1-sweep (6,000 frames) and p2-sweep-interact (11,000 frames), and cumulative CDL code flag remains `0x00` at bank-8 `$9962` (`analysis/cdl_cumulative_main_plus_sfx.cdl`; see `data/derived/cdl.json`).
- `$0301` (the byte read by `$9962`) is written only 25 times, all in frames 34–292 (bank-12 logo/title code and fixed `$EE93`; PCs `$B7D3`, `$B530`, `$EE93`), never after sound start or during gameplay in all three runs. This matches Phase 4's finding that `$0301` writes are logo sprite-buffer reuse and that no direct `JSR/JMP $9962` exists in the PRG.
- **Coverage gap statement:** `$9962` was not exercised under the tested normal inputs in room 0. This is **not** a claim that the address is unreachable. Conditions that would be required to observe it are either (a) an indirect dispatch/jump into bank-8 `$9962` not present in the static direct-call scan, or (b) game code writing a request number to `$0301` during some gameplay/screen event; neither was observed. Other rooms/screens/items and longer sessions were not exhausted; the 54 `$F98D` call sites include 49 sites not reached in these scenarios (banks 1, 9, 10, 11, 12, 14, 15, and other bank-0/13 sites), so broader gameplay coverage could still trigger additional SFX ids and possibly `$9962`.

### 4.2 Other limitations

- Only room 0 was explored; inputs were deterministic normal button sequences without save-state replay or tool-assisted RAM inspection during the run (snapshots were taken off-line at hit frames only).
- `$988F`/`$993E` were observed for SFX ids 9/19/20 only; ids 0–8, 10–18 and their instrument rows (`$9C32+8*id`) were not exercised.
- APU state snapshots were taken at the first/offset frames after hit events (`sfx_probe.lua` `snapAfter = {0,1,2,3,5,10,20,30,60}`), not every frame via `getState`; the full APU write stream is complete for all frames, and selected sound RAM (`sfx_frame_state.ndjson`) is per-frame.
- The `$975B` hook records entry/check hits only; the arithmetic branch addresses are not separately hooked, but their absence is established by zero `$0304` enable and zero writes at bend-body APU store PCs.

---

## 5. Conclusion of the SFX experiment

- **Reached and runtime-observed:** `$F98D` (72 p1 / 51 p2 calls; ids 9, 19, 20; caller banks 0, 13, 15), `$988F` (49/49 takeovers; bank 8), `$993E` (15/35 restores; bank 8), `$97FD` (10/23 arpeggio commands; bank 8), `$975B` entry/check (7,263/13,515; bank 8, body not entered).
- **Not reached:** `$9962` (0 hits; `$0301` never written outside logo frames 34–292); bend arithmetic body (`$977C/$97A7/$9797/$976C`) and other SFX ids/call sites.
- This experiment converts the Phase 4 SFX override/restore and arpeggio handler claims from static-only to runtime-observed for the reached paths, while preserving the explicit coverage gap for `$9962` and untested events. It does not claim that zero hits imply unreachability.
