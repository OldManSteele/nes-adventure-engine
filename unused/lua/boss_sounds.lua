-- Task 29.2 sounds (R46.13): the events boss_hit and boss_death (test_boss_sounds.py). The ROM is a copy of games/game_hooks that starts in the Boss Room (hub) with its Main_Weapon short_blade and three sounds
-- (swing, bhit, bdie). Title, START, the Boss active; the Player is put 20 pixels left of the Boss, faces right and swings (B): the Boss loses Health (boss_hit); then the Boss has 1 Health left
-- and a second swing kills it (boss_death). Every call of famistudio_sfx_play is recorded (`sfx` = "index@frame;...") and each step writes `m_<name>` = the calls so far.
local START, B, RIGHT = 0x10, 0x40, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = m & 0x40 ~= 0, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local calls = {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local function mark(name) info('m_' .. name, #calls) end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function bx() return rd8(sym('boss_x')) + 256 * rd8(sym('boss_x') + 1) end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function swing()
  put_x(bx() - 20); press(RIGHT, 1); wait(2); put_x(bx() - 20)
  press(B, 1); wait(40)
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while (rd8('boss_state') >> 5) ~= 2 and t < 900 do tick(); t = t + 1 end
  info('boss_active', (rd8('boss_state') >> 5) == 2 and 1 or 0)
  wait(60)
  wr8('ph_inv', 255)
  mark('start')
  info('health_before', rd8('boss_health'))
  swing()
  info('health_hit', rd8('boss_health')); mark('hit')
  wr8('boss_health', 1); wr8('boss_bar_value', 1)
  wr8('wpn_since_shot', 255)
  swing()
  info('health_kill', rd8('boss_health')); mark('kill')
  info('sfx', table.concat(calls, ';'))
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 6000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
