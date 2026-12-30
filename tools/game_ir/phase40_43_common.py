"""Phase 40-43 shared constants and ROM helpers (additive over Phase 36-39).

Nothing here is imported by the runtime.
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
PKG = REPO_ROOT / "output/semantic-model-v2/phase-40-43"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-36-39"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa"
PREV32_DIR = REPO_ROOT / "output/semantic-model-v2/phase-32-35"
PREV32_IR = PREV32_DIR / "game_ir.json"
PREV32_SHA = "43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402"
MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
RESEARCH_DIR = REPO_ROOT / "research/external/dizzy"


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
    base = 16 + (15 if cpu >= 0xC000 else bank) * 16384
    win = 0xC000 if cpu >= 0xC000 else 0x8000
    start = base + (cpu - win)
    return rom[start:start + length]


def bank_byte(rom: bytes, bank: int, cpu: int) -> int:
    return bank_bytes(rom, bank, cpu, 1)[0]


# Mini-game collision map configuration reconstructed from ROM init code:
#   bank9  $9694 len $180 ring; records $A96D (128 ptrs); map init $97E4
#   bank10 $9A4B len $1A0 ring; records $9D53 (71 ptrs); map init $9BBB
#   bank13 $96C8 len $7F0 ring; records $9EC0 (75 ptrs); map init $9E88
#   bank14 $A80B len $478 ring; records $99B1 (93 ptrs); map init $AC53
# Derived from JSR $CB94 (fixed $CB94-$CC13) setting $4D=1, $52=$50, $4B=8,
# $4C=max_col, and from $50/$51 ring-base reloads in $CDA4 ($CF87-$CF8D).
MAP_CONFIG: dict[int, dict[str, Any]] = {
    9: {"ring_base": 0x9694, "ring_size": 0x180, "max_col": 0x30,
        "record_table": 0xA96D, "record_count": 128, "map_table": 0x97E4},
    10: {"ring_base": 0x9A1B, "ring_size": 0x1A0, "max_col": 0x34,
         "record_table": 0x9D53, "record_count": 71, "map_table": 0x9BBB},
    13: {"ring_base": 0x96C8, "ring_size": 0x7F0, "max_col": 0xFE,
         "record_table": 0x9EC0, "record_count": 75, "map_table": 0x9E88},
    14: {"ring_base": 0xA80B, "ring_size": 0x478, "max_col": 0x8F,
         "record_table": 0x99B1, "record_count": 93, "map_table": 0xAC53},
}


def extract_map(rom: bytes, bank: int) -> dict[str, Any]:
    cfg = MAP_CONFIG[bank]
    ring = bank_bytes(rom, bank, cfg["ring_base"], cfg["ring_size"])
    ptrs: list[int] = []
    recs: list[int] = []
    for i in range(cfg["record_count"]):
        t = cfg["record_table"] + 2 * i
        lo, hi = bank_bytes(rom, bank, t, 2)
        p = lo | (hi << 8)
        ptrs.append(p)
        recs.extend(bank_bytes(rom, bank, p, 17))
    return {"cfg": dict(cfg), "ring": ring, "ptrs": ptrs, "records": recs}


def minigame_names() -> dict[int, str]:
    """ROM-verified identity of each mini-game bank (screenshots + draw/flow code)."""
    return {
        9: "showdown_in_zaks_tower",
        10: "bubble_dizzy",
        11: "archery_game",
        13: "mine_cart_ride",
        14: "dizzy_down_the_rapids",
    }
