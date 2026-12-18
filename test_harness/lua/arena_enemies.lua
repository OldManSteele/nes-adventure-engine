-- Task 10.7 part E2: the Enemies of the arena Rooms. A sequence of steps over frames (the route of arena_rooms.lua): the Player enters each Room by RAM writes of its position and a held direction,
-- and every frame of a recording phase writes `n,cam` (non-free Enemy_Pool entries, rl_cam) into the list `t_<phase>` (frames separated by `;`), so that the test can check the spawn model
-- (one scan per frame, nearest first, at most 4 live) and that a Room entered again fills its pool again. Also: `shot` (a Main_Weapon Swing at a Patrol), the defeats in the cap Room (entries freed
-- by RAM write: the scan fills them from the queue and the armed placements) and the cycles of the main loop with 4 live Enemies (`loop_cap`, frame_begin to frame_end of every pass).
-- WALKER (the Enemy definition index of `walker`) is prepended by test_arena_enemies.py. Used by test_arena_enemies.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function live()
  local n = 0
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then n = n + 1 end end
  return n
end
local function defs()
  local t = {}
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then t[#t + 1] = rd8(sym('enemy_def') + i) end end
  table.sort(t)
  return table.concat(t, ',')
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(name, room, x, y, pad)
  add(0, function() poke(x, y); pad_now = pad end, loaded(room))     -- item 14 of task 10.8a: no Enemy can touch the arrival point in 60 frames (test_arena_build.py), so the ph_inv write is gone
  add(2, function() pad_now = 0 end)
end
-- record `n` frames into t_<name>
local function rec(name, n)
  local t, left = {}, n
  add(0, function() end, function()
    t[#t + 1] = live() .. ',' .. rd16('rl_cam')
    left = left - 1
    if left > 0 then return false end
    info('t_' .. name, table.concat(t, ';')); info('d_' .. name, defs())
    return true
  end)
end
-- the cycles of each pass of the main loop for `n` passes (frame_begin to frame_end); a pass longer than 29,780 cycles lags
local passes, counting = {}, false
local began = 0
emu.addMemoryCallback(function() began = cycles() end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  if counting and #passes < 60 then passes[#passes + 1] = cycles() - began .. ':' .. live() end
end, emu.callbackType.exec, sym('frame_end'))
-- 1. the yard: the Patrol appears; then a Swing of the Main_Weapon (the thin melee blade: its box reaches from x 109 to 132 for a Player at x 96) at it
rec('yard', 60)
local shot_n = 0
add(0, function()
  for i = 0, 3 do                                              -- the walker's entry: in front of the Player, in the thin blade's box
    if rd8(sym('enemy_def') + i) == WALKER then WIDX = i end
  end
  info('walker_entry', tostring(WIDX))
  poke(96, 152); pad_now = 0x01
end)
add(2, function() pad_now = 0x40 end)                         -- B
add(1, function() pad_now = 0 end, function()
  shot_n = shot_n + 1
  wr8(sym('enemy_xl') + WIDX, 118); wr8(sym('enemy_xyhi') + WIDX, 0); wr8(sym('enemy_yl') + WIDX, 161)
  wr8(sym('enemy_yf') + WIDX, 0); wr8(sym('enemy_vyl') + WIDX, 0); wr8(sym('enemy_vyh') + WIDX, 0)
  local st = rd8(sym('enemy_state') + WIDX)
  if st == 0 or shot_n > 40 then
    info('shot', tostring(st) .. ',' .. tostring(shot_n) .. ',' .. rd8(sym('enemy_health') + WIDX))
    return true
  end
  return false
end)
add(10, function() info('after_shot', live() .. ',' .. defs()) end)
-- 2. the Rooms: range (a second recording after the Player stands at x 240), the yard again (the defeated Patrol is back), tower (then on the plank of row 11), armory, lasso (then x 260)
go('range', 1, 24, 152, 0x02)
rec('range', 40)
add(0, function() poke(250, 152) end)
rec('range2', 90)
go('range_back', 0, 736, 152, 0x01)
rec('yard2', 60)
go('tower', 2, 112, 24, 0x80)
rec('tower', 40)
add(0, function() poke(100, 152) end)
rec('tower2', 90)
go('tower_back', 0, 112, 470, 0x00)
go('armory', 3, 232, 152, 0x01)
rec('armory', 60)
go('lasso', 5, 232, 152, 0x01)
rec('lasso', 40)
add(0, function() poke(260, 152) end)      -- task 13A.1: the Camera is centred on the Player, so x 260 puts the zapper (x 400) just outside the view (Camera 132, view to 387) and inside the Spawn_Margin, as x 300 did with the central third
rec('lasso2', 90)
go('lasso_back', 3, 16, 152, 0x02)
go('yard_back', 0, 24, 152, 0x02)
-- 3. the cap Room: seven placements, four live; two entries freed (a defeat only frees the entry) are filled again; leave and enter again
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(4))
add(2, function() pad_now = 0 end)
rec('cellar', 90)
add(0, function() wr8(sym('enemy_state') + 0, 0); wr8(sym('enemy_state') + 3, 0); info('freed_now', tostring(live())) end)
rec('cellar_freed', 60)
local door_n = 0
add(0, function() door_n = 0 end, function()           -- (part D3) the Door: up newly pressed while GROUNDED in front of it; without the lag an Enemy shot may knock the Player away, so put him back and press again
  if loaded(0)() then return true end
  door_n = door_n + 1
  if door_n % 8 == 1 then poke(106, 152); pad_now = 0 elseif door_n % 8 == 5 then pad_now = 0x08 end
  return false
end)
add(2, function() pad_now = 0 end)
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(4))
add(2, function() pad_now = 0 end)
rec('cellar2', 90)
add(0, function() counting = true end, function() return #passes >= 60 end)
add(0, function() counting = false; info('loop_cap', table.concat(passes, ',')); finish() end)
local idx, left, began_step = 1, nil, false
on_frame(function(f)
  if rd8('rl_index') == 4 and rd8('ph_state') ~= 6 and rd8('ph_health') < 20 then wr8('ph_health', 20) end     -- part D3: the cellar's shots no longer land at half speed (no lag), so the Player is kept alive for the route
  if f > 9000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began_step then left = s.wait; began_step = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began_step = false
end)
