# Performance Benchmark and Optimization (Phase 36-39)

See `evidence/performance_report.json` for full raw data. Key measurements:

| Metric | v0.17.0 | v0.18.0 | v0.19.0 |
|---|---:|---:|---:|
| 1000-tick engine time (s) | 0.4562 | 0.4078 | 0.4061 |
| Room 0 load (s) | 0.20617 | 0.20481 | 0.20283 |
| Room 0x11 load (s) | 0.19263 | 0.21058 | 0.20084 |
| 20-frame render (s) | 0.6351 | 0.6109 | 0.6273 |

Ratios v0.19/v0.18: {"end_to_end_20_frames": 1.093, "render_20_frames": 1.027, "room_load": {"0x00": 0.99, "0x11": 0.954, "0x13": 0.969, "0x2F": 1.006}, "tick_ms": 0.996}.

Hot-path profile showed per-load jsonschema validation in `load_game_ir` and per-tick `state_hash`
`json.dumps` plus repeated accessor mask lookups dominated v0.18 cost. Safe optimizations applied:
loader validation cache keyed on path+mtime_ns+size, direct canonical JSON string in `state_hash`
(byte-identical), precomputed variable masks / direct dict access, cached input action tables, and
direct audio-state load/store. Correctness is pinned by hash-equivalence tests, pinned historical
hashes, and identical v0.18/v0.19 core/event streams on the dynamic CHR scenario.
