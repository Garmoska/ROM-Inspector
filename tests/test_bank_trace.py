from __future__ import annotations

import json

from rom_inspector.address_model import AddressTranslator
from rom_inspector.bank_trace import build_bank_aware_timeline, process_bank_trace
from rom_inspector.emulator_analyzer import DEFAULT_TIMELINE, render_fceux_lua
from rom_inspector.mapper_profile import build_mapper_profile
from rom_inspector.rom_parser import parse_header

from conftest import make_nes2_header


def _profile_translator_prg():
    header = parse_header(make_nes2_header(16, 0, mapper=71, submapper=0, vertical_mirroring=True, timing=2, chr_ram_shift=7))
    profile = build_mapper_profile(header, prg_size=16 * 16384, prg_file_offset=0x10)
    tr = AddressTranslator(profile)
    prg = bytearray(16 * 16384)
    # fixed bank code bytes
    base = 15 * 16384
    prg[base + 0x2E73 : base + 0x2E76] = bytes([0x20, 0xB6, 0xBB])  # EE73 JSR $BBB6
    prg[base + 0x2E7B : base + 0x2E7E] = bytes([0x20, 0x00, 0xB5])  # EE7B JSR $B500
    # bank 11 at $BBB6 (offset 0x3BB6)
    prg[11 * 16384 + 0x3BB6 : 11 * 16384 + 0x3BBB] = bytes([0xA2, 0x20, 0xBD, 0x98, 0xBC])
    # bank 12 at $B500 (offset 0x3500)
    prg[12 * 16384 + 0x3500 : 12 * 16384 + 0x3503] = bytes([0xA9, 0x00, 0x60])
    # bank 8 at $92B2 (offset 0x12B2)
    prg[8 * 16384 + 0x12B2 : 8 * 16384 + 0x12B7] = bytes([0xAE, 0x02, 0x20, 0x10, 0xFB])
    return profile, tr, bytes(prg)


def _raw(profile, tr, prg_hex=True):
    return "\n".join(
        [
            "BMAP frame=20 cycle=580121 pcs=EE73 addr=C015 raw=0B eff=0B before=0 after=11 region=C000-DFFF flags=none",
            "BEXEC frame=20 cycle=580122 pc=EE73 bank=15 win=fixed boff=2E73 prg=3EE73 foff=3EE83 a=0B x=00 y=00 p=24 s=FD trace_id=4",
            "BEXEC frame=20 cycle=580129 pc=BBB6 bank=11 win=switchable boff=3BB6 prg=2FBB6 foff=2FBC6 a=0B x=00 y=00 p=44 s=FD trace_id=4",
            "BWATCH name=bank11_bbb6 frame=20 cycle=580129 pc=BBB6 bank=11 a=0B x=00 y=00 p=44 s=FD",
            "BMAP frame=20 cycle=583394 pcs=EE7B addr=C016 raw=0C eff=0C before=11 after=12 region=C000-DFFF flags=none",
            "BEXEC frame=20 cycle=583395 pc=EE7B bank=15 win=fixed boff=2E7B prg=3EE7B foff=3EE8B a=0C x=00 y=00 p=24 s=FD trace_id=4",
            "BEXEC frame=20 cycle=583402 pc=B500 bank=12 win=switchable boff=3500 prg=33500 foff=33510 a=0C x=00 y=00 p=44 s=FD trace_id=4",
            "BMAP frame=620 cycle=18434100 pcs=D51D addr=C012 raw=08 eff=08 before=12 after=8 region=C000-DFFF flags=none",
            "BEXEC frame=620 cycle=18434134 pc=92B2 bank=8 win=switchable boff=12B2 prg=212B2 foff=212C2 a=0D x=5F y=FF p=34 s=FD trace_id=1",
            "BEXEC frame=620 cycle=18434139 pc=92B5 bank=8 win=switchable boff=12B5 prg=212B5 foff=212C5 a=0D x=5F y=FF p=34 s=FD trace_id=1",
            "BMAP frame=620 cycle=18435000 pcs=EE39 addr=FFF0 raw=04 eff=04 before=8 after=8 region=E000-FFFF flags=cic_region",
        ]
    ) + "\n"


def _write_state(run_dir):
    (run_dir / "traces" / "runtime_state.txt").write_text(
        "\n".join(
            [
                "BKEY active_bank_final=8",
                "BKEY initial_bank=0",
                "BKEY initial_bank_source=reset_assumption(bank0; MAME reset convention, hardware power-on not specified by NESdev)",
                "BKEY bank_event_count=4",
                "BKEY bank_event_truncated=false",
                "BKEY bank_mapper_write_count=4",
                "BKEY bank_other_write_count=0",
                "BKEY bank_transition_count=3",
                "BKEY watch_hits=1",
                "BREGION name=C000-DFFF count=3",
                "BREGION name=E000-FFFF count=1",
                "BVALUE value=0B count=1",
                "BVALUE value=0C count=1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def test_process_bank_trace_cases_and_opcodes(tmp_path):
    profile, tr, prg = _profile_translator_prg()
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    (run_dir / "traces" / "bank_trace_raw.txt").write_text(_raw(profile, tr), encoding="utf-8")
    _write_state(run_dir)
    result = process_bank_trace(run_dir, prg, tr, profile, resolution=None, rom_meta={"file_name": "x.nes"})
    assert result["status"] == "ok"
    assert result["errors"] == []
    summary = result["summary"]
    assert summary["exec_events"] == 6
    assert summary["mapper_write_events"] == 4
    assert summary["watchpoint_events"] == 1
    assert summary["address_consistency_mismatches"] == 0
    assert summary["illegal_opcode_events"] == 0
    assert summary["banks_observed_in_exec"] == {"8": 2, "11": 1, "12": 1, "15": 2}
    assert result["verification"] == {
        "bank11_ee73_bbb6": "runtime_verified",
        "bank12_ee7b_b500": "runtime_verified",
        "bank8_92b2": "runtime_verified",
    }
    events = [json.loads(line) for line in (run_dir / "traces" / "bank_trace_events.ndjson").read_text(encoding="utf-8").splitlines()]
    execs = [e for e in events if e["event"] == "exec"]
    b11 = next(e for e in execs if e["active_bank"] == 11)
    assert b11["opcode_bytes"] == "A220"
    assert b11["opcode_mnemonic"] == "LDX"
    assert b11["address"] == {
        "physical_bank": 11, "cpu_address": "0xBBB6", "bank_offset": "0x3BB6",
        "prg_offset": "0x2FBB6", "file_offset": "0x02FBC6", "window": "switchable",
    }
    assert b11["ghidra_address"] == "bank11:bbb6"
    b8 = next(e for e in execs if e["pc"] == "0x92B2")
    assert b8["opcode_bytes"] == "AE0220" and b8["opcode_mnemonic"] == "LDX"
    b8_branch = next(e for e in execs if e["pc"] == "0x92B5")
    assert b8_branch["opcode_bytes"] == "10FB" and b8_branch["opcode_mnemonic"] == "BPL"
    b12 = next(e for e in execs if e["active_bank"] == 12)
    assert b12["opcode_bytes"] == "A900"
    mw = next(e for e in events if e["event"] == "mapper_write" and e["address"] == "0xC015")
    assert mw["active_bank_before"] == 0 and mw["active_bank_after"] == 11
    assert mw["raw_value"] == "0x0B" and mw["region"] == "C000-DFFF"
    cic = next(e for e in events if e["event"] == "mapper_write" and e["region"] == "E000-FFFF")
    assert "cic_region" in cic["flags"]
    header = json.loads((run_dir / "traces" / "bank_trace_header.json").read_text(encoding="utf-8"))
    assert header["initial_state"]["active_bank"] == 0
    assert "assumption" in header["initial_state"]["initial_bank_source"]
    assert header["initial_state"]["initial_bank_source"] == profile.initial_bank_source
    assert summary["initial_bank_source"] == profile.initial_bank_source


def test_static_dynamic_join_and_mismatch(tmp_path):
    profile, tr, prg = _profile_translator_prg()
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    # Modified: BBB6 executes under bank 0 (mismatch)
    raw = _raw(profile, tr).replace("pc=BBB6 bank=11", "pc=BBB6 bank=0")
    (run_dir / "traces" / "bank_trace_raw.txt").write_text(raw, encoding="utf-8")
    _write_state(run_dir)
    caller = tr.cpu_to_record(15, 0xEE73).to_dict()
    target = tr.cpu_to_record(11, 0xBBB6).to_dict()
    resolution = {
        "sites": [
            {
                "site_id": "S001_EE73",
                "caller": caller,
                "target_cpu_address": "0xBBB6",
                "selected_bank": 11,
                "target": target,
                "status": "CONFIRMED",
            }
        ]
    }
    result = process_bank_trace(run_dir, prg, tr, profile, resolution=resolution)
    site = result["runtime_evidence"]["sites"][0]
    assert site["runtime_status"] == "mismatch_static_target"
    assert site["observed_banks_at_target_pc"] == [0]
    assert site["target_exec_observed_with_selected_bank"] == 0
    assert result["verification"]["bank11_ee73_bbb6"] == "partial"


def test_malformed_trace_line_is_reported(tmp_path):
    profile, tr, prg = _profile_translator_prg()
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    (run_dir / "traces" / "bank_trace_raw.txt").write_text("BEXEC frame=bad pc=ZZZZ\n", encoding="utf-8")
    result = process_bank_trace(run_dir, prg, tr, profile)
    assert result["status"] == "partial"
    assert result["errors"]


def test_timeline_and_bank_aware_lua_rendering(tmp_path):
    profile, _tr, _prg = _profile_translator_prg()
    tl = build_bank_aware_timeline(DEFAULT_TIMELINE, None)
    starts = {t["start_frame"]: t for t in tl["traces"]}
    assert starts[20]["limit"] == 15000 and starts[21]["limit"] == 15000
    assert [w["name"] for w in tl["watchpoints"]] == ["bank11_bbb6", "bank12_b500", "bank8_92b2"]
    lua = render_fceux_lua(tmp_path, tl, bank_aware=True, profile=profile, watchpoints=tl["watchpoints"])
    for token in ["local BANK_AWARE = true", "BMAP frame=", "BEXEC frame=", "BWATCH name=", "bank_trace_raw.txt",
                  "initial_bank_source", "registerwrite(0x8000, 0x4000", "memory.registerexec(wp.cpu, 1"]:
        assert token in lua
    assert "{{" not in lua and "}}" not in lua
    legacy = render_fceux_lua(tmp_path, tl)
    assert "local BANK_AWARE = false" in legacy
    assert "BWATCH name=" not in legacy
