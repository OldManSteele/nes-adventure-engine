-- Task 14.2 part C2b finding (measurement, not a check): the cost of the arrival pass of a Transition_Scroll in the slice game ROM. Prepended to lua/dust_save.lua (MODE 'walk') by
-- test_harness/lag_dust_arrival.py. ROUTINES = { {name, address, bank (255 = any)}, ... } are measured inclusively (entry to the return address of the jsr); the passes recorded are those in which the
-- Room index changed, the tf_mode went from not 0 to 0, room_enter_enemies or item_room_load ran (task 15 part B1), or the frame (NMI release to frame_end) is above 29,780. Info `arr`: pass|room|tf_mode|frame cycles|name=cycles,... per record, ';' separated.
local PCPU = emu.memType.nesMemory
local P_LIMIT = 29780
local pcost, pnames = {}, {}
local function pmeasure(r)
  local name, addr, bank = r[1], r[2], r[3]
  local c = { sum = 0, from = nil, rets = {}, calls = 0 }
  pcost[name] = c; pnames[#pnames + 1] = name
  emu.addMemoryCallback(function()
    if bank ~= 255 and rd8('bank_r6') ~= bank then return end
    c.from = cycles(); c.calls = c.calls + 1
    local sp = emu.getState()['cpu.sp']
    c.sp = sp
    local ret = emu.read(0x100 + ((sp + 1) & 255), PCPU) + emu.read(0x100 + ((sp + 2) & 255), PCPU) * 256 + 1
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function() if c.from and emu.getState()['cpu.sp'] == ((c.sp + 2) & 255) then c.sum = c.sum + (cycles() - c.from); c.from = nil end end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, addr)
end
for _, r in ipairs(ROUTINES) do pmeasure(r) end
local p_nmi_rel, p_n, p_last_room, p_last_tf, p_recs, p_nmi_acc, p_nmi_t0 = 0, 0, -1, 0, {}, 0, 0
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then p_nmi_rel = cycles(); p_nmi_acc = 0 end; p_nmi_t0 = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() p_nmi_acc = p_nmi_acc + (cycles() - p_nmi_t0 + 6) end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function() for _, c in pairs(pcost) do c.sum = 0; c.calls = 0 end end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  p_n = p_n + 1
  local tot = cycles() - p_nmi_rel
  local room, tf = rd8('rl_index'), rd8('tf_mode')
  local loads = (pcost['room_enter_enemies'] and pcost['room_enter_enemies'].calls or 0) + (pcost['item_room_load'] and pcost['item_room_load'].calls or 0)
  if room ~= p_last_room or (p_last_tf ~= 0 and tf == 0) or tot > P_LIMIT or loads > 0 then     -- task 15 part B1: also the pass that runs the Room's Enemy or Item load (the game ROM's fade runs it one pass after the Room opens)
    local b = {}
    for _, nme in ipairs(pnames) do b[#b + 1] = nme .. '=' .. pcost[nme].sum .. 'x' .. pcost[nme].calls end
    p_recs[#p_recs + 1] = p_n .. '|' .. room .. '|' .. tf .. '|' .. tot .. '|' .. p_nmi_acc .. '|' .. table.concat(b, ',')
  end
  p_last_room, p_last_tf = room, tf
end, emu.callbackType.exec, sym('frame_end'))
function PROBE_DUMP() info('arr', table.concat(p_recs, ';')) end
