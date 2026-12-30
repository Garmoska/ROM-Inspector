# Phase 28-31 Discrepancy Register

Entries: 9; unclassified/unexplained: 0

## D2831-01 — Unmodeled T02 handlers 1/4/7/11
- Classification: `UNRESOLVED_GAMEPLAY`
- Affected rooms: 0xb, 0x12, 0x17, 0x18, 0x1b, 0x1d, 0x1e, 0x1f, 0x22, 0x23, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x2c
- Subsystem: runtime T02 dispatch
- Severity: medium
- Gameplay impact: Rooms containing these handlers are partially playable: objects/hazards/sequences driven by handlers 1/4/7/11 are declared but do not update.
- Evidence: audit/room_audit.json t02.unmodeled_handlers; bank1 $9F8C frame table; handlers $929A/$9462/$985F/$9DF6 not reconstructed
- Resolution: `open_classified`

## D2831-02 — Unmodeled room-specific bank-0 script handlers
- Classification: `UNRESOLVED_GAMEPLAY`
- Affected rooms: 0x1, 0x5, 0x6, 0x7, 0x12, 0x13, 0x14, 0x16, 0x18, 0x1a, 0x1d, 0x1f, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x2b, 0x2c
- Subsystem: room_script_stream dispatch
- Severity: medium
- Gameplay impact: Room-specific events/sequence states ($0722-$0770,$A9,$AB,$AC,$F8,$FC,$BB7E warp,$F50A region shift etc.) are not simulated; rooms are partially playable.
- Evidence: audit/room_audit.json script_stream entries category unmodeled/unmodeled_presentation; complete shim table in tools/game_ir/phase28_31_common.py with disassembly notes
- Resolution: `open_classified`

## D2831-03 — Special-entry stubs 0x7A-0x7F remain unmodeled
- Classification: `INHERITED_PHASE24_27_WG_U01`
- Affected rooms: 0x00, 0x0E, 0x0F, 0x17, 0x1E, 0x2E, 0x20
- Subsystem: exit transition check / special entry dispatch
- Severity: medium
- Gameplay impact: Exit-list records targeting 0x7A-0x7F are declared unmodeled; reaching them is not supported. Controlled-entry smoke tests avoid them.
- Evidence: world_graph special_entries; engine _op_exit_transition_check raises for targets without scenes (e.g. room 0x2E top record -> 0x7D, room 0x19 bottom -> 0x7F)
- Resolution: `inherited_unresolved`

## D2831-04 — No emulator reference captures for 42 new rooms
- Classification: `ACCEPTED_LIMITATION`
- Affected rooms: 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x10, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x30, 0x31
- Subsystem: differential validation
- Severity: low-medium
- Gameplay impact: New-room validation is static ROM parity + engine controlled-entry, not emulator differential; dynamic behavior beyond static presentation is ROM-derived.
- Evidence: evidence/static_presentation_validation.json (ROM-only independent extraction parity 50/50), evidence/natural_regression.json (existing 8 rooms natural MesenCE N1 route regression)
- Resolution: `accepted_classified`

## D2831-05 — CHR pattern table 0 stale-tile path for non-natural rooms
- Classification: `ACCEPTED_LIMITATION`
- Affected rooms: 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x10, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x30, 0x31
- Subsystem: CHR-RAM reconstruction
- Severity: low
- Gameplay impact: Sprite tile graphics may differ from an arbitrary natural entry path; backgrounds and static presentation are exact.
- Evidence: direct new-game+room_change timeline (0 unknown bytes); background pattern table 1 ($1000-$1FFF) exact; sprite table 0 tiles $AE-$FA can vary with predecessor path
- Resolution: `accepted_classified`

## D2831-06 — Room 0x10 unused duplicate with non-stream aux pointer $8001
- Classification: `UNRESOLVED_STATIC`
- Affected rooms: 0x10
- Subsystem: scene/script stream extraction
- Severity: low
- Gameplay impact: Room 0x10 has static scene/config and data-only coverage; no script stream; classified data_extracted_not_playable/unused.
- Evidence: audit/room_audit.json rooms[16]; no incoming ROM reference; header duplicates 0x2D map/palette with empty CHR/T02/T13; aux_pointer_2=$8001 decodes as $0000 terminator
- Resolution: `open_classified`

## D2831-07 — Existing room 0x0D door background patches not added to preserved v0.16 config
- Classification: `ACCEPTED_LIMITATION`
- Affected rooms: 0x0D
- Subsystem: presentation dynamic_background
- Severity: low
- Gameplay impact: Visual door patch in room 0x0D when using record 18 is not rendered by the reconstructed presentation; gameplay state unaffected.
- Evidence: existing presentation.rooms["13"] preserved byte-identical to v0.16; door record 6 patches 243/244 are configured only for new rooms 0x08-0x0C,0x20
- Resolution: `accepted_classified`

## D2831-08 — Inherited Phase 24-27 classified residuals (D24-01..D24-10)
- Classification: `INHERITED_CLASSIFIED`
- Affected rooms: 0x00, 0x0D, 0x0E, 0x0F, 0x11, 0x2D, 0x2E, 0x2F
- Subsystem: historical presentation/differential
- Severity: low
- Gameplay impact: Historical hidden-star cooldown / dot-phase / capture-alignment residuals remain classified as in Phase 24-27.
- Evidence: output/semantic-model-v2/phase-24-27/discrepancy_register.json
- Resolution: `inherited_classified`

## D2831-09 — Measured engine performance delta
- Classification: `INFORMATIONAL`
- Affected rooms: -
- Subsystem: performance
- Severity: informational
- Gameplay impact: Small (<1%) per-tick increase from larger IR/variable set; no new per-frame allocations.
- Evidence: evidence/determinism_report.json performance: v0.16 vs v0.17 ms/tick on 2000-tick N1 prefix
- Resolution: `accepted`
