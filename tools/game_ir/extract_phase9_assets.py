"""Phase 9 additive resource extraction for the Room 0 -> Room 0x0E scenario.

ROM-only reconstruction.  Reuses the Phase 8 extractor for the room-0 resources
then adds the Room 0x0E background/collision/palette/CHR resources and the
additional event-only SFX descriptors needed by the natural key/door/transition
scenario.  No transport-capture byte is read or used as reconstruction input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import room_architecture as ra  # noqa: E402

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE7_REL = "output/semantic-model-v2/phase-7"
PHASE9_REL = "output/semantic-model-v2/phase-9"
ASSET_VERSION = "phase9-assets/1"
ROOM_ID = 14
ROOM_KEY = "room0e"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Phase9Extractor:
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
        self.manifest_path = out_root / "resource_manifest.json"
        if not self.manifest_path.is_file():
            raise SystemExit("run tools/game_ir/extract_assets.py --out-root <phase9-vertical-slice> first")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.records: list[dict] = [r for r in self.manifest["resources"] if not r["resource_id"].endswith(".room0e") and r["resource_id"] not in ("audio.sfx_12", "audio.sfx_15")]
        self.files: list[str] = [f for f in self.manifest["files"] if not f.endswith("_room0e.json") and not f.startswith("room0e") and f not in ("audio/sfx_12.json", "audio/sfx_15.json")]

    def b(self, n: int) -> bytes:
        return self.banks[n]

    def write_bin(self, rel: str, data: bytes) -> None:
        p = self.assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if rel not in self.files:
            self.files.append(rel)

    def file_record(self, rid: str, rtype: str, rel: str, *, bank, cpu, file_offset,
                    encoding: str, decoded_format: str, method: str, evidence: list[str],
                    completeness: str = "complete", confidence: str = "STATIC",
                    dimensions=None, notes: str | None = None) -> None:
        data = (self.assets / rel).read_bytes()
        rec = {
            "resource_id": rid, "type": rtype, "source_rom_sha256": self.rom_hash,
            "source_bank": bank, "source_cpu_address": cpu, "source_prg_offset": file_offset,
            "source_file_offset": (file_offset + 16) if isinstance(file_offset, int) else file_offset,
            "original_encoding": encoding, "decoded_format": decoded_format,
            "decoded_size_bytes": len(data), "destination_path": f"assets/{rel}",
            "sha256": sha256_bytes(data), "decoding_method": method,
            "evidence_refs": evidence, "completeness": completeness, "confidence": confidence,
        }
        if dimensions is not None: rec["decoded_dimensions"] = dimensions
        if notes: rec["notes"] = notes
        self.records.append(rec)

    def extract(self) -> None:
        self.extract_room_background()
        self.extract_palettes()
        self.extract_chr()
        self.extract_audio_descriptors()
        self.write_manifest()

    def extract_room_background(self) -> None:
        hdr = next(h for h in self.inventory["room_headers"] if h["room_id"] == ROOM_ID)
        mrec = next(m for m in self.inventory["room_maps"] if m["room_id"] == ROOM_ID)
        wb = hdr["width_in_4tile_blocks"]; hb = 6
        map_ptr = int(hdr["map_pointer"].replace("$", ""), 16)
        desc_ptr = int(hdr["descriptor_table_pointer"].replace("$", ""), 16)
        desc_bank = hdr["descriptor_table_bank"]
        aux_ptr = int(hdr["aux_pointer_1"].replace("$", ""), 16)
        header_ptr = int(hdr["header_pointer"].replace("$", ""), 16)
        map_len = wb * hb
        map_data = self.b(2)[map_ptr - 0x8000: map_ptr - 0x8000 + map_len]
        if map_data.hex() != mrec["raw_map_hex"]:
            raise SystemExit("room 0x0E map bytes disagree with Phase 7 inventory")
        max_idx = max(map_data)
        raw_desc = self.b(desc_bank)[desc_ptr - 0x8000: desc_ptr - 0x8000 + (max_idx + 1) * 17]
        aux = self.b(1)[aux_ptr - 0x8000: aux_ptr - 0x8000 + 32]
        header_raw = self.b(1)[header_ptr - 0x8000: header_ptr - 0x8000 + 22]
        tiles = bytearray(wb * 4 * hb * 4); attrs = bytearray(wb * hb); collision = bytearray(len(tiles))
        masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
        for by in range(hb):
            for bx in range(wb):
                idx = map_data[by * wb + bx]
                d = raw_desc[idx * 17:(idx + 1) * 17]
                attrs[by * wb + bx] = d[16]
                for ty in range(4):
                    for tx in range(4):
                        tile = d[ty * 4 + tx]
                        pos = (by * 4 + ty) * (wb * 4) + bx * 4 + tx
                        tiles[pos] = tile
                        grp = tile >> 3; cls = tile & 7
                        collision[pos] = 1 if (grp < len(aux) and (aux[grp] & masks[cls])) else 0
        self.write_bin("tilemaps/room0e_tiles.bin", bytes(tiles))
        self.write_bin("tilemaps/room0e_attributes.bin", bytes(attrs))
        self.write_bin("tilemaps/room0e_collision.bin", bytes(collision))
        self.write_bin("raw/room0e_map.bin", map_data)
        self.write_bin("raw/room0e_descriptors.bin", raw_desc)
        self.write_bin("raw/room0e_collision_aux.bin", aux)
        self.write_bin("raw/room0e_header.bin", header_raw)
        self.file_record("tilemap.room0e.tiles", "tilemap_tiles", "tilemaps/room0e_tiles.bin",
                         bank=2, cpu=f"${map_ptr:04X} map + bank {desc_bank} ${desc_ptr:04X} descriptors",
                         file_offset=2 * 0x4000 + (map_ptr - 0x8000),
                         encoding="map bytes index 17-byte descriptors (16 tiles row-major + attr)",
                         decoded_format="u8_tile_ids_row_major",
                         method="generic descriptor expansion (Phase 5 room-map model) for room 0x0E; verified against captured visible nametable at frames 1590 and 1700",
                         evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=14]", "phase5:room-map/descriptor semantics", "validation:ntphys_1590/ntphys_1700"],
                         dimensions={"width_tiles": wb * 4, "height_tiles": hb * 4})
        self.file_record("tilemap.room0e.attrs", "tilemap_attributes", "tilemaps/room0e_attributes.bin",
                         bank=desc_bank, cpu=f"${desc_ptr:04X}+idx*17+16", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                         encoding="1 attribute byte per 17-byte tile descriptor", decoded_format="u8_attribute_bytes",
                         method="descriptor byte 16 per map block; verified against captured screen attribute palettes",
                         evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=14]"],
                         dimensions={"width_blocks": wb, "height_blocks": hb})
        self.file_record("collision.room0e", "collision_tilemap", "tilemaps/room0e_collision.bin",
                         bank=f"2,{desc_bank},1", cpu=f"map ${map_ptr:04X}; descriptors ${desc_ptr:04X}; aux ${aux_ptr:04X}",
                         file_offset=None, encoding="derived from descriptor low3 class, high5 group, bank1 aux mask table",
                         decoded_format="u8_solid_flags_row_major",
                         method="static $DF48 tile solidity: solid = aux[tile>>3] & (0x80>>(tile&7))",
                         evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=14]", "fixed:$DF48-$E03A", "bank1:$BA18 aux table"],
                         dimensions={"width_tiles": wb * 4, "height_tiles": hb * 4},
                         notes="Collision layer not exercised by post-transition idle verification; extracted generically for scene completeness.")
        self.file_record("raw.room0e.map", "raw_rom_bytes", "raw/room0e_map.bin", bank=2, cpu=f"${map_ptr:04X}",
                         file_offset=2 * 0x4000 + (map_ptr - 0x8000), encoding="raw ROM", decoded_format="bytes",
                         method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": map_len})
        self.file_record("raw.room0e.descriptors", "raw_rom_bytes", "raw/room0e_descriptors.bin", bank=desc_bank,
                         cpu=f"${desc_ptr:04X}", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                         encoding="raw ROM", decoded_format="17-byte descriptors (indices 0..max used)",
                         method="direct ROM slice covering max descriptor index used by room 0x0E map",
                         evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(raw_desc)})
        self.file_record("raw.room0e.collision_aux", "raw_rom_bytes", "raw/room0e_collision_aux.bin", bank=1,
                         cpu=f"${aux_ptr:04X}", file_offset=0x4000 + (aux_ptr - 0x8000),
                         encoding="raw ROM", decoded_format="32-byte collision group mask table",
                         method="direct ROM slice of room header aux pointer 1",
                         evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=14]"], dimensions={"bytes": 32})
        self.file_record("raw.room0e.header", "raw_rom_bytes", "raw/room0e_header.bin", bank=1, cpu=f"${header_ptr:04X}",
                         file_offset=0x4000 + (header_ptr - 0x8000), encoding="raw ROM", decoded_format="22-byte room header",
                         method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=14]"], dimensions={"bytes": 22})
        t02 = [e for e in self.inventory["t02_script_table"]["entries"] if e["room_id"] == ROOM_ID]
        t13_idx = self.inventory["t13_object_graphics"]["standard_room_matches"]["0x0E"]
        t13_recs = [self.inventory["t13_object_graphics"]["records"][i] for i in t13_idx]
        meta = {
            "room_id": ROOM_ID,
            "header": {k: hdr[k] for k in ["header_pointer", "raw_header_hex", "width_in_4tile_blocks", "start_coord_word", "start_coord_word_hex", "descriptor_table_pointer", "descriptor_table_bank", "exit_list_pointer_1", "exit_list_pointer_2", "aux_pointer_1", "palette_block_pointer", "inline_chr_list_pointer", "description_text_pointer", "aux_pointer_2", "map_pointer"]},
            "room_scripts_t02": t02,
            "t13_objects": t13_recs,
            "collision_aux_table_hex": aux.hex(),
            "collision_masks": masks,
            "dimensions_px": {"width": wb * 32, "height": 192},
            "scroll_init": {
                "spawn_world_x": 720, "spawn_screen_y": 184, "final_left_x": 592,
                "map_col": 26, "ring_col": 52, "fine": 16, "screen_x": 128,
                "derivation": "C500 room-change header processing + 32-column stream + 32-iteration $8624/$8726/$C9C4 centering loop; reproduced by Game IR room_enter_scroll semantic op",
                "evidence": ["fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC", "validation:probe capture frames 1571-1590"],
            },
            "t02_dispatch_indices": {"start_index": 54, "next_room_start_index": 63, "note": "T02 table indices before room 0x0E; loaded into $03D1/$03D2 by F883 dispatch scanning."},
        }
        jwrite(self.assets / "metadata/room0e_metadata.json", meta)
        if "metadata/room0e_metadata.json" not in self.files: self.files.append("metadata/room0e_metadata.json")
        self.file_record("metadata.room0e", "metadata", "metadata/room0e_metadata.json",
                         bank="1,2,5,fixed", cpu=f"${header_ptr:04X};${map_ptr:04X};F883/T13", file_offset=None,
                         encoding="mixed ROM structures", decoded_format="json_metadata",
                         method="Phase-7 room inventory + direct ROM decode",
                         evidence=["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics"])

    def extract_palettes(self) -> None:
        hdr = next(h for h in self.inventory["room_headers"] if h["room_id"] == ROOM_ID)
        ptr = int(hdr["palette_block_pointer"].replace("$", ""), 16)
        b1 = self.b(1)
        block = b1[ptr - 0x8000: ptr - 0x8000 + 3 + 3 * 13]
        # $BDD6 reads 4 bytes at block start for a palette-animation scratch slot, then
        # variant bytes from block+3 and expands each 13-byte variant with backdrop $0D.
        variants = [list(block[3 + i * 13: 3 + (i + 1) * 13]) for i in range(3)]
        v0 = variants[0]
        bg = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6], 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
        bg_doc = {
            "palette_id": "palette.room0e_bg", "format": "nes_2c02_color_indices", "colors": bg,
            "variants": variants, "variant_selected_initially": 0,
            "source": {"rom": self.rom_hash, "bank": 1, "cpu": f"${ptr:04X}=variant block; variant0 ${ptr + 3:04X}-${ptr + 3 + 12:04X}", "prg_offset": 0x4000 + (ptr - 0x8000)},
            "decoding_method": "room palette block: 3 x 13-byte variants; $BDD6 expansion with universal backdrop $0D (variant byte 0 is palette-animation scratch, not BG colour 0)",
            "evidence_refs": ["bank1:$B9C4-$B9FA", "bank1:$BDD6-$BE6D", "validation:pal_1590/pal_1700"],
            "confidence": "STATIC",
        }
        fixed = self.b(15)
        sprite = list(fixed[0xC1D2 - 0xC000: 0xC1D2 - 0xC000 + 16])
        sp_doc = {
            "palette_id": "palette.room0e_sprites", "format": "nes_2c02_color_indices", "colors": sprite,
            "source": {"rom": self.rom_hash, "bank": 15, "cpu": "$C1D0-$C1E1 static palette stream ($C19F)", "detail": "16 sprite bytes at $C1D2-$C1E1; matches room 0x0E captured active sprite palette"},
            "decoding_method": "direct fixed-bank palette stream bytes loaded by $C19F/$D98B",
            "evidence_refs": ["fixed:$C19F-$C1D0", "fixed:$C1D2-$C1E1", "validation:pal_1590"],
            "confidence": "STATIC",
        }
        jwrite(self.assets / "palettes/bg_room0e.json", bg_doc)
        jwrite(self.assets / "palettes/sprite_room0e.json", sp_doc)
        self.files += ["palettes/bg_room0e.json", "palettes/sprite_room0e.json"]
        for rel, rid, cpu in [("palettes/bg_room0e.json", "palette.room0e_bg", f"${ptr:04X}"), ("palettes/sprite_room0e.json", "palette.room0e_sprites", "$C1C4/$C1D2")]:
            rec = {"resource_id": rid, "type": "palette", "source_rom_sha256": self.rom_hash, "source_bank": "1" if "bg" in rel else 15,
                   "source_cpu_address": cpu, "source_prg_offset": None, "source_file_offset": None,
                   "original_encoding": "palette block / fixed stream", "decoded_format": "nes_color_indices_json",
                   "decoded_size_bytes": (self.assets / rel).stat().st_size, "destination_path": f"assets/{rel}",
                   "sha256": sha256_file(self.assets / rel), "decoding_method": "static palette extraction",
                   "evidence_refs": ["phase5:palette pipeline", "phase7:room-0E static assets", "validation:pal_1590"],
                   "completeness": "complete", "confidence": "STATIC"}
            self.records.append(rec)

    def extract_chr(self) -> None:
        src = self.repo / PHASE7_REL / "chr_ram_reconstruction.room_0E.bin"
        data = src.read_bytes()
        if len(data) != 8192:
            raise SystemExit("unexpected room0e CHR size")
        if sha256_bytes(data) != "71cb66cb82cfd212b0dffbf828190abc3aab80dc78a4f24bf5ac2bb4b9cb45aa":
            raise SystemExit("Phase 7 room0e CHR reference hash mismatch")
        self.write_bin("graphics/chr_room0e.bin", data)
        self.file_record("chr.room0e", "chr_ram_image", "graphics/chr_room0e.bin",
                         bank="7,15,8 + bank0 room-change loader tables", cpu="CHR-RAM $0000-$1FFF", file_offset=None,
                         encoding="NES 2bpp CHR-RAM reconstructed from ROM-resident loader tables/streams",
                         decoded_format="nes_chr_ram_2bpp_2_pattern_tables",
                         method="frozen Phase 7 static reconstruction for ordinary room_change from room 0 to room 0x0E (ROM-only, no capture input); byte-identical to naturally captured CHR at frames 1590-1700",
                         evidence=["phase7:chr_ram_reconstruction.room_0E.bin", "phase7:scenario_room0e_carryover.json", "validation:chr_1590.bin", "validation:chr_1700.bin"],
                         dimensions={"bytes": 8192, "tiles": 512, "pattern_tables": 2},
                         notes="Reused verified Phase-7 reconstruction; equal to chr_ram_reconstruction.room_0E.bin SHA-256 71cb66cb...; 352 bytes retain prior room-0 final writers on the ordinary room_change path.")

    def extract_audio_descriptors(self) -> None:
        b15 = self.b(15)
        request_table = b15[0xF9AE - 0xC000: 0xF9AE - 0xC000 + 24]
        fallback_table = b15[0xF9C3 - 0xC000: 0xF9C3 - 0xC000 + 16]
        for sfx_id, context in [(12, "key pickup at $8A5D and key/door use at $8BC6"), (15, "scripted transition entry at $A5B1")]:
            doc = {
                "sound_id": f"sfx.{sfx_id}", "original_sfx_id": sfx_id,
                "format": "sfx_request_descriptor", "request_api_cpu": "$F98D",
                "channel_slot_nibble_from_f9ae": hex(request_table[sfx_id]) if sfx_id < len(request_table) else None,
                "fallback_channel_table_cpu": "$F9C3 indexed by current music/channel state $03CE",
                "fallback_table_hex": fallback_table.hex(),
                "source": {"rom": self.rom_hash, "sfx_request_table_cpu": f"$F9AE[{sfx_id}]", "request_routine_cpu": "$F98D-$F9AD"},
                "reproduction": {"kind": "event_exact_waveform_not_reconstructed", "exact_event": f"sound event id {sfx_id}", "context": context},
                "evidence_refs": ["fixed:$F98D-$F9AD", "fixed:$F9AE", "fixed:$F9C3", "bank0:$8A5D", "bank0:$8BC6", "bank0:$A5B1"],
                "confidence": "STATIC request API; waveform out of scope",
            }
            rel = f"audio/sfx_{sfx_id}.json"
            jwrite(self.assets / rel, doc)
            if rel not in self.files: self.files.append(rel)
            self.records.append({
                "resource_id": f"audio.sfx_{sfx_id}", "type": "sound_effect_descriptor", "source_rom_sha256": self.rom_hash,
                "source_bank": "15", "source_cpu_address": f"$F98D/$F9AE[{sfx_id}]", "source_prg_offset": None, "source_file_offset": None,
                "original_encoding": "SFX request table entry", "decoded_format": "json_audio_descriptor",
                "decoded_size_bytes": (self.assets / rel).stat().st_size, "destination_path": f"assets/{rel}",
                "sha256": sha256_file(self.assets / rel), "decoding_method": "static request descriptor extraction; waveform reproduction explicitly out of scope",
                "evidence_refs": ["phase4:SFX trigger API", "fixed:$F98D-$F9AD"], "completeness": "request_exact",
                "confidence": "STATIC",
            })

    def write_manifest(self) -> None:
        self.records = sorted(self.records, key=lambda r: r["resource_id"])
        manifest = {
            "schema": "rom-inspector-phase9-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "base": "room-0 resources reused from Phase 8 ROM-only extraction (tools/game_ir/extract_assets.py); room-0E and extra SFX resources extracted by tools/game_ir/extract_phase9_assets.py",
            "phase7_chr_references": {
                "chr.room0": "output/semantic-model-v2/phase-7/chr_ram_reconstruction.room0_regression.bin",
                "chr.room0e": "output/semantic-model-v2/phase-7/chr_ram_reconstruction.room_0E.bin",
            },
            "generated_by": "tools/game_ir/extract_assets.py + tools/game_ir/extract_phase9_assets.py",
            "deterministic": True, "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records), "resources": self.records, "files": sorted(set(self.files)),
        }
        jwrite(self.manifest_path, manifest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE9_REL / "vertical_slice"))
    args = ap.parse_args()
    ex = Phase9Extractor(Path(args.repo_root).resolve(), Path(args.out_root).resolve())
    ex.extract()
    print(f"phase9 assets extended: {len(ex.records)} resources, {len(ex.files)} files in {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
