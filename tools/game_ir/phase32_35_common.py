"""Phase 32-35 shared constants / ROM extraction helpers (additive over Phase 28-31).

Used by the audit builder, the additive Game IR v0.17.0 builder, the static
presentation validator and the preservation/determinism tools.  Nothing here is
imported by the runtime.
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rom_inspector import (  # noqa: E402
    chr_operation_discovery as od,
    chr_ram_scenarios as sc,
    room_architecture as ra,
    room_extraction as rx,
)

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-32-35"
BASE_DIR = REPO_ROOT / "output/semantic-model-v2/phase-28-31"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609"
PHASE7_INV = REPO_ROOT / "output/semantic-model-v2/phase-7/room_descriptor_inventory.json"
PHASE13A_EV = REPO_ROOT / "output/semantic-model-v2/phase-13a/evidence"

# Existing reconstructed rooms/scenes (v0.16.0 baseline, preserved unchanged).
EXISTING_ROOMS = {0, 13, 14, 15, 17, 45, 46, 47}
EXISTING_SCENE_BY_ROOM = {0: "room_0", 13: "room_13", 14: "room_0e", 15: "room_15",
                          17: "room_11", 45: "room_2d", 46: "room_2e", 47: "room_2f"}
EXISTING_TAG_BY_ROOM = {0: "room0", 13: "room13", 14: "room0e", 15: "room15",
                        17: "room11", 45: "room2d", 46: "room2e", 47: "room2f"}
NEW_ROOMS = [r for r in range(50) if r not in EXISTING_ROOMS]


def new_scene_id(room_id: int) -> str:
    """Deterministic non-colliding scene id for a new room.

    Historical scene ids use a mix of decimal and hex spellings (room_13 is
    decimal 13 = 0x0D; room_11 is hex 0x11 = decimal 17), so new scenes use
    an unambiguous ``r<hex>`` id.
    """
    sid = f"r{room_id:02x}"
    if sid in EXISTING_SCENE_BY_ROOM.values():
        raise SystemExit(f"scene id collision {sid}")
    return sid


def new_tag(room_id: int) -> str:
    return f"r{room_id:02x}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def rom_slice(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    base = 16 + bank * 16384
    win = 0xC000 if bank == 15 else 0x8000
    start = base + (cpu - win)
    return rom[start:start + length]


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any, *, sort_keys: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# ROM stream shim table (all shims observed across the 50 ordinary room streams)
# ---------------------------------------------------------------------------
# category:
#   modeled      - engine/IR executes the handler semantics (kind in engine)
#   presentation - visual-only; declared with an IR kind using existing config
#   unmodeled    - gameplay state not reconstructed (declared unmodeled_script_handler)
# Fields: kind, params, category, handler_cpu, handler_bank, note
SHIM_TABLE: dict[int, dict[str, Any]] = {
    0xF4E1: {"kind": "meter_bonus_object", "params": 3, "category": "modeled",
             "handler_cpu": 0x87E4, "handler_bank": 0, "note": "$F4E1 reads 3 param bytes (world_x LE, screen_y); $87E4 meter bonus object"},
    0x8966: {"kind": "t13_slot_scan", "params": 0, "category": "modeled",
             "handler_cpu": 0x8966, "handler_bank": 0, "note": "$8966 T13 slot setup/scan"},
    0xB88B: {"kind": "ambient_b8c5", "params": 0, "category": "modeled",
             "handler_cpu": 0xB88B, "handler_bank": 0, "note": "$B88B -> $B8C5 ambient effect logic"},
    0x9390: {"kind": "ambient_overlap_cooldown", "params": 0, "category": "modeled",
             "handler_cpu": 0x9390, "handler_bank": 0, "note": "$9390 ambient overlap cooldown + SFX 6"},
    0xAE0B: {"kind": "region_meter_effect", "params": 0, "category": "modeled",
             "handler_cpu": 0xAE0B, "handler_bank": 0, "note": "$AE0B-$AEA0 fixed room-0x0E region effect"},
    0xF4B8: {"kind": "oam_priority_pass", "params": 1, "category": "modeled",
             "handler_cpu": 0xB8A3, "handler_bank": 8, "note": "$F4B8 1 param -> bank8 $B8A3 OAM priority pass"},
    0xF4DB: {"kind": "oam_priority_pass_alt", "params": 1, "category": "modeled",
             "handler_cpu": 0xB8D3, "handler_bank": 8, "note": "$F4DB 1 param -> bank8 $B8D3 alt priority pass"},
    0xBDE3: {"kind": "room_ready_banner", "params": 0, "category": "presentation",
             "handler_cpu": 0xBDE3, "handler_bank": 0, "note": "$BDE3 room-ready banner overlay"},
    0x9DDC: {"kind": "vertical_lift_object", "params": 0, "category": "modeled",
             "handler_cpu": 0x9DDC, "handler_bank": 0, "note": "$9DDC-$9FED vertical lift object"},
    0xF9DE: {"kind": "ambient_bank14_effect", "params": 0, "category": "modeled",
             "handler_cpu": 0xBEE1, "handler_bank": 14, "note": "$F9DE -> bank14 $BEE1 ambient effect"},
    0xF9E6: {"kind": "ambient_bank14_effect_bed4", "params": 0, "category": "modeled",
             "handler_cpu": 0xBED4, "handler_bank": 14, "note": "$F9E6 -> bank14 $BED4 ambient effect"},
    0xF9D6: {"kind": "ambient_bank14_effect_befc", "params": 0, "category": "modeled",
             "handler_cpu": 0xBEFC, "handler_bank": 14, "note": "$F9D6 -> bank14 $BEFC ambient effect"},
    0x99FD: {"kind": "secret_trigger_99fd", "params": 0, "category": "modeled",
             "handler_cpu": 0x99FD, "handler_bank": 0, "note": "$99FD secret trigger"},
    0xB036: {"kind": "region_damage_effect", "params": 0, "category": "modeled",
             "handler_cpu": 0xB036, "handler_bank": 0, "note": "$B036 region effect"},
    0x87A5: {"kind": "region_decor_b1", "params": 0, "category": "modeled",
             "handler_cpu": 0x87A5, "handler_bank": 0, "note": "$87A5 region selector $B1 (0x98/0xC8)"},
    0x87C7: {"kind": "region_decor_b1", "params": 0, "category": "modeled",
             "handler_cpu": 0x87C7, "handler_bank": 0, "note": "$87C7 region selector $B1 (0x04/0x4E/0xC8)"},
    0x8795: {"kind": "region_decor_b1", "params": 0, "category": "modeled",
             "handler_cpu": 0x8795, "handler_bank": 0, "note": "$8795 constant selector $B1=0x88"},
    0x8799: {"kind": "region_decor_b1", "params": 0, "category": "modeled",
             "handler_cpu": 0x8799, "handler_bank": 0, "note": "$8799 constant selector $B1=0x8A"},
    0x87A0: {"kind": "region_decor_b1", "params": 0, "category": "modeled",
             "handler_cpu": 0x87A0, "handler_bank": 0, "note": "$87A0 constant selector $B1=0x04"},
    0x95DA: {"kind": "bridge_animation", "params": 0, "category": "modeled",
             "handler_cpu": 0x95DA, "handler_bank": 0, "note": "$95DA bridge animation"},
    0x99A2: {"kind": "mine_cart_trigger", "params": 0, "category": "modeled",
             "handler_cpu": 0x99A2, "handler_bank": 0, "note": "$99A2 mine cart trigger"},
    0x9D1B: {"kind": "dynamite_blast_sequence", "params": 0, "category": "modeled",
             "handler_cpu": 0x9D1B, "handler_bank": 0, "note": "$9D1B dynamite blast sequence"},
    0xFC2B: {"kind": "bank8_scratch_particles", "params": 0, "category": "modeled",
             "handler_cpu": 0xB9FA, "handler_bank": 8, "note": "$FC2B -> bank8 $B9FA scratch particles"},
    0xB252: {"kind": "bonus_entity_group_room11", "params": 0, "category": "modeled",
             "handler_cpu": 0xB252, "handler_bank": 0, "note": "$B252-$B33F bonus entity group"},
    0xB129: {"kind": "bonus_entity_group_room2f", "params": 0, "category": "modeled",
             "handler_cpu": 0xB129, "handler_bank": 0, "note": "$B129-$B24F bonus entity group"},
    0xBAFC: {"kind": "control_machine_draw", "params": 0, "category": "presentation",
             "handler_cpu": 0xBAFC, "handler_bank": 0, "note": "$BAFC control machine draw (presentation-only semantics)"},
    0xB43F: {"kind": "dragon_egg_lair_effect", "params": 0, "category": "modeled",
             "handler_cpu": 0xB43F, "handler_bank": 0, "note": "$B43F dragon egg lair effect"},
    0xA30D: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA30D, "handler_bank": 0, "note": "decor CHR animation B2=0x1F table $A3C6"},
    0xA2F9: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA2F9, "handler_bank": 0, "note": "decor CHR animation B2=0x17 table $A456"},
    0xA2CC: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA2CC, "handler_bank": 0, "note": "decor CHR animation B2=0x17 table $A486"},
    0xA2DB: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA2DB, "handler_bank": 0, "note": "decor CHR animation B2=0x59 table $A426"},
    0xA2EA: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA2EA, "handler_bank": 0, "note": "decor CHR animation B2=0x0C table $A3F6"},
    0xA308: {"kind": "decor_animation", "params": 0, "category": "presentation",
             "handler_cpu": 0xA308, "handler_bank": 0, "note": "decor CHR animation B2=0xAA table $A3C6"},
    0xA970: {"kind": "screen_y_clamp", "params": 0, "category": "modeled",
             "handler_cpu": 0xA970, "handler_bank": 0, "note": "$A970: world_x_hi==4 && world_x>=0x041A -> screen_y=0x0A"},
    0xA983: {"kind": "screen_y_clamp", "params": 0, "category": "modeled",
             "handler_cpu": 0xA983, "handler_bank": 0, "note": "$A983: world_x_hi==9 && world_x>=0x09E0 -> screen_y=0x0A"},
    0x9AEB: {"kind": "presentation_only", "params": 0, "category": "presentation",
             "handler_cpu": 0x9AEB, "handler_bank": 0, "note": "$9AEB draw via $9B17 (presentation)"},
    0xAC6B: {"kind": "presentation_only", "params": 0, "category": "presentation",
             "handler_cpu": 0xAC6B, "handler_bank": 0, "note": "$AC6B draw via $9B17 indexed by $C200[frame] (presentation)"},
    0x981F: {"kind": "presentation_only", "params": 0, "category": "presentation",
             "handler_cpu": 0x981F, "handler_bank": 0, "note": "$981F draw via $9B17 (presentation)"},
    0xAA1E: {"kind": "presentation_only", "params": 0, "category": "presentation",
             "handler_cpu": 0xAA1E, "handler_bank": 0, "note": "$AA1E sets $B5=4 decor/presentation state only"},
    0x949C: {"kind": "chest_draw_949c", "params": 0, "category": "modeled", "handler_cpu": 0x949C, "handler_bank": 0, "note": "$949C room-0x12 opened chest D7DD draw (flag $0727)"},
    0x952E: {"kind": "rising_platform_952e", "params": 0, "category": "modeled", "handler_cpu": 0x952E, "handler_bank": 0, "note": "$952E room-0x16 rising platform state/collision/draw ($F8)"},
    0x9793: {"kind": "launch_9793", "params": 0, "category": "modeled", "handler_cpu": 0x9793, "handler_bank": 0, "note": "$9793 room-0x1F launch state $0729 + collision + draw"},
    0x9C0C: {"kind": "state_draw_9c0c", "params": 0, "category": "modeled", "handler_cpu": 0x9C0C, "handler_bank": 0, "note": "$9C0C room-0x18 animated state $072F + decor $B1 + metasprite draw"},
    0xA845: {"kind": "rug_launch_a845", "params": 0, "category": "modeled", "handler_cpu": 0xA845, "handler_bank": 0, "note": "$A845 room-0x13 rug state $F9/$FA/$FB/$FC/$FE + launch + draw"},
    0x9AFE: {"kind": "floor_drift_9afe", "params": 0, "category": "modeled", "handler_cpu": 0x9AFE, "handler_bank": 0, "note": "$9AFE rooms 0x20/0x21 grounded screen-Y drift at 1px/4 frames"},
    0xAA2B: {"kind": "pogie_trigger_aa2b", "params": 0, "category": "modeled", "handler_cpu": 0xAA2B, "handler_bank": 0, "note": "$AA2B room-0x01 Pogie trigger: overlap + dialog + anim $11 + metasprite/D7DD draws"},
    0x9A7D: {"kind": "medicine_use_9a7d", "params": 0, "category": "modeled", "handler_cpu": 0x9A7D, "handler_bank": 0, "note": "$9A7D room-0x05 medicine use trigger + metasprite draws"},
    0x9C92: {"kind": "cymbals_use_9c92", "params": 0, "category": "modeled", "handler_cpu": 0x9C92, "handler_bank": 0, "note": "$9C92 room-0x06 cymbals use trigger + metasprite draws"},
    0x9311: {"kind": "rope_use_9311", "params": 0, "category": "modeled", "handler_cpu": 0x9311, "handler_bank": 0, "note": "$9311 room-0x07 rope use trigger + metasprite draws"},
    0x9850: {"kind": "ride_9850", "params": 0, "category": "modeled", "handler_cpu": 0x9850, "handler_bank": 0, "note": "$9850 room-0x1A cart ride state $072A/$C1/$C5/$C6 + draw"},
    0x9906: {"kind": "bounce_9906", "params": 0, "category": "modeled", "handler_cpu": 0x9906, "handler_bank": 0, "note": "$9906 room-0x2B bouncing object state $072B/$072C/$072D + launch + D522 draw"},
    0xAEEE: {"kind": "popup_spin_aeee", "params": 0, "category": "modeled", "handler_cpu": 0xAEEE, "handler_bank": 0, "note": "$AEEE room-0x22 secret-popup spin + overlap + D7BF chain"},
    0xA4B6: {"kind": "crumble_a4b6", "params": 0, "category": "modeled", "handler_cpu": 0xA4B6, "handler_bank": 0, "note": "$A4B6 room-0x23 CHR animation packets + meter overlap"},
    0xB0F2: {"kind": "burn_b0f2", "params": 0, "category": "modeled", "handler_cpu": 0xB0F2, "handler_bank": 0, "note": "$B0F2 room-0x24 flame meter overlap + animated metasprite draw"},
    0xF50A: {"kind": "region_screen_shift", "params": 5, "category": "modeled", "handler_cpu": 0xBE6E, "handler_bank": 1, "note": "$F50A -> bank1 $BE6E region screen shift (5 params: x_min, x_max, threshold)"},
    0xF9F5: {"kind": "ppu_chr_packet_animation", "params": 0, "category": "modeled", "handler_cpu": 0xBD8E, "handler_bank": 14, "note": "$F9F5 -> bank14 $BD8E frame-phase CHR packet animation (tiles B8-BB)"},
    0xAA0B: {"kind": "screen_y_clamp_bottom", "params": 0, "category": "modeled",
             "handler_cpu": 0xAA0B, "handler_bank": 0, "note": "$AA0B: screen_y>=0xB0 -> screen_y=screen_y_prev=0xBD, vel_y=0"},
    0x8FEF: {"kind": "portcullis_draw_8fef", "params": 0, "category": "modeled", "handler_cpu": 0x8FEF, "handler_bank": 0, "note": "$8FEF room-0x1D portcullis D7DD draw when $0722 != 0"},
    0xBBC8: {"kind": "overlay_bbc8", "params": 0, "category": "modeled", "handler_cpu": 0xBBC8, "handler_bank": 0, "note": "$BBC8 room-0x13 state $0517 overlay draw + push/slide effect"},
    0xA996: {"kind": "spring_a996", "params": 0, "category": "modeled", "handler_cpu": 0xA996, "handler_bank": 0, "note": "$A996 room-0x14 display-slot record 0x2C spring launch"},
    0xAAF2: {"kind": "river_aaf2", "params": 0, "category": "modeled", "handler_cpu": 0xAAF2, "handler_bank": 0, "note": "$AAF2 room-0x18 river crossing state $0746/$0747 + launch + draw"},
    0x8E75: {"kind": "winch_8e75", "params": 0, "category": "modeled", "handler_cpu": 0x8E75, "handler_bank": 0, "note": "$8E75 room-0x1D portcullis winch state $0722 + CHR packets + patches"},
    0xBB7E: {"kind": "special_warp_bb7e", "params": 0, "category": "modeled", "handler_cpu": 0xBB7E, "handler_bank": 0, "note": "$BB7E side-edge warp via fixed $FF2A table + $83F2 room change"},
}

MODELED_CATEGORIES = {"modeled", "presentation"}
UNMODELED_CATEGORIES = {"unmodeled", "unmodeled_presentation"}


def decode_stream(banks: list[bytes], stream_ptr: int) -> dict[str, Any]:
    """Decode a bank-1 room script stream using the complete Phase 28-31 shim table."""
    if stream_ptr >= 0xC000:
        return {"stream_pointer_cpu": f"${stream_ptr:04X}", "stream_bank": 1, "complete": False,
                "entries": [], "stream_bytes_hex": "", "stream_length": 0,
                "terminator_hex": None, "unresolved_note": "header aux_pointer_2 is not a bank-1 stream pointer"}
    data = rx.bank_read(banks, 1, stream_ptr, 200)
    off = 0
    entries: list[dict[str, Any]] = []
    while True:
        if off + 2 > len(data):
            raise SystemExit(f"room script stream ${stream_ptr:04X} unterminated")
        lo, hi = data[off], data[off + 1]
        if hi == 0:
            if lo != 0:
                # nonzero-lo terminator is still the terminator (hi==0 checked by dispatcher)
                pass
            raw = data[:off + 2]
            break
        shim = lo | (hi << 8)
        spec = SHIM_TABLE.get(shim)
        if spec is None:
            return {"stream_pointer_cpu": f"${stream_ptr:04X}", "stream_bank": 1,
                    "stream_bytes_hex": data[:off + 2].hex(), "stream_length": off + 2,
                    "terminator_hex": None, "complete": False,
                    "unresolved_note": f"unknown shim ${shim:04X} at stream offset {off}",
                    "entries": entries}
        n = int(spec["params"])
        params_raw = data[off + 2:off + 2 + n]
        if len(params_raw) < n:
            raise SystemExit(f"stream ${stream_ptr:04X} truncated params for shim ${shim:04X}")
        params: dict[str, Any] = {}
        if spec["kind"] == "meter_bonus_object":
            params = {"world_x": params_raw[0] | (params_raw[1] << 8), "screen_y": params_raw[2]}
        elif spec["kind"] in ("oam_priority_pass", "oam_priority_pass_alt"):
            params = {"priority_threshold": params_raw[0]}
        elif spec["kind"] == "screen_y_clamp":
            # parameters recorded declaratively from the fixed routine constants
            params = {"world_x": 0x041A if shim == 0xA970 else 0x09E0, "screen_y": 0x0A}
        elif spec["kind"] == "screen_y_clamp_bottom":
            params = {"screen_y": 0xBD}
        elif spec["kind"] == "region_screen_shift":
            params = {"x_min": params_raw[0] | (params_raw[1] << 8),
                      "x_max": params_raw[2] | (params_raw[3] << 8),
                      "threshold": params_raw[4]}
        entries.append({
            "order": len(entries),
            "stream_offset": off,
            "handler_shim_cpu": f"${shim:04X}",
            "shim_int": shim,
            "handler_cpu": f"${spec['handler_cpu']:04X}",
            "handler_bank": spec["handler_bank"],
            "kind": spec["kind"],
            "category": spec["category"],
            "parameter_bytes_hex": params_raw.hex(),
            "parameters": params,
            "note": spec["note"],
        })
        off += 2 + n
    return {
        "stream_pointer_cpu": f"${stream_ptr:04X}",
        "stream_bank": 1,
        "stream_bytes_hex": raw.hex(),
        "stream_length": len(raw),
        "terminator_hex": raw[-2:].hex(),
        "complete": True,
        "entries": entries,
    }


# ---------------------------------------------------------------------------
# T02 handler metadata (bank 1 frame/init tables)
# ---------------------------------------------------------------------------
T02_STRIDE = {0: 2, 1: 2, 2: 0, 3: 0, 4: 4, 5: 2, 6: 4, 7: 1, 8: 5, 9: 5, 10: 4, 11: 4, 12: 0}
T02_HANDLER_CPU = {0: "$919E", 1: "$929A", 2: "$9365", 3: "$93CA", 4: "$9462", 5: "$95D5", 6: "$9734",
                   7: "$985F", 8: "$9991", 9: "$9ADA", 10: "$9C51", 11: "$9DF6", 12: "$9F13"}
T02_KIND_IR = {0: "oscillating_meter_object", 1: "oscillating_object_h1", 2: "overlap_toggle_object",
               3: "overlap_toggle_object", 4: "wandering_object_h4", 5: "oscillating_bonus_object",
               6: "moving_meter_platform", 7: "falling_object_h7", 8: "bouncing_meter_object",
               9: "wandering_hazard_object", 10: "horizontal_moving_platform",
               11: "moving_object_h11", 12: "visited_bonus_pickup"}
T02_KIND_LABEL = {0: "vertical_meter_object", 1: "oscillating_object_h1", 2: "visited_object_a",
                  3: "visited_object_b", 4: "wandering_object_h4", 5: "oscillating_bonus_object",
                  6: "moving_meter_platform", 7: "falling_object_h7", 8: "bouncing_meter_object",
                  9: "wandering_hazard_object", 10: "horizontal_moving_platform",
                  11: "moving_object_h11", 12: "visited_bonus_pickup"}
T02_SUPPORTED = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}

# Tables needed by T02 handlers across all 50 rooms: (table id, ROM cpu, stride, entry count, ir id)
T02_TABLES_NEW = {
    0: ("table.t02_handler0_full", 0x8AB3, 4, 57, "table.t02_handler0_oscillating"),
    1: ("table.t02_handler1_oscillating", 0x8B97, 3, 3, "table.t02_handler1_oscillating"),
    7: ("table.t02_handler7_rope", 0x8D23, 5, 8, "table.t02_handler7_rope"),
    11: ("table.t02_handler11_moving", 0x908F, 8, 27, "table.t02_handler11_moving"),
    2: ("table.t02_handler2_full", 0x8BA0, 3, 40, "table.t02_handler2_toggle"),
    3: ("table.t02_handler3_full", 0x8C18, 3, 39, "table.t02_handler3_toggle"),
    5: ("table.t02_handler5_full", 0x8C8D, 5, 30, "table.t02_handler5_oscillating"),
    6: ("table.t02_handler6_full", 0x8E94, 8, 32, "table.t02_handler6_meters"),
    8: ("table.t02_handler8_full", 0x8D4B, 7, 26, "table.t02_handler8_bouncing_26"),
    9: ("table.t02_handler9_full", 0x8E01, 7, 21, "table.t02_handler9_wander"),
    10: ("table.t02_handler10_full", 0x8F94, 8, 28, "table.t02_handler10_moving"),
    12: ("table.t02_handler12_full", 0x9074, 3, 9, "table.t02_handler12_visited_bonus"),
}

# Decor CHR animation tables: shim -> (b2_base, table_cpu)
DECOR_ANIM_SHIMS = {
    0xA30D: (0x1F, 0xA3C6),
    0xA2F9: (0x17, 0xA456),
    0xA2CC: (0x17, 0xA486),
    0xA2DB: (0x59, 0xA426),
    0xA2EA: (0x0C, 0xA3F6),
    0xA308: (0xAA, 0xA3C6),
}

# Constant $B1 decor selector shims
DECOR_SELECTOR_CONST = {0x8795: 0x88, 0x8799: 0x8A, 0x87A0: 0x04}


def load_context() -> dict[str, Any]:
    """Load ROM + extraction caches once."""
    rom = (REPO_ROOT / ROM_REL).read_bytes()
    if sha256_bytes(rom) != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    banks = rx.prg_banks(rom)
    prg = rx.cv.BankedPrg(rom[16:])
    chr_cache = rx._chr_timeline_cache(prg)
    inventory = load_json(PHASE7_INV)
    wg = load_json(REPO_ROOT / "output/semantic-model-v2/phase-24-27/reconstructed/world_graph.json")
    return {"rom": rom, "banks": banks, "prg": prg, "chr_cache": chr_cache,
            "inventory": inventory, "world_graph": wg}


def direct_chr_image(ctx: dict[str, Any], room_id: int) -> bytes:
    """Deterministic ROM-only CHR-RAM image for a room: new-game base + room_change ops.

    Matches room_extraction.extract_room's direct path (0 unknown bytes for all
    50 rooms).  For the 8 naturally visited rooms the historical package assets
    (accumulated visit timeline) are preserved and NOT replaced.
    """
    cache = ctx.setdefault("_direct_chr", {})
    if room_id in cache:
        return cache[room_id]
    prg = ctx["prg"]
    if room_id in ctx["chr_cache"]["states"]:
        img = ctx["chr_cache"]["states"][room_id]["chr_bytes"]
    else:
        ops = (od.discover_intro_prelude_ops(prg, prefix="R0P")
               + od.discover_new_game_transition_ops(prg, 0, prefix="R0N")
               + od.discover_room_change_ops(prg, room_id, prefix=f"RC{room_id:02X}"))
        tl = sc.ChrRamTimeline()
        for i, op in enumerate(ops, start=1):
            tl.apply(replace(op, sequence_number=i))
        cov = tl.coverage()
        if cov["unknown_bytes"] != 0:
            raise SystemExit(f"CHR timeline for room 0x{room_id:02X} has {cov['unknown_bytes']} unknown bytes")
        img = bytes(tl.reconstructed_bytes())
    cache[room_id] = img
    return img


def extract_room_audit(ctx: dict[str, Any], room_id: int) -> dict[str, Any]:
    """Complete static ROM extraction for one room (all 50 rooms)."""
    rom = ctx["rom"]
    banks = ctx["banks"]
    prg = ctx["prg"]
    inventory = ctx["inventory"]
    hdr = next(h for h in inventory["room_headers"] if h["room_id"] == room_id)
    mrec = next(m for m in inventory["room_maps"] if m["room_id"] == room_id)
    wb = int(hdr["width_in_4tile_blocks"])
    hb = 6
    map_cpu = int(hdr["map_pointer"].replace("$", ""), 16)
    desc_cpu = int(hdr["descriptor_table_pointer"].replace("$", ""), 16)
    desc_bank = int(hdr["descriptor_table_bank"])
    aux_cpu = int(hdr["aux_pointer_1"].replace("$", ""), 16)
    pal_cpu = int(hdr["palette_block_pointer"].replace("$", ""), 16)
    map_raw = rx.bank_read(banks, 2, map_cpu, wb * hb)
    if map_raw.hex() != mrec["raw_map_hex"]:
        raise SystemExit(f"room 0x{room_id:02X} map bytes disagree with Phase 7 inventory")
    max_idx = max(map_raw)
    raw_desc = rx.bank_read(banks, desc_bank, desc_cpu, (max_idx + 1) * 17)
    aux_raw = rx.bank_read(banks, 1, aux_cpu, 32)
    header_raw = rx.bank_read(banks, 1, int(hdr["header_pointer"].replace("$", ""), 16), 22)
    W = wb * 4
    H = hb * 4
    masks = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
    tiles = bytearray(W * H)
    attrs = bytearray(wb * hb)
    tile_palette = bytearray(W * H)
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
                    collision[pos] = 1 if (grp < len(aux_raw) and (aux_raw[grp] & masks[tile & 7])) else 0
                    qx, qy = tx // 2, ty // 2
                    tile_palette[pos] = (d[16] >> ((qy * 2 + qx) * 2)) & 3

    pal_block = rx.bank_read(banks, 1, pal_cpu, 3 + 3 * 13)
    variants = [list(pal_block[3 + i * 13:3 + (i + 1) * 13]) for i in range(3)]
    v0 = variants[0]
    sprite_override = list(pal_block[0:3])
    bg_colors = [0x0D, v0[1], v0[2], v0[3], 0x0D, v0[4], v0[5], v0[6],
                 0x0D, v0[7], v0[8], v0[9], 0x0D, v0[10], v0[11], v0[12]]
    sprite_base = list(rx.bank_read(banks, 15, 0xC1D2, 16))
    sprite_colors = list(sprite_base)
    sprite_colors[13:16] = sprite_override

    chr_image = direct_chr_image(ctx, room_id)

    # script stream (bank1 pointer; header aux_pointer_2)
    stream_ptr = int(hdr["aux_pointer_2"].replace("$", ""), 16)
    stream = decode_stream(banks, stream_ptr)

    # T02 entries
    t02_all = inventory["t02_script_table"]["entries"]
    t02 = [e for e in t02_all if e["room_id"] == room_id]
    t02_out = []
    state_off = 0
    for e in t02:
        hi = int(e["handler_index"])
        p = int(e["parameter"])
        stride = T02_STRIDE[hi]
        d2 = int(e["table_index"]) & 0xFF
        group = banks[15][0xC200 - 0xC000 + d2]
        t02_out.append({
            "table_index": e["table_index"], "cpu_address": e["cpu_address"],
            "raw_record_hex": e["raw_record_hex"], "handler_index": hi, "parameter": p,
            "kind_label": T02_KIND_LABEL[hi], "ir_kind": T02_KIND_IR[hi],
            "handler_cpu": T02_HANDLER_CPU[hi], "stride": stride,
            "state_offset": state_off, "state_ram_start": f"${0x04E5 + state_off:04X}" if stride else None,
            "dispatch_index_03d2": d2, "visited_flag_group": int(group),
            "visited_flag_ram": f"${0x0774 + int(group):04X}",
            "placement": rx._decode_t02_placement(banks, hi, p),
            "modeled": hi in T02_SUPPORTED,
        })
        state_off += stride

    # T13 records
    t13_out = []
    for r in inventory["t13_object_graphics"]["records"]:
        if r["room_id"] != room_id:
            continue
        rawr = bytes.fromhex(r["raw_record_hex"])
        t13_out.append({
            "record_index": r["record_index"], "table_cpu_address": r["table_cpu_address"],
            "raw_record_hex": r["raw_record_hex"],
            "world_x": rawr[1] | (rawr[2] << 8), "screen_y": rawr[3],
            "source_tiles_cpu": f"${rawr[4] | (rawr[5] << 8):04X}",
            "item_use_handler_index": rawr[6], "item_text_pointer": f"${rawr[7] | (rawr[8] << 8):04X}",
            "special_flag_index": rawr[9],
        })

    # exit lists from Phase 7 inventory
    exits_inv = inventory["exit_lists"].get(hdr["room_id_hex"], [])
    exits = {"top": [e for e in exits_inv if e["list_index"] == 1],
             "bottom": [e for e in exits_inv if e["list_index"] == 2]}

    # inline CHR list detail
    inline = rx.cv.parse_room_inline_chr_list(prg, room_id)

    return {
        "room_id": room_id, "room_hex": hdr["room_id_hex"],
        "width_blocks": wb, "height_blocks": hb, "width_tiles": W, "height_tiles": H,
        "width_pixels": W * 8, "height_pixels": H * 8,
        "rom": {
            "header_pointer": hdr["header_pointer"], "header_bank": 1, "header_raw_hex": header_raw.hex(),
            "map_pointer": f"${map_cpu:04X}", "map_bank": 2, "map_bytes": len(map_raw),
            "descriptor_table_pointer": f"${desc_cpu:04X}", "descriptor_bank": desc_bank,
            "descriptor_bytes": len(raw_desc), "collision_aux_pointer": f"${aux_cpu:04X}", "collision_aux_bank": 1,
            "palette_block_pointer": f"${pal_cpu:04X}", "palette_block_bank": 1,
            "inline_chr_list_pointer": hdr["inline_chr_list_pointer"], "inline_chr_bank": 1,
            "stream_pointer": f"${stream_ptr:04X}", "stream_bank": 1,
            "exit_list_pointer_top": hdr["exit_list_pointer_1"],
            "exit_list_pointer_bottom": hdr["exit_list_pointer_2"],
            "description_pointer": hdr["description_text_pointer"],
            "t01_pointer": f"${ra.T01_TABLE_CPU + room_id * 2:04X}",
        },
        "tilemap": {"tiles_hex_sha256": sha256_bytes(bytes(tiles)), "attributes_hex_sha256": sha256_bytes(bytes(attrs)),
                    "collision_hex_sha256": sha256_bytes(bytes(collision)),
                    "solid_tiles": sum(collision), "total_tiles": len(collision),
                    "unique_tiles": len(set(tiles)), "max_descriptor_index": max_idx},
        "palette": {"bg_colors": bg_colors, "sprite_colors": sprite_colors, "variants_hex": [bytes(v).hex() for v in variants],
                    "sprite_override_hex": bytes(sprite_override).hex()},
        "chr": {"sha256": sha256_bytes(chr_image), "bytes": len(chr_image),
                "inline_entry_count": len(inline["entries"]),
                "inline_entries": [{"bank": e["bank"], "tile_count": e["tile_count"],
                                    "destination_ppu": f"${e['destination_ppu']:04X}"} for e in inline["entries"]],
                "reconstruction": "direct new-game+room_change ROM-only timeline (0 unknown bytes)"},
        "t02": {"entries": t02_out, "state_bytes_allocated": state_off,
                "unmodeled_handlers": sorted({e["handler_index"] for e in t02_out if not e["modeled"]}),
                "table_start_index": t02[0]["table_index"] if t02 else None,
                "table_end_index": (t02[-1]["table_index"] + 1) if t02 else None},
        "t13": {"records": t13_out},
        "stream": stream,
        "exits": exits,
        "hidden_secrets": [h for h in _hidden_secret_entries(ctx) if h.get("room_id") == room_id],
        "description_text": _room_description(ctx, room_id),
    }


def _hidden_secret_entries(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    if "_hidden" in ctx:
        return ctx["_hidden"]
    path = PHASE13A_EV / "rom_hidden_secret_table.json"
    out: list[dict[str, Any]] = []
    if path.is_file():
        doc = load_json(path)
        # normalise: entries carry room_id, table_index, world_x, screen_y in some key spelling
        if isinstance(doc, dict):
            entries = doc.get("entries") or doc.get("records") or doc.get("table") or []
            for e in entries:
                if not isinstance(e, dict):
                    continue
                rid = e.get("room_id", e.get("room"))
                if rid is None:
                    continue
                out.append({"room_id": int(rid), "table_index": e.get("table_index", e.get("index")),
                            "world_x": e.get("world_x", e.get("x")), "screen_y": e.get("screen_y", e.get("y"))})
    ctx["_hidden"] = out
    return out


def _room_description(ctx: dict[str, Any], room_id: int) -> str | None:
    if "_desc" not in ctx:
        path = PHASE13A_EV / "rom_room_descriptions.json"
        docs = load_json(path) if path.is_file() else {}
        ctx["_desc"] = docs
    docs = ctx["_desc"]
    for key in (f"0x{room_id:02X}", f"{room_id}", str(room_id)):
        if isinstance(docs, dict) and key in docs:
            v = docs[key]
            return v.get("decoded_text") if isinstance(v, dict) else str(v)
    return None


def build_t02_handler_ir(tag: str, e: dict[str, Any], *, meter_value_var: str = "meter.value",
                          meter_display_var: str = "meter.display", score_var: str = "score",
                          score_digits: int = 4, last_sfx_var: str = "last_sfx_id",
                          hid: str | None = None) -> dict[str, Any]:
    """Build the IR script_handler record for one T02 entry (matches Phase 13 conventions)."""
    hi = int(e["handler_index"])
    p = int(e["parameter"])
    idx = int(e["table_index"])
    stride = T02_STRIDE[hi]
    if hid is None:
        hid = f"{tag}.h{hi}.p{p}"
    d2 = idx & 0xFF
    group = int(e["visited_flag_group"])
    flag_var = "script.flag_word" if group == 0 else f"script.flag_word{group}"
    flag_mask = 1 << (d2 & 7)
    table_info = T02_TABLES_NEW.get(hi)
    table_res = table_info[0] if table_info else None

    def state_var(slot: int) -> str:
        addr = 0x04E5 + int(e["state_offset"]) + slot
        if 0x0517 <= addr <= 0x052E:
            return f"scratch.{addr:04X}"
        return f"t02.state_{addr:04X}"

    base = {
        "id": hid, "entry_index": idx, "handler_index": hi,
        "handler_cpu": T02_HANDLER_CPU[hi], "parameter": p,
        "table_cpu": T02_HANDLER_TABLE_CPU[hi] if hi in T02_HANDLER_TABLE_CPU else "$0000",
        "table_entry_index": p, "table_resource": table_res or "table.t02_handler0_full",
        "table_stride": (table_info[2] if table_info else 1),
    }
    ev = [f"phase7:t02_script_table.entries[room_id,handler={hi},param={p}]",
          f"fixed:$C200[{d2}]=${group:02X} -> ${0x0774 + group:04X}; fixed:$F918[{d2 & 7}]=${flag_mask:02X}"]
    if hi not in T02_SUPPORTED:
        return {
            **{k: base[k] for k in ("id", "entry_index", "handler_index", "handler_cpu", "parameter")},
            "kind": "unmodeled_t02_handler", "semantics": T02_KIND_LABEL[hi],
            "state_ram_start": f"${0x04E5 + int(e['state_offset']):04X}",
            "evidence": ev + [f"bank1:{T02_HANDLER_CPU[hi]} (handler {hi} frame routine)", "Phase 28-31 audit: handler semantics not reconstructed"],
        }
    if hi == 1:
        return {**base, "kind": "oscillating_object_h1",
                "state_y_var": state_var(0), "state_dir_var": state_var(1),
                "tile_base": 0xCB, "sprite_attr": 0x20, "pattern_table": 0,
                "visibility_margin": 8, "overlap_x_offset": 8, "overlap_y_offset": 16,
                "overlap_x_half_width": 9, "overlap_y_extent": 26,
                "meter_add": 0x32, "meter_value_var": meter_value_var,
                "meter_display_var": meter_display_var, "rng_trigger_max": 5,
                "rng_even_trigger_max": 4,
                "evidence": ev + ["bank1:$929A-$9362", "bank1:$8B97+param*3", "fixed:$F81A-$F84B",
                                  "fixed:$F328-$F373", "fixed:$FC9E-$FCB5"]}
    if hi == 4:
        h4base = {k: v for k, v in base.items()
                  if k not in ("table_cpu", "table_entry_index", "table_resource", "table_stride")}
        return {**h4base, "kind": "wandering_object_h4",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_y_var": state_var(2), "state_phase_var": state_var(3),
                "vectors_table": "table.t02_handler4_vectors",
                "room_limit_table": "table.t02_handler4_room_limits",
                "room_id_var": "scene.room_id", "room_table_offset": 0xDB,
                "x_min_threshold": 0x28, "x_min_clamp": 0x29,
                "x_max_threshold": 0xD4, "x_max_clamp": 0xD2,
                "y_min_threshold": 0x68, "y_min_clamp": 0x69,
                "y_max_threshold": 0x8C, "y_max_clamp": 0x8A,
                "tile_base_add": 0xB8, "tile_alt_add": 0x20, "tile_phase_scale": 4,
                "tile_phase_flip_threshold": 0x14, "sprite_attr_low": 0x02,
                "sprite_attr_flip": 0x42,
                "overlap_y_min": 0x72, "overlap_y_max_exclusive": 0x7C,
                "overlap_player_y_min": 0x7C, "overlap_x_half_width": 8,
                "meter_add": 1, "meter_value_var": meter_value_var,
                "meter_display_var": meter_display_var,
                "evidence": ev + ["bank1:$942F-$9451 init", "bank1:$9462-$95AD frame",
                                  "bank1:$95B0-$95BF direction table", "bank1:$95C0-$95C6 room limits",
                                  "fixed:$F328-$F373", "fixed:$FC9E-$FCB5"]}
    if hi == 7:
        return {**base, "kind": "falling_object_h7",
                "state_len_var": state_var(0),
                "player_anim_state_var": "player.anim_state",
                "player_screen_y_var": "player.screen_y",
                "player_world_x_var": "player.world_x",
                "tile_chain": 0x88, "tile_cap": 0x8D,
                "y_base_field": 2, "state_init_field": 3, "attr_field": 4,
                "proximity_add": 0x88, "proximity_limit": 0x10,
                "overlap_x_half_width": 9, "overlap_y_extent": 0x1A,
                "trigger_anim_state": 9, "trigger_state_sub": 0x14,
                "trigger_world_x_sub": 4, "ride_anim_state": 9,
                "ride_y_offset": 0x14, "ride_world_x_offset": 4,
                "meter_add": 0x61, "meter_value_var": meter_value_var,
                "meter_display_var": meter_display_var,
                "anim_arg_var": "tmp.arg_state", "anim_proc": "request_animation_state",
                "evidence": ev + ["bank1:$985F-$9921", "bank1:$8D23+param*5", "fixed:$F81A-$F84B",
                                  "fixed:$D0C8-$D14E", "fixed:$F328-$F373"]}
    if hi == 11:
        return {**base, "kind": "moving_object_h11",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_dir_var": state_var(2), "state_timer_var": state_var(3),
                "tile_base_add": 0x9C, "sprite_attr_add": 0x40,
                "overlap_x_half_width": 9, "overlap_y_extent": 0x1A,
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "evidence": ev + ["bank1:$9D5C-$9DE5 init", "bank1:$9DF6-$9F10 frame",
                                  "bank1:$908F+param*8", "fixed:$F81A-$F84B", "fixed:$F328-$F373"]}
    if hi == 0:
        return {**base, "kind": "oscillating_meter_object",
                "state_y_var": state_var(0), "state_dir_var": state_var(1),
                "tile_base_low": 147, "tile_base_high": 151, "tile_base_switch_mask": 4, "chain_tile": 155,
                "sprite_attr": 2, "pattern_table": 0, "draw_chain_y_offset": -8, "overlap_y_offset": 20,
                "overlap_y_half_height": 12, "overlap_x_offset": 8, "overlap_x_half_width": 16,
                "meter_add": 20, "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "rng_trigger_max": 5, "visibility_margin": 8,
                "evidence": ev + ["bank1:$919E-$9220", "bank1:$8AB3+param*4", "fixed:$F84C-$F882", "fixed:$F328-$F373"]}
    if hi in (2, 3):
        return {**base, "kind": "overlap_toggle_object", "tile_base": 207 if hi == 2 else 211,
                "sprite_attr": 1, "pattern_table": 0, "draw_y_offset": -8, "overlap_y_offset": 16,
                "overlap_y_extent": 10, "overlap_x_offset": 8, "overlap_x_extent": 12,
                "flag_word_var": flag_var, "flag_bit": d2 & 7, "flag_mask": flag_mask,
                "trigger_pending_var": "pickup.pending",
                "evidence": ev + ["bank1:$9365/$93CA", "bank1:$9167-$918F"]}
    if hi == 5:
        return {**base, "kind": "oscillating_bonus_object",
                "state_y_var": state_var(0), "state_dir_var": state_var(1),
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "umbrella_skip_vars": ["queue.b1", "queue.b2", "queue.b3"], "umbrella_record_index": 43,
                "evidence": ev + ["bank1:$95D5-$9697", "bank1:$8C8D+param*5", "fixed:$F81A-$F84B"]}
    if hi == 6:
        return {**base, "kind": "moving_meter_platform",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_dir_var": state_var(2), "state_timer_var": state_var(3),
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "evidence": ev + ["bank1:$9734-$985F", "bank1:$969A-$9734 init", "bank1:$8E94+param*8"]}
    if hi == 8:
        return {**base, "kind": "bouncing_meter_object", "vectors_table": "table.t02_handler8_vectors",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_y_var": state_var(2), "state_rnd_var": state_var(3),
                "state_counter_var": state_var(4), "tile_base": 160, "pattern_table": 0,
                "evidence": ev + ["bank1:$9991-$9AAB", "bank1:$9924-$9980 init", "bank1:$8D4B+param*7 (26-entry table)"]}
    if hi == 9:
        return {**base, "kind": "wandering_hazard_object",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_y_var": state_var(2), "state_rnd_var": state_var(3),
                "state_counter_var": state_var(4), "vectors_table": "table.t02_handler9_vectors",
                "fall_counter_var": "fall.counter", "control_invert_var": "player.control_invert",
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "friendly_rooms": [0x15, 0x16], "hit_sfx_id": 14, "hit_sfx_resource": "audio.sfx_14",
                "evidence": ev + ["bank1:$9ADA-$9C2A", "bank1:$8E01+param*7", "bank1:$9C2B-$9C42", "fixed:$F84C-$F882"]}
    if hi == 10:
        return {**base, "kind": "horizontal_moving_platform",
                "state_x_lo_var": state_var(0), "state_x_hi_var": state_var(1),
                "state_dir_var": state_var(2), "state_timer_var": state_var(3),
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "evidence": ev + ["bank1:$9C51-$9D59", "bank1:$8F94+param*8", "fixed:$F81A-$F84B"]}
    if hi == 12:
        return {**base, "kind": "visited_bonus_pickup",
                "flag_word_var": flag_var, "flag_mask": flag_mask,
                "meter_value_var": meter_value_var, "meter_display_var": meter_display_var,
                "pickup_sfx_id": 16, "pickup_sfx_resource": "audio.sfx_16", "meter_add": 206, "score_add": 10,
                "evidence": ev + ["bank1:$9F13-$9F89", "bank1:$9074+param*3", "bank1:$9167-$918F", "fixed:$F328-$F373", "fixed:$D3F4-$D413"]}
    raise AssertionError(hi)


T02_HANDLER_TABLE_CPU = {0: "$8AB3", 1: "$8B97", 2: "$8BA0", 3: "$8C18", 4: "$0000", 5: "$8C8D",
                         6: "$8E94", 7: "$8D23", 8: "$8D4B", 9: "$8E01", 10: "$8F94",
                         11: "$908F", 12: "$9074"}


def extract_tables(rom: bytes) -> dict[str, dict[str, Any]]:
    """Extract the full T02 handler tables (all entries used across all 50 rooms)."""
    out: dict[str, dict[str, Any]] = {}
    for hi, (tid, cpu, stride, count, base_id) in T02_TABLES_NEW.items():
        data = rom_slice(rom, 1, cpu, stride * count)
        out[tid] = {"table_id": tid, "values": list(data), "length": len(data),
                    "element_type": "u8", "record_stride": stride, "record_count": count,
                    "source": {"rom": ROM_SHA, "bank": 1, "cpu": f"${cpu:04X}",
                               "file_offset": 0x4000 + (cpu - 0x8000) + 16},
                    "semantics": f"Full T02 handler-{hi} table ({count} x {stride} bytes at bank1 ${cpu:04X}); superset of {base_id}",
                    "evidence_refs": [f"bank1:${cpu:04X}-${cpu + len(data) - 1:04X}", f"bank1:{T02_HANDLER_CPU[hi]}",
                                      "Phase 28-31 complete room-set table extent"]}
    # handler-4 support tables (no parameter-indexed table; fixed vectors + per-room limits)
    h4_vectors = rom_slice(rom, 1, 0x95B0, 16)
    out["table.t02_handler4_vectors"] = {
        "table_id": "table.t02_handler4_vectors", "values": list(h4_vectors), "length": 16,
        "element_type": "u8", "record_stride": 2, "record_count": 8,
        "source": {"rom": ROM_SHA, "bank": 1, "cpu": "$95B0", "file_offset": 0x4000 + (0x95B0 - 0x8000) + 16},
        "semantics": "Handler 4 $9462 8-direction dx/dy table ($95B0-$95BF), 8 pairs.",
        "evidence_refs": ["bank1:$95B0-$95BF", "bank1:$9462-$95AD"]}
    h4_limits = rom_slice(rom, 1, 0x95C0, 7)
    out["table.t02_handler4_room_limits"] = {
        "table_id": "table.t02_handler4_room_limits", "values": list(h4_limits), "length": 7,
        "element_type": "u8", "record_stride": 1, "record_count": 7,
        "source": {"rom": ROM_SHA, "bank": 1, "cpu": "$95C0", "file_offset": 0x4000 + (0x95C0 - 0x8000) + 16},
        "semantics": "Handler 4 $9462 room limit selector table $95C0-$95C6 indexed by (room_id+$DB)&$FF "
                     "(rooms 0x25-0x2B -> indices 0..6); nonzero selects $01xx clamp path, zero $00xx.",
        "evidence_refs": ["bank1:$95C0-$95C6", "bank1:$94AD-$94D5"]}
    return out
