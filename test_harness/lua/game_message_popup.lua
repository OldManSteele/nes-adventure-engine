-- Task 15A.2: the Ability message of the game ROM as a Message_Popup (`nesbuild build <copy of games/template with an Ability, its text and an Item> --game`, test_message_popup.py). The copy starts in the Room under test
-- (starting_state.yaml) with a placed Item `boots_item` that grants the Ability Boots (a 3 line text). Route: the title, START, wait until the Player stands for SETTLE frames, then RIGHT until the Item is picked up and the
-- Player is frozen (RIGHT is released on the first frozen frame). Prepended by the test: FROZEN, DURING_AT, AFTER_WAIT, SETTLE.
-- Records (info), per snapshot tag t in before (the first frozen frame: the Room is still as the Player left it), during (frozen frame DURING_AT, the popup shown), after (AFTER_WAIT frames after the last frozen frame):
-- <t>_vars (the popup and Camera variables, VARS order of the test), <t>_oam (the 256 bytes of the OAM buffer), <t>_pal (32 bytes), <t>_nt (the 4,096 bytes of nametables), <t>_png (emu.takeScreenshot, taken one callback
-- later because the screenshot of an end-of-frame callback is the picture of the frame before, test_popup_probe.py note 12). s = per frame from the first frozen frame on "ph_state:ph_x:ph_y:lag_flag:pp_state";
-- cost = per popup_step state "state:max:sum:n" (the cycles of one call of popup_step, without the NMI and the IRQs that fall in it).
local RIGHT, START = 0x01, 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPU = emu.memType.nesMemory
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
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local function vars()
  return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_y'), rd8('stream_cam_nt'), rd8('pp_state'), rd8('pp_top'), rd8('pp_h'), rd8('pp_off'), rd8('pp_lines'), rd8('pp_text'),
                        rd8('p_u'), rd8('p_off'), rd8('pop_run'), rd8('area_r0'), rd8('area_r1'), rd16('rl_cam'), rd16('rl_ring'), rd8('pp_vert'), rd8('ph_state'), rd8('rl_type'),
                        rd8('camera_y'), rd8('camera_nt'), rd8('camera_x') }, ',')
end
local pending = {}
local function snap(tag, with_nt)
  info(tag .. '_vars', vars())
  info(tag .. '_oam', oam())
  info(tag .. '_pal', pal())
  if with_nt then info(tag .. '_nt', nametables()) end
  pending[#pending + 1] = tag
end
-- Cycles of one popup_step (entry to popup_end), as the probe does: the NMI and the IRQ handlers inside it are taken out.
local cost, cost_in, cost_state, excl, nmi_in = {}, nil, nil, 0, 0
on_exec('irq', function() if cost_in then excl = excl - cycles() end end)
on_exec('irq_exit', function() if cost_in then excl = excl + cycles() + 6 + 7 end end)
on_exec('nmi', function() nmi_in = cycles() end)
on_exec('nmi_end', function() if cost_in then excl = excl + cycles() - nmi_in + 6 + 7 end end)
emu.addMemoryCallback(function()
  if rd8('bank_r6') == 7 then cost_in, cost_state, excl = cycles(), rd8('pp_state') * 100 + (rd8('pp_state') == 1 and rd8('pp_t') or 0), 0 end
end, emu.callbackType.exec, sym('popup_step'))
emu.addMemoryCallback(function()
  if cost_in and rd8('bank_r6') == 7 then
    local c = cost[cost_state] or { max = 0, sum = 0, n = 0 }
    local d = cycles() - cost_in - excl
    if d > c.max then c.max = d end
    c.sum = c.sum + d
    c.n = c.n + 1
    cost[cost_state] = c
    cost_in = nil
  end
end, emu.callbackType.exec, sym('popup_end'))
local function cost_info()
  local t = {}
  for k, c in pairs(cost) do t[#t + 1] = string.format('%d:%d:%d:%d', k, c.max, c.sum, c.n) end
  table.sort(t)
  info('cost', table.concat(t, ';'))
end
local st, t = 'title', 0
local grounded, series, fz, since = 0, {}, 0, 0
local function row() return table.concat({ rd8('ph_state'), bytes('ph_x', 3), bytes('ph_y', 3), rd8('lag_flag'), rd8('pp_state') }, ':') end
local function done()
  info('s', table.concat(series, ';'))
  cost_info()
  finish()
  return true
end
on_frame(function(f)
  t = t + 1
  if #pending > 0 then                    -- the picture of the frame before the snapshot's frame (one callback later)
    local tag = table.remove(pending, 1)
    info(tag .. '_png', hex(emu.takeScreenshot()))
  end
  if f > 4000 then expect_true('route finished in time', false, st); return done() end
  local frozen = rd8('ph_state') == FROZEN
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then pad_now = RIGHT; st = 'walk'; t = 0 end
  elseif st == 'walk' then
    if frozen then
      pad_now = 0; st = 'frozen'; fz = 0
    elseif t > 600 then
      expect_true('the Item was picked up', false, 'x=' .. rd16(sym('ph_x') + 1)); return done()
    end
  end
  if st == 'frozen' then
    if frozen then
      fz = fz + 1
      series[#series + 1] = row()
      if fz == 1 then snap('before', true); info('first_frozen_frame', f) end
      if fz == DURING_AT then snap('during', true) end
    else
      since = since + 1
      series[#series + 1] = row()
      if since == 1 then info('first_unfrozen_frame', f) end
      if since == AFTER_WAIT then snap('after', true) end
      if since == AFTER_WAIT + 2 then return done() end
    end
  end
end)
