-- Phase 15 Room 0 interactive reference capture for FCEUX 2.8.1 Lua (Lua 5.1).
-- Natural boot input only; no RAM/state injection. Reconstruction never reads
-- these bytes; they are validation evidence for Phase 15.
--
-- Frame mapping:
--   FCEUX frame 899 state == Game IR tick 0 (mapped gameplay state matches).
--   Game IR tick t (1-based) applies inputs during FCEUX frame 899 + t.
--   FCEUX joypad.set button names are case-sensitive: A and B are uppercase;
--   start/select/up/down/left/right are lowercase.
local BASE = "C:/Leonov/ROM-Inspector-git/output/semantic-model-v2/phase-24-27/evidence/fceux_reference/n1_route_to_2f//"
local MAX_FRAME = 8319
local WINDOWS = { {620,623,{"start"}}, {820,823,{"start"}}, {900,956,{"right"}}, {957,981,{"a","right"}}, {982,1010,{"a","left"}}, {1011,1042,{"left"}}, {1043,1100,{"a"}}, {1108,1150,{"left"}}, {1152,1174,{"a","left"}}, {1175,1205,{"left"}}, {1207,1208,{"b"}}, {1237,1431,{"right"}}, {1453,1454,{"b"}}, {1549,1550,{"b"}}, {1587,1589,{"left"}}, {1590,1590,{"a","left"}}, {1629,1810,{"left"}}, {1811,1811,{"a","left"}}, {1849,1850,{"left"}}, {1851,1851,{"a","right"}}, {1889,1895,{"right"}}, {1896,1896,{"a","right"}}, {1933,1942,{"right"}}, {1943,2524,{"right"}}, {2555,2608,{"right"}}, {2609,2695,{"left"}}, {2696,2737,{"right"}}, {2738,2780,{"left"}}, {2781,2781,{"a","left"}}, {2782,2820,{"left"}}, {2822,2826,{"left"}}, {2835,2836,{"b"}}, {2880,2887,{"a"}}, {3001,3077,{"right"}}, {3078,3081,{"a","right"}}, {3082,3093,{"right"}}, {3126,3159,{"left"}}, {3160,3160,{"a","left"}}, {3161,3179,{"left"}}, {3303,3374,{"right"}}, {3375,3378,{"a","right"}}, {3379,3472,{"right"}}, {3518,3535,{"right"}}, {3601,4045,{"right"}}, {4046,4161,{"right"}}, {4162,4773,{"right"}}, {4774,4775,{"a","right"}}, {4776,4809,{"right"}}, {4810,4859,{}}, {4821,4823,{"b"}}, {4831,4833,{"b"}}, {4860,4919,{}}, {4920,4921,{"b"}}, {4922,4923,{}}, {4924,4926,{"b"}}, {4927,4979,{}}, {4980,5013,{"left"}}, {5014,5016,{"a","left"}}, {5017,5051,{"left"}}, {5052,5054,{"a","left"}}, {5055,5089,{"left"}}, {5090,5092,{"a","left"}}, {5093,5127,{"left"}}, {5128,5130,{"a","left"}}, {5131,5165,{"left"}}, {5166,5168,{"a","left"}}, {5169,5203,{"left"}}, {5204,5206,{"a","left"}}, {5207,5243,{"left"}}, {5244,5246,{"a","left"}}, {5247,5281,{"left"}}, {5282,5284,{"a","left"}}, {5285,5319,{"left"}}, {5320,5322,{"a","left"}}, {5323,5357,{"left"}}, {5358,5360,{"a","left"}}, {5361,5395,{"left"}}, {5396,5398,{"a","left"}}, {5399,5433,{"left"}}, {5434,5436,{"a","left"}}, {5437,5471,{"left"}}, {5472,5474,{"a","left"}}, {5475,5509,{"left"}}, {5510,5512,{"a","left"}}, {5513,5547,{"left"}}, {5548,5550,{"a","left"}}, {5551,5585,{"left"}}, {5586,5588,{"a","left"}}, {5589,5623,{"left"}}, {5624,5626,{"a","left"}}, {5627,5723,{"left"}}, {5724,5799,{}}, {5800,6068,{"right"}}, {6080,6139,{}}, {6140,6141,{"b"}}, {6142,6144,{}}, {6145,6147,{"b"}}, {6148,6249,{}}, {6209,6478,{"left"}}, {6479,6481,{"a","left"}}, {6482,6663,{"left"}}, {6664,6694,{}}, {6695,6696,{"b"}}, {6697,6703,{}}, {6704,6706,{"b"}}, {6707,6844,{}}, {6845,6893,{"right"}}, {6894,6896,{"a","right"}}, {6897,7119,{"right"}}, {7120,7299,{}}, {7300,7512,{"right"}}, {7513,7534,{"b"}}, {7535,7629,{}}, {7630,7632,{"a","left"}}, {7633,7663,{"left"}}, {7664,7667,{"a","left"}}, {7668,7698,{"left"}}, {7699,7702,{"a","left"}}, {7703,7733,{"left"}}, {7734,7737,{"a","left"}}, {7738,7768,{"left"}}, {7769,7772,{"a","left"}}, {7773,7803,{"left"}}, {7804,7807,{"a","left"}}, {7808,7838,{"left"}}, {7839,7842,{"a","left"}}, {7843,7873,{"left"}}, {7874,7877,{"a","left"}}, {7878,7908,{"left"}}, {7909,7912,{"a","left"}}, {7913,7943,{"left"}}, {7944,7947,{"a","left"}}, {7948,7978,{"left"}}, {7979,7982,{"a","left"}}, {7983,8013,{"left"}}, {8014,8017,{"a","left"}}, {8018,8048,{"left"}}, {8049,8052,{"a","left"}}, {8053,8083,{"left"}}, {8084,8087,{"a","left"}}, {8088,8118,{"left"}}, {8119,8122,{"a","left"}}, {8123,8126,{"left"}}, {8127,8140,{}}, {8141,8218,{"right"}}, {8219,8228,{"a","right"}}, {8229,8298,{"right"}}, {8299,8319,{}} }
local SCREENSHOT_FRAMES = { 4126, 4141, 4160, 4161, 4328, 4363, 4397, 4398, 4399, 4400, 6159, 6166, 6185, 6600, 6765, 6815, 7000, 7100, 7130, 7150, 7250, 8140, 8149, 8199, 8219, 8229, 8249, 8279, 8319 }
local SNAPSHOT_FRAMES = { 4126, 4141, 4160, 4161, 4328, 4363, 4397, 4398, 4399, 4400, 6159, 6166, 6185, 6600, 6765, 6815, 7000, 7100, 7130, 7150, 7250, 8140, 8149, 8199, 8219, 8229, 8249, 8279, 8319 }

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
