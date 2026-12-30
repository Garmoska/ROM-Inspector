"""Versioned JSON save/load for the player-facing game shell.

Saves are only created at safe gameplay states (normal room gameplay, not
during room loading or inside a mini-game).  The payload stores every Game IR
state variable plus the non-APU event history required to reconstruct the
presentation (dynamic room patches / CHR packets), and validates the Game IR
version and SHA-256 on load so incompatible saves are rejected gracefully.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import GameIrRuntimeError
from ..runtime.engine import Engine, RunTrace
from ..runtime.event_log import EventLog
from .storage import atomic_write_json

SAVE_FORMAT = "dizzy-save"
SAVE_VERSION = 1


class SaveGameError(Exception):
    """Raised for corrupt, unsupported or incompatible save data."""


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_safe_save_state(vars: dict[str, int]) -> bool:
    """True when *vars* is a safe normal-room gameplay snapshot."""
    if not isinstance(vars, dict):
        return False
    if "scene.room_id" not in vars:
        return False
    if int(vars.get("scene.loading", 0)) != 0:
        return False
    if int(vars.get("mg.active", 0)) != 0:
        return False
    return True


def unsafe_save_reason(vars: dict[str, int]) -> str | None:
    if int(vars.get("scene.loading", 0)) != 0:
        return "room transition in progress"
    if int(vars.get("mg.active", 0)) != 0:
        return "mini-game active"
    if "scene.room_id" not in vars:
        return "no active room"
    return None


def _presentation_events(events: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    # EventLog keeps a bounded non-APU archive so presentation-only patches
    # survive APU-heavy sessions even after the main retained window rolls.
    src = events.presentation_events() if hasattr(events, "presentation_events") else events
    for ev in src:
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "apu":
            continue
        out.append(copy.deepcopy(ev))
    return out


def build_save_payload(engine: Engine, ir_path: str | Path) -> dict[str, Any]:
    if not is_safe_save_state(engine.vars):
        reason = unsafe_save_reason(engine.vars) or "unsafe state"
        raise SaveGameError(f"cannot save now: {reason}")
    ir_path = Path(ir_path)
    ir_version = str(engine.ir.get("ir_version", ""))
    try:
        ir_sha = file_sha256(ir_path)
    except OSError as exc:
        raise SaveGameError(f"cannot hash Game IR: {exc}") from exc
    vars_snapshot = {str(k): int(v) for k, v in engine.vars.items()}
    events = _presentation_events(engine.events)
    payload = {
        "format": SAVE_FORMAT,
        "version": SAVE_VERSION,
        "game_ir_version": ir_version,
        "game_ir_sha256": ir_sha,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "tick": int(engine.tick),
        "room_id": int(engine.vars.get("scene.room_id", 0)),
        "summary": {
            "room_id": int(engine.vars.get("scene.room_id", 0)),
            "score": int(engine.vars.get("score", 0)),
            "lives": int(engine.vars.get("player.life_count", 0)),
            "world_x": int(engine.vars.get("player.world_x", 0)),
        },
        "vars": vars_snapshot,
        "events": events,
    }
    # Ensure the payload is genuinely JSON serialisable before writing.
    try:
        json.dumps(payload)
    except (TypeError, ValueError) as exc:
        raise SaveGameError(f"cannot serialise save data: {exc}") from exc
    return payload


def validate_save_payload(payload: Any, ir_data: dict[str, Any],
                          ir_path: str | Path) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise SaveGameError("save file root is not an object")
    if payload.get("format") != SAVE_FORMAT:
        raise SaveGameError("not a Dizzy save file")
    version = payload.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise SaveGameError("invalid save version")
    if version != SAVE_VERSION:
        raise SaveGameError(
            f"unsupported save version {version}; this build expects version {SAVE_VERSION}"
        )
    current_version = str(ir_data.get("ir_version", ""))
    save_version = str(payload.get("game_ir_version", ""))
    if save_version != current_version:
        raise SaveGameError(
            f"incompatible save: created for Game IR {save_version or '?'}, "
            f"current Game IR is {current_version or '?'}"
        )
    try:
        current_sha = file_sha256(ir_path)
    except OSError as exc:
        raise SaveGameError(f"cannot verify Game IR: {exc}") from exc
    if str(payload.get("game_ir_sha256", "")) != current_sha:
        raise SaveGameError("incompatible save: Game IR checksum does not match the loaded game")
    var_defs = {v["id"]: v for v in ir_data.get("state", {}).get("variables", [])}
    raw_vars = payload.get("vars")
    if not isinstance(raw_vars, dict):
        raise SaveGameError("save file has no game state")
    missing = [vid for vid in var_defs if vid not in raw_vars]
    unknown = [vid for vid in raw_vars if vid not in var_defs]
    if missing:
        raise SaveGameError(f"corrupt save: missing {len(missing)} state variable(s) (e.g. {missing[0]})")
    if unknown:
        raise SaveGameError(f"corrupt save: unknown state variable {unknown[0]!r}")
    clean_vars: dict[str, int] = {}
    for vid, vd in var_defs.items():
        val = raw_vars[vid]
        if isinstance(val, bool) or not isinstance(val, int):
            raise SaveGameError(f"corrupt save: variable {vid!r} is not an integer")
        mask = 0xFF if vd.get("type") == "u8" else 0xFFFF
        if val < 0 or val > mask:
            raise SaveGameError(f"corrupt save: variable {vid!r} out of range")
        clean_vars[vid] = val
    tick = payload.get("tick")
    if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
        raise SaveGameError("corrupt save: invalid tick")
    events_raw = payload.get("events", [])
    if not isinstance(events_raw, list):
        raise SaveGameError("corrupt save: event history must be a list")
    clean_events: list[dict[str, Any]] = []
    for ev in events_raw:
        if isinstance(ev, dict) and ev.get("type") != "apu":
            clean_events.append(copy.deepcopy(ev))
    out = dict(payload)
    out["vars"] = clean_vars
    out["events"] = clean_events
    out["tick"] = int(tick)
    if "room_id" in payload:
        try:
            rid = int(payload["room_id"])
        except Exception as exc:
            raise SaveGameError("corrupt save: invalid room_id") from exc
        if rid != clean_vars.get("scene.room_id"):
            raise SaveGameError("corrupt save: room_id does not match game state")
    return out


def restore_engine_from_save(payload: dict[str, Any], ir_data: dict[str, Any],
                             resources: Any, *, audio_sink: Any = None) -> Engine:
    """Create a fresh Engine restored to the validated save payload."""
    engine = Engine(ir_data, resources, audio_sink=audio_sink)
    vars_in = payload["vars"]
    for vid, val in vars_in.items():
        if vid in engine.vars:
            engine.vars[vid] = int(val) & engine._masks[vid]
    engine.tick = int(payload.get("tick", 0))
    engine.events = EventLog(copy.deepcopy(payload.get("events", [])))
    engine.trace = RunTrace(
        initial_state=dict(engine.vars),
        snapshots=[],
        events=EventLog(list(engine.events)),
        final_state=dict(engine.vars),
        state_hashes=[engine.state_hash()],
    )
    engine._current_actions = set()
    engine._proc_stack = []
    engine._mg_saved_world = {}
    if hasattr(engine, "_dialog_prev_mask"):
        engine._dialog_prev_mask = int(engine.vars.get("dialog.input_prev", 0))
    return engine


class SaveManager:
    """Atomic versioned save file wrapper (default: <data_dir>/savegame.json)."""

    def __init__(self, path: str | Path | None = None, *, data_dir: str | Path | None = None) -> None:
        from .storage import default_data_dir
        self.data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        self.path = Path(path) if path is not None else self.data_dir / "savegame.json"
        self.last_error: str | None = None

    def exists(self) -> bool:
        return self.path.is_file()

    def save(self, engine: Engine, ir_path: str | Path) -> dict[str, Any]:
        payload = build_save_payload(engine, ir_path)
        try:
            atomic_write_json(self.path, payload)
        except OSError as exc:
            raise SaveGameError(f"could not write save file: {exc}") from exc
        return payload

    def load(self, ir_data: dict[str, Any], ir_path: str | Path) -> dict[str, Any]:
        self.last_error = None
        if not self.path.is_file():
            msg = "no save file found"
            self.last_error = msg
            raise SaveGameError(msg)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            msg = f"save file is corrupted: {exc}"
            self.last_error = msg
            raise SaveGameError(msg) from exc
        try:
            payload = validate_save_payload(raw, ir_data, ir_path)
        except SaveGameError as exc:
            self.last_error = str(exc)
            raise
        return payload

    def load_engine(self, ir_data: dict[str, Any], resources: Any,
                    ir_path: str | Path, *, audio_sink: Any = None) -> Engine:
        payload = self.load(ir_data, ir_path)
        try:
            return restore_engine_from_save(payload, ir_data, resources, audio_sink=audio_sink)
        except (GameIrRuntimeError, KeyError, ValueError) as exc:
            raise SaveGameError(f"could not restore save: {exc}") from exc

    def delete(self) -> bool:
        try:
            self.path.unlink(missing_ok=True)
            return True
        except OSError:
            return False
