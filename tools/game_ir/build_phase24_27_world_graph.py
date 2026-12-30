"""Phase 24-27: reconstruct and validate the complete ROM-defined world graph.

Reads (read-only):
  * the original ROM (identity/signature checks only)
  * output/semantic-model-v2/phase-7/room_descriptor_inventory.json
  * output/semantic-model-v2/phase-13a/evidence/*.json
  * output/semantic-model-v2/phase-13/evidence/special_stubs.json
  * output/semantic-model-v2/phase-20-23/game_ir.json (v0.15.0 handler/table semantics)
  * preserved natural-input captures (Phase 12 probes, Phase 13 static D1/D2/D3)

Writes (additive, deterministic):
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph/room_inventory.json
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph/transitions.json
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph/room_coverage_matrix.json
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph/reachability_analysis.json
  * output/semantic-model-v2/phase-24-27/reconstructed/world_graph.json
  * output/semantic-model-v2/phase-24-27/evidence/world_graph_validation.json
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
PHASE7 = REPO_ROOT / "output/semantic-model-v2/phase-7/room_descriptor_inventory.json"
PHASE13A = REPO_ROOT / "output/semantic-model-v2/phase-13a/evidence"
PHASE13 = REPO_ROOT / "output/semantic-model-v2/phase-13/evidence"
V15_IR = REPO_ROOT / "output/semantic-model-v2/phase-20-23/game_ir.json"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-24-27"
WG_DIR = PKG / "reconstructed/world_graph"

ROOM_SLOT_ORDER = ("0x00", "0x01", "0x02", "0x03", "0x04", "0x05", "0x06", "0x07", "0x08", "0x09",
                   "0x0A", "0x0B", "0x0C", "0x0D", "0x0E", "0x0F", "0x10", "0x11", "0x12", "0x13",
                   "0x14", "0x15", "0x16", "0x17", "0x18", "0x19", "0x1A", "0x1B", "0x1C", "0x1D",
                   "0x1E", "0x1F", "0x20", "0x21", "0x22", "0x23", "0x24", "0x25", "0x26", "0x27",
                   "0x28", "0x29", "0x2A", "0x2B", "0x2C", "0x2D", "0x2E", "0x2F", "0x30", "0x31")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rom_slice(rom: bytes, bank: int, cpu: int, length: int) -> bytes:
    base = 16 + bank * 16384
    win = 0xC000 if bank == 15 else 0x8000
    return rom[base + (cpu - win): base + (cpu - win) + length]


# ---------------------------------------------------------------------------
# Preserved natural-input evidence (MesenCE natural captures; no injection)
# ---------------------------------------------------------------------------
def parse_state_capture(path: Path, *, frame_base: int) -> dict[str, Any]:
    rooms: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    prev_room = None
    prev_wx = None
    prev_sy = None
    frames = 0
    if not path.is_file():
        return {"path": str(path), "available": False, "rooms": [], "transitions": []}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        frames += 1
        f = int(d.get("f", 0))
        room = d.get("0093", d.get("room"))
        if room is None:
            continue
        room = int(room)
        wx = d.get("009C")
        if wx is not None and "009D" in d:
            wx = int(wx) | (int(d["009D"]) << 8)
        sy = d.get("00A3", d.get("screen_y"))
        if prev_room is None:
            rooms.append({"room_id": room, "hex": f"0x{room:02X}", "first_frame": f,
                          "first_tick": f - frame_base, "world_x": wx, "screen_y": sy})
        elif room != prev_room:
            rooms.append({"room_id": room, "hex": f"0x{room:02X}", "first_frame": f,
                          "first_tick": f - frame_base, "world_x": wx, "screen_y": sy})
            transitions.append({
                "from_room": prev_room, "from_room_hex": f"0x{prev_room:02X}",
                "to_room": room, "to_room_hex": f"0x{room:02X}",
                "frame": f, "tick": f - frame_base,
                "commit_world_x_prev": prev_wx, "commit_screen_y_prev": prev_sy,
                "arrival_world_x": wx, "arrival_screen_y": sy,
            })
        prev_room = room
        prev_wx = wx
        prev_sy = sy
    return {"path": str(path), "available": True, "frames": frames,
            "rooms": rooms, "transitions": transitions}


def collect_natural_evidence() -> dict[str, Any]:
    captures = {}
    root13 = REPO_ROOT / "output/semantic-model-v2/phase-13-static/runtime"
    captures["D1_prefix_4400"] = parse_state_capture(root13 / "d1_run1/states.ndjson", frame_base=899)
    captures["D2_wrench"] = parse_state_capture(root13 / "d2_run1/states.ndjson", frame_base=899)
    captures["D3_controller_lift"] = parse_state_capture(root13 / "d3_run1/states.ndjson", frame_base=899)
    root12 = REPO_ROOT / "output/semantic-model-v2/phase-12/work"
    captures["P12_probe_room15_left_exit"] = parse_state_capture(
        root12 / "probe_room15_left_exit/states.ndjson", frame_base=899)
    captures["P12_probe_room15_right_exit"] = parse_state_capture(
        root12 / "probe_room15_right_exit/states.ndjson", frame_base=899)
    captures["N1_route_to_2f_extension"] = parse_state_capture(
        PKG / "evidence/mesence_reference/n1_route_to_2f/states.ndjson", frame_base=899)
    observed_rooms = sorted({r["room_id"] for c in captures.values() for r in c["rooms"]
                             if r["room_id"] in range(50)})
    observed_transitions = []
    for name, c in captures.items():
        for tr in c["transitions"]:
            item = dict(tr)
            item["capture"] = name
            observed_transitions.append(item)
    return {
        "note": "Natural controller input only (no RAM/state injection). D1/D2/D3 are preserved "
                "Phase 13 static MesenCE captures; P12 probes are preserved Phase 12 natural probes; "
                "N1_route_to_2f_extension is the Phase 24-27 natural MesenCE capture extending the D3 "
                "controller route through Room 0x2E lift/left-jump traversal into Room 0x2F at tick 7227 "
                "(frame 8126), load complete tick 7241 (frame 8140).",
        "captures": captures,
        "observed_ordinary_rooms": observed_rooms,
        "observed_ordinary_rooms_hex": [f"0x{r:02X}" for r in observed_rooms],
        "observed_transitions": observed_transitions,
        "natural_route_to_new_rooms": {
            "0x11": "D1/D3 natural route Room 0 -> 0x0E -> 0x0D/0x0E -> 0x0F -> 0x11 at tick 3227 (frame 4126)",
            "0x2D": "D3 natural route 0x11 bottom-left exit -> 0x2D at tick 3925 (frame 4824/4825); wrench record 2 picked up naturally at tick 3945",
            "0x2E": "D3 natural route 0x2D -> control machine wrench use (handler 31, tick 5264) -> lift ride -> bottom exit -> 0x2E at tick 6116 (frame 7015)",
            "0x2F": "Phase 24-27 natural MesenCE capture N1: D3 route through 0x11 -> 0x2D -> wrench control machine (tick 5264) -> 0x2E (tick 6116) -> lift hold right / b / wait / left-jump traversal -> bottom exit 0x2E -> 0x2F at tick 7227 (frame 8126), load complete tick 7241 (frame 8140); evidence/mesence_reference/n1_route_to_2f/",
        },
    }


# ---------------------------------------------------------------------------
# ROM-defined special entries (decoded from fixed-bank stubs and redirects)
# ---------------------------------------------------------------------------
def build_special_entries(rom: bytes) -> dict[str, Any]:
    # ROM signature checks: ensure the disassembly anchors used below are intact.
    checks = {
        "redirect_0x32_cmp_0x32": rom_slice(rom, 0, 0x8485, 3) == bytes([0xA5, 0x93, 0xC9]),
        "redirect_0x32_cmp_imm": rom_slice(rom, 0, 0x8488, 1) == bytes([0x32]),
        "redirect_0x32_target_0x18": rom_slice(rom, 0, 0x849F, 3) == bytes([0xA9, 0x18, 0x85]),
        "redirect_0x33_cmp_imm": rom_slice(rom, 0, 0x84A6, 2) == bytes([0x33, 0xD0]),
        "stub_7a_bank12": rom_slice(rom, 15, 0xE190, 2) == bytes([0xA9, 0x0C]),
        "stub_7b_bank9": rom_slice(rom, 15, 0xE350, 2) == bytes([0xA9, 0x09]),
        "stub_7c_bank11": rom_slice(rom, 15, 0xE2F6, 2) == bytes([0xA9, 0x0B]),
        "stub_7d_bank13": rom_slice(rom, 15, 0xE25D, 2) == bytes([0xA9, 0x0D]),
        "stub_7e_bank14": rom_slice(rom, 15, 0xE1E7, 2) == bytes([0xA9, 0x0E]),
        "stub_7f_bank10": rom_slice(rom, 15, 0xE1AE, 2) == bytes([0xA9, 0x0A]),
        "combo_03ca_room0": rom_slice(rom, 0, 0x8A63, 4) == bytes([0xA5, 0x93, 0xD0, 0x3B]),
        "combo_03ca_store": rom_slice(rom, 0, 0x8A9F, 3) == bytes([0x8C, 0xCA, 0x03]),
        "dispatch_03ca_add79": rom_slice(rom, 0, 0x83F8, 3) == bytes([0xAD, 0xCA, 0x03]) and
                               rom_slice(rom, 0, 0x83FE, 3) == bytes([0x69, 0x79, 0xD0]),
    }
    return {
        "0x32": {
            "entry_id": "0x32", "kind": "special_redirect_entry",
            "ordinary_room": False, "t01_pointer_hex": "$8FD6",
            "t01_pointer_is_standard_header": False,
            "rom_code": ["bank0:$8485-$84A2"],
            "entry_condition": "room id $93 == 0x32 (reached only via exit-list target 0x32 from room 0x21 bottom)",
            "effect": "always rewrites $93 to 0x18 (room 0x18); when arrival screen_y ($A3) < 0x32 and "
                      "world_x hi ($9D) == 0 and world_x lo ($9C) < 0xC0, sets world_x lo = 0xC0 "
                      "(clamped landing in room 0x18); no T01 header load, no T02/T13 data.",
            "target_room": 24, "target_room_hex": "0x18",
            "spawn_rule": {"clamp_world_x_min_if_top": 192, "screen_y_lt": 50, "world_x_hi_eq": 0},
            "classification": "reachable_through_special_entry",
            "reachability_basis": "entered from room 0x21 bottom exit (0x21 reachable via 0x18 top exit "
                                  "world_x in (1400,1500]); redirects into room 0x18",
            "evidence": ["phase7:room_headers[room_id=0x32] anomaly", "fixed/bank0:$8485-$84A2",
                         "phase7:exit_lists[0x21][1] -> target 50 (0x32)"],
            "confidence": "high",
        },
        "0x33": {
            "entry_id": "0x33", "kind": "special_redirect_entry",
            "ordinary_room": False, "t01_pointer_hex": None,
            "rom_code": ["bank0:$84A5-$84AB", "bank0:$81C2-$81F0"],
            "entry_condition": "room id $93 == 0x33; only ROM reference is room 0x12 top exit record "
                               "$C787 threshold 65535 (selected when world_x > 4900); room 0x12 width is 96 "
                               "blocks = 3072 px, so the guard is unsatisfiable within room bounds",
            "effect": "JSR $81C2: clears $9D/$9F/$03C0/$03D7, sets world_x=$00A2 (162), screen_y=$0040 (64), "
                      "$91/$92=0, $03C6=0x01 and room $93=0x2E; enters room 0x2E",
            "target_room": 46, "target_room_hex": "0x2E",
            "spawn_rule": {"world_x": 162, "screen_y": 64},
            "classification": "unused_or_unreferenced",
            "reachability_basis": "ROM exit guard threshold 4900 exceeds room 0x12 max world_x 3072; "
                                  "no other reference exists (static unsatisfiable condition)",
            "evidence": ["phase7:room_headers anomaly room 0x33", "phase7:exit_lists[0x12][2] $C787",
                         "fixed:$C713-$C73B threshold selection", "bank0:$84A5-$84AB", "bank0:$81C2-$81F0"],
            "confidence": "high",
            "unresolved": ["Whether the guard was intended for an out-of-bounds/glitch state is not "
                           "established; the record condition is unsatisfiable with room 0x12 width 3072."],
        },
        "0x7A": {
            "entry_id": "0x7A", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E190-$E1AD", "bank_switched": 12,
            "entry_condition": "exit-list target 0x7A from room 0x00 bottom ($C73F, screen_y >= 0xBE); "
                               "the handler restores the saved room ($88) and screen_y ($89) written by "
                               "bank0 $8B89/$8B8F",
            "effect": "saves player state ($E129), clears $60-$89 ($E11F), runs bank 12 $8001, restores "
                      "($E142), sets room=$88, screen_y=$89",
            "branches": [
                {"condition": "dynamic saved room $88 (same room as caller)", "target_kind": "saved_room",
                 "target_room": None, "target_room_hex": None, "spawn_screen_y": "$89"},
            ],
            "classification": "unknown",
            "reachability_basis": "exit-list entry from room 0 bottom is ROM-defined but natural reachability "
                                  "of screen_y >= 190 in room 0 is not established (floor geometry); the "
                                  "saved-room path ($8B89) is linked to special T13 record-use handling",
            "evidence": ["fixed:$E190-$E1AD", "bank0:$8B89-$8B8F", "phase7:exit_lists[0x00][1] $C73F"],
            "confidence": "low",
            "unresolved": ["Natural trigger condition for room 0 bottom exit / saved $88/$89 path is not "
                           "fully resolved; bank-12 subgame body is out of presentation scope."],
        },
        "0x7B": {
            "entry_id": "0x7B", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E350-$E371", "bank_switched": 9,
            "entry_condition": "exit-list target 0x7B from room 0x22 top ($C811, world_x > 1000) OR the "
                               "$03CA secret combo in room 0 selecting offset 2? (0x79 + $03CA produces "
                               "0x7C..0x7F only; 0x7B is exit-list only)",
            "effect": "runs bank 9 $8001 then returns to room 0x22 at world_x 1046, screen_y 176",
            "branches": [
                {"condition": "unconditional return after bank 9 subgame", "target_room": 34,
                 "target_room_hex": "0x22", "spawn_world_x": 1046, "spawn_screen_y": 176,
                 "literal_hex": "$0416", "evidence_cpu": "$E350-$E371"},
                {"condition": "alternate static code path $E372-$E382 (not referenced by dispatch)",
                 "target_room": 34, "target_room_hex": "0x22", "spawn_world_x": 1010,
                 "spawn_screen_y": 176, "literal_hex": "$03F2", "evidence_cpu": "$E372-$E382",
                 "reachable_from_dispatch": False},
            ],
            "classification": "reachable_through_special_entry",
            "reachability_basis": "room 0x22 is reachable via room 0x24 -> 0x23 -> 0x22 when room 0x20 "
                                  "scripted door 7 (record 62) is used; exit from 0x22 top returns to 0x22",
            "evidence": ["fixed:$E350-$E371", "fixed:$E372-$E382", "phase7:exit_lists[0x22][1] $C811",
                         "bank0:$83F8-$8441 stub dispatch"],
            "confidence": "high",
            "unresolved": ["Bank-9 minigame body is not reconstructed in Phase 24-27."],
        },
        "0x7C": {
            "entry_id": "0x7C", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E2F6-$E34F", "bank_switched": 11,
            "entry_condition": "exit-list target 0x7C from room 0x1D top ($C7E1, world_x > 300) OR "
                               "$03CA == 3 secret combo in room 0 (A+B+Direction at room 0 spot) before an exit",
            "effect": "selects bank 11 subgame input from $03CA / world_x hi==$FF / inventory record $25; "
                      "runs bank 11 $8001; result A: 0 -> room 0x1D (world_x 1784, screen_y 144); "
                      "nonzero -> room 0x2C (world_x 992, screen_y 160)",
            "branches": [
                {"condition": "bank-11 result == 0", "target_room": 29, "target_room_hex": "0x1D",
                 "spawn_world_x": 1784, "spawn_screen_y": 144, "literal_hex": "$06F8,$90",
                 "evidence_cpu": "$E33F-$E34F"},
                {"condition": "bank-11 result != 0", "target_room": 44, "target_room_hex": "0x2C",
                 "spawn_world_x": 992, "spawn_screen_y": 160, "literal_hex": "$03E0,$A0",
                 "evidence_cpu": "$E32E-$E33E"},
            ],
            "classification": "reachable_through_special_entry",
            "reachability_basis": "entry room 0x1D natural via 0x13 top exit; outcome to 0x2C depends on "
                                  "bank-11 minigame result (branch condition decoded, outcome not observed)",
            "evidence": ["fixed:$E2F6-$E34F", "phase7:exit_lists[0x1D][1] $C7E1",
                         "bank0:$83F8-$8441 stub dispatch", "bank0:$8A63-$8AA2 $03CA combo"],
            "confidence": "medium",
            "unresolved": ["Bank-11 minigame body/result distribution not reconstructed; $03CA combo is a "
                           "special input mechanism in room 0."],
        },
        "0x7D": {
            "entry_id": "0x7D", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E25D-$E2F5", "bank_switched": 13,
            "entry_condition": "exit-list target 0x7D from room 0x2E top ($C859, world_x <= 200; also the "
                               "in-room mine-cart trigger $99A2 sets anim_state $1D and drives this top exit) "
                               "OR $03CA == 4 secret combo",
            "effect": "runs bank 13 $8013 mine-cart minigame; result A selects destination",
            "branches": [
                {"condition": "result == 0", "target_room": 46, "target_room_hex": "0x2E",
                 "spawn_world_x": 162, "spawn_screen_y": 64, "literal_hex": "$00A2,$40",
                 "evidence_cpu": "$E274-$E29A"},
                {"condition": "result == 1", "target_room": 46, "target_room_hex": "0x2E",
                 "spawn_world_x": 1488, "spawn_screen_y": 40, "literal_hex": "$05D0,$28",
                 "extra_state": "JSR $D0C8(A=3)", "evidence_cpu": "$E285-$E29A"},
                {"condition": "result == 2", "target_room": 18, "target_room_hex": "0x12",
                 "spawn_world_x": 2832, "spawn_screen_y": 96, "literal_hex": "$0B10,$60",
                 "extra_state": "$03D7=2", "evidence_cpu": "$E29F-$E2B4"},
                {"condition": "result == 3", "target_room": 24, "target_room_hex": "0x18",
                 "spawn_world_x": 2028, "spawn_screen_y": 120, "literal_hex": "$07EC,$78",
                 "extra_state": "$CF/$D0/$D1=0", "evidence_cpu": "$E2B9-$E2D1"},
                {"condition": "result >= 4 (default)", "target_room": 30, "target_room_hex": "0x1E",
                 "spawn_world_x": 16, "spawn_screen_y": 29, "literal_hex": "$0010,$1D",
                 "extra_state": "$CF=0x1E,$D0=1,$D1=1,$AC=0,JSR $D0C8(A=5)", "evidence_cpu": "$E2D2-$E2F5"},
            ],
            "classification": "reachable_through_special_entry",
            "reachability_basis": "entry room 0x2E reachable via natural route D3; mine-cart trigger $99A2 "
                                  "active at world_x<0x87; special outcome branches static only",
            "evidence": ["fixed:$E25D-$E2F5", "phase7:exit_lists[0x2E][0] $C859",
                         "bank0:$99A2-$99F7 mine_cart_trigger", "bank0:$83F8-$8441 stub dispatch"],
            "confidence": "medium",
            "unresolved": ["Bank-13 mine cart minigame body/result distribution not reconstructed."],
        },
        "0x7E": {
            "entry_id": "0x7E", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E1E7-$E25C", "bank_switched": 14,
            "entry_condition": "exit-list target 0x7E from room 0x13 bottom ($C793) or room 0x1E top "
                               "($C7F0, world_x > 2500) OR $03CA == 5 secret combo",
            "effect": "runs bank 14 $8001; result A selects destination",
            "branches": [
                {"condition": "result == 2", "target_room": 31, "target_room_hex": "0x1F",
                 "spawn_world_x": 50, "spawn_screen_y": 1, "literal_hex": "$0032,$01",
                 "extra_state": "$C5=0,$C6=0,$C0=$B0,$C3/$C4=$BD16", "evidence_cpu": "$E1FA-$E222"},
                {"condition": "result == 3", "target_room": 29, "target_room_hex": "0x1D",
                 "spawn_world_x": 20, "spawn_screen_y": 1, "literal_hex": "$0014,$01",
                 "extra_state": "$C5=$E5,$C6=$FF,$C0=$90,$C3/$C4=$BD16", "evidence_cpu": "$E223-$E24B"},
                {"condition": "default", "target_room": 19, "target_room_hex": "0x13",
                 "spawn_world_x": 400, "spawn_screen_y": 80, "literal_hex": "$0190,$50",
                 "evidence_cpu": "$E24C-$E25C"},
            ],
            "classification": "reachable_through_special_entry",
            "reachability_basis": "entry room 0x13 naturally observed via 0x0F bottom-left probe (tick 1522, "
                                  "frame 2421) and 0x1E top static route",
            "evidence": ["fixed:$E1E7-$E25C", "phase7:exit_lists[0x13][1] $C793",
                         "phase7:exit_lists[0x1E][2] $C7F0", "bank0:$83F8-$8441 stub dispatch"],
            "confidence": "medium",
            "unresolved": ["Bank-14 minigame body/result distribution not reconstructed."],
        },
        "0x7F": {
            "entry_id": "0x7F", "kind": "special_stub_handler",
            "ordinary_room": False, "handler_cpu": "$E1AE-$E1E6", "bank_switched": 10,
            "entry_condition": "exit-list target 0x7F from room 0x1A bottom ($C7CF, world_x > 1160) OR "
                               "$03CA == 6 secret combo",
            "effect": "runs bank 10 $8001; result A: 0 -> room 0x1A (world_x 1140, screen_y 80); "
                      "nonzero -> room 0x12 (world_x 790, screen_y 128)",
            "branches": [
                {"condition": "result == 0", "target_room": 26, "target_room_hex": "0x1A",
                 "spawn_world_x": 1140, "spawn_screen_y": 80, "literal_hex": "$0474,$50",
                 "evidence_cpu": "$E1C3-$E1E6"},
                {"condition": "result != 0", "target_room": 18, "target_room_hex": "0x12",
                 "spawn_world_x": 790, "spawn_screen_y": 128, "literal_hex": "$0316,$80",
                 "evidence_cpu": "$E1C3-$E1E6"},
            ],
            "classification": "reachable_through_special_entry",
            "reachability_basis": "entry room 0x1A reachable via 0x1F top / 0x1B top; special outcome static only",
            "evidence": ["fixed:$E1AE-$E1E6", "phase7:exit_lists[0x1A][2] $C7CF",
                         "bank0:$83F8-$8441 stub dispatch"],
            "confidence": "medium",
            "unresolved": ["Bank-10 minigame body/result distribution not reconstructed."],
        },
        "rom_signature_checks": checks,
    }


def build_secret_combo_condition(ir: dict[str, Any]) -> dict[str, Any]:
    bitpos = ir.get("input", {}).get("action_bit_positions", {})
    return {
        "kind": "special_input_combo",
        "room": 0,
        "room_guard": "$93 == 0x00",
        "input_guard": "$0D & 0xF0 == 0xC0 (A+B held)",
        "overlap": {"routine": "$F84C", "center_x": 0x0120, "center_y": 0xB0, "half_x": 8, "half_y": 8},
        "effect": "$03CA = 3/4/5/6 selected by direction bits ($0D & 0x04/0x08/0x01/0x02); the "
                  "next exit transition computes room id $79 + $03CA = 0x7C..0x7F and dispatches "
                  "the corresponding special stub",
        "template_value_map": {
            "0x03CA_3": "stub 0x7C", "0x03CA_4": "stub 0x7D",
            "0x03CA_5": "stub 0x7E", "0x03CA_6": "stub 0x7F",
        },
        "input_bit_positions_ir": bitpos,
        "evidence": ["bank0:$8A63-$8AA2", "bank0:$83F8-$8441", "phase7:room 0 room script/map"],
        "confidence": "high",
    }


def build_world_graph() -> dict[str, Any]:
    rom_path = REPO_ROOT / ROM_REL
    rom = rom_path.read_bytes()
    if hashlib.sha256(rom).hexdigest() != ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    inv = load_json(PHASE7)
    v15 = load_json(V15_IR)
    t13_doc = load_json(PHASE13A / "rom_t13_item_records.json")
    hidden_doc = load_json(PHASE13A / "rom_hidden_secret_table.json")
    desc_doc = load_json(PHASE13A / "rom_room_descriptions.json")
    crosswalk = load_json(REPO_ROOT / "docs/phase-13a/GAMEPLAY_REGION_ROOM_CROSSWALK.json")

    headers = {int(h["room_id"]): h for h in inv["room_headers"] if h.get("room_id") is not None}
    maps = {int(m["room_id"]): m for m in inv["room_maps"]}
    t02_entries = inv["t02_script_table"]["entries"]
    t02_by_room: dict[int, list[dict]] = defaultdict(list)
    for e in t02_entries:
        t02_by_room[int(e["room_id"])].append(e)
    t13_records = {int(r["record_index"]): r for r in t13_doc["records"]}
    t13_by_room: dict[int, list[int]] = defaultdict(list)
    for r in t13_doc["records"]:
        if int(r["room_id"]) < 50:
            t13_by_room[int(r["room_id"])].append(int(r["record_index"]))
    secret_by_room: dict[int, list[dict]] = defaultdict(list)
    for e in hidden_doc["entries"]:
        secret_by_room[int(e["room_id"])].append(e)
    desc_by_room = {int(r["room_id"]): r for r in desc_doc["rooms"]}
    inline_chr = inv["inline_chr_lists"]
    exit_lists = inv["exit_lists"]
    scripted = inv["scripted_transitions"]
    special = build_special_entries(rom)

    # natural evidence
    natural = collect_natural_evidence()
    observed_rooms = set(natural["observed_ordinary_rooms"])
    observed_trans = natural["observed_transitions"]

    # ---- IR handler / door / lift maps ----------------------------------
    handlers_by_index = {int(h["handler_index"]): h for h in v15["resources"]["item_use_handlers"]}
    records_by_index = t13_records
    flag_to_door_record: dict[int, int] = {}
    for rec_idx, hrec in records_by_index.items():
        if int(hrec["item_use_handler_index"]) == 1:
            flag_to_door_record[int(hrec["special_flag_index"])] = rec_idx
    door_values = load_json(REPO_ROOT / "output/semantic-model-v2/phase-20-23/assets/tables/t13_door_transitions.json")["values"]
    door_stride = 13

    def door_entry(flag_idx: int) -> dict[str, Any]:
        off = (flag_idx + 1) * door_stride
        rec = door_values[off:off + door_stride]
        return {
            "entry_index": flag_idx + 1,
            "trigger_x": rec[0] | (rec[1] << 8), "trigger_y": rec[2], "source_room": rec[3],
            "spawn_world_x": rec[4] | (rec[5] << 8), "spawn_screen_y": rec[6],
            "dest_room": rec[7], "flag_index": rec[8],
            "tile_x": rec[9], "tile_y": rec[10], "patch_a": rec[11], "patch_b": rec[12],
        }

    # ---- transitions -----------------------------------------------------
    transitions: list[dict[str, Any]] = []
    trans_by_id: dict[str, dict[str, Any]] = {}

    def add_transition(t: dict[str, Any]) -> None:
        if t["id"] in trans_by_id:
            raise SystemExit(f"duplicate transition id {t['id']}")
        transitions.append(t)
        trans_by_id[t["id"]] = t

    def observed_evidence_for_edge(src: int, dst: int) -> list[dict[str, Any]]:
        out = []
        for tr in observed_trans:
            if int(tr["from_room"]) == src and int(tr["to_room"]) == dst:
                out.append({"capture": tr["capture"], "frame": tr["frame"], "tick": tr["tick"],
                            "commit_world_x_prev": tr["commit_world_x_prev"],
                            "arrival_world_x": tr["arrival_world_x"],
                            "arrival_screen_y": tr["arrival_screen_y"]})
        return out

    # 1) Exit-list records (50 ordinary rooms)
    exit_record_lookup: dict[tuple[int, int, str], str] = {}
    for room_hex in ROOM_SLOT_ORDER:
        rid = int(room_hex, 16)
        hdr = headers[rid]
        width_px = int(hdr["width_in_4tile_blocks"]) * 32
        prev_threshold = {"top": -1, "bottom": -1}
        for rec in exit_lists[room_hex]:
            side = "top" if int(rec["list_index"]) == 1 else "bottom"
            prev = prev_threshold[side]
            threshold = int(rec["threshold"])
            target = int(rec["target_room"])
            prev_threshold[side] = threshold
            if target == 0xFF:
                continue
            tid = f"exit.0x{rid:02X}.{side}.{rec['record_cpu'].replace('$','').lower()}"
            max_in_room = min(threshold, width_px)
            sat = max_in_room > prev
            target_is_special = target >= 0x32 and target not in range(50)
            t = {
                "id": tid,
                "kind": "exit_list",
                "transition_type": f"exit_list_{side}",
                "source": {"node": f"room:0x{rid:02X}", "room_id": rid},
                "source_room": rid, "source_room_hex": f"0x{rid:02X}",
                "source_exit": {
                    "exit_list": side, "list_pointer_cpu": rec["pointer_cpu"],
                    "record_cpu": rec["record_cpu"], "threshold": threshold,
                    "threshold_hex": f"${threshold:04X}", "raw_record_hex": rec["raw_record_hex"],
                    "selection_order": "first record with threshold >= world_x",
                },
                "target": ({"node": f"special:0x{target:02X}", "special_entry": f"0x{target:02X}",
                            "room_id": None} if target_is_special else
                           {"node": f"room:0x{target:02X}", "room_id": target}),
                "target_room": None if target_is_special else target,
                "target_room_hex": None if target_is_special else f"0x{target:02X}",
                "target_special": f"0x{target:02X}" if target_is_special else None,
                "conditions": [
                    {"kind": "exit_zone", "side": side,
                     "player_screen_y": ">= 0xBE" if side == "bottom" else "< 0x1C",
                     "player_lock": "must be 0 (cleared outside exit zones $83E4)"},
                    {"kind": "world_x_range", "field": "player.world_x",
                     "previous_record_threshold": prev, "threshold": threshold,
                     "range": (f"world_x <= {threshold}" if prev < 0 else
                               f"{prev} < world_x <= {threshold}"),
                     "room_width_px": width_px,
                     "satisfiable_in_room_bounds": sat},
                ],
                "requires_items": [], "requires_flags": [],
                "one_way": None, "reverse_transition_ids": [],
                "state_carried": ["player.world_x", "player.screen_y", "room_visit_flags", "inventory",
                                  "score", "progress flags", "T02/T13 state"],
                "state_reset": ["scroll window", "T02 init handlers", "oam cursor/frame transient"],
                "state_effects": [
                    "C500 ordinary room load (14 ticks for reconstructed scenes)",
                    "world_x adjusted by header start-coord delta (old_wx + old_start - new_start)",
                    "room visit reward $F8E6", "deferred song request $84CF",
                    "room entry init ($84C2-$84CC, $8782)",
                ],
                "rom_evidence": [
                    f"phase7:exit_lists[{room_hex}] {rec['record_cpu']}",
                    "fixed:$C713-$C73B exit-list selection",
                    "fixed:$83A0-$83F0 top/bottom exit commit",
                    "fixed:$C500-$C712 ordinary room load",
                ],
                "validation_status": ("statically_unsatisfiable_condition" if not sat else
                                      ("naturally_observed" if observed_evidence_for_edge(rid, target) else
                                       "statically_defined")),
                "reachability_evidence": observed_evidence_for_edge(rid, target),
                "confidence": "high" if sat else "high",
                "unresolved": ([] if sat else [
                    f"threshold {threshold} is not selectable: previous threshold {prev} >= room width "
                    f"{width_px}px; record $C787 target 0x33 is unreachable under room bounds"]),
            }
            if not sat:
                t["conditions"][1]["note"] = "unsatisfiable for any world_x within 0..room_width_px"
            exit_record_lookup[(rid, rec["list_index"], rec["record_cpu"])] = tid
            add_transition(t)

    # 2) Scripted transitions ($A5E1, 31 records)
    for rec in scripted:
        idx = int(rec["record_index"])
        src = int(rec["source_room"])
        dst = int(rec["dest_room"])
        flag = int(rec["flag_index"])
        tid = f"scripted.0x{src:02X}.to.0x{dst:02X}.rec{idx:02d}"
        conditions: list[dict[str, Any]] = [
            {"kind": "player_use_animation", "player_anim_state": "0x11", "player_anim_index": 0,
             "queue_f2": 0, "note": "inventory_and_use calls scene transition check only in use state 0x11 "
                                     "with anim_index 0 and queue idle"},
            {"kind": "position_trigger", "overlap": "$F81A", "trigger_x": int(rec["trigger_x"]),
             "trigger_y": int(rec["trigger_y"]), "x_half_extent": 9, "y_extent": 26,
             "source_room": src},
        ]
        requires_items: list[int] = []
        requires_flags: list[str] = []
        state_effects: list[str] = [
            f"spawn world_x={int(rec['dest_camera'])}, screen_y={int(rec['dest_a3'])}",
            "SFX 15 ($F98D A=15)", "room visit reward $F8E6", "deferred song request for target room",
            "$03C6=1 (absolute spawn world_x kept across C500)", "C500 ordinary room load",
        ]
        unresolved: list[str] = []
        if flag != 0xFF:
            rec_idx = flag_to_door_record.get(flag)
            de = door_entry(flag)
            if rec_idx is None:
                raise SystemExit(f"scripted flag {flag} has no door item record")
            requires_items.append(rec_idx)
            requires_flags.append(f"progress.visited_flag{flag}")
            conditions.append({
                "kind": "door_key_unlock",
                "flag_var": f"progress.visited_flag{flag}",
                "flag_index": flag,
                "set_by_item_record": rec_idx,
                "item_text": records_by_index[rec_idx]["item_text"],
                "item_placement_room": int(records_by_index[rec_idx]["room_id"]),
                "item_placement_room_hex": f"0x{int(records_by_index[rec_idx]['room_id']):02X}",
                "handler_index": 1,
                "handler_cpu": "$8C80-$8CF1",
                "required_room": src,
                "door_trigger": {"center_x": de["trigger_x"], "trigger_y": de["trigger_y"],
                                 "half_x": 9, "y_extent": 26},
                "door_tile_updates": [
                    {"patch": de["patch_a"], "x_arg": de["tile_x"], "y_arg": de["tile_y"]},
                    {"patch": de["patch_b"], "x_arg": de["tile_x"], "y_arg": (de["tile_y"] + 1) & 0xFF},
                ] if de["patch_a"] or de["patch_b"] else [],
                "note": "item must be present in active inventory slot (queue.b3) and used at the door "
                        "overlap; sets visited_flag + enqueues two $9754 tile patches",
            })
            state_effects.append(f"door unlock flag progress.visited_flag{flag} via item record {rec_idx}")
        else:
            conditions.append({"kind": "no_flag_prerequisite", "flag_index": 255,
                               "note": "record 8+ records have flag_index $FF: $A56B skips the $073D check"})
        # tail semantics (resolved in Phase 24-27)
        tail = rec.get("raw_tail_hex", "")
        tail_info = {
            "raw_tail_hex": tail,
            "resolved_semantics": "door table bytes 9..12 = tile_x, tile_y, patch_a, patch_b used by handler 1 "
                                  "$9754 tile updates; zero for records without door tiles",
            "bytes": [int(tail[i:i + 2], 16) for i in range(0, min(8, len(tail)), 2)] if tail else [],
        }
        if idx >= 8 and tail and set(tail) != {"0"}:
            unresolved.append(f"unexpected non-zero tail for record {idx}: {tail}")
        t = {
            "id": tid,
            "kind": "scripted_transition",
            "transition_type": ("scripted_door_transition" if flag != 0xFF else "scripted_transition"),
            "source": {"node": f"room:0x{src:02X}", "room_id": src},
            "source_room": src, "source_room_hex": f"0x{src:02X}",
            "source_exit": {"record_index": idx, "record_cpu": rec["cpu_address"],
                            "trigger_x": int(rec["trigger_x"]), "trigger_y": int(rec["trigger_y"])},
            "target": {"node": f"room:0x{dst:02X}", "room_id": dst},
            "target_room": dst, "target_room_hex": f"0x{dst:02X}", "target_special": None,
            "conditions": conditions,
            "requires_items": requires_items, "requires_flags": requires_flags,
            "spawn": {"world_x": int(rec["dest_camera"]), "screen_y": int(rec["dest_a3"])},
            "one_way": None, "reverse_transition_ids": [],
            "state_carried": ["inventory", "score", "progress flags", "T02/T13 state"],
            "state_reset": ["scroll window", "T02 init handlers", "$03C6 cleared by C500"],
            "state_effects": state_effects,
            "tail": tail_info,
            "rom_evidence": [
                f"phase7:scripted_transitions[{idx}] {rec['cpu_address']}",
                "bank0:$A54D-$A5C8 scripted transition scan",
                "bank0:$A575-$A5C5 trigger F81A + spawn + SFX15 + $83F2",
                "bank0$8C80-$8CF1 item handler 1 (door flag + tile patches)" if flag != 0xFF else
                "bank0:$A56B-$A573 flag $FF skip",
                f"fixed:$A5D4+13*{flag + 1 if flag != 0xFF else 0} door table" if flag != 0xFF else
                "fixed:$A5E1 scripted table",
            ],
            "validation_status": ("naturally_observed" if observed_evidence_for_edge(src, dst) else
                                  ("statically_defined_item_conditional" if flag != 0xFF else
                                   "statically_defined_unconditional")),
            "reachability_evidence": observed_evidence_for_edge(src, dst),
            "confidence": "high",
            "unresolved": unresolved,
        }
        add_transition(t)

    # 3) Special entry transitions (entries from exit lists already added; add combo entries)
    combo = build_secret_combo_condition(v15)
    stub_by_offset = {3: "0x7C", 4: "0x7D", 5: "0x7E", 6: "0x7F"}
    for off, stub in stub_by_offset.items():
        tid = f"combo.room0.03ca{off}.to.{stub}"
        add_transition({
            "id": tid, "kind": "secret_combo_entry", "transition_type": "special_entry_condition",
            "source": {"node": "room:0x00", "room_id": 0}, "source_room": 0, "source_room_hex": "0x00",
            "source_exit": {"mechanism": "special input combo at room 0 spot", "03ca_value": off},
            "target": {"node": f"special:{stub}", "special_entry": stub, "room_id": None},
            "target_room": None, "target_room_hex": None, "target_special": stub,
            "conditions": [dict(combo, target_03ca_value=off,
                                note="requires A+B+direction at room 0 spot and a subsequent room exit "
                                     "transition; $83F8 adds $79 to $03CA selecting the stub")],
            "requires_items": [], "requires_flags": [],
            "one_way": True, "reverse_transition_ids": [],
            "state_carried": ["inventory", "score", "progress flags"], "state_reset": ["subgame state"],
            "state_effects": [f"dispatch special stub {stub}"],
            "rom_evidence": ["bank0:$8A63-$8AA2", "bank0:$83F8-$8441"],
            "validation_status": "statically_defined_special_input", "reachability_evidence": [],
            "confidence": "high", "unresolved": [],
        })
    # 4) Special entry outcome/redirect transitions
    for entry_id, se in special.items():
        if entry_id == "rom_signature_checks":
            continue
        if se["kind"] == "special_redirect_entry":
            tid = f"redirect.{entry_id}"
            add_transition({
                "id": tid, "kind": "special_redirect", "transition_type": "special_redirect",
                "source": {"node": f"special:{entry_id}", "special_entry": entry_id, "room_id": None},
                "source_room": None, "source_room_hex": None,
                "source_exit": {"handler": se["rom_code"]},
                "target": {"node": f"room:0x{se['target_room']:02X}", "room_id": se["target_room"]},
                "target_room": se["target_room"], "target_room_hex": se["target_room_hex"],
                "target_special": None,
                "conditions": [{"kind": "special_entry_redirect", "entry": entry_id,
                                "entry_condition": se["entry_condition"]}],
                "requires_items": [], "requires_flags": [],
                "one_way": True, "reverse_transition_ids": [],
                "state_carried": ["inventory", "score", "progress flags"],
                "state_reset": ["room entry init"],
                "state_effects": [se["effect"]],
                "rom_evidence": se["rom_code"] + se["evidence"],
                "validation_status": ("statically_unsatisfiable_condition" if entry_id == "0x33"
                                      else "statically_defined"),
                "reachability_evidence": [], "confidence": se["confidence"],
                "unresolved": se.get("unresolved", []),
            })
            continue
        # special stub outcomes
        for bi, br in enumerate(se.get("branches", [])):
            if br.get("target_room") is None:
                continue
            tid = f"stub.{entry_id}.branch{bi}.to.0x{br['target_room']:02X}"
            add_transition({
                "id": tid, "kind": "special_stub_result", "transition_type": "special_stub_result",
                "source": {"node": f"special:{entry_id}", "special_entry": entry_id, "room_id": None},
                "source_room": None, "source_room_hex": None,
                "source_exit": {"handler_cpu": se.get("handler_cpu"), "branch_index": bi,
                                "branch_condition": br["condition"]},
                "target": {"node": f"room:0x{br['target_room']:02X}", "room_id": br["target_room"]},
                "target_room": br["target_room"], "target_room_hex": br["target_room_hex"],
                "target_special": None,
                "conditions": [{"kind": "special_stub_result", "entry": entry_id,
                                "branch_condition": br["condition"],
                                "outcome_dependency": "bank minigame result register"},
                               {"kind": "entry_condition", "entry": entry_id,
                                "condition": se["entry_condition"]}],
                "requires_items": [], "requires_flags": [],
                "spawn": {"world_x": br["spawn_world_x"], "screen_y": br["spawn_screen_y"],
                          "literal_hex": br.get("literal_hex")},
                "extra_state": br.get("extra_state"),
                "one_way": None, "reverse_transition_ids": [],
                "state_carried": ["inventory", "score", "progress flags"],
                "state_reset": ["subgame state", "room entry init"],
                "state_effects": [se["effect"], br.get("extra_state") or "no extra state"],
                "rom_evidence": [f"fixed:{br.get('evidence_cpu', se.get('handler_cpu'))}",
                                 "fixed:$E190-$E382 special stubs"] + se["evidence"],
                "validation_status": "statically_defined_result_conditional",
                "reachability_evidence": [],
                "confidence": se["confidence"], "unresolved": se.get("unresolved", []),
            })

    # 5) Item-use gates (world-state changes / prerequisites)
    item_gates: list[dict[str, Any]] = []
    for hidx in sorted(handlers_by_index):
        h = handlers_by_index[hidx]
        recs = [int(r) for r in h.get("item_records", [])]
        gate = {
            "id": f"item_gate.handler{hidx:02d}",
            "handler_index": hidx, "handler_cpu": h.get("handler_cpu"),
            "kind": h.get("kind"), "classification": h.get("classification"),
            "item_records": recs,
            "required_room": h.get("required_room"),
            "hitbox": h.get("hitbox"),
            "set_vars": h.get("set_vars", []), "inc_vars": h.get("inc_vars", []),
            "visited_flag_index": h.get("visited_flag_index"),
            "deferred_tile_updates": h.get("deferred_tile_updates", []),
            "score_add": h.get("score_add"),
            "notes": h.get("notes", ""),
            "evidence": h.get("evidence", []),
        }
        # attach placements for item records
        placements = []
        for r in recs:
            rr = records_by_index.get(r)
            if rr:
                placements.append({
                    "record_index": r, "item_text": rr["item_text"],
                    "room_id": int(rr["room_id"]),
                    "room_hex": (f"0x{int(rr['room_id']):02X}" if int(rr["room_id"]) < 50 else "0xFF"),
                    "world_x": int(rr["world_x"]), "screen_y": int(rr["screen_y"]),
                    "special_flag_index": int(rr["special_flag_index"]),
                })
        gate["record_placements"] = placements
        if hidx == 1:
            gate["gates"] = [
                {"flag_index": f, "flag_var": f"progress.visited_flag{f}",
                 "item_record": rec, "source_room": door_entry(f)["source_room"],
                 "dest_room": door_entry(f)["dest_room"],
                 "scripted_transition_id": next((t["id"] for t in transitions
                                                 if t["kind"] == "scripted_transition"
                                                 and t["source_room"] == door_entry(f)["source_room"]
                                                 and t["target_room"] == door_entry(f)["dest_room"]
                                                 and t["requires_items"] == [rec]), None),
                 "door_trigger": {"x": door_entry(f)["trigger_x"], "y": door_entry(f)["trigger_y"]}}
                for f, rec in sorted(flag_to_door_record.items())
            ]
        elif hidx == 3:
            lift_rooms = load_json(REPO_ROOT / "output/semantic-model-v2/phase-20-23/assets/tables/script_lift_rooms.json")["values"]
            gate["gates"] = [
                {"flag_index": r["special_flag_index"],
                 "flag_var": f"script.special_flag_{r['special_flag_index']:02d}",
                 "item_record": r["record_index"], "item_room": int(r["room_id"]),
                 "lift_table_row": r["special_flag_index"],
                 "required_room": lift_rooms[int(r["special_flag_index"]) * 6] if
                 int(r["special_flag_index"]) * 6 < len(lift_rooms) else None,
                 "lift_world_x": (lift_rooms[int(r["special_flag_index"]) * 6 + 1] |
                                  (lift_rooms[int(r["special_flag_index"]) * 6 + 2] << 8))
                 if int(r["special_flag_index"]) * 6 + 2 < len(lift_rooms) else None}
                for r in placements
            ]
        elif hidx == 31:
            gate["gates"] = [{
                "id": "mine_lift_power",
                "item_record": 2, "item_text": records_by_index[2]["item_text"],
                "item_room": int(records_by_index[2]["room_id"]),
                "required_room": 45,
                "trigger": {"center_x": 1017, "center_y": 160, "half_x": 24, "half_y": 10},
                "set_vars": ["elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                             "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled"],
                "effect": "sets all four mine lift enable flags $0738-$073B to 1",
                "natural_observation": "D3 tick 5264: wrench record 2 used at room 0x2D control machine; "
                                       "flags [0,0,0,0] -> [1,1,1,1]; then lift $0738 ridden and room 0x2E entered",
            }]
        elif hidx in (6, 25, 7, 23, 18, 8, 13, 24):
            gate["gates"] = [{
                "id": {6: "room11_bridge_repair", 25: "room2f_dynamite_blast", 7: "room18_beanstalk",
                       23: "room18_shamrock_place", 18: "room16_pickaxe", 8: "room18_salt",
                       13: "room23_rug", 24: "room06_cymbals"}[hidx],
                "item_record": recs[0] if recs else None,
                "required_room": h.get("required_room"),
                "set_vars": h.get("set_vars", []),
                "deferred_tile_updates": h.get("deferred_tile_updates", []),
                "note": "item-use world effect; see handler notes/evidence",
            }]
        item_gates.append(gate)

    # ---- one-way / reverse analysis -------------------------------------
    room_edges = defaultdict(set)
    for t in transitions:
        if t["kind"] in ("exit_list", "scripted_transition") and \
                t["source_room"] is not None and t["target_room"] is not None:
            room_edges[(t["source_room"], t["target_room"])].add(t["id"])
    for t in transitions:
        if t["kind"] in ("exit_list", "scripted_transition") and \
                t["source_room"] is not None and t["target_room"] is not None:
            rev = sorted(room_edges.get((t["target_room"], t["source_room"]), set()))
            # exclude self reference from reverse list unless self-loop
            t["reverse_transition_ids"] = [x for x in rev if x != t["id"]]
            t["self_loop"] = t["source_room"] == t["target_room"]
            t["one_way"] = not bool(t["reverse_transition_ids"]) and not t["self_loop"]
        else:
            # special transitions: determine if a reverse existence path exists directly
            t["one_way"] = t.get("one_way")
            if t["one_way"] is None:
                t["one_way"] = False

    # ---- rooms inventory -------------------------------------------------
    scenes_by_room = {int(s["room_id"]): s for s in v15["scenes"] if "room_id" in s}
    v15_pres_rooms = {int(k) for k in v15["presentation"]["rooms"].keys()}
    v16_pres_rooms = set(scenes_by_room)  # all 8 scenes presented in v0.16
    phase13_static = {17, 45, 46, 47}
    region_by_room: dict[int, str] = {}
    for reg in crosswalk.get("regions", []):
        for rid in reg.get("candidate_rooms", []):
            region_by_room[int(rid)] = reg.get("name")
    rooms_out = []
    for room_hex in ROOM_SLOT_ORDER:
        rid = int(room_hex, 16)
        hdr = headers[rid]
        mp = maps.get(rid, {})
        desc = desc_by_room.get(rid, {})
        t02 = t02_by_room.get(rid, [])
        t13s = t13_by_room.get(rid, [])
        hidden = secret_by_room.get(rid, [])
        chr_info = inline_chr.get(room_hex, {})
        scene = scenes_by_room.get(rid)
        rooms_out.append({
            "room_id": rid, "room_id_hex": room_hex, "ordinary_room": True,
            "description_text": desc.get("decoded_text"),
            "description_text_pointer": desc.get("description_text_pointer"),
            "region": region_by_room.get(rid),
            "rom": {
                "t01_pointer_hex": hdr["header_pointer"],
                "header_cpu": hdr["header_pointer"], "header_bank": 1,
                "raw_header_hex": hdr["raw_header_hex"],
                "width_in_4tile_blocks": hdr["width_in_4tile_blocks"],
                "width_pixels": int(hdr["width_in_4tile_blocks"]) * 32,
                "height_pixels": 192,
                "start_coord_word": hdr["start_coord_word"],
                "start_coord_hex": hdr["start_coord_word_hex"],
                "map": {
                    "in_rom": rid in maps and bool(mp.get("pointer_cpu")),
                    "pointer_cpu": mp.get("pointer_cpu"), "bank": mp.get("bank", 2),
                    "byte_count": mp.get("byte_count"),
                    "width_in_4tile_blocks": mp.get("width_in_4tile_blocks"),
                    "unique_descriptor_count": mp.get("unique_descriptor_count"),
                    "max_descriptor_index": mp.get("max_descriptor_index"),
                    "raw_map_sha256": hashlib.sha256(bytes.fromhex(mp.get("raw_map_hex", ""))).hexdigest()
                    if mp.get("raw_map_hex") else None,
                },
                "descriptor_table_pointer": hdr["descriptor_table_pointer"],
                "descriptor_table_bank": hdr["descriptor_table_bank"],
                "palette_block_pointer": hdr["palette_block_pointer"],
                "inline_chr_list_pointer": hdr["inline_chr_list_pointer"],
                "aux_pointer_1": hdr["aux_pointer_1"],
                "aux_pointer_2": hdr["aux_pointer_2"],
                "exit_list_pointer_top": hdr["exit_list_pointer_1"],
                "exit_list_pointer_bottom": hdr["exit_list_pointer_2"],
            },
            "static_extraction": {
                "rom_map_present": rid in maps,
                "inline_chr_entry_count": int(chr_info.get("entry_count", 0)),
                "t02_script_entry_count": len(t02),
                "t13_object_record_indices": sorted(t13s),
                "t13_object_record_count": len(t13s),
                "hidden_secret_count": len(hidden),
                "hidden_secret_entries": [{"table_index": e["table_index"], "world_x": e["world_x"],
                                           "screen_y": e["screen_y"]} for e in hidden],
                "phase13_static_full_room_data_extracted": rid in phase13_static,
                "phase13_static_room_json": f"output/semantic-model-v2/phase-13-static/rooms/room_{rid:02x}.json"
                if rid in phase13_static else None,
                "game_ir_assets_extracted": rid in scenes_by_room,
                "room_script_stream_entry_count": (len(((scene or {}).get("room_script_stream") or {}).get("entries", []))
                                                   if scene else None),
            },
            "semantic_and_presentation": {
                "semantic_scene_present": scene is not None,
                "scene_id": scene["id"] if scene else None,
                "complete_presentation_model_in_v015": rid in v15_pres_rooms,
                "complete_presentation_model_in_v016": rid in v16_pres_rooms,
                "world_objects_in_ir": len(scene.get("world_objects", [])) if scene else 0,
                "script_handlers_in_ir": len(scene.get("script_handlers", [])) if scene else 0,
                "item_use_rules_in_ir": len(scene.get("item_use_rules", [])) if scene else 0,
            },
            "transitions_out": sorted(t["id"] for t in transitions
                                      if t["source_room"] == rid),
            "transitions_in": sorted(t["id"] for t in transitions
                                     if t["target_room"] == rid),
            "naturally_observed": rid in observed_rooms,
            "evidence": [
                f"phase7:room_headers[room_id={rid}], room_maps[room_id={rid}], exit_lists[{room_hex}]",
                f"phase13a:rom_room_descriptions[{room_hex}]",
                f"phase13a:rom_t13_item_records ({len(t13s)} records placed)",
                f"phase13a:rom_hidden_secret_table ({len(hidden)} entries)",
                f"phase7:t02_script_table ({len(t02)} entries)",
                f"phase7:inline_chr_lists[{room_hex}] ({chr_info.get('entry_count', 0)} entries)",
            ],
            "confidence": "high",
        })

    # ---- reachability analysis ------------------------------------------
    # Test result for the 0x2D bottom-exit gate is recorded from the Phase 24-27
    # engine search evidence file when available (default: conditional via lift).
    gate_doc = PKG / "evidence/wrench_lift_necessity.json"
    wrench_necessary = True
    if gate_doc.is_file():
        gd = load_json(gate_doc)
        wrench_necessary = bool(gd.get("wrench_required_for_0x2D_bottom_exit", True))

    def closure(mode: str, seeded: set[int] | None = None) -> tuple[set[int], set[str]]:
        """Fixed-point reachability closure.

        mode='natural': initial room 0 plus transitions that require no item/flag prerequisite.
        The starting-room key (T13 record 9, door flag 0, scripted record 0 0x00->0x0E) is treated
        as part of the initial natural route (the key is in the initial room and is the only exit
        from it; this matches Phase 12/15/20-23 natural captures). Other item-gated doors/lifts are
        excluded from this closure.
        mode='conditional': additionally allows decoded item/flag prerequisites when the item
        placement room is already reachable and the handler use room is reachable.
        mode='special': additionally follows special-entry outcome branches from reachable special
        entries.
        """
        reached: set[int] = set(seeded) if seeded else {0}
        special_reached: set[str] = set()
        changed = True
        while changed:
            changed = False
            for t in transitions:
                kind = t["kind"]
                if kind == "exit_list":
                    src = t["source_room"]
                    if src not in reached:
                        continue
                    if not t["conditions"][1].get("satisfiable_in_room_bounds", False):
                        continue
                    if (src == 45 and t["target_room"] == 46 and mode == "natural"
                            and wrench_necessary):
                        continue
                    if t["target_special"]:
                        special_reached.add(t["target_special"])
                        continue
                    dst = t["target_room"]
                    if dst is not None and dst not in reached:
                        reached.add(dst); changed = True
                elif kind == "scripted_transition":
                    src = t["source_room"]
                    if src not in reached:
                        continue
                    if t["requires_items"]:
                        if mode == "natural":
                            # initial-room key route only: record 9 flag 0 door 0x00->0x0E
                            if not (t["requires_items"] == [9] and src == 0
                                    and t["target_room"] == 14):
                                continue
                        else:
                            ok = True
                            for r in t["requires_items"]:
                                pr = int(records_by_index[r]["room_id"])
                                if pr >= 50 or pr not in reached:
                                    ok = False; break
                            if not ok:
                                continue
                    dst = t["target_room"]
                    if dst is not None and dst not in reached:
                        reached.add(dst); changed = True
                elif kind == "special_redirect":
                    entry = t["source"]["special_entry"]
                    if entry not in special_reached:
                        continue
                    dst = t["target_room"]
                    if dst is not None and dst not in reached:
                        reached.add(dst); changed = True
                elif kind == "special_stub_result":
                    entry = t["source"]["special_entry"]
                    if entry not in special_reached or mode != "special":
                        continue
                    dst = t["target_room"]
                    if dst is not None and dst not in reached:
                        reached.add(dst); changed = True
                elif kind == "secret_combo_entry":
                    # combo entry to special stub is itself reachable in special closure when room 0
                    # is reachable; does not bypass exit-list entry conditions for ordinary rooms.
                    if mode == "special" and t["source_room"] in reached:
                        special_reached.add(t["target_special"])
        return reached, special_reached

    natural_rooms, natural_specials = closure("natural")
    conditional_rooms, conditional_specials = closure("conditional", natural_rooms)
    special_combined_rooms, special_combined_specials = closure("special", conditional_rooms)

    # classify each ordinary room
    natural_set = set(natural_rooms)
    conditional_set = set(conditional_rooms)
    via_special_set = set(special_combined_rooms)

    # collect path condition summaries via BFS explanation for conditional rooms
    def explain_conditions(reached: set[int], room: int) -> list[str]:
        # find a simple path using allowed edges
        q = deque([(0, [])])
        seen = {0}
        while q:
            node, path = q.popleft()
            if node == room:
                return path
            for t in transitions:
                if t["source_room"] != node:
                    continue
                ok = False
                if t["kind"] == "exit_list":
                    if not t["conditions"][1].get("satisfiable_in_room_bounds", False):
                        continue
                    if node == 45 and t["target_room"] == 46 and wrench_necessary:
                        # only allowed in conditional closure
                        pass
                    ok = True
                elif t["kind"] == "scripted_transition":
                    ok = True
                if not ok or t["target_room"] is None:
                    continue
                dst = t["target_room"]
                if dst in seen:
                    continue
                step = {"transition_id": t["id"], "from": node, "to": dst,
                        "kind": t["kind"],
                        "requires_items": t["requires_items"],
                        "requires_flags": t["requires_flags"]}
                np = path + [step]
                if dst == room:
                    return np
                seen.add(dst); q.append((dst, np))
        return []

    room_classifications: dict[str, dict[str, Any]] = {}
    for room_hex in ROOM_SLOT_ORDER:
        rid = int(room_hex, 16)
        rationale = ""
        conditions: list[dict[str, Any]] = []
        unresolved: list[str] = []
        if rid == 0x10:
            classification = "unused_or_unreferenced"
            basis = "no incoming transition in any ROM table (exit lists, scripted $A5E1, special stubs, "
            basis += "item handlers); T01 header exists with duplicate 0x2D description/exit pointers, "
            basis += "empty inline CHR list, 0 T02 entries, 0 T13 records; only reachable by direct $93 "
            basis += "state injection (controlled state)"
            confidence = "high"
            conditions.append({"kind": "controlled_state_only", "mechanism": "directly poke $93=0x10"})
        elif rid in natural_set:
            classification = "naturally_reachable"
            basis = ("ROM-defined route from initial state room 0 using exit lists, scripted flag_index $FF "
                     "records and the initial-room key exit (record 9 flag 0); no progression item/flag "
                     "beyond the starting room is required")
            confidence = "high" if rid in observed_rooms else "medium"
            if rid not in observed_rooms:
                unresolved.append("Static graph reachability only; no natural-input runtime capture of this "
                                  "room exists in the preserved evidence set.")
        elif rid in conditional_set:
            classification = "conditionally_reachable"
            basis = ("gameplay route exists only after satisfying a decoded progression condition "
                     "(door key inventory item/use or mine lift enable flag); statically satisfiable")
            confidence = "high"
            path = explain_conditions(conditional_set, rid)
            for step in path:
                if step["requires_items"]:
                    conditions.append({
                        "kind": "door_key_item", "transition_id": step["transition_id"],
                        "item_records": step["requires_items"],
                        "item_texts": [records_by_index[r]["item_text"] for r in step["requires_items"]],
                        "flags": step["requires_flags"],
                        "item_placement_rooms": [f"0x{int(records_by_index[r]['room_id']):02X}"
                                                 for r in step["requires_items"]],
                    })
            if rid in (46, 47) and wrench_necessary:
                conditions.append({
                    "kind": "mine_lift_enable_flag",
                    "flag_vars": ["elevator.room2d_lift_enabled", "elevator.room2e_lift_enabled",
                                  "elevator.room2f_lift_enabled", "elevator.room2f_far_lift_enabled"],
                    "item_record": 2, "item_text": records_by_index[2]["item_text"],
                    "handler_index": 31, "required_room": 45,
                    "evidence": "D3 natural route tick 5264 wrench use sets $0738-$073B; lift $0738 ride "
                                "to bottom exit -> 0x2E; Phase 24-27 engine search checks necessity",
                })
            if rid in observed_rooms:
                conditions.append({"kind": "natural_runtime_observation",
                                   "note": "Natural MesenCE gameplay capture (D1/D2/D3/N1) satisfied the "
                                           "progression condition; room was entered with real controller "
                                           "input only (no state/RAM injection)"})
        elif rid in via_special_set:
            classification = "reachable_through_special_entry"
            basis = ("only reachable via a special-entry stub outcome (minigame result branch) from a "
                     "reachable special entry")
            confidence = "medium"
            conditions.append({"kind": "special_stub_result",
                               "entries": sorted(s for s in special_combined_specials)})
        else:
            classification = "unknown"
            basis = "no route found in static/conditional/special closures"
            confidence = "low"
            unresolved.append("Reachability unresolved")
        room_classifications[room_hex] = {
            "room_id": rid, "classification": classification, "rationale": basis,
            "conditions": conditions,
            "natural_runtime_observed": rid in observed_rooms,
            "natural_gameplay_route_established": rid in conditional_set,
            "unconditional_no_item_route": rid in natural_set,
            "reachable_in_rom_topology": rid in (natural_set | conditional_set | via_special_set),
            "reachable_in_natural_closure": rid in natural_set,
            "reachable_in_conditional_closure": rid in conditional_set,
            "reachable_via_special_entry": rid in via_special_set and rid not in conditional_set,
            "reachable_only_from_controlled_state": rid == 0x10,
            "evidence_basis": ("observed_natural_and_static" if rid in observed_rooms else
                               "derived_static_graph"),
            "confidence": confidence,
            "unresolved": unresolved,
        }
    # special entry classifications derived
    special_classifications: dict[str, dict[str, Any]] = {}
    for entry_id, se in special.items():
        if entry_id == "rom_signature_checks":
            continue
        if entry_id == "0x32":
            cls = "reachable_through_special_entry"
        elif entry_id == "0x33":
            cls = "unused_or_unreferenced"
        elif entry_id == "0x7A":
            cls = "unknown"
        else:
            cls = "reachable_through_special_entry"
        special_classifications[entry_id] = {
            "entry_id": entry_id, "kind": se["kind"], "classification": cls,
            "reachable_entry": entry_id in special_combined_specials,
            "natural_entry_via_exit_list": any(
                t["kind"] == "exit_list" and t["target_special"] == entry_id
                and t["conditions"][1].get("satisfiable_in_room_bounds", False)
                and t["source_room"] in conditional_set
                for t in transitions),
            "secret_combo_entry": any(
                t["kind"] == "secret_combo_entry" and t["target_special"] == entry_id
                for t in transitions),
            "rationale": se.get("reachability_basis"),
            "evidence": se.get("evidence", []),
            "confidence": se.get("confidence", "medium"),
            "unresolved": se.get("unresolved", []),
        }

    # ---- assemble world graph -------------------------------------------
    room_by_hex = {f"0x{r['room_id']:02X}": r for r in rooms_out}
    for room_hex, rc in room_classifications.items():
        room_by_hex[room_hex]["classification"] = rc["classification"]
        room_by_hex[room_hex]["classification_rationale"] = rc["rationale"]
        room_by_hex[room_hex]["classification_conditions"] = rc["conditions"]
        room_by_hex[room_hex]["reachability"] = {
            "natural_closure": rc["reachable_in_natural_closure"],
            "conditional_closure": rc["reachable_in_conditional_closure"],
            "via_special_entry": rc["reachable_via_special_entry"],
            "controlled_state_only": rc["reachable_only_from_controlled_state"],
            "natural_runtime_observed": rc["natural_runtime_observed"],
            "evidence_basis": rc["evidence_basis"], "confidence": rc["confidence"],
        }
        room_by_hex[room_hex]["unresolved"] = rc["unresolved"]
    transitions.sort(key=lambda t: t["id"])
    counts = {
        "ordinary_rooms": len(rooms_out),
        "special_entries": len(special_classifications),
        "transitions_total": len(transitions),
        "transitions_by_kind": {k: sum(1 for t in transitions if t["kind"] == k)
                                for k in sorted({t["kind"] for t in transitions})},
        "item_gates": len(item_gates),
        "exit_list_transitions": sum(1 for t in transitions if t["kind"] == "exit_list"),
        "scripted_transitions": sum(1 for t in transitions if t["kind"] == "scripted_transition"),
        "special_entry_transitions": sum(1 for t in transitions if t["kind"] in
                                         ("special_redirect", "special_stub_result", "secret_combo_entry")),
        "unsatisfiable_conditions": sum(1 for t in transitions if t["validation_status"] == "statically_unsatisfiable_condition"),
        "naturally_reachable_rooms": sum(1 for r in rooms_out if r.get("classification") == "naturally_reachable"),
        "conditionally_reachable_rooms": sum(1 for r in rooms_out if r.get("classification") == "conditionally_reachable"),
        "reachable_through_special_entry_rooms": sum(1 for r in rooms_out if r.get("classification") == "reachable_through_special_entry"),
        "unused_or_unreferenced_rooms": sum(1 for r in rooms_out if r.get("classification") == "unused_or_unreferenced"),
        "unknown_rooms": sum(1 for r in rooms_out if r.get("classification") == "unknown"),
        "natural_observed_rooms": len(observed_rooms),
    }
    wg = {
        "schema": "rom-inspector-phase24-27-world-graph/1",
        "rom_sha256": ROM_SHA,
        "game": {"title": "The Fantastic Adventures of Dizzy (USA)", "platform": "NES",
                 "cartridge": "Aladdin Compact Cartridge", "year": 1993, "mapper": 71,
                 "submapper": 0, "prg_bytes": 262144, "chr_ram_bytes": 8192},
        "address_model": "five-field provenance: source_rom_sha256 / bank / CPU address / bank-relative "
                         "PRG offset / ROM file offset",
        "room_id_range": {"ordinary": "0x00-0x31 (50 rooms)", "special_entries": ["0x32", "0x33",
                         "0x7A", "0x7B", "0x7C", "0x7D", "0x7E", "0x7F"]},
        "classification_vocabulary": [
            "naturally_reachable", "conditionally_reachable", "reachable_through_special_entry",
            "reachable_only_from_controlled_state", "unreachable_from_initial_state",
            "unused_or_unreferenced", "unknown",
        ],
        "reachability_semantics": {
            "rom_defined_connectivity": "transition present in ROM exit-list/scripted/stub data",
            "modeled_connectivity": "transition represented in Game IR v0.16.0 scenes/world_graph "
                                    "(engine routes only among the 8 reconstructed scenes; other "
                                    "targets remain ROM-defined and are documented as unmodeled runtime "
                                    "targets)",
            "natural_reachability": "valid gameplay route from initial state room 0 using transitions "
                                    "without item/flag/special-outcome prerequisites; evidence either "
                                    "derived from ROM static graph or directly observed in natural "
                                    "MesenCE captures",
            "conditional_reachability": "valid route exists after satisfying decoded progression "
                                        "conditions (door key inventory item + use, mine lift enable flag)",
            "special_entry_reachability": "room reachable only via a special-entry stub/redirect outcome "
                                          "(minigame result branch or $03CA secret input combo)",
            "controlled_reachability": "room reachable only via direct debugger/RAM state injection; "
                                       "never reported as natural",
        },
        "evidence": {
            "natural_captures": natural,
            "phase12_world_graph": "output/semantic-model-v2/phase-12/evidence/world_graph.json",
            "phase7_room_descriptor_inventory": "output/semantic-model-v2/phase-7/room_descriptor_inventory.json",
            "phase13a_rom_evidence": "output/semantic-model-v2/phase-13a/evidence/",
            "phase13_special_stubs": "output/semantic-model-v2/phase-13/evidence/special_stubs.json",
            "phase14_differential": "output/semantic-model-v2/phase-14/verification/differential_d1.json etc.",
        },
        "counts": counts,
        "special_entries": {k: v for k, v in special.items() if k != "rom_signature_checks"},
        "special_entry_classifications": special_classifications,
        "special_entry_rom_signature_checks": special["rom_signature_checks"],
        "rooms": rooms_out,
        "transitions": transitions,
        "item_use_gates": item_gates,
        "reachability_analysis": {
            "initial_state": {"room_id": 0, "room_hex": "0x00",
                              "source": "new game start (reset profile cold)"},
            "method": "deterministic fixed-point closure over decoded ROM transitions; conditions are "
                      "evaluated from ROM guards and documented item placement; outcome-dependent "
                      "special stub branches are evaluated separately as special-entry closure",
            "wrench_lift_necessity_input": wrench_necessary,
            "natural_closure_rooms": sorted(f"0x{r:02X}" for r in natural_set),
            "conditional_closure_rooms": sorted(f"0x{r:02X}" for r in conditional_set),
            "special_entry_closure_rooms": sorted(f"0x{r:02X}" for r in via_special_set),
            "special_entries_reached": sorted(special_combined_specials),
            "controlled_state_only_rooms": ["0x10"],
            "unsatisfiable_transitions": [t["id"] for t in transitions
                                          if t["validation_status"] == "statically_unsatisfiable_condition"],
            "per_room": room_classifications,
            "per_special_entry": special_classifications,
            "assumptions": [
                "world_x is assumed to lie within 0..room_width_pixels (width_in_4tile_blocks*32) for "
                "exit-record threshold satisfiability; threshold 4900 in room 0x12 (width 3072) is "
                "therefore unsatisfiable.",
                "scripted transitions with flag_index 0-7 require the corresponding handler-1 door item "
                "record to be picked up in a reachable room and used at the source-room door trigger; "
                "the item pickups themselves are treated as collectable without additional new "
                "prerequisites (not independently simulated in Phase 24-27 for non-IR rooms).",
                "special stub outcome branches depend on minigame results in banks 9-14; branch outcome "
                "distributions are not decoded, so targets only reached by a stub are classified "
                "reachable_through_special_entry with medium confidence, never naturally_reachable.",
                "natural captures cover rooms " + "/".join(f"0x{r:02X}" for r in observed_rooms) +
                "; other natural classifications are derived from the static ROM transition graph.",
            ],
            "unresolved": [
                "0x7A saved-room stub trigger conditions ($88/$89 path) and bank-12 subgame body",
                "minigame result conditions/distributions for banks 9/10/11/13/14 behind stubs 0x7B-0x7F",
                "0x33 exit record threshold 4900 unsatisfiable within room 0x12 bounds; intended use unknown",
                "room 0x10 purpose (duplicate 0x2D description/exit pointers, empty CHR, no T02/T13); no "
                "incoming ROM reference found",
                "natural traversability of some statically present exit intervals (terrain/obstacle "
                "requirements) not runtime-tested for non-IR rooms",
            ],
        },
        "unresolved": [
            {"id": "WG-U01", "description": "Bank-9/10/11/13/14 special-stub mini-game bodies and result "
             "selection conditions are not reconstructed; branch targets are static ROM decode only.",
             "impact": "Stub-only rooms 0x2C/0x30 and complex return routes carry medium confidence."},
            {"id": "WG-U02", "description": "Stub 0x7A saved-room ($88/$89) trigger and room 0 bottom-exit "
             "natural reachability are not established.", "impact": "0x7A classified unknown."},
            {"id": "WG-U03", "description": "Room 0x10 has no incoming transition reference in ROM tables; "
             "classified unused_or_unreferenced (controlled-state only).", "impact": "Not part of natural game."},
            {"id": "WG-U04", "description": "Room 0x12 top record $C787 threshold 4900 exceeds room width "
             "3072; 0x33 special redirect is unreachable under room bounds.", "impact": "0x33 unused."},
            {"id": "WG-U05", "description": "Item pickups/uses for non-reconstructed rooms are not executed "
             "in the engine; conditional closure assumes item availability from reachable placement rooms.",
             "impact": "Conditional classifications are static path derivations, not runtime observations."},
        ],
    }
    return wg


def validate_world_graph(wg: dict[str, Any], rom: bytes) -> dict[str, Any]:
    """14 mandatory structural integrity checks (mission section 5.1)."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def add(cid: str, desc: str, ok: bool, detail: str = "") -> None:
        checks.append({"id": cid, "check": desc, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append(f"{cid}: {detail}")

    room_ids = {int(r["room_id"]) for r in wg["rooms"]}
    special_ids = set(wg["special_entries"].keys())
    trans = wg["transitions"]
    tids = {t["id"] for t in trans}

    # 1 every referenced room id resolves to ordinary room or defined special
    bad_refs = []
    for t in trans:
        for side in ("source", "target"):
            node = t[side]
            if "room_id" in node and node.get("room_id") is not None:
                if int(node["room_id"]) not in room_ids:
                    bad_refs.append((t["id"], side, node))
            if node.get("special_entry") and node["special_entry"] not in special_ids:
                bad_refs.append((t["id"], side, node))
    add("WG-C01", "Every referenced room ID resolves to a valid ordinary room or special entry",
        not bad_refs, str(bad_refs[:5]))

    # 2 every transition source resolves to existing room/special
    bad_src = [t["id"] for t in trans if t["source"].get("room_id") is not None
               and int(t["source"]["room_id"]) not in room_ids]
    add("WG-C02", "Every transition source resolves to an existing room", not bad_src, str(bad_src[:5]))

    # 3 every transition target resolves
    bad_tgt = [t["id"] for t in trans if t["target"].get("room_id") is not None
               and int(t["target"]["room_id"]) not in room_ids]
    add("WG-C03", "Every transition target resolves correctly", not bad_tgt, str(bad_tgt[:5]))

    # 4 room IDs consistent with ROM mapping/bank metadata
    inv = load_json(PHASE7)
    hdr_by_id = {int(h["room_id"]): h for h in inv["room_headers"] if h.get("room_id") is not None}
    map_by_id = {int(m["room_id"]): m for m in inv["room_maps"]}
    bad_rom = []
    for r in wg["rooms"]:
        rid = int(r["room_id"])
        h = hdr_by_id.get(rid)
        m = map_by_id.get(rid)
        if h is None or r["rom"]["raw_header_hex"] != h["raw_header_hex"]:
            bad_rom.append((rid, "header"))
        if m is None or r["rom"]["map"]["pointer_cpu"] != m.get("pointer_cpu"):
            bad_rom.append((rid, "map"))
        if r["rom"]["map"]["bank"] != 2:
            bad_rom.append((rid, "map_bank"))
    add("WG-C04", "Room IDs/headers/maps/banks consistent with ROM mapping", not bad_rom, str(bad_rom[:5]))

    # 5 transition handlers/source exits internally consistent
    bad_exit = []
    for t in trans:
        if t["kind"] == "scripted_transition":
            if t["source_room"] != int(t["source_exit"]["record_index"] >= 0 and t["source_room"]):
                pass
            if t["source_room"] not in room_ids:
                bad_exit.append(t["id"])
        if t["kind"] == "exit_list" and t["source_room"] not in room_ids:
            bad_exit.append(t["id"])
        if t["kind"] == "special_stub_result" and t["source"]["special_entry"] not in special_ids:
            bad_exit.append(t["id"])
    add("WG-C05", "Transition handlers and source exits are internally consistent", not bad_exit, str(bad_exit[:5]))

    # 6 item prerequisites resolve to known items
    bad_items = []
    for t in trans:
        for r in t.get("requires_items", []):
            if int(r) not in range(64):
                bad_items.append((t["id"], r))
    for g in wg["item_use_gates"]:
        for r in g["item_records"]:
            if int(r) not in range(64):
                bad_items.append((g["id"], r))
    add("WG-C06", "Item prerequisites resolve to known T13 item records (0..63)", not bad_items, str(bad_items[:5]))

    # 7 state predicates resolve to documented state variables/RAM addresses
    var_ids = {v["id"] for v in load_json(V15_IR)["state"]["variables"]}
    # v0.16 variables same as v0.15; accepted names
    bad_vars = []
    for t in trans:
        for fv in t.get("requires_flags", []):
            if fv not in var_ids:
                bad_vars.append((t["id"], fv))
        for c in t["conditions"]:
            fv = c.get("flag_var")
            if fv and fv not in var_ids:
                bad_vars.append((t["id"], fv))
    add("WG-C07", "State predicates resolve to documented IR state variables/RAM addresses",
        not bad_vars, str(bad_vars[:5]))

    # 8 no unexplained dangling edges
    dangling = [t["id"] for t in trans if t["target"].get("room_id") is None
                and not t["target"].get("special_entry")]
    add("WG-C08", "No unexplained dangling edges", not dangling, str(dangling[:5]))

    # 9 no duplicate/contradictory transitions
    seen_sig = {}
    dup = []
    for t in trans:
        sig = (t["kind"], t["source_room"], t["target_room"], t["target_special"],
               t.get("source_exit", {}).get("record_cpu"),
               t.get("source_exit", {}).get("record_index"),
               t.get("source_exit", {}).get("branch_index"),
               t.get("source_exit", {}).get("branch_condition"),
               tuple(t["requires_items"]))
        if sig in seen_sig:
            dup.append((t["id"], seen_sig[sig]))
        seen_sig[sig] = t["id"]
    add("WG-C09", "No duplicate or contradictory transitions", not dup, str(dup[:5]))

    # 10 no impossible conditions silently accepted
    impossible_ok = True
    for t in trans:
        if t["kind"] == "exit_list":
            sat = t["conditions"][1].get("satisfiable_in_room_bounds")
            if not sat and t["validation_status"] != "statically_unsatisfiable_condition":
                impossible_ok = False
            if not sat and not t.get("unresolved"):
                impossible_ok = False
    add("WG-C10", "Impossible/unsatisfiable conditions are explicit (status + explanation)", impossible_ok)

    # 11 one-way transitions represented correctly
    oneway_ok = True
    for t in trans:
        if t["kind"] in ("exit_list", "scripted_transition"):
            rev = any(u["kind"] in ("exit_list", "scripted_transition")
                      and u["source_room"] == t["target_room"] and u["target_room"] == t["source_room"]
                      for u in trans)
            if bool(t["reverse_transition_ids"]) != bool(rev) and not t.get("self_loop"):
                oneway_ok = False
            if bool(t["one_way"]) and rev and not t.get("self_loop"):
                oneway_ok = False
    add("WG-C11", "One-way transitions represented correctly (reverse-transition analysis)", oneway_ok)

    # 12 special entries not treated as ordinary rooms
    special_as_room = []
    for sid in special_ids:
        if int(sid, 16) in room_ids:
            special_as_room.append(sid)
    for t in trans:
        if t["target"].get("special_entry") and t["target"].get("room_id") is not None:
            special_as_room.append(t["id"])
        if t["kind"] in ("exit_list", "scripted_transition") and t["target_room"] is not None \
                and t["target_room"] >= 0x32 and t["target_room"] not in range(50):
            special_as_room.append(t["id"])
    add("WG-C12", "Special entries are not accidentally treated as ordinary rooms",
        not special_as_room, str(special_as_room[:5]))

    # 13 every room has explicit coverage classification
    missing_cls = [r["room_id_hex"] for r in wg["rooms"] if r.get("classification") not in wg["classification_vocabulary"]]
    missing_cls += [sid for sid, v in wg["special_entry_classifications"].items()
                    if v.get("classification") not in wg["classification_vocabulary"]]
    add("WG-C13", "Every ordinary room and special entry has an explicit coverage classification",
        not missing_cls, str(missing_cls[:5]))

    # 14 unresolved transitions explained
    bad_unres = [t["id"] for t in trans
                 if (t["validation_status"].startswith("statically_defined_result")
                     or t["validation_status"] == "statically_unsatisfiable_condition")
                 and not t.get("unresolved")]
    add("WG-C14", "Every unresolved/conditional transition has an explicit explanation",
        not bad_unres, str(bad_unres[:5]))

    # QG-24 completeness
    all_rooms = sorted(room_ids)
    complete = all_rooms == list(range(50))
    add("WG-C15", "Room inventory covers exactly the 50 ordinary rooms 0x00-0x31", complete,
        f"count={len(all_rooms)}")
    has_32 = "0x32" in special_ids
    add("WG-C16", "Special entry 0x32 is explicitly accounted for", has_32)
    stub_checks = wg["special_entry_rom_signature_checks"]
    add("WG-C17", "Special-entry ROM dispatch/redirect signature checks pass",
        all(stub_checks.values()),
        str({k: v for k, v in stub_checks.items() if not v}))

    return {
        "schema": "rom-inspector-phase24-27-world-graph-validation/1",
        "all_checks_pass": not errors,
        "check_count": len(checks),
        "checks": checks,
        "errors": errors,
        "counts": wg["counts"],
    }


def main() -> int:
    PKG.mkdir(parents=True, exist_ok=True)
    WG_DIR.mkdir(parents=True, exist_ok=True)
    wg = build_world_graph()
    rom = (REPO_ROOT / ROM_REL).read_bytes()
    validation = validate_world_graph(wg, rom)
    if not validation["all_checks_pass"]:
        raise SystemExit("world graph validation failed: " + json.dumps(validation["errors"]))
    txt = json.dumps(wg, indent=2, sort_keys=True) + "\n"
    _wg_path = PKG / "reconstructed/world_graph.json"
    _wg_path.write_text(txt, encoding="utf-8")
    # File-written SHA-256 (accounts for platform text newline translation) so the
    # validation record and IR extension always match the on-disk artifact hash.
    _wg_file_sha = sha256_file(_wg_path)
    (WG_DIR / "room_inventory.json").write_text(json.dumps({
        "schema": "rom-inspector-phase24-27-room-inventory/1",
        "rom_sha256": ROM_SHA,
        "room_count": len(wg["rooms"]),
        "special_entry_count": len(wg["special_entries"]),
        "rooms": wg["rooms"],
        "special_entries": wg["special_entries"],
        "special_entry_classifications": wg["special_entry_classifications"],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (WG_DIR / "transitions.json").write_text(json.dumps({
        "schema": "rom-inspector-phase24-27-transitions/1",
        "rom_sha256": ROM_SHA,
        "transition_count": len(wg["transitions"]),
        "transitions": wg["transitions"],
        "item_use_gates": wg["item_use_gates"],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (WG_DIR / "room_coverage_matrix.json").write_text(json.dumps({
        "schema": "rom-inspector-phase24-27-room-coverage-matrix/1",
        "rom_sha256": ROM_SHA,
        "columns": ["room_id", "room_hex", "classification", "natural_observed", "rom_map",
                    "static_room_data_extracted", "semantic_scene", "presentation_v0.15",
                    "presentation_v0.16", "transitions_in", "transitions_out", "confidence"],
        "rows": [{
            "room_id": r["room_id"], "room_hex": r["room_id_hex"],
            "description": r["description_text"],
            "classification": r["classification"],
            "natural_observed": r["naturally_observed"],
            "rom_map_present": r["static_extraction"]["rom_map_present"],
            "phase13_static_full_room_data_extracted": r["static_extraction"]["phase13_static_full_room_data_extracted"],
            "game_ir_assets_extracted": r["static_extraction"]["game_ir_assets_extracted"],
            "semantic_scene_present": r["semantic_and_presentation"]["semantic_scene_present"],
            "presentation_v015": r["semantic_and_presentation"]["complete_presentation_model_in_v015"],
            "presentation_v016": r["semantic_and_presentation"]["complete_presentation_model_in_v016"],
            "transitions_in": len(r["transitions_in"]),
            "transitions_out": len(r["transitions_out"]),
            "confidence": r["reachability"]["confidence"],
        } for r in wg["rooms"]],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (WG_DIR / "reachability_analysis.json").write_text(json.dumps({
        "schema": "rom-inspector-phase24-27-reachability-analysis/1",
        "rom_sha256": ROM_SHA,
        **wg["reachability_analysis"],
        "counts": wg["counts"],
        "natural_runtime_observed_rooms": wg["evidence"]["natural_captures"]["observed_ordinary_rooms_hex"],
        "natural_runtime_observed_transitions": wg["evidence"]["natural_captures"]["observed_transitions"],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    validation["world_graph_sha256"] = _wg_file_sha
    (PKG / "evidence/world_graph_validation.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "world_graph": "output/semantic-model-v2/phase-24-27/reconstructed/world_graph.json",
        "sha256": validation["world_graph_sha256"],
        "counts": wg["counts"],
        "validation_all_pass": validation["all_checks_pass"],
        "checks": validation["check_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
