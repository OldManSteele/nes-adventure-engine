-- Task 13.1 part E, redesigned in 13A.12 part C1: the Weapon_Meter flash, the weapon icon and the key item icon (the Canteen, Ability 10) of the --hud ROM. The Canteen is granted by a real ability_grant(10) call that the
-- script makes at the entry of hud_update through call_bank (weapon.s is in bank 0; the rts returns to the main loop, so no extra pass of the loop and no lag), and revoked as the test action does (clear the bit, mark the icons dirty).
-- (Older text:) the Weapon_Meter flash and the item icons of the --hud ROM. Recorded per frame: palette 3 colour 1 ($3F0D) with the Temporary_Weapon (type, value) and the Fade_Transition mode
-- (series r_<name> = "colour:type:value:tf_mode;..."), and the other palette 3 entries. Recorded at points: the nametable Tiles of rows 2 and 3 (64 Tiles from $2040) with the Ability_Mask, wpn_sel,
-- the icon bits as drawn (s_<name> = "mask0,mask1,sel,im0,im1|tiles"). The test actions (START steps hud_act, B does it, SELECT is wpn_select): 7 grants the three icon Abilities,
-- 8 revokes them (the stand-in Ability_Mask has no revoke; the action clears the bits and marks the icons dirty). Also per frame: ring occupancy, hud_units, the NMI's data bytes; the cycles of
-- hud_update in the windows that matter. Prepended by the test: AREA_R0, AREA_R1 (the CHR banks, as hud_boot.lua), scroll_check.lua.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = rom_area_r0, area_r1 = rom_area_r1 }
on_exec("split_nmi_done", function()
  if frame_number() < 30 then SC.reset(); return end
  if rd8('fd_phase') == 2 then SC.reset(); return end
  SC.expect{ x = rd8("camera_x"), y = rd8("camera_y"), nt = rd8("camera_nt"), second = rd8("spl_d") }
end)
local function rows()
  local t = {}
  for i = 0, 63 do t[#t + 1] = ppu_read(0x2040 + i) end
  return table.concat(t, ',')
end
local function istate()
  return table.concat({ rd8('ability_mask'), rd8(sym('ability_mask') + 1), rd8('wpn_sel'), rd8('hud_im'), rd8(sym('hud_im') + 1), rd8('wpn_tmp_type') }, ',')
end
local function snap(key)
  info('s_' .. key, istate() .. '|' .. rows())
  info('n_' .. key, frame_number())
end
-- ---- per frame: the series, the caps
local frames, max_occ, max_units, max_nmi = 0, 0, 0, 0
local rec, series = nil, {}
local function pal_all() return ppu_read(0x3F0D) .. ':' .. ppu_read(0x3F0E) .. ':' .. ppu_read(0x3F0F) end
on_frame(function(f)
  frames = frames + 1
  local occ = (rd8('ppu_tail') - rd8('ppu_head')) & 0x7F
  if occ > max_occ then max_occ = occ end
  local u = rd8('hud_units')
  if u > max_units then max_units = u end
  local n = rd8('ppu_last_bytes')
  if n > max_nmi then max_nmi = n end
  if rec then
    series[#series + 1] = pal_all() .. ':' .. rd8('wpn_tmp_type') .. ':' .. rd16('wpn_tmp_val') .. ':' .. rd8('tf_mode') .. ':' .. rd8('hud_fl') .. ':' .. rd8('hud_fph') .. ':' .. rd8('hud_fcur')
  end
end)
local function start_rec() rec = true; series = {} end
local function stop_rec(name) rec = nil; info('r_' .. name, table.concat(series, ';')) end
-- ---- the cycles of hud_update (as hud_meter.lua): `kind` names the window; a sample in which an interrupt ran inside is not recorded; `squeeze` leaves the ring with `squeeze_free` free bytes during one call
local kind, t0, cyc, noise, samples = nil, nil, {}, nil, {}
local squeeze, saved_tail, squeeze_free = false, nil, 5
local function interrupts() return rd8('irq_count') + 256 * rd8('irq2_count') + 65536 * rd8('nmi_frames') end
local tail0 = 0
local grant_id, squeeze_after, squeeze_done = nil, false, false
on_exec('hud_update', function()
  if grant_id then                                                      -- ability_grant(id) in place of this frame's hud_update: A = id, its rts returns to the loop
    local id = grant_id; grant_id = nil
    if squeeze_after then squeeze = true; squeeze_after = false end
    wr16('ptr4', sym('ability_grant')); wr8('tmp4', 0)                  -- weapon.s is in bank 0: the banked call of the wrapped-call pragma (call_bank), A = the argument
    emu.setState({ ['cpu.a'] = id, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
    return
  end
  t0 = cycles(); noise = interrupts(); tail0 = rd8('ppu_tail')
  if squeeze then
    saved_tail = rd8('ppu_tail')
    wr8('ppu_tail', (rd8('ppu_head') - 1 - squeeze_free) & 0x7F)
  end
end)
on_exec('hud_update_done', function()
  if squeeze and saved_tail then
    info('squeeze_tail_moved', rd8('ppu_tail') ~= ((rd8('ppu_head') - 1 - squeeze_free) & 0x7F) and 1 or 0)
    info('squeeze_dirty', rd8('hud_dirty')); info('squeeze_units', rd8('hud_units'))
    wr8('ppu_tail', saved_tail); saved_tail = nil; squeeze = false; squeeze_done = true
  end
  if kind and t0 and noise == interrupts() then
    local c = cycles() - t0 + 12
    if c > (cyc[kind] or 0) then cyc[kind] = c end
    samples[kind] = (samples[kind] or 0) + 1
  end
  if t0 and noise == interrupts() then                                  -- by what the call queued (part G, two layouts): the entry's address says what it is. $3F0D with 4 ring bytes = the palette entry of the flash (1 byte); an address of ICON_ADDRS
    local queued = (rd8('ppu_tail') - tail0) & 0x7F                      -- (the first Tile of an icon row, the prelude of the test) with 3 + ICON_W ring bytes = an icon row
    local addr = queued > 0 and (rd8(sym('ppu_buf') + ((tail0 + 1) & 0x7F)) * 256 + rd8(sym('ppu_buf') + ((tail0 + 2) & 0x7F))) or 0
    local k = (queued == 4 and addr == 0x3F0D) and 'q_flash' or ((queued == 3 + ICON_W and ICON_ADDRS[addr]) and 'q_icon' or ((queued == 2 * (3 + 2) and WICON_ADDRS[addr]) and 'q_wicon' or nil))
    if k then
      if cycles() - t0 + 12 > (cyc[k] or 0) then cyc[k] = cycles() - t0 + 12; info('dbg_' .. k, frame_number() .. ' sel ' .. rd8('wpn_sel') .. ' ir ' .. rd8('hud_ir') .. ' dirty ' .. rd8('hud_dirty') .. ' fiv ' .. rd8('hud_fiv')) end
      samples[k] = (samples[k] or 0) + 1
    end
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
local function press(mask, after, note)
  add(0, function() pad_now = mask; if note then info(note, frame_number()) end end)
  add(2, function() pad_now = 0 end)
  add(after or 3, function() end)
end
local cur_act, ACTS = 0, 9
local function to_act(n)
  for _ = 1, (n - cur_act) % ACTS do press(START) end
  cur_act = n
end
local ACT = { damage = 0, heal = 1, timed = 2, uses = 3, ammo = 4, noammo = 5, fire = 6, grant = 7, revoke = 8 }
local function revoke_canteen() wr8(sym('ability_mask') + 1, rd8(sym('ability_mask') + 1) & ~(1 << 2)); wr8('hud_dirty', rd8('hud_dirty') | 0x10) end     -- Ability 10: byte 1, bit 2 (the test action's way)
local SETTLE = 24                                   -- frames for the icons to finish: an icon takes a frame to find, one to start and one for each of its two Tile rows; three icons, after the meter's own frame
-- ---- icons: grant, pick up, select, deselect, revoke
add(120, function() snap('boot'); info('boot_dirty', rd8('hud_dirty')) end)
add(0, function() kind = 'steady' end)
add(20, function() kind = nil end)
add(0, function() kind = 'icons'; grant_id = 10 end)                    -- the Canteen: the key icon is drawn once it is held
add(SETTLE, function() snap('granted'); kind = nil end)
to_act(ACT.ammo); add(0, function() kind = 'wicon' end); press(B)       -- the weapon icon is not the Special_Item's until it is selected
add(SETTLE, function() snap('ammo_picked'); kind = nil end)
to_act(ACT.noammo); press(B)
add(SETTLE, function() snap('noammo_picked') end)
add(0, function() kind = 'wicon' end)
press(SELECT, SETTLE); add(0, function() snap('sel1') end)
press(SELECT, SETTLE); add(0, function() snap('sel2') end)
press(SELECT, SETTLE); add(0, function() snap('sel0') end)
add(0, function() kind = nil end)
press(SELECT, SETTLE); add(0, function() snap('sel1b') end)
add(0, function() revoke_canteen() end); add(SETTLE, function() snap('revoked') end)
-- the ring too full for an icon row (4 free bytes): the icon stays dirty, nothing is queued, then it is drawn
add(0, function() grant_id = 10; squeeze_free = 3; squeeze_after = true; squeeze_done = false end)     -- the Canteen's icon row is 4 ring bytes (3 + 1 Tile)
add(0, function() end, function() return squeeze_done end)
add(0, function() snap('squeezed') end)
add(SETTLE, function() snap('regranted') end)
-- ---- the flash after an Ammo_Warning: Special_Item 1 selected at 0 Item_Ammo, fire (the warning deselects it)
to_act(ACT.fire)
add(0, function() wr8('wpn_ammo', 0); start_rec(); kind = 'flash' end)
press(B, 0, 'press1')
add(70, function() kind = nil; stop_rec('warn1'); snap('warned') end)
-- a further Ammo_Warning restarts the flash: select again, fire, 12 frames later select and fire again
press(SELECT, 4)
add(0, function() start_rec() end)
press(B, 0, 'press2a')
add(9, function() end)
press(SELECT, 1)
press(B, 0, 'press2b')
add(80, function() stop_rec('warn2') end)
-- ---- the flash while the Temporary_Weapon is at the threshold (uses): 4 uses (no flash), then fires to 3, 2, 1, 0 (removed). Three runs with different spacing of the fires (40, 41 and 44 frames, over the
-- 30 frames of the fire interval), so that the removal falls in different places of the flash phases
add(30, function() end)
for _, run_of in ipairs({ { 'uses', 40 }, { 'uses2', 41 }, { 'uses3', 44 } }) do
  local name, wait = run_of[1], run_of[2]
  to_act(ACT.uses); press(B)
  to_act(ACT.fire)
  add(0, function() wr16('wpn_tmp_val', 4) end)
  add(0, function() start_rec(); kind = 'thr_uses' end)
  add(25, function() end)
  press(B, wait)
  press(B, wait)
  press(B, wait)
  press(B, wait)
  add(30, function() kind = nil; stop_rec(name) end)
end
-- ---- seconds: 240 frames = 4 s (no flash), flash from 180 frames (3 s) until the time is up
to_act(ACT.timed); press(B)
add(0, function() wr16('wpn_tmp_val', 0x8000 | 240) end)
add(0, function() start_rec(); kind = 'thr_timed' end)
add(0, function() end, function() return rd8('wpn_tmp_type') == 0xFF end)
add(40, function() kind = nil; stop_rec('timed') end)
-- ---- a Fade_Transition during the threshold flash (3 uses, Special_Item 1 selected: the icons show the highlight)
to_act(ACT.uses); press(B)
add(0, function() wr16('wpn_tmp_val', 3) end)
press(SELECT, 4)
add(0, function() snap('before_fade'); start_rec() end)
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(2))
add(30, function() pad_now = 0; snap('cellar') end)
add(0, function() poke(106, 152); pad_now = 0x08 end, loaded(0))
add(30, function() pad_now = 0; snap('yard_back') end)
add(0, function() wr8('wpn_tmp_type', 0xFF); wr16('wpn_tmp_val', 0) end)     -- the Temporary_Weapon is removed: the flash ends
add(40, function() stop_rec('fade'); snap('after_fade') end)
add(0, function() end, function() return frame_number() >= 600 end)
add(0, function()
  info('frames', frame_number()); info('max_ring', max_occ); info('max_units', max_units); info('max_nmi_bytes', max_nmi)
  for k, v in pairs(cyc) do info('cyc_' .. k, v); info('n_' .. k, samples[k]) end
  SC.report(expect_true); info('sc_frames', SC.stats.frames)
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
