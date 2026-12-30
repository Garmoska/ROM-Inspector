"""Phase 52-55 packaging and clean-directory launch tests."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DIST = REPO / "dist/DizzyReconstruction"
EXE = DIST / "DizzyReconstruction.exe"
V022_SHA = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
CURRENT_SHA = "998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde"
V0221_SHA = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_metadata_and_packaging_inputs_declared():
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert "pygame>=2.5" in pyproject
    assert "dizzy = \"game_ir.presentation.game_app:main\"" in pyproject
    assert 'game_ir = ["schema/*.json"]' in pyproject
    requirements = (REPO / "requirements.txt").read_text(encoding="utf-8")
    assert "pygame>=2.5" in requirements
    assert (REPO / "packaging/dizzy_entry.py").is_file()
    assert (REPO / "packaging/dizzy_reconstruction.spec").is_file()
    assert (REPO / "runtime/run_game.py").is_file()
    # No release resource path may depend on historical phase directories.
    ir = json.loads((REPO / "release/game_ir/game_ir.json").read_text(encoding="utf-8"))
    res_paths = []
    for key in ("files", "palettes", "tilemaps", "sprite_tables", "animations", "tables", "decor", "audio"):
        for entry in ir["resources"].get(key, []):
            for k, v in entry.items():
                if k.endswith("path") or k in ("tiles_path", "attributes_path", "collision_path"):
                    res_paths.append(str(v))
    assert res_paths
    assert all("phase-" not in p and "output/" not in p for p in res_paths)
    assert _sha(REPO / "release/game_ir/game_ir.json") == V022_SHA


def test_python_module_entrypoint_diagnostics():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-m", "game_ir.presentation", "--diagnostics"],
        cwd=str(REPO), env=env, capture_output=True, text=True, timeout=90,
    )
    assert proc.returncode == 0, proc.stderr
    info = json.loads(proc.stdout)
    assert info["game_ir_version"] == "0.22.2" and info["room_count"] == 50
    assert info["game_ir_sha256"] == CURRENT_SHA


@pytest.mark.skipif(not EXE.is_file(), reason="packaged one-folder build not present in dist/")
def test_packaged_app_launches_from_clean_directory(tmp_path):
    clean = tmp_path / "clean_run"
    clean.mkdir()
    app_dir = clean / "DizzyReconstruction"
    shutil.copytree(DIST, app_dir)
    exe = app_dir / "DizzyReconstruction.exe"
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONSTARTUP", None)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"

    # Bundled content checks.
    internal = app_dir / "_internal"
    bundled_ir = internal / "release/game_ir_0_22_2/game_ir.json"
    assert bundled_ir.is_file() and _sha(bundled_ir) == CURRENT_SHA
    assert _sha(internal / "release/game_ir_0_22_1/game_ir.json") == V0221_SHA
    assert _sha(internal / "release/game_ir/game_ir.json") == V022_SHA
    assert (internal / "game_ir/schema/game-ir-0.22.schema.json").is_file()
    assert list((internal / "release/game_ir/assets").rglob("*"))
    assert not list(app_dir.rglob("*.nes"))

    # Diagnostics (no repo/phase dependency).
    proc = subprocess.run(
        [str(exe), "--diagnostics"], cwd=str(clean), env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    info = json.loads(proc.stdout)
    assert info["game_ir_version"] == "0.22.2"
    assert info["room_count"] == 50
    assert info["game_ir_sha256"] == CURRENT_SHA
    assert info["resources_validated"] is True
    assert str(app_dir) in info["game_ir_path"]

    # Title screen launch.
    title_shot = clean / "title.png"
    proc = subprocess.run(
        [str(exe), "--start-screen", "title", "--max-frames", "3", "--no-audio",
         "--screenshot", str(title_shot), "--data-dir", str(clean / "data_title")],
        cwd=str(clean), env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["frames_run"] == 3 and summary["state"] == "title"
    assert summary["ir_version"] == "0.22.2" and summary["rooms"] == 50
    assert title_shot.is_file()
    from PIL import Image
    assert Image.open(title_shot).size == (768, 672)

    # Gameplay smoke launch without audio device.
    play_shot = clean / "play.png"
    proc = subprocess.run(
        [str(exe), "--max-frames", "5", "--no-audio",
         "--screenshot", str(play_shot), "--data-dir", str(clean / "data_play")],
        cwd=str(clean), env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["state"] == "playing"
    assert summary["simulation_ticks"] >= 1
    assert summary["ir_version"] == "0.22.2" and summary["rooms"] == 50
    assert Image.open(play_shot).size == (768, 672)

    # Audio-enabled smoke launch (dummy SDL audio device).
    audio_shot = clean / "audio.png"
    proc = subprocess.run(
        [str(exe), "--max-frames", "10", "--screenshot", str(audio_shot),
         "--data-dir", str(clean / "data_audio")],
        cwd=str(clean), env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["audio_available"] is True
    assert summary["music_events"] >= 1
    assert summary["apu_writes"] > 0
    assert audio_shot.is_file()
