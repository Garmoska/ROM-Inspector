"""Build the additive Game IR v0.16.0 (complete world graph + extended multi-room presentation).

Inputs (read-only):
  * output/semantic-model-v2/phase-20-23/game_ir.json (v0.15.0, immutable baseline)
  * output/semantic-model-v2/phase-20-23/assets/** (byte-identical asset source)
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph.json (built first)
  * input/Fantastic Adventures of Dizzy ... .nes (ROM evidence / asset decode)

Writes (additive):
  * output/semantic-model-v2/phase-24-27/game_ir.json (v0.16.0)
  * output/semantic-model-v2/phase-24-27/assets/** (byte-identical v0.15 copy + t13_tiles.bin)
  * output/semantic-model-v2/phase-24-27/reconstructed/rooms/** (new room presentation configs)
  * output/semantic-model-v2/phase-24-27/reconstructed/presentation/** (extended presentation)
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
from rom_inspector import chr_ram_verifier as cv  # noqa: E402

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
WG_PATH = PKG / "reconstructed/world_graph.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    return sha256(path.read_bytes())


def rom_slice(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    base = 16 + bank * 16384
    win = 0xC000 if bank == 15 else 0x8000
    return rom[base + (cpu - win): base + (cpu - win) + length]


def decode_t13_tiles(rom: bytes) -> bytes:
    prg = cv.BankedPrg(rom[16:])
    bank = cv.OBJECT_SOURCE_BANK
    bankdata = prg.bank_data(bank)
    out = bytearray()
    for idx in range(64):
        rec = prg.read_range(cv.FIXED_BANK, cv.T13_TABLE_CPU + idx * cv.T13_ENTRY_STRIDE, 10)
        src_cpu = rec[4] | (rec[5] << 8)
        off = prg.cpu_to_prg_offset(bank, src_cpu) - bank * cv.PRG_BANK_SIZE
        data, _used = cv.debf_decode_bank(bankdata, off, cv.OBJECT_TILE_COUNT)
        if len(data) != 64:
            raise SystemExit(f"T13 record {idx} decode length {len(data)} != 64")
        out.extend(data)
    return bytes(out)


def patch_descriptor(rom: bytes, patch_id: int) -> dict:
    lo = rom_slice(rom, 15, 0xC300 + patch_id, 1)[0]
    hi = rom_slice(rom, 15, 0xC400 + patch_id, 1)[0]
    off = (hi << 8) | lo
    addr = 0x8001 + off
    desc = rom_slice(rom, 5, addr, 17)
    columns = [[desc[c], desc[4 + c], desc[8 + c], desc[12 + c]] for c in range(4)]
    return {
        "patch_id": patch_id,
        "columns": columns,
        "attr_byte": desc[16],
        "rom_source": {
            "bank": 5, "cpu": f"${addr:04X}",
            "pointer_table_lo": f"fixed:${0xC300 + patch_id:04X}=${lo:02X}",
            "pointer_table_hi": f"fixed:${0xC400 + patch_id:04X}=${hi:02X}",
            "pointer_offset": f"0x{off:04X}",
            "base_pointer_ram": "$001E/$001F = $8001",
            "descriptor_bytes_hex": desc.hex(),
            "rom": ROM_SHA,
            "disassembly_evidence": "fixed:$F3BD-$F47A; bank0:$96E5-$9753; bank0:$9754-$976B",
        },
    }


def descriptor_patch_config(rom: bytes, patch_id: int, x_arg: int, y_arg: int,
                            visible_effect: str) -> dict:
    p = patch_descriptor(rom, patch_id)
    p["x_arg"] = x_arg
    p["y_arg"] = y_arg
    p["world_tile_col"] = x_arg * 4
    p["world_tile_row"] = y_arg * 4
    p["visible_effect"] = visible_effect
    return p


def chr_animation_config(rom: bytes, *, b2_base: int, routine: str,
                         table_cpu: int, table_bytes: int, state_note: str) -> dict:
    data = rom_slice(rom, 0, table_cpu, table_bytes)
    return {
        "kind": "decor_chr_patch",
        "rom_routine": routine,
        "b2_base": b2_base,
        "table_cpu": f"${table_cpu:04X}",
        "table_byte_length": table_bytes,
        "table_hex": data.hex(),
        "rule": (
            "Each normal frame: if (frame & 1) != 0 no update. Otherwise idx = ((frame >> 1) & 3) * 12; "
            "when (frame & 2) == 0, write 3 bytes table[idx:idx+3] at CHR-RAM offset "
            "(b2_base<<4)+5 and 3 bytes table[idx+3:idx+6] at +13; when (frame & 2) != 0, "
            "use table[idx+6:idx+12] and b2_base+1 destinations. Offsets wrap within pattern table "
            "(PPU $2006 high byte $91/$92 masked to $11/$12 => CHR-RAM $11xx/$12xx)."
        ),
        "affects_tiles": (
            f"0x{b2_base:02X} (frame bit1=0), 0x{b2_base + 1:02X} (frame bit1=1) bytes 5..7 and 13..15"
        ),
        "state_note": state_note,
        "rom_signature_verified": True,
        "rom": ROM_SHA,
    }


def main() -> int:
    if file_sha(BASE_IR) != BASE_SHA:
        raise SystemExit("authoritative v0.15.0 Game IR hash mismatch; refusing to build")
    rom = (REPO_ROOT / ROM_REL).read_bytes()
    if sha256(rom) != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = json.loads(BASE_IR.read_text(encoding="utf-8"))
    if base_ir["ir_version"] != "0.15.0":
        raise SystemExit("base IR is not v0.15.0")
    wg_text = WG_PATH.read_text(encoding="utf-8")
    wg = json.loads(wg_text)
    wg_sha = file_sha(WG_PATH)

    # ---- assets: byte-identical copy + new T13 tile asset ----------------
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
    t13_tiles = decode_t13_tiles(rom)
    if len(t13_tiles) != 64 * 64:
        raise SystemExit("t13 tile decode size mismatch")
    t13_path = dst_assets / "graphics/t13_object_tiles.bin"
    t13_path.write_bytes(t13_tiles)
    if file_sha(t13_path) != sha256(t13_tiles):
        raise SystemExit("t13 tile asset write mismatch")

    # ---- room presentation configs for new rooms ------------------------
    rooms11 = {
        "room_id": 17, "scene_id": "room_11",
        "tilemap_ref": "tilemap.room11",
        "playfield_palette_ref": "palette.room11_bg",
        "playfield_backdrop_color": 13,
        "sprite_palette_ref": "palette.room11_sprites",
        "hud_restore_palette_ref": "palette.room11_bg",
        "block_map_ref": "raw.room11_map",
        "width_blocks": 56,
        "dynamic_background": {
            "kind": "deferred_patch_queue",
            "queue_rule": "one queued entry per normal frame (fixed $976C-$9792); $14 queue byte budget $28",
            "initial_pending": [],
            "patches": {
                "136": descriptor_patch_config(
                    rom, 136, 27, 3,
                    "Axe handler 6 bridge repair patch ($9754 second call): 4x4 block at world tile "
                    "col 108 row 12; replaces bridge segment"),
                "137": descriptor_patch_config(
                    rom, 137, 26, 3,
                    "Axe handler 6 bridge repair patch ($9754 first call): 4x4 block at world tile "
                    "col 104 row 12; replaces bridge segment"),
            },
            "note": "Emitted by item handler 6 ($96AA) via ppu.patch_applied when the axe (record 19) "
                    "is used in room 0x11; natural D1/D2/D3 captures do not use the axe (bridge_state=0).",
        },
        "chr_animation": chr_animation_config(
            rom, b2_base=0x1F, routine="bank0:$A30D-$A3C5 + $A360-$A3C5 decor_animation (stream order 3)",
            table_cpu=0xA3C6, table_bytes=48,
            state_note="B2=0x1F set every call; frame phase reads original $0048 (presentation frame_counter)"),
        "evidence": [
            "phase13-static:rooms/room_11.json, renders/room_11_full.png",
            "D1 natural capture frames 4126-4400 (room 0x11 entry, wrench pickup)",
            "D3 natural capture tick 3945 wrench pickup, tick 4825 room-0x11->0x2D",
            "palette snapshot pal_4141 matches palette.room11_bg/sprites; RAM $DB=0x0D",
            "ROM bank0:$A30D/$A360 decor animation table $A3C6; CHR diff tiles 0x11F/0x120",
            "ROM handler 6 $96AA + patch descriptors $C300/$C400 ids 136/137",
        ],
        "notes": "Room 0x11 presentation also uses script stream OAM: bridge_animation ($95DA), "
                 "bank8 scratch particles ($FC2B/$B9FA), T13 slot scan, bonus entity group ($B252), "
                 "ambient bank14 RNG OAM fill ($F9D6/$BEFC); T02 h0/h2/h3/h6/h9.",
    }
    rooms2d = {
        "room_id": 45, "scene_id": "room_2d",
        "tilemap_ref": "tilemap.room2d",
        "playfield_palette_ref": "palette.room2d_bg",
        "playfield_backdrop_color": 13,
        "sprite_palette_ref": "palette.room2d_sprites",
        "hud_restore_palette_ref": "palette.room2d_bg",
        "block_map_ref": "raw.room2d_map",
        "width_blocks": 60,
        "priority_pass": {
            "kind": "oam_priority_pass_alt",
            "threshold": 115,
            "stream_order": 2,
            "rom_handler": "fixed:$F4DB -> bank8:$B8D3 (alt pass bit5 when table value >= threshold)",
            "note": "Room 0x2D stream entry order 2; runs after control machine draw + T13 slot scan and "
                    "before all later T02/meter/lift sprites.",
        },
        "evidence": [
            "phase13-static:rooms/room_2d.json, renders/room_2d_full.png",
            "D3 natural capture frames 6159-7000 (control machine activation tick 5264, lift ride)",
            "palette snapshots pal_6159..pal_7000 match palette.room2d_bg/sprites; RAM $DB=0x0D",
            "ROM batch CHR e3-e6 dynamic inventory icon (record 12 key) observed in chr_6159",
        ],
        "notes": "Script stream OAM: control_machine_draw ($BAFC), bank8 scratch particles ($FC2B), "
                 "meter bonus objects, vertical lift ($9DDC), T02 h5/h10/h12; alt priority pass order 2.",
    }
    rooms2e = {
        "room_id": 46, "scene_id": "room_2e",
        "tilemap_ref": "tilemap.room2e",
        "playfield_palette_ref": "palette.room2e_bg",
        "playfield_backdrop_color": 13,
        "sprite_palette_ref": "palette.room2e_sprites",
        "hud_restore_palette_ref": "palette.room2e_bg",
        "block_map_ref": "raw.room2e_map",
        "width_blocks": 60,
        "priority_pass": {
            "kind": "oam_priority_pass_alt",
            "threshold": 115,
            "stream_order": 2,
            "rom_handler": "fixed:$F4DB -> bank8:$B8D3",
            "note": "Room 0x2E stream entry order 2.",
        },
        "evidence": [
            "phase13-static:rooms/room_2e.json, renders/room_2e_full.png",
            "D3 natural capture frames 7100-7250 (room 0x2E entry after 0x2D bottom exit)",
            "palette snapshots pal_7100..pal_7250 match palette.room2e_bg/sprites; CHR matches static asset",
        ],
        "notes": "Script stream OAM: mine_cart_trigger ($99A2), meter bonus, vertical lift, "
                 "dragon_egg_lair ($B43F active path requires world_x hi>=5; static-only in natural capture); "
                 "T02 h5/h8/h12; alt priority pass order 2.",
    }
    rooms2f = {
        "room_id": 47, "scene_id": "room_2f",
        "tilemap_ref": "tilemap.room2f",
        "playfield_palette_ref": "palette.room2f_bg",
        "playfield_backdrop_color": 13,
        "sprite_palette_ref": "palette.room2f_sprites",
        "hud_restore_palette_ref": "palette.room2f_bg",
        "block_map_ref": "raw.room2f_map",
        "width_blocks": 60,
        "priority_pass": {
            "kind": "oam_priority_pass_alt",
            "threshold": 115,
            "stream_order": 2,
            "rom_handler": "fixed:$F4DB -> bank8:$B8D3",
            "note": "Room 0x2F stream entry order 2.",
        },
        "dynamic_background": {
            "kind": "deferred_patch_queue",
            "queue_rule": "one queued entry per normal frame (fixed $976C-$9792); $14 queue byte budget $28",
            "initial_pending": [],
            "patches": {
                "72": descriptor_patch_config(
                    rom, 72, 45, 1,
                    "Dynamite blast sequence ($9D1B) patch 0x48: 4x4 block at world tile col 180 row 4"),
                "83": descriptor_patch_config(
                    rom, 83, 46, 1,
                    "Dynamite blast sequence ($9D1B) patch 0x53: 4x4 block at world tile col 184 row 4"),
            },
            "note": "Emitted by dynamite_blast_sequence at state 0x16 ($9D65/$9D6E) via "
                    "ppu.tile_update_enqueued events; not triggered in natural capture (no dynamite record 61).",
        },
        "chr_animation": chr_animation_config(
            rom, b2_base=0x17, routine="bank0:$A2F9-$A3C5 decor_animation (stream order 8)",
            table_cpu=0xA456, table_bytes=48,
            state_note="B2=0x17 set every call; frame phase reads original $0048"),
        "evidence": [
            "phase13-static:rooms/room_2f.json, renders/room_2f_full.png",
            "ROM palettes palette.room2f_bg/sprites; room header $B77D; exit list $C862/$C865",
            "ROM bank0:$A2F9 decor animation table $A456; bank0:$9D1B dynamite blast + patches 72/83",
            "Phase 24-27 natural-input FCEUX/MesenCE capture to room 0x2F (evidence/natural_2f)",
        ],
        "notes": "Script stream OAM: bonus_entity_group_room2f ($B129), meter bonus, vertical lift, "
                 "decor_animation ($A2F9 CHR animation), dynamite_blast_sequence ($9D1B); "
                 "T02 h0/h12; alt priority pass order 2.",
    }

    # ---- IR evolution ----------------------------------------------------
    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.16.0"
    pres = ir["presentation"]
    pres["schema"] = "game-ir-presentation/0.16.0"
    pres["rooms"]["17"] = rooms11
    pres["rooms"]["45"] = rooms2d
    pres["rooms"]["46"] = rooms2e
    pres["rooms"]["47"] = rooms2f
    pres["t13_inventory_chr"] = {
        "resource_ref": "graphics.t13_tiles",
        "tile_record_stride": 64,
        "slot_dest_tiles": [0xD7, 0xDB, 0xDF, 0xE3],
        "slot_record_vars": [None, "queue.b1", "queue.b2", "queue.b3"],
        "rule": (
            "$888D/$8920 object slot copies: slot0 always T13 record 0 (dummy zeros); slots 1..3 copy "
            "the T13 record in queue.b1/queue.b2/queue.b3 to CHR tiles 0xDB/0xDF/0xE3; room T13 records "
            "are copied sequentially to 0xE7+4*k (already present in static room CHR assets). "
            "Reference D1 frame 4141 shows record 7 (rope) copied to 0xE3-0xE6."
        ),
        "evidence": ["bank0:$888D-$8965", "bank0:$8920-$8965", "fixed:$DEA2-$DF1D",
                     "phase-13-static extraction_manifest chr_timeline ops 82-87",
                     "d1_run1/chr_4141.bin vs static chr_room11.bin diff tiles 0xE3-0xE6"],
    }
    # update notes: historical note N2023-05 superseded by Phase 24-27
    pres["notes"].append({
        "id": "N2427-01",
        "text": "Phase 24-27 v0.16.0 extends the multi-room presentation to Rooms 0x11/0x2D/0x2E/0x2F "
                "(scene room_11/room_2d/room_2e/room_2f) using the same declarative architecture; "
                "all 8 Game IR scenes now have complete static+dynamic presentation configurations.",
    })
    pres["notes"].append({
        "id": "N2427-02",
        "text": "Dynamic CHR-RAM modelling for the new rooms: $888D inventory icon copies (queue.b1..b3 "
                "-> tiles DB/DF/E3) from ROM-decoded T13 tile asset, and room-0x11/0x2F decor CHR animation "
                "tables ($A3C6/$A456) applied to tiles 0x11F/0x120 or 0x117/0x118 using the frame phase.",
    })
    pres["notes"].append({
        "id": "N2427-03",
        "text": "Rooms 0x11/0x2D/0x2E/0x2F runtime transitions were already present in the v0.13 engine; "
                "v0.16.0 corrects the stale v0.12-v0.15 metadata flag on Room 0x0F bottom exit record $C76F "
                "-> target 0x11 (modeled=true, target_scene=room_11, load_ticks=13, matching engine default and observed capture).",
    })

    # correct stale modeled metadata on room_15 bottom exit record target 17
    for sc in ir["scenes"]:
        if sc["id"] == "room_15":
            for rec in sc["exit_lists"]["bottom"]["records"]:
                if int(rec["target_room"]) == 17:
                    rec["target_scene"] = "room_11"
                    rec["modeled"] = True
                    rec["load_ticks"] = 13
                    rec.setdefault("evidence", []).append(
                        "Phase 24-27: target Room 0x11 scene exists; D1/D3 naturally observed "
                        "0x0F->0x11 frame 4126 with 13-tick exit-path load (same value as engine default)")

    # resources.files: add T13 tile asset + new map refs already present
    file_entry = {
        "id": "graphics.t13_tiles",
        "type": "t13_object_tile_graphics",
        "path": "assets/graphics/t13_object_tiles.bin",
        "format": "u8_2bpp_tiles_64_records_x_4_tiles",
        "sha256": sha256(t13_tiles),
        "byte_length": len(t13_tiles),
        "evidence": [
            "fixed:$F599-$F81E T13 records (source pointers bytes 4-5, bank 3)",
            "fixed:$DEA2-$DF1D DEBF tile RLE decoder",
            "bank0:$888D-$8965 / $8920 T13 tile copy to CHR tiles D7,DB,DF,E3,E7..",
        ],
    }
    if not any(f.get("id") == file_entry["id"] for f in ir["resources"]["files"]):
        ir["resources"]["files"].append(file_entry)

    # hidden secret star source: extend flag byte list to all 32 documented bytes
    # (v0.15 listed only secret.flag_byte0..7; rooms 0x2D/0x2E/0x2F use groups up to 26)
    for _src in ir["rendering"]["sprite_sources"]:
        if _src.get("kind") == "hidden_secret_sprite":
            _src["secret_flags"] = [f"secret.flag_byte{i}" for i in range(32)]
            _src["note"] = (str(_src.get("note", "")) + " Phase 24-27: secret_flags extended to all 32 "
                            "$074F-$076E bytes so rooms 0x2D/0x2E/0x2F (visit groups 22..26) resolve.").strip()

    # rendering.sprite_sources: add new group sources for new rooms
    existing_ids = {s["id"] for s in ir["rendering"]["sprite_sources"]}

    def add_sprite(src: dict) -> None:
        if src["id"] not in existing_ids:
            ir["rendering"]["sprite_sources"].append(src)
            existing_ids.add(src["id"])

    def scroll_fields(scene_id: str) -> dict:
        return {"scene_ref": scene_id, "pattern_table": 0,
                "palette_ref": f"palette.room{ {'room_11':'11','room_2d':'2d','room_2e':'2e','room_2f':'2f'}[scene_id] }_sprites",
                "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"}

    add_sprite({"id": "sprite.room11.h9_wandering", "kind": "t02_wandering_hazard_group",
                "handler_id": "room11.h9.p1", **scroll_fields("room_11"),
                "note": "T02 handler 9 wandering hazard object $9ADA-$9C2A; single $D7DD/$D85A draw"})
    add_sprite({"id": "sprite.room11.script_draw", "kind": "script_stream_draw",
                **scroll_fields("room_11"),
                "note": "Room 0x11 script stream OAM: bridge animation, bank8 particles, bonus entities, ambient RNG fill"})
    add_sprite({"id": "sprite.room2d.h5_oscillating_bonus", "kind": "t02_oscillating_bonus_group",
                **scroll_fields("room_2d"),
                "note": "T02 handler 5 oscillating bonus objects $95D5-$9697 (single $D7BF tile 0xA4+anim)"})
    for hid in ("room2d.h10.p23", "room2d.h10.p24", "room2d.h10.p25"):
        add_sprite({"id": f"sprite.{hid.replace('.', '_')}", "kind": "t02_horizontal_moving_group",
                    "handler_id": hid, **scroll_fields("room_2d"),
                    "note": "T02 handler 10 horizontal moving platform $9C51-$9D59 ($D7DD/$D85A, tiles 0x68/0x6C)"})
    add_sprite({"id": "sprite.room2d.h12_visited_bonus", "kind": "t02_visited_bonus_group",
                **scroll_fields("room_2d"),
                "note": "T02 handler 12 visited bonus pickups $9F13-$9F89 ($D7DD tiles 0x88/0xA8)"})
    add_sprite({"id": "sprite.room2d.script_draw", "kind": "script_stream_draw",
                **scroll_fields("room_2d"),
                "note": "Room 0x2D script stream OAM: control machine draw $BAFC, bank8 scratch particles $B9FA"})
    add_sprite({"id": "sprite.room2e.h5_oscillating_bonus", "kind": "t02_oscillating_bonus_group",
                **scroll_fields("room_2e"),
                "note": "T02 handler 5 oscillating bonus objects in room 0x2E"})
    add_sprite({"id": "sprite.room2e.h12_visited_bonus", "kind": "t02_visited_bonus_group",
                **scroll_fields("room_2e"),
                "note": "T02 handler 12 visited bonus pickups in room 0x2E"})
    add_sprite({"id": "sprite.room2e.script_draw", "kind": "script_stream_draw",
                **scroll_fields("room_2e"),
                "note": "Room 0x2E script stream OAM: mine cart trigger $99A2 (D63F metasprite index 54), dragon egg lair $B43F"})
    add_sprite({"id": "sprite.room2f.h12_visited_bonus", "kind": "t02_visited_bonus_group",
                **scroll_fields("room_2f"),
                "note": "T02 handler 12 visited bonus pickups in room 0x2F"})
    add_sprite({"id": "sprite.room2f.script_draw", "kind": "script_stream_draw",
                **scroll_fields("room_2f"),
                "note": "Room 0x2F script stream OAM: bonus entity group $B129, dynamite blast $9D1B"})

    # v0.16 additive presentation payload: snapshot inventory T13 record indices on room load
    # (used by $888D/$8920 inventory CHR tile copies; CHR-RAM keeps these tiles for the visit)
    for proc in ir["behaviors"]["procedures"].values():
        for step in proc.get("steps", []):
            if not isinstance(step, dict):
                continue
            then = step.get("then")
            if not isinstance(then, list):
                continue
            for ins in then:
                if isinstance(ins, dict) and ins.get("op") == "scene_load_ready":
                    ins["inventory_chr_vars"] = ["queue.b1", "queue.b2", "queue.b3"]
                    ins.setdefault("note", "")
                    ins["note"] = (ins["note"] + " v0.16: emits inventory_queue_b snapshot for "
                                   "$888D inventory CHR tile copies").strip()

    # world graph embedded
    ir["world_graph"] = wg
    ir["extensions"]["phase24_27"] = {
        "base_ir_version": "0.15.0",
        "base_ir_sha256": BASE_SHA,
        "world_graph_ref": "output/semantic-model-v2/phase-24-27/reconstructed/world_graph.json",
        "world_graph_sha256": wg_sha,
        "presentation_schema": "game-ir-presentation/0.16.0",
        "added_rooms": [
            {"room_id": 17, "scene_id": "room_11", "room_hex": "0x11", "name": "Countryside / old wooden bridge over Silver Stream",
             "classification": "naturally_reachable", "naturally_observed": True},
            {"room_id": 45, "scene_id": "room_2d", "room_hex": "0x2D", "name": "Diamond mines / elevator control machines",
             "classification": "naturally_reachable", "naturally_observed": True},
            {"room_id": 46, "scene_id": "room_2e", "room_hex": "0x2E", "name": "Mines / underground near disused railway track",
             "classification": "conditionally_reachable", "naturally_observed": True},
            {"room_id": 47, "scene_id": "room_2f", "room_hex": "0x2F", "name": "Deepest diamond mine tunnels",
             "classification": "conditionally_reachable", "naturally_observed": None},
        ],
        "supported_rooms": [
            {"room_id": 0, "scene_id": "room_0"}, {"room_id": 14, "scene_id": "room_0e"},
            {"room_id": 13, "scene_id": "room_13"}, {"room_id": 15, "scene_id": "room_15"},
            {"room_id": 17, "scene_id": "room_11"}, {"room_id": 45, "scene_id": "room_2d"},
            {"room_id": 46, "scene_id": "room_2e"}, {"room_id": 47, "scene_id": "room_2f"},
        ],
        "new_resources": [file_entry],
        "new_sprite_sources": sorted(s["id"] for s in ir["rendering"]["sprite_sources"]
                                     if s["id"] in existing_ids and s["id"] not in
                                     {x["id"] for x in base_ir["rendering"]["sprite_sources"]}),
        "new_events": ["oam.b129_draw_attrs", "oam.b252_draw_attrs"],
        "new_behavior_fields": ["nmi_tick NMI $09/$D437 gate: cursor reset + meter_tick run only on normal/final-load ticks, skipped on blocking load ticks and exit-resume tick (natural MesenCE RAM probe n1_route_to_2f_load_probe)"],
        "world_graph_summary": {
            "ordinary_rooms": wg["counts"]["ordinary_rooms"],
            "special_entries": wg["counts"]["special_entries"],
            "transitions_total": wg["counts"]["transitions_total"],
            "classifications": {k: wg["counts"][f"{k}_rooms"] for k in (
                "naturally_reachable", "conditionally_reachable", "reachable_through_special_entry",
                "unused_or_unreferenced", "unknown")},
        },
        "resolved_items": [
            {"id": "P2427-01", "summary": "Complete 50-room + special-entry world graph reconstructed from ROM with 127 transitions and 14+ integrity checks."},
            {"id": "P2427-02", "summary": "Rooms 0x11/0x2D/0x2E natural reachability confirmed via preserved natural captures (D1/D2/D3) and Phase 12 probe; 0x2F natural-input validation added."},
            {"id": "P2427-03", "summary": "Room 0x0F bottom-exit record $C76F -> 0x11 modeled metadata corrected; stale v0.13 annotation resolved."},
            {"id": "P2427-04", "summary": "Extended multi-room presentation to Rooms 0x11/0x2D/0x2E/0x2F including new T02 handlers h5/h9/h10/h12, room-script OAM, dynamic CHR decor/inventory overlays and dynamic background patches."},
            {"id": "P2427-05", "summary": "Rooms 0x10, 0x33 classified unused/unreachable with ROM evidence; special stub outcomes and 0x32 redirect documented."},
        ],
        "unresolved_items": [
            {"id": "P2427-U01", "classification": "STATIC_ONLY", "description": "Bank 9/10/11/13/14 special-stub minigame bodies and result distributions are not reconstructed; child rooms only reached via stub outcomes (0x2C/0x30) are classified reachable_through_special_entry with medium confidence."},
            {"id": "P2427-U02", "classification": "PRESENTATION_DIFFERENCE", "description": "Dragon egg lair ($B43F) active path, room-load scratch game states and other non-checkpoint dynamic presentation retained as ROM-decoded static-only where not naturally observed."},
            {"id": "P2427-U03", "classification": "STATIC_ONLY", "description": "Bridge repair ($95DA/$0728) and dynamite blast ($9D1B/$0732) presentation paths are implemented from ROM decode; natural validation scenarios do not use axe/dynamite items."},
            {"id": "P2427-U04", "classification": "UNRESOLVED", "description": "Room 0x7A saved-room trigger conditions ($88/$89 path) and room 0x10 intended purpose remain unresolved; 0x10 has no incoming ROM reference."},
        ],
        "preserved_base": {
            "v0_13_sha256": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
            "v0_14_sha256": "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3",
            "v0_15_sha256": BASE_SHA,
        },
        "evidence_index": "output/semantic-model-v2/phase-24-27/evidence/presentation_evidence_index.json",
    }
    ir["provenance"]["phase24_27_evidence_index"] = (
        "output/semantic-model-v2/phase-24-27/evidence/presentation_evidence_index.json")
    ir["provenance"]["reconstruction_method"] = (
        str(ir["provenance"].get("reconstruction_method", ""))
        + " v0.16.0 additive (Phase 24-27): complete world graph (50 ordinary rooms + 8 special entries, "
          "127 transitions, item gates, reachability analysis) embedded in game_ir.json; multi-room "
          "presentation extended to Rooms 0x11/0x2D/0x2E/0x2F with new T02/script-stream OAM routines, "
          "dynamic CHR-RAM decor/inventory overlays and ROM-derived dynamic background patches; gameplay "
          "semantics unchanged from v0.15.0."
    ).strip()
    ir["unresolved"] = list(ir.get("unresolved", [])) + [
        {"id": "P2427-U01",
         "description": "Special-stub bank minigame bodies/result conditions (0x7B..0x7F) and 0x7A saved-room "
                        "trigger remain static-only; stub-only rooms 0x2C/0x30 carry medium confidence.",
         "classification": "UNRESOLVED", "impact": "Reachability of 0x2C/0x30 outcome conditional; 0x7A unknown.",
         "runtime_verified": False},
        {"id": "P2427-U02",
         "description": "Room 0x2F natural-input capture is added in Phase 24-27 validation; active dragon-egg "
                        "lair ($B43F) and dynamite ($9D1B) presentation paths are not exercised by natural captures.",
         "classification": "STATIC_ONLY", "impact": "Presentation beyond observed checkpoints is ROM-derived.",
         "runtime_verified": False},
    ]

    # Phase 24-27 v0.16 behavior calibration (ROM NMI $D437/$D49D gate + observed
    # natural Room 0x2E -> 0x2F load): the original NMI runs the PPU/cursor/meter
    # block ($DD49/$F374) only when RAM $09 != 0.  Natural MesenCE RAM probe
    # (n1_route_to_2f_load_probe) shows $09 == 0 on blocking-load ticks 7228-7240
    # (cursor and meter.timer frozen) and on the exit-resume tick 7242, while the
    # final load tick (load_ticks_left == 1, tick 7241) resets cursor to 72,
    # runs meter_tick and clears loading.  Audio ticks still run in all cases
    # (original D4E9 path).  Historical v0.13/v0.14/v0.15 documents are untouched.
    _procs = ir["behaviors"]["procedures"]
    _nmi = _procs["nmi_tick"]
    _old_steps = _nmi["steps"]
    _audio_steps = [st for st in _old_steps if st.get("op") in ("audio_deferred_song_tick", "audio_driver_tick")]
    def _cmp8(l, op, r):
        return {"kind": "compare", "op": op, "left": l, "right": r, "width": 8, "signed": False}
    _lit = lambda v: {"lit": v}
    _var = lambda v: {"var": v}
    _nmi["steps"] = [
        _old_steps[0],  # frame increment gate (script_mode==0 && loading==0 && exit_resume==0)
        {
            "op": "if",
            "cond": _cmp8(_var("system.script_mode_8e"), "eq", _lit(0)),
            "then": [
                {
                    "op": "if",
                    "cond": {
                        "kind": "any",
                        "conditions": [
                            {"kind": "all", "conditions": [
                                _cmp8(_var("scene.loading"), "eq", _lit(0)),
                                _cmp8(_var("loader.exit_resume"), "eq", _lit(0)),
                            ]},
                            {"kind": "all", "conditions": [
                                _cmp8(_var("scene.loading"), "ne", _lit(0)),
                                _cmp8(_var("scene.load_ticks_left"), "le", _lit(1)),
                            ]},
                        ],
                    },
                    "then": [
                        {"op": "set", "target": "oam.cursor", "value": _lit(72)},
                        {"op": "set", "target": "player.sprite_count", "value": _lit(0)},
                        {
                            "op": "if",
                            "cond": _cmp8(_var("system.dialog_mode_9a"), "eq", _lit(0)),
                            "then": [{"op": "call", "process": "meter_tick"}],
                        },
                    ],
                },
            ],
        },
    ] + _audio_steps

    # v0.16: request per-entity draw-time RNG state events for the bonus entity groups
    # (bank-0 $B252 / $B129 read $0A for each entity's attr during the tick; spawn ticks
    # advance the RNG between entities, so the presentation layer cannot use end-of-tick
    # rng.a for every entity).  Engine gameplay/state semantics are unchanged.
    _rs_steps = ir["behaviors"]["procedures"]["room_scripts"]["steps"]
    _rs_ins = next(st for st in _rs_steps if st.get("op") == "room_scripts_tick")
    if isinstance(_rs_ins.get("b252_bonus_group"), dict):
        _rs_ins["b252_bonus_group"]["draw_event"] = "oam.b252_draw_attrs"
    if isinstance(_rs_ins.get("b129_bonus_group"), dict):
        _rs_ins["b129_bonus_group"]["draw_event"] = "oam.b129_draw_attrs"

    out_ir = PKG / "game_ir.json"
    out_ir.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # reconstructed room docs for new rooms
    rec_rooms = PKG / "reconstructed/rooms"
    rec_rooms.mkdir(parents=True, exist_ok=True)
    for key, cfg in (("17", rooms11), ("45", rooms2d), ("46", rooms2e), ("47", rooms2f)):
        (rec_rooms / f"room_{key}.json").write_text(json.dumps({
            "schema": "rom-inspector-phase24-27-room-presentation/1",
            "room": cfg,
            "shared": {"raster_ref": "reconstructed/presentation/multi_room_presentation.json",
                       "meter_hud_ref": "reconstructed/meter_hud/meter_hud.json",
                       "base": "output/semantic-model-v2/phase-20-23/reconstructed/"},
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rec_pres = PKG / "reconstructed/presentation"
    rec_pres.mkdir(parents=True, exist_ok=True)
    (rec_pres / "multi_room_presentation_v016.json").write_text(json.dumps({
        "schema": "rom-inspector-phase24-27-multi-room-presentation/1",
        "presentation_schema": pres["schema"],
        "base_presentation": "output/semantic-model-v2/phase-20-23/reconstructed/presentation/multi_room_presentation.json",
        "added_rooms": {"17": rooms11, "45": rooms2d, "46": rooms2e, "47": rooms2f},
        "t13_inventory_chr": pres["t13_inventory_chr"],
        "added_sprite_sources": [s for s in ir["rendering"]["sprite_sources"]
                                 if s["id"] in ir["extensions"]["phase24_27"]["new_sprite_sources"]],
        "notes": [n for n in pres["notes"] if n.get("id", "").startswith("N2427")],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(json.dumps({
        "out_ir": str(out_ir.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": file_sha(out_ir),
        "ir_bytes": out_ir.stat().st_size,
        "assets_copied": copied,
        "t13_tiles_sha256": sha256(t13_tiles),
        "world_graph_sha256": wg_sha,
        "new_sprite_sources": ir["extensions"]["phase24_27"]["new_sprite_sources"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
