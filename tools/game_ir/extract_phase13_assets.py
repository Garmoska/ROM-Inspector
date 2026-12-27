"""Phase 13 additive resource extraction: mine/elevator rooms 0x11, 0x2D, 0x2E, 0x2F.

ROM-only reconstruction.  Run after the Phase 8/9/10/11/12 extractors for the
same --out-root.  No emulator capture byte is read or used as reconstruction
input.

Adds for each target room: tilemap (tiles/attributes), collision map, raw
header/map/descriptor/aux slices, background + sprite palettes, ROM-only
CHR-RAM image (ordinary room-change timeline along the natural visit path),
decoded room-script stream and JSON metadata.  Also adds the T02 handler
tables needed by the target rooms (handlers 5, 9, 10, 12 and the full 26-entry
handler-8 table), the fixed-bank visited-flag group/mask tables, and the SFX
request descriptor for SFX 16.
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
PHASE13_REL = "output/semantic-model-v2/phase-13"
ASSET_VERSION = "phase13-assets/1"

ROOMS = [
    (17, "room11", "0x11"),
    (45, "room2d", "0x2D"),
    (46, "room2e", "0x2E"),
    (47, "room2f", "0x2F"),
]

# Stream handler shims used by the four target rooms (fixed-bank dispatcher $F48A).
SHIMS = {
    0xF4E1: ("meter_bonus_object", 3),
    0x8966: ("t13_slot_scan", 0),
    0xF4DB: ("oam_priority_pass_alt", 1),
    0x9DDC: ("vertical_lift_object", 0),
    0xF9D6: ("ambient_bank14_effect_befc", 0),
    0xF9DE: ("ambient_bank14_effect_bee1", 0),
    0xF9E6: ("ambient_bank14_effect_bed4", 0),
    0xBAFC: ("control_machine_draw", 0),
    0x87C7: ("region_decor_b1_room2d", 0),
    0x87A5: ("region_decor_b1_room11", 0),
    0xFC2B: ("bank8_presentation", 0),
    0xA30D: ("decor_animation_room11", 0),
    0xA2F9: ("decor_animation_room2f", 0),
    0x95DA: ("bridge_animation", 0),
    0xB252: ("bonus_entity_group_room11", 0),
    0xB129: ("bonus_entity_group_room2f", 0),
    0x99A2: ("mine_cart_trigger", 0),
    0xB43F: ("dragon_egg_lair_effect", 0),
    0x9D1B: ("dynamite_blast_sequence", 0),
}

HANDLER_BY_SHIM = {
    0xF4E1: (0x87E4, 0), 0x8966: (0x8966, 0), 0xF4DB: (0xB8D3, 8), 0x9DDC: (0x9DDC, 0),
    0xF9D6: (0xBEFC, 14), 0xF9DE: (0xBEE1, 14), 0xF9E6: (0xBED4, 14),
    0xBAFC: (0xBAFC, 0), 0x87C7: (0x87C7, 0), 0x87A5: (0x87A5, 0), 0xFC2B: (0xB9FA, 8),
    0xA30D: (0xA30D, 0), 0xA2F9: (0xA2F9, 0), 0x95DA: (0x95DA, 0),
    0xB252: (0xB252, 0), 0xB129: (0xB129, 0), 0x99A2: (0x99A2, 0),
    0xB43F: (0xB43F, 0), 0x9D1B: (0x9D1B, 0),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Phase13Extractor:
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
            raise SystemExit("run extract_assets.py, extract_phase9/10/11/12_assets.py --out-root <dir> first")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.records = [r for r in self.manifest["resources"] if r["resource_id"] not in self.p13_ids()]
        self.files = [f for f in self.manifest["files"] if f not in self.p13_files()]

    @staticmethod
    def p13_ids() -> set[str]:
        ids = set()
        for _, tag, _ in ROOMS:
            ids |= {
                f"tilemap.{tag}.tiles", f"tilemap.{tag}.attrs", f"collision.{tag}",
                f"raw.{tag}.header", f"raw.{tag}.map", f"raw.{tag}.descriptors", f"raw.{tag}.collision_aux",
                f"palette.{tag}_bg", f"palette.{tag}_sprites", f"chr.{tag}",
                f"metadata.{tag}", f"metadata.{tag}_stream", f"table.aux_script_stream_{tag}",
            }
        ids |= {
            "table.t02_handler5_oscillating", "table.t02_handler9_wander", "table.t02_handler9_vectors",
            "table.t02_handler10_moving", "table.t02_handler12_visited_bonus",
            "table.t02_handler8_bouncing_26", "table.t02_visited_flag_groups", "table.t02_visited_flag_masks",
            "metadata.chr_timeline_phase13", "audio.sfx_16", "audio.sfx_8",
        }
        return ids

    @staticmethod
    def p13_files() -> set[str]:
        files = {"metadata/chr_timeline_phase13.json", "audio/sfx_16.json", "audio/sfx_8.json", "tables/t02_handler8_bouncing_26.json",
                 "tables/t02_handler5_oscillating.json", "tables/t02_handler9_wander.json",
                 "tables/t02_handler9_vectors.json", "tables/t02_handler10_moving.json",
                 "tables/t02_handler12_visited_bonus.json", "tables/t02_visited_flag_groups.json",
                 "tables/t02_visited_flag_masks.json"}
        for _, tag, _ in ROOMS:
            files |= {
                f"tilemaps/{tag}_tiles.bin", f"tilemaps/{tag}_attributes.bin", f"tilemaps/{tag}_collision.bin",
                f"raw/{tag}_header.bin", f"raw/{tag}_map.bin", f"raw/{tag}_descriptors.bin", f"raw/{tag}_collision_aux.bin",
                f"palettes/bg_{tag}.json", f"palettes/sprite_{tag}.json", f"graphics/chr_{tag}.bin",
                f"metadata/{tag}_metadata.json", f"metadata/{tag}_stream.json", f"tables/aux_script_stream_{tag}.json",
            }
        return files

    @staticmethod
    def sw_file(bank: int, cpu: int) -> int:
        return bank * 0x4000 + (cpu - 0x8000)

    @staticmethod
    def fx_file(cpu: int) -> int:
        return 15 * 0x4000 + (cpu - 0xC000)

    def b1(self, cpu: int, n: int) -> bytes:
        return self.banks[1][cpu - 0x8000: cpu - 0x8000 + n]

    def b0(self, cpu: int, n: int) -> bytes:
        return self.banks[0][cpu - 0x8000: cpu - 0x8000 + n]

    def b15(self, cpu: int, n: int) -> bytes:
        return self.banks[15][cpu - 0xC000: cpu - 0xC000 + n]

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
             "Phase 7 room-0 full reconstruction"),
            ("room_0e_visit1", 14, od.discover_room_change_ops(prg, 14, prefix="V1R14"), "ordinary room_change 0 -> 0x0E"),
            ("room_0f_visit1", 15, od.discover_room_change_ops(prg, 15, prefix="V1R15"), "ordinary room_change 0x0E -> 0x0F"),
            ("room_11_visit1", 17, od.discover_room_change_ops(prg, 17, prefix="V2R17"), "ordinary room_change 0x0F -> 0x11 (bottom-right exit record $C76F)"),
            ("room_2d_visit1", 45, od.discover_room_change_ops(prg, 45, prefix="V2R45"), "ordinary room_change 0x11 -> 0x2D (bottom exit record $C77B, world_x<=1000)"),
            ("room_2e_visit1", 46, od.discover_room_change_ops(prg, 46, prefix="V2R46"), "ordinary room_change 0x2D -> 0x2E (bottom exit record $C856)"),
            ("room_2f_visit1", 47, od.discover_room_change_ops(prg, 47, prefix="V2R47"), "ordinary room_change 0x2E -> 0x2F (bottom exit record $C85F)"),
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
            })
        timeline_doc = {
            "schema": "rom-inspector-phase13-chr-timeline/1",
            "source_rom_sha256": self.rom_hash,
            "method": "generic chr_operation_discovery room-change operation catalog applied in natural visit order (Room 0 -> 0x0E -> 0x0F -> 0x11 -> 0x2D -> 0x2E -> 0x2F) over the Phase 7 ROM-only room-0 reconstruction; no capture bytes read",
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
            "evidence_refs": ["phase7:chr_operation_discovery", "rom_inspector.chr_ram_timeline.ChrRamTimeline",
                              "phase13:room_11/2d/2e/2f CHR states"],
        }
        self.write_json("metadata/chr_timeline_phase13.json", timeline_doc)
        self.record("metadata.chr_timeline_phase13", "json_decoded_metadata", "metadata/chr_timeline_phase13.json",
                    bank="7,15,0,2,3,5", cpu="CHR-RAM loader tables $DD59/$DE1C/$DEBF/$DEA2/$DF48 + room inline lists",
                    file_offset=None, encoding="ordered CHR write operations", decoded_format="json",
                    method="ROM-only generic operation discovery + temporal ChrRamTimeline replay",
                    evidence=["bank0:$C1E3/$C500/$8444", "fixed:$DD59/$DE1C/$DEBF/$DEA2",
                              "phase7:room_chr_catalog_static.json", "phase13:chr operation timeline"])
        for state_id, rid_name, filename, label in [
            ("room_11_visit1", "chr.room11", "graphics/chr_room11.bin", "Room 0x11 stable state after ordinary room_change 0x0F -> 0x11"),
            ("room_2d_visit1", "chr.room2d", "graphics/chr_room2d.bin", "Room 0x2D stable state after ordinary room_change 0x11 -> 0x2D"),
            ("room_2e_visit1", "chr.room2e", "graphics/chr_room2e.bin", "Room 0x2E stable state after ordinary room_change 0x2D -> 0x2E"),
            ("room_2f_visit1", "chr.room2f", "graphics/chr_room2f.bin", "Room 0x2F stable state after ordinary room_change 0x2E -> 0x2F"),
        ]:
            img = images[state_id]
            self.write_bytes(filename, img)
            st = next(x for x in states if x["state_id"] == state_id)
            self.record(rid_name, "chr_ram_image", filename, bank="7,15,0,2,3,5",
                        cpu="CHR-RAM $0000-$1FFF", file_offset=None,
                        encoding="NES 2bpp CHR-RAM reconstructed from ROM-resident loader tables/streams",
                        decoded_format="nes_chr_ram_2bpp_2_pattern_tables",
                        method=f"ROM-only ChrRamTimeline replay of generic room-change operation catalog through {state_id} ({st['operation_count']} operations)",
                        evidence=["phase13:metadata/chr_timeline_phase13.json", "phase7:room_chr_catalog_static.json",
                                  f"phase13:state {state_id} operations={st['operation_count']}"],
                        dimensions={"bytes": 8192, "tiles": 512, "pattern_tables": 2},
                        notes=f"{label}; SHA-256 {st['sha256']}")

    # -- generic room extraction ----------------------------------------
    def extract_room(self, ROOM: int, tag: str, hex_id: str) -> None:
        inv = self.inventory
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
            raise SystemExit(f"room {hex_id} map bytes disagree with Phase 7 inventory")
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
        self.write_bytes(f"tilemaps/{tag}_tiles.bin", bytes(tiles))
        self.write_bytes(f"tilemaps/{tag}_attributes.bin", bytes(attrs))
        self.write_bytes(f"tilemaps/{tag}_collision.bin", bytes(collision))
        self.write_bytes(f"raw/{tag}_map.bin", map_data)
        self.write_bytes(f"raw/{tag}_descriptors.bin", raw_desc)
        self.write_bytes(f"raw/{tag}_collision_aux.bin", aux)
        self.write_bytes(f"raw/{tag}_header.bin", header_raw)
        self.record(f"tilemap.{tag}.tiles", "tilemap_tiles", f"tilemaps/{tag}_tiles.bin", bank=2,
                    cpu=f"${map_ptr:04X} map + bank {desc_bank} ${desc_ptr:04X} descriptors",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000),
                    encoding="map bytes index 17-byte descriptors (16 tiles row-major + attr)",
                    decoded_format="u8_tile_ids_row_major", method=f"generic descriptor expansion for room {hex_id}",
                    evidence=[f"phase7:room_descriptor_inventory.json#room_maps[room_id={ROOM}]"],
                    dimensions={"width_tiles": W, "height_tiles": H})
        self.record(f"tilemap.{tag}.attrs", "tilemap_attributes", f"tilemaps/{tag}_attributes.bin", bank=desc_bank,
                    cpu=f"${desc_ptr:04X}+idx*17+16", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                    encoding="1 attribute byte per 17-byte tile descriptor", decoded_format="u8_attribute_bytes",
                    method="descriptor byte 16 per map block",
                    evidence=[f"phase7:room_descriptor_inventory.json#room_maps[room_id={ROOM}]"],
                    dimensions={"width_blocks": wb, "height_blocks": hb})
        self.record(f"collision.{tag}", "collision_tilemap", f"tilemaps/{tag}_collision.bin", bank=f"2,{desc_bank},1",
                    cpu=f"map ${map_ptr:04X}; descriptors ${desc_ptr:04X}; aux ${aux_ptr:04X}", file_offset=None,
                    encoding="derived from descriptor low3 class, high5 group, bank1 aux mask table",
                    decoded_format="u8_solid_flags_row_major",
                    method="static $DF48 tile solidity: solid = aux[tile>>3] & (0x80>>(tile&7))",
                    evidence=[f"phase7:room_descriptor_inventory.json#room_headers[room_id={ROOM}]", "fixed:$DF48-$E03A", f"bank1:${aux_ptr:04X} aux table"],
                    dimensions={"width_tiles": W, "height_tiles": H})
        self.record(f"raw.{tag}.map", "raw_rom_bytes", f"raw/{tag}_map.bin", bank=2, cpu=f"${map_ptr:04X}",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000), encoding="raw ROM", decoded_format="bytes",
                    method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(map_data)})
        self.record(f"raw.{tag}.descriptors", "raw_rom_bytes", f"raw/{tag}_descriptors.bin", bank=desc_bank, cpu=f"${desc_ptr:04X}",
                    file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000), encoding="raw ROM",
                    decoded_format="17-byte descriptors",
                    method=f"direct ROM slice covering max descriptor index {max_idx} used by room {hex_id} map",
                    evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(raw_desc)})
        self.record(f"raw.{tag}.collision_aux", "raw_rom_bytes", f"raw/{tag}_collision_aux.bin", bank=1, cpu=f"${aux_ptr:04X}",
                    file_offset=0x4000 + (aux_ptr - 0x8000), encoding="raw ROM", decoded_format="32-byte collision group mask table",
                    method="direct ROM slice of room header aux pointer 1",
                    evidence=[f"phase7:room_descriptor_inventory.json#room_headers[room_id={ROOM}]"], dimensions={"bytes": len(aux)})
        self.record(f"raw.{tag}.header", "raw_rom_bytes", f"raw/{tag}_header.bin", bank=1, cpu=f"${header_ptr:04X}",
                    file_offset=0x4000 + (header_ptr - 0x8000), encoding="raw ROM", decoded_format="22-byte room header",
                    method="direct ROM slice", evidence=[f"phase7:room_descriptor_inventory.json#room_headers[room_id={ROOM}]"], dimensions={"bytes": len(header_raw)})

        # palettes
        ptr = int(hdr["palette_block_pointer"].replace("$", ""), 16)
        block = self.b1(ptr, 3 + 3 * 13)
        variants = [list(block[3 + i * 13: 3 + (i + 1) * 13]) for i in range(3)]
        v0 = variants[0]
        bg = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6], 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
        bg_doc = {"palette_id": f"palette.{tag}_bg", "format": "nes_2c02_color_indices", "colors": bg, "variants": variants,
                  "variant_selected_initially": 0,
                  "source": {"rom": self.rom_hash, "bank": 1, "cpu": f"${ptr:04X}=block; variant0 ${ptr+3:04X}-${ptr+15:04X}",
                             "prg_offset": 0x4000 + (ptr - 0x8000)},
                  "decoding_method": "room palette block: 3-byte sprite override + 3 x 13-byte variants; variant expanded with universal backdrop $0D",
                  "evidence_refs": [f"bank1:${ptr:04X}-${ptr+41:04X}"], "confidence": "STATIC"}
        base_sp = list(self.b15(0xC1D2, 16))
        sp = list(base_sp)
        sp[13:16] = list(block[0:3])
        sp_doc = {"palette_id": f"palette.{tag}_sprites", "format": "nes_2c02_color_indices", "colors": sp,
                  "source": {"rom": self.rom_hash, "bank": "15,1",
                             "cpu": f"$C1D2-$C1E1 base stream + bank1 ${ptr:04X}-${ptr+2:04X} room override",
                             "prg_offset": 15 * 0x4000 + (0xC1D2 - 0xC000)},
                  "decoding_method": "fixed-bank $C1D2 sprite palette stream with room block bytes 0..2 override at palette indices 29..31",
                  "evidence_refs": ["fixed:$C19F-$C1D0", "fixed:$C1D2-$C1E1", f"bank1:${ptr:04X}-${ptr+2:04X}"],
                  "confidence": "STATIC"}
        self.write_json(f"palettes/bg_{tag}.json", bg_doc)
        self.write_json(f"palettes/sprite_{tag}.json", sp_doc)
        for rel, rid, cpu, bank in [(f"palettes/bg_{tag}.json", f"palette.{tag}_bg", f"${ptr:04X}", "1"),
                                     (f"palettes/sprite_{tag}.json", f"palette.{tag}_sprites", "$C1D2+room override", "15,1")]:
            self.records = [r for r in self.records if r["resource_id"] != rid]
            self.records.append({"resource_id": rid, "type": "palette", "source_rom_sha256": self.rom_hash,
                                 "source_bank": bank, "source_cpu_address": cpu, "source_prg_offset": None, "source_file_offset": None,
                                 "original_encoding": "palette block / fixed stream", "decoded_format": "nes_color_indices_json",
                                 "decoded_size_bytes": (self.assets / rel).stat().st_size, "destination_path": f"assets/{rel}",
                                 "sha256": sha256_file(self.assets / rel), "decoding_method": "static palette extraction (room block expansion + sprite override)",
                                 "evidence_refs": ["phase7:room headers", f"bank1:${ptr:04X}-${ptr+41:04X}", f"phase13:Room {hex_id} palette"], "completeness": "complete", "confidence": "STATIC"})

        # stream
        ptr_s = int(hdr["aux_pointer_2"].replace("$", ""), 16)
        raw, entries = self.decode_stream(ptr_s)
        self.table(f"table.aux_script_stream_{tag}", f"tables/aux_script_stream_{tag}.json", list(raw), stride=1, bank=1,
                   cpu=f"${ptr_s:04X}", file_offset=self.sw_file(1, ptr_s),
                   semantic=f"Room {hex_id} auxiliary per-frame script stream: 2-byte handler pointers (+ handler-owned parameter bytes), 00 00 terminator",
                   evidence=[f"bank1:${ptr_s:04X}-${ptr_s+len(raw)-1:04X}", "fixed:$F482-$F4B7"]
                   + [f"handler:{e['handler_cpu']}" for e in entries],
                   extra={"terminator_hex": raw[-2:].hex(), "entry_count": len(entries)})
        stream_meta = {
            "schema": "rom-inspector-phase13-room-stream/1",
            "room_id": ROOM, "room_hex": hex_id, "stream_cpu": f"${ptr_s:04X}", "stream_bank": 1,
            "stream_resource": f"table.aux_script_stream_{tag}", "stream_length": len(raw),
            "dispatch_cpu": "$F48A", "terminator_hex": raw[-2:].hex(), "entries": entries,
            "evidence_refs": ["fixed:$F482-$F4B7", "fixed:$F4E1-$F507", "fixed:$F4B8-$F4DA", "fixed:$F4DB-$F4DE"],
        }
        self.write_json(f"metadata/{tag}_stream.json", stream_meta)
        self.record(f"metadata.{tag}_stream", "json_decoded_metadata", f"metadata/{tag}_stream.json",
                    bank="1,0,14,15", cpu=f"${ptr_s:04X}", file_offset=self.sw_file(1, ptr_s),
                    encoding="2-byte handler pointers + handler parameters, 00 00 terminator", decoded_format="json",
                    method="static decode following fixed shims and bank-0/bank-14 handlers",
                    evidence=["fixed:$F482-$F4B7", f"bank1:${ptr_s:04X}"])

        # T02 / T13 metadata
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
                             "item_use_jump_index": rawr[6], "special_flag_index": rawr[9]})
        meta = {
            "schema": "rom-inspector-phase13-room/1", "room_id": ROOM, "room_hex": hex_id,
            "width_in_4tile_blocks": wb, "dimensions_px": {"width": wb * 32, "height": 192},
            "header": {k: hdr[k] for k in ["header_pointer", "raw_header_hex", "width_in_4tile_blocks", "start_coord_word",
                                           "start_coord_word_hex", "descriptor_table_pointer", "descriptor_table_bank",
                                           "exit_list_pointer_1", "exit_list_pointer_2", "aux_pointer_1", "palette_block_pointer",
                                           "inline_chr_list_pointer", "description_text_pointer", "aux_pointer_2", "map_pointer"]},
            "room_scripts_t02": t02, "t13_objects": t13_objs,
            "collision_aux_hex": aux.hex(),
            "evidence_refs": ["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics",
                              "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C"],
        }
        self.write_json(f"metadata/{tag}_metadata.json", meta)
        self.record(f"metadata.{tag}", "json_decoded_metadata", f"metadata/{tag}_metadata.json", bank="1,2,5,fixed",
                    cpu=f"${header_ptr:04X};${map_ptr:04X};T02/T13", file_offset=None,
                    encoding="mixed ROM structures", decoded_format="json_metadata",
                    method="Phase-7 room inventory + direct ROM decode",
                    evidence=["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics"])

    def decode_stream(self, bank1_ptr: int) -> tuple[bytes, list[dict]]:
        data = self.b1(bank1_ptr, 160)
        off = 0; entries = []; idx = 0
        while True:
            if off + 2 > len(data):
                raise SystemExit(f"stream ${bank1_ptr:04X} unterminated")
            lo = data[off]; hi = data[off + 1]
            if hi == 0:
                return data[:off + 2], entries
            shim = lo | (hi << 8)
            if shim not in SHIMS:
                raise SystemExit(f"unknown stream shim ${shim:04X} at ${bank1_ptr + off:04X}")
            kind, n = SHIMS[shim]
            params_raw = data[off + 2: off + 2 + n]
            off += 2 + n
            hcpu, hbank = HANDLER_BY_SHIM[shim]
            params = {}
            if kind == "meter_bonus_object":
                params = {"world_x": params_raw[0] | (params_raw[1] << 8), "screen_y": params_raw[2]}
            elif kind in ("oam_priority_pass_alt",):
                params = {"priority_threshold": params_raw[0]}
            entries.append({
                "id": f"stream{idx:02d}", "order": idx, "stream_offset": off - 2 - n,
                "handler_shim_cpu": f"${shim:04X}", "handler_cpu": f"${hcpu:04X}",
                "handler_bank": hbank, "kind": kind, "parameters": params,
                "parameter_bytes_hex": params_raw.hex(),
            })
            idx += 1

    # -- new tables ------------------------------------------------------
    def extract_tables(self) -> None:
        # handler 5 (bank1 $8C8D, 30 x 5)
        h5 = self.b1(0x8C8D, 30 * 5)
        self.table("table.t02_handler5_oscillating", "tables/t02_handler5_oscillating.json", list(h5), stride=5, bank=1,
                   cpu="$8C8D", file_offset=self.sw_file(1, 0x8C8D),
                   semantic="30 x 5-byte T02 handler-5 records [world_x_lo,world_x_hi,y_min,y_max,rng_threshold]; indexed by T02 parameter in $95D5",
                   evidence=["bank1:$95D5-$9697", "bank1:$8C8D-$8D22", "phase13:T02 handler 5"],
                   extra={"fields": ["world_x_lo", "world_x_hi", "y_min", "y_max", "rng_threshold"]})
        # handler 9 (bank1 $8E01, 21 x 7)
        h9 = self.b1(0x8E01, 21 * 7)
        self.table("table.t02_handler9_wander", "tables/t02_handler9_wander.json", list(h9), stride=7, bank=1,
                   cpu="$8E01", file_offset=self.sw_file(1, 0x8E01),
                   semantic="21 x 7-byte T02 handler-9 records [x_min_lo,x_min_hi,x_max_lo,x_max_hi,y_min,y_max,attr]; indexed by T02 parameter in $9ADA",
                   evidence=["bank1:$9ADA-$9C22", "bank1:$8E01-$8E93", "phase13:T02 handler 9"],
                   extra={"fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"]})
        vec = self.b1(0x9C2B, 24)
        self.table("table.t02_handler9_vectors", "tables/t02_handler9_vectors.json", list(vec), stride=1, bank=1,
                   cpu="$9C2B", file_offset=self.sw_file(1, 0x9C2B),
                   semantic="handler-9 vectors: dx low $9C2B[4]=FE FF 01 02, dx high $9C2F[4]=FF FF 00 00 (16-bit signed dx -2,-1,+1,+2), animation/bounce $9C33[16]=00 01 02 03 04 05 06 06 06 05 04 03 02 01 00 00",
                   evidence=["bank1:$9C2B-$9C42", "bank1:$9ADA-$9C22"])
        # handler 10 (bank1 $8F94, 28 x 8; params 0..27)
        h10 = self.b1(0x8F94, 28 * 8)
        self.table("table.t02_handler10_moving", "tables/t02_handler10_moving.json", list(h10), stride=8, bank=1,
                   cpu="$8F94", file_offset=self.sw_file(1, 0x8F94),
                   semantic="28 x 8-byte T02 handler-10 records [x_min_lo,x_min_hi,x_max_lo,x_max_hi,screen_y,tile_or_attr,interval,meter_add]; indexed by T02 parameter in $9C51",
                   evidence=["bank1:$9C51-$9D59", "bank1:$8F94-$9073", "phase13:T02 handler 10"],
                   extra={"fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "screen_y", "tile_or_attr", "interval", "meter_add"]})
        # handler 12 (bank1 $9074, 9 x 3)
        h12 = self.b1(0x9074, 9 * 3)
        self.table("table.t02_handler12_visited_bonus", "tables/t02_handler12_visited_bonus.json", list(h12), stride=3, bank=1,
                   cpu="$9074", file_offset=self.sw_file(1, 0x9074),
                   semantic="9 x 3-byte T02 handler-12 records [world_x_lo,world_x_hi,screen_y]; indexed by T02 parameter in $9F13",
                   evidence=["bank1:$9F13-$9F89", "bank1:$9074-$908E", "phase13:T02 handler 12"],
                   extra={"fields": ["world_x_lo", "world_x_hi", "screen_y"]})
        # full handler-8 table: 26 entries ($8D4B-$8E00) - the Phase 12 resource covered only 16
        h8 = self.b1(0x8D4B, 26 * 7)
        self.table("table.t02_handler8_bouncing_26", "tables/t02_handler8_bouncing_26.json", list(h8), stride=7, bank=1,
                   cpu="$8D4B", file_offset=self.sw_file(1, 0x8D4B),
                   semantic="26 x 7-byte T02 handler-8 records [x_min_lo,x_min_hi,x_max_lo,x_max_hi,y_min,y_max,attr]; full table $8D4B-$8E00 (params 0..25)",
                   evidence=["bank1:$9924-$9AAB", "bank1:$8D4B-$8E00", "phase13:Room 0x2E T02 entry 314 param 25"],
                   extra={"fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"]})
        groups = self.b15(0xC200, 256)
        self.table("table.t02_visited_flag_groups", "tables/t02_visited_flag_groups.json", list(groups), stride=1, bank=15,
                   cpu="$C200", file_offset=self.fx_file(0xC200),
                   semantic="256-byte visited-flag group table indexed by $03D2 (T02 dispatch index byte; wraps mod 256): value = byte offset Y into $0774+Y",
                   evidence=["bank1:$9167-$918F", "fixed:$C200-$C2FF", "phase13:T02 visited-bit wrap analysis"])
        masks = self.b15(0xF918, 8)
        self.table("table.t02_visited_flag_masks", "tables/t02_visited_flag_masks.json", list(masks), stride=1, bank=15,
                   cpu="$F918", file_offset=self.fx_file(0xF918),
                   semantic="8-byte visited-flag bit mask table indexed by ($03D2 & 7): 01 02 04 08 10 20 40 80",
                   evidence=["bank1:$9167-$918F", "fixed:$F918-$F91F", "phase13:T02 visited-bit analysis"])

    def extract_sfx(self) -> None:
        fixed = self.b15(0xF9AE, 24); fallback = self.b15(0xF9C3, 16)
        for sfx_id, ctx, ev in [
            (16, "T02 handler 12 ($9F13-$9F89) visited bonus pickup -> $F98D(A=$10)", "bank1:$9F13-$9F89"),
            (8, "Room 0x2F dynamite blast sequence ($9D1B-$9D86) trigger overlap -> $F98D(A=8)", "bank0:$9D1B-$9D86"),
        ]:
            doc = {
                "sound_id": f"sfx.{sfx_id}", "original_sfx_id": sfx_id, "format": "sfx_request_descriptor",
                "request_api_cpu": "$F98D",
                "channel_slot_nibble_from_f9ae": hex(fixed[sfx_id]) if sfx_id < len(fixed) else None,
                "fallback_channel_table_cpu": "$F9C3 indexed by current music/channel state $03CE",
                "fallback_table_hex": fallback.hex(),
                "source": {"rom": self.rom_hash, "sfx_request_table_cpu": f"$F9AE[{sfx_id}]", "request_routine_cpu": "$F98D-$F9AD"},
                "reproduction": {"kind": "request_exact_and_register_model", "exact_event": f"sound event id {sfx_id}", "context": ctx},
                "evidence_refs": ["fixed:$F98D-$F9AD", "fixed:$F9AE", "fixed:$F9C3", ev],
                "confidence": "request OBSERVED (static call site); driver register behavior covered by generic ApuDriverCore",
            }
            rel = f"audio/sfx_{sfx_id}.json"
            self.write_json(rel, doc)
            self.record(f"audio.sfx_{sfx_id}", "sound_effect_descriptor", rel, bank=15, cpu=f"$F98D/$F9AE[{sfx_id}]", file_offset=None,
                        encoding="SFX request table entry", decoded_format="json_audio_descriptor",
                        method="static request descriptor extraction", evidence=["fixed:$F98D-$F9AD", ev],
                        completeness="request_exact", confidence="STATIC")

    def extract(self) -> None:
        self.extract_chr_timeline()
        for room_id, tag, hex_id in ROOMS:
            self.extract_room(room_id, tag, hex_id)
        self.extract_tables()
        self.extract_sfx()
        anchors = {
            "palette.room11_bg": (0x4000 + (0xBA32 - 0x8000), 16 + 0x4000 + (0xBA32 - 0x8000)),
            "palette.room2d_bg": (0x4000 + (0xBD3E - 0x8000), 16 + 0x4000 + (0xBD3E - 0x8000)),
            "palette.room2e_bg": (0x4000 + (0xBD3E - 0x8000), 16 + 0x4000 + (0xBD3E - 0x8000)),
            "palette.room2f_bg": (0x4000 + (0xBD68 - 0x8000), 16 + 0x4000 + (0xBD68 - 0x8000)),
            "palette.room11_sprites": (15 * 0x4000 + (0xC1D2 - 0xC000), 16 + 15 * 0x4000 + (0xC1D2 - 0xC000)),
            "palette.room2d_sprites": (15 * 0x4000 + (0xC1D2 - 0xC000), 16 + 15 * 0x4000 + (0xC1D2 - 0xC000)),
            "palette.room2e_sprites": (15 * 0x4000 + (0xC1D2 - 0xC000), 16 + 15 * 0x4000 + (0xC1D2 - 0xC000)),
            "palette.room2f_sprites": (15 * 0x4000 + (0xC1D2 - 0xC000), 16 + 55 * 0x0 + 15 * 0x4000 + (0xC1D2 - 0xC000)),
            "metadata.chr_timeline_phase13": (15 * 0x4000 + (0xDD59 - 0xC000), 16 + 15 * 0x4000 + (0xDD59 - 0xC000)),
            "audio.sfx_16": (15 * 0x4000 + (0xF98D - 0xC000), 16 + 15 * 0x4000 + (0xF98D - 0xC000)),
            "audio.sfx_8": (15 * 0x4000 + (0xF98D - 0xC000), 16 + 15 * 0x4000 + (0xF98D - 0xC000)),
        }
        for tag in ("room11", "room2d", "room2e", "room2f"):
            anchors[f"chr.{tag}"] = (15 * 0x4000 + (0xDE1C - 0xC000), 16 + 15 * 0x4000 + (0xDE1C - 0xC000))
        for r in self.records:
            if r["resource_id"] in anchors and r.get("source_prg_offset") is None:
                prg_off, file_off = anchors[r["resource_id"]]
                r["source_prg_offset"] = prg_off; r["source_file_offset"] = file_off
                r["notes"] = (r.get("notes") or "") + (" " if r.get("notes") else "") + "source_prg_offset/source_file_offset are the primary ROM source anchor for this derived/composite payload (see decoding_method/source)."
        self.records = sorted(self.records, key=lambda r: r["resource_id"])
        manifest = {
            "schema": "rom-inspector-phase13-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "base": "Phase 8/9/10/11/12 resources + Phase 13 mine/elevator rooms 0x11/0x2D/0x2E/0x2F scene assets, CHR-RAM reconstructions, T02 handler tables 5/9/10/12 + full handler-8 table and visited-flag tables (extract_phase13_assets.py)",
            "phase7_chr_references": self.manifest.get("phase7_chr_references", {}),
            "generated_by": "tools/game_ir/extract_assets.py + extract_phase9_assets.py + extract_phase10_assets.py + extract_phase11_assets.py + extract_phase12_assets.py + extract_phase13_assets.py",
            "deterministic": True, "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records), "resources": self.records, "files": sorted(set(self.files)),
        }
        jwrite(self.manifest_path, manifest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE13_REL / "vertical_slice"))
    args = ap.parse_args()
    ex = Phase13Extractor(Path(args.repo_root).resolve(), Path(args.out_root).resolve())
    ex.extract()
    print(f"phase13 assets extended: {len(ex.records)} resources, {len(ex.files)} files in {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
