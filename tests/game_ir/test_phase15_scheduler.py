"""Phase 15 fixed-step 60 Hz scheduler and determinism tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import FixedStepScheduler, Room0Session  # noqa: E402

IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
SCEN_DIR = REPO_ROOT / "output/semantic-model-v2/phase-15/scenarios"


def test_fixed_step_rate_is_60hz():
    s = FixedStepScheduler(60.0)
    assert s.hz == 60.0
    assert s.step_seconds == pytest.approx(1.0 / 60.0)


def test_accumulates_fractional_time_into_fixed_ticks():
    s = FixedStepScheduler(60.0)
    ticks = []
    step = s.step_seconds
    assert s.advance(step * 0.5, lambda: ticks.append(1)) == 0
    assert ticks == []
    assert s.advance(step * 0.5, lambda: ticks.append(1)) == 1
    assert ticks == [1]
    assert s.advance(step * 2.5, lambda: ticks.append(1)) == 2
    assert len(ticks) == 3
    assert s.simulation_ticks == 3
    assert s.dropped_seconds == 0.0


def test_long_pause_is_clamped_and_does_not_catch_up_unboundedly():
    s = FixedStepScheduler(60.0, max_frame_time=0.125, max_steps_per_advance=8)
    calls = []
    steps = s.advance(10.0, lambda: calls.append(1))
    assert steps == len(calls) <= 8
    assert steps >= 1
    assert s.dropped_seconds >= 9.8
    assert s.accumulator < s.step_seconds
    # a normal frame after the pause still ticks once
    assert s.advance(s.step_seconds, lambda: calls.append(1)) == 1


def test_negative_elapsed_and_reset():
    s = FixedStepScheduler(60.0)
    with pytest.raises(ValueError):
        s.advance(-0.001, lambda: None)
    s.advance(s.step_seconds * 3, lambda: None)
    assert s.simulation_ticks == 3
    s.reset()
    assert s.simulation_ticks == 0 and s.accumulator == 0.0 and s.dropped_seconds == 0.0


def _scripted_actions():
    # Deterministic mixed input script: move right, jump, idle, left, action, idle.
    actions = []
    for t in range(1, 241):
        if t <= 30:
            actions.append({"right"})
        elif t <= 33:
            actions.append({"a"})
        elif t <= 60:
            actions.append(set())
        elif t <= 100:
            actions.append({"left"})
        elif t <= 104:
            actions.append({"b"})
        elif t <= 140:
            actions.append({"left", "a"})
        else:
            actions.append(set())
    return actions


def test_render_frequency_does_not_alter_simulation_results():
    actions = _scripted_actions()
    hashes = []
    snapshots = []
    for divisor in (1, 2, 4, 10):
        session = Room0Session(IR_PATH, key_bindings={})
        idx = {"i": 0}

        def next_actions():
            i = idx["i"]
            idx["i"] += 1
            return actions[i] if i < len(actions) else set()

        chunk = session.scheduler.step_seconds / divisor
        guard = 0
        while session.engine.tick < len(actions) and guard < len(actions) * divisor + 100:
            session.advance(chunk, action_source=next_actions)
            guard += 1
        assert session.engine.tick == len(actions)
        assert session.scheduler.simulation_ticks == len(actions)
        hashes.append(session.state_hash())
        snapshots.append(dict(session.engine.vars))
    assert len(set(hashes)) == 1
    assert all(snap == snapshots[0] for snap in snapshots)


def test_identical_input_sequences_are_deterministic():
    actions = _scripted_actions()
    hashes = []
    for _ in range(2):
        session = Room0Session(IR_PATH, key_bindings={})
        for act in actions:
            session.step(act)
        hashes.append(session.state_hash())
    assert hashes[0] == hashes[1]
