-- Phase 3A isolated CDL capture script (FCEUX Lua 5.1)
-- FCEUX win32 driver initialises the CDL buffers only when the Code/Data Logger
-- window exists, so cdlog.docdlogger() is called before starting logging.
local BASE = "C:/Leonov/rom-inspector/output/phase-3a-external-tools/cdl/"
local MAX_FRAMES = 1200
local INPUT_WINDOWS = {
  { start_frame = 620, end_frame = 623, buttons = { "start" } },
  { start_frame = 820, end_frame = 823, buttons = { "start" } },
  { start_frame = 920, end_frame = 923, buttons = { "start" } },
  { start_frame = 1000, end_frame = 1003, buttons = { "start" } },
  { start_frame = 1060, end_frame = 1140, buttons = { "right" } },
}
local lines = {}
local function emit(s) lines[#lines + 1] = s end
local function buttons_for_frame(frame)
  for _, w in ipairs(INPUT_WINDOWS) do
    if frame >= w.start_frame and frame <= w.end_frame then return w.buttons end
  end
  return {}
end
local function set_button_set(names)
  local t = { start = false, select = false, up = false, down = false, left = false, right = false, a = false, b = false }
  for _, n in ipairs(names) do t[n] = true end
  return t
end

emit("cdlog_table=" .. tostring(type(cdlog)))
local have_cdlog = (type(cdlog) == "table" and type(cdlog.startcdlogging) == "function")
emit("have_cdlog=" .. tostring(have_cdlog))
if have_cdlog then
  local ok, err = pcall(cdlog.docdlogger)
  emit("docdlogger_ok=" .. tostring(ok) .. " ret=" .. tostring(err))
  local okr, errr = pcall(cdlog.resetcdlog)
  emit("reset_ok=" .. tostring(okr) .. " ret=" .. tostring(errr))
  local oks, errs = pcall(cdlog.startcdlogging)
  emit("start_ok=" .. tostring(oks) .. " err=" .. tostring(errs))
else
  emit("start_skipped=no cdlog table")
end

local ok_speed, speed_err = pcall(function() emu.speedmode("maximum") end)
emit("speed_ok=" .. tostring(ok_speed) .. " err=" .. tostring(speed_err))

for frame = 1, MAX_FRAMES do
  joypad.set(1, set_button_set(buttons_for_frame(frame)))
  emu.frameadvance()
end
emit("frames_run=" .. MAX_FRAMES)

if have_cdlog then
  local out = BASE .. "dizzy_session.cdl"
  local ok, err = pcall(cdlog.savecdlogfileas, out)
  emit("save_ok=" .. tostring(ok) .. " err=" .. tostring(err) .. " path=" .. out)
  local okp, errp = pcall(cdlog.pausecdlogging)
  emit("pause_ok=" .. tostring(okp) .. " ret=" .. tostring(errp))
end

local fh, ferr = io.open(BASE .. "capture_log.txt", "wb")
if fh then
  fh:write(table.concat(lines, "\n") .. "\n")
  fh:close()
else
  for _, l in ipairs(lines) do print(l) end
  print("log write error: " .. tostring(ferr))
end
emu.exit()
