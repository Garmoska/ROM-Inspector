# Phase 8 — Vertical Slice Selection

**Selected candidate: `CAND-C` — Room 0 walk-and-jump scripted object pickup (Dizzy's house).**

## 1. Candidates considered

| ID | Scenario | Natural input evidence | Code/asset scope | Unknowns | Decision |
|---|---|---|---|---|---|
| CAND-A | Room 0 basic walk/jump/collision/scroll | OBSERVED (Mesen explore-01/02) | Room 0 physics, collision, animation, sprites | Low | Foundation, subsumed by CAND-C |
| CAND-B | Room 0 → room 0x0E transition | Only state-injected harness (Phase 7 Exp B); natural reachability UNKNOWN | Two rooms + loader + transition records | High | Rejected |
| **CAND-C** | **Room 0 walk/jump → scripted object pickup** | **OBSERVED (Mesen explore-04)** | **Room 0 + room script handler + flag/score/SFX** | **Bounded** | **SELECTED** |
| CAND-D | Room 0 bottom exit → special room 0x7A | NOT OBSERVED; floor solid | Exit scan, stubs, re-enter | High/UNKNOWN | Rejected |
| CAND-E | Multi-object/multi-room sequence | NOT OBSERVED for other rooms | Many rooms | Very high | Rejected for first slice |

Full scoring and evidence references are in `vertical_slice_candidates.json`.

## 2. Why CAND-C

1. **Natural, reproducible path.** The original ROM reaches room 0 from power-on with a fixed,
   natural Start-button schedule (no memory injection). The slice input is ordinary controller
   Left + A input starting from the natural room-0 interactive state. No emulator state is
   injected anywhere.
2. **Rich but bounded behavior.** It contains everything in CAND-A plus one complete gameplay
   event:
   - player initialization and appearance (OAM sprites built from ROM metasprite tables);
   - horizontal acceleration/deceleration and camera-follow scrolling;
   - jumping (`$AB` vertical velocity accumulator / 4 pixels-per-frame displacement) with
     gravity-like accumulator and animation state `4`;
   - collision with floor, table top and room boundary, including the original's pixel-level
     `$DF48` tile collision;
   - a room-script object (handler 2, parameter `0x0B`, table entry 11 at world X `$0050`,
     Y `$86`) tested by the original `$F84C` overlap box;
   - persistent state change: bit 0 of `$0774[0]` is cleared (`0xFF → 0xFE`), removing the object;
   - animation state change to `$1C`;
   - score increment through `$D3F4(A=2, Y=3)` repeated for the pickup animation (4 steps → +8);
   - sound-effect request 9 via `$F98D`, timestamped and observable in `$03D5` / APU driver.
3. **High-confidence evidence.** Every mechanic is corroborated by ROM bytes, disassembly and a
   frame-by-frame natural-input Mesen capture. Graphics and palettes can be derived from ROM
   tables and the Phase 7 static room-0 CHR reconstruction (no capture bytes used as input).
4. **Reusable architecture.** The resulting Game IR covers scene/tilemap/collision, entities,
   room scripts/triggers, animation, state flags, score and audio events — the same concepts
   needed for subsequent rooms.
5. **No invented mechanics.** The untriggerable second room-0 scripted object (handler 3,
   Y `$2E`, vertical overlap only when player Y ≤ `$48`, while max jump reaches `$88`) is not
   promoted into invented behavior; it is documented as out of scope.

## 3. Scope boundary for the first implementation

**In scope (verified/reconstructed):**
- Room 0 background scene (60×24 tiles from bank 2 map + bank 5 descriptors) and palettes.
- Player entity with per-frame fixed-step update: input edges (Left/Right/A), acceleration
  (ACCFRAC), camera-follow scrolling with left boundary clamp, jump arc, floor/table/wall
  collision, landing, animation selection (idle/walk/jump/pickup).
- Room-script handler 2 pickup: overlap test, flag clear, pickup animation, score +8, SFX 9.
- Headless deterministic runtime + trace output; optional pygame renderer/audio and interactive launch.
- Differential verification against original Mesen reference capture on state, events and
  semantic graphics (tilemap, OAM sprites, palettes).

**Out of scope / explicitly documented:**
- Intro/logo/curtain screens (the new runtime starts at the documented room-0 initial state).
- Other rooms, special rooms, room exit transitions, save/password, timer/lives logic.
- Handler 3's unreachable high object and other room-0 script branches not exercised.
- Bit-exact APU music/SFX waveform reproduction (the runtime reproduces the exact sound-event
  sequence and exposes an optional simple synthesized cue; waveform fidelity is an accepted limitation).
- Sprite priority/attribute edge cases not exercised by the scenario.

## 4. Selection gate

| Criterion | Result |
|---|---|
| Sufficient static evidence | PASS — all code/data paths disassembled, tables decoded |
| Reproducible runtime path | PASS — natural fixed input schedule, no state injection |
| Manageable unknown dependencies | PASS — bounded; unknowns documented |
| Realistic implementation boundary | PASS — one room, four animation states, one scripted object |
