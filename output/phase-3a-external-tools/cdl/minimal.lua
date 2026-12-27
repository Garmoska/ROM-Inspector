local fh = io.open("C:/Leonov/rom-inspector/output/phase-3a-external-tools/cdl/minimal_log.txt","wb")
if fh then fh:write("start\n"); fh:close() end
emu.speedmode("maximum")
for i=1,5 do emu.frameadvance() end
fh = io.open("C:/Leonov/rom-inspector/output/phase-3a-external-tools/cdl/minimal_log.txt","ab")
if fh then fh:write("done\n"); fh:close() end
emu.exit()
