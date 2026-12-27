"""Deterministic builder for the Phase 12 natural-input scenarios.

Scenario A (integrated): the complete Phase 11 scenario (2,701 ticks, frames 899-3600)
extended by holding right from frame 3601: Room 0x0E bottom exit -> Room 0x0F
(entry world_x 1837, 14-tick load), right-basin slide, Room 0x0F top exit -> Room 0x0E
(world_x 2149), second Room 0x0E bottom exit -> Room 0x0F (world_x 2149), right-basin
lower traverse toward the Room 0x11 bottom exit; scenario ends at tick 3146 (frame 4045),
one tick before the unmodeled Room 0x11 exit commit.
Scenario B (Room 0x0F left route, scripts, record 59 item use, lift ride and return):
Room 0 prefix -> Room 0x0E left route -> Room 0x0E bottom exit -> Room 0x0F left basin,
natural walk to T13 record 59 pickup, queue shift, lift approach, B item use at frame 2496,
lift ride 2497-2616, top arrival, walk right up slope to Room 0x0E top exit (frame 2756),
13-tick load and 25 post-return frames (end frame 2794).
"""
from __future__ import annotations
import json
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE11 = REPO_ROOT / "output/semantic-model-v2/phase-11"
PHASE12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
OUT = PHASE12 / "vertical_slice"
SCEN_DIR = PHASE12 / "scenarios"
FRAME0 = 899

PREFIX = [(620,623,["start"]),(820,823,["start"]),(900,956,["right"]),(957,981,["a","right"]),(982,1010,["a","left"]),
          (1011,1042,["left"]),(1043,1100,["a"]),(1108,1150,["left"]),(1152,1174,["a","left"]),(1175,1205,["left"]),
          (1207,1208,["b"]),(1237,1431,["right"]),(1453,1454,["b"]),(1549,1550,["b"])]


def windows_to_script(windows, ticks):
    out = []
    for s, e, bs in windows:
        st = max(1, s - FRAME0); en = min(ticks, e - FRAME0)
        if en < st:
            continue
        out.append({"start_tick": st, "end_tick": en, "actions": list(bs), "source_frames": [s, e]})
    return out


def build_a():
    p11 = json.loads((PHASE11 / "vertical_slice/scenario.json").read_text(encoding="utf-8"))
    ticks = 3146
    windows = []
    for w in p11["input_script"]["windows"]:
        windows.append((w["source_frames"][0], w["source_frames"][1], w["actions"]))
    windows.append((3601, 4045, ["right"]))
    checkpoints = sorted(set(p11["comparison"]["checkpoints"] + [
        3601, 3620, 3640, 3688, 3689, 3690, 3703, 3704, 3705, 3710, 3740, 3795, 3796, 3797, 3809, 3810,
        3811, 3833, 3850, 3873, 3874, 3875, 3887, 3888, 3889, 3900, 3920, 3950, 3961, 3975, 3990, 4000,
        4020, 4040, 4045]))
    render_checkpoints = sorted(set(p11["comparison"]["render_checkpoints"] + [
        3689, 3705, 3740, 3796, 3833, 3874, 3900, 3961, 4045]))
    scenario = {
        "schema": "rom-inspector-phase12-scenario/1",
        "scenario_id": "phase12_integrated_room0f_visual",
        "description": ("Phase 11 integrated natural scenario (Room 0 prefix, key/door, Room 0x0E, Room 0x0D excursions, "
                        "right-side T13/T02 objects, scripts, audio) extended by holding right from frame 3601: Room 0x0E "
                        "bottom exit -> Room 0x0F (14-tick load, entry world_x 1837), right-basin slide, Room 0x0F top exit -> "
                        "Room 0x0E at world_x 2149, second Room 0x0E bottom exit -> Room 0x0F at world_x 2149, right-basin "
                        "traverse toward the Room 0x11 bottom exit; ends at frame 4045 before the unmodeled Room 0x11 commit."),
        "initial_state": p11["initial_state"],
        "ticks": ticks,
        "input_script": {
            "timing": "tick indices 1..3146; input listed for a tick is sampled before that tick's normal behavior execution. Loading ticks suspend input sampling as in the original blocking room load.",
            "windows": windows_to_script(windows, ticks),
            "boot_frames_outside_runtime": [{"source_frames": [s, e], "actions": a, "role": "natural boot"} for s, e, a in PREFIX[:2]],
        },
        "comparison": {
            "reference_frame_0": FRAME0,
            "checkpoints": checkpoints,
            "render_checkpoints": render_checkpoints,
            "room_0x0d_rendering_included": True,
            "notes": "Room 0x0D rendering (CHR/background/OAM) is included in Phase 12 verification; Room 0x0E render checkpoints after the Room 0x0F visit are classified for CHR carryover; Room 0x0F render checkpoints at 3705/3740/3796/3900/3961/4045 use chr.room15.",
        },
        "test_targets": {
            "exit_transitions": ["room0e_top->room13", "room13_bottom->room0e", "room0e_top->room13 (2)", "room13_bottom->room0e (2)",
                                 "room0e_bottom->room0f (frame 3689, world_x 1837, 14-tick load)",
                                 "room0f_top->room0e (frame 3796, world_x 2149, 13-tick load)",
                                 "room0e_bottom->room0f (frame 3874, world_x 2149, 14-tick load)"],
            "room0f": "scene load, right-basin slide states, script stream/lift/ambient gates, hidden secret display, OAM cursor",
            "room0d_visual": "CHR-RAM, nametable, attribute, palette, semantic OAM including handler-6 meter platform, meter bonus, ambient, hidden secret sprite",
        },
        "evidence": ["phase12:reference capture scenario A", "phase11:natural scenario prefix"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scenario.json").write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    SCEN_DIR.mkdir(parents=True, exist_ok=True)
    (SCEN_DIR / "scenario_a_integrated.json").write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    return scenario


def build_b():
    lift_meta = json.loads((PHASE12 / "work/probe_lift_windows.json").read_text(encoding="utf-8"))
    ticks = 1895
    wins = []
    for w in lift_meta["all_windows"]:
        wins.append((w[0], w[1], w[2]))
    wins.append((2635, 2794, ["right"]))
    checkpoints = sorted(set([
        899, 900, 948, 1100, 1231, 1475, 1571, 1572, 1584, 1585, 1586, 1700, 1800, 1840, 1843, 1844, 1845,
        1857, 1858, 1859, 1900, 2000, 2100, 2109, 2110, 2111, 2140, 2150, 2168, 2175, 2176, 2177, 2257, 2258,
        2440, 2470, 2471, 2472, 2495, 2496, 2497, 2498, 2500, 2520, 2550, 2600, 2615, 2616, 2617, 2619, 2620,
        2621, 2634, 2635, 2650, 2700, 2755, 2756, 2757, 2768, 2769, 2770, 2794]))
    scenario = {
        "schema": "rom-inspector-phase12-scenario/1",
        "scenario_id": "phase12_room0f_left_route_item_use_lift",
        "description": ("Natural-input Room 0x0F left-basin scenario (frames 899-2794): Room 0 prefix, key/door, Room 0x0E roof "
                        "route, Room 0x0E bottom exit -> Room 0x0F (frame 1843, world_x 1107, 14-tick load), left descent, "
                        "hidden secret 48 pickup (frame 2110), T13 record 59 pickup (frame 2176; queue shift to B3), walk to "
                        "lift at x=1044, B item use at frame 2496 (item-use dispatch record 59 -> $9FF0 -> $0733[0]=1, score +10, "
                        "SFX 12), lift ride frames 2497-2616 (SFX 3 each riding frame, SFX 14 engage, SFX 18 arrival, player anim 0x12), "
                        "walk right up slope, Room 0x0F top exit -> Room 0x0E (frame 2756, world_x 1253, 13-tick load), 25 post-return frames."),
        "initial_state": {
            "kind": "documented_original_room0_interactive_state",
            "tick_0_equivalence": "Original emulator endFrame 899 after natural boot input (Start 620-623, Start 820-823); identical to Phase 8/9/10/11 tick 0.",
            "runtime_source": "game_ir.json state.variables init values (audio driver state derived from static boot warmup; no capture bytes copied).",
            "evidence": ["IR state.variables", "reference capture states.ndjson frame 899"],
        },
        "ticks": ticks,
        "input_script": {
            "timing": "tick indices 1..1895; input listed for a tick is sampled before that tick's normal behavior execution. Loading ticks suspend input sampling as in the original blocking room load.",
            "windows": windows_to_script(wins, ticks),
            "boot_frames_outside_runtime": [{"source_frames": [620, 623], "actions": ["start"], "role": "natural boot"},
                                             {"source_frames": [820, 823], "actions": ["start"], "role": "natural boot"}],
        },
        "comparison": {
            "reference_frame_0": FRAME0,
            "checkpoints": checkpoints,
            "render_checkpoints": [1859, 1900, 2110, 2168, 2176, 2258, 2452, 2472, 2496, 2497, 2520, 2550, 2616, 2620, 2635, 2700, 2756, 2770, 2794],
            "notes": "Room 0x0F left-basin route exercising T02 handler 8, hidden secret star/popup, T13 record 59 pickup, generic item-use dispatch ($8BC0/$8C3D record-59 handler $9FF0), vertical lift object $9DDC (item-use activation, ride, arrival), lift/player coupling ($82C1), Room 0x0F -> Room 0x0E top exit, and persistent state after return.",
        },
        "test_targets": {
            "t13_records": [59],
            "t02": ["handler-8 entry 70 param 1 overlap", "handler-2 entry 68 param 10"],
            "scripts": ["hidden secret 48 pickup", "secret 53 star display", "vertical lift object", "item use record 59", "lift ride/arrival"],
            "exit_transitions": ["room0e_bottom->room0f (frame 1843, world_x 1107, 14-tick load)",
                                 "room0f_top->room0e (frame 2756, world_x 1253, 13-tick load)"],
        },
        "evidence": ["phase12:reference capture scenario B", "phase12:probe_lift"],
    }
    (SCEN_DIR / "scenario_b_room0f_lift.json").write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    return scenario


def main() -> int:
    a = build_a(); b = build_b()
    print(f"wrote scenario A ticks={a['ticks']} windows={len(a['input_script']['windows'])}; scenario B ticks={b['ticks']} windows={len(b['input_script']['windows'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
