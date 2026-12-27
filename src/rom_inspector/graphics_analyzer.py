"""Stage C - graphics analysis (CHR-ROM tile extraction and runtime capture rendering).

For CHR-ROM games the pattern tables are decoded directly from the ROM file.
For CHR-RAM games (0 bytes of CHR in the file) the graphics are uploaded by
code at runtime; the analyser reports that limitation and, when an emulator
runtime capture is available, renders the captured PPU memory instead.

Raw tile extraction never reconstructs complete sprites or maps by itself: it
produces pattern-table contact sheets and tile inventories only.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image  # type: ignore[import-not-found]

from .rom_parser import ParsedRom

#: Common 2C02 (NTSC NES) RGB palette approximation, 64 entries.
NES_PALETTE: list[tuple[int, int, int]] = [
    (84, 84, 84), (0, 30, 116), (8, 16, 144), (48, 0, 136),
    (68, 0, 100), (92, 0, 48), (84, 4, 0), (60, 24, 0),
    (32, 42, 0), (8, 58, 0), (0, 64, 0), (0, 60, 0),
    (0, 50, 60), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (152, 150, 152), (8, 76, 196), (48, 50, 236), (92, 30, 228),
    (136, 20, 176), (160, 20, 100), (152, 34, 32), (120, 60, 0),
    (84, 90, 0), (40, 114, 0), (8, 124, 0), (0, 118, 40),
    (0, 102, 120), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (76, 154, 236), (120, 124, 236), (176, 98, 236),
    (228, 84, 236), (236, 88, 180), (236, 106, 100), (212, 136, 32),
    (160, 170, 0), (116, 196, 0), (76, 208, 32), (56, 204, 108),
    (56, 180, 204), (60, 60, 60), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (168, 204, 236), (188, 188, 236), (212, 178, 236),
    (236, 174, 236), (236, 174, 212), (236, 180, 176), (228, 196, 144),
    (204, 210, 120), (180, 222, 120), (168, 226, 144), (152, 226, 180),
    (160, 214, 228), (160, 162, 160), (0, 0, 0), (0, 0, 0),
]

#: Grayscale preview palette applied to 2-bit CHR pattern data (indices 0-3).
DEFAULT_TILE_PALETTE: list[tuple[int, int, int]] = [
    NES_PALETTE[0x0F],  # 0: black
    NES_PALETTE[0x00],  # 1: mid gray
    NES_PALETTE[0x10],  # 2: light gray
    NES_PALETTE[0x30],  # 3: white
]

TILE_BYTES = 16
TILES_PER_PATTERN_TABLE = 256
PATTERN_TABLE_BYTES = TILE_BYTES * TILES_PER_PATTERN_TABLE


def decode_tile(tile: bytes) -> list[list[int]]:
    """Decode one NES 2bpp 8x8 tile into an 8x8 grid of palette indices (0-3)."""

    if len(tile) < TILE_BYTES:
        raise ValueError(f"A CHR tile needs {TILE_BYTES} bytes, got {len(tile)}.")
    rows: list[list[int]] = []
    for y in range(8):
        low_plane = tile[y]
        high_plane = tile[y + 8]
        row: list[int] = []
        for x in range(8):
            bit = 7 - x
            value = ((low_plane >> bit) & 1) | (((high_plane >> bit) & 1) << 1)
            row.append(value)
        rows.append(row)
    return rows


def tile_pattern(decoded: list[list[int]]) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple(row) for row in decoded)


def render_tile(
    tile: bytes,
    palette: list[tuple[int, int, int]] | None = None,
    scale: int = 1,
) -> Image.Image:
    """Render one tile as an RGB image."""

    colors = palette or DEFAULT_TILE_PALETTE
    decoded = decode_tile(tile)
    image = Image.new("RGB", (8, 8))
    pixels = image.load()
    for y, row in enumerate(decoded):
        for x, index in enumerate(row):
            pixels[x, y] = colors[index & 0x03]
    if scale > 1:
        image = image.resize((8 * scale, 8 * scale), Image.Resampling.NEAREST)
    return image


def make_contact_sheet(
    tiles: list[bytes],
    palette: list[tuple[int, int, int]] | None = None,
    scale: int = 2,
    columns: int = 16,
) -> Image.Image:
    """Assemble tiles row-major into a contact sheet (tile index = row*columns + col)."""

    if not tiles:
        raise ValueError("Cannot build a contact sheet without tiles.")
    rows = math.ceil(len(tiles) / columns)
    cell = 8 * scale
    sheet = Image.new("RGB", (columns * cell, rows * cell), (0, 0, 0))
    for index, tile in enumerate(tiles):
        tile_image = render_tile(tile, palette, scale)
        x = (index % columns) * cell
        y = (index // columns) * cell
        sheet.paste(tile_image, (x, y))
    return sheet


def tile_inventory(pattern_table: bytes) -> dict[str, Any]:
    """Return statistics and a tile inventory for a 4 KB pattern table."""

    if len(pattern_table) % TILE_BYTES != 0:
        raise ValueError("Pattern table size must be a multiple of 16 bytes.")
    tile_count = len(pattern_table) // TILE_BYTES
    tiles = [pattern_table[i * TILE_BYTES : (i + 1) * TILE_BYTES] for i in range(tile_count)]
    hashes = [hashlib.sha1(t).hexdigest()[:12] for t in tiles]
    counter = Counter(hashes)
    unique = len(counter)
    blank = sum(1 for t in tiles if not any(t))
    duplicates = tile_count - unique
    top_repeated = []
    for digest, count in counter.most_common(12):
        if count <= 1:
            continue
        indices = [i for i, h in enumerate(hashes) if h == digest]
        top_repeated.append(
            {
                "tile_hash": digest,
                "count": count,
                "tile_indices": indices[:20],
                "tile_indices_truncated": len(indices) > 20,
                "blank": not any(tiles[indices[0]]),
            }
        )
    return {
        "tile_count": tile_count,
        "unique_tiles": unique,
        "duplicate_tiles": duplicates,
        "blank_tiles": blank,
        "tile_hashes": hashes,
        "top_repeated": top_repeated,
    }


def _parse_palette(palette_bytes: bytes) -> dict[str, Any]:
    if len(palette_bytes) < 32:
        raise ValueError("A NES palette dump must contain 32 bytes ($3F00-$3F1F).")
    palettes = []
    for i in range(8):
        raw = list(palette_bytes[i * 4 : i * 4 + 4])
        entries = []
        for j, value in enumerate(raw):
            index = value & 0x3F
            rgb = NES_PALETTE[index]
            entries.append({"raw": value, "nes_color": index, "rgb": rgb, "hex": f"${value:02X}"})
        palettes.append(
            {
                "palette_index": i,
                "kind": "background" if i < 4 else "sprite",
                "slot": i if i < 4 else i - 4,
                "entries": entries,
            }
        )
    return {
        "raw_hex": palette_bytes[:32].hex(" "),
        "universal_backdrop_color": palette_bytes[0] & 0x3F,
        "palettes": palettes,
        "note": "Raw PPU palette RAM values; RGB is an approximation using a standard 2C02 palette table.",
    }


def _palette_swatch_image(palette_bytes: bytes, scale: int = 16) -> Image.Image:
    """Create a swatch grid: 8 rows (palettes) x 4 columns (colours)."""

    image = Image.new("RGB", (4 * 32 * scale, 8 * 24 * scale), (0, 0, 0))
    pixels = image.load()
    for p in range(8):
        for c in range(4):
            rgb = NES_PALETTE[palette_bytes[p * 4 + c] & 0x3F]
            for y in range(24 * scale):
                for x in range(32 * scale):
                    pixels[c * 32 * scale + x, p * 24 * scale + y] = rgb
    return image


def render_nametable(
    chr_bytes: bytes,
    nametable: bytes,
    palette_bytes: bytes,
    bg_pattern_base: int = 0x0000,
) -> Image.Image:
    """Render a 256x240 background reconstruction from PPU state.

    Uses nametable 0 (960 tile indices + 64 attribute bytes), the CHR data in
    ``chr_bytes`` (at least the selected 4 KB pattern table) and palette RAM.
    Assumes scroll (0, 0) and no mid-frame scroll splits; this is a
    reconstruction of the captured PPU state, not an emulator screenshot.
    """

    if len(nametable) < 1024:
        raise ValueError("Nametable data must contain at least 1024 bytes.")
    if len(palette_bytes) < 32:
        raise ValueError("Palette data must contain at least 32 bytes.")
    if bg_pattern_base not in (0x0000, 0x1000):
        raise ValueError("bg_pattern_base must be 0x0000 or 0x1000")
    if len(chr_bytes) < bg_pattern_base + PATTERN_TABLE_BYTES:
        raise ValueError("CHR data is too short for the selected pattern table.")

    universal_backdrop = NES_PALETTE[palette_bytes[0] & 0x3F]
    bg_palettes: list[list[tuple[int, int, int]]] = []
    for p in range(4):
        colors = [NES_PALETTE[palette_bytes[p * 4 + c] & 0x3F] for c in range(4)]
        bg_palettes.append(colors)

    image = Image.new("RGB", (256, 240), universal_backdrop)
    pixels = image.load()
    for tile_y in range(30):
        for tile_x in range(32):
            tile_index = nametable[tile_y * 32 + tile_x]
            offset = bg_pattern_base + tile_index * TILE_BYTES
            decoded = decode_tile(chr_bytes[offset : offset + TILE_BYTES])
            attr_offset = 0x3C0 + (tile_y // 4) * 8 + (tile_x // 4)
            attr_byte = nametable[attr_offset]
            shift = ((tile_y & 2) << 1) | (tile_x & 2)
            palette_id = (attr_byte >> shift) & 0x03
            palette = bg_palettes[palette_id]
            for py in range(8):
                for px in range(8):
                    color_index = decoded[py][px]
                    rgb = universal_backdrop if color_index == 0 else palette[color_index]
                    pixels[tile_x * 8 + px, tile_y * 8 + py] = rgb
    return image


def _analyze_pattern_table(
    patterns: bytes, out_dir: Path, prefix: str, scale: int = 2
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    inventory = tile_inventory(patterns)
    tile_count = inventory["tile_count"]
    tiles = [patterns[i * TILE_BYTES : (i + 1) * TILE_BYTES] for i in range(tile_count)]
    sheet = make_contact_sheet(tiles[:TILES_PER_PATTERN_TABLE], scale=scale)
    sheet_path = out_dir / f"{prefix}_contact_sheet.png"
    sheet.save(sheet_path)
    result = {
        "tile_count": inventory["tile_count"],
        "unique_tiles": inventory["unique_tiles"],
        "duplicate_tiles": inventory["duplicate_tiles"],
        "blank_tiles": inventory["blank_tiles"],
        "top_repeated": inventory["top_repeated"],
        "contact_sheet": sheet_path.name,
        "contact_sheet_size": list(sheet.size),
        "grid": "16 columns x 16 rows; tile index = row*16 + col",
        "raw_sha1_prefixes": inventory["tile_hashes"],
    }
    return result


def analyze_graphics(
    rom: ParsedRom,
    output_dir: Path,
    runtime: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Stage C. ``runtime`` is the dynamic-analysis result (optional)."""

    graphics_dir = output_dir / "graphics"
    graphics_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "static_chr_available": bool(rom.chr_rom),
        "chr_rom_size": len(rom.chr_rom),
        "chr_ram_expected": None if rom.chr_rom else rom.inferred.get("chr_ram_size", 8192),
        "notes": [],
        "pattern_tables": [],
        "tile_inventory_file": "graphics/tile_inventory.json",
        "palette": None,
        "runtime_capture": None,
    }

    inventory_doc: dict[str, Any] = {
        "source": None,
        "tile_format": "NES 2bpp planar, 16 bytes per 8x8 tile (8 bytes low plane, 8 bytes high plane)",
        "preview_palette": "grayscale indices 0-3 (black, mid gray, light gray, white)",
        "pattern_tables": [],
    }

    if rom.chr_rom:
        inventory_doc["source"] = "static CHR-ROM extracted from the ROM file"
        chr_dir = graphics_dir / "chr_rom"
        table_count = math.ceil(len(rom.chr_rom) / PATTERN_TABLE_BYTES)
        for table_index in range(table_count):
            chunk = rom.chr_rom[table_index * PATTERN_TABLE_BYTES : (table_index + 1) * PATTERN_TABLE_BYTES]
            info = _analyze_pattern_table(chunk, chr_dir, f"pattern_table_{table_index}")
            info["index"] = table_index
            info["namespace"] = "PT0 ($0000-$0FFF, background)" if table_index == 0 else (
                "PT1 ($1000-$1FFF, sprites)" if table_index == 1 else f"PT{table_index}"
            )
            info["contact_sheet"] = f"graphics/chr_rom/pattern_table_{table_index}_contact_sheet.png"
            result["pattern_tables"].append(info)
            inventory_doc["pattern_tables"].append(
                {
                    "index": table_index,
                    "name": info["namespace"],
                    "tile_count": info["tile_count"],
                    "unique_tiles": info["unique_tiles"],
                    "blank_tiles": info["blank_tiles"],
                    "top_repeated": info["top_repeated"],
                }
            )
        result["notes"].append(
            "Static CHR-ROM pattern tables were decoded. Tile previews show raw 8x8 pattern data only; "
            "they do not reconstruct complete sprites, metasprites, maps or palettes."
        )
    else:
        result["notes"].append(
            "The header declares no CHR-ROM: this cartridge uses CHR-RAM. Graphics tiles are written by "
            "code at runtime and cannot be extracted statically from the ROM file. Use an emulator capture "
            "of PPU memory ($0000-$1FFF) to obtain the runtime pattern tables."
        )

    # Runtime-captured PPU state rendering (works for CHR-RAM and CHR-ROM games).
    runtime_capture = _analyze_runtime_capture(rom, graphics_dir, runtime)
    if runtime_capture is not None:
        result["runtime_capture"] = runtime_capture
        if runtime_capture.get("chr_source"):
            inventory_doc["source"] = runtime_capture["chr_source"]
            inventory_doc["pattern_tables"] = runtime_capture.get("inventory_tables", [])
        if runtime_capture.get("palette"):
            result["palette"] = runtime_capture["palette"]

    (graphics_dir / "tile_inventory.json").write_text(json.dumps(inventory_doc, indent=2), encoding="utf-8")
    return result


def _analyze_runtime_capture(
    rom: ParsedRom, graphics_dir: Path, runtime: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not runtime:
        return None
    captures = runtime.get("captures") or {}
    chr_file = captures.get("chr_ram_file")
    if not chr_file:
        return None
    # Paths in runtime results are relative to the run directory (parent of graphics/).
    run_dir = graphics_dir.parent
    chr_path = run_dir / chr_file
    if not chr_path.is_file():
        return None
    chr_bytes = chr_path.read_bytes()
    if len(chr_bytes) < PATTERN_TABLE_BYTES:
        return None

    out_dir = graphics_dir / "runtime_captured"
    if out_dir.exists():
        shutil.rmtree(out_dir)  # remove stale renders from earlier runs
    out_dir.mkdir(parents=True, exist_ok=True)
    capture_frame = runtime.get("capture_frame")
    shutil.copyfile(chr_path, out_dir / "chr_ram_captured.bin")

    capture_result: dict[str, Any] = {
        "capture_frame": capture_frame,
        "chr_source": f"runtime PPU memory capture ({chr_file}), {'CHR-RAM' if not rom.chr_rom else 'PPU pattern tables'}",
        "chr_capture_file": "graphics/runtime_captured/chr_ram_captured.bin",
        "chr_capture_size": len(chr_bytes),
        "pattern_tables": [],
        "inventory_tables": [],
        "palette": None,
        "background_reconstruction": None,
        "additional_backgrounds": [],
    }

    table_count = len(chr_bytes) // PATTERN_TABLE_BYTES
    for table_index in range(min(table_count, 2)):
        chunk = chr_bytes[table_index * PATTERN_TABLE_BYTES : (table_index + 1) * PATTERN_TABLE_BYTES]
        info = _analyze_pattern_table(chunk, out_dir, f"runtime_pattern_table_{table_index}")
        rel_sheet = f"graphics/runtime_captured/{info['contact_sheet']}"
        info["contact_sheet"] = rel_sheet
        info["index"] = table_index
        info["namespace"] = "PT0 ($0000-$0FFF, background)" if table_index == 0 else "PT1 ($1000-$1FFF, sprites)"
        capture_result["pattern_tables"].append(info)
        capture_result["inventory_tables"].append(
            {
                "index": table_index,
                "name": info["namespace"],
                "tile_count": info["tile_count"],
                "unique_tiles": info["unique_tiles"],
                "blank_tiles": info["blank_tiles"],
                "top_repeated": info["top_repeated"],
            }
        )

    palette_file = captures.get("palette_file")
    palette_bytes: bytes | None = None
    if palette_file and (run_dir / palette_file).is_file():
        palette_bytes = (run_dir / palette_file).read_bytes()
        if len(palette_bytes) >= 32:
            palette_bytes = palette_bytes[:32]
            palette_info = _parse_palette(palette_bytes)
            palette_info["source_file"] = palette_file
            palette_info["swatch_image"] = "graphics/runtime_captured/palette_swatches.png"
            _palette_swatch_image(palette_bytes).save(out_dir / "palette_swatches.png")
            capture_result["palette"] = palette_info

    nametable_file = captures.get("nametable_file")
    ppuctrl = captures.get("ppuctrl")
    if palette_bytes is not None:
        try:
            background = _render_capture_background(
                run_dir, out_dir, chr_bytes, palette_bytes, nametable_file, ppuctrl, capture_frame
            )
            if background is not None:
                capture_result["background_reconstruction"] = background
        except ValueError as exc:  # pragma: no cover - defensive
            capture_result["background_reconstruction_error"] = str(exc)

    # Also render the background for every other full state capture in the run
    # (e.g. logo, title screen, gameplay room) so graphics changes over time are visible.
    additional: list[dict[str, Any]] = []
    for cap in sorted(runtime.get("state_captures", []), key=lambda c: c.get("frame", 0)):
        frame = cap.get("frame")
        if frame == capture_frame:
            continue
        cap_chr_rel = cap.get("chr_ram_file")
        cap_pal_rel = cap.get("palette_file")
        if not cap_chr_rel or not cap_pal_rel:
            continue
        cap_chr_path = run_dir / cap_chr_rel
        cap_pal_path = run_dir / cap_pal_rel
        if not cap_chr_path.is_file() or not cap_pal_path.is_file():
            continue
        cap_chr = cap_chr_path.read_bytes()
        cap_pal = cap_pal_path.read_bytes()
        if len(cap_pal) < 32:
            continue
        try:
            bg = _render_capture_background(
                run_dir, out_dir, cap_chr, cap_pal[:32], cap.get("nametable_file"),
                cap.get("ppuctrl_value"), frame,
            )
        except ValueError:
            bg = None
        if bg is not None:
            additional.append(bg)
    capture_result["additional_backgrounds"] = additional
    return capture_result


def _render_capture_background(
    run_dir: Path,
    out_dir: Path,
    chr_bytes: bytes,
    palette_bytes: bytes,
    nametable_rel: str | None,
    ppuctrl: int | None,
    frame: int | None,
) -> dict[str, Any] | None:
    """Render one 256x240 background reconstruction from a captured PPU state."""

    if not nametable_rel:
        return None
    nt_path = run_dir / nametable_rel
    if not nt_path.is_file():
        return None
    nametable = nt_path.read_bytes()
    bg_pattern_base = 0x1000 if (ppuctrl is not None and (ppuctrl & 0x10)) else 0x0000
    if len(nametable) < 1024 or bg_pattern_base + PATTERN_TABLE_BYTES > len(chr_bytes):
        return None
    background = render_nametable(chr_bytes, nametable[:1024], palette_bytes, bg_pattern_base=bg_pattern_base)
    label = f"frame_{frame:04d}" if isinstance(frame, int) else "capture"
    bg_path = out_dir / f"background_reconstruction_{label}.png"
    background.save(bg_path)
    return {
        "frame": frame,
        "image": f"graphics/runtime_captured/{bg_path.name}",
        "ppuctrl_last_write": f"${ppuctrl:02X}" if ppuctrl is not None else None,
        "bg_pattern_table": "$1000" if bg_pattern_base else "$0000",
        "nametable_source": nametable_rel,
        "caveat": (
            "Reconstructed from captured PPU state (nametable 0, palette RAM, CHR memory) at "
            "scroll (0,0); does not include sprites, mid-frame scroll changes or earlier nametable scroll."
        ),
    }
