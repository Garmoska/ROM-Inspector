#!/usr/bin/env python
"""Backwards-compatible launcher entry point.

This used to launch the development Room 0 prototype on the historical v0.15
Game IR.  Normal application startup now runs the full player-facing desktop
application on the bundled Game IR v0.22 release (50 rooms, title screen,
save/load, audio).  Historical Game IR documents remain selectable explicitly
with ``--game-ir`` for developer diagnostics.

Controls:
  Arrows               move / menu navigation
  Z or Space           A (jump)
  X                    B (action/interact)
  Enter                Start / menu select
  Right Shift          Select
  Esc                  Pause / back / exit
  F3 or `              toggle debug overlay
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
