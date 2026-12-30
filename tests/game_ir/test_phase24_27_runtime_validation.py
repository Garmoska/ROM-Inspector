"""Phase 24-27 evidence, validation, determinism, preservation and package artifact tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"


def load(rel: str):
    return json.loads((PKG / rel).read_text(encoding="utf-8"))


def test_validation_report_pass_and_no_unclassified():
    r = load("evidence/validation_report.json")
    assert r["verdict"] == "PASS"
    assert r["state_validation"]["verdict"] == "PASS"
    assert r["state_validation"]["states_overlay"]["mandatory_mismatch_count"] == 0
    assert r["state_validation"]["full_ram_checkpoints"]["mandatory_mismatch_count"] == 0
    assert r["state_validation"]["full_ram_checkpoints"]["checkpoints_compared"] == 29
    assert r["state_validation"]["states_overlay"]["ticks_compared"] == 7421
    assert r["oam_validation"]["verdict"] == "PASS"
    assert r["oam_validation"]["unclassified_mismatch_total"] == 0
    assert r["oam_validation"]["hud_slot_mismatch_total"] == 0
    assert r["chr_validation"]["verdict"] == "PASS"
    assert r["chr_validation"]["diff_bytes_total"] == 0
    assert r["palette_validation"]["verdict"] == "PASS"
    assert r["palette_validation"]["mismatch_checkpoints"] == []
    assert r["nametable_validation"]["verdict"] == "PASS"
    assert r["nametable_validation"]["mismatch_checkpoints"] == []
    assert r["pixel_validation"]["verdict"] == "PASS"
    assert r["pixel_validation"]["unclassified_pixel_total"] == 0
    assert r["pixel_validation"]["checkpoints_total"] == 29
    # room transition sequence in natural route
    seq = [(x["tick"], x["to"]) for x in r["state_validation"]["room_transitions_observed"]]
    assert seq == [(672, 14), (1080, 13), (1195, 14), (1380, 13), (1623, 14), (2790, 15),
                   (2958, 14), (3042, 15), (3227, 17), (4825, 45), (6116, 46), (7227, 47)]
    assert r["preserved_reference_continuity"]["n1_prefix_vs_preserved_phase13_d3"]["identical"] is True
    assert r["preserved_reference_continuity"]["n1_prefix_vs_preserved_phase13_d3"]["identical_frames"] == 7299
    assert r["reference_capture"]["path"].endswith("n1_route_to_2f")


def test_determinism_report_all_pass():
    r = load("evidence/determinism_report.json")
    assert r["all_pass"] is True
    for k, v in r["checks"].items():
        assert v is True, k
    assert r["identical_runs"]["final_room"] == 47
    assert r["identical_runs"]["final_score"] == 186
    assert r["preserved_reference_reproducibility"]["identical_frames"] == 7299
    assert r["world_graph_determinism"]["validation_checks"] == 17


def test_preservation_check_all_pass():
    r = load("evidence/preservation_check.json")
    assert r["all_checks_pass"] is True
    for k, v in r["anchors"].items():
        assert v["unchanged"] is True, k
    for name in ("phase15", "phase16_19", "phase20_23"):
        pm = r["historical_package_manifests"][name]
        assert pm["intact"] is True and pm["extra_files_count"] == 0 and pm["changed_or_missing_count"] == 0
    assert r["historical_package_manifests"]["phase15"]["entries_checked"] == 183
    assert r["historical_package_manifests"]["phase16_19"]["entries_checked"] == 557
    assert r["historical_package_manifests"]["phase20_23"]["entries_checked"] == 2512
    assert r["historical_schema_checks"]["v0_15_source_package_equal_and_recorded"] is True


def test_world_graph_validation_report():
    v = load("evidence/world_graph_validation.json")
    assert v["all_checks_pass"] is True and len(v["checks"]) == 17
    assert v["world_graph_sha256"] == load("evidence/preservation_check.json")["phase24_27_anchors"]["world_graph"]["sha256"]


def test_natural_capture_scenario_and_manifests():
    scen = load("scenarios/n1_natural_route_0_to_0x2F.json")
    # scenario inherits the phase20-23 scenario schema used by its D3 extension source
    assert scen["schema"] in ("rom-inspector-phase24-27-scenario/1", "rom-inspector-phase20-23-scenario/1")
    assert scen["ticks"] == 7420 and scen["windows"]
    valid = {"a", "b", "start", "select", "up", "down", "left", "right"}
    for w in scen["windows"]:
        assert set(w["actions"]) <= valid
        assert 1 <= w["start_tick"] <= w["end_tick"] <= 7420
    man = load("evidence/mesence_reference/n1_route_to_2f/capture_manifest.json")
    assert man["classification"] == "natural_input_no_state_injection"
    assert man["ticks"] == 7420 and man["max_frames"] == 8319
    assert man["artifact_count"] >= 150
    probe = load("evidence/mesence_reference/n1_route_to_2f_load_probe/capture_manifest.json")
    assert probe["classification"] == "natural_input_no_state_injection"
    assert probe["ticks"] == 7245
    # fceux attempt is retained and honestly documents divergence
    fceux_dir = PKG / "evidence/fceux_reference/n1_route_to_2f"
    assert fceux_dir.is_dir() and any(fceux_dir.glob("shot_*.png"))


def test_pixel_validation_images_exist():
    r = load("evidence/validation_report.json")
    for ck in r["pixel_validation"]["checkpoints"]:
        for key in ("reference", "prototype", "diff", "side_by_side"):
            p = REPO_ROOT / ck["files"][key]
            assert p.is_file() and p.stat().st_size > 100, (ck["tick"], key)
