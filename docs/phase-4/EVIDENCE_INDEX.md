# Evidence Index — Phase 4 Semantic Reconstruction Pilot

Subsystem: **Bank-8 APU music / sound-effect driver** of *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)* (mapper 71 submapper 0).

This index lists the exact artifacts, addresses, trace slices, CDL offsets and RAM fields used to reach every conclusion in `SEMANTIC_RECONSTRUCTION_REPORT.md` and `semantic_model.json`, so another analyst can reproduce the reasoning without repeating the initial discovery work.

---

## 0. Integrity statement and method

- **No existing source, configuration or analysis content was modified**: no source code, mapper profile/address model, Ghidra program/project content, Ghidra MCP configuration, ROM, FCEUX installation, or previous output run. (Only exception to byte-for-byte untouched metadata: two Ghidra project index files had their mtimes refreshed by the read-only MCP open; their bytes are identical to the existing `.bak` backups — see the read-only Ghidra bullet below and report §11 I11.)
- All artifacts below are **pre-existing** in `output/analysis-run/`, `output/analysis-run-v2/`, `output/phase-1.5-scratch/`, `output/phase-2-work/`, `output/phase-3a-external-tools/` and `docs/phase-1.5/`, `docs/phase-3a/`.
- New files are limited to `docs/phase-4/` (`SEMANTIC_RECONSTRUCTION_REPORT.md`, `semantic_model.json`, `EVIDENCE_INDEX.md`).
- Static analysis used only the existing Python modules (`src/rom_inspector/cpu6502.py` for byte-level 6502 decoding; `src/rom_inspector/cdl.py` flag semantics) plus one-off in-memory scripts (no files added to `src/` or `tests/`).
- A **read-only** Ghidra MCP backend was started against the existing saved project `output/analysis-run-v2/ghidra/projects/ROMInspectorBankAware_6bc07e1f` using the existing script `src/rom_inspector/ghidra_scripts/StartGhidraMcpBackend.java` with `-noanalysis -readOnly`; it was stopped afterwards with the stop-file mechanism. Logs were written only to the OS temp directory, not to the repository. No project/library program data was changed. **Documented side effect:** the read-only project open refreshed `ROMInspectorBankAware_6bc07e1f.rep/idata/~index.dat` and `versioned/~index.dat`; both are byte-identical to the pre-existing `~index.bak` files in the same directories (verified `cmp -s`), and no other project file has a new timestamp. Only those two index files' mtimes updated; project content is unchanged (see report §11 I11).

Reproducibility commands (run from repository root, Python 3.13 environment already present):

```powershell
# 1. Verify ROM unchanged
Get-FileHash -Algorithm SHA256 "input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
# expected 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05

# 2. Verify CDL and key artifacts
Get-FileHash -Algorithm SHA256 "output\phase-3a-external-tools\cdl\dizzy_session.cdl"
# expected cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918
```

For table/stream validation, the PRG image used was `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` (SHA-256 `63db32ac...`, 262,144 bytes, identical to the PRG bytes of the input ROM). Byte address math:

- Switchable banks 0–14: `bank_offset = cpu - 0x8000; prg_offset = bank * 0x4000 + bank_offset; file_offset = 0x10 + prg_offset`.
- Fixed bank 15: `bank_offset = cpu - 0xC000; prg_offset = 0x3C000 + bank_offset; file_offset = 0x10 + prg_offset`.

---

## 1. Primary evidence artifacts

| Ref | Path | Role / key contents | SHA-256 (where computed) |
|---|---|---|---|
| EV01 | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | Target ROM, 262,160 B (16-byte NES 2.0 header + 256 KiB PRG) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| EV02 | `output/phase-3a-external-tools/cdl-integration-run/bank_map.json` | Canonical five-field address model + mapper 71 profile; schema `rom-inspector-address-model/1` | `34c38093f9662086940f97096b8b4be59aa7868228c56f21199459523740de5e` |
| EV03 | `output/phase-3a-external-tools/cdl-integration-run/cross_bank_resolution.json` | Static bank-state propagation; sites S001–S021; S003/S009/S010 etc. | `2dc927e8b57e66b39074936dbcfc6a2e8c3151c0354072b7d1e49b88f877f15e` |
| EV04 | `output/analysis-run-v2/ghidra/export/ghidra_bank_functions.json` | Script-time overlay functions (merged `bank08_FUN_93a2` 0x93A2–0x993D; `bank08_FUN_92aa`; etc.) | `c0ce8a5bcb7ad84d72ed25e509297eb92c6bbfa6703af3b0d90c9dfe90fa2bbf` |
| EV05 | `output/analysis-run-v2/ghidra/export/decompile_bank08_FUN_93a2.c` | Ghidra decompilation of bank-8 driver (stack-game artifacts noted) | `ee9cb02f192bf858d711e4bf3d835ed0e51ba9a4f668663028e4b04950ae5593` |
| EV06 | `output/analysis-run-v2/ghidra/export/decompile_bank08_FUN_92aa.c` | Ghidra decompilation of bank-8 transition routine $92AA | `bae9bbfbe53cd48f5a1120094d18d4afadb3681c3fffeff94b32ad2e9608566d` |
| EV07 | `output/analysis-run-v2/ghidra/export/decompile_FUN_d427_after.c` | Ghidra decompilation of fixed-bank NMI handler FUN_d427 | `8a3d80c2d92161b59bd5c668498183562ca9b68207dcfa733c95a1c4ac480491` |
| EV08 | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144-byte PRG image used for byte disassembly/table decode | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| EV09 | `output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson` | 56,846 events: 45,213 EXEC, 11,581 mapper_write, 52 watchpoint; active_bank/cycle/registers/opcodes | `1f24a5d585f75141f89600131dbb536f2c39afd2eb70d11f4b2e111d999f98b3` |
| EV10 | `output/phase-3a-external-tools/cdl-integration-run/traces/cross_bank_runtime_evidence.json` | Per-site static/dynamic join; runtime verification of bank11/bank12/bank8 targets | `08ee03e06e279c490dc3a2d89814a689814dc59df0819c714f60d13eb934b41f` |
| EV11 | `output/phase-3a-external-tools/cdl-integration-run/traces/runtime_state.json` | Register snapshots, mapper writes, input windows, PPU/IO counters | `b8e06a53eb49809643a550e09e4a1fc68cad88d73a4c6d92012e56609615405c` |
| EV12 | `output/phase-3a-external-tools/cdl-integration-run/traces/ram_frame_0240.bin`, `..._0600.bin`, `..._0960.bin`, `..._1200.bin` | 2,048-byte CPU RAM snapshots | 0240 `9d0511613c04cd7c042ae2fc4807126f0c21c5a0e5c44be29f24e895da7ecbb6`; 0600 `fac5f4803e3b2a7f7470396d47a0512a8db87c2cbc4fa8a3dd0b6f6769757c2b`; 0960 `2334eb15afe179f7854def794baec8365ae5dd50408ac2e504bb05d5e99a65d3`; 1200 `00fefb5abf5856abd4127ae25c0ef66fd6ac7f057540d1610d50416e25849f8f` |
| EV13 | `output/phase-3a-external-tools/cdl/dizzy_session.cdl` + `output/phase-3a-external-tools/cdl-integration-run/cdl_analysis.json` | Original CDL capture and canonical analysis; per-bank code/data totals; trace join | CDL `cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918`; analysis `f9c5a2c9fdb667402bd02b0a81b7d22625ff5c84847cfbfff75257473a9199e9` |
| EV14 | `output/phase-3a-external-tools/cdl/capture_log.txt`, `cdl_capture.lua` | CDL session parameters (1200 frames; Start windows 620-623, 820-823, 920-923, 1000-1003; Right 1060-1140) | — |
| EV15 | `output/phase-3a-external-tools/cdl-integration-run/disassembly/fixed_bank_recursive.asm` | Recursive-descent fixed-bank disassembly (NMI, controller, bank table $C00A) | — |
| EV16 | `output/analysis-run-v2/ghidra/export/ghidra_bank_sites.json` | Ghidra overlay per-site records and bank-qualified target addresses | — |
| EV17 | `output/analysis-run-v2/ghidra/mcp/mcp_verification.md` / `.json` | Phase 2 MCP verification (verified_with_notes) of overlays | — |
| EV18 | `output/analysis-run/gameplay_findings.json` | PoC findings G1–G15 and screenshot timeline; used only for screen context (title, intro, hut, Right movement) | — |
| EV19 | `PHASE_2_FINAL_REPORT.md` | Phase 2 bank-aware design and results | — |
| EV20 | `docs/phase-3a/EXTERNAL_TOOLS_EVALUATION.md`, `docs/phase-3a/CHECKPOINT_A_INVESTIGATION_PLAN.md` | Phase 3A CDL/tool evaluation | — |
| EV21 | Derived static analysis (this phase; over EV08) | All disassembly/table parses/CDL block coverage/RAM decode listed in sections 3–6 | — |
| EV22 | Live read-only Ghidra MCP queries (this phase) | Function boundaries & decompiles: `bank08:93a2`, `bank08:93cb`, `bank08:93e4`, `bank08:9849`, `bank08:988f`, `bank08:993e`, `bank08:92aa`, `d427`, `eff0`, `f98d`, `f209`, `fc90`, `ff97`; `read_memory` `bank08:993e`, `bank08:9962`; `get_program_info` | — |
| EV23 | `output/phase-3a-external-tools/cdl-integration-run/disassembly/code_analysis.json` | Fixed-bank analysis metadata, hardware references, candidate entries | — |
| EV24 | `output/phase-3a-external-tools/cdl-integration-run/metadata.json` | Authoritative integration-run metadata / stage statuses / ROM unchanged | — |

RAM snapshot SHA-256:
- `ram_frame_0240.bin` — `9d0511613c04cd7c042ae2fc4807126f0c21c5a0e5c44be29f24e895da7ecbb6` (not used for sound state; used only as page-3 overlap evidence).
- `ram_frame_0600.bin` — `fac5f4803e3b2a7f7470396d47a0512a8db87c2cbc4fa8a3dd0b6f6769757c2b`
- `ram_frame_0960.bin` — `2334eb15afe179f7854def794baec8365ae5dd50408ac2e504bb05d5e99a65d3`
- `ram_frame_1200.bin` — `00fefb5abf5856abd4127ae25c0ef66fd6ac7f057540d1610d50416e25849f8f`

---

## 2. Canonical five-field address table for all reconstructed code/tables

`bank_offset`, `prg_offset`, `file_offset` computed from EV02 formulas and cross-checked against EV03/EV04/EV13.

| Item | Phys. bank | CPU addr | bank_offset | prg_offset | file_offset | Size / end |
|---|---|---|---|---|---|---|
| NMI handler (Ghidra FUN_d427) | 15 | $D427 | 0x1427 | 0x3D427 | 0x3D437 | 242 B → $D518 |
| NMI sound dispatch block | 15 | $D4E9 | 0x14E9 | 0x3D4E9 | 0x3D4F9 | $D4E9–$D518 |
| Song request API (FUN_eff0) | 15 | $EFF0 | 0x2FF0–0x3003 | 0x3EFF0–0x3F003 | 0x3F000–0x3F013 | 20 B ($EFF0–$F003) |
| Mute toggle (FUN_f209) | 15 | $F209 | 0x3209 | 0x3F209 | 0x3F219 | 32 B → $F228 |
| SFX trigger API (FUN_f98d) | 15 | $F98D | 0x398D | 0x3F98D | 0x3F99D | 33 B → $F9AD |
| SFX channel tables $F9AE / $F9C3 | 15 | $F9AE | 0x39AE | 0x3F9AE | 0x3F9BE | 21 B + 19 B → $F9D5 |
| Delay loop (FUN_fc90) | 15 | $FC90 | 0x3C90 | 0x3FC90 | 0x3FCA0 | 14 B → $FC9D |
| Controller read (FUN_ff97 + $FFAE helper) | 15 | $FF97 | 0x3F97 | 0x3FF97 | 0x3FFA7 | 35 B → $FFB9 |
| Fixed SFX note/duration pairs | 15 | $FF00 | 0x3F00 | 0x3FF00 | 0x3FF10 | 42 B → $FF29 (21 pairs) |
| Scene transition (bank08_FUN_92aa) | 8 | $92AA | 0x12AA | 0x212AA | 0x212BA | 248 B → $93A1 |
| Transition variant helper | 8 | $8001 | 0x0001 | 0x20001 | 0x20011 | $8001–$80BD (helper $809E–$80BD) |
| Transition variant helper (alt) | 8 | $904D | 0x104D | 0x2104D | 0x2105D | $904D–$90F8 (helper $90D9–$90F8) |
| Sound driver wrapper (MCP bank08_FUN_93a2) | 8 | $93A2 | 0x13A2 | 0x213A2 | 0x213B2 | $93A2–$93CA (41 B); script export merged → $993D |
| Channel-loop repeat helper (FUN_bank08__93cb) | 8 | $93CB | 0x13CB | 0x213CB | 0x213DB | 25 B → $93E3 |
| Channel tick engine (FUN_bank08__93e4) | 8 | $93E4 | 0x13E4 | 0x213E4 | 0x213F4 | 1125 B → $9848 |
| Envelope param loader (FUN_bank08__9849) | 8 | $9849 | 0x1849 | 0x21849 | 0x21859 | 70 B → $988E |
| SFX override play handler (FUN_bank08__988f) | 8 | $988F | 0x188F | 0x2188F | 0x2189F | 175 B → $993D |
| SFX restore (FUN_bank08__993e) | 8 | $993E | 0x193E | 0x2193E | 0x2194E | 36 B → $9961 |
| SFX request reader (no Ghidra function) | 8 | $9962 | 0x1962 | 0x21962 | 0x21972 | 24 B → $9979 |
| Arpeggio pointer table / sequences | 8 | $997A / $9990 | 0x197A / 0x1990 | 0x2197A / 0x21990 | 0x2198A / 0x219A0 | 22 B / 46 B → $99BD |
| Pattern pointer lo table | 8 | $99BE | 0x19BE | 0x219BE | 0x219CE | 138 B → $9A47 |
| Pattern pointer hi table | 8 | $9A48 | 0x1A48 | 0x21A48 | 0x21A58 | 138 B → $9AD1 |
| Song channel pointer tables (8 × 20 B) | 8 | $9AD2 | 0x1AD2 | 0x21AD2 | 0x21AE2 | 160 B → $9B71 |
| Period-low table (overlaps 9B66–9B71) | 8 | $9B66 | 0x1B66 | 0x21B66 | 0x21B76 | 96 B → $9BC5 |
| Period-high table | 8 | $9BC6 | 0x1BC6 | 0x21BC6 | 0x21BD6 | 96 B → $9C25 |
| SFX instrument table | 8 | $9C32 | 0x1C32 | 0x21C32 | 0x21C42 | 168 B → $9CD9 (21 × 8) |
| SFX request map ($9CDA/$9CDF) | 8 | $9CDA | 0x1CDA | 0x21CDA | 0x21CEA | 10 B → $9CE3 |
| Tempo table | 8 | $9CE4 | 0x1CE4 | 0x21CE4 | 0x21CF4 | 20 B → $9CF7 |
| Pattern streams + track lists | 8 | $9CF8 | 0x1CF8 | 0x21CF8 | 0x21D08 | 4,281 B → $ADB0 |
| Music instrument table | 8 | $ADB1 | 0x2DB1 | 0x22DB1 | 0x22DC1 | 176 B → $AE60 (22 × 8) |
| Region flag detect (bank09_FUN_ba89) | 9 | $BA89 | 0x3A89 | 0x27A89 | 0x27A99 | 101 B → $BAED |
| Room song request fragment | 0 | $84D2 | 0x04D2 | 0x004D2 | 0x004E2 | inspected $84D2–$84EB |
| Room→song table | 0 | $899A | 0x099A | 0x0099A | 0x009AA | 50 B → $89CB |

Additional reference points: $C00A–$C019 bank-write address table in fixed bank (bank 15, file 0x03C01A); NMI/other fixed-bank addresses in this report are physical bank 15 unless noted.

**Corrected call-edge offsets (independently verified against the canonical formula):** CE09 site `$95E2` → PRG `0x215E2`, file `0x215F2`; CE11 site `$944A` → PRG `0x2144A`, file `0x2145A`; CE12 site `$94C6` → PRG `0x214C6`, file `0x214D6`. The four channel invocations at `$93D2` (X=0), `$93D7` (X=4), `$93DC` (X=8), `$93E1` (X=$0C tail JMP) belong to the channel-loop helper `$93CB–$93E3`; the entry `$93A2–$93CA` reaches that helper by branch at `$93B7`/`$93C1` and, only when `$EB!=0` and `$074E` reaches 5, by the extra-pass `JSR $93CB` at `$93C8` (effective RTS target `$93CB` repeats the loop once).

---

## 3. Static resolver and Ghidra evidence (exact records)

### 3.1 `cross_bank_resolution.json` (EV03)

| Site | Status | Caller (bank 15 CPU) | Instruction | Selected bank / target | Resolver evidence | Runtime join (EV10) |
|---|---|---|---|---|---|---|
| S003_D50B | CONFIRMED | $D50B | `20 A2 93` JSR $93A2 | bank 8 / $93A2 (PRG 0x213A2, file 0x213B2) | STA $C012 @ $D4F3, stored_value=8, static_immediate | `matches_static_target` at frame 620 (report table); also observed frames 900/1060 in EV09 |
| S009_EF2B | CONFIRMED | $EF2B | `20 AA 92` JSR $92AA | bank 8 / $92AA (PRG 0x212AA, file 0x212BA) | STA $C012 @ $EF28, stored_value=8 | `not_observed_in_trace_windows` for entry; however EV09 frame 620 shows bank 8 $92B2–$92B9 executed (inside $92AA) |
| S010_EF3D | CONFIRMED | $EF3D | `20 01 80` JSR $8001 | bank 0 / $8001 (PRG 0x00001, file 0x00011) | STA $C00A @ $EF30 (=0) | not observed in window |
| S004_EE73 | CONFIRMED | $EE73 | `20 B6 BB` JSR $BBB6 | bank 11 / $BBB6 | STA $C015 @ $EE70 (=0x0B) | `runtime_verified` frame 20 |
| S005_EE7B | CONFIRMED | $EE7B | `20 00 B5` JSR $B500 | bank 12 / $B500 | STA $C016 @ $EE78 (=0x0C) | `runtime_verified` frame 20 |
| S006_EEB8 | CONFIRMED | $EEB8 | `20 89 BA` JSR $BA89 | bank 9 / $BA89 | STA $C013 @ $EEB5 (=0x09) | not observed in window; CDL bank9 code $BA89–$BAED proves execution |
| S001_CFE8 / S002_CFEE | CONFIRMED | $CFE8/$CFEE | JSR $80E7 / $90F9 | bank 8 / $80E7, $90F9 | STA $C012 @ $CFE1 (=8) | not observed in window; CDL bank8 code at $80E7–$82A7 marks $80E7 executed |
| S016_EF9F | AMBIGUOUS | $EF9F | JSR $865F | candidate bank 0 only | merged bank state | no claim |
| S019_EFB5 / S020_F4AC | UNRESOLVED | — | JMP ($00C3) / JMP ($001C) | indirect | runtime-dependent zero-page pointer | no claim |

### 3.2 Ghidra MCP and export (EV04, EV05, EV07, EV22)

- `get_program_info` → program `fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin`, 6502 LE 16-bit, 278 functions, max address `bank14::bfff`.
- `git`-free comparison of function views:

| Address | Script export (EV04) | Saved project via MCP (EV22) |
|---|---|---|
| `bank08:93a2` | `bank08_FUN_93a2` body $93A2–$993D, 1366 B | `bank08_FUN_93a2` body $93A2–$93CA, 41 B, calls `FUN_bank08__93cb`, `FUN_bank08__93e4` |
| `bank08:93cb` | inside merged body | `FUN_bank08__93cb` 25 B, calls `$93e4` ×4 |
| `bank08:93e4` | inside merged body | `FUN_bank08__93e4` 1125 B ($93E4–$9848) |
| `bank08:9849` | inside merged body | `FUN_bank08__9849` 70 B ($9849–$988E) |
| `bank08:988f` | inside merged body | `FUN_bank08__988f` 175 B ($988F–$993D) |
| `bank08:993e` | not exported | `FUN_bank08__993e` 36 B ($993E–$9961) |
| `bank08:9962` | not exported | no function (`FUNCTION_NOT_FOUND`); raw bytes read `ad 01 03 ... 60` |
| `bank08:92aa` | `bank08_FUN_92aa` 248 B | `bank08_FUN_92aa` 248 B |
| `d427` | `FUN_d427` in caller_functions + decompile file | `FUN_d427` 242 B ($D427–$D518) |
| `eff0` | not exported (decompile missing) | `FUN_eff0` 20 B ($EFF0–$F003); decompile confirms 5 stores |
| `f98d` | not exported | `FUN_f98d` 33 B ($F98D–$F9AD); decompile confirms table logic |
| `f209` | not exported | `FUN_f209` 32 B ($F209–$F228) |
| `fc90` | not exported | `FUN_fc90` 14 B ($FC90–$FC9D) |
| `ff97` | not exported | `FUN_ff97` 23 B ($FF97–$FFAD) |

- Flat default space vs overlay: `get_function_by_address("93a2")` returns `FUN_93a2` at flat `93a2`, size 2 B (bank-0 alias in the 32 KiB image). `decompile_FUN_d427_after.c` shows `FUN_93a2()` and `(&DAT_c00a)[bVar1] = bVar1;` — the latter is Ghidra's rendering of `PLA; TAX; STA $C00A,X` restoring the bank.
- `decompile_FUN_eff0`: `DAT_0300=param; DAT_03ce=param; DAT_03d0=0; DAT_4011=0; DAT_4015=0xf`.
- `decompile_FUN_f98d`: `bVar1 = (&DAT_f9ae)[param_1]; if (bVar1==0) bVar1=(&DAT_f9c3)[DAT_03ce]; DAT_03d5=param_1; (&DAT_0397)[bVar1]=param_1`.
- `decompile_FUN_f209`: if `DAT_008f != 0` → `DAT_008e = 0; return;`; else edge-detect `DAT_000d & 0x10` against `DAT_008d`, toggle `DAT_008e ^ 1`.
- `decompile_FUN_fc90`: if Z set return; loop `param_1` times with inner `cVar1 = -1..0`.

---

## 4. Runtime trace slices (EV09) — exact coordinates

Format: `event frame cycle pc bank opcode/text registers note`.

### 4.1 NMI → bank 8 → sound driver → bank restore (frame 900 and 1060)

| Frame | Cycle | Event / PC | Bank | Text / registers | Note |
|---|---|---|---|---|---|
| 900 | 26774768 | exec $D4E9 | 15 | `LDA #$80` | frame flag start |
| 900 | 26774775 | exec $D4ED | 15 | `LDA $8000` | reads bank ID byte (bank 0 → value 0x00) |
| 900 | 26774778 | exec $D4F0 | 15 | `PHA` (A=0x00) | save old bank id |
| 900 | 26774780–26774784 | exec $D4F1–$D4F3 | 15 | `LDA #$08; STA $C012` | select bank 8 |
| 900 | 26774784 | mapper_write | — | address $C012, raw/effective 0x08, pc_sampled $D4F6 | observed in EV09/EV10 |
| 900 | 26774788–26774790 | exec $D4F6–$D4F9 | 15 | `LDA $03D0` → A=0x41; `BEQ` not taken | countdown active |
| 900 | 26774805 | exec $D50B | 15 | `JSR $93A2` | cross-bank call site |
| 900 | 26774808 | exec $93A2 | **8** | `LDA $8F` opcode `A5 8F`; A becomes 0 | play branch |
| 900 | 26774813–26774815 | exec $93A6–$93A8 | 8 | `LDA $8E` → 0; `BEQ $93B5` | play |
| 900 | 26774819–26774821 | exec $93B5–$93B7 | 8 | `LDA $EB` → 0; `BEQ $93CB` | PAL branch skipped |
| 900 | 26774824–26774828 | exec $93CB–$93CD | 8 | `LDA #$0F; STA $4015` (A=0x0F) | enable all channels |
| 900 | 26774836–… | exec $93D2/$93D7/$93DC/$93E1 | 8 | `JSR $93E4` with X=0,4,8; `JMP $93E4` X=0C | 4 channel passes |
| 1060 | 31539654 | exec $D4ED | 15 | `LDA $8000` → A=0x00 | old bank id 0 |
| 1060 | 31539663 | mapper_write | — | $C012 ← 0x08 (pc_sampled $D4F6) | bank 8 selected |
| 1060 | 31539669 | exec $D4F9 | 15 | after `LDA $03D0` A=0x00 → `BEQ $D50B` taken | countdown 0 |
| 1060 | 31539680 | exec $93A2 | **8** | `LDA $8F` | play branch |
| 1060 | 31539700 | exec $93CD | 8 | `STA $4015` A=0x0F | APU enable |
| 1060 | 31540416 | mapper_write | — | address $C00A, effective 0x00, pc_sampled $D513 | restore old bank (0) |
| 1060 | 31540416+ | exec $D50E–$D518 | 15 | `PLA`(A=0xAB? see note) `TAX`(X=0) `STA $C00A,X`; `PLA/TAY/PLA/TAX/PLA/RTI`; return to $EF63 | trace exact sequence in §4.2 |

Exact restore row from trace:
```
EXEC pc=0xD50E bank=15 PLA PLA  A=0xAB X=0x0C Y=0x30
EXEC pc=0xD50F bank=15 TAX TAX  A=0x00 X=0x0C Y=0x30
EXEC pc=0xD510 bank=15 STA STA $C00A,X A=0x00 X=0x00 Y=0x30
mapper_write frame=1060 cycle=31540416 address=0xC00A effective_value=0x00 pc_sampled=0xD513
EXEC pc=0xD513..0xD518 ... RTI -> EXEC pc=0xEF63 bank=15 BPL $EF61
```
(The PLA value printed at $D50E is the register value sampled before execution; at $D50F after TAX, A=0x00 and X=0x00, confirming saved bank id 0.)

### 4.2 Per-frame sound channel writes observed

| Frame | Cycle | PC | Instruction | A | X | Y | Comment |
|---|---|---|---|---|---|---|---|
| 900 | 26774904 | $969D | `STA $4000,X` | 0x10 | 0 | 0x28 | inst 5 ADB3 0x10 OR env 0 |
| 900 | 26775064 | $969D | `STA $4000,X` | 0xF7 | 4 | 0x08 | inst 1 ADB3 0xF0 OR env 7 |
| 900 | 26775117 | $973A | `STA $4002,X` | 0x57 | 4 | 0x08 | vibrato subtract branch |
| 900 | 26775271 | $969D | `STA $4000,X` | 0xFB | 8 | 0x08 | inst 1 OR env 0x0B |
| 900 | 26775328 | $973A | `STA $4002,X` | 0xD4 | 8 | 0x08 | vibrato subtract |
| 900 | 26775452 | $969D | `STA $4000,X` | 0xB0 | 12 | 0x30 | inst 6 ADB3 0xB0 OR 0 |
| 1060 | 31539776 | $969D | `STA $4000,X` | 0x10 | 0 | 0x28 | same |
| 1060 | 31539936 | $969D | `STA $4000,X` | 0xF9 | 4 | 0x08 | env 9 |
| 1060 | 31539991 | $9705 | `STA $4002,X` | 0x80 | 4 | 0x08 | vibrato add branch |
| 1060 | 31540146 | $969D | `STA $4000,X` | 0xFD | 8 | 0x08 | env 13 |
| 1060 | 31540194 | $9705 | `STA $4002,X` | 0xD6 | 8 | 0x08 | vibrato add |
| 1060 | 31540336 | $969D | `STA $4000,X` | 0xB0 | 12 | 0x30 | same |

Effective APU registers: `$969D STA $4000,X` with X=0/4/8/12 writes `$4000` (pulse1 control), `$4004` (pulse2 control), `$4008` (triangle linear counter), `$400C` (noise control). `$9705/$973A STA $4002,X` with X=4/8 writes `$4006` (pulse2 period low) and `$400A` (triangle period low), not `$4002`/`$4008`; for X=12 the effective operands would be `$400E` (noise period) and `$4003,X`→`$400F` (noise length-counter load, not a pitch-period high byte). No X=12 period write appears in these dense windows.

### 4.3 Frame 620 transition/ silence path

| Frame | Cycle | PC / event | Bank | Text / registers |
|---|---|---|---|---|
| 620 | 18434134–18434251 | exec $92B2/$92B5 ×~17 | 8 | `LDX $2002; BPL $92B2` vblank poll inside $92AA (X=0x5F) |
| 620 | 18434324 | exec $93A2 | 8 | `LDA $8F` → 1 (play branch; $8F forced by $92AA) |
| 620 | 18434339 | exec $93CD | 8 | `STA $4015` A=0x0F |
| 620 | 18434353–18434357 | exec $93E7–$93E9 | 8 | `LDA $0300` → 0; `STA $4015` A=0 |
| 620 | 18434357/381/405/426 | exec $93E9 ×4 | 8 | four channel passes each write $4015=0 |
| 620 | 18434469 | exec $92B7 | 8 | `LDA #$01` (after vblank wait) |
| 620 | 18434475 | exec $92B9 | 8 | `JSR $FA45` |

### 4.4 Controller / pause toggle evidence (frames 900, 1060)

- Frame 900: `$FFA7 LDA $0D` A=0x20 before? trace: `0xFFA7 LDA $0D` sampled A=0x20 (from previous RTS A), `$FFA9 ORA $0E` sampled A=0x00 → `$0D=0x00`; frame 1060: `$FFA9 ORA $0E` A=0x01 → `$0D=0x01` (Right held 1060–1140).
- `$F209` executed in both frames: `LDA $8F` → 0; `LDA $0D`; `AND #$10` → 0; `CMP $8D`; `BNE` not taken; `RTS` — no pause toggle.

### 4.5 Block-execution summary in dense windows (from EV09)

| Bank-8 block | Range | Frame 620 | Frame 900 | Frame 1060 |
|---|---|---:|---:|---:|
| driver entry | $93A2–$93B4 | 2 | 4 | 4 |
| region/PAL branch | $93B5–$93CA | 2 | 2 | 2 |
| channel loop dispatch | $93CB–$93E3 | 10 | 10 | 10 |
| channel active check | $93E4–$93F3 | 16 | 16 | 16 |
| existing-song dispatch | $9441–$9459 | 0 | 20 | 20 |
| channel tail | $9496–$94B2 | 0 | 30 | 30 |
| envelope fade | $9655–$969F | 0 | 47 | 54 |
| arpeggio play (check + branch) | $96A0–$96DA | 0 | 8 | 8 |
| vibrato play | $96DB–$975A | 0 | 44 | 48 |
| vibrato tail | $97BF–$97FC | 0 | 16 | 8 |
| bend play (check only) | $975B–$97BC | 0 | 4 | 4 |
| command fetch, new-song init, FA/F9/DUR/note setup, instrument loader, FD parser, SFX path | — | 0 | 0 | 0 |

The 0-count blocks are covered by CDL code flags over the whole 1200-frame session (see §5).

---

## 5. CDL evidence (EV13) — exact byte-level matches

CDL byte index = **physical PRG offset** (no 0x10 header). Bank 8 base offset = `0x20000`; bank 15 base = `0x3C000`. Flag semantics: `0x01` code, `0x02` data, `0x20` indirect data, `0x04/0x08/0x0C` first-access CPU-area bits.

### 5.1 Per-block code coverage (bank 8 unless noted)

| Block | Range | CDL code bytes / total |
|---|---|---:|
| driver entry | $93A2–$93B4 | 19/19 |
| region/PAL branch | $93B5–$93CA | 4/22 |
| channel loop dispatch | $93CB–$93E3 | 25/25 |
| channel active check | $93E4–$93F3 | 16/16 |
| new-song init (clear APUs/state) | $93F4–$9440 | 77/77 |
| existing-song dispatch | $9441–$9459 | 18/25 |
| new-song table load | $945A–$9495 | 60/60 |
| channel tail | $9496–$94B2 | 26/29 |
| note-expire path | $94B3–$94C8 | 5/22 |
| command fetch | $94C9–$9508 | 50/64 |
| FD arpeggio setup | $9509–$951A | 9/18 |
| FB/FC bend setup | $951B–$9548 | 4/46 |
| FA instrument | $9549–$9571 | 41/41 |
| F9 slide delay | $9572–$958C | 27/27 |
| DUR 70–F8 | $958D–$9598 | 12/12 |
| note setup | $9599–$9654 | 176/188 |
| envelope fade | $9655–$969F | 45/75 |
| arpeggio play | $96A0–$96DA | 5/59 |
| vibrato play | $96DB–$975A | 107/128 |
| bend play | $975B–$97BC | 5/98 |
| vibrato tail | $97BF–$97FC | 11/62 |
| FD parser/apply | $97FD–$981C | 0/32 |
| vibrato setup | $981D–$9848 | 35/44 |
| envelope loader | $9849–$988E | 58/70 |
| SFX play path | $988F–$993D | 0/175 |
| SFX restore | $993E–$9961 | 0/36 |
| SFX request reader | $9962–$9979 | 0/24 |
| bank 8 transition variant $8001 | $8001–$8090, $809E–$80BD | 144+32 (executed) |
| bank 8 transition variant $904D | $904D–$90F8 | 0 |
| bank 9 region detect | $BA89–$BAED | 89/101 |
| fixed bank $F98D–$F9AD (SFX trigger) | $F98D–$F9AD | 0 |
| fixed bank $FC90–$FC9D | $FC90–$FC9D | covered (range 0x3C8D–0x3CB5) |
| fixed bank $D4E9–$D518 | $D4E9–$D518 | covered (ranges 0x14E9–0x1507, 0x150B–0x151D) |
| fixed bank song request API | $EFF0–$F003 | covered (CDL range 0x2FEA–0x3003; full 20-byte body) |
| fixed bank $F209–$F228 | $F209–$F228 | covered (range 0x3209–0x3228) |

### 5.2 CDL data-flag matches (direct `0x02` and/or indirect `0x20`)

**Song-channel pointer-table entries (bank 8):**

| Song | Table reads flagged in CDL (CPU addresses) | Interpretation |
|---|---|---|
| Song 1 | $9AD3, $9AE7, $9AFB, $9B0F, $9B23, $9B37, $9B4B, $9B5F, $9CE5 | 8 channel pointer bytes at offset +1 + tempo entry +1 |
| Song 0x0B | $9ADD, $9AF1, $9B05, $9B19, $9B2D, $9B41, $9B55, $9B69, $9CEF | same at offset +0x0B |

**Pattern pointer-table entries dereferenced (bank 8):**

| Pattern ID | Lo-byte flag | Hi-byte flag | Pattern stream range flagged |
|---|---|---|---|
| 0x00 | $99BE (0x02) | $9A48 (0x02) | $9D93–$9D97 |
| 0x01 | $99BF (0x02) | $9A49 (0x02) | $9D98–$9DB0 |
| 0x04 | $99C2 (0x02) | $9A4C (0x02) | $9DD9–$9DF1 |
| 0x16 (22) | $99D4 (0x02) | $9A5E (0x02) | $9DF2–$9E08 |
| 0x28 (40) | $99E6 (0x02) | $9A70 (0x02) | $A1CA–$A1EB |
| 0x61 (97) | $9A1F (0x02) | $9AA9 (0x02) | $A77F–$A792 |
| 0x62 (98) | $9A20 (0x02) | $9AAA (0x02) | $A793–$A7A6 |
| 0x63+ | no flags | no flags | not reached within 1200 frames (ch0 long rest) |

**Track-list indirect-data ranges (CPU):** $9CF8–$9CF9, $9D2F–$9D30, $9D5A–$9D5B, $9D77–$9D78 (song 1 first two list entries per channel); $A769–$A76A (song 0x0B ch0 list `00 63`); $A779–$A77E (song 0x0B ch1/ch2/ch3 lists `62 FF`, `61 FF`, `28 FF`); $A77F–$A7A6 (patterns 0x61/0x62).

**Period-table flags:** for every one of the 23 distinct notes in played patterns (0x10,0x11,0x18,0x1A,0x1C,0x1D,0x1F,0x24,0x26,0x28,0x29,0x30,0x32,0x34,0x35,0x37,0x39,0x3C,0x3E,0x40,0x41,0x43,0x45), both `$9B66+note` (low) and `$9BC6+note` (high) have flag `0x02`.

**Instrument-table flags (instruments 1, 3, 5, 6, 7 used in played patterns):**

| Inst (Y=id×8) | ADB1..ADB7 flags | Match to code paths |
|---|---|---|
| 1 (0x08) | 06 06 06 06 06 00 06 | ADB1-5 read; ADB6 not read (bend off); ADB7 read |
| 3 (0x18) | 06 06 06 06 06 00 06 | same |
| 5 (0x28) | 00 00 06 06 00 00 06 | no nonzero note played (skip 9849 ADB1/2); ADB3 read; ADB4=0 so ADB5 skipped; ADB6/7 logic |
| 6 (0x30) | 06 06 06 06 00 00 06 | ADB5? (noise inst ADB5=1 but ADB4=0 for inst 6? table: ADB4=00, ADB5=00, ADB6=00, ADB7=00 → matches 06 06 06 06 00 00 06) |
| 7 (0x38) | 06 06 06 06 06 00 06 | ADB4=03/ADB5=01 read |

**SFX tables never read (data flags 0):** $9C32–$9CD9, $9CDA–$9CE3, fixed $FF00–$FF29, $F9AE–$F9D5.

### 5.3 Trace/CDL join (from EV13)

- Trace events total 56,846; EXEC events 45,213; unique EXEC PRG offsets 1,039; all 1,039 marked `0x01` in CDL; `agreement_ratio = 1.0`; mismatches 0.
- CDL code bytes 11,001; data bytes 19,351; both 93; indirect code 24; indirect data 17,829; unlogged 231,885.
- Bank 8: code 1,687; data 3,808; both 0; indirect data 3,661 (includes $82A8–$904C graphics/room data 3,493 and the sound tables/patterns listed above).

---

## 6. RAM snapshots and sound-state decode (EV12)

Workspace layout while sound active: globals `$0300` (song request/AB), `$0301` (SFX request), `$0332` (tempo reload), `$0333` (tempo counter); per-channel fields at `address + X` for `X ∈ {0,4,8,12}`.

Field map (JSON IDs `D_C01`…`D_C40`): `$0302` vibrato flag, `$0303` arp flag, `$0304` bend mode, `$0305` cmd offset, `$0312` bend rate, `$0313` duration reload, `$0314` arp index, `$0315`/`$0322` track-list pointer lo/hi, `$0323` list pos, `$0324` duration counter, `$0325` instrument×8, `$0334`/`$0335` period lo cur/base, `$0336`/`$0337` period hi base/cur, `$0344` current note, `$0345` arp len, `$0346` arp step, `$0347` vibrato phase, `$0354` vibrato step, `$0355` vibrato period, `$0356` vibrato counter, `$0365` last note, `$0366`/`$0367` slide delay reload/counter, `$0375`/`$0376` fade-in reload/counter, `$0377`/`$0384` fade-out interval/counter, `$0385` release/decay, `$0386` volume target, `$0387` current envelope, `$0394`/`$0395`/`$0396` saved arp/slide/instrument, `$0397` SFX slot, `$03A4` SFX duration, `$03A7` SFX active marker.

Selected decoded values:

| Field | Frame 600 (song 1) | Frame 960 (song 0x0B) | Frame 1200 (song 0x0B) |
|---|---|---|---|
| $0300 | AB | AB | AB |
| $0332 / $0333 | 06 / 02 | 06 / 03 | 06 / 06 |
| ch track ptrs | 9CF8, 9D2F, 9D5A, 9D77 | A769, A779, A77B, A77D | A769, A779, A77B, A77D |
| ch note $0344 | 39, 29, 1D, 00 | 34, 1A, 30, 11 | 34, 18, 30, 11 |
| ch instr $0325 | 18, 18, 08, 28 | 28, 08, 08, 30 | 28, 08, 08, 30 |
| ch dur reload $0313 | 01, 01, 01, 3F | 3F, 01, 00, 01 | 3F, 01, 00, 01 |
| ch dur counter $0324 | 00, 00, 00, 1A | 35, 01, 00, 01 | 18, 00, 00, 00 |
| ch cmd offset $0305 | 0A, 0A, 0A, 00 | 00, 09, 0E, 0D | 00, 07, 0B, 0B |
| ch list pos $0323 | 01, 01, 01, 01 | 01, 00, 00, 00 | 01, 00, 00, 00 |
| ch env $0387 / target $0386 | 0F/0F, 0F/0F, 08/0D, 00/00 | 00/0F, 0C/0D, 0C/0D, 05/08 | 00/0F, 0A/0D, 0D/0D, 01/08 |
| ch vibrato flag $0302 | 01,01,01,00 | 00,01,01,00 | 00,01,01,00 |
| ch vibrato phase $0347 | 00,00,00,00 | 00,01,01,01 | 00,03,00,01 |
| $03CE/$03CF/$03D0 | 01/00/00 | 0B/0B/05 | 0B/0B/00 |
| $8F/$8E/$EB/$93 | 01/00/00/00 | 00/00/00/00 | 00/00/00/00 |

(Values are read directly from `ram_frame_*.bin`; see report §6 for the complete field table and caveats.)

**Frame 240 overlap (page 3 not sound state):**
`$0300-$030F = 5F 19 02 A1 5F 1A 02 99 5F 1B 02 91 5F 1C 02 89` — repeating 4-byte records `(X, tile, attr, Y)` written by bank 12 `$B500`/`$B7B4-$B7FC` (indexed `STA $0300..$0303,Y`). Sound engine is not active on this screen.

---

## 7. Static data validation results (EV21)

1. **Pattern pointer tables:** 138 entries (IDs 0x00–0x89); IDs 0x39–0x41 all point to $A2BA (9 duplicate IDs, 130 unique streams).
2. **Stream parser:** every stream terminates at `0xFF`; command totals across all streams: NOTE 2251, DUR 657, FA 123, REST 93, FD 52, F9 24, total 3,200; zero FB/FC/FE; note range 0x10–0x4B (53 distinct).
3. **Tiling proof:** the 130 unique pattern streams (3,521 bytes) plus 76 track lists (19 songs × 4 channels; 72 unique track-list addresses, 762 unique bytes, 770 bytes counted with duplicates) union to exactly 4,281 bytes = `$9CF8-$ADB0` with no gaps and no overlaps. Note `$A2BA` is dual-use: track list `42 FF` (shared by all four channels of song 5 and channel 0 of song 6) is also the 2-byte pattern stream targeted by pattern IDs 0x39–0x41. All pattern IDs referenced by all song track lists exist in the 138-entry pointer tables.
4. **Per-song table:** 20 slots 0x00–0x13; slot 0 all pointers 0 and tempo 0; slot 0x13 tempo `0xFF` with track lists `[0]`; all slots 1–0x12 resolve to valid pattern lists.
5. **Overlap check:** bytes $9B66–$9B71 satisfy both "song ch3 high-byte entries for songs 8–0x13" and "period-low notes 0–0x0B" (`A3 A4 A6 A7 A8 A8 A9 A9 A9 AA AC AD`).
6. **Instrument table:** 22 rows (0–21) × 8 bytes at $ADB1–$AE60; used FA operands 0–10 and 14–21; rows 22+ are other data (not instruments).
7. **SFX table sizes:** F9AE = 21 bytes (ids 0–20); F9C3 = 19 bytes (songs 0–18); 9C32 = 21×8 bytes; fixed FF00 pairs = 21×2 bytes; all consistent with max SFX id 20 seen at F98D call sites.
8. **Direct call-site scans:** 27 `JSR $EFF0` sites; 54 `JSR $F98D` sites (ids 0–20); only one direct `JSR $93A2` site (`$D50B`); no direct `JSR/JMP $9962`; only one direct `JSR $993E` (`$94C6`).

---

## 8. Artifact inconsistencies and evidence gaps (must be read before citing conclusions)

1. **Function-boundary discrepancy** between `ghidra_bank_functions.json` (merged `bank08_FUN_93a2` 0x93A2–0x993D, 1366 B) and saved-project MCP view (split functions: 41 B / 25 B / 1125 B / 70 B / 175 B / 36 B). See report §11.
2. **Flat-address alias:** default Ghidra image maps bank 0 at $8000–$BFFF and bank 15 at $C000–$FFFF; flat `FUN_93a2`/`FUN_8001` references do not identify the physical bank. The $93A2 call is bank 8; `$8001` at $EF3D is bank 0 while `$8001` at $92AA:9372 is bank 8.
3. **CDL data flags are first-access only** and separate direct (0x02) vs indirect (0x20); absence of a flag is not proof of non-access, presence is positive evidence. CHR-RAM is not covered by CDL for this ROM.
4. **Table overlap** at $9B66–$9B71 (song ch3 hi / period low); values coincide, behaviour unaffected, ranges must acknowledge the shared bytes.
5. **Page-3 RAM reuse** (sound workspace vs bank-12 sprite buffer); RAM frame 240 is not sound state.
6. **Tempo timing:** 29 decrements of $0324 over 240 frames vs nominal 7-frame tick; exact per-frame model unconfirmed (no per-frame watchpoint trace of $0324/$0333).
7. **Trace windows are bounded** (2,000 entries each; ~6,500 cycles at frames 900/1060), containing the NMI/sound portion only; command-fetch/new-song-init/FA/F9 execution is evidenced by CDL code, not by these windows. Absence of events in windows is not proof of non-occurrence.
8. **SFX path unexercised** in the 1200-frame capture (F98D, 988F, 993E, 9962 all CDL code 0); its reconstruction is static only.
9. **No audio capture** exists; APU writes are observed as instructions/register values, not sound.
10. **Emulator/model difference (Phase 3A):** FCEUX mapper 71 vs ROM Inspector profile for $8000-$BFFF writes and $E000-$FFFF CIC latch; zero $8000-$BFFF writes were observed so not exercised. Not relevant to the $C000-$DFFF selects used here.

---

## 9. Quick reconstruction procedure for another analyst

1. Start from `bank_map.json` for bank formulas and `cross_bank_resolution.json` site S003_D50B to establish bank 8 $93A2.
2. Disassemble bank 8 offsets in `EV08` with `python -c` using `src/rom_inspector/cpu6502.py` `decode`/`format_instruction` for ranges `$93A2-$993D`, `$92AA-$93A1`, `$8001-$80BD`, `$904D-$90F8`.
3. Verify function boundaries and short fixed-bank routines with Ghidra MCP read-only (`bank08:93a2/93cb/93e4/9849/988f/993e/92aa`, `eff0/f98d/f209/fc90/ff97`, `d427`).
4. Re-run the stream parser/tiler described in §7 against table $99BE/$9A48 and track-table $9AD2/$9AE6 to confirm 138 patterns / 4,281 bytes exact coverage.
5. Apply the field map in §6 to `ram_frame_0600.bin`, `ram_frame_0960.bin`, `ram_frame_1200.bin`; compare channel pointers to song tables $9AD2/$9AE6 and tempo to $9CE4.
6. Filter `bank_trace_events.ndjson` for frames 620/900/1060 and PCs in the ranges listed in §4; check `active_bank`, mapper_write at $C012/$C00A, registers at $969D/$9705/$973A/$93CD/$4015 and $F209/$FF97.
7. Cross-check CDL flags in `dizzy_session.cdl` at bank-8 offsets (`0x20000 + cpu - 0x8000`) against the block/data tables in §5.

---

## 10. RAM snapshot hashes (all four)

- `ram_frame_0240.bin`: 2,048 B; SHA-256 `9d0511613c04cd7c042ae2fc4807126f0c21c5a0e5c44be29f24e895da7ecbb6`
- `ram_frame_0600.bin`: 2,048 B; SHA-256 `fac5f4803e3b2a7f7470396d47a0512a8db87c2cbc4fa8a3dd0b6f6769757c2b`
- `ram_frame_0960.bin`: 2,048 B; SHA-256 `2334eb15afe179f7854def794baec8365ae5dd50408ac2e504bb05d5e99a65d3`
- `ram_frame_1200.bin`: 2,048 B; SHA-256 `00fefb5abf5856abd4127ae25c0ef66fd6ac7f057540d1610d50416e25849f8f`
