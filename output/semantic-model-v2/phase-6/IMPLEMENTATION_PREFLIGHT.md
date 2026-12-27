# Phase 6 — Implementation Preflight

No source or artifact files were modified during preflight preparation. Read-only verification was completed before this report was written.

---

## 1. Confirmed input paths and hashes

All hashes match `PHASE_6_INSPECTION_REPORT.md`.

| Input | Size | SHA-256 |
|---|---:|---|
| `input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes` | 262,160 B | `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05` |
| `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144 B | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |
| `output/analysis-run-v2/traces/chr_pattern_frame_0960.bin` | 8,192 B | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` |
| `docs/mesence-reconnaissance/companion-capture-01/data/main/snapshots/chr_0960.bin` | 8,192 B | `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226` (identical to FCEUX) |
| `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.json` | — | `8d492142e92c0272341bbf31b62b63f771691feb53cb398ff12dc9151ac94a94` |
| `output/semantic-model-v2/phase-5/verification/semantic_model.v2.verified.schema.json` | — | `a88aa461817acedf51ab3e52d91e8caa29d8299867cd702cb7d6bbd41618e47e` |
| `output/semantic-model-v2/phase-5/semantic_model.v2.json` | — | `caf1aae64e5ae906dfb0bffd6ef13b47e532f98428a64cd3e5eaf91cc448bf28` |
| `output/semantic-model-v2/phase-5/semantic_model.v2.schema.json` | — | `18643bab2a1716133113d3e6897ac2d256ab6414949414adf350f35d317f1c10` |
| `src/rom_inspector/chr_ram_verifier.py` | — | `de9bb226244a783729895df261b751dd51cc238aaa9311a306a2fa14c82a3cc6` |
| `output/semantic-model-v2/phase-5/verification/reconstructed_chr_ram.bin` | 8,192 B | `0aecea2fdc758d69e913af21c88726a596e2ae3410bc98fcfeedc95cae9a5469` |
| `output/semantic-model-v2/phase-5/verification/verification_result.json` | — | `c6c1182b209a4d521bf448a664d1aa9b7cc72f47469c954a93d22f04691c69f4` |

### Additional inputs confirmed present

- MesenCE trace: `docs/mesence-reconnaissance/companion-capture-01/data/main/ppu_bus_writes.ndjson` (69,132 writes), `cpu_ppu_reg_writes.ndjson` (69,132 `$2007` writes), `run_meta.json`, and `data/derived/chr.json` (31 sessions, 31,648 CHR writes).
- Emulator versions: MesenCE `2.2.1+d4fd23ec48806984f741be6bc186a648815c8ca2`; FCEUX `2.8.1`.
- Baseline test suite: **164 passed in 5.77s** (`PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --override-ini addopts= -q`).

---

## 2. Files to be created

1. `src/rom_inspector/chr_ram_timeline.py` — generic temporal CHR-RAM engine, FA94 decoder, DEBF reuse, `$92AA` clear operation, 31-operation catalog, provenance/unknown-state/query API.
2. `tests/test_chr_ram_timeline.py` — synthetic unit tests plus real-ROM end-to-end integration tests.
3. Under `output/semantic-model-v2/phase-6/`:
   - `chr_ram_write_catalog.json`
   - `chr_ram_timeline.json`
   - `chr_ram_provenance.json`
   - `chr_ram_coverage_report.json`
   - `chr_ram_reconstruction.bin`
   - `chr_ram_known_mask.bin`
   - `chr_ram_comparison.json`
   - `emulator_comparison.json`
   - `verification_evidence.json`
   - `semantic_model.v2.phase6.json`
   - `semantic_model.v2.phase6.schema.json`
   - `preservation_baseline.sha256.json`
   - `preservation_verification.json`
   - `phase6_research_report.md`
   - `ACCEPTANCE_REPORT.md`

---

## 3. Preservation scope

- Every pre-existing file across root project files, `input/`, `docs/`, `output/`, `src/`, `tests/`, and `tools/` (973 non-cache files; excludes `__pycache__` and `.pytest_cache`) will be hashed into `preservation_baseline.sha256.json` **before creating any implementation artifact**.
- Per the inspection report, the existing `PHASE_6_INSPECTION_REPORT.md` is left untouched and excluded from the protected baseline.
- Existing Phase 4/5 sources, verifier, models, schemas, verification artifacts, ROM/PRG/captures, and tests will not be modified.
- Preservation verification will compare hashes at completion without relying on Git.

---

## 4. Deviations from the inspection plan

None planned. The implementation will follow the inspection report's architecture and operation list exactly. In particular:

- `chr_ram_verifier.py` remains untouched; its DEBF decoder and table parsers are reused by import.
- DE1C(23) and other table entries will be supported generically rather than restricted to `DE1C_CONTEXT`.
- Reconstruction will use ROM data and static ordering only; trace and capture data remain strictly separate validation/comparison inputs.
- Initial CHR-RAM state will be 8,192 unknown bytes.

---

## 5. Approval status

Awaiting explicit approval to proceed with implementation.
