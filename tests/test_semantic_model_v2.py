"""Tests for Semantic Model v2 (schema, validation, deterministic Phase 5 migration)."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rom_inspector import semantic_model_v2 as sm

REPO_ROOT = Path(__file__).resolve().parents[1]
V1_PATH = REPO_ROOT / "docs" / "phase-5" / "semantic_model.json"
DELIVERABLE_DIR = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5"
DELIVERABLE_FILES = (
    "semantic_model.v2.json",
    "semantic_model.v2.schema.json",
    "evidence_mapping.json",
    "migration_report.md",
    "validation_report.json",
)
EXPECTED_V1_SHA256 = "acb9479056173df5f948ef78fb537c77d746bdd037610adf822e6b01b592e767"


@pytest.fixture(scope="module")
def migration_bundle() -> dict:
    v1, source = sm.load_v1_model(V1_PATH)
    doc, mapping = sm.migrate_v1_document(
        v1,
        source_path=source["path"],
        source_sha256=source["sha256"],
        source_size_bytes=source["size_bytes"],
    )
    schema = sm.load_schema()
    report = sm.build_validation_report(doc, schema=schema, mapping=mapping)
    return {
        "v1": v1,
        "source": source,
        "doc": doc,
        "mapping": mapping,
        "schema": schema,
        "report": report,
    }


def _fresh(bundle: dict) -> dict:
    return copy.deepcopy(bundle["doc"])


def _check(report: dict, check_id: str) -> dict:
    for check in report["semantic_validation"]["checks"]:
        if check["id"] == check_id:
            return check
    raise AssertionError(f"check {check_id} not found")


def _validate(doc: dict, mapping: dict | None = None) -> dict:
    return sm.build_validation_report(doc, schema=sm.load_schema(), mapping=mapping)


# 1. Valid v2 document -----------------------------------------------------

def test_valid_v2_document(migration_bundle):
    report = migration_bundle["report"]
    assert report["summary"] == {
        "status": "passed",
        "schema_valid": True,
        "semantic_valid": True,
        "total_errors": 0,
    }
    assert report["schema_validation"]["errors"] == []
    assert report["evidence_mapping_checked"] is True
    assert report["counts"] == {
        "functions": 50,
        "call_edges": 78,
        "data_locations": 49,
        "tables": 14,
        "graphics_formats": 8,
        "claims": 33,
        "runtime_observations": 14,
        "artifact_inconsistencies": 8,
        "evidence_records": 22,
        "evidence_relationships": 2,
        "unknowns": 12,
        "proposed_probes": 12,
        "reconstruction_obligations": 1,
        "claim_relationships": 0,
    }
    assert all(check["status"] == "passed" for check in report["semantic_validation"]["checks"])


# 2. Invalid schema version ------------------------------------------------

def test_invalid_schema_version(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["schema_version"] = "3.0.0"
    report = _validate(doc)
    assert report["schema_validation"]["valid"] is False
    assert report["summary"]["status"] == "failed"

    doc2 = _fresh(migration_bundle)
    doc2["schema"] = "rom-inspector-semantic-model/9"
    report2 = _validate(doc2)
    assert report2["schema_validation"]["valid"] is False


# 3. Duplicate IDs ---------------------------------------------------------

def test_duplicate_ids_rejected(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["runtime_observations"].append(copy.deepcopy(doc["runtime_observations"][0]))
    report = _validate(doc)
    assert report["semantic_validation"]["valid"] is False
    check = _check(report, "duplicate_ids")
    assert check["status"] == "failed"
    assert any("duplicate id" in error or "duplicate" in error for error in check["errors"])


# 4. Unresolved evidence references ---------------------------------------

def test_unresolved_evidence_references_rejected(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["claims"][0]["evidence_refs"][0] = "EVD-9999"
    report = _validate(doc)
    check = _check(report, "evidence_reference_resolution")
    assert check["status"] == "failed"
    assert any("EVD-9999" in error for error in check["errors"])


# 5. Invalid claim relationships ------------------------------------------

def test_invalid_claim_relationships_rejected(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["claim_relationships"].append({
        "id": "CREL-0001",
        "type": "supports",
        "from_claim_id": "CL01",
        "to_claim_id": "CL99",
        "direction": "CL01 supports CL99",
        "scope": "test",
        "justification": "test",
        "source_basis": [{"source": "test", "quote": "test"}],
        "ambiguity_assessment": {"ambiguous": False, "note": "test"},
    })
    report = _validate(doc)
    check = _check(report, "claim_relationships_justification")
    assert check["status"] == "failed"
    assert any("CL99" in error for error in check["errors"])

    doc_bad_type = _fresh(migration_bundle)
    doc_bad_type["claim_relationships"].append({
        "id": "CREL-0001",
        "type": "implies",
        "from_claim_id": "CL01",
        "to_claim_id": "CL02",
        "direction": "bad",
        "scope": "test",
        "justification": "test",
        "source_basis": [{"source": "test", "quote": "test"}],
        "ambiguity_assessment": {"ambiguous": False, "note": "test"},
    })
    assert _validate(doc_bad_type)["schema_validation"]["valid"] is False


# 6. Invalid unknown revision history --------------------------------------

def test_invalid_unknown_revision_history_rejected(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["unknowns"][0]["revision"] = 2
    report = _validate(doc)
    check = _check(report, "unknown_revision_consistency")
    assert check["status"] == "failed"
    assert any("revision" in error for error in check["errors"])

    doc2 = _fresh(migration_bundle)
    doc2["unknowns"][1]["revision_history"].append({
        "revision": 3,
        "event": "test",
        "migration_version": "1.0.0",
        "legacy_id": "U02",
        "note": "non-consecutive",
    })
    doc2["unknowns"][1]["revision"] = 3
    report2 = _validate(doc2)
    assert _check(report2, "unknown_revision_consistency")["status"] == "failed"


# 7. Invalid address records ------------------------------------------------

def test_invalid_address_records_rejected(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["functions"][0]["size_bytes"] += 1
    report = _validate(doc)
    check = _check(report, "address_arithmetic_and_five_field_integrity")
    assert check["status"] == "failed"
    assert any("size_bytes" in error for error in check["errors"])

    doc2 = _fresh(migration_bundle)
    ram = next(item for item in doc2["data_locations"] if item["physical_bank"] is None)
    ram["prg_offset"] = "0x00000-0x00000"
    report2 = _validate(doc2)
    check2 = _check(report2, "address_arithmetic_and_five_field_integrity")
    assert check2["status"] == "failed"
    assert any("RAM location" in error for error in check2["errors"])


# 8. Deterministic migration ------------------------------------------------

def _run_cli(args: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "rom_inspector.semantic_model_v2", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_deterministic_migration_two_independent_runs(tmp_path):
    out1 = tmp_path / "run-a"
    out2 = tmp_path / "run-b"
    for out in (out1, out2):
        proc = _run_cli([
            "migrate",
            "--input", "docs/phase-5/semantic_model.json",
            "--output-dir", str(out),
        ])
        assert proc.returncode == 0, proc.stderr
        assert "Validation: passed" in proc.stdout

    for filename in DELIVERABLE_FILES:
        left = (out1 / filename).read_bytes()
        right = (out2 / filename).read_bytes()
        assert left == right, f"{filename} differs between independent runs"
        assert b"\r\n" not in left, f"{filename} must use LF line endings"
        assert str(out1).encode() not in left
        assert str(out2).encode() not in left
        assert str(REPO_ROOT).encode() not in left
        assert REPO_ROOT.as_posix().encode() not in left
        delivered = (DELIVERABLE_DIR / filename).read_bytes()
        assert left == delivered, f"delivered {filename} differs from fresh migration"

    model = json.loads((out1 / "semantic_model.v2.json").read_text(encoding="utf-8"))
    assert model["document_metadata"]["deterministic_output"]["timestamps_included"] is False
    assert model["document_metadata"]["source_path"] == "docs/phase-5/semantic_model.json"


def test_cli_validate_exit_codes(tmp_path):
    valid = _run_cli([
        "validate",
        "--input", str(DELIVERABLE_DIR / "semantic_model.v2.json"),
        "--mapping", str(DELIVERABLE_DIR / "evidence_mapping.json"),
        "--report", str(tmp_path / "validation.json"),
    ])
    assert valid.returncode == 0, valid.stderr
    assert (tmp_path / "validation.json").is_file()
    assert json.loads((tmp_path / "validation.json").read_text(encoding="utf-8"))["summary"]["status"] == "passed"

    bad_doc = json.loads((DELIVERABLE_DIR / "semantic_model.v2.json").read_text(encoding="utf-8"))
    bad_doc["schema_version"] = "9.9.9"
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps(bad_doc), encoding="utf-8")
    invalid = _run_cli(["validate", "--input", str(bad_path)])
    assert invalid.returncode == 1


# 9. Preservation of v1 claims and confidence --------------------------------

def test_preservation_of_v1_claims_and_confidence(migration_bundle):
    v1 = migration_bundle["v1"]
    doc = migration_bundle["doc"]
    evidence_map = migration_bundle["mapping"]["reverse_lookup"]

    for array_name in sm.DOMAIN_ARRAYS:
        assert len(doc[array_name]) == len(v1[array_name])
        for original, migrated in zip(v1[array_name], doc[array_name]):
            expected = copy.deepcopy(original)
            legacy_refs = list(original["evidence_refs"])
            expected["evidence_refs"] = [evidence_map[ref] for ref in legacy_refs]
            expected["legacy_evidence_refs"] = legacy_refs
            assert migrated == expected, f"{array_name} record {original['id']} changed"

    assert len(v1["claims"]) == 33
    claim_confidence = {claim["id"]: claim["confidence"] for claim in doc["claims"]}
    assert claim_confidence["CL10"] == "OBSERVED"
    assert claim_confidence == {claim["id"]: claim["confidence"] for claim in v1["claims"]}

    for original, unknown in zip(v1["unresolved_hypotheses"], doc["unknowns"]):
        assert unknown["confidence"] == original["confidence"]
        assert unknown["research_question"] == original["hypothesis"]
        assert unknown["legacy_v1"] == original


# 10. Preservation of all domain object counts -------------------------------

def test_preservation_of_all_domain_counts(migration_bundle):
    v1 = migration_bundle["v1"]
    doc = migration_bundle["doc"]
    for array_name in sm.DOMAIN_ARRAYS:
        assert len(doc[array_name]) == len(v1[array_name])
    assert doc["target_rom"] == v1["target_rom"]
    assert doc["address_model_reference"] == v1["address_model_reference"]
    assert doc["subsystem"] == v1["subsystem"]
    assert doc["schema_definition"]["legacy_v1_schema_definition"] == v1["schema_definition"]
    assert len(doc["evidence"]["records"]) == 22
    assert len(doc["evidence"]["relationships"]) == 2
    assert len(doc["unknowns"]) == 12
    assert len(doc["reconstruction_obligations"]) == 1
    assert doc["claim_relationships"] == []
    assert len(doc["unknowns"][0]["evidence_refs"]) == len(v1["unresolved_hypotheses"][0]["evidence_refs"])


# 11. Preservation of original evidence references ---------------------------

def test_preservation_of_original_evidence_references(migration_bundle):
    v1 = migration_bundle["v1"]
    doc = migration_bundle["doc"]
    mapping = migration_bundle["mapping"]
    reverse = mapping["reverse_lookup"]
    assert len(reverse) == 22
    assert mapping["entry_count"] == 22
    assert sm.validate_mapping(mapping, doc) == []

    for original, record, entry in zip(
        v1["evidence_references"], doc["evidence"]["records"], mapping["entries"]
    ):
        assert record["legacy_v1"] == original
        assert record["legacy_ids"] == [original["id"]]
        assert entry["legacy_entry"] == original
        assert entry["legacy_id"] == original["id"]
        assert entry["evidence_id"] == record["id"]
        assert reverse[original["id"]] == record["id"]

    checked = 0
    for array_name in sm.DOMAIN_ARRAYS:
        for original, migrated in zip(v1[array_name], doc[array_name]):
            assert migrated["legacy_evidence_refs"] == original["evidence_refs"]
            assert migrated["evidence_refs"] == [reverse[ref] for ref in original["evidence_refs"]]
            checked += 1
    for original, unknown in zip(v1["unresolved_hypotheses"], doc["unknowns"]):
        assert unknown["legacy_evidence_refs"] == original["evidence_refs"]
        assert unknown["evidence_refs"] == [reverse[ref] for ref in original["evidence_refs"]]
        checked += 1
    assert checked == 266


# 12. Correct representation of missing metadata -----------------------------

def test_missing_metadata_not_invented(migration_bundle):
    doc = migration_bundle["doc"]
    records = doc["evidence"]["records"]
    assert all(record["confidence"] is None for record in records)
    assert all(record["confidence_origin"] == "missing_legacy_metadata" for record in records)
    assert all(record["authority_assessment"]["status"] == "unclassified" for record in records)
    assert all(record["producer"]["tool"] is None for record in records)
    assert all(record["producer"]["version"] is None for record in records)
    assert all(record["operation"]["description"] is None for record in records)
    assert all(record["operation"]["parameters"] is None for record in records)
    assert all(record["rom_context"]["mapper"] is None for record in records)
    assert all(record["rom_context"]["submapper"] is None for record in records)
    assert all(record["coverage"]["completeness"] == "not_recorded" for record in records)
    assert all(
        record["coverage"]["completeness_origin"] == "missing_legacy_metadata"
        for record in records
    )
    assert all(record["limitations"] == [] for record in records)
    with_hash = [r for r in records if r["source_artifacts"]["hash_declaration_text"] is not None]
    without_hash = [r for r in records if r["source_artifacts"]["hash_declaration_text"] is None]
    assert len(with_hash) == 8
    assert len(without_hash) == 14
    for record in records:
        assert record["missing_metadata"] == sm.expected_evidence_missing_metadata(record)
        assert record["missing_metadata"]
    for unknown in doc["unknowns"]:
        assert unknown["severity"] is None
        assert unknown["priority"] is None
        assert unknown["required_authority"] is None
        assert unknown["required_confidence"] is None
        assert unknown["resolution"] is None
        assert unknown["missing_metadata"] == sm.expected_unknown_missing_metadata(unknown)
    obligation = doc["reconstruction_obligations"][0]
    assert obligation["actual_result"] is None
    assert obligation["verifier"]["identity"] is None
    assert obligation["verifier"]["version"] is None
    assert obligation["produced_evidence_ids"] == []

    mutated = _fresh(migration_bundle)
    mutated["evidence"]["records"][0]["producer"]["tool"] = "invented-tool"
    report = _validate(mutated)
    assert _check(report, "missing_metadata_consistency")["status"] == "failed"


# 13. Separation of confidence and obligation status -------------------------

def test_confidence_and_obligation_status_are_separate(migration_bundle):
    doc = migration_bundle["doc"]
    claim = next(item for item in doc["claims"] if item["id"] == "CL10")
    obligation = doc["reconstruction_obligations"][0]
    assert claim["confidence"] == "OBSERVED"
    assert obligation["id"] == "OBL-0001"
    assert obligation["claim_id"] == "CL10"
    assert obligation["verification_status"] == "not_run"
    assert obligation["verification_status_origin"] == "migration_default"
    assert obligation["actual_result"] is None
    assert obligation["produced_evidence_ids"] == []

    mutated = _fresh(migration_bundle)
    mutated["reconstruction_obligations"][0]["verification_status"] = "passed"
    report = _validate(mutated)
    assert _check(report, "obligation_status_result_consistency")["status"] == "failed"
    assert _check(report, "migration_defaults_declared")["status"] == "failed"
    assert next(c for c in mutated["claims"] if c["id"] == "CL10")["confidence"] == "OBSERVED"


# Additional required coverage ------------------------------------------------

def test_migration_defaults_explicitly_marked(migration_bundle):
    doc = migration_bundle["doc"]
    defaults = {
        (entry["path"], entry["value"], entry["origin"])
        for entry in doc["document_metadata"]["migration_defaults"]
    }
    assert ("unknowns[*].status", "open", "migration_default") in defaults
    assert ("unknowns[*].proposed_probes[*].status", "proposed", "migration_default") in defaults
    assert (
        "reconstruction_obligations[*].verification_status",
        "not_run",
        "migration_default",
    ) in defaults
    assert (
        "evidence.records[*].coverage.completeness",
        "not_recorded",
        "missing_legacy_metadata",
    ) in defaults
    assert (
        "evidence.records[*].authority_assessment.classification",
        "unclassified",
        "migration_policy",
    ) in defaults
    for unknown in doc["unknowns"]:
        assert unknown["status"] == "open"
        assert unknown["status_origin"] == "migration_default"
        for probe in unknown["proposed_probes"]:
            assert probe["status"] == "proposed"
            assert probe["status_origin"] == "migration_default"

    mutated = _fresh(migration_bundle)
    mutated["evidence"]["records"][0]["coverage"]["completeness_origin"] = "recorded_in_source"
    report = _validate(mutated)
    assert _check(report, "missing_metadata_consistency")["status"] == "failed"

    mutated2 = _fresh(migration_bundle)
    mutated2["document_metadata"]["migration_defaults"] = [
        entry for entry in mutated2["document_metadata"]["migration_defaults"]
        if entry["path"] != "unknowns[*].status"
    ]
    report2 = _validate(mutated2)
    assert _check(report2, "migration_defaults_declared")["status"] == "failed"


def test_evidence_relationships_explicitly_justified_only(migration_bundle):
    doc = migration_bundle["doc"]
    relationships = doc["evidence"]["relationships"]
    assert [r["id"] for r in relationships] == ["EREL-0001", "EREL-0002"]
    derived, supersedes = relationships
    assert derived["type"] == "derived_from"
    assert derived["from_evidence_id"] == "EVD-0020"
    assert derived["to_evidence_id"] == "EVD-0007"
    assert supersedes["type"] == "supersedes"
    assert supersedes["from_evidence_id"] == "EVD-0009"
    assert supersedes["to_evidence_id"] == "EVD-0014"
    for relationship in relationships:
        assert relationship["ambiguity_assessment"]["ambiguous"] is False
        assert relationship["source_basis"]
        assert relationship["direction"]
        for basis in relationship["source_basis"]:
            source_file = basis["source"].split("#", 1)[0]
            text = (REPO_ROOT / source_file).read_text(encoding="utf-8")
            assert basis["quote"] in text, f"quote not found in {source_file}"

    mutated = _fresh(migration_bundle)
    bad = copy.deepcopy(relationships[0])
    bad["id"] = "EREL-0003"
    bad["to_evidence_id"] = "EVD-9999"
    mutated["evidence"]["relationships"].append(bad)
    report = _validate(mutated)
    assert _check(report, "evidence_relationships_justification")["status"] == "failed"

    mutated2 = _fresh(migration_bundle)
    mutated2["evidence"]["relationships"][0]["ambiguity_assessment"]["ambiguous"] = True
    assert _validate(mutated2)["schema_validation"]["valid"] is False


def test_legacy_refs_are_not_promoted_to_typed_relationships(migration_bundle):
    doc = migration_bundle["doc"]
    for unknown in doc["unknowns"]:
        assert unknown["supporting_evidence_ids"] == []
        assert unknown["contradicting_evidence_ids"] == []
        assert unknown["evidence_refs_semantics"] == "untyped_legacy_citations_remapped_to_v2_ids"
        assert unknown["legacy_evidence_refs"]
    types = {rel["type"] for rel in doc["evidence"]["relationships"]}
    assert types == {"derived_from", "supersedes"}
    assert not any(
        rel["type"] in {"supports", "corroborates", "contradicts", "qualifies"}
        for rel in doc["evidence"]["relationships"]
    )
    assert doc["claim_relationships"] == []


def test_unknown_explicit_claim_links_only(migration_bundle):
    doc = migration_bundle["doc"]
    links = {
        unknown["legacy_ids"][0]: unknown["linked_claim_ids"]
        for unknown in doc["unknowns"]
    }
    assert links["U01"] == ["CL04"]
    assert links["U02"] == ["CL11"]
    assert all(links[f"U{i:02d}"] == [] for i in range(3, 13))
    assert all(unknown["linked_unknown_ids"] == [] for unknown in doc["unknowns"])


def test_schema_is_strict_and_rejects_unknown_fields(migration_bundle):
    doc = _fresh(migration_bundle)
    doc["claims"][0]["unexpected_field"] = True
    report = _validate(doc)
    assert report["schema_validation"]["valid"] is False
    assert any("Additional properties" in err["message"] for err in report["schema_validation"]["errors"])

    doc2 = _fresh(migration_bundle)
    doc2["schema_definition"]["unexpected_field"] = "x"
    assert _validate(doc2)["schema_validation"]["valid"] is False


def test_migration_refuses_unexpected_source_schema(tmp_path):
    v1 = json.loads(V1_PATH.read_text(encoding="utf-8"))
    v1["schema"] = "rom-inspector-semantic-model/999"
    bad_path = tmp_path / "bad_source.json"
    bad_path.write_text(json.dumps(v1), encoding="utf-8")
    with pytest.raises(sm.MigrationError):
        sm.load_v1_model(bad_path)
    proc = _run_cli(["migrate", "--input", str(bad_path), "--output-dir", str(tmp_path / "out")])
    assert proc.returncode == 2
    assert "Refusing to migrate unexpected source schema" in proc.stderr


def test_v1_source_unchanged_and_deliverables_valid(migration_bundle):
    assert hashlib.sha256(V1_PATH.read_bytes()).hexdigest() == EXPECTED_V1_SHA256
    assert (DELIVERABLE_DIR / "semantic_model.v2.schema.json").read_bytes() == sm.SCHEMA_PATH.read_bytes()
    for filename in DELIVERABLE_FILES:
        assert (DELIVERABLE_DIR / filename).is_file(), filename

    delivered_doc = json.loads((DELIVERABLE_DIR / "semantic_model.v2.json").read_text(encoding="utf-8"))
    delivered_mapping = json.loads((DELIVERABLE_DIR / "evidence_mapping.json").read_text(encoding="utf-8"))
    delivered_report = json.loads((DELIVERABLE_DIR / "validation_report.json").read_text(encoding="utf-8"))
    assert delivered_report["summary"]["status"] == "passed"
    fresh_report = _validate(delivered_doc, delivered_mapping)
    assert fresh_report["summary"]["status"] == "passed"
    assert delivered_report == fresh_report
    assert delivered_doc["schema"] == "rom-inspector-semantic-model/2"
    assert delivered_doc["schema_version"] == "2.0.0"
    assert delivered_doc["reconstruction_obligations"][0]["verification_status"] == "not_run"
    assert delivered_doc["reconstruction_obligations"][0]["claim_id"] == "CL10"


def test_chr_accounting_and_capture_artifact(migration_bundle):
    capture = REPO_ROOT / "output" / "analysis-run-v2" / "traces" / "chr_pattern_frame_0960.bin"
    assert capture.stat().st_size == 8192
    assert hashlib.sha256(capture.read_bytes()).hexdigest() == (
        "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"
    )
    rom = REPO_ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
    prg = REPO_ROOT / "output" / "analysis-run-v2" / "ghidra" / "extracted" / "fantastic_adventures_of_dizzy_the_usa_al.prg"
    assert hashlib.sha256(rom.read_bytes()).hexdigest() == migration_bundle["v1"]["target_rom"]["file_sha256"]
    assert hashlib.sha256(prg.read_bytes()).hexdigest() == migration_bundle["v1"]["target_rom"]["prg_sha256"]

    # Block table §3.2: 14 distinct covered blocks (DE1C(6) overwrites DE1C(4) at the same range).
    # Room list 4 uses the arithmetic-corrected end $0C8F (416 bytes from $0AF0), recorded in OBL-0001 limits.
    covered_ranges = [
        (0x1D20, 0x1FFF), (0x0000, 0x07EF), (0x0820, 0x0A8F), (0x0CF0, 0x0D6F),
        (0x1000, 0x1CFF), (0x0CF0, 0x0D2F), (0x0D30, 0x0D6F), (0x0AF0, 0x0C8F),
        (0x0800, 0x081F), (0x0D70, 0x0DAF), (0x0DB0, 0x0DEF), (0x0DF0, 0x0E2F),
        (0x0E30, 0x0E6F), (0x0E70, 0x0EAF),
    ]
    covered_offsets = set()
    for start, end in covered_ranges:
        covered_offsets.update(range(start, end + 1))
    assert len(covered_offsets) == 7616
    uncovered_ranges = [
        (0x07F0, 0x07FF), (0x0A90, 0x0AEF), (0x0C90, 0x0CEF),
        (0x0EB0, 0x0FFF), (0x1D00, 0x1D1F),
    ]
    uncovered_offsets = set()
    for start, end in uncovered_ranges:
        uncovered_offsets.update(range(start, end + 1))
    assert len(uncovered_offsets) == 576
    assert covered_offsets.isdisjoint(uncovered_offsets)
    assert covered_offsets | uncovered_offsets == set(range(8192))

    obligation = migration_bundle["doc"]["reconstruction_obligations"][0]
    expected = obligation["expected_result"]
    assert expected["expected_capture_size_bytes"] == 8192
    assert expected["expected_covered_bytes"] == 7616
    assert expected["expected_uncovered_bytes"] == 576
    assert expected["expected_mismatches"] == 0
    assert expected["expected_covered_byte_matches"] == 7616
    assert expected["expected_uncovered_ranges"] == [
        "$07F0-$07FF", "$0A90-$0AEF", "$0C90-$0CEF", "$0EB0-$0FFF", "$1D00-$1D1F",
    ]
