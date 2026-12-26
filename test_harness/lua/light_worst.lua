-- Task 28.5 part 2B-2: the worst-case frame of the Lights (R58.8), games/light_worst (test_light_worst.py, measure_light_worst.py). Prelude (written by the caller): ROOM = 'start' (Horizontal_Scrolling, the
-- Camera scrolls a column) or 'climb' (Vertical_Scrolling, the Camera scrolls a row), FRAMES = the length of the loaded window, POOL = max_active_enemies, SEL_TORCH and SEL_FIRE = the wpn_sel of the torch and
-- of the fireball (2 and 3; in the baseline project, which has no Light code, the torch is missing and the fireball is 2).
-- Route: the title, START, settle; then FRAMES frames of load. The Mana and the Health are written full every frame. The Player moves all the time (`start`: walks right and left over the Room with A pulses;
-- `climb`: ph_y is written, 2 pixels a frame, up and down the Room, as light_vworld.lua). In a cycle of 150 frames the Player casts the torch (SELECT, B: the Player's Light, 90 frames), fires 2 fireballs
-- (a Light of radius 2 each, 40 frames of life) and 4 pistol shots (1 at a time); 2 Enemies are live (Patrol, Sine_Flyer, 2 Shooters whose bullets fly). The Enemies are not written.
-- A frame is the main loop's logic from `frame_begin` to `frame_end`; its slack is the cycles from `frame_end` to the next NMI (negative = a lag frame: the NMI came first and sets lag_flag).
-- Info keys (the window only): n_frames, lag (frames with lag_flag set at the frame's end), w_max (the worst frame, cycles), w_mean, w_over (frames above 29,780), slack_min (the smallest slack of a frame that
-- did not lag), streamed (frames in which Streaming built a column or a row before light_frame), moved (frames in which the Camera moved), quiet_frames, quiet_emits and loud_frames (the frames whose light_frame got A not 0 with an Enemy live, the lt_emit calls in them: 0 by the rule of part 2B-2, and the other frames), lcost_max and lcost_mean (cycles of light_frame in the frames that called it), light_frame calls that an NMI interrupted are counted in the frame (taken out: nmi), three (frames with all
-- 3 Lights on), shots (frames with both projectile slots on), flights (frames in a flight), emits (calls of lt_emit), emit_hist (frames by lt_emit calls), q_max (the most bytes pending in the generic PPU buffer
-- before an NMI flush), q_after (the most left after a flush: a deferral), q_hist, enemies_max, proj_max, deaths, mana_min, torch (casts that lit), rows_<k> (the frames: see below).
-- rows_<k> = the frames from 100 k to 100 k + 99 as "n,d,lcost,nmi,lag,emits,en,pj,state,cam,slack,sp" joined by ';' (the frames of the window in order).
local START, RIGHT, LEFT, A, B, SELECT = 0x10, 0x01, 0x02, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function setpos(x, y) wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, x); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, y) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local PCPU = emu.memType.nesMemory
local LIGHTS = SYM['lt_emit'] ~= nil                      -- the baseline project (no Light code) has none of the lt_ symbols
local active = false
-- NOLIGHT (the control run of the same ROM and route): light_frame is patched to return at once (an RTS in its first byte, bank 6), so the Lights never move and the rest of the frame is the same
if NOLIGHT then
  local a = sym('light_frame')
  emu.write(6 * 0x2000 + (a - 0x8000), 0x60, emu.memType.nesPrgRom)
end
-- NOQUIET (the control run without the rule of part 2B-2): `ldx _enemy_pool_size` after the `pla` and the `beq` of light_frame (offset 20: ldx lt_on, beq, ora stream_pending, pha, 3 jsr, pla, beq) becomes `ldx #0` and a nop,
-- so the pool counts as empty and every frame may build bytes
if NOQUIET then
  local a = 6 * 0x2000 + (sym('light_frame') - 0x8000)
  local R = emu.memType.nesPrgRom
  if emu.read(a + 17, R) ~= 0x68 or emu.read(a + 18, R) ~= 0xF0 or emu.read(a + 20, R) ~= 0xAE then error('NOQUIET: light_frame is not laid out as expected') end
  emu.write(a + 20, 0xA2, R); emu.write(a + 21, 0x00, R); emu.write(a + 22, 0xEA, R)
end
-- calls of lt_emit
local emit_calls = 0
if LIGHTS then emu.addMemoryCallback(function() if rd8('bank_r6') == 6 then emit_calls = emit_calls + 1 end end, emu.callbackType.exec, sym('lt_emit')) end
-- the cycles of light_frame in the frame (entry to its return; a call that an NMI interrupted is dropped) and the features at its entry
local lcost, lfrom, lsp, lfc, lret = 0, nil, 0, 0, {}
local function features()
  local en, pj = 0, 0
  for i = 0, POOL - 1 do if rd8(sym('enemy_state') + i) ~= 0 then en = en + 1 end end
  for i = 0, 3 do if rd8(sym('proj_kind') + i) ~= 0 then pj = pj + 1 end end
  return en, pj
end
if LIGHTS then
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 6 then return end
    lfrom = cycles(); lfc = emu.getState()['ppu.frameCount']; lsp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((lsp + 1) & 255), PCPU) + emu.read(0x100 + ((lsp + 2) & 255), PCPU) * 256 + 1
    if not lret[ret] then
      lret[ret] = true
      emu.addMemoryCallback(function()
        if lfrom and emu.getState()['cpu.sp'] == ((lsp + 2) & 255) then
          if emu.getState()['ppu.frameCount'] == lfc then lcost = lcost + (cycles() - lfrom) end
          lfrom = nil
        end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym('light_frame'))
end
-- the generic PPU buffer before and after the NMI flush
local q_before_max, q_after_max, qhist = 0, 0, {}
emu.addMemoryCallback(function()
  if not active then return end
  local q = (rd8('ppu_tail') - rd8('ppu_head')) & 127
  if q > q_before_max then q_before_max = q end
  local b = (q // 8) * 8
  qhist[b] = (qhist[b] or 0) + 1
end, emu.callbackType.exec, sym('ppu_flush'))
if SYM['nmi_ppu_done'] then
  emu.addMemoryCallback(function()
    if not active then return end
    local left = (rd8('ppu_tail') - rd8('ppu_head')) & 127
    if left > q_after_max then q_after_max = left end
  end, emu.callbackType.exec, sym('nmi_ppu_done'))
end
-- the NMI cycles inside a frame, the slack of a frame
local nmi_c, nmi_from = 0, nil
local end_t, last_row = nil, nil
emu.addMemoryCallback(function()
  nmi_from = cycles()
  if end_t and last_row then last_row.slack = cycles() - end_t end
  end_t = nil
end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() if nmi_from then nmi_c = nmi_c + (cycles() - nmi_from) + 6; nmi_from = nil end end, emu.callbackType.exec, sym('nmi_end'))
-- PARTS (measure_light_worst.py --parts): ROUTINES = { {name, address, bank}, ... }; the cycles of each in the frame (entry to return, inclusive), for the rows
local parts = {}
if PARTS and ROUTINES then
  for _, r in ipairs(ROUTINES) do
    local name, addr, bank = r[1], r[2], r[3]
    local c = { sum = 0, from = nil, rets = {} }
    parts[#parts + 1] = { name = name, c = c }
    emu.addMemoryCallback(function()
      if bank ~= 255 and rd8('bank_r6') ~= bank then return end
      c.from = cycles(); c.sp = emu.getState()['cpu.sp']
      local ret = emu.read(0x100 + ((c.sp + 1) & 255), PCPU) + emu.read(0x100 + ((c.sp + 2) & 255), PCPU) * 256 + 1
      if not c.rets[ret] then
        c.rets[ret] = true
        emu.addMemoryCallback(function()
          if c.from and emu.getState()['cpu.sp'] == ((c.sp + 2) & 255) then c.sum = c.sum + (cycles() - c.from); c.from = nil end
        end, emu.callbackType.exec, ret)
      end
    end, emu.callbackType.exec, addr)
  end
end
local function parts_text()
  local t = {}
  for _, p in ipairs(parts) do if p.c.sum > 0 then t[#t + 1] = p.name .. '=' .. p.c.sum end; p.c.sum = 0 end
  return table.concat(t, ' ')
end
-- the frames
local rows, wf_begin = {}, nil
local last_emit, last_cam, fen, fpj, fsp = 0, -1, 0, 0, 0
local fquiet, quiet_frames, quiet_emits, loud_frames = 0, 0, 0, 0
if LIGHTS then emu.addMemoryCallback(function() if rd8('bank_r6') == 6 then fen, fpj = features(); fsp = rd8('stream_pending'); fquiet = emu.getState()['cpu.a'] end end, emu.callbackType.exec, sym('light_frame')) end
emu.addMemoryCallback(function() wf_begin = cycles(); nmi_c = 0; lcost = 0; if PARTS then parts_text() end; fen, fpj = features(); fsp = 0 end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  local began = wf_begin; wf_begin = nil
  if not (active and began) then return end
  local d = cycles() - began
  local cam = rd16('rl_cam')
  local row = { n = #rows + 1, d = d, lcost = lcost, nmi = nmi_c, lag = rd8('lag_flag'), emits = emit_calls - last_emit, en = fen, pj = fpj, state = rd8('ph_state'), cam = (cam ~= last_cam) and 1 or 0, sc = (rd16('rl_cam') // 16), sp = fsp, parts = PARTS and parts_text() or '' }
  if fquiet ~= 0 and fen > 0 then quiet_frames = quiet_frames + 1; quiet_emits = quiet_emits + row.emits else loud_frames = loud_frames + 1 end
  fquiet = 0
  last_cam = cam; last_emit = emit_calls
  rows[#rows + 1] = row
  last_row = row; end_t = cycles()
end, emu.callbackType.exec, sym('frame_end'))
local function select_to(sel)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 6 do pad_now = SELECT; tick(); pad_now = 0; tick(); n = n + 1 end
end
local function fire() pad_now = pad_now | B; tick(); pad_now = pad_now & ~B end
local stats = { three = 0, flights = 0, shots = 0, enemies_max = 0, proj_max = 0, deaths = 0, mana_min = 255, torch = 0 }
local function tally()
  if LIGHTS then
    local on = 0
    for i = 0, 2 do if rd8(sym('lt_cr') + i) ~= 255 then on = on + 1 end end
    if on == 3 then stats.three = stats.three + 1 end
    if rd8(sym('lt_cr') + 1) ~= 255 and rd8(sym('lt_cr') + 2) ~= 255 then stats.shots = stats.shots + 1 end
    if rd8('lt_r') ~= 255 then stats.flights = stats.flights + 1 end
  end
  local en, pj = features()
  if en > stats.enemies_max then stats.enemies_max = en end
  if pj > stats.proj_max then stats.proj_max = pj end
  local m = rd8('wpn_mana'); if m < stats.mana_min then stats.mana_min = m end
  if rd8('ph_state') == 6 then stats.deaths = stats.deaths + 1 end
end
local function title_start()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
end
local function settle(n)
  local g = 0
  while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local dir_x, cy, dir_y = 1, 0, -1
local function move(k)
  if ROOM == 'start' then
    local x = px()
    if x > 700 then dir_x = -1 elseif x < 60 then dir_x = 1 end
    local m = (dir_x > 0) and RIGHT or LEFT
    if k % 40 < 4 then m = m | A end
    pad_now = (pad_now & ~(RIGHT | LEFT | A)) | m
  else
    cy = cy + 2 * dir_y
    if cy <= 40 then dir_y = 1 elseif cy >= 560 then dir_y = -1 end
    setpos(100, cy)
  end
end
local function route()
  title_start(); settle(30)
  cy = py()
  local k = 0
  active = true
  while k < FRAMES do
    wr8('ph_health', 50); wr8('wpn_mana', 50)
    local c = k % 150
    if c == 0 then
      select_to(SEL_TORCH); fire()
      if LIGHTS and rd8('lt_pt') > 0 then stats.torch = stats.torch + 1 end
    elseif c == 10 then select_to(SEL_FIRE)
    elseif c == 14 or c == 22 then fire()
    elseif c == 30 then select_to(1)
    elseif c == 34 or c == 52 or c == 70 or c == 88 then fire()
    end
    move(k)
    tick(); tally(); k = k + 1
  end
  active = false; pad_now = 0
end
local co = coroutine.create(route)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  local n, lag, sum, mx, over, smin, lmax, lsum, ln = #rows, 0, 0, 0, 0, 1e9, 0, 0, 0
  local ehist, streamed, moved = {}, 0, 0
  for _, r in ipairs(rows) do
    streamed = streamed + (r.sp or 0); moved = moved + r.cam
    sum = sum + r.d
    if r.d > mx then mx = r.d end
    if r.d > 29780 then over = over + 1 end
    if r.lag ~= 0 then lag = lag + 1 end
    if r.lag == 0 and r.slack and r.slack < smin then smin = r.slack end
    if r.lcost > lmax then lmax = r.lcost end
    if r.lcost > 0 then lsum = lsum + r.lcost; ln = ln + 1 end
    ehist[r.emits] = (ehist[r.emits] or 0) + 1
  end
  info('n_frames', n); info('lag', lag); info('w_max', mx); info('w_mean', n > 0 and sum // n or 0); info('w_over', over); info('slack_min', smin)
  info('streamed', streamed); info('moved', moved)
  info('quiet_frames', quiet_frames); info('quiet_emits', quiet_emits); info('loud_frames', loud_frames)
  info('lcost_max', lmax); info('lcost_mean', ln > 0 and lsum // ln or 0)
  info('three', stats.three); info('flights', stats.flights); info('shots', stats.shots); info('enemies_max', stats.enemies_max); info('proj_max', stats.proj_max)
  info('deaths', stats.deaths); info('mana_min', stats.mana_min); info('torch', stats.torch); info('emits', emit_calls); info('q_max', q_before_max); info('q_after', q_after_max); info('room', rd8('rl_index'))
  local e, q = {}, {}
  for d = 0, 40 do if ehist[d] then e[#e + 1] = d .. ':' .. ehist[d] end end
  for b = 0, 128, 8 do if qhist[b] then q[#q + 1] = b .. ':' .. qhist[b] end end
  info('emit_hist', table.concat(e, ',')); info('q_hist', table.concat(q, ','))
  for k = 0, (n - 1) // 100 do
    local t = {}
    for i = 100 * k + 1, math.min(n, 100 * k + 100) do
      local r = rows[i]
      t[#t + 1] = table.concat({ r.n, r.d, r.lcost, r.nmi, r.lag, r.emits, r.en, r.pj, r.state, r.cam, r.slack or '', r.sp, r.parts }, ',')
    end
    info('rows_' .. k, table.concat(t, ';'))
  end
  if PROBE_DUMP then PROBE_DUMP() end          -- measure_light_worst.py --probe prepends lua/measure_slice_probe.lua (the routines of the worst frame)
  finish()
  return true
end
on_frame(function(f)
  if f > FRAMES + 3000 then expect_true('route finished in time', false, 'frame'); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
