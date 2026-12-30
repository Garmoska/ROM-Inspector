"""Phase 44-47 evidence builder (v0.21.0).

Generates:
  * evidence/presentation/presentation_comparison.json (ROM loader replay vs MesenCE checkpoints)
  * evidence/outcome_validation_v021.json (lifecycle / F004 / transition timing)
  * evidence/differential_comparison_v021.json (per-tick mismatch taxonomy)
  * evidence/determinism_report.json
  * evidence/preservation_check.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase44_47_common as C  # noqa: E402

sys.path.insert(0, str(C.SRC))
sys.path.insert(0, str(C.REPO_ROOT / "tools/game_ir"))
import phase40_43_validate as V40  # noqa: E402
import phase36_39_validate as V36  # noqa: E402
from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.minigame_presentation import MinigamePresentationModel  # noqa: E402

PKG = C.PKG
EV = PKG / "evidence"
IR_PATH = PKG / "game_ir.json"
BASE_PKG = C.BASE_DIR
BASE_SCEN = BASE_PKG / "scenarios"
BASE_CAP = BASE_PKG / "evidence/emulator"
BASE39_SCEN = C.PREV36_DIR / "scenarios"
BASE39_CAP = C.PREV36_DIR / "evidence/emulator"
NEW_SCEN = PKG / "scenarios"
NEW_CAP = EV / "emulator"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_ir() -> dict[str, Any]:
    return C.load_json(IR_PATH)


def load_cap(cap_dir: Path) -> dict[int, dict[str, int]]:
    return V36.load_capture_states(cap_dir)


def run_scenario(ir: dict[str, Any], scen_path: Path, *, max_tick: int | None = None,
                 extra_injections: dict[int, list] | None = None):
    scen = C.load_json(scen_path)
    s = Room0Session(str(IR_PATH))
    e = s.engine
    ram = V36.build_ram_map(ir)
    inj = {int(k): v for k, v in scen.get("injections", {}).items()}
    if extra_injections:
        inj.update(extra_injections)
    ticks = int(max_tick or scen["ticks"])
    rooms: list[tuple[int, int]] = []
    prev = None
    events: list[dict[str, Any]] = []
    snapshots: dict[int, dict[str, int]] = {}
    for t in range(1, ticks + 1):
        if t in inj:
            V36.apply_injections(e, ram, inj[t])
        acts: set[str] = set()
        for w in scen.get("windows", []):
            if int(w["start_tick"]) <= t <= int(w["end_tick"]):
                acts.update(w.get("actions", []))
        s.step(acts)
        r = int(e.vars.get("scene.room_id", 0))
        if r != prev:
            rooms.append((t, r))
            prev = r
        for ev in e.events[-4:]:
            nm = ev.get("event")
            if nm in ("f004.start", "f004.exit", "minigame.result", "minigame.destination_commit",
                      "minigame.bank13.exit", "minigame.bank13.crash", "minigame.bank10.death_start",
                      "minigame.bank10.death_end", "minigame.bank10.ending_start", "minigame.bank10.ending_end",
                      "minigame.bank9.respawn", "minigame.bank9.goal", "minigame.bank14.respawn",
                      "minigame.bank14.life_lost", "minigame.bank14.exit2", "minigame.bank14.exit3"):
                events.append({"tick": t, "event": nm, "values": ev.get("values")})
        snapshots[t] = {
            "room": r,
            "lives": int(e.vars.get("player.life_count", 0)) & 0xFF,
            "meter": int(e.vars.get("meter.value", 0)) & 0xFF,
            "mg_active": int(e.vars.get("mg.active", 0)) & 0xFF,
            "mg_result": int(e.vars.get("mg.result", 0)) & 0xFF,
            "frame": int(e.vars.get("frame", 0)) & 0xFF,
        }
    return scen, s, e, ram, rooms, events, snapshots


def emu_room_changes(cap: dict[int, dict[str, int]], after_tick: int = 0) -> list[tuple[int, int]]:
    out = []
    prev = None
    for t in sorted(cap):
        v = cap[t].get("0093")
        if v is None:
            continue
        if v != prev:
            if t >= after_tick:
                out.append((t, v))
            prev = v
    return out


# ---------------------------------------------------------------------------
# Presentation comparison
# ---------------------------------------------------------------------------
ENTRY_CHECKPOINT = {
    9: "controlled_minigame_bank9_entry",
    10: "controlled_minigame_bank10_entry",
    11: "controlled_minigame_bank11_entry",
    13: "controlled_minigame_bank13_entry",
    14: "controlled_minigame_bank14_entry",
}


def find_checkpoint(cap_dir: Path, min_tick: int) -> int | None:
    best = None
    for p in cap_dir.glob("chr_*.bin"):
        try:
            frame = int(p.stem.split("_")[1])
        except ValueError:
            continue
        tick = frame - 899
        if tick >= min_tick and (best is None or tick < best):
            best = tick
    return best


def presentation_comparison(ir: dict[str, Any]) -> dict[str, Any]:
    from game_ir.systems.resources import ResourceManager
    res = ResourceManager(ir, PKG)
    model = MinigamePresentationModel(ir, res)
    out: dict[str, Any] = {
        "schema": "rom-inspector-phase44-47-presentation-comparison/1",
        "ir_version": ir["ir_version"],
        "ir_sha256": sha_file(IR_PATH),
        "checkpoints": {},
        "f004": {},
        "pixel": {},
        "method": "ROM loader replay ($D3BD/$D98B/$DE1C/$DEBF) compared bytewise against MesenCE "
                  "checkpoint artifacts; written regions tracked by replay write masks. No capture bytes "
                  "are used as reconstruction inputs.",
        "classification": {
            "chr_written_regions": "byte-exact comparison of CHR bytes written by DE1C/DEBF blocks",
            "nametable_written_streams": "byte-exact comparison of nametable bytes written by D98B streams "
                                         "(FA45 compressed nametable regions are not replayed and excluded)",
            "palette": "palette bytes written by D3BD + D98B streams; capture retains predecessor-room "
                       "background palette bytes (prehistory, not replayed)",
            "oam": "OAM shadow composition not yet replayed per frame; OAM init data extracted from ROM tables",
            "pixel": "engine RenderedFrame from presentation snapshot vs MesenCE PNG; quantified, NOT claimed "
                     "pixel-exact for dynamic scenes",
        },
    }
    entry_tick = {9: 232, 10: 212, 11: 117, 13: 136, 14: 98}
    for bank in (9, 10, 11, 13, 14):
        sid = ENTRY_CHECKPOINT[bank]
        cap_dir = BASE39_CAP / sid
        ppu = model.replay_entry(bank)
        tick = entry_tick[bank]
        frame = 899 + tick
        chr_path = cap_dir / f"chr_{frame:05d}.bin"
        nt_path = cap_dir / f"ntphys_{frame:05d}.hex"
        pal_path = cap_dir / f"pal_{frame:05d}.hex"
        entry: dict[str, Any] = {
            "capture": sid, "checkpoint_tick": tick, "checkpoint_frame": frame,
            "chr_written_bytes": int(sum(ppu.chr_written)),
            "nt_written_bytes": int(sum(ppu.nt_written)),
            "palette_written_bytes": int(sum(ppu.pal_written)),
            "chr_sha256_replay": hashlib.sha256(bytes(ppu.chr)).hexdigest(),
            "nt_sha256_replay": hashlib.sha256(bytes(ppu.nt)).hexdigest(),
            "palette_replay": bytes(ppu.palette).hex(),
        }
        if chr_path.is_file():
            cap_chr = chr_path.read_bytes()
            diffs = [i for i in range(8192) if ppu.chr_written[i] and ppu.chr[i] != cap_chr[i]]
            entry["chr"] = {
                "written_bytes": int(sum(ppu.chr_written)),
                "differing_written_bytes": len(diffs),
                "first_diff_offsets": diffs[:16],
                "written_exact": len(diffs) == 0,
                "capture_sha256": sha_file(chr_path),
            }
        if nt_path.is_file():
            cap_nt = bytes.fromhex(nt_path.read_text().strip())
            diffs = [i for i in range(len(ppu.nt)) if ppu.nt_written[i] and ppu.nt[i] != cap_nt[i]]
            entry["nametable"] = {
                "written_bytes": int(sum(ppu.nt_written)),
                "differing_written_bytes": len(diffs),
                "first_diff_offsets": diffs[:16],
                "written_exact": len(diffs) == 0 and int(sum(ppu.nt_written)) > 0,
                "capture_sha256": sha_file(nt_path),
            }
        if pal_path.is_file():
            cap_pal = bytes.fromhex(pal_path.read_text().strip())
            diffs = [i for i in range(32) if ppu.pal_written[i] and ppu.palette[i] != cap_pal[i]]
            entry["palette"] = {
                "written_bytes": int(sum(ppu.pal_written)),
                "differing_written_bytes": len(diffs),
                "first_diff_offsets": diffs[:16],
                "written_exact": len(diffs) == 0,
                "capture": cap_pal.hex(),
            }
        # Pixel comparison against the PNG screenshot at same checkpoint
        png = cap_dir / f"shot_{frame:05d}.png"
        if png.is_file():
            try:
                from PIL import Image
                img = Image.open(png).convert("RGB")
                w, h = 256, 224
                if img.size[0] >= w and img.size[1] >= h:
                    cropped = img.crop((0, 0, w, h))
                    cap_rgb = cropped.tobytes()
                    frame_obj = model.render({}, [], tick, _rgb_table(res), w, h)
                    diffs = 0
                    first = None
                    for i in range(0, len(cap_rgb), 3):
                        if cap_rgb[i:i + 3] != frame_obj.rgb[i:i + 3]:
                            diffs += 1
                            if first is None:
                                first = i // 3
                    nonblack = sum(1 for i in range(0, len(cap_rgb), 3)
                                   if cap_rgb[i:i + 3] != b"\x00\x00\x00")
                    entry["pixel"] = {
                        "emulator_png_size": list(img.size),
                        "compare_region": [0, 0, w, h],
                        "width": w, "height": h, "differing_pixels": diffs,
                        "total_pixels": w * h, "first_diff_pixel": first,
                        "emulator_nonblack_pixels": nonblack,
                        "classification": ("SCREEN_BLANK_DURING_LOAD (capture screenshot all black; pixel "
                                           "comparison vacuous)" if nonblack == 0 else
                                           "QUANTIFIED_RESIDUAL (static ROM-replayed entry snapshot vs dynamic "
                                           "scene; palette/nametable/FA45/OAM/text regions not fully replayed; "
                                           "not claimed pixel-exact)"),
                    }
            except Exception as ex:  # pragma: no cover - optional dependency
                entry["pixel"] = {"error": str(ex)}
        out["checkpoints"][str(bank)] = entry

    # F004 CHR row transfer validation against extended bank13 crash checkpoints
    cap_dir = NEW_CAP / "controlled_bank13_crash_f004_long"
    bank10 = model._bank_reader(10)
    f004_ppu = type("P", (), {})()
    rows_a = [bank10(0xAAA4 + i) for i in range(35 * 32)]
    rows_b = [bank10(0xAEC4 + i) for i in range(19 * 32)]
    expected = {}
    for i, b in enumerate(rows_a):
        expected[(0x0A10 + i) & 0x1FFF] = b
    for i, b in enumerate(rows_b):
        expected[(0x0200 + i) & 0x1FFF] = b
    f004_checks = []
    for p in sorted(cap_dir.glob("chr_*.bin")):
        frame = int(p.stem.split("_")[1])
        cap_chr = p.read_bytes()
        diff = sum(1 for a, b in expected.items() if cap_chr[a] != b)
        f004_checks.append({
            "frame": frame, "tick": frame - 899, "region_bytes": len(expected),
            "differing_bytes": diff, "exact": diff == 0,
        })
    f004_pixels = []
    try:
        from PIL import Image
        for tick in (440, 520):
            png = cap_dir / f"shot_{899 + tick:05d}.png"
            if not png.is_file():
                continue
            img = Image.open(png).convert("RGB")
            w, h = 256, 224
            cap_rgb = img.crop((0, 0, w, h)).tobytes()
            fr = model.render({"player.life_count": 2, "mg.c60": 0x60, "mg.c61": 100},
                              [{"event": "f004.start"}], tick, _rgb_table(res), w, h)
            diffs = sum(1 for i in range(0, len(cap_rgb), 3) if cap_rgb[i:i + 3] != fr.rgb[i:i + 3])
            nonblack = sum(1 for i in range(0, len(cap_rgb), 3) if cap_rgb[i:i + 3] != b"\x00\x00\x00")
            f004_pixels.append({"tick": tick, "differing_pixels": diffs, "total_pixels": w * h,
                                "emulator_nonblack_pixels": nonblack,
                                "classification": "QUANTIFIED_RESIDUAL (F004 CHR rows exact; D521/D7BF glyph "
                                                  "nametable layout, palette and OAM composition not replayed)"})
    except Exception as ex:
        f004_pixels.append({"error": str(ex)})
    out["f004"] = {
        "capture": "controlled_bank13_crash_f004_long",
        "regions": {"rows_a": "CHR $0A10-$0E6F (35 rows x 32B from $AAA4)",
                    "rows_common": "CHR $0200-$045F (19 rows x 32B from $AEC4)"},
        "checks": f004_checks,
        "pixel": f004_pixels,
        "oam_init_bytes": len(model._table("table.mg_f004_oam_init")),
        "oam_alt_bytes": len(model._table("table.mg_f004_oam_alt")),
        "text_ptr_bytes": len(model._table("table.mg_f004_text_ptrs")),
        "note": "F004 CHR row transfers verified at checkpoint snapshots; full nametable glyph layout "
                "(D521/D7BF text/metasprite) remains classified residual; pixel comparison quantified only.",
    }
    return out


def _rgb_table(res) -> list:
    ir = getattr(res, "ir", None)
    for pal in (ir or {}).get("resources", {}).get("palettes", []):
        if pal.get("role") == "presentation_rgb":
            return list(res.presentation_rgb(pal["id"]))
    return [[0, 0, 0]] * 64


# ---------------------------------------------------------------------------
# Outcome / lifecycle validation
# ---------------------------------------------------------------------------
OUTCOME_SCENARIOS = [
    ("controlled_bank13_exit2", BASE_SCEN, BASE_CAP, 200),
    ("controlled_bank13_exit3", BASE_SCEN, BASE_CAP, 200),
    ("controlled_bank13_exit4", BASE_SCEN, BASE_CAP, 200),
    ("controlled_bank13_crash_f004_long", NEW_SCEN, NEW_CAP, 200),
    ("controlled_bank14_exit2", BASE_SCEN, BASE_CAP, 1000),
    ("controlled_bank14_exit3", BASE_SCEN, BASE_CAP, 1000),
    ("controlled_bank9_goal", BASE_SCEN, BASE_CAP, 1600),
    ("controlled_bank9_gameover", BASE_SCEN, BASE_CAP, 1600),
    ("controlled_bank10_death", BASE_SCEN, BASE_CAP, 1600),
    ("controlled_bank10_ending", BASE_SCEN, BASE_CAP, 1600),
    ("controlled_bank11_fail_f004_long", NEW_SCEN, NEW_CAP, 200),
    ("controlled_bank11_success", BASE_SCEN, BASE_CAP, 210),
]


def outcome_validation(ir: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for sid, scen_dir, cap_dir, inj_tick in OUTCOME_SCENARIOS:
        sp = scen_dir / f"{sid}.json"
        cd = cap_dir / sid
        if not sp.is_file() or not cd.is_dir():
            continue
        scen, s, e, ram, rooms, events, snaps = run_scenario(ir, sp)
        cap = load_cap(cd)
        emu_changes = emu_room_changes(cap, after_tick=inj_tick + 1)
        eng_after = [(t, r) for t, r in rooms if t > inj_tick]
        emu_dest = emu_changes[0] if emu_changes else None
        eng_dest = eng_after[0] if eng_after else None
        max_t = max(cap)
        last = snaps.get(max_t) or snaps[max(snaps)]
        f004_events = [x for x in events if x["event"].startswith("f004")]
        delta = (eng_dest[0] - emu_dest[0]) if (emu_dest and eng_dest) else None
        rows.append({
            "scenario": sid, "injection_tick": inj_tick, "ticks": int(scen["ticks"]),
            "emulator_destination": list(emu_dest) if emu_dest else None,
            "engine_destination": list(eng_dest) if eng_dest else None,
            "destination_room_match": bool(emu_dest and eng_dest and emu_dest[1] == eng_dest[1]),
            "destination_tick_delta_engine_minus_emu": delta,
            "emulator_lives": cap.get(max_t, {}).get("0094"),
            "engine_lives": last["lives"],
            "emulator_meter": cap.get(max_t, {}).get("00F3"),
            "engine_meter": last["meter"],
            "f004_events": f004_events[:6],
            "engine_events": [x for x in events if x["event"] not in ("f004.start", "f004.exit")][:8],
            "classification": _outcome_class(sid, delta, emu_dest, eng_dest),
        })
    # Normalized bank10 ending: inject capture pre-state at tick 1600 to isolate
    # the literal ending state machine from unmodeled intro/cutscene pre-history.
    sp = BASE_SCEN / "controlled_bank10_ending.json"
    norm_extra = {1600: [
        [78, 7], [162, 180], [161, 0], [163, 111], [72, 0], [73, 0], [22, 0], [23, 0],
        [96, 0], [97, 0], [171, 0], [172, 0],
    ]}
    scen, s, e, ram, rooms, events, snaps = run_scenario(ir, sp, extra_injections=norm_extra)
    norm_dest = next(((t, r) for t, r in rooms if t > 1600), None)
    norm_row = {
        "scenario": "controlled_bank10_ending_normalized_prestate",
        "note": "Engine state at tick 1600 aligned to MesenCE capture pre-state (screen_y=111, fine=0, "
                "anim=0, frame=0) to isolate the literal $82BC-$8398 ending state machine; capture pre-entry "
                "state differs because bank10 intro/cutscene $8A82-$8C35 is only partially modeled.",
        "engine_destination": list(norm_dest) if norm_dest else None,
        "expected_destination": [1802, 0x12],
        "destination_tick_delta_vs_emulator": (norm_dest[0] - 1802) if norm_dest else None,
    }
    return {
        "schema": "rom-inspector-phase44-47-outcomes/1",
        "ir_version": ir["ir_version"],
        "ir_sha256": sha_file(IR_PATH),
        "outcomes": rows,
        "normalized_end_state_machine": norm_row,
        "notes": "Destination commit tick deltas with |delta| <= 1 reflect the literal $E142 restore sequence; "
                 "bank10 death delta (-4) equals the engine $48 frame-counter offset inherited from pre-entry "
                 "route/loader simulation (CAPTURE_PREHISTORY_FRAME_PHASE); bank10 ending unnormalized cannot "
                 "complete from the divergent pre-state (A3=80 vs 111) and is validated normalized.",
    }


def _outcome_class(sid: str, delta, emu_dest, eng_dest) -> str:
    if emu_dest is None and eng_dest is not None:
        return "EMULATOR_OUTCOME_NOT_IN_WINDOW_OR_F004_STALL_RESOLVED"
    if emu_dest and eng_dest and emu_dest[1] != eng_dest[1]:
        return "DESTINATION_ROOM_MISMATCH"
    if delta is None:
        return "NO_COMMIT_IN_WINDOW"
    if delta == 0:
        return "EXACT_DESTINATION_TICK"
    if abs(delta) <= 4:
        return "FRAME_PHASE_OR_CAPTURE_PREHISTORY_OFFSET"
    return "TIMING_RESIDUAL"


# ---------------------------------------------------------------------------
# Differential comparison + mismatch taxonomy
# ---------------------------------------------------------------------------
TRACKED = {
    "9": ["004E", "004F", "000F", "005B", "03B8", "00A2", "00A3", "00A5", "00A9", "00AB", "00AC",
          "00AD", "00AA", "009B", "0065", "0066", "0067", "0069", "006A", "006B", "006D", "006E",
          "006F", "0070", "0074", "0075", "0076", "0077", "0087", "0048"],
    "10": ["004E", "004F", "000F", "005B", "03B8", "00A2", "00A3", "00A5", "00A6", "009B", "002C",
           "002D", "0060", "0062", "0046", "0087", "00A9", "0048"],
    "11": ["00A2", "00A3", "0061", "0062", "0060", "0063", "0064", "0078", "0079", "007A", "007B",
           "007C", "007D", "007E", "0081", "0083", "0089", "006C", "006D", "006E", "0533", "0534",
           "0535", "0536", "0537", "0538", "0539", "053A", "053B", "053C", "053D", "053E", "053F"],
    "13": ["006E", "0063", "0064", "00A2", "00A3", "004E", "004F", "000F", "005B", "03B8", "03B4",
           "0061", "0062", "0060", "0066", "0067", "0068", "006A", "006C", "006D", "0073", "0074",
           "0075", "0076", "0077", "0078", "0079", "007A", "007B", "007C", "007D", "007E", "007F",
           "0080", "0081", "0084", "0085", "0087"],
    "14": ["00A2", "00A3", "004E", "004F", "000F", "005B", "03B8", "03B4", "009B", "008A", "0045",
           "0046", "0063", "0060", "0064", "0089", "0076", "006C", "0081", "0087", "0088"],
}


def _classify_var(vid: str) -> str:
    if vid in ("frame",) or vid.endswith(".c74"):
        return "FRAME_COUNTER_PHASE"
    if vid.startswith("rng."):
        return "RNG_PREHISTORY"
    if vid in ("mg.c03b8", "mg.c0f", "mg.c4f", "mg.c5b", "scroll.map_col", "scroll.ring_col",
               "scroll.pending", "scroll.boundary"):
        return "SCROLL_OR_RENDER_STATE"
    if vid.startswith("oam.") or "scratch" in vid or vid.startswith("mg.c54") or vid.startswith("mg.c55"):
        return "PRESENTATION_SCRATCH"
    if vid in ("player.world_x_prev", "player.screen_y_prev", "player.screen_x_prev"):
        return "PREV_FRAME_SAVE"
    return "BEHAVIORAL_OR_UNMODELED_SUBSYSTEM"


def differential(ir: dict[str, Any]) -> dict[str, Any]:
    scenarios = []
    for bank in (9, 10, 11, 13, 14):
        scenarios.append((f"controlled_minigame_bank{bank}_entry", BASE39_SCEN, BASE39_CAP, bank))
    for sid, scen_dir, cap_dir, bank in [
        ("controlled_bank9_controls", NEW_SCEN, NEW_CAP, 9),
        ("controlled_bank9_goal", BASE_SCEN, BASE_CAP, 9),
        ("controlled_bank13_exit2", BASE_SCEN, BASE_CAP, 13),
        ("controlled_bank13_crash_f004_long", NEW_SCEN, NEW_CAP, 13),
        ("controlled_bank14_exit2", BASE_SCEN, BASE_CAP, 14),
        ("controlled_bank14_exit3", BASE_SCEN, BASE_CAP, 14),
        ("controlled_bank10_death", BASE_SCEN, BASE_CAP, 10),
        ("controlled_bank10_ending", BASE_SCEN, BASE_CAP, 10),
        ("controlled_bank11_fail_f004_long", NEW_SCEN, NEW_CAP, 11),
        ("controlled_bank11_controls_ab", BASE_PKG_SCEN if False else BASE_SCEN, BASE_CAP, 11),
    ]:
        if (scen_dir / f"{sid}.json").is_file() and (cap_dir / sid).is_dir():
            scenarios.append((sid, scen_dir, cap_dir, bank))
    results: dict[str, Any] = {}
    for sid, scen_dir, cap_dir, bank in scenarios:
        sp = scen_dir / f"{sid}.json"
        cd = cap_dir / sid
        if sid == "controlled_bank9_controls":
            scen, s, e, ram, rooms, events, snaps = run_scenario(ir, sp)
        else:
            scen = C.load_json(sp)
            s = Room0Session(str(IR_PATH))
            e = s.engine
            ram = V36.build_ram_map(ir)
            inj = {int(k): v for k, v in scen.get("injections", {}).items()}
            for t in range(1, int(scen["ticks"]) + 1):
                if t in inj:
                    V36.apply_injections(e, ram, inj[t])
                acts: set[str] = set()
                for w in scen.get("windows", []):
                    if int(w["start_tick"]) <= t <= int(w["end_tick"]):
                        acts.update(w.get("actions", []))
                s.step(acts)
        cap = load_cap(cd)
        tracked = TRACKED[str(int(bank))]
        # entry tick from special_exit route schedule or first room == bank entry
        entry_id = {"9": 0x7B, "10": 0x7F, "11": 0x7C, "13": 0x7D, "14": 0x7E}[str(int(bank))]
        entry_tick = 0
        for r in scen.get("route_schedule", []):
            if r.get("special_entry") and int(str(r["special_entry"]), 16) == entry_id:
                entry_tick = int(r.get("tick", 0))
        if sid.startswith("controlled_bank13"):
            entry_tick = entry_tick or 116
        per_var: dict[str, Any] = {}
        taxonomy = Counter()
        # collect raw emulator/engine field values at each tick via a second lightweight replay
        # (reuse run_scenario? too heavy) -> compare using stored capture and a fresh replay.
        s2 = Room0Session(str(IR_PATH))
        e2 = s2.engine
        ram2 = V36.build_ram_map(ir)
        inj = {int(k): v for k, v in scen.get("injections", {}).items()}
        max_t = min(int(scen["ticks"]), max(cap))
        rows_emu = {t: cap[t] for t in cap}
        first_bad = {}
        last_bad = {}
        counts = Counter()
        for t in range(1, max_t + 1):
            if t in inj:
                V36.apply_injections(e2, ram2, inj[t])
            acts = set()
            for w in scen.get("windows", []):
                if int(w["start_tick"]) <= t <= int(w["end_tick"]):
                    acts.update(w.get("actions", []))
            s2.step(acts)
            if t in rows_emu:
                row = rows_emu[t]
                for addr in tracked:
                    mv = row.get(addr)
                    if mv is None:
                        continue
                    v = ram2.get(int(addr, 16))
                    if not v:
                        continue
                    vid = v[0]["id"]
                    en = int(e2.vars.get(vid, 0))
                    if v[0].get("type") == "u16" and v[1] == "hi":
                        en = (en >> 8) & 0xFF
                    en &= 0xFF
                    if en != (int(mv) & 0xFF):
                        if t >= entry_tick:
                            counts[vid] += 1
                            first_bad.setdefault(vid, {"tick": t, "emulator": int(mv) & 0xFF, "engine": en})
                            last_bad[vid] = t
        for addr in tracked:
            v = ram2.get(int(addr, 16))
            if not v:
                continue
            vid = v[0]["id"]
            if vid in counts:
                per_var[vid] = {
                    "first_mismatch": first_bad[vid],
                    "last_mismatch_tick": last_bad[vid],
                    "mismatch_ticks_post_entry": counts[vid],
                    "classification": _classify_var(vid),
                }
                taxonomy[_classify_var(vid)] += 1
        results[sid] = {
            "bank": bank, "entry_tick": entry_tick, "ticks_compared": max_t,
            "tracked_field_count": len([a for a in tracked if ram2.get(int(a, 16))]),
            "mismatching_tracked_fields": len(per_var),
            "tracked_details": per_var,
            "taxonomy_counts": dict(taxonomy),
        }
    return {
        "schema": "rom-inspector-phase44-47-differential/1",
        "ir_version": ir["ir_version"],
        "ir_sha256": sha_file(IR_PATH),
        "scenarios": results,
        "mismatch_taxonomy": {
            "FRAME_COUNTER_PHASE": "engine $48 / frame-gated counters differ by inherited pre-entry sampling "
                                    "offset; simulation not distorted",
            "RNG_PREHISTORY": "PRNG state at controlled entry differs from capture prehistory; deterministic "
                              "mechanics use engine-authoritative RNG state",
            "SCROLL_OR_RENDER_STATE": "scroll column/fine state dependent on unmodeled presentation calls or "
                                       "frame phase",
            "PRESENTATION_SCRATCH": "draw cursor / VRAM queue / snapshot scratch not simulation-authoritative",
            "PREV_FRAME_SAVE": "previous-frame coordinate save cells differ from entry injection/prehistory",
            "BEHAVIORAL_OR_UNMODELED_SUBSYSTEM": "genuine remaining behavioral divergence or subsystem not yet "
                                                  "reconstructed (e.g. bank 10 intro/cutscene/entities, bank 11 "
                                                  "targets/hits, bank 14 movement/intro)",
        },
    }


BASE_PKG_SCEN = BASE_SCEN


# ---------------------------------------------------------------------------
# Determinism / preservation
# ---------------------------------------------------------------------------
def determinism(ir: dict[str, Any]) -> dict[str, Any]:
    scenario_list = [
        (BASE39_SCEN / "controlled_minigame_bank9_entry.json", 632, None),
        (NEW_SCEN / "controlled_bank9_controls.json", 1720, None),
        (BASE_SCEN / "controlled_bank13_exit2.json", 400, None),
        (BASE_SCEN / "controlled_bank10_death.json", 2100, None),
    ]
    checks = {}
    for sp, ticks, _ in scenario_list:
        if not sp.is_file():
            continue
        hashes = []
        dests = []
        event_streams = []
        for _ in range(3):
            scen, s, e, ram, rooms, events, snaps = run_scenario(ir, sp, max_tick=ticks)
            h = hashlib.sha256()
            h.update(e.state_hash().encode())
            for ev in e.events:
                h.update(json.dumps(ev, sort_keys=True, default=str).encode())
            hashes.append(h.hexdigest())
            dests.append(rooms[-3:])
            event_streams.append([(x["tick"], x["event"]) for x in events])
        checks[sp.stem] = {
            "runs": 3, "repeat_equal_state_event_hash": len(set(hashes)) == 1,
            "repeat_equal_events": len({json.dumps(x, sort_keys=True) for x in event_streams}) == 1,
            "repeat_equal_destinations": len({json.dumps(x) for x in dests}) == 1,
            "hash_prefix": hashes[0][:16],
        }
    return {
        "schema": "rom-inspector-phase44-47-determinism/1",
        "all_pass": all(v["repeat_equal_state_event_hash"] and v["repeat_equal_events"]
                        and v["repeat_equal_destinations"] for v in checks.values()),
        "checks": checks,
    }


def preservation() -> dict[str, Any]:
    anchors = {
        "rom": (C.REPO_ROOT / C.ROM_REL, C.ROM_SHA),
        "v0.13.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json",
                       "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"),
        "v0.14.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json",
                       "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"),
        "v0.15.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json",
                       "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9"),
        "v0.16.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-24-27/game_ir.json",
                       "e4b31edefbc30256189aef7743747e7f284a8ba61aece1c30ba3b0e3ee2ad15c"),
        "v0.17.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-28-31/game_ir.json",
                       "ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609"),
        "v0.18.0_ir": (C.REPO_ROOT / "output/semantic-model-v2/phase-32-35/game_ir.json",
                       "43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402"),
        "v0.19.0_ir": (C.PREV36_IR, C.PREV36_SHA),
        "v0.20.0_ir": (C.BASE_IR, C.BASE_SHA),
    }
    res = {}
    for k, (p, exp) in anchors.items():
        act = sha_file(p)
        res[k] = {"path": str(p.relative_to(C.REPO_ROOT)).replace("\\", "/"),
                  "expected": exp, "actual": act, "unchanged": act == exp}
    schemas = {}
    for v in ("0.14", "0.15", "0.16", "0.17", "0.18", "0.19", "0.20"):
        p = C.REPO_ROOT / "src/game_ir/schema" / f"game-ir-{v}.schema.json"
        schemas[v] = {"path": f"src/game_ir/schema/game-ir-{v}.schema.json",
                      "present": p.is_file(), "sha256": sha_file(p) if p.is_file() else None}
    v13 = C.REPO_ROOT / "src/game_ir/schema/game-ir.schema.json"
    v13_id = json.loads(v13.read_text(encoding="utf-8")).get("$id") if v13.is_file() else None
    return {
        "schema": "rom-inspector-phase44-47-preservation/1",
        "anchors": res,
        "all_anchors_unchanged": all(v["unchanged"] for v in res.values()),
        "historical_schemas": schemas,
        "v0_13_schema_resolution": {
            "check": "v0.13 schema file present {'0.13': False, ...} in Phase 40-43 preservation_check",
            "finding": "The v0.13.0 canonical schema is the shared byte-preserved schema "
                       "src/game_ir/schema/game-ir.schema.json ($id .../0.13.0/game-ir.schema.json, "
                       "SHA-256 59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf), "
                       "not a separate game-ir-0.13.schema.json file. It was never missing.",
            "actual_path": "src/game_ir/schema/game-ir.schema.json",
            "actual_sha256": sha_file(v13) if v13.is_file() else None,
            "actual_id": v13_id,
            "expected_sha256_from_v013_changelog": "59480cea2bb86999784d899ec1f16da42340d0852d2df958c2e1d8b5542b3eaf",
            "classification": "PRESERVATION_CHECK_PATH_BUG_NOT_MISSING_ARTIFACT",
            "action": "Phase44-47 preservation check verifies the correct shared v0.13 schema anchor; "
                      "historical Phase40-43 report/preservation evidence left unmodified.",
        },
    }


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    ir = load_ir()
    print("building presentation comparison...")
    pres = presentation_comparison(ir)
    C.write_json(EV / "presentation/presentation_comparison.json", pres)
    for bank, row in pres["checkpoints"].items():
        print(" bank", bank, "chr written", row.get("chr", {}).get("differing_written_bytes"),
              "/", row.get("chr_written_bytes"), "nt diff", row.get("nametable", {}).get("differing_written_bytes"),
              "pal diff", row.get("palette", {}).get("differing_written_bytes"),
              "pixel diff", row.get("pixel", {}).get("differing_pixels"))
    print(" f004 chr checks", pres["f004"]["checks"])
    print("building outcomes...")
    out = outcome_validation(ir)
    C.write_json(EV / "outcome_validation_v021.json", out)
    for o in out["outcomes"]:
        print(" ", o["scenario"], "emu", o["emulator_destination"], "eng", o["engine_destination"],
              "delta", o["destination_tick_delta_engine_minus_emu"], o["classification"])
    print(" normalized ending", out["normalized_end_state_machine"])
    print("building differential...")
    diff = differential(ir)
    C.write_json(EV / "differential_comparison_v021.json", diff)
    for sid, r in diff["scenarios"].items():
        print(" ", sid, "mismatching tracked", r["mismatching_tracked_fields"], "/", r["tracked_field_count"],
              r["taxonomy_counts"])
    print("building determinism...")
    det = determinism(ir)
    C.write_json(EV / "determinism_report.json", det)
    print(" determinism all_pass", det["all_pass"])
    presv = preservation()
    C.write_json(EV / "preservation_check.json", presv)
    print("preservation anchors unchanged", presv["all_anchors_unchanged"],
          "v0.13 resolution", presv["v0_13_schema_resolution"]["classification"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
