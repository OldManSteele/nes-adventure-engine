-- Task 10.7 part D1: the Enemy and Swing stand-ins of the arena ROM (engine/src/arena_draw.c; since task 13.3 part F1 the Enemies are drawn by the OAM builder, oam_build.s, and since part F2 the Swing and the pickups too). The Enemy_Pool is set by RAM writes:
-- step `a` (four entries: right, left, free, two more), `free` (all four free), `cap` (all four live and on screen). `snap` lines hold the four pool entries
-- (state,xl,xyhi,yl,flags,def; separated by `;`), then `|` and the OAM entries 6 to 63 (the builder's entries after the Player's) as y/tile/attr/x, then `|` and the flicker counter after the build. The Player walks from the yard into the armory (three pickups, so the three pickups are drawn), the spear is
-- given by RAM writes (SPEAR_ROW, prepended by the test; the pickup path is test_arena_pickups.py), then B is pressed once and the whole OAM (y, x, attr, tile of the 64 entries) is written every frame (`sw_<n>`). Cycles of oam_build (enemy_draw until task 13.3 part F1), pickup_frame and swing_draw are measured from the entry of the routine to its return address (the jsr of tour.c) and written as cost_*.
-- Used by test_arena_draw.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function oam(n, k) return emu.read(sym('oam_buf') + n * 4 + k, CPUMEM) end
local function poke_player(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function enemy(i, def, x, y, flags)             -- a live (active) Enemy: Lifecycle_State 2 in the upper 3 bits
  local function w(name, v) wr8(sym(name) + i, v) end
  w('enemy_def', def); w('enemy_state', 0x40); w('enemy_timer', 0); w('enemy_xf', 0); w('enemy_xl', x & 255)
  w('enemy_xyhi', ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); w('enemy_yf', 0); w('enemy_yl', y & 255)
  w('enemy_vyl', 0); w('enemy_vyh', 0); w('enemy_health', 3); w('enemy_flags', flags); w('enemy_place', 0); w('enemy_hit', 0)
  w('enemy_aphase', 0); w('enemy_atimer', 0)
  for k = 0, 7 do wr8(sym('enemy_astate') + i * 8 + k, 0) end
end
local function free_all() for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end end
local function snap(name)
  local t, o = {}, {}
  for i = 0, 3 do
    local function r(n) return rd8(sym(n) + i) end
    t[#t + 1] = table.concat({ r('enemy_state'), r('enemy_xl'), r('enemy_xyhi'), r('enemy_yl'), r('enemy_flags'), r('enemy_def') }, ',')
  end
  for k = 6, 63 do o[#o + 1] = oam(k, 0) .. '/' .. oam(k, 1) .. '/' .. oam(k, 2) .. '/' .. oam(k, 3) end
  info('snap_' .. name, table.concat(t, ';') .. '|' .. table.concat(o, ' ') .. '|' .. rd8('oam_flicker'))
  info('cam_' .. name, rd16('rl_cam') .. ',' .. rd8('rl_type'))
end
local rows = {}
for d = 0, 1 do
  local a = sym('enemy_table') + 1 + d * 24
  rows[#rows + 1] = table.concat({ rd8(a + 4), rd8(a + 5), rd8(a + 6), rd8(a + 7) }, ',')   -- ER_W, ER_H, ER_OX, ER_OY
end
info('rows', table.concat(rows, ';'))
-- cycle cost of a routine called by jsr: entry to the return address
local cost = {}
local function measure(name)
  cost[name] = { n = 0, sum = 0, from = nil, armed = false }
  local c = cost[name]
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 6 then return end            -- the three are in code bank 6 (the builder's cold part runs in bank 0 at $8000 addresses too)
    c.from = cycles()
    if not c.armed then
      local sp = emu.getState()['cpu.sp']
      local ret = emu.read(0x100 + sp + 1, CPUMEM) + emu.read(0x100 + sp + 2, CPUMEM) * 256 + 1
      c.armed = true
      emu.addMemoryCallback(function()
        if c.from and rd8('bank_r6') == 6 then c.n = c.n + 1; c.sum = c.sum + (cycles() - c.from); c.last = cycles() - c.from; c.from = nil end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
measure('oam_build'); measure('pickup_frame'); measure('swing_draw')
local function reset_cost() for _, c in pairs(cost) do c.n = 0; c.sum = 0; c.last = nil end end
local function report(key) 
  local t = {}
  for _, name in ipairs({ 'oam_build', 'pickup_frame', 'swing_draw' }) do
    local c = cost[name]
    t[#t + 1] = name .. '=' .. (c.n > 0 and string.format('%d/%d/%d', c.sum, c.n, c.last) or '0/0/0')
  end
  info('cost_' .. key, table.concat(t, ','))
end
-- one record per pass of the main loop, at frame_end (the loop lags when a frame holds more than one NMI interval, so on_frame samples can repeat or lag one pass behind the OAM buffer)
local began, logging, swn, steady, empty = 0, false, 0, {}, {}
local placed, cam_last = nil, -1             -- the frame in which the four Enemies were written (after the Camera settled)
emu.addMemoryCallback(function() began = cycles() end, emu.callbackType.exec, sym('frame_begin'))
local pending = nil              -- part E2: the `cap` snapshot is taken at frame_end, when the pool and the OAM buffer belong to the same pass (a Patrol turning round made them differ by one pass)
emu.addMemoryCallback(function()
  if pending then snap(pending); pending = nil end
  local d = cycles() - began
  if f_now and placed and f_now >= placed and f_now < placed + 5 then steady[#steady + 1] = d end
  if f_now and f_now >= 22 and f_now < 26 then empty[#empty + 1] = d end
  if logging and swn < 20 then
    local t = { swn, rd8('wpn_swing_phase'), rd8('wpn_fire_id'), rd8('ph_flags'), rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd8('ph_hbx'), rd8('ph_hby'), rd8('ph_hbw'), rd8('ph_hbh'), rd16('rl_cam') }
    for n = 0, 63 do t[#t + 1] = oam(n, 0); t[#t + 1] = oam(n, 3); t[#t + 1] = oam(n, 2); t[#t + 1] = oam(n, 1) end
    info('sw_' .. swn, table.concat(t, ','))
    swn = swn + 1
  end
end, emu.callbackType.exec, sym('frame_end'))
local offset = nil                                              -- the frames before the armory is loaded do not count: the steps below use f - offset (20 at the frame after the armory is loaded)
on_frame(function(f0)
  if not offset then
    if f0 == 10 then poke_player(232, 152); pad_now = 0x01 end       -- yard east -> armory west
    if f0 > 10 and rd8('rl_index') == 3 and rd8('tf_mode') == 0 then offset = f0 - 19; pad_now = 0 end
    if f0 > 600 then expect_true('the armory was reached', false, tostring(rd8('rl_index'))); finish(); return true end
    return
  end
  local f = f0 - offset
  f_now = f
  if f == 20 then poke_player(200, 152); wr8('wpn_tmp_type', SPEAR_ROW); wr16('wpn_tmp_val', 5) end     -- the spear, 5 uses, away from the pickups
  if f == 26 then
    local cam = rd16('rl_cam')
    enemy(0, 0, cam + 60, 140, 0); enemy(1, 1, cam + 120, 100, 1); enemy(3, 1, cam + 600, 140, 0)   -- pool of 4 (task 10.8): entry 2 free, entry 3 far to the right
    wr8(sym('enemy_state') + 2, 0)
  end
  if f == 28 then snap('a') end
  if f == 30 then free_all() end
  if f == 32 then snap('free'); report('free') end
  local cam_now = rd16('rl_cam')
  if f >= 34 and not placed and cam_now == cam_last then                    -- the Camera has settled (its easing depends on how many frames lagged), so the Enemies stay on screen
    placed = f
    for i = 0, 3 do enemy(i, i % 2, cam_now + 20 + 40 * i, 140, i % 2) end
    reset_cost()
  end
  cam_last = cam_now
  if placed and f == placed + 5 then pending = 'cap'; report('cap'); reset_cost() end
  if placed and f == placed + 5 then info('loop_cap', table.concat(steady, ',')); info('loop_empty', table.concat(empty, ',')) end
  if placed and f == placed + 10 then pad_now = 0x40; logging = true end
  if placed and f == placed + 11 then pad_now = 0 end
  if logging and swn >= 20 then finish(); return true end
  if f > 300 then finish(); return true end
end)
