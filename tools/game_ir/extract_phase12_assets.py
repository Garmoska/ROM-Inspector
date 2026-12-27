"""Phase 12 additive resource extraction: Room 0x0F scene assets, Room 0x0D/0x0F
CHR-RAM reconstructions, T02 handler-8/script tables and new script-stream handlers.

ROM-only reconstruction.  Run after the Phase 8/9/10/11 extractors for the same
--out-root.  No MesenCE capture byte is read or used as reconstruction input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import room_architecture as ra  # noqa: E402
from rom_inspector import chr_operation_discovery as od  # noqa: E402
from rom_inspector import chr_ram_scenarios as sc  # noqa: E402

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE7_REL = "output/semantic-model-v2/phase-7"
PHASE12_REL = "output/semantic-model-v2/phase-12"
ASSET_VERSION = "phase12-assets/1"

OLD_SHIMS = {0xF4E1: ("meter_bonus_object", 3),
             0xB88B: ("ambient_b8c5", 0),
             0x8966: ("t13_slot_scan", 0),
             0xF4B8: ("oam_priority_pass", 1),
             0xAE0B: ("region_meter_effect", 0),
             0x9390: ("ambient_overlap_cooldown", 0),
             0xBDE3: ("room_ready_banner", 0)}
NEW_SHIMS = {0x9DDC: ("vertical_lift_object", 0),
             0xF9DE: ("ambient_bank14_effect", 0),
             0x99FD: ("secret_trigger_99fd", 0),
             0xB036: ("region_damage_effect", 0)}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Phase12Extractor:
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
            raise SystemExit("run extract_assets.py, extract_phase9_assets.py, extract_phase10_assets.py and extract_phase11_assets.py --out-root <dir> first")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        # drop any previous Phase 12 additions (idempotent)
        self.records = [r for r in self.manifest["resources"] if r["resource_id"] not in self.p12_ids()]
        self.files = [f for f in self.manifest["files"] if f not in self.p12_files()]

    @staticmethod
    def p12_ids() -> set[str]:
        return {
            "tilemap.room15.tiles", "tilemap.room15.attrs", "collision.room15",
            "raw.room15.map", "raw.room15.descriptors", "raw.room15.collision_aux", "raw.room15.header",
            "palette.room15_bg", "palette.room15_sprites",
            "chr.room13", "chr.room15",
            "table.t02_handler8_bouncing", "table.t02_handler8_vectors",
            "table.script_lift_rooms", "table.aux_script_stream_room15",
            "table.b8c5_cooldown_y_offsets",
            "table.secret_tile_sequence",
            "metadata.room15", "metadata.room15_stream", "metadata.chr_timeline_phase12",
            "metadata.room13_rendering", "audio.sfx_14", "audio.sfx_18", "audio.sfx_3",
        }

    @staticmethod
    def p12_files() -> set[str]:
        return {
            "tilemaps/room15_tiles.bin", "tilemaps/room15_attributes.bin", "tilemaps/room15_collision.bin",
            "raw/room15_map.bin", "raw/room15_descriptors.bin", "raw/room15_collision_aux.bin", "raw/room15_header.bin",
            "palettes/bg_room15.json", "palettes/sprite_room15.json",
            "graphics/chr_room13.bin", "graphics/chr_room15.bin",
            "tables/t02_handler8_bouncing.json", "tables/t02_handler8_vectors.json",
            "tables/script_lift_rooms.json", "tables/aux_script_stream_room15.json",
            "tables/b8c5_cooldown_y_offsets.json",
            "tables/secret_tile_sequence.json",
            "metadata/room15_metadata.json", "metadata/room15_stream.json",
            "metadata/chr_timeline_phase12.json", "metadata/room13_rendering.json",
            "audio/sfx_14.json", "audio/sfx_18.json", "audio/sfx_3.json",
        }

    # -- address helpers -------------------------------------------------
    @staticmethod
    def sw_file(bank: int, cpu: int) -> int:
        return 16 + bank * 0x4000 + (cpu - 0x8000)

    @staticmethod
    def fx_file(cpu: int) -> int:
        return 16 + 15 * 0x4000 + (cpu - 0xC000)

    def b1(self, cpu: int, n: int) -> bytes:
        return self.banks[1][cpu - 0x8000: cpu - 0x8000 + n]

    def b0(self, cpu: int, n: int) -> bytes:
        return self.banks[0][cpu - 0x8000: cpu - 0x8000 + n]

    def b15(self, cpu: int, n: int) -> bytes:
        return self.banks[15][cpu - 0xC000: cpu - 0xC000 + n]

    # -- recording -------------------------------------------------------
    def write_bytes(self, rel: str, data: bytes) -> None:
        p = self.assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if rel not in self.files:
            self.files.append(rel)

    def write_json(self, rel: str, obj) -> None:
        jwrite(self.assets / rel, obj)
        if rel not in self.files:
            self.files.append(rel)

    def record(self, rid: str, rtype: str, rel: str, *, bank, cpu, file_offset, encoding: str,
               decoded_format: str, method: str, evidence: list[str], completeness: str = "complete",
               confidence: str = "STATIC", dimensions=None, notes: str | None = None) -> None:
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
        if dimensions is not None:
            rec["decoded_dimensions"] = dimensions
        if notes:
            rec["notes"] = notes
        self.records = [r for r in self.records if r["resource_id"] != rid]
        self.records.append(rec)

    def table(self, rid: str, rel: str, values: list[int], *, stride: int, semantic: str, bank, cpu,
              file_offset, evidence: list[str], extra: dict | None = None, notes: str | None = None) -> None:
        doc = {
            "table_id": rid, "values": [int(v) & 0xFF for v in values], "length": len(values),
            "element_type": "u8", "record_stride": stride, "record_count": len(values) // stride,
            "semantics": semantic,
            "source": {"rom": self.rom_hash, "bank": bank, "cpu": cpu, "file_offset": file_offset},
            "evidence_refs": evidence, "completeness": "complete",
        }
        if notes:
            doc["notes"] = notes
        if extra:
            doc.update(extra)
        self.write_json(rel, doc)
        self.record(rid, "lookup_table", rel, bank=bank, cpu=cpu, file_offset=file_offset,
                    encoding="contiguous ROM bytes (u8)", decoded_format="json_object_with_values_array",
                    method="direct static slice; no transformation", evidence=evidence,
                    confidence="STATIC", dimensions={"stride": stride, "records": len(values) // stride}, notes=notes)

    # -- CHR-RAM temporal reconstruction (ROM-only) ----------------------
    def extract_chr_timeline(self) -> None:
        prg = ra.load_prg(self.repo)
        visits = [
            ("room_0_full", 0, od.discover_intro_prelude_ops(prg, prefix="R0P") + od.discover_new_game_transition_ops(prg, 0, prefix="R0N"),
             "Phase 7 room-0 full reconstruction (intro prelude + new-game transition)"),
            ("room_0e_visit1", 14, od.discover_room_change_ops(prg, 14, prefix="V1R14"), "ordinary room_change 0 -> 0x0E"),
            ("room_0d_visit1", 13, od.discover_room_change_ops(prg, 13, prefix="V1R13"), "ordinary room_change 0x0E -> 0x0D"),
            ("room_0e_visit2", 14, od.discover_room_change_ops(prg, 14, prefix="V2R14"), "ordinary room_change 0x0D -> 0x0E"),
            ("room_0d_visit2", 13, od.discover_room_change_ops(prg, 13, prefix="V2R13"), "ordinary room_change 0x0E -> 0x0D"),
            ("room_0e_visit3", 14, od.discover_room_change_ops(prg, 14, prefix="V3R14"), "ordinary room_change 0x0D -> 0x0E"),
            ("room_0f_visit1", 15, od.discover_room_change_ops(prg, 15, prefix="V1R15"), "ordinary room_change 0x0E -> 0x0F"),
            ("room_0e_post0f", 14, od.discover_room_change_ops(prg, 14, prefix="V4R14"), "ordinary room_change 0x0F -> 0x0E"),
        ]
        ops_acc: list = []
        states = []
        images = {}
        for name, rid, ops, desc in visits:
            ops_acc = ops_acc + list(ops)
            tl = sc.ChrRamTimeline()
            for i, op in enumerate(ops_acc, start=1):
                tl.apply(replace(op, sequence_number=i))
            cov = tl.coverage()
            if cov["unknown_bytes"] != 0:
                raise SystemExit(f"CHR timeline state {name} has {cov['unknown_bytes']} unknown bytes")
            img = bytes(tl.reconstructed_bytes())
            images[name] = img
            states.append({
                "state_id": name, "room_id": rid, "description": desc,
                "operation_count": len(ops_acc), "operations_applied": len(ops_acc),
                "known_bytes": cov["known_bytes"], "unknown_bytes": cov["unknown_bytes"],
                "sha256": sha256_bytes(img),
                "final_writer_operations": cov["final_writer_histogram"],
            })
            # store op provenance compactly
        timeline_doc = {
            "schema": "rom-inspector-phase12-chr-timeline/1",
            "source_rom_sha256": self.rom_hash,
            "method": "generic chr_operation_discovery room-change operation catalog applied in natural room-visit order over the Phase 7 ROM-only room-0 full reconstruction; no capture bytes read",
            "total_operations": len(ops_acc),
            "states": states,
            "operation_catalog": [
                {"sequence_number": i, "operation_id": op.operation_id, "label": op.label,
                 "operation_type": op.operation_type, "loader": op.loader,
                 "destination_range": f"${op.destination_start:04X}-${op.destination_end:04X}",
                 "decoded_size": op.decoded_size, "decoded_sha256": op.decoded_sha256(),
                 "physical_prg_bank": op.physical_prg_bank, "table_reference": op.table_reference,
                 "table_index": op.table_index}
                for i, op in enumerate(ops_acc, start=1)
            ],
            "evidence_refs": ["phase7:chr_operation_discovery", "phase7:scenario_room0_phase6_regression.json",
                              "rom_inspector.chr_ram_timeline.ChrRamTimeline", "phase12:selected CHR states"],
        }
        self.write_json("metadata/chr_timeline_phase12.json", timeline_doc)
        self.record("metadata.chr_timeline_phase12", "json_decoded_metadata", "metadata/chr_timeline_phase12.json",
                    bank="7,15,0,2,3,5", cpu="CHR-RAM loader tables $DD59/$DE1C/$DEBF/$DEA2/$DF48 + room inline lists",
                    file_offset=None, encoding="ordered CHR write operations", decoded_format="json",
                    method="ROM-only generic operation discovery + temporal ChrRamTimeline replay",
                    evidence=["bank0:$C1E3/$C500/$8444", "fixed:$DD59/$DE1C/$DEBF/$DEA2",
                              "phase7:room_chr_catalog_static.json", "phase12:chr operation timeline"])
        for state_id, rid, rid_name, filename, label in [
            ("room_0d_visit1", 13, "chr.room13", "graphics/chr_room13.bin", "Room 0x0D (stable state after 0x0E -> 0x0D ordinary room_change)"),
            ("room_0f_visit1", 15, "chr.room15", "graphics/chr_room15.bin", "Room 0x0F (stable state after 0x0E -> 0x0F ordinary room_change)"),
        ]:
            img = images[state_id]
            self.write_bytes(filename, img)
            st = next(x for x in states if x["state_id"] == state_id)
            self.record(rid_name, "chr_ram_image", filename, bank="7,15,0,2,3,5",
                        cpu="CHR-RAM $0000-$1FFF", file_offset=None,
                        encoding="NES 2bpp CHR-RAM reconstructed from ROM-resident loader tables/streams",
                        decoded_format="nes_chr_ram_2bpp_2_pattern_tables",
                        method=f"ROM-only ChrRamTimeline replay of generic room-change operation catalog through {state_id} ({st['operation_count']} operations)",
                        evidence=["phase12:metadata/chr_timeline_phase12.json", "phase7:room_chr_catalog_static.json",
                                  f"phase12:state {state_id} operations={st['operation_count']}"],
                        dimensions={"bytes": 8192, "tiles": 512, "pattern_tables": 2},
                        notes=f"{label}; SHA-256 {st['sha256']}")

    # -- room 15 scene assets -------------------------------------------
    def extract_room15(self) -> None:
        inv = self.inventory
        ROOM = 15
        hdr = next(h for h in inv["room_headers"] if h["room_id"] == ROOM)
        mrec = next(m for m in inv["room_maps"] if m["room_id"] == ROOM)
        wb = hdr["width_in_4tile_blocks"]; hb = 6
        map_ptr = int(hdr["map_pointer"].replace("$", ""), 16)
        desc_ptr = int(hdr["descriptor_table_pointer"].replace("$", ""), 16)
        desc_bank = hdr["descriptor_table_bank"]
        aux_ptr = int(hdr["aux_pointer_1"].replace("$", ""), 16)
        header_ptr = int(hdr["header_pointer"].replace("$", ""), 16)
        map_data = self.banks[2][map_ptr - 0x8000: map_ptr - 0x8000 + wb * hb]
        if map_data.hex() != mrec["raw_map_hex"]:
            raise SystemExit("room 15 map bytes disagree with Phase 7 inventory")
        max_idx = max(map_data)
        raw_desc = self.banks[desc_bank][desc_ptr - 0x8000: desc_ptr - 0x8000 + (max_idx + 1) * 17]
        aux = self.b1(aux_ptr, 32)
        header_raw = self.b1(header_ptr, 22)
        W = wb * 4; H = hb * 4
        tiles = bytearray(W * H); attrs = bytearray(wb * hb); collision = bytearray(W * H)
        masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
        for by in range(hb):
            for bx in range(wb):
                d = raw_desc[map_data[by * wb + bx] * 17: (map_data[by * wb + bx] + 1) * 17]
                attrs[by * wb + bx] = d[16]
                for ty in range(4):
                    for tx in range(4):
                        tile = d[ty * 4 + tx]
                        pos = (by * 4 + ty) * W + bx * 4 + tx
                        tiles[pos] = tile
                        grp = tile >> 3; cls = tile & 7
                        collision[pos] = 1 if (grp < len(aux) and (aux[grp] & masks[cls])) else 0
        self.write_bytes("tilemaps/room15_tiles.bin", bytes(tiles))
        self.write_bytes("tilemaps/room15_attributes.bin", bytes(attrs))
        self.write_bytes("tilemaps/room15_collision.bin", bytes(collision))
        self.write_bytes("raw/room15_map.bin", map_data)
        self.write_bytes("raw/room15_descriptors.bin", raw_desc)
        self.write_bytes("raw/room15_collision_aux.bin", aux)
        self.write_bytes("raw/room15_header.bin", header_raw)
        self.record("tilemap.room15.tiles", "tilemap_tiles", "tilemaps/room15_tiles.bin", bank=2,
                    cpu=f"${map_ptr:04X} map + bank {desc_bank} ${desc_ptr:04X} descriptors",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000),
                    encoding="map bytes index 17-byte descriptors (16 tiles row-major + attr)",
                    decoded_format="u8_tile_ids_row_major", method="generic descriptor expansion for room 15",
                    evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=15]"],
                    dimensions={"width_tiles": W, "height_tiles": H})
        self.record("tilemap.room15.attrs", "tilemap_attributes", "tilemaps/room15_attributes.bin", bank=desc_bank,
                    cpu=f"${desc_ptr:04X}+idx*17+16", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                    encoding="1 attribute byte per 17-byte tile descriptor", decoded_format="u8_attribute_bytes",
                    method="descriptor byte 16 per map block", evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=15]"],
                    dimensions={"width_blocks": wb, "height_blocks": hb})
        self.record("collision.room15", "collision_tilemap", "tilemaps/room15_collision.bin", bank=f"2,{desc_bank},1",
                    cpu=f"map ${map_ptr:04X}; descriptors ${desc_ptr:04X}; aux ${aux_ptr:04X}", file_offset=None,
                    encoding="derived from descriptor low3 class, high5 group, bank1 aux mask table",
                    decoded_format="u8_solid_flags_row_major",
                    method="static $DF48 tile solidity: solid = aux[tile>>3] & (0x80>>(tile&7))",
                    evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=15]", "fixed:$DF48-$E03A", "bank1:$BA18 aux table"],
                    dimensions={"width_tiles": W, "height_tiles": H})
        self.record("raw.room15.map", "raw_rom_bytes", "raw/room15_map.bin", bank=2, cpu=f"${map_ptr:04X}",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000), encoding="raw ROM", decoded_format="bytes",
                    method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(map_data)})
        self.record("raw.room15.descriptors", "raw_rom_bytes", "raw/room15_descriptors.bin", bank=desc_bank, cpu=f"${desc_ptr:04X}",
                    file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000), encoding="raw ROM",
                    decoded_format="17-byte descriptors", method="direct ROM slice covering max descriptor index used by room 15 map",
                    evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(raw_desc)})
        self.record("raw.room15.collision_aux", "raw_rom_bytes", "raw/room15_collision_aux.bin", bank=1, cpu=f"${aux_ptr:04X}",
                    file_offset=0x4000 + (aux_ptr - 0x8000), encoding="raw ROM", decoded_format="32-byte collision group mask table",
                    method="direct ROM slice of room header aux pointer 1", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=15]"],
                    dimensions={"bytes": len(aux)})
        self.record("raw.room15.header", "raw_rom_bytes", "raw/room15_header.bin", bank=1, cpu=f"${header_ptr:04X}",
                    file_offset=0x4000 + (header_ptr - 0x8000), encoding="raw ROM", decoded_format="22-byte room header",
                    method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=15]"], dimensions={"bytes": 22})
        # palettes (generic room palette block: bytes 0..2 override sprite palette positions 29..31;
        # variants at 3 + i*13 expanded with universal backdrop $0D)
        ptr = int(hdr["palette_block_pointer"].replace("$", ""), 16)
        block = self.b1(ptr, 3 + 3 * 13)
        variants = [list(block[3 + i * 13: 3 + (i + 1) * 13]) for i in range(3)]
        v0 = variants[0]
        bg = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6], 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
        bg_doc = {"palette_id": "palette.room15_bg", "format": "nes_2c02_color_indices", "colors": bg, "variants": variants,
                  "variant_selected_initially": 0,
                  "source": {"rom": self.rom_hash, "bank": 1, "cpu": f"${ptr:04X}=block; variant0 ${ptr+3:04X}-${ptr+15:04X}",
                             "prg_offset": 0x4000 + (ptr - 0x8000)},
                  "decoding_method": "room palette block ($BDD6): 3-byte sprite override + 3 x 13-byte variants; variant expanded with backdrop $0D",
                  "evidence_refs": [f"bank1:${ptr:04X}-${ptr+41:04X}", "bank1:$BDD6-$BE6D"], "confidence": "STATIC"}
        base_sp = list(self.b15(0xC1D2, 16))  # full 32-color palette read as 16 bg + 16 sprite? b15(0xC1D2,16) returns indices 16..31 (sprite palette)
        sp = list(base_sp)
        # block bytes 0..2 override palette RAM indices 29..31 == sprite palette positions 13..15
        sp[13:16] = list(block[0:3])
        sp_doc = {"palette_id": "palette.room15_sprites", "format": "nes_2c02_color_indices", "colors": sp,
                  "source": {"rom": self.rom_hash, "bank": "15,1",
                             "cpu": f"$C1D2-$C1E1 base stream + bank1 ${ptr:04X}-${ptr+2:04X} room override",
                             "prg_offset": 15 * 0x4000 + (0xC1D2 - 0xC000)},
                  "decoding_method": "fixed-bank $C1D0/$D98B sprite palette stream with $BDD6 room block bytes 0..2 override at palette indices 29..31",
                  "evidence_refs": ["fixed:$C19F-$C1D0", "fixed:$C1D2-$C1E1", "bank1:$BDD6-$BE6D", f"bank1:${ptr:04X}-${ptr+2:04X}"],
                  "confidence": "STATIC"}
        self.write_json("palettes/bg_room15.json", bg_doc)
        self.write_json("palettes/sprite_room15.json", sp_doc)
        for rel, rid, cpu, bank in [("palettes/bg_room15.json", "palette.room15_bg", f"${ptr:04X}", "1"),
                                     ("palettes/sprite_room15.json", "palette.room15_sprites", "$C1D2+$BDD6 override", "15,1")]:
            self.records = [r for r in self.records if r["resource_id"] != rid]
            self.records.append({"resource_id": rid, "type": "palette", "source_rom_sha256": self.rom_hash,
                                 "source_bank": bank, "source_cpu_address": cpu, "source_prg_offset": None, "source_file_offset": None,
                                 "original_encoding": "palette block / fixed stream", "decoded_format": "nes_color_indices_json",
                                 "decoded_size_bytes": (self.assets / rel).stat().st_size, "destination_path": f"assets/{rel}",
                                 "sha256": sha256_file(self.assets / rel), "decoding_method": "static palette extraction ($BDD6 expansion + sprite override)",
                                 "evidence_refs": ["phase7:room headers", "bank1:$BDD6-$BE6D", "phase12:Room 0x0F palette"], "completeness": "complete", "confidence": "STATIC"})

        # Room 15 tables
        h8 = self.b1(0x8D4B, 16 * 7)
        self.table("table.t02_handler8_bouncing", "tables/t02_handler8_bouncing.json", list(h8), stride=7, bank=1,
                   cpu="$8D4B", file_offset=self.sw_file(1, 0x8D4B),
                   semantic="16 x 7-byte T02 handler-8 records: [x_min_lo,x_min_hi,x_max_lo,x_max_hi,y_min,y_max,attr]; indexed by T02 parameter in $9924/$9991",
                   evidence=["bank1:$9924-$9AAB", "bank1:$8D4B-$8DBB", "fixed:$C200[70]=8", "phase12:Room 0x0F T02 entry 70"],
                   extra={"fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"]})
        vec = self.b1(0x9AB4, 24)
        self.table("table.t02_handler8_vectors", "tables/t02_handler8_vectors.json", list(vec), stride=1, bank=1,
                   cpu="$9AB4", file_offset=self.sw_file(1, 0x9AB4),
                   semantic="handler-8 movement/bounce vectors: offsets low $9AB4[0..3]=FE FF 01 02, high $9AB8[0..3]=FF FF 00 00 (16-bit dx), bounce $9ABC[0..15]=00 01 02 03 04 05 06 06 06 05 04 03 02 01 00 00",
                   evidence=["bank1:$9AB4-$9ACB", "bank1:$9991-$9AAB"])
        lift = self.b0(0x9DA6, 9 * 6)
        self.table("table.script_lift_rooms", "tables/script_lift_rooms.json", list(lift), stride=6, bank=0,
                   cpu="$9DA6", file_offset=self.sw_file(0, 0x9DA6),
                   semantic="9 x 6-byte room table for handler $9DDC: [room_id, world_x_lo, world_x_hi, y_top/init, y_alt/bottom, flag_enable]; room 0x2F uses two entries with $9D>=6 selecting the second",
                   evidence=["bank0:$9DA6-$9DDB", "bank0:$9DDC-$9FED"],
                   extra={"fields": ["room_id", "world_x_lo", "world_x_hi", "y_top", "y_alt", "flag_enable"]})

        # B85A/B86E cooldown Y offset table used by B8C5 ambient drawing ($BA6F reads $B86E,Y)
        cooldown_y = self.b0(0xB86E, 16)
        self.table("table.b8c5_cooldown_y_offsets", "tables/b8c5_cooldown_y_offsets.json", list(cooldown_y), stride=1, bank=0,
                   cpu="$B86E", file_offset=self.sw_file(0, 0xB86E),
                   semantic="16-byte ambient draw Y offset table indexed by cooldown $058A ($BA6F-$BA77): 00 FD FA F7 F4 F2 F0 EE ED EC EB EA E9 E8 E8 E8",
                   evidence=["bank0:$BA4B-$BAC9", "bank0:$B86E-$B87D"])
        # hidden-secret star sprite tile animation sequence ($FCB6, 7 entries; index = $0773>>2, $0773 0..27)
        stile = self.b15(0xFCB6, 7)
        self.table("table.secret_tile_sequence", "tables/secret_tile_sequence.json", list(stile), stride=1, bank=15,
                   cpu="$FCB6", file_offset=self.fx_file(0xFCB6),
                   semantic="7-byte hidden-secret star tile ping-pong sequence: 4F 50 51 52 51 50 4F indexed by ($0773>>2); $0773 increments per scan mod 28",
                   evidence=["bank13:$B360-$B36B", "bank13:$B31F-$B32E", "fixed:$FCB6-$FCBC"])
        # auxiliary script stream room 15
        ptr_s = int(hdr["aux_pointer_2"].replace("$", ""), 16)
        raw, entries = self.decode_stream_room15(ptr_s)
        self.table("table.aux_script_stream_room15", "tables/aux_script_stream_room15.json", list(raw), stride=1, bank=1,
                   cpu=f"${ptr_s:04X}", file_offset=self.sw_file(1, ptr_s),
                   semantic="Room 0x0F auxiliary per-frame script stream: 2-byte handler pointers (+ handler-owned parameter bytes), 00 00 terminator",
                   evidence=[f"bank1:${ptr_s:04X}-${ptr_s+len(raw)-1:04X}", "fixed:$F482-$F4B7"]
                   + [f"bank0:{e['handler_cpu']}" for e in entries if e["handler_bank"] == 0]
                   + ["fixed:$F9DE->bank14:$BEE1", "bank0:$9DDC/$99FD/$B036"],
                   extra={"terminator_hex": raw[-2:].hex(), "entry_count": len(entries)})
        stream_meta = {
            "schema": "rom-inspector-phase12-room15-stream/1",
            "room_id": 15, "stream_cpu": f"${ptr_s:04X}", "stream_bank": 1,
            "stream_resource": "table.aux_script_stream_room15", "stream_length": len(raw),
            "dispatch_cpu": "$F48A", "terminator_hex": raw[-2:].hex(), "entries": entries,
            "evidence_refs": ["fixed:$F482-$F4B7", "fixed:$F4E1-$F507", "fixed:$F4B8-$F4DA", "bank0:$8966/$87E4/$9DDC/$99FD/$B036",
                              "fixed:$F9DE", "bank14:$BEE1"],
        }
        self.write_json("metadata/room15_stream.json", stream_meta)
        self.record("metadata.room15_stream", "json_decoded_metadata", "metadata/room15_stream.json",
                    bank="1,0,14,15", cpu=f"${ptr_s:04X}", file_offset=self.sw_file(1, ptr_s),
                    encoding="2-byte handler pointers + handler parameters, 00 00 terminator", decoded_format="json",
                    method="static decode following fixed shims and bank-0/bank-14 handlers",
                    evidence=["fixed:$F482-$F4B7", "bank0:$9DDC/$99FD/$B036", "bank14:$BEE1"])

        # Room 15 T02/T13 metadata
        t02 = [e for e in inv["t02_script_table"]["entries"] if e["room_id"] == ROOM]
        t13_recs = [r for r in inv["t13_object_graphics"]["records"] if r["room_id"] == ROOM]
        t13_objs = []
        for slot_i, r in enumerate(t13_recs):
            rawr = bytes.fromhex(r["raw_record_hex"]); slot = 4 + slot_i
            t13_objs.append({"record_index": r["record_index"], "object_index": slot,
                             "rom_table_cpu": r["table_cpu_address"], "rom_record_hex": r["raw_record_hex"],
                             "world_x": rawr[1] | (rawr[2] << 8), "screen_y": rawr[3],
                             "source_tiles_cpu": f"${rawr[4] | (rawr[5] << 8):04X}", "source_tiles_bank": 3,
                             "tile_base": 0xD7 + 4 * slot,
                             "compact_ram_address": f"${0x05CD + 5 * r['record_index']:04X}",
                             "compact_y_ram_address": f"${0x05CD + 5 * r['record_index'] + 3:04X}",
                             "item_use_jump_index": rawr[6], "item_use_transition_selector": rawr[9],
                             "evidence": [f"phase7:t13_object_graphics.records[{r['record_index']}]", "bank0:$888D-$8965"]})
        meta = {
            "schema": "rom-inspector-phase12-room15/1", "room_id": 15, "width_in_4tile_blocks": wb,
            "dimensions_px": {"width": wb * 32, "height": 192},
            "header": {k: hdr[k] for k in ["header_pointer", "raw_header_hex", "width_in_4tile_blocks", "start_coord_word",
                                           "start_coord_word_hex", "descriptor_table_pointer", "descriptor_table_bank",
                                           "exit_list_pointer_1", "exit_list_pointer_2", "aux_pointer_1", "palette_block_pointer",
                                           "inline_chr_list_pointer", "description_text_pointer", "aux_pointer_2", "map_pointer"]},
            "room_scripts_t02": t02, "t13_objects": t13_objs,
            "load": {"ticks": 14, "width_blocks": wb, "start_coord": hdr["start_coord_word"],
                     "script_table_start_index": t02[0]["table_index"], "script_table_end_index": t02[-1]["table_index"] + 1,
                     "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
                     "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
                     "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0]},
            "evidence_refs": ["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics",
                              "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C"],
        }
        self.write_json("metadata/room15_metadata.json", meta)
        self.record("metadata.room15", "json_decoded_metadata", "metadata/room15_metadata.json", bank="1,2,5,fixed",
                    cpu=f"${header_ptr:04X};${map_ptr:04X};T02/T13", file_offset=None,
                    encoding="mixed ROM structures", decoded_format="json_metadata",
                    method="Phase-7 room inventory + direct ROM decode",
                    evidence=["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics"])

        # Room 13 rendering metadata (handler-6 sprite drawing parameters + palette override provenance)
        h6 = self.b1(0x8E94, 16 * 8)
        rec3 = h6[3 * 8:4 * 8]
        r13 = {
            "schema": "rom-inspector-phase12-room13-rendering/1", "room_id": 13,
            "chr_resource": "chr.room13", "tilemap_ref": "tilemap.room13",
            "bg_palette_ref": "palette.room13_bg", "sprite_palette_ref": "palette.room13_sprites",
            "t02_handler6_draw": {
                "source_cpu": "$9734-$984E", "sprite_y_table_cpu": "$8E98+param*8", "tile_base_cpu": "$9811-$9819 (+$9C, +2 on odd frame bit1)",
                "tile_base_even": 0x9C, "tile_base_odd": 0x9E,
                "attr_cpu": "$9800-$980C (table byte 5; +$40 when direction == 1)",
                "direction_table": "$8E99/$8E9A? $8E98+param*8+5 attr, +4 screen_y, +6 interval, +7 meter",
                "entry_3": {"table_entry_index": 3, "table_bytes_hex": rec3.hex(),
                            "x_min": rec3[0] | (rec3[1] << 8), "x_max": rec3[2] | (rec3[3] << 8),
                            "screen_y": rec3[4], "sprite_attr": rec3[5], "move_interval": rec3[6], "meter_add": rec3[7]},
                "draw_rules": "D931 when direction == 1 (tile base+1 at x, base at x+8, attr|=$40); D8D8 when direction == $FF (base at x, base+1 at x+8); in-range when ((screen_x_hi+1)&0xFF) < 3; 2 sprites (or wrap path)",
            },
            "room_script_stream_ref": "table.aux_script_stream_room13",
            "script_meter_objects_draw": {"source_cpu": "$87E4-$882C", "tile_base_cpu": "$8804-$880D ((frame>>2)&2)+$84",
                                          "attr_cpu": "$87FA-$8802 (((frame<<2)&$40)|1)", "y_values": "param_y-8 and param_y",
                                          "sprites_per_object": 2, "meter_add": 2},
            "ambient_b8c5_draw": {"source_cpu": "$BA4B-$BAC9", "tile_base_star": 0xBC, "tile_base_anim": "0xC0 + ((frame>>3)&1)*4",
                                   "attr": 3, "y_table_cpu": "$B86E+cooldown", "quad": "D7DD 2x2"},
            "hidden_secret_draw": {"source_cpu": "bank13 $B31F loop", "tile_cpu": "animation tile $50/$52 (frame-dependent)", "attr": 0x10, "sprites": 1},
            "evidence_refs": ["bank1:$9734-$984E", "bank1:$8E94", "bank0:$87E4-$882C", "bank0:$BA4B-$BAC9"],
        }
        self.write_json("metadata/room13_rendering.json", r13)
        self.record("metadata.room13_rendering", "json_decoded_metadata", "metadata/room13_rendering.json",
                    bank="1,0,15", cpu="$9734/$87E4/$BA4B", file_offset=None,
                    encoding="static drawing routine analysis", decoded_format="json",
                    method="static disassembly of Room 0x0D drawing routines",
                    evidence=["bank1:$9734-$984E", "bank0:$87E4-$882C", "bank0:$BA4B-$BAC9"])

    def decode_stream_room15(self, bank1_ptr: int) -> tuple[bytes, list[dict]]:
        data = self.b1(bank1_ptr, 96)
        off = 0; entries = []; idx = 0
        handler_by_shim = {
            0xF4E1: (0x87E4, 0), 0xB88B: (0xB88B, 0), 0x8966: (0x8966, 0), 0xF4B8: (0xB8A3, 8),
            0xAE0B: (0xAE0B, 0), 0x9390: (0x9390, 0), 0xBDE3: (0xBDE3, 0),
            0x9DDC: (0x9DDC, 0), 0xF9DE: (0xBEE1, 14), 0x99FD: (0x99FD, 0), 0xB036: (0xB036, 0),
        }
        while True:
            if off + 2 > len(data):
                raise SystemExit(f"room15 stream ${bank1_ptr:04X} unterminated")
            lo = data[off]; hi = data[off + 1]
            if hi == 0:
                return data[:off + 2], entries
            shim = lo | (hi << 8)
            if shim in OLD_SHIMS:
                kind, n = OLD_SHIMS[shim]
            elif shim in NEW_SHIMS:
                kind, n = NEW_SHIMS[shim]
            else:
                raise SystemExit(f"unknown room15 stream shim ${shim:04X} at ${bank1_ptr + off:04X}")
            params_raw = data[off + 2: off + 2 + n]
            off += 2 + n
            hcpu, hbank = handler_by_shim[shim]
            params = {}
            if kind == "meter_bonus_object":
                params = {"world_x": params_raw[0] | (params_raw[1] << 8), "screen_y": params_raw[2]}
            elif kind == "oam_priority_pass":
                params = {"priority_threshold": params_raw[0]}
            entries.append({
                "id": f"stream{idx:02d}", "order": idx, "stream_offset": off - 2 - n,
                "handler_shim_cpu": f"${shim:04X}", "handler_cpu": f"${hcpu:04X}",
                "handler_bank": hbank, "kind": kind, "parameters": params,
                "parameter_bytes_hex": params_raw.hex(),
            })
            idx += 1

    # -- SFX descriptors -------------------------------------------------
    def extract_sfx_descriptors(self) -> None:
        fixed = self.b15(0xF9AE, 24); fallback = self.b15(0xF9C3, 16)
        for sfx_id, context in [(14, "Room 0x0F lift object $9DDC engagement -> $F98D(A=$0E)"),
                                 (18, "Room 0x0F lift object $9DDC arrival / pickup -> $F98D(A=$12)"),
                                 (3, "Player lift coupling in player_update $82C1-$82CD: overlap && lift mode != 0 -> $F98D(A=3) every frame")]:
            doc = {
                "sound_id": f"sfx.{sfx_id}", "original_sfx_id": sfx_id, "format": "sfx_request_descriptor",
                "request_api_cpu": "$F98D",
                "channel_slot_nibble_from_f9ae": hex(fixed[sfx_id]) if sfx_id < len(fixed) else None,
                "fallback_channel_table_cpu": "$F9C3 indexed by current music/channel state $03CE",
                "fallback_table_hex": fallback.hex(),
                "source": {"rom": self.rom_hash, "sfx_request_table_cpu": f"$F9AE[{sfx_id}]",
                           "request_routine_cpu": "$F98D-$F9AD"},
                "reproduction": {"kind": "request_exact_and_register_model", "exact_event": f"sound event id {sfx_id}", "context": context},
                "evidence_refs": ["fixed:$F98D-$F9AD", "fixed:$F9AE", "fixed:$F9C3", "bank0:$9DDC-$9FED"],
                "confidence": "request OBSERVED (static call sites); driver register behavior covered by generic ApuDriverCore",
            }
            rel = f"audio/sfx_{sfx_id}.json"
            self.write_json(rel, doc)
            self.record(f"audio.sfx_{sfx_id}", "sound_effect_descriptor", rel, bank=15,
                        cpu=f"$F98D/$F9AE[{sfx_id}]", file_offset=None,
                        encoding="SFX request table entry", decoded_format="json_audio_descriptor",
                        method="static request descriptor extraction", evidence=["phase4:SFX trigger API", "fixed:$F98D-$F9AD", "bank0:$9DDC"],
                        completeness="request_exact", confidence="STATIC")

    # -- manifest --------------------------------------------------------
    def extract(self) -> None:
        self.extract_chr_timeline()
        self.extract_room15()
        self.extract_sfx_descriptors()
        # Composite/derived Phase 12 resources carry the bank-relative PRG and ROM file offset of their
        # primary ROM source anchor (noted per record); direct-slice resources already have exact offsets.
        anchors = {
            "palette.room15_bg": (0x4000 + (0xB9EE - 0x8000), 16 + 0x4000 + (0xB9EE - 0x8000)),          # bank1 $B9EE room palette block
            "palette.room15_sprites": (15 * 0x4000 + (0xC1D2 - 0xC000), 16 + 15 * 0x4000 + (0xC1D2 - 0xC000)),  # fixed $C1D2 sprite stream base (+bank1 override)
            "chr.room13": (15 * 0x4000 + (0xDE1C - 0xC000), 16 + 15 * 0x4000 + (0xDE1C - 0xC000)),       # fixed $DE1C CHR loader table anchor
            "chr.room15": (15 * 0x4000 + (0xDE1C - 0xC000), 16 + 15 * 0x4000 + (0xDE1C - 0xC000)),
            "metadata.chr_timeline_phase12": (15 * 0x4000 + (0xDD59 - 0xC000), 16 + 15 * 0x4000 + (0xDD59 - 0xC000)),  # fixed $DD59 loader op table
            "collision.room15": (2 * 0x4000 + (0x8B95 - 0x8000), 16 + 2 * 0x4000 + (0x8B95 - 0x8000)),     # bank2 $8B95 map anchor
            "metadata.room15": (0x4000 + (0xA821 - 0x8000), 16 + 0x4000 + (0xA821 - 0x8000)),              # bank1 $A821 header anchor
            "metadata.room13_rendering": (0x4000 + (0x9734 - 0x8000), 16 + 0x4000 + (0x9734 - 0x8000)),    # bank1 $9734 handler-6 anchor
            "audio.sfx_14": (15 * 0x4000 + (0xF98D - 0xC000), 16 + 15 * 0x4000 + (0xF98D - 0xC000)),       # fixed $F98D SFX request routine anchor
            "audio.sfx_18": (15 * 0x4000 + (0xF98D - 0xC000), 16 + 15 * 0x4000 + (0xF98D - 0xC000)),
            "audio.sfx_3": (15 * 0x4000 + (0xF98D - 0xC000), 16 + 15 * 0x4000 + (0xF98D - 0xC000)),
        }
        for r in self.records:
            if r["resource_id"] in anchors and r.get("source_prg_offset") is None:
                prg_off, file_off = anchors[r["resource_id"]]
                r["source_prg_offset"] = prg_off; r["source_file_offset"] = file_off
                r["notes"] = (r.get("notes") or "") + (" " if r.get("notes") else "") + "source_prg_offset/source_file_offset are the primary ROM source anchor for this derived/composite payload (see decoding_method/source)."
        self.records = sorted(self.records, key=lambda r: r["resource_id"])
        manifest = {
            "schema": "rom-inspector-phase12-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "base": "Phase 8/9/10/11 resources (extract_assets.py, extract_phase9_assets.py, extract_phase10_assets.py, extract_phase11_assets.py) + Phase 12 Room 0x0F scene assets, Room 0x0D/0x0F CHR-RAM reconstructions, T02 handler-8/script tables and new script handlers (extract_phase12_assets.py)",
            "phase7_chr_references": self.manifest.get("phase7_chr_references", {}),
            "generated_by": "tools/game_ir/extract_assets.py + extract_phase9_assets.py + extract_phase10_assets.py + extract_phase11_assets.py + extract_phase12_assets.py",
            "deterministic": True, "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records), "resources": self.records, "files": sorted(set(self.files)),
        }
        jwrite(self.manifest_path, manifest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE12_REL / "vertical_slice"))
    args = ap.parse_args()
    ex = Phase12Extractor(Path(args.repo_root).resolve(), Path(args.out_root).resolve())
    ex.extract()
    print(f"phase12 assets extended: {len(ex.records)} resources, {len(ex.files)} files in {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
