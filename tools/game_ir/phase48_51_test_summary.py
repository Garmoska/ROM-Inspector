"""Summarize Phase 48-51 focused/full pytest logs vs v0.21 baseline."""
from __future__ import annotations
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "output/semantic-model-v2/phase-48-51"
T = PKG / "evidence/tests"
BASE = ROOT / "output/semantic-model-v2/phase-44-47/evidence/tests/pytest_full_safe.log"
FULL = T / "full_safe_pytest.log"
FOCUS = T / "focused_phase48_51_pytest.log"


def failed_ids(p: Path) -> list[str]:
    if not p.is_file():
        return []
    ids = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("FAILED "):
            ids.append(line.split()[1])
    return sorted(ids)


def summary_line(p: Path) -> str:
    if not p.is_file():
        return ""
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in reversed(lines):
        if " passed" in line or " failed" in line:
            return line.strip()
    return lines[-1] if lines else ""


base = failed_ids(BASE)
cur = failed_ids(FULL)
out = {
    "schema": "rom-inspector-phase48-51-test-summary/1",
    "baseline_failed_count": len(base),
    "current_failed_count": len(cur),
    "failure_set_identical": base == cur,
    "new_failures": sorted(set(cur) - set(base)),
    "missing_baseline_failures": sorted(set(base) - set(cur)),
    "baseline_failed_ids": base,
    "current_failed_ids": cur,
    "full_safe_log_summary_line": summary_line(FULL),
    "focused_log_summary_line": summary_line(FOCUS),
    "focused_log": str(FOCUS.relative_to(PKG)),
    "full_safe_log": str(FULL.relative_to(PKG)),
}
(T / "test_results.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({k: out[k] for k in ("baseline_failed_count", "current_failed_count",
                                      "failure_set_identical", "new_failures",
                                      "missing_baseline_failures", "focused_log_summary_line",
                                      "full_safe_log_summary_line")}, indent=2))
