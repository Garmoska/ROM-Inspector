"""Additive Game IR v0.14.0 Room 0 presentation state model.

This module is a pure, deterministic presentation layer.  It consumes
authoritative runtime ``vars`` and ``events`` (never mutating them) and
derives the PPU-facing presentation state reconstructed for Phase 16-19:

* patched Room 0 background tilemap/attributes (deferred ``$9754`` door
  patches drained one per tick),
* HUD raster tilemap rows 25..28 (``tilemap.hud_raster``) with the existing
  semantic score/lives overlays,
* HUD OAM overlay records: slot-0 sprite marker + four 2x2 inventory icon
  groups (original ``$C01A``/``$C100`` generation),
* the scanline presentation plan (playfield / transition line / forced blank /
  HUD window / HUD sprite window).

All constants and mappings come from ``ir_data["presentation"]``; no game rule
is implemented here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from ..errors import GameIrRuntimeError
from ..systems.resources import ResourceManager


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Room0Presentation:
    """Deterministic presentation state for the Room 0 vertical slice."""

    def __init__(self, ir_data: dict[str, Any], resources: ResourceManager):
        self.ir = ir_data
        self.res = resources
        self.config: dict[str, Any] | None = ir_data.get("presentation")
        self.enabled = bool(
            isinstance(self.config, dict)
            and str(ir_data.get("ir_version", "")).startswith("0.14.")
            and self.config.get("scope") == "room_0"
        )
        if self.enabled:
            self._validate_config()
        self.hud_overlays = list(ir_data.get("rendering", {}).get("hud_overlays", []))

    def _validate_config(self) -> None:
        cfg = self.config
        assert cfg is not None
        tilemap = self.res.tilemap(cfg["hud"]["tilemap_ref"])
        if (tilemap.width, tilemap.height) != (32, 5):
            raise GameIrRuntimeError(
                f"presentation hud tilemap must be 32x5, got {tilemap.width}x{tilemap.height}"
            )
        # every referenced palette/tilemap is resolved eagerly so errors surface at load time
        self.res.palette_colors(cfg["raster"]["playfield"]["palette_ref"])
        self.res.palette_colors(cfg["raster"]["playfield"]["sprite_palette_ref"])
        self.res.palette_colors(cfg["raster"]["hud_window"]["palette_ref"])
        self.res.tilemap(cfg["raster"]["hud_window"]["tilemap_ref"])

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
    def door_cfg(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config["door_updates"]

    def palette_colors(self, ref: str) -> list[int]:
        return [c & 0x3F for c in self.res.palette_colors(ref)]

    @property
    def frame_counter(self) -> dict[str, Any]:
        assert self.config is not None
        return self.config.get("frame_counter", {"ir_var": "frame", "offset": 0})

    def semantic_oam_vars(self, vars: dict[str, int]) -> dict[str, int]:
        """Return a read-only copy of *vars* with the presentation frame phase.

        Original $0048-driven sprite animations are evaluated with the
        documented hardware capture phase (IR frame + offset) for rendering
        only; authoritative runtime state is never modified.
        """
        fc = self.frame_counter
        var = str(fc.get("ir_var", "frame"))
        offset = int(fc.get("offset", 0)) & 0xFF
        if offset == 0 or var not in vars:
            return vars
        out = dict(vars)
        out[var] = (int(out[var]) + offset) & 0xFF
        return out

    # -- deferred door patches -----------------------------------------
    def applied_patches(self, events: list[dict[str, Any]] | None, current_tick: int | None) -> list[dict[str, Any]]:
        """Return sequentially applied deferred door patches up to *current_tick*."""
        if not self.enabled or not events:
            return []
        cfg = self.door_cfg
        out: list[dict[str, Any]] = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            if ev.get("type") != "emit" or ev.get("event") != "ppu.patch_applied":
                continue
            tick = ev.get("tick")
            if current_tick is not None and tick is not None and int(tick) > int(current_tick):
                continue
            vals = ev.get("values", {})
            patch_id = int(vals.get("patch", -1)) & 0xFF
            pcfg = cfg["patches"].get(str(patch_id))
            if pcfg is None:
                raise GameIrRuntimeError(f"ppu.patch_applied references unknown patch {patch_id}")
            x_arg = int(vals.get("x", pcfg["x_arg"]))
            y_arg = int(vals.get("y", pcfg["y_arg"]))
            out.append({
                "patch": patch_id,
                "x_arg": x_arg,
                "y_arg": y_arg,
                "world_tile_col": x_arg * 4,
                "world_tile_row": y_arg * 4,
                "columns": [list(c) for c in pcfg["columns"]],
                "attr_byte": int(pcfg["attr_byte"]) & 0xFF,
                "tick": int(tick) if tick is not None else None,
            })
        return out

    def patched_background(
        self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
        current_tick: int | None = None,
    ) -> dict[str, Any]:
        """Return the Room 0 background tilemap with applied deferred patches.

        The base tiles/attributes come from the scene background tilemap
        (``tilemap.room0``).  Each applied ``ppu.patch_applied`` event replaces
        a 4x4 tile block (column-major 4-tile columns written with vertical PPU
        increment) and its 4x4-tile attribute byte, matching bank0 ``$96E5`` /
        fixed ``$F3BD`` semantics in world map coordinates.
        """
        scene = None
        rid = vars.get("scene.room_id", 0)
        for sc in self.ir.get("scenes", []):
            if sc.get("room_id") == rid:
                scene = sc
                break
        if scene is None:
            raise GameIrRuntimeError(f"no scene for room_id {rid}")
        tm = self.res.tilemap(scene["background_tilemap_ref"])
        tiles = bytearray(tm.tiles)
        attrs = bytearray(tm.attributes or b"\x00" * ((tm.width // 4) * (tm.height // 4)))
        width, height = tm.width, tm.height
        patches = self.applied_patches(events, current_tick)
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
            "tilemap_ref": scene["background_tilemap_ref"],
        }

    # -- HUD tilemap ----------------------------------------------------
    def hud_tiles(self, vars: dict[str, int]) -> dict[str, Any]:
        """Return the 32x5 HUD raster tilemap (rows 24..28) with semantic overlays."""
        if not self.enabled:
            raise GameIrRuntimeError("presentation model is not available in this Game IR version")
        tm = self.res.tilemap(self.hud_cfg["tilemap_ref"])
        tiles = [[tm.tiles[r * tm.width + c] for c in range(tm.width)] for r in range(tm.height)]
        for ov in self.hud_overlays:
            val = vars.get(ov["value_var"], 0)
            kind = ov.get("kind", "score_digits")
            # overlay row/col indices refer to the same physical nametable rows:
            # old 4-row tilemap rows 0..3 = original NT rows 24..27; the 5-row
            # raster tilemap rows 0..4 = original NT rows 24..28.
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
    def hud_oam_slots(self, vars: dict[str, int]) -> dict[int, list[int]]:
        """Return the HUD overlay OAM records keyed by OAM slot index.

        Records are ``[y, tile, attr, x]`` in NES OAM order; slot 0 is the
        sprite-0 split marker, slots 2..17 are the four 2x2 inventory icon
        groups generated by ``$C01A`` and clamped by ``$C100``.
        """
        if not self.enabled:
            raise GameIrRuntimeError("presentation model is not available in this Game IR version")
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
                    slots[slot_idx] = [
                        y_rows[r],
                        (base + int(tile_off)) & 0xFF,
                        attr,
                        (x0 + 8 * c) & 0xFF,
                    ]
                    slot_idx += 1
        # $C100 clamp pass applies to the records built above, in OAM slot order
        for rule in g_cfg.get("clamp_rules", []):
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

    def hud_oam_records(self, vars: dict[str, int]) -> list[list[int]]:
        """Return HUD overlay OAM records in OAM slot order (all non-empty slots)."""
        slots = self.hud_oam_slots(vars)
        return [slots[s] for s in sorted(slots)]

    # -- deterministic presentation state -------------------------------
    def state_snapshot(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                       current_tick: int | None = None) -> dict[str, Any]:
        """Return a canonical, serialisable snapshot of presentation state."""
        if not self.enabled:
            return {"enabled": False}
        bg = self.patched_background(vars, events=events, current_tick=current_tick)
        hud = self.hud_tiles(vars)
        slots = self.hud_oam_slots(vars)
        patches = self.applied_patches(events, current_tick)
        snap = {
            "enabled": True,
            "ir_version": self.ir.get("ir_version"),
            "scope": self.config["scope"],
            "room_id": int(vars.get("scene.room_id", 0)),
            "canvas": self.config["canvas"],
            "frame_counter": self.frame_counter,
            "source_vars_sha256": _sha256_json({k: int(v) for k, v in sorted(vars.items())}),
            "background_tilemap_sha256": hashlib.sha256(bg["tiles"] + bg["attributes"]).hexdigest(),
            "applied_patches": [
                {"patch": p["patch"], "x_arg": p["x_arg"], "y_arg": p["y_arg"],
                 "attr_byte": p["attr_byte"]}
                for p in patches
            ],
            "hud_tiles": hud["tiles"],
            "hud_palette_indices": hud["palette_indices"],
            "hud_palette_ref": self.hud_cfg["palette_ref"],
            "hud_oam_slots": {str(k): list(v) for k, v in sorted(slots.items())},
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
