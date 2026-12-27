# Phase 7 — Read-Only Inspection Report
## Multi-Room Reconstruction & Scenario Generalization

**Status:** Inspection only. No existing source, test, model, schema, ROM, PRG, capture, Phase 5 or Phase 6 file was modified. No implementation file and no new emulator capture run was created. The only file created is this report.

**Classification tags used throughout this report**

| Tag | Meaning |
|---|---|
| `[OBS]` | Directly observed in an existing runtime artifact (MesenCE Companion Capture 01, FCEUX captures, or delivered Phase 6 verification results). |
| `[STATIC]` | Read directly from ROM bytes, tables or instruction disassembly. |
| `[DERIVED]` | Derived conclusion computed from static ROM data and/or observed runtime artifacts. Not itself directly observed. |
| `[HYP]` | Hypothesis / plausible interpretation that requires runtime validation. |
| `[UNKNOWN]` | Not established by the available ROM analysis or runtime evidence. |

**Critical epistemic rule followed here:** static reachability is never presented as runtime-observed reachability. Only room 0 was observed in runtime execution in the existing captures. No claim of general multi-room runtime support is made.

---

## 0. Baseline, hashes and preservation state

### 0.1 Test baseline `[OBS]`

Command (read-only, no bytecode/cache writes):

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q
```

Result: **203 passed in 15.04s**. The repository is not a Git worktree; SHA-256 is the preservation mechanism.

### 0.2 Input, model, capture and Phase 6 hashes `[STATIC]`

| Path | Bytes | SHA-256 |
|---|---:|---|
| `src/rom_inspector/chr_ram_timeline.py` | 223,384 | `637b001345966970a7cc6ff391b9a471d59221a15d29b60680eac09aed3968ab` |
| `tests/test_chr_ram_timeline.py` | 49,512 | `543902f5219b0210eae4a59958a4e881c6878852838d390f6d7bf9c29a1ec2e2` |
| `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | 262,160 | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144 | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| `output/semantic-model-v2/phase-5/semantic_model.v2.json` | 437,560 | `caf1aae64e5ae906dfb0bffd6ef13b47e532f98428a64cd3e5eaf91cc448bf28` |
| `output/semantic-model-v2/phase-5/semantic_model.v2.schema.json` | 57,737 | `18643bab2a1716133113d3e6897ac2d256ab6414949414adf350f35d317f1c10` |
| `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` | 448,236 | `8d492142e92c0272341bbf31b62b63f771691feb53cb398ff12dc9151ac94a94` |
| `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json` | 80,706 | `a88aa461817acedf51ab3e52d91e8caa29d8299867cd702cb7d6bbd41618e47e` |
| `output/analysis-run-v2/traces/chr_pattern_frame_0240.bin` | 8,192 | `4b0b3589702d643048211e0c344d4e3db14003971cbd23569fac1638ed350d00` |
| `output/analysis-run-v2/traces/chr_pattern_frame_0600.bin` | 8,192 | `657268fbddc563e3c31a2d9518d8fcd8023eb286225572f1c40a95afe91deb01` |
| `output/analysis-run-v2/traces/chr_pattern_frame_0960.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `output/analysis-run-v2/traces/chr_pattern_frame_1200.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0240.bin` | 8,192 | `f9722dcc1f0e37e2233d49aff3412cdc2bf8bfcdd004bd17d1d2b2c26d18acb5` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0600.bin` | 8,192 | `657268fbddc563e3c31a2d9518d8fcd8023eb286225572f1c40a95afe91deb01` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_1200.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_1205.bin` | 8,192 | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson` | 3,436,962 | `8339660517588a7bc48809407b49d6b362e173618657e86fb4f8ba968c058457` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/cpu_ppu_reg_writes.ndjson` | 5,641,617 | `dedf504abe34cea7c0f9ac222035dcc3733091bc47e6fc77a7dc3334911e0f4a` |

Phase 6 delivered artifact hashes:

| Phase 6 artifact | SHA-256 |
|---|---|
| `semantic_model.v2.phase6.json` | `8f21fd6a072652bb921f8e4d2b9178a4e2229f7acccf52af5c38edf3ce04a300` |
| `semantic_model.v2.phase6.schema.json` | `3a4053cef78e29ac80550bed3b1f33e6393daefaa6a558ccc521d14bf348a81b` |
| `chr_ram_write_catalog.json` | `82bd332883abe351e826d1d0f911f76326930ee265833c6d9ce5c26df68a6816` |
| `chr_ram_timeline.json` | `8119c6361fa9d2ca40e65d84ce5105994bc1360b926d41e304f4f779ec849cb2` |
| `chr_ram_provenance.json` | `c039edf5b418301987c629c6db1f4be3ead3e41ca12ebb89463258cab712d069` |
| `chr_ram_coverage_report.json` | `72166446185c3bef277658ea24110e0d865a82e6290f94d00d4855db61509553` |
| `chr_ram_reconstruction.bin` | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `chr_ram_known_mask.bin` | `6ba042a6672c64272ce75901468fd210026cd674fe9f1e11b46c9302e47e2136` |
| `chr_ram_comparison.json` | `e53adebd1c59b6718bcf8e64b0a668e9ca4917b55aaf77405c74004bbda0f076` |
| `emulator_comparison.json` | `77f7a8b52fadc2bc24420c5a9622d47182d91c0b1cda02ebaf91d0f8e87c6253` |
| `verification_evidence.json` | `63703510fe451424c85a61295ec81ee426fe22a94d69171317eb42f0e3b538f5` |
| `phase6_research_report.md` | `ac7d0982a54911f56cb0136c6e7fbe666b0d653575dc30364b50988cbcc746fa` |
| `ACCEPTANCE_REPORT.md` | `c6b5cad13bd52056ffa3c84f5512a1650e982b1b5d049d25db6689c924dfa3e6` |
| `preservation_baseline.sha256.json` | `ed7f9d361751bd3b51f555a77e7a672594be64f8f4ebba434853b6a36f5d496f` |
| `preservation_verification.json` | `f4a785116aed956ffb06eeafb7357cb8922bf9166d1161ac7a24c4170a53d721` |
| `PHASE_6_INSPECTION_REPORT.md` | `75d3b9f4e1f926e781eac861a11ea7ae1c8af199db097b6edf5ba48ff74d96e9` |
| `IMPLEMENTATION_PREFLIGHT.md` | `b5d7371e516d45425287438cfcd61b0a2e11cce1121a69fe0e1aa7bed490370f` |
| `IMPLEMENTATION_SUMMARY.md` | `d81a66741d5d2602c859b5b203c064bcfdebba8f5466c28932d518e13f23af65` |

The Phase 6 acceptance state (`[OBS]`): 31 operations, 31,648 writes, 8,192 known bytes, zero unknown bytes, zero frame-960 mismatches, OBL-0002 `passed`, OBL-0001/CL10 unchanged, 972 protected files unchanged.

**Preservation plan for implementation:** before any Phase 7 implementation, create a new Phase 7 SHA-256 baseline covering every pre-existing file (including all Phase 6 source/tests/delivered artifacts, Phase 5 verified model/schema/verification outputs, ROM/PRG/captures, tools and docs), re-run the 203-test baseline, and store this inspection report's input hashes. New Phase 7 code/tests/artifacts go only under new paths and `output/semantic-model-v2/phase-7/`; existing captures/emulator experiments are read-only and new capture runs use new isolated directories.

---

## 1. Room descriptor inventory

### 1.1 Terminology verified against the ROM `[STATIC]`

Two different structures are often both called "room descriptors"; they are distinct:

1. **Room headers (T01):** 51 little-endian 16-bit pointers at bank 1 `$8003-$8068`, indexed by zero-page room ID `$93`. Entries `0x00-0x31` point to 22-byte room headers in bank 1. Entry `0x32` points to `$8FD6`, which is **not** a valid 22-byte room header (its parsed fields include width `0xDC`, descriptor pointer `$0201` in bank 2, map `$0402`, etc.) and is handled by a special case at bank 0 `$8485`.
2. **Tile-block descriptors (T08):** 17-byte records `[16 tile-index bytes arranged as a 4x4 block, 1 attribute byte]`, referenced by room map bytes. The bank 5 `$8001-$86A4` table is **100 records × 17 bytes = 1,700 bytes**, but it is only **one of 13** descriptor tables referenced by room headers. Rooms `0x00-0x07` use the bank-5 `$8001` table; other rooms use tables in banks 3, 4, 5 and 9.

### 1.2 Complete room inventory `[STATIC]`

All 50 normal headers (`0x00-0x31`) plus the non-standard T01 entry `0x32`. `Exit targets` lists the room ID returned by `$C713` for the header's two exit-list pointers; `@pos` is a non-`$FFFF` camera threshold; `FF` means no room / terminator-style result. Runtime observation is **room 0 only** (see §6).

| Room | Header | Width | Descriptor table | Map ptr | Map bytes / uniq / max | CHR list ptr | Inline entries | T13 obj | Script entries | Exit targets (t1 / t2) |
|---|---:|---:|---|---:|---|---:|---:|---:|---:|---|
| `00` | `$9FC6` | 15 | bank `5` `$8001` | `$8001` | 90 / 55 / 99 | `$9FEE` | 4 | 1 | 2 | `FF` / `7A` |
| `01` | `$A047` | 12 | bank `5` `$8001` | `$805B` | 72 / 47 / 76 | `$A05D` | 5 | 1 | 2 | `FF` / `FF` |
| `02` | `$A0C9` | 10 | bank `5` `$8001` | `$80A3` | 60 / 41 / 79 | `$A0DF` | 5 | 2 | 1 | `FF` / `FF` |
| `03` | `$A14B` | 16 | bank `5` `$8001` | `$80DF` | 96 / 46 / 76 | `$A161` | 3 | 1 | 2 | `FF` / `FF` |
| `04` | `$A1DA` | 14 | bank `5` `$8001` | `$813F` | 84 / 47 / 96 | `$A1F0` | 5 | 1 | 3 | `FF` / `FF` |
| `05` | `$A257` | 22 | bank `5` `$8001` | `$8193` | 132 / 55 / 97 | `$A26D` | 4 | 3 | 2 | `FF` / `FF` |
| `06` | `$A2D5` | 18 | bank `5` `$8001` | `$8217` | 108 / 55 / 96 | `$A2EB` | 5 | 1 | 1 | `FF` / `FF` |
| `07` | `$A364` | 14 | bank `5` `$8001` | `$8283` | 84 / 48 / 87 | `$A37A` | 5 | 1 | 1 | `FF` / `FF` |
| `08` | `$A3DF` | 29 | bank `5` `$86A5` | `$82D7` | 174 / 51 / 250 | `$A3F5` | 6 | 0 | 3 | `FF` / `09` |
| `09` | `$A475` | 37 | bank `5` `$86A5` | `$8385` | 222 / 80 / 251 | `$A4A3` | 6 | 0 | 6 | `08` / `0A` |
| `0A` | `$A4FC` | 45 | bank `5` `$86A5` | `$8463` | 270 / 99 / 250 | `$A522` | 8 | 2 | 6 | `09` / `0B` |
| `0B` | `$A597` | 53 | bank `5` `$86A5` | `$8571` | 318 / 113 / 250 | `$A5D1` | 8 | 2 | 6 | `0A` / `0C` |
| `0C` | `$A645` | 62 | bank `5` `$86A5` | `$86AF` | 372 / 114 / 251 | `$A67F` | 6 | 3 | 9 | `0B` / `0D` |
| `0D` | `$A6EE` | 69 | bank `5` `$86A5` | `$8823` | 414 / 114 / 250 | `$A73B` | 6 | 2 | 10 | `0C` / `0E` |
| `0E` | `$A77A` | 78 | bank `5` `$86A5` | `$89C1` | 468 / 130 / 250 | `$A7B1` | 6 | 5 | 9 | `0D` / `0F` |
| `0F` | `$A821` | 85 | bank `5` `$86A5` | `$8B95` | 510 / 122 / 223 | `$A837` | 8 | 5 | 8 | `0E` / `13@1F4,11` |
| `10` | `$B919` | 8 | bank `3` `$B59D` | `$AB93` | 48 / 48 / 47 | `$B92F` | 0 | 0 | 0 | `11` / `2E` |
| `11` | `$A8C2` | 56 | bank `5` `$A7B5` | `$9393` | 336 / 116 / 238 | `$A8D8` | 7 | 2 | 8 | `0F` / `2D@3E8,12` |
| `12` | `$A959` | 96 | bank `5` `$B8B5` | `$94E3` | 576 / 91 / 98 | `$A96F` | 8 | 3 | 8 | `11@12C,18@1324,33` / `15` |
| `13` | `$A9E5` | 48 | bank `5` `$A7B5` | `$9723` | 288 / 85 / 255 | `$AA3E` | 6 | 3 | 5 | `1D@1F4,0F` / `7E` |
| `14` | `$AA71` | 20 | bank `3` `$AADB` | `$9843` | 120 / 28 / 111 | `$B7B6` | 9 | 3 | 9 | `17` / `FF` |
| `15` | `$AACC` | 64 | bank `4` `$8001` | `$98BB` | 384 / 48 / 58 | `$AAE2` | 7 | 0 | 10 | `12` / `16` |
| `16` | `$AB3F` | 64 | bank `4` `$8001` | `$9A3B` | 384 / 78 / 131 | `$AB55` | 5 | 1 | 10 | `15` / `31` |
| `17` | `$ABB8` | 64 | bank `4` `$88C5` | `$9BBB` | 384 / 101 / 134 | `$ABCE` | 5 | 1 | 19 | `15` / `18@1F4,14@514,1E` |
| `18` | `$AC2D` | 64 | bank `5` `$A7B5` | `$9D3B` | 384 / 106 / 255 | `$AC85` | 6 | 3 | 8 | `FF@578,21@5DC,17` / `12` |
| `19` | `$ACB6` | 40 | bank `4` `$91D5` | `$9EBB` | 240 / 27 / 175 | `$ACCC` | 6 | 1 | 5 | `FF` / `1A` |
| `1A` | `$AD2A` | 40 | bank `4` `$91D5` | `$9FAB` | 240 / 96 / 170 | `$AD46` | 5 | 0 | 10 | `19` / `1F@64,1B@488,7F` |
| `1B` | `$ADA1` | 40 | bank `4` `$91D5` | `$A09B` | 240 / 70 / 180 | `$ADBD` | 4 | 1 | 9 | `1A` / `1C` |
| `1C` | `$AE1A` | 40 | bank `4` `$91D5` | `$A18B` | 240 / 52 / 169 | `$AE30` | 4 | 1 | 14 | `1B` / `1D` |
| `1D` | `$AE87` | 80 | bank `5` `$97A5` | `$8D93` | 480 / 139 / 228 | `$AEC4` | 11 | 2 | 12 | `FF@12C,7C` / `FF@1F4,13` |
| `1E` | `$AF37` | 80 | bank `5` `$97A5` | `$8F73` | 480 / 122 / 233 | `$AF69` | 8 | 2 | 13 | `17@BE,FF@9C4,7E` / `1F` |
| `1F` | `$AFD3` | 96 | bank `5` `$97A5` | `$9153` | 576 / 144 / 237 | `$B016` | 11 | 1 | 15 | `FF@B9F,1A` / `FF@1F4,1E` |
| `20` | `$B089` | 32 | bank `4` `$9DFC` | `$A27B` | 192 / 61 / 84 | `$B09F` | 4 | 0 | 4 | `FF` / `21` |
| `21` | `$B103` | 32 | bank `4` `$9DFC` | `$A33B` | 192 / 33 / 45 | `$B119` | 4 | 0 | 6 | `20` / `32` |
| `22` | `$B16B` | 40 | bank `9` `$AA6D` | `$A3FB` | 240 / 65 / 164 | `$B191` | 6 | 1 | 8 | `FF@3E8,7B` / `23` |
| `23` | `$B1F7` | 40 | bank `9` `$AA6D` | `$A4EB` | 240 / 71 / 164 | `$B191` | 6 | 0 | 9 | `22@14A,FF@280,22` / `24` |
| `24` | `$B253` | 40 | bank `9` `$AA6D` | `$A5DB` | 240 / 90 / 152 | `$B191` | 6 | 0 | 5 | `23` / `FF` |
| `25` | `$B2C4` | 16 | bank `4` `$A3CC` | `$A6FB` | 96 / 26 / 26 | `$B2DA` | 6 | 0 | 5 | `FF` / `FF` |
| `26` | `$B34A` | 8 | bank `4` `$A3CC` | `$A6CB` | 48 / 27 / 26 | `$B360` | 4 | 0 | 3 | `FF` / `FF` |
| `27` | `$B3C6` | 8 | bank `4` `$A3CC` | `$A6CB` | 48 / 27 / 26 | `$B3DC` | 4 | 0 | 4 | `FF` / `FF` |
| `28` | `$B42C` | 16 | bank `4` `$A3CC` | `$A6FB` | 96 / 26 / 26 | `$B442` | 4 | 0 | 5 | `FF` / `FF` |
| `29` | `$B494` | 8 | bank `4` `$A3CC` | `$A6CB` | 48 / 27 / 26 | `$B4AA` | 4 | 0 | 7 | `FF` / `FF` |
| `2A` | `$B4FD` | 16 | bank `4` `$A3CC` | `$A6FB` | 96 / 26 / 26 | `$B513` | 4 | 0 | 5 | `FF` / `FF` |
| `2B` | `$B571` | 8 | bank `4` `$A3CC` | `$A6CB` | 48 / 27 / 26 | `$B587` | 4 | 0 | 1 | `FF` / `FF` |
| `2C` | `$B8B0` | 32 | bank `9` `$AA6D` | `$AC83` | 192 / 59 / 157 | `$B191` | 6 | 0 | 8 | `30` / `FF` |
| `2D` | `$B5E3` | 60 | bank `3` `$AADB` | `$A75B` | 360 / 71 / 159 | `$B5F9` | 10 | 2 | 8 | `11` / `2E` |
| `2E` | `$B6AB` | 60 | bank `3` `$AADB` | `$A8C3` | 360 / 63 / 159 | `$B705` | 11 | 3 | 11 | `7D@C8,2D` / `2F` |
| `2F` | `$B77D` | 60 | bank `3` `$AADB` | `$AA2B` | 360 / 73 / 154 | `$B7B6` | 9 | 0 | 5 | `2E` / `2F` |
| `30` | `$B835` | 32 | bank `9` `$AA6D` | `$ABC3` | 192 / 50 / 162 | `$B191` | 6 | 1 | 10 | `FF` / `2C` |
| `31` | `$B930` | 16 | bank `4` `$8001` | `$AD43` | 96 / 32 / 44 | `$AAE2` | 7 | 1 | 2 | `16` / `FF` |
| `32` | `$8FD6` | 220 | non-header | `$0402` | raw bytes not a standard header | `$02A8` | n/a | n/a | n/a | special-case at `$8485`; raw fields not interpreted |

Notes for the table: room `0x10` has an empty CHR list (`$B92F` begins with `$00`) and **no** T02 script entries; it is the only normal room missing from the script table. Room `0x32` is a special-case room ID (`$8444` rewrites it to `$18` under a condition); room `0x33` is handled by `$84A5`/`$81C2`, which sets room `$2E` and invokes the DE1C(5) path.

### 1.3 Descriptor table inventory `[STATIC]`

Required record count is `max referenced index + 1`; required bytes = records × 17. All required extents stay inside their physical bank window (`$8000-$BFFF`, fixed bank `$C000-$FFFF`).

| Bank | Table pointer | Rooms using it | Map bytes read | Unique referenced indices | Max index | Required records | Required bytes | Required end |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 3 | `$AADB` | `14,2D,2E,2F` | 1,200 | 145 | 159 | 160 | 2,720 | `$B57A` |
| 3 | `$B59D` | `10` | 48 | 48 | 47 | 48 | 816 | `$B8CC` |
| 4 | `$8001` | `15,16,31` | 864 | 91 | 131 | 132 | 2,244 | `$88C4` |
| 4 | `$88C5` | `17` | 384 | 101 | 134 | 135 | 2,295 | `$91BB` |
| 4 | `$91D5` | `19,1A,1B,1C` | 960 | 174 | 180 | 181 | 3,077 | `$9DD9` |
| 4 | `$9DFC` | `20,21` | 384 | 78 | 84 | 85 | 1,445 | `$A3A0` |
| 4 | `$A3CC` | `25,26,27,28,29,2A,2B` | 480 | 27 | 26 | 27 | 459 | `$A596` |
| 5 | `$8001` | `00,01,02,03,04,05,06,07` | 726 | 93 | 99 | 100 | 1,700 | `$86A4` |
| 5 | `$86A5` | `08,09,0A,0B,0C,0D,0E,0F` | 2,748 | 230 | 251 | 252 | 4,284 | `$9760` |
| 5 | `$97A5` | `1D,1E,1F` | 1,536 | 205 | 237 | 238 | 4,046 | `$A772` |
| 5 | `$A7B5` | `11,13,18` | 1,008 | 176 | 255 | 256 | 4,352 | `$B8B4` |
| 5 | `$B8B5` | `12` | 576 | 91 | 98 | 99 | 1,683 | `$BF47` |
| 9 | `$AA6D` | `22,23,24,2C,30` | 1,104 | 154 | 164 | 165 | 2,805 | `$B561` |

- The bank-5 `$8001-$86A4` 100-record table exists in ROM and is referenced only by rooms `0x00-0x07`: **93 of 100** records are referenced by their maps; unreferenced indices are `32, 62, 80, 84, 88, 89, 90` (decimal). `[STATIC]`
- Across all 13 tables, **1,613 unique 17-byte descriptors** are referenced by at least one room map `[DERIVED]`. The ROM contains additional unreferenced tail records/bytes beyond each map's maximum index; exact declared table lengths are `[UNKNOWN]` (extents above are sufficient bounds derived from map maxima and the next known table pointer).
- Every room map byte was checked against its header's descriptor table; no map reference exceeds a bank-window-readable descriptor within the computed extent. The earlier assumption that all maps index 0..99 is false: rooms `0x08+` reference indices up to 255 in larger tables. `[STATIC]`

### 1.4 Existence / reference / reachability classification

| Classification | Count / rooms | Basis |
|---|---|---|
| Room headers exist in ROM (`T01` target) | 50 normal headers `0x00-0x31`; 1 non-header `0x32` | `[STATIC]` T01 parse |
| Header referenced by another structure | all 51 T01 pointers; script table `T02` references 49 rooms (`0x00-0x31` except `0x10`, 332 entries); exits/scripted transitions reference many | `[STATIC]` |
| Descriptor exists in ROM | 13 referenced tables above; ≥1,613 referenced 17-byte records; unreferenced records exist (e.g., 7 in bank-5 T08) | `[STATIC]` |
| Descriptor referenced by map | 1,613 unique `(table, index)` descriptors across 50 rooms | `[DERIVED]` |
| Room header statically connected in transition graph from room 0 | 49 normal rooms; `0x10` not reached (no script entries, empty CHR list; possibly unused/special) | `[DERIVED]` from exit lists + A5E1 scripted transitions; conditions not validated |
| Room observed in existing runtime execution | **room 0 only** (`$93=0` frames 35-1205; `$93=0xEA` on logo frames 20-34 is not a normal room) | `[OBS]` Companion Capture 01 `per_frame_state` |
| Room-to-room transition observed in runtime | **none** (`$83E9` hook count 0; `$8444` hook count 1 at frame 845; `$C500`/`$F883` count 1) | `[OBS]` |
| Runtime reachability of rooms `0x01-0x31` | unknown; only static paths exist | `[UNKNOWN]` |
| Special rooms `0x7A-0x7F`, `0x32`, `0x33` runtime behavior | not observed; static stubs/special paths only | `[STATIC]` / `[UNKNOWN]` |

The static transition graph uses normal exit lists (room header `t1`/`t2` read by `$C713`), the bank-0 scripted transition table at `$A5E1` (31 × 13-byte records), and the static special-room stubs `$E190-$E382`; some of these edges are conditional on flags, trigger positions or branch state, so they are **static graph reachability only**, not runtime-proven reachability. `[DERIVED]`

---

## 2. Room-loading architecture

### 2.1 Room ID and header selection `[STATIC]`

- Zero page `$93` is the current room ID. `$8001` sets it to `0` at game init; `$83E9` commits an exit target; `$84A1` writes `$18` for the room-`$32` special case; `$81F2` writes `$2E` for the room-`$33` path; fixed stubs `$E190-$E382` write target rooms; bank-0 scripted transitions `$A59B`/`$BB9F` also write `$93`.
- `$C500` computes `X = $93 * 2`, reads bank-1 pointer `$8003,X` into `$50/$51`, and reads a 22-byte header at that pointer.
- Room header layout verified against `$C500-$C5B6` and all 50 normal headers `[STATIC]`:

| Header offset | Destination / use | Meaning verified or proposed |
|---:|---|---|
| 0 | `$4B` | width in 4-tile blocks; map byte count = width × 6 |
| 1-2 | `$91/$92` | room starting coordinate/scroll word (0 for rooms 0-7; varies for larger rooms) |
| 3-4 | `$5E/$5F` | 17-byte descriptor-table pointer |
| 5-6 | `$03DB/$03DC` | exit-list pointer 1 (scanned by `$C713`) |
| 7-8 | `$03DD/$03DE` | exit-list pointer 2 |
| 9 | `$1B` | descriptor-table physical PRG bank (values observed: 3, 4, 5, 9) |
| 10-11 | `$BB/$BC` | auxiliary pointer 1; semantic role `[UNKNOWN]` (Phase 5 U01) |
| 12-13 | `$CD/$CE` | palette block pointer (bank 1) |
| 14-15 | `$BD/$BE` | inline CHR list pointer (bank 1) |
| 16-17 | `$03BD/$03BE` | description text pointer |
| 18-19 | `$C9/$CA` | auxiliary pointer 2; semantic role `[UNKNOWN]` (Phase 5 U01) |
| 20-21 | `$50/$51` | map pointer in bank 2 |

- **Map data:** bank 2, `width × 6` bytes at header[20..21]; every byte indexes a 17-byte descriptor in the header's table. All 50 normal maps are contiguous in bank 2 (`$8001` onward); room 0 is `$8001-$805A`; room `0x31` map ends at `$ADA2`. `[STATIC]`
- **Render path:** `$C500` stores header state, computes initial camera/anchor, clears the VRAM queue, loops `$C88D`/`$DA92` for 32 columns, runs `$C9C4`, writes marker `$D2` at `$C6AC`, calls `$C1E3` at `$C6B7`, runs the inline CHR list at `$C6C2-$C6FF`, and finishes palette/HUD setup (`$DF1E` → bank-1 `$BDD6`). `[STATIC]`

### 2.2 Room script dispatch `[STATIC]`

- Fixed `$F883` selects bank 1 (`$C00B=1`), sets pointer `$D7:$D6 = $86CE` (3-byte records `[room_id, handler_index, parameter]`), scans until the first record with `room_id >= $93`, and calls bank-1 `$868F` at the first record with `room_id >= $93`.
- `$868F` (init dispatch) scans active entries for `$93`, indexes the 13-entry pointer table at `$9FA9` (`X = handler_index * 2`), sets `$45 = parameter`, and `JMP ($001C)`. `$8650` (per-frame dispatch) does the same through table `$9F8C`.
- The script table has **332 records** covering **49 room IDs** (`0x00-0x31` except `0x10`) at `$86CE-$8AB1`, followed by sentinel `FF 33 04` at `$8AB2`. Handler indices observed in the table span `0..12`, all within the 13-entry tables. Room 0 has two per-frame entries `[00 02 0B]` and `[00 03 0B]` and one init entry matching table `$9FA9` index 3 → `$942F`. `[STATIC]`

### 2.3 Room inline CHR list loader `$C6C2-$C6FF` `[STATIC]`

- `$C6BA` sets selector `$36=1`, list index `$31=0`, selects bank 1 (`STA $C00B=1`), and loops reading `($BD),Y`.
- `$00` terminates; `$FF` decrements selector and reads the next byte as bank; otherwise the 5-byte entry is `[bank, tile_count, addr_unit, src_lo, src_hi]`. `$19=bank`; `$32=tile_count`; `PHA` keeps `addr_unit`; `X=src_lo`, `Y=src_hi`; `$36 → $37`; `LSR $37` puts `selector & 1` into carry (region bit); `$D519` selects bank `$19`; `$DEBF` is called with region carry. Destination formula is identical to Phase 5/6 `ppu_address(region, addr_unit)`.
- All 50 normal rooms parse cleanly; total **297 entries**; all 297 decode with the existing instruction-faithful DEBF decoder, total decoded bytes (counting overlaps) **190,032**, all destinations within `$0000-$1FFF`. Source banks used: bank 7 (219), 6 (24), 8 (21), 2 (13), 4 (8), 9 (5), 3 (4), 10 (3). `[STATIC]` / `[DERIVED]`
- **Sharing:** 297 entries reference **92 unique source blocks** `(bank, src, tile_count)` / unique byte ranges; 42 rooms contain a 208-tile block covering `$1000-$1CFF`; 43 distinct non-empty list pointers are shared by 49 non-empty rooms (room `0x10` list empty; pointers `$B7B6` shared by `14,2F`; `$AAE2` by `15,31`; `$B191` by `22,23,24,2C,30`). There is **no runtime reuse/caching test** in `$C6C2-$C6FF`: every listed entry is decoded and written every time the loader runs; shared blocks are re-decoded/re-written. `[STATIC]`
- **Overlaps:** 21 rooms have destination overlaps within their inline list; 29 overlapping entry pairs total. Examples: room `0x08-0x0F` full `$1000-$1CFF` 208-tile block followed by 4-tile entries at `$1910-$194F` (and others); rooms `0x25-0x2B` have a 16-tile block `$B80-$C7F` overlapped by a 4-tile `$C80`? overlapping interval; rooms `0x15`/`0x31` overlap `$C70-$CFF`/`$CF0-$D2F`. The temporal engine already supports overlapping writes and last-writer provenance. `[STATIC]`

### 2.4 Object/HUD `$DEA2` loading `[STATIC]`

- `$882D` (called at fixed `$EF40` on the new-game/transition path) copies 64 used 5-byte prefixes from the fixed T13 10-byte records at `$F599` into RAM `$05CD`; clears arrays; fills `$0774-$07E5` with `$FF`; tail-jumps `$DE1C` with `A=6` (loads DE1C(6) to `$0800-$081F`).
- `$888D` (called from `$8444` at `$8503`) clears slot state, then calls `$8920` four times for HUD slots with `$37 = $D7,$DB,$DF,$E3`, each using T13 entry 0 (room byte `$FF`, source `$8004`, bank 3, 4 tiles) → destinations `$0D70,$0DB0,$0DF0,$0E30`. It then scans all 64 copied T13 records for `record[0] == $93` and `record[3] != 0`; each match calls `$8920` with `$37 = $E7 + 4*slot_index` → destinations `$0E70,$0EB0,$0EF0,$0F30,$0F70` (max 5 matches observed), source pointer `record[4..5]`, bank `$19=3`, tile count 4, via `$DEA2` (region 0, bank 3, DEBF). `[STATIC]`
- T13 contains 64 records: indices 0 and 1 both have room byte `$FF` (entry 0 is the HUD source); **62 records** match a normal room ID `0x00-0x31` (`field3` nonzero for all). Per-room match counts: 0 matches for 18 rooms (`08,09,10,15,1A,20,21,23,24,25-2C,2F`), 1 for 15 rooms, 2 for 8, 3 for 7, 5 for 2 (`0E,0F`). Total `$DEA2` calls per normal room load = 4 HUD + number of matches (5 for room 0; 9 for room `0x0E`/`0x0F`). `[STATIC]`
- No code path was found that changes T13 match selection based on object configuration; the scan uses only room ID and the nonzero field, so different object arrangements do **not** alter CHR loading in this static routine. Whether runtime game state modifies the RAM copy `$05CD` before `$888D` is `[UNKNOWN]`; the copy is written by `$882D` at transition entry. `[STATIC]` / `[UNKNOWN]`

### 2.5 Two different room-loading paths `[STATIC]`

The new-game/transition path and ordinary room-to-room transitions do **not** run the same graphics operation set:

| Path | Entry | Graphics/loader calls | What is *not* called |
|---|---|---|---|
| New-game / transition (`$EF14-$EF5C`) | Fixed transition block | `$EF2B JSR $92AA` (FA45(1), DE1C(7), clear, DE1C(8), D98B stream, F9EE/FA86 FA94 nametable); `$EF3D JSR $8001` (DE1C(4) at `$80EF`); `$EF40 JSR $882D` (DE1C(6)); `$EF43 JSR $C1E3` (DE1C(0..3)); `$EF46 JSR $C19F`; `$EF4B JSR $8444` (script lookup, `$C500` → C1E3 again at `$C6B7`, inline list, `$888D` HUD+T13 DEA2); `$EF5A JSR $DE1C(4)` final patch | — |
| Ordinary room-to-room transition | `$83E9` commit (called from exit/script paths) | `$83E9` stores new `$93`, `$83F2 JSR $CFC6`, `$83F5 JSR $D3BD`; normal rooms `< $78` jump `$845E` into `$8444` body after song request: `$F8E6`, `$F883`, `$C500` (incl. C1E3 at `$C6B7` + inline list), `$888D` HUD+T13 DEA2 | **No `$92AA` transition/clear, no `$8001` game init, no `$882D`/DE1C(6), no `$EF5A` final DE1C(4)**. DE1C(4)/(6) destinations are not reloaded on this path; `$800-$81F` retains whatever prior state/operation left there. |
| Special rooms `$7A-$7F` | `$83E9` special dispatch | Stub `$E190-$E382` sets a target room/flags, may call `$8001`, then jumps `$8444` (so normal room enter path follows) | Detailed stub branch behavior is static only (`[UNKNOWN]` at runtime) |
| Room `$32` special | `$8444` at `$8485` | Conditionally rewrites `$93` to `$18` before continuing; raw T01 `$8FD6` is not a normal header | `[STATIC]` / `[UNKNOWN]` |
| Room `$33` special | `$8444` at `$84A5` | `JSR $81C2`; `$81A2 JSR $81C2`, `$81A5 JSR $DE1C(5)`, then `$84CF` | `[STATIC]` |

Additional static graphics call sites outside the normal room path (all `[STATIC]`, none runtime-exercised in Companion Capture 01 unless noted): `C1E3` is called at `$EF43`, `$C6B7`, `$E171`, `$EED9`; `DE1C` has 44 static call sites across banks 0, 8, 9, 10, 11, 12, 13, 14, 15; `FA45` has 18 static call sites across banks 8, 10, 11, 12, 13, 14, 15; `DE4C` (raw 16-byte-per-tile PPU copy via `$DE77`) is called from bank 12 `$806B`; `DE8D`/`DEBB` wrappers have static callers in bank 9/fixed; `D98B` and `DA92` have many callers in banks 8-15/0 and write nametable/palette or queued data in the observed capture. These screen-specific paths must be discovered per scenario, not assumed to match normal room loading.

### 2.6 Observed runtime room-loading facts `[OBS]` — Companion Capture 01

- Room ID `$93`: `0xEA` frames 20-34 (logo screen, not a normal room), `0x00` frames 35-1205. No `$93` write other than those boundaries in `per_frame_state`.
- Hook counts: `$8444` = 1 (frame 845); `$C500` = 1 (845); `$F883` = 1 (845); `$83E9` = **0** (no room change); `$C1E3` = 3 (first 304, last 848); `$DE1C` = 18 (304-858); `$C6C2` = 5 (852-856); `$888D` = 1 (857); `$DEA2` = 5 (857); `$FA45` = 3 (20-621); `$92AA` = 1 (620); `$EF14` = 1 (620).
- This confirms the observed run never left room 0 and never executed the room-to-room transition path `$83E9→$845E`.

---

## 3. CHR loading paths and decoder usage

### 3.1 Loader / decoder summary `[STATIC]`

| Mechanism | Routine / call sites | Decoder | Typical operations | Conditional / notes |
|---|---|---|---|---|
| Initial gameplay blocks | `$C1E3` (`$EF43`, `$C6B7`, `$E171`, `$EED9`) | `$DEBF` via `$DE1C` | DE1C(0..3) every call; observed 3 runtime calls | `$C6B7` runs inside `$C500` on every normal room enter; `$EF43` only on transition path; `$E171`/`$EED9` static-only paths |
| `$882D` room-table init | fixed `$EF40` | DE1C(6) | 2 tiles `$0800-$081F` | Only new-game/transition path; absent from ordinary room change |
| Final patch | `$8001` `$80EF`, fixed `$EF5A`, bank0 `$81A7` | DE1C(4) | 2 tiles `$0800-$081F` | Initial game init + transition path; absent from ordinary room change; `$81A7` is room `$33` path |
| Transition loader | `$92AA` (`$EF2B`) | FA45/FA94, DE1C, clear, D98B, F9EE/FA86 | FA45(1) 4,000 B; DE1C(7) 16 B; clear 4,096 × 0; DE1C(8) 32 B; nametable stream `$82DC` 2,048 B via FA94 | Only new-game/transition path, never ordinary room-to-room |
| Room inline CHR list | `$C6C2-$C6FF` in `$C500` | `$DEBF` | 0-11 entries per room (4 for room0; 6 for room 0E); 297 total static entries | Empty for room `0x10`; shared lists/blocks; overlapping destinations; no caching |
| HUD slots | `$888D` → `$8920` ×4 | `$DEA2 → $DEBF` | 4 × 4 tiles from T13 entry0 source `$8004` bank3 to `$0D70/$0DB0/$0DF0/$0E30` | Always on normal room enter (`$8444` at `$8503`) |
| T13 room object blocks | `$888D` scan 64 records → `$8920` | `$DEA2 → $DEBF` | 0-5 × 4 tiles from bank 3 to `$0E70,$0EB0,$0EF0,$0F30,$0F70` | Depends on room ID matches only; 18 rooms have zero |
| Raw banked copy | `$DE4C` (called bank12 `$806B`), `$DE8D`/`$DEBB` wrappers | raw `$DE77` PPU writes (not DEBF) | static-only; not in normal room path or observed trace | Potential screen-specific CHR writer if pointed at CHR; unexercised `[UNKNOWN]` |
| Command/queue writers | `$D98B`, `$DA92`, `$C6B4` marker | command stream/queue/raw | nametable/palette in observed capture | Address filter required; could write CHR if stream/queue target `< $2000` in another scenario |

### 3.2 Static coverage consequence of room loading `[DERIVED]`

A fresh-initial-state (all-unknown) simulation of only the normal room-enter operation set (`C1E3` DE1C(0..3) + room inline entries + 4 HUD `$DEA2` + T13 room `$DEA2`) across all 50 normal rooms gives:

- coverage range **3,776 to 7,840 bytes** of 8,192, mean **7,377.92 bytes**; **no room** covers all 8,192 bytes from a fresh unknown state with this operation set alone.
- The lowest is room `0x10` (3,776 bytes; empty CHR list and no objects); room 0 covers **7,616 bytes** from this set alone — the extra **576 bytes** in Phase 6 (`$07F0-$07FF`, `$0A90-$0AEF`, `$0C90-$0CEF`, `$0EB0-$0FFF`, `$1D00-$1D1F`) came from the earlier transition operations (`$92AA` clear 544 bytes + FA45(1) transition font 32 bytes).
- Room `0x0E` covers **7,840 bytes** from its fresh room-enter set; the **352 bytes not written** are `$07F0-$081F` (48), `$0A90-$0ADF` (80), `$0C80-$0CEF` (112), `$0FB0-$0FFF` (80), `$1D00-$1D1F` (32). If entered from stable room 0 (all 8,192 known from Phase 6), these 352 bytes carry prior-room values/final writers rather than becoming unknown.
- This is a central Phase 7 finding: **room CHR-RAM state is path/history dependent**, not a pure function of a single room's loader call. A scenario model must either (a) start from a known prior timeline/room visit (chained provenance) or (b) keep unwritten bytes explicitly unknown; starting a reconstruction in the middle of a scenario cannot assume zeros or full coverage.

### 3.3 Shared graphics blocks and conditional loading summary `[DERIVED]`

- 297 inline entries reference 92 unique source blocks; 43 non-empty list pointers for 49 non-empty rooms; 3 list pointers shared across groups; 42 rooms include the same kind of 208-tile full-screen block; 29 destination-overlap pairs in 21 rooms. The ROM loaders always re-decode/re-write shared blocks; no "already loaded" check was found in `$C6C2`, `$C1E3`, `$DE1C` or `$888D`.
- Conditional factors identified statically: room ID (`$93`) selects header/map/descriptor table/inline list/script/T13 matches; path selects whether `$92AA`/`$8001`/`$882D`/final DE1C(4) run; room `$10` has an empty inline list; T13 match count varies 0-5; `$8444` returns early if `$94 == $FF` (game-state dependent skip); special rooms `$32/$33/$7A-$7F` rewrite room/flow; PAL-like `$EB` branch affects `$92AA` loop renderer choice (`$8001` vs `$904D`) but not the FA45/FA94 decoder; scripted transitions have visited-flag/position/state conditions. `[STATIC]` / `[UNKNOWN]` at runtime for non-room-0 cases.

---

## 4. Reusability of the Phase 6 engine

`src/rom_inspector/chr_ram_timeline.py` is already largely game-agnostic at the engine level:

- `ChrRamTimeline` accepts arbitrary `ChrWriteOperation` objects (decoded bytes or explicit fill), ordered by `apply()`, with overlap support, unknown initial state, write history, final writer, coverage, comparison, and reconstruction by frame/operation index. It contains no room-0 constants except its defaults and helper metadata.
- The room-specific logic in Phase 6 is concentrated in `build_phase6_operations()` / `OBSERVED_SESSION_SCHEDULE`, not in the engine. A generic operation discovery layer can emit the same `ChrWriteOperation` objects for any room/scenario without changing the engine.
- Provenance fields required by Phase 7 are already present per operation: physical bank, CPU source range, PRG/file offsets (header-size + PRG offset), destination, decoder, order, runtime frames/writers, Evidence refs, derivation class, runtime observation, confidence, limitations. Address-level histories remain traceable through the same engine.

Adapter/layer needs identified (no engine change required if a new scenario layer handles them):

1. **Generic operation discovery:** replace the fixed 31-session schedule with ROM-derived room/scenario operation discovery (§1-3).
2. **Scenario/visit identity:** operation IDs must be unique across repeated room visits; scenario layer can namespace IDs (e.g., `OP-V01-...`) and attach `scenario_step_id`, `room_id`, `visit_index` in a parallel scenario-provenance record.
3. **Runtime correlation generalization:** Phase 6 `correlate_runtime_trace()` assumes the exact 31-session catalog; a new adapter should reuse its generic primitives (`pair_ppu_writes`, `filter_ppu_writes_by_address`, `is_chr_ram_address`, `classify_writer_pc`) but segment writes by a scenario's expected operation schedule/event hooks, not a fixed room-0 list.
4. **Atomic frame semantics:** `reconstruct_at(frame=F)` applies any operation whose `runtime_frame_start <= F` atomically. Multi-frame operations (e.g., FA45(1) frames 621-639) are not exact mid-operation. For Phase 7 intermediate snapshots inside long operations, the scenario layer should either (a) define reconstruction at operation/hook completion boundaries, (b) mark the target as in-progress/not yet complete, or (c) split an operation into timed chunks in the scenario adapter using hook/cycle evidence; this should be an explicit scenario policy, not a silent engine change.
5. **Starting state:** Phase 6 starts all-unknown from power-on. A multi-room scenario chained from a prior visit can pass the prior `ChrRamTimeline` state forward (engine already supports applying new operations to an existing timeline) or start from unknown; the scenario must record which policy is used and must not silently treat unknown as zero.
6. **Capture/trace separation:** keep the Phase 6 rule: static ROM decoding is constructed before/without capture bytes; trace and snapshots are separate corroboration/comparison only. Scenario-level provenance should record the scenario input script/capture reference without using trace bytes as input.

**Conclusion:** the Phase 6 engine can support multi-room temporal state, repeated visits, overlaps and provenance without refactoring; a new discovery + scenario orchestration layer is sufficient.

---

## 5. FA94 decoder generalization findings

### 5.1 All T11 (`$FA45`) entries decoded structurally `[STATIC]` / `[DERIVED]`

Using the existing Phase 6 instruction-faithful decoder as a read-only inspection tool over the original ROM, all 18 T11 entries decode cleanly with fresh zero-page lane state. The first bit after the count byte (header/init bit) is 0 for all 18 streams, so each T11 call re-initialises lane state; no cross-call persistent lane state is required for any T11 entry.

| T11 idx | Bank | Source CPU range | Destination range | First byte | Units | Decoded bytes | Consumed bytes | Header bit |
|---:|---:|---|---|---:|---:|---:|---:|---:|
| 0 | 12 | `$B96B-$BEEE` | `$0000-$09CF` | `$9D` | 157 | 2,512 | 1,412 | 0 |
| 1 | 8 | `$892F-$904C` | `$1000-$1F9F` | `$FA` | 250 | 4,000 | 1,822 | 0 |
| 2 | 14 | `$BB3F-$BD8D` | `$1000-$14FF` | `$50` | 80 | 1,280 | 591 | 0 |
| 3 | 7 | `$9939-$9CD6` | `$1910-$1FEF` | `$6E` | 110 | 1,760 | 926 | 0 |
| 4 | 7 | `$9939-$9CD6` | `$1000-$16DF` | `$6E` | 110 | 1,760 | 926 | 0 |
| 5 | 10 | `$B15C-$B62D` | `$1000-$183F` | `$84` | 132 | 2,112 | 1,234 | 0 |
| 6 | 7 | `$B767-$BCEA` | `$1000-$183F` | `$84` | 132 | 2,112 | 1,412 | 0 |
| 7 | 8 | `$B613-$B8A2` | `$1000-$14FF` | `$50` | 80 | 1,280 | 656 | 0 |
| 8 | 10 | `$B62E-$BAD3` | `$1000-$183F` | `$84` | 132 | 2,112 | 1,190 | 0 |
| 9 | 13 | `$B1B7-$B31D` | `$1500-$17AF` | `$2B` | 43 | 688 | 359 | 0 |
| 10 | 4 | `$BF98-$BFEF` | `$17B0-$183F` | `$09` | 9 | 144 | 88 | 0 |
| 11 | 2 | `$B9E5-$BE97` | `$1000-$183F` | `$84` | 132 | 2,112 | 1,203 | 0 |
| 12 | 13 | `$A451-$A8AD` | `$0000-$087F` | `$88` | 136 | 2,176 | 1,117 | 0 |
| 13 | 13 | `$8D8C-$96C7` | `$1000-$1D1F` | `$D2` | 210 | 3,360 | 2,364 | 0 |
| 14 | 13 | `$AA38-$B1B6` | `$1000-$1FFF` | `$00` | 256 | 4,096 | 1,919 | 0 |
| 15 | 10 | `$8F6B-$9736` | `$1000-$1D1F` | `$D2` | 210 | 3,360 | 1,996 | 0 |
| 16 | 14 | `$B16C-$B8C2` | `$05A0-$0FEF` | `$A5` | 165 | 2,640 | 1,879 | 0 |
| 17 | 11 | `$93F8-$9AB5` | `$1000-$1CFF` | `$D0` | 208 | 3,328 | 1,726 | 0 |

All outputs are exact multiples of 16 bytes and fit within CHR-RAM `$0000-$1FFF`; all consumed streams stay inside their bank windows. This is **structural decode evidence only** for the 15 unobserved entries (idx `2-13,15-17`); it does not prove runtime output correctness for them.

### 5.2 Observed FA94 streams and fourth corroborated stream `[OBS]` / `[DERIVED]`

- Phase 6 runtime corroborated the three CHR streams: FA45(0) 2,512 B, FA45(1) 4,000 B (stream ends `$904C`; pointer `$904D`), FA45(14) 4,096 B (`$00` count = 256 units). All three match the runtime trace values 1:1.
- The transition path also exercises FA94 for the nametable stream at bank 8 `$82DC` via `$F9EE/$FA86` (`LDX #$DC; LDY #$82`). Read-only decode gives first byte `$80` = 128 units → 2,048 bytes, consumed through `$892A`, matching Phase 5's documented extent. The non-CHR runtime trace contains exactly 2,048 FA94 writer events (`$FB43` 1,024 + `$FB55` 1,024) at frames 652-666 writing sequentially to `$2000-$27FF`, and **all 2,048 values match the decoded stream**. This gives a **fourth runtime-corroborated FA94 stream** (nametable destination), confirming the decoder is destination-agnostic and reinforcing the address-filter rule.
- Runtime-observed FA94 streams: 4 (3 CHR via T11, 1 nametable via `$FA86`). T11 entries unobserved at runtime: **15** (`2-13,15-17`). `$82DC` is not a T11 entry.

### 5.3 State, PAL path, and remaining validation gaps

- **Persistent zero-page state:** T11 all have header bit 0; `$82DC` also has header bit 0. The header-bit-1 path (retain lane state `$20-$2F` across calls) is implemented by the decoder but **not exercised by any ROM stream observed here**; a synthetic/cross-call test is needed before claiming universal behavior. `[STATIC]` / `[UNKNOWN]`
- **Tables $FBDC-$FBEE:** include `$FF`, `$00`, and small values; 6502 zero-page indexed wrap-around is emulated by the Phase 6 decoder. No unobserved stream was shown to hit out-of-lane wrap semantics; edge-case testing is still needed. `[STATIC]` / `[UNKNOWN]`
- **PAL-like branches:** no `$EB` reference exists in `$FA45-$FA85` or `$FA94-$FBDB`; the `$EB` branch in `$92AA` selects the curtain/renderer path (`$8001` vs `$904D`), not the FA94 decoder. No evidence suggests a different decoder implementation for PAL; however PAL scenarios are runtime-unobserved. `[STATIC]` / `[UNKNOWN]`
- **Alternative game states / callers:** `$FA45` has static callers in banks 8, 10, 11, 12, 13, 14 and fixed `$F099`; `$FA86` has only the `$F9EE` caller; other screens may pass different T11 indices. Which indices are used by which unobserved screen is `[UNKNOWN]`.
- **Additional validation needed:** (a) independent instruction-level 6502 execution cross-check of `$FA94-$FBDB` for all 19 streams (18 T11 + `$82DC`), (b) synthetic tests for header-bit-1 retained lane state and `$FF` zero-page wrap, (c) runtime captures of other screens/scenarios exercising unobserved T11 indices; do not claim universal FA94 correctness from the 3 Phase 6 streams alone.

---

## 6. Existing and missing runtime evidence

### 6.1 Existing evidence inventory `[OBS]`

- **MesenCE Companion Capture 01** (`docs/mesence-reconnaissance/companion-capture-01/data/`): run-a/run-b deterministic (byte-identical streams), 1,205 frames, 69,132 CPU `$2007` writes paired 1:1 with 69,132 PPU-bus writes, 0 value mismatches, CPU-to-PPU cycle delta +1, 3 frame-label-crossing pairs; 31,648 CHR-RAM writes; PPU-bus stream contains 31,648 CHR + 17,665 nametable + 19,819 palette writes (address filtering); snapshots at frames 240/600/960/1200/1205 (`chr_*.bin`, `ram_*.bin`, nametables, palettes, OAM, state JSON); per-frame 2,048-byte RAM; hooks and perframe selected addresses. `[OBS]`
- **FCEUX 2.8.1 capture** (`output/analysis-run-v2/traces/`): 1,200-frame scripted session; snapshots frames 240/600/960/1200; sparse CPU traces; no per-write PPU-bus value stream. `[OBS]`
- **Phase 6 verification/artifacts**: room-0 31-op temporal model, 31,648 writes, 8,192 known bytes, 0 mismatches vs both captures; 203 tests; OBL-0002 passed; OBL-0001/CL10 preserved. `[OBS]`
- **Existing snapshot availability:** CHR-RAM at 240/600/960/1200 (FCEUX + MesenCE) and 1205 (MesenCE only); no existing snapshots at frames 20, 308, 621, 639/640/641, 821, 831, 845, 852, 857, 858.

### 6.2 Intermediate-state validation against existing snapshots `[OBS]` / `[DERIVED]`

Read-only use of the Phase 6 temporal model (`reconstruct_at(frame=...)`, known bytes only) against existing snapshots:

| Frame | Emulator | Snapshot SHA-256 (prefix) | Model known bytes | Known matches / mismatches | Unknown skipped |
|---:|---|---|---:|---:|---:|
| 240 | FCEUX | `4b0b3589702d6430` | 2,512 | 2,512 / 0 | 5,680 |
| 240 | MesenCE | `f9722dcc1f0e37e2` | 2,512 | 2,512 / 0 | 5,680 |
| 600 | FCEUX | `657268fbddc563e3` | 8,192 | 8,192 / 0 | 0 |
| 600 | MesenCE | `657268fbddc563e3` | 8,192 | 8,192 / 0 | 0 |
| 960 | FCEUX | `8e4136ec98bcd4eb` | 8,192 | 8,192 / 0 | 0 |
| 960 | MesenCE | `8e4136ec98bcd4eb` | 8,192 | 8,192 / 0 | 0 |
| 1200 | FCEUX | `8e4136ec98bcd4eb` | 8,192 | 8,192 / 0 | 0 |
| 1200 | MesenCE | `8e4136ec98bcd4eb` | 8,192 | 8,192 / 0 | 0 |
| 1205 | MesenCE | `8e4136ec98bcd4eb` | 8,192 | 8,192 / 0 | 0 |

- **Frame 240 `[DERIVED]`:** the model knows only `$0000-$09CF` (2,512 bytes from OP-001 FA45(0)); those 2,512 bytes match both emulators. The 5,680 unknown bytes are not populated by the model (correct unknown-state behavior). FCEUX and MesenCE snapshots differ in **2,840 bytes**, all at offsets `$09D4-$1FFF` (zero differences in the known `$0000-$09CF` region); the unknown region contains mixed `$00/$FF` patterns in FCEUX (`0x9D0` starts `00 00 00 00 FF FF FF FF...`) and all-zero in the MesenCE snapshot. This is direct evidence that pre-write/initial CHR-RAM content is emulator-dependent and must remain unknown rather than assumed zero.
- **Frame 600 `[OBS]`:** after OP-001..OP-007 (frames 20-330), all 8,192 bytes are known; both emulator snapshots are byte-identical and the model matches 8,192/8,192. This validates the title/intro-to-transition intermediate state independently.
- **Frames 960/1200/1205 `[OBS]`:** stable room-0 state; identical hashes across emulators/frames and full match.
- **Missing independent snapshots:** frames 20, 308, 621, 639, 640, 641, 821, 831, 845, 852, 857, 858 have no existing emulator snapshots. The runtime write stream corroborates individual decoded operation values at those points (Phase 6), but write-stream agreement is not an independent full-image snapshot. In particular the following states currently lack independent snapshot validation: frame-20 initial graphics, frame-308 post-DE1C(23), frame-621 transition font start, frame-641 clear/DE1C(8), frame-858 final room load. **Final-state matching is not treated as proof that these intermediate states are correct.**

### 6.3 Capture infrastructure and strategy findings `[OBS]` / `[STATIC]`

- Companion Capture 01 used an isolated experiment directory (`C:\Leonov\mesence-recon\experiments\companion-capture-01`) with a runtime copy of Mesen.exe/MesenCore.dll, a verified copy of the ROM, and Lua scripts under `scripts/` (outside the repo; script hash recorded in manifest). Command shape: `Mesen.exe --testRunner --timeout=300 --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true scripts\run-a.lua <rom>\dizzy.nes`; scripts write NDJSON/binary files via `io.open`, require `--debug.scriptWindow.allowIoOsAccess=true`, run synchronously at MaximumSpeed, and call `emu.stop(0)`. `--testRunner` is not a stable IPC interface.
- MesenCE event/callback capabilities already used: CPU `$2007` and PPU-bus write callbacks, `emu.setInput` in `inputPolled`, `endFrame` snapshots, `getCpuState`, `getState`, `emu.read`, `convertAddress`, `addMemoryCallback` with `pre-write` callback semantics; CPU write callback `pc` is return PC (next instruction), PPU callback `pc` is mid-fetch; callback `value` is pre-write callback's value about to be written; frame counter convention is documented (snapshots at `endFrame(N)` scanline 240 before vblank NMI; input applied at `inputPolled` scanline 241).
- FCEUX 2.8.1 Lua script supports frame loop, controller input, `memory.registerexec/write`, `ppu.readbyterange`, snapshots and sparse CPU traces, but does not provide a per-write PPU-bus value stream; it is suitable for independent snapshot corroboration, not write-level room-transition validation alone.
- Existing capture is immutable; all new runs must use new isolated directories, verified ROM copy hash, recorded emulator version/script hash/input schedule/frame numbering/capture conditions/trace completeness and snapshot hashes.

---

## 7. Recommended additional room and rationale

**Recommendation: room `0x0E` (decimal 14).** This is not arbitrary; it is selected from the static inspection:

1. **Direct static link from room 0:** bank-0 scripted transition table `$A5E1` record 0 connects source room `0x00` → destination room `0x0E` (trigger fields: `x=$01AE`, `trigger_y=$AA`, source room `$00`, destination camera `$02D0`, destination `$A3=$B8`, destination room `$0E`, visited-flag index `$00`); record 8 is the reverse `0x0E → 0x00` (`x=$02D0`, `y=$B8`, flag `$FF`). The code path is `$A54D` → `$F81A` proximity/flag checks → `$83F2` room change/enter. This is **static only**, not runtime-observed; natural input reachability remains to be proven. `[STATIC]`
2. **Meaningfully different graphics-loading profile from room 0:**

| Property | Room `0x00` | Room `0x0E` |
|---|---:|---:|
| Width / map bytes / unique map descriptors / max index | 15 / 90 / 55 / 99 | 78 / 468 / 130 / 250 |
| Descriptor table | bank 5 `$8001` (100-record T08) | bank 5 `$86A5` (252-record referenced extent; alternate table) |
| Inline CHR entries / decoded bytes | 4 / 3,872 | 6 / 3,936 (including shared 208-tile bank-2 block `$ADA3-$BAA2`, overlap pair with `$1910-$194F`) |
| T13 object matches / total `$DEA2` calls | 1 / 5 (4 HUD + 1) | 5 / 9 (4 HUD + 5; object destinations `$0E70..$0F70`) |
| T02 script entries / handlers | 2 | 9 |
| CHR list sharing | unique `$9FEE` | unique `$A7B1`, shares source blocks with other rooms |
| Fresh room-enter coverage from unknown | 7,616 / 8,192 | 7,840 / 8,192; 352 bytes require prior state (known if chained from room 0) |
| Room exits | `t1=$C73C`→`FF`; `t2=$C73F`→`7A` special | `t1=$C763`→`0D`; `t2=$C766`→`0F`; scripted reverse to room0 |

3. **Exercises the generalization surface:** alternate descriptor table, larger map, shared 208-tile source block, inline overlap, 5 object blocks, different script/exit graph, and carryover of 352 previous-room bytes — directly testing whether Phase 6 architecture generalizes without hardcoded room-0 addresses.
4. **Alternatives considered:** room `0x10` is a dead/empty outlier (no script entries, empty CHR list, no static path, fresh coverage only 3,776) unsuitable as a first target; room `0x08` is the first alternate-descriptor-table room (6 inline entries, 0 objects) but exercises fewer differences; room `0x0F`/`0x1D`/`0x1F` have richer inline lists/objects but are not directly linked from room 0 by the first scripted record; room `0x0E` combines an explicit static room-0 link with multiple differing loading mechanisms.

**Important epistemic qualification:** room `0x0E` has **not** been observed in runtime execution. Its runtime reachability and whether the `$A54D` trigger is naturally reachable with controller input are `[HYP]`/`[UNKNOWN]`; a capture experiment is required.

---

## 8. Proposed capture experiment

No capture runs were created during this inspection. Proposed isolated experiments:

### 8.1 Experiment A — Intermediate-state snapshot capture (low-risk, reuse existing input schedule)

- New isolated directory, e.g. `C:\Leonov\mesence-recon\experiments\phase7-intermediate-snapshots-01\` (copy Mesen.exe/MesenCore.dll, ROM verified by hash, new `scripts/`; never write into `docs/mesence-reconnaissance/companion-capture-01` or `output/analysis-run-v2/traces`).
- Same 1,205-frame input script as Companion Capture 01 (Start 620-623/820-823/920-923/1000-1003, Right 1060-1140), same MesenCE version/commit/hash; record script hash, ROM hash, emulator version, `--testRunner` command, frame numbering convention.
- Add snapshot frames at: 20, 240, 308, 600, 621, 639, 640, 641, 821, 831, 845, 852, 857, 858, 960, 1200, 1205; each snapshot captures CHR-RAM 8,192 B, CPU RAM, nametable/palette/OAM and state JSON; retain CPU `$2007` + PPU-bus write streams and hook counts.
- Acceptance of capture: overlapping snapshots/streams at 240/600/960/1200/1205 must reproduce Companion Capture 01 hashes exactly (or document differences); this fills the missing independent intermediate-state snapshots for frames 20/308/621/639-641/821-858 and lets Phase 7 test `reconstruct_at(frame=...)`/operation boundaries rather than treating frame-960 match as proof of intermediate correctness.

### 8.2 Experiment B — Room `0x0E` scenario capture (new scenario)

- New isolated directory, e.g. `C:\Leonov\mesence-recon\experiments\phase7-room0e-01\`, same verified ROM/MesenCE build; new capture script instrumented with:
  - CPU `$2007` write stream + PPU-bus write stream + mapper writes + hooks at `$83E9`, `$8444`, `$C500`, `$F883`, `$C1E3`, `$C6B2`/`$C6B7`, `$C6C2`, `$C702`, `$DE1C`, `$DEBF`, `$DEA2`, `$888D`, `$8920`, `$DA92`, `$92AA`, `$EF14`, `$EF5A`;
  - per-frame logging/selected addresses: `$93` room ID, `$A3`, `$A5`, `$9C/$9D`, `$073D-$0744` visited bits, `$94` room-skip flag, `$EB`, loader arguments/indices where applicable;
  - event-triggered snapshots: initial room 0 stabilized (e.g. frame 960), immediately before/after room change (`$83E9`/`$8444`), after `$C500` returns, after `$888D`/object flush, after room `0x0E` is stable (e.g. entry + 120 frames), after leaving room `0x0E` and after re-entering room `0x00`.
- Input strategy: start with the known 1,205-frame prefix; then exploratory input search to reach room `0x0E` via the `$A5E1` record 0 trigger (trigger camera near `x=$01AE`, player `$A3=$AA`, `$A5=$11` condition in caller and visited flag `$073D[0]` set). The search should log state variables and stop on `$93==$0E`; try extended movement/buttons (Right/Left/Up/Down/A/B) in bounded windows.
- **Fallback if natural input cannot reliably reach it:** a clearly separated harness experiment that starts from a documented prepared state (e.g., a MesenCE save state or debugger memory write to set the precondition) to exercise the `$83E9`/`$8444` room-0→room-0E transition and capture the same evidence. This must be labeled **state-injected / not natural gameplay reachability** and must not overwrite/alter Companion Capture 01. Primary goal is to exercise the room loading path and obtain independent snapshots/write traces; natural reachability remains a separate open question.
- Optional cross-emulator corroboration: a new FCEUX run with the same extended input schedule capturing CHR snapshots at stable room-0E and return-room-0 frames (FCEUX lacks per-write PPU values, so MesenCE remains the write-level corroboration source). Record emulator version, command, input schedule, frame numbers, capture conditions, trace completeness/truncation flags, and all hashes.
- Explicit capture points at minimum: (1) initial room state; (2) immediately after room loading; (3) after transition graphics loaded (for Experiment A); (4) after room stabilized; (5) after leaving and re-entering the room.
- Runtime trace rule remains absolute: new capture bytes are independent corroboration/comparison targets; they must never be inputs to static decoding/reconstruction.

---

## 9. Recommended architecture (options evaluation)

| Option | Complexity | Reuse of Phase 6 | Maintainability | Testability | Future memory subsystems | Game coupling risk | Verdict |
|---|---|---|---|---|---|---|---|
| **A. Extend Phase 6 catalog builder with room parameters** | Low | High direct reuse but duplicates room-specific branching in one builder | Medium-low: room-0/transition assumptions leak into parameters; hard to cover new loader semantics | Medium: synthetic tests need many special cases | Low: tied to CHR room schedule | High: hidden per-room conditionals | Not sufficient alone |
| **B. Generic ROM-derived operation-discovery layer** | Medium | High: emits `ChrWriteOperation` for unchanged `ChrRamTimeline` | High for data tables; loader semantics registry can grow | High: table/descriptor/decoder unit tests; property tests over all 50 rooms | Medium-high: pattern reusable for nametable/palette later | Medium: loader semantics for this game remain explicit and isolated | Strong required component |
| **C. Scenario-driven reconstruction orchestrator combining room descriptors, loader semantics and runtime evidence** | High initially | High: orchestrator uses B and Phase 6 engine unchanged; scenario adapter is additive | High: scenarios are data; loader semantics isolated; evidence/provenance layers explicit | High: scenario fixtures, multi-visit/re-entry tests, capture correlation tests, Phase 6 regression | High: scenario steps can cover CHR/nametable/palette/RAM later | Medium: game-specific loader semantics live in a documented discovery/loader layer, not in the engine | **Recommended** (with B as data layer) |

**Recommendation: Option C, with Option B as the operation-discovery/data layer.** Rationale: Phase 6 already supplies the correct generic temporal state engine; the missing generalization is (1) discovering room operations from ROM structures instead of a hand schedule, and (2) representing which loader path a scenario uses (new-game transition vs room change, repeated visits, shared/conditional operations, carryover state). Option C keeps scenario logic external to the engine and makes Phase 6 regression an explicit test rather than a rewrite.

---

## 10. Proposed module and API structure

All new code would be additive under `src/rom_inspector/`; existing `chr_ram_verifier.py`, `chr_ram_timeline.py` and Phase 6 artifacts remain untouched.

1. **`src/rom_inspector/room_architecture.py`** — ROM-derived room/descriptor discovery:
   - dataclasses: `RoomHeader`, `DescriptorTableRef`, `RoomMap`, `InlineChrEntry`, `ScriptEntry`, `ObjectBlockRef`, `ExitTrigger`, `ScriptedTransition`, `RoomInventory`.
   - functions: `parse_t01_headers(prg)`, `parse_descriptor_tables(prg, headers)`, `parse_room_maps(prg, headers)`, `parse_inline_chr_lists(prg, headers)`, `parse_script_table(prg)`, `parse_t13_object_matches(prg)`, `parse_exit_lists(prg, headers)`, `parse_scripted_transitions(prg)`, `build_room_inventory(prg) -> RoomInventory`.
   - explicit error/ambiguity records for room `0x32`, missing script/empty list, unreferenced descriptor records, unknown header fields.

2. **`src/rom_inspector/chr_operation_discovery.py`** — generic operation catalog discovery (no room-0 addresses):
   - loader semantics registry keyed by explicit routine role (`DE1C`, `FA45`, `INLINE_DEBF`, `DEA2_HUD`, `DEA2_OBJECT`, `CLEAR_92AA`, optional `DE4C_RAW`), each producing Phase-6-compatible `ChrWriteOperation` with full provenance fields and explicit path eligibility.
   - functions: `discover_c1e3_ops(prg)`, `discover_de1c_ops(prg, indices)`, `discover_inline_ops(prg, room_id)`, `discover_dea2_hud_ops(prg)`, `discover_dea2_object_ops(prg, room_id)`, `discover_fa45_ops(prg, indices)`, `discover_transition_clear_op(prg)`, `discover_new_game_room_ops(prg, room_id, prior_state_policy=...)`, `discover_room_change_ops(prg, room_id)`, `discover_scenario_ops(prg, scenario_plan) -> list[ChrWriteOperation]`.
   - returns operation list plus discovery metadata/limitations (conditional branch justification, unknown/unresolved items); never reads runtime trace/capture bytes.

3. **`src/rom_inspector/chr_ram_scenarios.py`** — scenario model + orchestrator + scenario-level provenance:
   - dataclasses: `Scenario`, `InputWindow`, `RoomVisit`, `ScenarioStep`, `SnapshotTarget`, `CaptureRef`, `ScenarioPlan`, `ScenarioResult`.
   - `Scenario` fields: `scenario_id`, `description`, `initial_state` (power-on unknown vs named prior scenario/save-state anchor), `initial_room`, `input_script` (frame-indexed windows + hash), `room_transitions` (ordered visits with trigger reason/path), `execution_intervals` (frames/hooks), `runtime_capture_ref` (EVD/hashes), `target_snapshots`, `reconstruction_targets`.
   - functions: `load_scenario(path) -> Scenario`, `validate_scenario(scenario, inventory)`, `plan_scenario(prg, scenario, inventory) -> ScenarioPlan`, `execute_scenario(plan, prior_timeline=None, initial_state="unknown") -> ScenarioResult`, `reconstruct_target(result, frame=None, operation_index=None)`, `correlate_capture(plan, trace_dir) -> ScenarioCorrelation` (generic adapter over Phase 6 pairing/address-filter primitives), `build_scenario_provenance(result) -> dict`, `run_phase7(...)`/CLI `python -m rom_inspector.chr_ram_scenarios run --scenario ... --output-dir output/semantic-model-v2/phase-7/`.
   - `ScenarioResult` contains one `ChrRamTimeline` per scenario (or visit-chained state), per-visit operation lists, scenario provenance sidecar linking `scenario_step_id`/`room_id`/`visit_index` to operation IDs, snapshot comparisons, coverage/unknown reports.
   - Explicit handling: first entry vs transition vs re-entry; shared graphics operations still emitted as writes; partial/conditional operations tracked with path justification; unknown carryover bytes remain unknown unless prior visit known; operation IDs namespaced per visit; frame targets inside multi-frame operations flagged `in_progress` or evaluated at hook/completion boundaries.

4. **`src/rom_inspector/phase7_verify.py`** (or verification functions in scenarios module) — deterministic Phase 7 verification, Evidence/model/schema generation and preservation checking.

5. **`tests/test_room_architecture.py`, `tests/test_chr_operation_discovery.py`, `tests/test_chr_ram_scenarios.py`, `tests/test_phase7_evidence.py`** (and no edits to `tests/test_chr_ram_timeline.py`).

---

## 11. Proposed tests

**Room architecture / inventory**
- T01 parse: 51 pointers, 50 normal headers, `$8FD6` room-0x32 not a normal header; header field bounds/table-bank validation.
- All 13 descriptor tables: required extents within bank, map bytes reference valid indices, bank-5 T08 100 records / 93 referenced / 7 unreferenced exact set.
- Inline lists: all 50 parse, 297 entries, empty room `0x10`, shared list pointers (`14/2F`, `15/31`, `22/23/24/2C/30`), 208-tile block rooms, overlap inventory.
- T02 script table: 332 entries, 49 room IDs, missing `0x10`, sentinel `$8AB2`, handler indices 0..12; T13 62 normal matches/18 zero-match rooms; room `0x32`/`0x33`/`7A-7F` special cases.
- Transition tables: exit-list parsing, A5E1 record 0 room0→0x0E and reverse record8; static reachability graph reports 49 reached/0x10 unreached with explicit "static only" labels.

**Generic operation discovery**
- No hardcoded room-0 addresses: discovery for every normal room succeeds and uses only ROM/table values; synthetic PRG fixture with relocated/perturbed tables.
- Room 0 generic discovery reproduces Phase 6 operation sequence counts/writes/destinations for the documented room-0 path (or documented equivalent path decomposition), and Phase 6 regression remains green.
- Room 0x0E discovery emits 6 inline ops (3,936 decoded bytes, overlap final writers), 4 HUD + 5 T13 DEA2 ops, C1E3 DE1C(0..3), expected destinations/bytes; all blocks decode with DEBF/DE1C.
- Path differences: new-game transition vs room-change (`$83E9/$845E`) operation sets; assert DE1C(6)/final DE1C(4) omitted on room-change path; special rooms/flags represented conditionally; room-0x10 empty list behavior; shared/overlapping operations preserved.
- Discovery determinism and provenance fields completeness for every generated operation.

**Scenario / engine**
- Synthetic scenario with multiple visits, first entry, transition, re-entry, partial update; unique operation IDs; unknown initial state; overlap/last-writer/history; carryover state from prior visit; unknown gaps remain unknown.
- Scenario validation rejects invalid frame/room/visit/snapshot references; scenario-level provenance links every operation/byte to step/visit/room and retains Phase 6 derivation vs runtime observation fields.
- Phase 6 engine untouched: existing `test_chr_ram_timeline.py` continues to pass; new adapter imports Phase 6 engine without modifying it.
- Frame target inside multi-frame op is reported as in-progress/not falsely treated as complete; hook/operation-boundary reconstruction tested against new capture snapshot.

**FA94 generalization**
- All 18 T11 entries structural decode invariants (length multiple of 16, destination fit, bank end, stream consumption); `$82DC` 2,048-byte nametable stream; all 4 runtime-corroborated streams match trace values (3 CHR + `$82DC` non-CHR via address filter).
- Synthetic header-bit-1 retained lane-state continuation test and zero-page wrap/`$FF` table-value edge cases.
- Independent 6502 execution cross-check or reference comparison for all 19 streams; assert no universal-correctness claim from only 3 observed CHR streams.

**Capture correlation / snapshots**
- Multi-frame snapshot comparison at 240/600/960/1200/1205 and proposed new intermediate snapshots; frame-240 unknown-region emulator disagreement remains explicit unknown, not silently zero-filled.
- New room-0x0E capture correlation: 1:1 CPU/PPU pairs, +1 cycle delta, address filter, writer-PC mapping, session segmentation by scenario/hooks, 0 mismatches; capture completeness/truncation checks.
- Synthetic mismatch and address-filter tests; `$D98B`/`$DA92`/FA94 nametable writes excluded from CHR timeline.

**Evidence / model / preservation**
- EVD-0027/28/29 native record validation, authority unclassified, no fabricated legacy IDs; OBL-0003 passed/failed reflects actual result; OBL-0001/0002/CL10/all Phase 5/6 Evidence deep-equal preserved; Phase 7 schema validates both Phase 6 model and new model; determinism/no absolute paths/no timestamps; SHA-256 preservation baseline verification of all protected files incl. Phase 6 source/outputs and captures.

---

## 12. Proposed Phase 7 artifacts and bounded first scope

Proposed bounded first implementation scope:

- Complete ROM-derived room/descriptor inventory artifact (all 50 normal headers + special entries + 13 descriptor tables + transition/script/T13 inventory).
- Generic room-specific CHR catalog discovery (all rooms statically; no hardcoded room-0 addresses).
- Scenario model + scenario orchestrator.
- New isolated intermediate-snapshot capture (Experiment A) and room-0x0E scenario capture (Experiment B; natural input or clearly labeled state-injected fallback if necessary).
- Independent reconstruction and byte-level provenance for room 0x0E at selected stable frames, plus chained room-0→room-0x0E carryover provenance; comparison to corresponding emulator captures.
- Room-0 Phase 6 regression validation (203 tests plus new Phase 7 tests; OBL-0001/0002/CL10 unchanged).

Proposed artifacts under `output/semantic-model-v2/phase-7/`:

| Artifact | Purpose |
|---|---|
| `PHASE_7_INSPECTION_REPORT.md` | This inspection report (only file created in inspection stage) |
| `room_descriptor_inventory.json` | Complete parsed T01 headers, maps, descriptor table extents, inline lists, scripts, T13/exit/transition inventory with classification fields |
| `room_chr_catalog_static.json` | Generic static CHR operation catalogs per room (including room0/0E and coverage/carryover analysis) |
| `scenario_room0e.json` / `scenarios.json` | Scenario definitions (ID, initial state, room, input script, transitions, intervals, target snapshots, reconstruction targets) |
| `runtime_capture_manifest.phase7.json` | New capture emulator version, ROM/script hashes, commands, input schedule, frame numbering, completeness flags, snapshot/trace hashes |
| `chr_ram_write_catalog.room_0E.json` | Scenario-derived operation catalog for room 0x0E visit(s), Phase 6 provenance schema extended with scenario/visit identifiers |
| `chr_ram_timeline.scenario.json` / per-visit timeline docs | Ordered state evolution, first entry/re-entry, intermediate frames, unknown/coverage |
| `chr_ram_provenance.room_0E.json` | Address-level provenance/final writers/preceding histories/carryover links |
| `chr_ram_reconstruction.*.bin` + `chr_ram_known_mask.*.bin` | Complete binary only if all bytes known; mask always emitted; unknown gaps explicit |
| `chr_ram_comparison.room_0E.json` | Separate capture comparison report |
| `fa94_stream_validation.json` | All 18 T11 + `$82DC` structural/observed-stream validation |
| `verification_evidence.json` | Phase 7 verification run, input/output hashes, limits |
| `semantic_model.v2.phase7.json` + `.schema.json` | Updated native model/schema preserving Phase 5/6 records |
| `preservation_baseline.sha256.json` / `preservation_verification.json` | Full protected-file hash baseline and post-implementation verification |
| `phase7_research_report.md` / `ACCEPTANCE_REPORT.md` | Final research/acceptance reports |

---

## 13. Proposed Semantic Model changes

The Phase 6 model `semantic_model.v2.phase6.json` and schema remain frozen. Proposed Phase 7 base is the Phase 6 model; Phase 7 additions are native records only (no fabricated legacy IDs; authority remains `unclassified` unless independently justified).

### 13.1 Proposed OBL-0003

**ID:** `OBL-0003` — **Scenario-driven multi-room CHR-RAM reconstruction.**

- **Claim:** `CL10` can remain the association for room-0 continuity, or a new native claim `CL34` may be added for multi-room scenario generalization; if a new claim is added it must not alter `CL10`. (Recommended: new native claim `CL34` after evidence is obtained; inspect/implement decision to be confirmed.)
- **Scope:** bounded to scenario-driven reconstruction for room 0 and selected additional room `0x0E` (including room-0→`0x0E` entry and return/re-entry if captured), using the generic ROM-derived descriptor/operation discovery layer and scenario orchestrator; all other rooms/scenarios remain static inventory/unvalidated.
- **Required inputs:** ROM EVD-0001; PRG EVD-0007; Phase 6 verified model/schema (frozen); Phase 6 OBL-0002/EVD-0024/0025/0026; new Phase 7 runtime capture Evidence (EVD-0027) for Experiment A/B; Phase 7 derived discovery inventory Evidence (EVD-0028); documented scenario definition(s) and inspection report; existing FCEUX/MesenCE snapshots for regression where applicable.
- **Verification procedure:** parse all room descriptors/headers/tables from ROM; run generic discovery over all 50 normal rooms (static catalog completeness/validity); execute scenario 0 and room-0x0E scenario through unchanged Phase 6 engine; maintain unknown initial state per scenario policy; correlate new capture traces 1:1 by CPU cycle/stream order/address filter/writer PC; separately compare reconstruction snapshots at multiple frames (initial, post-load, stable, leave/re-enter) to new independent captures; validate carryover/unknown provenance; run full regression tests (Phase 6 203 + new); validate model/schema and preservation hashes.
- **Acceptance criteria (proposed):** (1) inventory covers all T01 headers/13 descriptor tables/50 maps/inline lists/scripts/T13/exit/scripted transitions with explicit existence/reference/static-reachability/observed/unknown labels; (2) generic discovery uses no hardcoded room-0 addresses and succeeds for all normal rooms; (3) room 0 generic/regression reconstruction matches Phase 6 frame-960 results and 203 existing tests still pass; (4) room `0x0E` scenario captured in new isolated run with documented conditions/completeness, and every operation in that scenario is accounted for with byte-level provenance/final writers; (5) all reconstructed bytes known at the target frame match the independent emulator capture with zero mismatches, or unknown bytes are explicitly reported and not filled; (6) intermediate target snapshots (frame/operation boundary) match independently or are explicitly labeled unvalidated/in-progress; (7) runtime traces never used as reconstruction inputs; (8) OBL-0001, OBL-0002, CL10 and all Phase 5/6 Evidence preserved; (9) EVD-0027/28/29 valid native records with authority unclassified; (10) deterministic outputs and full SHA-256 preservation check pass.
- **Expected Evidence:** EVD-0027 runtime capture Evidence for Experiment A/B (OBSERVED, runtime_capture); EVD-0028 derived-analysis Evidence for generic room/descriptor inventory and scenario operation discovery (STRONGLY INFERRED, derived_analysis); EVD-0029 verification-execution Evidence from new module version (OBSERVED, verification_execution), recording input/output hashes, parameters, coverage, limitations, result and artifacts.
- **Expected coverage/result:** room 0 regression complete; room 0x0E stable target expected to have 8,192 known bytes when chained from room 0 (352 carryover bytes traced to prior-state final writers), or explicit 352 unknown bytes if reconstructed from unknown without prior state; intermediate snapshots expected to match at captured boundaries; any mismatch/unknown retained as `failed`/`partial` rather than manufactured.
- **Limitations:** one additional room and one scenario path; other rooms only statically cataloged; natural room-0E trigger reachability may require fallback; special rooms `0x7A-0x7F`/`0x32`/`0x33` not covered; unobserved FA45 T11 streams not runtime validated; emulator agreement is not hardware proof.

### 13.2 Proposed Evidence records

| Proposed ID | Suggested kind/source_class | Confidence | Content |
|---|---|---|---|
| `EVD-0027` | `runtime_capture` / `runtime_capture` | `OBSERVED` | New isolated MesenCE Phase 7 capture(s): Experiment A intermediate snapshots and Experiment B room-0x0E scenario (trace/snapshots, hashes, conditions, completeness). Authority unclassified. |
| `EVD-0028` | `derived_analysis` / `derived_analysis` | `STRONGLY INFERRED` | Static room/descriptor inventory, all 13 descriptor tables, generic operation discovery results for all 50 rooms, FA94 structural/observed-stream validation. Authority unclassified. |
| `EVD-0029` | `verification_execution` / `verification_execution` | `OBSERVED` | Phase 7 verification execution produced by new `rom_inspector.chr_ram_scenarios` 1.0.0 (or chosen module), with input/output hashes, operation, parameters, coverage, limitations, result, artifacts. Authority unclassified. |

### 13.3 Proposed schema changes (backward compatible)

- Create `semantic_model.v2.phase7.schema.json` from the Phase 6 schema (do not alter Phase 5/6 schema files): allow the Phase 7 verification result-summary shape in `verification_execution_detail` (with scenario/room/visit/snapshot/carryover fields) alongside Phase 5/6 shapes; allow scenario-level provenance sidecar/reference fields if added to Evidence records; preserve all Phase 5/6 enums and records.
- Preserve validation of every Phase 5/6 Evidence record (EVD-0001…EVD-0026), OBL-0001, OBL-0002, CL10 and all model sections; deep-equality tests required.
- If a new top-level scenario section is added, use an additive optional schema field validated separately; alternatively keep scenarios/scenario provenance in Phase 7 artifacts referenced by Evidence to minimize model shape change.

---

## 14. Preservation plan

1. **Before implementation:** create `output/semantic-model-v2/phase-7/preservation_baseline.sha256.json` covering all pre-existing files (root project files, `input/`, `docs/`, `output/` including **all Phase 5 and Phase 6 files**, `src/`, `tests/`, `tools/`, excluding caches/bytecode and the phase-7 directory). Record baseline test result **203 passed** and the input/model/capture hashes listed in §0.2. Record new capture hashes when created.
2. **Protected files:** all existing Phase 6 source/tests/artifacts (including `chr_ram_timeline.py`, `test_chr_ram_timeline.py`, Phase 6 model/schema/acceptance/catalog/timeline/provenance/comparison/evidence), Phase 5 verified model/schema/verification outputs, `chr_ram_verifier.py`, `semantic_model_v2.py` + schema, original ROM/PRG, all existing captures/traces, docs, tools, README/root files. No existing file is modified; no Phase 6 engine refactor.
3. **New paths only:** new modules under `src/rom_inspector/`, new tests under `tests/`, Phase 7 outputs under `output/semantic-model-v2/phase-7/`; new capture runs under new isolated experiment directories (never under `docs/mesence-reconnaissance/companion-capture-01` or `output/analysis-run-v2/traces`).
4. **After implementation:** recompute all protected-file hashes; report unchanged/modified/missing; deep-equality checks for OBL-0001/0002, CL10, all Phase 5/6 Evidence and Phase 6 artifacts; confirm original verifier and Phase 5/6 models/schemas unchanged; run full test suite (≥203 existing + new) and determinism check; never rely on Git status (not a worktree).

---

## 15. Risks, hypotheses and unresolved questions

### 15.1 Hypotheses / derived conclusions requiring validation

- **H1:** Room `0x00` can transition to room `0x0E` through `$A5E1` record 0 if trigger conditions are met; reverse via record 8. `[STATIC]`/`[HYP]` — runtime reachability and required controller path `[UNKNOWN]`.
- **H2:** Ordinary room-to-room transitions via `$83E9→$8444/$845E` skip `$92AA`, `$8001`, `$882D`/DE1C(6), and `$EF5A`/DE1C(4); CHR state in unwritten gaps persists from the prior room. `[STATIC]`/`[DERIVED]` — unexercised at runtime; could be affected by unexamined callers/state.
- **H3:** All normal rooms except `0x10` are statically connected to room 0 through exit/scripted/special transition tables. `[DERIVED]` from static tables; conditions/branches not runtime tested; not a runtime reachability claim.
- **H4:** Shared graphics blocks/lists are always re-decoded/re-written by the ROM loaders; no caching/reuse branch was found. `[STATIC]`/`[HYP]` — runtime behavior in unvisited rooms `[UNKNOWN]`.
- **H5:** Different object configurations do not change CHR loading because `$888D` scans fixed T13 room matches; runtime game state could alter RAM copies or skip loading (`$94==$FF`) — `[UNKNOWN]`.

### 15.2 Risks and unknowns

| Risk / unknown | Impact | Proposed mitigation |
|---|---|---|
| Natural input path to room `0x0E` not established (`$A5==$11`, visited flag `$073D[0]`, trigger proximity; controller mapping unknown) | Cannot capture room0E without exploring inputs/harness | Experiment B exploratory input search; label fallback state-injected if used; record actual reachability outcome |
| Room-change path skips DE1C(6)/final DE1C(4); prior room bytes persist in 352 gaps for room0E | Naively reconstructing room0E fresh yields 352 unknown; final state depends on history | Scenario chaining/carryover provenance; explicit unknown policy; capture both room0→0E and return/re-entry |
| Room `0x10` exists but missing script entries, empty CHR list, no static path | Could be dead data or accessed through unknown special path | Keep as static inventory anomaly; do not claim unreachable absolutely; search special paths if needed |
| Special rooms `7A-7F`, `32`, `33` stub branches/dynamic flags (`$88/$89`, `$94`, `$03CA`, `$03D7`) unresolved | Some static reachability edges are conditional; special room behavior unknown | Mark static only; capture separately only if scope expands |
| 15 unobserved T11/FA94 streams; header-bit-1 persistent state unobserved; `$FF` wrap edge cases | Decoder universal correctness not proven | Structural tests all 18 T11 + `$82DC`; synthetic header-bit-1/wrap tests; runtime captures exercising other T11 callers; independent 6502 emulation cross-check |
| Other screen-specific loaders/banks (`FA45` calls in banks 10-15, `DE1C` across 9 banks, `DE4C` raw copy, `D98B`/`DA92` streams) not mapped | A scenario may use other graphics paths; naive room-only assumption would fail | Scenario orchestrator requires explicit loader/path selection and discovery; static caller inventory; widen captures later |
| Exact declared lengths/tails of descriptor tables and unreferenced descriptors unknown | Inventory completeness beyond referenced entries uncertain | Report required extents from map maxima; label unreferenced/tail unknown; avoid treating tail bytes as descriptors |
| Intermediate snapshots missing at frames 20/308/621/639-641/821-858 | Final-state match doesn't prove intermediate states | Experiment A new snapshots; validate at frame and hook boundaries; mark in-progress for multi-frame operations |
| Frame-based `reconstruct_at` atomic at operation start for multi-frame ops | Intermediate frame inside operation could overstate known bytes | Scenario layer in-progress policy or split by hook/cycle metadata; do not modify engine silently |
| Emulator capture differences (frame-240 CHR differs 2,840 bytes; frame labels offset; 3 cycle-boundary crossings; callbacks pre-write) | Misinterpretation of unknown bytes/order/attribution | Keep unknown initial state; use CPU cycles/stream order and CPU return PCs; record capture metadata; never treat emulator agreement as hardware proof |
| Cross-emulator evidence limited to snapshots for room0; no FCEUX write-stream | New room cross-emulator corroboration limited | Use MesenCE write trace as primary independent corroboration; optional FCEUX snapshot run for new stable frames in isolated dir |
| Scope creep / architecture coupling | Hard to maintain if room-specific branches leak into engine | Keep Phase 6 engine unchanged; isolate loader semantics in discovery layer; scenario data external; tests enforce generic/no-hardcoded room0 |

---

**End of inspection report.** No implementation was performed and no existing files were modified. Awaiting explicit approval before any Phase 7 implementation or capture run.
