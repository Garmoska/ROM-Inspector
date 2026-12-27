# Phase 14 — Preflight and Working-State Preservation Report (Stage 0)

**Date:** 2026-12-26
**Working directory:** `C:\Leonov\rom-inspector` (normal directory on disk; no `.git` directory, no Git history — Git is not used in this phase)
**Accepted Game IR:** v0.12.0 (`output/semantic-model-v2/phase-12/vertical_slice/game_ir.json`, SHA-256 `2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`)
**Target Game IR:** v0.13.0

**Stage 0 status: COMPLETE — awaiting user review/approval before any modification of pre-existing files.**

No pre-existing file was modified, deleted, renamed, or restored during Stage 0. The only files created are new files under `output/semantic-model-v2/phase-14/`:

| New file | SHA-256 |
|---|---|
| `output/semantic-model-v2/phase-14/evidence/build_starting_state.py` | `f1231acba26cde10f499219916897e4c5fea545873df6a75315bface6362c273` |
| `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` | `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd` |
| `output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` | `fe20454ee1c07360ceee688cc62b9cd8a5e8833d101ff3ee7e81e9ee2aed6b91` |
| `output/semantic-model-v2/phase-14/PHASE14_PREFLIGHT_REPORT.md` | (this report; not self-hashed) |

---

## 1. ROM identity verification

| Item | Value |
|---|---|
| Path | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` |
| SHA-256 (recomputed) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| Expected SHA-256 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` — **MATCH** |
| Size | 262,160 bytes |
| Header | iNES/NES 2.0-flagged (flags7 `$48`), 16 × 16 KiB PRG banks, 0 CHR-ROM banks (CHR-RAM), mapper 71 (Codemasters BF909x) |
| Last write time | 1996-12-24 23:32:00 (unmodified) |
| Baseline record | Phase 13A manifest ROM entry matches (`sha256` + `size`) |

---

## 2. Current working-state inventory

Recomputed from disk (excluding cache directories `.pytest_cache`, `__pycache__`, `.git`):

| Scope | Files |
|---|---:|
| **Pre-Phase-14 files (starting state)** | **8,572** |
| — files in Phase 13A preservation baseline (`historical_baseline`) | 7,351 |
| — accepted Phase 13A artifacts (pre-existing, post-baseline) | 49 |
| — preserved Phase 13 draft artifacts (pre-existing) | 520 |
| — Phase 13 static-first artifacts (pre-existing) | 652 |
| Phase 14 files created so far (Stage 0, under `output/semantic-model-v2/phase-14/`) | 4 (incl. this report) |

Reconciliation with the Phase 13 report counts:

- Accepted Phase 13A = 49: 35 under `output/semantic-model-v2/phase-13a/` + 7 under `docs/phase-13a/` + 2 tests (`tests/game_ir/test_phase13a_*`) + 5 tools (`tools/game_ir/*phase13a*`). Their bytes match `output/semantic-model-v2/phase-13a/verification/repro_manifest.json` (7 deliverables + 4 schemas = all match).
- Phase 13 draft = 520: 513 under `output/semantic-model-v2/phase-13/` + 1 `docs/phase-13/PHASE13_INTERIM_INVESTIGATION_REPORT.md` + 6 draft tools (`build_phase13.py`, `build_phase13_evidence.py`, `capture_phase13.lua.tmpl`, `extract_phase13_assets.py`, `patch_schema_13.py`, `run_phase13_reference_capture.py`).
- Phase 13 static-first = 652: 643 under `output/semantic-model-v2/phase-13-static/` (642 files listed in `evidence/artifact_manifest.json` + the manifest itself) + 4 tools (`build_phase13_static.py`, `verify_phase13_static.py`, `run_phase13_static_capture.py`, `capture_phase13_static.lua.tmpl`) + 3 src modules (`room_extraction.py`, `room_render_static.py`, `phase13_analysis.py`) + 1 test (`tests/test_phase13_static.py`) + 1 root report (`PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md`). The Phase 13 report quoted 651; the on-disk count is 652 (the Phase 13 static `artifact_manifest.json` itself is the extra file not in its own list). No unexplained file exists.
- Pre-existing project baseline areas (7,351 files, from the Phase 13A manifest): `output/semantic-model-v2/phase-5..12` (19/18/145/232/594/1,409/1,253/2,623), docs (phase-1.5/3a/4/5/9/10/11/12, game-ir, mesence-reconnaissance, DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md, semantic-model-v2), `src/game_ir` 15, `src/rom_inspector` 31, `tests` 54 (23 top-level + 31 under `tests/game_ir`), `tools/fceux` 98, `tools/game_ir` 32, `input` 2, repository-root files plus other `output/` paths outside `semantic-model-v2/phase-5..12` (686).
- Test modules on disk: 51 (`tests/*.py` 23 + `tests/game_ir/*.py` 28).
- Git: `git rev-parse` not attempted; no `.git` directory present. No Git commands were used and none are planned.

Notes on the working tree as found:

1. **The four shared Game IR files currently contain a pre-existing, unapproved Phase 13 draft implementation of v0.13.0** (schema `$id` = `.../0.13.0/game-ir.schema.json`; loader supports `0.13.x`; engine implements the draft v0.13 kinds; a draft v0.13.0 IR exists at `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json` with 8 scenes and 389 variables). It loads and validates under the current loader with 0 schema errors and 0 semantic-reference errors, but it has no tests of its own and predates the Phase 13 static-first evidence. It does **not** implement the Phase 13 static-first findings (no `$B43F` model, no OAM-cursor RNG law, no collision formula, no shared-scratch model).
2. **No trustworthy copy of the pre-draft (v0.12.0-revision) schema bytes exists on disk.** The Phase 13A baseline manifest records hashes only (both schema copies `e666b912…`, loader `6bd89372…`, engine `8d173047…`). The accepted v0.12.0 **documents** themselves are intact and load (verified by passing Phase 8–12 tests). Therefore the Phase 14 v0.13.0 schema must be evolved from the current working-tree schema with explicit review of every draft definition, not restored from the v0.12 bytes (impossible without the original content).
3. **The test suite is not strictly side-effect free on file mtimes:** `tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild` re-runs `build_phase13a_evidence.py` and `build_phase13a_knowledge.py` in place, which rewrites the accepted Phase 13A evidence/knowledge files. Their bytes/hashes are unchanged (verified against `repro_manifest.json` and by the test's own before/after hash assertion), but their mtimes moved to 2026-12-26 18:10:11 +01:00. Preservation checks must compare SHA-256 content, not mtimes.

---

## 3. Phase 13A baseline recalculation

| Check | Result |
|---|---|
| Manifest path | `output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json` |
| Manifest SHA-256 (recomputed) | `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5` — **MATCH** expected |
| File count in manifest | 7,351 (metadata `file_count` = `len(files)` = 7,351) |
| Files present | 7,351 / 7,351 (0 missing) |
| Files changed | **4** (exactly the known shared files) |
| Protected artifacts | 6,333 defined by `protected_prefixes`; 6,329 byte-identical, 4 changed (the shared files) |

Changed files (baseline → current):

| Path | Baseline SHA-256 (size) | Current SHA-256 (size) | mtime (UTC) |
|---|---|---|---|
| `src/game_ir/schema/game-ir.schema.json` | `e666b9128c75bc3a2b51fb712e8ed387e6bc5b84f4c3b7be0423ed7da93f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) | 2026-12-26T15:47:04Z |
| `docs/game-ir/game-ir.schema.json` | `e666b9128c75bc3a2b51fb712e8ed387e6bc5b84f4c3b7be0423ed7da93f6993` (160,409) | `c371d8ee7a28ccd36d78b817ead5b39f3732988acbcd1dc9a39269b4e179f11e` (182,530) | 2026-12-26T15:47:04Z |
| `src/game_ir/loader/__init__.py` | `6bd89372d05e55bae8171170b2a498b58f9cba667dc3eb4b2b0a34692fe37fb8` (39,337) | `a74475d8bf84f2d6ac9608fdffb7c9743486f94f32fa7e9e8bde0ad36b23c21b` (44,846) | 2026-12-26T15:47:04Z |
| `src/game_ir/runtime/engine.py` | `8d173047dc41022b019e8bb0d5d62f39c806cb35fab9aef75892bf4cf4f7b90d` (98,914) | `61fe84f81a3b9c550674cc3703c73d60348fa9072d0a69cc5028cfc093afb8f1` (120,575) | 2026-12-26T15:58:25Z |

Timeline evidence (mtimes): Phase 13A baseline manifest created 14:58:58Z; draft edits to the four shared files 15:47:04Z–15:58:25Z; Phase 13 draft IR 15:57:24Z; Phase 13 interim report 16:04:15Z; Phase 13 static-first tools/src 16:39–16:54Z; Phase 13 static-first holistic report 16:58:45Z. The draft edits therefore happened after the Phase 13A baseline was captured and well before the Phase 13 static-first checkpoint.

---

## 4. Four shared-file differences and analysis

**Verified unchanged since the Phase 13 checkpoint.** Current hashes and sizes match exactly:

- `PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md` §10.2 (lines 46): schema `c371d8ee…f11e` / 182,530 B; loader `a74475d8…c21b` / 44,846 B; engine `61fe84f8…b8f1` / 120,575 B.
- `output/semantic-model-v2/phase-13-static/evidence/protected_artifacts_check.json` (`baseline_changed[].current_sha256/current_size`).
- `docs/phase-13/PHASE13_INTERIM_INVESTIGATION_REPORT.md` (working-tree disclosure naming the same four files).

**Preservation decision:** all four are preserved byte-for-byte as found. Nothing was restored. They are part of the current working state and are the starting point for the approved Phase 14 v0.13.0 work.

**What the draft changes actually are** (evidence: `tools/game_ir/patch_schema_13.py`, the draft IR `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json`, and the code on disk):

| File | Observed draft content |
|---|---|
| `src/game_ir/schema/game-ir.schema.json` + `docs/game-ir/game-ir.schema.json` (byte-identical to each other) | `$id` bumped from `.../0.12.0/...` to `.../0.13.0/...`; title unchanged (`Game IR v0.8.0`); 85 `$defs`. Draft additions: `t02_handler` variants `oscillating_bonus_object` (stride 5), `wandering_hazard_object` (stride 7), `horizontal_moving_platform` (stride 8), `visited_bonus_pickup` (stride 3); `item_use_rule` variant `hitbox_room_action`; `room_script_entry` kinds `region_decor_b1`, `bridge_animation`, `mine_cart_trigger`, `dynamite_blast_sequence`, `ambient_bank14_effect_befc`, `ambient_bank14_effect_bed4`, `presentation_only`, `oam_priority_pass_alt`, `bank8_presentation`, `decor_animation`, `unmodeled_script_handler`; `instr_room_scripts_tick` sub-configs for `region_decor_b1`, `bridge_animation`, `mine_cart_trigger`, `dynamite_blast_sequence`, ambient-bee1 gating fields (`gate_room_id`, `gate_world_x_hi_lt`, `gate_world_x_hi_range`, `skip_negative_clamp`); `instr_t02_handlers_tick` optional `score_var`/`score_digits`/`last_sfx_var`. |
| `src/game_ir/loader/__init__.py` | `SUPPORTED_IR_VERSION_PREFIXES` adds `"0.13."`; v0.13 feature gate requires `extensions.phase13`, `extensions.phase12`, `extensions.phase11`, `audio.driver` (and rejects `extensions.phase13` under other version labels); semantic validation for the draft kinds (strides, `hitbox_room_action`, script sub-configs). |
| `src/game_ir/runtime/engine.py` | Draft implementations of those constructs: `hitbox_room_action` (item-use dispatch comment `# v0.13: original $8BC0 dispatch runs for ANY item in the active inventory slot`, lines 838–932), `oscillating_bonus_object` (1270), `wandering_hazard_object` (1320), `horizontal_moving_platform` (1381), `visited_bonus_pickup` (1422), `region_decor_b1` (1832), `bridge_animation` (1847), `mine_cart_trigger` (1852), `dynamite_blast_sequence` (1871), ambient bank14 effects incl. `skip_negative_clamp` (1817, 2039), `vertical_lift_object` handling, pass-through presentation kinds (1887). |

**Assessment:** the draft is a coherent, schema-valid, v0.8–v0.12-compatible partial v0.13 implementation of the earlier Phase 13 conception (4 mine rooms as extra scenes with declarative handler kinds). It is unapproved, untested as v0.13, and lacks the quantitative mechanics proven by the Phase 13 static-first work. The Phase 14 design (Stage B) must explicitly decide, per draft construct, whether to retain, refine, or supersede it; and must add the verified mechanics (collision formula, T02 handler semantics, room scripts/global handlers, causal OAM-cursor RNG law, `$B252` bonus meter + `$AA` mode, mine lift state machine, item-use dispatch/queue, persistence) with provenance. No silent acceptance or silent rewrite is proposed.

---

## 5. Starting-state manifest

`output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json`

- Schema: `rom-inspector-phase14-starting-state/1`
- SHA-256: `04ddd9aba3920f13173ea995d99c4029620a4e0fe886084caad4e42b2f5e4cbd`
- Deterministic: re-running `build_starting_state.py` produces the identical hash.
- Contents:
  - `files`: all **8,572** pre-Phase-14 files with `sha256`, `size`, `origin: "pre_phase14"`, `generation` (`historical_baseline` 7,351 / `phase13a_accepted` 49 / `phase13_draft` 520 / `phase13_static_first` 652), `protected` flag. Files under `output/semantic-model-v2/phase-14/` are excluded from `files` and listed under `phase14_created_files_excluded_from_starting_state`.
  - `rom`, `phase13a_baseline` (with full recalculation: 0 missing, 4 changed), `shared_file_differences` (hashes, sizes, mtimes, role, checkpoint evidence), `protection`, `artifact_generations` (counts + complete path lists for Phase 13A accepted, Phase 13 draft, Phase 13 static-first).
- The original Phase 13A manifest was not modified (hash re-verified above).

---

## 6. Test suite execution

**Environment:** Windows 11 Pro (10.0.26300), Python 3.13.14, pytest 9.1.1, `pyproject.toml` testpaths `tests`, `pythonpath = src`, `addopts = -q`.
**Command (final, verbose):** `python -m pytest -p no:cacheprovider -o addopts="" -v`
**Complete output saved to:** `output/semantic-model-v2/phase-14/evidence/preflight_full_test_output.txt` (SHA-256 `fe20454ee1c07360ceee688cc62b9cd8a5e8833d101ff3ee7e81e9ee2aed6b91`; 449 per-test result lines).

**Result: 443 passed, 6 failed, 0 skipped, 0 errors (78.75 s).** A prior quiet run gave the identical 443/6 result. No test was skipped or excluded. Phase 13 static tests: **10/10 pass**. Phase 9/10/11/12/13A runtime, differential, extraction, audio and knowledge tests: all pass except the six listed below.

### 6.1 Failure classification

| Test | Actual failing assertion | Root cause | Classification |
|---|---|---|---|
| `tests/game_ir/test_phase11_schema.py::test_v11_schema_copies_identical_and_new_defs_present` | line 31: `sch["$id"] == ".../0.12.0/game-ir.schema.json"`; actual `$id` is `.../0.13.0/...` | Shared-file difference (draft schema bumped `$id`). All remaining assertions in the test pass (checked: docs==src, required v0.11 defs present, `resume_nmi_skip_world_x_lt` present). | **Shared-file difference** — not a regression; test hardcodes 0.12.0 as "latest schema" |
| `tests/game_ir/test_phase12_schema.py::test_v12_schema_copies_identical_and_new_defs_present` | line 31: same `$id == ".../0.12.0/..."` assertion; actual `0.13.0` | Shared-file difference (same). All remaining assertions pass (checked: v0.12 defs, `audio_pause_var`, `audio_pause_step`, `exit_load_var`, `room_change_reset`, `count_var`, all 9 kind tokens). | **Shared-file difference** — not a regression |
| `tests/game_ir/test_phase13a_preservation.py::test_baseline_files_unchanged_and_present` | `changed == []` → 4 changed files | Shared-file differences (exactly the 4; 0 missing) | **Shared-file difference** — not a regression |
| `tests/game_ir/test_phase13a_preservation.py::test_protected_artifacts_unchanged` | first mismatch `docs/game-ir/game-ir.schema.json`; also `src/game_ir/schema/game-ir.schema.json`, `src/game_ir/loader/__init__.py`, `src/game_ir/runtime/engine.py` under protected prefixes | Shared-file differences | **Shared-file difference** — not a regression |
| `tests/game_ir/test_phase13a_preservation.py::test_game_ir_and_schema_unmodified` | line 77 schema SHA `e666b912…` vs `c371d8ee…` (line 76 Phase 12 IR SHA passes; loader/engine assertions after line 77 would also fail) | Shared-file differences | **Shared-file difference** — not a regression |
| `tests/game_ir/test_phase13a_preservation.py::test_new_files_are_additive_only` | `disallowed == []` → 1,173 paths | **Obsolete preservation whitelist**: the test only whitelists Phase 13A additions (`output/semantic-model-v2/phase-13a/`, `docs/phase-13a/`, 5 tools, `tests/game_ir/test_phase13a_`). Of the 1,173 disallowed paths: 520 pre-existing Phase 13 draft artifacts, 652 pre-existing Phase 13 static-first artifacts, 1 Phase 14 Stage 0 evidence file (`preflight_full_test_output.txt`). (Re-running now would also list the manifest, builder and this report, all under `phase-14/`.) | **Obsolete whitelist** — not caused by the shared files; not a regression |

### 6.2 Summary by category

- Caused by the four shared-file differences: **5** (v11 schema-copy, v12 schema-copy, and three Phase 13A preservation hash tests).
- Caused by an obsolete preservation whitelist: **1** (`test_new_files_are_additive_only`).
- Caused by genuine regressions: **0** (all 443 other tests pass, including every v0.8–v0.12 load/validate/runtime/differential test on the current shared files).
- Caused by the environment: **0** (all dependencies present; all tests collected and ran; 0 skips).

No test was modified, weakened, skipped or deleted in Stage 0.

---

## 7. Protected artifact list

**Baseline-protected (6,333 files, from the Phase 13A manifest `protected_prefixes`):**

- `output/semantic-model-v2/phase-5`, `phase-6`, `phase-7`, `phase-8`, `phase-9`, `phase-10`, `phase-11`, `phase-12`
- `docs/phase-1.5`, `docs/phase-3a`, `docs/phase-4`, `docs/phase-5`, `docs/phase-9`, `docs/phase-10`, `docs/phase-11`, `docs/phase-12`, `docs/game-ir`
- `src/game_ir`
- `input` (ROM + archive)

Status: 6,329 byte-identical to baseline; the 4 shared files differ (pre-existing Phase 13 draft; preserved). The original ROM is byte-identical.

**Additionally protected for Phase 14 (must remain byte-identical unless explicitly approved):**

- All **49 accepted Phase 13A artifacts** (`output/semantic-model-v2/phase-13a/**`, `docs/phase-13a/**`, `tests/game_ir/test_phase13a_*`, 5 Phase 13A tools) — verified against `repro_manifest.json`.
- The Phase 13A baseline manifest itself (`08a95266…`).
- All **652 Phase 13 static-first artifacts** (evidence, captures D1/D2/D3, reports, renders, `src/rom_inspector/{room_extraction,room_render_static,phase13_analysis}.py`, static tools and test) — these are the immutable reference evidence for Phase 14 differential validation.
- All **520 preserved Phase 13 draft artifacts** (`output/semantic-model-v2/phase-13/**`, `docs/phase-13/**`, 6 draft tools) — reference material only; preserved until an explicit keep/replace decision. In particular the draft `tools/game_ir/patch_schema_13.py` must not be re-run to regenerate the schema unmodified in Phase 14.
- `PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md`, `PHASE13_STATIC_FIRST_HOLISTIC_REPORT.md`-referenced historical reports and `docs/mesence-reconnaissance/**` (part of baseline).
- `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` (this phase's baseline).
- The original ROM.

The comprehensive per-file list is `phase14_starting_state.sha256.json` → `files` (with `protected` and `generation` fields) and `artifact_generations`.

---

## 8. Proposed Phase 14 modification scope (for approval)

### 8.1 New files (always allowed, inside the Phase 14 namespace)

- Everything under `output/semantic-model-v2/phase-14/` (evidence, design, runtime, reports, root holistic report).
- New tooling: `tools/game_ir/*phase14*` (e.g., static-completion builders, IR build/verify, differential runners, quality-gate scripts).
- New tests: `tests/test_phase14_*.py` and/or `tests/game_ir/test_phase14_*.py`.
- New static-analysis modules under `src/rom_inspector/` (ROM-only, never imported by `src/game_ir/` at runtime), e.g., `phase14_analysis.py`.

### 8.2 Existing files that Phase 14 may modify — **after explicit approval, only in Phase C (design-approved implementation)**

| File | Proposed change | Reason |
|---|---|---|
| `src/game_ir/schema/game-ir.schema.json` | Evolve to the approved v0.13.0 schema | Required for Game IR v0.13.0 |
| `docs/game-ir/game-ir.schema.json` | Mirror identically (automated equality check) | Required copy synchronization |
| `src/game_ir/loader/__init__.py` | Version gate + semantic validation for approved v0.13.0 constructs, preserving v0.8–v0.12 acceptance | Required for strict validation/backward compatibility |
| `src/game_ir/runtime/engine.py` | Implement approved v0.13.0 semantics; preserve v0.8–v0.12 behavior | Required for independently executable runtime |
| (possible) additive modules under `src/game_ir/` | Only if the approved design places new systems in separate modules; no Python-specific constructs in the IR | Runtime architecture |

Explicitly **not** in scope without separate approval: any change to the ROM, accepted Phase 12/13A artifacts, Phase 13 static-first artifacts/captures, Phase 13 draft artifacts, the Phase 13A baseline manifest, or `PHASE13_*.md` reports.

### 8.3 Proposed principled update to the historical preservation/schema tests (NOT executed in Stage 0; requires approval)

The six failures are pre-existing and the four shared edits must not be silently accepted. The proposals below preserve the historical tests' original intent and avoid weakening them:

1. **Generation-aware whitelist for `test_new_files_are_additive_only`.** The test's intent is "no file was added outside the approved outputs of the phase under test." Proposal: keep the Phase 13A whitelist as a *historical generation rule* and add an explicit generation registry (e.g., `output/semantic-model-v2/phase-14/evidence/artifact_generations.json` derived from the starting-state manifest) that lists accepted generations: `phase13-draft` (preserved, 520), `phase13-static-first` (verified, 652), `phase14-approved` (prefix `output/semantic-model-v2/phase-14/` plus the approved tool/test paths). The test then rejects any file outside (Phase 13A baseline ∪ registry). Alternatively, leave the historical Phase 13A test byte-identical and add `tests/game_ir/test_phase14_preservation.py` that applies the same logic against the Phase 14 starting-state manifest; the historical test would remain red as an accurate record. **Decision requested.**
2. **Version-aware schema-`$id` assertion in `test_phase11_schema.py` / `test_phase12_schema.py`.** Their `$id == 0.12.0` assertions encode "current shared schema revision", not v11/v12 semantics (the v11/v12 documents themselves pass). Proposal: assert `$id` equals the latest *approved* version from an explicit approved-version allowlist/registry (initially `0.12.0`, and `0.13.0` once Phase 14 is accepted), while keeping every `$defs` and strictness assertion unchanged. This is stronger than hardcoding a new string because it tracks the approved-version registry.
3. **Approved shared-file transition record for `test_phase13a_preservation.py`.** The Phase 13A test's intent is "Phase 13A did not modify protected files." Proposal: keep `test_protected_artifacts_unchanged` and `test_game_ir_and_schema_unmodified` as generation-pinned checks (Phase 13A generation), and add a Phase 14 test that asserts: every protected file is either byte-identical to the Phase 13A baseline **or** equals the hash recorded in an explicit, reviewed Phase 14 transition list (the four shared files, with baseline hash, Phase 13 draft hash, and approved Phase 14 hash, documented in the design/changelog). Any other deviation fails. This documents the lineage `Phase 12 baseline → Phase 13 draft (pre-existing) → Phase 14 v0.13.0 (approved)` explicitly instead of relaxing the assertion.

No historical test will be edited until the user chooses an approach. Until then all six remain reported as failures.

---

## 9. Commands planned for Stage A (static completion) — read-only on ROM and historical artifacts

After approval of this report, Stage A will operate on the ROM and existing evidence, writing only new Phase 14 files:

1. Inspect the Phase 13 static evidence for `$B43F`, `$D63F`, `$0517-$052E`, and T02/room-script code:
   - `python` read-only inspection of `output/semantic-model-v2/phase-13-static/evidence/oam_rng_budget.json`, `evidence/collision_evidence.json`, `handlers/item_use_handlers.json`, `elevator/elevator_state_model.json`, `rooms/room_2e.json`, `rooms/room_2f.json`, and the D1/D2/D3 captures under `output/semantic-model-v2/phase-13-static/runtime/`.
2. Disassemble/inspect ROM routines `$B43F-$B684`, `$D63F` and callers, `$B9FA`, `$B252`, `$B129`, `$99A2`, `$9D1B`, `$95DA`, `$A2F9`, `$A30D`, `$FC2B`, `$F4DB`, `$F4E1`, `$F9D6`, `$F9DE`, `$BAFC`, `$9DDC`, `$8966`, `$87A5`, `$87C7`, T02 handlers 0/2/3/5/6/8/9/10/12, plus the tables `$B39E`, `$B3DA`, `$B3E2`, `$B7E2`, lift table `$9DA6`, and `$DFE0-$E03A` collision routine, using ROM-only Python (no emulator, no ROM edits).
3. Create and run new ROM-only analysis builders (new files only):
   - `tools/game_ir/build_phase14_static_completion.py` → writes
     - `output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json`
     - `output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json`
     - `output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json`
   - `tools/game_ir/verify_phase14_static.py` → checks machine-code proofs against ROM and (where applicable) D1–D3 runtime captures; writes verification output under `output/semantic-model-v2/phase-14/evidence/` / `runtime/`.
   - `python -B` style runs (no writes outside Phase 14 outputs; no edits to existing files).
4. Produce Stage A reports:
   - `output/semantic-model-v2/phase-14/reports/B43F_OAM_RNG_ANALYSIS.md`
   - `output/semantic-model-v2/phase-14/reports/METASPRITE_ANALYSIS.md`
   - `output/semantic-model-v2/phase-14/reports/STATIC_COMPLETION_REPORT.md`
5. Optional A4 death/reset: static analysis of the death/reset path first; if it cannot establish `$0738-$073B` survival and it is needed for v0.13 semantics, prepare a natural-input MesenCE experiment (no RAM injection) and stop/report before running anything that changes state.
6. Determinism check: run each builder twice and compare output hashes; record in evidence.

**Stop condition:** if any `$B43F` branch, `$D63F` descriptor effect, or shared-scratch dependency relevant to the integration scope cannot be resolved or bounded with evidence, Stage A reports the blocker and stops before Stage B.

---

## 10. Stage 0 checklist

| Item | Status |
|---|---|
| ROM SHA-256 verified | PASS (`6bc07e1f…aa05`) |
| Phase 13A manifest SHA-256 verified | PASS (`08a95266…a1a5`; unmodified) |
| Baseline recalculation | 7,351 present, 0 missing, 4 changed (known shared files) |
| Shared-file checkpoint verification | PASS — all four hashes/sizes match Phase 13 report §10.2 and `protected_artifacts_check.json` |
| Phase 13 draft / 13A accepted / 13 static assets located | PASS (520 / 49 / 652; all classified) |
| Full test suite run and saved | PASS — 443 passed, 6 failed, 0 skipped; saved output hash `fe20454e…6b91` |
| Every failure's cause determined | PASS — 5 shared-file differences, 1 obsolete whitelist, 0 regressions, 0 environment |
| Starting-state manifest | PASS — 8,572 files; SHA-256 `04ddd9ab…4cbd`; deterministic rebuild |
| Pre-existing files modified | NONE |
| Historical tests modified/weakened/skipped | NONE |
| Git used or initialized | NO |
| Ready for Stage A approval | **AWAITING USER REVIEW** |

**Proposed next action:** approve Stage 0 and authorize Stage A (static completion, read-only on the ROM and historical artifacts, new files only under `output/semantic-model-v2/phase-14/`, `tools/game_ir/*phase14*`, `src/rom_inspector/phase14_*`, `tests/*phase14*`). Also indicate the preferred approach in §8.3 (leave historical tests as-is vs. generation-aware update) for the later implementation stages.
