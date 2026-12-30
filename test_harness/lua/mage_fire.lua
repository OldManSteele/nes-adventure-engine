-- Spell 3 (part A): the fireball of games/mage (test_mage_fire.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START (New Game), settle in Room `start`, walk right over the Items frost_tome (x 96) and fire_tome (x 128), record the Ability_Mask, SELECT until the fireball is equipped (wpn_sel 2),
-- the Player is moved to x 330 (open floor to x 752; the test writes ph_x), a cast facing right (the projectile slot is watched every frame: kind, x and y at the first and the last frame, the highest point, the frames alive),
-- then the Player is moved to x 600, faces left and casts again.
local START, RIGHT, LEFT, B, SELECT = 0x10, 0x01, 0x02, 0x40, 0x20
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
local function mask() return rd8('ability_mask') + 256 * rd8(sym('ability_mask') + 1) end
local function settle()
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  info('mask_before', mask())
  pad_now = RIGHT
  t = 0
  while (mask() & 8) == 0 and t < 200 do tick(); t = t + 1 end          -- the frost tome (Ability id 3)
  pad_now = 0
  wait(150); settle()
  pad_now = RIGHT
  t = 0
  while (mask() & 16) == 0 and t < 200 do tick(); t = t + 1 end         -- the fire tome (Ability id 4)
  pad_now = 0
  info('mask_after', mask())
  wait(150); settle()
  for _ = 1, 4 do
    if rd8('wpn_sel') == 2 then break end
    press(SELECT, 1); wait(3)
  end
  info('sel', rd8('wpn_sel'))
  put_x(500)                                              -- 2026-12: past the bottomless pit (x 416 to 479), flat floor to the right up to the brick chamber (x 640)
  settle()
  local function cast(tag)
    local m0 = rd8('wpn_mana')
    local y0 = nil
    press(B, 1)
    local first_x, last_x, first_y, last_y, top_y, alive, kind = nil, nil, nil, nil, 99999, 0, 0
    local sx, sy = nil, nil                                                  -- the position 6 frames after the first, for the launch angle
    for _ = 1, 160 do
      tick()
      for s = 0, 3 do
        local k = rd8(sym('proj_kind') + s)
        if k ~= 0 then
          local x = (rd8(sym('proj_xlo') + s) + 256 * rd8(sym('proj_xhi') + s)) // 16      -- 12.4 fixed point
          local y = (rd8(sym('proj_ylo') + s) + 256 * rd8(sym('proj_yhi') + s)) // 16
          kind = k; alive = alive + 1; last_x = x; last_y = y; first_x = first_x or x; first_y = first_y or y
          if y < top_y then top_y = y end
          if alive == 7 then sx = x; sy = y end
        end
      end
    end
    info(tag .. 'kind', kind); info(tag .. 'first_x', first_x or -1); info(tag .. 'last_x', last_x or -1)
    info(tag .. 'first_y', first_y or -1); info(tag .. 'last_y', last_y or -1); info(tag .. 'top_y', top_y)
    info(tag .. 'frames_alive', alive); info(tag .. 'six_dx', (sx or 0) - (first_x or 0)); info(tag .. 'six_dy', (first_y or 0) - (sy or 0)); info(tag .. 'mana_before', m0); info(tag .. 'mana_after', rd8('wpn_mana'))
  end
  cast('r_')
  wait(60)
  put_x(600)
  pad_now = LEFT; wait(4); pad_now = 0
  settle()
  cast('l_')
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
