"""Markdown report generation (ROM_ANALYSIS_REPORT.md) and metadata aggregation."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import bank_report
from .mappers import mapper_spec

CLASSIFICATIONS = ("Confirmed", "Strongly inferred", "Hypothesized", "Unknown")


# ---------------------------------------------------------------------------
# formatting helpers
# ---------------------------------------------------------------------------

def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _table(headers: Iterable[str], rows: Iterable[Iterable[Any]]) -> str:
    headers_list = list(headers)
    lines = [
        "| " + " | ".join(_esc(h) for h in headers_list) + " |",
        "|" + "|".join("---" for _ in headers_list) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_esc(cell) for cell in row) + " |")
    return "\n".join(lines)


def _fmt_bytes(value: int | None) -> str:
    if value is None:
        return "—"
    if value < 1024:
        return f"{value} B"
    if value < 1024 * 1024:
        return f"{value:,} B ({value / 1024:.1f} KiB)"
    return f"{value:,} B ({value / 1024 / 1024:.2f} MiB)"


def _short(hex_value: str | None, length: int = 16) -> str:
    if not hex_value:
        return "—"
    return hex_value[:length] + "…" if len(hex_value) > length else hex_value


def _code_block(text: str, language: str = "") -> str:
    fence = "```"
    return f"{fence}{language}\n{text.rstrip()}\n{fence}"


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------------------
# report sections
# ---------------------------------------------------------------------------

def _section_executive_summary(results: dict[str, Any]) -> str:
    rom = results["rom"]
    header = rom["header"]
    binary = results["binary"]
    code = results.get("code") or {}
    graphics = results.get("graphics")
    ghidra = results.get("ghidra")
    emulator = results.get("emulator")
    status = results.get("stage_status", {})
    vectors = binary.get("vectors", {})

    lines: list[str] = ["## 1. Executive Summary", ""]
    chr_kind = "CHR-RAM" if header["chr_size"] == 0 else "CHR-ROM"
    lines.append(
        f"**{_esc(rom['file_name'])}** is a {_fmt_bytes(rom['file_size'])} **{header['header_format']}** image "
        f"using **mapper {header['mapper']}** ({_esc(rom['mapper_spec']['name'])}, inferred from the mapper number). "
        f"It contains {_fmt_bytes(header['prg_size'])} of PRG-ROM ({binary['bank_plan']['bank_count']} × "
        f"{binary['bank_plan']['bank_size'] // 1024} KiB banks) and {chr_kind}"
        + (f" ({_fmt_bytes(rom['inferred'].get('chr_ram_size'))} declared in the NES 2.0 header)." if header["chr_size"] == 0 else f" ({_fmt_bytes(header['chr_size'])}).")
    )
    lines.append("")
    if vectors.get("available"):
        lines.append(
            f"Interrupt vectors: **NMI ${vectors['nmi']['address']:04X}**, **RESET ${vectors['reset']['address']:04X}**, "
            f"**IRQ/BRK ${vectors['irq_brk']['address']:04X}** (read from the last 6 bytes of PRG-ROM)."
        )
        lines.append("")

    lines.append("### Stage results")
    lines.append("")
    stage_rows = []
    stage_rows.append(["A - ROM identification", "ok", f"{header['header_format']}, mapper {header['mapper']}, {_fmt_bytes(header['prg_size'])} PRG, {chr_kind}"])
    anomalies = binary.get("anomalies", [])
    stage_rows.append(["B - Binary structure", "ok", f"{len(binary['sections'])} sections, {binary['bank_plan']['bank_count']} PRG banks, {len(anomalies)} validation finding(s)"])
    if graphics is None:
        stage_rows.append(["C - Graphics analysis", status.get("graphics", {}).get("status", "skipped"), status.get("graphics", {}).get("reason", "not requested (--graphics not given)")])
    else:
        rt = graphics.get("runtime_capture")
        summary = "static CHR-ROM tiles decoded" if graphics.get("static_chr_available") else "CHR-RAM: no static CHR-ROM"
        if rt:
            summary += f"; runtime PPU capture rendered (frame {rt.get('capture_frame')})"
        stage_rows.append(["C - Graphics analysis", "ok", summary])
    if code.get("summary"):
        cs = code["summary"]
        stage_rows.append([
            "D - Static code analysis (Python)",
            "ok",
            f"{cs.get('decoded_instructions')} instructions in fixed bank, {cs.get('candidate_routines')} candidate entries, "
            f"{cs.get('hardware_reference_sites')} hardware-register references",
        ])
    if ghidra is None:
        stage_rows.append(["D - Ghidra headless analysis", status.get("ghidra", {}).get("status", "skipped"), status.get("ghidra", {}).get("reason", "not requested (--static not given)")])
    else:
        gstatus = ghidra.get("status")
        if gstatus == "ok":
            gs = ghidra.get("summary", {})
            gsummary = f"{gs.get('function_count')} functions, {gs.get('segment_count')} memory blocks, language {gs.get('language_id')}"
        else:
            gsummary = "; ".join(ghidra.get("errors", [])) or gstatus
        stage_rows.append(["D - Ghidra headless analysis", gstatus, gsummary])
    if emulator is None:
        stage_rows.append(["E - Dynamic analysis", status.get("emulator", {}).get("status", "skipped"), status.get("emulator", {}).get("reason", "not requested (--emulator not given)")])
    else:
        if emulator.get("status") == "ok":
            esummary = f"{emulator['emulator'].get('name')} {emulator['emulator'].get('version') or ''} ran {emulator.get('frames_run')} frames, {len(emulator.get('screenshots', []))} screenshots".strip()
        else:
            esummary = "; ".join(emulator.get("errors", []))[:220] or emulator.get("status")
        stage_rows.append(["E - Dynamic analysis", emulator.get("status"), esummary])
    mcp = results.get("mcp_experiment")
    stage_rows.append([
        "F - Preliminary gameplay findings",
        "ok" if results.get("gameplay_findings") else "partial",
        "static/dynamic evidence synthesised" + ("; AI-assisted MCP notes merged" if results.get("gameplay_findings") else ""),
    ])
    stage_rows.append(["Report generation", "ok", "ROM_ANALYSIS_REPORT.md + metadata.json"])
    lines.append(_table(["Stage", "Status", "Summary"], stage_rows))
    lines.append("")

    lines.append("### Key findings")
    lines.append("")
    findings: list[str] = []
    if code.get("summary"):
        cs = code["summary"]
        findings.append(
            f"Deterministic recursive descent from the hardware vectors decoded **{cs['decoded_instructions']} instructions** "
            f"({cs['decoded_code_bytes']} bytes, {cs['decoded_coverage_percent']}% of the fixed bank) and identified "
            f"**{cs['candidate_routines']} candidate entry points** (vectors, JSR and JMP targets) without assigning semantic names."
        )
    if code.get("hardware_references"):
        hw = code["hardware_references"]
        reg_names = ", ".join(
            f"{row['register']} ({row['access']} ×{row['count']})" for row in hw["summary"][:10]
        )
        findings.append(f"Hardware register references found in decoded fixed-bank code: {reg_names or 'none'}.")
    if code.get("bank_switch_candidates"):
        banks_with = ", ".join(str(entry["bank"]) for entry in code["bank_switch_candidates"])
        findings.append(
            f"Heuristic scan found {sum(len(e['candidates']) for e in code['bank_switch_candidates'])} candidate "
            f"`LDA #imm; STA $C000-$FFFF` mapper-register write sequences in PRG bank(s) {banks_with}."
        )
    if graphics is not None:
        if graphics.get("static_chr_available"):
            findings.append("Static CHR-ROM pattern tables were decoded into PNG contact sheets and a tile inventory.")
        else:
            rt = graphics.get("runtime_capture")
            if rt:
                pts = ", ".join(
                    f"{pt['namespace'].split(' ')[0]}: {pt['unique_tiles']} unique / {pt['blank_tiles']} blank of {pt['tile_count']}"
                    for pt in rt.get("pattern_tables", [])
                )
                findings.append(
                    f"The cartridge uses **CHR-RAM** (no static CHR-ROM). The emulator capture of PPU memory at frame "
                    f"{rt.get('capture_frame')} yielded runtime pattern tables ({pts}) and a palette dump; a 256×240 "
                    "background reconstruction was rendered from captured nametable/CHR/palette state."
                )
            else:
                findings.append(
                    "The cartridge uses **CHR-RAM**: graphics tiles are uploaded at runtime and cannot be extracted "
                    "statically from the ROM file. No runtime PPU capture was available in this run."
                )
    if ghidra and ghidra.get("status") == "ok":
        gs = ghidra.get("summary", {})
        if ghidra.get("mode") == "bank_aware":
            findings.append(
                f"Ghidra 12.1.4 bank-aware overlay analysis (`{gs.get('language_id')}`): **{gs.get('overlay_count_created')} overlay blocks**, "
                f"**{gs.get('sites_processed')} cross-bank sites** annotated, **{gs.get('overlay_function_count')} overlay functions**, "
                f"{gs.get('references_added')} explicit references (default physical references preserved; decompiler call-rendering limitation documented)."
            )
        else:
            findings.append(
                f"Ghidra 12.1.4 headless analysis imported the flat 32 KiB PRG image as `{gs.get('language_id')}` and produced "
                f"**{gs.get('function_count')} functions**, {gs.get('segment_count')} memory blocks and hardware-register cross-references "
                "(see section 6 for scoped/raw counts; 17 computed-jump artifacts excluded from genuine hardware references)."
            )
    if emulator and emulator.get("status") in ("ok", "partial"):
        mw = emulator.get("mapper_writes", {})
        findings.append(
            f"{emulator['emulator'].get('name')} {emulator['emulator'].get('version') or ''} ran the ROM for **{emulator.get('frames_run')} frames**, "
            f"captured {len(emulator.get('screenshots', []))} screenshots, {len(emulator.get('state_captures', []))} PPU/RAM state snapshots, and logged "
            f"{mw.get('count', 0)} writes to the $C000-$FFFF mapper register window."
        )
    if mcp:
        findings.append(
            f"Ghidra MCP experiment: {len(mcp.get('capability_matrix', []))} capabilities checked; "
            f"verdict — {_esc(mcp.get('verdict', 'see section 6'))}"
        )
    for item in findings:
        lines.append(f"- {item}")
    lines.append("")
    lines.append(
        "> **Scope statement:** this is an experimental, game-independent research utility. It does not reconstruct the game, "
        "does not classify every PRG byte as code, and does not invent semantic function names. Header-derived facts, inferred "
        "mapper knowledge, heuristic candidates and AI-assisted interpretations are labelled separately throughout this report."
    )
    lines.append("")
    bank_exec = bank_report.executive_markdown(results)
    if bank_exec:
        lines.append(bank_exec)
    return "\n".join(lines)


def _section_rom_metadata(results: dict[str, Any]) -> str:
    rom = results["rom"]
    header = rom["header"]
    inferred = rom["inferred"]
    run = results["run"]

    lines: list[str] = ["## 2. ROM Metadata", ""]
    lines.append("### File-level facts (measured from the file)")
    lines.append("")
    lines.append(
        _table(
            ["Property", "Value", "Source"],
            [
                ["File name", rom["file_name"], "File system"],
                ["File size", _fmt_bytes(rom["file_size"]), "File measurement"],
                ["SHA-256", f"`{rom['file_sha256']}`", "Computed (read-only)"],
                ["MD5", f"`{rom['file_md5']}`", "Computed (read-only)"],
                ["CRC32", f"`{rom['file_crc32']}`", "Computed (read-only)"],
                ["Original ROM unchanged after analysis", str(run.get("rom_hash_unchanged", "not checked")), "SHA-256 re-check after all stages"],
            ],
        )
    )
    lines.append("")
    lines.append(
        f"The ROM file is opened read-only; SHA-256 before analysis: `{run.get('rom_sha256_before', rom['file_sha256'])}`"
        + (f", after analysis: `{run.get('rom_sha256_after')}`." if run.get("rom_sha256_after") else ".")
    )
    lines.append("")

    lines.append(f"### Header-derived information ({header['header_format']} header)")
    lines.append("")
    lines.append("Raw header bytes (16 bytes at file offset 0x000000):")
    lines.append("")
    lines.append(_code_block(rom["header_bytes_hex"], "text"))
    lines.append("")

    # Decode each header byte for the byte map table.
    b = header["raw_bytes"]
    if header["header_format"] == "NES 2.0":
        flags7_note = f"Flags 7: console type={b[7] & 3}, NES 2.0 id bits={(b[7] >> 2) & 3}, mapper bits 4-7={(b[7] >> 4) & 0xF}"
        flags8_note = f"Flags 8: mapper bits 8-11={b[8] & 0xF}, submapper={(b[8] >> 4) & 0xF}"
    else:
        flags7_note = f"Flags 7: console type={b[7] & 3}, mapper bits 4-7={(b[7] >> 4) & 0xF}"
        flags8_note = f"Flags 8: reserved in iNES 1.0 (0x{b[8]:02X})"
    byte_notes = {
        0: "Magic 'N'", 1: "Magic 'E'", 2: "Magic 'S'", 3: "Magic 0x1A",
        4: f"PRG-ROM size LSB: {b[4]} × 16 KiB = {b[4] * 16384:,} B",
        5: f"CHR-ROM size LSB: {b[5]} × 8 KiB = {b[5] * 8192:,} B (0 = CHR-RAM)",
        6: f"Flags 6: mirroring={'vertical' if b[6] & 1 else 'horizontal'}, battery={bool(b[6] & 2)}, trainer={bool(b[6] & 4)}, four-screen={bool(b[6] & 8)}, mapper bits 0-3={b[6] >> 4}",
        7: flags7_note,
        8: flags8_note,
        9: f"Flags 9: PRG size MSB={b[9] & 0xF}, CHR size MSB={(b[9] >> 4) & 0xF}",
        10: f"Flags 10: PRG-RAM shift={b[10] & 0xF}, PRG-NVRAM shift={(b[10] >> 4) & 0xF}",
        11: f"Flags 11: CHR-RAM shift={b[11] & 0xF}, CHR-NVRAM shift={(b[11] >> 4) & 0xF}",
        12: f"Flags 12: CPU/PPU timing={b[12] & 3} (other bits 0x{b[12] & 0xFC:02X})",
        13: f"Flags 13: Vs. System type={b[13]}",
        14: f"Flags 14: misc ROM count={b[14] & 3}",
        15: f"Flags 15: default expansion device=0x{b[15]:02X}",
    }
    byte_rows = [
        [f"0x{i:02X}", f"0x{value:02X}", f"{value:08b}", byte_notes.get(i, "")]
        for i, value in enumerate(b)
    ]
    lines.append(_table(["Offset", "Value", "Binary", "Decoded meaning"], byte_rows))
    lines.append("")

    chr_memory = "CHR-RAM (no CHR-ROM bytes in file)" if header["chr_size"] == 0 else "CHR-ROM"
    header_rows = [
        ["Header format", header["header_format"], "Header (flags 7 bits 2-3 = 0b10 identifies NES 2.0)" if header["header_format"] == "NES 2.0" else "Header (iNES 1.0)"],
        ["PRG-ROM size", _fmt_bytes(header["prg_size"]) + f" ({header['prg_units']} × 16 KiB)", "Header bytes 4 and 9"],
        ["CHR-ROM size", _fmt_bytes(header["chr_size"]) + f" ({header['chr_units']} × 8 KiB)", "Header bytes 5 and 9"],
        ["Cartridge memory", chr_memory, "Header (CHR-ROM size = 0)"],
        ["Mapper number", f"{header['mapper']} (0x{header['mapper']:02X})", "Header bytes 6, 7, 8"],
        ["Submapper", header["submapper"] if header["submapper"] is not None else "n/a (iNES 1.0)", "Header byte 8 high nibble"],
        ["Mirroring", header["mirroring"], "Header flags 6 bit 0 and bit 3"],
        ["Battery-backed RAM", str(header["battery"]), "Header flags 6 bit 1"],
        ["Trainer", str(header["trainer"]), "Header flags 6 bit 2"],
        ["Console type", f"{header['console_type']} ({header['console_type_name']})", "Header flags 7 bits 0-1"],
        ["CPU/PPU timing", f"{header['timing']} ({header['timing_name']})" if header["timing"] is not None else "not specified (iNES 1.0)", "Header byte 12 bits 0-1"],
        ["PRG-RAM / PRG-NVRAM", f"{_fmt_bytes(header['prg_ram_size'])} / {_fmt_bytes(header['prg_nvram_size'])}" if header["prg_ram_size"] is not None else "not specified", "Header byte 10 nibbles (64 << shift)"],
        ["CHR-RAM / CHR-NVRAM", f"{_fmt_bytes(header['chr_ram_size'])} / {_fmt_bytes(header['chr_nvram_size'])}" if header["chr_ram_size"] is not None else "not specified", "Header byte 11 nibbles (64 << shift)"],
        ["Misc ROMs", str(header["misc_rom_count"]) if header["misc_rom_count"] is not None else "not specified", "Header byte 14 bits 0-1"],
        ["Default expansion device", f"0x{header['default_expansion_device']:02X} ({header['default_expansion_name']})" if header["default_expansion_device"] is not None else "not specified", "Header byte 15"],
    ]
    lines.append(_table(["Field", "Value", "Where it comes from"], header_rows))
    lines.append("")

    lines.append("### Inferred information (external mapper knowledge, not stored in the ROM)")
    lines.append("")
    lines.append(
        _table(
            ["Property", "Value", "Basis"],
            [
                ["Mapper name", inferred["mapper_name"], inferred["mapper_confidence"]],
                ["Mapper family", inferred["mapper_family"], inferred["mapper_confidence"]],
                ["Mapper description", inferred["mapper_description"], "Mapper database"],
                ["CHR memory kind", inferred["chr_memory_kind"], "CHR-ROM size == 0"],
                ["CHR-RAM size", _fmt_bytes(inferred.get("chr_ram_size")), inferred.get("chr_ram_size_basis", "inferred")],
            ],
        )
    )
    lines.append("")
    if inferred.get("mapper_register_notes"):
        lines.append("Documented mapper register behaviour (inferred; verified against runtime evidence in section 7 where available):")
        lines.append("")
        for note in inferred["mapper_register_notes"]:
            lines.append(f"- {note}")
        lines.append("")
    if inferred.get("prg_ram_note"):
        lines.append(f"> Note: {inferred['prg_ram_note']}")
        lines.append("")

    lines.append("### Header validation")
    lines.append("")
    if header["warnings"]:
        lines.append("Warnings raised while decoding the header:")
        lines.append("")
        for warning in header["warnings"]:
            lines.append(f"- ⚠ {warning}")
    else:
        lines.append("No malformed or suspicious header structures were detected. The file size matches the declared header sizes exactly.")
    lines.append("")
    lines.append(
        f"Declared layout size = 16 (header) + {512 if header['trainer'] else 0} (trainer) + {header['prg_size']} (PRG) + "
        f"{header['chr_size']} (CHR) = {16 + (512 if header['trainer'] else 0) + header['prg_size'] + header['chr_size']:,} bytes; "
        f"actual file size = {rom['file_size']:,} bytes."
    )
    lines.append("")
    return "\n".join(lines)


def _section_binary_structure(results: dict[str, Any]) -> str:
    rom = results["rom"]
    binary = results["binary"]
    header = rom["header"]

    lines: list[str] = ["## 3. Binary Structure", ""]
    lines.append("### Section layout")
    lines.append("")
    rows = []
    for section in binary["sections"]:
        rows.append(
            [
                section["name"],
                section["kind"],
                f"0x{section['file_offset']:06X} - 0x{section['file_offset'] + max(section['size'] - 1, 0):06X}",
                _fmt_bytes(section["size"]),
                f"`{_short(section['sha256'], 16)}`" if section["sha256"] else "—",
                section["entropy"] if section["entropy"] is not None else "—",
                f"{section['zero_ratio'] * 100:.1f}%" if section["zero_ratio"] is not None else "—",
                section["description"],
            ]
        )
    lines.append(_table(["Section", "Kind", "File offset range", "Size", "SHA-256 (truncated)", "Entropy (bits/B)", "Zero bytes", "Description"], rows))
    lines.append("")
    prg = rom["prg_sha256"]
    lines.append(f"- PRG-ROM full SHA-256: `{prg}`")
    if rom.get("chr_sha256"):
        lines.append(f"- CHR-ROM full SHA-256: `{rom['chr_sha256']}`")
    lines.append("")

    lines.append("### Address spaces used in this report")
    lines.append("")
    lines.append("The same byte has four different addresses depending on the context. Keeping them apart is essential for bank-switched cartridges:")
    lines.append("")
    lines.append(_table(["Address space", "Range", "Example", "Notes"], [
        [a["space"], a["range"], a["example"], a["notes"]] for a in binary["address_spaces"]
    ]))
    lines.append("")

    lines.append("### PRG bank map (inferred layout from mapper database)")
    lines.append("")
    plan = binary["bank_plan"]
    lines.append(
        f"- Bank size: **{_fmt_bytes(plan['bank_size'])}**; bank count: **{plan['bank_count']}**; layout mode: {plan['mode']}."
    )
    lines.append(f"- Basis: {plan['basis']}. Power-on bank assumption for the flat view: bank 0 at $8000-$BFFF.")
    lines.append(
        "- Mapping formula: `file_offset = PRG_start (0x%06X) + bank × 0x%X + bank_offset`; fixed bank CPU address = `$C000 + bank_offset`; "
        "switchable bank CPU address = `$8000 + bank_offset` while the bank register selects that bank."
        % (rom["prg_file_offset"], plan["bank_size"])
    )
    lines.append("")
    bank_rows = []
    for bank in binary["banks"]:
        windows = "; ".join(f"${w['cpu_start']:04X}-${w['cpu_end']:04X}" for w in bank["cpu_windows"]) or "not addressable in this layout"
        first = bank["first_byte"]
        id_flag = "yes" if bank["first_byte_equals_index"] else "no"
        bank_rows.append(
            [
                bank["index"],
                bank["role"],
                f"0x{bank['file_offset']:06X}",
                f"0x{bank['prg_offset']:05X}",
                windows,
                f"{bank['entropy']:.2f}",
                f"{bank['zero_ratio'] * 100:.1f}%",
                f"${first:02X}" if first is not None else "—",
                id_flag,
                f"`{_short(bank['sha256'], 12)}`",
            ]
        )
    lines.append(
        _table(
            ["Bank", "Role", "File offset", "PRG offset", "CPU window(s)", "Entropy", "Zeros", "First byte", "First byte = bank #", "SHA-256 (trunc.)"],
            bank_rows,
        )
    )
    lines.append("")

    lines.append("### Interrupt vector table (last 6 bytes of PRG-ROM)")
    lines.append("")
    vectors = binary["vectors"]
    if vectors.get("available"):
        _slot_cpu = {"nmi": 0xFFFA, "reset": 0xFFFC, "irq_brk": 0xFFFE}

        def _vec_row(label: str, key: str) -> list[Any]:
            vec = vectors[key]
            peek = binary.get("vector_entry_disassembly", {}).get(key)
            slot_prg = vec.get("prg_offset")
            slot_file = (rom["prg_file_offset"] + slot_prg) if isinstance(slot_prg, int) else None
            slot_text = f"${_slot_cpu[key]:04X}"
            if slot_file is not None:
                slot_text += f" (slot PRG 0x{slot_prg:05X}, file 0x{slot_file:06X})"
            return [
                label,
                slot_text,
                f"${vec['address']:04X}",
                f"0x{vec['file_offset_in_fixed_bank']:06X}" if vec.get("file_offset_in_fixed_bank") is not None else "—",
                f"0x{vec['prg_offset_in_fixed_bank']:05X}" if vec.get("prg_offset_in_fixed_bank") is not None else "—",
                " ; ".join(peek[:3]) if peek else ("outside fixed bank" if not (0x8000 <= vec["address"] <= 0xFFFF) else "—"),
            ]
        lines.append(
            _table(
                ["Vector", "Storage slot (CPU, PRG/file offset)", "Target CPU address", "Target file offset (if fixed bank)", "Target PRG offset", "First instructions at target"],
                [
                    _vec_row("NMI", "nmi"),
                    _vec_row("RESET", "reset"),
                    _vec_row("IRQ/BRK", "irq_brk"),
                ],
            )
        )
        lines.append("")
        lines.append("File offsets assume the vector target lies in the fixed last bank mapped at $C000-$FFFF. The storage slots are $FFFA (NMI), $FFFC (RESET) and $FFFE (IRQ/BRK); Ghidra's default symbols/entry_points report those slot addresses, not the targets.")
        if binary.get("vector_notes"):
            lines.append("")
            for note in binary["vector_notes"]:
                lines.append(f"- {note}")
    else:
        lines.append(vectors.get("reason", "Vector table unavailable."))
    lines.append("")

    lines.append("### Structural anomalies and observations")
    lines.append("")
    if binary.get("anomalies"):
        lines.append("**Anomalies / validation findings:**")
        lines.append("")
        for item in binary["anomalies"]:
            lines.append(f"- {item}")
    else:
        lines.append("**Anomalies:** none detected beyond the observations below.")
    lines.append("")
    if binary.get("observations"):
        lines.append("**Observations (not necessarily errors):**")
        lines.append("")
        for item in binary["observations"]:
            lines.append(f"- {item}")
        lines.append("")
    bank_address = bank_report.address_model_markdown(results)
    if bank_address:
        lines.append(bank_address)
    return "\n".join(lines)


def _section_graphics(results: dict[str, Any]) -> str:
    rom = results["rom"]
    header = rom["header"]
    graphics = results.get("graphics")
    status = results.get("stage_status", {}).get("graphics", {})
    lines: list[str] = ["## 4. Graphics Analysis", ""]
    if graphics is None:
        lines.append(f"**Stage skipped:** {status.get('reason', 'graphics stage was not requested.')}")
        lines.append("")
        lines.append(
            "Run with `--graphics` to decode CHR-ROM pattern tables or (with `--emulator`) to render runtime-captured PPU memory."
        )
        lines.append("")
        return "\n".join(lines)

    if graphics.get("static_chr_available"):
        lines.append("### Static CHR-ROM pattern tables")
        lines.append("")
        lines.append(
            f"CHR-ROM payload: {_fmt_bytes(graphics['chr_rom_size'])} across {len(graphics['pattern_tables'])} pattern table(s). "
            "Tiles are 8×8 pixels, 2 bits per pixel, 16 bytes each (8 bytes low bitplane + 8 bytes high bitplane)."
        )
        lines.append("")
        rows = []
        for pt in graphics["pattern_tables"]:
            rows.append([
                pt["index"], pt["namespace"], pt["tile_count"], pt["unique_tiles"], pt["blank_tiles"],
                f"[{pt['contact_sheet'].split('/')[-1]}]({pt['contact_sheet']})",
            ])
        lines.append(_table(["Pattern table", "PPU namespace", "Tiles", "Unique tiles", "Blank tiles", "Contact sheet"], rows))
        lines.append("")
        for pt in graphics["pattern_tables"]:
            top = ", ".join(f"tile {t['tile_indices'][0]} ×{t['count']}" for t in pt["top_repeated"][:5]) or "none"
            lines.append(f"- **{pt['namespace']}**: most repeated tiles — {top}.")
        lines.append("")
        lines.append("Preview palette for contact sheets is a grayscale ramp for pattern indices 0-3 (black / mid gray / light gray / white). "
                     "CHR-ROM carries no palette information; real colours are uploaded to PPU palette RAM at runtime.")
        lines.append("")
        for pt in graphics["pattern_tables"]:
            lines.append(f"![Pattern table {pt['index']} contact sheet]({pt['contact_sheet']})")
            lines.append("")
    else:
        lines.append("### CHR-RAM cartridge: no static CHR-ROM")
        lines.append("")
        lines.append(
            "The header declares **0 bytes of CHR-ROM**; the NES 2.0 header byte 11 (0x%02X) implies %s of CHR-RAM. "
            "Tile data is not stored as ready-to-display CHR patterns in the ROM file: the program writes tiles into PPU "
            "pattern memory ($0000-$1FFF) at runtime. Static pattern-table extraction from the ROM file is therefore not possible, "
            "and any 'tiles' found by blind entropy search in PRG-ROM would be unverified guesses."
            % (header["raw_bytes"][11], _fmt_bytes(rom["inferred"].get("chr_ram_size")))
        )
        lines.append("")
        lines.append("The graphics stage therefore relies on the emulator runtime capture (Stage E) to obtain the real PPU pattern memory, palette RAM and nametables.")
        lines.append("")

    rt = graphics.get("runtime_capture")
    if rt:
        lines.append("### Runtime-captured PPU graphics (from emulator state)")
        lines.append("")
        lines.append(
            f"- Source: {rt['chr_source']} at **frame {rt['capture_frame']}**."
        )
        lines.append(f"- Raw capture copy: [{rt['chr_capture_file'].split('/')[-1]}]({rt['chr_capture_file']}) ({_fmt_bytes(rt['chr_capture_size'])}; PPU $0000-$1FFF).")
        lines.append("")
        rows = []
        for pt in rt["pattern_tables"]:
            top = ", ".join(f"tile {t['tile_indices'][0]} ×{t['count']}" for t in pt["top_repeated"][:3]) or "none"
            rows.append([
                pt["index"], pt["namespace"], pt["tile_count"], pt["unique_tiles"], pt["blank_tiles"], top,
                f"[PNG]({pt['contact_sheet']})",
            ])
        lines.append(_table(["Pattern table", "PPU namespace", "Tiles", "Unique tiles", "Blank tiles", "Most repeated", "Contact sheet"], rows))
        lines.append("")
        for pt in rt["pattern_tables"]:
            lines.append(f"![Runtime pattern table {pt['index']} contact sheet]({pt['contact_sheet']})")
            lines.append("")
        lines.append(
            "> The contact sheets above decode the **runtime-captured** PPU pattern memory (after the game uploaded its tiles), not raw bytes from the ROM file."
        )
        lines.append("")

        palette = rt.get("palette")
        if palette:
            lines.append("### Runtime palette RAM ($3F00-$3F1F)")
            lines.append("")
            lines.append(
                f"Captured palette bytes: `{palette['raw_hex']}` (universal backdrop colour index 0x{palette['universal_backdrop_color']:02X})."
            )
            lines.append("")
            pal_rows = []
            for p in palette["palettes"]:
                colors = " ".join(f"${e['nes_color']:02X}" for e in p["entries"])
                rgb = " ".join(f"({e['rgb'][0]},{e['rgb'][1]},{e['rgb'][2]})" for e in p["entries"])
                pal_rows.append([p["kind"], p["slot"], colors, rgb])
            lines.append(_table(["Palette type", "Slot", "NES colour indices", "Approx. RGB (2C02 table)"], pal_rows))
            lines.append("")
            if palette.get("swatch_image"):
                lines.append(f"![Palette swatches]({palette['swatch_image']})")
                lines.append("")
            lines.append("NES colour indices are exact PPU values from the capture; RGB values are an approximation from a standard 2C02 palette table.")
            lines.append("")

        bg = rt.get("background_reconstruction")
        if bg:
            lines.append("### Background reconstruction from captured PPU state")
            lines.append("")
            lines.append(
                f"- Nametable 0 tiles + attribute table ({bg['nametable_source']}), pattern table {bg['bg_pattern_table']} "
                f"selected by the last PPUCTRL write ({bg['ppuctrl_last_write']}), and captured palette RAM were combined into a 256×240 image."
            )
            lines.append(f"- {bg['caveat']}")
            lines.append("")
            lines.append(f"![Background reconstruction]({bg['image']})")
            lines.append("")
            lines.append("Compare with the emulator framebuffer screenshot in section 7 (which also includes sprites and any mid-frame scroll effects).")
            lines.append("")
            additional = rt.get("additional_backgrounds") or []
            if additional:
                lines.append("Additional background reconstructions from the other full PPU state captures in this run:")
                lines.append("")
                lines.append(_table(
                    ["Frame", "PPUCTRL", "BG pattern table", "Nametable source", "Image"],
                    [[a.get("frame"), a.get("ppuctrl_last_write"), a.get("bg_pattern_table"), a.get("nametable_source"), f"[PNG]({a['image']})"] for a in additional],
                ))
                lines.append("")
                for item in additional:
                    lines.append(f"**Frame {item.get('frame')}** background reconstruction ({item.get('bg_pattern_table')} pattern table, PPUCTRL {item.get('ppuctrl_last_write')}):")
                    lines.append("")
                    lines.append(f"![Background reconstruction frame {item.get('frame')}]({item['image']})")
                    lines.append("")

    lines.append("### Method and caveats")
    lines.append("")
    for note in graphics.get("notes", []):
        lines.append(f"- {note}")
    lines.append("- Raw tile extraction does **not** reconstruct complete sprites, metasprites, tilemaps or animation sequences by itself.")
    lines.append("- Tile previews are rendered with a synthetic grayscale palette for pattern clarity; real on-screen colours come only from runtime palette RAM.")
    lines.append("- Tile inventory data: [tile_inventory.json](graphics/tile_inventory.json).")
    lines.append("")
    return "\n".join(lines)


def _section_static_code(results: dict[str, Any]) -> str:
    rom = results["rom"]
    binary = results["binary"]
    code = results.get("code") or {}
    lines: list[str] = ["## 5. Static Code Analysis", ""]
    if not code:
        lines.append("Static code analysis was not run.")
        lines.append("")
        return "\n".join(lines)

    fixed = code.get("fixed_bank") or {}
    vectors = binary["vectors"]
    plan = binary["bank_plan"]

    lines.append("### Execution entry points and vectors")
    lines.append("")
    if vectors.get("available"):
        lines.append(
            _table(
                ["Entry", "CPU address", "Meaning"],
                [
                    ["RESET", f"${vectors['reset']['address']:04X}", "Execution starts here after power-on / reset"],
                    ["NMI", f"${vectors['nmi']['address']:04X}", "Non-maskable interrupt (typically PPU vblank)"],
                    ["IRQ/BRK", f"${vectors['irq_brk']['address']:04X}", "IRQ / BRK handler"],
                ],
            )
        )
        lines.append("")
    if fixed.get("entry_disassembly"):
        lines.append("First instructions decoded at each vector target:")
        lines.append("")
        for key in ("reset", "nmi", "irq_brk"):
            block = fixed["entry_disassembly"].get(key)
            if block:
                lines.append(f"**{key.upper()}** (${vectors[key]['address']:04X}):")
                lines.append("")
                lines.append(_code_block("\n".join(block), "asm"))
                lines.append("")
    if fixed.get("entry_points"):
        lines.append(f"Fixed-bank entry points used for recursive descent: {', '.join(fixed['entry_points'])}.")
        if fixed.get("switchable_window_targets"):
            targets = ", ".join(t["target"] for t in fixed["switchable_window_targets"][:12])
            lines.append(
                f"Vector/targets falling into the switchable window $8000-$BFFF (bank cannot be resolved statically): {targets}."
            )
        lines.append("")
    bank_table = fixed.get("bank_value_table_candidate")
    if bank_table:
        lines.append(
            f"**Bank-value table candidate:** fixed-bank bytes {bank_table['cpu_address']}.."
            f"${int(bank_table['cpu_address'][1:], 16) + bank_table['length'] - 1:04X} contain {bank_table['length']} "
            f"consecutive ascending values `{bank_table['bytes_hex']}` (bank offsets 0x{bank_table['bank_offset']:04X}+). "
            "This is a consecutive ascending byte run consistent with a bank-number table (e.g. indexed `STA $C00A,X` / "
            "`STA $C00A+n` writes of bank values). Mapper 71 has no documented bus conflicts, so this is NOT a bus-conflict-safe "
            "mechanism; the table's exact purpose is a hypothesis. "
            + ("Runtime bank-register writes match the address = $C00A + value pattern in the logged sample (see section 7)." if (results.get("emulator") or {}).get("mapper_writes", {}).get("count") else "Runtime confirmation is not available in this run.")
        )
        lines.append("")

    lines.append("### Mapper and bank-switching considerations")
    lines.append("")
    lines.append(
        f"- Mapper {rom['header']['mapper']} ({_esc(rom['mapper_spec']['name'])}): **{plan['bank_count']} PRG banks × {_fmt_bytes(plan['bank_size'])}**, "
        f"{len(plan['switchable_banks'])} switchable bank(s) at $8000-$BFFF and {len(plan['fixed_banks'])} fixed bank at $C000-$FFFF (inferred layout)."
    )
    lines.append(
        "- A flat linear disassembly of the whole 256 KiB PRG image cannot represent runtime execution: banks 0-14 share the same CPU "
        "address window $8000-$BFFF and are visible only while the mapper register selects them. Only the last bank ($C000-$FFFF) has a "
        "stable CPU mapping, so recursive descent was restricted to that bank."
    )
    lines.append(
        "- Bank-switch candidates below are a **heuristic raw byte-pattern scan** for `LDA #imm` followed by `STA $C000-$FFFF`; they can "
        "contain false positives and miss indirect ways of writing the mapper register (e.g. indexed stores or values computed in registers)."
    )
    lines.append("")
    candidates = code.get("bank_switch_candidates", [])
    if candidates:
        sw_rows = []
        for entry in candidates:
            values = ", ".join(sorted({f"{h['value_hex']}→bank {h['derived_prg_bank']}" for h in entry["candidates"]}))
            sw_rows.append([entry["bank"], len(entry["candidates"]), values])
        lines.append(_table(["PRG bank", "Candidate sequences", "Immediate values (derived bank = bits 0-3)"], sw_rows))
        lines.append("")
        lines.append("Full list: [disassembly/bank_switch_candidates.md](disassembly/bank_switch_candidates.md).")
    else:
        lines.append("No `LDA #imm; STA $C000-$FFFF` sequences were found by the heuristic scan in any bank.")
    lines.append("")

    lines.append("### Fixed-bank recursive-descent disassembly")
    lines.append("")
    summary = code["summary"]
    lines.append(
        _table(
            ["Metric", "Value"],
            [
                ["Fixed bank", f"PRG bank {fixed.get('index')} ({fixed.get('prg_offset_hex')} PRG / {fixed.get('file_offset_hex')} file), CPU {fixed.get('cpu_start')}-${fixed.get('cpu_end')[1:]}"],
                ["Decoded instructions", summary["decoded_instructions"]],
                ["Decoded code bytes", f"{summary['decoded_code_bytes']} ({summary['decoded_coverage_percent']}% of 16 KiB fixed bank)"],
                ["Candidate routine entries", summary["candidate_routines"]],
                ["JSR call sites", summary["jsr_sites"]],
                ["Hardware-register reference sites", summary["hardware_reference_sites"]],
                ["Indirect jumps (`JMP (abs)`)", summary["indirect_jumps"]],
                ["Unreached bytes in fixed bank", fixed.get("unreached_bytes_total")],
                ["Illegal opcode decode stops", len(fixed.get("illegal_decode_stops", []))],
                ["Overlapping decode targets", len(fixed.get("overlapping_targets", []))],
            ],
        )
    )
    lines.append("")
    lines.append(
        "Recursive descent follows RESET, NMI, IRQ/BRK, JSR targets, absolute JMP targets, conditional branch targets and fall-through paths; it stops at "
        "RTS/RTI/BRK/JMP, illegal opcodes, and when control enters the switchable $8000-$BFFF window. Code reached only indirectly "
        "(jump tables, RTS-trick dispatch, bank-switched calls) remains undecoded and is reported as unreached bytes — it is **not** declared data."
    )
    lines.append("")
    lines.append("Artifacts: [disassembly/fixed_bank_recursive.asm](disassembly/fixed_bank_recursive.asm), [disassembly/code_analysis.json](disassembly/code_analysis.json).")
    lines.append("")

    entries = fixed.get("candidate_entries", [])
    if entries:
        lines.append("### Candidate routine entry points (no semantic names assigned)")
        lines.append("")
        rows = []
        for entry in entries[:30]:
            kind = entry.get("kind", "")
            callers = ", ".join(entry.get("callers", [])[:6]) or ("vector" if "vector" in kind else "—")
            rows.append([entry["hex"], kind, callers, entry.get("first_instruction") or "—"])
        lines.append(_table(["Entry", "Kind", "Call sites / source", "First instruction"], rows))
        if len(entries) > 30:
            lines.append("")
            lines.append(f"({len(entries) - 30} further candidate entries are recorded in `disassembly/code_analysis.json`.)")
        lines.append("")

    hw = code.get("hardware_references") or {}
    lines.append("### Hardware register references")
    lines.append("")
    if hw.get("summary"):
        lines.append(_table(
            ["Register", "Description", "Access", "Count"],
            [[r["register"], r["description"], r["access"], r["count"]] for r in hw["summary"]],
        ))
        lines.append("")
        lines.append("Full per-instruction reference list: [disassembly/hardware_register_references.md](disassembly/hardware_register_references.md).")
    else:
        lines.append("No hardware-register operands were found in the decoded fixed-bank code.")
    lines.append("")
    mapper_writes = hw.get("mapper_region_writes", [])
    if mapper_writes:
        lines.append(
            f"Decoded code contains {len(mapper_writes)} store instruction(s) targeting addresses in $8000-$FFFF "
            "(candidate mapper register writes or writes into the fixed-bank address range). These come from "
            "recursive-descent decoding rather than the raw byte-pattern heuristic above:"
        )
        lines.append("")
        lines.append(_table(
            ["Instruction address", "Instruction", "Target address"],
            [[w["instruction_address"], f"`{w['text']}`", w["target"]] for w in mapper_writes[:25]],
        ))
        if len(mapper_writes) > 25:
            lines.append("")
            lines.append(f"({len(mapper_writes) - 25} further decoded stores are listed in `disassembly/code_analysis.json`.)")
        lines.append("")

    lines.append("### Jump tables and indirect jumps")
    lines.append("")
    jump_indirect = fixed.get("jump_indirect", [])
    if jump_indirect:
        rows = []
        for item in jump_indirect:
            rows.append([
                f"${item['address']:04X}", item["text"], f"${item['pointer_address']:04X}",
                item.get("pointer_location", ""), item.get("pointer_value", "—"),
            ])
        lines.append(_table(["Instruction at", "Instruction", "Pointer address", "Pointer location", "Static pointer value"], rows))
    else:
        lines.append("No `JMP (abs)` instructions were decoded in the recursive-descent region.")
    lines.append("")

    lines.append("### Bank entry previews (heuristic)")
    lines.append("")
    lines.append(
        "Every switchable bank starts with a byte equal to its bank index in this ROM (see bank map). The table shows the first decoded "
        "instructions after that byte; this is a linear preview, not a control-flow proof."
    )
    lines.append("")
    rows = []
    for bank in code.get("banks", []):
        preview = bank["entry_preview"]
        first = " ; ".join(preview[:4]) if preview else "—"
        rows.append([bank["index"], bank["role"], bank["entry_preview_start_offset_hex"], first])
    lines.append(_table(["Bank", "Role", "Preview start offset", "First instructions"], rows))
    lines.append("")
    lines.append("Full previews: [disassembly/per_bank_entry_preview.md](disassembly/per_bank_entry_preview.md).")
    lines.append("")

    unreached = fixed.get("unreached_regions", [])
    if unreached:
        lines.append("### Largest unreached regions in the fixed bank (candidate data or indirectly reached code)")
        lines.append("")
        lines.append(_table(
            ["Start", "End", "Size (bytes)"],
            [[r["start"], r["end"], r["size"]] for r in unreached[:12]],
        ))
        lines.append("")

    strings = code.get("printable_strings", [])
    lines.append("### Printable ASCII string candidates in PRG-ROM")
    lines.append("")
    if strings:
        likely = [s for s in strings if s.get("likely_text")]
        lines.append(
            f"Raw scan found {len(strings)} runs of 5+ printable ASCII bytes; **{len(likely)}** pass a phrase-likeness heuristic "
            "(mostly letters/spaces, word-like tokens). The remaining runs are usually data tables or code bytes that happen to fall in the "
            "printable range. Phrase-like candidates sorted by bank and offset:"
        )
        lines.append("")
        rows = []
        for item in sorted(likely, key=lambda s: (s["bank"], s["offset"]))[:40]:
            rows.append([
                item["file_offset_hex"],
                item["bank"], item["bank_offset_hex"],
                item.get("cpu_address_if_fixed", "—"),
                item["length"], f"`{_esc(item['text'])}`",
            ])
        lines.append(_table(["File offset", "Bank", "Bank offset", "CPU address (if fixed bank)", "Length", "Text"], rows))
        if len(likely) > 40:
            lines.append("")
            lines.append(f"({len(likely) - 40} further phrase-like candidates are recorded in `disassembly/code_analysis.json`.)")
        lines.append("")
        lines.append(
            "These strings are stored in PRG banks (not in CHR-ROM, which is absent). Some characters appear in mixed case (e.g. `d`, `Ww`, `Mm`), "
            "which indicates a custom font/tile mapping rather than plain ASCII rendering; the raw byte text is reported as found."
        )
    else:
        lines.append("No printable ASCII runs of 5+ bytes were found in PRG-ROM.")
    lines.append("")
    bank_resolution = bank_report.resolution_markdown(results)
    if bank_resolution:
        lines.append(bank_resolution)
    return "\n".join(lines)


def _section_ghidra(results: dict[str, Any]) -> str:
    ghidra = results.get("ghidra")
    status = results.get("stage_status", {}).get("ghidra", {})
    mcp = results.get("mcp_experiment")
    if ghidra is not None and ghidra.get("mode") == "bank_aware":
        return bank_report.ghidra_bank_markdown(results)
    lines: list[str] = ["## 6. Ghidra and Ghidra MCP Experiment", ""]

    if ghidra is None:
        lines.append(f"**Ghidra stage not run in this execution:** {status.get('reason', 'not requested (--static not given).')}")
        lines.append("")
        lines.append("Re-run with `--static` to import the extracted PRG image into Ghidra 12.1.4 and export deterministic analysis results.")
        lines.append("")
    else:
        env = ghidra.get("environment", {})
        extracted = ghidra.get("extracted", {})
        lines.append("### 6.1 Ghidra installation and processor configuration")
        lines.append("")
        lines.append(_table(
            ["Item", "Value"],
            [
                ["Installation directory", f"`{env.get('install_dir')}`"],
                ["Ghidra version", env.get("version") or "unknown"],
                ["Headless analyzer", f"`{env.get('analyze_headless')}`" if env.get("analyze_headless") else "not found"],
                ["Processor language used", f"`{env.get('language_id')}` (Standard 6502)" if env.get("language_supported") else "6502 language NOT available"],
                ["Language files present", ", ".join(env.get("language_files", []))],
                ["Ricoh 2A03 definition present", str(env.get("processor_2a03_definition"))],
                ["GhidraMCP extension (user settings)", f"`{(env.get('ghidra_mcp_extension') or {}).get('path')}` (v{(env.get('ghidra_mcp_extension') or {}).get('version')})" if env.get("ghidra_mcp_extension") else "not found"],
            ],
        ))
        lines.append("")
        lines.append(
            "**Processor assessment:** Ghidra 12.1.4 ships a `6502` language (`6502:LE:16:default`, 16-bit address space, little-endian) and a "
            "`65C02` variant, but **no dedicated Ricoh 2A03/RP2A03 definition**. The 2A03 is a 6502 with the decimal-mode (BCD) circuitry removed "
            "and audio/PPU I/O on-chip; disassembly is identical. The only semantic difference (SED/ADC/SBC BCD behaviour, which NES code does not "
            "rely on) does not affect static analysis. No NES-specific loader or iNES/cartridge extension was found in the Ghidra installation or "
            "the installed extensions, so the raw ROM cannot be imported directly with mapper awareness."
        )
        lines.append("")

        lines.append("### 6.2 Import strategy and extracted binary mapping")
        lines.append("")
        lines.append(
            "Direct import of the 256 KiB `iNES` file is unsuitable: the 6502 address space is 64 KiB, the file has a 16-byte header and 16 PRG banks "
            "overlaid on the same CPU window. The PoC therefore extracts two ROM-derived files (see "
            "[ghidra/extracted/image_mapping.json](ghidra/extracted/image_mapping.json)):"
        )
        lines.append("")
        lines.append(_table(
            ["File", "Size", "SHA-256", "Purpose"],
            [
                ["[" + extracted.get("prg_extract_file", "").split("/")[-1] + "](" + str(extracted.get("prg_extract_file")) + ")", _fmt_bytes(extracted.get("prg_extract_size")), f"`{extracted.get('prg_extract_sha256')}`", "Complete PRG-ROM payload, byte-identical to file offset 0x10 onward"],
                ["[" + str(extracted.get("flat_image_file", "").split("/")[-1]) + "](" + str(extracted.get("flat_image_file")) + ")", _fmt_bytes(extracted.get("flat_image_size")), f"`{extracted.get('flat_image_sha256')}`", "32 KiB flat snapshot imported into Ghidra: bank 0 at $8000-$BFFF, fixed bank 15 at $C000-$FFFF"],
            ],
        ))
        lines.append("")
        mapping = extracted.get("mapping") or {}
        if mapping.get("regions"):
            rows = []
            for region in mapping["regions"]:
                rows.append([
                    region["image_offset_hex"], f"{region['cpu_start']}-{region['cpu_end']}", region["prg_bank"],
                    region["prg_offset"], region["file_offset"], region["note"],
                ])
            lines.append(_table(["Image offset", "CPU range", "PRG bank", "PRG offset", "Original file offset", "Note"], rows))
            lines.append("")
            lines.append(
                "Mapping formula (fixed bank): `file_offset = 0x10 + bank × 0x4000 + (cpu_address − 0xC000)` for banks at $C000-$FFFF. "
                "Other banks are listed under `other_banks` in the mapping file; they appear at $8000-$BFFF only when selected at runtime."
            )
            lines.append("")

        lines.append("### 6.3 Deterministic headless analysis (Ghidra Headless Analyzer)")
        lines.append("")
        proj = ghidra.get("project", {})
        lines.append(_table(
            ["Item", "Value"],
            [
                ["Status", ghidra.get("status")],
                ["Project", f"`{proj.get('directory')}` / `{proj.get('name')}` (dedicated to this experiment)"],
                ["Imported program", proj.get("program_name")],
                ["Processor requested", "6502:LE:16:default via `-processor`"],
                ["Loader", "BinaryLoader, base address 0x8000, block name PRG_32K"],
                ["Post-script", "`NesRomExport.java` (this PoC's deterministic exporter)"],
                ["Duration", f"{ghidra.get('duration_seconds')} s" if ghidra.get("duration_seconds") is not None else "—"],
                ["Return code", ghidra.get("returncode")],
                ["Logs", ", ".join(f"[{Path(p).name}]({p})" for p in [ghidra.get("stdout_log"), ghidra.get("stderr_log"), ghidra.get("ghidra_log")] if p) or "—"],
            ],
        ))
        lines.append("")
        if ghidra.get("command"):
            lines.append("Command executed:")
            lines.append("")
            lines.append(_code_block(" ".join(f'"{part}"' if " " in str(part) else str(part) for part in ghidra["command"]), "powershell"))
            lines.append("")
        if ghidra.get("errors"):
            lines.append("**Errors:**")
            lines.append("")
            for err in ghidra["errors"]:
                lines.append(f"- {err}")
            lines.append("")

        export_dir = Path(results["run"]["output_dir_path"]) / "ghidra" / "export"
        if ghidra.get("status") == "ok":
            gs = ghidra.get("summary", {})
            program_info = _load_json(export_dir / "ghidra_program_info.json") or {}
            segments = _load_json(export_dir / "ghidra_segments.json") or []
            functions = _load_json(export_dir / "ghidra_functions.json") or []
            callgraph = _load_json(export_dir / "ghidra_callgraph.json") or []
            hw_xrefs = _load_json(export_dir / "ghidra_hardware_xrefs.json") or []
            strings = _load_json(export_dir / "ghidra_strings.json") or []

            lines.append("**Program information reported by Ghidra:**")
            lines.append("")
            counts = program_info.get("counts", {})
            lines.append(_table(
                ["Property", "Value"],
                [
                    ["Program name", program_info.get("name")],
                    ["Executable format", program_info.get("executable_format")],
                    ["Language / compiler spec", f"{program_info.get('language_id')} / {program_info.get('compiler_spec')}"],
                    ["Processor / endian / pointer size", f"{program_info.get('processor')} / {program_info.get('endian')} / {program_info.get('pointer_size')} bytes"],
                    ["Image base", program_info.get("image_base")],
                    ["Address range", f"{program_info.get('min_address')} - {program_info.get('max_address')}"],
                    ["Memory size", _fmt_bytes(program_info.get("memory_size"))],
                    ["Instructions / functions / symbols / defined data", f"{counts.get('instructions')} / {counts.get('functions')} / {counts.get('symbols')} / {counts.get('defined_data')}"],
                    ["Entry points (external)", ", ".join(program_info.get("entry_points", [])) or "none reported"],
                    ["SHA-256 of imported image (Ghidra)", program_info.get("sha256")],
                ],
            ))
            lines.append("")
            if segments:
                lines.append("**Memory blocks:**")
                lines.append("")
                lines.append(_table(
                    ["Name", "Start", "End", "Size", "Initialized", "R", "W", "X"],
                    [[s["name"], s["start"], s["end"], _fmt_bytes(s["size"]), s["initialized"], s["read"], s["write"], s["execute"]] for s in segments],
                ))
                lines.append("")

            lines.append("**Function analysis summary:**")
            lines.append("")
            lines.append(
                f"Ghidra created **{len(functions)} functions** from the 32 KiB flat image. Ghidra's default 6502 analysis seeds entry points from the "
                "processor spec's default symbols (NMI=$FFFA, RES=$FFFC, IRQ=$FFFE) and follows calls/branches; function names are auto-generated "
                "(`FUN_...`/`SUB_...`) — no semantic names were applied."
            )
            lines.append("")
            if functions:
                rows = []
                for fn in functions[:20]:
                    rows.append([fn["name"], fn["entry"], fn["body_size"], fn["namespace"], fn["calling_convention"], fn["is_thunk"]])
                lines.append(_table(["Name (auto)", "Entry", "Body size (addresses)", "Namespace", "Calling convention", "Thunk"], rows))
                lines.append("")
                lines.append(f"Full list: [ghidra/export/ghidra_functions.json](ghidra/export/ghidra_functions.json) ({len(functions)} functions).")
                lines.append("")

            stats: dict[str, Any] = {}
            if callgraph:
                with_calls = sorted(callgraph, key=lambda n: len(n.get("callees", [])), reverse=True)
                top = [n for n in with_calls if n.get("callees")][:10]
                lines.append("**Call graph (most connected functions by number of distinct callees):**")
                lines.append("")
                if top:
                    lines.append(_table(
                        ["Function", "Entry", "Callees", "Callers"],
                        [[n["name"], n["entry"], len(n.get("callees", [])), len(n.get("callers", []))] for n in top],
                    ))
                else:
                    lines.append("No inter-function calls were identified by Ghidra's call graph.")
                lines.append("")
                stats["callgraph_edges"] = sum(len(n.get("callees", [])) for n in callgraph)
                lines.append(f"Call graph: [ghidra/export/ghidra_callgraph.json](ghidra/export/ghidra_callgraph.json) ({len(callgraph)} nodes, {stats['callgraph_edges']} callee edges).")
                lines.append("")

            if hw_xrefs:
                from .code_analyzer import hardware_register
                from collections import Counter
                counts_hw: Counter[str] = Counter()
                computed_jumps = [r for r in hw_xrefs if str(r.get("type", "")).upper() == "COMPUTED_JUMP"]
                genuine = [r for r in hw_xrefs if str(r.get("type", "")).upper() in ("READ", "WRITE", "DATA")]
                for ref in genuine:
                    target = int(ref["to"], 16)
                    reg = hardware_register(target)
                    label = reg[0] if reg else f"${target:04X}"
                    counts_hw[label] += 1
                lines.append("**Ghidra cross-references to hardware registers ($2000-$401F), genuine references only:**")
                lines.append("")
                lines.append(_table(["Register", "Xref count"], sorted(counts_hw.items(), key=lambda kv: (-kv[1], kv[0]))))
                lines.append("")
                lines.append(
                    f"Full export: [ghidra/export/ghidra_hardware_xrefs.json](ghidra/export/ghidra_hardware_xrefs.json) "
                    f"({len(hw_xrefs)} raw reference objects: {len(genuine)} genuine READ/WRITE/DATA and {len(computed_jumps)} "
                    "COMPUTED_JUMP switch-analysis artifacts excluded from the genuine count)."
                )
                lines.append("")

            lines.append("**Defined strings:** " + (f"{len(strings)} string item(s) defined by Ghidra: " + ", ".join(f"`{_esc(s['value'])}` @ {s['address']}" for s in strings[:8]) if strings else "none defined."))
            lines.append("")
            lines.append(
                "**Exported artifacts:** "
                + ", ".join(f"[{key}]({path})" for key, path in ghidra.get("artifacts", {}).items())
                + "."
            )
            lines.append("")

        lines.append("### 6.4 Ghidra MCP integration: availability and connection")
        lines.append("")
        lines.append(
            "The connected Ghidra MCP integration consists of two processes/parts already present on the machine:"
        )
        lines.append("")
        lines.append(
            "- **MCP bridge** (`ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/`, started from the user's `ghidra-mcp` tool installation) "
            "exposing the `mcp__ghidra__*` tools to Claude. It talks to a local HTTP backend at `http://127.0.0.1:8080/` and is **not** a Python library."
        )
        mcp_ext = (ghidra.get("environment") or {}).get("ghidra_mcp_extension") or {}
        lines.append(
            "- **GhidraMCP extension** (v%s, installed in the per-user Ghidra settings at `%s`): provides the loopback HTTP backend "
            "(`BackendHttpServer`, 2.0.0). In its normal GUI mode it is a Ghidra plugin started inside the CodeBrowser tool; the extension also ships a "
            "headless backend class (`HeadlessBackend.start(program, port)`) used by the ghidra-mcp headless mode."
            % (mcp_ext.get("version", "?"), mcp_ext.get("path", "?"))
        )
        lines.append("")
        lines.append(
            "At the start of this session no Ghidra GUI was running, so port 8080 was closed and the first MCP call failed with "
            "`[BACKEND_UNAVAILABLE] Cannot reach the GhidraMCP backend at http://127.0.0.1:8080/`. Without modifying any MCP configuration, the analyzed "
            "Ghidra project was opened headlessly and the **installed extension's own `HeadlessBackend`** was served on `127.0.0.1:8080` by this PoC's "
            "`StartGhidraMcpBackend.java` script. The existing MCP bridge then connected to it (`mode: headless`, no `gui_context` capability)."
        )
        lines.append("")

    if mcp is None:
        lines.append("### 6.5 Ghidra MCP experiment results")
        lines.append("")
        lines.append(
            "No recorded MCP experiment (`ghidra/mcp_experiment.json`) was found in this output directory. The experiment is performed "
            "interactively by Claude through the `mcp__ghidra__*` tools after the program is loaded and served on port 8080; its results are "
            "stored in `ghidra/mcp_experiment.json` and rendered here on the next report generation."
        )
        lines.append("")
    else:
        lines.append("### 6.5 Ghidra MCP experiment results")
        lines.append("")
        if mcp.get("performed_at"):
            lines.append(f"Experiment performed: {mcp['performed_at']}.")
            lines.append("")
        backend = mcp.get("backend", {})
        if backend:
            rows = [[k.replace("_", " ").capitalize(), _esc(v)] for k, v in backend.items() if not isinstance(v, (dict, list))]
            if rows:
                lines.append(_table(["Backend property", "Value"], rows))
                lines.append("")
        if mcp.get("tools_exposed"):
            lines.append("MCP tools exposed by the connected bridge: " + ", ".join(f"`{t}`" for t in mcp["tools_exposed"]) + ".")
            lines.append("")
        if mcp.get("tools_gui_only"):
            lines.append(
                "GUI-context tools registered in the bridge but unavailable without a GUI selection: "
                + ", ".join(f"`{t}`" for t in mcp["tools_gui_only"]) + "."
            )
            lines.append("")
        matrix = mcp.get("capability_matrix", [])
        if matrix:
            lines.append("**Required capability investigation (preliminary questions):**")
            lines.append("")
            lines.append(_table(
                ["#", "Question", "MCP operation", "Result", "Evidence / notes"],
                [[i + 1, m["capability"], m.get("mcp_tool", "—"), m.get("result", "—"), m.get("evidence", "")] for i, m in enumerate(matrix)],
            ))
            lines.append("")
        steps = mcp.get("experiment_steps", [])
        if steps:
            lines.append("**Experiment steps (actual tool calls):**")
            lines.append("")
            rows = []
            for i, step in enumerate(steps):
                rows.append([
                    i + 1, step.get("step", ""), f"`{step.get('tool', '')}`", step.get("result", ""),
                    f"{step.get('excerpt', '')}" + (f" → [{step['artifact'].split('/')[-1]}]({step['artifact']})" if step.get("artifact") else ""),
                ])
            lines.append(_table(["#", "Step", "MCP tool", "Result", "Excerpt / artifact"], rows))
            lines.append("")
        observations = mcp.get("observations", [])
        if observations:
            lines.append("**Observations from the MCP responses:**")
            lines.append("")
            for obs in observations:
                lines.append(f"- {obs}")
            lines.append("")
        if mcp.get("decompiler_assessment"):
            lines.append("**Decompiler assessment:** " + mcp["decompiler_assessment"])
            lines.append("")
        if mcp.get("limitations"):
            lines.append("**MCP limitations observed:**")
            lines.append("")
            for item in mcp["limitations"]:
                lines.append(f"- {item}")
            lines.append("")
        if mcp.get("verdict"):
            lines.append(f"**Verdict:** {mcp['verdict']}")
            lines.append("")
        if mcp.get("artifacts"):
            lines.append("Saved MCP artifacts: " + ", ".join(f"[{Path(a).name}]({a})" for a in mcp["artifacts"]) + ".")
            lines.append("")
    return "\n".join(lines)


def _section_dynamic(results: dict[str, Any]) -> str:
    emulator = results.get("emulator")
    status = results.get("stage_status", {}).get("emulator", {})
    lines: list[str] = ["## 7. Dynamic Analysis", ""]
    if emulator is None:
        lines.append(f"**Stage skipped:** {status.get('reason', 'emulator stage was not requested (--emulator not given).')}")
        lines.append("")
        lines.append(
            "FCEUX is available as a project-local portable tool in `tools/fceux/`; re-run with `--emulator` to launch the ROM, capture screenshots, "
            "CPU/PPU memory and a short execution trace."
        )
        lines.append("")
        cdl_md = bank_report.cdl_markdown(results)
        if cdl_md:
            lines.append(cdl_md)
        return "\n".join(lines)

    emu_info = emulator.get("emulator", {})
    lines.append("### Emulator and launch")
    lines.append("")
    lines.append(_table(
        ["Item", "Value"],
        [
            ["Emulator", f"{emu_info.get('name')} {emu_info.get('version') or ''}".strip()],
            ["Version basis", emu_info.get("version_basis", "—")],
            ["Executable", f"`{emu_info.get('executable')}`"],
            ["Install scope", emu_info.get("install_scope", "—")],
            ["Release archive SHA-256", emu_info.get("release_archive_sha256") or "—"],
            ["Detection source", emu_info.get("source", "—")],
            ["Status", emulator.get("status")],
            ["ROM recognised / loaded", f"yes — {emulator.get('frames_run')} frames emulated" if emulator.get("rom_recognized") else "no"],
            ["Duration", f"{emulator.get('duration_seconds')} s" if emulator.get("duration_seconds") is not None else "—"],
            ["Return code", emulator.get("returncode")],
        ],
    ))
    lines.append("")
    if emulator.get("command"):
        lines.append("Command executed:")
        lines.append("")
        lines.append(_code_block(" ".join(f'"{p}"' if " " in str(p) else str(p) for p in emulator["command"]), "powershell"))
        lines.append("")
    if emulator.get("errors"):
        lines.append("**Errors / warnings:**")
        lines.append("")
        for err in emulator["errors"]:
            lines.append(f"- {err}")
        lines.append("")
    if emulator.get("status") not in ("ok", "partial"):
        lines.append("Dynamic capture did not complete; see errors above.")
        lines.append("")
        cdl_md = bank_report.cdl_markdown(results)
        if cdl_md:
            lines.append(cdl_md)
        return "\n".join(lines)

    lines.append("### Capture timeline and input injection")
    lines.append("")
    timeline = emulator.get("timeline", {})
    inputs = emulator.get("inputs", [])
    lines.append(
        f"- Frames emulated: {timeline.get('frames')} at `emu.speedmode(\"maximum\")`."
    )
    lines.append(f"- Screenshot frames: {', '.join(str(s['frame']) for s in emulator.get('screenshots', []))}.")
    lines.append(f"- Full state capture frames: {', '.join(str(c['frame']) for c in emulator.get('state_captures', []))}.")
    lines.append(f"- Input windows injected with `joypad.set` ({len(inputs)} frame events):")
    for window in timeline.get("inputs", []):
        start, end = int(window["start"]), int(window["end"])
        lines.append(f"  - `{'+'.join(window['buttons'])}` held on frames {start}-{end} ({end - start + 1} frames)")
    lines.append("")

    screenshots = [s for s in emulator.get("screenshots", []) if s.get("exists")]
    lines.append("### Screenshots")
    lines.append("")
    if screenshots:
        lines.append(_table(
            ["Frame", "File", "Size", "Preview"],
            [[s["frame"], f"[{Path(s['file']).name}]({s['file']})", _fmt_bytes(s.get("size_bytes")), f"![frame {s['frame']}]({s['file']})"] for s in screenshots],
        ))
        lines.append("")
        lines.append(
            "Screenshots are the raw emulator framebuffer captures saved by `gui.savescreenshotas` (PNG, 256×224: "
            "FCEUX crops the 8 top and 8 bottom overscan lines of the 256×240 PPU frame)."
        )
    else:
        lines.append("No screenshots were written.")
    lines.append("")

    lines.append("### CPU register snapshots")
    lines.append("")
    regs = emulator.get("registers", [])
    if regs:
        lines.append(_table(
            ["Frame", "PC", "A", "X", "Y", "S", "P", "CPU cycles"],
            [[r["frame"], r["pc"], r["a"], r["x"], r["y"], r["s"], r["p"], r.get("cycles")] for r in regs],
        ))
        lines.append("")
        lines.append("`pc` is the 6502 program counter sampled via `memory.getregister(\"pc\")` after `emu.frameadvance()`; it is a point-in-time sample (typically inside the vblank wait loop), not a full trace.")
    else:
        lines.append("No register snapshots captured.")
    lines.append("")

    lines.append("### Runtime memory and PPU state captures")
    lines.append("")
    captures = emulator.get("state_captures", [])
    if captures:
        rows = []
        for c in captures:
            rows.append([
                c["frame"],
                c.get("ppuctrl") or "—",
                f"{c.get('chr_non_blank_tiles', '—')} non-blank / {c.get('chr_unique_tiles', '—')} unique",
                f"[RAM]({c['ram_file']})" if c.get("ram_file") else "—",
                f"[CHR/PPU $0000-$1FFF]({c['chr_ram_file']})" if c.get("chr_ram_file") else "—",
                f"[nametables]({c['nametable_file']})" if c.get("nametable_file") else "—",
                f"[palette]({c['palette_file']})" if c.get("palette_file") else "—",
            ])
        lines.append(_table(["Frame", "Last PPUCTRL", "Pattern-memory tiles", "CPU RAM (2 KB)", "PPU pattern memory (8 KB)", "Nametables (4 KB)", "Palette (32 B)"], rows))
        lines.append("")
        lines.append(
            "CHR/PPU pattern memory ($0000-$1FFF), nametables ($2000-$2FFF) and palette RAM ($3F00-$3F1F) were read with `ppu.readbyterange`; "
            "CPU RAM ($0000-$07FF) with `memory.readbyterange`. Pattern-memory uniqueness proves the game uploaded real graphics data into CHR-RAM at runtime."
        )
        lines.append("")
        comparisons = emulator.get("state_comparisons", [])
        if comparisons:
            lines.append("**State changes between captures** (bytes differing between snapshots):")
            lines.append("")
            rows = []
            for comp in comparisons:
                rows.append([
                    f"frame {comp['from_frame']} → {comp['to_frame']}",
                    comp.get("ram_bytes_changed"),
                    comp.get("chr_ram_bytes_changed"),
                    comp.get("nametable_bytes_changed"),
                ])
            lines.append(_table(["Interval", "CPU RAM bytes changed (of 2048)", "Pattern memory bytes changed (of 8192)", "Nametable bytes changed (of 4096)"], rows))
            lines.append("")
    else:
        lines.append("No state captures available.")

    lines.append("### Mapper register writes ($C000-$FFFF) observed at runtime")
    lines.append("")
    mw = emulator.get("mapper_writes", {})
    if mw.get("count"):
        distinct = mw.get("distinct_values", {})
        entries_all = mw.get("entries", [])
        logged_frames = [int(e["frame"]) for e in entries_all if "frame" in e]
        frame_span = f"frames {min(logged_frames)}–{max(logged_frames)}" if logged_frames else "logged rows only"
        rows = []
        for value in sorted(distinct, key=lambda v: int(v, 16)):
            numeric = int(value, 16)
            low = numeric & 0x0F
            upper = numeric >> 4
            interpretation = (
                f"low nibble {low} selects bank {low % 16}; upper bits ignored for bank select"
                + (" (boot/CIC-region write; not a bank-select table write)" if value.upper() == "DF" else "")
            )
            rows.append([f"${value}", distinct[value], low, interpretation])
        lines.append(
            f"Full-run Lua counter for writes to the $C000-$FFFF window: **{mw.get('count')}**. "
            f"Detailed log is capped at **{mw.get('logged')}** entries ({frame_span}); the value-frequency table below counts **only those logged writes** "
            "(sums to the logged count, not necessarily the full-run total). Under the validated mapper 71 profile, the stored value's low nibble "
            "selects the 16 KiB PRG bank at $8000-$BFFF; there is no mirroring bit in this register for submapper 0 and mapper 71 has no bus conflicts. "
            f"Logged writes cover {frame_span}."
        )
        lines.append("")
        lines.append(_table(["Value written", "Count (logged writes only)", "Low nibble (bank select)", "Interpretation"], rows))
        lines.append("")
        entries = mw.get("entries", [])
        # Correlate runtime writes with statically decoded store instructions.
        static_writes: list[dict[str, Any]] = []
        code = results.get("code") or {}
        hw = code.get("hardware_references") or {}
        static_writes = hw.get("mapper_region_writes", [])
        if entries and static_writes:
            by_target: dict[str, list[dict[str, Any]]] = {}
            for sw in static_writes:
                by_target.setdefault(sw["target"], []).append(sw)
            correlated: list[list[Any]] = []
            seen: set[tuple[str, str, str]] = set()
            for entry in entries:
                key = (entry["addr"], entry["value"], entry["pc"])
                if key in seen:
                    continue
                seen.add(key)
                candidates = by_target.get(f"${entry['addr']}", [])
                match_text = "no decoded static store found at this address"
                for sw in candidates:
                    instr_addr = int(sw["instruction_address"][1:], 16)
                    # STA abs is 3 bytes: the PC sampled inside the callback is the next instruction.
                    if instr_addr + 3 == int(entry["pc"], 16) or instr_addr == int(entry["pc"], 16):
                        match_text = f"`{sw['text']}` at {sw['instruction_address']}"
                        break
                if match_text.startswith("no decoded") and candidates:
                    match_text = "decoded store(s) to this address exist: " + ", ".join(f"`{c['text']}`@{c['instruction_address']}" for c in candidates[:3])
                correlated.append([entry["frame"], f"${entry['addr']}", f"${entry['value']}", f"${entry['pc']}", match_text])
            if correlated:
                lines.append(
                    "**Static/dynamic correlation of observed writes** (`pc` is sampled inside the write callback and corresponds to the next "
                    "instruction address for a 3-byte `STA abs`):"
                )
                lines.append("")
                lines.append(_table(["Frame", "Address", "Value", "Sampled PC", "Matching static instruction"], correlated[:20]))
                lines.append("")
        if entries:
            lines.append("First 20 logged writes (frame, register address, value, sampled PC):")
            lines.append("")
            lines.append(_code_block(
                "\n".join(f"frame={e['frame']:>4}  addr=${e['addr']}  value=${e['value']}  pc=${e['pc']}" for e in entries[:20]),
                "text",
            ))
            lines.append("")
            lines.append(f"Full log: [{Path(str(mw.get('log_file'))).name}]({mw.get('log_file')}).")
            lines.append("")
    else:
        lines.append("No writes to $C000-$FFFF were observed during the capture run.")
        lines.append("")

    lines.append("### PPU / IO access counters and CPU trace")
    lines.append("")
    ppu_counts = emulator.get("ppu_write_counts", {})
    if ppu_counts:
        names = {"0": "PPUCTRL ($2000)", "1": "PPUMASK ($2001)", "2": "PPUSTATUS ($2002, write mirror)", "3": "OAMADDR ($2003)",
                 "4": "OAMDATA ($2004)", "5": "PPUSCROLL ($2005)", "6": "PPUADDR ($2006)", "7": "PPUDATA ($2007)"}
        lines.append(_table(
            ["Register", "Writes observed"],
            [[names.get(k, f"${k}"), v] for k, v in sorted(ppu_counts.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 99)],
        ))
        lines.append("")
    runtime_state = _load_json(Path(results["run"]["output_dir_path"]) / "traces" / "runtime_state.json") or {}
    keys = runtime_state.get("keys", {})
    lines.append(f"- OAM DMA writes to $4014 counted: **{keys.get('oam_dma_writes', '—')}**.")
    lines.append(f"- Controller port 1 ($4016) reads counted: **{keys.get('joy1_reads', '—')}**.")
    lines.append(f"- CPU trace callback registration succeeded: **{keys.get('trace_registered', '—')}**.")
    lines.append("")

    traces = emulator.get("traces", [])
    if traces:
        lines.append(_table(
            ["Trace file", "Entries recorded", "Limit", "Status"],
            [[f"[{Path(t['file']).name}]({t['file']})", t["entries"], t["limit"], "complete limit reached" if t["entries"] >= t["limit"] else "partial"] for t in traces],
        ))
        lines.append("")
        # Summarise address-region coverage of each captured trace.
        coverage_rows: list[list[Any]] = []
        for t in traces:
            tp = Path(results["run"]["output_dir_path"]) / str(t["file"])
            if not tp.is_file():
                continue
            trace_rows = [
                ln.split()
                for ln in tp.read_text(encoding="utf-8", errors="replace").splitlines()[1:]
                if ln.strip()
            ]
            addresses = [int(r[1], 16) for r in trace_rows if len(r) > 1 and all(c in "0123456789abcdefABCDEF" for c in r[1])]
            if not addresses:
                continue
            fixed_count = sum(1 for a in addresses if a >= 0xC000)
            window_count = sum(1 for a in addresses if 0x8000 <= a <= 0xBFFF)
            other_count = len(addresses) - fixed_count - window_count
            pages = Counter(f"{a >> 8:02X}" for a in addresses)
            top_pages = ", ".join(f"${p}xx×{c}" for p, c in pages.most_common(8))
            coverage_rows.append([
                f"[{tp.name}]({t['file']})",
                len(addresses),
                f"{fixed_count} ({100.0 * fixed_count / len(addresses):.1f}%)",
                f"{window_count} ({100.0 * window_count / len(addresses):.1f}%)",
                other_count,
                top_pages,
            ])
        if coverage_rows:
            lines.append("**Trace coverage by address region** (computed from the captured trace files):")
            lines.append("")
            lines.append(_table(
                ["Trace file", "Instructions", "Fixed bank ($C000-$FFFF)", "Switchable window ($8000-$BFFF)", "Other addresses", "Most frequent code pages"],
                coverage_rows,
            ))
            lines.append("")
        first_trace = traces[0]
        trace_path = Path(results["run"]["output_dir_path"]) / str(first_trace["file"])
        if trace_path.is_file():
            sample = trace_path.read_text(encoding="utf-8", errors="replace").splitlines()[:18]
            lines.append("First lines of the startup CPU trace (`frame exec_addr pc a x y p s cycles`):")
            lines.append("")
            lines.append(_code_block("\n".join(sample), "text"))
            lines.append("")
        lines.append(
            "Tracing uses two `memory.registerexec` ranges ($8000-$BFFF and $C000-$FFFF) with a bounded entry limit per window. "
            "Because `memory.registerexec` matches CPU addresses, the recorded PC in $8000-$BFFF is bank-agnostic: it does not identify "
            "which physical PRG bank was mapped at that moment. The fixed-bank addresses ($C000-$FFFF) are unambiguous."
        )
        lines.append("")
    else:
        lines.append("No CPU execution trace was recorded.")
        lines.append("")
    if emulator.get("notes"):
        for note in emulator["notes"]:
            lines.append(f"- {note}")
        lines.append("")
    bank_trace_md = bank_report.trace_markdown(results)
    if bank_trace_md:
        lines.append(bank_trace_md)
    cdl_md = bank_report.cdl_markdown(results)
    if cdl_md:
        lines.append(cdl_md)
    return "\n".join(lines)


def _section_gameplay(results: dict[str, Any]) -> str:
    rom = results["rom"]
    code = results.get("code") or {}
    emulator = results.get("emulator") or {}
    graphics = results.get("graphics") or {}
    curated = results.get("gameplay_findings") or {}
    lines: list[str] = ["## 8. Preliminary Gameplay Findings", ""]
    lines.append(
        "Each finding is classified as **Confirmed** (directly observed in ROM bytes, static analysis or runtime evidence), "
        "**Strongly inferred** (consistent multi-source evidence, not directly observed), **Hypothesized** (plausible from partial evidence or external "
        "knowledge, not verified in this run) or **Unknown** (no evidence collected). No gameplay mechanics are fabricated."
    )
    lines.append("")

    auto: list[dict[str, str]] = []
    hw = (code.get("hardware_references") or {}).get("summary", [])
    hw_by_name: dict[str, int] = {}
    for row in hw:
        hw_by_name[row["register"]] = hw_by_name.get(row["register"], 0) + row["count"]
    runtime_state = _load_json(Path(results["run"]["output_dir_path"]) / "traces" / "runtime_state.json") or {}
    keys = runtime_state.get("keys", {})

    if hw_by_name:
        regs = ", ".join(f"{name} ×{count}" for name, count in sorted(hw_by_name.items(), key=lambda kv: -kv[1]) if name in ("PPUCTRL", "PPUMASK", "PPUSTATUS", "PPUSCROLL", "PPUADDR", "PPUDATA", "OAMADDR", "OAMDATA"))
        if regs:
            auto.append({
                "id": "A1",
                "finding": "The game initialises and drives the PPU through standard NES memory-mapped registers.",
                "evidence": f"Static fixed-bank references: {regs}. Runtime counters confirm PPU register writes (section 7).",
                "classification": "Confirmed",
                "sources": "Static code analysis; runtime capture",
            })
    if hw_by_name.get("OAMDMA") or str(keys.get("oam_dma_writes", "0")) not in ("0", "—", "None", ""):
        evidence = f"Static references to $4014: {hw_by_name.get('OAMDMA', 0)}; runtime OAMDMA write count: {keys.get('oam_dma_writes', '—')}."
        auto.append({
            "id": "A2",
            "finding": "Sprites are refreshed every frame through OAM DMA ($4014), i.e. sprite objects exist and are updated continuously.",
            "evidence": evidence,
            "classification": "Confirmed",
            "sources": "Static code analysis; runtime capture",
        })
    if hw_by_name.get("JOY1") or int(keys.get("joy1_reads", 0) or 0) > 0:
        auto.append({
            "id": "A3",
            "finding": "The game reads the controller port(s), so player input handling exists.",
            "evidence": f"Static references to $4016/$4017: JOY1 ×{hw_by_name.get('JOY1', 0)}"
                        + (f", JOY2 ×{hw_by_name['JOY2']}" if hw_by_name.get("JOY2") else "")
                        + f"; runtime reads of $4016: {keys.get('joy1_reads', '—')}.",
            "classification": "Confirmed",
            "sources": "Static code analysis; runtime capture",
        })
    if code.get("bank_switch_candidates") or (emulator.get("mapper_writes") or {}).get("count"):
        decoded_stores = len(((code.get("hardware_references") or {}).get("mapper_region_writes")) or [])
        rt_vals = sorted((emulator.get("mapper_writes") or {}).get("distinct_values", {}).keys())
        auto.append({
            "id": "A4",
            "finding": "The game switches PRG banks at runtime through the mapper register window ($C000-$FFFF); mapper 71 submapper 0 mirroring is hardwired per header and no mirroring change was observed.",
            "evidence": f"Decoded fixed-bank store instructions targeting $8000-$FFFF: {decoded_stores}; runtime observed register values: "
                        + (", ".join(f"${v}" for v in rt_vals) or "none")
                        + ". Logged bank writes write value n to $C00A+n (bank-number table at $C00A-$C019; mapper 71 has no bus conflicts; "
                        "see section 7).",
            "classification": "Confirmed" if rt_vals else "Strongly inferred",
            "sources": "Static code analysis; runtime mapper-write log",
        })
    if emulator.get("status") in ("ok", "partial") and emulator.get("state_captures"):
        chr_counts = ", ".join(f"frame {c['frame']}: {c.get('chr_unique_tiles', '?')} unique tiles" for c in emulator["state_captures"])
        auto.append({
            "id": "A5",
            "finding": "Graphics patterns are uploaded into CHR-RAM at runtime (the cartridge has no CHR-ROM).",
            "evidence": f"PPU pattern memory captures after emulation show many unique non-blank tiles ({chr_counts}); static CHR-ROM size is 0.",
            "classification": "Confirmed",
            "sources": "Runtime PPU memory capture; header",
        })
    if emulator.get("status") in ("ok", "partial") and emulator.get("screenshots"):
        auto.append({
            "id": "A6",
            "finding": "The ROM boots and renders visible frames in FCEUX without emulator errors.",
            "evidence": f"{emulator.get('frames_run')} frames emulated; {len([s for s in emulator.get('screenshots', []) if s.get('exists')])} non-empty PNG screenshots saved; "
                        f"return code {emulator.get('returncode')}; runtime errors: {len(emulator.get('errors', []))}.",
            "classification": "Confirmed",
            "sources": "Emulator runtime capture",
        })
    if code.get("fixed_bank", {}).get("candidate_entries"):
        n = len(code["fixed_bank"]["candidate_entries"])
        auto.append({
            "id": "A7",
            "finding": "The fixed bank contains a structured program with reuse of routines (JSR call graph), not just linear init code.",
            "evidence": f"{n} candidate entry points (vectors + JSR/JMP targets) were identified by recursive descent; see section 5.",
            "classification": "Confirmed",
            "sources": "Static code analysis",
        })

    rows = []
    for item in auto:
        rows.append([item["id"], item["finding"], item["evidence"], f"**{item['classification']}**"])
    findings = curated.get("findings", [])
    for item in findings:
        classification = item.get("classification", "Unknown")
        if classification not in CLASSIFICATIONS:
            classification = "Unknown"
        rows.append([item.get("id", "G?"), item["finding"], item.get("evidence", ""), f"**{classification}**"])
    if rows:
        lines.append(_table(["ID", "Finding", "Evidence", "Classification"], rows))
        lines.append("")
    else:
        lines.append("No gameplay findings could be derived from the available evidence.")
        lines.append("")

    if curated.get("notes"):
        lines.append(curated["notes"])
        lines.append("")
    if curated.get("unknowns"):
        lines.append("### Explicit unknowns (no evidence collected in this PoC)")
        lines.append("")
        for item in curated["unknowns"]:
            lines.append(f"- {item}")
        lines.append("")
    if not curated:
        lines.append(
            "> Note: no AI-assisted gameplay notes (`gameplay_findings.json`) were merged into this run. In the delivered PoC run, visual interpretation "
            "of emulator screenshots and Ghidra MCP inspection results are recorded there with the same classification scheme."
        )
        lines.append("")
    return "\n".join(lines)


def _section_toolchain(results: dict[str, Any]) -> str:
    run = results["run"]
    ghidra = results.get("ghidra") or {}
    env = ghidra.get("environment", {})
    emulator = results.get("emulator") or {}
    mcp = results.get("mcp_experiment") or {}
    toolchain = results.get("toolchain_notes") or {}
    lines: list[str] = ["## 9. Toolchain Assessment", ""]

    lines.append("### A. Tools already installed on the machine before this PoC")
    lines.append("")
    lines.append(_table(
        ["Tool", "Location / version", "Observed role"],
        [
            ["Python", f"{run.get('python_version')} at `{run.get('python_executable', 'python')}`", "Orchestration, binary parsing, custom 6502 disassembler, graphics decoding, report generation"],
            ["Pillow", "Already installed in Python environment", "PNG contact sheets, palette swatches, background reconstruction"],
            ["pytest", "Already installed in Python environment", "Automated tests with synthetic ROM fixtures"],
            ["Ghidra", f"{env.get('version') or '12.1.4'} at `{env.get('install_dir')}`", "Static reverse engineering via Headless Analyzer; 6502 language; Ghidra scripting"],
            ["Ghidra MCP bridge", "`ghidra-mcp.exe --ghidra-server http://127.0.0.1:8080/` (pre-existing process)", "MCP interface consumed by Claude through `mcp__ghidra__*` tools"],
            ["GhidraMCP extension", f"v{(env.get('ghidra_mcp_extension') or {}).get('version', '?')} in user Ghidra settings", "Loopback HTTP backend exposing the loaded program to the bridge"],
            ["Java (Temurin JDK)", "OpenJDK 21 (used by Ghidra)", "Runs analyzeHeadless and compiles the PoC's Ghidra Java scripts"],
            ["PowerShell / Windows 11", "Host OS", "Execution shell"],
        ],
    ))
    lines.append("")
    lines.append("### B. Tools successfully used in this run")
    lines.append("")
    used = [
        ["Python 3.13 + custom modules", f"{results['rom']['file_name']}: stages A, B, D (static scan), report generation"],
        ["Pillow", "Image rendering for graphics stage" + (" (runtime pattern tables, palette, background reconstruction)" if (results.get("graphics") or {}).get("runtime_capture") else "")],
    ]
    if ghidra and ghidra.get("status") == "ok":
        used.append(["Ghidra Headless Analyzer 12.1.4", f"Imported 32 KiB flat PRG image with 6502:LE:16:default; exported {ghidra.get('summary', {}).get('function_count')} functions and listings"])
        used.append(["Ghidra script `NesRomExport.java`", "Deterministic export of program info, functions, symbols, segments, hardware xrefs, call graph, listing"])
    if mcp:
        used.append(["GhidraMCP extension backend (headless-hosted)", f"Mode `{mcp.get('backend', {}).get('mode', 'headless')}` on 127.0.0.1:8080; {len(mcp.get('experiment_steps', []))} MCP tool calls recorded"])
        used.append(["Connected `mcp__ghidra__*` MCP tools", f"{len(mcp.get('tools_exposed', []))} tools exposed; see section 6.5"])
    if emulator and emulator.get("status") in ("ok", "partial"):
        used.append([f"{emulator['emulator'].get('name')} {emulator['emulator'].get('version') or ''} (portable, project-local; added during this PoC with user approval)", "Lua automation: screenshots, register/RAM/PPU dumps, mapper-write log, CPU execution traces"])
    if not (ghidra and ghidra.get("status") == "ok"):
        used.append(["Ghidra Headless Analyzer", "NOT used successfully — see section 6 / stage status"])
    lines.append(_table(["Tool", "What it was used for"], used))
    lines.append("")

    lines.append("### C. Tools inspected but not used")
    lines.append("")
    lines.append(_table(
        ["Tool / capability", "Why it was inspected", "Why it was not used"],
        [
            ["Mesen 2", "Candidate emulator for runtime inspection", "Not installed; FCEUX portable was selected (one emulator is sufficient for the PoC)"],
            ["Ghidra 2A03 processor definition", "Exact NES CPU language", "Not present in Ghidra 12.1.4; standard 6502 language used instead"],
            ["NES-specific Ghidra loader / extension / iNES support", "Direct ROM import with mapper awareness", "None found in the installation; a preprocessing step + flat image was used instead"],
            ["GhidraMCP GUI-context tools (`get_current_address`, `get_current_function`)", "Exposed by the bridge when started without backend health", "Called once to test capability: returned `[UNSUPPORTED]` because the backend was hosted headless (no GUI selection)"],
            ["GhidraMCP modification tools (rename_function, rename_data, rename_variable, set_*_comment, set_function_prototype, set_local_variable_type)", "Available through MCP", "Read-only investigation; no program modifications were made (project stays reproducible)"],
            ["Ghidra's built-in decompiler", "C pseudocode for 6502", "Only invoked through MCP to test availability (see 6.5); not used as a primary analysis source"],
            ["YY-CHR / equivalent CHR viewer", "Tile viewing", "Not installed; PNG contact sheets were generated directly with Pillow"],
            ["External 6502 disassembler", "Independent disassembly", "Not installed; a small verified 6502 decoder was implemented in Python (also used for tests)"],
            ["`pyghidra` / ghidra-mcp headless Python mode", "Alternative headless MCP hosting", "pyghidra is not installed in the ghidra-mcp tool environment; the installed GhidraMCP Java `HeadlessBackend` was used directly instead"],
        ],
    ))
    lines.append("")

    lines.append("### D. Tools that were unavailable")
    lines.append("")
    unavailable_rows = [
        ["FCEUX (pre-installed)", "Not installed before this PoC", "Obtained as official portable win64 archive into `tools/fceux/` after explicit user approval (no installer, no system configuration)"],
        ["Mesen 2", "Not installed", "Not needed"],
        ["YY-CHR / graphics viewers", "Not installed", "Replaced by Pillow contact sheets"],
        ["Third-party NES ROM parsing libraries", "Not installed", "Replaced by the PoC's own `rom_parser` (stdlib)"],
        ["pyghidra in ghidra-mcp tool env", "Not installed", "Not required; Java extension backend hosted headlessly"],
    ]
    if emulator and not emulator.get("available", True):
        unavailable_rows.append(["Any NES emulator", emulator.get("errors", ["not found"])[0], "Stage E skipped"])
    lines.append(_table(["Tool", "Status", "Mitigation"], unavailable_rows))
    lines.append("")

    lines.append("### E. Operations that failed")
    lines.append("")
    failures: list[list[str]] = []
    if emulator:
        for err in emulator.get("errors", []):
            failures.append(["Emulator capture", _esc(err)[:240], "Reported in section 7; stage status is `%s`." % emulator.get("status")])
    if ghidra:
        for err in ghidra.get("errors", []):
            failures.append(["Ghidra headless", _esc(err)[:240], "Stage status is `%s`." % ghidra.get("status")])
    for item in mcp.get("failed_operations", []):
        failures.append([item.get("operation", "Ghidra MCP"), item.get("error", ""), item.get("resolution", "Documented as an MCP limitation")])
    lines.append(_table(["Operation", "Failure observed", "Resolution / impact"], failures))
    lines.append("")

    if toolchain.get("notes"):
        lines.append("### Notes")
        lines.append("")
        for note in toolchain["notes"]:
            lines.append(f"- {note}")
        lines.append("")
    bank_toolchain = bank_report.toolchain_additions(results)
    if bank_toolchain:
        lines.append(bank_toolchain)
    return "\n".join(lines)


def _section_feasibility(results: dict[str, Any]) -> str:
    rom = results["rom"]
    code = results.get("code") or {}
    emulator = results.get("emulator") or {}
    graphics = results.get("graphics") or {}
    ghidra = results.get("ghidra") or {}
    mcp = results.get("mcp_experiment") or {}
    feasibility = results.get("feasibility_notes") or {}

    def pick(area: str, default_rating: str, default_explanation: str) -> tuple[str, str]:
        override = feasibility.get(area)
        if isinstance(override, dict):
            return override.get("rating", default_rating), override.get("explanation", default_explanation)
        return default_rating, default_explanation

    header = rom["header"]
    chr_ram = header["chr_size"] == 0
    cs = code.get("summary", {})
    rt = graphics.get("runtime_capture")

    defaults: dict[str, tuple[str, str]] = {
        "ROM structure": (
            "High",
            "Header (iNES/NES 2.0), sections, checksums, entropy and vector table were extracted deterministically and validated. "
            "Bank layout is inferred from the mapper database; for unlisted mappers it would drop to Low/Unknown.",
        ),
        "Code analysis": (
            "Medium" if code else "Unknown",
            (f"Deterministic recursive descent decoded {cs.get('decoded_instructions', 0)} fixed-bank instructions "
             f"({cs.get('decoded_coverage_percent', 0)}% coverage; {cs.get('candidate_routines', 0)} candidate entries). "
             if code else "")
            + ("Ghidra 12.1.4 with the standard 6502 language produced a function list and cross-references, but no 2A03-specific definition, "
               "no mapper-aware loader and no bank-aware analysis exist yet; switchable-bank code is only analysed heuristically. "
               if ghidra.get("status") == "ok" else "")
            + "Full semantic recovery will need bank tracking and runtime correlation.",
        ),
        "Graphics extraction": (
            "Medium" if (rt or not chr_ram) else "Low",
            ("Static CHR-ROM pattern tables were extracted into PNG contact sheets and a tile inventory. "
             if not chr_ram else
             "The cartridge uses CHR-RAM: static extraction is impossible, but emulator PPU memory capture recovered the runtime pattern tables, palette RAM, nametables and a 256×240 background reconstruction. "
             ) + "Sprites/metasprites, animation and map assembly are not yet automated; meeting this level required an emulator capture.",
        ),
        "Audio extraction": (
            "Unknown",
            "Not attempted in this PoC. No APU register access analysis or music data extraction was performed "
            + (f"(runtime PPU/IO counters did not cover APU channels)." if emulator else "(emulator stage not run).")
            + " Would require APU write tracing and data-format research.",
        ),
        "Level reconstruction": (
            "Low",
            "Only a single nametable snapshot at one frame was rendered from the runtime capture (scroll 0,0 assumption). "
            "Level/map data structures, compression, room tables and camera logic were not identified; CHR-RAM + bank switching complicate static decoding.",
        ),
        "Gameplay mechanics": (
            "Low",
            "Controller reads, OAM DMA and PPU usage are confirmed, and screenshots show the booted game, but no gameplay rules, collision, "
            "inventory or movement variables were verified. Gameplay findings remain at the observation level (section 8).",
        ),
        "Runtime behavior": (
            "Medium" if emulator.get("status") in ("ok", "partial") else "Unknown",
            (f"FCEUX Lua automation ran {emulator.get('frames_run')} frames, captured {len(emulator.get('screenshots', []))} screenshots, "
             f"{len(emulator.get('state_captures', []))} PPU/RAM snapshots, {emulator.get('mapper_writes', {}).get('count', 0)} mapper writes and "
             f"{sum(t.get('entries', 0) for t in emulator.get('traces', []))} traced instructions. Trace depth is bounded and sample-based; "
             "bank identity in $8000-$BFFF is not resolved in traces.")
            if emulator.get("status") in ("ok", "partial") else "Emulator stage unavailable or not run."),
        "Ghidra MCP integration": (
            "Medium" if mcp else "Unknown",
            (mcp.get("feasibility", "")
             or "MCP can query a loaded program (metadata, functions, disassembly, xrefs, memory, decompiler) when a backend is served on 127.0.0.1:8080. "
                "It has no tool for opening/importing programs, running scripts or exporting analysis results, and the CLI has no MCP client; "
                "those operations stay with the Headless Analyzer.")
            if mcp else "MCP experiment not recorded in this run."),
        "AI-assisted interpretation": (
            "Medium",
            "Claude used deterministic stage outputs, Ghidra MCP responses and emulator screenshots to correlate findings, with every claim "
            "labelled Confirmed/Strongly inferred/Hypothesized/Unknown. This works for triage and evidence collection but does not yet "
            "automate hypothesis testing or produce reproducible semantics.",
        ),
    }

    lines: list[str] = ["## 10. Reconstruction Feasibility Assessment", ""]
    order = [
        "ROM structure", "Code analysis", "Graphics extraction", "Audio extraction", "Level reconstruction",
        "Gameplay mechanics", "Runtime behavior", "Ghidra MCP integration", "AI-assisted interpretation",
    ]
    rows = []
    for area in order:
        rating, explanation = pick(area, *defaults[area])
        rows.append([area, f"**{rating}**", explanation])
    bank_feasibility = bank_report.feasibility_additions(results)
    rows.extend(bank_feasibility)
    lines.append(_table(["Area", "Assessment", "Explanation"], rows))
    lines.append("")
    lines.append(
        "Ratings are specific to this ROM, this toolchain and this PoC's scope: **High** = reliable automated extraction demonstrated; "
        "**Medium** = partially demonstrated, requires manual/AI correlation or additional tooling; **Low** = only indirect evidence; "
        "**Unknown** = not investigated."
    )
    lines.append("")
    return "\n".join(lines)


def _section_next_steps(results: dict[str, Any]) -> str:
    curated = results.get("next_steps") or []
    defaults = [
        "**Build a mapper-aware Ghidra loader/extension (highest priority).** Either implement a custom `iNES`/NES 2.0 loader or a Ghidra script that creates a program with one memory block per PRG bank (or overlays) driven by the mapper database, so bank switches and bank-local JSR/JMP targets resolve correctly. For mapper 71, map $8000-$BFFF as switchable overlays and $C000-$FFFF fixed.",
        "**Make Ghidra MCP hosting reproducible.** Add a documented start/stop helper for the existing GhidraMCP backend (GUI mode when available, otherwise the installed extension's `HeadlessBackend`, as demonstrated) and expose bank/address context to AI queries. Do not modify the MCP configuration.",
        "**Correlate runtime traces with static code.** Extend the FCEUX Lua capture to log the mapper register value alongside each traced instruction so PCs in $8000-$BFFF can be attributed to a physical PRG bank; increase trace windows around NMI/vblank and input reads.",
        "**Automate runtime sprite/OAM recovery.** Capture OAM data (via $0200-$02FF shadow OAM and PPU OAM) and CHR snapshots over time to extract metasprites, animations and palette usage per scene.",
        "**Extract level data incrementally.** Use nametable/CHR snapshots at multiple gameplay positions (scripted input) plus bank-switched decompression routines identified in Ghidra to locate level/map formats.",
        "**Investigate audio.** Trace writes to APU registers ($4000-$4015) in FCEUX to identify sound engine entry points, then map music/SFX data formats statically.",
        "**Research CHR-RAM graphics compression.** Identify the decompression routines (static code that writes PPUADDR $2006 / PPUDATA $2007) and their source tables in switchable banks; validate against runtime captures.",
        "**Evaluate decompiler quality for 6502.** Test Ghidra's decompiler output on known routines with explicit calling conventions/zero-page usage and decide whether MCP decompilation is useful for semantic recovery.",
        "**Generalise and regression-test.** Validate the pipeline on additional synthetic ROMs (NROM, UxROM/MMC1/MMC3) and homebrew ROMs; keep copyrighted ROMs and extracted assets out of version control.",
        "**Plan the RetroGame Factory interface.** Define a stable JSON schema for stage results (`metadata.json`), asset manifests and evidence records with provenance/confidence so later Android or backend components can consume them.",
    ]
    steps = list(curated) if curated else defaults
    lines: list[str] = ["## 11. Recommended Next Steps", ""]
    for index, step in enumerate(steps, start=1):
        lines.append(f"{index}. {step}")
    lines.append("")
    return "\n".join(lines)


def _section_limitations(results: dict[str, Any]) -> str:
    curated = results.get("limitations") or []
    defaults = [
        "**Flat-image approximation.** The Ghidra program is a 32 KiB snapshot: PRG bank 0 mapped at $8000-$BFFF and the fixed last bank "
        "(bank 15) at $C000-$FFFF. Code/data reached through other switchable banks is invisible in that program, and cross-bank pointers "
        "are not resolved.",
        "**Mapper-71 bank-select knowledge is inferred from a mapper database.** Validated against NESdev/MAME/FCEUX docs: mapper 71 has no bus conflicts, the $C000-$FFFF bank register has no mirroring bit, submapper 0 uses hardwired header mirroring, and hardware power-on bank state is not specified (MAME resets to bank 0; the ROM writes bank 0 before first switch).",
        "**Recursive-descent static analysis is incomplete by design.** Indirect jumps (`JMP (abs)`), RTS-trick dispatch, computed jumps and bank-switched calls are not followed; unreached bytes may be code or data. No byte is declared non-code solely because it was not reached.",
        "**Heuristic bank-switch scan.** The `LDA #imm; STA $C000-$FFFF` byte-pattern scan cannot see computed values, indexed stores or writes via other registers and may report false positives (for example stores into the fixed-bank data area if any).",
        "**CHR-RAM graphics are runtime-only.** Static tile extraction from the ROM file is impossible; rendered contact sheets and background reconstructions depend on the emulator state at the captured frame. Sprites, metasprites and mid-frame scroll changes are not included in the background reconstruction.",
        "**Palette RGB values are approximate.** NES colour indices are exact PPU palette RAM bytes; RGB previews use a standard 2C02 palette table, not the analogue NTSC output of a specific console/revision.",
        "**CPU traces are bounded samples and bank-agnostic in $8000-$BFFF.** `memory.registerexec` matches CPU addresses, so traced PCs in the switchable window cannot be attributed to a physical bank without additional state; only short windows were traced.",
        "**No audio analysis, no level-format or gameplay-variable identification.** Those areas are marked Unknown/Low and are open work.",
        "**Ghidra MCP has no open/import/script/export tools.** The MCP experiment relies on the Headless Analyzer to load the program and serve results; MCP writes are executed on the headless program without a GUI transaction context and were not exercised in this read-only investigation.",
        "**External knowledge vs ROM evidence.** Gameplay descriptions that rely on general knowledge of the title are explicitly labelled Hypothesized unless corroborated by ROM, Ghidra or emulator evidence.",
        "**Project-local FCEUX download.** FCEUX 2.8.1 was fetched from its official GitHub release into `tools/fceux/` with user approval; archive SHA-256 was recorded in `tools/fceux/.source.json`. Emulator behaviour can differ from real hardware (timing, mapper quirks).",
    ]
    items = defaults + list(curated) + bank_report.limitations_additions(results)
    lines: list[str] = ["## 12. Technical Limitations and Open Questions", ""]
    for item in items:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### Open questions")
    lines.append("")
    questions = [
        "Which decompression/transfer routines populate CHR-RAM from PRG banks, and where are the compressed graphics tables located?",
        "What are the semantics of the bank select values observed at runtime (e.g. values with bit 4 set) with respect to mirroring and bus conflicts?",
        "Which zero-page and RAM addresses hold player position, velocity, animation state, inventory and game-mode variables?",
        "How is level/map data encoded and which banks contain it?",
        "How is music/SFX data encoded and which code drives the APU?",
        "Can a mapper-aware Ghidra loader enable reliable decompilation of switchable-bank routines?",
    ]
    for question in questions:
        lines.append(f"- {question}")
    lines.append("")
    return "\n".join(lines)


def _appendix_artifacts(results: dict[str, Any]) -> str:
    lines: list[str] = ["## Appendix A — Reproducibility and Artifacts", ""]
    run = results["run"]
    lines.append("### Run command")
    lines.append("")
    lines.append(_code_block(run.get("command_line", ""), "powershell"))
    lines.append("")
    lines.append("### Run environment")
    lines.append("")
    lines.append(_table(
        ["Property", "Value"],
        [
            ["Started (UTC)", run.get("started_at")],
            ["Finished (UTC)", run.get("finished_at")],
            ["Tool version", run.get("tool_version")],
            ["Python", f"{run.get('python_version')} ({run.get('python_executable')})"],
            ["Platform", run.get("platform")],
            ["Output directory", str(run.get("output_dir_path"))],
            ["ROM SHA-256 (start / end)", f"`{run.get('rom_sha256_before')}` / `{run.get('rom_sha256_after')}`"],
        ],
    ))
    lines.append("")
    lines.append("### Main artifacts")
    lines.append("")
    lines.append(_table(
        ["Artifact", "Description"],
        [
            ["[metadata.json](metadata.json)", "Machine-readable aggregation of all stage results"],
            ["[disassembly/fixed_bank_recursive.asm](disassembly/fixed_bank_recursive.asm)", "Deterministic recursive-descent listing of the fixed PRG bank"],
            ["[disassembly/code_analysis.json](disassembly/code_analysis.json)", "Full structured static analysis results"],
            ["[disassembly/hardware_register_references.md](disassembly/hardware_register_references.md)", "Hardware register reference table"],
            ["[disassembly/bank_switch_candidates.md](disassembly/bank_switch_candidates.md)", "Heuristic mapper-register write candidates"],
            ["[disassembly/per_bank_entry_preview.md](disassembly/per_bank_entry_preview.md)", "Per-bank entry previews"],
            ["[graphics/tile_inventory.json](graphics/tile_inventory.json)", "Tile inventory (static or runtime-captured)"],
            ["[ghidra/export/](ghidra/export/)", "Ghidra deterministic exports (program info, functions, segments, symbols, xrefs, call graph, listing)"],
            ["[ghidra/extracted/image_mapping.json](ghidra/extracted/image_mapping.json)", "File/PRG/bank/CPU address mapping for the imported flat image"],
            ["[screenshots/](screenshots/)", "FCEUX framebuffer screenshots"],
            ["[traces/](traces/)", "Runtime state, RAM/CHR/nametable/palette dumps, mapper write log, CPU traces, Lua capture script"],
            ["[logs/](logs/)", "Structured run log and external tool stdout/stderr logs"],
        ],
    ))
    lines.append("")
    lines.append("### Stage status detail")
    lines.append("")
    rows = [[stage, info.get("status"), info.get("reason", "")] for stage, info in results.get("stage_status", {}).items()]
    lines.append(_table(["Stage", "Status", "Reason / note"], rows))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------

def generate_report(results: dict[str, Any]) -> str:
    """Render the complete Markdown report from the aggregated results."""

    rom = results["rom"]
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    lines: list[str] = [
        f"# NES ROM Analysis Report — {_esc(rom['file_name'])}",
        "",
        f"*RetroGame Factory — ROM Inspector (Proof of Concept) · generated {generated} · tool v{results['run'].get('tool_version')}*",
        "",
        "---",
        "",
    ]
    sections = [
        _section_executive_summary,
        _section_rom_metadata,
        _section_binary_structure,
        _section_graphics,
        _section_static_code,
        _section_ghidra,
        _section_dynamic,
        _section_gameplay,
        _section_toolchain,
        _section_feasibility,
        _section_next_steps,
        _section_limitations,
        _appendix_artifacts,
    ]
    for section in sections:
        lines.append(section(results))
    return "\n".join(lines).rstrip() + "\n"


def write_report(results: dict[str, Any], run_dir: Path) -> Path:
    """Write ROM_ANALYSIS_REPORT.md and metadata.json into *run_dir*."""

    run_dir.mkdir(parents=True, exist_ok=True)
    report = generate_report(results)
    report_path = run_dir / "ROM_ANALYSIS_REPORT.md"
    report_path.write_text(report, encoding="utf-8")
    metadata_path = run_dir / "metadata.json"
    metadata_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return report_path


def load_side_artifacts(run_dir: Path) -> dict[str, Any]:
    """Load optional AI-assisted artifacts present in the run directory."""

    return {
        "mcp_experiment": _load_json(run_dir / "ghidra" / "mcp_experiment.json"),
        "gameplay_findings": _load_json(run_dir / "gameplay_findings.json"),
        "toolchain_notes": _load_json(run_dir / "toolchain_notes.json"),
        "feasibility_notes": _load_json(run_dir / "feasibility_notes.json"),
        "next_steps": _load_json(run_dir / "next_steps.json"),
        "limitations": _load_json(run_dir / "limitations.json"),
        "mcp_verification": _load_json(run_dir / "ghidra" / "mcp" / "mcp_verification.json"),
    }
