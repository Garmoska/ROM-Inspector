"""Phase 10 additive resource extraction: T02 handler tables, room song table,
room-visit bitmap tables and decoded Room 0x0E / Room 0 metadata.

ROM-only reconstruction.  Run after tools/game_ir/extract_assets.py and
tools/game_ir/extract_phase9_assets.py for the same --out-root.  No MesenCE
capture byte is read or used as reconstruction input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE7_REL = "output/semantic-model-v2/phase-7"
PHASE10_REL = "output/semantic-model-v2/phase-10"
ASSET_VERSION = "phase10-assets/1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Phase10Extractor:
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
            raise SystemExit("run extract_assets.py then extract_phase9_assets.py --out-root <dir> first")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        # drop any previous Phase 10 additions so re-running is idempotent
        p10_ids = {
            "table.t02_handler0_oscillating", "table.t02_handler2_toggle", "table.t02_handler3_toggle",
            "table.song_request_by_room", "table.room_visit_group", "table.room_visit_bit_masks",
            "table.b8c5_effects", "table.b8c5_moves",
            "metadata.room0e_t02_handlers", "metadata.room0e_t13_objects", "metadata.room0_load",
        }
        self.records: list[dict] = [r for r in self.manifest["resources"] if r["resource_id"] not in p10_ids]
        self.files: list[str] = [f for f in self.manifest["files"]
                                 if not f.startswith("tables/") and f not in (
                                     "metadata/room0e_t02_handlers.json", "metadata/room0e_t13_objects.json",
                                     "metadata/room0_load.json")]

    # -- address helpers -------------------------------------------------
    @staticmethod
    def switchable_cpu_to_file(bank: int, cpu: int) -> int:
        """PRG file offset (header included) for a banked CPU address."""
        return 16 + bank * 0x4000 + (cpu - 0x8000)

    @staticmethod
    def fixed_cpu_to_file(cpu: int) -> int:
        return 16 + 15 * 0x4000 + (cpu - 0xC000)

    def bank_bytes(self, bank: int, cpu: int, n: int) -> bytes:
        off = cpu - 0x8000
        return self.banks[bank][off:off + n]

    def fixed_bytes(self, cpu: int, n: int) -> bytes:
        off = cpu - 0xC000
        return self.banks[15][off:off + n]

    # -- recording ---------------------------------------------------------
    def write_text(self, rel: str, text: str) -> None:
        p = self.assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if rel not in self.files:
            self.files.append(rel)

    def record(self, rid: str, rtype: str, rel: str, *, bank, cpu, file_offset,
               encoding: str, decoded_format: str, method: str, evidence: list[str],
               completeness: str = "complete", confidence: str = "STATIC",
               dimensions=None, notes: str | None = None) -> None:
        data = (self.assets / rel).read_bytes()
        rec = {
            "resource_id": rid, "type": rtype, "source_rom_sha256": self.rom_hash,
            "source_bank": bank, "source_cpu_address": cpu, "source_prg_offset": file_offset,
            "source_file_offset": file_offset + 16 if isinstance(file_offset, int) else file_offset,
            "original_encoding": encoding, "decoded_format": decoded_format,
            "decoded_size_bytes": len(data), "destination_path": f"assets/{rel}",
            "sha256": sha256_bytes(data), "decoding_method": method,
            "evidence_refs": evidence, "completeness": completeness, "confidence": confidence,
        }
        if dimensions is not None:
            rec["decoded_dimensions"] = dimensions
        if notes:
            rec["notes"] = notes
        self.records.append(rec)

    def table(self, rid: str, rel: str, values: list[int], *, stride: int, semantic: str,
              bank, cpu, file_offset, evidence: list[str], completeness: str = "complete",
              notes: str | None = None) -> None:
        doc = {
            "table_id": rid,
            "values": values,
            "length": len(values),
            "element_type": "u8",
            "record_stride": stride,
            "record_count": len(values) // stride,
            "semantics": semantic,
            "source": {"rom": self.rom_hash, "bank": bank, "cpu": cpu, "file_offset": file_offset},
            "evidence_refs": evidence,
            "completeness": completeness,
        }
        if notes:
            doc["notes"] = notes
        jwrite(self.assets / rel, doc)
        if rel not in self.files:
            self.files.append(rel)
        self.record(rid, "lookup_table", rel, bank=bank, cpu=cpu, file_offset=file_offset,
                    encoding="contiguous ROM bytes (u8)", decoded_format="json_object_with_values_array",
                    method="direct static slice; no transformation", evidence=evidence,
                    completeness=completeness, confidence="STATIC",
                    dimensions={"stride": stride, "records": len(values) // stride},
                    notes=notes)

    # -- extraction --------------------------------------------------------
    def extract_tables(self) -> None:
        # T02 handler index 0 oscillating-object table: bank1 $8AB3, 4-byte records,
        # params 0..56 used across the T02 script table (57 records = 228 bytes).
        h0 = self.bank_bytes(1, 0x8AB3, 57 * 4)
        assert 0x8AB3 + len(h0) <= 0x8BA0
        self.table("table.t02_handler0_oscillating", "tables/t02_handler0_oscillating.json", list(h0),
                   stride=4, bank=1, cpu="$8AB3", file_offset=self.switchable_cpu_to_file(1, 0x8AB3),
                   semantic="57 x 4-byte T02 handler-0 records: [world_x_lo, world_x_hi, min_y, max_y]; "
                            "indexed by T02 parameter ($45) in $919E",
                   evidence=["bank1:$919E-$9220", "bank1:$8AB3-$8B96", "phase7:t02_script_table entries 0..331"])
        # T02 handler index 2 table: bank1 $8BA0, 3-byte records, params 0..39 (120 bytes, ends at $8C18).
        h2 = self.bank_bytes(1, 0x8BA0, 40 * 3)
        assert 0x8BA0 + len(h2) == 0x8C18
        self.table("table.t02_handler2_toggle", "tables/t02_handler2_toggle.json", list(h2),
                   stride=3, bank=1, cpu="$8BA0", file_offset=self.switchable_cpu_to_file(1, 0x8BA0),
                   semantic="40 x 3-byte T02 handler-2 records: [world_x_lo, world_x_hi, screen_y]; "
                            "indexed by T02 parameter ($45) in $9365",
                   evidence=["bank1:$9365-$93C9", "bank1:$8BA0-$8C17", "phase7:t02_script_table"])
        # T02 handler index 3 table: bank1 $8C18, 3-byte records up to the $8C3D jump table (12 records).
        h3 = self.bank_bytes(1, 0x8C18, 12 * 3)
        assert 0x8C18 + len(h3) == 0x8C3C
        self.table("table.t02_handler3_toggle", "tables/t02_handler3_toggle.json", list(h3),
                   stride=3, bank=1, cpu="$8C18", file_offset=self.switchable_cpu_to_file(1, 0x8C18),
                   semantic="12 x 3-byte T02 handler-3 records: [world_x_lo, world_x_hi, screen_y]; "
                            "indexed by T02 parameter ($45) in $93CA",
                   evidence=["bank1:$93CA-$942E", "bank1:$8C18-$8C3B", "phase7:t02_script_table"],
                   completeness="complete_for_params_0_11",
                   notes="Table data ends at $8C3C; $8C3D holds the T13 item-use jump table. T02 entries with handler 3 "
                         "params >= 12 read beyond this extent into that data/code; not used by Room 0 or Room 0x0E and not modelled.")
        # Song request table by room id: bank0 $899A, 50 entries (rooms 0..49).
        songs = self.bank_bytes(0, 0x899A, 50)
        self.table("table.song_request_by_room", "tables/song_request_by_room.json", list(songs),
                   stride=1, bank=0, cpu="$899A", file_offset=self.switchable_cpu_to_file(0, 0x899A),
                   semantic="u8 song id per room id ($93), read by $8458 in room enter ($845E path); "
                            "if value != $03CF then $03CF=value and $03D0=$78 (deferred song request in NMI)",
                   evidence=["bank0:$8456-$845C", "bank0:$84D7-$84E6", "fixed:$D4F6-$D508", "fixed:$EFF0"],
                   completeness="complete_for_rooms_0_49",
                   notes="Room ids 0x32.. read adjacent code bytes; not used by the modelled rooms 0 and 14.")
        # Room visit group selector and bit masks (fixed bank).
        groups = self.fixed_bytes(0xC200, 256)
        self.table("table.room_visit_group", "tables/room_visit_group.json", list(groups),
                   stride=1, bank=15, cpu="$C200", file_offset=self.fixed_cpu_to_file(0xC200),
                   semantic="256-byte selector: $F8E6 uses LDY $C200,X (X=room id) to choose byte in $0712-$0719; "
                            "also used by $9167/$917A with X=T02 table index for T02 visited bits",
                   evidence=["fixed:$F8E6-$F908", "bank1:$9167-$918F", "fixed:$FC5C-$FC65"])
        masks = self.fixed_bytes(0xF918, 8)
        self.table("table.room_visit_bit_masks", "tables/room_visit_bit_masks.json", list(masks),
                   stride=1, bank=15, cpu="$F918", file_offset=self.fixed_cpu_to_file(0xF918),
                   semantic="8-byte bit mask table 01 02 04 08 10 20 40 80; bit index = room id & 7 "
                            "(or T02 table index & 7 for T02 visited flags)",
                   evidence=["fixed:$F918-$F91F", "fixed:$F8E6-$F908", "bank1:$9167-$918F"])

    def extract_ambient_tables(self) -> None:
        eff = self.bank_bytes(0, 0xB7EA, 102)
        assert eff[100] == 0xFF
        self.table("table.b8c5_effects", "tables/b8c5_effect_sequence.json", list(eff),
                   stride=2, bank=0, cpu="$B7EA", file_offset=self.switchable_cpu_to_file(0, 0xB7EA),
                   semantic="51 x 2-byte ambient effect sequence: [effect_id, duration]; terminated by effect_id $FF "
                            "(reset position $02F4/$47 and restart at sequence index 0); read by $B8CA-$B8F9",
                   evidence=["bank0:$B8C5-$B8F9", "bank0:$B7EA-$B84F"])
        mv = self.bank_bytes(0, 0xB84F, 32)
        self.table("table.b8c5_moves", "tables/b8c5_move_offsets.json", list(mv),
                   stride=1, bank=0, cpu="$B84F", file_offset=self.switchable_cpu_to_file(0, 0xB84F),
                   semantic="32-byte vertical movement offset table indexed by timer (effects $0A/$0C) or by "
                            "$1C-timer (effects $09/$0B); read by $B948/$B961",
                   evidence=["bank0:$B948-$B975", "bank0:$B84F-$B86E"])

    def decode_room0e_t02(self) -> list[dict]:
        entries = [e for e in self.inventory["t02_script_table"]["entries"] if e["room_id"] == 14]
        h0 = list(self.bank_bytes(1, 0x8AB3, 57 * 4))
        h2 = list(self.bank_bytes(1, 0x8BA0, 40 * 3))
        h3 = list(self.bank_bytes(1, 0x8C18, 12 * 3))
        c200 = list(self.fixed_bytes(0xC200, 256))
        masks = list(self.fixed_bytes(0xF918, 8))
        out = []
        for e in entries:
            idx = e["table_index"]; hi = e["handler_index"]; p = e["parameter"]
            rec = {
                "entry_index": idx, "table_cpu": f"${0x86CE + 3 * idx:04X}", "table_index": idx,
                "handler_index": hi, "parameter": p,
                "flag_group_byte": c200[idx] if idx < 256 else None,
                "flag_bit_index": idx & 7, "flag_mask": masks[idx & 7],
                "evidence": ["phase7:t02_script_table.entries[room_id=14]", "fixed:$C200-$C2FF", "fixed:$F918-$F91F"],
            }
            if hi == 0:
                rec.update({
                    "kind": "oscillating_meter_object", "handler_cpu": "$919E",
                    "handler_table_cpu": "$8AB3", "table_entry_index": p,
                    "record_hex": bytes(h0[p * 4:p * 4 + 4]).hex(),
                    "world_x": h0[p * 4] | (h0[p * 4 + 1] << 8),
                    "min_y": h0[p * 4 + 2], "max_y": h0[p * 4 + 3],
                    "state_ram_address": f"${0x04E5 + 2 * (idx - 54):04X}",
                    "evidence": rec["evidence"] + ["bank1:$919E-$9220", "bank1:$8AB3+param*4"],
                })
            elif hi == 2:
                rec.update({
                    "kind": "overlap_toggle_object", "handler_cpu": "$9365",
                    "handler_table_cpu": "$8BA0", "table_entry_index": p,
                    "record_hex": bytes(h2[p * 3:p * 3 + 3]).hex(),
                    "world_x": h2[p * 3] | (h2[p * 3 + 1] << 8), "screen_y": h2[p * 3 + 2],
                    "tile_base": 0xCF, "sprite_attr": 1,
                    "evidence": rec["evidence"] + ["bank1:$9365-$93C9", "bank1:$8BA0+param*3"],
                })
            elif hi == 3:
                rec.update({
                    "kind": "overlap_toggle_object", "handler_cpu": "$93CA",
                    "handler_table_cpu": "$8C18", "table_entry_index": p,
                    "record_hex": bytes(h3[p * 3:p * 3 + 3]).hex(),
                    "world_x": h3[p * 3] | (h3[p * 3 + 1] << 8), "screen_y": h3[p * 3 + 2],
                    "tile_base": 0xD3, "sprite_attr": 1,
                    "evidence": rec["evidence"] + ["bank1:$93CA-$942E", "bank1:$8C18+param*3"],
                })
            else:
                rec.update({"kind": "unmodeled", "handler_cpu": None})
            out.append(rec)
        return out

    def decode_room0e_t13(self) -> list[dict]:
        # ROM T13 table fixed bank $F599, 64 x 10-byte records (Phase 7 inventory).
        t13_records = self.inventory["t13_object_graphics"]["records"]
        out = []
        for r in t13_records:
            if r["room_id"] != 14:
                continue
            raw = bytes.fromhex(r["raw_record_hex"])
            rec_idx = r["record_index"]
            # compact RAM copy ($05CD + 5*record) carries bytes 0..3 and the assigned slot at byte 4
            slot_order = [x["record_index"] for x in t13_records if x["room_id"] == 14]
            slot = 4 + slot_order.index(rec_idx)
            out.append({
                "record_index": rec_idx, "object_index": slot,
                "rom_table_cpu": r["table_cpu_address"], "rom_record_hex": r["raw_record_hex"],
                "world_x": raw[1] | (raw[2] << 8), "screen_y": raw[3],
                "source_tiles_cpu": f"${raw[4] | (raw[5] << 8):04X}", "source_tiles_bank": 3,
                "tile_base": 0xD7 + 4 * slot,
                "tiles": {"top_left": 0xD7 + 4 * slot, "top_right": 0xD8 + 4 * slot,
                          "bottom_left": 0xD9 + 4 * slot, "bottom_right": 0xDA + 4 * slot},
                "compact_ram_address": f"${0x05CD + 5 * rec_idx:04X}",
                "compact_y_ram_address": f"${0x05CD + 5 * rec_idx + 3:04X}",
                "item_use_transition_selector": raw[9],
                "evidence": ["phase7:t13_object_graphics.records[%d]" % rec_idx,
                             "bank0:$882D-$8965 T13 copy + slot setup", "bank0:$89CC-$8A62 T13 per-frame routine",
                             "fixed:$F2B0-$F2CC pickup/deactivate"],
            })
        return out

    def decode_room0_load(self) -> dict:
        hdr = next(h for h in self.inventory["room_headers"] if h["room_id"] == 0)
        return {
            "room_id": 0, "header_pointer": hdr["header_pointer"], "raw_header_hex": hdr["raw_header_hex"],
            "width_in_4tile_blocks": hdr["width_in_4tile_blocks"],
            "start_coord_word": hdr["start_coord_word"],
            "load": {
                "loader": "ordinary_room_change", "ticks": 14, "width_blocks": hdr["width_in_4tile_blocks"],
                "start_coord": hdr["start_coord_word"], "script_table_start_index": 0, "script_table_end_index": 2,
                "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
                "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
                "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
            },
            "derivation": "Room 0 header (bank1 $9FC6) fields width/start; $C500/$845E path; T02 scan start 0 / next-room index 2 "
                          "from $F883 scan over bank1 $86CE; constants shared with Room 0x0E load ($C500-$C712).",
            "evidence": ["phase7:room_descriptor_inventory.json#room_headers[room_id=0]",
                         "phase7:t02_script_table.entries[room_id=0] == 2 entries",
                         "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C",
                         f"validation:natural return transition Room 0x0E->Room 0 frames 2701-2718 (Phase 10 capture)"],
        }

    def extract_metadata(self) -> None:
        t02 = self.decode_room0e_t02()
        jwrite(self.assets / "metadata/room0e_t02_handlers.json", {
            "schema": "rom-inspector-phase10-room0e-t02/1", "room_id": 14,
            "dispatch": {
                "table_cpu": "$86CE", "record_stride": 3, "handler_tables": {"0": "$9F8C", "2": "$9F8C", "3": "$9F8C"},
                "init_handler_table": "$9FA9", "dispatch_code": ["bank1:$8650-$86CD", "fixed:$F883-$F8E5"],
                "entry_order": [e["entry_index"] for e in t02],
            },
            "handlers": t02,
            "evidence_refs": ["bank1:$8650-$86CD", "bank1:$9167-$918F", "bank1:$919E-$9220", "bank1:$9365-$942E",
                              "fixed:$F84C-$F882", "fixed:$FC9E-$FCB5"],
        })
        if "metadata/room0e_t02_handlers.json" not in self.files:
            self.files.append("metadata/room0e_t02_handlers.json")
        self.record("metadata.room0e_t02_handlers", "json_decoded_metadata", "metadata/room0e_t02_handlers.json",
                    bank=1, cpu="$86CE/$8AB3/$8BA0/$8C18/$919E/$9365/$93CA",
                    file_offset=self.switchable_cpu_to_file(1, 0x86CE),
                    encoding="T02 3-byte script entries + per-handler data tables", decoded_format="json",
                    method="static decode of Phase 7 T02 inventory with Phase 10 ROM table reads",
                    evidence=["phase7:t02_script_table", "bank1:$8650-$86CD", "bank1:$919E/$9365/$93CA"], confidence="STATIC")
        t13 = self.decode_room0e_t13()
        jwrite(self.assets / "metadata/room0e_t13_objects.json", {
            "schema": "rom-inspector-phase10-room0e-t13/1", "room_id": 14, "objects": t13,
            "slot_setup": {"clear_range": "$059B-$05CC (10 slots x 5 bytes)", "hud_slots": 4,
                           "room_objects_start_object_index": 4, "tile_target_start": "$D7 + 4*object_index",
                           "compact_table": "$05CD + 5*record: [room, x_lo, x_hi, y(active when !=0), object_index]"},
            "evidence_refs": ["bank0:$882D-$8965", "bank0:$89CC-$8A62", "bank0:$8A5A-$8B22", "fixed:$F2B0-$F2CC"],
        })
        if "metadata/room0e_t13_objects.json" not in self.files:
            self.files.append("metadata/room0e_t13_objects.json")
        self.record("metadata.room0e_t13_objects", "json_decoded_metadata", "metadata/room0e_t13_objects.json",
                    bank=15, cpu="$F599 fixed T13 table", file_offset=self.fixed_cpu_to_file(0xF599),
                    encoding="64 x 10-byte T13 records; 5 records for room 14", decoded_format="json",
                    method="static decode of Phase 7 T13 inventory with Phase 10 slot/tile-base derivation",
                    evidence=["phase7:t13_object_graphics.records", "bank0:$888D-$8965"], confidence="STATIC")
        load = self.decode_room0_load()
        jwrite(self.assets / "metadata/room0_load.json", {
            "schema": "rom-inspector-phase10-room0-load/1", **load,
        })
        if "metadata/room0_load.json" not in self.files:
            self.files.append("metadata/room0_load.json")
        self.record("metadata.room0_load", "json_decoded_metadata", "metadata/room0_load.json",
                    bank=1, cpu="$9FC6", file_offset=self.switchable_cpu_to_file(1, 0x9FC6),
                    encoding="room 0 header + T02 dispatch indices + C500 constants", decoded_format="json",
                    method="static decode of Phase 7 room header inventory and dispatch scan",
                    evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=0]", "fixed:$C500-$C712"],
                    confidence="STATIC")

    def write_manifest(self) -> None:
        self.records = sorted(self.records, key=lambda r: r["resource_id"])
        manifest = {
            "schema": "rom-inspector-phase10-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "base": "Phase 8 resources (extract_assets.py) + Phase 9 room-0E/SFX resources (extract_phase9_assets.py) "
                    "+ Phase 10 T02/visit/song tables and Room 0x0E/Room 0 metadata (extract_phase10_assets.py)",
            "phase7_chr_references": self.manifest.get("phase7_chr_references", {}),
            "generated_by": "tools/game_ir/extract_assets.py + tools/game_ir/extract_phase9_assets.py + tools/game_ir/extract_phase10_assets.py",
            "deterministic": True, "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records), "resources": self.records, "files": sorted(set(self.files)),
        }
        jwrite(self.manifest_path, manifest)

    def extract(self) -> None:
        self.extract_tables()
        self.extract_ambient_tables()
        self.extract_metadata()
        self.write_manifest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE10_REL / "vertical_slice"))
    args = ap.parse_args()
    ex = Phase10Extractor(Path(args.repo_root).resolve(), Path(args.out_root).resolve())
    ex.extract()
    print(f"phase10 assets extended: {len(ex.records)} resources, {len(ex.files)} files in {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
