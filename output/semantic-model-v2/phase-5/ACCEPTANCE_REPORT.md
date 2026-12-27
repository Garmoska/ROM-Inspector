# Semantic Model v2 — Final Acceptance Report (Phase 5)

**Date of implementation:** 2026-12-25  
**Source model:** `docs/phase-5/semantic_model.json` (schema `rom-inspector-semantic-model/1`, 266,775 bytes, SHA-256 `acb9479056173df5f948ef78fb537c77d746bdd037610adf822e6b01b592e767`)  
**Output model:** `output/semantic-model-v2/phase-5/semantic_model.v2.json`  
**Result:** Passed — implementation complete, validation passed, all protected files byte-identical.

---

## 1. Files created and modified

### Created (implementation)

- `src/rom_inspector/semantic_model_v2.schema.json` — JSON Schema Draft 2020-12, strict `additionalProperties: false`
- `src/rom_inspector/semantic_model_v2.py` — deterministic migration, validation, evidence mapping and reports; documented CLI/Python API
- `tests/test_semantic_model_v2.py` — 22 tests covering the 13 requested cases plus preservation, determinism, CLI and CHR accounting
- `docs/semantic-model-v2/SEMANTIC_MODEL_V2.md` — v2 format, policies, migration command and boundaries
- `output/semantic-model-v2/phase-5/semantic_model.v2.json`
- `output/semantic-model-v2/phase-5/semantic_model.v2.schema.json` (byte-identical to packaged schema)
- `output/semantic-model-v2/phase-5/evidence_mapping.json`
- `output/semantic-model-v2/phase-5/migration_report.md`
- `output/semantic-model-v2/phase-5/validation_report.json`
- `output/semantic-model-v2/phase-5/preservation_baseline.sha256.json` (pre-change SHA-256 of 946 existing files)
- `output/semantic-model-v2/phase-5/preservation_verification.json` (post-change verification)
- `output/semantic-model-v2/phase-5/ACCEPTANCE_REPORT.md` (this report)

### Modified (as approved in proposal §6)

- `pyproject.toml` — added `jsonschema>=4.18`, package-data entry for the schema
- `requirements.txt` — added `jsonschema>=4.18`

### Unmodified

All Phase 4/5 artifacts, ROM/PRG files, captures, Ghidra/FCEUX/MesenCE files, mapper/address model, existing source modules, existing tests, tools and existing pipeline outputs.

---

## 2. Final v2 architecture

Schema `rom-inspector-semantic-model/2`, version `2.0.0`:

- `schema_definition` — v2 vocabularies, policies, ID conventions, ordering, record keys, and verbatim v1 schema definition in `legacy_v1_schema_definition`.
- `document_metadata` — deterministic migration provenance (source path relative with forward slashes, SHA-256, size), no timestamps/absolute paths, `migration_defaults`, missing-metadata/epistemic-preservation policies.
- `target_rom`, `address_model_reference`, `subsystem` — preserved verbatim (including canonical five-field address model).
- `evidence` — `{records: EVD-0001…EVD-0022, relationships: EREL-0001…EREL-0002}`. Records separate `kind` → deterministic `source_class` from claim-relative `authority_assessment` (all `unclassified`). Legacy `evidence_refs` remain untyped in `legacy_evidence_refs`; legacy entries preserved in `legacy_v1`.
- `unknowns` — `UNK-0001…UNK-0012` from v1 `unresolved_hypotheses`, with probes `PRB-0001…PRB-0012`, revision history, preserved confidence, untyped `evidence_refs`/`legacy_evidence_refs`, empty typed supporting/contradicting lists, explicit textual claim links only.
- `reconstruction_obligations` — `OBL-0001` for `CL10`, `verification_status = not_run`, `actual_result = null`, verifier null, produced evidence empty.
- Domain arrays (`functions`, `call_edges`, `data_locations`, `tables`, `graphics_formats`, `claims`, `runtime_observations`, `artifact_inconsistencies`) preserved with v1 IDs, shapes and text; only `evidence_refs` remapped and `legacy_evidence_refs` added.
- `claim_relationships` — empty in Phase 5; optional `command_set` reserved for future Phase 4 compatibility.

### Executable interface

Documented in `SEMANTIC_MODEL_V2.md` and `migration_report.md`:

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.semantic_model_v2 migrate --input docs/phase-5/semantic_model.json --output-dir output/semantic-model-v2/phase-5
python -m rom_inspector.semantic_model_v2 validate --input output/semantic-model-v2/phase-5/semantic_model.v2.json --mapping output/semantic-model-v2/phase-5/evidence_mapping.json --report output/semantic-model-v2/phase-5/validation_report.json
```

Direct script execution (`python src/rom_inspector/semantic_model_v2.py migrate ...`) also works.

---

## 3. Migration statistics and complete object-count comparison

| Section | v1 | v2 | Result |
|---|---:|---:|---|
| `functions` | 50 | 50 | unchanged |
| `call_edges` | 78 | 78 | unchanged |
| `data_locations` | 49 | 49 | unchanged |
| `tables` | 14 | 14 | unchanged |
| `graphics_formats` | 8 | 8 | unchanged |
| `claims` | 33 | 33 | unchanged |
| `runtime_observations` | 14 | 14 | unchanged |
| `artifact_inconsistencies` | 8 | 8 | unchanged |
| `evidence_references` → `evidence.records` | 22 | 22 | 1:1 |
| `unresolved_hypotheses` → `unknowns` | 12 | 12 | 1:1 |
| `evidence.relationships` | — | 2 | new, explicitly justified |
| `proposed_probes` | — | 12 | from `validation_needed` |
| `reconstruction_obligations` | — | 1 | `not_run` |
| `claim_relationships` | — | 0 | empty |
| evidence mapping entries | — | 22 | complete |

Confidence distributions are identical:

- Functions: `44 OBSERVED / 3 STRONGLY INFERRED / 3 INFERRED`
- Claims: `24 OBSERVED / 8 STRONGLY INFERRED / 1 INFERRED`
- Unknowns: `5 UNKNOWN / 7 INFERRED`

`CL10` remains `OBSERVED` while `OBL-0001` is `not_run`.

Validation summary: schema valid, 14/14 semantic checks passed, 0 errors.

---

## 4. Evidence mapping statistics

- 22 evidence records → 22 `evidence_mapping.json` entries (`EV01…EV22` → `EVD-0001…EVD-0022`) plus `reverse_lookup`, lossless and 1:1.
- Source classes (from legacy `kind` only): `runtime_capture` 7, `static_analysis_tool_output` 4, `rom_image` 2, `prior_phase_artifact` 2, `address_model` 1, `derived_analysis` 1, `prior_analysis` 1, `run_metadata` 1, `runtime_derived_artifact` 1, `static_analysis_artifact` 1, `visual_capture` 1.
- Authority: 22/22 `unclassified`.
- Per-evidence confidence: 22/22 `null` (missing legacy metadata).
- Coverage: 22/22 `not_recorded` with `completeness_origin = missing_legacy_metadata`.
- SHA-256 declarations present: 8 (EV01, EV07, EV08, EV09, EV10, EV11, EV12, EV13); absent: 14.
- Legacy untyped citations preserved on all 254 domain records + 12 unknowns = 266 records with `legacy_evidence_refs`.
- `rom_context.rom_sha256` populated only for EV01 because its v1 SHA-256 equals `target_rom.file_sha256`.

---

## 5. Explicitly unavailable metadata

All absent values are null/empty, named in `missing_metadata`, and not inferred:

- **Per evidence:** `producer.tool`, `producer.version`, `operation.description`, `operation.parameters`, per-evidence `confidence`, structured `coverage` (`completeness`, `scope_description`, covered/uncovered ranges), structured `limitations`, `rom_context.mapper`, `rom_context.submapper`; `rom_context.rom_sha256` except EV01; `source_artifacts.hash_declaration` for EV02, EV03, EV04, EV05, EV06, EV14, EV15, EV16, EV17, EV18, EV19, EV20, EV21, EV22.
- **Per Unknown:** `severity`, `priority`, `required_authority`, `required_confidence`, `resolution`; probe `method`, `required_inputs`.
- **Per obligation:** `actual_result`, verifier identity/version, produced evidence IDs.

---

## 6. Migration defaults versus research conclusions

Explicitly marked with origin metadata and listed in `document_metadata.migration_defaults`:

| Path | Value | Origin |
|---|---|---|
| `unknowns[*].status` | `open` | `migration_default` |
| `unknowns[*].proposed_probes[*].status` | `proposed` | `migration_default` |
| `reconstruction_obligations[*].verification_status` | `not_run` | `migration_default` |
| `evidence.records[*].coverage.completeness` | `not_recorded` | `missing_legacy_metadata` |
| `evidence.records[*].authority_assessment.classification` | `unclassified` | `migration_policy` |

Each Unknown also carries `status_origin`, `status_note`, preserved v1 `confidence` with `confidence_origin = legacy_v1`, and explicitly empty typed evidence lists. Absence from CDL/traces is never recorded as proof of unreachability.

---

## 7. Justification for every typed Evidence relationship

- **EREL-0001 — `derived_from`: EVD-0020 (EV20) → EVD-0007 (EV07).**
  - Direction: EV20 is derived from / depends on EV07.
  - Exact sources recorded: `semantic_model.json` EV20 path “Derived static analysis and decoder emulation (this phase, over EV07)”; `EVIDENCE_INDEX.md` L13, L35, L48; `SEMANTIC_RECONSTRUCTION_REPORT.md` L99.
  - Ambiguity: `false` — explicit dependency wording, no reverse direction stated.
- **EREL-0002 — `supersedes`: EVD-0009 (EV09) → EVD-0014 (EV14).**
  - Direction: EV09 (full-run trace) supersedes EV14 (legacy mapper log), scoped to mapper-write events.
  - Exact sources recorded: `semantic_model.json` EV14 description “full-run events in EV09 used instead”; `EVIDENCE_INDEX.md` L37/L42; `README.md` L266 (legacy log capped at 3,000 of 11,581 writes); `PHASE_2_FINAL_REPORT.md` L109 (EV09 11,581 mapper events, no cap).
  - Ambiguity: `false` — explicit replacement wording, scope limited to mapper-write events.

Tests verify every recorded quotation appears verbatim in its cited source file. No other typed relationships were created; legacy blanket citations were not promoted to `supports`/`corroborates`.

---

## 8. Deterministic migration test results

Two independent CLI runs into separate temporary directories exited 0 and produced byte-identical files:

| File | Bytes | SHA-256 |
|---|---:|---|
| `semantic_model.v2.json` | 437,560 | `caf1aae64e5ae906dfb0bffd6ef13b47e532f98428a64cd3e5eaf91cc448bf28` |
| `semantic_model.v2.schema.json` | 57,737 | `18643bab2a1716133113d3e6897ac2d256ab6414949414adf350f35d317f1c10` |
| `evidence_mapping.json` | 13,763 | `7b1fb064dd20537588ff48b153de15a98d3880b73a5ebe5877cdd633fc82a151` |
| `migration_report.md` | 16,132 | `f96e046d2217686b27fcf6a258084164b6dbe9f497ec8eaa378d15c2075b0825` |
| `validation_report.json` | 4,784 | `7e67ad78a43189664eac890d58c2a73dd673a0a6d14abfea982452873dec3184` |

Delivered files match fresh runs byte-for-byte; no timestamps, absolute paths, BOM or CRLF were found.

---

## 9. Complete test-suite results

- Existing baseline tests (excluding new file): **116 passed** — baseline preserved.
- New tests: **22 passed** — valid/invalid schema, duplicate IDs, unresolved refs, invalid claim relationships, revision history, address records, deterministic migration, CLI validate, v1 claim/confidence/domain preservation, evidence ref mapping, missing metadata, confidence/obligation separation, migration defaults, relationship justification, untyped legacy refs, strict schema, source-schema refusal, deliverable validity, CHR accounting/artifact hashes.
- Full suite: **138 passed in 4.73s**.

---

## 10. SHA-256 preservation verification

`preservation_verification.json`: **result `passed`, discrepancies `[]`**.

- Baseline: 946 files hashed before modification; 944 byte-identical, 2 expectedly modified (`pyproject.toml`, `requirements.txt`).
- All protected categories byte-identical:
  - Phase 4 artifacts 3/3
  - Phase 5 artifacts 3/3
  - ROM files 7/7
  - Captures 340/340
  - Existing pipeline outputs 443/443
  - Existing source/tests 38/38
  - Tools 97/97
  - Docs/reports 12/12
- No missing files and no unexpected new files outside approved scope.

---

## 11. Known limitations and recommended next step

- `OBL-0001` is intentionally `not_run`: the CHR-RAM decoder/verifier is not implemented, so the historical 7,616/576/0-mismatch result remains a preserved v1 claim only.
- Authority remains `unclassified` for every record by design; no claim-relative authority assessments were justified from v1 source material.
- Per-evidence producer/tool/version, confidence, structured coverage and limitations were not recorded in v1 and remain unavailable/null.
- Recorded source inconsistencies are preserved rather than corrected: Room-list-4 end `$0B8F` vs arithmetic `$0C8F`; “14 decoded blocks” vs 15 table rows; Phase 5 “stale prior-screen” wording for 576 bytes vs MesenCE 544 clear-loop zeros + 32 transition font bytes.
- Phase 4 is not migrated; `claim_relationships` and optional `command_set` remain unpopulated.

**Recommended next step:** implement a deterministic read-only CHR-RAM verifier satisfying `OBL-0001`’s acceptance criteria (input hash checks, 8,192-byte output, exact block accounting and uncovered ranges), then record its result/evidence in the obligation without changing claim `CL10`’s existing confidence unless the verification genuinely justifies a revision under an explicit claim-relative authority assessment.
