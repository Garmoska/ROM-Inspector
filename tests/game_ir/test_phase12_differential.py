from __future__ import annotations
from phase12_fixtures import *  # noqa: F401,F403
import json


def test_comparison_results_verdict_and_classified_differences():
    for tag, total, by_class in (
        ("a", 1089, {"TIMING_DIFFERENCE": 124, "PRESENTATION_DIFFERENCE": 738, "PRESENTATION_DERIVED_STATE_DIFFERENCE": 227}),
        ("b", 198, {"TIMING_DIFFERENCE": 47, "PRESENTATION_DIFFERENCE": 151}),
    ):
        r = load_json(VERIFY_DIR / f"comparison_{tag}.json")
        assert r["outcome"]["all_ok"] is True and all(r["outcome"].values()), (tag, r["outcome"])
        sc = r["state_comparison"]
        assert sc["mandatory_mismatch_count"] == 0 and sc["mandatory_unclassified_mismatches"] == []
        assert sc["classified_count"] == sc["mismatch_events_total"] == total
        assert sc["classified_by_class"] == by_class
        assert sc["score_match"] is True and sc["t13_persistent_bytes"]["match"] is True
        assert sc["mapped_direct_variables"] == 144 and sc["mapped_u16_variables"] == 2


def test_event_audio_oam_graphics_contracts():
    c = load_json(VERIFY_DIR / "comparison_a.json")
    assert c["events"]["sound_events"]["match"] and c["events"]["score_transitions"]["match"] and c["events"]["t13_pickups"]["match"]
    assert c["events"]["exit_transitions"]["match"] and c["events"]["load_timing"]["match"] and c["events"]["item_use"]["match"]
    assert c["audio"]["driver_state"]["mismatch_frames"] == 0 and c["audio"]["apu_register_writes"]["mismatch_frames"] == 0
    assert c["audio"]["apu_register_writes"]["writes_compared"] == 28764 and c["audio"]["driver_state"]["checks"] == 512961
    assert c["oam"]["match"] is True and c["oam"]["present_blocks_checked"] == 50
    assert c["graphics"]["mandatory_match"] is True and c["graphics"]["background_exact_checkpoints"] == 17
    assert c["determinism"]["identical_across_isolated_processes"] is True
    assert c["reference_repeatability"]["all_identical"] is True
    b = load_json(VERIFY_DIR / "comparison_b.json")
    assert b["events"]["sound_events"]["match"] and b["events"]["item_use"]["match"] and b["events"]["exit_transitions"]["match"]
    assert b["audio"]["apu_register_writes"]["writes_compared"] == 16245 and b["audio"]["driver_state"]["checks"] == 309048
    assert b["oam"]["match"] is True and b["oam"]["present_blocks_checked"] == 54
    assert b["graphics"]["mandatory_match"] is True and b["graphics"]["palette_exact_checkpoints"] == 13
    assert b["determinism"]["identical_across_isolated_processes"] is True and b["reference_repeatability"]["all_identical"] is True


def test_world_graph_and_evidence_register_integrity():
    graph = load_json(EVIDENCE_DIR / "world_graph.json")
    assert graph["schema"] == "rom-inspector-phase12-world-graph/1"
    edges = {e["edge_id"]: e for e in graph["edges"]}
    for eid in ("room0e_bottom_to_room0f", "room0f_to_room0e_probe_back15", "room0f_bottom_to_room13", "room0f_bottom_to_room11", "room13_top_to_room12"):
        assert eid in edges, eid
    assert graph["natural_vs_injected"]["state_injected_diagnostics"] == [] or all("injected" in x.get("classification", "").lower() for x in graph["natural_vs_injected"]["state_injected_diagnostics"])
    claims = load_json(EVIDENCE_DIR / "claims_register.json")
    disc = load_json(EVIDENCE_DIR / "discrepancy_register.json")
    idx = load_json(EVIDENCE_DIR / "evidence_index.json")
    assert claims["schema"].startswith("rom-inspector-phase12-") and disc["schema"].startswith("rom-inspector-phase12-")
    assert idx["schema"].startswith("rom-inspector-phase12-")
