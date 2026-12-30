#!/usr/bin/env python
"""Launch the player-facing Dizzy desktop application (Game IR v0.22 release).

Examples:
  python runtime/run_game.py
  python runtime/run_game.py --scale 3 --debug
  python runtime/run_game.py --diagnostics
  python runtime/run_game.py --max-frames 30 --screenshot out.png --no-audio
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation.game_app import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
