# Completeness

`metadata/completeness.json` records machine-readable counts: 8 scenes (rooms 0x00, 0x0D, 0x0E, 0x0F, 0x11,
0x2D, 0x2E, 0x2F), 799 state variables, 71 lookup tables, 8 CHR files, 9 tilemaps, 17 palettes, 1 player
sprite table/animation set, 121 metasprite descriptors, 64 T13 records, 32 item-handler descriptors,
5 reset profiles and the full unresolved registry (U01–U62 as present in the final IR).

Runtime validation coverage is stated explicitly rather than assumed: D1/D2/D3 captures validate mandatory
gameplay state and item-use/lift/room-script behaviour; `$B43F`/`$B129` active animation branches and on-screen
`$D63F` usage remain STATIC_ONLY (no natural-input capture reached the active branch). Those items appear in
`metadata/unresolved_registry.json` and in the Phase 14 quality gate register.
