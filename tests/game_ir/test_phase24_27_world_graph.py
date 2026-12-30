"""Phase 24-27 world graph reconstruction, integrity checks and reachability tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
WG_PATH = PKG / "reconstructed/world_graph.json"
VAL_PATH = PKG / "evidence/world_graph_validation.json"


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_world_graph_inventory_complete_50_ordinary_plus_special():
    wg = load(WG_PATH)
    assert wg["schema"] == "rom-inspector-phase24-27-world-graph/1"
    assert wg["rom_sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    rooms = wg["rooms"]
    assert len(rooms) == 50
    assert sorted(int(r["room_id"]) for r in rooms) == list(range(0x00, 0x32))
    specials = set(wg["special_entries"])
    assert specials == {"0x32", "0x33", "0x7A", "0x7B", "0x7C", "0x7D", "0x7E", "0x7F"}
    assert wg["counts"]["ordinary_rooms"] == 50
    assert wg["counts"]["special_entries"] == 8


def test_world_graph_room_inventory_required_fields():
    wg = load(WG_PATH)
    for r in wg["rooms"]:
        for key in ("room_id", "room_id_hex", "region", "rom", "static_extraction",
                    "semantic_and_presentation", "transitions_out", "transitions_in",
                    "classification", "reachability", "evidence", "confidence"):
            assert key in r, f"room {r.get('room_id_hex')} missing {key}"
        assert r["classification"] in wg["classification_vocabulary"]
        assert r["evidence"]
        assert r["rom"]["raw_header_hex"]
        assert r["rom"]["map"]["bank"] == 2


def test_world_graph_transitions_complete_and_unique():
    wg = load(WG_PATH)
    trs = wg["transitions"]
    assert len(trs) == 127
    ids = [t["id"] for t in trs]
    assert len(ids) == len(set(ids))
    assert wg["counts"]["transitions_by_kind"] == {
        "exit_list": 76, "scripted_transition": 31, "secret_combo_entry": 4,
        "special_redirect": 2, "special_stub_result": 14,
    }
    for t in trs:
        for key in ("id", "kind", "source", "target", "transition_type", "source_exit",
                    "conditions", "requires_items", "requires_flags", "one_way", "state_carried",
                    "state_reset", "rom_evidence", "validation_status"):
            assert key in t, f"transition {t.get('id')} missing {key}"
        assert t["rom_evidence"]
        assert t["transition_type"] and t["validation_status"]


def test_world_graph_classifications_and_reachability():
    wg = load(WG_PATH)
    c = wg["counts"]
    assert c["naturally_reachable_rooms"] == 36
    assert c["conditionally_reachable_rooms"] == 11
    assert c["reachable_through_special_entry_rooms"] == 2
    assert c["unused_or_unreferenced_rooms"] == 1
    assert c["unknown_rooms"] == 0
    assert c["natural_observed_rooms"] == 9
    assert c["unsatisfiable_conditions"] == 2
    by_hex = {r["room_id_hex"]: r for r in wg["rooms"]}
    assert by_hex["0x10"]["classification"] == "unused_or_unreferenced"
    assert by_hex["0x10"]["transitions_in"] == []
    assert by_hex["0x2C"]["classification"] == "reachable_through_special_entry"
    assert by_hex["0x30"]["classification"] == "reachable_through_special_entry"
    assert wg["special_entry_classifications"]["0x33"]["classification"] == "unused_or_unreferenced"
    assert wg["special_entry_classifications"]["0x7A"]["classification"] == "unknown"
    for hx in ("0x11", "0x2D", "0x2E", "0x2F"):
        assert by_hex[hx]["naturally_observed"] is True
        assert by_hex[hx]["reachability"]["natural_runtime_observed"] is True
        assert by_hex[hx]["reachability"]["evidence_basis"] == "observed_natural_and_static"
    # 0x2F is conditionally reachable (wrench-controlled mine lift progression) and naturally observed
    assert by_hex["0x2F"]["classification"] == "conditionally_reachable"
    # natural observation evidence includes 0x2E -> 0x2F transition from new Phase 24-27 capture
    nat = wg["evidence"]["natural_captures"]
    assert "N1_route_to_2f_extension" in nat["captures"]
    ext_tr = [tr for tr in nat["observed_transitions"]
              if tr["from_room"] == 0x2E and tr["to_room"] == 0x2F]
    assert ext_tr and ext_tr[0]["capture"] == "N1_route_to_2f_extension"
    assert ext_tr[0]["tick"] == 7227
    # special entries: 0x32 redirect, 0x33 unsatisfiable record in room 0x12
    assert wg["special_entries"]["0x32"]["kind"] == "special_redirect_entry"
    assert "4900" in json.dumps(wg["special_entries"]["0x33"])


def test_world_graph_integrity_checks_all_pass():
    val = load(VAL_PATH)
    assert val["all_checks_pass"] is True
    checks = {c["id"]: c for c in val["checks"]}
    # mandatory 14 integrity checks
    for i in range(1, 15):
        cid = f"WG-C{i:02d}"
        assert cid in checks, f"missing {cid}"
        assert checks[cid]["ok"] is True
    # completeness checks 15..17
    assert len(checks) == 17
    for i in range(15, 18):
        cid = f"WG-C{i:02d}"
        assert cid in checks and checks[cid]["ok"] is True


def test_world_graph_reachability_analysis_consistent():
    wg = load(WG_PATH)
    ra = wg["reachability_analysis"]
    per_room = ra["per_room"]
    assert len(per_room) == 50
    for r in wg["rooms"]:
        hx = r["room_id_hex"]
        pr = per_room[hx]
        assert pr["classification"] == r["classification"]
        assert pr["natural_runtime_observed"] == r["naturally_observed"]
    assert ra["controlled_state_only_rooms"] == ["0x10"]
    assert ra["initial_state"]["room_hex"] == "0x00"
    assert len(ra["natural_closure_rooms"]) == 36
    # conditional closure includes the natural closure plus conditionally reachable rooms
    assert len(ra["conditional_closure_rooms"]) == 47
    assert set(ra["natural_closure_rooms"]) <= set(ra["conditional_closure_rooms"])
    # special-entry closure includes conditional closure plus special-entry rooms
    assert len(ra["special_entry_closure_rooms"]) == 49
    assert set(ra["conditional_closure_rooms"]) <= set(ra["special_entry_closure_rooms"])
    assert len(ra["unsatisfiable_transitions"]) == 2
    # deterministic closure output precomputed artifact copies match
    trans_doc = load(PKG / "reconstructed/world_graph/transitions.json")
    inv_doc = load(PKG / "reconstructed/world_graph/room_inventory.json")
    cov_doc = load(PKG / "reconstructed/world_graph/room_coverage_matrix.json")
    assert len(trans_doc["transitions"]) == 127
    assert len(inv_doc["rooms"]) == 50
    assert len(cov_doc["rows"]) == 50
    ra_sub = load(PKG / "reconstructed/world_graph/reachability_analysis.json")
    assert sorted(x["room_hex"] for x in cov_doc["rows"] if x["natural_observed"]) == ra_sub["natural_runtime_observed_rooms"]
