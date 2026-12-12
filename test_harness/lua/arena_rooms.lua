-- Task 10.7 part E1: the Rooms of the arena ROM. A sequence of steps over frames: the Player is put next to a Doorway or the Door (RAM write of ph_x, ph_y) and walks (or presses up for the Door)
-- into it; each step waits for the Room load to finish (rl_index changed, tf_mode 0) and writes `r_<name>` = Room index, ph_x, ph_y. In the lasso Room the Lasso is selected (collected in the armory, which grants its Ability, and SELECT) and B pulls the Player to two Grapple_Points in turn: `g_<name>` = ph_state, ph_x, ph_y. LASSO_SEL (the wpn_sel of the lasso) and GRAPPLING (the ph_state)
-- are prepended by test_arena_rooms.py. Part E2: the Enemies of the Rooms are cleared in the cellar before the Door back. Used by test_arena_rooms.py.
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
local function pos() return rd16(sym('ph_x') + 1) .. ',' .. rd16(sym('ph_y') + 1) end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
-- put the Player at (x, y), hold `pad`, wait for the Room `room`, release, record
local function go(name, room, x, y, pad)
  add(0, function() poke(x, y); pad_now = pad end, loaded(room))
  add(8, function() pad_now = 0; info('r_' .. name, rd8('rl_index') .. ',' .. pos()) end)
end
add(30, function() info('r_start', rd8('rl_index') .. ',' .. pos()) end)
go('armory', 3, 232, 152, 0x01)                       -- yard east -> armory west (Transition_Scroll)
add(0, function() poke(152 - 6, 152) end)        -- the lasso pickup: it grants Ability 4 (decision 24)
add(8, function() pad_now = 0x20 end)                -- SELECT: the only held Special_Item is the Lasso
add(2, function() pad_now = 0; info('lasso_sel', rd8('wpn_sel') .. ',' .. rd8('pk_mask') .. ',' .. rd16('ability_mask')) end)
go('lasso', 5, 232, 152, 0x01)                        -- armory east -> lasso west (Fade_Transition, Area_Intro)
add(0, function() poke(104, 152); pad_now = 0x01 end)   -- engine fix list item 7: under the left end of L1 (to_ledge, x 112), facing right
add(3, function() pad_now = 0 end)
add(4, function() info('g_before', rd8('ph_state') .. ',' .. pos()); pad_now = 0x40 end)   -- B
add(2, function() pad_now = 0; info('g_press', rd8('ph_state') .. ',' .. pos()) end)
add(0, function() end, function() return rd8('ph_state') ~= GRAPPLING end)
add(4, function() info('g_ledge', rd8('ph_state') .. ',' .. pos()); poke(144, 104); pad_now = 0x01 end)   -- the right end of L1: the hitbox centre (152) 8 px from to_flare (160, 80)
add(2, function() pad_now = 0 end)
add(4, function() info('g_l1_end', rd8('ph_state') .. ',' .. pos()); pad_now = 0x40 end)
add(2, function() pad_now = 0; info('g_press2', rd8('ph_state') .. ',' .. pos()) end)
add(0, function() end, function() return rd8('ph_state') ~= GRAPPLING end)
add(4, function() info('g_flare_plank', rd8('ph_state') .. ',' .. pos()); pad_now = 0x01 end)   -- walk right over the flare
add(20, function() pad_now = 0; info('flare', rd8('pk_mask')); pad_now = 0x20 end)
add(2, function() pad_now = 0; info('flare_sel', rd16('ability_mask') .. ',' .. rd8('wpn_sel')) end)      -- the flare grants Torch (6); SELECT from the Lasso reaches it
go('lasso_back', 3, 16, 152, 0x02)                    -- lasso west -> armory east
go('yard_back', 0, 24, 152, 0x02)                     -- armory west -> yard east
go('range', 1, 24, 152, 0x02)                         -- yard west -> range east
go('range_back', 0, 736, 152, 0x01)                   -- range east -> yard west
add(0, function() poke(112, 24); pad_now = 0 end)       -- fix pass H1: the yard walker (then at x 32, x 170 since item 14 of task 10.8a) met the Player at the range Doorway (x 16); stand on plank D first
add(30, function() end)
go('tower', 2, 112, 24, 0x80)                        -- yard up: a Full_Jump from plank D (row 3) into the hole at column 7 -> tower down
go('tower_back', 0, 112, 470, 0x00)                   -- tower down -> yard up
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(4))     -- the Door: up in front of it -> cellar
add(8, function() pad_now = 0; info('r_cellar', rd8('rl_index') .. ',' .. pos()) end)
-- the cellar holds Enemies since part E2 (they hurt the Player; this test is about the Door): the pool is freed every frame for 70 frames, as long as the Player's invincibility (physics.yaml)
local freed_for = 0
add(0, function() end, function()
  for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end
  freed_for = freed_for + 1
  return freed_for >= 70
end)
add(0, function() poke(106, 152); pad_now = 0x08 end, loaded(0))     -- the cellar's Door: up -> yard
add(8, function() pad_now = 0; info('r_cellar_back', rd8('rl_index') .. ',' .. pos()); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 6000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
