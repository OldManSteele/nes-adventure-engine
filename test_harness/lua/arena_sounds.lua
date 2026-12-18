-- Engine fix list item 11: the sound effects of the arena. Every call of famistudio_sfx_play is recorded (effect index, frame): `sfx` = "index@frame;...". The steps press B with a Temporary_Weapon (rapid_fire, given by RAM writes) in the
-- yard (shot), put the Player in the armory and select the Lasso, press B in the lasso Room under a Grapple_Point (lasso hit), press B again where no point is near (lasso miss) and lower
-- ph_health by 1 (hurt), then drops the Temporary_Weapon by RAM writes and presses B (swing of the Main_Weapon, the thin melee blade); each step is followed by `m_<name>` = the number of calls so far. Used by test_arena_sounds.py (the constants LASSO_SEL, GRAPPLING and RAPID_ROW are prepended).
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

local calls = {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local function mark(name) info('m_' .. name, #calls) end
add(30, function() poke(96, 152); wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 30); mark('start') end)
add(0, function() pad_now = 0x40 end)                 -- rapid_fire, B
add(3, function() pad_now = 0; mark('shot') end)
add(20, function() end)
-- the hurt sound (task 13.4 part D1): a real hit. Through the yard's Door into the cellar, the Player is put on an Enemy (contact damage, the SOUND_EVENT hook of physics.s), then back out through the Door.
local function enemy_pos()
  for i = 0, 3 do
    if rd8(sym('enemy_state') + i) ~= 0 then
      local hi = rd8(sym('enemy_xyhi') + i)
      return rd8(sym('enemy_xl') + i) + (hi & 15) * 256, rd8(sym('enemy_yl') + i) + (hi >> 4) * 256
    end
  end
end
local nin = 0
add(0, function() pad_now = 0 end, function()                       -- enter: the Door of the yard (as arena_fight.lua)
  nin = nin + 1
  if nin % 8 == 1 then poke(186, 152); pad_now = 0 elseif nin % 8 == 5 then pad_now = 0x08 end
  return rd8('rl_index') == 4 and rd8('tf_mode') == 0
end)
add(30, function() pad_now = 0; mark('before_hurt') end)
local hp0
add(0, function() hp0 = rd8('ph_health') end, function()           -- contact: until Health drops (an Enemy is live in the cellar)
  local x, y = enemy_pos()
  if x then poke(x, y); wr8('ph_inv', 0) end
  return rd8('ph_health') < hp0
end)
add(0, function() mark('hurt') end)
local nout = 0
add(0, function() wr8('ph_health', 255) end, function()           -- leave: the Door of the cellar
  nout = nout + 1
  for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end
  if nout % 8 == 1 then poke(106, 152); pad_now = 0 elseif nout % 8 == 5 then pad_now = 0x08 end
  return rd8('rl_index') == 0 and rd8('tf_mode') == 0
end)
add(10, function() pad_now = 0; poke(96, 152) end)
go('armory', 3, 232, 152, 0x01)
add(0, function() poke(152 - 6, 152) end)
add(8, function() pad_now = 0x20 end)
add(2, function() pad_now = 0 end)
go('lasso', 5, 232, 152, 0x01)
add(0, function() poke(104, 152); pad_now = 0x01 end)
add(3, function() pad_now = 0 end)
add(4, function() mark('before_hit'); pad_now = 0x40 end)
add(2, function() pad_now = 0; mark('hit') end)
add(0, function() end, function() return rd8('ph_state') ~= GRAPPLING end)
local freed = 0
local function free_pool(n)                              -- the lasso Room's Enemies would hurt the Player (a second sound); the pool is freed every frame for n frames
  freed = 0
  add(0, function() end, function() for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end; freed = freed + 1; return freed >= n end)
end
add(0, function() poke(400, 152) end)                    -- far from every Grapple_Point
free_pool(40)
add(0, function() mark('before_miss'); pad_now = 0x40 end)
add(2, function() pad_now = 0; mark('miss') end)
free_pool(20)
add(0, function() mark('hurt_done') end)
add(0, function() wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0); wr8('wpn_sel', 0); wr8('wpn_since_shot', 255) end)
free_pool(80)                                            -- past the invincibility frames
add(0, function() mark('before_swing'); pad_now = 0x40 end)
add(2, function() pad_now = 0; mark('swing') end)
free_pool(4)
add(0, function() info('sfx', table.concat(calls, ';')); finish() end)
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
