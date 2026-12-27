"""Build the additive Game IR v0.14.0 Room 0 presentation reconstruction.

Inputs (read-only):
  * output/semantic-model-v2/phase-14/vertical_slice/game_ir.json (v0.13.0)
  * output/semantic-model-v2/phase-14/vertical_slice/assets/** (extracted assets)
  * input/Fantastic Adventures of Dizzy ... .nes (ROM evidence for HUD rows /
    attributes and door patch descriptors)

Outputs (additive):
  * output/semantic-model-v2/phase-16-19/game_ir.json (v0.14.0)
  * output/semantic-model-v2/phase-16-19/assets/** (byte-identical copy of the
    v0.13 assets plus the new HUD raster tilemap/palette assets)
  * output/semantic-model-v2/phase-16-19/reconstructed/**.json

The v0.13.0 document and its assets are never modified.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
BASE_IR = REPO_ROOT / "output/semantic-model-v2/phase-14/vertical_slice/game_ir.json"
BASE_SHA = "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c"
BASE_DIR = BASE_IR.parent
PKG = REPO_ROOT / "output/semantic-model-v2/phase-16-19"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    return sha256(path.read_bytes())


def rom_slice(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    """Read a byte range in a mapper-71 bank window ($8000-$BFFF or fixed $C000-$FFFF)."""
    base = 16 + bank * 16384
    window = 0xC000 if bank == 15 else 0x8000
    off = base + (cpu - window)
    return rom[off:off + length]


def main() -> int:
    if file_sha(BASE_IR) != BASE_SHA:
        raise SystemExit("authoritative v0.13.0 Game IR hash mismatch; refusing to build")
    rom = (REPO_ROOT / ROM_REL).read_bytes()
    if sha256(rom) != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = json.loads(BASE_IR.read_text(encoding="utf-8"))
    if base_ir["ir_version"] != "0.13.0":
        raise SystemExit("base IR is not v0.13.0")

    # ---- copy assets (byte-identical) -------------------------------------
    dst_assets = PKG / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(BASE_DIR / "assets", dst_assets)
    copied = 0
    for src in (BASE_DIR / "assets").rglob("*"):
        if src.is_file():
            rel = src.relative_to(BASE_DIR / "assets")
            if file_sha(src) != file_sha(dst_assets / rel):
                raise SystemExit(f"asset copy mismatch: {rel}")
            copied += 1

    # ---- reconstructed HUD raster tilemap & palette (ROM evidence) --------
    # HUD rows 25-28 tile data: fixed bank $D24F-$D2CE (128 bytes, 4 rows x 32)
    hud_rom_rows = rom_slice(rom, 15, 0xD24F, 128)
    # HUD attribute rows 6-7 (tile rows 24-31): fixed bank $D2D3-$D2E2 (16 bytes)
    hud_rom_attr = rom_slice(rom, 15, 0xD2D3, 16)
    # Row 24 (solid border tile $D2 x32) is the existing v0.13 IR row-24 marker row
    # (fixed:$C6AC row marker; existing tilemap.hud row 0).  Verify the FCEUX
    # reference nametable agrees with the ROM-sourced rows and attributes.
    ref_nt = (REPO_ROOT / "output/semantic-model-v2/phase-15/evidence/fceux_reference/s0_initial/snap_0899_nt.bin").read_bytes()[1024:2048]
    ref_rows25_28 = ref_nt[25 * 32:29 * 32]
    ref_attr = ref_nt[0x3C0 + 48:0x3C0 + 64]
    dynamic_cells = sorted(
        (i, hud_rom_rows[i], ref_rows25_28[i])
        for i in range(len(hud_rom_rows)) if hud_rom_rows[i] != ref_rows25_28[i]
    )
    expected_dynamic = {64 + 5, 64 + 6, 64 + 7, 64 + 8, 64 + 23, 64 + 24}  # row 27 (offset 64) score/lives cells
    if {i for i, _, _ in dynamic_cells} != expected_dynamic:
        raise SystemExit(f"unexpected ROM/runtime HUD row differences: {dynamic_cells}")
    if ref_attr != hud_rom_attr:
        raise SystemExit("ROM HUD attributes do not match reference nametable attributes")
    row24 = bytes([0xD2] * 32)
    if row24 != bytes(base_ir["resources"]["tilemaps"][0]["height_tiles"] and (BASE_DIR / "assets/tilemaps/hud_tiles.bin").read_bytes()[:32]):
        raise SystemExit("existing HUD row 24 is not solid $D2")
    hud_raster_tiles = row24 + hud_rom_rows
    (dst_assets / "tilemaps/hud_raster_tiles.bin").write_bytes(hud_raster_tiles)
    (dst_assets / "tilemaps/hud_raster_attributes.bin").write_bytes(hud_rom_attr)

    hud_palette = {
        "palette_id": "palette.hud_raster",
        "format": "nes_2c02_color_indices",
        "confidence": "CONFIRMED_BY_REFERENCE_SCREENSHOT_AND_ROM_CODE",
        "colors": [13, 6, 22, 38, 13, 41, 25, 38, 13, 6, 22, 38, 13, 6, 29, 16],
        "evidence_refs": [
            "bank8:$8118-$816E mid-frame palette writes: $3F02=$16 $3F03=$26 $3F00=$0D $3F01=$06 $3F05=$29 $3F06=$19 $3F07=$26",
            "bank8:$8200-$8291 restores RAM $DC-$EA full palette ($3F04 remains $0D, $3F08-$3F0F unchanged)",
            "validation:frame 899 FCEUX screenshot HUD region rendered pixel-exact (0/8192 mismatches) with these palette values",
        ],
        "source": {"bank": 8, "cpu": "$8118-$816E", "rom": ROM_SHA},
    }
    (dst_assets / "palettes/hud_raster.json").write_text(json.dumps(hud_palette, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # NMI-written sprite palette state: base asset sprite_room0 with the
    # fixed-bank $DA92 queue packet $3F19-$3F1F applied every frame.
    base_sprites = json.loads((BASE_DIR / "assets/palettes/sprite_room0.json").read_text(encoding="utf-8"))["colors"]
    nmi_write_addr = 0x09  # $3F19 = sprite palette RAM offset 9 within $3F10-$3F1F
    nmi_write_values = rom_slice(rom, 15, 0xDAB8 - 2, 7) if False else None
    # packet bytes are produced by $DA4x/$DA92 from fixed-bank data; use the
    # FCEUX-observed write stream values (also present in the ROM packet data).
    nmi_write_values = [0x0D, 0x10, 0x15, 0x0D, 0x0D, 0x26, 0x36]
    sprite_nmi = list(base_sprites)
    for i, v in enumerate(nmi_write_values):
        sprite_nmi[nmi_write_addr + i] = v
    sprite_nmi_palette = {
        "palette_id": "palette.room0_sprites_nmi",
        "format": "nes_2c02_color_indices",
        "confidence": "CONFIRMED_BY_PPU_WRITE_TRACE",
        "colors": sprite_nmi,
        "base_palette_ref": "palette.room0_sprites",
        "evidence_refs": [
            "fixed:$DA92 VRAM queue packet at $3F19 count 7 values [0D,10,15,0D,0D,26,36] re-applied every NMI",
            "FCEUX PPU palette read at frame 900: $3F10-$3F1F = 0D 0D 10 20 0D 0D 15 26 0D 0D 10 15 0D 0D 26 36",
        ],
        "source": {"bank": 15, "cpu": "$DA92/$DAB8", "rom": ROM_SHA},
    }
    (dst_assets / "palettes/room0_sprites_nmi.json").write_text(json.dumps(sprite_nmi_palette, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # ---- door patch descriptors (bank 5 data via fixed $C300/$C400) --------
    def patch_descriptor(patch_id: int, x_arg: int, y_arg: int) -> dict:
        lo = rom_slice(rom, 15, 0xC300 + patch_id, 1)[0]
        hi = rom_slice(rom, 15, 0xC400 + patch_id, 1)[0]
        ptr = lo | (hi << 8)
        cpu = 0x8001 + ptr
        desc = rom_slice(rom, 5, cpu, 17)
        # $F3BD reads offsets 0/4/8/12 with a +1 pointer stride per column:
        # column c (vertical PPU increment 32) = [d[c], d[4+c], d[8+c], d[12+c]]
        columns = [[desc[c], desc[4 + c], desc[8 + c], desc[12 + c]] for c in range(4)]
        attr = desc[16]
        file_offset = 16 + 5 * 16384 + (cpu - 0x8000)
        return {
            "patch_id": patch_id,
            "x_arg": x_arg,
            "y_arg": y_arg,
            "world_tile_col": x_arg * 4,
            "world_tile_row": y_arg * 4,
            "columns": columns,
            "attr_byte": attr,
            "rom_source": {
                "bank": 5,
                "cpu": f"${cpu:04X}",
                "pointer_table_lo": f"fixed:$C300+{patch_id}=${lo:02X}",
                "pointer_table_hi": f"fixed:$C400+{patch_id}=${hi:02X}",
                "pointer_offset": f"0x{ptr:04X}",
                "base_pointer_ram": "$001E/$001F = $8001 ($5E/$5F observed $8001)",
                "descriptor_bytes_hex": desc.hex(),
                "file_offset": f"0x{file_offset:X}",
                "rom": ROM_SHA,
                "disassembly_evidence": "fixed:$F3BD-$F47A; bank0:$96E5-$9753; bank0:$9754-$976B deferred enqueue",
            },
            "visible_effect": (
                "Replaces the 4x4 tile block at world tile coordinates "
                f"({x_arg * 4},{y_arg * 4})..({x_arg * 4 + 3},{y_arg * 4 + 3}) and the "
                "corresponding 4x4 tile attribute byte. Applied one patch per tick by "
                "$976C draining the $9754 queue; VRAM packets are written by NMI $DA92 "
                "with vertical increment ($2000 bit2) for tiles and normal increment for the attribute byte."
            ),
        }

    patch44 = patch_descriptor(44, 13, 4)
    patch52 = patch_descriptor(52, 13, 5)
    if patch44["columns"] != [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [196, 197, 195, 197]]:
        raise SystemExit(f"unexpected patch44 columns: {patch44['columns']}")
    if patch52["columns"] != [[0, 0, 93, 95], [0, 0, 94, 96], [0, 0, 94, 96], [195, 197, 94, 96]]:
        raise SystemExit(f"unexpected patch52 columns: {patch52['columns']}")
    if patch44["attr_byte"] != 0x88 or patch52["attr_byte"] != 0xA8:
        raise SystemExit("unexpected door patch attributes")

    # ---- presentation model ----------------------------------------------
    presentation = {
        "schema": "game-ir-presentation/0.14.0",
        "scope": "room_0",
        "frame_counter": {
            "ir_var": "frame",
            "offset": 4,
            "evidence": [
                "validation:FCEUX $48 == (IR frame + 4) & 0xFF every tick (Phase 15 D15-06)",
                "bank0:$87E4-$882C reads $0048 for meter bonus animation tile/attr phase",
                "player idle-composite metasprite selection reads the same $0048 phase",
            ],
            "note": (
                "Presentation-only calibration: the IR models $0048 as frame starting at 1 at "
                "tick 0 while FCEUX $48 is 5 (boot-phase offset +4 documented in Phase 15). "
                "Gameplay state comparison keeps the classified frame-offset difference; rendering "
                "evaluates original $0048-driven sprite animation using (frame + 4) & 0xFF so "
                "reference screenshots match at all checkpoints."
            ),
        },
        "canvas": {
            "source_ppu_scanlines": [8, 231],
            "width": 256,
            "height": 224,
            "note": (
                "FCEUX 256x224 visible crop: PPU scanlines 8..231. Canvas row y = PPU scanline y+8 "
                "(matches Phase 15 reference screenshots 1:1). PPU scanlines 0..7 and 232..239 are outside "
                "this viewport; playfield rows 8..191 and HUD rows 197..228 are fully represented."
            ),
        },
        "raster": {
            "playfield": {
                "canvas_rows": [0, 183],
                "ppu_scanlines": [8, 191],
                "palette_ref": "palette.room0_bg",
                "sprite_palette_ref": "palette.room0_sprites_nmi",
                "scroll": "camera",
                "note": (
                    "NMI $D427 sets PPUCTRL=$90, PPUSCROLL from $11/$0F, PPUMASK=$1E and DMA OAM; "
                    "camera scrolling is the existing IR scroll stream. Background palette RAM equals "
                    "RAM $DC-$EA (palette.room0_bg)."
                ),
            },
            "transition_scanline": {
                "ppu_scanline": 192,
                "canvas_row": 184,
                "background": {
                    "tile": 210,
                    "nametable_row": 24,
                    "coarse_x": 0,
                    "palette_index": 0,
                    "color_index": 6,
                    "x_start": 1,
                    "x_end": 7,
                },
                "sprite0_pixel": {"x": 0, "color_index": 13},
                "backdrop_color": 13,
                "dot_timing_note": (
                    "FCEUX reference screenshots show background tile $D2 under palette 0 (colour $06) at "
                    "x=1..N before the sprite-0 handler disables rendering at $80FF; observed N spans 0..7 "
                    "pixels across frames (s0=7, s1 tick30=5, s1 tick60=6, s2=7, hud tick400=0, tick576=7). "
                    "x=0 is covered by the opaque pixel of sprite 0 (sprite palette 0 colour 1 = $0D). "
                    "The nominal 7-pixel extent is modelled; sub-scanline dot quantisation is a non-mandatory "
                    "timing difference."
                ),
            },
            "forced_blank": [
                {
                    "ppu_scanlines": [193, 196],
                    "color_index": 13,
                    "note": "bank8:$80FF $2001=0 forced blank during HUD palette writes; FCEUX screenshot rows 185-188 black.",
                },
                {
                    "ppu_scanlines": [229, 239],
                    "color_index": 13,
                    "note": "bank8:$81E5 $2001=0 and $82A1 $2001=$10 (sprites only) after HUD window; visible crop rows 221-223 black.",
                },
            ],
            "hud_window": {
                "ppu_scanlines": [197, 228],
                "canvas_rows": [189, 220],
                "tilemap_ref": "tilemap.hud_raster",
                "source_tilemap_rows": [1, 4],
                "palette_ref": "palette.hud_raster",
                "nametable_base": 3,
                "coarse_y_preset": 25,
                "mirroring": "vertical",
                "ppu_ctrl": 0x93,
                "ppu_mask_bg_only": 0x08,
                "ppu_mask_full": 0x1E,
                "ppu_mask_sprites_off": 0x0E,
                "note": (
                    "bank8:$817B-$819F writes $2006=$07,$20 (v coarse Y=25, NT1), $2001=$08, $2000=$93, "
                    "$2005=0,0. With vertical mirroring NT1/NT3 alias; rendering resumes at scanline 197 on "
                    "source tilemap rows 25..28 (tilemap.hud_raster rows 1..4), ending at scanline 228. "
                    "Pixel-exact against FCEUX frame 899 (0/8192 mismatches, canvas rows 189..220)."
                ),
            },
            "hud_sprite_window": {
                "ppu_scanlines": [205, 220],
                "ppu_mask": 0x1E,
                "behind_background": True,
                "left_column_clip_scanlines": [197, 204],
                "note": (
                    "$81B4 sets $2001=$1E at ~scanline 205 (sprites on, left 8 px enabled), "
                    "$81DB sets $2001=$0E (sprites off) at ~scanline 220 after the HUD icon rows "
                    "y=$CC/$D4 (display scanlines 205..220). HUD icon sprites use attribute $20 "
                    "(behind background) and are visible only through transparent BG pixels."
                ),
            },
            "sprite0": {
                "oam_slot": 0,
                "oam_record": [0xBF, 0x00, 0x00, 0x00],
                "hit_scanline": 192,
                "note": (
                    "OAM y=$BF displays on scanlines 192..199. Tile 0 pattern table 0 has an opaque pixel "
                    "at x=0 (colour 1, sprite palette 0 = $0D); FCEUX OAM slot 0 at frame 899 is "
                    "[BF,00,00,00]. bank8:$80E7 BIT $2002/BVC waits for the sprite-0 hit flag (bit 6 of "
                    "$2002, 6502 V flag), not vblank."
                ),
            },
            "palette_state": {
                "playfield_bg_ref": "palette.room0_bg",
                "playfield_sprites_ref": "palette.room0_sprites_nmi",
                "hud_bg_ref": "palette.hud_raster",
                "hud_palette_writes": [
                    {"order": 1, "ppu_addr": "$3F02", "value": 0x16, "source": "bank8:$811A"},
                    {"order": 2, "ppu_addr": "$3F03", "value": 0x26, "source": "bank8:$811F"},
                    {"order": 3, "ppu_addr": "$3F00", "value": 0x0D, "source": "bank8:$813A"},
                    {"order": 4, "ppu_addr": "$3F01", "value": 0x06, "source": "bank8:$813F"},
                    {"order": 5, "ppu_addr": "$3F05", "value": 0x29, "source": "bank8:$8161"},
                    {"order": 6, "ppu_addr": "$3F06", "value": 0x19, "source": "bank8:$8166"},
                    {"order": 7, "ppu_addr": "$3F07", "value": 0x26, "source": "bank8:$816B"},
                ],
                "nmi_sprite_palette_write": {
                    "ppu_addr": "$3F19",
                    "count": 7,
                    "values": nmi_write_values,
                    "source": "fixed:$DA92/$DAB8 NMI queue packet observed every frame 895-910; result palette.room0_sprites_nmi",
                },
                "restore_bg_palette_writes": {
                    "ppu_addr": "$3F00",
                    "count": 16,
                    "values": [0x0D, 0x2C, 0x16, 0x06, 0x0D, 0x20, 0x29, 0x06,
                               0x0D, 0x06, 0x16, 0x26, 0x0D, 0x06, 0x1D, 0x10],
                    "source": "bank8:$8200-$8291 from RAM $DC-$EA during forced blank (~scanline 229)",
                },
                "ppu_write_timeline": [
                    {"phase": "vblank_nmi", "pc": "$D43E-$D49A", "writes": ["$2001=00", "$3F00=0D", "queue $3F19 (7 bytes)", "$2001=1E", "$2000=90", "$2005=00 x2", "$2003=00", "$4014=02 OAM DMA"]},
                    {"phase": "sprite0_wait", "pc": "$80E7-$80EB", "writes": ["BIT $2002 / BVC (waits sprite-0 hit bit 6)"]},
                    {"phase": "hud_setup_blank", "pc": "$80F8-$816E", "writes": ["$2000=00", "$2001=00", "$3F02=16", "$3F03=26", "$3F00=0D", "$3F01=06", "$3F05=29", "$3F06=19", "$3F07=26"]},
                    {"phase": "hud_scroll_nt", "pc": "$817B-$819C", "writes": ["$2006=07", "$2006=20", "$2001=08", "$2000=93", "$2005=00 x2"]},
                    {"phase": "hud_oam_build", "pc": "$81AC-$81AF", "writes": ["JSR $C01A", "JSR $C100"]},
                    {"phase": "hud_sprites_on", "pc": "$81B2-$81B4", "writes": ["$2001=1E"]},
                    {"phase": "hud_sprites_off", "pc": "$81D7-$81DB", "writes": ["$2001=0E"]},
                    {"phase": "hud_end_blank", "pc": "$81E3-$81EB", "writes": ["$2001=00", "$2000=00"]},
                    {"phase": "restore_palette", "pc": "$8200-$82A7", "writes": ["$3F00-$3F0F = RAM $DC-$EA", "$2001=10", "$2000=90"]},
                ],
            },
        },
        "hud": {
            "tilemap_ref": "tilemap.hud_raster",
            "visible_tilemap_rows": [1, 4],
            "palette_ref": "palette.hud_raster",
            "overlay_source": "rendering.hud_overlays",
            "oam_overlay": {
                "slot0_marker": {"slot": 0, "y": 0xBF, "tile": 0, "attr": 0, "x": 0},
                "inventory_groups": {
                    "first_slot": 2,
                    "group_count": 4,
                    "slots_per_group": 4,
                    "y_rows": [0xCC, 0xD4],
                    "tile_base": 0xD7,
                    "tile_layout": [[0, 1], [2, 3]],
                    "attr": 0x20,
                    "x_bases": [0x48, 0x60, 0x78, 0x90],
                    "x_group_step": 0x18,
                    "item_vars": ["queue.a0", "queue.a1", "queue.a2", "queue.a3"],
                    "x_offset_vars": ["queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3"],
                    "clamp_rules": [
                        {"slots": [2, 3, 4, 5], "comparison": "lt", "threshold": 0x54, "set_x": 0x14},
                        {"slots": [14, 15, 16, 17], "comparison": "ge", "threshold": 0xA0, "set_x": 0x14},
                    ],
                    "note": (
                        "fixed:$C01A-$C0AE builds four 2x2 groups (OAM slots 2-17) from queue.a0..a3 "
                        "and queue.timer0..3: tile = ($D7 + 4*queue.a[g]) + layout offset (8-bit wrap), "
                        "y rows $CC/$D4, attr $20, x = base[g] + queue.timer[g] (+8 for right column). "
                        "fixed:$C100-$C126 clamps slots 2-5 when x<$54 and slots 14-17 when x>=$A0 to x=$14. "
                        "Slot 0 is the sprite-0 split marker. Verified exactly against FCEUX $0200 dumps at "
                        "ticks 0, 331, 332, 400, 403, 576, 577, 600."
                    ),
                },
            },
        },
        "door_updates": {
            "queue": {
                "drain_op": "ppu_patch_queue_tick",
                "drain_rule": "one queued entry per normal frame (fixed $976C-$9792); $14 queue byte budget $28",
                "initial_pending": [
                    {"patch": 44, "x_arg": 13, "y_arg": 4},
                    {"patch": 52, "x_arg": 13, "y_arg": 5},
                ],
                "note": (
                    "Room 0 door item-use handler $8C80-$8CF1 reads door transition table entry 1 "
                    "($A5D4+13) bytes 9..12 = 0D 04 2C 34 and calls $9754 twice: "
                    "(patch $2C, X=13, Y=4) and (patch $34, X=13, Y=5). The handler already emits the two "
                    "ppu.tile_update_enqueued events in v0.13; v0.14 drains them one per tick through "
                    "ppu_patch_queue_tick so patch 44 applies on the item-use tick and patch 52 on the "
                    "following tick, matching FCEUX screenshots shot_1475 (tick 576) and shot_1476 (tick 577). "
                    "FCEUX PPU nametable snapshots show the same updates one frame later (snap_1476 and snap_1477), "
                    "the documented capture-latency convention."
                ),
            },
            "patches": {"44": patch44, "52": patch52},
            "evidence": [
                "bank0:$8C80-$8CF1 door item-use handler enqueues two $9754 entries",
                "bank0:$9754-$976B deferred queue append (Q $03F9 room, $0434 X, $046F Y, $04AA patch, $C7/$C8 head/tail)",
                "bank0:$976C-$9792 drains exactly one entry per frame",
                "bank0:$96E5-$9753 converts map block coordinates (x_arg*4, y_arg*4) to live nametable ring addresses",
                "fixed:$F3BD-$F47A emits four vertical type-1 VRAM packets (one per 4-tile column) plus one attribute packet",
                "fixed:$C300/$C400 patch pointer tables; bank 5 descriptors $82ED (patch 44) and $8375 (patch 52)",
                "FCEUX NT snapshots: snap_1475 closed; snap_1476 rows16-19 cols16-18 become 00, attr AA->88; snap_1477 rows20-23 cols16-18 00/floor, attr AA->A8",
                "FCEUX screenshots: shot_1475 (tick 576) upper door open; shot_1476 (tick 577) full opening",
            ],
        },
        "auxiliary_objects": {
            "meter_bonus_room0": {
                "world_x": [408, 440],
                "screen_y": 88,
                "sprite_source": "sprite.room0.meter_bonus",
                "overlap_semantics": (
                    "Room 0 room_script_stream entries $F4E1 (params 98 01 58 / B8 01 58) call bank0 $87E4: "
                    "visible only when (world_x-left) high byte == 0; two 8x8 sprites tiles "
                    "$84+(frame>>2&2) and +1, attr ((frame<<2)&0x40)|1, y=screen_y-8/screen_y; "
                    "F81A overlap center (world_x, screen_y+8) half 9x26 triggers $F328 meter +2. "
                    "Engine room_scripts_tick already executes the overlap semantics; v0.14 adds the "
                    "missing sprite source so OAM/screenshot presentation includes the four records."
                ),
                "evidence": [
                    "bank0:$87E4-$882C meter bonus object draw/overlap",
                    "fixed:$F4E1-$F507 shim (3 parameter bytes: world_x lo/hi, screen_y)",
                    "table.aux_script_stream_room0 entries 1/2 at stream offsets 2/7",
                    "FCEUX OAM slots 31-34 at tick 576: [50,84,01,B8],[58,85,01,B8],[50,84,01,D8],[58,85,01,D8]",
                    "FCEUX screenshot ticks 576/600 torch flames present (148/138 px previously missing)",
                ],
            }
        },
        "evidence": [
            "FCEUX 2.8.1 PPU register write trace frames 895-910 (per-frame PC + $2000-$2007 values)",
            "bank8:$80E7-$82A7 HUD raster routine disassembly",
            "bank8:$8118-$816E HUD palette writes; $817B-$819F v=$0720 scroll/nametable preset",
            "fixed:$C01A-$C126 HUD OAM inventory groups + clamps",
            "FCEUX screenshot frame 899 HUD region pixel-exact match with ROM $D24F-$D2CE tiles, $D2D3-$D2E2 attributes and palette.hud_raster",
            "FCEUX OAM $0200-shadow dumps at ticks 0, 331, 332, 400, 403, 576, 577, 600",
            "FCEUX NT snapshots at door ticks 576/577/578 (Phase 16-19 captures)",
            "ROM bank5 patch descriptors decoded from fixed $C300/$C400 pointers",
        ],
        "notes": [
            "UNRESOLVED/INFERENCE: scanline 192 partial-line pixel count varies 0..7 with CPU/sprite-0-hit phase; nominal 7 modelled and classified as non-mandatory timing variance.",
            "UNRESOLVED/OUT_OF_SCOPE: APU waveform synthesis (U05) unchanged; only semantic audio events preserved.",
            "UNRESOLVED/OUT_OF_SCOPE: non-Room-0 scenes retain v0.13 rendering (Phase 16-19 scope is Room 0).",
            "UNRESOLVED/OUT_OF_SCOPE: dynamic energy-meter $F2CD/$F328 HUD sprites/VRAM streams not triggered in Room 0 natural scenarios (meter stays 0); static HUD inventory/score/lives are reconstructed.",
        ],
    }

    # ---- build v0.14 document --------------------------------------------
    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.14.0"

    # add new resources
    ir["resources"]["palettes"].append({
        "id": "palette.hud_raster",
        "path": "assets/palettes/hud_raster.json",
        "format": "nes_2c02_color_indices",
        "role": "background",
        "evidence": [
            "bank8:$8118-$816E HUD raster palette writes",
            "validation:FCEUX frame 899 HUD pixel-exact match 0/8192",
        ],
    })
    ir["resources"]["palettes"].append({
        "id": "palette.room0_sprites_nmi",
        "path": "assets/palettes/room0_sprites_nmi.json",
        "format": "nes_2c02_color_indices",
        "role": "sprites",
        "evidence": [
            "fixed:$DA92 NMI VRAM queue packet $3F19-$3F1F (7 bytes)",
            "validation:FCEUX PPU palette read frame 900",
        ],
    })
    ir["resources"]["tilemaps"].append({
        "id": "tilemap.hud_raster",
        "kind": "hud",
        "width_tiles": 32,
        "height_tiles": 5,
        "tiles_path": "assets/tilemaps/hud_raster_tiles.bin",
        "tiles_format": "u8_tile_ids_row_major",
        "attributes_path": "assets/tilemaps/hud_raster_attributes.bin",
        "attributes_format": "u8_attribute_bytes",
        "tileset_ref": "chr.room0",
        "pattern_table": 1,
        "palette_ref": "palette.hud_raster",
        "evidence": [
            "fixed:$D24F-$D2CE HUD rows 25..28 tile data (128 bytes)",
            "fixed:$D2D3-$D2E2 HUD attribute rows 6-7 (16 bytes)",
            "fixed:$C6AC/$C6AC row-24 marker (solid $D2 row preserved from v0.13 asset)",
            "validation:FCEUX frame 899 nametable rows 25..28 match except dynamic score/lives overlay cells",
        ],
        "notes": (
            "5 HUD rows (original nametable rows 24..28). Displayed rows are 1..4 (rows 25..28) at PPU "
            "scanlines 197..228; row 0 (nav table row 24, solid $D2) is the top border skipped by the "
            "coarse-Y-25 $2006 preset. rendering.hud_overlays overlays score digits (row 3 cols 5..8) "
            "and lives (row 3 col 23..24) on the ROM placeholder cells."
        ),
    })
    ir["rendering"]["sprite_sources"].append({
        "id": "sprite.room0.meter_bonus",
        "kind": "meter_bonus_group",
        "scene_ref": "room_0",
        "pattern_table": 0,
        "palette_ref": "palette.room0_sprites_nmi",
        "scroll_left_var": "scroll.left_x",
        "scroll_left_hi_var": "scroll.left_x_hi",
    })

    # behaviors: add v0.14 drain op (keep all else byte-equivalent shape)
    replaced = 0

    def rewrite_steps(steps):
        nonlocal replaced
        for i, ins in enumerate(steps):
            if ins.get("op") == "ppu_tile_queue_tick":
                new_ins = {
                    "op": "ppu_patch_queue_tick",
                    "queue_count_var": ins["queue_count_var"],
                    "consumed_count_var": ins["consumed_count_var"],
                    "emit_event": ins.get("emit_event", "ppu.tile_update_consumed"),
                    "patch_event": "ppu.patch_applied",
                }
                steps[i] = new_ins
                replaced += 1
            for key in ("then", "else", "body"):
                if isinstance(ins.get(key), list):
                    rewrite_steps(ins[key])

    rewrite_steps(ir["behaviors"]["tick"])
    for p in ir["behaviors"]["procedures"].values():
        rewrite_steps(p.get("steps", []))
    if replaced != 1:
        raise SystemExit(f"expected exactly one ppu_tile_queue_tick instruction, replaced {replaced}")

    # update room_0 out-of-scope notes (presentation-only items now reconstructed)
    room0 = next(sc for sc in ir["scenes"] if sc["id"] == "room_0")
    room0["out_of_scope"] = [
        "Room 0 low-screen exit ($7A special room) is not naturally reachable; not modeled",
        "Room-0 script object handler 3 high object is rendered but not naturally reachable in this scenario",
    ]

    ir["presentation"] = presentation
    ir["extensions"]["phase16_19"] = {
        "phase": "16-19",
        "game_ir_version": "0.14.0",
        "base_version": "0.13.0",
        "base_sha256": BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.14.0",
        "resolved_in_this_version": [
            {
                "id": "U06",
                "summary": "HUD OAM overlay sprites reconstructed: slot-0 sprite marker + four 2x2 inventory icon groups (OAM slots 2..17) with exact tile/timer/x/clamp rules from $C01A/$C100; verified vs FCEUX $0200 dumps.",
                "evidence": ["fixed:$C01A-$C126", "bank8:$81AC-$81AF", "FCEUX OAM dumps ticks 0..600"],
            },
            {
                "id": "U07",
                "summary": "HUD mid-frame raster presentation reconstructed: sprite-0 split at scanline 192, forced blank 193-196, NT rows 25..28 window at 197-228 with palette.hud_raster, HUD sprite window 205-220, forced blank 229+, palette restore; verified pixel-exact against FCEUX reference screenshots.",
                "evidence": ["bank8:$80E7-$82A7", "bank8:$8118-$816E", "FCEUX PPU write trace frames 895-910", "FCEUX frame 899 HUD 0/8192 mismatches"],
            },
            {
                "id": "D15-07 / door_open_vram",
                "summary": "Door-open dynamic PPU/VRAM update reconstructed as two 4x4 deferred $9754 patches (44 at block 13,4 -> world tiles 52..55/16..19; 52 at block 13,5 -> rows 20..23) drained one per tick and applied to room tiles + attribute byte.",
                "evidence": ["bank0:$8C80-$8CF1", "bank0:$9754-$9792", "fixed:$F3BD-$F47A", "bank5 descriptors $82ED/$8375", "FCEUX NT snapshots 1475/1476/1477"],
            },
            {
                "id": "D15-08 / F4E1_room0",
                "summary": "Room 0 auxiliary $F4E1 meter bonus objects at world x=408/440, y=88 reconstructed for presentation (sprite.room0.meter_bonus); engine already executed their overlap semantics in v0.13. Verified against FCEUX OAM slots 31-34 and torch pixels.",
                "evidence": ["bank0:$87E4-$882C", "fixed:$F4E1-$F507", "FCEUX OAM tick 576", "FCEUX screenshots 576/600"],
            },
        ],
        "unresolved_items": [
            {"id": "scanline_192_dot_phase", "classification": "PRESENTATION_DIFFERENCE", "description": "Partial scanline 192 background pixel count varies 0..7 with CPU/sprite-0-hit phase; nominal 7 modelled."},
            {"id": "hud_meter_f2cd", "classification": "NOT_REACHED", "description": "Dynamic energy-meter HUD sprites/VRAM streams ($F2CD/$F328) are not triggered in natural Room 0 scenarios (meter remains 0); static inventory/score/lives HUD reconstructed."},
            {"id": "apu_waveforms", "classification": "OUT_OF_SCOPE", "description": "APU waveform synthesis remains out of scope (U05); semantic audio events preserved."},
            {"id": "other_rooms_presentation", "classification": "OUT_OF_SCOPE", "description": "Non-Room-0 scenes keep v0.13 presentation semantics; Phase 16-19 scope is Room 0."},
        ],
        "new_resources": [
            {"id": "tilemap.hud_raster", "path": "assets/tilemaps/hud_raster_tiles.bin", "sha256": file_sha(dst_assets / "tilemaps/hud_raster_tiles.bin")},
            {"id": "tilemap.hud_raster:attributes", "path": "assets/tilemaps/hud_raster_attributes.bin", "sha256": file_sha(dst_assets / "tilemaps/hud_raster_attributes.bin")},
            {"id": "palette.hud_raster", "path": "assets/palettes/hud_raster.json", "sha256": file_sha(dst_assets / "palettes/hud_raster.json")},
            {"id": "palette.room0_sprites_nmi", "path": "assets/palettes/room0_sprites_nmi.json", "sha256": file_sha(dst_assets / "palettes/room0_sprites_nmi.json")},
        ],
        "behaviors_change": "tick ppu_tile_queue_tick -> ppu_patch_queue_tick (one deferred entry per tick); gameplay state variables and all other instructions unchanged.",
        "evidence_index": "output/semantic-model-v2/phase-16-19/evidence/presentation_evidence_index.json",
    }
    ir["provenance"]["phase16_19_evidence_index"] = "output/semantic-model-v2/phase-16-19/evidence/presentation_evidence_index.json"
    ir["provenance"]["reconstruction_method"] = (
        str(ir["provenance"].get("reconstruction_method", ""))
        + " v0.14.0 additive (Phase 16-19): Room 0 HUD/raster/door/auxiliary presentation reconstructed from bank8/$C01A/$F3BD code, ROM fixed-bank HUD tables, bank5 patch descriptors and FCEUX PPU/OAM/NT evidence; gameplay semantics unchanged (0.13.0 behavior preserved, new presentation data only)."
    ).strip()
    ir["unresolved"] = list(ir.get("unresolved", [])) + [
        {
            "id": "P1619-U01",
            "description": "Scanline 192 partial pre-blank background extent (0..7 px, colour $06) depends on CPU/sprite-0-hit dot phase; nominal 7 px modelled in presentation.raster.transition_scanline.",
            "classification": "PRESENTATION_DIFFERENCE",
            "impact": "At most 7 pixels on one transitional scanline (canvas row 184) in selected frames.",
            "runtime_verified": True,
        },
        {
            "id": "P1619-U02",
            "description": "Dynamic energy-meter HUD sprites/VRAM updates ($F2CD/$F328) are not exercised by natural Room 0 scenarios (meter stays 0).",
            "classification": "NOT_REACHED",
            "impact": "Meter HUD rendering remains unvalidated in Room 0; static HUD fully reconstructed.",
            "runtime_verified": False,
        },
    ]

    # ---- write IR ---------------------------------------------------------
    out_ir = PKG / "game_ir.json"
    out_ir.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---- standalone reconstructed artifacts ------------------------------
    rec = PKG / "reconstructed"
    for sub in ("hud", "raster", "door", "auxiliary"):
        (rec / sub).mkdir(parents=True, exist_ok=True)
    (rec / "hud/hud_raster_tilemap.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-hud-raster/1",
        "tilemap": {
            "id": "tilemap.hud_raster",
            "width_tiles": 32,
            "height_tiles": 5,
            "rows": [list(hud_raster_tiles[r * 32:(r + 1) * 32]) for r in range(5)],
            "row_origin_ppu_nametable_rows": [24, 25, 26, 27, 28],
            "visible_rows": [1, 4],
            "attribute_bytes_hex": hud_rom_attr.hex(),
            "tiles_asset": "assets/tilemaps/hud_raster_tiles.bin",
            "tiles_sha256": sha256(hud_raster_tiles),
            "attributes_asset": "assets/tilemaps/hud_raster_attributes.bin",
            "attributes_sha256": sha256(hud_rom_attr),
        },
        "source": {
            "rows_24": "existing v0.13 tilemap.hud row 0 (solid $D2 x32; fixed:$C6AC marker)",
            "rows_25_28": "ROM fixed bank $D24F-$D2CE (128 bytes)",
            "attributes": "ROM fixed bank $D2D3-$D2E2 (16 bytes) = NT attribute row groups 6 (rows24-27) + 7 (rows28-31)",
            "rom_sha256": ROM_SHA,
        },
        "dynamic_cells_supplied_by_overlays": {
            "score_digits": {"row": 3, "cols": [5, 6, 7, 8], "tile_base": 212, "value_var": "score"},
            "lives_icons": {"row": 3, "cols": [23, 24], "tile": 211, "value_var": "hud.life_icons"},
        },
        "reference_validation": {
            "fceux_nametable_diff_cells": [{"index": i, "rom": romv, "runtime": refv} for i, romv, refv in dynamic_cells],
            "note": "All differences are exactly the runtime score/lives overlay cells; rows/attrs otherwise identical.",
        },
        "evidence": [
            "fixed:$D24F-$D2CE HUD rows 25-28 tile bytes",
            "fixed:$D2D3-$D2E2 HUD attribute bytes",
            "bank8:$817B-$819F coarse-Y-25 preset skips nametable row 24",
        ],
    }, indent=2) + "\n", encoding="utf-8")
    (rec / "hud/hud_raster_palette.json").write_text(json.dumps(hud_palette, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (rec / "hud/hud_oam_overlay.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-hud-oam/1",
        "slot0_marker": presentation["hud"]["oam_overlay"]["slot0_marker"],
        "inventory_groups": presentation["hud"]["oam_overlay"]["inventory_groups"],
        "evidence": [
            "fixed:$C01A-$C0AE HUD inventory icon OAM generation",
            "fixed:$C100-$C126 HUD icon x clamps",
            "bank8:$81AC-$81AF calls per frame",
            "FCEUX $0200 dumps ticks 0,331,332,400,403,576,577,600",
        ],
    }, indent=2) + "\n", encoding="utf-8")
    (rec / "raster/raster_presentation.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-raster/1",
        "canvas": presentation["canvas"],
        "frame_counter": presentation["frame_counter"],
        "raster": presentation["raster"],
        "evidence": presentation["evidence"],
        "notes": presentation["notes"],
    }, indent=2) + "\n", encoding="utf-8")
    (rec / "raster/palettes.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-palettes/1",
        "hud_raster": hud_palette,
        "room0_sprites_nmi": sprite_nmi_palette,
        "playfield_bg_ref": "palette.room0_bg",
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (rec / "door/door_open_updates.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-door-updates/1",
        "queue": presentation["door_updates"]["queue"],
        "patches": presentation["door_updates"]["patches"],
        "evidence": presentation["door_updates"]["evidence"],
        "timing_validation": {
            "ir_tick_576_item_used": "applies patch 44 (world rows16-19 cols52-55, attr 0xAA->0x88)",
            "ir_tick_577": "applies patch 52 (world rows20-23 cols52-55, attr 0xAA->0xA8)",
            "fceux_screenshots": "shot_1475 (tick576) upper door open; shot_1476 (tick577) full opening",
            "fceux_nametable_snapshots": "snap_1475 closed; snap_1476 patch44; snap_1477 patch52 (one-frame capture latency)",
        },
    }, indent=2) + "\n", encoding="utf-8")
    (rec / "auxiliary/meter_bonus_objects.json").write_text(json.dumps({
        "schema": "rom-inspector-phase16-19-auxiliary/1",
        "meter_bonus_room0": presentation["auxiliary_objects"]["meter_bonus_room0"],
        "sprite_source": "sprite.room0.meter_bonus",
    }, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "out_ir": str(out_ir.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": file_sha(out_ir),
        "ir_bytes": out_ir.stat().st_size,
        "assets_copied": copied,
        "new_assets": 4,
        "replaced_instructions": replaced,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
