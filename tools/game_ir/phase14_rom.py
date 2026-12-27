"""Phase 14 ROM decode helper (development/validation only; not used at runtime).

Usage:
    python tools/game_ir/phase14_rom.py disasm BANK START END [--bytes]
    python tools/game_ir/phase14_rom.py bytes BANK START LEN
    python tools/game_ir/phase14_rom.py hexdump BANK START LEN

Bank 15 is the fixed bank ($C000-$FFFF); banks 0..14 map at $8000-$BFFF.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import cpu6502, room_extraction as rx  # noqa: E402

FIXED = 15


def banks():
    return rx.prg_banks(rx.load_rom(REPO_ROOT))


def disasm(banks_, bank: int, start: int, end: int) -> list[str]:
    base = 0xC000 if bank == FIXED else 0x8000
    data = banks_[bank]
    pc = start
    out = []
    while pc <= end:
        ins = cpu6502.decode(data, pc - base, pc)
        text = ins.text.split(" ;")[0] if ins.text else ""
        out.append(f"{pc:04X}: {ins.raw.hex():<10s} {ins.mnemonic:<4s} {text}".rstrip())
        if ins.length <= 0:
            break
        pc += ins.length
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["disasm", "bytes", "hexdump"])
    ap.add_argument("bank", type=lambda s: int(s, 0))
    ap.add_argument("start", type=lambda s: int(s, 0))
    ap.add_argument("end", type=lambda s: int(s, 0))
    args = ap.parse_args()
    b = banks()
    if args.cmd == "disasm":
        for line in disasm(b, args.bank, args.start, args.end):
            print(line)
    elif args.cmd == "bytes":
        raw = rx.bank_read(b, args.bank, args.start, args.end)
        print(" ".join(f"{x:02X}" for x in raw))
    else:
        raw = rx.bank_read(b, args.bank, args.start, args.end)
        for i in range(0, len(raw), 16):
            print(f"{args.start + i:04X}: " + " ".join(f"{x:02X}" for x in raw[i:i + 16]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
