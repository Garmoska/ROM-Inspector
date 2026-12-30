# Controls and Launch — Phase 20–23 Multi-Room Prototype

## Default launch (Game IR v0.15.0)

```powershell
cd C:\Leonov\ROM-Inspector-git
python runtime/run_room0_prototype.py
```

The default interactive IR is now the additive multi-room **Game IR v0.15.0**
document:

`output/semantic-model-v2/phase-20-23/game_ir.json`

The prototype still runs through the existing `InputAdapter` -> `FixedStepScheduler`
(60 Hz) -> `Room0Session` -> `Game IR Engine.step(actions)` -> presentation model
-> version-aware renderer -> pygame desktop window path. The Engine remains
authoritative for movement, collision, inventory, key/door interaction, room
transitions, score and world state.

## Explicit older versions (backward compatibility)

```powershell
# Historical v0.14.0 Room 0 prototype
python runtime/run_room0_prototype.py --game-ir output/semantic-model-v2/phase-16-19/game_ir.json

# Historical v0.13.0 legacy renderer
python runtime/run_room0_prototype.py --game-ir output/semantic-model-v2/phase-14/vertical_slice/game_ir.json
```

`DEFAULT_GAME_IR` (Phase 15 v0.13.0 path) and `CURRENT_GAME_IR` (Phase 16–19
v0.14.0 path) Python constants remain exported for historical tools/tests;
`PHASE20_23_GAME_IR` / `ACTIVE_GAME_IR` and `resolve_game_ir_path(None)` select
v0.15.0.

## Controls (unchanged)

| Key | Action |
|---|---|
| Left / Right arrows | Move left / right |
| Z or Space | Jump (NES A) |
| X | Action / interact / use key (NES B) |
| Enter | Start edge press (unused in the modeled slice) |
| R | Restart to tick 0 initial state |
| F3 or ` | Toggle runtime debug overlay |
| Esc | Clean exit |

## Useful CLI options

```powershell
python runtime/run_room0_prototype.py --scale 3 --debug
python runtime/run_room0_prototype.py --no-audio
python runtime/run_room0_prototype.py --max-frames 30 --screenshot out.png
python runtime/run_room0_prototype.py --state-log run_state.ndjson
```

- `--scale N` — integer nearest-neighbour display scale (default 3; 256x224
  canvas -> `256*N x 224*N` window client area). On Windows the app requests
  per-monitor DPI awareness so the real window stays at the requested pixel scale.
- `--no-audio` — disable the optional approximate audio cue sink (waveform
  synthesis is out of scope; semantic audio events remain in the Engine).
- `--max-frames N` — exit after N rendered frames (smoke testing).
- `--screenshot PATH` — save final window surface PNG before exit.
- `--state-log PATH` — write NDJSON per-frame runtime state/frame-hash evidence
  (metadata line + frame 0 state line + one state line per rendered frame).
  Used by `tools/game_ir/phase20_23_real_window_test.py`.

## Supported rooms in v0.15.0

| Room ID | Hex | Scene | Status |
|---|---|---|---|
| 0 | 0x00 | `room_0` | Room 0 complete: HUD raster, door patches, popup `$FC11`, meter HUD, T13 key, lock/loading |
| 14 | 0x0E | `room_0e` | Reconstructed/validated: palette/backdrop `$2C`, scrolling map, priority pass, T02 oscillators/toggles, ambient `$B8C5`, region effect `$AE0B`, T13 items, dynamic HUD CHR, loading/transition |
| 13 | 0x0D | `room_13` | Reconstructed/validated: palette/backdrop, scrolling map, priority pass, T02 oscillators + moving meter platform `h6`, ambient, collectibles/secret, loading/transition |
| 15 | 0x0F | `room_15` | Reconstructed/validated: palette/backdrop, scrolling map, priority pass, vertical lift chain, T02 oscillator + bouncing object `h8`, secret trigger, loading/transition |

Rooms 17/45/46/47 (`room_11`, `room_2d`, `room_2e`, `room_2f`) are semantically
modeled in v0.13/v0.14/v0.15 but are not reachable from Room 0 through modeled
transitions; v0.15 falls back to the legacy renderer there and they are outside
this mission's presentation-validation scope.

## Debugging and notes

- F3 overlay displays authoritative Engine state lines (`build_debug_lines`).
- The renderer is read-only: `session.render()` does not mutate Engine vars/events.
- Room transitions are driven exclusively by authoritative Engine events/vars
  (`scene.room_id`, `scene.loading`, `scene.exit_transition`, `scene.room_loaded`);
  no room sequence is hardcoded in the renderer.
- Blocking-load presentation phases are deterministic: steps 0–11 all-black NES
  index 13, step 12 uniform room backdrop, step 13+ full background/HUD with
  playfield sprites suppressed through the `scene.room_loaded` tick; the next
  normal gameplay tick draws playfield sprites.
- See `docs/MULTI_ROOM_RUNTIME.md`, `docs/VALIDATION_REPRODUCTION.md`,
  `docs/METER_HUD_INVESTIGATION.md`, `docs/SCANLINE_192_TIMING.md`.

## Manual desktop verification checklist (optional human confirmation)

1. Launch `python runtime/run_room0_prototype.py` (default v0.15.0); confirm window caption
   `Dizzy multi-room prototype (Game IR v0.15.0)` and 768x672 client at scale 3.
2. Hold Right to walk/jump along the natural Room 0 path; press Z to jump onto the
   platform and approach the key; confirm key disappears on pickup and appears in HUD
   inventory, moving across slots into slot 3.
3. Walk to the door at the right and press X; confirm door tiles visually change
   (two deferred patches), score increments, then use X again to enter Room 0x0E;
   confirm black/backdrop loading phases followed by Room 0x0E playfield/HUD.
4. Press F3 to show the runtime debug overlay and press F3 again to hide.
5. Press R to restart; confirm Room 0 initial frame/score/HUD restored.
6. Press Esc; confirm clean exit (exit code 0).
