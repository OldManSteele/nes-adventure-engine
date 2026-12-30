-- The fireball's explosion in games/mage (test_mage_splash.py, 2026-12): a second fireball cast while the first one's explosion shows must not move it. Title, START (New Game), settle in Room
-- `start`, SELECT twice to the fireball (wpn_sel 2), B: the first fireball flies and detonates (game_blast t goes from 0 to ex_frames). On the frame after that detonation the mage is moved 48 pixels
-- right and B again: a second fireball, which lands elsewhere. game_blast (explode.h: x, y 2 bytes each at 0 and 2, t at 4, slot at 5) is recorded every frame from the first cast until 200 frames later, as "x:y:t:slot" tokens.
local B, SELECT, START = 0x40, 0x20, 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function settle()
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local GB = sym('game_blast')
local function blast() return rd8(GB) + 256 * rd8(GB + 1), rd8(GB + 2) + 256 * rd8(GB + 3), rd8(GB + 4), rd8(GB + 5) end
local rec = {}
local function sample()
  local x, y, t, s = blast()
  rec[#rec + 1] = x .. ':' .. y .. ':' .. t .. ':' .. s
  return t
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  press(SELECT, 2); wait(8); press(SELECT, 2); wait(8)
  info('sel', rd8('wpn_sel'))
  info('ex_frames', rd8('ex_frames'))
  pad_now = B; tick(); pad_now = 0; sample()
  local n = 1
  while n < 120 and sample() == 0 do tick(); n = n + 1 end
  info('first_detonation', n)
  local px = rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) + 48                    -- the second fireball is cast 48 pixels further on: it lands elsewhere
  wr8(sym('ph_x') + 1, px & 255); wr8(sym('ph_x') + 2, px >> 8)
  pad_now = B; tick(); pad_now = 0; sample()
  for _ = 1, 200 do tick(); sample() end
  info('rec', table.concat(rec, ' '))
end
local co = coroutine.create(run)
local done = false
on_frame(function(f)
  if done then return true end
  if f > 2500 or coroutine.status(co) == 'dead' then done = true; finish(); return true end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); done = true; finish(); return true end
end)
