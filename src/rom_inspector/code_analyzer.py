"""Stage D (deterministic part) - static analysis of the PRG-ROM without Ghidra.

The analyser is intentionally conservative:

* only the fixed bank (the last 16 KB bank, mapped at ``$C000-$FFFF``) is
  disassembled by recursive descent from the hardware vectors;
* switchable banks are summarised statistically and by heuristics, because a
  flat disassembly of a switchable window cannot know which bank is mapped at a
  given moment;
* every heuristic result is labelled as such; nothing is renamed semantically.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .cpu6502 import ADDRESS_MODES, DecodedInstruction, decode, format_instruction
from .rom_parser import ParsedRom

FIXED_BASE = 0xC000
FIXED_END = 0xFFFF
SWITCH_BASE = 0x8000
SWITCH_END = 0xBFFF

PPU_REGISTERS: dict[int, tuple[str, str]] = {
    0x2000: ("PPUCTRL", "PPU control register"),
    0x2001: ("PPUMASK", "PPU rendering mask"),
    0x2002: ("PPUSTATUS", "PPU status / vblank flag / sprite-0 hit"),
    0x2003: ("OAMADDR", "OAM address"),
    0x2004: ("OAMDATA", "OAM data"),
    0x2005: ("PPUSCROLL", "PPU scroll"),
    0x2006: ("PPUADDR", "PPU address"),
    0x2007: ("PPUDATA", "PPU data"),
}

IO_REGISTERS: dict[int, tuple[str, str]] = {
    0x4014: ("OAMDMA", "Sprite OAM DMA (writes $0200-$02FF page to PPU OAM)"),
    0x4015: ("APU_STATUS", "APU status / channel enable"),
    0x4016: ("JOY1", "Controller 1 port (also used for controller strobe)"),
    0x4017: ("JOY2", "Controller 2 port / APU frame counter"),
}

_WRITE_MNEMONICS_STA = {"STA", "STX", "STY", "STZ", "SAX", "SHA", "SHX", "SHY"}


def hardware_register(addr: int) -> tuple[str, str] | None:
    """Return ``(name, description)`` for a known NES memory-mapped register."""

    if 0x2000 <= addr <= 0x3FFF:
        base = 0x2000 + (addr & 0x0007)
        name, desc = PPU_REGISTERS[base]
        if addr != base:
            desc = f"{desc} (mirror of ${base:04X})"
        return name, desc
    if addr in IO_REGISTERS:
        return IO_REGISTERS[addr]
    if 0x4000 <= addr <= 0x4013:
        return f"APU_${addr:04X}", "APU channel register (pulse/triangle/noise/DMC)"
    if 0x4018 <= addr <= 0x401F:
        return f"TEST_${addr:04X}", "APU/IO test register (normally disabled)"
    return None


def recursive_descent(
    bank: bytes,
    cpu_base: int,
    entry_points: list[int],
    max_instructions: int = 60000,
) -> dict[str, Any]:
    """Recursive-descent disassembly of a 16 KB bank mapped at *cpu_base*.

    Returns decoded instructions keyed by CPU address plus reference metadata.
    """

    bank_end = cpu_base + len(bank) - 1
    instructions: dict[int, DecodedInstruction] = {}
    worklist: list[int] = []
    labels: set[int] = set()
    entries: set[int] = set()
    jsr_calls: dict[int, list[int]] = defaultdict(list)
    jump_abs: dict[int, list[int]] = defaultdict(list)
    jump_indirect: list[dict[str, Any]] = []
    switchable_targets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    out_of_range_targets: list[dict[str, Any]] = []
    illegal_stops: list[int] = []
    overlaps: list[int] = []

    for entry in entry_points:
        if cpu_base <= entry <= bank_end:
            entries.add(entry)
            labels.add(entry)
            worklist.append(entry)
        elif SWITCH_BASE <= entry <= SWITCH_END:
            switchable_targets[entry].append({"from": "vector table", "kind": "vector"})
        elif not (0 <= entry <= 0xFFFF):
            out_of_range_targets.append({"target": entry, "from": "vector table"})

    def enqueue_target(target: int, source: int, kind: str) -> None:
        if cpu_base <= target <= bank_end:
            labels.add(target)
            worklist.append(target)
        elif SWITCH_BASE <= target <= SWITCH_END:
            switchable_targets[target].append({"from": source, "kind": kind})
        else:
            out_of_range_targets.append({"target": target, "from": source, "kind": kind})

    while worklist and len(instructions) < max_instructions:
        addr = worklist.pop()
        if addr in instructions:
            continue
        sequential = True
        while sequential and cpu_base <= addr <= bank_end and len(instructions) < max_instructions:
            if addr in instructions:
                break
            offset = addr - cpu_base
            ins = decode(bank, offset, addr)
            if not ins.legal:
                illegal_stops.append(addr)
                break
            # Detect a target that starts inside an already decoded instruction.
            covering = None
            for back in (1, 2):
                prev = instructions.get(addr - back)
                if prev is not None and prev.address + prev.length > addr:
                    covering = prev.address
                    break
            if covering is not None:
                overlaps.append(addr)
            instructions[addr] = ins
            next_addr = addr + ins.length

            if ins.mnemonic == "JSR" and ins.mode == "abs" and ins.value is not None:
                jsr_calls[ins.value].append(addr)
                enqueue_target(ins.value, addr, "JSR")
                addr = next_addr
            elif ins.mnemonic == "JMP":
                if ins.mode == "abs" and ins.value is not None:
                    jump_abs[ins.value].append(addr)
                    enqueue_target(ins.value, addr, "JMP")
                elif ins.mode == "ind" and ins.value is not None:
                    jump_indirect.append(
                        {"address": addr, "pointer_address": ins.value, "text": format_instruction(ins).strip()}
                    )
                sequential = False
            elif ins.is_branch:
                if ins.target is not None:
                    enqueue_target(ins.target, addr, "branch")
                addr = next_addr
            elif ins.mnemonic in {"RTS", "RTI", "BRK", "JAM"}:
                sequential = False
            else:
                addr = next_addr

    # Candidate routine entries: hardware vectors, resolved JSR/JMP targets.
    candidate_entries: dict[int, dict[str, Any]] = {}
    for entry in sorted(entries):
        candidate_entries[entry] = {
            "address": entry,
            "hex": f"${entry:04X}",
            "kind": "hardware vector entry",
            "callers": [],
        }
    for target, sites in sorted(jsr_calls.items()):
        if cpu_base <= target <= bank_end:
            candidate_entries.setdefault(
                target,
                {"address": target, "hex": f"${target:04X}", "kind": "JSR target", "callers": []},
            )
            candidate_entries[target]["callers"].extend(f"${site:04X}" for site in sites)
    for target, sites in sorted(jump_abs.items()):
        if cpu_base <= target <= bank_end and target not in candidate_entries:
            candidate_entries[target] = {
                "address": target,
                "hex": f"${target:04X}",
                "kind": "JMP target",
                "callers": [f"${site:04X}" for site in sites],
            }

    covered = set()
    for ins in instructions.values():
        for i in range(ins.length):
            covered.add(ins.address + i)

    return {
        "cpu_base": cpu_base,
        "cpu_end": bank_end,
        "instructions": instructions,
        "labels": labels,
        "candidate_entries": candidate_entries,
        "jsr_calls": jsr_calls,
        "jump_abs": jump_abs,
        "jump_indirect": jump_indirect,
        "switchable_targets": switchable_targets,
        "out_of_range_targets": out_of_range_targets,
        "illegal_stops": illegal_stops,
        "overlaps": overlaps,
        "covered_bytes": covered,
        "entry_points": sorted(entries),
    }


def _hardware_references(instructions: dict[int, DecodedInstruction]) -> dict[str, Any]:
    refs: list[dict[str, Any]] = []
    counts: Counter[tuple[str, str, str]] = Counter()
    mapper_writes: list[dict[str, Any]] = []
    for addr in sorted(instructions):
        ins = instructions[addr]
        if ins.access == "none":
            continue
        operand_addr = ins.operand_address
        if operand_addr is None:
            continue
        if ins.mode not in ADDRESS_MODES:
            continue
        # Hardware registers are memory-mapped in $2000-$401F (absolute modes).
        if ins.mode in {"abs", "absx", "absy"} and 0x2000 <= operand_addr <= 0x401F:
            reg = hardware_register(operand_addr)
            if reg is not None:
                name, desc = reg
                access = "write" if ins.mnemonic in _WRITE_MNEMONICS_STA else (
                    "read-write" if ins.access == "read-write" else "read"
                )
                counts[(name, desc, access)] += 1
                refs.append(
                    {
                        "instruction_address": f"${addr:04X}",
                        "mnemonic": ins.mnemonic,
                        "text": f"{ins.mnemonic} {ins.text}".strip(),
                        "operand_address": f"${operand_addr:04X}",
                        "register": name,
                        "description": desc,
                        "access": access,
                    }
                )
        if ins.mnemonic in _WRITE_MNEMONICS_STA and ins.mode in {"abs", "absx", "absy"}:
            if 0x8000 <= operand_addr <= 0xFFFF:
                mapper_writes.append(
                    {
                        "instruction_address": f"${addr:04X}",
                        "text": f"{ins.mnemonic} {ins.text}".strip(),
                        "target": f"${operand_addr:04X}",
                    }
                )
    summary = [
        {"register": name, "description": desc, "access": access, "count": count}
        for (name, desc, access), count in sorted(counts.items())
    ]
    return {"references": refs, "summary": summary, "mapper_region_writes": mapper_writes}


def _candidate_bank_switches(prg: bytes, bank_size: int, bank_count: int) -> list[dict[str, Any]]:
    """Raw pattern scan for ``LDA #imm ; STA $C000-$FFFF`` sequences per bank.

    This is a heuristic byte-pattern search, not a control-flow analysis.
    """

    results: list[dict[str, Any]] = []
    for bank_index in range(bank_count):
        bank = prg[bank_index * bank_size : (bank_index + 1) * bank_size]
        hits: list[dict[str, Any]] = []
        for offset in range(0, max(len(bank) - 5, 0)):
            if bank[offset] != 0xA9:  # LDA #imm
                continue
            # look ahead up to 8 bytes for STA abs (8D lo hi) with target $C000-$FFFF
            for gap in range(2, 9):
                pos = offset + gap
                if pos + 2 >= len(bank):
                    break
                if bank[pos] == 0x8D:
                    lo = bank[pos + 1]
                    hi = bank[pos + 2]
                    target = lo | (hi << 8)
                    if 0xC000 <= target <= 0xFFFF:
                        value = bank[offset + 1]
                        hits.append(
                            {
                                "offset": offset,
                                "offset_hex": f"0x{offset:04X}",
                                "value": value,
                                "value_hex": f"${value:02X}",
                                "register_address": f"${target:04X}",
                                "derived_prg_bank": value & 0x0F,
                                "derived_mirroring_bit": (value >> 4) & 0x01,
                            }
                        )
                    break
        if hits:
            results.append({"bank": bank_index, "candidates": hits})
    return results


def _looks_like_text(text: str) -> bool:
    """Heuristic: mostly letters/spaces, starts and ends like a phrase, has real words."""

    if not text:
        return False
    letters_or_space = sum(1 for ch in text if ch.isalpha() or ch == " ")
    letters = sum(1 for ch in text if ch.isalpha())
    ratio = letters_or_space / len(text)
    if ratio < 0.8 or letters < 4:
        return False
    if not (text[0].isalpha() or text[0] in " \"'"):
        return False
    if not (text[-1].isalpha() or text[-1] in " !.,?!:'"):
        return False
    # Require at least one plausible English-like token of 2+ letters.
    tokens = [t for t in text.replace("'", " ").split() if sum(1 for c in t if c.isalpha()) >= 2]
    return len(tokens) >= 2 or (len(text) >= 6 and " " not in text and letters == len(text))


def _printable_strings(data: bytes, min_length: int = 5, limit: int = 2000) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    start = None
    for i, byte in enumerate(data + b"\x00"):
        printable = 0x20 <= byte <= 0x7E
        if printable and start is None:
            start = i
        elif not printable and start is not None:
            if i - start >= min_length:
                text = data[start:i].decode("ascii", errors="replace")
                found.append(
                    {
                        "offset": start,
                        "offset_hex": f"0x{start:05X}",
                        "length": i - start,
                        "text": text,
                        "likely_text": _looks_like_text(text),
                    }
                )
                if len(found) >= limit:
                    break
            start = None
    return found


def _detect_bank_table(fixed_bank: bytes, capture: int = 64) -> dict[str, Any] | None:
    """Detect a run of consecutive ascending bytes near the start of the fixed bank.

    Such a table is a common bus-conflict-safe bank-switch helper: the byte at
    ``$C000 + offset + n`` equals ``n`` so that ``STA $C00A,X`` writes the bank
    number without a bus conflict.
    """

    head = fixed_bank[:capture]
    best_start = -1
    best_len = 0
    i = 0
    while i < len(head):
        run = 1
        while i + run < len(head) and head[i + run] == ((head[i] + run) & 0xFF):
            run += 1
        if run > best_len:
            best_start, best_len = i, run
        i += max(run, 1)
    if best_len >= 8:
        return {
            "bank_offset": best_start,
            "cpu_address": f"${FIXED_BASE + best_start:04X}",
            "length": best_len,
            "first_value": head[best_start],
            "last_value": head[best_start + best_len - 1],
            "bytes_hex": head[best_start : best_start + best_len].hex(" "),
            "classification": "heuristic observation (consecutive ascending byte run)",
        }
    return None


def _bank_entry_preview(
    bank: bytes, bank_index: int, bank_size: int, count: int = 20, cpu_base: int = 0x8000
) -> dict[str, Any]:
    """Linear decode of the first instructions of a bank (heuristic entry preview)."""

    start = 1 if bank and bank[0] == (bank_index & 0xFF) else 0
    lines: list[str] = []
    offset = start
    for _ in range(count):
        if offset >= len(bank):
            break
        ins = decode(bank, offset, cpu_base + offset)
        if not ins.legal:
            lines.append(f"${cpu_base + offset:04X}: .byte ${bank[offset]:02X}  ; stops: illegal opcode")
            break
        lines.append(format_instruction(ins))
        offset += ins.length
        if ins.mnemonic in {"JMP", "RTS", "RTI", "BRK", "JAM"}:
            break
    return {
        "start_offset": start,
        "start_offset_hex": f"0x{start:04X}",
        "lines": lines,
    }


def _render_fixed_bank_listing(
    bank: bytes, cpu_base: int, descent: dict[str, Any], hardware_by_addr: dict[int, dict[str, Any]]
) -> str:
    instructions: dict[int, DecodedInstruction] = descent["instructions"]
    labels: set[int] = descent["labels"]
    entries = set(descent["entry_points"])
    lines: list[str] = []
    lines.append("; ROM Inspector - deterministic recursive-descent disassembly of the fixed PRG bank")
    lines.append(f"; CPU range: ${cpu_base:04X}-${cpu_base + len(bank) - 1:04X} (PRG bank 15 / last bank)")
    lines.append("; Reached code is disassembled; unreached bytes are emitted as .byte runs.")
    lines.append("")

    addr = cpu_base
    end = cpu_base + len(bank) - 1
    while addr <= end:
        ins = instructions.get(addr)
        if ins is None:
            # gather a run of undecoded bytes
            run_start = addr
            data: list[int] = []
            while addr <= end and addr not in instructions and len(data) < 16:
                data.append(bank[addr - cpu_base])
                addr += 1
            hex_bytes = ", ".join(f"${b:02X}" for b in data)
            lines.append(f"         {run_start:04X}: .byte {hex_bytes}")
            continue
        if addr in entries:
            lines.append("")
            lines.append(f"; ---- hardware vector entry ${addr:04X} ----")
        if addr in labels:
            kind = "entry" if addr in entries else "target"
            lines.append(f"loc_{addr:04X}:  ; {kind} label (auto-generated)")
        hw = hardware_by_addr.get(addr)
        comment = ""
        if hw is not None:
            comment = f"  ; {hw['register']} ({hw['access']}) - {hw['description']}"
        ins_line = format_instruction(ins)
        lines.append(f"{ins_line}{comment}")
        addr += ins.length
    return "\n".join(lines) + "\n"


def analyze_code(rom: ParsedRom, binary_analysis: dict[str, Any], output_dir: Path | None = None) -> dict[str, Any]:
    """Run the deterministic code analysis (Stage D without Ghidra)."""

    prg = rom.prg_rom
    plan = binary_analysis["bank_plan"]
    bank_size: int = plan["bank_size"]
    bank_count: int = plan["bank_count"]
    vectors = binary_analysis["vectors"]
    disasm_dir = output_dir / "disassembly" if output_dir is not None else None
    if disasm_dir is not None:
        disasm_dir.mkdir(parents=True, exist_ok=True)

    fixed_bank_index = bank_count - 1 if bank_count else None
    result: dict[str, Any] = {
        "fixed_bank": None,
        "banks": [],
        "hardware_references": None,
        "bank_switch_candidates": [],
        "printable_strings": [],
        "summary": {},
    }
    if fixed_bank_index is None:
        result["summary"] = {"error": "No PRG banks available for analysis."}
        return result

    fixed_bank = prg[fixed_bank_index * bank_size : (fixed_bank_index + 1) * bank_size]
    fixed_file_offset = rom.prg_file_offset + fixed_bank_index * bank_size

    entries: list[int] = []
    if vectors.get("available"):
        for key in ("reset", "nmi", "irq_brk"):
            addr = vectors[key]["address"]
            if addr not in entries:
                entries.append(addr)
    # Always start at reset first so worklist ordering is deterministic.
    if vectors.get("available"):
        entries.sort(key=lambda a: 0 if a == vectors["reset"]["address"] else a)

    descent = recursive_descent(fixed_bank, FIXED_BASE, entries)
    instructions: dict[int, DecodedInstruction] = descent["instructions"]
    hw = _hardware_references(instructions)

    # jump tables / indirect jumps
    jump_tables: list[dict[str, Any]] = []
    for item in descent["jump_indirect"]:
        ptr = item["pointer_address"]
        entry = dict(item)
        if FIXED_BASE <= ptr <= FIXED_END - 1:
            off = ptr - FIXED_BASE
            entry["pointer_value"] = f"${fixed_bank[off] | (fixed_bank[off + 1] << 8):04X}"
            entry["pointer_location"] = "fixed bank (static pointer readable)"
        elif ptr < 0x2000:
            entry["pointer_location"] = "CPU RAM / zero page (runtime-dependent pointer)"
        elif 0x2000 <= ptr <= 0x401F:
            entry["pointer_location"] = "hardware register space"
        else:
            entry["pointer_location"] = "outside fixed bank (runtime-dependent or other region)"
        jump_tables.append(entry)

    # candidate routine entries with sizes from decoded coverage
    candidate_entries = list(descent["candidate_entries"].values())
    for entry in candidate_entries:
        addr = entry["address"]
        ins = instructions.get(addr)
        entry["first_instruction"] = f"{ins.mnemonic} {ins.text}".strip() if ins else None

    # unreached ranges in fixed bank
    covered: set[int] = descent["covered_bytes"]
    unreached: list[dict[str, Any]] = []
    addr = FIXED_BASE
    run_start = None
    while addr <= FIXED_END:
        if addr not in covered:
            if run_start is None:
                run_start = addr
        else:
            if run_start is not None:
                unreached.append({"start": f"${run_start:04X}", "end": f"${addr - 1:04X}", "size": addr - run_start})
                run_start = None
        addr += 1
    if run_start is not None:
        unreached.append({"start": f"${run_start:04X}", "end": f"${FIXED_END:04X}", "size": FIXED_END - run_start + 1})
    unreached.sort(key=lambda r: r["size"], reverse=True)

    # Bank switch candidates (heuristic raw pattern scan over all banks).
    switch_candidates = _candidate_bank_switches(prg, bank_size, bank_count)

    # Printable strings in PRG.
    strings = _printable_strings(prg)
    for item in strings:
        prg_off = item["offset"]
        item["bank"] = prg_off // bank_size
        item["bank_offset_hex"] = f"0x{prg_off % bank_size:04X}"
        item["file_offset_hex"] = f"0x{rom.prg_file_offset + prg_off:06X}"
        if item["bank"] == fixed_bank_index:
            item["cpu_address_if_fixed"] = f"${FIXED_BASE + (prg_off % bank_size):04X}"

    # Per-bank summaries.
    for bank in binary_analysis["banks"]:
        idx = bank["index"]
        payload = prg[idx * bank_size : (idx + 1) * bank_size]
        preview_base = 0xC000 if (idx == fixed_bank_index and plan.get("switchable_banks")) else 0x8000
        preview = _bank_entry_preview(payload, idx, bank_size, cpu_base=preview_base)
        result["banks"].append(
            {
                "index": idx,
                "role": bank["role"],
                "prg_offset_hex": bank["prg_offset_hex"],
                "file_offset_hex": bank["file_offset_hex"],
                "sha256": bank["sha256"],
                "entropy": bank["entropy"],
                "zero_ratio": bank["zero_ratio"],
                "first_byte": bank["first_byte"],
                "first_byte_equals_index": bank["first_byte_equals_index"],
                "entry_preview": preview["lines"],
                "entry_preview_start_offset_hex": preview["start_offset_hex"],
            }
        )

    hardware_by_addr = {
        int(r["instruction_address"][1:], 16): r for r in hw["references"]
    }

    # Write artifacts.
    if disasm_dir is not None:
        listing = _render_fixed_bank_listing(fixed_bank, FIXED_BASE, descent, hardware_by_addr)
        (disasm_dir / "fixed_bank_recursive.asm").write_text(listing, encoding="utf-8")

        lines: list[str] = ["# Per-bank entry preview (heuristic, linear decode)\n"]
        lines.append(
            "Each bank is mapped at $8000-$BFFF when selected; previews start after the bank-ID byte when present.\n"
        )
        for bank in result["banks"]:
            lines.append(f"\n## Bank {bank['index']} ({bank['role']})\n")
            lines.append(f"- PRG offset: {bank['prg_offset_hex']} | file offset: {bank['file_offset_hex']}")
            lines.append(f"- first byte: {bank['first_byte']} | starts at bank offset {bank['entry_preview_start_offset_hex']}\n")
            lines.append("```asm")
            lines.extend(bank["entry_preview"])
            lines.append("```")
        (disasm_dir / "per_bank_entry_preview.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

        hw_lines = ["# Hardware register references (fixed bank, recursive descent)\n"]
        hw_lines.append("| Register | Description | Access | Count |")
        hw_lines.append("|---|---|---|---|")
        for row in hw["summary"]:
            hw_lines.append(f"| {row['register']} | {row['description']} | {row['access']} | {row['count']} |")
        hw_lines.append("\n## Reference sites\n")
        hw_lines.append("| Instruction | Operand | Register | Access |")
        hw_lines.append("|---|---|---|---|")
        for ref in hw["references"]:
            hw_lines.append(
                f"| ${ref['instruction_address'][1:]} `{ref['text']}` | {ref['operand_address']} | "
                f"{ref['register']} | {ref['access']} |"
            )
        (disasm_dir / "hardware_register_references.md").write_text("\n".join(hw_lines) + "\n", encoding="utf-8")

        sw_lines = ["# Candidate mapper register write sequences (heuristic)\n"]
        sw_lines.append(
            "Raw byte-pattern search for `LDA #imm` followed within 8 bytes by `STA $C000-$FFFF`.\n"
            "This is a heuristic and can contain false positives or miss indirect sequences.\n"
        )
        for entry in switch_candidates:
            sw_lines.append(f"\n## PRG bank {entry['bank']}\n")
            sw_lines.append("| Bank offset | Value | Register write | Derived bank (bits 0-3) | Derived mirroring bit (bit 4) |")
            sw_lines.append("|---|---|---|---|---|")
            for hit in entry["candidates"]:
                sw_lines.append(
                    f"| {hit['offset_hex']} | {hit['value_hex']} | {hit['register_address']} | "
                    f"{hit['derived_prg_bank']} | {hit['derived_mirroring_bit']} |"
                )
        (disasm_dir / "bank_switch_candidates.md").write_text("\n".join(sw_lines) + "\n", encoding="utf-8")

    result["fixed_bank"] = {
        "index": fixed_bank_index,
        "prg_offset_hex": f"0x{fixed_bank_index * bank_size:05X}",
        "file_offset_hex": f"0x{fixed_file_offset:06X}",
        "cpu_start": f"${FIXED_BASE:04X}",
        "cpu_end": f"${FIXED_END:04X}",
        "size": len(fixed_bank),
        "entry_points": [f"${e:04X}" for e in descent["entry_points"]],
        "entry_disassembly": binary_analysis.get("vector_entry_disassembly", {}),
        "decoded_instruction_count": len(instructions),
        "decoded_code_bytes": len(descent["covered_bytes"]),
        "decoded_coverage_percent": round(100.0 * len(descent["covered_bytes"]) / len(fixed_bank), 2),
        "candidate_entry_count": len(candidate_entries),
        "candidate_entries": candidate_entries[:400],
        "jsr_site_count": sum(len(v) for v in descent["jsr_calls"].values()),
        "unique_jsr_targets_in_fixed_bank": sum(
            1 for t in descent["jsr_calls"] if FIXED_BASE <= t <= FIXED_END
        ),
        "jump_indirect": jump_tables,
        "switchable_window_targets": [
            {"target": f"${t:04X}", "references": refs}
            for t, refs in sorted(descent["switchable_targets"].items())
        ],
        "out_of_range_targets": descent["out_of_range_targets"],
        "illegal_decode_stops": [f"${a:04X}" for a in descent["illegal_stops"]],
        "overlapping_targets": [f"${a:04X}" for a in descent["overlaps"]],
        "unreached_regions": unreached[:60],
        "unreached_bytes_total": sum(r["size"] for r in unreached),
    }
    result["hardware_references"] = hw
    result["bank_switch_candidates"] = switch_candidates
    result["printable_strings"] = strings
    result["fixed_bank"]["bank_value_table_candidate"] = _detect_bank_table(fixed_bank)
    result["summary"] = {
        "fixed_bank_index": fixed_bank_index,
        "decoded_instructions": len(instructions),
        "decoded_code_bytes": len(descent["covered_bytes"]),
        "decoded_coverage_percent": result["fixed_bank"]["decoded_coverage_percent"],
        "candidate_routines": len(candidate_entries),
        "jsr_sites": result["fixed_bank"]["jsr_site_count"],
        "hardware_reference_sites": len(hw["references"]),
        "hardware_registers_referenced": len(hw["summary"]),
        "indirect_jumps": len(jump_tables),
        "banks_with_switch_candidates": len(switch_candidates),
        "printable_string_candidates": len(strings),
        "likely_text_candidates": sum(1 for s in strings if s["likely_text"]),
    }

    if output_dir is not None:
        out_path = output_dir / "disassembly" / "code_analysis.json"
        # candidate_entries includes only JSON-friendly values
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
