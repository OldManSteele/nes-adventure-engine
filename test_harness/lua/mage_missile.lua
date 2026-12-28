-- Task 29 (spell 1): the arcane missile of games/mage (test_mage_missile.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START (New Game), settle on the floor of Room `start`. Then:
--   one press of B: the slot is watched every frame (x at the first frame, the last x, the frames alive), (the game has no Mana yet, so the no-Mana rule is checked by the build: a Main_Weapon has no cost);
--   B tapped every other frame for 90 frames (the fire interval is 15, the missile lives 18 frames): the most missiles alive at once.
local START, B = 0x10, 0x40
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
local function live()
  local n, xs = 0, {}
  for s = 0, 3 do
    if rd8(sym('proj_kind') + s) ~= 0 then n = n + 1; xs[#xs + 1] = (rd8(sym('proj_xlo') + s) + 256 * rd8(sym('proj_xhi') + s)) // 16 end   -- kind 0 is a free slot; x is 12.4 fixed point
  end
  return n, xs
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  info('sel', rd8('wpn_sel'))
  -- one missile
  local start_x, last_x, alive = px(), nil, 0
  local mana0 = rd8('wpn_mana')
  press(B, 1)
  local first_x
  for _ = 1, 80 do
    tick()
    local n, xs = live()
    if n > 0 then
      alive = alive + 1; last_x = xs[1]; first_x = first_x or xs[1]
    end
  end
  info("player_x", start_x); info('first_x', first_x or -1); info('last_x', last_x or -1); info('frames_alive', alive); info('mana_before', mana0); info('mana_after', rd8('wpn_mana'))
  wait(20)
  -- four presses, 16 frames apart
  local most = 0
  for i = 1, 90 do
    pad_now = (i % 2 == 1) and B or 0                                -- B tapped every other frame: a shot each time the fire interval allows
    tick(); local n = live(); if n > most then most = n end
  end
  pad_now = 0
  for _ = 1, 40 do tick(); local n = live(); if n > most then most = n end end
  info('most_alive', most)
  info('warn', rd8('wpn_warn'))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 1500 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
