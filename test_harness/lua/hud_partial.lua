-- Task 31.4: the fine-grained HUD bars of the game ROM (test_hud_partial.py; the fixture is a temporary copy of games/mana_world with partial_fill on the Health and Mana bars and a levitate_bar).
-- Prelude from the test: H_X, H_Y, H_W, H_TILE (the Health bar), M_X, M_Y, M_W, M_TILE (the Mana bar), L_X, L_Y, L_W, L_TILE (the Levitate bar), LEV_FRAMES, MAX_FRAMES.
-- The script is one coroutine that waits frame by frame; every value goes out with info(key, value). Records:
--   start_h/_m/_l   the three bars as the Room load drew them (Tile indices, one per cell)
--   h_<v>           the Health bar with ph_health = v (the maximum is 20): v = 20 down to 1
--   m_<v>           the Mana bar with wpn_mana = v, v = 0 to 255 (maximum 255)
--   l_<v>           the Levitate bar with the charge forced to v at the HUD (v = 0 to LEV_FRAMES)
--   mm_<v>_<max>    the Mana bar after the maximum was lowered (the whole bar again)
--   same_*/diff_*   hud_units summed over the frames after a change that keeps / changes the lit pixels (Mana 100 to 101 and 100 to 110; Levitate charge 60 to 59 and 60 to 50)
--   hov_*           a hover: the charge, the pixels lit on the bar and hud_lev_px per frame ("c,p,d"), then the refill on the ground
--   h0              the Health bar at ph_health = 0 (the last check: the Player dies)
--   hud_max, fill_max, lag   the longest hud_update in cycles over the whole run, the longest in a frame that queued an entry, the lag frames; pm_<phase>, pb_<phase>, pf_<phase>: per phase, the longest hud_update, the part before
--                            the call of hud_fill_frame (hud_update's own work and the dirty tests) and the part from the call on (the trampoline, the fill code and the return)
local START, RIGHT, A, B, SELECT = 0x10, 0x01, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function rec(k, v) info(k, v) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function cells(x, y, w)
  local t = {}
  for i = 0, w - 1 do t[#t + 1] = ppu_read(0x2000 + y * 32 + x + i) end
  return table.concat(t, ',')
end
local function lit(x, y, w, tile)
  local n = 0
  for i = 0, w - 1 do n = n + (ppu_read(0x2000 + y * 32 + x + i) - tile) end
  return n
end
local function hbar() return cells(H_X, H_Y, H_W) end
local function mbar() return cells(M_X, M_Y, M_W) end
local function lbar() return cells(L_X, L_Y, L_W) end
local lev_force = nil                                       -- the charge that the HUD sees (set at the entry of hud_update, so the refill of the physics does not move it)
local lag, hud_max, fill_max = 0, 0, 0
local hud_t0 = nil
local phase = 'start'
local phase_max = {}
emu.addMemoryCallback(function()
  hud_t0 = cycles()
  if lev_force then wr8('ph_lev_charge', lev_force) end
end, emu.callbackType.exec, sym('hud_update'))
emu.addMemoryCallback(function()
  if not hud_t0 then return end
  local c = cycles() - hud_t0
  if c > hud_max then hud_max = c end
  if rd8('hud_units') > 0 and c > fill_max then fill_max = c end
  if c > (phase_max[phase] or 0) then phase_max[phase] = c end
  hud_t0 = nil
end, emu.callbackType.exec, sym('hud_update_end'))
local pb, pf = {}, {}
local tf = nil
emu.addMemoryCallback(function() tf = cycles() end, emu.callbackType.exec, sym('hud_fill_frame'))
emu.addMemoryCallback(function()
  if tf and hud_t0 then
    local b = tf - hud_t0; local f = cycles() - tf
    pb[phase] = math.max(pb[phase] or 0, b); pf[phase] = math.max(pf[phase] or 0, f)
  end
  tf = nil
end, emu.callbackType.exec, sym('hud_update_done'))
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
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
local function units_after(n)
  local s = 0
  for _ = 1, n do tick(); s = s + rd8('hud_units') end
  return s
end
local function run()
  title_start(); settle(30)
  rec('start_h', hbar()); rec('start_m', mbar()); rec('start_l', lbar())
  phase = 'health'
  for v = 20, 1, -1 do wr8('ph_health', v); wait(3); rec('h_' .. v, hbar()) end
  phase = 'mana'
  for v = 0, 255 do wr8('wpn_mana', v); wait(3); rec('m_' .. v, mbar()) end
  wr8('wpn_mana', 255); wait(3)
  for _, mx in ipairs({ 30, 100 }) do                       -- a new maximum redraws the bar against it (value 7)
    wr8('wpn_mana', 7); wr8('wpn_mana_max', mx); wait(3); rec('mm_7_' .. mx, mbar())
  end
  wr8('wpn_mana_max', 255); wr8('wpn_mana', 255); wait(3)
  phase = 'lev'
  for v = 0, LEV_FRAMES do lev_force = v; wait(3); rec('l_' .. v, lbar()) end
  -- redraw only when the lit pixels change
  wr8('wpn_mana', 100); wait(3)
  wr8('wpn_mana', 101); rec('same_mana', units_after(4))
  wr8('wpn_mana', 110); rec('diff_mana', units_after(4))
  wr8('wpn_mana', 255); wait(3)
  lev_force = 60; wait(3)
  lev_force = 59; rec('same_lev', units_after(4))
  lev_force = 50; rec('diff_lev', units_after(4))
  lev_force = nil
  phase = 'same'
  -- a hover drains the bar, the ground refills it
  phase = 'hover'
  wait(150); settle(10)
  rec('hov_start_charge', rd8('ph_lev_charge')); rec('hov_start_bar', lbar())
  press(A, 12); wait(2)
  pad_now = A
  local trace = {}
  for _ = 1, 50 do
    tick()
    trace[#trace + 1] = string.format('%d,%d,%d,%d', rd8('ph_lev_charge'), lit(L_X, L_Y, L_W, L_TILE), rd8('hud_lev_px'), (rd8('ph_flags') // 16) % 2)
  end
  pad_now = 0
  rec('hov_trace', table.concat(trace, ';'))
  local fall = {}
  for _ = 1, 400 do
    tick()
    if rd8('ph_state') == 0 then break end
  end
  rec('hov_land_charge', rd8('ph_lev_charge')); rec('hov_land_bar', lbar())
  local refill = {}
  for i = 1, 200 do
    tick()
    if i % 10 == 0 then refill[#refill + 1] = string.format('%d,%d,%d', rd8('ph_lev_charge'), lit(L_X, L_Y, L_W, L_TILE), rd8('hud_lev_px')) end
  end
  rec('hov_refill', table.concat(refill, ';'))
  rec('hov_end_bar', lbar())
  phase = 'h0'
  wr8('ph_health', 0); wait(3); rec('h0', hbar())
end
local co = coroutine.create(run)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  for k, v in pairs(phase_max) do rec('pm_' .. k, v) end
  for k, v in pairs(pb) do rec('pb_' .. k, v) end
  for k, v in pairs(pf) do rec('pf_' .. k, v) end
  rec('lag', lag); rec('hud_max', hud_max); rec('fill_max', fill_max)
  finish()
  return true
end
on_frame(function(f)
  if rd8('lag_flag') ~= 0 then lag = lag + 1 end
  if f > MAX_FRAMES then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
