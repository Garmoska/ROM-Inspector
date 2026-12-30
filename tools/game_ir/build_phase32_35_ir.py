"""Build the additive Game IR v0.18.0 (Phase 32-35).

Inputs (read-only):
  * output/semantic-model-v2/phase-28-31/game_ir.json (v0.17.0, immutable baseline)
  * output/semantic-model-v2/phase-28-31/assets/** (byte-identical asset source)
  * input ROM (ROM evidence / asset decode)
  * output/semantic-model-v2/phase-28-31/audit/*.json (v0.17 audit)

Writes (additive under output/semantic-model-v2/phase-32-35/):
  * game_ir.json (v0.18.0)
  * assets/** (v0.17 copy + Phase 32-35 tables/assets)
  * reconstructed/rooms/*.json + reconstructed/presentation/*
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import phase32_35_common as C  # noqa: E402

PKG = C.PKG
AUDIT_V17 = C.BASE_DIR / "audit/room_audit.json"


def jwrite(path: Path, obj: Any, *, sort_keys: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(__import__("json").dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def build_init_handlers(handlers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for h in handlers:
        hi = int(h["handler_index"])
        p = int(h["parameter"])
        if hi == 6:
            out.append({"handler_index": 6, "init_kind": "moving_meter_platform_init",
                        "table_resource": "table.t02_handler6_full", "table_entry_index": p,
                        "table_stride": 8, "evidence": ["bank1:$9FA9[6]=$969A", "bank1:$969A-$9734 init"]})
        elif hi == 8:
            out.append({"handler_index": 8, "init_kind": "bouncing_meter_object_init",
                        "table_resource": "table.t02_handler8_full", "table_entry_index": p,
                        "table_stride": 7, "evidence": ["bank1:$9FA9[8]=$9924", "bank1:$9924-$9980 init"]})
        elif hi == 4:
            out.append({"handler_index": 4, "init_kind": "wandering_object_h4_init",
                        "evidence": ["bank1:$9FA9[4]=$942F", "bank1:$942F-$9451 init"]})
        elif hi == 11:
            out.append({"handler_index": 11, "init_kind": "moving_object_h11_init",
                        "table_resource": "table.t02_handler11_moving", "table_entry_index": p,
                        "table_stride": 8, "evidence": ["bank1:$9FA9[11]=$9D5C", "bank1:$9D5C-$9DE5 init"]})
        else:
            out.append({"handler_index": hi, "init_kind": "noop_no_advance",
                        "evidence": [f"bank1:$9FA9[{hi}]", "bank1:$868F-$86CD"]})
    return out


def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("authoritative v0.17.0 Game IR hash mismatch; refusing to build")
    rom = (C.REPO_ROOT / C.ROM_REL).read_bytes()
    if C.sha256_bytes(rom) != C.ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = C.load_json(C.BASE_IR)
    audit = C.load_json(AUDIT_V17)
    audit_by_room = {int(r["room_id"]): r for r in audit["rooms"]}

    # ---- assets: byte-identical copy of v0.17 package assets ------------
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

    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.18.0"
    pres = ir["presentation"]
    pres["schema"] = "game-ir-presentation/0.18.0"

    # ---- new T02 tables (handler 1/4/7/11) ------------------------------
    tables = C.extract_tables(rom)
    existing_table_ids = {t["id"] for t in ir["resources"]["tables"]}
    new_tables: list[dict[str, Any]] = []
    for tid, doc in tables.items():
        if tid in existing_table_ids:
            continue
        p = dst_assets / f"tables/{tid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        ir["resources"]["tables"].append({
            "id": tid, "path": f"assets/tables/{tid}.json",
            "format": "json_object_with_values_array", "element_type": "u8",
            "length": doc["length"], "evidence": doc.get("evidence_refs", []),
        })
        new_tables.append({"id": tid, "length": doc["length"]})

    scenes_by_room = {int(sc["room_id"]): sc for sc in ir["scenes"] if "room_id" in sc}

    # ---- extra bank-0 handler tables (Phase 32-35) -----------------------
    extra_table_specs = {
        "table.special_warp_bb7e": (15, 0xFF2A, 72,
            "Fixed-bank $FF2A side-edge warp table: 9 rooms (0x24-0x2C) x 8 bytes "
            "[left: room,wx_lo,wx_hi,y; right: room,wx_lo,wx_hi,y]."),
        "table.f9f5_chr_frames": (14, 0xBDD4, 0x100,
            "Bank-14 $BDD4 16-frame CHR tile blocks for $BD8E (tiles $B8/$B9 odd, $BA/$BB even; "
            "4 phases x 2 tiles x 16 bytes per parity)."),
        "table.a4b6_chr_blocks": (0, 0xA4FA, 0x50,
            "Bank-0 $A4FA immolation/rug CHR blocks: offset 0 static tile $12; offsets 0x10/0x20/0x30/0x40 "
            "four 16-byte animation frames for tile $12."),
        "table.8e75_winch_chr": (0, 0x8F5F, 0x90,
            "Bank-0 $8F5F winch CHR animation: 8 blocks x 16 bytes at offset (state&0x0E)*8 for tile $3A; "
            "offset 0x80 = 16-byte alternate tile $43 block."),
        "table.8e75_patch_rows": (0, 0x8EFC, 18,
            "Bank-0 $8EFC winch patch row table (pairs indexed by (state>>3)&0xFE): row Y and row delta for $0723."),
        "table.bbc8_y_sequence": (0, 0xBC8E, 0x88,
            "Bank-0 $BC8E room-0x13 overlay Y sequence indexed by $0517>>1."),
        "table.aaf2_y_table": (0, 0xABAF, 23,
            "Bank-0 $ABAF river-handler Y table for states 0x78..0xD1 (index (state+0x88)>>2)."),
    }
    for tid, (bank, cpu, length, sem) in extra_table_specs.items():
        if tid in existing_table_ids:
            continue
        data = C.rom_slice(rom, bank, cpu, length)
        doc = {"table_id": tid, "values": list(data), "length": len(data),
               "element_type": "u8", "record_stride": 1, "record_count": len(data),
               "source": {"rom": C.ROM_SHA, "bank": bank, "cpu": f"${cpu:04X}",
                          "file_offset": (16 + bank * 0x4000 + (cpu - (0xC000 if cpu >= 0xC000 else 0x8000)))},
               "semantics": sem,
               "evidence_refs": [f"bank{bank}:${cpu:04X}-${cpu + length - 1:04X}"]}
        p = dst_assets / f"tables/{tid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        ir["resources"]["tables"].append({
            "id": tid, "path": f"assets/tables/{tid}.json",
            "format": "json_object_with_values_array", "element_type": "u8",
            "length": doc["length"], "evidence": doc["evidence_refs"],
        })
        new_tables.append({"id": tid, "length": doc["length"]})
        existing_table_ids.add(tid)

    # ---- new state variables for bank-0 handlers -------------------------
    new_vars_spec = [
        ("script.handler_0723", "$0723", 0, "Bank-0 $8E75 winch patch row/queue offset byte ($0723)."),
        ("script.handler_0726", "$0726", 0, "Room 0x07 rope handler flag ($0726), read by $9311."),
        ("script.handler_0729", "$0729", 0, "Room 0x1F launch/hop state counter ($0729), $9793."),
        ("script.handler_072A", "$072A", 0, "Room 0x1A cart-ride state ($072A), $9850."),
        ("script.handler_072B", "$072B", 0x80, "Room 0x2B bouncing-object x/state ($072B), $9906; boot/tick0 value $80 (MesenCE/FCEUX frame 899)."),
        ("script.handler_072C", "$072C", 0, "Room 0x2B bounce direction ($072C), $9906."),
        ("script.handler_072D", "$072D", 0, "Room 0x2B bounce cooldown timer ($072D), $9906."),
        ("script.handler_072F", "$072F", 0, "Room 0x18 animated draw state ($072F), $9C0C."),
        ("script.handler_0746", "$0746", 0, "Room 0x18 river crossing state counter ($0746), $AAF2."),
        ("script.handler_0747", "$0747", 0, "Room 0x18 river crossing object Y ($0747), $AAF2."),
        ("script.handler_0749", "$0749", 0, "Room 0x24 flame/burn cleared flag ($0749), $B0F2."),
        ("item.flag_00FA", "$00FA", 0x0B, "Room 0x13 rug x low byte ($FA), $A845; shared zero-page temp, tick0 value $0B (MesenCE/FCEUX frame 899)."),
        ("item.flag_00FB", "$00FB", 0x04, "Room 0x13 rug x high byte ($FB), $A845; shared zero-page temp, tick0 value $04 (MesenCE/FCEUX frame 899)."),
        ("item.flag_00FE", "$00FE", 0, "Room 0x13 rug velocity/state ($FE), $A845."),
        ("tmp.c0c1", "$00C1", 0x02, "Zero-page scratch $C1 used by room 0x1A cart ride ($9850); tick0 value $02 (MesenCE/FCEUX frame 899)."),
        ("tmp.c0c5", "$00C5", 0, "Zero-page scratch $C5 cart world-x low ($9850)."),
        ("tmp.c0c6", "$00C6", 0, "Zero-page scratch $C6 cart world-x high ($9850)."),
        ("checkpoint.room_0088", "$0088", 0, "Checkpoint room id ($88) stored by bank0 $8B8B; used by special entry 0x7A."),
        ("checkpoint.y_0089", "$0089", 0, "Checkpoint screen Y ($89) stored by bank0 $8B8F; used by special entry 0x7A."),
    ]
    existing_var_ids = {v["id"] for v in ir["state"]["variables"]}
    existing_ram = {v.get("ram_address") for v in ir["state"]["variables"] if v.get("ram_address")}
    for vid, ram, initval, desc in new_vars_spec:
        if vid in existing_var_ids:
            continue
        if ram in existing_ram:
            raise SystemExit(f"duplicate RAM mapping {ram} for {vid}")
        var_doc = {
            "id": vid, "type": "u8", "init": int(initval) & 0xFF, "description": desc,
            "evidence": ["Phase 32-35 bank-0 disassembly", "MesenCE/FCEUX frame 899 tick0 RAM"], "ram_address": ram,
        }
        if vid == "tmp.c0c1":
            # Shared zero-page scratch also clobbered outside the modeled cart ride;
            # retained for ride_9850 semantics but excluded from authoritative state hashes.
            var_doc["ephemeral"] = True
            var_doc["description"] = "Zero-page scratch $C1 used transiently by room 0x1A cart ride ($9850) and clobbered by other routines; ephemeral (excluded from authoritative state hash)."
        ir["state"]["variables"].append(var_doc)
        existing_var_ids.add(vid); existing_ram.add(ram)

    # ---- replace unmodeled bank-0 stream handlers ------------------------
    script_configs = {
        "special_warp_bb7e": {"table_resource": "table.special_warp_bb7e"},
        "ppu_chr_packet_animation": {"table_resource": "table.f9f5_chr_frames"},
        "crumble_a4b6": {"table_resource": "table.a4b6_chr_blocks", "flag_block_offset": 0,
                         "anim_block_offset": 0x10},
        "winch_8e75": {"chr_table": "table.8e75_winch_chr", "row_table": "table.8e75_patch_rows"},
        "overlay_bbc8": {"table_resource": "table.bbc8_y_sequence"},
        "river_aaf2": {"table_resource": "table.aaf2_y_table"},
        "pogie_trigger_aa2b": {"static_packet": [0x0D, 0x10, 0x23]},
        "rug_launch_a845": {"static_palette": [0x0D, 0x25, 0x20]},
    }
    new_script_kinds: set[str] = set()
    replaced_scripts: list[dict[str, Any]] = []
    scenes_with_bank0_draw: set[int] = set()
    new_sprite_sources: list[dict[str, Any]] = []
    for rid, sc in sorted(scenes_by_room.items()):
        stream = sc.get("room_script_stream")
        if not isinstance(stream, dict):
            continue
        for e in stream.get("entries", []):
            shim = int(e["handler_shim_cpu"][1:], 16) if e.get("handler_shim_cpu", "").startswith("$") else -1
            spec = C.SHIM_TABLE.get(shim)
            if spec is None or spec["kind"] == "unmodeled_script_handler":
                continue
            kind = spec["kind"]
            e["kind"] = kind
            e["presentation_only"] = False
            e["semantics"] = spec["note"]
            if kind == "region_screen_shift":
                raw = bytes.fromhex(e.get("parameter_bytes_hex", ""))
                if len(raw) >= 5:
                    e["parameters"] = {
                        "x_min": raw[0] | (raw[1] << 8),
                        "x_max": raw[2] | (raw[3] << 8),
                        "threshold": raw[4],
                    }
            cfg = script_configs.get(kind)
            if cfg is not None:
                e["script_config"] = dict(cfg)
            evs = list(e.get("evidence", []))
            evs.append(f"phase32-35:bank-0 ${shim:04X} disassembly ({kind})")
            e["evidence"] = evs
            new_script_kinds.add(kind)
            scenes_with_bank0_draw.add(rid)
            replaced_scripts.append({"room_id": rid, "order": int(e.get("order", 0)),
                                     "shim": e["handler_shim_cpu"], "kind": kind})
        # clean out_of_scope stream-unmodeled text
        sc["out_of_scope"] = [o for o in sc.get("out_of_scope", [])
                              if "unmodeled_script_handler" not in o and "Stream handlers" not in o]

    # ---- replace unmodeled T02 handlers 1/4/7/11 in scenes ---------------
    new_handler_kinds = {"oscillating_object_h1", "wandering_object_h4",
                         "falling_object_h7", "moving_object_h11"}
    replaced_handlers: list[dict[str, Any]] = []
    scenes_by_room = {int(sc["room_id"]): sc for sc in ir["scenes"] if "room_id" in sc}
    for rid, sc in sorted(scenes_by_room.items()):
        tag = C.EXISTING_TAG_BY_ROOM.get(rid, C.new_tag(rid))
        a_entries = audit_by_room[rid]["t02"]["entries"]
        a_by_idx = {int(e["table_index"]): e for e in a_entries}
        handlers = sc.get("script_handlers", [])
        changed = False
        new_handlers = []
        for h in handlers:
            hi = int(h.get("handler_index", -1))
            if h.get("kind") == "unmodeled_t02_handler" and hi in (1, 4, 7, 11):
                ae = a_by_idx[int(h["entry_index"])]
                desc = C.build_t02_handler_ir(tag, ae, hid=h["id"])
                new_handlers.append(desc)
                replaced_handlers.append({"room_id": rid, "entry_index": int(h["entry_index"]),
                                          "handler_index": hi, "parameter": int(h["parameter"]),
                                          "old_kind": "unmodeled_t02_handler", "new_kind": desc["kind"]})
                changed = True
            else:
                new_handlers.append(h)
        if changed:
            sc["script_handlers"] = new_handlers
            sc["load"]["t02_init_handlers"] = build_init_handlers(new_handlers)
            # update out_of_scope: remove T02 unmodeled note if none remain
            unmodeled = sorted({int(x["handler_index"]) for x in new_handlers
                                if x.get("kind") == "unmodeled_t02_handler"})
            sc["out_of_scope"] = [o for o in sc.get("out_of_scope", [])
                                  if "unmodeled_t02_handler" not in o]
            if unmodeled:
                sc["out_of_scope"].append(
                    f"T02 handlers {unmodeled} remain unmodeled_t02_handler (static semantics only).")
            # note that T02 state init pointer sequencing preserves original quirks
            sc.setdefault("out_of_scope", [])

    # ---- rendering sprite sources for new T02 handlers -------------------
    rd = ir["rendering"]
    existing_src_ids = {s["id"] for s in rd["sprite_sources"]}

    def add_src(src: dict[str, Any]) -> None:
        if src["id"] in existing_src_ids:
            raise SystemExit(f"sprite source id collision {src['id']}")
        rd["sprite_sources"].append(src)
        existing_src_ids.add(src["id"])

    for rid, sc in sorted(scenes_by_room.items()):
        handlers = [h for h in sc.get("script_handlers", []) if h.get("kind") in new_handler_kinds]
        if not handlers:
            continue
        tag = C.EXISTING_TAG_BY_ROOM.get(rid, C.new_tag(rid))
        pal = f"palette.{tag}_sprites"
        scroll = {"scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"}
        if any(h["kind"] == "oscillating_object_h1" for h in handlers):
            s = {"id": f"sprite.t02.{tag}.h1_oscillating", "kind": "t02_h1_group",
                 "scene_ref": sc["id"], "pattern_table": 0, "palette_ref": pal, **scroll}
            add_src(s); new_sprite_sources.append(s)
        for h in handlers:
            if h["kind"] == "wandering_object_h4":
                s = {"id": f"sprite.t02.{tag}.h4_{h['id'].replace('.', '_')}", "kind": "t02_h4_group",
                     "scene_ref": sc["id"], "handler_id": h["id"], "pattern_table": 0,
                     "palette_ref": pal, **scroll}
            elif h["kind"] == "falling_object_h7":
                s = {"id": f"sprite.t02.{tag}.h7_{h['id'].replace('.', '_')}", "kind": "t02_h7_group",
                     "scene_ref": sc["id"], "handler_id": h["id"], "pattern_table": 0,
                     "palette_ref": pal, **scroll}
            elif h["kind"] == "moving_object_h11":
                s = {"id": f"sprite.t02.{tag}.h11_{h['id'].replace('.', '_')}", "kind": "t02_h11_group",
                     "scene_ref": sc["id"], "handler_id": h["id"], "pattern_table": 0,
                     "palette_ref": pal, **scroll}
            else:
                continue
            add_src(s); new_sprite_sources.append(s)

    for rid in sorted(scenes_with_bank0_draw):
        sc = scenes_by_room[rid]
        tag = C.EXISTING_TAG_BY_ROOM.get(rid, C.new_tag(rid))
        pal = f"palette.{tag}_sprites"
        s = {"id": f"sprite.{tag}.bank0_draw", "kind": "bank0_draw_group",
             "scene_ref": sc["id"], "pattern_table": 0, "palette_ref": pal,
             "scroll_left_var": "scroll.left_x", "scroll_left_hi_var": "scroll.left_x_hi"}
        add_src(s); new_sprite_sources.append(s)

    # ---- mark special-entry exit records as modeled-special ---------------
    special_hexes = {f"0x{k:02X}" for k in (0x7A, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F, 0x32, 0x33)}
    special_exit_updates = 0
    for sc in ir["scenes"]:
        el = sc.get("exit_lists")
        if not isinstance(el, dict):
            continue
        for side in ("top", "bottom"):
            for rec in (el.get(side) or {}).get("records", []):
                tgt = int(rec.get("target_room", -1)) & 0xFF
                th = f"0x{tgt:02X}"
                if th in special_hexes:
                    rec["modeled"] = True
                    rec["target_scene"] = None
                    rec["special_entry"] = th
                    rec["load_ticks"] = 13
                    evs = list(rec.get("evidence", []))
                    evs.append(f"phase32-35: special entry {th} stub dispatch modeled")
                    rec["evidence"] = evs
                    special_exit_updates += 1

    # ---- presentation notes / extensions / provenance --------------------
    pres["notes"].append({
        "id": "N3235-01",
        "text": "Phase 32-35 v0.18.0 completes T02 handlers 1 ($929A), 4 ($942F/$9462), 7 ($985F) and "
                "11 ($9D5C/$9DF6) with ROM-derived state, timing, RNG, collision, meter and OAM draw semantics; "
                "the shared T02 state buffer init pointer quirk is preserved ($04E5..)."})
    ir["extensions"]["phase32_35"] = {
        "base_ir_version": "0.17.0", "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.18.0",
        "t02_handlers_completed": [1, 4, 7, 11],
        "t02_new_kinds": ["oscillating_object_h1", "wandering_object_h4",
                          "falling_object_h7", "moving_object_h11"],
        "replaced_t02_handlers": replaced_handlers,
        "new_tables": [t["id"] for t in new_tables],
        "new_sprite_sources": [s["id"] for s in new_sprite_sources],
        "new_script_entry_kinds": sorted(new_script_kinds),
        "replaced_bank0_script_handlers": replaced_scripts,
        "special_exit_records_updated": special_exit_updates,
        "special_entries": [],
        "special_entries": {
            "0x7A": {
                "kind": "checkpoint_respawn", "stub_cpu": "$E190-$E1AD",
                "bank_routine": "bank12:$8001 (arg A=$87)",
                "classification": "implemented_with_classified_screen_residual",
                "semantics": "Restores room from $88 / screen_y from $89 (checkpoint written by bank0 $8B89-$8B8F), "
                             "requests animation state 0, sets spawn adjust flag, then normal room change; bank12 $8001 "
                             "screen body is a ROM-defined transition screen whose visual/state body is classified unresolved.",
                "evidence": ["fixed:$E190-$E1AD", "fixed:$E129/$E11F/$E142", "bank0:$8B89-$8B8F", "bank12:$8001"],
            },
            "0x7B": {
                "kind": "fixed_transition", "stub_cpu": "$E350-$E371",
                "bank_routine": "bank9:$8001",
                "target": {"room_id": 34, "world_x": 0x0416, "screen_y": 0xB0},
                "classification": "implemented_dispatch_with_classified_minigame_body",
                "semantics": "Stub calls bank9 $8001 (result ignored) then sets room 0x22, world_x 0x0416, screen_y 0xB0.",
                "evidence": ["fixed:$E350-$E371", "bank9:$8001"],
            },
            "0x7C": {
                "kind": "result_transition", "stub_cpu": "$E2F6-$E34F",
                "bank_routine": "bank11:$8001",
                "result_paths": {
                    "0": {"room_id": 29, "world_x": 0x06F8, "screen_y": 0x90},
                    "*": {"room_id": 44, "world_x": 0x03E0, "screen_y": 0xA0},
                },
                "default_result": 0,
                "classification": "implemented_dispatch_with_classified_minigame_body",
                "semantics": "Stub passes computed A (0/1/2 from $03CA, screen_y==$FF gate and queue record $25 scan) to "
                             "bank11 $8001; result 0 -> room 0x1D (0x06F8,0x90), nonzero -> room 0x2C (0x03E0,0xA0).",
                "evidence": ["fixed:$E2F6-$E34F", "bank11:$8001"],
            },
            "0x7D": {
                "kind": "result_transition", "stub_cpu": "$E25D-$E2F5",
                "bank_routine": "bank13:$8013 (mine-cart ride)",
                "result_paths": {
                    "0": {"room_id": 46, "world_x": 0x00A2, "screen_y": 0x40},
                    "1": {"room_id": 46, "world_x": 0x05D0, "screen_y": 0x28,
                          "effects": [{"request_anim": 3}]},
                    "2": {"room_id": 18, "world_x": 0x0B10, "screen_y": 0x60,
                          "effects": [{"var": "item.flag_03D7", "value": 2}]},
                    "3": {"room_id": 24, "world_x": 0x07EC, "screen_y": 0x78,
                          "effects": [{"var": "accel", "value": 0}, {"var": "dir.request", "value": 0},
                                      {"var": "dir.active", "value": 0}]},
                    "*": {"room_id": 30, "world_x": 0x0010, "screen_y": 0x1D,
                          "effects": [{"var": "accel", "value": 0x1E}, {"var": "dir.request", "value": 1},
                                      {"var": "dir.active", "value": 1}, {"var": "player.grounded", "value": 0},
                                      {"request_anim": 5}]},
                },
                "default_result": 0,
                "classification": "implemented_stub_dispatch_with_classified_minigame_body",
                "semantics": "Stub calls bank13 $8013 mine-cart mini-game; result 0/1/2/3/default map to rooms "
                             "0x2E/0x2E/0x12/0x18/0x1E with the documented positions/effects.",
                "evidence": ["fixed:$E25D-$E2F5", "bank13:$8013", "phase13:evidence/special_stubs.json"],
            },
            "0x7E": {
                "kind": "result_transition", "stub_cpu": "$E1E7-$E257",
                "bank_routine": "bank14:$8001",
                "result_paths": {
                    "2": {"room_id": 31, "world_x": 0x0032, "screen_y": 0x01,
                          "effects": [{"var": "tmp.c0c5", "value": 0x32}, {"var": "tmp.c0c6", "value": 0}]},
                    "3": {"room_id": 29, "world_x": 0x0014, "screen_y": 0x01,
                          "effects": [{"var": "tmp.c0c5", "value": 0xE5}, {"var": "tmp.c0c6", "value": 0xFF}]},
                    "*": {"room_id": 19, "world_x": 0x0190, "screen_y": 0x50},
                },
                "default_result": 0,
                "classification": "implemented_dispatch_with_classified_minigame_body",
                "semantics": "Stub calls bank14 $8001; result 2 -> room 0x1F (0x0032,1) with $C5/$C6=0x0032; "
                             "result 3 -> room 0x1D (0x0014,1) with $C5/$C6=0xFFE5; otherwise room 0x13 (0x0190,0x50). "
                             "Bank14 $80DD and $8108 expose result 2/3 paths statically.",
                "evidence": ["fixed:$E1E7-$E257", "bank14:$8001", "bank14:$80DD", "bank14:$8108"],
            },
            "0x7F": {
                "kind": "result_transition", "stub_cpu": "$E1AE-$E1E6",
                "bank_routine": "bank10:$8001",
                "result_paths": {
                    "0": {"room_id": 26, "world_x": 0x0474, "screen_y": 0x50},
                    "*": {"room_id": 18, "world_x": 0x0316, "screen_y": 0x80},
                },
                "default_result": 0,
                "classification": "implemented_dispatch_with_classified_minigame_body",
                "semantics": "Stub calls bank10 $8001; result 0 -> room 0x1A (0x0474,0x50), nonzero -> room 0x12 (0x0316,0x80).",
                "evidence": ["fixed:$E1AE-$E1E6", "bank10:$8001"],
            },
            "0x32": {
                "kind": "special_32_rewrite", "stub_cpu": "$8485-$84A3",
                "classification": "implemented",
                "semantics": "Room 0x32 special case: if screen_y<$32 and world_x hi=0 and lo<$C0 then lo=$C0; room becomes 0x18.",
                "evidence": ["bank0:$8485-$84A3"],
            },
            "0x33": {
                "kind": "special_33", "stub_cpu": "$84A5-$84AB / $81C2-$81F4",
                "classification": "implemented",
                "semantics": "Room 0x33 special case: $81C2 sets $03D7=0, world_x=$00A2, screen_y=$40, spawn adjust=1, room=0x2E.",
                "evidence": ["bank0:$84A5-$84AB", "bank0:$81C2-$81F4"],
            },
        },
        "evidence_refs": [
            "output/semantic-model-v2/phase-32-35/audit/t02_handler_analysis.json",
            "bank1:$929A-$9362", "bank1:$942F-$95AD", "bank1:$985F-$9921",
            "bank1:$9D5C-$9F10",
        ],
    }
    ir["provenance"]["phase32_35_evidence_index"] = (
        "output/semantic-model-v2/phase-32-35/evidence/presentation_evidence_index.json")
    ir["provenance"]["reconstruction_method"] = (
        str(ir["provenance"].get("reconstruction_method", ""))
        + " v0.18.0 additive (Phase 32-35): ROM-disassembly reconstruction of T02 handlers 1/4/7/11 "
          "(state, timing, RNG, collision, meter, OAM draw ordering), bank-0 room scripts, special entries "
          "0x7A-0x7F dispatch and dynamic presentation mechanisms."
    ).strip()

    out_ir = PKG / "game_ir.json"
    out_ir.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "out_ir": str(out_ir.relative_to(C.REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": C.sha256_file(out_ir), "ir_bytes": out_ir.stat().st_size,
        "assets_copied": copied, "replaced_handlers": len(replaced_handlers),
        "new_tables": [t["id"] for t in new_tables],
        "new_sprite_sources": len(new_sprite_sources),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
