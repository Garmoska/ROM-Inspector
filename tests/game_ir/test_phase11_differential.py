from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import json


def test_comparison_results_verdict_and_no_unclassified_state_diffs():
    r = load_json(VERIFY_DIR / "comparison_results.json")
    v = r["verdict"]
    assert all(v.values()), v
    sc = r["state_comparison"]
    assert sc["mandatory_mismatch_count"] == 0 and sc["mandatory_unclassified_mismatches"] == []
    assert sc["classified_count"] == sc["mismatch_events_total"] == 16
    assert {d["field"] for d in sc["classified_timing_differences"]} == {"scroll.map_col", "room.script_start_index"}
    assert all(d["classification"] == "TIMING_DIFFERENCE" for d in sc["classified_timing_differences"])
    assert sc["score_match"] is True
    assert sc["t13_persistent_bytes"]["match"] is True and sc["t13_persistent_bytes"]["checks"] == 8 * 2702


def test_event_contracts_and_exit_timing_match():
    r = load_json(VERIFY_DIR / "comparison_results.json")["events"]
    for k in ("sound_events", "score_transitions", "t13_pickups", "t02_overlaps", "exit_list_transitions",
              "scripted_transitions", "item_use", "music_requests"):
        assert r[k]["match"] is True, k
    assert r["t13_pickups"]["records_match"] is True
    assert r["exit_list_transitions"]["load_timing_match"] is True
    assert len(r["exit_list_transitions"]["runtime_loading_ranges_ticks"]) == 5


def test_room_script_oam_graphics_and_determinism():
    r = load_json(VERIFY_DIR / "comparison_results.json")
    rs = r["room_scripts"]
    assert rs["all_observed_script_hooks_match_runtime_execution_window"] is True
    assert rs["unobserved_9390_trigger"]["reference_sfx6_calls"] == 0
    assert r["oam"]["match"] is True and r["oam"]["present_blocks_checked"] > 0
    assert r["graphics"]["mandatory_match"] is True
    assert r["graphics"]["chr_exact_checkpoints"] == r["graphics"]["background_total_checkpoints"]
    assert r["determinism"]["identical_across_isolated_processes"] is True
    assert len(r["determinism"]["isolated_runs"]) == 3


def test_world_graph_and_evidence_register_integrity():
    graph = load_json(EVIDENCE_DIR / "world_graph.json")
    assert graph["schema"] == "rom-inspector-phase11-world-graph/1"
    edges = {e["edge_id"]: e for e in graph["edges"]}
    assert edges["room0e_top_to_room13"]["modeled"] and edges["room0e_top_to_room13"]["reachability"] == "dynamically_observed_natural"
    assert edges["room13_bottom_to_room0e"]["modeled"]
    assert edges["room0e_bottom_to_room0f"]["modeled"] is False and edges["room0e_bottom_to_room0f"]["reachability"] == "dynamically_observed_natural_scene_not_implemented"
    assert edges["room13_scripted_6_to_room2"]["modeled"] is False
    assert graph["natural_vs_injected"]["state_injected_diagnostics"] == []
    claims = load_json(EVIDENCE_DIR / "claims_register.json")
    assert len(claims["items"]) >= 17 and {c["classification"] for c in claims["items"]} >= {"CONFIRMED", "DERIVED", "INFERRED", "UNKNOWN", "NOT_REACHED", "NOT_IMPLEMENTED"}
    disc = load_json(EVIDENCE_DIR / "discrepancy_register.json")
    assert len(disc["items"]) >= 12
    ev = load_json(EVIDENCE_DIR / "evidence_index.json")
    assert len(ev["items"]) >= 20 and all(i["exists"] and i["sha256"] for i in ev["items"])
