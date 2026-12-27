# Phase 8 — First Independent Game Vertical Slice: Research Report

**Project:** RetroGame Factory / ROM Inspector — DIZZY ROM reconstruction
**Phase:** 8 — First Independent Game Vertical Slice
**ROM:** *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)*, SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`
**Outcome:** An end-to-end vertical slice was reconstructed, represented in a versioned Game IR, executed by an independent runtime without the ROM or an emulator, and differentially verified against a natural-input MesenCE reference capture with **zero mismatches on all mandatory checks**.

## 1. Research question

Can a meaningful gameplay slice be extracted from the original ROM, expressed in a language-independent intermediate representation, and re-executed by a new runtime that does not use the ROM or an NES emulator — with original behavior observed, documented and differentially validated?

Phase 8 answers **yes** for one complete Room 0 scenario: Dizzy's house — walking, jumping, tile collision, camera-follow scrolling, collection of a scripted wall object with state flag change, pickup animation, score increase and sound-effect requests.

## 2. Vertical slice selection (Part II)

Five candidates were evaluated (`vertical_slice_candidates.json`, `VERTICAL_SLICE_SELECTION.md`):

| Candidate | Summary | Decision |
|---|---|---|
| CAND-A | Room 0 basic walk/jump/collision | Foundation; subsumed by CAND-C |
| CAND-B | Room 0 → 0x0E scripted transition | Rejected: only state-injected evidence; natural reachability UNKNOWN |
| **CAND-C** | **Room 0 walk-and-jump scripted object pickup** | **Selected** |
| CAND-D | Room 0 bottom exit → special 0x7A | Rejected: no natural exit observed; stub semantics UNKNOWN |
| CAND-E | Multi-room/multi-object sequence | Rejected for first slice: many rooms lack runtime validation |

CAND-C was selected because it has a natural, reproducible input path (no memory injection), high-quality static + runtime evidence, bounded unknowns, and exercises scene loading, input, physics, collision, room scripts, entities, state flags, animation, score, sound events, HUD and rendering — the architecture needed for subsequent slices.

## 3. Original scenario findings (Part III)

The reconstruction report (`VERTICAL_SLICE_RECONSTRUCTION_REPORT.md`) and observation ledger (`vertical_slice_observations.json`) record each finding with epistemic classification. Key verified facts:

- **Initial natural Room 0 state** (equivalent to original `endFrame 899` after Start 620–623 and Start 820–823): room 0, player world X `$00A0`, screen X `$80`, screen Y `$B0`, camera left edge `$20`, anim state 0, grounded, object flags `0xFF`, score 0, lives 2.
- **Movement:** acceleration index `$CF` ramps to `$30`; speed table `$86F5` drives a 1/256 fractional accumulator; camera-follow `$8726`/`$C9C4` scrolls the ring/map/fine state; left boundary clamps at world X 32 with left edge 0.
- **Jump and collision:** A at frame 948 sets vertical accumulator `$F0`; displacement arithmetic `>>2`; table-side horizontal collision stops camera advance at world X 84 on frame 952; landing on the table at screen Y 144 on frame 971 (not floor Y 176).
- **Scripted object:** Room 0 T02 entry 0 → handler `$9365` table `$8BA0` entry 11 at world X `$0050`, Y `$86`; overlap box computed from `$F84C` parameters (`140 < screen_y ≤ 160`, `76 < world_x ≤ 100`); trigger at frame 952 clears flag bit 0 (`0xFF→0xFE`), sets `$03D3=1`. The object is drawn before overlap, so it remains in OAM on the trigger frame and vanishes afterwards.
- **Pickup resolution:** Jump animation state 4 completes at frame 987; grounded pickup interception switches to state `$1C`; score increases by 2 four times (frames 991–994 → score 8); SFX 9 requested every 8 frames (frames 994–1050, 8 requests); state returns to idle by frame 1060 and stays stable through frame 1149.
- **Resources:** CHR-RAM statically reconstructed from ROM tables/streams (identical to emulator CHR at frames 899/1149); room 0 background tilemap 60×24 + attributes; collision grid 60×24; HUD 32×4 + score/life overlays; BG palette; sprites/metasprites/animations; T13 key decoration; SFX 9 descriptor; song 11 event.

## 4. Game IR design (Part IV)

Game IR v0.8.0 is specified in `docs/game-ir/` (`GAME_IR_DESIGN.md`, `game-ir.schema.json`, `SEMANTICS.md`, `RESOURCE_FORMATS.md`, examples). It is JSON, data-oriented, versioned, deterministic, strict (JSON Schema Draft 2020-12 + semantic cross-reference validation), and contains no host-language code. It separates:

- **Knowledge** (Semantic Model) from **reconstructed executable game** (Game IR);
- **Game semantics** (typed state variables + behavior instruction set/procedures) from **presentation** (declarative rendering layers/sprite sources + optional adapters);
- **Exact events** (sound/score/flag) from **waveform synthesis** (explicitly out of scope).

The behavior program uses structured control flow and a small semantic instruction set (set/arithmetic/bitwise/shifts, `if`/`while`/`break`, procedures, comparisons with explicit width/signedness) plus parameterized domain operations for scroll streaming, tile collision, animation script access, score addition, meter updates and SFX requests. Every operation's semantics is normative in `SEMANTICS.md`.

## 5. Resource extraction (Part V)

`tools/game_ir/extract_assets.py` deterministically extracts 20 resource files (plus manifest) from the ROM only; no runtime capture bytes are used. Sources, banks, CPU addresses, PRG/file offsets, encodings, decoding methods, hashes and confidence are recorded per resource in `resource_manifest.json`:

- CHR-RAM 8,192 B (frozen Phase 7 static room-0 scenario),
- tilemaps/tiles/attributes/collision for Room 0 and HUD,
- background/sprite/presentation palettes,
- expanded 64-frame × 2-flip player metasprite table,
- 32 animation states from `$D151`/`$D191`,
- move-speed table `$86F5`,
- static key decoration from T13 record 9,
- SFX 9 and music song 11 descriptors,
- raw map/descriptor/aux/header ROM slices for provenance.

Re-running extraction into an isolated directory reproduces every file byte-for-byte (`tests/game_ir/test_extraction.py`).

## 6. Independent runtime (Part VI)

`src/game_ir/` + `runtime/run_vertical_slice.py` implement a minimal deterministic Game IR runtime (Python stdlib + `jsonschema`; optional `pygame` presentation adapter). It:

- validates Game IR and all resource references/hashes;
- executes the IR tick loop with explicit 8/16-bit arithmetic and deterministic event ordering;
- provides semantic OAM building and a pure software renderer (no image library required);
- supports deterministic headless replay and trace/state hashing;
- supports optional interactive pygame display/input and a clearly-labelled approximate SFX cue;
- has no import or path dependency on `rom_inspector`, the ROM, or any emulator (verified by tests).

## 7. Differential verification (Part VIII)

A natural-input MesenCE 2.2.1 reference capture (`verification/reference/`) replays the same boot + slice button schedule. The independent runtime replays the identical slice input from the statically derived initial state. Results (`verification/comparison_results.json`, `DIFFERENTIAL_VERIFICATION_REPORT.md`):

- **State:** 45 mapped fields × 251 ticks = **11,295 checks, 0 mismatches**.
- **Events:** sound events `(95,9)…(151,9)` exact (8); score events ticks 92–95 with values 2/4/6/8; flag toggle at tick 53; no unresolved-behavior events.
- **OAM:** player, active/inactive scripted object, and key decoration blocks match original OAM exactly at all 13 checkpoints (player includes the idle composite path; object remains visible on trigger tick).
- **Graphics resources:** CHR exact at frames 899/1149; background visible tiles (768) and attributes (48) match; HUD tiles (128) and attributes (8) match including score digits and 2 life icons; background palette and used sprite palettes 0–1 match.
- **Classified differences:** unused sprite palette entries 2–3 altered by original runtime effects, omitted non-semantic OAM overlay/decor entries, RGB presentation palette difference, approximate/unimplemented APU waveform, F2CD HUD side effects. All are `PRESENTATION_DIFFERENCE` or `ACCEPTED_LIMITATION`; none are reconstruction/runtime/timing errors.

## 8. Tests and preservation (Part IX)

- Existing test suite: **276 passed** (unchanged baseline).
- New Game IR tests: **24 passed** (extraction, schema/reference validation, deterministic build, runtime behavior, collision, animation, OAM/render, determinism, headless CLI smoke, differential verification, tamper detection, preservation, runtime dependency isolation).
- Total: **300 passed, 0 failed**.
- Preservation: all **1,146** pre-existing baseline files unchanged, including **182** Phase 5–7 artifacts; frozen Phase 6 engine unchanged; ROM hash unchanged. All new files are additive (manifest `new_files.sha256.json`).

## 9. Known limitations and unresolved behavior

Documented in IR `unresolved`, reconstruction report, acceptance report and runtime docs:

- `$AA!=0` gameplay mode, `$AE==2` submode, `$03C9`/`$03CB` branches — out of scope, never entered, guarded by `unresolved_behavior` events.
- Room exits, transitions, special rooms.
- APU waveform synthesis (music/SFX); sound events are exact, audio output is optional approximation.
- F2CD HUD sprite/nametable side effects after `$F328`; unused sprite palette runtime changes; per-frame raster palette writes.
- Unidentified animated decorative OAM sprite (X=12,Y=109, tiles 4F–52); hidden HUD sprite groups.
- Handler 3 room-0 object encoded but naturally unreachable by jump height.
- Sprite clipping/carry edge cases and `$BA` renderer scratch shift are represented semantically; validated on-screen frames match.

## 10. Recommended next steps

1. **Extend within Room 0:** include walking right to the door, T13/interactive objects beyond handler 2, room exit/transition validation in another naturally reachable room.
2. **Generalize Game IR:** add room-transition actions/scene switching, entity tables, sound waveform descriptors or APU-stream interface, and a generic scene script expansion (the current room-script behavior is expanded by the builder from scene data).
3. **Validate more rooms:** extend the Phase 7 static operation discovery to runtime differential verification for naturally reachable rooms, reusing the same state mapping/checkpoint methodology.
4. **Reconstruct the APU driver/audio:** promote exact sound events to waveform/stream playback once the sound driver is in scope.
5. **Add natural multi-object sequences** only after natural reachability and interaction rules are established for those objects/rooms.
