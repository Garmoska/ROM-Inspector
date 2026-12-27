# Phase 7 — Implementation Preflight

**Status:** COMPLETE — automatic decision: **PASSED** (see section 10).
**Scope:** read-only verification of the project state before Phase 7 implementation. No source, test, model, schema, ROM, PRG or capture file was modified. New files created in preflight: `IMPLEMENTATION_PREFLIGHT.md` and `preservation_baseline.sha256.json` only.

---

## 1. Inspection report and input hash verification

The complete Phase 7 inspection report was read: `output/semantic-model-v2/phase-7/PHASE_7_INSPECTION_REPORT.md` (633 lines, 81,009 bytes).

All 33 input / model / schema / capture / Phase 6 artifact hashes listed in inspection report §0.2 were recomputed from disk and compared:

| Group | Files checked | Matched | Mismatched / missing |
|---|---:|---:|---:|
| Phase 6 protected source & tests (`chr_ram_timeline.py`, `test_chr_ram_timeline.py`) | 2 | 2 | 0 |
| Original ROM & extracted PRG | 2 | 2 | 0 |
| Phase 5 model, schema, verified model & schema | 4 | 4 | 0 |
| Phase 5 FCEUX / MesenCE frame snapshots & traces | 8 | 8 | 0 |
| Phase 6 delivered artifacts (model, schema, catalog, timeline, provenance, coverage, reconstruction, mask, comparison, evidence, reports) | 17 | 17 | 0 |
| **Total** | **33** | **33** | **0** |

Result: **all 33 expected hashes match the inspection report**. No discrepancy.

## 2. Baselines and existing test suite

Command (read-only, no bytecode/cache writes):

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q
```

Actual result: **203 passed in 13.03s** (Python 3.13.14). This matches the expected 203-test baseline. The Phase 6 engine test file `tests/test_chr_ram_timeline.py` was not edited.

The repository is not a Git worktree; SHA-256 is the preservation mechanism.

## 3. Phase 6 public API inspection

Inspected `src/rom_inspector/chr_ram_timeline.py` (223,384 bytes, hash verified) and `src/rom_inspector/chr_ram_verifier.py` (frozen). The following public, unchanged APIs are sufficient for additive Phase 7 integration:

| API | Kind | Phase 7 reuse |
|---|---|---|
| `ChrWriteOperation` dataclass | operation model | Phase 7 discovery emits instances of this exact class |
| `ChrRamTimeline` (`.apply`, `.operations`, `.total_writes`, `.applied_summaries`, `.is_known`, `.value_at`, `.write_count`, `.final_writer`, `.provenance_at`, `.reconstruct_at`, `.coverage`, `.known_mask_bytes`, `.reconstructed_bytes`, `.compare`) | temporal engine | unchanged engine drives all scenario timelines; prior-state carryover is performed by re-applying a prior timeline's public `.operations` onto a fresh `ChrRamTimeline` |
| `decode_fa45_index`, `decode_de1c_index`, `decode_dea2_block`, `build_dea2_block_lookup`, `parse_t11_table`, `parse_fa94_tables`, `decode_fa94_stream`, `FA94Decoder` | static decoders | generic discovery calls these for any index/room (never modifies them) |
| `pair_ppu_writes`, `filter_ppu_writes_by_address`, `is_chr_ram_address`, `classify_writer_pc`, `static_store_lookup`, `ALLOWED_WRITER_PCS`, `STATIC_STORE_PCS` | runtime correlation primitives | generic Phase 7 correlation adapter reuses these primitives; does not call the fixed-schedule `correlate_runtime_trace` |
| `build_phase6_operations` | Phase 6 regression reference | used read-only by regression tests to compare against generic discovery |
| `chr_ram_verifier` helpers (`BankedPrg`, `parse_room_inline_chr_list(prg, room_id)`, `parse_de1c_table`, `parse_room_object_table`, `build_object_block_specs(prg, room_id)`, `debf_decode_bank`, `ppu_address`) | ROM access / parsing | generic room discovery reuses `parse_room_inline_chr_list` for any room ID (it already accepts `room_id`) |

**Additive-integration check:** `ChrRamTimeline.apply` enforces unique `operation_id` and sequence-number/apply-order agreement; it accepts arbitrary `ChrWriteOperation` objects with no room-0 constants. Scenario namespacing of operation IDs and sequence numbering can be performed in the Phase 7 layer via `dataclasses.replace`. Multi-frame operations are atomic at `runtime_frame_start` in the frozen engine; the scenario layer will report an explicit `in_progress` state for target frames strictly inside an operation instead of changing engine semantics.

**Conclusion:** Phase 6 engine can be reused unchanged. No modification is required.

## 4. Existing semantic-model schema and migration mechanism

- Phase 5 verified model: `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` (hash verified) with schema `.schema.json` (hash verified).
- Phase 6 model: `semantic_model.v2.phase6.json` preserves all Phase 5 records (`EVD-0001`..`EVD-0026`, `OBL-0001`, `OBL-0002`, `CL10`) and adds native records. Phase 6 schema `semantic_model.v2.phase6.schema.json` is derived from the Phase 5 verified schema via `build_phase6_schema(base_schema)`.
- Phase 6 model validation (`validate_phase6_model`) uses `jsonschema.Draft202012Validator` against the Phase 6 schema plus native checks.

**Phase 7 migration plan (verified feasible):** load the frozen Phase 6 model as base, copy it deeply, append native records `OBL-0003`, `EVD-0027`, `EVD-0028`, `EVD-0029`, and derive `semantic_model.v2.phase7.schema.json` additively from the Phase 6 schema (extend `verification_execution_detail.result_summary` and related shapes while retaining all Phase 5/6 validation). Deep-equality preservation tests will compare every pre-existing section against the Phase 6 model. Phase 5/6 model and schema files remain untouched.

## 5. ROM / PRG / capture hash state

All ROM/PRG/capture hashes in section 1 matched. The original ROM and PRG are read-only inputs; no capture or trace byte is used as reconstruction input in the design.

## 6. Preservation baseline

Created `output/semantic-model-v2/phase-7/preservation_baseline.sha256.json` covering **992 pre-existing repository files** (scope: all files excluding `__pycache__`, `.pytest_cache`, `.pyc`, and the `output/semantic-model-v2/phase-7/` directory). Baseline SHA-256: `7f293073f4b786e3cc29de42e12afd652b898bd2d541e30b57c7119834b779fd`.

The baseline includes every Phase 5/6 source, test, model, schema, report, capture and trace file, the original ROM/PRG, root files, docs and tools. Post-implementation verification will recompute all 992 hashes and report unchanged / modified / missing.

The Phase 7 inspection report (`PHASE_7_INSPECTION_REPORT.md`) is a pre-existing artifact; it is inside the excluded phase-7 directory and will be preserved by explicit hash check in the verification record (hash `0dc2b5f7…` computed at implementation time, or verified unchanged by mtime/size comparison — no write to it is performed).

## 7. Phase 7 output directory isolation

Before preflight, `output/semantic-model-v2/phase-7/` contained only `PHASE_7_INSPECTION_REPORT.md`. New Phase 7 artifacts will be written only into this directory. No Phase 5/6 output path is a target. The new experiment directories under `C:\Leonov\mesence-recon\experiments\phase7-intermediate-snapshots-01` and `...\phase7-room0e-01` did not exist at preflight time and will be created fresh; Companion Capture 01 and FCEUX traces are read-only.

## 8. Emulator and capture infrastructure

| Resource | Status | Detail |
|---|---|---|
| MesenCE runtime copy | Available | `C:\Leonov\mesence-recon\experiments\companion-capture-01\emulator-runtime\` contains `Mesen.exe` (65,702,400 B), `MesenCore.dll` (7,187,968 B), `settings.json` (3 B); hashes recorded in Companion Capture 01 manifest (`ad982b46…`, `e231c3f7…`). Product version `2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2`. |
| MesenCE Lua API used by capture | Available | CPU `$2007` and PPU-bus write callbacks, `emu.setInput` in `inputPolled`, `endFrame`, `emu.read`, `emu.write`, `emu.getState`, `emu.getCpuState`, `emu.convertAddress`, exec callbacks; `--testRunner --debug.scriptWindow.allowIoOsAccess=true`. |
| Companion Capture 01 scripts | Read-only reference | `capture_main.lua` (20,093 B), `run-a.lua`, `run-b.lua` under `C:\Leonov\mesence-recon\experiments\companion-capture-01\scripts\`. New experiments will use new script copies in new experiment directories. |
| ROM copy for MesenCE | Available & verified | `C:\Leonov\mesence-recon\run\rom\dizzy.nes` hash `6bc07e1f…` matches source ROM. New experiment dirs will receive a fresh verified copy. |
| FCEUX 2.8.1 | Available | `tools/fceux/fceux64.exe` (and `output/phase-3a-external-tools/fceux`), plus Lua capture script reference `output/analysis-run-v2/traces/fceux_capture.lua`. FCEUX lacks per-write PPU-bus value streams; used only for snapshot corroboration if feasible. |
| Existing capture immutability | Verified | All 8 capture/trace hashes match the inspection report; none will be written. |

## 9. Static inspection invariants re-confirmed during preflight

Recomputed directly from the PRG during preflight (read-only) to confirm the implementation targets:

- T01: 51 pointers at bank 1 `$8003-$8068`; 50 normal 22-byte headers (`0x00-0x31`); entry `0x32` points to `$8FD6` whose bytes are not a standard header (kept as explicit anomaly).
- 13 distinct `(bank, table_pointer)` descriptor tables across the 50 rooms; matches inspection §1.3.
- Inline CHR lists: 297 entries across 50 rooms; 92 unique `(bank, source_cpu, tile_count)` source blocks; room `0x10` list is empty.
- T02 script table: 332 entries, 49 room IDs, room `0x10` absent, sentinel `FF 33 04` at index 332 (`$8AB2`).
- T13: 64 records; 62 normal-room matches; rooms `0x0E` and `0x0F` have 5 matches each.
- Exit lists parsed as 3-byte records `[x_lo, x_hi, target_room]` in fixed bank, terminated by `x = $FFFF`; all 50 rooms parse and match inspection §1.2 exit-target columns (spot-checked exhaustively: e.g. room 00 `FF / 7A`, room 0E `0D / 0F`, room 0F `0E / 13@1F4,11`).
- Scripted transitions: 31 × 13-byte records at bank 0 `$A5E1`; record 0 = `00 -> 0E` (x=`$01AE`, y=`$AA`, cam=`$02D0`, A3=`$B8`, flag 0), record 8 = reverse `0E -> 00`; records 0-7 carry 4 unresolved tail bytes.
- Static reachability graph (exit lists + scripted transitions + special-room stubs `$7A-$7F` + special `$32`/`$33` rewrite edges): 49 of 50 normal rooms reachable from room 0; only `0x10` unreached. Static only — never treated as runtime reachability.

## 10. Assumptions that cannot be established from available material (recorded, non-blocking)

1. Natural gameplay input path to room `0x0E` through the `$A5E1` record 0 trigger is not established; Experiment B will attempt natural input first and otherwise use a clearly labeled state-injected harness.
2. Whether runtime game state alters the RAM T13 copy (`$05CD`) before `$888D`, or whether `$94 == $FF` skips loading in other scenarios, is unobserved.
3. Declared tail lengths of descriptor tables beyond the maximum map-referenced index are unknown; only required extents are inferred.
4. Header fields 10-11 (`$BB/$BC`) and 18-19 (`$C9/$CA`) remain unresolved (`UNKNOWN`).
5. 15 T11 FA94 streams are structurally decoded only; header-bit-1 retained lane state and `$FF` wrap are synthetic-only unless an independent 6502 cross-check is implemented.
6. PAL-region and hardware behavior are unobserved; emulator agreement is not hardware proof.
7. Special rooms `0x7A-$7F` branch behavior is static-only.

These are recorded as explicit limitations, not blockers.

## 11. Automatic preflight decision

| Criterion | Result | Evidence |
|---|---|---|
| Existing project state internally consistent | PASS | 33/33 hashes match; baseline 203 tests pass; inventory invariants match report |
| Protected input hashes match inspection report | PASS | §1 |
| Existing test suite passes | PASS | 203 passed in 13.03s |
| Phase 6 engine exposes sufficient APIs for additive integration | PASS | §3 |
| New implementation can remain isolated from protected files | PASS | §6, §7; new files only |
| Semantic-model migration can preserve existing records | PASS | §4 |
| Capture infrastructure available or limitations accommodated | PASS | §8; MesenCE and FCEUX available |
| No unresolved critical ambiguity making implementation unsafe/invalid | PASS | §10 limitations are non-blocking and documented |

**DECISION: PREFLIGHT PASSED — proceed automatically to Phase 7 implementation, capture experiments, testing and final acceptance.**
