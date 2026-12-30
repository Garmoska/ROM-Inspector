# Target Room Findings — 0x11, 0x2D, 0x2E, 0x2F

All ROM evidence addresses use the project's five-field address model
(`source_rom_sha256 / bank / CPU / bank-relative PRG / file offset`). Target ROM SHA-256:
`6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

## Room 0x11 — Countryside / old wooden bridge over Silver Stream

- **ROM/static:** T01 header pointer from bank-1 table `$8003`; map pointer bank 2; descriptor table
  bank 5; inline CHR list bank 1; exit lists fixed `$C73C/$C73F` area (bottom record `$C76F`
  threshold 0 -> room 0x2D and `$C772` -> 0x0F/0x11 area; see world graph exact records). Hidden T13
  wrench record 2 placed in this room (`T13` table `$F599`, stride 10); hidden-secret entries in
  bank-13 tables; script stream `$A949`: bridge animation `$95DA`, T13 scan `$8966`, OAM
  priority pass, B8C5 ambient, bank-8 scratch particles `$FC2B/$B9FA`, decor animation `$A30D`
  table `$A3C6` (tiles 0x1F/0x20 bytes 5–7/13–15), bonus entity group `$B252`, ambient
  `$F9D6 -> $BEFC` (fill loop consumption depends on OAM cursor).
- **T02 handlers:** h9 wandering hazard (`$9A??` variant), plus standard handoffs; see scene JSON
  `reconstructed/rooms/room_17.json` and `game_ir.json`.
- **Reachability:** `naturally_reachable`; observed at tick 3227 (frame 4126) via Room 0x0F bottom
  exit; key/wrench route: wrench record 2 picked up naturally at tick 3945 (queue.b0 = 2).
- **World graph:** 6 outgoing transitions (exit-list + scripted/special); 1 incoming exit-list
  transition from 0x0F; no item requirement beyond earlier progression.
- **Gameplay integration:** bottom exit triggers Room 0x2D transition at tick 4825; player world_x
  sweep, camera scroll, h9 hazard and bonus/ambient OAM all match natural MesenCE capture.
- **Presentation:** palettes/tilemap/block map/dynamic patches 136,137 (bridge repair, axe handler 6,
  not triggered naturally); CHR overlay includes T13 inventory icon tiles D7/DB/DF/E3 and decor
  animation. CHR exact at all captured checkpoints (28/28); OAM exact on all normal checkpoints;
  pixels exact at 3261/3262, remaining 4 checkpoints only classified residuals.
- **Validation:** state mandatory mismatches 0 on every tick/checkpoint; D1/D3 historical captures
  had mapped this room's early route; new N1 capture confirms onward traversal.

## Room 0x2D — Diamond mines / elevator control machines

- **ROM/static:** T01 header/map bank 2/descriptor bank 5/palette block bank 1/inline CHR bank 1;
  exit-list bottom `$C73F` -> Room 0x2E; script stream entries include control-machine draw
  `$BAFC` (4 columns of tile `$92/$91`, tile/attr phases), T13 scan, OAM priority pass alt
  threshold 115, meter bonus objects, lift object, ambient/decor, T02 handlers h12 visited bonus
  (`$9F13`, params 0/1), h5 oscillating bonus (`$95D5`, params 21–23), h10 horizontal moving
  platforms (`$9C51`, params 23–25). T13 item-use handler 31 (`wrench`, record 2) sets lift
  progression flags `$0738–$073B` via control machine in required room 0x2D.
- **Reachability:** `naturally_reachable`; observed tick 4825 (frame 5724), load complete 4839.
  Wrench use at tick 5264 sets `elevator.room2d_lift_enabled`, `room2e`, `room2f`, `room2f_far`
  = 1 (persisted to end of capture). Lift `$0738` ride reaches bottom exit -> Room 0x2E at tick 6116
  (frame 7015), load complete 6130.
- **Presentation:** priority pass alt threshold 115; dynamic patches 136/137 are actually on Room
  0x11; Room 0x2D dynamic/stream metadata; HUD/item icon overlay; T13 inventory CHR; h5/h10/h12
  OAM exact; hidden-star OAM/pixel residual D24-01 only.
- **Validation:** state/CHR/palette/NT exact modulo classified audio/hidden-star cooldown; OAM 0
  unclassified; pixels 0 unclassified. Wrench control-machine use event observed at tick 5264.

## Room 0x2E — Mines / underground near disused railway track

- **ROM/static:** T01/map/descriptor/exit pointers; script stream `$B6C1` includes mine-cart trigger
  `$99A2` (world_x threshold 135, counter 104, release 4, anim state 0x1D, top exit `$C859` to
  special stub 0x7D), T13 scan, priority pass alt, meter bonus objects, T02 handlers h5 params
  24–29, h12 visited bonus params 2–5, h8 bouncing meter object `$9991` param 25 (table `$8D4B`
  stride 7; vectors `$9A?`), etc.
- **Reachability:** `conditionally_reachable` (requires wrench progression/lift flags) and
  `naturally_observed`; entered tick 6116 (frame 7015), load complete 6130.
- **Runtime calibration discovered:** bouncing h8 visibility gate bank1 `$99B1–$99C3`: skip when
  `(x_min_hi - 1) > p_hi` (BCS) or `(x_max_hi + 1) < p_hi` (BCC). Prior model missed the left-side
  skip; at tick 7178 the original freezes h8 state (52,3,41,69,24) while model kept moving and
  consumed RNG at tick 7200. Fix restores h8 state/RNG (0 mandatory state mismatches through
  Room 0x2E and beyond).
- **Presentation:** CHR/palette/NT exact at all checkpoints; OAM exact except hidden-star residual
  at 6201/6231/6251/6351; pixels 0 unclassified (residuals hidden-star + minor boundary dot phase).
- **Natural extension:** lift hold right (ticks 6401–6613), b (6614–6635), wait lift ride
  (6636–6730), left traversal with 4-tick `a+left` jumps every 35 ticks (6731–7227), wait (7228–7241);
  bottom exit to Room 0x2F at tick 7227, load complete tick 7241. Windows recorded in
  `reconstructed/room2f_extension_windows.json` and combined scenario
  `scenarios/n1_natural_route_0_to_0x2F.json`.

## Room 0x2F — Deepest diamond mine tunnels

- **ROM/static:** T01 header/map bank 2/descriptor bank 5/palette block/inline CHR bank 1; exits
  per ROM table; script stream `$B793` entries: bonus entity group `$B129` (shared scratch 6x4 B,
  RNG spawn rejection, displacement, y motion/despawn `$BE..$DB -> 0`, attr `(rng.a & $C0)|1|0x20`
  when negative speed & y>=0x50, tiles `$BA/$BB`, overlap meter +8 when timer==0), T13 scan,
  OAM priority pass alt threshold 115, meter bonus objects, h12 visited bonus params 6–8, h0
  oscillating meter objects params 55/56 (chain tiles, RNG idle trigger), ambient/decor `$A2F9`
  table `$A456` (tiles 0x17/0x18).
- **Reachability:** `conditionally_reachable` (wrench/lift progression prerequisite) and newly
  `naturally_observed` true in Phase 24–27 via N1 natural capture (tick 7227 entry, loaded 7241;
  final state tick 7420 Room 0x2F world_x 366 screen_y 104 score 186; queue/keys preserved).
- **Runtime calibration discovered:** `$B199–$B19C` active-slot sentinel `x_hi == 0` skips
  displacement/update and draw; `$B1FB` reads `$0A` **per entity during the tick**, so spawn ticks
  that advance RNG between entities need draw-time RNG state. Engine now emits
  `oam.b129_draw_attrs` / `oam.b252_draw_attrs` per-tick events (v0.16 config) and composer uses
  per-entity attrs (e.g. tick 7328 attr 0xE1 from draw-time rng.a 213, not end-of-tick 0x61).
  Probe capture `n1_route_to_2f_room2f_probe` confirms reference OAM slot attr.
- **NMI $09 gate discovered:** natural load probe (`n1_route_to_2f_load_probe`, ticks 7226–7245)
  shows RAM `$09=0` during blocking load ticks 7228–7240 and on exit-resume tick 7242, with
  cursor/meter.timer frozen; original NMI `$D437/$D49D` runs PPU/cursor/meter only when `$09 != 0`
  while audio path `$D4E9` runs. v0.16 IR adds this gate to `nmi_tick`; fixes meter.timer 94-tick
  mismatch and load-tick cursor differences, preserving all historical v0.13/14/15 documents.
- **Presentation:** CHR/palette/NT exact at all checkpoints; OAM 0 unclassified (residuals only
  hidden-star cooldown/cursor); pixels 0 unclassified; room entry tick 7241 pixel-exact after
  tick t-2 screenshot alignment.
- **Investigation conclusion:** 0x2F is a real, reachable room with live bonus-entity gameplay and
  oscillating hazards; its static ROM data matches runtime behavior; no debugger/RAM injection used.
