-- Task 29.2 (spell 2): the frost bolt of games/mage (test_mage_frost.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START (New Game), settle in Room `start`, walk right onto the Item frost_tome (x 96) and record the Ability_Mask bit of Frost (id 3) and the message; then SELECT (record wpn_sel),
-- the Player is moved to x 330 (past the bricks, open floor to x 752; the test writes ph_x), a cast at the walker (its health before and after), then a cast with nothing ahead: the slot is watched every frame (its kind, x at the first and the last frame it is live, the frames alive).
-- Then SELECT again (back to the arcane missile).
local START, RIGHT, B, SELECT = 0x10, 0x01, 0x40, 0x20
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
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  info('mask_before', mask())
  press(SELECT, 1); wait(3); info('sel_without', rd8('wpn_sel'))           -- no spell held: SELECT stays on the arcane missile
  pad_now = RIGHT
  t = 0
  while (mask() & 8) == 0 and t < 200 do tick(); t = t + 1 end
  pad_now = 0
  info('mask_after', mask()); info('pickup_x', px())
  wait(150)                                                                -- the pickup message and any freeze end
  g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  press(SELECT, 1); wait(3); info('sel_with', rd8('wpn_sel'))
  wr8(sym('ph_x') + 1, 330 & 255); wr8(sym('ph_x') + 2, 330 >> 8)          -- past the bricks at x 288 to 319: open floor to x 752 (the walker is at x 640 since part D and does not spawn after the write)
  g = 0
  while g < 30 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  info('cast_x', px())
  local function health()
    local h = {}
    for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 then h[#h + 1] = rd8(sym('enemy_health') + e) end end
    return table.concat(h, ',')
  end
  local function cast(tag)
    local m0 = rd8('wpn_mana')
    press(B, 1)
    local first_x, last_x, alive, kind = nil, nil, 0, 0
    for _ = 1, 100 do
      tick()
      for s = 0, 3 do
        local k = rd8(sym('proj_kind') + s)
        if k ~= 0 then
          local x = (rd8(sym('proj_xlo') + s) + 256 * rd8(sym('proj_xhi') + s)) // 16      -- 12.4 fixed point
          kind = k; alive = alive + 1; last_x = x; first_x = first_x or x
        end
      end
    end
    info(tag .. 'kind', kind); info(tag .. 'first_x', first_x or -1); info(tag .. 'last_x', last_x or -1); info(tag .. 'frames_alive', alive); info(tag .. 'mana_before', m0); info(tag .. 'mana_after', rd8('wpn_mana'))
  end
  info('health_before', health())
  cast('hit_')
  info('health_after', health())
  wait(60)
  cast('')                                                                 -- nothing ahead now: the whole screen
  press(SELECT, 1); wait(3); info('sel_back', rd8('wpn_sel'))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 2000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
