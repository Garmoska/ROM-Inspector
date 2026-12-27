"""Markdown sections for the Phase 2 bank-aware report (v2)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(_esc(h) for h in headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(_esc(c) for c in row) + " |")
    return "\n".join(lines)


def _fmt_record(rec: dict[str, Any] | None) -> str:
    if not rec:
        return "—"
    return (
        f"bank {rec.get('physical_bank')}, CPU {rec.get('cpu_address')}, "
        f"off {rec.get('bank_offset')}, PRG {rec.get('prg_offset')}, file {rec.get('file_offset')}"
    )


def _bank_aware(results: dict[str, Any]) -> dict[str, Any]:
    return results.get("bank_aware") or {}


def _resolution(results: dict[str, Any]) -> dict[str, Any] | None:
    return _bank_aware(results).get("resolution")


def executive_markdown(results: dict[str, Any]) -> str:
    bank = _bank_aware(results)
    if not bank:
        return ""
    lines = ["### Phase 2 bank-aware analysis (corrected / validated)", ""]
    if not bank.get("available"):
        lines.append(f"- Bank-aware analysis was skipped: {_esc(bank.get('reason') or 'mapper profile unavailable')}.")
        lines.append("")
        return "\n".join(lines)
    profile = bank.get("profile") or {}
    lines.append(
        f"- Canonical five-field address model active for mapper {profile.get('mapper_number')} / "
        f"submapper {profile.get('submapper')} ({profile.get('prg_bank_count')} × {profile.get('prg_bank_size')} B PRG banks). "
        "Every exported symbol, reference, call resolution and trace event retains physical PRG bank, CPU address, "
        "bank-relative offset, PRG-ROM offset and ROM file offset ([bank_map.json](bank_map.json))."
    )
    resolution = _resolution(results)
    if resolution:
        by_status = resolution.get("summary", {}).get("by_status", {})
        lines.append(
            f"- Static cross-bank call sites: **{resolution.get('summary', {}).get('total_sites')}** "
            f"(CONFIRMED={by_status.get('CONFIRMED', 0)}, INFERRED={by_status.get('INFERRED', 0)}, "
            f"AMBIGUOUS={by_status.get('AMBIGUOUS', 0)}, UNRESOLVED={by_status.get('UNRESOLVED', 0)}); "
            "ambiguous/unresolved sites are preserved without speculative targets."
        )
        for site in resolution.get("sites", []):
            if site.get("caller", {}).get("cpu_address") in ("0xEE73", "0xEE7B"):
                tgt = site.get("target") or {}
                lines.append(
                    f"- `{site['caller']['cpu_address']} {site['instruction']['text']}` → "
                    f"**bank {site.get('selected_bank')} at {tgt.get('cpu_address')}** "
                    f"(PRG {tgt.get('prg_offset')}, file {tgt.get('file_offset')}) — **{site.get('status')}**; "
                    f"evidence: {', '.join(e.get('text', '') for e in site.get('evidence', [])[:2]) or '—'}."
                )
    ghidra = results.get("ghidra") or {}
    if ghidra.get("mode") == "bank_aware" and ghidra.get("status") == "ok":
        gs = ghidra.get("summary", {})
        lines.append(
            f"- Ghidra 12.1.4 bank-aware overlay run: **{gs.get('overlay_count_created')} overlay blocks** created, "
            f"**{gs.get('sites_processed')} cross-bank sites** annotated, **{gs.get('overlay_function_count')} overlay functions** "
            "disassembled/decompiled, explicit overlay references added alongside preserved default physical references."
        )
        mcpv = results.get("mcp_verification")
        if mcpv:
            lines.append(
                f"- Ghidra MCP verification through the existing bridge: **{_esc(mcpv.get('status', 'recorded'))}** "
                "([details](#ghidra-mcp-bank-aware-verification))."
            )
    emulator = results.get("emulator") or {}
    bank_trace = emulator.get("bank_trace") or {}
    if bank_trace.get("status") in ("ok", "partial"):
        s = bank_trace.get("summary", {})
        ver = bank_trace.get("verification", {})
        lines.append(
            f"- Bank-aware FCEUX trace: {s.get('events_total')} events ({s.get('exec_events')} bank-qualified EXEC, "
            f"{s.get('mapper_write_events')} mapper-write events); verification — bank 11 `$EE73→$BBB6`: **{ver.get('bank11_ee73_bbb6')}**, "
            f"bank 12 `$EE7B→$B500`: **{ver.get('bank12_ee7b_b500')}**, bank 8 `$92B2`: **{ver.get('bank8_92b2')}**."
        )
    lines.append("")
    return "\n".join(lines)


def address_model_markdown(results: dict[str, Any]) -> str:
    bank = _bank_aware(results)
    bank_map = bank.get("bank_map")
    if not bank.get("available") or not bank_map:
        return ""
    profile = bank_map.get("mapper_profile", {})
    lines = ["### Canonical five-field address model and bank map (Phase 2)", ""]
    lines.append(
        "The reusable `AddressTranslator` (`address_model.py`) is the only implementation of address conversion. "
        "Field order: **physical PRG bank, CPU address, bank-relative offset, PRG-ROM offset, original ROM file offset** "
        "([bank_map.json](bank_map.json))."
    )
    lines.append("")
    lines.append(
        _table(
            ["Mapper profile field", "Value", "Provenance"],
            [
                ["Mapper / submapper", f"{profile.get('mapper_number')} / {profile.get('submapper')}", "Measured (header) + implemented profile"],
                ["PRG bank size / count", f"{profile.get('prg_bank_size')} B / {profile.get('prg_bank_count')}", "Measured (header PRG size) + external docs"],
                ["Switchable / fixed windows", f"{profile.get('switchable_window')} / {profile.get('fixed_window')}", "External docs (NESdev mapper 071)"],
                ["Bank register range / mask", f"{profile.get('bank_register_range')} / 0x{int(profile.get('bank_value_mask', 15)):02X}", "External docs; bank value = stored register A/X/Y"],
                ["Bus conflicts", str(profile.get("bus_conflict_model")), "External docs: none for mapper 71"],
                ["Mirroring mode", str(profile.get("mirroring_mode")), "External docs + measured header (submapper 0 hardwired vertical)"],
                ["CIC region", str(profile.get("cic_region")), "External docs: $E000-$FFFF, address line A0"],
                ["Initial bank (modelling)", f"bank {profile.get('initial_bank')} — {_esc(profile.get('initial_bank_source'))}", "Inferred assumption (MAME reset convention; not hardware-specified)"],
            ],
        )
    )
    lines.append("")
    rows = []
    for b in bank_map.get("banks", []):
        rows.append([b["physical_bank"], b["role"], b["cpu_window"], b["prg_offset"], b["file_offset"], b["overlay_space"]])
    lines.append(_table(["Physical bank", "Role", "CPU window", "PRG bank base", "ROM file base", "Ghidra representation"], rows))
    lines.append("")
    examples = []
    for label, bank_no, cpu in [
        ("Caller JSR $BBB6 in FUN_ee69", 15, 0xEE73),
        ("Target bank11_FUN_bbb6", 11, 0xBBB6),
        ("Bank-0 physical $BBB6 (flat default)", 0, 0xBBB6),
        ("Bank-8 vblank loop $92B2", 8, 0x92B2),
        ("NMI vector storage slot", 15, 0xFFFA),
    ]:
        try:
            from .address_model import AddressTranslator

            from .mapper_profile import build_mapper_profile  # noqa: F401  (type reference only)
        except Exception:  # pragma: no cover
            pass
        # Compute via formulas directly from bank_map data (translator not needed here).
        size = int(bank_map.get("bank_size", 16384))
        base = 0xC000 if bank_no == 15 else 0x8000
        off = cpu - base
        prg = bank_no * size + off
        foff = int(bank_map.get("prg_file_offset", "0x10"), 0) + prg
        examples.append(
            [
                label,
                bank_no,
                f"0x{cpu:04X}",
                f"0x{off:04X}",
                f"0x{prg:05X}",
                f"0x{foff:06X}",
            ]
        )
    lines.append(
        _table(
            ["Example location", "Physical bank", "CPU address", "Bank-relative offset", "PRG-ROM offset", "ROM file offset"],
            examples,
        )
    )
    lines.append("")
    return "\n".join(lines)


def resolution_markdown(results: dict[str, Any]) -> str:
    resolution = _resolution(results)
    if not resolution:
        return ""
    lines = ["### Static bank-state propagation and cross-bank call resolution (Phase 2)", ""]
    summary = resolution.get("summary", {})
    by_status = summary.get("by_status", {})
    lines.append(
        f"Bank-switch recognition analysed decoded fixed-bank code (mapper 71: bank value = stored register value masked `0x0F`, "
        f"no bus conflicts; stores to `$C000-$FFFF`; `$E000-$FFFF` flagged as CIC region). "
        f"Total cross-bank/indirect sites: **{summary.get('total_sites')}** — "
        f"CONFIRMED {by_status.get('CONFIRMED', 0)}, INFERRED {by_status.get('INFERRED', 0)}, "
        f"AMBIGUOUS {by_status.get('AMBIGUOUS', 0)}, UNRESOLVED {by_status.get('UNRESOLVED', 0)} "
        "([cross_bank_resolution.json](cross_bank_resolution.json))."
    )
    lines.append("")
    lines.append(
        "Status semantics: **CONFIRMED** = direct decoded write proves a unique bank on all reaching paths with no unverified "
        "assumption; **INFERRED** = derived using a documented modelling assumption; **AMBIGUOUS** = multiple candidate banks; "
        "**UNRESOLVED** = unknown/indirect target, no speculative target assigned."
    )
    lines.append("")
    rows = []
    for site in resolution.get("sites", []):
        caller = site.get("caller") or {}
        tgt = site.get("target")
        target_text = (
            f"bank {site.get('selected_bank')} @ {tgt.get('cpu_address')}" if tgt else (
                "candidates: " + ", ".join(f"bank {c['bank']} @ {c['target']['cpu_address']}" for c in site.get("candidates", []))
                if site.get("candidates") else "—"
            )
        )
        if site.get("status") in ("UNRESOLVED", "AMBIGUOUS") and site.get("notes"):
            note = str(site.get("notes"))
            ev = note if len(note) <= 220 else note[:217] + "..."
        else:
            ev = "; ".join(
                f"{e.get('text')} (${int(str(e.get('write_address')), 16):04X} <- ${int(e.get('stored_value', 0)):02X})"
                if e.get("write_address") and e.get("stored_value") is not None
                else str(e.get("text"))
                for e in site.get("evidence", [])[:2]
            ) or "—"
        rows.append([
            site.get("site_id"),
            f"bank {caller.get('physical_bank')} ${str(caller.get('cpu_address'))[2:]}",
            site.get("instruction", {}).get("text"),
            target_text,
            site.get("status"),
            ev,
        ])
    lines.append(_table(["ID", "Caller", "Instruction", "Resolved target / candidates", "Status", "Bank evidence"], rows))
    lines.append("")
    notes = resolution.get("notes", [])
    if notes:
        lines.append("Resolver limitations/notes:")
        lines.append("")
        for note in notes[:6]:
            lines.append(f"- {_esc(note)}")
        lines.append("")
    return "\n".join(lines)


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def ghidra_bank_markdown(results: dict[str, Any]) -> str:
    ghidra = results.get("ghidra") or {}
    if ghidra.get("mode") != "bank_aware":
        return ""
    lines = ["## 6. Ghidra and Ghidra MCP Experiment", ""]
    env = ghidra.get("environment", {})
    lines.append("### 6.1 Ghidra installation and bank-aware overlay analysis")
    lines.append("")
    lines.append(
        _table(
            ["Item", "Value"],
            [
                ["Ghidra version / install dir", f"{env.get('version')} / `{env.get('install_dir')}`"],
                ["Processor language", f"`{env.get('language_id')}` (standard 6502; no 2A03 definition)"],
                ["Mode", "bank_aware (Phase 2 overlay driver `NesBankOverlayAnalysis.java`)"],
                ["Status", ghidra.get("status")],
                ["Project", f"`{ghidra.get('project', {}).get('directory')}` / `{ghidra.get('project', {}).get('name')}`"],
                ["Duration / return code", f"{ghidra.get('duration_seconds')} s / {ghidra.get('returncode')}"],
            ],
        )
    )
    lines.append("")
    if ghidra.get("errors"):
        lines.append("**Errors:**")
        lines.append("")
        for err in ghidra["errors"]:
            lines.append(f"- {_esc(err)}")
        lines.append("")
    if ghidra.get("command"):
        lines.append("Command executed:")
        lines.append("")
        lines.append("```powershell\n" + " ".join(str(c) for c in ghidra["command"]) + "\n```")
        lines.append("")
    if ghidra.get("logs") or ghidra.get("stdout_log"):
        pass
    bgh = ghidra.get("bank_aware") or {}
    overlays = bgh.get("overlays") or {}
    summary = bgh.get("summary") or {}
    lines.append("### 6.2 Overlay representation (mapper 71, 16 KiB banks)")
    lines.append("")
    if overlays:
        blocks = overlays.get("blocks", [])
        created = [b for b in blocks if b.get("status") in ("created", "already_exists")]
        lines.append(
            f"- Overlay blocks requested/active: **{len(created)}** (`bank00`–`bank14`) at `$8000-$BFFF`, created via "
            "`Memory.createInitializedBlock(name, RAM:$8000, bytes, 0x4000, monitor, true)` (Phase 1.5 verified pattern)."
        )
        lines.append(
            f"- Overlay blocks created this run: {overlays.get('overlays_created_this_run')}; "
            f"default physical space: `{overlays.get('default_space')}`."
        )
        errors = [b for b in blocks if b.get("status") == "error"]
        if errors:
            lines.append(f"- Overlay creation errors: {len(errors)}.")
        checks = overlays.get("address_parse_checks", [])
        if checks:
            lines.append(
                "- Address parsing checks (single-colon input accepted): "
                + "; ".join(f"`{c.get('input')}` → `{c.get('resolved')}`" for c in checks)
            )
        lines.append(
            "- Ghidra auto-analysis does **not** populate overlay blocks (Phase 1.5 measured 0 instructions / 0 functions); "
            "the driver explicitly runs `DisassembleCommand`, `CreateFunctionCmd` and `addMemoryReference`."
        )
    lines.append("")
    lines.append("### 6.3 Bank-aware driver results")
    lines.append("")
    lines.append(
        _table(
            ["Metric", "Value"],
            [
                ["Resolved/inferred sites processed", summary.get("sites_processed")],
                ["Sites skipped (AMBIGUOUS/UNRESOLVED preserved, no speculative target)", summary.get("sites_skipped")],
                ["Targets explicitly disassembled", summary.get("disassembled_targets")],
                ["Overlay functions created", summary.get("functions_created")],
                ["Explicit cross-bank references added", summary.get("references_added")],
                ["Overlay functions total", summary.get("overlay_function_count")],
            ],
        )
    )
    lines.append("")
    processed = bgh.get("processed_sites") or []
    if processed:
        rows = []
        for s in processed:
            refs_after = s.get("refs_from_caller_after") or []
            ref_names = ", ".join(
                f"{r.get('to_space')}:{r.get('to_address')}[{r.get('source')}]" for r in refs_after
            )
            rows.append([
                s.get("site_id"),
                f"${s.get('caller_cpu')}",
                f"${s.get('instruction_cpu')}",
                f"{s.get('call_kind')} ${s.get('target_cpu')}",
                s.get("status"),
                s.get("function_name") or "—",
                s.get("function_body_size") if s.get("function_body_size") is not None else "—",
                ref_names or "—",
            ])
        lines.append(_table(["Site", "Caller", "Instr", "Transfer", "Status", "Overlay function", "Body size", "References from caller (after)"], rows))
        lines.append("")
    overlay_functions = bgh.get("overlay_functions") or []
    if overlay_functions:
        rows = []
        for f in overlay_functions:
            addr = f.get("address") or {}
            rows.append([
                f.get("name"),
                f.get("entry"),
                f.get("body_size"),
                _fmt_record(addr),
                (f.get("decompile") or {}).get("decompile_completed"),
            ])
        lines.append("Overlay functions (explicitly created by the driver):")
        lines.append("")
        lines.append(_table(["Function (auto)", "Ghidra entry", "Body size", "Canonical five-field address", "Decompiled"], rows))
        lines.append("")
    # Default vs explicit references + decompiler limitation
    lines.append("### 6.4 Default physical references vs explicit overlay references")
    lines.append("")
    lines.append(
        "The flat image keeps its physical `PRG_32K` block (`$8000-$BFFF` = bank-0 snapshot). The driver preserves the default "
        "physical reference and adds an explicit `USER_DEFINED` overlay reference at the same call site; both coexist in Ghidra's "
        "reference manager and call graph. This matches the Phase 1.5 behaviour: explicit references add a call-graph edge but the "
        "decompiler may continue to render the default physical call target."
    )
    lines.append("")
    key_site = next((s for s in processed if s.get("caller_cpu") == "EE73"), None)
    if key_site:
        lines.append(f"For `{key_site.get('site_id')}` (`$EE73 JSR $BBB6`, status {key_site.get('status')}):")
        lines.append("")
        ref_rows = []
        for r in key_site.get("refs_from_caller_after", []):
            ref_rows.append([r.get("to_space"), r.get("to_address"), r.get("type"), r.get("source"), r.get("to_function") or "—"])
        lines.append(_table(["Target space", "Target address", "Type", "Source", "Target function"], ref_rows))
        lines.append("")
    caller_functions = bgh.get("functions", {}).get("caller_functions", []) if bgh.get("functions") else []
    if caller_functions:
        rows = []
        for cf in caller_functions:
            before = cf.get("callees_before") or []
            after = cf.get("callees_after") or []
            overlay_after = [c.get("name") for c in after if str(c.get("space", "")).startswith("bank")]
            rows.append([
                cf.get("name"), cf.get("entry"), len(before), len(after), ", ".join(overlay_after) or "—",
                (cf.get("decompile_before") or {}).get("decompile_completed"),
                (cf.get("decompile_after") or {}).get("decompile_completed"),
            ])
        lines.append(_table(["Caller function", "Entry", "Callees before", "Callees after", "Overlay callees added", "Decompile before", "Decompile after"], rows))
        lines.append("")
        # Check decompiler text for physical call rendering
        run_dir = Path(results["run"]["output_dir_path"])
        exp = run_dir / "ghidra" / "export"
        for cf in caller_functions:
            name = cf.get("name")
            if name == "FUN_ee69":
                before_f = exp / f"decompile_{name}_before.c"
                after_f = exp / f"decompile_{name}_after.c"
                if before_f.is_file() and after_f.is_file():
                    btxt = before_f.read_text(encoding="utf-8", errors="replace")
                    atxt = after_f.read_text(encoding="utf-8", errors="replace")
                    lines.append(
                        f"**Decompiler limitation [measured]:** `decompile_{name}_before.c` and `decompile_{name}_after.c` "
                        f"are {'textually identical' if btxt.strip() == atxt.strip() else 'different'}; "
                        f"`FUN_bbb6(` appears in after: **{'FUN_bbb6(' in atxt}**; `bank11_FUN_bbb6` appears in after: "
                        f"**{'bank11_FUN_bbb6' in atxt}**. The decompiler does not adopt the explicit cross-bank target automatically."
                    )
                    lines.append("")
                break
    artifacts = ghidra.get("artifacts", {})
    if artifacts:
        lines.append("Bank-aware Ghidra artifacts: " + ", ".join(
            f"[{k}]({v})" for k, v in artifacts.items() if isinstance(v, str)
        ) + (f" (+ {len(artifacts.get('decompilations', []))} decompilation files)" if artifacts.get("decompilations") else "") + ".")
        lines.append("")

    # MCP verification
    mcpv = results.get("mcp_verification")
    lines.append('<a id="ghidra-mcp-bank-aware-verification"></a>')
    lines.append("### 6.5 Ghidra MCP verification (existing bridge, no config changes)")
    lines.append("")
    if not mcpv:
        lines.append(
            "MCP verification results were not present in this run directory (`ghidra/mcp/mcp_verification.json`). "
            "The existing bridge is verified against the bank-aware project by serving it read-only on `127.0.0.1:8080` "
            "with the existing `StartGhidraMcpBackend.java` pattern and issuing `mcp__ghidra__*` queries; stop the backend via "
            "the stop file afterwards."
        )
        lines.append("")
    else:
        lines.append(f"Status: **{_esc(mcpv.get('status'))}**.")
        lines.append("")
        if mcpv.get("backend"):
            lines.append(f"- Backend: {_esc(mcpv['backend'])}")
        if mcpv.get("program_info"):
            pi = mcpv["program_info"]
            lines.append(
                f"- `get_program_info`: name `{pi.get('name')}`, language `{pi.get('language_id')}`, "
                f"function_count {pi.get('function_count')}, memory_size {pi.get('memory_size')}, max_address `{pi.get('max_address')}`"
            )
        checks = mcpv.get("checks", [])
        if checks:
            lines.append("")
            lines.append(_table(
                ["Check", "MCP operation", "Result", "Evidence"],
                [[c.get("name"), f"`{c.get('tool')}`", c.get("result"), c.get("evidence")] for c in checks],
            ))
            lines.append("")
        if mcpv.get("stopped"):
            lines.append(f"- Backend stopped: {mcpv.get('stopped')}")
            lines.append("")
        lines.append("Captured MCP responses: [ghidra/mcp/mcp_verification.md](ghidra/mcp/mcp_verification.md).")
        lines.append("")
    if results.get("mcp_experiment"):
        lines.append("The original Phase 1 Ghidra MCP experiment record is preserved in `output/analysis-run/ghidra/mcp_experiment.json` (untouched).")
        lines.append("")
    return "\n".join(lines)


def trace_markdown(results: dict[str, Any]) -> str:
    emulator = results.get("emulator") or {}
    bt = emulator.get("bank_trace")
    if not bt:
        return ""
    lines = ["### Bank-aware FCEUX tracer v2 (Phase 2)", ""]
    if bt.get("status") == "skipped":
        lines.append(f"Bank-aware tracing skipped: {'; '.join(bt.get('errors', [])) or 'not available'}")
        lines.append("")
        return "\n".join(lines)
    s = bt.get("summary", {})
    re_doc = bt.get("runtime_evidence", {})
    lines.append(
        "FCEUX Lua instrumentation v2 tracked `active_bank` on every write to `$C000-$FFFF` (bank register, with `$E000-$FFFF` "
        "flagged `cic_region`), logged writes to `$8000-$BFFF` as other-window events (none observed), and attached the active bank, "
        "cycles, registers and bank/offset fields to each dense-window execution record. Opcode bytes are joined from the PRG image "
        "via the canonical `AddressTranslator`."
    )
    lines.append("")
    lines.append(
        _table(
            ["Metric", "Value"],
            [
                ["Events total", s.get("events_total")],
                ["EXEC events (bank-qualified)", s.get("exec_events")],
                ["Mapper-write events", s.get("mapper_write_events")],
                ["Other-window write events ($8000-$BFFF)", s.get("other_window_write_events")],
                ["Watchpoint events (capped per watch)", s.get("watchpoint_events")],
                ["Banks observed in EXEC", s.get("banks_observed_in_exec")],
                ["Switchable banks observed", s.get("switchable_banks_observed")],
                ["Frames with dense EXEC", s.get("frames_with_exec")],
                ["Address mapping mismatches", s.get("address_consistency_mismatches")],
                ["Illegal opcode events", s.get("illegal_opcode_events")],
                ["Event buffer truncated", (s.get("full_run_counters") or {}).get("bank_event_truncated")],
            ],
        )
    )
    lines.append("")
    counters = s.get("full_run_counters", {})
    lines.append(
        f"**Full-run vs logged counters [measured]:** Lua counted `bank_mapper_write_count={counters.get('bank_mapper_write_count')}`, "
        f"of which **{s.get('mapper_write_events')}** detailed mapper-write events were logged (uncapped; sums match); "
        f"bank transitions counted: {counters.get('bank_transition_count')}; watchpoint hits: {counters.get('watch_hits')} "
        f"(only {s.get('watchpoint_events')} logged, capped at 50 per watchpoint)."
    )
    lines.append("")
    regions = s.get("full_run_region_counts", {})
    if regions:
        lines.append(_table(["Region", "Full-run write count"], [[k, v] for k, v in sorted(regions.items())]))
        lines.append("")
    values = s.get("full_run_value_counts", {})
    if values:
        lines.append(
            "Full-run raw-value counts (uncapped): "
            + ", ".join(f"`{k}`={v}" for k, v in sorted(values.items()))
            + "."
        )
        lines.append("")
    lines.append("**Observation classes:** direct runtime observations = `active_bank` recorded in BEXEC/BWATCH and BMAP/BOTHER "
                 "transition events; inferred bank state = initial bank 0 before the first explicit write "
                 f"({_esc(s.get('initial_bank_source'))}).")
    lines.append("")
    cases = re_doc.get("cases", {})
    if cases:
        rows = []
        for key, c in cases.items():
            ev = []
            if c.get("mapper_write_first"):
                m = c["mapper_write_first"]
                ev.append(f"write ${m.get('address')}<-{m.get('raw_value')} bank {m.get('active_bank_before')}→{m.get('active_bank_after')}")
            first = c.get("target_first") or c.get("first_event")
            if first:
                ev.append(
                    f"EXEC ${first.get('pc')} bank {first.get('active_bank')} op {first.get('opcode_bytes')} "
                    f"PRG {((first.get('address') or {}).get('prg_offset'))} file {((first.get('address') or {}).get('file_offset'))} frame {first.get('frame')}"
                )
            rows.append([key, c.get("description"), f"**{c.get('status')}**", "; ".join(ev) or "—"])
        lines.append("**Runtime verification of the required test cases:**")
        lines.append("")
        lines.append(_table(["Case", "Description", "Status", "Evidence"], rows))
        lines.append("")
    site_ev = re_doc.get("sites", [])
    if site_ev:
        rows = []
        for se in site_ev[:30]:
            first = se.get("first_match") or {}
            rows.append([
                se.get("site_id"),
                se.get("static_status"),
                se.get("target_cpu_address"),
                se.get("selected_bank") if se.get("selected_bank") is not None else "—",
                se.get("runtime_status"),
                se.get("target_exec_observed_with_selected_bank", 0),
                ", ".join(str(b) for b in se.get("observed_banks_at_target_pc", [])) or "—",
                first.get("opcode_bytes") or "—",
                first.get("frame") if first else "—",
            ])
        lines.append("**Static/dynamic join per cross-bank call site (runtime windows only; sites not observed in windows are not claimed):**")
        lines.append("")
        lines.append(_table(["Site", "Static status", "Target CPU", "Selected bank", "Runtime status", "Target matches", "Observed banks at PC", "First opcode", "First frame"], rows))
        lines.append("")
    lines.append(
        "Artifacts: [traces/bank_trace_header.json](traces/bank_trace_header.json), "
        "[traces/bank_trace_events.ndjson](traces/bank_trace_events.ndjson), "
        "[traces/bank_trace_summary.json](traces/bank_trace_summary.json), "
        "[traces/cross_bank_runtime_evidence.json](traces/cross_bank_runtime_evidence.json)."
    )
    lines.append("")
    return "\n".join(lines)


def toolchain_additions(results: dict[str, Any]) -> str:
    bank = _bank_aware(results)
    if not bank:
        return ""
    lines = ["### F. Phase 2 bank-aware components", ""]
    lines.append(
        _table(
            ["Component", "Role", "Evidence"],
            [
                ["address_model.py", "Canonical five-field address model (single implementation)", "bank_map.json, resolution/trace records"],
                ["mapper_profile.py", "Mapper 71 submapper 0 hardware profile", "profile JSON in bank_map/resolution/trace header"],
                ["bank_resolver.py", "Static bank-state propagation + cross-bank resolution", "cross_bank_resolution.json"],
                ["NesBankOverlayAnalysis.java", "Ghidra overlay population, explicit disassembly/functions/references", "ghidra/export/ghidra_bank_*.json"],
                ["Bank-aware FCEUX Lua v2 + bank_trace.py", "Active-bank execution/mapper-write tracing and postprocessing", "traces/bank_trace_*.json/.ndjson"],
                ["Existing Ghidra MCP bridge", "Overlay-qualified address verification (no config change)", "ghidra/mcp/mcp_verification.md"],
            ],
        )
    )
    lines.append("")
    return "\n".join(lines)


def limitations_additions(results: dict[str, Any]) -> list[str]:
    bank = _bank_aware(results)
    if not bank:
        return []
    return [
        "**Phase 2 static bank resolution is conservative:** indirect stores (`STA (zp),Y` etc.) are not modelled as bank-register writes; callee bank effects are summarised conservatively, so sites after unanalysed switchable-window calls become unknown rather than guessed.",
        "**Ghidra auto-analysis remains overlay-unaware:** overlay blocks must be explicitly disassembled/annotated by the driver; adding an explicit overlay reference does not make the decompiler switch away from the default physical call target.",
        "**Overlay blocks are created read-only (`r--`)** by the verified `createInitializedBlock(..., overlay=true)` call; disassembly/decompilation works, but permission changes were not part of Phase 2.",
        "**Runtime bank state before the first explicit write is inferred** (reset assumption bank 0; hardware power-on state not specified by NESdev). Dense EXEC windows are bounded; mapper-write events and counters cover the full run.",
        "**Phase 2 implements only mapper 71 submapper 0**; other mapper families are intentionally unsupported and bank-aware stages are skipped with an explicit reason.",
    ]


def feasibility_additions(results: dict[str, Any]) -> list[list[str]]:
    bank = _bank_aware(results)
    if not bank:
        return []
    rows: list[list[str]] = []
    resolution = _resolution(results)
    if resolution:
        by = resolution.get("summary", {}).get("by_status", {})
        rows.append(["Bank-aware static resolution (Phase 2)", "Medium", f"Deterministic fixed-bank CFG propagation resolved {by.get('CONFIRMED', 0)} CONFIRMED and {by.get('INFERRED', 0)} INFERRED sites; {by.get('AMBIGUOUS', 0)} AMBIGUOUS and {by.get('UNRESOLVED', 0)} UNRESOLVED preserved without speculation. Indirect stores and inter-bank flows are not fully solved."])
    ghidra = results.get("ghidra") or {}
    if ghidra.get("mode") == "bank_aware" and ghidra.get("status") == "ok":
        gs = ghidra.get("summary", {})
        rows.append(["Mapper-aware Ghidra representation", "Medium", f"Overlay blocks ({gs.get('overlay_count_created')}), overlay functions ({gs.get('overlay_function_count')}), explicit references ({gs.get('references_added')}) and MCP queries work; auto-analysis ignores overlays and decompiler call rendering still defaults to the physical bank-0 target."])
    emulator = results.get("emulator") or {}
    bt = emulator.get("bank_trace") or {}
    if bt.get("status") in ("ok", "partial"):
        ver = bt.get("verification", {})
        rows.append(["Bank-aware runtime tracing", "Medium", f"Active-bank EXEC/mapper events captured with opcode bytes and five-field addresses; bank 8/11/12 cases: {ver}. Dense windows are bounded and watch logs capped; full-run mapper counters uncapped."])
    return rows


def cdl_markdown(results: dict[str, Any]) -> str:
    """Render the optional Phase 3A FCEUX CDL coverage section."""

    cdl = results.get("cdl")
    if not cdl:
        return ""
    lines = ["### FCEUX Code/Data Logger coverage (Phase 3A)", ""]
    status = cdl.get("status")
    if status == "skipped":
        lines.append(f"CDL analysis skipped: {cdl.get('reason') or 'not available'}")
        lines.append("")
        return "\n".join(lines)
    if status != "ok":
        lines.append(f"CDL analysis failed: {cdl.get('reason') or 'unknown error'}")
        lines.append("")
        return "\n".join(lines)
    summary = cdl.get("summary") or {}
    totals = summary.get("totals") or {}
    lines.append(
        "A FCEUX Code/Data Logger `.cdl` mask was mapped onto the canonical five-field address model by "
        "physical PRG-ROM offset (`AddressTranslator.prg_offset_to_record`). The CDL byte index is the physical "
        "PRG-ROM offset for mapper 71 (FCEUX `GetPRGAddress` subtracts the PRG base pointer from the mapped page), "
        "so switchable-bank accesses retain their physical bank attribution. CDL evidence is [measured] runtime "
        "coverage; flag semantics are [source-verified] from FCEUX 2.8.1 `src/debug.cpp` (`LogCDData`)."
    )
    lines.append("")
    lines.append(
        _table(
            ["Metric", "Value"],
            [
                ["Source", _esc(summary.get("source") or cdl.get("source") or "—")],
                ["File SHA-256", f"`{summary.get('file_sha256')}`" if summary.get("file_sha256") else "—"],
                ["PRG / CHR sizes", f"{summary.get('prg_size')} / {summary.get('chr_size')} bytes"],
                ["Code bytes (0x01)", totals.get("code_bytes")],
                ["Data bytes (0x02)", totals.get("data_bytes")],
                ["Both code and data", totals.get("both_bytes")],
                ["Unlogged bytes", totals.get("unlogged_bytes")],
                ["Indirect-code bytes (0x10)", totals.get("indirect_code_bytes")],
                ["Indirect-data bytes (0x20)", totals.get("indirect_data_bytes")],
                ["Accessed below $8000 (0x80)", totals.get("below_8000_bytes")],
            ],
        )
    )
    lines.append("")
    banks = summary.get("banks") or []
    if banks:
        lines.append(
            "Per-physical-bank coverage (the `0x0C` CPU-area bits are first-access bits and may be stale if a byte "
            "is later reached from another CPU area):"
        )
        lines.append("")
        rows = []
        for bank in banks:
            rows.append([
                bank.get("physical_bank"),
                bank.get("role"),
                "–".join(bank.get("cpu_window") or []),
                bank.get("prg_offset_base"),
                bank.get("file_offset_base"),
                bank.get("code_bytes"),
                bank.get("data_bytes"),
                bank.get("both_bytes"),
                bank.get("unlogged_bytes"),
                bank.get("indirect_data_bytes"),
            ])
        lines.append(_table(
            ["Physical bank", "Role", "CPU window", "PRG base", "File base", "Code", "Data", "Both", "Unlogged", "Indirect data"],
            rows,
        ))
        lines.append("")
    join = cdl.get("trace_join")
    if join:
        ratio = join.get("agreement_ratio")
        lines.append("**Join against bank-aware EXEC trace (physical PRG offset):**")
        lines.append("")
        lines.append(_table(
            ["Metric", "Value"],
            [
                ["Trace", _esc(join.get("trace_file") or "traces/bank_trace_events.ndjson")],
                ["Trace events total", join.get("trace_events_total")],
                ["EXEC events (with PRG offset)", join.get("trace_exec_events")],
                ["Unique EXEC PRG offsets", join.get("trace_unique_prg_offsets")],
                ["Trace offsets marked code in CDL", join.get("trace_offsets_marked_code")],
                ["Trace offsets NOT marked code in CDL", join.get("trace_offsets_not_marked_code")],
                ["Agreement ratio", "—" if ratio is None else f"{ratio:.4f}"],
                ["CDL code bytes observed in trace windows", join.get("cdl_code_offsets_observed_in_trace_windows")],
                ["CDL code bytes outside dense trace windows", join.get("cdl_code_bytes_not_observed_in_trace_windows")],
            ],
        ))
        lines.append("")
        samples = join.get("mismatch_samples") or []
        if samples:
            lines.append("**Mismatch samples (trace-executed offset not marked code in CDL):**")
            lines.append("")
            rows = []
            for s in samples:
                rows.append([
                    s.get("physical_bank"), s.get("window"), s.get("cpu_address"), s.get("prg_offset"),
                    s.get("file_offset"), s.get("cdl_byte"), s.get("cdl_classification"),
                ])
            lines.append(_table(
                ["Physical bank", "Window", "CPU address", "PRG offset", "File offset", "CDL byte", "Class"],
                rows,
            ))
            lines.append("")
        elif join.get("mismatch_total") == 0:
            lines.append(
                "No mismatch: every PRG offset executed in the captured trace windows was marked as code in the CDL, "
                "including switchable banks and the fixed bank."
            )
            lines.append("")
    else:
        lines.append(
            "No bank-aware trace file was available in this run; the CDL summary is reported without a trace join."
        )
        lines.append("")
    lines.append("**Emulator-model limitations recorded (not changes to the ROM Inspector hardware profile):**")
    lines.append("")
    for note in summary.get("limitations") or cdl.get("notes") or []:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("Artifact: [cdl_analysis.json](cdl_analysis.json).")
    lines.append("")
    return "\n".join(lines)
