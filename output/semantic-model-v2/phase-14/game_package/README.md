# Phase 14 Extracted Game Package

ROM-independent component package extracted from The Fantastic Adventures of Dizzy (USA) ROM via Game IR v0.13.0.

- `world/` rooms, exits, transitions, world graph, room script streams
- `graphics/` CHR, tilemaps, palettes, sprites, animations, metasprites
- `objects/` world objects, script handlers, T13/T02 data
- `items/` item records, 32 handler descriptors, handler table, item-use rules
- `scripts/` tick/procedures programs and lookup tables
- `physics/` collision, RNG, movement, camera
- `audio/` extracted sound/music data and APU driver model
- `metadata/` provenance, completeness, resource/world indexes, unresolved registry, package manifest
- `docs/` format, provenance and completeness documentation

Start with `docs/PACKAGE_FORMAT.md` and `metadata/package_manifest.json`.
