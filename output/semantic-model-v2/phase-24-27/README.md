# Phase 24–27 — Complete World Graph Reconstruction & World Coverage Expansion

Target ROM: *The Fantastic Adventures of Dizzy (USA)*, Aladdin Compact Cartridge (1993), NES,
mapper 71 submapper 0, 256 KiB PRG, 8 KiB CHR-RAM,
SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

This package is additive on top of immutable Phase 15 / 16–19 / 20–23 artifacts. It delivers:

1. **Complete ROM-defined world graph** for all 50 ordinary rooms `0x00–0x31` plus special entries
   `0x32`, `0x33`, `0x7A–0x7F`: room inventory, 127 transitions, 32 item gates, special entry
   decoder/signatures, deterministic reachability closures, coverage matrix and 17 integrity checks
   (`WG-C01–WG-C17`, all PASS).
2. **Additive Game IR v0.16.0** (`game_ir.json`, schema `game_ir-0.16.schema.json`) extending the
   authoritative engine/presentation to Rooms `0x11`, `0x2D`, `0x2E`, `0x2F` (8 scenes total),
   embedding the world graph and adding ROM-decoded T02/script OAM, dynamic CHR-RAM overlays,
   dynamic background patches, priority-pass configs, room scripts, item gates and calibrated NMI/
   handler semantics.
3. **Natural gameplay validation** against a new controller-only MesenCE capture
   (`n1_natural_route_0_to_0x2F`, 7420 ticks, 8319 states) that reaches Room `0x11 -> 0x2D -> 0x2E -> 0x2F`
   with zero state/RAM injection. The new capture prefix is frame-for-frame identical to the
   preserved Phase 13 D3 capture (7299/7299 frames).
4. **Quality gates QG-24–QG-42**, discrepancy register, determinism/preservation evidence, audit,
   and SHA-256 artifact manifest with independent verification.

## Headline results

| Area | Result |
|---|---|
| World graph | 50 ordinary rooms + 8 special entries; 127 transitions; 36 natural / 11 conditional / 2 special-entry / 1 unused / 0 unknown; 9 naturally observed rooms |
| Integrity checks | 17/17 PASS (`evidence/world_graph_validation.json`) |
| New natural route | 0 -> 0x0E -> 0x0D/0x0E -> 0x0F -> 0x11 -> 0x2D -> 0x2E -> 0x2F (first 0x2F entry tick 7227, load complete tick 7241) |
| State differential | 2,493,456 overlay cell comparisons + 21,953 full-RAM checkpoint cells; **0 mandatory mismatches** |
| Presentation | CHR 28/28 exact; palette 28/28 exact; nametable 27/27 exact; OAM 0 unclassified; pixels 29 checkpoints, 618 classified residual pixels, **0 unclassified** |
| Determinism | identical runs/restart/chunking/world-graph rebuild/state digest; D3 prefix 7299/7299 identical |
| Tests | 25 new tests PASS; 91 historical prefix tests PASS; safe full suite failure set identical to Phase 20–23 baseline |
| Historical preservation | v0.13/v0.14/v0.15 IR/schemas untouched; Phase 15 (183), 16–19 (557), 20–23 (2,512) manifests verified intact |
| Quality gates | QG-24 – QG-42: **19 PASS**, 0 PARTIAL/FAIL/BLOCKED |

## Key files

- `PHASE_24_27_HOLISTIC_REPORT.md` — single final holistic report (22 mandatory sections).
- `game_ir.json` — additive Game IR v0.16.0.
- `schema/game-ir-0.16.schema.json` and `src/game_ir/schema/game-ir-0.16.schema.json`.
- `reconstructed/world_graph.json` + `reconstructed/world_graph/*.json`.
- `reconstructed/rooms/room_{17,45,46,47}.json`, `reconstructed/presentation/multi_room_presentation_v016.json`,
  `reconstructed/room2f_extension_windows.json`.
- `scenarios/n1_natural_route_0_to_0x2F.json` (natural controller windows only),
  `scenarios/n1_route_to_2f_load_probe.json`, `scenarios/n1_route_to_2f_room2f_probe.json`.
- `evidence/validation_report.json`, `evidence/determinism_report.json`,
  `evidence/preservation_check.json`, `evidence/world_graph_validation.json`,
  `evidence/presentation_evidence_index.json`, `evidence/tests/`.
- `evidence/mesence_reference/n1_route_to_2f/` — new natural MesenCE capture artifacts (RAM/OAM/CHR/
  palette/NT/screenshots; manifest + SHA-256).
- `evidence/fceux_reference/n1_route_to_2f/` — retained natural FCEUX attempt that diverged after
  Room 0x11 due emulator boot/RNG phase (honestly classified, D24-04).
- `quality_gates/`, `discrepancy_register.json/.md`, `docs/`, `audit/`, `artifact_manifest.json`.

## Reproduce

```powershell
# 1. World graph + IR + schema (deterministic)
python tools/game_ir/build_phase24_27_world_graph.py
python tools/game_ir/build_phase24_27_schema.py
python tools/game_ir/build_phase24_27_ir.py

# 2. Natural MesenCE captures (requires MesenCE at ../mesence-recon/dist/mesen-nightly/Mesen.exe)
python tools/game_ir/phase24_27_mesen_capture.py --scenario output/semantic-model-v2/phase-24-27/scenarios/n1_natural_route_0_to_0x2F.json --out output/semantic-model-v2/phase-24-27/evidence/mesence_reference/n1_route_to_2f
python tools/game_ir/phase24_27_mesen_capture.py --scenario output/semantic-model-v2/phase-24-27/scenarios/n1_route_to_2f_load_probe.json --out output/semantic-model-v2/phase-24-27/evidence/mesence_reference/n1_route_to_2f_load_probe
python tools/game_ir/phase24_27_mesen_capture.py --scenario output/semantic-model-v2/phase-24-27/scenarios/n1_route_to_2f_room2f_probe.json --out output/semantic-model-v2/phase-24-27/evidence/mesence_reference/n1_route_to_2f_room2f_probe

# 3. Validation / determinism / preservation / evidence / manifest
python tools/game_ir/phase24_27_validate.py
python tools/game_ir/phase24_27_determinism.py
python tools/game_ir/phase24_27_preservation_check.py
python -m pytest tests/game_ir/test_phase24_27_*.py -q
python tools/game_ir/phase24_27_build_evidence.py
python tools/game_ir/phase24_27_finalize.py --manifest
```

Full detail, alignment conventions, findings, discrepancies and acceptance are in
`PHASE_24_27_HOLISTIC_REPORT.md`.
