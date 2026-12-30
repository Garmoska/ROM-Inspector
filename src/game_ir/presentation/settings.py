"""Player application settings persisted separately from gameplay saves."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .storage import atomic_write_json, default_data_dir

SETTINGS_FORMAT = "dizzy-settings"
SETTINGS_VERSION = 1

DEFAULT_SETTINGS: dict[str, Any] = {
    "format": SETTINGS_FORMAT,
    "version": SETTINGS_VERSION,
    "music_volume": 0.8,
    "sfx_volume": 0.8,
    "muted": False,
    "fullscreen": False,
    "scale": 3,
}


@dataclass
class AppSettings:
    music_volume: float = 0.8
    sfx_volume: float = 0.8
    muted: bool = False
    fullscreen: bool = False
    scale: int = 3

    def clamped(self) -> "AppSettings":
        return AppSettings(
            music_volume=max(0.0, min(1.0, float(self.music_volume))),
            sfx_volume=max(0.0, min(1.0, float(self.sfx_volume))),
            muted=bool(self.muted),
            fullscreen=bool(self.fullscreen),
            scale=max(1, min(6, int(self.scale))),
        )

    def to_dict(self) -> dict[str, Any]:
        c = self.clamped()
        return {
            "format": SETTINGS_FORMAT,
            "version": SETTINGS_VERSION,
            "music_volume": round(float(c.music_volume), 4),
            "sfx_volume": round(float(c.sfx_volume), 4),
            "muted": bool(c.muted),
            "fullscreen": bool(c.fullscreen),
            "scale": int(c.scale),
        }


def settings_from_dict(data: Any) -> tuple[AppSettings, str | None]:
    """Parse settings gracefully; returns (settings, error-or-None)."""
    if not isinstance(data, dict):
        return AppSettings().clamped(), "settings root is not an object"
    if data.get("format") != SETTINGS_FORMAT:
        return AppSettings().clamped(), "unrecognised settings format"
    version = data.get("version")
    if version != SETTINGS_VERSION:
        return AppSettings().clamped(), f"unsupported settings version {version!r}"
    try:
        music = float(data.get("music_volume", DEFAULT_SETTINGS["music_volume"]))
        sfx = float(data.get("sfx_volume", DEFAULT_SETTINGS["sfx_volume"]))
        muted = bool(data.get("muted", DEFAULT_SETTINGS["muted"]))
        fullscreen = bool(data.get("fullscreen", DEFAULT_SETTINGS["fullscreen"]))
        scale = int(data.get("scale", DEFAULT_SETTINGS["scale"]))
    except (TypeError, ValueError) as exc:
        return AppSettings().clamped(), f"invalid settings value: {exc}"
    return AppSettings(music, sfx, muted, fullscreen, scale).clamped(), None


class SettingsStore:
    """Load/save application settings; corrupt files fall back to defaults."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        defaults_path: str | Path | None = None,
        data_dir: str | Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        self.path = Path(path) if path is not None else self.data_dir / "settings.json"
        self.defaults_path = Path(defaults_path) if defaults_path is not None else None
        self.last_error: str | None = None

    def default_settings(self) -> AppSettings:
        if self.defaults_path is not None and self.defaults_path.is_file():
            try:
                data = json.loads(self.defaults_path.read_text(encoding="utf-8"))
                parsed, err = settings_from_dict(data)
                if err is None:
                    return parsed
            except Exception:
                pass
        return AppSettings().clamped()

    def load(self) -> AppSettings:
        self.last_error = None
        if not self.path.is_file():
            return self.default_settings()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.last_error = f"settings file could not be read: {exc}"
            return self.default_settings()
        parsed, err = settings_from_dict(data)
        if err is not None:
            self.last_error = err
            return self.default_settings()
        return parsed

    def save(self, settings: AppSettings) -> None:
        atomic_write_json(self.path, settings.to_dict())


__all__ = [
    "AppSettings",
    "DEFAULT_SETTINGS",
    "SETTINGS_FORMAT",
    "SETTINGS_VERSION",
    "SettingsStore",
    "copy",
    "default_data_dir",
    "settings_from_dict",
]
