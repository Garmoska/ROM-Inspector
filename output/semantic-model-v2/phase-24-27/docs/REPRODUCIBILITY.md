# Reproducibility Guide — Phase 24–27

## Environment

- Windows 11, Python 3.13, pytest 9.1.1, jsonschema, Pillow 12.3.
- MesenCE 2.2.1 nightly at `../mesence-recon/dist/mesen-nightly/Mesen.exe` used only for natural
  capture; no emulator code is embedded in the runtime.
- Original checkout `C:/Leonov/rom-inspector` is read-only reference; never modified.

## Deterministic build order

```powershell
python tools/game_ir/build_phase24_27_world_graph.py   # world graph + 17 checks
python tools/game_ir/build_phase24_27_schema.py        # v0.16 schema copy
python tools/game_ir/build_phase24_27_ir.py            # game_ir.json + room configs + assets
python tools/game_ir/phase24_27_validate.py            # validation_report.json + pixel images
python tools/game_ir/phase24_27_determinism.py         # determinism_report.json (+ rebuild wg twice)
python tools/game_ir/phase24_27_preservation_check.py  # preservation_check.json
python -m pytest tests/game_ir/test_phase24_27_*.py -q
python tools/game_ir/phase24_27_build_evidence.py      # tests results, evidence index, QG, discrepancies
python tools/game_ir/phase24_27_finalize.py --manifest # artifact_manifest.json + independent verification
```

Note: `build_phase24_27_world_graph.py` writes JSON via Windows text mode; its reported SHA and all
tool records use actual on-disk file bytes (`sha256_file`), so hashes match across platforms.
`build_phase24_27_ir.py` validates base v0.15 SHA and ROM SHA before building; any mismatch exits.

## Natural captures (controller input only, no state/RAM injection)

Capture template `tools/game_ir/capture_phase24_27.lua.tmpl` is the Phase 13 static template plus
`emu.takeScreenshot()` PNG export at checkpoints. Runner: `tools/game_ir/phase24_27_mesen_capture.py`.
Frame mapping: `frame = 899 + tick`; boot windows Start 620–623 and 820–823; input windows apply to
both main capture and probes identically from the same scenario windows.

| Capture | Scenario | Ticks | Snapshots | Purpose |
|---|---|---|---|---|
| `evidence/mesence_reference/n1_route_to_2f` | `scenarios/n1_natural_route_0_to_0x2F.json` | 7420 | 29 | Full natural route to Room 0x2F, RAM/OAM/CHR/pal/NT/screenshots |
| `evidence/mesence_reference/n1_route_to_2f_load_probe` | `scenarios/n1_route_to_2f_load_probe.json` | 7245 | 7226–7245 | RAM probe proving NMI `$09`/`$D437` gate during 0x2E->0x2F load |
| `evidence/mesence_reference/n1_route_to_2f_room2f_probe` | `scenarios/n1_route_to_2f_room2f_probe.json` | 7335 | 7326–7333 | OAM/RAM probe proving bonus entity draw-time RNG attr (`0xE1` at tick 7328) |
| `evidence/fceux_reference/n1_route_to_2f` | same scenario via FCEUX | 7420 | screenshots | Honest FCEUX attempt; diverged after 0x11 due emulator boot/RNG phase |

Scenario schema inherits `rom-inspector-phase20-23-scenario/1` from the D3 extension source; actions
are controller buttons only.

## Validation alignment conventions

- `states.ndjson`, RAM, OAM, CHR and palette snapshots at frame `899+t` align with IR state after
  tick `t`.
- `ntppu` snapshot at frame `899+t` aligns with presentation state at tick `max(0,t-1)`.
- MesenCE `takeScreenshot()` in endFrame at frame `899+t` captures the framebuffer rendered from
  tick `max(0,t-2)`; MesenCE 256×240 PNG cropped rows 8..231 to 256×224.
- MesenCE `$0048` equals IR `frame` (offset 0). The validator loads the v0.16 IR unchanged and
  creates an in-memory MesenCE-aligned presentation view with `frame_counter.offset=0`; the on-disk
  v0.16 IR preserves Phase 20–23 FCEUX-calibrated offset 4 (D24-03).
- Screenshot RGB uses MesenCE default 2C02 RGB table (embedded in validator; source citation in
  validation report/evidence).

## Determinism checks (`evidence/determinism_report.json`)

Identical runs state/presentation/frame hashes; restart tick0 restore; 60/120/240/600 Hz chunking;
two independent world-graph rebuilds byte-identical; v0.13/v0.14/v0.15 load/render anchors;
D3 prefix 7299/7299 states identical to preserved Phase 13 capture.

## Safe full-suite regression command

```powershell
python -m pytest tests -q -p no:cacheprovider `
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_validator_tool_passes `
  --deselect tests/game_ir/test_phase13a_knowledge.py::test_deterministic_rebuild
```

Baseline Phase 20–23: 543 passed / 21 failed / 2 deselected. Expected Phase 24–27: 568 passed /
21 failed / 2 deselected (25 new tests added; 0 new unexplained failures).
