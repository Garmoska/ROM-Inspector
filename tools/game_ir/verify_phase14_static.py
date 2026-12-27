"""Phase 14 Stage A static-completion verifier (read-only).

Verifies:
  * ROM SHA-256
  * the four Stage A evidence JSON files parse, carry expected schemas, and all
    embedded verification checks are ok
  * independent spot-checks of ROM bytes and structure counts
  * all pre-existing files are byte-identical to the Phase 14 starting-state manifest
    (only new Phase 14 / approved Stage A files may exist)

Run from the repository root:
    python tools/game_ir/verify_phase14_static.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from rom_inspector import room_extraction as rx  # noqa: E402

EVID = ROOT / "output/semantic-model-v2/phase-14/evidence"
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
START_MANIFEST = EVID / "phase14_starting_state.sha256.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    failures: list[str] = []

    def require(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            failures.append(f"{name}: {detail}")

    rom = (ROOT / ROM_REL).read_bytes()
    require("rom_sha", hashlib.sha256(rom).hexdigest() == ROM_SHA)
    banks = rx.prg_banks(rom)

    def rb(bank: int, cpu: int, n: int = 1) -> bytes:
        return rx.bank_read(banks, bank, cpu, n)

    files = {
        "b43f_branch_ledger.json": "rom-inspector-phase14-b43f-branch-ledger/1",
        "metasprite_descriptor_inventory.json": "rom-inspector-phase14-metasprite-inventory/1",
        "shared_scratch_analysis.json": "rom-inspector-phase14-shared-scratch-analysis/1",
        "death_reset_analysis.json": "rom-inspector-phase14-death-reset-analysis/1",
    }
    docs = {}
    for name, schema in files.items():
        p = EVID / name
        require(f"{name}_exists", p.is_file())
        if not p.is_file():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        docs[name] = doc
        require(f"{name}_schema", doc.get("schema") == schema, str(doc.get("schema")))
        checks = doc.get("verification_checks", [])
        require(f"{name}_checks_present", len(checks) > 0)
        bad = [c["name"] for c in checks if not c.get("ok")]
        require(f"{name}_checks_ok", not bad, str(bad))
        print(f"{name}: sha256={sha(p)} checks={len(checks)}")

    # Independent ROM spot checks.
    require("b43f_skip", rb(0, 0xB43F, 5) == bytes([0xA5, 0x9D, 0xC9, 0x05, 0xB0]))
    require("b43f_rng_sites", all(rb(0, a, 3) == bytes([0x20, 0x9E, 0xFC]) for a in (0xB513, 0xB542, 0xB549, 0xB574)))
    require("d63f_entry", rb(15, 0xD63E, 4) == bytes([0x18, 0x08, 0x86, 0x3E]))
    require("d63f_table_first", rb(15, 0xE383, 2) == bytes([0x75, 0xE4]))
    require("scratch_clear", rb(0, 0x8782, 10) == bytes([0xA2, 0x18, 0xA9, 0x00, 0x9D, 0x16, 0x05, 0xCA, 0xD0, 0xFA]))
    require("reset_vector", rb(15, 0xFFFC, 2) == bytes([0x20, 0xEE]))

    if "metasprite_descriptor_inventory.json" in docs:
        inv = docs["metasprite_descriptor_inventory.json"]
        require("descriptor_count_121", len(inv["descriptors"]) == 121)
        require("descriptor_0x36", inv["descriptors"][0x36]["total_sprites"] == 16)
        require("descriptor_0x6A", inv["descriptors"][0x6A]["total_sprites"] == 9)
    if "b43f_branch_ledger.json" in docs:
        led = docs["b43f_branch_ledger.json"]
        require("stage_table_30", len(led["stage_table"]) == 30)
        require("branch_nodes_present", len(led["branch_nodes"]) >= 20)
    if "shared_scratch_analysis.json" in docs:
        sa = docs["shared_scratch_analysis.json"]
        require("scratch_region_len", sa["region"]["length"] == 24)

    # Preservation: every file in the Phase 14 starting-state manifest must be byte-identical.
    if START_MANIFEST.is_file():
        m = json.loads(START_MANIFEST.read_text(encoding="utf-8"))
        bad = []
        for rel, info in m["files"].items():
            p = ROOT / rel
            if not p.is_file() or sha(p) != info["sha256"]:
                bad.append(rel)
        require("starting_state_preserved", not bad, str(bad[:10]))
        print(f"starting state: {len(m['files'])} files checked, {len(bad)} mismatch")
    else:
        failures.append("starting-state manifest missing")

    if failures:
        print("FAILURES:")
        for f in failures:
            print("  -", f)
        return 1
    print("Stage A static verification: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
