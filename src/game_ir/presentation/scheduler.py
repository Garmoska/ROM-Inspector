"""Fixed-step 60 Hz simulation scheduler decoupled from rendering.

The Game IR ``behaviors.tick`` program is one NTSC gameplay frame (60 Hz).
This scheduler is the only timing owner in the Phase 15 prototype: rendering
may run at any rate, while simulation ticks are emitted exclusively from the
fixed-step accumulator.

Interaction with the runtime's NMI/frame-clock model
----------------------------------------------------
The IR already models the original NMI-equivalent frame work inside each
:meth:`Engine.step` call (meter tick, deferred song countdown, frame counter
increment, then gameplay).  Phase 15 does not introduce a second simulation
clock: :class:`FixedStepScheduler` simply decides *when* to invoke
``step_callback`` (which samples input and calls ``Engine.step`` once per
tick).  Each emitted tick therefore advances the runtime NMI counter exactly
once, preserving the IR's 60 Hz fixed-step semantics and determinism.
"""
from __future__ import annotations

from typing import Callable


class FixedStepScheduler:
    """Accumulator-based fixed-timestep scheduler.

    Parameters
    ----------
    hz:
        Simulation frequency; 60.0 for the NTSC Game IR runtime.
    max_frame_time:
        Maximum wall-clock duration accepted from a single render update.  Long
        pauses are clamped to this value so the simulation cannot spiral into
        an uncontrolled catch-up burst.
    max_steps_per_advance:
        Hard cap on simulation ticks executed per render update.
    epsilon:
        Floating-point tolerance for the accumulator comparison.
    """

    def __init__(
        self,
        hz: float = 60.0,
        *,
        max_frame_time: float = 0.125,
        max_steps_per_advance: int = 8,
        epsilon: float = 1e-7,
    ) -> None:
        if hz <= 0:
            raise ValueError("simulation frequency must be positive")
        if max_frame_time <= 0:
            raise ValueError("max_frame_time must be positive")
        if max_steps_per_advance < 1:
            raise ValueError("max_steps_per_advance must be at least 1")
        self.hz = float(hz)
        self.step_seconds = 1.0 / self.hz
        self.max_frame_time = float(max_frame_time)
        self.max_steps_per_advance = int(max_steps_per_advance)
        self.epsilon = float(epsilon)
        self.accumulator = 0.0
        self.simulation_ticks = 0
        self.dropped_seconds = 0.0

    def reset(self) -> None:
        self.accumulator = 0.0
        self.simulation_ticks = 0
        self.dropped_seconds = 0.0

    def advance(self, elapsed_seconds: float, step_callback: Callable[[], None]) -> int:
        """Accumulate *elapsed_seconds* and invoke *step_callback* per fixed tick.

        Returns the number of simulation ticks executed.  Excess time beyond
        the per-update clamp/cap is discarded and recorded in
        ``dropped_seconds`` (never silently carried into an unbounded catch-up).
        """
        if elapsed_seconds < 0:
            raise ValueError("elapsed_seconds must be non-negative")
        elapsed = float(elapsed_seconds)
        dropped = 0.0
        if elapsed > self.max_frame_time:
            dropped += elapsed - self.max_frame_time
            elapsed = self.max_frame_time
        self.accumulator += elapsed
        steps = 0
        while (
            steps < self.max_steps_per_advance
            and self.accumulator + self.epsilon >= self.step_seconds
        ):
            self.accumulator -= self.step_seconds
            if self.accumulator < 0:
                self.accumulator = 0.0
            step_callback()
            steps += 1
            self.simulation_ticks += 1
        if self.accumulator + self.epsilon >= self.step_seconds:
            # More fixed steps were due than the catch-up cap allows.
            dropped += self.accumulator
            self.accumulator = 0.0
        self.dropped_seconds += dropped
        return steps
