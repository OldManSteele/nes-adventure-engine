-- Task 29.2 (R61): the Fireball of games/fireball_world (test_fireball.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Part A: title, START, the Player stands still at x 24; 560 frames of the Fireball (pool entry 0) are recorded as "hidden:y:phase:oam" (hidden = EF_HIDDEN of enemy_flags, y = the 12 bit y, phase = Archetype_State byte 4,
-- oam = the number of OAM entries 6 to 63 that are on the screen, that is the Sprites of anything but the Player) and the Player's Health and invincibility every frame.
-- Part C: the Fireball is moved onto the Player (x 28) while it waits: the Health must stay; its wait counter is set to 1, it starts and its contact damage is taken.
-- Part B: the Player at x 70 fires the pistol; (B1) a waiting Fireball moved into the path of the bullet does not stop it, (B2) a flying one, held in the path, takes the bullet (the bullet is gone after a few frames) and does not lose Health.
local START, RIGHT, B = 0x10, 0x01, 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function fb_y() return rd8('enemy_yl') + 256 * (rd8('enemy_xyhi') >> 4) end
local function fb_x() return rd8('enemy_xl') + 256 * (rd8('enemy_xyhi') & 15) end
local function set_y(y) wr8('enemy_yl', y & 255); wr8('enemy_yf', 0); wr8('enemy_xyhi', (rd8('enemy_xyhi') & 15) | ((y >> 8) << 4)) end
local function set_x(x) wr8('enemy_xl', x & 255); wr8('enemy_xf', 0); wr8('enemy_xyhi', (rd8('enemy_xyhi') & 0xF0) | ((x >> 8) & 15)) end
local function astate(k) return rd8(sym('enemy_astate') + k) end
local function set_astate(k, v) wr8(sym('enemy_astate') + k, v) end
local function oam_on_screen()
  local n = 0
  for k = 6, 63 do if emu.read(sym('oam_buf') + k * 4, CPUMEM) < 0xEF then n = n + 1 end end
  return n
end
local function px_set(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function idle(n) local g = 0; while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end end
local function bullet()                                                  -- slot, x, y in pixels of the first live Player projectile
  for s = 0, 3 do
    if rd8(sym('proj_kind') + s) ~= 0 then
      return s, (rd8(sym('proj_xlo') + s) + 256 * rd8(sym('proj_xhi') + s)) // 16, (rd8(sym('proj_ylo') + s) + 256 * rd8(sym('proj_yhi') + s)) // 16
    end
  end
  return nil
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5) do tick(); t = t + 1 end
  idle(10)
  info('hp_start', rd8('ph_health')); info('state0', rd8('enemy_state')); info('place_y', fb_y()); info('place_x', fb_x())
  local rec, hp = {}, {}
  for _ = 1, 560 do
    tick()
    rec[#rec + 1] = (rd8('enemy_flags') & 0x40 ~= 0 and 1 or 0) .. ':' .. fb_y() .. ':' .. astate(4) .. ':' .. oam_on_screen()
    hp[#hp + 1] = rd8('ph_health')
  end
  info('rec', table.concat(rec, ' ')); info('hp_rec', table.concat(hp, ' '))
  info('health_fb', rd8('enemy_health')); info('state_fb', rd8('enemy_state'))
  -- Part C: wait until it is hidden and waiting, put it onto the Player
  wr8('ph_health', 50)
  t = 0
  while not (rd8('enemy_flags') & 0x40 ~= 0 and astate(4) == 0 and t > 600) do tick(); t = t + 1; if t > 800 then break end end
  set_astate(2, 255); set_astate(3, 1)                                   -- 511 frames of wait left
  set_x(28); set_y(160)
  wait(2)
  local hp0 = rd8('ph_health')
  wait(120)
  info('c_hp_hidden_before', hp0); info('c_hp_hidden_after', rd8('ph_health')); info('c_hidden_flag', rd8('enemy_flags') & 0x40)
  set_astate(2, 1); set_astate(3, 0)                                     -- it starts on the next frame
  wait(3)
  info('c_hidden_after_launch', rd8('enemy_flags') & 0x40); info('c_hp_hit', rd8('ph_health')); info('c_phase', astate(4))
  wait(120)
  -- Part B: the Player at x 70 faces right and fires
  wr8('ph_health', 50)
  local function fire_ready()
    px_set(70); pad_now = RIGHT; wait(2); pad_now = 0; idle(20)
  end
  fire_ready()
  -- B1: a waiting Fireball in the path of the bullet
  t = 0
  while not (rd8('enemy_flags') & 0x40 ~= 0 and astate(4) == 0) do tick(); t = t + 1; if t > 900 then break end end
  set_astate(2, 255); set_astate(3, 1)
  press(B, 1)
  local s, bx, by
  for _ = 1, 4 do tick(); s, bx, by = bullet(); if s then break end end
  info('b1_found', s and 1 or 0)
  if s then
    set_x(bx + 20); set_y(by - 4)
    local alive = 0
    for _ = 1, 100 do tick(); if bullet() then alive = alive + 1 end end
    info('b1_alive', alive); info('b1_health', rd8('enemy_health')); info('b1_state', rd8('enemy_state'))
  end
  wait(30)
  -- B2: a flying Fireball in the path (placement y low so that it does not land at once)
  fire_ready()
  press(B, 1)
  for _ = 1, 4 do tick(); s, bx, by = bullet(); if s then break end end
  info('b2_found', s and 1 or 0)
  if s then
    wr8('enemy_flags', rd8('enemy_flags') & 0xBF); set_astate(4, 1); set_astate(0, 230); set_astate(1, 0)
    wr8('enemy_vyl', 0); wr8('enemy_vyh', 0)
    set_x(bx + 20); set_y(by - 4)
    local alive, hits = 0, 0
    for _ = 1, 100 do tick(); if bullet() then alive = alive + 1 end; if alive > 0 then set_y(by - 4); set_x(bx + 20) end; if rd8('enemy_health') ~= 1 then hits = hits + 1 end end
    info('b2_alive', alive); info('b2_health', rd8('enemy_health')); info('b2_damaged_frames', hits); info('b2_state', rd8('enemy_state'))
  end
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 4000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
