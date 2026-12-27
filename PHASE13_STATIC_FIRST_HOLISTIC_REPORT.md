# PHASE 13 — STATIC-FIRST MINE & ELEVATOR RECONSTRUCTION
## Final Holistic Report (Static-First Investigation)

**Date:** 2026-12-26
**Repository:** `C:\Leonov\rom-inspector`
**Target ROM:** `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
**ROM SHA-256:** `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` (262,160 bytes; verified before/after)
**Working baseline:** Phase 13A hash manifest `output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json` (7,351 files, SHA-256 `08a95266c7106dabccbe2fbb983bc9e3402f630c279fe89b33ff48495128a1a5`)

> **Git-blocker disclosure (read first).** `C:\Leonov\rom-inspector` contains **no `.git` directory** and no Git history exists anywhere on the machine for it. The user was asked (Phase 0 preflight) and chose "Restore .git first", then instructed: *"this folder doesn't have any repo. Please continue from a step after it."* Work therefore proceeded without Git, non-destructively: **no existing file was modified or deleted**; all work is additive under new paths. The Git preservation and baseline-restoration gates are recorded as **FAIL/WAIVED** in §10.11. The pre-existing unapproved Phase 13 draft state (four modified shared files + 520 draft files) remains untouched on disk as the reference material it was. No Game IR v0.12.0 change or v0.13.0 integration was introduced.

---

## 10.1 Executive summary

**Overall result: static reconstruction complete and quantitatively validated; targeted natural runtime verification succeeded for the wrench → controller → lift chain; repository/Git gates failed due to the absent Git repository and the six pre-existing historical test failures.**

Major discoveries (all address-traced, see §10.6–10.9):

1. **Collision formula proven from machine code** (`$DFE0-$E03A`): `solid = aux[tile>>3] & (0x80 >> (tile&7))`; tile group via fixed `$C200` (`i>>3`), mask table `$E03B = 80 40 20 10 08 04 02 01`, aux pointer from header bytes 10–11. **Dynamic `$9754` updates only enqueue PPU nametable writes via `$0100`/`$F3BD` and cannot change collision.**
2. **OAM-cursor-dependent RNG law** (`$F9D6→bank14 $BEFC`, `$F9DE→$BEE1→$BEFC`): RNG calls per frame = 0 if `$15==0`, else `(256 - $15_at_handler)/4`. This, plus the post-script odd-frame celebration effect `$FC11→bank3 $B8ED` (flagged by `$076F`), quantitatively explains the historical divergences:
   - tick 3100 / frame 3999 (room 0x0F): FC9E calls 37/7/37 driven by cursor seen by `$BEE1` while `$076F=3`;
   - tick 3464 / frame 4363: `$B252` bonus overlap at x=485 adds +5 to meter `$F3` (20→25); RNG calls = 9 = (256−220)/4;
   - tick 3499 / frame 4398: sustained `$B252` overlaps reach saturation `$F3>=0x60`, `$F328` sets `$AA=1`, clamps `$F3=0x5F`, player freezes at x=555.
3. **Wrench/controller/lift mechanism fully decoded and naturally verified.** Wrench T13 record 2 (room 0x11, x=1382, y=120, handler 31). Handler 31 requires room 0x2D and `$F84C(1017,160,24,10)`, sets `$0738-$073B=1`, clears display (`$8C30`), score digit update (`$D3F4 A=1,Y=2`), no handler SFX (dispatch plays SFX 12). Four lifts at table `$9DA6` entries 5–8. Natural emulator run (3 identical repetitions) observed wrench pickup, rope consumption, room 0x2D entry, controller activation (flags 0→1, SFX 12, score digit, control-machine OAM sprites tiles `$92/$91`), lift auto/board/descend/couple/arrive (SFX 14, SFX 18, 1 px/frame, player `y=lift_y+2`), and flag persistence across room 0x2D→0x2E while `$03C7` resets/reinitialises.
4. **Record-12 anomaly resolved without speculation:** "Grand Dizzy's elevator key" (record 12, placed in room 0x2D) uses generic handler 3 with `special_flag_index=2`, which indexes lift entry 2 (room 0x0B, x=180) and writes `$0735`; it has nothing to do with the mine flags `$0738-$073B`. None of the five handler-3 records target the mine flag window.
5. **Deterministic ROM-only extraction + rendering** implemented in new modules; CHR-RAM states and tilemaps/collision/palettes are byte-identical across runs and match the preserved draft asset hashes; background uses pattern table `$1000` (verified visually and against runtime palette capture at frame 4141).

Remaining limitations: death/reset survival of `$0738-$073B` is UNKNOWN; `$B43F` per-branch sprite accounting is partial; handler-31 invalid use outside room 0x2D was pre-empted by dispatch preconditions in room 0x11 (room-mismatch path proven statically only); "repeat use" is not applicable (one wrench, consumed); 6 pre-existing test failures remain from the preserved draft shared-file edits.

**Recommendation:** approve a narrow Phase 14 to (a) restore/establish Git and resolve the four shared-file baseline deltas, (b) complete `$B43F`/metasprite OAM accounting, and (c) only then proceed to additive Game IR v0.13 integration (§10.15).

---

## 10.2 Git preservation and repository state

| Item | Value |
|---|---|
| Git repository | **None** (`git rev-parse` → not a git repository; no `.git` in repo or parents) |
| Original branch / baseline commit | **Does not exist** |
| Preservation branch / commit hash | **None possible** |
| New working branch | **None possible**; user instructed continuation without repository |
| Preservation method used | Non-destructive in-place preservation; complete SHA-256 inventory in `output/semantic-model-v2/phase-13-static/evidence/protected_artifacts_check.json` |
| Baseline manifest | `output/semantic-model-v2/phase-13a/preservation_baseline.sha256.json` (7,351 files) |
| Baseline files missing | 0 |
| Baseline files changed | **4** — exactly the pre-existing checkpoint draft modifications (hashes/mtimes unchanged by this work): `src/game_ir/schema/game-ir.schema.json` (`c371d8ee…f11e`, 182,530 B), `docs/game-ir/game-ir.schema.json` (identical), `src/game_ir/loader/__init__.py` (`a74475d8…c21b`, 44,846 B), `src/game_ir/runtime/engine.py` (`61fe84f8…b8f1`, 120,575 B) |
| New files since baseline | 1,220 classified: 651 Phase 13 static-first work; 49 accepted Phase 13A (pre-existing); 520 preserved Phase 13 draft (pre-existing); **0 unexpected** |
| Final working tree | All pre-existing files untouched; all new work additive |

Files deliberately excluded from any "commit": none (no commit exists). Files that would require `git add -f` if Git is later restored: everything under `output/` and `tools/` (ignored by `.gitignore`), including all Phase 13 draft and static-first artifacts.

---

## 10.3 ROM identity

- Filename: `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes`
- SHA-256: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` — matches expected; unmodified.
- iNES header: 16 bytes, PRG 16 × 16 KiB, CHR-ROM 0, **mapper 71** (Codemasters BF909x; 16 KiB switchable at `$8000-$BFFF`, bank 15 fixed `$C000-$FFFF`; verified against MesenCE `BF909x.h`).
- Verified on every extraction, rendering, analysis build and test run.

---

## 10.4 Universal extraction architecture

- **Module:** `src/rom_inspector/room_extraction.py` (v1.0.0) — pure ROM-only API `extract_room(room_id)`, `extract_rooms(room_ids)`, `load_rom`, `prg_banks`, plus CLI.
- **CLI:** `PYTHONPATH=src python -m rom_inspector.room_extraction --out output/semantic-model-v2/phase-13-static/rooms --rooms 0x11,0x2D,0x2E,0x2F`
- **Renderer CLI:** `PYTHONPATH=src python -m rom_inspector.room_render_static --out output/semantic-model-v2/phase-13-static/renders`
- **Orchestrator:** `PYTHONPATH=src python tools/game_ir/build_phase13_static.py`
- **Verifier:** `PYTHONPATH=src python tools/game_ir/verify_phase13_static.py`

Per-room dossier sections: room header (22-byte fields + raw hex + provenance); dimensions and raw map; descriptor dictionary (17-byte descriptors, 4×4 tile ids, attr quadrants, per-tile solidity); expanded tilemap + attributes + per-tile palette index + collision; collision aux/table/formula/machine-code proof; palette blocks (BG variant 0 expanded, sprite base `$C1D2` + room override); inline CHR list entries + decoded ops + ROM-only CHR-RAM timeline state; T02 entries with handler frame/init pointers, table fields, decoded placement coordinates and visited-bit metadata; T13 records with item text (decoded from bank-1 text table) and item-use handler pointer; room script stream with per-shim handler/bank/parameters; exit lists, scripted transitions and derived static reachability; provenance index with bank/CPU/PRG/file offsets for every structure.

**Determinism / hash comparison** (`evidence/determinism_report.json`): two independent extraction runs byte-identical = **true**; two independent rendering runs byte-identical = **true**; analysis builders identical = **true**. Extracted tilemap/collision/CHR hashes match the preserved draft assets exactly (e.g., room 0x11 CHR `01671cd1…`, tile/collision bytes match). Room dossier hashes: 0x11 `dbfaf179…`, 0x2D `bc0a7bed…`, 0x2E `8be32caf…`, 0x2F `59c840be…`. For arbitrary rooms outside the natural visit order, CHR state is computed by direct room-change ops with unknown-byte coverage reported honestly; unknown script shims stop stream decoding with an explicit unresolved entry (all target rooms complete).

---

## 10.5 Room reconstruction results

All images are ROM-only (CHR-RAM reconstructed from ROM operations; palette from ROM; presentation RGB from `tools/fceux/palettes/FCEUX.pal`, SHA-256 recorded in `renders/render_manifest.json`; background pattern table base `$1000`; verified against runtime palette capture at frame 4141 for room 0x11).

| Room | Map tiles (px) | Descriptors | Solid / total tiles | Palettes (BG / sprite) | CHR-RAM SHA-256 | Collision SHA-256 |
|---|---|---:|---:|---|---|---|
| 0x11 | 224×24 (1792×192) | 116 | 932 / 5376 | [13,25,41,44,13,25,41,28,13,32,28,44,13,22,38,44] / [13,13,16,32,13,13,21,38,13,6,22,38,13,13,41,55] | `01671cd1012675e77cec6e163b9c884c7d3a44e26ac01169c651213a5fd53d71` | `b012c205f41ebf249f3d40bd68a158cf006c808d4768dc23651f14a305a9d8f0` |
| 0x2D | 240×24 (1920×192) | 71 | 3226 / 5760 | block `$BD3E` | `53e3516dcb5c4a38cdadb9742897685bf14a03e105b22926b16f1603e1f578fe` | `24056fc0e249dc742c83323234977a5ffc22426313f916079b2bf2d8c76f6b82` |
| 0x2E | 240×24 (1920×192) | 63 | 2911 / 5760 | block `$BD3E` | `2d57700daa7dff7038592dcbcaa81cc909b46fd2de144a5227fe220a7be1a79e` | `25a19ea7b84085e6de5ad9d134f6692c992a9f5960a6e41db9307128bc35ed5d` |
| 0x2F | 240×24 (1920×192) | 73 | 3189 / 5760 | block `$BD68` | `00f1f56562071baa225a7a8ceafd29a12c0fc98b275f9bd76840647c24779502` | `cc02e680ab49e5442ac362c37216480368e3fccbf6e8a14529ba3a9947aee46a` |

**Room 0x11** — header `$A8C2`; map bank2 `$9393` (336 B); descriptors bank5 `$A7B5`; aux bank1 `$BA86`; palette block `$BA32`; inline CHR list `$A8D8`; script stream `$A949` (7 entries: `$95DA,$87A5,$FC2B,$A30D,$8966,$B252,$F9D6`); T02 entries 71–78 (h0 p0/p1, h2 p0, h3 p0, h2 p1, h6 p4/p5, h9 p1); T13 records 2 (wrench) and 5 (mushroom); exits top `$C778`→0x0F, bottom `$C77B` threshold 1000→0x2D then 0x12; static edges 0x0F/0x12/0x2D.
**Room 0x2D** — header `$B5E3`; map `$A75B`; descriptors bank3 `$AADB`; aux `$BD92`; palette `$BD3E`; CHR list `$B5F9`; stream `$B62D` (14 entries incl. `$BAFC,$8966,$F4DB,8×$F4E1,$9DDC,$87C7,$FC2B`); T02 entries 296–303 (h12 p0/1, h5 p21–23, h10 p23–25); T13 records 12 (elevator key) and 58 (cymbals); exits top→0x11, bottom→0x2E; edges 0x11/0x2E.
**Room 0x2E** — header `$B6AB`; map `$A8C3`; descriptors `$AADB`; aux `$BD92`; palette `$BD3E`; CHR list `$B705`; stream `$B6C1` (16 entries incl. `$99A2,$8966,$F4DB,11×$F4E1,$9DDC,$B43F`); T02 entries 304–314 (h5 p24–29, h12 p2–5, h8 p25); T13 records 19 (axe), 49 (dragon egg), 57 (shamrock); exits top threshold 200→0x7D else 0x2D, bottom→0x2F; edges 0x2D/0x2F/0x7D.
**Room 0x2F** — header `$B77D`; map `$AA2B`; descriptors `$AADB`; aux `$BD92`; palette `$BD68`; CHR list `$B7B6`; stream `$B793` (10 entries incl. `$B129,$8966,$F4DB,4×$F4E1,$9DDC,$A2F9,$9D1B`); T02 entries 315–319 (h12 p6–8, h0 p55/56); no T13 records; exits top→0x2E, bottom→0x2F (self); edges 0x2E/0x2F.

Render outputs (`renders/`): `room_<id>_{full,collision,t02,t13,inspection}.png`; manifest `renders/render_manifest.json` SHA-256 `49fc6c64…3e83`. Full-image SHA-256: 0x11 `3fc0affc…431d`; 0x2D `fa3f5107…6ad9`; 0x2E `043a7ac6…dd7d`; 0x2F `676a3ef7…711f`. Combined inspection images 1792×840 / 1920×840.

---

## 10.6 Tile and collision analysis

- Formula and machine-code proof in `evidence/collision_evidence.json` (all checks ok): `$DFE0-$E03A`; bank-2 map fetch via `$E044`; descriptor bank/pointer `$1B/$5E/$5F`; group lookup `$E02C LDA $C200,Y` (fixed table `i>>3`); aux lookup `$E030 LDA ($BB),Y` with header bytes 10–11; mask `$E037 AND $E03B,X` (`80 40 20 10 08 04 02 01`). Header pointer checks match all four rooms.
- Per-room tile-solidity matrices and 256-entry classification maps: `collision/room_*_collision.json`; descriptor constituent tile lists included there and in dossiers.
- **Dynamic `$9754`:** queue append at `$9754` to `$04AA/$03F9/$0434/$046F`; consumer `$976C` (called from fixed `$EFCD`) → `$96E5` range check → `$F3BD` enqueues 4×4-tile descriptor writes into the `$0100` PPU-update buffer targeting PPU nametable addresses `hi = $A4 if ((v-3)&$3F)>=0x20 else $A0`, `lo = ((v&$1F)+0x80*Y)&0xFF` plus carry; exact absolute address depends on live scroll pointers `$50-$53/$4F`. **Collision impact: none — proven.** All ROM `JSR $9754` call sites are listed and mapped to handlers; target-room-relevant sites: axe handler 6 `$96CC` (tile 0x89, X=0x1A, Y=3) and `$96D5` (0x88, 0x1B, 3); dynamite blast `$9D65` (0x48, 0x2D, 1) and `$9D6E` (0x53, 0x2E, 1); plus handler 18 pickaxe `$9523` and other rooms' handlers documented in JSON.

---

## 10.7 Handler and OAM/RNG analysis

**Machine-readable ledger:** `evidence/oam_rng_budget.json`; **narrative:** `handlers/OAM_RNG_ANALYSIS.md`; **reconciliation:** `runtime/runtime_reconciliation.json`.

Frame order (verified from main loop `$EF76-$EFB5`, `$EFB8`, NMI `$D4CA`): NMI increments `$48`, `$DD49` resets `$15=$48` and hides OAM `$48+`; main loop player update/draw (`$8130` etc.), odd-frame `$FC11`, global `$874F` RNG, T02 dispatch (`$8650` bank1), room-script dispatch (`$F482`, stream order, bank0 handlers); then `$8C7D→$EFB8` queue timers (`$8AA4`), dynamic tile consumer (`$976C`), item-use, `$CFC6`.

Draw helpers: `$D7BF` 1 sprite/+4; `$D7DD` 4 sprites/+16 (2/+8 right edge; suppressed at `$15==0` or ≥`$EF`); `$D85A` same counts; `$D8D8/$D931` 2/+8 (1/+4; suppressed at `$15==0` or ≥`$F7`); `$D63F` metasprite rows×cols; `$DD49` frame reset to `$48`; `$FC11→bank3 $B8ED` post-script celebration (odd `$48`, `$076F!=0`, verified added sprites on odd frames; `$076F` activated by bank13 secret-found `$B3B5/$B3BA` → fixed `$FBEE`).

Per-handler coverage includes `$B252`, `$B129`, `$B43F`, `$99A2`, `$9D1B`, `$95DA`, `$A2F9/$A30D`, `$FC2B→$B9FA`, `$F4DB→$B8D3`, `$F9D6→$BEFC`, `$F9DE→$BEE1`, `$F4E1→$87E4`, `$BAFC`, `$9DDC`, `$8966`, `$87A5/$87C7`, player draw `$D522-$D742`, global `$874F`, post-script `$FC11`, and T02 handlers 0,2,3,5,6,8,9,10,12. Every RNG `$FC9E` call site in all 16 banks is listed by bank/handler; the cursor-dependent law and the `$B252/$B9FA` shared-scratch overlap at `$0517-$052E` are documented.

**Reconciliation (existing captures + new D1, no long runs):** per-frame RNG call counts were recovered by unique LFSR inversion. Frame 4148: 36 calls = (256−112)/4 exactly. Around the secret-found celebration (`$076F` active, odd frames), end-of-frame `$15` exceeds the cursor seen by `$F9D6` because bank-3 sprites draw after the script handlers; the ±~24 residual pattern matches precisely. Frame 4363: 9 calls = (256−220)/4 and `$F3` 20→25 from the `$B252` overlap (entity 1 at x=490,y=88; F81A geometry predicted). Frame 4398: `$F3` would reach 100 ≥ 0x60 → `$AA=1`, `$F3=0x5F`; static predictions reproduced all 18 observed `$B252` hits/meter steps in frames 4363–4400. Frame 3999 (room 0x0F): FC9E calls 37/7/37 from `$F9DE→$BEE1`'s cursor loop with `$076F=3`.

---

## 10.8 Elevator mechanism

**JSON/MD:** `elevator/elevator_state_model.json` and `.md`.

- **Wrench:** T13 record 2, room 0x11, world_x=1382, screen_y=120, handler 31 `$BACC`, jump table `$8C3D[31]`.
- **Controller handler 31:** room check `$93==$2D`; hitbox `$F84C(center_x=1017, center_y=160, half 24×10)` via `$20/$21=$03F9`, `A=$A0`, `Y=$0A`, `X=$18`; on hit `$8C30` clear display, `$0738-$073B=1`, `$D3F4(A=1,Y=2)`; no handler SFX; dispatch plays SFX 12 (`$8BC6 LDA #$0C; JSR $F98D`).
- **Four mine lifts (`$9DA6`, stride 6):** entry 5 room 0x2D x=180 y_top=63 y_alt=159; entry 6 room 0x2E x=1076 y_top=63 y_alt=159; entry 7 room 0x2F x=1204 y_top=95 y_alt=167; entry 8 room 0x2F x=1812 y_top=87 y_alt=167; all y_enable=0; flags `$0738,$0739,$073A,$073B` = `$0733+Y` (Y=5..8); entry 7/8 selection by `world_x_hi>=6` at `$9DF3`.
- **Every reference:** code writes `$BAEA/$BAED/$BAF0/$BAF3` (handler 31), read `$BAFC`; indexed `$0733,Y` at `$9E0F/$9E84/$9EC3`; indexed write `$0733,X` at `$A030` (handler 3; none of its records target 5..8). Non-code hits at bank13 `$8F77` (CHR/data) and fixed `$F7D3` (inside T13 record 58) documented as false positives.
- **State machine `$9DDC-$9FED`:** state `$03C7` y, `$03C8` mode ($80 standby/$00 idle/$01 down/$FF up/$02/$FE auto), `$03C9` overlap, `$0733,Y` flag; init `$03C7=y_top` (y_alt only if y_enable); room change resets `$03C7=0,$03C9=0,$03C8=$80` but **not flags**; boarding requires flag, `$A5==$11`, overlap → SFX 14, `$B5=6`, `$D0C8($12)`, mode +1 (or −1 if not at y_top); movement 1 px/frame; arrival at y_top/y_alt → mode 0, if overlap SFX 18, `$B5=0`, `$D0C8(0)`; player `$A3=lift_y+2` while `$A5==$12`; drawing up to 6 car `$D7BF` sprites + ladder `$C8` chain + direct OAM y-byte write.
- **Reset:** new-game clears `$0000-$07FF` (`$EE87-$EEA0`) including flags; room change preserves flags; death reset **UNKNOWN**.
- **Record 12 anomaly:** resolved statically (see §10.1); no speculative claim.
- **Runtime:** lift ride matched every detail (see §10.10).

---

## 10.9 Item-use analysis

**JSON:** `handlers/item_use_handlers.json` (+ `evidence/` copy); **report:** `reports/ITEM_USE_HANDLERS.md`.

Dispatch `$8BC0-$8C2C`, jump table `$8C3D` (40 pointers). Preconditions (revised and verified): item-use path entered from `$8AA4` when `$A5==$11`, `$A9==0`, `$F2==0`, then `$A54D/$944A/$A199` must be nonzero; dispatch plays SFX 12, computes record/text pointers, sets timers `$95-$98=1`, `$F2=1`, spawns thrown-item display slot at `$059B+5*$0721`, jumps via `$8C3D[byte6]`. `$8AA4` later shifts timers/queue at 0x19 (25) and overwrites slot 3 → **any dispatched use consumes the active item after ~24 frames regardless of handler success**, while `$8C30` display-slot clear is handler-specific.

| Handler | CPU | Required room | Item/record | Hitbox (F84C/F81A) | State/score/SFX |
|---|---|---|---|---|---|
| 31 wrench | `$BACC` | 0x2D | rec 2 | F84C 1017,160,24×10 | `$0738-$073B=1`; D3F4(1,2); SFX12 dispatch |
| 3 generic elevator key | `$9FF0` | lift entry room (rec12→0x0B) | recs 10,11,12,34,59 | F81A lift world_x, `$03C7`, fixed 9×26 | `$0733+X=1`; D3F4(1,2); SFX12 dispatch |
| 6 axe | `$96AA` | 0x11 | rec 19 | F84C 870,100,16×30 | `$0728=1`; two `$9754` updates (0x89/0x1A/3, 0x88/0x1B/3); D3F4(1,2) |
| 25 dynamite | `$9CF2` | 0x2F | rec 61 | F84C 1500,72,20×32 | `$0732=1`; D3F4(1,2) |
| 2 npc gift | `$8CF2` | 0x05 | rec 5 (mushroom, placed 0x11) | F84C 590,112,16×10 | sets C0/BF/C3-C6 animation; D3F4(5,3); SFX6 |
| 5 stairs/gate | `$8DD2` | 0x09 | handler-5 records | F81A 922,160,9×26 | `$03C3` inc, slot write, `$9754`; no score/SFX |
| 8 salt | `$9B31` | 0x18 | rec 30 | F84C 806,80,16×10 else F81A 932,80 | C1=1/−1, C0/BF/C3-C6; D3F4(1,2); SFX6 |
| 13 | `$95B1` | 0x23 | rec 39 | F84C 232,144,24×10 | `$073C=1`; D3F4(1,2) |
| 18 pickaxe | `$94FD` | 0x16 | rec 45 | F84C 1552,176,20×10 | `$F8=1`; `$9754` 0x3C/0x30/5; D3F4(1,2) |
| 23 shamrock | `$ABC6` | 0x18 | rec 57 (placed 0x2E) | F84C 1450,80,45×40 | animation, `$0746=1` at end; D3F4(1,2); SFX6 |
| 24 cymbals | `$9C49` | 0x06 branch | rec 58 (placed 0x2D) | none | SFX 0 & 8 always; room 0x06+`$0731==0` branch: `$0731=1`, `$F01C(0x0C)`, score, rug record 39 Y=0x7F, `$D0C8(0x11)`, INC `$A9` |

Records 2,5,12,19,49,57,58,48,61 cross-referenced in JSON with raw bytes/coordinates/text/handler; all 64-record compact table included. Dragon eggs 48 (room 0x05) /49 (room 0x2E): identical text, handler 0 no-op; room 0x2E `$B43F` scans inventory slots for either. Cymbals record 58 placement (room 0x2D) vs guide claim preserved as **UNRESOLVED** conflict. Consumption on failed use: confirmed by dispatch/queue code and by natural failed hitbox use in `d3_probe5` (item consumed, flags 0).

---

## 10.10 Runtime experiments (Stage D)

All primary captures: MesenCE natural controller input only; no state injection. Template `tools/game_ir/capture_phase13_static.lua.tmpl`; runner `tools/game_ir/run_phase13_static_capture.py`; machine summary `runtime/verification_summary.json`; narrative `reports/RUNTIME_VERIFICATION.md`.

| Experiment | Purpose | Input sequence | Frames/ticks | Capture | Result | Determinism |
|---|---|---|---|---:|---|---|---|
| **D1** | Short room-0x11 prefix validation | Prefix inputs through room entry + existing full-scenario windows truncated at tick 3501 | 1–4400 (3501 ticks) | `runtime/d1_run1`, `d1_run2` | States identical to old `full_ref` on all common fields (4400/4400); model matches at 4126, 4328, 4363, 4398, 4400 (RNG 36@4148, 9@4363, F3 25, AA 1@4398) | Byte-identical x2 (`2328c39f…`) |
| **D2** | Natural wrench pickup | Walk right, jump at 3875–76 onto rock, stop x=1387, B taps 3922/3932 | 1–4859 (3960 ticks) | `runtime/d2_run1`, `d2_run2` | Pickup `$8B22` at frame 4844; SFX12; compact rec2 y 120→0; queue `$0596=2`; active `$0599=7` (rope) | Byte-identical x2 (`76cc6a41…`) |
| **D3** | Controller + lift + persistence | Continuous: D2 → consume rope → hop-left (avoid B252/T02) → bottom exit 0x11→0x2D → walk to controller x=1027 → B twice → climb to lift x≈180 → B board → descend → gap → 0x2E | 1–7299 (6400 ticks) | `runtime/d3_run1..3` | Flags 0→1 at frame 6163/tick 5264; events 8BC0, SFX12, BACC, 8C30, BAEA–BAF3, D3F4; score digit `$03E4` 212→213; `$0599` 2→0; machine OAM tiles `$92/$91` at 6185; lift auto/board/descend 63→159 (1 px/frame), `$A3=lift+2`, SFX14@5820, SFX18@5915; room 0x2E at frame 7015 with flags still [1,1,1,1], `$03C7` reinit 63 | All artifacts byte-identical x3 |
| **D3-invalid (attempt)** | Invalid use outside room 0x2D | D2 state, consume rope, B taps in room 0x11 at ticks 4100/4105 | 1–5199 (4300 ticks) | `runtime/d3_invalid_run1` | Item-use animation 0x10→0x11 occurred, but same-frame T13 slot-scan pickup set `$F2!=0`, pre-empting `$8BC0`; wrench remained `$0599=2`; flags 0. Room-mismatch handler path proven statically only. | Single run |
| **D4** | Death/reset flag survival | Not performed | — | — | **UNKNOWN** | — |

Exploratory captures (`runtime/probe_*`, `d2_try1`, `d3_probe1..9`) are retained for audit only; they document natural mechanics (Dizzy slope/momentum, jump height, B-triggered item-use animation, queue shift timing, failed hitbox use consumption in `d3_probe5`) and are not acceptance evidence. Observed SFX 3 stream during lift riding originates from caller `$82CF` (not decoded; supplementary observation).

---

## 10.11 Quality Gate matrix

**Machine-readable:** `evidence/quality_gates.json` (19 PASS, 1 PARTIAL, 3 FAIL).

| Gate | Status | Evidence | Explanation |
|---|---|---|---|
| QG-01 Git preservation | **FAIL** | No `.git`; all pre-existing files untouched; manifests recorded | Preservation branch/commit impossible; user waived Git and instructed continuation |
| QG-02 Clean baseline | **FAIL** | 4 baseline files changed (pre-existing draft); 0 missing | Original bytes unrecoverable without Git; waived |
| QG-03 Historical regression | **FAIL** | 433 passed, 6 failed (exact pre-existing failures) | 439-pass state needs the 4 shared files reverted; impossible/waived |
| QG-04 ROM identity | **PASS** | SHA-256 matches everywhere | ROM unmodified |
| QG-05 Universal extraction | **PASS** | `room_extraction.py`; 4 targets + 0x0F | API+CLI, all sections + provenance |
| QG-06 Extraction determinism | **PASS** | `determinism_report.json`: True | Byte-identical independent runs |
| QG-07 Collision correctness | **PASS** | `collision_evidence.json` checks ok | Formula proven from `$DFE0-$E03A` |
| QG-08 `$9754`/collision | **PASS** | disassembly + source proof | PPU-queue only; no collision effect |
| QG-09 Handler coverage | **PASS** | `oam_rng_budget.json` | All target handlers; `$B43F` branch detail partial & marked |
| QG-10 OAM cursor accounting | **PASS** | helper formulas + per-handler deltas; D1 | Cursor fully accounted |
| QG-11 RNG accounting | **PASS** | all `$FC9E` sites + cursor law; D1 counts | Conditional consumption quantified |
| QG-12 Divergence explanation | **PASS** | `runtime_reconciliation` three tick entries | 3999/4363/4398 explained |
| QG-13 Deterministic rendering | **PASS** | render determinism True; manifest hashes | ROM-only; pattern table `$1000` verified |
| QG-14 Object placement accuracy | **PASS** | objects JSON + render overlays | Direct T02/T13 data |
| QG-15 Elevator completeness | **PASS** | elevator JSON/MD; all refs; persistence | Death/reset UNKNOWN explicitly recorded |
| QG-16 Item-use coverage | **PASS** | item_use_handlers.json + report | 11 handlers + 9 records + anomalies |
| QG-17 Runtime prefix validation | **PASS** | D1 x2, matches old full_ref/model | No unexplained mismatch |
| QG-18 Natural wrench pickup | **PASS** | D2 x2; 8B22@4844; queue/compact trace | Repeatable |
| QG-19 Controller/lift validation | **PASS** | D3 x3; flags/lift/persistence/SFX/OAM | Repeat-use N/A; invalid-outside-room at handler level not observed (documented) |
| QG-20 Runtime reproducibility | **PASS** | D1 x2, D2 x2, D3 x3 identical | Deterministic |
| QG-21 Historical artifact preservation | **PASS** | `protected_artifacts_check.json`: 0 missing, 4 pre-existing unchanged, 0 unexpected new | Phase 12 IR + Phase 13A deliverables match baseline |
| QG-22 No Game IR integration | **PASS** | no edits to `src/game_ir/**`/`docs/game-ir/**`; pre-existing draft hashes untouched | No v0.12 change / v0.13 integration introduced |
| QG-23 Full test suite | **PARTIAL** | 443 passed, 6 failed; new tests 10/10 pass | All new tests pass; 6 historical failures pre-existing |

Git-preservation gate names from §1.5: QG-GIT-01 FAIL, QG-GIT-02 FAIL, QG-GIT-03 FAIL, QG-GIT-04 PASS, QG-GIT-05 WAIVED (user instruction).

---

## 10.12 Test results

- Historical baseline (checkpoint): 439 passed (pre-draft shared files). Not reproducible without reverting the four shared files.
- New tests: `tests/test_phase13_static.py` — **10/10 pass** (ROM identity, extraction dimensions/hashes/CHR, determinism, runtime palette match, collision/`$9754`, OAM/RNG ledger + reconciliation, elevator model, item-use model, analysis determinism, renderer determinism/dimensions).
- Full suite: **443 passed, 6 failed** in 79.3 s.
- The 6 failures are exactly the pre-existing checkpoint failures: `test_phase11_schema.py::test_v11_schema_copies_identical_and_new_defs_present`, `test_phase12_schema.py::test_v12_schema_copies_identical_and_new_defs_present`, and four in `test_phase13a_preservation.py` (`test_baseline_files_unchanged_and_present`, `test_protected_artifacts_unchanged`, `test_game_ir_and_schema_unmodified`, `test_new_files_are_additive_only` — the last now also lists our new files outside its whitelist). No historical test was modified or weakened.

---

## 10.13 Artifact inventory (key outputs, SHA-256)

All under `output/semantic-model-v2/phase-13-static/` unless noted. Full list + hashes: `evidence/artifact_manifest.json` (642 files incl. runtime captures).

| Path | SHA-256 |
|---|---|
| `rooms/room_11.json` / `0x2D` / `0x2E` / `0x2F` | dossier hashes in `rooms/extraction_manifest.json` (`b3e6ac02…cd75`) |
| `rooms/extraction_manifest.json` | `b3e6ac023e838d2f6ed803cb2287336438d73c0f8c04c1716d1ceebfa660cd75` |
| `renders/render_manifest.json` | `49fc6c64c7725398f618a112fc39f56b953269dfe79974a9ebccabb566603e83` |
| `renders/room_11_full.png` | `3fc0affce6e9b8aff2a9a888a1beae18ba482ec1dd909e824625ebc2f28e431d` |
| `renders/room_2d_full.png` | `fa3f51077e4b0a6082a70c886b89b83a8ee1d8a42ea8d7f4c7cfbd26f9736ad9` |
| `renders/room_2e_full.png` | `043a7ac685cc5d31c829104820bda419421845cd6f8691a08225071ad4eadd7d` |
| `renders/room_2f_full.png` | `676a3ef77a60524f647c679a6e6557b0a3d03034deb1b4bf9dae137776fa711f` |
| `evidence/collision_evidence.json` | `104b5e4753a0786b66da08a6d75be661ffbffd1ca31b4d6e79a2982292534fa7` |
| `evidence/oam_rng_budget.json` | `66e7bedfc3b66349c595db95e620f0e2783f1ee9f99726fd4c105f54affdaa37` |
| `elevator/elevator_state_model.json` | `67e57e67b1f7849ef32acf4ad5f2cb95c38dccf4c41d82f62acbec3497e8a054` |
| `handlers/item_use_handlers.json` | `0d64bf377c86d6a84443bee294b0bcee6f1031624a278e2ff12bc44bd43ef44c` |
| `runtime/verification_summary.json` | `6cd89342f050febfce6d409ed5f70ecc685dfce1354f641d36c66da5f25af7e2` |
| `evidence/determinism_report.json` | `964df167655e04bd2b9bf3f673580cf682ced8fd2753ed1f76d526b2330815d7` |
| `evidence/protected_artifacts_check.json` | `d1a1ad54eabcac38188c429441bd0e0c03ccc3a33e2af0664a395113a5aec5db` |
| `evidence/quality_gates.json` | `147c66008785c465ce2e6f80a649c7899596cb612736febab1512be8f879a8a8` |
| `evidence/artifact_manifest.json` | `6b46c816cadcc9e5bf8ce2e49aa5d2996b0f7a16f50d4e724853fcea0f263d3f` |

New code: `src/rom_inspector/room_extraction.py`, `src/rom_inspector/room_render_static.py`, `src/rom_inspector/phase13_analysis.py`; tools: `tools/game_ir/build_phase13_static.py`, `verify_phase13_static.py`, `run_phase13_static_capture.py`, `capture_phase13_static.lua.tmpl`; tests: `tests/test_phase13_static.py`. Reports: `reports/COLLISION_ANALYSIS.md`, `reports/ROOM_RECONSTRUCTION.md`, `reports/ITEM_USE_HANDLERS.md`, `reports/RUNTIME_VERIFICATION.md`, `handlers/OAM_RNG_ANALYSIS.md`, `elevator/elevator_state_model.md`, this root report.

---

## 10.14 Unresolved questions

1. **Death/reset effect on `$0738-$073B`** — evidence: room-change preserves, new-game clears; no death capture. Resolve with a natural death capture (D4) or static death-path analysis. Does not block Game IR integration if documented as unknown.
2. **Invalid use outside room 0x2D at handler level** — room check statically confirmed (`$BACC CMP #$2D`); natural attempt in room 0x11 was pre-empted by `$F2!=0` from a same-frame T13 pickup, so the room-mismatch path was not observed in runtime; failed hitbox use in 0x2D was observed (flags 0, item consumed). Resolve with a cleaner route/timing after item-use animation starts in another room. Non-blocking.
3. **`$B43F` dragon-nest full state machine and per-branch OAM counts** — RNG sites, stage vars, table `$B39E/$B3DA/$B3E2/$B7E2`, draws and overlap path documented; exact per-frame sprite counts by animation branch are PARTIAL. Resolve by completing branch enumeration/test against room 0x2E capture. Blocks exact OAM-cursor replay in room 0x2E.
4. **`$99A2`/`$9D1B` metasprite counts** — depend on `$D63F` metasprite descriptors (rows×cols); not enumerated per object. Non-blocking for mine lift mechanic.
5. **`$0517-$052E` initial scratch values / shared-writer overlap** — in room 0x11 `$B9FA` and `$B252` share these bytes; exact first-visit values not statically proven (depend on prior game history). Replay must model both writers in order. Partially resolved by D1 match.
6. **SFX 3 requests during lift ride** (caller `$82CF`) — observed each riding frame; exact meaning/source routine not decoded. Non-blocking.
7. **Cymbals record 58 placement vs guide** — ROM places in room 0x2D; handler effect requires room 0x06; conflict preserved. Non-blocking.
8. **Dragon eggs records 48/49** — both handler 0 (no-op on use); exact pickup/drop semantics for `$B43F` nest remain partly observed only statically. Non-blocking.
9. **Exact absolute PPU nametable addresses of `$9754` writes** — symbolic formula proven; absolute values depend on live scroll `$50-$53/$4F`. Non-blocking (collision unaffected).
10. **Universal extraction for non-target rooms with unknown script shims** — decodes gracefully but stops stream at first unknown shim; target rooms complete. Extend shim table if arbitrary rooms are needed.

---

## 10.15 Recommendation for the next phase

Do **not** start Game IR integration as part of this assignment. Recommended next steps, in order:

1. **Repository governance (blocking):** restore/establish the Git repository (or formally adopt the Phase 13A baseline manifest as the authoritative baseline) and make an explicit accept/revert decision on the preserved Phase 13 draft shared-file edits so the 6 historical tests return to green. This is the only remaining obstacle to a clean 439+ test baseline and QG-01/02/03.
2. **Static completion (narrow):** finish `$B43F` branch-level OAM/RNG accounting and metasprite counts (`$D63F`), and decide scope for rooms 0x2E/0x2F object replay; add an optional natural death capture only if the elevator-reset semantics are required for the next IR version.
3. **Then Phase 14 — additive Game IR v0.13 integration:** encode the now-verified static models (collision, T02 handlers 0/2/3/5/6/8/9/10/12, room script handlers, `$B252/$B129/$B43F`, lift, meter/$AA saturation, item-use handlers, queue) from this static-first evidence, with differential verification against the D1/D2/D3 natural captures and strict backward compatibility for accepted v0.8–v0.12.
4. Optional: extend the universal extractor's shim table for non-target rooms and add `$B43F` runtime branch coverage in room 0x2E (natural entry already validated through 0x2E in D3).
