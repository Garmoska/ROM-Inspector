# The Fantastic Adventures of Dizzy — Reconstruction Player Controls Guide

## Starting the game (Windows one-folder release)

1. Run `DizzyReconstruction.exe` from the release folder (`dist/DizzyReconstruction/` or the copied clean folder).
   No ROM file or development files are needed; the Game IR v0.22.2 assets are bundled.
2. On the title screen choose **New Game**, **Continue** (if a save exists), **Options**, or **Exit**.
   - Up/Down: select, A/Z/Space or Enter/Start: confirm, B/X or Esc/Pause: back/exit.
3. **Options** lets you adjust Music/SFX volume, Mute, Fullscreen, Window Scale and Back.
4. `F3` or `` ` `` toggles the optional diagnostic overlay (not needed for normal play).

## In-game controls

| Action | Keyboard (default) | Gamepad |
|---|---|---|
| Move / climb / steer | Arrow keys | D-pad or left stick |
| A — jump, advance dialogue, confirm | `Z` or `Space` | Button A (0) |
| B — pick up / use item, back | `X` | Button B (1) |
| Start — confirm menus / advance dialogue (keyboard) | `Enter` | Button Start (7) also pauses |
| Select | `Right Shift` | Button Back/Select (6) |
| Pause / back | `Esc` | Button Start (7) |

Notes:
- **Controller Start also opens the pause menu during normal play.** Use **A** to advance dialogue or confirm;
  keyboard **Enter** (Start) is safe for dialogue/menus because Escape is the separate keyboard pause key.
- Pick up items by standing at the object and pressing **B**. Use the active inventory item by pressing **B**
  near the correct person/place. A dialogue box opens for conversations; press **A** (or Enter) to advance/close.
- The HUD shows score, lives, the meter, and your inventory icon groups. The star counter (250 total) is shown
  in the HUD popup when a star is collected.
- Losing a life plays the shared life-lost screen and respawns at the checkpoint; when lives are exhausted
  the game-over menu offers Restart or Return to Title.

## Saving and loading

- **Pause (`Esc`) → Save Game** saves at any safe normal-room state. **Return to Title** returns to the title
  menu; **Continue** reloads the latest save.
- The game also autosaves safely after room loads.
- Saving is intentionally refused while a room is loading or a mini-game is active (a clear message is shown).
- Saves are version-checked and reject corrupted or incompatible files without crashing.

## Mini-game controls and tips

| Mini-game | Entry (world) | Controls | Goal / tip |
|---|---|---|---|
| **Showdown in Zaks' Tower** (Bank 9) | Room 0x22 top exit after all 250 stars | D-pad left/right, A jump | Reach Zaks at the left end of the tower (hold left). |
| **Bubble Dizzy** (Bank 10) | Room 0x1A bottom (far right) or 0x26 bottom | D-pad left/right; A boost/steady | Ride/steer to bubbles to drift left before oxygen runs out; at the left end (map column 7) swim right to the exit. |
| **Archery Game** (Bank 11) | Room 0x1D doorway (needs portcullis winch flag and crossbow) | D-pad aim sight, A shoot, B duck | Shoot targets before the fail countdown; duck to avoid thrown objects. |
| **Mine Cart Ride** (Bank 13) | Room 0x2E top exit (far left) | D-pad steer; left/right/up at track junctions | Stay on the track and take an exit tile; brief timed inputs steer at junctions. Crashing costs a life. |
| **Dizzy Down the Rapids** (Bank 14) | Room 0x13 bottom exit or 0x1E top exit | D-pad six-direction steering (combine buttons for diagonals) | Follow the river channel; steer left at the fork to avoid the right dead-end branch; collect hidden stars and complete the run. |

## Troubleshooting

- If no audio is needed (e.g., remote desktop), launch with `--no-audio`.
- `--diagnostics` prints the bundled Game IR version/hash/resource summary; `--playability-selftest` runs the
  diagnostic ordinary-input check of all five mini-games (developer/diagnostic use only).
- In case of corrupted or incompatible save, the title screen reports the save error and still allows New Game.
