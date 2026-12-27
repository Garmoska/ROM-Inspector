# Phase 14 Extracted Game Package — Format

Top-level directories:

- `world/` — room catalog (`rooms.json`), full scene descriptors (`scenes/<scene>.json`), exit records (`exits.json`),
  auxiliary room script streams (`room_scripts.json`) and the world graph (`world_graph.json`).
- `graphics/` — CHR binaries (`chr/*.bin`), tilemaps (`tilemaps/<id>/` with tiles/attributes/collision bytes and `meta.json`),
  palettes (`palettes.json`), player sprite tables/animations (`sprites/`), decoration tables (`decor/`),
  metasprite descriptors (`metasprites/metasprite_descriptors.json`) and `graphics_index.json`.
- `objects/` — world objects, per-room script handlers, decoded T13 records (`t13_records.json`) and T02 state cells.
- `items/` — T13 handler record map (`handler_table.json`), 32 item-handler descriptors (`item_handlers.json`),
  per-room item-use rules (`item_use_rules.json`) and decoded item records (`item_records.json`).
- `scripts/` — declarative tick program (`tick.json`), procedures (`procedures.json`), lookup table payloads
  (`tables/*.json`) and `script_index.json`.
- `physics/` — collision tables/formula (`collision.json`), RNG definition (`rng.json`), movement/animation
  data (`movement.json`) and camera parameters (`camera.json`).
- `audio/` — sound/music descriptor files (`assets/*.json`) and `audio_index.json` with the APU driver model.
- `metadata/` — resource index, world index, provenance, unresolved registry, completeness summary and the
  package manifest (`package_manifest.json`, written last; self-hash excluded).

All JSON documents carry a `schema` string of the form `phase14-package-*/1`; `metadata/package_schema.json` is a JSON Schema (Draft 2020-12) for `metadata/package_manifest.json`. Binary payloads are copied
byte-identically from the extracted Game IR assets. `metadata/package_manifest.json` lists every package file
with its SHA-256 and size.
