"""Build Phase 20-23 human/machine evidence summaries (meter HUD, scanline-192,
presentation evidence index, room selection rationale)."""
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

from game_ir.presentation import Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR_PATH = PKG / "game_ir.json"
SCEN_DIR = PKG / "scenarios"
COMP_DIR = PKG / "evidence/comparison"
OUT_METER = COMP_DIR / "meter_hud_summary.json"
OUT_RASTER = PKG / "evidence/ppu_write_trace/raster_analysis.json"
OUT_INDEX = PKG / "evidence/presentation_evidence_index.json"
OUT_ROOMS = PKG / "evidence/room_selection.json"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def scenario_actions(name: str) -> dict[int, set[str]]:
    doc = json.loads((SCEN_DIR / name).read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


def build_meter_summary(ir: dict[str, Any]) -> dict[str, Any]:
    mh = ir["presentation"]["meter_hud"]
    scenarios = {}
    for name in ("s6_meter_hud.json", "m1_room0e_room0d.json", "m2_room0e_meter.json"):
        doc = json.loads((SCEN_DIR / name).read_text(encoding="utf-8"))
        sid = doc["scenario_id"]
        acts = scenario_actions(name)
        ticks = int(doc["ticks"])
        s = Room0Session(IR_PATH, key_bindings={})
        redraw = []
        restore = []
        phases: list[dict[str, Any]] = []
        active_phase = None
        meter_sounds = []
        for t in range(0, ticks + 1):
            if t > 0:
                s.step(acts.get(t, set()))
            v = s.engine.vars
            for ev in s.engine.events:
                if int(ev.get("tick", -1)) != t:
                    continue
                if ev.get("event") == mh["events"]["redraw_event"]:
                    redraw.append({"tick": t, "values": ev.get("values", {}),
                                   "meter": {k: int(v.get(k, 0)) for k in
                                             ("meter.value", "meter.display", "meter.timer", "player.mode")}})
                if ev.get("event") == mh["events"]["restore_event"]:
                    restore.append({"tick": t, "values": ev.get("values", {}),
                                    "meter": {k: int(v.get(k, 0)) for k in
                                              ("meter.value", "meter.display", "meter.timer", "player.mode")}})
                if ev.get("type") == "sound" and int(ev.get("sfx_id", -1)) == 19:
                    meter_sounds.append(t)
            # track active HUD presentation phase by replaying presentation event state
            active = s.presentation.meter_active(s.engine.events, t)
            if active and active_phase is None:
                active_phase = {
                    "start_tick": t, "end_tick": None,
                    "redraw_tick": max((r["tick"] for r in redraw if r["tick"] <= t), default=None),
                    "start_meter": {k: int(v.get(k, 0)) for k in
                                    ("meter.value", "meter.display", "meter.timer")},
                    "max_value": int(v.get("meter.value", 0)), "max_display": int(v.get("meter.display", 0)),
                    "hud_oam_active_sample": s.presentation.hud_oam_slots(v, events=s.engine.events, current_tick=t),
                    "vram_column_tiles": {
                        str(col): [int(x) for x in mh["vram_updates"]["active"][i]["values"]]
                        for i, col in enumerate(c["col"] for c in mh["vram_updates"]["active"])
                    },
                    "hud_tiles_sample_row1_4_cols14_17": {
                        "col14": [int(s.presentation.hud_tiles(
                            v, events=s.engine.events, current_tick=t)["tiles"][r][14]) for r in (1, 2, 3, 4)],
                        "col17": [int(s.presentation.hud_tiles(
                            v, events=s.engine.events, current_tick=t)["tiles"][r][17]) for r in (1, 2, 3, 4)],
                    },
                }
            if not active and active_phase is not None:
                active_phase["end_tick"] = t - 1
                phases.append(active_phase)
                active_phase = None
            if active and active_phase is not None:
                active_phase["max_value"] = max(active_phase["max_value"], int(v.get("meter.value", 0)))
                active_phase["max_display"] = max(active_phase["max_display"], int(v.get("meter.display", 0)))
        if active_phase is not None:
            active_phase["end_tick"] = ticks
            phases.append(active_phase)
        # HUD OAM active vs inventory difference at first active phase
        oam_diff_sample = None
        if phases:
            t0 = phases[0]["start_tick"]
            # recover vars at t0 by restarting replay to t0 (no render)
            s2 = Room0Session(IR_PATH, key_bindings={})
            for tt in range(1, t0 + 1):
                s2.step(acts.get(tt, set()))
            vv = s2.engine.vars
            active_slots = s2.presentation.meter_oam_slots(vv)
            inv_slots = s2.presentation.inventory_oam_slots(vv)
            oam_diff_sample = {
                "tick": t0,
                "slots2_17_active": {str(k): active_slots[k] for k in range(2, 18) if k in active_slots},
                "slots2_17_inventory": {str(k): inv_slots[k] for k in range(2, 18) if k in inv_slots},
                "changed_slots": [k for k in range(2, 18)
                                  if active_slots.get(k) != inv_slots.get(k)],
            }
        scenarios[sid] = {
            "ticks": ticks,
            "scenario_path": str((SCEN_DIR / name).relative_to(REPO_ROOT)).replace("\\", "/"),
            "natural_reference_capture": str((PKG / "evidence/fceux_reference" / sid).relative_to(REPO_ROOT)).replace("\\", "/"),
            "differential_report": str((COMP_DIR / f"{sid}.json").relative_to(REPO_ROOT)).replace("\\", "/"),
            "redraw_events": redraw[:40],
            "restore_events": restore[:40],
            "meter_sfx19_ticks": meter_sounds[:60],
            "active_phases": [
                {k: v for k, v in ph.items() if k not in ("vram_column_tiles", "hud_tiles_sample_row1_4_cols14_17")}
                for ph in phases
            ],
            "vram_column_tiles_active": mh["vram_updates"]["active"],
            "vram_column_tiles_restore": mh["vram_updates"]["restore"],
            "oam_slots2_17_diff_sample": oam_diff_sample,
        }
    return {
        "schema": "rom-inspector-phase20-23-meter-hud-summary/1",
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "meter_hud_config": mh,
        "rom_evidence": {
            "routines": [
                "bank1?/$F2CD-$F374: $F2CD meter OAM base layout (OAM slots 2-17) + $D2F5/$D2FD vertical-increment VRAM packets; $F328 mode==0 sets meter value/timer and calls $F2CD; $F374 per-frame meter tick advances display toward value with SFX19, sets $B5=8 on increments, counts timer, and calls $F3AC on expiry when mode==0.",
                "fixed:$C01A-$C0AE: per-frame HUD OAM routine dispatches to $C042 inventory icons when ($F5|$AA)==0, else $C13F animated meter bottom row (slots 11-16 x = x_base + (display>>1), display>=0x40 frame&0x10 attr flash slots 3-8).",
                "fixed:$C100-$C126: clamps inventory HUD sprite slots 2-5 (x<0x54 -> 0x14) and 14-17 (x>=0xA0 -> 0x14).",
                "bank0:$84E0/$8515 room-load HUD calls: $C042 then $F2CD when $F5 != 0.",
            ],
            "state_vars": {"meter.value": "$F3", "meter.display": "$F4", "meter.timer": "$F5", "player.mode": "$AA"},
            "classification": "Combination: gameplay/combat state ($F3/$F4/$F5/$AA and collision-by-object trigger) owned by Engine; OAM slots 2-17 layout/animation, VRAM column streams, HUD restore and inventory suppression are presentation derived from authoritative state/events.",
        },
        "natural_room0_trigger": {
            "description": "Room 0 room-script stream entries $F4E1 at world_x=408 and world_x=440, screen_y=88 (meter_bonus_object) are naturally reachable; scenario s6_meter_hud adds a natural jump near x=408 that overlaps the first object at tick 524 (value +2), followed by +2 increments and timer expiry/restore.",
            "scenario": "s6_meter_hud.json",
            "no_ram_injection": True,
        },
        "scenarios": scenarios,
    }


def build_raster_analysis() -> dict[str, Any]:
    spans: dict[str, dict[str, Any]] = defaultdict(lambda: {"observed_extents": set(), "ticks": []})
    summary = json.loads((COMP_DIR / "summary.json").read_text(encoding="utf-8"))
    total_checkpoints = 0
    exact_checkpoints = 0
    classified_only = 0
    transition_mismatch_total = 0
    room_of_tick: dict[tuple[str, int], int] = {}
    for sid in summary["scenarios"]:
        rep = json.loads((COMP_DIR / f"{sid}.json").read_text(encoding="utf-8"))
        for p in rep["pixel_comparison"]:
            total_checkpoints += 1
            if p.get("exact"):
                exact_checkpoints += 1
            room = int(p.get("room_id", 0))
            room_of_tick[(sid, int(p["tick"]))] = room
            classes = p.get("classifications") or []
            trans = [c for c in classes if c["classification"] == "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE"]
            non_trans = [c for c in classes if c["classification"] != "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE"]
            if trans:
                c = trans[0]
                k = 7 - int(c["pixels"])
                key = f"room_{room}"
                spans[key]["observed_extents"].add(k)
                spans[key]["ticks"].append({"scenario": sid, "tick": int(p["tick"]), "pre_blank_pixels": k,
                                            "prototype_pre_color": c.get("pre_blank_color"),
                                            "backdrop_color": c.get("backdrop_color")})
                transition_mismatch_total += int(c["pixels"])
            if not non_trans and (p.get("mismatch_pixels", 0) == 0 or trans):
                if p.get("mismatch_pixels", 0) > 0:
                    classified_only += 1
    out_spans = {}
    for key, v in sorted(spans.items()):
        out_spans[key] = {
            "observed_pre_blank_pixel_extents": sorted(v["observed_extents"]),
            "min": min(v["observed_extents"]), "max": max(v["observed_extents"]),
            "sample_observations": v["ticks"][:12],
            "observation_count": len(v["ticks"]),
        }
    return {
        "schema": "rom-inspector-phase20-23-raster-analysis/1",
        "question": "Remaining sprite-0 scanline-192 transition difference (up to 7 pixels).",
        "rom_and_trace_context": {
            "rom_path": "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes",
            "rom_sha256": "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
            "handler": "bank8:$80E7-$82A7 waits for sprite-0 hit flag via BIT $2002/V then disables background mid-scanline at $80FF ($2001=0), writes HUD palette/nametable preset, builds HUD OAM calls, then restores rendering.",
            "phase16_19_reference_analysis": str((REPO_ROOT / "output/semantic-model-v2/phase-16-19/evidence/ppu_write_trace/raster_analysis.json").relative_to(REPO_ROOT)).replace("\\", "/"),
            "reference_ppu_trace": str((REPO_ROOT / "output/semantic-model-v2/phase-16-19/evidence/ppu_write_trace/ppu_register_writes_frames895_910.txt").relative_to(REPO_ROOT)).replace("\\", "/"),
        },
        "finding": {
            "cause": "CPU polling-loop / PPU dot phase at the sprite-0 hit and mid-scanline $2001 blank write; the number of playfield background pixels drawn before blank on PPU scanline 192 varies 0..7 with boot/frame phase and differs by emulator boot phase (FCEUX vs MesenCE).",
            "model_approximation": "Renderer draws the nominal deterministic 7-pixel pre-blank extent x=1..7 with the room playfield palette0 colour3 (Room 0 $06; Rooms 0x0E/0x0D/0x0F $0D), x=0 sprite-0 pixel color $0D, remainder of row = room backdrop (RAM $DB).",
            "why_cycle_exact_not_implemented": (
                "Exact extent requires cycle-level CPU-poll/PPU-dot alignment (sub-scanline pipeline phase) and "
                "would introduce cycle-accurate CPU/PPU emulation, explicitly out of scope unless necessary; "
                "the residual is non-mandatory (<=7 pixels on one scanline per frame, all other pixels and "
                "all gameplay/presentation state exact or state-classified), and current renderer stays deterministic."
            ),
            "classification": "NON_MANDATORY_TIMING_DIFFERENCE/SPRITE0_DOT_PHASE",
        },
        "observed_fceux_spans": out_spans,
        "quantitative": {
            "total_pixel_checkpoints": total_checkpoints,
            "exact_checkpoints": exact_checkpoints,
            "transition_only_classified_checkpoints": classified_only,
            "transition_mismatch_pixels_surviving_in_total": transition_mismatch_total,
        },
    }


def build_room_selection(ir: dict[str, Any]) -> dict[str, Any]:
    scenes = {int(s["room_id"]): s for s in ir["scenes"] if "room_id" in s}
    trans = {}
    for rid, s in sorted(scenes.items()):
        targets = []
        for kind in ("exit_lists", "scene_transitions"):
            spec = s.get(kind) or {}
            if kind == "exit_lists":
                for ek, v in spec.items():
                    for rec in v.get("records", []):
                        if rec.get("modeled") and rec.get("target_room") is not None:
                            targets.append({"kind": f"exit_{ek}", "target_room": int(rec["target_room"]),
                                            "target_scene": rec.get("target_scene")})
            elif isinstance(spec, list):
                for tr in spec:
                    if tr.get("target_room") is not None:
                        targets.append({"kind": "scene_transition", "target_room": int(tr["target_room"])})
        trans[rid] = targets
    # reachable from room 0 using modeled transitions only (BFS)
    reachable = {0}
    frontier = [0]
    while frontier:
        cur = frontier.pop()
        for t in trans.get(cur, []):
            tr = t["target_room"]
            if tr in scenes and tr not in reachable:
                reachable.add(tr)
                frontier.append(tr)
    selected = [14, 13, 15]
    return {
        "schema": "rom-inspector-phase20-23-room-selection/1",
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "reachable_closed_set_from_room0_via_modeled_transitions": sorted(reachable),
        "scenes_with_semantic_model": sorted(scenes),
        "modeled_transitions_by_room": {
            str(k): sorted({t["target_room"] for t in v}) for k, v in trans.items()
        },
        "selected_additional_rooms": [
            {"room_id": 14, "hex": "0x0E", "scene_id": "room_0e",
             "criteria": ["first natural Room 0->0x0E exit and hub connecting 0x0D/0x0F",
                          "different palette/backdrop ($2C), 78-block map with scrolling",
                          "OAM priority pass ($B8A3 threshold208), T02 oscillating meter objects (RNG-driven), region effect $AE0B-$AEEB, hidden secret stars, T13 collectibles/dynamic HUD item CHR tiles, door-like loading transitions"],
             "reference_scenarios": ["m1_room0e_room0d", "m2_room0e_meter", "m4_loading_transitions"]},
            {"room_id": 13, "hex": "0x0D", "scene_id": "room_13",
             "criteria": ["natural 0x0E->0x0D transition; 69-block map",
                          "OAM priority pass ($B8A3 threshold208), T02 oscillating objects + moving meter platform handler6 with state/RNG",
                          "hidden secret star, region-visible effect + T13 items; validates loading/revisit and meter during Room0x0D"],
             "reference_scenarios": ["m1_room0e_room0d", "m2_room0e_meter"]},
            {"room_id": 15, "hex": "0x0F", "scene_id": "room_15",
             "criteria": ["natural 0x0E->0x0F transition; 85-block map",
                          "vertical lift object ($9DDC-$9FED) chain tiles, bouncing T02 meter object, oam_priority_pass threshold214, T13/pickup/secret trigger, no-hidden-star room; exercises exit-load top transition"],
             "reference_scenarios": ["m2_room0e_meter", "m3_room0f_lift"]},
        ],
        "not_selected": {
            "room_ids": [17, 45, 46, 47],
            "reason": "Semantic scenes exist (0x11/0x2D/0x2E/0x2F) but none is reachable from Room 0 through modeled transitions in the v0.14 world graph; their presentation remains legacy fallback and out of Phase 20-23 scope.",
        },
        "diversity_matrix": {
            "room_0": {"palette": "room0_bg / NMI sprite palette", "hud": "inventory + dynamic meter HUD (s6)", "dynamic": "door patches, fc11 popup, T13 key, meter_bonus, ambient_b8c5", "priority_pass": False},
            "room_14": {"palette": "room0e_bg/room0e_sprites backdrop0x2C", "hud": "inventory/meter shared HUD, dynamic T13 item CHR", "dynamic": "T02 h0 oscillating, h2/h3 toggles, ambient_b8c5, region $AE0B, T13 item tiles, priority pass", "priority_pass": "oam_priority_pass threshold208 order8"},
            "room_13": {"palette": "room13_bg/room13_sprites backdrop0x2C", "hud": "shared HUD", "dynamic": "T02 h0 oscillating + h6 moving meter platform, h2/h3, ambient_b8c5, collectibles/secret star, priority pass", "priority_pass": "oam_priority_pass threshold208 order7"},
            "room_15": {"palette": "room15_bg/room15_sprites backdrop0x2C", "hud": "shared HUD", "dynamic": "vertical lift chain, T02 h0 oscillating + h8 bouncing, ambient_bank14 snow gate, secret_trigger, priority pass", "priority_pass": "oam_priority_pass threshold214 order1"},
        },
    }


def build_evidence_index() -> dict[str, Any]:
    items = [
        {"id": "E20-01", "kind": "DISASSEMBLY", "description": "Dynamic energy-meter HUD routines $F2CD/$F328/$F374/$F3AC, HUD OAM $C01A/$C042/$C13F/$C100 and room-load $84E0/$8515 callers; meter vars $F3/$F4/$F5 and player.mode $AA.",
         "refs": ["tools/game_ir/build_phase20_23_ir.py", "reconstructed/meter_hud/meter_hud.json", "evidence/comparison/meter_hud_summary.json"]},
        {"id": "E20-02", "kind": "FCEUX_NATURAL_CAPTURE", "description": "Natural-input FCEUX captures s6_meter_hud (Room 0 meter trigger via jump at x~408), m1/m2 (Room0x0E/0x0D meter + transitions), m3 (Room0x0F lift), m4 (dense loading transitions) with RAM/OAM/NT/palette/screenshots.",
         "refs": ["evidence/fceux_reference/", "scenarios/", "evidence/comparison/summary.json"]},
        {"id": "E20-03", "kind": "DIFFERENTIAL_VALIDATION", "description": "Phase 20-23 differential validation across 11 scenarios (s0-s6,m1-m4), mapped state + OAM/HUD/NT/palette/pixels with classified discrepancies; 0 mandatory mismatches, 0 unclassified pixels.",
         "refs": ["tools/game_ir/phase20_23_validate.py", "evidence/comparison/summary.json", "evidence/comparison/*.json"]},
        {"id": "E20-04", "kind": "ALIGNED_REFERENCE", "description": "Preserved Phase 12 MesenCE Scenario A/B natural references confirm model state equals aligned reference for 164 mapped overlay keys each tick and all 757 mapped variables at 68/63 full-RAM checkpoints (only documented load-transient/cursor differences); FCEUX long-scenario divergence classified as boot-phase RNG/ambient phase (A) and one-frame load-resume timing (B).",
         "refs": ["tools/game_ir/phase20_23_validate_mesen_aligned.py", "evidence/comparison/mesen_aligned_state_validation.json"]},
        {"id": "E20-05", "kind": "REAL_WINDOW_OS_INPUT", "description": "Genuine desktop SDL window driven through user32.keybd_event adaptive state-log scheduling: move, jump, key pickup, HUD key icon movement, door use, door patch updates/score, Room0->0x0E transition, restart, clean exit.",
         "refs": ["evidence/real_window/real_window_result.json", "evidence/real_window/state_log.ndjson", "evidence/real_window/input_log.ndjson", "evidence/real_window/*.png"]},
        {"id": "E20-06", "kind": "RASTER_TIMING_ANALYSIS", "description": "Scanline-192 sprite-0 transition nominal 7-pixel approximation justified; observed FCEUX pre-blank extents 0..7 documented per room; deterministic renderer retained without cycle-accurate CPU/PPU.",
         "refs": ["evidence/ppu_write_trace/raster_analysis.json", "output/semantic-model-v2/phase-16-19/evidence/ppu_write_trace/raster_analysis.json"]},
        {"id": "E21-01", "kind": "ROOM_SELECTION", "description": "Selected Rooms 0x0E(14),0x0D(13),0x0F(15): reachable closed set {0,14,13,15}, diversity of palette/priority pass/T02/region effect/lift/ambient snow/HUD dynamic CHR.",
         "refs": ["evidence/room_selection.json", "output/semantic-model-v2/phase-20-23/game_ir.json#presentation.rooms"]},
        {"id": "E21-02", "kind": "STATIC_AND_DYNAMIC_PRESENTATION", "description": "Per-room declarative tilemap/attributes/palette/backdrop/CHR/block-map/priority-pass/region-effect config plus shared HUD/raster/meter config; 5 T13 collectibles per room where present.",
         "refs": ["reconstructed/presentation/multi_room_presentation.json", "reconstructed/rooms/", "reconstructed/presentation/priority_pass.json", "assets/"]},
        {"id": "E21-03", "kind": "FCEUX_ROOM_CHR_AND_HUD_FIX", "description": "HUD background/sprites use the loaded room CHR-RAM image (including dynamic T13/item tiles $DF-$FA), validated against FCEUX Room 0x0E/0x0D/0x0F screenshots.",
         "refs": ["src/game_ir/presentation/renderer_v15.py", "evidence/comparison/m2_room0e_meter.json", "evidence/comparison/m3_room0f_lift.json"]},
        {"id": "E22-01", "kind": "MULTI_ROOM_ARCHITECTURE", "description": "Shared MultiRoomPresentation + v0.15 renderer/composer consuming authoritative engine vars/events/tick; per-room config selected by scene.room_id; events scene.room_loaded/meter.hud_redraw; no room-sequence hardcoding.",
         "refs": ["src/game_ir/presentation/presentation_model_v15.py", "src/game_ir/presentation/renderer_v15.py", "src/game_ir/presentation/oam_composer_v15.py", "docs/MULTI_ROOM_RUNTIME.md"]},
        {"id": "E22-02", "kind": "VERSION_COMPATIBILITY", "description": "v0.13.0/v0.14.0 remain independently loadable; gameplay engine state hashes identical across v0.13/v0.14/v0.15 on validated scenarios; v0.13 legacy renderer byte-identical to Phase 15 reference; v0.14/v0.15 Room0 parity before intended v0.15 meter HUD addition.",
         "refs": ["evidence/determinism_report.json", "evidence/legacy_renderer_equivalence.json", "tools/game_ir/phase20_23_determinism.py"]},
        {"id": "E23-01", "kind": "DETERMINISM", "description": "Identical input runs identical state/presentation/frame hashes; scheduler chunking 60/120/240/600Hz identical; restart restores tick0; room transitions deterministic and reset presentation state; gameplay-state equivalent across v0.13/v0.14/v0.15.",
         "refs": ["evidence/determinism_report.json"]},
        {"id": "E23-02", "kind": "PRESERVATION", "description": "ROM, v0.13.0 IR, v0.14.0 IR, Phase 15 package (183 files), Phase 16-19 package (557 files) and historical schemas unchanged.",
         "refs": ["evidence/preservation_check.json"]},
        {"id": "E23-03", "kind": "AUDIT_AND_GATES", "description": "Quality gate register, discrepancy register, artifact manifest and independent holistic audit.",
         "refs": ["quality_gates/quality_gates.json", "quality_gates/QUALITY_GATE_REPORT.md", "discrepancy_register.json", "discrepancy_register.md", "artifact_manifest.json", "audit/independent_holistic_audit.md"]},
    ]
    return {
        "schema": "rom-inspector-phase20-23-evidence-index/1",
        "rom_sha256": "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
        "game_ir_v0.13.0_sha256": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
        "game_ir_v0.14.0_sha256": "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3",
        "game_ir_v0.15.0_sha256": sha256_file(IR_PATH),
        "items": items,
    }


def main(argv: list[str] | None = None) -> int:
    ir = json.loads(IR_PATH.read_text(encoding="utf-8"))
    COMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_RASTER.parent.mkdir(parents=True, exist_ok=True)
    meter = build_meter_summary(ir)
    OUT_METER.write_text(json.dumps(meter, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    raster = build_raster_analysis()
    OUT_RASTER.write_text(json.dumps(raster, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rooms = build_room_selection(ir)
    OUT_ROOMS.write_text(json.dumps(rooms, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    idx = build_evidence_index()
    OUT_INDEX.write_text(json.dumps(idx, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "meter": {k: {"redraw": len(v["redraw_events"]), "restore": len(v["restore_events"]),
                      "phases": len(v["active_phases"]), "sfx19": len(v["meter_sfx19_ticks"])}
                  for k, v in meter["scenarios"].items()},
        "raster_quant": raster["quantitative"],
        "raster_spans": {k: v["observed_pre_blank_pixel_extents"] for k, v in raster["observed_fceux_spans"].items()},
        "reachable": rooms["reachable_closed_set_from_room0_via_modeled_transitions"],
        "evidence_items": len(idx["items"]),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
