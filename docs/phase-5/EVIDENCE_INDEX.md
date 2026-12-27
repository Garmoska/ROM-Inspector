# Evidence Index — Phase 5 Semantic Reconstruction Pilot

Subsystem: **NES scene/room loading and graphics data pipeline** of *The Fantastic Adventures of Dizzy (USA) (Aladdin Compact Cartridge) (Unl)* (mapper 71 submapper 0).

This index lists exact artifacts, hashes, bank-qualified address ranges, stream extents, runtime slices, CDL ranges and verification procedures used for `SEMANTIC_RECONSTRUCTION_REPORT.md` and `semantic_model.json`.

---

## 0. Integrity statement and method

- **No application source code, mapper profile/canonical address model, Ghidra project/MCP configuration, ROM, FCEUX installation, or previous analysis run was modified.** New repository files exist only under `docs/phase-5/`; the only other repository edit is the requested documentation cleanup in `docs/phase-4/SEMANTIC_RECONSTRUCTION_REPORT.md`.
- All artifacts below are **pre-existing** in `input/`, `output/analysis-run-v2/`, `output/phase-3a-external-tools/`, and prior reports.
- Static analysis used the existing PRG image (`EV07`) and existing deterministic Python modules (`src/rom_inspector/cpu6502.py` opcode table/decoder, `src/rom_inspector/cdl.py` flag semantics) plus one-off in-memory scripts. No file was added to `src/` or `tests/`.
- A small 6502 emulator/decoder harness was created **outside the repository** in the OS temp directory and used only to re-execute existing fixed-bank routines (`$D98B`, `$FA45/$FA86/$FA94`, `$DE1C/$DEBF`, `$BDD6/$DA5A/$DA92`) against the existing PRG bytes, logging PPU register writes. It did not modify any repository file; the algorithms and expected outputs are recorded in §3/§5/§7 so they can be reproduced independently.
- No live Ghidra MCP backend was started in this phase; existing bank-aware exports/decompilations were read only. This avoids further Ghidra project index timestamp effects (Phase 4 I11 remains as documented).

Address math used throughout (from `bank_map.json`):

- Switchable banks 0–14: `bank_offset = cpu - 0x8000`; `prg_offset = physical_bank * 0x4000 + bank_offset`; `file_offset = 0x10 + prg_offset`.
- Fixed bank 15: `bank_offset = cpu - 0xC000`; `prg_offset = 0x3C000 + bank_offset`; `file_offset = 0x10 + prg_offset`.
- All listed ranges are inclusive; `size_bytes = cpu_end - cpu_start + 1`.

---

## 1. Primary evidence artifacts

| Ref | Path | Role / key contents | SHA-256 (where computed) |
|---|---|---|---|
| EV01 | `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | Target ROM (262,160 B: 16 B NES 2.0 header + 256 KiB PRG) | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| EV02 | `output/phase-3a-external-tools/cdl-integration-run/bank_map.json` | Canonical five-field mapper-71 address model (schema `rom-inspector-address-model/1`) | — |
| EV03 | `output/phase-3a-external-tools/cdl-integration-run/cross_bank_resolution.json` | Static bank-state resolution sites S001–S021; S009_EF2B/S010_EF3D CONFIRMED; S011/S012 UNRESOLVED (see I02) | — |
| EV04 | `output/analysis-run-v2/ghidra/export/ghidra_bank_functions.json` | Script-time overlay function ranges; `body_size` inconsistencies documented in I03 | — |
| EV05 | `output/analysis-run-v2/ghidra/export/ghidra_bank_sites.json` | Bank-qualified overlay call sites | — |
| EV06 | `output/analysis-run-v2/ghidra/export/decompile_bank08_FUN_92aa.c`, `decompile_bank00_FUN_8001.c`, `decompile_bank12_FUN_b500.c`, `decompile_bank12_FUN_9edb.c`, `decompile_bank01_FUN_8650.c` | Existing decompilations inspected for orientation; raw bytes used where truncated/artefacted | — |
| EV07 | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144-byte PRG image used for all byte disassembly/table parsing/decoder verification | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| EV08 | `output/phase-3a-external-tools/cdl/dizzy_session.cdl` + `output/phase-3a-external-tools/cdl-integration-run/cdl_analysis.json` | FCEUX CDL capture and canonical analysis; per-physical-bank code/data coverage | CDL `cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918`; analysis `f9c5a2c9fdb667402bd02b0a81b7d22625ff5c84847cfbfff75257473a9199e9` |
| EV09 | `output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson` (+ `bank_trace_summary.json`, `bank_trace_header.json`) | 56,846 events: 45,213 EXEC, 11,581 mapper_write, 52 watchpoint; active_bank/cycle/frame/registers | `1f24a5d585f75141f89600131dbb536f2c39afd2eb70d11f4b2e111d999f98b3` |
| EV10 | `output/phase-3a-external-tools/cdl-integration-run/traces/cross_bank_runtime_evidence.json` | Per-site static/dynamic join | `08ee03e06e279c490dc3a2d89814a689814dc59df0819c714f60d13eb934b41f` |
| EV11 | `output/phase-3a-external-tools/cdl-integration-run/traces/runtime_state.json` | Register snapshots, mapper writes, inputs, PPU/IO counters | `b8e06a53eb49809643a550e09e4a1fc68cad88d73a4c6d92012e56609615405c` |
| EV12 | `output/analysis-run-v2/traces/ram_frame_0240.bin`, `_0600.bin`, `_0960.bin`, `_1200.bin` | 2,048-byte CPU RAM snapshots | 240 `9d0511613c04cd7c042ae2fc4807126f0c21c5a0e5c44be29f24e895da7ecbb6`; 600 `fac5f4803e3b2a7f7470396d47a0512a8db87c2cbc4fa8a3dd0b6f6769757c2b`; 960 `2334eb15afe179f7854def794baec8365ae5dd50408ac2e504bb05d5e99a65d3`; 1200 `00fefb5abf5856abd4127ae25c0ef66fd6ac7f057540d1610d50416e25849f8f` |
| EV13 | `output/analysis-run-v2/traces/nametable_frame_0960.bin` (4096 B), `chr_pattern_frame_0960.bin` (8192 B), `palette_frame_0960.bin` (32 B); same files at frames 240/600/1200 | PPU memory captures used for byte-exact checks | nt960 `cd0d135d1d83dc699cc1c3ea95ca449e0d62444e6e8d1fbd366ab133bc8a6156`; chr960 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`; pal960 `1ba0096d00bbed08c6416ab27c96ee34a7b3078880da95fad965157e10ff9d73` |
| EV14 | `output/analysis-run-v2/traces/mapper_writes.log` | Legacy mapper log (full-run events in EV09 used instead) | — |
| EV15 | `output/phase-3a-external-tools/cdl-integration-run/disassembly/fixed_bank_recursive.asm` | Fixed-bank recursive disassembly; cross-checked with raw byte disassembly | — |
| EV16 | `output/analysis-run-v2/screenshots/fceux_frame_0240.png`, `_0360.png`, `_0600.png`, `_0720.png`, `_0780.png`, `_0900.png`, `_0960.png`, `_1140.png`, `_1200.png` | Screenshots for screen context (logo, title, narration, room) | — |
| EV17 | `output/analysis-run/gameplay_findings.json` | PoC findings G1–G15 and screenshot timeline | — |
| EV18 | `docs/phase-4/SEMANTIC_RECONSTRUCTION_REPORT.md`, `docs/phase-4/semantic_model.json`, `docs/phase-4/EVIDENCE_INDEX.md` | Phase 4 sound-engine model; context for `$92AA`, bank-8 `$8001/$904D`, `$EFF0`, bank-0 `$8001` | — |
| EV19 | `PHASE_2_FINAL_REPORT.md`, `docs/phase-1.5/MAPPER_AWARE_GHIDRA_EXPERIMENT.md` | Bank-aware design/prior evidence notes | — |
| EV20 | Derived static analysis and decoder emulation (this phase, over EV07) | Byte disassembly; table parsing; exact state-machine/stub execution of `$D98B`, `$FA45/$FA86/$FA94`, `$DE1C/$DEBF`, `$BDD6/$DA5A/$DA92`; room-renderer arithmetic; byte comparisons with EV12/EV13 | — |
| EV21 | `output/phase-3a-external-tools/cdl-integration-run/metadata.json`, `ROM_ANALYSIS_REPORT.md` | Run metadata/provenance; ROM hash unchanged | — |
| EV22 | `output/analysis-run-v2/traces/cpu_trace_*.txt`, `runtime_state.txt` | Short dense CPU traces (frames 1, 19–22, 620, 900, 1060) and legacy state text | — |

RAM/PPU capture note: `nametable_frame_*.bin` is 4096 bytes covering PPU `$2000–$2FFF` (with vertical mirroring, `$2800–$2FFF` repeats `$2000–$27FF`). `chr_pattern_frame_*.bin` is 8192 bytes covering CHR-RAM `$0000–$1FFF`. `palette_frame_*.bin` is 32 bytes `$3F00–$3F1F`.

---

## 2. Canonical address table (functions, tables, data blocks)

### 2.1 Functions (inclusive ranges)

| Function ID | Bank | CPU range | Offsets | PRG offsets | File offsets | Size |
|---|---|---|---|---|---|---|
| `fn_transition_entry` | 15 | `$EF14–$EF5C` | `0x2F14–0x2F5C` | `0x3EF14–0x3EF5C` | `0x3EF24–0x3EF6C` | 73 B |
| `fn_main_loop_scene_update` | 15 | `$EF5D–$EFEF` | `0x2F5D–0x2FEF` | `0x3EF5D–0x3EFEF` | `0x3EF6D–0x3EFFF` | 147 B |
| `fn_scene_frame_dispatch` | 15 | `$CFC6–$CFF4` | `0x0FC6–0x0FF4` | `0x3CFC6–0x3CFF4` | `0x3CFD6–0x3D004` | 47 B |
| `fn_select_bank_bus_safe` | 15 | `$D519–$D51D` | `0x1519–0x151D` | `0x3D519–0x3D51D` | `0x3D529–0x3D52D` | 5 B |
| `fn_ppu_command_stream_decoder` | 15 | `$D98B–$DA59` | `0x198B–0x1A59` | `0x3D98B–0x3DA59` | `0x3D99B–0x3DA69` | 207 B |
| `fn_vram_queue_append` | 15 | `$DA5A–$DA91` | `0x1A5A–0x1A91` | `0x3DA5A–0x3DA91` | `0x3DA6A–0x3DAA1` | 56 B |
| `fn_vram_queue_flush` | 15 | `$DA92–$DAF3` | `0x1A92–0x1AF3` | `0x3DA92–0x3DAF3` | `0x3DAA2–0x3DB03` | 98 B |
| `fn_fa45_table_chr_block_loader` | 15 | `$FA45–$FA85` | `0x3A45–0x3A85` | `0x3FA45–0x3FA85` | `0x3FA55–0x3FA95` | 65 B |
| `fn_fa86_nametable_block_entry` | 15 | `$FA86–$FA93` | `0x3A86–0x3A93` | `0x3FA86–0x3FA93` | `0x3FA96–0x3FAA3` | 14 B |
| `fn_fa94_bitstream_block_decoder` | 15 | `$FA94–$FBDB` | `0x3A94–0x3BDB` | `0x3FA94–0x3FBDB` | `0x3FAA4–0x3FBEB` | 328 B |
| `fn_f9ee_intro_nametable_trampoline` | 15 | `$F9EE–$F9F4` | `0x39EE–0x39F4` | `0x3F9EE–0x3F9F4` | `0x3F9FE–0x3FA04` | 7 B |
| `fn_de1c_table_chr_block_loader` | 15 | `$DE1C–$DE4B` | `0x1E1C–0x1E4B` | `0x3DE1C–0x3DE4B` | `0x3DE2C–0x3DE5B` | 48 B |
| `fn_debf_tile_rle_decoder` | 15 | `$DEBF–$DF1D` | `0x1EBF–0x1F1D` | `0x3DEBF–0x3DF1D` | `0x3DECF–0x3DF2D` | 95 B |
| `fn_dea2_banked_chr_copy` | 15 | `$DEA2–$DEBA` | `0x1EA2–0x1EBA` | `0x3DEA2–0x3DEBA` | `0x3DEB2–0x3DECA` | 25 B |
| `fn_df1e_palette_trampoline` | 15 | `$DF1E–$DF2B` | `0x1F1E–0x1F2B` | `0x3DF1E–0x3DF2B` | `0x3DF2E–0x3DF3B` | 14 B |
| `fn_c1e3_load_initial_chr_blocks` | 15 | `$C1E3–$C1FE` | `0x01E3–0x01FE` | `0x3C1E3–0x3C1FE` | `0x3C1F3–0x3C20E` | 28 B |
| `fn_c19f_hud_palette_setup` | 15 | `$C19F–$C1CF` | `0x019F–0x01CF` | `0x3C19F–0x3C1CF` | `0x3C1AF–0x3C1DF` | 49 B |
| `fn_room_header_parse_and_render` | 15 | `$C500–$C712` | `0x0500–0x0712` | `0x3C500–0x3C712` | `0x3C510–0x3C722` | 531 B |
| `fn_room_column_queue_builder` | 15 | `$C88D–$C936` | `0x088D–0x0936` | `0x3C88D–0x3C936` | `0x3C89D–0x3C946` | 170 B |
| `fn_room_block_descriptor_fetch` | 15 | `$C937–$C9C3` | `0x0937–0x09C3` | `0x3C937–0x3C9C3` | `0x3C947–0x3C9D3` | 141 B |
| `fn_room_scroll_streamer` | 15 | `$C9C4–$CB59` | `0x09C4–0x0B59` | `0x3C9C4–0x3CB59` | `0x3C9D4–0x3CB69` | 406 B |
| `fn_room_transition_table_scan` | 15 | `$C713–$C73B` | `0x0713–0x073B` | `0x3C713–0x3C73B` | `0x3C723–0x3C74B` | 41 B |
| `fn_room_script_lookup` | 15 | `$F883–$F8E5` | `0x3883–0x38E5` | `0x3F883–0x3F8E5` | `0x3F893–0x3F8F5` | 99 B |
| `fn_nmi_handler` | 15 | `$D427–$D518` | `0x1427–0x1518` | `0x3D427–0x3D518` | `0x3D437–0x3D528` | 242 B |
| `fn_d3bd_reset_ppu_state` | 15 | `$D3BD–$D3E4` | `0x13BD–0x13E4` | `0x3D3BD–0x3D3E4` | `0x3D3CD–0x3D3F4` | 40 B |
| `fn_d3a1_apply_ppu_shadows` | 15 | `$D3A1–$D3BC` | `0x13A1–0x13BC` | `0x3D3A1–0x3D3BC` | `0x3D3B1–0x3D3CC` | 28 B |
| `fn_d3e5_set_sprite0` | 15 | `$D3E5–$D3F3` | `0x13E5–0x13F3` | `0x3D3E5–0x3D3F3` | `0x3D3F5–0x3D403` | 15 B |
| `fn_oam_clear_and_dma` | 15 | `$DD39–$DD58` | `0x1D39–0x1D58` | `0x3DD39–0x3DD58` | `0x3DD49–0x3DD68` | 32 B |
| `fn_hud_scroll_split_helper_a` | 15 | `$C01A–$C041` | `0x001A–0x0041` | `0x3C01A–0x3C041` | `0x3C02A–0x3C051` | 40 B |
| `fn_hud_sprite_x_fixup` | 15 | `$C100–$C13E` | `0x0100–0x013E` | `0x3C100–0x3C13E` | `0x3C110–0x3C14E` | 63 B |
| `fn_hud_sprite_oam_builder` | 15 | `$C042–$C0AE` | `0x0042–0x00AE` | `0x3C042–0x3C0AE` | `0x3C052–0x3C0BE` | 109 B |
| `fn_curtain_raster_helper_ntsc` | 8 | `$8001–$80BD` | `0x0001–0x00BD` | `0x20001–0x200BD` | `0x20011–0x200CD` | 189 B |
| `fn_playfield_frame_renderer_ntsc` | 8 | `$80E7–$82A7` | `0x00E7–0x02A7` | `0x200E7–0x202A7` | `0x200F7–0x202B7` | 449 B |
| `fn_curtain_raster_helper_pal` | 8 | `$904D–$90F8` | `0x104D–0x10F8` | `0x2104D–0x210F8` | `0x2105D–0x21108` | 172 B |
| `fn_playfield_frame_renderer_pal` | 8 | `$90F9–$92A9` | `0x10F9–0x12A9` | `0x210F9–0x212A9` | `0x21109–0x212B9` | 433 B |
| `fn_intro_curtain_loader` | 8 | `$92AA–$93A1` | `0x12AA–0x13A1` | `0x212AA–0x213A1` | `0x212BA–0x213B1` | 248 B |
| `fn_game_init_bank0` | 0 | `$8001–$812F` | `0x0001–0x012F` | `0x00001–0x0012F` | `0x00011–0x0013F` | 303 B |
| `fn_room_change_commit_bank0` | 0 | `$83E9–$8443` | `0x03E9–0x0443` | `0x003E9–0x00443` | `0x003F9–0x00453` | 91 B |
| `fn_room_enter_bank0` | 0 | `$8444–$852C` | `0x0444–0x052C` | `0x00444–0x0052C` | `0x00454–0x0053C` | 233 B |
| `fn_room_table_init_bank0` | 0 | `$882D–$888C` | `0x082D–0x088C` | `0x0082D–0x0088C` | `0x0083D–0x0089C` | 96 B |
| `fn_room_object_setup_bank0` | 0 | `$888D–$891F` | `0x088D–0x091F` | `0x0088D–0x0091F` | `0x0089D–0x0092F` | 147 B |
| `fn_room_object_tile_copy_bank0` | 0 | `$8920–$8965` | `0x0920–0x0965` | `0x00920–0x00965` | `0x00930–0x00975` | 70 B |
| `fn_room_script_dispatch_bank1` | 1 | `$8650–$86CD` | `0x0650–0x06CD` | `0x04650–0x046CD` | `0x04660–0x046DD` | 126 B |
| `fn_room_palette_builder_bank1` | 1 | `$BDD6–$BE6D` | `0x3DD6–0x3E6D` | `0x07DD6–0x07E6D` | `0x07DE6–0x07E7D` | 152 B |
| `fn_room_frame_handler_a_bank1` | 1 | `$9365–$93C9` | `0x1365–0x13C9` | `0x05365–0x053C9` | `0x05375–0x053D9` | 101 B |
| `fn_room_frame_handler_b_bank1` | 1 | `$93CA–$942E` | `0x13CA–0x142E` | `0x053CA–0x0542E` | `0x053DA–0x0543E` | 101 B |
| `fn_room_init_handler_b_bank1` | 1 | `$942F–$9453` | `0x142F–0x1453` | `0x0542F–0x05453` | `0x0543F–0x05463` | 37 B |
| `fn_logo_screen_bank12` | 12 | `$B500–$B679` | `0x3500–0x3679` | `0x33500–0x33679` | `0x33510–0x33689` | 378 B |
| `fn_logo_sprite_anim_helper_bank12` | 12 | `$B67A–$B7FC` | `0x367A–0x37FC` | `0x3367A–0x337FC` | `0x3368A–0x3380C` | 387 B |
| `fn_logo_sprite_builder_bank12` | 12 | `$B7FD–$B87C` | `0x37FD–0x387C` | `0x337FD–0x3387C` | `0x3380D–0x3388C` | 128 B |

### 2.2 Tables and data blocks (inclusive ranges)

| ID | Bank | CPU range | PRG offsets | File offsets | Size | Summary |
|---|---|---|---|---|---|---|
| T01 `room_pointer_table` | 1 | `$8003–$8068` | `0x04003–0x04068` | `0x04013–0x04078` | 102 B | 51 room-header pointers |
| T02 `room_script_table` | 1 | `$86CE–$8AB1` | `0x046CE–0x04AB1` | `0x046DE–0x04AC1` | 996 B | 332×3 [room,index,param] |
| T03 `per_frame_handler_dispatch` | 1 | `$9F8C–$9FA5` | `0x05F8C–0x05FA5` | `0x05F9C–0x05FB5` | 26 B | 13×2 pointers |
| T04 `init_handler_dispatch` | 1 | `$9FA9–$9FC2` | `0x05FA9–0x05FC2` | `0x05FB9–0x05FD2` | 26 B | 13×2 pointers |
| T05 `room0_header_block` | 1 | `$9FC6–$A046` | `0x05FC6–0x06046` | `0x05FD6–0x06056` | 129 B | header+subtable+CHR list+text |
| T06 `room0_palette_block` | 1 | `$B980–$B9A9` | `0x07980–0x079A9` | `0x07990–0x079B9` | 42 B | 3 B + 3×13 B palette variants |
| T07 `room0_map_data` | 2 | `$8001–$805A` | `0x08001–0x0805A` | `0x08011–0x0806A` | 90 B | 6×15 map bytes |
| T08 `room_descriptor_table` | 5 | `$8001–$86A4` | `0x14001–0x146A4` | `0x14011–0x146B4` | 1,700 B | 100×17 observed extent |
| T09 `curtain_offset_table` | 8 | `$80BE–$80E6` | `0x200BE–0x200E6` | `0x200CE–0x200F6` | 41 B | scanline offset bytes |
| T10 `curtain_ppu_tables` | 15 | `$FD00–$FEFF` | `0x3FD00–0x3FEFF` | `0x3FD10–0x3FF0F` | 512 B | two 256-byte address tables |
| T11 `fa45_table` | 15 | `$F9FD–$FA44` | `0x3F9FD–0x3FA44` | `0x3FA0D–0x3FA54` | 72 B | 18×4 records |
| T12 `de1c_table` | 15 | `$DD59–$DE1B` | `0x3DD59–0x3DE1B` | `0x3DD69–0x3DE2B` | 195 B | 39×5 records |
| T13 `fixed_room_object_table` | 15 | `$F599–$F81D` | `0x3F599–0x3F81D` | `0x3F5A9–0x3F82D` | 645 B | 65 iterations (last overlaps `$F81A` code) |
| T14 `room_alpha_c200_table` | 15 | `$C200–$C2FF` | `0x3C200–0x3C2FF` | `0x3C210–0x3C30F` | 256 B | per-room index/selector |
| D30 `stream_82a8` | 8 | `$82A8–$82DB` | `0x202A8–0x202DB` | `0x202B8–0x202EB` | 52 B | D98B palette/clear stream |
| D31 `stream_82dc` | 8 | `$82DC–$892A` | `0x202DC–0x2092A` | `0x202EC–0x2093A` | 1,615 B | FA94 two-nametable stream (128 units) |
| D32 `stream_892b` | 8 | `$892B–$892E` | `0x2092B–0x2092E` | `0x2093B–0x2093E` | 4 B | DEBF inline tiles (DE1C 7/8) |
| D33 `stream_892f` | 8 | `$892F–$904C` | `0x2092F–0x2104C` | `0x2093F–0x2105C` | 1,822 B | FA94 font stream (250 units) |
| D34 `stream_c18a` | 15 | `$C18A–$C19E` | `0x3C18A–0x3C19E` | `0x3C19A–0x3C1AE` | 21 B | D98B fill `$DF` |
| D35 `stream_d245` | 15 | `$D245–$D2E3` | `0x3D245–0x3D2E3` | `0x3D255–0x3D2F3` | 159 B | D98B HUD layout |
| D36 `stream_c1d0` | 15 | `$C1D0–$C1E2` | `0x3C1D0–0x3C1E2` | `0x3C1E0–0x3C1F2` | 19 B | D98B sprite palettes |
| D37 `bank7_chr_8001` | 7 | `$8001–$8B3D` | `0x1C001–0x1CB3D` | `0x1C011–0x1CB4D` | 2,877 B | 208 tiles → `$1000–$1CFF` |
| D38 `bank7_chr_8c5b` | 7 | `$8C5B–$8ED5` | `0x1CC5B–0x1CED5` | `0x1CC6B–0x1CEE5` | 635 B | 46 tiles → `$1D20–$1FFF` |
| D39 `bank7_chr_8ed6` | 7 | `$8ED6–$95D4` | `0x1CED6–0x1D5D4` | `0x1CEE6–0x1D5E4` | 1,791 B | 127 tiles → `$0000–$07EF` |
| D40 `bank7_chr_957c` | 7 | `$957C–$97B6` | `0x1D57C–0x1D7B6` | `0x1D58C–0x1D7C6` | 571 B | 39 tiles → `$0820–$0A8F` |
| D41 `bank7_chr_9cd7` | 7 | `$9CD7–$9D50` | `0x1DCD7–0x1DD50` | `0x1DCE7–0x1DD60` | 122 B | 8 tiles → `$0CF0–$0D6F` (first 62 B reused) |
| D42 `bank7_chr_9d15` | 7 | `$9D15–$9D50` | `0x1DD15–0x1DD50` | `0x1DD25–0x1DD60` | 60 B | 4 tiles → `$0D30–$0D6F` |
| D43 `bank7_chr_b563` | 7 | `$B563–$B6DE` | `0x1F563–0x1F6DE` | `0x1F573–0x1F6EE` | 380 B | 26 tiles → `$0AF0–$0B8F` |
| D44 `bank7_chr_9578` | 7 | `$9578–$957B` | `0x1D578–0x1D57B` | `0x1D588–0x1D58B` | 4 B | 2 tiles → `$0800–$081F` (DE1C 4) |
| D45 `bank1_chr_9578` | 1 | `$9578–$9587` | `0x05578–0x05587` | `0x05588–0x05597` | 16 B | 2 tiles → `$0800` (DE1C 6; overwritten) |
| D46 `bank3_chr_8004` | 3 | `$8004–$800B` | `0x0C004–0x0C00B` | `0x0C014–0x0C01B` | 8 B | 4 tiles → `$0D70/$0DB0/$0DF0/$0E30` |
| D47 `bank3_chr_8613` | 3 | `$8613–$8648` | `0x0C613–0x0C648` | `0x0C623–0x0C658` | 54 B | 4 tiles → `$0E70–$0EAF` |
| D48 `room0_text` | 1 | `$A004–$A046` | `0x06004–0x06046` | `0x06014–0x06056` | 67 B | encoded text (not read in session) |
| D49 `room0_subtable_c9` | 1 | `$9FDC–$9FED` | `0x05FDC–0x05FED` | `0x05FEC–0x05FFD` | 18 B | aux subtable (read; role unresolved) |
| D50 `room0_chr_list` | 1 | `$9FEE–$A003` | `0x05FEE–0x06003` | `0x05FFE–0x06013` | 22 B | 4×5-byte entries + FF + 00 |

---

## 3. Graphics formats and decoder verification

### 3.1 `$D98B` PPU command stream (GF01)

Exact command semantics from raw disassembly `$D98B–$DA59`:
- `0x00` → RTS (end stream).
- `0x01–0x7F` → literal byte written to `$2007` (`PPUDATA`).
- `0x80–0xEF` → set PPU address: high = `byte & 0x7F`, low = next stream byte; two `$2006` writes.
- `0xF0–0xF9` → read next two bytes (lo,hi) as a new 16-bit stream pointer and continue there.
- `0xFA` (and `0xF8`) → add `$20` (or `$08` for `$F8`) to current PPU address low byte.
- `0xFC <count>` … `0xFB` → repeat the enclosed command block `<count>` times (stack-based; nested repeats used in `$82A8`).
- `0xFD <count> <bytes>` → copy `count` literal bytes to `$2007`.
- `0xFE` → toggle PPUCTRL nametable select bit (`$07 ^= 4; STA $2000`).
- `0xFF <lo> <hi>` → call sub-stream at pointer, then resume.

Emulated streams and PPU write counts (exact output compared where a capture exists):

| Stream | Pointer/bank | Source bytes | Writes | Result / check |
|---|---|---|---|---|
| D30 `$82A8` | bank 8 `$82A8–$82DB` (52 B) | terminator `00` at `$82DB` | 2,188 (2176 NT/attr + 12 palette) | palette `$3F00-$3F07 = 0D 06 16 26 0D 0D 0D 0D`, `$3F10-$3F13 = 0D`; clears/initializes nametable regions |
| D34 `$C18A` | fixed `$C18A–$C19E` (21 B) | terminator `$C19E` | 2,048 | `$2000–$27FF` all `$DF` (matches frame-960 rows24-29/ NT1 rows0-23 after room/HUD overlays) |
| D35 `$D245` | fixed `$D245–$D2E3` (159 B) | terminator `$D2E3` | 176 | addresses `$2700–$279F` (160 B, HUD rows 24-28) and `$27F0–$27FF` (16 attribute bytes); 170/176 match frame-960 capture; 6 cells differ (U03) |
| D36 `$C1D0` | fixed `$C1D0–$C1E2` (19 B) | terminator `$C1E2` | 16 | sprite palette `$3F10-$3F1F = 0D 0D 10 20 0D 0D 15 26 0D 06 16 26 0D 0D 10 23` |

### 3.2 `$DEBF` 16-byte tile-row RLE (GF02)

Exact state-machine translation of `$DEBF–$DF1D`, verified against frame-960 CHR:

```text
for each tile (16 bytes):
  ctrl = src[ptr]; r34 = ctrl & 0x0F; r35 = (ctrl >> 4) + 1; X = 16
  loop:
    ptr += 1; a = src[ptr]; out.write(a)     # literal byte
    r35 -= 1
    if r35 != 0: X -= 1; if X != 0: continue else row_end
    # r35 == 0: last literal -> repeats
    X -= 1; if X == 0: row_end
    out.write(a)                              # repeat copy
    r34 -= 1
    if r34 != 0: loop back to X-=1/write repeat (repeat while r34 != 0 and X != 0)
    else: X -= 1; if X != 0 continue else row_end
  row_end: ptr += 1
```

Important quirk: if repeats complete while `X != 0`, the decoder continues reading subsequent source bytes as literals (`r35` wraps 0→0xFF) until the 16-byte row fills. Control byte = high nibble literal count−1, low nibble repeat count (0 repeats until row fills). Verified blocks:

| Block | Bank/source | Source bytes used | Output | Tiles | Frame-960 match |
|---|---|---|---|---|---|
| DE1C(0) | bank7 `$8C5B–$8ED5` | 635 | `$1D20–$1FFF` | 46 | 736/736 B |
| DE1C(1) | bank7 `$8ED6–$95D4` | 1,791 | `$0000–$07EF` | 127 | 2,032/2,032 B |
| DE1C(2) | bank7 `$957C–$97B6` | 571 | `$0820–$0A8F` | 39 | 624/624 B |
| DE1C(3) | bank7 `$9CD7–$9D50` | 122 | `$0CF0–$0D6F` | 8 | 128/128 B |
| Room list 1 | bank7 `$8001–$8B3D` | 2,877 | `$1000–$1CFF` | 208 | 3,328/3,328 B |
| Room list 2 | bank7 `$9CD7–$9D14` | 62 | `$0CF0–$0D2F` | 4 | 64/64 B |
| Room list 3 | bank7 `$9D15–$9D50` | 60 | `$0D30–$0D6F` | 4 | 64/64 B |
| Room list 4 | bank7 `$B563–$B6DE` | 380 | `$0AF0–$0B8F` | 26 | 416/416 B |
| DE1C(4) | bank7 `$9578–$957B` | 4 | `$0800–$081F` | 2 | 32/32 B |
| DE1C(6) | bank1 `$9578–$9587` | 16 | `$0800–$081F` | 2 | 0/32 (overwritten by DE1C(4)) |
| Object slot 0..3 | bank3 `$8004–$800B` | 8 | `$0D70,$0DB0,$0DF0,$0E30` | 4 each | 64/64 B each |
| Room entry 9 | bank3 `$8613–$8648` | 54 | `$0E70–$0EAF` | 4 | 64/64 B |

Covered CHR bytes = 7,616; all 7,616 match captured `chr_pattern_frame_0960.bin`. Uncovered = 576 B (`$07F0–$07FF`, `$0A90–$0AEF`, `$0C90–$0CEF`, `$0EB0–$0FFF`, `$1D00–$1D1F`) — stale from prior screens. Transition DE1C(7)/(8) from bank8 `$892B`: 2 source bytes → 16 bytes `$80` at `$1FF0–$1FFF`; 4 source bytes → 32 bytes `$80` at `$0000–$001F` (later overwritten by gameplay CHR blocks).

### 3.3 `$FA94` bit-packed 16-byte-unit stream (GF03)

- First byte = number of 16-byte units.
- Bit reader uses sentinel-bit buffer `$34` with helpers `$FB60`, `$FB70`, `$FB95`, `$FBAB`; per-lane state in zero-page `$20–$2F` (initialised from tables `$FBDC–$FBEE` when initial bit = 0); each unit produces 8 immediate bytes via `$36` then 8 buffered bytes via `$0719[7..0]` written in reverse; output through `$2007`.
- Emulated outputs: `$82DC` (first byte `$80` = 128 units) → 2,048 bytes to `$2000–$27FF`; `$892F` (first byte `$FA` = 250 units) → 4,000 bytes to `$1000–$1F9F`. Stream consumption: `$82DC` ends at `$892A` (pointer `$F7:$F6 + Y = $88DC + $4F = $892B`); `$892F` ends at `$904C` (pointer `$902F + $1E = $904D`). `$FA45` table indices 0–17 were emulated to valid PPU write ranges (see model JSON `graphics_formats` GF03/GF05).
- Token-level/adaptive lane grammar is only partly formalized (U04); top-level structure and byte output are observed/verified.

### 3.4 `$FA45` and `$DE1C` table record formats (GF05/GF06)

- **T11 `$F9FD–$FA44` (18×4):** `[src_lo, src_hi, addr_unit, bank_region]`; bank = `bank_region & 0x0F`; region bit = `(bank_region >> 7) & 1`; PPU address = `(((region<<4) | (addr_unit>>4)) << 8) | ((addr_unit<<4) & 0xFF)`.
- **T12 `$DD59–$DE1B` (39×5):** `[src_lo, src_hi, addr_unit, tile_count, bank_region]`; same PPU address formula; `tile_count` decoded by `$DEBF`.
- **Room inline CHR list (GF08, T05 `$9FEE–$A003`):** 5-byte entries `[bank, tile_count, addr_unit, src_lo, src_hi]`; region selector `$36` starts 1 (PPU `$1000` region); `0xFF` decrements `$36` (to `$0000` region); `0x00` terminates.

### 3.5 VRAM queue format (GF07)

Buffer at `$0100`, write offset `$14`. Records: `[optional 0x01][ppu_hi][ppu_lo][len][data…]`. Type 0 writes with current PPUCTRL; type 1 sets `PPUCTRL = ($09 ^ 4) | 0x80` (nametable toggle; increment 32 when `$09=0`), writes, restores `$09 | 0x80`. `$DA5A` appends; `$DA92` flushes and resets `$0100[0]=0`, `$14=0`.

---

## 4. Static resolver and Ghidra export notes

- `S009_EF2B` (CONFIRMED): caller fixed `$EF2B` `JSR $92AA`, bank 8 selected at `$EF28 STA $C012=8`; runtime mapper write `$C012←0x08` at `pc_sampled $EF2B` frame 619.
- `S010_EF3D` (CONFIRMED): caller fixed `$EF3D` `JSR $8001`, bank 0 selected at `$EF30 STA $C00A=0`; targets bank-0 `$8001–$812F`.
- `S011_EF40` (UNRESOLVED in artifact): `JSR $882D`; byte disassembly shows bank 0 selected at `$EF30` with no intervening bank write; CDL bank-0 code `$882D–$8925` executed; model edge CE03 labelled STRONGLY INFERRED.
- `S012_EF4B` (UNRESOLVED in artifact): `JSR $8444`; same manual resolution to bank 0; CDL bank-0 code `$8444–$852C` executed; edge CE06 labelled STRONGLY INFERRED.
- Ghidra export `body_size` vs range mismatches (I03): `bank08_FUN_80e7` 431 vs 449; `bank01_FUN_8650` 53 vs 63; `bank08_FUN_93a2` 1,366 vs 1,436; `bank11_FUN_bbb6` 206 vs 551; `bank12_FUN_9edb` 667 vs 4,028. Ranges used in this model are inclusive endpoints from raw disassembly.
- Flat Ghidra alias: bank 0 occupies `$8000–$BFFF` in the flat 32 KiB image; all switchable-window functions in `semantic_model.json` carry physical bank numbers and were verified via overlay exports or raw bank-relative PRG bytes.

---

## 5. Runtime trace slices and mapper-write correlation

### 5.1 Transition and room-load mapper writes (from `bank_trace_events.ndjson`)

| Frame | Cycles / notes | Address ← value | `pc_sampled` | Interpretation |
|---|---|---|---|---|
| 617–619 | pre-transition NMI restores | `$C016←0x0C` (3 times) | `$D513` | Previous bank 12 title/screen restored by NMI |
| 619 | cycle 18429560 | `$C00A←0x00` | `$EEF3` | Return to bank 0 after bank-12 screen returns |
| 619 | cycle 18429688 | `$C012←0x08` | `$EF2B` | `$EF28` bank-8 select before `JSR $92AA` (S009) |
| 619 | watchpoint `bank8_92b2` | — | `$92B2` (50 hits, cap 50) | `$92AA` loop executing with bank 8 active |
| 620–843 | per-frame | `$C012←0x08` at `$D4F6` (NMI sound) etc. | `$D4F6`/`$D513` | `$92AA` active; bank 8 restored each NMI |
| 844 | | `$C00B←0x01` | `$F888` | `$F883` selects bank 1 for room script lookup |
| 844 | | `$C00A←0x00` | `$F8A3` | `$F883` restores bank 0 |
| 844 | | `$C00B←0x01` | `$C505` | `$C500` selects bank 1 for room header |
| 844–847 | 192 pairs | `$C00C←0x02` / `$C00F←0x05` | `$C90E` / `$D51D` | `$C88D` selects bank 2 for map read; `$C937` selects bank 5 for descriptors (6 bands × 32 columns) |
| 847 | 32× | `$C00A←0x00` | `$C674` | Second `$C500` loop selects bank 0 for `$8624/$8726/$C9C4` calls |
| 851/854/855 | 5× | `$C00B←0x01` | `$C6C7` | Inline CHR copy list selects bank 1 (entry reads) |
| 855 | | `$C00B←0x01` | `$DF23` | Palette trampoline selects bank 1 for `$BDD6` |
| 855 | | `$C00A←0x00` | `$DF2B` | Palette trampoline restores bank 0 |
| 856 | 5× | `$C00D←0x03` | `$D51D` | `$888D/$8920` bank-3 tile copies (4 HUD slots + room entry 9) |
| 858–1199 | 342× | `$C012←0x08` | `$CFE4` | Per-frame `$CFC6` selects bank 8 for `$80E7` |
| 858–1199 | 262× | `$C00A←0x00` | `$F4B7` | Bank-0 gameplay helper restore path |
| 1060–1144 | 108 pairs | `$C00C←0x02` / `$C00F←0x05` | `$C90E` / `$D51D` | Scroll streaming: 18 columns × 6 bands (total 300 pairs incl. initial 192) |

Dense EXEC windows: frames 1, 19–22, 620, 900, 1060 (2,000 entries each). Frame 620 bank-8 PCs `$92B2–$93EC` (polling loop/tail); frames 900/1060 bank-8 PCs `$93A2–$97DA` (sound driver). Room-load/renderer body PCs are not in dense windows (R14).

### 5.2 CDL coverage summary (EV08)

| Bank | Code bytes | Data bytes | Relevant observed ranges |
|---|---|---|---|
| 0 | 1,813 | 63 | code `$8001–$801A,$801D–$8136`, `$8444–$846C`, `$888D–$8925`; data `$86F5–$8725` (fixed? bank0 data run $86F5 is within bank0? actually CDL bank0 data `$86F5–$8725` belongs to table access via bank0 window), `$BDD9–$BDE2` |
| 1 | 468 | 124 | code `$8650–$86CD`, `$9167–$9179`, `$9365–$93AE`, `$93B1–$93BE`, `$93C7–$93F0`, `$93F7–$9413`, `$9416–$9423`, `$BDD6–$BE6D`; data `$8003–$8004`, `$86CE–$86D4`, `$9578–$9587`, `$9F90–$9F93`, `$9FAD–$9FB0`, `$9FC6–$A003`, `$B980–$B98F` |
| 2 | 0 | 78 | six 13-byte runs `$8002–$800E`, `$8011–$801D`, `$8020–$802C`, `$802F–$803B`, `$803E–$804A`, `$804D–$8059` |
| 3 | 0 | 62 | `$8004–$800B` (8 B), `$8613–$8648` (54 B) |
| 5 | 0 | 776 | `$8000–$86A4` (descriptor table reads) |
| 7 | 0 | 6,288 | `$8000–$8B3D`, `$8C5B–$97B6`, `$9CD7–$9D50`, `$B563–$B6DE` |
| 8 | 1,687 | 3,808 | code `$8001–$8090`, `$809E–$80BD`, `$80E7–$81ED`, `$8200–$82A7`, `$92AA–$9377`, `$937B–$93B8` (+ sound `$93CB–$988E`); data `$80BE–$80E6`, `$82A8–$904C`, sound tables |
| 12 | 2,379 | 3,199 | logo/title code incl. `$B500–$B647`, `$B663–$B87C`; data used by logo/title |
| 15 | 4,394 | 1,375 | code includes `$C19F–$C1CF`, `$C500–$C712`, `$C88D–$C9CE`, `$CFC6–$CFF4`, `$D3A1–$D3F3`, `$D427–$D518`, `$DD39–$DD58`, `$DE1C–$DF1D`, `$F883–$F8E5`, `$FA45–$FBDB`; data includes `$C18A–$C1E2` streams? data runs list in cdl_analysis |

Notes: CDL flags are cumulative/first-access-only; CHR-RAM is not persisted (chr_size=0). Absence of a CDL code flag for `$C713–$C73B`, `$83F2–$8443`, `$904D–$90F8`, `$90F9–$92A9` is corroborated by runtime absence of the corresponding mapper/input paths.

---

## 6. RAM fields and PPU-capture comparison

### 6.1 Key RAM values at frames 960 / 1200 (EV12)

- Frame 960: `$93=00`, `$4B=0F`, `$1B=05`, `$50/$51=01 80`, `$52/$53=0A 80`, `$4E=09`, `$4F=20`, `$54/$55=20 20`, `$56/$57=C8 23`, `$5E/$5F=01 80`, `$5A?`, `$CD/$CE=83 B9`, `$03BD/$03BE=04 A0`, `$03DB-$03DE=3C C7 3F C7`, `$BB/$BC=AA B9`, `$C9/$CA=DC 9F`, `$9C/$9D=A0 00`, `$A2/$A3=80 B0`, `$37=00`, `$3C=00`, `$03CD=00`, `$DB-$EA=0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`, `$0592–$0595=00 01 02 03`, `$059B+20 [5 bytes]=64 00 28 04 09`, `$070D–$0711=FF C5 A3 F0 09`, `$0712=01`.
- Frame 1200: `$9C/$9D=2A 01`, `$52/$53=0E 80`, `$4E=0D`, `$4F=31`, `$54/$55=11 24`, `$56/$57=C4 27`, `$0592..`, same palette shadow `$DB-$EA`.

### 6.2 Nametable comparison procedure (EV13, EV20)

1. Read `nametable_frame_0960.bin` (4096 B) sampled from PPU `$2000–$2FFF`; verify `bytes[0x800:0x1000] == bytes[0:0x800]` (vertical mirroring) — PASS.
2. Fill `image[$2000:$2800]` with `$DF` (from `$D98B $C18A`).
3. Apply emulated `$D98B $D245` 176 writes at `$2700–$279F` (160 B) and `$27F0–$27FF` (16 attribute bytes).
4. For `col=0..31`, `k=1+(col>>2)`, `phase=col&3`, `attr_col=col>>2`: `M = bank2[$8001 + r*15 + k]`; `D = bank5[$8001 + M*17]`; set tiles rows `4r+q` = `D[phase+4q]`; set `$23C0 + r*8 + attr_col = D[16]`; set row 24 col = `$DF`.
5. Set marker `$2300 = $D2` (from `$C6AC`).
6. Compare `image[$2000:$2800]` to capture: 2041/2048 bytes match. Differences: `$2765–$2768` (`DF` → `D4`), `$2777–$2778` (`DF` → `D3`) — 6 HUD cells modified at runtime; marker accounted for separately. NT0 rows 0–23 tiles 768/768 and attributes 64/64 match exactly.
7. `$2800–$2FFF` equals `$2000–$27FF` in capture (vertical mirroring); reconstruction covers virtual NT0/NT1.

### 6.3 CHR comparison procedure (EV13, EV20)

1. Read `chr_pattern_frame_0960.bin` (8192 B).
2. For each block in §3.2, run the exact `$DEBF` state machine over the stated bank/source pointer for the stated tile count, producing 16 bytes/tile.
3. Compare against capture at the stated PPU destination. Covered bytes = 7,616; mismatches = 0. Overlapping writes (e.g., D41/room list2 and D45/D44) were applied in the observed/observed-load order described in `semantic_model.json`; final bytes match.

### 6.4 Palette comparison procedure (EV13, EV11)

- Background `$3F00–$3F0F` captured = `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10`; equals `[0D] + RAM[$DC..$EA]` built by `$BDD6` variant 0 and written by `$80E7`; `$3F00=$DB=0D` confirmed by NMI code.
- Sprite `$3F10–$3F1F` captured = `0D 0D 10 20 0D 0D 15 26 0D 0D 10 15 0D 0D 26 36`; load-time `$C1D0` = `0D 0D 10 20 0D 0D 15 26 0D 06 16 26 0D 0D 10 23`; differences at offsets +9 (`06`→`0D`), +10 (`16`→`10`), +11 (`26`→`15`), +14 (`10`→`26`), +15 (`23`→`36`) — 5 entries (U02/I06).

---

## 7. Reconstructed room 0 data (excerpts for verification)

**Room 0 header `$9FC6–$9FDB`:** `0F 00 00 01 80 3C C7 3F C7 05 AA B9 80 B9 EE 9F 04 A0 DC 9F 01 80`  
**Room 0 inline subtable `$9FDC–$9FED`:** `E3 BD E1 F4 98 01 58 E1 F4 B8 01 58 8B B8 66 89 00 00`  
**Room 0 CHR list `$9FEE–$A003`:** `07 D0 00 01 80 FF 07 04 CF D7 9C 07 04 D3 15 9D 07 1A AF 63 B5 00`  
**Room 0 map (bank2 `$8001–$805A`, 6 rows × 15):**

```text
5F 1B 27 1B 27 1B 27 1B 27 1B 27 1B 27 1B 60
3F 1C 1D 1C 1D 1C 2F 03 03 04 1C 1D 1C 1D 37
3A 42 43 43 44 0D 06 07 05 40 40 40 40 40 3B
3A 4A 4B 4B 4C 0D 0E 0F 40 40 00 01 23 24 3B
3A 45 0B 25 26 0D 16 17 0A 46 08 09 2B 62 3B
38 12 13 2D 2E 15 1E 1F 12 13 10 11 33 63 39
```

**Room 0 palette block `$B980–$B9A9`:** `10 3C 20 | 0D 2C 16 06 20 29 06 06 16 26 06 1D 10 | 0D 01 16 06 20 29 06 06 16 26 06 1D 10 | 0D 0D 16 06 20 29 06 06 16 26 06 1D 10` (3 leading bytes + three 13-byte variants; `$BDD6` expands variant 0 to `$DB-$EA`).  
**Room 0 next room header** begins at `$A047` (pointer table entry 1), bounding the room 0 block.

---

## 8. Evidence gaps and limitations

- No live Ghidra MCP queries were made; existing exports were sufficient for boundaries/call sites except where raw bytes were required (`$BDD6`, `$80E7` body size discrepancy, `$D98B`/`FA94` decoders). `bank01_FUN_8650` export range `$8650–$868E` is shorter than the full dispatch region `$8650–$86CD` observed by raw disassembly.
- Dense EXEC windows do not include room-loading/rendering body PCs; timing is inferred from mapper-write frame labels/watchpoints and CDL coverage, with the documented one-frame label offset caveat.
- CDL is cumulative/first-access and omits CHR-RAM flags; PPU/CHR verification therefore uses captured memory snapshots rather than CDL.
- Runtime session did not exercise: room exits (`$C713`, `$83F2–$8443`), special rooms `$7A–$7F`, reverse scrolling (`$CA66–$CB59`), column cache (`$03F3–$04AA`), PAL branches (`$EB!=0`: `$904D`, `$90F9`), or additional gameplay screens using `$FA45/$D98B/$DE1C` with other indices.
- Derived decoder emulation (`EV20`) is a re-execution of existing ROM routines over existing PRG bytes, not a captured runtime event; outputs are cross-checked byte-for-byte against captured PPU snapshots where captures exist.
- `$FA94` token-level grammar remains only partly formalized; all conclusions about its output rest on byte-exact emulation of the two used streams and the 18 `$FA45` table indices.

---

## 9. Reproducibility checklist

```powershell
# 1. Verify ROM and key artifacts unchanged
Get-FileHash -Algorithm SHA256 "input\Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
# 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05
Get-FileHash -Algorithm SHA256 "output\phase-3a-external-tools\cdl\dizzy_session.cdl"
# cb253b854a40aa9f3c0df2eb3d63ffa0240cd96ac54db1b8cb006a482cef3918
Get-FileHash -Algorithm SHA256 "output\analysis-run-v2\ghidra\extracted\fantastic_adventures_of_dizzy_the_usa_al.prg"
# 63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f
Get-FileHash -Algorithm SHA256 "output\analysis-run-v2\traces\nametable_frame_0960.bin"
# cd0d135d1d83dc699cc1c3ea95ca449e0d62444e6e8d1fbd366ab133bc8a6156
Get-FileHash -Algorithm SHA256 "output\analysis-run-v2\traces\chr_pattern_frame_0960.bin"
# 8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226
Get-FileHash -Algorithm SHA256 "output\analysis-run-v2\traces\palette_frame_0960.bin"
# 1ba0096d00bbed08c6416ab27c96ee34a7b3078880da95fad965157e10ff9d73
```

Verification recipes (all read-only over EV07/EV12/EV13; no repo writes):

1. **C500/C88D/C937 reconstruction:** use the algorithm in §6.2 with room0 header bytes from bank1 `$9FC6`, map bytes from bank2 `$8001`, descriptors from bank5 `$8001`, and compare to `nametable_frame_0960.bin`; expected 768/768 playfield tiles, 64/64 attributes, 2041/2048 over `$2000–$27FF` with differences at `$2765–$2768`, `$2777–$2778` (plus separately `$2300` marker).
2. **DEBF/CHR reconstruction:** implement the state machine in §3.2; decode the blocks in the table for their tile counts and compare to `chr_pattern_frame_0960.bin`; expected 0 mismatches over 7,616 covered bytes.
3. **D98B/FA45/FA86/BDD6 validation:** interpret/emulate the routines at their listed addresses over EV07 using the listed pointers/registers; expected PPU write counts/ranges as in §3.1/§3.3/§6.4; palette shadow `$DB-$EA` must equal `0D 2C 16 06 0D 20 29 06 0D 06 16 26 0D 06 1D 10` for `$03CD=0`.
4. **Mapper-write timeline:** filter `bank_trace_events.ndjson` for `event=="mapper_write"` with `pc_sampled` in `{0xEF2B,0xF888,0xC505,0xC90E,0xD51D,0xC674,0xC6C7,0xDF23,0xDF2B,0xCFE4}` and frames 619–1199; expected counts/frames in §5.1.
5. **Model validation:** load `docs/phase-5/semantic_model.json` and check IDs, references, address formulas, call-site bytes and confidence vocabularies (same checks reported in the Phase 5 validation summary).

---

## 10. Cross-reference to prior Phase 4 cleanup

The requested Phase 4 documentation-only edits were:
1. §11.1 renumbered `I01–I11` to match `semantic_model.json`; the `$8001` dual-bank collision observation (CL18) is preserved as a non-numbered paragraph, not an I-record.
2. §1.2 and §13.5 command-set confidence aligned with JSON `command_set`: `0x01–0x6F`, `0x70–0xF8`, `0xF9`, `0xFA`, `0xFF` OBSERVED for dispatch/state/register behaviour; `0x00` dispatch observed but REST/NOTE-OFF interpretation STRONGLY INFERRED; higher-level semantic interpretation CL33 separated.
3. §8.1 step 1 `$EFF0` labelled OBSERVED static code structure (CL05) with intended “song request” role identified as interpretation.
4. Additional factual note discovered during the consistency check: `$93A2–$993D` inclusive is 1,436 bytes (`0x993D−0x93A2+1`), while the export/JSON reports 1,366 B; documented in Phase 4 §11.1 I01, JSON left unchanged per instruction.
