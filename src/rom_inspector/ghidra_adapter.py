"""Stage D.1/D.2 - Ghidra 12.x integration (deterministic headless analyzer).

This module deliberately does **not** implement an MCP client.  It drives the
Ghidra Headless Analyzer (``support/analyzeHeadless.bat``) with the ROM-derived
flat PRG image and a Ghidra script that exports analysis results.  Interactive
AI-assisted queries go through the separately running Ghidra MCP bridge.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from .binary_analyzer import build_flat_prg_image
from .address_model import AddressModelError, AddressTranslator
from .logging_config import get_logger
from .rom_parser import ParsedRom

logger = get_logger("ghidra")

LANGUAGE_ID = "6502:LE:16:default"
DEFAULT_GHIDRA_DIR = r"C:\Leonov\ghidra_12.1.4_PUBLIC"


def _slugify(name: str, max_length: int = 40) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()
    if not slug:
        slug = "rom"
    return slug[:max_length].rstrip("_")


def detect_ghidra(install_dir: str | Path | None = None, user_home: Path | None = None) -> dict[str, Any]:
    """Inspect a Ghidra installation without modifying it."""

    env_dir = os.environ.get("GHIDRA_INSTALL_DIR")
    resolved = Path(install_dir or env_dir or DEFAULT_GHIDRA_DIR)
    info: dict[str, Any] = {
        "install_dir": str(resolved),
        "present": resolved.is_dir(),
        "version": None,
        "analyze_headless": None,
        "language_id": None,
        "language_supported": False,
        "language_files": [],
        "processor_2a03_definition": False,
        "ghidra_mcp_extension": None,
        "notes": [],
    }
    if not resolved.is_dir():
        info["notes"].append(f"Ghidra installation directory not found: {resolved}")
        return info

    props = resolved / "Ghidra" / "application.properties"
    if props.is_file():
        for line in props.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("application.version="):
                info["version"] = line.split("=", 1)[1].strip()

    analyze = resolved / "support" / "analyzeHeadless.bat"
    if analyze.is_file():
        info["analyze_headless"] = str(analyze)
    else:
        info["notes"].append("support/analyzeHeadless.bat not found.")

    lang_dir = resolved / "Ghidra" / "Processors" / "6502" / "data" / "languages"
    ldefs = lang_dir / "6502.ldefs"
    if ldefs.is_file():
        text = ldefs.read_text(encoding="utf-8", errors="replace")
        ids = re.findall(r'id="([^"]+)"', text)
        info["language_files"] = sorted(p.name for p in lang_dir.iterdir() if p.is_file())
        info["available_language_ids"] = ids
        if "6502" in text and "2A03" not in text.upper():
            info["language_supported"] = True
            info["language_id"] = LANGUAGE_ID
        info["processor_2a03_definition"] = "2A03" in text.upper() or "2a03" in " ".join(
            p.name.lower() for p in lang_dir.iterdir()
        )
        if not info["processor_2a03_definition"]:
            info["notes"].append(
                "No Ricoh 2A03 language definition found; the standard NMOS 6502 language is used. "
                "The 2A03 differs from a 6502 only by the absence of decimal mode (BCD), which does not "
                "affect disassembly."
            )
    else:
        info["notes"].append("6502 processor language definition (6502.ldefs) not found.")

    # Look for the GhidraMCP extension in the per-user Ghidra settings directory.
    home = user_home or Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    candidates: list[Path] = []
    version = info["version"]
    if version:
        candidates.append(appdata / "ghidra" / f"ghidra_{version}_PUBLIC" / "Extensions" / "GhidraMCP")
    ghidra_root = appdata / "ghidra"
    if ghidra_root.is_dir():
        for child in ghidra_root.glob("ghidra_*/Extensions/GhidraMCP"):
            if child not in candidates:
                candidates.append(child)
    for candidate in candidates:
        if candidate.is_dir():
            jar = candidate / "lib" / "GhidraMCP.jar"
            ext_props = candidate / "extension.properties"
            version_text = None
            if ext_props.is_file():
                for line in ext_props.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("version="):
                        version_text = line.split("=", 1)[1].strip()
            info["ghidra_mcp_extension"] = {
                "path": str(candidate),
                "jar": str(jar) if jar.is_file() else None,
                "version": version_text,
            }
            break
    if info["ghidra_mcp_extension"] is None:
        info["notes"].append("GhidraMCP extension directory not found in user Ghidra settings.")
    return info


def prepare_extracted_binaries(rom: ParsedRom, binary_analysis: dict[str, Any], ghidra_dir: Path) -> dict[str, Any]:
    """Write extracted PRG representations and the address mapping documentation."""

    extracted = ghidra_dir / "extracted"
    extracted.mkdir(parents=True, exist_ok=True)
    slug = _slugify(Path(rom.file_name).stem)
    prg_path = extracted / f"{slug}.prg"
    prg_path.write_bytes(rom.prg_rom)

    result: dict[str, Any] = {
        "slug": slug,
        "prg_extract_file": f"ghidra/extracted/{prg_path.name}",
        "prg_extract_size": len(rom.prg_rom),
        "prg_extract_sha256": rom.prg_sha256,
        "flat_image_file": None,
        "flat_image_size": None,
        "flat_image_sha256": None,
        "mapping_file": None,
        "mapping": None,
        "notes": [],
    }

    plan = binary_analysis["bank_plan"]
    if plan["bank_count"] >= 2 and plan["bank_size"] == 0x4000:
        image, mapping = build_flat_prg_image(rom, switchable_bank=0)
        flat_name = f"{slug}_prg_flat32k.bin"
        flat_path = extracted / flat_name
        flat_path.write_bytes(image)
        import hashlib

        mapping_doc = {
            "description": (
                "Mapping between the original .nes file, the extracted PRG-ROM, PRG banks and the 32 KiB "
                "flat image imported into Ghidra (6502 language, 16-bit address space, base $8000)."
            ),
            "rom": {
                "file_name": rom.file_name,
                "file_sha256": rom.file_sha256,
                "prg_file_offset": f"0x{rom.prg_file_offset:06X}",
                "prg_size": len(rom.prg_rom),
                "prg_sha256": rom.prg_sha256,
            },
            "bank_plan": {
                "bank_size": plan["bank_size"],
                "bank_count": plan["bank_count"],
                "mode": plan["mode"],
                "basis": plan["basis"],
            },
            "flat_image": mapping,
            "address_formulas": {
                "file_to_prg": "prg_offset = file_offset - 0x10",
                "prg_to_file": "file_offset = prg_offset + 0x10",
                "bank_to_prg": "prg_offset = bank * 0x4000 + bank_offset",
                "fixed_bank_cpu": "cpu_address = 0xC000 + bank_offset for the last bank (fixed at $C000-$FFFF)",
                "switchable_bank_cpu": "cpu_address = 0x8000 + bank_offset while the bank register selects that bank",
                "runtime_note": (
                    "The same CPU address in $8000-$BFFF maps to a different PRG bank depending on the "
                    "mapper register value at the moment of execution."
                ),
            },
            "caveat": (
                "The 32 KiB flat image is a static snapshot assumption: bank 0 is mapped at $8000-$BFFF "
                "(power-on bank for mapper 71) and the last bank is fixed at $C000-$FFFF. Code that "
                "switches banks at runtime will read/execute other banks through the same $8000-$BFFF window."
            ),
        }
        mapping_path = extracted / "image_mapping.json"
        mapping_path.write_text(json.dumps(mapping_doc, indent=2), encoding="utf-8")
        result.update(
            {
                "flat_image_file": f"ghidra/extracted/{flat_name}",
                "flat_image_size": len(image),
                "flat_image_sha256": hashlib.sha256(image).hexdigest(),
                "mapping_file": "ghidra/extracted/image_mapping.json",
                "mapping": mapping,
            }
        )
    else:
        result["notes"].append(
            "Flat 32 KiB image was not generated because the ROM does not have at least two 16 KB PRG banks; "
            "only the raw PRG extract is available."
        )
    return result


def run_headless_import_export(
    rom: ParsedRom,
    binary_analysis: dict[str, Any],
    run_dir: Path,
    ghidra_install_dir: str | Path | None = None,
    timeout_seconds: int = 900,
    script_dir: Path | None = None,
) -> dict[str, Any]:
    """Import the flat PRG image into a dedicated Ghidra project and export results."""

    ghidra_dir = run_dir / "ghidra"
    ghidra_dir.mkdir(parents=True, exist_ok=True)
    export_dir = ghidra_dir / "export"
    export_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = run_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    env = detect_ghidra(ghidra_install_dir)
    extracted = prepare_extracted_binaries(rom, binary_analysis, ghidra_dir)

    script_path = script_dir or (Path(__file__).resolve().parent / "ghidra_scripts")
    script_file = script_path / "NesRomExport.java"
    project_dir = ghidra_dir / "projects"
    project_name = f"ROMInspector_{rom.file_sha256[:8]}"

    result: dict[str, Any] = {
        "status": "skipped",
        "environment": env,
        "extracted": extracted,
        "project": {
            "directory": "ghidra/projects",
            "name": project_name,
            "program_name": None,
        },
        "command": None,
        "returncode": None,
        "duration_seconds": None,
        "stdout_log": None,
        "stderr_log": None,
        "ghidra_log": None,
        "export_dir": "ghidra/export",
        "artifacts": {},
        "summary": {},
        "errors": [],
    }

    if not env["present"]:
        result["errors"].append(f"Ghidra installation not found at {env['install_dir']}")
        return result
    if not env["analyze_headless"]:
        result["errors"].append("analyzeHeadless.bat is missing from the Ghidra installation.")
        return result
    if not env["language_supported"]:
        result["errors"].append("Required 6502 processor language is not available in this Ghidra installation.")
        return result
    if not extracted.get("flat_image_file"):
        result["errors"].append("No flat image available for Ghidra import.")
        return result
    if not script_file.is_file():
        result["errors"].append(f"Ghidra export script not found: {script_file}")
        return result

    flat_path = run_dir / extracted["flat_image_file"]
    program_name = flat_path.name
    result["project"]["program_name"] = program_name
    project_dir.mkdir(parents=True, exist_ok=True)

    stdout_log = logs_dir / "ghidra_headless_stdout.log"
    stderr_log = logs_dir / "ghidra_headless_stderr.log"
    ghidra_log = logs_dir / "ghidra_headless.log"

    command = [
        str(Path(env["analyze_headless"])),
        str(project_dir),
        project_name,
        "-import",
        str(flat_path.resolve()),
        "-processor",
        LANGUAGE_ID,
        "-loader",
        "BinaryLoader",
        "-loader-baseAddr",
        "0x8000",
        "-loader-blockName",
        "PRG_32K",
        "-scriptPath",
        str(script_path.resolve()),
        "-postScript",
        "NesRomExport.java",
        str(export_dir.resolve()),
        "-analysisTimeoutPerFile",
        "600",
        "-overwrite",
        "-log",
        str(ghidra_log.resolve()),
    ]
    result["command"] = command

    logger.info("Running Ghidra headless import/analysis (language %s)", LANGUAGE_ID)
    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=str(Path(env["install_dir"])),
            check=False,
        )
        result["returncode"] = completed.returncode
        stdout_log.write_text(completed.stdout or "", encoding="utf-8", errors="replace")
        stderr_log.write_text(completed.stderr or "", encoding="utf-8", errors="replace")
        result["stdout_log"] = "logs/ghidra_headless_stdout.log"
        result["stderr_log"] = "logs/ghidra_headless_stderr.log"
    except subprocess.TimeoutExpired as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(f"Ghidra headless analysis timed out after {timeout_seconds} seconds.")
        if exc.stdout:
            stdout_log.write_text(exc.stdout if isinstance(exc.stdout, str) else exc.stdout.decode(errors="replace"), encoding="utf-8")
        if exc.stderr:
            stderr_log.write_text(exc.stderr if isinstance(exc.stderr, str) else exc.stderr.decode(errors="replace"), encoding="utf-8")
        result["status"] = "failed"
        return result
    except OSError as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(f"Failed to launch Ghidra headless analyzer: {exc}")
        result["status"] = "failed"
        return result

    result["duration_seconds"] = round(time.monotonic() - started, 2)
    result["ghidra_log"] = "logs/ghidra_headless.log" if ghidra_log.is_file() else None

    # Collect exported artifacts.
    artifact_specs = {
        "program_info": "ghidra_program_info.json",
        "functions": "ghidra_functions.json",
        "segments": "ghidra_segments.json",
        "symbols": "ghidra_symbols.json",
        "hardware_xrefs": "ghidra_hardware_xrefs.json",
        "strings": "ghidra_strings.json",
        "callgraph": "ghidra_callgraph.json",
        "listing": "ghidra_fixed_bank_listing.asm",
    }
    for key, filename in artifact_specs.items():
        path = export_dir / filename
        if path.is_file():
            result["artifacts"][key] = f"ghidra/export/{filename}"

    if "program_info" in result["artifacts"]:
        try:
            program_info = json.loads((export_dir / artifact_specs["program_info"]).read_text(encoding="utf-8"))
            functions = []
            if "functions" in result["artifacts"]:
                functions = json.loads((export_dir / artifact_specs["functions"]).read_text(encoding="utf-8"))
            segments = []
            if "segments" in result["artifacts"]:
                segments = json.loads((export_dir / artifact_specs["segments"]).read_text(encoding="utf-8"))
            hw_xrefs = []
            if "hardware_xrefs" in result["artifacts"]:
                hw_xrefs = json.loads((export_dir / artifact_specs["hardware_xrefs"]).read_text(encoding="utf-8"))
            callgraph = []
            if "callgraph" in result["artifacts"]:
                callgraph = json.loads((export_dir / artifact_specs["callgraph"]).read_text(encoding="utf-8"))
            result["summary"] = {
                "program_name": program_info.get("name"),
                "language_id": program_info.get("language_id"),
                "compiler_spec": program_info.get("compiler_spec"),
                "image_base": program_info.get("image_base"),
                "min_address": program_info.get("min_address"),
                "max_address": program_info.get("max_address"),
                "memory_size": program_info.get("memory_size"),
                "function_count": len(functions),
                "segment_count": len(segments),
                "hardware_xref_count": len(hw_xrefs),
                "callgraph_entries": len(callgraph),
                "entry_points": program_info.get("entry_points"),
            }
        except (OSError, json.JSONDecodeError) as exc:
            result["errors"].append(f"Could not read Ghidra export program info: {exc}")

    if result["returncode"] == 0 and "program_info" in result["artifacts"]:
        result["status"] = "ok"
        logger.info(
            "Ghidra headless analysis complete: %s functions, %s segments",
            result["summary"].get("function_count"),
            result["summary"].get("segment_count"),
        )
    else:
        result["status"] = "failed"
        tail = ""
        if stderr_log.is_file():
            tail = "\n".join(stderr_log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:])
        elif stdout_log.is_file():
            tail = "\n".join(stdout_log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:])
        result["errors"].append(
            f"Ghidra headless run failed (return code {result['returncode']}). Last output:\n{tail}"
        )
        logger.error("Ghidra headless analysis failed (return code %s)", result["returncode"])
    return result


# ---------------------------------------------------------------------------
# Phase 2: bank-aware overlay analysis
# ---------------------------------------------------------------------------

BANK_AWARE_EXPORT_FILES = {
    "overlays": "ghidra_bank_overlays.json",
    "sites": "ghidra_bank_sites.json",
    "functions": "ghidra_bank_functions.json",
    "summary": "ghidra_bank_summary.json",
}


def write_resolution_sites_tsv(resolution: dict[str, Any], path: Path) -> Path:
    """Write the resolved/ambiguous sites in the simple TSV consumed by the Ghidra driver."""

    lines = ["site_id\tcaller_bank\tcaller_cpu\tinstruction_cpu\ttarget_cpu\tcall_kind\tstatus\tselected_bank\tnote"]
    for site in resolution.get("sites", []):
        caller = site.get("caller", {})
        instruction = site.get("instruction", {})
        selected_bank = site.get("selected_bank")
        target_cpu = site.get("target_cpu_address") or ""
        note = (site.get("notes") or "").replace("\t", " ").replace("\n", " ")
        lines.append(
            "\t".join(
                [
                    str(site.get("site_id", "")),
                    str(caller.get("physical_bank", "")),
                    str(caller.get("cpu_address", "")),
                    str(instruction.get("cpu_address", "")),
                    str(target_cpu) if target_cpu else "",
                    str(site.get("call_kind", "")),
                    str(site.get("status", "")),
                    "" if selected_bank is None else str(selected_bank),
                    note,
                ]
            )
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _parse_hex_value(value: Any) -> int:
    if isinstance(value, int):
        return value
    return int(str(value), 16) if not str(value).startswith("0x") else int(str(value), 0)


def _enrich_bank_exports(export_dir: Path, translator: AddressTranslator, export_files: dict[str, str]) -> None:
    """Add canonical five-field address records to bank-aware Ghidra exports."""

    fixed_bank = translator.profile.fixed_bank

    def enrich_record(bank: int, cpu_text: Any) -> dict[str, Any] | None:
        try:
            record = translator.cpu_to_record(bank, _parse_hex_value(cpu_text))
        except (AddressModelError, ValueError):
            return None
        data = {"address": record.to_dict(), "ghidra_address": translator.ghidra_address(record)}
        return data

    overlays_path = export_dir / export_files["overlays"]
    sites_path = export_dir / export_files["sites"]
    functions_path = export_dir / export_files["functions"]
    if sites_path.is_file():
        doc = json.loads(sites_path.read_text(encoding="utf-8"))
        for site in doc.get("sites", []):
            caller_bank = int(site.get("caller_bank", fixed_bank))
            enriched = enrich_record(caller_bank, site.get("caller_cpu"))
            if enriched:
                site.update(enriched)
            if site.get("selected_bank") is not None and site.get("target_cpu"):
                enriched_t = enrich_record(int(site["selected_bank"]), site.get("target_cpu"))
                if enriched_t:
                    site["target_address"] = enriched_t["address"]
                    site["target_ghidra_canonical"] = enriched_t["ghidra_address"]
        sites_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    if functions_path.is_file():
        doc = json.loads(functions_path.read_text(encoding="utf-8"))
        for fn in doc.get("overlay_functions", []):
            bank_name = str(fn.get("space", ""))
            bank = int(bank_name[4:]) if bank_name.lower().startswith("bank") else fixed_bank
            enriched = enrich_record(bank, fn.get("entry_cpu"))
            if enriched:
                fn.update(enriched)
        for fn in doc.get("caller_functions", []):
            enriched = enrich_record(fixed_bank, fn.get("entry_offset"))
            if enriched:
                fn["address"] = enriched["address"]
                fn["ghidra_address"] = enriched["ghidra_address"]
            for key in ("callees_before", "callees_after"):
                for callee in fn.get(key, []) or []:
                    try:
                        if callee.get("space") == "RAM":
                            rec = translator.record_from_ghidra("RAM", int(callee["entry"], 16))
                        else:
                            rec = translator.record_from_ghidra(callee.get("space", ""), int(callee["entry"], 16))
                        callee["address"] = rec.to_dict()
                        callee["ghidra_address"] = translator.ghidra_address(rec)
                    except (AddressModelError, ValueError, KeyError):
                        pass
        functions_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    if overlays_path.is_file():
        doc = json.loads(overlays_path.read_text(encoding="utf-8"))
        for block in doc.get("blocks", []):
            bank = int(block.get("physical_bank", -1))
            if 0 <= bank < fixed_bank:
                try:
                    rec = translator.cpu_to_record(bank, 0x8000)
                    block["base_address"] = rec.to_dict()
                except AddressModelError:
                    pass
        overlays_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def run_bank_aware_headless_analysis(
    rom: ParsedRom,
    binary_analysis: dict[str, Any],
    resolution: dict[str, Any],
    run_dir: Path,
    ghidra_install_dir: str | Path | None = None,
    timeout_seconds: int = 900,
    script_dir: Path | None = None,
    translator: AddressTranslator | None = None,
) -> dict[str, Any]:
    """Run Ghidra 12.1.4 headless with overlay population and bank-aware annotation."""

    ghidra_dir = run_dir / "ghidra"
    ghidra_dir.mkdir(parents=True, exist_ok=True)
    export_dir = ghidra_dir / "export"
    export_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = run_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    env = detect_ghidra(ghidra_install_dir)
    extracted = prepare_extracted_binaries(rom, binary_analysis, ghidra_dir)
    script_path = script_dir or (Path(__file__).resolve().parent / "ghidra_scripts")
    script_file = script_path / "NesBankOverlayAnalysis.java"
    project_dir = ghidra_dir / "projects"
    project_name = f"ROMInspectorBankAware_{rom.file_sha256[:8]}"

    sites_tsv = ghidra_dir / "extracted" / "cross_bank_resolution_sites.tsv"
    write_resolution_sites_tsv(resolution, sites_tsv)

    result: dict[str, Any] = {
        "mode": "bank_aware",
        "status": "skipped",
        "environment": env,
        "extracted": extracted,
        "project": {
            "directory": "ghidra/projects",
            "name": project_name,
            "program_name": None,
        },
        "command": None,
        "returncode": None,
        "duration_seconds": None,
        "stdout_log": None,
        "stderr_log": None,
        "ghidra_log": None,
        "export_dir": "ghidra/export",
        "artifacts": {},
        "summary": {},
        "bank_aware": {
            "sites_tsv": "ghidra/extracted/cross_bank_resolution_sites.tsv",
            "overlays": None,
            "sites": None,
            "functions": None,
            "summary": None,
            "overlay_functions": [],
            "processed_sites": [],
            "skipped_sites": [],
            "decompiler_limitation_note": (
                "Explicit overlay references are added alongside default physical references; the decompiler may "
                "continue to render the default physical call target (measured in Phase 1.5)."
            ),
        },
        "errors": [],
    }

    if not env["present"]:
        result["errors"].append(f"Ghidra installation not found at {env['install_dir']}")
        return result
    if not env["analyze_headless"]:
        result["errors"].append("analyzeHeadless.bat is missing from the Ghidra installation.")
        return result
    if not env["language_supported"]:
        result["errors"].append("Required 6502 processor language is not available in this Ghidra installation.")
        return result
    if not script_file.is_file():
        result["errors"].append(f"Ghidra bank-aware script not found: {script_file}")
        return result
    if not extracted.get("flat_image_file"):
        result["errors"].append("No flat image available for Ghidra import.")
        return result

    flat_path = run_dir / extracted["flat_image_file"]
    prg_path = run_dir / extracted["prg_extract_file"]
    program_name = flat_path.name
    result["project"]["program_name"] = program_name
    project_dir.mkdir(parents=True, exist_ok=True)

    stdout_log = logs_dir / "ghidra_bank_headless_stdout.log"
    stderr_log = logs_dir / "ghidra_bank_headless_stderr.log"
    ghidra_log = logs_dir / "ghidra_bank_headless.log"

    command = [
        str(Path(env["analyze_headless"])),
        str(project_dir),
        project_name,
        "-import",
        str(flat_path.resolve()),
        "-processor",
        LANGUAGE_ID,
        "-loader",
        "BinaryLoader",
        "-loader-baseAddr",
        "0x8000",
        "-loader-blockName",
        "PRG_32K",
        "-scriptPath",
        str(script_path.resolve()),
        "-postScript",
        "NesBankOverlayAnalysis.java",
        str(prg_path.resolve()),
        str(sites_tsv.resolve()),
        str(export_dir.resolve()),
        "-analysisTimeoutPerFile",
        "600",
        "-overwrite",
        "-log",
        str(ghidra_log.resolve()),
    ]
    result["command"] = command

    logger.info("Running Ghidra headless bank-aware overlay analysis (language %s)", LANGUAGE_ID)
    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=str(Path(env["install_dir"])),
            check=False,
        )
        result["returncode"] = completed.returncode
        stdout_log.write_text(completed.stdout or "", encoding="utf-8", errors="replace")
        stderr_log.write_text(completed.stderr or "", encoding="utf-8", errors="replace")
        result["stdout_log"] = "logs/ghidra_bank_headless_stdout.log"
        result["stderr_log"] = "logs/ghidra_bank_headless_stderr.log"
    except subprocess.TimeoutExpired as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(f"Ghidra bank-aware analysis timed out after {timeout_seconds} seconds.")
        result["status"] = "failed"
        return result
    except OSError as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(f"Failed to launch Ghidra headless analyzer: {exc}")
        result["status"] = "failed"
        return result

    result["duration_seconds"] = round(time.monotonic() - started, 2)
    result["ghidra_log"] = "logs/ghidra_bank_headless.log" if ghidra_log.is_file() else None

    for key, filename in BANK_AWARE_EXPORT_FILES.items():
        path = export_dir / filename
        if path.is_file():
            result["artifacts"][key] = f"ghidra/export/{filename}"
    # collect decompilation files as artifacts
    decomp_files = sorted(p.name for p in export_dir.glob("decompile_*.c"))
    if decomp_files:
        result["artifacts"]["decompilations"] = [f"ghidra/export/{name}" for name in decomp_files]

    if "summary" not in result["artifacts"]:
        result["status"] = "failed"
        tail = ""
        if stdout_log.is_file():
            tail = "\n".join(stdout_log.read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        result["errors"].append(
            f"Ghidra bank-aware run did not produce ghidra_bank_summary.json (return code {result['returncode']}).\n{tail}"
        )
        logger.error("Ghidra bank-aware analysis failed (return code %s)", result["returncode"])
        return result

    try:
        if translator is not None:
            _enrich_bank_exports(export_dir, translator, BANK_AWARE_EXPORT_FILES)
        overlays_doc = json.loads((export_dir / BANK_AWARE_EXPORT_FILES["overlays"]).read_text(encoding="utf-8"))
        sites_doc = json.loads((export_dir / BANK_AWARE_EXPORT_FILES["sites"]).read_text(encoding="utf-8"))
        functions_doc = json.loads((export_dir / BANK_AWARE_EXPORT_FILES["functions"]).read_text(encoding="utf-8"))
        summary_doc = json.loads((export_dir / BANK_AWARE_EXPORT_FILES["summary"]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result["status"] = "failed"
        result["errors"].append(f"Could not read bank-aware Ghidra exports: {exc}")
        return result

    result["bank_aware"]["overlays"] = overlays_doc
    result["bank_aware"]["sites"] = sites_doc
    result["bank_aware"]["functions"] = functions_doc
    result["bank_aware"]["summary"] = summary_doc
    result["bank_aware"]["overlay_functions"] = functions_doc.get("overlay_functions", [])
    result["bank_aware"]["processed_sites"] = sites_doc.get("sites", [])
    result["bank_aware"]["skipped_sites"] = sites_doc.get("skipped_sites", [])
    result["summary"] = {
        "program_name": summary_doc.get("program_name"),
        "language_id": summary_doc.get("language_id"),
        "compiler_spec": summary_doc.get("compiler_spec"),
        "overlay_count_created": summary_doc.get("overlay_count_created"),
        "sites_total": summary_doc.get("sites_total"),
        "sites_processed": summary_doc.get("sites_processed"),
        "sites_skipped": summary_doc.get("sites_skipped"),
        "disassembled_targets": summary_doc.get("disassembled_targets"),
        "functions_created": summary_doc.get("functions_created"),
        "references_added": summary_doc.get("references_added"),
        "overlay_function_count": summary_doc.get("overlay_function_count"),
    }
    if summary_doc.get("errors"):
        result["errors"].extend(str(e) for e in summary_doc["errors"])

    if result["returncode"] == 0 and "summary" in result["artifacts"]:
        result["status"] = "ok"
        logger.info(
            "Ghidra bank-aware analysis complete: overlays=%s overlay_functions=%s processed_sites=%s",
            summary_doc.get("overlay_count_created"),
            summary_doc.get("overlay_function_count"),
            summary_doc.get("sites_processed"),
        )
    else:
        result["status"] = "failed"
        logger.error("Ghidra bank-aware analysis failed (return code %s)", result["returncode"])
    return result
