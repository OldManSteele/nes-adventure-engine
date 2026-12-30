-- The frost bolt on the goblin (test_mage_freeze_goblin.py, 2026-12). Title, START (New Game), settle in Room `start`, SELECT once to the frost bolt (wpn_sel 1; the mage starts with every spell).
-- The test copy has the walker at x 200. The mage is put 60 pixels left of it, faces right and casts: the first hit freezes the goblin (no damage). For 60 frames the lua records its x and the step of its
-- Animation (byte 1 of its 3 bytes of Animation state, ob_eanim + 3 x entry). Then a second cast while it is frozen: the hit deals the damage. Every value goes out with info(key, value).
local START, RIGHT, B, SELECT = 0x10, 0x01, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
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
local function ex(e) return rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15) end
local function frozen(e) return rd8(sym('enemy_flags') + e) & 0x80 ~= 0 end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  press(SELECT, 2); wait(8)
  info('sel', rd8('wpn_sel'))
  wait(20)
  local e, x = walker()
  info('walker_found', e and 1 or 0)
  if not e then return end
  put_x(x - 60)
  press(RIGHT, 1)
  info('health_before', rd8(sym('enemy_health') + e))
  press(B, 1)
  t = 0
  while not frozen(e) and t < 40 do tick(); t = t + 1 end
  info('frozen_1', frozen(e) and 1 or 0)
  info('health_after_1', rd8(sym('enemy_health') + e))
  local steps, xs = {}, {}
  for _ = 1, 60 do
    tick()
    steps[rd8(sym('ob_eanim') + 3 * e + 1)] = true
    xs[ex(e)] = true
  end
  local ns, nx = 0, 0
  for _ in pairs(steps) do ns = ns + 1 end
  for _ in pairs(xs) do nx = nx + 1 end
  info('frozen_steps', ns); info('frozen_xs', nx); info('still_frozen', frozen(e) and 1 or 0)
  press(B, 1)
  t = 0
  while rd8(sym('enemy_health') + e) == 2 and t < 40 do tick(); t = t + 1 end
  info('health_after_2', rd8(sym('enemy_health') + e))
  info('state_after_2', rd8(sym('enemy_state') + e) >> 5)
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 2500 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
