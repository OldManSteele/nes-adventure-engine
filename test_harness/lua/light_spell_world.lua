-- Task 28.5 part 2A: the projectile Lights and the light spell of games/light_spell_world (test_light_spell.py). One unlit Room `dark` (Room 0), mana {max 50, start 30}, lights {max N, 1 byte a frame, player_radius 1};
-- the Special_Items torch (the light spell: 90 frames, 10 Mana) and fireball (a shot with a Light of radius 2, 5 Mana, 2 shots at most, a shot lives 40 frames).
-- Route: the title, START, settle; `off`; SPELL (SELECT, B: Mana 30 to 20, the Light on for exactly 90 frames: a per-frame trace of lt_pt and the radius of slot 0; the nametable while it is on and after it ended);
-- REFUSED (Mana 5: nothing happens, the Ammo_Warning); PAUSE (the timer holds while ph_paused); POPUP (the Ability message of an Item: the timer holds, the Light is back after the close); DEATH (the Light ends,
-- the respawn load shows the Room dim); FIRE (a shot to the right: its Light follows it, then the Room is dim again), WALL (a shot to the left dies at the wall), TWO (two shots at once).
-- Records: s<i> = "name,rl_index,rl_orig,rl_cam,ph_x,ph_y,lag so far,ppu pending,staged scroll,lt_r,lt_force,lt_w0,cur x*3,cur y*3,cur r*3,applied x*3,applied y*3,applied r*3,lt_pt,<4096 hex chars>" (as light_world.lua);
-- tr<i> = per-frame trace "k,xhi,yhi,age (4 slots)|cur x,y,r (3 slots)|pt|calls of light_frame" of the shot steps; spell = "pt:r0" per frame of the spell; n, lag, hit, calls ...
local START, RIGHT, LEFT, A, B, SELECT = 0x10, 0x01, 0x02, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function nametables()
  local t = {}
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function list(name, n)
  local t = {}
  for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end
  return table.concat(t, ',')
end
local ns, lag, calls, frames = 0, 0, 0, 0
local tracing, trace = nil, {}
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
-- light_frame is in bank 6 of the $8000 window, which other code banks share: count only when bank 6 is mapped (task 28.5 part 2B-1: popup_step of bank 7 had come to lie over the address)
emu.addMemoryCallback(function() if rd8('bank_r6') == 6 then calls = calls + 1 end end, emu.callbackType.exec, sym('light_frame'))
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_index'), rd8('rl_orig'), rd16('rl_cam'), px(), py(), lag, (rd8('ppu_head') ~= rd8('ppu_tail')) and 1 or 0, rd8('stream_cam_x') + 256 * (rd8('stream_cam_nt') & 1),
    rd8('lt_r'), rd8('lt_force'), rd8('lt_w0'), list('lt_cx', 3), list('lt_cy', 3), list('lt_cr', 3), list('lt_ax', 3), list('lt_ay', 3), list('lt_ar', 3), rd8('lt_pt'), nametables() }, ','))
end
local function sample()
  local t = {}
  for i = 0, 3 do t[#t + 1] = rd8(sym('proj_kind') + i) .. ',' .. rd8(sym('proj_xhi') + i) .. ',' .. rd8(sym('proj_yhi') + i) .. ',' .. rd8(sym('proj_age') + i) end
  return table.concat(t, ';') .. '|' .. list('lt_cx', 3) .. ',' .. list('lt_cy', 3) .. ',' .. list('lt_cr', 3) .. '|' .. rd8('lt_pt') .. '|' .. calls
end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function rec(k, v) info(k, v) end
local function title_start()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
end
local function settle(n)
  local g = 0
  while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function give(id)
  local s = 0
  while s < 6 and rd8(sym('item_id') + s) ~= 0xFF do s = s + 1 end
  local x, y = px() + 4, py() + 8
  wr8(sym('item_id') + s, id); wr8(sym('item_fl') + s, 2); wr8(sym('item_cf') + s, 0xFF)
  wr8(sym('item_xlo') + s, x & 255); wr8(sym('item_xhi') + s, x >> 8); wr8(sym('item_ylo') + s, y & 255); wr8(sym('item_yhi') + s, y >> 8)
  wr8(sym('item_tlo') + s, 0); wr8(sym('item_thi') + s, 0)
end
local function select_to(sel)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 5 do press(SELECT, 1); wait(2); n = n + 1 end
end
local function names() return rd8('wpn_sel') end
local tr = 0
local function trace_on(label) tracing = label; trace = {} end
local function trace_off()
  tr = tr + 1
  info('tr' .. tr, tracing .. ';' .. table.concat(trace, '/'))
  tracing = nil
end
local function route()
  title_start(); settle(30)
  snap('off')
  rec('mana0', rd8('wpn_mana')); rec('sel0', rd8('wpn_sel'))
  -- SPELL
  select_to(1); rec('sel_torch', rd8('wpn_sel'))
  trace_on('spell')
  rec('spell_before', rd8('wpn_mana'))
  press(B, 1); wait(2)
  rec('spell_after', rd8('wpn_mana')); rec('spell_pt', rd8('lt_pt')); rec('spell_sel', rd8('wpn_sel')); rec('spell_warn', rd8('wpn_warn'))
  wait(38); snap('spell_on')
  wait(60); snap('spell_off_early'); wait(60); snap('spell_off'); trace_off()
  -- REFUSED
  wr8('wpn_mana', 5); select_to(1)
  rec('ref_sel_before', rd8('wpn_sel')); rec('ref_before', rd8('wpn_mana'))
  press(B, 1); wait(3)
  rec('ref_after', rd8('wpn_mana')); rec('ref_pt', rd8('lt_pt')); rec('ref_sel', rd8('wpn_sel')); rec('ref_warn', rd8('wpn_warn'))
  wait(40)
  snap('refused')
  -- PAUSE
  wr8('wpn_mana', 30); select_to(1)
  press(B, 1); wait(10)
  rec('pause_pt0', rd8('lt_pt'))
  press(START, 1); wait(2)
  local c0, p0 = calls, rd8('lt_pt')
  rec('pause_flag', rd8('ph_paused'))
  wait(60)
  rec('pause_pt1', rd8('lt_pt')); rec('pause_p0', p0); rec('pause_calls', calls - c0); rec('pause_r0', rd8(sym('lt_cr')))
  press(START, 1); wait(2)
  rec('pause_flag2', rd8('ph_paused')); local q0 = rd8('lt_pt')
  wait(10)
  rec('pause_q0', q0); rec('pause_q1', rd8('lt_pt'))
  wr8('lt_pt', 0); wait(40)
  -- POPUP: the Ability message of the Item `canteen` (id 0): the Player is frozen for the whole display
  wr8('wpn_mana', 30); select_to(1)
  press(B, 1); wait(5)
  wr8('lt_pt', 200); wait(40)
  snap('popup_before')
  local f0, c1, p1 = frames, calls, rd8('lt_pt')
  give(0); wait(3)
  local seen_frozen, n = false, 0
  while n < 600 do
    tick(); n = n + 1
    if rd8('ph_state') == 7 then seen_frozen = true end
    if seen_frozen and rd8('ph_state') ~= 7 then break end
  end
  rec('popup_frozen_seen', seen_frozen and 1 or 0); rec('popup_frames', frames - f0); rec('popup_calls', calls - c1); rec('popup_dpt', p1 - rd8('lt_pt'))
  wait(40); snap('popup_after')
  wr8('lt_pt', 0); wait(60); snap('popup_end')
  -- DEATH
  wr8('wpn_mana', 30); select_to(1)
  press(B, 1); wait(40)
  snap('death_lit'); rec('death_pt_before', rd8('lt_pt'))
  local loads = rd8('rl_loads')
  wr8('ph_health', 0); wr8('ph_state', 6)
  wait(3); rec('death_pt', rd8('lt_pt'))
  local d = 0
  while rd8('rl_loads') == loads and d < 900 do tick(); d = d + 1 end
  d = 0
  while not (ready() and d > 5) do tick(); d = d + 1 end
  snap('play_again'); rec('respawn_pt', rd8('lt_pt'))
  wait(45); snap('reloaded_later')
  -- FIRE (to the right)
  wr8('wpn_mana', 50); select_to(2); rec('fire_sel', rd8('wpn_sel'))
  settle(20)
  trace_on('fire')
  rec('fire_before', rd8('wpn_mana'))
  press(B, 1)
  for i = 1, 70 do
    tick()
    if i % 4 == 0 and i <= 40 then snap('fire') end
  end
  rec('fire_after', rd8('wpn_mana'))
  wait(60); snap('fire_end'); trace_off()
  -- WALL: face left, the shot hits the wall of the Room
  pad_now = RIGHT; wait(50); pad_now = LEFT; wait(3); pad_now = 0; wait(10); rec('wall_x', px())
  trace_on('wall')
  press(B, 1)
  for i = 1, 40 do tick(); if i % 3 == 0 then snap('wall') end end
  wait(60); snap('wall_end'); trace_off()
  -- TWO shots
  pad_now = RIGHT; wait(3); pad_now = 0; wait(10)
  wr8('wpn_mana', 50)
  trace_on('two')
  press(B, 1); wait(11); press(B, 1)
  for i = 1, 40 do tick(); if i % 4 == 0 then snap('two') end end
  wait(80); snap('two_end'); trace_off()
end
local co = coroutine.create(route)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  info('n', ns); info('lag', lag); info('calls', calls)
  info('hit', table.concat({ rd8('ph_hbx'), rd8('ph_hbw'), rd8('ph_hby'), rd8('ph_hbh') }, ','))
  finish()
  return true
end
on_frame(function(f)
  frames = frames + 1
  if rd8('lag_flag') ~= 0 and ns > 0 then lag = lag + 1 end
  if tracing then trace[#trace + 1] = sample() end
  if f > 14000 then expect_true('route finished in time', false, 'frame'); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
