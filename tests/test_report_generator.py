from __future__ import annotations

import json

from rom_inspector.binary_analyzer import analyze_binary
from rom_inspector.code_analyzer import analyze_code
from rom_inspector.graphics_analyzer import analyze_graphics
from rom_inspector.report_generator import generate_report, load_side_artifacts, write_report
from rom_inspector.rom_parser import parse_rom

REQUIRED_HEADINGS = [
    "## 1. Executive Summary",
    "## 2. ROM Metadata",
    "## 3. Binary Structure",
    "## 4. Graphics Analysis",
    "## 5. Static Code Analysis",
    "## 6. Ghidra and Ghidra MCP Experiment",
    "## 7. Dynamic Analysis",
    "## 8. Preliminary Gameplay Findings",
    "## 9. Toolchain Assessment",
    "## 10. Reconstruction Feasibility Assessment",
    "## 11. Recommended Next Steps",
    "## 12. Technical Limitations and Open Questions",
]


def _build_results(rom_path, run_dir, *, graphics=True):
    rom = parse_rom(rom_path)
    binary = analyze_binary(rom)
    code = analyze_code(rom, binary, run_dir)
    results = {
        "run": {
            "tool": "rom-inspector",
            "tool_version": "0.1.0",
            "started_at": "2026-01-01T00:00:00+00:00",
            "finished_at": "2026-01-01T00:00:05+00:00",
            "command_line": "python -m rom_inspector analyze --rom test.nes --output out",
            "python_version": "3.13.0",
            "python_executable": "python",
            "platform": "Windows-test",
            "rom_path": str(rom_path),
            "output_dir_path": str(run_dir),
            "rom_sha256_before": rom.file_sha256,
            "rom_sha256_after": rom.file_sha256,
            "rom_hash_unchanged": True,
        },
        "rom": rom.to_dict(),
        "binary": binary,
        "code": code,
        "graphics": analyze_graphics(rom, run_dir) if graphics else None,
        "ghidra": None,
        "emulator": None,
        "mcp_experiment": None,
        "gameplay_findings": None,
        "stage_status": {
            "rom_identification": {"status": "ok", "reason": ""},
            "binary_structure": {"status": "ok", "reason": ""},
            "code_analysis": {"status": "ok", "reason": ""},
            "graphics": {"status": "ok" if graphics else "skipped", "reason": "" if graphics else "not requested"},
            "ghidra": {"status": "skipped", "reason": "not requested (pass --static)"},
            "emulator": {"status": "skipped", "reason": "not requested (pass --emulator)"},
        },
    }
    return results


def test_report_contains_all_sections(synthetic_code_rom, tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    results = _build_results(synthetic_code_rom, run_dir)
    report = generate_report(results)
    for heading in REQUIRED_HEADINGS:
        assert heading in report, heading
    # Feasibility table rows
    for area in ["ROM structure", "Code analysis", "Graphics extraction", "Audio extraction", "Level reconstruction",
                 "Gameplay mechanics", "Runtime behavior", "Ghidra MCP integration", "AI-assisted interpretation"]:
        assert f"| {area} |" in report
    # Toolchain categories
    for category in ["already installed", "successfully used", "inspected but not used", "unavailable", "Operations that failed"]:
        assert category.lower() in report.lower()
    # Classifications vocabulary present
    assert "Confirmed" in report
    # CHR-RAM note present
    assert "CHR-RAM" in report
    # skipped stage reasons appear
    assert "not requested (pass --static)" in report
    assert "not requested (pass --emulator)" in report


def test_report_mentions_header_and_checksum(synthetic_code_rom, tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    results = _build_results(synthetic_code_rom, run_dir)
    report = generate_report(results)
    assert results["rom"]["file_sha256"] in report
    assert "NES 2.0" in report
    assert "Codemasters" in report
    assert "$C000" in report


def test_write_report_creates_files(synthetic_code_rom, tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    results = _build_results(synthetic_code_rom, run_dir)
    path = write_report(results, run_dir)
    assert path.is_file() and path.name == "ROM_ANALYSIS_REPORT.md"
    metadata_path = run_dir / "metadata.json"
    assert metadata_path.is_file()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["rom"]["header"]["mapper"] == 71
    assert metadata["run"]["rom_hash_unchanged"] is True


def test_side_artifacts_are_loaded_and_rendered(synthetic_code_rom, tmp_path):
    run_dir = tmp_path / "run"
    (run_dir / "ghidra").mkdir(parents=True)
    mcp_doc = {
        "performed_at": "2026-01-01T00:00:00+00:00",
        "backend": {"mode": "headless", "program": "test.bin"},
        "tools_exposed": ["get_program_info", "list_functions"],
        "capability_matrix": [
            {"capability": "Program info", "mcp_tool": "mcp__ghidra__get_program_info", "result": "success", "evidence": "returned JSON"}
        ],
        "experiment_steps": [
            {"step": "Query program", "tool": "mcp__ghidra__get_program_info", "result": "success", "excerpt": "language 6502"}
        ],
        "observations": ["Observed 6502 language"],
        "verdict": "MCP works for read queries.",
    }
    (run_dir / "ghidra" / "mcp_experiment.json").write_text(json.dumps(mcp_doc), encoding="utf-8")
    findings_doc = {
        "notes": "AI-assisted notes.",
        "findings": [
            {"id": "G1", "finding": "Title screen is visible.", "evidence": "screenshot frame 240", "classification": "Confirmed"},
            {"id": "G2", "finding": "Player is Dizzy.", "evidence": "external knowledge", "classification": "Hypothesized"},
        ],
        "unknowns": ["Level format"],
    }
    (run_dir / "gameplay_findings.json").write_text(json.dumps(findings_doc), encoding="utf-8")
    results = _build_results(synthetic_code_rom, run_dir)
    side = load_side_artifacts(run_dir)
    results.update(side)
    report = generate_report(results)
    assert "MCP works for read queries." in report
    assert "mcp__ghidra__get_program_info" in report
    assert "Title screen is visible." in report
    assert "Hypothesized" in report
    assert "Level format" in report
