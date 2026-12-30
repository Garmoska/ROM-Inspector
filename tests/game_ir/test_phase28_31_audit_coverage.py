"""Phase 28-31 50-room audit, complexity, grouping, shared-mechanism and coverage tests."""
from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
AUDIT = PKG / "audit"
EV = PKG / "evidence"

REQUIRED_AUDIT_FIELDS = [
    "room_id", "room_hex", "dimensions", "rom", "tilemap", "palette", "chr",
    "block_map_collision", "t02", "t13", "script_stream", "exits",
    "hidden_secrets", "sprite_oam_composition", "dynamic_chr_updates",
    "room_specific_animations", "environmental_effects", "special_gameplay_mechanisms",
    "complexity", "shared_mechanism_dependencies", "evidence_provenance", "remaining_unknowns",
]


def load(name: str):
    return json.loads((AUDIT / name).read_text(encoding="utf-8"))


def test_room_audit_covers_all_50_rooms():
    doc = load("room_audit.json")
    assert doc["room_count"] == 50
    rooms = doc["rooms"]
    assert [r["room_id"] for r in rooms] == list(range(50))
    for r in rooms:
        for f in REQUIRED_AUDIT_FIELDS:
            assert f in r, (r["room_id"], f)
        assert r["rom"]["header_pointer"].startswith("$")
        assert r["rom"]["map_pointer"].startswith("$")
        assert r["tilemap"]["total_tiles"] == r["dimensions"]["width_tiles"] * r["dimensions"]["height_tiles"]
        assert r["script_stream"]["complete"] is True
        assert r["complexity"]["class"] in "ABCD"
        assert r["complexity"]["evidence"]
    # specific evidence-backed audit facts
    assert rooms[0x10]["script_stream"]["entries"] == []
    assert any("$8001" in u for u in rooms[0x10]["remaining_unknowns"])
    assert rooms[0x2D]["t13"]["records"] and rooms[0x2F]["script_stream"]["entries"]


def test_complexity_classification_evidence_backed():
    doc = load("room_complexity.json")
    assert sum(doc["counts"].get(k, 0) for k in "ABCD") == 50
    for r in doc["rooms"]:
        assert r["complexity_class"] in ("A", "B", "C", "D")
        assert r["evidence"]
        sig = r["signals"]
        if r["complexity_class"] == "D":
            assert sig["unmodeled_t02_handlers"] or sig["unmodeled_stream_gameplay"] or r["room_id"] == 0x10
        if r["complexity_class"] in ("A", "B"):
            assert not sig["unmodeled_t02_handlers"] and not sig["unmodeled_stream_gameplay"]


def test_dependency_graph_and_grouping():
    graph = load("dependency_graph.json")
    nodes = {n["id"]: n for n in graph["nodes"]}
    assert len([n for n in nodes.values() if n["type"] == "room"]) == 50
    assert any(n["type"] == "shared_mechanism" for n in nodes.values())
    for e in graph["edges"]:
        assert e["from"] in nodes and e["to"] in nodes
    grouping = load("room_grouping.json")
    seen = []
    for g in grouping["groups"]:
        seen.extend(g["room_ids"])
    assert sorted(seen) == list(range(50))
    assert len(seen) == len(set(seen))
    assert grouping["implementation_order"][:8]
    assert len(grouping["class_d_subgroups"]) >= 5


def test_shared_mechanisms_inventory():
    mech = load("shared_mechanisms.json")["mechanisms"]
    ids = {m["id"]: m for m in mech}
    for need in ("t02.oscillating_bonus_object", "t02.bouncing_meter_object",
                 "t02.horizontal_moving_platform", "stream.vertical_lift_object",
                 "stream.ambient_b8c5", "stream.decor_animation", "screen_y_clamp",
                 "screen_y_clamp_bottom", "t13.item_use_generic_dispatch"):
        assert need in ids, need
    # every mechanism records rooms, status, evidence
    for m in mech:
        assert m["status"]
        assert m["evidence"]
        assert isinstance(m["rooms"], list)


def test_extracted_coverage_is_machine_readable():
    cov = load("extracted_coverage.json")
    assert cov["extracted_rooms"] == 50
    assert cov["total_rooms"] == 50
    assert len(cov["rows"]) == 50
    for r in cov["rows"]:
        assert r["extracted"] is True
        assert set(r["categories"].values()) <= {True}
    assert any(r["room_id"] == 16 for r in cov["unresolved_extraction_fields"])


def test_evidence_coverage_metrics_three_dimensions():
    cov = json.loads((EV / "coverage_report.json").read_text(encoding="utf-8"))
    ex = cov["extracted_coverage"]
    pr = cov["presentation_coverage"]
    pl = cov["playable_coverage"]
    assert ex["rooms_extracted"] == 50 and ex["rooms_total"] == 50
    assert pr["fully_reconstructed"] + pr["partially_reconstructed"] == 50
    assert pr["static_validated"] == 50
    assert (pl["fully_playable"] + pl["partially_playable"] + pl["data_extracted_not_playable"]) == 50
    assert pl["fully_playable_naturally_validated"] == 8
    assert pl["fully_playable_engine_controlled_entry_only"] == pl["fully_playable"] - 8
    rows = cov["rows"]
    assert len(rows) == 50
    for r in rows:
        assert r["extracted"] is True
        assert r["static_presentation_validated"] is True
        assert r["evidence"]["scene_id"] and r["evidence"]["audit_ref"]
    # room 0x10 is explicitly data-only / unused, not claimed playable
    r16 = next(r for r in rows if r["room_id"] == 16)
    assert r16["play_status"].startswith("data_extracted")
    # controlled-entry classification is never described as natural
    play = json.loads((EV / "playability_validation.json").read_text(encoding="utf-8"))
    assert "NOT_NATURAL" in play["classification"].upper() or "not_natural" in play["classification"].lower()
    assert "controlled_entry" in play["classification"]
    trans = json.loads((EV / "transition_validation.json").read_text(encoding="utf-8"))
    assert "controlled_entry" in trans["classification"]
