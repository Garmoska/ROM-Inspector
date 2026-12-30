"""Phase 36-39 shared constants and ROM helpers (additive over Phase 32-35).

Used by the IR builder, validation, capture, residual, performance and
finalization tools.  Nothing here is imported by the runtime.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-36-39"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-32-35"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402"
PREV17_DIR = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
PREV17_IR = PREV17_DIR / "game_ir.json"
PREV17_SHA = "ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609"
MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_json(p: Path) -> Any:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write_json(p: Path, obj: Any, *, sort_keys: bool = True) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n",
                 encoding="utf-8")


def bank_bytes(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    base = 16 + bank * 16384
    win = 0xC000 if bank == 15 else 0x8000
    start = base + (cpu - win)
    return rom[start:start + length]


def bank11_motion_table(rom: bytes) -> list[int]:
    return list(bank_bytes(rom, 11, 0x93C4, 52))
