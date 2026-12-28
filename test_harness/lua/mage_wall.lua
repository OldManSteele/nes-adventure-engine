-- Spell 3 (part C): the cracked wall of Room start in games/mage (test_mage_wall.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- The wall is the Metatile `cracked` at column 41, rows 9 and 10 (x 656 to 671); it is the game's only weak region: Ability id 16, bit 0 of ability_mask byte 2.
-- Title, START (New Game), pick up the frost tome (x 96) and the fire tome (x 128); the Player is put at x 600 (the test writes ph_x), faces right and casts the arcane missile, then the frost bolt,
-- then the fireball, recording the bit after each; then he walks right and his x is recorded (the wall at x 656 stops him while it stands).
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
local function wall_bit() return rd8(sym('ability_mask') + 2) & 1 end
local function settle()
  local g, t = 0, 0
  while g < 10 and t < 600 do tick(); t = t + 1; if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function bullets() local n = 0; for s = 0, 3 do if rd8(sym('proj_kind') + s) ~= 0 then n = n + 1 end end; return n end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function select_spell(n)
  for _ = 1, 4 do
    if rd8('wpn_sel') == n then break end
    press(SELECT, 1); wait(3)
  end
end
local function cast()
  wr8('wpn_since_shot', 255)
  press(B, 1)
  local n = 0
  while bullets() == 0 and n < 5 do tick(); n = n + 1 end
  n = 0
  while bullets() > 0 and n < 200 do tick(); n = n + 1 end
  wait(6)
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  info('bit_start', wall_bit())
  pad_now = RIGHT
  t = 0
  while (mask() & 8) == 0 and t < 200 do tick(); t = t + 1 end
  pad_now = 0
  wait(150); settle()
  pad_now = RIGHT
  t = 0
  while (mask() & 16) == 0 and t < 200 do tick(); t = t + 1 end
  pad_now = 0
  wait(150); settle()
  info('mask', mask())
  put_x(600)
  settle()
  press(RIGHT, 2); settle()
  select_spell(0); info('sel_missile', rd8('wpn_sel')); cast(); info('bit_missile', wall_bit())
  select_spell(1); info('sel_frost', rd8('wpn_sel')); cast(); info('bit_frost', wall_bit())
  settle()
  pad_now = RIGHT; wait(90); pad_now = 0
  info('x_blocked', px())
  put_x(600); settle(); press(RIGHT, 2); settle()
  select_spell(2); info('sel_fire', rd8('wpn_sel')); cast(); info('bit_fire', wall_bit())
  settle()
  pad_now = RIGHT; wait(90); pad_now = 0
  info('x_open', px())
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
