"""Build all Phase 13 static-first artifacts (ROM-only, deterministic).

Run from repository root:
    PYTHONPATH=src python tools/game_ir/build_phase13_static.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import phase13_analysis as pa  # noqa: E402
from rom_inspector import room_extraction as rx  # noqa: E402
from rom_inspector import room_render_static as rr  # noqa: E402

OUT = REPO_ROOT / "output/semantic-model-v2/phase-13-static"
TARGET_ROOMS = [0x11, 0x2D, 0x2E, 0x2F]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build() -> dict:
    for sub in ("evidence", "rooms", "maps", "renders", "collision", "objects", "handlers", "elevator", "runtime", "reports"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    # 1. Extract rooms through the universal CLI path.
    rx.main(["--repo-root", str(REPO_ROOT), "--out", str(OUT / "rooms")])
    rooms_manifest = json.loads((OUT / "rooms/extraction_manifest.json").read_text(encoding="utf-8"))
    rooms_docs = {
        k: json.loads((OUT / f"rooms/room_{k[2:].lower()}.json").read_text(encoding="utf-8"))
        for k in rooms_manifest["rooms"]
    }

    # 2. Deterministic renders.
    render_manifest = rr.render_all(TARGET_ROOMS, REPO_ROOT, OUT / "renders")

    # 3. Static semantic evidence.
    collision = pa.build_collision_evidence(REPO_ROOT, rooms_docs)
    jwrite(OUT / "evidence/collision_evidence.json", collision)
    oam_rng = pa.build_oam_rng_budget(REPO_ROOT, rooms_docs)
    jwrite(OUT / "evidence/oam_rng_budget.json", oam_rng)
    jwrite(OUT / "handlers/oam_rng_budget.json", oam_rng)
    jwrite(OUT / "runtime/runtime_reconciliation.json", oam_rng["runtime_reconciliation"])
    elevator = pa.build_elevator_model(REPO_ROOT)
    jwrite(OUT / "elevator/elevator_state_model.json", elevator)
    items = pa.build_item_use_model(REPO_ROOT)
    jwrite(OUT / "handlers/item_use_handlers.json", items)
    jwrite(OUT / "evidence/item_use_handlers.json", items)

    # 4. Per-room derived views (collision matrices, maps, objects).
    for key, doc in rooms_docs.items():
        tag = key[2:].lower()
        jwrite(OUT / f"collision/room_{tag}_collision.json", {
            "room": key, "aux_pointer_cpu": doc["collision"]["aux_pointer_cpu"],
            "aux_hex": doc["collision"]["aux_hex"],
            "formula": doc["collision"]["formula"],
            "tile_solidity_map_256": doc["collision"]["tile_solidity_map_256"],
            "tile_solidity_used_tiles": doc["collision"]["tile_solidity_used_tiles"],
            "solid_tiles": doc["tilemap"]["solid_tiles"], "total_tiles": doc["tilemap"]["total_tiles"],
            "collision_sha256": doc["tilemap"]["collision_sha256"],
            "descriptors": {k: {"tile_ids": v["tile_ids_4x4_row_major"], "attr": v["attribute_byte"]}
                            for k, v in doc["descriptors"]["dictionary"].items()},
        })
        jwrite(OUT / f"maps/room_{tag}_map.json", {
            "room": key, "dimensions": doc["dimensions"],
            "header": doc["header"], "map": doc["map"],
            "tilemap_sha256": doc["tilemap"]["tiles_sha256"],
            "attributes_sha256": rx.sha256_bytes(bytes(doc["tilemap"]["attributes_per_32x32_block_row_major"])),
            "descriptor_bank": doc["descriptors"]["descriptor_bank"],
            "descriptor_table_cpu": doc["descriptors"]["descriptor_table_cpu"],
            "tile_solidity_used_tiles": doc["collision"]["tile_solidity_used_tiles"],
        })
        jwrite(OUT / f"objects/room_{tag}_objects.json", {
            "room": key,
            "t02_entries": [{k: e[k] for k in ("table_index", "cpu_address", "handler_index", "parameter", "handler", "placement")} for e in doc["t02"]["entries"]],
            "t13_records": doc["t13"]["records_in_room"],
        })
    jwrite(OUT / "objects/t13_all_records.json", items["t13_cross_reference"])

    # 5. Human-readable reports.
    write_reports(collision, oam_rng, elevator, items, render_manifest, rooms_docs)

    # 6. Artifact manifest with hashes.
    files = {}
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "artifact_manifest.json":
            files[p.relative_to(OUT).as_posix()] = {"sha256": sha256_file(p), "size": p.stat().st_size}
    manifest = {
        "schema": "rom-inspector-phase13-static-artifact-manifest/1",
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "generator": "tools/game_ir/build_phase13_static.py",
        "module_versions": {
            "room_extraction": rx.MODULE_VERSION,
            "room_render_static": rr.MODULE_VERSION,
            "phase13_analysis": pa.MODULE_VERSION,
        },
        "commands": [
            "PYTHONPATH=src python -m rom_inspector.room_extraction",
            "PYTHONPATH=src python -m rom_inspector.room_render_static",
            "PYTHONPATH=src python tools/game_ir/build_phase13_static.py",
        ],
        "file_count": len(files), "files": files,
        "capture_bytes_used_for_extraction_or_rendering": False,
    }
    jwrite(OUT / "evidence/artifact_manifest.json", manifest)
    return manifest


def write_reports(collision, oam_rng, elevator, items, render_manifest, rooms_docs) -> None:
    # Collision report
    lines = [
        "# Phase 13 static-first — tile/collision and dynamic $9754 analysis", "",
        "**Status:** CONFIRMED from ROM machine code.", "",
        "## Collision formula", "",
        "`solid = aux[tile >> 3] & (0x80 >> (tile & 7))`", "",
        "Proven by fixed-bank routine `$DFE0-$E03A` (shared `$DF48-$E03A` code region):",
        "- `$DFF2` selects bank 2 and `$E044` fetches the room map byte.",
        "- `$DFFA-$E01A` follows the descriptor pointer `$5E/$5F` and descriptor bank `$1B` (header bytes 3..4, 9).",
        "- `$E02C` `LDA $C200,Y` with fixed table `$C200[i] = i>>3`; `$E030` `LDA ($BB),Y` with `$BB/$BC` copied from header bytes 10..11 (`$C57A-$C581`).",
        "- `$E037` `AND $E03B,X` with `$E03B = 80 40 20 10 08 04 02 01`.", "",
        "## Dynamic tile updates `$9754`", "",
        "- `$9754` appends `(tile/descriptor, room, X, Y)` to RAM queues `$04AA/$03F9/$0434/$046F`.",
        "- Consumer `$976C` (called from `$EFCD`) calls `$96E5`; `$F3BD` enqueues PPU nametable writes in the `$0100` staging queue (4 columns x 4 tiles from descriptor data).",
        "- **Collision impact: none.** Collision reads bank-2 map ROM, descriptor-bank ROM and bank-1 aux ROM; `$9754` only writes PPU nametable via `$2007`. The absolute PPU target address depends on live scroll pointers (`$50-$53`, `$4F`).", "",
        "## Target-room $9754 call sites", "",
        "| Call | Handler | Effect |", "|---|---|---|",
    ]
    for c in collision["dynamic_tile_update_9754"]["target_room_relevant_call_sites"]:
        arg_ins = [i for i in c["disassembly"] if i["cpu"] == c["call_cpu"]][0]
        prev = [i for i in c["disassembly"] if i["cpu"] < c["call_cpu"]][-3:]
        lines.append(f"| {c['call_cpu']} | {c['handler']} | {c['call_cpu']} {arg_ins['mnemonic']} {arg_ins['operand']} |")
    lines += ["", "All ROM `JSR $9754` sites (including non-target handlers) are in `evidence/collision_evidence.json#dynamic_tile_update_9754.all_call_sites`.", ""]
    (OUT / "reports/COLLISION_ANALYSIS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # OAM/RNG report
    lines = [
        "# Phase 13 static-first — handler semantics, OAM cursor and RNG ledger", "",
        "**Machine-readable ledger:** `evidence/oam_rng_budget.json` (copy `handlers/oam_rng_budget.json`).", "",
        "## RNG routine `$FC9E`", "",
        "3-byte LFSR on `$0A/$0B/$0C`; returns result in A. Verified byte-for-byte (checks in JSON).", "",
        "## Cursor-dependent RNG law", "",
        "`$F9D6 -> bank14 $BEFC` (room 0x11) and `$F9DE -> $BEE1/$BEFC` (room 0x0F) run:", "",
        "```", "if $15 == 0: 0 calls", "else: repeat JSR $FC9E; X = (X + 4) mod 256 until X == 0", "=> calls = (256 - $15) / 4", "```", "",
        "`$15` is the OAM cursor reset each frame to `$48` by fixed `$DD49` (`$D4CA` NMI) and advanced by 4 per sprite by `$D7BF/$D7DD/$D85A/$D8D8/$D931/$D63F`.", "",
        "## Quantitative reconciliation (existing `full_ref` capture, no new run)", "",
        oam_rng["runtime_reconciliation"].get("room11_frame_statistics", {}).get("explanation", ""), "",
        "Key frames:", "",
        "| Frame | Tick | Room | x | y | $15 | RNG calls | Event FC9E | $F3 | $F4 | $AA | $076F |", "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for f, r in sorted(oam_rng["runtime_reconciliation"]["metric_key_frames"].items(), key=lambda kv: int(kv[0])):
        lines.append(f"| {f} | {r['tick']} | 0x{r['room']:02X} | {r['player_world_x']} | {r['player_screen_y']} | {r['oam_cursor_0015']} | {r['rng_calls']} | {r['event_fc9e_count']} | {r['meter_F3']} | {r['meter_display_F4']} | {r['player_mode_AA']} | {r['star_flag_076F']} |")
    lines += ["", "## Divergence explanations", ""]
    for k, v in oam_rng["runtime_reconciliation"]["divergence_explanations"].items():
        lines += [f"### {k}", f"- **Observed:** {v['observed']}", f"- **Static explanation:** {v['static_explanation']}", f"- **Confidence:** {v['confidence']}", ""]
    lines += ["## Handler ledger (summary)", "", "| Handler | Bank | Sprites | Cursor delta | RNG calls |", "|---|---|---|---|---|"]
    for name, h in oam_rng["handlers"].items():
        lines.append(f"| {name} | {h.get('bank')} | {h.get('emits_sprites')} | {h.get('cursor_delta')} | {h.get('rng_calls')} |")
    lines.append("")
    (OUT / "handlers/OAM_RNG_ANALYSIS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Elevator report
    lines = [
        "# Phase 13 static-first — elevator state model", "",
        "**JSON:** `elevator_state_model.json`.", "",
        "## Wrench", "",
        f"T13 record 2, room 0x11, world_x={elevator['wrench']['world_x']}, screen_y={elevator['wrench']['screen_y']}, handler 31 (`$BACC`).", "",
        "## Controller handler 31 (`$BACC-$BAFB`)", "",
        "- Room check: `$93 == $2D`.",
        "- Hitbox `$F84C(center_x=1017, center_y=160, half 24x10)` via `$20/$21=$03F9`, `A=$A0`, `Y=$0A`, `X=$18`.",
        "- On hit: `$8C30` clear display, `$0738=$0739=$073A=$073B=1`, `$D3F4(A=1,Y=2)`. No handler SFX; dispatch plays SFX 12.", "",
        "## Four mine lifts (`$9DA6-$9DDB`, stride 6)", "",
        "| Index | Flag | Room | world_x | y_top | y_alt | y_enable |", "|---|---|---|---|---|---|---|",
    ]
    for l in elevator["lift_table"]:
        if l["is_mine_lift"]:
            lines.append(f"| {l['index']} | {l['flag_cpu']} | 0x{l['room']:02X} | {l['world_x']} | {l['y_top']} | {l['y_alt']} | {l['y_enable']} |")
    lines += ["", "## State machine `$9DDC-$9FED`", "",
        "- State: `$03C7` lift y, `$03C8` mode ($80 standby/$00 idle/$01 down/$FF up/$02/$FE auto), `$03C9` overlap, `$0733,Y` enable flag.",
        "- Room change resets `$03C7=0`, `$03C9=0`, `$03C8=$80` (`$84C2-$84CC`) but does NOT reset flags.",
        "- New-game RAM clear `$0000-$07FF` (`$EE87-$EEA0`) clears flags.",
        "- Boarding: flag!=0, player `$A5==$11`, overlap `$03C9!=0` → SFX 14, `$B5=6`, `$D0C8($12)`, mode=+1 (at y_top) or -1 (otherwise, `$B5=5`).",
        "- Movement 1 px/frame; arrival at y_top/y_alt sets mode=0; if overlapping: SFX 18, `$B5=0`, `$D0C8(0)`.",
        "- Player coupling: while `$A5==$12`, `$A3 = lift_y + 2`.", "",
        "## Record 12 anomaly", "",
        elevator["record12_anomaly"]["conclusion"], "",
        "## Persistence", "",
        "- Room change: flags persist (no writes to `$0738-$073B` in `$8444`).",
        "- New game: cleared by full RAM clear.",
        "- Death/reset: UNKNOWN statically (D4 optional runtime).", "",
    ]
    (OUT / "elevator/elevator_state_model.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Item-use report
    lines = [
        "# Phase 13 static-first — item-use handlers", "",
        "**JSON:** `handlers/item_use_handlers.json` (copy in `evidence/`).", "",
        "## Dispatch (`$8BC0-$8C2C`, jump table `$8C3D`)", "",
        items["dispatch"]["common_effects"][0] + " ...", "",
        "Consumption: " + items["dispatch"]["queue_timer_shift"], "",
        "## Required handlers", "",
    ]
    for idx, h in items["handlers"].items():
        lines += [f"### Handler {idx} — {h['handler_cpu']} (bank 0)", ""]
        for k in ("required_room", "required_item", "overlap", "guards", "state_changes", "score", "sfx", "consumption", "failure", "notes", "cymbals_discrepancy"):
            if k in h and h[k] is not None:
                lines.append(f"- **{k}:** {h[k]}")
        lines.append("")
    lines += ["## Required T13 records", "", "| Rec | Room | world_x | screen_y | Handler | Text |", "|---|---|---|---|---|---|"]
    for idx, r in items["records"].items():
        lines.append(f"| {idx} | {r['room']} | {r['world_x']} | {r['screen_y']} | {r['item_use_handler_index']} | {r['item_text_decoded']} |")
    lines += ["", "## Resolved anomalies", "",
        "- **Record 12 / 'Grand Dizzy's elevator key':** handler 3 uses lift table entry `special_flag_index=2` (room 0x0B, world_x 180) and writes `$0735`; it does not affect the mine flags `$0738-$073B`.",
        "- **Dragon eggs records 48/49:** identical text/handler 0 (no-op on use); room-0x2E `$B43F` scans inventory slots for either record.",
        "- **Cymbals record 58:** ROM places it in room 0x2D; handler 24 effect requires room 0x06 + record 39. Conflict preserved as UNRESOLVED.", ""]
    (OUT / "reports/ITEM_USE_HANDLERS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Room reconstruction report
    lines = ["# Phase 13 static-first — room reconstruction summary", "",
             "| Room | Tiles (px) | Solid tiles | Descriptors | CHR SHA-256 | Collision SHA-256 |", "|---|---|---|---|---|---|"]
    for key, doc in sorted(rooms_docs.items()):
        lines.append(f"| {key} | {doc['dimensions']['width_tiles']}x{doc['dimensions']['height_tiles']} ({doc['dimensions']['width_pixels']}x{doc['dimensions']['height_pixels']}) | {doc['tilemap']['solid_tiles']} | {len(doc['descriptors']['used_indices'])} | {doc['chr']['chr_ram_sha256'][:16]}… | {doc['tilemap']['collision_sha256'][:16]}… |")
    lines += ["", "Renders: `renders/room_<id>_{full,collision,t02,t13,inspection}.png`; manifest `renders/render_manifest.json`.", ""]
    (OUT / "reports/ROOM_RECONSTRUCTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    m = build()
    print(f"phase13 static artifacts built: {m['file_count']} files in {OUT}")
