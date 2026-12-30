"""Phase 15 presentation renderer for the Room 0 interactive prototype.

This module reuses the existing Game IR presentation semantics
(``game_ir.systems.render.Renderer``: scene/asset resolution, tilemaps,
attributes, palettes, CHR decoding and the semantic OAM builder).  It does not
simulate any game rule and reads runtime state read-only.

Presentation corrections vs. the historical Phase 8 renderer
-------------------------------------------------------------
1. NES sprites use OAM Y as (screen_y - 1): the PPU displays an OAM entry at
   ``Y + 1`` on the following scanline.  The historical renderer drew raw OAM
   Y directly, shifting every sprite up by one pixel.  Phase 15 renders at
   ``y + 1`` (without 8-bit wrap so Y=$FF/off-screen entries stay hidden).
   Verified pixel-exact against the Phase 8 reference PPU dumps and reference
   emulator screenshots.
2. OAM priority: lower OAM byte index has higher priority.  Records are
   composited in reverse order and sprite sources are ordered so the player
   metasprite (OAM slots 18-27 at Room 0 frame 899) is on top, above hidden
   secret star (slot 28), T02 script objects (29-32) and world objects/key
   (33-36), matching the reference OAM order.
3. Sprite attribute bit 5 (behind-background priority) is respected using a
   background-opacity mask.  Room 0 playfield sprites do not use it; HUD OAM
   sprites (which do) are not reconstructed in Game IR (U06).

Known missing presentation data (documented, not worked around with
placeholder graphics):
* HUD mid-frame raster palette writes (U07): the static room palette is used.
* HUD tile row 28 (PPU scanlines 224-231) is not present in the 32x4 IR HUD
  tilemap.
* IR display canvas is 256x224 (24 playfield rows + 4 HUD rows) whereas the
  the reference emulator default 256x224 screenshot crops PPU scanlines 8-231 (23 playfield
  rows + 5 HUD rows).
"""
from __future__ import annotations

from typing import Any

from ..errors import GameIrRuntimeError
from ..systems.render import RenderedFrame, Renderer
from .presentation_model import Room0Presentation
from .presentation_model_v15 import MultiRoomPresentation

# Drawing rank: lower rank is drawn first (lowest OAM priority).  The order
# reproduces the Room 0 reference OAM slot order (player highest priority,
# key/world objects lowest among the sprites reconstructed in Game IR).
_SPRITE_DRAW_RANK = {
    "static_quad": 0,
    "world_object_quad": 0,
    "scripted_object_quad": 1,
    "t02_object_quad": 1,
    "t02_oscillating_group": 1,
    "t02_moving_meter_platform_group": 1,
    "t02_bouncing_group": 1,
    "t02_h1_group": 1,
    "t02_h4_group": 1,
    "t02_h7_group": 1,
    "t02_h11_group": 1,
    "bank0_draw_group": 1,
    "meter_bonus_group": 2,
    "ambient_b8c5_group": 2,
    "hidden_secret_sprite": 2,
    "vertical_lift_group": 2,
    "metasprite": 3,
}


def scale_rgb_nearest(rgb: bytes, width: int, height: int, scale: int) -> bytes:
    """Return an integer nearest-neighbour upscale of a raw RGB byte buffer."""
    if scale < 1:
        raise ValueError("scale must be >= 1")
    if len(rgb) != width * height * 3:
        raise ValueError("rgb buffer size does not match width*height*3")
    if scale == 1:
        return bytes(rgb)
    rows = []
    for y in range(height):
        row = rgb[y * width * 3 : (y + 1) * width * 3]
        expanded = bytearray()
        for x in range(width):
            px = row[x * 3 : x * 3 + 3]
            expanded.extend(px * scale)
        row_bytes = bytes(expanded)
        for _ in range(scale):
            rows.append(row_bytes)
    return b"".join(rows)


class Room0Renderer(Renderer):
    """Presentation renderer for the Room 0 vertical slice.

    Inherits :class:`Renderer` for scene lookup, layer resolution, tilemap /
    palette / CHR access and semantic OAM construction; overrides only the
    pixel composition pass.

    When loaded with an additive Game IR v0.14.x document carrying a
    ``presentation`` model for Room 0, :meth:`render` uses the reconstructed
    scanline presentation (reference-capture-aligned 256x224 viewport covering PPU
    scanlines 8..231, HUD raster window, HUD OAM overlay records and deferred
    door patches).  v0.13.x documents keep the original Phase 15 composition
    byte-for-byte, preserving historical tests.
    """

    def __init__(self, ir_data: dict[str, Any], resources: Any):
        super().__init__(ir_data, resources)
        pres_cfg = ir_data.get("presentation")
        version = str(ir_data.get("ir_version", ""))
        schema_id = pres_cfg.get("schema") if isinstance(pres_cfg, dict) else None
        if (isinstance(pres_cfg, dict)
                and ((version.startswith("0.15.") and schema_id == "game-ir-presentation/0.15.0")
                     or (version.startswith("0.16.") and schema_id == "game-ir-presentation/0.16.0")
                     or (version.startswith("0.17.") and schema_id == "game-ir-presentation/0.17.0")
                     or (version.startswith("0.18.") and schema_id == "game-ir-presentation/0.18.0")
                     or (version.startswith("0.19.") and schema_id == "game-ir-presentation/0.19.0")
                 or (version.startswith(("0.20.", "0.21.", "0.22.")) and schema_id in ("game-ir-presentation/0.20.0", "game-ir-presentation/0.21.0", "game-ir-presentation/0.22.0")))):
            self.presentation = MultiRoomPresentation(ir_data, resources)
            self._presentation_v15 = True
        else:
            self.presentation = Room0Presentation(ir_data, resources)
            self._presentation_v15 = False
        self._v21 = version.startswith(("0.21.", "0.22."))
        self.minigame_presentation = None
        if self._v21:
            from .minigame_presentation import MinigamePresentationModel
            self.minigame_presentation = MinigamePresentationModel(ir_data, resources)

    def sprite_draw_rank(self, source: dict[str, Any]) -> int:
        return _SPRITE_DRAW_RANK.get(source["kind"], 2)

    def visible_hud_tiles(self, vars: dict[str, int], scene: dict[str, Any] | None = None, *,
                          events: list[dict[str, Any]] | None = None,
                          current_tick: int | None = None) -> dict[str, Any]:
        sc = scene or self.scene_for(vars)
        if self._presentation_v15 and self.presentation.enabled:
            if self.presentation.has_room(int(vars.get("scene.room_id", 0))):
                return self.presentation.hud_tiles(vars, events=events, current_tick=current_tick)
            return super().visible_hud_tiles(vars, scene)
        if self.presentation.enabled and sc.get("id") == "room_0" and int(vars.get("scene.room_id", 0)) == 0:
            return self.presentation.hud_tiles(vars)
        return super().visible_hud_tiles(vars, scene)

    def _tilemap_meta(self, tilemap_id: str) -> dict[str, Any]:
        for tm in self.ir["resources"]["tilemaps"]:
            if tm["id"] == tilemap_id:
                return tm
        raise GameIrRuntimeError(f"unknown tilemap resource metadata {tilemap_id}")

    def sprite_draw_order(self, oam_sources: dict[str, list[list[int]]]) -> list[dict[str, Any]]:
        indexed = [
            (self.sprite_draw_rank(src), idx, src)
            for idx, src in enumerate(self.sprite_sources)
            if src["id"] in oam_sources
        ]
        indexed.sort(key=lambda item: (item[0], item[1]))
        return [item[2] for item in indexed]

    def render(
        self,
        vars: dict[str, int],
        *,
        events: list[dict[str, Any]] | None = None,
        current_tick: int | None = None,
        snapshot: dict[str, Any] | None = None,
        inherited: dict[str, Any] | None = None,
    ) -> RenderedFrame:
        if self._v21 and self.minigame_presentation is not None:
            f004 = self.minigame_presentation.f004_active(vars, events)
            if int(vars.get("mg.active", 0)) != 0 or f004:
                inh = inherited if inherited is not None else getattr(self, "_last_main_inherited", None)
                return self.minigame_presentation.render(
                    vars, events, current_tick, self.rgb_table, self.width,
                    self.height, snapshot=snapshot, inherited=inh)
        scene = self.scene_for(vars)
        if self._presentation_v15 and self.presentation.enabled:
            if self.presentation.has_room(int(vars.get("scene.room_id", 0))):
                from .renderer_v15 import render_v15
                return render_v15(self, vars, scene, events=events, current_tick=current_tick)
            # Unsupported room in a v0.15 document: fall back to the legacy
            # composition (no v0.15 presentation data declared for that room).
        elif (self.presentation.enabled and scene.get("id") == "room_0"
                and int(vars.get("scene.room_id", 0)) == 0):
            return self._render_v14(vars, scene, events=events, current_tick=current_tick)
        bg_layer = self._layer_for(scene, "background")
        hud_layer = self._layer_for(scene, "hud")
        if bg_layer is None:
            raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
        w, h = self.width, self.height
        idx_buf = bytearray(w * h)
        opaque = bytearray(w * h)  # 1 where a BG/HUD pixel has pixel value != 0
        bgpal = self.res.palette_colors(bg_layer["palette_ref"])
        backdrop = bgpal[0] & 0x3F
        for i in range(len(idx_buf)):
            idx_buf[i] = backdrop

        # -- background layer ------------------------------------------
        bg_tm = self.res.tilemap(bg_layer["tilemap_ref"])
        bg_chr = self._chr(bg_layer["tileset_ref"])
        bg_pt = int(bg_layer["pattern_table"])
        left = self._left_edge(vars)
        col0 = left // 8
        for ty in range(24):
            for tx in range(col0, min(bg_tm.width, col0 + 33)):
                screen_x = tx * 8 - left
                if screen_x + 8 <= 0 or screen_x >= w:
                    continue
                tile = bg_tm.tiles[ty * bg_tm.width + tx]
                attr = (
                    bg_tm.attributes[(ty // 4) * (bg_tm.width // 4) + (tx // 4)]
                    if bg_tm.attributes
                    else 0
                )
                pal_idx = self._attr_palette(attr, tx, ty)
                for py in range(8):
                    sy = ty * 8 + py
                    if sy >= self.playfield_height:
                        continue
                    for px in range(8):
                        sx = screen_x + px
                        if 0 <= sx < w:
                            c = self._tile_pixel_color(bg_chr, bg_pt, tile, px, py)
                            i = sy * w + sx
                            idx_buf[i] = bgpal[pal_idx * 4 + c] & 0x3F
                            if c:
                                opaque[i] = 1

        # -- HUD layer --------------------------------------------------
        if hud_layer is not None:
            hud_snap = self.visible_hud_tiles(vars, scene)
            hud_chr = self._chr(hud_layer["tileset_ref"])
            hud_pt = int(hud_layer["pattern_table"])
            hud_pal = self.res.palette_colors(hud_layer["palette_ref"])
            y0 = int(hud_layer.get("y", self.playfield_height))
            for r in range(hud_snap["rows"]):
                for c in range(hud_snap["cols"]):
                    tile = hud_snap["tiles"][r][c]
                    pal_idx = hud_snap["palette_indices"][r][c]
                    x0 = c * 8
                    yy = y0 + r * 8
                    for py in range(8):
                        sy = yy + py
                        if sy >= h:
                            continue
                        for px in range(8):
                            sx = x0 + px
                            if sx >= w:
                                continue
                            col = self._tile_pixel_color(hud_chr, hud_pt, tile, px, py)
                            i = sy * w + sx
                            idx_buf[i] = hud_pal[pal_idx * 4 + col] & 0x3F
                            if col:
                                opaque[i] = 1

        # -- sprites ----------------------------------------------------
        oam = self.build_semantic_oam(vars, events=events, current_tick=current_tick)["sources"]
        for src in self.sprite_draw_order(oam):
            recs = oam[src["id"]]
            if src["kind"] == "metasprite":
                sppal = self.res.palette_colors(self._sprite_palette_ref(src, scene, bg_layer))
                pt = int(src["pattern_table"])
            elif src["kind"] == "world_object_quad":
                obj = self._scene_object(scene, src["object_id"])
                if obj is None:
                    raise GameIrRuntimeError(
                        f"sprite {src['id']}: object {src['object_id']} not in scene {scene['id']}"
                    )
                pt = int(obj["rendering"]["pattern_table"])
                pal_ref = src.get("palette_ref") or obj["rendering"]["palette_ref"]
                sppal = self.res.palette_colors(pal_ref)
            else:
                sppal = self.res.palette_colors(self._sprite_palette_ref(src, scene, bg_layer))
                pt = int(src["pattern_table"])
            chr_data = self._chr(bg_layer["tileset_ref"])
            # Reverse record order: the first OAM record has the highest
            # priority and must be composited last.
            for y, tile, attr, x in reversed(recs):
                pal_idx = attr & 3
                hflip = bool(attr & 0x40)
                vflip = bool(attr & 0x80)
                behind_bg = bool(attr & 0x20)
                # NES displays OAM Y at Y+1; do not wrap $FF onto scanline 0.
                y_display = int(y) + 1
                for py in range(8):
                    sy = y_display + py
                    if not (0 <= sy < h):
                        continue
                    for px in range(8):
                        sx = int(x) + px
                        if not (0 <= sx < w):
                            continue
                        i = sy * w + sx
                        if behind_bg and opaque[i]:
                            continue
                        c = self._tile_pixel_color(chr_data, pt, tile, px, py, hflip, vflip)
                        if c == 0:
                            continue
                        idx_buf[i] = sppal[pal_idx * 4 + c] & 0x3F

        # -- NES colour index -> presentation RGB ------------------------
        rgb = bytearray(w * h * 3)
        for i, c in enumerate(idx_buf):
            rc = self.rgb_table[c & 0x3F]
            rgb[i * 3] = rc[0] & 0xFF
            rgb[i * 3 + 1] = rc[1] & 0xFF
            rgb[i * 3 + 2] = rc[2] & 0xFF
        return RenderedFrame(w, h, bytes(rgb), bytes(idx_buf))

    # -- v0.14 Room 0 raster presentation --------------------------------
    def _render_v14(
        self,
        vars: dict[str, int],
        scene: dict[str, Any],
        *,
        events: list[dict[str, Any]] | None = None,
        current_tick: int | None = None,
    ) -> RenderedFrame:
        pres = self.presentation
        canvas = pres.canvas
        w, h = self.width, self.height
        if (w, h) != (int(canvas["width"]), int(canvas["height"])):
            raise GameIrRuntimeError(
                f"renderer canvas {w}x{h} does not match presentation canvas {canvas['width']}x{canvas['height']}"
            )
        y_off = int(canvas["source_ppu_scanlines"][0])
        raster = pres.raster
        bg_layer = self._layer_for(scene, "background")
        if bg_layer is None:
            raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
        tr = raster["transition_scanline"]
        backdrop = int(tr["backdrop_color"]) & 0x3F
        idx_buf = bytearray([backdrop] * (w * h))
        opaque = bytearray(w * h)

        # -- playfield background (PPU scanlines 8..191 -> canvas rows 0..183)
        bg = pres.patched_background(vars, events=events, current_tick=current_tick)
        bg_pal = pres.palette_colors(raster["playfield"]["palette_ref"])
        bg_chr = self._chr(bg_layer["tileset_ref"])
        bg_pt = int(bg_layer["pattern_table"])
        left = self._left_edge(vars)
        col0 = left // 8
        pf_ppu0, pf_ppu1 = (int(x) for x in raster["playfield"]["ppu_scanlines"])
        width, height = int(bg["width"]), int(bg["height"])
        tiles = bg["tiles"]
        attrs = bg["attributes"]
        for ty in range(height):
            for tx in range(col0, min(width, col0 + 33)):
                screen_x = tx * 8 - left
                if screen_x + 8 <= 0 or screen_x >= w:
                    continue
                tile = tiles[ty * width + tx]
                attr = attrs[(ty // 4) * (width // 4) + (tx // 4)] if attrs else 0
                pal_idx = self._attr_palette(attr, tx, ty)
                for py in range(8):
                    ppu_y = ty * 8 + py
                    if ppu_y < pf_ppu0 or ppu_y > pf_ppu1:
                        continue
                    cy = ppu_y - y_off
                    if not (0 <= cy < h):
                        continue
                    for px in range(8):
                        sx = screen_x + px
                        if 0 <= sx < w:
                            c = self._tile_pixel_color(bg_chr, bg_pt, tile, px, py)
                            i = cy * w + sx
                            idx_buf[i] = bg_pal[pal_idx * 4 + c] & 0x3F
                            if c:
                                opaque[i] = 1

        # -- playfield sprites ------------------------------------------
        oam_vars = pres.semantic_oam_vars(vars)
        oam = self.build_semantic_oam(oam_vars, events=events, current_tick=current_tick)["sources"]
        play_pal = pres.palette_colors(raster["playfield"]["sprite_palette_ref"])
        scene_sprite_ref = scene.get("sprite_palette_ref")
        for src in self.sprite_draw_order(oam):
            recs = oam[src["id"]]
            if src["kind"] == "metasprite":
                pt = int(src["pattern_table"])
                pal_ref = src.get("palette_ref")
            elif src["kind"] == "world_object_quad":
                obj = self._scene_object(scene, src["object_id"])
                if obj is None:
                    raise GameIrRuntimeError(
                        f"sprite {src['id']}: object {src['object_id']} not in scene {scene['id']}"
                    )
                pt = int(obj["rendering"]["pattern_table"])
                pal_ref = src.get("palette_ref") or obj["rendering"]["palette_ref"]
            else:
                pt = int(src["pattern_table"])
                pal_ref = src.get("palette_ref") or self._sprite_palette_ref(src, scene, bg_layer)
            if pal_ref in (None, "$scene.sprites", scene_sprite_ref, "palette.room0_sprites"):
                sppal = play_pal
            else:
                sppal = self.res.palette_colors(pal_ref)
            chr_data = bg_chr
            for y, tile, attr, x in reversed(recs):
                pal_idx = attr & 3
                hflip = bool(attr & 0x40)
                vflip = bool(attr & 0x80)
                behind_bg = bool(attr & 0x20)
                y_display = int(y) + 1
                for py in range(8):
                    ppu_y = y_display + py
                    if ppu_y < pf_ppu0 or ppu_y > pf_ppu1:
                        continue
                    cy = ppu_y - y_off
                    if not (0 <= cy < h):
                        continue
                    for px in range(8):
                        sx = int(x) + px
                        if not (0 <= sx < w):
                            continue
                        i = cy * w + sx
                        if behind_bg and opaque[i]:
                            continue
                        c = self._tile_pixel_color(chr_data, pt, tile, px, py, hflip, vflip)
                        if c == 0:
                            continue
                        idx_buf[i] = sppal[pal_idx * 4 + c] & 0x3F

        # -- transition scanline (sprite-0 hit line) --------------------
        tr_row = int(tr["canvas_row"])
        if 0 <= tr_row < h:
            for x in range(w):
                idx_buf[tr_row * w + x] = backdrop
                opaque[tr_row * w + x] = 0
            bgc = tr["background"]
            for x in range(int(bgc["x_start"]), int(bgc["x_end"]) + 1):
                if 0 <= x < w:
                    idx_buf[tr_row * w + x] = int(bgc["color_index"]) & 0x3F
                    opaque[tr_row * w + x] = 1
            spx = int(tr["sprite0_pixel"]["x"])
            if 0 <= spx < w:
                idx_buf[tr_row * w + spx] = int(tr["sprite0_pixel"]["color_index"]) & 0x3F
                opaque[tr_row * w + spx] = 0

        # -- forced blank scanlines -------------------------------------
        for fb in raster["forced_blank"]:
            c = int(fb["color_index"]) & 0x3F
            p0, p1 = (int(x) for x in fb["ppu_scanlines"])
            for ppu_y in range(p0, p1 + 1):
                cy = ppu_y - y_off
                if 0 <= cy < h:
                    base = cy * w
                    for x in range(w):
                        idx_buf[base + x] = c
                        opaque[base + x] = 0

        # -- HUD window (nametable rows 25..28) --------------------------
        hw = raster["hud_window"]
        hud_tiles = pres.hud_tiles(vars)
        hud_pal = pres.palette_colors(hw["palette_ref"])
        hud_meta = self._tilemap_meta(hw["tilemap_ref"])
        hud_chr = self._chr(hud_meta["tileset_ref"])
        hud_pt = int(hud_meta["pattern_table"])
        src_row0, src_row1 = (int(x) for x in hw["source_tilemap_rows"])
        hw_p0, hw_p1 = (int(x) for x in hw["ppu_scanlines"])
        clip_pair = raster.get("hud_sprite_window", {}).get("left_column_clip_scanlines")
        clip0, clip1 = (int(clip_pair[0]), int(clip_pair[1])) if clip_pair else (1, 0)
        for idx_row, tm_row in enumerate(range(src_row0, src_row1 + 1)):
            ppu_base = hw_p0 + idx_row * 8
            for c in range(32):
                tile = hud_tiles["tiles"][tm_row][c]
                pal_idx = hud_tiles["palette_indices"][tm_row][c]
                for py in range(8):
                    ppu_y = ppu_base + py
                    if ppu_y > hw_p1:
                        continue
                    cy = ppu_y - y_off
                    if not (0 <= cy < h):
                        continue
                    left_clipped = clip0 <= ppu_y <= clip1
                    for px in range(8):
                        sx = c * 8 + px
                        if sx >= w:
                            continue
                        i = cy * w + sx
                        if left_clipped and sx < 8:
                            idx_buf[i] = backdrop
                            opaque[i] = 0
                            continue
                        col = self._tile_pixel_color(hud_chr, hud_pt, tile, px, py)
                        idx_buf[i] = hud_pal[pal_idx * 4 + col] & 0x3F
                        if col:
                            opaque[i] = 1

        # -- HUD OAM overlay sprites (sprites-on window) -----------------
        hs = raster["hud_sprite_window"]
        s0, s1 = (int(x) for x in hs["ppu_scanlines"])
        slots = pres.hud_oam_slots(vars)
        marker_slot = int(raster["sprite0"]["oam_slot"])
        for slot in sorted(slots.keys(), reverse=True):  # lower OAM slot = higher priority
            if slot == marker_slot:
                continue
            y, tile, attr, x = slots[slot]
            pal_idx = attr & 3
            hflip = bool(attr & 0x40)
            vflip = bool(attr & 0x80)
            behind = bool(attr & 0x20) or bool(hs.get("behind_background", False))
            y_display = int(y) + 1
            for py in range(8):
                ppu_y = y_display + py
                if ppu_y < s0 or ppu_y > s1:
                    continue
                cy = ppu_y - y_off
                if not (0 <= cy < h):
                    continue
                for px in range(8):
                    sx = int(x) + px
                    if not (0 <= sx < w):
                        continue
                    i = cy * w + sx
                    if behind and opaque[i]:
                        continue
                    c = self._tile_pixel_color(hud_chr, 0, tile, px, py, hflip, vflip)
                    if c == 0:
                        continue
                    idx_buf[i] = play_pal[pal_idx * 4 + c] & 0x3F

        rgb = bytearray(w * h * 3)
        for i, c in enumerate(idx_buf):
            rc = self.rgb_table[c & 0x3F]
            rgb[i * 3] = rc[0] & 0xFF
            rgb[i * 3 + 1] = rc[1] & 0xFF
            rgb[i * 3 + 2] = rc[2] & 0xFF
        return RenderedFrame(w, h, bytes(rgb), bytes(idx_buf))
