local BASE = "C:/Leonov/rom-inspector/output/phase-3a-external-tools/cdl/"
local function log(s) local fh=io.open(BASE.."probe_log.txt","ab"); if fh then fh:write(s.."\n"); fh:close() end end
log("start")
log("cdlog_type="..tostring(type(cdlog)))
if type(cdlog)=="table" then
  for k,v in pairs(cdlog) do log("cdlog."..tostring(k).."="..tostring(type(v))) end
end
log("before_frames")
emu.speedmode("maximum")
for i=1,5 do emu.frameadvance() end
log("after_frames")
if type(cdlog)=="table" and type(cdlog.startcdlogging)=="function" then
  log("before_start")
  local ok,err = pcall(cdlog.startcdlogging)
  log("after_start ok="..tostring(ok).." err="..tostring(err))
end
for i=1,5 do emu.frameadvance() end
log("after_frames2")
if type(cdlog)=="table" and type(cdlog.savecdlogfileas)=="function" then
  log("before_save")
  local ok,err = pcall(cdlog.savecdlogfileas, BASE.."probe.cdl")
  log("after_save ok="..tostring(ok).." err="..tostring(err))
end
if type(cdlog)=="table" and type(cdlog.pausecdlogging)=="function" then
  local ok,err=pcall(cdlog.pausecdlogging)
  log("after_pause ok="..tostring(ok).." err="..tostring(err))
end
log("before_exit")
emu.exit()
