local OUT = "C:/Leonov/ROM-Inspector-git/output/phase-64-67/scratch/mesen_trap/"
local MAX_FRAMES = 2380
local FRAME0 = 899
local frame = 1
local mt = emu.memType
local rb = function(a) return emu.read(a, mt.nesInternalRam) end
local WINDOWS = { {620,623,{"start"}},{820,823,{"start"}},{900,907,{"right"}},{908,908,{"a","right"}},{909,915,{"right"}},{916,939,{"left"}},{940,947,{"a","right"}},{948,979,{"left"}},{980,995,{"right"}},{996,996,{"a","right"}},{997,1003,{"right"}},{1004,1140,{"left"}},{1141,1141,{"a","left"}},{1142,1212,{"left"}},{1213,1220,{"right"}},{1221,1221,{"a","left"}},{1222,1252,{"left"}},{1253,1260,{"a","left"}},{1261,1292,{"left"}},{1293,1300,{"a","right"}},{1301,1332,{"left"}},{1333,1339,{"right"}},{1404,1419,{"right"}},{1420,1427,{"left"}},{1428,1451,{"right"}},{1452,1452,{"a","right"}},{1453,1459,{"right"}},{1460,1491,{"left"}},{1492,1499,{"right"}},{1500,1500,{"a"}},{1508,1531,{"left"}},{1532,1539,{"a","left"}},{1540,1571,{"left"}},{1572,1579,{"a","left"}},{1580,1619,{"left"}},{1620,1620,{"b"}},{1715,1778,{"right"}},{1779,1786,{"left"}},{1787,1810,{"right"}},{1811,1826,{"left"}},{1827,1874,{"right"}},{1875,1887,{"left"}},{1888,1888,{"b"}},{1984,1984,{"b"}},{2022,2350,{"right"}} }
local function buttonsFor(n)
  local t = { a=false,b=false,start=false,select=false,up=false,down=false,left=false,right=false }
  for _,w in ipairs(WINDOWS) do
    if n >= w[1] and n <= w[2] then for _,nm in ipairs(w[3]) do t[nm]=true end end
  end
  return t
end
emu.addEventCallback(function() emu.setInput(buttonsFor(frame), 0) end, emu.eventType.inputPolled)
local f = io.open(OUT.."log.ndjson","w")
local function snap()
  local tick=frame-FRAME0
  if tick<0 then return end
  f:write(string.format('{"tick":%d,"frame":%d,"room":%d,"wx":%d,"sy":%d,"aa":%d,"a5":%d,"a6":%d,"a9":%d,"ac":%d,"f3":%d,"f4":%d,"f5":%d,"life":%d,"d3":%d,"cc":%d,"ab":%d,"f2":%d,"b3":%d}\n',
    tick, frame, rb(0x93), rb(0x9C)+256*rb(0x9D), rb(0xA3), rb(0xAA), rb(0xA5), rb(0xA6), rb(0xA9), rb(0xAC), rb(0xF3), rb(0xF4), rb(0xF5), rb(0x03CF), rb(0x03D3), rb(0x03CC), rb(0xAB), rb(0xF2), rb(0x0599)))
end
emu.addEventCallback(function()
  snap()
  if frame >= MAX_FRAMES then
    f:close()
    emu.stop()
  end
  frame = frame + 1
end, emu.eventType.endFrame)
