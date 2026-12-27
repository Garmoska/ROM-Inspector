# ROM Inspector Semantic Model v2 — Inspection and Implementation Proposal

**Status:** Proposal — awaiting explicit approval. No implementation files or existing artifacts have been modified. This document is the only file added.

## 1. Inspection summary (read-only)

- **Repository:** `C:\Leonov\rom-inspector`; not a Git worktree (`git status` unavailable).
- **Existing test baseline:** `116 passed` (`pytest`, with cache/bytecode writes disabled).
- **Phase 5 v1 model:** `docs/phase-5/semantic_model.json`
  - Schema: `rom-inspector-semantic-model/1`
  - Size: 266,775 bytes
  - SHA-256: `acb9479056173df5f948ef78fb537c77d746bdd037610adf822e6b01b592e767`
  - Counts: 50 functions, 78 call edges, 49 data locations, 14 tables, 8 graphics formats, 33 claims, 14 runtime observations, 12 unresolved hypotheses, 8 inconsistencies, 22 evidence references.
  - Confidence distribution:
    - Functions: 44 OBSERVED / 3 STRONGLY INFERRED / 3 INFERRED
    - Claims: 24 OBSERVED / 8 STRONGLY INFERRED / 1 INFERRED
    - Unresolved hypotheses: 5 UNKNOWN / 7 INFERRED
- **Integrity checks on v1:**
  - No duplicate IDs.
  - No dangling evidence, runtime or call-edge references.
  - All 78 call-edge endpoints and function call-edge links resolve.
  - Function/table address arithmetic matches the canonical five-field address model.
- **Phase 4:** inspected for context only; `docs/phase-4/*` is out of scope and will not be migrated.
- **MesenCE Companion Capture 01:** capture manifest, methodology, cross-emulator comparison and derived `chr.json` are present. Frame-960 CHR capture is recorded as byte-identical between FCEUX and MesenCE (`8e4136ec…`).
- **CHR-RAM figures verified against artifacts:**
  - Frame-960 FCEUX capture exists: 8,192 bytes, SHA-256 `8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226`.
  - The EVIDENCE_INDEX block table arithmetic yields **7,616 covered bytes** and **576 uncovered bytes** (`$07F0–$07FF`, `$0A90–$0AEF`, `$0C90–$0CEF`, `$0EB0–$0FFF`, `$1D00–$1D1F`).
  - The **zero-mismatch** result is a historical Phase 5 claim over a derived reconstruction; it cannot be independently confirmed without implementing the decoder/reconstruction, which is explicitly out of scope.

## 2. Current v1 limitations

- Evidence entries are lightweight references (`id`, `path`, `kind`, `description`, optional hash). They lack structured producer/tool/version, operation, authority, confidence, coverage, limitations and typed relationships.
- Evidence is cited through generic blanket `evidence_refs` lists: all 33 claims cite the same six IDs, and all functions use one of two generic sets. There is no claim-specific support typing.
- Unknowns are static `unresolved_hypotheses` records with no status, revision history, severity, structured probes, explicit claim links or authority/confidence requirements.
- Verification is prose-only in `EVIDENCE_INDEX.md`; there are no reconstruction obligations and no separation between claim confidence and verification status.
- Hashes are missing for most evidence entries or embedded as composite text.
- No schema or reusable validator exists for the v1 model.

## 3. Proposed Semantic Model v2 structure

**Schema identifiers:** `schema: "rom-inspector-semantic-model/2"` and `schema_version: "2.0.0"`.

**Top-level sections:**

1. `schema`, `schema_version`, `schema_definition` — v2 vocabularies, ID conventions, unknown-field policy, address rules, interpretation policies.
2. `document_metadata` — deterministic migration provenance (migration version, source path and source SHA-256); no timestamps or absolute paths.
3. `target_rom`, `address_model_reference`, `subsystem` — preserved from v1.
4. `evidence` — `{records, relationships}`:
   - **Evidence records:** `EVD-0001…`, `legacy_ids: ["EV01"]`, kind, subject identity, nullable ROM SHA-256/mapper/submapper, producer/tool/version, operation/parameters, source artifact identity and hash declarations, structured authority, nullable confidence, structured coverage, limitations, missing-metadata list, and verbatim `legacy_v1` entry.
   - **Relationships:** `EREL-0001…` with typed `supports`, `contradicts`, `corroborates`, `derived_from`, `qualifies`, `supersedes`; endpoints must resolve.
   - Authority, confidence and coverage remain separate objects.
5. `unknowns` — `UNK-0001…` with `legacy_ids: ["U01"]`, revision, research question, status (`open` / `investigating` / `resolved` / `withdrawn` / `blocked`), severity/priority, required authority/confidence, supporting/contradicting evidence IDs, proposed probes, resolution explanation, linked claims/unknowns, revision history and preserved v1 hypothesis fields.
6. `reconstruction_obligations` — `OBL-0001…` with claim ID, method, required inputs, expected result, acceptance criteria, nullable actual result, verification status (`not_run` / `passed` / `failed` / `inconclusive` / `blocked`), verifier identity/version, produced evidence IDs and limitations.
7. Existing domain arrays kept under their v1 names and record shapes: `functions`, `call_edges`, `data_locations`, `tables`, `graphics_formats`, `claims`, `runtime_observations`, `artifact_inconsistencies`, plus optional `command_set` for future Phase 4 compatibility.
8. `claim_relationships` — typed claim-to-claim links, empty for the Phase 5 migration unless explicitly present.

`unresolved_hypotheses` is migrated into `unknowns`; `evidence_references` is migrated into `evidence.records`. Original IDs and records are preserved via `legacy_ids`/`legacy_v1` and the mapping file.

### Controlled vocabulary outline

- **Confidence:** `OBSERVED`, `STRONGLY INFERRED`, `INFERRED`, `SPECULATIVE`, `UNKNOWN` (unchanged from v1).
- **Authority classes (coarse migration policy from v1 `kind`):** `primary_artifact`, `runtime_capture`, `tool_output`, `derived_analysis`, `prior_reconstruction`, `contextual`, `unclassified`.
- **Coverage completeness:** `complete`, `partial`, `selected`, `not_recorded`.
- **Unknown statuses:** `open`, `investigating`, `resolved`, `withdrawn`, `blocked`.
- **Obligation verification statuses:** `not_run`, `passed`, `failed`, `inconclusive`, `blocked`.
- **Evidence relationship types:** `supports`, `contradicts`, `corroborates`, `derived_from`, `qualifies`, `supersedes`.
- **ID conventions:** `EVD-####`, `EREL-####`, `UNK-####`, `PRB-####`, `OBL-####`; migrated domain IDs (`fn_*`, `CE##`, `D##_*`, `T##_*`, `GF##`, `CL##`, `R##`, `I##`) remain unchanged.
- **Unknown-field policy:** strict — all objects use `additionalProperties: false`.

## 4. Proposed migration rules

- **Evidence:** 22 v1 entries → 22 v2 records, 1:1. Legacy `EVxx` IDs are preserved and mapped explicitly. Authority is a deterministic, documented migration policy based only on v1 `kind`, marked as such. Tool versions, producers, operation details, confidence and structured coverage are left missing where v1 did not record them. No metadata is inferred from filenames, docs or other phases.
- **Relationships:** create only explicitly stated links (e.g., `EV20 derived_from EV07`; `EV09 supersedes EV14` for full-run mapper events). No inferred supports/corroborates graph.
- **Unknowns:** initial revision 1, status `open`, v1 confidence preserved unchanged, `validation_needed` mapped to a proposed probe, v1 evidence refs mapped as supporting citations, explicit text links only (`U01→CL04`, `U02→CL11`). Severity, priority and requirements remain unspecified. No hypothesis is marked resolved by migration. The model explicitly records that absence from CDL/traces is not proof of unreachability.
- **Domain objects:** copied without semantic changes; only `evidence_refs` values are remapped. All claim text, confidence, statement kinds, call edges, addresses, counts and inconsistencies remain unchanged. Source typos/inconsistencies are preserved and reported, not corrected.
- **Determinism:** fixed migration version `1.0.0`, sequential IDs in source order, stable ordering, `indent=2`, `ensure_ascii=False`, no timestamps. Running twice to separate directories must produce byte-identical outputs.

## 5. Phase 5 CHR-RAM readiness design

`OBL-0001` will target claim `CL10`:

- **Method:** byte-exact reconstruction of the 8,192-byte CHR-RAM image from the verified PRG using the documented block list; compare covered bytes against the frame-960 capture.
- **Required inputs:** target ROM (`EV01`), PRG image (`EV07`), frame-960 CHR capture (`EV13`) with their recorded SHA-256 values, plus the documented decoder/block specification.
- **Expected result:** documented historically as 7,616 covered bytes, 576 uncovered bytes and zero mismatches; capture size 8,192 bytes; uncovered ranges listed explicitly.
- **Acceptance criteria:** input hashes verified; 8,192-byte output buffer; zero mismatches over the 7,616 covered offsets; exact uncovered range accounting; deterministic, read-only verifier.
- **Status:** `not_run`, actual result `null`, verifier identity/version `null`, produced evidence `[]`.
- **Explicit limitations:**
  - Historical claim only; migration does not reproduce it.
  - `EVIDENCE_INDEX.md` prints Room-list-4 end as `$0B8F`, while its 416-byte size and destination arithmetic give `$0C8F`.
  - Phase 5 says “14 decoded blocks”, while the table has 15 rows: 14 matching blocks plus overwritten `DE1C(6)` (0/32 match). Both accounting paths give 7,616 covered bytes.
  - Phase 5 describes the 576 uncovered bytes as stale prior-screen data; MesenCE Companion Capture 01 documents 544 clear-loop zeros plus 32 transition font bytes. v1 wording remains unchanged.
  - Emulator captures are not hardware proof, and only one frame/room is covered.

## 6. Expected deliverables and exact files

**Create:**

- `src/rom_inspector/semantic_model_v2.schema.json`
- `src/rom_inspector/semantic_model_v2.py`
- `tests/test_semantic_model_v2.py`
- `output/semantic-model-v2/phase-5/semantic_model.v2.json`
- `output/semantic-model-v2/phase-5/semantic_model.v2.schema.json`
- `output/semantic-model-v2/phase-5/evidence_mapping.json`
- `output/semantic-model-v2/phase-5/migration_report.md`
- `output/semantic-model-v2/phase-5/validation_report.json`

**Modify:**

- `pyproject.toml` — add `jsonschema>=4.18` runtime dependency and package-data entry for the schema.
- `requirements.txt` — add `jsonschema>=4.18`.

**Do not modify:** all existing v1 artifacts, Phase 4/5 docs, ROM/PRG/captures, Ghidra/FCEUX/MesenCE files, mapper/address model, existing pipeline outputs or existing source modules.

## 7. Compatibility strategy

- v1 artifacts remain unchanged and retain schema `rom-inspector-semantic-model/1`.
- v2 is opt-in output; existing pipeline outputs are not automatically upgraded.
- Domain IDs and record field names are preserved. Only `evidence_refs` values change to v2 evidence IDs, with a bidirectional mapping file and `legacy_ids`/`legacy_v1` in records.
- Migration is non-destructive and refuses unexpected source schema versions.
- Future readers identify the document via the top-level `schema`/`schema_version`.
- Phase 4 is not migrated in this task.

## 8. Validation and test strategy

- **Structural validation:** JSON Schema Draft 2020-12 via `jsonschema`; strict `additionalProperties: false`; required fields, enums, ID patterns, nullable missing fields and SHA-256 patterns.
- **Semantic validation (separate from schema):**
  - Duplicate IDs
  - Evidence/reference resolution
  - Claim, runtime and call-edge resolution
  - Unknown revision consistency
  - Address arithmetic and five-field integrity
  - Artifact hash format
  - Missing-metadata consistency
  - Evidence mapping completeness
  - Obligation status/result consistency
- **Tests (13 requested cases plus existing suite):**
  1. Valid v2 document
  2. Invalid schema version
  3. Duplicate IDs
  4. Unresolved evidence references
  5. Invalid claim relationships
  6. Invalid unknown revision history
  7. Invalid address records
  8. Deterministic migration
  9. Preservation of v1 claims and confidence
  10. Preservation of all domain object counts
  11. Preservation of original evidence references through mapping
  12. Correct representation of missing metadata
  13. Separation of confidence and obligation status
- **Key assertions:** 33 claims and confidence values preserved; all counts preserved; every v1 evidence reference recoverable through mapping; missing metadata not invented; `CL10` confidence remains `OBSERVED` while `OBL-0001` is `not_run`; deterministic byte-identical reruns; CHR accounting verified against artifacts.
- **Expected counts after migration:** domain counts unchanged; 22 evidence records; 2 evidence relationships; 12 unknowns; 1 obligation; 22 mapping entries.

## 9. Missing information and ambiguities

1. v1 contains no per-evidence confidence, structured coverage, authority, producer/tool version or operation metadata; these will be null/`not_recorded` with explicit `missing_metadata` entries rather than inferred. Authority classification will be a stated coarse migration policy from v1 `kind`.
2. v1 evidence citations are blanket and untyped; migration will not invent claim-specific support or contradiction links. Only explicit textual claim↔unknown links will be populated.
3. Proposed IDs use `EVD-0001`/`UNK-0001` with legacy `EV01`/`U01` preserved. If preferred, `EV01`/`U01` could remain the v2 IDs instead.
4. Adding `jsonschema` is the only new dependency; version 4.26.0 is already installed locally.
5. Source documentation inconsistencies listed in §5 will be recorded in the migration report and obligation limitations, not corrected in v1 or silently normalized in v2.

## 10. Approval

No implementation has been performed. Awaiting explicit approval to add the v2 schema and module, update `pyproject.toml` and `requirements.txt`, add tests, and generate the five Phase 5 deliverables under `output/semantic-model-v2/phase-5/`.
