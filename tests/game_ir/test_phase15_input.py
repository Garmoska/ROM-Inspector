"""Phase 15 input adapter tests (keyboard -> Game IR action IDs)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation.input_adapter import InputAdapter, default_key_bindings  # noqa: E402


def _adapter():
    keymap = {10: "left", 11: "right", 12: "a", 13: "b", 14: "start"}
    semantics = {"left": "held", "right": "held", "a": "held", "b": "held", "start": "edge_press"}
    return InputAdapter(keymap, action_semantics=semantics, valid_actions=list(semantics))


def test_left_right_hold_and_release():
    a = _adapter()
    assert a.sample_actions() == set()
    a.on_key_down(10)
    assert a.sample_actions() == {"left"}
    assert a.sample_actions() == {"left"}  # held across ticks
    a.on_key_down(11)
    assert a.sample_actions() == {"left", "right"}
    a.on_key_up(10)
    assert a.sample_actions() == {"right"}
    a.on_key_up(11)
    assert a.sample_actions() == set()


def test_jump_and_action_default_bindings():
    bindings = default_key_bindings()
    assert "a" in bindings.values() and "b" in bindings.values()
    import pygame

    action_to_keys = {}
    for key, action in bindings.items():
        action_to_keys.setdefault(action, set()).add(key)
    assert {pygame.K_z, pygame.K_SPACE} <= action_to_keys["a"]
    assert pygame.K_x in action_to_keys["b"]
    assert pygame.K_LEFT in action_to_keys["left"]
    assert pygame.K_RIGHT in action_to_keys["right"]
    # both jump keys behave as the same held action
    a = InputAdapter.from_ir_input(
        {
            "actions": [
                {"id": "left", "semantics": "held"},
                {"id": "right", "semantics": "held"},
                {"id": "a", "semantics": "held"},
                {"id": "b", "semantics": "held"},
                {"id": "start", "semantics": "edge_press"},
            ]
        },
        key_bindings=bindings,
    )
    a.on_key_down(pygame.K_z)
    assert a.sample_actions() == {"a"}
    a.on_key_down(pygame.K_SPACE)
    a.on_key_up(pygame.K_z)
    assert a.sample_actions() == {"a"}  # Space still held
    a.on_key_up(pygame.K_SPACE)
    assert a.sample_actions() == set()


def test_press_and_release_between_ticks_not_lost():
    a = _adapter()
    a.on_key_down(12)   # press A
    a.on_key_up(12)     # release before the next simulation tick
    assert a.sample_actions() == {"a"}
    assert a.sample_actions() == set()


def test_edge_press_action_delivered_once_per_press():
    a = _adapter()
    a.on_key_down(14)
    assert a.sample_actions() == {"start"}
    assert a.sample_actions() == set()  # still held, but edge_press semantics
    a.on_key_up(14)
    a.on_key_down(14)
    assert a.sample_actions() == {"start"}


def test_focus_loss_clears_held_and_pending():
    a = _adapter()
    a.on_key_down(11)
    a.on_key_down(13)
    assert a.sample_actions() == {"right", "b"}
    a.on_key_down(10)  # pending press not yet sampled
    a.on_focus_lost()
    assert a.held_actions() == set()
    assert a.sample_actions() == set()
    a.on_key_up(10)  # stray key-up after focus loss is harmless
    assert a.sample_actions() == set()
    a.on_key_down(11)
    assert a.sample_actions() == {"right"}


def test_repeated_keydown_does_not_retrigger_edge_action():
    a = _adapter()
    a.on_key_down(14)
    assert a.sample_actions() == {"start"}
    a.on_key_down(14, repeated=True)
    assert a.sample_actions() == set()
    a.on_key_down(10)
    assert a.sample_actions() == {"left"}
    a.on_key_down(10, repeated=True)
    assert a.sample_actions() == {"left"}


def test_unknown_key_ignored_and_invalid_binding_rejected():
    a = _adapter()
    a.on_key_down(999)
    a.on_key_up(999)
    assert a.sample_actions() == set()
    with pytest.raises(ValueError):
        InputAdapter({1: "not_an_action"}, valid_actions=["left", "right"])
    with pytest.raises(ValueError):
        InputAdapter.from_ir_input(
            {"actions": [{"id": "left", "semantics": "held"}]}, key_bindings={1: "jump_missing"}
        )


def test_from_ir_input_uses_declared_semantics():
    ir_input = {
        "actions": [
            {"id": "left", "semantics": "held"},
            {"id": "a", "semantics": "held"},
            {"id": "start", "semantics": "edge_press"},
        ]
    }
    a = InputAdapter.from_ir_input(ir_input, key_bindings={1: "left", 2: "a", 3: "start"})
    a.on_key_down(2)
    assert a.sample_actions() == {"a"}
    a.on_key_down(3)
    assert a.sample_actions() == {"a", "start"}
    assert a.sample_actions() == {"a"}
