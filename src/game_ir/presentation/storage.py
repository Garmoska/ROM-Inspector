"""Small filesystem helpers for player-facing settings and save data."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def default_data_dir() -> Path:
    """Per-user writable directory for settings/saves (overridable)."""
    env = os.environ.get("DIZZY_DATA_DIR")
    if env:
        return Path(env).expanduser()
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "DizzyReconstruction"
    return Path.home() / ".dizzy_reconstruction"


def atomic_write_json(path: str | Path, payload: Any) -> None:
    """Write JSON atomically via a temporary file in the same directory."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp, target)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        raise
