"""Phase 15 interactive Room 0 prototype application (pygame presentation).

Run with::

    python runtime/run_room0_prototype.py

All game semantics are executed by the existing Game IR ``Engine``.  This
module only maps keyboard events to Game IR actions, runs the fixed 60 Hz
scheduler, presents the rendered frame with nearest-neighbour scaling and
optionally draws the runtime-state debug overlay.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:  # pragma: no cover - pygame is present in the target environment
    import pygame
except Exception:  # pragma: no cover
    pygame = None  # type: ignore[assignment]

from ..errors import GameIrError
from .overlay import build_debug_lines, render_overlay
from .session import DEFAULT_GAME_IR_REL, PHASE16_19_GAME_IR_REL, Room0Session

REPO_ROOT = Path(__file__).resolve().parents[3]
# Phase 15 legacy default retained as a named constant for historical tests/tools.
DEFAULT_GAME_IR = REPO_ROOT / DEFAULT_GAME_IR_REL
# Phase 16-19 current interactive default: additive Game IR v0.14.0.
CURRENT_GAME_IR = REPO_ROOT / PHASE16_19_GAME_IR_REL
WINDOW_CAPTION = "Dizzy Room 0 prototype (Game IR v0.14.0)"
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
        return CURRENT_GAME_IR
    return Path(path)


def run_prototype(
    game_ir_path: str | Path | None = None,
    *,
    scale: int = 3,
    show_overlay: bool = False,
    use_audio: bool = True,
    max_frames: int | None = None,
    screenshot_path: str | Path | None = None,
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
        frames = 0
        while app.running:
            dt = clock.tick(60) / 1000.0
            for event in pygame.event.get():
                app.handle_event(event)
            app.update(dt)
            app.render(screen)
            pygame.display.flip()
            frames += 1
            if max_frames is not None and frames >= max_frames:
                break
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
            "Interactive Room 0 prototype using the Game IR v0.14.0 runtime "
            "(v0.13.0 remains loadable with --game-ir). "
            f"Controls: {CONTROLS_SUMMARY}"
        )
    )
    parser.add_argument(
        "--game-ir",
        default=None,
        help=f"Game IR JSON path (default: {PHASE16_19_GAME_IR_REL.as_posix()}; legacy v0.13.0: {DEFAULT_GAME_IR_REL.as_posix()})",
    )
    parser.add_argument("--scale", type=int, default=3, help="integer nearest-neighbour display scale (default: 3)")
    parser.add_argument("--debug", action="store_true", help="show the debug overlay at launch")
    parser.add_argument("--no-audio", action="store_true", help="disable the optional approximate audio cue sink")
    parser.add_argument("--max-frames", type=int, default=None, help="exit after N rendered frames (smoke testing)")
    parser.add_argument("--screenshot", default=None, help="save the final window surface as PNG before exit")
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
