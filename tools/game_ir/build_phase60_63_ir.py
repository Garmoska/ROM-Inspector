"""Build additive Game IR v0.22.1 (Phase 60-63) from immutable v0.22.0.

Preserves v0.22.0 artifacts byte-for-byte; adds:
  * new phase60_63 state variables (item animation slot, dialogue modal state,
    ending completion state)
  * extensions.phase60_63: ROM-derived dialogue/credits text, item animation
    slot vectors, handler dialogue triggers and item names.
Also writes the release copy under release/game_ir_0_22_1/.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASE_IR = REPO / "release/game_ir/game_ir.json"
BASE_SHA = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
ROM = REPO / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
OUT_DIR = REPO / "output/semantic-model-v2/phase-60-63"
OUT_IR = OUT_DIR / "game_ir.json"
RELEASE_DIR = REPO / "release/game_ir_0_22_1"
RELEASE_IR = RELEASE_DIR / "game_ir.json"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --- ROM-decoded dialogue / cast / credits text (bank 11) ----------------
# Decoded with the bank-11 $DAF6 box-stream decoder (2-byte PPU destination
# header, ASCII text, FE=newline, FD/FC/FB=box graphics, FF=end).  The wide
# letter pairs Ww/Mm and the stylised d are normalised for display.
DIALOGUES = {
    "0": {
        "role": "cast_credits_roll",
        "rom_entry": "bank11:$A15E (dialog table $A13C index 0), credits box $AD7C via $AD20",
        "music_request": 1,
        "pages": [
            "  STARRING\n   DIZZY:\n  OUR HERO   ",
            "   DAISY:\nTHE DAMSEL \nIN DISTRESS ",
            "    DENZIL:\nTHE COOL DUDE!",
            "     DOZY:     \nTHE SLEEPY ONE!",
            "   DORA:\nDIZZY'S SIS.",
            "GRAND DIZZY:\nTHE WISE ONE",
            "   DYLAN:\nPEACE MAN!",
            " PROGRAMMED BY\nTHE OLIVER TWINS\n       AND\nPETER WILLIAMSON\n \n     GRAPHICS\n  LEIGH CHRISTIAN\n \n     MUSIC BY\n    MATT GRAY",
        ],
        "page_rom_boxes": ["$A34B", "$A3AD", "$A415", "$A461", "$A490", "$ADCE", "$A4F7", "$AD7C"],
        "source": "ROM bank 11 cast/credits routine invoked by fixed $EEC0/$EF01 (title attract loop).",
    },
    "1": {"role": "dialogue", "rom_entry": "bank11:$A50F box $A52F",
          "pages": ["   OH NO!\nDORA'S BEEN\nTURNED INTO\nA GREEN FROG\nBY THE EVIL\nWIZARD ZAKS\nCAN YOU HELP\nBREAK HIS\nEVIL MAGIC?"],
          "trigger": "frog (T13 record 36 / $24) pickup hook bank0:$8B49-$8B6D, once ($0591)"},
    "2": {"role": "dialogue", "rom_entry": "bank11:$A59D box $A5A7",
          "pages": ["THE PRINCE\nKISSES THE\nFROG AND\nINSTANTLY\nDORA RETURNS.\nHE IS SO\nPLEASED HE\nGIVES YOU\nHIS CROSSBOW"],
          "trigger": "item handler 11 (frog) bank0:$90F0"},
    "3": {"role": "dialogue", "rom_entry": "bank11:$A60C box $A61C",
          "pages": ["DENZIL WANTED\nTO BE COOL! SO\nZAKS GRANTED\nHIS WISH AND\nFROZE HIM IN\nICE WHILE HE\nSWAM. NOW\nHE NEEDS YOUR\nHELP!"],
          "trigger": "room 0x07 rope_use_9311 bank0:$933C when $0726==0"},
    "4": {"role": "dialogue", "rom_entry": "bank11:$A694 box $A69E",
          "pages": ["THE HOT FIRE\nTHAWS THE ICE\nAND DENZIL IS\nRELEASED FROM\nHIS COOL JAIL.\nHE IS VERY\nGRATEFUL AND\nHE GIVES YOU\nHIS FLIPPERS."],
          "trigger": "dry match (handler 21) completion bank0:$930B"},
    "5": {"role": "dialogue", "rom_entry": "bank11:$A71B box $A725",
          "pages": ["DENZIL IS NO\nHELP TO YOU\nNOW AS HE\nALWAYS WALKS\nSTRAIGHT INTO\nTROUBLE WITH\nNO REGARD FOR\nSAFETY."],
          "trigger": "room 0x07 rope_use_9311 bank0:$933C when $0726!=0"},
    "6": {"role": "dialogue", "rom_entry": "bank11:$A78C box $A79C",
          "pages": ["POOR OLD\nGRAND DIZZY!\nHE'S VERY ILL\nAND HAS RUN\nOUT OF\nMEDICINE.\nHE ASKS YOU\nTO MAKE HIM\nSOME MORE."],
          "trigger": "room 0x05 medicine_use_9a7d bank0:$9AA4 when $072E==0"},
    "7": {"role": "dialogue", "rom_entry": "bank11:$A807 box $A811",
          "pages": ["GRAND DIZZY'S\nEYES LIGHT UP\nAS HE DRINKS\nTHE MEDICINE.\nHE OFFERS YOU\nTHE TREASURED\nGOLDEN EGG HE\nFOUND IN THE\nDIAMOND MINE"],
          "trigger": "item handler 14 (medicine) bank0:$9160"},
    "8": {"role": "dialogue", "rom_entry": "bank11:$A90C box $A91C",
          "pages": ["SINCE DAISY'S\nDISAPPEARENCE\nDYLAN WANTS\nTO LOOK AFTER\nPOGIE, BUT HE\nIS UNABLE TO\nCATCH HIM.\nPERHAPS YOU\nCOULD HELP?"],
          "trigger": "room 0x01 pogie_trigger_aa2b bank0:$AA5D when $0745==0"},
    "9": {"role": "dialogue", "rom_entry": "bank11:$A994 box $A99E",
          "pages": ["DYLAN THINKS\nYOU ARE VERY\nCLEVER USING\nTHE CAGE TO\nCATCH POGIE.\nHE GIVES YOU\nA SMALL COW\nTO TAKE TO\nTHE MARKET."],
          "trigger": "item handler 22 (Pogie cage) bank0:$AABF"},
    "10": {"role": "dialogue", "rom_entry": "bank11:$AA13 box $AA1D",
          "pages": ["DYLAN IS BUSY\nLOOKING AFTER\nPOGIE.\nHE CAN'T COME\nWITH YOU AND\nDOES NOT HAVE\nANY USEFUL\nITEMS TO HELP\nIN YOUR QUEST."],
          "trigger": "room 0x01 pogie_trigger_aa2b bank0:$AA5D when $0745!=0"},
    "11": {"role": "dialogue", "rom_entry": "bank11:$AA96 box $AAA6",
          "pages": ["DOZY CAN'T\nTALK TO YOU\nRIGHT NOW.\nHE IS IN A\nVERY DEEP\nSLEEP. MAYBE\nYOU SHOULD\nTRY TO WAKE\nHIM UP."],
          "trigger": "room 0x06 cymbals_use_9c92 bank0:$9CB2 when $0731==0"},
    "12": {"role": "dialogue", "rom_entry": "bank11:$AB0F box $AB19",
          "pages": ["  'YAWN!!'  \nSAYS DOZY AS\nTHE CLASH OF\nTHE CYMBALS\nWAKE HIM.\n \nDOZY OFFERS\nYOU HIS OLD\nTHICK RUG."],
          "trigger": "item handler 24 (cymbals) bank0:$9C63"},
    "13": {"role": "dialogue", "rom_entry": "bank11:$AB81 box $AB97",
          "pages": ["DOZY HAS BEEN\nABOUT AS\nMUCH HELP AS\nHE POSSIBLY\nCAN. YOU ARE\nLUCKY JUST\nFINDING HIM\nSTILL AWAKE!"],
          "trigger": "room 0x06 cymbals_use_9c92 bank0:$9CB2 when $0731!=0"},
    "14": {"role": "dialogue", "rom_entry": "bank11:$A891 box $A89B",
          "pages": ["GRAND DIZZY\nCANNOT HELP\nYOU ANYMORE.\nHE ASKS YOU\nNOT TO WASTE\nANY TIME\nAND TO HURRY\nALONG AND\nRESCUE DAISY."],
          "trigger": "room 0x05 medicine_use_9a7d bank0:$9AA4 when $072E!=0"},
    "15": {"role": "dialogue", "rom_entry": "bank11:$ABFD box $AC0D",
          "pages": ["ZAKS' TOWER.\nDAISY IS HELD\nIN HERE, BUT\nYOU'LL NEED\nTO COLLECT ALL\nTHE STARS TO\nENTER THROUGH\nHIS MAGICAL\nSTARGATE DOOR."],
          "trigger": "room 0x22 popup_spin_aeee stargate barrier bank0:$AF0A when $0770!=0"},
    "16": {"role": "dialogue", "rom_entry": "bank11:$AC8A box $AC9A",
          "pages": [" WELL DONE!\n  YOU HAVE \nCOLLECTED ALL\nTHE STARS AND\nCAN NOW ENTER\nZAKS' TOWER,\nWHERE DAISY\nIS BEING HELD.\nGO! DIZZY! GO!"],
          "trigger": "world hidden-star scan bank13:$B393-$B39F when $0770==1 before collection"},
}

ENDING = {
    "schema": "dizzy-phase60-63-ending/1",
    "trigger": {
        "rom_evidence": [
            "fixed $E350-$E371 (special entry 0x7B): runs bank9 $8001 Showdown, restores world via $E142,",
            "then commits room 0x22 world_x 0x0416 screen_y 0xB0 ($E361-$E371). Stub ignores result register.",
            "ROM has no separate post-Showdown credits jump; the only credits/cast sequence is bank11 dialog 0",
            "($A15E cast pages + $AD20 credits), invoked from fixed $EEC0/$EF01 title attract loop with song 1 ($EEDE).",
            "The reconstruction triggers this ROM cast/credits sequence as the completion presentation when the",
            "Showdown finishes successfully after all 250 stars were collected (secret.popup_value == 0, the",
            "same literal condition that opens the room 0x22 stargate barrier).",
        ],
        "requirements": {
            "minigame_entry": "0x7B",
            "minigame_bank": 9,
            "success_result_not": 255,
            "secret_popup_value": 0,
            "secret_popup_initial": 250,
            "all_stars_required": True,
        },
        "state_before_ending": "engine room 0x22, world_x 0x0416, screen_y 0xB0, world state restored by $E142",
    },
    "presentation": {
        "dialog_id": 0,
        "pages": DIALOGUES["0"]["pages"],
        "music_request": 1,
        "music_source": "fixed $EEDE LDA #$01; JSR $EFF0 before the bank-11 cast/credits loop",
        "source_rom": "bank11:$A15E-$A4F4 cast roll ($A335/$A392/$A3EA/$A432/$A483/$A4A8/$A4EA), bank11:$AD20 credits box $AD7C",
        "controls": "auto-advance timer, A/B/Start advances page, after final credits page completion returns to title",
        "post_ending_state": "ending.completed=1; return to title screen; Continue remains available (autosaved at last safe room)",
    },
    "differences": [
        "ROM plays the cast/credits roll in the title attract loop, not after Showdown; the reconstruction reuses the identical ROM text/order as the post-Showdown ending and documents this integration choice.",
        "Cast portrait/logo graphics ($AE01/$AF14/$AD19 tile streams/$DF2C) are presented as text cards over the existing title/game backdrop rather than exact PPU tile art.",
        "ROM has no explicit ending-specific song request; song 1 is the song active in the ROM title/attract cast loop and is requested for the ending.",
    ],
}

ITEM_ANIMATION_SLOTS = {
    "2": {"vector": 0x8D3F, "bf_value": 0x20, "c0_from_display_slot": True, "record_pointer": True,
          "phase2_vector": 0x8DA9, "phase2_bf": 0x38, "phase2_slot_offset": 0x14,
          "phase2_counter_var": "item.anim.counter_03c2", "phase2_threshold": 3,
          "phase2_compact_record": 3,
          "evidence": ["bank0:$8CF2-$8D31", "bank0:$8D3F-$8D5B", "bank0:$8D5C-$8DA8", "bank0:$8DA9-$8DCF"]},
    "8": {"vector": 0x9B9B, "bf_value": 0x48, "c0_from_display_slot": True, "record_pointer": True,
          "c1_from_overlap": True,
          "mid_effect": {"bf_equal": 5, "inc_var": "script.handler_072F",
                         "tile_updates": [{"tile": 0xA1, "x": 0x1A, "y": 3}, {"tile": 0xA1, "x": 0x1B, "y": 3}]},
          "evidence": ["bank0:$9B31-$9B84", "bank0:$9B85-$9B9A", "bank0:$9B9B-$9BE7"]},
    "9": {"vector": 0xA7C8, "bf_value": 0xB9, "c0_from_display_slot": True, "record_pointer": True,
          "c1_var": "item.flag_00FC",
          "completion": {"set_vars": [{"var": "item.flag_00FC", "value": 255}]},
          "evidence": ["bank0:$A774-$A7C7", "bank0:$A7C8-$A82B", "bank0:$A82C-$A83C"]},
    "19": {"vector": 0x91F5, "bf_value": 0x3C, "c0_from_display_slot": True, "record_pointer": True,
           "compact_writeback": True,
           "evidence": ["bank0:$918F-$91F4", "bank0:$91F5-$921A", "bank0:$9BE8-$9C09"]},
    "21": {"vector": 0x9274, "bf_value": 0xFF, "c0_from_record_slot": 54, "c1_from_slot_y": True,
           "compact_record": 54, "no_slot_move": True,
           "completion": {
               "require_room": 7, "require_compact_record": 54,
               "require_y_min": 0x80, "require_x_hi": 0, "require_x_lo_min": 0x80,
               "set_vars": [{"var": "script.handler_0726", "value": 1}],
               "move_record_slot": {"record": 21, "y": 0x90, "compact_active_var": "t13.record_21_active"},
               "dialog": 4,
           },
           "evidence": ["bank0:$921E-$9273", "bank0:$9274-$92BB", "bank0:$92BE-$930E"]},
    "23": {"vector": 0xAC19, "bf_value": 0x1F, "c0_from_display_slot": True, "record_pointer": True,
           "c2_from_world_x_lt": 0x05AA,
           "completion": {"set_vars": [{"var": "script.handler_0746", "value": 1}]},
           "evidence": ["bank0:$ABC6-$AC18", "bank0:$AC19-$AC53", "bank0:$AC54-$AC68"]},
    "26": {"vector": 0xACCE, "bf_value": 0x24, "c0_from_display_slot": True, "record_pointer": True,
           "completion": {"flip_var": "script.handler_072C", "add_to_var": "script.handler_072B"},
           "evidence": ["bank0:$AC8F-$ACCD", "bank0:$ACCE-$AD04", "bank0:$AD05-$AD26"]},
    "27": {"vector": 0xAFA7, "bf_value": 0x1F, "c0_from_display_slot": True, "record_pointer": True,
           "c2_value": 1,
           "completion": {"set_vars": [{"var": "script.handler_0729", "value": 1}]},
           "evidence": ["bank0:$AF64-$AFA6", "bank0:$AFA7-$AFDA", "bank0:$AFDB-$AFEF"]},
    "28": {"vector": 0xADA7, "bf_value": 0x3F, "c0_from_display_slot": True, "record_pointer": True,
           "c2_from_world_x_lt": 0x05AA,
           "completion": None,
           "evidence": ["bank0:$AD4F-$ADA6", "bank0:$ADA7-$ADFF", "bank0:$AE00-$AE08"]},
    "30": {"vector": 0xB0A7, "bf_value": 0x23, "c0_from_display_slot": True, "record_pointer": True,
           "c2_value": 1,
           "completion": {"clear_slot": True, "set_vars": [{"var": "script.handler_0749", "value": 1}]},
           "evidence": ["bank0:$B064-$B0A6", "bank0:$B0A7-$B0DA", "bank0:$B0DB-$B0F1"]},
}

HANDLER_DIALOGS = {
    "11": 2, "14": 7, "22": 9, "24": 12,
}
HANDLER_COMPLETION_DIALOGS = {"21": 4}
HANDLER_COMPACT_SLOT_EFFECTS = {
    # slot_scan handlers that also update the compact record active/y byte
    "14": {"record_filter": [48], "compact_active_var": "t13.record_48_active", "y": 0x9F},
    "19": {"record_filter": [29], "compact_active_var": "t13.record_29_active", "y": 0x68},
    "22": {"record_filter": [46], "compact_active_var": "t13.record_46_active", "y": 0x9F},
    "24": {"record_filter": [39], "compact_active_var": "t13.record_39_active", "y": 0x7F},
}
HANDLER_20_SPECIAL = {
    "description": "Room 0x0D/0x0E small animal cage: catches Pogie at ambient position ($0581-$0583, overlap $F84C 10x25); sets $0585=1, +10 score, SFX 6; finds display slot with record 0x33/0x34 (51/52 cage containing Pogie), places it at player world_x / (screen_y-0x10), writes compact record x/y; source bank0:$93DD-$9449.",
    "records": [51, 52],
}


def decode_item_names(rom: bytes, ir: dict) -> dict:
    import json as _json
    rows = None
    for t in ir["resources"]["tables"]:
        if t["id"] == "table.t13_records":
            rows = _json.loads((REPO / "release/game_ir" / t["path"]).read_text(encoding="utf-8"))["values"]
    hm = _json.loads((REPO / "release/game_ir/assets/items/t13_handler_map.json").read_text(encoding="utf-8"))
    out = {}
    for rec in range(64):
        row = rows[rec * 10:(rec + 1) * 10]
        ptr = row[7] | (row[8] << 8)
        off = 16 + 0x4000 + (ptr - 0x8000) + 2  # two-byte icon/color prefix
        raw = bytearray()
        while off < len(rom) and len(raw) < 96:
            b = rom[off]
            if b == 0xFF:
                break
            if b == 0xFE:
                raw.append(10)
            elif b < 0x80:
                raw.append(b)
            off += 1
        txt = raw.decode("ascii")
        txt = txt.replace("Ww", "W").replace("Mm", "M").replace("mM", "M").replace("mMm", "M")
        txt = txt.replace("dIZZY", "DIZZY").replace("dAISY", "DAISY").replace("dENZIL", "DENZIL")
        txt = txt.replace("dOZY", "DOZY").replace("dORA", "DORA").replace("dYLAN", "DYLAN")
        out[str(rec)] = {
            "name": txt.replace("\n", " / "),
            "name_lines": txt.split("\n"),
            "name_pointer_cpu": f"${ptr:04X}",
            "handler_index": hm["record_handler_map"][rec],
        }
    return out


def main() -> int:
    if sha256_file(BASE_IR) != BASE_SHA:
        raise SystemExit("base release/game_ir/game_ir.json SHA mismatch; refusing to build")
    rom = ROM.read_bytes()
    if hashlib.sha256(rom).hexdigest() != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base = json.loads(BASE_IR.read_text(encoding="utf-8"))
    ir = copy.deepcopy(base)
    ir["ir_version"] = "0.22.1"

    new_vars = [
        {"id": "item.anim.c2", "type": "u8", "init": 0, "ram_address": "$00C2",
         "description": "Item animation slot state byte $C2 (direction/state; read by bank-0 animation vectors).",
         "evidence": ["bank0:$8CF2-$B0F1 item animation vectors", "ROM analysis Phase 60-63"],
         "runtime_verified": False},
        {"id": "item.anim.vector_lo", "type": "u8", "init": 0x7D, "ram_address": "$00C3",
         "description": "Item animation slot vector low byte $C3; new-game init $7D ($8C7D = JMP $EFB8 no-op).",
         "evidence": ["bank0:$8001-$801E", "fixed:$EFB5 JMP ($00C3)"],
         "runtime_verified": False},
        {"id": "item.anim.vector_hi", "type": "u8", "init": 0x8C, "ram_address": "$00C4",
         "description": "Item animation slot vector high byte $C4; new-game init $8C.",
         "evidence": ["bank0:$8001-$801E", "fixed:$EFB5 JMP ($00C3)"],
         "runtime_verified": False},
        {"id": "item.anim.counter_03c2", "type": "u8", "init": 0, "ram_address": "$03C2",
         "description": "Medicine ingredient mixing counter $03C2 incremented by handler 2 vector completion; 3 starts phase 2.",
         "evidence": ["bank0:$8D5C-$8D64"],
         "runtime_verified": False},
        {"id": "item.flag_0591", "type": "u8", "init": 0, "ram_address": "$0591",
         "description": "Frog pickup dialogue shown flag $0591 (bank0:$8B49-$8B50).",
         "evidence": ["bank0:$8B45-$8B6D"],
         "runtime_verified": False},
        {"id": "dialog.mode", "type": "u8", "init": 0,
         "description": "Modal dialogue state (0 none, 1 active) reconstructed from blocking $F01C bank-11 dialogue dispatch.",
         "evidence": ["fixed:$F01C-$F055", "bank11:$A127-$ACF5"],
         "runtime_verified": False},
        {"id": "dialog.id", "type": "u8", "init": 0,
         "description": "Active dialogue id 0..16 (bank-11 $A13C table index).",
         "evidence": ["bank11:$A13C dialog dispatch table"],
         "runtime_verified": False},
        {"id": "dialog.page", "type": "u8", "init": 0,
         "description": "Active dialogue page index.",
         "evidence": ["bank11 dialogue routines"],
         "runtime_verified": False},
        {"id": "dialog.pages", "type": "u8", "init": 0,
         "description": "Active dialogue page count.",
         "evidence": ["bank11 dialogue routines"],
         "runtime_verified": False},
        {"id": "dialog.input_prev", "type": "u8", "init": 0,
         "description": "Previous frame advance-button bitmask for modal dialogue edge detection.",
         "evidence": ["fixed:$D3A1 input wait helper"],
         "runtime_verified": False},
        {"id": "ending.ready", "type": "u8", "init": 0,
         "description": "Set when Showdown (bank 9, entry 0x7B) completes successfully with all 250 stars (secret.popup_value==0).",
         "evidence": ["fixed:$E350-$E371", "fixed:$EEC0/$EF01", "bank11:$A15E cast/credits"],
         "runtime_verified": False},
        {"id": "ending.completed", "type": "u8", "init": 0,
         "description": "Ending/credits presentation completed; persists in saves and gates post-ending title state.",
         "evidence": ["fixed:$EEC0/$EF01", "bank11:$AD20 credits"],
         "runtime_verified": False},
    ]
    existing_ids = {v["id"] for v in ir["state"]["variables"]}
    for nv in new_vars:
        if nv["id"] not in existing_ids:
            ir["state"]["variables"].append(nv)
    ir["extensions"]["phase60_63"] = {
        "schema": "rom-inspector-phase60-63-world-quests-dialogue-ending/1",
        "ir_version": "0.22.1",
        "base_ir_version": "0.22.0",
        "base_ir_sha256": BASE_SHA,
        "rom_sha256": ROM_SHA,
        "dialogues": DIALOGUES,
        "handler_dialogs": HANDLER_DIALOGS,
        "handler_completion_dialogs": HANDLER_COMPLETION_DIALOGS,
        "handler_compact_slot_effects": HANDLER_COMPACT_SLOT_EFFECTS,
        "handler_20_special": HANDLER_20_SPECIAL,
        "item_animation_slots": ITEM_ANIMATION_SLOTS,
        "item_names": decode_item_names(rom, ir),
        "ending": ENDING,
        "variable_roles": {
            "animation_slot": {
                "bf": "dialog.active ($00BF, shared ROM zero-page countdown)",
                "c0": "mine.cart_screen_y ($00C0, display slot offset)",
                "c1": "tmp.c0c1 ($00C1)",
                "c2": "item.anim.c2 ($00C2)",
                "vector_lo": "item.anim.vector_lo ($00C3)",
                "vector_hi": "item.anim.vector_hi ($00C4)",
                "c5": "tmp.c0c5 ($00C5)",
                "c6": "tmp.c0c6 ($00C6)",
                "noop_vector": 0x8C7D,
            },
            "dialogue": ["dialog.mode", "dialog.id", "dialog.page", "dialog.pages", "dialog.input_prev"],
            "ending": ["ending.ready", "ending.completed"],
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    assets_dst = OUT_DIR / "assets"
    if assets_dst.exists():
        shutil.rmtree(assets_dst)
    shutil.copytree(BASE_IR.parent / "assets", assets_dst)
    OUT_IR.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Release copy (current default game IR for the player application).
    if RELEASE_DIR.exists():
        shutil.rmtree(RELEASE_DIR)
    RELEASE_DIR.mkdir(parents=True)
    shutil.copytree(BASE_IR.parent / "assets", RELEASE_DIR / "assets")
    shutil.copyfile(OUT_IR, RELEASE_IR)
    print("built v0.22.1 IR:", OUT_IR, sha256_file(OUT_IR))
    print("release copy:", RELEASE_IR, sha256_file(RELEASE_IR))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
