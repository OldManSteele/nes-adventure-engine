-- Pause of the arena ROM (test_arena_pause.py): while the game is paused the Enemies do not move, the music keeps playing.
-- The four Enemies are set by RAM writes in the armory; `moving` is the position sum after 20 frames of play, `held` the sums at the start and the end of 60 paused frames, `after` the sum 20 frames after the resume.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function oam(n, k) return emu.read(sym('oam_buf') + n * 4 + k, CPUMEM) end
local function poke_player(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function enemy(i, def, x, y, flags)             -- a live (active) Enemy: Lifecycle_State 2 in the upper 3 bits
  local function w(name, v) wr8(sym(name) + i, v) end
  w('enemy_def', def); w('enemy_state', 0x40); w('enemy_timer', 0); w('enemy_xf', 0); w('enemy_xl', x & 255)
  w('enemy_xyhi', ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); w('enemy_yf', 0); w('enemy_yl', y & 255)
  w('enemy_vyl', 0); w('enemy_vyh', 0); w('enemy_health', 3); w('enemy_flags', flags); w('enemy_place', 0); w('enemy_hit', 0)
  w('enemy_aphase', 0); w('enemy_atimer', 0)
  for k = 0, 7 do wr8(sym('enemy_astate') + i * 8 + k, 0) end
end
local function free_all() for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end end
local function snap(name)
  local t = {}
  for i = 0, 15 do
    local e = ''
    if i < 4 then
      local function r(n) return rd8(sym(n) + i) end
      e = table.concat({ r('enemy_state'), r('enemy_xl'), r('enemy_xyhi'), r('enemy_yl'), r('enemy_flags'), r('enemy_def') }, ',')
    end
    t[#t + 1] = e .. '|' .. table.concat({ oam(24 + i, 0), oam(24 + i, 3), oam(24 + i, 1), oam(24 + i, 2) }, ',')
  end
  info('snap_' .. name, table.concat(t, ';'))
  info('cam_' .. name, rd16('rl_cam') .. ',' .. rd8('rl_type'))
end

local function sum()
  local t = 0
  for i = 0, 3 do t = t + rd8(sym('enemy_xl') + i) + 256 * rd8(sym('enemy_xyhi') + i) + 1000 * rd8(sym('enemy_yl') + i) end
  return t
end
local offset, placed, base = nil, nil, nil
local cam_last = -1
on_frame(function(f0)
  if not offset then
    if f0 == 10 then poke_player(232, 152); pad_now = 0x01 end
    if f0 > 10 and rd8('rl_index') == 3 and rd8('tf_mode') == 0 then offset = f0 - 19; pad_now = 0 end
    if f0 > 600 then expect_true('the armory was reached', false, tostring(rd8('rl_index'))); finish(); return true end
    return
  end
  local f = f0 - offset
  local cam_now = rd16('rl_cam')
  if f >= 34 and not placed and cam_now == cam_last then
    placed = f
    poke_player(200, 152)
    for i = 0, 3 do enemy(i, i % 2, cam_now + 20 + 40 * i, 40, i % 2) end
    base = sum()
  end
  cam_last = cam_now
  if not placed then return end
  local g = f - placed
  if g == 8 then info('moving', base .. ',' .. sum()); end
  if g == 10 then pad_now = 0x10 end
  if g == 12 then pad_now = 0 end
  if g == 20 then info('paused_flag', rd8('ph_paused')); info('held_start', sum()) end
  if g == 80 then info('held_end', sum()); pad_now = 0x10 end
  if g == 82 then pad_now = 0 end
  if g == 84 then info('resumed_flag', rd8('ph_paused')); info('resume_sum', sum()) end
  if g == 94 then info('after', sum()); finish(); return true end
  if f > 400 then finish(); return true end
end)
