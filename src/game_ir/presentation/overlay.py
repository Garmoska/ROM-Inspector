"""Toggleable runtime-state debug overlay for the Phase 15 prototype.

``build_debug_lines`` reads authoritative runtime state directly from the
existing :class:`engine.vars` / ``engine.events`` / ``engine.tick`` on every
call.  It keeps no independent copy of game state.  ``render_overlay`` is the
only pygame-dependent part and is imported lazily.
"""
from __future__ import annotations

from typing import Any


def _signed8(value: int) -> int:
    value &= 0xFF
    return value - 256 if value >= 0x80 else value


def _get(vars: dict[str, int], key: str, default: int = 0) -> int:
    return int(vars.get(key, default))


def _scene_label(engine: Any) -> str:
    room_id = _get(engine.vars, "scene.room_id", -1)
    for scene in engine.ir.get("scenes", []):
        if scene.get("room_id") == room_id:
            return f"{room_id:02X}/{scene.get('id', '?')}"
    return f"{room_id:02X}/?"


def _last_events(engine: Any, limit: int = 3) -> list[str]:
    out: list[str] = []
    for ev in reversed(engine.events):
        if ev.get("type") == "apu":
            continue
        kind = ev.get("event") or ev.get("type") or "?"
        tick = ev.get("tick", "?")
        values = ev.get("values")
        if isinstance(values, dict) and values:
            detail = ",".join(f"{k}={v}" for k, v in list(values.items())[:3])
            out.append(f"t{tick} {kind} {detail}")
        elif ev.get("type") == "score":
            out.append(f"t{tick} score {ev.get('score')} (+{ev.get('amount')})")
        elif ev.get("type") == "sound":
            out.append(f"t{tick} sound sfx{ev.get('sfx_id')}")
        else:
            out.append(f"t{tick} {kind}")
        if len(out) >= limit:
            break
    return out


def build_debug_lines(engine: Any) -> list[str]:
    """Return overlay text lines computed directly from runtime state."""
    v = engine.vars
    lines = [
        f"ROOM {_scene_label(engine)}  TICK {engine.tick}  FRAME {_get(v, 'frame')}  "
        f"LOAD {_get(v, 'scene.loading')}({_get(v, 'scene.load_ticks_left')})",
        f"PLAYER world_x={_get(v, 'player.world_x')} screen=({_get(v, 'player.screen_x')},"
        f"{_get(v, 'player.screen_y')}) vel_y={_get(v, 'player.vel_y')}"
        f"(s={_signed8(_get(v, 'player.vel_y'))}) grounded={_get(v, 'player.grounded')}"
        f" air={_get(v, 'player.air_frames')}",
        f"MOVE dir_req={_get(v, 'dir.request')} dir_act={_get(v, 'dir.active')} "
        f"accel={_get(v, 'accel')} frac_x={_get(v, 'player.frac_x')} "
        f"mode={_get(v, 'player.mode')} sub={_get(v, 'player.submode')}",
        f"ANIM state={_get(v, 'player.anim_state')} idx={_get(v, 'player.anim_index')} "
        f"tile={_get(v, 'player.anim_tile')} flip={_get(v, 'player.anim_flip')} "
        f"input_raw={_get(v, 'input_raw'):02X} (L{_get(v, 'input.left')} "
        f"R{_get(v, 'input.right')} A{_get(v, 'input.a')})",
        f"SCROLL left={(_get(v, 'scroll.left_x_hi') << 8) | _get(v, 'scroll.left_x')} "
        f"fine={_get(v, 'scroll.fine')} ring={_get(v, 'scroll.ring_col')} "
        f"map={_get(v, 'scroll.map_col')} bound={_get(v, 'scroll.boundary')} "
        f"width_blocks={_get(v, 'room.width_blocks')}",
        f"INVENTORY active(b3)={_get(v, 'queue.b3')} "
        f"A=[{_get(v, 'queue.a0')},{_get(v, 'queue.a1')},{_get(v, 'queue.a2')},{_get(v, 'queue.a3')}] "
        f"B=[{_get(v, 'queue.b0')},{_get(v, 'queue.b1')},{_get(v, 'queue.b2')},{_get(v, 'queue.b3')}] "
        f"T=[{_get(v, 'queue.timer0')},{_get(v, 'queue.timer1')},{_get(v, 'queue.timer2')},"
        f"{_get(v, 'queue.timer3')}] f2={_get(v, 'queue.f2')}",
        f"WORLD score={_get(v, 'score')} key_active={_get(v, 't13.record_09_active')} "
        f"flags={_get(v, 'script.flag_word'):02X} visited={_get(v, 'progress.visited_flag0')} "
        f"pickup_pending={_get(v, 'pickup.pending')}",
    ]
    recent = _last_events(engine)
    lines.append("EVENTS " + (" | ".join(recent) if recent else "none"))
    return lines


def render_overlay(surface: Any, lines: list[str], font: Any, *, origin: tuple[int, int] = (8, 8)) -> None:
    """Draw *lines* on a pygame surface with a translucent background panel."""
    import pygame

    if not lines:
        return
    rendered = [font.render(line, True, (255, 255, 255)) for line in lines]
    pad = 6
    line_h = max(img.get_height() for img in rendered) + 2
    width = max(img.get_width() for img in rendered) + pad * 2
    height = line_h * len(rendered) + pad * 2
    panel = pygame.Surface((width, height), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 195))
    surface.blit(panel, origin)
    y = origin[1] + pad
    for img in rendered:
        surface.blit(img, (origin[0] + pad, y))
        y += line_h
