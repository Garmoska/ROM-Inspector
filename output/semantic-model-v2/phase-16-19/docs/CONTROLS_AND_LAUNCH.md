# Phase 16-19 — Launch Instructions, Controls, Debug Overlay and Manual Test Procedure

## Requirements
- Python 3.13 environment with pygame 2.x, Pillow, jsonschema, pytest (existing project environment).
- Current Game IR: `output/semantic-model-v2/phase-16-19/game_ir.json` (v0.14.0) with its `assets/` directory.
- Historical Game IR v0.13.0 remains at `output/semantic-model-v2/phase-14/vertical_slice/game_ir.json` and can still be launched with `--game-ir`.
- ROM is not required to run the prototype.

## Launch (from repository root)
```powershell
python runtime/run_room0_prototype.py                         # v0.14.0 default, 3x scale
python runtime/run_room0_prototype.py --debug --scale 3       # debug overlay visible at launch
python runtime/run_room0_prototype.py --no-audio              # disable optional approximate SFX cue
python runtime/run_room0_prototype.py --scale 2 --no-audio    # 2x scale
python runtime/run_room0_prototype.py --game-ir output/semantic-model-v2/phase-14/vertical_slice/game_ir.json  # legacy v0.13.0
python runtime/run_room0_prototype.py --max-frames 30 --screenshot out.png  # smoke/capture
python runtime/run_room0_prototype.py --help
```
Window title: `Dizzy Room 0 prototype (Game IR v0.14.0)`. The 256x224 canvas matches the FCEUX 256x224 reference viewport (PPU scanlines 8..231); playfield rows 0..183, transition row 184, HUD 40-row region rows 184..223 (forced blank, full 4-row HUD window including HUD row 28, forced blank) are all rendered. Windows DPI scaling may multiply physical window pixels (e.g. 200% desktop scaling with `--scale 2` -> 1024x896 physical capture for a 512x448 logical window).

## Controls
| Key | Action |
|---|---|
| Left / Right arrows | Move |
| Z or Space | Jump (NES A) |
| X | Action / interact (NES B; with key in door position uses the key) |
| Enter | Start (IR edge-press) |
| R | Restart Room 0 (fresh Engine, scheduler/input cleared) |
| F3 or backquote ` | Toggle debug overlay |
| Esc / window close | Quit |

## Debug overlay
Shows room/scene, tick/frame, player position/velocity/grounded, movement/anim state, scroll, inventory queues/timers, score, key active state, script/visited flags and last non-APU events from authoritative `engine.vars`/`engine.events`.

## Automated real-window evidence (Phase 19)
`python tools/game_ir/phase16_19_real_window_test.py` launches the actual window with real SDL video, focuses it, injects OS keyboard events via `user32.keybd_event`, captures client-area screenshots and verifies:
window title/caption, initial render, Right movement, Z jump, X action, F3 overlay toggle, R restart, Esc clean exit (`restart_count=1`, rc=0).
It does **not** replay the exact 600-tick natural key/door sequence through the real keyboard path; that path is covered by deterministic SDL-dummy prototype input/scheduler/renderer tests and pixel-exact FCEUX comparison. QG-19-06 is therefore PARTIAL.

## Manual real-window test procedure (door, HUD, transition)
1. Launch `python runtime/run_room0_prototype.py --debug --scale 2 --no-audio`.
2. Walk right (hold Right ~1s), jump right/left over the obstacle as in natural play to reach the key at world (100,40), press X near the key; verify score/HUD updates and the key icon appears in the appropriate inventory slot box (HUD inventory icon group; key icon tiles E7-EA).
3. Walk right to the door region (~world x 431) and press X to use the key. Verify:
   - score becomes 0002 (`SCORE 0002`), inventory clears,
   - the upper door opening appears in two one-tick stages (deferred patches 44 then 52) on the following frames,
   - pressing X again near the doorway triggers the Room 0 -> Room 0x0E transition (Room 0x0E uses legacy v0.13 presentation; out of Phase 16-19 Room 0 presentation scope).
4. Press F3 to inspect debug overlay: events include object.picked_up (record 9), item.used (door_transition_handler), score +2, visited flag 0 set.
5. Press R to restart (state/tick returns to Room 0 initial), F3 to hide overlay, Esc to quit cleanly.
Note: exact natural-input tick windows are defined in `scenarios/s4_key_interaction.json` and `scenarios/s5_room_transition.json`; deterministic reproduction is available via the automated harness if manual timing differs.

## Error handling
Missing Game IR -> stderr `error: Game IR file not found: ...`, exit 2. Missing/corrupt asset -> resource error exit 2. Invalid --scale/--max-frames -> usage error exit 2. pygame missing -> RuntimeError hint exit 1.
