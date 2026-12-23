-- Task 15 part A, a MEASUREMENT tool (not a check): per-call and per-pass cycles of the main-loop routines of the slice game ROM. Prepended to lua/dust_save.lua (MODE 'walk' or 'boss') by
-- test_harness/measure_slice_walk.py. ROUTINES = { {name, address, bank (255 = any)}, ... } are measured inclusively (entry to the return address of the jsr), with the cycles of the NMIs that
-- land inside the call taken out (the split IRQ, about 159 cycles on the frames that straddle it, is not taken out).
-- Info keys: pmax_NAME = "max_call,mean_call,calls,max_pass_sum" ; ptf_NAME = "calls with tf_mode 0 at frame_begin, calls with tf_mode ~= 0" ; frame = worst main-loop frame (NMI release to frame_end, NMIs
-- included), main = worst main loop alone, nmi = worst NMI (entry to nmi_end + 6, IRQs inside included), nmi_mean, passes, passes_tf0, passes_tfx, worst = breakdown of the worst frame, over = passes above 29,780.
local PCPU = emu.memType.nesMemory
local P_LIMIT = 29780
local pcost, pnames = {}, {}
local p_n = 0
local nmi_total, p_nmi_t0, p_nmi_rel, p_nmi_acc = 0, 0, 0, 0
local p_in_nmi = false
local function pmeasure(r)
  local name, addr, bank = r[1], r[2], r[3]
  local c = { sum = 0, from = nil, rets = {}, calls = 0, max = 0, tot = 0, tcalls = 0, passmax = 0, tf0 = 0, tfx = 0, snap = 0 }
  pcost[name] = c; pnames[#pnames + 1] = name
  emu.addMemoryCallback(function()
    if bank ~= 255 and rd8('bank_r6') ~= bank then return end
    c.from = cycles(); c.calls = c.calls + 1; c.snap = nmi_total
    local sp = emu.getState()['cpu.sp']
    c.sp = sp
    local ret = emu.read(0x100 + ((sp + 1) & 255), PCPU) + emu.read(0x100 + ((sp + 2) & 255), PCPU) * 256 + 1
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function()
        if c.from and emu.getState()['cpu.sp'] == ((c.sp + 2) & 255) then
          local d = (cycles() - c.from) - (nmi_total - c.snap)
          c.sum = c.sum + d; c.tot = c.tot + d; c.tcalls = c.tcalls + 1
          if d > c.max then c.max = d; c.maxp = p_n; c.fresh = true end
          c.from = nil
        end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, addr)
end
for _, r in ipairs(ROUTINES) do pmeasure(r) end
local p_recs = {}
local worst_tot, worst_main, worst_nmi, nmi_sum, nmi_n, over, passes_tf0, passes_tfx, worst_txt = 0, 0, 0, 0, 0, 0, 0, 0, ''
local tf_begin = 0
local loads = 0
local tr_recs, tr_last, tr_after = {}, 0, 0
local STAGE = { }
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then p_nmi_rel = cycles(); p_nmi_acc = 0 end; p_nmi_t0 = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function()
  local d = cycles() - p_nmi_t0 + 6
  p_nmi_acc = p_nmi_acc + d; nmi_total = nmi_total + d
  nmi_sum = nmi_sum + d; nmi_n = nmi_n + 1
  if d > worst_nmi then worst_nmi = d end
end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function()
  for _, c in pairs(pcost) do c.sum = 0; c.calls = 0 end
  tf_begin = rd8('tf_mode')
  if tf_begin == 0 then passes_tf0 = passes_tf0 + 1 else passes_tfx = passes_tfx + 1 end
end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  p_n = p_n + 1
  local tot = cycles() - p_nmi_rel
  local main = tot - p_nmi_acc
  for _, nme in ipairs(pnames) do
    local c = pcost[nme]
    if c.sum > c.passmax then c.passmax = c.sum end
    if c.fresh then c.fresh = false; c.maxinfo = 'pass ' .. p_n .. ' room ' .. rd8('rl_index') .. ' tf ' .. tf_begin .. ' frame ' .. tot end
    if c.calls > 0 then if tf_begin == 0 then c.tf0 = c.tf0 + c.calls else c.tfx = c.tfx + c.calls end end
  end
  do      -- the transition trace: pass, Room, tf_mode at frame_begin, live Enemies, Camera, frame cycles, for every pass of a transition and the two after it
    if tf_begin ~= 0 or tr_last ~= 0 then tr_after = 2 end
    if tr_after > 0 and #tr_recs < 600 then
      local ne = 0
      for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then ne = ne + 1 end end
      tr_recs[#tr_recs + 1] = p_n .. ':' .. rd8('rl_index') .. ':' .. tf_begin .. ':' .. ne .. ':' .. rd16('rl_cam') .. ':' .. tot
    end
    if tf_begin == 0 and tr_last == 0 and tr_after > 0 then tr_after = tr_after - 1 end
    tr_last = tf_begin
  end
  if tot > 60000 then loads = loads + 1 end
  if p_n > 3 and tot <= 60000 then          -- a pass above 60,000 cycles is a Room load with rendering off (boot, CONTINUE): counted in `loads`
    if tot > P_LIMIT then over = over + 1 end
    if main > worst_main then worst_main = main end
    if tot > worst_tot then
      worst_tot = tot
      local b = {}
      for _, nme in ipairs(pnames) do if pcost[nme].sum > 0 then b[#b + 1] = nme .. '=' .. pcost[nme].sum end end
      worst_txt = 'pass ' .. p_n .. ' room ' .. rd8('rl_index') .. ' tf ' .. tf_begin .. ' frame ' .. tot .. ' nmi ' .. p_nmi_acc .. ': ' .. table.concat(b, ',')
    end
  end
end, emu.callbackType.exec, sym('frame_end'))
function PROBE_DUMP()
  for _, nme in ipairs(pnames) do
    local c = pcost[nme]
    info('pmax_' .. nme, c.max .. ',' .. (c.tcalls > 0 and (c.tot // c.tcalls) or 0) .. ',' .. c.tcalls .. ',' .. c.passmax)
    info('pinfo_' .. nme, c.maxinfo or '')
    info('ptf_' .. nme, c.tf0 .. ',' .. c.tfx)
  end
  info('frame', worst_tot); info('main', worst_main); info('nmi', worst_nmi); info('nmi_mean', nmi_n > 0 and (nmi_sum // nmi_n) or 0)
  info('passes', p_n); info('passes_tf0', passes_tf0); info('passes_tfx', passes_tfx); info('over', over); info('loads', loads); info('worst', worst_txt); info('trace', table.concat(tr_recs, ';'))
end
