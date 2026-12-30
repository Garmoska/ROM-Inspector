"""Legacy Phase 15 interactive Room 0 prototype (pygame presentation).

The player-facing default launcher now lives in :mod:`game_ir.presentation.game_app`
and loads the bundled Game IR v0.22.0 release (``runtime/run_game.py`` / ``python -m
game_ir.presentation``).  This module is retained unchanged in behavior for the
historical Phase 15-20 prototype tests and explicit developer diagnostics (for
example ``python -m game_ir.presentation.app --game-ir <historical game_ir.json>``).

All game semantics are executed by the existing Game IR ``Engine``.  This
module only maps keyboard events to Game IR actions, runs the fixed 60 Hz
scheduler, presents the rendered frame with nearest-neighbour scaling and
optionally draws the runtime-state debug overlay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

# Keep the real SDL desktop window at the exact requested pixel scale on
# Windows high-DPI displays (pygame creates a non-DPI-aware window otherwise,
# which Windows bitmap-scales and slows down).
if sys.platform == "win32":
    try:  # pragma: no cover - Windows-only display hint
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    except Exception:
        pass

try:  # pragma: no cover - pygame is present in the target environment
    import pygame
except Exception:  # pragma: no cover
    pygame = None  # type: ignore[assignment]

from ..errors import GameIrError
from .overlay import build_debug_lines, render_overlay
from .session import (DEFAULT_GAME_IR_REL, PHASE16_19_GAME_IR_REL,
                      PHASE20_23_GAME_IR_REL, Room0Session)

REPO_ROOT = Path(__file__).resolve().parents[3]
# Player-facing release Game IR (Game IR v0.22.0, 50 rooms).
RELEASE_GAME_IR = REPO_ROOT / "release/game_ir/game_ir.json"
# Phase 15 legacy default retained as a named constant for historical tests/tools.
DEFAULT_GAME_IR = REPO_ROOT / DEFAULT_GAME_IR_REL
# Phase 16-19 historical active default: additive Game IR v0.14.0.
# Kept as a named constant for historical Phase 16-19 tests/tools.
CURRENT_GAME_IR = REPO_ROOT / PHASE16_19_GAME_IR_REL
# Phase 20-23 active multi-room default: additive Game IR v0.15.0.
PHASE20_23_GAME_IR = REPO_ROOT / PHASE20_23_GAME_IR_REL
ACTIVE_GAME_IR = PHASE20_23_GAME_IR
WINDOW_CAPTION = "Dizzy multi-room prototype (Game IR v0.15.0)"
CONTROLS_SUMMARY = (
    "Left/Right: move | Z or Space: jump (A) | X: action/interact (B) | "
    "R: restart | F3 or ` : debug overlay | Esc: quit"
)


class PrototypeApp:
    """Event/update/render controller used by the pygame window loop."""

    def __init__(
        self,
        session: Room0Session,
        *,
        scale: int = 3,
        show_overlay: bool = False,
        font: Any = None,
    ) -> None:
        if scale < 1:
            raise ValueError("scale must be >= 1")
        self.session = session
        self.scale = int(scale)
        self.show_overlay = bool(show_overlay)
        self.font = font
        self.running = True
        self.restart_count = 0
        self.overlay_toggle_count = 0

    # -- input/UI events (no game rules) --------------------------------
    def request_restart(self) -> None:
        self.session.restart()
        self.restart_count += 1

    def toggle_overlay(self) -> None:
        self.show_overlay = not self.show_overlay
        self.overlay_toggle_count += 1

    def handle_event(self, event: Any) -> None:
        if pygame is None:
            raise RuntimeError("pygame is not available")
        etype = event.type
        if etype == pygame.QUIT:
            self.running = False
            return
        if etype == pygame.KEYDOWN:
            key = event.key
            repeated = bool(getattr(event, "repeat", False))
            if key in (pygame.K_ESCAPE,):
                self.running = False
            elif key in (pygame.K_F3, pygame.K_BACKQUOTE):
                if not repeated:
                    self.toggle_overlay()
            elif key in (pygame.K_r,):
                if not repeated:
                    self.request_restart()
            else:
                self.session.input_adapter.on_key_down(key, repeated=repeated)
            return
        if etype == pygame.KEYUP:
            self.session.input_adapter.on_key_up(event.key)
            return
        focus_lost = getattr(pygame, "WINDOWFOCUSLOST", None)
        if focus_lost is not None and etype == focus_lost:
            self.session.input_adapter.on_focus_lost()

    # -- fixed-step simulation ------------------------------------------
    def update(self, elapsed_seconds: float) -> int:
        return self.session.advance(elapsed_seconds)

    # -- presentation ---------------------------------------------------
    def _ensure_font(self) -> Any:
        if self.font is None:
            if not pygame.font.get_init():
                pygame.font.init()
            self.font = pygame.font.SysFont("consolas", 12)
        return self.font

    def render(self, surface: Any) -> Any:
        """Render current runtime state to *surface*; returns RenderedFrame.

        Rendering is read-only with respect to runtime state.
        """
        frame = self.session.render()
        raw = pygame.image.frombuffer(frame.rgb, (frame.width, frame.height), "RGB")
        if self.scale != 1:
            # pygame.transform.scale is nearest-neighbour (no smoothing).
            raw = pygame.transform.scale(raw, (frame.width * self.scale, frame.height * self.scale))
        surface.blit(raw, (0, 0))
        if self.show_overlay:
            render_overlay(surface, build_debug_lines(self.session.engine), self._ensure_font())
        return frame


def resolve_game_ir_path(path: str | Path | None) -> Path:
    if path is None:
        return ACTIVE_GAME_IR
    return Path(path)


def _state_log_record(session: Room0Session, app: "PrototypeApp", frame: Any, frame_no: int,
                      tick: int, wall_ts: float, window_info: dict[str, Any] | None = None) -> dict[str, Any]:
    v = session.engine.vars
    rec: dict[str, Any] = {
        "type": "state",
        "frame": frame_no,
        "tick": int(session.engine.tick),
        "sim_tick": int(tick),
        "wall_time": round(wall_ts, 6),
        "state_sha256": session.state_hash(),
        "pres_sha256": session.presentation_state_hash(),
        "frame_sha256": hashlib.sha256(frame.rgb).hexdigest() if frame is not None else None,
        "room_id": int(v.get("scene.room_id", 0)),
        "loading": int(v.get("scene.loading", 0)),
        "frame_ctr": int(v.get("frame", 0)),
        "world_x": int(v.get("player.world_x", 0)),
        "screen_x": int(v.get("player.screen_x", 0)),
        "screen_y": int(v.get("player.screen_y", 0)),
        "grounded": int(v.get("player.grounded", 0)),
        "score": int(v.get("score", 0)),
        "queue_a0": int(v.get("queue.a0", 0)),
        "queue_b0": int(v.get("queue.b0", 0)),
        "queue_b3": int(v.get("queue.b3", 0)),
        "key_active": int(v.get("t13.record_09_active", 0)),
        "visited_flag0": int(v.get("progress.visited_flag0", 0)),
        "door_patches": len(session.presentation.patched_background(
            v, events=session.engine.events, current_tick=session.engine.tick).get("applied_patches", []))
        if getattr(session.presentation, "enabled", False) and int(v.get("scene.room_id", 0)) == 0 else 0,
    }
    if window_info:
        rec["window"] = window_info
    return rec


def run_prototype(
    game_ir_path: str | Path | None = None,
    *,
    scale: int = 3,
    show_overlay: bool = False,
    use_audio: bool = True,
    max_frames: int | None = None,
    screenshot_path: str | Path | None = None,
    state_log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Launch the interactive prototype window and return a run summary."""
    if max_frames is not None and max_frames < 1:
        raise ValueError("max_frames must be >= 1")
    if scale < 1:
        raise ValueError("scale must be >= 1")
    ir_path = resolve_game_ir_path(game_ir_path)
    if not ir_path.is_file():
        raise GameIrError(f"Game IR file not found: {ir_path}")
    audio_sink = None
    if use_audio:
        from ..systems.audio import WaveApproxAudioSink

        audio_sink = WaveApproxAudioSink()
    session = Room0Session(ir_path, audio_sink=audio_sink)
    if pygame is None:
        raise RuntimeError(
            "pygame is required for the interactive prototype. Install pygame in the "
            "active Python environment (the project environment already provides pygame 2.x)."
        )
    pygame.init()
    try:
        pygame.display.set_caption(WINDOW_CAPTION)
        renderer = session.renderer
        screen = pygame.display.set_mode(
            (renderer.width * scale, renderer.height * scale)
        )
        clock = pygame.time.Clock()
        font = pygame.font.SysFont("consolas", 12)
        app = PrototypeApp(session, scale=scale, show_overlay=show_overlay, font=font)
        clock.tick(60)  # establish an elapsed-time baseline after initialisation
        import time as _time
        state_fh = None
        win_info: dict[str, Any] = {}
        if state_log_path is not None:
            log_path = Path(state_log_path)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            state_fh = log_path.open("w", encoding="utf-8")
            try:
                winfo = pygame.display.get_window_size()
                wpos = pygame.display.get_window_position() if hasattr(pygame.display, "get_window_position") else None
                win_info = {
                    "caption": pygame.display.get_caption()[0],
                    "size": list(winfo),
                    "position": list(wpos) if wpos is not None else None,
                    "sdl_video_driver": os.environ.get("SDL_VIDEODRIVER"),
                    "pygame_driver": getattr(pygame.display.get_driver(), "__str__", lambda: None)(),
                    "python": sys.version.split()[0],
                }
            except Exception as exc:  # pragma: no cover - platform display info
                win_info = {"caption": pygame.display.get_caption()[0], "info_error": str(exc)}
            init_frame = app.render(screen)
            state_fh.write(json.dumps({
                "type": "meta", "window": win_info, "game_ir": str(ir_path),
                "ir_version": session.ir_data.get("ir_version"),
                "controls": CONTROLS_SUMMARY,
            }, sort_keys=True) + "\n")
            state_fh.write(json.dumps(_state_log_record(session, app, init_frame, 0, session.engine.tick,
                                                         _time.time()), sort_keys=True) + "\n")
            state_fh.flush()
        frames = 0
        while app.running:
            dt = clock.tick(60) / 1000.0
            for event in pygame.event.get():
                app.handle_event(event)
            app.update(dt)
            frame = app.render(screen)
            pygame.display.flip()
            frames += 1
            if state_fh is not None:
                rec = _state_log_record(session, app, frame, frames, session.engine.tick, _time.time())
                if frames == 1:
                    rec["window"] = win_info
                state_fh.write(json.dumps(rec, sort_keys=True) + "\n")
                state_fh.flush()
            if max_frames is not None and frames >= max_frames:
                break
        if state_fh is not None:
            state_fh.close()
        if screenshot_path is not None:
            out = Path(screenshot_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(screen, str(out))
        return {
            "frames_run": frames,
            "simulation_ticks": session.engine.tick,
            "scheduler_ticks": session.scheduler.simulation_ticks,
            "final_state_sha256": session.state_hash(),
            "restart_count": app.restart_count,
            "overlay_shown": app.show_overlay,
            "dropped_seconds": session.scheduler.dropped_seconds,
            "screenshot": str(screenshot_path) if screenshot_path is not None else None,
        }
    finally:
        pygame.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Interactive multi-room prototype using the Game IR v0.15.0 runtime "
            "(v0.13.0/v0.14.0 remain loadable with --game-ir). "
            f"Controls: {CONTROLS_SUMMARY}"
        )
    )
    parser.add_argument(
        "--game-ir",
        default=None,
        help=(f"Game IR JSON path (default: {PHASE20_23_GAME_IR_REL.as_posix()}; "
              f"v0.14.0: {PHASE16_19_GAME_IR_REL.as_posix()}; legacy v0.13.0: {DEFAULT_GAME_IR_REL.as_posix()})"),
    )
    parser.add_argument("--scale", type=int, default=3, help="integer nearest-neighbour display scale (default: 3)")
    parser.add_argument("--debug", action="store_true", help="show the debug overlay at launch")
    parser.add_argument("--no-audio", action="store_true", help="disable the optional approximate audio cue sink")
    parser.add_argument("--max-frames", type=int, default=None, help="exit after N rendered frames (smoke testing)")
    parser.add_argument("--screenshot", default=None, help="save the final window surface as PNG before exit")
    parser.add_argument("--state-log", default=None,
                        help="write NDJSON per-frame runtime state/frame-hash log (real-window validation)")
    args = parser.parse_args(argv)
    if args.scale < 1:
        print("error: --scale must be >= 1", file=sys.stderr)
        return 2
    if args.max_frames is not None and args.max_frames < 1:
        print("error: --max-frames must be >= 1", file=sys.stderr)
        return 2
    try:
        result = run_prototype(
            args.game_ir,
            scale=args.scale,
            show_overlay=args.debug,
            use_audio=not args.no_audio,
            max_frames=args.max_frames,
            screenshot_path=args.screenshot,
            state_log_path=args.state_log,
        )
    except GameIrError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - CLI guard (pygame/SDL/resource errors)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.max_frames is not None or args.screenshot is not None:
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
