from __future__ import annotations

from pathlib import Path

from rom_inspector import emulator_analyzer
from rom_inspector.emulator_analyzer import (
    DEFAULT_TIMELINE,
    _parse_runtime_state,
    detect_emulator,
    render_fceux_lua,
    run_emulator_analysis,
)


def test_detect_emulator_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(emulator_analyzer, "_FCEUX_CANDIDATE_DIRS", [])
    monkeypatch.setattr(emulator_analyzer, "_MESEN_CANDIDATE_PATHS", [])
    monkeypatch.setattr(emulator_analyzer.shutil, "which", lambda name: None)
    monkeypatch.delenv("ROM_INSPECTOR_EMULATOR", raising=False)
    result = detect_emulator(project_root=tmp_path)
    assert result["available"] is False
    assert "No supported NES emulator" in result["reason"]


def test_detect_emulator_project_local(monkeypatch, tmp_path):
    monkeypatch.delenv("ROM_INSPECTOR_EMULATOR", raising=False)
    exe = tmp_path / "tools" / "fceux" / "fceux64.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    (exe.parent / ".source.json").write_text('{"version": "2.8.1", "archive_sha256": "abc"}', encoding="utf-8")
    result = detect_emulator(project_root=tmp_path)
    assert result["available"] is True
    assert result["kind"] == "fceux"
    assert result["version"] == "2.8.1"
    assert result["executable"] == str(exe)


def test_detect_emulator_explicit_missing(tmp_path):
    result = detect_emulator(emulator_path=tmp_path / "nope.exe")
    assert result["available"] is False
    assert "does not exist" in result["reason"]


def test_render_lua_contains_capture_logic(tmp_path):
    lua = render_fceux_lua(tmp_path, DEFAULT_TIMELINE)
    assert "emu.speedmode(\"maximum\")" in lua
    assert "gui.savescreenshotas" in lua
    assert "ppu.readbyterange(0x0000, 0x2000)" in lua
    assert "memory.registerwrite(0xC000, 0x4000" in lua
    assert "memory.registerexec(0x8000, 0x4000" in lua
    assert "joypad.set" in lua
    assert "emu.exit()" in lua
    assert "MAX_FRAMES = 1200" in lua
    # Input windows carry button-name arrays so Lua's # and ipairs work.
    assert 'buttons = { "start" }' in lua
    # No Python format braces or Python helper names leaked into Lua
    assert "{{" not in lua and "}}" not in lua
    assert "_lua_bool" not in lua
    assert "bool_str(" in lua


def test_parse_runtime_state_sample(tmp_path):
    # Exercise the Lua-Runtime-state parser with a representative state file.
    lua = render_fceux_lua(tmp_path, DEFAULT_TIMELINE)
    assert "local state_lines = {}" in lua

    state_file = tmp_path / "runtime_state.txt"
    state_file.write_text(
        "\n".join(
            [
                "REGS frame=1 pc=EE39 a=04 x=00 y=00 s=FD p=24 cycles=100",
                "SCREENSHOT frame=30 file=screenshots/fceux_frame_0030.png",
                "INPUT frame=241 buttons=start",
                "STATE frame=240 regs=frame=240 pc=EE39 a=04 x=00 y=00 s=FD p=24 cycles=1000 ram=traces/ram_frame_0240.bin chr=traces/chr_pattern_frame_0240.bin nt=traces/nametable_frame_0240.bin pal=traces/palette_frame_0240.bin ppuctrl=90",
                "MAPPER_WRITE frame=3 addr=FFF0 value=04 pc=EE39",
                "PPU_WRITES reg=0 count=5",
                "TRACE file=traces/cpu_trace_startup.txt entries=2500 limit=2500",
                "ERROR msg=example problem",
                "KEY frames_run=600",
                "KEY oam_dma_writes=17",
                "KEY joy1_reads=42",
            ]
        ),
        encoding="utf-8",
    )
    parsed = _parse_runtime_state(state_file)
    assert parsed["keys"]["frames_run"] == "600"
    assert parsed["registers"][0]["pc"] == "EE39"
    assert parsed["registers"][0]["cycles"] == 100
    assert parsed["screenshots"][0]["frame"] == 30
    assert parsed["inputs"][0]["buttons"] == "start"
    capture = parsed["state_captures"][0]
    assert capture["frame"] == 240
    assert capture["registers"]["pc"] == "EE39"
    assert capture["chr_ram_file"] == "traces/chr_pattern_frame_0240.bin"
    assert capture["ppuctrl"] == "90"
    assert parsed["mapper_writes"][0]["addr"] == "FFF0"
    assert parsed["ppu_write_counts"]["0"] == 5
    assert parsed["traces"][0]["entries"] == 2500
    assert parsed["errors"] == ["example problem"]


def test_run_emulator_analysis_skips_when_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(emulator_analyzer, "_FCEUX_CANDIDATE_DIRS", [])
    monkeypatch.setattr(emulator_analyzer, "_MESEN_CANDIDATE_PATHS", [])
    monkeypatch.setattr(emulator_analyzer.shutil, "which", lambda name: None)
    monkeypatch.delenv("ROM_INSPECTOR_EMULATOR", raising=False)
    rom = tmp_path / "dummy.nes"
    rom.write_bytes(b"NES\x1a" + bytes(12))
    run = tmp_path / "run"
    result = run_emulator_analysis(rom, run, project_root=tmp_path / "no_tools")
    assert result["status"] == "skipped"
    assert result["available"] is False
    assert result["errors"]


def test_run_emulator_analysis_reports_failed_launch(tmp_path):
    exe = tmp_path / "fake_fceux.exe"
    exe.write_bytes(b"not a real executable")
    rom = tmp_path / "dummy.nes"
    rom.write_bytes(b"NES\x1a" + bytes(12))
    run = tmp_path / "run"
    result = run_emulator_analysis(rom, run, emulator_path=exe, timeout_seconds=5)
    assert result["status"] == "failed"
    assert result["errors"]
    # Lua capture script was still generated as an artifact/diagnostic
    assert (run / "traces" / "fceux_capture.lua").is_file()
