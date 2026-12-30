"""Generate reproducible Phase 32-35 MesenCE scenario JSON files."""
from __future__ import annotations
import copy, json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "output/semantic-model-v2/phase-32-35/scenarios"
BASE = REPO_ROOT / "output/semantic-model-v2/phase-28-31/scenarios"

def write(name: str, obj: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def chain_injections() -> dict[int, list]:
    return {
        20: [[0x073D, 1], [0x009C, 0xAE], [0x009D, 0x01], [0x00A3, 0xAC], [0x00A0, 0xAC],
             [0x00A5, 0x11], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0], [0x00AB, 0], [0x00AC, 1]],
        21: [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]],
        38: [[0x009C, 0x90], [0x009D, 0x01], [0x00A3, 0x04], [0x00A0, 0x04], [0x00A5, 0],
             [0x00AF, 0], [0x00AB, 0], [0x00AC, 0]],
        39: [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]],
        56: [[0x009C, 0x90], [0x009D, 0x01], [0x00A3, 0x04], [0x00A0, 0x04], [0x00A5, 0],
             [0x00AF, 0], [0x00AB, 0], [0x00AC, 0]],
        57: [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]],
        74: [[0x009C, 0x90], [0x009D, 0x01], [0x00A3, 0x04], [0x00A0, 0x04], [0x00A5, 0],
             [0x00AF, 0], [0x00AB, 0], [0x00AC, 0]],
        75: [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]],
    }

def main() -> int:
    # 1. Controller-input-only natural route (existing Phase 28-31 natural windows, re-captured with Phase 32-35 tooling).
    base = json.loads((BASE / "n1_natural_route_0_to_0x2F.json").read_text(encoding="utf-8"))
    write("natural_route_n1_0_to_0x2F.json", {
        "scenario_id": "natural_route_n1_0_to_0x2F",
        "validation_type": "natural_controller_input_only",
        "classification": "natural_controller_input_only",
        "notes": "Controller-input-only boot/play route from Phase 28-31 scenario windows; no RAM injection. Passes rooms 0x00,0x0E,0x0D,0x0C,0x0B,0x0F,0x11,0x12,0x13,0x14,0x15,0x16,0x17,0x2D,0x2E,0x2F path according to engine; Mesen capture records actual visited rooms and PPU/CHR checkpoints.",
        "ticks": int(base["ticks"]),
        "windows": base["windows"],
        "injections": {},
        "sample_stride": 20,
        "snapshot_ticks": [1, 500, 1000, 1790, 2100, 2790, 3227, 4000, 4825, 6116, 7000, 7227, 7420],
        "event_addrs": ["929A", "9462", "985F", "9DF6", "BB7E", "F50A", "F9F5", "CFF9", "D63F",
                        "DA5A", "DA92", "D0C8", "F328", "E190", "E1A0", "E1B0", "E1C0", "E1D0", "E1E0"],
    })

    # 2. Controlled-entry exit-chain capture into room 0x13 (dynamic F9F5/overlay/rug mechanisms).
    inj = chain_injections()
    # Replace 0x0E top exit (ticks 38/39) and 0x0D top at 56 with bottom exits:
    # room 0x0E bottom -> 0x0F, room 0x0F bottom -> 0x13 (threshold 500, world_x 64 <= 500).
    for t in (38, 39, 56, 57, 74, 75):
        inj.pop(t, None)
    inj[38] = [[0x009C, 0x40], [0x009D, 0x00], [0x00A3, 0xC4], [0x00A0, 0xC4],
               [0x00A5, 0], [0x00AF, 0], [0x00AB, 0], [0x00AC, 0]]
    inj[39] = [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]]
    inj[56] = [[0x009C, 0x40], [0x009D, 0x00], [0x00A3, 0xC4], [0x00A0, 0xC4],
               [0x00A5, 0], [0x00AF, 0], [0x00AB, 0], [0x00AC, 0]]
    inj[57] = [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AF, 0]]
    write("controlled_chain_room0x13.json", {
        "scenario_id": "controlled_chain_room0x13",
        "validation_type": "controlled_entry_direct_state_injection",
        "classification": "controlled_entry_direct_state_injection_NOT_natural",
        "notes": "Room0->0x0E scripted transition trigger and 0x0E/0x0F bottom-exit triggers injected at ticks 20/38/56; no further injection after tick 57. Captures room 0x13 dynamic F9F5/overlay/rug script behaviour, CHR-RAM, nametable, palette, OAM and frame checkpoints.",
        "ticks": 420,
        "windows": [],
        "injections": {str(k): v for k, v in sorted(inj.items())},
        "sample_stride": 1,
        "snapshot_ticks": [55, 56, 57, 70, 90, 120, 180, 260, 360, 420],
        "event_addrs": ["F50A", "F9F5", "CFF9", "D7DD", "D7BF", "D8D8", "D931", "D63F", "D522",
                        "DA5A", "DA92", "D0C8", "F328", "9754", "976C", "96E5", "F3BD", "A845",
                        "BBC8", "949C", "AA0B", "E190"],
    })

    # 3. Controlled-entry room 0x0B handler-7 rope trigger with gradual camera-consistent drag.
    inj = chain_injections()
    # Add incremental drag from tick 92 through trigger tick 553. Each tick moves the
    # player +2 world_x while holding screen_y=184 (feet overlap with table entry 0 y=180).
    for t in range(92, 554):
        target = 272 + 2 * (t - 92 + 1)
        ops = [["u16", 0x009C, target], ["u16", 0x009E, target], [0x00A3, 0xB8], [0x00A0, 0xB8]]
        if t == 92:
            ops += [[0x00A5, 0], [0x00A9, 0], [0x00F2, 0], [0x00AB, 0], [0x00AC, 1], [0x00AF, 0]]
        inj[t] = ops
    write("controlled_room0x0B_h7_drag.json", {
        "scenario_id": "controlled_room0x0B_h7_drag",
        "validation_type": "controlled_entry_direct_state_injection",
        "classification": "controlled_entry_direct_state_injection_NOT_natural",
        "notes": "Controlled entry to room 0x0B via injected exit triggers (ticks 20/38/56/74), then incremental player world_x drag +2 px/tick from tick 92 to 553 without modifying camera/scroll variables (camera streams legitimately). Reaches T02 handler-7 table entry 0 (world_x=1200) proximity/overlap at tick 553. Injection stops at trigger tick; post-trigger ride/death-respawn trajectory is unmodified ROM behaviour.",
        "ticks": 640,
        "windows": [],
        "injections": {str(k): v for k, v in sorted(inj.items())},
        "sample_stride": 1,
        "snapshot_ticks": [92, 550, 552, 553, 554, 555, 556, 560, 570, 600, 640],
        "event_addrs": ["985F", "D7BF", "F81A", "D0C8", "F328", "F2CD", "F48A", "E190"],
    })
    print("wrote phase32_35 scenarios to", OUT)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
