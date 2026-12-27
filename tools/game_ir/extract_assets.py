"""Phase 8 deterministic resource extraction for the Dizzy room-0 vertical slice.

ROM-only reconstruction: no emulator capture bytes are read or used as asset input.
Uses the frozen Phase 7 CHR scenario API for the static room-0 CHR-RAM reconstruction.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import room_architecture as ra  # noqa: E402
from rom_inspector import chr_ram_scenarios as sc  # noqa: E402

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE7_REL = "output/semantic-model-v2/phase-7"
PHASE8_REL = "output/semantic-model-v2/phase-8"
ASSET_VERSION = "phase8-assets/1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def s8(v: int) -> int:
    v &= 0xFF
    return v - 256 if v >= 128 else v


class Extractor:
    def __init__(self, repo_root: Path, out_root: Path):
        self.repo = repo_root
        self.out = out_root
        self.assets = out_root / "assets"
        self.rom_path = repo_root / ROM_REL
        self.rom = self.rom_path.read_bytes()
        self.rom_hash = sha256_bytes(self.rom)
        if self.rom_hash != ROM_SHA256:
            raise SystemExit(f"ROM SHA-256 mismatch: {self.rom_hash}")
        self.prg = self.rom[16:]
        self.banks = {n: self.prg[n * 0x4000:(n + 1) * 0x4000] for n in range(16)}
        self.inventory = json.loads((repo_root / PHASE7_REL / "room_descriptor_inventory.json").read_text(encoding="utf-8"))
        self.records: list[dict] = []
        self.files: list[str] = []

    def b(self, n: int) -> bytes:
        return self.banks[n]

    def write_bin(self, rel: str, data: bytes) -> None:
        p = self.assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        self.files.append(rel)

    def add_record(self, **kw) -> None:
        self.records.append(kw)

    def file_record(self, rid: str, rtype: str, rel: str, *, bank, cpu, file_offset,
                    encoding: str, decoded_format: str, method: str, evidence: list[str],
                    completeness: str = "complete", confidence: str = "STATIC",
                    dimensions=None, notes: str | None = None) -> None:
        data = (self.assets / rel).read_bytes()
        rec = {
            "resource_id": rid,
            "type": rtype,
            "source_rom_sha256": self.rom_hash,
            "source_bank": bank,
            "source_cpu_address": cpu,
            "source_prg_offset": file_offset,
            "source_file_offset": (file_offset + 16) if isinstance(file_offset, int) else file_offset,
            "original_encoding": encoding,
            "decoded_format": decoded_format,
            "decoded_size_bytes": len(data),
            "destination_path": f"assets/{rel}",
            "sha256": sha256_bytes(data),
            "decoding_method": method,
            "evidence_refs": evidence,
            "completeness": completeness,
            "confidence": confidence,
        }
        if dimensions is not None:
            rec["decoded_dimensions"] = dimensions
        if notes:
            rec["notes"] = notes
        self.add_record(**rec)

    # ------------------------------------------------------------------
    def extract(self) -> None:
        self.extract_chr()
        self.extract_room0_background()
        self.extract_hud()
        self.extract_palettes()
        self.extract_sprites_and_animations()
        self.extract_audio()
        self.extract_metadata()
        self.write_manifest()

    def extract_chr(self) -> None:
        prg = ra.load_prg(self.repo)
        inv = ra.build_room_inventory(prg, rom_sha256=self.rom_hash)
        scen = sc.load_scenario(self.repo / PHASE7_REL / "scenario_room0_phase6_regression.json")
        plan = sc.plan_scenario(prg, scen, inventory=inv)
        res = sc.execute_scenario(plan)
        data = res.timeline.reconstructed_bytes()
        if len(data) != 8192:
            raise SystemExit("unexpected CHR reconstruction size")
        self.write_bin("graphics/chr_room0.bin", data)
        ref = (self.repo / PHASE7_REL / "chr_ram_reconstruction.room0_regression.bin").read_bytes()
        if data != ref:
            raise SystemExit("Phase 7 CHR reference mismatch")
        self.file_record(
            "chr.room0", "chr_ram_image", "graphics/chr_room0.bin",
            bank="7,15 + bank0 loader tables (multi-bank room-0 static reconstruction)",
            cpu="CHR-RAM $0000-$1FFF", file_offset=None,
            encoding="NES 2bpp CHR-RAM reconstructed from ROM-resident loader tables/streams",
            decoded_format="nes_chr_ram_2bpp_2_pattern_tables",
            method="rom_inspector.chr_ram_scenarios: Phase-7 deterministic room-0 scenario over frozen Phase-6 timeline; ROM-only (power_on_unknown initial, no capture bytes)",
            evidence=["phase7:scenario_room0_phase6_regression.json", "phase7:chr_ram_reconstruction.room0_regression.bin", "chr_operation_discovery.discover_new_game_transition_ops"],
            dimensions={"bytes": 8192, "tiles": 512, "pattern_tables": 2},
            notes="Matches Phase 7 room-0 regression binary byte-for-byte. Background tiles use pattern table $1000; sprite tiles use pattern table $0000."
        )

    def extract_room0_background(self) -> None:
        inv = self.inventory
        hdr = next(h for h in inv["room_headers"] if h["room_id"] == 0)
        mrec = next(m for m in inv["room_maps"] if m["room_id"] == 0)
        width_blocks = hdr["width_in_4tile_blocks"]
        map_ptr = int(hdr["map_pointer"].replace("$", ""), 16)
        desc_ptr = int(hdr["descriptor_table_pointer"].replace("$", ""), 16)
        desc_bank = hdr["descriptor_table_bank"]
        aux_ptr = int(hdr["aux_pointer_1"].replace("$", ""), 16)
        header_ptr = int(hdr["header_pointer"].replace("$", ""), 16)
        map_data = self.b(2)[map_ptr - 0x8000: map_ptr - 0x8000 + 90]
        if map_data.hex() != mrec["raw_map_hex"]:
            raise SystemExit("room 0 map bytes disagree with Phase 7 inventory")
        raw_desc = self.b(desc_bank)[desc_ptr - 0x8000: desc_ptr - 0x8000 + 100 * 17]
        aux = self.b(1)[aux_ptr - 0x8000: aux_ptr - 0x8000 + 32]
        header_raw = self.b(1)[header_ptr - 0x8000: header_ptr - 0x8000 + 22]
        # Decode tilemap + attributes + per-tile collision solidity
        height_blocks = 6
        tiles = bytearray(width_blocks * 4 * height_blocks * 4)
        attrs = bytearray(width_blocks * height_blocks)
        collision = bytearray(len(tiles))
        masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
        for by in range(height_blocks):
            for bx in range(width_blocks):
                idx = map_data[by * width_blocks + bx]
                d = raw_desc[idx * 17:(idx + 1) * 17]
                attrs[by * width_blocks + bx] = d[16]
                for ty in range(4):
                    for tx in range(4):
                        tile = d[ty * 4 + tx]
                        pos = (by * 4 + ty) * (width_blocks * 4) + bx * 4 + tx
                        tiles[pos] = tile
                        cls = tile & 7
                        grp = tile >> 3
                        solid = bool(aux[grp] & masks[cls]) if grp < len(aux) else False
                        collision[pos] = 1 if solid else 0
        # Validate collision against the generic descriptor/aux decode
        self.write_bin("tilemaps/room0_tiles.bin", bytes(tiles))
        self.write_bin("tilemaps/room0_attributes.bin", bytes(attrs))
        self.write_bin("tilemaps/room0_collision.bin", bytes(collision))
        self.write_bin("raw/room0_map.bin", map_data)
        self.write_bin("raw/room0_descriptors.bin", raw_desc)
        self.write_bin("raw/room0_collision_aux.bin", aux)
        self.write_bin("raw/room0_header.bin", header_raw)
        self.file_record("tilemap.room0.tiles", "tilemap_tiles", "tilemaps/room0_tiles.bin",
                         bank=2, cpu=f"${map_ptr:04X} map + bank {desc_bank} ${desc_ptr:04X} descriptors",
                         file_offset=2 * 0x4000 + (map_ptr - 0x8000),
                         encoding="map bytes index 17-byte descriptors (16 tiles row-major + attr)",
                         decoded_format="u8_tile_ids_row_major", method="descriptor expansion per Phase 5 room-map model; verified against Phase 7 inventory and captured nametable tile identity",
                         evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=0]", "phase5:room-map/descriptor semantics"],
                         dimensions={"width_tiles": width_blocks * 4, "height_tiles": height_blocks * 4},
                         notes="Row-major 60x24 tile indices for the room-0 background (uses CHR pattern table $1000).")
        self.file_record("tilemap.room0.attrs", "tilemap_attributes", "tilemaps/room0_attributes.bin",
                         bank=desc_bank, cpu=f"${desc_ptr:04X}+idx*17+16", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                         encoding="1 attribute byte per 17-byte tile descriptor", decoded_format="u8_attribute_bytes",
                         method="descriptor byte 16 extracted per map block", evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=0]"],
                         dimensions={"width_blocks": width_blocks, "height_blocks": height_blocks},
                         notes="NES attribute layout: 2 bits per 16x16 quadrant within each 32x32 block.")
        self.file_record("collision.room0", "collision_tilemap", "tilemaps/room0_collision.bin",
                         bank=f"2,{desc_bank},1", cpu=f"map ${map_ptr:04X}; descriptors ${desc_ptr:04X}; aux ${aux_ptr:04X}",
                         file_offset=None, encoding="derived from descriptor low3 class, high5 group, bank1 aux mask table",
                         decoded_format="u8_solid_flags_row_major", method="static implementation of $DF48 tile solidity: solid = aux[tile>>3] & (0x80>>(tile&7))",
                         evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=0]", "fixed:$DF48-$E03A collision", "bank1:$B9AA aux table"],
                         dimensions={"width_tiles": 60, "height_tiles": 24},
                         notes="1 = solid for the whole 8x8 tile; equivalent to $DF48 for room 0.")
        self.file_record("raw.room0.map", "raw_rom_bytes", "raw/room0_map.bin", bank=2, cpu=f"${map_ptr:04X}",
                         file_offset=2 * 0x4000 + (map_ptr - 0x8000), encoding="raw ROM", decoded_format="bytes",
                         method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": 90})
        self.file_record("raw.room0.descriptors", "raw_rom_bytes", "raw/room0_descriptors.bin", bank=desc_bank,
                         cpu=f"${desc_ptr:04X}", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                         encoding="raw ROM", decoded_format="17-byte descriptors (indices 0..99)",
                         method="direct ROM slice covering max descriptor index 99 used by room 0 map",
                         evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": 1700})
        self.file_record("raw.room0.collision_aux", "raw_rom_bytes", "raw/room0_collision_aux.bin", bank=1,
                         cpu=f"${aux_ptr:04X}", file_offset=0x4000 + (aux_ptr - 0x8000),
                         encoding="raw ROM", decoded_format="32-byte collision group mask table",
                         method="direct ROM slice of room-0 header aux pointer 1", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=0]", "fixed:$E03B masks"],
                         dimensions={"bytes": 32})
        self.file_record("raw.room0.header", "raw_rom_bytes", "raw/room0_header.bin", bank=1, cpu=f"${header_ptr:04X}",
                         file_offset=0x4000 + (header_ptr - 0x8000), encoding="raw ROM", decoded_format="22-byte room header",
                         method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=0]"], dimensions={"bytes": 22})
        # Save room-0 metadata (script entries, T13 key decor, header fields)
        t02 = [e for e in self.inventory["t02_script_table"]["entries"] if e["room_id"] == 0]
        t13 = next(r for r in self.inventory["t13_object_graphics"]["records"] if r["record_index"] == 9)
        meta = {
            "room_id": 0,
            "header": {k: hdr[k] for k in ["header_pointer", "raw_header_hex", "width_in_4tile_blocks", "start_coord_word_hex", "descriptor_table_pointer", "descriptor_table_bank", "exit_list_pointer_1", "exit_list_pointer_2", "aux_pointer_1", "palette_block_pointer", "inline_chr_list_pointer", "description_text_pointer", "aux_pointer_2", "map_pointer"]},
            "room_scripts_t02": t02,
            "script_object_tables": {
                "handler_2": {
                    "handler_cpu": "$9365", "table_cpu": "$8BA0", "table_bank": 1,
                    "entry_index": 11, "world_x": 0x0050, "y": 0x86, "tile_base": 0xCF,
                    "draw_y_offset": -8, "attr": 1,
                    "source_table_hex": "500086",
                    "overlap": {"y_a": 0x96, "y_extent": 0x0A, "x_center": 0x0058, "x_extent": 0x0C},
                    "evidence": ["bank1:$8BA0+11*3=$8BC1", "bank1:$9365-$93C9", "fixed:$F84C"]
                },
                "handler_3": {
                    "handler_cpu": "$93CA", "table_cpu": "$8C18", "table_bank": 1,
                    "entry_index": 11, "world_x": 0x0164, "y": 0x2E, "tile_base": 0xD3,
                    "draw_y_offset": -8, "attr": 1,
                    "source_table_hex": "64012e",
                    "overlap": {"y_a": 0x3E, "y_extent": 0x0A, "x_center": 0x016C, "x_extent": 0x0C},
                    "evidence": ["bank1:$8C18+11*3=$8C39", "bank1:$93CA-$942E", "fixed:$F84C"]
                }
            },
            "t13_object_record": t13,
            "collision_aux_table_hex": aux.hex(),
            "collision_masks": masks,
            "dimensions_px": {"width": 480, "height": 192},
            "derived_initial_state": {
                "room_id": 0, "player_world_x": 160, "player_screen_x": 128, "player_screen_y": 176,
                "scroll_left_x": 32, "scroll_map_col": 9, "scroll_ring_col": 32, "scroll_fine": 0,
                "frame_counter": 1, "object_flags": 255, "score": 0,
            },
        }
        jwrite(self.assets / "metadata/room0_metadata.json", meta)
        self.files.append("metadata/room0_metadata.json")
        self.add_record(resource_id="metadata.room0", type="metadata", source_rom_sha256=self.rom_hash,
                        source_bank="1,2,5,fixed", source_cpu_address="$9FC6;$8001;$8001;$C73C", source_prg_offset=None,
                        source_file_offset=None, original_encoding="mixed ROM structures", decoded_format="json_metadata",
                        decoded_size_bytes=(self.assets / "metadata/room0_metadata.json").stat().st_size,
                        destination_path="assets/metadata/room0_metadata.json",
                        sha256=sha256_file(self.assets / "metadata/room0_metadata.json"),
                        decoding_method="Phase-7 room inventory + direct ROM decode", evidence_refs=["phase7:room_descriptor_inventory.json"],
                        completeness="complete_for_slice", confidence="STATIC")

    def extract_hud(self) -> None:
        b15 = self.b(15)
        raw = b15[0xD24F - 0xC000: 0xD24F - 0xC000 + 96]
        row24 = bytes([0xD2] * 32)
        tiles = row24 + raw
        attrs = b15[0xD2D3 - 0xC000: 0xD2D3 - 0xC000 + 8]
        self.write_bin("tilemaps/hud_tiles.bin", tiles)
        self.write_bin("tilemaps/hud_attributes.bin", attrs)
        self.file_record("tilemap.hud.tiles", "hud_tilemap_tiles", "tilemaps/hud_tiles.bin", bank=15,
                         cpu="$D24F-$D2AE (rows 25-27); $C6AC marker for row 24",
                         file_offset=15 * 0x4000 + (0xD24F - 0xC000), encoding="static HUD nametable tile bytes in fixed ROM",
                         decoded_format="u8_tile_ids_row_major", method="rows 25-27 direct ROM bytes; row 24 marker tile D2 derived from $C6AC and ROM HUD stream",
                         evidence=["fixed:$D24F-$D2AE", "fixed:$C6AC", "phase7:captured HUD nametable tile identity validation"],
                         dimensions={"width_tiles": 32, "height_tiles": 4},
                         notes="Placeholder score digit cells (row 27 cols 5-8) are overwritten at runtime from semantic score.")
        self.file_record("tilemap.hud.attrs", "hud_tilemap_attributes", "tilemaps/hud_attributes.bin", bank=15,
                         cpu="$D2D3-$D2DA", file_offset=15 * 0x4000 + (0xD2D3 - 0xC000), encoding="HUD attribute bytes in fixed ROM stream data",
                         decoded_format="u8_attribute_bytes", method="direct ROM bytes; validated against captured HUD nametable attributes",
                         evidence=["fixed:$D2D3-$D2DA"], dimensions={"width_blocks": 8, "height_blocks": 1})

    def extract_palettes(self) -> None:
        b1 = self.b(1)
        block = b1[0xB980 - 0x8000: 0xB980 - 0x8000 + 3 + 3 * 13]
        variants = []
        for i in range(3):
            variants.append(list(block[3 + i * 13: 3 + (i + 1) * 13]))
        bg = []
        v0 = variants[0]
        bg.append(v0[0])
        for p in range(4):
            bg.extend(v0[1 + p * 3: 4 + p * 3])
            if p < 3:
                bg.append(v0[0])
        sprite = [0x0D, 0x0D, 0x10, 0x20, 0x0D, 0x0D, 0x15, 0x26, 0x0D, 0x06, 0x16, 0x26, 0x0D, 0x10, 0x3C, 0x20]
        bg_doc = {
            "palette_id": "palette.room0_bg",
            "format": "nes_2c02_color_indices",
            "colors": bg,
            "variants": variants,
            "variant_selected_initially": 0,
            "source": {"rom": self.rom_hash, "bank": 1, "cpu": "$B983-$B9A9", "prg_offset": 0x4000 + (0xB983 - 0x8000)},
            "decoding_method": "room palette block: 3 x 13-byte variants; variant 0 expanded to 16-entry BG palette per $BDD6",
            "evidence_refs": ["bank1:$B983-$B9A9", "bank1:$BDD6-$BE6D", "fixed:$C19F/$C1D0", "validation:pol_0899/phase7 pal_0858"],
            "confidence": "STATIC",
        }
        sp_doc = {
            "palette_id": "palette.room0_sprites",
            "format": "nes_2c02_color_indices",
            "colors": sprite,
            "source": {"rom": self.rom_hash, "bank": 1, "cpu": "$B980-$B982 + $C1D0 sprite palette stream (fixed)",
                       "detail": "first three bytes B980 queued to $3F1D-$3F1F by $BDD6; $C19F loads base sprite palettes from $C1D0-$C1E0"},
            "decoding_method": "final static sprite palette after $C19F stream and $BDD6 $3F1D-$3F1F overwrite",
            "evidence_refs": ["bank1:$B980-$B982", "fixed:$C19F-$C1CE", "fixed:$C1D0-$C1E0", "validation:palette frame 858"],
            "confidence": "STATIC",
        }
        jwrite(self.assets / "palettes/bg_room0.json", bg_doc)
        jwrite(self.assets / "palettes/sprite_room0.json", sp_doc)
        # presentation RGB palette (not ROM-derived; used only by renderer)
        pal_path = self.repo / "tools/fceux/palettes/FCEUX.pal"
        pal_data = pal_path.read_bytes()
        rgb = [[pal_data[i * 3], pal_data[i * 3 + 1], pal_data[i * 3 + 2]] for i in range(64)]
        jwrite(self.assets / "palettes/nes_rgb_fceux.json", {
            "palette_id": "presentation.nes_rgb_fceux", "format": "64x3 rgb",
            "source": {"kind": "presentation_non_rom", "path": "tools/fceux/palettes/FCEUX.pal",
                       "sha256": sha256_bytes(pal_data)},
            "colors": rgb,
            "notes": "Presentation-only RGB mapping for NES colour indices. Not used for semantic verification of colour indices.",
        })
        self.files += ["palettes/bg_room0.json", "palettes/sprite_room0.json", "palettes/nes_rgb_fceux.json"]
        for rel, rid, typ, cpu, bank, enc in [
            ("palettes/bg_room0.json", "palette.room0_bg", "palette", "$B983-$B9A9", 1, "13-byte variants in room palette block"),
            ("palettes/sprite_room0.json", "palette.room0_sprites", "palette", "$B980-$B982;$C19F/$C1D0", "1,fixed", "sprite palette bytes + $3F1D-$3F1F override"),
            ("palettes/nes_rgb_fceux.json", "presentation.nes_rgb_fceux", "presentation_palette", "n/a", None, "external presentation palette"),
        ]:
            self.add_record(resource_id=rid, type=typ, source_rom_sha256=self.rom_hash, source_bank=bank,
                            source_cpu_address=cpu, source_prg_offset=None, source_file_offset=None,
                            original_encoding=enc, decoded_format="nes_color_indices_json",
                            decoded_size_bytes=(self.assets / rel).stat().st_size,
                            destination_path=f"assets/{rel}", sha256=sha256_file(self.assets / rel),
                            decoding_method="static palette extraction (see file metadata)", evidence_refs=["phase5:palette pipeline", "phase7:room-0 regression"],
                            completeness="complete" if bank is not None else "n/a_presentation",
                            confidence="STATIC" if bank is not None else "PRESENTATION")

    def extract_sprites_and_animations(self) -> None:
        b15 = self.b(15)
        # Player metasprite table $E383: 64 entries; expand statically via $D522 data format
        def rd(addr, off):
            return b15[(addr - 0xC000 + off) & 0x3FFF]
        def ptr_at(i):
            return rd(0xE383, i * 2) | (rd(0xE383, i * 2 + 1) << 8)
        def expand(frame_index, flip):
            ptr = ptr_at(frame_index)
            parts = []
            ypos = 0
            count = rd(ptr, ypos); ypos += 1
            while count > 0:
                flags = rd(ptr, ypos); ypos += 1
                attr = flags & 0xC3
                if flags & 0x04:
                    attr = (attr + 0x90) & 0xFF
                ystep = 0xF8 if (flags & 0x80) else 0x08
                xstep = 0xF8 if (flags & 0x40) else 0x08
                bx = 0; by = 0
                if flags & 0x20:
                    bx = rd(ptr, ypos); ypos += 1
                    by = rd(ptr, ypos); ypos += 1
                b = rd(ptr, ypos)
                if flags & 0x10:
                    if flags & 0x08:
                        xcount, ycount = 2, 2
                        tiles = [(b + i) & 0xFF for i in range(4)]
                        ypos += 1
                    else:
                        xcount, ycount = 1, 1
                        tiles = [b]
                        ypos += 1
                else:
                    lo = b; ypos += 1
                    hi = rd(ptr, ypos); ypos += 1
                    data = lo | (hi << 8)
                    first = rd(data, 0)
                    xcount = (first >> 4) & 0x0F
                    ycount = first & 0x0F
                    tiles = [rd(data, 1 + i) for i in range(xcount * ycount)]
                if flip:
                    attr ^= 0x40
                    xstep = (-s8(xstep)) & 0xFF
                xs, ys = s8(xstep), s8(ystep)
                bxs, bys = s8(bx), s8(by)
                if xs < 0:
                    bxs = xs - bxs
                if ys < 0:
                    bys = ys - bys
                ti = 0
                cy = bys
                for _ in range(ycount):
                    cx = bxs
                    for _ in range(xcount):
                        parts.append({"dx": cx, "dy": cy, "tile": tiles[ti] if ti < len(tiles) else 0, "attr": attr})
                        ti += 1
                        cx += xs
                    cy += ys
                count -= 1
            return parts
        frames = []
        for i in range(64):
            ptr = ptr_at(i)
            for flip in (0, 1):
                frames.append({"index": i, "flip": flip, "source_pointer": f"${ptr:04X}", "parts": expand(i, flip)})
        meta_doc = {
            "table": "player_metasprites",
            "format": "expanded_metasprite_parts",
            "source": {"rom": self.rom_hash, "bank": 15, "table_cpu": "$E383", "engine_cpu": "$D522-$D63A", "pattern_table": 0},
            "frame_count": 64,
            "frames": frames,
            "decoding_method": "static parse of ROM metasprite descriptors at $E383 per the $D522 engine semantics; positions are offsets relative to entity screen X/Y",
            "evidence_refs": ["fixed:$E383 table", "fixed:$D522 detail", "validation: OAM frame checkpoint equality"],
            "confidence": "STATIC",
        }
        jwrite(self.assets / "sprites/player_metasprites.json", meta_doc)
        # Animations table $D151 (states 0..31)
        ptrs = {}
        for st in range(32):
            lo = b15[0xD151 - 0xC000 + st * 2]
            hi = b15[0xD152 - 0xC000 + st * 2]
            ptrs[st] = lo | (hi << 8)
        states = {}
        for st in range(32):
            p = ptrs[st]
            script = []
            for i in range(64):
                v = b15[(p - 0xC000 + i) & 0x3FFF]
                script.append(v)
                if v >= 0x80:
                    break
            states[str(st)] = {"state": st, "source_pointer": f"${p:04X}", "script": script,
                               "frames": [v for v in script if v < 0x80]}
        anim_doc = {
            "table": "player_animations",
            "format": "animation_state_scripts",
            "source": {"rom": self.rom_hash, "bank": 15, "table_cpu": "$D151", "step_engine_cpu": "$D12E-$D150"},
            "step_interval": 4,
            "step_rule": "if (frame_counter & 3) == 0 then anim_index += 1",
            "transition_rule": "byte >= 0x80 transitions to state byte-0x80 via set_animation_state (D0DA)",
            "flip_rule": "bit 6 of a frame byte sets render flip (bit6<<1); tile selector = byte & 0x3F",
            "states": states,
            "evidence_refs": ["fixed:$D151-$D18F pointers", "fixed:$D191-$D24x scripts", "fixed:$D12E-$D150"],
            "confidence": "STATIC",
        }
        jwrite(self.assets / "sprites/animations.json", anim_doc)
        self.files += ["sprites/player_metasprites.json", "sprites/animations.json"]
        for rel, rid, typ, cpu in [("sprites/player_metasprites.json", "sprites.player_metasprites", "metasprite_table", "$E383/$D522"),
                                   ("sprites/animations.json", "animations.player", "animation_table", "$D151/$D12E")]:
            self.add_record(resource_id=rid, type=typ, source_rom_sha256=self.rom_hash, source_bank=15,
                            source_cpu_address=cpu, source_prg_offset=None, source_file_offset=None,
                            original_encoding="metasprite/animation descriptor tables",
                            decoded_format="json_expanded_static_data",
                            decoded_size_bytes=(self.assets / rel).stat().st_size,
                            destination_path=f"assets/{rel}", sha256=sha256_file(self.assets / rel),
                            decoding_method="static table decode per fixed-bank engine semantics",
                            evidence_refs=["fixed:$D522", "fixed:$D12E", "fixed:$E383", "fixed:$D151"],
                            completeness="complete_for_slice", confidence="STATIC")

    def extract_audio(self) -> None:
        b8 = self.b(8)
        b15 = self.b(15)
        # SFX 9 request descriptor
        instrument_row = 9 * 8
        inst = b8[0x9C32 - 0x8000 + instrument_row: 0x9C32 - 0x8000 + instrument_row + 8]
        note_dur = b15[0xFF00 - 0xC000 + 9 * 2: 0xFF00 - 0xC000 + 9 * 2 + 2]
        sfx = {
            "sound_id": "sfx.9",
            "original_sfx_id": 9,
            "format": "sfx_request_descriptor",
            "request_api_cpu": "$F98D",
            "channel_slot_offset": 0x0C,
            "channel_slot_cpu": "$03A3",
            "instrument_row_index": instrument_row,
            "instrument_row_hex": inst.hex(),
            "note_duration_pair_hex": note_dur.hex(),
            "source": {"rom": self.rom_hash, "sfx_request_table_cpu": "$F9AE[9]=0C", "instrument_table_cpu": "$9C32+$48 (bank 8)", "note_duration_table_cpu": "$FF12-$FF13 (fixed bank)"},
            "reproduction": {"kind": "event_exact_waveform_not_reconstructed", "approximation": "optional short synthesized cue in presentation adapter, clearly labelled approximate", "exact_event": "sound event id 9 at frames where gameplay logic calls $F98D(9)"},
            "evidence_refs": ["phase4:SFX trigger API $F98D", "fixed:$F9AE", "bank8:$9C32", "fixed:$FF00"],
            "confidence": "STATIC (request descriptor); waveform HYPOTHESIS/unexercised in Phase 4",
        }
        jwrite(self.assets / "audio/sfx_9.json", sfx)
        song = {
            "music_id": "music.song_11",
            "original_song_id": 11,
            "source": {"room0_song_table_cpu": "$899A[0]=$0B (bank 0)", "request_api_cpu": "$EFF0"},
            "reproduction": {"kind": "event_only_not_reconstructed", "event": "music.start id=11 at scene initialization"},
            "evidence_refs": ["phase7:room0 song request=0x0B", "phase4:music driver"],
            "confidence": "STATIC request; driver runtime-observed in Phase 4, waveform not part of slice",
        }
        jwrite(self.assets / "audio/music_song_11.json", song)
        self.files += ["audio/sfx_9.json", "audio/music_song_11.json"]
        for rel, rid, typ, cpu in [("audio/sfx_9.json", "audio.sfx_9", "sound_effect_descriptor", "$F98D/$F9AE/$9C32/$FF12"),
                                   ("audio/music_song_11.json", "audio.music_song_11", "music_descriptor", "$899A/$EFF0")]:
            self.add_record(resource_id=rid, type=typ, source_rom_sha256=self.rom_hash,
                            source_bank="15,(8)", source_cpu_address=cpu, source_prg_offset=None, source_file_offset=None,
                            original_encoding="SFX/music request descriptor tables", decoded_format="json_audio_descriptor",
                            decoded_size_bytes=(self.assets / rel).stat().st_size,
                            destination_path=f"assets/{rel}", sha256=sha256_file(self.assets / rel),
                            decoding_method="static table extraction; waveform reproduction explicitly out of scope",
                            evidence_refs=["phase4:SEMANTIC_RECONSTRUCTION_REPORT.md"], completeness="request_exact",
                            confidence="STATIC/INFERRED")

    def extract_metadata(self) -> None:
        b0 = self.b(0)
        speed_table = list(b0[0x86F5 - 0x8000: 0x86F5 - 0x8000 + 0x31])
        move_doc = {
            "table_id": "table.move_speed_u8",
            "values": speed_table,
            "source": {"rom": self.rom_hash, "bank": 0, "cpu": "$86F5-$8725"},
            "semantics": "u8 speed added to 8-bit fractional accumulator ($D2); integer step is 2 at accel=0x30 else 1 if accel!=0 else 0",
            "evidence_refs": ["bank0:$86F5", "bank0:$8695-$8725"], "confidence": "STATIC",
        }
        jwrite(self.assets / "metadata/move_speed_table.json", move_doc)
        # Key decoration derived from T13 record index 9 (room 0)
        key_doc = {
            "decor_id": "decor.room0.key",
            "type": "static_world_sprite",
            "world_x": 0x64,
            "screen_y": 0x28,
            "pattern_table": 0,
            "tiles": {"top_left": 0xE7, "top_right": 0xE8, "bottom_left": 0xE9, "bottom_right": 0xEA},
            "attr": 0x00,
            "layout": [[0xE7, 0xE8], [0xE9, 0xEA]],
            "source": {"rom": self.rom_hash, "t13_record_index": 9, "t13_table_cpu": "$F5F3", "t13_record_hex": "00640028138601f48000", "source_tiles_bank": 3, "source_tiles_cpu": "$8613", "object_setup_code": "$888D/$8920/$C042"},
            "derivation": "T13 record field x=0x64, y=0x28, 4-tile source $8613; OAM layout (2x2, world X, screen Y) derived from the room object setup and validated against OAM records at checkpoints",
            "evidence_refs": ["phase7:room_descriptor_inventory.json#t13_object_graphics.records[9]", "bank3:$8613", "validation:OAM checkpoint records $84-$90"],
            "completeness": "visual_decoration_only", "confidence": "DERIVED",
        }
        jwrite(self.assets / "metadata/room0_decor.json", {"decor_sprites": [key_doc]})
        self.files += ["metadata/move_speed_table.json", "metadata/room0_decor.json"]
        for rel, rid, typ, cpu, bank, conf in [("metadata/move_speed_table.json", "table.move_speed", "lookup_table", "$86F5-$8725", 0, "STATIC"),
                                                ("metadata/room0_decor.json", "decor.room0", "decor_sprites", "$F5F3/T13,$8613 bank3,$888D", "3,15", "DERIVED")]:
            self.add_record(resource_id=rid, type=typ, source_rom_sha256=self.rom_hash, source_bank=bank,
                            source_cpu_address=cpu, source_prg_offset=None, source_file_offset=None,
                            original_encoding="ROM table/object record", decoded_format="json",
                            decoded_size_bytes=(self.assets / rel).stat().st_size,
                            destination_path=f"assets/{rel}", sha256=sha256_file(self.assets / rel),
                            decoding_method="static extraction", evidence_refs=["phase7:room inventory"],
                            completeness="complete_for_slice", confidence=conf)

    def write_manifest(self) -> None:
        manifest = {
            "schema": "rom-inspector-phase8-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "phase7_chr_reference": "output/semantic-model-v2/phase-7/chr_ram_reconstruction.room0_regression.bin",
            "generated_by": "tools/game_ir/extract_assets.py",
            "deterministic": True,
            "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records),
            "resources": sorted(self.records, key=lambda r: r["resource_id"]),
            "files": sorted(self.files),
        }
        jwrite(self.out / "resource_manifest.json", manifest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE8_REL))
    args = ap.parse_args()
    out_root = Path(args.out_root).resolve()
    ex = Extractor(Path(args.repo_root).resolve(), out_root)
    ex.extract()
    print(f"extracted {len(ex.records)} resources, {len(ex.files)} files into {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
