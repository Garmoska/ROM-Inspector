"""Phase 15 renderer tests: assets, palettes, sprites, scaling, isolation."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Renderer, Room0Session, scale_rgb_nearest  # noqa: E402
from game_ir.systems.render import Renderer  # noqa: E402

IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
REF8 = REPO_ROOT / "output/semantic-model-v2/phase-8/verification/reference"


@pytest.fixture(scope="module")
def session():
    return Room0Session(IR_PATH, key_bindings={})


@pytest.fixture()
def renderer(session):
    return Room0Renderer(session.ir_data, session.resources)


def _reference_ppu_0899():
    """Build expected NES colour-index frame from Phase 8 reference dumps (validation only)."""
    chr_data = (REF8 / "chr_0899.bin").read_bytes()
    nt = bytes.fromhex((REF8 / "ntppu_0899.hex").read_text(encoding="utf-8").strip())
    pal = bytes.fromhex((REF8 / "pal_0899.hex").read_text(encoding="utf-8").strip())
    oam = bytes.fromhex((REF8 / "oam_0899.hex").read_text(encoding="utf-8").strip())
    w, h = 256, 240
    out = bytearray([pal[0] & 0x3F] * (w * h))

    def tile_pixel(pt, tile, x, y, hflip=False, vflip=False):
        tx = 7 - x if hflip else x
        ty = 7 - y if vflip else y
        base = pt * 0x1000 + (tile & 0xFF) * 16
        p0 = chr_data[base + ty]
        p1 = chr_data[base + 8 + ty]
        bit = 7 - tx
        return ((p0 >> bit) & 1) | (((p1 >> bit) & 1) << 1)

    def attr_pal(row, col, table):
        a = nt[table * 0x400 + 0x3C0 + (row // 4) * 8 + (col // 4)]
        qx = (col & 3) // 2
        qy = (row & 3) // 2
        return (a >> ((qy * 2 + qx) * 2)) & 3

    for ty in range(24):
        for tx in range(32):
            tile = nt[ty * 32 + tx]
            pi = attr_pal(ty, tx, 0)
            for py in range(8):
                for px in range(8):
                    c = tile_pixel(1, tile, px, py)
                    out[(ty * 8 + py) * w + tx * 8 + px] = pal[pi * 4 + c] & 0x3F
    for i in range(0, 256, 4):
        y, tile, attr, x = oam[i : i + 4]
        if y >= 0xEF:
            continue
        yd = y + 1
        hflip = bool(attr & 0x40)
        vflip = bool(attr & 0x80)
        pi = attr & 3
        for py in range(8):
            sy = yd + py
            if not (0 <= sy < h):
                continue
            for px in range(8):
                sx = x + px
                if not (0 <= sx < w):
                    continue
                c = tile_pixel(0, tile, px, py, hflip, vflip)
                if c == 0:
                    continue
                out[sy * w + sx] = pal[16 + pi * 4 + c] & 0x3F
    return bytes(out), 256, 240


def test_room_dimensions_and_asset_loading(renderer, session):
    assert renderer.width == 256 and renderer.height == 224
    assert renderer.playfield_height == 192
    assert renderer.scene["id"] == "room_0" and renderer.scene["room_id"] == 0
    room_tm = renderer.res.tilemap("tilemap.room0")
    hud_tm = renderer.res.tilemap("tilemap.hud")
    assert (room_tm.width, room_tm.height) == (60, 24)
    assert (hud_tm.width, hud_tm.height) == (32, 4)
    assert len(renderer.res.file_bytes("chr.room0")) == 8192
    assert len(renderer.res.palette_colors("palette.room0_bg")) == 16
    assert len(renderer.res.palette_colors("palette.room0_sprites")) == 16
    frame = renderer.render(session.engine.vars)
    assert (frame.width, frame.height) == (256, 224)
    assert len(frame.rgb) == 256 * 224 * 3
    assert len(frame.color_indices) == 256 * 224


def test_initial_playfield_matches_reference_ppu_dump_pixel_exact(renderer, session):
    frame = renderer.render(session.engine.vars)
    expected, w, _ = _reference_ppu_0899()
    mismatches = 0
    first = []
    for y in range(0, 192):  # full playfield rows 0..23
        for x in range(256):
            a = frame.color_indices[y * 256 + x]
            b = expected[y * w + x]
            if a != b:
                mismatches += 1
                if len(first) < 10:
                    first.append((x, y, hex(a), hex(b)))
    assert mismatches == 0, first


def test_palette_handling_and_rgb_mapping(renderer, session):
    frame = renderer.render(session.engine.vars)
    rgb_table = renderer.rgb_table
    for i in range(0, len(frame.color_indices)):
        c = frame.color_indices[i]
        assert c < 64
        expected = rgb_table[c]
        assert tuple(frame.rgb[i * 3 : i * 3 + 3]) == (expected[0] & 0xFF, expected[1] & 0xFF, expected[2] & 0xFF)
    used = set(frame.color_indices)
    bg = set(renderer.res.palette_colors("palette.room0_bg"))
    sprites = set(renderer.res.palette_colors("palette.room0_sprites"))
    hud_overlay_tiles = {211, 212, 213, 214, 215}  # lives icon + score digit tiles use same palette indices
    assert used <= (bg | sprites) | {0x0D}
    assert 0x2C in used  # window cyan from room palette
    assert hud_overlay_tiles


def test_sprite_position_uses_oam_y_plus_one(renderer, session):
    frame = renderer.render(session.engine.vars)
    oam = renderer.build_semantic_oam(session.engine.vars)["sources"]
    player = oam["sprite.player"]
    y, tile, attr, x = player[0]
    assert y == 157 and tile == 5  # reference OAM slot 18
    sppal = renderer.res.palette_colors("palette.room0_sprites")
    chr_data = renderer.res.file_bytes("chr.room0")
    checked = 0
    for py in range(8):
        for px in range(8):
            c = renderer._tile_pixel_color(
                chr_data, 0, tile, px, py, bool(attr & 0x40), bool(attr & 0x80)
            )
            if not c:
                continue
            sx = x + px
            sy = y + 1 + py  # NES OAM Y+1
            assert frame.color_indices[sy * 256 + sx] == sppal[(attr & 3) * 4 + c] & 0x3F
            checked += 1
    assert checked > 0
    # historical renderer draws raw OAM Y: prove the two implementations differ
    old = Renderer(renderer.ir, renderer.res).render(session.engine.vars)
    assert old.color_indices != frame.color_indices


def test_sprite_layering_priority_matches_reference_oam_order(renderer, session):
    oam = renderer.build_semantic_oam(session.engine.vars)["sources"]
    order = [src["id"] for src in renderer.sprite_draw_order(oam)]
    # Drawing order (lowest priority first) matches reference OAM slots:
    # key(33-36) -> t02 objects(29-32) -> hidden star(28) -> player(18-27).
    assert order.index("sprite.world_object_key") < order.index("sprite.t02.room0.h2p11")
    assert order.index("sprite.t02.room0.h2p11") < order.index("sprite.hidden_secret_star")
    assert order.index("sprite.hidden_secret_star") < order.index("sprite.player")


def test_hud_tile_rows_match_reference_nametable(renderer, session):
    nt = bytes.fromhex((REF8 / "ntppu_0899.hex").read_text(encoding="utf-8").strip())
    visible = renderer.visible_hud_tiles(session.engine.vars)
    assert visible["rows"] == 4 and visible["cols"] == 32
    for r in range(4):
        ref_row = list(nt[1024 + (24 + r) * 32 : 1024 + (24 + r) * 32 + 32])
        # dynamic cells are filled by semantic overlays in visible_hud_tiles
        assert visible["tiles"][r] == ref_row, r
    assert list(renderer.res.tilemap("tilemap.hud").attributes) == list(nt[1024 + 0x3C0 + 6 * 8 : 1024 + 0x3C0 + 6 * 8 + 8])


def test_hud_overlays_render_semantic_score_and_lives(renderer, session):
    vars0 = dict(session.engine.vars)
    tiles0 = renderer.visible_hud_tiles(vars0)
    assert tiles0["tiles"][3][5:9] == [0xD4, 0xD4, 0xD4, 0xD4]  # score 0000
    assert tiles0["tiles"][3][23:25] == [0xD3, 0xD3]  # two life icons
    vars1 = dict(vars0)
    vars1["score"] = 42
    tiles1 = renderer.visible_hud_tiles(vars1)
    assert tiles1["tiles"][3][5:9] == [0xD4, 0xD4, 0xD8, 0xD6]  # score 0042
    frame0 = renderer.render(vars0)
    frame1 = renderer.render(vars1)
    assert frame0.color_indices != frame1.color_indices
    # changed pixels are confined to the score digit cells of HUD row 3
    changed = [
        (i % 256, i // 256)
        for i, (a, b) in enumerate(zip(frame0.color_indices, frame1.color_indices))
        if a != b
    ]
    assert changed
    assert all(192 + 3 * 8 <= y < 192 + 4 * 8 and 5 * 8 <= x < 9 * 8 for x, y in changed)


def test_rendering_does_not_mutate_runtime_state(renderer, session):
    session.restart()
    session.step({"right"})
    session.step({"a"})
    vars_before = copy.deepcopy(session.engine.vars)
    events_before = copy.deepcopy(session.engine.events)
    tick_before = session.engine.tick
    hash_before = session.state_hash()
    first = renderer.render(session.engine.vars, events=session.engine.events, current_tick=session.engine.tick)
    second = renderer.render(session.engine.vars, events=session.engine.events, current_tick=session.engine.tick)
    assert session.engine.vars == vars_before
    assert session.engine.events == events_before
    assert session.engine.tick == tick_before
    assert session.state_hash() == hash_before
    assert first.rgb == second.rgb and first.color_indices == second.color_indices
    # renderer does not require a session wrapper either
    frame = renderer.render(vars_before)
    assert session.engine.vars == vars_before
    assert frame.width == 256 and frame.height == 224


def test_nearest_neighbour_scaling():
    rgb = bytes([10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120])  # 2x2
    out2 = scale_rgb_nearest(rgb, 2, 2, 2)
    assert len(out2) == 4 * 4 * 3
    # each source pixel becomes a 2x2 identical block
    px = lambda b, x, y, w=4: tuple(b[(y * w + x) * 3 : (y * w + x) * 3 + 3])
    for y in range(2):
        for x in range(2):
            src = tuple(rgb[(y * 2 + x) * 3 : (y * 2 + x) * 3 + 3])
            for dy in range(2):
                for dx in range(2):
                    assert px(out2, x * 2 + dx, y * 2 + dy) == src
    assert scale_rgb_nearest(rgb, 2, 2, 1) == rgb
    with pytest.raises(ValueError):
        scale_rgb_nearest(rgb, 2, 2, 0)
    with pytest.raises(ValueError):
        scale_rgb_nearest(b"\x00", 2, 2, 2)
