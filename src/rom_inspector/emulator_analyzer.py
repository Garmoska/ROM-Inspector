"""Stage E - dynamic analysis through an external NES emulator.

FCEUX (portable, Lite/win64 build) is supported through its Lua scripting API.
The module detects an installed emulator, generates a Lua capture script,
launches the emulator, and parses the captured runtime evidence:

* screenshots at selected frames (``gui.savescreenshotas``)
* CPU register snapshots (``memory.getregister``)
* CPU RAM, CHR/PPU pattern memory, nametables and palette RAM dumps
* mapper register writes ($C000-$FFFF) and PPU/IO access counters
* short CPU execution traces via ``memory.registerexec`` (when supported)

If no emulator is available the stage is skipped with an explicit reason.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .logging_config import get_logger

logger = get_logger("emulator")

DEFAULT_TIMELINE: dict[str, Any] = {
    "frames": 1200,
    "screenshots": [30] + list(range(60, 1201, 60)),
    "state_frames": [240, 600, 960, 1200],
    "traces": [
        {"start_frame": 1, "limit": 2000, "file": "traces/cpu_trace_startup.txt"},
        {"start_frame": 621, "limit": 2000, "file": "traces/cpu_trace_frame_0621.txt"},
        {"start_frame": 901, "limit": 2000, "file": "traces/cpu_trace_frame_0901.txt"},
        {"start_frame": 1061, "limit": 2000, "file": "traces/cpu_trace_frame_1061.txt"},
    ],
    "inputs": [
        {"start": 620, "end": 623, "buttons": ["start"]},
        {"start": 820, "end": 823, "buttons": ["start"]},
        {"start": 920, "end": 923, "buttons": ["start"]},
        {"start": 1000, "end": 1003, "buttons": ["start"]},
        {"start": 1060, "end": 1140, "buttons": ["right"]},
    ],
}

_FCEUX_CANDIDATE_DIRS = [
    r"C:\Program Files\FCEUX",
    r"C:\Program Files (x86)\FCEUX",
    r"C:\Tools\FCEUX",
]
_MESEN_CANDIDATE_PATHS = [
    r"C:\Program Files\Mesen2\Mesen.exe",
    r"C:\Program Files\Mesen\Mesen.exe",
    r"C:\Tools\Mesen2\Mesen.exe",
]


def _read_fceux_manifest(fceux_dir: Path) -> dict[str, Any]:
    manifest = fceux_dir / ".source.json"
    if manifest.is_file():
        try:
            return json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def detect_emulator(
    emulator_path: str | Path | None = None,
    project_root: str | Path | None = None,
) -> dict[str, Any]:
    """Locate a supported NES emulator. Returns a dict with ``available`` flag."""

    candidates: list[dict[str, Any]] = []
    explicit = emulator_path or os.environ.get("ROM_INSPECTOR_EMULATOR")

    def _describe_fceux(exe: Path, source: str) -> dict[str, Any]:
        manifest = _read_fceux_manifest(exe.parent)
        return {
            "name": "FCEUX",
            "kind": "fceux",
            "executable": str(exe),
            "source": source,
            "version": manifest.get("version"),
            "version_basis": "tools/fceux/.source.json release manifest" if manifest else "unknown",
            "release_archive": manifest.get("archive"),
            "release_archive_sha256": manifest.get("archive_sha256"),
            "download_url": manifest.get("download_url"),
            "install_scope": manifest.get("install_scope", "pre-existing installation"),
            "lua_support": True,
        }

    def _describe_mesen(exe: Path, source: str) -> dict[str, Any]:
        return {
            "name": "Mesen 2",
            "kind": "mesen",
            "executable": str(exe),
            "source": source,
            "version": None,
            "version_basis": "unknown",
            "lua_support": True,
            "note": "Mesen 2 scripting is not automated by this PoC; only FCEUX is driven by the capture module.",
        }

    if explicit:
        exe = Path(explicit)
        if exe.is_file():
            if "mesen" in exe.name.lower():
                candidates.append(_describe_mesen(exe, "explicit --emulator-path / ROM_INSPECTOR_EMULATOR"))
            else:
                candidates.append(_describe_fceux(exe, "explicit --emulator-path / ROM_INSPECTOR_EMULATOR"))
        else:
            return {"available": False, "reason": f"Configured emulator path does not exist: {exe}", "checked": []}

    if not candidates and project_root is not None:
        root = Path(project_root)
        for rel in ("tools/fceux/fceux64.exe", "tools/fceux/fceux.exe", "tools/fceux/FCEUX.exe"):
            exe = root / rel
            if exe.is_file():
                candidates.append(_describe_fceux(exe, f"project-local portable install ({rel})"))
                break
        for rel in ("tools/mesen2/Mesen.exe", "tools/mesen/Mesen.exe"):
            exe = root / rel
            if exe.is_file() and not candidates:
                candidates.append(_describe_mesen(exe, f"project-local portable install ({rel})"))
                break

    if not candidates:
        for directory in _FCEUX_CANDIDATE_DIRS:
            d = Path(directory)
            for name in ("fceux64.exe", "fceux.exe", "FCEUX.exe"):
                exe = d / name
                if exe.is_file():
                    candidates.append(_describe_fceux(exe, f"common install location ({directory})"))
                    break
            if candidates:
                break

    if not candidates:
        for candidate in _MESEN_CANDIDATE_PATHS:
            exe = Path(candidate)
            if exe.is_file():
                candidates.append(_describe_mesen(exe, "common install location"))
                break

    if not candidates:
        for name in ("fceux", "fceux64", "mesen", "Mesen"):
            found = shutil.which(name)
            if found:
                exe = Path(found)
                if "mesen" in name.lower():
                    candidates.append(_describe_mesen(exe, "PATH"))
                else:
                    candidates.append(_describe_fceux(exe, "PATH"))
                break

    if not candidates:
        return {
            "available": False,
            "reason": (
                "No supported NES emulator (FCEUX or Mesen 2) was found in the project tools folder, "
                "common install locations or PATH."
            ),
            "checked": {
                "project_local": ["tools/fceux/fceux64.exe", "tools/mesen2/Mesen.exe"],
                "common_locations": _FCEUX_CANDIDATE_DIRS + _MESEN_CANDIDATE_PATHS,
            },
        }

    chosen = candidates[0]
    chosen["available"] = True
    return chosen


def _lua_bool(value: bool) -> str:
    return "true" if value else "false"


def render_fceux_lua(
    run_dir: Path,
    timeline: dict[str, Any],
    bank_aware: bool = False,
    profile: Any | None = None,
    watchpoints: list[dict[str, Any]] | None = None,
) -> str:
    """Generate the FCEUX Lua capture script for *timeline*.

    ``bank_aware=True`` (requires a mapper profile) adds active-bank tracking,
    mapper-write region/transition events, bank-qualified EXEC trace records
    and watchpoints while keeping the legacy screenshot/state capture intact.
    """

    base = run_dir.resolve().as_posix()
    if not base.endswith("/"):
        base += "/"
    screenshots = sorted(set(int(f) for f in timeline["screenshots"]))
    state_frames = sorted(set(int(f) for f in timeline["state_frames"]))
    traces = timeline.get("traces", [])
    inputs = timeline.get("inputs", [])
    frames = int(timeline["frames"])

    def lua_number_list(values: list[int]) -> str:
        return "{" + ", ".join(str(v) for v in values) + "}"

    input_lines = []
    for window in inputs:
        buttons = ", ".join(json.dumps(b) for b in window["buttons"])
        input_lines.append(
            f"  {{ start_frame = {int(window['start'])}, end_frame = {int(window['end'])}, buttons = {{ {buttons} }} }},"
        )
    trace_lines = []
    for index, trace in enumerate(traces):
        trace_lines.append(
            "  { start_frame = %d, limit = %d, file = %s, id = %d },"
            % (int(trace["start_frame"]), int(trace["limit"]), json.dumps(trace["file"]), index)
        )

    bank_enabled = bool(bank_aware and profile is not None)
    bank_flag = "true" if bank_enabled else "false"
    bank_mask = int(getattr(profile, "bank_value_mask", 0x0F)) if profile is not None else 0x0F
    bank_count = int(getattr(profile, "prg_bank_count", 16)) if profile is not None else 16
    fixed_bank = int(getattr(profile, "fixed_bank", 15)) if profile is not None else 15
    initial_bank = int(getattr(profile, "initial_bank", 0)) if profile is not None else 0
    initial_source = str(
        getattr(profile, "initial_bank_source", "reset_assumption(bank0)") if profile is not None else "reset_assumption(bank0)"
    )
    prg_file_base = int(getattr(profile, "prg_file_offset", 0x10)) if profile is not None else 0x10

    bank_locals = (
        """
local BANK_AWARE = __BANK_AWARE__
local BANK_MASK = __BANK_MASK__
local BANK_COUNT = __BANK_COUNT__
local FIXED_BANK = __FIXED_BANK__
local BANK_INITIAL = __BANK_INITIAL__
local BANK_INITIAL_SOURCE = __BANK_INITIAL_SOURCE__
local PRG_FILE_BASE = __PRG_FILE_BASE__
local active_bank = BANK_INITIAL
local bank_events = {}
local MAX_BANK_EVENTS = 200000
local bank_mapper_write_count = 0
local bank_other_write_count = 0
local bank_transition_count = 0
local watch_hit_count = 0
local bank_region_counts = {}
local bank_value_counts = {}
local function bank_emit(line)
  if #bank_events < MAX_BANK_EVENTS then bank_events[#bank_events + 1] = line end
end
local function bank_sorted_keys(t)
  local ks = {}
  for k in pairs(t) do ks[#ks + 1] = k end
  table.sort(ks)
  return ks
end
"""
        .replace("__BANK_AWARE__", bank_flag)
        .replace("__BANK_MASK__", str(bank_mask))
        .replace("__BANK_COUNT__", str(bank_count))
        .replace("__FIXED_BANK__", str(fixed_bank))
        .replace("__BANK_INITIAL__", str(initial_bank))
        .replace("__BANK_INITIAL_SOURCE__", json.dumps(initial_source))
        .replace("__PRG_FILE_BASE__", str(prg_file_base))
    )

    bank_c000_hook = ""
    bank_other_hook = ""
    bank_trace_cb = ""
    bank_watch_setup = ""
    bank_loop_snapshot = ""
    bank_end_block = ""
    if bank_enabled:
        bank_c000_hook = """
    if BANK_AWARE then
      local raw = AND(value, 0xFF)
      local eff = raw
      local new_bank = AND(eff, BANK_MASK) % BANK_COUNT
      local before = active_bank
      local region = (addr < 0xE000) and "C000-DFFF" or "E000-FFFF"
      local flags = (addr >= 0xE000) and "cic_region" or "none"
      active_bank = new_bank
      bank_mapper_write_count = bank_mapper_write_count + 1
      local vkey = string.format("%02X", raw)
      bank_value_counts[vkey] = (bank_value_counts[vkey] or 0) + 1
      bank_region_counts[region] = (bank_region_counts[region] or 0) + 1
      if new_bank ~= before then bank_transition_count = bank_transition_count + 1 end
      bank_emit(string.format("BMAP frame=%d cycle=%d pcs=%04X addr=%04X raw=%02X eff=%02X before=%d after=%d region=%s flags=%s",
        emu.framecount(), have_debugger and debugger.getcyclescount() or 0, memory.getregister("pc"), addr, raw, eff, before, active_bank, region, flags))
    end"""
        bank_other_hook = """  memory.registerwrite(0x8000, 0x4000, function(addr, size, value)
    if BANK_AWARE then
      local raw = AND(value, 0xFF)
      local region = (addr >= 0x9000) and "9000-9FFF" or "8000-BFFF"
      local flags = (addr >= 0x9000) and "mirror_window" or "outer_window"
      bank_other_write_count = bank_other_write_count + 1
      bank_emit(string.format("BOTHER frame=%d cycle=%d pcs=%04X addr=%04X raw=%02X region=%s flags=%s active_bank=%d",
        emu.framecount(), have_debugger and debugger.getcyclescount() or 0, memory.getregister("pc"), addr, raw, region, flags, active_bank))
    end
  end)"""
        bank_trace_cb = """
  if BANK_AWARE then
    local bank_for_pc = (pc >= 0xC000) and FIXED_BANK or active_bank
    local win = (pc >= 0xC000) and "fixed" or "switchable"
    local base = (pc >= 0xC000) and 0xC000 or 0x8000
    local boff = pc - base
    local prg = bank_for_pc * 0x4000 + boff
    local foff = PRG_FILE_BASE + prg
    bank_emit(string.format("BEXEC frame=%d cycle=%d pc=%04X bank=%d win=%s boff=%04X prg=%05X foff=%06X a=%02X x=%02X y=%02X p=%02X s=%02X trace_id=%d",
      emu.framecount(), cycles, pc, bank_for_pc, win, boff, prg, foff,
      memory.getregister("a"), memory.getregister("x"), memory.getregister("y"), memory.getregister("p"), memory.getregister("s"),
      trace_current and trace_current.id or -1))
  end"""
        watch_entries = []
        for wp in (watchpoints or []):
            watch_entries.append(
                "  { name = %s, cpu = 0x%04X }" % (json.dumps(str(wp.get("name", "watch"))), int(wp.get("cpu", 0)))
            )
        bank_watch_setup = (
            """
local BANK_WATCHPOINTS = {
__WATCH_ENTRIES__
}
local bank_watch_logged = {}
local BANK_WATCH_LOG_CAP = 50
local ok_bw, bw_err = pcall(function()
  for _, wp in ipairs(BANK_WATCHPOINTS) do
    memory.registerexec(wp.cpu, 1, function(addr, size, value)
      -- FCEUX keeps one exec callback per address; forward to the dense
      -- trace callback so registering a watchpoint does not suppress BEXEC.
      if trace_active then trace_callback(addr, size, value) end
      if not BANK_AWARE then return end
      local pc = memory.getregister("pc")
      watch_hit_count = watch_hit_count + 1
      local logged = bank_watch_logged[wp.name] or 0
      if logged < BANK_WATCH_LOG_CAP then
        bank_watch_logged[wp.name] = logged + 1
        bank_emit(string.format("BWATCH name=%s frame=%d cycle=%d pc=%04X bank=%d a=%02X x=%02X y=%02X p=%02X s=%02X",
          wp.name, emu.framecount(), have_debugger and debugger.getcyclescount() or 0, pc, active_bank,
          memory.getregister("a"), memory.getregister("x"), memory.getregister("y"), memory.getregister("p"), memory.getregister("s")))
      end
    end)
  end
end)
if not ok_bw then emit_error("bank watchpoint registration failed: " .. tostring(bw_err)) end
"""
            .replace("__WATCH_ENTRIES__", ",\n".join(watch_entries))
        )
        bank_loop_snapshot = """
  if BANK_AWARE then emit(string.format("BKSTATE frame=%d active_bank=%d", frame, active_bank)) end"""
        bank_end_block = """
if BANK_AWARE then
  write_binary("traces/bank_trace_raw.txt", table.concat(bank_events, "\\n") .. "\\n")
  emit("BKEY active_bank_final=" .. active_bank)
  emit("BKEY initial_bank=" .. BANK_INITIAL)
  emit("BKEY initial_bank_source=" .. BANK_INITIAL_SOURCE)
  emit("BKEY bank_event_count=" .. #bank_events)
  emit("BKEY bank_event_truncated=" .. bool_str(#bank_events >= MAX_BANK_EVENTS))
  emit("BKEY bank_mapper_write_count=" .. bank_mapper_write_count)
  emit("BKEY bank_other_write_count=" .. bank_other_write_count)
  emit("BKEY bank_transition_count=" .. bank_transition_count)
  emit("BKEY watch_hits=" .. watch_hit_count)
  for _, region in ipairs(bank_sorted_keys(bank_region_counts)) do
    emit("BREGION name=" .. region .. " count=" .. bank_region_counts[region])
  end
  for _, val in ipairs(bank_sorted_keys(bank_value_counts)) do
    emit("BVALUE value=" .. val .. " count=" .. bank_value_counts[val])
  end
end"""

    return f"""-- ROM Inspector automated runtime capture for FCEUX Lua (Lua 5.1)
-- Generated file; paths are absolute for this analysis run.
local BASE = {json.dumps(base)}
local MAX_FRAMES = {frames}
local SCREENSHOT_FRAMES = {lua_number_list(screenshots)}
local STATE_FRAMES = {lua_number_list(state_frames)}
local TRACE_PLANS = {{
{chr(10).join(trace_lines)}
}}
local INPUT_WINDOWS = {{
{chr(10).join(input_lines)}
}}

local state_lines = {{}}
local errors = {{}}
local function emit(line) state_lines[#state_lines + 1] = line end
local function emit_error(msg)
  errors[#errors + 1] = tostring(msg)
  emit("ERROR msg=" .. tostring(msg):gsub("[\\r\\n]+", " "))
end
local function hex(v, digits) return string.format("%0" .. digits .. "X", AND(v, 0xFFFF)) end
local function bool_str(v) if v then return "true" else return "false" end end

local function write_binary(rel_path, data)
  local fh, err = io.open(BASE .. rel_path, "wb")
  if not fh then emit_error("cannot write " .. rel_path .. ": " .. tostring(err)); return false end
  fh:write(data); fh:close(); return true
end

local function set_button_set(names)
  local t = {{ start = false, select = false, up = false, down = false, left = false, right = false, a = false, b = false }}
  for _, n in ipairs(names) do t[n] = true end
  return t
end

local function buttons_for_frame(frame)
  for _, w in ipairs(INPUT_WINDOWS) do
    if frame >= w.start_frame and frame <= w.end_frame then return w.buttons end
  end
  return {{}}
end

-- Optional capabilities are probed through pcall so a missing function never kills the script.
local have_debugger = pcall(function() return debugger.getcyclescount() end)
local have_ppu_read = pcall(function() return ppu.readbyterange(0, 1) end)

-- Runtime access counters and the last PPUCTRL value.
local ppu_write_counts = {{ [0] = 0, [1] = 0, [2] = 0, [3] = 0, [4] = 0, [5] = 0, [6] = 0, [7] = 0 }}
local oam_dma_count = 0
local joy1_read_count = 0
local last_ppuctrl = nil
local mapper_write_count = 0
local mapper_write_lines = {{}}
local MAX_MAPPER_LOGS = 3000
{bank_locals}

local ok_hooks, hook_err = pcall(function()
  memory.registerwrite(0x2000, 8, function(addr, size, value)
    local reg = addr - 0x2000
    ppu_write_counts[reg] = (ppu_write_counts[reg] or 0) + 1
    if reg == 0 then last_ppuctrl = AND(value, 0xFF) end
  end)
  memory.registerwrite(0x4014, 1, function(addr, size, value)
    oam_dma_count = oam_dma_count + 1
  end)
  memory.registerread(0x4016, 1, function(addr, size, value)
    joy1_read_count = joy1_read_count + 1
  end)
  memory.registerwrite(0xC000, 0x4000, function(addr, size, value)
    mapper_write_count = mapper_write_count + 1
    if #mapper_write_lines < MAX_MAPPER_LOGS then
      mapper_write_lines[#mapper_write_lines + 1] = string.format(
        "MAPPER_WRITE frame=%d addr=%04X value=%02X pc=%04X",
        emu.framecount(), addr, AND(value, 0xFF), memory.getregister("pc"))
    end{bank_c000_hook}
  end)
{bank_other_hook}
end)
if not ok_hooks then emit_error("register hook setup failed: " .. tostring(hook_err)) end

-- CPU execution trace support.
local trace_buf = {{}}
local trace_active = false
local trace_limit = 0
local trace_entries = 0
local trace_current = nil
local trace_overflow = false
local trace_results = {{}}

local function trace_callback(addr, size, value)
  if not trace_active then return end
  if trace_entries >= trace_limit then trace_active = false; return end
  local pc = memory.getregister("pc")
  local cycles = have_debugger and debugger.getcyclescount() or 0
  trace_entries = trace_entries + 1
  trace_buf[trace_entries] = string.format("%d %04X %04X %02X %02X %02X %02X %02X %d",
    emu.framecount(), addr, pc, memory.getregister("a"), memory.getregister("x"),
    memory.getregister("y"), memory.getregister("p"), memory.getregister("s"), cycles){bank_trace_cb}
  if trace_entries >= trace_limit then trace_active = false end
end

local trace_registered = true
local ok_trace, trace_err = pcall(function()
  memory.registerexec(0x8000, 0x4000, trace_callback)
  memory.registerexec(0xC000, 0x4000, trace_callback)
end)
if not ok_trace then
  trace_registered = false
  emit_error("CPU trace registration unavailable: " .. tostring(trace_err))
end
{bank_watch_setup}

local function start_trace_for_frame(frame)
  for _, plan in ipairs(TRACE_PLANS) do
    if plan.start_frame == frame and trace_registered then
      trace_current = plan
      trace_entries = 0
      trace_buf = {{}}
      trace_limit = plan.limit
      trace_active = true
    end
  end
end

local function finish_trace(plan, entries_recorded)
  if not plan then return end
  local lines = {{}}
  lines[#lines + 1] = "# frame exec_addr pc a x y p s cycles"
  for i = 1, entries_recorded do lines[#lines + 1] = trace_buf[i] end
  write_binary(plan.file, table.concat(lines, "\\n") .. "\\n")
  trace_results[#trace_results + 1] = string.format("TRACE file=%s entries=%d limit=%d", plan.file, entries_recorded, plan.limit)
end

local function snapshot_state(frame)
  local prefix = string.format("%04d", frame)
  local regs = string.format("frame=%d pc=%04X a=%02X x=%02X y=%02X s=%02X p=%02X cycles=%s",
    frame, memory.getregister("pc"), memory.getregister("a"), memory.getregister("x"),
    memory.getregister("y"), memory.getregister("s"), memory.getregister("p"),
    have_debugger and tostring(debugger.getcyclescount()) or "0")
  local ram_path = "traces/ram_frame_" .. prefix .. ".bin"
  local chr_path = "traces/chr_pattern_frame_" .. prefix .. ".bin"
  local nt_path = "traces/nametable_frame_" .. prefix .. ".bin"
  local pal_path = "traces/palette_frame_" .. prefix .. ".bin"
  write_binary(ram_path, memory.readbyterange(0, 2048))
  if have_ppu_read then
    write_binary(chr_path, ppu.readbyterange(0x0000, 0x2000))
    write_binary(nt_path, ppu.readbyterange(0x2000, 0x1000))
    write_binary(pal_path, ppu.readbyterange(0x3F00, 0x20))
  else
    emit_error("ppu.readbyterange is unavailable; CHR/nametable/palette capture skipped")
  end
  emit(string.format("STATE frame=%d regs=%s ram=%s chr=%s nt=%s pal=%s ppuctrl=%s",
    frame, regs, ram_path, chr_path, nt_path, pal_path,
    last_ppuctrl and hex(last_ppuctrl, 2) or "none"))
end

local ok_speed, speed_err = pcall(function() emu.speedmode("maximum") end)
if not ok_speed then emit_error("speedmode failed: " .. tostring(speed_err)) end

local function is_in(list, value)
  for _, v in ipairs(list) do if v == value then return true end end
  return false
end

local completed_frames = 0
for frame = 1, MAX_FRAMES do
  local pressed = buttons_for_frame(frame)
  joypad.set(1, set_button_set(pressed))
  if #pressed > 0 then
    emit(string.format("INPUT frame=%d buttons=%s", frame, table.concat(pressed, ",")))
  end
  start_trace_for_frame(frame)
  emu.frameadvance()
  completed_frames = frame
  if trace_current ~= nil and not trace_active then
    finish_trace(trace_current, trace_entries)
    trace_current = nil
  end
  if is_in(SCREENSHOT_FRAMES, frame) then
    local shot_path = string.format("screenshots/fceux_frame_%04d.png", frame)
    local ok_shot, shot_err = pcall(function() gui.savescreenshotas(BASE .. shot_path) end)
    if ok_shot then
      emit(string.format("SCREENSHOT frame=%d file=%s", frame, shot_path))
    else
      emit_error("screenshot failed at frame " .. frame .. ": " .. tostring(shot_err))
    end
  end
  if is_in(STATE_FRAMES, frame) then snapshot_state(frame) end
  if is_in(SCREENSHOT_FRAMES, frame) or is_in(STATE_FRAMES, frame) then
    emit(string.format("REGS frame=%d pc=%04X a=%02X x=%02X y=%02X s=%02X p=%02X cycles=%s",
      frame, memory.getregister("pc"), memory.getregister("a"), memory.getregister("x"),
      memory.getregister("y"), memory.getregister("s"), memory.getregister("p"),
      have_debugger and tostring(debugger.getcyclescount()) or "0")){bank_loop_snapshot}
  end
end

if trace_current ~= nil then finish_trace(trace_current, trace_entries) end

emit("KEY frames_run=" .. completed_frames)
emit("KEY capture_script=traces/fceux_capture.lua")
emit("KEY have_debugger=" .. bool_str(have_debugger))
emit("KEY have_ppu_read=" .. bool_str(have_ppu_read))
emit("KEY trace_registered=" .. bool_str(trace_registered))
emit("KEY ppuctrl_last=" .. (last_ppuctrl and hex(last_ppuctrl, 2) or "none"))
emit("KEY oam_dma_writes=" .. oam_dma_count)
emit("KEY joy1_reads=" .. joy1_read_count)
emit("KEY mapper_write_count=" .. mapper_write_count)
for reg = 0, 7 do
  emit(string.format("PPU_WRITES reg=%d count=%d", reg, ppu_write_counts[reg] or 0))
end
for _, line in ipairs(mapper_write_lines) do emit(line) end
for _, line in ipairs(trace_results) do emit(line) end
{bank_end_block}

write_binary("traces/runtime_state.txt", table.concat(state_lines, "\\n") .. "\\n")
emu.exit()
"""


def _parse_runtime_state(path: Path) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "frames_run": 0,
        "screenshots": [],
        "registers": [],
        "state_captures": [],
        "mapper_writes": [],
        "ppu_write_counts": {},
        "traces": [],
        "inputs": [],
        "errors": [],
        "keys": {},
    }
    if not path.is_file():
        return doc
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(" ", 1)
        kind = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        fields: dict[str, str] = {}
        tokens = rest.split(" ")
        register_keys = {"frame", "pc", "a", "x", "y", "s", "p", "cycles"}
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if "=" not in token:
                index += 1
                continue
            key, value = token.split("=", 1)
            if key == "regs":
                # STATE line: "regs=frame=240 pc=.. a=.. ..." (nested key=value pairs)
                nested: list[str] = []
                if value:
                    nested.append(value if "=" in value else f"frame={value}")
                index += 1
                while index < len(tokens) and "=" in tokens[index]:
                    nested_key = tokens[index].split("=", 1)[0]
                    if nested_key not in register_keys:
                        break
                    nested.append(tokens[index])
                    index += 1
                fields["regs"] = " ".join(nested)
                continue
            fields[key] = value
            index += 1

        if kind == "KEY":
            doc["keys"].update(fields)
        elif kind == "SCREENSHOT":
            doc["screenshots"].append(
                {"frame": int(fields.get("frame", 0)), "file": fields.get("file", ""), "exists": False}
            )
        elif kind == "REGS":
            doc["registers"].append(
                {
                    "frame": int(fields.get("frame", 0)),
                    "pc": fields.get("pc"),
                    "a": fields.get("a"),
                    "x": fields.get("x"),
                    "y": fields.get("y"),
                    "s": fields.get("s"),
                    "p": fields.get("p"),
                    "cycles": int(fields.get("cycles", 0) or 0),
                }
            )
        elif kind == "STATE":
            nested = _parse_key_values(fields.get("regs", ""))
            doc["state_captures"].append(
                {
                    "frame": int(fields.get("frame", 0)),
                    "registers": nested,
                    "ram_file": fields.get("ram"),
                    "chr_ram_file": fields.get("chr"),
                    "nametable_file": fields.get("nt"),
                    "palette_file": fields.get("pal"),
                    "ppuctrl": fields.get("ppuctrl"),
                }
            )
        elif kind == "MAPPER_WRITE":
            doc["mapper_writes"].append(
                {
                    "frame": int(fields.get("frame", 0)),
                    "addr": fields.get("addr"),
                    "value": fields.get("value"),
                    "pc": fields.get("pc"),
                }
            )
        elif kind == "PPU_WRITES":
            doc["ppu_write_counts"][fields.get("reg", "?")] = int(fields.get("count", 0))
        elif kind == "TRACE":
            doc["traces"].append(
                {
                    "file": fields.get("file"),
                    "entries": int(fields.get("entries", 0)),
                    "limit": int(fields.get("limit", 0)),
                }
            )
        elif kind == "INPUT":
            doc["inputs"].append({"frame": int(fields.get("frame", 0)), "buttons": fields.get("buttons", "")})
        elif kind == "ERROR":
            doc["errors"].append(rest[4:].strip() if rest.startswith("msg=") else rest.strip())
    return doc


def _parse_key_values(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for token in text.split(" "):
        if "=" in token:
            key, value = token.split("=", 1)
            result[key] = value
    return result


def _pick_primary_capture(run_dir: Path, state_captures: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the capture with the most non-blank CHR pattern data for graphics rendering."""

    best: dict[str, Any] | None = None
    best_score = -1
    for capture in state_captures:
        chr_file = capture.get("chr_ram_file")
        if not chr_file:
            continue
        path = run_dir / chr_file
        if not path.is_file():
            continue
        data = path.read_bytes()
        # Count 16-byte tiles that are non-zero as a simple richness score.
        tile_count = len(data) // 16
        non_blank = sum(1 for i in range(tile_count) if any(data[i * 16 : (i + 1) * 16]))
        unique = len({data[i * 16 : (i + 1) * 16] for i in range(tile_count)})
        score = unique * 4 + non_blank
        capture["chr_non_blank_tiles"] = non_blank
        capture["chr_unique_tiles"] = unique
        if score > best_score:
            best_score = score
            best = capture
    return best


def run_emulator_analysis(
    rom_path: str | Path,
    run_dir: Path,
    emulator_path: str | Path | None = None,
    project_root: str | Path | None = None,
    timeline: dict[str, Any] | None = None,
    timeout_seconds: int = 240,
    bank_aware: bool = False,
    profile: Any | None = None,
    translator: Any | None = None,
    resolution: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Stage E using a detected emulator. Never raises for missing tools."""

    timeline = timeline or DEFAULT_TIMELINE
    if bank_aware and profile is not None:
        from .bank_trace import build_bank_aware_timeline

        timeline = build_bank_aware_timeline(timeline, resolution)
    logs_dir = run_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    traces_dir = run_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    screenshots_dir = run_dir / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    detection = detect_emulator(emulator_path=emulator_path, project_root=project_root)
    result: dict[str, Any] = {
        "status": "skipped",
        "available": bool(detection.get("available")),
        "emulator": detection,
        "timeline": timeline,
        "command": None,
        "returncode": None,
        "duration_seconds": None,
        "rom_recognized": None,
        "frames_run": 0,
        "screenshots": [],
        "registers": [],
        "state_captures": [],
        "captures": {},
        "mapper_writes": {"count": 0, "log_file": None, "distinct_values": {}},
        "ppu_write_counts": {},
        "traces": [],
        "inputs": [],
        "errors": [],
        "notes": [],
        "stdout_log": None,
        "stderr_log": None,
        "runtime_state_file": "traces/runtime_state.json",
        "bank_trace": None,
    }
    if not detection.get("available"):
        result["errors"].append(detection.get("reason", "No emulator available"))
        return result

    if detection["kind"] != "fceux":
        result["status"] = "skipped"
        result["errors"].append(
            f"Detected {detection['name']}, but only FCEUX automation is implemented in this PoC."
        )
        return result

    exe = Path(detection["executable"])
    lua_text = render_fceux_lua(
        run_dir,
        timeline,
        bank_aware=bank_aware,
        profile=profile,
        watchpoints=timeline.get("watchpoints") if bank_aware else None,
    )
    lua_path = traces_dir / "fceux_capture.lua"
    lua_path.write_text(lua_text, encoding="utf-8")

    command = [str(exe), "-lua", str(lua_path.resolve()), str(Path(rom_path).resolve())]
    result["command"] = command
    stdout_log = logs_dir / "fceux_stdout.log"
    stderr_log = logs_dir / "fceux_stderr.log"

    logger.info("Launching %s %s for dynamic capture", detection["name"], detection.get("version") or "")
    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=str(exe.parent),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        result["returncode"] = completed.returncode
        stdout_log.write_text(completed.stdout or "", encoding="utf-8", errors="replace")
        stderr_log.write_text(completed.stderr or "", encoding="utf-8", errors="replace")
        result["stdout_log"] = "logs/fceux_stdout.log"
        result["stderr_log"] = "logs/fceux_stderr.log"
    except subprocess.TimeoutExpired as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(
            f"Emulator did not finish within {timeout_seconds} seconds (a Lua error dialog may be blocking it)."
        )
        result["status"] = "failed"
        if exc.stdout:
            stdout_log.write_text(
                exc.stdout if isinstance(exc.stdout, str) else exc.stdout.decode(errors="replace"), encoding="utf-8"
            )
        if exc.stderr:
            stderr_log.write_text(
                exc.stderr if isinstance(exc.stderr, str) else exc.stderr.decode(errors="replace"), encoding="utf-8"
            )
        return result
    except OSError as exc:
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        result["errors"].append(f"Failed to launch emulator: {exc}")
        result["status"] = "failed"
        return result

    result["duration_seconds"] = round(time.monotonic() - started, 2)
    state_path = traces_dir / "runtime_state.txt"
    if not state_path.is_file():
        result["status"] = "failed"
        result["errors"].append(
            "Emulator exited but did not produce traces/runtime_state.txt; the ROM may not have been loaded."
        )
        return result

    parsed = _parse_runtime_state(state_path)
    # Persist a machine-readable copy of the parsed raw state as well.
    (traces_dir / "runtime_state.json").write_text(json.dumps(parsed, indent=2), encoding="utf-8")

    result["status"] = "ok" if not parsed["errors"] else "partial"
    result["errors"].extend(parsed["errors"])
    result["frames_run"] = int(parsed["keys"].get("frames_run", 0) or 0)
    result["rom_recognized"] = result["frames_run"] > 0
    result["registers"] = parsed["registers"]
    result["inputs"] = parsed["inputs"]
    result["traces"] = parsed["traces"]
    result["ppu_write_counts"] = parsed["ppu_write_counts"]

    # Screenshot existence + sizes.
    for shot in parsed["screenshots"]:
        file_path = run_dir / shot["file"]
        shot["exists"] = file_path.is_file()
        shot["size_bytes"] = file_path.stat().st_size if file_path.is_file() else 0
    result["screenshots"] = parsed["screenshots"]

    # State captures (add sizes and PPU CTRL numeric value).
    for capture in parsed["state_captures"]:
        for key in ("ram_file", "chr_ram_file", "nametable_file", "palette_file"):
            rel = capture.get(key)
            capture[key.replace("_file", "_exists")] = bool(rel and (run_dir / rel).is_file())
        ppuctrl = capture.get("ppuctrl")
        capture["ppuctrl_value"] = int(ppuctrl, 16) if ppuctrl and ppuctrl != "none" else None
    result["state_captures"] = parsed["state_captures"]

    # Mapper writes summary.
    writes = parsed["mapper_writes"]
    distinct: dict[str, int] = {}
    for write in writes:
        distinct[write["value"]] = distinct.get(write["value"], 0) + 1
    result["mapper_writes"] = {
        "count": int(parsed["keys"].get("mapper_write_count", len(writes)) or len(writes)),
        "logged": len(writes),
        "log_file": "traces/mapper_writes.log" if writes else None,
        "distinct_values": distinct,
        "entries": writes,
    }
    if writes:
        lines = ["frame,address,value,pc"]
        lines.extend(f"{w['frame']},{w['addr']},{w['value']},{w['pc']}" for w in writes)
        (traces_dir / "mapper_writes.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Select primary capture for graphics reconstruction.
    primary = _pick_primary_capture(run_dir, result["state_captures"])
    # Quantify how much CPU RAM and CHR memory changed between state captures.
    comparisons: list[dict[str, Any]] = []
    captures_sorted = sorted(result["state_captures"], key=lambda c: c["frame"])
    for earlier, later in zip(captures_sorted, captures_sorted[1:]):
        entry: dict[str, Any] = {"from_frame": earlier["frame"], "to_frame": later["frame"]}
        for label, key in (("ram", "ram_file"), ("chr_ram", "chr_ram_file"), ("nametable", "nametable_file")):
            a_path = run_dir / earlier[key] if earlier.get(key) else None
            b_path = run_dir / later[key] if later.get(key) else None
            if a_path and b_path and a_path.is_file() and b_path.is_file():
                a_bytes = a_path.read_bytes()
                b_bytes = b_path.read_bytes()
                n = min(len(a_bytes), len(b_bytes))
                changed = sum(1 for i in range(n) if a_bytes[i] != b_bytes[i])
                entry[f"{label}_bytes_changed"] = changed
                entry[f"{label}_size"] = n
        comparisons.append(entry)
    result["state_comparisons"] = comparisons
    if primary is not None:
        result["captures"] = {
            "frame": primary["frame"],
            "ram_file": primary.get("ram_file"),
            "chr_ram_file": primary.get("chr_ram_file"),
            "nametable_file": primary.get("nametable_file"),
            "palette_file": primary.get("palette_file"),
            "ppuctrl": primary.get("ppuctrl_value"),
        }
        result["capture_frame"] = primary["frame"]

    result["notes"].append(
        f"FCEUX Lua capture ran {result['frames_run']} frames; screenshots: {len(result['screenshots'])}; "
        f"state captures: {len(result['state_captures'])}; mapper-region writes logged: {len(writes)}."
    )

    if bank_aware and profile is not None and translator is not None:
        try:
            import hashlib
            from .bank_trace import process_bank_trace

            rom_bytes = Path(rom_path).read_bytes()
            prg_start = translator.prg_file_offset
            prg_end = prg_start + profile.prg_bank_size * profile.prg_bank_count
            prg_bytes = rom_bytes[prg_start:prg_end]
            rom_meta = {
                "file_name": Path(rom_path).name,
                "file_sha256": hashlib.sha256(rom_bytes).hexdigest(),
                "prg_sha256": hashlib.sha256(prg_bytes).hexdigest(),
                "file_size": len(rom_bytes),
                "mapper": profile.mapper_number,
                "submapper": profile.submapper,
            }
            bank_trace = process_bank_trace(
                run_dir=run_dir,
                prg_rom=prg_bytes,
                translator=translator,
                profile=profile,
                resolution=resolution,
                rom_meta=rom_meta,
            )
            result["bank_trace"] = bank_trace
            if bank_trace.get("errors"):
                result["errors"].extend(f"bank_trace: {e}" for e in bank_trace["errors"][:10])
            if bank_trace.get("status") == "partial" and result["status"] == "ok":
                result["status"] = "partial"
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Bank-aware trace postprocessing failed")
            result["errors"].append(f"bank_trace postprocessing failed: {type(exc).__name__}: {exc}")
    logger.info(
        "Emulator capture finished in %.1fs: frames=%s screenshots=%s errors=%s",
        result["duration_seconds"] or 0,
        result["frames_run"],
        len(result["screenshots"]),
        len(result["errors"]),
    )
    return result
