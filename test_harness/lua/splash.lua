-- Task 30 part B2 (R62): splash damage in games/splash_world (test_splash.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- The three Enemies `dummy` (Patrol, speed 0, Health 9, the 8 x 24 hitbox of the sprite `post`) are the pool entries 0 to 2 (placements x 120, 130, 168 on the floor); they are sorted by x and moved by the script. The Player has the `launcher`:
-- damage 3, a straight bullet with a detonation of radius 1 (a square of 32 pixels centered on the bullet), splash_damage 2, hurts_player true. B fires to the right.
--   S1  Player at x 24, shoot at a (x 120): a takes 3 (direct), b 10 pixels behind it takes 2, c (48 pixels behind) 0; the Player is 90 pixels away: no damage.
--   S2  the three put at x 226, 232 and 200 against the right wall, the Player at x 100, 16 pixels up (the bullet passes over their heads, no direct hit): the impact on the wall (x 240) deals 2 to the two in the radius, 0 to the third.
--   S3  Player at x 214 (inside the radius of an impact on the wall), the Enemies away at x 40, 50, 60: Health 50 to 48, ph_inv above 0.
--   S4  at once a second shot from the same place (the knockback is cancelled by the script): no damage during the invulnerability frames.
local START, B = 0x10, 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function ent(k, e) return sym(k) + e end
local function get_x(e) return rd8(ent('enemy_xl', e)) + 256 * (rd8(ent('enemy_xyhi', e)) & 15) end
local function set_x(e, x)
  wr8(ent('enemy_xl', e), x & 255); wr8(ent('enemy_xf', e), 0)
  wr8(ent('enemy_xyhi', e), (rd8(ent('enemy_xyhi', e)) & 0xF0) | ((x >> 8) & 15))
end
local function px_set(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function idle(n) local g = 0; while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end end
local function bullets() local n = 0; for s = 0, 3 do if rd8(sym('proj_kind') + s) ~= 0 then n = n + 1 end end; return n end
local function hp(e) return rd8(ent('enemy_health', e)) end
local order = {}
local function line() return hp(order[1]) .. ' ' .. hp(order[2]) .. ' ' .. hp(order[3]) end
local function reset_enemies(xs)
  for i = 1, 3 do local e = order[i]; wr8(ent('enemy_health', e), 9); wr8(ent('enemy_state', e), rd8(ent('enemy_state', e)) & 0xE0 | (rd8(ent('enemy_state', e)) & 0x1F)); set_x(e, xs[i]) end
end
-- fire and wait until the bullet is gone (the detonation); returns the frames it took
local function shoot(hold_x)
  press(B, 1)
  local n = 0
  while bullets() == 0 and n < 5 do tick(); n = n + 1 end
  n = 0
  while bullets() > 0 and n < 200 do
    if hold_x then px_set(hold_x); wr8(sym('ph_vx'), 0); wr8(sym('ph_vx') + 1, 0) end
    tick(); n = n + 1
  end
  tick()
  return n
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5) do tick(); t = t + 1 end
  idle(10)
  local es = {}
  for e = 0, 3 do if rd8(ent('enemy_state', e)) ~= 0 then es[#es + 1] = e end end
  table.sort(es, function(a, b) return get_x(a) < get_x(b) end)
  for i = 1, 3 do order[i] = es[i] end
  info('entries', #es); info('start_x', get_x(order[1]) .. ' ' .. get_x(order[2]) .. ' ' .. get_x(order[3]))
  info('hp_start', line()); info('player_hp', rd8('ph_health')); info('main_weapon', rd8('wpn_main'))
  -- S1
  wr8('ph_health', 50)
  info('s1_frames', shoot(nil))
  info('s1', line()); info('s1_player', rd8('ph_health')); info('s1_inv', rd8('ph_inv'))
  idle(30)
  -- S2
  reset_enemies({ 226, 232, 200 })
  px_set(100); idle(20)
  wr8(sym('ph_y') + 1, rd8(sym('ph_y') + 1) - 16); wr8('ph_state', 1); wr8(sym('ph_vy'), 0); wr8(sym('ph_vy') + 1, 0)    -- 16 pixels up: the bullet flies above the heads (no direct hit)
  info('s2_frames', shoot(nil))
  info('s2', line()); info('s2_player', rd8('ph_health'))
  idle(30)
  -- S3
  reset_enemies({ 40, 50, 60 })
  px_set(214); idle(20)
  info('s3_frames', shoot(214))
  info('s3', line()); info('s3_player', rd8('ph_health')); info('s3_inv', rd8('ph_inv'))
  -- S4: the Player is put back, upright and still, and shoots again inside the invulnerability frames
  px_set(214); wr8('ph_state', 0); wr8(sym('ph_vx'), 0); wr8(sym('ph_vx') + 1, 0)
  wr8('wpn_since_shot', 255)
  local before = rd8('ph_health')
  info('s4_inv_before', rd8('ph_inv'))
  local f = shoot(214)
  info('s4_frames', f); info('s4_player_before', before); info('s4_player', rd8('ph_health')); info('s4_inv_after', rd8('ph_inv')); info('s4', line())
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
