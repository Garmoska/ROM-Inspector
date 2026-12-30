"""Build the additive Game IR v0.15.0 multi-room presentation reconstruction.

Inputs (read-only):
  * output/semantic-model-v2/phase-16-19/game_ir.json (v0.14.0, immutable)
  * output/semantic-model-v2/phase-16-19/assets/** (byte-identical copy source)
  * input/Fantastic Adventures of Dizzy ... .nes (ROM evidence)

Outputs (additive):
  * output/semantic-model-v2/phase-20-23/game_ir.json (v0.15.0)
  * output/semantic-model-v2/phase-20-23/assets/** (byte-identical v0.14 copy)
  * output/semantic-model-v2/phase-20-23/reconstructed/**.json
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
BASE_IR = REPO_ROOT / "output/semantic-model-v2/phase-16-19/game_ir.json"
BASE_SHA = "1ffadce7071bcb8939e95dfeff05820c6397d88cc34c335aca21ed6b5b11c7c3"
BASE_DIR = BASE_IR.parent
PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    return sha256(path.read_bytes())


def rom_slice(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    base = 16 + bank * 16384
    window = 0xC000 if bank == 15 else 0x8000
    off = base + (cpu - window)
    return rom[off:off + length]


def main() -> int:
    if file_sha(BASE_IR) != BASE_SHA:
        raise SystemExit("authoritative v0.14.0 Game IR hash mismatch; refusing to build")
    rom = (REPO_ROOT / ROM_REL).read_bytes()
    if sha256(rom) != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = json.loads(BASE_IR.read_text(encoding="utf-8"))
    if base_ir["ir_version"] != "0.14.0":
        raise SystemExit("base IR is not v0.14.0")
    base_pres = base_ir["presentation"]

    # ---- copy assets (byte-identical v0.14 asset tree) --------------------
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

    # ---- ROM evidence checks for meter HUD streams ------------------------
    d2f5 = rom_slice(rom, 15, 0xD2F5, 16)
    d305 = rom_slice(rom, 15, 0xD305, 16)
    if d2f5 != bytes([0x01, 0xA7, 0x2E, 0x04, 0xE1, 0xDF, 0xDF, 0xE1,
                      0x01, 0xA7, 0x31, 0x04, 0xE1, 0xDF, 0xDF, 0xF3]):
        raise SystemExit(f"unexpected ROM $D2F5 meter active stream bytes: {d2f5.hex()}")
    if d305 != bytes([0x01, 0xA7, 0x2E, 0x04, 0xED, 0xF1, 0xF1, 0xFE,
                      0x01, 0xA7, 0x31, 0x04, 0xED, 0xF1, 0xF1, 0xFF]):
        raise SystemExit(f"unexpected ROM $D305 meter restore stream bytes: {d305.hex()}")
    f320 = rom_slice(rom, 15, 0xF320, 8)
    if f320 != bytes([0x57, 0x57, 0x58, 0x59, 0x5A, 0x5B, 0x5C, 0x57]):
        raise SystemExit(f"unexpected ROM $F320 meter top tiles: {f320.hex()}")
    f2cd = rom_slice(rom, 15, 0xF2CD, 0x55)
    if not f2cd.startswith(bytes.fromhex("A208A000A95C8532")):
        raise SystemExit("ROM $F2CD signature mismatch")
    c13f = rom_slice(rom, 15, 0xC13F, 0x3C)
    if not c13f.startswith(bytes.fromhex("A900AEF400E04090")):
        raise SystemExit("ROM $C13F signature mismatch")

    # ---- meter HUD presentation model ------------------------------------
    meter_hud = {
        "source": (
            "fixed:$F328-$F373 ($F2CD call at $F370), fixed:$F2CD-$F326 (base OAM slots 2..17 + "
            "$DA5A queue packets $D2F5/$D2FD), fixed:$F3AC/$C042 (timer expiry restore packets "
            "$D305/$D30D + inventory OAM), fixed:$C01A-$C13F (HUD raster OAM dispatch to $C042 or "
            "$C13F), bank0:$84E0-$8515 (room load calls $C042 then $F2CD when $F5 != 0)"
        ),
        "state_vars": {
            "value_var": "meter.value",
            "display_var": "meter.display",
            "timer_var": "meter.timer",
            "mode_var": "player.mode",
        },
        "events": {
            "redraw_event": "meter.hud_redraw",
            "restore_event": "hud.refresh",
            "note": (
                "meter.hud_redraw is emitted by the v0.15 engine wherever the original calls $F2CD "
                "($F328 end for every mode==0 meter_add including the negative clamp branch, and "
                "scene_load_ready when $F5 != 0 emulating bank0 $8515). hud.refresh is the existing "
                "v0.10+ event emitted by $F374/$F3AC when timer reaches 0 and mode==0."
            ),
        },
        "oam": {
            "top_row": {
                "slots": [2, 3, 4, 5, 6, 7, 8, 9],
                "y": 204,
                "x_start": 92,
                "x_step": 8,
                "tiles": [87, 87, 88, 89, 90, 91, 92, 87],
                "attr": 0,
                "source": "fixed:$F2CD-$F30A writes $0200+X/$0220+X top row y=$CC; tiles from $F320,Y; x=$32 from $5C step 8; attr 0",
            },
            "bottom_row": {
                "slots": [10, 11, 12, 13, 14, 15, 16, 17],
                "y": 212,
                "x": 96,
                "tile_first": 93,
                "tile_rest": 86,
                "attr": 0,
                "source": "fixed:$F2CD-$F30C writes bottom row y=$D4 tile #$56 (slot 10 $0229 overwritten to $5D), x=$60; attr 0",
            },
        },
        "animation": {
            "routine": "fixed:$C13F-$C17A (called per frame from $C01A when $F5|$AA != 0)",
            "display_var": "meter.display",
            "frame_var": "frame",
            "top_attr_slots": [3, 4, 5, 6, 7, 8],
            "bottom_x_slots": [11, 12, 13, 14, 15, 16],
            "step": 8,
            "x_base": 104,
            "flash_display_min": 64,
            "flash_frame_mask": 16,
            "flash_attr": 1,
            "note": (
                "Per frame: $32 = display>>1; for slots 11..16: if $32 bit7 set keep, else $32 = ($32-8)&0xFF; "
                "x = ($32+$68)&0xFF; attr = 1 when display>=0x40 and (frame&0x10)!=0 else 0, also written to "
                "top-row attr slots 3..8 via $020E/$0212/.../$0222. Slots 10 and 17 keep their $F2CD values. "
                "FCEUX s6_meter_hud ticks 524..630 and scenario A ticks 1457..1601 match exactly."
            ),
        },
        "vram_updates": {
            "layout": (
                "NMI $DA92 type-1 packets with PPUCTRL vertical increment (+32): PPU addresses $272E and $2731 "
                "= nametable 1 rows 25..28 columns 14 and 17 (mapped to shared HUD tilemap rows 1..4)."
            ),
            "active": [
                {"col": 14, "values": [225, 223, 223, 225], "rom_stream": "$D2F5", "bytes": d2f5[:8].hex()},
                {"col": 17, "values": [225, 223, 223, 243], "rom_stream": "$D2FD", "bytes": d2f5[8:16].hex()},
            ],
            "restore": [
                {"col": 14, "values": [237, 241, 241, 254], "rom_stream": "$D305", "bytes": d305[:8].hex()},
                {"col": 17, "values": [237, 241, 241, 255], "rom_stream": "$D30D", "bytes": d305[8:16].hex()},
            ],
            "note": (
                "Restore column values equal the default tilemap.hud_raster rows 25..28 columns 14/17; "
                "the model uses the default tilemap whenever !meter_active. Packet queued at tick t drains "
                "in the NMI at start of tick t+1 (nametable snapshot alignment t-1; screenshot alignment t)."
            ),
        },
        "evidence": [
            "ROM fixed:$F328-$F373 meter add calls $F2CD before $F374",
            "ROM fixed:$F2CD-$F326 OAM slots 2..17 + $D2F5/$D2FD packets",
            "ROM fixed:$F374 meter_tick timer expiry calls $F3AC ($D305/$D30D + $C042)",
            "ROM fixed:$C01A-$C13F($C042/$C13F) per-frame HUD OAM dispatch and meter animation",
            "ROM bank0:$84E0-$8515 room load calls $C042 then $F2CD if $F5 != 0",
            "FCEUX s6_meter_hud natural Room 0 jump-triggered meter +4 (ticks 524..626)",
            "FCEUX m1_room0e_room0d natural scenario A meter +6/+12/+18 in Room 0x0D (ticks 1457..1572)",
            "FCEUX m2_room0e_meter natural scenario A Room 0x0E meter +20/decay/refresh (ticks 2030..2731)",
        ],
    }

    def patch_from_v14(pid: str) -> dict:
        p = copy.deepcopy(base_pres["door_updates"]["patches"][pid])
        return p

    # ---- shared raster / hud config --------------------------------------
    shared = {
        "schema": "game-ir-presentation/0.15.0",
        "scope": "multi_room",
        "frame_counter": copy.deepcopy(base_pres["frame_counter"]),
        "canvas": copy.deepcopy(base_pres["canvas"]),
        "raster": {
            "loading_color_index": 13,
            "playfield": {
                "canvas_rows": [0, 183],
                "ppu_scanlines": [8, 191],
                "palette_ref": "$room.playfield_palette_ref",
                "sprite_palette_ref": "$room.sprite_palette_ref",
                "scroll": "camera",
                "note": (
                    "NMI $D43E sets $3F00=RAM $DB (room backdrop) and playfield colours 1..15 come from "
                    "palette.<room>_bg[1:16] (RAM $DC-$EA); scroll is the existing IR scroll stream."
                ),
            },
            "transition_scanline": {
                "ppu_scanline": 192,
                "canvas_row": 184,
                "background": {
                    "tile": 210,
                    "nametable_row": 24,
                    "coarse_x": 0,
                    "palette_index": 0,
                    "color_source": "playfield_palette_palette0_color3",
                    "x_start": 1,
                    "x_end": 7,
                },
                "sprite0_pixel": {"x": 0, "color_index": 13},
                "backdrop_from": "$room.playfield_backdrop_color",
                "dot_timing_note": (
                    "Same bank8 $80E7/$80FF sprite-0 wait and mid-scanline $2001=0 in every room. "
                    "Pre-blank background colour is palette0 colour3 (Room 0 $06; Rooms 0x0E/0x0D/0x0F $0D) "
                    "and backdrop is RAM $DB (Room 0 $0D; other supported rooms $2C). Observed pre-blank "
                    "extent spans 0..7 px across frames (FCEUX s6/m1/m2/m3); nominal 7 px x=1..7 modelled; "
                    "sub-scanline CPU/PPU dot phase is a classified non-mandatory timing difference."
                ),
            },
            "forced_blank": [
                {"ppu_scanlines": [193, 194], "color_from": "room_playfield_backdrop",
                 "note": "before bank8 $813A $3F00=$0D write lands: PPU outputs current backdrop RAM $DB"},
                {"ppu_scanlines": [195, 196], "color_index": 13,
                 "note": "after $3F00=$0D HUD palette write"},
                {"ppu_scanlines": [229, 239], "color_index": 13,
                 "note": "bank8 $81E5/$82A1 forced blank after HUD window"},
            ],
            "hud_window": {
                "ppu_scanlines": [197, 228],
                "canvas_rows": [189, 220],
                "tilemap_ref": "tilemap.hud_raster",
                "source_tilemap_rows": [1, 4],
                "palette_ref": "palette.hud_raster",
                "nametable_base": 3,
                "coarse_y_preset": 25,
                "mirroring": "vertical",
                "ppu_ctrl": 147,
                "ppu_mask_bg_only": 8,
                "ppu_mask_full": 30,
                "ppu_mask_sprites_off": 14,
                "left_column_clip": {"ppu_scanlines": [197, 204], "x_pixels": [0, 7], "color_index": 13},
                "note": "Shared bank8 $817B-$819F HUD raster window used in every gameplay room.",
            },
            "hud_sprite_window": {
                "ppu_scanlines": [205, 220],
                "ppu_mask": 30,
                "behind_background_from": "attr_bit5",
                "left_column_clip_scanlines": [197, 204],
                "note": "$81B4 sets $2001=$1E at ~scanline 205, $81DB $2001=$0E at ~scanline 220; sprite priority follows OAM attr bit5.",
            },
            "sprite0": {
                "oam_slot": 0,
                "oam_record": [191, 0, 0, 0],
                "hit_scanline": 192,
                "note": "Shared sprite-0 marker in OAM slot 0; bank8 $80E7 BIT $2002/BVC waits for hit flag.",
            },
            "palette_state": {
                "hud_palette_writes": copy.deepcopy(base_pres["raster"]["palette_state"]["hud_palette_writes"]),
                "restore_rule": {
                    "hud_restore_palette_ref": "$room.hud_restore_palette_ref",
                    "writes_3f00_color": 13,
                    "writes_3f01_3f0f_from": "room.hud_restore_palette_ref[1:16]",
                    "source": "bank8:$8200-$8291 writes $3F00=$0D then 15 bytes from RAM $DC-$EA",
                },
                "playfield_palette_rule": {
                    "backdrop_color_from": "$room.playfield_backdrop_color",
                    "colors_1_15_from": "room.playfield_palette_ref[1:16]",
                    "source": "fixed:$D43E NMI writes $3F00=RAM $DB; RAM $DC-$EA holds palette bytes 1..15",
                },
                "room_runtime_playfield_palettes": {
                    "0": [13, 44, 22, 6, 13, 32, 41, 6, 13, 6, 22, 38, 13, 6, 29, 16],
                    "14": [44, 25, 41, 13, 13, 39, 38, 13, 13, 22, 38, 13, 13, 25, 22, 13],
                    "13": [44, 25, 41, 13, 13, 39, 38, 13, 13, 22, 38, 13, 13, 25, 22, 13],
                    "15": [44, 25, 41, 13, 13, 39, 21, 13, 13, 22, 38, 13, 13, 25, 22, 13],
                },
                "sprite_palette_rule": (
                    "Room 0: NMI queue packet at $3F19-$3F1F (7 bytes 0D 10 15 0D 0D 26 36) queued every "
                    "frame by the Room 0 room-ready script entry bank0:$BDE3 (packet $BDD9, $074B=0) -> "
                    "palette.room0_sprites_nmi. Rooms 0x0E/0x0D/0x0F: static sprite palettes loaded by "
                    "$C19F; FCEUX reference palette snapshots match palette.room0e/room13/room15_sprites."
                ),
                "nmi_sprite_palette_write": copy.deepcopy(base_pres["raster"]["palette_state"]["nmi_sprite_palette_write"]),
                "ppu_write_timeline": copy.deepcopy(base_pres["raster"]["palette_state"]["ppu_write_timeline"]),
            },
        },
        "hud": {
            "tilemap_ref": "tilemap.hud_raster",
            "visible_tilemap_rows": [1, 4],
            "palette_ref": "palette.hud_raster",
            "overlay_source": "rendering.hud_overlays",
            "oam_overlay": copy.deepcopy(base_pres["hud"]["oam_overlay"]),
        },
        "meter_hud": meter_hud,
        "auxiliary_objects": {
            "meter_bonus_room0": copy.deepcopy(base_pres.get("auxiliary_objects", {}).get("meter_bonus_room0", {})),
        },
        "evidence": [
            "ROM bank8:$80E7-$82A7 shared HUD raster routine",
            "ROM fixed:$C01A-$C13F HUD OAM dispatch/inventory/meter animation",
            "ROM fixed:$F2CD-$F373 meter HUD state + OAM/VRAM packets",
            "ROM fixed:$F515-$F598 priority table builder from room block map window",
            "ROM bank8:$B8A3-$B8D3 / $B8F3-$B900 OAM priority pass",
            "ROM bank3:$B8ED-$BA31 celebration popup draw",
            "ROM bank0:$84E0-$8515 room load palette/OAM/meter redraw sequence",
            "FCEUX Phase 20-23 natural captures: s0-s6, m1, m2, m3",
            "FCEUX Phase 16-19 captures (historical comparison) s0-s5",
        ],
        "notes": [
            {"id": "N2023-01", "text": "Backdrop $DB for Rooms 0x0E/0x0D/0x0F is 0x2C (teal); static palette.<room>_bg color 0 is the HUD-restore $3F00 value 0x0D. Playfield palette substitutes $DB at colour 0."},
            {"id": "N2023-02", "text": "Meter HUD ($F2CD/$F328) is reconstructed for all supported rooms as a shared presentation state machine driven by meter.hud_redraw / hud.refresh events; validated against natural Room 0 (s6) and Room 0x0D/0x0E (m1/m2) scenarios."},
            {"id": "N2023-03", "text": "OAM priority pass $B8A3 (Rooms 0x0E/0x0D) and Room 0x0F uses threshold 208/208/214 and stream order 8/7/1 from each scene room_script_stream; the 72-byte $052F table is the 9x6 block-map window starting at map_col-8."},
            {"id": "N2023-04", "text": "The $FC11 celebration popup draw ($B8ED-$BA31) is included as rendering source sprite.fc11_popup from the IR fc11_tick config/vars; it is a global presentation effect, not gameplay semantics."},
            {"id": "N2023-05", "text": "Rooms 0x11/0x2D/0x2E/0x2F remain in the IR/engine (v0.13/v0.14 compatibility) but are outside the Phase 20-23 multi-room presentation scope; the prototype cannot reach them through modeled transitions from Room 0."},
        ],
    }

    rooms = {
        "0": {
            "room_id": 0,
            "scene_id": "room_0",
            "tilemap_ref": "tilemap.room0",
            "playfield_palette_ref": "palette.room0_bg",
            "playfield_backdrop_color": 13,
            "sprite_palette_ref": "palette.room0_sprites_nmi",
            "hud_restore_palette_ref": "palette.room0_bg",
            "dynamic_background": {
                "kind": "deferred_patch_queue",
                "queue_rule": base_pres["door_updates"]["queue"]["drain_rule"],
                "initial_pending": copy.deepcopy(base_pres["door_updates"]["queue"]["initial_pending"]),
                "patches": {
                    "44": patch_from_v14("44"),
                    "52": patch_from_v14("52"),
                },
                "note": base_pres["door_updates"]["queue"]["note"],
            },
            "evidence": [
                "FCEUX s0-s5 Room 0 reference captures + Phase 16-19 preserved evidence",
                "FCEUX s6_meter_hud natural meter +4 validation",
            ],
            "notes": "Room 0 keeps the exact Phase 16-19 reconstruction (HUD raster, HUD OAM, door patches, $F4E1 auxiliary objects) and adds the shared meter HUD state machine.",
        },
        "14": {
            "room_id": 14,
            "scene_id": "room_0e",
            "tilemap_ref": "tilemap.room0e",
            "playfield_palette_ref": "palette.room0e_bg",
            "playfield_backdrop_color": 44,
            "sprite_palette_ref": "palette.room0e_sprites",
            "hud_restore_palette_ref": "palette.room0e_bg",
            "block_map_ref": "raw.room0e_map",
            "width_blocks": 78,
            "priority_pass": {
                "kind": "oam_priority_pass",
                "threshold": 208,
                "stream_order": 8,
                "rom_handler": "bank8:$B8A3 (called $F4B8, stream entry order 8, parameter $D0=208)",
                "note": "OAM priority bit5 set when table value < threshold and attr bit4 clear.",
            },
            "region_effect": {
                "rom_routine": "bank0:$AE0B-$AEEB (room_0e room_script_stream order 6 region_meter_effect)",
                "timer_var": "script.ae0b_timer",
                "frame_var": "frame",
                "player_world_x_var": "player.world_x",
                "player_screen_y_var": "player.screen_y",
                "meter_mode_var": "player.mode",
                "left_x_var": "scroll.left_x",
                "left_x_hi_var": "scroll.left_x_hi",
                "overlap_center_x": 1300,
                "overlap_center_y": 176,
                "overlap_half_w": 40,
                "overlap_half_h": 40,
                "hazard_dx_lt": 3,
                "offset_span": 30,
                "descriptor_ref": "metasprite.descriptors_E383",
                "metasprite_index_idle": 116,
                "metasprite_index_timer": 120,
                "metasprite_world_x": 1308,
                "frame_index_base": 116,
                "frame_shift": 3,
                "frame_mask": 3,
                "chain_world_x": 1304,
                "chain_tile": 174,
                "chain_attr": 34,
                "chain_y_delta": 236,
                "chain_y_step": -8,
                "chain_y_min": 119,
                "sprite_source": "sprite.room0e.region_effect",
                "evidence": [
                    "bank0:$AE0B-$AE2A index/timer selection ($0748, $48>>3&3 + $74)",
                    "bank0:$AE2B-$AE72 F84C overlap and dx<3/$60 meter hazard / $35 offset",
                    "bank0:$AE96-$AEA5 Y anchor $8F + ($0748? -4) + $35",
                    "bank0:$AEB6-$AEBA JSR $D63E metasprite draw index $34 at world x $051C",
                    "bank0:$AEBD-$AEE9 $D7BF vertical tile $AE attr $22 chain at world x $0518",
                ],
            },
            "evidence": [
                "FCEUX m1_room0e_room0d / m2_room0e_meter / m3_room0f_lift reference captures",
                "palette snapshot pal_1586: bg 0D 19 29 0D ... / sprites static room0e_sprites; RAM $DB=2C",
                "room_0e room_script_stream entry order 8 oam_priority_pass priority_threshold 208",
                "bank0:$AE0B-$AEEB region effect sprites validated against FCEUX OAM (m2 tick1900 records 175-177/174)",
            ],
        },
        "13": {
            "room_id": 13,
            "scene_id": "room_13",
            "tilemap_ref": "tilemap.room13",
            "playfield_palette_ref": "palette.room13_bg",
            "playfield_backdrop_color": 44,
            "sprite_palette_ref": "palette.room13_sprites",
            "hud_restore_palette_ref": "palette.room13_bg",
            "block_map_ref": "raw.room13_map",
            "width_blocks": 69,
            "priority_pass": {
                "kind": "oam_priority_pass",
                "threshold": 208,
                "stream_order": 7,
                "rom_handler": "bank8:$B8A3 (called $F4B8, stream entry order 7, parameter $D0=208)",
                "note": "OAM priority bit5 set when table value < threshold and attr bit4 clear.",
            },
            "evidence": [
                "FCEUX m1_room0e_room0d Room 0x0D checkpoints (ticks 1081..1624) incl. meter +6/+12/+18",
                "room_13 room_script_stream entry order 7 oam_priority_pass priority_threshold 208",
                "palette.room13_bg / palette.room13_sprites match FCEUX ref snapshot palette",
            ],
        },
        "15": {
            "room_id": 15,
            "scene_id": "room_15",
            "tilemap_ref": "tilemap.room15",
            "playfield_palette_ref": "palette.room15_bg",
            "playfield_backdrop_color": 44,
            "sprite_palette_ref": "palette.room15_sprites",
            "hud_restore_palette_ref": "palette.room15_bg",
            "block_map_ref": "raw.room15_map",
            "width_blocks": 85,
            "priority_pass": {
                "kind": "oam_priority_pass",
                "threshold": 214,
                "stream_order": 1,
                "rom_handler": "bank8:$B8A3 (called $F4B8, stream entry order 1, parameter $D6=214)",
                "note": "Runs before meter_bonus/lift stream entries, so those later sprites keep their original attrs.",
            },
            "evidence": [
                "FCEUX m3_room0f_lift Room 0x0F checkpoints (ticks 944..1895): entry, hidden secret, T13 record 59 pickup, lift item use/ride",
                "room_15 room_script_stream entry order 1 oam_priority_pass priority_threshold 214",
                "palette snapshot frame 3705 + RAM $DB=2C",
            ],
        },
    }
    shared["rooms"] = rooms

    # ---- IR evolution -----------------------------------------------------
    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.15.0"
    ir["presentation"] = shared
    src_extra_path = BASE_DIR / "assets/raw"
    for rid_name in ("room0", "room0e", "room13", "room15", "room11", "room2d", "room2e", "room2f"):
        rel = f"assets/raw/{rid_name}_map.bin"
        p = PKG / rel
        if not p.is_file():
            raise SystemExit(f"missing raw map asset {rel}")
        entry = {
            "id": f"raw.{rid_name}_map",
            "type": "room_block_map",
            "path": rel,
            "format": "u8_block_grid_row_major_width_tiles_div_4_x_6",
            "sha256": file_sha(p),
            "byte_length": p.stat().st_size,
            "evidence": [f"phase7:room_headers/aux_pointer room {rid_name}", f"raw:{rid_name}_map.bin"],
        }
        if not any(f.get("id") == entry["id"] for f in ir["resources"]["files"]):
            ir["resources"]["files"].append(entry)
    # celebration popup sprite source (global)
    popup_src = {
        "id": "sprite.fc11_popup",
        "kind": "celebration_popup",
        "pattern_table": 0,
        "palette_ref": "$scene.sprites",
        "note": (
            "Global $FC11 bank-3 $B8ED-$BA31 celebration popup sprites drawn at the even-frame pre-T02 "
            "or odd-frame post-script position; records derived from the IR fc11_tick config and "
            "secret.popup_* state variables."
        ),
    }
    if not any(s.get("id") == popup_src["id"] for s in ir["rendering"]["sprite_sources"]):
        ir["rendering"]["sprite_sources"].append(popup_src)
    region_src = {
        "id": "sprite.room0e.region_effect",
        "kind": "region_effect_metasprite",
        "scene_ref": "room_0e",
        "pattern_table": 0,
        "palette_ref": "palette.room0e_sprites",
        "note": (
            "Bank0 $AE0B-$AEEB room-0x0E region effect sprites: $D63E metasprite at world x $051C "
            "and $D7BF vertical tile $AE chain at world x $0518 (composed by the v0.15 OAM composer)."
        ),
    }
    if not any(s.get("id") == region_src["id"] for s in ir["rendering"]["sprite_sources"]):
        ir["rendering"]["sprite_sources"].append(region_src)
    # scene_load_ready presentation event fields
    stepped = False
    for proc in ir["behaviors"]["procedures"].values():
        for step in proc.get("steps", []):
            if not isinstance(step, dict):
                continue
            then = step.get("then")
            if isinstance(then, list):
                for ins in then:
                    if isinstance(ins, dict) and ins.get("op") == "scene_load_ready":
                        ins["emit_event"] = "scene.room_loaded"
                        ins["room_id_var"] = "scene.room_id"
                        ins["meter_timer_var"] = "meter.timer"
                        ins["meter_redraw_event"] = "meter.hud_redraw"
                        stepped = True
    if not stepped:
        raise SystemExit("scene_load_ready instruction not found")
    ir["extensions"]["phase20_23"] = {
        "base_ir_version": "0.14.0",
        "base_ir_sha256": BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.15.0",
        "supported_rooms": [
            {"room_id": 0, "scene_id": "room_0", "name": "Dizzy's house (starting room)"},
            {"room_id": 14, "scene_id": "room_0e", "name": "Room 0x0E (house exit room)"},
            {"room_id": 13, "scene_id": "room_13", "name": "Room 0x0D: forest"},
            {"room_id": 15, "scene_id": "room_15", "name": "Room 0x0F: long hillside room"},
        ],
        "new_resources": [
            {"id": f"raw.{n}_map", "path": f"assets/raw/{n}_map.bin", "sha256": file_sha(dst_assets / f"raw/{n}_map.bin")}
            for n in ("room0", "room0e", "room13", "room15", "room11", "room2d", "room2e", "room2f")
        ],
        "new_sprite_sources": ["sprite.fc11_popup", "sprite.room0e.region_effect"],
        "new_events": ["meter.hud_redraw", "scene.room_loaded"],
        "new_behavior_fields": ["scene_load_ready.{emit_event,room_id_var,meter_timer_var,meter_redraw_event}"],
        "resolved_items": [
            {"id": "P2023-01", "summary": "Real-window Room 0 end-to-end key/HUD/door/transition flow automated through genuine OS keyboard events (adaptive state-log driven)."},
            {"id": "P2023-02", "summary": "Meter HUD ($F2CD/$F328/$F3AC) reconstructed and validated naturally in Room 0 (s6), Room 0x0D and Room 0x0E (m1/m2)."},
            {"id": "P2023-03", "summary": "Scanline-192 transition difference root-caused to CPU/PPU sprite-0 polling dot phase and documented as classified timing approximation."},
            {"id": "P2023-04", "summary": "Additional rooms 0x0E/0x0D/0x0F reconstructed with shared raster/HUD/OAM infrastructure plus room data (backdrop, palettes, priority pass, dynamic meter and popup)."},
            {"id": "P2023-05", "summary": "Multi-room presentation architecture with room-specific declarative data and version-aware schema/loader; v0.13/v0.14 remain independently usable."},
        ],
        "unresolved_items": [
            {"id": "P2023-U01", "classification": "NON_MANDATORY_TIMING_DIFFERENCE", "description": "Scanline-192 pre-blank background extent 0..7 px depends on CPU/PPU sprite-0 hit dot phase; nominal 7 px modelled per room colours."},
            {"id": "P2023-U02", "classification": "UNVALIDATED_STATIC_PATH", "description": "Meter HUD redraw on room load with $F5!=0 (bank0 $84D4/$8515) is reconstructed from code but not exercised by a natural capture; controlled/natural scenario search documented."},
            {"id": "P2023-U03", "classification": "UNVALIDATED_STATIC_PATH", "description": "Meter animation attr flash path display>=0x40 and frame&0x10 (fixed $C13F) is decoded from ROM and implemented but not naturally reached (max natural display 20)."},
            {"id": "P2023-U04", "classification": "OUT_OF_SCOPE", "description": "Rooms 0x11/0x2D/0x2E/0x2F presentation remains v0.13 legacy; unreachable from modeled transitions of supported rooms."},
            {"id": "P2023-U05", "classification": "UNRESOLVED_DYNAMIC_BACKGROUND", "description": "Dynamic background tile updates for non-Room-0 item handlers / bridge / plank scripts are represented only where configured (Room 0 door patches); none occur in the validated natural scenarios of the three added rooms."},
            {"id": "P2023-U06", "classification": "PRESENTATION_DIFFERENCE", "description": "Legend/ambient/decoration sprites not present in semantic OAM remain omitted only where not observed in validated scenarios; popup ($FC11), OAM priority pass and room sprites were reconstructed and validated."},
        ],
        "preserved_base": {
            "v0_13_sha256": "5e175b29fcefe04f3ee19ebd41e9e54317c403f9d1b4813aec1af444b6c1960c",
            "v0_14_sha256": BASE_SHA,
        },
        "evidence_index": "output/semantic-model-v2/phase-20-23/evidence/presentation_evidence_index.json",
    }
    ir["provenance"]["phase20_23_evidence_index"] = "output/semantic-model-v2/phase-20-23/evidence/presentation_evidence_index.json"
    ir["provenance"]["reconstruction_method"] = (
        str(ir["provenance"].get("reconstruction_method", ""))
        + " v0.15.0 additive (Phase 20-23): multi-room presentation model for Rooms 0x00/0x0E/0x0D/0x0F "
          "(shared HUD raster/meter/popup/OAM priority infrastructure + declarative room data); gameplay "
          "semantics unchanged (v0.14.0 behaviour preserved, presentation-only events/fields added)."
    ).strip()
    ir["unresolved"] = list(ir.get("unresolved", [])) + [
        {
            "id": "P2023-U01",
            "description": "Scanline 192 pre-blank background extent varies 0..7 px with CPU/PPU sprite-0 hit dot phase; nominal 7 px modelled with per-room colours.",
            "classification": "PRESENTATION_DIFFERENCE",
            "impact": "At most 7 pixels on canvas row 184 in some frames.",
            "runtime_verified": True,
        },
        {
            "id": "P2023-U02",
            "description": "Meter HUD redraw on room load ($8515 $F2CD when $F5!=0) and attr flash (display>=0x40) are decoded from ROM but not naturally exercised in validated scenarios.",
            "classification": "STATIC_ONLY",
            "impact": "Presentation code paths implemented from disassembly; natural capture coverage limited to display 1..20 and room-load timer==0.",
            "runtime_verified": False,
        },
    ]

    out_ir = PKG / "game_ir.json"
    out_ir.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---- standalone reconstructed artifacts -------------------------------
    rec = PKG / "reconstructed"
    for sub in ("meter_hud", "presentation", "rooms"):
        (rec / sub).mkdir(parents=True, exist_ok=True)
    (rec / "presentation/multi_room_presentation.json").write_text(json.dumps({
        "schema": "rom-inspector-phase20-23-multi-room-presentation/1",
        "presentation_schema": shared["schema"],
        "shared_raster_hud": {
            "canvas": shared["canvas"],
            "frame_counter": shared["frame_counter"],
            "raster": shared["raster"],
            "hud": shared["hud"],
        },
        "rooms": rooms,
        "notes": shared["notes"],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (rec / "meter_hud/meter_hud.json").write_text(json.dumps({
        "schema": "rom-inspector-phase20-23-meter-hud/1",
        **meter_hud,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for rid_key, room_cfg in rooms.items():
        (rec / f"rooms/room_{rid_key}.json").write_text(json.dumps({
            "schema": "rom-inspector-phase20-23-room-presentation/1",
            "room": room_cfg,
            "shared": {"raster_ref": "reconstructed/presentation/multi_room_presentation.json",
                       "meter_hud_ref": "reconstructed/meter_hud/meter_hud.json"},
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (rec / "presentation/priority_pass.json").write_text(json.dumps({
        "schema": "rom-inspector-phase20-23-oam-priority-pass/1",
        "rom": {
            "normal": "bank8:$B8A3-$B8D0 handler $F4B8/$F4BE: threshold $34 from stream byte; $33=$11&$1F; X=$48..$15; table index from (x+fine)&0xE0 | $C200[y] (y>>3) -> ROR/LSR; sets bit5 if table value < threshold and attr bit4 (BIT $B903=0x10) clear",
            "alt": "bank8:$B8D3-$B900 called by $F4DB: sets bit5 if table value >= threshold and attr bit4 clear",
            "table_builder": "fixed:$F515-$F558: 9 columns x 6 rows block map window at map_col-8..map_col (stride width_blocks), stored at $052F col*8+row; rows 6-7 zero",
        },
        "rooms": {k: v.get("priority_pass") for k, v in rooms.items() if v.get("priority_pass")},
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(json.dumps({
        "out_ir": str(out_ir.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": file_sha(out_ir),
        "ir_bytes": out_ir.stat().st_size,
        "assets_copied": copied,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
