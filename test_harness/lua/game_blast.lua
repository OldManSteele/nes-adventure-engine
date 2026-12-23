-- Task 15 part B2: the Dynamite of the game ROM (`nesbuild build games/dust_and_iron --game`) detonates and the explosion is drawn. A New Game from the title, then the Player stands in the street at X0 (Room pixels; ph_x is
-- written, the floor is the start's), the Dynamite Ability, dynamite_blast (wpn_sel DYN_SEL) and 3 sticks of Item_Ammo are written (RAM writes, as other tests give a weapon), the Enemy_Pool is kept empty so that nothing
-- is hit, and B is pressed once. From that pass on, `f_<n>` (n = 1 to NPASS) = Player projectile slot 0 (kind:x,y in Room pixels), the explosion entries (y/x/tile/attr: the OAM entries with Tile $5B in palette 1),
-- cam_x, vcam_y, ph_paused, rl_index. With PAUSE = 1, START is pressed on the 3rd explosion pass and again 20 passes later. X0, DYN_SEL, DYN_ABILITY (byte 0 of ability_mask), NPASS, PAUSE and KEEP are put in front by test_game_blast.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function ex_entries()
  local o = {}
  for k = 0, 63 do
    local a = sym('oam_buf') + k * 4
    if emu.read(a, CPUMEM) ~= 255 and emu.read(a + 1, CPUMEM) == 0x5B and (emu.read(a + 2, CPUMEM) & 3) == 1 then
      o[#o + 1] = emu.read(a, CPUMEM) .. '/' .. emu.read(a + 3, CPUMEM) .. '/' .. emu.read(a + 1, CPUMEM) .. '/' .. emu.read(a + 2, CPUMEM)
    end
  end
  return o
end
local function empty()
  if KEEP == 1 then wr8('ph_health', 20) else for i = 0, 7 do wr8(sym('enemy_state') + i, 0) end end      -- KEEP = 1: the Enemies stay (the Player is kept alive), for the cycle count
end
local st, t, n, started = 'title', 0, 0, nil
-- the cycles of every main-loop pass (NMI release to frame_end; 29,780 is one frame) from the throw on: `maxpass` the longest, `over` the passes above 29,780, `maxex` the longest while the explosion is drawn
local q_rel, q_max, q_over, q_maxex, q_ex = 0, 0, 0, 0, false
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then q_rel = cycles() end end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function()
  if st ~= 'rec' then return end
  local tot = cycles() - q_rel
  if tot > q_max then q_max = tot end
  if tot > 29780 then q_over = q_over + 1 end
  if q_ex and tot > q_maxex then q_maxex = tot end
end, emu.callbackType.exec, sym('frame_end'))
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('the game became active', false, st); finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'setup'; t = 0 end
  elseif st == 'setup' then
    empty()
    if t == 1 then
      wr8('ph_x', 0); wr16(sym('ph_x') + 1, X0); wr16('ph_vx', 0)
      wr8('ability_mask', DYN_ABILITY); wr8('wpn_sel', DYN_SEL); wr8(sym('wpn_ammo') + DYN_SEL - 1, 3)
    end
    if t == 40 then pad_now = 0x40 end
    if t == 42 then pad_now = 0; st = 'rec'; t = 0 end
  elseif st == 'rec' then
    empty()
    n = n + 1
    local o = ex_entries()
    q_ex = #o > 0
    if not started and #o > 0 then started = n end
    if PAUSE == 1 and started and n == started + 2 then pad_now = 0x10 end
    if PAUSE == 1 and started and n == started + 3 then pad_now = 0 end
    if PAUSE == 1 and started and n == started + 22 then pad_now = 0x10 end
    if PAUSE == 1 and started and n == started + 23 then pad_now = 0 end
    local px = (rd8(sym('proj_xhi')) << 4) | (rd8(sym('proj_xlo')) >> 4)
    local py = (rd8(sym('proj_yhi')) << 4) | (rd8(sym('proj_ylo')) >> 4)
    info('f_' .. n, table.concat({ rd8(sym('proj_kind')), px, py }, ':') .. '|' .. table.concat(o, ' ') .. '|' .. rd16('cam_x') .. ',' .. rd16('vcam_y') .. ',' .. rd8('ph_paused') .. ',' .. rd8('rl_index') .. ',' .. rd8('ph_state'))
    if n >= NPASS then info('maxpass', q_max); info('over', q_over); info('maxex', q_maxex); finish(); return true end
  end
end)
