"""Build the additive Game IR v0.17.0 (full 50-room scenes + presentation).

Inputs (read-only):
  * output/semantic-model-v2/phase-24-27/game_ir.json (v0.16.0, immutable baseline)
  * output/semantic-model-v2/phase-24-27/assets/** (byte-identical asset source)
  * input ROM (ROM evidence / asset decode)
  * output/semantic-model-v2/phase-28-31/audit/*.json (audit outputs)

Writes (additive under output/semantic-model-v2/phase-28-31/):
  * game_ir.json (v0.17.0)
  * assets/** (v0.16 copy + new 42-room assets + full T02 tables)
  * reconstructed/rooms/room_*.json (50 presentation configs)
  * reconstructed/presentation/multi_room_presentation_v017.json
"""
from __future__ import annotations

import copy
import shutil
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import phase28_31_common as C  # noqa: E402

PKG = C.PKG


def jwrite(path: Path, obj: Any, *, sort_keys: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(__import__("json").dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def patch_descriptor(rom: bytes, patch_id: int) -> dict[str, Any]:
    lo = C.rom_slice(rom, 15, 0xC300 + patch_id, 1)[0]
    hi = C.rom_slice(rom, 15, 0xC400 + patch_id, 1)[0]
    off = (hi << 8) | lo
    addr = 0x8001 + off
    desc = C.rom_slice(rom, 5, addr, 17)
    columns = [[desc[c], desc[4 + c], desc[8 + c], desc[12 + c]] for c in range(4)]
    return {
        "patch_id": patch_id, "columns": columns, "attr_byte": desc[16],
        "rom_source": {
            "bank": 5, "cpu": f"${addr:04X}",
            "pointer_table_lo": f"fixed:${0xC300 + patch_id:04X}=${lo:02X}",
            "pointer_table_hi": f"fixed:${0xC400 + patch_id:04X}=${hi:02X}",
            "pointer_offset": f"0x{off:04X}",
            "base_pointer_ram": "$001E/$001F = $8001", "descriptor_bytes_hex": desc.hex(),
            "rom": C.ROM_SHA, "disassembly_evidence": "fixed:$F3BD-$F47A; bank0:$96E5-$9753; bank0:$9754-$976B",
        },
    }


def descriptor_patch_config(rom: bytes, patch_id: int, x_arg: int, y_arg: int, effect: str) -> dict[str, Any]:
    p = patch_descriptor(rom, patch_id)
    p["x_arg"] = x_arg
    p["y_arg"] = y_arg
    p["world_tile_col"] = x_arg * 4
    p["world_tile_row"] = y_arg * 4
    p["visible_effect"] = effect
    return p


def chr_animation_config(rom: bytes, *, b2_base: int, routine: str, table_cpu: int,
                         state_note: str) -> dict[str, Any]:
    data = C.rom_slice(rom, 0, table_cpu, 48)
    return {
        "kind": "decor_chr_patch", "rom_routine": routine, "b2_base": b2_base,
        "table_cpu": f"${table_cpu:04X}", "table_byte_length": 48, "table_hex": data.hex(),
        "rule": ("Each normal frame: if (frame & 1) != 0 no update. Otherwise idx = ((frame >> 1) & 3) * 12; "
                 "when (frame & 2) == 0, write 3 bytes table[idx:idx+3] at CHR-RAM offset "
                 "(b2_base<<4)+5 and 3 bytes table[idx+3:idx+6] at +13; when (frame & 2) != 0, "
                 "use table[idx+6:idx+12] and b2_base+1 destinations. Offsets wrap within pattern table "
                 "(PPU $2006 high byte $91/$92 masked to $11/$12 => CHR-RAM $11xx/$12xx)."),
        "affects_tiles": f"0x{b2_base:02X} (frame bit1=0), 0x{b2_base + 1:02X} (frame bit1=1) bytes 5..7 and 13..15",
        "state_note": state_note, "rom_signature_verified": True, "rom": C.ROM_SHA,
    }


def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("authoritative v0.16.0 Game IR hash mismatch; refusing to build")
    ctx = C.load_context()
    rom = ctx["rom"]
    base_ir = C.load_json(C.BASE_IR)
    pres_in = base_ir["presentation"]
    inv = ctx["inventory"]
    wg = ctx["world_graph"]

    # ---- assets: byte-identical copy + new room assets ------------------
    dst_assets = PKG / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(C.BASE_DIR / "assets", dst_assets)
    copied = 0
    for src in (C.BASE_DIR / "assets").rglob("*"):
        if src.is_file():
            rel = src.relative_to(C.BASE_DIR / "assets")
            if C.sha256_file(src) != C.sha256_file(dst_assets / rel):
                raise SystemExit(f"asset copy mismatch: {rel}")
            copied += 1

    # extract audits once
    audits = {rid: C.extract_room_audit(ctx, rid) for rid in range(50)}

    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.17.0"
    pres = ir["presentation"]
    pres["schema"] = "game-ir-presentation/0.17.0"

    # ---- new state variables -------------------------------------------
    vars_ = ir["state"]["variables"]
    existing_ids = {v["id"] for v in vars_}
    existing_ram = {v["ram_address"] for v in vars_ if v.get("ram_address")}

    def add_var(vid: str, typ: str, init: int, desc: str, ev: list[str], ram: str | None = None) -> None:
        if vid in existing_ids:
            return
        vd = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": ev}
        if ram:
            if ram in existing_ram:
                raise SystemExit(f"duplicate RAM mapping {ram} for {vid}")
            vd["ram_address"] = ram
            existing_ram.add(ram)
        vars_.append(vd)
        existing_ids.add(vid)

    for idx in list(range(1, 5)) + list(range(10, 32)):
        ram = f"${0x0774 + idx:04X}"
        add_var(f"script.flag_word{idx}", "u8", 255,
                f"T02/visited flag byte {idx} ($0774+{idx}=${0x0774 + idx:04X}); initialised to $FF by fixed $F920-$F928 "
                f"($074E,Y fill) with $03D2 group table $C200.",
                ["fixed:$F918-$F91F", "fixed:$F920-$F928", "bank1:$9167-$918F"], ram)
    for addr in range(0x04F7, 0x0517):
        add_var(f"t02.state_{addr:04X}", "u8", 0,
                f"T02 shared state byte ${addr:04X} allocated sequentially from $04E5 by the bank-1 T02 frame handlers "
                f"for rooms with more than 18 state bytes (Phase 28-31 complete room audit).",
                ["bank1:$8650-$86CD T02 state allocation", "bank1:T02 handler advance routines"], f"${addr:04X}")
    # $0517-$052E already exist as scratch.0517..scratch.052E (same RAM addresses; aliasing is faithful)

    # ---- resources ------------------------------------------------------
    rt = ir["resources"]
    new_files = []
    new_palettes = []
    new_tilemaps = []
    new_tables = []

    def write_bytes(rel: str, data: bytes) -> None:
        p = dst_assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def write_json_asset(rel: str, obj: Any) -> None:
        p = dst_assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(__import__("json").dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # full T02 tables
    full_tables = C.extract_tables(rom)
    for tid, doc in full_tables.items():
        write_json_asset(f"tables/{tid}.json", doc)
        new_tables.append({"id": tid, "path": f"assets/tables/{tid}.json",
                           "format": "json_object_with_values_array", "element_type": "u8",
                           "length": doc["length"], "evidence": doc["evidence_refs"]})
    # vectors tables already exist; full table for handler 2/3/6 use full ids

    room_assets_meta: dict[int, dict[str, Any]] = {}
    for rid in C.NEW_ROOMS:
        a = audits[rid]
        tag = C.new_tag(rid)
        # re-extract raw bytes for asset writing
        banks = ctx["banks"]
        wb = a["width_blocks"]
        map_raw = C.rx.bank_read(banks, 2, int(a["rom"]["map_pointer"].replace("$", ""), 16), wb * 6)
        max_idx = max(map_raw)
        raw_desc = C.rx.bank_read(banks, int(a["rom"]["descriptor_bank"]),
                                  int(a["rom"]["descriptor_table_pointer"].replace("$", ""), 16), (max_idx + 1) * 17)
        aux = C.rx.bank_read(banks, 1, int(a["rom"]["collision_aux_pointer"].replace("$", ""), 16), 32)
        header_raw = bytes.fromhex(a["rom"]["header_raw_hex"])
        # rebuild tilemap arrays (same decode as common.extract_room_audit)
        W, H = a["width_tiles"], a["height_tiles"]
        hb = 6
        masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
        tiles = bytearray(W * H)
        attrs = bytearray(wb * hb)
        collision = bytearray(W * H)
        for by in range(hb):
            for bx in range(wb):
                d = raw_desc[map_raw[by * wb + bx] * 17:(map_raw[by * wb + bx] + 1) * 17]
                attrs[by * wb + bx] = d[16]
                for ty in range(4):
                    for tx in range(4):
                        tile = d[ty * 4 + tx]
                        pos = (by * 4 + ty) * W + bx * 4 + tx
                        tiles[pos] = tile
                        grp = tile >> 3
                        collision[pos] = 1 if (grp < len(aux) and (aux[grp] & masks[tile & 7])) else 0
        chr_img = C.direct_chr_image(ctx, rid)
        write_bytes(f"tilemaps/{tag}_tiles.bin", bytes(tiles))
        write_bytes(f"tilemaps/{tag}_attributes.bin", bytes(attrs))
        write_bytes(f"tilemaps/{tag}_collision.bin", bytes(collision))
        write_bytes(f"raw/{tag}_map.bin", map_raw)
        write_bytes(f"raw/{tag}_descriptors.bin", raw_desc)
        write_bytes(f"raw/{tag}_collision_aux.bin", aux)
        write_bytes(f"raw/{tag}_header.bin", header_raw)
        write_bytes(f"graphics/chr_{tag}.bin", chr_img)
        # palettes
        pal_block = C.rx.bank_read(banks, 1, int(a["rom"]["palette_block_pointer"].replace("$", ""), 16), 42)
        variants = [list(pal_block[3 + i * 13:3 + (i + 1) * 13]) for i in range(3)]
        v0 = variants[0]
        bg = [v0[0], v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6], 0x0D, v0[7], v0[8], v0[9],
              0x0D, v0[10], v0[11], v0[12]]
        sp = list(a["palette"]["sprite_colors"])
        bg_doc = {"palette_id": f"palette.{tag}_bg", "format": "nes_2c02_color_indices", "colors": bg,
                  "variants": variants, "variant_selected_initially": 0,
                  "source": {"rom": C.ROM_SHA, "bank": 1,
                             "cpu": f"{a['rom']['palette_block_pointer']}=block; variant0 ${int(a['rom']['palette_block_pointer'][1:], 16) + 3:04X}-${int(a['rom']['palette_block_pointer'][1:], 16) + 15:04X}",
                             "prg_offset": 0x4000 + (int(a["rom"]["palette_block_pointer"].replace("$", ""), 16) - 0x8000)},
                  "decoding_method": "room palette block: 3-byte sprite override + 3 x 13-byte variants; "
                                     "bank1 $BE00-$BE65 loads variant[0] into $0183-$0192 (backdrop $0183=$DB, "
                                     "$0D separators) then copies to $DB-$EA",
                  "evidence_refs": [f"bank1:{a['rom']['palette_block_pointer']}", "bank1:$BE00-$BE65"], "confidence": "STATIC"}
        sp_doc = {"palette_id": f"palette.{tag}_sprites", "format": "nes_2c02_color_indices", "colors": sp,
                  "source": {"rom": C.ROM_SHA, "bank": "15,1",
                             "cpu": f"$C1D2-$C1E1 base stream + bank1 {a['rom']['palette_block_pointer']} room override"},
                  "decoding_method": "fixed-bank $C1D2 sprite palette stream with room block bytes 0..2 override",
                  "evidence_refs": ["fixed:$C19F-$C1D0", "fixed:$C1D2-$C1E1"], "confidence": "STATIC"}
        write_json_asset(f"palettes/bg_{tag}.json", bg_doc)
        write_json_asset(f"palettes/sprite_{tag}.json", sp_doc)
        # stream table + metadata
        stream = a["stream"]
        stream_raw = bytes.fromhex(stream["stream_bytes_hex"])
        stream_tid = f"table.aux_script_stream_{tag}"
        stream_doc = {"table_id": stream_tid, "values": list(stream_raw), "length": len(stream_raw),
                      "element_type": "u8", "record_stride": 1, "record_count": len(stream_raw),
                      "semantics": f"Room 0x{rid:02X} auxiliary per-frame script stream: 2-byte handler pointers "
                                   f"(+ handler parameters), 00 00 terminator",
                      "source": {"rom": C.ROM_SHA, "bank": 1, "cpu": a["rom"]["stream_pointer"],
                                 "file_offset": 0x4000 + (int(a["rom"]["stream_pointer"].replace("$", ""), 16) - 0x8000) + 16},
                      "evidence_refs": [f"bank1:{a['rom']['stream_pointer']}", "fixed:$F482-$F4B7"],
                      "terminator_hex": stream["terminator_hex"], "entry_count": len(stream["entries"]),
                      "completeness": "complete"}
        write_json_asset(f"tables/aux_script_stream_{tag}.json", stream_doc)
        new_tables.append({"id": stream_tid, "path": f"assets/tables/aux_script_stream_{tag}.json",
                           "format": "json_object_with_values_array", "element_type": "u8",
                           "length": len(stream_raw),
                           "evidence": [f"bank1:{a['rom']['stream_pointer']}", "fixed:$F482-$F4B7"]})
        write_json_asset(f"metadata/{tag}_metadata.json", {
            "schema": "rom-inspector-phase28-31-room/1", "room_id": rid, "room_hex": a["room_hex"],
            "width_in_4tile_blocks": wb, "dimensions_px": {"width": wb * 32, "height": 192},
            "header": a["rom"], "room_scripts_t02": a["t02"]["entries"], "t13_objects": a["t13"]["records"],
            "collision_aux_hex": aux.hex(),
            "evidence_refs": ["phase7:room_descriptor_inventory.json", "phase28-31:audit/room_audit.json"]})
        write_json_asset(f"metadata/{tag}_stream.json", {
            "schema": "rom-inspector-phase28-31-room-stream/1", "room_id": rid, "room_hex": a["room_hex"],
            "stream_cpu": a["rom"]["stream_pointer"], "stream_bank": 1, "stream_resource": stream_tid,
            "stream_length": len(stream_raw), "dispatch_cpu": "$F48A", "terminator_hex": stream["terminator_hex"],
            "entries": stream["entries"]})

        # resources entries
        new_files.append({"id": f"chr.{tag}", "type": "chr_ram_image", "path": f"assets/graphics/chr_{tag}.bin",
                          "format": "nes_2bpp_chr_2_pattern_tables", "sha256": C.sha256_bytes(chr_img),
                          "byte_length": len(chr_img),
                          "evidence": ["rom_inspector.chr_operation_discovery direct new-game+room_change timeline",
                                       f"phase28-31:audit/room_audit.json rooms[{rid}].chr"],
                          "notes": f"Room 0x{rid:02X} ROM-only direct CHR timeline (0 unknown bytes); sprite pattern-table 0 "
                                   f"stale-tile path not observable without a natural capture"})
        new_files.append({"id": f"raw.{tag}_map", "type": "raw_rom_bytes", "path": f"assets/raw/{tag}_map.bin",
                          "format": "bytes", "sha256": C.sha256_bytes(map_raw), "byte_length": len(map_raw),
                          "evidence": [f"phase7:room_maps[{rid}]"]})
        new_palettes.append({"id": f"palette.{tag}_bg", "path": f"assets/palettes/bg_{tag}.json",
                             "format": "json_nes_color_indices", "role": "background",
                             "evidence": [f"bank1:{a['rom']['palette_block_pointer']}", "bank1:$BE00-$BE65"]})
        new_palettes.append({"id": f"palette.{tag}_sprites", "path": f"assets/palettes/sprite_{tag}.json",
                             "format": "json_nes_color_indices", "role": "sprites",
                             "evidence": ["fixed:$C1D2-$C1E1", f"bank1:{a['rom']['palette_block_pointer']}"]})
        new_tilemaps.append({
            "id": f"tilemap.{tag}", "kind": "background", "width_tiles": W, "height_tiles": H,
            "tiles_path": f"assets/tilemaps/{tag}_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
            "attributes_path": f"assets/tilemaps/{tag}_attributes.bin", "attributes_format": "u8_attribute_bytes",
            "collision_path": f"assets/tilemaps/{tag}_collision.bin", "collision_format": "u8_solid_flags_row_major",
            "tileset_ref": f"chr.{tag}", "pattern_table": 1, "palette_ref": f"palette.{tag}_bg",
            "collision_rule": "tile_group_aux_mask",
            "evidence": [f"phase7:room_maps[{rid}]", "rom_inspector.room_extraction generic descriptor expansion"],
            "notes": f"0x{rid:02X} {W}x{H} background/attributes/collision decoded generically from ROM map/descriptors/aux tables."})
        room_assets_meta[rid] = {
            "tag": tag, "stream_tid": stream_tid, "backdrop": v0[0], "width_blocks": wb,
            "width_tiles": W, "height_tiles": H}

    rt["files"].extend(new_files)
    rt["palettes"].extend(new_palettes)
    rt["tilemaps"].extend(new_tilemaps)
    rt["tables"].extend(new_tables)
    # ensure handler8/9 vectors tables referenced exist (table.t02_handler8_vectors / 9_vectors already exist)

    # ---- scenes ---------------------------------------------------------
    scenes = ir["scenes"]
    scene_ids = {s["id"] for s in scenes}
    exit_lists_by_room: dict[int, list[dict[str, Any]]] = {}
    for rid in range(50):
        exit_lists_by_room[rid] = []

    def build_exit_records(rid: int, side: str, scene_by_room: dict[int, str]) -> dict[str, Any]:
        hex_id = f"0x{rid:02X}"
        inv_exits = inv["exit_lists"].get(hex_id, [])
        recs = []
        for e in inv_exits:
            if e["list_index"] != (1 if side == "top" else 2):
                continue
            target = int(e["target_room"])
            modeled = target in scene_by_room
            d = {"threshold": int(e["threshold"]), "target_room": target,
                 "record_cpu": e["record_cpu"],
                 "target_scene": scene_by_room.get(target) if modeled else None,
                 "modeled": bool(modeled),
                 "evidence": [f"phase7:exit_lists[{hex_id}]", f"fixed:{e['record_cpu']}",
                              "Phase 28-31: all 50 rooms have scenes; special targets 0x7A-0x7F/0xFF stay unmodeled"]}
            if modeled:
                d["load_ticks"] = 13
            recs.append(d)
        ptr = next((e["pointer_cpu"] for e in inv_exits if e["list_index"] == (1 if side == "top" else 2)), None)
        return {"list_pointer_cpu": ptr or "$0000", "records": recs,
                "evidence": [f"phase7:exit_lists[{hex_id}]", "fixed:$C713-$C73B"]}

    scene_by_room = dict(C.EXISTING_SCENE_BY_ROOM)
    for rid in C.NEW_ROOMS:
        scene_by_room[rid] = C.new_scene_id(rid)

    # update existing scenes: enable newly modeled exit-list targets (0x0D bottom -> 0x0F etc.) and
    # add scripted transitions missing for newly implemented target rooms.
    scripted_by_room: dict[int, list[dict[str, Any]]] = {}
    for t in inv["scripted_transitions"]:
        scripted_by_room.setdefault(int(t["source_room"]), []).append(t)

    def build_scene_transition(t: dict[str, Any], scene_by_room_: dict[int, str]) -> dict[str, Any]:
        flag_idx = int(t["flag_index"])
        dest = int(t["dest_room"])
        return {
            "id": f"room{int(t['source_room']):02x}_scripted_{t['record_index']}",
            "transition_index": int(t["record_index"]),
            "record_cpu": t["cpu_address"],
            "source_room": int(t["source_room"]),
            "trigger_x": int(t["trigger_x"]), "trigger_y": int(t["trigger_y"]),
            "trigger_x_half_extent": 9, "trigger_y_extent": 26,
            "visited_flag_index": flag_idx,
            "visited_flag_var": (f"progress.visited_flag{flag_idx}" if flag_idx != 255 else None),
            "target_scene": scene_by_room_.get(dest, f"unmodeled_{dest:02x}"),
            "target_room": dest,
            "spawn_world_x": int(t["dest_camera"]), "spawn_screen_y": int(t["dest_a3"]),
            "sfx_id": 15, "sfx_resource": "audio.sfx_15",
            "evidence": [f"phase7:scripted_transitions[{t['record_index']}]", f"bank0:{t['cpu_address']}",
                         "bank0:$A54D-$A5C5 scripted transition scan", "bank0:$A5A2-$A5B4 commit + SFX 15 + $83F2"],
        }

    # existing rooms: patch exit records to model targets now present; add scripted transitions to room_13
    for s in scenes:
        if s["id"] not in C.EXISTING_SCENE_BY_ROOM.values():
            continue
        rid = int(s["room_id"])
        el = s.get("exit_lists")
        if isinstance(el, dict):
            for side in ("top", "bottom"):
                inv_exits = inv["exit_lists"].get(f"0x{rid:02X}", [])
                by_cpu = {e["record_cpu"]: e for e in inv_exits if e["list_index"] == (1 if side == "top" else 2)}
                for rec in el[side]["records"]:
                    e = by_cpu.get(rec.get("record_cpu"))
                    if e is None:
                        continue
                    target = int(e["target_room"])
                    if target in scene_by_room and not rec.get("modeled"):
                        rec["modeled"] = True
                        rec["target_scene"] = scene_by_room[target]
                        rec["load_ticks"] = 13
                        rec.setdefault("evidence", []).append(
                            f"Phase 28-31 v0.17: target Room 0x{target:02X} scene exists")
        # add scripted transitions not already present (room_13 had none; room_0/room_0e preserved)
        have_idx = {int(t.get("transition_index", -1)) for t in s.get("scene_transitions", [])}
        for t in scripted_by_room.get(rid, []):
            if int(t["record_index"]) in have_idx:
                continue
            s.setdefault("scene_transitions", []).append(build_scene_transition(t, scene_by_room))

    new_scenes = []
    for rid in C.NEW_ROOMS:
        a = audits[rid]
        meta = room_assets_meta[rid]
        tag = meta["tag"]
        sid = scene_by_room[rid]
        if sid in scene_ids:
            raise SystemExit(f"scene id collision {sid}")
        scene_ids.add(sid)
        t02_entries = a["t02"]["entries"]
        hid_counts: dict[str, int] = {}
        for e in t02_entries:
            k = f"{tag}.h{int(e['handler_index'])}.p{int(e['parameter'])}"
            hid_counts[k] = hid_counts.get(k, 0) + 1
        handlers = []
        for e in t02_entries:
            k = f"{tag}.h{int(e['handler_index'])}.p{int(e['parameter'])}"
            hid = k if hid_counts[k] == 1 else f"{k}.e{int(e['table_index'])}"
            handlers.append(C.build_t02_handler_ir(tag, e, hid=hid))
        init_handlers = []
        for e in t02_entries:
            hi = int(e["handler_index"])
            p = int(e["parameter"])
            if hi == 6:
                init_handlers.append({"handler_index": 6, "init_kind": "moving_meter_platform_init",
                                      "table_resource": "table.t02_handler6_full", "table_entry_index": p,
                                      "table_stride": 8,
                                      "evidence": ["bank1:$9FA9[6]=$969A", "bank1:$969A-$9734 init"]})
            elif hi == 8:
                init_handlers.append({"handler_index": 8, "init_kind": "bouncing_meter_object_init",
                                      "table_resource": "table.t02_handler8_full", "table_entry_index": p,
                                      "table_stride": 7,
                                      "evidence": ["bank1:$9FA9[8]=$9924", "bank1:$9924-$9980 init"]})
            else:
                init_handlers.append({"handler_index": hi, "init_kind": "noop_no_advance",
                                      "evidence": [f"bank1:$9FA9[{hi}]", "bank1:$868F-$86CD"]})
        world_objects = []
        for slot_i, o in enumerate(a["t13"]["records"]):
            rec = int(o["record_index"])
            slot = 4 + slot_i
            base_tile = 0xD7 + 4 * slot
            world_objects.append({
                "id": f"{tag}.t13_record_{rec:02d}", "kind": "t13_object", "record_index": rec,
                "object_index": slot, "world_x": int(o["world_x"]), "screen_y": int(o["screen_y"]),
                "source_tiles_cpu": o["source_tiles_cpu"], "source_tiles_bank": 3,
                "rendering": {"tiles": {"top_left": base_tile, "top_right": base_tile + 1,
                                        "bottom_left": base_tile + 2, "bottom_right": base_tile + 3},
                              "attr": 0, "pattern_table": 0, "palette_ref": f"palette.{tag}_sprites"},
                "interaction": {"kind": "collectible", "active_var": f"t13.record_{rec:02d}_active",
                                "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
                "evidence": [f"phase7:t13_object_graphics.records[{rec}]", "bank0:$888D-$8965",
                             "bank0:$8966-$8A62", "fixed:$F2B0-$F2CC", f"phase28-31:audit/room_audit.json rooms[{rid}].t13"],
            })
        stream_entries = []
        presentation_only_kinds = {"room_ready_banner", "oam_priority_pass", "oam_priority_pass_alt",
                                   "decor_animation", "control_machine_draw", "presentation_only"}
        for e in a["stream"]["entries"]:
            kind = e["kind"]
            pres_only = kind in presentation_only_kinds or e["category"] == "unmodeled_presentation"
            se = {
                "id": f"{tag}.script.{int(e['order']):02d}", "order": int(e["order"]),
                "stream_offset": int(e["stream_offset"]), "handler_shim_cpu": e["handler_shim_cpu"],
                "handler_cpu": e["handler_cpu"], "handler_bank": int(e["handler_bank"]),
                "kind": kind, "parameters": e["parameters"], "parameter_bytes_hex": e["parameter_bytes_hex"],
                "trigger": "every_normal_frame", "presentation_only": bool(pres_only),
                "semantics": e["note"],
                "evidence": [f"bank1:{a['rom']['stream_pointer']}", "fixed:$F482-$F4B7", f"shim:{e['handler_shim_cpu']}"],
            }
            if kind == "vertical_lift_object":
                se["render_config"] = {
                    "table_resource": "table.script_lift_rooms", "table_stride": 6,
                    "state_y_var": "script.lift.pos_y",
                    "tiles": {"chain": 200, "left_top": 201, "left_bottom": 204,
                              "mid_top": 202, "mid_bottom": 205, "right_top": 203, "right_bottom": 206},
                    "sprite_attr": 2, "chain_attr_override": 34,
                }
            stream_entries.append(se)
        scene = {
            "id": sid, "name": f"Room 0x{rid:02X} ({rid})", "room_id": rid,
            "width_tiles": meta["width_tiles"], "height_tiles": meta["height_tiles"],
            "background_tilemap_ref": f"tilemap.{tag}", "collision_map_ref": f"tilemap.{tag}",
            "sprite_palette_ref": f"palette.{tag}_sprites",
            "room_scripts": [], "unmodeled_room_scripts": [],
            "load": {
                "loader": "ordinary_room_change", "ticks": 14,
                "width_blocks": meta["width_blocks"],
                "start_coord": int(next(h for h in inv["room_headers"] if h["room_id"] == rid)["start_coord_word"]),
                "script_table_start_index": int(a["t02"]["table_start_index"]) if a["t02"]["table_start_index"] is not None else 0,
                "script_table_end_index": int(a["t02"]["table_end_index"]) if a["t02"]["table_end_index"] is not None else 0,
                "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
                "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
                "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
                "t02_init_handlers": init_handlers,
                "evidence": [f"phase7:room_descriptor_inventory.json#room_headers[room_id={rid}]",
                             "fixed:$C500-$C712", "bank0:$83F2/$845E/$84EC-$852C",
                             f"phase28-31:audit/room_audit.json rooms[{rid}]"],
            },
            "camera": {"mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192,
                       "follow_center_x": 128, "initial_left_x": 0,
                       "max_left_x": max(0, meta["width_tiles"] * 8 - 256),
                       "bounds_note": f"0x{rid:02X} exit-list entry adjusts world_x by start-coord delta; "
                                      f"32-iteration centering yields left=world_x-128; max_left_x={max(0, meta['width_tiles'] * 8 - 256)}."},
            "out_of_scope": [
                f"Room 0x{rid:02X} has no emulator capture; validation is static-presentation + engine controlled-entry only.",
                *([] if a["t02"]["unmodeled_handlers"] == [] else [
                    f"T02 handlers {a['t02']['unmodeled_handlers']} are declared unmodeled_t02_handler (static semantics only)."]),
                *([] if not [e for e in a["stream"]["entries"] if e["category"].startswith("unmodeled")] else [
                    "Stream handlers " + ", ".join(e["handler_shim_cpu"] for e in a["stream"]["entries"]
                                                   if e["category"].startswith("unmodeled")) +
                    " are declared unmodeled_script_handler (static semantics only)."]),
            ],
            "script_handlers": handlers,
            "world_objects": world_objects,
            "scene_transitions": [build_scene_transition(t, scene_by_room)
                                  for t in scripted_by_room.get(rid, [])],
            "item_use_rules": [],
            "exit_lists": {"top": build_exit_records(rid, "top", scene_by_room),
                           "bottom": build_exit_records(rid, "bottom", scene_by_room)},
        }
        if rid != 16:
            scene["room_script_stream"] = {
                "stream_cpu": a["rom"]["stream_pointer"], "stream_bank": 1,
                "stream_resource": meta["stream_tid"], "dispatch_cpu": "$F48A", "dispatch_bank": "fixed",
                "terminator_hex": a["stream"]["terminator_hex"], "entries": stream_entries,
                "evidence": ["fixed:$F482-$F4B7", f"bank1:{a['rom']['stream_pointer']}",
                             f"phase28-31:audit/room_audit.json rooms[{rid}].script_stream"],
            }
        else:
            scene["out_of_scope"].append(
                "Header aux_pointer_2 ($8001) is not a bank-1 script stream; room_script_stream omitted (unused room 0x10).")
        new_scenes.append(scene)
    ir["scenes"] = scenes + new_scenes

    # ---- rendering layers & sprite sources -----------------------------
    rd = ir["rendering"]
    existing_src_ids = {s["id"] for s in rd["sprite_sources"]}

    def add_src(src: dict[str, Any]) -> None:
        if src["id"] in existing_src_ids:
            # keep additive id uniqueness: disambiguate
            src = dict(src)
            src["id"] = src["id"] + "_x"
        rd["sprite_sources"].append(src)
        existing_src_ids.add(src["id"])

    for rid in C.NEW_ROOMS:
        a = audits[rid]
        meta = room_assets_meta[rid]
        tag = meta["tag"]
        sid = scene_by_room[rid]
        rd["layers"].append({"id": f"background.{tag}", "scene_ref": sid, "kind": "background",
                             "tilemap_ref": f"tilemap.{tag}", "tileset_ref": f"chr.{tag}", "pattern_table": 1,
                             "palette_ref": f"palette.{tag}_bg", "camera_follow": True,
                             "attributes_path": f"assets/tilemaps/{tag}_attributes.bin"})
        rd["layers"].append({"id": f"hud.{tag}", "scene_ref": sid, "kind": "hud", "tilemap_ref": "tilemap.hud",
                             "tileset_ref": f"chr.{tag}", "pattern_table": 1, "palette_ref": f"palette.{tag}_bg",
                             "camera_follow": False, "y": 192,
                             "attributes_path": "assets/tilemaps/hud_attributes.bin"})
        pal = f"palette.{tag}_sprites"
        scroll = {"scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"}
        for obj in next(s for s in new_scenes if s["id"] == sid)["world_objects"]:
            add_src({"id": f"sprite.{tag}.{obj['id'].split('.')[-1]}", "kind": "world_object_quad",
                     "scene_ref": sid, "object_id": obj["id"], "palette_ref": pal, **scroll})
        handlers = next(s for s in new_scenes if s["id"] == sid)["script_handlers"]
        for h in handlers:
            k = h["kind"]
            if k == "overlap_toggle_object":
                add_src({"id": f"sprite.t02.{tag}.h{h['handler_index']}p{h['parameter']}",
                         "kind": "t02_object_quad", "scene_ref": sid, "handler_id": h["id"],
                         "pattern_table": 0, "palette_ref": pal, **scroll})
            elif k == "moving_meter_platform":
                add_src({"id": f"sprite.{tag}.h6_p{h['parameter']}_platform",
                         "kind": "t02_moving_meter_platform_group", "scene_ref": sid, "handler_id": h["id"],
                         "pattern_table": 0, "palette_ref": pal, **scroll})
            elif k == "bouncing_meter_object":
                add_src({"id": f"sprite.{tag}.h8_p{h['parameter']}_bouncing",
                         "kind": "t02_bouncing_group", "scene_ref": sid, "handler_id": h["id"],
                         "pattern_table": 0, "palette_ref": pal, **scroll})
            elif k == "wandering_hazard_object":
                add_src({"id": f"sprite.{tag}.h9_p{h['parameter']}_wandering",
                         "kind": "t02_wandering_hazard_group", "scene_ref": sid, "handler_id": h["id"],
                         "pattern_table": 0, "palette_ref": pal, **scroll})
            elif k == "horizontal_moving_platform":
                add_src({"id": f"sprite.{tag}.h10_p{h['parameter']}_moving",
                         "kind": "t02_horizontal_moving_group", "scene_ref": sid, "handler_id": h["id"],
                         "pattern_table": 0, "palette_ref": pal, **scroll})
        if any(h["kind"] == "oscillating_meter_object" for h in handlers):
            add_src({"id": f"sprite.{tag}.oscillating", "kind": "t02_oscillating_group", "scene_ref": sid,
                     "pattern_table": 0, "palette_ref": pal, **scroll})
        if any(h["kind"] == "oscillating_bonus_object" for h in handlers):
            add_src({"id": f"sprite.{tag}.oscillating_bonus", "kind": "t02_oscillating_bonus_group",
                     "scene_ref": sid, "pattern_table": 0, "palette_ref": pal, **scroll})
        if any(h["kind"] == "visited_bonus_pickup" for h in handlers):
            add_src({"id": f"sprite.{tag}.visited_bonus", "kind": "t02_visited_bonus_group",
                     "scene_ref": sid, "pattern_table": 0, "palette_ref": pal, **scroll})
        entries = a["stream"]["entries"]
        if any(e["kind"] == "meter_bonus_object" for e in entries):
            add_src({"id": f"sprite.{tag}.meter_bonus", "kind": "meter_bonus_group", "scene_ref": sid,
                     "pattern_table": 0, "palette_ref": pal, **scroll})
        if any(e["kind"] == "ambient_b8c5" for e in entries):
            add_src({"id": f"sprite.{tag}.ambient_b8c5", "kind": "ambient_b8c5_group", "scene_ref": sid,
                     "pattern_table": 0, "palette_ref": pal, "y_offset_table": "table.b8c5_cooldown_y_offsets",
                     **scroll})
        for e in entries:
            if e["kind"] == "vertical_lift_object":
                add_src({"id": f"sprite.{tag}.vertical_lift", "kind": "vertical_lift_group", "scene_ref": sid,
                         "stream_entry_id": f"{tag}.script.{int(e['order']):02d}", "pattern_table": 0,
                         "palette_ref": pal, **scroll})
        if any(e["kind"] in ("bank8_scratch_particles", "bridge_animation", "mine_cart_trigger",
                             "dynamite_blast_sequence", "bonus_entity_group_room11",
                             "bonus_entity_group_room2f", "control_machine_draw",
                             "dragon_egg_lair_effect") for e in entries):
            add_src({"id": f"sprite.{tag}.script_draw", "kind": "script_stream_draw", "scene_ref": sid,
                     "pattern_table": 0, "palette_ref": pal, **scroll})

    # ---- presentation configs -------------------------------------------
    pres_rooms = pres["rooms"]
    new_pres_rooms = {}
    for rid in C.NEW_ROOMS:
        a = audits[rid]
        meta = room_assets_meta[rid]
        tag = meta["tag"]
        sid = scene_by_room[rid]
        cfg: dict[str, Any] = {
            "room_id": rid, "scene_id": sid,
            "tilemap_ref": f"tilemap.{tag}",
            "playfield_palette_ref": f"palette.{tag}_bg",
            "playfield_backdrop_color": int(meta["backdrop"]),
            "sprite_palette_ref": f"palette.{tag}_sprites",
            "hud_restore_palette_ref": f"palette.{tag}_bg",
            "block_map_ref": f"raw.{tag}_map",
            "width_blocks": meta["width_blocks"],
            "evidence": [
                f"phase28-31:audit/room_audit.json rooms[{rid}]",
                f"bank1:{a['rom']['palette_block_pointer']} palette block; backdrop={meta['backdrop']} (variant[0])",
                "rom_inspector.room_extraction static tilemap/palette/collision",
            ],
            "notes": f"Room 0x{rid:02X} static presentation from ROM tilemap/palette/CHR (direct timeline); no emulator capture.",
        }
        entries = a["stream"]["entries"]
        for e in entries:
            if e["kind"] in ("oam_priority_pass", "oam_priority_pass_alt"):
                cfg["priority_pass"] = {
                    "kind": e["kind"], "threshold": int(e["parameters"]["priority_threshold"]),
                    "stream_order": int(e["order"]), "rom_handler": e["handler_cpu"],
                    "note": f"Room 0x{rid:02X} stream entry order {e['order']} (shim {e['handler_shim_cpu']})."}
                break
        for e in entries:
            if e["kind"] == "decor_animation":
                shim = int(e["handler_shim_cpu"][1:], 16)
                b2, tab = C.DECOR_ANIM_SHIMS[shim]
                cfg["chr_animation"] = chr_animation_config(
                    rom, b2_base=b2,
                    routine=f"bank0:{e['handler_cpu']} -> $A319 decor_animation (stream order {e['order']})",
                    table_cpu=tab,
                    state_note=f"B2=0x{b2:02X} set every call; frame phase reads original $0048 (presentation frame_counter)")
                break
        # door patches for scripted transitions records 1..7 in new rooms
        door_recs = [t for t in scripted_by_room.get(rid, []) if int(t["record_index"]) in range(1, 8)]
        if door_recs:
            patches = {}
            for t in door_recs:
                tail = bytes.fromhex(t["raw_tail_hex"])
                x_arg, y_arg, pid1, pid2 = tail[0], tail[1], tail[2], tail[3]
                patches[str(pid1)] = descriptor_patch_config(
                    rom, pid1, x_arg, y_arg,
                    f"Door item-use handler 1 patch {pid1} (scripted transition {t['record_index']}): "
                    f"4x4 block at world tile col {x_arg * 4} row {y_arg * 4}")
                patches[str(pid2)] = descriptor_patch_config(
                    rom, pid2, x_arg, (y_arg + 1) & 0xFF,
                    f"Door item-use handler 1 patch {pid2} (scripted transition {t['record_index']}): "
                    f"4x4 block at world tile col {x_arg * 4} row {(y_arg + 1) * 4}")
            cfg["dynamic_background"] = {
                "kind": "deferred_patch_queue",
                "queue_rule": "one queued entry per normal frame (fixed $976C-$9792); $14 queue byte budget $28",
                "initial_pending": [],
                "patches": patches,
                "note": f"Emitted by generic door item-use handler 1 ($8C80) via ppu.tile_update_enqueued events "
                        f"for scripted transition record(s) {[int(t['record_index']) for t in door_recs]}."}
        new_pres_rooms[str(rid)] = cfg
    pres_rooms.update(new_pres_rooms)

    # notes
    pres["notes"].append({
        "id": "N2831-01",
        "text": "Phase 28-31 v0.17.0 extends the multi-room presentation to all 50 ordinary rooms. "
                "42 new scenes/configs were generated from the ROM extraction audit; the 8 historical "
                "scenes/configs retain their v0.16.0 content (only exit-list modeled metadata for newly "
                "available target rooms and room_13 scripted transitions were added)."})
    pres["notes"].append({
        "id": "N2831-02",
        "text": "Backdrop $DB for new rooms is derived from palette block variant[0] byte0 (bank1 $BE00-$BE65 "
                "palette loader); it equals 0x2C for rooms 0x08/0x09/0x0A/0x0B/0x0C and 0x0D or 0x01 otherwise."})

    # ---- T02 init state buffer extended to the full audited allocation ----
    state_vars_order = [f"t02.state_{a:04X}" for a in range(0x04E5, 0x0517)] + \
                       [f"scratch.{a:04X}" for a in range(0x0517, 0x0524)]

    def _patch_state_byte_vars(steps):
        for st in steps:
            if isinstance(st, dict):
                if st.get("op") == "t02_init_handlers":
                    st["state_byte_vars"] = list(state_vars_order)
                for k in ("then", "else"):
                    if isinstance(st.get(k), list):
                        _patch_state_byte_vars(st[k])
    for proc in ir["behaviors"]["procedures"].values():
        _patch_state_byte_vars(proc.get("steps", []))
    _patch_state_byte_vars(ir["behaviors"]["tick"])

    # ---- shared room-script mechanism config extensions ----------------
    rs_steps = ir["behaviors"]["procedures"]["room_scripts"]["steps"]
    rs_ins = next(st for st in rs_steps if st.get("op") == "room_scripts_tick")
    if isinstance(rs_ins.get("region_decor_b1"), dict):
        profs = rs_ins["region_decor_b1"].setdefault("profiles", {})
        profs.setdefault("$8795", {"rules": [], "default": 0x88})
        profs.setdefault("$8799", {"rules": [], "default": 0x8A})
        profs.setdefault("$87A0", {"rules": [], "default": 0x04})

    # ---- extensions / provenance / unresolved ---------------------------
    class_counts = {}
    audit_complexity = C.load_json(PKG / "audit/room_complexity.json")
    for rec in audit_complexity["rooms"]:
        class_counts[rec["complexity_class"]] = class_counts.get(rec["complexity_class"], 0) + 1
    ir["extensions"]["phase28_31"] = {
        "base_ir_version": "0.16.0", "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.17.0",
        "full_room_scenes": 50, "supported_rooms": [
            {"room_id": rid, "scene_id": scene_by_room[rid]} for rid in range(50)],
        "presentation_rooms": 50,
        "added_room_ids": list(C.NEW_ROOMS),
        "new_state_variables": ["script.flag_word1..4", "script.flag_word10..31", "t02.state_04F7..0516"],
        "new_resources": {
            "files": [f["id"] for f in new_files],
            "palettes": [p["id"] for p in new_palettes],
            "tilemaps": [t["id"] for t in new_tilemaps],
            "tables": [t["id"] for t in new_tables],
        },
        "new_script_entry_kinds": ["screen_y_clamp", "screen_y_clamp_bottom"],
        "new_t02_handler_kind": "unmodeled_t02_handler",
        "audit_refs": [
            "output/semantic-model-v2/phase-28-31/audit/room_audit.json",
            "output/semantic-model-v2/phase-28-31/audit/room_complexity.json",
            "output/semantic-model-v2/phase-28-31/audit/shared_mechanisms.json",
            "output/semantic-model-v2/phase-28-31/audit/dependency_graph.json",
            "output/semantic-model-v2/phase-28-31/audit/room_grouping.json",
            "output/semantic-model-v2/phase-28-31/audit/extracted_coverage.json",
        ],
        "complexity_counts": class_counts,
        "evidence_index": "output/semantic-model-v2/phase-28-31/evidence/presentation_evidence_index.json",
        "preserved_base": {
            "v0_13_sha256": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
            "v0_14_sha256": "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3",
            "v0_15_sha256": "78a983735bcd4fbc4983dc96d66f28755303c2ebef335780c980a7af33dd95d9",
            "v0_16_sha256": C.BASE_SHA,
        },
    }
    ir["provenance"]["phase28_31_evidence_index"] = "output/semantic-model-v2/phase-28-31/evidence/presentation_evidence_index.json"
    ir["provenance"]["reconstruction_method"] = (
        str(ir["provenance"].get("reconstruction_method", ""))
        + " v0.17.0 additive (Phase 28-31): complete 50-room audit + scenes/presentation configs for all "
          "50 ordinary rooms from ROM tilemap/palette/CHR/script-stream/T02 extraction; shared mechanism "
          "extensions (screen_y_clamp, screen_y_clamp_bottom, region_decor_b1 constant profiles, decor "
          "CHR animation tables, door dynamic background patches); unmodeled handlers explicitly declared."
    ).strip()
    ir["unresolved"] = list(ir.get("unresolved", [])) + [
        {"id": "P2831-U01",
         "description": "30 of 42 new rooms contain ROM-defined T02 handler(s) 1/4/7/11 and/or room-specific "
                        "bank0 script handlers (states $0722-$0770, $F8/$FC/$A9/$AB etc.) that are not "
                        "reconstructed; declared as unmodeled_t02_handler / unmodeled_script_handler with "
                        "disassembly-derived static semantics.",
         "classification": "UNRESOLVED", "impact": "Gameplay in these rooms is partially reconstructed.", "runtime_verified": False},
        {"id": "P2831-U02",
         "description": "New rooms have no emulator reference capture; differential validation is available only "
                        "for the 8 preserved natural rooms (v0.16.0 regression). New rooms validated by ROM-only "
                        "static presentation comparison against an independent extraction render and engine "
                        "controlled-entry scenarios.",
         "classification": "ACCEPTED_LIMITATION", "impact": "Dynamic behavior of unobserved rooms is ROM-derived, not capture-verified.", "runtime_verified": False},
        {"id": "P2831-U03",
         "description": "Non-natural-visit room CHR pattern table 0 ($0000-$0FFF, sprite tiles) uses the deterministic "
                        "new-game+room_change timeline; stale-tile accumulation from arbitrary predecessor paths is "
                        "not observable. Background pattern table 1 ($1000-$1FFF) is fully ROM-defined and validated.",
         "classification": "ACCEPTED_LIMITATION", "impact": "Sprite tile graphics may differ from a specific natural entry path.", "runtime_verified": False},
    ]

    # ---- write IR and reconstructed docs -------------------------------
    out_ir = PKG / "game_ir.json"
    out_ir.write_text(__import__("json").dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rec_rooms = PKG / "reconstructed/rooms"
    rec_rooms.mkdir(parents=True, exist_ok=True)
    for key, cfg in new_pres_rooms.items():
        jwrite(rec_rooms / f"room_{key}.json", {
            "schema": "rom-inspector-phase28-31-room-presentation/1",
            "room": cfg,
            "shared": {"presentation_ref": "reconstructed/presentation/multi_room_presentation_v017.json",
                       "base": "output/semantic-model-v2/phase-24-27/reconstructed/"},
        })
    jwrite(PKG / "reconstructed/presentation/multi_room_presentation_v017.json", {
        "schema": "rom-inspector-phase28-31-multi-room-presentation/1",
        "presentation_schema": pres["schema"],
        "base_presentation": "output/semantic-model-v2/phase-24-27/reconstructed/presentation/multi_room_presentation_v016.json",
        "added_rooms": new_pres_rooms,
        "t13_inventory_chr": pres["t13_inventory_chr"],
        "notes": [n for n in pres["notes"] if n.get("id", "").startswith("N2831")],
    })
    print(__import__("json").dumps({
        "out_ir": str(out_ir.relative_to(C.REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": C.sha256_file(out_ir), "ir_bytes": out_ir.stat().st_size,
        "assets_copied": copied, "new_rooms": len(new_scenes),
        "scenes_total": len(ir["scenes"]), "presentation_rooms": len(pres["rooms"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
