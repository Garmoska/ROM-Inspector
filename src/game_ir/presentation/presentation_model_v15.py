"""Additive Game IR v0.15.0 multi-room presentation state model.

Pure, deterministic, read-only presentation layer for the Phase 20-23
reconstruction.  It consumes authoritative runtime ``vars`` and ``events``
(never mutating them) and derives the PPU-facing presentation state for every
supported room:

* per-room static presentation (tilemap, palette, backdrop, CHR selection,
  sprite palette) declared in ``presentation.rooms``;
* shared HUD raster tilemap rows 25..28 with semantic score/lives overlays and
  the dynamic ``meter_hud`` state ($F2CD/$F13F OAM + $D2F5/$D2FD/$D305/$D30D
  nametable column packets);
* HUD OAM overlays (slot-0 marker + four 2x2 inventory icon groups, or the
  meter presentation while ``meter.timer``/``player.mode`` is active);
* room-specific room-script OAM priority pass ($B8A3 / $B8D3) reconstructed
  from the room block map window and scroll state;
* Room 0 deferred door PPU patches ($9754/$976C) preserved from v0.14;
* deterministic presentation snapshots and SHA-256 hashes.

All constants and mappings come from ``ir_data["presentation"]``; no gameplay
rule is implemented here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from ..errors import GameIrRuntimeError
from ..systems.resources import ResourceManager
from ..systems.event_index import get_event_index


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# Sprite source kinds drawn before the room-script stream (player update,
# hidden-secret scan and T02 dispatch).
_PRE_SCRIPT_KINDS = {
    "metasprite",
    "hidden_secret_sprite",
    "scripted_object_quad",
    "static_quad",
    "t02_object_quad",
    "t02_oscillating_group",
    "t02_moving_meter_platform_group",
    "t02_bouncing_group",
    "celebration_popup",
}


class MultiRoomPresentation:
    """Deterministic multi-room presentation state for Game IR v0.15.0."""

    def __init__(self, ir_data: dict[str, Any], resources: ResourceManager):
        self.ir = ir_data
        self.res = resources
        self.config: dict[str, Any] | None = ir_data.get("presentation")
        cfg = self.config
        version = str(ir_data.get("ir_version", ""))
        schema_id = cfg.get("schema") if isinstance(cfg, dict) else None
        self.enabled = bool(
            isinstance(cfg, dict)
            and cfg.get("scope") == "multi_room"
            and ((version.startswith("0.15.") and schema_id == "game-ir-presentation/0.15.0")
                 or (version.startswith("0.16.") and schema_id == "game-ir-presentation/0.16.0")
                 or (version.startswith("0.17.") and schema_id == "game-ir-presentation/0.17.0")
                 or (version.startswith("0.18.") and schema_id == "game-ir-presentation/0.18.0")
                 or (version.startswith("0.19.") and schema_id == "game-ir-presentation/0.19.0")
                 or (version.startswith(("0.20.", "0.21.", "0.22.")) and schema_id in ("game-ir-presentation/0.20.0", "game-ir-presentation/0.21.0", "game-ir-presentation/0.22.0")))
        )
        self.is_v018 = bool(self.enabled and (version.startswith("0.18.")
                            and schema_id == "game-ir-presentation/0.18.0"
                            or version.startswith("0.19.")
                            and schema_id == "game-ir-presentation/0.19.0"
                            or version.startswith(("0.20.", "0.21.", "0.22."))
                            and schema_id in ("game-ir-presentation/0.20.0", "game-ir-presentation/0.21.0", "game-ir-presentation/0.22.0")))
        self.is_v017 = bool(self.enabled and version.startswith("0.17.")
                            and schema_id == "game-ir-presentation/0.17.0")
        self.is_v016 = bool(self.enabled
                            and ((version.startswith("0.16.") and schema_id == "game-ir-presentation/0.16.0")
                                 or self.is_v017 or self.is_v018))
        self.hud_overlays = list(ir_data.get("rendering", {}).get("hud_overlays", []))
        self._sources_by_id = {s["id"]: s for s in ir_data.get("rendering", {}).get("sprite_sources", [])}
        self._scene_by_room = {int(sc["room_id"]): sc for sc in ir_data.get("scenes", []) if "room_id" in sc}
        scenes = ir_data.get("scenes", [])
        self._default_room_id = int(scenes[0].get("room_id", 0)) if scenes else 0
        if self.enabled:
            self._validate_config()

    # -- configuration validation --------------------------------------
    def _validate_config(self) -> None:
        cfg = self.config
        assert cfg is not None
        if not isinstance(cfg.get("rooms"), dict) or not cfg["rooms"]:
            raise GameIrRuntimeError("presentation.rooms must declare at least one room")
        hud = cfg.get("hud")
        if not isinstance(hud, dict):
            raise GameIrRuntimeError("presentation.hud missing")
        tm = self.res.tilemap(hud["tilemap_ref"])
        if (tm.width, tm.height) != (32, 5):
            raise GameIrRuntimeError(f"presentation hud tilemap must be 32x5, got {tm.width}x{tm.height}")
        self.res.palette_colors(hud["palette_ref"])
        self.res.palette_colors(cfg["raster"]["hud_window"]["palette_ref"])
        for key, room_cfg in cfg["rooms"].items():
            if not isinstance(room_cfg, dict):
                raise GameIrRuntimeError(f"presentation.rooms.{key} must be an object")
            scene = self._scene_by_room.get(int(room_cfg.get("room_id", -1)))
            if scene is None:
                raise GameIrRuntimeError(f"presentation.rooms.{key}: unknown room_id {room_cfg.get('room_id')}")
            if scene["id"] != room_cfg.get("scene_id"):
                raise GameIrRuntimeError(f"presentation.rooms.{key}: scene_id mismatch")
            if scene.get("background_tilemap_ref") != room_cfg.get("tilemap_ref"):
                raise GameIrRuntimeError(f"presentation.rooms.{key}: tilemap_ref must match scene background_tilemap_ref")
            self.res.tilemap(room_cfg["tilemap_ref"])
            self.res.palette_colors(room_cfg["playfield_palette_ref"])
            self.res.palette_colors(room_cfg["sprite_palette_ref"])
            self.res.palette_colors(room_cfg["hud_restore_palette_ref"])
            bd = int(room_cfg["playfield_backdrop_color"])
            if not 0 <= bd <= 0x3F:
                raise GameIrRuntimeError(f"presentation.rooms.{key}: backdrop colour out of range")
            if room_cfg.get("block_map_ref"):
                self.res.file_bytes(room_cfg["block_map_ref"])
            pp = room_cfg.get("priority_pass")
            if pp is not None:
                if pp.get("kind") not in ("oam_priority_pass", "oam_priority_pass_alt"):
                    raise GameIrRuntimeError(f"presentation.rooms.{key}: invalid priority_pass kind")
                if not room_cfg.get("block_map_ref"):
                    raise GameIrRuntimeError(f"presentation.rooms.{key}: priority_pass requires block_map_ref")
                if int(pp.get("stream_order", -1)) < 0:
                    raise GameIrRuntimeError(f"presentation.rooms.{key}: priority_pass stream_order required")
                entries = (scene.get("room_script_stream") or {}).get("entries", [])
                if not any(e.get("kind") == pp["kind"] and int(e.get("order", -1)) == int(pp["stream_order"])
                           for e in entries):
                    raise GameIrRuntimeError(f"presentation.rooms.{key}: priority_pass does not match room script stream")
        mh = cfg.get("meter_hud")
        if isinstance(mh, dict):
            for ev in (mh.get("events") or {}).values():
                if not isinstance(ev, str):
                    raise GameIrRuntimeError("presentation.meter_hud.events must reference event names")
            vars_ = {v["id"] for v in self.ir.get("state", {}).get("variables", [])}
            for key in ("display_var",):
                v = (mh.get("animation") or {}).get(key)
                if v not in vars_:
                    raise GameIrRuntimeError(f"presentation.meter_hud.animation.{key} undefined variable {v}")
            for key in ("timer_var", "mode_var", "value_var"):
                v = (mh.get("state_vars") or {}).get(key)
                if v not in vars_:
                    raise GameIrRuntimeError(f"presentation.meter_hud.state_vars.{key} undefined variable {v}")
            for upd in (mh.get("vram_updates") or {}).get("active", []):
                if len(upd.get("values", [])) != 4:
                    raise GameIrRuntimeError("presentation.meter_hud active column writes must have 4 values")
            for upd in (mh.get("vram_updates") or {}).get("restore", []):
                if len(upd.get("values", [])) != 4:
                    raise GameIrRuntimeError("presentation.meter_hud restore column writes must have 4 values")

    # -- accessors ------------------------------------------------------
    @property
    def canvas(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config["canvas"]

    @property
    def raster(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config["raster"]

    @property
    def hud_cfg(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config["hud"]

    @property
    def meter_cfg(self) -> dict[str, Any] | None:
        assert self.config is not None
        mh = self.config.get("meter_hud")
        return mh if isinstance(mh, dict) else None

    @property
    def frame_counter(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config.get("frame_counter", {"ir_var": "frame", "offset": 0})

    def room_config(self, room_id: int) -> dict[str, Any]:
        if not self.enabled or self.config is None:
            raise GameIrRuntimeError("multi-room presentation model is not available in this Game IR version")
        rc = self.config["rooms"].get(str(int(room_id)))
        if rc is None:
            raise GameIrRuntimeError(f"room_id {room_id} has no v0.15 presentation configuration")
        return rc

    def has_room(self, room_id: int) -> bool:
        return bool(self.enabled and self.config is not None and str(int(room_id)) in self.config["rooms"])

    def palette_colors(self, ref: str) -> list[int]:
        return [c & 0x3F for c in self.res.palette_colors(ref)]

    def room_playfield_palette(self, room_cfg: dict[str, Any]) -> list[int]:
        pal = self.palette_colors(room_cfg["playfield_palette_ref"])
        # Runtime playfield backdrop is RAM $DB (captured in room config);
        # the static palette resource carries the HUD-restore $3F00 value 0x0D.
        pal[0] = int(room_cfg["playfield_backdrop_color"]) & 0x3F
        return pal

    def room_backdrop(self, room_cfg: dict[str, Any]) -> int:
        return int(room_cfg["playfield_backdrop_color"]) & 0x3F

    def event_index(self, events: list[dict[str, Any]] | None):
        """Return the incremental presentation event index for *events*."""
        return get_event_index(self, events, initial_room=self._default_room_id)

    def semantic_oam_vars(self, vars: dict[str, int]) -> dict[str, int]:
        """Return a read-only copy of *vars* with the presentation frame phase."""
        fc = self.frame_counter
        var = str(fc.get("ir_var", "frame"))
        offset = int(fc.get("offset", 0)) & 0xFF
        if offset == 0 or var not in vars:
            return vars
        out = dict(vars)
        out[var] = (int(out[var]) + offset) & 0xFF
        return out

    def frame_phase(self, vars: dict[str, int]) -> int:
        fc = self.frame_counter
        var = str(fc.get("ir_var", "frame"))
        return (int(vars.get(var, 0)) + int(fc.get("offset", 0))) & 0xFF

    def room_chr_image(self, base_chr: bytes, vars: dict[str, int], room_cfg: dict[str, Any],
                       *, events: list[dict[str, Any]] | None = None,
                       current_tick: int | None = None) -> bytes:
        """Return the room CHR-RAM image with v0.16 dynamic overlays applied.

        v0.15 documents are returned unchanged (historical byte-identical behavior).
        v0.16 overlays:
          * $888D/$8920 inventory object slot copies: queue.b1..b3 T13 record tiles to CHR
            tiles DB/DF/E3 (decode asset graphics.t13_tiles);
          * room decor CHR animation tables (room 0x11 $A3C6 / room 0x2F $A456) applied to the
            two decor tiles according to the original $0048 frame phase.
        """
        if not self.is_v016:
            return base_chr
        chr_buf = bytearray(base_chr)
        inv = self.config.get("t13_inventory_chr") if self.config else None
        if isinstance(inv, dict):
            try:
                tiles = self.res.file_bytes(inv["resource_ref"])
            except Exception:
                tiles = b""
            stride = int(inv.get("tile_record_stride", 64))
            load_records = None
            if events and current_tick is not None:
                idx = self.event_index(events)
                latest = idx.latest_room_loaded(current_tick) if idx is not None else None
                if latest is None:
                    for ev in events:
                        if ev.get("event") == "scene.room_loaded" and int(ev.get("tick", -1)) <= int(current_tick):
                            latest = ev
                if latest is not None:
                    qb = (latest.get("values") or {}).get("inventory_queue_b")
                    if isinstance(qb, list) and len(qb) >= 3:
                        load_records = [0] + [int(x) & 0x3F for x in qb[:3]]
            for slot_idx, var in enumerate(inv.get("slot_record_vars", [])):
                if load_records is not None and slot_idx < len(load_records):
                    rec = load_records[slot_idx]
                else:
                    rec = 0 if var is None else (int(vars.get(var, 0)) & 0x3F)
                dest_tile = int(inv["slot_dest_tiles"][slot_idx]) & 0xFF
                src = rec * stride
                dst = dest_tile * 16
                if src + 64 <= len(tiles) and dst + 64 <= len(chr_buf):
                    chr_buf[dst:dst + 64] = tiles[src:src + 64]
        ca = room_cfg.get("chr_animation") if room_cfg else None
        if isinstance(ca, dict) and ca.get("kind") == "decor_chr_patch":
            recent_load = False
            if events and current_tick is not None:
                idx = self.event_index(events)
                latest = idx.latest_room_loaded(current_tick) if idx is not None else None
                if latest is None:
                    for ev in events:
                        if ev.get("event") == "scene.room_loaded" and int(ev.get("tick", -1)) <= int(current_tick):
                            latest = ev
                if latest is not None:
                    loaded_tick = int(latest.get("tick", -1))
                    if loaded_tick is not None and 0 <= int(current_tick) - loaded_tick <= 2:
                        recent_load = True
            if not recent_load:
                # PPU nametable/CHR writes are queued during frame t and land in the NMI of t+1;
                # the captured PPU snapshot at tick t therefore reflects the previous game frame.
                phase = (self.frame_phase(vars) - 1) & 0xFF
                table = bytes.fromhex(ca.get("table_hex", ""))
                b2 = int(ca["b2_base"]) & 0xFF
                for which in (0, 1):
                    f = phase if (phase & 1) == 0 else (phase - 1) & 0xFF
                    want = 0 if which == 0 else 2
                    if (f & 3) != want:
                        f = (f - 2) & 0xFF
                    if (f & 3) != want:
                        continue
                    idx = ((f >> 2) & 3) * 12
                    offs = idx if (f & 2) == 0 else idx + 6
                    if offs + 6 > len(table):
                        continue
                    a = (b2 + which) & 0xFF
                    hi = (0x10 | (a >> 4)) & 0xFF
                    lo = (a & 0x0F) << 4
                    addr1 = (hi << 8) + lo + 5
                    addr2 = addr1 + 8
                    if addr2 + 3 <= len(chr_buf):
                        chr_buf[addr1:addr1 + 3] = table[offs:offs + 3]
                        chr_buf[addr2:addr2 + 3] = table[offs + 3:offs + 6]
        # Phase 32-35 runtime CHR packet writes ($CFF9/$DA92 queue): packets
        # enqueued on game frame t are drained by the next NMI and visible at t+1.
        if self.is_v016 and events and current_tick is not None:
            rid = int(vars.get("scene.room_id", 0)) & 0xFF
            idx = self.event_index(events)
            packets = idx.chr_packets_for_room(rid, current_tick) if idx is not None else []
            if idx is None:
                ctx_room = int(self.ir.get("scenes", [{}])[0].get("room_id", 0)) if self.ir.get("scenes") else 0
                for ev in events:
                    if not isinstance(ev, dict):
                        continue
                    tick = ev.get("tick")
                    if tick is not None and int(tick) >= int(current_tick):
                        continue
                    if ev.get("type") != "emit":
                        continue
                    name = ev.get("event")
                    vals = ev.get("values") or {}
                    if name == "scene.room_loaded":
                        if "room" in vals:
                            ctx_room = int(vals["room"]) & 0xFF
                        continue
                    if name == "ppu.chr_write" and ctx_room == rid:
                        addr = int(vals.get("addr", -1)) & 0x1FFF
                        data = vals.get("data") or []
                        if 0 <= addr and addr + len(data) <= len(chr_buf):
                            for i, b in enumerate(data):
                                chr_buf[addr + i] = int(b) & 0xFF
            else:
                for addr, data in packets:
                    if 0 <= addr and addr + len(data) <= len(chr_buf):
                        for i, b in enumerate(data):
                            chr_buf[addr + i] = int(b) & 0xFF
        return bytes(chr_buf)

    # -- event replay ---------------------------------------------------
    def _iter_events(self, events: list[dict[str, Any]] | None, current_tick: int | None):
        if not events:
            return
        for ev in events:
            if not isinstance(ev, dict):
                continue
            tick = ev.get("tick")
            if current_tick is not None and tick is not None and int(tick) > int(current_tick):
                continue
            yield ev

    def meter_active(self, events: list[dict[str, Any]] | None, current_tick: int | None) -> bool:
        mh = self.meter_cfg
        if not mh or not events:
            return False
        ev_cfg = mh.get("events") or {}
        redraw_ev = ev_cfg.get("redraw_event")
        restore_ev = ev_cfg.get("restore_event")
        idx = self.event_index(events)
        if idx is not None:
            return idx.emit_timeline_state(current_tick, redraw_ev, restore_ev)
        active = False
        for ev in self._iter_events(events, current_tick):
            if ev.get("type") != "emit":
                continue
            name = ev.get("event")
            if redraw_ev and name == redraw_ev:
                active = True
            elif restore_ev and name == restore_ev:
                active = False
        return active

    def room_context_patches(self, events: list[dict[str, Any]] | None, current_tick: int | None,
                             room_id: int) -> list[dict[str, Any]]:
        """Replay ppu.patch_applied events per room visit context."""
        out: list[dict[str, Any]] = []
        if not events:
            return out
        idx = self.event_index(events)
        if idx is not None:
            return idx.patches_for_room(room_id, current_tick)
        # Initial room context: first scene room (room 0).
        ctx_room = int(self.ir.get("scenes", [{}])[0].get("room_id", 0)) if self.ir.get("scenes") else 0
        for ev in self._iter_events(events, current_tick):
            if ev.get("type") != "emit":
                continue
            name = ev.get("event")
            if name == "scene.room_loaded":
                vals = ev.get("values") or {}
                if "room" in vals:
                    ctx_room = int(vals["room"]) & 0xFF
                continue
            if name == "ppu.patch_applied" and ctx_room == int(room_id):
                vals = ev.get("values") or {}
                out.append({
                    "patch": int(vals.get("patch", -1)) & 0xFF,
                    "x_arg": int(vals.get("x", 0)) & 0xFF,
                    "y_arg": int(vals.get("y", 0)) & 0xFF,
                    "tick": int(ev.get("tick", 0)) if ev.get("tick") is not None else None,
                })
        return out

    def applied_patches(self, vars: dict[str, int], events: list[dict[str, Any]] | None,
                        current_tick: int | None, room_id: int) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        room_cfg = self.room_config(room_id)
        dyn = room_cfg.get("dynamic_background") or {}
        patches_cfg = dyn.get("patches") or {}
        if not patches_cfg:
            return []
        out = []
        for raw in self.room_context_patches(events, current_tick, room_id):
            pcfg = patches_cfg.get(str(raw["patch"]))
            if pcfg is None:
                continue
            out.append({
                "patch": raw["patch"],
                "x_arg": int(raw["x_arg"]),
                "y_arg": int(raw["y_arg"]),
                "world_tile_col": int(raw["x_arg"]) * 4,
                "world_tile_row": int(raw["y_arg"]) * 4,
                "columns": [list(c) for c in pcfg["columns"]],
                "attr_byte": int(pcfg["attr_byte"]) & 0xFF,
                "tick": raw["tick"],
            })
        return out

    def patched_background(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                           current_tick: int | None = None) -> dict[str, Any]:
        if not self.enabled:
            raise GameIrRuntimeError("presentation model is not available in this Game IR version")
        rid = int(vars.get("scene.room_id", 0))
        room_cfg = self.room_config(rid)
        scene = self._scene_by_room.get(rid)
        if scene is None:
            raise GameIrRuntimeError(f"no scene for room_id {rid}")
        tm = self.res.tilemap(room_cfg["tilemap_ref"])
        tiles = bytearray(tm.tiles)
        attrs = bytearray(tm.attributes or b"\x00" * ((tm.width // 4) * (tm.height // 4)))
        width, height = tm.width, tm.height
        patches = self.applied_patches(vars, events, current_tick, rid)
        for p in patches:
            col0, row0 = int(p["world_tile_col"]), int(p["world_tile_row"])
            for c in range(4):
                column = p["columns"][c]
                for r in range(4):
                    x, y = col0 + c, row0 + r
                    if 0 <= x < width and 0 <= y < height:
                        tiles[y * width + x] = int(column[r]) & 0xFF
            ax, ay = int(p["x_arg"]), int(p["y_arg"])
            if 0 <= ax < width // 4 and 0 <= ay < height // 4:
                attrs[ay * (width // 4) + ax] = int(p["attr_byte"]) & 0xFF
        return {
            "width": width,
            "height": height,
            "tiles": bytes(tiles),
            "attributes": bytes(attrs),
            "applied_patches": patches,
            "tilemap_ref": room_cfg["tilemap_ref"],
        }

    # -- HUD tilemap ----------------------------------------------------
    def hud_tiles(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                  current_tick: int | None = None) -> dict[str, Any]:
        if not self.enabled:
            raise GameIrRuntimeError("presentation model is not available in this Game IR version")
        tm = self.res.tilemap(self.hud_cfg["tilemap_ref"])
        tiles = [[tm.tiles[r * tm.width + c] for c in range(tm.width)] for r in range(tm.height)]
        for ov in self.hud_overlays:
            val = vars.get(ov["value_var"], 0)
            kind = ov.get("kind", "score_digits")
            if kind == "score_digits":
                digits = str(int(val)).rjust(int(ov["digits"]), "0")[-int(ov["digits"]):]
                for i, ch in enumerate(digits):
                    r = int(ov["row"])
                    c = int(ov["col"]) + i
                    tiles[r][c] = (int(ov["tile_base"]) + int(ch)) & 0xFF
            elif kind == "repeated_tile":
                r = int(ov["row"])
                for i in range(min(int(val), int(ov["count"]))):
                    tiles[r][int(ov["col"]) + i] = int(ov["tile"]) & 0xFF
            else:
                raise GameIrRuntimeError(f"unknown HUD overlay kind {kind}")
        mh = self.meter_cfg
        if mh and self.meter_active(events, current_tick):
            # $D2F5/$D2FD vertical column packets write NT rows 25..28 at cols 14 and 17.
            # The shared HUD tilemap rows 1..4 correspond to NT rows 25..28.
            for upd in (mh.get("vram_updates") or {}).get("active", []):
                col = int(upd["col"])
                values = [int(v) & 0xFF for v in upd["values"]]
                for i, val in enumerate(values):
                    row = 1 + i
                    if 0 <= row < tm.height and 0 <= col < tm.width:
                        tiles[row][col] = val
        attrs = tm.attributes or b""
        pal_indices = []
        for r in range(tm.height):
            rowp = []
            for c in range(tm.width):
                if attrs:
                    idx = (r // 4) * (tm.width // 4) + (c // 4)
                    attr = attrs[idx] if idx < len(attrs) else 0
                    qx = (c & 3) // 2
                    qy = (r & 3) // 2
                    p = (attr >> ((qy * 2 + qx) * 2)) & 3
                else:
                    p = 0
                rowp.append(p)
            pal_indices.append(rowp)
        return {"rows": tm.height, "cols": tm.width, "tiles": tiles, "palette_indices": pal_indices}

    # -- HUD OAM --------------------------------------------------------
    def meter_oam_slots(self, vars: dict[str, int]) -> dict[int, list[int]]:
        mh = self.meter_cfg
        assert mh is not None
        slots: dict[int, list[int]] = {}
        m = self.hud_cfg["oam_overlay"]["slot0_marker"]
        slots[int(m["slot"])] = [int(m["y"]) & 0xFF, int(m["tile"]) & 0xFF,
                                 int(m["attr"]) & 0xFF, int(m["x"]) & 0xFF]
        oam_cfg = mh["oam"]
        top = oam_cfg["top_row"]
        bottom = oam_cfg["bottom_row"]
        top_slots = [int(s) for s in top["slots"]]
        top_y = int(top["y"]) & 0xFF
        x0 = int(top["x_start"]) & 0xFF
        x_step = int(top["x_step"]) & 0xFF
        top_attr = int(top.get("attr", 0)) & 0xFF
        top_tiles = [int(t) & 0xFF for t in top["tiles"]]
        for i, slot in enumerate(top_slots):
            slots[slot] = [top_y, top_tiles[i], top_attr, (x0 + i * x_step) & 0xFF]
        bottom_slots = [int(s) for s in bottom["slots"]]
        bottom_y = int(bottom["y"]) & 0xFF
        bottom_x = int(bottom["x"]) & 0xFF
        bottom_attr = int(bottom.get("attr", 0)) & 0xFF
        for i, slot in enumerate(bottom_slots):
            tile = int(bottom["tile_first"]) if i == 0 else int(bottom["tile_rest"])
            slots[slot] = [bottom_y, tile & 0xFF, bottom_attr, bottom_x]
        # Per-frame $C13F animation (only while $F5|$AA != 0, which is the
        # active state; uses current meter.display and reference-capture frame phase).
        anim = mh.get("animation") or {}
        display = int(vars.get(anim.get("display_var", "meter.display"), 0)) & 0xFF
        fc = self.frame_counter
        frame_var = str(fc.get("ir_var", "frame"))
        frame_phase = (int(vars.get(frame_var, 0)) + int(fc.get("offset", 0))) & 0xFF
        flash_min = int(anim.get("flash_display_min", 0x40))
        flash_mask = int(anim.get("flash_frame_mask", 0x10)) & 0xFF
        flash_attr = int(anim.get("flash_attr", 1)) & 0xFF
        attr_flash = flash_attr if (display >= flash_min and (frame_phase & flash_mask) != 0) else 0
        step = int(anim.get("step", 8)) & 0xFF
        x_base = int(anim.get("x_base", 0x68)) & 0xFF
        s = display >> 1
        for slot in anim.get("bottom_x_slots", []):
            slot = int(slot)
            if slot not in slots:
                continue
            if s & 0x80:
                a = s
            else:
                s = (s - step) & 0xFF
                a = s
            slots[slot][3] = (a + x_base) & 0xFF
            slots[slot][2] = attr_flash
        for slot in anim.get("top_attr_slots", []):
            slot = int(slot)
            if slot in slots:
                slots[slot][2] = attr_flash
        return slots

    def inventory_oam_slots(self, vars: dict[str, int], *, apply_clamp: bool = True) -> dict[int, list[int]]:
        ov = self.hud_cfg["oam_overlay"]
        slots: dict[int, list[int]] = {}
        m = ov["slot0_marker"]
        slots[int(m["slot"])] = [int(m["y"]) & 0xFF, int(m["tile"]) & 0xFF,
                                 int(m["attr"]) & 0xFF, int(m["x"]) & 0xFF]
        g_cfg = ov["inventory_groups"]
        first = int(g_cfg["first_slot"])
        ngroups = int(g_cfg["group_count"])
        per = int(g_cfg["slots_per_group"])
        y_rows = [int(y) & 0xFF for y in g_cfg["y_rows"]]
        layout = g_cfg["tile_layout"]
        tile_base = int(g_cfg["tile_base"]) & 0xFF
        attr = int(g_cfg["attr"]) & 0xFF
        x_bases = [int(x) & 0xFF for x in g_cfg["x_bases"]]
        x_step = int(g_cfg.get("x_group_step", 24))
        item_vars = g_cfg["item_vars"]
        x_off_vars = g_cfg["x_offset_vars"]
        for g in range(ngroups):
            item_idx = int(vars.get(item_vars[g], 0)) & 0xFF
            x0 = (x_bases[g] if g < len(x_bases) else x_bases[0] + g * x_step) & 0xFF
            x0 = (x0 + int(vars.get(x_off_vars[g], 0))) & 0xFF
            base = (tile_base + 4 * item_idx) & 0xFF
            slot_idx = first + g * per
            for r, row_layout in enumerate(layout):
                for c, tile_off in enumerate(row_layout):
                    slots[slot_idx] = [y_rows[r], (base + int(tile_off)) & 0xFF, attr, (x0 + 8 * c) & 0xFF]
                    slot_idx += 1
        for rule in (g_cfg.get("clamp_rules", []) if apply_clamp else []):
            cmp_mode = rule["comparison"]
            threshold = int(rule["threshold"]) & 0xFF
            set_x = int(rule["set_x"]) & 0xFF
            for slot in rule["slots"]:
                rec = slots.get(int(slot))
                if rec is None:
                    continue
                x = rec[3]
                if (cmp_mode == "lt" and x < threshold) or (cmp_mode == "ge" and x >= threshold):
                    rec[3] = set_x
        return slots

    def hud_oam_slots(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                      current_tick: int | None = None) -> dict[int, list[int]]:
        if not self.enabled:
            raise GameIrRuntimeError("presentation model is not available in this Game IR version")
        mh = self.meter_cfg
        if mh and self.meter_active(events, current_tick):
            return self.meter_oam_slots(vars)
        # During load completion (step>=13) the original bank0 $850E $C042
        # inventory OAM write is not followed by the $C100 clamp pass until the
        # next normal frame; natural-capture m4_loading_transitions tick 685 shows
        # unclamped x bases 72/96/120/144.
        apply_clamp = not (int(vars.get("scene.loading", 0)) != 0
                           and int(vars.get("tmp.load_step", 0)) >= 13)
        return self.inventory_oam_slots(vars, apply_clamp=apply_clamp)

    def hud_oam_records(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                        current_tick: int | None = None) -> list[list[int]]:
        slots = self.hud_oam_slots(vars, events, current_tick)
        return [slots[s] for s in sorted(slots)]

    # -- OAM priority pass ($B8A3 / $B8D3) ------------------------------
    def source_stream_order(self, scene: dict[str, Any], source: dict[str, Any]) -> int:
        """Return the room-script stream order at which *source* is drawn.

        Sources drawn before the room-script stream (player metasprite, hidden
        secrets, T02 objects) return -1.  Sources with no matching stream
        entry fall back to -1 (treated as pre-script).
        """
        kind = source.get("kind")
        if kind in _PRE_SCRIPT_KINDS:
            return -1
        entries = (scene.get("room_script_stream") or {}).get("entries", [])
        if kind == "world_object_quad":
            kinds = ("t13_slot_scan",)
        elif kind == "meter_bonus_group":
            kinds = ("meter_bonus_object",)
        elif kind == "ambient_b8c5_group":
            kinds = ("ambient_b8c5",)
        elif kind == "vertical_lift_group":
            kinds = ("vertical_lift_object",)
        else:
            kinds = ()
        if kinds:
            orders = [int(e["order"]) for e in entries if e.get("kind") in kinds]
            if orders:
                return min(orders)
        # explicit stream_entry_id lookup when available
        sid = source.get("stream_entry_id")
        if sid:
            for e in entries:
                if e.get("id") == sid:
                    return int(e["order"])
        return -1

    def _priority_table_context(self, room_cfg: dict[str, Any], vars: dict[str, int],
                                events: list[dict[str, Any]] | None,
                                current_tick: int | None) -> tuple[dict[str, Any], int]:
        """Resolve which (room, map_col) the original $052F table holds.

        ``$F515`` rebuilds the 72-byte table from the room block map on normal
        gameplay main-loop frames.  During/just after a room load the original
        game keeps rendering playfield sprites for one tick (after the load
        completion event) before the next main-loop frame rebuilds the table,
        so on that single tick the stale table of the previous room/map_col is
        applied by the room priority pass (verified against natural-input
        captures at Room 0x0E -> 0x0D and 0x0D -> 0x0E transitions).
        """
        map_col = int(vars.get("scroll.map_col", 0)) & 0xFF
        if events and current_tick is not None:
            idx = self.event_index(events)
            loaded_tick = None
            if idx is not None:
                latest = idx.latest_room_loaded(current_tick)
                if latest is not None:
                    loaded_tick = int(latest.get("tick", -1))
            else:
                for ev in events:
                    if ev.get("event") == "scene.room_loaded" and int(ev.get("tick", -1)) <= current_tick:
                        loaded_tick = int(ev.get("tick"))
            if loaded_tick is not None and current_tick == loaded_tick + 1:
                trans = idx.latest_exit_transition(loaded_tick) if idx is not None else None
                if idx is None:
                    for ev in events:
                        if ev.get("event") == "scene.exit_transition" and int(ev.get("tick", -1)) <= loaded_tick:
                            trans = ev
                if trans is not None:
                    vals = trans.get("values") or {}
                    from_room = vals.get("from_room")
                    if from_room is not None and "from_map_col" in vals:
                        prior_cfg = None
                        for key, cfg in (self.config.get("rooms") or {}).items():
                            if int(cfg.get("room_id", -1)) == int(from_room):
                                prior_cfg = cfg
                                break
                        if prior_cfg is not None and prior_cfg.get("block_map_ref"):
                            return prior_cfg, int(vals["from_map_col"]) & 0xFF
        return room_cfg, map_col

    def priority_table(self, room_cfg: dict[str, Any], vars: dict[str, int],
                       *, events: list[dict[str, Any]] | None = None,
                       current_tick: int | None = None) -> list[int]:
        room_cfg, map_col = self._priority_table_context(room_cfg, vars, events, current_tick)
        map_bytes = self.res.file_bytes(room_cfg["block_map_ref"])
        scene = self._scene_by_room[int(room_cfg["room_id"])]
        width_blocks = int(room_cfg.get("width_blocks") or (int(scene["width_tiles"]) // 4))
        rows = int(scene["height_tiles"]) // 4
        table = [0] * 72
        for y_col in range(9):
            c = (map_col - 8 + y_col) % width_blocks
            for row in range(min(rows, 6)):
                table[y_col * 8 + row] = map_bytes[row * width_blocks + c]
        return table

    def apply_priority_pass(self, vars: dict[str, int], oam_sources: dict[str, list[list[int]]],
                            scene: dict[str, Any]) -> dict[str, list[list[int]]]:
        rid = int(vars.get("scene.room_id", 0))
        if not self.has_room(rid):
            return oam_sources
        room_cfg = self.room_config(rid)
        pp = room_cfg.get("priority_pass")
        if not pp:
            return oam_sources
        threshold = int(pp["threshold"]) & 0xFF
        pass_order = int(pp["stream_order"])
        alt = pp["kind"] == "oam_priority_pass_alt"
        table = self.priority_table(room_cfg, vars)
        fine = int(vars.get("scroll.fine", 0)) & 0x1F
        out: dict[str, list[list[int]]] = {}
        for sid, recs in oam_sources.items():
            src = self._sources_by_id.get(sid, {"id": sid, "kind": "metasprite"})
            order = self.source_stream_order(scene, src)
            new_recs = []
            for rec in recs:
                y, tile, attr, x = int(rec[0]) & 0xFF, int(rec[1]) & 0xFF, int(rec[2]) & 0xFF, int(rec[3]) & 0xFF
                if order < pass_order:
                    total = x + fine
                    carry = 1 if total >= 0x100 else 0
                    a = (total & 0xFF) & 0xE0
                    a = a | ((y & 0xFF) >> 3)
                    a = ((carry << 7) | (a >> 1)) & 0xFF
                    a = (a >> 1) & 0xFF
                    val = table[a] if a < len(table) else 0
                    cond = (val >= threshold) if alt else (val < threshold)
                    if cond and not (attr & 0x10):
                        attr = attr | 0x20
                new_recs.append([y, tile, attr, x])
            out[sid] = new_recs
        return out

    def source_draw_priority(self, scene: dict[str, Any], source: dict[str, Any],
                             vars: dict[str, int]) -> int:
        """Return a painter key: larger = higher OAM priority (drawn later)."""
        kind = source.get("kind")
        if kind == "metasprite":
            return 1000
        if kind == "celebration_popup":
            # $FC11 is called before hidden secrets/T02 on even frames and after
            # all scripts on odd frames.
            frame = int(vars.get(self.frame_counter.get("ir_var", "frame"), 0)) & 0xFF
            return 900 if (frame & 0x01) == 0 else -100
        if kind == "hidden_secret_sprite":
            return 800
        if kind.startswith("t02_"):
            return 700
        if kind in ("world_object_quad", "meter_bonus_group", "ambient_b8c5_group",
                    "vertical_lift_group"):
            order = self.source_stream_order(scene, source)
            return 600 - int(order)
        return 100

    # -- deterministic presentation state -------------------------------
    def state_snapshot(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                       current_tick: int | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"enabled": False}
        rid = int(vars.get("scene.room_id", 0))
        room_cfg = self.room_config(rid)
        bg = self.patched_background(vars, events=events, current_tick=current_tick)
        hud = self.hud_tiles(vars, events=events, current_tick=current_tick)
        slots = self.hud_oam_slots(vars, events=events, current_tick=current_tick)
        mh = self.meter_cfg or {}
        meter_timer_var = (mh.get("state_vars") or {}).get("timer_var")
        meter_mode_var = (mh.get("state_vars") or {}).get("mode_var")
        scene = self._scene_by_room[rid]
        oam_meta = {}
        for src in self.ir.get("rendering", {}).get("sprite_sources", []):
            sref = src.get("scene_ref")
            if sref is not None and sref != scene["id"]:
                continue
            oam_meta[src["id"]] = {
                "stream_order": self.source_stream_order(scene, src),
                "draw_priority": self.source_draw_priority(scene, src, vars),
            }
        snap = {
            "enabled": True,
            "ir_version": self.ir.get("ir_version"),
            "scope": self.config["scope"],
            "room_id": rid,
            "scene_id": scene["id"],
            "room": {
                "tilemap_ref": room_cfg["tilemap_ref"],
                "playfield_palette_ref": room_cfg["playfield_palette_ref"],
                "sprite_palette_ref": room_cfg["sprite_palette_ref"],
                "hud_restore_palette_ref": room_cfg["hud_restore_palette_ref"],
                "playfield_backdrop_color": int(room_cfg["playfield_backdrop_color"]),
                "priority_pass": room_cfg.get("priority_pass"),
            },
            "canvas": self.config["canvas"],
            "frame_counter": self.frame_counter,
            "source_vars_sha256": _sha256_json({k: int(v) for k, v in sorted(vars.items())}),
            "background_tilemap_sha256": hashlib.sha256(bg["tiles"] + bg["attributes"]).hexdigest(),
            "applied_patches": [
                {"patch": p["patch"], "x_arg": p["x_arg"], "y_arg": p["y_arg"],
                 "attr_byte": p["attr_byte"]}
                for p in bg["applied_patches"]
            ],
            "hud_tiles": hud["tiles"],
            "hud_palette_indices": hud["palette_indices"],
            "hud_palette_ref": self.hud_cfg["palette_ref"],
            "hud_oam_slots": {str(k): list(v) for k, v in sorted(slots.items())},
            "meter_hud": {
                "active": self.meter_active(events, current_tick),
                "timer": int(vars.get(meter_timer_var, 0)) if meter_timer_var else 0,
                "mode": int(vars.get(meter_mode_var, 0)) if meter_mode_var else 0,
                "display": int(vars.get((mh.get("animation") or {}).get("display_var", "meter.display"), 0)),
            },
            "oam_sources": oam_meta,
            "raster": {
                "playfield": self.raster["playfield"],
                "transition_scanline": self.raster["transition_scanline"],
                "forced_blank": self.raster["forced_blank"],
                "hud_window": self.raster["hud_window"],
                "hud_sprite_window": self.raster["hud_sprite_window"],
                "sprite0": self.raster["sprite0"],
            },
        }
        return snap

    def state_hash(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                   current_tick: int | None = None) -> str:
        return _sha256_json(self.state_snapshot(vars, events, current_tick))
