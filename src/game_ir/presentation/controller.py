"""Pygame joystick/controller mapping to the logical Game IR input actions.

All controller input is routed through :class:`InputAdapter` action sources so
keyboard and controller combine cleanly, focus loss clears everything, and a
disconnected controller cannot leave a button stuck down.
"""
from __future__ import annotations

import os
from typing import Any, Mapping

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from .input_adapter import InputAdapter

# Common gamepad layout (Xbox / generic): A=0, B=1, Back/Select=6, Start=7.
DEFAULT_BUTTON_MAP: dict[int, str] = {
    0: "a",
    1: "b",
    6: "select",
    7: "start",
}

CONTROLLER_AXIS_THRESHOLD = 0.55


def actions_for_hat(x: int, y: int) -> set[str]:
    out: set[str] = set()
    if x < 0:
        out.add("left")
    elif x > 0:
        out.add("right")
    if y < 0:
        out.add("up")
    elif y > 0:
        out.add("down")
    return out


def actions_for_axis(axis: int, value: float, *, threshold: float = CONTROLLER_AXIS_THRESHOLD) -> set[str]:
    out: set[str] = set()
    if axis == 0:
        if value <= -threshold:
            out.add("left")
        elif value >= threshold:
            out.add("right")
    elif axis == 1:
        if value <= -threshold:
            out.add("up")
        elif value >= threshold:
            out.add("down")
    return out


class ControllerManager:
    """Manages pygame joysticks and routes their state to InputAdapter."""

    def __init__(self, button_map: Mapping[int, str] | None = None,
                 *, axis_threshold: float = CONTROLLER_AXIS_THRESHOLD,
                 pause_button: int | None = 7) -> None:
        self.button_map = dict(DEFAULT_BUTTON_MAP if button_map is None else button_map)
        self.axis_threshold = float(axis_threshold)
        self.pause_button = pause_button
        self._joysticks: dict[int, Any] = {}
        self._active_sources: dict[str, str] = {}
        self.connected_ids: list[int] = []
        self._pygame: Any = None
        self.available = False

    # -- discovery ------------------------------------------------------
    def init(self) -> None:
        try:
            import pygame
            self._pygame = pygame
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            self.available = True
            for device_index in range(pygame.joystick.get_count()):
                self.add_joystick(device_index)
        except Exception:
            self.available = False

    def add_joystick(self, device_index: int) -> int | None:
        """Open joystick *device_index*; returns its instance id when available."""
        try:
            import pygame
            self._pygame = pygame
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            joy = pygame.joystick.Joystick(device_index)
            try:
                joy.init()
            except Exception:
                pass
            try:
                jid = int(joy.get_instance_id())
            except Exception:
                jid = int(device_index)
            self._joysticks[jid] = joy
            if jid not in self.connected_ids:
                self.connected_ids.append(jid)
            self.available = True
            return jid
        except Exception:
            return None

    def remove_joystick(self, instance_id: int, adapter: InputAdapter) -> None:
        joy = self._joysticks.pop(int(instance_id), None)
        if joy is not None:
            try:
                joy.quit()
            except Exception:
                pass
        if int(instance_id) in self.connected_ids:
            self.connected_ids.remove(int(instance_id))
        self.release_prefix(f"joy{int(instance_id)}", adapter)

    def release_prefix(self, prefix: str, adapter: InputAdapter) -> None:
        colon = prefix + ":"
        for source in list(self._active_sources):
            if source == prefix or source.startswith(colon):
                action = self._active_sources.pop(source)
                adapter.on_action_up(action, source=source)
        adapter.clear_source(prefix)

    def clear_all(self, adapter: InputAdapter) -> None:
        for source, action in list(self._active_sources.items()):
            adapter.on_action_up(action, source=source)
        self._active_sources.clear()
        adapter.clear_source("joy")

    def reset_state(self) -> None:
        """Drop tracked controller state after focus loss/adapter clear."""
        self._active_sources.clear()

    # -- state mapping --------------------------------------------------
    def _set_source(self, adapter: InputAdapter, source: str, action: str, active: bool) -> None:
        if active:
            prev = self._active_sources.get(source)
            if prev == action:
                return
            if prev is not None:
                adapter.on_action_up(prev, source=source)
            self._active_sources[source] = action
            adapter.on_action_down(action, source=source)
        else:
            prev = self._active_sources.pop(source, None)
            if prev is not None:
                adapter.on_action_up(prev, source=source)

    def process_button(self, joy_id: int, button: int, pressed: bool, adapter: InputAdapter) -> None:
        action = self.button_map.get(int(button))
        if action is not None:
            source = f"joy{int(joy_id)}:button:{int(button)}"
            self._set_source(adapter, source, action, bool(pressed))
        if self.pause_button is not None and int(button) == int(self.pause_button):
            # Physical Start also emits the application pause edge; the app
            # consumes it only outside gameplay input sampling.
            self._set_source(adapter, f"joy{int(joy_id)}:pause", "pause", bool(pressed))

    def process_hat(self, joy_id: int, hat: int, x: int, y: int, adapter: InputAdapter) -> None:
        wanted = actions_for_hat(int(x), int(y))
        for action in ("left", "right", "up", "down"):
            source = f"joy{int(joy_id)}:hat:{int(hat)}:{action}"
            self._set_source(adapter, source, action, action in wanted)

    def process_axis(self, joy_id: int, axis: int, value: float, adapter: InputAdapter) -> None:
        wanted = actions_for_axis(int(axis), float(value), threshold=self.axis_threshold)
        actions = ("left", "right") if int(axis) == 0 else (("up", "down") if int(axis) == 1 else ())
        for action in actions:
            source = f"joy{int(joy_id)}:axis:{int(axis)}:{action}"
            self._set_source(adapter, source, action, action in wanted)

    # -- pygame event dispatch -----------------------------------------
    def handle_event(self, event: Any, adapter: InputAdapter) -> bool:
        if self._pygame is None:
            try:
                import pygame
                self._pygame = pygame
            except Exception:
                return False
        pg = self._pygame
        etype = getattr(event, "type", None)
        if etype == getattr(pg, "JOYDEVICEADDED", None):
            self.add_joystick(int(getattr(event, "device_index", getattr(event, "joy", 0))))
            return True
        if etype == getattr(pg, "JOYDEVICEREMOVED", None):
            self.remove_joystick(int(getattr(event, "instance_id", getattr(event, "joy", 0))), adapter)
            return True
        joy_id = getattr(event, "joy", None)
        if joy_id is None:
            return False
        if etype == getattr(pg, "JOYBUTTONDOWN", None):
            self.process_button(int(joy_id), int(event.button), True, adapter)
            return True
        if etype == getattr(pg, "JOYBUTTONUP", None):
            self.process_button(int(joy_id), int(event.button), False, adapter)
            return True
        if etype == getattr(pg, "JOYHATMOTION", None):
            value = getattr(event, "value", (0, 0))
            self.process_hat(int(joy_id), int(getattr(event, "hat", 0)), int(value[0]), int(value[1]), adapter)
            return True
        if etype == getattr(pg, "JOYAXISMOTION", None):
            self.process_axis(int(joy_id), int(getattr(event, "axis", 0)), float(getattr(event, "value", 0.0)), adapter)
            return True
        return False
