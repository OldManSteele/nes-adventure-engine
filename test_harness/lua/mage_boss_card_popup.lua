-- The Boss title card of the mage game ROM as a Message_Popup (popup.c popup_card; test_mage_boss_card_popup.py; copy of boss_card_popup.lua). The ROM starts in Room boss_fire (starting_state.yaml of a project copy): the title, START, the fade-in, the card.
-- Prepended by the test: DURING_TIMER (the "during" snapshot is the first card frame in the hold with boss_timer <= DURING_TIMER), AFTER_WAIT (frames after the popup state returns to 0 for the "after" snapshot).
-- Records (info), per snapshot tag t in before (the last frame before the popup's first frame: the Room as the fade-in left it), during, end (the frame boss_timer is 1), after: <t>_vars (VARS of test_message_popup.py), <t>_oam, <t>_pal, <t>_nt, <t>_png
-- (emu.takeScreenshot one callback later: the screenshot of an end-of-frame callback is the picture of the frame before). s = per frame from the first frame with BS_CARD until AFTER_WAIT + 2 frames after the popup closes,
-- "frame:timer:seen:boss_state:ph_state:ph_x:ph_y:boss_x:boss_y:lag:pp_state:ph_health:boss_health:reserve:oam_sum"; c = "frame:cycles" per main-loop pass of the whole run after the boot frames (NMI release to frame_end).
local CPU = emu.memType.nesMemory
local pad_now = 0
emu.addEventCallback(function()
  emu.setInput({ a = false, b = false, select = false, start = pad_now == 0x10, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local function hex(s)
  local t = {}
  for i = 1, #s do t[i] = string.format('%02x', s:byte(i)) end
  return table.concat(t)
end
local function nametables()
  local t = {}
  for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function pal()
  local t = {}
  for i = 0, 31 do t[#t + 1] = string.format('%02x', ppu_read(0x3F00 + i)) end
  return table.concat(t)
end
local function oam()
  local t = {}
  for i = 0, 255 do t[#t + 1] = string.format('%02x', emu.read(0x200 + i, CPU)) end
  return table.concat(t)
end
local function oam_sum()
  local s = 0
  for i = 0, 255 do s = (s + emu.read(0x200 + i, CPU) * (i + 1)) % 16777216 end
  return s
end
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local function vars()
  return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_y'), rd8('stream_cam_nt'), rd8('pp_state'), rd8('pp_top'), rd8('pp_h'), rd8('pp_off'), rd8('pp_lines'), rd8('pp_text'),
                        rd8('p_u'), rd8('p_off'), rd8('pop_run'), rd8('area_r0'), rd8('area_r1'), rd16('rl_cam'), rd16('rl_ring'), rd8('pp_vert'), rd8('ph_state'), rd8('rl_type'),
                        rd8('camera_y'), rd8('camera_nt'), rd8('camera_x') }, ',')
end
local pending, last = {}, nil
local function capture()
  return { vars = vars(), oam = oam(), pal = pal(), nt = nametables() }
end
local function emit(tag, c)
  info(tag .. '_vars', c.vars); info(tag .. '_oam', c.oam); info(tag .. '_pal', c.pal); info(tag .. '_nt', c.nt)
end
local function snap(tag)
  emit(tag, capture())
  pending[#pending + 1] = tag
end
-- cycles of each main-loop pass: NMI release to frame_end (29,780 is one frame)
local q_rel, cyc = 0, {}
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then q_rel = cycles() end end, emu.callbackType.exec, sym('nmi'))
local frame_now = 0
emu.addMemoryCallback(function() if frame_now > 5 then cyc[#cyc + 1] = frame_now .. ':' .. (cycles() - q_rel) end end, emu.callbackType.exec, sym('frame_end'))
local st, t, series, n_after = 0, 0, {}, 0
local before_r1, after_n
local sdone = { before = false, during = false, ['end'] = false, after = false }
local function row(f)
  return table.concat({ f, rd8('boss_timer'), rd8('boss_seen'), rd8('boss_state'), rd8('ph_state'), bytes('ph_x', 3), bytes('ph_y', 3), rd16('boss_x'), rd16('boss_y'), rd8('lag_flag'), rd8('pp_state'),
                        rd8('ph_health'), rd8('boss_health'), bytes('boss_reserve', 16), oam_sum() }, ':')
end
local function done()
  info('s', table.concat(series, ';'))
  info('c', table.concat(cyc, ';'))
  finish()
  return true
end
on_frame(function(f)
  t = t + 1
  frame_now = f
  if #pending > 0 then
    local tag = table.remove(pending, 1)
    info(tag .. '_png', hex(emu.takeScreenshot()))
  end
  if f > 4000 then expect_true('the card finished in time', false, st); return done() end
  if st == 0 then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = 0x10; st = 1; t = 0 end
  elseif st == 1 then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 2 end
  end
  local card = rd8('boss_seen') & 2 ~= 0
  if st == 1 or st == 2 then
    if card and rd8('pp_state') == 0 and not sdone.before then
      last = capture()                                    -- the frame before the popup's first frame
      before_r1 = rd8('area_r1')                          -- the Tile_Animation step of that frame: the "after" snapshot is taken on a frame with the same step, so the torches compare equal (a lag frame used to line them up by chance)
    elseif card and rd8('pp_state') ~= 0 and not sdone.before then
      sdone.before = true
      emit('before', last)
      info('before_png', hex(emu.takeScreenshot()))
      info('first_card_frame', f)
    end
  end
  if card or sdone.before then
    if not card and rd8('pp_state') == 0 then n_after = n_after + 1 end
    series[#series + 1] = row(f)
    if card and not sdone.during and rd8('pp_state') == 2 and rd8('boss_timer') <= DURING_TIMER then sdone.during = true; snap('during') end
    if card and not sdone['end'] and rd8('boss_timer') == 1 then sdone['end'] = true; snap('end') end
    if n_after >= AFTER_WAIT and not sdone.after and rd8('area_r1') == before_r1 and rd8('anim_timer') <= 8 then sdone.after = true; after_n = n_after; info('after_frame', f); snap('after') end   -- anim_timer <= 8: the step holds for the next frame too (the screenshot is one frame later)
    if after_n and n_after == after_n + 2 then return done() end
    if n_after > AFTER_WAIT + 80 then expect_true('an after frame with the before animation step', false, n_after); return done() end
  end
end)
