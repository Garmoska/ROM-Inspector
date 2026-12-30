"""Bounded, stream-cursor-friendly event log for the deterministic runtime.

Historically ``Engine.events`` / ``RunTrace.events`` were unbounded Python
lists: the APU emits register-write events every tick, so long sessions grew
without limit.  ``EventLog`` keeps list-like semantics (absolute indices,
slicing, ``len`` as the monotonic emit cursor, iteration over the retained
window) while retaining only the most recent ``limit`` events.

Consumer safety (Phase 60-63)
-----------------------------
Consumers that read incrementally (``PresentationEventIndex``,
``AudioOutput``) register a cursor with :meth:`register_consumer` and call
:meth:`ack_consumer` after processing.  Compaction never drops events that a
registered consumer has not acknowledged.  A hard cap bounds memory even if a
consumer stalls; in that case the buffer still drops and the stalled
consumer's cursor falls below :attr:`base_index`, which every consumer checks
via :meth:`lost_before` / :meth:`since_with_status` so loss is explicit and
never silent.  Presentation (non-APU) events are additionally archived in a
separate bounded ring (:meth:`presentation_events`) so save/load can
reconstruct dynamic room patches after APU-heavy sessions.
"""
from __future__ import annotations

import copy
import os
from typing import Any, Iterator, overload

DEFAULT_EVENT_HISTORY_LIMIT = 65536
DEFAULT_PRESENTATION_ARCHIVE_LIMIT = 8192
_LIMIT_ENV = "GAME_IR_EVENT_HISTORY_LIMIT"
_PRES_LIMIT_ENV = "GAME_IR_PRESENTATION_EVENT_LIMIT"


def _resolve_limit(limit: int | None, env: str, default: int) -> int:
    if limit is not None:
        return max(1, int(limit))
    raw = os.environ.get(env)
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return default


class EventLog:
    """List-like bounded event history with absolute monotonic cursors."""

    __slots__ = ("_buf", "limit", "_base", "_total", "dropped_count",
                 "_consumers", "dropped_unacknowledged", "_pres_buf",
                 "presentation_limit")

    def __init__(self, initial: list[dict[str, Any]] | None = None,
                 limit: int | None = None,
                 presentation_limit: int | None = None) -> None:
        self.limit = _resolve_limit(limit, _LIMIT_ENV, DEFAULT_EVENT_HISTORY_LIMIT)
        self.presentation_limit = _resolve_limit(
            presentation_limit, _PRES_LIMIT_ENV, DEFAULT_PRESENTATION_ARCHIVE_LIMIT)
        self._buf: list[dict[str, Any]] = []
        self._base = 0
        self._total = 0
        self.dropped_count = 0
        self.dropped_unacknowledged = 0
        self._consumers: dict[str, int] = {}
        self._pres_buf: list[dict[str, Any]] = []
        if initial:
            for ev in initial:
                self.append(ev)

    # -- consumer registry ----------------------------------------------
    def register_consumer(self, name: str, cursor: int = 0) -> int:
        """Register (or update) an incremental consumer cursor.

        Returns the consumer's effective cursor: if it fell behind the
        retained window it is clamped to ``base_index`` and the lost count is
        available via :meth:`lost_before`.
        """
        c = max(0, int(cursor))
        self._consumers[str(name)] = c
        return max(c, self._base)

    def ack_consumer(self, name: str, cursor: int) -> None:
        self._consumers[str(name)] = max(0, int(cursor))
        self._trim_after_ack()

    def unregister_consumer(self, name: str) -> None:
        self._consumers.pop(str(name), None)

    def consumer_cursor(self, name: str) -> int | None:
        return self._consumers.get(str(name))

    def consumer_lag(self, name: str) -> int:
        c = self._consumers.get(str(name))
        if c is None:
            return 0
        return max(0, self._total - c)

    def lost_before(self, cursor: int) -> int:
        """Number of events compacted away before absolute *cursor*."""
        return max(0, min(self._base, self._total) - max(0, int(cursor)))

    def since_with_status(self, cursor: int | None = None) -> tuple[list[dict[str, Any]], int]:
        c = 0 if cursor is None else max(0, int(cursor))
        lost = self.lost_before(c)
        return self[c:], lost

    # -- basic list API --------------------------------------------------
    def append(self, ev: dict[str, Any]) -> None:
        self._buf.append(ev)
        if isinstance(ev, dict) and ev.get("type") != "apu":
            self._pres_buf.append(ev)
            if len(self._pres_buf) > self.presentation_limit:
                drop = len(self._pres_buf) - self.presentation_limit
                del self._pres_buf[:drop]
        self._total += 1
        self._trim()

    def _trim(self) -> None:
        overflow = len(self._buf) - self.limit
        if overflow <= 0:
            return
        protected = min(self._consumers.values()) if self._consumers else self._total
        can_drop = max(0, min(len(self._buf), protected - self._base))
        # Historical chunked trimming (no lagging consumers): amortises slicing.
        desired = min(overflow + max(0, self.limit // 8), len(self._buf))
        drop = min(desired, can_drop)
        # Hard memory bound: if a stalled consumer holds everything past the
        # limit, cap at 4x limit and record the explicit unacknowledged loss.
        hard_cap = max(self.limit * 4, self.limit + 1024)
        if len(self._buf) > hard_cap:
            hard_drop = len(self._buf) - hard_cap
            self.dropped_unacknowledged += hard_drop
            drop = max(drop, hard_drop)
        if drop <= 0:
            return
        del self._buf[:drop]
        self._base += drop
        self.dropped_count += drop
        # Clamp registered consumer cursors so they see the explicit loss.
        for name, c in list(self._consumers.items()):
            if c < self._base:
                self._consumers[name] = self._base

    def _trim_after_ack(self) -> None:
        # Re-evaluate after a consumer ack catches up.
        if len(self._buf) > self.limit:
            self._trim()

    def extend(self, items: list[dict[str, Any]]) -> None:
        for ev in items:
            self.append(ev)

    def clear(self) -> None:
        # Mirror list.clear(): indices restart at zero and outstanding
        # consumers observe a freshly truncated log.
        self._buf.clear()
        self._pres_buf.clear()
        self._base = 0
        self._total = 0
        self.dropped_count = 0
        self.dropped_unacknowledged = 0
        self._consumers.clear()

    def __bool__(self) -> bool:
        return bool(self._buf)

    def __len__(self) -> int:
        return self._total

    @property
    def base_index(self) -> int:
        return self._base

    @property
    def retained(self) -> list[dict[str, Any]]:
        return self._buf

    def total_emitted(self) -> int:
        return self._total

    def presentation_events(self) -> list[dict[str, Any]]:
        """Bounded archive of recent non-APU events (save/load reconstruction)."""
        return list(self._pres_buf)

    # -- indexing / slicing ---------------------------------------------
    def _clamp_index(self, idx: int) -> int:
        if idx < 0:
            idx += self._total
        return idx

    @overload
    def __getitem__(self, key: int) -> dict[str, Any] | None: ...

    @overload
    def __getitem__(self, key: slice) -> list[dict[str, Any]]: ...

    def __getitem__(self, key: int | slice) -> Any:
        if isinstance(key, slice):
            start = key.start
            stop = key.stop
            step = key.step
            n = self._total
            start = 0 if start is None else self._clamp_index(start)
            stop = n if stop is None else self._clamp_index(stop)
            start = max(start, self._base)
            stop = min(max(stop, self._base), n)
            if start >= stop:
                return []
            rel_start = start - self._base
            rel_stop = stop - self._base
            return self._buf[rel_start:rel_stop:step]
        idx = self._clamp_index(int(key))
        if idx < 0 or idx >= self._total:
            raise IndexError("event index out of range")
        if idx < self._base:
            return None
        return self._buf[idx - self._base]

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(list(self._buf))

    def __reversed__(self) -> Iterator[dict[str, Any]]:
        return reversed(list(self._buf))

    def __contains__(self, item: object) -> bool:
        return item in self._buf

    def __eq__(self, other: object) -> bool:
        if isinstance(other, EventLog):
            return (self._total == other._total and list(self._buf) == list(other._buf))
        if isinstance(other, (list, tuple)):
            if len(other) == self._total:
                return list(self._buf) == list(other)
            if len(other) > self._total:
                return list(self._buf) == list(other[-len(self._buf):]) if self._buf else False
            return list(self._buf) == list(other)
        return NotImplemented

    def __repr__(self) -> str:
        return (f"EventLog(len={self._total}, retained={len(self._buf)}, "
                f"base={self._base}, limit={self.limit}, consumers={len(self._consumers)})")

    # -- streaming helpers ----------------------------------------------
    def cursor(self) -> int:
        return self._total

    def since(self, cursor: int | None = None) -> list[dict[str, Any]]:
        """Return events appended at or after absolute *cursor* (retained)."""
        c = 0 if cursor is None else int(cursor)
        return self[c:]

    def iter_since(self, cursor: int | None = None) -> Iterator[dict[str, Any]]:
        for ev in self.since(cursor):
            yield ev

    def truncate_to(self, keep_last: int) -> None:
        if keep_last < 0:
            keep_last = 0
        if len(self._buf) > keep_last:
            drop = len(self._buf) - keep_last
            del self._buf[:drop]
            self._base += drop
            self.dropped_count += drop

    # -- copying ---------------------------------------------------------
    def copy(self) -> "EventLog":
        out = EventLog(limit=self.limit, presentation_limit=self.presentation_limit)
        out._buf = [dict(e) if isinstance(e, dict) else copy.deepcopy(e) for e in self._buf]
        out._pres_buf = [dict(e) if isinstance(e, dict) else copy.deepcopy(e) for e in self._pres_buf]
        out._base = self._base
        out._total = self._total
        out.dropped_count = self.dropped_count
        out.dropped_unacknowledged = self.dropped_unacknowledged
        out._consumers = dict(self._consumers)
        return out

    def __copy__(self) -> "EventLog":
        out = EventLog(limit=self.limit, presentation_limit=self.presentation_limit)
        out._buf = list(self._buf)
        out._pres_buf = list(self._pres_buf)
        out._base = self._base
        out._total = self._total
        out.dropped_count = self.dropped_count
        out.dropped_unacknowledged = self.dropped_unacknowledged
        out._consumers = dict(self._consumers)
        return out

    def __deepcopy__(self, memo: dict[int, Any]) -> "EventLog":
        out = EventLog(limit=self.limit, presentation_limit=self.presentation_limit)
        memo[id(self)] = out
        out._buf = copy.deepcopy(self._buf, memo)
        out._pres_buf = copy.deepcopy(self._pres_buf, memo)
        out._base = self._base
        out._total = self._total
        out.dropped_count = self.dropped_count
        out.dropped_unacknowledged = self.dropped_unacknowledged
        out._consumers = dict(self._consumers)
        return out
