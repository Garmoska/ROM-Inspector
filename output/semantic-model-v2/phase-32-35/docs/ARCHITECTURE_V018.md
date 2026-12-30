# Architecture Changes -- Game IR v0.18.0





Game IR v0.18.0 is an additive extension of v0.17.0 (SHA-256 `ba9c6a55238fb916ffb7e34768c1b89c188c520865354f27b14cc51766543609`).





- Schema: `src/game_ir/schema/game-ir-0.18.schema.json` (identical package copy `schema/game-ir-0.18.schema.json`).


- Version-aware loader: `0.18.x` selects the v0.18 schema; historical v0.13--v0.17 loaders and schemas are unchanged. v0.18 requires `extensions.phase32_35`.


- Engine (`src/game_ir/runtime/engine.py`): implements T02 handlers 1/4/7/11, all 49 bank-0 script kinds (23 previously unmodeled shim kinds), special entry dispatch (`0x7A--0x7F`, `0x32`, `0x33`), and event emission for OAM/CHR/patch transitions. Existing historical behavior is gated by version/additive checks.


- Presentation (`presentation_model_v15.py`, `oam_composer_v15.py`, `renderer.py`, `systems/render.py`): v0.18 room CHR replay consumes `ppu.chr_write` events with NMI one-frame delay; bank-0/T02 OAM draw events are composed read-only by the OAM composer. The presentation layer never mutates authoritative engine state.


- Provenance: `extensions.phase32_35` records tables, replaced handlers, new kinds, special entry classifications, and evidence refs. `state.variables` includes explicitly ephemeral scratch (`tmp.c0c1`) excluded from authoritative hashes.


- Loader validations check v0.18 handler kinds/indices, init kinds, tables, special entries, and stream kinds while preserving historical document semantics.





## Backward compatibility


v0.13.0--v0.17.0 documents retain their original files, hashes and schemas (see `evidence/preservation_check.json`).


