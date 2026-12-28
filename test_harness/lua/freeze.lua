-- Task 29.2 part B (R60): freezing in games/freeze_world (test_freeze.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- The pool entries are found by the Enemy definition (sorted names: 0 fireball {seconds 2, frozen_palette 2}, 1 fireball_slow {freeze: {}}, 2 patrol (no freeze entry)).
-- A Fireball is made to fly (hidden flag off, phase 1, placement y 230 so that it does not land, velocity 0) and held at one point in the path of a bullet of the Player at x 70 until the freeze flag shows
-- (EF_FROZEN = $80 of enemy_flags); then its record is "flag:y:timer:hp:palette2count" for every frame (timer = enemy_frz_lo + 256 * enemy_frz_hi, palette2count = the OAM entries 6 to 63 on the screen
-- whose attribute palette is 2, that is the Sprites of anything but the Player drawn with the frozen_palette of `fireball`).
--   S1 fireball: freeze by frost_gun; one frame later it is moved onto the Player (no contact damage while frozen); thaw; it falls, lands (y 230), hides, waits and starts again.
--   S2 fireball: frozen, hit again after 60 frames: the time starts again.
--   S3 fireball_slow (no frozen_palette, default 10 seconds): 600 frames frozen.
--   S4 patrol: a frost_gun bullet does its damage (Health 4 to 2) and no freeze.
--   S5 fireball with the pistol (wpn_main 1, no `freezes`): not frozen.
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
local function ent(k, e) return sym(k) + e end
local function get_y(e) return rd8(ent('enemy_yl', e)) + 256 * (rd8(ent('enemy_xyhi', e)) >> 4) end
local function get_x(e) return rd8(ent('enemy_xl', e)) + 256 * (rd8(ent('enemy_xyhi', e)) & 15) end
local function set_pos(e, x, y)
  wr8(ent('enemy_xl', e), x & 255); wr8(ent('enemy_xf', e), 0); wr8(ent('enemy_yl', e), y & 255); wr8(ent('enemy_yf', e), 0)
  wr8(ent('enemy_xyhi', e), (((y >> 8) & 15) << 4) | ((x >> 8) & 15))
end
local function flags(e) return rd8(ent('enemy_flags', e)) end
local function frz(e) return rd8(ent('enemy_frz_lo', e)) + 256 * rd8(ent('enemy_frz_hi', e)) end
local function astate(e, k) return rd8(sym('enemy_astate') + e * 8 + k) end
local function set_astate(e, k, v) wr8(sym('enemy_astate') + e * 8 + k, v) end
local function pal_count(p)
  local n = 0
  for k = 6, 63 do
    local a = sym('oam_buf') + k * 4
    if emu.read(a, CPUMEM) < 0xEF and (emu.read(a + 2, CPUMEM) & 3) == p then n = n + 1 end
  end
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
local function make_flying(e)
  wr8(ent('enemy_flags', e), flags(e) & 0x3F)                           -- not hidden, not frozen
  set_astate(e, 4, 1); set_astate(e, 0, 230); set_astate(e, 1, 0)
  wr8(ent('enemy_vyl', e), 0); wr8(ent('enemy_vyh', e), 0)
end
local function fire_ready() px_set(70); pad_now = RIGHT; wait(2); pad_now = 0; idle(20) end
-- fire and hold Enemy e in the path of the bullet until it is frozen (answer true) or the bullet is gone (false); the position held is returned too
local function shoot_and_hold(e, is_fireball)
  fire_ready()
  if is_fireball then make_flying(e) end
  press(B, 1)
  local s, bx, by
  for _ = 1, 4 do tick(); s, bx, by = bullet(); if s then break end end
  if not s then return false, 0, 0 end
  local hx, hy = bx + 20, by - 4
  for _ = 1, 60 do
    set_pos(e, hx, hy)
    tick()
    if flags(e) & 0x80 ~= 0 then return true, hx, hy end
    if not bullet() then return false, hx, hy end
  end
  return false, hx, hy
end
local function sample(e) return ((flags(e) & 0x80 ~= 0) and 1 or 0) .. ':' .. get_y(e) .. ':' .. frz(e) .. ':' .. rd8('ph_health') .. ':' .. pal_count(2) end
local function record(e, n, out) for _ = 1, n do tick(); out[#out + 1] = sample(e) end end
local function find(def)
  for e = 0, 3 do if rd8(ent('enemy_def', e)) == def and rd8(ent('enemy_state', e)) ~= 0 then return e end end
  return -1
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5) do tick(); t = t + 1 end
  idle(10)
  local e0, e1, e2 = find(0), find(1), find(2)
  info('entries', e0 .. ' ' .. e1 .. ' ' .. e2)
  info('hp_start', rd8('ph_health')); info('main_weapon', rd8('wpn_main'))
  info('freezable_flags_at_start', flags(e0) .. ' ' .. flags(e1) .. ' ' .. flags(e2))
  -- S1
  wr8('ph_health', 50)
  local frozen, hx, hy = shoot_and_hold(e0, true)
  info('s1_frozen', frozen and 1 or 0)
  info('s1_health', rd8(ent('enemy_health', e0))); info('s1_state', rd8(ent('enemy_state', e0))); info('s1_bullet_gone', bullet() and 0 or 1)
  local rec = { sample(e0) }
  record(e0, 1, rec)
  local px, py = rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2), rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2)
  set_pos(e0, px + 4, py + 8)                                           -- onto the Player: a frozen Enemy does no contact damage
  info('s1_player', px .. ' ' .. py)
  record(e0, 140, rec)
  info('s1_rec', table.concat(rec, ' '))
  t = 0
  while not (flags(e0) & 0x40 ~= 0) and t < 400 do tick(); t = t + 1 end
  info('s1_landed_y', get_y(e0)); info('s1_hidden', flags(e0) & 0x40); info('s1_phase', astate(e0, 4)); info('s1_wait', astate(e0, 2) + 256 * astate(e0, 3)); info('s1_land_ticks', t)
  t = 0
  while flags(e0) & 0x40 ~= 0 and t < 300 do tick(); t = t + 1 end
  info('s1_restart_phase', astate(e0, 4)); info('s1_restart_ticks', t)
  wr8('ph_health', 50)
  -- S2: frozen, hit again after 60 frames
  frozen, hx, hy = shoot_and_hold(e0, true)
  info('s2_frozen', frozen and 1 or 0)
  rec = { sample(e0) }
  record(e0, 59, rec)
  press(B, 1)
  record(e0, 250, rec)
  info('s2_rec', table.concat(rec, ' '))
  -- S3: the default time, own palette
  wr8('ph_health', 50)
  frozen, hx, hy = shoot_and_hold(e1, true)
  info('s3_frozen', frozen and 1 or 0)
  rec = { sample(e1) }
  record(e1, 610, rec)
  info('s3_rec', table.concat(rec, ' '))
  -- S4: the Patrol
  wait(30)
  info('s4_health_before', rd8(ent('enemy_health', e2)))
  frozen, hx, hy = shoot_and_hold(e2, false)
  wait(3)
  info('s4_frozen', frozen and 1 or 0); info('s4_flags', flags(e2)); info('s4_health_after', rd8(ent('enemy_health', e2))); info('s4_state', rd8(ent('enemy_state', e2)) >> 5)
  info('s4_bullet_gone', bullet() and 0 or 1)
  -- S5: the pistol does not freeze
  wait(30)
  wr8('wpn_main', 1)
  wr8('ph_health', 50)
  frozen, hx, hy = shoot_and_hold(e0, true)
  wait(3)
  info('s5_frozen', frozen and 1 or 0); info('s5_flags', flags(e0) & 0x80); info('s5_health', rd8(ent('enemy_health', e0))); info('s5_bullet_gone', bullet() and 0 or 1)
  info('s5_timer', frz(e0))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 9000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
