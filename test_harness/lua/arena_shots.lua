-- Task 10.7 fix pass H1: the shots of the arena ROM are drawn and a forward shot of rapid_fire (a Temporary_Weapon given by RAM writes: the Main_Weapon is melee) hits a floor Enemy. Controller input only, except the Player's position for the Room changes
-- (as arena_cycles.lua). Route: the yard (the walker at x 170, walking left, the Player at the start x 96): RIGHT 2 frames, then B (rapid_fire, forward); every frame from the press
-- until frame + 50 a `y_<n>` line: proj_kind 0, its centre x and y (pixels), cam_x, vcam_y, the yard walker's pool entry (state, health), rl_index, then every OAM entry of 6 to 39 (the OAM builder's
-- entries after the Player's, task 13.3 part F1) as y/tile/attr/x.
-- Then the cellar (Door) until an Enemy projectile is live: `e_<n>` lines for 30 frames, the live Enemy slots 4 to 7 (kind, centre x, y), the flicker counter and the OAM entries 6 to 39.
-- Then the tower (a Full_Jump from plank D) and back to the yard by the bottom Doorway (the Camera of the tower was not 0), and the same shot again: `t_<n>` lines.
-- Used by test_arena_shots.py (RAPID_ROW is prepended).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function oam(n, k) return emu.read(sym('oam_buf') + n * 4 + k, CPUMEM) end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function pcoord(name, i) return (rd8(sym(name .. 'lo') + i) | (rd8(sym(name .. 'hi') + i) << 8)) // 16 end
local function entries()
  local t = {}
  for k = 6, 39 do t[#t + 1] = oam(k, 0) .. '/' .. oam(k, 1) .. '/' .. oam(k, 2) .. '/' .. oam(k, 3) end
  return table.concat(t, ' ')
end
local function shot_line(tag, n)
  info(tag .. '_' .. n, table.concat({ rd8(sym('proj_kind')), pcoord('proj_x', 0), pcoord('proj_y', 0), rd16('cam_x'), rd16('vcam_y'),
    rd8(sym('enemy_state')), rd8(sym('enemy_health')), rd8('rl_index') }, ',') .. ';' .. entries())
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)
  add(0, function() poke(x, y); pad_now = 0 end)
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
local function fire_right(tag)
  add(0, function() wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 30) end)
  add(0, function() pad_now = 0x01 end)
  add(2, function() pad_now = 0 end)
  add(1, function() pad_now = 0x40 end)
  local n = 0
  add(0, function() end, function()
    if n == 1 then pad_now = 0 end
    shot_line(tag, n)
    n = n + 1
    return n > 50
  end)
end
add(20, function() end, loaded(0))
add(1, function() info('start', rd16(sym('ph_x') + 1) .. ',' .. rd16(sym('ph_y') + 1) .. ',' .. rd8('ph_flags') .. ',' .. rd8(sym('enemy_xl')) .. ',' .. rd8(sym('enemy_yl'))) end)
fire_right('y')
-- the cellar: wait for an Enemy projectile, then 30 frames of the Enemy shots
go(4, 186, 152, 0x08)
add(0, function() wr8('ph_health', 50) end)
add(0, function() end, function()
  wr8('ph_health', 50)
  for i = 4, 7 do if rd8(sym('proj_kind') + i) ~= 0 then return true end end
  return false
end)
local m = 0
add(0, function() end, function()
  wr8('ph_health', 50)
  local t = {}
  for i = 4, 7 do t[#t + 1] = rd8(sym('proj_kind') + i) .. ',' .. pcoord('proj_x', i) .. ',' .. pcoord('proj_y', i) end
  info('e_' .. m, rd16('cam_x') .. ',' .. rd16('vcam_y') .. ',' .. rd8('oam_flicker') .. ';' .. table.concat(t, ';') .. ';' .. entries())
  m = m + 1
  return m >= 30
end)
add(0, function() poke(106, 152); pad_now = 0 end)
add(6, function() pad_now = 0x08 end, loaded(0))           -- the cellar's Door -> yard
add(2, function() pad_now = 0 end)
go(2, 112, 24, 0x80)                                         -- a Full_Jump from plank D into the hole at column 7 -> tower
add(10, function() info('tower_cam', rd16('rl_cam') .. ',' .. rd16('vcam_y')) end)
go(0, 112, 470, 0x00)                                        -- tower bottom -> yard
add(60, function() poke(60, 152) end)                      -- item 14 of task 10.8a: the walker (x 170) has walked to about x 125 by now; the shot has to stay live for 3 frames
add(10, function() end)
fire_right('t')
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
