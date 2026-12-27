"""Deterministic builder for the Phase 11 integrated natural-input scenario."""
from __future__ import annotations
import json
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "output/semantic-model-v2/phase-11/vertical_slice"
FRAME0 = 899
END_FRAME = 3600

# Absolute MesenCE frame windows (61 Hz-free 60 Hz gameplay frames).
BOOT = [(620, 623, ["start"], "natural boot: leave title/intro"), (820, 823, ["start"], "natural boot: advance narration")]
WINDOWS = [
    (900, 956, ["right"], "Room 0: walk toward beam"), (957, 981, ["a", "right"], "Room 0: jump right"),
    (982, 1010, ["a", "left"], "Room 0: jump left"), (1011, 1042, ["left"], "Room 0: walk left"),
    (1043, 1100, ["a"], "Room 0: climb furniture"), (1108, 1150, ["left"], "Room 0: walk on beam"),
    (1152, 1174, ["a", "left"], "Room 0: jump left on beam"), (1175, 1205, ["left"], "Room 0: walk to key"),
    (1207, 1208, ["b"], "Room 0: pick up T13 key"), (1237, 1431, ["right"], "Room 0: walk/fall to door"),
    (1453, 1454, ["b"], "Room 0: use key at door"), (1549, 1550, ["b"], "Room 0: open door -> Room 0x0E"),
    (1587, 1589, ["left"], "Room 0x0E: begin left climb"), (1590, 1590, ["a", "left"], "Room 0x0E: first jump left"),
    (1629, 1810, ["left"], "Room 0x0E: walk left to house platform"), (1811, 1811, ["a", "left"], "Room 0x0E: jump onto roof"),
    (1849, 1850, ["left"], "Room 0x0E: reach roof edge"), (1851, 1851, ["a", "right"], "Room 0x0E: jump onto roof ramp"),
    (1889, 1895, ["right"], "Room 0x0E: walk up ramp"), (1896, 1896, ["a", "right"], "Room 0x0E: jump to higher branch"),
    (1933, 1942, ["right"], "Room 0x0E: approach top exit ramp"), (1943, 2524, ["right"], "Room 0x0E: climb to y<28 top exit -> Room 0x0D; hold right through Room 0x0D -> Room 0x0E -> top exit again -> Room 0x0D"),
    (2555, 2608, ["right"], "Room 0x0E: step onto lower ramp"), (2609, 2695, ["left"], "Room 0x0E: descend ramp to right platform y152"),
    (2696, 2737, ["right"], "Room 0x0E: run-up right on platform"), (2738, 2780, ["left"], "Room 0x0E: run left to platform edge"),
    (2781, 2781, ["a", "left"], "Room 0x0E: running jump left onto platform y120"), (2782, 2820, ["left"], "Room 0x0E: continue left jump to land x~1350,y120"),
    (2822, 2826, ["left"], "Room 0x0E right platform: step to x1338"), (2835, 2836, ["b"], "Room 0x0E right platform: B action -> T13 record 7 pickup"),
    (2880, 2887, ["a"], "Room 0x0E right platform: jump into T02 handler-2 entry 61 (param 9)"),
    (3001, 3077, ["right"], "Room 0x0E right side: walk off platform y120 onto platform y152"),
    (3078, 3081, ["a", "right"], "Room 0x0E right side: jump onto lower ramp"), (3082, 3093, ["right"], "Room 0x0E: land on lower ramp"),
    (3126, 3159, ["left"], "Room 0x0E right ramp: run left to x1500,y104"), (3160, 3160, ["a", "left"], "Room 0x0E right ramp: jump to T02 handler-3 entry 62 (param 9)"),
    (3161, 3179, ["left"], "Room 0x0E right: left drift during pickup"),
    (3303, 3374, ["right"], "Room 0x0E right: return right and jump onto lower ramp"),
    (3375, 3378, ["a", "right"], "Room 0x0E right: jump onto lower ramp"),
    (3379, 3472, ["right"], "Room 0x0E right: walk up ramp to platform y56 x1655"),
    (3518, 3535, ["right"], "Room 0x0E right platform y56: step clear of T02 handler-0 entry 58 after overlap"),
]
CHECKPOINTS = sorted(set([
    899, 900, 948, 1000, 1100, 1200, 1231, 1400, 1475, 1570, 1571, 1575, 1586, 1600, 1700, 1800,
    1860, 1900, 1935, 1958, 1978, 1979, 1980, 2000, 2094, 2100, 2278, 2279, 2280, 2300, 2356, 2400,
    2470, 2500, 2522, 2523, 2535, 2560, 2600, 2650, 2695, 2737, 2780, 2821, 2857, 2888, 2989, 3050,
    3078, 3120, 3160, 3174, 3250, 3302, 3374, 3420, 3450, 3500, 3517, 3536, 3560, 3600,
]))

def main() -> int:
    scenario = {
        "schema": "rom-inspector-phase11-scenario/1",
        "scenario_id": "room0e_room0d_right_side_scripts_audio",
        "description": "Deterministic 2,701-tick natural-input scenario from the canonical Room 0 interactive state: Phase 8/9/10 Room 0 prefix (key, door, Room 0x0E entry), then the natural Room 0x0E -> Room 0x0D top exit, Room 0x0D -> Room 0x0E bottom exit, second Room 0x0E -> Room 0x0D top exit, Room 0x0D -> Room 0x0E right-side bottom exit, landing on the Room 0x0E right-side platform y120, T13 record 7 pickup, T02 handler-2 parameter 9 (entry 61), T02 handler-3 parameter 9 (entry 62), and T02 handler-0 parameter 29 (entry 58) meter overlap. Includes Room 0x0D T02 handler-6 moving meter object, exit-list transitions and loads, auxiliary room-script stream (F4E1/B88B/9390/AE0B avoidance/8966/F4B8), and the verified APU driver register model (Song 8 request, SFX 9/12/15/19).",
        "initial_state": {
            "kind": "documented_original_room0_interactive_state",
            "tick_0_equivalence": "Original emulator endFrame 899 after natural boot input (Start 620-623, Start 820-823); identical to Phase 8/9/10 tick 0.",
            "runtime_source": "game_ir.json state.variables init values (audio driver state derived from static boot warmup; no capture bytes copied).",
            "evidence": ["IR state.variables", "reference capture states.ndjson frame 899", "phase10:scenario.json"],
        },
        "ticks": END_FRAME - FRAME0,
        "input_script": {
            "timing": "tick indices 1..2701; input listed for a tick is sampled before that tick's normal behavior execution. Loading ticks suspend input sampling as in the original blocking room load.",
            "windows": [
                {"start_tick": s - FRAME0, "end_tick": e - FRAME0, "actions": a, "source_frames": [s, e], "role": role}
                for s, e, a, role in WINDOWS
            ],
            "boot_frames_outside_runtime": [{"source_frames": [s, e], "actions": a, "role": role} for s, e, a, role in BOOT],
        },
        "comparison": {
            "reference_frame_0": FRAME0,
            "checkpoints": CHECKPOINTS,
            "render_checkpoints": [899, 948, 1100, 1475, 1570, 1586, 1700, 1800, 2560, 3600],
            "room_0x0d_rendering_excluded": True,
            "notes": "Room 0x0D interiors (frames 1993-2094 and 2293-2522, including checkpoint 2356) are excluded from rendering checkpoints because Room 0x0D CHR is not reconstructed; gameplay state, collision, scripts and audio are compared there. Renders after the Room 0x0D visits classify CHR-RAM streaming persistence as presentation differences.",
        },
        "test_targets": {
            "t02_entries": [58, 61, 62],
            "t13_records": [7],
            "exit_transitions": ["room0e_top->room13", "room13_bottom->room0e", "room0e_top->room13 (2)", "room13_bottom->room0e (2)"],
            "scripts": ["meter_bonus_object (stream execution)", "ambient_b8c5", "ambient_overlap_cooldown (conditions evaluated)", "region_meter_effect (avoided)", "t13_slot_scan", "oam_priority_pass", "room_ready_banner"],
            "audio": ["song 11 initial", "song 8 deferred request", "sfx 9", "sfx 12", "sfx 15", "sfx 19"],
            "t02_handler6": "Room 0x0D entry 53 param 3 meter adds at frames 2356/2361/2366",
        },
        "evidence": ["phase11:natural probe_loop2", "phase11:planning IR", "phase11:reference capture"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scenario.json").write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT / 'scenario.json'} ticks={scenario['ticks']} windows={len(WINDOWS)}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
