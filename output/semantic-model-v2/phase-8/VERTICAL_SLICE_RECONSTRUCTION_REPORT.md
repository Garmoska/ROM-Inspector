# Phase 8 — Vertical Slice Reconstruction Report

**Selected slice:** `CAND-C` — Room 0 walk-and-jump scripted object pickup (Dizzy's house)
**Source ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`
**Epistemic tags:** `OBSERVED`, `STATIC`, `DERIVED`, `HYPOTHESIS`, `UNKNOWN`

## 1. Scenario boundary

The slice starts from the canonical, statically derived Room 0 interactive state that the original reaches after natural boot input (Start 620–623, Start 820–823; equivalent to original emulator `endFrame 899`). Intro/logo/curtain screens and room transitions are outside the slice. The deterministic slice input is:

- original frames 900–952 (runtime ticks 1–53): Left held;
- original frames 948–952 (runtime ticks 49–53): A held (jump);
- neutral afterwards through frame 1149 (runtime tick 250).

No emulator state or memory injection is used. Runtime capture bytes are never used as reconstruction input.

## 2. Reconstructed behavior (all verified frame-by-frame against the original)

| Area | Reconstructed operation | Evidence | Confidence |
|---|---|---|---|
| Player horizontal motion | Acceleration index `$CF` (0→`$30`; restart sentinel `$FF`), speed table `$86F5` (1/256 px fractional accumulator `$D2`), integer step 2 at max else 1 else 0, 16-bit world X (`$9C/$9D`). | Disassembly `$8695-$8725`; reference states 900–952 | OBSERVED |
| Camera-follow scroll | `$8726` pulls screen X toward `0x80` by ±1/±2 into pending delta `$5B`; `$C9C4` consumes delta to advance ring col `$4F`, map col `$4E`, fine `$11`; left boundary clamps at map col 8 / fine multiple of 32, boundary status `$03B4=2`; left edge world X = `((($4E-8)*4 + ($4F&3))*8 + ($11&7))` (`$03BB/$03BC`). | Disassembly `$C9C4-$CB59`, `$8624-$8694`; states 900–1149 | OBSERVED |
| Screen sync / bounds | `$8624` computes screen X = world X − left edge and applies `$864E` out-of-bounds revert; latches `$A4/$A0`. | Disassembly; states match | OBSERVED |
| Input decode | `$85D2`: Left wins if both pressed; `$B6/$B7` held flags; direction request `$D0`, active `$D1`; acceleration restart on direction change; A held `$B8`; A-press `$B9` only when state 0. | Disassembly `$85D2-$8623`; tick 1 state | OBSERVED |
| Jump and vertical integration | Jump sets `vel_y=$F0`, desired state = 3+direction; increment each frame; positive capped to `$0F` (or 4 in submode 2); displacement = arithmetic `>>2` (extra `>>1` if state<3 and air frames<8); air counter `$AD` and long-fall counter `$03CC`; ceiling branch when `screen_y<0x38`. | Disassembly `$82E7-$85B1`; jump arc ticks 49–72 | OBSERVED |
| Collision | `$DF48`: pixel → tile via descriptor tile collision class + bank-1 aux mask table; solid grid 60×24 derived statically. Floor row 22, table row 18, ceiling beam row 3. Horizontal collision during movement when camera advances (left checks `screen_x-8`, right `screen_x+8`, Y=`screen_y-12`) reverts camera and re-syncs; jump blocked at table face on tick 53. Landing checks `screen_y-1` at `screen_x±4`, snaps 1 px, grounded=1. | Disassembly `$DF48-$E03A`, `$8338-$835C`; tick 53/72 | OBSERVED |
| Animation state machine | `$D0C8/$D0DA/$D12E`: state requests, early equality return, grounded pickup interception, script stepping every 4 frames (`frame&3==0`), flip bit from script bit6, tile selector low 6 bits, high-bit state transition with nested/outer double-run semantics. | Disassembly `$D0C8-$D150`; state/index/tile fields 251 ticks | OBSERVED |
| Scripted room object | Room 0 T02 entry 0 → handler `$9365`, table `$8BA0` entry 11 (world X `$0050`, Y `$86`), tile base `$CF`; flag word bit 0; visibility high/low rule; overlap via `$F84C` parameters (`y_a=$96`, y extent 10, x center `$58`, x extent 12 ⇒ `140<screen_y≤160`, `76<world_x≤100`); on overlap flag word `$FF→$FE`, `$03D3=1`. Drawn before overlap test, so visible on trigger tick. | Disassembly `$8650-$86CD`, `$9365-$93C9`, `$F84C-$F882`; events 917A at frame 952; OAM 952/971 | OBSERVED |
| Pickup resolution | On landing with pending pickup and grounded, next animation transition intercepts to state `$1C`, clearing pending/dir/accel. State `$1C` script: 17 bytes × 4 frames; every 8 frames requests SFX 9; at index 1 calls `$D3F4(2,3)` (+2 score, 4 times) and `$F328($F1)` meter add; score reaches 8, SFX 9 at ticks 95,103,…,151. | Disassembly `$D0DA-$D119`, `$D3F4`, `$F328/$F374`, `$F98D`; events 991–1050 | OBSERVED |
| Meter/hud timer | `$F328` signed add to `$F3` (clamped 0..`$5F`), timer `$F5=100`; `$F374` decrements timer, steps display `$F4`, emits HUD refresh when timer expires; matches `$F3/$F4/$F5` at all ticks. F2CD sprite/nametable side effects not reproduced (presentation). | Disassembly `$F328-$F3AB`; state `$F3/$F4/$F5` | OBSERVED (state) / PRESENTATION_DIFFERENCE (F2CD visuals) |
| Graphics resources | Room 0 map/descriptors → 60×24 tilemap + 15×6 attrs; collision grid from descriptor/aux; HUD 32×4 tiles + attrs; BG palette variant 0; used sprite palettes 0–1; CHR-RAM 8,192 B static Phase-7 reconstruction; expanded player metasprites; animation scripts; T13 key decoration layout. | Phase-7 inventory; ROM disassembly; tile/attr/CHR/palette/OAM equality | STATIC + OBSERVED |

## 3. Visual/semantic rendering reconstruction

- Background: world tilemap drawn directly with camera left edge; 32×24 visible tiles and 6×8 attributes match the original nametable at frame 899.
- HUD: static 32×4 rows plus semantic overlays: 4 score digits (`$D4+digit`) at row 3 cols 5–8 and 2 life icons (tile `$D3`) at cols 23–24 from `lives=$0582=2`.
- Player: expanded metasprite parts; direct frames for `anim_tile>=2`; original idle composite path for `anim_tile<2` (frame `(frame>>3)&1` plus frame `2+$B5` at Y+bump) reproduced in IR/rendering rules.
- Scripted object: 2×2 tiles `CF,D1,D0,D2` at `(world_x−left_edge, object_y−8)`; disappears after trigger except on trigger tick (draw-before-overlap).
- Key decoration: 2×2 tiles `E7,E9,E8,EA` at world X 100, screen Y 40 scrolled by camera; T13 record 9 derived layout.
- OAM checkpoints (9 frames) all matched exactly for player, active/inactive scripted object, and key decoration.

## 4. Explicit classifications

**Verified original behavior (OBSERVED / reproduced exactly):** all state variables mapped to original RAM across ticks 0..250 (11,295 field checks, 0 mismatches), SFX 9 event ticks (8), score events (4, values 2/4/6/8), flag toggle tick 53, trigger-frame object visibility, landing height 144, left-boundary clamp at world X 32, semantic OAM blocks at all checkpoints, CHR hash, visible background/HUD tiles+attributes, background palette and used sprite palettes.

**Reconstructed behavior (STATIC + validated):** the IR behaviors for movement/scroll/collision/animation/room scripts were derived from ROM disassembly and validated through the runtime replay. The CHR image is reconstructed statically from ROM tables/streams and validated against emulator CHR snapshots.

**Approximations / presentation differences:**
- APU waveform synthesis (SFX 9, music 11) is not reconstructed; only exact event IDs/ticks. Optional interactive audio is an explicitly approximate cue.
- Original per-frame raster/HUD palette changes affect unused sprite palette entries 2–3; used entries match.
- F2CD HUD sprite/nametable overlay mutations after `$F328` are omitted; HUD score digits themselves match.
- Original presentation screenshots use a different RGB mapper from the runtime's FCEUX RGB palette; semantic colour indices/tile/OAM comparisons are authoritative.
- OAM entries for hidden HUD sprite groups, F2CD overlays, and an unidentified animated decorative sprite (X=12,Y=109, tiles 4F–52) are omitted from rendering and from semantic OAM equality.

**Unresolved / out of scope:**
- `$AA!=0` mode, `$AE==2` submode, `$03C9`/`$03CB` branches (never entered in slice; runtime emits `unresolved_behavior` if encountered).
- Room exits/transitions/special rooms.
- Handler 3 object (world X `$0164`, Y `$2E`) is encoded in IR for completeness but unreachable by Room-0 jump height (would need screen Y 53..72; minimum jump Y is 140).
- Meaning of the animated decorative sprite at X=12,Y=109 is UNKNOWN.
- Player OAM clipping/carry edge cases and `$BA` scratch shift are not modeled; semantic flip and on-screen offsets are validated.
- Scroll map cursor `$52`, VRAM queue `$03E7/$03E8`, nametable ring layout are rendering bookkeeping handled by direct tilemap rendering.

## 5. Gate assessment

Every feature implemented in the first Game IR vertical slice has an identified implementation boundary, documented inputs/outputs, state and resource dependencies, evidence references and a confidence classification. Behaviors without evidence were not invented.
