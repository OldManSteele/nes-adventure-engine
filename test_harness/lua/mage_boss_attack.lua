-- The pyromancer's ranged attack (test_mage_boss_attack.py): Room boss_fire (Room 7) of a copy of games/mage that starts in it. One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Enemy projectiles are the proj_kind slots 4 to 7; a spawn is a slot going from 0 to a kind. The Boss's Health is set by the script (20: phase 0, 12: phase 1, 6: phase 2). The mage stands still at the west wall.
-- Every frame of the whole run is watched: lag_flag frames are counted (lag), and every drop of ph_health is recorded with the frame.
local START, A, B, SELECT, RIGHT, LEFT = 0x10, 0x80, 0x40, 0x20, 0x01, 0x02
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() local v = rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2); if v >= 32768 then v = v - 65536 end; return v end
local function bx() return rd8('boss_x') + 256 * rd8(sym('boss_x') + 1) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function lifecycle() return rd8('boss_state') >> 5 end
local function phase() return rd8(sym('boss_reserve') + 1) end
local watching, lag, frame, lagf = false, 0, 0, ''
local prev_kind, prev_health = { 0, 0, 0, 0 }, 20
local spawns, drops = {}, {}          -- spawns: { frame, slot, x, boss_x, px }; drops: { frame, amount, boss_x }
local live = {}                       -- slot -> the spawn record, for the x 8 frames later
local function ekind(s) return rd8(sym('proj_kind') + 4 + s) end
local function ex(s) return rd8(sym('proj_xlo') + 4 + s) + 256 * rd8(sym('proj_xhi') + 4 + s) end
local function tick()
  coroutine.yield()
  frame = frame + 1
  if not watching then return end
  if rd8('lag_flag') ~= 0 then
    lag = lag + 1
    local pk = {}; for q = 0, 11 do pk[#pk + 1] = rd8(sym('proj_kind') + q) end
    lagf = (lagf or '') .. frame .. ':sel' .. rd8('wpn_sel') .. ':ph' .. rd8('ph_state') .. ':proj' .. table.concat(pk, '.') .. ':bx' .. bx() .. ':px' .. px() .. ':bs' .. lifecycle() .. ' '
  end
  for s = 0, 3 do
    local k = ekind(s)
    if k ~= 0 and prev_kind[s + 1] == 0 then
      local r = { f = frame, slot = s, kind = k, x = ex(s), bx = bx(), px = px() }
      spawns[#spawns + 1] = r; live[s] = r
    end
    if k ~= 0 and live[s] and frame - live[s].f == 8 then live[s].x8 = ex(s) end
    prev_kind[s + 1] = k
  end
  local h = rd8('ph_health')
  if h < prev_health then drops[#drops + 1] = { f = frame, n = prev_health - h, bx = bx() } end
  prev_health = h
end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local boss_hold, still = nil, false
local function hold(health, n, alive)
  for _ = 1, n do
    wr8('boss_health', health)
    if still then wr8(sym('boss_reserve') + 4, 0); wr8(sym('boss_reserve') + 2, 1) end     -- standing still, facing west (a patrolling Shooter keeps its direction)
    if alive then wr8('ph_health', 20) end
    tick()
  end
end
local function reset_log() spawns, drops, live = {}, {}, {} end
local function frames_of(list) local t = {}; for i, r in ipairs(list) do t[i] = r.f end; return table.concat(t, ',') end
local function toward(list)
  local n = 0
  -- the projectile's x is 12.4 fixed point (the pixel is raw / 16): it is closer to the mage (px) 8 frames after the spawn
  for _, r in ipairs(list) do if r.x8 and math.abs(r.x8 / 16 - r.px) < math.abs(r.x / 16 - r.px) then n = n + 1 end end
  return n
end
local function dump(key, list)
  info(key .. '_n', #list)
  info(key .. '_frames', frames_of(list))
  info(key .. '_toward', toward(list))
  local n8 = 0; for _, r in ipairs(list) do if r.x8 then n8 = n8 + 1 end end
  info(key .. '_n8', n8)     -- the bolts still flying 8 frames after the spawn (the others hit the mage or a wall first)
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
  info('mage_x', px())
  info('boss_x0', bx())
  watching = true; prev_health = rd8('ph_health')
  -- (a) phase 0 (Health 20): no Enemy projectile in 900 frames (15 seconds)
  hold(20, 900, true)
  info('a_phase', phase())
  dump('a', spawns)
  -- (b) phase 1 (Health 12): a bolt about every 90 frames
  reset_log()
  hold(12, 2, true)
  info('b_phase', phase())
  hold(12, 900, true)
  dump('b', spawns)
  -- (c) phase 2 (Health 6): about every 50 frames
  reset_log()
  hold(6, 2, true)
  info('c_phase', phase())
  hold(6, 700, true)
  dump('c', spawns)
  -- (d) a bolt that hits costs exactly 2: the mage stands at the wall at 20 Health, the Boss stands still 150 pixels east in phase 1; no keep_alive
  still = true
  wr8('boss_x', 150); wr8(sym('boss_x') + 1, 0)
  hold(12, 30, true)
  reset_log(); prev_health = 20
  hold(12, 2, false)
  local h0 = rd8('ph_health')
  hold(12, 520, false)
  info('d_start_health', h0)
  info('d_end_health', rd8('ph_health'))
  info('d_boss_x', bx())
  info('d_bolts', #spawns)
  local amounts = {}
  for i, d in ipairs(drops) do amounts[i] = d.n end
  info('d_drops', table.concat(amounts, ','))
  info('d_drop_frames', frames_of(drops))
  -- (f) the mage casts every spell (lag measured while the boss fires): phase 1, then phase 2; the Boss is kept alive
  still = false
  reset_log()
  local lag0 = lag
  for _, health in ipairs({ 12, 6 }) do
    for round = 0, 5 do
      local n = 0
      while rd8('wpn_sel') ~= round % 4 and n < 6 do press(SELECT, 1); wait(3); n = n + 1 end
      for _ = 1, 4 do
        wr8('wpn_since_shot', 255); press(B, 1)
        hold(health, 20, true)
      end
    end
  end
  info('f_bolts', #spawns)
  info('f_lag', lag - lag0)
  info('f_lifecycle', lifecycle())
  -- (e) lightning (stuns_bosses false) next to the Boss: it does nothing to it, the attack goes on
  local n = 0
  while rd8('wpn_sel') ~= 3 and n < 6 do press(SELECT, 1); wait(3); n = n + 1 end
  info('e_sel', rd8('wpn_sel'))
  wr8('boss_x', 70); wr8(sym('boss_x') + 1, 0)
  hold(12, 10, true)
  reset_log()
  for _ = 1, 4 do
    wr8('wpn_since_shot', 255); press(B, 1); hold(12, 40, true)
  end
  info('e_lifecycle', lifecycle())
  info('e_state', rd8('boss_state') >> 5)
  hold(12, 300, true)
  info('e_bolts_after', #spawns)
  info('e_lifecycle_after', lifecycle())
  info('e_room', rd8('rl_index'))
  info('lag', lag)
  info('lag_frames', lagf)
  info('frames', frame)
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
