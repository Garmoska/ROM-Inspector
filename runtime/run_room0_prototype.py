#!/usr/bin/env python
"""Launch the Phase 15 interactive Room 0 prototype.

Examples:
  python runtime/run_room0_prototype.py
  python runtime/run_room0_prototype.py --debug --scale 3
  python runtime/run_room0_prototype.py --max-frames 30 --screenshot out.png

Controls:
  Left / Right arrows  move left / right
  Z or Space           jump (NES A button)
  X                    action / interact (NES B button)
  Enter                start (NES Start, edge-press; unused in Room 0 IR)
  R                    restart Room 0 scenario
  F3 or `              toggle debug overlay
  Esc                  quit
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation.app import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
