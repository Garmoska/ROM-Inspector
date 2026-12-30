# Game IR v0.20.0 Architecture (Phase 40-43)

- Additive over v0.19.0 (`5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`). Historical packages v0.13-v0.19 unchanged.
- IR file SHA-256: `8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d`; schema `game-ir-0.20.0.schema.json`; presentation schema `game-ir-presentation/0.20.0`.
- Variables: 975 total (v0.19: 965). Additive variables: mg.c2d, mg.c4d, mg.c52, mg.c53, mg.c54, mg.c55, scratch.052F-0532.
- Tables added: table.mg_bank9/10/13/14_romdata (literal bank ROM data windows for $E08A/$DFE0), table.mg_bank9_collision_bits, table.mg_bank13_objects, table.mg_bank13_obstacles, table.mg_bank13_rot_y, table.mg_bank10_entity_anim, table.mg_scroll_columns.
- Extensions: `extensions.phase40_43` (minigame identity/mechanics/residuals, collision map metadata, shared infrastructure, research/presentation pointers); inherited phase36_39 and earlier extensions retained.
- Engine: version gate `_v20`; v0.20-only literal implementations of shared $CDA4 scroll, $E08A/$DFE0 map collision reader, bank13 full main loop/state machine, bank9 v0.20 goal ordering; other banks fall back to v0.19 state machines while using new shared helpers/tables where exercised.
- Loader: v0.20 schema/version/semantic validation added; v0.19 validation cache unchanged.
- Presentation model/renderer accept v0.20 schema; rendering remains main-game multi-room pipeline (no separate renderer bypass).
- External research lives under `research/external/dizzy/`, clearly separated from executable Game IR.
