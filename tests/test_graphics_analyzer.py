from __future__ import annotations

from pathlib import Path

from PIL import Image

from rom_inspector.graphics_analyzer import (
    DEFAULT_TILE_PALETTE,
    analyze_graphics,
    decode_tile,
    make_contact_sheet,
    render_nametable,
    render_tile,
    tile_inventory,
)
from rom_inspector.rom_parser import parse_rom, parse_rom_bytes

from conftest import make_ines_rom, make_nes2_rom


def test_decode_tile_bitplanes():
    # Row 0: low plane all 1s (0xFF), high plane low nibble 1s (0x0F)
    tile = bytearray(16)
    tile[0] = 0xFF
    tile[8] = 0x0F
    # Row 7: low=0x80, high=0x80 -> pixel 0 = 3, rest 0
    tile[7] = 0x80
    tile[15] = 0x80
    decoded = decode_tile(bytes(tile))
    assert len(decoded) == 8 and all(len(row) == 8 for row in decoded)
    assert decoded[0] == [1, 1, 1, 1, 3, 3, 3, 3]
    assert decoded[7] == [3, 0, 0, 0, 0, 0, 0, 0]
    assert all(px == 0 for px in decoded[1])


def test_decode_tile_rejects_short_data():
    try:
        decode_tile(b"\x00" * 15)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_render_tile_and_contact_sheet_dimensions():
    tile = bytes(range(16))
    image = render_tile(tile, scale=2)
    assert image.size == (16, 16)
    sheet = make_contact_sheet([tile] * 256, scale=2, columns=16)
    assert sheet.size == (256, 256)
    # first pixel of tile 0 uses index 0 -> black default palette
    assert sheet.getpixel((0, 0)) == DEFAULT_TILE_PALETTE[0]
    sheet_small = make_contact_sheet([tile] * 3, scale=1, columns=2)
    assert sheet_small.size == (16, 16)


def test_tile_inventory_counts():
    blank = bytes(16)
    tile_a = bytes([0xFF] + [0] * 7 + [0xFF] + [0] * 7)
    tile_b = bytes([0xAA] + [0] * 15)
    data = blank + tile_a + tile_a + tile_b + bytes(16)  # 5 tiles, 2 blank, 1 duplicate
    inv = tile_inventory(data)
    assert inv["tile_count"] == 5
    assert inv["unique_tiles"] == 3
    assert inv["blank_tiles"] == 2
    assert inv["duplicate_tiles"] == 2
    assert inv["top_repeated"][0]["count"] == 2


def test_analyze_graphics_chr_rom(nrom_ines_rom, tmp_path):
    rom = parse_rom(nrom_ines_rom)
    out = tmp_path / "run"
    out.mkdir()
    result = analyze_graphics(rom, out)
    assert result["static_chr_available"] is True
    assert result["chr_rom_size"] == 8192
    assert len(result["pattern_tables"]) == 2  # 8 KiB = two 4 KiB pattern tables
    pt = result["pattern_tables"][0]
    assert pt["tile_count"] == 256
    assert result["pattern_tables"][1]["tile_count"] == 256
    sheet = out / pt["contact_sheet"]
    assert sheet.is_file()
    with Image.open(sheet) as img:
        assert img.size == (256, 256)
    assert (out / "graphics" / "tile_inventory.json").is_file()


def test_analyze_graphics_chr_ram_without_runtime(tmp_path):
    data = make_nes2_rom(bytes(16384), b"", mapper=71, chr_ram_shift=7)
    rom = parse_rom_bytes(data)
    out = tmp_path / "run"
    out.mkdir()
    result = analyze_graphics(rom, out)
    assert result["static_chr_available"] is False
    assert result["chr_ram_expected"] == 8192
    assert result["pattern_tables"] == []
    assert result["runtime_capture"] is None
    assert any("CHR-RAM" in n for n in result["notes"])


def test_runtime_capture_rendering(tmp_path):
    data = make_nes2_rom(bytes(16384), b"", mapper=71, chr_ram_shift=7)
    rom = parse_rom_bytes(data)
    out = tmp_path / "run"
    (out / "traces").mkdir(parents=True)
    # Build a CHR image: PT0 tile 1 = solid color 1 (low plane 0xFF rows, high 0)
    chr_data = bytearray(8192)
    for row in range(8):
        chr_data[16 + row] = 0xFF  # tile 1 low plane
    # tile 2 = solid color 2
    for row in range(8):
        chr_data[32 + row + 8] = 0xFF
    (out / "traces" / "chr.bin").write_bytes(bytes(chr_data))
    nametable = bytearray(1024)
    for i in range(960):
        nametable[i] = 1 if (i % 2 == 0) else 2
    (out / "traces" / "nt.bin").write_bytes(bytes(nametable))
    palette = bytes([0x0F, 0x01, 0x11, 0x21, 0x0F, 0x06, 0x16, 0x26, 0x0F, 0x09, 0x19, 0x29, 0x0F, 0x0C, 0x1C, 0x2C,
                     0x0F, 0x01, 0x11, 0x21, 0x0F, 0x06, 0x16, 0x26, 0x0F, 0x09, 0x19, 0x29, 0x0F, 0x0C, 0x1C, 0x2C])
    (out / "traces" / "pal.bin").write_bytes(palette)
    runtime = {
        "capture_frame": 123,
        "captures": {
            "chr_ram_file": "traces/chr.bin",
            "nametable_file": "traces/nt.bin",
            "palette_file": "traces/pal.bin",
            "ppuctrl": 0x00,
        },
    }
    result = analyze_graphics(rom, out, runtime=runtime)
    rt = result["runtime_capture"]
    assert rt is not None
    assert rt["capture_frame"] == 123
    assert len(rt["pattern_tables"]) == 2
    assert rt["palette"] is not None
    assert rt["background_reconstruction"] is not None
    bg_path = out / rt["background_reconstruction"]["image"]
    assert bg_path.is_file()
    with Image.open(bg_path) as img:
        assert img.size == (256, 240)
        # background palette 0 colour 1 for tile 1 (RGB of NES 0x01) and colour 2 (0x11)
        from rom_inspector.graphics_analyzer import NES_PALETTE
        assert img.getpixel((0, 0)) == NES_PALETTE[0x01]
        assert img.getpixel((8, 0)) == NES_PALETTE[0x11]
    assert (out / rt["pattern_tables"][0]["contact_sheet"]).is_file()
    assert (out / "graphics" / "runtime_captured" / "palette_swatches.png").is_file()


def test_render_nametable_validation():
    try:
        render_nametable(bytes(16), bytes(1024), bytes(32))
        raise AssertionError("expected ValueError for short chr")
    except ValueError:
        pass
