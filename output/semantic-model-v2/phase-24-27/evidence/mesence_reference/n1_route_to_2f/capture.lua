-- Phase 13 natural-input reference capture (natural controller windows only; no state/RAM injection).
local OUT = "C:/Leonov/ROM-Inspector-git/output/semantic-model-v2/phase-24-27/evidence/mesence_reference/n1_route_to_2f/"
local MAX_FRAMES = 8319
local frame = 1
local mt = emu.memType
local ct = emu.cpuType
local rb = function(a) return emu.read(a, mt.nesInternalRam) end
local function wx() return rb(0x9C) | (rb(0x9D) << 8) end
local WINDOWS = {{620,623,{"start"}},{820,823,{"start"}},{900,956,{"right"}},{957,981,{"a","right"}},{982,1010,{"a","left"}},{1011,1042,{"left"}},{1043,1100,{"a"}},{1108,1150,{"left"}},{1152,1174,{"a","left"}},{1175,1205,{"left"}},{1207,1208,{"b"}},{1237,1431,{"right"}},{1453,1454,{"b"}},{1549,1550,{"b"}},{1587,1589,{"left"}},{1590,1590,{"a","left"}},{1629,1810,{"left"}},{1811,1811,{"a","left"}},{1849,1850,{"left"}},{1851,1851,{"a","right"}},{1889,1895,{"right"}},{1896,1896,{"a","right"}},{1933,1942,{"right"}},{1943,2524,{"right"}},{2555,2608,{"right"}},{2609,2695,{"left"}},{2696,2737,{"right"}},{2738,2780,{"left"}},{2781,2781,{"a","left"}},{2782,2820,{"left"}},{2822,2826,{"left"}},{2835,2836,{"b"}},{2880,2887,{"a"}},{3001,3077,{"right"}},{3078,3081,{"a","right"}},{3082,3093,{"right"}},{3126,3159,{"left"}},{3160,3160,{"a","left"}},{3161,3179,{"left"}},{3303,3374,{"right"}},{3375,3378,{"a","right"}},{3379,3472,{"right"}},{3518,3535,{"right"}},{3601,4045,{"right"}},{4046,4161,{"right"}},{4162,4773,{"right"}},{4774,4775,{"a","right"}},{4776,4809,{"right"}},{4810,4859,{}},{4821,4823,{"b"}},{4831,4833,{"b"}},{4860,4919,{}},{4920,4921,{"b"}},{4922,4923,{}},{4924,4926,{"b"}},{4927,4979,{}},{4980,5013,{"left"}},{5014,5016,{"a","left"}},{5017,5051,{"left"}},{5052,5054,{"a","left"}},{5055,5089,{"left"}},{5090,5092,{"a","left"}},{5093,5127,{"left"}},{5128,5130,{"a","left"}},{5131,5165,{"left"}},{5166,5168,{"a","left"}},{5169,5203,{"left"}},{5204,5206,{"a","left"}},{5207,5243,{"left"}},{5244,5246,{"a","left"}},{5247,5281,{"left"}},{5282,5284,{"a","left"}},{5285,5319,{"left"}},{5320,5322,{"a","left"}},{5323,5357,{"left"}},{5358,5360,{"a","left"}},{5361,5395,{"left"}},{5396,5398,{"a","left"}},{5399,5433,{"left"}},{5434,5436,{"a","left"}},{5437,5471,{"left"}},{5472,5474,{"a","left"}},{5475,5509,{"left"}},{5510,5512,{"a","left"}},{5513,5547,{"left"}},{5548,5550,{"a","left"}},{5551,5585,{"left"}},{5586,5588,{"a","left"}},{5589,5623,{"left"}},{5624,5626,{"a","left"}},{5627,5723,{"left"}},{5724,5799,{}},{5800,6068,{"right"}},{6080,6139,{}},{6140,6141,{"b"}},{6142,6144,{}},{6145,6147,{"b"}},{6148,6249,{}},{6209,6478,{"left"}},{6479,6481,{"a","left"}},{6482,6663,{"left"}},{6664,6694,{}},{6695,6696,{"b"}},{6697,6703,{}},{6704,6706,{"b"}},{6707,6844,{}},{6845,6893,{"right"}},{6894,6896,{"a","right"}},{6897,7119,{"right"}},{7120,7299,{}},{7300,7512,{"right"}},{7513,7534,{"b"}},{7535,7629,{}},{7630,7632,{"a","left"}},{7633,7663,{"left"}},{7664,7667,{"a","left"}},{7668,7698,{"left"}},{7699,7702,{"a","left"}},{7703,7733,{"left"}},{7734,7737,{"a","left"}},{7738,7768,{"left"}},{7769,7772,{"a","left"}},{7773,7803,{"left"}},{7804,7807,{"a","left"}},{7808,7838,{"left"}},{7839,7842,{"a","left"}},{7843,7873,{"left"}},{7874,7877,{"a","left"}},{7878,7908,{"left"}},{7909,7912,{"a","left"}},{7913,7943,{"left"}},{7944,7947,{"a","left"}},{7948,7978,{"left"}},{7979,7982,{"a","left"}},{7983,8013,{"left"}},{8014,8017,{"a","left"}},{8018,8048,{"left"}},{8049,8052,{"a","left"}},{8053,8083,{"left"}},{8084,8087,{"a","left"}},{8088,8118,{"left"}},{8119,8122,{"a","left"}},{8123,8126,{"left"}},{8127,8140,{}},{8141,8218,{"right"}},{8219,8228,{"a","right"}},{8229,8298,{"right"}},{8299,8319,{}}}
local function buttonsFor(n)
  local t = { a=false,b=false,start=false,select=false,up=false,down=false,left=false,right=false }
  for _,w in ipairs(WINDOWS) do
    if n >= w[1] and n <= w[2] then for _,nm in ipairs(w[3]) do t[nm] = true end end
  end
  return t
end
emu.addEventCallback(function() emu.setInput(buttonsFor(frame), 0) end, emu.eventType.inputPolled)
local f = io.open(OUT.."states.ndjson","w")
local fe = io.open(OUT.."events.ndjson","w")
local fa = io.open(OUT.."apu_writes.ndjson","w")
local fas = io.open(OUT.."audio_state.ndjson","w")
local function ev(kind, extra)
  local c = emu.getCpuState()
  fe:write(string.format('{"f":%d,"pc":%d,"c":%d,"k":"%s","a":%d,"x":%d,"y":%d,"m":%d,"room":%d,"wxp":%d,"syp":%d,"st":%d,"ai":%d,"flag":%d,%s}\n',
    frame, c.pc or 0, c.cycleCount or 0, kind, c.a or 0, c.x or 0, c.y or 0, rb(0x0D), rb(0x93), wx(), rb(0xA3), rb(0xA5), rb(0xA9), rb(0x73D), extra or '"ret":0'))
end
local function hook(name, addr)
  emu.addMemoryCallback(function(a, v)
    local c = emu.getCpuState(); local sp = c.sp or 0
    local lo = rb(0x100 + ((sp + 1) & 0xFF)); local hi = rb(0x100 + ((sp + 2) & 0xFF))
    ev(name, string.format('"ret":%d,"sp":%d', lo | (hi << 8), sp))
  end, emu.callbackType.exec, addr, addr, ct.nes, mt.nesMemory)
end
for _,p in ipairs({0xF98D,0xD3F4,0xEFF0,0xF2B0,0x8B22,0x8C30,0x917A,0x919E,0x9365,0x93CA,0x9991,0x9924,
                   0xA54D,0xA59B,0x83F2,0x8444,0xF883,0xC500,0x8BC0,0x8C80,0x9754,0x888D,
                   0xFC9E,0x8966,0xB88B,0xC713,0x83CA,0x83CE,0x83E9,0x845E,0x84CF,0x84EC,
                   0x9734,0x969A,0x87E4,0x9390,0xAE0B,0xF4B8,0x93A2,0x988F,0x993E,
                   0x9DDC,0xF9DE,0xBEE1,0x99FD,0xB036,0xD0C8,0x9FF0,0x8AA4,0x9EF4,0x9F0C,0x9E00,
                   0xD427,0xD432,
                   0x95D5,0x9ADA,0x9C51,0x9F13,0x96AA,0x9CF2,0xBACC,0xA1FC,0x87A5,0x87C7,0xBAFC,0x95DA,
                   0xB252,0xB129,0xB43F,0xA30D,0xA2F9,0xF9D6,0xFC2B,0xF4DB,0xF4E1,0xF01C,0x9B17,0x9B31,
                   0xF81A,0xF84C,0xF328,0x86F5,0xFC11,0xB8ED,0xFBE0,0xFBEE,0xA030,0x9E0F,0x9E84,0x9EC3,0xBAEA,0xBAED,0xBAF0,0xBAF3,0xBAFC,0x9F13,0x919E,0x9365,0x93CA,0x9ADA,0x95D5,0x9C51,0x9734,0x99A2,0x95DA,0x9B17,0xD7BF,0xD7DD,0xD85A,0xD8D8,0xD931,0xD63F}) do
  hook(string.format('%04X', p), p)
end
local FIELDS = {
  0x000A,0x000B,0x000C,0x000D,0x0011,0x0014,0x0015,0x0048,0x004B,0x004E,0x004F,0x005B,
  0x0091,0x0092,0x0093,0x0095,0x0096,0x0097,0x0098,0x0099,0x009C,0x009D,0x009E,0x009F,
  0x00A0,0x00A1,0x00A2,0x00A3,0x00A4,0x00A5,0x00A6,0x00A9,0x00AA,0x00AB,0x00AC,0x00AD,
  0x00AE,0x00AF,0x00B0,0x00B1,0x00B2,0x00B4,0x00B5,0x00B6,0x00B7,0x00B8,0x00B9,0x00BA,
  0x00BF,0x00C0,0x00CF,0x00D0,0x00D1,0x00D2,0x00F2,0x00F3,0x00F4,0x00F5,0x0300,0x0397,
  0x039B,0x039F,0x03A3,0x03B4,0x03BB,0x03BC,0x03BF,0x03C0,0x03C1,0x03C6,0x03C7,0x03C8,
  0x03C9,0x03CB,0x03CE,0x03CF,0x03D0,0x03D1,0x03D2,0x03D3,0x03D5,0x03E2,0x03E3,0x03E4,
  0x03E5,0x04E5,0x04E6,0x04E7,0x04E8,0x04E9,0x04EA,0x04EB,0x04EC,0x04ED,0x04EE,0x04EF,
  0x04F0,0x04F1,0x04F2,0x04F3,0x04F4,0x04F5,0x04F6,0x0517,0x0518,0x0526,0x0527,0x0581,
  0x0582,0x0583,0x0584,0x0585,0x0586,0x0587,0x0588,0x0589,0x058A,0x0590,0x0591,0x0592,
  0x0593,0x0594,0x0595,0x0596,0x0597,0x0598,0x0599,0x059A,0x059B,0x05A0,0x05A5,0x05AA,
  0x05AF,0x05B4,0x05B9,0x05BE,0x05C3,0x05C8,0x05D0,0x05D5,0x05DA,0x05DF,0x05E4,0x05E9,
  0x05EE,0x05F3,0x05F8,0x05FD,0x0602,0x0607,0x060C,0x0611,0x0616,0x061B,0x0620,0x0625,
  0x062A,0x062F,0x0634,0x0639,0x063E,0x0643,0x0648,0x064D,0x0652,0x0657,0x065C,0x0661,
  0x0666,0x066B,0x0670,0x0675,0x067A,0x067F,0x0684,0x0689,0x068E,0x0693,0x0698,0x069D,
  0x06A2,0x06A7,0x06AC,0x06B1,0x06B6,0x06BB,0x06C0,0x06C5,0x06CA,0x06CF,0x06D4,0x06D9,
  0x06DE,0x06E3,0x06E8,0x06ED,0x06F2,0x06F7,0x06FC,0x0701,0x0706,0x070B,0x0712,0x0713,
  0x0714,0x0715,0x0716,0x0717,0x0718,0x0719,0x0721,0x0724,0x0728,0x072A,0x072E,0x0731,
  0x0732,0x0733,0x0734,0x0735,0x0736,0x0737,0x0738,0x0739,0x073A,0x073B,0x073C,0x073D,
  0x073E,0x0748,0x074B,0x074F,0x0750,0x0751,0x0752,0x0753,0x0754,0x0755,0x0756,0x0757,
  0x0758,0x0759,0x075A,0x075B,0x075C,0x075D,0x075E,0x075F,0x0760,0x0761,0x0762,0x0763,
  0x0764,0x0765,0x0766,0x0767,0x0768,0x0769,0x076A,0x076B,0x076C,0x076D,0x076E,0x076F,
  0x0770,0x0771,0x0772,0x0773,0x0774,0x0775,0x0776,0x0777,0x0778,0x0779,0x077A,0x077B,
  0x077C,0x077D,0x077E,0x077F,0x0780,0x0781,0x0782,0x0783,0x0784,0x0785,0x0786,0x0787,
  0x0788,0x0789,0x078A,0x078B,0x078C,0x078D,0x078E,0x078F,0x0790,0x0791,0x0792,0x0793,
  0x0517,0x0518,0x0519,0x051A,0x051B,0x051C,0x051D,0x051E,0x051F,0x0520,0x0521,0x0522,0x0523,0x0524,0x0525,0x0526,0x0527,0x0528,0x0529,0x052A,0x052B,0x052C,0x052D,0x052E,
  0x05D7,0x05D8,0x05D9,0x05DA,0x05DB,0x0609,0x060A,0x060B,0x060C,0x060D,0x062C,0x062D,0x062E,0x062F,0x0630,0x0662,0x0663,0x0664,0x0665,0x0666,0x06A8,0x06A9,0x06AA,0x06AB,0x06AC,0x06C2,0x06C3,0x06C4,0x06C5,0x06C6,0x06EF,0x06F0,0x06F1,0x06F2,0x06F3,0x06FE,0x06FF,0x0700,0x0701,0x0702,
  0x0582,0x0583,0x0584,0x0585,0x0586,0x0587,0x0588,0x0589,0x058A,0x05CD,0x05CE,0x05CF,0x05D0,0x05D1,0x05D2,0x05D3,0x05D4,0x05D5,0x05D6,0x05DC,0x05DD,0x05DE,0x05DF,0x05E0,0x05E1,0x05E2,0x05E3,0x05E4,
  0x0592,0x0593,0x0594,0x0595,0x0596,0x0597,0x0598,0x0599,0x059B,0x059C,0x059D,0x059E,0x059F,0x03CC,0x03CD,0x03D7,0x03D9
}
emu.addMemoryCallback(function(addr, value)
  local c = emu.getCpuState()
  fa:write(string.format('{"f":%d,"c":%d,"pc":%d,"a":%d,"v":%d}\n', frame, c.cycleCount or 0, c.pc or 0, addr, value))
end, emu.callbackType.write, 0x4000, 0x4017, ct.nes, mt.nesMemory)
local CHECKPOINT_FRAMES = {4126,4141,4160,4161,4328,4363,4397,4398,4399,4400,6159,6166,6185,6600,6765,6815,7000,7100,7130,7150,7250,8140,8149,8199,8219,8229,8249,8279,8319}
local CHECKPOINT_SET = {}
for _,cf in ipairs(CHECKPOINT_FRAMES) do CHECKPOINT_SET[cf] = true end
local function writeHex(name, getter, n)
  local fh = io.open(OUT..name, "w"); local t = {}
  for i=0,n-1 do t[#t+1] = string.format("%02X", getter(i)) end
  fh:write(table.concat(t)); fh:close()
end
local function writeBin(name, getter, n)
  local fh = io.open(OUT..name, "wb"); local buf = {}
  for i=0,n-1 do
    buf[#buf+1] = string.char(getter(i) & 0xFF)
    if #buf >= 256 then fh:write(table.concat(buf)); buf = {} end
  end
  if #buf > 0 then fh:write(table.concat(buf)) end
  fh:close()
end
local function snap(n)
  local p = string.format("%04d", n)
  local ok, png = pcall(emu.takeScreenshot)
  if ok and png then
    local fs = io.open(OUT.."shot_"..p..".png", "wb")
    if fs then fs:write(png); fs:close() end
  end
  writeHex("oam_"..p..".hex", function(i) return rb(0x0200+i) end, 256)
  writeHex("pal_"..p..".hex", function(i) return emu.read(i, mt.nesPaletteRam) end, 32)
  writeHex("ntphys_"..p..".hex", function(i) return emu.read(i, mt.nesNametableRam) end, 2048)
  writeHex("ntppu_"..p..".hex", function(i) return emu.read(0x2000+i, mt.nesPpuDebug) end, 4096)
  writeBin("ram_"..p..".bin", function(i) return rb(i) end, 2048)
  writeBin("chr_"..p..".bin", function(i) return emu.read(i, mt.nesChrRam) end, 8192)
end
emu.addEventCallback(function()
  local parts = {}
  for _,a in ipairs(FIELDS) do parts[#parts+1] = string.format('"%04X":%d', a, rb(a)) end
  f:write(string.format('{"f":%d,%s}\n', frame, table.concat(parts, ",")))
  local aud = {}
  for a=0x0300,0x03D5 do aud[#aud+1] = string.format("%02X", rb(a)) end
  fas:write(string.format('{"f":%d,"s":"%s"}\n', frame, table.concat(aud)))
  if CHECKPOINT_SET[frame] then snap(frame) end
  if frame >= MAX_FRAMES then f:close(); fe:close(); fa:close(); fas:close(); emu.stop() end
  frame = frame + 1
end, emu.eventType.endFrame)
