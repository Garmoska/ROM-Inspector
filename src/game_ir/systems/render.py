"""Deterministic software renderer and semantic OAM builder for Game IR scenes."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any

from ..errors import GameIrRuntimeError
from .resources import ResourceManager
from .event_index import get_event_index


class RenderedFrame:
    def __init__(self, width: int, height: int, rgb: bytes, color_indices: bytes):
        self.width = width
        self.height = height
        self.rgb = rgb
        self.color_indices = color_indices

    def save_png(self, path: str | Path, scale: int = 1) -> None:
        w, h = self.width, self.height
        data = self.rgb
        if scale != 1:
            rows = []
            for y in range(h):
                row = bytearray()
                for x in range(w):
                    px = data[(y * w + x) * 3:(y * w + x) * 3 + 3]
                    row.extend(px * scale)
                for _ in range(scale):
                    rows.append(b"\x00" + bytes(row))
            h = h * scale
            w = w * scale
            raw = b"".join(rows)
        else:
            rows = [b"\x00" + data[y * w * 3:(y + 1) * w * 3] for y in range(h)]
            raw = b"".join(rows)

        def chunk(tag: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(raw, 9))
        png += chunk(b"IEND", b"")
        Path(path).write_bytes(png)


class Renderer:
    def __init__(self, ir_data: dict[str, Any], resources: ResourceManager):
        self.ir = ir_data
        self.res = resources
        self.scenes = list(ir_data["scenes"])
        self.scene = self.scenes[0]
        self.by_room = {int(sc["room_id"]): sc for sc in self.scenes if "room_id" in sc}
        rd = ir_data["rendering"]
        self.layers = {l["id"]: l for l in rd["layers"]}
        self.hud_overlays = rd.get("hud_overlays", [])
        self.sprite_sources = rd["sprite_sources"]
        self.display = ir_data["project"]["display"]
        self.width = int(self.display["width"])
        self.height = int(self.display["height"])
        self.playfield_height = int(self.display["playfield_height"])
        pres = next((p for p in ir_data["resources"]["palettes"] if p.get("role") == "presentation_rgb"), None)
        if pres is None:
            raise GameIrRuntimeError("no presentation_rgb palette in Game IR")
        self.rgb_table = resources.presentation_rgb(pres["id"])
        if len(self.rgb_table) < 64:
            raise GameIrRuntimeError("presentation palette must have 64 RGB entries")
        self._chr_cache: dict[str, bytes] = {}

    # -- scene selection ----------------------------------------------
    def scene_for(self, vars: dict[str, int]) -> dict[str, Any]:
        rid = vars.get("scene.room_id")
        if rid is not None and self.by_room:
            sc = self.by_room.get(int(rid))
            if sc is None:
                raise GameIrRuntimeError(f"no rendering scene for room_id {rid}")
            return sc
        return self.scene

    def _layer_for(self, scene: dict[str, Any], kind: str) -> dict[str, Any] | None:
        exact = None
        generic = None
        for l in self.ir["rendering"]["layers"]:
            if l["kind"] != kind:
                continue
            ref = l.get("scene_ref")
            if ref is None:
                if generic is None: generic = l
            elif ref == scene["id"]:
                exact = l
        return exact or generic

    # -- helpers -------------------------------------------------------
    def _chr(self, ref: str) -> bytes:
        if ref not in self._chr_cache:
            self._chr_cache[ref] = self.res.file_bytes(ref)
        return self._chr_cache[ref]

    @staticmethod
    def _tile_pixel_color(chr_data: bytes, pattern_table: int, tile: int, x: int, y: int, hflip: bool = False, vflip: bool = False) -> int:
        tx = (7 - x) if hflip else x
        ty = (7 - y) if vflip else y
        base = pattern_table * 0x1000 + (tile & 0xFF) * 16
        if base + 15 >= len(chr_data):
            return 0
        p0 = chr_data[base + ty]
        p1 = chr_data[base + 8 + ty]
        bit = 7 - tx
        return ((p0 >> bit) & 1) | (((p1 >> bit) & 1) << 1)

    def _left_edge(self, vars: dict[str, int]) -> int:
        return (vars.get("scroll.left_x_hi", 0) << 8) | vars.get("scroll.left_x", 0)

    def _events_at_tick(self, events: list[dict[str, Any]] | None,
                        current_tick: int | None) -> list[dict[str, Any]]:
        if not events or current_tick is None:
            return []
        idx = get_event_index(self, events)
        return idx.events_at_tick(current_tick) if idx is not None else []

    @staticmethod
    def _attr_palette(attr: int, tile_col: int, tile_row: int) -> int:
        qx = (tile_col & 3) // 2
        qy = (tile_row & 3) // 2
        return (attr >> ((qy * 2 + qx) * 2)) & 3

    def _scene_object(self, scene: dict[str, Any], object_id: str) -> dict[str, Any] | None:
        for obj in scene.get("world_objects", []):
            if obj["id"] == object_id:
                return obj
        return None

    def _sprite_palette_ref(self, src: dict[str, Any], scene: dict[str, Any], bg_layer: dict[str, Any]) -> str:
        ref = src.get("palette_ref")
        if ref is None or ref == "$scene.sprites":
            return scene.get("sprite_palette_ref") or bg_layer["palette_ref"]
        return ref

    # -- semantic OAM --------------------------------------------------
    @staticmethod
    def _d7dd_quad(x_lo: int, x_hi: int, y: int, base: int, attr: int) -> list[list[int]]:
        """Original $D7DD 2x2 tile object draw with its 8-bit wrap handling."""
        recs: list[list[int]] = []
        if x_hi != 0:
            if x_hi != 0xFF or x_lo < 0xF8:
                return recs
            # $D7F5 wrap path: two sprites at (x_lo + 8) & 0xFF with base+1/base+3
            x = (x_lo + 8) & 0xFF
            recs.append([y & 0xFF, (base + 1) & 0xFF, attr & 0xFF, x])
            recs.append([(y + 8) & 0xFF, (base + 3) & 0xFF, attr & 0xFF, x])
            return recs
        recs.append([y & 0xFF, base & 0xFF, attr & 0xFF, x_lo & 0xFF])
        recs.append([(y + 8) & 0xFF, (base + 2) & 0xFF, attr & 0xFF, x_lo & 0xFF])
        x2 = x_lo + 8
        if x2 > 0xFF:
            return recs  # $D82A BCS skips the second column
        recs.append([y & 0xFF, (base + 1) & 0xFF, attr & 0xFF, x2 & 0xFF])
        recs.append([(y + 8) & 0xFF, (base + 3) & 0xFF, attr & 0xFF, x2 & 0xFF])
        return recs

    @staticmethod
    def _d85a_quad(x_lo: int, x_hi: int, y: int, base: int, attr: int) -> list[list[int]]:
        """Original $D85A 2x2 variant (left column base+1/base+3, right base/base+2)."""
        recs: list[list[int]] = []
        if x_hi != 0:
            if x_hi != 0xFF or x_lo < 0xF8:
                return recs
            x = (x_lo + 8) & 0xFF
            recs.append([y & 0xFF, base & 0xFF, attr & 0xFF, x])
            recs.append([(y + 8) & 0xFF, (base + 2) & 0xFF, attr & 0xFF, x])
            return recs
        recs.append([y & 0xFF, (base + 1) & 0xFF, attr & 0xFF, x_lo & 0xFF])
        recs.append([(y + 8) & 0xFF, (base + 3) & 0xFF, attr & 0xFF, x_lo & 0xFF])
        x2 = x_lo + 8
        if x2 > 0xFF:
            return recs
        recs.append([y & 0xFF, base & 0xFF, attr & 0xFF, x2 & 0xFF])
        recs.append([(y + 8) & 0xFF, (base + 2) & 0xFF, attr & 0xFF, x2 & 0xFF])
        return recs

    def _scene_handler(self, scene: dict[str, Any], handler_id: str) -> dict[str, Any] | None:
        for h in scene.get("script_handlers", []):
            if h["id"] == handler_id:
                return h
        return None

    def _phase20_fc11_cfg(self) -> dict[str, Any] | None:
        """Locate the first fc11_tick instruction config in the tick program (v0.15)."""
        cache = self.__dict__.setdefault("_phase20_fc11_cache", None)
        if cache is not None:
            return cache if cache is not False else None
        found: list[dict[str, Any]] = []

        def walk(node: Any) -> None:
            if found:
                return
            if isinstance(node, dict):
                if node.get("op") == "fc11_tick":
                    found.append(node)
                    return
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)

        walk(self.ir.get("behaviors", {}).get("tick"))
        self.__dict__["_phase20_fc11_cache"] = found[0] if found else False
        return found[0] if found else None

    def _celebration_popup_records(self, src: dict[str, Any], vars: dict[str, int],
                                   events: list[dict[str, Any]] | None, current_tick: int | None) -> list[list[int]]:
        """Reconstruct bank-3 $B8ED-$BA31 celebration popup OAM writes (Phase 20-23)."""
        cfg = self._phase20_fc11_cfg()
        if cfg is None:
            return []
        if current_tick is None:
            return []
        # $FC11 only draws on ticks where fc11_tick actually executed (event emitted).
        ev_name = cfg.get("emit_event") or "oam.fc11_draw"
        draw_event = None
        if events is not None:
            for e in self._events_at_tick(events, current_tick):
                if (e.get("tick") == current_tick and e.get("type") == "emit"
                        and e.get("event") == ev_name):
                    draw_event = e
                    break
        if draw_event is None:
            return []
        if vars.get(cfg["script_mode_var"], 0) != 0:
            return []
        popup = vars.get(cfg["popup_var"], 0) & 0xFF
        if popup == 0:
            return []
        tile = vars[cfg["popup_tile_var"]] & 0xFF
        ef = vars[cfg["popup_x_var"]] & 0xFF
        f0 = vars[cfg["popup_y_var"]] & 0xFF
        frame = vars[cfg["frame_var"]] & 0xFF
        value = vars[cfg["popup_value_var"]] & 0xFF
        attr = (((frame >> 2) & 3) | int(cfg.get("attr_base", 0x10))) & 0xFF
        shift = int(cfg.get("shift", 2))
        max_stride = int(cfg.get("max_stride", 7))
        ee = popup >> shift
        if ee > max_stride:
            ee = max_stride
        thresholds = [int(x) for x in cfg["digit_thresholds"]]
        hundreds = value // thresholds[0]
        rem = value % thresholds[0]
        tens = rem // thresholds[1] if len(thresholds) > 1 else 0
        units = rem % thresholds[1] if len(thresholds) > 1 else rem
        stride = (ee << 1) & 0xFF
        a0 = (ef - stride) & 0xFF
        x_h = x_t = x_u = None
        if (hundreds | tens) == 0:
            x_u = a0
        else:
            a1 = (a0 - stride) & 0xFF
            if hundreds == 0:
                x_t = a1
                x_u = (a1 + 2 * stride) & 0xFF
            else:
                a2 = (a1 - stride) & 0xFF
                x_h = a2
                x_t = (a2 + 2 * stride) & 0xFF
                x_u = (a2 + 4 * stride) & 0xFF
        masks = self.res.table_values(cfg["mask_table"])
        row_count = int(cfg.get("row_count", 3))
        col_count = int(cfg.get("col_count", 5))
        vals = draw_event.get("values", {}) if draw_event is not None else {}
        cursor = vals.get("cursor_before")
        if not isinstance(cursor, int):
            cursor = 0
        cursor &= 0xFF
        slot_records: dict[int, list[int]] = {}

        def draw_digit(digit: int, start_x: int | None) -> None:
            nonlocal cursor
            if start_x is None or cursor == 0:
                return
            ec = start_x & 0xFF
            for r in range(row_count):
                ed = (((ee << 1) + f0) & 0xFF)
                m = int(masks[(digit * row_count + r) % len(masks)]) & 0xFF
                for _c in range(col_count):
                    if m & 1:
                        # $B9FC-$BA17: write at cursor; TYA+4; when Y==$FC the increment
                        # yields zero and the routine stores the OLD Y ($FC) and returns
                        # (subsequent digit calls write once more at slot $FC and return).
                        slot_records[cursor] = [ed & 0xFF, tile, attr, ec & 0xFF]
                        if cursor == 0xFC:
                            return
                        cursor = (cursor + 4) & 0xFF
                    m >>= 1
                    ed = (ed - ee) & 0xFF
                ec = (ec + ee) & 0xFF

        if (frame & 1) != 0:
            if hundreds != 0:
                draw_digit(hundreds, x_h)
            if (tens | hundreds) != 0:
                draw_digit(tens, x_t)
            draw_digit(units, x_u)
        else:
            draw_digit(units, x_u)
            if (tens | hundreds) != 0:
                draw_digit(tens, x_t)
            if hundreds != 0:
                draw_digit(hundreds, x_h)
        return [slot_records[k] for k in sorted(slot_records)]

    def build_semantic_oam(self, vars: dict[str, int], *, events: list[dict[str, Any]] | None = None, current_tick: int | None = None) -> dict[str, Any]:
        scene = self.scene_for(vars)
        bg_layer = self._layer_for(scene, "background")
        if bg_layer is None:
            raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
        oam: dict[str, Any] = {"sources": {}}
        left = self._left_edge(vars)
        for src in self.sprite_sources:
            sref = src.get("scene_ref")
            if sref is not None and sref != scene["id"]:
                continue
            sid = src["id"]
            kind = src["kind"]
            recs: list[list[int]] = []
            if kind == "metasprite":
                if src.get("active_count_var") and vars.get(src["active_count_var"], 1) == 0:
                    oam["sources"][sid] = recs
                    continue
                frame = vars[src["frame_var"]] & 0xFF
                flip = bool(vars[src["flip_var"]] & 0x80)
                sx = vars[src["x_var"]] & 0xFF
                sy = vars[src["y_var"]] & 0xFF
                ic = src.get("idle_composite")
                if ic is not None and frame < int(ic["threshold"]):
                    fa_sel = ic["frame_a"]
                    frame_a = (vars[fa_sel["var"]] >> int(fa_sel["shift"])) & int(fa_sel["mask"])
                    frame_b = (int(ic["frame_b_base"]) + vars[ic["frame_b_add_var"]]) & 0xFF
                    bump_sel = ic["y_b_bump"]
                    y_bump = (vars[bump_sel["var"]] >> int(bump_sel["shift"])) & int(bump_sel["mask"])
                    for p in self.res.metasprite(src["metasprite_table_ref"], frame_a, False):
                        recs.append([(sy + int(p["dy"])) & 0xFF, int(p["tile"]) & 0xFF, int(p["attr"]) & 0xFF, (sx + int(p["dx"])) & 0xFF])
                    for p in self.res.metasprite(src["metasprite_table_ref"], frame_b, False):
                        recs.append([(sy + y_bump + int(p["dy"])) & 0xFF, int(p["tile"]) & 0xFF, int(p["attr"]) & 0xFF, (sx + int(p["dx"])) & 0xFF])
                else:
                    vr = src.get("variant_rule")
                    if vr is not None:
                        lo, hi = int(vr["tile_range"][0]), int(vr["tile_range"][1])
                        if lo <= frame <= hi and vars[vr["var"]] >= int(vr["min"]):
                            # $D07D-$D088: alternate lean frames when $B5 >= 4 for tiles $13-$17
                            frame = (frame + int(vr["add"])) & 0xFF
                    parts = self.res.metasprite(src["metasprite_table_ref"], frame, flip)
                    for p in parts:
                        recs.append([(sy + int(p["dy"])) & 0xFF, int(p["tile"]) & 0xFF, int(p["attr"]) & 0xFF, (sx + int(p["dx"])) & 0xFF])
            elif kind == "scripted_object_quad":
                entry = src["room_script_entry"]
                rs = next((x for x in scene["room_scripts"] if x["entry_index"] == entry), None)
                if rs is None:
                    oam["sources"][sid] = recs
                    continue
                flag_word = vars[src["flag_word_var"]]
                triggered_this_tick = False
                if events is not None and current_tick is not None:
                    for e in self._events_at_tick(events, current_tick):
                        if (e.get("tick") == current_tick and e.get("type") == "emit"
                                and e.get("event") == "script_object.triggered"
                                and e.get("values", {}).get("entry") == entry):
                            triggered_this_tick = True
                            break
                if (flag_word & int(src["flag_mask"])) or triggered_this_tick:
                    world_x = int(rs["world_x"])
                    sxw = (world_x - left) & 0xFFFF
                    hi = (sxw >> 8) & 0xFF
                    lo = sxw & 0xFF
                    if hi == 0 or (hi == 0xFF and lo >= 0xF8):
                        x = lo
                        y = (int(rs["object_y"]) + int(rs["draw_y_offset"])) & 0xFF
                        base = int(src["tile_base"])
                        lay = src["tile_layout"]
                        attr = int(src.get("attr", 0)) & 0xFF
                        recs.append([y, (base + lay["top_left"]) & 0xFF, attr, x])
                        recs.append([(y + 8) & 0xFF, (base + lay["bottom_left"]) & 0xFF, attr, x])
                        recs.append([y, (base + lay["top_right"]) & 0xFF, attr, (x + 8) & 0xFF])
                        recs.append([(y + 8) & 0xFF, (base + lay["bottom_right"]) & 0xFF, attr, (x + 8) & 0xFF])
            elif kind == "static_quad":
                sxw = (int(src["world_x"]) - left) & 0xFFFF
                hi = (sxw >> 8) & 0xFF
                lo = sxw & 0xFF
                if hi == 0 or (hi == 0xFF and lo >= 0xF8):
                    x = lo
                    y = int(src["screen_y"]) & 0xFF
                    tiles = src["tiles"]
                    attr = int(src.get("attr", 0)) & 0xFF
                    recs.append([y, int(tiles["top_left"]) & 0xFF, attr, x])
                    recs.append([(y + 8) & 0xFF, int(tiles["bottom_left"]) & 0xFF, attr, x])
                    recs.append([y, int(tiles["top_right"]) & 0xFF, attr, (x + 8) & 0xFF])
                    recs.append([(y + 8) & 0xFF, int(tiles["bottom_right"]) & 0xFF, attr, (x + 8) & 0xFF])
            elif kind == "world_object_quad":
                obj = self._scene_object(scene, src["object_id"])
                if obj is None:
                    raise GameIrRuntimeError(f"sprite {sid}: object {src['object_id']} not in scene {scene['id']}")
                inter = obj.get("interaction", {})
                visible = True
                active_var = inter.get("active_var")
                if inter.get("kind") == "collectible" and active_var is not None:
                    visible = bool(vars[active_var])
                    if not visible and events is not None and current_tick is not None:
                        for e in self._events_at_tick(events, current_tick):
                            if (e.get("tick") == current_tick and e.get("type") == "emit"
                                    and e.get("event") == "object.picked_up"
                                    and e.get("values", {}).get("record_index") == int(obj["record_index"])):
                                visible = True
                                break
                if visible:
                    sxw = (int(obj["world_x"]) - left) & 0xFFFF
                    hi = (sxw >> 8) & 0xFF
                    lo = sxw & 0xFF
                    # $89CC: high==0 visible; high!=$FF skip; high==$FF continues without low check
                    if hi == 0 or hi == 0xFF:
                        y = int(obj["screen_y"]) & 0xFF
                        tiles = obj["rendering"]["tiles"]
                        attr = int(obj["rendering"]["attr"]) & 0xFF
                        base = int(tiles["top_left"]) & 0xFF
                        if (int(tiles["top_right"]) & 0xFF) == ((base + 1) & 0xFF) and \
                           (int(tiles["bottom_left"]) & 0xFF) == ((base + 2) & 0xFF) and \
                           (int(tiles["bottom_right"]) & 0xFF) == ((base + 3) & 0xFF):
                            recs.extend(self._d7dd_quad(lo, hi, y, base, attr))
                        else:
                            x = lo
                            recs.append([y, int(tiles["top_left"]) & 0xFF, attr, x])
                            recs.append([(y + 8) & 0xFF, int(tiles["bottom_left"]) & 0xFF, attr, x])
                            recs.append([y, int(tiles["top_right"]) & 0xFF, attr, (x + 8) & 0xFF])
                            recs.append([(y + 8) & 0xFF, int(tiles["bottom_right"]) & 0xFF, attr, (x + 8) & 0xFF])
            elif kind == "t02_object_quad":
                hid = src["handler_id"]
                h = self._scene_handler(scene, hid)
                if h is None:
                    raise GameIrRuntimeError(f"sprite {sid}: handler {hid} not in scene {scene['id']}")
                tvals = self.res.table_values(h["table_resource"])
                stride = int(h["table_stride"])
                base_i = int(h["table_entry_index"]) * stride
                wx = tvals[base_i] | (tvals[base_i + 1] << 8)
                sy = tvals[base_i + 2]
                triggered_this_tick = False
                if events is not None and current_tick is not None:
                    for e in self._events_at_tick(events, current_tick):
                        if (e.get("tick") == current_tick and e.get("type") == "emit"
                                and e.get("event") == "t02.object_triggered"
                                and e.get("values", {}).get("entry_index") == int(h["entry_index"])):
                            triggered_this_tick = True
                            break
                if (vars[h["flag_word_var"]] & int(h["flag_mask"])) or triggered_this_tick:
                    sxw = (wx - left) & 0xFFFF
                    hi = (sxw >> 8) & 0xFF
                    lo = sxw & 0xFF
                    if hi == 0 or (hi == 0xFF and lo >= 0xF8):
                        y = (sy + int(h["draw_y_offset"])) & 0xFF
                        recs.extend(self._d7dd_quad(lo, hi, y, int(h["tile_base"]) & 0xFF, int(h["sprite_attr"]) & 0xFF))
            elif kind == "t02_oscillating_group":
                for h in scene.get("script_handlers", []):
                    if h["kind"] != "oscillating_meter_object":
                        continue
                    tvals = self.res.table_values(h["table_resource"])
                    stride = int(h["table_stride"])
                    base_i = int(h["table_entry_index"]) * stride
                    wx = tvals[base_i] | (tvals[base_i + 1] << 8)
                    min_y = tvals[base_i + 2]
                    margin = int(h["visibility_margin"])
                    sxw = (wx - left) & 0xFFFF
                    hi = (sxw >> 8) & 0xFF
                    lo = sxw & 0xFF
                    if not (hi == 0 or (hi == 0xFF and lo >= ((0x100 - margin) & 0xFF))):
                        continue
                    cur = vars[h["state_y_var"]] & 0xFF
                    base = int(h["tile_base_high"]) if (cur & int(h["tile_base_switch_mask"])) else int(h["tile_base_low"])
                    attr = int(h["sprite_attr"]) & 0xFF
                    recs.extend(self._d7dd_quad(lo, hi, cur, base & 0xFF, attr))
                    # tail chain $D7BF-$9262: x = lo + 4; skip entirely on carry
                    x_tail = lo + 4
                    if x_tail <= 0xFF:
                        chain_tile = int(h["chain_tile"]) & 0xFF
                        step = int(h["draw_chain_y_offset"])  # -8
                        a = cur
                        guard = 0
                        while True:
                            guard += 1
                            if guard > 64:
                                raise GameIrRuntimeError("t02_oscillating_group chain overflow")
                            a = (a + step) & 0xFF
                            if a >= min_y:
                                recs.append([a, chain_tile, attr, x_tail & 0xFF])
                            else:
                                break
                        recs.append([min_y & 0xFF, chain_tile, attr, x_tail & 0xFF])
            elif kind == "t02_oscillating_bonus_group":
                for h in scene.get("script_handlers", []):
                    if h.get("kind") != "oscillating_bonus_object":
                        continue
                    tvals = self.res.table_values(h["table_resource"])
                    stride = int(h.get("table_stride", 5))
                    base_i = int(h["table_entry_index"]) * stride
                    wx = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
                    sxw = (wx - left) & 0xFFFF
                    if (sxw >> 8) != 0:
                        continue
                    lo = sxw & 0xFF
                    y = vars.get(h["state_y_var"], 0) & 0xFF
                    d = vars.get(h["state_dir_var"], 0) & 0xFF
                    if d == 0:
                        continue
                    tile = 0xA4
                    if 0x10 < d <= 0x1F:
                        dd = (d + 1) & 0x1F
                        if dd == 0:
                            dd = 0x1F
                        tile = (tile + (dd >> 3)) & 0xFF
                    recs.append([y, tile, 0, lo])
            elif kind == "t02_wandering_hazard_group":
                h = self._scene_handler(scene, src["handler_id"])
                if h is not None and h.get("kind") == "wandering_hazard_object":
                    tvals = self.res.table_values(h["table_resource"])
                    stride = int(h.get("table_stride", 7))
                    base_i = int(h["table_entry_index"]) * stride
                    attr = int(tvals[base_i + 6]) & 0xFF
                    cur_x = ((vars.get(h["state_x_hi_var"], 0) & 0xFF) << 8) | (vars.get(h["state_x_lo_var"], 0) & 0xFF)
                    sxw = (cur_x - left) & 0xFFFF
                    lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
                    bounce = (0, 1, 2, 3, 4, 5, 6, 6, 6, 5, 4, 3, 2, 1, 0, 0)
                    cnt = vars.get(h["state_counter_var"], 0) & 0xFF
                    bval = bounce[cnt & 0x0F]
                    yb = ((vars.get(h["state_y_var"], 0) & 0xFF) + bval) & 0xFF
                    tile = (0x60 + (4 if (bval & 4) else 0)) & 0xFF
                    dlow = (vars.get(h["state_rnd_var"], 0) & 0x0F)
                    if dlow < 8:
                        recs.extend(self._d7dd_quad(lo, hi, yb, tile, attr))
                    else:
                        recs.extend(self._d85a_quad(lo, hi, yb, tile, (attr + 0x40) & 0xFF))
            elif kind == "t02_horizontal_moving_group":
                h = self._scene_handler(scene, src["handler_id"])
                if h is not None and h.get("kind") == "horizontal_moving_platform":
                    tvals = self.res.table_values(h["table_resource"])
                    stride = int(h.get("table_stride", 8))
                    base_i = int(h["table_entry_index"]) * stride
                    cur_x = ((vars.get(h["state_x_hi_var"], 0) & 0xFF) << 8) | (vars.get(h["state_x_lo_var"], 0) & 0xFF)
                    sxw = (cur_x - left) & 0xFFFF
                    lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
                    y = int(tvals[base_i + 4]) & 0xFF
                    attr = int(tvals[base_i + 5]) & 0xFF
                    d = vars.get(h["state_dir_var"], 0) & 0xFF
                    if d == 1:
                        attr = (attr + 0x40) & 0xFF
                    frame = vars.get("frame", 0) & 0xFF
                    tile = (0x68 + (((frame >> 1) & 4))) & 0xFF
                    if d & 0x80:
                        recs.extend(self._d7dd_quad(lo, hi, y, tile, attr))
                    else:
                        recs.extend(self._d85a_quad(lo, hi, y, tile, attr))
            elif kind == "t02_visited_bonus_group":
                for h in scene.get("script_handlers", []):
                    if h.get("kind") != "visited_bonus_pickup":
                        continue
                    flag_val = vars.get(h["flag_word_var"], 0) & 0xFF
                    if (flag_val & int(h["flag_mask"])) == 0:
                        continue
                    tvals = self.res.table_values(h["table_resource"])
                    stride = int(h.get("table_stride", 3))
                    base_i = int(h["table_entry_index"]) * stride
                    wx = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
                    sy = int(tvals[base_i + 2]) & 0xFF
                    sxw = (wx - left) & 0xFFFF
                    lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
                    if not (hi == 0 or (hi == 0xFF and lo >= 0xF8)):
                        continue
                    frame = vars.get("frame", 0) & 0xFF
                    tile_base = 0xA8 if frame >= 0xF5 else 0x88
                    recs.extend(self._d7dd_quad(lo, hi, (sy - 8) & 0xFF, tile_base, 0))
            elif kind == "script_stream_draw":
                recs = []
            elif kind == "t02_moving_meter_platform_group":
                h = self._scene_handler(scene, src["handler_id"])
                if h is None:
                    raise GameIrRuntimeError(f"sprite {sid}: handler {src['handler_id']} not in scene {scene['id']}")
                tvals = self.res.table_values(h["table_resource"])
                stride = int(h["table_stride"])
                base_i = int(h["table_entry_index"]) * stride
                x_min = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
                x_max = int(tvals[base_i + 2]) | (int(tvals[base_i + 3]) << 8)
                p_hi = (int(vars.get("player.world_x", 0)) >> 8) & 0xFF
                _min_hi = (x_min >> 8) & 0xFF
                if _min_hi != 0 and ((_min_hi - 1) & 0xFF) > p_hi:
                    oam["sources"][sid] = recs
                    continue
                if ((x_max >> 8) + 1) & 0xFF < p_hi:
                    oam["sources"][sid] = recs
                    continue
                state_x = (vars[h["state_x_lo_var"]] | (vars[h["state_x_hi_var"]] << 8)) & 0xFFFF
                d = vars[h["state_dir_var"]] & 0xFF
                sxw = (state_x - left) & 0xFFFF
                hi = (sxw >> 8) & 0xFF; lo = sxw & 0xFF
                if ((hi + 1) & 0xFF) < 3:
                    frame = vars.get("frame", 0)
                    base_tile = 0x9C + (((frame >> 1) & 2))
                    attr = (int(tvals[base_i + 5]) + (0x40 if d == 1 else 0)) & 0xFF
                    sy = int(tvals[base_i + 4]) & 0xFF
                    if d == 1:
                        # D931: first sprite tile=base+1 at x, second tile=base at x+8
                        if hi == 0:
                            recs.append([sy, (base_tile + 1) & 0xFF, attr, lo])
                            if lo + 8 <= 0xFF:
                                recs.append([sy, base_tile & 0xFF, attr, (lo + 8) & 0xFF])
                        elif hi == 0xFF and lo >= 0xF8:
                            recs.append([sy, base_tile & 0xFF, attr, (lo + 8) & 0xFF])
                    else:
                        # D8D8: first sprite tile=base at x, second tile=base+1 at x+8
                        if hi == 0:
                            recs.append([sy, base_tile & 0xFF, attr, lo])
                            if lo + 8 <= 0xFF:
                                recs.append([sy, (base_tile + 1) & 0xFF, attr, (lo + 8) & 0xFF])
                        elif hi == 0xFF and lo >= 0xF8:
                            recs.append([sy, (base_tile + 1) & 0xFF, attr, (lo + 8) & 0xFF])
            elif kind == "t02_bouncing_group":
                h = self._scene_handler(scene, src["handler_id"])
                if h is None:
                    raise GameIrRuntimeError(f"sprite {sid}: handler {src['handler_id']} not in scene {scene['id']}")
                tvals = self.res.table_values(h["table_resource"])
                stride = int(h["table_stride"])
                base_i = int(h["table_entry_index"]) * stride
                attr = int(tvals[base_i + 6]) & 0xFF
                vec = self.res.table_values(h["vectors_table"])
                bounce = vec[8:24]
                cur_x = (vars[h["state_x_lo_var"]] | (vars[h["state_x_hi_var"]] << 8)) & 0xFFFF
                cur_y = vars[h["state_y_var"]] & 0xFF
                cnt = vars[h["state_counter_var"]] & 0xFF
                y_draw = (cur_y + (bounce[cnt & 0x0F] if bounce else 0)) & 0xFF
                sxw = (cur_x - left) & 0xFFFF
                hi = (sxw >> 8) & 0xFF; lo = sxw & 0xFF
                frame = vars.get("frame", 0)
                base_tile = 0xA0 + (((frame >> 1) & 2))
                if hi == 0:
                    recs.append([y_draw, base_tile & 0xFF, attr, lo])
                    if lo + 8 <= 0xFF:
                        recs.append([y_draw, (base_tile + 1) & 0xFF, attr, (lo + 8) & 0xFF])
                elif hi == 0xFF and lo >= 0xF8:
                    recs.append([y_draw, (base_tile + 1) & 0xFF, attr, (lo + 8) & 0xFF])
            elif kind == "meter_bonus_group":
                frame = vars.get("frame", 0)
                base_tile = 0x84 + (((frame >> 2) & 2))
                attr = (((frame << 2) & 0x40) | 1) & 0xFF
                entries = (scene.get("room_script_stream") or {}).get("entries", [])
                for e in entries:
                    if e.get("kind") != "meter_bonus_object":
                        continue
                    pw = e.get("parameters", {})
                    wx = int(pw["world_x"]) & 0xFFFF
                    py0 = int(pw["screen_y"]) & 0xFF
                    sxw = (wx - left) & 0xFFFF
                    if (sxw >> 8) != 0:
                        continue
                    lo = sxw & 0xFF
                    recs.append([(py0 - 8) & 0xFF, base_tile & 0xFF, attr, lo])
                    recs.append([py0, (base_tile + 1) & 0xFF, attr, lo])
            elif kind == "ambient_b8c5_group":
                if vars.get("ambient.room", 0xFF) != scene.get("room_id", -1):
                    pass
                else:
                    ax = (vars["ambient.x_lo"] | (vars["ambient.x_hi"] << 8)) & 0xFFFF
                    ay = vars["ambient.y"] & 0xFF
                    cd = vars.get("ambient.cooldown", 0) & 0xFF
                    ytab = self.res.table_values(src["y_offset_table"]) if src.get("y_offset_table") else [0] * 64
                    yy = (ay + (ytab[cd] if cd < len(ytab) else 0)) & 0xFF
                    sxw = (ax - left) & 0xFFFF
                    hi = (sxw >> 8) & 0xFF; lo = sxw & 0xFF
                    frame = vars.get("frame", 0)
                    star = vars.get("ambient.star_timer", 0) & 0xFF
                    eff = vars.get("ambient.effect", 0) & 0xFF
                    if star != 0:
                        base_tile = 0xBC; attr = 3; use_d85a = False
                    else:
                        if eff < 8 or eff in (0x0A, 0x0B, 0x0C):
                            base_tile = (0xC0 + ((((frame & 0x0F) >> 3) << 2))) & 0xFF
                        else:
                            base_tile = 0xB8
                        if eff in (0x0B, 0x0C) or eff < 4:
                            attr = 3; use_d85a = False
                        else:
                            attr = 0x43; use_d85a = True
                    if not use_d85a:
                        recs.extend(self._d7dd_quad(lo, hi, yy, base_tile, attr))
                    else:
                        # D85A 2x2 variant (column tile order base+1/base+3 left, base/base+2 right)
                        if hi == 0:
                            recs.append([yy, (base_tile + 1) & 0xFF, attr, lo])
                            recs.append([(yy + 8) & 0xFF, (base_tile + 3) & 0xFF, attr, lo])
                            if lo + 8 <= 0xFF:
                                recs.append([yy, base_tile & 0xFF, attr, (lo + 8) & 0xFF])
                                recs.append([(yy + 8) & 0xFF, (base_tile + 2) & 0xFF, attr, (lo + 8) & 0xFF])
                        elif hi == 0xFF and lo >= 0xF8:
                            x2 = (lo + 8) & 0xFF
                            recs.append([yy, (base_tile + 1) & 0xFF, attr, x2])
                            recs.append([(yy + 8) & 0xFF, (base_tile + 3) & 0xFF, attr, x2])
                            recs.append([yy, base_tile & 0xFF, attr, x2])
                            recs.append([(yy + 8) & 0xFF, (base_tile + 2) & 0xFF, attr, x2])
            elif kind == "hidden_secret_sprite":
                if True:
                    room = scene.get("room_id", -1)
                    rooms = self.res.table_values(src["room_table"])
                    xlos = self.res.table_values(src["x_lo_table"])
                    xhis = self.res.table_values(src["x_hi_table"])
                    ys = self.res.table_values(src["y_table"])
                    groups = self.res.table_values(src["group_table"])
                    masks = self.res.table_values(src["mask_table"])
                    flags = src["secret_flags"]
                    tseq = self.res.table_values(src["tile_sequence_table"]) if src.get("tile_sequence_table") else [0x50]
                    at = vars.get("secret.anim_tick", 0) & 0xFF
                    tile = tseq[(at >> 2) % len(tseq)] & 0xFF
                    for i, rm in enumerate(rooms):
                        if rm != room:
                            continue
                        grp = groups[i] & 0xFF
                        mask = masks[i & 7] & 0xFF
                        if grp >= len(flags):
                            continue
                        if (vars.get(flags[grp], 0) & mask) == 0:
                            continue
                        wx = xlos[i] | (xhis[i] << 8)
                        sxw = (wx - left) & 0xFFFF
                        if (sxw >> 8) != 0:
                            continue
                        recs.append([ys[i] & 0xFF, tile, 0x10, sxw & 0xFF])
            elif kind == "vertical_lift_group":
                entries = (scene.get("room_script_stream") or {}).get("entries", [])
                entry = next((e for e in entries if e.get("id") == src["stream_entry_id"]), None)
                if entry is None or not isinstance(entry.get("render_config"), dict):
                    raise GameIrRuntimeError(f"sprite {sid}: stream entry {src['stream_entry_id']} lacks render_config")
                rc = entry["render_config"]
                h = {"table_resource": rc["table_resource"], "table_stride": rc["table_stride"],
                     "state_y_var": rc["state_y_var"]}
                tiles = rc["tiles"]; sattr = int(rc.get("sprite_attr", 2)); cattr = int(rc.get("chain_attr_override", sattr))
                vals = self.res.table_values(h["table_resource"])
                stride = int(h["table_stride"])
                room = scene.get("room_id", -1)
                idx = -1
                n = len(vals) // stride
                for i in range(n):
                    if vals[i * stride] == room:
                        idx = i; break
                if idx < 0:
                    pass
                else:
                    if vals[idx * stride] == 0x2F and ((vars.get("player.world_x", 0) >> 8) >= 6):
                        idx += 1
                    if idx < n:
                        b = idx * stride
                        wx = vals[b + 1] | (vals[b + 2] << 8)
                        y_top = vals[b + 3]
                        sy = vars[h["state_y_var"]] & 0xFF
                        sxw = (wx - left) & 0xFFFF
                        lo = sxw & 0xFF
                        t = lo + 0xF4; x1 = t & 0xFF; h1 = ((sxw >> 8) + 0xFF + (1 if t > 0xFF else 0)) & 0xFF
                        y_upper = (sy - 0x20) & 0xFF
                        if h1 == 0:
                            recs.append([y_upper, tiles["left_top"], sattr, x1])
                            recs.append([sy, tiles["left_bottom"], sattr, x1])
                        t = x1 + 8; x2 = t & 0xFF; h2 = (h1 + (1 if t > 0xFF else 0)) & 0xFF
                        if h2 == 0:
                            recs.append([y_upper, tiles["mid_top"], sattr, x2])
                            recs.append([sy, tiles["mid_bottom"], sattr, x2])
                        t = x2 + 8; x3 = t & 0xFF; h3 = (h2 + (1 if t > 0xFF else 0)) & 0xFF
                        if h3 == 0:
                            recs.append([y_upper, tiles["right_top"], sattr, x3])
                            recs.append([sy, tiles["right_bottom"], sattr, x3])
                        t = x3 + 0xF8; xl = t & 0xFF; hl = (h3 + 0xFF + (1 if t > 0xFF else 0)) & 0xFF
                        if hl == 0:
                            y_cur = (y_top + 0xF8 + 0xF8) & 0xFF
                            y_lim = (y_cur + 0xE8) & 0xFF
                            yc = (sy - 0x20 + 0xF8) & 0xFF
                            chain = []
                            chain.append([yc, tiles["chain"], sattr, xl])
                            guard = 0
                            while True:
                                guard += 1
                                if guard > 64:
                                    break
                                if yc >= y_lim:
                                    yc = (yc - 8) & 0xFF
                                    chain.append([yc, tiles["chain"], sattr, xl])
                                else:
                                    break
                            if chain:
                                # $9FD6-$9FDC sets attribute byte $22 on the last drawn sprite
                                chain[-1][2] = cattr
                            recs.extend(chain)
            elif kind == "celebration_popup":
                recs = self._celebration_popup_records(src, vars, events, current_tick)
            elif kind == "region_effect_metasprite":
                # Composed with cursor-accurate ordering in oam_composer_v15.
                recs = []
            elif kind in ("t02_h1_group", "t02_h4_group", "t02_h7_group", "t02_h11_group",
                          "bank0_draw_group"):
                # Phase 32-35 v0.18 T02 handler draws are composed directly in
                # oam_composer_v15 (cursor-accurate dynamic geometry).
                recs = []
            else:
                raise GameIrRuntimeError(f"unknown sprite source kind {kind}")
            oam["sources"][sid] = recs
        return oam

    # -- background semantic snapshot ----------------------------------
    def visible_background_tiles(self, vars: dict[str, int], scene: dict[str, Any] | None = None) -> dict[str, Any]:
        scene = scene or self.scene_for(vars)
        layer = self._layer_for(scene, "background")
        if layer is None:
            raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
        tm = self.res.tilemap(layer["tilemap_ref"])
        left = self._left_edge(vars)
        col0 = left // 8
        tiles = []
        palettes = []
        for sy in range(24):
            row_t = []
            row_p = []
            for sx in range(32):
                wc = col0 + sx
                if wc < tm.width:
                    t = tm.tiles[sy * tm.width + wc]
                    attr = tm.attributes[(sy // 4) * (tm.width // 4) + (wc // 4)] if tm.attributes else 0
                    p = self._attr_palette(attr, wc, sy)
                else:
                    t = 0xDF
                    p = 0
                row_t.append(t)
                row_p.append(p)
            tiles.append(row_t)
            palettes.append(row_p)
        return {"left_x": left, "col0": col0, "rows": 24, "cols": 32, "tiles": tiles, "palette_indices": palettes}

    def visible_hud_tiles(self, vars: dict[str, int], scene: dict[str, Any] | None = None) -> dict[str, Any]:
        scene = scene or self.scene_for(vars)
        layer = self._layer_for(scene, "hud")
        if layer is None:
            return {"rows": 0, "cols": 0, "tiles": [], "palette_indices": []}
        tm = self.res.tilemap(layer["tilemap_ref"])
        tiles = [[tm.tiles[r * tm.width + c] for c in range(tm.width)] for r in range(tm.height)]
        for ov in self.hud_overlays:
            val = vars[ov["value_var"]]
            kind = ov.get("kind", "score_digits")
            if kind == "score_digits":
                digits = str(val).rjust(int(ov["digits"]), "0")[-int(ov["digits"]):]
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
        pals = []
        attrs = tm.attributes or b""
        for r in range(tm.height):
            rowp = []
            for c in range(tm.width):
                if attrs:
                    attr = attrs[c // 4] if c // 4 < len(attrs) else 0
                    p = (attr >> ((((r & 3) // 2) * 2 + ((c & 3) // 2)) * 2)) & 3
                else:
                    p = 0
                rowp.append(p)
            pals.append(rowp)
        return {"rows": tm.height, "cols": tm.width, "tiles": tiles, "palette_indices": pals}

    # -- rendering -----------------------------------------------------
    def render(self, vars: dict[str, int], *, events: list[dict[str, Any]] | None = None, current_tick: int | None = None) -> RenderedFrame:
        scene = self.scene_for(vars)
        bg_layer = self._layer_for(scene, "background")
        hud_layer = self._layer_for(scene, "hud")
        if bg_layer is None:
            raise GameIrRuntimeError(f"no background layer for scene {scene['id']}")
        w, h = self.width, self.height
        idx_buf = bytearray(w * h)
        bgpal = self.res.palette_colors(bg_layer["palette_ref"])
        backdrop = bgpal[0] & 0x3F
        for i in range(len(idx_buf)):
            idx_buf[i] = backdrop
        # background layer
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
                attr = bg_tm.attributes[(ty // 4) * (bg_tm.width // 4) + (tx // 4)] if bg_tm.attributes else 0
                pal_idx = self._attr_palette(attr, tx, ty)
                for py in range(8):
                    sy = ty * 8 + py
                    if sy >= self.playfield_height:
                        continue
                    for px in range(8):
                        sx = screen_x + px
                        if 0 <= sx < w:
                            c = self._tile_pixel_color(bg_chr, bg_pt, tile, px, py)
                            idx_buf[sy * w + sx] = bgpal[pal_idx * 4 + c] & 0x3F
        # HUD layer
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
                            idx_buf[sy * w + sx] = hud_pal[pal_idx * 4 + col] & 0x3F
        # sprite sources
        oam = self.build_semantic_oam(vars, events=events, current_tick=current_tick)["sources"]
        order = sorted(
            [s for s in self.sprite_sources if s["id"] in oam],
            key=lambda s: 0 if s["kind"] in ("static_quad", "world_object_quad") else (
                1 if s["kind"] in ("scripted_object_quad", "t02_object_quad", "t02_oscillating_group") else 2),
        )
        for src in order:
            recs = oam[src["id"]]
            if src["kind"] == "metasprite":
                sppal = self.res.palette_colors(self._sprite_palette_ref(src, scene, bg_layer))
                pt = int(src["pattern_table"])
                chr_data = self._chr(bg_layer["tileset_ref"])
                for y, tile, attr, x in recs:
                    hflip = bool(attr & 0x40)
                    vflip = bool(attr & 0x80)
                    pal_idx = attr & 3
                    for py in range(8):
                        sy = y + py
                        if not (0 <= sy < h):
                            continue
                        for px in range(8):
                            sx = x + px
                            if not (0 <= sx < w):
                                continue
                            c = self._tile_pixel_color(chr_data, pt, tile, px, py, hflip, vflip)
                            if c == 0:
                                continue
                            idx_buf[sy * w + sx] = sppal[pal_idx * 4 + c] & 0x3F
            else:
                if src["kind"] == "world_object_quad":
                    obj = self._scene_object(scene, src["object_id"])
                    pt = int(obj["rendering"]["pattern_table"])
                    pal_ref = src.get("palette_ref") or obj["rendering"]["palette_ref"]
                    sppal = self.res.palette_colors(pal_ref)
                else:
                    sppal = self.res.palette_colors(self._sprite_palette_ref(src, scene, bg_layer))
                    pt = int(src["pattern_table"])
                chr_data = self._chr(bg_layer["tileset_ref"])
                for n, (y, tile, attr, x) in enumerate(recs):
                    pal_idx = attr & 3
                    for py in range(8):
                        sy = y + py
                        if not (0 <= sy < h):
                            continue
                        for px in range(8):
                            sx = x + px
                            if not (0 <= sx < w):
                                continue
                            c = self._tile_pixel_color(chr_data, pt, tile, px, py)
                            if c == 0:
                                continue
                            idx_buf[sy * w + sx] = sppal[pal_idx * 4 + c] & 0x3F
        rgb = bytearray(w * h * 3)
        for i, c in enumerate(idx_buf):
            rc = self.rgb_table[c & 0x3F]
            rgb[i * 3] = rc[0] & 0xFF
            rgb[i * 3 + 1] = rc[1] & 0xFF
            rgb[i * 3 + 2] = rc[2] & 0xFF
        return RenderedFrame(w, h, bytes(rgb), bytes(idx_buf))
