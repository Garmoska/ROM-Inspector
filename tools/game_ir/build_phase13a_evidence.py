"""Phase 13A -- static ROM evidence extraction for gameplay knowledge integration.

Read-only static extraction from the target ROM plus compilation of existing
project evidence.  Writes deterministic JSON files under
``output/semantic-model-v2/phase-13a/evidence/``.  Does not touch the ROM,
Game IR, or any protected artifact.

Run from the repository root:
    python tools/game_ir/build_phase13a_evidence.py
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROM_PATH = ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
EXPECTED_ROM_SHA256 = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
P13 = ROOT / "output" / "semantic-model-v2" / "phase-13a"
EVID = P13 / "evidence"

HEADER_SIZE = 16
BANK_SIZE = 0x4000
FIXED_BANK = 15

# Static addresses (CPU addresses within their bank; fixed bank base $C000).
ITEM_TEXT_TABLE_BANK = 1
ITEM_TEXT_TABLE_START_CPU = 0x8067          # file 0x4077 (first record prefix bytes)
ITEM_TEXT_TABLE_END_CPU = 0x8650            # exclusive; last text "A BARREL OF PIRATES RUM" $FF is $864F
T13_TABLE_CPU = 0xF599                      # fixed bank; 64 x 10-byte records
T13_RECORDS = 64
T13_STRIDE = 10
SECRET_TABLE_BANK = 13
SECRET_ROOMS_CPU = 0xB3CC
SECRET_XLO_CPU = 0xB49F
SECRET_XHI_CPU = 0xB572
SECRET_Y_CPU = 0xB645
SECRET_TABLE_LEN = 211
STAR_COUNTER_INIT_CPU = 0xF920              # fixed bank: $F920-$F92F
STAR_COUNTER_DEC_CPU = 0xFC74               # fixed bank: $FC74-$FC8C
ITEM_USE_JUMP_TABLE_CPU = 0x8C3D            # bank 0
WRENCH_HANDLER_INDEX = 31
WRENCH_HANDLER_CPU = 0xBACC                 # bank 0
INVENTORY_QUEUE_CPU = 0x8AA4                # bank 0: $8AA4-$8AE2


def cpu_to_file(bank: int, cpu: int) -> int:
    base = 0xC000 if bank == FIXED_BANK else 0x8000
    return HEADER_SIZE + bank * BANK_SIZE + (cpu - base)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode_text(raw: bytes) -> str:
    """Decode bank-1 game text.

    ASCII printable text, $FE = line break, $FD/$FF terminators.  Text blocks
    are prefixed by non-printing control codes $A0 and $63 ('c') and sometimes
    $FC; those leading control bytes are stripped before the first printable
    character (they are not part of the displayed text: every room description
    string starts with the $63 control byte).
    """
    out: list[str] = []
    started = False
    for b in raw:
        if b in (0xFD, 0xFF):
            break
        if not started and b in (0x00, 0x0A, 0x0D, 0x63, 0xA0, 0xFC):
            continue
        if b == 0xFE:
            out.append(" / ")
            started = True
        elif 0x20 <= b < 0x7F:
            started = True
            out.append(chr(b))
        # other control bytes (<0x20 or glyph command bytes) are skipped
    return "".join(out).strip()


def parse_item_text_table(rom: bytes) -> list[dict]:
    """Parse 55 item-name text records in bank 1 starting at $8067 (file 0x4077)."""
    start = cpu_to_file(ITEM_TEXT_TABLE_BANK, ITEM_TEXT_TABLE_START_CPU)
    end = cpu_to_file(ITEM_TEXT_TABLE_BANK, ITEM_TEXT_TABLE_END_CPU)
    records: list[dict] = []
    cur = start
    i = start
    while i < end:
        if rom[i] == 0xFF:
            raw = rom[cur:i + 1]
            records.append({
                "index": len(records),
                "file_offset": f"0x{cur:05X}",
                "bank": ITEM_TEXT_TABLE_BANK,
                "cpu_address": f"${0x8000 + (cur - cpu_to_file(ITEM_TEXT_TABLE_BANK, 0x8000)):04X}",
                "prefix_bytes_hex": raw[:2].hex(),
                "raw_bytes_hex": raw.hex(),
                "decoded_text": decode_text(raw[2:]),
                "byte_length": len(raw),
            })
            cur = i + 1
        i += 1
    return records


def parse_t13_records(rom: bytes, text_by_cpu: dict[int, dict]) -> list[dict]:
    """Parse the 64 x 10-byte T13 pickup records from fixed bank $F599.

    Field interpretation used here (all derived from this ROM):
      byte 0      room id ($FF = dummy/non-room entry)
      bytes 1-2   world X little-endian (lo + hi*256)
      byte 3      screen Y
      bytes 4-5   source graphics pointer (bank 3 object tiles)
      byte 6      item-use handler index ($8C3D jump-table entry; 0 = none/RTS)
      bytes 7-8   little-endian pointer to the bank-1 item-name text record
      byte 9      special-flag index
    """
    base = cpu_to_file(FIXED_BANK, T13_TABLE_CPU)
    records: list[dict] = []
    for idx in range(T13_RECORDS):
        raw = rom[base + idx * T13_STRIDE: base + idx * T13_STRIDE + T13_STRIDE]
        item_text_cpu = raw[7] | (raw[8] << 8)
        text_rec = text_by_cpu.get(item_text_cpu)
        records.append({
            "record_index": idx,
            "file_offset": f"0x{base + idx * T13_STRIDE:05X}",
            "table_cpu_address": f"${T13_TABLE_CPU + idx * T13_STRIDE:04X}",
            "raw_bytes_hex": raw.hex(),
            "room_id": raw[0],
            "room_hex": f"0x{raw[0]:02X}",
            "world_x": raw[1] + (raw[2] << 8),
            "screen_y": raw[3],
            "source_tiles_cpu": f"${raw[4] | (raw[5] << 8):04X}",
            "item_use_handler_index": raw[6],
            "item_text_pointer_cpu": f"${item_text_cpu:04X}",
            "item_text_index": text_rec["index"] if text_rec else None,
            "item_text": text_rec["decoded_text"] if text_rec else None,
            "special_flag_index": raw[9],
            "item_text_pointer_resolves": text_rec is not None,
        })
    return records


def parse_room_descriptions(rom: bytes) -> list[dict]:
    inv = json.loads((ROOT / "output" / "semantic-model-v2" / "phase-7" / "room_descriptor_inventory.json").read_text(encoding="utf-8"))
    out: list[dict] = []
    for h in inv["room_headers"]:
        ptr = h.get("description_text_pointer")
        if h["room_id"] >= 0x32 or ptr is None:
            out.append({"room_id": h["room_id"], "room_hex": f"0x{h['room_id']:02X}", "description_text_pointer": ptr, "decoded_text": None})
            continue
        cpu = int(ptr[1:], 16)
        foff = cpu_to_file(1, cpu)
        raw = rom[foff:foff + 160]
        out.append({
            "room_id": h["room_id"],
            "room_hex": f"0x{h['room_id']:02X}",
            "description_text_pointer": ptr,
            "file_offset": f"0x{foff:05X}",
            "raw_prefix_hex": raw[:40].hex(),
            "decoded_text": decode_text(raw),
        })
    return out


def parse_hidden_secret_summary(rom: bytes) -> dict:
    def read(bank: int, cpu: int, n: int) -> list[int]:
        f = cpu_to_file(bank, cpu)
        return list(rom[f:f + n])
    rooms = read(SECRET_TABLE_BANK, SECRET_ROOMS_CPU, SECRET_TABLE_LEN)
    xlo = read(SECRET_TABLE_BANK, SECRET_XLO_CPU, SECRET_TABLE_LEN)
    xhi = read(SECRET_TABLE_BANK, SECRET_XHI_CPU, SECRET_TABLE_LEN)
    ys = read(SECRET_TABLE_BANK, SECRET_Y_CPU, SECRET_TABLE_LEN)
    entries = []
    for i, r in enumerate(rooms):
        if r == 0xFF:
            break
        entries.append({"table_index": i, "room_id": r, "world_x": xlo[i] | (xhi[i] << 8), "screen_y": ys[i]})
    per_room: dict[str, int] = {}
    for e in entries:
        key = f"0x{e['room_id']:02X}"
        per_room[key] = per_room.get(key, 0) + 1
    return {
        "source_tables": {
            "secret_rooms": {"bank": SECRET_TABLE_BANK, "cpu": f"${SECRET_ROOMS_CPU:04X}", "length": SECRET_TABLE_LEN},
            "secret_x_lo": {"bank": SECRET_TABLE_BANK, "cpu": f"${SECRET_XLO_CPU:04X}", "length": SECRET_TABLE_LEN},
            "secret_x_hi": {"bank": SECRET_TABLE_BANK, "cpu": f"${SECRET_XHI_CPU:04X}", "length": SECRET_TABLE_LEN},
            "secret_y": {"bank": SECRET_TABLE_BANK, "cpu": f"${SECRET_Y_CPU:04X}", "length": SECRET_TABLE_LEN},
        },
        "entry_count": len(entries),
        "terminator_room_byte": rooms[len(entries)],
        "entries_per_room": dict(sorted(per_room.items())),
        "entries": entries,
    }


def main() -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    rom = ROM_PATH.read_bytes()
    rom_sha = sha256_bytes(rom)
    if rom_sha != EXPECTED_ROM_SHA256:
        raise SystemExit(f"ROM SHA-256 mismatch: {rom_sha}")

    item_texts = parse_item_text_table(rom)
    text_by_cpu = {int(t["cpu_address"][1:], 16): t for t in item_texts}
    t13 = parse_t13_records(rom, text_by_cpu)
    descriptions = parse_room_descriptions(rom)
    secrets = parse_hidden_secret_summary(rom)

    # ---- ROM identity -------------------------------------------------
    identity = {
        "schema": "rom-inspector-phase13a-rom-identity/1",
        "rom_path": ROM_PATH.relative_to(ROOT).as_posix(),
        "sha256": rom_sha,
        "size_bytes": len(rom),
        "header": {"format": "NES 2.0", "mapper": 71, "prg_banks_16k": 16, "chr_ram_bytes": 8192},
        "fixed_bank": FIXED_BANK,
        "fixed_bank_file_base": f"0x{cpu_to_file(FIXED_BANK, 0xC000):05X}",
        "sha256_checked": True,
    }

    # ---- item text table ---------------------------------------------
    item_text_doc = {
        "schema": "rom-inspector-phase13a-rom-item-text-table/1",
        "rom_sha256": rom_sha,
        "table_bank": ITEM_TEXT_TABLE_BANK,
        "table_start_cpu": f"${ITEM_TEXT_TABLE_START_CPU:04X}",
        "table_start_file_offset": f"0x{cpu_to_file(ITEM_TEXT_TABLE_BANK, ITEM_TEXT_TABLE_START_CPU):05X}",
        "table_end_file_offset_exclusive": f"0x{cpu_to_file(ITEM_TEXT_TABLE_BANK, ITEM_TEXT_TABLE_END_CPU):05X}",
        "record_count": len(item_texts),
        "method": "Scan bank-1 item text area; each record is two prefix bytes followed by ASCII text terminated by $FF ($FE = line break).",
        "classification": "STATIC",
        "records": item_texts,
    }

    # ---- T13 records --------------------------------------------------
    t13_doc = {
        "schema": "rom-inspector-phase13a-rom-t13-item-records/1",
        "rom_sha256": rom_sha,
        "table_cpu_address": f"${T13_TABLE_CPU:04X}",
        "table_file_offset": f"0x{cpu_to_file(FIXED_BANK, T13_TABLE_CPU):05X}",
        "record_count": T13_RECORDS,
        "stride": T13_STRIDE,
        "field_mapping": {
            "byte0": "room_id ($FF = dummy entry; records 0-1)",
            "bytes1_2": "world_x little-endian (lo + hi*256); cross-checked against Phase 12 IR world_x values (records 7/59/60)",
            "byte3": "screen_y",
            "bytes4_5": "source object tile graphics pointer (bank 3)",
            "byte6": "item-use handler index ($8C3D jump-table entry; 0 = RTS/no handler)",
            "bytes7_8": "bank-1 item-name text record pointer (little-endian)",
            "byte9": "special-flag index",
        },
        "pointer_resolution": {
            "resolved": sum(1 for r in t13 if r["item_text_pointer_resolves"]),
            "total": len(t13),
            "all_resolved": all(r["item_text_pointer_resolves"] for r in t13),
        },
        "classification": "STATIC",
        "records": t13,
    }

    # ---- room descriptions -------------------------------------------
    desc_doc = {
        "schema": "rom-inspector-phase13a-rom-room-descriptions/1",
        "rom_sha256": rom_sha,
        "source": "bank1 room header bytes 16-17 (description_text_pointer) -> bank-1 ASCII text",
        "classification": "STATIC",
        "room_count": sum(1 for d in descriptions if d["decoded_text"]),
        "rooms": descriptions,
    }

    # ---- hidden secret table -----------------------------------------
    secrets["schema"] = "rom-inspector-phase13a-rom-hidden-secret-table/1"
    secrets["rom_sha256"] = rom_sha
    secrets["classification"] = "STATIC"
    secrets["star_counter"] = {
        "ram_address": "$0770",
        "init_site_cpu": f"${STAR_COUNTER_INIT_CPU + 0x0A:04X}",
        "init_site_file_offset": f"0x{cpu_to_file(FIXED_BANK, STAR_COUNTER_INIT_CPU + 0x0A):05X}",
        "init_bytes_hex": rom[cpu_to_file(FIXED_BANK, STAR_COUNTER_INIT_CPU + 0x0A):cpu_to_file(FIXED_BANK, STAR_COUNTER_INIT_CPU + 0x0F)].hex(),
        "init_value": 0xFA,
        "init_disassembly": [
            "$F920: LDY #$20; LDA #$FF; STA $074E,Y; DEY; BNE (fill $074F-$076E = $FF availability flags)",
            "$F92A: LDA #$FA (250); STA $0770; RTS",
        ],
        "decrement_site_cpu": f"${STAR_COUNTER_DEC_CPU + 0x15:04X}",
        "decrement_site_file_offset": f"0x{cpu_to_file(FIXED_BANK, STAR_COUNTER_DEC_CPU + 0x15):05X}",
        "decrement_bytes_hex": rom[cpu_to_file(FIXED_BANK, STAR_COUNTER_DEC_CPU + 0x15):cpu_to_file(FIXED_BANK, STAR_COUNTER_DEC_CPU + 0x18)].hex(),
        "decrement_disassembly": "$FC74-$FC8C: XOR availability bit ($FC53-style lookup) and DEC $0770 on hidden-secret pickup",
        "interpretation": "New-game init stores 250 ($FA) in $0770; hidden-secret pickup decrements $0770. Total magic-star counter = 250.",
        "evidence_status": "STATICALLY_CONFIRMED",
    }

    # ---- Keldor streets / tunnel link verification -------------------
    inv = json.loads((ROOT / "output" / "semantic-model-v2" / "phase-7" / "room_descriptor_inventory.json").read_text(encoding="utf-8"))
    scripted = []
    for t in inv["scripted_transitions"]:
        scripted.append({
            "record_index": t["record_index"], "cpu_address": t["cpu_address"],
            "source_room": t["source_room"], "source_room_hex": t["source_room_hex"],
            "dest_room": t["dest_room"], "dest_room_hex": t["dest_room_hex"],
            "trigger_x": t["trigger_x"], "trigger_y": t["trigger_y"], "flag_index": t["flag_index"],
        })
    exit_lists = []
    for hex_id, recs in inv["exit_lists"].items():
        exit_lists.append({"room_hex": hex_id, "records": [
            {"list_index": r["list_index"], "record_cpu": r["record_cpu"], "threshold": r["threshold"],
             "target_room": r["target_room"], "target_room_hex": r["target_room_hex"]} for r in recs]})
    exit_doc = {
        "schema": "rom-inspector-phase13a-rom-exit-graph/1",
        "rom_sha256": rom_sha,
        "source_inventory": "output/semantic-model-v2/phase-7/room_descriptor_inventory.json",
        "exit_list_semantics": "Top list (list_index 1) and bottom list (list_index 2); per record threshold + target room; $FFFF threshold is the default/unbounded record; target $FF means none.",
        "normal_room_count": 50,
        "exit_lists": exit_lists,
        "scripted_transitions": scripted,
        "special_stubs": inv["special_stubs"],
        "statically_reachable_normal_rooms": inv["reachability"]["statically_reachable_normal_rooms"],
        "classification": "STATIC",
    }

    # ---- edition verification ----------------------------------------
    def rec(i: int) -> dict:
        return t13[i]

    def item_text(i: int) -> dict:
        return item_texts[i]

    text_idx_by_name = {t["decoded_text"]: t["index"] for t in item_texts}
    assert text_idx_by_name["A SOLID MmETAL / WwRENCH"] == 17
    assert rec(2)["item_text_index"] == 17
    assert rec(2)["room_id"] == 17
    assert rec(55)["item_text_index"] == 26 and rec(55)["room_id"] == 5
    assert rec(30)["item_text_index"] == 28 and rec(30)["room_id"] == 18
    assert rec(59)["item_text_index"] == 25 and rec(59)["room_id"] == 15
    assert rec(2)["item_use_handler_index"] == 31

    desc_by_room = {d["room_id"]: d["decoded_text"] for d in descriptions}
    assert "GRAND dIZZY" in desc_by_room[5]
    assert "CARBER BAY" in desc_by_room[18]
    assert "ELEVATOR" in desc_by_room[45] and "CONTROL" in desc_by_room[45]
    assert "COUNTRYSIDE" in desc_by_room[17]
    assert "BROKEN BRIDGE" in desc_by_room[24]

    jump_table_file = cpu_to_file(0, ITEM_USE_JUMP_TABLE_CPU)
    entries = []
    for i in range(40):
        val = rom[jump_table_file + 2 * i] | (rom[jump_table_file + 2 * i + 1] << 8)
        entries.append({"index": i, "handler_cpu": f"${val:04X}"})
    assert entries[WRENCH_HANDLER_INDEX]["handler_cpu"] == f"${WRENCH_HANDLER_CPU:04X}"

    ff = cpu_to_file(0, WRENCH_HANDLER_CPU)
    wrench_handler_bytes = rom[ff:ff + 0x30]

    ed = {
        "schema": "rom-inspector-phase13a-edition-verification/1",
        "rom_sha256": rom_sha,
        "target_edition": "NES_ALADDIN_1993",
        "target_edition_label": "Aladdin Compact Cartridge (1993)",
        "overall_confidence": "high",
        "conclusion": "The target ROM is the 1993 Aladdin Compact Cartridge (250-star, single wrench-operated mine elevator control) edition, not the 1991 gold cartridge.",
        "indicators": [
            {
                "indicator_id": "ED-01",
                "name": "Magic star total counter initialization",
                "expected_gold": "100 magic stars (counter initialises to 100 / $64).",
                "expected_aladdin": "250 magic stars (counter initialises to 250 / $FA).",
                "actual_rom_evidence": "$F92A: LDA #$FA (250); $F92C: STA $0770. $FC89: DEC $0770 on each hidden-secret star pickup ($FC74). Availability flags $074F-$076E initialized to $FF at $F920.",
                "evidence_sites": ["fixed:$F920-$F92F (file 0x3F930-0x3F93F)", "fixed:$FC74-$FC8C (file 0x3FC84-0x3FC9C)"],
                "evidence_source": "static ROM disassembly (tools/game_ir/build_phase13a_evidence.py; disasm via src/rom_inspector/cpu6502.py)",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "high",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "Counter init is unconditionally 250 at new-game init; no gold-cart branch observed in the target binary.",
            },
            {
                "indicator_id": "ED-02",
                "name": "Solid metal wrench item presence",
                "expected_gold": "Wrench not listed for the gold edition.",
                "expected_aladdin": "Wrench exists (Aladdin-only item) and repairs the mine elevator control machine.",
                "actual_rom_evidence": "Bank-1 item text record 17 'A SOLID MmETAL / WwRENCH' (CPU $8203 / file 0x4213). T13 pickup record 2 is placed in room 0x11 at world_x 1382, screen_y 120 with item-use handler index 31.",
                "evidence_sites": ["bank1:$8203 (item text record 17)", "fixed:$F5AD (T13 record 2)", "bank0:$8C3D+62 (jump-table entry 31 -> $BACC)"],
                "evidence_source": "static ROM extraction (item text table + T13 record bytes 7-8 pointer resolution 64/64)",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "high",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "None for presence; the FAQ landmark 'right of volcano' is not in the ROM room-description text but matches the countryside room 0x11 (Yolkfolk: volcano in background near the mine entrance).",
            },
            {
                "indicator_id": "ED-03",
                "name": "Mine elevator control architecture and wrench interaction",
                "expected_gold": "Four interacting toggle machines; toggling one affects adjacent machines.",
                "expected_aladdin": "Single control machine activated using a nearby item (wrench); afterwards all elevators work.",
                "actual_rom_evidence": "Item-use handler 31 ($BACC, jump table $8C3D[31]) is reachable only for room $2D (CMP #$2D; BNE -> RTS). On the $F84C overlap hit it clears the inventory queue ($8C30), writes 1 to $0738, $0739, $073A and $073B (the four elevator-enable flags) in one action, and awards score. $0738 is drawn as the control-machine enabled state at $BAFC; $073B is read at bank13 $8F77.",
                "evidence_sites": ["bank0:$BACC-$BAFB", "bank0:$8C3D+62", "bank0:$BAFC-$BB79", "bank13:$8F77"],
                "evidence_source": "static ROM disassembly",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "high",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "Runtime pickup of record 2 and use of the wrench at the control machine have not been naturally observed; exact control-machine sprite/position and gameplay flow pending Phase 13 work.",
            },
            {
                "indicator_id": "ED-04",
                "name": "Medicine recipe location",
                "expected_gold": "Found in the mine.",
                "expected_aladdin": "Found in Grand Dizzy's house.",
                "actual_rom_evidence": "T13 record 55 = item text 26 'AN OLD MmEDICINE / RECIPE' at room 0x05, world_x 310, screen_y 62. Room 0x05 header description pointer $A293 decodes to 'IN GRAND dIZZY'S HUT NEAR A LARGE CAST IRON COOKING CAULDRON, ...'.",
                "evidence_sites": ["fixed:$F7BF (T13 record 55)", "bank1:$8312 (item text record 26)", "bank1:$A293 (room 0x05 description)"],
                "evidence_source": "static ROM extraction",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "high",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "None; the gold placement (mine) is not present in this ROM's T13 table.",
            },
            {
                "indicator_id": "ED-05",
                "name": "Large bag of salt location",
                "expected_gold": "Left of broken bridge.",
                "expected_aladdin": "Beach, right of ocean.",
                "actual_rom_evidence": "T13 record 30 = item text 28 'A LARGE BAG / OF SALT' at room 0x12 (width 96 four-tile blocks = 3,072 px) world_x 2616, screen_y 111 (far right). Room 0x12 description pointer $A9A9 decodes to 'AT CARBER BAY GAZING OVER GOLDEN SANDS AND PALM TREES, ...'. The broken-bridge room is 0x18 ('ON THE GRASSLANDS NEAR A BROKEN BRIDGE OVER A DANGEROUS POND').",
                "evidence_sites": ["fixed:$F6C5 (T13 record 30)", "bank1:$8347 (item text record 28)", "bank1:$A9A9 (room 0x12 description)", "bank1:$AC43 (room 0x18 description)"],
                "evidence_source": "static ROM extraction",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "high",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "None; no salt record exists in room 0x18 in the target ROM.",
            },
            {
                "indicator_id": "ED-06",
                "name": "Inventory insertion / queue shift direction",
                "expected_gold": "Earlier ordering behavior (per source summary; details not specified).",
                "expected_aladdin": "Picked-up item is placed as far right as possible.",
                "actual_rom_evidence": "Inventory queue routine $8AA4-$8AE2 iterates slot index X from 3 down to 0; when slot X timer reaches $19 it copies slot X to slot X+1 ($0592+X -> $0593+X, $0596+X -> $0597+X) and clears slot X; X=3 is never shifted. Items therefore advance toward the highest (rightmost) slot. Phase 10 and Phase 12 natural captures observed the queue shifting right (e.g., Phase 10 ticks 1117/1141/1165 after record 60 pickup).",
                "evidence_sites": ["bank0:$8AA4-$8AE2", "docs/phase-10/PHASE10_HOLISTIC_REPORT.md", "docs/phase-12/PHASE12_HOLISTIC_REPORT.md"],
                "evidence_source": "static ROM disassembly + existing natural-input runtime captures",
                "evidence_status": "STATICALLY_CONFIRMED",
                "confidence": "medium",
                "supports_edition": "NES_ALADDIN_1993",
                "ambiguity": "Gold edition code is not available for direct comparison; behavior matches the Aladdin description ('as far right as possible').",
            },
            {
                "indicator_id": "ED-07",
                "name": "Movement speed",
                "expected_gold": "Slower.",
                "expected_aladdin": "Faster.",
                "actual_rom_evidence": "Target ROM has a 49-entry movement speed table (table.move_speed, bank0:$86F5-$8725) used by horizontal_move; natural captures exercise it. No gold-cartridge ROM is available in the workspace for a comparative measurement.",
                "evidence_sites": ["bank0:$86F5-$8725", "phase-8..12 runtime captures"],
                "evidence_source": "static table presence; comparative measurement impossible without a gold reference ROM",
                "evidence_status": "UNRESOLVED",
                "confidence": "none",
                "supports_edition": None,
                "ambiguity": "Not edition-discriminating with the available evidence; recorded as unresolved rather than inferred from the filename.",
            },
        ],
        "indicators_summary": {
            "supporting_aladdin_static": ["ED-01", "ED-02", "ED-03", "ED-04", "ED-05", "ED-06"],
            "unresolved_non_discriminating": ["ED-07"],
            "supporting_gold": [],
        },
        "gold_only_facts_separation": "All gold-cartridge claims (100 stars, four interacting mine elevator toggles, item locations at broken bridge / mine, slower movement) are carried with edition_scope ['NES_GOLD_1991'] and evidence_status GUIDE_REPORTED; none is used as a target-ROM fact.",
    }
    ed["edition_specific_item_texts_note"] = {
        "wrench_text_index": 17,
        "medicine_recipe_text_index": 26,
        "salt_text_index": 28,
        "ground_elevator_key_text_index": 25,
        "ground_elevator_key_note": "ROM item text record 25 'THE KEY FOR THE GROUND ELEVATOR' has no KGifford catalogue entry; T13 record 59 (room 0x0F, world_x 651, screen_y 140) is naturally picked up and used in Phase 12 Scenario B to activate the Room 0x0F vertical lift.",
    }

    (EVID / "rom_identity.json").write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "rom_item_text_table.json").write_text(json.dumps(item_text_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "rom_t13_item_records.json").write_text(json.dumps(t13_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "rom_room_descriptions.json").write_text(json.dumps(desc_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "rom_hidden_secret_table.json").write_text(json.dumps(secrets, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "rom_exit_graph.json").write_text(json.dumps(exit_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (EVID / "edition_verification.json").write_text(json.dumps(ed, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print("item texts:", len(item_texts))
    print("t13 records:", len(t13), "pointer resolution:", t13_doc["pointer_resolution"]["resolved"], "/", t13_doc["pointer_resolution"]["total"])
    print("room descriptions:", desc_doc["room_count"])
    print("hidden secrets:", secrets["entry_count"], "star counter init:", secrets["star_counter"]["init_value"])
    print("edition:", ed["target_edition"], ed["overall_confidence"])


if __name__ == "__main__":
    main()
