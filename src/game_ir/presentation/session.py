"""Runtime session glue for the Phase 15 Room 0 prototype.

Owns the authoritative Game IR objects (document, resources, engine, renderer)
and the fixed-step scheduler.  No game logic is implemented here: every tick
is an :meth:`Engine.step` call and every rendered frame is produced from
``engine.vars``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping

from ..loader import load_game_ir
from ..runtime.engine import Engine, TickTrace
from ..systems.resources import ResourceManager
from .input_adapter import InputAdapter
from .overlay import build_debug_lines
from .renderer import Room0Renderer
from .scheduler import FixedStepScheduler

# Phase 15 legacy default path kept for historical tooling/tests.
DEFAULT_GAME_IR_REL = Path("output/semantic-model-v2/phase-14/vertical_slice/game_ir.json")
# Phase 16-19 historical interactive default (additive Game IR v0.14.0).
PHASE16_19_GAME_IR_REL = Path("output/semantic-model-v2/phase-16-19/game_ir.json")
# Phase 20-23 active interactive default (additive multi-room Game IR v0.15.0).
PHASE20_23_GAME_IR_REL = Path("output/semantic-model-v2/phase-20-23/game_ir.json")


class Room0Session:
    """Authoritative runtime + renderer + scheduler for the Room 0 slice."""

    def __init__(
        self,
        game_ir_path: str | Path,
        *,
        audio_sink: Any = None,
        input_adapter: InputAdapter | None = None,
        key_bindings: Mapping[Any, str] | None = None,
        renderer_cls: type[Room0Renderer] = Room0Renderer,
        scheduler: FixedStepScheduler | None = None,
        hz: float = 60.0,
        resources: ResourceManager | None = None,
        renderer: Room0Renderer | None = None,
    ) -> None:
        self.game_ir_path = Path(game_ir_path)
        self.document = load_game_ir(self.game_ir_path)
        self.ir_data: dict[str, Any] = self.document.data
        self.base_dir = self.game_ir_path.resolve().parent
        self.resources = resources if resources is not None else ResourceManager(self.ir_data, self.base_dir)
        if renderer is not None and renderer.ir is self.ir_data:
            self.renderer = renderer
        elif renderer is not None and resources is not None and renderer.res is resources:
            self.renderer = renderer
        else:
            self.renderer = renderer_cls(self.ir_data, self.resources)
        self.audio_sink = audio_sink
        self.scheduler = scheduler or FixedStepScheduler(hz=hz)
        self.input_adapter = (
            input_adapter
            if input_adapter is not None
            else InputAdapter.from_ir_input(self.ir_data["input"], key_bindings=key_bindings)
        )
        self.engine = Engine(self.ir_data, self.resources, audio_sink=audio_sink)
        self.last_actions: frozenset[str] = frozenset()

    # -- lifecycle ------------------------------------------------------
    def restart(self) -> None:
        """Fully reset the Room 0 scenario to tick 0 initial state."""
        self.engine = Engine(self.ir_data, self.resources, audio_sink=self.audio_sink)
        self.scheduler.reset()
        self.input_adapter.clear()
        self.last_actions = frozenset()

    # -- simulation -----------------------------------------------------
    def step(self, actions: set[str] | frozenset[str] | list[str] | tuple[str, ...] = ()) -> TickTrace:
        trace = self.engine.step(actions)
        self.last_actions = frozenset(trace.input_actions)
        return trace

    def advance(
        self,
        elapsed_seconds: float,
        *,
        action_source: InputAdapter | Callable[[], set[str]] | None = None,
    ) -> int:
        """Advance fixed-step simulation by *elapsed_seconds*.

        ``action_source`` defaults to the session's :class:`InputAdapter`.
        A callable returning an action set or another adapter may be supplied
        for deterministic replay/tests.
        """
        if action_source is None:
            source: Any = self.input_adapter
        else:
            source = action_source
        if callable(source) and not hasattr(source, "sample_actions"):
            def tick() -> None:
                self.step(source())
        else:
            def tick() -> None:
                self.step(source.sample_actions())
        return self.scheduler.advance(elapsed_seconds, tick)

    # -- presentation ---------------------------------------------------
    def render(self, *, events: list[dict[str, Any]] | None = None,
               current_tick: int | None = None):
        ev = self.engine.events if events is None else events
        tick = self.engine.tick if current_tick is None else current_tick
        snap = None
        if (hasattr(self.engine, "presentation_snapshot")
                and int(self.engine.vars.get("mg.active", 0)) != 0):
            try:
                snap = self.engine.presentation_snapshot()
            except Exception:
                snap = None
        if snap is not None:
            return self.renderer.render(self.engine.vars, events=ev,
                                        current_tick=tick, snapshot=snap)
        return self.renderer.render(self.engine.vars, events=ev, current_tick=tick)

    def debug_lines(self) -> list[str]:
        return build_debug_lines(self.engine)

    def state_hash(self) -> str:
        return self.engine.state_hash()

    # -- presentation state (additive v0.14) ----------------------------
    @property
    def presentation(self):
        return getattr(self.renderer, "presentation", None)

    def presentation_state(self) -> dict | None:
        pres = self.presentation
        if pres is None or not pres.enabled:
            return None
        return pres.state_snapshot(self.engine.vars, self.engine.events, self.engine.tick)

    def presentation_state_hash(self) -> str | None:
        pres = self.presentation
        if pres is None or not pres.enabled:
            return None
        return pres.state_hash(self.engine.vars, self.engine.events, self.engine.tick)
