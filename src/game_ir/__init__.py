"""Independent Game Intermediate Representation (Game IR) runtime package.

This package requires neither the original ROM nor any NES emulator or analysis
framework. It loads Game IR JSON + extracted resource files and executes the
reconstructed vertical slice deterministically.
"""
from .errors import GameIrError, GameIrValidationError, GameIrResourceError, GameIrRuntimeError
from .loader import load_game_ir, load_scenario, validate_game_ir
from .runtime.engine import Engine
from .systems.resources import ResourceManager

__all__ = [
    "GameIrError", "GameIrValidationError", "GameIrResourceError", "GameIrRuntimeError",
    "load_game_ir", "load_scenario", "validate_game_ir", "Engine", "ResourceManager",
]
