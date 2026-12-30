# Architecture Changes -- Game IR v0.19.0

Game IR v0.19.0 (SHA-256 `5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa`) is an additive extension of v0.18.0
(`43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402`).

- Schema: `src/game_ir/schema/game-ir-0.19.schema.json` (identical package copy
  `schema/game-ir-0.19.schema.json`). Adds `minigame_tick` instruction, `minigame_scratch`
  variable flag, `phase36_39_evidence_index` provenance, version pattern 0.19 and
  presentation schema `game-ir-presentation/0.19.0`. Historical schemas 0.13-0.18 untouched.
- Loader: version-aware `0.19.x` support; validates `extensions.phase36_39` (5 mini-game
  definitions, variables, tick invocation, special entries); validation results cached per
  (resolved path, mtime_ns, size) with self-invalidation.
- State: `mg.active/entry/bank/phase/result/ticks/arg`, `mg.res_9b`, and ~100 additive
  RAM-mapped minigame scratch variables (`mg.cXX`, `mg.sXXXX`) flagged `minigame_scratch`.
- Engine: `minigame_tick` op executes per-bank reconstructed state machines inside the shared
  Engine; `_invoke_special_entry` starts mini-game bodies for 0x7B-0x7F and dispatches their
  ROM results; prologue frame freeze via `system.script_mode_8e`; shared `_mg_cda4_scroll`
  reproduces `$CDA4` map/ring/fine/column state updates.
- Presentation: v0.19 uses the same read-only multi-room presentation; mini-game graphics are
  not reconstructed (classified residual) and mini-game ticks emit event records instead.
- Input: additive `up`/`down` actions for controller bits 2/3 read by banks 11/14; historical
  versions retain their 5-action input list.
- Provenance: `extensions.phase36_39` records per-bank definitions, mechanics, unresolved
  details, result values, evidence, residuals and the `table.minigame_bank11_motion` (52 bytes
  at bank11 $93C4).
