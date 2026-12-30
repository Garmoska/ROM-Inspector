"""Phase 44-47 dynamic mini-game presentation model (Game IR v0.21.0).

Deterministic presentation state derived from Game IR ROM resources and
engine-authoritative variables/events.  It never mutates simulation state.

Implemented ROM pipelines:
  * fixed $D3BD palette fill / PPU disable
  * fixed $D98B-$DA58 stream interpreter (literal bytes, $80-$EF PPU address,
    $FD repeat, $FE increment toggle, $FC/$FB loop blocks, $FF call, tail-jump
    $F0-$F7/$F9, $FA +$20, $F8 +$8)
  * fixed $DE1C/$DEBF CHR block deployment (pre-decoded payloads in
    table.mg_chr_blocks, destinations from $DD59 metadata)
  * F004 row CHR transfers (A70E/A6E5 source rows from bank 10 $AAA4/$AEC4/
    $A8E4 into CHR $0A10 and $0200)
  * palette/nametable/OAM materialisation from engine state
"""
from __future__ import annotations

from typing import Any


class PPUReplay:
    """Minimal PPU memory model used for ROM-derived static snapshots."""

    def __init__(self) -> None:
        self.chr = bytearray(8192)
        self.nt = bytearray(2048)      # vertical mirroring physical 2KB
        self.palette = bytearray(32)
        self.addr = 0
        self.inc = 1
        self.ctrl = 0
        self.hi = 0
        self.lo = 0
        self._toggle = 0
        self.chr_written = bytearray(8192)
        self.nt_written = bytearray(2048)
        self.pal_written = bytearray(32)
        self.columns: list[dict[str, int]] = []
        self.streams: list[dict[str, Any]] = []

    def write2006(self, v: int) -> None:
        if not self._toggle:
            self.hi = v & 0xFF
            self._toggle = 1
        else:
            self.addr = ((self.hi & 0x3F) << 8) | (v & 0xFF)
            self._toggle = 0

    def set_addr(self, hi: int, lo: int) -> None:
        self.hi = hi & 0x3F
        self.lo = lo & 0xFF
        self.write2006(self.hi)
        self.write2006(self.lo)

    def add_addr(self, delta: int) -> None:
        a = (((self.hi << 8) | self.lo) + delta) & 0x3FFF
        self.set_addr(a >> 8, a & 0xFF)

    def write2007(self, v: int) -> None:
        v &= 0xFF
        a = self.addr & 0x3FFF
        if a < 0x2000:
            self.chr[a] = v
            self.chr_written[a] = 1
        elif a < 0x3F00:
            off = (a - 0x2000) & 0x7FF
            self.nt[off] = v
            self.nt_written[off] = 1
        else:
            p = a & 0x1F
            if p >= 0x10 and (p & 3) == 0:
                p -= 0x10
            self.palette[p] = v
            self.pal_written[p] = 1
        self.addr = (self.addr + self.inc) & 0x3FFF


def _read_stream_byte(read, ptr: int, idx: int) -> int:
    return read((ptr + idx) & 0xFFFF)


def d98b(ppu: PPUReplay, read, ptr: int, depth: int = 0, log: list | None = None) -> None:
    """Literal fixed $D98B-$DA58 stream writer over the provided reader."""
    if depth > 16:
        return

    def exec_one(p: int, i: int) -> int:
        tok = _read_stream_byte(read, p, i)
        i += 1
        if tok == 0:
            return i
        if tok < 0x80:
            ppu.write2007(tok)
            return i
        if tok < 0xF0:
            hi = tok & 0x7F
            lo = _read_stream_byte(read, p, i)
            ppu.set_addr(hi, lo)
            return i + 1
        if tok == 0xFE:
            ppu.ctrl ^= 0x04
            ppu.inc = 32 if (ppu.ctrl & 0x04) else 1
            return i
        if tok == 0xFD:
            # $D9DA-$D9E7: copy `cnt` literal stream bytes to $2007
            cnt = _read_stream_byte(read, p, i)
            i += 1
            for k in range(cnt):
                ppu.write2007(_read_stream_byte(read, p, i + k))
            return i + cnt
        if tok == 0xFC:
            cnt = _read_stream_byte(read, p, i)
            i += 1
            start = i
            end = start
            for _ in range(cnt):
                j = start
                while True:
                    t2 = _read_stream_byte(read, p, j)
                    if t2 == 0xFB:
                        j += 1
                        break
                    j = _run_one(ppu, read, p, j, depth + 1)
                end = j
            return end
        if tok == 0xFB:
            return i
        if tok == 0xFF:
            lo = _read_stream_byte(read, p, i)
            hi = _read_stream_byte(read, p, i + 1)
            d98b(ppu, read, (hi << 8) | lo, depth + 1, log)
            return i + 2
        if tok == 0xFA:
            ppu.add_addr(0x20)
            return i
        if tok == 0xF8:
            ppu.add_addr(8)
            return i
        # $F0-$F7/$F9: tail jump to a new stream pointer
        lo = _read_stream_byte(read, p, i)
        hi = _read_stream_byte(read, p, i + 1)
        d98b(ppu, read, (hi << 8) | lo, depth + 1, log)
        return i + 2

    def _run_one(ppu2: PPUReplay, read2, p: int, i: int, d: int) -> int:
        # Execute one token (recursive helper with shared state)
        tok = _read_stream_byte(read2, p, i)
        i += 1
        if tok == 0:
            return i
        if tok < 0x80:
            ppu2.write2007(tok)
            return i
        if tok < 0xF0:
            hi = tok & 0x7F
            lo = _read_stream_byte(read2, p, i)
            ppu2.set_addr(hi, lo)
            return i + 1
        if tok == 0xFE:
            ppu2.ctrl ^= 0x04
            ppu2.inc = 32 if (ppu2.ctrl & 0x04) else 1
            return i
        if tok == 0xFD:
            cnt = _read_stream_byte(read2, p, i)
            i += 1
            for k in range(cnt):
                ppu2.write2007(_read_stream_byte(read2, p, i + k))
            return i + cnt
        if tok == 0xFC:
            cnt = _read_stream_byte(read2, p, i)
            i += 1
            start = i
            for _ in range(cnt):
                j = start
                while True:
                    t2 = _read_stream_byte(read2, p, j)
                    if t2 == 0xFB:
                        j += 1
                        break
                    j = _run_one(ppu2, read2, p, j, d + 1)
            return j
        if tok == 0xFB:
            return i
        if tok == 0xFF:
            lo = _read_stream_byte(read2, p, i)
            hi = _read_stream_byte(read2, p, i + 1)
            d98b(ppu2, read2, (hi << 8) | lo, d + 1, log)
            return i + 2
        if tok == 0xFA:
            ppu2.add_addr(0x20)
            return i
        if tok == 0xF8:
            ppu2.add_addr(8)
            return i
        lo = _read_stream_byte(read2, p, i)
        hi = _read_stream_byte(read2, p, i + 1)
        d98b(ppu2, read2, (hi << 8) | lo, d + 1, log)
        return i + 2

    idx = 0
    while idx < 0x4000:
        tok = _read_stream_byte(read, ptr, idx)
        if tok == 0:
            return
        idx = exec_one(ptr, idx)


class MinigamePresentationModel:
    """Deterministic ROM-derived presentation state for mini-games and F004."""

    def __init__(self, ir_data: dict[str, Any], resources: Any):
        self.ir = ir_data
        self.res = resources
        self.ext = (ir_data.get("extensions", {}) or {}).get("phase44_47") or {}
        self.pres = self.ext.get("presentation") if isinstance(self.ext, dict) else {}
        self._ppu_cache: dict[tuple[int, str], PPUReplay] = {}
        self._tables: dict[str, list[int]] = {}
        self._chr_meta = {int(b["id"]): b for b in (self.pres.get("chr_blocks") or [])}
        self._recipes = self.pres.get("bank_recipes") or {}
        self._v22 = str(ir_data.get("ir_version", "")).startswith("0.22.")
        self._fa45_records: dict[int, dict[str, Any]] = {}
        self._dynamic_presenter = None

    # -- resource table access -----------------------------------------
    def _table(self, tid: str) -> list[int]:
        if tid not in self._tables:
            try:
                self._tables[tid] = list(self.res.table_values(tid))
            except Exception:
                self._tables[tid] = []
        return self._tables[tid]

    def _fixed_read(self):
        data = self._table("table.fixed_bank_romdata")
        tab = self._table("table.mg_chr_blocks")  # placeholder to keep errors visible

        def rd(addr: int) -> int:
            off = (addr - 0xC000) & 0xFFFF
            return data[off] if 0 <= off < len(data) else 0
        return rd

    def _bank_reader(self, bank: int):
        if bank == 15:
            data = self._table("table.fixed_bank_romdata")
            return lambda addr: data[(addr - 0xC000) & 0xFFFF] if 0 <= ((addr - 0xC000) & 0xFFFF) < len(data) else 0
        if bank == 13:
            low = self._table("table.mg_bank13_low_romdata")
            high = self._table("table.mg_bank13_romdata")
            low_base, high_base = 0x8000, 0x8D0F

            def rd13(addr: int) -> int:
                addr &= 0xFFFF
                if low_base <= addr < 0x8D0F:
                    i = addr - low_base
                    return low[i] if i < len(low) else 0
                if high_base <= addr < 0xC000:
                    i = addr - high_base
                    return high[i] if i < len(high) else 0
                return 0
            return rd13
        else:
            cfg = (self.ext.get("minigames", {}).get(str(bank)) or {}).get("collision_map") or {}
            tid = cfg.get("romdata_table")
            if tid is None:
                tid = f"table.mg_bank{bank}_romdata"
            data = self._table(tid)
            base_s = cfg.get("romdata_base")
            if base_s:
                base = int(str(base_s)[1:], 16)
            else:
                base = 0x8000
            return lambda addr: (data[(addr - base) & 0xFFFF]
                                 if 0 <= ((addr - base) & 0xFFFF) < len(data) else 0)

    def _apply_d3bd(self, ppu: PPUReplay) -> None:
        # $D3BD-$D3E4: render off, buffer clear, palette fill $0D at $3F00-$3F1F
        ppu.write2006(0x3F); ppu.write2006(0x00)
        for _ in range(0x20):
            ppu.write2007(0x0D)
        ppu.hi = 0; ppu.lo = 0

    def _apply_de1c(self, ppu: PPUReplay, gid: int) -> None:
        meta = self._chr_meta.get(gid)
        if not meta:
            return
        blocks = self._table("table.mg_chr_blocks")
        off = int(meta["offset"]); n = int(meta["length"]); dst = int(meta["dst"]) & 0x1FFF
        for i in range(n):
            if off + i < len(blocks):
                a = (dst + i) & 0x1FFF
                ppu.chr[a] = blocks[off + i] & 0xFF
                ppu.chr_written[a] = 1

    def _apply_f004_rows(self, ppu: PPUReplay, bank10_reader) -> dict[str, Any]:
        """A70E/A6E5 F004 CHR row transfers from bank 10 tables."""
        rows_a = [bank10_reader(0xAAA4 + i) for i in range(35 * 32)]
        rows_b = [bank10_reader(0xAEC4 + i) for i in range(19 * 32)]
        for i, b in enumerate(rows_a):
            a = (0x0A10 + i) & 0x1FFF
            ppu.chr[a] = b
            ppu.chr_written[a] = 1
        for i, b in enumerate(rows_b):
            a = (0x0200 + i) & 0x1FFF
            ppu.chr[a] = b
            ppu.chr_written[a] = 1
        if self._v22:
            # bank 7 $BCEB continuation rows: $84F0 -> CHR $04F0, $8510 -> CHR $0510
            try:
                b7 = self._table("table.mg_f004_bank7_rows")
            except Exception:
                b7 = []
            for i, b in enumerate(b7[:64]):
                base = 0x04F0 if i < 32 else 0x0510
                a = (base + (i & 31)) & 0x1FFF
                ppu.chr[a] = b & 0xFF
                ppu.chr_written[a] = 1
        oam_init = self._table("table.mg_f004_oam_init")
        return {"chr_rows_a": [0x0A10, 0x0A10 + len(rows_a) - 1],
                "chr_rows_common": [0x0200, 0x0200 + len(rows_b) - 1],
                "chr_rows_bank7": [0x04F0, 0x050F, 0x0510, 0x052F] if self._v22 else [],
                "oam_init_bytes": len(oam_init)}

    def replay_entry(self, bank: int, ppu: PPUReplay | None = None) -> PPUReplay:
        key = (bank, "entry")
        if ppu is None and key in self._ppu_cache:
            return self._ppu_cache[key]
        cache_result = ppu is None
        if ppu is None:
            ppu = PPUReplay()
        recipe = self._recipes.get(str(bank)) or []
        for op in recipe:
            if op == "D3BD":
                self._apply_d3bd(ppu)
            elif op.startswith("D98B_FIXED:"):
                ptr = int(op.split(":")[1], 16)
                d98b(ppu, self._bank_reader(15), ptr, log=ppu.streams)
            elif op.startswith("D98B_BANK:"):
                ptr = int(op.split(":")[1], 16)
                d98b(ppu, self._bank_reader(bank), ptr, log=ppu.streams)
            elif op.startswith("DE1C:"):
                self._apply_de1c(ppu, int(op.split(":")[1], 16))
            elif op.startswith("DF2C:"):
                ptr = int(op.split(":")[1], 16)
                d98b(ppu, self._bank_reader(bank), ptr, log=ppu.streams)
            elif op.startswith("FA45:"):
                if self._v22:
                    from .fa45 import decode_fa45
                    idx = int(op.split(":")[1], 16)
                    def _rb(bk: int, addr: int) -> int:
                        r = self._bank_reader(bk)
                        return r(addr)
                    rec = decode_fa45(self._bank_reader(15), _rb, idx)
                    dst = rec.destination_ppu
                    ppu.set_addr((dst >> 8) & 0xFF, dst & 0xFF)
                    for b in rec.decoded:
                        ppu.write2007(b)
                    meta = rec.as_metadata()
                    meta["bank"] = bank
                    meta["stream_length"] = rec.consumed_bytes
                    self._fa45_records[f"{bank}:{idx}"] = meta
                # v0.21 historical behavior: region left unwritten.
        if cache_result:
            self._ppu_cache[key] = ppu
        return ppu

    # -- F004 presentation state --------------------------------------
    def f004_active(self, vars: dict[str, int], events: list[dict[str, Any]] | None) -> bool:
        if not events:
            return False
        cache = getattr(self, "_f004_evt_cache", None)
        if cache is not None and cache[0] is events and len(events) >= cache[1]:
            started = cache[2]
            i = cache[1]
        else:
            started = False
            i = 0
        n = len(events)
        while i < n:
            ev = events[i]
            i += 1
            if not isinstance(ev, dict):
                continue
            name = ev.get("event") or ev.get("type")
            if name == "f004.start":
                started = True
            elif name == "f004.exit":
                started = False
        try:
            self._f004_evt_cache = (events, n, started)
        except Exception:
            pass
        return started

    def _combined_reader(self, bank: int):
        b = self._bank_reader(bank)
        f = self._bank_reader(15)
        return lambda addr: f(addr) if (addr & 0xFFFF) >= 0xC000 else b(addr)

    def _apply_da5a_record(self, ppu: PPUReplay, read, ptr: int) -> dict[str, Any]:
        """Apply one $DA5A/$DA92 VRAM queue record [hi, lo, count, data...]."""
        hi = read(ptr) & 0xFF
        lo = read(ptr + 1) & 0xFF
        cnt = read(ptr + 2) & 0x3F
        addr = (((hi << 8) | lo) & 0x3FFF)
        ppu.set_addr((addr >> 8) & 0x3F, addr & 0xFF)
        for i in range(cnt):
            ppu.write2007(read(ptr + 3 + i) & 0xFF)
        return {"ptr": ptr, "addr": addr, "count": cnt}

    def f004_state(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        bank10 = self._bank_reader(10)
        ppu = PPUReplay()
        self._apply_f004_rows(ppu, bank10)
        palette_writes = []
        # v0.22: replay ROM $DA5A palette records used by F004 setup:
        # $A6ED -> $A6E0 (PPU $3F12, 2 bytes), $A617/$A78D -> $B017 (PPU $3F19, 3 bytes)
        if self._v22:
            palette_writes.append(self._apply_da5a_record(ppu, bank10, 0xA6E0))
            palette_writes.append(self._apply_da5a_record(ppu, bank10, 0xB017))
        c60 = int(vars.get("mg.c60", 0)) & 0xFF
        c61 = int(vars.get("mg.c61", 0)) & 0xFF
        lives = int(vars.get("player.life_count", 0)) & 0xFF
        mode = "continue" if lives != 0 else "gameover"
        out = {
            "kind": "f004", "mode": mode, "c60": c60, "c61": c61,
            "anim_tick": int(vars.get("secret.anim_tick", 0)) & 0xFF,
            "star_value": int(vars.get("secret.popup_value", 0)) & 0xFF,
            "lives": lives, "chr_snapshot": bytes(ppu.chr),
            "chr_written": bytes(ppu.chr_written),
            "nt_snapshot": bytes(ppu.nt), "nt_written": bytes(ppu.nt_written),
            "palette": bytes(ppu.palette), "pal_written": bytes(ppu.pal_written),
            "palette_writes": palette_writes,
            "oam_init": self._table("table.mg_f004_oam_alt") if mode == "continue"
                        else self._table("table.mg_f004_oam_init"),
            "rom_rows": {"lives_rows": 35, "common_rows": 19, "gameover_rows": 14},
        }
        if self._v22 and mode == "continue":
            from .minigame_oam import compose_f004_oam
            oam = compose_f004_oam(vars, self._combined_reader(10))
            out["oam"] = bytes(oam.data)
            out["oam_cursor_start"] = 0x48
            out["oam_records"] = len(oam.writes)
            out["oam_writes"] = oam.writes
        return out

    # -- mini-game presentation state ---------------------------------
    def presentation_state(self, vars: dict[str, int], events: list[dict[str, Any]] | None = None,
                           current_tick: int | None = None) -> dict[str, Any]:
        if self.f004_active(vars, events):
            return self.f004_state(vars, events)
        bank = int(vars.get("mg.bank", 0)) & 0xFF
        ppu = self.replay_entry(bank)
        return {
            "kind": "minigame", "bank": bank,
            "phase": int(vars.get("mg.phase", 0)) & 0xFF,
            "ticks": int(vars.get("mg.ticks", 0)) & 0xFFFF,
            "screen_x": int(vars.get("player.screen_x", 0)) & 0xFF,
            "screen_y": int(vars.get("player.screen_y", 0)) & 0xFF,
            "anim_state": int(vars.get("player.anim_state", 0)) & 0xFF,
            "map_col": int(vars.get("scroll.map_col", 0)) & 0xFF,
            "ring_col": int(vars.get("scroll.ring_col", 0)) & 0xFF,
            "fine": int(vars.get("mg.c0f", 0)) & 0xFF,
            "chr_snapshot": bytes(ppu.chr),
            "chr_written": bytes(ppu.chr_written),
            "nt_snapshot": bytes(ppu.nt),
            "nt_written": bytes(ppu.nt_written),
            "palette": bytes(ppu.palette),
            "pal_written": bytes(ppu.pal_written),
            "chr_sha256": __import__("hashlib").sha256(bytes(ppu.chr)).hexdigest(),
            "nt_sha256": __import__("hashlib").sha256(bytes(ppu.nt)).hexdigest(),
            "palette_sha256": __import__("hashlib").sha256(bytes(ppu.palette)).hexdigest(),
            "fa45_records": {k: v for k, v in self._fa45_records.items() if k.startswith(f"{bank}:")},
        }

    def render(self, vars: dict[str, int], events: list[dict[str, Any]] | None,
               current_tick: int | None, rgb_table: Any, width: int = 256,
               height: int = 224, *, snapshot: dict[str, Any] | None = None,
               inherited: dict[str, Any] | None = None) -> "object":
        from ..systems.render import RenderedFrame
        if self._v22 and snapshot is not None:
            if self._dynamic_presenter is None:
                from .minigame_dynamic import DynamicMinigamePresenter
                self._dynamic_presenter = DynamicMinigamePresenter(self)
            if self.f004_active(vars, events):
                return self._dynamic_presenter.render_f004(
                    vars, events, current_tick, rgb_table, width, height)
            return self._dynamic_presenter.render(
                vars, events, current_tick, rgb_table, width, height,
                snapshot=snapshot, inherited=inherited)
        st = self.presentation_state(vars, events, current_tick)
        ppu = PPUReplay()
        ppu.chr[:] = st.get("chr_snapshot", b"")
        ppu.nt[:] = st.get("nt_snapshot", b"")
        ppu.palette[:] = st.get("palette", bytes([0x0D] * 32))
        idx = bytearray(width * height)
        rgb = bytearray(width * height * 3)
        # Nametable render from PPU snapshot ($2000, 32x30 tiles, vertical mirroring)
        for ty in range(30):
            for tx in range(32):
                nt_off = (ty * 32 + tx) & 0x7FF
                tile = ppu.nt[nt_off] if nt_off < len(ppu.nt) else 0
                attr_off = 0x3C0 + (ty // 4) * 8 + (tx // 4)
                attr = ppu.nt[attr_off & 0x7FF] if (attr_off & 0x7FF) < len(ppu.nt) else 0
                shift = ((ty & 2) << 1) | (tx & 2)
                pal_idx = (attr >> shift) & 3
                base = (0x1000 if (ppu.ctrl & 0x10) else 0) + tile * 16
                for py in range(8):
                    row = (ppu.chr[base + py] if base + py < len(ppu.chr) else 0) \
                        | ((ppu.chr[base + py + 8] << 8) if base + py + 8 < len(ppu.chr) else 0)
                    sy = ty * 8 + py
                    if sy >= height:
                        continue
                    for px in range(8):
                        c = (row >> (7 - px)) & 1
                        c |= ((row >> (15 - px)) & 1) << 1
                        if c == 0:
                            col = ppu.palette[0]
                        else:
                            p = pal_idx * 4 + c
                            col = ppu.palette[p & 0x1F]
                        sx = tx * 8 + px
                        if sx < width:
                            i = sy * width + sx
                            idx[i] = col & 0x3F
                            rr = rgb_table[col & 0x3F]
                            if isinstance(rr, (tuple, list)):
                                rgb[i * 3:i * 3 + 3] = bytes(int(x) & 0xFF for x in rr[:3])
                            elif isinstance(rr, int):
                                rgb[i * 3] = (rr >> 16) & 0xFF
                                rgb[i * 3 + 1] = (rr >> 8) & 0xFF
                                rgb[i * 3 + 2] = rr & 0xFF
        # Sprites from OAM snapshot (F004 continue path) for v0.22
        oam = st.get("oam") if isinstance(st, dict) else None
        if self._v22 and oam:
            spr_base = 0x1000 if (ppu.ctrl & 0x08) else 0x0000
            for slot in range(64):
                off = slot * 4
                if off + 3 >= len(oam):
                    break
                sy = oam[off]
                tile = oam[off + 1]
                attr = oam[off + 2]
                sx = oam[off + 3]
                if sy >= 0xEF or tile == 0:
                    continue
                pal = attr & 0x03
                hflip = bool(attr & 0x40)
                vflip = bool(attr & 0x80)
                base = spr_base + tile * 16
                for py in range(8):
                    src_y = (7 - py) if vflip else py
                    lo = ppu.chr[base + src_y] if base + src_y < len(ppu.chr) else 0
                    hi = ppu.chr[base + src_y + 8] if base + src_y + 8 < len(ppu.chr) else 0
                    y = (sy + 1 + py) & 0xFF
                    if y >= height:
                        continue
                    for px in range(8):
                        bit = (7 - px) if not hflip else px
                        c = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)
                        if c == 0:
                            continue
                        x = (sx + px) & 0xFF
                        if x >= width:
                            continue
                        col = ppu.palette[0x10 + pal * 4 + c] & 0x3F
                        i = y * width + x
                        idx[i] = col
                        rr = rgb_table[col & 0x3F]
                        if isinstance(rr, (tuple, list)):
                            rgb[i * 3:i * 3 + 3] = bytes(int(v) & 0xFF for v in rr[:3])
                        elif isinstance(rr, int):
                            rgb[i * 3] = (rr >> 16) & 0xFF
                            rgb[i * 3 + 1] = (rr >> 8) & 0xFF
                            rgb[i * 3 + 2] = rr & 0xFF
        return RenderedFrame(width, height, bytes(rgb), bytes(idx))
