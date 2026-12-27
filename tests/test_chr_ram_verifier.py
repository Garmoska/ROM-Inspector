"""Tests for the independent CHR-RAM reconstruction verifier (OBL-0001)."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from rom_inspector import chr_ram_verifier as cv
from rom_inspector import semantic_model_v2 as sm

REPO_ROOT = Path(__file__).resolve().parents[1]
V2_MODEL_PATH = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "semantic_model.v2.json"
V2_MAPPING_PATH = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "evidence_mapping.json"
V2_SCHEMA_PATH = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "semantic_model.v2.schema.json"
VERIFICATION_DIR = REPO_ROOT / "output" / "semantic-model-v2" / "phase-5" / "verification"
ROM_PATH = REPO_ROOT / "input" / "Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
PRG_PATH = REPO_ROOT / "output" / "analysis-run-v2" / "ghidra" / "extracted" / "fantastic_adventures_of_dizzy_the_usa_al.prg"
CAPTURE_PATH = REPO_ROOT / "output" / "analysis-run-v2" / "traces" / "chr_pattern_frame_0960.bin"
ORIGINAL_V2_SHA256 = "caf1aae64e5ae906dfb0bffd6ef13b47e532f98428a64cd3e5eaf91cc448bf28"
EXPECTED_RESULT_FILES = (
    "verification_result.json",
    "verification_report.md",
    "reconstructed_chr_ram.bin",
    "block_results.json",
    "coverage_report.json",
    "verification_evidence.json",
    "semantic_model.v2.verified.json",
    "semantic_model.v2.verified.schema.json",
)


def _load_models() -> tuple[dict, dict]:
    model = json.loads(V2_MODEL_PATH.read_text(encoding="utf-8"))
    mapping = json.loads(V2_MAPPING_PATH.read_text(encoding="utf-8"))
    return model, mapping


@pytest.fixture(scope="module")
def model_pair() -> tuple[dict, dict]:
    return _load_models()


@pytest.fixture(scope="module")
def real_outcome(model_pair):
    model, mapping = model_pair
    before = V2_MODEL_PATH.read_bytes()
    outcome = cv.execute_verification(
        model, "OBL-0001", repo_root=REPO_ROOT, original_mapping=mapping
    )
    assert V2_MODEL_PATH.read_bytes() == before
    return outcome


def _synthetic_prg() -> bytearray:
    return bytearray(16 * 0x4000)


def _write_prg(prg: bytearray, bank: int, cpu: int, data: bytes) -> None:
    if bank == 15:
        offset = 0x3C000 + (cpu - 0xC000)
    else:
        offset = bank * 0x4000 + (cpu - 0x8000)
    prg[offset:offset + len(data)] = data


def _spec(
    block_id: str,
    *,
    bank: int = 0,
    cpu: int = 0x8000,
    tiles: int = 1,
    dest: int = 0,
    order: int = 1,
) -> cv.BlockSpec:
    return cv.BlockSpec(
        block_id=block_id,
        loader="test",
        source_kind="test",
        provenance="test",
        call_context="test",
        runtime_note="test",
        source_bank=bank,
        source_cpu_start=cpu,
        tile_count=tiles,
        destination_ppu_start=dest,
        schedule_order=order,
    )


# ---------------------------------------------------------------- ROM / hashes

def test_parse_nes2_rom_valid_and_extracts_prg():
    prg_bank = bytes((index % 256 for index in range(0x4000)))
    header = bytearray(16)
    header[:4] = b"NES\x1a"
    header[4] = 1  # PRG banks
    header[5] = 0  # CHR ROM 0 (CHR-RAM)
    header[6] = 0x71  # mapper low nibble 7, vertical mirroring
    header[7] = 0x48  # mapper high nibble 4, NES 2.0 bits
    info = cv.parse_nes2_rom(bytes(header) + prg_bank)
    assert info.mapper == 71
    assert info.submapper == 0
    assert info.prg_banks == 1
    assert info.prg_size_bytes == 0x4000
    assert info.prg_bytes == prg_bank


def test_parse_nes2_rom_invalid_headers():
    with pytest.raises(cv.VerificationInputError):
        cv.parse_nes2_rom(b"BAD!")
    header = bytearray(16)
    header[:4] = b"NES\x1a"
    header[4] = 1
    header[7] = 0x40  # not NES 2.0
    with pytest.raises(cv.VerificationInputError):
        cv.parse_nes2_rom(bytes(header) + bytes(0x4000))


def test_valid_and_invalid_hash_validation(tmp_path):
    data = b"synthetic-artifact-bytes"
    digest = hashlib.sha256(data).hexdigest()
    path = tmp_path / "artifact.bin"
    path.write_bytes(data)
    required = {"evidence_id": "EVD-TEST", "legacy_evidence_id": "EV01", "reference": "artifact.bin", "required_sha256": digest}
    raw, info = cv._read_input_artifact(
        role="test_artifact", required_input=required, path=path, expected_role_key="rom"
    )
    assert raw == data
    assert info["valid"] is True
    assert info["actual_sha256"] == digest

    bad_required = dict(required, required_sha256="0" * 64)
    with pytest.raises(cv.VerificationInputError, match="SHA-256 mismatch"):
        cv._read_input_artifact(
            role="test_artifact", required_input=bad_required, path=path, expected_role_key="rom"
        )


def test_invalid_rom_hash_full_execution_blocked(model_pair, tmp_path):
    model, mapping = model_pair
    bad_rom = tmp_path / "bad.nes"
    bad_rom.write_bytes(b"not the expected ROM")
    outcome = cv.execute_verification(
        model, "OBL-0001", repo_root=REPO_ROOT, rom_path=bad_rom, original_mapping=mapping
    )
    assert outcome["status"] == "blocked"
    assert any("SHA-256 mismatch" in error for error in outcome["errors"])
    assert outcome["updated_model"] is None
    assert outcome["verification_evidence"] is None


# ------------------------------------------------------------ capture validation

def test_valid_capture_hash_and_size():
    capture = bytes(8192)
    info = cv.validate_capture_artifact(capture, hashlib.sha256(capture).hexdigest())
    assert info["valid"] is True
    assert info["size_bytes"] == 8192


def test_invalid_capture_hash():
    capture = bytes(8192)
    with pytest.raises(cv.VerificationInputError, match="SHA-256 mismatch"):
        cv.validate_capture_artifact(capture, "f" * 64)


def test_invalid_capture_size():
    capture = bytes(8191)
    with pytest.raises(cv.VerificationInputError, match="capture size"):
        cv.validate_capture_artifact(capture, hashlib.sha256(capture).hexdigest())
    with pytest.raises(cv.VerificationInputError, match="capture size"):
        cv.validate_capture_artifact(bytes(8193), hashlib.sha256(bytes(8193)).hexdigest())


# ------------------------------------------------------------- decoder / blocks

def test_debf_valid_block_decoding_synthetic():
    # ctrl 0x00: literal_count=1, repeat_count=0 -> 1 literal repeated until 16 bytes.
    # ctrl 0x0F: literal_count=1, repeat_count=15 -> 1 literal + 15 repeats.
    stream = bytes([0x00, 0x7E, 0x0F, 0xAB])
    decoded, end_offset = cv.debf_decode_bank(stream, 0, 2)
    assert decoded == bytes([0x7E]) * 16 + bytes([0xAB]) * 16
    assert end_offset == 4


def test_debf_multi_literal_and_early_repeat_completion_synthetic():
    # ctrl 0x20: literal_count=3, repeat_count=0 -> literals 0x11,0x22,0x33 then
    # repeat the last literal until the tile fills (13 more bytes).
    stream = bytes([0x20, 0x11, 0x22, 0x33])
    decoded, end_offset = cv.debf_decode_bank(stream, 0, 1)
    assert decoded == bytes([0x11, 0x22, 0x33]) + bytes([0x33]) * 13
    assert end_offset == 4


def test_valid_block_decoding_with_address_formula_synthetic():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8010, bytes([0x0F, 0x5A]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    spec = _spec("synthetic", bank=0, cpu=0x8010, tiles=1, dest=cv.ppu_address(0, 0x00))
    block = cv.decode_block(prg, spec)
    assert block["decoded"] == bytes([0x5A]) * 16
    assert block["source_cpu_start"] == 0x8010
    assert block["source_cpu_end"] == 0x8011
    assert block["source_bytes_consumed"] == 2
    assert block["source_prg_offset_start"] == 0x10
    assert block["source_prg_offset_end"] == 0x11
    assert block["destination_start"] == 0
    assert block["destination_end"] == 15
    assert cv.ppu_address(1, 0xD2) == 0x1D20
    assert cv.ppu_address(0, 0xAF) == 0x0AF0


def test_invalid_source_range_rejected():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0xBFFF, bytes([0x00]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    out_of_window = _spec("bad-start", bank=0, cpu=0x7000, tiles=1)
    with pytest.raises(cv.SpecificationError, match="outside bank"):
        cv.decode_block(prg, out_of_window)
    # Starts inside bank but the tile needs a literal byte past the bank window.
    truncated = _spec("bad-stream", bank=0, cpu=0xBFFF, tiles=1)
    with pytest.raises(cv.DecodeError, match="outside bank length"):
        cv.decode_block(prg, truncated)


def test_invalid_destination_range_rejected():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8000, bytes([0x00, 0xAA]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    negative = _spec("bad-dest-negative", bank=0, cpu=0x8000, tiles=1, dest=-1)
    with pytest.raises(cv.SpecificationError, match="overflows CHR-RAM"):
        cv.decode_block(prg, negative)
    outside = _spec("bad-dest-outside", bank=0, cpu=0x8000, tiles=1, dest=0x2000)
    with pytest.raises(cv.SpecificationError, match="overflows CHR-RAM"):
        cv.decode_block(prg, outside)


def test_destination_overflow_rejected():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8000, bytes([0x00, 0xAA, 0x00, 0xBB]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    # Two tiles = 32 bytes starting at $1FF0 would end at $200F.
    overflow = _spec("overflow", bank=0, cpu=0x8000, tiles=2, dest=0x1FF0)
    with pytest.raises(cv.SpecificationError, match="overflows CHR-RAM"):
        cv.decode_block(prg, overflow)


def test_overlapping_blocks_and_overwrite_ordering_synthetic():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8000, bytes([0x00, 0xAA]))
    _write_prg(prg_bytes, 0, 0x8010, bytes([0x00, 0xBB]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    first = cv.decode_block(prg, _spec("first", bank=0, cpu=0x8000, tiles=1, dest=0x0000, order=1))
    second = cv.decode_block(prg, _spec("second", bank=0, cpu=0x8010, tiles=1, dest=0x0000, order=2))
    capture = bytes(8192)
    applied = cv.apply_schedule([first, second], capture)
    assert applied["reconstructed_bytes"][:16] == bytes([0xBB]) * 16
    assert applied["overlaps"] == [{
        "earlier_block_id": "first",
        "earlier_order": 1,
        "later_block_id": "second",
        "later_order": 2,
        "overlap_start": "$0000",
        "overlap_end": "$000F",
        "overlap_range": "$0000-$000F",
        "bytes": 16,
        "matching_bytes": 0,
        "mismatching_bytes": 16,
        "byte_content_equal": False,
    }]
    results = {block["result"]["id"]: block["result"] for block in applied["decoded_blocks"]}
    assert results["first"]["final_writer_bytes"] == 0
    assert results["first"]["overwritten_bytes"] == 16
    assert results["first"]["overwritten_by"][0]["block_id"] == "second"
    assert results["second"]["final_writer_bytes"] == 16
    assert applied["accounting"]["bytes_written_total"] == 32
    assert applied["accounting"]["covered_bytes"] == 16
    assert applied["accounting"]["overwritten_occurrences"] == 16
    assert applied["accounting"]["uncovered_bytes"] == 8176
    # Reverse order changes final ownership/bytes.
    first_late = cv.decode_block(prg, _spec("first", bank=0, cpu=0x8000, tiles=1, dest=0x0000, order=2))
    second_early = cv.decode_block(prg, _spec("second", bank=0, cpu=0x8010, tiles=1, dest=0x0000, order=1))
    applied_reverse = cv.apply_schedule([first_late, second_early], bytes(8192))
    assert applied_reverse["reconstructed_bytes"][:16] == bytes([0xAA]) * 16
    assert applied_reverse["accounting"]["overwritten_occurrences"] == 16


def test_exact_coverage_and_uncovered_ranges_calculated_synthetic():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8000, bytes([0x00, 0xAA]))
    _write_prg(prg_bytes, 0, 0x8010, bytes([0x00, 0xBB]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    first = cv.decode_block(prg, _spec("first", bank=0, cpu=0x8000, tiles=1, dest=0x0000, order=1))
    second = cv.decode_block(prg, _spec("second", bank=0, cpu=0x8010, tiles=1, dest=0x0020, order=2))
    applied = cv.apply_schedule([first, second], bytes(8192))
    assert cv.range_strings(applied["covered_offsets"]) == ["$0000-$000F", "$0020-$002F"]
    assert cv.range_strings(applied["uncovered_offsets"]) == ["$0010-$001F", "$0030-$1FFF"]
    assert applied["accounting"]["covered_bytes"] == 32
    assert applied["accounting"]["uncovered_bytes"] == 8160
    assert applied["accounting"]["checks"]["covered_plus_uncovered_equals_chr_ram_size"] is True
    assert applied["accounting"]["checks"]["covered_range_sizes_sum"] is True
    assert applied["accounting"]["checks"]["uncovered_range_sizes_sum"] is True


def test_injected_mismatch_detected_synthetic():
    prg_bytes = _synthetic_prg()
    _write_prg(prg_bytes, 0, 0x8000, bytes([0x00, 0xAA]))
    prg = cv.BankedPrg(bytes(prg_bytes))
    block = cv.decode_block(prg, _spec("blk", bank=0, cpu=0x8000, tiles=1, dest=0x0100, order=1))
    capture = bytearray(8192)
    capture[0x0100:0x0110] = bytes([0xAA]) * 16
    capture[0x0105] ^= 0xFF  # inject one differing captured byte
    applied = cv.apply_schedule([block], bytes(capture))
    comparison = applied["final_comparison"]
    assert comparison["mismatch_count"] == 1
    assert comparison["mismatching_bytes"] == 1
    assert comparison["matching_bytes"] == 15
    assert comparison["mismatches"][0]["offset"] == 0x0105
    assert comparison["mismatches"][0]["capture"] == (0xAA ^ 0xFF)
    assert comparison["mismatches"][0]["reconstructed"] == 0xAA


# ---------------------------------------------------------- real end-to-end

def test_real_chr_ram_verification_passes(real_outcome):
    assert real_outcome["status"] == "passed"
    assert real_outcome["errors"] == []
    result = real_outcome["result"]
    assert result["status"] == "passed"
    assert all(item["status"] == "passed" for item in result["acceptance_criteria"])
    assert result["inputs"][0]["actual_sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    assert result["extracted_prg"]["sha256"] == "63db32ac17243a4248064e045aeef1d79a0cc124fc1d8dd56b33342893c23d0f"
    assert result["capture"]["sha256"] == "8e4136ec98bcd4eb650fd4681935454877f655147882dfeaf5bb82809bd2d226"
    recon = result["reconstruction"]
    assert recon["chr_ram_size_bytes"] == 8192
    assert recon["block_count"] == 15
    assert recon["bytes_written_total"] == 7776
    assert recon["covered_bytes"] == 7616
    assert recon["uncovered_bytes"] == 576
    assert recon["overwritten_occurrences"] == 160
    assert recon["overwritten_unique_offsets"] == 160
    assert recon["final_writer_block_count"] == 13
    assert recon["matching_blocks"] == 14
    assert recon["mismatching_blocks"] == 1
    assert recon["mismatching_block_ids"] == ["DE1C(6)"]
    assert recon["comparison"]["covered_bytes_compared"] == 7616
    assert recon["comparison"]["matching_bytes"] == 7616
    assert recon["comparison"]["mismatch_count"] == 0
    assert recon["covered_range_strings"] == [
        "$0000-$07EF", "$0800-$0A8F", "$0AF0-$0C8F", "$0CF0-$0EAF",
        "$1000-$1CFF", "$1D20-$1FFF",
    ]
    assert recon["uncovered_range_strings"] == [
        "$07F0-$07FF", "$0A90-$0AEF", "$0C90-$0CEF", "$0EB0-$0FFF", "$1D00-$1D1F",
    ]
    assert len(real_outcome["reconstructed_bytes"]) == 8192
    assert hashlib.sha256(real_outcome["reconstructed_bytes"]).hexdigest() == recon["reconstructed_sha256"]
    capture = CAPTURE_PATH.read_bytes()
    differing = [
        index for index, value in enumerate(real_outcome["reconstructed_bytes"])
        if value != capture[index]
    ]
    # Only the uncovered transition-font region ($1D00-$1D1F) can differ.
    assert differing and all(0x1D00 <= offset <= 0x1D1F for offset in differing)
    assert len(differing) == 24

    ua = recon["uncovered_capture_analysis"]
    assert ua["zero_bytes_in_uncovered"] == 552
    assert ua["nonzero_bytes_in_uncovered"] == 24
    assert ua["zero_range_bytes_total"] == 544
    assert ua["transition_font_region_bytes"] == 32
    assert [item["range"] for item in ua["all_zero_ranges"]] == [
        "$07F0-$07FF", "$0A90-$0AEF", "$0C90-$0CEF", "$0EB0-$0FFF",
    ]


def test_real_block_results_and_discrepancies(real_outcome):
    blocks = real_outcome["block_results"]["blocks"]
    assert len(blocks) == 15
    by_id = {block["id"]: block for block in blocks}
    assert by_id["DE1C(6)"]["source_bank"] == 1
    assert by_id["DE1C(6)"]["source_cpu_start"] == "$9578"
    assert by_id["DE1C(6)"]["matching_capture_bytes"] == 0
    assert by_id["DE1C(6)"]["final_writer_bytes"] == 0
    assert by_id["DE1C(4)"]["final_writer_bytes"] == 32
    assert by_id["DE1C(4)"]["matching_capture_bytes"] == 32
    assert by_id["DE1C(3)"]["matching_capture_bytes"] == 128
    assert by_id["DE1C(3)"]["final_writer_bytes"] == 0
    assert by_id["Room list 4"]["destination_ppu_end"] == "$0C8F"
    assert by_id["Room list 4"]["decoded_bytes"] == 416
    assert len(real_outcome["block_results"]["excluded_documented_blocks"]) == 2
    excluded = {block["id"]: block for block in real_outcome["block_results"]["excluded_documented_blocks"]}
    assert excluded["DE1C(7)"]["overwritten_by_primary_schedule_blocks"] == ["DE1C(0)"]
    assert excluded["DE1C(8)"]["overwritten_by_primary_schedule_blocks"] == ["DE1C(1)"]
    assert excluded["DE1C(8)"]["decoded_tiles_hex"] == ["80" * 16, "ff" * 16]

    topics = {item["id"] for item in real_outcome["result"]["discrepancies"]}
    assert {
        "DISC-ROOM-LIST-4-END", "DISC-BLOCK-COUNT", "DISC-OVERWRITTEN-DE1C-6",
        "DISC-BYTE-ACCOUNTING", "DISC-TRANSITION-BLOCKS", "DISC-DE1C-8-CONTENT",
    }.issubset(topics)


def test_injected_mismatch_full_pipeline_fails_without_changing_cl10(model_pair, tmp_path):
    model, mapping = model_pair
    original_capture = CAPTURE_PATH.read_bytes()
    modified_capture = bytearray(original_capture)
    modified_capture[0x0000] ^= 0xFF  # covered offset owned by DE1C(1)
    old_sha = hashlib.sha256(original_capture).hexdigest()
    new_sha = hashlib.sha256(bytes(modified_capture)).hexdigest()
    capture_file = tmp_path / "chr_modified.bin"
    capture_file.write_bytes(bytes(modified_capture))

    modified_model = copy.deepcopy(model)
    obligation = modified_model["reconstruction_obligations"][0]
    for item in obligation["required_inputs"]:
        if item.get("legacy_evidence_id") == "EV13":
            item["required_sha256"] = new_sha
    ev13 = next(
        record for record in modified_model["evidence"]["records"]
        if record["legacy_ids"] == ["EV13"]
    )
    raw_text = ev13["source_artifacts"]["hash_declaration_text"].replace(old_sha, new_sha)
    ev13["source_artifacts"]["hash_declaration_text"] = raw_text
    ev13["legacy_v1"]["sha256"] = raw_text
    ev13["source_artifacts"]["hash_declarations"] = cv.sm.parse_hash_declarations(raw_text)

    outcome = cv.execute_verification(
        modified_model, "OBL-0001", repo_root=REPO_ROOT,
        capture_path=capture_file, original_mapping=None,
    )
    assert outcome["status"] == "failed"
    result = outcome["result"]
    assert result["status"] == "failed"
    comparison = result["reconstruction"]["comparison"]
    assert comparison["mismatch_count"] == 1
    assert comparison["mismatches"][0]["offset"] == 0
    assert any(item["id"] == "AC-3" and item["status"] == "failed" for item in result["acceptance_criteria"])
    updated_obligation = outcome["updated_model"]["reconstruction_obligations"][0]
    assert updated_obligation["verification_status"] == "failed"
    assert outcome["verification_evidence"]["claim_confidence"]["before"] == "OBSERVED"
    assert outcome["verification_evidence"]["claim_confidence"]["after"] == "OBSERVED"
    assert outcome["verification_evidence"]["claim_confidence"]["changed"] is False
    assert outcome["verified_model_validation"]["status"] == "passed"


# --------------------------------------------------------- evidence / model update

def test_evidence_creation_and_obligation_update(real_outcome, model_pair):
    original, _ = model_pair
    result = real_outcome["result"]
    wrapper = real_outcome["verification_evidence"]
    record = wrapper["evidence_record"]
    assert record["id"] == "EVD-0023"
    assert record["kind"] == "verification_execution"
    assert record["source_class"] == "verification_execution"
    assert record["legacy_ids"] == []
    assert record["legacy_v1"] is None
    assert record["producer"]["tool"] == cv.VERIFIER_IDENTITY
    assert record["producer"]["version"] == cv.VERIFIER_VERSION
    assert record["producer"]["origin"] == "recorded_in_source"
    assert record["operation"]["origin"] == "recorded_in_source"
    assert "OBL-0001" in record["operation"]["parameters"]
    assert record["rom_context"]["rom_sha256"] == original["target_rom"]["file_sha256"]
    assert record["confidence"] == "OBSERVED"
    assert record["confidence_origin"] == "recorded_in_source"
    assert record["authority_assessment"]["status"] == "unclassified"
    assert record["coverage"]["completeness"] == "partial"
    assert record["coverage"]["covered_ranges"] == result["reconstruction"]["covered_range_strings"]
    assert record["coverage"]["uncovered_ranges"] == result["reconstruction"]["uncovered_range_strings"]
    assert record["missing_metadata"] == []
    detail = record["verification_execution"]
    assert detail["operation"] == cv.VERIFIER_OPERATION
    assert detail["obligation_id"] == "OBL-0001"
    assert detail["claim_id"] == "CL10"
    assert [item["role"] for item in detail["input_hashes"]] == ["rom", "prg", "capture"]
    assert all(item["valid"] for item in detail["input_hashes"])
    assert detail["result_summary"]["status"] == "passed"
    assert detail["result_summary"]["covered_bytes"] == 7616
    assert detail["result_summary"]["covered_byte_mismatches"] == 0
    assert detail["output_hashes"][0]["sha256"] == result["reconstruction"]["reconstructed_sha256"]

    updated = real_outcome["updated_model"]
    obligation = updated["reconstruction_obligations"][0]
    original_obligation = original["reconstruction_obligations"][0]
    assert original_obligation["verification_status"] == "not_run"
    assert obligation["verification_status"] == "passed"
    assert obligation["verification_status_origin"] == "recorded_in_source"
    assert obligation["verifier"] == {
        "identity": cv.VERIFIER_IDENTITY,
        "version": cv.VERIFIER_VERSION,
        "origin": "recorded_in_source",
    }
    assert obligation["produced_evidence_ids"] == ["EVD-0023"]
    assert obligation["actual_result"]["status"] == "passed"
    assert obligation["actual_result"]["covered_bytes"] == 7616
    assert obligation["actual_result"]["covered_byte_mismatches"] == 0
    assert obligation["actual_result"]["reconstructed_sha256"] == result["reconstruction"]["reconstructed_sha256"]
    assert obligation["claim_id"] == "CL10"
    assert obligation["expected_result"] == original_obligation["expected_result"]
    assert obligation["required_inputs"] == original_obligation["required_inputs"]
    assert obligation["acceptance_criteria"] == original_obligation["acceptance_criteria"]
    # Source inconsistencies remain recorded.
    assert any("Room-list-4" in item for item in obligation["limitations"])


def test_cl10_confidence_and_unrelated_model_content_preserved(real_outcome, model_pair):
    original, _ = model_pair
    updated = real_outcome["updated_model"]
    claim_before = next(item for item in original["claims"] if item["id"] == "CL10")
    claim_after = next(item for item in updated["claims"] if item["id"] == "CL10")
    assert claim_before["confidence"] == "OBSERVED"
    assert claim_after == claim_before
    assert updated["claims"] == original["claims"]
    for key in original:
        if key in ("evidence", "reconstruction_obligations"):
            continue
        assert updated[key] == original[key], f"top-level section changed: {key}"
    assert updated["evidence"]["records"][:-1] == original["evidence"]["records"]
    assert updated["evidence"]["records"][-1]["id"] == "EVD-0023"
    assert updated["evidence"]["relationships"] == original["evidence"]["relationships"]
    assert real_outcome["verification_evidence"]["claim_confidence"] == {
        "claim_id": "CL10", "before": "OBSERVED", "after": "OBSERVED", "changed": False,
    }


def test_updated_model_schema_validation(real_outcome, model_pair):
    original, mapping = model_pair
    updated = real_outcome["updated_model"]
    validation = real_outcome["verified_model_validation"]
    assert validation["status"] == "passed"
    assert validation["schema_valid"] is True
    assert validation["semantic_valid"] is True
    assert validation["original_model_validation_status"] == "passed"
    schema = cv.build_verified_schema()
    assert list(Draft202012Validator(schema).iter_errors(updated)) == []
    # Original model still validates against the original (unmodified) schema + mapping.
    report = sm.build_validation_report(original, schema=sm.load_schema(), mapping=mapping)
    assert report["summary"]["status"] == "passed"
    # The verified model has 23 evidence records, the original 22; native record is valid.
    assert len(updated["evidence"]["records"]) == 23
    native = updated["evidence"]["records"][-1]
    assert native["kind"] == "verification_execution"
    assert native["verification_execution"]["obligation_id"] == "OBL-0001"


def test_original_v2_model_and_outputs_unchanged(real_outcome):
    assert hashlib.sha256(V2_MODEL_PATH.read_bytes()).hexdigest() == ORIGINAL_V2_SHA256
    assert V2_SCHEMA_PATH.read_bytes() == sm.SCHEMA_PATH.read_bytes()
    # Deliverable output directory contains the original model unchanged and the new
    # verified model separately.
    assert (VERIFICATION_DIR / "semantic_model.v2.verified.json").is_file()
    verified = json.loads((VERIFICATION_DIR / "semantic_model.v2.verified.json").read_text(encoding="utf-8"))
    assert len(verified["evidence"]["records"]) == 23
    assert verified["reconstruction_obligations"][0]["verification_status"] == "passed"


# ------------------------------------------------------------------ CLI / files

def test_deterministic_cli_outputs(tmp_path):
    before = V2_MODEL_PATH.read_bytes()
    out1 = tmp_path / "run-a"
    out2 = tmp_path / "run-b"
    for out in (out1, out2):
        code = cv.verify_cli(V2_MODEL_PATH, "OBL-0001", out, repo_root=REPO_ROOT)
        assert code == 0
    assert V2_MODEL_PATH.read_bytes() == before
    for filename in EXPECTED_RESULT_FILES:
        left = (out1 / filename).read_bytes()
        right = (out2 / filename).read_bytes()
        assert left == right, f"{filename} differs between independent runs"
        assert b"\r\n" not in left, f"{filename} must use LF"
        assert str(out1).encode() not in left
        assert str(out2).encode() not in left
        assert str(REPO_ROOT).encode() not in left
        assert REPO_ROOT.as_posix().encode() not in left
        delivered = (VERIFICATION_DIR / filename).read_bytes()
        assert left == delivered, f"delivered {filename} differs from fresh verifier output"
    result = json.loads((out1 / "verification_result.json").read_text(encoding="utf-8"))
    assert result["status"] == "passed"
    assert result["deterministic"] is True


def test_cli_verify_command_subprocess(tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = tmp_path / "cli-out"
    proc = subprocess.run(
        [
            sys.executable, "-m", "rom_inspector.chr_ram_verifier", "verify",
            "--model", "output/semantic-model-v2/phase-5/semantic_model.v2.json",
            "--obligation", "OBL-0001",
            "--output-dir", str(out),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "OBL-0001: passed" in proc.stdout
    for filename in EXPECTED_RESULT_FILES:
        assert (out / filename).is_file(), filename

    # Blocked run returns exit code 2 and writes a blocked result/report.
    bad_model = json.loads(V2_MODEL_PATH.read_text(encoding="utf-8"))
    bad_model["reconstruction_obligations"][0]["required_inputs"][0]["required_sha256"] = "0" * 64
    bad_path = tmp_path / "bad_model.json"
    bad_path.write_text(json.dumps(bad_model), encoding="utf-8")
    blocked_out = tmp_path / "blocked-out"
    proc2 = subprocess.run(
        [
            sys.executable, "-m", "rom_inspector.chr_ram_verifier", "verify",
            "--model", str(bad_path),
            "--obligation", "OBL-0001",
            "--output-dir", str(blocked_out),
            "--repo-root", str(REPO_ROOT),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 2, proc2.stderr
    blocked_result = json.loads((blocked_out / "verification_result.json").read_text(encoding="utf-8"))
    assert blocked_result["status"] == "blocked"
    assert not (blocked_out / "semantic_model.v2.verified.json").exists()
    assert not (blocked_out / "verification_evidence.json").exists()


def test_delivered_verification_artifacts_exist_and_match(real_outcome):
    for filename in EXPECTED_RESULT_FILES:
        assert (VERIFICATION_DIR / filename).is_file(), filename
    result = json.loads((VERIFICATION_DIR / "verification_result.json").read_text(encoding="utf-8"))
    assert result["status"] == "passed"
    evidence = json.loads((VERIFICATION_DIR / "verification_evidence.json").read_text(encoding="utf-8"))
    assert evidence["evidence_record"]["id"] == "EVD-0023"
    verified = json.loads((VERIFICATION_DIR / "semantic_model.v2.verified.json").read_text(encoding="utf-8"))
    assert verified["reconstruction_obligations"][0]["verification_status"] == "passed"
    assert verified["claims"] == real_outcome["updated_model"]["claims"]
