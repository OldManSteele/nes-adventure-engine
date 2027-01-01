-- Moving platforms (R65; test_mage_platforms.py): Room lava_lifts (Room 9) of games/mage. One coroutine that waits frame by frame; every value goes out with info(key, value).
-- The copy starts in Room lava_lifts at x 40. Enemy definitions (sorted names): wooden_lift_across 4 (x 112 to 240 at 1 px a frame, 45 frames at each end), wooden_lift_up 5 (top y 64 to 144 at
-- 12/16 px a frame, 60 frames at each end). The script: A) records the across lift's x for 500 frames; B) drops the mage onto it and records both x for 400 frames; C) drops him onto the up lift
-- and records the lift's top and his feet for 420 frames; D) holds the up lift at y 128 and jumps from the floor under it; E) holds it at y 144 and walks through its side; F) casts the frost
-- bolt at it; G) moves the across lift left against the west wall with the mage on it (the carry stops at the wall).
local A, B, RIGHT = 0x80, 0x40, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function put(x, y)
  wr8(sym('ph_x'), 0); wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8)
  wr8(sym('ph_y'), 0); wr8(sym('ph_y') + 1, y & 255); wr8(sym('ph_y') + 2, y >> 8)
end
local function feet() return py() + rd8('ph_hby') + rd8('ph_hbh') end      -- the pixel row under the hitbox
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function settle()
  local g, t = 0, 0
  while g < 10 and t < 600 do tick(); t = t + 1; if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function slot(def)
  for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and rd8(sym('enemy_def') + e) == def then return e end end
  return nil
end
local function ex(e) return rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15) end
local function ey(e) return rd8(sym('enemy_yl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) >> 4) end
local function hold(e, y)                     -- the lift at y, in a stop of 250 frames (phase 1)
  wr8(sym('enemy_yl') + e, y & 255)
  wr8(sym('enemy_xyhi') + e, (rd8(sym('enemy_xyhi') + e) & 15) | ((y >> 8) << 4))
  wr8(sym('enemy_astate') + e * 8 + 1, 1)
  wr8(sym('enemy_astate') + e * 8 + 5, 250)
end
local function keep() wr8('ph_health', 20) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = 0x10; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  info('room', rd8('rl_index'))
  -- A) the across lift's path
  local h = slot(4)
  info('across_slot', h or 255)
  local xs = {}
  for k = 1, 500 do tick(); xs[k] = ex(h) end
  local lo, hi, run_hi, best_hi, step_ok = 9999, 0, 0, 0, 1
  for k = 1, 500 do
    lo = math.min(lo, xs[k]); hi = math.max(hi, xs[k])
    if xs[k] == 240 then run_hi = run_hi + 1; best_hi = math.max(best_hi, run_hi) else run_hi = 0 end
    if k > 1 and math.abs(xs[k] - xs[k - 1]) > 1 then step_ok = 0 end
  end
  info('across_min', lo); info('across_max', hi); info('across_stop', best_hi); info('across_step_ok', step_ok)
  -- B) ride it: wait for the stop at x 112, drop the mage on its middle
  t = 0
  while not (ex(h) == 112 and rd8(sym('enemy_astate') + h * 8 + 1) == 3) and t < 400 do tick(); t = t + 1 end
  put(118, 90)
  wait(2)
  t = 0
  while rd8('ph_state') ~= 0 and t < 120 do tick(); t = t + 1 end
  wait(1)
  info('ride_landed_feet', feet()); info('ride_lift_top', ey(h))
  local x0, l0, same, grounded, minx, maxx = px(), ex(h), 1, 1, 9999, 0
  for _ = 1, 400 do
    keep(); tick()
    if px() - x0 ~= ex(h) - l0 then same = 0 end
    if rd8('ph_state') ~= 0 or feet() ~= ey(h) then grounded = 0 end
    minx = math.min(minx, ex(h)); maxx = math.max(maxx, ex(h))
  end
  info('ride_same', same); info('ride_grounded', grounded); info('ride_range', minx .. ',' .. maxx); info('ride_room', rd8('rl_index'))
  -- C) the up lift: drop the mage on it and ride a whole loop
  put(300, 136)                                 -- off the across lift, onto the floor right of the pit, next to the up lift
  wait(2); settle(); wait(30)
  local v = slot(5)
  info('up_slot', v or 255)
  t = 0
  while not (rd8(sym('enemy_astate') + v * 8 + 1) == 3) and t < 600 do tick(); t = t + 1 end     -- the stop at the top (back at its placement)
  put(326, 20)
  wait(2)
  t = 0
  while rd8('ph_state') ~= 0 and t < 120 do tick(); t = t + 1 end
  wait(1)
  local ylo, yhi, on = 9999, 0, 1
  for _ = 1, 420 do
    keep(); tick()
    ylo = math.min(ylo, ey(v)); yhi = math.max(yhi, ey(v))
    if rd8('ph_state') ~= 0 or feet() ~= ey(v) then on = 0 end
  end
  info('up_range', ylo .. ',' .. yhi); info('up_on', on)
  -- D) jump up through it from below and land on it
  hold(v, 128)
  put(326, 136); settle()
  info('below_feet', feet())
  pad_now = A; wait(20); pad_now = 0
  t = 0
  while rd8('ph_state') ~= 0 and t < 120 do tick(); t = t + 1 end
  settle()
  info('jump_feet', feet()); info('jump_state', rd8('ph_state'))
  -- E) walk through its side
  hold(v, 144)
  put(280, 136); settle()
  pad_now = RIGHT; wait(90); pad_now = 0
  info('side_x', px())
  -- F) a frost bolt at it: it is not hurt
  hold(v, 132)
  put(270, 136); settle()
  local hp = rd8(sym('enemy_health') + v)
  wr8('wpn_sel', 1); wait(3)
  wr8('wpn_since_shot', 255)
  pad_now = RIGHT; wait(1); pad_now = B; wait(2); pad_now = 0
  wait(60)
  info('shot_health', hp .. ',' .. rd8(sym('enemy_health') + v)); info('shot_state', rd8(sym('enemy_state') + v) >> 5)
  -- G) a carry into a wall: the across lift held at x 20, y 96 in front of the west wall (column 0, rows 1 to 7, solid), the mage dropped on it, then the lift moves left
  local hx = slot(4)
  if hx == nil then put(140, 136); wait(2); settle(); wait(30); hx = slot(4) end
  info('wall_slot', hx or 255)
  wr8(sym('enemy_xl') + hx, 20); wr8(sym('enemy_xyhi') + hx, 0); wr8(sym('enemy_yl') + hx, 96)
  wr8(sym('enemy_astate') + hx * 8 + 1, 1); wr8(sym('enemy_astate') + hx * 8 + 5, 250)
  wr8(sym('enemy_astate') + hx * 8 + 2, 0); wr8(sym('enemy_astate') + hx * 8 + 3, 0)
  put(24, 40)
  wait(2)
  t = 0
  while rd8('ph_state') ~= 0 and t < 120 do keep(); tick(); t = t + 1 end
  wait(2)
  info('wall_on', (feet() == ey(hx)) and 1 or 0); info('wall_x0', px())
  wr8(sym('enemy_astate') + hx * 8 + 5, 1)      -- the stop ends next frame: the lift moves back (left)
  for _ = 1, 12 do keep(); tick() end
  info('wall_x', px()); info('wall_left_edge', px() + rd8('ph_hbx')); info('wall_lift_x', ex(hx))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 12000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
