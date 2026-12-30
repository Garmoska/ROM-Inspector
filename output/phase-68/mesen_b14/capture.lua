local OUT = "C:/Leonov/ROM-Inspector-git/output/phase-68/mesen_b14/"
local MAX_FRAMES = 16000
local frame = 1
local mt = emu.memType
local ct = emu.cpuType
local rb = function(a) return emu.read(a, mt.nesInternalRam) end
local STARTWIN = {{620,623},{"820,823"}}
local function buttonsFor(n)
  local t = { a=false,b=false,start=false,select=false,up=false,down=false,left=false,right=false }
  if (n>=620 and n<=623) or (n>=820 and n<=823) then t.start=true end
  -- hold down from tick 300 onward (absolute frame 1199)
  if n >= 1199 then t.down=true end
  return t
end
local INJECT = {
  [20]={{"u16",156,430},{160,172},{163,172},{165,17},{169,0},{175,0},{171,0},{172,1},{242,0},{1853,1}},
  [21]={{165,17},{169,0},{242,0},{175,0}},
  [22]={{165,0},{169,0},{242,0},{175,0}},
  [40]={{"u16",156,64},{160,196},{163,196},{165,0},{169,0},{175,0},{171,0},{172,0},{242,0}},
  [41]={{165,0},{169,0},{242,0},{175,0}},
  [59]={{"u16",156,64},{160,196},{163,196},{165,0},{169,0},{175,0},{171,0},{172,0},{242,0}},
  [60]={{165,0},{169,0},{242,0},{175,0}},
  [78]={{"u16",156,64},{160,196},{163,196},{165,0},{169,0},{175,0},{171,0},{172,0},{242,0}},
  [79]={{165,0},{169,0},{242,0},{175,0}}
}
emu.addEventCallback(function()
  local tick = frame - 899
  if INJECT[tick] then
    for _,p in ipairs(INJECT[tick]) do
      if p[1] == "u16" then
        emu.write(p[2], p[3] % 256, mt.nesInternalRam)
        emu.write(p[2] + 1, math.floor(p[3] / 256) % 256, mt.nesInternalRam)
      else
        emu.write(p[1], p[2], mt.nesInternalRam)
      end
    end
  end
  emu.setInput(buttonsFor(frame), 0)
end, emu.eventType.inputPolled)
local f = io.open(OUT.."states.ndjson","w")
emu.addEventCallback(function()
  local tick = frame - 899
  if tick >= 0 and (tick % 20 == 0) then
    f:write(string.format('{"tick":%d,"mc":%d,"fine":%d,"b8":%d,"A2":%d,"A3":%d,"5b":%d,"9b":%d,"8a":%d,"85":%d,"86":%d,"45":%d,"c8c":%d,"7b":%d,"63":%d,"62":%d,"64":%d,"frame48":%d}\n',
      tick, rb(0x4E), rb(0x0F), rb(0x3B8), rb(0xA2), rb(0xA3), rb(0x5B), rb(0x9B), rb(0x8A), rb(0x85), rb(0x86), rb(0x45), rb(0x8C), rb(0x7B), rb(0x63), rb(0x62), rb(0x64), rb(0x48)))
  end
  if frame>=MAX_FRAMES then f:close(); emu.stop() end
  frame=frame+1
end, emu.eventType.endFrame)
