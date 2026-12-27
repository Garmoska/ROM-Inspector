local BASE="C:/Leonov/ROM-Inspector-git/output/semantic-model-v2/phase-16-19/evidence/ppu_write_trace/"
local log=io.open(BASE.."ppu_register_writes_frames895_910.txt","w")
local curbank=-1
local function onwrite(addr, size, value)
  local f=emu.framecount()
  local pc=memory.getregister("pc")
  if f>=895 and f<=910 then
    log:write(string.format("F%d pc=%04X a=%04X size=%d v=%02X bank=%d\n", f, pc, addr, size, value, curbank))
  end
end
for a=0x2000,0x2007 do memory.registerwrite(a,1,onwrite) end
memory.registerwrite(0x4014,1,onwrite)
-- bank writes: try range registration on $C000 size 0x4000? do chunks of 0x100
for a=0xC000,0xFF00,0x100 do
  memory.registerwrite(a,0x100,function(addr,size,value)
    curbank = AND(value, 15)
  end)
end
pcall(function() emu.speedmode("maximum") end)
for frame=1,915 do
  local t={A=false,B=false,start=false,select=false,up=false,down=false,left=false,right=false}
  if (frame>=620 and frame<=623) or (frame>=820 and frame<=823) then t.start=true end
  joypad.set(1,t)
  emu.frameadvance()
end
log:close()
emu.exit()
