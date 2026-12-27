"""Phase 15 keyboard input adapter for the Game IR runtime.

The adapter converts physical key down/up/focus-loss events into the action-id
set expected by :meth:`game_ir.runtime.engine.Engine.step`.  It contains no
game rules: movement, jumping, collision and interaction remain entirely in the
existing Game IR engine.

Design notes
------------
* Held actions (left/right/a/b) are sampled as held state at each simulation
  tick, just like the original controller's level-polled state.
* Edge-press actions (declared ``edge_press`` in the Game IR input block, i.e.
  ``start``) are emitted only on the first simulation tick after a fresh press.
* A press that is followed by a release before the next simulation tick is
  retained in ``_pending_press_actions`` so quick taps are never lost between
  ticks.
* Focus loss clears both held keys and pending presses so no button can remain
  stuck.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

DEFAULT_KEY_BINDINGS_NAMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("left", ("left",)),
    ("right", ("right",)),
    ("a", ("z", "space")),
    ("b", ("x",)),
    ("start", ("return",)),
)


def default_key_bindings() -> dict[int, str]:
    """Return the default keyboard mapping keyed by pygame key constants.

    Pygame is imported lazily so headless tests can construct an adapter with
    their own key codes without initialising video/audio subsystems.
    """
    import os

    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    return {
        pygame.K_LEFT: "left",
        pygame.K_RIGHT: "right",
        pygame.K_z: "a",
        pygame.K_SPACE: "a",
        pygame.K_x: "b",
        pygame.K_RETURN: "start",
    }


class InputAdapter:
    """Stateful keyboard-to-Game-IR-action adapter."""

    def __init__(
        self,
        key_bindings: Mapping[Any, str],
        *,
        action_semantics: Mapping[str, str] | None = None,
        valid_actions: Iterable[str] | None = None,
    ) -> None:
        self._key_bindings: dict[Any, str] = dict(key_bindings)
        self._semantics: dict[str, str] = dict(action_semantics or {})
        if valid_actions is None:
            valid = set(self._key_bindings.values())
        else:
            valid = set(valid_actions)
        self._valid_actions = valid
        for key, action in self._key_bindings.items():
            if action not in valid:
                raise ValueError(
                    f"key binding {key!r} targets undeclared Game IR action {action!r}; "
                    f"declared actions: {sorted(valid)}"
                )
        self._held_keys: set[Any] = set()
        self._pending_press_actions: set[str] = set()

    @classmethod
    def from_ir_input(
        cls,
        ir_input: Mapping[str, Any],
        *,
        key_bindings: Mapping[Any, str] | None = None,
    ) -> "InputAdapter":
        """Build an adapter from the Game IR ``input`` block."""
        actions = list(ir_input.get("actions", []))
        valid = [a["id"] for a in actions]
        semantics = {a["id"]: a.get("semantics", "held") for a in actions}
        bindings = dict(key_bindings) if key_bindings is not None else default_key_bindings()
        return cls(bindings, action_semantics=semantics, valid_actions=valid)

    # -- event ingestion ------------------------------------------------
    def on_key_down(self, key: Any, *, repeated: bool = False) -> None:
        action = self._key_bindings.get(key)
        if action is None:
            return
        was_held = key in self._held_keys
        self._held_keys.add(key)
        if not repeated and not was_held:
            self._pending_press_actions.add(action)

    def on_key_up(self, key: Any) -> None:
        self._held_keys.discard(key)

    def on_focus_lost(self) -> None:
        """Release every held key and drop pending presses."""
        self._held_keys.clear()
        self._pending_press_actions.clear()

    def clear(self) -> None:
        """Alias for focus-loss clearing, used on scenario restart."""
        self.on_focus_lost()

    # -- sampling -------------------------------------------------------
    def held_actions(self) -> set[str]:
        """Return actions currently held by at least one physical key."""
        return {self._key_bindings[k] for k in self._held_keys if k in self._key_bindings}

    def sample_actions(self) -> set[str]:
        """Return the action set for the next simulation tick.

        Clears pending presses after sampling.  Held keys remain held for
        subsequent ticks until a matching key-up or focus-loss event.
        """
        actions: set[str] = set()
        for action in self._pending_press_actions:
            if action in self._valid_actions:
                actions.add(action)
        for action in self.held_actions():
            if action not in self._valid_actions:
                continue
            if self._semantics.get(action, "held") == "edge_press":
                # Edge actions are only delivered through pending presses.
                continue
            actions.add(action)
        self._pending_press_actions.clear()
        return actions
