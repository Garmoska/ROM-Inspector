"""Validate the Phase 68 Windows one-folder release from a clean directory."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ART = REPO / "output/phase-68"
DIST = REPO / "dist/DizzyReconstruction"
EXE = DIST / "DizzyReconstruction.exe"
V22_SHA = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
V0221_SHA = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"
CUR_SHA = "998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ART.mkdir(parents=True, exist_ok=True)
    out = {
        "schema": "dizzy-phase68-release-validation/1",
        "dist_dir": str(DIST),
        "exe_exists": EXE.is_file(),
        "checks": {},
    }
    checks = out["checks"]
    checks["exe_size_bytes"] = EXE.stat().st_size if EXE.is_file() else 0
    checks["exe_sha256"] = sha(EXE) if EXE.is_file() else None
    clean = Path(tempfile.mkdtemp(prefix="dizzy_clean_release68_"))
    app_dir = clean / "DizzyReconstruction"
    shutil.copytree(DIST, app_dir)
    exe = app_dir / "DizzyReconstruction.exe"
    internal = app_dir / "_internal"
    checks["clean_dir"] = str(clean)
    checks["no_rom_in_bundle"] = not list(app_dir.rglob("*.nes"))
    bundled_old = internal / "release/game_ir/game_ir.json"
    bundled_mid = internal / "release/game_ir_0_22_1/game_ir.json"
    bundled_new = internal / "release/game_ir_0_22_2/game_ir.json"
    checks["bundled_v0220_preserved_sha_ok"] = bundled_old.is_file() and sha(bundled_old) == V22_SHA
    checks["bundled_v0221_preserved_sha_ok"] = bundled_mid.is_file() and sha(bundled_mid) == V0221_SHA
    checks["bundled_v0222_present_sha_ok"] = bundled_new.is_file() and sha(bundled_new) == CUR_SHA
    checks["bundled_schema_022"] = (internal / "game_ir/schema/game-ir-0.22.schema.json").is_file()
    asset_dir = internal / "release/game_ir_0_22_2/assets"
    checks["bundled_asset_file_count"] = sum(1 for p in asset_dir.rglob("*") if p.is_file()) if asset_dir.is_dir() else 0
    checks["bundled_dialogue_ending_data"] = False
    checks["bundled_phase64_67_correction"] = False
    checks["bundled_ir_version"] = None
    checks["bundled_rooms"] = 0
    if bundled_new.is_file():
        ir = json.loads(bundled_new.read_text(encoding="utf-8"))
        p60 = ir.get("extensions", {}).get("phase60_63", {})
        checks["bundled_dialogue_ending_data"] = bool(p60.get("dialogues") and p60.get("ending") and len(p60["dialogues"]) == 17)
        checks["bundled_phase64_67_correction"] = bool(ir.get("extensions", {}).get("phase64_67"))
        checks["bundled_ir_version"] = ir.get("ir_version")
        checks["bundled_rooms"] = len(ir.get("scenes", []))
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"

    launch_logs = {}

    def run(args, timeout=300):
        p = subprocess.run([str(exe)] + args, cwd=str(clean), env=env,
                           capture_output=True, text=True, timeout=timeout)
        launch_logs[" ".join(args[:2]) or "default"] = {
            "args": args, "exit": p.returncode,
            "stdout": p.stdout[-4000:], "stderr": p.stderr[-2000:]}
        return p

    p = run(["--diagnostics"])
    checks["diagnostics_exit"] = p.returncode
    try:
        info = json.loads(p.stdout)
    except Exception:
        info = {}
    checks["diagnostics_version"] = info.get("game_ir_version")
    checks["diagnostics_rooms"] = info.get("room_count")
    checks["diagnostics_sha_ok"] = info.get("game_ir_sha256") == CUR_SHA
    checks["diagnostics_resources_validated"] = bool(info.get("resources_validated"))
    checks["diagnostics_no_repo_path"] = str(app_dir) in str(info.get("game_ir_path", ""))

    p = run(["--start-screen", "title", "--max-frames", "3", "--no-audio",
             "--screenshot", str(clean / "title.png"), "--data-dir", str(clean / "d_title")])
    checks["title_launch_exit"] = p.returncode
    try:
        summary = json.loads(p.stdout)
    except Exception:
        summary = {}
    checks["title_summary_state"] = summary.get("state")
    checks["title_summary_frames"] = summary.get("frames_run")
    checks["title_ir_version"] = summary.get("ir_version")
    checks["title_screenshot_exists"] = (clean / "title.png").is_file()

    p = run(["--max-frames", "8", "--no-audio", "--screenshot", str(clean / "play.png"),
             "--data-dir", str(clean / "d_play")])
    checks["gameplay_launch_exit"] = p.returncode
    try:
        summary = json.loads(p.stdout)
    except Exception:
        summary = {}
    checks["gameplay_state"] = summary.get("state")
    checks["gameplay_sim_ticks"] = summary.get("simulation_ticks")
    checks["gameplay_screenshot_exists"] = (clean / "play.png").is_file()

    p = run(["--max-frames", "12", "--screenshot", str(clean / "audio.png"),
             "--data-dir", str(clean / "d_audio")])
    checks["audio_launch_exit"] = p.returncode
    try:
        summary = json.loads(p.stdout)
    except Exception:
        summary = {}
    checks["audio_available"] = summary.get("audio_available")
    checks["audio_music_events"] = summary.get("music_events")
    checks["audio_apu_writes"] = summary.get("apu_writes")

    # Packaged five-mini-game ordinary-input self-test (diagnostic mode).
    p = run(["--playability-selftest"], timeout=300)
    checks["selftest_exit"] = p.returncode
    try:
        st = json.loads(p.stdout)
    except Exception:
        st = {}
    checks["selftest_all_five_ok"] = bool(st.get("all_five_ok"))
    checks["selftest_world_death_recovery_ok"] = bool((st.get("world_death_recovery") or {}).get("ok"))
    checks["selftest_all_ok"] = bool(st.get("all_ok"))
    checks["selftest_minigames"] = st.get("minigames", {})
    launch_logs["playability_selftest"] = {"args": ["--playability-selftest"], "exit": p.returncode,
                                           "summary": st}

    # Save/load, dialogue, ending, completed title and Continue on bundled IR.
    sys.path.insert(0, str(REPO / "src"))
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    from game_ir.presentation.game_app import GameApplication, STATE_ENDING, STATE_PLAYING, STATE_TITLE
    import pygame
    pygame.init()
    data_dir = clean / "d_flow"
    app = GameApplication(game_ir_path=bundled_new, data_dir=data_dir, audio_enabled=False)
    app.new_game()
    new_state_ok = app.state == STATE_PLAYING
    app.session.input_adapter.on_action_down("right", source="rel")
    moved = 0
    for _ in range(10):
        app.update(1 / 60)
    app.session.input_adapter.on_action_up("right", source="rel")
    moved = int(app.session.engine.get("player.world_x"))
    movement_ok = moved > 160
    app.session.engine._bc_dialog(4)
    app.session.step(set())
    dialog_ok = int(app.session.engine.get("dialog.mode")) == 1 and int(app.session.engine.get("dialog.id")) == 4
    app.session.step({"a"}); app.session.step(set())
    dialog_closed = int(app.session.engine.get("dialog.mode")) == 0
    app.session.engine.set("score", 123)
    ok, msg = app.save_game()
    continue_ok = app.continue_game()
    restored_score = int(app.session.engine.get("score"))
    eng = app.session.engine
    eng.set("secret.popup_value", 0)
    eng.set("ending.ready", 1)
    app._on_tick(app.session.step(set()))
    ending_ok = app.state == STATE_ENDING and len(app.ending_pages) == 8
    for _ in range(30):
        if app.state != STATE_ENDING:
            break
        app.logical_render()
        app.input_adapter.on_action_down("a", source="script")
        app.update(1 / 60)
        app.input_adapter.on_action_up("a", source="script")
        app.update(1 / 60)
    ending_complete = app.state == STATE_TITLE and app.save_manager.exists()
    title_completed = app.title_message == "Adventure Complete!" and app._title_completed
    app._refresh_save_availability()
    cont_after = app.continue_game()
    completed_flag = int(app.session.engine.get("ending.completed")) == 1 if app.session else False
    app.close()
    pygame.quit()
    checks["bundled_new_game_ok"] = bool(new_state_ok)
    checks["bundled_movement_ok"] = bool(movement_ok)
    checks["bundled_save_load_ok"] = bool(ok and continue_ok and restored_score == 123)
    checks["bundled_dialogue_modal_ok"] = bool(dialog_ok and dialog_closed)
    checks["bundled_ending_flow_ok"] = bool(ending_ok and ending_complete)
    checks["bundled_completed_title_ok"] = bool(title_completed)
    checks["bundled_continue_completed_ok"] = bool(cont_after and completed_flag)

    checks["all_required_pass"] = bool(
        EXE.is_file() and checks["no_rom_in_bundle"]
        and checks["bundled_v0220_preserved_sha_ok"] and checks["bundled_v0221_preserved_sha_ok"]
        and checks["bundled_v0222_present_sha_ok"] and checks["bundled_phase64_67_correction"]
        and checks["bundled_schema_022"] and checks["bundled_asset_file_count"] >= 800
        and checks["bundled_dialogue_ending_data"]
        and checks["diagnostics_exit"] == 0 and checks["diagnostics_version"] == "0.22.2"
        and checks["diagnostics_rooms"] == 50 and checks["diagnostics_sha_ok"]
        and checks["diagnostics_resources_validated"] and checks["diagnostics_no_repo_path"]
        and checks["title_launch_exit"] == 0 and checks["title_summary_state"] == "title"
        and checks["title_ir_version"] == "0.22.2" and checks["title_screenshot_exists"]
        and checks["gameplay_launch_exit"] == 0 and checks["gameplay_state"] == "playing"
        and checks["gameplay_sim_ticks"] >= 1 and checks["gameplay_screenshot_exists"]
        and checks["audio_launch_exit"] == 0 and checks["audio_available"] is True
        and checks["audio_music_events"] >= 1 and checks["audio_apu_writes"] > 0
        and checks["selftest_exit"] == 0 and checks["selftest_all_five_ok"]
        and checks["selftest_world_death_recovery_ok"] and checks["selftest_all_ok"]
        and checks["bundled_new_game_ok"] and checks["bundled_movement_ok"]
        and checks["bundled_save_load_ok"] and checks["bundled_dialogue_modal_ok"]
        and checks["bundled_ending_flow_ok"] and checks["bundled_completed_title_ok"]
        and checks["bundled_continue_completed_ok"]
    )
    (ART / "screens").mkdir(parents=True, exist_ok=True)
    for png in ("title.png", "play.png", "audio.png"):
        src = clean / png
        if src.is_file():
            shutil.copy2(src, ART / "screens" / ("release_" + png))
    launch_logs["app_version"] = "0.22.2"
    (ART / "release_launch_logs.json").write_text(json.dumps(launch_logs, indent=1), encoding="utf-8")
    out["clean_dir_removed"] = False
    (ART / "release_validation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    try:
        shutil.rmtree(clean)
        out["clean_dir_removed"] = True
    except Exception:
        pass
    (ART / "release_validation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (ART / "release_validation.log").write_text(json.dumps(out["checks"], indent=1), encoding="utf-8")
    print(json.dumps(out["checks"], indent=1))
    return 0 if checks["all_required_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
