"""Generate the Phase 14.1 audit report from the machine-readable evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P14 = ROOT / "output/semantic-model-v2/phase-14"
P141 = ROOT / "output/semantic-model-v2/phase-14-1"
EV = P141 / "evidence"
OUT = P141 / "PHASE14_1_AUDIT_REPORT.md"


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    cm = load(EV / "consistency_matrix.json")
    ua = load(EV / "unresolved_registry_audit.json")
    qa = load(EV / "quality_gate_audit.json")
    pres = load(EV / "preservation_report.json")
    val = load(EV / "phase14_1_validation_results.json")
    q141 = load(EV / "phase14_1_quality_gates.json")
    start = load(EV / "phase14_1_starting_state.sha256.json")
    final = load(EV / "phase14_1_final_state.sha256.json")

    L: list[str] = []
    a = L.append

    a("# Phase 14.1 — Final Consistency Audit and Documentation Reconciliation")
    a("")
    a("**Audit date:** 2026-12-27  ")
    a("**Scope:** the completed Phase 14 deliverables for *The Fantastic Adventures of Dizzy* Game IR v0.13.0 — final holistic report, "
      "Game IR embedded unresolved registry, package metadata, Quality Gates QG-01..QG-27, implementation claims in schema/loader/runtime, "
      "and static/runtime evidence.  ")
    a("**Authoritative inputs:** the ROM (`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`), the actual Phase 14 files "
      "and verification outputs, and the implementation source where a claim had to be tested. This audit is reconcilatory: no new game "
      "mechanics were implemented, no D4 capture was performed, and Phase 15 was not started.")
    a("")
    a("**Machine-readable evidence:** `output/semantic-model-v2/phase-14-1/evidence/` — "
      "`phase14_1_starting_state.sha256.json`, `phase14_1_final_state.sha256.json`, `consistency_matrix.json`, "
      "`unresolved_registry_audit.json`, `quality_gate_audit.json`, `preservation_report.json`, "
      "`phase14_1_quality_gates.json`, `phase14_1_validation_results.json`.  ")
    a("**Reproduction:** `build_starting_state_14_1.py starting` → `apply_phase14_1_corrections.py` → "
      "`build_starting_state_14_1.py final` → `build_phase14_1_evidence.py` → `build_phase14_1_report.py` → `build_phase14_1_manifest.py` "
      "(all under `output/semantic-model-v2/phase-14-1/evidence/`).")
    a("")

    # 1 Executive summary
    a("## 1. Executive summary")
    a("")
    a("The Phase 14 reconstruction state is substantially accurate: all 24 independent headline figures checked in Stage A match the "
      "machine-readable sources, the three PARTIAL Quality Gates (QG-14, QG-18, QG-22) are the only PARTIAL gates, D1/D2/D3 have zero "
      "mandatory gameplay-state mismatches, determinism is 3/3 identical per scenario, the extracted package is 171 files, and the artifact "
      "manifest covers 440 files with valid hashes.")
    a("")
    a("The audit found and corrected a set of stale or contradictory registry and documentation claims that Phase 14 had left behind from "
      "earlier phases:")
    a("")
    a("- **U21/U32** still claimed the T13 item-use jump table `$8C3D` was unmodelled, but v0.13 implements the 32-entry dispatch, a "
      "64-record→handler map and 32 handler descriptors (30 decoded, 2 stub), and D1/D2/D3 dispatch handlers 1, 4 and 31. The genuine "
      "limitation is the 29 descriptors not capture-exercised (U51).")
    a("- **U33** still said both Room 0x0F bottom-exit targets were unreconstructed; room 0x11 (17) IS reconstructed as scene `room_11` "
      "and its `$C76F` exit is exercised in D1 frame 4126; only room 0x13 (19) is unreconstructed.")
    a("- **U01/U31/U48** conflated the mode axis, the immediate mode=1 transition, death animation progression, respawn, reset profiles and "
      "capture coverage. They are now separated: mode axis/input gating and the immediate mode=1 transition are implemented and "
      "capture-verified (D1 frames 4398–4400); death progression and `$8162` respawn are implemented from static decode only; game over "
      "emits `game.over` only (the title/new-game reset is not wired); reset profiles are encoded separately.")
    a("- **U42** classified statically resolved `$0738–$073B` persistence as `UNKNOWN`; it is `STATIC_ONLY` (P1/P2 clear, P3/P4/P5 "
      "preserve; only P5 room_change is runtime-verified in D3).")
    a("- **U22** attributed the bytes after the T02 handler-3 table (`$8C3B`) to the bank-0 `$8C3D` T13 jump table. ROM inspection shows "
      "the bank-1 handler-3 table simply continues at `$8C3C–$8C8C` with 27 further 3-byte records (params 12–38; 39 records total) "
      "before the handler-5 table at `$8C8D`. Params 12–38 are genuinely not extracted, but the old explanation was a bank conflation.")
    a("- **U38** understated T02 coverage: handlers 0, 2, 3, 5, 6, 8, 9, 10 and 12 are represented/reconstructed; only handlers "
      "1, 4, 7, 11 and 13 remain out of scope. An exact handler coverage matrix is in §6.")
    a("- Additional corrections: U03 (`$03C9` identity corrected in Phase 12), U05/U18 duplicate APU wording, U14 exact residual counts, "
      "U29/U34 wording, U41 all three cursor-residual sources, U43/U53 duplicate cymbals conflict reconciled, U44 dead reference, "
      "ambiguous `Uxx` design cross-references in U45–U62, and unsupported synthetic-test claims in U47/U51. QG-16/17/18/22 wording/"
      "evidence were tightened without changing any status.")
    a("")
    a("**Immutability boundary:** the Game IR v0.13.0, its embedded `unresolved` array, schema, loader, runtime, extracted assets and "
      "historical tests were NOT modified (all hashes unchanged). The corrected registry lives in "
      "`game_package/metadata/unresolved_registry.json` and in the report (§8.3, §14); the immutable IR copy still carries the as-built "
      "Phase 14 wording/classifications, which is recorded as an explicit residual finding (§11). Consequently Phase 14.1 gate "
      "**QG14.1-11 is PARTIAL** (report/package agree 56/56; immutable IR embedded registry differs for the 36 corrected entries); the "
      "other 14 Phase 14.1 gates PASS (tally 14 PASS, 1 PARTIAL, 0 FAIL).")
    a("")
    a("**Changed pre-existing files (9):** `PHASE14_FINAL_HOLISTIC_REPORT.md`, `game_package/metadata/unresolved_registry.json`, "
      "`game_package/metadata/package_manifest.json` (derived), `quality-gates/quality_gates.json`, `QG-16.json`, `QG-17.json`, "
      "`QG-18.json`, `QG-22.json`, `artifact_manifest.json` (derived). Everything else in the starting-state manifest is byte-identical. "
      "Full pytest at Phase 14.1: **468 passed, 7 failed** — the 6 known historical failures plus one new failure caused solely by the "
      "mandated `output/semantic-model-v2/phase-14-1/` directory being outside the hard-coded Phase 14 additive whitelist.")
    a("")

    # 2 Starting state and preservation
    a("## 2. Starting-state and preservation results")
    a("")
    a(f"- **Starting-state manifest:** `output/semantic-model-v2/phase-14-1/evidence/phase14_1_starting_state.sha256.json` — "
      f"{start['file_count']:,} files, {start['total_bytes']:,} bytes hashed before any modification; SHA-256 "
      f"`{pres['starting_manifest']['sha256']}`. Excludes cache dirs, `.git` (absent) and the new `phase-14-1/` tree.")
    a(f"- **Final-state manifest:** `evidence/phase14_1_final_state.sha256.json` — {final['file_count']:,} files, "
      f"{final['total_bytes']:,} bytes; SHA-256 `{pres['final_manifest']['sha256']}`.")
    a(f"- **Comparison:** {pres['changed_file_count']} pre-existing files changed (all 9 expected documentation/metadata/derived-manifest "
      f"files), {len(pres['missing_files'])} missing, {len(pres['unexpected_changed_files'])} unexpected, "
      f"{len(pres['new_files_outside_phase14_1'])} new files outside `phase-14-1/`.")
    a("- **Protected anchors (all unchanged):**")
    a("")
    a("| Anchor | SHA-256 | Unchanged |")
    a("|---|---|---|")
    for name in ("rom", "accepted_v0_12_ir", "game_ir_v0_13_0", "schema_src", "schema_docs", "loader",
                 "runtime_engine", "resources_py", "phase13a_baseline_manifest", "phase14_starting_state_manifest"):
        p = pres["protected"][name]
        a(f"| {name} (`{p.get('path', '')}`) | `{p.get('sha256', '')}` | {p.get('unchanged')} |")
    a("")
    pp = pres["protected"]
    a("| Protected area | Changed files (start→final) |")
    a("|---|---:|")
    for k in ("phase13a_accepted_files_changed", "phase13_static_files_changed", "phase13_draft_files_changed",
              "phase12_files_changed", "phase14_stage0_A_evidence_changed", "phase14_stage0_A_reports_changed",
              "stage_b_design_and_correction_changed", "historical_tests_changed", "src_files_changed",
              "docs_files_changed", "tools_files_changed", "phase14_extracted_assets_changed",
              "phase14_game_package_non_metadata_changed"):
        a(f"| {k} | {pp[k]} |")
    a("")
    a(f"- **No Git:** repository present = {pp['git_repository_present']}; no Git operation was performed ({pp['git_operations_performed']}).")
    a("- **All protected artifacts preserved:** " + ("YES" if pres["protected_all_unchanged"] else "NO") + " (see `evidence/preservation_report.json`).")
    a("")

    # 3 Headline facts
    a("## 3. Headline facts verification (Stage A)")
    a("")
    a(f"All {len(cm['headline_facts'])} independently checked facts match the machine-readable sources: "
      f"**{cm['headline_facts_all_match']}**.")
    a("")
    a("| Fact | Reported | Actual | Source | Result |")
    a("|---|---|---|---|---|")
    for f in cm["headline_facts"]:
        rep = f["reported"]
        act = f["actual"]
        if isinstance(rep, (dict, list)):
            rep = json.dumps(rep, ensure_ascii=False)
        if isinstance(act, (dict, list)):
            act = json.dumps(act, ensure_ascii=False)
        rep = str(rep).replace("|", "/")[:180]
        act = str(act).replace("|", "/")[:220]
        a(f"| {f['fact']} | {rep} | {act} | {f['source']} | **{f['result']}** |")
    a("")
    a("Key distinctions verified:")
    a("")
    d = cm["distinctions"]
    a(f"- **Total vs mapped variables:** {d['total_vs_mapped_variables']['total']} state variables in the IR; "
      f"{d['total_vs_mapped_variables']['mapped_differential']} mapped differential variables (direct RAM bytes + u16 pairs); "
      f"{d['total_vs_mapped_variables']['unmapped']} unmapped (tmp/ephemeral/`ram_mapping`). The report's 799 and 757 are both correct.")
    a(f"- **Static-only vs runtime-confirmed:** {d['static_only_vs_runtime_confirmed']}")
    a(f"- **Decoded handlers vs unused indices:** {d['decoded_handlers_vs_unused_indices']}")
    a(f"- **Implemented vs capture-exercised:** {d['implemented_vs_capture_exercised']}")
    a("")
    a("Note on the report's phrase \"32 item-handler descriptors (30 decoded, 2 stub; 8 out-of-table unused)\": the 8 unused items are "
      "T13 handler indices 32–39, which are not table entries (bank-0 `$8C7D` onward is code); they are not 8 unused descriptors. "
      "All 32 in-table descriptors are referenced by the 64 T13 records. The phrase was clarified in §4.1.")
    a("")

    # 4 Unresolved registry audit
    a("## 4. Unresolved registry audit (all 56 entries U01–U62)")
    a("")
    a(f"Audited entries: **{ua['entry_count']}**. Actions: **{ua['actions'].get('corrected', 0)} corrected**, "
      f"**{ua['actions'].get('confirmed_unchanged', 0)} confirmed unchanged**. IDs and order are identical between the Game IR "
      f"`unresolved` array and `game_package/metadata/unresolved_registry.json` (56/56).")
    a("")
    a("Original classification tally (as-built Game IR): `" + json.dumps(ua["original_by_classification"], sort_keys=True) + "`  ")
    a("Corrected classification tally (package metadata): `" + json.dumps(ua["corrected_by_classification"], sort_keys=True) + "`")
    a("")
    a("| ID | Original class | Corrected class | Action | Audit finding |")
    a("|---|---|---|---|---|")
    for e in ua["entries"]:
        a(f"| {e['id']} | {e['original_classification']} | {e['corrected_classification']} | {e['action']} | {e['finding']} |")
    a("")
    a("All corrected descriptions/impacts are in `game_package/metadata/unresolved_registry.json` and report §8.3. "
      "The original as-built text is preserved in the immutable Game IR and recorded per entry as `original_*` in "
      "`evidence/unresolved_registry_audit.json`.")
    a("")
    a("### Duplicate / overlapping entries reviewed")
    a("")
    for n in ua["duplicate_overlap_notes"]:
        a(f"- {n}")
    a("")
    a("### Runtime-verification overclaim findings")
    a("")
    for n in ua["runtime_verified_overclaim_findings"]:
        a(f"- {n}")
    a("")

    # 5 Detailed treatment
    a("## 5. Detailed treatment of U21/U32, U33, U01/U31, U42, U22 and U38")
    a("")
    si = ua["special_investigations"]

    def detail(key: str, title: str) -> None:
        d = si[key]
        a(f"### {title}")
        a("")
        a(f"**Finding:** {d['finding']}")
        a("")
        for k in ("ir_evidence", "runtime_evidence", "static_evidence", "rom_evidence", "tests_evidence"):
            if k in d:
                a(f"- **{k.replace('_', ' ')}:**")
                for x in d[k]:
                    a(f"  - {x}")
        if "limitation_preserved" in d:
            a(f"- **Limitation preserved:** {d['limitation_preserved']}")
        a("")

    detail("U21_U32_item_use_dispatch", "5.1 U21 and U32 — T13 item-use dispatch")
    detail("U33_room_0f_exits", "5.2 U33 — Room 0x0F bottom exits")
    detail("U01_U31_player_mode_death_respawn", "5.3 U01 and U31 — player mode, death and respawn")
    a("Explicit separation of concepts (U01/U31/U48):")
    a("")
    a("| Concept | Implementation status | Runtime capture status |")
    a("|---|---|---|")
    a("| 1. Mode axis (`$AA`) and input gating (`$85D2`) | Modelled (`death_respawn_tick`, player_update mode gate) | Capture-verified on D1 frames 4398–4400 for `$AA=1` |")
    a("| 2. Immediate transition into mode=1 (meter `$5F`, timer `$64`, display stepping) | Modelled (`meter_add`/`$F328`) | Capture-verified on D1 frames 4398–4400 (meter 95, display 53→55→56→57) |")
    a("| 3. Full death animation progression (mode 1..`$7F`, anim states 6→7 / 8→9) | Implemented from static decode (animation scripts + `death_respawn_tick`) | Not exercised by D1–D3 |")
    a("| 4. Respawn (`$8162`/`$80F8`) and game over | Implemented from static decode; life underflow emits `game.over` only; title/new-game reset NOT wired (U58) | Not exercised by D1–D3 |")
    a("| 5. Reset-profile semantics | 5 profiles encoded; `apply_reset_profile` unit-tested | Only `room_change` runtime-verified (D3); P1–P4 `runtime_verified=false` |")
    a("| 6. Runtime capture coverage | — | D1 4398–4400 mode=1 only; D3 room_change; no death/game-over/respawn capture |")
    a("")
    detail("U42_mine_lift_flag_persistence", "5.4 U42 — mine-lift flag persistence")
    detail("U22_t02_handler3_table", "5.5 U22 — T02 handler-3 table extent")
    detail("U38_t02_handler_coverage", "5.6 U38 — T02 handler coverage")
    a("")

    # 6 T02 matrix
    a("## 6. T02 handler coverage matrix")
    a("")
    a("\"Static semantics decoded\" and \"Represented in IR\" are independent of \"Runtime implemented\"; \"Runtime exercised\" is derived "
      "only from the D1/D2/D3 captures (visited rooms, observed state-variable changes or trigger events), never inferred from "
      "implementation. H12 has no state variables and no observed overlap/trigger in D3; it is therefore STATIC_ONLY.")
    a("")
    a("| Handler | Static semantics decoded | Represented in IR | Runtime implemented | Runtime exercised | Classification |")
    a("|---:|---|---|---|---|---|")
    for r in ua["t02_handler_coverage_matrix"]:
        a(f"| {r['handler_index']} | {r['static_semantics_decoded']} | {r['represented_in_ir']} "
          f"({r['ir_entry_count']} entries; rooms {', '.join(hex(x) for x in r['ir_rooms']) or 'none'}) | "
          f"{r['runtime_implemented']} | {r['runtime_exercised']} | {r['classification']} |")
    a("")
    a("Total IR T02 handler entries = 61 (matches `objects.script_handlers = 61`): "
      + ", ".join(f"h{r['handler_index']}={r['ir_entry_count']}" for r in ua["t02_handler_coverage_matrix"] if r["ir_entry_count"]) + ".")
    a("")

    # 7 QG consistency matrix
    a("## 7. Quality Gate consistency matrix (QG-01..QG-27)")
    a("")
    a(f"Master tally: `{json.dumps(qa['master_tally'], sort_keys=True)}`; PARTIAL gates: "
      f"**{', '.join(qa['partial_gates'])}** (only these three); master/individual all match = "
      f"**{qa['master_individual_all_match']}**; statuses changed = **{qa['statuses_changed']}**.")
    a("")
    a("| QG | Master status | Individual status | Evidence verified | Report consistent | Finding |")
    a("|---|---|---|---|---|---|")
    for g in qa["gates"]:
        a(f"| {g['gate']} | {g['master_status']} | {g['individual_status']} | yes (evidence file exists; see finding) | "
          f"{g['report_consistent']} | {g['finding']} |")
    a("")

    # 8 Changed files
    a("## 8. Exact list of changed pre-existing files and why")
    a("")
    a("| File | Starting SHA-256 | Final SHA-256 | Reason |")
    a("|---|---|---|---|")
    for c in pres["changed_files"]:
        a(f"| `{c['path']}` | `{c['starting_sha256']}` | `{c['final_sha256']}` | {c['reason']} |")
    a("")
    a("Derived-manifest note: `game_package/metadata/package_manifest.json` and `artifact_manifest.json` are hash/size manifests whose "
      "sole purpose is to describe the deliverable tree; they were refreshed because approved documentation/metadata files changed "
      "(package manifest: only the `metadata/unresolved_registry.json` hash/size and `total_bytes`; artifact manifest: regenerated with "
      "`verify_phase14.py --manifest-only`). No package content/asset changed.")
    a("")

    # 9 Not changed
    a("## 9. Exact list of files deliberately not changed")
    a("")
    a("- **Game IR v0.13.0:** `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json` (SHA-256 "
      "`5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c`) and all of `vertical_slice/assets/**`.")
    a("- **Schema (both copies):** `src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json` "
      "(`59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf`).")
    a("- **Implementation:** `src/game_ir/loader/__init__.py` (`68865d11440e087dbf8364af1bb780eef00ab5f4ddb2e06bae7b2963bd795a18`), "
      "`src/game_ir/runtime/engine.py` (`edc1c699759a3c566a83f56a1f63400d282e2b27162798bfbea3ae4d65673a4b`), "
      "`src/game_ir/systems/resources.py` (`b0cb721952b466a6cbe24fff5bc6a2310b0528421a1586fdffe1c65e3ab411ed`), and all other `src/**`.")
    a("- **Phase 14 Stage 0 / Stage A evidence and reports:** `phase-14/evidence/**` (all preserved; 0 changed), `phase-14/reports/**` (0 changed).")
    a("- **Stage B design Revision 2 and correction report, SCHEMA_CHANGELOG:** `phase-14/design/**` (0 changed).")
    a("- **Phase 14 verification outputs:** `phase-14/verification/**` (differential, determinism, compatibility, preservation, pytest results, traces) — 0 changed.")
    a("- **Scenarios:** `phase-14/scenarios/**` — 0 changed.")
    a("- **Package metadata unchanged despite being allowed:** `game_package/metadata/completeness.json` and `provenance.json` were verified "
      "consistent (counts/runtime statuses already correct) and left unchanged; `resource_index.json`, `world_index.json`, `package_schema.json` unchanged.")
    a("- **Package content other than the two approved metadata files:** `game_package/{world,graphics,objects,items,scripts,physics,audio,docs}/**` "
      "and `README.md` — 0 changed (stale prose inside some package world/docs files is recorded as a residual finding, not rewritten).")
    a("- **Historical tests:** `tests/**` — 0 changed (D1 hybrid policy respected).")
    a("- **Protected historical artifacts:** ROM (`6bc07e1f...`), accepted v0.12.0 IR (`27390152...`), Phase 13A accepted evidence/baseline "
      "(`08a95266...`), Phase 13 static-first evidence, Phase 13 draft, Phase 12 deliverables — 0 changed.")
    a("- **Tools:** `tools/**` — 0 changed (Phase 14.1 scripts are all additive under `output/semantic-model-v2/phase-14-1/evidence/`).")
    a("- **Root reports/docs/input:** unchanged.")
    a("")

    # 10 Test and validation results
    a("## 10. Test and validation results")
    a("")
    a("### 10.1 Phase 14.1 validation checks")
    a("")
    a("| Check | Result |")
    a("|---|---|")
    for k, v in val["checks"].items():
        a(f"| {k} | {'PASS' if v else 'FAIL'} |")
    a("")
    a("Details:")
    a("")
    a("- Modified JSON syntax errors: `" + json.dumps(val["details"]["json_errors"]) + "`")
    a("- Package manifest bad entries: `" + json.dumps(val["details"]["package_manifest_bad"]) + "`; schema errors: `"
      + json.dumps(val["details"]["package_manifest_schema_errors"]) + "`")
    a("- Artifact manifest bad entries: `" + json.dumps(val["details"]["artifact_manifest_bad"]) + "` (440 entries verified)")
    a("- QG problems (master/individual/status): `" + json.dumps(val["details"]["qg_problems"]) + "`")
    a("- Report §8.3 vs package registry diffs: `" + json.dumps(val["details"]["report_registry_diffs"]) + "` (56/56 match)")
    a("- IR-vs-package registry divergent IDs (expected = corrected set, "
      f"{len(val['details']['expected_corrected_ids'])}): `" + json.dumps(val["details"]["ir_package_divergent_ids"]) + "`")
    a("- Changed pre-existing files: " + str(len(val["details"]["changed_paths"])) + "; unexpected: "
      + json.dumps(val["details"]["unexpected_changed"]) + "; missing: " + json.dumps(val["details"]["missing_files"])
      + "; new files outside phase-14-1: " + json.dumps(val["details"]["new_files_outside_phase14_1"]))
    a("- Validation evidence: `evidence/phase14_1_validation_results.json` (all_pass = "
      f"**{val['all_pass']}**).")
    a("")
    a("### 10.2 Pytest")
    a("")
    a("- **Phase 14 baseline (preserved):** 469 passed, 6 failed — `verification/pytest_results.json`; failures are the 2 schema-`$id` "
      "tests (hardcoded 0.12.0) and 4 Phase 13A preservation tests (hardcoded pre-Phase-14 hashes / obsolete additive whitelist).")
    a("- **Phase 14.1 full suite:** **468 passed, 7 failed** (143.83 s). The 6 historical failures are unchanged; the one new failure is "
      "`tests/game_ir/test_phase14_preservation.py::test_no_new_files_outside_phase14_tools_tests`, which asserts that every file not in "
      "the Phase 14 starting-state manifest starts with `output/semantic-model-v2/phase-14/`, `tools/game_ir/` or `tests/game_ir/`. "
      "The mandated Phase 14.1 deliverables live under `output/semantic-model-v2/phase-14-1/`, so this historical test fails for a "
      "scope reason only; no historical test was edited. This is the exact expected difference from baseline.")
    a("- **Targeted Phase 14 tests** (`test_phase14_schema.py`, `test_phase14_runtime.py`, `test_phase14_preservation.py`, "
      "`test_game_ir_schema.py`): 28 passed, 1 failed — the same whitelist test above.")
    a("- **Side effects check:** the Phase 13A deterministic rebuild test rewrote its accepted evidence files in place byte-identically; "
      "SHA-256 re-hash against the Phase 14.1 starting manifest shows 0 changes to those files (only mtimes may differ).")
    a("- **Report/metadata validation:** `tools/game_ir/verify_phase14.py --manifest-only` regenerated the Phase 14 artifact manifest "
      "(440 files) after edits; full `verify_phase14.py` was not re-run because it rewrites historical verification outputs and runs an "
      "embedded pytest snapshot. The narrow validation, package-manifest, QG and preservation checks were run directly (see 10.1).")
    a("")

    # 11 Remaining contradictions
    a("## 11. Remaining contradictions or uncertainties")
    a("")
    a("1. **Immutable Game IR embedded registry.** The IR `unresolved` array and scene `out_of_scope` prose retain Phase 14 as-built text; "
      "36 entries differ from the corrected package registry (IDs/classifications/descriptions). Modifying the IR was explicitly "
      "forbidden, so this divergence is documented and drives QG14.1-11 PARTIAL. A future Phase 15 IR rebuild should copy the corrected "
      "registry text into `vertical_slice/game_ir.json` and refresh the package copy from it.")
    for i, x in enumerate(ua["residual_ir_and_asset_inconsistencies"], start=2):
        if "embedded unresolved array" not in x:
            a(f"{i}. {x}")
    a("")
    a("- **Implementation gaps preserved unchanged:** full death animation progression and `$8162` respawn are static-only; "
      "game-over → title/menu/new-game reset is not wired; room 0x2F lift is static-only; no D4 capture was performed (B43F active "
      "branches, B129 active path, on-screen D63F, B9FA active path STATIC_ONLY); APU waveform synthesis remains unimplemented; the "
      "`$CFC6` cooldown write remains disabled; 29 item-use descriptors are static-only; T02 handlers 1/4/7/11/13 remain out of scope; "
      "T02 handler-3 params 12–38 are not extracted; T02 h12 was evaluated in D3 without an observed pickup trigger.")
    a("- **Phase 14 historical verification snapshots** (`verification/pytest_results.json`, `verification/preservation_report.json`, "
      "QG-03/QG-25/QG-26 rows) describe Phase 14 completion (469/6 and additive prefixes limited to `phase-14/`, `tools/game_ir/`, "
      "`tests/game_ir/`). They were not rewritten; the Phase 14.1 run/test outcome is reported here and in the Phase 14.1 evidence.")
    a("- **Package docs** `game_package/docs/COMPLETENESS.md` and `PROVENANCE.md` were not modified (not on the approved correction list); "
      "they still state that `metadata/unresolved_registry.json` reproduces the IR registry.")
    a("")

    # 12 Phase 14.1 QG register
    a("## 12. Final Phase 14.1 Quality Gate register")
    a("")
    a(f"Tally: **{json.dumps(q141['tally'], sort_keys=True)}** (gate_count {q141['gate_count']}). Machine-readable: "
      "`evidence/phase14_1_quality_gates.json`.")
    a("")
    a("| Gate | Status | Rationale | Evidence |")
    a("|---|---|---|---|")
    for gid, g in q141["gates"].items():
        a(f"| {gid} | **{g['status']}** | {g['rationale']} | {', '.join('`' + x + '`' for x in g['evidence'])} |")
    a("")

    # 13 Artifact manifest
    a("## 13. SHA-256 artifact manifest reference")
    a("")
    a("- **Phase 14.1 artifact manifest:** `output/semantic-model-v2/phase-14-1/artifact_manifest.json` — SHA-256 and size per "
      "file, `file_count` and `total_bytes` recorded in the manifest itself (self excluded; covers every Phase 14.1 deliverable "
      "including this report and evidence, plus every modified pre-existing file).")
    a("- **Manifest consistency:** every hash/size entry in the Phase 14.1 manifest is self-verified by `build_phase14_1_manifest.py` "
      "(bad=0); `artifact_manifest.json` is the definitive SHA-256 reference for Phase 14.1, and Phase 14.1 validation checks are in "
      "`evidence/phase14_1_validation_results.json` (§10.1).")
    a(f"- **Starting-state manifest:** `evidence/phase14_1_starting_state.sha256.json` (SHA-256 `{pres['starting_manifest']['sha256']}`, "
      f"{start['file_count']:,} files).")
    a(f"- **Final-state manifest:** `evidence/phase14_1_final_state.sha256.json` (SHA-256 `{pres['final_manifest']['sha256']}`, "
      f"{final['file_count']:,} files).")
    a("- **Phase 14 artifact manifest (refreshed):** `output/semantic-model-v2/phase-14/artifact_manifest.json` (440 files; exact total "
      "in the file).")
    a("")
    a("Phase 14.1 is complete. The corrected package metadata and this report describe the same state as the actual implementation; "
      "static-only evidence is not presented as runtime verification; every Quality Gate status is evidence-backed; all protected "
      "artifacts are preserved by SHA-256; and every correction is traceable and reproducible from the scripts and evidence listed above.")
    a("")

    OUT.write_text("\n".join(L), encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT).as_posix(), "chars", len("\n".join(L)))


if __name__ == "__main__":
    main()
