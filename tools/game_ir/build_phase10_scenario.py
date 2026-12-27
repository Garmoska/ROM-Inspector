"""Deterministic builder for the Phase 10 scenario description (input windows in tick indices)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_phase10_reference_capture import WINDOWS, CHECKPOINTS, FRAME0, MAX_FRAMES  # noqa: E402

OUT = REPO_ROOT / "output/semantic-model-v2/phase-10/vertical_slice/scenario.json"

TICKS = MAX_FRAMES - FRAME0  # 2001: tick k <-> endFrame FRAME0 + k (tick 0 = frame 899 initial state)


def main() -> int:
    tick_windows = []
    for s, e, bs, role in WINDOWS:
        if e < FRAME0 + 1:
            continue  # natural boot inputs before the scenario initial frame
        tick_windows.append({
            "start_tick": max(1, s - FRAME0),
            "end_tick": min(TICKS, e - FRAME0),
            "actions": list(bs),
            "source_frames": [max(FRAME0 + 1, s), e],
            "role": role,
        })
    doc = {
        "schema": "rom-inspector-phase10-scenario/1",
        "scenario_id": "room0e_exploration_t02_t13_return",
        "description": (
            "Deterministic 2001-tick natural-input scenario from the canonical Room 0 interactive state: the Phase 9 prefix "
            "(climb to the key, B pickup, walk/fall to the door, B key use, B transition into Room 0x0E, 14-tick load) continues "
            "with natural Room 0x0E exploration: walk right and jump into the T02 handler-3 object at (835,150); walk left to the "
            "T13 record-60 object at (500,168) and pick it up with B; climb the left slope and pick up T13 record-11 at (300,136) "
            "with B while crossing the T02 handler-0 oscillating object at world X 400 (meter +20); jump into the T02 handler-2 "
            "object at (377,116) on the platform; walk right to the return door at (720,184) and press B to trigger transition "
            "record 8 back to Room 0; observe the 14-tick Room 0 re-entry load and idle."
        ),
        "initial_state": {
            "kind": "documented_original_room0_interactive_state",
            "tick_0_equivalence": "Original emulator endFrame 899 after natural boot input (Start 620-623, Start 820-823); identical to Phase 8 and Phase 9 tick 0.",
            "runtime_source": "game_ir.json state.variables init values (statically derived from the documented frame-899 state; not copied from capture RAM).",
            "evidence": ["IR state.variables", "reference capture states.ndjson frame 899", "phase8:vertical_slice/game_ir.json", "phase9:vertical_slice/game_ir.json"],
        },
        "ticks": TICKS,
        "input_script": {
            "timing": "tick indices 1..2001; input listed for a tick is sampled before that tick's normal behavior execution. Loading ticks suspend input sampling as in the original blocking room load.",
            "windows": tick_windows,
        },
        "expected_semantics": {
            "key_pickup_tick": 332,
            "key_use_door_tick": 576,
            "transition_to_room0e_tick": 672,
            "room0e_first_normal_tick": 687,
            "rng_song8_request_tick": 792,
            "t02_handler3_overlap_tick": 774,
            "pickup_state_room0e_1_start_tick": 810,
            "score_after_first_room0e_pickup_ticks": [814, 815, 816, 817],
            "t13_record60_pickup_tick": 1094,
            "handler0_meter_add_tick": 1237,
            "handler0_meter_value_after": 20,
            "t13_record11_pickup_tick": 1322,
            "t02_handler2_overlap_tick": 1465,
            "pickup_state_room0e_2_start_tick": 1502,
            "score_after_second_room0e_pickup_ticks": [1506, 1507, 1508, 1509],
            "return_transition_tick": 1802,
            "room0_reentry_first_normal_tick": 1817,
            "deferred_song11_request_tick": 1922,
            "final_room": 0,
            "final_player_world_x": 430,
            "final_player_screen_x": 204,
            "final_player_screen_y": 176,
            "final_score": 28,
            "final_flag_word_room0": 255,
            "final_flag_word7_room0e": 231,
            "final_t13_record09_active": 0,
            "final_t13_record60_active": 0,
            "final_t13_record11_active": 0,
            "final_t13_record07_active": 1,
            "final_room_ready": 1,
            "final_visit_byte0": 1,
            "final_visit_byte1": 64,
            "final_scroll_left": 224,
            "final_scroll_map_col": 15,
            "final_scroll_ring_col": 32,
            "final_scroll_fine": 0,
        },
        "comparison": {
            "reference_end_frame_mapping": f"tick k <-> original emulator endFrame {FRAME0} + k",
            "checkpoints": [f - FRAME0 for f in CHECKPOINTS],
            "graphics_checkpoints": [f - FRAME0 for f in (899, 1231, 1475, 1570, 1575, 1586, 1590, 1673, 1709, 1712, 1993, 2000, 2136, 2221, 2364, 2405, 2700, 2701, 2710, 2718, 2900)],
            "oam_checkpoints": [f - FRAME0 for f in (899, 1231, 1475, 1570, 1586, 1590, 1660, 1672, 1673, 1674, 1709, 1712, 1716, 1733, 1773, 1900, 1941, 1960, 1993, 1994, 2016, 2136, 2150, 2192, 2200, 2221, 2222, 2364, 2405, 2408, 2490, 2520, 2600, 2700, 2718, 2750, 2822, 2900)],
            "excluded_state_fields": {},
            "state_field_notes": {
                "ambient_0582": "Phase 8/9 treated $0581-$0589 as presentation-only. v0.10 models the complete B8C5 state machine ($0581-$058A), so these bytes are now mapped and compared exactly.",
                "score": "decoded from tile-encoded digits $03E2-$03E5; D3F4 hook calls include decimal carry calls (A=1,Y-1) that are not independent score additions, so score events are compared as per-tick decoded-score transitions.",
            },
        },
    }
    OUT.write_text(json.dumps(doc, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print("scenario written", OUT, "ticks", TICKS, "windows", len(tick_windows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
