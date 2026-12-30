"""Backward-compatible Game IR v0.15.0 playfield OAM composer.

The original game builds shadow OAM incrementally through the shared cursor
``$0015`` starting at ``$48`` every frame, with per-routine cursor guards:

* ``$D7DD`` / ``$D85A`` 2x2 draws: suppressed when cursor == 0 or >= 0xEF
* ``$D8D8`` / ``$D931`` 2-wide draws: suppressed when cursor == 0 or >= 0xF7
* ``$D7BF`` single-sprite draw: suppressed only when cursor == 0
* ``$FC11`` celebration popup cursor wrap law (stops at 0xFC)
* the room-script OAM priority pass runs at its stream position over slots
  already written (``$48..$15``)

This module replays that deterministic draw order read-only from authoritative
runtime variables/events and returns the ordered playfield OAM records together
with their sprite-source identifiers.  The renderer uses the list both for
NES 8-sprites-per-scanline composition and (with the HUD overlay slots) for
OAM-snapshot validation.
"""
from __future__ import annotations

import json
from typing import Any




def _load_descriptors(renderer: Any, ref_id: str) -> list[dict[str, Any]]:
    cache = renderer.__dict__.setdefault("_v15_descriptor_cache", {})
    if ref_id not in cache:
        rec = next((r for r in renderer.ir.get("resources", {}).get("metasprite_descriptors", [])
                    if r.get("id") == ref_id), None)
        if rec is None:
            raise RuntimeError(f"unknown metasprite descriptor resource {ref_id}")
        path = renderer.res._resolve(rec["path"])
        doc = json.loads(path.read_text(encoding="utf-8"))
        cache[ref_id] = doc.get("descriptors", [])
    return cache[ref_id]


def _f84c_overlap(center_x: int, half_w: int, center_y: int, half_h: int,
                  world_x: int, feet: int) -> bool:
    cy = center_y & 0xFF
    feet &= 0xFF
    if ((cy - half_h) & 0xFF) >= feet:
        return False
    if ((cy + half_h) & 0xFF) < feet:
        return False
    cx = center_x & 0xFFFF
    px = world_x & 0xFFFF
    if ((cx - half_w) & 0xFFFF) >= px:
        return False
    return ((cx + half_w) & 0xFFFF) >= px


def _oam_frame_parity(vars_: dict[str, int], frame_var: str) -> int:
    return int(vars_.get(frame_var, 0)) & 0x01


def _v16_room_scripts_cfg(renderer: Any) -> dict[str, Any]:
    cache = renderer.__dict__.get("_v16_room_scripts_cfg")
    if cache is not None:
        return cache
    cfg: dict[str, Any] = {}
    proc = renderer.ir.get("behaviors", {}).get("procedures", {}).get("room_scripts", {})
    for step in proc.get("steps", []):
        if isinstance(step, dict) and step.get("op") == "room_scripts_tick":
            cfg = step
            break
    renderer.__dict__["_v16_room_scripts_cfg"] = cfg
    return cfg


def _rng_forward(a: int, b: int, c: int) -> tuple[int, int, int, int]:
    a1 = (a - 1) & 0xFF
    carry = 1 if a >= 1 else 0
    t = a1 ^ b
    a2 = ((t << 1) | carry) & 0xFF
    carry2 = (t >> 7) & 1
    c2 = ((carry2 << 7) | (c >> 1)) & 0xFF
    carry3 = c & 1
    u = a2 ^ 0xFF
    a3 = ((u << 1) | carry3) & 0xFF
    b2 = (a3 ^ 0x30 ^ b) & 0xFF
    return a2, b2, c2, b2 ^ c2


def _rng_preimages(a2: int, b2: int, c2: int) -> list[tuple[int, int, int]]:
    out: list[tuple[int, int, int]] = []
    for carry3 in (0, 1):
        t = ((c2 >> 7) << 7) | (a2 >> 1)
        carry = a2 & 1
        a3 = (((a2 ^ 0xFF) << 1) | carry3) & 0xFF
        b = (b2 ^ a3 ^ 0x30) & 0xFF
        a1 = t ^ b
        a = (a1 + 1) & 0xFF
        if (1 if a >= 1 else 0) != carry:
            continue
        c = ((c2 & 0x7F) << 1) | carry3
        fa, fb, fc, _res = _rng_forward(a, b, c)
        if (fa, fb, fc) == (a2, b2, c2):
            cand = (a, b, c)
            if cand not in out:
                out.append(cand)
    return out


def _rng_inverse(a2: int, b2: int, c2: int) -> tuple[int, int, int]:
    out = _rng_preimages(a2, b2, c2)
    if not out:
        raise RuntimeError(f"RNG inverse failed for state {(a2, b2, c2)}")
    return out[0]


def _rng_backward_chain(final_state: tuple[int, int, int], n_steps: int) -> list[tuple[int, int, int]] | None:
    """Return one valid pre-state chain [s0..sN] for the non-injective 3-byte LFSR."""
    front: set[tuple[int, int, int]] = {final_state}
    layers: list[list[tuple[int, int, int]]] = [[final_state]]
    for _ in range(n_steps):
        nxt: set[tuple[int, int, int]] = set()
        for st in front:
            for pre in _rng_preimages(st[0], st[1], st[2]):
                nxt.add(pre)
        if not nxt:
            return None
        if len(nxt) > 64:
            return None
        front = nxt
        layers.append(sorted(nxt))
    # pick a deterministic candidate at depth N and verify it reaches final_state in N steps
    for start in layers[n_steps]:
        states = [start]
        cur = start
        ok = True
        for _ in range(n_steps):
            fa, fb, fc, _res = _rng_forward(*cur)
            cur = (fa, fb, fc)
            states.append(cur)
        if cur == final_state:
            return states
    return None


def _draw_rng_event(events: list[dict[str, Any]] | None, current_tick: int | None,
                    event_name: str | None) -> list[int] | None:
    if not event_name or not events or current_tick is None:
        return None
    for ev in events:
        if ev.get("type") != "emit" or ev.get("event") != event_name:
            continue
        if int(ev.get("tick", -1)) != int(current_tick):
            continue
        vals = ev.get("values") or {}
        rng_list = vals.get("rng_a")
        if isinstance(rng_list, list):
            return [int(x) if isinstance(x, int) else -1 for x in rng_list]
    return None


def compose_playfield_oam(renderer: Any, pres: Any, scene: dict[str, Any],
                          vars_: dict[str, int], *,
                          events: list[dict[str, Any]] | None = None,
                          current_tick: int | None = None) -> list[tuple[str, list[int]]]:
    """Return playfield OAM records in OAM slot order as ``(source_id, [y,tile,attr,x])``."""
    oam_vars = pres.semantic_oam_vars(vars_)
    raw_sources = renderer.build_semantic_oam(oam_vars, events=events, current_tick=current_tick)["sources"]
    sources = [s for s in renderer.sprite_sources
               if (s.get("scene_ref") is None or s.get("scene_ref") == scene["id"])]
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for s in sources:
        by_kind.setdefault(s["kind"], []).append(s)

    def first_src(kind: str, handler_id: str | None = None) -> dict[str, Any] | None:
        for s in by_kind.get(kind, []):
            if handler_id is None or s.get("handler_id") == handler_id:
                return s
        return None

    ev_idx = pres.event_index(events) if events is not None else None
    tick_evs = ev_idx.events_at_tick(current_tick) if (ev_idx is not None and current_tick is not None) else (events or [])
    frame_var = pres.frame_counter.get("ir_var", "frame")
    parity = _oam_frame_parity(oam_vars, frame_var)
    left = (int(oam_vars.get("scroll.left_x", 0)) | (int(oam_vars.get("scroll.left_x_hi", 0)) << 8)) & 0xFFFF
    cursor = 0x48
    records: list[tuple[str, list[int]]] = []

    def emit(src_id: str, rec: list[Any]) -> None:
        records.append((src_id, [int(rec[0]) & 0xFF, int(rec[1]) & 0xFF,
                                 int(rec[2]) & 0xFF, int(rec[3]) & 0xFF]))

    def d7dd_ok() -> bool:
        return cursor != 0 and cursor < 0xEF

    def d8d8_ok() -> bool:
        return cursor != 0 and cursor < 0xF7

    def d85a_quad(x_lo: int, x_hi: int, y: int, base: int, attr: int) -> list[list[int]]:
        return renderer._d85a_quad(x_lo, x_hi, y, base, attr)

    def d7dd_quad(x_lo: int, x_hi: int, y: int, base: int, attr: int) -> list[list[int]]:
        return renderer._d7dd_quad(x_lo, x_hi, y, base, attr)

    def advance_sprite() -> None:
        nonlocal cursor
        cursor = (cursor + 4) & 0xFF

    def advance_n(n: int) -> None:
        nonlocal cursor
        cursor = (cursor + 4 * int(n)) & 0xFF

    def draw_d8_like(src_id: str, x_lo: int, x_hi: int, y: int, base: int, attr: int,
                     reverse: bool) -> None:
        """Replay $D8D8 (reverse=False) / $D931 (reverse=True) 2-tile draw."""
        nonlocal cursor
        if cursor == 0 or cursor >= 0xF7:
            return
        x_lo &= 0xFF
        x_hi &= 0xFF
        y &= 0xFF
        base &= 0xFF
        attr &= 0xFF
        if x_hi == 0:
            first_tile = ((base + 1) & 0xFF) if reverse else base
            second_tile = base if reverse else ((base + 1) & 0xFF)
            emit(src_id, [y, first_tile, attr, x_lo])
            advance_sprite()
            if x_lo + 8 > 0xFF:
                return
            emit(src_id, [y, second_tile, attr, (x_lo + 8) & 0xFF])
            advance_sprite()
        elif x_hi == 0xFF and x_lo >= 0xF8:
            wrapped_tile = base if reverse else ((base + 1) & 0xFF)
            emit(src_id, [y, wrapped_tile, attr, (x_lo + 8) & 0xFF])
            advance_sprite()

    def emit_d7bf(src_id: str, y: int, tile: int, attr: int, x: int) -> None:
        nonlocal cursor
        if cursor == 0:
            return
        emit(src_id, [y & 0xFF, tile & 0xFF, attr & 0xFF, x & 0xFF])
        advance_sprite()

    def emit_record_if_cursor(src_id: str, rec: list[int], guard_kind: str = "single") -> None:
        nonlocal cursor
        if guard_kind == "single":
            if cursor == 0:
                return
        elif not d7dd_ok():
            return
        emit(src_id, rec)
        advance_sprite()

    # -- 1. player metasprite (drawn in player_update, before anything else) --
    player_src = first_src("metasprite")
    if player_src is not None:
        lift_ride_v16 = bool(
            getattr(pres, "is_v016", False)
            and int(scene.get("room_id", -1)) in (45, 46, 47)
            and int(vars_.get("player.anim_state", 0)) == 0x12
        )
        for rec in raw_sources.get(player_src["id"], []):
            if lift_ride_v16:
                rr = [int(rec[0]) & 0xFF, int(rec[1]) & 0xFF, int(rec[2]) & 0xFF, int(rec[3]) & 0xFF]
                rr[0] = (rr[0] - 2) & 0xFF
                emit(player_src["id"], rr)
            else:
                emit(player_src["id"], rec)
            advance_sprite()

    # -- 2. celebration popup (even frame pre-T02 position) ------------------
    popup_src = first_src("celebration_popup")
    popup_event = None
    popup_event_name = None
    if popup_src is not None:
        cfg = renderer._phase20_fc11_cfg() or {}
        popup_event_name = cfg.get("emit_event") or "oam.fc11_draw"
        if events is not None and current_tick is not None:
            for ev in tick_evs:
                if (ev.get("tick") == current_tick and ev.get("type") == "emit"
                        and ev.get("event") == popup_event_name):
                    popup_event = ev
                    break

    def draw_popup() -> None:
        nonlocal cursor
        if popup_event is None or popup_src is None:
            return
        vals = popup_event.get("values", {})
        cb = vals.get("cursor_before")
        ca = vals.get("cursor_after")
        if isinstance(cb, int):
            cursor = cb & 0xFF
        for rec in raw_sources.get(popup_src["id"], []):
            slot = (cursor // 4) if cursor % 4 == 0 else -1
            if slot >= 18 and cursor != 0:
                idx = slot - 18
                rr = [int(rec[0]) & 0xFF, int(rec[1]) & 0xFF, int(rec[2]) & 0xFF, int(rec[3]) & 0xFF]
                if idx < len(records):
                    records[idx] = (popup_src["id"], rr)
                else:
                    while len(records) < idx:
                        records.append(("__padding__", [0xEF, 0, 0, 0]))
                    records.append((popup_src["id"], rr))
                cursor = (cursor + 4) & 0xFF
            else:
                emit(popup_src["id"], rec)
                advance_sprite()
        if isinstance(ca, int):
            cursor = ca & 0xFF

    if parity == 0:
        draw_popup()

    # -- 3. hidden secrets star (after even popup, before T02) ---------------
    star_src = first_src("hidden_secret_sprite")
    if star_src is not None:
        res = renderer.res
        sroom = int(scene.get("room_id", -1))
        srooms = res.table_values(star_src["room_table"])
        sxlo = res.table_values(star_src["x_lo_table"])
        sxhi = res.table_values(star_src["x_hi_table"])
        sys_ = res.table_values(star_src["y_table"])
        sgrp = res.table_values(star_src["group_table"])
        smask = res.table_values(star_src["mask_table"])
        sflags = star_src["secret_flags"]
        stseq = res.table_values(star_src["tile_sequence_table"]) if star_src.get("tile_sequence_table") else [0x50]
        sat = int(oam_vars.get("secret.anim_tick", 0)) & 0xFF
        stile = int(stseq[(sat >> 2) % len(stseq)]) & 0xFF
        pickup_tick = False
        if events is not None and current_tick is not None:
            for ev in tick_evs:
                if (ev.get("tick") == current_tick and ev.get("type") == "sound"
                        and int(ev.get("sfx_id", -1)) == 20):
                    pickup_tick = True
                    break
        sprx = int(oam_vars.get("player.screen_x", 0)) & 0xFF
        spry = int(oam_vars.get("player.screen_y", 0)) & 0xFF
        cooldown_ok = int(oam_vars.get("secret.cooldown", 0)) == 0
        if cooldown_ok:
            for i, rm in enumerate(srooms):
                if int(rm) != sroom:
                    continue
                if i >= len(sxlo) or i >= len(sxhi) or i >= len(sys_) or i >= len(sgrp):
                    continue
                grp = int(sgrp[i]) & 0xFF
                mask = int(smask[i & 7]) & 0xFF
                if grp >= len(sflags):
                    continue
                flag_val = int(oam_vars.get(sflags[grp], 0)) & 0xFF
                visible = (flag_val & mask) != 0
                if not visible and pickup_tick:
                    wx_ = (int(sxlo[i]) | (int(sxhi[i]) << 8)) & 0xFFFF
                    diff_ = (wx_ - left) & 0xFFFF
                    if (diff_ >> 8) == 0:
                        sx_ = diff_ & 0xFF
                        sy_ = int(sys_[i]) & 0xFF
                        # hidden-secret overlap test (bank13 $B31F)
                        if (((sx_ - sprx + 0x14) & 0xFF) < 0x20
                                and ((sy_ - spry + 0x1E) & 0xFF) < 0x10):
                            visible = True
                if not visible:
                    continue
                wx_ = (int(sxlo[i]) | (int(sxhi[i]) << 8)) & 0xFFFF
                diff_ = (wx_ - left) & 0xFFFF
                if (diff_ >> 8) != 0:
                    continue
                emit(star_src["id"], [int(sys_[i]) & 0xFF, stile, 0x10, diff_ & 0xFF])
                advance_sprite()

    # -- 4. T02 handler dispatch in scene handler order ----------------------
    for h in scene.get("script_handlers", []):
        kind = h.get("kind")
        if kind == "overlap_toggle_object":
            src = None
            for s in by_kind.get("t02_object_quad", []):
                if s.get("handler_id") == h["id"]:
                    src = s
                    break
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and d7dd_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind == "oscillating_meter_object":
            src = first_src("t02_oscillating_group")
            if src is None:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h["table_stride"])
            base_i = int(h["table_entry_index"]) * stride
            wx = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
            min_y = int(tvals[base_i + 2]) & 0xFF
            margin = int(h["visibility_margin"])
            sxw = (wx - left) & 0xFFFF
            hi = (sxw >> 8) & 0xFF
            lo = sxw & 0xFF
            if not (hi == 0 or (hi == 0xFF and lo >= ((0x100 - margin) & 0xFF))):
                continue
            cur = int(oam_vars.get(h["state_y_var"], 0)) & 0xFF
            base = int(h["tile_base_high"]) if (cur & int(h["tile_base_switch_mask"])) else int(h["tile_base_low"])
            attr = int(h["sprite_attr"]) & 0xFF
            head = renderer._d7dd_quad(lo, hi, cur, base & 0xFF, attr)
            chain: list[list[int]] = []
            x_tail = lo + 4
            if x_tail <= 0xFF:
                chain_tile = int(h["chain_tile"]) & 0xFF
                step = int(h["draw_chain_y_offset"])
                a = cur
                guard = 0
                while True:
                    guard += 1
                    if guard > 64:
                        break
                    a = (a + step) & 0xFF
                    if a >= min_y:
                        chain.append([a, chain_tile, attr, x_tail & 0xFF])
                    else:
                        break
                chain.append([min_y & 0xFF, chain_tile, attr, x_tail & 0xFF])
            if head and d7dd_ok():
                for rec in head:
                    emit(src["id"], rec)
                advance_n(len(head))
            for rec in chain:
                if cursor == 0:
                    break
                emit(src["id"], rec)
                advance_sprite()
        elif kind == "moving_meter_platform":
            src = None
            for s in by_kind.get("t02_moving_meter_platform_group", []):
                if s.get("handler_id") == h["id"]:
                    src = s
                    break
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and d8d8_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind == "bouncing_meter_object":
            src = None
            for s in by_kind.get("t02_bouncing_group", []):
                if s.get("handler_id") == h["id"]:
                    src = s
                    break
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and d8d8_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))

        elif kind == "oscillating_bonus_object":
            src = first_src("t02_oscillating_bonus_group")
            if src is None:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h.get("table_stride", 5))
            base_i = int(h["table_entry_index"]) * stride
            wx = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
            sxw = (wx - left) & 0xFFFF
            if (sxw >> 8) != 0:
                continue
            y = int(oam_vars.get(h["state_y_var"], 0)) & 0xFF
            d = int(oam_vars.get(h["state_dir_var"], 0)) & 0xFF
            if d == 0:
                continue
            tile = 0xA4
            if 0x10 < d <= 0x1F:
                dd = (d + 1) & 0x1F
                if dd == 0:
                    dd = 0x1F
                tile = (tile + (dd >> 3)) & 0xFF
            if cursor != 0:
                emit(src["id"], [y, tile, 0, sxw & 0xFF])
                advance_sprite()
        elif kind == "wandering_hazard_object":
            src = first_src("t02_wandering_hazard_group", h.get("id"))
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and d7dd_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind == "horizontal_moving_platform":
            src = first_src("t02_horizontal_moving_group", h.get("id"))
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and d7dd_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind == "visited_bonus_pickup":
            src = first_src("t02_visited_bonus_group")
            if src is None:
                continue
            flag_val = int(oam_vars.get(h["flag_word_var"], 0)) & 0xFF
            if (flag_val & int(h["flag_mask"])) == 0:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h.get("table_stride", 3))
            base_i = int(h["table_entry_index"]) * stride
            wx = int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)
            sy = int(tvals[base_i + 2]) & 0xFF
            sxw = (wx - left) & 0xFFFF
            lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
            if not (hi == 0 or (hi == 0xFF and lo >= 0xF8)):
                continue
            frame = int(oam_vars.get(frame_var, 0)) & 0xFF
            tile_base = 0xA8 if frame >= 0xF5 else 0x88
            recs = d7dd_quad(lo, hi, (sy - 8) & 0xFF, tile_base, 0)
            if recs and d7dd_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))

        elif kind == "oscillating_object_h1":
            src = first_src("t02_h1_group")
            if src is None:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h.get("table_stride", 3))
            base_i = int(h["table_entry_index"]) * stride
            wx = (int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)) & 0xFFFF
            sxw = (wx - left) & 0xFFFF
            lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
            margin = int(h.get("visibility_margin", 8))
            if not (hi == 0 or (hi == 0xFF and lo >= ((0x100 - margin) & 0xFF))):
                continue
            y = int(oam_vars.get(h["state_y_var"], 0)) & 0xFF
            recs = d7dd_quad(lo, hi, y, int(h.get("tile_base", 0xCB)) & 0xFF,
                             int(h.get("sprite_attr", 0x20)) & 0xFF)
            if recs and d7dd_ok():
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind == "wandering_object_h4":
            src = first_src("t02_h4_group", h.get("id"))
            if src is None:
                continue
            x_lo = int(oam_vars.get(h["state_x_lo_var"], 0)) & 0xFF
            x_hi = int(oam_vars.get(h["state_x_hi_var"], 0)) & 0xFF
            x = ((x_hi << 8) | x_lo) & 0xFFFF
            y = int(oam_vars.get(h["state_y_var"], 0)) & 0xFF
            phase = int(oam_vars.get(h["state_phase_var"], 0)) & 7
            frame = int(oam_vars.get(frame_var, 0)) & 0xFF
            sxw = (x - left) & 0xFFFF
            diff_lo, diff_hi = sxw & 0xFF, (sxw >> 8) & 0xFF
            base_tile = ((frame & 2) + int(h.get("tile_base_add", 0xB8))) & 0xFF
            idx = (phase * int(h.get("tile_phase_scale", 4))) & 0xFF
            flip_thresh = int(h.get("tile_phase_flip_threshold", 0x14))
            if idx >= flip_thresh:
                tile = (base_tile + int(h.get("tile_alt_add", 0x20)) - idx) & 0xFF
                attr = int(h.get("sprite_attr_flip", 0x42)) & 0xFF
                reverse = True
            else:
                tile = (base_tile + idx) & 0xFF
                attr = int(h.get("sprite_attr_low", 0x02)) & 0xFF
                reverse = False
            draw_d8_like(src["id"], diff_lo, diff_hi, y, tile, attr, reverse)
        elif kind == "falling_object_h7":
            src = first_src("t02_h7_group", h.get("id"))
            if src is None:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h.get("table_stride", 5))
            base_i = int(h["table_entry_index"]) * stride
            wx = (int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)) & 0xFFFF
            y_base = int(tvals[base_i + int(h.get("y_base_field", 2))]) & 0xFF
            attr = int(tvals[base_i + int(h.get("attr_field", 4))]) & 0xFF
            sxw = (wx - left) & 0xFFFF
            lo, hi = sxw & 0xFF, (sxw >> 8) & 0xFF
            if hi != 0:
                continue
            cur = int(oam_vars.get(h["state_len_var"], 0)) & 0xFF
            chain_tile = int(h.get("tile_chain", 0x88)) & 0xFF
            cap_tile = int(h.get("tile_cap", 0x8D)) & 0xFF
            emit_d7bf(src["id"], y_base, chain_tile, attr, lo)
            yy = (y_base + 8) & 0xFF
            guard = 0
            while yy < cur and guard < 64:
                emit_d7bf(src["id"], yy, chain_tile, attr, lo)
                yy = (yy + 8) & 0xFF
                guard += 1
            emit_d7bf(src["id"], cur, cap_tile, attr, lo)
        elif kind == "moving_object_h11":
            src = first_src("t02_h11_group", h.get("id"))
            if src is None:
                continue
            tvals = renderer.res.table_values(h["table_resource"])
            stride = int(h.get("table_stride", 8))
            base_i = int(h["table_entry_index"]) * stride
            x_min = (int(tvals[base_i]) | (int(tvals[base_i + 1]) << 8)) & 0xFFFF
            x_max = (int(tvals[base_i + 2]) | (int(tvals[base_i + 3]) << 8)) & 0xFFFF
            tab_y = int(tvals[base_i + 4]) & 0xFF
            tab_attr = int(tvals[base_i + 5]) & 0xFF
            player_x = int(vars_.get("player.world_x", 0)) & 0xFFFF
            p_hi = (player_x >> 8) & 0xFF
            x_min_hi = (x_min >> 8) & 0xFF
            x_max_hi = (x_max >> 8) & 0xFF
            visible = True
            if x_min_hi != 0 and (x_min_hi - 1) > p_hi:
                visible = False
            if ((x_max_hi + 1) & 0xFF) < p_hi:
                visible = False
            if not visible:
                continue
            x_lo = int(oam_vars.get(h["state_x_lo_var"], 0)) & 0xFF
            x_hi = int(oam_vars.get(h["state_x_hi_var"], 0)) & 0xFF
            d = int(oam_vars.get(h["state_dir_var"], 0)) & 0xFF
            x = ((x_hi << 8) | x_lo) & 0xFFFF
            sxw = (x - left) & 0xFFFF
            diff_lo, diff_hi = sxw & 0xFF, (sxw >> 8) & 0xFF
            frame = int(oam_vars.get(frame_var, 0)) & 0xFF
            attr = (tab_attr + (int(h.get("sprite_attr_add", 0x40)) if d == 1 else 0)) & 0xFF
            base_tile = (((frame >> 1) & 2) + int(h.get("tile_base_add", 0x9C))) & 0xFF
            reverse = (d < 0x80)
            draw_d8_like(src["id"], diff_lo, diff_hi, tab_y, base_tile, attr, reverse)

    # -- 5. room-script stream in entry order --------------------------------
    stream = scene.get("room_script_stream") or {}
    entries = sorted(stream.get("entries", []), key=lambda e: int(e.get("order", 0)))
    b252_recs: list[list[int]] = []
    ambient_pre_a: int | None = None
    mb_src = first_src("meter_bonus_group")
    mb_recs = raw_sources.get(mb_src["id"], []) if mb_src else []
    mb_idx = 0
    _BANK0_DRAW_KINDS = {
        "special_warp_bb7e", "region_screen_shift", "ppu_chr_packet_animation", "chest_draw_949c",
        "floor_drift_9afe", "state_draw_9c0c", "rising_platform_952e", "launch_9793", "ride_9850",
        "bounce_9906", "rug_launch_a845", "spring_a996", "crumble_a4b6", "burn_b0f2",
        "popup_spin_aeee", "river_aaf2", "winch_8e75", "portcullis_draw_8fef", "overlay_bbc8",
        "pogie_trigger_aa2b", "medicine_use_9a7d", "cymbals_use_9c92", "rope_use_9311",
    }
    for entry in entries:
        kind_entry = entry.get("kind")
        if kind_entry in _BANK0_DRAW_KINDS:
            src = first_src("bank0_draw_group")
            if src is None:
                continue
            if not events or current_tick is None:
                continue
            order_v = int(entry.get("order", 0))
            for ev in tick_evs:
                if not isinstance(ev, dict) or ev.get("type") != "emit" or ev.get("event") != "oam.bank0_draw":
                    continue
                if int(ev.get("tick", -1)) != int(current_tick):
                    continue
                vals = ev.get("values") or {}
                if int(vals.get("order", -1)) != order_v:
                    continue
                cb = vals.get("cursor_before")
                ca = vals.get("cursor_after")
                if isinstance(cb, int):
                    cursor = cb & 0xFF
                prim = vals.get("prim")
                x_lo = int(vals.get("x_lo", 0)) & 0xFF
                x_hi = int(vals.get("x_hi", 0)) & 0xFF
                y = int(vals.get("y", 0)) & 0xFF
                if prim == "d7dd":
                    if cursor != 0 and cursor < 0xEF:
                        recs = d7dd_quad(x_lo, x_hi, y, int(vals.get("tile", 0)) & 0xFF,
                                         int(vals.get("attr", 0)) & 0xFF)
                        for rec in recs:
                            emit(src["id"], rec)
                elif prim == "d8d8":
                    draw_d8_like(src["id"], x_lo, x_hi, y, int(vals.get("tile", 0)) & 0xFF,
                                 int(vals.get("attr", 0)) & 0xFF, bool(vals.get("reverse", 0)))
                elif prim == "d7bf":
                    emit_d7bf(src["id"], y, int(vals.get("tile", 0)) & 0xFF,
                              int(vals.get("attr", 0)) & 0xFF, int(vals.get("x", 0)) & 0xFF)
                elif prim in ("metasprite", "metasprite522"):
                    idx = int(vals.get("index", 0)) & 0xFF
                    mirror = bool(vals.get("mirror", 0))
                    descs = _load_descriptors(renderer, "metasprite.descriptors_E383")
                    if 0 <= idx < len(descs):
                        wide = prim == "metasprite"
                        if wide and ((x_hi + 1) & 0xFF) >= 3:
                            pass
                        else:
                            desc = descs[idx]
                            stopped = False
                            for sub in desc.get("subdescriptors", []):
                                x_step = int(sub["x_step"])
                                y_step = int(sub["y_step"])
                                x_off = int(sub["x_offset"])
                                y_off = int(sub["y_offset"])
                                if mirror:
                                    x_step = -x_step
                                off = x_off if x_step >= 0 else (x_step - x_off)
                                y_off_eff = y_off if y_step >= 0 else (y_step - y_off)
                                base_x = (x_lo if not wide else ((x_lo | (x_hi << 8)) + off)) & 0xFFFF
                                if not wide:
                                    base_x = (x_lo + off) & 0xFF
                                y_cur = (y + y_off_eff) & 0xFF
                                cols = int(sub["columns"]); rows = int(sub["rows"])
                                tiles = sub.get("tiles_row_major", [])
                                sattr = int(sub.get("attr", 0)) & 0xFF
                                if mirror:
                                    sattr ^= 0x40
                                for r in range(rows):
                                    cx = base_x
                                    for c in range(cols):
                                        if (r * cols + c) < len(tiles):
                                            if wide:
                                                visible = ((cx >> 8) & 0xFF) == 0
                                            else:
                                                visible = True
                                                cx = cx & 0xFF
                                            if visible and cursor != 0:
                                                emit(src["id"], [y_cur, int(tiles[r * cols + c]) & 0xFF,
                                                                 sattr, cx & 0xFF])
                                                advance_sprite()
                                                if cursor == 0:
                                                    stopped = True
                                        if stopped:
                                            break
                                        if wide:
                                            cx = (cx + x_step) & 0xFFFF
                                        else:
                                            cx = (cx + x_step) & 0xFF
                                    if stopped:
                                        break
                                    y_cur = (y_cur + y_step) & 0xFF
                                if stopped:
                                    break
                if isinstance(ca, int):
                    cursor = ca & 0xFF
            continue
        if kind_entry == "meter_bonus_object":
            if mb_src is None:
                continue
            pw = entry.get("parameters", {})
            wx = int(pw["world_x"]) & 0xFFFF
            if ((wx - left) & 0xFFFF) >> 8 != 0:
                continue
            chunk = mb_recs[mb_idx:mb_idx + 2]
            mb_idx += 2
            for rec in chunk:
                if cursor == 0:
                    break
                emit(mb_src["id"], rec)
                advance_sprite()
        elif kind_entry == "region_meter_effect":
            room_cfg = pres.room_config(int(oam_vars.get("scene.room_id", 0)))
            rcfg = room_cfg.get("region_effect")
            if not rcfg:
                continue
            src_id = rcfg.get("sprite_source")
            src = next((s for s in sources if s["id"] == src_id), None)
            if src is None:
                continue
            tmr = int(oam_vars.get(rcfg["timer_var"], 0)) & 0xFF
            frame_phase = int(oam_vars.get(rcfg["frame_var"], 0)) & 0xFF
            v35 = 0
            index = int(rcfg["metasprite_index_idle"])
            if tmr != 0:
                index = int(rcfg["metasprite_index_timer"])
            else:
                pxv = int(oam_vars.get(rcfg["player_world_x_var"], 0)) & 0xFFFF
                pyv = int(oam_vars.get(rcfg["player_screen_y_var"], 0)) & 0xFF
                if _f84c_overlap(int(rcfg["overlap_center_x"]), int(rcfg["overlap_half_w"]),
                                 int(rcfg["overlap_center_y"]), int(rcfg["overlap_half_h"]),
                                 pxv, pyv):
                    dx = (int(rcfg["overlap_center_x"]) - pxv) & 0xFFFF
                    if not (dx & 0x8000):
                        if dx < 0x1E:
                            if dx < int(rcfg["hazard_dx_lt"]):
                                v35 = 0x1E
                            else:
                                v35 = (0x1E - dx) & 0xFF
                            index = (int(rcfg["frame_index_base"])
                                     + ((frame_phase >> int(rcfg["frame_shift"])) & int(rcfg["frame_mask"]))) & 0xFF
                        else:
                            index = (int(rcfg["frame_index_base"])
                                     + ((frame_phase >> int(rcfg["frame_shift"])) & int(rcfg["frame_mask"]))) & 0xFF
                    else:
                        index = (int(rcfg["frame_index_base"])
                                 + ((frame_phase >> int(rcfg["frame_shift"])) & int(rcfg["frame_mask"]))) & 0xFF
            y31 = (0x8F + ((tmr - 4) if tmr != 0 else 0) + v35) & 0xFF
            descs = _load_descriptors(renderer, rcfg["descriptor_ref"])
            if 0 <= index < len(descs):
                desc = descs[index]
                x1 = (int(rcfg["metasprite_world_x"]) - left) & 0xFFFF
                x_lo, x_hi = x1 & 0xFF, (x1 >> 8) & 0xFF
                if ((x_hi + 1) & 0xFF) < 3:
                    stopped = False
                    for sub in desc.get("subdescriptors", []):
                        x_step = int(sub["x_step"])
                        y_step = int(sub["y_step"])
                        x_off = int(sub["x_offset"])
                        y_off = int(sub["y_offset"])
                        off = x_off if x_step >= 0 else (x_step - x_off)
                        y_off_eff = y_off if y_step >= 0 else (y_step - y_off)
                        base_x = ((x_lo | (x_hi << 8)) + off) & 0xFFFF
                        y_cur = (y31 + y_off_eff) & 0xFF
                        cols = int(sub["columns"])
                        rows = int(sub["rows"])
                        tiles = sub.get("tiles_row_major", [])
                        attr = int(sub.get("attr", 0)) & 0xFF
                        for r in range(rows):
                            cx = base_x
                            for c in range(cols):
                                if (r * cols + c) < len(tiles):
                                    if ((cx >> 8) & 0xFF) == 0:
                                        if cursor != 0:
                                            emit(src_id, [y_cur, int(tiles[r * cols + c]) & 0xFF, attr, cx & 0xFF])
                                            cursor = (cursor + 4) & 0xFF
                                            if cursor == 0:
                                                stopped = True
                                    # high != 0: clipped, no cursor advance
                                if stopped:
                                    break
                                cx = (cx + x_step) & 0xFFFF
                            if stopped:
                                break
                            y_cur = (y_cur + y_step) & 0xFF
                        if stopped:
                            break
            x2 = (int(rcfg["chain_world_x"]) - left) & 0xFFFF
            if ((x2 >> 8) & 0xFF) == 0:
                y33 = (y31 + int(rcfg["chain_y_delta"])) & 0xFF
                while True:
                    if cursor != 0:
                        emit(src_id, [y33, int(rcfg["chain_tile"]) & 0xFF,
                                      int(rcfg["chain_attr"]) & 0xFF, x2 & 0xFF])
                        cursor = (cursor + 4) & 0xFF
                    y33 = (y33 + int(rcfg["chain_y_step"])) & 0xFF
                    if not (y33 >= int(rcfg["chain_y_min"])):
                        break
        elif kind_entry == "ambient_b8c5":
            src = first_src("ambient_b8c5_group")
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            if recs and int(oam_vars.get("ambient.room", -1)) == int(scene.get("room_id", -1)):
                ax = (int(oam_vars.get("ambient.x_lo", 0)) | (int(oam_vars.get("ambient.x_hi", 0)) << 8)) & 0xFFFF
                diff = (ax - left) & 0xFFFF
                lo, hi = diff & 0xFF, (diff >> 8) & 0xFF
                # $D7DD / $D85A guard: only cursor/visibility determines emission
                if d7dd_ok() and (hi == 0 or (hi == 0xFF and lo >= 0xF8)):
                    for rec in recs:
                        emit(src["id"], rec)
                    advance_n(len(recs))
        elif kind_entry == "t13_slot_scan":
            # Display-slot order: compact record scan order (ascending record index);
            # the per-frame scan visits slots forward on even $48 and backward on odd.
            slots = []
            picked: set[int] = set()
            if events is not None and current_tick is not None:
                for ev in tick_evs:
                    if (ev.get("tick") == current_tick and ev.get("type") == "emit"
                            and ev.get("event") == "object.picked_up"):
                        picked.add(int(ev.get("values", {}).get("record_index", -1)))
            for obj in scene.get("world_objects", []):
                inter = obj.get("interaction", {})
                if inter.get("kind") != "collectible":
                    continue
                av = inter.get("active_var")
                visible = bool(int(oam_vars.get(av, 0)) != 0) if av else True
                if not visible and int(obj.get("record_index", -1)) in picked:
                    visible = True
                if visible:
                    slots.append(obj)
            slots.sort(key=lambda o: int(o.get("record_index", 0)))
            if parity != 0:
                slots.reverse()
            src_by_obj = {s.get("object_id"): s for s in by_kind.get("world_object_quad", [])}
            for obj in slots:
                src = src_by_obj.get(obj["id"])
                if src is None:
                    continue
                recs = raw_sources.get(src["id"], [])
                if not recs:
                    continue
                if not d7dd_ok():
                    continue
                for rec in recs:
                    emit(src["id"], rec)
                advance_n(len(recs))
        elif kind_entry == "vertical_lift_object":
            src = first_src("vertical_lift_group")
            if src is None:
                continue
            recs = raw_sources.get(src["id"], [])
            for rec in recs:
                if cursor == 0:
                    break
                emit(src["id"], rec)
                advance_sprite()
        elif kind_entry in ("oam_priority_pass", "oam_priority_pass_alt"):
            room_cfg = pres.room_config(int(oam_vars.get("scene.room_id", 0)))
            pp = room_cfg.get("priority_pass")
            if pp:
                threshold = int(pp["threshold"]) & 0xFF
                alt = pp["kind"] == "oam_priority_pass_alt"
                table = pres.priority_table(room_cfg, oam_vars, events=events, current_tick=current_tick)
                fine = int(oam_vars.get("scroll.fine", 0)) & 0x1F
                for _sid, rec in records:
                    y, tile, attr, x = rec
                    if attr & 0x10:
                        continue
                    total = x + fine
                    carry = 1 if total >= 0x100 else 0
                    a = (total & 0xFF) & 0xE0
                    a = a | ((y & 0xFF) >> 3)
                    a = ((carry << 7) | (a >> 1)) & 0xFF
                    a = (a >> 1) & 0xFF
                    val = table[a] if a < len(table) else 0
                    cond = (val >= threshold) if alt else (val < threshold)
                    if cond:
                        rec[2] = attr | 0x20
        # other stream entries (region effects / ambient bank14 / decor) are
        # handled by their dedicated presentation reconstruction or classified
        # as documented presentation differences.

        elif kind_entry == "bridge_animation":
            cfg = _v16_room_scripts_cfg(renderer).get("bridge_animation") or {}
            if not cfg.get("draw_enabled", True):
                continue
            st = int(oam_vars.get(cfg.get("state_var", "mine.bridge_state"), 0)) & 0xFF
            if st == 0:
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            half = (st >> 1) & 0xFF
            tile = int(cfg.get("tile", 141)) & 0xFF
            attr = int(cfg.get("attr", 2)) & 0xFF

            def _bridge_sprite(xword: int, yy: int) -> None:
                nonlocal cursor
                if ((xword >> 8) & 0xFF) != 0 or cursor == 0:
                    return
                emit(src["id"], [yy & 0xFF, tile, attr, xword & 0xFF])
                advance_sprite()

            p26 = (int(cfg.get("world_x_base", 848)) - left) & 0xFFFF
            p24 = (p26 - half) & 0xFFFF
            _bridge_sprite(p24, (half + 0x78) & 0xFF)
            p24 = (p24 - half) & 0xFFFF
            p24 = (p24 + 8) & 0xFFFF
            _bridge_sprite(p24, (st + 0x78) & 0xFF)
            p26 = (p26 + 0x20) & 0xFFFF
            p24 = (p26 + half) & 0xFFFF
            _bridge_sprite(p24, (half + 0x78) & 0xFF)
            p24 = (p24 + half) & 0xFFFF
            p24 = (p24 - 8) & 0xFFFF
            _bridge_sprite(p24, (st + 0x78) & 0xFF)
        elif kind_entry == "control_machine_draw":
            cfg = _v16_room_scripts_cfg(renderer).get("control_machine_draw") or {}
            if not cfg:
                continue
            if int(oam_vars.get(cfg["flag_var"], 0)) == 0:
                continue
            wxv = int(oam_vars.get("player.world_x", 0)) & 0xFFFF
            if not (2 <= ((wxv >> 8) & 0xFF) < 5):
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            attrs = renderer.res.table_values(cfg["attr_table"])
            frame = int(oam_vars.get(frame_var, 0)) & 0xFF
            attr = int(attrs[(frame >> 3) & 3]) & 0xFF
            phase = (frame >> 4) & 3
            for col in range(int(cfg.get("columns", 4))):
                sx = (int(cfg["world_x"]) + 8 * col - left) & 0xFFFF
                if ((sx >> 8) & 0xFF) != 0:
                    continue
                lo = sx & 0xFF
                if cursor != 0:
                    emit(src["id"], [int(cfg["y"]) & 0xFF, int(cfg["tile_main"]) & 0xFF, attr, lo])
                    advance_sprite()
                if phase == col and cursor != 0:
                    emit(src["id"], [int(cfg["y_overlay"]) & 0xFF, int(cfg["tile_overlay"]) & 0xFF, 1, lo])
                    advance_sprite()

        elif kind_entry == "mine_cart_trigger":
            cfg = _v16_room_scripts_cfg(renderer).get("mine_cart_trigger") or {}
            if not cfg:
                continue
            anim = int(oam_vars.get(cfg.get("player_anim_state_var", "player.anim_state"), 0)) & 0xFF
            if anim == 0x1D:
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            sx = (int(cfg.get("metasprite_world_x", 104)) - left) & 0xFFFF
            descs = _load_descriptors(renderer, cfg["metasprite_descriptor_table"])
            idx = int(cfg.get("metasprite_descriptor_index", 54))
            if not (0 <= idx < len(descs)):
                continue
            desc = descs[idx]
            x_lo, x_hi = sx & 0xFF, (sx >> 8) & 0xFF
            if ((x_hi + 1) & 0xFF) >= 3:
                continue
            y0 = int(cfg.get("metasprite_y", 50)) & 0xFF
            stopped = False
            for sub in desc.get("subdescriptors", []):
                x_step = int(sub["x_step"]); y_step = int(sub["y_step"])
                x_off = int(sub["x_offset"]); y_off = int(sub["y_offset"])
                off = x_off if x_step >= 0 else (x_step - x_off)
                yoff = y_off if y_step >= 0 else (y_step - y_off)
                base_x = ((x_lo | (x_hi << 8)) + off) & 0xFFFF
                y_cur = (y0 + yoff) & 0xFF
                cols = int(sub["columns"]); rows = int(sub["rows"])
                tiles = sub.get("tiles_row_major", [])
                sattr = int(sub.get("attr", 0)) & 0xFF
                for r in range(rows):
                    cx = base_x
                    for c in range(cols):
                        if (r * cols + c) < len(tiles):
                            if ((cx >> 8) & 0xFF) == 0:
                                if cursor != 0:
                                    emit(src["id"], [y_cur, int(tiles[r * cols + c]) & 0xFF, sattr, cx & 0xFF])
                                    advance_sprite()
                                    if cursor == 0:
                                        stopped = True
                            else:
                                pass
                        if stopped:
                            break
                        cx = (cx + x_step) & 0xFFFF
                    if stopped:
                        break
                    y_cur = (y_cur + y_step) & 0xFF
                if stopped:
                    break
        elif kind_entry == "dynamite_blast_sequence":
            cfg = _v16_room_scripts_cfg(renderer).get("dynamite_blast_sequence") or {}
            if not cfg:
                continue
            st = int(oam_vars.get(cfg["state_var"], 0)) & 0xFF
            src = first_src("script_stream_draw")
            if src is None:
                continue
            if st == 1:
                sx = (int(cfg.get("held_world_x", 1500)) - left) & 0xFFFF
                recs = d7dd_quad(sx & 0xFF, (sx >> 8) & 0xFF, int(cfg.get("held_y", 47)) & 0xFF,
                                 int(cfg.get("held_tile", 141)) & 0xFF, int(cfg.get("held_attr", 1)) & 0xFF)
                if recs and d7dd_ok():
                    for rec in recs:
                        emit(src["id"], rec)
                    advance_n(len(recs))
            elif st != 0:
                sx = (int(cfg.get("metasprite_world_x", 1514)) - left) & 0xFFFF
                x_lo, x_hi = sx & 0xFF, (sx >> 8) & 0xFF
                if ((x_hi + 1) & 0xFF) < 3:
                    descs = _load_descriptors(renderer, cfg["metasprite_descriptor_table"])
                    idx = int(cfg.get("metasprite_descriptor_index", 106))
                    if 0 <= idx < len(descs):
                        desc = descs[idx]
                        y0 = int(cfg.get("metasprite_y", 48)) & 0xFF
                        stopped = False
                        for sub in desc.get("subdescriptors", []):
                            x_step = int(sub["x_step"]); y_step = int(sub["y_step"])
                            x_off = int(sub["x_offset"]); y_off = int(sub["y_offset"])
                            off = x_off if x_step >= 0 else (x_step - x_off)
                            yoff = y_off if y_step >= 0 else (y_step - y_off)
                            base_x = ((x_lo | (x_hi << 8)) + off) & 0xFFFF
                            y_cur = (y0 + yoff) & 0xFF
                            cols = int(sub["columns"]); rows = int(sub["rows"])
                            tiles = sub.get("tiles_row_major", [])
                            sattr = int(sub.get("attr", 0)) & 0xFF
                            for r in range(rows):
                                cx = base_x
                                for c in range(cols):
                                    if (r * cols + c) < len(tiles):
                                        if ((cx >> 8) & 0xFF) == 0 and cursor != 0:
                                            emit(src["id"], [y_cur, int(tiles[r * cols + c]) & 0xFF, sattr, cx & 0xFF])
                                            advance_sprite()
                                            if cursor == 0:
                                                stopped = True
                                    if stopped:
                                        break
                                    cx = (cx + x_step) & 0xFFFF
                                if stopped:
                                    break
                                y_cur = (y_cur + y_step) & 0xFF
                            if stopped:
                                break
        elif kind_entry == "bank8_scratch_particles":
            cfg = _v16_room_scripts_cfg(renderer).get("b9fa_scratch_particles") or {}
            if not cfg:
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            decor = int(oam_vars.get(cfg.get("decor_state_var", "script.decor_state_b1"), 0)) & 0xFF
            a3 = int(oam_vars.get(cfg.get("player_screen_y_var", "player.screen_y"), 0)) & 0xFF
            tmp = (a3 + 0xE4) & 0xFF
            gate_val = (tmp + 0x0A) & 0xFF
            if gate_val < decor:
                continue
            scratch = list(cfg["scratch_vars"])
            for slot in range(8):
                base = slot * 3
                if base + 2 >= len(scratch):
                    break
                y = int(oam_vars.get(scratch[base + 1], 0)) & 0xFF
                if y == 0:
                    continue
                x = int(oam_vars.get(scratch[base + 0], 0)) & 0xFF
                if cursor == 0:
                    continue
                emit(src["id"], [y, (0x82 + (slot & 1)) & 0xFF, 0, x])
                advance_sprite()
        elif kind_entry == "bonus_entity_group_room11":
            cfg = _v16_room_scripts_cfg(renderer).get("b252_bonus_group") or {}
            if not cfg:
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            px = int(oam_vars.get(cfg["player_world_x_var"], 0)) & 0xFFFF
            if (px >> 8) >= 3:
                continue
            scratch = list(cfg["scratch_vars"])
            rng_a = int(oam_vars.get("rng.a", 0)) & 0xFF
            draw_rng = _draw_rng_event(tick_evs, current_tick, cfg.get("draw_event"))
            for i in range(6):
                base = i * 4
                if base + 3 >= len(scratch):
                    break
                y = int(oam_vars.get(scratch[base + 2], 0)) & 0xFF
                if y == 0xC8:
                    continue
                x_lo = int(oam_vars.get(scratch[base + 0], 0)) & 0xFF
                x_hi = int(oam_vars.get(scratch[base + 1], 0)) & 0xFF
                sx = ((x_hi << 8) | x_lo) - left
                sx &= 0xFFFF
                if (sx >> 8) != 0:
                    continue
                speed = int(oam_vars.get(scratch[base + 3], 0)) & 0xFF
                tile = (0xB8 + (((speed + 5) & 0xFF) >> 2)) & 0xFF
                rng_used = rng_a
                if draw_rng is not None and i < len(draw_rng) and draw_rng[i] >= 0:
                    rng_used = draw_rng[i] & 0xFF
                attr = ((rng_used & 0xC0) | 0x01) & 0xFF
                if cursor == 0:
                    continue
                emit(src["id"], [y, tile, attr, sx & 0xFF])
                b252_recs.append(records[-1][1])
                advance_sprite()
        elif kind_entry == "bonus_entity_group_room2f":
            cfg = _v16_room_scripts_cfg(renderer).get("b129_bonus_group") or {}
            if not cfg:
                continue
            src = first_src("script_stream_draw")
            if src is None:
                continue
            px = int(oam_vars.get(cfg["player_world_x_var"], 0)) & 0xFFFF
            if (px >> 8) >= 5:
                continue
            scratch = list(cfg["scratch_vars"])
            rng_a = int(oam_vars.get("rng.a", 0)) & 0xFF
            draw_rng = _draw_rng_event(tick_evs, current_tick, cfg.get("draw_event"))
            for i in range(6):
                base = i * 4
                if base + 3 >= len(scratch):
                    break
                y = int(oam_vars.get(scratch[base + 2], 0)) & 0xFF
                if y == 0:
                    continue
                x_lo = int(oam_vars.get(scratch[base + 0], 0)) & 0xFF
                x_hi = int(oam_vars.get(scratch[base + 1], 0)) & 0xFF
                # Bank-0 $B199-$B19C: inactive slot sentinel x_hi == 0 skips the
                # displacement/update and draw entirely.
                if x_hi == 0:
                    continue
                sx = (((x_hi << 8) | x_lo) - left) & 0xFFFF
                if (sx >> 8) != 0:
                    continue
                speed = int(oam_vars.get(scratch[base + 3], 0)) & 0xFF
                rng_used = rng_a
                if draw_rng is not None and i < len(draw_rng) and draw_rng[i] >= 0:
                    rng_used = draw_rng[i] & 0xFF
                attr = ((rng_used & 0xC0) | 0x01) & 0xFF
                if (speed & 0x80) and y >= 0x50:
                    attr |= 0x20
                tile = (0xBA + (i & 1)) & 0xFF
                if cursor == 0:
                    continue
                emit(src["id"], [y, tile, attr, sx & 0xFF])
                advance_sprite()
        elif kind_entry == "ambient_bank14_effect_befc":
            src = first_src("script_stream_draw")
            if src is None:
                continue
            cursor_start = cursor
            if cursor_start == 0:
                continue
            n_steps = ((0x100 - cursor_start) // 4) & 0xFF
            rng_vars = ["rng.a", "rng.b", "rng.c"]
            ra = int(oam_vars.get("rng.a", 0)) & 0xFF
            rb = int(oam_vars.get("rng.b", 0)) & 0xFF
            rc = int(oam_vars.get("rng.c", 0)) & 0xFF
            states = _rng_backward_chain((ra, rb, rc), n_steps)
            if states is not None:
                ambient_pre_a = states[0][0]
                frame = int(oam_vars.get(frame_var, 0)) & 0xFF
                off = ((frame & 0x1C) << 2) & 0xFF
                for k in range(1, n_steps + 1):
                    sa, sb, sc = states[k]
                    out = sb ^ sc
                    carry_in = 0 if (sa & 0x80) else 1
                    ysum = ((out & 0xDF) + off + carry_in) & 0xFF
                    if ysum >= 0xC8:
                        ysum &= 0x7F
                    tile = (0x80 + (sb & 1)) & 0xFF
                    records.append((src["id"], [ysum, tile, 0, sb & 0xFF]))

    if ambient_pre_a is not None and b252_recs:
        fixed_attr = ((ambient_pre_a & 0xC0) | 0x01) & 0xFF
        for rr in b252_recs:
            rr[2] = fixed_attr

    # -- 6. celebration popup odd-frame post-script position -----------------
    if parity != 0:
        draw_popup()

    return records
