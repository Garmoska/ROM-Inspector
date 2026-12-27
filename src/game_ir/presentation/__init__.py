"""Phase 15 interactive Room 0 presentation package.

The package integrates with the existing Game IR runtime; it does not
reimplement simulation rules.
"""
from .input_adapter import InputAdapter, default_key_bindings
from .overlay import build_debug_lines, render_overlay
from .renderer import Room0Renderer, scale_rgb_nearest
from .scheduler import FixedStepScheduler
from .session import DEFAULT_GAME_IR_REL, Room0Session

__all__ = [
    "InputAdapter",
    "default_key_bindings",
    "FixedStepScheduler",
    "Room0Renderer",
    "scale_rgb_nearest",
    "Room0Session",
    "DEFAULT_GAME_IR_REL",
    "build_debug_lines",
    "render_overlay",
]
