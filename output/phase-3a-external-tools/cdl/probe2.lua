local BASE = "C:/Leonov/rom-inspector/output/phase-3a-external-tools/cdl/"
local function log(s) local fh=io.open(BASE.."probe2_log.txt","ab"); if fh then fh:write(s.."\n"); fh:close() end end
log("start")
log("cdlog_type="..tostring(type(cdlog)))
if type(cdlog)~="table" then log("no cdlog"); emu.exit() end
local ok,err = pcall(cdlog.docdlogger)
log("docdlogger ok="..tostring(ok).." err="..tostring(err))
emu.speedmode("maximum")
for i=1,5 do emu.frameadvance() end
log("before_reset")
local okr,errr = pcall(cdlog.resetcdlog)
log("reset ok="..tostring(okr).." err="..tostring(errr))
log("before_start")
local oks,errs = pcall(cdlog.startcdlogging)
log("start ok="..tostring(oks).." err="..tostring(errs))
for i=1,20 do emu.frameadvance() end
log("after_frames2")
log("before_save")
local okv,errv = pcall(cdlog.savecdlogfileas, BASE.."probe2.cdl")
log("save ok="..tostring(okv).." err="..tostring(errv))
local okp,errp = pcall(cdlog.pausecdlogging)
log("pause ok="..tostring(okp).." err="..tostring(errp))
log("before_exit")
emu.exit()
