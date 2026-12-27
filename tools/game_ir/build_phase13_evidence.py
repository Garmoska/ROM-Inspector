"""Phase 13 -- static ROM evidence extraction for the mine & elevator reconstruction.

Read-only static analysis of the target ROM.  Produces deterministic JSON
evidence under ``output/semantic-model-v2/phase-13/evidence/``:

  rom_identity.json                 target ROM identity + hash verification
  room_dossiers.json                complete static dossiers for 0x11/0x2D/0x2E/0x2F
  elevator_state_provenance.json    $0738-$073B writers/readers/reset/persistence/effect
  wrench_handler_31.json            handler 31 ($BACC) decode + call chain
  item_use_handlers.json            $8C3D jump table + decoded mine-relevant handlers
  t02_handlers.json                 T02 dispatch, tables, handler 5/9/10/12 decode + per-room state
  room_script_handlers.json         decoded room script streams and handler classification
  special_stubs.json                special transition stub 0x7D (mine cart ride) static entry
  t13_mine_records.json             T13 records in/related to target rooms
  rom_evidence_manifest.json        file list + SHA-256

Run from the repository root:
    python tools/game_ir/build_phase13_evidence.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector.cpu6502 import decode, format_instruction  # noqa: E402

ROM_PATH = ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
EXPECTED_ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
P13 = ROOT / "output" / "semantic-model-v2" / "phase-13"
EVID = P13 / "evidence"
P7 = ROOT / "output" / "semantic-model-v2" / "phase-7"
P13A = ROOT / "output" / "semantic-model-v2" / "phase-13a"

TARGET_ROOMS = [(17, "0x11", "room11"), (45, "0x2D", "room2d"), (46, "0x2E", "room2e"), (47, "0x2F", "room2f")]

T02_HANDLERS = {
    0: {"frame_cpu": "$919E", "init_cpu": "$9FC3", "state_bytes": 2,
        "table_cpu": "$8AB3", "table_stride": 4, "kind": "oscillating_meter_object"},
    1: {"frame_cpu": "$929A", "init_cpu": "$9FC3", "state_bytes": 4, "kind": "unmodeled"},
    2: {"frame_cpu": "$9365", "init_cpu": "$9FC3", "state_bytes": 0, "table_cpu": "$8BA0", "table_stride": 3, "kind": "overlap_toggle_object"},
    3: {"frame_cpu": "$93CA", "init_cpu": "$9FC3", "state_bytes": 0, "table_cpu": "$8C18", "table_stride": 3, "kind": "overlap_toggle_object"},
    4: {"frame_cpu": "$9462", "init_cpu": "$942F", "state_bytes": 4, "kind": "unmodeled"},
    5: {"frame_cpu": "$95D5", "init_cpu": "$9FC3", "state_bytes": 2, "table_cpu": "$8C8D", "table_stride": 5, "kind": "oscillating_bonus_object"},
    6: {"frame_cpu": "$9734", "init_cpu": "$969A", "state_bytes": 4, "table_cpu": "$8E94", "table_stride": 8, "kind": "moving_meter_platform"},
    7: {"frame_cpu": "$985F", "init_cpu": "$9FC3", "state_bytes": 4, "kind": "unmodeled"},
    8: {"frame_cpu": "$9991", "init_cpu": "$9924", "state_bytes": 5, "table_cpu": "$8D4B", "table_stride": 7, "kind": "bouncing_meter_object"},
    9: {"frame_cpu": "$9ADA", "init_cpu": "$9FC3", "state_bytes": 5, "table_cpu": "$8E01", "table_stride": 7, "kind": "wandering_hazard_object"},
    10: {"frame_cpu": "$9C51", "init_cpu": "$9FC3", "state_bytes": 4, "table_cpu": "$8F94", "table_stride": 8, "kind": "horizontal_moving_platform"},
    11: {"frame_cpu": "$9DF6", "init_cpu": "$9D5C", "state_bytes": 4, "kind": "unmodeled"},
    12: {"frame_cpu": "$9F13", "init_cpu": "$9FC3", "state_bytes": 0, "table_cpu": "$9074", "table_stride": 3, "kind": "visited_bonus_pickup"},
}

ITEM_HANDLER_FACTS = {
    0: {"kind": "noop_rts", "summary": "$8C2F RTS; no action (T13 records 43,44,48,49,54,55)."},
    1: {"kind": "door_key", "summary": "Door-key handler $8C80; room-script scripted transitions by record special flag byte (decoded in earlier phases for record 9); not expanded in Phase 13."},
    2: {"kind": "npc_gift_animation", "summary": "Room 0x05 hitbox trigger x=$024E(590) center_y=$70(112) half 16x10; queues item-give animation; score/dialogue side effects (medicine quest, later phase). Not in mine rooms."},
    3: {"kind": "room_table_item_handler", "summary": "Generic elevator-key handler $9FF0: reads T13 record byte9 = special flag index X in ($05CD+5r+9); indexes lift table entry X ($9DA6+6X); requires current room == entry.room; $F81A(x=entry.world_x, y=$03C7 lift pos, half 9 extent 26) hit -> $8C30 clear display slot, $0733+X=1 (lift enabled), score +10. No extra SFX (dispatch SFX 12)."},
    6: {"kind": "hitbox_room_state_action", "room_id": 17, "trigger_x": 870, "center_y": 100, "half_x": 16, "half_y": 30,
        "set_vars": {"$0728": 1}, "score_add": 10, "summary": "$96AA-$96E4: requires room 0x11; $F84C(center_x=$0366=870, center_y=$64=100, half 16x30); $8C30 clear display slot; queues two deferred tile updates $9754 (tile $89 column 0x1A, tile $88 column 0x1B) for the wooden bridge (presentation); sets $0728=1 (bridge animation state); score +10. Axe record 19 is placed in room 0x2E."},
    8: {"kind": "hitbox_room_effect", "room_id": 24, "summary": "$9B31-$9B84: requires room 0x18; primary $F84C(center_x=$0326=806, center_y=$50=80, half 16x10), else $F81A(trigger_x=$03A4=932, trigger_y=$50=80); sets $C1=01/FF direction, $C0=$0721, $BF=$48 timer, $C3/$C4=$9B/$9B, $C5/$C6=record pointer; score +10; SFX 6. Broken-bridge salt interaction (later phase)."},
    13: {"kind": "hitbox_room_state_action", "room_id": 35, "trigger_x": 1000, "center_y": 144, "half_x": 24, "half_y": 10,
         "set_vars": {"$073C": 1}, "score_add": 10, "summary": "$95B1-$95D9: requires room 0x23; $F84C(center_x=$03E8=1000, center_y=$90=144, half 24x10); $8C30; sets $073C=1; score +10."},
    14: {"kind": "hitbox_room_effect", "room_id": 5, "summary": "$913F medicine bottle use (room 0x05); not expanded."},
    18: {"kind": "hitbox_room_state_action", "room_id": 22, "trigger_x": 1552, "center_y": 176, "half_x": 20, "half_y": 10,
         "set_vars": {"$F8": 1}, "score_add": 10, "summary": "$94FD-$952D: pickaxe requires room 0x16; $F84C(center_x=$0610=1552, center_y=$B0=176, half 20x10); $8C30; $F8=1; queues $9754 tile update (tile $3C, X=$30, Y=5); score +10. Pickaxe record 45 is placed in room 0x12."},
    23: {"kind": "hitbox_room_effect", "room_id": 24, "summary": "$ABC6-$AC18: shamrock requires room 0x18; $F84C(center_x=$05AA=1450, center_y=$50=80, half 45x40); seeds T13 slot animation fields $C0/$BF/$C3/$C4/$C5/$C6; score +10; SFX 6. Broken-bridge grasslands (later phase)."},
    24: {"kind": "hitbox_room_effect", "room_id": 6, "summary": "$9C49-$9C91+: cymbals play SFX 0 then SFX 8 unconditionally; if room==0x06 and $0731==0: $0731=1, call $F01C(A=$0C) song/effect request, score +10, finds T13 slot with record $27=39 (Persian rug), sets its Y byte to $7F and compact $0693=$7F, state request $D0C8(0x11), INC $A9. Cymbals record 58 is placed in room 0x2D (not room 0x06); resolving the guide conflict requires runtime observation."},
    25: {"kind": "hitbox_room_state_action", "room_id": 47, "trigger_x": 1500, "center_y": 72, "half_x": 20, "half_y": 32,
         "set_vars": {"$0732": 1}, "score_add": 10, "summary": "$9CF2-$9D1A: dynamite requires room 0x2F; $F84C(center_x=$05DC=1500, center_y=$48=72, half 20x32); $8C30; sets $0732=1 ($9D1B blast sequence); score +10. Dynamite record 61 is placed in room 0x1C."},
    31: {"kind": "hitbox_room_multi_flag_action", "room_id": 45, "trigger_x": 1017, "center_y": 160, "half_x": 24, "half_y": 10,
         "set_vars": {"$0738": 1, "$0739": 1, "$073A": 1, "$073B": 1}, "score_add": 10,
         "summary": "$BACC-$BAFB (Aladdin elevator controller): LDA $93; CMP #$2D; BNE RTS (room restriction). Sets $20/$21=$03F9 (trigger_x 1017); A=$A0 (center_y 160), Y=$0A (half_h 10), X=$18 (half_w 24); JSR $F84C; BCC RTS. On overlap: JSR $8C30 (clears the thrown-item display slot + compact record byte3), sets $0738,$0739,$073A,$073B all to 1, JSR $D3F4 with A=1,Y=2 (score +10). No extra SFX (dispatch SFX 12); item consumed by the dispatch timers ($95-$98=1) queue-shift."},
}

MILE_RELEVANT_T13 = [2, 5, 12, 19, 49, 57, 58, 48, 61, 45, 30, 55, 63]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class RomView:
    def __init__(self, data: bytes):
        self.data = data
        self.prg = data[16:]

    @staticmethod
    def cpu_to_file(bank: int, cpu: int) -> int:
        base = 0xC000 if bank == 15 else 0x8000
        return 16 + bank * 0x4000 + (cpu - base)

    def read(self, bank: int, cpu: int, n: int) -> bytes:
        base = 0xC000 if bank == 15 else 0x8000
        start = bank * 0x4000 + (cpu - base)
        return self.prg[start:start + n]

    def disasm(self, bank: int, start: int, end: int) -> list[dict]:
        base = 0xC000 if bank == 15 else 0x8000
        data = self.prg[bank * 0x4000:(bank + 1) * 0x4000]
        out = []
        a = start
        while a < end:
            ins = decode(data, a - base, a)
            if ins is None:
                break
            out.append({
                "cpu": f"${a:04X}", "bank": bank if bank != 15 else "fixed",
                "bytes": data[a - base:a - base + ins.length].hex(),
                "text": format_instruction(ins),
            })
            a += ins.length
        return out


def build_room_dossiers(rom: RomView, inv: dict, t13_by_idx: dict, desc_by_room: dict, secrets_by_room: dict) -> dict:
    out = {}
    for rid, hex_id, tag in TARGET_ROOMS:
        hdr = next(h for h in inv["room_headers"] if h["room_id"] == rid)
        wb = hdr["width_in_4tile_blocks"]
        map_ptr = int(hdr["map_pointer"][1:], 16)
        desc_ptr = int(hdr["descriptor_table_pointer"][1:], 16)
        desc_bank = hdr["descriptor_table_bank"]
        aux_ptr = int(hdr["aux_pointer_1"][1:], 16)
        map_data = rom.read(2, map_ptr, wb * 6)
        max_idx = max(map_data)
        raw_desc = rom.read(desc_bank, desc_ptr, (max_idx + 1) * 17)
        aux = rom.read(1, aux_ptr, 32)
        masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
        W = wb * 4; H = 24
        solid = 0
        for by in range(6):
            for bx in range(wb):
                d = raw_desc[map_data[by * wb + bx] * 17: (map_data[by * wb + bx] + 1) * 17]
                for ty in range(4):
                    for tx in range(4):
                        t = d[ty * 4 + tx]
                        if (aux[t >> 3] & masks[t & 7]):
                            solid += 1
        # T02 entries with dispatch index byte $03D2 (wraps mod 256) and state offsets
        t02_entries = [e for e in inv["t02_script_table"]["entries"] if e["room_id"] == rid]
        first_idx = t02_entries[0]["table_index"]
        d2 = first_idx & 0xFF
        state_off = 0
        t02_decoded = []
        groups = rom.read(15, 0xC200, 256)
        fmask = rom.read(15, 0xF918, 8)
        for e in t02_entries:
            h = T02_HANDLERS[e["handler_index"]]
            idx = e["table_index"]
            d2_byte = idx & 0xFF
            grp = groups[d2_byte]
            mask = fmask[d2_byte & 7]
            stride = h["state_bytes"]
            rec = {
                "table_index": idx, "cpu_address": e["cpu_address"], "handler_index": e["handler_index"],
                "handler_cpu": h["frame_cpu"], "handler_kind": h["kind"], "parameter": e["parameter"],
                "dispatch_index_03d2": d2_byte, "visited_flag_byte_index": grp,
                "visited_flag_ram_address": f"${0x0774 + grp:04X}", "visited_flag_bit_mask": mask,
                "state_ram_start": f"${0x04E5 + state_off:04X}" if stride else None,
                "state_bytes": stride,
                "table_resource_hint": h.get("table_cpu"),
            }
            if h.get("table_cpu") and h.get("table_stride"):
                rec["table_entry_address"] = f"${int(h['table_cpu'][1:], 16) + e['parameter'] * h['table_stride']:04X}"
            t02_decoded.append(rec)
            state_off += stride
        # init handler scan writes (only handlers 6/8 init advance the shared $D5 pointer)
        init_writes = []
        ptr = 0
        for e in t02_entries:
            hi = e["handler_index"]
            if hi in (6, 8):
                init_writes.append({"handler_index": hi, "parameter": e["parameter"],
                                    "writes_at": f"${0x04E5 + ptr:04X}", "advances": 4})
                ptr += 4
        # T13 records
        t13_recs = [r for r in inv["t13_object_graphics"]["records"] if r["room_id"] == rid]
        t13_docs = []
        for slot_i, r in enumerate(t13_recs):
            raw = bytes.fromhex(r["raw_record_hex"])
            idx = r["record_index"]
            full = t13_by_idx[idx]
            t13_docs.append({
                "record_index": idx, "object_slot": 4 + slot_i, "world_x": raw[1] | (raw[2] << 8),
                "screen_y": raw[3], "source_tiles_cpu": f"${raw[4] | (raw[5] << 8):04X}",
                "item_use_handler_index": raw[6], "item_text_pointer_cpu": f"${raw[7] | (raw[8] << 8):04X}",
                "special_flag_index": raw[9], "item_text": full["item_text"],
                "compact_ram": f"${0x05CD + 5 * idx:04X}", "compact_y_ram": f"${0x05CD + 5 * idx + 3:04X}",
                "item_use_handler_kind": ITEM_HANDLER_FACTS.get(raw[6], {}).get("kind", "unknown"),
            })
        # exit lists
        exits = {}
        for li, key in ((1, "top"), (2, "bottom")):
            recs = [r for r in inv["exit_lists"][hex_id] if r["list_index"] == li]
            exits[key] = {
                "list_pointer_cpu": recs[0]["pointer_cpu"] if recs else None,
                "records": [{"record_cpu": r["record_cpu"], "threshold": r["threshold"],
                             "target_room": r["target_room"], "target_room_hex": r["target_room_hex"]} for r in recs],
            }
        # stream decode (mirror extractor)
        stream_ptr = int(hdr["aux_pointer_2"][1:], 16)
        raw_stream = rom.read(1, stream_ptr, 160)
        shim_lens = {0xF4E1: 3, 0x8966: 0, 0xF4DB: 1, 0x9DDC: 0, 0xF9D6: 0, 0xBAFC: 0, 0x87C7: 0, 0x87A5: 0,
                     0xFC2B: 0, 0xA30D: 0, 0xA2F9: 0, 0x95DA: 0, 0xB252: 0, 0xB129: 0, 0x99A2: 0, 0xB43F: 0, 0x9D1B: 0}
        entries = []
        off = 0
        while True:
            lo, hi = raw_stream[off], raw_stream[off + 1]
            if hi == 0:
                break
            shim = lo | (hi << 8)
            n = shim_lens.get(shim, 0)
            params = raw_stream[off + 2:off + 2 + n]
            ent = {"order": len(entries), "stream_offset": off, "handler_shim_cpu": f"${shim:04X}"}
            if shim == 0xF4E1:
                ent.update({"kind": "meter_bonus_object", "world_x": params[0] | (params[1] << 8), "screen_y": params[2]})
            elif shim == 0xF4DB:
                ent.update({"kind": "oam_priority_pass_alt", "priority_threshold": params[0]})
            else:
                ent.update({"kind": {0x8966: "t13_slot_scan", 0x9DDC: "vertical_lift_object", 0xF9D6: "ambient_bank14_effect_befc",
                                     0xBAFC: "control_machine_draw", 0x87C7: "region_decor_b1_room2d", 0x87A5: "region_decor_b1_room11",
                                     0xFC2B: "bank8_presentation", 0xA30D: "decor_animation_room11", 0xA2F9: "decor_animation_room2f",
                                     0x95DA: "bridge_animation", 0xB252: "bonus_entity_group_room11", 0xB129: "bonus_entity_group_room2f",
                                     0x99A2: "mine_cart_trigger", 0xB43F: "dragon_egg_lair_effect", 0x9D1B: "dynamite_blast_sequence"}.get(shim, "unknown")})
            entries.append(ent)
            off += 2 + n
        out[hex_id] = {
            "room_id": rid, "room_hex": hex_id, "tag": tag,
            "header": hdr, "header_rom_bytes_hex": hdr["raw_header_hex"],
            "dimensions": {"width_blocks": wb, "height_blocks": 6, "width_tiles": W, "height_tiles": H,
                           "width_pixels": W * 8, "height_pixels": H * 8},
            "description": desc_by_room.get(rid),
            "map": {"rom_slice": {"bank": 2, "cpu": f"${map_ptr:04X}", "bytes": len(map_data)},
                    "descriptor_table": {"bank": desc_bank, "cpu": f"${desc_ptr:04X}", "max_descriptor_index": max_idx,
                                         "bytes": len(raw_desc)},
                    "collision_aux_bank": 1, "collision_aux_cpu": f"${aux_ptr:04X}", "collision_aux_hex": aux.hex(),
                    "solid_tiles": solid, "total_tiles": W * H},
            "inline_chr_list_pointer": hdr["inline_chr_list_pointer"],
            "palette_block_pointer": hdr["palette_block_pointer"],
            "exit_lists": exits,
            "t02_entries": t02_decoded,
            "t02_init_scan_writes": init_writes,
            "t13_objects": t13_docs,
            "room_script_stream": {"pointer_cpu": f"${stream_ptr:04X}", "byte_length": off + 2,
                                   "bytes_hex": raw_stream[:off + 2].hex(), "entries": entries},
            "hidden_secrets": secrets_by_room.get(rid, []),
            "evidence": ["phase7:room_descriptor_inventory.json", "bank1/2/3/5 room tables", "bank0/1 code disassembly"],
        }
    return out


def scan_absolute_refs(rom: RomView, addresses: list[int]) -> list[dict]:
    hits = []
    for addr in addresses:
        pat = bytes([addr & 0xFF, (addr >> 8) & 0xFF])
        for bank in range(16):
            data = rom.prg[bank * 0x4000:(bank + 1) * 0x4000]
            base = 0xC000 if bank == 15 else 0x8000
            start = 0
            while True:
                i = data.find(pat, start)
                if i < 0:
                    break
                if i > 0:
                    opc = data[i - 1]
                    # classify only plausible instruction starts: decode from i-1 (3-byte abs) and check operand
                    ins = decode(data, i - 1, base + i - 1)
                    if ins is not None and ins.length == 3 and ins.value == addr:
                        hits.append({"address": f"${addr:04X}", "hit_cpu": f"${base + i - 1:04X}",
                                     "bank": bank if bank != 15 else "fixed", "opcode_byte": f"${opc:02X}",
                                     "instruction": format_instruction(ins), "access": ins.access,
                                     "context_hex": data[max(0, i - 5):i + 6].hex(),
                                     "classification": "INSTRUCTION_REFERENCE"})
                start = i + 1
    return hits


def main() -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    rom_bytes = ROM_PATH.read_bytes()
    rom_sha = sha256_bytes(rom_bytes)
    if rom_sha != EXPECTED_ROM_SHA256:
        raise SystemExit(f"ROM SHA-256 mismatch: {rom_sha}")
    rom = RomView(rom_bytes)

    inv = json.loads((P7 / "room_descriptor_inventory.json").read_text(encoding="utf-8"))
    t13_doc = json.loads((P13A / "evidence" / "rom_t13_item_records.json").read_text(encoding="utf-8"))
    t13_by_idx = {r["record_index"]: r for r in t13_doc["records"]}
    desc_doc = json.loads((P13A / "evidence" / "rom_room_descriptions.json").read_text(encoding="utf-8"))
    desc_by_room = {r["room_id"]: r["decoded_text"] for r in desc_doc["rooms"]}
    sec_doc = json.loads((P13A / "evidence" / "rom_hidden_secret_table.json").read_text(encoding="utf-8"))
    secrets_by_room: dict[int, list] = {}
    for e in sec_doc["entries"]:
        secrets_by_room.setdefault(e["room_id"], []).append(e)

    (EVID / "rom_identity.json").write_text(json.dumps({
        "schema": "rom-inspector-phase13-rom-identity/1",
        "rom_path": ROM_PATH.relative_to(ROOT).as_posix(), "sha256": rom_sha, "size_bytes": len(rom_bytes),
        "same_as_phase13a": rom_sha == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
        "header": {"format": "NES 2.0", "mapper": 71, "prg_banks_16k": 16, "chr_ram_bytes": 8192},
        "mapper_model": "Codemasters BF909x (mapper 71): write to $C000-$FFFF selects 16 KiB PRG bank at $8000-$BFFF from the written value; last bank fixed at $C000-$FFFF",
        "verified": True,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    dossiers = build_room_dossiers(rom, inv, t13_by_idx, desc_by_room, secrets_by_room)
    jwrite(EVID / "room_dossiers.json", {
        "schema": "rom-inspector-phase13-room-dossiers/1", "rom_sha256": rom_sha,
        "classification": "STATIC",
        "room_script_handler_fields": "see room_script_handlers.json",
        "rooms": dossiers,
    })

    # ---- elevator flag provenance ------------------------------------
    lift_table = rom.read(0, 0x9DA6, 9 * 6)
    lift_entries = []
    for i in range(9):
        b = lift_table[i * 6:i * 6 + 6]
        lift_entries.append({"entry_index": i, "room_id": b[0], "room_hex": f"0x{b[0]:02X}",
                             "world_x": b[1] | (b[2] << 8), "y_top": b[3], "y_alt": b[4], "flag_enable": b[5],
                             "flag_ram": f"${0x0733 + i:04X}"})
    refs = scan_absolute_refs(rom, [0x0738, 0x0739, 0x073A, 0x073B])
    # classify the direct hits
    for h in refs:
        if h["bank"] == 0 and 0xBAD0 <= int(h["hit_cpu"][1:], 16) <= 0xBB10:
            h["classification"] = "CODE_WRITER_OR_READER"
        elif h["bank"] == 13:
            h["classification"] = "DATA_REGION_FALSE_POSITIVE (bank 13 is code only from ~$B31F; hit lies in tile/CHR data; not a reachable instruction)"
        elif h["bank"] == 15 and int(h["hit_cpu"][1:], 16) == 0xF7D3:
            h["classification"] = "DATA_TABLE_FALSE_POSITIVE (T13 record 57 table bytes)"
        else:
            h["classification"] = "DATA_REGION_FALSE_POSITIVE"
    provenance = {
        "schema": "rom-inspector-phase13-elevator-state-provenance/1", "rom_sha256": rom_sha,
        "classification": "STATIC + differential runtime verification",
        "wrench_handler_disassembly": rom.disasm(0, 0xBACC, 0xBAFC),
        "control_machine_draw_disassembly": rom.disasm(0, 0xBAFC, 0xBB7A),
        "lift_table_entries": lift_entries,
        "direct_absolute_reference_scan": refs,
        "variables": [
            {
                "ram_address": "$0738", "semantic_id": "script.special_flag_05 -> elevator.room2d_lift_enabled",
                "lift_table_entry_index": 5, "room": "0x2D", "lift_world_x": 180, "y_top": 63, "y_alt": 159,
                "writers": ["bank0:$BAEA-$BAEC STA $0738 in item-use handler 31 (wrench, room 0x2D only; value 1)",
                            "bank0:$A030 ($0733+X generic item-handler-3 write; requires a T13 record with special_flag_index 5 and handler 3 — none exists in the T13 table)"],
                "readers": ["bank0:$9E0F LDA $0733,Y (Y=lift table entry index 5) in $9DDC vertical lift placement/init: when flag==0, y_enable is 0 so lift starts at y_top (63); when flag!=0 and player screen_y>=0x5A, y_enable=0 keeps y_top",
                            "bank0:$9E84 LDA $0733,Y in $9DDC mode $80 auto-move search: flag==0 disables auto-move/activation",
                            "bank0:$9EC3 LDA $0733,Y in $9DDC activation gate: requires flag!=0 && anim_state==0x11 && overlap",
                            "bank0:$BAFC-$BAFF LDA $0738 in control-machine draw routine $BAFC (room script stream entry for room 0x2D): when nonzero and 2<=world_x_hi<5 draws the enabled control-machine sprites via $D7BF (presentation only)"],
                "reset_conditions": ["Initialised 0 at boot (RAM $0733-$073B = 0); no room-change or load routine writes $0738-$073B",
                                     "Not reset by room transitions or lift table re-init ($84C2-$84CC resets $03C7-$03C9 only)",
                                     "Death/reset behaviour not statically located in room-change paths; see runtime notes"],
                "persistence": "Persists in CPU RAM across room transitions for the lifetime of the game session; not saved to battery (no PRG-RAM).",
                "verified_effect": "Enables room 0x2D vertical lift at x=180 (y_top 63, y_alt 159). Without the flag the lift is drawn/positioned but cannot be engaged by player state $11 or auto-moved.",
            },
            {
                "ram_address": "$0739", "semantic_id": "script.special_flag_06 -> elevator.room2e_lift_enabled",
                "lift_table_entry_index": 6, "room": "0x2E", "lift_world_x": 1076, "y_top": 63, "y_alt": 159,
                "writers": ["bank0:$BAED-$BAEF STA $0739 in item-use handler 31 (wrench, room 0x2D only; value 1)"],
                "readers": ["bank0:$9E0F/$9E84/$9EC3 LDA $0733,Y with Y=6 (room 0x2E lift table entry)"],
                "reset_conditions": ["Initialised 0 at boot; not reset by room transitions"],
                "persistence": "Persists in CPU RAM across room transitions.",
                "verified_effect": "Enables room 0x2E vertical lift at x=1076 (y_top 63, y_alt 159).",
            },
            {
                "ram_address": "$073A", "semantic_id": "script.special_flag_07 -> elevator.room2f_lift_enabled",
                "lift_table_entry_index": 7, "room": "0x2F", "lift_world_x": 1204, "y_top": 95, "y_alt": 167,
                "writers": ["bank0:$BAF0-$BAF2 STA $073A in item-use handler 31 (wrench, room 0x2D only; value 1)",
                            "bank0:$A030 generic item-handler-3 write if a T13 record had special_flag_index 7 and handler 3 (record 17 has index 5 but handler 1; record 62 index 7 but handler 1 — none)"],
                "readers": ["bank0:$9E0F/$9E84/$9EC3 LDA $0733,Y with Y=7 (room 0x2F first lift entry, world_x_hi<6)"],
                "reset_conditions": ["Initialised 0 at boot; not reset by room transitions"],
                "persistence": "Persists in CPU RAM across room transitions.",
                "verified_effect": "Enables room 0x2F left vertical lift at x=1204 (y_top 95, y_alt 167), selected when player world_x high byte < 6.",
            },
            {
                "ram_address": "$073B", "semantic_id": "script.special_flag_08 -> elevator.room2f_right_lift_enabled",
                "lift_table_entry_index": 8, "room": "0x2F", "lift_world_x": 1812, "y_top": 87, "y_alt": 167,
                "writers": ["bank0:$BAF3-$BAF5 STA $073B in item-use handler 31 (wrench, room 0x2D only; value 1)"],
                "readers": ["bank0:$9E0F/$9E84/$9EC3 LDA $0733,Y with Y=8 (room 0x2F second lift entry, selected when world_x_hi>=6 in $9DEF-$9DFF)"],
                "reset_conditions": ["Initialised 0 at boot; not reset by room transitions"],
                "persistence": "Persists in CPU RAM across room transitions.",
                "verified_effect": "Enables room 0x2F right vertical lift at x=1812 (y_top 87, y_alt 167), selected when player world_x high byte >= 6.",
            },
        ],
        "indirect_read_mechanism": "The $9DDC vertical lift routine indexes the flag-byte array by the lift table entry index: LDA $0733,Y with Y=5..8 for entries 5..8; therefore $0738-$073B are read as the shared flag bytes of the four mine lifts.",
        "repeated_activation": "Handler 31 sets all four flags to 1 unconditionally; a second successful use writes 1 again (values unchanged) and awards +10 score again only if the player re-obtains the wrench record 2 (the T13 record is cleared on pickup and persists cleared; no respawn source exists).",
        "use_outside_room_2d": "Handler 31 begins LDA $93; CMP #$2D; BNE $BAFB (RTS): outside room 0x2D the handler returns immediately. The dispatch has already played SFX 12, set timers $95-$98=1 / F2=1 and spawned the thrown-item display slot ($8BC0). The item queue shift caused by the timers consumes the wrench even on a failed use (all other records behave the same way).",
    }
    jwrite(EVID / "elevator_state_provenance.json", provenance)

    # ---- wrench handler standalone evidence --------------------------
    jwrite(EVID / "wrench_handler_31.json", {
        "schema": "rom-inspector-phase13-wrench-handler/1", "rom_sha256": rom_sha,
        "item_text_record": {"text_index": 17, "text": "A SOLID MmETAL / WwRENCH"},
        "t13_record": t13_by_idx[2],
        "jump_table_address": "$8C3D", "jump_table_index": 31, "handler_cpu": "$BACC", "handler_bank": 0,
        "disassembly": rom.disasm(0, 0xBACC, 0xBAFC),
        "helpers": {
            "f84c_overlap": rom.disasm(15, 0xF84C, 0xF883),
            "queue_slot_clear_8c30": rom.disasm(0, 0x8C30, 0x8C3D),
            "score_add_d3f4": rom.disasm(15, 0xD3F4, 0xD413),
            "item_use_dispatch_8bc0": rom.disasm(0, 0x8BC0, 0x8C30),
            "t13_record_pointer_f8b5": rom.disasm(15, 0xF8B5, 0xF8E6),
        },
        "decoded": ITEM_HANDLER_FACTS[31],
        "dispatch_consequences": "Item-use dispatch ($8BC0) runs when anim_state==$11 and anim_index==0 and queue.f2==0: plays SFX 12, copies T13 record pointer via $F8B5, spawns a T13 slot display entry at the player's position, sets timers $95-$98=1, F2=1, then jumps via $8C3D[record.byte6]. The queue-shift routine $8AA4 then removes the used item after 24 frames (slot 3 overwritten by slot 2 shift).",
        "confidence": "high (static disassembly + helper decode)",
    })

    # ---- item use handlers -------------------------------------------
    jt = rom.read(0, 0x8C3D, 80)
    table = [{"index": i, "handler_cpu": f"${jt[2 * i] | (jt[2 * i + 1] << 8):04X}"} for i in range(40)]
    recs_by_handler: dict[int, list] = {}
    for r in t13_doc["records"]:
        recs_by_handler.setdefault(r["item_use_handler_index"], []).append(r["record_index"])
    jwrite(EVID / "item_use_handlers.json", {
        "schema": "rom-inspector-phase13-item-use-handlers/1", "rom_sha256": rom_sha,
        "jump_table_cpu": "$8C3D", "jump_table_bank": 0, "table": table,
        "decoded_handlers": {str(k): {**v, "records_using_handler": recs_by_handler.get(k, [])} for k, v in sorted(ITEM_HANDLER_FACTS.items())},
        "consumption_model": "All item uses share the $8BC0 dispatch: timers $95-$98=1 and f2=1 cause $8AA4 to shift the inventory queue right and drop slot 3 (the used item) after 24 frames; handlers additionally call $8C30 to clear the temporary thrown-item display slot. This is independent of the handler and applies to handler 0 (no-op) too.",
        "evidence": ["bank0:$8BC0-$8C3D", "bank0:$8C30-$8C3C", "bank0:$8AA4-$8AE4", "fixed:$F8B5-$F8E5", "fixed:$D3F4-$D413"],
    })

    # ---- T02 handler analysis ----------------------------------------
    h5_table = list(rom.read(1, 0x8C8D, 150))
    h9_table = list(rom.read(1, 0x8E01, 147))
    h9_vec = list(rom.read(1, 0x9C2B, 24))
    h10_table = list(rom.read(1, 0x8F94, 224))
    h12_table = list(rom.read(1, 0x9074, 27))
    h8_full = list(rom.read(1, 0x8D4B, 182))
    jwrite(EVID / "t02_handlers.json", {
        "schema": "rom-inspector-phase13-t02-handlers/1", "rom_sha256": rom_sha,
        "dispatch": {"per_frame_cpu": "bank1:$8650-$86CD", "scan_cpu": "fixed:$F883-$F8E5",
                     "frame_handler_table_bank": 1, "frame_handler_table_cpu": "$9F8C",
                     "init_handler_table_bank": 1, "init_handler_table_cpu": "$9FA9",
                     "state_pointer": "$D5/$D6 initialised to $04E5/$04 per room enter ($8650/$868F)",
                     "state_stride_by_handler": {str(k): v["state_bytes"] for k, v in T02_HANDLERS.items()},
                     "visited_flag_selection": "LDX $03D2 (8-bit dispatch index; wraps mod 256); LDY $C200,X -> flag byte index; LDA $0774,Y; AND/EOR $F918,X&7",
                     "visited_flag_init": "$0774-$0793 initialised to $FF at new game (verified boot RAM 0x774..0x793 = FF)"},
        "handlers": {str(k): v for k, v in sorted(T02_HANDLERS.items())},
        "decoded_kinds": {
            "oscillating_bonus_object": {
                "handler_index": 5, "frame_cpu": "$95D5-$9697", "table_cpu": "$8C8D", "stride": 5,
                "fields": ["world_x_lo", "world_x_hi", "y_min", "y_max", "rng_threshold"],
                "state": "2 bytes at ($D5): [y, dir]; pointer advances by 2",
                "semantics": "Visible only when (world_x - scroll.left) high byte == 0. Clamps y to [y_min,y_max] (min: y=min+1? see disasm $9613 -> state y=min+1 then dir=0; max overshoot clamps to max+1 then dir=0; direction resumes from RNG). When dir==0 and (frame&7)==0: RNG($FC9E); if result < rng_threshold: y=min_y, then dir increments (1 down/FF up, moving 1px per visible frame); movement continues 1px/frame; when dir>=0x10 animation byte $33 animates. At $9676 $F81A(world_x, y+0x10) overlap with meter value==display ($F3==$F4) and inventory queue B slots 1..3 not containing record $2B (43): meter +2 ($F328 A=2).",
                "gameplay_effect": "Collectible bonus object (+2 meter) in rooms 0x2D/0x2E; no visited flag, re-collectable whenever overlapping after meter display settles.",
            },
            "wandering_hazard_object": {
                "handler_index": 9, "frame_cpu": "$9ADA-$9C2A", "table_cpu": "$8E01", "stride": 7,
                "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "y_min", "y_max", "attr"],
                "vectors": "dx table $9C2B/$9C2F = -2,-1,+1,+2; bounce/animation $9C33 (16 bytes)",
                "state": "5 bytes at ($D5): [x_lo, x_hi, y, rnd, frame_counter]; pointer advances by 5",
                "semantics": "Clamps/wraps x,y to table bounds (RNG re-seed $23 on clamp); when (frame&0x3F)==0 RNG re-seed; movement only on even frames (frame bit0==0): dx/dy selected by nibbles of rnd masked by (frame>>1)&3 using table vectors; frame_counter++ each call; draws animated quad ($D7DD or $D85A depending on rnd&0x0F<8) with tile base from $9C33[frame_counter&0x0F]. Overlap only when $03CC==0 and screen-x hi==0: $F84C(x+0x10, half 12x12) hit -> rooms 0x15/0x16: meter +2; otherwise toggles $03CB (horizontal control inversion), sets fall counter $03CC=0x0F, SFX 14.",
                "gameplay_effect": "Room 0x11 entry 78 param 1 is a hostile wandering object that inverts horizontal control and sets the fall/stun counter on contact.",
            },
            "horizontal_moving_platform": {
                "handler_index": 10, "frame_cpu": "$9C51-$9D59", "table_cpu": "$8F94", "stride": 8,
                "fields": ["x_min_lo", "x_min_hi", "x_max_lo", "x_max_hi", "screen_y", "tile_or_attr", "interval", "meter_add"],
                "state": "4 bytes at ($D5): [x_lo, x_hi, direction_state, timer]; pointer advances by 4",
                "semantics": "Timer++ ; when timer >= interval: timer=0; if dir_state==1 x++ ; elif dir_state==0xFF x-- ; else dir_state=1. Clamps x to [x_min,x_max] setting direction 1/FF. Visible when ((screen_x_hi+1)&0xFF)<3; draws $D7DD when dir_state negative else $D85A. Overlap when $F3==$F4 (meter settled), screen_x_hi==0 and $F81A(x+8, table.screen_y+0x10...): meter += table.meter_add.",
                "gameplay_effect": "Horizontally oscillating bonus objects in room 0x2D (params 23,24,25; meter add 3).",
            },
            "visited_bonus_pickup": {
                "handler_index": 12, "frame_cpu": "$9F13-$9F89", "table_cpu": "$9074", "stride": 3,
                "fields": ["world_x_lo", "world_x_hi", "screen_y"],
                "state": "none (pointer not advanced)",
                "semantics": "JSR $9167 visited-bit test (flag byte $0774[$C200[$03D2]] & $F918[$03D2&7]); skip if clear. Visible when hi==0 or (hi==FF and lo>=F8); draws $D7DD tile base $88 (frame < $F5) / $A8. Overlap $F84C(world_x+8, table.y+0x10, half 12x10) hit -> JSR $917A toggles visited bit, meter += $CE (signed -50, saturating at 0), score +10 ($D3F4 A=1,Y=2), SFX $10 (16).",
                "gameplay_effect": "Hazard-like visited pickup in rooms 0x2D/0x2E/0x2F: costs 50 meter (clamped at 0), awards 10 score, disappears permanently for the session.",
            },
            "reference_existing": {
                "handler_0": "oscillating_meter_object (Phase 10 model): $919E table $8AB3 stride 4, meter +20",
                "handler_2_3": "overlap_toggle_object (Phase 10 model): $9365/$93CA, tables $8BA0/$8C18 stride 3, toggles visited bit, sets $03D3 pickup state",
                "handler_6": "moving_meter_platform (Phase 11/12 model): $9734 table $8E94 stride 8, meter +6 / SFX19",
                "handler_8": "bouncing_meter_object (Phase 12 model): $9991 table $8D4B stride 7; full table is 26 entries ($8D4B-$8E00); vectors $9AB4 (24 bytes)",
            },
        },
        "raw_tables_hex": {
            "handler5_8C8D": bytes(h5_table).hex(), "handler9_8E01": bytes(h9_table).hex(),
            "handler9_vectors_9C2B": bytes(h9_vec).hex(), "handler10_8F94": bytes(h10_table).hex(),
            "handler12_9074": bytes(h12_table).hex(), "handler8_full_8D4B": bytes(h8_full).hex(),
        },
        "evidence": ["bank1:$8650-$86CD", "bank1:$9167-$918F", "bank1:$95D5-$9697", "bank1:$9ADA-$9C2A",
                     "bank1:$9C51-$9D59", "bank1:$9F13-$9F89", "fixed:$C200-$C2FF", "fixed:$F918-$F91F"],
    })

    # ---- room script handlers ----------------------------------------
    def dis(bank, a, b):
        return rom.disasm(bank, a, b)
    jwrite(EVID / "room_script_handlers.json", {
        "schema": "rom-inspector-phase13-room-script-handlers/1", "rom_sha256": rom_sha,
        "dispatcher": {"fixed_cpu": "$F482-$F4B7", "stream_pointer": "$C9/$CA copied to $CB/$CC; bank1 read; bank0 handler execution",
                       "fixed_shims": {"$F4E1": "3 params -> bank0 $87E4 meter bonus object", "$8966": "T13 slot scan",
                                       "$F4DB": "1 param -> $F4BE then JMP $B8D3 (bank8 OAM priority pass variant)",
                                       "$F9D6": "bank14 $BEFC", "$F9DE": "bank14 $BEE1", "$F9E6": "bank14 $BED4",
                                       "$FC2B": "bank8 $B9FA", "$9DDC": "bank0 vertical lift"}},
        "handlers": {
            "$95DA": {"room_bank": 0, "classification": "gameplay_state (bridge animation)", "state": "$0728",
                      "summary": "Room 0x11: if $0728==0 -> JMP $96A7 (no-op); else INC $0728 (cap $10) and draw the opened-bridge tile chain at x=$0350+ via $D7BF; tile $8D; presentation-driven by $0728 set by item handler 6 ($96AA)."},
            "$87A5": {"room_bank": 0, "classification": "presentation_state ($B1)", "state": "$00B1",
                      "summary": "Room 0x11: sets $B1 = $98 when 0x30E<=world_x<0x3AE (782..941), else $C8; $B1 is read by bank8 presentation code ($B9FA/$B8A3)."},
            "$FC2B": {"room_bank": 15, "classification": "presentation", "summary": "LDA #$08; STA $C012 (select PRG bank 8); JMP $B9FA (bank8 presentation)."},
            "$A30D": {"room_bank": 0, "classification": "presentation (animated decor)", "state": "$00B2",
                      "summary": "Room 0x11: selects decor tile list pointer $A3C6 and count $1F; $A319 draws frame-animated tiles into $0100 staging via $A360; no gameplay RAM writes outside $B2/$0100+."},
            "$B252": {"room_bank": 0, "classification": "gameplay_state (bonus entity group)", "state": "$0517-$051E? ($0517-$051A per entity x6)",
                      "summary": "Room 0x11: 6 bonus entities; state per entity [world_x_lo, world_x_hi, y, velocity]; RNG spawn/reset when y==$C8; overlap $F81A(x, y) when $F5==0 and fall.counter==0 -> meter +5 ($F328 A=5)."},
            "$F9D6": {"room_bank": 14, "classification": "presentation_state ($B4) + RNG OAM fill", "state": "$00B4",
                      "summary": "Room 0x11: JMP $BEFC (variant of ambient effect; skips the $B4 negative clamp): every 4th frame $B4 update (0->$7F when rng.b&3==0, then +1); OAM fill loop consumes RNG; presentation sprites not semantically mapped."},
            "$BAFC": {"room_bank": 0, "classification": "presentation (control machine draw; reads $0738)", "state": "reads $0738",
                      "summary": "Room 0x2D: LDA $0738; if 0 return; if 2<=world_x_hi<5 draw 3x2 sprite tiles at x=$03E8=1000 via $D7BF; tile $92 (direction frames) and $91 (enabled overlay) with attr $80/$81; presentation only."},
            "$87C7": {"room_bank": 0, "classification": "presentation_state ($B1)", "state": "$00B1",
                      "summary": "Room 0x2D: sets $B1 = $04 when world_x>=0x490 (1168) or $B1=$4E when 0x430<=world_x<0x490, else $C8; via $879B JMP $F4AF."},
            "$99A2": {"room_bank": 0, "classification": "gameplay_state (mine cart trigger/ride)", "state": "$BF,$C0,$A3,$9C/$9D,$AC,$AD,$A5",
                      "summary": "Room 0x2E: if anim_state ($A5) != 0x1D: draw cart object at x=$0068 via $9B17; if world_x_hi==0 and world_x<0x87 (135): $D0C8(0x1D) sets animation state 0x1D, $BF=$68, $C0=$31, world_x=$BF, screen_y=$C0 ($99BF-$99CD). If anim_state==0x1D: dec $BF; if $BF<4: screen_y=$01, JMP next; else world_x=$BF, screen_y=$C0, clear $AC/$AD, state 0x1D. Connects to top exit record $C859 threshold 200 -> special stub 0x7D (mine cart ride)."},
            "$B43F": {"room_bank": 0, "classification": "gameplay_state + presentation (dragon egg lair effect)", "state": "$0517-$0528, $051F-$0524",
                      "summary": "Room 0x2E: scans inventory queue B slots 1..3 for record $30 (48) or $31 (49) (dragon egg); if carried and world_x>=0x0670 (1648) sets $0527/$0526; initialises/draws the dragon nest at x=$0672; RNG/SFX4 state machine ($051F counter, $0523/$0524 timers) selecting 5-byte animation records from $B39E table; draw via $D7DD/$D85A. Not fully reconstructed in Phase 13 (documented dependency)."},
            "$B129": {"room_bank": 0, "classification": "gameplay_state (bonus entity group, random)", "state": "$0517-$051A per entity x6",
                      "summary": "Room 0x2F: 6 bonus entities; when state $0519==0 spawn with RNG ($0517/$0518 world_x, $0518+1 high byte, $0519 y, $051A velocity); y decreases/increases; when 0xBE<=y<0xDC resets; overlap $F81A(x,y) when fall.counter==0 and $F5==0 -> meter +8 ($F328 A=8)."},
            "$A2F9": {"room_bank": 0, "classification": "presentation (animated decor)", "state": "$00B2",
                      "summary": "Room 0x2F: sets $B2=$17, pointer $A456, draws decor list via $A319; presentation only."},
            "$9D1B": {"room_bank": 0, "classification": "gameplay_state (dynamite blast sequence)", "state": "$0732",
                      "summary": "Room 0x2F: if world_x_hi==6, anim_state==0x10, $0732==1 and $F84C(x=$063B=1595, center_y=$48=72, half 20x32) -> SFX 8, $0732=2. Then while $0732!=0: if 1 skip; else increment (cap $16); at $0732==$16 queues tile updates $9754 (tile $48 X=$2D Y=1; tile $53 X=$2E Y=1), resets $0732=0, draws object via $9B17 at $05EA tile $6A, JMP next."},
        },
        "disassembly": {
            "$95DA": dis(0, 0x95DA, 0x96A7), "$87A5": dis(0, 0x87A5, 0x87C7), "$87C7": dis(0, 0x87C7, 0x87E4),
            "$FC2B": dis(15, 0xFC2B, 0xFC33), "$BAFC": dis(0, 0xBAFC, 0xBB43), "$99A2": dis(0, 0x99A2, 0x99FD),
            "$9D1B": dis(0, 0x9D1B, 0x9DA6), "$B43F_head": dis(0, 0xB43F, 0xB4EE)[:110],
            "$B129_head": dis(0, 0xB129, 0xB199), "$B252_head": dis(0, 0xB252, 0xB2A0),
        },
        "evidence": ["fixed:$F482-$F4B7", "bank0:$95DA/$87A5/$87C7/$BAFC/$99A2/$9D1B/$B43F/$B129/$B252/$A30D/$A2F9",
                     "bank14:$BED4-$BF30", "bank8:$B9FA"],
    })

    # ---- special stub 0x7D -------------------------------------------
    jwrite(EVID / "special_stubs.json", {
        "schema": "rom-inspector-phase13-special-stubs/1", "rom_sha256": rom_sha,
        "stub_room_ids": "0x7A-0x7F", "fixed_code_range": "$E190-$E382",
        "stub_0x7D": {
            "entry_cpu": "$E25D-$E2F5 (expected 0x7D handler: LDA #$0D; STA $C017 selects bank 13; JSR $E129 save gameplay state; JSR $E11F clear state; JSR $8013 bank13 minigame; JSR $E142 restore)",
            "static_targets": [
                {"result_a": 0, "target_room": "0x2E", "world_x": 162, "screen_y": 64, "path": "$E274-$E27E -> $E294"},
                {"result_a": 1, "target_room": "0x2E", "world_x": 1488, "screen_y": 40, "path": "$E285-$E294 (D0C8(3))"},
                {"result_a": 2, "target_room": "0x12", "world_x": 2832, "screen_y": 96, "note": "$E29F-$E2B4 sets $03D7=2"},
                {"result_a": 3, "target_room": "0x18", "world_x": 100, "screen_y": 120, "path": "$E2B9-$E2D1"},
                {"default": "target_room 0x1E world_x 16 screen_y 29, D0C8(5)"},
            ],
            "exit_record_referencing_stub": "room 0x2E top exit list record $C859 threshold 200 -> target 0x7D",
            "classification": "STATIC; destination of the mine-cart ride in-room trigger ($99A2 state $1D) and the 0x2E top exit; minigame body not reconstructed (later phase)",
            "disassembly_head": dis(15, 0xE25D, 0xE2F6),
        },
        "evidence": ["phase7:special_stubs", "fixed:$E190-$E382", "fixed:$E25D-$E2F5"],
    })

    # ---- T13 mine records --------------------------------------------
    recs = []
    for idx in MILE_RELEVANT_T13:
        r = t13_by_idx[idx]
        recs.append({**r, "handler_fact": ITEM_HANDLER_FACTS.get(r["item_use_handler_index"], {})})
    jwrite(EVID / "t13_mine_records.json", {
        "schema": "rom-inspector-phase13-t13-mine-records/1", "rom_sha256": rom_sha,
        "records": recs,
        "duplicate_dragon_egg": {
            "records": [48, 49], "item_text": "A WARM GOLDEN / DRAGON EGG",
            "placements": [{"record": 48, "room": "0x05", "world_x": 148, "screen_y": 240},
                           {"record": 49, "room": "0x2E", "world_x": 1680, "screen_y": 160}],
            "handler_index": 0,
            "semantics": "Both records carry the same item name and handler index 0 (no item-use action). Room 0x2E script handler $B43F scans inventory queue B slots 1..3 for either record index ($30/$31) to drive the dragon nest effect near world_x $0670. Whether the two placements represent two obtainable eggs or alternative placements is not fully resolved; static evidence shows two distinct T13 records.",
        },
        "cymbals_conflict": {
            "record": 58, "rom_room": "0x2D", "world_x": 1800, "screen_y": 90,
            "guide_claim": "area under bridge right of volcano (GUIDE-ITEM-048, CONFLICTING_EVIDENCE in Phase 13A)",
            "rom_handler": "handler 24 ($9C49) plays SFX 0/8 unconditionally; room-specific branch requires room 0x06 ($93==6) and $0731==0",
            "resolution_status": "UNRESOLVED: target ROM places record 58 in room 0x2D; no bridge/volcano text or alternate record found. Preserved as conflict.",
        },
    })

    # ---- manifest -----------------------------------------------------
    files = []
    for p in sorted(EVID.iterdir()):
        if p.name == "rom_evidence_manifest.json":
            continue
        files.append({"path": p.name, "sha256": sha256_file(p), "size_bytes": p.stat().st_size})
    jwrite(EVID / "rom_evidence_manifest.json", {
        "schema": "rom-inspector-phase13-rom-evidence-manifest/1", "rom_sha256": rom_sha,
        "generated_by": "tools/game_ir/build_phase13_evidence.py", "files": files,
        "classification": "STATIC",
    })
    print("phase13 evidence written:", len(files), "files")


if __name__ == "__main__":
    main()
