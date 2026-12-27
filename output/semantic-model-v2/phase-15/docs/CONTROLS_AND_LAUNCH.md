# Phase 15 — Launch Instructions, Keyboard Mapping and Debug Overlay

## Requirements

- Windows development environment described in the repository README (Python 3.13 present).
- Existing project dependencies: Pillow, jsonschema, pytest; plus **pygame 2.6.1** already installed
  in the project Python environment (the historical `game_ir.adapters.pygame_adapter` already used
  optional pygame). No new pip install was needed.
- Game IR v0.13.0 at
  `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json` and its
  `assets/` directory (loaded automatically relative to the IR file).
- ROM is **not** required to run the prototype. (The ROM is used only by the optional FCEUX
  validation tools.)

Run commands from the repository root `C:\Leonov\ROM-Inspector-git`.

## Launch

Interactive window (default: 3× nearest-neighbour scale, 768×672; debug overlay hidden):

```powershell
python runtime/run_room0_prototype.py
```

Start with the debug overlay visible and explicit scale:

```powershell
python runtime/run_room0_prototype.py --debug --scale 3
```

Other options:

```powershell
python runtime/run_room0_prototype.py --game-ir <path-to-game_ir.json>
python runtime/run_room0_prototype.py --no-audio            # disable optional approximate SFX cue sink
python runtime/run_room0_prototype.py --max-frames 30 --screenshot out.png   # smoke/capture run
python runtime/run_room0_prototype.py --help
```

Optional module entry (requires `src` on `PYTHONPATH`):

```powershell
$env:PYTHONPATH = "src"; python -m game_ir.presentation --debug
```

The window title is `Dizzy Room 0 prototype (Game IR v0.13.0)`. The application starts at the IR’s
documented Room 0 initial state (IR tick 0, reference frame 899) — no title/menu boot sequence is
simulated because the Game IR starts at that documented interactive state.

## Default keyboard mapping

The mapping follows the original NES controller semantics and the IR `input.actions` definitions:

| Physical key | NES button / action ID | Behavior |
|---|---|---|
| Left arrow | D-pad Left → `left` | held movement left (runtime decides acceleration/collision) |
| Right arrow | D-pad Right → `right` | held movement right |
| `Z` or `Space` | A → `a` | jump (held A bit; runtime triggers jump from idle) |
| `X` | B → `b` | action / interact (runtime item-use animation and dispatch) |
| `Enter` | Start → `start` | edge-press action declared in IR (not consumed by Room 0 IR logic) |
| `R` | — (prototype UI) | restart Room 0 scenario: fresh `Engine`, scheduler/accumulator reset, input cleared |
| `F3` or `` ` `` (backquote) | — (prototype UI) | toggle debug overlay on/off |
| `Esc` or window close | — | quit |

Input handling notes:

- Key down/up are handled as events; holding a movement/jump/action key produces held action state
  each simulation tick.
- A key pressed and released between two simulation ticks is retained for one tick so quick taps are
  never lost.
- Repeated key-down events do not re-trigger edge-press actions or duplicate presses.
- Window focus loss (`WINDOWFOCUSLOST`) clears all held keys and pending presses so no button stays
  stuck; after regaining focus keys must be pressed again.
- Restart (`R`) also clears held input; after restart the initial tick-0 state hash is identical to a
  fresh launch.

## Debug overlay

Press `F3` or backquote to toggle. It reads the authoritative runtime state on every render (no
independent copy) and displays:

- room id / scene name, simulation tick, IR `frame`, loading flag/ticks left;
- player `world_x`, `screen_x`, `screen_y`, `vel_y` (and signed value), `grounded`, `air_frames`;
- movement `dir.request`, `dir.active`, `accel`, `frac_x`, `player.mode`, `player.submode`;
- animation `anim_state`, `anim_index`, `anim_tile`, `anim_flip`, sampled `input_raw` and decoded
  `input.left/right/a`;
- scroll `left_x`, `fine`, `ring_col`, `map_col`, `boundary`, `room.width_blocks`;
- inventory queue `A[0..3]`, `B[0..3]`, active slot `queue.b3`, timers, `queue.f2`;
- `score`, key active var `t13.record_09_active`, `script.flag_word`,
  `progress.visited_flag0`, `pickup.pending`;
- the last three non-APU runtime events (e.g. `t332 object.picked_up ...`,
  `t576 item.used ...`).

## Error handling

| Situation | Behavior |
|---|---|
| Missing Game IR file (`--game-ir` or default) | stderr `error: Game IR file not found: <path>`, exit code 2, no window |
| Missing/corrupt extracted asset or hash mismatch | `GameIrResourceError` message printed to stderr, exit code 2 |
| Invalid `--scale` / `--max-frames` | clear usage error, exit code 2 |
| pygame unavailable | clear `RuntimeError` installation hint, exit code 1 |
| FCEUX not used by the app | not required to launch the prototype |

## Known limitations (details in `../PHASE_15_IMPLEMENTATION_REPORT.md` and
`../discrepancy_register.md`)

- Room 0 only; other scenes exist in the IR and the renderer can read them, but Phase 15 does not
  target all-room traversal.
- HUD colours differ from the original’s mid-frame raster palette effect (U07); HUD fifth row
  (PPU row 28) and HUD OAM overlay sprites (U06) are not reconstructed.
- Door-open dynamic VRAM tiles after using the key and the auxiliary `$F4E1` objects are not
  rendered; interaction state (key pickup, inventory, score +2, visited flag) works.
- APU waveform synthesis is not reconstructed; the optional audio sink is an approximate beep for
  SFX 9 inherited from the existing adapter (`--no-audio` disables it).
- Death/respawn/game-over/title flows, Room 0x2F lift, and unmodeled item-use handlers remain out of
  scope as documented by Game IR v0.13.0 / Phase 14.1.
