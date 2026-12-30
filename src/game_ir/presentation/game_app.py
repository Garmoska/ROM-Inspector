"""Player-facing desktop application shell for the Dizzy Game IR runtime.

This module turns the deterministic Game IR v0.22 engine into a normal desktop
game application: title screen, New Game / Continue, Options, pause overlay,
game-over flow, versioned save/load, full keyboard + controller input, and
NES APU music/SFX playback.  Simulation remains entirely in
:mod:`game_ir.runtime.engine`; this layer only handles presentation and
application lifecycle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

if sys.platform == "win32":
    try:  # pragma: no cover - Windows-only display hint
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    except Exception:
        pass

from ..errors import GameIrError, GameIrResourceError, GameIrRuntimeError, GameIrValidationError
from ..loader import load_game_ir
from ..runtime.engine import Engine
from ..systems.resources import ResourceManager
from .audio_output import AudioOutput, NullAudioOutput
from .controller import ControllerManager
from .input_adapter import InputAdapter, default_key_bindings
from .overlay import build_debug_lines, render_overlay
from .renderer import Room0Renderer
from .savegame import (SaveGameError, SaveManager, build_save_payload,
                       is_safe_save_state, restore_engine_from_save,
                       unsafe_save_reason, validate_save_payload)
from .session import Room0Session
from .scheduler import FixedStepScheduler
from .settings import AppSettings, SettingsStore
from .storage import default_data_dir

WIDTH = 256
HEIGHT = 224
DEFAULT_DATA_DIR = default_data_dir
_APP_METADATA_CACHE: dict[str, str] | None = None


def application_metadata() -> dict[str, str]:
    """Presentation titles loaded from release/config/application.json."""
    global _APP_METADATA_CACHE
    if _APP_METADATA_CACHE is not None:
        return dict(_APP_METADATA_CACHE)
    meta = {
        "title": "Dizzy NES Reconstruction",
        "title_line": "DIZZY",
        "title_big": "DIZZY",
        "subtitle": "NES RECONSTRUCTION",
        "window_title": "Dizzy NES Reconstruction",
    }
    path = release_root() / "config" / "application.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for key in meta:
                if isinstance(data.get(key), str) and data[key]:
                    meta[key] = data[key]
    except Exception:
        pass
    _APP_METADATA_CACHE = dict(meta)
    return meta

STATE_TITLE = "title"
STATE_OPTIONS = "options"
STATE_PLAYING = "playing"
STATE_PAUSED = "paused"
STATE_GAME_OVER = "game_over"
STATE_ENDING = "ending"

_JOYSTICK_EVENT_TYPES: tuple[str, ...] = (
    "JOYDEVICEADDED", "JOYDEVICEREMOVED", "JOYBUTTONDOWN", "JOYBUTTONUP",
    "JOYHATMOTION", "JOYAXISMOTION",
)


def bundle_root() -> Path:
    """Root containing bundled release resources (source tree or PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[3]


def release_root() -> Path:
    return bundle_root() / "release"


def default_release_game_ir_path() -> Path:
    # Current additive release Game IR v0.22.2 (Phase 64-67 animation
    # transition correction).  Historical v0.22.1 and v0.22.0 copies remain
    # preserved under release/game_ir_0_22_1/ and release/game_ir/.
    return release_root() / "game_ir_0_22_2" / "game_ir.json"


def default_settings_path() -> Path:
    return release_root() / "config" / "default_settings.json"


def resolve_game_ir_path(path: str | Path | None = None) -> Path:
    """Resolve explicit Game IR or the bundled v0.22 release IR (never v0.15)."""
    if path is not None and str(path) != "":
        return Path(path)
    return default_release_game_ir_path()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_cpu_addr(value: Any) -> int | None:
    if value is None:
        return None
    try:
        if isinstance(value, str) and value.strip().startswith("$"):
            return int(value.strip()[1:], 16)
        return int(value)
    except Exception:
        return None


def prime_audio_from_engine(audio: AudioOutput, engine: Engine) -> int:
    """Approximate the APU register state from restored engine variables.

    Used after loading a save so sustained notes start at the right pitch
    before the next driver tick writes its own registers.
    """
    vars_ = engine.vars
    cfg = engine.audio_driver_cfg
    if not isinstance(cfg, dict):
        return 0
    song_req_var = (cfg.get("globals") or {}).get("song_request")
    if not song_req_var or int(vars_.get(song_req_var, 0)) != 0xAB:
        return 0
    tables = cfg.get("tables") or {}
    try:
        music_table = engine.res.table_values(tables["music_instruments"])
        sfx_table = engine.res.table_values(tables["sfx_instruments"])
    except Exception:
        return 0
    music_base = _parse_cpu_addr(cfg.get("music_instruments_base_cpu"))
    sfx_base = _parse_cpu_addr(cfg.get("sfx_instruments_base_cpu"))
    mus_off = 2 if music_base is not None else 2
    sfx_off = 2 if sfx_base is not None else 2
    writes: list[tuple[int, int]] = [(0x4015, 0x0F)]
    for i in range(4):
        sfx_active = int(vars_.get(f"audio.ch{i}.sfx_active", 0)) & 0xFF
        sfx_id = int(vars_.get(f"audio.ch{i}.sfx_id", 0)) & 0xFF
        is_sfx = sfx_active == 0xAB or sfx_id not in (0, 0xAB)
        y = int(vars_.get(f"audio.ch{i}.instrument", 0)) & 0xFF
        table = sfx_table if is_sfx else music_table
        off = sfx_off if is_sfx else mus_off
        idx = y + off
        base_val = int(table[idx]) & 0xFF if 0 <= idx < len(table) else 0
        env = int(vars_.get(f"audio.ch{i}.envelope_current", 0)) & 0xFF
        ctrl = (base_val | env) & 0xFF
        low = int(vars_.get(f"audio.ch{i}.note_low_cur", 0)) & 0xFF
        high = int(vars_.get(f"audio.ch{i}.note_high_cur", 0)) & 0xFF
        if i == 0:
            writes.extend(((0x4000, ctrl), (0x4001, 0), (0x4002, low), (0x4003, high)))
        elif i == 1:
            writes.extend(((0x4004, ctrl), (0x4005, 0), (0x4006, low), (0x4007, high)))
        elif i == 2:
            writes.extend(((0x4008, ctrl), (0x400A, low), (0x400B, high)))
        else:
            writes.extend(((0x400C, ctrl), (0x400E, low), (0x400F, high)))
    return audio.feed_writes(writes, vars_)


class GameApplication:
    """Application state machine and presentation controller."""

    def __init__(
        self,
        game_ir_path: str | Path | None = None,
        *,
        data_dir: str | Path | None = None,
        settings_store: SettingsStore | None = None,
        save_manager: SaveManager | None = None,
        audio_enabled: bool = True,
        show_overlay: bool = False,
        start_screen: str = STATE_TITLE,
        scale_override: int | None = None,
        fullscreen_override: bool | None = None,
        input_adapter: InputAdapter | None = None,
        controller: ControllerManager | None = None,
        audio: AudioOutput | None = None,
    ) -> None:
        self.ir_path = Path(resolve_game_ir_path(game_ir_path)).resolve()
        if not self.ir_path.is_file():
            raise GameIrValidationError(
                f"Game IR document not found: {self.ir_path}. "
                f"Required release resources are missing from {release_root()}."
            )
        self.document = load_game_ir(self.ir_path)
        self.ir_data: dict[str, Any] = self.document.data
        self.ir_version = str(self.ir_data.get("ir_version", ""))
        self.scenes = list(self.ir_data.get("scenes", []))
        self.room_count = len(self.scenes)
        # Validate/extract all required resources at startup so missing files
        # fail with a clear user-facing error before the window opens.
        self.resources = ResourceManager(self.ir_data, self.ir_path.parent)
        self.renderer = Room0Renderer(self.ir_data, self.resources)

        self.data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        self.settings_store = settings_store or SettingsStore(
            data_dir=self.data_dir, defaults_path=default_settings_path(),
        )
        self.save_manager = save_manager or SaveManager(data_dir=self.data_dir)
        self.settings = self.settings_store.load()
        self.scale_override = scale_override
        self.fullscreen_override = fullscreen_override
        self.display_dirty = False

        self.input_adapter = input_adapter or InputAdapter.from_ir_input(
            self.ir_data.get("input", {}), key_bindings=default_key_bindings(),
        )
        self.controller = controller or ControllerManager()
        self.controller.init()
        if audio is not None:
            self.audio = audio
        elif audio_enabled:
            self.audio = AudioOutput(
                enabled=True,
                music_volume=self.settings.music_volume,
                sfx_volume=self.settings.sfx_volume,
                muted=self.settings.muted,
            )
        else:
            self.audio = NullAudioOutput()
        self.audio.set_volumes(self.settings.music_volume, self.settings.sfx_volume, self.settings.muted)

        self.running = True
        self.state = STATE_TITLE
        self.session: Room0Session | None = None
        self._audio_cursor = 0
        self._last_audio_tick = 0
        self.show_overlay = bool(show_overlay)
        self.restart_count = 0
        self.overlay_toggle_count = 0
        self._pg: Any = None
        self._logical: Any = None
        self._fonts: dict[int, Any] = {}
        self._title_surface: Any = None
        self._title_bg_built = False
        self._title_save_valid = False
        self.title_message = ""
        self.title_index = 0
        self.options_index = 0
        self.options_message = ""
        self.options_return_state = STATE_TITLE
        self.pause_index = 0
        self.pause_message = ""
        self.gameover_index = 0
        # Phase 60-63 presentation state.
        self.ending_page = 0
        self.ending_timer = 0.0
        self.ending_pages: list[str] = []
        self._ending_scheduler = FixedStepScheduler(hz=60.0)
        self._pickup_toast = ""
        self._pickup_toast_frames = 0
        self._title_completed = False
        self._refresh_save_availability()

        if start_screen == STATE_PLAYING or start_screen == "game":
            self.new_game()
        elif start_screen == STATE_OPTIONS:
            self.state = STATE_OPTIONS
        else:
            self.state = STATE_TITLE

    # -- pygame helper --------------------------------------------------
    def _pgmod(self) -> Any:
        if self._pg is None:
            import pygame
            self._pg = pygame
        return self._pg

    def close(self) -> None:
        try:
            self.audio.close()
        except Exception:
            pass
        if self._pg is not None:
            try:
                self._pg.quit()
            except Exception:
                pass

    # -- diagnostics / window metadata ---------------------------------
    def diagnostics(self) -> dict[str, Any]:
        try:
            import pygame
            pg_version = pygame.version.ver
        except Exception:
            pg_version = None
        return {
            "title": application_metadata()["title"],
            "game_ir_path": str(self.ir_path),
            "game_ir_version": self.ir_version,
            "game_ir_sha256": sha256_file(self.ir_path),
            "scenes": self.room_count,
            "rooms": sorted(int(s.get("room_id", 0)) for s in self.scenes if "room_id" in s),
            "release_root": str(release_root()),
            "data_dir": str(self.data_dir),
            "audio_available": bool(getattr(self.audio, "available", False)),
            "audio_error": getattr(self.audio, "error", None),
            "pygame_version": pg_version,
            "save_path": str(self.save_manager.path),
            "settings_path": str(self.settings_store.path),
        }

    def window_caption(self) -> str:
        meta = application_metadata()
        return f"{meta['window_title']} (Game IR v{self.ir_version}, {self.room_count} rooms)"

    # -- save availability ---------------------------------------------
    def _refresh_save_availability(self) -> bool:
        if not self.save_manager.exists():
            self._title_save_valid = False
            return False
        try:
            payload = self.save_manager.load(self.ir_data, self.ir_path)
            self._title_save_valid = True
            self._title_completed = bool(int((payload.get("vars") or {}).get("ending.completed", 0)))
            return True
        except SaveGameError as exc:
            self._title_save_valid = False
            self._title_completed = False
            if str(exc) != "no save file found":
                self.title_message = f"Save unavailable: {exc}"
            return False

    # -- lifecycle operations ------------------------------------------
    def _make_session(self) -> Room0Session:
        self.input_adapter.clear()
        session = Room0Session(
            self.ir_path,
            audio_sink=None,
            input_adapter=self.input_adapter,
            resources=self.resources,
            renderer=self.renderer,
        )
        session.scheduler.reset()
        return session

    def new_game(self) -> None:
        """Start a genuine fresh Game IR v0.22 new game in room 0x00."""
        self.controller.reset_state()
        self.input_adapter.on_focus_lost()
        session = self._make_session()
        # Fresh Engine() starts from the Game IR initial state (room 0x00,
        # score 0, two lives, empty inventory/queues, clean timers/secrets).
        self.session = session
        self._audio_cursor = 0
        self._last_audio_tick = session.engine.tick
        self.audio.paused = False
        self.audio.reset_stream()
        self._audio_cursor = self.audio.process_engine_events(
            session.engine.events, 0, session.engine.vars,
        )
        self.state = STATE_PLAYING
        self.pause_index = 0
        self.pause_message = ""
        self.gameover_index = 0

    def restart_game(self) -> None:
        self.restart_count += 1
        self.new_game()

    def continue_game(self) -> bool:
        self.controller.reset_state()
        self.input_adapter.on_focus_lost()
        try:
            payload = self.save_manager.load(self.ir_data, self.ir_path)
            session = self._make_session()
            restored = restore_engine_from_save(
                payload, session.ir_data, session.resources, audio_sink=None,
            )
            session.engine = restored
            session.scheduler.reset()
            session.last_actions = frozenset()
        except (SaveGameError, GameIrError) as exc:
            self.title_message = f"Continue failed: {exc}"
            self.state = STATE_TITLE
            self._refresh_save_availability()
            return False
        self.session = session
        self.audio.paused = False
        self.audio.reset_stream()
        prime_audio_from_engine(self.audio, session.engine)
        self._audio_cursor = len(session.engine.events)
        self._last_audio_tick = session.engine.tick
        self.audio.current_music_id = int(session.engine.vars.get("audio.current_song", 0)) & 0xFF
        self.state = STATE_PLAYING
        self.pause_index = 0
        self.pause_message = ""
        self.title_message = ""
        return True

    def pause(self) -> None:
        if self.state != STATE_PLAYING or self.session is None:
            return
        self.state = STATE_PAUSED
        self.pause_index = 0
        self.pause_message = ""
        self.audio.pause()
        self.input_adapter.on_focus_lost()
        self.controller.reset_state()

    def resume(self) -> None:
        if self.state != STATE_PAUSED:
            return
        self.state = STATE_PLAYING
        self.pause_message = ""
        self.input_adapter.on_focus_lost()
        self.controller.reset_state()
        self.audio.resume()

    def save_game(self) -> tuple[bool, str]:
        if self.session is None:
            return False, "No game in progress."
        try:
            self.save_manager.save(self.session.engine, self.ir_path)
        except SaveGameError as exc:
            return False, f"Cannot save: {exc}"
        self._title_save_valid = True
        self.title_message = ""
        return True, "Game saved."

    def return_to_title(self) -> None:
        self.audio.pause()
        self.session = None
        self.state = STATE_TITLE
        self.title_index = 0
        self.title_message = ""
        self.options_index = 0
        self.pause_index = 0
        self.gameover_index = 0
        self.input_adapter.on_focus_lost()
        self.controller.reset_state()
        self._refresh_save_availability()

    def _enter_game_over(self) -> None:
        if self.state == STATE_GAME_OVER:
            return
        self.state = STATE_GAME_OVER
        self.gameover_index = 0
        self.audio.pause()
        self.input_adapter.on_focus_lost()
        self.controller.reset_state()

    # -- options --------------------------------------------------------
    def option_items(self) -> list[tuple[str, str, str]]:
        s = self.settings
        return [
            ("music", "Music Volume", f"{int(round(s.music_volume * 100)):3d}%"),
            ("sfx", "SFX Volume", f"{int(round(s.sfx_volume * 100)):3d}%"),
            ("mute", "Mute", "ON" if s.muted else "OFF"),
            ("fullscreen", "Fullscreen", "ON" if s.fullscreen else "OFF"),
            ("scale", "Window Scale", f"{int(s.scale)}x"),
            ("back", "Back", ""),
        ]

    def _save_settings(self) -> None:
        try:
            self.settings_store.save(self.settings)
            self.options_message = ""
        except Exception as exc:
            self.options_message = f"Could not save settings: {exc}"
        self.audio.set_volumes(self.settings.music_volume, self.settings.sfx_volume, self.settings.muted)

    def _adjust_option(self, item: str, delta: int) -> None:
        s = self.settings
        changed = True
        if item == "music":
            s.music_volume = round(max(0.0, min(1.0, s.music_volume + delta * 0.1)), 2)
        elif item == "sfx":
            s.sfx_volume = round(max(0.0, min(1.0, s.sfx_volume + delta * 0.1)), 2)
        elif item == "scale":
            s.scale = max(1, min(5, int(s.scale) + delta))
            self.display_dirty = True
        elif item == "mute":
            s.muted = not s.muted
        elif item == "fullscreen":
            s.fullscreen = not s.fullscreen
            self.display_dirty = True
        else:
            changed = False
        if changed:
            self._save_settings()

    def _toggle_option(self, item: str) -> None:
        s = self.settings
        if item == "mute":
            s.muted = not s.muted
            self._save_settings()
        elif item == "fullscreen":
            s.fullscreen = not s.fullscreen
            self.display_dirty = True
            self._save_settings()
        elif item == "back":
            self.state = self.options_return_state
            self.options_message = ""
            self.input_adapter.on_focus_lost()
            self.controller.reset_state()
        elif item in ("music", "sfx"):
            # Toggling a volume has no boolean meaning; treat confirm as no-op.
            pass

    # -- simulation tick ------------------------------------------------
    def _item_name_text(self, record_index: int) -> str:
        names = {}
        ext = self.ir_data.get("extensions", {})
        if isinstance(ext, dict):
            p60 = ext.get("phase60_63")
            if isinstance(p60, dict):
                names = p60.get("item_names", {}) or {}
        rec = names.get(str(int(record_index))) if isinstance(names, dict) else None
        if isinstance(rec, dict) and rec.get("name"):
            return str(rec["name"]).replace(" / ", " ")
        return ""

    def _on_tick(self, trace: Any) -> None:
        session = self.session
        if session is None:
            return
        engine = session.engine
        self._audio_cursor = self.audio.process_engine_events(
            engine.events, self._audio_cursor, engine.vars,
        )
        self._last_audio_tick = engine.tick
        if self._pickup_toast_frames > 0:
            self._pickup_toast_frames -= 1
        game_over = False
        room_loaded = False
        for ev in trace.events:
            if ev.get("type") == "emit":
                name = ev.get("event")
                if name == "game.over":
                    game_over = True
                elif name == "scene.room_loaded":
                    room_loaded = True
                elif name == "object.picked_up":
                    vals = ev.get("values") or {}
                    nm = self._item_name_text(int(vals.get("record_index", -1)))
                    if nm and nm.upper() != "NOTHING":
                        self._pickup_toast = "Picked up: " + nm
                        self._pickup_toast_frames = 120
        if not game_over and int(engine.vars.get("player.life_count", 0)) == 0xFF:
            game_over = True
        if game_over:
            self._enter_game_over()
            return
        if room_loaded and is_safe_save_state(engine.vars):
            try:
                self.save_manager.save(engine, self.ir_path)
                self._title_save_valid = True
            except SaveGameError:
                pass
        if (self.state == STATE_PLAYING
                and int(engine.vars.get("ending.ready", 0)) == 1
                and int(engine.vars.get("mg.active", 0)) == 0
                and int(engine.vars.get("scene.loading", 0)) == 0):
            self._enter_ending()

    # -- ending / credits ----------------------------------------------
    def _enter_ending(self) -> None:
        if self.session is None:
            return
        engine = self.session.engine
        pages = engine.ending_pages() if hasattr(engine, "ending_pages") else []
        if hasattr(engine, "begin_ending"):
            engine.begin_ending()
        self.ending_pages = list(pages) if pages else [" THE END"]
        self.ending_page = 0
        self.ending_timer = 0.0
        self._ending_scheduler.reset()
        self.state = STATE_ENDING
        self.audio.paused = False
        self.input_adapter.on_focus_lost()
        self.controller.reset_state()

    def _advance_ending(self, elapsed_seconds: float) -> int:
        session = self.session
        if session is None:
            return 0
        engine = session.engine

        def tick() -> None:
            if self.state != STATE_ENDING or self.session is None:
                return
            engine.ending_tick()
            self._audio_cursor = self.audio.process_engine_events(
                engine.events, self._audio_cursor, engine.vars,
            )
            self._last_audio_tick = engine.tick

        return self._ending_scheduler.advance(max(0.0, float(elapsed_seconds)), tick)

    def _finish_ending(self) -> None:
        session = self.session
        if session is not None:
            engine = session.engine
            engine.complete_ending()
            try:
                if is_safe_save_state(engine.vars):
                    self.save_manager.save(engine, self.ir_path)
                    self._title_save_valid = True
                    self._title_completed = True
            except SaveGameError:
                pass
        self.return_to_title()
        self.title_message = "Adventure Complete!"
        self._title_completed = True

    def _handle_ending_presses(self, presses: set[str], ticks: int) -> None:
        elapsed = ticks / 60.0
        self.ending_timer += elapsed
        advance = bool(presses & {"a", "b", "start"})
        if self.ending_timer >= 4.5:
            advance = True
        if "up" in presses and self.ending_page > 0:
            self.ending_page -= 1
            self.ending_timer = 0.0
        if advance:
            if self.ending_page + 1 >= max(1, len(self.ending_pages)):
                self._finish_ending()
            else:
                self.ending_page += 1
                self.ending_timer = 0.0

    def _advance_playing(self, elapsed_seconds: float) -> int:
        if self.session is None:
            return 0
        session = self.session

        def tick() -> None:
            if self.state != STATE_PLAYING or self.session is None:
                return
            actions = session.input_adapter.sample_actions()
            actions.discard("pause")
            trace = session.step(actions)
            self._on_tick(trace)

        return session.scheduler.advance(max(0.0, float(elapsed_seconds)), tick)

    # -- input ----------------------------------------------------------
    def handle_event(self, event: Any) -> None:
        pg = self._pgmod()
        etype = getattr(event, "type", None)
        if etype == pg.QUIT:
            self.running = False
            return
        focus_lost = getattr(pg, "WINDOWFOCUSLOST", None)
        if focus_lost is not None and etype == focus_lost:
            self.input_adapter.on_focus_lost()
            self.controller.reset_state()
            return
        if etype == pg.KEYDOWN:
            if getattr(event, "key", None) in (pg.K_F3, pg.K_BACKQUOTE):
                if not bool(getattr(event, "repeat", False)):
                    self.show_overlay = not self.show_overlay
                    self.overlay_toggle_count += 1
                return
            self.input_adapter.on_key_down(event.key, repeated=bool(getattr(event, "repeat", False)))
            return
        if etype == pg.KEYUP:
            self.input_adapter.on_key_up(event.key)
            return
        for name in _JOYSTICK_EVENT_TYPES:
            code = getattr(pg, name, None)
            if code is not None and etype == code:
                self.controller.handle_event(event, self.input_adapter)
                return

    def _title_items(self) -> list[tuple[str, str]]:
        items = [("new", "New Game")]
        if self._title_save_valid:
            items.append(("continue", "Continue"))
        items.append(("options", "Options"))
        items.append(("exit", "Exit"))
        return items

    def _handle_title_presses(self, presses: set[str]) -> None:
        items = self._title_items()
        n = len(items)
        if n and self.title_index >= n:
            self.title_index = n - 1
        if "up" in presses:
            self.title_index = (self.title_index - 1) % n
        if "down" in presses:
            self.title_index = (self.title_index + 1) % n
        confirm = bool(presses & {"a", "start"})
        if "pause" in presses and not confirm:
            self.running = False
            return
        if confirm and n:
            action = items[self.title_index][0]
            if action == "new":
                self.new_game()
            elif action == "continue":
                self.continue_game()
            elif action == "options":
                self.options_return_state = STATE_TITLE
                self.state = STATE_OPTIONS
                self.options_index = 0
                self.options_message = ""
                self.input_adapter.on_focus_lost()
                self.controller.reset_state()
            elif action == "exit":
                self.running = False

    def _handle_options_presses(self, presses: set[str]) -> None:
        items = self.option_items()
        n = len(items)
        if "up" in presses:
            self.options_index = (self.options_index - 1) % n
        if "down" in presses:
            self.options_index = (self.options_index + 1) % n
        item = items[self.options_index][0]
        if "left" in presses:
            self._adjust_option(item, -1)
        if "right" in presses:
            self._adjust_option(item, +1)
        confirm = bool(presses & {"a", "start"})
        if not confirm and ("b" in presses or "pause" in presses):
            self._toggle_option("back")
            return
        if confirm:
            if item == "back":
                self._toggle_option("back")
            elif item in ("mute", "fullscreen"):
                self._toggle_option(item)
            elif item in ("music", "sfx"):
                self._adjust_option(item, +1)
            elif item == "scale":
                self._adjust_option(item, +1)
                if int(self.settings.scale) > 5:
                    self.settings.scale = 1
                    self._save_settings()

    def _handle_pause_presses(self, presses: set[str]) -> None:
        items = ["Resume", "Restart", "Save Game", "Return to Title"]
        n = len(items)
        if "up" in presses:
            self.pause_index = (self.pause_index - 1) % n
        if "down" in presses:
            self.pause_index = (self.pause_index + 1) % n
        confirm = bool(presses & {"a", "start"})
        if not confirm and ("pause" in presses or "b" in presses):
            self.resume()
            return
        if confirm:
            choice = items[self.pause_index]
            if choice == "Resume":
                self.resume()
            elif choice == "Restart":
                self.restart_game()
            elif choice == "Save Game":
                ok, msg = self.save_game()
                self.pause_message = msg
            elif choice == "Return to Title":
                self.return_to_title()

    def _handle_gameover_presses(self, presses: set[str]) -> None:
        items = ["Restart", "Return to Title"]
        n = len(items)
        if "up" in presses:
            self.gameover_index = (self.gameover_index - 1) % n
        if "down" in presses:
            self.gameover_index = (self.gameover_index + 1) % n
        confirm = bool(presses & {"a", "start"})
        if not confirm and ("b" in presses or "pause" in presses):
            self.return_to_title()
            return
        if confirm:
            if items[self.gameover_index] == "Restart":
                self.restart_game()
            else:
                self.return_to_title()

    def update(self, elapsed_seconds: float) -> int:
        if self.state == STATE_PLAYING:
            pause_presses = self.input_adapter.consume_presses({"pause"})
            if "pause" in pause_presses:
                self.pause()
                return 0
            return self._advance_playing(elapsed_seconds)
        if self.state == STATE_ENDING:
            presses = self.input_adapter.consume_presses()
            ticks = self._advance_ending(elapsed_seconds)
            self._handle_ending_presses(presses, ticks)
            return ticks
        presses = self.input_adapter.consume_presses()
        if self.state == STATE_TITLE:
            self._handle_title_presses(presses)
        elif self.state == STATE_OPTIONS:
            self._handle_options_presses(presses)
        elif self.state == STATE_PAUSED:
            self._handle_pause_presses(presses)
        elif self.state == STATE_GAME_OVER:
            self._handle_gameover_presses(presses)
        return 0

    # -- rendering ------------------------------------------------------
    def _font(self, size: int) -> Any:
        pg = self._pgmod()
        if not pg.font.get_init():
            pg.font.init()
        font = self._fonts.get(size)
        if font is None:
            font = pg.font.Font(None, size)
            self._fonts[size] = font
        return font

    def _draw_text(self, surface: Any, text: str, size: int, color: tuple[int, int, int],
                   x: int, y: int, *, center: bool = False, shadow: bool = True) -> None:
        font = self._font(size)
        if shadow:
            sh = font.render(text, False, (0, 0, 0))
            if center:
                surface.blit(sh, (x - sh.get_width() // 2 + 1, y + 1))
            else:
                surface.blit(sh, (x + 1, y + 1))
        img = font.render(text, False, color)
        if center:
            surface.blit(img, (x - img.get_width() // 2, y))
        else:
            surface.blit(img, (x, y))

    def _initial_vars(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for v in self.ir_data.get("state", {}).get("variables", []):
            mask = 0xFF if v.get("type") == "u8" else 0xFFFF
            out[v["id"]] = int(v["init"]) & mask
        return out

    def _ensure_title_surface(self) -> Any:
        if self._title_bg_built:
            return self._title_surface
        self._title_bg_built = True
        pg = self._pgmod()
        try:
            frame = self.renderer.render(self._initial_vars(), events=[], current_tick=0)
            surf = pg.image.frombuffer(frame.rgb, (WIDTH, HEIGHT), "RGB").copy()
            self._title_surface = surf
        except Exception:
            self._title_surface = None
        return self._title_surface

    def _draw_title(self, surf: Any) -> None:
        pg = self._pgmod()
        bg = self._ensure_title_surface()
        if bg is not None:
            surf.blit(bg, (0, 0))
            dim = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            dim.fill((4, 8, 22, 165))
            surf.blit(dim, (0, 0))
        else:
            surf.fill((10, 14, 30))
        gold = (255, 214, 82)
        white = (245, 248, 255)
        pale = (168, 214, 255)
        grey = (150, 158, 175)
        meta = application_metadata()
        self._draw_text(surf, meta["title_line"], 11, pale, WIDTH // 2, 20, center=True)
        self._draw_text(surf, meta["title_big"], 46, gold, WIDTH // 2, 36, center=True)
        self._draw_text(surf, meta["subtitle"], 11, white, WIDTH // 2, 88, center=True)
        self._draw_text(surf, f"Game IR v{self.ir_version}  ·  {self.room_count} rooms",
                       9, grey, WIDTH // 2, 104, center=True)
        items = self._title_items()
        y = 128
        for i, (_key, label) in enumerate(items):
            selected = (i == self.title_index)
            color = (255, 240, 140) if selected else white
            x = WIDTH // 2
            self._draw_text(surf, label, 15, color, x, y, center=True)
            if selected:
                self._draw_text(surf, ">", 15, gold, x - 64, y, center=True, shadow=False)
                self._draw_text(surf, "<", 15, gold, x + 64, y, center=True, shadow=False)
            y += 18
        if self._title_completed:
            self._draw_text(surf, "* ADVENTURE COMPLETE *", 10, (140, 255, 170),
                            WIDTH // 2, 112, center=True)
        if self.title_message:
            self._draw_text(surf, self.title_message[:48], 8, (255, 150, 150), WIDTH // 2, 196, center=True)
        self._draw_text(surf, "Arrows: Move   Enter / Z: Select   Esc: Exit",
                       8, grey, WIDTH // 2, 213, center=True)

    def _draw_options(self, surf: Any) -> None:
        surf.fill((12, 16, 34))
        self._draw_text(surf, "OPTIONS", 24, (255, 214, 82), WIDTH // 2, 20, center=True)
        items = self.option_items()
        y = 64
        for i, (_key, label, value) in enumerate(items):
            selected = (i == self.options_index)
            color = (255, 240, 140) if selected else (235, 240, 250)
            if selected:
                self._draw_text(surf, ">", 12, (255, 214, 82), 32, y, shadow=False)
            self._draw_text(surf, label, 12, color, 48, y)
            if value:
                self._draw_text(surf, f"< {value} >" if selected else value, 12,
                                (140, 230, 190) if selected else (190, 200, 215),
                                214, y, center=True)
            y += 20
        if self.options_message:
            self._draw_text(surf, self.options_message[:46], 8, (255, 150, 150), WIDTH // 2, 190, center=True)
        self._draw_text(surf, "Up/Down: Select   Left/Right: Adjust   Enter: Toggle   Esc: Back",
                       8, (150, 158, 175), WIDTH // 2, 213, center=True)

    def _draw_overlay_panel(self, surf: Any, title: str, items: list[str], index: int,
                            status: str = "", title_color: tuple[int, int, int] = (255, 214, 82)) -> None:
        pg = self._pgmod()
        dim = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        surf.blit(dim, (0, 0))
        panel = pg.Surface((192, 132), pg.SRCALPHA)
        panel.fill((10, 14, 36, 228))
        pg.draw.rect(panel, (110, 140, 210), panel.get_rect(), 1)
        surf.blit(panel, (32, 46))
        self._draw_text(surf, title, 22, title_color, WIDTH // 2, 56, center=True)
        y = 88
        for i, label in enumerate(items):
            selected = (i == index)
            color = (255, 240, 140) if selected else (235, 240, 250)
            self._draw_text(surf, label, 13, color, WIDTH // 2, y, center=True)
            if selected:
                self._draw_text(surf, ">", 13, (255, 214, 82), WIDTH // 2 - 70, y, shadow=False)
            y += 18
        if status:
            self._draw_text(surf, status[:46], 8, (255, 210, 140), WIDTH // 2, 156, center=True)
        self._draw_text(surf, "Arrows: Move   Enter: Select   Esc: Back",
                       8, (160, 170, 190), WIDTH // 2, 213, center=True)

    def _draw_pause_overlay(self, surf: Any) -> None:
        items = ["Resume", "Restart", "Save Game", "Return to Title"]
        self._draw_overlay_panel(surf, "PAUSED", items, self.pause_index, self.pause_message)

    def _draw_gameover_overlay(self, surf: Any) -> None:
        items = ["Restart", "Return to Title"]
        self._draw_overlay_panel(surf, "GAME OVER", items, self.gameover_index, "", (255, 100, 90))

    def _draw_text_panel(self, surf: Any, lines: list[str], *, heading: str = "",
                         footer: str = "", size: int = 10, line_step: int = 10,
                         box: tuple[int, int, int, int] = (8, 108, 240, 112)) -> None:
        pg = self._pgmod()
        x, y, w, h = box
        panel = pg.Surface((w, h), pg.SRCALPHA)
        panel.fill((6, 10, 28, 226))
        pg.draw.rect(panel, (150, 180, 240), panel.get_rect(), 1)
        surf.blit(panel, (x, y))
        cy = y + 5
        if heading:
            self._draw_text(surf, heading, size + 2, (255, 214, 82), WIDTH // 2, cy, center=True)
            cy += line_step + 4
        for line in lines:
            if cy + line_step > y + h - 12:
                break
            self._draw_text(surf, line, size, (245, 248, 255), WIDTH // 2, cy, center=True)
            cy += line_step
        if footer:
            self._draw_text(surf, footer, 8, (160, 190, 230), WIDTH // 2, y + h - 12, center=True)

    def _draw_dialogue_overlay(self, surf: Any) -> None:
        session = self.session
        if session is None:
            return
        engine = session.engine
        did = int(engine.vars.get("dialog.id", 0))
        page = int(engine.vars.get("dialog.page", 0))
        pages = engine._dialogue_pages(did) if hasattr(engine, "_dialogue_pages") else []
        text = pages[page] if 0 <= page < len(pages) else ""
        lines = [ln.strip() for ln in str(text).split("\n")]
        footer = f"A / Enter: {'Close' if page + 1 >= max(1, len(pages)) else 'Next'}  ({page + 1}/{max(1, len(pages))})"
        self._draw_text_panel(surf, lines, footer=footer, size=10, line_step=10,
                              box=(8, 92, 240, 128))

    def _draw_ending(self, surf: Any) -> None:
        pg = self._pgmod()
        surf.fill((8, 10, 28))
        meta = application_metadata()
        gold = (255, 214, 82)
        white = (245, 248, 255)
        pale = (168, 214, 255)
        self._draw_text(surf, meta["title_big"], 24, gold, WIDTH // 2, 10, center=True)
        page = max(0, min(self.ending_page, max(0, len(self.ending_pages) - 1)))
        text = self.ending_pages[page] if self.ending_pages else ""
        lines = [ln.strip() for ln in str(text).split("\n") if ln.strip() != ""]
        n = max(1, len(lines))
        step = min(15, max(9, 138 // n))
        size = max(9, min(14, step))
        y = 48
        for ln in lines:
            self._draw_text(surf, ln, size, white, WIDTH // 2, y, center=True)
            y += step
        self._draw_text(surf, f"Page {page + 1}/{max(1, len(self.ending_pages))}",
                       8, pale, WIDTH // 2, 196, center=True)
        self._draw_text(surf, "Enter / Z: Next    Up: Previous", 8, (150, 165, 195),
                       WIDTH // 2, 210, center=True)

    def _draw_pickup_toast(self, surf: Any) -> None:
        if self._pickup_toast_frames <= 0 or not self._pickup_toast:
            return
        pg = self._pgmod()
        text = self._pickup_toast[:42]
        backing = pg.Surface((WIDTH, 12), pg.SRCALPHA)
        backing.fill((6, 10, 28, 190))
        surf.blit(backing, (0, 20))
        self._draw_text(surf, text, 8, (255, 244, 170), WIDTH // 2, 22, center=True)

    def logical_render(self) -> Any:
        pg = self._pgmod()
        if self._logical is None:
            self._logical = pg.Surface((WIDTH, HEIGHT))
        surf = self._logical
        if (self.state in (STATE_PLAYING, STATE_PAUSED, STATE_GAME_OVER)
                and self.session is not None):
            frame = self.session.render()
            raw = pg.image.frombuffer(frame.rgb, (WIDTH, HEIGHT), "RGB")
            surf.blit(raw, (0, 0))
            if self.state == STATE_PLAYING:
                if int(self.session.engine.vars.get("dialog.mode", 0)) != 0:
                    self._draw_dialogue_overlay(surf)
                self._draw_pickup_toast(surf)
            elif self.state == STATE_PAUSED:
                self._draw_pause_overlay(surf)
            elif self.state == STATE_GAME_OVER:
                self._draw_gameover_overlay(surf)
        elif self.state == STATE_ENDING:
            self._draw_ending(surf)
        elif self.state == STATE_OPTIONS:
            self._draw_options(surf)
        else:
            self._draw_title(surf)
        return surf

    def render(self, screen: Any) -> Any:
        """Render logical frame to *screen*, scaling with nearest-neighbour."""
        pg = self._pgmod()
        logical = self.logical_render()
        sw, sh = screen.get_size()
        if (sw, sh) == (WIDTH, HEIGHT):
            screen.blit(logical, (0, 0))
        else:
            factor = min(sw // WIDTH, sh // HEIGHT)
            if factor >= 1:
                scaled = pg.transform.scale(logical, (WIDTH * factor, HEIGHT * factor))
            else:
                scaled = pg.transform.scale(logical, (max(1, sw), max(1, sh)))
            screen.fill((0, 0, 0))
            screen.blit(scaled, ((sw - scaled.get_width()) // 2, (sh - scaled.get_height()) // 2))
        if self.show_overlay:
            lines: list[str] = [
                f"GAME IR v{self.ir_version}  rooms={self.room_count}  state={self.state}",
            ]
            if self.session is not None:
                lines.extend(build_debug_lines(self.session.engine))
            else:
                lines.append(f"IR: {self.ir_path.name}  rooms={self.room_count}  save={self._title_save_valid}")
            lines.append(
                f"AUDIO ir={self.audio.current_music_id} sfx={self.audio.last_sfx_id} "
                f"music_ev={self.audio.music_events_seen} sfx_ev={self.audio.sfx_events_seen} "
                f"writes={self.audio.apu_writes_seen} muted={self.audio.muted}"
            )
            if not pg.font.get_init():
                pg.font.init()
            font = pg.font.SysFont("consolas", 12)
            render_overlay(screen, lines, font)
        return logical


# ---------------------------------------------------------------------------
# Window/run loop and CLI
# ---------------------------------------------------------------------------

def _create_window(pg: Any, settings: AppSettings, scale_override: int | None,
                   fullscreen_override: bool | None) -> Any:
    scale = int(scale_override if scale_override is not None else settings.scale)
    scale = max(1, min(8, scale))
    fullscreen = bool(settings.fullscreen if fullscreen_override is None else fullscreen_override)
    if fullscreen:
        try:
            screen = pg.display.set_mode((0, 0), pg.FULLSCREEN)
            if screen is not None:
                return screen
        except Exception:
            pass
    return pg.display.set_mode((WIDTH * scale, HEIGHT * scale), pg.RESIZABLE)


def _state_log_record(app: GameApplication, frame_no: int, frame: Any,
                      wall_ts: float) -> dict[str, Any]:
    session = app.session
    rec: dict[str, Any] = {
        "type": "state",
        "frame": frame_no,
        "state": app.state,
        "wall_time": round(wall_ts, 6),
        "tick": int(session.engine.tick) if session is not None else None,
        "sim_tick": int(session.scheduler.simulation_ticks) if session is not None else None,
        "state_sha256": session.state_hash() if session is not None else None,
        "pres_sha256": session.presentation_state_hash() if session is not None else None,
        "room_id": int(session.engine.vars.get("scene.room_id", -1)) if session is not None else None,
        "frame_sha256": _frame_digest(frame),
    }
    return rec


def _frame_digest(frame: Any) -> str | None:
    """Hash a RenderedFrame rgb buffer or a pygame logical Surface."""
    if frame is None:
        return None
    raw = getattr(frame, "rgb", None)
    if raw is None and hasattr(frame, "get_size"):
        try:
            import pygame
            raw = pygame.image.tostring(frame, "RGB")
        except Exception:
            raw = None
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def run_application(
    game_ir_path: str | Path | None = None,
    *,
    scale: int | None = None,
    fullscreen: bool | None = None,
    show_overlay: bool = False,
    use_audio: bool = True,
    max_frames: int | None = None,
    screenshot_path: str | Path | None = None,
    state_log_path: str | Path | None = None,
    data_dir: str | Path | None = None,
    start_screen: str = STATE_TITLE,
) -> dict[str, Any]:
    if max_frames is not None and max_frames < 1:
        raise ValueError("max_frames must be >= 1")
    try:
        import pygame
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(f"pygame is required for the desktop application: {exc}") from exc
    ir_path = resolve_game_ir_path(game_ir_path)
    app = GameApplication(
        ir_path,
        data_dir=data_dir,
        audio_enabled=use_audio,
        show_overlay=show_overlay,
        start_screen=start_screen,
        scale_override=scale,
        fullscreen_override=fullscreen,
    )
    pygame.init()
    state_fh = None
    try:
        screen = _create_window(pygame, app.settings, app.scale_override, app.fullscreen_override)
        pygame.display.set_caption(app.window_caption())
        app._pg = pygame
        clock = pygame.time.Clock()
        clock.tick(60)
        if state_log_path is not None:
            log_path = Path(state_log_path)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            state_fh = log_path.open("w", encoding="utf-8")
            win = {
                "caption": pygame.display.get_caption()[0],
                "size": list(pygame.display.get_window_size()),
                "sdl_video_driver": os.environ.get("SDL_VIDEODRIVER"),
            }
            state_fh.write(json.dumps({
                "type": "meta",
                "game_ir": str(app.ir_path),
                "ir_version": app.ir_version,
                "rooms": app.room_count,
                "window": win,
                "controls": (
                    "Arrows: move/up/down | Z or Space: A | X: B | Enter: Start | "
                    "Right Shift: Select | Esc: Pause/Back | F3: debug"
                ),
            }, sort_keys=True) + "\n")
            first_frame = app.session.render() if app.session is not None else app.logical_render()
            state_fh.write(json.dumps(
                _state_log_record(app, 0, first_frame, time.time()), sort_keys=True) + "\n"
            )
            state_fh.flush()
        frames = 0
        while app.running:
            dt = clock.tick(60) / 1000.0
            for event in pygame.event.get():
                app.handle_event(event)
            if not app.running:
                break
            if app.display_dirty:
                app.display_dirty = False
                try:
                    screen = _create_window(pygame, app.settings,
                                            app.scale_override, app.fullscreen_override)
                    pygame.display.set_caption(app.window_caption())
                except Exception:
                    pass
            app.update(dt)
            frame = app.render(screen)
            pygame.display.flip()
            frames += 1
            if state_fh is not None:
                state_fh.write(json.dumps(
                    _state_log_record(app, frames, frame, time.time()), sort_keys=True,
                ) + "\n")
                state_fh.flush()
            if max_frames is not None and frames >= max_frames:
                break
        if screenshot_path is not None:
            out = Path(screenshot_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(screen, str(out))
        session = app.session
        return {
            "frames_run": frames,
            "simulation_ticks": int(session.engine.tick) if session is not None else 0,
            "scheduler_ticks": int(session.scheduler.simulation_ticks) if session is not None else 0,
            "final_state_sha256": session.state_hash() if session is not None else None,
            "restart_count": app.restart_count,
            "overlay_shown": app.show_overlay,
            "dropped_seconds": session.scheduler.dropped_seconds if session is not None else 0.0,
            "screenshot": str(screenshot_path) if screenshot_path is not None else None,
            "state": app.state,
            "ir_version": app.ir_version,
            "rooms": app.room_count,
            "game_ir": str(app.ir_path),
            "audio_available": bool(getattr(app.audio, "available", False)),
            "music_events": getattr(app.audio, "music_events_seen", 0),
            "sfx_events": getattr(app.audio, "sfx_events_seen", 0),
            "apu_writes": getattr(app.audio, "apu_writes_seen", 0),
        }
    finally:
        if state_fh is not None:
            state_fh.close()
        try:
            app.close()
        finally:
            try:
                pygame.quit()
            except Exception:
                pass


def diagnostics_for_path(game_ir_path: str | Path | None = None,
                         data_dir: str | Path | None = None) -> dict[str, Any]:
    ir_path = Path(resolve_game_ir_path(game_ir_path)).resolve()
    if not ir_path.is_file():
        raise GameIrValidationError(
            f"Game IR document not found: {ir_path}. "
            f"Required release resources are missing from {release_root()}."
        )
    doc = load_game_ir(ir_path)
    data = doc.data
    # Validate all referenced assets load and pass size/hash checks.
    resources = ResourceManager(data, ir_path.parent)
    rooms = sorted(int(s.get("room_id", 0)) for s in data.get("scenes", []) if "room_id" in s)
    try:
        import pygame
        pg_version = pygame.version.ver
    except Exception:
        pg_version = None
    info = {
        "title": application_metadata()["title"],
        "game_ir_path": str(ir_path),
        "game_ir_version": str(data.get("ir_version", "")),
        "game_ir_sha256": sha256_file(ir_path),
        "scenes": len(data.get("scenes", [])),
        "rooms": rooms,
        "room_count": len(rooms),
        "release_root": str(release_root()),
        "data_dir": str(Path(data_dir) if data_dir is not None else default_data_dir()),
        "pygame_version": pg_version,
        "resources_validated": True,
        "asset_files": len(resources.files),
        "tilemaps": len(resources.tilemaps),
    }
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Dizzy NES Reconstruction — player desktop application "
            "(Game IR v0.22 runtime). Controls: arrows move, Z/Space=A, X=B, "
            "Enter=Start, Right Shift=Select, Esc=Pause/Back, F3=debug overlay."
        )
    )
    parser.add_argument("--game-ir", default=None,
                        help="explicit Game IR JSON (default: bundled release/game_ir/game_ir.json v0.22)")
    parser.add_argument("--scale", type=int, default=None, help="integer display scale (default from settings: 3)")
    parser.add_argument("--fullscreen", action="store_true", default=None,
                        help="launch fullscreen (overrides settings for this run)")
    parser.add_argument("--debug", action="store_true", help="show debug/diagnostic overlay")
    parser.add_argument("--no-audio", action="store_true", help="disable audio output")
    parser.add_argument("--max-frames", type=int, default=None, help="exit after N rendered frames")
    parser.add_argument("--screenshot", default=None, help="save final window surface as PNG")
    parser.add_argument("--state-log", default=None, help="write NDJSON frame/state log")
    parser.add_argument("--data-dir", default=None, help="user settings/save directory override")
    parser.add_argument("--start-screen", choices=[STATE_TITLE, "game", STATE_OPTIONS], default=None,
                        help="initial screen (default title; smoke-test runs with --max-frames start in game)")
    parser.add_argument("--diagnostics", action="store_true",
                        help="print loaded Game IR version/resource summary as JSON and exit")
    parser.add_argument("--playability-selftest", action="store_true",
                        help="run the diagnostic five-mini-game ordinary-input self-test and exit")
    args = parser.parse_args(argv)
    if args.scale is not None and args.scale < 1:
        print("error: --scale must be >= 1", file=sys.stderr)
        return 2
    if args.max_frames is not None and args.max_frames < 1:
        print("error: --max-frames must be >= 1", file=sys.stderr)
        return 2
    try:
        if args.diagnostics:
            info = diagnostics_for_path(args.game_ir, args.data_dir)
            print(json.dumps(info, indent=2, sort_keys=True))
            return 0
        if args.playability_selftest:
            from .playability import run_playability_selftest
            result = run_playability_selftest(resolve_game_ir_path(args.game_ir))
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("all_five_ok") else 1
        start_screen = args.start_screen
        if start_screen is None:
            start_screen = "game" if (args.max_frames is not None or args.screenshot is not None) else STATE_TITLE
        result = run_application(
            args.game_ir,
            scale=args.scale,
            fullscreen=args.fullscreen,
            show_overlay=args.debug,
            use_audio=not args.no_audio,
            max_frames=args.max_frames,
            screenshot_path=args.screenshot,
            state_log_path=args.state_log,
            data_dir=args.data_dir,
            start_screen=start_screen,
        )
    except GameIrError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - CLI guard (SDL/resource errors)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.max_frames is not None or args.screenshot is not None or args.state_log is not None:
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
