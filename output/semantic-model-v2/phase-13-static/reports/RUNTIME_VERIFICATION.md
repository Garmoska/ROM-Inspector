# Phase 13 static-first — targeted natural runtime verification (Stage D)

All captures use the original ROM and **natural controller input only** (no state/RAM injection).
Capture template: `tools/game_ir/capture_phase13_static.lua.tmpl`; runner: `tools/game_ir/run_phase13_static_capture.py`.
Emulator: MesenCE (`C:\Leonov\mesence-recon\dist\mesen-nightly\Mesen.exe`). Frame-to-tick: tick = frame - 899.
Machine-readable summary: `runtime/verification_summary.json`.

## D1 — Short room 0x11 prefix validation (frames 1–4400; comparison window 4126–4400)

- Scenario: `runtime/d1_prefix_4400_scenario.json` (prefix inputs + truncated existing full scenario to tick 3501).
- Runs: `runtime/d1_run1`, `runtime/d1_run2`; states byte-identical: **True**.
- `states.ndjson` SHA-256: `2328c39f469cdde9beaf96439cb0b9e4cc476818c83060a68bd8656ce20e264c`.
- Matches existing `full_ref` capture on all common fields for frames 1–4400: **True**.
- Key model checks: frame 4148 FC9E calls = 36 = (256-112)/4; frame 4363 cursor 220 -> 9 calls, meter $F3 20->25 ($B252 +5); frame 4398 $F3 reaches saturation (>=96) -> $AA 0->1 and $F3 clamps to 95; cursor/star-effect ($076F) interaction matches the static ledger.
- Result: **PASS**. No unexplained mandatory mismatch in the targeted window.

## D2 — Natural wrench pickup (room 0x11)

- Scenario: `runtime/d2_wrench_scenario.json`; runs: `runtime/d2_run1`, `runtime/d2_run2`; identical states: **True**.
- Input path: prefix into room 0x11, walk right, jump at tick 3875-3876 onto the rock platform, stop at x=1387, press B twice (ticks 3922-3924, 3932-3934).
- Result: player reaches x=1387,y=136; T13 record-2 pickup event `$8B22` fires at frame 4844 (tick 3945); SFX 12 requested (`$F98D` A=12); compact record 2 at `$05D7-$05DB` changes from `11 66 05 78 04` to `11 66 05 00 04` (screen_y cleared -> picked up); inventory queue records wrench at `$0596`=2 while active slot `$0599` remains 7 (rope). Player anim state `$A5` 0x10 -> 0x11 matches the static T13 slot-scan pickup condition.
- Result: **PASS** (natural, repeatable).

## D3 — Natural controller activation, lift behavior, persistence

- Scenario: `runtime/d3_controller_lift_scenario.json`; runs: `runtime/d3_run1`, `runtime/d3_run2`, `runtime/d3_run3`; all artifacts byte-identical: **True**.
- Path (one continuous natural-input run): room 0x11 wrench pickup -> consume rope (B taps) -> hop-left route to avoid B252/T02 meter objects -> fall through left bottom exit -> room 0x2D (tick ~4822/5 entry) -> walk right down slope -> stop at x=1027 (hitbox 993..1041) -> B use wrench -> lift top x~180 -> B board -> descend -> bottom gap x~450 -> room 0x2E.
- Controller activation observed at tick 5264 (frame 6163): events `$8BC0` dispatch, `$F98D` SFX 12, `$BACC` handler 31, `$8C30` display clear, `$BAEA/$BAED/$BAF0/$BAF3` flag writes, `$D3F4`(A=1,Y=2); flags `$0738-$073B` all 0 -> 1 (first all-1 row frame 6163/tick 5264); score digit `$03E4` increments 212 -> 213; item consumed (`$0599` 2 -> 0 by tick 5300); control-machine OAM sprites tiles `$92/$91` appear after activation (frame 6159 none; frame 6185 five sprites).
- Lift `$0738` (room 0x2D entry 5: wx=180, y_top=63, y_alt=159): overlap at tick ~5765 sets mode 0x80->0; boarding via B animation state `$A5=0x11` at tick ~5819 triggers `$F98D` SFX 14, state `$A5=0x12`, mode=1; lift moves 1 px/frame (y 63->159 over 96 frames, ticks ~5819-5915); player `$A3 = lift_y + 2` throughout; arrival at y_alt=159 sets mode 0, `$F98D` SFX 18, `$A5=0`. (An additional SFX 3 stream is requested each riding frame from caller `$82CF` – observed, source not decoded.)
- Persistence across room change: bottom exit at x~450 -> room 0x2E at frame 7015; `$0738-$073B` remain [1,1,1,1]; lift state `$03C7` resets 0 then initializes 63 (room 0x2E entry 6 y_top=63), confirming room-change reset of lift position but not flags.
- Repeat use: not applicable/testable – only one T13 record-2 wrench exists and dispatch consumes it; re-entering room 0x2D keeps flags/machine active (persistence observed).
- Invalid use: separate capture `runtime/d3_invalid_run1` (scenario `d3_invalid_use_room11_scenario.json`) attempted B-use of the wrench while still in room 0x11: item-use animation `$A5=0x10->0x11` occurred but a T13 slot-scan pickup (`$8B22`/SFX 12) fired in the same frame setting `$F2 != 0`, so `$8BC0` dispatch was pre-empted; wrench stayed in `$0599`=2 and flags stayed 0. Additionally, in `d3_probe5` the wrench was dispatched in room 0x2D at x=1049 (outside the hitbox): handler 31 failed the overlap, flags stayed 0, SFX 12 played, item consumed. Handler-31 room-mismatch path itself is statically confirmed (`$BACC CMP #$2D; BNE RTS`).
- Result: **PASS** for controller/lift/persistence; invalid-use-outside-room at handler level NOT OBSERVED (documented limitation).

## D4 — Optional death/reset experiment

- Not performed: the primary natural routes succeeded without death/reset in the targeted window; flags-during-death remains **UNKNOWN** (static: new-game RAM clear `$EE87-$EEA0` clears `$0733-$073B`; room change does not).

## Capture inventory

- `runtime/d1_run1`, `runtime/d1_run2` (frames 1–4400) — D1
- `runtime/d2_run1`, `runtime/d2_run2` (frames 1–4859) — D2
- `runtime/d3_run1`, `runtime/d3_run2`, `runtime/d3_run3` (frames 1–7299) — D3
- `runtime/d3_invalid_run1` (frames 1–5199) — invalid-use attempt
- Exploratory captures (`probe_*`, `d2_try1`, `d3_probe*`) retained for audit; not used as acceptance evidence.

