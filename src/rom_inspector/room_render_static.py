"""Deterministic ROM-only room renderer for Phase 13 static-first reconstruction.

Renders the full room background from extracted ROM data (tilemap, attributes,
palettes, CHR-RAM state) and produces collision / T02 / T13 overlays and a
combined inspection sheet.  No emulator capture or screenshot is ever read.

Presentation RGB palette: tools/fceux/palettes/FCEUX.pal (external presentation
asset, not ROM-derived; its SHA-256 is recorded in the manifest).  All game
content (tiles, CHR, palettes, coordinates) comes exclusively from the ROM.

CLI:
    PYTHONPATH=src python -m rom_inspector.room_render_static \
        --out output/semantic-model-v2/phase-13-static/renders
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

try:
    from rom_inspector import room_extraction as rx
except ImportError:  # direct execution fallback
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import room_extraction as rx

MODULE_IDENTITY = "rom_inspector.room_render_static"
MODULE_VERSION = "1.0.0"
RENDERER_VERSION = "phase13-static-renderer/1.0.0"
PRESENTATION_PALETTE_REL = "tools/fceux/palettes/FCEUX.pal"
TARGET_ROOMS = (0x11, 0x2D, 0x2E, 0x2F)

_FALLBACK_PALETTE = bytes([
    0x7C, 0x7C, 0x7C, 0x00, 0x00, 0xFC, 0x00, 0x00, 0xBC, 0x44, 0x28, 0xBC,
    0x94, 0x00, 0x84, 0xA8, 0x00, 0x20, 0xA8, 0x10, 0x00, 0x88, 0x14, 0x00,
    0x50, 0x30, 0x00, 0x00, 0x78, 0x00, 0x00, 0x8C, 0x00, 0x00, 0x64, 0x00,
    0x00, 0x3C, 0x00, 0x00, 0x1C, 0x00, 0x18, 0x18, 0x18, 0x00, 0x00, 0x00,
    0xBC, 0xBC, 0xBC, 0x00, 0x78, 0xFC, 0x00, 0x78, 0xFC, 0xA8, 0x44, 0xFC,
    0xFC, 0x00, 0xBC, 0xFC, 0x00, 0x58, 0xFC, 0x38, 0x00, 0xE4, 0x5C, 0x00,
    0xAC, 0x7C, 0x00, 0x00, 0xB8, 0x00, 0x00, 0xD8, 0x00, 0x00, 0xB0, 0x00,
    0x00, 0x84, 0x00, 0x00, 0x5C, 0x00, 0x3C, 0x3C, 0x3C, 0x00, 0x00, 0x00,
    0xFC, 0xFC, 0xFC, 0x3C, 0xBC, 0xFC, 0x5C, 0x94, 0xFC, 0x98, 0x84, 0xFC,
    0xFC, 0x7C, 0xFC, 0xFC, 0x78, 0xB8, 0xFC, 0x78, 0x58, 0xFC, 0xA8, 0x00,
    0xFC, 0xD8, 0x00, 0xB8, 0xF8, 0x00, 0x58, 0xF8, 0x00, 0x00, 0xFC, 0x00,
    0x00, 0xE8, 0x58, 0x48, 0x58, 0x98, 0x78, 0x78, 0x78, 0x00, 0x00, 0x00,
    0xFC, 0xFC, 0xFC, 0xA8, 0xE4, 0xFC, 0xC4, 0xD4, 0xFC, 0xD4, 0xC8, 0xFC,
    0xFC, 0xC4, 0xFC, 0xFC, 0xC4, 0xD8, 0xFC, 0xBC, 0xB0, 0xFC, 0xD8, 0xA8,
    0xFC, 0xEC, 0xA8, 0xE0, 0xFC, 0xA8, 0xB8, 0xFC, 0xB8, 0xA8, 0xFC, 0xC8,
    0xA8, 0xFC, 0xD8, 0xB8, 0xB8, 0xB8, 0xD8, 0xD8, 0xD8, 0x00, 0x00, 0x00,
])


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_presentation_palette(repo_root: str | Path) -> tuple[list[tuple[int, int, int]], dict[str, Any]]:
    path = Path(repo_root) / PRESENTATION_PALETTE_REL
    if path.is_file() and path.stat().st_size == 192:
        raw = path.read_bytes()
        source = {"kind": "presentation_non_rom", "path": PRESENTATION_PALETTE_REL,
                  "sha256": sha256_bytes(raw)}
    else:
        raw = _FALLBACK_PALETTE
        source = {"kind": "builtin_fallback_presentation", "path": None, "sha256": sha256_bytes(raw)}
    colors = [(raw[i * 3], raw[i * 3 + 1], raw[i * 3 + 2]) for i in range(64)]
    return colors, source


BACKGROUND_PATTERN_TABLE_BASE = 0x1000  # PPUCTRL selects $1000 for the room background; verified against runtime NT/CHR


def _tile_pixels(chr_bytes: bytes, tile_id: int, pattern_base: int = BACKGROUND_PATTERN_TABLE_BASE) -> list[list[int]]:
    """Return 8x8 color indices (0..3) for an NES 2bpp tile in the background pattern table."""
    off = pattern_base + tile_id * 16
    if off + 16 > len(chr_bytes):
        return [[0] * 8 for _ in range(8)]
    planes = chr_bytes[off:off + 16]
    rows: list[list[int]] = []
    for y in range(8):
        p0 = planes[y]
        p1 = planes[y + 8]
        row = []
        for x in range(8):
            bit = 7 - x
            row.append(((p1 >> bit) & 1) << 1 | ((p0 >> bit) & 1))
        rows.append(row)
    return rows


def render_background(doc: dict[str, Any], chr_bytes: bytes, rgb_palette: list[tuple[int, int, int]]) -> Image.Image:
    width_tiles = int(doc["dimensions"]["width_tiles"])
    height_tiles = int(doc["dimensions"]["height_tiles"])
    tiles = doc["tilemap"]["tiles_row_major"]
    palette_idx = doc["tilemap"]["tile_palette_index_row_major"]
    bg_colors = doc["palettes"]["bg_palette_variant0_colors_16"]
    width_px = width_tiles * 8
    height_px = height_tiles * 8
    img = Image.new("RGB", (width_px, height_px), (0, 0, 0))
    px = img.load()
    cache: dict[int, list[list[int]]] = {}
    for ty in range(height_tiles):
        for tx in range(width_tiles):
            pos = ty * width_tiles + tx
            tile_id = int(tiles[pos])
            pal_index = int(palette_idx[pos]) & 0x03
            base = pal_index * 4
            pixels = cache.get(tile_id)
            if pixels is None:
                pixels = _tile_pixels(chr_bytes, tile_id)
                cache[tile_id] = pixels
            for y in range(8):
                ox = tx * 8
                oy = ty * 8 + y
                row = pixels[y]
                for x in range(8):
                    ci = bg_colors[base + row[x]]
                    px[ox + x, oy] = rgb_palette[ci & 0x3F]
    return img


def render_collision_overlay(doc: dict[str, Any], base: Image.Image) -> Image.Image:
    width_tiles = int(doc["dimensions"]["width_tiles"])
    height_tiles = int(doc["dimensions"]["height_tiles"])
    solid = doc["tilemap"]["collision_solid_row_major"]
    dark = base.point(lambda v: int(v * 0.35))
    overlay = Image.new("RGBA", dark.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for ty in range(height_tiles):
        for tx in range(width_tiles):
            if solid[ty * width_tiles + tx]:
                d.rectangle([tx * 8, ty * 8, tx * 8 + 7, ty * 8 + 7], fill=(255, 48, 48, 130))
    out = Image.alpha_composite(dark.convert("RGBA"), overlay).convert("RGB")
    return out


def _label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, fill=(255, 255, 255)) -> None:
    x, y = xy
    bbox = draw.textbbox((x, y), text)
    draw.rectangle([bbox[0] - 2, bbox[1] - 1, bbox[2] + 2, bbox[3] + 1], fill=(0, 0, 0))
    draw.text((x, y), text, fill=fill)


def _t02_boxes(entry: dict[str, Any]) -> list[tuple[int, int, int, int]]:
    pl = entry.get("placement") or {}
    boxes: list[tuple[int, int, int, int]] = []
    if "world_x" in pl:
        x = int(pl["world_x"])
        if "screen_y" in pl:
            y = int(pl["screen_y"])
            boxes.append((x, y, x + 16, y + 16))
        elif "y_range" in pl:
            y0, y1 = (int(v) for v in pl["y_range"])
            boxes.append((x, y0, x + 16, y1))
        elif "state_range" in pl:
            y0, y1 = (int(v) for v in pl["state_range"])
            boxes.append((x, y0, x + 16, y1))
        else:
            boxes.append((x, 0, x + 16, 192))
    elif "x_min" in pl:
        x0, x1 = int(pl["x_min"]), int(pl["x_max"])
        if "screen_y" in pl:
            y = int(pl["screen_y"])
            boxes.append((x0, y, x1, y + 16))
        elif "y_range" in pl:
            y0, y1 = (int(v) for v in pl["y_range"])
            boxes.append((x0, y0, x1, y1))
        else:
            boxes.append((x0, 0, x1, 192))
    return boxes


def render_t02_overlay(doc: dict[str, Any], base: Image.Image) -> Image.Image:
    img = base.copy()
    draw = ImageDraw.Draw(img)
    for entry in doc["t02"]["entries"]:
        h = entry["handler"]
        color = (0, 220, 255)
        for box in _t02_boxes(entry):
            b = [max(0, box[0]), max(0, box[1]), min(img.width - 1, box[2]), min(img.height - 1, box[3])]
            if b[2] >= b[0] and b[3] >= b[1]:
                draw.rectangle(b, outline=color, width=2)
                _label(draw, (min(b[0] + 2, img.width - 90), max(0, b[1] - 12)),
                       f"T02#{entry['table_index']} h{entry['handler_index']} p{entry['parameter']}", color)
    return img


def render_t13_overlay(doc: dict[str, Any], base: Image.Image) -> Image.Image:
    img = base.copy()
    draw = ImageDraw.Draw(img)
    for rec in doc["t13"]["records_in_room"]:
        x = int(rec["world_x"])
        y = int(rec["screen_y"])
        draw.rectangle([x, y, x + 16, y + 16], outline=(255, 255, 0), width=2)
        _label(draw, (min(x + 2, img.width - 110), max(0, y - 12)),
               f"T13#{rec['record_index']} h{rec['item_use_handler_index']}", (255, 255, 0))
    return img


def render_combined(full: Image.Image, collision: Image.Image, t02: Image.Image, t13: Image.Image) -> Image.Image:
    bar = 18
    width = full.width
    height = sum(im.height + bar for im in (full, collision, t02, t13))
    out = Image.new("RGB", (width, height), (16, 16, 16))
    draw = ImageDraw.Draw(out)
    y = 0
    for label, im in (("FULL ROOM (ROM-only background)", full),
                      ("COLLISION OVERLAY (solid = red; $DFE0-$E03A formula)", collision),
                      ("T02 OBJECT PLACEMENT OVERLAY", t02),
                      ("T13 OBJECT PLACEMENT OVERLAY", t13)):
        draw.text((4, y + 3), label, fill=(255, 255, 255))
        y += bar
        out.paste(im, (0, y))
        y += im.height
    return out


def render_room(doc: dict[str, Any], chr_bytes: bytes, rgb_palette: list[tuple[int, int, int]],
                out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = doc["room_hex"][2:].lower()
    full = render_background(doc, chr_bytes, rgb_palette)
    collision = render_collision_overlay(doc, full)
    t02 = render_t02_overlay(doc, full)
    t13 = render_t13_overlay(doc, full)
    combined = render_combined(full, collision, t02, t13)
    images = {
        "full": (f"room_{tag}_full.png", full),
        "collision": (f"room_{tag}_collision.png", collision),
        "t02": (f"room_{tag}_t02.png", t02),
        "t13": (f"room_{tag}_t13.png", t13),
        "combined": (f"room_{tag}_inspection.png", combined),
    }
    rendered = {}
    for key, (fname, im) in images.items():
        path = out_dir / fname
        im.save(path, format="PNG")
        rendered[key] = {"file": fname, "sha256": sha256_file(path), "size_bytes": path.stat().st_size,
                         "width": im.width, "height": im.height}
    t02_coords = []
    for e in doc["t02"]["entries"]:
        pl = e.get("placement") or {}
        t02_coords.append({
            "table_index": e["table_index"], "handler_index": e["handler_index"],
            "parameter": e["parameter"], "handler_kind": e["handler"]["kind"],
            "placement": pl, "boxes_px": _t02_boxes(e),
        })
    t13_coords = [
        {"record_index": r["record_index"], "world_x": r["world_x"], "screen_y": r["screen_y"],
         "item_use_handler_index": r["item_use_handler_index"], "item_text": r["item_text"]["decoded_text"]}
        for r in doc["t13"]["records_in_room"]
    ]
    manifest = {
        "room_id": doc["room_id"],
        "room_hex": doc["room_hex"],
        "renderer": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION, "renderer_version": RENDERER_VERSION},
        "image_dimensions": {"full": [full.width, full.height], "combined": [combined.width, combined.height]},
        "map_dimensions": doc["dimensions"],
        "descriptor_count_used": len(doc["descriptors"]["used_indices"]),
        "descriptor_table": {"bank": doc["descriptors"]["descriptor_bank"],
                             "cpu": doc["descriptors"]["descriptor_table_cpu"]},
        "palette_references": {
            "background_palette_block_cpu": doc["palettes"]["palette_block_pointer_cpu"],
            "bg_palette_colors_16": doc["palettes"]["bg_palette_variant0_colors_16"],
            "sprite_palette_colors_16": doc["palettes"]["sprite_palette_final_16"],
        },
        "chr_ram_sha256": doc["chr"]["chr_ram_sha256"],
        "collision_data_sha256": doc["tilemap"]["collision_sha256"],
        "tilemap_tiles_sha256": doc["tilemap"]["tiles_sha256"],
        "solid_tiles": doc["tilemap"]["solid_tiles"],
        "t02_objects": t02_coords,
        "t13_objects": t13_coords,
        "source_rom": doc["source_rom"],
        "source_rom_addresses": doc["provenance_index"],
        "reproducibility": {
            "deterministic": True,
            "capture_bytes_used": False,
            "command": "PYTHONPATH=src python -m rom_inspector.room_render_static",
            "input_room_dossier_sha256": sha256_bytes(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()),
        },
        "images": rendered,
    }
    return manifest


def render_all(room_ids: list[int], repo_root: str | Path, out_dir: str | Path) -> dict[str, Any]:
    result, images = rx.extract_rooms(room_ids, repo_root)
    rgb_palette, palette_source = load_presentation_palette(repo_root)
    out = Path(out_dir)
    manifests = {}
    for key, doc in result["rooms"].items():
        rid = doc["room_id"]
        chr_bytes = images.get(rid)
        if chr_bytes is None:
            raise SystemExit(f"room 0x{rid:02X}: incomplete CHR-RAM reconstruction; cannot render")
        m = render_room(doc, chr_bytes, rgb_palette, out)
        manifests[key] = m
    full_manifest = {
        "schema": "rom-inspector-phase13-static-render-manifest/1",
        "renderer": {"identity": MODULE_IDENTITY, "version": MODULE_VERSION, "renderer_version": RENDERER_VERSION},
        "source_rom": {"path": rx.ROM_RELATIVE_PATH, "sha256": rx.ROM_SHA256},
        "presentation_palette": palette_source,
        "capture_bytes_used": False,
        "deterministic": True,
        "rooms": manifests,
    }
    p = out / "render_manifest.json"
    p.write_text(json.dumps(full_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    full_manifest["manifest_sha256"] = sha256_file(p)
    return full_manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render ROM-only target room reconstructions")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--out", default="output/semantic-model-v2/phase-13-static/renders")
    ap.add_argument("--rooms", default="0x11,0x2D,0x2E,0x2F")
    args = ap.parse_args(argv)
    room_ids = [int(x.strip(), 0) for x in args.rooms.split(",") if x.strip()]
    manifest = render_all(room_ids, args.repo_root, args.out)
    print(f"rendered {len(manifest['rooms'])} room(s) -> {args.out} (manifest sha256 {manifest['manifest_sha256']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
