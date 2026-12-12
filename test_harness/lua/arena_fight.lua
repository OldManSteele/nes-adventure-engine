-- Task 10.8 part 5: a 5-minute scripted fight in the cap Room (`cellar`, 4 Enemies) of the arena ROM. FIGHT_FRAMES (18,000 NTSC frames) from the first arrival in the cellar. The Player keeps firing
-- (B in bursts), walks left and right, jumps now and then and presses SELECT every 120 frames (a Special_Item cycle: dynamite, pickaxe, lasso, back; the Temporary_Weapon rapid_fire is present in every
-- other 600 frames, else the Main_Weapon); Health and Item_Ammo are topped up. The Enemies are not kept alive: they die and are filled in from the queue. When the pool is empty (all defeated), or the
-- cycle has run LEAVE_AFTER frames, or at most LEAVE_AT live Enemies are left and no placement is queued (the pool cannot be filled again), the Player leaves through the Door to the yard and enters the cellar again (all 7 placements armed again).
-- Prepended by the test: FIGHT_FRAMES, PLACEMENTS (placements of the cellar), RAPID_ROW, START_HEALTH, LEAVE_AFTER, LEAVE_AT, UNOWNED (a table of RAM addresses that no segment, the software stack or the hardware stack uses), POOL (Max_Active_Enemies),
-- ASTATE_SIZE (Archetype_State bytes an entry).
-- Checked at the end of every main-loop pass (frame_end: the pools are consistent then; a Room load pass is skipped) and reported as info keys; the test asserts them. Used by test_arena_fight.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local KIND_MAX = rd8(sym('projectile_table'))          -- the projectile_table's entry count (u8 first byte, fixed bank): the kinds are 1 to this
local ES, EP, PK = sym('enemy_state'), sym('enemy_place'), sym('proj_kind')
local function live()
  local n = 0
  for i = 0, POOL - 1 do if rd8(ES + i) ~= 0 then n = n + 1 end end
  return n
end
-- ===== violations: name -> { count, first description }
local viol, viol_order = {}, {}
local function bad(name, msg)
  local v = viol[name]
  if not v then v = { 0, msg }; viol[name] = v; viol_order[#viol_order + 1] = name end
  v[1] = v[1] + 1
end
-- the cost of each loop routine in the dearest pass of a class (the measure of arena_cycles.lua, with explode_frame of bank 2 added): classes dyn (dynamite selected), spawn (the pool grew), other
local CPUMEM = emu.memType.nesMemory
local routines = { { 'transition_frame', 2 }, { 'pt_hazard_damage', 6 }, { 'physics_step', 0 }, { 'camera_update', 2 }, { 'triggers_test', 2 }, { 'enemy_frame', 4 }, { 'spawn_frame', 6 },
                   { 'wpn_select', 0 }, { 'combat_frame', 0 }, { 'proj_draw', 6 }, { 'proj_draw_enemy', 6 }, { 'enemy_draw', 6 }, { 'pickup_frame', 6 }, { 'grapple_draw', 6 }, { 'swing_draw', 6 },
                   { 'pt_draw_hud', 6 }, { 'pt_draw_box_at', 6 }, { 'pad_read_stable', 0 }, { 'explode_frame', 2 } }
local names, cost = {}, {}
local function measure(name, bank)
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
        if c.from and (ret >= 0xA000 or rd8('bank_r6') == 6) then c.sum = c.sum + (cycles() - c.from); c.from = nil end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
for _, r in ipairs(routines) do if SYM[r[1]] or SYM['_' .. r[1]] then measure(r[1], r[2]) end end
local dear = {}
local function breakdown() local b = {} for _, n in ipairs(names) do b[#b + 1] = n .. '=' .. cost[n].sum end return table.concat(b, ',') end
-- ===== the per-pass bookkeeping (frame_begin / frame_end), the cycle recording of arena_cycles.lua (a pass of a Room or tf_mode change is `load`)
local began, room_began, mode_began, nmi_rel = 0, 0, 0, 0
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then nmi_rel = cycles() end end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function()
  began = cycles(); room_began = rd8('rl_index'); mode_began = rd8('tf_mode')
  for _, c in pairs(cost) do c.sum = 0 end
end, emu.callbackType.exec, sym('frame_begin'))
-- the per-entry byte arrays of the Enemy pool (one byte an entry) and of the projectile pool (8 slots)
local EARR = { 'enemy_def', 'enemy_timer', 'enemy_xf', 'enemy_xl', 'enemy_xyhi', 'enemy_yf', 'enemy_yl', 'enemy_vyl', 'enemy_vyh', 'enemy_health', 'enemy_flags', 'enemy_place', 'enemy_hit', 'enemy_aphase', 'enemy_atimer' }
local PARR = { 'proj_age', 'proj_xlo', 'proj_xhi', 'proj_ylo', 'proj_yhi', 'proj_vx', 'proj_vy' }
local ASTATE = ASTATE_SIZE
local prev_e, prev_p = {}, {}                          -- the bytes of a free entry in the previous pass (nil: the entry was live or no pass was seen)
local function e_bytes(i)
  local t = {}
  for k, n in ipairs(EARR) do t[k] = rd8(sym(n) + i) end
  for k = 0, ASTATE - 1 do t[#t + 1] = rd8(sym('enemy_astate') + i * ASTATE + k) end
  return t
end
local function p_bytes(s)
  local t = {}
  for k, n in ipairs(PARR) do t[k] = rd8(sym(n) + s) end
  return t
end
local function same(a, b) for k = 1, #a do if a[k] ~= b[k] then return false, k end end return true end
-- an entry or slot that was given a non-zero state/kind since the last pass was used (and may have been freed again) inside the pass: its bytes may differ from the last pass without a stray write
local used_e, used_p = {}, {}
emu.addMemoryCallback(function(a, v) if v ~= 0 then used_e[a - ES] = true end end, emu.callbackType.write, ES, ES + POOL - 1)
emu.addMemoryCallback(function(a, v) if v ~= 0 then used_p[a - PK] = true end end, emu.callbackType.write, PK, PK + 7)
local over_pending, over_keys, last_n = nil, {}, 0
local passes, cell, cell_cap, over_cell, over_other, max_t, max_t_cell, max_t_other, load_n = 0, 0, 0, 0, 0, 0, 0, 0, 0
local max_live, max_eproj, max_pproj, cap_hist = 0, 0, 0, {}
local over_list, digest = {}, 0
local queue_seen, queue_max_live = 0, 0
emu.addMemoryCallback(function()
  if frame_number() < 40 then return end                -- the boot passes (the first frames before the route starts)
  local t = cycles() - nmi_rel
  local room = rd8('rl_index')
  local load = (room ~= room_began) or mode_began ~= 0 or rd8('tf_mode') ~= 0
  passes = passes + 1
  if load then
    load_n = load_n + 1
    prev_e, prev_p = {}, {}
    return
  end
  -- cycles
  if t > max_t then max_t = t end
  if t > 29780 then
    if room == 4 then over_cell = over_cell + 1; if t > max_t_cell then max_t_cell = t end
    else over_other = over_other + 1; if t > max_t_other then max_t_other = t end end
    over_list[#over_list + 1] = room .. ':' .. t
    over_pending = t
  end
  -- (1) the Enemy pool
  local n, states = 0, 0
  for i = 0, POOL - 1 do
    local s = rd8(ES + i)
    if s ~= 0 then n = n + 1 end
    states = states * 7 + (s >> 5)
    if (s >> 5) > 5 then bad('state_range', 'entry ' .. i .. ' state ' .. s) end
    if (s >> 5) == 0 and s ~= 0 then bad('free_with_behavior', 'entry ' .. i .. ' state ' .. s) end
  end
  if n > max_live then max_live = n end
  if room == 4 then
    local cls = (n > last_n) and 'spawn' or (rd8('wpn_sel') == 1 and 'dyn' or 'other')
    if not dear[cls] or t > dear[cls][1] then dear[cls] = { t, breakdown() .. ',live=' .. n } end
  end
  if over_pending then
    local ex = (cost['explode_frame'] and cost['explode_frame'].sum > 0) and 'explosion' or 'no_explosion'
    local key = ex .. ' ' .. ((n > last_n) and 'spawn' or 'no_spawn') .. ' ' .. (rd8('wpn_tmp_type') == 255 and 'pistol' or 'rapid_fire')
    local r = over_keys[key]
    if not r then r = { 0, 0 }; over_keys[key] = r end
    r[1] = r[1] + 1; if over_pending > r[2] then r[2] = over_pending end
    over_pending = nil
  end
  last_n = n
  if n > POOL then bad('pool_over_cap', n .. ' live') end
  if room == 4 then
    cell = cell + 1
    if n == POOL then cell_cap = cell_cap + 1 end
    cap_hist[n] = (cap_hist[n] or 0) + 1
  end
  -- free entries are unchanged while free (the engine writes the bytes of an entry only when it spawns there); live entries have a placement
  local owned = {}
  for i = 0, POOL - 1 do
    if rd8(ES + i) == 0 then
      local b = e_bytes(i)
      if prev_e[i] then
        local ok, k = same(prev_e[i], b)
        if not ok and not used_e[i] then bad('free_entry_changed', 'entry ' .. i .. ' byte ' .. k) end
      end
      prev_e[i] = b
    else
      prev_e[i] = nil
      local pl = rd8(EP + i)
      owned[pl] = (owned[pl] or 0) + 1
      if pl >= PLACEMENTS then bad('live_place_range', 'entry ' .. i .. ' placement ' .. pl) end
    end
  end
  for pl, c in pairs(owned) do if c > 1 then bad('placement_owned_twice', 'placement ' .. pl) end end
  -- sp_queue: 0xFF or a valid placement index, no duplicates, none owned by a live Enemy
  local seen, q_n = {}, 0
  for k = 0, 7 do
    local v = rd8(sym('sp_queue') + k)
    if v ~= 0xFF then
      q_n = q_n + 1
      if v >= PLACEMENTS then bad('queue_invalid', 'slot ' .. k .. ' value ' .. v) end
      if seen[v] then
        local qs, es = {}, {}
        for kk = 0, 7 do qs[#qs + 1] = rd8(sym('sp_queue') + kk) end
        for i = 0, POOL - 1 do es[#es + 1] = string.format('%02x/%d/%d', rd8(ES + i), rd8(EP + i), rd8(sym('enemy_flags') + i)) end
        bad('queue_duplicate', 'placement ' .. v .. ' frame ' .. frame_number() .. ' queue ' .. table.concat(qs, ' ') .. ' entries ' .. table.concat(es, ' ') .. ' armed ' .. rd8('sp_armed') .. ' win ' .. rd8('sp_win') .. ',' .. rd8(sym('sp_win') + 1))
      end
      seen[v] = true
      if owned[v] then bad('queue_owned_by_live', 'placement ' .. v) end
    end
  end
  if q_n > 0 then queue_seen = queue_seen + 1 end
  -- (2) the projectile pools: slots 0 to 3 the Player's, 4 to 7 the Enemy's
  local pl_n, ep_n = 0, 0
  for s = 0, 7 do
    local k = rd8(PK + s)
    if k > KIND_MAX then bad('proj_kind_range', 'slot ' .. s .. ' kind ' .. k) end
    if k ~= 0 then if s < 4 then pl_n = pl_n + 1 else ep_n = ep_n + 1 end
    else
      local b = p_bytes(s)
      if prev_p[s] then
        local ok, kk = same(prev_p[s], b)
        if not ok and not used_p[s] then bad('free_slot_changed', 'slot ' .. s .. ' byte ' .. kk) end
      end
      prev_p[s] = b
    end
    if k ~= 0 then prev_p[s] = nil end
  end
  if pl_n > max_pproj then max_pproj = pl_n end
  if ep_n > max_eproj then max_eproj = ep_n end
  if pl_n > 4 then bad('player_proj_over_4', pl_n .. ' live') end
  if ep_n > 4 then bad('enemy_proj_over_4', ep_n .. ' live') end
  -- (3) the RAM that no segment owns (zero page gaps, the stack page below the hardware stack, the bytes after the last segment) stays 0
  for _, a in ipairs(UNOWNED) do
    local v = emu.read(a, emu.memType.nesMemory)
    if v ~= 0 then bad('unowned_ram_written', string.format('$%04X = %02X', a, v)) end
  end
  used_e, used_p = {}, {}
  digest = (digest * 31 + states + n * 3 + q_n * 5 + ep_n * 7 + pl_n * 11 + (t & 0xFFFF)) & 0xFFFFFFFF
end, emu.callbackType.exec, sym('frame_end'))
-- (5) a BRK (the B flag of the pushed status in the IRQ handler), a reset, an NMI error
if SYM['irq'] then
  emu.addMemoryCallback(function()
    local sp = emu.getState()['cpu.sp']
    local p = emu.read(0x100 + ((sp + 1) & 255), emu.memType.nesMemory)
    if p & 0x10 ~= 0 then bad('brk', 'BRK in frame ' .. frame_number()) end
  end, emu.callbackType.exec, sym('irq'))
end
emu.addEventCallback(function() bad('reset', 'the emulator reset in frame ' .. frame_number()) end, emu.eventType.reset)
-- ===== the route: a state machine run every frame
local st, st_n = 'enter', 0                            -- enter: Door from the yard; fight; leave: Door out of the cellar
local fight_start, door_n, cycle_frames = nil, 0, 0
local last_nmi = nil
local entries, leave_reasons = 0, { empty = 0, timeout = 0, few = 0, other = 0 }
local function in_cellar() return rd8('rl_index') == 4 and rd8('tf_mode') == 0 end
local function topup()
  wr8('ph_health', START_HEALTH)
  wr8('ability_mask', 0x38)
  for k = 0, 5 do wr8(sym('wpn_ammo') + k, 5) end
end
local function fight_pad(f)
  local dir = ((f // 45) % 2 == 0) and 0x02 or 0x01
  local fire = ((f % 12) < 8) and 0x40 or 0                       -- bursts: 8 frames held, 4 released (the Weapon's fire_interval gates the shots)
  local jump = ((f % 90) < 3) and 0x80 or 0
  local sel = ((f % 120) < 2) and 0x20 or 0
  return dir | fire | jump | sel
end
local function wpn_feed(f)
  if (f // 600) % 2 == 0 then wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 20) else wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0) end
end
local function where_leave()
  local n = live()
  if n == 0 then return 'empty' end
  if cycle_frames >= LEAVE_AFTER then return 'timeout' end
  if n <= LEAVE_AT then                                   -- fewer than the cap and no placement queued: the pool cannot be refilled in this cycle
    for k = 0, 7 do if rd8(sym('sp_queue') + k) ~= 0xFF then return nil end end
    return 'few'
  end
  return nil
end
on_frame(function(f)
  -- (5) the game keeps running: the NMI counter advances every frame
  local nf = rd8('nmi_frames')
  if f < 40 then last_nmi = nf; return end
  if last_nmi ~= nil and nf == last_nmi then bad('nmi_frames_stuck', 'frame ' .. f) end
  last_nmi = nf
  if rd8('nmi_errors') ~= 0 then bad('nmi_errors', 'frame ' .. f) end
  if fight_start and f >= fight_start + FIGHT_FRAMES then
    pad_now = 0
    info('frames_fight', f - fight_start)
    info('passes', passes); info('load_passes', load_n)
    info('cell_passes', cell); info('cell_cap_passes', cell_cap)
    local h = {}
    for k = 0, POOL do h[#h + 1] = k .. ':' .. (cap_hist[k] or 0) end
    info('cell_hist', table.concat(h, ','))
    info('max_live', max_live); info('max_eproj', max_eproj); info('max_pproj', max_pproj)
    info('over_cell', over_cell); info('over_other', over_other)
    info('max_t', max_t); info('max_t_cell', max_t_cell); info('max_t_other', max_t_other)
    info('queue_passes', queue_seen)
    info('entries', entries)
    info('leave_empty', leave_reasons.empty); info('leave_timeout', leave_reasons.timeout); info('leave_few', leave_reasons.few); info('leave_other', leave_reasons.other)
    info('digest', digest)
    local v = {}
    for _, name in ipairs(viol_order) do v[#v + 1] = name .. ' x' .. viol[name][1] .. ' (' .. viol[name][2] .. ')' end
    info('violations', table.concat(v, '; '))
    info('over_list', table.concat(over_list, ','))
    local ok_ = {}
    for k, r in pairs(over_keys) do ok_[#ok_ + 1] = k .. ': ' .. r[1] .. ' max ' .. r[2] end
    table.sort(ok_)
    for k, v in pairs(dear) do info('dear_' .. k, v[1] .. ' ' .. v[2]) end
    info('over_keys', table.concat(ok_, ' | '))
    finish()
    return true
  end
  if f > FIGHT_FRAMES + 3000 then bad('route_timeout', 'state ' .. st); finish(); return true end
  if rd8('ph_state') == 6 then bad('player_dead', 'frame ' .. f) end
  if fight_start == nil and f < 40 then return end
  if st == 'enter' then
    pad_now = 0
    if in_cellar() then
      st = 'fight'; st_n = 0; cycle_frames = 0; entries = entries + 1
      if not fight_start then fight_start = f end
      return
    end
    if rd8('tf_mode') ~= 0 then return end
    st_n = st_n + 1
    if rd8('rl_index') ~= 0 then                          -- elsewhere (not expected): go back to the yard's side
      if st_n % 60 == 1 then poke(106, 152) end
      if st_n % 60 == 5 then pad_now = 0x08 end
      return
    end
    topup(); topup()
    if st_n % 8 == 1 then poke(186, 152); pad_now = 0 elseif st_n % 8 == 5 then pad_now = 0x08 end
  elseif st == 'fight' then
    topup()
    if not in_cellar() then
      if rd8('tf_mode') == 0 then leave_reasons.other = leave_reasons.other + 1; st = 'enter'; st_n = 0 end
      return
    end
    st_n = st_n + 1
    if live() == POOL or st_n > 90 then cycle_frames = cycle_frames + 1 end    -- the timeout runs from the first full pool
    wpn_feed(f)
    pad_now = fight_pad(f)
    local why = where_leave()
    if why and st_n > 30 then leave_reasons[why] = leave_reasons[why] + 1; st = 'leave'; st_n = 0; door_n = 0; wr8('wpn_sel', 0) end
  elseif st == 'leave' then
    topup()
    wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0)
    for k = 4, 7 do wr8(PK + k, 0) end                    -- no Enemy shot in flight that could knock the Player off the Door
    if not in_cellar() then
      if rd8('tf_mode') == 0 and rd8('rl_index') == 0 then st = 'enter'; st_n = 0; pad_now = 0 end
      return
    end
    door_n = door_n + 1
    if door_n % 8 == 1 then poke(106, 152); pad_now = 0 elseif door_n % 8 == 5 then pad_now = 0x08 end
  end
end)
