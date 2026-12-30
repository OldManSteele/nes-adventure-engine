-- Task 15 part B3: every hud_update pass around a weapon change in the slice game ROM, with 4 Enemies on screen. Prelude from the test: HU_ENTRY (address of hud_update), HU_END (hud_update_end), HU_BANK
-- (code bank of both). The route: the title, START, the street. The Enemies are poked into the 4 pool slots (as dust_enemy_oam.lua) on the right of the screen. The scenarios (each a number of frames, one
-- hud_update call a frame): `change` (wpn_sel 0 to 1), `back` (1 to 0), `again` (0 to 2), `both` (wpn_sel and the Temporary_Weapon in one frame), `quiet` (nothing).
-- Info per scenario: pass costs "c1,c2,..." (cycles of the call with the NMIs inside it taken out, the rts included), s_NAME = hud_dirty before each pass, u_NAME = hud_units of each pass, and the nametable
-- tiles of the weapon icon (2 x 2) and the meter (2): t_NAME after the scenario, f_NAME after each frame (';'), w_NAME = wpn_sel, hud_mrow, hud_mk, hud_mv, live Enemies; hurt = frames in which the Player lost Health.
local pad_now = 0
emu.addEventCallback(function() emu.setInput({ start = pad_now & 0x10 ~= 0 }, 0) end, emu.eventType.inputPolled)
local t0, nmi_acc, nmi_t0 = nil, 0, 0
local costs, dirt, units, ftiles = {}, {}, {}, {}
local hurt = 0
emu.addMemoryCallback(function() nmi_t0 = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() nmi_acc = nmi_acc + (cycles() - nmi_t0 + 6) end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function()
  if rd8('bank_r6') ~= HU_BANK then return end
  t0 = cycles(); nmi_acc = 0; dirt[#dirt + 1] = rd8('hud_dirty')
end, emu.callbackType.exec, HU_ENTRY)
emu.addMemoryCallback(function()
  if not t0 then return end
  costs[#costs + 1] = cycles() - t0 - nmi_acc + 6; units[#units + 1] = rd8('hud_units'); t0 = nil
end, emu.callbackType.exec, HU_END)
local function poke_enemies()
  local cam = rd16('rl_cam')
  for i = 0, 3 do
    local x, y = cam + 130 + i * 28, 150
    wr8(sym('enemy_def') + i, 0); wr8(sym('enemy_state') + i, 0x40); wr8(sym('enemy_timer') + i, 0); wr8(sym('enemy_xf') + i, 0); wr8(sym('enemy_xl') + i, x & 255)
    wr8(sym('enemy_xyhi') + i, ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); wr8(sym('enemy_yf') + i, 0); wr8(sym('enemy_yl') + i, y & 255)
    wr8(sym('enemy_vyl') + i, 0); wr8(sym('enemy_vyh') + i, 0); wr8(sym('enemy_health') + i, 30); wr8(sym('enemy_flags') + i, 0); wr8(sym('enemy_place') + i, 0); wr8(sym('enemy_hit') + i, 0)
    wr8(sym('enemy_aphase') + i, 0); wr8(sym('enemy_atimer') + i, 0)
  end
  for k = 0, 31 do wr8(sym('enemy_astate') + k, 0) end
end
local function live() local n = 0 for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then n = n + 1 end end return n end
local function tiles()
  local o = {}
  for _, rc in ipairs({ { 2, 1 }, { 2, 2 }, { 3, 1 }, { 3, 2 }, { 3, 3 }, { 3, 4 } }) do o[#o + 1] = ppu_read(0x2000 + rc[1] * 32 + rc[2]) end
  return table.concat(o, ',')
end
local SCEN = {
  { 'quiet',  function() end, 8 },
  { 'change', function() wr8('wpn_sel', 1) end, 8 },
  { 'back',   function() wr8('wpn_sel', 0) end, 8 },
  { 'again',  function() wr8('wpn_sel', 2) end, 8 },
  { 'home',   function() wr8('wpn_sel', 0) end, 8 },
  { 'tmp_on', function() wr8('wpn_tmp_type', TMP_ROW); wr16(sym('wpn_tmp_val'), 20) end, 8 },
  { 'tmp_change', function() wr8('wpn_sel', 1) end, 8 },
  { 'tmp_back', function() wr8('wpn_sel', 0) end, 8 },
  { 'tmp_lasso', function() wr8('wpn_sel', 2) end, 8 },
  { 'tmp_off', function() wr8('wpn_sel', 0); wr8('wpn_tmp_type', 255) end, 8 },
}
local st, t, si, wt = 'title', 0, 0, 0
local function start(i) costs, dirt, units, ftiles = {}, {}, {}, {}; wt = 0; SCEN[i][2]() end
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 60 then
      st = 'run'; t = 0; si = 1; poke_enemies(); wr8('ph_health', 20); start(1)
    end
  elseif st == 'run' then
    wt = wt + 1
    if rd8('ph_health') ~= rd8('player_health_max') then hurt = hurt + 1 end
    wr8('ph_health', rd8('player_health_max'))
    ftiles[#ftiles + 1] = tiles()
    if wt >= SCEN[si][3] then
      local n = SCEN[si][1]
      info('c_' .. n, table.concat(costs, ','))
      info('s_' .. n, table.concat(dirt, ','))
      info('u_' .. n, table.concat(units, ','))
      info('t_' .. n, tiles())
      info('f_' .. n, table.concat(ftiles, ';'))
      info('w_' .. n, rd8('wpn_sel') .. ',' .. rd8('hud_mrow') .. ',' .. rd8('hud_mk') .. ',' .. rd8('hud_mv') .. ',' .. live())
      si = si + 1
      if si > #SCEN then info('hurt', hurt); finish(); return true end
      start(si)
    end
  end
end)
