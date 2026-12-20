-- Task 13.1 part D: the Weapon_Meter of the --hud ROM. The nametable Tiles of rows 2 and 3 (64 Tiles from $2040) are recorded together with the weapon state as
-- s_<name> = "wpn_sel,wpn_tmp_type,wpn_tmp_val,ammo0..ammo5|tiles" after New Game, after each test action (START steps hud_act, B does it, SELECT is wpn_select), after
-- values poked into the weapon state (uses, frames of a timed Temporary_Weapon, Item_Ammo: 0, 9, 10, 99, 100, 255), after expiry and after a Fade_Transition. Also per frame over the whole
-- run: the ring occupancy, `hud_units` and the NMI's data bytes; the cycles of hud_update (steady with the Main_Weapon (blank), steady with a timed Temporary_Weapon, a meter redraw, a meter redraw
-- from Item_Ammo). Prepended by the test: AREA_R0, AREA_R1 (the CHR banks, as hud_boot.lua), scroll_check.lua.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = rom_area_r0, area_r1 = rom_area_r1 }
local intro_frames = 0
on_exec("split_nmi_done", function()
  if frame_number() < 30 then SC.reset(); return end
  if rd8('fd_phase') == 2 then intro_frames = intro_frames + 1; SC.reset(); return end
  SC.expect{ x = rd8("camera_x"), y = rd8("camera_y"), nt = rd8("camera_nt"), second = rd8("spl_d") }
end)
local function rows()
  local t = {}
  for i = 0, 63 do t[#t + 1] = ppu_read(0x2040 + i) end
  return table.concat(t, ',')
end
local function wstate()
  local t = { rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val') }
  for i = 0, 5 do t[#t + 1] = rd8(sym('wpn_ammo') + i) end
  t[#t + 1] = rd8('ability_mask'); t[#t + 1] = rd8(sym('ability_mask') + 1)       -- part E: the item icons are drawn from the Ability_Mask
  return table.concat(t, ',')
end
local function snap(key)
  info('s_' .. key, wstate() .. '|' .. rows())
  info('a_' .. key, rd8('hud_act'))
  info('n_' .. key, frame_number())
end
-- ---- per frame checks over the whole run
local frames, max_occ, max_units, max_nmi = 0, 0, 0, 0
local fade_rows, fade_frames, fade_distinct = nil, 0, 0
on_frame(function(f)
  frames = frames + 1
  local occ = (rd8('ppu_tail') - rd8('ppu_head')) & 0x7F
  if occ > max_occ then max_occ = occ end
  local u = rd8('hud_units')
  if u > max_units then max_units = u end
  local n = rd8('ppu_last_bytes')
  if n > max_nmi then max_nmi = n end
  if rd8('tf_mode') ~= 0 and f > 30 then
    fade_frames = fade_frames + 1
    local r = rows()
    if fade_rows == nil then fade_rows = r; fade_distinct = 1
    elseif r ~= fade_rows then fade_distinct = fade_distinct + 1 end
  end
end)
-- ---- the cycles of hud_update (the span from its first instruction to the label before its rts; jsr 6 + rts 6 more); `squeeze` leaves the ring with 5 free bytes during one call
-- The scroll split's IRQ and the NMI can run inside hud_update (it is called near the split line): a sample in which one did is not recorded (the counters of both are compared).
local kind, t0, cyc, noise, samples = nil, nil, {}, nil, {}
local squeeze, saved_tail = false, nil
local function interrupts() return rd8('irq_count') + 256 * rd8('irq2_count') + 65536 * rd8('nmi_frames') end
on_exec('hud_update', function()
  t0 = cycles(); noise = interrupts()
  if squeeze then
    saved_tail = rd8('ppu_tail')
    wr8('ppu_tail', (rd8('ppu_head') - 1 - 4) & 0x7F)
  end
end)
on_exec('hud_update_done', function()
  if squeeze and saved_tail then
    info('squeeze_tail_moved', rd8('ppu_tail') ~= ((rd8('ppu_head') - 1 - 4) & 0x7F) and 1 or 0)
    info('squeeze_dirty', rd8('hud_dirty')); info('squeeze_units', rd8('hud_units'))
    wr8('ppu_tail', saved_tail); saved_tail = nil; squeeze = false
  end
  if kind and t0 and noise == interrupts() then
    local c = cycles() - t0 + 12
    if c > (cyc[kind] or 0) then cyc[kind] = c end
    samples[kind] = (samples[kind] or 0) + 1
  end
end)
-- ---- the route
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local START, B, SELECT = 0x10, 0x40, 0x20
local function press(mask, after)
  add(0, function() pad_now = mask end)
  add(2, function() pad_now = 0 end)
  add(after or 3, function() end)
end
local cur_act, ACTS = 0, 9
local function to_act(n)
  for _ = 1, (n - cur_act) % ACTS do press(START) end
  cur_act = n
end
local ACT = { damage = 0, heal = 1, timed = 2, uses = 3, ammo = 4, noammo = 5, fire = 6 }
add(120, function() snap('boot'); info('boot_dirty', rd8('hud_dirty')); info('boot_room', rd8('rl_index')) end)
-- steady frames with the Main_Weapon (a blank meter): cycles
add(0, function() kind = 'steady_inf' end)
add(20, function() kind = nil end)
-- a use-limited Temporary_Weapon: 10 uses, three shots (the fire interval of buckshot is 30 frames)
to_act(ACT.uses); press(B)
add(4, function() snap('uses10') end)
add(0, function() kind = 'steady_uses' end)
add(20, function() kind = nil end)
to_act(ACT.fire)
for i = 1, 3 do
  press(B, 40)
  add(0, function() snap('shot' .. i) end)
end
-- values poked into the uses: the digits are drawn left aligned (0, 9, 10, 99)
for _, v in ipairs({ 0, 9, 10, 99, 7 }) do
  add(0, function() wr8('wpn_tmp_type', 0); wr16('wpn_tmp_val', v); kind = 'meter' end)
  add(4, function() snap('u' .. v) end)
end
add(0, function() kind = nil end)
-- a timed Temporary_Weapon: 20 seconds, counting down with the frame counter
to_act(ACT.timed); press(B)
add(4, function() snap('t_pick') end)
add(0, function() kind = 'steady_timed' end)
add(20, function() kind = nil end)
add(100, function() snap('t_100') end)
add(150, function() snap('t_250') end)
-- poked frame counts: 30 frames (1 s), 510 (9 s), 570 (10 s), 5910 (99 s); each is read 4 frames later, so no boundary of a second is near
for _, f in ipairs({ 30, 510, 570, 5910, 3030 }) do
  add(0, function() wr8('wpn_tmp_type', 1); wr16('wpn_tmp_val', 0x8000 | f); kind = 'meter_timed' end)
  add(4, function() snap('f' .. f) end)
end
-- expiry: 3 frames left, then the Main_Weapon is equipped again (a blank meter)
add(0, function() kind = nil; wr8('wpn_tmp_type', 1); wr16('wpn_tmp_val', 0x8000 | 3) end)
add(8, function() snap('expired') end)
-- a Special_Item with Item_Ammo (3 at the start), selected with SELECT; three shots (its fire interval is the default)
to_act(ACT.ammo); press(B)
add(18, function() snap('ammo_held') end)      -- part E: the icons take a frame for each Tile row
press(SELECT)
add(18, function() snap('ammo3') end)
to_act(ACT.fire)
for i = 2, 0, -1 do
  press(B, 70)
  add(0, function() snap('ammo' .. i) end)
end
for _, v in ipairs({ 9, 10, 99, 0, 5 }) do
  add(0, function() wr8('wpn_ammo', v); kind = 'meter_ammo' end)
  add(4, function() snap('m' .. v) end)
end
add(0, function() kind = nil end)
-- a Special_Item without Item_Ammo: a blank meter; then the cycle back to the Main_Weapon
to_act(ACT.noammo); press(B)
press(SELECT)
add(18, function() snap('noammo_item') end)
press(SELECT)
add(18, function() snap('sel_back') end)
-- the cycle with a Temporary_Weapon equipped: 0 = its uses, 1 = Item_Ammo, 2 = a blank meter (the Special_Item without Item_Ammo)
to_act(ACT.uses); press(B)
add(18, function() snap('cyc0') end)
press(SELECT)
add(18, function() snap('cyc1') end)
press(SELECT)
add(18, function() snap('cyc2') end)
press(SELECT)
add(18, function() snap('cyc3') end)
-- Fade_Transition with 7 uses showing: the Room load redraws the whole band
add(0, function() wr8('wpn_tmp_type', 0); wr16('wpn_tmp_val', 7) end)
add(4, function() end)
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(2))
add(30, function() pad_now = 0; snap('cellar') end)
add(0, function() poke(106, 152); pad_now = 0x08 end, loaded(0))
add(30, function() pad_now = 0; snap('yard_back') end)
-- the ring index at the end of the ring: the meter entry wraps
local function ring_at(i) wr8('ppu_head', i); wr8('ppu_tail', i) end
for i, at in ipairs({ 125, 126, 127 }) do
  add(0, function() ring_at(at); wr16('wpn_tmp_val', 90 + i) end)
  add(4, function() snap('wrap' .. i) end)
end
-- the ring nearly full (4 free bytes: the two digit entry is 5 ring bytes since 13A.12): the meter stays dirty and nothing is queued, then it is drawn
add(0, function() wr16('wpn_tmp_val', 42); squeeze = true end)
add(0, function() end, function() return not squeeze end)
add(0, function() snap('squeezed') end)
add(4, function() snap('after_squeeze') end)
add(0, function() end, function() return frame_number() >= 600 end)
add(0, function()
  info('frames', frame_number()); info('max_ring', max_occ); info('max_units', max_units); info('max_nmi_bytes', max_nmi)
  info('fade_frames', fade_frames); info('fade_distinct', fade_distinct); info('fade_rows', fade_rows or '')
  for k, v in pairs(cyc) do info('cyc_' .. k, v); info('n_' .. k, samples[k]) end
  SC.report(expect_true); info('sc_frames', SC.stats.frames); info('intro_frames', intro_frames)
  finish()
end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 6000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
