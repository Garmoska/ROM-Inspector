"""Phase 7 tests: semantic model migration, Evidence, artifacts, determinism and preservation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from rom_inspector import phase7_verify as p7

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = REPO_ROOT.parent / "mesence-recon" / "experiments"


def _experiments_available() -> bool:
    return all(
        (EXPERIMENTS_ROOT / name).is_dir()
        for name in (p7.EXPERIMENT_A_ID, p7.EXPERIMENT_B_ID)
    )


pytestmark = pytest.mark.skipif(
    not _experiments_available(),
    reason="Phase 7 external MesenCE capture experiments are not present beside the repository",
)


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("phase7-pipeline")
    outcome = p7.run_phase7(REPO_ROOT, output_dir=out_dir)
    return outcome


def _load(outcome, name):
    return json.loads(outcome["artifacts"][name].decode("utf-8"))


def test_pipeline_result_summary_and_criteria(pipeline):
    summary = pipeline["result_summary"]
    assert summary["status"] == "passed"
    assert summary["room0_regression_status"] == "passed"
    assert summary["room0e_static_status"] == "passed"
    assert summary["room0e_capture_verification_status"] == "passed"
    assert summary["room0e_reachability_class"] == "state_injected_harness_not_natural_reachability"
    assert summary["room0_operations"] == 31
    assert summary["room0_writes"] == 31648
    assert summary["room0_frame960_known_bytes"] == 8192
    assert summary["room0_frame960_unknown_bytes"] == 0
    assert summary["room0_frame960_mismatches"] == 0
    assert summary["room0e_fresh_operations"] == 19
    assert summary["room0e_fresh_known_bytes"] == 7840
    assert summary["room0e_fresh_unknown_bytes"] == 352
    assert summary["room0e_carryover_prior_writer_bytes"] == 352
    assert summary["room0e_snapshots_compared"] == 32
    assert summary["room0e_snapshot_mismatches"] == 0
    assert summary["intermediate_snapshots_compared"] == 17
    assert summary["intermediate_snapshot_mismatches"] == 0
    assert summary["fa94_streams_structural"] == 19
    assert summary["fa94_streams_independently_cross_checked"] == 19
    assert summary["fa94_streams_runtime_corroborated"] == 4
    assert summary["synthetic_retained_lane_streams_tested"] >= 100
    assert summary["synthetic_retained_lane_mismatches"] == 0
    assert summary["synthetic_zero_page_wrap_cases"] >= 1
    assert summary["preservation_status"] == "passed"
    assert summary["preservation_files_checked"] == 992
    assert summary["existing_test_baseline_status"] == "not_run"  # no --test-results attached here
    criteria = {item["id"]: item["status"] for item in pipeline["criteria"]}
    for cid in ("AC-01", "AC-02", "AC-03", "AC-04", "AC-05", "AC-06", "AC-07",
                "AC-08", "AC-09", "AC-10", "AC-11", "AC-12", "AC-13", "AC-14", "AC-17"):
        assert criteria[cid] == "PASS", cid
    # Unattached test/determinism checks are never marked PASS.
    assert criteria["AC-15"] == "NOT RUN"
    assert criteria["AC-16"] == "NOT RUN"


def test_all_required_artifacts_written(pipeline):
    out_dir = Path(pipeline["out_dir"])
    for name in p7.ACCEPTANCE_ARTIFACTS:
        assert (out_dir / name).is_file(), name
    assert (out_dir / "capture_artifacts" / "experiment-a" / "runs" / "run-a" / "run_meta.json").is_file()
    assert (out_dir / "capture_artifacts" / "experiment-b" / "runs" / "run-injected" / "room0e_capture_metadata.json").is_file()
    assert (out_dir / "capture_artifacts" / "experiment-b" / "snapshots" / "chr_0914.bin").is_file()


def test_no_machine_specific_absolute_paths_in_portable_artifacts(pipeline):
    out_dir = Path(pipeline["out_dir"])
    portable_suffixes = {".json", ".md"}
    for path in out_dir.rglob("*"):
        if not path.is_file() or path.suffix not in portable_suffixes:
            continue
        if "capture_artifacts" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert "C:\\" not in text, path.name
        assert "C:/" not in text, path.name
        assert "/c/" not in text, path.name
        assert "Users\\" not in text, path.name


def test_semantic_model_migration_preserves_phase6_records(pipeline):
    out_dir = Path(pipeline["out_dir"])
    model = _load(pipeline, "semantic_model.v2.phase7.json")
    schema = _load(pipeline, "semantic_model.v2.phase7.schema.json")
    validation = _load(pipeline, "phase7_model_validation.json")
    assert validation["valid"] is True
    assert validation["model_schema_valid"] is True
    assert validation["schema_errors"] == []
    assert validation["phase6_base_model_valid_against_phase6_schema"] is True
    assert validation["phase7_schema_validates_phase6_model"] is True
    assert validation["deep_equality_passed"] is True
    assert validation["phase6_base_model_valid_against_phase6_schema"]
    # Schema validates model directly.
    assert list(Draft202012Validator(schema).iter_errors(model)) == []
    # Phase 6 records deep-equal.
    phase6 = json.loads((REPO_ROOT / p7.PHASE6_MODEL_REL).read_text(encoding="utf-8"))
    assert model["reconstruction_obligations"][0] == phase6["reconstruction_obligations"][0]
    assert model["reconstruction_obligations"][1] == phase6["reconstruction_obligations"][1]
    assert model["evidence"]["records"][: len(phase6["evidence"]["records"])] == phase6["evidence"]["records"]
    cl10 = next(c for c in model["claims"] if c["id"] == "CL10")
    assert cl10 == next(c for c in phase6["claims"] if c["id"] == "CL10")
    # New records.
    assert [o["id"] for o in model["reconstruction_obligations"]] == ["OBL-0001", "OBL-0002", "OBL-0003"]
    assert model["reconstruction_obligations"][2]["claim_id"] == "CL34"
    assert model["reconstruction_obligations"][2]["verification_status"] == "passed"
    assert [e["id"] for e in model["evidence"]["records"][-3:]] == ["EVD-0027", "EVD-0028", "EVD-0029"]
    new_evidence = {e["id"]: e for e in model["evidence"]["records"][-3:]}
    assert new_evidence["EVD-0027"]["kind"] == "runtime_capture"
    assert new_evidence["EVD-0027"]["confidence"] == "OBSERVED"
    assert new_evidence["EVD-0028"]["kind"] == "derived_analysis"
    assert new_evidence["EVD-0028"]["confidence"] == "STRONGLY INFERRED"
    assert new_evidence["EVD-0029"]["kind"] == "verification_execution"
    assert new_evidence["EVD-0029"]["confidence"] == "OBSERVED"
    for record in new_evidence.values():
        assert record["legacy_ids"] == []
        assert record["authority_assessment"]["status"] == "unclassified"
        assert record["authority_assessment"]["classification"] == "unclassified"
    assert model["claims"][-1]["id"] == "CL34"
    assert model["claims"][-1]["confidence"] == "STRONGLY INFERRED"
    # Phase 6 model/schema files unchanged by reading/writing pipeline outputs.
    protection = _load(pipeline, "preservation_verification.json")
    assert protection["status"] == "passed"
    assert protection["modified_count"] == 0
    assert protection["missing_count"] == 0
    assert protection["unchanged_count"] == protection["protected_files_checked"] == 992
    assert protection["key_protected_all_unchanged"] is True
    assert all(protection["phase7_semantic_preservation"].values())


def test_room0_regression_artifact(pipeline):
    record = _load(pipeline, "room0_regression.json")
    assert record["status"] == "passed"
    comparison = record["phase6_comparison"]
    assert comparison["equivalent"] is True
    assert comparison["phase6_operation_count"] == 31
    assert comparison["scenario_operation_count"] == 31
    assert comparison["static_field_differences_total"] == 0
    assert comparison["byte_payload_differences"] == 0
    assert comparison["phase6_total_writes"] == comparison["scenario_total_writes"] == 31648
    assert comparison["frame960_reconstructed_bytes_equal"] is True
    assert comparison["frame960_reconstructed_sha256"] == "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"
    assert record["frame960"]["known_bytes"] == 8192
    assert record["frame960"]["unknown_bytes"] == 0
    assert record["frame960"]["fceux_comparison"]["mismatches"] == 0
    assert record["frame960"]["mesence_comparison"]["mismatches"] == 0
    assert record["frame960_mismatches"] == 0
    assert record["correlation"]["status"] == "passed"
    assert record["correlation"]["totals"]["matched_sessions"] == 31
    assert record["correlation"]["totals"]["observed_chr_writes"] == 31648
    assert record["correlation_against_companion_capture_01"]["status"] == "passed"
    summary = record["snapshot_validation_summary"]
    assert summary["frames_compared"] == 17
    assert summary["mismatches"] == 0
    assert set(summary["in_progress_frames_validated_with_trace_prefix"]) == {
        20, 308, 621, 639, 640, 831, 852
    }
    for item in record["snapshot_validation"]:
        assert item["mismatches"] == 0
        if item["reconstruction_status"] == "in_progress":
            assert item["validation_mode"] == "in_progress_trace_prefix_state"
            assert item["partial_validation"]["evidence_only"] is True


def test_room0e_artifacts_and_comparison(pipeline):
    comparison = _load(pipeline, "chr_ram_comparison.room_0E.json")
    assert comparison["capture_classification"] == "state_injected_harness"
    assert comparison["natural_gameplay_reachability"] is False
    assert comparison["correlation_status"] == "passed"
    assert comparison["correlation"]["totals"]["observed_chr_writes"] == 47392
    assert comparison["correlation"]["totals"]["matched_sessions"] == 63
    assert comparison["correlation"]["unattributed_chr_writes"] == []
    summary = comparison["snapshot_summary"]
    assert summary["snapshots_compared"] == 32
    assert summary["mismatches"] == 0
    assert summary["all_snapshots_zero_mismatch"] is True
    assert set(summary["in_progress_frames_validated_with_trace_prefix"]) == {
        20, 308, 621, 639, 640, 831, 852, 904, 905, 908, 919, 923
    }
    stable = comparison["room_0x0E_stable_state"]
    assert stable["reconstruction_sha256"] == stable["snapshot_sha256"] == (
        "71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa"
    )
    assert stable["matches_snapshot_byte_for_byte"] is True
    assert stable["known_bytes"] == 8192 and stable["unknown_bytes"] == 0
    ret = comparison["room0_return_state"]
    assert ret["matches_snapshot_byte_for_byte"] is True
    assert ret["reconstruction_sha256"] == ret["snapshot_sha256"]
    fresh = comparison["fresh_unknown_comparison_to_snapshot_0914"]
    assert fresh["outcome"] == "partial_unknown"
    assert fresh["compared_known_bytes"] == 7840
    assert fresh["unknown_skipped_bytes"] == 352
    assert fresh["mismatches"] == 0

    catalog = _load(pipeline, "chr_ram_write_catalog.room_0E.json")
    assert catalog["operation_count"] == 63
    assert catalog["total_writes"] == 47392
    assert catalog["summary"]["all_operations_runtime_matched"] is True
    assert catalog["summary"]["room_0E_visit_operations"] == 19
    assert catalog["summary"]["room_0E_inline_decoded_bytes"] == 3936
    assert catalog["summary"]["room_0E_t13_object_blocks"] == 5
    ids = [op["operation_id"] for op in catalog["operations"]]
    assert len(ids) == len(set(ids)) == 63
    assert sorted({op["scenario_step_id"] for op in catalog["operations"]}) == ["V01", "V02", "V03", "V04"]
    for op in catalog["operations"]:
        assert op["runtime_correlation"]["status"] == "matched"
        assert op["room_id"] in (0, 0x0E)

    timeline = _load(pipeline, "chr_ram_timeline.scenario.json")
    assert len(timeline["applied_summaries"]) == 63
    assert timeline["final_coverage"]["known_bytes"] == 8192
    assert timeline["final_coverage"]["unknown_bytes"] == 0
    assert timeline["carryover"]["prior_operations_carried"] == 0
    target_ids = [t["target_id"] for t in timeline["target_states"]]
    assert "after_room0e_entry" in target_ids and "after_return_room0" in target_ids

    provenance = _load(pipeline, "chr_ram_provenance.room_0E.json")
    rows = provenance["address_provenance"]
    assert len(rows) == 8192
    assert all(row["known"] for row in rows)
    assert all(row["final_writer_operation_id"] for row in rows)
    assert all(row["write_history"] for row in rows)
    row_1910 = next(row for row in rows if row["offset"] == 0x1910)
    # 0x1910 is written by multiple early blocks (FA45(0), FA45(1), DE1C blocks, inline
    # lists); the last three writers are V03 inline 1, V03 inline 2 (overlap) and V04 inline 1.
    assert row_1910["final_writer_operation_id"] == "OP-V04-INLINE-001"
    history_ids = [entry["operation_id"] for entry in row_1910["write_history"]]
    assert len(history_ids) >= 4
    assert history_ids[-3:] == [
        "OP-V03-INLINE-001",
        "OP-V03-INLINE-002",
        "OP-V04-INLINE-001",
    ]
    assert provenance["unknown_bytes"] == 0
    assert provenance["carryover_links"]["prior_writer_bytes_at_room0e_entry"] == 352
    assert provenance["carryover_links"]["prior_writer_operations"]


def test_carryover_and_fresh_unknown_artifacts(pipeline):
    carry = _load(pipeline, "room0e_carryover.json")
    assert carry["equals_full_scenario_state"] is True
    assert carry["carryover"]["prior_operations_carried"] == 31
    assert carry["carryover"]["prior_known_bytes"] == 8192
    assert carry["combined_operations"] == 63
    assert carry["after_room0e_entry"]["known_bytes"] == 8192
    assert carry["after_room0e_entry"]["unknown_bytes"] == 0
    assert carry["after_room0e_entry"]["prior_writer_bytes"] == 352
    assert carry["after_room0e_entry"]["prior_writer_ranges"] == [
        "$07F0-$081F", "$0A90-$0ADF", "$0C80-$0CEF", "$0FB0-$0FFF", "$1D00-$1D1F"
    ]
    prior_ops = carry["after_room0e_entry"]["prior_writer_operations"]
    assert sum(prior_ops.values()) == 352
    assert all(op_id.startswith(("OP-V01-", "OP-V02-")) for op_id in prior_ops)
    fresh = carry["fresh_unknown_state"]
    assert fresh["operations"] == 19
    assert fresh["known_bytes"] == 7840
    assert fresh["unknown_bytes"] == 352
    assert fresh["reconstruction_emitted"] is False
    assert fresh["unknown_ranges"] == [
        "$07F0-$081F", "$0A90-$0ADF", "$0C80-$0CEF", "$0FB0-$0FFF", "$1D00-$1D1F"
    ]
    assert fresh["known_bytes_vs_snapshot_0914"]["mismatches"] == 0
    assert fresh["known_bytes_vs_snapshot_0914"]["unknown_skipped_bytes"] == 352
    mask = pipeline["artifacts"]["chr_ram_known_mask.room_0E_fresh_unknown.bin"]
    assert len(mask) == 8192 and sum(mask) == 7840
    assert mask[0x07F0] == 0 and mask[0x0000] == 1
    full_mask = pipeline["artifacts"]["chr_ram_known_mask.room_0E.bin"]
    assert len(full_mask) == 8192 and sum(full_mask) == 8192
    assert len(pipeline["artifacts"]["chr_ram_reconstruction.room_0E.bin"]) == 8192
    assert len(pipeline["artifacts"]["chr_ram_reconstruction.room0_return.bin"]) == 8192
    assert len(pipeline["artifacts"]["chr_ram_reconstruction.room0_regression.bin"]) == 8192


def test_fa94_artifact_epistemic_separation(pipeline):
    fa94 = _load(pipeline, "fa94_stream_validation.json")
    assert fa94["summary"]["t11_stream_count"] == 18
    assert fa94["summary"]["total_streams_validated"] == 19
    assert fa94["summary"]["structurally_decoded"] == 19
    assert fa94["summary"]["independently_cross_checked"] == 19
    assert fa94["summary"]["runtime_corroborated"] == 4
    assert fa94["summary"]["runtime_corroborated_chr_t11_indices"] == [0, 1, 14]
    assert fa94["summary"]["runtime_corroborated_nametable"] == "nametable_82DC"
    assert fa94["summary"]["runtime_unobserved_t11_indices"] == [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17]
    assert fa94["summary"]["synthetic_retained_lane_mismatches"] == 0
    assert fa94["summary"]["synthetic_zero_page_wrap_cases"] >= 1
    for stream in fa94["t11_streams"]:
        assert stream["structural_decode"] == "ok"
        assert stream["independent_6502_reference"]["executed"] is True
        assert stream["independent_cross_check_status"] == "matched"
        assert stream["independent_6502_reference"]["decoded_match"] is True
        assert stream["independent_6502_reference"]["consumed_match"] is True
        assert stream["independent_6502_reference"]["lane_state_match"] is True
        if stream["t11_index"] in (0, 1, 14):
            assert stream["runtime_corroboration"]["status"] == "runtime_corroborated"
        else:
            assert stream["runtime_corroboration"]["status"] == "not_runtime_observed"
    nt = fa94["nametable_stream"]
    assert nt["decoded_bytes"] == 2048
    assert nt["runtime_corroboration"]["status"] == "runtime_corroborated"
    assert nt["runtime_corroboration"]["observed_write_count"] == 2048
    assert nt["runtime_corroboration"]["values_match"] is True
    assert nt["excluded_from_chr_timeline"] is True
    limitation = fa94["synthetic_validation"]["header_bit_1_persisted_36_37_limitation"]
    assert limitation["divergence_demonstrated"] is True
    assert limitation["reference_first_bytes_hex"].startswith("ab")
    assert limitation["decoder_first_bytes_hex"].startswith("00")


def test_capture_manifest_and_provenance(pipeline):
    manifest = _load(pipeline, "runtime_capture_manifest.phase7.json")
    exp_a = manifest["experiments"]["experiment_a_intermediate_snapshots"]
    assert exp_a["capture_classification"] == "natural_scripted_input_schedule"
    assert exp_a["frames_captured"] == 1205
    assert exp_a["snapshot_count"] == 17
    assert exp_a["trace_completeness"]["complete"] is True
    assert exp_a["overlap_reproduction_vs_companion_capture_01"]["all_overlaps_reproduced"] is True
    assert all(check["match"] for check in exp_a["overlap_reproduction_vs_companion_capture_01"]["checks"])
    exp_b = manifest["experiments"]["experiment_b_room0e"]
    assert exp_b["capture_classification"] == "state_injected_harness"
    assert exp_b["natural_gameplay_reachability"] is False
    assert exp_b["state_injection"]["capture_classification"] == "state_injected_harness"
    assert exp_b["state_injection"]["injection"]["frame"] == 900
    assert exp_b["snapshot_count"] == 32
    assert exp_b["trace_completeness"]["complete"] is True
    assert exp_b["room_transition_findings"]["room_0x0E_entered_frame"] == 900
    assert exp_b["room_transition_findings"]["return_to_room_0_frame"] == 915
    natural = exp_b["natural_reachability_attempt"]
    assert natural["result"]["reached_room_0x0E"] is False
    assert natural["result"]["rooms_observed"] == [0]
    assert natural["result"]["visited_flag_073D_values_observed"] == [0]
    assert "not established" in natural["conclusion"].lower() or "NOT reached" in natural["conclusion"]
    # Copied snapshots match declared hashes.
    for frame, record in exp_b["snapshots"].items():
        data = pipeline["artifacts"][record["chr_artifact_path"]]
        assert p7.sha256_bytes(data) == record["chr_sha256"]
    for frame in ("914", "1000"):
        assert exp_b["snapshots"][frame]["chr_sha256"] in (
            "71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa",
            "6058c0c952ce040e867f9ecfae5614a9670ff77e209d8134bd8792a5e12710bc",
        )


def test_reports_and_scenario_index(pipeline):
    index = _load(pipeline, "scenarios.json")
    assert sorted(item["scenario_id"] for item in index["scenarios"]) == [
        "scenario_room0_phase6_regression",
        "scenario_room0e_carryover",
        "scenario_room0e_fresh_unknown",
        "scenario_room0e_state_injected",
    ]
    research = pipeline["artifacts"]["phase7_research_report.md"].decode("utf-8")
    assert "state-injected harness" in research.lower()
    assert "NOT established" in research or "not established" in research
    acceptance = pipeline["artifacts"]["ACCEPTANCE_REPORT.md"].decode("utf-8")
    assert "**Overall status: `PASSED`**" in acceptance
    assert "Natural gameplay reachability: NOT ESTABLISHED" in acceptance
    assert "state_injected_harness" in acceptance
    summary = pipeline["artifacts"]["IMPLEMENTATION_SUMMARY.md"].decode("utf-8")
    assert "room_architecture.py" in summary and "chr_ram_scenarios.py" in summary
    for item in pipeline["criteria"]:
        assert item["status"] in ("PASS", "PARTIAL", "FAIL", "NOT RUN")


def test_deterministic_regeneration(pipeline, tmp_path):
    second = p7.run_phase7(REPO_ROOT, output_dir=tmp_path / "second")
    first_hashes = {name: p7.sha256_bytes(data) for name, data in pipeline["artifacts"].items()}
    second_hashes = {name: p7.sha256_bytes(data) for name, data in second["artifacts"].items()}
    assert first_hashes == second_hashes
    # Deterministic core model raw output (separators/format stable).
    model_a = pipeline["artifacts"]["semantic_model.v2.phase7.json"]
    model_b = second["artifacts"]["semantic_model.v2.phase7.json"]
    assert model_a == model_b
    schema_a = pipeline["artifacts"]["semantic_model.v2.phase7.schema.json"]
    schema_b = second["artifacts"]["semantic_model.v2.phase7.schema.json"]
    assert schema_a == schema_b
