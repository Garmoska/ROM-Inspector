"""Phase 32-35 package evidence, coverage separation, differential and preservation tests."""
from __future__ import annotations
import hashlib, json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
EV = PKG / "evidence"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_static_and_playability_evidence():
    st = load(EV / "static_presentation_validation.json")
    assert st["all_passed"] is True and st["rooms_passed"] == 50 and st["rooms_total"] == 50
    pl = load(EV / "playability_validation.json")
    assert pl["rooms_total"] == 50
    assert pl["error_rooms"] == []
    assert pl["deterministic_rooms"] == 50
    assert pl["controlled_entry_playable"] == 49
    r16 = next(r for r in pl["rows"] if r["room_id"] == 16)
    assert r16["playability_class"] == "data_only_unreferenced_anomaly_not_promoted"
    assert "not_natural" in pl["classification"]


def test_coverage_categories_kept_separate():
    cov = load(EV / "coverage_report.json")
    assert cov["categories_are_separate"] is True
    c = cov["counts"]
    assert c["rooms_total"] == 50
    assert c["extracted"] == 50
    assert c["static_presentation_validated"] == 50
    assert c["controlled_entry_playable"] == 49
    assert c["naturally_reachable_validated"] == 8
    assert c["runtime_presentation_validated_emulator"] >= 9
    # No conflation: controlled-entry count is not silently labelled natural.
    assert c["naturally_reachable_validated"] < c["controlled_entry_playable"]
    r16 = next(r for r in cov["rows"] if r["room_id"] == 16)
    assert r16["controlled_entry_playable"] is False and r16["fully_playable"] is False


def test_t02_bank0_special_evidence_complete():
    t02 = load(EV / "t02_handler_validation.json")
    assert t02["unmodeled_t02_handlers_remaining"] == 0
    assert t02["counts"] == {"oscillating_object_h1": 3, "wandering_object_h4": 22,
                             "falling_object_h7": 7, "moving_object_h11": 27}
    assert all(v["deterministic"] for v in t02["controlled_entry_smoke"].values())
    b0 = load(EV / "bank0_mechanism_validation.json")
    assert b0["new_kind_count"] == 49
    assert b0["unmodeled_script_kinds_remaining"] == []
    assert b0["controlled_entry_errors"] == {}
    se = load(EV / "special_entry_validation.json")
    assert len(se["entries"]) == 8
    assert se["unexplained_placeholders"] == 0
    assert all(v["loaded_room"] >= 0 and v["loading_cleared"] for e in se["entries"] for v in e["variants"])


def test_emulator_captures_and_differential():
    cap = load(EV / "emulator_capture_index.json")
    ids = {c["id"]: c for c in cap["captures"]}
    assert {"natural_route_n1_0_to_0x2F", "controlled_chain_room0x13", "controlled_room0x0B_h7_drag"} <= set(ids)
    for cid in ids:
        m = load(EV / "emulator" / cid / "capture_manifest.json")
        assert m["artifact_count"] > 0 and m["artifacts"]
        assert m["validation_type"] in ("natural_controller_input_only", "controlled_entry_direct_state_injection")
        assert m["rom"]["sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    # Natural capture is controller-only: zero injections.
    natm = load(EV / "emulator/natural_route_n1_0_to_0x2F/capture_manifest.json")
    assert natm["injection_count"] == 0 and natm["validation_type"] == "natural_controller_input_only"
    # Controlled captures are honestly labelled as injection.
    assert load(EV / "emulator/controlled_room0x0B_h7_drag/capture_manifest.json")["injection_count"] > 0
    diff = load(EV / "differential_comparison.json")
    assert diff["natural"]["tick0_mismatches"] == 0
    assert diff["natural"]["mandatory_mismatch_count"] == 0
    assert diff["h7"]["post_trigger_core_total_ticks"] == 88
    assert diff["h7"]["post_trigger_core_exact_ticks"] == 88
    checks = diff["room0x13_chr_checks"]
    assert checks and all(c["exact"] for c in checks if c["to_tick"] in (180, 260, 360))


def test_room0x10_and_inherited_residuals():
    r10 = load(EV / "room0x10_analysis.json")
    assert r10["room_id"] == 16
    assert r10["aux_pointer_2"] == "$8001"
    assert r10["incoming_world_graph_refs"] == []
    assert r10["scene_presence"]["t02_handlers"] == 0
    assert r10["scene_presence"]["t13_objects"] == 0
    assert r10["scene_presence"]["stream_entries"] == 0
    assert "unreferenced" in r10["classification"]
    res = load(EV / "inherited_residuals.json")
    ids = {x["id"] for x in res["items"]}
    assert {"hidden_star_cooldown", "chr_predecessor_path", "capture_alignment",
            "dynamic_presentation", "special_transition_semantics"} <= ids


def test_transition_evidence_and_special_records():
    tr = load(EV / "transition_validation.json")
    assert tr["exit_record_total"] >= 67
    assert len(tr["special_entry_exit_records"]) >= 9
    assert all(r["status"] in ("modeled", "modeled_special_entry", "rom_no_exit_sentinel_0xFF")
               for r in tr["rows"])
