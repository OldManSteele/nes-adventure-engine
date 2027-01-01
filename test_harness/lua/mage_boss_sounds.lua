-- Mage Boss sounds (R46.13, test_mage_boss_sounds.py): boss_hit on a frost bolt that leaves the pyromancer alive, boss_death on the killing bolt. Every call of famistudio_sfx_play is recorded
-- (`sfx` = "index@frame;...") and each step writes `m_<name>` = the calls so far; `f_<name>` = the frame of the step. The copy starts in Room cave at x 700 with the frost bolt; the mage walks into Room boss_fire.
local START, A, B, SELECT, RIGHT, LEFT = 0x10, 0x80, 0x40, 0x20, 0x01, 0x02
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
local function settle()
  local g, t = 0, 0
  while g < 10 and t < 600 do tick(); t = t + 1; if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function bullets() local n = 0; for s = 0, 3 do if rd8(sym('proj_kind') + s) ~= 0 then n = n + 1 end end; return n end
local function lifecycle() return rd8('boss_state') >> 5 end
local function phase() return rd8(sym('boss_reserve') + 1) end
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
local function walk_until(dir, fn, limit)
  pad_now = dir
  local t = 0
  while not fn() and t < limit do tick(); t = t + 1 end
  pad_now = 0
  return t
end
local calls = {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local function mark(name) info('m_' .. name, #calls) end
local function keep_alive() wr8('ph_health', 20) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  walk_until(RIGHT, function() return rd8('rl_index') == 7 end, 900)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  t = 0
  while lifecycle() ~= 2 and t < 400 do tick(); t = t + 1 end
  info('boss_active', lifecycle() == 2 and 1 or 0)
  settle()
  keep_alive()
  select_spell(1)
  info('sel_frost', rd8('wpn_sel'))
  settle()
  press(RIGHT, 2); settle()
  wait(60)
  mark('start')
  -- a frost bolt that leaves the Boss alive
  local h0 = rd8('boss_health')
  info('health_before', h0)
  for _ = 1, 6 do keep_alive(); cast(); if rd8('boss_health') < h0 then break end end
  info('health_hit', rd8('boss_health'))
  mark('hit')
  wait(60)
  mark('quiet')
  -- the killing bolt
  wr8('boss_health', 1); keep_alive()
  local before = #calls
  for _ = 1, 8 do keep_alive(); cast(); if rd8('boss_health') == 0 or lifecycle() >= 3 then break end end
  info('health_kill', rd8('boss_health'))
  wait(90)
  mark('kill')
  info('sfx', table.concat(calls, ';'))
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 9000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
