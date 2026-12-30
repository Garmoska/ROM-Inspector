"""Phase 40-43 mini-game presentation inventory and bytewise checkpoint analysis.

Reads MesenCE capture artifacts (CHR-RAM 8192 B, physical nametable 2048 B,
PPU nametable debug 4096 B, palette 32 B, OAM 256 B, screenshots) and builds
a reproducible inventory + pairwise bytewise comparison summary per mini-game.
Pure read-only analysis of captured evidence; no emulator execution here.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase40_43_common as C  # noqa: E402

PKG = C.PKG
EV = PKG / "evidence"
OUT = EV / "presentation"
BASE_CAP = C.BASE_DIR / "evidence/emulator"
NEW_CAP = EV / "emulator"

BANK_CAPTURES = {
    13: ["controlled_minigame_bank13_entry", "controlled_minigame_bank13_result1",
         "controlled_bank13_exit2", "controlled_bank13_exit3", "controlled_bank13_exit4",
         "controlled_bank13_crash"],
    14: ["controlled_minigame_bank14_entry", "controlled_minigame_bank14_result2",
         "controlled_bank14_exit2", "controlled_bank14_exit3"],
    9: ["controlled_minigame_bank9_entry", "controlled_bank9_goal", "controlled_bank9_gameover"],
    10: ["controlled_minigame_bank10_entry", "controlled_bank10_death", "controlled_bank10_ending"],
    11: ["controlled_minigame_bank11_entry", "controlled_bank11_controls_ab", "controlled_bank11_success", "controlled_bank11_fail"],
}

# Graphics loader descriptor pointers observed in bank init code (ROM evidence).
ROM_GRAPHICS_POINTERS = {
    9: [
        {"routine": "$D98B", "pointer": "fixed:$D315", "call": "bank9:$8016 LDX #$15/LDY #$D3"},
        {"routine": "$DF2C", "pointer": "fixed:$D39C/$D3A1 variant table", "call": "bank9:$806E JSR $DA92"},
        {"routine": "$8E17 ending", "pointer": "fixed:$8D60 / $8D77 streams", "call": "bank9:$8E2C/$8E54/$8E5C"},
        {"routine": "$FA45", "pointer": "DE1C tile/CHR bank loader", "call": "bank9:$802D-$8043 DE1C $1F-$23"},
    ],
    10: [
        {"routine": "$D98B", "pointer": "fixed:$D315", "call": "bank10:$8071 LDX #$15/LDY #$D3"},
        {"routine": "$DF2C", "pointer": "fixed:$9DE1 / $9E04 / $9E27 (03CD variants)", "call": "bank10:$809D-$80B2"},
        {"routine": "$DE1C/$FA45", "pointer": "loader calls $0F,$18-$1B", "call": "bank10:$8021-$803F"},
    ],
    11: [
        {"routine": "$D98B", "pointer": "fixed:$D315; fixed:$A0BE/$A0E1/$A104 (03CD variants); fixed:$9AB6", "call": "bank11:$8020-$80A1"},
        {"routine": "$DF2C", "pointer": "variant table $A0BE/$A0E1/$A104", "call": "bank11:$8085-$809A"},
        {"routine": "$DE1C/$FA45", "pointer": "loader calls $11,$1C-$1E", "call": "bank11:$806C-$8082"},
    ],
    13: [
        {"routine": "$D98B", "pointer": "bank13:$8001 (X=1,Y=$80)", "call": "bank13:$8021-$8025"},
        {"routine": "$FA45/$DE1C", "pointer": "loader calls $0C,$24,$0D", "call": "bank13:$803D-$8044"},
        {"routine": "$D98B", "pointer": "fixed:$D2E4", "call": "bank13:$8051-$8055"},
        {"routine": "$D98B", "pointer": "bank13:$8C1C (via $DF2C)", "call": "bank13:$80BF-$80C3"},
    ],
    14: [
        {"routine": "$D98B", "pointer": "fixed:$D315", "call": "bank14:$804D-$8051"},
        {"routine": "$DF2C", "pointer": "fixed:$B0C3/$B0E6/$B109 variants ($03CD)", "call": "bank14:$9136-$914B"},
        {"routine": "$DE1C/$FA45", "pointer": "loader calls $01,$10,$25", "call": "bank14:$914E-$915A"},
    ],
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_hex(path: Path) -> bytes:
    return bytes.fromhex(path.read_text(encoding="ascii").strip())


def capture_dir(sid: str) -> Path:
    p = NEW_CAP / sid
    if p.is_dir():
        return p
    return BASE_CAP / sid


def checkpoints(cap: Path) -> list[int]:
    cps = []
    for p in cap.glob("chr_*.bin"):
        try:
            cps.append(int(p.stem.split("_")[1]))
        except ValueError:
            pass
    return sorted(cps)


def diff_bytes(a: bytes, b: bytes) -> dict[str, Any]:
    assert len(a) == len(b)
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    if not diff:
        return {"differing_bytes": 0, "first_diff_offsets": []}
    return {"differing_bytes": len(diff), "first_diff_offsets": diff[:16]}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    inventory: dict[str, Any] = {
        "schema": "rom-inspector-minigame-presentation-inventory/1",
        "ir_version": "0.20.0",
        "artifacts_per_checkpoint": {
            "chr_ram": "chr_<frame>.bin 8192 bytes",
            "nametable_physical": "ntphys_<frame>.hex 2048 bytes (nesNametableRam)",
            "nametable_ppu_debug": "ntppu_<frame>.hex 4096 bytes (nesPpuDebug $2000-$2FFF)",
            "palette_ram": "pal_<frame>.hex 32 bytes",
            "oam_shadow": "oam_<frame>.hex 256 bytes",
            "ram": "ram_<frame>.bin 2048 bytes",
            "screenshot": "shot_<frame>.png 256x224 viewport",
        },
        "rom_graphics_descriptor_pointers": {str(k): v for k, v in ROM_GRAPHICS_POINTERS.items()},
        "minigames": {},
        "total_checkpoint_sets": 0,
        "total_artifact_files": 0,
    }
    comparisons: dict[str, Any] = {}
    for bank, sids in BANK_CAPTURES.items():
        bank_entry: dict[str, Any] = {
            "bank": bank, "name": C.minigame_names()[bank],
            "captures": {}, "checkpoint_comparisons": [],
        }
        for sid in sids:
            cap = capture_dir(sid)
            if not cap.is_dir():
                bank_entry["captures"][sid] = {"available": False}
                continue
            cps = checkpoints(cap)
            cdata = {"available": True, "capture_dir": str(cap.relative_to(C.REPO_ROOT)).replace("\\", "/"),
                     "checkpoints": cps, "artifacts": {}}
            for cp in cps:
                frame = f"{cp:05d}"
                entry = {}
                for label, fname in (
                    ("chr", f"chr_{frame}.bin"),
                    ("ntphys", f"ntphys_{frame}.hex"),
                    ("ntppu", f"ntppu_{frame}.hex"),
                    ("pal", f"pal_{frame}.hex"),
                    ("oam", f"oam_{frame}.hex"),
                    ("ram", f"ram_{frame}.bin"),
                    ("shot", f"shot_{frame}.png"),
                ):
                    p = cap / fname
                    if p.is_file():
                        data = p.read_bytes()
                        entry[label] = {"file": fname, "size": len(data), "sha256": sha(data)}
                        inventory["total_artifact_files"] += 1
                cdata["artifacts"][str(cp)] = entry
                inventory["total_checkpoint_sets"] += 1
            bank_entry["captures"][sid] = cdata
            # pairwise comparisons against first checkpoint within capture
            if len(cps) >= 2:
                first = cps[0]
                for cp in cps[1:]:
                    row = {"capture": sid, "from_frame": first, "to_frame": cp}
                    for label, suffix, loader in (
                        ("chr", "chr_{}.bin", lambda p: p.read_bytes()),
                        ("ntphys", "ntphys_{}.hex", load_hex),
                        ("pal", "pal_{}.hex", load_hex),
                        ("oam", "oam_{}.hex", load_hex),
                    ):
                        pa = cap / suffix.format(f"{first:05d}")
                        pb = cap / suffix.format(f"{cp:05d}")
                        if pa.is_file() and pb.is_file():
                            row[label] = diff_bytes(loader(pa), loader(pb))
                    row["screenshot_changed"] = (
                        sha((cap / f"shot_{first:05d}.png").read_bytes()) !=
                        sha((cap / f"shot_{cp:05d}.png").read_bytes())
                        if (cap / f"shot_{first:05d}.png").is_file() and
                           (cap / f"shot_{cp:05d}.png").is_file() else None)
                    bank_entry["checkpoint_comparisons"].append(row)
                    comparisons.setdefault(str(bank), []).append(row)
        inventory["minigames"][str(bank)] = bank_entry
    # Cross-capture initial checkpoint consistency where captures share early frame
    cross = []
    # Summarize static/dynamic presentation findings
    summary_rows = []
    for bank, rows in comparisons.items():
        if not rows:
            continue
        chr_changes = sum(1 for r in rows if r.get("chr", {}).get("differing_bytes", 0) > 0)
        nt_changes = sum(1 for r in rows if r.get("ntphys", {}).get("differing_bytes", 0) > 0)
        pal_changes = sum(1 for r in rows if r.get("pal", {}).get("differing_bytes", 0) > 0)
        oam_changes = sum(1 for r in rows if r.get("oam", {}).get("differing_bytes", 0) > 0)
        summary_rows.append({
            "bank": int(bank), "name": C.minigame_names()[int(bank)],
            "comparisons": len(rows),
            "pairs_with_chr_change": chr_changes,
            "pairs_with_nametable_change": nt_changes,
            "pairs_with_palette_change": pal_changes,
            "pairs_with_oam_change": oam_changes,
        })
    out = {
        "inventory": inventory,
        "checkpoint_comparisons": comparisons,
        "dynamic_summary": summary_rows,
        "classification": {
            "chr_ram_checkpoints": "captured bytewise per checkpoint; changes quantified between first/late checkpoints",
            "nametable_attributes": "ntphys/ntppu captured bytewise per checkpoint; engine renderer does not replay minigame nametables (classified residual)",
            "palette_oam": "palette (32B) and OAM (256B) captured bytewise per checkpoint; minigame OAM composition not yet replayed by engine",
            "screenshots": "PNG screenshots retained per checkpoint for visual reference",
            "limitations": "Full per-frame engine-vs-emulator PPU bytewise replay for all five mini-games is not established; "
                           "this inventory and checkpoint delta analysis quantify the presentation states and support "
                           "future renderer integration. ROM D98B/$DF2C descriptor pointers are inventoried for "
                           "static CHR/nametable reconstruction. No separate renderer bypassing Game IR was introduced.",
        },
    }
    C.write_json(OUT / "minigame_presentation_inventory.json", out)
    # Markdown summary
    lines = [
        "# Phase 40-43 Mini-Game Presentation Inventory",
        "",
        f"Checkpoint sets inventoried: {inventory['total_checkpoint_sets']}; artifact files: {inventory['total_artifact_files']}.",
        "",
        "| Bank | Mini-game | Captures | Comparison pairs | CHR-changing | NT-changing | Palette-changing | OAM-changing |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for bank, sids in BANK_CAPTURES.items():
        b = inventory["minigames"][str(bank)]
        avail = sum(1 for s in sids if b["captures"].get(s, {}).get("available"))
        srow = next((r for r in summary_rows if r["bank"] == bank), {})
        lines.append(f"| {bank} | {C.minigame_names()[bank]} | {avail}/{len(sids)} | {srow.get('comparisons',0)} | "
                     f"{srow.get('pairs_with_chr_change',0)} | {srow.get('pairs_with_nametable_change',0)} | "
                     f"{srow.get('pairs_with_palette_change',0)} | {srow.get('pairs_with_oam_change',0)} |")
    lines += [
        "",
        "## Per-bank checkpoint deltas",
        "",
    ]
    for bank, rows in comparisons.items():
        lines.append(f"### Bank {bank} ({C.minigame_names()[int(bank)]})")
        for r in rows:
            lines.append(f"- {r['capture']} {r['from_frame']}->{r['to_frame']}: "
                         f"CHR {r.get('chr',{}).get('differing_bytes')}B, "
                         f"NTphys {r.get('ntphys',{}).get('differing_bytes')}B, "
                         f"PAL {r.get('pal',{}).get('differing_bytes')}B, "
                         f"OAM {r.get('oam',{}).get('differing_bytes')}B, "
                         f"screenshot_changed={r.get('screenshot_changed')}")
        lines.append("")
    (OUT / "minigame_presentation_inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("presentation inventory written:", inventory["total_checkpoint_sets"], "checkpoint sets,",
          inventory["total_artifact_files"], "artifacts")
    for row in summary_rows:
        print(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
