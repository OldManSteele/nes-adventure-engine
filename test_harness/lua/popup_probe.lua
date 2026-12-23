-- Task 15A.1: the Message_Popup probe (`nesbuild build games/popup_world --popup`, test_popup_probe.py). Headless: the route is driven from here (no recording).
-- Prelude by the test: ROUTE ('h' or 'v'), STOPS (a list of {walk = frames of RIGHT, jump = frames to wait after A}), SETTLE (grounded frames before a stop).
-- The route: the title, START, settle; then for every stop: walk (h) or jump (v), SELECT opens a popup (the text id cycles through pp_cycle), HOLD for a few frames, SELECT closes it, wait until the Room is back.
-- Records (info), per session n (1, 2, ...): p<n>_<tag>_png (emu.takeScreenshot), _oam (the 256 bytes of the OAM buffer), _vars, _pal (the 32 palette bytes), and _nt (the 4,096 bytes of nametables $2000 to $2FFF) for tag
-- before (the frame SELECT was seen), open (mid-draw: the band is hidden), shown (HOLD for 4 frames), closing (mid-restore), after (4 frames after the Room is back). _chain = the chain tables of the shown frame.
-- Also: win_<kind> = "scanline:dot" pairs min/max of the PPU position at the start and the end of the three window writes (R0, PPUMASK, ring wrap), frames = per frame "pp_state:pop_run:irq_count:irq_cycles:screen sum"
-- during the sessions, popcost_<state> = cycles of popup_frame (entry to popup_end) by state at entry (max and sum and count).
local A, RIGHT, START, SELECT = 0x80, 0x01, 0x10, 0x20
local CPU = emu.memType.nesMemory
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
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
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local function vars()
  return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_y'), rd8('stream_cam_nt'), rd8('pp_state'), rd8('pp_top'), rd8('pp_h'), rd8('pp_off'), rd8('pp_lines'), rd8('pp_text'),
                        rd8('p_u'), rd8('p_off'), rd8('pop_run'), rd8('area_r0'), rd8('area_r1'), rd16('rl_cam'), rd16('rl_ring'), rd8('pp_vert'), rd8('ph_state'), rd8('rl_type'),
                        rd8('camera_y'), rd8('camera_nt'), rd8('camera_x'), PREV[1], PREV[2], PREV[3], PREV[4] }, ',')
end
local session = 0
PREV = { 0, 0, 0, 0 }      -- area_r1, camera_x, camera_y, camera_nt at the end of the previous frame: what the picture of this frame was drawn with (the NMI applies the values of the frame before)
OAM_PREV = ''
-- The picture of the frame that ends at this callback: Mesen's emu.takeScreenshot returns the frame BEFORE the one that has just ended when it is called in the end-of-frame callback (found with a per-frame probe: the
-- hidden box of the frame after the press shows in the screenshot one callback later), so the state is read now (nametables, palettes and the Camera of this frame are those of the NMI before it, the Sprites
-- those of the OAM buffer one callback earlier: OAM_PREV) and the picture one frame later.
local function snap(tag, with_nt)
  local k = 'p' .. session .. '_' .. tag
  info(k .. '_oam', OAM_PREV)
  info(k .. '_vars', vars())
  info(k .. '_pal', pal())
  if with_nt then info(k .. '_nt', nametables()) end
  coroutine.yield()
  info(k .. '_png', hex(emu.takeScreenshot()))
end
-- Window timing and cycle accounting.
local win = {}
local function note_win(kind)
  local st = emu.getState()
  local line, dot = st['ppu.scanline'], st['ppu.cycle']
  local d = win[kind]
  if d == nil then d = { dmin = dot, dmax = dot, n = 0, lines = {} }; win[kind] = d end
  if dot < d.dmin then d.dmin = dot end
  if dot > d.dmax then d.dmax = dot end
  d.n = d.n + 1
  d.lines[line] = true
end
for _, w in ipairs({ { 'irqe_window_start', 'R0s' }, { 'irqe_window_end', 'R0e' }, { 'irqm_window_start', 'MASKs' }, { 'irqm_window_end', 'MASKe' },
                     { 'irqw_window_start', 'WRAPs' }, { 'irqw_window_end', 'WRAPe' }, { 'irq_window_start', 'HUDs' }, { 'irq_window_end', 'HUDe' },
                     { 'irq2_window_start', 'RINGs' }, { 'irq2_window_end', 'RINGe' } }) do
  if SYM[w[1]] then on_exec(w[1], function() note_win(w[2]) end) end
end
local irq_in, irq_sum, irq_n = 0, 0, 0
on_exec('irq', function() irq_in = cycles() end)
on_exec('irq_exit', function() irq_sum = irq_sum + (cycles() + 6 - irq_in + 7); irq_n = irq_n + 1 end)
local cost, cost_in, cost_state, excl, nmi_in = {}, nil, nil, 0, 0
on_exec('irq', function() if cost_in then excl = excl - cycles() end end)
on_exec('irq_exit', function() if cost_in then excl = excl + cycles() + 6 + 7 end end)
on_exec('nmi', function() nmi_in = cycles() end)
on_exec('nmi_end', function() if cost_in then excl = excl + cycles() - nmi_in + 6 + 7 end end)
emu.addMemoryCallback(function()
  if rd8('bank_r6') == 7 then cost_in, cost_state, excl = cycles(), rd8('pp_state') * 100 + (rd8('pp_state') == 1 and rd8('pp_t') or 0), 0 end
end, emu.callbackType.exec, sym('popup_frame'))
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
local cells_in, cells = nil, {}
emu.addMemoryCallback(function() if rd8('bank_r6') == 7 then cells_in = cycles() end end, emu.callbackType.exec, sym('pp_cells'))
emu.addMemoryCallback(function() if cells_in then cells[#cells + 1] = cycles() - cells_in - 0; cells_in = nil end end, emu.callbackType.exec, sym('pp_cells_end'))
local frames_log, recording = {}, false
local co
local function wait(n) for _ = 1, n do coroutine.yield() end end
local function wait_until(fn, limit, what)
  local i = 0
  while not fn() do
    coroutine.yield()
    i = i + 1
    if i > limit then expect_true('timeout: ' .. what, false, 'frame ' .. frame_number()); info('frames_log', table.concat(frames_log, ';')); finish(); coroutine.yield(); error('timeout ' .. what) end
  end
end
local function grounded() return rd8('ph_state') == 0 end
local function popup_session(text)
  session = session + 1
  if text then wr8('pp_cycle', text) end
  recording = true
  pad_now = SELECT
  wait_until(function() return rd8('pp_state') ~= 0 end, 5, 'popup opened')
  pad_now = 0
  snap('before', true)
  wait_until(function() return rd8('pp_state') == 1 and rd8('pp_t') >= 3 end, 40, 'mid draw')
  snap('open', false)
  wait_until(function() return rd8('pp_state') == 2 end, 60, 'hold')
  wait(4)
  snap('shown', true)
  info('p' .. session .. '_chain', bytes('pop_lat', 4) .. '|' .. bytes('pop_kind', 4) .. '|' .. bytes('pop_val', 4))
  pad_now = SELECT
  wait(1)
  pad_now = 0
  wait_until(function() return rd8('pp_state') == 3 and rd8('pp_t') >= 2 end, 10, 'mid restore')
  snap('closing', false)
  wait_until(function() return rd8('pp_state') == 5 end, 80, 'chain off')
  wait(1)                                         -- the NMI of this frame latched pop_on = 0: the chain is off, the Room is restored, the Player is still frozen
  snap('off', true)
  wait_until(function() return rd8('pp_state') == 0 and rd8('popup_busy') == 0 end, 80, 'closed')
  wait(4)
  snap('after', true)
  recording = false
end
local function route()
  local t = 0
  wait_until(function() t = t + 1; return rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 end, 3000, 'title')
  pad_now = START
  wait(3)
  pad_now = 0
  wait_until(function() return rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 end, 600, 'new game')
  local g = 0
  wait_until(function() g = grounded() and g + 1 or 0; return g >= SETTLE end, 600, 'settle')
  for i, stop in ipairs(STOPS) do
    if ROUTE == 'h' then
      pad_now = RIGHT
      wait(stop.walk)
      pad_now = 0
    elseif stop.stand then
      wait(8)
    else
      pad_now = A
      wait(2)
      pad_now = 0
      wait(stop.jump)
    end
    if ROUTE == 'h' then
      g = 0
      wait_until(function() g = grounded() and g + 1 or 0; return g >= 4 end, 200, 'standing')
    end
    if stop.text then wr8('pp_cycle', stop.text) end
    popup_session(nil)
    g = 0
    wait_until(function() g = grounded() and g + 1 or 0; return g >= SETTLE end, 400, 'settle again')
  end
  info('frames_log', table.concat(frames_log, ';'))
  local w = {}
  for k, d in pairs(win) do
    local ls = {}
    for l in pairs(d.lines) do ls[#ls + 1] = l end
    table.sort(ls)
    w[#w + 1] = string.format('%s=%d:%d:%d:%s', k, d.dmin, d.dmax, d.n, table.concat(ls, '/'))
  end
  table.sort(w)
  info('win', table.concat(w, ';'))
  local c = {}
  for st, v in pairs(cost) do c[#c + 1] = string.format('%d=%d:%d:%d', st, v.max, v.sum, v.n) end
  table.sort(c)
  info('popcost', table.concat(c, ';'))
  info('cells', table.concat(cells, ','))
  info('irq_total', irq_sum .. ':' .. irq_n)
  finish()
end
co = coroutine.create(route)
local last_irq_sum, last_irq_n = 0, 0
on_frame(function(f)
  if f > 12000 then expect_true('route finished in time', false, 'frame ' .. f); info('frames_log', table.concat(frames_log, ';')); finish(); return true end
  if recording then
    local sb = emu.getScreenBuffer()
    local h = 0
    for i = 1, #sb, 7 do h = (h * 31 + sb[i]) % 4294967291 end
    frames_log[#frames_log + 1] = table.concat({ f, rd8('pp_state'), rd8('pop_run'), irq_n - last_irq_n, irq_sum - last_irq_sum, rd8('lag_flag'), h }, ':')
  end
  last_irq_sum, last_irq_n = irq_sum, irq_n
  local oam_now = oam()
  local cur = { rd8('area_r1'), rd8('camera_x'), rd8('camera_y'), rd8('camera_nt') }
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then print('HARNESS FAIL ' .. tostring(err)); return true end
  end
  PREV = cur
  OAM_PREV = oam_now
end)
