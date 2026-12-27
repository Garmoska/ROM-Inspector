"""Command-line interface: ``python -m rom_inspector analyze --rom ... --output ...``."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .address_model import AddressModelError, AddressTranslator, build_bank_map
from .bank_resolver import resolve_cross_bank_calls, write_resolution_json
from .binary_analyzer import analyze_binary
from .cdl import CdlError, analyze_cdl, iter_trace_events, load_cdl
from .code_analyzer import analyze_code
from .emulator_analyzer import run_emulator_analysis
from .ghidra_adapter import (
    DEFAULT_GHIDRA_DIR,
    run_bank_aware_headless_analysis,
    run_headless_import_export,
)
from .graphics_analyzer import analyze_graphics
from .logging_config import get_logger, setup_logging
from .mapper_profile import UnsupportedMapperProfileError, build_mapper_profile
from .report_generator import load_side_artifacts, write_report
from .rom_parser import RomParseError, parse_rom, sha256_hex

logger = get_logger("cli")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rom-inspector",
        description="RetroGame Factory ROM Inspector - NES ROM analysis proof of concept.",
    )
    parser.add_argument("--version", action="version", version=f"rom-inspector {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser(
        "analyze",
        help="Analyse an NES ROM and generate ROM_ANALYSIS_REPORT.md",
        description=(
            "Stages A (identification), B (binary structure) and the deterministic Python static analysis "
            "always run. Optional stages: --graphics, --static (Ghidra headless), --emulator (FCEUX). "
            "Missing external tools cause the affected stage to be skipped with a documented reason."
        ),
    )
    analyze.add_argument("--rom", required=True, type=Path, help="Path to the input .nes ROM (read-only)")
    analyze.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Output directory for the analysis run (e.g. .\\output\\analysis-run)",
    )
    analyze.add_argument("--static", action="store_true", help="Run Ghidra headless import, analysis and export")
    analyze.add_argument(
        "--graphics",
        action="store_true",
        help="Run the graphics stage (static CHR-ROM tiles and/or runtime PPU capture rendering)",
    )
    analyze.add_argument(
        "--emulator",
        action="store_true",
        help="Run the dynamic analysis stage with FCEUX (launch ROM, screenshots, state, traces)",
    )
    analyze.add_argument(
        "--ghidra-dir",
        default=None,
        help=f"Ghidra installation directory (default: $GHIDRA_INSTALL_DIR or {DEFAULT_GHIDRA_DIR})",
    )
    analyze.add_argument(
        "--emulator-path",
        default=None,
        help="Path to the FCEUX executable (default: auto-detect, including project-local tools/fceux)",
    )
    analyze.add_argument(
        "--ghidra-timeout",
        type=int,
        default=900,
        help="Timeout in seconds for the Ghidra headless run (default: 900)",
    )
    analyze.add_argument(
        "--emulator-timeout",
        type=int,
        default=240,
        help="Timeout in seconds for the emulator capture run (default: 240)",
    )
    analyze.add_argument(
        "--bank-aware",
        action="store_true",
        help=(
            "Enable Phase 2 bank-aware analysis (mapper 71 submapper 0): canonical address model, "
            "bank_map.json, static cross-bank call resolution, Ghidra overlay analysis and FCEUX "
            "active-bank tracing. Write results to a new output directory; original runs are untouched."
        ),
    )
    analyze.add_argument(
        "--cdl",
        type=Path,
        default=None,
        metavar="PATH",
        help=(
            "Optional FCEUX Code/Data Logger (.cdl) file to map onto the canonical five-field address "
            "model and join against the bank-aware trace (requires --bank-aware). Writes cdl_analysis.json."
        ),
    )
    analyze.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def _project_root() -> Path:
    # src/rom_inspector/cli.py -> project root
    return Path(__file__).resolve().parents[2]


def _command_line() -> str:
    parts = []
    for arg in sys.argv:
        parts.append(f'"{arg}"' if " " in arg else arg)
    return "python -m rom_inspector " + " ".join(parts[1:]) if parts and parts[0].endswith(("__main__.py", "rom_inspector")) else " ".join(parts)


def run_analysis(args: argparse.Namespace) -> int:
    run_dir: Path = args.output.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("disassembly", "graphics", "screenshots", "traces", "ghidra", "logs"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    setup_logging(run_dir / "logs", verbose=args.verbose)

    started_at = _utc_now()
    rom_path: Path = args.rom.resolve()
    logger.info("ROM Inspector %s - analysing %s", __version__, rom_path)

    # Stage A - identification (fatal if the file is not a valid ROM).
    try:
        rom = parse_rom(rom_path)
    except RomParseError as exc:
        logger.error("ROM identification failed: %s", exc)
        print(f"error: {exc}", file=sys.stderr)
        return 2

    header = rom.header
    logger.info(
        "Stage A: %s header, mapper %d (%s), PRG %d bytes, CHR %d bytes",
        header.header_format, header.mapper, rom.mapper_spec.name, header.prg_size, header.chr_size,
    )

    stage_status: dict[str, dict[str, str]] = {
        "rom_identification": {"status": "ok", "reason": ""},
        "binary_structure": {"status": "pending", "reason": ""},
        "code_analysis": {"status": "pending", "reason": ""},
        "bank_model": {"status": "skipped", "reason": "not requested (pass --bank-aware)"},
        "bank_resolution": {"status": "skipped", "reason": "not requested (pass --bank-aware)"},
        "graphics": {"status": "skipped", "reason": "not requested (pass --graphics)"},
        "ghidra": {"status": "skipped", "reason": "not requested (pass --static)"},
        "emulator": {"status": "skipped", "reason": "not requested (pass --emulator)"},
        "cdl": {"status": "skipped", "reason": "not requested (pass --cdl)"},
    }

    results: dict[str, Any] = {
        "run": {
            "tool": "rom-inspector",
            "tool_version": __version__,
            "started_at": started_at,
            "finished_at": None,
            "command_line": _command_line(),
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "rom_path": str(rom_path),
            "output_dir_path": str(run_dir),
            "rom_sha256_before": rom.file_sha256,
            "rom_sha256_after": None,
            "rom_hash_unchanged": None,
        },
        "rom": rom.to_dict(),
        "binary": None,
        "code": None,
        "graphics": None,
        "ghidra": None,
        "emulator": None,
        "mcp_experiment": None,
        "gameplay_findings": None,
        "bank_aware": None,
        "cdl": None,
        "stage_status": stage_status,
    }

    # Phase 2 (T1-T2): canonical address model + mapper profile (opt-in).
    profile = None
    translator = None
    resolution: dict[str, Any] | None = None
    bank_aware_enabled = bool(args.bank_aware)
    if bank_aware_enabled:
        results["bank_aware"] = {
            "enabled": True,
            "available": False,
            "bank_map_file": "bank_map.json",
            "resolution_file": "cross_bank_resolution.json",
            "profile": None,
            "bank_map": None,
            "resolution": None,
            "reason": None,
        }
        try:
            profile = build_mapper_profile(
                header, prg_size=len(rom.prg_rom), prg_file_offset=rom.prg_file_offset
            )
            translator = AddressTranslator(profile)
            rom_meta = {
                "file_name": rom.file_name,
                "file_size": rom.file_size,
                "file_sha256": rom.file_sha256,
                "prg_sha256": rom.prg_sha256,
                "header_format": header.header_format,
                "mapper": header.mapper,
                "submapper": header.submapper if header.submapper is not None else 0,
                "mirroring_header": header.mirroring,
            }
            bank_map = build_bank_map(rom_meta, profile, translator)
            (run_dir / "bank_map.json").write_text(json.dumps(bank_map, indent=2), encoding="utf-8")
            results["bank_aware"]["available"] = True
            results["bank_aware"]["profile"] = profile.to_dict()
            results["bank_aware"]["bank_map"] = bank_map
            stage_status["bank_model"] = {"status": "ok", "reason": ""}
            logger.info(
                "Bank-aware model: mapper %s submapper %s, %s PRG banks; bank_map.json written",
                profile.mapper_number, profile.submapper, profile.prg_bank_count,
            )
        except (UnsupportedMapperProfileError, AddressModelError) as exc:
            results["bank_aware"]["reason"] = str(exc)
            stage_status["bank_model"] = {"status": "skipped", "reason": str(exc)}
            stage_status["bank_resolution"] = {"status": "skipped", "reason": str(exc)}
            profile = None
            translator = None
            logger.warning("Bank-aware model skipped: %s", exc)

    # Stage B - binary structure.
    try:
        logger.info("Stage B: binary structure analysis")
        results["binary"] = analyze_binary(rom)
        stage_status["binary_structure"] = {"status": "ok", "reason": ""}
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Stage B failed")
        stage_status["binary_structure"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
        results["binary"] = {
            "sections": [], "banks": [], "bank_plan": {"bank_size": 16384, "bank_count": 0, "mode": "unknown", "basis": "n/a", "switchable_banks": [], "fixed_banks": []},
            "vectors": {"available": False, "reason": str(exc)}, "anomalies": [f"Binary analysis failed: {exc}"],
            "observations": [], "address_spaces": [], "vector_notes": [], "vector_entry_disassembly": {},
        }

    # Stage D (Python deterministic part).
    try:
        logger.info("Stage D: deterministic static code analysis")
        results["code"] = analyze_code(rom, results["binary"], run_dir)
        stage_status["code_analysis"] = {"status": "ok", "reason": ""}
        s = results["code"]["summary"]
        logger.info(
            "Stage D: %s instructions decoded in fixed bank (%s%% coverage), %s candidate entries",
            s.get("decoded_instructions"), s.get("decoded_coverage_percent"), s.get("candidate_routines"),
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Stage D (Python) failed")
        stage_status["code_analysis"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}

    # Phase 2 (T3): static bank-aware cross-bank resolution (opt-in).
    if bank_aware_enabled and profile is not None and translator is not None:
        try:
            logger.info("Bank-aware: static bank-state propagation and cross-bank resolution")
            resolution = resolve_cross_bank_calls(
                rom, results["binary"], results["code"] or {}, profile, translator
            )
            write_resolution_json(resolution, run_dir / "cross_bank_resolution.json")
            results["bank_aware"]["resolution"] = resolution
            stage_status["bank_resolution"] = {"status": "ok", "reason": ""}
            logger.info("Cross-bank resolution: %s", resolution.get("summary"))
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Bank-aware resolution failed")
            stage_status["bank_resolution"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
            results["bank_aware"]["reason"] = f"bank resolution failed: {exc}"

    # Stage D.1/D.2 (Ghidra headless).
    if args.static:
        try:
            if bank_aware_enabled and profile is not None and translator is not None and resolution is not None:
                logger.info("Stage D: Ghidra bank-aware overlay headless analysis")
                ghidra_result = run_bank_aware_headless_analysis(
                    rom,
                    results["binary"],
                    resolution,
                    run_dir,
                    ghidra_install_dir=args.ghidra_dir,
                    timeout_seconds=args.ghidra_timeout,
                    translator=translator,
                )
            else:
                logger.info("Stage D: Ghidra headless analysis")
                ghidra_result = run_headless_import_export(
                    rom,
                    results["binary"],
                    run_dir,
                    ghidra_install_dir=args.ghidra_dir,
                    timeout_seconds=args.ghidra_timeout,
                )
            results["ghidra"] = ghidra_result
            if ghidra_result.get("status") == "ok":
                stage_status["ghidra"] = {"status": "ok", "reason": ""}
            else:
                reason = "; ".join(ghidra_result.get("errors", [])) or ghidra_result.get("status", "failed")
                stage_status["ghidra"] = {"status": ghidra_result.get("status", "failed"), "reason": reason[:500]}
        except Exception as exc:
            logger.exception("Ghidra stage crashed")
            stage_status["ghidra"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}

    # Stage E - emulator dynamic analysis (before graphics so runtime captures can be rendered).
    emulator_result: dict[str, Any] | None = None
    if args.emulator:
        try:
            logger.info("Stage E: emulator dynamic analysis")
            emulator_result = run_emulator_analysis(
                rom_path,
                run_dir,
                emulator_path=args.emulator_path,
                project_root=_project_root(),
                timeout_seconds=args.emulator_timeout,
                bank_aware=bool(bank_aware_enabled and profile is not None and translator is not None),
                profile=profile,
                translator=translator,
                resolution=resolution,
            )
            results["emulator"] = emulator_result
            stage_status["emulator"] = {
                "status": emulator_result.get("status", "failed"),
                "reason": "; ".join(emulator_result.get("errors", []))[:500],
            }
        except Exception as exc:
            logger.exception("Emulator stage crashed")
            stage_status["emulator"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}

    # Stage 3A - optional FCEUX Code/Data Logger (.cdl) evidence mapping.
    if getattr(args, "cdl", None):
        try:
            logger.info("Stage 3A: FCEUX CDL coverage mapping")
            if profile is None or translator is None:
                reason = "CDL analysis requires --bank-aware with a supported mapper profile"
                results["cdl"] = {"status": "skipped", "reason": reason}
                stage_status["cdl"] = {"status": "skipped", "reason": reason}
                logger.warning("CDL analysis skipped: %s", reason)
            else:
                cdl_path = Path(args.cdl).resolve()
                image = load_cdl(cdl_path, prg_size=translator.prg_size, chr_size=len(rom.chr_rom))
                trace_file = run_dir / "traces" / "bank_trace_events.ndjson"
                trace_events = iter_trace_events(trace_file) if trace_file.is_file() else None
                doc = analyze_cdl(
                    image,
                    translator,
                    trace_events=trace_events,
                    trace_file="traces/bank_trace_events.ndjson" if trace_events is not None else None,
                    source_path=str(cdl_path),
                )
                doc["artifact"] = "cdl_analysis.json"
                (run_dir / "cdl_analysis.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
                results["cdl"] = doc
                stage_status["cdl"] = {"status": "ok", "reason": ""}
                totals = doc["summary"]["totals"]
                join = doc.get("trace_join") or {}
                logger.info(
                    "CDL coverage: %s code bytes, %s data bytes; trace join mismatches=%s",
                    totals["code_bytes"], totals["data_bytes"], join.get("trace_offsets_not_marked_code", "n/a"),
                )
        except (CdlError, AddressModelError, OSError, ValueError) as exc:
            logger.warning("CDL analysis failed: %s", exc)
            results["cdl"] = {"status": "failed", "reason": str(exc)}
            stage_status["cdl"] = {"status": "failed", "reason": str(exc)[:500]}
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("CDL analysis crashed")
            results["cdl"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
            stage_status["cdl"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}

    # Stage C - graphics.
    if args.graphics:
        try:
            logger.info("Stage C: graphics analysis")
            runtime_for_graphics = emulator_result if emulator_result and emulator_result.get("status") in ("ok", "partial") else None
            results["graphics"] = analyze_graphics(rom, run_dir, runtime=runtime_for_graphics)
            stage_status["graphics"] = {"status": "ok", "reason": ""}
        except Exception as exc:
            logger.exception("Graphics stage crashed")
            stage_status["graphics"] = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}

    # Verify the original ROM stayed untouched.
    try:
        sha_after = sha256_hex(rom_path.read_bytes())
    except OSError as exc:
        logger.error("Could not re-read ROM for immutability check: %s", exc)
        sha_after = None
    results["run"]["rom_sha256_after"] = sha_after
    results["run"]["rom_hash_unchanged"] = sha_after == rom.file_sha256
    if not results["run"]["rom_hash_unchanged"]:
        logger.warning("ROM file hash changed during analysis!")
    results["run"]["finished_at"] = _utc_now()

    # Merge optional AI-assisted artifacts present in the output directory.
    results.update(load_side_artifacts(run_dir))

    # Report + metadata.
    report_path = write_report(results, run_dir)
    stage_status["report_generation"] = {"status": "ok", "reason": ""}
    # Rewrite metadata to include the report stage status.
    (run_dir / "metadata.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Report written to %s", report_path)
    print(f"Analysis complete: {report_path}")
    print(f"Metadata: {run_dir / 'metadata.json'}")
    print("Stage status: " + ", ".join(f"{k}={v['status']}" for k, v in stage_status.items()))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "analyze":
        try:
            return run_analysis(args)
        except KeyboardInterrupt:  # pragma: no cover
            print("Interrupted.", file=sys.stderr)
            return 130
        except Exception as exc:  # pragma: no cover - last-resort guard
            print(f"fatal error: {type(exc).__name__}: {exc}", file=sys.stderr)
            if os.environ.get("ROM_INSPECTOR_DEBUG"):
                traceback.print_exc()
            return 1
    parser.print_help()
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
