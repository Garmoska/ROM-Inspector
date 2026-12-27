# Semantic Model v2 Migration Report — Phase 5

## 1. Scope and provenance

- **Source model:** `docs/phase-5/semantic_model.json` (schema `rom-inspector-semantic-model/1`, 266,775 bytes)
- **Source SHA-256:** `acb9479056173df5f948ef78fb537c77d746bdd037610adf822e6b01b592e767`
- **Migration module/version:** `rom_inspector.semantic_model_v2` / `1.0.0`
- **Output schema:** `rom-inspector-semantic-model/2` version `2.0.0`
- **Scope:** Phase 5 semantic model only; Phase 4 is not migrated.
- **Determinism:** fixed migration version; sequential IDs in source order; stable array/key ordering; UTF-8; LF; `indent=2`; `ensure_ascii=False`; no timestamps; no absolute paths.
- **Existing artifacts:** no v1 artifact, Phase 4/5 document, ROM/PRG/capture, Ghidra/FCEUX/MesenCE instrumentation, mapper/address model or existing pipeline output is modified by migration.

## 2. Executable migration interface

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.semantic_model_v2 migrate \
    --input docs/phase-5/semantic_model.json \
    --output-dir output/semantic-model-v2/phase-5
```

Validation: 

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.semantic_model_v2 validate \
    --input output/semantic-model-v2/phase-5/semantic_model.v2.json \
    --mapping output/semantic-model-v2/phase-5/evidence_mapping.json \
    --report output/semantic-model-v2/phase-5/validation_report.json
```

Direct script execution (`python src/rom_inspector/semantic_model_v2.py migrate ...`) is also supported. The migration refuses any source schema other than `rom-inspector-semantic-model/1`.

## 3. Complete object-count comparison

| v1 section / v2 section | v1 count | v2 count | Change |
|---|---:|---:|---|
| `functions` | 50 | 50 | unchanged |
| `call_edges` | 78 | 78 | unchanged |
| `data_locations` | 49 | 49 | unchanged |
| `tables` | 14 | 14 | unchanged |
| `graphics_formats` | 8 | 8 | unchanged |
| `claims` | 33 | 33 | unchanged |
| `runtime_observations` | 14 | 14 | unchanged |
| `artifact_inconsistencies` | 8 | 8 | unchanged |
| `evidence_references` -> `evidence.records` | 22 | 22 | unchanged count (schema v2) |
| `unresolved_hypotheses` -> `unknowns` | 12 | 12 | unchanged count (schema v2) |
| `evidence.relationships` | — | 2 | new typed relationships (explicitly justified only) |
| `proposed_probes` (inside unknowns) | — | 12 | derived 1:1 from v1 `validation_needed` |
| `reconstruction_obligations` | — | 1 | new obligations (`not_run`) |
| `claim_relationships` | — | 0 | empty reserved typed claim links |
| evidence mapping entries | — | 22 | 1:1 legacy EVxx -> EVD-#### mapping |

### Confidence preservation (exact)

| Collection | v1 distribution | v2 distribution |
|---|---|---|
| functions | `{"INFERRED": 3, "OBSERVED": 44, "STRONGLY INFERRED": 3}` | `{"INFERRED": 3, "OBSERVED": 44, "STRONGLY INFERRED": 3}` |
| claims | `{"INFERRED": 1, "OBSERVED": 24, "STRONGLY INFERRED": 8}` | `{"INFERRED": 1, "OBSERVED": 24, "STRONGLY INFERRED": 8}` |
| unresolved hypotheses / unknowns | `{"INFERRED": 7, "UNKNOWN": 5}` | `{"INFERRED": 7, "UNKNOWN": 5}` |

All v1 confidence values, statement kinds, claim wording, function/data/table/graphics-format records, addresses, call edges, runtime observations and artifact inconsistencies are preserved verbatim. Only `evidence_refs` values are remapped to EVD-#### IDs, with the original IDs kept in `legacy_evidence_refs` (and in `legacy_v1` for evidence/unknown records). No claim or hypothesis is promoted by migration.

## 4. Evidence mapping statistics

- Evidence records: **22** (1:1 with the 22 v1 `evidence_references`; entries in `evidence_mapping.json`).
- Records with declared SHA-256 text: **8**; without declared hash: **14** (listed in `missing_metadata`).
- Authority assessment: **22/22 unclassified** (no source-based authority justification exists in v1).
- Per-evidence confidence: **22/22 null** (not recorded in v1; never inferred).
- Coverage: **22/22 `not_recorded`** with `completeness_origin = missing_legacy_metadata`.
- Legacy v1 entries preserved verbatim in `legacy_v1` and legacy IDs in `legacy_ids`: **22/22** evidence records.
- Legacy evidence refs preserved on all domain records and unknowns (254 domain records + 12 unknowns = 266 records with `legacy_evidence_refs`).

Source class distribution (deterministic mapping from legacy v1 `kind`; not an authority ranking):

| source_class | count |
|---|---:|
| `address_model` | 1 |
| `derived_analysis` | 1 |
| `prior_analysis` | 1 |
| `prior_phase_artifact` | 2 |
| `rom_image` | 2 |
| `run_metadata` | 1 |
| `runtime_capture` | 7 |
| `runtime_derived_artifact` | 1 |
| `static_analysis_artifact` | 1 |
| `static_analysis_tool_output` | 4 |
| `visual_capture` | 1 |

## 5. Typed evidence relationships and source justification

### EREL-0001 — `derived_from`

- **From:** `EVD-0020` (EV20)
- **To:** `EVD-0007` (EV07)
- **Direction:** from_evidence_id (EVD-0020 / EV20) is derived_from to_evidence_id (EVD-0007 / EV07); EV20 depends on EV07.
- **Scope:** All static disassembly, table parsing and decoder emulation comprising EV20, performed over the EV07 PRG image.
- **Justification:** The v1 EV20 record states 'Derived static analysis and decoder emulation (this phase, over EV07)', the Phase 5 evidence index states that static analysis used the PRG image EV07 and that EV07 was used for all byte disassembly/table parsing/decoder verification, and the Phase 5 report describes EV20 as derived emulation over the existing PRG image. The dependency direction is explicit: EV20 is derived from EV07; the reverse is not asserted.
- **Ambiguity:** `ambiguous=false` — The source wording explicitly names EV20 as derived over EV07; no competing direction or alternative source for EV20 is stated.
- **Exact source basis:**
  - `docs/phase-5/semantic_model.json#evidence_references[EV20].path`: "Derived static analysis and decoder emulation (this phase, over EV07)"
  - `docs/phase-5/EVIDENCE_INDEX.md#L13`: "- Static analysis used the existing PRG image (\`EV07\`) and existing deterministic Python modules (\`src/rom_inspector/cpu6502.py\` opcode table/decoder, \`src/rom_inspector/cdl.py\` flag semantics) plus one-off in-memory scripts. No file was added to \`src/\` or \`tests/\`."
  - `docs/phase-5/EVIDENCE_INDEX.md#L35`: "| EV07 | \`output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg\` | 262,144-byte PRG image used for all byte disassembly/table parsing/decoder verification | \`63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f\` |"
  - `docs/phase-5/EVIDENCE_INDEX.md#L48`: "| EV20 | Derived static analysis and decoder emulation (this phase, over EV07) | Byte disassembly; table parsing; exact state-machine/stub execution of \`$D98B\`, \`$FA45/$FA86/$FA94\`, \`$DE1C/$DEBF\`, \`$BDD6/$DA5A/$DA92\`; room-renderer arithmetic; byte comparisons with EV12/EV13 | — |"
  - `docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md#L99`: "- Derived emulation (re-executing existing fixed-bank decoder/loader routines over the existing PRG image) is labelled as derived static analysis (\`EV20\`), separate from captured runtime evidence; where derived output matches a captured PPU snapshot, the match itself is OBSERVED."

### EREL-0002 — `supersedes`

- **From:** `EVD-0009` (EV09)
- **To:** `EVD-0014` (EV14)
- **Direction:** from_evidence_id (EVD-0009 / EV09) supersedes to_evidence_id (EVD-0014 / EV14) for mapper-write events; EV14 is the superseded legacy log.
- **Scope:** Mapper-write event records only: full-run events in EV09 replace the capped legacy mapper log EV14. No supersession is claimed for any other purpose.
- **Justification:** The v1 EV14 description and Phase 5 evidence index state that the full-run events in EV09 are used instead of the legacy mapper log EV14. README and PHASE_2_FINAL_REPORT document that the legacy mapper write log is capped at 3,000 of 11,581 writes while EV09 records 56,846 events including all 11,581 mapper writes for the full run (no cap). Direction is explicit: EV09 supersedes EV14 for mapper-write events.
- **Ambiguity:** `ambiguous=false` — v1 explicitly says full-run events in EV09 are used instead of EV14; the source basis is limited to mapper-write events, so the relationship is scoped to that domain and no broader supersession is recorded.
- **Exact source basis:**
  - `docs/phase-5/semantic_model.json#evidence_references[EV14].description`: "Legacy mapper write log (additional context; full-run events in EV09 used instead)."
  - `docs/phase-5/EVIDENCE_INDEX.md#L37`: "| EV09 | \`output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson\` (+ \`bank_trace_summary.json\`, \`bank_trace_header.json\`) | 56,846 events: 45,213 EXEC, 11,581 mapper_write, 52 watchpoint; active_bank/cycle/frame/registers | \`1f24a5d585f75141f89600131dbb536f2c39afd2eb70d11f4b2e111d999f98b3\` |"
  - `docs/phase-5/EVIDENCE_INDEX.md#L42`: "| EV14 | \`output/analysis-run-v2/traces/mapper_writes.log\` | Legacy mapper log (full-run events in EV09 used instead) | — |"
  - `README.md#L266`: "- The legacy mapper write log is capped at 3,000 of 11,581 writes (counters cover the full run). With \`--bank-aware\`,"
  - `PHASE_2_FINAL_REPORT.md#L109`: "- 56,846 events total; 45,213 bank-qualified EXEC events; 11,581 mapper-write events (matches full-run counter, no cap,"

No other typed evidence relationships were created. In particular, the blanket v1 `evidence_refs` on claims, functions, other domain records and Unknowns were not converted into `supports`/`corroborates`/other typed links.

## 6. Migration defaults versus research conclusions

The following values were supplied by migration and are explicitly marked with origin metadata; they are **not** newly established research conclusions:

| Document path | Migrated value | Origin | Explanation |
|---|---|---|---|
| `unknowns[*].status` | `open` | `migration_default` | v1 unresolved_hypotheses had no status field; open marks an unresolved item and is not a new research conclusion. |
| `unknowns[*].proposed_probes[*].status` | `proposed` | `migration_default` | v1 validation_needed was prose; the probe is recorded as proposed only and has no execution status. |
| `reconstruction_obligations[*].verification_status` | `not_run` | `migration_default` | Migration executes no verifier; not_run is a default, not a finding that verification failed or is unnecessary. |
| `evidence.records[*].coverage.completeness` | `not_recorded` | `missing_legacy_metadata` | v1 evidence entries had no structured coverage; not_recorded marks missing metadata, not an absence of coverage. |
| `evidence.records[*].authority_assessment.classification` | `unclassified` | `migration_policy` | v1 recorded no source-based authority justification; authority is claim-relative and is not inferred from source_class. |

Per-record origin markers: `unknowns[*].status_origin = migration_default`; `unknowns[*].proposed_probes[*].status_origin = migration_default`; `reconstruction_obligations[*].verification_status_origin = migration_default`; `evidence.records[*].coverage.completeness_origin = missing_legacy_metadata`; `evidence.records[*].authority_assessment.status = unclassified`.

## 7. Unavailable metadata

The following metadata is absent from the v1 source and is represented as null/empty, recorded in each record's `missing_metadata`, and never inferred:

- **Per evidence record:** `producer.tool`, `producer.version`, `operation.description`, `operation.parameters`, per-evidence `confidence`, structured `coverage` (`completeness=not_recorded`, `scope_description=null`, empty ranges), structured `limitations`, `rom_context.mapper` and `rom_context.submapper`.
- **Per evidence record without `sha256`:** `source_artifacts.hash_declaration` absent for EV02, EV03, EV04, EV05, EV06, EV14, EV15, EV16, EV17, EV18, EV19, EV20, EV21, EV22.
- **Per evidence record ROM context:** `rom_context.rom_sha256` is populated only for EV01/EVD-0001 because its v1 `sha256` matches `target_rom.file_sha256`; it is null for all other records.
- **Per Unknown:** `severity`, `priority`, `required_authority`, `required_confidence` and `resolution`; probe `method` and `required_inputs`.
- **Per obligation:** `actual_result`, verifier identity/version and produced evidence IDs (no verifier was executed by migration).

## 8. Unknowns and reconstruction obligation

- Unknowns migrated: **12**; all have `status=open` with `status_origin=migration_default`; confidence distribution `{"INFERRED": 7, "UNKNOWN": 5}` is preserved verbatim from v1.
- Proposed probes: **12** (PRB-0001..PRB-0012), each carrying the v1 `validation_needed` text verbatim with `status=proposed` as a migration default.
- Typed supporting/contradicting evidence lists are empty: v1 evidence refs remain untyped citations (`evidence_refs` + `legacy_evidence_refs`).
- Explicit textual claim links only: `U01` -> `CL04`; `U02` -> `CL11`.
- No hypothesis is marked resolved. Absence from CDL/traces is never recorded as proof of unreachability.

### OBL-0001 (claim `CL10`)

- **Title:** CHR-RAM byte-exact reconstruction for room 0 (frame 960)
- **Verification status:** `not_run` (origin `migration_default`); claim CL10 confidence remains `OBSERVED` — confidence and verification status are separate.
- **Expected (historical):** capture 8,192 bytes; covered 7,616; uncovered 576; mismatches 0; covered-byte matches 7,616; uncovered ranges `$07F0-$07FF`, `$0A90-$0AEF`, `$0C90-$0CEF`, `$0EB0-$0FFF`, `$1D00-$1D1F`.
- **Limitations:**
  - Historical claim only: migration does not reproduce or re-run the Phase 5 reconstruction; actual_result is null and verification_status is not_run.
  - `EVIDENCE_INDEX.md` prints Room-list-4 end as `$0B8F`, while its 416-byte size and destination arithmetic give `$0C8F`.
  - Phase 5 says "14 decoded blocks", while the table has 15 rows: 14 matching blocks plus overwritten `DE1C(6)` (0/32 match). Both accounting paths give 7,616 covered bytes.
  - Phase 5 describes the 576 uncovered bytes as stale prior-screen data; MesenCE Companion Capture 01 documents 544 clear-loop zeros plus 32 transition font bytes. v1 wording remains unchanged.
  - Emulator captures are not hardware proof, and only one frame/room is covered.

## 9. Validation results

- **Overall:** `passed` (schema valid: `true`, semantic checks valid: `true`, total errors: 0; evidence mapping checked: `true`).

| Check | Status | Errors |
|---|---|---:|
| JSON Schema Draft 2020-12 | passed | 0 |
| `duplicate_ids` | passed | 0 |
| `evidence_reference_resolution` | passed | 0 |
| `evidence_relationships_justification` | passed | 0 |
| `runtime_and_call_resolution` | passed | 0 |
| `claim_unknown_obligation_resolution` | passed | 0 |
| `claim_relationships_justification` | passed | 0 |
| `unknown_revision_consistency` | passed | 0 |
| `address_arithmetic_and_five_field_integrity` | passed | 0 |
| `artifact_hash_format` | passed | 0 |
| `missing_metadata_consistency` | passed | 0 |
| `evidence_mapping_completeness` | passed | 0 |
| `obligation_status_result_consistency` | passed | 0 |
| `migration_defaults_declared` | passed | 0 |
| `legacy_record_preservation_and_ordering` | passed | 0 |

## 10. Recorded source inconsistencies and known limitations

- `EVIDENCE_INDEX.md` prints Room-list-4 end as `$0B8F`, while its 416-byte size and destination arithmetic give `$0C8F`; recorded in OBL-0001 limitations, not corrected in v1.
- Phase 5 says "14 decoded blocks", while the table has 15 rows: 14 matching blocks plus overwritten `DE1C(6)` (0/32 match). Both accounting paths give 7,616 covered bytes.
- Phase 5 describes the 576 uncovered bytes as stale prior-screen data; MesenCE Companion Capture 01 documents 544 clear-loop zeros plus 32 transition font bytes. v1 wording is unchanged.
- Authority remains unclassified for every evidence record; the mapping is representation-only and does not establish capture completeness, tool versions or per-evidence confidence.
- Phase 4 is not migrated; the CHR-RAM verifier is not implemented; no REA integration exists.

