"""Phase 7 tests: scenario engine, carryover, runtime correlation and FA94 reference."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from rom_inspector import chr_operation_discovery as od
from rom_inspector import chr_ram_scenarios as sc
from rom_inspector import chr_ram_timeline as tl
from rom_inspector import chr_ram_verifier as cv
from rom_inspector import fa94_reference as ref
from rom_inspector import room_architecture as ra

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTES = []


@pytest.fixture(scope="module")
def prg() -> cv.BankedPrg:
    return ra.load_prg(REPO_ROOT)


@pytest.fixture(scope="module")
def inventory() -> ra.RoomInventory:
    return ra.discover_room_inventory(REPO_ROOT)


def _schedule_frames():
    return [
        {
            "frame_start": frame_start,
            "frame_end": frame_end,
            "call_frame": call_frame,
            "runtime_observation": "directly_observed",
            "evidence_refs": ["EVD-0024", "EVD-0025"],
        }
        for _loader, _index, call_frame, frame_start, frame_end in tl.OBSERVED_SESSION_SCHEDULE
    ]


def _room0_dict(with_frames: bool = True):
    if with_frames:
        frames = _schedule_frames()
        frames_v1, frames_v2 = frames[:7], frames[7:]
    else:
        frames_v1 = frames_v2 = None
    return {
        "schema": sc.SCENARIO_SCHEMA,
        "scenario_id": "room0_regression",
        "description": "test",
        "initial_state": {"kind": "power_on_unknown"},
        "initial_room": 0,
        "input_script": {"windows": [{"start": 620, "end": 623, "buttons": ["start"]}]},
        "steps": [
            {
                "step_id": "V01", "room_id": 0, "path": od.PATH_INTRO_PRELUDE,
                "transition_reason": "power_on_intro", "operation_frames": frames_v1,
            },
            {
                "step_id": "V02", "visit_index": 1, "room_id": 0,
                "path": od.PATH_NEW_GAME_TRANSITION, "transition_reason": "new_game_transition",
                "operation_frames": frames_v2,
            },
        ],
        "reconstruction_targets": [
            {"target_id": "frame_0200", "description": "", "frame": 200},
            {"target_id": "frame_0240", "description": "", "frame": 240},
            {"target_id": "frame_0308", "description": "", "frame": 308},
            {"target_id": "frame_0600", "description": "", "frame": 600},
            {"target_id": "frame_0960", "description": "", "frame": 960},
            {"target_id": "after_ops", "description": "", "operation_index": 31},
            {"target_id": "after_step", "description": "", "step_id": "V02"},
        ],
    }


@pytest.fixture(scope="module")
def room0_result(prg):
    scenario = sc.scenario_from_dict(_room0_dict(with_frames=True))
    plan = sc.plan_scenario(prg, scenario)
    return sc.execute_scenario(plan)


# ---------------------------------------------------------------------------
# Scenario model / validation
# ---------------------------------------------------------------------------

def test_scenario_round_trip_and_validation():
    payload = _room0_dict(with_frames=True)
    scenario = sc.scenario_from_dict(payload)
    assert sc.validate_scenario(scenario) == []
    dumped = scenario.to_dict()
    scenario2 = sc.scenario_from_dict(dumped)
    assert scenario2.to_dict() == dumped
    assert dumped["input_script"]["sha256"] == sc.input_script_sha256(scenario.input_windows)


@pytest.mark.parametrize("mutation", [
    lambda p: p.__setitem__("initial_state", {"kind": "bogus"}),
    lambda p: p["initial_state"].__setitem__("kind", "prior_scenario_state"),
    lambda p: p.__setitem__("initial_room", 0x32),
    lambda p: p["input_script"]["windows"].append({"start": 10, "end": 5, "buttons": ["right"]}),
    lambda p: p["input_script"]["windows"].append({"start": 10, "end": 20, "buttons": ["turbo"]}),
    lambda p: p["steps"].append(dict(p["steps"][0])),
    lambda p: p["steps"][0].__setitem__("room_id", 0x0E),
    lambda p: p["steps"][0].__setitem__("path", "unknown_path"),
    lambda p: p["steps"][1].__setitem__("visit_index", 0),
    lambda p: p["reconstruction_targets"].append({"target_id": "bad_selector", "description": "", "frame": 1, "operation_index": 1}),
    lambda p: p["reconstruction_targets"].append({"target_id": "bad_frame", "description": "", "frame": -1}),
    lambda p: p["reconstruction_targets"].append({"target_id": "bad_step", "description": "", "step_id": "V99"}),
    lambda p: p["reconstruction_targets"].append({"target_id": "bad_capture", "description": "", "frame": 1, "capture_ref_id": "NOPE", "snapshot_file": "x.bin"}),
    lambda p: p.setdefault("snapshot_targets", []).append({"frame": 10, "capture_ref_id": "NOPE", "snapshot_file": "x.bin"}),
])
def test_scenario_mutations_rejected(mutation):
    payload = json.loads(json.dumps(_room0_dict(with_frames=True)))
    mutation(payload)
    with pytest.raises(sc.ScenarioValidationError):
        sc.scenario_from_dict(payload)
        sc.validate_scenario(sc.scenario_from_dict(payload))


def test_invalid_room_and_operation_index_against_prg(prg):
    payload = _room0_dict(with_frames=True)
    payload["reconstruction_targets"].append({"target_id": "too_far", "description": "", "operation_index": 99})
    scenario = sc.scenario_from_dict(payload)
    with pytest.raises(sc.ScenarioValidationError):
        sc.plan_scenario(prg, scenario)


def test_operation_frames_length_validation(prg):
    payload = _room0_dict(with_frames=True)
    payload["steps"][0]["operation_frames"] = payload["steps"][0]["operation_frames"][:3]
    scenario = sc.scenario_from_dict(payload)
    with pytest.raises(sc.ScenarioValidationError):
        sc.plan_scenario(prg, scenario)


# ---------------------------------------------------------------------------
# Execution, repeated visits, overlap, unknown memory, carryover
# ---------------------------------------------------------------------------

def test_multi_visit_reentry_unique_ids_and_overlap(prg):
    payload = {
        "schema": sc.SCENARIO_SCHEMA,
        "scenario_id": "multi_visit",
        "description": "room0 -> room0E -> room0 re-entry",
        "initial_state": {"kind": "power_on_unknown"},
        "initial_room": 0,
        "input_script": {"windows": []},
        "steps": [
            {"step_id": "V01", "visit_index": 1, "room_id": 0, "path": od.PATH_ROOM_CHANGE, "transition_reason": "first_entry"},
            {"step_id": "V02", "visit_index": 2, "room_id": 0x0E, "path": od.PATH_ROOM_CHANGE, "transition_reason": "transition"},
            {"step_id": "V03", "visit_index": 3, "room_id": 0, "path": od.PATH_ROOM_CHANGE, "transition_reason": "re_entry"},
        ],
        "reconstruction_targets": [
            {"target_id": "after_v1", "description": "", "operation_index": 13},
            {"target_id": "after_v2", "description": "", "operation_index": 32},
            {"target_id": "after_v3", "description": "", "operation_index": 45},
        ],
    }
    scenario = sc.scenario_from_dict(payload)
    plan = sc.plan_scenario(prg, scenario)
    result = sc.execute_scenario(plan)
    assert plan.operation_count == 45
    ids = [op.operation_id for op in result.scenario_operations]
    assert len(ids) == len(set(ids)) == 45
    assert all(op_id.startswith("OP-V0") for op_id in ids)
    assert sum(1 for op_id in ids if "-INLINE-" in op_id) == 4 + 6 + 4
    assert result.carryover["prior_operations_carried"] == 0
    assert result.carryover["carryover_policy"].startswith("none")
    v1 = result.reconstruct_target("after_v1")
    v2 = result.reconstruct_target("after_v2")
    v3 = result.reconstruct_target("after_v3")
    assert v1["known_bytes"] == 7584 and v1["unknown_bytes"] == 608
    assert v1["unknown_ranges"] == [
        "$07F0-$081F", "$0A90-$0AEF", "$0C90-$0CEF", "$0EB0-$0FFF", "$1D00-$1D1F"
    ]
    assert v2["known_bytes"] >= v1["known_bytes"]
    assert v3["known_bytes"] >= v2["known_bytes"]
    # No silent zero-fill: unknown offsets have no value.
    state_v1 = result.timeline.reconstruct_at(operation_index=13)
    assert state_v1.value_at(0x07F0) is None
    assert state_v1.is_known(0x07F0) is False
    # Re-entry rewrites room-0 inline entries; later visit final writers supersede prior visit.
    writer = result.timeline.final_writer(0x1000)
    assert writer["operation_id"].startswith("OP-V03-")
    # $1000 is written by V01 room-0 inline 1, V02 room-0E inline 1 and V03 room-0 inline 1.
    assert result.timeline.write_count(0x1000) == 3
    # $1910 is written by V01 room-0 inline 1, V02 room-0E inline 1 + inline 2 (overlap),
    # and V03 room-0 inline 1; the last visit's writer is final.
    assert result.timeline.final_writer(0x1910)["operation_id"].startswith("OP-V03-INLINE-001")
    assert result.timeline.write_count(0x1910) == 4
    history_ids = [entry["operation_id"] for entry in result.timeline.provenance_at(0x1910)["write_history"]]
    assert any(op_id.startswith("OP-V02-INLINE-002") for op_id in history_ids)
    # Isolated room-0E visit overlap: within V02, inline entry 2 supersedes entry 1.
    isolated = result.timeline.reconstruct_at(operation_index=32)
    assert isolated.final_writer(0x1910)["operation_id"].startswith("OP-V02-INLINE-002")
    assert isolated.write_count(0x1910) == 3  # V01 inline 1 + V02 inline 1 + V02 inline 2
    assert len(result.step_results) == 3
    assert result.step_results[1].visit_index == 2
    assert result.step_results[2].visit_index == 3


def test_carryover_equals_full_chain(prg, room0_result):
    carry_dict = {
        "schema": sc.SCENARIO_SCHEMA,
        "scenario_id": "carry",
        "description": "carryover from room0",
        "initial_state": {
            "kind": "prior_scenario_state",
            "prior_scenario_id": "room0_regression",
        },
        "initial_room": 0x0E,
        "input_script": {"windows": []},
        "steps": [
            {"step_id": "V03", "visit_index": 2, "room_id": 0x0E, "path": od.PATH_ROOM_CHANGE, "transition_reason": "scripted"},
            {"step_id": "V04", "visit_index": 3, "room_id": 0, "path": od.PATH_ROOM_CHANGE, "transition_reason": "return"},
        ],
        "reconstruction_targets": [
            {"target_id": "after_0e", "description": "", "operation_index": 19},
            {"target_id": "after_return", "description": "", "operation_index": 32},
        ],
    }
    carry_scenario = sc.scenario_from_dict(carry_dict)
    carry_plan = sc.plan_scenario(prg, carry_scenario)
    carry_result = sc.execute_scenario(carry_plan, prior_timeline=room0_result.timeline)
    assert carry_result.prior_operations_count == 31
    assert len(carry_result.combined_operations) == 63
    assert carry_result.carryover["prior_known_bytes"] == 8192
    assert [op.operation_id for op in carry_result.combined_operations[:31]] == [
        op.operation_id for op in room0_result.timeline.operations
    ]
    # 352 bytes at room-0E entry retain prior room-0 final writers.
    v03 = carry_result.step_results[0]
    entry_state = carry_result.timeline.reconstruct_at(operation_index=v03.combined_operation_index_end)
    prior_ids = {op.operation_id for op in room0_result.timeline.operations}
    prior_writers = [
        offset for offset in range(8192)
        if entry_state.final_writer(offset)["operation_id"] in prior_ids
    ]
    assert len(prior_writers) == 352
    after_0e = carry_result.reconstruct_target("after_0e")
    assert after_0e["known_bytes"] == 8192 and after_0e["unknown_bytes"] == 0
    assert after_0e["reconstruction_emitted"] is True
    # Direct power-on chain with identical steps must be byte- and writer-identical.
    chain_dict = json.loads(json.dumps(_room0_dict(with_frames=False)))
    chain_dict["steps"] = chain_dict["steps"] + [
        {"step_id": "V03", "visit_index": 2, "room_id": 0x0E, "path": od.PATH_ROOM_CHANGE, "transition_reason": "scripted"},
        {"step_id": "V04", "visit_index": 3, "room_id": 0, "path": od.PATH_ROOM_CHANGE, "transition_reason": "return"},
    ]
    chain_dict["reconstruction_targets"] = [
        {"target_id": "same", "description": "", "operation_index": 50}
    ]
    chain_result = sc.execute_scenario(sc.plan_scenario(prg, sc.scenario_from_dict(chain_dict)))
    assert chain_result.timeline.reconstructed_bytes() == carry_result.timeline.reconstructed_bytes()
    assert chain_result.timeline.known_mask_bytes() == carry_result.timeline.known_mask_bytes()
    assert [
        chain_result.timeline.final_writer(offset)["operation_id"] for offset in range(8192)
    ] == [
        carry_result.timeline.final_writer(offset)["operation_id"] for offset in range(8192)
    ]


def test_external_anchor_and_initial_state_policy(prg, room0_result):
    payload = json.loads(json.dumps(_room0_dict(with_frames=False)))
    payload["initial_state"] = {"kind": "external_anchor", "anchor_note": "documented save state"}
    payload["steps"] = [
        {"step_id": "V09", "visit_index": 2, "room_id": 0, "path": od.PATH_ROOM_CHANGE,
         "transition_reason": "anchored_room_change", "operation_frames": None}
    ]
    payload["reconstruction_targets"] = [{"target_id": "after_v9", "description": "", "operation_index": 13}]
    scenario = sc.scenario_from_dict(payload)
    plan = sc.plan_scenario(prg, scenario)
    with pytest.raises(sc.ScenarioExecutionError):
        sc.execute_scenario(plan)
    result = sc.execute_scenario(plan, prior_timeline=room0_result.timeline)
    assert result.carryover["initial_state_kind"] == "external_anchor"
    assert result.carryover["anchor_note"] == "documented save state"
    power_on = sc.scenario_from_dict(_room0_dict(with_frames=False))
    power_plan = sc.plan_scenario(prg, power_on)
    with pytest.raises(sc.ScenarioExecutionError):
        sc.execute_scenario(power_plan, prior_timeline=room0_result.timeline)


def test_fresh_unknown_room0e_and_mask(prg):
    payload = {
        "schema": sc.SCENARIO_SCHEMA,
        "scenario_id": "fresh",
        "description": "fresh unknown room0E",
        "initial_state": {"kind": "power_on_unknown"},
        "initial_room": 0x0E,
        "input_script": {"windows": []},
        "step": None,
        "steps": [
            {"step_id": "V01", "visit_index": 1, "room_id": 0x0E, "path": od.PATH_ROOM_CHANGE, "transition_reason": "fresh"}
        ],
        "reconstruction_targets": [{"target_id": "fresh", "description": "", "operation_index": 19}],
    }
    del payload["step"]
    payload["frame_policy"] = {
        "multi_frame_operation_policy": "report_in_progress",
        "frame_targets_require_complete_schedule": False,
    }
    result = sc.execute_scenario(sc.plan_scenario(prg, sc.scenario_from_dict(payload)))
    target = result.reconstruct_target("fresh")
    assert target["known_bytes"] == 7840
    assert target["unknown_bytes"] == 352
    assert target["unknown_ranges"] == [
        "$07F0-$081F", "$0A90-$0ADF", "$0C80-$0CEF", "$0FB0-$0FFF", "$1D00-$1D1F"
    ]
    assert target["reconstruction_emitted"] is False
    assert "reconstruction_bytes" not in target
    assert sum(target["known_mask_bytes"]) == 7840
    assert target["known_mask_bytes"][0x07F0] == 0
    # Unknown placeholder values must never be interpreted as known; masked compare skips them.
    snapshot = bytes(target["known_values_masked"])
    cmp = sc.compare_snapshot_to_reconstruction(target, snapshot)
    assert cmp["unknown_skipped_bytes"] == 352
    assert cmp["compared_known_bytes"] == 7840
    assert cmp["mismatches"] == 0
    assert cmp["outcome"] == "partial_unknown"


# ---------------------------------------------------------------------------
# Frame policies and in-progress states
# ---------------------------------------------------------------------------

def test_frame_targets_in_progress_and_complete_boundaries(room0_result):
    f200 = room0_result.reconstruct_target("frame_0200")
    assert f200["status"] == "complete_at_frame_boundary"
    assert f200["known_bytes"] == 2512
    assert f200["unknown_bytes"] == 5680

    f308 = room0_result.reconstruct_target("frame_0308")
    assert f308["status"] == "in_progress"
    assert f308["combined_operations_applied"] == 5
    assert [item["operation_id"] for item in f308["in_progress_operations"]] == ["OP-V01-FA45-002"]
    assert f308["in_progress_operations"][0]["runtime_frame_start"] == 308
    assert f308["in_progress_operations"][0]["runtime_frame_end"] == 328
    assert f308["known_bytes"] == 3568
    assert f308["reconstruction_emitted"] is False
    # The in-progress operation is not applied (Phase 6 atomic semantics preserved).
    op_index = room0_result.reconstruct_target("after_ops")
    assert op_index["status"] == "complete_at_operation_boundary"
    assert op_index["known_bytes"] == 8192
    assert op_index["reconstruction_emitted"] is True
    assert op_index["reconstruction_sha256"] == "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"

    f600 = room0_result.reconstruct_target("frame_0600")
    assert f600["status"] == "complete_at_frame_boundary"
    assert f600["known_bytes"] == 8192
    step_target = room0_result.reconstruct_target("after_step")
    assert step_target["combined_operations_applied"] == 31
    assert step_target["reconstruction_sha256"] == op_index["reconstruction_sha256"]


def test_operation_boundary_only_policy_raises_on_in_progress(prg):
    payload = _room0_dict(with_frames=True)
    payload["frame_policy"] = {
        "multi_frame_operation_policy": "operation_boundary_only",
        "frame_targets_require_complete_schedule": True,
    }
    result = sc.execute_scenario(sc.plan_scenario(prg, sc.scenario_from_dict(payload)))
    with pytest.raises(sc.ScenarioExecutionError):
        result.reconstruct_target("frame_0308")
    assert result.reconstruct_target("frame_0240")["status"] == "complete_at_frame_boundary"


def test_frame_target_requires_complete_schedule(prg):
    scenario = sc.scenario_from_dict(_room0_dict(with_frames=False))
    result = sc.execute_scenario(sc.plan_scenario(prg, scenario))
    with pytest.raises(sc.ScenarioExecutionError):
        result.reconstruct_target("frame_0600")
    # Operation-index targets still work without runtime timing.
    assert result.reconstruct_target("after_ops")["known_bytes"] == 8192


def test_trace_prefix_partial_validation(room0_result):
    fake_correlation = {
        "sessions": [
            {
                "operation_id": "OP-V01-FA45-002",
                "status": "matched",
                "cpu_frame_write_counts": {"308": 100},
            }
        ]
    }
    evidence = sc.reconstruct_in_progress_with_trace_prefix(
        room0_result, "frame_0308", fake_correlation
    )
    assert evidence["status"] == "in_progress_trace_prefix_state"
    pv = evidence["partial_validation"]
    assert pv["operation_id"] == "OP-V01-FA45-002"
    assert pv["trace_write_count_within_frame"] == 100
    assert pv["operation_write_count"] == 4096
    assert pv["remaining_bytes_not_applied"] == 3996
    assert pv["byte_source"] == "static decoded operation payload prefix"
    assert evidence["known_values_masked"][0x07F0] is not None
    # Synthetic snapshot from the known prefix must match all compared known bytes.
    snapshot = bytes(evidence["known_values_masked"])
    cmp = sc.compare_snapshot_to_reconstruction(evidence, snapshot)
    assert cmp["mismatches"] == 0
    assert cmp["outcome"] == "in_progress_partial"
    # Non-in-progress target returns unchanged payload with partial_validation None.
    complete = sc.reconstruct_in_progress_with_trace_prefix(room0_result, "frame_0600", fake_correlation)
    assert complete["status"] == "complete_at_frame_boundary"
    assert complete["partial_validation"] is None
    # Missing correlation session is an error.
    with pytest.raises(sc.ScenarioCorrelationError):
        sc.reconstruct_in_progress_with_trace_prefix(room0_result, "frame_0308", {"sessions": []})


# ---------------------------------------------------------------------------
# Generic runtime correlation adapter (synthetic traces)
# ---------------------------------------------------------------------------

def _write_ndjson(path: Path, records):
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")


def _make_trace(tmp_path: Path, chr_writes, *, non_chr_writes=(), truncated=None, extra_cpu=None):
    """chr_writes: list of (writer_pc, ppu_address, value) in stream order."""
    cpu_records = []
    ppu_records = []
    cycle = 1000
    for pc, address, value in chr_writes:
        cpu_records.append({"f": 1, "c": cycle, "pc": pc, "a": 0x2007, "v": value})
        ppu_records.append({"f": 1, "c": cycle + 1, "pc": 0x1234, "a": address, "v": value})
        cycle += 40
    for pc, address, value in non_chr_writes:
        cpu_records.append({"f": 1, "c": cycle, "pc": pc, "a": 0x2007, "v": value})
        ppu_records.append({"f": 1, "c": cycle + 1, "pc": 0x1234, "a": address, "v": value})
        cycle += 40
    if extra_cpu:
        cpu_records.extend(extra_cpu)
    _write_ndjson(tmp_path / "cpu_ppu_reg_writes.ndjson", cpu_records)
    _write_ndjson(tmp_path / "ppu_bus_writes.ndjson", ppu_records)
    (tmp_path / "run_meta.json").write_text(
        json.dumps({
            "frames_captured": 10,
            "truncated": truncated or {"ppu_bus_writes": False, "cpu_ppu_reg_writes": False},
            "counts": {"ppu_bus_writes": len(ppu_records)},
        }),
        encoding="utf-8",
    )


def _synthetic_ops():
    op_a = tl.make_synthetic_operation(
        "OP-A", data=bytes([0x11, 0x22, 0x33, 0x44]),
        destination_start=0x0100, operation_type="de1c_tile_rle_decode",
    )
    op_b = tl.make_synthetic_operation(
        "OP-B", operation_type="explicit_fill", fill_value=0x00, fill_length=4,
        destination_start=0x0200,
    )
    return [op_a, op_b]


def test_runtime_correlation_passes_and_filters_addresses(tmp_path):
    ops = _synthetic_ops()
    writes = [(0xDF02, 0x0100 + i, value) for i, value in enumerate(bytes([0x11, 0x22, 0x33, 0x44]))]
    writes += [(0x92CF, 0x0200 + i, 0x00) for i in range(4)]
    _make_trace(
        tmp_path,
        writes,
        non_chr_writes=[(0xFB43, 0x2000, 0xAA), (0xD9E4, 0x23C0, 0x55)],
    )
    result = sc.correlate_scenario_trace(ops, tmp_path, allow_unattributed=False)
    assert result["status"] == "passed"
    assert result["pairing_checks"]["paired_1_to_1"] is True
    assert result["pairing_checks"]["cycle_delta_mismatches"] == 0
    assert result["pairing_checks"]["value_mismatches"] == 0
    assert result["chr_writes"]["observed_total"] == 8
    assert result["address_filter"]["non_chr_write_count"] == 2
    assert result["address_filter"]["excluded_from_chr_timeline"] is True
    assert result["totals"]["matched_sessions"] == 2
    assert result["totals"]["all_sessions_matched"] is True
    assert result["sessions"][0]["writer_pc_counts"] == {"$DF02": 4}
    assert result["sessions"][1]["writer_pc_counts"] == {"$92CF": 4}
    assert result["sessions"][0]["cpu_frame_write_counts"] == {"1": 4}
    timings = sc.extract_operation_timings(result)
    assert [item["operation_id"] for item in timings] == ["OP-A", "OP-B"]
    assert timings[0]["cpu_frame_start"] == 1


def test_runtime_correlation_value_mismatch(tmp_path):
    ops = _synthetic_ops()
    writes = [(0xDF02, 0x0100 + i, value) for i, value in enumerate(bytes([0x11, 0x22, 0x33, 0x44]))]
    writes[2] = (0xDF02, 0x0102, 0xFF)  # wrong value
    writes += [(0x92CF, 0x0200 + i, 0x00) for i in range(4)]
    _make_trace(tmp_path, writes)
    result = sc.correlate_scenario_trace(ops, tmp_path)
    assert result["status"] == "failed"
    assert result["sessions"][0]["status"] == "mismatch"
    assert result["sessions"][0]["value_mismatches"] == 1
    assert result["totals"]["value_mismatches"] == 1


def test_runtime_correlation_writer_pc_and_address_errors(tmp_path):
    ops = _synthetic_ops()
    writes = [(0xDF02, 0x0100 + i, value) for i, value in enumerate(bytes([0x11, 0x22, 0x33, 0x44]))]
    writes += [(0x92CF, 0x0200 + i, 0x00) for i in range(4)]
    # Wrong writer PC on first operation -> no allowed-PC match.
    bad_writer = [(0xD9E4, addr, value) for _, addr, value in writes[:4]] + writes[4:]
    _make_trace(tmp_path, bad_writer)
    result = sc.correlate_scenario_trace(ops, tmp_path)
    assert result["status"] == "failed"
    assert result["sessions"][0]["status"] == "unmatched"
    assert result["totals"]["unmatched_sessions"] == 1
    # Wrong destination address in the middle -> unmatched, not silently repaired.
    bad_addr = list(writes)
    bad_addr[1] = (0xDF02, 0x0109, 0x22)
    _make_trace(tmp_path, bad_addr)
    result = sc.correlate_scenario_trace(ops, tmp_path)
    assert result["status"] == "failed"
    assert result["totals"]["unmatched_sessions"] >= 1


def test_runtime_correlation_unattributed_handling(tmp_path):
    ops = _synthetic_ops()
    writes = [(0xDF02, 0x0100 + i, value) for i, value in enumerate(bytes([0x11, 0x22, 0x33, 0x44]))]
    writes += [(0x92CF, 0x0200 + i, 0x00) for i in range(4)]
    with_extra = [(0xDF02, 0x0500, 0x99)] + writes
    _make_trace(tmp_path, with_extra)
    result = sc.correlate_scenario_trace(ops, tmp_path, allow_unattributed=True)
    assert result["status"] == "passed"
    assert len(result["unattributed_chr_writes"]) == 1
    assert result["unattributed_chr_writes"][0]["summary"]["count"] == 1
    assert result["sessions"][0]["skipped_before_count"] == 1
    with pytest.raises(sc.ScenarioCorrelationError):
        sc.correlate_scenario_trace(ops, tmp_path, allow_unattributed=False)


def test_runtime_correlation_trace_completeness_and_pairing_failures(tmp_path):
    ops = _synthetic_ops()
    writes = [(0xDF02, 0x0100 + i, value) for i, value in enumerate(bytes([0x11, 0x22, 0x33, 0x44]))]
    writes += [(0x92CF, 0x0200 + i, 0x00) for i in range(4)]
    _make_trace(tmp_path, writes, truncated={"ppu_bus_writes": True, "cpu_ppu_reg_writes": False})
    result = sc.correlate_scenario_trace(ops, tmp_path)
    assert result["status"] == "failed"
    assert result["trace_completeness"]["complete"] is False
    assert result["trace_completeness"]["truncated"]["ppu_bus_writes"] is True
    # Missing trace file.
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(sc.ScenarioCorrelationError):
        sc.correlate_scenario_trace(ops, empty)
    # CPU/PPU count mismatch.
    mismatch_dir = tmp_path / "mismatch"
    mismatch_dir.mkdir()
    _make_trace(mismatch_dir, writes, extra_cpu=[{"f": 1, "c": 99999, "pc": 0xDF02, "a": 0x2007, "v": 1}])
    with pytest.raises(tl.RuntimeTraceError):
        sc.correlate_scenario_trace(ops, mismatch_dir)


# ---------------------------------------------------------------------------
# FA94 validation
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tables(prg):
    return tl.parse_fa94_tables(prg)


def _reference_for(prg, stream: bytes, zero_page: bytes, slot: int = 0):
    prg_bytes = bytearray(prg.prg)
    bank = 14
    base = prg.bank_base(bank)
    cpu = 0xBF00 - (slot % 3) * 0x100
    offset = bank * prg.bank_size + (cpu - base)
    prg_bytes[offset:offset + len(stream)] = stream
    scratch = cv.BankedPrg(bytes(prg_bytes))
    return ref.execute_fa94_reference(
        scratch, bank, cpu, zero_page=zero_page, max_instructions=600000
    )


def test_all_t11_streams_structural_invariants(prg, tables):
    entries = tl.parse_t11_table(prg)
    assert len(entries) == 18
    for entry in entries:
        result = tl.decode_fa45_index(prg, entry["index"])
        assert result["decoded_size"] > 0
        assert result["decoded_size"] % 16 == 0
        assert result["destination_start"] == entry["destination_ppu"]
        assert 0 <= result["destination_start"]
        assert result["destination_end"] < tl.CHR_RAM_SIZE
        base = prg.bank_base(entry["bank"])
        assert entry["source_cpu"] <= result["source_cpu_end"] < base + prg.bank_size
        assert result["consumed_bytes"] <= prg.bank_size
        # Every ROM stream has header bit 0 (fresh lane initialization): the header bit is
        # bit 7 of the second stream byte (after the unit-count byte).
        bank_data = prg.bank_data(entry["bank"])
        offset = entry["source_cpu"] - prg.bank_base(entry["bank"])
        header_bytes = bank_data[offset:offset + 2]
        assert header_bytes[0] == result["first_byte"]
        assert (header_bytes[1] & 0x80) == 0


def test_nametable_stream_82dc(prg, tables):
    result = tl.decode_fa94_stream(prg, 8, 0x82DC)
    assert len(result["decoded"]) == 2048
    assert result["consumed_bytes"] == 1615
    assert result["source_cpu_end"] == 0x892A
    assert result["first_byte"] == 0x80  # 128 units = 2,048 bytes
    stream_bytes = prg.bank_data(8)[0x82DC - 0x8000:0x82DC - 0x8000 + 2]
    assert (stream_bytes[1] & 0x80) == 0  # header bit 0


def test_independent_6502_reference_matches_all_streams(prg, tables):
    for entry in tl.parse_t11_table(prg):
        decoded = tl.decode_fa45_index(prg, entry["index"])
        reference = ref.execute_fa94_reference(prg, entry["bank"], entry["source_cpu"])
        assert reference["decoded"] == decoded["decoded"], entry["index"]
        assert reference["consumed_bytes"] == decoded["consumed_bytes"], entry["index"]
        assert reference["zero_page_after"][0x20:0x30] == decoded["zero_page_after"][0x20:0x30]
        assert reference["zero_page_after"][0x33] == decoded["zero_page_after"][0x33]
        assert reference["halted_reason"] == "returned_from_entry"
    nt = tl.decode_fa94_stream(prg, 8, 0x82DC)
    nt_ref = ref.execute_fa94_reference(prg, 8, 0x82DC)
    assert nt_ref["decoded"] == nt["decoded"]
    assert nt_ref["consumed_bytes"] == nt["consumed_bytes"]
    assert nt_ref["zero_page_after"][0x20:0x30] == nt["zero_page_after"][0x20:0x30]


def _synthetic_streams(prg, tables, *, count: int = 20, seed: int = 20271225):
    rng = random.Random(seed)
    tested = 0
    mismatches = 0
    wrap_cases = 0
    max_wrap = 0
    example = None
    for trial in range(300):
        if tested >= count:
            break
        zero = bytearray(256)
        for address in range(0x20, 0x24):
            zero[address] = rng.randrange(4)
        for address in range(0x24, 0x28):
            zero[address] = rng.randrange(4)
        for address in range(0x28, 0x2C):
            zero[address] = rng.choice([0, 1, 2, 3, 0xFF])
        for address in range(0x2C, 0x30):
            zero[address] = rng.choice([0, 1, 2, 3, 0xFF])
        unit_count = rng.randrange(1, 4)
        stream = bytearray([unit_count, 0x80 | rng.randrange(0x40)])
        stream.extend(rng.randrange(256) for _ in range(96))
        try:
            dec = tl.FA94Decoder(bytes(stream), tables, zero_page=bytes(zero)).decode()
            reference = _reference_for(prg, bytes(stream), bytes(zero), slot=trial)
        except Exception:
            continue
        tested += 1
        if dec != reference["decoded"]:
            mismatches += 1
            continue
        if reference["zero_page_wrap_events"] > 0:
            wrap_cases += 1
            max_wrap = max(max_wrap, reference["zero_page_wrap_events"])
            if example is None:
                example = {
                    "stream_prefix_hex": bytes(stream[:16]).hex(),
                    "zero_page_20_30_hex": bytes(zero[0x20:0x30]).hex(),
                    "wrap_events": reference["zero_page_wrap_events"],
                    "decoded_size": len(dec),
                }
    return tested, mismatches, wrap_cases, max_wrap, example


def test_synthetic_retained_lane_state_and_zero_page_wrap(prg, tables):
    tested, mismatches, wrap_cases, max_wrap, example = _synthetic_streams(
        prg, tables, count=20, seed=20271225
    )
    assert tested == 20
    assert mismatches == 0
    assert wrap_cases >= 1
    assert max_wrap >= 1
    assert example is not None
    assert len(example["stream_prefix_hex"]) == 32


def test_persisted_36_37_header_bit_1_limitation(prg, tables):
    zero = bytearray(256)
    zero[0x36] = 0xAB
    zero[0x37] = 0xCD
    stream = bytes([1, 0xC0]) + bytes([0xFF] * 64)
    decoder_out = tl.FA94Decoder(stream, tables, zero_page=bytes(zero)).decode()
    reference = _reference_for(prg, stream, bytes(zero))
    # The 6502 routine uses the persisted $36 pair on a leading repeat control bit;
    # the frozen Phase 6 decoder resets last immediate/buffered to 0 at call entry.
    assert reference["decoded"][0] == 0xAB
    assert decoder_out[0] == 0x00
    assert decoder_out != reference["decoded"]
    # No ROM stream has header bit 1 (bit 7 of the second stream byte), so this limitation
    # is not exercised by the ROM.
    for entry in tl.parse_t11_table(prg):
        bank_data = prg.bank_data(entry["bank"])
        offset = entry["source_cpu"] - prg.bank_base(entry["bank"])
        assert (bank_data[offset + 1] & 0x80) == 0
    nt_bytes = prg.bank_data(8)[0x82DC - 0x8000:0x82DC - 0x8000 + 2]
    assert (nt_bytes[1] & 0x80) == 0
