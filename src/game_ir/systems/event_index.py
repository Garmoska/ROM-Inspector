"""Incremental presentation-event index.

Presentation code replays the engine's event history for dynamic room
patches, CHR packets, meter state and per-tick OAM triggers.  The engine event
log also contains every APU register write, so a naive full scan per frame is
O(total events * frames).  This index processes each appended event once and
answers the presentation queries directly.
"""
from __future__ import annotations

from typing import Any


class PresentationEventIndex:
    MAX_TICKS = 4096
    MAX_TIMELINE = 16384
    MAX_PER_ROOM = 8192
    MAX_SCENE_EVENTS = 1024

    def __init__(self, events: list[dict[str, Any]], initial_room: int = 0) -> None:
        self.events = events
        self.processed = 0
        self.patches_by_room: dict[int, list[dict[str, Any]]] = {}
        self.room_loaded: list[tuple[int, dict[str, Any]]] = []
        self.exit_transitions: list[tuple[int, dict[str, Any]]] = []
        self.chr_packets_by_room: dict[int, list[tuple[Any, int, list[int]]]] = {}
        self.emit_timeline: list[tuple[int | None, str | None]] = []
        self.events_by_tick: dict[int, list[dict[str, Any]]] = {}
        self._ctx_room = int(initial_room)
        # Phase 60-63 consumer-safety accounting.
        self.lost_events = 0
        self.overflow_detected = False
        self.dropped_presentation_records = 0
        self._consumer_name = f"presentation_{id(self)}"
        self._log_ref = events if hasattr(events, "register_consumer") else None
        if self._log_ref is not None:
            base = int(getattr(events, "base_index", 0))
            self._log_ref.register_consumer(self._consumer_name, 0)
            if base > 0:
                self.lost_events += base
                self.overflow_detected = True
                self.processed = base
        self.sync()

    def _reset_index_data(self) -> None:
        self.patches_by_room = {}
        self.room_loaded = []
        self.exit_transitions = []
        self.chr_packets_by_room = {}
        self.emit_timeline = []
        self.events_by_tick = {}

    def _prune(self) -> None:
        """Bound in-memory presentation records for long sessions."""
        if len(self.events_by_tick) > self.MAX_TICKS:
            keys = sorted(self.events_by_tick)
            for k in keys[: len(keys) - self.MAX_TICKS]:
                self.dropped_presentation_records += len(self.events_by_tick.pop(k, ()))
        if len(self.emit_timeline) > self.MAX_TIMELINE:
            drop = len(self.emit_timeline) - self.MAX_TIMELINE
            del self.emit_timeline[:drop]
            self.dropped_presentation_records += drop
        if len(self.room_loaded) > self.MAX_SCENE_EVENTS:
            del self.room_loaded[: len(self.room_loaded) - self.MAX_SCENE_EVENTS]
        if len(self.exit_transitions) > self.MAX_SCENE_EVENTS:
            del self.exit_transitions[: len(self.exit_transitions) - self.MAX_SCENE_EVENTS]
        for mapping in (self.patches_by_room, self.chr_packets_by_room):
            for room, lst in mapping.items():
                if len(lst) > self.MAX_PER_ROOM:
                    drop = len(lst) - self.MAX_PER_ROOM
                    del lst[:drop]
                    self.dropped_presentation_records += drop

    def sync(self) -> None:
        events = self.events
        n = len(events)
        if n < self.processed:
            # List shrank/replaced in place: rebuild from scratch.
            self._reset_index_data()
            self.processed = 0
        base = int(getattr(events, "base_index", 0))
        if self.processed < base:
            # Events before base_index were compacted before this consumer
            # processed them.  Record the explicit overflow and skip them
            # deterministically (no crash, no duplication).
            lost = base - self.processed
            self.lost_events += lost
            self.overflow_detected = True
            self.processed = base
        i = self.processed
        while i < n:
            ev = events[i]
            i += 1
            if not isinstance(ev, dict):
                continue
            etype = ev.get("type")
            if etype == "apu":
                continue
            raw_tick = ev.get("tick")
            tick_int: int | None
            try:
                tick_int = int(raw_tick) if raw_tick is not None else None
            except Exception:
                tick_int = None
            if tick_int is not None:
                self.events_by_tick.setdefault(tick_int, []).append(ev)
            name = ev.get("event")
            vals = ev.get("values")
            if not isinstance(vals, dict):
                vals = {}
            if etype == "emit":
                self.emit_timeline.append((tick_int, name))
                if name == "scene.room_loaded":
                    self.room_loaded.append((int(ev.get("tick", -1)), ev))
                    if "room" in vals:
                        self._ctx_room = int(vals["room"]) & 0xFF
                    continue
                if name == "ppu.patch_applied":
                    rec = {
                        "patch": int(vals.get("patch", -1)) & 0xFF,
                        "x_arg": int(vals.get("x", 0)) & 0xFF,
                        "y_arg": int(vals.get("y", 0)) & 0xFF,
                        "tick": int(ev.get("tick", 0)) if ev.get("tick") is not None else None,
                    }
                    self.patches_by_room.setdefault(self._ctx_room, []).append(rec)
                    continue
                if name == "ppu.chr_write":
                    addr = int(vals.get("addr", -1)) & 0x1FFF
                    data = [int(b) & 0xFF for b in (vals.get("data") or [])]
                    self.chr_packets_by_room.setdefault(self._ctx_room, []).append(
                        (ev.get("tick"), addr, data)
                    )
                    continue
            else:
                # Non-emit events may still carry room_loaded / exit_transition names.
                if name == "scene.room_loaded":
                    self.room_loaded.append((int(ev.get("tick", -1)), ev))
                elif name == "scene.exit_transition":
                    self.exit_transitions.append((int(ev.get("tick", -1)), ev))
                    continue
            if name == "scene.exit_transition":
                self.exit_transitions.append((int(ev.get("tick", -1)), ev))
        self.processed = n
        if i > 0:
            self._prune()
        if self._log_ref is not None:
            try:
                self._log_ref.ack_consumer(self._consumer_name, n)
            except Exception:
                pass

    # -- queries --------------------------------------------------------
    def patches_for_room(self, room_id: int, current_tick: int | None) -> list[dict[str, Any]]:
        raw = self.patches_by_room.get(int(room_id), ())
        out = []
        for rec in raw:
            tick = rec.get("tick")
            if current_tick is not None and tick is not None and int(tick) > int(current_tick):
                continue
            out.append(dict(rec))
        return out

    def latest_room_loaded(self, current_tick: int | None) -> dict[str, Any] | None:
        latest = None
        for tick, ev in self.room_loaded:
            if current_tick is None or tick <= int(current_tick):
                latest = ev
        return latest

    def latest_exit_transition(self, tick_limit: int) -> dict[str, Any] | None:
        trans = None
        for tick, ev in self.exit_transitions:
            if tick <= int(tick_limit):
                trans = ev
        return trans

    def chr_packets_for_room(self, room_id: int, current_tick: int | None) -> list[tuple[int, list[int]]]:
        if current_tick is None:
            return []
        out = []
        now = int(current_tick)
        for tick, addr, data in self.chr_packets_by_room.get(int(room_id), ()):
            if tick is not None and int(tick) >= now:
                continue
            out.append((addr, data))
        return out

    def emit_timeline_state(self, current_tick: int | None, redraw_event: str | None,
                            restore_event: str | None) -> bool:
        for tick, name in reversed(self.emit_timeline):
            if current_tick is not None and tick is not None and tick > int(current_tick):
                continue
            if redraw_event and name == redraw_event:
                return True
            if restore_event and name == restore_event:
                return False
        return False

    def events_at_tick(self, current_tick: int | None) -> list[dict[str, Any]]:
        if current_tick is None:
            return []
        return list(self.events_by_tick.get(int(current_tick), ()))

    def emit_events_at_tick(self, current_tick: int | None, event_name: str | None = None) -> list[dict[str, Any]]:
        if current_tick is None:
            return []
        evs = self.events_by_tick.get(int(current_tick), ())
        if event_name is None:
            return [e for e in evs if e.get("type") == "emit"]
        return [e for e in evs if e.get("type") == "emit" and e.get("event") == event_name]

    def sound_events_at_tick(self, current_tick: int | None, sfx_id: int | None = None) -> list[dict[str, Any]]:
        if current_tick is None:
            return []
        evs = self.events_by_tick.get(int(current_tick), ())
        out = []
        for e in evs:
            if e.get("type") != "sound":
                continue
            if sfx_id is not None:
                try:
                    if int(e.get("sfx_id", -1)) != int(sfx_id):
                        continue
                except Exception:
                    continue
            out.append(e)
        return out


def get_event_index(owner: Any, events: list[dict[str, Any]] | None,
                    initial_room: int = 0) -> PresentationEventIndex | None:
    """Return a cached/updated index for *events* owned by *owner*."""
    if events is None:
        return None
    cached = getattr(owner, "_presentation_event_index", None)
    if cached is not None and cached[0] is events:
        idx = cached[1]
        idx.sync()
        return idx
    idx = PresentationEventIndex(events, initial_room=initial_room)
    try:
        setattr(owner, "_presentation_event_index", (events, idx))
    except Exception:
        pass
    return idx
