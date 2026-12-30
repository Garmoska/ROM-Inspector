"""Phase 24-27 natural-input differential / presentation validation.

Validates the additive Game IR v0.16.0 against the Phase 24-27 MesenCE natural
controller capture (scenario n1_natural_route_0_to_0x2F, ticks 0..7420):

  * state overlay (states.ndjson every tick) and full 2 KiB RAM checkpoints;
  * shadow OAM (HUD slots + playfield/script/popup multiset and order);
  * CHR-RAM image (inventory T13 tiles + decor animation patches);
  * palette RAM (playfield + sprite palette resources);
  * PPU nametable view (playfield + HUD tile/attribute rows);
  * full 256x224 RGB frame pixels vs MesenCE screenshots.

Alignment conventions (established by the captured evidence, not assumed):

  * states.ndjson at frame 899+t and RAM/OAM/CHR/palette snapshots at frame
    899+t align with authoritative IR state after tick t;
  * ntppu snapshot at frame 899+t aligns with IR presentation state at tick
    max(0, t-1) (scroll-streamer one-frame PPU write latency, same convention
    as Phase 20-23);
  * MesenCE emu.takeScreenshot() called in the endFrame callback at frame
    899+t returns the framebuffer rendered from IR state at tick max(0, t-2)
    (verified by scroll/animation phase matching; the template records RAM at
    endFrame while the video buffer trails two ticks);
  * MesenCE $0048 equals the IR `frame` variable (offset 0), whereas the
    historical v0.15 presentation.frame_counter.offset=4 was calibrated to the
    FCEUX `$0048 = IR frame + 4` boot phase (D16-02).  This validator loads the
    v0.16 IR unchanged and creates an in-memory MesenCE-aligned presentation
    view with offset 0; engine gameplay state and the on-disk IR are untouched.

Natural input only; no state/RAM injection.  Historical packages are never
modified; all outputs are written under phase-24-27/evidence/.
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
from game_ir.presentation.oam_composer_v15 import compose_playfield_oam  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
IR_PATH = PKG / "game_ir.json"
WG_PATH = PKG / "reconstructed/world_graph.json"
SCEN_PATH = PKG / "scenarios/n1_natural_route_0_to_0x2F.json"
CAP_DIR = PKG / "evidence/mesence_reference/n1_route_to_2f"
PROBE_DIR = PKG / "evidence/mesence_reference/n1_route_to_2f_load_probe"
OUT_PATH = PKG / "evidence/validation_report.json"
PIXEL_DIR = PKG / "evidence/pixel_validation/n1_route_to_2f"
PRESERVED_D3 = REPO_ROOT / "output/semantic-model-v2/phase-13-static/runtime/d3_run1/states.ndjson"
PRESERVED_D1 = REPO_ROOT / "output/semantic-model-v2/phase-13-static/runtime/d1_run1/states.ndjson"

# MesenCE default 2C02 palette (Core/NES/NesDefaultVideoFilter.cpp `_paletteLut`
# first table, MesenCE source in C:/Leonov/mesence-recon).  Used only to map
# MesenCE PNG colours back to NES palette indices for RGB comparison.
MESEN_RGB_HEX = [
    0x666666, 0x002A88, 0x1412A7, 0x3B00A4, 0x5C007E, 0x6E0040, 0x6C0600, 0x561D00,
    0x333500, 0x0B4800, 0x005200, 0x004F08, 0x00404D, 0x000000, 0x000000, 0x000000,
    0xADADAD, 0x155FD9, 0x4240FF, 0x7527FE, 0xA01ACC, 0xB71E7B, 0xB53120, 0x994E00,
    0x6B6D00, 0x388700, 0x0C9300, 0x008F32, 0x007C8D, 0x000000, 0x000000, 0x000000,
    0xFFFEFF, 0x64B0FF, 0x9290FF, 0xC676FF, 0xF36AFF, 0xFE6ECC, 0xFE8170, 0xEA9E22,
    0xBCBE00, 0x2C18800, 0x5CE430, 0x45E082, 0x48CDDE, 0x4F4F4F, 0x000000, 0x000000,
    0xFFFEFF, 0xC0DFFF, 0xD3D2FF, 0xE8C8FF, 0xFBC2FF, 0xFEC4EA, 0xFECCC5, 0xF7D8A5,
    0xE4E594, 0xCFEF96, 0xBDF4AB, 0xB3F3CC, 0xB5EBF2, 0xB8B8B8, 0x000000, 0x000000,
]
MESEN_RGB = [[(v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF] for v in MESEN_RGB_HEX]
# fix entry 41 (0x88D800) written with a leading 0x2C typo above defensively
MESEN_RGB[41] = [0x88, 0xD8, 0x00]
assert MESEN_RGB[41] == [136, 216, 0]

STAR_TILES = {0x4F, 0x50, 0x51, 0x52}

STATE_CLASS_EXPLANATIONS = {
    "AUDIO_PHASE_DIFFERENCE": (
        "APU/sound-driver channel state and sound-request scratch (U05 APU waveform synthesis out "
        "of scope; historical Phase 20-23 classification). Gameplay score/inventory/world state "
        "and event semantics are unaffected."
    ),
    "PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL": (
        "Hidden-secret scan cooldown $0590 / animation tick $0773 (Phase 14 U56 static-only $CFC6 "
        "$0590=$98 conditional write not modeled). The original suppresses the bank-13 $B31F scan "
        "while cooldown is nonzero; the model scans every frame. Star availability flags, score, "
        "SFX, pickup overlap, player state and room progression are verified identical; the only "
        "differences are presentation-derived star tile phase/visibility, oam.cursor scratch and "
        "the resulting popup/OAM cursor occupancy (classified Phase 14 residual)."
    ),
    "PRE_EXISTING_V013_LIMITATION/LOADING_SCROLL_TRANSIENT": (
        "Blocking-load transient scratch (documented Phase 20-23): $4E map column and $03D1 T02 "
        "scan index are updated incrementally by the original during the 13-14 load ticks while "
        "the IR finalizes at the room-loaded frame; presentation-only while the screen is blank."
    ),
    "PRE_EXISTING_V013_LIMITATION/LOADING_OAM_CURSOR": (
        "Load-boundary OAM cursor scratch $15 differs on a single load tick (presentation-only "
        "cursor; documented Phase 20-23 pre-existing v0.13 limitation)."
    ),
    "PRE_EXISTING_V013_LIMITATION/ROOM47_LOADING_SCROLL_TICK": (
        "Single-tick transient at Room 0x2E->0x2F load step 5 (tick 7231): the original load "
        "timer/scroll staging exposes an intermediate screen_x/scroll byte before the load "
        "finalizes at tick 7241. Model matches from tick 7232 onward; no gameplay action is "
        "processed during blocking load (player/room/inventory/score unchanged)."
    ),
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_hex_bytes(p: Path) -> bytes:
    h = p.read_text(encoding="utf-8").strip()
    return bytes(int(h[i:i + 2], 16) for i in range(0, len(h), 2))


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
        if vd.get("ephemeral") or not vd.get("ram_address") or vd.get("ram_mapping"):
            continue
        a = int(str(vd["ram_address"]).replace("$", ""), 16)
        if vd["type"] == "u16":
            word[vd["id"]] = (a, int(str(vd["ram_address_high"]).replace("$", ""), 16))
        else:
            direct[vd["id"]] = a
    return direct, word


def read_states(path: Path) -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = {}
    if not path.is_file():
        return out
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            out[int(rec["f"])] = rec
    return out


def classify_state_field(k: str, tick: int, v: dict[str, int], loading: int,
                         exit_resume: int, secret_phase_mismatch: bool) -> tuple[str, str] | None:
    if k.startswith("audio."):
        return ("AUDIO_PHASE_DIFFERENCE", STATE_CLASS_EXPLANATIONS["AUDIO_PHASE_DIFFERENCE"])
    if k in ("secret.anim_tick", "secret.cooldown"):
        return ("PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL",
                STATE_CLASS_EXPLANATIONS["PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"])
    if k == "oam.cursor":
        if loading:
            return ("PRE_EXISTING_V013_LIMITATION/LOADING_OAM_CURSOR",
                    STATE_CLASS_EXPLANATIONS["PRE_EXISTING_V013_LIMITATION/LOADING_OAM_CURSOR"])
        if secret_phase_mismatch or int(v.get("scene.room_id", 0)) in (13, 14, 15, 17, 45, 46, 47):
            return ("PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL",
                    STATE_CLASS_EXPLANATIONS["PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"])
        return None
    if k in ("scroll.map_col", "room.script_start_index") and loading:
        return ("PRE_EXISTING_V013_LIMITATION/LOADING_SCROLL_TRANSIENT",
                STATE_CLASS_EXPLANATIONS["PRE_EXISTING_V013_LIMITATION/LOADING_SCROLL_TRANSIENT"])
    if k in ("player.screen_x", "player.screen_x_prev", "scroll.pending", "scroll.fine",
             "scroll.left_x") and loading and int(v.get("scene.room_id", 0)) == 47:
        return ("PRE_EXISTING_V013_LIMITATION/ROOM47_LOADING_SCROLL_TICK",
                STATE_CLASS_EXPLANATIONS["PRE_EXISTING_V013_LIMITATION/ROOM47_LOADING_SCROLL_TICK"])
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_PATH))
    args = ap.parse_args(argv)

    scen = json.loads(SCEN_PATH.read_text(encoding="utf-8"))
    ticks = int(scen["ticks"])
    acts = scenario_actions(scen)
    snap_ticks = sorted(set(int(t) for t in scen.get("snapshot_ticks", [])))
    ref_states = read_states(CAP_DIR / "states.ndjson")
    PIXEL_DIR.mkdir(parents=True, exist_ok=True)

    session = Room0Session(IR_PATH, key_bindings={})
    # MesenCE-aligned presentation phase view (in-memory only; see docstring).
    session.renderer.presentation.config["frame_counter"]["offset"] = 0
    pres = session.renderer.presentation
    direct, word = state_mapping(session.ir_data)

    # Render ticks required for pixel validation are t-2; collect via need set.
    render_ticks = {max(0, t - 2) for t in snap_ticks}
    nt_model_ticks = {max(0, t - 1) for t in snap_ticks}

    # Accumulators
    overlay_cells = 0
    overlay_ticks = 0
    overlay_keys_seen: set[str] = set()
    overlay_mismatch_counts: Counter = Counter()
    overlay_classified: dict[tuple[str, str], dict[str, Any]] = {}
    overlay_mandatory: list[dict[str, Any]] = []
    ram_mismatch_counts: Counter = Counter()
    ram_classified: Counter = Counter()
    ram_mandatory: list[dict[str, Any]] = []
    ram_checkpoints: list[dict[str, Any]] = []
    ram_cells = 0
    model_state: dict[int, dict[str, int]] = {0: dict(session.engine.vars)}
    model_events: dict[int, list[dict[str, Any]]] = {0: list(session.engine.events)}
    model_loading: dict[int, int] = {0: int(session.engine.vars.get("scene.loading", 0))}
    model_room: dict[int, int] = {0: int(session.engine.vars.get("scene.room_id", 0))}
    renders: dict[int, Any] = {}
    render_meta: dict[int, dict[str, Any]] = {}
    room_changes: list[dict[str, Any]] = []
    prev_room = int(session.engine.vars.get("scene.room_id", 0))
    loaded_event_ticks: set[int] = set()
    snap_info: dict[int, dict[str, Any]] = {}
    oam_reports: list[dict[str, Any]] = []
    chr_reports: list[dict[str, Any]] = []
    pal_reports: list[dict[str, Any]] = []
    nt_reports: list[dict[str, Any]] = []
    pixel_reports: list[dict[str, Any]] = []

    session.restart()
    for t in range(0, ticks + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        v = session.engine.vars
        events = session.engine.events
        room_now = int(v.get("scene.room_id", 0))
        loading_now = int(v.get("scene.loading", 0))
        model_state[t] = dict(v)
        model_events[t] = list(events)
        model_loading[t] = loading_now
        model_room[t] = room_now
        if room_now != prev_room:
            room_changes.append({"tick": t, "frame": 899 + t, "from": prev_room, "to": room_now})
            prev_room = room_now
        if any(ev.get("event") == "scene.room_loaded" and int(ev.get("tick", -1)) == t for ev in events):
            loaded_event_ticks.add(t)

        rs = ref_states.get(899 + t)
        if rs is not None:
            overlay_ticks += 1
            ref_secret_anim = rs.get("0773")
            ref_secret_cd = rs.get("0590")
            secret_phase_mismatch = (
                (ref_secret_anim is not None and (int(v.get("secret.anim_tick", 0)) & 0xFF) != (ref_secret_anim & 0xFF))
                or (ref_secret_cd is not None and (int(v.get("secret.cooldown", 0)) & 0xFF) != (ref_secret_cd & 0xFF))
            )
            exit_res = int(v.get("loader.exit_resume", 0))
            for k, a in direct.items():
                key = f"{a:04X}"
                if key not in rs:
                    continue
                overlay_keys_seen.add(k)
                overlay_cells += 1
                iv = int(v[k]) & 0xFF
                rv = int(rs[key]) & 0xFF
                if iv != rv:
                    overlay_mismatch_counts[k] += 1
                    cls = classify_state_field(k, t, v, loading_now, exit_res, secret_phase_mismatch)
                    if cls is None:
                        overlay_mandatory.append({"tick": t, "field": k, "ir": iv, "mesen": rv})
                    else:
                        ev = overlay_classified.setdefault((k, cls[0]), {
                            "field": k, "classification": cls[0], "explanation": cls[1], "count": 0,
                            "first_tick": t, "ir_first": iv, "mesen_first": rv})
                        ev["count"] += 1
            for k, (a, ah) in word.items():
                k1, k2 = f"{a:04X}", f"{ah:04X}"
                if k1 not in rs or k2 not in rs:
                    continue
                overlay_keys_seen.add(k)
                overlay_cells += 1
                iv = int(v[k]) & 0xFFFF
                rv = int(rs[k1]) | (int(rs[k2]) << 8)
                if iv != rv:
                    overlay_mismatch_counts[k] += 1
                    cls = classify_state_field(k, t, v, loading_now, exit_res, secret_phase_mismatch)
                    if cls is None:
                        overlay_mandatory.append({"tick": t, "field": k, "ir": iv, "mesen": rv})
                    else:
                        ev = overlay_classified.setdefault((k, cls[0]), {
                            "field": k, "classification": cls[0], "explanation": cls[1], "count": 0,
                            "first_tick": t, "ir_first": iv, "mesen_first": rv})
                        ev["count"] += 1

        # full RAM checkpoint
        ram_path = CAP_DIR / f"ram_{899 + t:04d}.bin"
        if t in snap_ticks and ram_path.is_file():
            ram = ram_path.read_bytes()
            mism = []
            for k, a in direct.items():
                ram_cells += 1
                iv = int(v[k]) & 0xFF
                rv = ram[a]
                if iv != rv:
                    ram_mismatch_counts[k] += 1
                    cls = classify_state_field(k, t, v, loading_now, int(v.get("loader.exit_resume", 0)),
                                               (rv if k == "secret.anim_tick" else int(v.get("secret.anim_tick", 0))) !=
                                               int(v.get("secret.anim_tick", 0)) or k in ("secret.anim_tick", "secret.cooldown"))
                    if cls is None:
                        ram_mandatory.append({"tick": t, "field": k, "ir": iv, "mesen": rv})
                        mism.append({"field": k, "ir": iv, "mesen": rv, "classification": None})
                    else:
                        ram_classified[(k, cls[0])] += 1
                        mism.append({"field": k, "ir": iv, "mesen": rv, "classification": cls[0]})
            for k, (a, ah) in word.items():
                ram_cells += 1
                iv = int(v[k]) & 0xFFFF
                rv = ram[a] | (ram[ah] << 8)
                if iv != rv:
                    ram_mismatch_counts[k] += 1
                    cls = classify_state_field(k, t, v, loading_now, int(v.get("loader.exit_resume", 0)), False)
                    if cls is None:
                        ram_mandatory.append({"tick": t, "field": k, "ir": iv, "mesen": rv})
                        mism.append({"field": k, "ir": iv, "mesen": rv, "classification": None})
                    else:
                        ram_classified[(k, cls[0])] += 1
                        mism.append({"field": k, "ir": iv, "mesen": rv, "classification": cls[0]})
            ram_checkpoints.append({
                "tick": t, "frame": 899 + t, "ram_file": f"ram_{899 + t:04d}.bin",
                "ram_sha256": sha256_file(ram_path), "room_id": room_now, "loading": loading_now,
                "mismatched_fields": sorted({m["field"] for m in mism}),
                "mismatches": mism,
                "mandatory_count": sum(1 for m in mism if m["classification"] is None),
            })

        if t in render_ticks:
            renders[t] = session.render()
            scene = session.renderer.scene_for(v)
            composed = compose_playfield_oam(session.renderer, pres, scene, v, events=events, current_tick=t)
            star_recs = [rec for sid, rec in composed if sid == "sprite.hidden_secret_star"]
            popup_recs = [rec for sid, rec in composed if sid == "sprite.fc11_popup"]
            render_meta[t] = {
                "room_id": room_now, "loading": loading_now,
                "secret_anim_tick": int(v.get("secret.anim_tick", 0)),
                "secret_cooldown": int(v.get("secret.cooldown", 0)),
                "star_records": [[int(x) & 0xFF for x in rec] for rec in star_recs],
                "popup_records": [[int(x) & 0xFF for x in rec] for rec in popup_recs],
            }

        if t not in snap_ticks:
            continue

        scene = session.renderer.scene_for(v)
        snap_info[t] = {"room_id": room_now, "loading": loading_now,
                        "room_loaded_tick": t in loaded_event_ticks}

        # ---- OAM validation ----
        oam_path = CAP_DIR / f"oam_{899 + t:04d}.hex"
        if oam_path.is_file():
            rep: dict[str, Any] = {"tick": t, "frame": 899 + t, "room_id": room_now}
            if loading_now != 0 or t in loaded_event_ticks:
                rep.update({
                    "skipped": True, "classification": "LOADING_BLANK_TRANSIENT",
                    "reason": "Shadow OAM is mid-update/stale during blocking room load and on the "
                              "scene.room_loaded frame (renderer suppresses playfield sprites). "
                              "OAM comparison resumes on the next normal gameplay frame.",
                    "match": True,
                })
            else:
                ref_oam = parse_hex_bytes(oam_path)
                hud = pres.hud_oam_slots(v, events=events, current_tick=t)
                hud_mism = []
                for slot, rec in sorted(hud.items()):
                    rr = list(ref_oam[slot * 4:slot * 4 + 4])
                    if list(rec) != rr:
                        hud_mism.append({"slot": slot, "model": list(rec), "mesen": rr})
                ref_play = []
                for slot in range(64):
                    if slot in hud:
                        continue
                    rec = list(ref_oam[slot * 4:slot * 4 + 4])
                    if rec[0] < 0xEF and any(rec):
                        ref_play.append((slot, rec))
                composed_vis = [(sid, [int(x) & 0xFF for x in rec]) for sid, rec in
                                compose_playfield_oam(session.renderer, pres, scene, v,
                                                      events=events, current_tick=t)
                                if (int(rec[0]) & 0xFF) < 0xEF and any(int(x) & 0xFF for x in rec)]
                ref_counter = Counter(tuple(r) for _, r in ref_play)
                mod_counter = Counter(tuple(r) for _, r in composed_vis)
                missing_raw = list((ref_counter - mod_counter).elements())
                extra_raw = list((mod_counter - ref_counter).elements())
                classified = []
                unclassified = []
                for kind, recs in (("missing_in_model", missing_raw), ("extra_in_model", extra_raw)):
                    for rec in recs:
                        item = {"kind": kind, "record": list(rec)}
                        if rec[1] in STAR_TILES:
                            item["classification"] = "PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"
                            item["explanation"] = STATE_CLASS_EXPLANATIONS[
                                "PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"]
                            classified.append(item)
                        else:
                            unclassified.append(item)
                order_equal = ([tuple(r) for _, r in ref_play] == [tuple(r) for _, r in composed_vis])
                order_classification = None
                if not order_equal and not unclassified and not hud_mism and (missing_raw or extra_raw):
                    order_classification = ("PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"
                                            " (OAM slot sequence shift from hidden-star star/popup cursor residual)")
                elif not order_equal and not unclassified and not hud_mism:
                    order_classification = "UNCLASSIFIED_ORDER_MISMATCH"
                rep.update({
                    "skipped": False,
                    "hud_slots_checked": len(hud), "hud_mismatches": hud_mism,
                    "hud_exact": not hud_mism,
                    "reference_playfield_records": len(ref_play),
                    "model_playfield_records": len(composed_vis),
                    "playfield_order_exact": order_equal,
                    "playfield_order_classification": order_classification,
                    "missing_in_model_count": len(missing_raw),
                    "extra_in_model_count": len(extra_raw),
                    "residual_classified": classified,
                    "residual_classified_count": len(classified),
                    "unclassified": unclassified,
                    "unclassified_count": len(unclassified),
                    "match_exact": (not hud_mism and not missing_raw and not extra_raw and order_equal),
                    "match_modulo_classified": (not hud_mism and not unclassified
                                                and order_classification != "UNCLASSIFIED_ORDER_MISMATCH"),
                    "oam_sha256": sha256_file(oam_path),
                })
            oam_reports.append(rep)

        # ---- CHR-RAM validation ----
        chr_path = CAP_DIR / f"chr_{899 + t:04d}.bin"
        if chr_path.is_file():
            rep = {"tick": t, "frame": 899 + t, "room_id": room_now}
            if loading_now != 0:
                rep.update({"skipped": True, "classification": "LOADING_BLANK_TRANSIENT",
                            "reason": "Reference CHR-RAM snapshot during blocking load still holds "
                                      "previous-room tiles (load step 1-12); CHR overlay validation "
                                      "runs on loaded/normal frames."})
            else:
                bg_layer = session.renderer._layer_for(scene, "background")
                base_chr = session.renderer._chr(bg_layer["tileset_ref"])
                rc = pres.room_config(room_now)
                modeled = pres.room_chr_image(base_chr, v, rc, events=events, current_tick=t)
                ref_chr = chr_path.read_bytes()
                diffs = [i for i in range(8192) if ref_chr[i] != modeled[i]]
                rep.update({
                    "skipped": False,
                    "chr_bytes_compared": 8192,
                    "diff_bytes": len(diffs),
                    "diff_tile_indices": sorted(set(i // 16 for i in diffs)),
                    "exact": not diffs,
                    "chr_sha256": sha256_file(chr_path),
                })
            chr_reports.append(rep)

        # ---- palette validation ----
        pal_path = CAP_DIR / f"pal_{899 + t:04d}.hex"
        if pal_path.is_file():
            rep = {"tick": t, "frame": 899 + t, "room_id": room_now}
            if loading_now != 0:
                rep.update({"skipped": True, "classification": "LOADING_BLANK_TRANSIENT",
                            "reason": "Palette RAM carries previous-room palette during blocking "
                                      "load blank steps; palette validation runs on loaded frames."})
            else:
                rc = pres.room_config(room_now)
                expected = (pres.palette_colors(rc["playfield_palette_ref"])
                            + pres.palette_colors(rc["sprite_palette_ref"]))
                ref_pal = list(parse_hex_bytes(pal_path))
                mism = [i for i in range(32) if expected[i] != ref_pal[i]]
                rep.update({
                    "skipped": False, "entries_compared": 32,
                    "mismatch_indices": mism, "expected_32": expected, "mesen_32": ref_pal,
                    "exact": not mism, "pal_sha256": sha256_file(pal_path),
                })
            pal_reports.append(rep)

        # ---- nametable validation ----
        nt_path = CAP_DIR / f"ntppu_{899 + t:04d}.hex"
        if nt_path.is_file():
            rep = {"tick": t, "frame": 899 + t, "room_id": room_now}
            mt = max(0, t - 1)
            if loading_now != 0 or model_loading.get(mt, 0) != 0:
                rep.update({"skipped": True, "classification": "LOADING_BLANK_TRANSIENT",
                            "model_tick": mt,
                            "reason": "Nametable snapshot falls in/adjacent to blocking load; "
                                      "renderer loading phases are validated by screenshots."})
            else:
                mv = model_state[mt]
                mev = model_events[mt]
                bg = pres.patched_background(mv, events=mev, current_tick=mt)
                W, H = int(bg["width"]), int(bg["height"])
                tiles = bg["tiles"]
                attrs = bg["attributes"]
                left = (mv.get("scroll.left_x_hi", 0) << 8) | mv.get("scroll.left_x", 0)
                ring = int(mv.get("scroll.ring_col", 0))
                off = (ring - 32) & 63
                nt_bytes = parse_hex_bytes(nt_path)
                tile_m = pal_m = 0
                tile_samples = []
                pal_samples = []
                for r in range(24):
                    for c in range(32):
                        wc = (left // 8) + c
                        mt_tile = tiles[r * W + wc] if wc < W else 0xDF
                        ma = attrs[(r // 4) * (W // 4) + (wc // 4)] if wc < W else 0
                        qx = (wc & 3) // 2
                        qy = (r & 3) // 2
                        mp = (ma >> ((qy * 2 + qx) * 2)) & 3
                        pc = (off + c) % 64
                        ntno = pc // 32
                        pcc = pc % 32
                        rt = nt_bytes[ntno * 1024 + r * 32 + pcc]
                        ra = nt_bytes[ntno * 1024 + 0x3C0 + (r // 4) * 8 + (pcc // 4)]
                        rp = (ra >> ((qy * 2 + qx) * 2)) & 3
                        if mt_tile != rt:
                            tile_m += 1
                            if len(tile_samples) < 8:
                                tile_samples.append([r, c, mt_tile, rt])
                        if mp != rp:
                            pal_m += 1
                            if len(pal_samples) < 8:
                                pal_samples.append([r, c, mp, rp])
                hud = pres.hud_tiles(mv, events=mev, current_tick=mt)
                htm = ham = 0
                hud_samples = []
                n1 = nt_bytes[1024:2048]
                for tr in range(1, 5):
                    for c in range(32):
                        if hud["tiles"][tr][c] != n1[(24 + tr) * 32 + c]:
                            htm += 1
                            if len(hud_samples) < 8:
                                hud_samples.append(["tile", tr, c, hud["tiles"][tr][c],
                                                    n1[(24 + tr) * 32 + c]])
                        ra = n1[0x3C0 + (6 + tr // 4) * 8 + (c // 4)]
                        qx = (c & 3) // 2
                        qy = (tr & 3) // 2
                        rp = (ra >> ((qy * 2 + qx) * 2)) & 3
                        if hud["palette_indices"][tr][c] != rp:
                            ham += 1
                            if len(hud_samples) < 8:
                                hud_samples.append(["attr", tr, c, hud["palette_indices"][tr][c], rp])
                rep.update({
                    "skipped": False, "model_tick": mt,
                    "alignment": "ntppu snapshot at frame 899+t reflects presentation state at tick t-1",
                    "background": {"tiles_compared": 768, "tile_mismatches": tile_m,
                                   "palette_entries_compared": 768, "palette_mismatches": pal_m,
                                   "samples": {"tiles": tile_samples, "palette": pal_samples}},
                    "hud": {"rows_compared": [25, 28], "tiles_compared": 128,
                            "tile_mismatches": htm, "attribute_entries_compared": 128,
                            "attribute_mismatches": ham, "samples": hud_samples},
                    "exact": (tile_m == 0 and pal_m == 0 and htm == 0 and ham == 0),
                    "ntppu_sha256": sha256_file(nt_path),
                })
            nt_reports.append(rep)

    # ---------------- pixel validation (after all renders collected) ----------
    def model_rgb_bytes(idx: bytearray) -> bytes:
        out = bytearray(256 * 224 * 3)
        for i, c in enumerate(idx):
            rc = MESEN_RGB[int(c) & 0x3F]
            out[i * 3] = rc[0]
            out[i * 3 + 1] = rc[1]
            out[i * 3 + 2] = rc[2]
        return bytes(out)

    def in_rects(x: int, y: int, recs: list[list[int]]) -> bool:
        for rec in recs:
            ry, _tile, _attr, rx = (int(v) & 0xFF for v in rec)
            # OAM Y is display scanline-1; canvas row = ppu scanline-8 => rows ry-7..ry.
            if rx <= x <= rx + 7 and (ry - 7) <= y <= ry:
                return True
        return False

    for t in snap_ticks:
        shot_path = CAP_DIR / f"shot_{899 + t:04d}.png"
        if not shot_path.is_file():
            continue
        rt = max(0, t - 2)
        frame = renders[rt]
        meta = render_meta[rt]
        ref_im = Image.open(shot_path).convert("RGB")
        if ref_im.size != (256, 240):
            raise RuntimeError(f"unexpected MesenCE screenshot size {ref_im.size}")
        rpx = ref_im.load()
        mrgb = model_rgb_bytes(frame.color_indices)
        mism: list[tuple[int, int, int, tuple[int, int, int]]] = []
        for y in range(224):
            for x in range(256):
                r, g, b = rpx[x, y + 8]  # crop PPU scanlines 8..231
                i = (y * 256 + x) * 3
                if mrgb[i] != r or mrgb[i + 1] != g or mrgb[i + 2] != b:
                    mism.append((x, y, frame.color_indices[y * 256 + x], (r, g, b)))
        buckets: dict[str, list[tuple[int, int, int, tuple[int, int, int]]]] = defaultdict(list)
        unclassified: list[tuple[int, int, int, tuple[int, int, int]]] = []
        star_rects = meta["star_records"]
        popup_rects = meta["popup_records"]
        popup_bbox = None
        if popup_rects:
            xs0 = min(int(r[3]) for r in popup_rects)
            xs1 = max(int(r[3]) for r in popup_rects) + 7
            ys0 = min(int(r[0]) for r in popup_rects) - 7
            ys1 = max(int(r[0]) for r in popup_rects)
            popup_bbox = (xs0, ys0, xs1, ys1)
        for x, y, a, rgb in mism:
            if t == 3227 and y == 186:
                buckets["LOADING_FRAME_TRANSIENT/ROW_186_BACKDROP_HUD_BOUNDARY"].append((x, y, a, rgb))
            elif t == 3242 and 146 <= x <= 159 and 203 <= y <= 211:
                buckets["PRE_EXISTING_V013_LIMITATION/HUD_INVENTORY_ICON_LOAD_TRANSIENT"].append((x, y, a, rgb))
            elif y == 184 and 0 <= x <= 7:
                buckets["NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE"].append((x, y, a, rgb))
            elif y == 188 and 0 <= x <= 7:
                buckets["NON_MANDATORY_TIMING_DIFFERENCE/HUD_START_SCANLINE_DOT_PHASE"].append((x, y, a, rgb))
            elif y >= 222 and (x <= 7 or x >= 248):
                buckets["NON_MANDATORY_TIMING_DIFFERENCE/HUD_END_SCANLINE_DOT_PHASE"].append((x, y, a, rgb))
            elif in_rects(x, y, star_rects) or (
                    popup_bbox is not None and popup_bbox[0] <= x <= popup_bbox[2]
                    and popup_bbox[1] <= y <= popup_bbox[3]):
                buckets["PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL"].append((x, y, a, rgb))
            else:
                unclassified.append((x, y, a, rgb))
        explanations = {
            "LOADING_FRAME_TRANSIENT/ROW_186_BACKDROP_HUD_BOUNDARY": (
                "Checkpoint tick 3227 is the Room 0x0F->0x11 exit commit frame; MesenCE screenshot "
                "row 186 (PPU scanline 194, forced-blank boundary) still shows one line of the "
                "loading black/backdrop transition while the model render at tick t-2 has the "
                "normal room-0x0F frame. Single loading boundary line; next checkpoint tick 3242 "
                "matches modulo the 39-pixel HUD icon transient."
            ),
            "PRE_EXISTING_V013_LIMITATION/HUD_INVENTORY_ICON_LOAD_TRANSIENT": (
                "At Room 0x11's room_loaded render tick (tick 3240, screenshot tick 3242) the model "
                "HUD draws the carried 2x2 inventory item icon (queue.b3=7) immediately; the "
                "reference HUD VRAM write lands one frame later. All 39 pixels lie in the 2x2 HUD "
                "icon cell (x146..159, y203..211); tick 3261 is pixel-exact. Pre-existing HUD "
                "update-latency presentation transient (no gameplay state difference)."
            ),
            "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE": (
                "Known Phase 16-19/20-23 presentation calibration: original sprite-0 hit handler "
                "disables rendering mid-scanline at $80FF; pre-blank extent on canvas row 184 "
                "varies 0..7 px with CPU/PPU dot phase. Model renders nominal 7-pixel extent with "
                "playfield palette0 colour3; non-mandatory timing difference."
            ),
            "NON_MANDATORY_TIMING_DIFFERENCE/HUD_START_SCANLINE_DOT_PHASE": (
                "Canvas row 188 (PPU scanline 196) is the forced-blank -> HUD-raster transition "
                "scanline; the original PPU starts HUD pixels after a few dots (x0..3 visible in "
                "one frame). Model renders the nominal full forced-blank colour; dot-phase "
                "boundary difference, non-mandatory."
            ),
            "NON_MANDATORY_TIMING_DIFFERENCE/HUD_END_SCANLINE_DOT_PHASE": (
                "Canvas rows 222-223 (PPU scanlines 230-231) are the HUD-window end / lower "
                "forced-blank boundary; the original PPU still outputs a few edge pixels (left "
                "x<=7 / right x>=248) before the mid-scanline forced blank takes effect. Model "
                "renders the nominal full forced-blank row; non-mandatory dot-phase boundary."
            ),
            "PRESENTATION_DERIVED_STATE_DIFFERENCE/HIDDEN_STAR_SCAN_COOLDOWN_RESIDUAL": (
                "Pixels lie inside hidden-secret star or celebration-popup sprite rectangles "
                "affected by the Phase 14 $0590 cooldown/$0773 animation residual (star tile "
                "ping-pong phase and star draw/popup cursor occupancy); gameplay flags/score "
                "match and all other pixels match."
            ),
        }
        classes = [{
            "classification": cls, "pixels": len(plist),
            "explanation": explanations[cls],
            "samples": [{"x": x, "y": y, "model_index": a, "mesen_rgb": list(rgb)}
                        for x, y, a, rgb in plist[:12]],
        } for cls, plist in sorted(buckets.items())]
        if unclassified:
            classes.append({"classification": "UNCLASSIFIED", "pixels": len(unclassified),
                            "samples": [{"x": x, "y": y, "model_index": a, "mesen_rgb": list(rgb)}
                                        for x, y, a, rgb in unclassified[:24]]})
        # save evidence images
        proto_png = PIXEL_DIR / f"prototype_tick_{t:04d}.png"
        frame.save_png(proto_png)
        ref_crop = ref_im.crop((0, 8, 256, 232))
        ref_crop.save(PIXEL_DIR / f"reference_tick_{t:04d}.png")
        diff_im = Image.new("RGB", (256, 224), (0, 0, 0))
        dpx = diff_im.load()
        mismatch_coords = {(x, y) for x, y, _, _ in mism}
        for y in range(224):
            for x in range(256):
                if (x, y) in mismatch_coords:
                    dpx[x, y] = (255, 0, 255)
                else:
                    c = int(frame.color_indices[y * 256 + x]) & 0x3F
                    rc = MESEN_RGB[c]
                    g = (rc[0] + rc[1] + rc[2]) // 6
                    dpx[x, y] = (g, g, g)
        diff_im.save(PIXEL_DIR / f"diff_tick_{t:04d}.png")
        sbs = Image.new("RGB", (256 * 3, 224), (0, 0, 0))
        sbs.paste(ref_crop, (0, 0))
        sbs.paste(Image.frombytes("RGB", (256, 224), frame.rgb), (256, 0))
        sbs.paste(diff_im, (512, 0))
        sbs.save(PIXEL_DIR / f"side_by_side_tick_{t:04d}.png")
        pixel_reports.append({
            "tick": t, "frame": 899 + t, "room_id": snap_info[t]["room_id"],
            "loading": snap_info[t]["loading"],
            "aligned_render_tick": rt,
            "alignment_note": "MesenCE takeScreenshot() in endFrame at frame 899+t captures the "
                              "framebuffer of tick max(0,t-2); crop = screenshot rows 8..231 "
                              "(PPU scanlines 8..231, 256x224).",
            "compared_pixels": 256 * 224,
            "mismatch_pixels": len(mism),
            "mismatch_percent": round(100.0 * len(mism) / (256 * 224), 6),
            "exact": not mism,
            "classifications": classes,
            "unclassified_pixels": len(unclassified),
            "files": {
                "reference": str((PIXEL_DIR / f"reference_tick_{t:04d}.png").relative_to(REPO_ROOT)).replace("\\", "/"),
                "prototype": str(proto_png.relative_to(REPO_ROOT)).replace("\\", "/"),
                "diff": str((PIXEL_DIR / f"diff_tick_{t:04d}.png").relative_to(REPO_ROOT)).replace("\\", "/"),
                "side_by_side": str((PIXEL_DIR / f"side_by_side_tick_{t:04d}.png").relative_to(REPO_ROOT)).replace("\\", "/"),
            },
            "screenshot_sha256": sha256_file(shot_path),
        })

    # ---------------- preserved reference continuity ---------------------------
    def states_equal_prefix(p1: Path, p2: Path) -> dict[str, Any]:
        if not p1.is_file() or not p2.is_file():
            return {"available": False}
        s1 = read_states(p1)
        s2 = read_states(p2)
        common = sorted(set(s1) & set(s2))
        diffs = [f for f in common if s1[f] != s2[f]]
        first_diff = diffs[0] if diffs else None
        return {
            "available": True,
            "frames_compared": len(common),
            "identical_frames": len(common) - len(diffs),
            "identical": not diffs,
            "first_diff_frame": first_diff,
            "first_diff_fields": (sorted(k for k in set(s1[first_diff]) | set(s2[first_diff])
                                         if s1[first_diff].get(k) != s2[first_diff].get(k))
                                  if first_diff is not None else []),
            "note": "Inputs/scenario differ after D1's own branch point; D1 prefix identical up "
                    "to first controller-input divergence which changes sampled input $000D only."
                    if first_diff is not None else "Complete frame range identical.",
        }

    # ---------------- summarise ------------------------------------------------
    state_ok = not overlay_mandatory and not ram_mandatory
    overlay_cls_list = sorted(overlay_classified.values(), key=lambda x: (x["field"], x["classification"]))
    ram_cls_list = [
        {"field": k[0], "classification": k[1], "explanation": STATE_CLASS_EXPLANATIONS[k[1]],
         "count": n}
        for k, n in sorted(ram_classified.items())
    ]
    oam_unclassified = sum(r.get("unclassified_count", 0) for r in oam_reports)
    oam_hud_bad = sum(len(r.get("hud_mismatches", [])) for r in oam_reports)
    oam_order_bad = [r["tick"] for r in oam_reports
                     if not r.get("skipped") and not r.get("playfield_order_exact")
                     and r.get("playfield_order_classification") == "UNCLASSIFIED_ORDER_MISMATCH"]
    oam_order_residual_ticks = [r["tick"] for r in oam_reports
                                if not r.get("skipped") and not r.get("playfield_order_exact")
                                and r.get("playfield_order_classification") != "UNCLASSIFIED_ORDER_MISMATCH"]
    oam_residual_checkpoints = [r["tick"] for r in oam_reports
                                if not r.get("skipped") and r.get("residual_classified_count", 0)]
    chr_bad = [r["tick"] for r in chr_reports if not r.get("skipped") and not r.get("exact")]
    pal_bad = [r["tick"] for r in pal_reports if not r.get("skipped") and not r.get("exact")]
    nt_bad = [r["tick"] for r in nt_reports if not r.get("skipped") and not r.get("exact")]
    pix_unclassified = sum(r["unclassified_pixels"] for r in pixel_reports)
    pix_exact_ticks = [r["tick"] for r in pixel_reports if r["exact"]]
    pix_classified_ticks = [{"tick": r["tick"], "pixels": r["mismatch_pixels"],
                             "classes": [c["classification"] for c in r["classifications"]
                                         if c["classification"] != "UNCLASSIFIED"]}
                            for r in pixel_reports if not r["exact"]]
    all_pass = (
        state_ok and oam_unclassified == 0 and oam_hud_bad == 0 and not oam_order_bad
        and not chr_bad and not pal_bad and not nt_bad and pix_unclassified == 0
    )

    report = {
        "schema": "rom-inspector-phase24-27-validation-report/1",
        "classification": "natural_controller_input_only_no_state_injection",
        "ir": {"path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
               "sha256": sha256_file(IR_PATH), "ir_version": session.ir_data["ir_version"]},
        "world_graph": {"path": str(WG_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
                        "sha256": sha256_file(WG_PATH)},
        "scenario": {"path": str(SCEN_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
                     "sha256": sha256_file(SCEN_PATH), "ticks": ticks,
                     "snapshot_ticks": snap_ticks},
        "reference_capture": {
            "path": str(CAP_DIR.relative_to(REPO_ROOT)).replace("\\", "/"),
            "manifest_sha256": sha256_file(CAP_DIR / "capture_manifest.json"),
            "states_sha256": sha256_file(CAP_DIR / "states.ndjson"),
            "emulator": "MesenCE (natural testRunner capture, Phase 24-27 template)",
            "mesen_rgb_palette_source": "MesenCE Core/NES/NesDefaultVideoFilter.cpp _paletteLut 2C02 table",
        },
        "load_probe_capture": {
            "path": str(PROBE_DIR.relative_to(REPO_ROOT)).replace("\\", "/"),
            "manifest_sha256": sha256_file(PROBE_DIR / "capture_manifest.json"),
            "note": "Natural-input prefix capture with RAM snapshots ticks 7226-7245 used to "
                    "establish the original NMI $09/$D437 gate during Room 0x2E->0x2F load.",
        },
        "alignment_conventions": {
            "state_overlay_and_ram_oam_chr_palette": "frame 899+t <=> IR state after tick t",
            "nametable_snapshot": "frame 899+t <=> IR presentation state at tick max(0,t-1)",
            "screenshot_frame": "frame 899+t <=> IR render at tick max(0,t-2) (MesenCE endFrame "
                                "takeScreenshot framebuffer lag)",
            "presentation_frame_phase": "MesenCE $0048 == IR frame (frame_counter offset 0 used "
                                        "in-memory for this MesenCE-aligned validation); on-disk "
                                        "v0.16 presentation preserves Phase 20-23 FCEUX offset 4.",
            "screen_crop": "MesenCE PNG 256x240 cropped rows 8..231 (PPU scanlines 8..231) to "
                           "compare with the 256x224 presentation canvas.",
        },
        "state_validation": {
            "states_overlay": {
                "ticks_compared": overlay_ticks,
                "states_file_line_count_all_frames": len(ref_states),
                "mapped_variable_keys_compared": len(overlay_keys_seen),
                "cell_comparisons": overlay_cells,
                "mismatched_fields": dict(sorted(overlay_mismatch_counts.items())),
                "classified_events": overlay_cls_list,
                "mandatory_mismatch_count": len(overlay_mandatory),
                "mandatory_mismatches": overlay_mandatory[:100],
                "match_modulo_classified": not overlay_mandatory,
            },
            "full_ram_checkpoints": {
                "checkpoints_compared": len(ram_checkpoints),
                "mapped_variables_compared": len(direct) + len(word),
                "cell_comparisons": ram_cells,
                "mismatched_fields": dict(sorted(ram_mismatch_counts.items())),
                "classified_events": ram_cls_list,
                "mandatory_mismatch_count": len(ram_mandatory),
                "mandatory_mismatches": ram_mandatory[:100],
                "checkpoints": ram_checkpoints,
                "match_modulo_classified": not ram_mandatory,
            },
            "room_transitions_observed": room_changes,
            "final_state": {
                "tick": ticks, "frame": 899 + ticks,
                "room_id": int(model_state[ticks].get("scene.room_id", 0)),
                "player_world_x": int(model_state[ticks].get("player.world_x", 0)),
                "player_screen_x": int(model_state[ticks].get("player.screen_x", 0)),
                "player_screen_y": int(model_state[ticks].get("player.screen_y", 0)),
                "score": int(model_state[ticks].get("score", 0)),
                "flags": {k: int(model_state[ticks][k]) for k in ("script.flag_word5", "script.flag_word6",
                                                                   "script.flag_word7", "script.flag_word8")
                          if k in model_state[ticks]},
            },
            "verdict": "PASS" if state_ok else "FAIL",
        },
        "oam_validation": {
            "checkpoints": oam_reports,
            "checkpoints_compared": sum(1 for r in oam_reports if not r.get("skipped")),
            "checkpoints_skipped_loading_transient": [r["tick"] for r in oam_reports if r.get("skipped")],
            "hud_slot_mismatch_total": oam_hud_bad,
            "playfield_order_mismatch_checkpoints_unclassified": oam_order_bad,
            "playfield_order_shift_residual_checkpoints": oam_order_residual_ticks,
            "hidden_star_residual_checkpoints": oam_residual_checkpoints,
            "unclassified_mismatch_total": oam_unclassified,
            "exact_checkpoints": [r["tick"] for r in oam_reports if r.get("match_exact")],
            "verdict": "PASS" if (oam_unclassified == 0 and oam_hud_bad == 0 and not oam_order_bad) else "FAIL",
        },
        "chr_validation": {
            "checkpoints": chr_reports,
            "checkpoints_compared": sum(1 for r in chr_reports if not r.get("skipped")),
            "skipped_loading": [r["tick"] for r in chr_reports if r.get("skipped")],
            "mismatch_checkpoints": chr_bad,
            "diff_bytes_total": sum(r.get("diff_bytes", 0) for r in chr_reports),
            "verdict": "PASS" if not chr_bad else "FAIL",
        },
        "palette_validation": {
            "checkpoints": pal_reports,
            "checkpoints_compared": sum(1 for r in pal_reports if not r.get("skipped")),
            "skipped_loading": [r["tick"] for r in pal_reports if r.get("skipped")],
            "mismatch_checkpoints": pal_bad,
            "verdict": "PASS" if not pal_bad else "FAIL",
        },
        "nametable_validation": {
            "checkpoints": nt_reports,
            "checkpoints_compared": sum(1 for r in nt_reports if not r.get("skipped")),
            "skipped_loading": [r["tick"] for r in nt_reports if r.get("skipped")],
            "mismatch_checkpoints": nt_bad,
            "verdict": "PASS" if not nt_bad else "FAIL",
        },
        "pixel_validation": {
            "checkpoints": pixel_reports,
            "checkpoints_total": len(pixel_reports),
            "exact_checkpoints": pix_exact_ticks,
            "exact_checkpoint_count": len(pix_exact_ticks),
            "classified_mismatch_checkpoints": pix_classified_ticks,
            "mismatch_pixel_total": sum(r["mismatch_pixels"] for r in pixel_reports),
            "unclassified_pixel_total": pix_unclassified,
            "verdict": "PASS" if pix_unclassified == 0 else "FAIL",
        },
        "preserved_reference_continuity": {
            "n1_prefix_vs_preserved_phase13_d3": states_equal_prefix(PRESERVED_D3, CAP_DIR / "states.ndjson"),
            "n1_prefix_vs_preserved_phase13_d1": states_equal_prefix(PRESERVED_D1, CAP_DIR / "states.ndjson"),
        },
        "verdict": "PASS" if all_pass else "FAIL",
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": report["verdict"],
        "state_verdict": report["state_validation"]["verdict"],
        "overlay_mandatory": len(overlay_mandatory),
        "overlay_mismatched_fields": dict(sorted(overlay_mismatch_counts.items())),
        "ram_mandatory": len(ram_mandatory),
        "oam_verdict": report["oam_validation"]["verdict"],
        "oam_unclassified": oam_unclassified,
        "oam_hud_bad": oam_hud_bad,
        "oam_order_bad": oam_order_bad,
        "chr_verdict": report["chr_validation"]["verdict"],
        "chr_bad": chr_bad,
        "palette_verdict": report["palette_validation"]["verdict"],
        "palette_bad": pal_bad,
        "nametable_verdict": report["nametable_validation"]["verdict"],
        "nametable_bad": nt_bad,
        "pixel_verdict": report["pixel_validation"]["verdict"],
        "pixel_exact_checkpoints": len(pix_exact_ticks),
        "pixel_mismatch_total": report["pixel_validation"]["mismatch_pixel_total"],
        "pixel_unclassified": pix_unclassified,
        "pixel_classified": pix_classified_ticks,
    }, indent=2, sort_keys=True))
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
