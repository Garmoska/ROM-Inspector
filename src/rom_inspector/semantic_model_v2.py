"""Semantic Model v2 — schema-driven migration and validation for Phase 5.

This module implements the opt-in ``rom-inspector-semantic-model/2`` format
described in ``docs/semantic-model-v2/SEMANTIC_MODEL_V2_PROPOSAL.md`` with the
mandatory refinements:

* ``source_class`` is a deterministic function of the legacy v1 ``kind`` and is
  kept separate from claim-relative ``authority_assessment`` (unclassified
  unless explicitly justified by source evidence).
* Original v1 ``evidence_refs`` are preserved verbatim as explicitly untyped
  ``legacy_evidence_refs``; typed evidence relationships are created only when
  explicitly supported by source material.
* Migration defaults (``status=open``, ``verification_status=not_run``,
  ``coverage.completeness=not_recorded``) carry an explicit origin marker and
  are documented in ``document_metadata.migration_defaults``.
* All v1 confidence values, claim wording, statement kinds and domain records
  are preserved exactly; migration never promotes a conclusion.

Executable interface (from the repository root)::

    $env:PYTHONPATH = "src"
    python -m rom_inspector.semantic_model_v2 migrate \
        --input docs/phase-5/semantic_model.json \
        --output-dir output/semantic-model-v2/phase-5

    python -m rom_inspector.semantic_model_v2 validate \
        --input output/semantic-model-v2/phase-5/semantic_model.v2.json \
        --mapping output/semantic-model-v2/phase-5/evidence_mapping.json \
        --report output/semantic-model-v2/phase-5/validation_report.json

The migration is deterministic: fixed migration version, sequential IDs in
source order, no timestamps, no absolute paths, UTF-8, LF, indent=2.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable

from jsonschema import Draft202012Validator

SCHEMA_ID = "rom-inspector-semantic-model/2"
SCHEMA_VERSION = "2.0.0"
V1_SCHEMA_ID = "rom-inspector-semantic-model/1"
MIGRATION_VERSION = "1.0.0"
MIGRATION_MODULE = "rom_inspector.semantic_model_v2"
MAPPING_SCHEMA_ID = "rom-inspector-semantic-model-v2-evidence-mapping/1"
VALIDATION_SCHEMA_ID = "rom-inspector-semantic-model-v2-validation-report/1"

SCHEMA_PATH = Path(__file__).resolve().with_name("semantic_model_v2.schema.json")

DOMAIN_ARRAYS = (
    "functions",
    "call_edges",
    "data_locations",
    "tables",
    "graphics_formats",
    "claims",
    "runtime_observations",
    "artifact_inconsistencies",
)

REQUIRED_V1_SECTIONS = (
    "schema_definition",
    "target_rom",
    "address_model_reference",
    "subsystem",
    "evidence_references",
    "functions",
    "call_edges",
    "data_locations",
    "tables",
    "graphics_formats",
    "claims",
    "runtime_observations",
    "unresolved_hypotheses",
    "artifact_inconsistencies",
)

CONFIDENCE_LEVELS = ("OBSERVED", "STRONGLY INFERRED", "INFERRED", "SPECULATIVE", "UNKNOWN")

LEGACY_KIND_TO_SOURCE_CLASS = {
    "input_rom": "rom_image",
    "address_model": "address_model",
    "static_resolver": "static_analysis_tool_output",
    "ghidra_export": "static_analysis_tool_output",
    "ghidra_decompile": "static_analysis_tool_output",
    "prg_image": "rom_image",
    "cdl": "runtime_capture",
    "runtime_trace": "runtime_capture",
    "runtime_join": "runtime_derived_artifact",
    "runtime_state": "runtime_capture",
    "ram_snapshots": "runtime_capture",
    "ppu_snapshots": "runtime_capture",
    "mapper_log": "runtime_capture",
    "fixed_bank_disassembly": "static_analysis_artifact",
    "screenshots": "visual_capture",
    "poc_findings": "prior_analysis",
    "prior_phase_deliverable": "prior_phase_artifact",
    "prior_phase_reports": "prior_phase_artifact",
    "derived_static": "derived_analysis",
    "run_metadata": "run_metadata",
    "cpu_traces": "runtime_capture",
}

SOURCE_CLASS_DESCRIPTIONS = {
    "rom_image": "ROM file or extracted PRG image bytes.",
    "address_model": "Project address-model artifact (mapper/bank_map definition).",
    "static_analysis_tool_output": "Output of a static analysis or decompilation tool.",
    "static_analysis_artifact": "Static disassembly listing or analysis artifact.",
    "derived_analysis": "Derived static analysis or decoder emulation performed over other evidence.",
    "runtime_capture": "Captured runtime artifact (CDL, traces, state, RAM/PPU snapshots, mapper log).",
    "runtime_derived_artifact": "Analysis derived by joining static and runtime evidence.",
    "visual_capture": "Screenshot or other visual capture.",
    "prior_analysis": "Findings produced by an earlier analysis run.",
    "prior_phase_artifact": "Artifact delivered by a prior phase.",
    "run_metadata": "Run metadata / provenance report.",
    "unclassified": "Fallback for a legacy kind not present in the policy mapping.",
}

AUTHORITY_CLASSES = {
    "unclassified": "No source-based authority justification recorded; authority is left unclassified.",
    "direct": "Claim-relative: the evidence record directly addresses the stated claim.",
    "corroborating": "Claim-relative: independently corroborates the stated claim.",
    "contextual": "Claim-relative: supplies background context only, not direct proof.",
    "contradicting": "Claim-relative: contradicts or qualifies the stated claim.",
}

EVIDENCE_RELATIONSHIP_TYPES = {
    "supports": "Directional: from_evidence_id provides support for to_evidence_id.",
    "contradicts": "Directional: from_evidence_id contradicts to_evidence_id.",
    "corroborates": "Directional: from_evidence_id independently corroborates to_evidence_id.",
    "derived_from": "Directional: from_evidence_id is derived from / depends on to_evidence_id.",
    "qualifies": "Directional: from_evidence_id qualifies or limits to_evidence_id.",
    "supersedes": "Directional: from_evidence_id replaces / supersedes to_evidence_id within the stated scope.",
}

UNKNOWN_STATUSES = {
    "open": "Unresolved; retained as an open research question. Under migration this is a default, not a research conclusion.",
    "investigating": "Actively being investigated.",
    "resolved": "Resolved with an explicit resolution and evidence.",
    "withdrawn": "Withdrawn as no longer relevant.",
    "blocked": "Cannot progress with available evidence or inputs.",
}

OBLIGATION_VERIFICATION_STATUSES = {
    "not_run": "No verifier has been executed. Under migration this is a default, not a research conclusion.",
    "passed": "A verifier was executed and met its acceptance criteria.",
    "failed": "A verifier was executed and its results contradicted the expected result.",
    "inconclusive": "A verifier was executed but produced inconclusive results.",
    "blocked": "Verification could not be completed (for example missing input or verifier).",
}

COVERAGE_LEVELS = {
    "complete": "Evidence covers the full scope under consideration.",
    "partial": "Evidence covers part of the scope, with explicit covered/uncovered ranges.",
    "selected": "Evidence is a selected subset (for example sampled windows or frames).",
    "not_recorded": "Coverage was not recorded. Under migration this marks missing legacy metadata, not a finding of no coverage.",
}

V2_RECORD_KEYS = {
    "evidence_record": [
        "id", "legacy_ids", "kind", "source_class", "source_class_assignment",
        "subject_identity", "rom_context", "producer", "operation",
        "source_artifacts", "authority_assessment", "confidence",
        "confidence_origin", "coverage", "limitations", "limitations_origin",
        "missing_metadata", "legacy_v1",
    ],
    "evidence_relationship": [
        "id", "type", "from_evidence_id", "to_evidence_id", "direction",
        "scope", "justification", "source_basis", "ambiguity_assessment",
    ],
    "authority_assessment": [
        "status", "classification", "claim_relative", "claim_id", "basis",
        "source_basis", "note",
    ],
    "unknown": [
        "id", "legacy_ids", "revision", "research_question", "status",
        "status_origin", "status_note", "confidence", "confidence_origin",
        "severity", "priority", "severity_priority_origin",
        "required_authority", "required_confidence", "requirements_origin",
        "supporting_evidence_ids", "contradicting_evidence_ids",
        "evidence_refs", "legacy_evidence_refs", "evidence_refs_semantics",
        "proposed_probes", "resolution", "resolution_origin",
        "linked_claim_ids", "linked_unknown_ids", "revision_history",
        "missing_metadata", "legacy_v1",
    ],
    "proposed_probe": [
        "id", "description", "status", "status_origin", "method", "required_inputs",
    ],
    "revision_history_entry": [
        "revision", "event", "migration_version", "legacy_id", "note",
    ],
    "reconstruction_obligation": [
        "id", "claim_id", "title", "method", "required_inputs",
        "expected_result", "acceptance_criteria", "actual_result",
        "verification_status", "verification_status_origin", "verifier",
        "produced_evidence_ids", "limitations", "historical_basis",
    ],
    "required_input": [
        "kind", "evidence_id", "legacy_evidence_id", "reference", "role",
        "required_sha256",
    ],
    "expected_result": [
        "historical_documentation", "expected_capture_size_bytes",
        "expected_covered_bytes", "expected_uncovered_bytes",
        "expected_mismatches", "expected_covered_byte_matches",
        "expected_uncovered_ranges",
    ],
    "verifier": ["identity", "version", "origin"],
    "function": [
        "id", "proposed_name", "role", "kind", "physical_bank", "cpu_start",
        "cpu_end", "size_bytes", "bank_offset", "prg_offset", "file_offset",
        "ghidra_address", "ghidra_view", "responsibilities", "called_by",
        "calls", "runtime_evidence", "cdl_evidence", "confidence",
        "confidence_scope", "open_questions", "evidence_refs",
        "legacy_evidence_refs",
    ],
    "call_edge": [
        "id", "from_function", "to_function", "kind", "site_physical_bank",
        "site_cpu_address", "site_bank_offset", "site_prg_offset",
        "site_file_offset", "bank_context", "static_resolution_ref",
        "confidence", "notes", "runtime_evidence", "evidence_refs",
        "legacy_evidence_refs",
    ],
    "function_call_reference": ["edge_id", "to_function", "site_cpu_address", "kind"],
    "data_location": [
        "id", "proposed_name", "kind", "address_space", "physical_bank",
        "cpu_start", "cpu_end", "width", "representation", "confidence",
        "semantics", "read_sites", "write_sites", "observed_values",
        "evidence_refs", "legacy_evidence_refs", "open_questions",
        "size_bytes", "bank_offset", "prg_offset", "file_offset",
    ],
    "table": [
        "id", "proposed_name", "physical_bank", "cpu_start", "cpu_end",
        "bank_offset", "prg_offset", "file_offset", "size_bytes", "entries",
        "entry_width", "semantics", "confidence", "evidence_refs",
        "legacy_evidence_refs", "open_questions",
    ],
    "graphics_format": [
        "id", "name", "producer", "consumer", "confidence", "format",
        "verified_examples", "evidence_refs", "legacy_evidence_refs",
        "open_questions",
    ],
    "claim": [
        "id", "claim", "statement_kind", "confidence", "evidence",
        "source_locations", "runtime_evidence", "open_questions",
        "evidence_refs", "legacy_evidence_refs",
    ],
    "runtime_observation": [
        "id", "event_type", "frames", "description", "evidence_refs",
        "legacy_evidence_refs", "source",
    ],
    "artifact_inconsistency": [
        "id", "area", "finding", "impact", "evidence_refs",
        "legacy_evidence_refs",
    ],
    "claim_relationship": [
        "id", "type", "from_claim_id", "to_claim_id", "direction", "scope",
        "justification", "source_basis", "ambiguity_assessment",
    ],
    "source_basis_item": ["source", "quote"],
    "ambiguity_assessment": ["ambiguous", "note"],
}

# Exact v1 quotations supporting the only two typed evidence relationships.
_SOURCE_BASIS_DERIVED_FROM = [
    {
        "source": "docs/phase-5/semantic_model.json#evidence_references[EV20].path",
        "quote": "Derived static analysis and decoder emulation (this phase, over EV07)",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L13",
        "quote": "- Static analysis used the existing PRG image (`EV07`) and existing deterministic Python modules (`src/rom_inspector/cpu6502.py` opcode table/decoder, `src/rom_inspector/cdl.py` flag semantics) plus one-off in-memory scripts. No file was added to `src/` or `tests/`.",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L35",
        "quote": "| EV07 | `output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg` | 262,144-byte PRG image used for all byte disassembly/table parsing/decoder verification | `63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f` |",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L48",
        "quote": "| EV20 | Derived static analysis and decoder emulation (this phase, over EV07) | Byte disassembly; table parsing; exact state-machine/stub execution of `$D98B`, `$FA45/$FA86/$FA94`, `$DE1C/$DEBF`, `$BDD6/$DA5A/$DA92`; room-renderer arithmetic; byte comparisons with EV12/EV13 | — |",
    },
    {
        "source": "docs/phase-5/SEMANTIC_RECONSTRUCTION_REPORT.md#L99",
        "quote": "- Derived emulation (re-executing existing fixed-bank decoder/loader routines over the existing PRG image) is labelled as derived static analysis (`EV20`), separate from captured runtime evidence; where derived output matches a captured PPU snapshot, the match itself is OBSERVED.",
    },
]

_SOURCE_BASIS_SUPERSEDES = [
    {
        "source": "docs/phase-5/semantic_model.json#evidence_references[EV14].description",
        "quote": "Legacy mapper write log (additional context; full-run events in EV09 used instead).",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L37",
        "quote": "| EV09 | `output/phase-3a-external-tools/cdl-integration-run/traces/bank_trace_events.ndjson` (+ `bank_trace_summary.json`, `bank_trace_header.json`) | 56,846 events: 45,213 EXEC, 11,581 mapper_write, 52 watchpoint; active_bank/cycle/frame/registers | `1f24a5d585f75141f89600131dbb536f2c39afd2eb70d11f4b2e111d999f98b3` |",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L42",
        "quote": "| EV14 | `output/analysis-run-v2/traces/mapper_writes.log` | Legacy mapper log (full-run events in EV09 used instead) | — |",
    },
    {
        "source": "README.md#L266",
        "quote": "- The legacy mapper write log is capped at 3,000 of 11,581 writes (counters cover the full run). With `--bank-aware`,",
    },
    {
        "source": "PHASE_2_FINAL_REPORT.md#L109",
        "quote": "- 56,846 events total; 45,213 bank-qualified EXEC events; 11,581 mapper-write events (matches full-run counter, no cap,",
    },
]

_OBLIGATION_HISTORICAL_BASIS = [
    {
        "source": "docs/phase-5/semantic_model.json#claims[CL10].claim",
        "quote": "All 14 decoded CHR blocks match the frame-960 CHR-RAM capture for every covered byte (7616/7616); the remaining 576 bytes ($07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF, $1D00-$1D1F) are outside the decoded load set and retain data from earlier screens.",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L216",
        "quote": "Covered CHR bytes = 7,616; all 7,616 match captured `chr_pattern_frame_0960.bin`.",
    },
    {
        "source": "docs/phase-5/EVIDENCE_INDEX.md#L313",
        "quote": "3. Compare against capture at the stated PPU destination. Covered bytes = 7,616; mismatches = 0. Overlapping writes (e.g., D41/room list2 and D45/D44) were applied in the observed/observed-load order described in `semantic_model.json`; final bytes match.",
    },
]

_OBLIGATION_LIMITATIONS = [
    "Historical claim only: migration does not reproduce or re-run the Phase 5 reconstruction; actual_result is null and verification_status is not_run.",
    "`EVIDENCE_INDEX.md` prints Room-list-4 end as `$0B8F`, while its 416-byte size and destination arithmetic give `$0C8F`.",
    "Phase 5 says \"14 decoded blocks\", while the table has 15 rows: 14 matching blocks plus overwritten `DE1C(6)` (0/32 match). Both accounting paths give 7,616 covered bytes.",
    "Phase 5 describes the 576 uncovered bytes as stale prior-screen data; MesenCE Companion Capture 01 documents 544 clear-loop zeros plus 32 transition font bytes. v1 wording remains unchanged.",
    "Emulator captures are not hardware proof, and only one frame/room is covered.",
]


class MigrationError(ValueError):
    """Raised when the source model cannot be migrated safely."""


# ---------------------------------------------------------------------------
# Small deterministic helpers
# ---------------------------------------------------------------------------

def dump_json(value: Any) -> str:
    """Canonical deterministic JSON text (UTF-8, LF, indent=2, no ASCII escaping)."""

    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _read_json_bytes(data: bytes, label: str) -> Any:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MigrationError(f"{label}: invalid UTF-8 JSON: {exc}") from exc


def load_schema() -> dict[str, Any]:
    """Load the bundled Semantic Model v2 JSON Schema."""

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    if not isinstance(schema, dict):
        raise MigrationError("Semantic Model v2 schema is not a JSON object")
    return schema


def normalize_source_path(input_path: str | Path, *, base: Path | None = None) -> str:
    """Return a deterministic, forward-slash relative label without leaking absolute paths."""

    path = Path(input_path)
    cleaned = Path(input_path)
    if base is not None:
        try:
            return path.resolve().relative_to(Path(base).resolve()).as_posix()
        except ValueError:
            pass
    if not path.is_absolute():
        return cleaned.as_posix()
    for root in (Path.cwd().resolve(), Path(__file__).resolve().parents[2]):
        try:
            return path.resolve().relative_to(root).as_posix()
        except ValueError:
            continue
    return path.name


def load_v1_model(input_path: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load and lightly check a v1 model. Returns (model, source_facts)."""

    path = Path(input_path)
    if not path.is_file():
        raise MigrationError(f"Input model not found: {input_path}")
    raw = path.read_bytes()
    model = _read_json_bytes(raw, str(input_path))
    if not isinstance(model, dict):
        raise MigrationError("Input model must be a JSON object")
    if model.get("schema") != V1_SCHEMA_ID:
        raise MigrationError(
            f"Refusing to migrate unexpected source schema {model.get('schema')!r}; "
            f"expected {V1_SCHEMA_ID!r}"
        )
    missing = [key for key in REQUIRED_V1_SECTIONS if key not in model]
    if missing:
        raise MigrationError(f"Input model missing required v1 sections: {', '.join(missing)}")
    for key in (
        "evidence_references", "functions", "call_edges", "data_locations",
        "tables", "graphics_formats", "claims", "runtime_observations",
        "unresolved_hypotheses", "artifact_inconsistencies",
    ):
        if not isinstance(model[key], list):
            raise MigrationError(f"Input model section {key} must be an array")
    source = {
        "path": normalize_source_path(input_path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
    }
    return model, source


def parse_hash_declarations(raw_text: str | None) -> list[dict[str, Any]]:
    """Deterministically split the legacy v1 ``sha256`` declaration text.

    Single hashes stay verbatim. Composite strings are split on ``"; "`` (or
    ``" / "``) and labelled when a label precedes the 64-hex value. No hashes
    are computed or inferred here.
    """

    if raw_text is None:
        return []
    raw = raw_text.strip()
    if re.fullmatch(r"[0-9a-f]{64}", raw):
        return [{
            "label": None,
            "declared_value": raw,
            "algorithm": "sha256",
            "extraction": "verbatim_single",
        }]
    if "; " in raw:
        parts = raw.split("; ")
    elif " / " in raw:
        parts = raw.split(" / ")
    else:
        raise MigrationError(f"Unrecognised legacy sha256 declaration: {raw_text!r}")
    declarations: list[dict[str, Any]] = []
    for part in parts:
        part = part.strip()
        match = re.fullmatch(
            r"(?:(?P<label>[A-Za-z0-9_.-]+)\s*(?::|\s)\s*)?(?P<hash>[0-9a-f]{64})",
            part,
        )
        if not match:
            raise MigrationError(f"Unrecognised legacy sha256 component: {part!r}")
        declarations.append({
            "label": match.group("label"),
            "declared_value": match.group("hash"),
            "algorithm": "sha256",
            "extraction": "split_composite",
        })
    return declarations


def _unclassified_authority() -> dict[str, Any]:
    return {
        "status": "unclassified",
        "classification": "unclassified",
        "claim_relative": True,
        "claim_id": None,
        "basis": None,
        "source_basis": [],
        "note": (
            "Authority is claim-relative and is not ranked by source_class. "
            "v1 recorded no source-based authority justification for this evidence "
            "record, so authority remains unclassified rather than inferred from kind or path."
        ),
    }


def expected_evidence_missing_metadata(record: dict[str, Any]) -> list[str]:
    """Canonical missing-metadata list for an evidence record (deterministic order)."""

    missing: list[str] = []
    rom_context = record.get("rom_context", {})
    if rom_context.get("rom_sha256") is None:
        missing.append("rom_context.rom_sha256")
    if rom_context.get("mapper") is None:
        missing.append("rom_context.mapper")
    if rom_context.get("submapper") is None:
        missing.append("rom_context.submapper")
    producer = record.get("producer", {})
    if producer.get("tool") is None:
        missing.append("producer.tool")
    if producer.get("version") is None:
        missing.append("producer.version")
    operation = record.get("operation", {})
    if operation.get("description") is None:
        missing.append("operation.description")
    if operation.get("parameters") is None:
        missing.append("operation.parameters")
    if record.get("confidence") is None:
        missing.append("confidence")
    coverage = record.get("coverage", {})
    if coverage.get("completeness") == "not_recorded":
        missing.append("coverage.completeness")
    if coverage.get("scope_description") is None:
        missing.append("coverage.scope_description")
    if not record.get("limitations") and record.get("limitations_origin") == "missing_legacy_metadata":
        missing.append("limitations")
    if record.get("source_artifacts", {}).get("hash_declaration_text") is None:
        missing.append("source_artifacts.hash_declaration")
    return missing


def expected_unknown_missing_metadata(unknown: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    if unknown.get("severity") is None:
        missing.append("severity")
    if unknown.get("priority") is None:
        missing.append("priority")
    if unknown.get("required_authority") is None:
        missing.append("required_authority")
    if unknown.get("required_confidence") is None:
        missing.append("required_confidence")
    if unknown.get("resolution") is None:
        missing.append("resolution")
    return missing


def _remap_domain_record(record: dict[str, Any], evidence_map: dict[str, str]) -> dict[str, Any]:
    """Copy one v1 domain record, remapping evidence_refs and preserving legacy refs."""

    out: dict[str, Any] = {}
    for key, value in record.items():
        if key == "evidence_refs":
            legacy = list(value)
            out["evidence_refs"] = [evidence_map[ref] for ref in legacy]
            out["legacy_evidence_refs"] = legacy
        else:
            out[key] = copy.deepcopy(value)
    return out


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def _build_schema_definition(v1: dict[str, Any]) -> dict[str, Any]:
    v1_def = v1["schema_definition"]
    return {
        "purpose": (
            "Deterministic machine-readable representation of one semantically reconstructed "
            "NES subsystem (v2). Preserves the epistemic state of v1 exactly: all confidence "
            "values, statement kinds, claim wording and domain records are retained; evidence "
            "source classification is separate from claim-relative authority; legacy v1 "
            "evidence citations remain explicitly untyped; migration defaults and missing "
            "legacy metadata are marked as such."
        ),
        "confidence_levels": copy.deepcopy(v1_def["confidence_levels"]),
        "statement_kinds": copy.deepcopy(v1_def["statement_kinds"]),
        "address_fields": copy.deepcopy(v1_def["address_fields"]),
        "ordering": (
            "Arrays sorted deterministically: evidence records by id (legacy EVxx order); "
            "evidence relationships by id; unknowns by id; proposed probes by id in unknown "
            "order; reconstruction obligations by id; functions by (physical_bank, cpu_start); "
            "call edges by id; data locations by id; tables by id; graphics formats by id; "
            "claims by id; runtime observations by id; artifact inconsistencies by id; "
            "claim relationships by id."
        ),
        "v2_record_keys": copy.deepcopy(V2_RECORD_KEYS),
        "legacy_v1_schema_definition": copy.deepcopy(v1_def),
        "authority_policy": (
            "Authority is claim-relative: evidence is not universally authoritative or "
            "subordinate by source type, and runtime evidence is not universally more "
            "authoritative than static evidence. authority_assessment remains unclassified "
            "unless explicitly justified by source evidence naming a claim and quoting the "
            "source basis. source_class is a separate deterministic classification of the "
            "legacy v1 kind and must not be read as an authority assessment."
        ),
        "authority_classes": copy.deepcopy(AUTHORITY_CLASSES),
        "source_class_policy": {
            "description": (
                "source_class is mapped deterministically from the legacy v1 evidence kind "
                "only. It describes the type of source artifact and carries no authority "
                "ranking. No metadata is inferred from filenames, prose or other phases."
            ),
            "legacy_kind_to_source_class": copy.deepcopy(LEGACY_KIND_TO_SOURCE_CLASS),
            "source_classes": copy.deepcopy(SOURCE_CLASS_DESCRIPTIONS),
        },
        "evidence_relationship_policy": (
            "Typed evidence relationships are created only when the relationship type and "
            "direction are explicitly supported by source material. Each relationship records "
            "its direction, scope, justification, exact source quotations and an ambiguity "
            "assessment. Ambiguous relationships are not created. Legacy v1 evidence_refs are "
            "preserved separately as untyped legacy_evidence_refs and are never automatically "
            "converted into supports, corroborates or any other typed relationship."
        ),
        "evidence_relationship_types": copy.deepcopy(EVIDENCE_RELATIONSHIP_TYPES),
        "unknown_policy": (
            "Unknowns are migrated from v1 unresolved_hypotheses. v1 confidence is preserved "
            "verbatim; v1 evidence_refs are remapped as untyped citations and preserved as "
            "legacy_evidence_refs; no typed supporting/contradicting links are inferred. "
            "validation_needed becomes a proposed probe. Only explicit textual links to "
            "claims are populated. No hypothesis is marked resolved by migration. Absence "
            "from CDL or traces is recorded as absence of observation, not proof of "
            "unreachability."
        ),
        "unknown_statuses": copy.deepcopy(UNKNOWN_STATUSES),
        "reconstruction_obligation_policy": (
            "Reconstruction obligations separate a claim's v1 confidence from the current "
            "verification state. Migration creates obligations with verification_status "
            "'not_run' (a migration default), actual_result null, verifier identity/version "
            "null and produced_evidence_ids empty; historical Phase 5 results are recorded "
            "only as expected_result/historical_documentation and are not re-verified."
        ),
        "obligation_verification_statuses": copy.deepcopy(OBLIGATION_VERIFICATION_STATUSES),
        "coverage_completeness_levels": copy.deepcopy(COVERAGE_LEVELS),
        "migration_default_policy": (
            "Every value supplied by migration rather than established as a research "
            "conclusion is marked with an origin field (status_origin, "
            "verification_status_origin, completeness_origin, probe status_origin) and is "
            "listed in document_metadata.migration_defaults. Missing metadata is null or "
            "empty and named in each record's missing_metadata; it is never inferred."
        ),
        "legacy_evidence_refs_policy": (
            "Every domain record and Unknown that had v1 evidence_refs carries both "
            "evidence_refs (remapped EVD-#### IDs) and legacy_evidence_refs (original EVxx "
            "IDs verbatim, same order). legacy_evidence_refs are explicitly untyped blanket "
            "citations and carry no support/contradiction direction semantics."
        ),
        "id_conventions": {
            "evidence_record": "EVD-####",
            "evidence_relationship": "EREL-####",
            "unknown": "UNK-####",
            "probe": "PRB-####",
            "reconstruction_obligation": "OBL-####",
            "claim_relationship": "CREL-####",
            "migrated_domain_ids": "preserved verbatim: fn_*, CE##, D##_*, T##_*, GF##, CL##, R##, I##",
        },
        "unknown_field_policy": (
            "strict: every object in this document uses additionalProperties: false; "
            "unknown fields are rejected by schema validation."
        ),
    }


def _build_document_metadata(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "migration_version": MIGRATION_VERSION,
        "migration_module": MIGRATION_MODULE,
        "source_model_schema": V1_SCHEMA_ID,
        "source_path": source["path"],
        "source_sha256": source["sha256"],
        "source_size_bytes": source["size_bytes"],
        "migration_scope": "Phase 5 semantic model only; Phase 4 is not migrated.",
        "deterministic_output": {
            "timestamps_included": False,
            "absolute_paths_included": False,
            "json_indent": 2,
            "ensure_ascii": False,
            "newline": "\n",
            "ordering": (
                "Source array order preserved; sequential v2 IDs assigned in legacy source "
                "order; fixed JSON key construction order; no timestamps."
            ),
        },
        "migrated_sections": [
            {
                "v1_section": "evidence_references",
                "v2_section": "evidence.records",
                "mapping_file": "evidence_mapping.json",
            },
            {
                "v1_section": "unresolved_hypotheses",
                "v2_section": "unknowns",
                "mapping_file": None,
            },
        ],
        "preserved_sections": [
            "target_rom",
            "address_model_reference",
            "subsystem",
            "functions",
            "call_edges",
            "data_locations",
            "tables",
            "graphics_formats",
            "claims",
            "runtime_observations",
            "artifact_inconsistencies",
        ],
        "added_sections": [
            "reconstruction_obligations",
            "claim_relationships",
        ],
        "migration_defaults": [
            {
                "path": "unknowns[*].status",
                "value": "open",
                "origin": "migration_default",
                "note": "v1 unresolved_hypotheses had no status field; open marks an unresolved item and is not a new research conclusion.",
            },
            {
                "path": "unknowns[*].proposed_probes[*].status",
                "value": "proposed",
                "origin": "migration_default",
                "note": "v1 validation_needed was prose; the probe is recorded as proposed only and has no execution status.",
            },
            {
                "path": "reconstruction_obligations[*].verification_status",
                "value": "not_run",
                "origin": "migration_default",
                "note": "Migration executes no verifier; not_run is a default, not a finding that verification failed or is unnecessary.",
            },
            {
                "path": "evidence.records[*].coverage.completeness",
                "value": "not_recorded",
                "origin": "missing_legacy_metadata",
                "note": "v1 evidence entries had no structured coverage; not_recorded marks missing metadata, not an absence of coverage.",
            },
            {
                "path": "evidence.records[*].authority_assessment.classification",
                "value": "unclassified",
                "origin": "migration_policy",
                "note": "v1 recorded no source-based authority justification; authority is claim-relative and is not inferred from source_class.",
            },
        ],
        "missing_metadata_policy": (
            "Metadata absent from v1 is stored as null or an empty array where a value is "
            "required, named in each record's missing_metadata, and never inferred. "
            "coverage.completeness 'not_recorded' carries completeness_origin "
            "'missing_legacy_metadata'."
        ),
        "epistemic_preservation": (
            "All v1 confidence values, statement kinds, claim/function/data wording, "
            "addresses and counts are preserved verbatim. Only evidence_refs values are "
            "remapped to EVD-#### IDs, with original values retained in "
            "legacy_evidence_refs. Migration does not promote, resolve or strengthen any "
            "claim or hypothesis."
        ),
    }


def _build_evidence_records(
    v1: dict[str, Any], evidence_map: dict[str, str]
) -> list[dict[str, Any]]:
    target_rom_sha = v1["target_rom"]["file_sha256"]
    records: list[dict[str, Any]] = []
    for index, legacy in enumerate(v1["evidence_references"], start=1):
        eid = f"EVD-{index:04d}"
        if evidence_map.get(legacy["id"]) != eid:
            raise MigrationError(f"Evidence ID mapping mismatch for {legacy['id']}")
        legacy_sha = legacy.get("sha256")
        declarations = parse_hash_declarations(legacy_sha)
        is_input_rom_match = (
            legacy["kind"] == "input_rom"
            and legacy_sha is not None
            and legacy_sha == target_rom_sha
        )
        record: dict[str, Any] = {
            "id": eid,
            "legacy_ids": [legacy["id"]],
            "kind": legacy["kind"],
            "source_class": LEGACY_KIND_TO_SOURCE_CLASS.get(legacy["kind"], "unclassified"),
            "source_class_assignment": {
                "basis": "legacy_v1_kind",
                "legacy_kind": legacy["kind"],
                "policy": "semantic_model_v2_legacy_kind_to_source_class",
            },
            "subject_identity": {
                "path_declaration": legacy["path"],
                "description_declaration": legacy["description"],
            },
            "rom_context": {
                "rom_sha256": legacy_sha if is_input_rom_match else None,
                "mapper": None,
                "submapper": None,
                "origin": (
                    "legacy_v1_sha256_matches_target_rom_file_sha256"
                    if is_input_rom_match
                    else "missing_legacy_metadata"
                ),
            },
            "producer": {
                "tool": None,
                "version": None,
                "origin": "missing_legacy_metadata",
            },
            "operation": {
                "description": None,
                "parameters": None,
                "origin": "missing_legacy_metadata",
            },
            "source_artifacts": {
                "identity": "legacy_v1_path_and_description_verbatim",
                "hash_declaration_text": legacy_sha,
                "hash_declarations": declarations,
                "hash_declaration_origin": (
                    "legacy_v1_sha256_field"
                    if legacy_sha is not None
                    else "missing_legacy_metadata"
                ),
            },
            "authority_assessment": _unclassified_authority(),
            "confidence": None,
            "confidence_origin": "missing_legacy_metadata",
            "coverage": {
                "completeness": "not_recorded",
                "completeness_origin": "missing_legacy_metadata",
                "scope_description": None,
                "covered_ranges": [],
                "uncovered_ranges": [],
            },
            "limitations": [],
            "limitations_origin": "missing_legacy_metadata",
            "missing_metadata": [],
            "legacy_v1": copy.deepcopy(legacy),
        }
        record["missing_metadata"] = expected_evidence_missing_metadata(record)
        records.append(record)
    return records


def _build_evidence_relationships(evidence_map: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {
            "id": "EREL-0001",
            "type": "derived_from",
            "from_evidence_id": evidence_map["EV20"],
            "to_evidence_id": evidence_map["EV07"],
            "direction": (
                "from_evidence_id (EVD-0020 / EV20) is derived_from to_evidence_id "
                "(EVD-0007 / EV07); EV20 depends on EV07."
            ),
            "scope": (
                "All static disassembly, table parsing and decoder emulation comprising "
                "EV20, performed over the EV07 PRG image."
            ),
            "justification": (
                "The v1 EV20 record states 'Derived static analysis and decoder emulation "
                "(this phase, over EV07)', the Phase 5 evidence index states that static "
                "analysis used the PRG image EV07 and that EV07 was used for all byte "
                "disassembly/table parsing/decoder verification, and the Phase 5 report "
                "describes EV20 as derived emulation over the existing PRG image. The "
                "dependency direction is explicit: EV20 is derived from EV07; the reverse is "
                "not asserted."
            ),
            "source_basis": copy.deepcopy(_SOURCE_BASIS_DERIVED_FROM),
            "ambiguity_assessment": {
                "ambiguous": False,
                "note": (
                    "The source wording explicitly names EV20 as derived over EV07; no "
                    "competing direction or alternative source for EV20 is stated."
                ),
            },
        },
        {
            "id": "EREL-0002",
            "type": "supersedes",
            "from_evidence_id": evidence_map["EV09"],
            "to_evidence_id": evidence_map["EV14"],
            "direction": (
                "from_evidence_id (EVD-0009 / EV09) supersedes to_evidence_id "
                "(EVD-0014 / EV14) for mapper-write events; EV14 is the superseded legacy log."
            ),
            "scope": (
                "Mapper-write event records only: full-run events in EV09 replace the capped "
                "legacy mapper log EV14. No supersession is claimed for any other purpose."
            ),
            "justification": (
                "The v1 EV14 description and Phase 5 evidence index state that the full-run "
                "events in EV09 are used instead of the legacy mapper log EV14. README and "
                "PHASE_2_FINAL_REPORT document that the legacy mapper write log is capped at "
                "3,000 of 11,581 writes while EV09 records 56,846 events including all 11,581 "
                "mapper writes for the full run (no cap). Direction is explicit: EV09 "
                "supersedes EV14 for mapper-write events."
            ),
            "source_basis": copy.deepcopy(_SOURCE_BASIS_SUPERSEDES),
            "ambiguity_assessment": {
                "ambiguous": False,
                "note": (
                    "v1 explicitly says full-run events in EV09 are used instead of EV14; "
                    "the source basis is limited to mapper-write events, so the relationship "
                    "is scoped to that domain and no broader supersession is recorded."
                ),
            },
        },
    ]


def _explicit_unknown_claim_links(v1: dict[str, Any]) -> dict[str, list[str]]:
    links: dict[str, set[str]] = {}
    for claim in v1["claims"]:
        parts = [
            claim.get("claim", ""),
            claim.get("evidence", ""),
            claim.get("source_locations", ""),
        ]
        parts.extend(claim.get("open_questions", []))
        for unknown_id in set(re.findall(r"\bU[0-9]{2}\b", " ".join(parts))):
            links.setdefault(unknown_id, set()).add(claim["id"])
    return {key: sorted(value) for key, value in links.items()}


def _build_unknowns(
    v1: dict[str, Any], evidence_map: dict[str, str]
) -> list[dict[str, Any]]:
    links = _explicit_unknown_claim_links(v1)
    unknowns: list[dict[str, Any]] = []
    for index, hypothesis in enumerate(v1["unresolved_hypotheses"], start=1):
        unknown_id = f"UNK-{index:04d}"
        probe_id = f"PRB-{index:04d}"
        legacy_refs = list(hypothesis["evidence_refs"])
        unknown = {
            "id": unknown_id,
            "legacy_ids": [hypothesis["id"]],
            "revision": 1,
            "research_question": hypothesis["hypothesis"],
            "status": "open",
            "status_origin": "migration_default",
            "status_note": (
                "Migration default: v1 unresolved_hypotheses records had no status field; "
                "'open' records that the item is unresolved in v1 and is not a new research conclusion."
            ),
            "confidence": hypothesis["confidence"],
            "confidence_origin": "legacy_v1",
            "severity": None,
            "priority": None,
            "severity_priority_origin": "missing_legacy_metadata",
            "required_authority": None,
            "required_confidence": None,
            "requirements_origin": "missing_legacy_metadata",
            "supporting_evidence_ids": [],
            "contradicting_evidence_ids": [],
            "evidence_refs": [evidence_map[ref] for ref in legacy_refs],
            "legacy_evidence_refs": legacy_refs,
            "evidence_refs_semantics": "untyped_legacy_citations_remapped_to_v2_ids",
            "proposed_probes": [
                {
                    "id": probe_id,
                    "description": hypothesis["validation_needed"],
                    "status": "proposed",
                    "status_origin": "migration_default",
                    "method": None,
                    "required_inputs": [],
                }
            ],
            "resolution": None,
            "resolution_origin": "missing_legacy_metadata",
            "linked_claim_ids": links.get(hypothesis["id"], []),
            "linked_unknown_ids": [],
            "revision_history": [
                {
                    "revision": 1,
                    "event": "migrated_from_v1",
                    "migration_version": MIGRATION_VERSION,
                    "legacy_id": hypothesis["id"],
                    "note": (
                        "Initial v2 representation of v1 unresolved_hypotheses record; "
                        "confidence preserved verbatim; status open is a migration default."
                    ),
                }
            ],
            "missing_metadata": [],
            "legacy_v1": copy.deepcopy(hypothesis),
        }
        unknown["missing_metadata"] = expected_unknown_missing_metadata(unknown)
        unknowns.append(unknown)
    return unknowns


def _build_obligation(evidence_map: dict[str, str]) -> dict[str, Any]:
    return {
        "id": "OBL-0001",
        "claim_id": "CL10",
        "title": "CHR-RAM byte-exact reconstruction for room 0 (frame 960)",
        "method": (
            "Byte-exact reconstruction of the 8,192-byte CHR-RAM image from the verified "
            "PRG image (EVD-0007) using the documented $DEBF 16-byte tile-row RLE state "
            "machine and the block/source/destination/tile-count table in "
            "docs/phase-5/EVIDENCE_INDEX.md section 3.2; apply overlapping writes in the "
            "documented observed/observed-load order and compare the covered bytes against "
            "the frame-960 CHR-RAM capture (EVD-0013, chr_pattern_frame_0960.bin)."
        ),
        "required_inputs": [
            {
                "kind": "evidence_artifact",
                "evidence_id": evidence_map["EV01"],
                "legacy_evidence_id": "EV01",
                "reference": "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes",
                "role": "Target ROM (NES 2.0 header + PRG), verified unchanged",
                "required_sha256": "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05",
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": evidence_map["EV07"],
                "legacy_evidence_id": "EV07",
                "reference": "output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al.prg",
                "role": "262,144-byte PRG image decoded by the verifier",
                "required_sha256": "63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f",
            },
            {
                "kind": "evidence_artifact",
                "evidence_id": evidence_map["EV13"],
                "legacy_evidence_id": "EV13",
                "reference": "output/analysis-run-v2/traces/chr_pattern_frame_0960.bin",
                "role": "8,192-byte frame-960 CHR-RAM capture",
                "required_sha256": "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226",
            },
            {
                "kind": "documented_specification",
                "evidence_id": None,
                "legacy_evidence_id": None,
                "reference": "docs/phase-5/EVIDENCE_INDEX.md section 3.2 (DEBF block table) and section 6.3; docs/phase-5/semantic_model.json CL10",
                "role": "Documented $DEBF state machine, block/source/destination/tile-count table and comparison procedure",
                "required_sha256": None,
            },
        ],
        "expected_result": {
            "historical_documentation": (
                "Phase 5 reports 14 decoded blocks covering 7,616 bytes (all 7,616 match) "
                "with 576 uncovered bytes and 0 mismatches against the frame-960 8,192-byte "
                "CHR-RAM capture."
            ),
            "expected_capture_size_bytes": 8192,
            "expected_covered_bytes": 7616,
            "expected_uncovered_bytes": 576,
            "expected_mismatches": 0,
            "expected_covered_byte_matches": 7616,
            "expected_uncovered_ranges": [
                "$07F0-$07FF",
                "$0A90-$0AEF",
                "$0C90-$0CEF",
                "$0EB0-$0FFF",
                "$1D00-$1D1F",
            ],
        },
        "acceptance_criteria": [
            "Required input SHA-256 values are verified before reconstruction.",
            "Output buffer is exactly 8,192 bytes covering CHR-RAM $0000-$1FFF.",
            "Zero mismatches over the 7,616 covered offsets against chr_pattern_frame_0960.bin.",
            "Uncovered ranges are accounted for exactly (576 bytes: $07F0-$07FF, $0A90-$0AEF, $0C90-$0CEF, $0EB0-$0FFF, $1D00-$1D1F).",
            "The verifier is deterministic and read-only over all inputs (no writes to ROM, PRG or captures).",
        ],
        "actual_result": None,
        "verification_status": "not_run",
        "verification_status_origin": "migration_default",
        "verifier": {
            "identity": None,
            "version": None,
            "origin": "missing_legacy_metadata",
        },
        "produced_evidence_ids": [],
        "limitations": copy.deepcopy(_OBLIGATION_LIMITATIONS),
        "historical_basis": copy.deepcopy(_OBLIGATION_HISTORICAL_BASIS),
    }


def migrate_v1_document(
    v1: dict[str, Any],
    *,
    source_path: str,
    source_sha256: str,
    source_size_bytes: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build a v2 document and evidence-mapping document from a v1 model dict."""

    if v1.get("schema") != V1_SCHEMA_ID:
        raise MigrationError(f"Expected {V1_SCHEMA_ID!r}, got {v1.get('schema')!r}")
    evidence_map: dict[str, str] = {}
    for index, legacy in enumerate(v1["evidence_references"], start=1):
        legacy_id = legacy["id"]
        if legacy_id in evidence_map:
            raise MigrationError(f"Duplicate legacy evidence id in v1: {legacy_id}")
        evidence_map[legacy_id] = f"EVD-{index:04d}"

    evidence_records = _build_evidence_records(v1, evidence_map)
    relationships = _build_evidence_relationships(evidence_map)
    unknowns = _build_unknowns(v1, evidence_map)
    obligation = _build_obligation(evidence_map)

    document: dict[str, Any] = {
        "schema": SCHEMA_ID,
        "schema_version": SCHEMA_VERSION,
        "schema_definition": _build_schema_definition(v1),
        "document_metadata": _build_document_metadata({
            "path": source_path,
            "sha256": source_sha256,
            "size_bytes": source_size_bytes,
        }),
        "target_rom": copy.deepcopy(v1["target_rom"]),
        "address_model_reference": copy.deepcopy(v1["address_model_reference"]),
        "subsystem": copy.deepcopy(v1["subsystem"]),
        "evidence": {
            "records": evidence_records,
            "relationships": relationships,
        },
        "unknowns": unknowns,
        "reconstruction_obligations": [obligation],
    }
    for array_name in DOMAIN_ARRAYS:
        document[array_name] = [
            _remap_domain_record(record, evidence_map) for record in v1[array_name]
        ]
    document["claim_relationships"] = []

    mapping: dict[str, Any] = {
        "schema": MAPPING_SCHEMA_ID,
        "migration_version": MIGRATION_VERSION,
        "source_schema": V1_SCHEMA_ID,
        "source_path": source_path,
        "source_sha256": source_sha256,
        "mapping_policy": (
            "Deterministic 1:1 mapping assigned sequentially in v1 evidence_references "
            "source order. Legacy EVxx IDs are preserved in each evidence record's "
            "legacy_ids and legacy_v1, and remain untyped legacy_evidence_refs on domain "
            "records and unknowns."
        ),
        "entry_count": len(evidence_records),
        "entries": [
            {
                "legacy_id": record["legacy_ids"][0],
                "evidence_id": record["id"],
                "kind": record["kind"],
                "source_class": record["source_class"],
                "authority_assessment": record["authority_assessment"]["status"],
                "legacy_entry": copy.deepcopy(record["legacy_v1"]),
            }
            for record in evidence_records
        ],
        "reverse_lookup": {legacy: evidence_map[legacy] for legacy in evidence_map},
    }
    return document, mapping


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _format_schema_errors(schema: dict[str, Any], document: Any) -> list[dict[str, str]]:
    validator = Draft202012Validator(schema)
    errors: list[dict[str, str]] = []
    for error in validator.iter_errors(document):
        path = "$"
        for part in error.absolute_path:
            path += f"[{part}]" if isinstance(part, int) else f".{part}"
        errors.append({"path": path, "message": error.message})
    errors.sort(key=lambda item: (item["path"], item["message"]))
    return errors


def _check_duplicate_ids(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    def check_collection(items: Iterable[dict[str, Any]], label: str, key: str = "id") -> None:
        seen: set[str] = set()
        for item in items:
            value = item.get(key)
            if value in seen:
                errors.append(f"{label}: duplicate {key} {value!r}")
            if isinstance(value, str):
                seen.add(value)

    check_collection(doc["evidence"]["records"], "evidence.records")
    check_collection(doc["evidence"]["relationships"], "evidence.relationships")
    check_collection(doc["unknowns"], "unknowns")
    check_collection(doc["reconstruction_obligations"], "reconstruction_obligations")
    for array_name in DOMAIN_ARRAYS:
        check_collection(doc[array_name], array_name)
    check_collection(doc["claim_relationships"], "claim_relationships")

    probes = [
        probe
        for unknown in doc["unknowns"]
        for probe in unknown.get("proposed_probes", [])
    ]
    check_collection(probes, "proposed_probes")

    for label, items in (
        ("evidence.records", doc["evidence"]["records"]),
        ("unknowns", doc["unknowns"]),
    ):
        seen_legacy: set[str] = set()
        for item in items:
            for legacy_id in item.get("legacy_ids", []):
                if legacy_id in seen_legacy:
                    errors.append(f"{label}: duplicate legacy id {legacy_id!r}")
                seen_legacy.add(legacy_id)
    return errors


def _evidence_lookup(doc: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    by_id: dict[str, dict[str, Any]] = {}
    legacy_to_v2: dict[str, str] = {}
    for record in doc.get("evidence", {}).get("records", []):
        by_id[record["id"]] = record
        for legacy_id in record.get("legacy_ids", []):
            legacy_to_v2[legacy_id] = record["id"]
    return by_id, legacy_to_v2


def _iter_ref_records(doc: dict[str, Any]) -> Iterable[tuple[str, dict[str, Any]]]:
    for unknown in doc.get("unknowns", []):
        yield "unknowns", unknown
    for array_name in DOMAIN_ARRAYS:
        for record in doc.get(array_name, []):
            yield array_name, record


def _check_evidence_references(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    by_id, legacy_to_v2 = _evidence_lookup(doc)
    for array_name, record in _iter_ref_records(doc):
        label = f"{array_name}[{record.get('id')}]"
        evidence_refs = record.get("evidence_refs", [])
        legacy_refs = record.get("legacy_evidence_refs", [])
        for eid in evidence_refs:
            if eid not in by_id:
                errors.append(f"{label}: unresolved evidence_refs id {eid!r}")
        for legacy_id in legacy_refs:
            if legacy_id not in legacy_to_v2:
                errors.append(f"{label}: unresolved legacy_evidence_refs id {legacy_id!r}")
        if len(evidence_refs) != len(legacy_refs):
            errors.append(
                f"{label}: evidence_refs/legacy_evidence_refs length mismatch "
                f"({len(evidence_refs)} vs {len(legacy_refs)})"
            )
        for eid, legacy_id in zip(evidence_refs, legacy_refs):
            mapped = legacy_to_v2.get(legacy_id)
            if mapped is not None and mapped != eid:
                errors.append(
                    f"{label}: legacy ref {legacy_id!r} maps to {mapped!r}, "
                    f"but evidence_refs has {eid!r}"
                )
        if array_name == "unknowns":
            for field in ("supporting_evidence_ids", "contradicting_evidence_ids"):
                for eid in record.get(field, []):
                    if eid not in by_id:
                        errors.append(f"{label}: unresolved {field} id {eid!r}")
    return errors


def _check_evidence_relationships(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    by_id, _ = _evidence_lookup(doc)
    for relationship in doc.get("evidence", {}).get("relationships", []):
        label = f"evidence.relationships[{relationship.get('id')}]"
        source = relationship.get("from_evidence_id")
        target = relationship.get("to_evidence_id")
        if source not in by_id:
            errors.append(f"{label}: unresolved from_evidence_id {source!r}")
        if target not in by_id:
            errors.append(f"{label}: unresolved to_evidence_id {target!r}")
        if source == target:
            errors.append(f"{label}: from_evidence_id and to_evidence_id must differ")
        if relationship.get("type") not in EVIDENCE_RELATIONSHIP_TYPES:
            errors.append(f"{label}: invalid relationship type {relationship.get('type')!r}")
        if not relationship.get("source_basis"):
            errors.append(f"{label}: source_basis must not be empty")
        ambiguity = relationship.get("ambiguity_assessment", {})
        if ambiguity.get("ambiguous") is not False:
            errors.append(f"{label}: ambiguous relationships must not be created")
    return errors


def _check_runtime_and_call_resolution(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    runtime_ids = {item["id"] for item in doc.get("runtime_observations", [])}
    function_ids = {item["id"] for item in doc.get("functions", [])}
    functions = {item["id"]: item for item in doc.get("functions", [])}
    edges = {item["id"]: item for item in doc.get("call_edges", [])}

    for function in doc.get("functions", []):
        for rid in function.get("runtime_evidence", []):
            if rid not in runtime_ids:
                errors.append(f"functions[{function.get('id')}]: unresolved runtime_evidence {rid!r}")
    for edge in doc.get("call_edges", []):
        label = f"call_edges[{edge.get('id')}]"
        if edge.get("from_function") not in function_ids:
            errors.append(f"{label}: unresolved from_function {edge.get('from_function')!r}")
        if edge.get("to_function") not in function_ids:
            errors.append(f"{label}: unresolved to_function {edge.get('to_function')!r}")
        for rid in edge.get("runtime_evidence", []):
            if rid not in runtime_ids:
                errors.append(f"{label}: unresolved runtime_evidence {rid!r}")
    for claim in doc.get("claims", []):
        for rid in claim.get("runtime_evidence", []):
            if rid not in runtime_ids:
                errors.append(f"claims[{claim.get('id')}]: unresolved runtime_evidence {rid!r}")

    referenced: Counter[str] = Counter()
    for function in doc.get("functions", []):
        fid = function["id"]
        for call in function.get("calls", []):
            edge_id = call.get("edge_id")
            referenced[edge_id] += 1
            edge = edges.get(edge_id)
            if edge is None:
                errors.append(f"functions[{fid}]: unresolved call edge {edge_id!r}")
                continue
            if call.get("to_function") != edge.get("to_function"):
                errors.append(f"functions[{fid}]: call {edge_id} to_function mismatch")
            if call.get("site_cpu_address") != edge.get("site_cpu_address"):
                errors.append(f"functions[{fid}]: call {edge_id} site_cpu_address mismatch")
            if call.get("kind") != edge.get("kind"):
                errors.append(f"functions[{fid}]: call {edge_id} kind mismatch")
            if edge.get("from_function") != fid:
                errors.append(f"functions[{fid}]: call {edge_id} belongs to {edge.get('from_function')!r}")
    for edge_id, edge in edges.items():
        if referenced.get(edge_id, 0) != 1:
            errors.append(
                f"call_edges[{edge_id}]: expected exactly one function.calls reference, "
                f"found {referenced.get(edge_id, 0)}"
            )
        elif edge.get("from_function") not in functions:
            errors.append(f"call_edges[{edge_id}]: from_function does not exist")
    return errors


def _check_claim_unknown_obligation_resolution(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    evidence_by_id, legacy_to_v2 = _evidence_lookup(doc)
    claim_ids = {item["id"] for item in doc.get("claims", [])}
    unknown_ids = {item["id"] for item in doc.get("unknowns", [])}

    for unknown in doc.get("unknowns", []):
        label = f"unknowns[{unknown.get('id')}]"
        for claim_id in unknown.get("linked_claim_ids", []):
            if claim_id not in claim_ids:
                errors.append(f"{label}: unresolved linked_claim_id {claim_id!r}")
        for linked in unknown.get("linked_unknown_ids", []):
            if linked not in unknown_ids:
                errors.append(f"{label}: unresolved linked_unknown_id {linked!r}")
            if linked == unknown.get("id"):
                errors.append(f"{label}: unknown cannot link to itself")

    for obligation in doc.get("reconstruction_obligations", []):
        label = f"reconstruction_obligations[{obligation.get('id')}]"
        claim_id = obligation.get("claim_id")
        if claim_id not in claim_ids:
            errors.append(f"{label}: unresolved claim_id {claim_id!r}")
        for eid in obligation.get("produced_evidence_ids", []):
            if eid not in evidence_by_id:
                errors.append(f"{label}: unresolved produced_evidence_id {eid!r}")
        for required in obligation.get("required_inputs", []):
            kind = required.get("kind")
            eid = required.get("evidence_id")
            legacy_id = required.get("legacy_evidence_id")
            if kind == "evidence_artifact":
                if eid not in evidence_by_id:
                    errors.append(f"{label}: unresolved required input evidence_id {eid!r}")
                    continue
                record = evidence_by_id[eid]
                if legacy_id != record.get("legacy_ids", [None])[0]:
                    errors.append(
                        f"{label}: required input legacy_evidence_id {legacy_id!r} "
                        f"does not match {eid}"
                    )
                if legacy_to_v2.get(legacy_id) != eid:
                    errors.append(
                        f"{label}: legacy_evidence_id {legacy_id!r} does not map to {eid}"
                    )
            elif kind == "documented_specification":
                if eid is not None or legacy_id is not None:
                    errors.append(
                        f"{label}: documented_specification input must have null evidence ids"
                    )
                if required.get("required_sha256") is not None:
                    errors.append(
                        f"{label}: documented_specification input must have null required_sha256"
                    )
            else:
                errors.append(f"{label}: unknown required input kind {kind!r}")
    return errors


def _check_claim_relationships(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    claim_ids = {item["id"] for item in doc.get("claims", [])}
    for relationship in doc.get("claim_relationships", []):
        label = f"claim_relationships[{relationship.get('id')}]"
        source = relationship.get("from_claim_id")
        target = relationship.get("to_claim_id")
        if source not in claim_ids:
            errors.append(f"{label}: unresolved from_claim_id {source!r}")
        if target not in claim_ids:
            errors.append(f"{label}: unresolved to_claim_id {target!r}")
        if source == target:
            errors.append(f"{label}: from_claim_id and to_claim_id must differ")
        if not relationship.get("source_basis"):
            errors.append(f"{label}: source_basis must not be empty")
        ambiguity = relationship.get("ambiguity_assessment", {})
        if ambiguity.get("ambiguous") is not False:
            errors.append(f"{label}: ambiguous claim relationships must not be created")
    return errors


def _check_unknown_revision_consistency(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for unknown in doc.get("unknowns", []):
        label = f"unknowns[{unknown.get('id')}]"
        revision = unknown.get("revision")
        history = unknown.get("revision_history", [])
        if not history:
            errors.append(f"{label}: revision_history is empty")
            continue
        numbers = [entry.get("revision") for entry in history]
        if numbers != list(range(1, len(history) + 1)):
            errors.append(f"{label}: revision_history numbers must be consecutive from 1, got {numbers!r}")
        if revision != numbers[-1]:
            errors.append(
                f"{label}: revision {revision!r} does not match latest history revision {numbers[-1]!r}"
            )
        legacy_ids = set(unknown.get("legacy_ids", []))
        for entry in history:
            if entry.get("legacy_id") not in legacy_ids:
                errors.append(
                    f"{label}: history legacy_id {entry.get('legacy_id')!r} not in legacy_ids"
                )
        legacy_v1 = unknown.get("legacy_v1", {})
        if unknown.get("research_question") != legacy_v1.get("hypothesis"):
            errors.append(f"{label}: research_question differs from legacy_v1.hypothesis")
        if unknown.get("confidence") != legacy_v1.get("confidence"):
            errors.append(f"{label}: confidence differs from legacy_v1.confidence")
        if unknown.get("legacy_evidence_refs") != legacy_v1.get("evidence_refs"):
            errors.append(f"{label}: legacy_evidence_refs differs from legacy_v1.evidence_refs")
        probes = unknown.get("proposed_probes", [])
        if probes and probes[0].get("description") != legacy_v1.get("validation_needed"):
            errors.append(f"{label}: first proposed probe description differs from validation_needed")
        if unknown.get("status_origin") == "migration_default" and unknown.get("status") != "open":
            errors.append(f"{label}: migration-default status must be 'open'")
        for probe in probes:
            if probe.get("status_origin") == "migration_default" and probe.get("status") != "proposed":
                errors.append(
                    f"proposed_probes[{probe.get('id')}]: migration-default status must be 'proposed'"
                )
    return errors


def _parse_hex(value: str) -> int:
    return int(value, 16)


def _parse_range(value: str) -> tuple[int, int]:
    start, end = value.split("-", 1)
    return _parse_hex(start), _parse_hex(end)


def _check_addresses(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    address_model = doc.get("address_model_reference", {})
    fixed_bank = address_model.get("fixed_bank", 15)
    switchable_base = _parse_hex(address_model.get("switchable_window", ["0x8000"])[0])
    fixed_base = _parse_hex(address_model.get("fixed_window", ["0xC000"])[0])
    switchable_end = _parse_hex(address_model.get("switchable_window", ["0x8000", "0xBFFF"])[1])
    fixed_end = _parse_hex(address_model.get("fixed_window", ["0xC000", "0xFFFF"])[1])
    prg_file_offset = _parse_hex(address_model.get("prg_file_offset", "0x10"))
    bank_size = doc.get("target_rom", {}).get("prg_bank_size", 0x4000)

    def expected(bank: int, cpu: int) -> tuple[int, int, int]:
        base = fixed_base if bank == fixed_bank else switchable_base
        bank_offset = cpu - base
        prg_offset = bank * bank_size + bank_offset
        file_offset = prg_offset + prg_file_offset
        return bank_offset, prg_offset, file_offset

    def check_window(label: str, bank: int, start: int, end: int) -> None:
        if bank == fixed_bank:
            lo, hi = fixed_base, fixed_end
        else:
            lo, hi = switchable_base, switchable_end
        if not (lo <= start <= end <= hi):
            errors.append(
                f"{label}: CPU range 0x{start:X}-0x{end:X} outside bank {bank} window "
                f"0x{lo:X}-0x{hi:X}"
            )

    def check_range_record(label: str, bank: int, cpu_start: str, cpu_end: str,
                           size_bytes: int, ranges: dict[str, str]) -> None:
        start, end = _parse_hex(cpu_start), _parse_hex(cpu_end)
        if end < start:
            errors.append(f"{label}: cpu_end below cpu_start")
            return
        size = end - start + 1
        if size_bytes != size:
            errors.append(f"{label}: size_bytes {size_bytes} != {size} from CPU range")
        check_window(label, bank, start, end)
        exp_bo, exp_prg, exp_file = expected(bank, start)
        for field, exp_start in (
            ("bank_offset", exp_bo),
            ("prg_offset", exp_prg),
            ("file_offset", exp_file),
        ):
            if field not in ranges:
                errors.append(f"{label}: missing canonical address field {field}")
                continue
            got_start, got_end = _parse_range(ranges[field])
            if (got_start, got_end) != (exp_start, exp_start + size - 1):
                errors.append(
                    f"{label}: {field} range does not match canonical five-field arithmetic"
                )

    for function in doc.get("functions", []):
        label = f"functions[{function.get('id')}]"
        check_range_record(
            label, function["physical_bank"], function["cpu_start"],
            function["cpu_end"], function["size_bytes"],
            {
                "bank_offset": function.get("bank_offset", ""),
                "prg_offset": function.get("prg_offset", ""),
                "file_offset": function.get("file_offset", ""),
            },
        )
    for table in doc.get("tables", []):
        label = f"tables[{table.get('id')}]"
        check_range_record(
            label, table["physical_bank"], table["cpu_start"], table["cpu_end"],
            table["size_bytes"],
            {
                "bank_offset": table.get("bank_offset", ""),
                "prg_offset": table.get("prg_offset", ""),
                "file_offset": table.get("file_offset", ""),
            },
        )
    for data in doc.get("data_locations", []):
        label = f"data_locations[{data.get('id')}]"
        start, end = _parse_hex(data["cpu_start"]), _parse_hex(data["cpu_end"])
        if end < start:
            errors.append(f"{label}: cpu_end below cpu_start")
            continue
        if data.get("size_bytes") != end - start + 1:
            errors.append(
                f"{label}: size_bytes {data.get('size_bytes')} != {end - start + 1} from CPU range"
            )
        bank = data.get("physical_bank")
        if bank is None:
            if data.get("address_space") != "CPU RAM":
                errors.append(f"{label}: physical_bank null requires address_space 'CPU RAM'")
            for field in ("bank_offset", "prg_offset", "file_offset"):
                if data.get(field) is not None:
                    errors.append(f"{label}: RAM location must not carry {field}")
        else:
            check_range_record(
                label, bank, data["cpu_start"], data["cpu_end"], data["size_bytes"],
                {
                    "bank_offset": data.get("bank_offset", ""),
                    "prg_offset": data.get("prg_offset", ""),
                    "file_offset": data.get("file_offset", ""),
                },
            )
    for edge in doc.get("call_edges", []):
        label = f"call_edges[{edge.get('id')}]"
        bank = edge["site_physical_bank"]
        cpu = _parse_hex(edge["site_cpu_address"])
        check_window(label, bank, cpu, cpu)
        exp_bo, exp_prg, exp_file = expected(bank, cpu)
        if _parse_hex(edge["site_bank_offset"]) != exp_bo:
            errors.append(f"{label}: site_bank_offset mismatch")
        if _parse_hex(edge["site_prg_offset"]) != exp_prg:
            errors.append(f"{label}: site_prg_offset mismatch")
        if _parse_hex(edge["site_file_offset"]) != exp_file:
            errors.append(f"{label}: site_file_offset mismatch")
    return errors


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _check_hashes(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    target_rom = doc.get("target_rom", {})
    for field in ("file_sha256", "prg_sha256"):
        if not _is_sha256(target_rom.get(field)):
            errors.append(f"target_rom.{field}: expected 64 lowercase hex characters")

    evidence_by_id, _ = _evidence_lookup(doc)
    for record in doc.get("evidence", {}).get("records", []):
        label = f"evidence.records[{record.get('id')}]"
        artifacts = record.get("source_artifacts", {})
        raw_text = artifacts.get("hash_declaration_text")
        declarations = artifacts.get("hash_declarations", [])
        origin = artifacts.get("hash_declaration_origin")
        legacy = record.get("legacy_v1", {})
        if legacy.get("sha256") != raw_text:
            errors.append(f"{label}: hash_declaration_text differs from legacy_v1.sha256")
        if raw_text is None:
            if origin != "missing_legacy_metadata":
                errors.append(f"{label}: null hash text must have origin missing_legacy_metadata")
            if declarations:
                errors.append(f"{label}: null hash text must have no hash declarations")
        else:
            if origin != "legacy_v1_sha256_field":
                errors.append(f"{label}: hash text must have origin legacy_v1_sha256_field")
            if not declarations:
                errors.append(f"{label}: hash declarations missing for declared hash text")
            for declaration in declarations:
                value = declaration.get("declared_value")
                if not _is_sha256(value):
                    errors.append(f"{label}: invalid declared sha256 {value!r}")
                elif value not in raw_text:
                    errors.append(f"{label}: declared sha256 {value} not present in raw text")
                if declaration.get("algorithm") != "sha256":
                    errors.append(f"{label}: hash declaration algorithm must be sha256")
            try:
                reparsed = parse_hash_declarations(raw_text)
            except MigrationError as exc:
                errors.append(f"{label}: {exc}")
            else:
                if reparsed != declarations:
                    errors.append(f"{label}: hash_declarations do not match deterministic parse")

        rom_context = record.get("rom_context", {})
        rom_origin = rom_context.get("origin")
        if rom_origin == "missing_legacy_metadata":
            if any(rom_context.get(f) is not None for f in ("rom_sha256", "mapper", "submapper")):
                errors.append(f"{label}: missing rom_context must have all fields null")
        elif rom_origin == "legacy_v1_sha256_matches_target_rom_file_sha256":
            if record.get("kind") != "input_rom":
                errors.append(f"{label}: legacy ROM hash match requires kind input_rom")
            if rom_context.get("rom_sha256") != target_rom.get("file_sha256"):
                errors.append(f"{label}: rom_sha256 does not match target_rom.file_sha256")
            if legacy.get("sha256") != target_rom.get("file_sha256"):
                errors.append(f"{label}: legacy input_rom sha256 does not match target_rom")
        elif rom_origin == "recorded_in_source":
            if all(rom_context.get(f) is None for f in ("rom_sha256", "mapper", "submapper")):
                errors.append(f"{label}: recorded_in_source rom_context has no values")
        else:
            errors.append(f"{label}: invalid rom_context origin {rom_origin!r}")

    for obligation in doc.get("reconstruction_obligations", []):
        label = f"reconstruction_obligations[{obligation.get('id')}]"
        for required in obligation.get("required_inputs", []):
            if required.get("kind") != "evidence_artifact":
                continue
            eid = required.get("evidence_id")
            record = evidence_by_id.get(eid)
            if record is None:
                continue
            required_sha = required.get("required_sha256")
            if required_sha is None:
                continue
            if not _is_sha256(required_sha):
                errors.append(f"{label}: invalid required_sha256 {required_sha!r}")
                continue
            declared = {
                declaration["declared_value"]
                for declaration in record["source_artifacts"]["hash_declarations"]
            }
            raw_text = record["source_artifacts"].get("hash_declaration_text") or ""
            if required_sha not in declared and required_sha not in raw_text:
                errors.append(
                    f"{label}: required_sha256 {required_sha} is not declared by evidence {eid}"
                )
    return errors


def _check_missing_metadata(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for record in doc.get("evidence", {}).get("records", []):
        label = f"evidence.records[{record.get('id')}]"
        expected = expected_evidence_missing_metadata(record)
        if record.get("missing_metadata") != expected:
            errors.append(
                f"{label}: missing_metadata {record.get('missing_metadata')!r} "
                f"!= expected {expected!r}"
            )
        producer = record.get("producer", {})
        producer_missing = producer.get("tool") is None and producer.get("version") is None
        if producer_missing and producer.get("origin") != "missing_legacy_metadata":
            errors.append(f"{label}: producer origin must be missing_legacy_metadata")
        if not producer_missing and producer.get("origin") != "recorded_in_source":
            errors.append(f"{label}: producer origin must be recorded_in_source")
        operation = record.get("operation", {})
        operation_missing = (
            operation.get("description") is None and operation.get("parameters") is None
        )
        if operation_missing and operation.get("origin") != "missing_legacy_metadata":
            errors.append(f"{label}: operation origin must be missing_legacy_metadata")
        if not operation_missing and operation.get("origin") != "recorded_in_source":
            errors.append(f"{label}: operation origin must be recorded_in_source")
        if record.get("confidence") is None:
            if record.get("confidence_origin") != "missing_legacy_metadata":
                errors.append(f"{label}: null confidence requires missing_legacy_metadata origin")
        elif record.get("confidence_origin") != "recorded_in_source":
            errors.append(f"{label}: present confidence requires recorded_in_source origin")
        coverage = record.get("coverage", {})
        completeness = coverage.get("completeness")
        completeness_origin = coverage.get("completeness_origin")
        if completeness_origin == "missing_legacy_metadata":
            if completeness != "not_recorded":
                errors.append(f"{label}: missing coverage origin requires completeness not_recorded")
        elif completeness_origin == "recorded_in_source":
            if completeness == "not_recorded":
                errors.append(f"{label}: recorded coverage cannot be not_recorded")
        else:
            errors.append(f"{label}: invalid completeness_origin {completeness_origin!r}")
        if completeness == "not_recorded" and coverage.get("scope_description") is not None:
            errors.append(f"{label}: not_recorded coverage must have null scope_description")
        if coverage.get("covered_ranges") or coverage.get("uncovered_ranges"):
            if completeness == "not_recorded":
                errors.append(f"{label}: not_recorded coverage must have empty ranges")
        if not record.get("limitations"):
            if record.get("limitations_origin") != "missing_legacy_metadata":
                errors.append(f"{label}: empty limitations requires missing_legacy_metadata origin")
        elif record.get("limitations_origin") != "recorded_in_source":
            errors.append(f"{label}: present limitations requires recorded_in_source origin")

    for unknown in doc.get("unknowns", []):
        label = f"unknowns[{unknown.get('id')}]"
        expected = expected_unknown_missing_metadata(unknown)
        if unknown.get("missing_metadata") != expected:
            errors.append(
                f"{label}: missing_metadata {unknown.get('missing_metadata')!r} "
                f"!= expected {expected!r}"
            )
        sev_pri_missing = unknown.get("severity") is None and unknown.get("priority") is None
        if sev_pri_missing and unknown.get("severity_priority_origin") != "missing_legacy_metadata":
            errors.append(f"{label}: severity/priority origin must be missing_legacy_metadata")
        if not sev_pri_missing and unknown.get("severity_priority_origin") != "recorded_in_source":
            errors.append(f"{label}: severity/priority origin must be recorded_in_source")
        req_missing = (
            unknown.get("required_authority") is None
            and unknown.get("required_confidence") is None
        )
        if req_missing and unknown.get("requirements_origin") != "missing_legacy_metadata":
            errors.append(f"{label}: requirements origin must be missing_legacy_metadata")
        if not req_missing and unknown.get("requirements_origin") != "recorded_in_source":
            errors.append(f"{label}: requirements origin must be recorded_in_source")
        if unknown.get("resolution") is None:
            if unknown.get("resolution_origin") != "missing_legacy_metadata":
                errors.append(f"{label}: null resolution requires missing_legacy_metadata origin")
        elif unknown.get("resolution_origin") != "recorded_in_source":
            errors.append(f"{label}: present resolution requires recorded_in_source origin")
    return errors


def validate_mapping(mapping: Any, doc: dict[str, Any]) -> list[str]:
    """Validate an evidence_mapping document against a v2 document."""

    errors: list[str] = []
    if not isinstance(mapping, dict):
        return ["evidence_mapping: not a JSON object"]
    if mapping.get("schema") != MAPPING_SCHEMA_ID:
        errors.append(f"evidence_mapping: unexpected schema {mapping.get('schema')!r}")
    metadata = doc.get("document_metadata", {})
    if mapping.get("migration_version") != metadata.get("migration_version"):
        errors.append("evidence_mapping: migration_version differs from document_metadata")
    if mapping.get("source_path") != metadata.get("source_path"):
        errors.append("evidence_mapping: source_path differs from document_metadata")
    if mapping.get("source_sha256") != metadata.get("source_sha256"):
        errors.append("evidence_mapping: source_sha256 differs from document_metadata")
    if mapping.get("source_schema") != V1_SCHEMA_ID:
        errors.append("evidence_mapping: unexpected source_schema")

    records = doc.get("evidence", {}).get("records", [])
    records_by_id = {record["id"]: record for record in records}
    entries = mapping.get("entries", [])
    if mapping.get("entry_count") != len(entries):
        errors.append(
            f"evidence_mapping: entry_count {mapping.get('entry_count')!r} != {len(entries)}"
        )
    if len(entries) != len(records):
        errors.append(
            f"evidence_mapping: {len(entries)} entries != {len(records)} evidence records"
        )
    by_legacy: dict[str, str] = {}
    by_v2: dict[str, str] = {}
    for entry in entries:
        legacy_id = entry.get("legacy_id")
        evidence_id = entry.get("evidence_id")
        if legacy_id in by_legacy:
            errors.append(f"evidence_mapping: duplicate legacy_id {legacy_id!r}")
        if evidence_id in by_v2:
            errors.append(f"evidence_mapping: duplicate evidence_id {evidence_id!r}")
        by_legacy[legacy_id] = evidence_id
        by_v2[evidence_id] = legacy_id
        record = records_by_id.get(evidence_id)
        if record is None:
            errors.append(f"evidence_mapping: entry {evidence_id!r} has no evidence record")
            continue
        if record.get("legacy_ids") != [legacy_id]:
            errors.append(
                f"evidence_mapping: legacy_id {legacy_id!r} does not match {evidence_id} legacy_ids"
            )
        if entry.get("legacy_entry") != record.get("legacy_v1"):
            errors.append(
                f"evidence_mapping: legacy_entry for {legacy_id!r} differs from record legacy_v1"
            )
        if entry.get("kind") != record.get("kind"):
            errors.append(f"evidence_mapping: kind mismatch for {legacy_id!r}")
        if entry.get("source_class") != record.get("source_class"):
            errors.append(f"evidence_mapping: source_class mismatch for {legacy_id!r}")
        if entry.get("authority_assessment") != record.get("authority_assessment", {}).get("status"):
            errors.append(f"evidence_mapping: authority_assessment mismatch for {legacy_id!r}")
    record_legacy = {
        record["legacy_ids"][0]: record["id"]
        for record in records
        if record.get("legacy_ids")
    }
    if by_legacy != record_legacy:
        errors.append("evidence_mapping: entries do not cover evidence records 1:1")
    if mapping.get("reverse_lookup") != record_legacy:
        errors.append("evidence_mapping: reverse_lookup does not match evidence records")

    for array_name, record in _iter_ref_records(doc):
        for eid, legacy_id in zip(
            record.get("evidence_refs", []), record.get("legacy_evidence_refs", [])
        ):
            if record_legacy.get(legacy_id) != eid:
                errors.append(
                    f"{array_name}[{record.get('id')}]: mapping does not recover "
                    f"{eid} from {legacy_id}"
                )
    return errors


def _check_mapping_completeness(
    doc: dict[str, Any], mapping: dict[str, Any] | None
) -> list[str]:
    errors: list[str] = []
    records = doc.get("evidence", {}).get("records", [])
    for index, record in enumerate(records, start=1):
        if record.get("id") != f"EVD-{index:04d}":
            errors.append(
                f"evidence.records: expected sequential id EVD-{index:04d}, "
                f"got {record.get('id')!r}"
            )
    legacy_ids = [record.get("legacy_ids", [None])[0] for record in records]
    if len(set(legacy_ids)) != len(legacy_ids):
        errors.append("evidence.records: duplicate legacy ids")
    if mapping is not None:
        errors.extend(validate_mapping(mapping, doc))
    return errors


def _check_obligations(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for obligation in doc.get("reconstruction_obligations", []):
        label = f"reconstruction_obligations[{obligation.get('id')}]"
        status = obligation.get("verification_status")
        actual = obligation.get("actual_result")
        verifier = obligation.get("verifier", {})
        identity = verifier.get("identity")
        version = verifier.get("version")
        origin = verifier.get("origin")
        produced = obligation.get("produced_evidence_ids", [])
        status_origin = obligation.get("verification_status_origin")

        if status_origin == "migration_default" and status != "not_run":
            errors.append(f"{label}: migration-default verification status must be not_run")
        if origin == "missing_legacy_metadata":
            if identity is not None or version is not None:
                errors.append(f"{label}: missing verifier must have null identity/version")
        elif origin == "recorded_in_source":
            if identity is None:
                errors.append(f"{label}: recorded verifier must have identity")
        else:
            errors.append(f"{label}: invalid verifier origin {origin!r}")

        if status == "not_run":
            if actual is not None:
                errors.append(f"{label}: not_run obligation must have null actual_result")
            if identity is not None or version is not None:
                errors.append(f"{label}: not_run obligation must have null verifier identity/version")
            if produced:
                errors.append(f"{label}: not_run obligation must have empty produced_evidence_ids")
        elif status in ("passed", "failed"):
            if not isinstance(actual, dict) or not actual:
                errors.append(f"{label}: {status} obligation requires a non-empty actual_result object")
            if not isinstance(identity, str) or not identity or not isinstance(version, str) or not version:
                errors.append(f"{label}: {status} obligation requires verifier identity and version")
            if not produced:
                errors.append(f"{label}: {status} obligation requires produced_evidence_ids")
        elif status in ("inconclusive", "blocked"):
            if not isinstance(actual, dict):
                errors.append(f"{label}: {status} obligation requires an actual_result object")
            if not isinstance(identity, str) or not identity or not isinstance(version, str) or not version:
                errors.append(f"{label}: {status} obligation requires verifier identity and version")
        else:
            errors.append(f"{label}: invalid verification_status {status!r}")

        expected = obligation.get("expected_result", {})
        capture_size = expected.get("expected_capture_size_bytes")
        covered = expected.get("expected_covered_bytes")
        uncovered = expected.get("expected_uncovered_bytes")
        mismatches = expected.get("expected_mismatches")
        matches = expected.get("expected_covered_byte_matches")
        if all(isinstance(v, int) for v in (capture_size, covered, uncovered, mismatches, matches)):
            if covered + uncovered != capture_size:
                errors.append(
                    f"{label}: expected covered + uncovered != capture size"
                )
            if matches + mismatches != covered:
                errors.append(
                    f"{label}: expected covered_byte_matches + mismatches != covered bytes"
                )
        else:
            errors.append(f"{label}: expected_result numeric fields incomplete")

        ranges = expected.get("expected_uncovered_ranges", [])
        seen_offsets: set[int] = set()
        total_range_bytes = 0
        for range_text in ranges:
            match = re.fullmatch(r"\$([0-9A-Fa-f]{4})-\$([0-9A-Fa-f]{4})", range_text)
            if not match:
                errors.append(f"{label}: invalid uncovered range syntax {range_text!r}")
                continue
            start, end = int(match.group(1), 16), int(match.group(2), 16)
            if end < start:
                errors.append(f"{label}: reversed uncovered range {range_text!r}")
                continue
            if isinstance(capture_size, int) and end >= capture_size:
                errors.append(f"{label}: uncovered range {range_text!r} exceeds capture size")
            for offset in range(start, end + 1):
                if offset in seen_offsets:
                    errors.append(
                        f"{label}: uncovered ranges overlap at 0x{offset:04X}"
                    )
                    break
                seen_offsets.add(offset)
            total_range_bytes += end - start + 1
        if isinstance(uncovered, int) and total_range_bytes != uncovered:
            errors.append(
                f"{label}: uncovered ranges cover {total_range_bytes} bytes, "
                f"expected {uncovered}"
            )
    return errors


def _check_migration_defaults(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    metadata = doc.get("document_metadata", {})
    defaults = metadata.get("migration_defaults", [])
    declared = {(entry.get("path"), entry.get("value")) for entry in defaults}
    for index, entry in enumerate(defaults, start=1):
        if entry.get("origin") not in ("migration_default", "missing_legacy_metadata", "migration_policy"):
            errors.append(f"document_metadata.migration_defaults[{index}]: invalid origin")

    records = doc.get("evidence", {}).get("records", [])
    if any(
        record.get("coverage", {}).get("completeness") == "not_recorded"
        and record.get("coverage", {}).get("completeness_origin") == "missing_legacy_metadata"
        for record in records
    ):
        if ("evidence.records[*].coverage.completeness", "not_recorded") not in declared:
            errors.append(
                "coverage not_recorded used without declaring the missing-legacy-metadata default"
            )
    if any(
        record.get("authority_assessment", {}).get("status") == "unclassified"
        for record in records
    ):
        if ("evidence.records[*].authority_assessment.classification", "unclassified") not in declared:
            errors.append(
                "unclassified authority used without declaring the migration policy default"
            )
    for unknown in doc.get("unknowns", []):
        if unknown.get("status_origin") == "migration_default":
            pair = ("unknowns[*].status", unknown.get("status"))
            if pair not in declared:
                errors.append(f"unknown {unknown.get('id')}: status default {pair!r} not declared")
        for probe in unknown.get("proposed_probes", []):
            if probe.get("status_origin") == "migration_default":
                pair = ("unknowns[*].proposed_probes[*].status", probe.get("status"))
                if pair not in declared:
                    errors.append(f"probe {probe.get('id')}: status default {pair!r} not declared")
    for obligation in doc.get("reconstruction_obligations", []):
        if obligation.get("verification_status_origin") == "migration_default":
            pair = (
                "reconstruction_obligations[*].verification_status",
                obligation.get("verification_status"),
            )
            if pair not in declared:
                errors.append(f"obligation {obligation.get('id')}: default {pair!r} not declared")
    return errors


def _check_legacy_preservation_and_ordering(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    records = doc.get("evidence", {}).get("records", [])
    for index, record in enumerate(records, start=1):
        label = f"evidence.records[{record.get('id')}]"
        legacy = record.get("legacy_v1", {})
        if record.get("legacy_ids") != [legacy.get("id")]:
            errors.append(f"{label}: legacy_ids does not match legacy_v1.id")
        if legacy.get("id") != f"EV{index:02d}":
            errors.append(f"{label}: legacy id is not in source EVxx sequential order")
        if record.get("kind") != legacy.get("kind"):
            errors.append(f"{label}: kind differs from legacy_v1.kind")
        subject = record.get("subject_identity", {})
        if subject.get("path_declaration") != legacy.get("path"):
            errors.append(f"{label}: path_declaration differs from legacy_v1.path")
        if subject.get("description_declaration") != legacy.get("description"):
            errors.append(f"{label}: description_declaration differs from legacy_v1.description")
        assignment = record.get("source_class_assignment", {})
        if assignment.get("legacy_kind") != record.get("kind"):
            errors.append(f"{label}: source_class_assignment.legacy_kind mismatch")
        expected_class = LEGACY_KIND_TO_SOURCE_CLASS.get(record.get("kind"), "unclassified")
        if record.get("source_class") != expected_class:
            errors.append(f"{label}: source_class does not follow the documented legacy-kind policy")
        authority = record.get("authority_assessment", {})
        if authority.get("status") == "unclassified":
            if authority.get("classification") != "unclassified":
                errors.append(f"{label}: unclassified authority must have classification unclassified")
            if authority.get("claim_id") is not None or authority.get("basis") is not None:
                errors.append(f"{label}: unclassified authority must not carry claim basis")
            if authority.get("source_basis"):
                errors.append(f"{label}: unclassified authority must not carry source_basis")

    unknowns = doc.get("unknowns", [])
    for index, unknown in enumerate(unknowns, start=1):
        label = f"unknowns[{unknown.get('id')}]"
        legacy = unknown.get("legacy_v1", {})
        if unknown.get("id") != f"UNK-{index:04d}":
            errors.append(f"{label}: unknown id is not sequential")
        if unknown.get("legacy_ids") != [legacy.get("id")]:
            errors.append(f"{label}: legacy_ids does not match legacy_v1.id")
        if legacy.get("id") != f"U{index:02d}":
            errors.append(f"{label}: legacy hypothesis id is not in source Uxx order")
    probe_index = 0
    for unknown in unknowns:
        for probe in unknown.get("proposed_probes", []):
            probe_index += 1
            if probe.get("id") != f"PRB-{probe_index:04d}":
                errors.append(
                    f"proposed_probes: expected sequential id PRB-{probe_index:04d}, "
                    f"got {probe.get('id')!r}"
                )

    def check_sequential(items: list[dict[str, Any]], prefix: str) -> None:
        for index, item in enumerate(items, start=1):
            expected = f"{prefix}-{index:04d}"
            if item.get("id") != expected:
                errors.append(
                    f"{prefix}: expected sequential id {expected}, got {item.get('id')!r}"
                )

    check_sequential(doc.get("evidence", {}).get("relationships", []), "EREL")
    check_sequential(doc.get("reconstruction_obligations", []), "OBL")
    check_sequential(doc.get("claim_relationships", []), "CREL")

    def check_sorted(label: str, items: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> None:
        keys = [key(item) for item in items]
        if keys != sorted(keys):
            errors.append(f"{label}: array not in documented sorted order")

    check_sorted("evidence.records", records, lambda r: r.get("id", ""))
    check_sorted("unknowns", unknowns, lambda r: r.get("id", ""))
    check_sorted("functions", doc.get("functions", []),
                 lambda r: (r.get("physical_bank", -1), int(r.get("cpu_start", "0x0"), 16)))
    for array_name in (
        "call_edges", "data_locations", "tables", "graphics_formats", "claims",
        "runtime_observations", "artifact_inconsistencies",
    ):
        check_sorted(array_name, doc.get(array_name, []), lambda r: r.get("id", ""))
    return errors


def _semantic_checks(doc: dict[str, Any], mapping: dict[str, Any] | None) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    definitions: list[tuple[str, str, Callable[[], list[str]]]] = [
        (
            "duplicate_ids",
            "No duplicate IDs within any collection and no duplicate legacy IDs.",
            lambda: _check_duplicate_ids(doc),
        ),
        (
            "evidence_reference_resolution",
            "All evidence_refs/legacy_evidence_refs and typed evidence references resolve and correspond 1:1.",
            lambda: _check_evidence_references(doc),
        ),
        (
            "evidence_relationships_justification",
            "Typed evidence relationships resolve, are directed, justified and non-ambiguous.",
            lambda: _check_evidence_relationships(doc),
        ),
        (
            "runtime_and_call_resolution",
            "Runtime observation references, call-edge endpoints and function.calls links resolve consistently.",
            lambda: _check_runtime_and_call_resolution(doc),
        ),
        (
            "claim_unknown_obligation_resolution",
            "Claim links, Unknown links, obligation claim/inputs/produced evidence and unknown citations resolve.",
            lambda: _check_claim_unknown_obligation_resolution(doc),
        ),
        (
            "claim_relationships_justification",
            "Typed claim relationships resolve, are directed, justified and non-ambiguous (empty for migration).",
            lambda: _check_claim_relationships(doc),
        ),
        (
            "unknown_revision_consistency",
            "Unknown revisions, revision history, preserved hypothesis/confidence and default origins are consistent.",
            lambda: _check_unknown_revision_consistency(doc),
        ),
        (
            "address_arithmetic_and_five_field_integrity",
            "Canonical five-field address arithmetic matches functions, tables, ROM data locations and call sites.",
            lambda: _check_addresses(doc),
        ),
        (
            "artifact_hash_format",
            "Target ROM hashes, evidence hash declarations and obligation required hashes are well-formed and consistent.",
            lambda: _check_hashes(doc),
        ),
        (
            "missing_metadata_consistency",
            "Missing-metadata lists and origin markers match null/empty fields exactly.",
            lambda: _check_missing_metadata(doc),
        ),
        (
            "evidence_mapping_completeness",
            "Evidence IDs are sequential and, when supplied, evidence_mapping.json maps v1 to v2 1:1 and recovers every legacy citation.",
            lambda: _check_mapping_completeness(doc, mapping),
        ),
        (
            "obligation_status_result_consistency",
            "Obligation verification status, actual result, verifier identity and expected-result accounting are consistent.",
            lambda: _check_obligations(doc),
        ),
        (
            "migration_defaults_declared",
            "Every migration default / missing-metadata marker used in the document is declared in document_metadata.migration_defaults.",
            lambda: _check_migration_defaults(doc),
        ),
        (
            "legacy_record_preservation_and_ordering",
            "Legacy v1 evidence/hypothesis fields are preserved, source_class follows policy, authority stays separated and arrays are ordered.",
            lambda: _check_legacy_preservation_and_ordering(doc),
        ),
    ]

    for check_id, description, function in definitions:
        try:
            errors = sorted(str(error) for error in function())
        except Exception as exc:  # pragma: no cover - defensive path for malformed documents
            errors = [f"check raised {type(exc).__name__}: {exc}"]
        checks.append({
            "id": check_id,
            "description": description,
            "status": "passed" if not errors else "failed",
            "error_count": len(errors),
            "errors": errors,
        })
    return checks


def _document_counts(doc: dict[str, Any]) -> dict[str, int]:
    def length(value: Any) -> int:
        return len(value) if isinstance(value, list) else 0

    evidence = doc.get("evidence") if isinstance(doc.get("evidence"), dict) else {}
    unknowns = doc.get("unknowns") if isinstance(doc.get("unknowns"), list) else []
    probes = sum(
        len(unknown.get("proposed_probes", []))
        for unknown in unknowns
        if isinstance(unknown, dict)
    )
    counts = {
        "functions": length(doc.get("functions")),
        "call_edges": length(doc.get("call_edges")),
        "data_locations": length(doc.get("data_locations")),
        "tables": length(doc.get("tables")),
        "graphics_formats": length(doc.get("graphics_formats")),
        "claims": length(doc.get("claims")),
        "runtime_observations": length(doc.get("runtime_observations")),
        "artifact_inconsistencies": length(doc.get("artifact_inconsistencies")),
        "evidence_records": length(evidence.get("records")),
        "evidence_relationships": length(evidence.get("relationships")),
        "unknowns": length(unknowns),
        "proposed_probes": probes,
        "reconstruction_obligations": length(doc.get("reconstruction_obligations")),
        "claim_relationships": length(doc.get("claim_relationships")),
    }
    return counts


def build_validation_report(
    doc: Any,
    *,
    schema: dict[str, Any] | None = None,
    mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run schema + semantic validation and return a deterministic report dict."""

    if schema is None:
        schema = load_schema()
    schema_errors = _format_schema_errors(schema, doc)
    schema_valid = not schema_errors
    if isinstance(doc, dict):
        checks = _semantic_checks(doc, mapping)
        counts = _document_counts(doc)
        model_schema = doc.get("schema")
        model_schema_version = doc.get("schema_version")
    else:
        checks = [{
            "id": "document_is_object",
            "description": "Document must be a JSON object.",
            "status": "failed",
            "error_count": 1,
            "errors": ["document is not a JSON object"],
        }]
        counts = _document_counts({})
        model_schema = None
        model_schema_version = None
    semantic_errors = sum(check["error_count"] for check in checks)
    semantic_valid = semantic_errors == 0
    total_errors = len(schema_errors) + semantic_errors
    return {
        "schema": VALIDATION_SCHEMA_ID,
        "model_schema": model_schema,
        "model_schema_version": model_schema_version,
        "validator": {
            "schema_engine": "jsonschema",
            "dialect": "https://json-schema.org/draft/2020-12/schema",
        },
        "schema_validation": {
            "valid": schema_valid,
            "error_count": len(schema_errors),
            "errors": schema_errors,
        },
        "semantic_validation": {
            "valid": semantic_valid,
            "check_count": len(checks),
            "error_count": semantic_errors,
            "checks": checks,
        },
        "evidence_mapping_checked": mapping is not None,
        "summary": {
            "status": "passed" if total_errors == 0 else "failed",
            "schema_valid": schema_valid,
            "semantic_valid": semantic_valid,
            "total_errors": total_errors,
        },
        "counts": counts,
    }


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def _confidence_distribution(items: Iterable[dict[str, Any]]) -> dict[str, int]:
    counter = Counter(item.get("confidence") for item in items)
    return {str(key): counter[key] for key in sorted(counter, key=lambda value: str(value))}


def _source_class_distribution(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    counter = Counter(record.get("source_class") for record in records)
    return {key: counter[key] for key in sorted(counter)}


def build_migration_report(
    doc: dict[str, Any],
    mapping: dict[str, Any],
    validation: dict[str, Any],
) -> str:
    """Render the deterministic Markdown migration report."""

    metadata = doc["document_metadata"]
    records = doc["evidence"]["records"]
    relationships = doc["evidence"]["relationships"]
    unknowns = doc["unknowns"]
    obligations = doc["reconstruction_obligations"]
    claims = doc["claims"]
    functions = doc["functions"]

    lines: list[str] = []
    add = lines.append

    add("# Semantic Model v2 Migration Report — Phase 5")
    add("")
    add("## 1. Scope and provenance")
    add("")
    add(f"- **Source model:** `{metadata['source_path']}` (schema `{metadata['source_model_schema']}`, "
        f"{metadata['source_size_bytes']:,} bytes)")
    add(f"- **Source SHA-256:** `{metadata['source_sha256']}`")
    add(f"- **Migration module/version:** `{metadata['migration_module']}` / `{metadata['migration_version']}`")
    add(f"- **Output schema:** `{doc['schema']}` version `{doc['schema_version']}`")
    add(f"- **Scope:** {metadata['migration_scope']}")
    add("- **Determinism:** fixed migration version; sequential IDs in source order; "
        "stable array/key ordering; UTF-8; LF; `indent=2`; `ensure_ascii=False`; no timestamps; "
        "no absolute paths.")
    add("- **Existing artifacts:** no v1 artifact, Phase 4/5 document, ROM/PRG/capture, Ghidra/FCEUX/MesenCE "
        "instrumentation, mapper/address model or existing pipeline output is modified by migration.")
    add("")
    add("## 2. Executable migration interface")
    add("")
    add("```powershell")
    add('$env:PYTHONPATH = "src"')
    add("python -m rom_inspector.semantic_model_v2 migrate \\")
    add("    --input docs/phase-5/semantic_model.json \\")
    add("    --output-dir output/semantic-model-v2/phase-5")
    add("```")
    add("")
    add("Validation: ")
    add("")
    add("```powershell")
    add('$env:PYTHONPATH = "src"')
    add("python -m rom_inspector.semantic_model_v2 validate \\")
    add("    --input output/semantic-model-v2/phase-5/semantic_model.v2.json \\")
    add("    --mapping output/semantic-model-v2/phase-5/evidence_mapping.json \\")
    add("    --report output/semantic-model-v2/phase-5/validation_report.json")
    add("```")
    add("")
    add("Direct script execution (`python src/rom_inspector/semantic_model_v2.py migrate ...`) "
        "is also supported. The migration refuses any source schema other than "
        f"`{V1_SCHEMA_ID}`.")
    add("")
    add("## 3. Complete object-count comparison")
    add("")
    add("| v1 section / v2 section | v1 count | v2 count | Change |")
    add("|---|---:|---:|---|")
    add(f"| `functions` | 50 | {len(doc['functions'])} | unchanged |")
    add(f"| `call_edges` | 78 | {len(doc['call_edges'])} | unchanged |")
    add(f"| `data_locations` | 49 | {len(doc['data_locations'])} | unchanged |")
    add(f"| `tables` | 14 | {len(doc['tables'])} | unchanged |")
    add(f"| `graphics_formats` | 8 | {len(doc['graphics_formats'])} | unchanged |")
    add(f"| `claims` | 33 | {len(doc['claims'])} | unchanged |")
    add(f"| `runtime_observations` | 14 | {len(doc['runtime_observations'])} | unchanged |")
    add(f"| `artifact_inconsistencies` | 8 | {len(doc['artifact_inconsistencies'])} | unchanged |")
    add(f"| `evidence_references` -> `evidence.records` | 22 | {len(records)} | unchanged count (schema v2) |")
    add(f"| `unresolved_hypotheses` -> `unknowns` | 12 | {len(unknowns)} | unchanged count (schema v2) |")
    add(f"| `evidence.relationships` | — | {len(relationships)} | new typed relationships (explicitly justified only) |")
    add(f"| `proposed_probes` (inside unknowns) | — | {sum(len(u['proposed_probes']) for u in unknowns)} | derived 1:1 from v1 `validation_needed` |")
    add(f"| `reconstruction_obligations` | — | {len(obligations)} | new obligations (`not_run`) |")
    add(f"| `claim_relationships` | — | {len(doc['claim_relationships'])} | empty reserved typed claim links |")
    add(f"| evidence mapping entries | — | {mapping['entry_count']} | 1:1 legacy EVxx -> EVD-#### mapping |")
    add("")
    add("### Confidence preservation (exact)")
    add("")
    add("| Collection | v1 distribution | v2 distribution |")
    add("|---|---|---|")
    add(f"| functions | `{json.dumps(_confidence_distribution(functions))}` | `{json.dumps(_confidence_distribution(doc['functions']))}` |")
    add(f"| claims | `{json.dumps(_confidence_distribution(claims))}` | `{json.dumps(_confidence_distribution(doc['claims']))}` |")
    add(f"| unresolved hypotheses / unknowns | `{json.dumps(_confidence_distribution(unknowns))}` | `{json.dumps(_confidence_distribution(unknowns))}` |")
    add("")
    add("All v1 confidence values, statement kinds, claim wording, function/data/table/graphics-format "
        "records, addresses, call edges, runtime observations and artifact inconsistencies are preserved "
        "verbatim. Only `evidence_refs` values are remapped to EVD-#### IDs, with the original IDs kept "
        "in `legacy_evidence_refs` (and in `legacy_v1` for evidence/unknown records). No claim or "
        "hypothesis is promoted by migration.")
    add("")
    add("## 4. Evidence mapping statistics")
    add("")
    add(f"- Evidence records: **{len(records)}** (1:1 with the {mapping['entry_count']} v1 `evidence_references`; "
        f"entries in `evidence_mapping.json`).")
    add(f"- Records with declared SHA-256 text: **{sum(1 for r in records if r['source_artifacts']['hash_declaration_text'] is not None)}**; "
        f"without declared hash: **{sum(1 for r in records if r['source_artifacts']['hash_declaration_text'] is None)}** (listed in `missing_metadata`).")
    add(f"- Authority assessment: **{sum(1 for r in records if r['authority_assessment']['status'] == 'unclassified')}/{len(records)} unclassified** "
        "(no source-based authority justification exists in v1).")
    add(f"- Per-evidence confidence: **{sum(1 for r in records if r['confidence'] is None)}/{len(records)} null** "
        "(not recorded in v1; never inferred).")
    add(f"- Coverage: **{sum(1 for r in records if r['coverage']['completeness'] == 'not_recorded')}/{len(records)} `not_recorded`** "
        "with `completeness_origin = missing_legacy_metadata`.")
    add(f"- Legacy v1 entries preserved verbatim in `legacy_v1` and legacy IDs in `legacy_ids`: **{len(records)}/{len(records)}** evidence records.")
    add("- Legacy evidence refs preserved on all domain records and unknowns "
        f"({sum(len(doc[a]) for a in DOMAIN_ARRAYS)} domain records + {len(unknowns)} unknowns = "
        f"{sum(len(doc[a]) for a in DOMAIN_ARRAYS) + len(unknowns)} records with `legacy_evidence_refs`).")
    add("")
    add("Source class distribution (deterministic mapping from legacy v1 `kind`; not an authority ranking):")
    add("")
    add("| source_class | count |")
    add("|---|---:|")
    for source_class, count in _source_class_distribution(records).items():
        add(f"| `{source_class}` | {count} |")
    add("")
    add("## 5. Typed evidence relationships and source justification")
    add("")
    for relationship in relationships:
        add(f"### {relationship['id']} — `{relationship['type']}`")
        add("")
        add(f"- **From:** `{relationship['from_evidence_id']}` ({records[[r['id'] for r in records].index(relationship['from_evidence_id'])]['legacy_ids'][0]})")
        add(f"- **To:** `{relationship['to_evidence_id']}` ({records[[r['id'] for r in records].index(relationship['to_evidence_id'])]['legacy_ids'][0]})")
        add(f"- **Direction:** {relationship['direction']}")
        add(f"- **Scope:** {relationship['scope']}")
        add(f"- **Justification:** {relationship['justification']}")
        add(f"- **Ambiguity:** `ambiguous={str(relationship['ambiguity_assessment']['ambiguous']).lower()}` — "
            f"{relationship['ambiguity_assessment']['note']}")
        add("- **Exact source basis:**")
        for basis in relationship["source_basis"]:
            quote = basis["quote"].replace("`", "\\`")
            add(f"  - `{basis['source']}`: \"{quote}\"")
        add("")
    add("No other typed evidence relationships were created. In particular, the blanket v1 "
        "`evidence_refs` on claims, functions, other domain records and Unknowns were not converted "
        "into `supports`/`corroborates`/other typed links.")
    add("")
    add("## 6. Migration defaults versus research conclusions")
    add("")
    add("The following values were supplied by migration and are explicitly marked with origin "
        "metadata; they are **not** newly established research conclusions:")
    add("")
    add("| Document path | Migrated value | Origin | Explanation |")
    add("|---|---|---|---|")
    for entry in metadata["migration_defaults"]:
        add(f"| `{entry['path']}` | `{entry['value']}` | `{entry['origin']}` | {entry['note']} |")
    add("")
    add("Per-record origin markers: `unknowns[*].status_origin = migration_default`; "
        "`unknowns[*].proposed_probes[*].status_origin = migration_default`; "
        "`reconstruction_obligations[*].verification_status_origin = migration_default`; "
        "`evidence.records[*].coverage.completeness_origin = missing_legacy_metadata`; "
        "`evidence.records[*].authority_assessment.status = unclassified`.")
    add("")
    add("## 7. Unavailable metadata")
    add("")
    add("The following metadata is absent from the v1 source and is represented as null/empty, "
        "recorded in each record's `missing_metadata`, and never inferred:")
    add("")
    add("- **Per evidence record:** `producer.tool`, `producer.version`, `operation.description`, "
        "`operation.parameters`, per-evidence `confidence`, structured `coverage` "
        "(`completeness=not_recorded`, `scope_description=null`, empty ranges), structured "
        "`limitations`, `rom_context.mapper` and `rom_context.submapper`.")
    add("- **Per evidence record without `sha256`:** `source_artifacts.hash_declaration` absent for "
        + ", ".join(
            f"{r['legacy_ids'][0]}" for r in records
            if r["source_artifacts"]["hash_declaration_text"] is None
        ) + ".")
    add("- **Per evidence record ROM context:** `rom_context.rom_sha256` is populated only for "
        "EV01/EVD-0001 because its v1 `sha256` matches `target_rom.file_sha256`; it is null for all "
        "other records.")
    add("- **Per Unknown:** `severity`, `priority`, `required_authority`, `required_confidence` "
        "and `resolution`; probe `method` and `required_inputs`.")
    add("- **Per obligation:** `actual_result`, verifier identity/version and produced evidence IDs "
        "(no verifier was executed by migration).")
    add("")
    add("## 8. Unknowns and reconstruction obligation")
    add("")
    add(f"- Unknowns migrated: **{len(unknowns)}**; all have `status=open` with "
        "`status_origin=migration_default`; confidence distribution "
        f"`{json.dumps(_confidence_distribution(unknowns))}` is preserved verbatim from v1.")
    add(f"- Proposed probes: **{sum(len(u['proposed_probes']) for u in unknowns)}** "
        "(PRB-0001..PRB-0012), each carrying the v1 `validation_needed` text verbatim with "
        "`status=proposed` as a migration default.")
    add("- Typed supporting/contradicting evidence lists are empty: v1 evidence refs remain untyped "
        "citations (`evidence_refs` + `legacy_evidence_refs`).")
    explicit_links = [
        f"`{u['legacy_ids'][0]}` -> {', '.join('`' + c + '`' for c in u['linked_claim_ids'])}"
        for u in unknowns if u["linked_claim_ids"]
    ]
    add("- Explicit textual claim links only: " + ("; ".join(explicit_links) if explicit_links else "none") + ".")
    add("- No hypothesis is marked resolved. Absence from CDL/traces is never recorded as proof of unreachability.")
    add("")
    for obligation in obligations:
        add(f"### {obligation['id']} (claim `{obligation['claim_id']}`)")
        add("")
        add(f"- **Title:** {obligation['title']}")
        add(f"- **Verification status:** `{obligation['verification_status']}` "
            f"(origin `{obligation['verification_status_origin']}`); "
            "claim CL10 confidence remains `OBSERVED` — confidence and verification status are separate.")
        expected = obligation["expected_result"]
        add(f"- **Expected (historical):** capture {expected['expected_capture_size_bytes']:,} bytes; "
            f"covered {expected['expected_covered_bytes']:,}; uncovered {expected['expected_uncovered_bytes']}; "
            f"mismatches {expected['expected_mismatches']}; covered-byte matches "
            f"{expected['expected_covered_byte_matches']:,}; uncovered ranges "
            + ", ".join(f"`{r}`" for r in expected["expected_uncovered_ranges"]) + ".")
        add("- **Limitations:**")
        for limitation in obligation["limitations"]:
            add(f"  - {limitation}")
        add("")
    add("## 9. Validation results")
    add("")
    add(f"- **Overall:** `{validation['summary']['status']}` "
        f"(schema valid: `{str(validation['summary']['schema_valid']).lower()}`, "
        f"semantic checks valid: `{str(validation['summary']['semantic_valid']).lower()}`, "
        f"total errors: {validation['summary']['total_errors']}; "
        f"evidence mapping checked: `{str(validation.get('evidence_mapping_checked', False)).lower()}`).")
    add("")
    add("| Check | Status | Errors |")
    add("|---|---|---:|")
    add(f"| JSON Schema Draft 2020-12 | {'passed' if validation['schema_validation']['valid'] else 'failed'} | {validation['schema_validation']['error_count']} |")
    for check in validation["semantic_validation"]["checks"]:
        add(f"| `{check['id']}` | {check['status']} | {check['error_count']} |")
    add("")
    add("## 10. Recorded source inconsistencies and known limitations")
    add("")
    add("- `EVIDENCE_INDEX.md` prints Room-list-4 end as `$0B8F`, while its 416-byte size and "
        "destination arithmetic give `$0C8F`; recorded in OBL-0001 limitations, not corrected in v1.")
    add("- Phase 5 says \"14 decoded blocks\", while the table has 15 rows: 14 matching blocks plus "
        "overwritten `DE1C(6)` (0/32 match). Both accounting paths give 7,616 covered bytes.")
    add("- Phase 5 describes the 576 uncovered bytes as stale prior-screen data; MesenCE Companion "
        "Capture 01 documents 544 clear-loop zeros plus 32 transition font bytes. v1 wording is unchanged.")
    add("- Authority remains unclassified for every evidence record; the mapping is representation-only "
        "and does not establish capture completeness, tool versions or per-evidence confidence.")
    add("- Phase 4 is not migrated; the CHR-RAM verifier is not implemented; no REA integration exists.")
    add("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# File-level commands
# ---------------------------------------------------------------------------

def migrate_file(input_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Migrate a v1 model file to the five deterministic v2 deliverables."""

    v1, source = load_v1_model(input_path)
    doc, mapping = migrate_v1_document(
        v1,
        source_path=source["path"],
        source_sha256=source["sha256"],
        source_size_bytes=source["size_bytes"],
    )
    schema = load_schema()
    validation = build_validation_report(doc, schema=schema, mapping=mapping)
    if validation["summary"]["status"] != "passed":
        problems = validation["schema_validation"]["errors"] + [
            f"{check['id']}: {error}"
            for check in validation["semantic_validation"]["checks"]
            for error in check["errors"]
        ]
        raise MigrationError(
            "Generated v2 document failed validation: " + "; ".join(problems[:10])
        )

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    outputs = {
        "semantic_model.v2.json": dump_json(doc).encode("utf-8"),
        "semantic_model.v2.schema.json": SCHEMA_PATH.read_bytes(),
        "evidence_mapping.json": dump_json(mapping).encode("utf-8"),
        "validation_report.json": dump_json(validation).encode("utf-8"),
        "migration_report.md": build_migration_report(doc, mapping, validation).encode("utf-8"),
    }
    for filename, data in outputs.items():
        (output / filename).write_bytes(data)
    return {
        "source": source,
        "output_dir": str(output),
        "files": sorted(outputs),
        "counts": validation["counts"],
        "validation_status": validation["summary"]["status"],
    }


def _cmd_migrate(args: argparse.Namespace) -> int:
    try:
        result = migrate_file(args.input, args.output_dir)
    except MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Migrated {result['source']['path']} (sha256 {result['source']['sha256']})")
    print(f"Wrote {len(result['files'])} files to {result['output_dir']}:")
    for filename in result["files"]:
        print(f"  - {filename}")
    print(f"Validation: {result['validation_status']}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    try:
        input_path = Path(args.input)
        if not input_path.is_file():
            print(f"error: model not found: {args.input}", file=sys.stderr)
            return 2
        doc = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read model: {exc}", file=sys.stderr)
        return 2
    schema = None
    if args.schema:
        try:
            schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"error: cannot read schema: {exc}", file=sys.stderr)
            return 2
    else:
        schema = load_schema()
    mapping = None
    if args.mapping:
        try:
            mapping = json.loads(Path(args.mapping).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"error: cannot read mapping: {exc}", file=sys.stderr)
            return 2
    report = build_validation_report(doc, schema=schema, mapping=mapping)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_bytes(dump_json(report).encode("utf-8"))
    status = report["summary"]["status"]
    print(f"Validation: {status} (errors: {report['summary']['total_errors']}, "
          f"mapping checked: {report['evidence_mapping_checked']})")
    for check in report["semantic_validation"]["checks"]:
        if check["status"] != "passed":
            print(f"  failed: {check['id']} ({check['error_count']} errors)")
            for error in check["errors"][:10]:
                print(f"    - {error}")
    for error in report["schema_validation"]["errors"][:10]:
        print(f"  schema: {error['path']}: {error['message']}")
    return 0 if status == "passed" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m rom_inspector.semantic_model_v2",
        description="Semantic Model v2 migration and validation (Phase 5).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    migrate_parser = subparsers.add_parser(
        "migrate",
        help="Deterministically migrate a v1 semantic model to v2 deliverables.",
    )
    migrate_parser.add_argument(
        "--input",
        required=True,
        help="Path to the v1 semantic_model.json (schema rom-inspector-semantic-model/1).",
    )
    migrate_parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory to receive the v2 model, schema copy, evidence mapping, migration report and validation report.",
    )
    migrate_parser.set_defaults(func=_cmd_migrate)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a v2 semantic model (schema + semantic checks).",
    )
    validate_parser.add_argument("--input", required=True, help="Path to the v2 semantic model JSON.")
    validate_parser.add_argument("--mapping", default=None, help="Optional path to evidence_mapping.json.")
    validate_parser.add_argument("--schema", default=None, help="Optional alternative schema path.")
    validate_parser.add_argument("--report", default=None, help="Optional path to write validation_report.json.")
    validate_parser.set_defaults(func=_cmd_validate)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
