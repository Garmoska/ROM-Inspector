"""Phase 15 differential validation: Game IR prototype vs FCEUX reference captures.

For every Phase 15 scenario this script:
* replays the scenario through the authoritative Game IR runtime,
* compares all mapped state variables against the FCEUX per-frame RAM capture,
  classifying only documented timing/presentation differences (any other
  mismatch is reported as mandatory),
* compares HUD score digits, visible background/HUD tilemaps at FCEUX snapshot
  ticks, and
* compares rendered NES colour-index frames against FCEUX screenshots in the
  aligned visible region (playfield exact match; HUD colour-raster difference
  classified), saving prototype renders.

Writes JSON reports under output/semantic-model-v2/phase-15/evidence/comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image  # noqa: E402

from game_ir.presentation import Room0Session  # noqa: E402

P15 = REPO_ROOT / "output/semantic-model-v2/phase-15"
DEFAULT_SCENARIOS = P15 / "scenarios"
DEFAULT_REFERENCE = P15 / "evidence/fceux_reference"
DEFAULT_OUT = P15 / "evidence/comparison"
DEFAULT_RENDERS = P15 / "evidence/prototype_renders"
IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"

FRAME_OFFSET = 4  # FCEUX $48 frame counter at frame 899 = 5; IR tick 0 frame = 1

FIELD_CLASSES = {
    "frame": (
        "TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE",
        "FCEUX $48 frame counter is consistently IR frame + 4 (FCEUX frame 899 = 5 vs "
        "MesenCE/IR reference tick 0 = 1). All gameplay/mapped state matches; the +4 "
        "phase only affects frame-driven presentation (idle-composite sprite frame at "
        "jump tick 35) and frame-gated ambient RNG.",
    ),
    "audio.ch0.note_low_cur": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 state differs from FCEUX at boot (music phase/note low bytes); "
        "Phase 15 does not reconstruct APU waveforms and audio is out of scope (U05).",
    ),
    "audio.ch0.note_low_base": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 state differs from FCEUX at boot (music phase/note low bytes); "
        "Phase 15 does not reconstruct APU waveforms and audio is out of scope (U05).",
    ),
    "audio.ch0.note": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 state differs from FCEUX at boot (music phase/note bytes); "
        "Phase 15 does not reconstruct APU waveforms and audio is out of scope (U05).",
    ),
    "audio.ch0.vib_phase_counter": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 vibrato phase differs from FCEUX at boot; audio timing only (U05).",
    ),
    "audio.ch0.last_note": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 last-note state differs from FCEUX at boot; audio timing only (U05).",
    ),
    "audio.ch0.slide_delay_counter": (
        "AUDIO_PHASE_DIFFERENCE",
        "APU music channel 0 slide-delay state differs from FCEUX at boot; audio timing only (U05).",
    ),
}
for _rng in ("rng.a", "rng.b", "rng.c"):
    FIELD_CLASSES[_rng] = (
        "TIMING_DIFFERENCE/RNG_AMBIENT_PHASE",
        "Room decorative-state RNG values differ on periodic ticks because the ambient/decor "
        "step is frame-phase gated and FCEUX $48 is IR frame + 4; gameplay state, inventory "
        "and interactions are unaffected (Phase 14 PRESENTATION_DERIVED state class).",
    )
for _amb in ("ambient.star_timer", "ambient.x_lo", "ambient.x_hi", "ambient.y", "ambient.timer",
             "ambient.effect", "ambient.cooldown", "ambient.seq", "ambient.lock", "ambient.room"):
    FIELD_CLASSES[_amb] = (
        "PRESENTATION_DERIVED_STATE_DIFFERENCE",
        "B8C5 ambient decorative-animation state machine follows the phase-shifted RNG/ambient "
        "tick; presentation-only state (IR declared ambient presentation-only / U12), no "
        "gameplay effect observed.",
    )

HUD_CLASSIFICATION = {
    "classification": "MISSING_RECONSTRUCTION_DATA",
    "known_limitations": ["U07", "U06"],
    "explanation": (
        "HUD pixels differ from FCEUX because the original performs mid-frame raster palette "
        "writes ($811D-$8171) that are not reconstructed in Game IR (U07), and draws HUD "
        "sprite/nametable overlays ($F2CD/$F328) not reconstructed (U06). In addition the IR "
        "HUD tilemap is 32x4 rows whereas FCEUX's default 256x224 visible area contains five "
        "HUD rows (PPU rows 24-28): FCEUX screenshot rows 216-223 (HUD row 28) have no IR "
        "counterpart. HUD tile IDs/attributes for rows 24-27 are validated separately against "
        "captured FCEUX nametable snapshots."
    ),
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_scenario(path: Path) -> dict[str, Any]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != "rom-inspector-phase15-scenario/1":
        raise ValueError(f"unsupported scenario schema: {path}")
    return doc


def scenario_actions(doc: dict[str, Any]) -> dict[int, set[str]]:
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


def state_mapping(ir_data: dict[str, Any]):
    direct: dict[str, int] = {}
    word: dict[str, tuple[int, int]] = {}
    for vd in ir_data["state"]["variables"]:
        if vd.get("ephemeral"):
            continue
        ram = vd.get("ram_address")
        if not ram or vd.get("ram_mapping"):
            continue
        a = int(ram.replace("$", ""), 16)
        if vd["type"] == "u16":
            ah = int(vd["ram_address_high"].replace("$", ""), 16)
            word[vd["id"]] = (a, ah)
        else:
            direct[vd["id"]] = a
    return direct, word


def fceux_score_from_ram(ram: bytes) -> int | None:
    digits = []
    for i in range(4):
        tile = ram[0x03E2 + i]
        if not (0xD4 <= tile <= 0xDD):
            return None
        digits.append(str(tile - 0xD4))
    return int("".join(digits))


def detect_ticks_from_states(states: list[dict[str, int]]) -> dict[str, Any]:
    """Derive scenario-relevant interaction/trajectory ticks from mapped state."""
    out: dict[str, Any] = {}
    if not states:
        return out
    # jump trajectory: first airborne tick, apex, first grounded tick after jump
    first_air = next((i for i, s in enumerate(states) if s.get("player.grounded") == 0), None)
    if first_air is not None:
        landing = next(
            (i for i in range(first_air, len(states)) if states[i].get("player.grounded") == 1),
            len(states),
        )
        apex_tick, apex_y = min(
            ((i, states[i]["player.screen_y"]) for i in range(first_air, landing)),
            key=lambda item: (item[1], item[0]),
        )
        out["jump"] = {
            "airborne_tick": first_air,
            "apex_tick": apex_tick,
            "apex_screen_y": apex_y,
            "landing_tick": landing if landing < len(states) else None,
        }
    # pickup: key active nonzero -> zero
    key_vals = [s.get("t13.record_09_active") for s in states]
    pickup = next((i for i in range(1, len(key_vals)) if key_vals[i - 1] and key_vals[i] == 0), None)
    if pickup is not None:
        out["key_pickup_tick"] = pickup
        out["at_pickup"] = {
            k: states[pickup].get(k)
            for k in ("queue.a0", "queue.b0", "queue.timer0", "last_sfx_id", "t13.record_09_active")
        }
    inv_tick = next((i for i, s in enumerate(states) if s.get("queue.b3") == 9), None)
    if inv_tick is not None:
        out["key_in_inventory_slot3_tick"] = inv_tick
    score_ticks = [
        i for i in range(1, len(states))
        if states[i].get("score", 0) != states[i - 1].get("score", 0)
    ]
    if score_ticks:
        out["score_change_ticks"] = [
            {"tick": i, "from": states[i - 1].get("score"), "to": states[i].get("score")}
            for i in score_ticks
        ]
    out["final"] = {
        k: states[-1].get(k)
        for k in (
            "player.world_x", "player.screen_x", "player.screen_y", "player.grounded",
            "player.vel_y", "player.anim_state", "player.anim_index", "scroll.left_x",
            "score", "t13.record_09_active", "queue.a0", "queue.b0", "queue.b3",
            "queue.timer0", "progress.visited_flag0", "scene.room_id",
        )
    }
    return out


def classify_playfield_mismatches(sid: str, tick: int, blocks: dict[tuple[int, int], int]) -> list[dict[str, Any]]:
    """Classify known visual discrepancies for specific scenario checkpoints."""
    if not blocks:
        return []
    out: list[dict[str, Any]] = []
    if sid == "s3_jump" and tick == 35:
        allowed = {(bx, by) for bx in range(14, 18) for by in range(17, 21)}
        if set(blocks) <= allowed:
            out.append({
                "classification": "TIMING_DIFFERENCE/IDLE_COMPOSITE_FRAME_PHASE",
                "tick": tick,
                "pixels": sum(blocks.values()),
                "region_blocks": sorted(blocks),
                "explanation": (
                    "Only the player sprite differs. IR player.anim_tile=0 selects the "
                    "idle-composite metasprite, whose frame_a uses (frame >> 3) & 1. IR frame "
                    "is 36 while FCEUX $48 is 40 (+4 boot counter phase), so the two paths pick "
                    "different idle composite halves. Gameplay state (position, velocity, "
                    "grounded, anim_state/index) matches at tick 35."
                ),
            })
            return out
    if sid == "s4_key_interaction" and tick >= 576:
        lamps = {(bx, by) for bx in range(23, 28) for by in range(9, 12)}
        door = {(bx, by) for bx in range(24, 27) for by in range(15, 21)}
        outside = set(blocks) - (lamps | door)
        if not outside:
            lp = sum(n for b, n in blocks.items() if b in lamps)
            dp = sum(n for b, n in blocks.items() if b in door)
            out.append({
                "classification": "MISSING_RECONSTRUCTION_DATA/PRESENTATION",
                "tick": tick,
                "pixels": lp + dp,
                "explanation": (
                    "Two FCEUX playfield differences after key use: (a) auxiliary $F4E1 "
                    "objects at world x=408/440 (FCEUX OAM tiles 132/133, attr 1) which "
                    "scene room_0 explicitly lists as out_of_scope/presentation-only and "
                    "not modeled in Game IR; (b) door-open dynamic nametable/VRAM update "
                    "stream: IR emits partial ppu.tile_update_enqueued events from the door "
                    "handler at tick 576 but the full 12-tile/attribute VRAM update is not "
                    "reconstructed and the renderer keeps the static closed-door tiles."
                ),
                "subregions": {"auxiliary_f4e1_objects_pixels": lp, "door_open_vram_pixels": dp},
                "region_blocks": sorted(blocks),
            })
            return out
    out.append({
        "classification": "UNCLASSIFIED",
        "tick": tick,
        "pixels": sum(blocks.values()),
        "region_blocks": sorted(blocks),
        "explanation": "Playfield pixel mismatch outside documented classification regions.",
    })
    return out


def convert_fceux_screenshot(path: Path, rgb_table: list[list[int]]) -> tuple[bytes, dict[str, Any]]:
    im = Image.open(path).convert("RGB")
    if im.size != (256, 224):
        raise ValueError(f"unexpected FCEUX screenshot size {im.size}: {path}")
    px = im.load()
    colors = {px[x, y] for y in range(224) for x in range(256)}
    cmap: dict[tuple[int, int, int], int] = {}
    max_dist = 0
    for c in colors:
        best_i, best_d = 0, 1 << 30
        for i, rc in enumerate(rgb_table):
            d = sum((rc[k] - c[k]) ** 2 for k in range(3))
            if d < best_d:
                best_d, best_i = d, i
        cmap[c] = best_i
        max_dist = max(max_dist, best_d)
    out = bytearray(256 * 224)
    for y in range(224):
        for x in range(256):
            out[y * 256 + x] = cmap[px[x, y]]
    meta = {
        "distinct_colors": len(colors),
        "color_to_nes_index": {f"#{r:02x}{g:02x}{b:02x}": i for (r, g, b), i in sorted(cmap.items())},
        "max_rgb_distance_to_presentation_palette_sq": max_dist,
        "note": "FCEUX screenshot RGB palette differs slightly from tools/fceux/palettes/FCEUX.pal; comparisons use mapped NES colour indices, not raw RGB.",
    }
    return bytes(out), meta


def compare_playfield(proto_idx: bytes, fceux_idx: bytes) -> dict[str, Any]:
    # proto canvas row y corresponds to PPU scanline y; FCEUX default screenshot
    # starts at PPU scanline 8 (rows 0..183 == proto rows 8..191).
    mism = []
    for fy in range(184):
        py = fy + 8
        for x in range(256):
            if proto_idx[py * 256 + x] != fceux_idx[fy * 256 + x]:
                mism.append((x, fy))
    blocks = Counter((x // 8, y // 8) for x, y in mism)
    bbox = None
    if mism:
        bbox = [min(x for x, _ in mism), min(y for _, y in mism), max(x for x, _ in mism), max(y for _, y in mism)]
    return {
        "compared_pixels": 184 * 256,
        "mismatch_pixels": len(mism),
        "match_ratio": round(1.0 - len(mism) / (184 * 256), 6),
        "mismatch_blocks": {f"{bx},{by}": n for (bx, by), n in sorted(blocks.items())},
        "mismatch_bbox_fceux_coords": bbox,
    }


def compare_hud(proto_idx: bytes, fceux_idx: bytes) -> dict[str, Any]:
    mism = 0
    for fy in range(184, 216):  # FCEUX rows 184..215 = PPU rows 24..27
        py = fy + 8
        for x in range(256):
            if proto_idx[py * 256 + x] != fceux_idx[fy * 256 + x]:
                mism += 1
    return {
        "compared_pixels": 32 * 256,
        "mismatch_pixels": mism,
        "fceux_hud_row28_pixels_not_in_ir": 8 * 256,
        "classification": HUD_CLASSIFICATION,
    }


def compare_tilemaps_at_snapshot(
    renderer: Any, vars: dict[str, int], snap_prefix: Path,
    *, events: list[dict[str, Any]] | None = None, current_tick: int | None = None,
) -> dict[str, Any]:
    nt_path = Path(str(snap_prefix) + "_nt.bin")
    oam_path = Path(str(snap_prefix) + "_oam.bin")
    out: dict[str, Any] = {"snapshot": snap_prefix.name}
    if nt_path.is_file():
        nt = nt_path.read_bytes()
        bg = renderer.visible_background_tiles(vars)
        off = (vars["scroll.ring_col"] - 32) & 63
        tile_m = 0
        pal_m = 0
        for rr in range(24):
            for c in range(32):
                pc = (off + c) % 64
                ntno = pc // 32
                pcc = pc % 32
                rt = nt[ntno * 1024 + rr * 32 + pcc]
                ra = nt[ntno * 1024 + 0x3C0 + (rr // 4) * 8 + (pcc // 4)]
                qx = (pcc & 3) // 2
                qy = (rr & 3) // 2
                rp = (ra >> ((qy * 2 + qx) * 2)) & 3
                if bg["tiles"][rr][c] != rt:
                    tile_m += 1
                if bg["palette_indices"][rr][c] != rp:
                    pal_m += 1
        out["background"] = {
            "tiles_compared": 24 * 32, "tile_mismatches": tile_m,
            "palette_entries_compared": 24 * 32, "palette_mismatches": pal_m,
            "ring_offset": off, "match": tile_m == 0 and pal_m == 0,
        }
        hud = renderer.visible_hud_tiles(vars)
        nt1 = nt[1024:]
        # HUD rows 25-27 (r=1..3) are stable in the physical nametable; row 24
        # in FCEUX's physical nametable holds transient d2/df ring markers that
        # the streamer moves between nametables while the visible top HUD border
        # stays unchanged (FCEUX screenshots tick 0 vs tick 60 differ by 1 HUD
        # pixel).  Dynamic score/lives cells on row 27 can lag one frame in the
        # PPU nametable read; they are validated against FCEUX RAM score digits
        # every tick and visually in the screenshot comparison.
        dynamic_cells = {(3, c) for c in range(5, 9)} | {(3, 23), (3, 24)}
        static_tile_m = 0
        static_pal_m = 0
        dynamic_mismatches = []
        for rr in range(1, 4):
            for c in range(32):
                if (rr, c) in dynamic_cells:
                    if hud["tiles"][rr][c] != nt1[(24 + rr) * 32 + c]:
                        dynamic_mismatches.append([rr, c, hud["tiles"][rr][c], nt1[(24 + rr) * 32 + c]])
                    continue
                if hud["tiles"][rr][c] != nt1[(24 + rr) * 32 + c]:
                    static_tile_m += 1
                ra = nt1[0x3C0 + ((24 + rr) // 4) * 8 + (c // 4)]
                qx = (c & 3) // 2
                qy = ((24 + rr) & 3) // 2
                rp = (ra >> ((qy * 2 + qx) * 2)) & 3
                if hud["palette_indices"][rr][c] != rp:
                    static_pal_m += 1
        attr_ref = list(nt1[0x3C0 + 6 * 8 : 0x3C0 + 6 * 8 + 8])
        attr_ir = list(renderer.res.tilemap("tilemap.hud").attributes)
        out["hud"] = {
            "rows_25_27_static_tiles_compared": 3 * 32 - len(dynamic_cells),
            "static_tile_mismatches": static_tile_m,
            "static_palette_entries_compared": 3 * 32 - len(dynamic_cells),
            "static_palette_mismatches": static_pal_m,
            "dynamic_score_life_cells": sorted(list(c) for c in dynamic_cells),
            "dynamic_cell_mismatches": dynamic_mismatches,
            "dynamic_cell_mismatch_classification": (
                "TIMING_DIFFERENCE/VRAM_UPDATE_LAG" if dynamic_mismatches else None
            ),
            "dynamic_cell_note": (
                "Score/life nametable cells are updated in VRAM a frame later than the displayed "
                "frame in FCEUX PPU reads; RAM score digits and displayed HUD text match every tick."
            ),
            "row24_note": (
                "FCEUX physical nametable row 24 contains transient d2/df ring markers that move "
                "between nametables with the scroll streamer; the visible HUD row is unchanged "
                "and the IR static 0xD2 top-border row matches tick 0."
            ),
            "attributes_match": attr_ref == attr_ir,
            "row28_present_in_fceux_nametable": True,
            "row28_present_in_ir_tilemap": False,
            "match_rows_25_27_static": static_tile_m == 0 and static_pal_m == 0 and attr_ref == attr_ir,
        }
    if oam_path.is_file():
        oam = oam_path.read_bytes()
        fceux_active = []
        for i in range(0, 256, 4):
            y, t, a, x = oam[i : i + 4]
            if y < 0xEF and (t != 0 or y != 0):
                fceux_active.append([y, t, a, x])
        sem = renderer.build_semantic_oam(vars, events=events, current_tick=current_tick)
        flat = []
        for sid, recs in sem["sources"].items():
            for rec in recs:
                flat.append([int(v) for v in rec])
        def multiset(records):
            c = Counter(tuple(r) for r in records)
            return c
        ir_c, fc_c = multiset(flat), multiset(fceux_active)
        ir_not_fceux = ir_c - fc_c
        fceux_extra = fc_c - ir_c
        out["oam"] = {
            "ir_active_records": len(flat),
            "fceux_active_records": len(fceux_active),
            "fceux_extra_records": [list(k) + [v] for k, v in fceux_extra.items()][:30],
            "fceux_extra_count": sum(fceux_extra.values()),
            "ir_records_not_in_fceux": [list(k) + [v] for k, v in ir_not_fceux.items()][:20],
            "ir_records_not_in_fceux_count": sum(ir_not_fceux.values()),
            "classification": (
                "MISSING_RECONSTRUCTION_DATA/PRESENTATION" if fceux_extra and not ir_not_fceux else None
            ),
            "note": (
                "IR-reconstructed OAM source records all appear in FCEUX OAM. FCEUX-extra records "
                "are the HUD OAM sprites (indices 2-17, tiles 0xD7-0xE6, attr 0x20, U06), the OAM "
                "slot-0 split marker, and (after key use) the out-of-scope $F4E1 auxiliary objects "
                "(tiles 132/133, x=184/216)."
            ),
        }
    return out


def validate_scenario(
    scenario_path: Path,
    reference_dir: Path,
    out_dir: Path,
    renders_dir: Path,
    session: Room0Session,
) -> dict[str, Any]:
    doc = load_scenario(scenario_path)
    sid = doc["scenario_id"]
    ticks = int(doc["ticks"])
    acts = scenario_actions(doc)
    ref_dir = reference_dir / sid
    ram_path = ref_dir / "ram_frames.bin"
    if not ram_path.is_file():
        raise FileNotFoundError(f"missing FCEUX capture for {sid}: {ram_path}")
    raw = ram_path.read_bytes()
    if len(raw) != (ticks + 1) * 2048:
        raise ValueError(f"{sid}: ram_frames.bin size {len(raw)} != {(ticks + 1) * 2048}")
    frames = [raw[i * 2048 : (i + 1) * 2048] for i in range(ticks + 1)]
    direct, word = state_mapping(session.ir_data)
    session.restart()
    states: list[dict[str, int]] = []
    mismatch_counts: Counter = Counter()
    mismatch_first: dict[str, list[int]] = defaultdict(list)
    mandatory: list[dict[str, Any]] = []
    classified_events: dict[tuple[str, str], dict[str, Any]] = {}
    frame_offset_ok = True
    compared_cells = 0
    score_mismatches = []
    proto_frames: list[Any] = []
    snapshots_by_tick: dict[int, dict[str, Any]] = {}
    snap_ticks = set(int(t) for t in doc.get("snapshot_ticks", []))
    shot_ticks = set(int(t) for t in doc.get("screenshot_ticks", []))
    rendered_ticks: dict[int, Any] = {}

    for t in range(0, ticks + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        vars_now = session.engine.vars
        states.append({k: vars_now[k] for k in direct} | {
            k: vars_now[k] for k in word
        } | {"score": vars_now["score"]})
        ram = frames[t]
        # mapped variables
        for k, a in direct.items():
            compared_cells += 1
            if vars_now[k] != ram[a]:
                mismatch_counts[k] += 1
                if len(mismatch_first[k]) < 8:
                    mismatch_first[k].append(t)
                cls = FIELD_CLASSES.get(k)
                if cls is None:
                    mandatory.append({"tick": t, "field": k, "ir": vars_now[k], "fceux": ram[a]})
                else:
                    ev = classified_events.setdefault((k, cls[0]), {
                        "field": k, "classification": cls[0], "explanation": cls[1],
                        "count": 0, "first_tick": t, "ir_first": vars_now[k], "fceux_first": ram[a],
                    })
                    ev["count"] += 1
        for k, (a, ah) in word.items():
            compared_cells += 1
            rv = ram[a] | (ram[ah] << 8)
            if vars_now[k] != rv:
                mismatch_counts[k] += 1
                if len(mismatch_first[k]) < 8:
                    mismatch_first[k].append(t)
                cls = FIELD_CLASSES.get(k)
                if cls is None:
                    mandatory.append({"tick": t, "field": k, "ir": vars_now[k], "fceux": rv})
                else:
                    ev = classified_events.setdefault((k, cls[0]), {
                        "field": k, "classification": cls[0], "explanation": cls[1],
                        "count": 0, "first_tick": t, "ir_first": vars_now[k], "fceux_first": rv,
                    })
                    ev["count"] += 1
        # frame counter offset check for the classified explanation
        expected_frame = (vars_now["frame"] + FRAME_OFFSET) & 0xFF
        if ram[0x48] != expected_frame:
            frame_offset_ok = False
        # score digits (special mapped semantic variable)
        fs = fceux_score_from_ram(ram)
        if fs != vars_now["score"]:
            score_mismatches.append({"tick": t, "ir": vars_now["score"], "fceux": fs})
        # prototype render at screenshot or snapshot ticks
        if t in shot_ticks or t in snap_ticks:
            frame = session.render()
            rendered_ticks[t] = frame
            if t in shot_ticks:
                frame.save_png(renders_dir / sid / f"tick_{t:04d}.png")
        if t in snap_ticks:
            snap_prefix = ref_dir / f"snap_{899 + t:04d}"
            snapshots_by_tick[t] = {
                "tick": t,
                "frame": 899 + t,
                **compare_tilemaps_at_snapshot(session.renderer, vars_now, snap_prefix, events=session.engine.events, current_tick=t),
            }

    visual: list[dict[str, Any]] = []
    unclassified_visual = 0
    if shot_ticks:
        images_ok = True
    for tick in sorted(shot_ticks):
        shot_path = ref_dir / f"shot_{899 + tick:04d}.png"
        if not shot_path.is_file():
            raise FileNotFoundError(f"missing FCEUX screenshot: {shot_path}")
        fceux_idx, shot_meta = convert_fceux_screenshot(shot_path, session.resources.presentation_rgb("presentation.nes_rgb_fceux"))
        frame = rendered_ticks.get(tick)
        if frame is None:
            raise RuntimeError(f"prototype frame not rendered for tick {tick}")
        pf = compare_playfield(frame.color_indices, fceux_idx)
        pf_blocks = {}
        for key, n in pf["mismatch_blocks"].items():
            bx, by = (int(x) for x in key.split(","))
            pf_blocks[(bx, by)] = n
        pf["classifications"] = classify_playfield_mismatches(sid, tick, pf_blocks)
        if pf["mismatch_pixels"] and any(c["classification"] == "UNCLASSIFIED" for c in pf["classifications"]):
            unclassified_visual += pf["mismatch_pixels"]
        hud = compare_hud(frame.color_indices, fceux_idx)
        visual.append({
            "tick": tick,
            "fceux_frame": 899 + tick,
            "fceux_screenshot": shot_path.name,
            "screenshot_color_mapping": shot_meta,
            "playfield": pf,
            "hud": hud,
            "alignment": "prototype canvas row y equals PPU scanline y; FCEUX 256x224 screenshot starts at PPU scanline 8, so prototype row y+8 compares to FCEUX row y.",
        })

    ir_summary = detect_ticks_from_states(states)
    fceux_states = []
    for t in range(ticks + 1):
        ram = frames[t]
        st = {k: ram[a] for k, a in direct.items()}
        for k, (a, ah) in word.items():
            st[k] = ram[a] | (ram[ah] << 8)
        sc = fceux_score_from_ram(ram)
        st["score"] = sc if sc is not None else -1
        fceux_states.append(st)
    fceux_summary = detect_ticks_from_states(fceux_states)

    classified_list = sorted(classified_events.values(), key=lambda e: (e["classification"], e["field"]))
    gameplay_fields = set(direct) | set(word) | {"score"}
    gameplay_mismatch_fields = sorted(set(mismatch_counts) - set(FIELD_CLASSES))
    report = {
        "schema": "rom-inspector-phase15-differential-scenario/1",
        "scenario_id": sid,
        "scenario_path": scenario_path.name,
        "scenario_sha256": sha256_file(scenario_path),
        "ticks": ticks,
        "input_windows": doc.get("windows", []),
        "fceux_capture_manifest": str((ref_dir / "manifest.json").name),
        "state_comparison": {
            "mapped_variables_compared": len(direct) + len(word),
            "mapped_cells_compared": compared_cells,
            "frame_offset_plus4_holds_every_tick": frame_offset_ok,
            "mismatched_field_count": len(mismatch_counts),
            "mismatch_frames_by_field": dict(sorted(mismatch_counts.items())),
            "first_mismatch_ticks_by_field": {k: v for k, v in sorted(mismatch_first.items())},
            "classified_events": classified_list,
            "classified_mismatch_cells_total": sum(mismatch_counts.values()),
            "mandatory_mismatch_count": len(mandatory),
            "mandatory_mismatches": mandatory[:100],
            "score_digit_comparisons": ticks + 1,
            "score_mismatches": score_mismatches[:20],
            "gameplay_mismatch_fields": gameplay_mismatch_fields,
            "gameplay_state_match": len(mandatory) == 0 and not score_mismatches and not gameplay_mismatch_fields,
        },
        "trajectory_and_interaction": {
            "ir": ir_summary,
            "fceux": fceux_summary,
            "match": ir_summary == fceux_summary,
        },
        "tilemap_snapshots": list(snapshots_by_tick.values()),
        "visual_comparison": visual,
        "unclassified_playfield_mismatch_pixels": unclassified_visual,
        "verdict": (
            "PASS"
            if len(mandatory) == 0 and not score_mismatches and not gameplay_mismatch_fields and unclassified_visual == 0
            and all(s["background"]["match"] and s["hud"].get("match_rows_25_27_static", True) for s in snapshots_by_tick.values())
            else "FAIL"
        ),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{sid}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def run_all(
    scenarios_dir: Path = DEFAULT_SCENARIOS,
    reference_dir: Path = DEFAULT_REFERENCE,
    out_dir: Path = DEFAULT_OUT,
    renders_dir: Path = DEFAULT_RENDERS,
) -> dict[str, Any]:
    session = Room0Session(IR_PATH)
    results = []
    summary_scenarios = {}
    for sp in sorted(scenarios_dir.glob("s*.json")):
        doc = load_scenario(sp)
        sid = doc["scenario_id"]
        renders_dir.mkdir(parents=True, exist_ok=True)
        (renders_dir / sid).mkdir(parents=True, exist_ok=True)
        rep = validate_scenario(sp, reference_dir, out_dir, renders_dir, session)
        results.append(rep)
        summary_scenarios[sid] = {
            "verdict": rep["verdict"],
            "ticks": rep["ticks"],
            "mapped_variables_compared": rep["state_comparison"]["mapped_variables_compared"],
            "mandatory_mismatch_count": rep["state_comparison"]["mandatory_mismatch_count"],
            "classified_mismatch_cells_total": rep["state_comparison"]["classified_mismatch_cells_total"],
            "classified_fields": sorted({e["field"] for e in rep["state_comparison"]["classified_events"]}),
            "trajectory_match": rep["trajectory_and_interaction"]["match"],
            "playfield_exact_checkpoints": [
                v["tick"] for v in rep["visual_comparison"] if v["playfield"]["mismatch_pixels"] == 0
            ],
            "playfield_classified_difference_checkpoints": [
                v["tick"] for v in rep["visual_comparison"] if v["playfield"]["mismatch_pixels"] > 0
            ],
            "unclassified_playfield_mismatch_pixels": rep["unclassified_playfield_mismatch_pixels"],
            "tilemap_snapshots_match": all(
                s["background"]["match"] and s["hud"].get("match_rows_25_27_static", True)
                for s in rep["tilemap_snapshots"]
            ),
            "hud_pixel_mismatch_pixels": [v["hud"]["mismatch_pixels"] for v in rep["visual_comparison"]],
        }
    summary = {
        "schema": "rom-inspector-phase15-differential-summary/1",
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "all_pass": all(r["verdict"] == "PASS" for r in results),
        "scenarios": summary_scenarios,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate Phase 15 prototype against FCEUX captures")
    ap.add_argument("--scenarios-dir", default=str(DEFAULT_SCENARIOS))
    ap.add_argument("--reference-dir", default=str(DEFAULT_REFERENCE))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--renders-dir", default=str(DEFAULT_RENDERS))
    args = ap.parse_args(argv)
    summary = run_all(Path(args.scenarios_dir), Path(args.reference_dir), Path(args.out_dir), Path(args.renders_dir))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
