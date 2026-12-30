"""Version-aware multi-room presentation renderer for Game IR v0.15.0+.

Composes the 256x224 reference-aligned canvas (PPU scanlines 8..231) from the
read-only presentation model:

* playfield background  : room tilemap + dynamic patches, PPU scanlines 8..191
* playfield sprites     : semantic OAM with the per-room $B8A3/$B8D3 priority
                          pass and scene-stream OAM slot ordering
* scanline 192          : nominal sprite-0/forced-blank transition row
* forced blank windows  : PPU scanlines 193..196 and 229..239
* HUD window            : shared HUD raster tilemap rows 25..28 + meter columns
* HUD OAM window        : inventory icon groups / dynamic meter presentation

The renderer performs no gameplay decisions and reads runtime state read-only.
Performance notes (Phase 52-55): decoded 8x8 tile patterns and palette-coloured
tile rows are cached; background/HUD rows are assembled with C-level byte joins
and slice assignment instead of per-pixel Python loops; the HUD layer is cached
by tile-grid content; presentation events are served by an incremental index.
Output is byte-identical to the historical per-pixel composition.
"""
from __future__ import annotations

from typing import Any

from ..errors import GameIrRuntimeError
from ..systems.render import RenderedFrame


def _rgb3_table(renderer: Any) -> list[bytes]:
    table = getattr(renderer, "_v15_rgb3", None)
    if table is None:
        table = [
            bytes((int(rgb[0]) & 0xFF, int(rgb[1]) & 0xFF, int(rgb[2]) & 0xFF))
            for rgb in renderer.rgb_table[:64]
        ]
        renderer._v15_rgb3 = table
    return table


def _cache(renderer: Any, name: str, factory: type) -> Any:
    cache = getattr(renderer, name, None)
    if cache is None:
        cache = factory()
        setattr(renderer, name, cache)
    return cache


def _pattern_for(chr_data: bytes, pattern_table: int, tile: int) -> bytes:
    base = pattern_table * 0x1000 + (tile & 0xFF) * 16
    if base + 16 <= len(chr_data):
        return chr_data[base:base + 16]
    return _ZERO_PATTERN


_ZERO_PATTERN = b"\x00" * 16


def _pattern_color_rows(pattern: bytes, pattern_cache: dict, row_cache: dict) -> tuple[bytes, ...]:
    rows = pattern_cache.get(pattern)
    if rows is not None:
        return rows
    out = []
    for y in range(8):
        p0 = pattern[y]
        p1 = pattern[8 + y]
        key = (p0 << 8) | p1
        row = row_cache.get(key)
        if row is None:
            row = bytes((
                ((p0 >> 7) & 1) | (((p1 >> 7) & 1) << 1),
                ((p0 >> 6) & 1) | (((p1 >> 6) & 1) << 1),
                ((p0 >> 5) & 1) | (((p1 >> 5) & 1) << 1),
                ((p0 >> 4) & 1) | (((p1 >> 4) & 1) << 1),
                ((p0 >> 3) & 1) | (((p1 >> 3) & 1) << 1),
                ((p0 >> 2) & 1) | (((p1 >> 2) & 1) << 1),
                ((p0 >> 1) & 1) | (((p1 >> 1) & 1) << 1),
                (p0 & 1) | ((p1 & 1) << 1),
            ))
            row_cache[key] = row
        out.append(row)
    result = tuple(out)
    if len(pattern_cache) > 20000:
        pattern_cache.clear()
    pattern_cache[pattern] = result
    return result


def _tile_render(pattern: bytes, colors_b: bytes, *, pattern_cache: dict,
                 row_cache: dict, render_cache: dict, rgb3: list[bytes]) -> tuple[Any, Any, Any]:
    key = (pattern, colors_b)
    hit = render_cache.get(key)
    if hit is not None:
        return hit
    color_rows = _pattern_color_rows(pattern, pattern_cache, row_cache)
    rgb_rows = []
    idx_rows = []
    opaque_rows = []
    for row in color_rows:
        idx_bytes = bytes((colors_b[c] for c in row))
        idx_rows.append(idx_bytes)
        rgb_rows.append(b"".join(rgb3[c] for c in idx_bytes))
        opaque_rows.append(bytes((1 if c else 0 for c in row)))
    result = (tuple(rgb_rows), tuple(idx_rows), tuple(opaque_rows))
    if len(render_cache) > 60000:
        render_cache.clear()
    render_cache[key] = result
    return result


def _sprite_pixels(chr_data: bytes, pattern_table: int, tile: int, hflip: bool, vflip: bool,
                    cache: dict) -> tuple[int, ...]:
    pattern = _pattern_for(chr_data, pattern_table, tile)
    key = (pattern, bool(hflip), bool(vflip))
    pixels = cache.get(key)
    if pixels is not None:
        return pixels
    out = [0] * 64
    for py in range(8):
        ty = 7 - py if vflip else py
        p0 = pattern[ty]
        p1 = pattern[8 + ty]
        base = py * 8
        for px in range(8):
            tx = 7 - px if hflip else px
            bit = 7 - tx
            out[base + px] = ((p0 >> bit) & 1) | (((p1 >> bit) & 1) << 1)
    result = tuple(out)
    if len(cache) > 8000:
        cache.clear()
    cache[key] = result
    return result


def _resolve_sprite_palette(renderer: Any, pres: Any, room_cfg: dict[str, Any],
                            scene: dict[str, Any], src: dict[str, Any],
                            obj: dict[str, Any] | None, sp_pal: list[int]) -> list[int]:
    pal_ref = src.get("palette_ref")
    if obj is not None and pal_ref in (None, "$scene.sprites"):
        pal_ref = src.get("palette_ref") or obj.get("rendering", {}).get("palette_ref")
    room_sp_ref = room_cfg["sprite_palette_ref"]
    scene_sp_ref = scene.get("sprite_palette_ref")
    aliases = {None, "$scene.sprites", scene_sp_ref, room_sp_ref,
               "palette.room0_sprites", "palette.room0_sprites_nmi"}
    if pal_ref in aliases:
        return sp_pal
    if obj is not None and pal_ref == obj.get("rendering", {}).get("palette_ref"):
        # Scene world-object palette resources match the runtime room sprite palette.
        return sp_pal
    return [c & 0x3F for c in renderer.res.palette_colors(pal_ref)]


def render_v15(renderer: Any, vars: dict[str, int], scene: dict[str, Any], *,
               events: list[dict[str, Any]] | None = None,
               current_tick: int | None = None) -> RenderedFrame:
    pres = renderer.presentation
    canvas = pres.canvas
    w, h = renderer.width, renderer.height
    if (w, h) != (int(canvas["width"]), int(canvas["height"])):
        raise GameIrRuntimeError(
            f"renderer canvas {w}x{h} does not match presentation canvas {canvas['width']}x{canvas['height']}"
        )
    y_off = int(canvas["source_ppu_scanlines"][0])
    rgb3 = _rgb3_table(renderer)

    def uniform_frame(idx_color: int) -> RenderedFrame:
        c = int(idx_color) & 0x3F
        return RenderedFrame(w, h, rgb3[c] * (w * h), bytes((c,)) * (w * h))

    # Loading frames: observed natural-load presentation phases
    # (m4_loading_transitions): load steps 1..11 black, step 12 uniform room
    # backdrop, steps >=13 full background/HUD with no playfield sprites; the
    # final load tick (scene.room_loaded event, loading just cleared) also has
    # no playfield sprites; the next normal gameplay tick draws sprites.
    rid = int(vars.get("scene.room_id", 0))
    room_cfg = pres.room_config(rid)
    loading = int(vars.get("scene.loading", 0))
    load_step = int(vars.get("tmp.load_step", 0))
    if loading != 0:
        try:
            total_load = int(scene.get("load", {}).get("ticks", 14))
        except Exception:
            total_load = 14
        if int(vars.get("loader.short_load", 0)) != 0:
            total_load -= 1
        if int(vars.get("scene.load_ticks_left", 0)) >= total_load:
            load_step = 0
        if load_step <= int(pres.raster.get("loading_black_max_step", 11)):
            black = int(pres.raster.get("loading_color_index", 0x0D)) & 0x3F
            return uniform_frame(black)
        if load_step == int(pres.raster.get("loading_backdrop_step", 12)):
            backdrop_only = pres.room_backdrop(room_cfg)
            return uniform_frame(backdrop_only)
        suppress_sprites = True
    else:
        suppress_sprites = False
        if events and current_tick is not None:
            ev_idx = pres.event_index(events)
            tick_evs = ev_idx.events_at_tick(current_tick) if ev_idx is not None else events
            for ev in tick_evs:
                if (ev.get("type") == "emit" and ev.get("event") == "scene.room_loaded"
                        and ev.get("tick") == current_tick):
                    suppress_sprites = True
                    break
    raster = pres.raster
    bg_layer = renderer._layer_for(scene, "background")
    if bg_layer is None:
        raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
    bg = pres.patched_background(vars, events=events, current_tick=current_tick)
    bg_pal = pres.room_playfield_palette(room_cfg)
    backdrop = int(bg_pal[0]) & 0x3F
    bg_chr = renderer._chr(bg_layer["tileset_ref"])
    if getattr(pres, "is_v016", False):
        bg_chr = pres.room_chr_image(bg_chr, vars, room_cfg, events=events, current_tick=current_tick)
    # Cache the main-game PPU CHR/palette state so mini-game entry can inherit
    # unwritten CHR-RAM regions and background palettes as on hardware.
    try:
        renderer._last_main_inherited = {
            "chr": bytes(bg_chr),
            "palette": [int(c) & 0xFF for c in bg_pal],
        }
    except Exception:
        pass
    bg_pt = int(bg_layer["pattern_table"])
    left = renderer._left_edge(vars)
    col0 = left // 8
    bg_w, bg_h = int(bg["width"]), int(bg["height"])
    tiles = bg["tiles"]
    attrs = bg["attributes"]

    pattern_cache = _cache(renderer, "_v15_pattern_cache", dict)
    row_cache = _cache(renderer, "_v15_row_cache", dict)
    tile_cache = _cache(renderer, "_v15_tile_cache", dict)
    sprite_cache = _cache(renderer, "_v15_sprite_cache", dict)

    rgb_buf = bytearray(rgb3[backdrop] * (w * h))
    idx_buf = bytearray((backdrop,)) * (w * h)
    opaque = bytearray(w * h)

    # -- playfield background (PPU scanlines 8..191 -> canvas rows 0..183) --
    pf_p0, pf_p1 = (int(x) for x in raster["playfield"]["ppu_scanlines"])
    offset = left - col0 * 8
    backdrop_info = (
        (rgb3[backdrop] * 8,) * 8,
        (bytes((backdrop,)) * 8,) * 8,
        (bytes(8),) * 8,
    )
    bg_cache = _cache(renderer, "_v15_bg_cache", dict)
    bg_key = (
        rid, left, bg["tiles"], bg["attributes"], bg_chr, bg_pt, bg_w, bg_h,
        tuple(bg_pal), pf_p0, pf_p1, y_off, w, h,
    )
    bg_rows = bg_cache.get(bg_key)
    if bg_rows is None:
        built_bg: dict[int, tuple[bytes, bytes, bytes]] = {}
        for ty in range(bg_h):
            ppu_row_base = ty * 8
            if ppu_row_base + 7 < pf_p0 or ppu_row_base > pf_p1:
                continue
            tx_end = min(bg_w, col0 + 33)
            infos = []
            visible_cols = tx_end - col0 if tx_end > col0 else 0
            if visible_cols > 0:
                attr_row_base = (ty // 4) * (bg_w // 4) if attrs else 0
                row_base = ty * bg_w
                for tx in range(col0, tx_end):
                    tile = tiles[row_base + tx]
                    if attrs:
                        attr = attrs[attr_row_base + (tx // 4)]
                        qx = (tx & 3) // 2
                        qy = (ty & 3) // 2
                        pal_idx = (attr >> ((qy * 2 + qx) * 2)) & 3
                    else:
                        pal_idx = 0
                    pbase = pal_idx * 4
                    colors_b = bytes((
                        backdrop,
                        int(bg_pal[pbase + 1]) & 0x3F,
                        int(bg_pal[pbase + 2]) & 0x3F,
                        int(bg_pal[pbase + 3]) & 0x3F,
                    ))
                    pattern = _pattern_for(bg_chr, bg_pt, tile)
                    infos.append(_tile_render(
                        pattern, colors_b, pattern_cache=pattern_cache,
                        row_cache=row_cache, render_cache=tile_cache, rgb3=rgb3,
                    ))
            missing = 33 - visible_cols
            if missing > 0:
                infos.extend([backdrop_info] * missing)
            for py in range(8):
                ppu_y = ppu_row_base + py
                if ppu_y < pf_p0 or ppu_y > pf_p1:
                    continue
                cy = ppu_y - y_off
                if not (0 <= cy < h):
                    continue
                full_rgb = b"".join(info[0][py] for info in infos)
                full_idx = b"".join(info[1][py] for info in infos)
                full_op = b"".join(info[2][py] for info in infos)
                o3 = offset * 3
                built_bg[cy] = (
                    full_rgb[o3:o3 + w * 3],
                    full_idx[offset:offset + w],
                    full_op[offset:offset + w],
                )
        if len(bg_cache) >= 4:
            bg_cache.pop(next(iter(bg_cache)))
        bg_cache[bg_key] = built_bg
        bg_rows = built_bg
    for cy, (rgb_row, idx_row, op_row) in bg_rows.items():
        base = cy * w
        rgb_buf[base * 3:(base + w) * 3] = rgb_row
        idx_buf[base:base + w] = idx_row
        opaque[base:base + w] = op_row

    # -- playfield sprites --------------------------------------------------
    sp_pal = [c & 0x3F for c in pres.palette_colors(room_cfg["sprite_palette_ref"])]
    oam_entries: list[tuple[dict[str, Any], int, list[int], list[int]]] = []
    if not suppress_sprites:
        from .oam_composer_v15 import compose_playfield_oam
        composed = compose_playfield_oam(renderer, pres, scene, vars,
                                         events=events, current_tick=current_tick)
        src_by_id = {s["id"]: s for s in renderer.sprite_sources}
        resolved: dict[str, tuple[int, list[int]]] = {}
        for src_id, rec in composed:
            src = src_by_id.get(src_id)
            if src is None:
                continue
            if src_id not in resolved:
                kind = src["kind"]
                obj = None
                if kind == "metasprite":
                    pt = int(src["pattern_table"])
                elif kind == "world_object_quad":
                    obj = renderer._scene_object(scene, src["object_id"])
                    if obj is None:
                        raise GameIrRuntimeError(
                            f"sprite {src_id}: object {src['object_id']} not in scene {scene['id']}"
                        )
                    pt = int(obj["rendering"]["pattern_table"])
                else:
                    pt = int(src.get("pattern_table", 0))
                sppal = _resolve_sprite_palette(renderer, pres, room_cfg, scene, src, obj, sp_pal)
                resolved[src_id] = (pt, sppal)
            pt, sppal = resolved[src_id]
            oam_entries.append((src, pt, sppal, rec))
    line_counts: dict[int, int] = {}
    allowed_scanlines: list[set[int]] = []
    for _src, _pt, _sppal, rec in oam_entries:
        y_display = int(rec[0]) + 1
        allowed: set[int] = set()
        for py in range(8):
            ppu_y = y_display + py
            if ppu_y < pf_p0 or ppu_y > pf_p1:
                continue
            if line_counts.get(ppu_y, 0) < 8:
                line_counts[ppu_y] = line_counts.get(ppu_y, 0) + 1
                allowed.add(ppu_y)
        allowed_scanlines.append(allowed)
    # NES per-pixel sprite priority: sprites are considered in OAM order
    # (lowest slot index first).  The first sprite with an opaque pixel at a
    # pixel decides that pixel: if its behind-background bit is set and the
    # background pixel is opaque, the background wins and lower-priority
    # sprites are ignored at that pixel as well.
    decided: dict[int, bytearray] = {}
    for entry_idx in range(len(oam_entries)):
        _src, pt, sppal, rec = oam_entries[entry_idx]
        allowed = allowed_scanlines[entry_idx]
        if not allowed:
            continue
        y, tile, attr, x = rec
        pal_idx = attr & 3
        hflip = bool(attr & 0x40)
        vflip = bool(attr & 0x80)
        behind_bg = bool(attr & 0x20)
        y_display = int(y) + 1
        pixels = _sprite_pixels(bg_chr, pt, tile, hflip, vflip, sprite_cache)
        pal_base = pal_idx * 4
        x_int = int(x)
        for py in range(8):
            ppu_y = y_display + py
            if ppu_y not in allowed:
                continue
            cy = ppu_y - y_off
            if not (0 <= cy < h):
                continue
            row_decided = decided.get(cy)
            if row_decided is None:
                row_decided = bytearray(w)
                decided[cy] = row_decided
            base = cy * w
            pix_off = py * 8
            for px in range(8):
                sx = x_int + px
                if not (0 <= sx < w):
                    continue
                if row_decided[sx]:
                    continue
                c = pixels[pix_off + px]
                if c == 0:
                    continue
                row_decided[sx] = 1
                i = base + sx
                if behind_bg and opaque[i]:
                    continue
                color = int(sppal[pal_base + c]) & 0x3F
                idx_buf[i] = color
                rgb_buf[i * 3:i * 3 + 3] = rgb3[color]

    # -- transition scanline (sprite-0 hit line) ----------------------------
    tr = raster["transition_scanline"]
    tr_row = int(tr["canvas_row"])
    if 0 <= tr_row < h:
        row_idx = bytearray((backdrop,)) * w
        row_op = bytearray(w)
        bgc = tr["background"]
        pre_color = int(bgp_cfg_value(bgc, bg_pal)) & 0x3F
        x0 = max(0, int(bgc["x_start"]))
        x1 = min(w - 1, int(bgc["x_end"]))
        if x1 >= x0:
            n = x1 - x0 + 1
            row_idx[x0:x1 + 1] = bytes((pre_color,)) * n
            row_op[x0:x1 + 1] = b"\x01" * n
        spx = int(tr["sprite0_pixel"]["x"])
        if 0 <= spx < w:
            row_idx[spx] = int(tr["sprite0_pixel"]["color_index"]) & 0x3F
            row_op[spx] = 0
        base = tr_row * w
        idx_buf[base:base + w] = row_idx
        opaque[base:base + w] = row_op
        rgb_buf[base * 3:(base + w) * 3] = b"".join(rgb3[c] for c in row_idx)

    # -- forced blank scanlines ---------------------------------------------
    for fb in raster["forced_blank"]:
        if fb.get("color_from") == "room_playfield_backdrop":
            c = backdrop
        else:
            c = int(fb["color_index"]) & 0x3F
        p0, p1 = (int(x) for x in fb["ppu_scanlines"])
        idx_row = bytes((c,)) * w
        rgb_row = rgb3[c] * w
        zero_row = bytes(w)
        for ppu_y in range(p0, p1 + 1):
            cy = ppu_y - y_off
            if 0 <= cy < h:
                base = cy * w
                idx_buf[base:base + w] = idx_row
                opaque[base:base + w] = zero_row
                rgb_buf[base * 3:(base + w) * 3] = rgb_row

    # -- HUD window (nametable rows 25..28) ---------------------------------
    hw = raster["hud_window"]
    hud_tiles = pres.hud_tiles(vars, events=events, current_tick=current_tick)
    hud_pal = [c & 0x3F for c in pres.palette_colors(hw["palette_ref"])]
    hud_meta = renderer._tilemap_meta(hw["tilemap_ref"])
    hud_chr = bg_chr
    hud_pt = int(hud_meta["pattern_table"])
    src_row0, src_row1 = (int(x) for x in hw["source_tilemap_rows"])
    hw_p0, hw_p1 = (int(x) for x in hw["ppu_scanlines"])
    clip_cfg = hw.get("left_column_clip") or {}
    clip_pair = clip_cfg.get("ppu_scanlines") or raster.get("hud_sprite_window", {}).get("left_column_clip_scanlines") or [1, 0]
    clip0, clip1 = int(clip_pair[0]), int(clip_pair[1])
    clip_x0, clip_x1 = (int(x) for x in (clip_cfg.get("x_pixels") or [0, 7]))
    clip_color = int(clip_cfg.get("color_index", 0x0D)) & 0x3F
    hud_cache = _cache(renderer, "_v15_hud_cache", dict)
    rows_sig = tuple(tuple(hud_tiles["tiles"][r]) for r in range(src_row0, src_row1 + 1))
    pals_sig = tuple(tuple(hud_tiles["palette_indices"][r]) for r in range(src_row0, src_row1 + 1))
    hud_key = (rows_sig, pals_sig, tuple(hud_pal), bg_chr, y_off, w, h,
               src_row0, src_row1, hw_p0, hw_p1, clip0, clip1, clip_x0, clip_x1, clip_color)
    hud_rows = hud_cache.get(hud_key)
    if hud_rows is None:
        built: dict[int, tuple[bytes, bytes, bytes]] = {}
        for idx_row, tm_row in enumerate(range(src_row0, src_row1 + 1)):
            ppu_base = hw_p0 + idx_row * 8
            col_infos = []
            for c in range(32):
                tile = hud_tiles["tiles"][tm_row][c]
                pal_idx = hud_tiles["palette_indices"][tm_row][c]
                pbase = pal_idx * 4
                colors_b = bytes((
                    hud_pal[pbase] & 0x3F,
                    hud_pal[pbase + 1] & 0x3F,
                    hud_pal[pbase + 2] & 0x3F,
                    hud_pal[pbase + 3] & 0x3F,
                ))
                pattern = _pattern_for(hud_chr, hud_pt, tile)
                col_infos.append(_tile_render(
                    pattern, colors_b, pattern_cache=pattern_cache,
                    row_cache=row_cache, render_cache=tile_cache, rgb3=rgb3,
                ))
            for py in range(8):
                ppu_y = ppu_base + py
                if ppu_y > hw_p1:
                    continue
                cy = ppu_y - y_off
                if not (0 <= cy < h):
                    continue
                idx_row_b = b"".join(info[1][py] for info in col_infos)
                op_row = b"".join(info[2][py] for info in col_infos)
                rgb_row = b"".join(info[0][py] for info in col_infos)
                if clip0 <= ppu_y <= clip1:
                    c0 = max(0, clip_x0)
                    c1 = min(w - 1, clip_x1)
                    if c1 >= c0:
                        n = c1 - c0 + 1
                        idx_row_b = idx_row_b[:c0] + bytes((clip_color,)) * n + idx_row_b[c1 + 1:]
                        op_row = op_row[:c0] + bytes(n) + op_row[c1 + 1:]
                        rgb_row = rgb_row[:c0 * 3] + rgb3[clip_color] * n + rgb_row[(c1 + 1) * 3:]
                built[cy] = (rgb_row, idx_row_b, op_row)
        if len(hud_cache) > 16:
            hud_cache.clear()
        hud_cache[hud_key] = built
        hud_rows = built
    for cy, (rgb_row, idx_row_b, op_row) in hud_rows.items():
        base = cy * w
        rgb_buf[base * 3:(base + w) * 3] = rgb_row
        idx_buf[base:base + w] = idx_row_b
        opaque[base:base + w] = op_row

    # -- HUD OAM overlay sprites --------------------------------------------
    hs = raster["hud_sprite_window"]
    s0, s1 = (int(x) for x in hs["ppu_scanlines"])
    slots = pres.hud_oam_slots(vars, events=events, current_tick=current_tick)
    marker_slot = int(raster["sprite0"]["oam_slot"])
    for slot in sorted(slots.keys(), reverse=True):
        if slot == marker_slot:
            continue
        y, tile, attr, x = slots[slot]
        pal_idx = attr & 3
        hflip = bool(attr & 0x40)
        vflip = bool(attr & 0x80)
        behind = bool(attr & 0x20)
        y_display = int(y) + 1
        pixels = _sprite_pixels(hud_chr, 0, tile, hflip, vflip, sprite_cache)
        pal_base = pal_idx * 4
        x_int = int(x)
        for py in range(8):
            ppu_y = y_display + py
            if ppu_y < s0 or ppu_y > s1:
                continue
            cy = ppu_y - y_off
            if not (0 <= cy < h):
                continue
            base = cy * w
            pix_off = py * 8
            for px in range(8):
                sx = x_int + px
                if not (0 <= sx < w):
                    continue
                i = base + sx
                if behind and opaque[i]:
                    continue
                c = pixels[pix_off + px]
                if c == 0:
                    continue
                color = int(sp_pal[pal_base + c]) & 0x3F
                idx_buf[i] = color
                rgb_buf[i * 3:i * 3 + 3] = rgb3[color]

    return RenderedFrame(w, h, bytes(rgb_buf), bytes(idx_buf))


def bgp_cfg_value(bgc: dict[str, Any], bg_pal: list[int]) -> int:
    """Resolve the transition-scanline pre-blank background colour."""
    src = bgc.get("color_source")
    if src == "playfield_palette_palette0_color3":
        return int(bg_pal[3])
    if "color_index" in bgc:
        return int(bgc["color_index"])
    return int(bg_pal[3])
