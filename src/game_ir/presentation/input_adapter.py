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

LOGICAL_ACTIONS: tuple[str, ...] = (
    "left", "right", "up", "down", "a", "b", "start", "select",
)
# Application-level UI action (pause/menu back); never sent to the game engine.
UI_ACTIONS: tuple[str, ...] = ("pause",)

DEFAULT_KEY_BINDINGS_NAMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("left", ("left",)),
    ("right", ("right",)),
    ("up", ("up",)),
    ("down", ("down",)),
    ("a", ("z", "space")),
    ("b", ("x",)),
    ("start", ("return",)),
    ("select", ("right shift",)),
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
        pygame.K_UP: "up",
        pygame.K_DOWN: "down",
        pygame.K_z: "a",
        pygame.K_SPACE: "a",
        pygame.K_x: "b",
        pygame.K_RETURN: "start",
        pygame.K_RSHIFT: "select",
        pygame.K_ESCAPE: "pause",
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
        # Controller / non-keyboard action sources: action -> set of source ids.
        self._held_action_sources: dict[str, set[Any]] = {}
        # Pending edge presses keyed by action -> set of tokens (key or source).
        self._pending: dict[str, set[Any]] = {}

    @classmethod
    def from_ir_input(
        cls,
        ir_input: Mapping[str, Any],
        *,
        key_bindings: Mapping[Any, str] | None = None,
    ) -> "InputAdapter":
        """Build an adapter from the Game IR ``input`` block."""
        actions = list(ir_input.get("actions", []))
        declared = [a["id"] for a in actions]
        # All eight logical NES actions are available to the presentation input
        # layer even when an older Game IR documents only a subset; the engine
        # safely ignores logical actions it has no button bit for.
        valid = list(dict.fromkeys(
            declared + [a for a in LOGICAL_ACTIONS if a not in declared]
            + [a for a in UI_ACTIONS if a not in declared]
        ))
        semantics = {a["id"]: a.get("semantics", "held") for a in actions}
        for logical in LOGICAL_ACTIONS:
            semantics.setdefault(logical, "edge_press" if logical == "start" else "held")
        for ui in UI_ACTIONS:
            semantics.setdefault(ui, "edge_press")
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
            self._pending.setdefault(action, set()).add(("key", key))

    def on_key_up(self, key: Any) -> None:
        self._held_keys.discard(key)

    # -- action-level sources (controller / alternative devices) --------
    def on_action_down(self, action: str, *, source: str = "controller",
                       repeated: bool = False) -> None:
        if action not in self._valid_actions:
            return
        sources = self._held_action_sources.setdefault(action, set())
        was_held = source in sources
        sources.add(source)
        if not repeated and not was_held:
            self._pending.setdefault(action, set()).add(("source", source))

    def on_action_up(self, action: str, *, source: str = "controller") -> None:
        sources = self._held_action_sources.get(action)
        if not sources:
            return
        sources.discard(source)
        if not sources:
            self._held_action_sources.pop(action, None)

    def clear_source(self, source_prefix: str) -> None:
        """Release all held/pending actions originating from *source_prefix*.

        A source matches ``source_prefix`` exactly or starts with
        ``source_prefix + ":"``.  Used for controller disconnect handling.
        """
        prefix = str(source_prefix)
        exact = prefix
        colon = prefix + ":"
        for action in list(self._held_action_sources):
            sources = self._held_action_sources[action]
            for src in list(sources):
                s = str(src)
                if s == exact or s.startswith(colon):
                    sources.discard(src)
            if not sources:
                self._held_action_sources.pop(action, None)
        for action in list(self._pending):
            tokens = self._pending[action]
            for tok in list(tokens):
                if isinstance(tok, tuple) and len(tok) == 2 and tok[0] == "source":
                    s = str(tok[1])
                    if s == exact or s.startswith(colon):
                        tokens.discard(tok)
            if not tokens:
                self._pending.pop(action, None)

    def on_focus_lost(self) -> None:
        """Release every held key/controller action and drop pending presses."""
        self._held_keys.clear()
        self._held_action_sources.clear()
        self._pending.clear()

    def clear(self) -> None:
        """Alias for focus-loss clearing, used on scenario restart."""
        self.on_focus_lost()

    # -- sampling -------------------------------------------------------
    def held_actions(self) -> set[str]:
        """Return actions currently held by at least one key or controller source."""
        out = {self._key_bindings[k] for k in self._held_keys if k in self._key_bindings}
        for action, sources in self._held_action_sources.items():
            if sources:
                out.add(action)
        return out

    def consume_presses(self, actions: Iterable[str] | None = None) -> set[str]:
        """Return actions freshly pressed since the last sample (menu edges).

        Held keys do not repeat; each physical press produces one edge.  When
        *actions* is provided only those pending actions are consumed and
        returned, leaving gameplay pending presses untouched.
        """
        if actions is None:
            out = {a for a in self._pending if a in self._valid_actions}
            self._pending.clear()
            return out
        wanted = set(actions)
        out = {a for a in self._pending if a in wanted and a in self._valid_actions}
        for a in out:
            self._pending.pop(a, None)
        return out

    def sample_actions(self) -> set[str]:
        """Return the action set for the next simulation tick.

        Clears pending presses after sampling.  Held keys remain held for
        subsequent ticks until a matching key-up or focus-loss event.
        """
        actions: set[str] = set()
        for action in self._pending:
            if action in self._valid_actions:
                actions.add(action)
        for action in self.held_actions():
            if action not in self._valid_actions:
                continue
            if self._semantics.get(action, "held") == "edge_press":
                # Edge actions are only delivered through pending presses.
                continue
            actions.add(action)
        self._pending.clear()
        return actions
