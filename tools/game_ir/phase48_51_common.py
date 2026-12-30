"""Phase 48-51 shared constants/ROM helpers (v0.22.0); imported only by tools/tests."""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-48-51"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-44-47"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "6bcefd7225b2d23a706cb07ae846d9a24b03e2e9b3ad62395eb3fab0a4a880e9"
PREV40_DIR = REPO_ROOT / "output/semantic-model-v2/phase-40-43"
PREV36_DIR = REPO_ROOT / "output/semantic-model-v2/phase-36-39"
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

# Corrected FA45/$FA94 T11 loader destinations and bank recipes (ROM call-site derived).
FA45_DECODER_VERSION = "game_ir.presentation.fa45/1.0.0"
BANK_RECIPES_V022 = {
    "9": ["D3BD", "D98B_FIXED:D315", "DE1C:1F", "DE1C:20", "DE1C:21", "DE1C:22", "DE1C:23",
          "D98B_BANK:9C6C"],
    "10": ["D3BD", "FA45:0F", "DE1C:18", "DE1C:1A", "DE1C:19", "DE1C:1B", "D98B_FIXED:D315",
           "DF2C:9DE1"],
    "11": ["D3BD", "D98B_FIXED:D315", "DE1C:1D", "DE1C:1C", "DE1C:1E", "FA45:11",
           "DF2C:A0BE", "D98B_BANK:9AB6"],
    "13": ["D3BD", "D98B_BANK:8001", "FA45:0C", "DE1C:24", "FA45:0D", "D98B_FIXED:D2E4",
           "DF2C:8C1C"],
    "14": ["D3BD", "DE1C:0C", "D98B_FIXED:D315", "DF2C:B0C3", "DE1C:01", "FA45:10", "DE1C:25"],
}
ENTRY_FA45_INDICES = {"10": [0x0F], "11": [0x11], "13": [0x0C, 0x0D], "14": [0x10]}
