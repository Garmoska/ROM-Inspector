# Provenance

Every extracted component originates from the ROM (SHA-256 `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`)
via the Phase 13 static extractions and the Phase 14 Game IR v0.13.0 build. The package is derived
deterministically from `output/semantic-model-v2/phase-14/vertical_slice` by
`tools/game_ir/build_phase14_package.py`; reading or running the package requires no ROM or emulator.

`metadata/provenance.json` embeds the Game IR provenance object (evidence index, reconstruction method,
capture policy, resource manifest, world graph, Phase 11/12/13/13-static/14 evidence references, runtime
verification summary and reset profile references) together with the source IR hash. Per-resource evidence
lists remain on every entry in `graphics_index.json`, `audio_index.json`, `scripts/script_index.json` and
`metadata/resource_index.json`. `metadata/unresolved_registry.json` reproduces the full Game IR unresolved
list with classifications and impacts.
