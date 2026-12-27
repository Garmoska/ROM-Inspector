"""Phase 16-19 differential, tilemap, OAM and pixel validation against FCEUX.

Reads the additive Game IR v0.14.0 (`output/semantic-model-v2/phase-16-19/game_ir.json`)
and the new Phase 16-19 FCEUX natural-input captures.  Produces machine-readable
reports and pixel comparison images under
`output/semantic-model-v2/phase-16-19/evidence/`.

Alignment conventions (verified from reference evidence):
  * FCEUX RAM frame 899+t <-> authoritative IR state after tick t.
  * FCEUX screenshot frame 899+t <-> prototype render at tick t.
  * FCEUX PPU nametable snapshot at frame 899+t reflects VRAM written by the
    NMI at the start of that frame, i.e. presentation state from tick t-1
    (model initial state for t=0).  Snapshot ticks therefore compare against
    the presentation model at max(0, t-1).
  * FCEUX `$0200` shadow OAM snapshot at frame 899+t <-> HUD/semantic OAM
    generated from state after tick t (tick t).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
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
from game_ir.presentation.presentation_model import Room0Presentation  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"
IR_PATH = PKG / "game_ir.json"
SCEN_DIR = PKG / "scenarios"
REF_DIR = PKG / "evidence/fceux_reference"
OUT_DIR = PKG / "evidence/comparison"
PIXEL_DIR = PKG / "evidence/pixel_validation"

FRAME_OFFSET = 4

FIELD_CLASSES = {
    "frame": (
        "TIMING_DIFFERENCE/EMULATOR_BOOT_FRAME_PHASE",
        "FCEUX $48 frame counter is IR frame + 4 (FCEUX frame 899 = 5 vs IR tick 0 = 1). "
        "Presentation animates original $0048-driven sprites using presentation.frame_counter "
        "offset 4; the mapped IR variable keeps its documented Phase 14/15 phase.",
    ),
    "audio.ch0.note_low_cur": ("AUDIO_PHASE_DIFFERENCE", "APU music channel 0 boot phase (U05 out of scope)."),
    "audio.ch0.note_low_base": ("AUDIO_PHASE_DIFFERENCE", "APU music channel 0 boot phase (U05 out of scope)."),
    "audio.ch0.note": ("AUDIO_PHASE_DIFFERENCE", "APU music channel 0 boot phase (U05 out of scope)."),
    "audio.ch0.vib_phase_counter": ("AUDIO_PHASE_DIFFERENCE", "APU vibrato phase (U05 out of scope)."),
    "audio.ch0.last_note": ("AUDIO_PHASE_DIFFERENCE", "APU music channel 0 boot phase (U05 out of scope)."),
    "audio.ch0.slide_delay_counter": ("AUDIO_PHASE_DIFFERENCE", "APU slide-delay phase (U05 out of scope)."),
}
for _rng in ("rng.a", "rng.b", "rng.c"):
    FIELD_CLASSES[_rng] = (
        "TIMING_DIFFERENCE/RNG_AMBIENT_PHASE",
        "Ambient RNG values differ on periodic frame-phase ticks because FCEUX $48 = IR frame + 4; "
        "gameplay state, inventory and interactions are unaffected.",
    )
for _amb in ("ambient.star_timer", "ambient.x_lo", "ambient.x_hi", "ambient.y", "ambient.timer",
             "ambient.effect", "ambient.cooldown", "ambient.seq", "ambient.lock", "ambient.room"):
    FIELD_CLASSES[_amb] = (
        "PRESENTATION_DERIVED_STATE_DIFFERENCE",
        "B8C5 ambient decorative state follows the phase-shifted RNG/ambient tick; presentation-only.",
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        a = int(str(ram).replace("$", ""), 16)
        if vd["type"] == "u16":
            ah = int(str(vd["ram_address_high"]).replace("$", ""), 16)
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
    }
    return bytes(out), meta


def classify_visual_mismatches(mismatches: list[tuple[int, int, int, int]], sid: str, tick: int) -> list[dict[str, Any]]:
    if not mismatches:
        return []
    out: list[dict[str, Any]] = []
    rest = []
    transition = []
    for x, y, proto, ref in mismatches:
        if y == 184 and 1 <= x <= 7 and proto == 6 and ref == 13:
            transition.append((x, y, proto, ref))
        else:
            rest.append((x, y, proto, ref))
    if transition:
        out.append({
            "classification": "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE",
            "tick": tick,
            "pixels": len(transition),
            "region": "transition_scanline (PPU scanline 192, canvas row 184)",
            "explanation": (
                "Original sprite-0 hit handler disables rendering mid-scanline at $80FF; the number of "
                "pre-blank background pixels (colour $06, tile $D2 palette 0, x>=1) varies 0..7 with "
                "CPU/sprite-0-hit dot phase (observed reference spans: s0=7, s1 tick30=5, s1 tick60=6, "
                "s2=7, s3=7, s4 tick400=0, s4 tick576=7, s4 tick600=7). The presentation model renders the "
                "nominal 7-pixel extent; gameplay state and every other pixel match."
            ),
        })
    if rest:
        off_room = sid == "s5_room_transition" and tick >= 672
        out.append({
            "classification": "OUT_OF_SCOPE_NON_ROOM0_PRESENTATION" if off_room else "UNCLASSIFIED",
            "tick": tick,
            "pixels": len(rest),
            "first_pixels": rest[:12],
            "explanation": (
                "Post-transition Room 0x0E frames use the unchanged v0.13 legacy renderer; Room 0x0E "
                "HUD/raster presentation is outside the Phase 16-19 Room 0 scope."
                if off_room else
                "Pixel mismatch outside documented classification regions."
            ),
        })
    return out


def compare_oam(presentation: Room0Presentation, vars: dict[str, int], events: list[dict[str, Any]], tick: int,
                oam_bytes: bytes, renderer: Any) -> dict[str, Any]:
    hud_slots = presentation.hud_oam_slots(vars)
    hud_bad = []
    for slot, rec in sorted(hud_slots.items()):
        fceux_rec = list(oam_bytes[slot * 4:slot * 4 + 4])
        if rec != fceux_rec:
            hud_bad.append({"slot": slot, "model": rec, "fceux": fceux_rec})
    sem = renderer.build_semantic_oam(presentation.semantic_oam_vars(vars), events=events, current_tick=tick)["sources"]
    sem_recs = [tuple(int(v) for v in r) for _sid, rs in sem.items() for r in rs]
    active = []
    for i in range(64):
        y, t, a, x = oam_bytes[i * 4:i * 4 + 4]
        if y < 0xEF and (t != 0 or y != 0):
            active.append((y, t, a, x))
    hud_recs = [tuple(v) for v in hud_slots.values()]
    # hud_oam_slots includes the slot-0 marker; semantic OAM holds playfield sources only
    expected = Counter(sem_recs) + Counter(hud_recs)
    active_c = Counter(active)
    missing = expected - active_c
    extra = active_c - expected
    return {
        "tick": tick,
        "hud_slots_checked": len(hud_slots),
        "hud_slot_mismatches": hud_bad,
        "hud_slots_exact": not hud_bad,
        "semantic_record_count": len(sem_recs),
        "fceux_active_records": len(active),
        "model_records_not_in_fceux": [list(k) + [v] for k, v in missing.items()],
        "fceux_extra_records": [list(k) + [v] for k, v in extra.items()],
        "fceux_extra_count": sum(extra.values()),
        "match": not hud_bad and not missing and not extra,
    }


def compare_nametable(presentation: Room0Presentation, vars_model: dict[str, int],
                      events_model: list[dict[str, Any]], tick_model: int,
                      nt_bytes: bytes) -> dict[str, Any]:
    bg = presentation.patched_background(vars_model, events=events_model, current_tick=tick_model)
    W, H = int(bg["width"]), int(bg["height"])
    tiles = bg["tiles"]
    attrs = bg["attributes"]
    left = (vars_model.get("scroll.left_x_hi", 0) << 8) | vars_model.get("scroll.left_x", 0)
    ring = int(vars_model.get("scroll.ring_col", 0))
    off = (ring - 32) & 63
    tile_m = pal_m = 0
    tile_samples = []
    pal_samples = []
    for r in range(24):
        for c in range(32):
            wc = (left // 8) + c
            mt = tiles[r * W + wc] if wc < W else 0xDF
            ma = attrs[(r // 4) * (W // 4) + (wc // 4)] if wc < W else 0
            qx = (wc & 3) // 2
            qy = (r & 3) // 2
            mp = (ma >> ((qy * 2 + qx) * 2)) & 3
            pc = (off + c) % 64
            ntno = pc // 32
            pcc = pc % 32
            rt = nt_bytes[ntno * 1024 + r * 32 + pcc]
            ra = nt_bytes[ntno * 1024 + 0x3C0 + (r // 4) * 8 + (pcc // 4)]
            qx2 = (pcc & 3) // 2
            qy2 = (r & 3) // 2
            rp = (ra >> ((qy2 * 2 + qx2) * 2)) & 3
            if mt != rt:
                tile_m += 1
                if len(tile_samples) < 8:
                    tile_samples.append([r, c, mt, rt])
            if mp != rp:
                pal_m += 1
                if len(pal_samples) < 8:
                    pal_samples.append([r, c, mp, rp])
    hud = presentation.hud_tiles(vars_model)
    # FCEUX physical nametable 1 carries the HUD rows (rows 25..28)
    hud_tile_m = 0
    hud_attr_m = 0
    hud_samples = []
    n1 = nt_bytes[1024:2048]
    for tm_row in range(1, 5):
        for c in range(32):
            mt = hud["tiles"][tm_row][c]
            rt = n1[(24 + tm_row) * 32 + c]
            if mt != rt:
                hud_tile_m += 1
                if len(hud_samples) < 8:
                    hud_samples.append(["tile", tm_row, c, mt, rt])
            idx = (tm_row // 4) * 8 + (c // 4)
            # FCEUX nametable attribute bytes are at rows 24..31 -> attr row index 6,7
            ra = n1[0x3C0 + (6 + tm_row // 4) * 8 + (c // 4)]
            qx = (c & 3) // 2
            qy = (tm_row & 3) // 2
            rp = (ra >> ((qy * 2 + qx) * 2)) & 3
            mp = hud["palette_indices"][tm_row][c]
            if mp != rp:
                hud_attr_m += 1
                if len(hud_samples) < 8:
                    hud_samples.append(["attr", tm_row, c, mp, rp])
    return {
        "background": {
            "tiles_compared": 24 * 32,
            "tile_mismatches": tile_m,
            "palette_entries_compared": 24 * 32,
            "palette_mismatches": pal_m,
            "samples": {"tiles": tile_samples, "palette": pal_samples},
            "match": tile_m == 0 and pal_m == 0,
        },
        "hud": {
            "rows_compared": [25, 28],
            "tiles_compared": 4 * 32,
            "tile_mismatches": hud_tile_m,
            "attribute_entries_compared": 4 * 32,
            "attribute_mismatches": hud_attr_m,
            "samples": hud_samples,
            "match": hud_tile_m == 0 and hud_attr_m == 0,
        },
        "applied_patches": [p["patch"] for p in bg["applied_patches"]],
        "model_tick": tick_model,
        "match": tile_m == 0 and pal_m == 0 and hud_tile_m == 0 and hud_attr_m == 0,
    }


def make_diff_image(proto_idx: bytes, ref_idx: bytes, path: Path) -> None:
    rgb_table = [[255, 255, 255] for _ in range(64)]
    im = Image.new("RGB", (256, 224), (0, 0, 0))
    px = im.load()
    for y in range(224):
        for x in range(256):
            p = proto_idx[y * 256 + x]
            r = ref_idx[y * 256 + x]
            if p == r:
                v = 32 + (p & 0x3F) * 2
                px[x, y] = (v, v, v)
            else:
                px[x, y] = (255, 0, 255)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)


def side_by_side(ref_path: Path, proto_frame: Any, out_path: Path, scale: int = 2) -> None:
    ref = Image.open(ref_path).convert("RGB")
    proto = Image.open_frombytes if False else Image.frombytes(
        "RGB", (proto_frame.width, proto_frame.height), proto_frame.rgb)
    w, h = 256, 224
    canvas = Image.new("RGB", (w * 3, h), (0, 0, 0))
    canvas.paste(ref, (0, 0))
    canvas.paste(proto, (w, 0))
    diff = Image.new("RGB", (w, h), (0, 0, 0))
    dp = diff.load()
    for y in range(h):
        for x in range(w):
            a = proto.getpixel((x, y))
            b = ref.getpixel((x, y))
            dp[x, y] = (255, 0, 255) if a != b else (40, 40, 40)
    canvas.paste(diff, (w * 2, 0))
    if scale != 1:
        canvas = canvas.resize((w * 3 * scale, h * scale), Image.NEAREST)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)


def validate_scenario(scenario_path: Path, session: Room0Session) -> dict[str, Any]:
    doc = json.loads(scenario_path.read_text(encoding="utf-8"))
    sid = doc["scenario_id"]
    ticks = int(doc["ticks"])
    acts = scenario_actions(doc)
    ref_dir = REF_DIR / sid
    ram_raw = (ref_dir / "ram_frames.bin").read_bytes()
    if len(ram_raw) != (ticks + 1) * 2048:
        raise ValueError(f"{sid}: ram_frames size mismatch")
    frames = [ram_raw[i * 2048:(i + 1) * 2048] for i in range(ticks + 1)]
    direct, word = state_mapping(session.ir_data)
    session.restart()
    pres = session.renderer.presentation
    rgb_table = session.resources.presentation_rgb("presentation.nes_rgb_fceux")
    states: list[dict[str, Any]] = []
    model_vars: dict[int, dict[str, int]] = {}
    model_events: dict[int, list[dict[str, Any]]] = {0: list(session.engine.events)}
    model_vars[0] = dict(session.engine.vars)
    model_pres: dict[int, dict[str, Any]] = {}
    mismatch_counts: Counter = Counter()
    mismatch_first: dict[str, list[int]] = defaultdict(list)
    mandatory: list[dict[str, Any]] = []
    classified_events: dict[tuple[str, str], dict[str, Any]] = {}
    score_mismatches = []
    snap_ticks = set(int(t) for t in doc.get("snapshot_ticks", []))
    shot_ticks = set(int(t) for t in doc.get("screenshot_ticks", []))
    rendered: dict[int, Any] = {}
    shots_meta: dict[int, dict[str, Any]] = {}
    oam_reports = []
    nt_reports = []
    pixel_reports = []
    room_transition_ticks = []
    prev_room = int(session.engine.vars.get("scene.room_id", 0))
    preexisting_load_fields = {"scroll.map_col", "oam.cursor"}
    PRESENTATION_LOAD_CLS = (
        "PRE_EXISTING_V013_LIMITATION/ROOM0E_LOAD_TRANSIENT",
        "Room 0x0E loading transient state ($map_col/$oam.cursor during the 13 load ticks after the "
        "Room 0 -> Room 0x0E transition) already differs identically in the immutable v0.13.0 engine; "
        "v0.14.0 gameplay state hashes are byte-identical to v0.13.0 at every tick. Room 0x0E is "
        "outside the Phase 16-19 Room 0 presentation scope; semantic transition event/room/score "
        "match. Tracked for regression honesty."
    )
    def classify_state_field(k: str, tick: int, room: int, loading: int):
        cls = FIELD_CLASSES.get(k)
        if cls is not None:
            return cls
        if k in preexisting_load_fields and room != 0 and loading:
            return PRESENTATION_LOAD_CLS
        return None

    def record_model_state(t: int) -> None:
        model_vars[t] = dict(session.engine.vars)
        model_events[t] = list(session.engine.events)
        if pres is not None and pres.enabled and int(session.engine.vars.get("scene.room_id", 0)) == 0:
            model_pres[t] = {
                "applied_patches": [p["patch"] for p in pres.applied_patches(session.engine.events, t)],
                "hud_slots": pres.hud_oam_slots(session.engine.vars),
                "presentation_hash": pres.state_hash(session.engine.vars, session.engine.events, t),
            }

    record_model_state(0)
    for t in range(0, ticks + 1):
        if t > 0:
            session.step(acts.get(t, set()))
            record_model_state(t)
        vars_now = session.engine.vars
        ram = frames[t]
        room_now = int(vars_now.get("scene.room_id", 0))
        if room_now != prev_room:
            room_transition_ticks.append({"tick": t, "from": prev_room, "to": room_now})
            prev_room = room_now
        states.append({k: int(vars_now[k]) for k in direct} | {k: int(vars_now[k]) for k in word}
                      | {"score": int(vars_now["score"])})
        loading_now = int(vars_now.get("scene.loading", 0))
        for k, a in direct.items():
            if int(vars_now[k]) != ram[a]:
                mismatch_counts[k] += 1
                if len(mismatch_first[k]) < 8:
                    mismatch_first[k].append(t)
                cls = classify_state_field(k, t, room_now, loading_now)
                if cls is None:
                    mandatory.append({"tick": t, "field": k, "ir": int(vars_now[k]), "fceux": ram[a]})
                else:
                    ev = classified_events.setdefault((k, cls[0]), {
                        "field": k, "classification": cls[0], "explanation": cls[1], "count": 0,
                        "first_tick": t, "ir_first": int(vars_now[k]), "fceux_first": ram[a]})
                    ev["count"] += 1
        for k, (a, ah) in word.items():
            rv = ram[a] | (ram[ah] << 8)
            if int(vars_now[k]) != rv:
                mismatch_counts[k] += 1
                if len(mismatch_first[k]) < 8:
                    mismatch_first[k].append(t)
                cls = classify_state_field(k, t, room_now, loading_now)
                if cls is None:
                    mandatory.append({"tick": t, "field": k, "ir": int(vars_now[k]), "fceux": rv})
                else:
                    ev = classified_events.setdefault((k, cls[0]), {
                        "field": k, "classification": cls[0], "explanation": cls[1], "count": 0,
                        "first_tick": t, "ir_first": int(vars_now[k]), "fceux_first": rv})
                    ev["count"] += 1
        fs = fceux_score_from_ram(ram)
        if fs != int(vars_now["score"]):
            score_mismatches.append({"tick": t, "ir": int(vars_now["score"]), "fceux": fs})

        # screenshot pixel comparison at tick t (model current tick)
        if t in shot_ticks:
            frame = session.render()
            rendered[t] = frame
            shot_path = ref_dir / f"shot_{899 + t:04d}.png"
            fceux_idx, shot_meta = convert_fceux_screenshot(shot_path, rgb_table)
            shots_meta[t] = shot_meta
            if room_now == 0 and pres is not None and pres.enabled:
                mism = []
                for y in range(224):
                    for x in range(256):
                        a = frame.color_indices[y * 256 + x]
                        b = fceux_idx[y * 256 + x]
                        if a != b:
                            mism.append((x, y, a, b))
                classes = classify_visual_mismatches(mism, sid, t)
                regions = {
                    "playfield_rows_0_183": sum(1 for x, y, _, _ in mism if y <= 183),
                    "transition_scanline_row_184": sum(1 for x, y, _, _ in mism if y == 184),
                    "hud_rows_185_223": sum(1 for x, y, _, _ in mism if y >= 185),
                }
                sub = {
                    "forced_blank_upper_rows_185_188": sum(1 for x, y, _, _ in mism if 185 <= y <= 188),
                    "hud_window_rows_189_220": sum(1 for x, y, _, _ in mism if 189 <= y <= 220),
                    "forced_blank_lower_rows_221_223": sum(1 for x, y, _, _ in mism if 221 <= y <= 223),
                }
                pdir = PIXEL_DIR / sid
                pdir.mkdir(parents=True, exist_ok=True)
                proto_png = pdir / f"prototype_tick_{t:04d}.png"
                frame.save_png(proto_png)
                diff_png = pdir / f"diff_tick_{t:04d}.png"
                make_diff_image(frame.color_indices, fceux_idx, diff_png)
                sbs_png = pdir / f"side_by_side_tick_{t:04d}.png"
                side_by_side(shot_path, frame, sbs_png)
                pixel_reports.append({
                    "tick": t,
                    "fceux_frame": 899 + t,
                    "fceux_screenshot": shot_path.name,
                    "regions": regions,
                    "subregions": sub,
                    "compared_pixels": 256 * 224,
                    "mismatch_pixels": len(mism),
                    "mismatch_percent": round(100.0 * len(mism) / (256 * 224), 6),
                    "exact": len(mism) == 0,
                    "classifications": classes,
                    "unclassified_pixels": sum(c["pixels"] for c in classes if c["classification"] == "UNCLASSIFIED"),
                    "files": {"prototype": str(proto_png.relative_to(REPO_ROOT)).replace("\\", "/"),
                              "diff": str(diff_png.relative_to(REPO_ROOT)).replace("\\", "/"),
                              "side_by_side": str(sbs_png.relative_to(REPO_ROOT)).replace("\\", "/")},
                    "color_mapping": shot_meta,
                })
            else:
                pixel_reports.append({
                    "tick": t,
                    "fceux_frame": 899 + t,
                    "room_id": room_now,
                    "skipped": True,
                    "classification": "OUT_OF_SCOPE_NON_ROOM0_PRESENTATION",
                    "explanation": "Post-transition Room 0x0E presentation is outside Phase 16-19 Room 0 scope; semantic state is still compared per tick above.",
                })

        # snapshots: shadow OAM at tick t (model t); PPU NT at tick t (model max(0,t-1))
        if t in snap_ticks and room_now == 0 and pres is not None and pres.enabled:
            oam_path = ref_dir / f"snap_{899 + t:04d}_oam.bin"
            if oam_path.is_file():
                rep = compare_oam(pres, vars_now, session.engine.events, t, oam_path.read_bytes(), session.renderer)
                oam_reports.append(rep)
            nt_path = ref_dir / f"snap_{899 + t:04d}_nt.bin"
            if nt_path.is_file():
                mt = 0 if t == 0 else t - 1
                if mt in model_vars and mt in model_events:
                    rep = compare_nametable(pres, model_vars[mt], model_events[mt], mt, nt_path.read_bytes())
                    rep["snapshot_tick"] = t
                    rep["alignment"] = "snapshot frame 899+t reflects presentation model state at max(0,t-1)"
                    nt_reports.append(rep)
    # trajectory/interaction summary
    def summarize(st_list):
        out: dict[str, Any] = {}
        first_air = next((i for i, s in enumerate(st_list) if s.get("player.grounded") == 0), None)
        if first_air is not None:
            landing = next((i for i in range(first_air, len(st_list)) if st_list[i].get("player.grounded") == 1), len(st_list))
            apex = min(((i, st_list[i]["player.screen_y"]) for i in range(first_air, landing)),
                       key=lambda item: (item[1], item[0]))
            out["jump"] = {"airborne_tick": first_air, "apex_tick": apex[0], "apex_screen_y": apex[1],
                           "landing_tick": landing if landing < len(st_list) else None}
        key_vals = [s.get("t13.record_09_active") for s in st_list]
        pickup = next((i for i in range(1, len(key_vals)) if key_vals[i - 1] and key_vals[i] == 0), None)
        if pickup is not None:
            out["key_pickup_tick"] = pickup
            out["at_pickup"] = {k: st_list[pickup].get(k) for k in
                                ("queue.a0", "queue.b0", "queue.timer0", "last_sfx_id", "t13.record_09_active")}
        inv = next((i for i, s in enumerate(st_list) if s.get("queue.b3") == 9), None)
        if inv is not None:
            out["key_in_inventory_slot3_tick"] = inv
        score_ticks = [i for i in range(1, len(st_list)) if st_list[i].get("score", 0) != st_list[i - 1].get("score", 0)]
        if score_ticks:
            out["score_change_ticks"] = [{"tick": i, "from": st_list[i - 1].get("score"), "to": st_list[i].get("score")}
                                         for i in score_ticks]
        room_change = next((i for i, s in enumerate(st_list) if s.get("scene.room_id") != 0), None)
        if room_change is not None:
            out["room_change_tick"] = room_change
            out["room_change_to"] = st_list[room_change].get("scene.room_id")
        out["final"] = {k: st_list[-1].get(k) for k in
                        ("player.world_x", "player.screen_x", "player.screen_y", "player.grounded",
                         "player.vel_y", "player.anim_state", "player.anim_index", "scroll.left_x",
                         "score", "t13.record_09_active", "queue.a0", "queue.b0", "queue.b3",
                         "queue.timer0", "progress.visited_flag0", "scene.room_id", "scene.loading")}
        return out
    fceux_states = []
    for t in range(ticks + 1):
        ram = frames[t]
        st = {k: ram[a] for k, a in direct.items()}
        for k, (a, ah) in word.items():
            st[k] = ram[a] | (ram[ah] << 8)
        sc = fceux_score_from_ram(ram)
        st["score"] = sc if sc is not None else -1
        fceux_states.append(st)
    ir_summary = summarize(states)
    fceux_summary = summarize(fceux_states)
    classified_field_names = set(FIELD_CLASSES) | {
        f for e in classified_events.values() for f in [e["field"]]
    }
    gameplay_mismatch_fields = sorted(set(mismatch_counts) - classified_field_names)
    pixel_unclassified = sum(p.get("unclassified_pixels", 0) for p in pixel_reports)
    pixel_mismatches_nonempty = [p["mismatch_pixels"] for p in pixel_reports if "mismatch_pixels" in p and p["mismatch_pixels"]]
    verdict = (
        "PASS"
        if not mandatory and not score_mismatches and not gameplay_mismatch_fields
        and ir_summary == fceux_summary and pixel_unclassified == 0
        and all(o["match"] for o in oam_reports) and all(n["match"] for n in nt_reports)
        else "FAIL"
    )
    report = {
        "schema": "rom-inspector-phase16-19-differential-scenario/1",
        "scenario_id": sid,
        "scenario_path": scenario_path.name,
        "scenario_sha256": sha256_file(scenario_path),
        "ticks": ticks,
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "state_comparison": {
            "mapped_variables_compared": len(direct) + len(word),
            "mapped_cells_compared": (len(direct) + len(word)) * (ticks + 1),
            "mismatched_field_count": len(mismatch_counts),
            "mismatch_frames_by_field": dict(sorted(mismatch_counts.items())),
            "first_mismatch_ticks_by_field": {k: v for k, v in sorted(mismatch_first.items())},
            "classified_events": sorted(classified_events.values(), key=lambda e: (e["classification"], e["field"])),
            "classified_mismatch_cells_total": sum(mismatch_counts.values()),
            "mandatory_mismatch_count": len(mandatory),
            "mandatory_mismatches": mandatory[:100],
            "score_digit_comparisons": ticks + 1,
            "score_mismatches": score_mismatches[:20],
            "gameplay_mismatch_fields": gameplay_mismatch_fields,
            "gameplay_state_match": not mandatory and not score_mismatches and not gameplay_mismatch_fields,
        },
        "trajectory_and_interaction": {
            "ir": ir_summary,
            "fceux": fceux_summary,
            "match": ir_summary == fceux_summary,
            "room_transition_ticks": room_transition_ticks,
        },
        "oam_snapshots": oam_reports,
        "nametable_snapshots": nt_reports,
        "pixel_comparison": pixel_reports,
        "pixel_mismatch_total": sum(pixel_mismatches_nonempty),
        "unclassified_pixel_mismatch_total": pixel_unclassified,
        "verdict": verdict,
    }
    return report


def run_all(scenarios_dir: Path = SCEN_DIR) -> dict[str, Any]:
    session = Room0Session(IR_PATH, key_bindings={})
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PIXEL_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    summary_scenarios = {}
    for sp in sorted(scenarios_dir.glob("s*.json")):
        rep = validate_scenario(sp, session)
        results.append(rep)
        sid = rep["scenario_id"]
        (OUT_DIR / f"{sid}.json").write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        summary_scenarios[sid] = {
            "verdict": rep["verdict"],
            "ticks": rep["ticks"],
            "mapped_variables_compared": rep["state_comparison"]["mapped_variables_compared"],
            "mandatory_mismatch_count": rep["state_comparison"]["mandatory_mismatch_count"],
            "classified_mismatch_cells_total": rep["state_comparison"]["classified_mismatch_cells_total"],
            "trajectory_match": rep["trajectory_and_interaction"]["match"],
            "room_change": rep["trajectory_and_interaction"]["ir"].get("room_change_tick"),
            "oam_snapshots": len(rep["oam_snapshots"]),
            "oam_all_match": all(o["match"] for o in rep["oam_snapshots"]),
            "nametable_snapshots": len(rep["nametable_snapshots"]),
            "nametable_all_match": all(n["match"] for n in rep["nametable_snapshots"]),
            "pixel_checkpoints": len(rep["pixel_comparison"]),
            "pixel_exact_checkpoints": [p["tick"] for p in rep["pixel_comparison"] if p.get("exact")],
            "pixel_classified_mismatch_checkpoints": [
                {"tick": p["tick"], "pixels": p["mismatch_pixels"],
                 "classification": p["classifications"][0]["classification"]}
                for p in rep["pixel_comparison"]
                if p.get("mismatch_pixels", 0) > 0
            ],
            "pixel_skipped_checkpoints": [p["tick"] for p in rep["pixel_comparison"] if p.get("skipped")],
            "pixel_mismatch_total": rep["pixel_mismatch_total"],
            "unclassified_pixel_mismatch_total": rep["unclassified_pixel_mismatch_total"],
        }
    summary = {
        "schema": "rom-inspector-phase16-19-differential-summary/1",
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "all_pass": all(r["verdict"] == "PASS" for r in results),
        "scenarios": summary_scenarios,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate Phase 16-19 Game IR v0.14.0 prototype against FCEUX")
    ap.add_argument("--scenarios-dir", default=str(SCEN_DIR))
    args = ap.parse_args(argv)
    summary = run_all(Path(args.scenarios_dir))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
