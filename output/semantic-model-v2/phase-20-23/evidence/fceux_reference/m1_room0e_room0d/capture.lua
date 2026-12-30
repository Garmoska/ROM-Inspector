-- Phase 15 Room 0 interactive reference capture for FCEUX 2.8.1 Lua (Lua 5.1).
-- Natural boot input only; no RAM/state injection. Reconstruction never reads
-- these bytes; they are validation evidence for Phase 15.
--
-- Frame mapping:
--   FCEUX frame 899 state == Game IR tick 0 (mapped gameplay state matches).
--   Game IR tick t (1-based) applies inputs during FCEUX frame 899 + t.
--   FCEUX joypad.set button names are case-sensitive: A and B are uppercase;
--   start/select/up/down/left/right are lowercase.
local BASE = "C:/Leonov/ROM-Inspector-git/output/semantic-model-v2/phase-20-23/evidence/fceux_reference/m1_room0e_room0d//"
local MAX_FRAME = 2539
local WINDOWS = { {620,623,{"start"}}, {820,823,{"start"}}, {900,956,{"right"}}, {957,981,{"a","right"}}, {982,1010,{"a","left"}}, {1011,1042,{"left"}}, {1043,1100,{"a"}}, {1108,1150,{"left"}}, {1152,1174,{"a","left"}}, {1175,1205,{"left"}}, {1207,1208,{"b"}}, {1237,1431,{"right"}}, {1453,1454,{"b"}}, {1549,1550,{"b"}}, {1587,1589,{"left"}}, {1590,1590,{"a","left"}}, {1629,1810,{"left"}}, {1811,1811,{"a","left"}}, {1849,1850,{"left"}}, {1851,1851,{"a","right"}}, {1889,1895,{"right"}}, {1896,1896,{"a","right"}}, {1933,1942,{"right"}}, {1943,2524,{"right"}} }
local SCREENSHOT_FRAMES = { 899, 900, 948, 1000, 1100, 1200, 1231, 1400, 1475, 1570, 1571, 1575, 1586, 1589, 1599, 1600, 1649, 1699, 1700, 1749, 1799, 1800, 1849, 1860, 1899, 1900, 1935, 1949, 1958, 1978, 1979, 1980, 1992, 1993, 1999, 2000, 2049, 2094, 2099, 2100, 2107, 2108, 2109, 2199, 2278, 2279, 2280, 2292, 2293, 2299, 2300, 2349, 2355, 2356, 2357, 2364, 2371, 2372, 2374, 2400, 2449, 2469, 2470, 2472, 2500, 2522, 2523, 2535 }
local SNAPSHOT_FRAMES = { 899, 900, 948, 1000, 1100, 1200, 1231, 1400, 1475, 1570, 1571, 1575, 1586, 1589, 1599, 1600, 1649, 1699, 1700, 1749, 1799, 1800, 1849, 1860, 1899, 1900, 1935, 1949, 1958, 1978, 1979, 1980, 1992, 1993, 1999, 2000, 2049, 2094, 2099, 2100, 2107, 2108, 2109, 2199, 2278, 2279, 2280, 2292, 2293, 2299, 2300, 2349, 2355, 2356, 2357, 2364, 2371, 2372, 2374, 2400, 2449, 2469, 2470, 2472, 2500, 2522, 2523, 2535 }

local shot_set = {}
for _, f in ipairs(SCREENSHOT_FRAMES) do shot_set[f] = true end
local snap_set = {}
for _, f in ipairs(SNAPSHOT_FRAMES) do snap_set[f] = true end

local function buttons_for(n)
  local t = { A=false, B=false, start=false, select=false, up=false, down=false, left=false, right=false }
  for _, w in ipairs(WINDOWS) do
    if n >= w[1] and n <= w[2] then
      for _, b in ipairs(w[3]) do
        if b == "a" then t.A = true
        elseif b == "b" then t.B = true
        else t[b] = true end
      end
    end
  end
  return t
end

local okp, have_ppu = pcall(function()
  local probe = ppu.readbyterange(0, 1)
  return probe ~= nil
end)

local log = io.open(BASE .. "capture_log.txt", "w")
local ram_frames = io.open(BASE .. "ram_frames.bin", "wb")
local states = io.open(BASE .. "states.ndjson", "w")
local function logline(s)
  if log then log:write(s .. "\n"); log:flush() end
end
local function write_binary(name, data)
  local ok, err = pcall(function()
    local fh = io.open(BASE .. name, "wb")
    if fh then fh:write(data); fh:close() end
  end)
  if not ok then logline("ERROR write " .. name .. ": " .. tostring(err)) end
end

logline(string.format("capture_start max_frame=%d have_ppu=%s", MAX_FRAME, tostring(okp and have_ppu)))
pcall(function() emu.speedmode("maximum") end)

local function b(a) return memory.readbyte(a) end
local function score_digits()
  local out = {}
  for i = 0, 3 do
    local tile = b(0x03E2 + i)
    if tile >= 0xD4 and tile <= 0xDD then out[#out + 1] = tostring(tile - 0xD4)
    else out[#out + 1] = "?" end
  end
  return table.concat(out)
end

for frame = 1, MAX_FRAME do
  joypad.set(1, buttons_for(frame))
  emu.frameadvance()
  if frame >= 899 then
    if ram_frames then ram_frames:write(memory.readbyterange(0, 2048)) end
    if states then
      local tick = frame - 899
      states:write(string.format(
        '{"f":%d,"tick":%d,"input_raw":%d,"frame_ctr":%d,"room":%d,"world_x":%d,"screen_x":%d,"screen_y":%d,'
        .. '"anim_state":%d,"anim_index":%d,"anim_tile":%d,"grounded":%d,"vel_y":%d,"scroll_left":%d,'
        .. '"key_active":%d,"queue_a0":%d,"queue_b0":%d,"queue_a1":%d,"queue_b3":%d,"timer0":%d,"timer1":%d,'
        .. '"timer2":%d,"timer3":%d,"f2":%d,"flag_word":%d,"score_tiles":"%s"}\n',
        frame, tick, b(0x0D), b(0x48), b(0x93),
        b(0x9C) + 256 * b(0x9D), b(0xA2), b(0xA3),
        b(0xA5), b(0xA9), b(0xA1), b(0xAC), b(0xAB),
        b(0x3BB) + 256 * b(0x3BC),
        b(0x05FD), b(0x0592), b(0x0596), b(0x0593), b(0x0599),
        b(0x0095), b(0x0096), b(0x0097), b(0x0098), b(0x00F2),
        b(0x0774), score_digits()))
    end
  end
  if shot_set[frame] then
    local p = string.format("%04d", frame)
    local ok, err = pcall(function() gui.savescreenshotas(BASE .. "shot_" .. p .. ".png") end)
    logline(string.format("shot frame=%d tick=%d ok=%s err=%s", frame, frame - 899, tostring(ok), tostring(err)))
  end
  if snap_set[frame] then
    local p = string.format("%04d", frame)
    write_binary("snap_" .. p .. "_oam.bin", memory.readbyterange(0x200, 256))
    if okp and have_ppu then
      write_binary("snap_" .. p .. "_pal.bin", ppu.readbyterange(0x3F00, 0x20))
      write_binary("snap_" .. p .. "_nt.bin", ppu.readbyterange(0x2000, 0x1000))
      write_binary("snap_" .. p .. "_chr.bin", ppu.readbyterange(0x0000, 0x2000))
    end
    logline(string.format("snapshot frame=%d tick=%d", frame, frame - 899))
  end
end

if ram_frames then ram_frames:close() end
if states then states:close() end
logline("capture_done")
if log then log:close() end
emu.exit()
