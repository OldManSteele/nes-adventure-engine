-- Task 14.2 part C2a finding (measurement, not a check): lag frames while the Camera scrolls and a Player shot is live, in the slice game ROM. Driven by test_harness/lag_dust_scroll.py (a maintainer's tool).
-- Route: title, START, SETTLE standing frames, then FRAMES frames of: RIGHT held (the Player walks right, the Camera scrolls), and B pressed for 2 frames every FIRE_EVERY frames when WEAPON is not 'none'.
-- The Player's Health is topped up every frame, the Temporary_Weapon ammo is refilled (WPN_ROW is the temp_weapon_table row, or -1 for none / the pocketknife). PAD is the held direction mask (RIGHT 1, LEFT 2, 0 none).
-- Every instruction between the NMI that releases a pass and its frame_end is profiled by (bank, address); the frame figure is NMI release to frame_end (above 29,780 = a lag).
-- JUMP_EVERY > 0: A is held for 12 frames every JUMP_EVERY frames (to cross the water pits of Room `stream`).
-- Info: lag (lag_flag frames), n, over (passes over 29,780), tot (every pass's frame cycles, comma list), worst (the PROF_TOP dearest passes: index|frame|key:cycles,...), sum_all, sum_over (key:cycles sums), cam (camera at each pass), col (1 if a column was built), proj (live Player projectile slots).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local LIMIT = 29780
local B, START = 0x40, 0x10
local st, t, grounded, n, lag = 'title', 0, 0, 0, 0
local prof, last_key, last_cyc, gate = {}, nil, 0, false
local nmi_rel = 0
local ctx, ctx_saved = 0, 0
-- ROUTINES (from the tool): { {name, address, bank (255 = any)}, ... }; entering one makes it the current context (ctx index, 0 = the loop itself, 1 = the NMI)
for i, r in ipairs(ROUTINES) do
  emu.addMemoryCallback(function() if r[3] ~= 255 and rd8('bank_r6') ~= r[3] then return end; ctx = i + 1 end, emu.callbackType.exec, r[2])
end
emu.addMemoryCallback(function() ctx_saved = ctx; ctx = 1 end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() ctx = ctx_saved end, emu.callbackType.exec, sym('nmi_end'))
local tots, cams, projs, cols, lagfl, ens, nmics = {}, {}, {}, {}, {}, {}, {}
local sum_all, sum_over, nover, tops = {}, {}, 0, {}
local PROJ_N8 = 8
local function addprof(dst, src) for k, v in pairs(src) do dst[k] = (dst[k] or 0) + v end end
local function dump(p, lim)
  local r = {}
  for k, v in pairs(p) do r[#r + 1] = { k, v } end
  table.sort(r, function(a, b) return a[2] > b[2] end)
  local s = {}
  for i = 1, math.min(#r, lim or 100000) do s[#s + 1] = r[i][1] .. ':' .. r[i][2] end
  return table.concat(s, ',')
end
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then nmi_rel = cycles(); prof = {}; last_key = nil; gate = (st == 'act'); ctx_saved = 0 end end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function(address)
  if not gate then return end
  local now = cycles()
  if last_key then prof[last_key] = (prof[last_key] or 0) + (now - last_cyc) end
  local bank = 255
  if address < 0xA000 then bank = rd8('bank_r6') elseif address < 0xC000 then bank = rd8('bank_r7') end
  last_key = ctx * 16777216 + bank * 65536 + address
  last_cyc = now
end, emu.callbackType.exec, 0x8000, 0xFFFF)
local stream_hit = 0
local ldn, lds = 0, {}                                   -- calls of oam_build's load_def (a Sprite_Definition slot miss) in the pass
emu.addMemoryCallback(function() if rd8('bank_r6') == LOADDEF[2] then ldn = ldn + 1 end end, emu.callbackType.exec, LOADDEF[1])
emu.addMemoryCallback(function() stream_hit = stream_hit + 1 end, emu.callbackType.exec, sym('stream_build'))
emu.addMemoryCallback(function()
  if not gate then return end
  local now = cycles()
  if last_key then prof[last_key] = (prof[last_key] or 0) + (now - last_cyc) end
  last_key = nil
  gate = false
  ctx = 0
  n = n + 1
  local tot = now - nmi_rel
  tots[#tots + 1] = tot
  cams[#cams + 1] = rd16('rl_cam')
  cols[#cols + 1] = stream_hit; stream_hit = 0
  local live = 0
  for i = 0, PROJ_N8 - 1 do if rd8(sym('proj_kind') + i) ~= 0 then live = live + 1 end end
  projs[#projs + 1] = live
  local ne = 0
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then ne = ne + 1 end end
  ens[#ens + 1] = ne
  lds[#lds + 1] = ldn; ldn = 0
  local nc = 0
  for k, v in pairs(prof) do if k // 16777216 == 1 then nc = nc + v end end
  nmics[#nmics + 1] = nc
  addprof(sum_all, prof)
  if tot > LIMIT then nover = nover + 1; addprof(sum_over, prof) end
  tops[#tops + 1] = { n, tot, prof }
  prof = {}
end, emu.callbackType.exec, sym('frame_end'))
local function finish_all()
  table.sort(tops, function(a, b) return a[2] > b[2] end)
  local w = {}
  for i = 1, math.min(PROF_TOP, #tops) do w[#w + 1] = tops[i][1] .. '|' .. tops[i][2] .. '|' .. dump(tops[i][3], 100000) end
  info('lag', lag); info('n', n); info('over', nover); info('tot', table.concat(tots, ',')); info('cam', table.concat(cams, ','))
  info('col', table.concat(cols, ',')); info('proj', table.concat(projs, ',')); info('ens', table.concat(ens, ',')); info('nmic', table.concat(nmics, ',')); info('loaddef', table.concat(lds, ',')); info('lagfl', table.concat(lagfl, ','))
  info('worst', table.concat(w, ';')); info('sum_all', dump(sum_all, 100000)); info('sum_over', dump(sum_over, 100000))
  finish(); return true
end
on_frame(function(f)
  t = t + 1
  if f > 6000 then expect_true('route finished in time', false, st); return finish_all() end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      st = 'act'; t = 0
      if WPN_ROW >= 0 then wr8('wpn_tmp_type', WPN_ROW); wr16(sym('wpn_tmp_val'), 20); wr8('wpn_sel', 0) end
      if MAIN_ROW >= 0 then wr8('wpn_main', MAIN_ROW) end
    end
  elseif st == 'act' then
    t = t + 0
    if rd8('lag_flag') ~= 0 then lag = lag + 1; lagfl[#lagfl + 1] = t end
    wr8('ph_health', 20)
    if WPN_ROW >= 0 then wr8('wpn_tmp_type', WPN_ROW); wr16(sym('wpn_tmp_val'), 20) end
    local fire = (WEAPON ~= 'none') and ((t % FIRE_EVERY) < 2)
    local jump = JUMP_EVERY > 0 and ((t % JUMP_EVERY) < 12)
    pad_now = PAD | (fire and B or 0) | (jump and 0x80 or 0)
    if t >= FRAMES then return finish_all() end
  end
end)
