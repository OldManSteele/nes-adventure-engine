-- Task 13.1 part F: the HUD_Message_Line of the --hud ROM. Recorded at points: the nametable Tiles of rows 2 and 3 (64 Tiles from $2040) with the message state and the state that the other elements show
-- (s_<name> = "mon,msid,mst,mtm,health,max_health,wpn_sel,tmp_type,tmp_val,mask0,mask1,ph_x,ph_state|tiles"); recorded for each frame of a run (series r_<name> = "mon:mst:mtm:units:palette 3 colour 1:tiles of the line;..."): the
-- message line's Tiles as the PPU holds them. Prepended by the test: AREA_R0, AREA_R1 (the CHR banks, as hud_boot.lua), LINE_ADDR (the PPU address of the line's first Tile), LINE_W, scroll_check.lua.
-- Test actions: START steps hud_act, B does it, SELECT is wpn_select; action 9 sends message `hud_msgn & 1` (the test sets hud_msgn first to choose it). A message sent while a Fade_Transition runs cannot use the
-- action (the controls are off in IN_TRANSITION), so the test writes what hud_message writes: hud_mid and the MS_NEW bit of hud_mst.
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
local function line_tiles()
  local t = {}
  for i = 0, LINE_W - 1 do t[#t + 1] = ppu_read(LINE_ADDR + i) end
  return table.concat(t, ',')
end
local function px() return rd16(sym('ph_x') + 1) end
local function state()
  return table.concat({ rd8('hud_mon'), rd8('hud_msid'), rd8('hud_mst'), rd16('hud_mtm'), rd8('ph_health'), rd8('ph_max_health'), rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'),
                        rd8('ability_mask'), rd8(sym('ability_mask') + 1), px(), rd8('ph_state') }, ',')
end
local function snap(key)
  info('s_' .. key, state() .. '|' .. rows())
  info('n_' .. key, frame_number())
end
-- ---- per frame: the caps, the series
local frames, max_occ, max_units, max_nmi = 0, 0, 0, 0
local rec, series = nil, {}
on_frame(function(f)
  frames = frames + 1
  local occ = (rd8('ppu_tail') - rd8('ppu_head')) & 0x7F
  if occ > max_occ then max_occ = occ end
  local u = rd8('hud_units')
  if u > max_units then max_units = u end
  local n = rd8('ppu_last_bytes')
  if n > max_nmi then max_nmi = n end
  if rec then
    series[#series + 1] = rd8('hud_mon') .. ':' .. rd8('hud_mst') .. ':' .. rd16('hud_mtm') .. ':' .. u .. ':' .. ppu_read(0x3F0D) .. ':' .. line_tiles()
  end
end)
local last_tf, last_rl, events = 0, -1, {}
on_frame(function(f)
  local tf, rl = rd8('tf_mode'), rd8('rl_index')
  if tf ~= last_tf or rl ~= last_rl then events[#events + 1] = f .. ':tf' .. tf .. ':rl' .. rl; last_tf = tf; last_rl = rl end
end)
local function start_rec() rec = true; series = {} end
local function stop_rec(name) rec = nil; info('r_' .. name, table.concat(series, ';')) end
-- ---- the cycles of hud_update (from its first instruction to the label before its rts, jsr 6 + rts 6 more), by what the call did. A call that ran hud_msg_frame is a message call: its job (hud_mjk after the
-- call: 1 new message (a replacement when the line covered Tiles before), 2 clear, 4 redraw) or the cover step (hud_mst had only the cover bit); `part_<name>` is the time from hud_msg_frame's entry to the end
-- of hud_update (the message's own share). The other calls: steady (no weapon state, nothing dirty, no message), steady with the use-limited Temporary_Weapon, a message that shows with nothing to do, element
-- frames. A sample in which an interrupt ran inside is not recorded.
local cyc, samples = {}, {}
local t0, noise, mst0, mon0, dirty0, tail0 = nil, nil, 0, 0, 0, 0
local squeeze, saved_tail, squeeze_free, squeeze_arm = false, nil, 10, false
local function interrupts() return rd8('irq_count') + 256 * rd8('irq2_count') + 65536 * rd8('nmi_frames') end
local function sample(k, c)
  if c > (cyc[k] or 0) then cyc[k] = c end
  samples[k] = (samples[k] or 0) + 1
end
local t_msg = nil
on_exec('hud_msg_frame', function() t_msg = cycles() end)
on_exec('hud_update', function()
  t0 = cycles(); noise = interrupts(); mst0 = rd8('hud_mst'); mon0 = rd8('hud_mon'); dirty0 = rd8('hud_dirty'); tail0 = rd8('ppu_tail'); t_msg = nil
  if squeeze_arm and rd8('hud_mst') & 0x10 ~= 0 then squeeze = true; squeeze_arm = false end      -- the first call with a message job running (its entries need the ring)
  if squeeze then
    saved_tail = rd8('ppu_tail')
    wr8('ppu_tail', (rd8('ppu_head') - 1 - squeeze_free) & 0x7F)
  end
end)
on_exec('hud_update_end', function()
  if squeeze and saved_tail then
    info('squeeze_mst', rd8('hud_mst')); info('squeeze_mps', rd8('hud_mps')); info('squeeze_mon', rd8('hud_mon')); info('squeeze_units', rd8('hud_units'))
    info('squeeze_tail_moved', rd8('ppu_tail') ~= ((rd8('ppu_head') - 1 - squeeze_free) & 0x7F) and 1 or 0)
    wr8('ppu_tail', saved_tail); saved_tail = nil; squeeze = false
    return
  end
  if not t0 or noise ~= interrupts() then return end
  local c = cycles() - t0 + 12
  local idle = rd8('wpn_tmp_type') == 0xFF and rd8('wpn_sel') == 0
  if t_msg then
    local k
    if mst0 & 0x1F == 0x08 then k = 'msg_cover'
    elseif mst0 & 0x10 == 0 then k = 'msg_setup'                               -- a job is set up (no entry yet)
    else
      local j = rd8('hud_mjk')
      k = j == 1 and 'msg_draw' or j == 2 and 'msg_clear' or 'msg_redraw'
    end
    if rd8('hud_units') > 0 or k == 'msg_cover' or k == 'msg_setup' then
      sample(k, c)
      sample('part_' .. k, cycles() - t_msg + 6)                              -- (the jsr into the bank switch is in the 6)
    end
  elseif mst0 == 0 and mon0 == 0 and dirty0 == 0 and rd8('hud_units') == 0 then
    sample(idle and 'steady_inf' or 'steady_uses', c)
  elseif mon0 ~= 0 and mst0 == 0 and dirty0 == 0 and rd8('hud_units') == 0 then
    sample('showing', c)                                                       -- a message shows, nothing to do: the countdown only
  else
    if c > (cyc.other or 0) then info('dbg_other', 'dirty ' .. dirty0 .. ' mst ' .. mst0 .. ' mon ' .. mon0 .. ' units ' .. rd8('hud_units') .. ' sel ' .. rd8('wpn_sel') .. ' tmp ' .. rd8('wpn_tmp_type') .. ' fl ' .. rd8('hud_fl') .. ' f ' .. frame_number()) end
    sample('other', c)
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
local RIGHT, UP = 0x01, 0x08
local function press(mask, after, note)
  add(0, function() pad_now = mask; if note then info(note, frame_number()) end end)
  add(2, function() pad_now = 0 end)
  add(after or 3, function() end)
end
local cur_act, ACTS = 0, 10
local function to_act(n)
  for _ = 1, (n - cur_act) % ACTS do press(START) end
  cur_act = n
end
local ACT = { damage = 0, heal = 1, timed = 2, uses = 3, ammo = 4, noammo = 5, fire = 6, grant = 7, revoke = 8, message = 9 }
local SETTLE = 40                                   -- frames for every element to be drawn again (three icons take 12 frames, the bar, the meter and the name one each)
local function send(id, after, note)                -- the test action: message id (0 or 1)
  to_act(ACT.message)
  add(0, function() wr8('hud_msgn', id) end)
  press(B, after, note)
end
local function mon_is(n) return function() return rd8('hud_mon') == n end end
local function poke_message(id) wr8('hud_mid', id); wr8('hud_mst', rd8('hud_mst') | 1) end
add(120, function() snap('boot') end)
-- no message: the steady frame
add(30, function() snap('steady_end') end)
-- the state under the line: 5 damage (a part of the bar), the three Abilities (the icons), a use-limited Temporary_Weapon (the meter shows 10)
to_act(ACT.damage); press(B, 12)
to_act(ACT.grant); press(B, SETTLE)
to_act(ACT.uses); press(B, SETTLE)
add(0, function() snap('base') end)
-- the short message (id 0): drawn, shown for message_frames, cleared with everything under it drawn again
add(0, function() start_rec() end)
send(0, 8, 'send_m0')
add(0, function() snap('m0') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('m0_cleared'); stop_rec('m0') end)
-- the message that fills the line (id 1)
add(0, function() start_rec() end)
send(1, 8, 'send_m1')
add(0, function() snap('m1') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('m1_cleared'); stop_rec('m1') end)
-- a newer message replaces the current one and restarts the time: id 1, 30 frames later id 0
add(0, function() start_rec() end)
send(1, 30, 'send_r1')
add(0, function() snap('r1') end)
send(0, 8, 'send_r0')
add(0, function() snap('replaced') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('replaced_cleared'); stop_rec('replaced') end)
-- a message sent while the clear is running: the frame in which the line is cleared, the next message follows
send(0, 8)
add(0, function() end, mon_is(0))
add(0, function() snap('clearing') end)
send(1, 0, 'send_clr')
add(SETTLE, function() snap('clr_sent') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('clr_cleared') end)
-- the Player moves while the message shows (input held: right), nothing freezes
add(0, function() poke(100, 152) end)
add(10, function() snap('before_move') end)
send(1, 0, 'send_move')
add(0, function() pad_now = RIGHT; info('x_before', px()) end)
add(40, function() snap('moving'); info('x_after', px()); info('mtm_moving', rd16('hud_mtm')) end)
add(0, function() pad_now = 0 end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('move_cleared') end)
-- an element that draws while a message shows may draw over it: the message is drawn again (5 damage: the Health bar)
send(1, 8, 'send_over')
to_act(ACT.damage); press(B, SETTLE)
add(0, function() snap('over') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('over_cleared') end)
-- a flash that runs while a message shows (the Temporary_Weapon at 3 uses flashes the meter): the flash keeps its phases and the message is not drawn again for the flash's palette writes
add(0, function() wr16('wpn_tmp_val', 3) end)
add(20, function() start_rec() end)
send(1, 60, 'send_flash')
add(0, function() snap('flash_msg_mid') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('flash_msg_end'); stop_rec('flash_msg') end)
add(0, function() wr8('wpn_tmp_type', 0xFF); wr16('wpn_tmp_val', 0) end)
add(SETTLE, function() snap('flash_gone') end)
-- the ring too full for a message entry (10 free bytes, the first entry of 10 Tiles needs 16 + 3): the job stays where it is, nothing is queued, then the message is drawn
add(0, function() poke(100, 152) end)
add(10, function() end)
to_act(ACT.message)
add(0, function() wr8('hud_msgn', 1); squeeze_arm = true; pad_now = B end)
add(2, function() pad_now = 0 end)
add(0, function() end, function() return not squeeze and not squeeze_arm end)
add(0, function() snap('squeezed') end)
add(12, function() snap('squeezed_drawn') end)
add(0, function() end, mon_is(0))
add(SETTLE, function() end)
-- Fade_Transitions (they last about 230 frames: 196 to the Room load, then the fade in). A message sent 150 frames into the fade (the controls are off in IN_TRANSITION, so the test writes what hud_message
-- writes) is showing when the Room load wrote the band, and is drawn again over it.
add(0, function() poke(186, 152); pad_now = UP end, function() return rd8('tf_mode') ~= 0 end)
add(0, function() pad_now = 0; start_rec() end)
add(150, function() poke_message(1); info('fade_send', frame_number()) end)
add(0, function() end, loaded(2))
add(0, function() snap('cellar_a'); info('fade_mon', rd8('hud_mon')); info('fade_mtm', rd16('hud_mtm')) end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('cellar_cleared'); stop_rec('fade') end)
-- a message that shows when a Fade_Transition starts (it is cleared during the fade), and one that is sent just before the Room load
send(0, 6, 'send_before_fade')
add(0, function() poke(106, 152); pad_now = UP end, function() return rd8('tf_mode') ~= 0 end)
add(0, function() pad_now = 0 end)
add(0, function() snap('fade_start') end)
add(140, function() poke_message(0); info('fade_send2', frame_number()) end)
add(0, function() end, loaded(0))
add(0, function() snap('yard_a'); info('yard_mon', rd8('hud_mon')) end)
add(0, function() end, mon_is(0))
add(SETTLE, function() snap('yard_cleared') end)
add(0, function() end, function() return frame_number() >= 1400 end)
add(0, function()
  info('events', table.concat(events, ' ')); info('frames', frame_number()); info('max_ring', max_occ); info('max_units', max_units); info('max_nmi_bytes', max_nmi)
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
