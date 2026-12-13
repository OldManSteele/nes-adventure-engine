-- Task 13.1 part C2: the HUD name and Health bar in the --hud ROM. The nametable Tiles of rows 2 and 3 (64 Tiles from $2040) are recorded as s_<name> = "health,max_health|tiles" after the Room
-- load, after Health pokes (a partial segment), after real damage (B) and heal (START, then B), after a change of the maximum, after a change of the name string, after each Fade_Transition (the Door
-- `gate`) and every frame of those fades. Also per frame over the whole run: the ring occupancy, `hud_units` (flush units the HUD queued) and the NMI's data bytes; the cycles of hud_update for a
-- steady frame, a Health redraw, a name redraw and both; a frame whose ring is nearly full (nothing queued, both bits stay dirty). With QUICK (prepended by the test) only the Room load snapshot
-- is taken. Prepended by the test: AREA_R0, AREA_R1 (the CHR banks, as hud_boot.lua), scroll_check.lua, QUICK.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = AREA_R0, area_r1 = AREA_R1 }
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
local function stripes_bad()       -- rows 0 and 1 hold only the two stripe Tiles
  local bad = 0
  for i = 0, 63 do if ppu_read(0x2000 + i) ~= 0x7E + (i & 1) then bad = bad + 1 end end
  return bad
end
local function snap(key)
  info('s_' .. key, rd8('ph_health') .. ',' .. rd8('ph_max_health') .. '|' .. rows())
  info('b_' .. key, stripes_bad())
end
-- ---- per frame checks over the whole run
local frames, max_occ, max_units, max_nmi, min_free = 0, 0, 0, 0, 999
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
-- ---- the cycles of hud_update (the span from its first instruction to the label before its rts; jsr 6 + rts 6 more)
local kind, t0, cyc, kind_left = nil, nil, {}, 1
local squeeze, saved_tail = false, nil
-- Calls of the writer hud_queue (hud.h) as C calls: at the entry of hud_update (a jsr from the loop) the arguments are pushed on the cc65 software stack, A = len and the PC is set to hud_queue,
-- whose rts then returns to the loop (hud_update is skipped in that frame). A at the return address is the result. `squeeze` leaves the ring with 5 free bytes during the call.
local qcalls, qcur, qret_seen = {}, nil, {}
local function qreturn()
  if not qcur then return end
  info('q_' .. qcur.key, emu.getState()['cpu.a'])
  if qcur.saved then wr8('ppu_tail', qcur.saved) end
  qcur = nil
end
on_exec('hud_update', function()
  local c = table.remove(qcalls, 1)
  if c then
    local sp = rd16('sp') - 4
    wr16('sp', sp); wr16(sp, c.src); wr16(sp + 2, c.addr)
    local hs = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((hs + 1) & 255), emu.memType.nesMemory) + 256 * emu.read(0x100 + ((hs + 2) & 255), emu.memType.nesMemory) + 1
    if not qret_seen[ret] then qret_seen[ret] = true; emu.addMemoryCallback(qreturn, emu.callbackType.exec, ret) end
    qcur = c
    if c.squeeze then c.saved = rd8('ppu_tail'); wr8('ppu_tail', (rd8('ppu_head') - 1 - 5) & 0x7F) end
    emu.setState({ ['cpu.a'] = c.len, ['cpu.pc'] = sym('hud_queue') })
    return
  end
  t0 = cycles()
  if squeeze then
    saved_tail = rd8('ppu_tail')
    wr8('ppu_tail', (rd8('ppu_head') - 1 - 5) & 0x7F)         -- 5 free bytes: nothing of the HUD fits
  end
end)
on_exec('hud_update_done', function()
  if squeeze and saved_tail then
    info('squeeze_tail_moved', rd8('ppu_tail') ~= ((rd8('ppu_head') - 1 - 5) & 0x7F) and 1 or 0)
    info('squeeze_dirty', rd8('hud_dirty')); info('squeeze_units', rd8('hud_units'))
    wr8('ppu_tail', saved_tail); saved_tail = nil; squeeze = false
  end
  if kind and t0 then
    local c = cycles() - t0 + 12
    if c > (cyc[kind] or 0) then cyc[kind] = c end
    kind_left = kind_left - 1
    if kind_left <= 0 then kind = nil end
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
local function set_name(str)   -- the RAM string hud_name from font Tiles, then the name bit
  for i = 0, 8 do wr8(sym('hud_name') + i, 0xFF) end
  for i = 1, #str do wr8(sym('hud_name') + i - 1, str:byte(i) - 32) end
  for i = #str, 7 do wr8(sym('hud_name') + i, 0) end
  wr8('hud_dirty', rd8('hud_dirty') | 0x02)
end
add(120, function() snap('boot'); info('boot_dirty', rd8('hud_dirty')); info('boot_room', rd8('rl_index')) end)
if QUICK then
  add(0, function() info('frames', frame_number()); finish() end)
else
  -- Health pokes: a partial segment counts as full (segment_size 5): 22 -> 5 segments, 21 -> 5, 20 -> 4, 1 -> 1, 0 -> 0, 50 -> 10
  for _, h in ipairs({ 22, 21, 20, 1, 0, 50 }) do
    add(0, function() wr8('ph_health', h); kind = (h == 22) and 'health' or nil end)
    add(4, function() snap('hp' .. h) end)
  end
  -- Health as the controls give it: B = the test action, first 5 damage (the Player is knocked back and invincible for a while), then after START heal 5, clamped to the maximum
  add(0, function() pad_now = 0x40 end)
  add(2, function() pad_now = 0 end)
  add(70, function() snap('damage') end)
  add(0, function() pad_now = 0x10 end)                    -- START steps the test action (damage to heal, part D), B does it
  add(2, function() pad_now = 0 end)
  add(3, function() end)
  add(0, function() pad_now = 0x40 end)
  add(2, function() pad_now = 0 end)
  add(6, function() snap('heal') end)
  add(0, function() pad_now = 0x40 end)
  add(2, function() pad_now = 0 end)
  add(6, function() snap('heal_clamp') end)
  -- the maximum Health: a smaller one (6 segments), then back
  add(0, function() wr8('ph_max_health', 30); wr8('ph_health', 30) end)
  add(4, function() snap('max30') end)
  add(0, function() wr8('ph_max_health', 50); wr8('ph_health', 50) end)
  add(4, function() snap('max50') end)
  -- the name string at run time (the ring path): 8 characters, 1 character, then the original again
  add(0, function() set_name('ABCDEFGH') end)
  add(4, function() snap('name8') end)
  add(0, function() set_name('Z') end)
  add(4, function() snap('name1') end)
  add(0, function() set_name('HERO') end)
  add(4, function() snap('name_hero') end)
  -- the ring index at the end of the ring: entries that wrap (the name by the pointer loop, the delta and the whole bar through RINC)
  local function ring_at(i) wr8('ppu_head', i); wr8('ppu_tail', i) end
  add(0, function() ring_at(122); set_name('HERO') end)
  add(4, function() snap('wrap_name') end)
  add(0, function() ring_at(124); wr8('ph_health', 20) end)
  add(4, function() snap('wrap_delta') end)
  add(0, function() ring_at(120); wr8('ph_max_health', 40); wr8('ph_health', 40) end)
  add(4, function() snap('wrap_whole') end)
  add(0, function() ring_at(127); wr8('ph_max_health', 50); wr8('ph_health', 50) end)
  add(4, function() snap('wrap_restore') end)
  -- the cycles: a steady frame, one element, the other, both
  add(0, function() kind = 'steady' end)
  add(3, function() end)
  add(0, function() wr8('ph_health', 35); kind = 'health' end)                    -- 50 -> 35: three segments change (only those are sent)
  add(4, function() snap('seg_delta') end)
  add(0, function() wr8('ph_health', 34); kind = 'inside' end)                    -- 35 -> 34: no segment changes, nothing is sent
  add(4, function() snap('seg_inside') end)
  add(0, function() wr8('ph_max_health', 45); wr8('ph_health', 45); kind = 'bar' end)   -- a new maximum: the whole bar
  add(4, function() snap('bar') end)
  add(0, function() wr8('hud_dirty', rd8('hud_dirty') | 0x02); kind = 'name' end)
  add(4, function() end)
  add(0, function() wr8('ph_max_health', 50); wr8('ph_health', 40); wr8('hud_dirty', rd8('hud_dirty') | 0x02); kind = 'full'; kind_left = 2 end)   -- the name and the whole bar: two frames (one element a frame), the dearer of the two is recorded
  add(4, function() snap('full') end)
  -- a frame with a nearly full ring: nothing queued, both bits stay dirty; the next frame draws them
  add(0, function() wr8('ph_health', 25); wr8('hud_dirty', rd8('hud_dirty') | 0x02); squeeze = true end)
  add(0, function() end, function() return not squeeze end)
  add(0, function() snap('squeezed') end)
  add(4, function() snap('after_squeeze') end)
  -- Fade_Transition: Health 30, the Door `gate` of the yard to the cellar and back
  add(0, function() wr8('ph_health', 30) end)
  add(4, function() end)
  add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(2))
  add(30, function() pad_now = 0; snap('cellar') end)
  add(0, function() poke(106, 152); pad_now = 0x08 end, loaded(0))
  add(30, function() pad_now = 0; snap('yard_back') end)
  -- the writer itself: a RAM source (hud_name, 4 Tiles) to row 2 column 20, a ROM source (hud_name_init, 4 Tiles) to row 2 column 25, then a call with the ring nearly full (returns 0, queues nothing)
  add(0, function()
    qcalls[#qcalls + 1] = { key = 'ram', src = sym('hud_name'), addr = 0x2054, len = 4 }
  end)
  add(3, function() qcalls[#qcalls + 1] = { key = 'rom', src = sym('hud_name_init'), addr = 0x2059, len = 4 } end)
  add(3, function() qcalls[#qcalls + 1] = { key = 'full', src = sym('hud_name'), addr = 0x2060 - 32 + 28, len = 4, squeeze = true } end)
  add(4, function() snap('writer') end)
  add(0, function() end, function() return frame_number() >= 600 end)
  add(0, function()
    info('frames', frame_number()); info('max_ring', max_occ); info('max_units', max_units); info('max_nmi_bytes', max_nmi)
    info('fade_frames', fade_frames); info('fade_distinct', fade_distinct); info('fade_rows', fade_rows or '')
    for k, v in pairs(cyc) do info('cyc_' .. k, v) end
    SC.report(expect_true); info('sc_frames', SC.stats.frames); info('intro_frames', intro_frames)
    finish()
  end)
end
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
