# Semantic Model v2 — Format and Migration Documentation

**Schema identifiers:** `rom-inspector-semantic-model/2` / `schema_version: "2.0.0"`  
**Schema file:** `src/rom_inspector/semantic_model_v2.schema.json` (JSON Schema Draft 2020-12)  
**Implementation:** `src/rom_inspector/semantic_model_v2.py`  
**Phase 5 deliverables:** `output/semantic-model-v2/phase-5/`  
**Scope:** opt-in v2 representation of the Phase 5 semantic model only. Phase 4 is not migrated. All v1 artifacts remain unchanged.

---

## 1. Design principles

1. **Preserve the epistemic state of v1 exactly.** Every v1 confidence value, statement kind, claim wording, function/data/table/graphics-format/observation/inconsistency record, address and count is preserved verbatim. Migration never promotes, resolves or strengthens a conclusion.
2. **Separate source classification from authority.**
   - `source_class` is a deterministic classification of the *type* of source artifact, mapped only from the legacy v1 `kind`.
   - `authority_assessment` is claim-relative and remains `unclassified` unless explicitly justified by source evidence naming a claim and quoting a source basis. Runtime evidence is not universally more authoritative than static evidence.
3. **Preserve legacy evidence references as explicitly untyped.**
   - Every domain record and Unknown carrying v1 `evidence_refs` keeps the original list verbatim in `legacy_evidence_refs` and gets the same citations remapped to `EVD-####` IDs in `evidence_refs`.
   - Legacy citations are **not** converted into `supports`, `corroborates` or any other typed relationship.
4. **Distinguish migration defaults from research conclusions.**
   - Values supplied by migration (for example `status=open`, `verification_status=not_run`, `probe status=proposed`) carry explicit origin markers and are listed in `document_metadata.migration_defaults`.
   - `coverage.completeness=not_recorded` has `completeness_origin=missing_legacy_metadata`: it records that v1 had no structured coverage, not that coverage is absent.
   - Metadata v1 did not record is `null`/empty, listed in each record's `missing_metadata`, and never inferred.
5. **Justify evidence relationships.** Typed evidence relationships exist only when the type and direction are explicitly supported by source material. Each records its endpoints, direction, scope, justification, exact source quotations and a non-ambiguous assessment.
6. **Strict schema.** Every object uses `additionalProperties: false`; IDs, enums, hash formats and nullable fields are constrained.

---

## 2. Top-level structure

| Section | Contents |
|---|---|
| `schema`, `schema_version` | Fixed identifiers `rom-inspector-semantic-model/2`, `2.0.0`. |
| `schema_definition` | v2 vocabularies, policies, ID conventions, record keys, ordering rules, and the verbatim v1 `schema_definition` in `legacy_v1_schema_definition`. |
| `document_metadata` | Migration version/module, deterministic source path (relative, forward slashes) and SHA-256/size, scope, determinism declaration, migrated/preserved/added sections, `migration_defaults`, missing-metadata and epistemic-preservation policies. No timestamps or absolute paths. |
| `target_rom`, `address_model_reference`, `subsystem` | Preserved verbatim from v1 (including the canonical five-field address model). |
| `evidence` | `{records, relationships}` — `EVD-####` records and `EREL-####` typed relationships. |
| `unknowns` | `UNK-####` records migrated from v1 `unresolved_hypotheses`, with embedded `PRB-####` proposed probes. |
| `reconstruction_obligations` | `OBL-####` verification obligations separated from claim confidence. |
| `functions`, `call_edges`, `data_locations`, `tables`, `graphics_formats`, `claims`, `runtime_observations`, `artifact_inconsistencies` | v1 domain arrays with the same record shapes, IDs and content; only `evidence_refs` are remapped and `legacy_evidence_refs` added. |
| `claim_relationships` | Typed claim-to-claim links (`CREL-####`); empty for the Phase 5 migration. |
| `command_set` (optional) | Reserved for future Phase 4 compatibility; not populated. |

### ID conventions

- Evidence records: `EVD-0001`…`EVD-0022` (1:1 with v1 `EV01`…`EV22`).
- Evidence relationships: `EREL-0001`… (2 in Phase 5).
- Unknowns: `UNK-0001`…`UNK-0012` (1:1 with v1 `U01`…`U12`).
- Proposed probes: `PRB-0001`…`PRB-0012`.
- Reconstruction obligations: `OBL-0001`.
- Claim relationships: `CREL-####` (none in Phase 5).
- Migrated domain IDs (`fn_*`, `CE##`, `D##_*`, `T##_*`, `GF##`, `CL##`, `R##`, `I##`) are unchanged.

---

## 3. Evidence records

Each `evidence.records[]` entry contains:

- `id` (`EVD-####`), `legacy_ids` (`["EVxx"]`), `kind` (v1 kind verbatim), `source_class`.
- `source_class_assignment`: `{basis: "legacy_v1_kind", legacy_kind, policy: "semantic_model_v2_legacy_kind_to_source_class"}`.
- `subject_identity`: v1 `path` and `description` preserved verbatim as `path_declaration` / `description_declaration`.
- `rom_context`: nullable `rom_sha256`, `mapper`, `submapper` plus `origin`. `rom_sha256` is populated only for EV01 because its declared hash matches `target_rom.file_sha256`; mapper/submapper are null for every record (not recorded in v1).
- `producer`: nullable `tool`, `version`, with `origin`.
- `operation`: nullable `description`, `parameters`, with `origin`.
- `source_artifacts`: `identity`, raw `hash_declaration_text` (verbatim v1 `sha256`), deterministically split `hash_declarations` (`label`, `declared_value`, `algorithm`, `extraction`), and `hash_declaration_origin`. Composite strings (EV08 ` / `, EV12/EV13 `; `) are split without computing or inferring hashes.
- `authority_assessment`: `status` (`unclassified` or `explicitly_justified`), `classification` (`unclassified`/`direct`/`corroborating`/`contextual`/`contradicting`), `claim_relative: true`, nullable `claim_id`/`basis`, `source_basis`, and `note`. Schema requires that `unclassified` carries no claim/basis; any `explicitly_justified` assessment requires a claim ID, classification, basis and source quotation.
- `confidence`: always `null` in the Phase 5 migration (`confidence_origin = missing_legacy_metadata`) because v1 recorded none per evidence.
- `coverage`: `completeness` (`complete`/`partial`/`selected`/`not_recorded`), `completeness_origin`, nullable `scope_description`, covered/uncovered ranges. All 22 migrated records are `not_recorded` with origin `missing_legacy_metadata`.
- `limitations` (empty; origin `missing_legacy_metadata`), `missing_metadata` (canonical list of absent fields), and `legacy_v1` (the original v1 entry verbatim).

### `source_class` policy (deterministic from legacy v1 `kind`)

| legacy v1 `kind` | `source_class` |
|---|---|
| `input_rom`, `prg_image` | `rom_image` |
| `address_model` | `address_model` |
| `static_resolver`, `ghidra_export`, `ghidra_decompile` | `static_analysis_tool_output` |
| `fixed_bank_disassembly` | `static_analysis_artifact` |
| `derived_static` | `derived_analysis` |
| `cdl`, `runtime_trace`, `runtime_state`, `ram_snapshots`, `ppu_snapshots`, `mapper_log`, `cpu_traces` | `runtime_capture` |
| `runtime_join` | `runtime_derived_artifact` |
| `screenshots` | `visual_capture` |
| `poc_findings` | `prior_analysis` |
| `prior_phase_deliverable`, `prior_phase_reports` | `prior_phase_artifact` |
| `run_metadata` | `run_metadata` |
| any other kind | `unclassified` |

`source_class` carries **no authority ranking**. It must not be read as saying runtime evidence is stronger than static evidence or vice versa.

---

## 4. Typed evidence relationships

`evidence.relationships[]` uses `EREL-####` with `type` in `supports`, `contradicts`, `corroborates`, `derived_from`, `qualifies`, `supersedes`. Direction convention: `from_evidence_id` is the subject of the verb (for `derived_from`, `from` is derived from `to`; for `supersedes`, `from` supersedes `to`).

Only two relationships are created for Phase 5, both grounded in explicit source wording:

| ID | Type | From | To | Exact basis |
|---|---|---|---|---|
| `EREL-0001` | `derived_from` | `EVD-0020` (EV20) | `EVD-0007` (EV07) | EV20 is "Derived static analysis and decoder emulation (this phase, over EV07)"; `EVIDENCE_INDEX.md` L13/L35/L48 and `SEMANTIC_RECONSTRUCTION_REPORT.md` L99 state static analysis/emulation was performed over the PRG image EV07. |
| `EREL-0002` | `supersedes` | `EVD-0009` (EV09) | `EVD-0014` (EV14) | EV14 description: "Legacy mapper write log (additional context; full-run events in EV09 used instead)"; `EVIDENCE_INDEX.md` L37/L42; `README.md` L266 (legacy log capped at 3,000 of 11,581); `PHASE_2_FINAL_REPORT.md` L109 (EV09 11,581 mapper events, no cap). Scoped to mapper-write events. |

Each relationship stores its `direction`, `scope`, `justification`, `source_basis` (exact file/line + quotation) and `ambiguity_assessment` (`ambiguous: false` is schema-enforced). No other typed links are inferred from blanket citations.

---

## 5. Unknowns and proposed probes

`unknowns[]` (`UNK-####`) preserves v1 hypothesis fields:

- `research_question` = v1 `hypothesis`; `confidence` = v1 confidence verbatim; `legacy_v1` = original record.
- `evidence_refs` (remapped) and `legacy_evidence_refs` (original) carry the untyped v1 citations; `evidence_refs_semantics = untyped_legacy_citations_remapped_to_v2_ids`. `supporting_evidence_ids` and `contradicting_evidence_ids` are empty: migration does not promote citations into typed support.
- `status` (`open`/`investigating`/`resolved`/`withdrawn`/`blocked`) is `open` with `status_origin = migration_default` and an explanatory `status_note`; no hypothesis is marked resolved.
- `proposed_probes[]` (`PRB-####`) carries v1 `validation_needed` verbatim in `description`, with `status = proposed` and `status_origin = migration_default`; `method`/`required_inputs` are unrecorded.
- `linked_claim_ids` only contains explicit textual links found in v1 claim text/questions (`U01 -> CL04`, `U02 -> CL11`); `linked_unknown_ids` is empty.
- `revision: 1` with one `revision_history` entry (`migrated_from_v1`); `missing_metadata` lists `severity`, `priority`, `required_authority`, `required_confidence`, `resolution`, all of which are null.

---

## 6. Reconstruction obligations

`OBL-0001` targets claim `CL10` (Phase 5 CHR-RAM reconstruction):

- `required_inputs`: EV01 target ROM, EV07 PRG image, EV13 frame-960 CHR capture (with required SHA-256 values), plus the documented `$DEBF` block specification/procedure.
- `expected_result`: historical documentation of 8,192-byte capture, 7,616 covered bytes, 576 uncovered bytes, 0 mismatches, alongside the explicit uncovered ranges.
- `verification_status: "not_run"` (`verification_status_origin = migration_default`), `actual_result: null`, verifier identity/version null, produced evidence `[]`.
- `limitations` records the historical-only nature, the Room-list-4 end-address typo, the 14-vs-15 block-count wording, the MesenCE 576-byte composition note and single-frame/emulator caveats.

Claim `CL10` remains `OBSERVED`; confidence and verification status are separate fields.

---

## 7. Validation

`build_validation_report` / `validate` performs:

1. **Schema validation** with `jsonschema` (`Draft202012Validator`) against `semantic_model_v2.schema.json`.
2. **Semantic checks** (14 independent checks): duplicate IDs; evidence reference resolution; evidence relationship resolution/justification; runtime observation and call-edge resolution; claim/unknown/obligation resolution; claim relationship resolution; unknown revision history; canonical five-field address arithmetic and integrity; artifact hash format; missing-metadata consistency; evidence-mapping completeness (when a mapping is supplied); obligation status/result/accounting consistency; migration-default declarations; legacy preservation and ordering.

The generated `validation_report.json` records schema validity, every semantic check (status, error count, errors), whether the mapping was checked, a summary and object counts. It contains no timestamps.

---

## 8. Migration CLI

Run from the repository root.

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.semantic_model_v2 migrate `
    --input docs/phase-5/semantic_model.json `
    --output-dir output/semantic-model-v2/phase-5
```

Arguments:

- `--input` (required): path to the v1 model (`schema` must be `rom-inspector-semantic-model/1`; other schemas are refused with exit code 2).
- `--output-dir` (required): directory receiving the five deliverables. Created if absent.

Outputs (all UTF-8, LF, `indent=2`, `ensure_ascii=False`, no timestamps/absolute paths):

- `semantic_model.v2.json`
- `semantic_model.v2.schema.json` (byte-identical copy of the packaged schema)
- `evidence_mapping.json`
- `migration_report.md`
- `validation_report.json`

Validation command (retained for future verifiers):

```powershell
$env:PYTHONPATH = "src"
python -m rom_inspector.semantic_model_v2 validate `
    --input output/semantic-model-v2/phase-5/semantic_model.v2.json `
    --mapping output/semantic-model-v2/phase-5/evidence_mapping.json `
    --report output/semantic-model-v2/phase-5/validation_report.json
```

`validate` accepts `--input` (required), optional `--mapping`, optional `--schema`, optional `--report`; exit code 0 = passed, 1 = validation failed, 2 = input error.

Direct execution also works without `PYTHONPATH`:

```powershell
python src/rom_inspector/semantic_model_v2.py migrate --input docs/phase-5/semantic_model.json --output-dir output/semantic-model-v2/phase-5
```

Determinism: two independent runs into separate directories produce byte-identical files; this is covered by `tests/test_semantic_model_v2.py`.

Python API: `load_v1_model`, `migrate_v1_document`, `migrate_file`, `build_validation_report`, `validate_mapping`, `load_schema`, `dump_json`.

---

## 9. Evidence mapping file

`evidence_mapping.json` (`rom-inspector-semantic-model-v2-evidence-mapping/1`) contains `entry_count`, 22 `entries` (`legacy_id`, `evidence_id`, `kind`, `source_class`, `authority_assessment`, verbatim `legacy_entry`) and a `reverse_lookup` object (`EVxx -> EVD-####`). It is a lossless bidirectional map for recovering every v1 citation and is validated for completeness, 1:1 correspondence and round-trip of `evidence_refs`/`legacy_evidence_refs`.

---

## 10. Preservation and boundaries

- v1 artifacts (`docs/phase-4/*`, `docs/phase-5/*`), ROM files, captures, Ghidra/FCEUX/MesenCE artifacts and existing pipeline outputs are not modified by this implementation; `output/semantic-model-v2/phase-5/preservation_baseline.sha256.json` and `preservation_verification.json` record pre/post SHA-256 verification.
- Only `pyproject.toml` and `requirements.txt` are modified (adding `jsonschema>=4.18` and package-data for the schema).
- The NES-specific domain model, canonical five-field address representation, mapper and address model, existing semantic reconstruction pipeline, Phase 4 model, CHR-RAM verifier and REA are untouched / not implemented here.
