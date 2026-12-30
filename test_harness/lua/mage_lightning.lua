-- Spell 4: the lightning strike of games/mage (test_mage_lightning.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START (New Game), settle in Room `start`, SELECT to the lightning strike (wpn_sel 3: the mage starts with every spell), the walker is moved to x 200 by the test copy (it is in play from the start), then casts at the walker:
-- far (120 pixels from it: outside the square), near on its left facing right (30 pixels), near on its right facing left (30 pixels, the area is centered on the mage, not in front of him), and once more near
-- to see the stun restart. Per cast: the walker's lifecycle state (bits 7 to 5 of enemy_state: 2 spawning... 3 active is $40 >> 5 = 2, stunned $60 >> 5 = 3), its health, the frames it stays stunned, the mana spent.
local START, LEFT, RIGHT, B, SELECT = 0x10, 0x02, 0x01, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function settle(n)
  local g = 0
  while g < (n or 10) do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function walker()                                   -- the pool slot of the walker: the Enemy left of x 420 (not the lava fireball at x 440)
  for e = 0, 3 do
    if rd8(sym('enemy_state') + e) ~= 0 then
      local x = rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15)
      if x < 420 then return e, x end
    end
  end
  return nil, -1
end
local function lc(e) return rd8(sym('enemy_state') + e) >> 5 end
local function cast(tag, dx, face, span)
  local g = 0
  while g < 10 or rd8('ph_inv') ~= 0 or rd8('wpn_since_shot') < 40 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end    -- a hurt or invincible mage first recovers (the walker walks into him after a stun); the last shot is 40 frames old
  local e, ex = walker()
  wr8(sym('enemy_xl') + e, 280 & 255)                     -- 2026-12: the walker is put back at x 280 for each cast, so that a Patrol that walked to a wall still has room on both sides
  wr8(sym('enemy_xyhi') + e, (rd8(sym('enemy_xyhi') + e) & 0xF0) | (280 >> 8))
  ex = 280
  put_x(ex - dx)                                          -- dx > 0: the Player left of the walker; dx < 0: right of it
  if face then press(face, 1) end
  local m0, h0 = rd8('wpn_mana'), rd8(sym('enemy_health') + e)
  press(B, 1)
  local stunned, first, hit_max, first_hit = 0, -1, 0, -1
  local xmin, xmax = 99999, -1
  for f = 1, span or 140 do
    tick()
    if f == 1 then first_hit = rd8(sym('enemy_hit') + e) end
    if lc(e) == 3 then
      stunned = stunned + 1; if first < 0 then first = f end; local h = rd8(sym('enemy_hit') + e); if h > hit_max then hit_max = h end
      local x = rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15)
      if x < xmin then xmin = x end; if x > xmax then xmax = x end
    end
  end
  info(tag .. 'x_moved', xmax >= 0 and (xmax - xmin) or -1)
  info(tag .. 'stunned_frames', stunned); info(tag .. 'first', first); info(tag .. 'hit_max', hit_max); info(tag .. 'first_hit', first_hit)
  info(tag .. 'mana_spent', m0 - rd8('wpn_mana')); info(tag .. 'health_change', h0 - rd8(sym('enemy_health') + e))
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  for _ = 1, 3 do press(SELECT, 2); wait(8) end
  info('sel', rd8('wpn_sel'))
  wait(30)
  local e = walker()
  info('walker_found', e and 1 or 0)
  if not e then return end
  cast('far_', 120, nil)
  wait(30)
  cast('near_', 30, nil)
  wait(30)
  cast('behind_', -30, LEFT)                              -- the Player faces left, the walker is on his right
  wait(30)
  cast('restart1_', 30, nil, 40)                           -- 40 frames after a strike: about 49 frames of the stun left
  cast('restart2_', 30, nil, 140)                          -- a second strike: the stun starts again at 89 (not extended to 139)
  -- the lava fireball (x 440, invulnerable): wait until it is out of the lava (not hidden), stand 24 pixels left of it and cast; it must go on rising and falling, never stunned
  put_x(340)                                              -- past the bricks (x 288 to 319); walking towards the pit scrolls the Camera, and the spawn scan places the fireball
  settle(10)
  pad_now = RIGHT
  local w = 0
  while px() < 396 and w < 200 do tick(); w = w + 1 end
  pad_now = 0
  settle(10)
  local fb = nil
  for k = 0, 3 do
    if rd8(sym('enemy_state') + k) ~= 0 and rd8(sym('enemy_xl') + k) + 256 * (rd8(sym('enemy_xyhi') + k) & 15) >= 420 then fb = k end
  end
  info('fb_found', fb and 1 or 0)
  if not fb then return end
  local t = 0
  while (rd8(sym('enemy_flags') + fb) & 0x40) == 0 and t < 400 do tick(); t = t + 1 end      -- 2026-12: first back in the pit (hidden), so that the wait below sees the start of a jump
  t = 0
  while (rd8(sym('enemy_flags') + fb) & 0x40) ~= 0 and t < 400 do tick(); t = t + 1 end
  wait(6)
  put_x(440 - 36)                                         -- 2026-12: the fireball's pit is bottomless: the mage stands on its edge (hitbox x 407 to 416), 36 pixels left of it
  local y0 = rd8(sym('enemy_yl') + fb)
  info('fb_dy', (rd8(sym('ph_y') + 1) + rd8('ph_hby') + (rd8('ph_hbh') >> 1)) - y0)     -- the mage's center y less the fireball's origin y at the cast
  info('fb_dx', rd8(sym('enemy_xl') + fb) + 256 * (rd8(sym('enemy_xyhi') + fb) & 15) - (px() + rd8('ph_hbx') + (rd8('ph_hbw') >> 1)))
  press(B, 1)
  local fb_stunned, fb_marked, ys = 0, 0, {}
  for f = 1, 30 do
    tick()
    if lc(fb) == 3 then fb_stunned = fb_stunned + 1 end
    if rd8(sym('enemy_timer') + fb) == 255 then fb_marked = fb_marked + 1 end
    ys[rd8(sym('enemy_yl') + fb)] = true
  end
  local ny = 0; for _ in pairs(ys) do ny = ny + 1 end
  info('fb_stunned', fb_stunned); info('fb_marked', fb_marked); info('fb_y_values', ny)
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 3000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
