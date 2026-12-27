"""Phase 15 runnable-application smoke test (SDL dummy video driver)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_launcher_runs_and_saves_screenshot(tmp_path):
    env = os.environ.copy()
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    shot = tmp_path / "smoke.png"
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "runtime/run_room0_prototype.py"),
            "--max-frames", "3",
            "--no-audio",
            "--debug",
            "--screenshot", str(shot),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["frames_run"] == 3
    assert summary["overlay_shown"] is True
    assert summary["simulation_ticks"] >= 1
    assert shot.is_file()
    im = Image.open(shot)
    assert im.size == (256 * 3, 224 * 3)


def test_launcher_reports_missing_game_ir(tmp_path):
    missing = tmp_path / "no_such_ir.json"
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "runtime/run_room0_prototype.py"), "--game-ir", str(missing), "--max-frames", "1"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 2
    assert "not found" in proc.stderr.lower()
