# GAME IR v0.13.0 DESIGN (Stage B — Design Only)

**Phase:** 14 — Game IR v0.13 integration & differential validation
**Stage:** B (design only; no schema, loader, runtime, test, ROM or historical artifact was modified)
**Date:** 2026-12-26
**Working directory:** `C:\Leonov\rom-inspector` (no `.git`; Git not used)
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes, mapper 71)
**Accepted baseline:** Game IR v0.12.0 — `output/semantic-model-v2/phase-12/vertical_slice/game_ir.json` (`2739015244b3c0df6a62e03babb9e5ae0afb49390a9ca8e3a62a43cc5d42f7f7`, unchanged)
**Design target:** Game IR v0.13.0 (schema `$id` `https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json`)
**Governing report:** `output/semantic-model-v2/phase-14/PHASE14_HOLISTIC_REPORT.md` §21 (Stage B requirements)

> **Stage B constraint disclosure.** This document is design only. Nothing in `src/`, `docs/`, `tests/`, `tools/`, `input/` or any existing artifact under `output/` was modified. The schema, loader, engine and draft IR described below are the *pre-existing, unapproved* draft state that preceded Phase 14; every draft construct is reviewed here and classified KEEP / REFINE / SUPERSEDE before any Stage C implementation is allowed. No claim in this document is marked runtime-verified unless a natural-input capture actually exercises it (§0.3).
>
> **Revision 2 — Stage B design corrections (2026-12-26).** Following architectural review, three corrections were applied without changing the design's structure or accepted decisions: (1) **frame-counter ownership** — `nmi_tick` is the sole owner of the ordinary gameplay frame counter; the redundant top-level increment was removed and the invariant "During one ordinary gameplay tick, the authoritative gameplay frame counter advances exactly once" is added in §3.1.1; (2) **`$DD49` cursor reset** — ROM `$DD49: LDX #$48; STX $15` loads the immediate constant `0x48` (72), not the RAM frame counter; the draft IR's literal 72 is correct and is retained (E8 reclassified REFINE → KEEP); (3) **item-use dispatch table** — the `$8C3D` jump table has **32** entries (`$8C3D-$8C7C`), not 40; indices 32–39 read following code bytes and are unused; all 40 indices 0–39 are exhaustively classified in §6.7 (30 DECODED, 2 STUB/no-op, 8 UNUSED, 0 ALIAS, 0 UNRESOLVED). Section cross-references and dependent timing rules were re-checked; the independent classification evidence is recorded in `design/STAGE_B_CORRECTION_REPORT.md`. Stage C has not been started.

---

## 0. Scope, evidence classes and traceability conventions

### 0.1 Scope of v0.13.0

v0.13.0 is an additive evolution of the accepted v0.12.0 Game IR (Phase 12 rooms `room_0`, `room_0e`, `room_13`, `room_15`). It adds:

1. four target mine rooms — `room_11` (room_id 17), `room_2d` (45), `room_2e` (46), `room_2f` (47);
2. the exact frame execution order (including NMI, `$FC11` even/odd parity, T02, global RNG, room-script stream, post-script processing, OAM cursor and cursor-coupled RNG);
3. the shared room scratch `$0517-$052E` as 24 explicit state bytes and explicit shared-scratch handlers (`$B9FA`, `$B252`, `$B129`, `$B43F`);
4. collision semantics separated from PPU/nametable update semantics (`$9754` / `$976C`);
5. the `$B43F` dragon-egg lair handler (stage machine, RNG, cursor, hit effects);
6. the `$D63F` metasprite procedure with the 121-descriptor ROM inventory, cursor, wrap and clipping rules;
7. bonus meter / player mode `$AA` / lives `$94` / death-respawn-game-over semantics;
8. mine lifts (`$9DDC` entries 5–8) and the `$0738-$073B` persistence matrix;
9. item-use dispatch `$8BC0-$8C2C` / jump table `$8C3D` and inventory queue consumption `$8AA4`, including all decoded handlers/records from Phase 13;
10. all new T02 and room-script handler kinds required by the four rooms, and the variables, resources, procedures, events, state transitions, provenance and reset profiles needed to execute them.

v0.13.0 is **not** a general-game engine upgrade: non-target rooms, non-target T02 handlers (1/4/7/11/13), non-target room scripts, and presentation-only animation subroutines remain explicitly unresolved (§16). The item-use dispatch table at `$8C3D` has 32 entries (`$8C3D-$8C7C`); all 40 indices 0–39 are exhaustively classified in §6.7 (30 declared handlers statically decoded, 2 stub/no-op, 8 out-of-table indices unused, 0 alias, 0 unresolved). No host-language callbacks, no ROM/emulator access at runtime, fixed 60 Hz tick, deterministic state hashing.

### 0.2 Evidence traceability rule

Every design decision below carries an evidence class and at least one anchor from the following set. Where a decision combines evidence with a modelling choice, it is labelled **INFERENCE** and is not claimed as runtime-confirmed.

| Evidence class | Meaning | Primary files |
|---|---|---|
| `ROM` | Decoded from the original ROM bytes (disassembly, tables, vectors) during Phase 13 static-first or Stage A/B re-verification | ROM SHA above; `output/semantic-model-v2/phase-13-static/evidence/collision_evidence.json`, `oam_rng_budget.json`; `output/semantic-model-v2/phase-14/evidence/*.json` |
| `CAPTURE` | Confirmed by a preserved natural-input MesenCE capture (D1/D2/D3) | `output/semantic-model-v2/phase-13-static/runtime/d1_run1`, `d2_run1`, `d3_run1` (+ repeats), `runtime/verification_summary.json` (`6cd89342…`) |
| `STATIC_ONLY` | Statically decoded and internally consistent, but not exercised by any existing natural capture | e.g. `$B43F` active branches, `$D63F` on-screen draw, `$B9FA`/`$B252` conflict path, death/reset persistence |
| `INFERENCE` | A modelling choice not directly dictated by ROM bytes or capture (e.g. variable grouping, acceptance of a v0.12 abstraction) | Identified per item |
| `UNRESOLVED` | Not known; must not be silently encoded as fact | Listed in §16 |

### 0.3 Runtime verification status (never conflated with static evidence)

| Behaviour | Status | Existing capture coverage |
|---|---|---|
| `$0517-$052E` cleared at room entry by `$8782` | `STATIC_CONFIRMED + CAPTURE_CONFIRMED` | D1 frame 4126 all zero; D3 frames 7015–7299 all zero; D1/D3 room-entry frames |
| `$B252` room 0x11 entity state evolution, overlap +5 meter, saturation (`$F3` 20→25 @4363, `$AA=1` @4398) | `CAPTURE_CONFIRMED` | D1 frames 4126/4140/4328/4363/4398/4400 |
| `$BEFC` cursor-coupled RNG law `(256-$15)/4` | `CAPTURE_CONFIRMED` | D1 frame 4148 (36 calls = (256−112)/4); 4363 (9 = (256−220)/4) |
| `$FC11` popup counter increment once per frame | `CAPTURE_CONFIRMED` (value progression) | D1 frames 4328 (076F=2), 4362 (36), 4363 (37), 4398 (72); `$FC11` even/odd draw placement is `STATIC_ONLY` |
| Frame counter `$48` advances once per ordinary gameplay tick; frozen during blocking-load and exit-resume ticks | `STATIC (NMI $D4A1) + CAPTURE_CONFIRMED` | D1 4126→4363 and per-frame 4127–4140; D3 7016–7030; resumes D1 4141 and D3 7031 |
| Item-use dispatch handler 1 (key) and handler 31 (wrench) effects; handler 4 (rope) effective no-op consistent with capture | `CAPTURE_CONFIRMED` for handlers 1 and 31; handler 4 static guard + capture-consistent | D1/D2/D3 frames 1302/1499 (rec 9); D2 4844; D3 4844–4968 (rec 7), 6162–6187 (rec 2) |
| Wrench handler 31, flags 0→1, lift ride, SFX 12/14/18, room 0x2D→0x2E persistence | `CAPTURE_CONFIRMED` | D2 frame 4844 (pickup); D3 frame 6163 (flags), 7015 (room 0x2E), 7299 (`$03C7` reinit 63) |
| `$B43F` active branches (room 0x2E, `$9D >= 5`) | `STATIC_ONLY` (active branches **not** exercised) | D3 frames 7015–7299 all `$9D ∈ {1,2}` → entry skip only |
| `$D63F` on-screen metasprite/cursor effect | `STATIC_ONLY` (offscreen in D3; predicted 0) | D3 room 0x2E `$A5 ∈ {0,2}`, camera `$0160..$0219`, cart x `$FE4F..$FF08` → all clipped |
| `$B9FA` gate continuing in room 0x11 (cross-writer corruption) | `STATIC_ONLY` (never continues in D1–D3) | D1 275, D2 734, D3 1598 frames: continue=0 |
| Death/respawn/game-over preservation of `$0738-$073B` | `STATIC_ONLY; runtime UNVERIFIED` | No capture exercises death/reset |
| `$B252`/`$B129`/`$B9FA` exact branch-level RNG/draw details beyond Phase 13 summaries | `STATIC_ONLY` (Stage C decode + Stage D validation required) | `$B252` partly covered by D1; `$B129` and `$B9FA` active branch unruntime-verified |
| `$CFC6` post-script `$0590=$98` cooldown write | `STATIC_ONLY; not observed` | D1 frames 4328–4400 with `$076F` active show `$0590=0` |

### 0.4 Primary evidence inventory used by this design

| File | SHA-256 | Role |
|---|---|---|
| `output/semantic-model-v2/phase-14/evidence/b43f_branch_ledger.json` | `f8d4153a90f819ee7c80f4ff6db0a8b217863d7c14b818459c632ce32e014fc0` | A1 branch/stage/RNG/cursor/hit ledger |
| `output/semantic-model-v2/phase-14/evidence/metasprite_descriptor_inventory.json` | `267d1a1920d2ca875a33d288adb96593042d198f126379b8cd27fdb07cf9f704` | A2 121-descriptor inventory, cursor/clipping, call sites |
| `output/semantic-model-v2/phase-14/evidence/shared_scratch_analysis.json` | `1d58bcdc49107c1f3f48f8f841b2806f77a59a7211de5f402aaeda1abff91ace` | A3 scratch init/layouts/orders/conflict |
| `output/semantic-model-v2/phase-14/evidence/death_reset_analysis.json` | `6ef788e05a4075ba70bd72961d56a006d862fccae07c300b21878b54378e769f` | A4 P1–P5 persistence paths |
| `output/semantic-model-v2/phase-13-static/evidence/collision_evidence.json` | `104b5e4753a0786b66da08a6d75be661ffbffd1ca31b4d6e79a2982292534fa7` | Collision formula + `$9754` separation |
| `output/semantic-model-v2/phase-13-static/evidence/oam_rng_budget.json` | `66e7bedfc3b66349c595db95e620f0e2783f1ee9f99726fd4c105f54affdaa37` | Per-handler OAM/RNG ledger, frame order, reconciliation |
| `output/semantic-model-v2/phase-13-static/evidence/item_use_handlers.json` (also `handlers/item_use_handlers.json`) | `0d64bf377c86d6a84443bee294b0bcee6f1031624a278e2ff12bc44bd43ef44c` | Item-use dispatch + 11 handlers + records; extended in §6.7 by direct ROM decode of all 32 table entries (dispatched handler-index set 0–31) |
| `output/semantic-model-v2/phase-13-static/elevator/elevator_state_model.json` | `67e57e67b1f7849ef32acf4ad5f2cb95c38dccf4c41d82f62acbec3497e8a054` | Lift table entries/state machine/persistence |
| `output/semantic-model-v2/phase-13-static/runtime/verification_summary.json` | `6cd89342f050febfce6d409ed5f70ecc685dfce1354f641d36c66da5f25af7e2` | D1/D2/D3 capture summary |
| `output/semantic-model-v2/phase-13-static/rooms/extraction_manifest.json` (room dossiers `room_11/2d/2e/2f.json`) | `b3e6ac023e838d2f6ed803cb2287336438d73c0f8c04c1716d1ceebfa660cd75` | Per-room headers, T02 entries, streams, exits, T13 objects |
| `output/semantic-model-v2/phase-13/evidence/{t02_handlers,room_script_handlers,room_dossiers,t13_mine_records,wrench_handler_31,elevator_state_provenance,item_use_handlers,special_stubs}.json` | (Phase 13 draft-generation evidence, preserved; cross-consistent with the accepted static-first extracts above) | Handler semantic summaries, T13 records, lift references, stub 0x7D |
| `output/semantic-model-v2/phase-14/reports/{B43F_OAM_RNG_ANALYSIS,METASPRITE_ANALYSIS,STATIC_COMPLETION_REPORT}.md` | `6e53e57b…`, `f005c015…`, `124722c5…` | Stage A narrative reports |
| `output/semantic-model-v2/phase-13-static/runtime/d1_run1/states.ndjson`, `d2_run1/`, `d3_run1/` | preserved captures | Natural-input state anchors |
| `output/semantic-model-v2/phase-13/vertical_slice/game_ir.json` (pre-existing draft v0.13.0) | `ce87d341d74d77efd906b63ed345eaff5bc3b8651a57ce9c63d64b647b35e5f3` (652,208 B) | Draft constructs being reviewed; **not** an accepted artifact |
| `tools/game_ir/patch_schema_13.py` (pre-existing draft schema patcher) | `8107b5e5a3cedc4ef4fbf73d2058da1c251ca47aa2d6af5df7d6f56e55bf68cb` | Exact list of schema fields the draft added over v0.12 |
| Current shared files (draft state, unchanged) | schema `c371d8ee…f11e` (182,530 B, both copies identical); loader `a74475d8…c21b`; engine `61fe84f8…b8f1` | Pre-existing draft implementation under review |

### 0.5 ROM frame-order re-verification performed for this design (read-only)

To remove the discrepancy between Phase 13 (`$874F` before T02) and Stage A (`$865F` called “T02 init” before `$8650`; `$874F` after T02), the main loop was disassembled directly from the ROM (fixed bank 15) during Stage B. The bytes are unambiguous:

```
EF76: JSR $C9C4   (scroll streamer)
EF79: JSR $F515   (render preparation)
EF7C: JSR $8130   (player update/draw; includes $8624→$865F camera use)
EF7F: LDA $48 / AND #$01 / BNE EF88 → EF85: JSR $FC11   (even $48, pre-T02)
EF88: LDA $0590 / BEQ EF92 / DEC $0590 / BNE EF9F; EF92: bank13 JSR $B31F (hidden secrets)
EF9F: JSR $865F   (bank 0 selected: camera left edge $03BB/$03BC from $11/$4E/$4F)
EFA2: LDA #$01 / STA $C00B; EFA7: JSR $8650              (bank 1 T02 frame dispatch)
EFAA: LDA #$00 / STA $C00A
EFAF: JSR $874F   (global RNG / ambient decor)
EFB2: JSR $F482   (room-script stream, stream order)
EFB5: JMP ($00C3) → bank0 $8C7D: JMP $EFB8
EFB8: LDA $48 / AND #$01 / BEQ EFC1 → EFBE: JSR $FC11   (odd $48, post-script)
EFC1: LDA $94 / CMP #$FF / BNE EFCA → JMP $EEC0          (game over)
EFCA: JSR $8AA4   (inventory queue timers + item-use dispatch path)
EFCD: JSR $976C   (dynamic tile queue consumer)
EFD0: LDA $0D / AND #$20 / BEQ EFEA ... → JSR $F98D($14), JSR $F056 (select/pause-ish path)
EFEA: JSR $CFC6   (vblank wait / PPU off; conditional $0590=$98)
EFED: JMP $EF5D   (wait for next NMI)
```

The T02 **init** scan is `$868F` (bank 1, handler table `$9FA9`), called only from fixed `$F89B` during room load (single call site verified by byte scan), not from the per-frame loop. The Stage A report’s phrase “`$865F` T02 init” is a mislabel of the bank-0 `$865F` camera routine; this design uses the ROM-verified order above. **INFERENCE:** the RAM cell `$9A` read by `$F374` is a dialog/menu flag (set at `$E129`/`$EEC0`, cleared at `$E184`/`$804A`); it is 0 during captured D1–D3 gameplay (consistent with observed meter ticks) and is modelled optionally as a gate (§0.5.1) without changing captured behaviour.

#### 0.5.1 NMI and loop-sync facts relevant to the order

- NMI vector `$FFFA → $C007: JMP $D427`. After PPU/OAM/audio-prep work (`$F209` pause toggle logic), NMI checks `$8E` at `$D49D`:
  - `$8E == 0`: `INC $48` (`$D4A1`; the gameplay increment of the RAM frame counter `$0048`), periodic `$03D4`/`$03CD` update, `JSR $DD49` — `$DD49` is `A2 48 LDX #$48; 86 15 STX $15` (immediate constant **0x48 = 72**, **not** the RAM frame counter `$48`), then fills OAM at `$0200+$48..$02FF` with `$FF`; `JSR $F374` (meter tick), `$FF97`, audio `$FC90`, soft-reset combo check (`$0D == $F0 → JMP $EE20`).
  - `$8E != 0`: skips `INC $48`, `$DD49`, `$F374`; still runs `$FF97`/audio/soft-reset check.
- `$8E` is the pause/runtime-script flag: Start edge toggles it in `$F209` (`AND #$10`, edge compare `$8D`), `$8F != 0` forces `$8E=0`; non-target script banks also write it (`STA $8E` sites in banks 8/10/12 and fixed `$E182`, `$EF50`). In D1–D3 gameplay `$8E = 0` at handler execution points (consistent with capture alignment and v0.12 model).
- `$48` increments only when `$8E == 0`. Capture alignment: D1 frame 4126 `$48=41`, frame 4363 `$48=8`; the frames are 237 apart and `(8−41) mod 256 = 223`, so **14** frames had no `$48` increment (`237 − 223 = 14`), matching one 14-tick blocking room load. Direct frame-by-frame captures confirm `$48` is frozen during blocking-load frames (D1 4127–4140, room 0x0F→0x11; D3 7016–7030, room 0x2D→0x2E) and on the exit-resume tick (D3 frame 7030 keeps `$48=85`, resumes `$48=86` at 7031), while ordinary gameplay ticks advance it exactly once. Therefore the IR `frame` variable (`$0048`, init 1) changes only in `nmi_tick` (sole owner), gated to `scene.loading == 0`, `loader.exit_resume == 0` and `system.script_mode_8e == 0`; **`frame & 1 == $48 & 1`** holds at every handler execution point and `$FC11` parity is `frame & 1`. See §3.1.1 for the complete invariant and exceptional-path rules. The exact ROM mechanism that suppresses the NMI increment during the blocking load (NMI-disable/$2000 vs missed vblank) was not decoded; the gate is `INFERENCE` from capture alignment and the accepted v0.12 frame trajectory.

---

## 1. Design principles and architectural approach

1. **Additive evolution, strict versioning.** The v0.13.0 schema accepts v0.8.x–v0.13.x documents. v0.13-only constructs are rejected under older version labels. v0.8–v0.12 documents load and execute with byte-identical semantics to today (§13).
2. **Data-oriented, no host callbacks.** Complex decoded handlers remain declarative `kind` records with explicit variable/resource bindings executed by generic runtime instructions (the Phase 9–12 pattern). No Python/Lua callbacks, no ROM/emulator access, no hidden state outside `state.variables` (plus explicitly ephemeral variables and abstract PPU update counters).
3. **Separate gameplay state from presentation/PPU state.** Collision is immutable ROM-derived gameplay data; `$9754`/`$976C` nametable updates are a separate, presentation-only queue modelled by its own instruction and never written into collision state (§5).
4. **OAM cursor is first-class semantics.** `$15` is a mapped state variable because it couples to gameplay via the `$F9D6`/`$B9FA` cursor-dependent RNG law. Every handler that draws must declare/consume its cursor delta; handlers that draw directly to OAM without touching `$15` (bank-14 `$BEFC`/`$BEE1`) must not change `$15`.
5. **Shared scratch is one array of 24 RAM cells.** No per-handler private copies: `$0517-$052E` are 24 state variables, cleared at every room entry, and handlers read/write those cells in stream order, reproducing cross-writer aliasing exactly (§4).
6. **Static vs runtime claims are tracked in data.** Every new construct carries `evidence` references; persistence/reset profiles and key behaviours carry an explicit runtime-verification status so Stage D can promote `STATIC_ONLY` to `CAPTURE_CONFIRMED` without rewriting the design.
7. **Draft evolution, not silent acceptance.** The working-tree schema/loader/engine contain a pre-existing draft v0.13.0. Stage C evolves those files with the reviewed decisions in §2. Draft `tools/game_ir/patch_schema_13.py` must not be re-run unchanged (preflight §7).

### 1.1 Where new semantics live (decision)

| Concern | Mechanism (chosen) | Rationale |
|---|---|---|
| Complex per-handler mechanics (T02 kinds, room-script kinds, `$B43F`, `$B252`, `$B129`, `$B9FA`, `$D63F` callers, item handlers) | Declarative `kind` + typed sub-config on the existing instruction (`t02_handlers_tick`, `room_scripts_tick`, `item_use_attempt`) | Consistent with Phase 9–12; schema/loader can validate every binding; no host code in IR |
| Reusable low-level primitives (`$D63F` metasprite draw, `$FC11`/`$B8ED` celebration tick, `$9754`/`$976C` PPU tile queue, `$865F` camera sync, `$8782` room-entry scratch clear, `$8130`/`$8162` death/respawn tick) | New generic instructions | Reusable across scenes/handlers; clean evidence anchors; keep sub-configs small |
| Per-room data (T02 entries, streams, exits, T13 objects, tables, collision maps, metasprite descriptors) | Scene records + resources | Existing pattern; provenance on every record |
| Persistence/reset semantics (cold/soft reset, death/respawn, game-over/new-game, room change) | New optional top-level `reset_profiles` resource plus runtime test API `apply_reset_profile(name)` | Declarative, evidence-linked, `runtime_verified:false` until captured; no tick side effects |
| Version gate | `extensions.phase14` required for 0.13.x (recommended; see §17-D2) | Marks the approved Phase 14 shape separately from the unapproved draft `extensions.phase13` |

---

## 2. Review of every pre-existing draft v0.13 construct

Discovery method: `tools/game_ir/patch_schema_13.py` (schema diff), byte-comparison of the draft IR (`phase-13/vertical_slice/game_ir.json`) against the accepted v0.12 IR, `grep` of `v0.13` markers in loader/engine, and inspection of every draft-only branch in `engine.py`/`loader/__init__.py`. The schema copies are byte-identical (`c371d8ee…f11e`). The draft IR validates under the draft loader (0 schema / 0 reference errors per preflight), but has no tests of its own and predates Phase 13 static-first and Stage A evidence.

Decision vocabulary: **KEEP** = draft construct is already correct and evidence-consistent (may receive provenance/tests); **REFINE** = keep the construct but change/extend schema fields, validation or runtime semantics; **SUPERSEDE** = replace the construct or its target-room use with a new explicit construct.

### 2.1 Schema constructs added by the draft (`patch_schema_13.py`)

| # | Construct | Draft definition | Decision | Rationale / evidence |
|---:|---|---|---|---|
| S1 | Schema `$id` → `.../0.13.0/...` | bump from 0.12.0 | **KEEP** | Required for v0.13.0; two copies must stay byte-identical (QG-09). `title` remains “v0.8.0” (historical label; optional doc clean-up in Stage C, not semantic) |
| S2 | `t02_handler` = `oscillating_bonus_object` (handler 5, `$95D5`, table `$8C8D`, stride 5, state 2 B `[y,dir]`) | fields: `state_y_var`, `state_dir_var`, `meter_value_var`, `meter_display_var`, `umbrella_skip_vars`, `umbrella_record_index` | **REFINE** | Kind/stride/state shape match Phase 13 evidence (`phase-13/evidence/t02_handlers.json`, `oam_rng_budget.json` h5). Draft engine skips overlap/draw whenever `dir==0` and `(frame&7)!=0` and on RNG result `>= threshold`, and does not advance the OAM cursor for its `$D7BF` draw (evidence: 4 bytes when visible). Semantics must be re-derived from ROM in Stage C; `D3` room 0x2E has h5 entries but `world_x_hi=2` (not visible), so runtime-unverified (`STATIC_ONLY`) |
| S3 | `t02_handler` = `wandering_hazard_object` (handler 9, `$9ADA`, table `$8E01`, stride 7, state 5 B `[x_lo,x_hi,y,rnd,counter]`, vectors `$9C2B`) | fields incl. `vectors_table`, `fall_counter_var`, `control_invert_var`, `friendly_rooms`, `hit_sfx_id/resource` | **REFINE** | Struct matches evidence (`STATIC_ONLY`). Draft engine advances no OAM cursor (evidence: `$D7DD` 16 B or `$D85A` 8 B depending on dir/rnd); RNG call timing (bounds clamp + `(frame&0x3F)==0`) and movement mask need ROM re-derivation; `$03CB` toggle/`$03CC=$0F`/SFX 14 match summary |
| S4 | `t02_handler` = `horizontal_moving_platform` (handler 10, `$9C51`, table `$8F94`, stride 8, state 4 B `[x_lo,x_hi,dir,timer]`) | fields: x/dir/timer vars + meter vars | **REFINE** | Struct matches. Draft engine misses cursor delta (16 or 8 B) and uses `hi==0` for overlap where the draw/visibility rule is `((hi+1)&0xFF)<3` (FF/0/1) with `$D7DD` if dir negative else `$D85A`; verify clamp/direction details in Stage C (`STATIC_ONLY`) |
| S5 | `t02_handler` = `visited_bonus_pickup` (handler 12, `$9F13`, table `$9074`, stride 3, no state) | fields: `flag_word_var`, `flag_mask`, meter/score, `pickup_sfx_id/resource`, `meter_add`, `score_add` | **REFINE** | Core semantics match evidence: visited-bit gate, `$F84C(wx+8, 12, sy+0x10, 10)`, visited-bit toggle, `$F328(-50)` clamped at 0, score +10, SFX 16. Draft engine omits the `$D7DD` cursor delta (16 B when visible). `meter_add` default `0xCE` is a signed -50 byte; document explicitly in schema/loader |
| S6 | `item_use_rule` variant `hitbox_room_action` | `trigger_x`, `center_y`, `half_x`, `half_y`, `set_vars`, timers/f2/score/sfx | **REFINE** | Needed for handlers 31/6/25. Extend with explicit `clear_display_slot` (`$8C30`) effect, `deferred_tile_updates` (`$9754` for axe handler 6: tiles 0x89@X=0x1A/Y=3, 0x88@X=0x1B/Y=3), and handler-index-driven dispatch (`$8C3D`, **32** entries `$8C3D-$8C7C` — corrected from the Phase 13 “40-entry” over-read). The draft leaves 28 indices unmodelled; §6.7 gives the exhaustive classification of indices 0–39: 30 handlers statically DECODED (including 1–3, 5–31 except 4), 2 STUB/no-op (0, 4), 8 UNUSED out-of-table indices (32–39), 0 ALIAS, 0 UNRESOLVED. Add handler descriptor constructs for every decoded handler; draft engine’s `hitbox_room_action` omits `$8C30` and `$9754` |
| S7 | `room_script_entry.kind` = `region_decor_b1` | `$87A5`/`$87C7` set `$00B1` | **KEEP** | Config matches evidence exactly: `$87A5` 0x30E–0x3AD→0x98 else 0xC8; `$87C7` ≥0x490→0x04, 0x430–0x48F→0x4E, else 0xC8. `$B1` is gameplay-relevant because it gates `$B9FA` |
| S8 | `kind` = `bridge_animation` (`$95DA`) | increments `$0728` up to `$10` | **REFINE** | State logic matches evidence (no-op when 0; cap `$10`). Missing cursor/draw model: `$D7BF` tile `$8D` chain at x=`$0350+`, cursor delta 4 B per drawn sprite when `$0728!=0` and visible (`oam_rng_budget.json`) |
| S9 | `kind` = `mine_cart_trigger` (`$99A2`) | trigger at `world_x_hi==0 && world_x<135`: `D0C8($1D)`, `$BF=$68`, `$C0=$31`, world_x=`$BF`, y=`$C0`; ride decrements `$BF`; `<4` → `y=1` else `x=$BF, y=$C0` | **REFINE** | Core trigger/ride matches evidence. Missing: `$D63F` descriptor `0x36` draw at world `(0x0068, 0x32)` when `$A5!=0x1D` **before** the trigger test (A2; cursor 16 sprites×4 = 64 B nominal with per-sprite x-clipping), clearing `$AC/$AD` on ride, and the connection to exit record `$C859` threshold 200 → room 0x7D stub (kept as unmodeled exit) |
| S10 | `kind` = `dynamite_blast_sequence` (`$9D1B`) | trigger: `world_x_hi==6 && $A5==0x10 && $0732==1 && F84C(1595,72,20,32)` → SFX8, `$0732=2`; increment; reset at 22 | **REFINE** | Trigger matches; missing draws (`$0732==1`: `$D7DD` tile `$8D` at `$05DC`−camera, y `$2F`, attr 1; `$0732 ∈ 2..$15`: `$D63F` descriptor `0x6A` at world `(0x05EA,0x30)`, offsets −16/−16, 9 sprites/36 B nominal) + cursor; missing `$9754` updates at `$0732==$16` (tile `$48`, X=`$2D`, Y=1; tile `$53`, X=`$2E`, Y=1); increment timing relative to trigger frame must be re-derived from ROM (`STATIC_ONLY`) |
| S11 | `kind` = `ambient_bank14_effect_befc` (`$F9D6→bank14 $BEFC`) | `$B4` 4th-frame update; cursor-law RNG fill loop | **KEEP** | Evidence-consistent: cursor `$15` unchanged (direct OAM writes); RNG calls = 0 if `$15==0` else `(256−$15)/4`; `$B4` update `0→$7F` when `$0B&3==0`, then +1 on `(frame&3)==0`; no negative clamp for BEFC; no room/x gate. Capture-confirmed RNG law via D1 4148/4363 |
| S12 | `kind` = `ambient_bank14_effect_bed4` (`$F9E6→$BED4`) | gate `3 <= world_x_hi < 7` | **KEEP** | Draft-derived from shim table; not used by target rooms; retained for completeness, `STATIC_ONLY` |
| S13 | `kind` = `presentation_only` (used for `$BAFC` in room 0x2D) | no-op | **SUPERSEDE** | `$BAFC` is not cursor-free: reads `$0738`, when nonzero and `world_x_hi∈[2,5)` draws 6×`$D7BF` (tiles `$92`/`$91`, attr `$80/$81`), cursor 4 B per drawn sprite; this affects `$BEFC` RNG in the same stream later (order 13). Replace with `control_machine_draw`. Keep a narrow `presentation_only` token only for handlers proven 0-cursor/0-RNG (§2.1 S14, S16) |
| S14 | `kind` = `oam_priority_pass_alt` (`$F4DB→bank8 $B8D3`) | no-op | **KEEP** | Ledger: cursor delta 0, RNG 0, gameplay state none (`STATIC_ONLY`) |
| S15 | `kind` = `bank8_presentation` (used for `$FC2B→bank8 $B9FA` in rooms 0x11 and 0x2D) | no-op | **SUPERSEDE** | `$B9FA` is a gameplay-relevant shared-scratch particle handler: 8×3 B slots in `$0517-$052E`, gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1`, 2 RNG calls on spawn when `$03C5==0 && $AA==0`, reads `$0C`/`$0A`, draws 1×`$D7BF` per active slot (cursor +4), optional `F328(1)` at high `$03C5`, and can alias `$B252`’s layout in room 0x11. Replace with `bank8_scratch_particles` (§4, §6.2) |
| S16 | `kind` = `decor_animation` (`$A30D` room 0x11, `$A2F9` room 0x2F) | no-op | **KEEP** | Evidence: writes `$B2`/`$0100` staging only; 0 cursor, 0 RNG, 0 gameplay RAM (`STATIC_ONLY`) |
| S17 | `kind` = `unmodeled_script_handler` | no-op placeholder | **SUPERSEDE for target rooms; KEEP as schema token only** | Draft uses it for `$B252` (room 0x11 order 5), `$B43F` (room 0x2E order 15), `$B129` (room 0x2F order 0) — all three are verified Phase 13 mechanics and must become explicit handler kinds. Loader rule for v0.13 target rooms: this token is rejected unless an `unresolved` entry with matching handler address exists (none is acceptable for the four target rooms) |
| S18 | `room_scripts_tick.region_decor_b1` sub-config (`target_var`, `profiles[rules{min_x,max_x,value},default]`) | profiles keyed by handler CPU `$87A5`/`$87C7` | **KEEP** | Values match evidence (§2.1 S7). Loader validates `profiles` keys and rule ordering (first match wins, non-decreasing min_x) |
| S19 | `room_scripts_tick.bridge_animation` (`state_var`) | increment state var | **REFINE** | Keep; add draw/cursor configuration (tile `$8D`, x base `$0350`, cursor var) so `$D7BF` consumption is declared rather than hidden |
| S20 | `room_scripts_tick.mine_cart_trigger` (`trigger_world_x_lt`, `counter_var`, `cart_y_var`, `anim_arg_var`, `anim_proc`, `start_counter`, `start_screen_y`, `release_counter`) | trigger/ride config | **REFINE** | Keep fields; add `metasprite_descriptor_index=0x36`, `metasprite_world_x=0x0068`, `metasprite_y=0x32`, `cursor_var`, `grounded_var`, `air_frames_var`, `player_anim_state_var` (to skip draw while `$A5==0x1D` and to clear `$AC/$AD`) |
| S21 | `room_scripts_tick.dynamite_blast_sequence` (`state_var`, `room_world_x_hi`, overlap geometry, `trigger_sfx*`, `blast_counter`) | trigger/state machine | **REFINE** | Keep; add `cursor_var`, `metasprite_descriptor_index=0x6A`, `metasprite_world_x=0x05EA`, `metasprite_y=0x30`, `d7dd_tile=0x8D`, `d7dd_x=0x05DC`, `d7dd_y=0x2F`, `d7dd_attr=1`, and `deferred_tile_updates` list for `$9754` at state `$16` |
| S22 | `ambient_bee1` gate fields (`gate_room_id`, `gate_world_x_hi_lt`, `gate_world_x_hi_range`, `skip_negative_clamp`; `rng_b_var` now required) | gates for `$BEE1`/`$BEFC`/`$BED4` | **KEEP** | Matches evidence: room 0x0F `$BEE1` gated when `world_x_hi<8`; `$BEFC` skips the `$B4` negative clamp; `$B4=$7F` seed uses `$0B&3`; `$B5=4` when `$B4∈[$81,$C7]` |
| S23 | `instr_t02_handlers_tick` optional `score_var`, `score_digits`, `last_sfx_var` | used by handler 12 (+10 score, SFX16) and handler 9 (SFX14) | **KEEP** | Required for evidence-backed T02 effects; loader should require them for v0.13 scenes that use these kinds |
| S24 | `instr_room_scripts_tick` top-level kind enum additions (`ambient_bank14_effect_befc`, `bed4`, `presentation_only`, `oam_priority_pass_alt`, `bank8_presentation`, `decor_animation`, `unmodeled_script_handler`, plus the refined kinds) | enum | **REFINE** | Remove `bank8_presentation` and target-room use of `presentation_only`/`unmodeled_script_handler`; add `control_machine_draw`, `bank8_scratch_particles`, `bonus_entity_group_room11`, `bonus_entity_group_room2f`, `dragon_egg_lair_effect` |

### 2.2 Loader constructs added by the draft

| # | Loader construct | Decision | Rationale |
|---:|---|---|---|
| L1 | `SUPPORTED_IR_VERSION_PREFIXES` includes `"0.13."` | **KEEP** | Required; message order corrected in Stage C |
| L2 | `load_scenario` accepts `rom-inspector-phase13-scenario/1` | **REFINE** | Accept `rom-inspector-phase14-scenario/1` for new scenarios; keep `phase13` accepted generically (scenario schema is a string enum, not semantics) |
| L3 | v0.13 feature gate requires `extensions.phase13` + `phase12` + `phase11` + `audio.driver`; rejects `extensions.phase13` under older versions | **REFINE** | For the approved v0.13.0 generation require `extensions.phase14` (and still `phase12`, `phase11`, `audio.driver`); keep `phase13` optional/ignored for lineage. `extensions.phase13` alone must not satisfy the v0.13 gate. Decision recorded §17-D2 |
| L4 | Semantic reference extraction for draft fields: `room_scripts_tick.{region_decor_b1,bridge_animation,mine_cart_trigger,dynamite_blast_sequence}`, `ambient_bee1` gates, `item_use_attempt.dispatch_*`, `t02_handlers_tick.score_*`/`last_sfx_var`, `item_use_rule` `hitbox_room_action` validation, new kind enum list, `t02_init_handlers` target vars | **KEEP + EXTEND** | Keep existing checks; extend for every new/refined field in §7 (scratch var list completeness, `metasprite_descriptors` refs, new handler sub-configs, reset profiles, `t02_init_handlers` bounds, `meter_add` signedness, 32-entry handler table bounds and full index 0–31 descriptor coverage) |
| L5 | (none) — draft does not validate `hitbox_room_action.desired handler index` against the T13 record table | **ADD in Stage C** | Needed for handler-index-driven dispatch (§6.7, §7.3 item 6); new validation errors must never reject v0.8–v0.12 docs |

### 2.3 Engine constructs added by the draft

| # | Engine construct | Decision | Rationale |
|---:|---|---|---|
| E1 | `_op_item_use_attempt` `dispatch_unmatched` path: active record nonzero → SFX12, timers=1, F2=1; match rules by room/record; emit `item.used` (rule or `no_room_effect_or_unmodeled`) | **REFINE** | Direction is right (dispatch precedes handler), but ROM dispatch is **handler-index-driven**: `$8BC0` reads active record `$0599`, plays SFX12, writes display slot at `$059B+5*$0595`, sets `$95-$98=1`/`$F2=1`, fetches record byte 6 and jumps `$8C3D[handler]`; the handler then applies its room guard/hitbox/effect. Draft room/record matching cannot express handler 3 (record-driven lift-table entry), handler 24 (no hitbox), handler 0 no-op, or failure behaviour. Add record→handler table resource (32-entry table, §6.7 exhaustive classification) + handler descriptors for all 32 in-table indices; legacy path retained only when new fields absent (v0.12 docs) |
| E2 | T02 kinds `oscillating_bonus_object`, `wandering_hazard_object`, `horizontal_moving_platform`, `visited_bonus_pickup` in `_op_t02_handlers_tick` | **REFINE** | See S2–S5; add missing cursor accounting, correct visibility/draw conditions per ROM, bind optional `last_sfx_var`/`score_*`, keep strict error on unknown kind |
| E3 | Room-script kinds `region_decor_b1`, `bridge_animation`, `mine_cart_trigger`, `dynamite_blast_sequence`, `ambient_bank14_effect_befc`, no-op `presentation_only`/`oam_priority_pass_alt`/`bank8_presentation`/`decor_animation`/`unmodeled_script_handler` | **REFINE/SUPERSEDE** | See S7–S17. Split into exact handler implementations; new kinds for `$BAFC`, `$B9FA`, `$B252`, `$B129`, `$B43F` |
| E4 | `_room_script_ambient_bee1` gates and RNG loop (`while x!=0: rng; x+=4`), `$B4`/`$B5` update | **KEEP** | Matches Phase 13 ledger and D1 capture; ensure loop count `(256-cursor)/4` for cursor multiple of 4 and 0 for cursor 0 |
| E5 | `_room_script_vertical_lift` with `flag_vars` list (indices 5–8 bound to `elevator.*`) and `world_x_hi>=6` selection for room 0x2F | **KEEP** (with provenance/tests) | Matches `elevator_state_model.json`: entry selection `$9DF3`, init `$03C7=y_top`, movement 1 px, board/arrive SFX 14/18, `$A3=lift_y+2` while `$A5==$12`, cursor draw accounting; `$84C2-$84CC` reset represented via `exit_transition_check.room_change_reset` |
| E6 | `_op_t02_init_handlers` pointer semantics (ptr starts 0; advance +4 for `moving_meter_platform_init` and `bouncing_meter_object_init`; no advance for `noop_no_advance`); both init kinds write `x_max`/dir | **KEEP** | Verified against ROM `$969A-$9723` and `$9924-$9980` (both read state at `($D5)`, write result to `($D5)+0..2`, add 4 to `$D5`). Extend `state_byte_vars` list to `$04E5-$04F6` cells in v0.13 documents (§6.1) |
| E7 | `_op_hidden_secrets_tick` increments `popup` (`$076F`) when nonzero | **REFINE** | Wrong placement: `$076F` is incremented only in `$FC11→bank3 $B8ED` (`INC $076F` at `$B8ED`), and that call's position depends on `$48` parity. Remove popup increment/wrap from `hidden_secrets_tick`; put increment, wrap at `$96`, and celebration draw in new `fc11_tick`. Keep hidden-secret scan, flag toggle, +10 score, SFX20, popup=1 on pickup (`$FBEE-$FC03` also sets `$058B`, `$EF/$F0/$F1`) |
| E8 | `nmi_tick` procedure sets `oam.cursor = 72` constant | **KEEP** | ROM `$DD49` is `A2 48 LDX #$48; 86 15 STX $15` — immediate constant `0x48` = 72, then OAM fill from offset `$48` to `$02FF`; it is **not** the RAM frame counter `$48`. The draft's literal 72 matches ROM and captured frames (e.g., D1 frame 4139 `$15=72`, D3 frame 7029 `$15=72`). An earlier revision of this design misread `#$48` as the frame-counter variable and wrongly changed this to `frame`; revision 2 restores the literal 72 for v0.13 as well. Frame-counter ownership is handled separately in `nmi_tick` (§3.1.1) |
| E9 | `player_update` returns/emits `unresolved_behavior` when `player.mode != 0` | **REFINE (document-level + new op)** | Replace with modelled death-axis semantics (`$8130/$8162/$80F8/$D0C8`) and explicit respawn event; honour D1 frames 4398/4400 (`$AA=1`, x frozen) |
| E10 | `profile`/determinism/audio driver/exit checks (v0.11–v0.12 engine code) | **KEEP** | Unchanged; new v0.13 fields must be additive and gated by presence so v0.8–v0.12 runtime outputs stay identical |

### 2.4 Draft IR content constructs (rooms, variables, rules)

| # | Draft IR content | Decision | Rationale |
|---:|---|---|---|
| I1 | Four scenes `room_11` (17), `room_2d` (45), `room_2e` (46), `room_2f` (47) with tilemap/collision refs, `load` records, exits, T13 objects, T02 lists, streams | **KEEP structure; REFINE data** | Structure matches Phase 13 room dossiers. Corrections: explicit handlers for unmodeled `$B252`/`$B129`/`$B43F`; `$B9FA` kind; `$BAFC` kind; cursor/draw/`$9754` fields for `$99A2`/`$9D1B`/`$95DA`; canonical T02 state variables; `extensions.phase14`; new tables/vars (§6–§8) |
| I2 | `item_use_rules` in room_11 (`record19_axe_bridge`), room_2d (`record02_wrench_control_machine`), room_2f (`record61_dynamite`) as `hitbox_room_action` | **REFINE** | Keep ids/semantics; add `clear_display_slot`, `deferred_tile_updates`, handler index/`handler_cpu`, room guard; add handler descriptors for all 32 table indices per §6.7 (30 decoded handlers + 2 stub/no-op; 8 out-of-table indices unused) and the 64-byte record→handler table; no `undecoded_handler` remains |
| I3 | `room_2e` top exit `200 → room 0x7D` modeled=false; `room_11` bottom threshold 1000→0x2D + unmodeled 0x12; `room_2f` bottom self-exit | **KEEP** | Matches dossiers; `0x7D` is a special stub room (`special_stubs.json`), `0x12` unmodeled; record as explicit unresolved limitations |
| I4 | Draft variables: `elevator.*` ($0738-$073B), `mine.bridge_state` ($0728), `mine.dynamite_state` ($0732), `mine.cart_counter` ($BF), `mine.cart_screen_y` ($C0), `script.lift.*` ($03C7-$03C9), `script.decor_state_b1` ($B1), `player.control_invert` ($03CB), `t02.state_04f4..04f6`, `t13.record_02/05/12/19/49/57/58_active`, `script.flag_word5/9`, secret flags 8–31 | **KEEP + REFINE** | Names/RAM mappings correct for existing cells. Replace per-room T02 variable names with canonical `t02.state_04E5..04F6` cells for v0.13 (§8.1); add missing variables: 24 scratch cells, `script.flag_03c5`, `player.life_count` ($94), `system.script_mode_8e`, `system.dialog_mode_9a`, `secret.cooldown` ($0590), `secret.popup_tile` ($058B), `secret.popup_x/y/step` ($EF/$F0/$F1), `secret.popup_value` ($0770), `progress.retry_counter_03d9` ($03D9), `queue.display_slot_offset` ($0721), plus ephemeral PPU queue vars and `tmp.*` bindings |
| I5 | Draft `t02_init_handlers` for rooms 0x11/0x2D/0x2E/0x2F using `noop_no_advance` / `moving_meter_platform_init` (entries 4,5) / `bouncing_meter_object_init` (entry 25) | **KEEP with corrected targets** | Matches `t02_init_scan_writes` in dossiers: room 0x11 h6 p4→writes at `$04E5` advance 4; h6 p5→`$04E9` advance 4; room 0x2E h8 p25→`$04E5` advance 4; no non-stub init in 0x2D/0x2F. Bind to canonical state cells (§6.1) |
| I6 | Draft extensions.phase13 (`scenes_added`, handler kind lists, `elevator_state_model` rename map, `item_use_rules_added`, `chr_timeline_ref`, `preserved_versions`) | **REFINE** | Replace with `extensions.phase14` describing the approved shape (§7.1); keep `phase13` accepted as optional lineage only. `extensions.phase13.elevator_state_model.semantic_rename` is preserved as the recorded rename of `script.special_flag_05..08` → `elevator.*` |
| I7 | Draft IR `unresolved` list (38 items) | **REFINE** | Extend with §16 list and mark `runtime_verified` status per item; draft does not list `$B43F`/`$D63F`/scratch/death unresolved items explicitly in the required classification |

### 2.5 Review tally

- Schema (S1–S24, 24 constructs): **9 KEEP** (S1, S7, S11, S12, S14, S16, S18, S22, S23), **12 REFINE** (S2–S6, S8–S10, S19–S21, S24), **3 SUPERSEDE** (S13, S15; S17 superseded for target-room uses while retained as a schema token for non-target/unknown handlers).
- Loader (L1–L5): **2 KEEP** (L1, L4 as KEEP+EXTEND), **2 REFINE** (L2, L3), **1 ADD** (L5).
- Engine (E1–E10): **5 KEEP** (E4, E5, E6, E8, E10), **4 REFINE** (E1, E2, E7, E9), **1 REFINE/SUPERSEDE** (E3).
- Draft IR (I1–I7): **3 KEEP or KEEP-with-corrections** (I3, I5; I1 structure kept with data refinements), **4 REFINE** (I2, I4, I6, I7).

No draft construct is accepted without an explicit decision. No draft schema field is removed in a way that could invalidate v0.8–v0.12 documents (only enum tokens are added; `bank8_presentation`/`presentation_only` semantics are superseded by new kinds while the old tokens remain schema-valid for non-target data).

---

## 3. Complete frame execution order (v0.13.0 tick contract)

### 3.1 ROM frame order (normative)

One IR tick = one NMI-to-NMI gameplay frame. The normative order below is verified from `$EF76-$EFED`, NMI `$D427-$D4E9`, `$DD49`, `$F209`, `$FC11`, `$865F`, `$8650`, `$874F`, `$F482`, `$8C7D→$EFB8`, `$8AA4`, `$976C`, `$CFC6` (disassembly re-verified in Stage B, §0.5).

| Step | ROM | Action | IR v0.13 representation |
|---:|---|---|---|
| 0 | `$D427–$D4E9` (NMI, at frame boundary) | PPU/OAM DMA service; `$F209` pause handling (`$8F→$8E=0`; else Start edge toggles `$8E`). If `$8E==0`: `INC $48` (RAM `$0048` frame counter); periodic `$03D4/$03CD`; `JSR $DD49` (`LDX #$48; STX $15` → cursor = constant **0x48 = 72**; fill OAM `$48..$FF` with `$FF`); `JSR $F374` meter tick; `$FF97`; audio `$FC90`; soft-reset combo check `$0D==$F0→$EE20`. If `$8E!=0`: skip `INC $48`, `$DD49`, `$F374`. | `nmi_tick` procedure (called at tick start, including loading ticks unless the top-level skip condition applies): **first**, if `system.script_mode_8e == 0` AND `scene.loading == 0` AND `loader.exit_resume == 0`: `frame += 1` (sole gameplay increment point, §3.1.1); then, if `system.script_mode_8e == 0`: `oam.cursor = 72` (literal `0x48`), `player.sprite_count = 0`, and call `meter_tick` gated by `system.dialog_mode_9a == 0`; `audio_deferred_song_tick`; `audio_driver_tick`. `$03D4/$03CD`, `$FF97`, pause toggle `$F209`, soft-reset combo are declared unmodeled/unresolved (§16) |
| 1 | `$EF50–$EF73` | clear `$8E/$0D/$19`; wait NMI flag; if `$8E!=0` → non-target script path `$8A63` (out of scope) | tick gate: if `system.script_mode_8e != 0` emit `unmodeled.script_mode` and skip gameplay path |
| 2 | `$EF76` | `JSR $C9C4` scroll streamer | `call scroll_follow` (existing) |
| 3 | `$EF79` | `JSR $F515` render prep (presentation) | omitted (presentation; existing v0.12 behavior) |
| 4 | `$EF7C` | `JSR $8130` player update/draw: mode/death axis `$AA`, input, movement/collision, lift coupling, `$D0C8` transitions, animation, scroll sync `$8624`, landing stun, `oam_player_sprites`, exit-list check | `call player_update` (v0.13 procedure: mode/death tick first, then existing accepted steps + `oam_player_sprites` + `exit_transition_check`) |
| 5 | `$EF7F–$EF85` | **if `frame & 1 == 0`** (even `$48`): `JSR $FC11` | `call fc11_tick` (pre-T02 position) |
| 6 | `$EF88–$EF9C` | `LDA $0590`: if zero → run; else decrement, run only on reaching zero → bank13 `JSR $B31F` hidden-secret scan/draw | `call hidden_secrets` (v0.13 config binds `cooldown_var=secret.cooldown`, `popup_var=secret.popup`, `anim_tick_var=secret.anim_tick`; scan, cursor +4 per visible secret, overlap, +10 score, SFX20, popup start `$FBEE` values; **no popup increment/wrap here**) |
| 7 | `$EF9F` | `JSR $865F` (bank 0) camera left-edge compute from `$4E/$4F/$11` → `$03BB/$03BC` | `camera_sync` instruction (new) — always runs, including exit-resume ticks; formula in §3.2 |
| 8 | `$EFA2–$EFA7` | bank 1 `JSR $8650` T02 frame dispatch in table order; `$D5/$D6=$04E5/$04` state pointer | `call t02_dispatch` (`t02_handlers_tick`) |
| 9 | `$EFAF` | `JSR $874F` global RNG/ambient decor tick (`($48&$3F)==0`; `$B5==8` / `$B5<6`; `$03C9==0`; RNG → `$B5=2/1/0`) | `call ambient_decor_tick` (existing) |
| 10 | `$EFB2` | `JSR $F482` room-script stream in stream order | `call room_scripts` (`room_scripts_tick`) |
| 11 | `$EFB5` | `JMP ($00C3)` → bank0 `$8C7D` → `$EFB8` | (bank-return plumbing; no IR step) |
| 12 | `$EFB8–$EFBE` | **if `frame & 1 != 0`** (odd `$48`): `JSR $FC11` | `call fc11_tick` (post-script position) |
| 13 | `$EFC1–$EFC7` | if `$94 == $FF` → `JMP $EEC0` (game over → title/new game) | `death_respawn_tick` / `game_over_check`: if `player.life_count == 0xFF` emit `game.over`, set `game_over` flag and route to reset profile P4 semantics; no per-room gameplay steps after game over |
| 14 | `$EFCA` | `JSR $8AA4` inventory queue timers + action/item-use entry | `call inventory_and_use`: `inventory_queue_tick` then the `$8AA4` branch (§6.7) |
| 15 | `$EFCD` | `JSR $976C` dynamic tile queue consumer | `ppu_tile_queue_tick` (new; presentation-only, no collision write) |
| 16 | `$EFD0–$EFE7` | if (`input_raw & 0x20`) && `$F2==0` && `$BF==0` && `$AA==0` → SFX `$14`, `JSR $F056` (save player state, `$9A=1`) | Declared unmodeled (`unresolved`: select-menu/cutscene path, out of target-room scope; `select` action not part of v0.13 fixture input). Emit nothing by default; must not be silently treated as implemented |
| 17 | `$EFEA` | `JSR $CFC6` vblank wait / PPU-off sync; static conditional `$0590=$98` when vblank flag set and `$076F!=0` | `vblank_wait_tick` (new, presentation/sync only): does **not** write gameplay state in v0.13 fixture; `$0590` conditional rule is declared `STATIC_ONLY` and **not bound** unless Stage D provides evidence (D1 shows `$0590=0` while popup active) |
| 18 | `$EFED` | `JMP $EF5D` wait for next NMI | tick end |

**Loading path:** when `scene.loading != 0` at tick start, the tick still begins with the conditional `nmi_tick` call (NMI-equivalent meter/audio work keeps running per the accepted v0.12 model, subject to `$9A`/`$8E` and the top-level skip condition), but `nmi_tick` does **not** advance `frame` because its increment is gated by `scene.loading == 0`. After `nmi_tick`, only `scene_load_step` runs; input sampling, the top-level tick (which contains no frame increment), camera sync, T02, global RNG, scripts and post-script do not run. Capture anchors: D1 frames 4127–4140 and D3 frames 7016–7030 keep `$48` constant across the blocking load; the next ordinary tick resumes (`$48` 41→42 at D1 4141; 85→86 at D3 7031). This matches the accepted v0.12 frame trajectory.

**Exit-resume tick:** when `loader.exit_resume != 0` at tick start, the conditional `nmi_tick` call still occurs unless `loader.nmi_skip != 0`; the `nmi_tick` frame increment is gated off because `loader.exit_resume != 0` (D3 frame 7030 keeps `$48=85`). The tick then clears `loader.exit_resume` and `loader.nmi_skip`, skips input sampling and `player_update` (and there is no top-level frame increment to skip), and runs steps 5–18 (including `$FC11` parity step, hidden secrets, camera sync at `$EF9F`, T02, global RNG, scripts, post-script). This preserves Phase 11/12 behavior and fixes the camera sync gap on resume ticks.

**T02 init tick:** `$868F` runs inside the blocking room load (`scene_load_step` step 1 / `$F89B`), not per frame. The `t02_init_handlers` instruction is bound per scene to the target's `load.t02_init_handlers` records and writes the init-pass cells (§6.1, §8.1).

#### 3.1.1 Frame counter ownership, parity and dependent timing (normative invariant)

> **Invariant.** *During one ordinary gameplay tick, the authoritative gameplay frame counter (`frame`, RAM `$0048`) advances exactly once.*

1. **Sole owner and exact increment point.** `frame` is written (incremented by 1) **only** by the `nmi_tick` procedure. No instruction or procedure in the top-level `tick`, `scene_load_step`, `player_update`, `t02_dispatch`, `room_scripts`, `inventory_and_use`, `fc11_tick` or any handler sub-config writes `frame` (read-only masking is allowed). Inside `nmi_tick` the increment is the first gated action:

   ```
   if system.script_mode_8e == 0 and scene.loading == 0 and loader.exit_resume == 0:
       frame += 1
   ```

   The gates correspond to: `$8E != 0` skip in ROM NMI (`$D49D/$D4A1`); blocking-load ticks where `$48` is capture-observed frozen (D1 4127–4140, D3 7016–7030); exit-resume ticks where `$48` is capture-observed frozen (D3 7030). On ordinary gameplay ticks all three conditions are zero, so the counter advances exactly once, before the cursor reset, `player.sprite_count` clear, meter/audio ticks, and any gameplay handler in that tick. Ticks where the top-level condition suppresses `nmi_tick` entirely (`loader.exit_resume & loader.nmi_skip`, or the loading audio-pause step `scene.loading & loader.audio_pause_left & scene.load_ticks_left == loader.audio_pause_left`) also do not advance `frame`. The removed top-level increment is not reintroduced anywhere else.
2. **Parity calculation and consumption.** Tick-local parity is `frame & 1` (equal to `$48 & 1` at every handler execution point; §0.5.1). Because `frame` changes only at step 0, every consumer in the tick observes the same value:
   - **Step 5 (even `frame`: `frame & 1 == 0`)**: pre-T02 `$FC11` call.
   - **Step 8 T02 handlers**: h5 `frame & 7 == 0` idle-RNG gate; h8/h9 `frame & 0xFF == 0` and h9 `frame & 0x3F == 0` re-seed/movement gates.
   - **Step 9 (`$874F` ambient decor)**: runs only when `(frame & 0x3F) == 0` (`$874F: LDA $48; AND #$3F; BNE`).
   - **Step 10 room scripts/handlers**: `$B43F` reads `($48 & $0520)` (stage-advance gate), `($48 & 2)` (falling-egg helper/attr selection) and `($48 & 3) == 0` (flash timer decrement); `$BEFC` performs its 4th-frame `$B4` update on `(frame & 3) == 0`; `$95DA`/`$B9FA`/`$B252`/`$B129` read `frame` masks as declared in their sub-configs (§6.2, §6.3).
   - **Step 12 (odd `frame`: `frame & 1 != 0`)**: post-script `$FC11` call; `$B8ED` computes the celebration attribute as `((frame >> 2) & 3) | $10`.
   - Steps 13–17 (game-over check, inventory queue/item-use, PPU tile consumer, select check, vblank wait) use no frame-parity branch; item handler/animation presentation is outside gameplay parity.
3. **`$FC11` odd-frame behaviour.** `$FC11` is invoked at most once per gameplay tick, and only when `$8E == 0`; its position depends on parity: on **even** frames at step 5 (before hidden secrets, camera sync, T02, global RNG and room scripts) and on **odd** frames at step 12 (after room scripts, before game-over check, inventory queue/item-use, PPU tile consumer and vblank wait). It returns immediately if `$076F == 0`. `$B8ED` increments `$076F` once per frame regardless of parity (wrap `$96` → reset 0, no draw that frame). On even frames its cursor consumption/OAM writes are visible to all later same-frame handlers, including the cursor-coupled RNG law in `$F9D6→$BEFC`/`$F9DE→$BEE1` and T02/`$B43F` draw-suppression checks; on odd frames its cursor consumption is visible only to post-script steps 13–18 and the end-of-frame OAM state, **not** to that frame's T02 or room-script handlers. `$FC11` performs no RNG calls. Capture anchors: `$076F` progression D1 4328=2, 4362=36, 4363=37, 4398=72; D1 4362 has `$48=7` (odd → post-script draw) and D1 4363 has `$48=8` (even → pre-T02 draw), matching the measured cursor/RNG residual in D1 frames 3998–4000/4362–4364/4398–4400 (exact draw law `STATIC_PENDING`, U7).
4. **Interaction with ambient timing, RNG, OAM processing, T02 and room scripts.** (a) *Ambient timing*: `$874F` runs at step 9 after T02 and before scripts on `(frame & 0x3F)==0`; its possible RNG step advances `$0A-$0C` observed by that frame's room scripts and next frame's T02. (b) *RNG*: `rng_step` mutates `rng.a/b/c` (`$0A-$0C`) in execution order: T02 (step 8) → `$874F` (step 9) → room scripts (step 10, including `$B43F` max 2 calls and `$BEFC` cursor-law calls) → post-script item/queue handlers (step 14); `$FC11` calls no RNG but shifts the cursor on even/odd frames as above. (c) *OAM*: NMI resets `oam.cursor` to literal `0x48` (72) and clears `player.sprite_count` when `$8E == 0`; draw helpers advance the shared `$15` in step order; `$FC11` and handler draws read/write it; `$BEFC`/`$BEE1` write OAM directly without changing `$15` but consume RNG proportional to `(256 − $15)/4`. (d) *T02*: step 8 runs after camera sync and before `$874F`/scripts; handlers see the incremented `frame` and the cursor after step 5's even-frame `$FC11`; their draws/RNG affect step 10 handlers. (e) *Room scripts*: step 10 runs after T02/`$874F` and before step 12's odd-frame `$FC11`; stream order per §4.4 is preserved; scripts read `frame` (for example `$B43F` `$48` masks), cursor and RNG; post-script steps 13–18 then see the cursor including any odd-frame `$FC11` draw.
5. **Exceptional paths.** (a) *Loading ticks* (`scene.loading != 0`): `frame` does not advance (`nmi_tick` gate) and only `scene_load_step` runs after `nmi_tick` (D1 4127–4140, D3 7016–7030). (b) *Room transitions*: room change commits inside `player_update`/`exit_transition_check` at the end of an ordinary tick that already advanced `frame` once at step 0; the following blocking-load ticks do not advance it; ordinary ticks resume on the next non-loading/non-resume tick (D3 room 0x2D→0x2E: `$48=85` at 7015, frozen 7016–7030, resumes 86 at 7031). (c) *Exit-resume tick* (`loader.exit_resume != 0` at tick start): `frame` does not advance (`nmi_tick` gate); top-level clears exit_resume/nmi_skip, skips input/`player_update`, and runs steps 5–18 (D3 frame 7030, `$48=85`). (d) *NMI-skip tick* (`loader.exit_resume & loader.nmi_skip`): top-level does not call `nmi_tick`; `frame` does not advance; no cursor reset/meter/audio NMI work on that tick. (e) *Pause/script mode* (`$8E != 0`): ROM NMI skips `INC $48`; the `nmi_tick` gate blocks the increment; `$FC11` returns immediately; normal gameplay handlers do not run; `frame` stays constant until `$8E` clears. (f) *Reset paths*: cold reset/soft reset (P1/P2) clear RAM page 0 including `$48` (the IR document's `frame` restarts from its `init` value 1); death/respawn (P3), game-over/new-game (P4) and room change (P5) preserve `$48` per the persistence matrix (§6.6); `reset_profiles` list `frame` as cleared only for P1/P2.
6. **No hidden second owner.** The top-level `tick` procedure contains **zero** writes to `frame`; the former `frame += 1` after `nmi_tick` is removed. Stage C validation tests assert: ordinary tick increments `frame` by exactly 1; loading tick by 0; exit-resume tick by 0; `$8E != 0` tick by 0; and the v0.13 IR contains exactly one `frame`-write instruction, inside `nmi_tick`.

### 3.2 Camera sync (`$865F`) formula

```
left_x_16 = (((($4E - 8) & 0xFF) << 3) + ($4F & 3)) << 3) + ($11 & 7)
```

equivalently `left = ( (map_col - 8) * 64 ) + ((ring_col & 3) * 8) + (fine & 7)` over 16 bits (`map_col=$4E`, `ring_col=$4F`, `fine=$11`); `$03BB = low`, `$03BC = high`. Values wrap modulo the game's 13-bit/16-bit arithmetic as in the disassembly (`ROL $03BC` chain). The v0.13 `camera_sync` instruction exposes `ring_col_var`, `map_col_var`, `fine_var`, `left_x_var`, `left_x_hi_var` and uses this exact formula (evidence: bank 0 `$865F-$8694`; already-matched formula in v0.12 `sync_screen` steps). It does **not** clear `$03C6`/spawn-adjust or perform the `$8624` out-of-bounds player revert (those remain in `sync_screen` inside `player_update`).

### 3.3 `$FC11` celebration tick (new instruction `fc11_tick`)

**Static facts (ROM):** `$FC11: LDA $8E; BNE RTS; LDA $076F; BEQ RTS; bank 3; JSR $B8ED; restore bank; JMP $D519`. `$B8ED`: `INC $076F`; if `$076F == $96` → set `$076F=0`, RTS (no draw this frame); else compute `$32 = ((frame >> 2) & 3) | $10`; update `$EF` toward `$80` by ±1 (bounded `$EF==$80` skip); `$F0 = $F0 - $F1` (unless `$F1` sign and `$F0==$80` or `$F1>=0` and `$F0==$30`); `$EE = min($076F >> 2, 7)`; draw via `$B9D8` (direct OAM writes at `$0200+Y`, `Y=$15`, advancing `$15` by 4 per emitted sprite until `$15` wraps to 0), using `$058B` tile, `$0770` (three decimal digit planes via `/100`, `/10`, `%10`), `$EE` stride, `$EF/$F0` positions, table `$BA32` bit masks; `$F1` from pickup (`$FF` if player `$A3 < $50` else `1`).

**IR semantics:** `fc11_tick` fields: `script_mode_var` (`$8E`), `popup_var` (`$076F`), `frame_var`, `cursor_var`, `popup_tile_var` (`$058B`), `popup_x_var` (`$EF`), `popup_y_var` (`$F0`), `popup_step_var` (`$F1`), `popup_value_var` (`$0770`), `pattern_table`, `digit_mask_table_ref` (bank 3 `$BA32` bytes decoded as a table resource), `wrap_value` (`0x96`), `shift` (2), `max_stride` (7), `digit_thresholds` (`[100,10,1]`), `row_count` (3), `col_count` (5), `attr_base` (`0x10`), `cursor_limit_rule: "wrap_to_zero_stops"`. It:
1. returns immediately if `script_mode_var != 0` or `popup_var == 0`;
2. increments `popup_var` mod `wrap_value` (`0x96` resets to 0 and returns without drawing);
3. updates `popup_x`/`popup_y` per the `$B907-$B92D` rules;
4. draws the celebration sprites into OAM through the cursor (advance +4 per emitted sprite, stop on wrap to 0), emits `oam.fc11_draw` with `{sprite_count, cursor_before, cursor_after, popup}`;
5. performs **no RNG calls**.

**Status:** popup increment once/frame is `CAPTURE_CONFIRMED` (D1 `$076F`: 4328=2, 4362=36, 4363=37, 4398=72). Its invocation point uses the sole step-0 `frame` increment: `frame & 1 == 0` at step 5 (even/pre-T02) or `frame & 1 != 0` at step 12 (odd/post-script), never both; see the frame-counter invariant §3.1.1. The exact sprite-count/cursor delta of `$B8ED` is `STATIC_PENDING` in Stage C (full `$B8ED-$BA31` decode required; acceptance anchors: D1 frames 3998–4000, 4362–4364, 4398–4400 cursor/RNG reconciliation). The design does not claim the draw law is already runtime-confirmed.

### 3.4 OAM cursor and RNG coupling contract

- `oam.cursor` (`$15`) is reset to the **constant `0x48` (72)** in NMI when `$8E==0` (`$DD49: A2 48 LDX #$48; 86 15 STX $15`, then OAM fill from offset `$48` to `$02FF`); it is **not** reset to the frame counter. Not reset when `$8E!=0`.
- Every draw helper advances `$15` by the exact helper law; handlers must use the shared cursor variable in stream execution order (no local shadow counters):

| Helper | Sprites / cursor | Rules |
|---|---|---|
| `$D7BF` | 1 / +4 | Entry-zero (`$15==0`) suppresses further sprites; wrap to 0 stops (caller loops) |
| `$D7DD` | 4 / +16 normal; 2 / +8 right-edge | Suppressed if `$15==0` or `$15>=$EF`; screen-x high must be `$00` (normal) or `$FF` with low ≥ `$F8` (partial); else 0 |
| `$D85A` | 4 / +16 normal; 2 / +8 right-edge | Same guard/clip as `$D7DD`; tile column order swapped |
| `$D8D8` / `$D931` | 2 / +8; 1 / +4 partial | Suppressed if `$15==0` or `$15>=$F7` |
| `$D63F` | +4 per emitted sprite (descriptor cols×rows) | Entry-zero → no sprites; wrap `$FC→$00` stops chain; per-sprite x high byte must be `0` else sprite omitted **without cursor advance**; no y clip (§6.4) |
| `$B9D8` (celebration) | +4 per emitted sprite | Direct OAM write at `$15`; stops when `$15` wraps to 0 (§3.3) |
| `$BEFC`/`$BEE1`/`$BED4` (bank 14) | **0** (direct `$0200+4k` writes) | RNG fill loop uses cursor: 0 calls if `$15==0`, else `(256−$15)/4` calls of `$FC9E` |
| `$B9FA` particles | +4 per drawn particle (`$D7BF`) | Slot layout/shared scratch §4/§6.2 |
| `$BAFC` control machine | +4 per drawn sprite (6 max) | `$D7BF`; gated `$0738!=0 && world_x_hi∈[2,5)` |
| `$B43F` | per `$D7DD`/`$D85A` call (`16/8/0`) | Stage/branch dependent (§6.3) |
| `$9DDC` lift | +4 per `$D7BF` call | Car 1..6 + ladder chain + direct OAM y write at `$15-2` |
| `$D522-$D742` player draw | +4 × metasprite sprites | Existing `oam_player_sprites` |

- Cursor-coupled RNG law (accepted Phase 13, D1-confirmed): `$F9D6→$BEFC` and `$F9DE→$BEE1`: `calls = 0 if cursor==0 else (256 − cursor_at_handler)/4`. The handler reads the cursor at its stream position, including any `$FC11` pre-T02 draws on even frames and excluding odd-frame `$FC11` draws (which happen later).
- Both v0.12 and v0.13 documents keep the literal `oam.cursor = 72` reset in `nmi_tick`, matching ROM `$DD49` immediate `#$48` and captured loading-frame values (`$15=72` at D1 frame 4139 and D3 frame 7029). Revision 2 corrects the earlier misreading of `#$48` as the RAM frame counter; frame-counter ownership is solely in `nmi_tick` (§3.1.1, §2.3 E8).

---

## 4. Shared scratch memory model (`$0517-$052E`)

### 4.1 Initialization and lifecycle

| Point | ROM behaviour | Evidence | IR v0.13 representation |
|---|---|---|---|
| Room entry (every room load, room change and respawn) | `$84CF → JSR $8782`: `LDX #$18; loop STA $0516,X` clears `$0517-$052E` (24 bytes) to 0; sets `$B1=$FA`; `$AE=0`; then `$84D2-$84D4` sets `$076F=0` | `shared_scratch_analysis.json` (`room_entry_clear`, `provenance`); D1 frame 4126 all zero; D3 7015–7299 all zero | New `room_entry_init` instruction in `scene_load_step` (and respawn reload) with `scratch_vars` (24 ids, all set 0), `decor_state_var=script.decor_state_b1`←`0xFA`, `submode_var=player.submode`←0, `popup_var=secret.popup`←0 |
| Cold reset | `$EE87-$EEA0` clears pages 0 and 2..7 (skips page 1), zeroes `$0517-$052E` (page 5), saves/restores `$07FE/$07FF` | `shared_scratch_analysis.json`; `death_reset_analysis.json` P1 | Reset profile `cold_reset` (§6.6) |
| Soft-reset combo | NMI `$D4D8 $0D==$F0 → JMP $EE20` → cold path | `death_reset_analysis.json` P2 | Reset profile `soft_reset` |
| Room change | `$8444 → $84C2-$84CC` resets `$03C7/$03C8/$03C9` and `$00FB/$00FC`, then `$84CF → $8782` clears scratch | `death_reset_analysis.json`; `elevator_state_model.json` | `exit_transition_check.room_change_reset` (existing) + `room_entry_init`; **not** the lift flags |
| Respawn | `$8162 ... JMP $84CF` → clears scratch, **skips** `$84C2-$84CC` (lift state preserved) | `shared_scratch_analysis.json` `respawn_path`; `death_reset_analysis.json` P3 | `respawn` profile/procedure uses `room_entry_init` with `skip_room_change_reset: true` |
| Game over/new game | no page-7 clear on `$EEC0`; `$8001` init list does not include `$0517-$052E`; the next room load clears scratch | `death_reset_analysis.json` P4 | Reset profile `game_over_new_game` preserves flags; scratch cleared by following room load |

**No cross-room history dependence** (correction to Phase 13 recorded in Stage A). Within a room, evolution is deterministic from zero + stream order + RNG + cursor. `$0529-$052E` is untouched by all four target-room scratch handlers.

### 4.2 24 explicit state variables

Names `scratch.0517` … `scratch.052E` (u8, init 0, `ram_address` `$0517`..`$052E`, non-ephemeral; `scope: "room"` metadata optional). All handlers bind to the same variables; no private copies. Overlay views (documentation only, not separate variables):

| Handler | Bank / stream positions | Layout over the 24 bytes | RNG / state use |
|---|---|---|---|
| `$FC2B→$B9FA` | bank 8; room 0x11 order 2, room 0x2D order 13 | 8 × 3 B `[x @ +0, y @ +1 (0=off), speed @ +2]` | Gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1`; else early return (may clear `$03C5`). When active and `$03C5==0 && $AA==0` spawns with 2 RNG calls (`$BA81` select slot `rand&7`, optional `$BA9C` init); reads `$0C` for speed; reads `$0A` for attr; draws 1×`$D7BF` per active slot (cursor +4); gameplay `F328(1)` at high `$03C5` |
| `$B252` | bank 0; room 0x11 order 5 | 6 × 4 B `[x_lo @ +0, x_hi @ +1, y @ +2, anim/vel @ +3]` | `y==$C8` → 1 RNG retry per entity per frame until bit7=0 (negative result skips respawn); reads `$0A` for attr; overlap `F81A`, `F328(5)`; zero-start first step matches D1 frame 4140; captured slot 1 = x 490, y 88 at frame 4363 |
| `$B129` | bank 0; room 0x2F order 0 | 6 × 4 B `[x_lo @ +0, x_hi @ +1, y @ +2, velocity @ +3]` | `y==0` → RNG spawn: 1 initial call (`$B140`, bit7 set skips) + rejection-sampling `$B155` (world_x ranges: hi 1 lo<0x38, hi 1 lo≥0xF2, hi 2 lo≥0x8A, hi 3 lo≥0xCC); reads `$0C` (hi source) and `$0A` (attr); overlap `F328(8)`; despawn y∈[0xBE,0xDC) resets `y=0` |
| `$B43F` | bank 0; room 0x2E order 15 | `$0517-$051C` nest descriptor copy, `$051D/$051E` 16-bit nest screen x, `$051F` stage, `$0520` frame mask, `$0521` egg x offset, `$0522` egg y, `$0523` egg state, `$0524` flash timer, `$0525` hit-stun, `$0526` completion latch, `$0527` effective completion, `$0528` nest screen y (uses `$0517-$0528`; `$0529-$052E` untouched) | Full ledger §6.3; max 2 RNG calls/frame |

Explicit companion variables: `script.decor_state_b1` (`$B1`, init `0xFA`, set per `$87A5`/`$87C7`), `script.flag_03c5` (`$03C5`, init 0; read by `$B9FA` spawn/RNG gate and `$F328` saturation), and `$AE` (`player.submode`, reset by `$8782`).

### 4.3 Room 0x11 `$B9FA`/`$B252` conflict (must be modelled, not isolated)

- Both writers touch the same 24 bytes with incompatible strides (3 vs 4); `$B9FA` (order 2) executes before `$B252` (order 5) **every frame** on the same array.
- Observable natural behaviour: in D1 (275 frames), D2 (734), D3 (1598 / 1291) the `$B9FA` gate evaluates to early-return (`continue=0`) and captured scratch matches the `$B252` 4-byte layout; `$03C5`-reset condition true in 259/718/1582/1259 frames.
- **Rule:** IR must execute `$B9FA` then `$B252` on the shared `scratch.0517..052E` variables in stream order. If `$B9FA` ever continues past its gate, its writes are visible to `$B252` in the same frame; this path is `STATIC_ONLY` and runtime-unverified. No isolation into separate variable sets is permitted (would silently diverge on the conflict path).

### 4.4 Room-script stream order (target rooms; normative)

| Room | Order → handler (kind) | Scratch writers in stream order |
|---|---|---|
| 0x11 | 0 `$95DA` (bridge_animation), 1 `$87A5` (region_decor_b1), 2 `$FC2B→$B9FA` (bank8_scratch_particles), 3 `$A30D` (decor_animation), 4 `$8966` (t13_slot_scan), 5 `$B252` (bonus_entity_group_room11), 6 `$F9D6→$BEFC` (ambient_bank14_effect_befc) | `$B9FA` at order 2; `$B252` at order 5 |
| 0x2D | 0 `$BAFC` (control_machine_draw), 1 `$8966`, 2 `$F4DB→$B8D3` (oam_priority_pass_alt), 3–10 `$F4E1→$87E4` ×8 (meter_bonus_object), 11 `$9DDC` (vertical_lift_object), 12 `$87C7` (region_decor_b1), 13 `$FC2B→$B9FA` (bank8_scratch_particles) | `$B9FA` at order 13 (after `$87C7` sets `$B1`) |
| 0x2E | 0 `$99A2` (mine_cart_trigger), 1 `$8966`, 2 `$B8D3`, 3–13 `$87E4` ×11, 14 `$9DDC`, 15 `$B43F` (dragon_egg_lair_effect) | `$B43F` at order 15 (last; `$0517-$0528` exclusive in this room) |
| 0x2F | 0 `$B129` (bonus_entity_group_room2f), 1 `$8966`, 2 `$B8D3`, 3–6 `$87E4` ×4, 7 `$9DDC`, 8 `$A2F9` (decor_animation), 9 `$9D1B` (dynamite_blast_sequence) | `$B129` at order 0 |

Evidence: room dossiers (`room_script_stream`), `shared_scratch_analysis.json` (`room_stream_usage`, `shared_use_B9FA_and_B252_room_0x11`), `oam_rng_budget.json` (`per_room_handler_coverage`). Stream entries are executed in this order every frame; no handler may be reordered or combined.

---

## 5. Collision semantics and separation from PPU/nametable updates

### 5.1 Proven collision model (ROM static, `CONFIRMED`)

- `solid = aux[tile >> 3] & (0x80 >> (tile & 7))` (`$DFE0-$E03A`), where:
  - tile byte comes from the bank-2 room map byte (via descriptor/tileset; room header pointer fields),
  - `aux` is the room's collision aux table addressed by header bytes 10–11 (`aux_pointer_1/2`),
  - mask table `$E03B = 80 40 20 10 08 04 02 01`,
  - tile group index via fixed table `$C200[i] = i>>3` (`$E02C LDA $C200,Y`).
- Evidence: `phase-13-static/evidence/collision_evidence.json` (all checks ok, machine-code proof, 4 room header pointer checks), `phase-13-static/collision/room_{11,2d,2e,2f}_collision.json`, room dossiers.
- Collision is computed at runtime from ROM data only; it is **not** mutable gameplay state in the IR (the derived collision byte map resource is the source of truth for `collision_pixel`).

### 5.2 v0.13 IR representation

1. **Per-room collision map resources:** for each target room, `tilemap.<room>.collision_path` is the collision byte map computed by the accepted formula and verified against the Phase 13 static extract hash (§0.4, phase-13-static `rooms/` and `collision/`). The existing `collision_pixel` op keeps its v0.8–v0.12 semantics (reads the active scene's collision map via `$scene.collision`).
2. **Optional provenance metadata on `tilemap_resource`** (new optional fields, schema §7): `collision_rule: "tile_group_aux_mask"`, `collision_formula: "aux[tile>>3] & (0x80 >> (tile&7))"`, `aux_table_ref` (table resource id for header bytes 10–11), `tile_group_table_ref` (`$C200`), `collision_mask_table_ref` (`$E03B`), `evidence`. Loader validates refs when present. Pure provenance/validation metadata; no runtime calculation change for existing maps (a Stage C validation test recomputes the formula for all 4 rooms and compares to the collision map files and Phase 13 hashes).
3. **Decision:** no new collision *instruction* is needed for v0.13. `collision_pixel` remains the gameplay collision interface. If a future phase wants runtime computation from map+aux, it can use the declared rule metadata without changing document shape.

### 5.3 Dynamic tile updates `$9754` — separate from collision

**Static proof:** `$9754` appends `(tile/descriptor, room, X, Y)` to RAM queues `$04AA/$03F9/$0434/$046F`; the consumer `$976C` (called at `$EFCD`) range-checks `$96E5` and `$F3BD` enqueues 4×4-tile descriptor writes into the `$0100` PPU staging buffer targeting `$2007` nametable addresses whose absolute value depends on live scroll pointers `$50-$53/$4F`. It reads no collision input and writes no collision/aux/descriptor ROM data; **collision impact: none** (`collision_evidence.json.dynamic_tile_update_9754`, `COLLISION_ANALYSIS.md`).

**Target-room call sites:**

| Site | Handler | Payload |
|---|---|---|
| `$96CC` | item-use handler 6 axe | tile `0x89`, X=`0x1A`, Y=3 |
| `$96D5` | item-use handler 6 axe | tile `0x88`, X=`0x1B`, Y=3 |
| `$9D65` | room-script `$9D1B` dynamite blast (state `$16`) | tile `0x48`, X=`0x2D`, Y=1 |
| `$9D6E` | room-script `$9D1B` dynamite blast (state `$16`) | tile `0x53`, X=`0x2E`, Y=1 |
| `$9523` | item-use handler 18 pickaxe (non-target room 0x16) | documented in evidence; not modelled as a target-room rule |

**IR v0.13 constructs:**

- `ppu_tile_update_enqueue` instruction: `tile` (u8/value), `x` (u8), `y` (u8), `queue_count_var` (u8 ephemeral), `event` optional; appends an entry to an abstract per-tick PPU update queue (count + optional JSON event `ppu.tile_update_enqueued{tile,x,y}`). **Writes no gameplay/collision variables.**
- `ppu_tile_queue_tick` instruction (`$976C` consumer, step 15): `queue_count_var`, `consumed_count_var` (ephemeral), `emit_event` optional; drains pending entries, emits `ppu.tile_update_consumed{count}`; may be a no-op for gameplay state.
- `tilemap_resource.collision_*` and any collision variable are explicitly excluded from these instructions (loader/engine invariant test: running these ops leaves every collision map and every collision-related variable unchanged).
- Because absolute PPU addresses depend on live scroll, IR records the symbolic payload `(tile, X, Y)` rather than a nametable address; exact rendered tiles remain presentation (unresolved limitation §16).

---

## 6. Mechanic → Game IR construct mapping

### 6.1 T02 script handlers (target rooms)

State cell layout per room is the **frame-pass** state pointer starting at `$04E5`, advancing by handler state stride (`h0=2, h5=2, h6=4, h8=5, h9=5, h10=4, h2/h3/h12=0`) in T02 entry order; the init-pass pointer starts at `$04E5` and advances +4 **only** for non-stub init routines (`h6`, `h8`), matching ROM `$969A/$9924` (this is why init writes can land on different cells than a same-handler frame state; see §6.1.2).

#### 6.1.1 Handler kinds and per-room entries

| Handler (kind) | CPU / table / stride | Semantics (evidence) | IR construct | Target-room entries / state cells | Cursor / RNG | Status |
|---|---|---|---|---|---|---|
| h0 `oscillating_meter_object` (v0.10 existing) | `$919E`; `table.t02_handler0_oscillating`; stride 4 | World x + y min/max; state `[y,dir]`; clamp; idle RNG `<5` starts ±1; visible with margin; `$D7DD` head + `$D7BF` chain; `$F84C` overlap → +20 meter when `$F3==$F4` | `t02_handlers_tick` kind (existing) | 0x11 entries 71/72 (p0,p1): y/dir `$04E5/$04E6`, `$04E7/$04E8`; 0x2F entries 62/63 (p55,p56): `$04E5/$04E6`, `$04E7/$04E8` | cursor: `$D7DD`+chain; RNG 0/1 | KEEP |
| h2/h3 `overlap_toggle_object` (v0.10 existing) | `$9365`/`$93CA`; tables stride 3 | Visited-bit gate; `$F84C` overlap toggles flag bit, sets `$03D3=1` (pickup pending) | existing kind | 0x11 entries 73/74/75: flags `script.flag_word9` bits 1/2/3 (`$077D`), no state | cursor `$D7DD` 16 B; RNG 0 | KEEP |
| h5 `oscillating_bonus_object` (draft S2) | `$95D5`; `table.t02_handler5_oscillating`; stride 5 (`[wx_lo,wx_hi,y_min,y_max,rng_threshold]`) | Visible iff `(world_x − left)>>8 == 0`; clamp y with `y_min/y_max +1` oddity; when `dir==0 && (frame&7)==0` call RNG, if result < threshold start move; 1 px/frame; overlap `$F81A(wx, y+0x10)` when `$F3==$F4`, skip if queue B slot holds record 43 (`0x2B`); `F328(2)` +2 meter | refined kind + config in `t02_handlers_tick` | 0x2D entries 42–44 (p21–p23): `$04E5/$04E6`, `$04E7/$04E8`, `$04E9/$04EA`; 0x2E entries 48–53 (p24–p29): `$04E5/$04E6` … `$04EF/$04F0` | cursor `$D7BF` 4 B when visible (add); RNG 1 on trigger frames | REFINE; `STATIC_ONLY` |
| h6 `moving_meter_platform` (v0.11/12 existing) | `$9734`, init `$969A`; `table.t02_handler6_meters`; stride 8 | Moves between x_min/x_max with interval timer; visible by player hi; `$F81A(x+8, screen_y+8)` → meter + field7 / SFX19 | existing kind + init kind | 0x11 entries 76/77 (p4,p5): state `$04E9..$04EC`, `$04ED..$04F0`; init writes at `$04E5..$04E7` and `$04E9..$04EB` | cursor `$D8D8/$D931` 4/8 B; RNG 0 | KEEP (verify init targets) |
| h8 `bouncing_meter_object` (v0.12 existing) | `$9991`, init `$9924`; `table.t02_handler8_bouncing_26`; stride 7 + vectors 24 B | Clamp x/y with RNG re-seed on bounds and `(frame&0xFF)==0`; bounce table; `$D8D8`; overlap `$F84C(center_x, 16, y+0x10, 12)` (x component and exact helper per Phase 13 ledger; Stage C re-verify `$9AAE`) → +2 meter | existing kind + init kind | 0x2E entry 58 (p25): state `$04F1..$04F5`; init writes `$04E5/$04E6` | cursor 4/8; RNG 0..5 | KEEP; init target cells explicit |
| h9 `wandering_hazard_object` (draft S3) | `$9ADA`; `table.t02_handler9_wander`; stride 7 + vectors `table.t02_handler9_vectors` | Clamp + RNG; even-frame movement; bounce anim; `$F84C(x, y+0x10,12,12)`; rooms 0x15/0x16 → +2 meter, else `$03CB ^= FF`, `$03CC=$0F`, SFX14 | refined kind | 0x11 entry 78 (p1): state `$04F1..$04F5` | cursor 16/8 (add); RNG 0..5 | REFINE; `STATIC_ONLY` |
| h10 `horizontal_moving_platform` (draft S4) | `$9C51`; `table.t02_handler10_moving`; stride 8 | Timer/interval x move clamp; `$D7DD`/`$D85A`; `$F81A(x+8, screen_y+8)` → +field7 when `$F3==$F4` | refined kind | 0x2D entries 45–47 (p23–p25): `$04EB..$04EE`, `$04EF..$04F2`, `$04F3..$04F6` | cursor 16/8 (add); RNG 0 | REFINE; `STATIC_ONLY` |
| h12 `visited_bonus_pickup` (draft S5) | `$9F13`; `table.t02_handler12_visited_bonus`; stride 3 | Visited-bit gate; `$F84C(wx+8, 12, sy+0x10, 10)` → toggle bit, `$F328(-50)` clamp 0, score +10, SFX16 | refined kind | 0x2D entries 40/41 (p0,p1) flags `script.flag_word5` bits 0/1; 0x2E entries 54–57 (p2–p5) flags `script.flag_word6` bits 6/7 + `script.flag_word7` bits 0/1; 0x2F entries 59–61 (p6–p8) flags `script.flag_word7` bits 3/4/5 | cursor `$D7DD` 16 B (add); RNG 0 | REFINE; `STATIC_ONLY` |

Visited flag bits are from `$F918[X&7]` over byte `$0774[$C200[$03D2]]`; the per-entry byte/mask mapping above is from the accepted room dossiers (`t02_entries[].visited_flag_ram_address/bit_mask`). All T02 entries in target rooms are present in the scene `script_handlers` list in T02 table order (entries 71–78 for 0x11, 40–47 for 0x2D, 48–58 for 0x2E, 59–63 for 0x2F).

#### 6.1.2 Per-room T02 state pointers and init pass (normative)

| Room | T02 entries (dispatch index, handler, param, state cells) | Init pass ($9FA9, non-stub only) |
|---|---|---|
| 0x11 | 71 h0 p0 `$04E5/$04E6`; 72 h0 p1 `$04E7/$04E8`; 73 h2 p0 —; 74 h3 p0 —; 75 h2 p1 —; 76 h6 p4 `$04E9-$04EC`; 77 h6 p5 `$04ED-$04F0`; 78 h9 p1 `$04F1-$04F5` | h6 p4 init: writes `$04E5`(x_max lo), `$04E6`(x_max hi), `$04E7`=0xFF, ptr→`$04E9`; h6 p5 init: writes `$04E9`, `$04EA`, `$04EB`=0xFF, ptr→`$04ED` |
| 0x2D | 40 h12 p0 —; 41 h12 p1 —; 42 h5 p21 `$04E5/$04E6`; 43 h5 p22 `$04E7/$04E8`; 44 h5 p23 `$04E9/$04EA`; 45 h10 p23 `$04EB-$04EE`; 46 h10 p24 `$04EF-$04F2`; 47 h10 p25 `$04F3-$04F6` | none (all stubs) |
| 0x2E | 48–53 h5 p24..p29 `$04E5/$04E6` … `$04EF/$04F0`; 54–57 h12 p2..p5 —; 58 h8 p25 `$04F1-$04F5` | h8 p25 init: writes `$04E5`(x_max lo), `$04E6`(x_max hi), ptr→`$04E9` (quirk: frame state of h8 is `$04F1-$04F5`) |
| 0x2F | 59–61 h12 p6..p8 —; 62 h0 p55 `$04E5/$04E6`; 63 h0 p56 `$04E7/$04E8` | none |

The init pass writes are captured in `t02_init_scan_writes` in the room dossiers (`$04E5` / `$04E9`), and the frame layout matches `state_ram_start` fields. The v0.13 IR binds:
- one canonical variable per RAM cell `t02.state_04E5` … `t02.state_04F6` (18 u8 cells; §8.1), and every T02 handler entry names its exact cells + roles;
- `t02_init_handlers.state_byte_vars` = the contiguous 18-cell list in address order, so the existing ptr-indexed instruction writes the ROM-defined init cells (index i ↔ `$04E5+i`); init-pass quirk is preserved by pointer advances of 4 per non-stub init (already in engine);
- loader validation: v0.13 documents must have `state_byte_vars` covering the full contiguous range used by init bindings; no duplicate/alias variables mapped to the same RAM address within `t02.state_*`.

### 6.2 Room-script and global handlers (target rooms)

| Order(s) / room | Handler (kind) | Behaviour summary (evidence) | Gameplay state / RNG / cursor | Draft decision |
|---|---|---|---|---|
| global | `$FC11→bank3 $B8ED` (fc11_tick) | popup counter increment/wrap + celebration draw at parity position (§3.3) | `$076F`, `$058B`, `$EF/$F0/$F1`, `$0770`; cursor +4/sprite; RNG 0 | SUPERSEDE placement (was inside hidden_secrets) |
| global step 9 | `$874F` (ambient_decor_tick) | `($48&$3F)==0`; `$B5==8`/`$B5<6`; `$03C9==0` → RNG → `$B5=2/1/0` | `player.b5`; RNG 0/1 | KEEP |
| 0x11:0 | `$95DA` bridge_animation | if `$0728==0` no-op; else INC `$0728` cap `$10`; `$D7BF` tile `$8D` chain x=`$0350+` | cursor 4/sprite when `$0728!=0` & visible; RNG 0 | REFINE (add draw/cursor) |
| 0x11:1 / 0x2D:12 | `$87A5` / `$87C7` region_decor_b1 | set `$B1` by world_x ranges (152 / 4 / 78 / 200) | `script.decor_state_b1` | KEEP |
| 0x11:2 / 0x2D:13 | `$FC2B→bank8 $B9FA` bank8_scratch_particles | shared scratch 8×3 slots; gate `((($A3+$E4)&$FF)+$0A)&$FF >= $B1`; spawn 2 RNG when `$03C5==0 && $AA==0`; read `$0C`; draw 1×`$D7BF` per active slot; optional `F328(1)` at high `$03C5`; can alias `$B252` | `scratch.0517..$052E`, `script.flag_03c5`, `$B1`, `$AA`; cursor +4/slot; RNG 0..2 | SUPERSEDE `bank8_presentation` |
| 0x11:3 | `$A30D` decor_animation | staging writes only | none (0/0/0) | KEEP |
| 0x11:4 / 0x2D:1 / 0x2E:1 / 0x2F:1 | `$8966` t13_slot_scan | draws active T13 objects (`$D7DD` 4 sprites each; 2/8 at right edge) and runs collectible pickup scan | cursor 16 per visible active slot; RNG 0 | KEEP |
| 0x11:5 | `$B252` bonus_entity_group_room11 | 6×4 B shared scratch; skip if world_x_hi ≥ 3; entity displacement i−2; `y==$C8` RNG retry until bit7 clear; y∈[0xBE,0xDC) resets to `$C8`; draw `$D7BF` per active entity when screen-x hi==0; overlap `$F81A(world_x,y)` when `$03CC==0` and velocity ≥ 0 → `F328(5)` | scratch, `$0A` attr, `$F5`/`$03CC` gates, meter; cursor +4/entity (suppressed at `$15==0`); RNG 0..6 | SUPERSEDE `unmodeled_script_handler` |
| 0x11:6 | `$F9D6→bank14 $BEFC` ambient_bank14_effect_befc | 4th-frame `$B4` update (no negative clamp); RNG fill loop from cursor `$15` | `script.ambient_b4`, `$0A/$0B/$0C`; cursor unchanged; RNG `(256−$15)/4` | KEEP |
| 0x2D:0 | `$BAFC` control_machine_draw | `LDA $0738`; if 0 return; if `2 <= world_x_hi < 5` draw 3×2 `$D7BF` (tiles `$92`/`$91`, attr `$80/$81`; overlay tile `$91` when `($48>>4)&3 == iteration`) | reads `elevator.room2d_lift_enabled`; cursor +4/sprite; RNG 0 | SUPERSEDE `presentation_only` |
| 0x2D:2 / 0x2E:2 / 0x2F:2 | `$F4DB→bank8 $B8D3` oam_priority_pass_alt | OAM priority attribute pass | none (0/0) | KEEP |
| 0x2D:3–10 / 0x2E:3–13 / 0x2F:3–6 | `$F4E1→$87E4` meter_bonus_object | visible when screen-x hi==0: draw 2×`$D7BF` (cursor +8) and `$F81A(wx, sy+8, 9, 26)` → +2 meter | meter; cursor +8; RNG 0 | KEEP |
| 0x2D:11 / 0x2E:14 / 0x2F:7 / 0x0F (existing) | `$9DDC` vertical_lift_object | lift table `$9DA6` stride 6; room lookup; 0x2F selects second entry when `world_x_hi>=6`; state `$03C7/$03C8/$03C9`; flags `$0733,Y` (5–8 = `elevator.*`); boarding/arrival/movement/coupling/draw §6.6 | state vars, flags; cursor by `$D7BF`/ladder; RNG 0 | KEEP |
| 0x2E:0 | `$99A2` mine_cart_trigger | when `$A5!=0x1D`: D63F descriptor 0x36 at `(0x0068,0x32)` **then** trigger test `world_x_hi==0 && world_x<135` → `D0C8($1D)`, `$BF=$68`, `$C0=$31`, world_x=`$BF`, y=`$C0`; when `$A5==0x1D`: dec `$BF`; `<4` → y=1; else x=`$BF`, y=`$C0`, clear `$AC/$AD` | `player.anim_state`, `$BF/$C0`, player x/y, grounded/air; cursor D63F 16×4=64 nominal clipped; RNG 0 | REFINE |
| 0x2E:15 | `$B43F` dragon_egg_lair_effect | full §6.3 | `scratch.0517-$0528`; cursor per draw; RNG 0..2 | SUPERSEDE `unmodeled_script_handler` |
| 0x2F:0 | `$B129` bonus_entity_group_room2f | 6×4 B scratch; skip if world_x_hi≥5; `y==0` → RNG spawn; displacement `(i>>1)-1`; despawn y∈[0xBE,0xDC); `$F81A(x,y)` when `$F5==0 && $03CC==0` → `F328(8)` | scratch, `$0A/$0C`; cursor +4/entity; RNG 1+attempts per spawn | SUPERSEDE `unmodeled_script_handler` |
| 0x2F:8 | `$A2F9` decor_animation | staging/decor list only | none | KEEP |
| 0x2F:9 | `$9D1B` dynamite_blast_sequence | `$0732==0` → dormant (no draw; no overlap check? trigger check when `world_x_hi==6 && $A5==0x10 && $0732==1`); `$0732==1`: `$D7DD` tile `$8D` at `$05DC`−camera, y `$2F`, attr 1; overlap `F84C(0x063B=1595,0x48=72,20,32)` → SFX8, `$0732=2`; `$0732∈2..$15`: `$D63F` descriptor `0x6A` at `(0x05EA,0x30)`; `$0732==$16`: enqueue `$9754` tile `$48` X=`$2D` Y=1 and tile `$53` X=`$2E` Y=1, reset `$0732=0`; else increment | `mine.dynamite_state`, `player.anim_state`; cursor D7DD 16 or D63F 9×4=36 nominal; RNG 0 | REFINE |

**Implementation notes for the three superseded handlers (`$B252`, `$B129`, `$B43F`, plus `$B9FA`):** the Stage B evidence gives exact layouts, gates, RNG call conditions and cursor contributions, but the Phase 13 summaries are not a complete branch-level decode for `$B252`/`$B129`/`$B9FA` (Stage A explicitly kept these outside its narrow scope). Stage C must re-derive the exact per-branch flow from ROM (`$B252-$B33F`, `$B129-$B250`, bank8 `$B9FA-$BA4B`) and record the decode in the v0.13 provenance; Stage D must validate `$B252` against D1 (frames 4126/4140/4328/4363/4398/4400), and `$B129`/`$B9FA` active paths have no existing capture (D4 or explicit `STATIC_ONLY` remains). The design fixes the variable/scratch/cursor/RNG interfaces and handler order so the implementation is deterministic pending those decode details.

### 6.3 `$B43F` dragon-egg lair handler (room 0x2E, order 15)

**Identity:** bank 0 `$B43F-$B7E1`; entry guard `$9D < 5 → JMP $F4AF` (no state/OAM/RNG); executed last in room 0x2E stream; every exit `JMP $F4AF`.

**State (18 scratch bytes `$0517-$0528` only; `$0529-$052E` untouched):**

| Addr | Role | First source |
|---|---|---|
| `$0517` | nest x-offset byte 0 and first-frame latch (`0` → init `$051F=1,$0520=1`) | `$B39E` descriptor copy |
| `$0518-$051C` | descriptor bytes y1, dx1, y2, dx2, y3 | descriptor copy `$B399-$B5A3` |
| `$051D/$051E` | 16-bit nest screen x = (`$065C − camera`) + `$0517` | derived |
| `$051F` | animation stage 1..`$1E`; `$1F` transient (reset to 1 same frame) | 1 on first active frame |
| `$0520` | `$48` frame mask (1/3/7) gating stage advance in non-cave region | 1 / `$B3DA[rng&7]` / `$B3DA[$0A&1]` |
| `$0521` | falling-egg x offset (world x = `$055C+$0521`; screen x = `$065C − camera − $100 + $0521`) | `$F0`/`$F8` on trigger |
| `$0522` | falling-egg screen y; `>= $C0` deactivates | `$64`/`$3C` on trigger |
| `$0523` | egg state 0 off, 1..4 active; selects `$B7E2` pair `$0523−1` | 0 / RNG |
| `$0524` | flash timer; decremented when `($48 & 3)==0` | 4 on trigger |
| `$0525` | hit-stun counter; 0 = overlap enabled; `$0F` on hit | 0 |
| `$0526` | completion latch (set once world_x ≥ `$0670`; never cleared by handler) | 0 |
| `$0527` | effective completion = `(egg in queue B slots 1..3 as `$30` or `$31`) XOR $0526` | computed every frame |
| `$0528` | egg-cluster screen y = `$B3E2[stage*3+2]` | table |

**Tables (ROM, bank 0):** `$B39E` 30 pointers → 15 palindromic 6-byte nest descriptors `[x_off,y1,dx1,y2,dx2,y3]` (`$B344-$B39D`; stage s uses descriptor `s−1` for s≤15, `30−s` for s≥16); `$B3DA` 8 masks `[1,3,1,3,7,1,7,3]`; `$B3E2` 30+1 3-byte `[mode,x_off,y]` stage entries (stage 1..30; entry 0 unused); `$B7E2` reachable motion pairs (4 pairs): `1:(FD,02)`, `2:(FE,02)`, `3:(FF,03)`, `4:(00,04)` applied as signed 2×byte deltas `(−6,+4),(−4,+4),(−2,+6),(0,+8)`. These become tables `table.b43f_nest_descriptors` (90 bytes), `table.b43f_stage_table` (90 bytes), `table.b43f_stage_masks` (8 bytes), `table.b43f_egg_motion` (8 bytes).

**Branch ledger (N01–N21, from `b43f_branch_ledger.json`):**

| Node | Condition | Effects | Draw calls | RNG |
|---|---|---|---|---|
| N01 | `$9D < 5` | return | 0 | 0 |
| N02 | always | scan `$0597-$0599` for `#$30/#$31` → X=1 if present else 0; `$0527 = X EOR $0526` | 0 | 0 |
| N03 | `$9D > 6` or (`$9D==6` and `$9C >= $70`) | latch `$0526=$0527=1` | 0 | 0 |
| N04 | `$0517 == 0` | `$051F=1`, `$0520=1` | 0 | 0 |
| N05 | `$0527 != 0` (completion) | static display: `D7DD $60` at `($0672,$42)` attr3; `D85A $7C` at `($0674,$50)` attr `$43`; `D85A $CF` at `($0678,$60)` attr `$43`; then `JMP $F4AF` (no trigger/stage/RNG) | 3 calls: 12 sprites / 48 B nominal | 0 |
| N06 | `$0527==0`, cave (`$9D==6 && $9C>=$10`) | if `$051F != 2` INC `$051F`; goto N12 | — | — |
| N07 | `$0527==0`, non-cave | if `($48 & $0520)==0` INC `$051F`; else skip trigger block (`$B585`) | — | — |
| N08 | `$0523 != 0` | skip stage `$0D`/`$02` triggers, still stage `$1F` check | — | — |
| N09 | `$0523==0 && $051F==$0D` and not (`$9D==6 && $9C>=$40`) | `$0523=1+(rng&1)`; `$0524=4`; `$0521=$F0`; `$0522=$64`; SFX4 (`$F98D(4)`) | later render | **1** (`$B513`) |
| N10 | `$0523==0 && $051F==$02` | cave (`$9D==6 && $9C>=$40`): `$0523=4`, `$051F=$1E`, `$0524=4`, `$0521=$F8`, `$0522=$3C`, SFX4, **0 RNG**. Else RNG#1: odd → skip (stage stays 2); even → RNG#2, `$0523=3+(rng2&1)`, `$051F=$1E`, `$0524=4`, `$0521=$F8`, `$0522=$3C`, SFX4 | later render | **1 or 2** (`$B542`, optional `$B549`) |
| N11 | `$051F == $1F` | `$0520 = $B3DA[rng&7]`; `$051F = 1` | 0 | **1** (`$B574`) |
| N12 | render prefix | copy 6-byte descriptor `$B39E[$051F−1] → $0517-$051C`; if `$9D==6`: `$0520 = ($9C>=$20) ? 1 : $B3DA[$0A&1]` (non-consuming read of `$0A`); if `$0524!=0 && ($48&3)==0` DEC `$0524` | 0 | 0 |
| N13 | egg cluster | 2 × `D7DD`: mode 0/1/≥2 and `$0524!=0 / ==0` tile/x/y pairs (see ledger table); x base `$064C + x_off − camera`; `$0528 = table_y`; second call x shift −16 (mode 0), −15 (mode 1), −3 (mode ≥2) | 2 calls: 8 sprites / 32 B nominal | 0 |
| N14 | nest | 3 × `D7DD` tile `$60` at world x `$065C+desc[0]`, `+desc[2]`, `+desc[2]+desc[4]` and y `desc[1]`, `desc[3]`, `desc[5]` | 3 calls: 12 sprites / 48 B nominal | 0 |
| N15 | `$0523 == 0` | return | — | — |
| N16 | `$0523 != 0` | attr `$32 = 1` (or `$41` when `($48&2)!=0`); `$1E/$1F = ($065C − camera − $100) + $0521`; `Y=$0522`; call `D85A` if `($48&2)!=0` else `D7DD` with A=`$93`, tile `$93` | 1 call: 4 sprites / 16 B nominal | 0 |
| N17 | `$0525 != 0` | `D0C8(5)`; DEC `$0525`; `$D0=$D1=$FF`; `$CF=$1E` | 0 | 0 |
| N18 | `$0525==0 && $1F==0 && dx∈[−20..+11] && dy∈[−44..−1] && $AA==0` | overlap test: `dx = $1E − $A2` pass if `dx<0x0C || dx>=0xEC`; `dy = $0522 − $A3` pass if `0xD4 <= dy < 0xF8` | 0 | 0 |
| N19 | overlap hit | `$A6=$FF`; `D0C8(5)` (may set `$A5/$A6=$1C` if `$AC!=0 && $03D3!=0 && $03CC==0`, else 5; when `$AA` nonzero → forced 6/8); `$AB=$F0`; `$0525=$0F`; `$03CC=$0F`; `F328(15)` (+15 meter; saturation sets `$AA=1,$F3=$5F,$F5=$64`); then fall through to N17 (`D0C8(5)`, DEC `$0525` → `$0E`, `$D0=$D1=$FF`, `$CF=$1E`) | 0 | 0 |
| N20 | `$0523 != 0` | `$0521 += 2*$B7E2[2*(`$0523−1`)]`; `$0522 += 2*$B7E2[+1]`; if `$0522 >= $C0` → `$0523=0` | 0 | 0 |
| N21 | end | `JMP $F4AF` | 0 | 0 |

**RNG law:** sites `$B513` (1), `$B542` (1 always), `$B549` (conditional, only if first result low bit 0), `$B574` (1); mutually exclusive stages → **max 2 calls/frame**. Trigger RNG executes **before** rendering, so `$0523/$051F/$0520/$0524` affect the same frame’s draws and cursor. Non-consuming read `$0A & 1` at `$B5BF` for cave `$9C<$20`. Non-cave `($48 & $0520)` gate skips the whole trigger block when non-advance. Cave render prefix overwrites `$0520` every frame. SFX 4 at `$B56A` on stage `$0D`/`$02` triggers outside cave-gated cases.

**Per-call draw rules:** `D7DD`/`D85A` emit 4 sprites (16 B) normally; 2 sprites (8 B) right-edge partial when `high==0 && low>=$F8` or `high==$FF && low>=$F8`; suppressed (0/0) when `$15==0`, `$15>= $EF`, or screen-x high not `{0,FF}` (or `FF` with low <`$F8`). Completion branch nominal 12 sprites/48 B; normal path nominal 20 sprites/80 B, 24 sprites/96 B with falling egg. Cursor delta is state-dependent (cursor feeds back via suppression at `$15==0`/`>=$EF`).

**Hit/player effects:** `$A6=$FF`, `D0C8(5)` (state 5 or `$1C` per `$D0C8`), `$AB=$F0`, `$0525=$0F`, `$03CC=$0F`, `F328(15)` (saturation path), second `D0C8(5)` in the stun tail, DEC `$0525`→`$0E`, `$D0=$D1=$FF`, `$CF=$1E`. `$0525`/`$03CC` gate re-hit/other overlaps; `$AA` must be 0 to hit.

**IR construct:** room-script kind `dragon_egg_lair_effect`; `room_scripts_tick.dragon_egg_lair` sub-config binds:
`scratch_vars` (the 18 cells `$0517..$0528`), `stage_var`, `mask_var`, `egg_x`, `egg_y`, `egg_state`, `flash_timer`, `stun_var`, `completion_latch`, `completion_effective`, `nest_screen_y`, `nest_x_lo/hi`, `player_screen_x/y_var`, `player_anim_state_var`, `player_anim_desired_var`, `player_vel_y_var`, `player_grounded_var`, `player_air_frames_var`, `pickup_pending_var`, `fall_counter_var`, `player_mode_var`, `frame_var`, `left_x_var`, `left_x_hi_var`, `delay_request_proc` (`request_animation_state`), `meter` config, `cursor_var`, `rng_vars`/`rng_result_var`, tables `b43f_*`, constants (`entry_world_x_hi_min=5`, `cave_room_x_hi=6`, cave y thresholds `$10/$20/$40/$70`, latch world x `0x0670`, egg records `0x30/0x31`, egg trigger `$F0/$F8`, `$64/$3C`, hit windows, `sfx_id=4`). Emits events `b43f.trigger` (site + values), `b43f.hit`, `b43f.egg_spawn`, `b43f.completion`; the hit event values include `meter_before/after`, `mode_before/after`.

**Runtime status:** D3 room 0x2E frames 7015–7299 have `$9D∈{1,2}` → N01 entry skip; scratch 0/285; active branches **not runtime-exercised** (`STATIC_ONLY`). D4 natural capture (walk right to `$9D≥5`) required before claiming runtime verification.

### 6.4 `$D63F` metasprite procedure

**Routine:** fixed bank `$D63E-$D7BE`; entry `JSR $D63E` (CLC;PHP) / `JMP $D63F` (caller carry) / bank-0 wrapper `$9B17` (world x in `$42/$43`, subtract camera `$03BC:$03BB`, then `JMP $D63F`). `A` = descriptor index 0..120; `X` = screen x low; `$43` = screen x high (`$FF`/`$00`/`$01` accepted; other values return without drawing); `Y` = screen y; carry = mirror-X; `$16/$17` = descriptor pointer table (gameplay `$E383`).

**Descriptor format (stream):** byte 0 = number of chained sub-descriptors; each sub-descriptor: flags byte (`$32`) with bit7 V-flip (attr bit7, y_step −8), bit6 H-flip (attr bit6, x_step −8; also mirror-X toggles), bit5 = signed x/y offsets follow (2 bytes), bit4 = compact tile list: next byte B → 1×1 `[B]` (bit3=0) or 2×2 consecutive `[B..B+3]` row-major (bit3=1); bit4=0 → 2-byte little-endian pointer to shape: byte0 high nibble cols / low nibble rows, then cols×rows tile bytes row-major; bit2 would add `$90` to attr (unused by all 121 descriptors); bits1-0 = palette → attr bits1-0; attr byte = `flags & 0xC3` (+`$90` if bit2).

**Placement:** first x = `X + x_offset` (or `X − x_offset − 8` if H-flipped, rightmost column first); columns step ±8; first y = `Y + y_offset` (or `Y − y_offset − 8` if V-flipped, bottom row first); rows step ±8; 16-bit x carry/borrow tracked. Each sprite OAM bytes: y, tile, attr, x low.

**Cursor/clipping (normative):**
- +4 per emitted sprite.
- Entry `$15 == 0` → no sprites emitted (descriptor parse still advances chain/repeat count).
- After increment, if `$15` wraps `$FC → $00` → stop emission for the rest of the call/chain; `$15` remains 0.
- Per-sprite x clipping: computed 16-bit x high byte (from screen-x high + column steps) must be `$00`; if nonzero, sprite is **omitted without OAM write and without advancing `$15`** (coordinate stepping continues). No y clipping (8-bit wrap).

**Inventory:** fixed `$E383-$E474` 121 pointers (`$E383`→`$E475`), 121 descriptors, 431 sub-descriptors, 1,047 sprites total, max 22 (`0x6B`); 249 inline-compact sub-descriptors (6 2×2), 182 shape-pointer, 71 descriptors with flips, 117 with offsets, 0 with bit2 `$90`.

**Target descriptors/call sites:**
- **0x36** (`$E915`, 1 sub, 4×4 = 16 sprites, tiles `$B8..$C7`, flags `$02` palette 2, offsets 0/0): room 0x2E `$99A2` via `$9B17` at `$99DD`, world `(0x0068, 0x32)`, y=`0x32`, every frame `$A5 != 0x1D` (draw occurs before ride-trigger test). Nominal 64 B, clipped per sprite by x high (`$FE4F..$FF08` in D3 → 0 sprites).
- **0x6A** (`$EC8A`, 1 sub, 3×3 = 9 sprites, tiles `$BC..$C4`, flags `$21` palette 1 + offsets, x_offset −16, y_offset −16): room 0x2F `$9D1B` via `$9B17` at `$9D83`, world `(0x05EA, 0x30)`, y=`0x30`, when `$0732 ∈ [2..$15]`. Nominal 36 B.

Other call sites (32 total: 9 `JSR $D63E`, 2 `JMP $D63F`, 21 `JSR $9B17`) are inventoried in `metasprite_descriptor_inventory.json`; only the two target sites are required for v0.13, but the procedure/resource is generic so all 121 descriptors are included with provenance.

**IR constructs:**
- New resource array `metasprite_descriptors` with one resource per table: for v0.13, `metasprite.descriptors_$E383` (path `assets/metasprite_descriptors.json`, format `game_ir_metasprite_descriptors_v1`, `table_cpu: "$E383"`, `descriptor_count: 121`, expanded records exactly matching the inventory schema: sub-descriptors with `columns`, `rows`, `tiles` row-major, `flags`, `attr`, `x_offset`, `y_offset`, `x_step`, `y_step`, `first_sprite_offset`, `shape_pointer` provenance; 121 descriptors/431 sub-descriptors; SHA-256 of file + `source_evidence` pointing to inventory + ROM refs).
- New instruction `metasprite_draw`: fields `descriptor_table` (resource ref), `descriptor_index` (value ref: lit/var), `world_x` (u16 value ref) or (`x_var`,`x_hi_var`), `camera_left_var` + `camera_left_hi_var`, `y` (value ref), `mirror_x` (value/lit), `cursor_var`, `pattern_table` (0/1/render), `result_sprites_var` (optional ephemeral), `result_cursor_delta_var` (optional ephemeral), `emit_event` (optional `oam.metasprite_draw`). Semantics = `$9B17 + $D63F` above; when `world_x` form is used, compute 16-bit `world_x − camera` → screen x low/high; else use provided screen x vars. No OAM pixels are stored in state (renderer derives from descriptors + emitted draw records/events); **cursor advance is gameplay-visible state** and exact.

### 6.5 Bonus meter, player mode `$AA`, lives `$94`, death/respawn/game-over

**Meter add `$F328` (fixed):**
- If `$AA != 0` → return (no meter change).
- `A` is a signed amount. If `A >= 0`: `total = F3 + A`; if the signed 8-bit result overflows negative → `total = $60`, else keep `total`. If `A < 0` (BMI): `total = F3 + A`; if the result is negative → `F3 = 0`, `F5 = $64`, tail-call `$F374` (`$F2CD`) and return. Common path: if `total < $60` → store `F3 = total`, `F5 = $64`, tail-call `$F374`; else (`total >= $60`) saturation: `$AA = 1`; if `$03C5 == $80` → `INC $03D9 & 7`; clear `$CF/$D0/$B6/$B7`; `F3 = $5F`; store `F3`, `F5 = $64`, tail-call `$F374`.
- Existing IR `meter_add`/`meter_tick` implement the core (clamp, saturation at `$60` → mode=1, F3=$5F, timer=$64, clear vars, SFX 19 on display increment). v0.13 refinements (document-level + optional fields): clear list should reflect `$CF` (accel) and `$D0` (dir.request) exactly plus unmapped `$B6/$B7` (either add scratch vars `player.tmp_b6/b7` or document as unmapped); `$03D9` increment when `$03C5==$80`; `$F374` is gated by `$9A == 0` (procedure-level gate).

**Confirmed capture anchors (D1, `CAPTURE_CONFIRMED`):** frame 4363 `$F3` 20→25, `$F4` 21, `$F5` 100, `$AA` 0 (from `$B252` overlap +5); frames 4383–4397 sustained `$B252` overlaps raise `$F3` by 5/frame to 95; frame 4398 `$AA` 0→1, `$F3` clamped to 95 (`$5F`), `$F4` 55, `$F5` 100; frame 4400 `$AA=1`, `$F3=95`, `$F4=57`.

**Player mode/death sequence (ROM static; `STATIC_ONLY`, runtime UNVERIFIED):**
- `$8130` when `$AA != 0`: if grounded (`$AC != 0`) clear `$CF/$D0`; if `$A5 ∈ {7,9}` → `INC $AA`; if `$AA == $80` → `JMP $8162` (respawn); else continue at `$81F5` (mode-locked player update path; exact input/movement suppression must be decoded from `$81F5` in Stage C — D1 frames 4398/4400 show world_x = `$02*256 + $2B` = 555 and screen_x 128 while `$AA=1`, `$A5=5`; vertical position changes as the player falls).
- `$D0C8(A)` state request: early return if `A == $A6`; if `$AA != 0`: requested 0 and `$0A` are blocked (return); otherwise if `A` not in `{7,9}` force `A=6` (grounded, `$AE==0`) or `8` (`$AE!=0`); if `$AC!=0 && $03D3!=0 && $03CC==0` → clear `$D0/$CF/$03D3/$B6/$B7`, force `A=$1C`; store `$A5=$A6=A`. This refines the v0.13 `request_animation_state` procedure (v0.12 documents keep theirs).
- `$8162` respawn: restore `world_x` from `$03BF/$03C0`, `screen_y` from `$03C1`; `$F3=0`; `JSR $F004` (song/audio branch; out-of-scope detail, emit `audio.respawn_sting` optional); `JSR $D365` → `DEC $94` (life count; if `<5` update HUD icon counter; if equals `$FF` return to main loop where `$EFC1` triggers game over); set `$16/$17=$E383`; `JSR $D3BD`; special inventory check (`$03D7`/records `$14/$15`) → optional `JSR $81C2`; `JSR $DE1C(5)`; `JSR $80F8` clears `$AA=0,$F3/$F4/$F5=0,$A5=0,$A6=0,$A9=0,$AE=0,$AC=0,$AD=0,$03CB=0,$03CC=0,$03C5=0,$AF=0,$B3=0,$B5=0`, sets `$A7/$A8`, calls `$C19F`,`$F3AC`,`$DA92`; sets desired song from `$899A[room]`; `JMP $84CF` (room reload path: **scratch cleared via `$8782`, `$B1=$FA`, `$AE=0`, `$076F=0` at `$84D4`; `$84C2-$84CC` lift-state reset skipped**).
- `$94` initialization: `$8001` sets `$94=2`, or `3` when `($0D & 0xEF) == $22` (input/launch condition; `UNRESOLVED`, model init 2 by default and record conditional).
- `$94 == $FF` → main loop `$EFC1` → `$EEC0` title/menu → eventually `$8001` new-game init → `$8444` room load; `$0738-$073B` preserved statically (see §6.6).

**IR constructs:**
- Variables: add `player.life_count` (`$94`, u8, init `2`; description notes `$8001` conditional 3), `progress.retry_counter_03d9` (`$03D9`, u8 init 0), `system.dialog_mode_9a` (`$9A`, u8 init 0), `system.script_mode_8e` (`$8E`, u8 init 0).
- New instruction `death_respawn_tick` bound inside `player_update` (replacing the v0.12 `unresolved_behavior` return): fields `mode_var`, `grounded_var`, `anim_state_var`, `anim_desired_var`, `anim_index_var`, `submode_var`, `accel_var`, `dir_request_var`, `fall_counter_var`, `pickup_pending_var`, `world_x_var`, `screen_y_var`, `checkpoint_world_x_lo/hi_var`, `checkpoint_screen_y_var`, `meter_value/display/timer_var`, `life_count_var`, `hud_life_icons_var`, `life_digit_vars`, `room_id_var`, `song_table`, `desired_song_var`, `countdown_var`, `reset_vars` (the `$80F8` cleared list incl. scratch/flag list), `preserve_vars` (`elevator.*`, `$03C7-$03C9` explicit), `anim_request_proc` (`request_animation_state`), `room_reload_proc` (`respawn_reload`), `cursor-dependent events` (`player.mode_changed`, `player.respawn`, `game.over`). The procedure `respawn_reload` performs a same-room blocking load with `room_entry_init` and `skip_room_change_reset=true` (using existing `scene_load_*` ops with the current room's `load` record; loader must allow same-room reload). Status `STATIC_ONLY; runtime_verified:false`.
- `death_respawn_tick` also implements the `$8001`-condition note only via `unresolved` (no input-state special-case hardcoded).

### 6.6 Mine lifts and `$0738-$073B` persistence

**Wrench handler 31 (`$BACC`) / item-use dispatch:** T13 record 2 (placed room 0x11, world_x 1382, screen_y 120, handler 31); used in room 0x2D: room guard `$93 == 0x2D`; `$F84C(center_x=1017, center_y=160, half 24×10)` (`$20/$21=$03F9`, A=`$A0`, Y=`$0A`, X=`$18`); on hit: `$8C30` clear display slot, `$0738=$0739=$073A=$073B=1`, `D3F4(A=1,Y=2)` (+10 score); no handler SFX (dispatch SFX 12). Failure (wrong room or no overlap): no flags/score, display slot not cleared by handler, item still consumed by dispatch timers. `D3F4` +10 is also reflected in D3 score digit `$03E4` 212→213 at frame 6163.

**Lift table `$9DA6` stride 6 (9 entries):** entries 5–8 are the mine lifts: 5: room 0x2D x=180 y_top=63 y_alt=159 y_enable=0 flag `$0738`; 6: 0x2E x=1076 63/159 flag `$0739`; 7: 0x2F x=1204 95/167 flag `$073A` (world_x_hi<6); 8: 0x2F x=1812 87/167 flag `$073B` (world_x_hi>=6); entries 0–4 already in v0.12 table. Lift entry selection in room 0x2F is by `world_x_hi >= 6` (`$9DF3`).

**State machine `$9DDC-$9FED` (existing `vertical_lift_object`:** `$03C7` y, `$03C8` mode (`$80` standby / `0` idle / `1` down / `$FF` up / `2`/`$FE` auto), `$03C9` overlap, `$0733,Y` enable flag. Room change resets `$03C7=0,$03C9=0,$03C8=$80` (`$84C2-$84CC`) but **not** flags; respawn skips that reset (so lift state survives respawn); new game cold clear zeroes flags. Boarding requires flag≠0, `$A5==$11`, overlap `$03C9!=0`: SFX 14, `$B5=6`, `D0C8($12)`, mode +1 (at y_top) or −1 (otherwise, `$B5=5`); movement 1 px/frame; arrival at y_top/y_alt → mode 0; if overlapping: SFX 18, `$B5=0`, `D0C8(0)`; player `$A3 = lift_y+2` while `$A5==$12`. `$03C7` reinitialises from `y_top` on first execution when 0 and flag/y_enable conditions (D3 frame 7299 `$03C7=63` in room 0x2E). Cursor draw: car `$D7BF` 1..6 sprites by screen x, ladder chain `$C8` tiles `floor((lift_y − y_top)/8)+1`, direct OAM y byte write at `$15−2`; no RNG.

**Persistence matrix (Stage A A4; `STATIC_ONLY` for death/reset, `CAPTURE_CONFIRMED` for room change):**

| Path | Trigger | `$0738-$073B` | IR representation |
|---|---|---|---|
| P1 cold reset | reset vector `$FFFC→$EE20` → `$EE87-$EEA0` clears pages 0 & 2..7 (skips page 1; saves/restores `$07FE/$07FF`) | **cleared** | `reset_profiles` entry `cold_reset` (`clears: elevator.*`, scratch, etc.) |
| P2 soft-reset combo | NMI `$D4D8 $0D==$F0 → JMP $EE20` | **cleared** | `reset_profiles` entry `soft_reset` (same clear set); button mapping unresolved |
| P3 in-game death/respawn | `$AA` 1..`$7F`→`$80`→`$8162`: restore checkpoint, `$F3=0`, `$D365 DEC $94`, `$80F8`, `JMP $84CF` | **preserved** | `reset_profiles` entry `death_respawn`: preserves `elevator.*` and `$03C7-$03C9`; clears scratch; `runtime_verified:false` |
| P4 game over → title/new game | `$94` underflow `$FF`; `$EFC1→$EEC0` → title/menu → `$8001` init → `$8444` | **preserved** statically | `reset_profiles` entry `game_over_new_game`: preserves `elevator.*`; `$8001` explicit clears listed; `runtime_verified:false` |
| P5 room change | `$8444 → $84C2-$84CC` (only `$03C7/$03C8/$03C9`, `$00FB/$00FC`) → `$84CF→$8782` | **preserved** | existing `exit_transition_check.room_change_reset`; `CAPTURE_CONFIRMED` (D3 6163→7015→7299) |

Write scan: only handler 31 (`$BAEA-$BAF3`) and indexed handler 3 `STA $0733,X` (`$A030`; no record targets 5–8) write the flag window; no other page-7 bulk clear found. Record 12 ("Grand Dizzy's elevator key") uses handler 3 with `special_flag_index=2` → entry 2 room 0x0B `$0735`; unrelated to mine flags (Phase 13 resolved anomaly). `SFX 3` during lift ride (`$82CF`) remains supplementary/undecoded (§16).

**IR representation:** resolve from draft: `elevator.room2d_lift_enabled` (`$0738`), `elevator.room2e_lift_enabled` (`$0739`), `elevator.room2f_lift_enabled` (`$073A`), `elevator.room2f_far_lift_enabled` (`$073B`), `script.lift.pos_y/mode/overlap`; `vertical_lift_object.lift.flag_vars` 9-entry list (indices 0–4 remain `script.special_flag_00..04`; 5–8 = elevator flags). Add `.runtime_verified=false` persistence metadata in `reset_profiles` and `unresolved` entries for P3/P4. `game_over_new_game` profile must list `$8001` clears (e.g., `$9A=0`, `$0732=0`, `$0728=0`, `$073C=0`, `$0731=0`, `$94=2` (+3 condition), `$03CC=0`, `$03C6=1`, `$03D3=0`, `$03D6=0`, `$03D0=0`, `$0585=0`, `$0746=0`, etc. — Stage C must transcribe the full `$8001-$812F` clear list with ROM provenance) and preserve `$0738-$073B`.

### 6.7 Item-use and inventory queue

**Dispatch `$8BC0-$8C2C` (bank 0) — entry from `$8AA4`:**
- `$8AA4` runs first every frame (post-script step 14): timers `$95..$98` (slot 0..3) increment; at 25 (`0x19`) reset to 0; for X=3..0 (X=3 only resets its timer), for X=2..0 shift slot X to X+1 (`$0592/X→$0593/X`, `$0596/X→$0597/X`), clear old slot, and if `$0598,X == 0` set timer X+1 = 1 (`STA $96,X`; for X=2 the tested byte is the guard `$059A`, for X=1 it is `$0599`, for X=0 it is `$0598`). `$F2 = $95|$96|$97`.
- If `$A5 != $11`: if `$BF!=0 || $A5!=0 || $F2!=0` return; if `$0D & $40` (B) → `A=$10`, `JMP $D0C8` (request state `$10`).
- If `$A5 == $11`: if `$A9 != 0 || $F2 != 0` return; `JSR $A54D`, `$944A`, `$A199` (all must be nonzero) → `$34=0`; `JSR $F2BC`; `JMP $8BC0`.
- `$8BC0`: active record `$0599` (`queue.b3`) == 0 → return (no SFX/timers/display). Else SFX 12 (`$F98D(0x0C)`); `JSR $F8B5` sets `$1C/$1D = $05CD + 5r` (compact RAM record copy) and `$1E/$1F = $F599 + 10r` (full ROM record); display slot offset `X = 5 * $0595` stored in `$0721`; set `$95=$96=$97=$98=1`, `$F2=1`; write thrown-item display record at `$059B+X`: room `$93`, player world x−8 (16-bit at `$9C/$9D`), player screen y−0x11, record id; then `LDY #6; LDA ($1E),Y` reads ROM record byte 6 (handler index `h`), `ASL A; TAX`, loads `$22/$23` from `$8C3D,X`/`$8C3E,X`, `JMP ($0022)`. The dispatch table occupies **32 entries**: 64 bytes at `$8C3D-$8C7C` (indices 0–31).
- **Table-bound correction:** bytes at `$8C7D+` are code, not pointers (`$8C7D: 4C B8 EF JMP $EFB8` is the room-script return trampoline; `$8C80` is the handler-1 prologue `A9 D4 LDA #$D4`). The Phase 13 constant `ITEM_USE_JUMP_TABLE_COUNT = 40` / “40-entry jump table” is an over-read from `$8C3D` past the table end; indices 32–39 are not dispatch targets. All 64 T13 records were extracted from ROM `$F599` stride 10: their handler byte 6 values span 0..31 (max 31), so no dispatch can index beyond offset 62. The exhaustive classification of indices 0–39 is below.
- **Consumption:** any dispatched use (any handler, hit or miss, including handler 0 no-op) sets `$95=$96=$97=$98=1` and `$F2=1` before the handler jump; `$8AA4` increments each active timer and at 25 (`0x19`) resets timer X and shifts slot X→X+1 for X=2,1,0 in the same pass (X=2 overwrites slot 3 / the active item with slot 2; X=1 moves slot 1→2; X=0 moves slot 0→1), restarting timer X+1 only when `$0598,X == 0`. Result: the active item is consumed after ~24 increments regardless of handler outcome; `$8C30` (display-slot clear) is handler-specific (`$0721` slot: zero `$059D,X` and compact record byte 3). Capture anchors: D3 record 7 (rope, handler 4 no-op) dispatch/consumption frames 4844–4968; D3 record 2 (wrench, handler 31) dispatch at 6163 → consumed at 6187; failed hitbox use still consumed the item (`d3_probe5`; D3-invalid attempt was pre-empted by a same-frame pickup).
- **Required preconditions/guards** proven statically: `$A5==$11`, `$A9==0`, `$F2==0`; entry gates `$A54D/$944A/$A199`; failure/consumption capture: D3-invalid & `d3_probe5` (failed hitbox use consumed item, flags 0).

**Exhaustive classification of item-use dispatch indices 0–39 (normative).**

Basis and conventions:
- Dispatch reads the handler index from **ROM T13 record byte 6** (`$F599 + 10*r + 6`); `$F8B5` also prepares `$1C/$1D = $05CD + 5r` (compact RAM copy). `$8C1C-$8C2C`: `LDY #$06; LDA ($1E),Y; ASL A; TAX; LDA $8C3D,X; STA $22; LDA $8C3E,X; STA $23; JMP ($0022)`.
- The pointer table at `$8C3D` has **32 entries** (`$8C3D-$8C7C`); every handler target is in bank 0 (`$8000-$BFFF`). All 64 ROM T13 records have handler byte 6 in 0..31; indices 0–31 are each referenced by at least one record (0: 18 records; 1: 8; 2: 3; 3: 5; 19: 2; 22: 2; all other indices one record each). Indices 32–39 are not table entries (see rows 32–39).
- Shared helpers referenced below (decoded): `$F84C(center_x=$20/$21, center_y=A, half_x=X, half_y=Y)` and `$F81A(trigger_x=$20/$21, trigger_y=A; fixed half 9, y-extent 26)` return carry = overlap; `$D3F4(A,Y)` adds A to decimal score digit Y (Y=3 units, 2 tens, 1 hundreds, 0 thousands; `(1,2)`=+10, `(2,3)`=+2, `(5,3)`=+5); `$9754(A=tile, X, Y)` enqueues a dynamic tile/PPU update; `$8C30` clears display slot `$0721`; `$D0C8(A)` requests animation state; `$F01C(A)` song/effect request; `$F98D(A)` SFX; `$F8B5` record-pointer helper. All handler semantics below are `ROM` static decode (bank 0 disassembly; no runtime claim beyond the status column).
- **Classification totals (40 indices, each exactly once):** DECODED = **30** (indices 1, 2, 3, 5–31); ALIAS = **0**; STUB = **2** (indices 0, 4); UNUSED = **8** (indices 32–39); UNRESOLVED = **0**. Total 40.
- Runtime status: **Confirmed** = natural capture D1/D2/D3 exercised the handler through dispatch and its effect is observable; **Not confirmed** = static decode only (no natural-capture dispatch in D1–D3); **Not applicable** = no runtime effect or not a table entry.

| Index | Handler address (bank) | Classification | Item association (T13 record: item) | Semantics / reason | Evidence | Runtime status |
|---:|---|---|---|---|---|---|
| 0 | `$8C2F` (bank 0) | STUB | recs 0,1 (NOTHING/dummy); 20 aqua lung, 21 flippers, 22–27 NOTHING, 31 empty tin bucket, 37 crossbow, 43 umbrella, 44 trampoline, 48/49 dragon eggs, 54 dry straw, 55 medicine recipe | `RTS`; no handler action. Dispatch common effects only; item still consumed by queue timers | ROM bank0 `$8C2F`; T13 byte6=0 for listed records | Not applicable (RTS stub; no capture dispatch of handler 0) |
| 1 | `$8C80` (bank 0) | DECODED | 9 Dizzy's door key; 13 Dozy's, 14 Dora's, 15 Dylan's, 16 Grand Dizzy's, 17 Denzil's, 18 Daisy's door keys; 62 Zak's portcullis winch handle | Room-guarded scripted door/transition handler: entry = `$A5D4 + 13*(record byte9+1)`; requires entry[3]==room; `F81A(trigger_x=entry[0..1], trigger_y=entry[2])`; hit: `$8C30`; sets visited byte `$073D + record byte9 = 1`; two `$9754` updates (tile=entry[11], X=entry[9], Y=entry[10]) then (tile=entry[12], X=entry[9], Y=entry[10]+1); `D3F4(2,3)`=+2. Remaining table bytes 4–8 belong to the scene-transition layout and are not read by this handler | ROM bank0 `$8C80-$8CF1`; table `$A5D4` stride 13; helpers `$F81A,$9754,$D3F4,$8C30` | Confirmed (D1/D2/D3 frames 1302 pickup and 1499 use of rec 9 in room 0: `$073D`=1, units digit 212→214, consumed at 1499) |
| 2 | `$8CF2` (bank 0) | DECODED | 4 empty medicine bottle; 5 red/white mushroom; 6 magical star plant | Room 0x05; `F84C(590,112,16,10)`; hit: `$C0=$0721`, `$BF=$20`, `$C3/$C4=$8D3F` animation vector, `$C5/$C6=record ptr`, `D3F4(5,3)`=+5, SFX 6 | ROM bank0 `$8CF2-$8D30` | Not confirmed |
| 3 | `$9FF0` (bank 0) | DECODED | 10 Dylan's elevator key; 11 Denzil's; 12 Grand Dizzy's; 34 skull-motif key; 59 ground elevator key | Lift-table handler: pointer `$9DA0`, entry = `$9DA0 + 6*(record byte9+1)` = lift table `$9DA6 + 6*byte9`; requires entry[0]==room; `$20/$21=entry[1..2]` (world_x), A=`$03C7` (lift y), `F81A`; hit: `$8C30`, `$0733 + record byte9 = 1`, `D3F4(1,2)`=+10. Rec 12 byte9=2 → lift entry 2 room 0x0B, flag `$0735` (not mine flags) | ROM bank0 `$9FF0-$A03A`; lift table `$9DA6` stride 6; helpers `$F81A,$D3F4,$8C30` | Not confirmed |
| 4 | `$A1FC` (bank 0) | STUB | 7 long length of tough rope | Effective no-op via dispatch guard: `LDA $95; BEQ $A209; RTS`. Dispatch `$8BDB` writes `$95=1` immediately before `JMP ($0022)`, so every item-use dispatch returns at `$A208`. No other call sites exist (`JSR/JMP $A1FC` absent; only jump-table pointer at `$8C45`). The table-driven body at `$A209-$A28A` (table `$A1AB`, 10-byte entries, `$FF` terminator) is unreachable from dispatch | ROM bank0 `$A1FC-$A28A`; dispatch `$8BDB-$8BE5`, `$8C1C-$8C2C`; byte scan no other references | Not applicable (effective no-op; D3 frames 4844–4968 show rec 7 dispatched and consumed with no effect; body never executed) |
| 5 | `$8DD2` (bank 0) | DECODED | 8 one-ton weight | Room 0x09 and `$03C3==0`; `F81A($039A=922, $A0=160)`; hit: writes display slot `$059B+X=$93`, `$059C+X=$03`, `$059D+X=$9B` and compact record bytes 1–3; `INC $03C3`; uses `$03C4` (set to `$C8` if zero) to select the `$9754` queue position — sets `$C7=0`, redirects/advances `$C8` (newly initialised `$03C4` → `$C8+1`, otherwise restore) around `$9754(tile=$B5, X=$1C, Y=4)`. No score/SFX | ROM bank0 `$8DD2-$8E2E` | Not confirmed |
| 6 | `$96AA` (bank 0) | DECODED | 19 bridgebuilder's sharp axe | Room 0x11; `F84C(870,100,16,30)`; hit: `$8C30`; `$9754(tile=$89,X=$1A,Y=3)`, `$9754(tile=$88,X=$1B,Y=3)`; `$0728=1`; `D3F4(1,2)`=+10 | ROM bank0 `$96AA-$96E4` | Not confirmed |
| 7 | `$9080` (bank 0) | DECODED | 29 magic green bean | Room 0x18; `F84C(1450,80,20,16)`; hit: `$8C30`; three `$9754` updates: tile `$9C` X=`$2D` Y=2, tile `$9A` X=`$2D` Y=1, tile `$9B` X=`$2D` Y=0; `D3F4(1,2)`=+10 | ROM bank0 `$9080-$90BE` | Not confirmed |
| 8 | `$9B31` (bank 0) | DECODED | 30 large bag of salt | Room 0x18; primary `F84C(806,80,16,10)` → `$C1=1`; else `F81A($03A4=932,$50=80)` → `$C1=$FF`; hit: `$C0=$0721`, `$BF=$48`, `$C3/$C4=$9B9B` animation vector, `$C5/$C6=record ptr`, `D3F4(1,2)`=+10, SFX 6 | ROM bank0 `$9B31-$9B84` | Not confirmed |
| 9 | `$A774` (bank 0) | DECODED | 33 tasty-looking cooked chicken | Room 0x13; guards `$F9==0`, `$FC!=$FF`, world_x in `[0x0375=885, 0x04CB=1227)`; pass: `$C0=$0721`, `$BF=$B9`, `$C3/$C4=$C8A7`, `$C5/$C6=record ptr`, `D3F4(1,2)`=+10, `INC $F9`, `$C1=$FC`, SFX 6. No `$F84C/$F81A` hitbox | ROM bank0 `$A774-$A7C7` | Not confirmed |
| 10 | `$90BF` (bank 0) | DECODED | 35 empty treasure chest | Room 0x12; `F84C(2994,80,16,10)`; hit: `$8C30`; `$0727=1`; `D3F4(1,2)`=+10; `$9754(tile=$5A,X=$5D,Y=2)` | ROM bank0 `$90BF-$90EF` | Not confirmed |
| 11 | `$90F0` (bank 0) | DECODED | 36 Dora turned into a frog | Room 0x0F; `F84C(464,176,20,10)`; hit: `$8C30`; `$0724=1`; `$F01C(2)`; `D3F4(1,2)`=+10; scans display slots for record `$25` → display Y `$059D+X=$A0`, compact `$0689=$A0`; `D0C8($11)`; `INC $A9` | ROM bank0 `$90F0-$913E` | Not confirmed |
| 12 | `$94BE` (bank 0) | DECODED | 38 very strong crowbar | Room 0x1B; `F84C(712,64,28,10)`; hit: `$8C30`; `$9754(tile=$B6,X=$16,Y=2)`, `$9754(tile=$B5,X=$17,Y=1)`, `$9754(tile=$01,X=$16,Y=1)`. No score/SFX | ROM bank0 `$94BE-$94FC` | Not confirmed |
| 13 | `$95B1` (bank 0) | DECODED | 39 thick Persian rug | Room 0x23; `F84C(1000,144,24,10)`; hit: `$8C30`; `$073C=1`; `D3F4(1,2)`=+10 | ROM bank0 `$95B1-$95D9` | Not confirmed |
| 14 | `$913F` (bank 0) | DECODED | 3 full bottle of medicine | Room 0x05; `F84C(100,176,50,10)`; hit: `$8C30`; `$072E=1`; `$F01C(7)`; `D3F4(1,2)`=+10; scans display slots for record `$30` → display Y `$059D+X=$9F`, compact `$06C0=$9F`; `D0C8($11)`; `INC $A9` | ROM bank0 `$913F-$918E` | Not confirmed |
| 15 | `$8E44` (bank 0) | DECODED | 40 portcullis winch wheel | Room 0x1D and `$0722==0`; `F84C(1730,144,16,16)`; hit: `$8C30`; `$0723=$C8` (current `$9754` queue cursor); `INC $0722`; `D3F4(1,2)`=+10 | ROM bank0 `$8E44-$8E74` | Not confirmed |
| 16 | `$9011` (bank 0) | DECODED | 41 complete D.I.Y. rope bridge kit | Room 0x17; `F84C(1172,96,16,10)`; hit: `$8C30`; loop three `$9754` updates tiles `$4D,$4E,$4F` at X=`$25,$26,$27`, Y=3; `D3F4(1,2)`=+10 | ROM bank0 `$9011-$904C` | Not confirmed |
| 17 | `$904D` (bank 0) | DECODED | 42 gravedigger's muddy spade | Room 0x17; `F84C(1220,176,20,10)`; hit: `$8C30`; `D3F4(1,2)`=+10; `$9754(tile=$07,X=$25,Y=5)`; `$9754(tile=$08,X=$26,Y=5)` | ROM bank0 `$904D-$907F` | Not confirmed |
| 18 | `$94FD` (bank 0) | DECODED | 45 heavy-duty rustproof pickaxe | Room 0x16; `F84C(1552,176,20,10)`; hit: `$8C30`; `$F8=1`; `$9754(tile=$3C,X=$30,Y=5)`; `D3F4(1,2)`=+10 | ROM bank0 `$94FD-$952D` | Not confirmed |
| 19 | `$918F` (bank 0) | DECODED | 46 incredibly small pygmy cow; 47 large gold coin | Room 0x1D and `$0725==0`; `F84C(946,128,30,10)`; hit: `$8C30`; `$0725=1`; `D3F4(1,2)`=+10; scans display slots for record `$1D` → display Y `$059D+X=$68`; `$BF=$3C`, `$C0=X`, `$C3/$C4=$F591`, `$C5/$C6=record ptr`, SFX 6 | ROM bank0 `$918F-$91F4` | Not confirmed |
| 20 | `$93DD` (bank 0) | DECODED | 50 small animal cage | Rooms 0x0D or 0x0E (`room+$F3 < 2`); uses ambient position `$0581/$0582` word as center_x and `$0583` as center_y, `F84C(...,half_x=10,half_y=25)`; hit: `$8C30`; `$0585=1`; `D3F4(1,2)`=+10; SFX 6; scans slots for record `$33` or `$34`; writes display slot/compact record with player world_x (`$9C/$9D`) and screen_y−0x10 (`$A3+$F0`) via `$F8B5` | ROM bank0 `$93DD-$9449` | Not confirmed |
| 21 | `$921E` (bank 0) | DECODED | 53 dry match | Requires `$06DB == room`; `F84C(center_x=$06DC/$06DD, center_y=$06DE, half_x=20, half_y=20)`; hit: `$8C30`; scans display slots for record `$36`; sets `$C0=X`, `$0721=X`, `$C5/$C6=record ptr`, `$C1=$059D,X`, `$BF=$FF`, `$C3/$C4=$9274`. No score/SFX | ROM bank0 `$921E-$9273` | Not confirmed |
| 22 | `$AAA3` (bank 0) | DECODED | 51, 52 cage containing Pogie the Fluffle | Room 0x01; `F84C(210,176,40,40)`; hit: `$8C30`; `$F01C(9)`; `$0745=1`; `D3F4(1,2)`=+10; `D0C8($11)`; `INC $A9`; scans display slots for record `$2E` → display Y `$059D+X=$9F`, compact `$06B6=$9F` | ROM bank0 `$AAA3-$AAF1` | Not confirmed |
| 23 | `$ABC6` (bank 0) | DECODED | 57 solid gold Irish shamrock | Room 0x18; `F84C(1450,80,45,40)`; hit: `$C2=1` if world_x < `0x05AA` (1450) else 0; `$C0=$0721`, `$BF=$1F`, `$C3/$C4=$AC19`, `$C5/$C6=record ptr`; `D3F4(1,2)`=+10; SFX 6 | ROM bank0 `$ABC6-$AC18` | Not confirmed |
| 24 | `$9C49` (bank 0) | DECODED | 58 pair of brass cymbals | Always SFX 0 then SFX 8; if room 0x06 and `$0731==0`: `$0731=1`, `$F01C($0C)`, `D3F4(1,2)`=+10, scans display slots for record `$27` → display Y `$059D+X=$7F`, compact `$0693=$7F`, `D0C8($11)`, `INC $A9`. No hitbox/room guard on SFX. ROM placement of rec 58 is room 0x2D; guide placement conflict remains `UNRESOLVED` (non-blocking) | ROM bank0 `$9C49-$9C91` | Not confirmed (rec 58 not used in D1–D3) |
| 25 | `$9CF2` (bank 0) | DECODED | 61 sticks of dynamite | Room 0x2F; `F84C(1500,72,20,32)`; hit: `$8C30`; `$0732=1`; `D3F4(1,2)`=+10 | ROM bank0 `$9CF2-$9D1A` | Not confirmed |
| 26 | `$AC8F` (bank 0) | DECODED | 28 heavy bag of gold coins | Room 0x2B; `F84C(128,128,40,50)`; hit: `$C0=$0721`, `$BF=$24`, `$C3/$C4=$ACCE`, `$C5/$C6=record ptr`, `D3F4(1,2)`=+10, SFX 6 | ROM bank0 `$AC8F-$ACCD` | Not confirmed |
| 27 | `$AF64` (bank 0) | DECODED | 63 barrel of pirate's rum | Room 0x1F; `F84C(2884,64,80,50)`; hit: `$C2=1`, `$C0=$0721`, `$BF=$1F`, `$C3/$C4=$A7AF`, `$C5/$C6=record ptr`, `D3F4(1,2)`=+10, SFX 6 | ROM bank0 `$AF64-$AFA6` | Not confirmed |
| 28 | `$AD4F` (bank 0) | DECODED | 56 bottle of snappy weed killer | Unconditionally writes `$BF=$3F`, `$C0=$0721`, `$C3/$C4=$A7AD`, `$C5/$C6=record ptr`; then if room 0x0E: `F84C(1450,80,45,40)`; hit: `$C2=1` if world_x < `0x05AA` else 0; `$C0=$0721`; `D3F4(1,2)`=+10; SFX 6. (Slot fields are written even on room/hit miss) | ROM bank0 `$AD4F-$ADA6` | Not confirmed |
| 29 | `$AFF2` (bank 0) | DECODED | 60 large strong plank of wood | Room 0x0F; `F84C(1350,144,20,20)`; hit: `$8C30`; `D3F4(1,2)`=+10; four `$9754` updates: tile `$CF` X=`$2A` Y=4, tile `$D4` X=`$2B` Y=4, tile `$D0` X=`$2C` Y=4, tile `$D1` X=`$2D` Y=4 | ROM bank0 `$AFF2-$B035` | Not confirmed |
| 30 | `$B064` (bank 0) | DECODED | 32 bucket full of water | Room 0x24; `F84C(787,160,80,50)`; hit: `$C2=1`, `$C0=$0721`, `$BF=$23`, `$C3/$C4=$A7B0`, `$C5/$C6=record ptr`, `D3F4(1,2)`=+10, SFX 6 | ROM bank0 `$B064-$B0A6` | Not confirmed |
| 31 | `$BACC` (bank 0) | DECODED | 2 solid metal wrench | Room 0x2D; `F84C(1017,160,24,10)`; hit: `$8C30`; `$0738=$0739=$073A=$073B=1`; `D3F4(1,2)`=+10 | ROM bank0 `$BACC-$BAFB` | Confirmed (D2 frame 4844 pickup rec 2; D3 frames 6162–6187: dispatch/hit in room 0x2D at 6163, flags 0→1, `$03E4` 212→213, consumed at 6187; failed-hitbox probe `d3_probe5` flags 0 and item consumed) |
| 32 | none (not a table entry; byte offset `$8C7D` = `4C B8` → would-be `$B84C`) | UNUSED | none (no T13 record has handler index 32–39) | Not a dispatch target: `$8C7D` is `JMP $EFB8` (room-script return trampoline); reading `$8C3D+64` consumes code bytes. Unreachable: all 64 records' handler byte is 0–31 | ROM bytes `$8C3D-$8C8C`; dispatch `$8C1C-$8C2C`; T13 `$F599` stride 10 byte 6 (max 31) | Not applicable (not a table entry) |
| 33 | none (byte offset `$8C7F` = `EF A9` → would-be `$A9EF`) | UNUSED | none | Not a table entry (byte 2 of the `$8C7D` trampoline + handler-1 prologue); same unreachability proof | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 34 | none (byte offset `$8C81` = `D4 85` → would-be `$85D4`) | UNUSED | none | Not a table entry (handler-1 prologue bytes at `$8C80+`); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 35 | none (byte offset `$8C83` = `22 A9` → would-be `$A922`) | UNUSED | none | Not a table entry (handler-1 prologue); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 36 | none (byte offset `$8C85` = `A5 85` → would-be `$85A5`) | UNUSED | none | Not a table entry (handler-1 prologue); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 37 | none (byte offset `$8C87` = `23 A0` → would-be `$A023`) | UNUSED | none | Not a table entry (handler-1 prologue); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 38 | none (byte offset `$8C89` = `09 B1` → would-be `$B109`) | UNUSED | none | Not a table entry (handler-1 prologue); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |
| 39 | none (byte offset `$8C8B` = `1E AA` → would-be `$AA1E`) | UNUSED | none | Not a table entry (handler-1 prologue); unreachable | ROM bytes `$8C7D-$8C8C`; T13 byte6 max 31 | Not applicable (not a table entry) |

**Classification reconciliation:** DECODED 30 + ALIAS 0 + STUB 2 + UNUSED 8 + UNRESOLVED 0 = 40; each index 0–39 appears exactly once. No handler entry is classified ALIAS because all 32 in-table targets are distinct addresses and no handler tail-jumps to another in-table handler target.

`item_use_rule` variants after v0.13 refinement (descriptor family covers all 32 in-table indices):
- keep `hitbox_room_action` (handlers 6, 13, 18, 25, 31 general form): add `handler_index` (u8), `handler_cpu`, `clear_display_slot` (bool), `deferred_tile_updates` (array of `{tile,x,y}`), `set_vars` (existing), `score_add/digits`, `sfx_id/resource` (dispatch vs handler SFX), `evidence`;
- keep original scripted transition variant (equivalent to handler 1's transition-table semantics; record 9 modelled by the accepted v0.12 rule) and `room_table_item_handler` (handler 3);
- add explicit handler descriptor variants/kinds for the remaining statically decoded handlers: `noop_handler` (0), `door_transition_handler` (1 if enumerated separately), `room_animation_effect` (2, 8, 23, 26, 27, 28, 30: optional room guard + optional hitbox + animation-slot writes `$C0/$BF/$C3/$C4/$C5/$C6`/`$C1`/`$C2` + score/SFX), `scripted_room_gate` (5: room + `$03C3` guard + `$9754` + slot/compact writes), `sliding_tile_effect` (7, 10, 12, 16, 17, 29: room guard + `$F84C` + `$9754` tile list + optional score), `flag_room_action` (13, 15, 18, 25, 31 and variants — `set_vars`/score/SFX), `slot_scan_handler` (11, 14, 19, 20, 21, 22, 24: room guard + hitbox/world_x + display-slot scan + optional `D0C8`/`$A9` increment), `world_x_flag_handler` (9: room guard + `$F9/$FC`/world_x-range + slot setup + `INC $F9` + SFX 6);
- `undecoded_handler` retained only as a defensive schema variant; **0 of the 32 table entries use it** after this exhaustive classification (no entry is UNRESOLVED).

**IR instruction changes (`item_use_attempt`):** add optional fields: `handler_table` (resource ref to 64-byte record→handler map `table.t13_item_handler_by_record`, derived from T13 ROM table `$F599` stride 10 byte 6), `handler_rules`/`handler_descriptors` (resource/id to handler descriptor array covering indices 0–31), `queue_b3_var`/`active_record_var` (existing `inventory_record_var`), `display_slot_offset_var` (`$0721`), `queue_a3_var` (`$0595`), `display_clear_vars` (`$059D` etc. or display slot record), `dispatch_sfx_id/resource`, `dispatch_timers_vars`, `dispatch_f2_var`, `result_var`. Semantics: active record == 0 → return 0; else dispatch common effects (SFX12, timers=1, F2=1, display slot offset = 5×queue_a3, store room/world_x−8/screen_y−0x11/record), select handler by `handler_table[record]` (0..31), run the matching handler descriptor (room guard, hitbox/world_x check, effects; handler 0 RTS-style no-op; handler 4 effective no-op via dispatch timer guard); return 1 if dispatch occurred (even on handler miss — consumption is via timers), emit `item.dispatch`, `item.handler_result` (hit/miss/guarded), `item.display_slot_cleared` (when `$8C30`), `item.used` as legacy-compatible summary event. Legacy path (no `handler_table`) keeps exact v0.12 behavior.

### 6.8 State transitions to encode (summary)

1. **Frame phase:** `loading` (0/1) + `exit_resume` + `nmi_skip` gating (§3.1).
2. **Player mode / life:** `$AA=0 → 1` on meter saturation (`$F328`); `$AA` increments while `$A5∈{7,9}`; `$AA==$80` → respawn (`$94` dec, `$AA` reset 0 via `$80F8`, room reload); `$94==$FF` → game over.
3. **Lift:** mode transitions `$80/0/1/$FF/2/$FE` per `elevator_state_model.json`; flags only written by handler 31; room change resets state bytes not flags.
4. **`$B43F`:** stage 1..`$1E` with transient `$1F`; `$0523` 0→1..4→0 when `$0522 >= $C0`; `$0524` 4→0 every 4th frame; `$0525` 0→`$0F`→decrement; `$0526` latch 0→1 at world_x ≥ `$0670`; `$0527` XOR completion.
5. **Bridge `$0728`:** 0 → 1 (axe handler) → increment by `$95DA` capped `$10`.
6. **Dynamite `$0732`:** 0 → 1 (dynamite handler 25) → trigger to 2 → increment 2..`$16` → at `$16` queue `$9754`, reset 0.
7. **Cart `$BF/$C0`:** trigger sets `$BF=$68,$C0=$31`, state `$1D`; ride decrements `$BF`; `<4` screen_y=1; release path; exit record threshold 200 → stub 0x7D.
8. **Item queue:** timers 0→25→0, slot shift/consumption; `$F2` aggregate; dispatch sets timers=1/F2=1/display slot; active item consumed after 24 frames.
9. **Visited/secret flags:** `$0774-$0793` init `$FF` at new game; T02 h2/h3/h12 toggle visited bits; hidden secrets toggle `$074F-$0756`; `$0738-$073B` persistence matrix §6.6.

---

## 7. Proposed schema changes (v0.13.0)

All changes are additive/optional except the version gate and enum-token supersessions listed in §2. Both schema copies (`src/game_ir/schema/game-ir.schema.json`, `docs/game-ir/game-ir.schema.json`) must be byte-identical after Stage C (automated equality check).

### 7.1 Document-level and extension keys

- `$id`: `https://rom-inspector.local/schemas/game-ir/0.13.0/game-ir.schema.json`; `title` update optional.
- Add optional top-level property `reset_profiles` (array of `reset_profile`, §7.2 R1).
- Document extension contract (loader): v0.13.x requires `extensions.phase14`, `extensions.phase12`, `extensions.phase11`, `audio.driver`; `extensions.phase14` must contain:
  - `approved_v0_13_generation`: `"phase14"`,
  - `scenes_added`: `["room_11","room_2d","room_2e","room_2f"]`,
  - `new_handler_kinds`: list of the added handler kinds,
  - `elevator_state_model` (the rename map and table entry indices),
  - `item_use_handlers_added`, `item_use_handler_table_ref`,
  - `persistence_summary`, `runtime_verification_summary` (map behaviour → `CAPTURE_CONFIRMED` / `STATIC_ONLY`),
  - `world_graph_ref`, `chr_timeline_ref`, `phase13_static_evidence_refs`, `phase14_evidence_refs`,
  - `preserved_versions`: `["0.8.0","0.9.0","0.10.0","0.11.0","0.12.0"]`.
  `extensions.phase13` remains schema-valid on 0.13.x as optional lineage metadata but is not required and is ignored for gating. `extensions.phase14` on non-0.13.x is rejected.

### 7.2 New and modified `$defs`

| ID | Change | Definition (key fields) |
|---|---|---|
| `reset_profile` (new) | new | object `{id, profile_kind: enum[cold_reset, soft_reset, death_respawn, game_over_new_game, room_change], cleared_vars: [var ids], preserved_vars: [var ids], cleared_memory_notes, evidence: evidence_list, runtime_verified: bool, runtime_evidence_refs: [string]}`; loader validates all vars exist and no var is in both lists; `profile_kind` unique |
| `metasprite_descriptors_resource` (new resource array item) | new | `{id, path, format: const "game_ir_metasprite_descriptors_v1", table_cpu, descriptor_count, sha256, byte_length, evidence, notes}`; `resources.metasprite_descriptors` optional array |
| `metasprite_descriptor` (new, in resources file schema `RESOURCE_FORMATS.md`): | new format | `{index, index_hex, pointer, subdescriptors: [{flags, attr, v_flip, h_flip, has_xy_offset, compact_tile_base|null, compact_2x2|null, columns, rows, x_step, y_step, x_offset, y_offset, first_sprite_offset_px, tiles_row_major: [u8], tile_source, shape_pointer|null}], total_sprites, stream_bytes}` |
| `variable` | extend optional props | add `scope`: enum `["room","scene","global"]`; `persistence`: enum `["session","room","reset_cleared","reset_preserved"]`; `runtime_verified`: bool; keep strict `additionalProperties:false`; existing docs unaffected |
| `tilemap_resource` | extend optional props | `collision_rule`: const `"tile_group_aux_mask"`; `collision_formula`: string; `aux_table_ref`, `tile_group_table_ref`, `collision_mask_table_ref`: string (table resource ids); loader validates refs |
| `scene.load` (`scene_load` def) | extend optional props | `room_entry_init`: `{scratch_vars: 24 var ids (min/max 24), decor_state_var, decor_state_value, submode_var, popup_var}`; `skip_room_change_reset`: bool (default false; for respawn reload) |
| `instr_room_entry_init` (new op) | new instruction | `{op, scratch_vars (24 ids), decor_state_var, decor_state_value, submode_var, popup_var}` — zeroes 24 bytes, sets `$B1`, `$AE`, `$076F` per `$8782/$84D4` |
| `instr_camera_sync` (new op) | new instruction | `{op, ring_col_var, map_col_var, fine_var, left_x_var, left_x_hi_var}` |
| `instr_fc11_tick` (new op) | new instruction | `{op, script_mode_var, popup_var, frame_var, cursor_var, popup_tile_var, popup_x_var, popup_y_var, popup_step_var, popup_value_var, pattern_table, digit_mask_table_ref, wrap_value, shift, max_stride, digit_thresholds, row_count, col_count, attr_base, cursor_limit_rule, emit_event}` |
| `instr_metasprite_draw` (new op) | new instruction | `{op, descriptor_table, descriptor_index (value), world_x (u16 value)|x_var+x_hi_var, camera_left_var, camera_left_hi_var, y (value), mirror_x (value), cursor_var, pattern_table, result_sprites_var?, result_cursor_delta_var?, emit_event?}` |
| `instr_ppu_tile_update_enqueue` (new op) | new instruction | `{op, tile (value), x (u8 value), y (u8 value), queue_count_var, emit_event?}` |
| `instr_ppu_tile_queue_tick` (new op) | new instruction | `{op, queue_count_var, consumed_count_var, emit_event?}` |
| `instr_vblank_wait_tick` (new op) | new instruction | `{op, popup_var, cooldown_var, cooldown_value, enable_cooldown_write: bool (default false), emit_event?}` |
| `instr_death_respawn_tick` (new op) | new instruction | fields as §6.5 (mode/grounded/anim/checkpoint/meter/life/room/reset_vars/preserve_vars/procs/events) |
| `instr_item_use_attempt` | extend optional props | `handler_table`, `handler_rules` resource ids; `display_slot_offset_var`, `queue_a3_var`, `display_clear_vars`; `legacy_unmatched_semantics` (bool default false). When `handler_table` absent → exact v0.12 path |
| `instr_t02_handlers_tick` | extend optional props | `score_var`, `score_digits`, `last_sfx_var` (draft; make required when room uses h9/h12 — loader per-kind check) |
| `t02_handler` variants | refine | `oscillating_bonus_object`: add `cursor_var`, `visibility_rule` constants; `wandering_hazard_object`: add `cursor_var`; `horizontal_moving_platform`: add `cursor_var`; `visited_bonus_pickup`: add `cursor_var`; keep strict `additionalProperties:false` |
| `t02_init_handler` | extend optional | `target_vars`: array of var ids (optional; if present, engine writes init bytes to these vars instead of the procedure-level `state_byte_vars` list; legacy list path unchanged) |
| `room_script_entry.kind` enum | add/refine | add `control_machine_draw`, `bank8_scratch_particles`, `bonus_entity_group_room11`, `bonus_entity_group_room2f`, `dragon_egg_lair_effect`; keep existing tokens (`bank8_presentation`, `presentation_only`, `unmodeled_script_handler` retained for non-target/legacy docs) |
| `instr_room_scripts_tick` | extend optional sub-configs | `b9fa_scratch_particles`: `{scratch_vars(24), decor_state_var, flag_03c5_var, player_screen_y_var, player_mode_var, rng_vars, rng_result_var, cursor_var, frame_var, meter, spawn_constants…}`; `b252_bonus_group`: `{scratch_vars(24), player_world_x_var, player_screen_y_var, left_x_var, left_x_hi_var, anim_state_var, fall_counter_var, meter, rng_vars, rng_result_var, cursor_var, frame_var, constants…}`; `b129_bonus_group`: same shape with `rng` spawn constants; `dragon_egg_lair`: §6.3 bindings + tables; `control_machine_draw`: `{flag_var, world_x_hi_var, cursor_var, frame_var, tile_low, tile_high, attr_base}`; refine `bridge_animation` (add `cursor_var`, `left_x_var`, `left_x_hi_var`, `tile`, `world_x_base`), `mine_cart_trigger` (add `player_anim_state_var`, `grounded_var`, `air_frames_var`, `cursor_var`, `metasprite_descriptor_table`, `metasprite_descriptor_index`, `metasprite_world_x`, `metasprite_y`), `dynamite_blast_sequence` (add `cursor_var`, `metasprite_*`, `d7dd_*`, `deferred_tile_updates`) |
| `item_use_rule` variants | refine/add | extend `hitbox_room_action`: `handler_index`, `handler_cpu`, `clear_display_slot`, `deferred_tile_updates`; new variants/descriptors per §6.7: `noop_handler` (0), `door_transition_handler` (1), `room_animation_effect` (2/8/23/26/27/28/30), `scripted_room_gate` (5), `sliding_tile_effect` (7/10/12/16/17/29), `flag_room_action` (13/15/18/25/31), `slot_scan_handler` (11/14/19/20/21/22/24), `world_x_flag_handler` (9); `undecoded_handler` retained as defensive variant only (0 entries use it; all 32 table indices classified) |
| `item_use_handler_table` (new resource/extension item) | new | `{id, format: "game_ir_t13_handler_map_v1", path, record_count: 64, handler_table_cpu: "$F599", handler_record_stride: 10, handler_byte_offset: 6, handler_jump_table_cpu: "$8C3D", entry_count: 32, evidence}` — `entry_count` corrected from 40 to 32 (table `$8C3D-$8C7C`); `table.t13_item_handler_by_record` is the 64-byte handler-index map derived from `$F599 + 10r + 6` |
| `family`/`events` — no schema change | — | Events are emitted through the existing `emit`/domain instructions; event catalogue documented in `SEMANTICS.md` (§10) |
| `sprites`/rendering | extend optional | new sprite sources if Stage C renders target rooms: `metasprite_draw_instance` (optional; renderer may derive from emitted events + descriptors); not required for gameplay differential; document in §7.4 |

### 7.3 Loader semantic validation additions (Stage C)

1. Version gate: 0.13.x requires `extensions.phase14` + `extensions.phase12` + `extensions.phase11` + `audio.driver`; `extensions.phase14` only on 0.13.x; `extensions.phase13` optional.
2. All new instruction fields are reference-validated (vars exist; resources exist; procedure names exist).
3. 0.13.x scenes: `room_script_stream` entry kind must be known; `unmodeled_script_handler` forbidden for target room ids 17/45/46/47 unless an `unresolved` item references its handler address (design requires none).
4. `scratch_vars` must contain exactly 24 unique u8 variables mapped to `$0517-$052E` in ascending order; `room_entry_init` required in `load` of every target scene.
5. `metasprite_draw.descriptor_table` resolves to a `metasprite_descriptors` resource; `descriptor_index` within count.
6. `item_use_attempt.handler_table` resolves; `handler_table` maps all 64 T13 record indices to handler 0–31; every in-table handler index 0–31 has exactly one handler descriptor (30 decoded + 2 stub/no-op; §6.7), no descriptor uses `undecoded_handler`, and the dispatch table is validated as 32 entries (`$8C3D-$8C7C`; `$8C7D+` code); `hitbox_room_action.handler_index` matches the record's handler byte for any rule whose `required_record_index` is listed.
7. `t02_init_handlers` `state_byte_vars`: for 0.13.x documents, length ≥ max init index+3 used and ordered by RAM address; `target_vars` (if present) length/bounds validated.
8. `reset_profiles`: unique `profile_kind`; vars exist; no overlap between cleared/preserved; `runtime_verified` must be boolean; require at least `cold_reset`, `death_respawn`, `game_over_new_game`, `room_change`, `soft_reset` for 0.13.x target docs.
9. No new validation error may fire for valid v0.8–v0.12 documents (regression test).

### 7.4 Engine implementation outline (generic, no IR-specific hacks)

- New ops: `room_entry_init`, `camera_sync`, `fc11_tick`, `metasprite_draw`, `ppu_tile_update_enqueue`, `ppu_tile_queue_tick`, `vblank_wait_tick`, `death_respawn_tick`.
- New/refined handler branches inside `t02_handlers_tick`, `room_scripts_tick`, `item_use_attempt`, with generic cursor helpers (`_d7dd_count`, `_d7bf_draw`, `_d63f_draw`, `_b9d8_draw`), shared scratch write/read through bound var ids.
- `apply_reset_profile(name)` runtime API for tests/scenarios (deterministic, no clock/randomness).
- Preserve v0.8–v0.12 behavior: new branches entered only when the corresponding new fields/kinds are present; v0.12 field shapes take legacy paths (e.g., `nmi_tick` is document data, `t02_init_handlers` legacy `state_byte_vars`, `item_use_attempt` without `handler_table`).
- Determinism: no unordered iteration; updated entities only in declared order; ephemeral vars excluded from state hash as today; state hash covers non-ephemeral vars only.

---

## 8. Variables (new / modified / renamed in the v0.13 document)

### 8.1 New variables (u8 unless noted)

| Variable id | RAM | init | Role / provenance |
|---|---|---|---|
| `scratch.0517` … `scratch.052E` (24) | `$0517-$052E` | 0 | Shared room scratch; cleared at every room entry `$8782`; layouts §4.2; evidence A3 |
| `script.flag_03c5` | `$03C5` | 0 | Gate/spawn flag read by `$B9FA` and `$F328` (`$03C5==$80` → inc `$03D9 & 7`); cleared by `$80F8`; evidence A3/ROM |
| `player.life_count` | `$0094` | 2 | Lives/death counter; `$8001` sets 2 (or 3 when `($0D&0xEF)==$22`); `$D365` DEC; `$FF` → game over; `hud.life_icons` remains semantic overlay; evidence `$8001/$D343/$D365`, A4 |
| `system.script_mode_8e` | `$008E` | 0 | Pause/runtime-script flag: gates NMI `$48`/`$DD49`/`$F374` and `$FC11`; 0 in D1–D3; writers non-target + Start toggle; evidence ROM `$D49D/$F209/$FC11`; `STATIC_ONLY` |
| `system.dialog_mode_9a` | `$009A` | 0 | Gates `$F374` meter tick; set by `$E129`/`$EEC0`, cleared by `$E184`/`$804A`; 0 in gameplay; evidence ROM `$F374`, `$8001`; `STATIC_ONLY/INFERENCE` |
| `secret.cooldown` | `$0590` | 0 | Hidden-secret scan cooldown (`$EF88` gate; `$CFC6` conditional write `$98`); unobserved write in D1; evidence `$EF88-$EF9C`, `$CFC6-$CFDA` |
| `secret.popup_tile` | `$058B` | 0 | Celebration tile id set at pickup (`$4F` at `$FBEE-$FBF0`); evidence ROM |
| `secret.popup_x` | `$00EF` | 0 | Celebration X anchor (`$A2+$F8` at pickup; `$B907-$B913` drift ±1 toward `$80`); evidence ROM |
| `secret.popup_y` | `$00F0` | 0 | Celebration Y anchor (`$A3+$EE`; `$B915-$B92B` step `$F1`); evidence ROM |
| `secret.popup_step` | `$00F1` | 0 | Celebration step (`$FF` if `$A3<$50` else `1` at pickup); evidence ROM |
| `secret.popup_value` | `$0770` | 0 | Celebration digit source (3 decimal planes in `$B93A-$B959`); evidence ROM/capture (247 in D1) |
| `progress.retry_counter_03d9` | `$03D9` | 0 | Incremented `&7` on saturation when `$03C5==$80` (`$F353-$F35B`); `STATIC_ONLY` |
| `queue.display_slot_offset` | `$0721` | 0 | `5 × queue.a3` display slot offset written at `$8C19`; used by `$8C30` clear and animation code; evidence `$8BC0-$8C3C` |
| `t02.state_04E5` … `t02.state_04F6` (18) | `$04E5-$04F6` | 0 | Canonical T02 RAM state cells (replace v0.12 per-room names in the v0.13 document; no aliases; bindings §6.1) |
| `ppu.tile_queue_count` (ephemeral) | — | 0 | Abstract pending `$9754` queue count (presentation only) |
| `ppu.tile_queue_consumed` (ephemeral) | — | 0 | Per-tick `$976C` consumed count (presentation only) |
| `tmp.*` additions as needed | — | 0 | Existing temp variables (`tmp.a/b/c/d/w`, `tmp.dir`, `tmp.step`, `tmp.speed`, `tmp.cond`, `tmp.result`, `tmp.rng`, …) reused; add `tmp.hi`, `tmp.lo`, `tmp.attr` if required by new ops (ephemeral) |

### 8.2 Kept/renamed from draft

- `elevator.room2d_lift_enabled` (`$0738`), `elevator.room2e_lift_enabled` (`$0739`), `elevator.room2f_lift_enabled` (`$073A`), `elevator.room2f_far_lift_enabled` (`$073B`), `script.decor_state_b1` (`$B1`, init `0xFA`), `script.lift.pos_y/mode/overlap` (`$03C7/$03C8/$03C9`), `player.control_invert` (`$03CB`), `mine.bridge_state` (`$0728`), `mine.dynamite_state` (`$0732`), `mine.cart_counter` (`$BF`), `mine.cart_screen_y` (`$C0`), `t13.record_02/05/12/19/49/57/58_active`, `script.flag_word5..9` — all verified against RAM mappings and Phase 13 evidence.
- `oam.cursor` (`$0015`) — KEEP; both v0.12 and v0.13 `nmi_tick` reset it to the literal `0x48` (72) per ROM `$DD49: LDX #$48; STX $15`; it is not coupled to `frame`.
- Existing v0.12 variables remain in the v0.13 document; T02 per-room state names are renamed to canonical cells only where necessary to avoid duplicate RAM mappings (documented as a v0.13-document refactor; v0.12 documents untouched). `t02.state_04f4..04f6` draft cells are absorbed into the canonical range.
- `hud.life_icons` remains a presentation overlay; add binding to `player.life_count` in the v0.13 rendering HUD overlay description (optional `count_var`).

---

## 9. Procedures (v0.13 document structure and obligations)

| Procedure | Change vs v0.12 document | Obligations / steps |
|---|---|---|
| `nmi_tick` | REFINE | **Sole owner of the gameplay frame counter** (§3.1.1): if `system.script_mode_8e == 0` AND `scene.loading == 0` AND `loader.exit_resume == 0`: `frame += 1` (exactly once per ordinary gameplay tick; no other procedure/instruction writes `frame`); if `system.script_mode_8e == 0`: `oam.cursor = 72` (literal `0x48`), `player.sprite_count = 0`, and if `system.dialog_mode_9a == 0` call `meter_tick`; `audio_deferred_song_tick` (+ `song_request_var`); `audio_driver_tick`; emit optional `oam.cursor_reset` event. Loading/exit-resume ticks still run `nmi_tick` subject to the top-level skip condition, but its frame increment is gated off |
| top-level `tick` | REFINE | order §3.1: conditional `nmi_tick` call (skipped only on `loader.exit_resume & loader.nmi_skip` or the loading audio-pause step); loading branch `scene_load_step`; exit-resume handling (`loader.exit_resume=0`, `loader.nmi_skip=0`); else `sample_input`, `scroll_follow`, `player_update` (**no `frame += 1` here** — `nmi_tick` already advanced it once); `if (frame & 1)==0: call fc11_tick`; `hidden_secrets`; `camera_sync`; `t02_dispatch`; `ambient_decor_tick`; `room_scripts`; `if (frame & 1)!=0: call fc11_tick`; `death/game_over_check` gating; `inventory_and_use`; `ppu_tile_queue_tick`; optional `vblank_wait_tick`; return. The procedure contains **zero** writes to `frame`. Existing v0.12 tick order/procedure retained in v0.12 documents |
| `player_update` | REFINE | call `death_respawn_tick` first (mode/death axis); existing input/movement/collision/lift/animation/sync_screen/landing_stun steps; capture draw state; `oam_player_sprites`; `exit_transition_check` (with `room_change_reset` incl. `script.lift.*` and `secret.popup=0`; `exit_load_var`, `audio_pause_var`, etc.). When `player.mode != 0`, use the modelled death-axis path (no input/movement while mode-locked, animation/`$AA` progress, respawn/game-over) |
| `scene_load_step` | REFINE | existing steps + on room-ready/apply call `room_entry_init` (scratch clear `$8782`, `$B1=$FA`, `$AE=0`, `$076F=0`) and `t02_init_handlers` with extended `state_byte_vars`; same-room reload variant for respawn with `skip_room_change_reset=true` |
| `request_animation_state` | REFINE | implement full `$D0C8`: early equality return, `$AA` forced 6/8/blocked 0/`$0A`, `$1C` pickup path; used by handlers and respawn reset |
| `t02_dispatch`, `room_scripts` | KEEP call shape | new config bindings; handler order per §4.4 |
| `meter_tick` | REFINE (gate) | wrap existing `meter_tick` op with `if system.dialog_mode_9a == 0` in v0.13 document; `meter_add` clear vars include `accel`, `dir.request` and `progress.retry_counter_03d9` path (when `$03C5==0x80`) |
| `hidden_secrets` | REFINE | bind `cooldown_var=secret.cooldown`, `popup_var=secret.popup`, `anim_tick_var=secret.anim_tick`; remove popup increment (moved to `fc11_tick`); on pickup set popup=1 and popup_tile/x/y/step/value per `$FBEE-$FC10`; cursor +4 per visible secret |
| `inventory_and_use` | REFINE | `inventory_queue_tick`; then `$8AA4` exact branch (§6.7): state `$11` gates + transition check + `item_use_attempt` with handler table; else B-action `input_raw & 0x40` → `request_animation_state(0x10)`; `$A5==0`/`$BF==0`/`$F2==0` branch |
| `inventory_queue_tick` op | KEEP | existing; guard `$059A`, timers, shift at 25 |
| `respawn_reload` (new) | new | same-room blocking reload via `scene_load_begin/apply_header/finalize_scroll/save_reset/ready` with `room_entry_init`; no `$84C2-$84CC` reset; emit `player.respawn` |
| `start_scene_transition` | KEEP (room_change_reset binds lift+popup) | unchanged v0.12 semantics for existing rooms; `$84D4` popup=0 in reset list |

---

## 10. Event catalogue (new/changed; semantics contract, no schema hardcoding)

| Event | Emitted by | Values | Status |
|---|---|---|---|
| `player.mode_changed` | `meter_add` saturation / `death_respawn_tick` | `{from, to, cause}` (cause: `meter_saturation`, `death_anim`, `respawn_reset`) | new |
| `player.respawn` | respawn sequence | `{room_id, checkpoint_x, checkpoint_y, lives_before, lives_after, preserved_flags}` | new |
| `game.over` | main-loop check (`$94==0xFF`) | `{lives: 255}` | new |
| `scene.room_entry_init` | `room_entry_init` | `{room_id, b1, ae, popup}` | new (optional) |
| `b43f.trigger` / `b43f.hit` / `b43f.egg_spawn` / `b43f.completion` | `dragon_egg_lair` handler | trigger `{site, stage, egg_state, rng_calls}`; hit `{meter_before, meter_after, mode_before, mode_after, state_before, state_after}` | new |
| `oam.fc11_draw` | `fc11_tick` | `{popup, sprite_count, cursor_before, cursor_after}` | new (exact count law pending Stage C) |
| `oam.metasprite_draw` | `metasprite_draw` | `{descriptor, sprites, clipped, cursor_before, cursor_after}` | new |
| `ppu.tile_update_enqueued` / `ppu.tile_update_consumed` | `$9754` enqueue / `$976C` consumer | `{tile, x, y}` / `{count}` | new; presentation-only |
| `item.dispatch` / `item.handler_result` / `item.display_slot_cleared` / `item.unmodeled_handler` | item dispatch/handlers | `{record, handler_index, room, slot_offset, hit, guarded}` etc. | new; `item.used` kept as compatible summary |
| `t02.object_triggered`, `object.picked_up`, `score`, `sound`, `music`, `music.request`, `hud.refresh`, `scene.exit_transition`, `apu.register_write` | existing | unchanged | KEEP |
| `player.mode_blocked_input` (optional diagnostic) | `death_respawn_tick` | — | new (optional) |

---

## 11. Provenance model and links

- Every new scene record, handler entry, table, variable, instruction instance and `reset_profile` carries `evidence: [string]` following the existing patterns: `disasm:bank0:$B43F-$B7E1`, `fixed:$EF76-$EFB5`, `evidence:phase14/b43f_branch_ledger.json#...`, `evidence:phase13-static/oam_rng_budget.json#handlers.room_script:$B252(...)`, `capture:D1@frame:4148`, `capture:D3@frame:6163`, `rom:sha256:6bc07e1f…`.
- Document `provenance` adds: `phase13_static_evidence` (existing draft has it), `phase14_evidence_index` object mapping the four Stage A evidence files + reports to SHA-256s (§0.4), `runtime_verification_summary` (behaviour → status/captures), and `reset_profiles` provenance.
- Provenance links required per mechanic:
  - Collision: `phase13-static/evidence/collision_evidence.json` (formula/checks) + room collision hashes.
  - Frame order: fixed addresses listed §3.1 + `oam_rng_budget.json.frame_order`; `$FC11` parity from ROM `$EF7F-$EF85`/`$EFB8-$EFBE` + Stage A correction #3.
  - Scratch: `phase14/evidence/shared_scratch_analysis.json` + A3 checks (19) + D1 frame 4126 / D3 7015–7299.
  - `$B43F`: `phase14/evidence/b43f_branch_ledger.json` (21 nodes, 30 stages, 14 checks) + `$B43F_OAM_RNG_ANALYSIS.md`.
  - `$D63F`: `phase14/evidence/metasprite_descriptor_inventory.json` (121/431/1047, 6 checks) + `METASPRITE_ANALYSIS.md`.
  - Meter/death: `phase13-static/evidence/oam_rng_budget.json` reconciliation + D1 frames 4363/4398/4400; `phase14/evidence/death_reset_analysis.json` (11 checks).
  - Lifts/persistence: `phase13-static/elevator/elevator_state_model.json` + `phase13/evidence/elevator_state_provenance.json` + `phase14/evidence/death_reset_analysis.json`.
  - Item use: `phase13-static/evidence/item_use_handlers.json` / `handlers/item_use_handlers.json` + §6.7 exhaustive 40-index classification (ROM bank 0 disassembly of all 32 table handlers; T13 table `$F599` stride 10 byte 6; jump-table boundary `$8C3D-$8C7C`) + D1/D2/D3 frames 1302/1499 (handler 1 key), D2 frame 4844, D3 frames 4844–4968 (handler 4 rope no-op) and 6162–6187 (handler 31 wrench).

---

## 12. State transitions (consolidated)

See §6.8. Every transition is represented either in a procedure (tick-order/phase), a handler sub-config (state variables and tables), or a `reset_profile`. No implicit runtime state exists outside declared variables (ephemeral temps excluded from hash; PPU tile queue explicitly ephemeral).

---

## 13. Backward compatibility requirements (v0.8–v0.12)

1. **Schema:** both copies remain byte-identical and validate v0.8.x–v0.13.x documents; no required field is added to existing definitions; no enum token removed; `additionalProperties:false` preserved everywhere; all v0.12 `$defs` and fields required by `tests/game_ir/test_phase11_schema.py` / `test_phase12_schema.py` remain present.
2. **Loader:** accepts `0.8.`–`0.13.` prefixes; historical feature gates unchanged for 0.11/0.12; the v0.13 gate applies only to `0.13.x`; all v0.8–v0.12 fixtures (Phase 8, 9, 10, 11, 12 IRs/scenarios) load with zero schema/semantic errors; historical tests that assert old behaviors remain green except the six pre-existing failures classified in Stage 0 (handled by the separate policy in §14).
3. **Runtime:** v0.8–v0.12 documents execute byte-identically (same final state hashes/events as recorded in the accepted Phase 9–12 verification artifacts); all new engine branches are reachable only through new schema fields/kinds absent from older docs. Specific guards:
   - `t02_init_handlers` uses legacy `state_byte_vars` when `target_vars` absent;
   - `item_use_attempt` uses legacy rule path when `handler_table/handler_rules` absent;
   - `room_scripts_tick`/`t02_handlers_tick` new kinds only for new tokens;
   - `nmi_tick` literal cursor 72 and frame-counter ownership are document data (v0.12 documents keep their own procedure unchanged; the v0.13 procedure owns `frame` in `nmi_tick` with no top-level increment);
   - `meter_tick`/`request_animation_state` changes are document-level procedure edits in the v0.13 IR only.
4. **Accepted artifacts untouched:** v0.12 IR `27390152…f7f7` byte-identical; all Phase 13/13A/13-static/14 evidence untouched; ROM untouched.
5. **Schema-copy equality check** stays automated (`docs/game-ir/game-ir.schema.json == src/game_ir/schema/game-ir.schema.json`).
6. **No historical test weakening** in Stage C without the approved policy (§14).

---

## 14. Historical-test policy — separate recommendation (decision required; NOT applied)

The six pre-existing failures (Stage 0/preflight §2.2, §8.3) are: 5 shared-file differences (two schema `$id` assertions hardcoding `0.12.0`; three Phase 13A preservation hash checks) and 1 obsolete additive-whitelist check. Stage B does not modify tests. Options:

| Option | Description | Pros | Cons |
|---|---|---|---|
| **A — Leave historical tests byte-identical** | Keep the six red as an accurate historical record; add new `tests/game_ir/test_phase14_*.py` that verify v0.13 schema/runtime/gates and a Phase 14 preservation test against the Stage 14 starting-state manifest | Zero edits to historical tests; strongest preservation; independently reproducible red/green split | Permanent 6 red failures in the suite; ambiguity for future phases; fails “full suite green” reporting |
| **B — Generation-aware update (preflight §8.3)** | (1) `test_new_files_are_additive_only` consults an explicit generation registry (phase13-draft 520, phase13-static 652, phase14-approved prefix/tool/test paths) in addition to the Phase 13A whitelist; (2) `test_phase11_schema`/`test_phase12_schema` assert `$id` equals the latest **approved** version from an explicit approved-version allowlist (0.12.0 today; 0.13.0 once Phase 14 is approved) while keeping all `$defs`/strictness assertions; (3) Phase 13A preservation tests treat the four shared files as a reviewed transition lineage (baseline hash → draft hash → approved Phase 14 hash) recorded in an explicit transition list, rejecting any other deviation | Preserves original intent (no silent acceptance, additive-only, latest-schema tracking); suite returns green at Stage C/E; history is documented | Requires editing historical test files with approval; must be carefully reviewed to avoid weakening |
| **C — Hybrid (recommended)** | Historical Phase 13A tests remain byte-identical (Option A) **and** new Phase 14 tests encode the generation registry + approved-version allowlist + transition-lineage checks; on approval of Phase 14 acceptance, the two schema-`$id` assertions may be updated via Option B item 2 only | Clear lineage; no historical edits during Stage C; new checks stronger than the old ones; the two schema tests can be made green later by explicit decision | Six failures persist through Stage C/D unless/until the user approves the schema-`$id` update; two test files eventually edited |

**Recommendation:** Option C (keep all historical files untouched in Stage C; implement Phase 14 equivalents with generation registry, approved-version allowlist and transition-lineage manifest; ask again before changing the two schema-`$id` tests). This preserves the user’s “do not weaken or modify historical tests at this stage” constraint while giving Stage D/E a complete, stronger compatibility record. **Open decision D1 (§17).**

---

## 15. Validation and test plan (for Stages C–F)

### 15.1 Schema / static validation

1. v0.13.0 schema validates the new v0.13 IR with 0 schema errors and 0 semantic-reference errors; schema copies byte-identical; `additionalProperties:false` preserved.
2. Strictness tests: unknown fields, missing required fields, invalid kinds, wrong stride constants, invalid `scratch_vars` bindings, unknown table/meta/audio refs rejected.
3. Reproduce from ROM (new `tests/game_ir/test_phase14_*.py`):
   - collision formula recomputation for rooms 0x11/0x2D/0x2E/0x2F equals `phase-13-static/collision/room_*_collision.json` and room tilemap collision hashes (QG-10);
   - `$9754`/`$976C` instruction test: enqueue/consume never writes collision variables/maps (QG-11);
   - `$B43F` tables/stage descriptors (30 stages × draw lists) and RNG-site/ max-2 invariants match `b43f_branch_ledger.json` (QG-05);
   - `$D63F` descriptor resource round-trip equals `metasprite_descriptor_inventory.json` (121/431/1047) (QG-06);
   - scratch init/clear + layouts match `shared_scratch_analysis.json` + D1 frame 4126 (QG-07);
   - persistence profiles match `death_reset_analysis.json` P1–P5 (QG-18);
   - item-use dispatch table boundary + classification: `$8C3D-$8C7C` = 32 ≤ 0xBACC pointers, `$8C7D` bytes = `4C B8 EF`, all 64 T13 records byte 6 ∈ [0,31], every in-table index 0–31 has exactly one handler descriptor, and the 40-index classification totals reconcile (DECODED 30 + ALIAS 0 + STUB 2 + UNUSED 8 + UNRESOLVED 0 = 40);
   - frame-counter ownership: exactly one `frame`-write instruction exists in the v0.13 IR and it is inside `nmi_tick`, gated by `system.script_mode_8e == 0 && scene.loading == 0 && loader.exit_resume == 0`; `$DD49` bound as literal 72, not `frame`.
4. Determinism of builders: v0.13 IR generation + evidence rebuild reproducible byte-identically.

### 15.2 Engine unit tests (synthetic + fixture)

- T02 new kinds: state/cursor/overlap/meter/score/SFX per handler 5/9/10/12; visited-bit flags; init pointer writes at `$04E5`/`$04E9` and frame-state bindings (`t02.state_04E5..04F6`).
- Room-script kinds: `$95DA` cursor; `$99A2` D63F-draw/trigger/ride/clear `$AC/$AD`; `$9D1B` D7DD/D63F/cursor/`$9754` enqueue at `$16`; `$BAFC` cursor gating; `$B9FA` gate/spawn/RNG/scratch writes; `$B252`/`$B129` scratch/RNG/spawn/despawn/overlap; `$B43F` all N01–N21 branches (synthetic state vectors), cursor accounting, cave/non-cave gating, RNG max 2, hit effects; `$D63F` descriptor draw cases (entry-zero, wrap, x-clipping, flips, offsets, compact 2×2, shape pointers).
- Shared scratch: `$B9FA`→`$B252` aliasing on the same variables in room 0x11 (synthetic gate-open case) vs gate-closed captured behavior; room-entry clear; no cross-room leak.
- Meter/death: `$F328` saturation → `$AA=1,$F3=$5F,$F5=$64`; clear vars; `$D0C8` forced states; `$8130` `$AA` increment; `$8162` respawn (life decrement, `$94=$FF` game over, flags preserved, lift state preserved, scratch cleared, `$AA` reset); `$94=2` init.
- Lifts: entries 5–8 enable/disable, boarding/arrival SFX 14/18, 1 px/frame, coupling, 0x2F selection by world_x_hi≥6, room-change reset vs preserved flags.
- Item use/queue: dispatch `$0599==0` no-op; display slot offset 5×a3; timers 25-shift consumption after 24 frames; handler 0 RTS stub; handler 1 door transition (room guard, entry table, `$073D` flag, two `$9754`, +2 score); handler 3 lift-table entry 2/room 0x0B; handler 4 dispatch guard → immediate RTS (no-op); handler 6/25/31 hit & miss; per-handler synthetic tests for all 30 decoded handlers (guard/hitbox/effects/score/SFX/`$9754`/slot writes); `undecoded_handler` unused for all 32 table entries; 8 out-of-table indices unused;
- Frame counter/parity: `nmi_tick` sole owner; ordinary tick +1, loading tick 0, exit-resume tick 0, `$8E!=0` tick 0; relative order of even-frame `$FC11` before T02/scripts and odd-frame `$FC11` after scripts; `$874F`/T02/`$B43F`/`$BEFC` frame masks use the same tick-local `frame`; `oam.cursor` resets to 72 literal;
- Reset profiles API: P1–P5 variable sets.

### 15.3 Differential validation (Stage D)

| Target | Mandatory checks | Evidence |
|---|---|---|
| D1 prefix frames 1–4400 (run ×2) | states at 4126/4328/4363/4398/4400; `$F3` 25 @4363; `$AA=1` @4398; `$15`/RNG call counts 36@4148, 9@4363; `$0517-$052E` layout; `$076F` progression 2/36/37/72; parity-sensitive FC11 draw effect (`$15` residual); key record 9 pickup 1302 / dispatch+effect 1499 (`$073D`=1, units digit +2); frame counter frozen 4127–4140, resumes 4141 | `phase-13-static/runtime/d1_run1/2`, `states.ndjson`, `events.ndjson` |
| D2 pickup frames 1–4859 (×2) | pickup at 4844 (`$8B22`), SFX12, compact record 2 y 120→0, queue `$0596=2`, active `$0599=7`, room 0x11 scratch; prefix key use 1302/1499; rope record 7 picked 2928 and active at end | `d2_run1/2`, verification summary |
| D3 controller/lift frames 1–7299 (×3) | flags 0→1 @6163, SFX12/14/18, lift 63→159 1 px/frame, `$A3=lift_y+2`, room 0x2E @7015 with flags preserved, `$03C7` reinit 63, room 0x2E scratch 0 & `$B43F` skip branches, `$FC11`/cursor end state; handler 4 rope dispatch/no-op and consumption 4844–4968; handler 31 wrench dispatch/hit 6163 → consumed 6187; frame counter frozen 7016–7030, resumes 7031 | `d3_run1..3` |
| D4 (new natural capture) | room 0x2E walk right to `$9D>=5` (≥2 byte-identical repeats): exercise `$B43F` active branches (stages/RNG/cursor/egg/hit) and on-screen `$D63F` cart descriptor 0x36; optionally death traversal for P3/P4 | plan; required for upgrading `$B43F`/`$D63F`/death claims from `STATIC_ONLY` |

Mismatch classification: every difference must be labelled `UNMODELED`, `STATIC_ERROR`, `CAPTURE_INPUT_DIFF`, `PRESENTATION_ONLY`, or `OPEN`; no mismatch may be waived silently. State field mapping uses the existing `state_by_mapping`/variable `ram_address` mechanism; new variables must be included in the mapping.

### 15.4 Determinism (Stage E)

- 3× isolated runtime scenario executions (fresh processes, no cache) produce identical state hashes, event streams, trace files for every v0.13 scenario; deterministic build of IR/resources; no host clock/randomness/iteration-order dependence.
- Full test suite: record pass/fail counts; no new failures vs Stage 0 baseline except those explained by §14 policy.
- Compatibility: run historical v0.8–v0.12 tests; verify v0.12 IR hash and all fixtures load/validate; verify schema copies equal.
- Preservation: verify against `output/semantic-model-v2/phase-14/evidence/phase14_starting_state.sha256.json` except the explicitly approved Stage C shared-file transition list (schema copies, loader, engine, new docs if approved); ROM hash unchanged.

### 15.5 Quality-gate mapping

QG-08 schema valid; QG-09 copies identical; QG-10 collision; QG-11 dynamic-tile separation; QG-12 T02 handlers; QG-13 room scripts; QG-14 OAM/RNG order; QG-15 bonus/`$AA`; QG-16 lifts; QG-17 item-use; QG-18 persistence; QG-19–21 D1/D2/D3; QG-22 D4; QG-23 determinism; QG-24–25 compatibility/regression; QG-26 preservation; QG-27 manifest.

---

## 16. Unresolved behaviour and runtime-unverified items (explicit)

Each item below must remain explicitly marked in v0.13 `unresolved`/`extensions.phase14.runtime_verification_summary` and must not be promoted without capture evidence.

| # | Item | Status | Impact / resolution path |
|---:|---|---|---|
| U1 | `$B43F` active animation branches in room 0x2E (`$9D>=5`), including stage draws, RNG timing and hit path | `STATIC_ONLY` (D3 only exercises N01 skip) | Stage D D4 natural capture (≥2 repeats) required for runtime claim; model is complete from ledger |
| U2 | `$D63F` on-screen metasprite draw + cursor contribution for descriptors 0x36/0x6A | `STATIC_ONLY` (clipped offscreen in D3) | D4 capture in room 0x2E deep enough for cart on-screen; static descriptor decode complete |
| U3 | `$B9FA` gate-continues path in room 0x11 (`$B9FA`/`$B252` cross-writer corruption) | `STATIC_ONLY` (never continued in D1–D3) | Model both on shared array in stream order; runtime validation needs synthetic test + capture if reachable |
| U4 | Full branch-level semantics of `$B252`, `$B129`, `$B9FA` beyond Phase 13 summaries (exact draw counts, RNG retry loops, movement/animation details) | `STATIC_ONLY`; Stage C ROM decode required; `$B252` partly D1-captured; `$B129`/`$B9FA` active unruntime-verified | Stage C decode + Stage D D1/D4 checks |
| U5 | Death/respawn (`$AA` 1..`$7F` path details, `$81F5` behaviour, `$8162`/`$80F8` full list) and game-over/title path page-7 audit | `STATIC_ONLY; runtime UNVERIFIED` | Encode profiles with `runtime_verified:false`; optional D4 death capture; exact mode-locked player update semantics must be decoded from `$81F5` in Stage C |
| U6 | Soft-reset combo button mapping (`$0D==$F0`) | `STATIC_ONLY` path; mapping not decoded | P2 profile represented; no input binding promised |
| U7 | `$FC11→$B8ED` exact celebration sprite-count/cursor law (and `$EE/$EF/$F0/$F1/$0770/$058B` transitions) | `STATIC_ONLY` decode pending Stage C; popup increment capture-confirmed | Stage C full `$B8ED-$BA31` decode; D1 3998–4000/4362–4364/4398–4400 cursor/RNG match acceptance |
| U8 | `$CFC6` post-script conditional `$0590=$98` cooldown write | `STATIC_ONLY`; not observed in D1 (`$0590=0` while popup active) | Keep `vblank_wait_tick.enable_cooldown_write=false` until D4/decoded condition justifies |
| U9 | Exact semantics of new T02 kinds h5/h9/h10 and cursor/visibility refinements (draft engine gaps) | `STATIC_ONLY` | Stage C ROM re-derivation + unit tests; D1/D4 where reachable |
| U10 | `$87A5`/`$87C7`/`$A30D`/`$A2F9`/`$B8D3`/`$BAFC` non-gameplay/presentation identities | `STATIC_ONLY` (cursor/RNG ledger confirmed) | Presentation only; include cursor accounting for `$BAFC`; no runtime claim |
| U11 | `$0738-$073B` death/game-over runtime survival | `STATIC_ONLY; runtime UNVERIFIED` | Profiles with `runtime_verified:false`; optional D4 |
| U12 | Record 61 dynamite placed in room 0x1C (unmodeled); acquisition path outside modeled scenes | `STATIC_ONLY` rule in room 0x2F; no natural acquisition in modeled rooms | Rule encoded; scenario test can seed inventory/active state explicitly or treat as unreachable |
| U13 | Cymbals record 58 placement (ROM room 0x2D) vs guide claim | `UNRESOLVED` (non-blocking) | IR encodes ROM placement/handler 24 rule only; no speculative resolution |
| U14 | SFX 3 during lift ride (`$82CF`) | `UNRESOLVED` supplementary | Not needed for lift state machine; leave out of v0.13 events or list unresolved |
| U15 | `$9754` absolute PPU nametable addresses depend on live scroll `$50-$53/$4F` | `STATIC_ONLY` symbolic | IR models symbolic `(tile,x,y)` enqueue/consume; collision explicitly unaffected |
| U16 | `$9A` dialog/menu flag semantics and writers (`$E13F/$E184/$EEC2/$92FD`), pause `$8E`/`$8D`/`$8F` details | `STATIC_ONLY/INFERENCE` | Modelled as gates with init 0 (no captured divergence); full path out of target scope |
| U17 | `$8001` conditional life init 3 when `($0D & 0xEF)==$22` and full `$8001` zero-list | `STATIC_ONLY` | `player.life_count` init 2; conditional noted in unresolved; Stage C transcribe full list with ROM provenance |
| U18 | Item-use handler animation/presentation consumers set up by handlers (`$C3/$C4` animation vectors for handlers 2/8/19/23/26/27/28/30; `$F01C` song/effect; `$F8B5` helper internals) are not decoded at animation-frame granularity. The dispatch table itself is **fully classified**: 32 in-table entries (30 DECODED static, 2 STUB/no-op: indices 0 and 4) + 8 out-of-table indices UNUSED (32–39); 0 ALIAS, 0 UNRESOLVED. Only handlers 1 (D1–D3 key) and 31 (D2/D3 wrench) have capture-confirmed effects; handler 4 no-op is capture-consistent; the other 27 decoded handlers are static-only; non-target T13 records are not modelled in scenes | `STATIC_ONLY` (handler bodies 0–31 decoded), `CAPTURE_CONFIRMED` only for 1 and 31; animation presentation `UNRESOLVED` | Handler descriptors per §6.7; no `undecoded_handler` entry used for any index 0–31; Stage D optional captures for non-target rooms not planned |
| U19 | T02 handlers 1/4/7/11/13 and init routines outside target rooms | `UNRESOLVED` / preserved schema tokens only (`noop_no_advance` etc.) | Not modelled; loader keeps kinds but target docs don't reference them |
| U20 | Room 0x2E top exit threshold 200 → room 0x7D special stub; room 0x11 bottom exit → 0x12 unmodeled; special-stub internals | `STATIC_ONLY`; stub classification in `special_stubs.json` | Exit records kept `modeled:false`; no silent transition |
| U21 | `$F056`/`$E129` select-menu path (`$0D & 0x20`) and title/menu/game-over rendering | `UNRESOLVED` out of scope | Documented as unmodeled step 16; no input action; no IR handler |
| U22 | Metasprite tile visual meaning/appearance | not claimed | Presentation only |
| U23 | `$03D4`/`$03CD` periodic NMI update, `$FF97` call, PPU scroll/rendering pipeline details | `UNRESOLVED` presentation | Not in gameplay state; left out |
| U24 | `$0746`/`$0731`/`$073C`/`$F8`/`$C0-$C6` animation-slot variables for non-target-room item effects (handlers 2/8/13/18/23/24) and animation subroutines they vector to | handler setting/clearing writes statically decoded (§6.7); animation-frame presentation undecoded; non-target rooms | Represented in handler descriptor records where evidence-backed; no target-room gameplay effect or animation-frame claim |
| U25 | Exact ROM mechanism that suppresses the `$48` increment during the blocking-load frames (NMI disable via `$2000`, `$8E`/missed vblank, or other) | `INFERENCE` (capture-aligned) | IR gates the sole `nmi_tick` frame increment with `scene.loading == 0 && loader.exit_resume == 0 && system.script_mode_8e == 0`; captures D1 4127–4140 / D3 7016–7030 frozen and resume 4141/7031; no gameplay divergence observed in D1–D3 because `$FC11` popup is inactive during load windows |

---

## 17. Open design decisions requiring user approval before Stage C

| # | Decision | Options (recommendation first) | Consequence |
|---:|---|---|---|
| D1 | Historical-test policy (§14) | **C hybrid** (historical untouched; new Phase 14 generation/transition tests) / B generation-aware update / A leave red | Whether two schema tests + whitelist test are edited in Stage C/E; affects full-suite green reporting |
| D2 | v0.13 extension key policy (§2.2 L3, §7.1) | **Require `extensions.phase14` for 0.13.x; keep `extensions.phase13` optional lineage** / keep draft `extensions.phase13` requirement (draft IR remains loadable) | Whether the pre-existing draft v0.13 IR validates under the final loader; explicit approval boundary |
| D3 | T02 canonical state variables (§8.1) | **Rename v0.13-document T02 state vars to canonical `t02.state_04E5..04F6`** / keep v0.12 per-room names for $04E5–$04F3 and add only $04F4–$04F6 | Clarity vs churn in v0.13 IR; v0.12 docs unaffected either way |
| D4 | Item-use dispatch model (§6.7) | **Record→handler table (`handler_table`) with all 32 table entries classified — 30 DECODED handler descriptors + 2 STUB/no-op (0, 4); 8 out-of-table indices UNUSED; 0 ALIAS; 0 UNRESOLVED; no `undecoded_handler` used** / keep draft room/record rule matching | Fidelity to `$8BC0`/`$8C3D`; larger schema/handler set; legacy path preserved |
| D5 | New `item_use_rule` variants vs a separate top-level `item_use_handlers` resource | **Separate resource/extension handler descriptors referenced by the record→handler table** (keeps scene `item_use_rules` compact) / extend `item_use_rule` oneOf with the §7.2 descriptor variants (8 handler families + defensive `undecoded_handler`) | Schema surface; loader validation |
| D6 | Dead-code/`$F374` gate `$9A` and `$8E` gates in v0.13 procedures | **Model as explicit gated variables (init 0)** / omit from v0.13 (keep v0.12 behavior) | Fidelity vs scope; no captured difference either way |
| D7 | `$FC11` draw law implementation timing | **Decode `$B8ED-$BA31` fully in Stage C and implement exact cursor count** / implement popup increment only first, draw delta as a declared static constant pending decode | Exact D1 cursor/RNG match; effort in Stage C |
| D8 | Whether `extensions.phase14` carries validated `reset_profiles` or they are a top-level `reset_profiles` array | **Top-level optional `reset_profiles` array with `reset_profile` def** (§7.2) / inside `extensions.phase14` (no top-level schema key) | Schema diff size vs typed validation |

---

## 18. Stage C handoff checklist (no implementation in Stage B)

1. Obtain approval for §17 decisions and the test policy (§14).
2. Evolve schema copies identically (§7); record the exact diff in `design/SCHEMA_CHANGELOG.md` (Stage F deliverable).
3. Extend loader validation (§7.3) without changing v0.8–v0.12 acceptance; add Phase 14 tests (§15).
4. Extend engine (§7.4): new ops + refined handler branches; preserve legacy paths; add `apply_reset_profile`; implement `metasprite_draw`, `fc11_tick`, scratch handlers, `$B43F`, T02/item/lift/death bindings.
5. Build the v0.13.0 IR from the accepted v0.12.0 IR + Phase 13/14 evidence (new builder tool under `tools/game_ir/*phase14*`), including resources/tables/variables/procedures/reset profiles and provenance; verify schema/reference validity and static-model checks (§15.1).
6. Execute Stage D differential runs (D1/D2/D3 + D4 capture plan) and classify every mismatch; promote only capture-backed behaviours in `runtime_verification_summary`.
7. Execute Stage E determinism/compatibility/preservation gates and Stage F deliverables.

---

## 19. Requirement traceability matrix

| Mandatory Stage B requirement | Where satisfied |
|---|---|
| 1. Map every verified Stage A and Phase 13 mechanic to explicit Game IR constructs | §3–§6, §8–§12 |
| 2. Review every pre-existing v0.13 draft construct; KEEP/REFINE/SUPERSEDE with rationale | §2.1–§2.5 (every patch_schema_13 field, loader change, engine branch, draft IR scene/variable) |
| 3. Complete frame execution order incl. NMI, player update, `$FC11` parity, T02, global RNG, room scripts, post-script, OAM cursor & RNG coupling | §3.1–§3.4 (ROM re-verified order; correction of Stage A `$865F` label) |
| 4. Shared scratch model `$0517-$052E` incl. room-entry init and handler order | §4.1–§4.4 |
| 5. Collision semantics separate from PPU/nametable updates | §5.1–§5.3 |
| 6. `$B43F`, `$D63F`, bonus meter/player death, mine lifts, persistence, item-use/queue | §6.3, §6.4, §6.5, §6.6, §6.7 |
| 7. Schema changes, variables, procedures, events, state transitions, provenance links | §7, §8, §9, §10, §12, §11 |
| 8. Backward compatibility v0.8–v0.12 and concrete validation/test plan | §13, §15, §14 (separate policy) |
| 9. Explicit unresolved/runtime-unverified list; no static→runtime overclaim | §0.3, §16 |
| Constraints: design only; no modifications; no Git; preserve files; historical tests separate policy | Header disclosure + §14; this file is the only file created |

---

*End of Game IR v0.13.0 Design (Stage B). Awaiting user approval before Stage C implementation.*
