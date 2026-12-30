# Independent Holistic Audit — Phase 28–31

This audit was produced from the package artifacts, source code diff and reproducible tool outputs,
not from the summary report.

## 1. What was verified independently

1. **ROM identity** — SHA-256 re-hashed:
   `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.
2. **Historical anchors** — v0.13.0/v0.14.0/v0.15.0/v0.16.0 `game_ir.json` hashes unchanged;
   historical schema source/package copies identical; Phase 15 (183), Phase 16–19 (557),
   Phase 20–23 (2,512) and Phase 24–27 (944) manifests re-hashed file-by-file with 0 changes and
   0 extra files (`evidence/preservation_check.json`, pass=true).
3. **50-room extraction completeness** — all 50 streams decode to the `$0000` terminator with the
   complete 63-entry shim table; every room has tilemap/attributes/collision/palette/CHR bytes with
   hash parity against `rom_inspector.room_extraction` (independent decode path) except documented
   historical conventions (room 13 historical natural-visit CHR asset, room 0 runtime NMI sprite
   palette, historical HUD-restore palette color-0 convention).
4. **Static presentation** — `evidence/static_presentation_validation.json` reports 50/50 rooms with
   0 pixel mismatches against an independent ROM-only background renderer and 100% asset hash parity.
   Spot checks confirm the renderer uses IR resources and palette substitution of backdrop for every
   palette's colour 0.
5. **Natural regression** — N1 7420-tick controller scenario re-run on both v0.16.0 and v0.17.0:
   771 common non-ephemeral variables compared every tick, 0 mismatches; event-list SHA-256 equal;
   presentation snapshots (excluding `ir_version` and `source_vars_sha256`) equal at all checkpoints;
   final room 0x2F, world_x 366, screen_y 104, score 186 unchanged.
6. **Transitions** — controlled-entry tests (room id injected, engine's own load path executed) pass
   67/67 modeled exit-list records and 31/31 scripted records, including the newly modeled
   room-0x13 scripted transitions and previously unmodeled targets 0x13/0x03/0x02 etc.
7. **Playability** — all 42 new rooms pass controlled-entry load/movement/render/determinism smoke
   with 0 engine errors; 12 new rooms have no unmodeled gameplay handlers; 29 are explicitly partial;
   room 0x10 is data-only/unused. Determinism repeat identical for all 42.
8. **Engine semantics spot checks** — new mechanisms `screen_y_clamp`, `screen_y_clamp_bottom`,
   `region_decor_b1` constant profiles tested at runtime; unmodeled T02 handlers do not crash.
9. **Item persistence** — T13 record 13 pickup via real slot scan, inventory queue settle, scripted
   transition 0x02→0x0D preserves queue record, collected state and score; item-use dispatch emits
   `item.used` with handler 1.
10. **Determinism** — identical runs/restart/chunking(60/120/240/600 Hz)/controlled-entry repeat/
    IR rebuild byte-identical all true (`evidence/determinism_report.json`).

## 2. Claims that are deliberately NOT made

- No new room is claimed naturally reachable or naturally validated by emulator capture. Natural
  observation remains the 9 rooms from preserved captures; new rooms are validated by controlled
  entry only.
- No new room is claimed "fully reconstructed" if its gameplay coverage is partial (29 rooms contain
  declared unmodeled T02 handlers 1/4/7/11 or room-specific bank-0 stream handlers).
- Emulator differential validation is NOT claimed for new rooms; static ROM parity is substituted and
  explicitly classified as such (D2831-04).
- Room 0x10 is not claimed playable; its `aux_pointer_2=$8001` is not a real stream.
- Background pattern table 1 is exact; sprite pattern table 0 for non-natural rooms follows the
  deterministic direct timeline and is explicitly a limitation (D2831-05).

## 3. Residual risks

- Unmodeled handlers in 29 rooms can alter gameplay state relative to the original ROM; those rooms
  are marked partially playable.
- Special entry stubs 0x7A–0x7F remain unmodeled (inherited); reaching an exit record pointing at
  them is unsupported by the engine.
- Historical hidden-star/presentation residuals from Phase 24–27 persist unchanged.

## 4. Audit conclusion

The package accurately documents its own coverage: complete extraction (50/50), complete static
presentation (50/50), 20 fully playable rooms (8 reference + 12 controlled-entry-validated new) and
29 partially playable rooms with explicit evidence-backed gaps. No unexplained mandatory mismatch is
claimed or hidden. Overall status: **PARTIAL / ACCEPTED WITH CLASSIFIED LIMITATIONS**.
