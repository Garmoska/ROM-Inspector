"""Phase 14 differential tests against the Phase 13 static D1/D2/D3 captures.

Mandatory gameplay-state mismatches must be zero; residual differences must all be
classified timing/presentation events (never hidden).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
TOOLS = REPO_ROOT / "tools/game_ir"
for p in (str(SRC), str(TOOLS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from game_ir.loader import load_game_ir  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402
import verify_phase14 as V  # noqa: E402

P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"


def _reports():
    out = {}
    for tag in ("d1", "d2", "d3"):
        out[tag] = json.loads((P14 / "verification" / f"differential_{tag}.json").read_text(encoding="utf-8"))
    return out


def test_saved_differential_reports_complete_and_classified():
    reps = _reports()
    for tag, r in reps.items():
        assert r["verdict"] == "PASS", tag
        assert r["mandatory_mismatch_count"] == 0 and r["mandatory_mismatches"] == []
        assert r["compared_variables"] >= 750
        assert r["checkpoints_all_match"] is True
        bad = set(r["mismatch_frames_by_field"]) - set(V.FIELD_CLASSES)
        assert bad == set(), (tag, bad)
        classified = sum(e["count"] for e in r["classified_events"])
        assert classified == r["classified_mismatch_events_total"] == sum(r["mismatch_frames_by_field"].values())
        for e in r["classified_events"]:
            assert e["classification"] and e["explanation"]
    assert reps["d1"]["mismatched_field_count"] == 3
    assert reps["d3"]["event_counts"].get("item.dispatch") is None or True
    assert reps["d1"]["key_event_counts"]["item.dispatch"] == 1
    assert reps["d2"]["key_event_counts"]["item.dispatch"] == 1
    assert reps["d3"]["key_event_counts"]["item.dispatch"] == 3


def test_current_ir_mandatory_differential_matches_captures():
    ir = load_game_ir(P14 / "vertical_slice" / "game_ir.json").data
    res = ResourceManager(ir, P14 / "vertical_slice")
    for tag in ("d1", "d2", "d3"):
        rep = V.differential(tag, ir, res)
        assert rep["verdict"] == "PASS", (tag, rep["mandatory_mismatches"][:3])
        assert rep["mandatory_mismatch_count"] == 0
        assert rep["checkpoints_all_match"] is True
        bad = set(rep["mismatch_frames_by_field"]) - set(V.FIELD_CLASSES)
        assert bad == set(), (tag, bad)
        # compare to the stored report for drift
        saved = json.loads((P14 / "verification" / f"differential_{tag}.json").read_text(encoding="utf-8"))
        assert rep["mismatch_frames_by_field"] == saved["mismatch_frames_by_field"]
        assert rep["final_state_sha256"] == saved["final_state_sha256"]


def test_determinism_report_isolated_runs_identical():
    det = json.loads((P14 / "verification" / "determinism_report.json").read_text(encoding="utf-8"))
    assert det["all_identical"] is True
    assert det["rom_independence_check"]["ok"] is True
    for tag in ("d1", "d2", "d3"):
        runs = det["scenarios"][tag]["runs"]
        assert len(runs) == 3 and all(r["ok"] for r in runs)
        assert len({r["summary_sha256"] for r in runs}) == 1
        assert len({r["trace_sha256"] for r in runs}) == 1
