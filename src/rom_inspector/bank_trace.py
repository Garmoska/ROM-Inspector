"""Bank-aware FCEUX trace postprocessing (Phase 2, T6).

Parses the raw events emitted by the bank-aware Lua capture, joins each
executed ``(active_bank, pc)`` with the PRG bytes through the canonical
AddressTranslator (opcode bytes + five-field address records), and writes
trace header/events/summary plus cross-bank runtime evidence.
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .address_model import AddressModelError, AddressTranslator
from .cpu6502 import decode
from .mapper_profile import MapperProfile

TRACE_SCHEMA = "rom-inspector-bank-trace/1"
EVIDENCE_SCHEMA = "rom-inspector-cross-bank-runtime-evidence/1"


def build_bank_aware_timeline(base_timeline: dict[str, Any] | None, resolution: dict[str, Any] | None) -> dict[str, Any]:
    """Augment the capture timeline with bank-aware trace windows and watchpoints."""

    timeline = copy.deepcopy(base_timeline) if base_timeline else {}
    traces = list(timeline.get("traces", []))
    existing_starts = {int(t.get("start_frame", -1)) for t in traces}
    for start in (20, 21, 22):
        if start not in existing_starts:
            traces.append(
                {
                    "start_frame": start,
                    "limit": 15000,
                    "file": f"traces/cpu_trace_bankaware_frame_{start:04d}.txt",
                }
            )
    timeline["traces"] = traces

    # Curated watchpoints only: resolved targets such as $8001 are executed
    # frequently across many banks and would flood an uncapped event buffer.
    watchpoints: list[dict[str, Any]] = [
        {"name": "bank11_bbb6", "cpu": 0xBBB6},
        {"name": "bank12_b500", "cpu": 0xB500},
        {"name": "bank8_92b2", "cpu": 0x92B2},
    ]
    timeline["watchpoints"] = watchpoints
    return timeline


def _kv(tokens: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for token in tokens:
        if "=" in token:
            key, value = token.split("=", 1)
            result[key] = value
    return result


def _hex_int(value: str | int) -> int:
    if isinstance(value, int):
        return value
    text = str(value)
    if text.startswith("0x") or text.startswith("0X"):
        return int(text, 16)
    return int(text, 16)


def _parse_runtime_state_bank_lines(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"keys": {}, "regions": {}, "values": {}, "states": []}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        kind = parts[0]
        if kind == "BKEY":
            # Values may contain spaces (e.g. initial_bank_source prose).
            rest = line.strip()[len(kind):].strip()
            if "=" in rest:
                key, value = rest.split("=", 1)
                out["keys"][key.strip()] = value.strip()
            continue
        fields = _kv(parts[1:])
        if kind == "BREGION":
            out["regions"][fields.get("name", "?")] = int(fields.get("count", "0"))
        elif kind == "BVALUE":
            out["values"][fields.get("value", "??")] = int(fields.get("count", "0"))
        elif kind == "BKSTATE":
            out["states"].append(fields)
    return out


def process_bank_trace(
    run_dir: Path,
    prg_rom: bytes,
    translator: AddressTranslator,
    profile: MapperProfile,
    resolution: dict[str, Any] | None = None,
    rom_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse and enrich bank-aware trace files in *run_dir* (``traces/``)."""

    traces_dir = run_dir / "traces"
    raw_path = traces_dir / "bank_trace_raw.txt"
    result: dict[str, Any] = {
        "status": "skipped",
        "schema": TRACE_SCHEMA,
        "header_file": "traces/bank_trace_header.json",
        "events_file": "traces/bank_trace_events.ndjson",
        "summary_file": "traces/bank_trace_summary.json",
        "runtime_evidence_file": "traces/cross_bank_runtime_evidence.json",
        "raw_file": "traces/bank_trace_raw.txt",
        "summary": {},
        "verification": {},
        "errors": [],
    }
    if not raw_path.is_file():
        result["errors"].append(f"bank-aware raw trace file missing: {raw_path}")
        return result

    raw_lines = raw_path.read_text(encoding="utf-8", errors="replace").splitlines()
    events: list[dict[str, Any]] = []
    parse_errors: list[str] = []
    opcode_mismatch = 0
    invalid_opcodes = 0
    for line_no, line in enumerate(raw_lines, start=1):
        parts = line.strip().split()
        if not parts:
            continue
        kind = parts[0]
        fields = _kv(parts[1:])
        try:
            if kind == "BEXEC":
                frame = int(fields["frame"])
                cycle = int(fields["cycle"])
                pc = _hex_int(fields["pc"])
                bank = int(fields["bank"])
                win = fields.get("win", "")
                record = translator.cpu_to_record(bank, pc)
                expected_boff = record.bank_offset
                expected_prg = record.prg_offset
                expected_foff = record.file_offset
                logged_boff = _hex_int(fields.get("boff", "0"))
                logged_prg = _hex_int(fields.get("prg", "0"))
                logged_foff = _hex_int(fields.get("foff", "0"))
                if (logged_boff != expected_boff or logged_prg != expected_prg or logged_foff != expected_foff):
                    opcode_mismatch += 1
                ins = decode(prg_rom, record.prg_offset, pc)
                opcode_bytes = ins.raw.hex().upper()
                event: dict[str, Any] = {
                    "event": "exec",
                    "frame": frame,
                    "cycle": cycle,
                    "pc": f"0x{pc:04X}",
                    "active_bank": bank,
                    "window": record.window,
                    "address": record.to_dict(),
                    "ghidra_address": translator.ghidra_address(record),
                    "opcode_bytes": opcode_bytes,
                    "opcode_mnemonic": ins.mnemonic,
                    "opcode_text": f"{ins.mnemonic} {ins.text}".strip(),
                    "opcode_length": ins.length,
                    "opcode_legal": bool(ins.legal),
                    "registers": {
                        "a": f"0x{_hex_int(fields.get('a', '0')):02X}",
                        "x": f"0x{_hex_int(fields.get('x', '0')):02X}",
                        "y": f"0x{_hex_int(fields.get('y', '0')):02X}",
                        "p": f"0x{_hex_int(fields.get('p', '0')):02X}",
                        "s": f"0x{_hex_int(fields.get('s', '0')):02X}",
                    },
                    "trace_id": int(fields.get("trace_id", "-1")),
                }
                if not ins.legal:
                    invalid_opcodes += 1
                events.append(event)
            elif kind in ("BMAP", "BOTHER"):
                addr = _hex_int(fields.get("addr", "0"))
                raw_value = fields.get("raw", fields.get("value", "00"))
                eff_value = fields.get("eff", raw_value)
                event = {
                    "event": "mapper_write" if kind == "BMAP" else "other_window_write",
                    "frame": int(fields["frame"]),
                    "cycle": int(fields["cycle"]),
                    "pc_sampled": f"0x{_hex_int(fields.get('pcs', '0')):04X}",
                    "address": f"0x{addr:04X}",
                    "raw_value": f"0x{_hex_int(raw_value):02X}",
                    "effective_value": f"0x{_hex_int(eff_value):02X}",
                    "active_bank_before": int(fields.get("before", "-1")) if "before" in fields else None,
                    "active_bank_after": int(fields.get("after", fields.get("active_bank", "-1"))),
                    "region": fields.get("region", ""),
                    "flags": [f for f in fields.get("flags", "none").split(",") if f and f != "none"],
                }
                events.append(event)
            elif kind == "BWATCH":
                pc = _hex_int(fields.get("pc", "0"))
                bank = int(fields.get("bank", "-1"))
                events.append(
                    {
                        "event": "watchpoint",
                        "name": fields.get("name", ""),
                        "frame": int(fields["frame"]),
                        "cycle": int(fields["cycle"]),
                        "pc": f"0x{pc:04X}",
                        "active_bank": bank,
                        "registers": {
                            "a": f"0x{_hex_int(fields.get('a', '0')):02X}",
                            "x": f"0x{_hex_int(fields.get('x', '0')):02X}",
                            "y": f"0x{_hex_int(fields.get('y', '0')):02X}",
                            "p": f"0x{_hex_int(fields.get('p', '0')):02X}",
                            "s": f"0x{_hex_int(fields.get('s', '0')):02X}",
                        },
                    }
                )
        except Exception as exc:  # malformed trace line: collect, do not crash
            if len(parse_errors) < 20:
                parse_errors.append(f"line {line_no}: {type(exc).__name__}: {exc}")
    result["errors"].extend(parse_errors)

    exec_events = [e for e in events if e["event"] == "exec"]
    mapper_events = [e for e in events if e["event"] == "mapper_write"]
    other_events = [e for e in events if e["event"] == "other_window_write"]
    watch_events = [e for e in events if e["event"] == "watchpoint"]
    state_doc = _parse_runtime_state_bank_lines(traces_dir / "runtime_state.txt")

    banks_observed = Counter(e["active_bank"] for e in exec_events)
    switchable_banks = sorted(b for b in banks_observed if b != profile.fixed_bank)
    exec_by_window = Counter(e["window"] for e in exec_events)
    frames_with_exec = sorted({e["frame"] for e in exec_events})

    # ---- verification cases -------------------------------------------------
    def exec_where(pc: int, bank: int | None = None) -> list[dict[str, Any]]:
        out = []
        for e in exec_events:
            if int(e["pc"], 16) != pc:
                continue
            if bank is not None and e["active_bank"] != bank:
                continue
            out.append(e)
        return out

    def mapper_where(addr: int, value: str) -> list[dict[str, Any]]:
        out = []
        for e in mapper_events:
            if int(e["address"], 16) == addr and e["raw_value"].upper().endswith(value.upper()):
                out.append(e)
        return out

    cases: dict[str, Any] = {}
    b11_write = mapper_where(0xC015, "0B")
    b11_caller = exec_where(0xEE73, 15)
    b11_target = exec_where(0xBBB6, 11)
    b11_target_other = [e["active_bank"] for e in exec_where(0xBBB6) if e["active_bank"] != 11]
    b11_verified = bool(b11_write and b11_target)
    cases["bank11_ee73_bbb6"] = {
        "description": "Fixed-bank JSR $BBB6 at $EE73 after bank select $C015<-$0B",
        "mapper_write_observed": len(b11_write) > 0,
        "mapper_write_first": b11_write[0] if b11_write else None,
        "caller_fixed_exec_observed": len(b11_caller) > 0,
        "caller_fixed_first": b11_caller[0] if b11_caller else None,
        "target_bank11_exec_observed": len(b11_target) > 0,
        "target_first": b11_target[0] if b11_target else None,
        "target_observed_other_banks": sorted(set(b11_target_other)),
        "status": "runtime_verified" if b11_verified else ("partial" if (b11_write or b11_caller or b11_target) else "not_observed_in_windows"),
    }
    b12_write = mapper_where(0xC016, "0C")
    b12_caller = exec_where(0xEE7B, 15)
    b12_target = exec_where(0xB500, 12)
    cases["bank12_ee7b_b500"] = {
        "description": "Fixed-bank JSR $B500 at $EE7B after bank select $C016<-$0C",
        "mapper_write_observed": len(b12_write) > 0,
        "mapper_write_first": b12_write[0] if b12_write else None,
        "caller_fixed_exec_observed": len(b12_caller) > 0,
        "caller_fixed_first": b12_caller[0] if b12_caller else None,
        "target_bank12_exec_observed": len(b12_target) > 0,
        "target_first": b12_target[0] if b12_target else None,
        "status": "runtime_verified" if (b12_write and b12_target) else ("partial" if (b12_write or b12_caller or b12_target) else "not_observed_in_windows"),
    }
    b8_exec = exec_where(0x92B2, 8)
    b8_other = [e["active_bank"] for e in exec_where(0x92B2) if e["active_bank"] != 8]
    b8_write = mapper_where(0xC012, "08")
    cases["bank8_92b2"] = {
        "description": "Vblank poll loop at $92B2 executing with bank 8 selected",
        "mapper_write_to_bank8_observed": len(b8_write) > 0,
        "exec_bank8_observed": len(b8_exec) > 0,
        "first_frame": b8_exec[0]["frame"] if b8_exec else None,
        "first_event": b8_exec[0] if b8_exec else None,
        "observed_other_banks_at_pc": sorted(set(b8_other)),
        "status": "runtime_verified" if b8_exec else "not_observed_in_windows",
    }

    # ---- join with static resolution ---------------------------------------
    site_evidence: list[dict[str, Any]] = []
    if resolution:
        for site in resolution.get("sites", []):
            target_cpu = site.get("target_cpu_address")
            if not target_cpu:
                continue
            cpu = int(str(target_cpu), 16)
            selected = site.get("selected_bank")
            matching = exec_where(cpu, selected) if selected is not None else []
            all_at_pc = exec_where(cpu)
            observed_banks = sorted({e["active_bank"] for e in all_at_pc})
            caller_cpu = int(str(site["caller"]["cpu_address"]), 16)
            caller_bank = site["caller"]["physical_bank"]
            caller_matches = exec_where(caller_cpu, caller_bank)
            mismatch = selected is not None and any(e["active_bank"] != selected for e in all_at_pc)
            if selected is None:
                runtime_status = "static_unresolved_or_ambiguous_no_claim"
            elif matching:
                runtime_status = "matches_static_target"
            elif mismatch:
                runtime_status = "mismatch_static_target"
            else:
                runtime_status = "not_observed_in_trace_windows"
            site_evidence.append(
                {
                    "site_id": site.get("site_id"),
                    "static_status": site.get("status"),
                    "caller": site.get("caller"),
                    "target_cpu_address": target_cpu,
                    "selected_bank": selected,
                    "static_target": site.get("target"),
                    "runtime_status": runtime_status,
                    "caller_exec_observed": len(caller_matches),
                    "target_exec_observed_with_selected_bank": len(matching),
                    "observed_banks_at_target_pc": observed_banks,
                    "first_match": matching[0] if matching else None,
                }
            )

    runtime_evidence = {
        "schema": EVIDENCE_SCHEMA,
        "observation_classes": {
            "direct_runtime_observations": [
                "BEXEC active_bank field captured at instruction callback",
                "BMAP/BOTHER mapper-write events with region and bank before/after",
                "BWATCH watchpoint hits with active_bank",
            ],
            "inferred_bank_state": [
                "initial active_bank before first explicit write = reset assumption (bank 0, MAME convention; hardware power-on not specified by NESdev)",
            ],
        },
        "initial_bank": profile.initial_bank,
        "initial_bank_source": profile.initial_bank_source,
        "cases": cases,
        "sites": site_evidence,
    }

    verified_flags = {
        "bank11_ee73_bbb6": cases["bank11_ee73_bbb6"]["status"],
        "bank12_ee7b_b500": cases["bank12_ee7b_b500"]["status"],
        "bank8_92b2": cases["bank8_92b2"]["status"],
    }
    result["verification"] = verified_flags

    # ---- summary / header / events -----------------------------------------
    keys = state_doc.get("keys", {})
    summary = {
        "schema": TRACE_SCHEMA,
        "events_total": len(events),
        "exec_events": len(exec_events),
        "mapper_write_events": len(mapper_events),
        "other_window_write_events": len(other_events),
        "watchpoint_events": len(watch_events),
        "banks_observed_in_exec": {str(k): v for k, v in sorted(banks_observed.items())},
        "switchable_banks_observed": switchable_banks,
        "exec_by_window": dict(exec_by_window),
        "frames_with_exec": frames_with_exec,
        "mapper_write_events_by_region": dict(Counter(e["region"] for e in mapper_events)),
        "mapper_write_events_by_raw_value": dict(sorted(Counter(e["raw_value"] for e in mapper_events).items())),
        "mapper_write_events_by_effective_value": dict(sorted(Counter(e["effective_value"] for e in mapper_events).items())),
        "full_run_counters": {
            "bank_mapper_write_count": keys.get("bank_mapper_write_count"),
            "bank_other_write_count": keys.get("bank_other_write_count"),
            "bank_transition_count": keys.get("bank_transition_count"),
            "watch_hits": keys.get("watch_hits"),
            "bank_event_count": keys.get("bank_event_count"),
            "bank_event_truncated": keys.get("bank_event_truncated"),
        },
        "full_run_region_counts": state_doc.get("regions", {}),
        "full_run_value_counts": state_doc.get("values", {}),
        "initial_bank": keys.get("initial_bank", str(profile.initial_bank)),
        "initial_bank_source": keys.get("initial_bank_source", profile.initial_bank_source),
        "bank_events_logged": len(events),
        "address_consistency_mismatches": opcode_mismatch,
        "illegal_opcode_events": invalid_opcodes,
        "parse_errors": parse_errors,
        "notes": [
            "active_bank at execution is a direct trace observation (BEXEC/BWATCH); bank state before the first explicit register write is an inferred reset assumption.",
            "Dense EXEC windows are bounded; mapper-write events are logged for all writes in the hooked regions (no 3,000-entry cap).",
            "Frame labels in trace callbacks reflect FCEUX emu.framecount() at callback time (existing scripts show one-frame label offset).",
        ],
    }
    header = {
        "schema": TRACE_SCHEMA,
        "rom": rom_meta or {},
        "emulator": {"name": "FCEUX", "version": "2.8.1"},
        "mapper_profile": profile.to_dict(),
        "address_mapping": {
            "prg_file_offset": f"0x{translator.prg_file_offset:02X}",
            "bank_size": f"0x{profile.prg_bank_size:04X}",
            "switchable_window": ["0x8000", "0xBFFF"],
            "fixed_window": ["0xC000", "0xFFFF"],
            "fixed_bank": profile.fixed_bank,
        },
        "initial_state": {
            "active_bank": profile.initial_bank,
            "initial_bank_source": keys.get("initial_bank_source", profile.initial_bank_source),
            "bank_state_basis": "inferred until first explicit $C000-$FFFF write (BKEY/BMAP events); direct thereafter",
        },
        "raw_file": "traces/bank_trace_raw.txt",
        "events_file": result["events_file"],
        "notes": summary["notes"],
    }

    traces_dir.mkdir(parents=True, exist_ok=True)
    (traces_dir / "bank_trace_events.ndjson").write_text(
        "\n".join(json.dumps(e, sort_keys=True) for e in events) + ("\n" if events else ""), encoding="utf-8"
    )
    (traces_dir / "bank_trace_header.json").write_text(json.dumps(header, indent=2), encoding="utf-8")
    (traces_dir / "bank_trace_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (traces_dir / "cross_bank_runtime_evidence.json").write_text(json.dumps(runtime_evidence, indent=2), encoding="utf-8")

    result["summary"] = summary
    result["runtime_evidence"] = runtime_evidence
    result["status"] = "ok" if not parse_errors else "partial"
    return result
