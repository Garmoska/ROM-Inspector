"""Phase 44-47 shared constants and ROM helpers (additive over Phase 40-43).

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
PKG = REPO_ROOT / "output/semantic-model-v2/phase-44-47"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-40-43"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d"
PREV36_DIR = REPO_ROOT / "output/semantic-model-v2/phase-36-39"
PREV36_IR = PREV36_DIR / "game_ir.json"
PREV36_SHA = "5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa"
MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
RESEARCH_DIR = REPO_ROOT / "research/external/dizzy"

# F004 shared life-lost screen (fixed $F004 -> bank 10 $A5C2).
F004_ENTRY_FIXED = 0xF004
F004_BODY_BANK = 10
F004_BODY_CPU = 0xA5C2
F004_SETUP_LIVES_TICKS = 59      # 35 (A70E) + 19 (A6E5) + 5 fixed vblank/flush waits (capture bank13 crash)
F004_LOOP_TICKS = 200            # $61 = 200 iterations of $A7A7 loop
F004_GAMEOVER_SETUP_TICKS = 38   # 14 (A70E) + 19 (A6E5) + 5 fixed waits (ROM-derived)
# Restore/load latency between $E142 (JSR $8001 returned) and destination room commit.
RESTORE_LATENCY = {9: 15, 10: 16, 11: 16, 13: 15, 14: 15}
RESTORE_LATENCY_ENDING = {10: 15}

ANIM_STATE_PTR_TABLE = 0xD151
ANIM_SCRIPT_BYTES = 0xD191
ANIM_SCRIPT_END = 0xD247
ANIM_STATE_COUNT = 31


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


# Bank 11 has tables interleaved with code below $93C4; expose the whole bank window.
ROMDATA_WINDOWS: dict[int, dict[str, Any]] = {
    11: {"base": 0x8000, "end": 0xC000,
         "evidence": "bank11 tables $8AB9/$8BBB/$8DB9/$8DBD/$9053/$93C4 interleaved with code $8001-$93C3; "
                     "whole-window table avoids split code/data extraction"},
}

MAP_COLLISION_BANK9_BITS = 0x8CC6


def minigame_names() -> dict[int, str]:
    return {
        9: "showdown_in_zaks_tower",
        10: "bubble_dizzy",
        11: "archery_game",
        13: "mine_cart_ride",
        14: "dizzy_down_the_rapids",
    }


def extract_anim_tables(rom: bytes) -> dict[str, list[int]]:
    ptrs: list[int] = []
    for s in range(ANIM_STATE_COUNT):
        lo = bank_byte(rom, 15, ANIM_STATE_PTR_TABLE + 2 * s)
        hi = bank_byte(rom, 15, ANIM_STATE_PTR_TABLE + 2 * s + 1)
        ptrs.append(lo | (hi << 8))
    scripts = list(bank_bytes(rom, 15, ANIM_SCRIPT_BYTES, ANIM_SCRIPT_END - ANIM_SCRIPT_BYTES))
    return {"ptrs": ptrs, "scripts": scripts}
