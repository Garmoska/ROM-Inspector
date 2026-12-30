# Independent Evidence Audit — Phase 24–27

This audit re-checks the Phase 24–27 claims against on-disk artifacts and hashes. It is a
documented internal evidence audit (not a claim of external human certification), performed after
all validation runs and before final manifest generation.

## 1. Claimed deliverables vs verified artifacts

| Claim | Verification method | Result |
|---|---|---|
| 50 ordinary rooms + 0x32 in world graph | Loaded `reconstructed/world_graph.json`; enumerated room IDs 0–49 and special entries 8 | CONFIRMED (50 + 8 special incl 0x32; 0x32 non-header redirect $8FD6/$8485) |
| 127 transitions, no duplicates/dangling | `evidence/world_graph_validation.json` 17 checks; independent test suite `test_phase24_27_world_graph.py` | CONFIRMED 17/17 PASS |
| Reachability classifications 36/11/2/1/0 | World graph counts + closure artifacts; verified natural observed list 9 rooms incl 0x2F | CONFIRMED |
| Additive Game IR v0.16.0 | `game_ir.json` `ir_version=0.16.0`, schema hash, loader 0 schema/0 semantic errors; v0.13/14/15 docs load with 0 errors | CONFIRMED |
| Historical immutability | `evidence/preservation_check.json`: ROM/v0.13/v0.14/v0.15 hashes; Phase15 183, Phase16-19 557, Phase20-23 2512 entries all intact, 0 extra | CONFIRMED |
| Natural-only captures | Capture manifests `classification=natural_input_no_state_injection`; scenario windows contain controller buttons only; MesenCE runner template writes RAM read-only snapshots + `takeScreenshot` | CONFIRMED |
| Route reaches 0x2F | Model transition ticks 3227/4825/6116/7227; ref states file `0093=47` at tick 7227 and load complete tick 7241; final tick 7420 world_x 366; validation report records transition list | CONFIRMED |
| Differential validation | Re-opened `evidence/validation_report.json`: mandatory state 0, overlay 2,493,456 cells, RAM 29 checkpoints/21,953 cells, CHR 28/28 exact, palette 28/28 exact, NT 27/27 exact, OAM 0 unclassified, pixels 618 classified residual / 0 unclassified | CONFIRMED |
| Determinism | Re-opened `evidence/determinism_report.json`: 11/11 checks true; state chain digest `d5b898ce…e61`; world graph rebuild hash matches on-disk `60513bb6…064` | CONFIRMED |
| Tests | Re-read JUnit XML: new Phase24-27 25/25 pass; historical prefixes 91/91 pass; safe full 589 tests / 21 failed / 568 passed / 0 errors, failure ID set equal to Phase 20-23 baseline, 2 deselected | CONFIRMED |
| Quality gates | `quality_gates/quality_gates.json`: 19/19 PASS | CONFIRMED (with documented caveats below) |

## 2. Independent spot-checks performed

- Recomputed SHA-256 of ROM, v0.13/v0.14/v0.15 `game_ir.json`, v0.15 schema source/package and
  v0.16 schema source/package; all match preservation/validation records.
- Compared new natural capture `states.ndjson` frames 899–7299 against preserved Phase 13 D3
  capture: 7299/7299 records field-identical (confirms capture harness reproducibility and route
  prefix identity).
- Confirmed `game_ir.json.world_graph` equals `reconstructed/world_graph.json` object equality and
  extension `world_graph_sha256` equals on-disk hash (after CRLF-aware file hash fix).
- Confirmed validation report has zero mandatory mismatches and zero unclassified OAM/pixel items;
  independently summed pixel class counts: 618 total = 295 loading-boundary + 212 hidden-star
  residual + 111 raster dot-phase boundary.
- Confirmed 17 distinct world graph checks (`WG-C01`–`WG-C17`) all ok.
- Confirmed FCEUX attempt directory retained (151 files incl screenshots/manifest) and documented
  as diverged; no natural claim uses FCEUX for 0x2E/0x2F.
- Checked `phase-24-27` package contains no files under historical Phase 15/16–19/20–23 roots
  (preservation check 0 extra files; original reference checkout untouched).

## 3. Residuals and risks

- **Hidden-secret cooldown residual (D24-01):** 212 pixels across 12 checkpoints, 12 OAM residual
  checkpoints and secret state/cursor fields. Root cause documented Phase 14 U56 static-only
  `$CFC6` write; gameplay flags/score/inventory verified identical. Accepted as classified
  presentation residual, not a gameplay defect.
- **FCEUX route divergence (D24-04):** FCEUX cannot serve as aligned dynamic reference for the
  extended 0x2E/0x2F route; MesenCE natural capture is primary there. FCEUX historical alignment
  for earlier rooms is preserved and FCEUX attempt artifacts are retained.
- **Loading/dot-phase residuals (D24-05/06):** bounded to blocking-load boundary and raster
  transition scanlines; no normal gameplay/background/HUD interior differences.
- **World graph unresolved items (D24-09):** special-stub minigame bodies/result distributions,
  0x7A trigger, 0x10 purpose, non-IR terrain traversability remain documented; stub-only rooms
  0x2C/0x30 are qualified `reachable_through_special_entry`, never natural.
- **Safe-suite historical failures (D24-08):** 21 failures are exactly the inherited baseline set
  (preservation/baseline/shared-interface checks); 0 new unexplained failures. Two historical
  artifact-rewriting tests deselected as in Phase 20–23.

## 4. Audit conclusion

The Phase 24–27 artifacts are internally consistent, evidence-backed, deterministic, and honest
about residuals. All mandatory requirements are satisfied with the classified limitations above.
No unclassified state, OAM, CHR, palette, nametable or pixel mismatch remains. Recommendation:
**ACCEPT** the package as complete, with the recorded classified residuals and unresolved items.
