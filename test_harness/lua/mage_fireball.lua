-- Task 29.2 part D: the lava fireball of games/mage (test_mage_fireball.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START, settle in Room start, walk onto the frost_tome (x 96), SELECT the frost bolt. The Player walks right to x 380 on the floor, left of the lava pit (x 416 to 479), jumping the brick wall,
-- and faces right; B is pressed when the falling fireball is at y 89 to 95 (task 30: 16 pixels up with the trimmed Room; the bolt, at the mage's chest height, meets it on its way down; 2026-12 the fireball starts below the screen at y 192 and rises to y 15) until a pool entry is frozen (EF_FROZEN $80 of enemy_flags). Records: the casts, the Mana, the entry's health before and after, its position at the
-- freeze and 300 frames later. Then the Player is put 20 pixels above the frozen box (written ph_x, ph_y, ph_vy, ph_state 1 = airborne) and falls: the frames until he stands, his state and feet on the box
-- for 60 frames. Then the frames until the freeze ends (from the hit), and whether the Player falls after it.
local START, RIGHT, B, SELECT = 0x10, 0x01, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function mask() return rd8('ability_mask') + 256 * rd8(sym('ability_mask') + 1) end
local function settle(n) local g = 0; while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end end
local function frozen()
  for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and (rd8(sym('enemy_flags') + e) & 0x80) ~= 0 then return e end end
  return -1
end
local function ex(e) return rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15) end
local function ey(e) return rd8(sym('enemy_yl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) >> 4) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle(10)
  pad_now = RIGHT
  t = 0
  while (mask() & 8) == 0 and t < 200 do tick(); t = t + 1 end
  pad_now = 0
  wait(150); settle(10)
  press(SELECT, 1); wait(3); info('sel', rd8('wpn_sel'))
  t = 0
  while px() < 380 and t < 600 do                                       -- walk right (the Enemies spawn as the Camera moves), jumping the brick wall at x 288 to 319
    local x = px()
    pad_now = RIGHT
    if x >= 270 and x < 330 and (t % 30) < 20 then pad_now = RIGHT | 0x80 end      -- A pressed again every 30 frames: a new jump each time he is on the ground
    tick(); t = t + 1
  end
  pad_now = 0
  settle(20)
  info('stand_x', px())
  local function fb()                                                    -- the pool entry of the fireball: the Enemy at x 420 or more (2026-12: the definitions are book, fireball, goblin, walker)
    for k = 0, 3 do if rd8(sym('enemy_state') + k) ~= 0 and ex(k) >= 420 then return k end end
    return -1
  end
  local casts, e, hit_frame = 0, -1, 0
  local frame = 0
  local prev = nil
  while e < 0 and frame < 1500 do
    tick(); frame = frame + 1
    local k = fb()
    if k >= 0 then
      local y = ey(k)
      if prev and y > prev and y >= 89 and y < 96 and rd8('wpn_since_shot') > 20 then press(B, 1); frame = frame + 1; casts = casts + 1 end   -- falling: the bolt meets it near the lava surface
      prev = y
    end
    e = frozen()
    if e >= 0 then hit_frame = frame end
  end
  info('casts', casts); info('entry', e); info('mana', rd8('wpn_mana'))
  if e < 0 then return end
  info('health', rd8(sym('enemy_health') + e))
  local fx, fy = ex(e), ey(e)
  info('freeze_x', fx); info('freeze_y', fy)
  -- the Player drops onto the box
  wr8(sym('ph_x') + 1, (fx + 2) & 255); wr8(sym('ph_x') + 2, (fx + 2) >> 8)
  local top = fy - 24 - 20                                              -- the Player's hitbox: offset_y 2, height 22 (sprites.yaml hero), so feet = ph_y + 24
  wr8(sym('ph_y') + 1, top & 255); wr8(sym('ph_y') + 2, (top >> 8) & 255)
  wr8(sym('ph_vy'), 0); wr8(sym('ph_vy') + 1, 0); wr8(sym('ph_state'), 1); wr8(sym('ph_flags'), rd8('ph_flags') & 0xFE)
  local land = 0
  while rd8('ph_state') ~= 0 and land < 60 do tick(); frame = frame + 1; land = land + 1 end
  info('land_frames', land)
  local on = 0
  for _ = 1, 60 do tick(); frame = frame + 1; if rd8('ph_state') == 0 and py() + 24 == fy then on = on + 1 end end
  info('frames_on_box', on); info('feet', py() + 24)
  wait(300 - 60 - land); frame = frame + 300 - 60 - land
  info('still_frozen', (rd8(sym('enemy_flags') + e) & 0x80) ~= 0 and 1 or 0); info('x_after', ex(e)); info('y_after', ey(e))
  while (rd8(sym('enemy_flags') + e) & 0x80) ~= 0 and frame < hit_frame + 800 do tick(); frame = frame + 1 end
  info('frozen_frames', frame - hit_frame)
  local fell = 0
  for _ = 1, 30 do tick(); if rd8('ph_state') ~= 0 then fell = 1 end end
  info('fell_after_thaw', fell)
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
