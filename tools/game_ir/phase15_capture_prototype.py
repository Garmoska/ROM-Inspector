"""Capture Phase 15 prototype screenshots by driving the real app controller.

Uses pygame's SDL dummy video driver so screenshots are reproducible in the
development environment.  Keyboard events are fed through PrototypeApp's real
event handler and the fixed-step scheduler is advanced one 60 Hz tick per
update; the overlay is produced by the real debug overlay renderer.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pygame  # noqa: E402
from PIL import Image  # noqa: E402

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.app import PrototypeApp  # noqa: E402

IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
P15 = REPO_ROOT / "output/semantic-model-v2/phase-15"
SCEN_DIR = P15 / "scenarios"
SHOT_DIR = P15 / "screenshots"
REF_DIR = P15 / "evidence/fceux_reference"
VIS_DIR = P15 / "evidence/visual_comparison"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scenario_actions(path: Path) -> tuple[dict[str, Any], dict[int, set[str]]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return doc, acts


def action_key(action: str) -> int:
    return {
        "left": pygame.K_LEFT,
        "right": pygame.K_RIGHT,
        "a": pygame.K_z,
        "b": pygame.K_x,
        "start": pygame.K_RETURN,
    }[action]


def make_app(session: Room0Session, *, scale: int = 3, show_overlay: bool = False) -> PrototypeApp:
    if not pygame.font.get_init():
        pygame.font.init()
    font = pygame.font.SysFont("consolas", 12)
    return PrototypeApp(session, scale=scale, show_overlay=show_overlay, font=font)


def feed_tick(app: PrototypeApp, held: set[str], actions: set[str]) -> set[str]:
    """Translate per-tick action set changes into real KEYDOWN/KEYUP events."""
    for action in sorted(held - actions):
        app.handle_event(pygame.event.Event(pygame.KEYUP, key=action_key(action)))
    for action in sorted(actions - held):
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=action_key(action), repeat=False))
    return set(actions)


def replay_app_to(
    scenario_path: Path,
    target_tick: int,
    *,
    scale: int = 3,
    show_overlay: bool = False,
) -> tuple[PrototypeApp, Room0Session, Any]:
    session = Room0Session(IR_PATH)
    app = make_app(session, scale=scale, show_overlay=show_overlay)
    _, acts = scenario_actions(scenario_path)
    held: set[str] = set()
    step = session.scheduler.step_seconds
    for tick in range(1, target_tick + 1):
        held = feed_tick(app, held, acts.get(tick, set()))
        app.update(step)
        assert session.engine.tick == tick, (session.engine.tick, tick)
    surface = pygame.Surface((session.renderer.width * scale, session.renderer.height * scale))
    frame = app.render(surface)
    # release held keys cleanly (not required for a captured still)
    for action in sorted(held):
        app.handle_event(pygame.event.Event(pygame.KEYUP, key=action_key(action)))
    return app, session, (surface, frame)


def save_surface(surface: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(path))


def side_by_side(proto_png: Path, fceux_png: Path, out_png: Path, *, scale: int = 2) -> None:
    a = Image.open(proto_png).convert("RGB")
    b = Image.open(fceux_png).convert("RGB")
    gap = 8
    w = a.width * scale
    h = max(a.height, b.height) * scale
    out = Image.new("RGB", (w * 2 + gap, h), (32, 200, 32))
    out.paste(a.resize((a.width * scale, a.height * scale), Image.NEAREST), (0, 0))
    out.paste(b.resize((b.width * scale, b.height * scale), Image.NEAREST), (w + gap, 0))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)


def main() -> int:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    VIS_DIR.mkdir(parents=True, exist_ok=True)
    shots: list[dict[str, Any]] = []

    specs = [
        ("s0_initial", 0, False, "01_initial_room0.png",
         "Initial Room 0 state (IR tick 0, FCEUX frame 899) at 3x nearest-neighbour scale."),
        ("s0_initial", 0, True, "02_initial_debug_overlay.png",
         "Initial Room 0 state with the toggleable runtime-state debug overlay visible."),
        ("s1_move_right", 60, False, "03_move_right_tick060.png",
         "Room 0 after holding Right for 60 ticks (player moved right, camera scrolled)."),
        ("s3_jump", 15, False, "04_jump_apex_tick015.png",
         "Room 0 at jump apex (tick 15, screen_y=140) triggered by the jump input (A)."),
        ("s4_key_interaction", 332, False, "05_key_pickup_tick0332.png",
         "Room 0 at the key pickup tick (object.picked_up record 9)."),
        ("s4_key_interaction", 400, True, "06_key_inventory_tick0400.png",
         "Key in active inventory slot (queue.b3=9) with debug overlay showing inventory state."),
        ("s4_key_interaction", 576, True, "07_key_used_score_tick0576.png",
         "Key used at the door: item.used door_transition_handler, score +2 (0002), visited flag set; overlay on."),
    ]
    for sid, tick, overlay, filename, desc in specs:
        app, session, (surface, frame) = replay_app_to(
            SCEN_DIR / f"{sid}.json", tick, scale=3, show_overlay=overlay
        )
        out_path = SHOT_DIR / filename
        save_surface(surface, out_path)
        shots.append({
            "file": filename,
            "description": desc,
            "scenario_id": sid,
            "tick": tick,
            "overlay_visible": overlay,
            "scale": 3,
            "size": list(surface.get_size()),
            "state_sha256": session.state_hash(),
            "sha256": sha256_file(out_path),
            "debug_lines": session.debug_lines() if overlay else None,
        })

    # Restart via the real R key event after reaching the key-use state.
    session = Room0Session(IR_PATH)
    app = make_app(session, scale=3, show_overlay=True)
    _, acts = scenario_actions(SCEN_DIR / "s4_key_interaction.json")
    held: set[str] = set()
    step = session.scheduler.step_seconds
    for tick in range(1, 401):
        held = feed_tick(app, held, acts.get(tick, set()))
        app.update(step)
    before_hash = session.state_hash()
    before_tick = session.engine.tick
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, repeat=False))
    surface = pygame.Surface((session.renderer.width * 3, session.renderer.height * 3))
    app.render(surface)
    out_path = SHOT_DIR / "08_restart_after_r.png"
    save_surface(surface, out_path)
    shots.append({
        "file": "08_restart_after_r.png",
        "description": "After pressing R at tick 400: scenario fully restarted to tick 0 with overlay visible.",
        "scenario_id": "s4_key_interaction",
        "tick": 0,
        "overlay_visible": True,
        "scale": 3,
        "size": list(surface.get_size()),
        "state_sha256": session.state_hash(),
        "sha256": sha256_file(out_path),
        "restart_before_tick": before_tick,
        "restart_before_state_sha256": before_hash,
        "restart_count": app.restart_count,
        "debug_lines": session.debug_lines(),
    })

    # Side-by-side evidence composites (prototype 1x render vs raw FCEUX capture)
    sbs = [
        ("s0_initial", 0, "s0_initial_prototype_vs_fceux.png"),
        ("s3_jump", 15, "s3_jump_tick15_prototype_vs_fceux.png"),
        ("s4_key_interaction", 576, "s4_key_interaction_tick0576_prototype_vs_fceux.png"),
    ]
    for sid, tick, name in sbs:
        proto = P15 / "evidence/prototype_renders" / sid / f"tick_{tick:04d}.png"
        fceux = REF_DIR / sid / f"shot_{899 + tick:04d}.png"
        if proto.is_file() and fceux.is_file():
            side_by_side(proto, fceux, VIS_DIR / name)
    manifest = {
        "schema": "rom-inspector-phase15-prototype-screenshot-manifest/1",
        "driver": "pygame SDL dummy video driver; real PrototypeApp event/update/render loop",
        "ir_sha256": sha256_file(IR_PATH),
        "screenshots": shots,
        "visual_composites": sorted(p.name for p in VIS_DIR.glob("*_prototype_vs_fceux.png")),
    }
    (P15 / "evidence/screenshot_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"screenshots": len(shots), "composites": len(manifest["visual_composites"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
