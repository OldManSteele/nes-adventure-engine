-- Task 10.7 part D3: the cycles of every main-loop pass of the arena ROM. One route of steps over frames (the routes of arena_enemies.lua and arena_hud.lua); every pass is recorded under the tag
-- that is current when it ends (a pass in which the Room or tf_mode changed goes to `load`). Per tag: `c_<tag>` the logic (frame_begin to frame_end), `t_<tag>` the frame (from the NMI that released
-- the pass to frame_end: the NMI with the audio tick, the split IRQ and the logic; above 29,780 is a lag), `b_<tag>` the cost of each loop routine in the dearest logic pass (entry to the return
-- address of its jsr, the bank checked), `n_<tag>` the live Enemies then. Tags: cap (60 idle passes, cellar), shoot (300 passes, rapid_fire fired while walking, the Enemies kept alive),
-- proj8 (the tag is kept from the 8-slot pool; since task 10.8 decision 37 it keeps the 4 Enemy projectile slots full), wchg / wchg_cap (SELECT presses, empty pool / cellar), pickup (armory), swing (spear and pickaxe, empty pool), swing_cap (pickaxe, cellar),
-- grapple (lasso Room), grapple_cap (cellar, no Grapple_Point), room_<name> (the Rooms with their natural Enemies). The Player's Health is topped up every frame.
-- Prepended by the test: SPEAR_ROW, RAPID_ROW (Temporary_Weapon rows), LASSO_SEL, GUNNER (Enemy definition index), START_HEALTH. Optional: PROFILE_TAG (a maintainer's profile run).
-- Used by test_arena_cycles.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function live()
  local n = 0
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then n = n + 1 end end
  return n
end
-- the routines of the loop and the bank that each is in ($8000 window: the banks 0, 2, 4 and 6 share the addresses, so a callback checks bank_r6; the loop itself is in bank 6; proj_draw and proj_draw_enemy are in bank 6 since task 10.8 part 4)
local routines = { { 'transition_frame', 2 }, { 'pt_hazard_damage', 6 }, { 'physics_step', 0 }, { 'camera_update', 2 }, { 'triggers_test', 2 }, { 'enemy_frame', 4 }, { 'spawn_frame', 6 },
                   { 'wpn_select', 0 }, { 'combat_frame', 0 }, { 'proj_draw', 6 }, { 'proj_draw_enemy', 6 }, { 'enemy_draw', 6 }, { 'pickup_frame', 6 }, { 'grapple_draw', 6 }, { 'swing_draw', 6 }, { 'pt_draw_hud', 6 }, { 'hud_update', 6 }, { 'pt_draw_box_at', 6 }, { 'pad_read_stable', 0 },
  { 'spawn_despawn', 6 }, { 'proj_update', 0, 0 }, { 'hit_slot', 0, 0 }, { 'eproj_update', 4 }, { 'swing_step', 0, 0 }, { 'wpn_frame', 0, 0 }, { 'wpn_try_fire', 0, 0 }, { 'proj_spawn', 0, 0 } }
local names, cost = {}, {}
local function measure(name, bank, retbank)
  retbank = retbank or 6
  local c = { sum = 0, from = nil, rets = {} }
  cost[name] = c
  names[#names + 1] = name
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= bank then return end
    c.from = cycles()
    local sp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((sp + 1) & 255), CPUMEM) + emu.read(0x100 + ((sp + 2) & 255), CPUMEM) * 256 + 1
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function()
        if c.from and (ret >= 0xA000 or rd8('bank_r6') == retbank) then c.sum = c.sum + (cycles() - c.from); c.from = nil end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
for _, r in ipairs(routines) do measure(r[1], r[2], r[3]) end
local tag, tags, order = 'none', {}, {}
local began, room_began, mode_began, nmi_rel = 0, 0, 0, 0
local nmi_sum, nmi_start, aud_sum, aud_start = 0, 0, 0, 0
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then nmi_rel = cycles(); nmi_sum = 0; aud_sum = 0 end; nmi_start = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() nmi_sum = nmi_sum + cycles() - nmi_start end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function() aud_start = cycles() end, emu.callbackType.exec, sym('audio_nmi'))
emu.addMemoryCallback(function() aud_sum = aud_sum + cycles() - aud_start end, emu.callbackType.exec, sym('audio_code_end') - 1)
local counts = {}
emu.addMemoryCallback(function()
  began = cycles(); room_began = rd8('rl_index'); mode_began = rd8('tf_mode')
  for _, c in pairs(cost) do c.sum = 0 end
end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  local t = tag
  if rd8('rl_index') ~= room_began or mode_began ~= 0 or rd8('tf_mode') ~= 0 then t = 'load' end
  if t == 'none' then return end
  local rec = tags[t]
  if not rec then rec = { c = {}, t = {}, best = -1 }; tags[t] = rec; order[#order + 1] = t end
  local cyc = cycles() - began
  local tot = cycles() - nmi_rel
  rec.c[#rec.c + 1] = cyc
  rec.t[#rec.t + 1] = tot
  rec.p = rec.p or {}
  local row = { tot = tot, nmi = nmi_sum, audio = aud_sum }
  for _, n in ipairs(names) do row[n] = cost[n].sum end
  rec.p[#rec.p + 1] = row
  if cyc > rec.best then
    rec.best = cyc
    local b = {}
    for _, n in ipairs(names) do b[#b + 1] = n .. '=' .. cost[n].sum end
    rec.b = table.concat(b, ',')
    rec.n = live()
  end
  counts[t] = (counts[t] or 0) + 1
end, emu.callbackType.exec, sym('frame_end'))
-- optional profile (a global PROFILE_TAG set before this script by a maintainer's run): cycles per (switchable bank, address) of every instruction executed while the `record` of that tag runs
local prof, last_key, last_cyc, prof_cb = {}, nil, 0, nil
local function prof_start()
  last_key = nil
  prof_cb = emu.addMemoryCallback(function(address)
    local now = cycles()
    if last_key then prof[last_key] = (prof[last_key] or 0) + (now - last_cyc) end
    local bank = 255
    if address < 0xA000 then bank = rd8('bank_r6') elseif address < 0xC000 then bank = rd8('bank_r7') end
    last_key = bank * 65536 + address
    last_cyc = now
  end, emu.callbackType.exec, 0x8000, 0xFFFF)
end
local function prof_stop() if prof_cb then emu.removeMemoryCallback(prof_cb, emu.callbackType.exec, 0x8000, 0xFFFF); prof_cb = nil end end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)
  add(0, function() tag = 'none'; poke(x, y); pad_now = 0 end)               -- the Player settles first: a Door needs `up` newly pressed while GROUNDED
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
local function settle(n) add(n, function() end) end
-- record n passes under tag t (the passes of Room loads go to `load`)
local function record(t, n)
  add(0, function() tag = t; counts[t] = 0; if PROFILE_TAG == t then prof_start() end end, function() return counts[t] >= n end)
  add(0, function() tag = 'none'; if PROFILE_TAG == t then prof_stop() end end)
end
local keep = nil                                           -- a function run every frame (keeps Health, Enemies, projectiles up)
local function press(mask, frames) add(0, function() pad_now = mask end); add(frames or 2, function() pad_now = 0 end) end
local function topup() wr8('ph_health', START_HEALTH) end
-- ===== the route
settle(40)
-- 1. the cap Room: four live Enemies
go(4, 186, 152, 0x08) -- Door up: yard -> cellar
add(0, function() keep = function() topup() end end)
add(0, function() end, function() return live() == 4 end)
settle(60)
record('cap', 60)
-- 2. shooting in the cellar: rapid_fire held, the Player walks left and right and fires, the Enemies are kept alive (health 3) so the pool stays at 4
local f = 0
add(0, function()
  wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 20)
  keep = function()
    f = f + 1
    topup(); wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 20)
    for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then wr8(sym('enemy_health') + i, 3) end end
    local dir = ((f // 40) % 2 == 0) and 0x02 or 0x01
    pad_now = dir | ((f % 6 < 3) and 0x40 or 0)
  end
end)
record('shoot', 300)
add(0, function() keep = function() topup() end; pad_now = 0 end)
-- 3. four Enemy projectiles live in every pass (the whole pool since task 10.8 decision 37; the tag proj8 is kept) (refreshed with age 0: the first-update tests run in every pass)
local kind = 1
add(0, function()
  kind = rd8(sym('enemy_param_table') + 1 + GUNNER * 8 + 3) + 1
  info('eproj_kind', kind)
end)
-- the 4 Enemy projectile slots (4 to 7 of proj.s; one byte a slot in each array) are kept full: a slot that the update freed (lifetime, wall, hit) gets a new projectile at once, at a fixed
-- point across the Room, flying left or right at 1.5 pixels a frame, so every pass has 4 live ones and a few in their first update (the hitbox and wall tests of the first update)
add(0, function()
  keep = function()
    topup()
    for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then wr8(sym('enemy_health') + i, 3) end end
    for k = 0, 3 do
      local s = 4 + k
      if rd8(sym('proj_kind') + s) == 0 then
        local x, y = (40 + k * 20) * 16, (120 + (k % 3) * 16) * 16
        wr8(sym('proj_kind') + s, kind); wr8(sym('proj_age') + s, 0)
        wr8(sym('proj_xlo') + s, x & 255); wr8(sym('proj_xhi') + s, x >> 8)
        wr8(sym('proj_ylo') + s, y & 255); wr8(sym('proj_yhi') + s, y >> 8)
        wr8(sym('proj_vx') + s, (k % 2 == 0) and 24 or 232); wr8(sym('proj_vy') + s, 0)
      end
    end
  end
end)
record('proj8', 60)
add(0, function() for k = 4, 7 do wr8(sym('proj_kind') + k, 0) end; keep = function() topup() end end)
settle(30)
-- 4. weapon changes in the cellar with four Enemies: SELECT through dynamite, pickaxe, lasso and back (Abilities by RAM write)
add(0, function() wr8('ability_mask', 0x38); wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0) end)
settle(30)
for k = 1, 4 do
  add(0, function() tag = 'wchg_cap'; counts['wchg_cap'] = counts['wchg_cap'] or 0 end)
  press(0x20, 2)
  add(14, function() end)
  add(0, function() tag = 'none' end)
  settle(8)
end
-- 5. a Swing in the cellar: pickaxe (Item_Ammo given), the Player beside the left Enemies
add(0, function() wr8('wpn_sel', 2); wr8(sym('wpn_ammo') + 1, 5); poke(60, 152); keep = function() topup(); wr8(sym('wpn_ammo') + 1, 5) end end)
settle(10)
for k = 1, 3 do
  add(0, function() tag = 'swing_cap'; counts['swing_cap'] = counts['swing_cap'] or 0 end)
  press(0x40, 2)
  add(18, function() end)
  add(0, function() tag = 'none' end)
  settle(10)
end
-- 7. back to the yard with the pool freed (leaving the cap Room), then the Rooms with their natural Enemies
add(0, function() keep = function() topup() end; wr8('wpn_sel', 0) end)
add(0, function() keep = function() topup(); for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end; for k = 4, 7 do wr8(sym('proj_kind') + k, 0) end end end)   -- and no Enemy shot in flight: one could knock the Player off the Door (engine fix list item 3 moved the cellar's shot timing)
add(0, function() poke(106, 152); pad_now = 0 end)          -- on the Door first, then a fresh UP (UP held while the Player is put on the Door does not open it)
add(4, function() poke(106, 152) end)
go(0, 106, 152, 0x08)
add(0, function() wr8('wpn_sel', 0) end)
-- an empty pool for the weapon change and pickup frames
add(0, function() keep = function() topup(); for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end end end)
settle(30)
add(0, function() wr8('wpn_sel', 0); wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0) end)
settle(10)
for k = 1, 4 do
  add(0, function() tag = 'wchg'; counts['wchg'] = counts['wchg'] or 0 end)
  press(0x20, 2)
  add(14, function() end)
  add(0, function() tag = 'none' end)
  settle(8)
end
-- pickup frames in the armory: rapid_fire (56,168), buckshot (104,168), lasso (152,168)
go(3, 232, 152, 0x01)
for _, p in ipairs({ { 56, 168 }, { 104, 168 }, { 152, 168 }, { 56, 168 } }) do
  add(0, function() tag = 'none'; poke(p[1] - 6, p[2] - 16) end)
  add(0, function() tag = 'pickup'; counts['pickup'] = counts['pickup'] or 0 end)
  add(14, function() end)
  add(0, function() tag = 'none' end)
  add(0, function() poke(16, 152) end)
  settle(12)
end
-- Swing frames with an empty pool: spear (Temporary_Weapon) and pickaxe
add(0, function() wr8('wpn_tmp_type', SPEAR_ROW); wr16('wpn_tmp_val', 5); poke(120, 152) end)
settle(6)
for k = 1, 3 do
  add(0, function() tag = 'swing'; counts['swing'] = counts['swing'] or 0 end)
  press(0x40, 2)
  add(12, function() end)
  add(0, function() tag = 'none'; wr16('wpn_tmp_val', 5) end)
  settle(8)
end
add(0, function() wr8('wpn_tmp_type', 255); wr8('wpn_sel', 2); wr8(sym('wpn_ammo') + 1, 5) end)
settle(6)
for k = 1, 3 do
  add(0, function() tag = 'swing'; counts['swing'] = counts['swing'] or 0 end)
  press(0x40, 2)
  add(12, function() end)
  add(0, function() tag = 'none'; wr8(sym('wpn_ammo') + 1, 5) end)
  settle(8)
end
add(0, function() wr8('wpn_sel', 0) end)
-- the Rooms with their natural Enemies, 120 passes each
local function room_run(name, room, x, y, pad, extra)
  go(room, x, y, pad)
  add(0, function() keep = function() topup() end; if extra then extra() end end)
  settle(30)
  record('room_' .. name, 120)
end
room_run('armory', 3, 232, 152, 0x01)
go(0, 24, 152, 0x02)
add(0, function() keep = function() topup() end end)   -- fix pass H1: the yard (the walker, 1 by 2 Tiles) is measured too
settle(30)
record('room_yard', 120)
room_run('range', 1, 24, 152, 0x02)
add(0, function() poke(250, 152) end)
record('room_range_far', 120)
go(0, 736, 152, 0x01)
room_run('tower', 2, 112, 24, 0x80)
add(0, function() poke(100, 152) end)
record('room_tower_floor', 120)
go(0, 112, 470, 0x00)
settle(10)
-- the lasso Room: the Lasso selected, B pulls the Player to the first Grapple_Point; the press frame is recorded
go(3, 232, 152, 0x01)
add(0, function() wr8('ability_mask', 0x10); wr8('wpn_sel', LASSO_SEL) end)
go(5, 232, 152, 0x01)
add(0, function() keep = function() topup() end; poke(104, 152); pad_now = 0x01 end)     -- engine fix list item 7: under the left end of L1 (to_ledge, x 112)
add(3, function() pad_now = 0 end)
settle(30)
for k = 1, 2 do
  if k == 2 then                                                                          -- the right end of L1, under the left end of L2 (to_flare, x 160), facing right
    add(0, function() poke(144, 104); pad_now = 0x01 end)
    add(2, function() pad_now = 0 end)
    settle(10)
  end
  add(0, function() tag = 'grapple'; counts['grapple'] = counts['grapple'] or 0 end)
  press(0x40, 2)
  add(0, function() end, function() return rd8('ph_state') ~= 9 end)
  add(10, function() end)
  add(0, function() tag = 'none' end)
  settle(10)
end
record('room_lasso', 120)
go(0, 24, 152, 0x02)
go(4, 186, 152, 0x08)
add(0, function() keep = function() topup() end end)
add(0, function() end, function() return live() == 4 end)
-- 6. a grapple press in the cellar (the Room has no Grapple_Point): Lasso selected
add(0, function() wr8('wpn_sel', LASSO_SEL); poke(100, 152) end)
settle(6)
for k = 1, 2 do
  add(0, function() tag = 'grapple_cap'; counts['grapple_cap'] = counts['grapple_cap'] or 0 end)
  press(0x40, 2)
  add(14, function() end)
  add(0, function() tag = 'none' end)
  settle(10)
end
add(0, function()
  if PROFILE_TAG then
    local t = {}
    for k, v in pairs(prof) do t[#t + 1] = k .. ':' .. v end
    info('prof', table.concat(t, ','))
  end
  for _, t in ipairs(order) do
    local rec = tags[t]
    if t == 'shoot' or t == 'proj8' or t == 'swing_cap' then
      local P = rec.p
      local keys = { 'tot', 'nmi', 'audio' }
      for _, n in ipairs(names) do keys[#keys + 1] = n end
      local mean = {}
      for _, k in ipairs(keys) do local sm = 0; for _, r in ipairs(P) do sm = sm + r[k] end; mean[#mean + 1] = k .. '=' .. (sm // #P) end
      info('pm_' .. t, #P .. ' ' .. table.concat(mean, ','))
      local idxs = {}
      for i = 1, #P do idxs[i] = i end
      table.sort(idxs, function(a, b) return P[a].tot > P[b].tot end)
      for w = 1, 5 do
        local r = P[idxs[w]]
        local v = {}
        for _, k in ipairs(keys) do v[#v + 1] = k .. '=' .. r[k] end
        info('pw' .. w .. '_' .. t, 'pass ' .. idxs[w] .. ' ' .. table.concat(v, ','))
      end
    end
    info('c_' .. t, table.concat(rec.c, ','))
    info('t_' .. t, table.concat(rec.t, ','))
    info('b_' .. t, rec.b)
    info('n_' .. t, rec.n)
  end
  finish()
end)
local idx, left, began_step = 1, nil, false
on_frame(function(fr)
  if fr > 12000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  if keep then keep() end
  local s = steps[idx]
  if not s then return true end
  if not began_step then left = s.wait; began_step = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began_step = false
end)
