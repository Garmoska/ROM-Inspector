# Dynamic Energy-Meter HUD Investigation (`$F2CD/$F328/$F374/$F3AC/$C13F`)

## Ownership and classification

The meter is a **combination of gameplay state and presentation**:

- **Authoritative Engine/gameplay state**: `meter.value` (`$F3`),
  `meter.display` (`$F4`), `meter.timer` (`$F5`), `player.mode` (`$AA`), the
  object-collision trigger and `meter_add` increments, SFX19 requests, and
  timer expiry event `hud.refresh`. Room-script `meter_bonus_object` entries
  (`$F4E1`/`$87E4`) and T02 handler-0 `oscillating_meter_object` collisions
  (with RNG state) live in the existing Engine tick program; no gameplay rule
  was invented for presentation.
- **Presentation derived from state/events**:
  - `$F2CD`: OAM slots 2–17 base layout (top row y=$CC tiles `$F320` at x=$32
    step 8; bottom row y=$D4 tile `$56` with slot 10 `$5D` at x=$60) plus
    queued vertical-increment VRAM column packets `$D2F5/$D2FD` at HUD
    nametable rows 25–28, columns 14 and 17 (values reconstructed from ROM
    stream compare bytes).
  - `$F328`: mode==0 meter-add entry sets value/timer and calls `$F2CD`;
    Engine emits `meter.hud_redraw` at every call site (including negative
    clamp branch, and via `scene_load_ready` when `$F5 != 0`, mirroring room
    load bank0 `$84E0/$8515`).
  - `$F374`: per-frame meter tick steps display toward value (SFX19, sets
    `$B5=8` on increment), counts timer, and on expiry when mode==0 calls
    `$F3AC`, which queues restore streams `$D305/$D30D` + `$C042` inventory
    OAM and emits existing `hud.refresh`.
  - `$C01A`: per-frame HUD OAM routine dispatches to `$C042` inventory icons
    when `($F5|$AA)==0`, else `$C13F` animated meter bottom row (slots 11–16
    sequential x accumulation starting `display>>1`, step 8, base 104; attr
    flash =1 on bottom animation slots 11–16 and top attr slots 3–8 when
    `display>=0x40` and frame phase bit 0x10 set).
  - `$C100`: inventory HUD clamp slots 2–5 when x<0x54 and slots 14–17 when
    x>=0xA0 -> x=0x14.

## Natural reachability in Room 0

Room 0's room-script stream has two `$F4E1` `meter_bonus_object` entries at
`world_x=408` and `world_x=440`, `screen_y=88`. Natural-input scenario
`s6_meter_hud` adds a jump near x≈408: the player overlaps the first object at
tick 524, naturally incrementing `meter.value` to 2 (`display` steps 1..4,
timer 100), followed by display progression, SFX19 events, expiry and restore.
No RAM injection or controlled state manipulation was used. Supplementary
natural scenarios `m1_room0e_room0d` and `m2_room0e_meter` exercise the same
meter in Rooms 0x0D/0x0E (including oscillating meter objects). All natural redraw
events observed in m1/m2/s6 have `source="meter_add"`; no natural `source="room_load"`
redraw occurred in these captures.

## Evidence and validation

- `evidence/comparison/meter_hud_summary.json` — ROM routine/state/config
  summary, redraw/restore/SFX19 tick lists, active phases, VRAM columns,
  OAM slot 2–17 active-vs-inventory samples.
- `evidence/fceux_reference/s6_meter_hud/` etc. — natural RAM/OAM/NT/palette/
  screenshot captures around meter activation, progression and restore.
- `evidence/comparison/s6_meter_hud.json` — differential validation: PASS,
  0 mandatory mismatches, OAM/NT/palette all exact modulo classified, 20/21
  checkpoints pixel-exact (remaining 1 differs only on transition row by
  sprite-0 dot phase, 7 px); 0 unclassified pixels.
- `m1_room0e_room0d`/`m2_room0e_meter` validate meter HUD presentation in
  supported rooms; Scenario A FCEUX tick-2600 meter-state divergence is a
  documented FCEUX RNG-phase collision cascade (model matches preserved Phase 12
  MesenCE aligned reference on every tick overlay and full-RAM checkpoints).
- Automated tests: `tests/game_ir/test_phase20_23_meter_hud.py`.

## Unresolved/limited paths

- Meter active HUD during `display>=0x40` attr flash is implemented from ROM/config
  and unit-tested (test_phase20_23_meter_hud.py); natural FCEUX scenarios reach
  display <= 40 in the captured slices, so the high-display flash branch is
  **STATIC_ONLY/unit-tested**, not naturally observed.
- Room-load meter-warning redraw (`scene_load_ready` when `$F5 != 0`, mirroring
  bank0 `$8515`) is implemented and unit-tested by invoking the Engine
  `scene_load_ready` op with a nonzero meter timer; no natural capture in this
  mission reaches a room load with `meter.timer != 0`, so it remains
  **STATIC_ONLY/unit-tested** rather than naturally observed (D23-01).
