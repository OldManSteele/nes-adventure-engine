-- The pyromancer's shot sound (test_mage_boss_shot_sound.py, R46.13 event enemy_fire): Room boss_fire (Room 7) of a copy of games/mage that starts in it. One coroutine that waits frame by frame.
-- Every call of famistudio_sfx_play is recorded as "index@frame" (`sfx`), and so are the spawns of Enemy projectiles (proj_kind slots 4 to 7 going from 0 to a kind, `spawns`), the drops of the mage's
-- Health (`drops`) and of the Boss's Health (`bdrops`). Each section writes `m_<name>` = the number of entries of each list at its end, so that the test can cut the lists. The Boss's Health is set by the
-- script (20: phase 0, 12: phase 1, 6: phase 2), as in mage_boss_attack.lua.
local START, A, B, SELECT, RIGHT, LEFT = 0x10, 0x80, 0x40, 0x20, 0x01, 0x02
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function lifecycle() return rd8('boss_state') >> 5 end
local function phase() return rd8(sym('boss_reserve') + 1) end
local calls, spawns, drops, bdrops = {}, {}, {}, {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local watching = false
local prev_kind, prev_age, prev_health, prev_bhealth = { 0, 0, 0, 0 }, { 0, 0, 0, 0 }, 20, 20
local function tick()
  coroutine.yield()
  if not watching then return end
  for s = 0, 3 do
    local k = rd8(sym('proj_kind') + 4 + s)
    local age = rd8(sym('proj_age') + 4 + s)
    if k ~= 0 and (prev_kind[s + 1] == 0 or age < prev_age[s + 1]) then spawns[#spawns + 1] = frame_no end     -- a slot that is free, or one whose age starts again (a shot in the frame another ended)
    prev_kind[s + 1] = k; prev_age[s + 1] = age
  end
  local h = rd8('ph_health')
  if h < prev_health then drops[#drops + 1] = (prev_health - h) .. '@' .. frame_no end
  prev_health = h
  local bh = rd8('boss_health')
  if bh < prev_bhealth then bdrops[#bdrops + 1] = (prev_bhealth - bh) .. '@' .. frame_no end
  prev_bhealth = bh
end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local still = false
local function hold(health, n, alive)
  for _ = 1, n do
    wr8('boss_health', health); prev_bhealth = health     -- the script's own write is no hit
    if still then wr8(sym('boss_reserve') + 4, 0); wr8(sym('boss_reserve') + 2, 1) end
    if alive then wr8('ph_health', 20); wr8('ph_inv', 60) end     -- a bolt flies through the invincible mage: no player_damage (priority 5) hides the shot sound
    tick()
  end
end
local function mark(name)
  info('m_' .. name, #calls .. ',' .. #spawns .. ',' .. #drops .. ',' .. #bdrops)
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  info('room', rd8('rl_index'))
  t = 0
  while lifecycle() ~= 2 and t < 600 do tick(); t = t + 1 end
  info('lifecycle', lifecycle())
  t = 0
  while rd8('ph_state') ~= 0 and t < 300 do tick(); t = t + 1 end
  watching = true; prev_health = rd8('ph_health')
  mark('start')
  -- (a) phase 0 (Health 20): no shot, no enemy_fire, in 900 frames
  hold(20, 900, true)
  info('a_phase', phase())
  mark('a')
  -- (b) phase 1 (Health 12) for 700 frames: a shot every 90 frames
  hold(12, 2, true)
  info('b_phase', phase())
  hold(12, 700, true)
  mark('b')
  -- (c) phase 2 (Health 6) for 600 frames: a shot every 50 frames
  hold(6, 2, true)
  info('c_phase', phase())
  hold(6, 600, true)
  mark('c')
  -- (d) the mage's own hits on the Boss in phase 1, the Boss standing still 46 pixels east of him: he casts the arcane missile (spell 0) again and again, and the Boss's Health is put back to 12 after
  -- each round so that it stays in phase 1 and keeps shooting. A hit drops the Boss's Health (`bdrops`); the boss_hit sound must follow each one.
  still = true
  wr8('boss_x', 70); wr8(sym('boss_x') + 1, 0)
  hold(12, 10, true)
  local n = 0
  while rd8('wpn_sel') ~= 0 and n < 6 do press(SELECT, 1); wait(3); n = n + 1 end
  info('d_sel', rd8('wpn_sel'))
  mark('d0')
  for _ = 1, 16 do
    wr8('wpn_since_shot', 255); press(B, 1)
    for _ = 1, 37 do
      wr8('ph_health', 20); wr8('ph_inv', 60)
      tick()
    end
    wr8('boss_health', 12); prev_bhealth = 12
  end
  mark('d')
  -- (e) a bolt that hits the mage: the mage stands at the west wall, the Boss 150 pixels east, phase 1; no keep-alive; every drop of the mage's Health must have the damage sound
  wr8('boss_x', 150); wr8(sym('boss_x') + 1, 0)
  hold(12, 30, true)
  prev_health = 20
  hold(12, 2, false)
  hold(12, 520, false)
  mark('e')
  info('frames', frame_no)
  info('sfx', table.concat(calls, ';'))
  info('spawns', table.concat(spawns, ','))
  info('drops', table.concat(drops, ','))
  info('bdrops', table.concat(bdrops, ','))
  finish()
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 14000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
