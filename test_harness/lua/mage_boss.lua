-- The first mage Boss (test_mage_boss.py): the pyromancer in Room boss_fire (Room 7) and the tome room (Room 8) of games/mage. One coroutine that waits frame by frame; every value goes out with info(key, value).
-- The copy starts in Room cave at x 700 (Room 5) with the frost bolt and no fireball. The mage walks east through the cave's Doorway into the boss room, the Boss spawns with its title card, the exits seal,
-- the mage tries the west Doorway (sealed), hits the Boss with the frost bolt (2 damage), the Boss's Health is set low to cross the phases, then the last frost bolt defeats it; the exits open, the mage walks east
-- into the tome room and jumps onto the pedestal for the fire tome; he walks back to the boss room, where no Boss is created and the exits stay open.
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
local function mask() return rd8('ability_mask') + 256 * rd8(sym('ability_mask') + 1) end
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
local function keep_alive() wr8('ph_health', 20) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  info('start_room', rd8('rl_index'))
  info('fire_bit_start', (mask() >> 4) & 1)
  -- into the boss room
  walk_until(RIGHT, function() return rd8('rl_index') == 7 end, 900)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  info('boss_room', rd8('rl_index'))
  info('boss_flag_before', rd8('defeated_flags') & 1)
  info('boss_lifecycle_in', lifecycle())
  info('boss_health_in', rd8('boss_health'))
  info('boss_x_in', rd8('boss_x') + 256 * rd8(sym('boss_x') + 1))
  info('sealed_in', rd8('tr_sealed'))
  -- the title card, then the fight
  t = 0
  while lifecycle() ~= 2 and t < 400 do tick(); t = t + 1 end
  info('card_frames', t)
  info('boss_lifecycle_fight', lifecycle())
  info('sealed_fight', rd8('tr_sealed'))
  settle()
  -- the contact damage: walk into the Boss (Health 20 at the start)
  local h_before = rd8('ph_health')
  info('player_health_before', h_before)
  walk_until(RIGHT, function() return rd8('ph_health') < h_before end, 400)
  info('player_health_after', rd8('ph_health'))
  info('boss_x_at_touch', rd8('boss_x') + 256 * rd8(sym('boss_x') + 1))
  wait(90); settle()
  -- the sealed west Doorway
  walk_until(LEFT, function() return rd8('rl_index') ~= 7 end, 120)
  info('room_after_west', rd8('rl_index'))
  info('x_after_west', px())
  keep_alive()
  -- a frost bolt hurts it
  select_spell(1)
  info('sel_frost', rd8('wpn_sel'))
  settle()
  press(RIGHT, 2); settle()
  local h0 = rd8('boss_health')
  local hits = 0
  for _ = 1, 6 do
    keep_alive(); cast()
    if rd8('boss_health') < h0 then break end
  end
  info('health_before_hit', h0)
  info('health_after_hit', rd8('boss_health'))
  info('phase_a', phase())
  -- the phases: Health 20 phase 0, 12 phase 1, 6 phase 2 (a hit re-checks the phase)
  wr8('boss_health', 13); keep_alive(); press(RIGHT, 2)
  for _ = 1, 6 do keep_alive(); cast(); if rd8('boss_health') < 13 then break end end
  info('health_phase1', rd8('boss_health'))
  info('phase_b', phase())
  info('speed_b', rd8(sym('boss_reserve') + 4))
  wr8('boss_health', 7); keep_alive()
  for _ = 1, 6 do keep_alive(); cast(); if rd8('boss_health') < 7 then break end end
  info('phase_c', phase())
  info('speed_c', rd8(sym('boss_reserve') + 4))
  -- the defeat
  wr8('boss_health', 1)
  for _ = 1, 8 do keep_alive(); cast(); if lifecycle() == 5 or rd8('defeated_flags') & 1 == 1 then break end end
  t = 0
  while rd8('defeated_flags') & 1 == 0 and t < 300 do tick(); t = t + 1 end
  info('flag_after', rd8('defeated_flags') & 1)
  wait(60)
  info('sealed_after', rd8('tr_sealed'))
  info('boss_lifecycle_after', lifecycle())
  -- to the tome room and the pedestal
  keep_alive(); settle()
  walk_until(RIGHT, function() return rd8('rl_index') == 8 end, 900)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  info('tome_room', rd8('rl_index'))
  settle()
  -- the fire tome: walk right, hopping, until the Ability bit is set
  pad_now = RIGHT
  t = 0
  while (mask() & 16) == 0 and t < 500 do
    if t % 30 == 0 then pad_now = RIGHT | A else pad_now = RIGHT end
    tick(); t = t + 1
  end
  pad_now = 0
  info('fire_bit_after', (mask() >> 4) & 1)
  wait(30); settle()
  -- back to the boss room: no Boss, exits open
  walk_until(LEFT, function() return rd8('rl_index') == 7 end, 900)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  wait(30)
  info('back_room', rd8('rl_index'))
  info('back_lifecycle', lifecycle())
  info('back_sealed', rd8('tr_sealed'))
  info('back_flag', rd8('defeated_flags') & 1)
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
