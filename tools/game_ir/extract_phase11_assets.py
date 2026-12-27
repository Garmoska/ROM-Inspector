"""Phase 11 additive resource extraction: audio driver tables, Room 13 scene
assets/metadata, room auxiliary script streams and the T02 handler-6 table.

ROM-only reconstruction. Run after the Phase 8/9/10 extractors for the same
--out-root. No MesenCE capture byte is read or used as reconstruction input.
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
PHASE11_REL = "output/semantic-model-v2/phase-11"
ASSET_VERSION = "phase11-assets/1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Phase11Extractor:
    def __init__(self, repo_root: Path, out_root: Path):
        self.repo = repo_root
        self.out = out_root
        self.assets = out_root / "assets"
        self.rom = (repo_root / ROM_REL).read_bytes()
        self.rom_hash = sha256_bytes(self.rom)
        if self.rom_hash != ROM_SHA256:
            raise SystemExit(f"ROM SHA-256 mismatch: {self.rom_hash}")
        self.prg = self.rom[16:]
        self.banks = {n: self.prg[n * 0x4000:(n + 1) * 0x4000] for n in range(16)}
        self.inventory = json.loads((repo_root / PHASE7_REL / "room_descriptor_inventory.json").read_text(encoding="utf-8"))
        self.manifest_path = out_root / "resource_manifest.json"
        if not self.manifest_path.is_file():
            raise SystemExit("run extract_assets.py, extract_phase9_assets.py and extract_phase10_assets.py --out-root <dir> first")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.p11_ids = set()
        self.records: list[dict] = list(self.manifest["resources"])
        self.files: list[str] = list(self.manifest["files"])

    # -- address helpers -------------------------------------------------
    @staticmethod
    def sw_file(bank: int, cpu: int) -> int:
        return 16 + bank * 0x4000 + (cpu - 0x8000)

    @staticmethod
    def fx_file(cpu: int) -> int:
        return 16 + 15 * 0x4000 + (cpu - 0xC000)

    def b8(self, cpu: int, n: int) -> bytes:
        return self.banks[8][cpu - 0x8000: cpu - 0x8000 + n]

    def b1(self, cpu: int, n: int) -> bytes:
        return self.banks[1][cpu - 0x8000: cpu - 0x8000 + n]

    def b15(self, cpu: int, n: int) -> bytes:
        return self.banks[15][cpu - 0xC000: cpu - 0xC000 + n]

    # -- file/table recording --------------------------------------------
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
        # replace any previous copy of this resource id (idempotent re-extraction)
        self.records = [r for r in self.records if r["resource_id"] != rid]
        self.records.append(rec)

    def table(self, rid: str, rel: str, values: list[int], *, stride: int, semantic: str, bank, cpu,
              file_offset, evidence: list[str], completeness: str = "complete", notes: str | None = None,
              extra: dict | None = None) -> None:
        doc = {
            "table_id": rid, "values": [int(v) & 0xFF for v in values], "length": len(values),
            "element_type": "u8", "record_stride": stride, "record_count": len(values) // stride,
            "semantics": semantic,
            "source": {"rom": self.rom_hash, "bank": bank, "cpu": cpu, "file_offset": file_offset},
            "evidence_refs": evidence, "completeness": completeness,
        }
        if notes:
            doc["notes"] = notes
        if extra:
            doc.update(extra)
        self.write_json(rel, doc)
        self.record(rid, "lookup_table", rel, bank=bank, cpu=cpu, file_offset=file_offset,
                    encoding="contiguous ROM bytes (u8)", decoded_format="json_object_with_values_array",
                    method="direct static slice; no transformation", evidence=evidence,
                    completeness=completeness, confidence="STATIC",
                    dimensions={"stride": stride, "records": len(values) // stride}, notes=notes)

    # -- audio tables -----------------------------------------------------
    def extract_audio_tables(self) -> None:
        specs = [
            ("table.audio_song_ch0_lo", "tables/audio_song_ch0_lo.json", 0x9AD2, 20, 1, "song 0-19 channel 0 track-list pointer low bytes (used as $0315+X)"),
            ("table.audio_song_ch0_hi", "tables/audio_song_ch0_hi.json", 0x9AE6, 20, 1, "song 0-19 channel 0 track-list pointer high bytes (used as $0322+X)"),
            ("table.audio_song_ch1_lo", "tables/audio_song_ch1_lo.json", 0x9AFA, 20, 1, "song 0-19 channel 1 track-list pointer low bytes"),
            ("table.audio_song_ch1_hi", "tables/audio_song_ch1_hi.json", 0x9B0E, 20, 1, "song 0-19 channel 1 track-list pointer high bytes"),
            ("table.audio_song_ch2_lo", "tables/audio_song_ch2_lo.json", 0x9B22, 20, 1, "song 0-19 channel 2 track-list pointer low bytes"),
            ("table.audio_song_ch2_hi", "tables/audio_song_ch2_hi.json", 0x9B36, 20, 1, "song 0-19 channel 2 track-list pointer high bytes"),
            ("table.audio_song_ch3_lo", "tables/audio_song_ch3_lo.json", 0x9B4A, 20, 1, "song 0-19 channel 3 track-list pointer low bytes"),
            ("table.audio_song_ch3_hi", "tables/audio_song_ch3_hi.json", 0x9B5E, 20, 1, "song 0-19 channel 3 track-list pointer high bytes"),
            ("table.audio_pattern_ptr_lo", "tables/audio_pattern_ptr_lo.json", 0x99BE, 138, 1, "pattern id 0-137 -> pattern stream pointer low byte"),
            ("table.audio_pattern_ptr_hi", "tables/audio_pattern_ptr_hi.json", 0x9A48, 138, 1, "pattern id 0-137 -> pattern stream pointer high byte"),
            ("table.audio_tempo", "tables/audio_tempo.json", 0x9CE4, 20, 1, "song 0-19 tempo reload ($0332)"),
            ("table.audio_period_low", "tables/audio_period_low.json", 0x9B66, 96, 1, "note 0-95 APU period low byte / noise period; bank8 $9B66"),
            ("table.audio_period_high", "tables/audio_period_high.json", 0x9BC6, 96, 1, "note 0-95 APU period high byte / noise length load; bank8 $9BC6"),
            ("table.audio_arp_pointers", "tables/audio_arp_pointers.json", 0x997A, 22, 2, "11 x little-endian pointers to arpeggio offset sequences ($997A-$998F)"),
            ("table.audio_arp_sequences", "tables/audio_arp_sequences.json", 0x9990, 0x9C32 - 0x9990, 1, "arpeggio offset sequences and early track lists ($9990-$9C31)"),
            ("table.audio_music_instruments", "tables/audio_music_instruments.json", 0xADB1, 176, 8, "22 x 8-byte music instrument rows ($ADB1-$AE60)"),
            ("table.audio_sfx_instruments", "tables/audio_sfx_instruments.json", 0x9C32, 168, 8, "21 x 8-byte SFX instrument rows ($9C32-$9CD9); byte 7 = special effect"),
        ]
        for rid, rel, cpu, n, stride, sem in specs:
            data = self.b8(cpu, n)
            self.table(rid, rel, list(data), stride=stride, bank=8, cpu=f"${cpu:04X}",
                       file_offset=self.sw_file(8, cpu), semantic=sem, evidence=["phase4:APU driver tables", f"bank8:${cpu:04X}-${cpu+n-1:04X}", "revalidated Phase 11"])
        # pattern/song data region $9CF8-$ADB0
        pr = self.b8(0x9CF8, 0xADB1 - 0x9CF8)
        assert len(pr) == 4281
        self.table("table.audio_pattern_region", "tables/audio_pattern_region.json", list(pr), stride=1, bank=8,
                   cpu="$9CF8", file_offset=self.sw_file(8, 0x9CF8),
                   semantic="pattern streams + channel track lists ($9CF8-$ADB0, 4281 bytes); addressed by $99BE/$9A48 pointers and song track-list pointers",
                   evidence=["phase4:pattern grammar exact tiling $9CF8-$ADB0", "bank8:$9CF8-$ADB0", "phase11:audio capture differential"])
        # SFX request map ($9CDA/$9CDF) not used by the executed driver, included for completeness.
        self.table("table.audio_sfx_request_map", "tables/audio_sfx_request_map.json", list(self.b8(0x9CDA, 10)),
                   stride=5, bank=8, cpu="$9CDA", file_offset=self.sw_file(8, 0x9CDA),
                   semantic="$9CDA 5-byte channel-1 map and $9CDF 5-byte channel-0 map read only by unreferenced $9962 routine",
                   evidence=["bank8:$9962-$9979", "phase4:SFX request reader (no caller found)"],
                   completeness="static_unreferenced", notes="No caller observed; not executed by audio_driver_tick.")
        # Fixed-bank SFX tables
        fixed_specs = [
            ("table.audio_sfx_fixed_table", "tables/audio_sfx_fixed_table.json", 0xFF00, 42, 2, "21 x (note, duration) pairs read at $FF00/$FF01 in SFX play handler"),
            ("table.audio_sfx_channel_fixed", "tables/audio_sfx_channel_fixed.json", 0xF9AE, 21, 1, "SFX id 0-20 channel offset selector: 0 -> fallback song table, 12 -> noise channel offset (X=12)"),
            ("table.audio_sfx_channel_by_song", "tables/audio_sfx_channel_by_song.json", 0xF9C3, 19, 1, "song 0-18 fallback SFX channel offset (0 or 4) used when $F9AE[id]==0"),
        ]
        for rid, rel, cpu, n, stride, sem in fixed_specs:
            data = self.b15(cpu, n)
            self.table(rid, rel, list(data), stride=stride, bank=15, cpu=f"${cpu:04X}",
                       file_offset=self.fx_file(cpu), semantic=sem,
                       evidence=["phase4:SFX trigger API / fixed tables", f"fixed:${cpu:04X}-${cpu+n-1:04X}", "revalidated Phase 11"])
        # Hidden-secret table (bank13 $B3CC/$B49F/$B572/$B645, 210 entries + $FF terminator each)
        b13 = self.banks[13]
        for rid, rel, cpu, sem in [
            ("table.secret_rooms", "tables/secret_rooms.json", 0xB3CC, "211-byte room-id list scanned by bank13 $B31F; 210 secret entries indexed by table position, $FF terminator"),
            ("table.secret_x_lo", "tables/secret_x_lo.json", 0xB49F, "211-byte world X low-byte table for hidden secrets (bank13 $B31F)"),
            ("table.secret_x_hi", "tables/secret_x_hi.json", 0xB572, "211-byte world X high-byte table for hidden secrets (bank13 $B31F)"),
            ("table.secret_y", "tables/secret_y.json", 0xB645, "211-byte screen Y table for hidden secrets (bank13 $B31F)"),
        ]:
            off = cpu - 0x8000
            data = b13[off:off + 211]
            self.table(rid, rel, list(data), stride=1, bank=13, cpu=f"${cpu:04X}",
                       file_offset=self.sw_file(13, cpu), semantic=sem,
                       evidence=["bank13:$B31F-$B3CC", "fixed:$EF88-$EF9C main-loop call via bank select $C017=13",
                                 "fixed:$C200/$F918 group/mask tables", f"bank13:${cpu:04X}-${cpu+210:04X}  {sem}"])
        # T02 handler 6 table (bank1 $8E94, 16 x 8)
        h6 = self.b1(0x8E94, 16 * 8)
        self.table("table.t02_handler6_meters", "tables/t02_handler6_meters.json", list(h6), stride=8, bank=1,
                   cpu="$8E94", file_offset=self.sw_file(1, 0x8E94),
                   semantic="16 x 8-byte T02 handler-6 moving-object records: [x_min_lo,x_min_hi,x_max_lo,x_max_hi,screen_y,tile_or_attr,move_interval,meter_add]; read by $9734/$969A",
                   evidence=["bank1:$969A-$9734 init", "bank1:$9734-$985F per-frame", "bank1:$8E94-$8F13"],
                   extra={"fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "screen_y", "tile_or_attr", "move_interval", "meter_add"]})
        # audio driver metadata
        meta = {
            "schema": "rom-inspector-phase11-audio-driver/1",
            "functions": [
                {"name": "nmi_sound_dispatch", "bank": 15, "cpu": "$D4E9-$D518", "note": "bank save, $C012=8, deferred $EFF0, JSR $93A2, restore"},
                {"name": "driver_entry", "bank": 8, "cpu": "$93A2-$93CA"},
                {"name": "channel_loop", "bank": 8, "cpu": "$93CB-$93E3"},
                {"name": "channel_tick", "bank": 8, "cpu": "$93E4-$9848"},
                {"name": "instrument_loader", "bank": 8, "cpu": "$9849-$988E"},
                {"name": "sfx_play", "bank": 8, "cpu": "$988F-$993D"},
                {"name": "sfx_restore", "bank": 8, "cpu": "$993E-$9961"},
                {"name": "sfx_request_reader_unreferenced", "bank": 8, "cpu": "$9962-$9979"},
                {"name": "song_request_api", "bank": 15, "cpu": "$EFF0-$F003"},
                {"name": "sfx_trigger_api", "bank": 15, "cpu": "$F98D-$F9AD"},
            ],
            "tables": [s[0] for s in specs] + ["table.audio_pattern_region", "table.audio_sfx_fixed_table",
                                                "table.audio_sfx_channel_fixed", "table.audio_sfx_channel_by_song"],
            "source_rom_sha256": self.rom_hash,
            "evidence_refs": ["phase4:SEMANTIC_RECONSTRUCTION_REPORT", "phase4:semantic_model.json", "phase11:audio capture differential"],
        }
        self.write_json("metadata/audio_driver.json", meta)
        self.record("metadata.audio_driver", "json_decoded_metadata", "metadata/audio_driver.json", bank="8,15",
                    cpu="$93A2-$9961;$D4E9;$EFF0;$F98D", file_offset=None,
                    encoding="static function map", decoded_format="json", method="revalidated Phase 4 disassembly boundaries against current ROM",
                    evidence=["phase4:APU driver", "bank8:$93A2-$9979", "fixed:$D4E9/$EFF0/$F98D"],
                    notes="Driver semantic model is ApuDriverCore (src/game_ir/systems/audio_driver.py); waveform synthesis not implemented.")

    # -- auxiliary room scripts ------------------------------------------
    PARAM_LEN = {0xF4E1: 3, 0xB88B: 0, 0x8966: 0, 0xF4B8: 1, 0xAE0B: 0, 0x9390: 0, 0xBDE3: 0}
    KIND_BY_SHIM = {0xF4E1: ("meter_bonus_object", 0x87E4, 0), 0xB88B: ("ambient_b8c5", 0xB88B, 0),
                    0x8966: ("t13_slot_scan", 0x8966, 0), 0xF4B8: ("oam_priority_pass", 0xB8A3, 8),
                    0xAE0B: ("region_meter_effect", 0xAE0B, 0), 0x9390: ("ambient_overlap_cooldown", 0x9390, 0),
                    0xBDE3: ("room_ready_banner", 0xBDE3, 0)}

    def decode_stream(self, bank1_ptr: int) -> tuple[bytes, list[dict]]:
        data = self.b1(bank1_ptr, 96)
        off = 0
        entries = []
        idx = 0
        while True:
            if off + 2 > len(data):
                raise SystemExit(f"script stream ${bank1_ptr:04X} unterminated")
            lo = data[off]; hi = data[off + 1]
            if hi == 0:
                total = off + 2
                return data[:total], entries
            shim = lo | (hi << 8)
            if shim not in self.PARAM_LEN:
                raise SystemExit(f"unknown script handler shim ${shim:04X} at ${bank1_ptr+off:04X}")
            n = self.PARAM_LEN[shim]
            params_raw = data[off + 2: off + 2 + n]
            off += 2 + n
            kind, handler_cpu, handler_bank = self.KIND_BY_SHIM[shim]
            params = {}
            if kind == "meter_bonus_object":
                params = {"world_x": params_raw[0] | (params_raw[1] << 8), "screen_y": params_raw[2]}
            elif kind == "oam_priority_pass":
                params = {"priority_threshold": params_raw[0]}
            entries.append({
                "id": f"stream{idx:02d}", "order": idx, "stream_offset": off - 2 - n,
                "handler_shim_cpu": f"${shim:04X}", "handler_cpu": f"${handler_cpu:04X}",
                "handler_bank": handler_bank, "kind": kind, "parameters": params,
                "parameter_bytes_hex": params_raw.hex(),
            })
            idx += 1

    def extract_room_scripts(self) -> None:
        inv = self.inventory
        specs = [("room0", 0, 0x9FDC), ("room0e", 14, 0xA790), ("room13", 13, 0xA75B)]
        all_meta = {"schema": "rom-inspector-phase11-room-scripts/1", "rooms": {}}
        for key, rid, ptr in specs:
            raw, entries = self.decode_stream(ptr)
            rel = f"tables/aux_script_stream_{key}.json"
            self.table(f"table.aux_script_stream_{key}", rel, list(raw), stride=1, bank=1, cpu=f"${ptr:04X}",
                       file_offset=self.sw_file(1, ptr),
                       semantic=f"Room {rid} auxiliary per-frame script stream: 2-byte handler pointers (+ handler-owned parameter bytes), terminated by 00 00",
                       evidence=[f"bank1:${ptr:04X}-${ptr+len(raw)-1:04X}", "fixed:$F482-$F4B7 dispatcher", "phase11:entry dispatch"]
                       + [f"bank1:${e['handler_shim_cpu'][1:]}" for e in entries],
                       extra={"terminator_hex": raw[-2:].hex(), "entry_count": len(entries)})
            all_meta["rooms"][f"room_{rid}"] = {
                "room_id": rid, "stream_cpu": f"${ptr:04X}", "stream_bank": 1, "stream_resource": f"table.aux_script_stream_{key}",
                "stream_length": len(raw), "dispatch_cpu": "$F48A", "terminator_hex": raw[-2:].hex(),
                "entries": entries,
            }
        self.write_json("metadata/room_scripts_room0_room0e_room13.json", all_meta)
        self.record("metadata.room_scripts", "json_decoded_metadata", "metadata/room_scripts_room0_room0e_room13.json",
                    bank=1, cpu="$9FDC/$A790/$A75B + fixed:$F482-$F4B7", file_offset=None,
                    encoding="2-byte handler pointers + handler parameters, 00 00 terminator",
                    decoded_format="json", method="static decode by following fixed-bank handler shims ($F4E1,$F4B8) and bank-0 handlers",
                    evidence=["fixed:$F482-$F4B7", "fixed:$F4E1-$F507", "fixed:$F4B8-$F4DA", "bank0:$87E4/$B88B/$9390/$AE0B/$8966/$BDE3"],
                    notes="Rooms 0, 13 and 14 use only the seven decoded handler targets; other rooms contain additional room-specific handlers not modelled in v0.11.0.")
        # generic inventory of all room stream pointers (raw bytes up to 48) for world-graph evidence
        raw_inv = []
        for h in inv["room_headers"]:
            p = h.get("aux_pointer_2")
            if not p:
                continue
            try:
                a = int(p.replace("$", ""), 16)
                data = self.b1(a, 48)
                raw_inv.append({"room_id": h["room_id"], "aux_pointer_2": p, "bytes_hex": data.hex()})
            except Exception:
                pass
        self.write_json("metadata/all_room_streams_raw.json", {"schema": "rom-inspector-phase11-all-room-streams-raw/1",
                                                               "note": "raw preview only; some non-standard headers point to non-stream data", "rooms": raw_inv})

    # -- Room 13 scene assets --------------------------------------------
    def extract_room13(self) -> None:
        inv = self.inventory
        ROOM = 13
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
            raise SystemExit("room 13 map bytes disagree with Phase 7 inventory")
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
        self.write_bytes("tilemaps/room13_tiles.bin", bytes(tiles))
        self.write_bytes("tilemaps/room13_attributes.bin", bytes(attrs))
        self.write_bytes("tilemaps/room13_collision.bin", bytes(collision))
        self.write_bytes("raw/room13_map.bin", map_data)
        self.write_bytes("raw/room13_descriptors.bin", raw_desc)
        self.write_bytes("raw/room13_collision_aux.bin", aux)
        self.write_bytes("raw/room13_header.bin", header_raw)
        self.record("tilemap.room13.tiles", "tilemap_tiles", "tilemaps/room13_tiles.bin", bank=2,
                    cpu=f"${map_ptr:04X} map + bank {desc_bank} ${desc_ptr:04X} descriptors",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000),
                    encoding="map bytes index 17-byte descriptors (16 tiles row-major + attr)",
                    decoded_format="u8_tile_ids_row_major", method="generic descriptor expansion for room 13",
                    evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=13]"],
                    dimensions={"width_tiles": W, "height_tiles": H})
        self.record("tilemap.room13.attrs", "tilemap_attributes", "tilemaps/room13_attributes.bin", bank=desc_bank,
                    cpu=f"${desc_ptr:04X}+idx*17+16", file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000),
                    encoding="1 attribute byte per 17-byte tile descriptor", decoded_format="u8_attribute_bytes",
                    method="descriptor byte 16 per map block", evidence=["phase7:room_descriptor_inventory.json#room_maps[room_id=13]"],
                    dimensions={"width_blocks": wb, "height_blocks": hb})
        self.record("collision.room13", "collision_tilemap", "tilemaps/room13_collision.bin", bank=f"2,{desc_bank},1",
                    cpu=f"map ${map_ptr:04X}; descriptors ${desc_ptr:04X}; aux ${aux_ptr:04X}", file_offset=None,
                    encoding="derived from descriptor low3 class, high5 group, bank1 aux mask table",
                    decoded_format="u8_solid_flags_row_major",
                    method="static $DF48 tile solidity: solid = aux[tile>>3] & (0x80>>(tile&7))",
                    evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=13]", "fixed:$DF48-$E03A", "bank1:$BA18 aux table"],
                    dimensions={"width_tiles": W, "height_tiles": H},
                    notes="Used by the v0.11 natural route through Room 13.")
        self.record("raw.room13.map", "raw_rom_bytes", "raw/room13_map.bin", bank=2, cpu=f"${map_ptr:04X}",
                    file_offset=2 * 0x4000 + (map_ptr - 0x8000), encoding="raw ROM", decoded_format="bytes",
                    method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(map_data)})
        self.record("raw.room13.descriptors", "raw_rom_bytes", "raw/room13_descriptors.bin", bank=desc_bank, cpu=f"${desc_ptr:04X}",
                    file_offset=desc_bank * 0x4000 + (desc_ptr - 0x8000), encoding="raw ROM",
                    decoded_format="17-byte descriptors", method="direct ROM slice covering max descriptor index used by room 13 map",
                    evidence=["phase7:room_descriptor_inventory.json"], dimensions={"bytes": len(raw_desc)})
        self.record("raw.room13.collision_aux", "raw_rom_bytes", "raw/room13_collision_aux.bin", bank=1, cpu=f"${aux_ptr:04X}",
                    file_offset=0x4000 + (aux_ptr - 0x8000), encoding="raw ROM", decoded_format="32-byte collision group mask table",
                    method="direct ROM slice of room header aux pointer 1", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=13]"],
                    dimensions={"bytes": len(aux)})
        self.record("raw.room13.header", "raw_rom_bytes", "raw/room13_header.bin", bank=1, cpu=f"${header_ptr:04X}",
                    file_offset=0x4000 + (header_ptr - 0x8000), encoding="raw ROM", decoded_format="22-byte room header",
                    method="direct ROM slice", evidence=["phase7:room_descriptor_inventory.json#room_headers[room_id=13]"], dimensions={"bytes": 22})
        # palettes (same block algorithm as Phase 9 Room 0E)
        ptr = int(hdr["palette_block_pointer"].replace("$", ""), 16)
        block = self.b1(ptr, 3 + 3 * 13)
        variants = [list(block[3 + i * 13: 3 + (i + 1) * 13]) for i in range(3)]
        v0 = variants[0]
        bg = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6], 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
        bg_doc = {"palette_id": "palette.room13_bg", "format": "nes_2c02_color_indices", "colors": bg, "variants": variants,
                  "variant_selected_initially": 0,
                  "source": {"rom": self.rom_hash, "bank": 1, "cpu": f"${ptr:04X}=variant block; variant0 ${ptr+3:04X}-${ptr+15:04X}",
                             "prg_offset": 0x4000 + (ptr - 0x8000)},
                  "decoding_method": "room palette block: 3 x 13-byte variants; $BDD6 expansion with universal backdrop $0D",
                  "evidence_refs": [f"bank1:${ptr:04X}-${ptr+41:04X}", "bank1:$BDD6-$BE6D"], "confidence": "STATIC"}
        sp = list(self.b15(0xC1D2, 16))
        sp_doc = {"palette_id": "palette.room13_sprites", "format": "nes_2c02_color_indices", "colors": sp,
                  "source": {"rom": self.rom_hash, "bank": 15, "cpu": "$C1D2-$C1E1 static palette stream ($C19F)"},
                  "decoding_method": "direct fixed-bank palette stream bytes loaded by $C19F/$D98B",
                  "evidence_refs": ["fixed:$C19F-$C1D0", "fixed:$C1D2-$C1E1"], "confidence": "STATIC"}
        self.write_json("palettes/bg_room13.json", bg_doc)
        self.write_json("palettes/sprite_room13.json", sp_doc)
        for rel, rid, cpu, bank in [("palettes/bg_room13.json", "palette.room13_bg", f"${ptr:04X}", "1"),
                                     ("palettes/sprite_room13.json", "palette.room13_sprites", "$C1C4/$C1D2", "15")]:
            self.records = [r for r in self.records if r["resource_id"] != rid]
            self.records.append({"resource_id": rid, "type": "palette", "source_rom_sha256": self.rom_hash,
                                 "source_bank": bank, "source_cpu_address": cpu, "source_prg_offset": None, "source_file_offset": None,
                                 "original_encoding": "palette block / fixed stream", "decoded_format": "nes_color_indices_json",
                                 "decoded_size_bytes": (self.assets / rel).stat().st_size, "destination_path": f"assets/{rel}",
                                 "sha256": sha256_file(self.assets / rel), "decoding_method": "static palette extraction; not used for rendering in v0.11.0",
                                 "evidence_refs": ["phase7:room headers", "phase11:Room 13 assets"], "completeness": "complete", "confidence": "STATIC"})
        # metadata T02/T13/header/load
        t02 = [e for e in inv["t02_script_table"]["entries"] if e["room_id"] == ROOM]
        t13_recs = [r for r in inv["t13_object_graphics"]["records"] if r["room_id"] == ROOM]
        t13_objs = []
        for slot_i, r in enumerate(t13_recs):
            raw = bytes.fromhex(r["raw_record_hex"]); slot = 4 + slot_i
            t13_objs.append({"record_index": r["record_index"], "object_index": slot, "rom_table_cpu": r["table_cpu_address"],
                             "rom_record_hex": r["raw_record_hex"], "world_x": raw[1] | (raw[2] << 8), "screen_y": raw[3],
                             "source_tiles_cpu": f"${raw[4] | (raw[5] << 8):04X}", "source_tiles_bank": 3,
                             "tile_base": 0xD7 + 4 * slot,
                             "compact_ram_address": f"${0x05CD + 5 * r['record_index']:04X}",
                             "compact_y_ram_address": f"${0x05CD + 5 * r['record_index'] + 3:04X}",
                             "item_use_transition_selector": raw[9],
                             "evidence": [f"phase7:t13_object_graphics.records[{r['record_index']}]", "bank0:$888D-$8965"]})
        meta = {
            "schema": "rom-inspector-phase11-room13/1", "room_id": 13, "width_in_4tile_blocks": wb,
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
            "chr_status": "not_reconstructed_for_room13; rendering excluded from Phase 11 differential checkpoints",
            "evidence_refs": ["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics",
                              "fixed:$C500-$C712", "bank0:$83F2-$845E", "bank0:$845E-$84EA"],
        }
        self.write_json("metadata/room13_metadata.json", meta)
        self.record("metadata.room13", "json_decoded_metadata", "metadata/room13_metadata.json", bank="1,2,5,fixed",
                    cpu=f"${header_ptr:04X};${map_ptr:04X};T02/T13", file_offset=None,
                    encoding="mixed ROM structures", decoded_format="json_metadata",
                    method="Phase-7 room inventory + direct ROM decode",
                    evidence=["phase7:room_descriptor_inventory.json", "phase7:t02_script_table", "phase7:t13_object_graphics"],
                    notes="CHR/presentation for Room 13 is intentionally not reconstructed; gameplay collision and state are.")

    # -- audio descriptors for new SFX events -----------------------------
    def extract_sfx_descriptors(self) -> None:
        fixed = self.b15(0xF9AE, 24); fallback = self.b15(0xF9C3, 16)
        for sfx_id, context in [(6, "Room 0x0E/Room 0x0D auxiliary script $9390 ambient overlap -> $F98D(A=6)"),
                                 (19, "meter display increment $F3A6 -> $F98D(A=19)")]:
            doc = {
                "sound_id": f"sfx.{sfx_id}", "original_sfx_id": sfx_id, "format": "sfx_request_descriptor",
                "request_api_cpu": "$F98D",
                "channel_slot_nibble_from_f9ae": hex(fixed[sfx_id]) if sfx_id < len(fixed) else None,
                "fallback_channel_table_cpu": "$F9C3 indexed by current music/channel state $03CE",
                "fallback_table_hex": fallback.hex(),
                "source": {"rom": self.rom_hash, "sfx_request_table_cpu": f"$F9AE[{sfx_id}]",
                           "request_routine_cpu": "$F98D-$F9AD"},
                "reproduction": {"kind": "request_exact_and_register_model", "exact_event": f"sound event id {sfx_id}",
                                 "context": context},
                "evidence_refs": ["fixed:$F98D-$F9AD", "fixed:$F9AE", "fixed:$F9C3", "phase11:audio driver register model"],
                "confidence": "request OBSERVED; driver register behavior differentially verified",
            }
            rel = f"audio/sfx_{sfx_id}.json"
            self.write_json(rel, doc)
            self.record(f"audio.sfx_{sfx_id}", "sound_effect_descriptor", rel, bank=15,
                        cpu=f"$F98D/$F9AE[{sfx_id}]", file_offset=None,
                        encoding="SFX request table entry", decoded_format="json_audio_descriptor",
                        method="static request descriptor extraction", evidence=["phase4:SFX trigger API", "fixed:$F98D-$F9AD"],
                        completeness="request_exact", confidence="STATIC")

    # -- manifest ---------------------------------------------------------
    def extract(self) -> None:
        self.extract_audio_tables()
        self.extract_room_scripts()
        self.extract_room13()
        self.extract_sfx_descriptors()
        self.records = sorted(self.records, key=lambda r: r["resource_id"])
        manifest = {
            "schema": "rom-inspector-phase11-resource-manifest/1",
            "asset_format_version": ASSET_VERSION,
            "source_rom": {"path": ROM_REL, "sha256": self.rom_hash},
            "base": "Phase 8/9/10 resources (extract_assets.py, extract_phase9_assets.py, extract_phase10_assets.py) + Phase 11 audio tables, Room 13 tilemap/collision/palette/metadata, auxiliary script streams, T02 handler-6 table and SFX 6/19 descriptors (extract_phase11_assets.py)",
            "phase7_chr_references": self.manifest.get("phase7_chr_references", {}),
            "generated_by": "tools/game_ir/extract_assets.py + extract_phase9_assets.py + extract_phase10_assets.py + extract_phase11_assets.py",
            "deterministic": True, "capture_bytes_used_as_reconstruction_input": False,
            "resource_count": len(self.records), "resources": self.records, "files": sorted(set(self.files)),
        }
        jwrite(self.manifest_path, manifest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out-root", default=str(REPO_ROOT / PHASE11_REL / "vertical_slice"))
    args = ap.parse_args()
    ex = Phase11Extractor(Path(args.repo_root).resolve(), Path(args.out_root).resolve())
    ex.extract()
    print(f"phase11 assets extended: {len(ex.records)} resources, {len(ex.files)} files in {ex.assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
